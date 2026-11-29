"""The three writes the vault allows, and the rewrite it does not."""

import pytest

from models.workspace_errors import WorkspaceError
from services import note_service


def test_append_lands_at_the_end_of_the_named_section(context):
    note_service.append_to_note(context, "regulatory/escalation.md", "## Thresholds", "- Desk head above 10,000 EUR.")
    text = (context.root / "regulatory" / "escalation.md").read_text()
    assert text.index("Compliance above") < text.index("Desk head above")


def test_append_keeps_the_previous_version_in_the_trash(context):
    note_service.append_to_note(context, "products/pip.md", "# PIP", "- Re-issued on a material change.")
    kept = list((context.root / ".wiki" / ".trash").rglob("pip.md"))
    assert len(kept) == 1
    assert "Re-issued" not in kept[0].read_text()


def test_append_adds_the_section_when_the_note_lacks_it(context):
    note_service.append_to_note(context, "products/pip.md", "## Related", "- [[escalation]]")
    assert "## Related" in (context.root / "products" / "pip.md").read_text()


def test_append_to_a_missing_note_points_at_note_create(context):
    with pytest.raises(WorkspaceError) as refusal:
        note_service.append_to_note(context, "products/nope.md", "## X", "y")
    assert "note_create" in str(refusal.value)


def test_create_refuses_to_overwrite_an_existing_note(context):
    with pytest.raises(WorkspaceError) as refusal:
        note_service.create_note(context, "products/pip.md", "# replaced")
    assert "already exists" in str(refusal.value)


def test_only_markdown_is_written_through_these_tools(context):
    with pytest.raises(WorkspaceError) as refusal:
        note_service.create_note(context, "products/data.txt", "x")
    assert "not a markdown note" in str(refusal.value)


def test_edit_refuses_a_fragment_that_appears_twice(context):
    (context.root / "products" / "pip.md").write_text("# PIP\n\nthe order\n\nthe order\n", encoding="utf-8")
    with pytest.raises(WorkspaceError) as refusal:
        note_service.edit_note(context, "products/pip.md", "the order", "the trade")
    assert "2 times" in str(refusal.value)


def test_edit_refuses_a_replacement_covering_most_of_the_note_and_names_refactor(context):
    text = (context.root / "products" / "pip.md").read_text()
    with pytest.raises(WorkspaceError) as refusal:
        note_service.edit_note(context, "products/pip.md", text.strip(), "# gone")
    assert "refactor" in str(refusal.value)


def test_edit_replaces_one_occurrence_and_keeps_the_old_version(context):
    note_service.edit_note(context, "products/pip.md", "Handed over", "Provided")
    assert "Provided before the order" in (context.root / "products" / "pip.md").read_text()
    assert list((context.root / ".wiki" / ".trash").rglob("pip.md"))
