from pathlib import Path

from models.server_context import ServerContext
from models.workspace_errors import WorkspaceError
from services import path_hint_service
from services import path_service
from utils import output_utils


UNCHANGED_NOTICE = "NOTE: unchanged since you last read these lines; use what you already have.\n"
# Room kept for the line that says how many lines are left and which offset continues.
CONTINUE_ROOM = 120

def _require_existing_file(context: ServerContext,
                           path: str) -> Path:
    resolved = path_service.resolve_readable_path(context, path)
    if not resolved.exists():
        raise path_hint_service.build_missing_path_error(context, path, resolved, "note_read(path='{path}')")
    if not resolved.is_file():
        raise WorkspaceError(f"'{path}' is a directory, not a file", f"note_list(path='{path}')")

    return resolved


def _is_unchanged_since_last_read(context: ServerContext,
                                  resolved: Path,
                                  offset: int,
                                  limit: int) -> bool:
    status = resolved.stat()
    stamp = [status.st_mtime_ns, status.st_size]
    read_key = f"{resolved}|{offset}|{limit}"
    is_unchanged = context.session_state.read_stamps.get(read_key) == stamp
    context.session_state.read_stamps[read_key] = stamp

    return is_unchanged


def read_file(context: ServerContext,
              path: str,
              offset: int,
              limit: int) -> str:
    """Return lines offset..offset+limit-1 of a text file, each prefixed with its 1-based line number and a tab."""

    if offset < 1 or limit < 1:
        raise WorkspaceError("offset and limit must both be at least 1", f"note_read(path='{path}', offset=1, limit=400)")
    resolved = _require_existing_file(context, path)
    lines = resolved.read_text(encoding="utf-8", errors="replace").splitlines()
    selected = lines[offset - 1:offset - 1 + limit]
    if not selected:
        return f"'{path}' has {len(lines)} lines; nothing at line {offset}"
    notice = UNCHANGED_NOTICE if _is_unchanged_since_last_read(context, resolved, offset, limit) else ""
    # STEP 1: keep the whole lines that fit, so the answer can say exactly where the next read starts
    numbered_lines = [f"{offset + index}\t{line}" for index, line in enumerate(selected)]
    room = context.max_output_chars - len(notice) - CONTINUE_ROOM
    shown, used = [], 0
    for numbered_line in numbered_lines:
        if used + len(numbered_line) + 1 > room:
            break
        shown.append(numbered_line)
        used += len(numbered_line) + 1
    if not shown:
        return notice + output_utils.fit_lines(numbered_lines[:1], room, f"line {offset} alone is longer than one answer; "
                                                                        f"continue with note_read(path='{path}', offset={offset + 1})")

    # STEP 2: say what is left, and the one call that continues from the line after the last one shown
    remaining = len(lines) - (offset - 1 + len(shown))
    continuation = ""
    if remaining > 0:
        reason = " (stopped early to keep this answer small)" if len(shown) < len(selected) else ""
        continuation = f"\n({remaining} more lines{reason}; continue with offset={offset + len(shown)})"

    return notice + "\n".join(shown) + continuation


def list_directory(context: ServerContext,
                   path: str) -> str:
    """List a directory's entries by name, one per line, directories ending in '/'."""

    resolved = path_service.resolve_readable_path(context, path)
    if not resolved.exists():
        raise path_hint_service.build_missing_path_error(context, path, resolved, "note_list(path='{path}')")
    if not resolved.is_dir():
        raise WorkspaceError(f"'{path}' is a file, not a directory", f"note_read(path='{path}')")
    entries = sorted(resolved.iterdir(), key=lambda entry: entry.name)
    if not entries:
        return "(empty directory)"
    names = [entry.name + ("/" if entry.is_dir() else "") for entry in entries]
    narrow_hint = f"{len(names)} entries in all; find one by name with find_notes(pattern='<part of the name>*', path='{path}')"

    return output_utils.fit_lines(names, context.max_output_chars, narrow_hint)
