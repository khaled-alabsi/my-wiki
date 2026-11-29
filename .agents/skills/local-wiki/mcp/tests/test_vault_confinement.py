"""Nothing outside the vault is reachable, and the vault's own machinery is not writable."""

import pytest

from models.workspace_errors import WorkspaceError
from services import file_read_service
from services import path_service


def test_a_parent_path_is_refused_and_the_secret_never_returned(context):
    with pytest.raises(WorkspaceError) as refusal:
        file_read_service.read_file(context, "../outside-secret.txt", 1, 400)
    assert "outside" in str(refusal.value)
    assert "OUTSIDE_SECRET_MARKER" not in str(refusal.value)


def test_an_absolute_path_outside_the_vault_is_refused(context, tmp_path):
    with pytest.raises(WorkspaceError):
        file_read_service.read_file(context, str(tmp_path / "outside-secret.txt"), 1, 400)


def test_a_symlink_pointing_outside_the_vault_is_refused(context, tmp_path):
    (context.root / "escape.md").symlink_to(tmp_path / "outside-secret.txt")
    with pytest.raises(WorkspaceError) as refusal:
        file_read_service.read_file(context, "escape.md", 1, 400)
    assert "OUTSIDE_SECRET_MARKER" not in str(refusal.value)


def test_the_machinery_folder_is_readable_but_not_writable(context):
    machinery = context.root / ".wiki" / "manifest.json"
    machinery.write_text("{}", encoding="utf-8")
    assert path_service.resolve_readable_path(context, ".wiki/manifest.json") == machinery.resolve()
    with pytest.raises(WorkspaceError):
        path_service.resolve_writable_path(context, ".wiki/manifest.json")


def test_a_note_inside_the_vault_resolves(context):
    assert path_service.resolve_writable_path(context, "products/pip.md").is_file()
