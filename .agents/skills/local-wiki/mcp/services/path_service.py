from pathlib import Path

from models.access_area import AccessArea
from models.server_context import ServerContext
from models.workspace_errors import WorkspaceError


def _resolve_argument(context: ServerContext,
                      path: str) -> Path:
    if not path.strip():
        raise WorkspaceError("path is empty; pass a path relative to the workspace root, or '.' for the root")
    # an absolute argument replaces the root in the join, which is how areas outside the root are reached
    resolved = (context.root / Path(path).expanduser()).resolve()

    return resolved


def find_access_area(context: ServerContext,
                      resolved: Path) -> AccessArea | None:
    containing_areas = [area for area in context.access_areas if resolved.is_relative_to(area.path)]
    if not containing_areas:
        return None
    most_specific_area = max(containing_areas, key=lambda area: len(area.path.parts))

    return most_specific_area


def render_path(context: ServerContext,
                path: Path) -> str:
    """Render a resolved path the way tools print it: relative to the root when inside it, absolute otherwise."""

    rendered = path.relative_to(context.root).as_posix() if path.is_relative_to(context.root) else path.as_posix()

    return rendered or "."


def resolve_readable_path(context: ServerContext,
                          path: str) -> Path:
    """Resolve a tool's path argument, following symlinks, and refuse anything outside the root and every access area."""

    resolved = _resolve_argument(context, path)
    if find_access_area(context, resolved) is None:
        raise WorkspaceError(f"'{path}' is outside the workspace root {context.root} and every allowed folder. "
                             "Do not try to reach it another way (shell, symlink, copy)",
                             "tell the user it is outside the folders you may use")

    return resolved


def resolve_writable_path(context: ServerContext,
                          path: str) -> Path:
    """Resolve a path that is about to be changed, refusing one whose most specific access area is read-only."""

    resolved = resolve_readable_path(context, path)
    area = find_access_area(context, resolved)
    if not area.is_writable:
        raise WorkspaceError(f"'{path}' is inside the read-only area {render_path(context, area.path)}. "
                             "Do not try to change it another way (shell, write elsewhere and move)",
                             "tell the user it is read-only")

    return resolved
