"""Writing to a note, under the one rule the whole vault rests on: additive only.

Three operations may change a note outside an accepted refactor plan, and all three are here:
appending material under a heading, creating a note that does not exist, and replacing an exact
fragment the caller quoted. Rewriting a note's prose, reflowing it, or replacing it wholesale is a
`refactor`, which is a different mode behind a human's approval - so it is refused here by name.

Every write copies the previous version to `.wiki/.trash/` first, at its original path, which is the
same guarantee the vault's own UI gives a person editing by hand.
"""

import shutil
import time
from datetime import datetime
from pathlib import Path

from models.server_context import ServerContext
from models.workspace_errors import WorkspaceError
from services import path_service
from utils import diff_utils

TRASH_DIRECTORY = ".wiki/.trash"
REFACTOR_FIX = "this is a refactor: run the wiki skill's refactor mode, which shows a plan and waits for the user"
# A replacement this large is a rewrite wearing an edit's clothes, whatever it is called.
WHOLE_FILE_FRACTION = 0.6


def _timestamp() -> str:
    """Unique per write, not per second: two appends to one note in the same second are ordinary."""

    return datetime.now().strftime("%Y%m%d-%H%M%S-") + f"{time.monotonic_ns() % 1_000_000:06d}"


def _copy_to_trash(context: ServerContext,
                   resolved: Path) -> str:
    """Keep the version about to be replaced, at its original path under a timestamp."""

    relative = path_service.render_path(context, resolved)
    destination = context.root / TRASH_DIRECTORY / _timestamp() / relative
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(resolved, destination)

    return path_service.render_path(context, destination)


def _require_markdown(path: str) -> None:
    if not path.endswith(".md"):
        raise WorkspaceError(f"'{path}' is not a markdown note", "notes end in .md; machinery files are not written through these tools")


def _heading_level(line: str) -> int | None:
    """The `#` count, or None when the line is not a heading. `#Text` without a space is not one."""

    stripped = line.lstrip("#")
    if not line.startswith("#") or not stripped.startswith(" "):
        return None

    return len(line) - len(stripped)


def _find_heading_end(lines: list[str],
                      heading: str) -> int | None:
    """The index just past the last line of a section, so an append lands at its end rather than its start.

    Fenced blocks are skipped on BOTH passes. A shell comment inside a ```bash block starts with `#`,
    and treating it as a heading puts the appended material inside the fence, which corrupts the note
    and the diff looks plausible.
    """

    wanted = heading.strip().lower()
    start, is_fenced = None, False
    for number, line in enumerate(lines):
        if line.lstrip().startswith("```"):
            is_fenced = not is_fenced
            continue
        if not is_fenced and line.strip().lower() == wanted:
            start = number
            break
    if start is None:
        return None
    level = _heading_level(lines[start]) or 1
    is_fenced = False
    for number in range(start + 1, len(lines)):
        if lines[number].lstrip().startswith("```"):
            is_fenced = not is_fenced
            continue
        if is_fenced:
            continue
        found = _heading_level(lines[number])
        if found is not None and found <= level:
            return number

    return len(lines)


def append_to_note(context: ServerContext,
                   path: str,
                   heading: str,
                   markdown: str) -> str:
    """Append material to the end of a note's section, creating the section at the end when it is absent."""

    _require_markdown(path)
    if not markdown.strip():
        raise WorkspaceError("there is nothing to append", "note_append(path=..., heading='## Steps', markdown='<the material>')")
    # A heading holding the body as well writes the material twice: once as the section line, once as the block.
    heading_lines = heading.strip().splitlines()
    if len(heading_lines) != 1:
        section_line = heading_lines[0] if heading_lines else "## Steps"
        raise WorkspaceError("heading must be one line, the section line only; the material goes in markdown",
                             f"note_append(path='{path}', heading={section_line!r}, markdown='<the material>')")
    resolved = path_service.resolve_writable_path(context, path)
    if not resolved.is_file():
        raise WorkspaceError(f"'{path}' does not exist", f"note_create(path='{path}', content=...) creates it")

    # STEP 1: keep the version being replaced before touching it
    trashed = _copy_to_trash(context, resolved)

    # STEP 2: splice the material in at the end of its section
    old_text = resolved.read_text(encoding="utf-8")
    lines = old_text.splitlines()
    block = markdown.rstrip("\n").splitlines()
    end = _find_heading_end(lines, heading)
    if end is None:
        new_lines = [*lines, "", heading.strip(), "", *block]
        placement = f"appended a new section {heading.strip()!r}"
    else:
        new_lines = [*lines[:end], "", *block, *lines[end:]]
        placement = f"appended to the end of {heading.strip()!r}"
    new_text = "\n".join(new_lines).rstrip("\n") + "\n"
    resolved.write_text(new_text, encoding="utf-8")

    return f"{path}: {placement}\nprevious version kept at {trashed}\n{diff_utils.render_change_summary(path, old_text, new_text)}"


def create_note(context: ServerContext,
                path: str,
                content: str) -> str:
    """Create a note that does not exist yet. An existing note is never overwritten by this tool."""

    _require_markdown(path)
    if not content.strip():
        raise WorkspaceError("content is empty", "note_create(path=..., content='# Title\\n\\n<the material>')")
    resolved = path_service.resolve_writable_path(context, path)
    if resolved.exists():
        raise WorkspaceError(f"'{path}' already exists", f"note_append(path='{path}', heading=..., markdown=...) adds to it instead")
    resolved.parent.mkdir(parents=True, exist_ok=True)
    resolved.write_text(content.rstrip("\n") + "\n", encoding="utf-8")

    return f"created {path}, {len(content.splitlines())} lines"


def edit_note(context: ServerContext,
              path: str,
              old_text: str,
              new_text: str) -> str:
    """Replace one exact fragment you have read. A replacement that covers most of the note is refused as a rewrite."""

    _require_markdown(path)
    if not old_text:
        raise WorkspaceError("old_text is empty, which would rewrite the whole note", REFACTOR_FIX)
    resolved = path_service.resolve_writable_path(context, path)
    if not resolved.is_file():
        raise WorkspaceError(f"'{path}' does not exist", f"note_create(path='{path}', content=...) creates it")
    text = resolved.read_text(encoding="utf-8")
    occurrences = text.count(old_text)
    if occurrences == 0:
        raise WorkspaceError(f"that exact text is not in '{path}'", "read the note first and quote the fragment as it actually appears")
    if occurrences > 1:
        raise WorkspaceError(f"that text appears {occurrences} times in '{path}'", "quote more of the surrounding lines so the fragment is unique")
    if len(old_text) >= len(text) * WHOLE_FILE_FRACTION:
        raise WorkspaceError(f"that replacement covers most of '{path}', which is a rewrite, not an edit", REFACTOR_FIX)

    # STEP 1: keep the version being replaced
    trashed = _copy_to_trash(context, resolved)

    # STEP 2: substitute the one occurrence
    updated = text.replace(old_text, new_text)
    resolved.write_text(updated, encoding="utf-8")

    return f"{path}: 1 replacement\nprevious version kept at {trashed}\n{diff_utils.render_change_summary(path, text, updated)}"
