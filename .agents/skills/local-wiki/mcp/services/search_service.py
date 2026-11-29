import re
import subprocess

from models.server_context import ServerContext
from models.workspace_errors import WorkspaceError
from services import path_hint_service
from services import path_service
from utils import glob_match_utils
from utils import output_utils

# --hidden lets a call that NAMES a hidden folder (the inbox, say) search it; a search from the root
# never enters one, see _build_target_arguments. The .git store is never searched.
# The most matches one search returns, whatever max_results the call asks for.
TEXT_MATCHES_MAX = 500
FILE_MATCHES_MAX = 1000
NARROW_HINT = "narrow the pattern, or search one folder with path='<folder>'"
MAX_LINE_CHARS = 500
LINE_WINDOW_CHARS = 150
# --no-ignore-vcs: a folder git ignores is still part of the vault, and skipping it would miss notes in silence.
BASE_ARGUMENTS = ["--hidden", "--no-ignore-vcs", "--glob", "!.git", "--sort", "path", "--color", "never"]


def _is_glob_like(pattern: str) -> bool:
    """Tell whether a search pattern is really a file-name glob such as '*.md' or 'notes/**/*.md'.

    A star that follows a dot is the regex `.*`, the most ordinary regex there is, so such a pattern is
    never taken for a glob. In a glob the star stands at the start, after a slash, or inside a name.
    """

    has_glob_shape = bool(re.fullmatch(r"[\w./{},-]*\*[\w*./{},-]*", pattern))
    is_glob = has_glob_shape and ".*" not in pattern

    return is_glob


def _shorten_long_line(text: str,
                       pattern: str,
                       is_case_insensitive: bool) -> str:
    # a minified file is one huge line: show the text around the first match instead of the line's start or nothing
    if len(text) <= MAX_LINE_CHARS:
        return text
    try:
        match = re.search(pattern, text, re.IGNORECASE if is_case_insensitive else 0)
    except re.error:
        match = None
    start = max(0, match.start() - LINE_WINDOW_CHARS) if match else 0
    end = min(len(text), (match.end() if match else 0) + LINE_WINDOW_CHARS)
    window = ("..." if start > 0 else "") + text[start:end] + ("..." if end < len(text) else "")
    shortened = f"{window} (line is {len(text)} chars; around column {match.start() + 1 if match else 1})"

    return shortened


def _build_target_arguments(context: ServerContext,
                            path: str) -> list[str]:
    resolved = path_service.resolve_readable_path(context, path)
    if not resolved.exists():
        raise path_hint_service.build_missing_path_error(context, path, resolved, "path='{path}'")
    if resolved == context.root:
        # From the root, a search covers the notes. The hidden folders there are the vault's machinery:
        # the server's own source, trash copies of every edited note, the inbox. Each is still searched
        # when the call names it as `path`.
        note_entries = sorted(entry.name for entry in context.root.iterdir() if not entry.name.startswith("."))
        # With nothing visible at the root, a glob that excludes everything keeps ripgrep from falling back to the whole folder.
        return note_entries or ["--glob", "!*"]
    target_arguments = [path_service.render_path(context, resolved)]

    return target_arguments


def _collect_lines(context: ServerContext,
                   arguments: list[str],
                   max_results: int,
                   is_line_kept=None) -> tuple[list[str], bool, str]:
    process = subprocess.Popen([context.ripgrep_executable, *arguments],
                               cwd=context.root,
                               stdout=subprocess.PIPE,
                               stderr=subprocess.PIPE,
                               text=True,
                               errors="replace")
    lines = []
    is_limit_reached = False
    for line in process.stdout:
        if is_line_kept is not None and not is_line_kept(line.rstrip("\n")):
            continue
        if len(lines) == max_results:
            is_limit_reached = True
            process.kill()
            break
        lines.append(line.rstrip("\n"))
    _, error_text = process.communicate()
    # a glob that selects no file is an empty answer, not a failure
    if "No files were searched" in error_text:
        return [], False, error_text
    if not is_limit_reached and process.returncode == 2:
        raise WorkspaceError(f"ripgrep failed: {error_text.strip()}")

    return lines, is_limit_reached, error_text


def _render_matches(lines: list[str],
                    is_limit_reached: bool,
                    max_results: int,
                    empty_message: str) -> str:
    if not lines:
        return empty_message
    rendered = "\n".join(lines)
    if is_limit_reached:
        rendered += f"\n(stopped at the limit of {max_results} results; narrow the pattern or path)"

    return rendered


def search_text(context: ServerContext,
                pattern: str,
                path: str,
                file_glob: str | None,
                is_case_insensitive: bool,
                max_results: int) -> str:
    """Search file contents for a regular expression with ripgrep; one 'path:line: text' per match."""

    if not pattern:
        raise WorkspaceError("pattern is empty and would match every line", "text_search(pattern='<text or regular expression to find>')")
    if _is_glob_like(pattern):
        raise WorkspaceError(f"'{pattern}' is a file-name glob, and search_text looks inside files",
                             f"find_notes(pattern='{pattern}') to find files by name, or text_search(pattern='<text>', glob='{pattern}')")
    if max_results < 1:
        raise WorkspaceError("max_results must be at least 1", f"text_search(pattern='{pattern}', max_results=100)")
    arguments = [*BASE_ARGUMENTS, "--line-number", "--no-heading", "--null"]
    if is_case_insensitive:
        arguments.append("--ignore-case")
    arguments += ["--regexp", pattern, *_build_target_arguments(context, path)]
    # the glob is applied here, not passed to ripgrep, where a glob would override .gitignore and the .git exclusion
    is_line_kept = (lambda raw_line: glob_match_utils.is_path_matching_glob(raw_line.partition("\0")[0], file_glob)) if file_glob else None
    try:
        raw_lines, is_limit_reached, _ = _collect_lines(context, arguments, output_utils.clamp_count(max_results, TEXT_MATCHES_MAX), is_line_kept)
    except WorkspaceError as error:
        if "regex" in str(error):
            raise WorkspaceError(f"invalid regular expression '{pattern}': {error}",
                                 "escape special characters such as ( [ { . * with a backslash, or search for a plain word") from error
        raise
    # --null separates the path from 'line:text', so a ':' inside a filename cannot shift the columns
    matches = []
    for raw_line in raw_lines:
        file_path, _, line_and_text = raw_line.partition("\0")
        line_number, _, text = line_and_text.partition(":")
        matches.append(f"{file_path}:{line_number}: {_shorten_long_line(text, pattern, is_case_insensitive)}")
    # Nothing found is an answer about the vault, stated as one, so it does not read as "search somewhere else".
    empty_message = (f"no note contains '{pattern}'. Every note was searched, so the vault does not use this wording. "
                     "When the user asked about this subject and nothing else in the vault covers it, the answer is that the vault "
                     "does not cover it: add no definition, expansion or background from general knowledge")
    if not matches and not is_case_insensitive:
        # ripgrep accepts a flag after the paths, so the same arguments are rerun with case ignored
        insensitive_lines, _, _ = _collect_lines(context, [*arguments, "--ignore-case"], max_results, is_line_kept)
        if insensitive_lines:
            empty_message += (f" - but {len(insensitive_lines)} with ignore_case=true"
                              f"\n  fix: text_search(pattern='{pattern}', ignore_case=true)")
    rendered = _render_matches(matches, is_limit_reached, output_utils.clamp_count(max_results, TEXT_MATCHES_MAX), empty_message)

    return output_utils.fit_lines(rendered.splitlines(), context.max_output_chars, NARROW_HINT)


def find_files(context: ServerContext,
               pattern: str,
               path: str,
               max_results: int) -> str:
    """List files whose path matches a glob (gitignore syntax, e.g. '**/*.py', 'src/**/test_*') with ripgrep."""

    if not pattern:
        raise WorkspaceError("pattern is empty", "find_notes(pattern='**/*.md')")
    if max_results < 1:
        raise WorkspaceError("max_results must be at least 1", f"find_notes(pattern='{pattern}', max_results=200)")
    target_arguments = _build_target_arguments(context, path)
    arguments = [*BASE_ARGUMENTS, "--files", *target_arguments]
    files, is_limit_reached, _ = _collect_lines(context, arguments, output_utils.clamp_count(max_results, FILE_MATCHES_MAX),
                                                lambda file_path: glob_match_utils.is_path_matching_glob(file_path, pattern))
    empty_message = f"no file name matches '{pattern}'. Every note folder was listed"
    if not files:
        insensitive_files, _, _ = _collect_lines(context, arguments, 5,
                                                 lambda file_path: glob_match_utils.is_path_matching_glob(file_path.lower(), pattern.lower()))
        if insensitive_files:
            first_name = insensitive_files[0].rsplit("/", 1)[-1]
            suggested_pattern = pattern.replace(pattern.rsplit("/", 1)[-1], first_name) if "*" not in pattern.rsplit("/", 1)[-1] else pattern.lower()
            empty_message += (f" - the difference is CAPITALISATION: {', '.join(insensitive_files)}"
                              f"\n  fix: find_notes(pattern='{suggested_pattern}')")
    rendered = _render_matches(files, is_limit_reached, output_utils.clamp_count(max_results, FILE_MATCHES_MAX), empty_message)

    return output_utils.fit_lines(rendered.splitlines(), context.max_output_chars, NARROW_HINT)
