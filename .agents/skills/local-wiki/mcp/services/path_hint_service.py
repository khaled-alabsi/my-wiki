import difflib
import os
import subprocess
from pathlib import Path

from models.server_context import ServerContext
from models.workspace_errors import WorkspaceError
from services import path_service

SKIPPED_DIRECTORY_NAMES = {".git", "node_modules", ".venv", "venv", "__pycache__", ".mypy_cache", ".pytest_cache", "dist", "build"}
MAX_WALKED_ENTRIES = 50_000
MAX_LOCATIONS = 5
MAX_LISTED_ENTRIES = 40


def _find_deepest_existing_folder(context: ServerContext,
                                  resolved: Path) -> Path | None:
    candidate = resolved.parent
    while path_service.find_access_area(context, candidate) is not None:
        if candidate.is_dir():
            return candidate
        if candidate == candidate.parent:
            break
        candidate = candidate.parent

    return None


def _find_same_name_locations(context: ServerContext,
                              name: str) -> list[str]:
    locations = []
    for area in context.access_areas:
        if not area.path.is_dir():
            if area.path.name == name:
                locations.append(path_service.render_path(context, area.path))
            continue
        if context.ripgrep_executable:
            completed = subprocess.run([context.ripgrep_executable, "--files", "--hidden", "--glob", "!.git",
                                        "--glob", f"**/{name}", str(area.path)],
                                       capture_output=True, text=True, timeout=10, check=False)
            found_paths = [Path(line) for line in completed.stdout.splitlines()]
        else:
            found_paths = []
            walked_count = 0
            for directory, directory_names, file_names in os.walk(area.path):
                directory_names[:] = [entry for entry in directory_names if entry not in SKIPPED_DIRECTORY_NAMES]
                walked_count += len(file_names)
                found_paths += [Path(directory) / entry for entry in file_names + directory_names if entry == name]
                if walked_count > MAX_WALKED_ENTRIES or len(found_paths) >= MAX_LOCATIONS:
                    break
        locations += [path_service.render_path(context, found.resolve()) for found in found_paths]
    unique_locations = sorted(dict.fromkeys(locations))[:MAX_LOCATIONS]

    return unique_locations


def build_missing_path_error(context: ServerContext,
                             path: str,
                             resolved: Path,
                             retry_template: str) -> WorkspaceError:
    """Build the refusal for a path that does not exist, with the most useful hint first and a copyable fix call.
    retry_template is the call to suggest with '{path}' where the corrected path goes, e.g. "note_read(path='{path}')"."""

    # STEP 1: a close name in the deepest folder that exists
    lines = [f"'{path}' does not exist."]
    fix = None
    deepest_folder = _find_deepest_existing_folder(context, resolved)
    if deepest_folder is not None:
        missing_segment = resolved.relative_to(deepest_folder).parts[0]
        entry_names = sorted(entry.name for entry in deepest_folder.iterdir())
        close_names = difflib.get_close_matches(missing_segment, entry_names, n=1, cutoff=0.6)
        if close_names:
            remaining_parts = resolved.relative_to(deepest_folder).parts[1:]
            suggested_path = path_service.render_path(context, deepest_folder.joinpath(close_names[0], *remaining_parts))
            lines.append(f"Did you mean '{suggested_path}'?")
            fix = retry_template.format(path=suggested_path)

    # STEP 2: the same file name somewhere else in the allowed folders
    locations = [location for location in _find_same_name_locations(context, resolved.name)
                 if (context.root / location).resolve() != resolved]
    if locations:
        lines.append(f"a file named '{resolved.name}' exists at: {', '.join(locations)}")
        if fix is None and len(locations) == 1:
            fix = retry_template.format(path=locations[0])

    # STEP 3: the deepest folder that does exist, and what is in it
    if deepest_folder is not None:
        entries = sorted(deepest_folder.iterdir(), key=lambda entry: entry.name)
        listing = ", ".join(entry.name + ("/" if entry.is_dir() else "") for entry in entries[:MAX_LISTED_ENTRIES])
        more = f" (+{len(entries) - MAX_LISTED_ENTRIES} more)" if len(entries) > MAX_LISTED_ENTRIES else ""
        lines.append(f"the deepest existing folder is '{path_service.render_path(context, deepest_folder)}', holding: "
                     f"{listing or '(nothing)'}{more}")
    error = WorkspaceError("\n".join(lines), fix)

    return error
