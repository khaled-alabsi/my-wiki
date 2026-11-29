"""graph.py exits 1 when a query finds nothing. That is its answer, and it reached the model as a failed tool call.

These run the vault's real scripts, copied into the throwaway vault.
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
def scanned_context(context):
    """The throwaway vault with the real scripts, one listed tag node, and a fresh scan."""

    for script in REAL_SCRIPTS.glob("*.py"):
        shutil.copy(script, context.scripts_directory / script.name)
    vault_script_service.run_script(context, "tags.py", ["--vault", str(context.root), "init"])
    tag_service.add_tag_node(context, "operations", "Running the desk day to day.", None)
    maintenance_service.scan_vault(context)

    return context


def test_a_node_with_no_children_is_an_empty_level_not_an_error(scanned_context):
    """A model walked the tree down to a leaf and got "Error executing tool tag_tree" with a shell command attached."""

    level = json.loads(graph_service.list_tag_children(scanned_context, "operations", 50))
    assert level["count"] == 0
    assert level["results"] == []


def test_a_question_with_no_results_is_an_empty_answer(scanned_context):
    answer = json.loads(graph_service.query_graph(scanned_context, "backlinks", "products/pip.md", 20, None))
    assert answer["count"] == 0


def test_a_tag_no_note_carries_is_an_empty_answer(scanned_context):
    answer = json.loads(graph_service.search_by_tag(scanned_context, "operations", 20))
    assert answer["count"] == 0


def test_an_audit_of_a_clean_vault_does_not_call_its_empty_sections_unavailable(scanned_context):
    assert "unavailable" not in maintenance_service.report_audit(scanned_context, 20)


def test_a_script_that_really_failed_is_still_refused(scanned_context):
    """The lookalike: only "nothing found" is an answer. A query the script could not run stays a refusal."""

    (scanned_context.scripts_directory / "graph.py").write_text("import sys\nsys.exit(2)\n", encoding="utf-8")
    with pytest.raises(WorkspaceError):
        graph_service.query_graph(scanned_context, "orphans", None, 20, None)
