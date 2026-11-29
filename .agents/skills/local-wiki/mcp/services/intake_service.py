"""Draining the staging folder, and proving a source file actually landed.

Each file leaves the staging folder for .wiki/.trash/.input/ as soon as it is filed. Nothing here
edits, renames or deletes anything in it; what was filed is recorded in the vault's intake log.

Losslessness is proved against the source, per file: a pass that thinned the material cannot detect
the thinning by re-reading its own summary, so the units come from a script counting the source, not
from anyone's memory of having read it.
"""

from pathlib import Path

from models.server_context import ServerContext
from models.workspace_errors import WorkspaceError
from services import path_service
from services import vault_script_service
from utils import output_utils

SCRIPT = "extract_units.py"
INBOX_DIRECTORY = ".input"
UNITS_DIRECTORY = ".wiki/.second-pass"
INTAKE_LOG = ".wiki/intake-log.md"
SKIPPED_NAMES = (".gitkeep", ".DS_Store")


def _units_path(context: ServerContext,
                source: str) -> Path:
    return context.root / UNITS_DIRECTORY / f"{Path(source).name}.units.txt"


def _read_intake_log(context: ServerContext) -> str:
    log_path = context.root / INTAKE_LOG
    # A bounded read: the log is a queue, and only what it NAMES matters here, never its prose.
    return log_path.read_text(encoding="utf-8") if log_path.is_file() else ""


def list_inbox(context: ServerContext) -> str:
    """What is waiting in the staging folder, and which of it the intake log already claims is filed."""

    inbox = context.root / INBOX_DIRECTORY
    if not inbox.is_dir():
        raise WorkspaceError(f"this vault has no {INBOX_DIRECTORY} folder",
                             "the vault was built without a staging folder; point at a directory with the intake mode instead")
    log_text = _read_intake_log(context)
    rows = []
    for entry in sorted(inbox.rglob("*")):
        if not entry.is_file() or entry.name in SKIPPED_NAMES:
            continue
        relative = path_service.render_path(context, entry)
        # A substring match marks pip.md filed because the log mentions pip-extra.md. The log names
        # a path, so compare whole paths, not names.
        status = "filed" if relative in log_text else "pending"
        rows.append(f"{status:8} {relative}  ({entry.stat().st_size} bytes)")
    if not rows:
        return f"{INBOX_DIRECTORY}/ is empty — nothing to drain"
    pending = sum(1 for row in rows if row.startswith("pending"))
    header = f"{len(rows)} file(s), {pending} pending"
    narrow_hint = f"list one part of it with find_notes(pattern='<part of the name>*', path='{INBOX_DIRECTORY}')"

    return header + "\n" + output_utils.fit_lines(rows, context.max_output_chars - len(header) - 1, narrow_hint)


def extract_units(context: ServerContext,
                  source: str) -> str:
    """Split one source file into numbered units, so what it said can be counted rather than remembered."""

    resolved = path_service.resolve_readable_path(context, source)
    if not resolved.is_file():
        raise WorkspaceError(f"'{source}' does not exist", "inbox_list() shows what is waiting to be filed")
    units_path = _units_path(context, source)
    units_path.parent.mkdir(parents=True, exist_ok=True)
    text = vault_script_service.run_script_for_text(context, SCRIPT,
                                                    ["extract", str(resolved), "--out", str(units_path)])
    where = path_service.render_path(context, units_path)

    return f"{text}\nunits written to {where}; pass that path to units_cover when the notes are written"


def check_unit_coverage(context: ServerContext,
                        source: str,
                        notes: list[str],
                        limit: int,
                        show: str) -> str:
    """Check the notes written from a source against that source's units. A file with units still uncovered is not filed."""

    if not notes:
        raise WorkspaceError("no notes given to check", "units_cover(source=..., notes=['folder/note.md'])")
    if show not in ("gaps", "all"):
        raise WorkspaceError("show must be 'gaps' or 'all'", "units_cover(..., show='gaps')")
    units_path = _units_path(context, source)
    if not units_path.is_file():
        raise WorkspaceError(f"no units file for '{source}'", f"units_extract(source='{source}') first")
    resolved_notes = [str(path_service.resolve_readable_path(context, note)) for note in notes]
    arguments = ["cover", "--units", str(units_path), "--notes", *resolved_notes, "--limit", str(limit), "--show", show]

    return vault_script_service.run_script_for_text(context, SCRIPT, arguments, (0, 1),
                                                    "pass show='gaps', a smaller limit, or fewer notes")
