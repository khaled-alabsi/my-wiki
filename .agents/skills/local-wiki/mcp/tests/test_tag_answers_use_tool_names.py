"""What the tag tools tell a model that has no shell: every answer is in tool names, and nothing is dropped in silence.

These run the vault's real scripts, copied into the throwaway vault, because the messages under test
are rendered by those scripts and only translated here.
"""

import json
import shutil
from pathlib import Path

import pytest

from models.workspace_errors import WorkspaceError
from services import graph_service
from services import maintenance_service
from services import tag_service
from services import vault_script_service

REAL_SCRIPTS = Path(__file__).resolve().parents[2] / "scripts"


@pytest.fixture
def tagged_context(context):
    """The throwaway vault with the real scripts and a tree holding one node: `operations`."""

    for script in REAL_SCRIPTS.glob("*.py"):
        shutil.copy(script, context.scripts_directory / script.name)
    vault_script_service.run_script(context, "tags.py", ["--vault", str(context.root), "init"])
    tag_service.add_tag_node(context, "operations", "Running the desk day to day.", None)

    return context


def test_set_refusal_names_the_tag_tools_not_a_shell_command(tagged_context):
    """A model was told to run `python3 .../tags.py add`, a shell route it should never need."""

    with pytest.raises(WorkspaceError) as refusal:
        tag_service.set_note_tags(tagged_context, "products/pip.md", ["operations/handover"], None)
    shown = str(refusal.value)
    assert "tag_add_node(tag='operations/handover'" in shown
    assert "tag_tree" in shown
    assert "python3" not in shown
    assert "tags.py" not in shown


def test_a_refusal_with_no_missing_node_keeps_its_own_words(tagged_context):
    """The lookalike: a refusal that is not about a missing node is passed on, not rewritten."""

    with pytest.raises(WorkspaceError) as refusal:
        tag_service.drop_tag_node(tagged_context, "products")
    assert "tag_add_node" not in str(refusal.value)


def test_set_says_which_requested_tag_it_did_not_write(tagged_context):
    """`operations` beside `operations/handover` was dropped with no word, and the model spent two calls finding out."""

    tag_service.add_tag_node(tagged_context, "operations/handover", "Passing the desk on.", None)
    answer = tag_service.set_note_tags(tagged_context, "products/pip.md", ["operations", "operations/handover"], None)
    assert "not written: operations " in answer
    assert "implied" in answer


def test_set_adds_no_remark_when_every_tag_was_written(tagged_context):
    """The lookalike: nothing dropped, nothing said."""

    answer = tag_service.set_note_tags(tagged_context, "products/pip.md", ["operations"], None)
    assert "not written" not in answer


def test_tree_keeps_nodes_named_only_by_a_note_apart_from_the_tree(tagged_context):
    """`operations/handover` was shown beside the real nodes because one drifted note named a child of it."""

    note = tagged_context.root / "products" / "drifted.md"
    note.write_text("---\ntags: [operations/handover/evening]\n---\n\n# Drifted\n", encoding="utf-8")
    maintenance_service.scan_vault(tagged_context)
    level = json.loads(graph_service.list_tag_children(tagged_context, "operations", 50))
    assert [node["tag"] for node in level["results"]] == []
    assert [node["tag"] for node in level["not_in_tree"]] == ["operations/handover"]
    assert "tag_set refuses" in level["not_in_tree_note"]


def test_check_names_tools_in_every_fix_it_offers(tagged_context):
    """The drift report carried `"fix": "python3 .../tags.py add ..."`, a command a model on these tools cannot run."""

    note = tagged_context.root / "products" / "drifted.md"
    note.write_text("---\ntags: [operations/handover/evening]\n---\n\n# Drifted\n", encoding="utf-8")
    tag_service.add_tag_node(tagged_context, "products", "The instruments themselves.", None)
    report = json.loads(tag_service.check_tags(tagged_context))
    fixes = {failure["kind"]: failure["fix"] for failure in report["failures"]}
    assert fixes["unlisted"].startswith("tag_add_node(tag='operations/handover/evening'")
    assert fixes["unused"].startswith("tag_drop(tag='")
    assert "python3" not in json.dumps(report)


def test_a_script_fault_points_at_the_problem_report_not_at_a_shell(tagged_context):
    """`fix: the command that ran was: python3 scripts/...` is a line for an operator; a model has no shell to run it in."""

    (tagged_context.scripts_directory / "tags.py").write_text("import sys\nprint('boom', file=sys.stderr)\nsys.exit(7)\n", encoding="utf-8")
    with pytest.raises(WorkspaceError) as refusal:
        tag_service.check_tags(tagged_context)
    shown = str(refusal.value)
    assert "boom" in shown
    assert "report_problem(" in shown
    assert "python3" not in shown


def test_a_node_without_a_parent_is_refused_with_the_tool_that_lists_the_parent(tagged_context):
    with pytest.raises(WorkspaceError) as refusal:
        tag_service.add_tag_node(tagged_context, "regulation/mifid", "MiFID II.", None)
    shown = str(refusal.value)
    assert "tag_add_node(tag='regulation', meaning='<what it covers>')" in shown
    assert "python3" not in shown


def test_dropping_a_carried_node_is_refused_with_the_tool_that_merges_it(tagged_context):
    tag_service.add_tag_node(tagged_context, "operations/daily", "The rhythm of a trading day.", None)
    tag_service.set_note_tags(tagged_context, "products/pip.md", ["operations/daily"], None)
    with pytest.raises(WorkspaceError) as refusal:
        tag_service.drop_tag_node(tagged_context, "operations/daily")
    shown = str(refusal.value)
    assert "tag_move(old='operations/daily', new='operations')" in shown
    assert "python3" not in shown
