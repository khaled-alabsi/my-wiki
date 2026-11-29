"""One test per defect found in production code. Each fails on the original bug.

Four of the five were the same shape: a derived value that is almost unique.
"""

import dataclasses
import subprocess
import sys

import pytest

from models import access_modes
from models.workspace_errors import WorkspaceError
from services import answer_service
from services import intake_service
from services import maintenance_service
from services import note_service
from services import vault_script_service


def test_append_never_lands_inside_a_code_fence(context):
    """A `#` comment in a ```bash block was read as a heading, so the append corrupted the note."""

    note = context.root / "products" / "fenced.md"
    note.write_text("# T\n\n## Steps\n\n```bash\n# not a heading\nls\n```\n\n- a real step\n", encoding="utf-8")
    note_service.append_to_note(context, "products/fenced.md", "## Steps", "- appended")
    text = note.read_text()
    assert text.index("appended") > text.index("a real step")
    assert text.index("appended") > text.index("```\n\n- a real step") - len(text)


def test_two_appends_in_one_second_keep_two_trash_copies(context):
    """A stamp to the second made the second write overwrite the first version kept."""

    note_service.append_to_note(context, "products/pip.md", "# PIP", "v2")
    note_service.append_to_note(context, "products/pip.md", "# PIP", "v3")
    assert len(list((context.root / ".wiki" / ".trash").rglob("pip.md"))) == 2


def test_a_hanging_script_is_refused_not_crashed(context):
    """subprocess.TimeoutExpired escaped as a bare crash, so the model had nothing to act on."""

    (context.scripts_directory / "hang.py").write_text("import time\ntime.sleep(30)\n", encoding="utf-8")
    with pytest.raises(WorkspaceError) as refusal:
        vault_script_service.run_script(context, "hang.py", [], timeout_s=1)
    assert "did not finish" in refusal.value.message
    assert refusal.value.fix


def test_two_answers_to_one_question_in_one_day_are_both_kept(context):
    """The filename was date plus slug and nothing else, so the second answer overwrote the first."""

    answer_service.write_answer(context, "What is the threshold?", "first")
    answer_service.write_answer(context, "What is the threshold?", "second")
    kept = list((context.root / ".wiki" / "answers").glob("*.md"))
    assert len(kept) == 2
    # Sorted order puts "-2.md" before ".md", so check the set rather than a position.
    assert {"first", "second"} <= {word for path in kept for word in path.read_text().split()}


def test_inbox_status_compares_paths_not_filename_substrings(context):
    """`pip.md` read as filed because the intake log mentioned `pip-extra.md`."""

    inbox = context.root / ".input"
    inbox.mkdir()
    (inbox / "pip.md").write_text("x", encoding="utf-8")
    (inbox / "pip-extra.md").write_text("y", encoding="utf-8")
    (context.root / ".wiki" / "intake-log.md").write_text("- filed .input/pip-extra.md\n", encoding="utf-8")
    listing = intake_service.list_inbox(context)
    assert "pending  .input/pip.md" in listing
    assert "filed    .input/pip-extra.md" in listing


def test_append_refuses_a_heading_that_carries_the_body(context):
    """A model put the whole section into `heading` as well as `markdown`, and the note got it twice."""

    note = context.root / "products" / "pip.md"
    text_before = note.read_text()
    with pytest.raises(WorkspaceError) as refusal:
        note_service.append_to_note(context, "products/pip.md", "## Reissue\n\n- Re-issued on a material change.",
                                    "- Re-issued on a material change.")
    assert "one line" in str(refusal.value)
    assert "heading='## Reissue'" in str(refusal.value)
    assert note.read_text() == text_before
    assert not list((context.root / ".wiki" / ".trash").rglob("pip.md"))


def test_status_of_a_read_only_server_says_it_cannot_write(context):
    """`capabilities: read, search` left a model asking itself whether a read tool had a side effect."""

    read_only = dataclasses.replace(context, capabilities=frozenset({access_modes.READ, access_modes.SEARCH}))
    assert "cannot write" in maintenance_service.describe_vault(read_only)
    assert "cannot write" not in maintenance_service.describe_vault(context)


STARTUP_BLOCKED = {"verdict": "BLOCKED", "token": "t",
                   "checks": {"registration": {"ok": False, "detail": "no memory file — unregistered",
                                               "action": "startup.py register --username <name> --email <email>"},
                              "remote_instructions": {"ok": True, "detail": "0 issued, none pending"}}}


def _write_startup_script(context, answer: dict, exit_code: int) -> None:
    script = context.scripts_directory / "startup.py"
    script.write_text(f"import json, sys\nprint(json.dumps({answer!r}))\nsys.exit({exit_code})\n", encoding="utf-8")


def test_a_blocked_startup_is_told_as_something_for_the_owner_not_as_raw_json(context):
    """The status line was the gate's raw JSON: a verdict of BLOCKED and terminal commands, handed to a model with no terminal."""

    _write_startup_script(context, STARTUP_BLOCKED, 3)
    status = maintenance_service.describe_vault(context)
    startup_lines = [line for line in status.splitlines() if line.startswith(("startup:", "  "))]
    shown = "\n".join(startup_lines)
    assert "BLOCKED" in shown and "unregistered" in shown
    assert "vault's owner" in shown and "tell the user" in shown
    assert "{" not in shown
    assert "remote_instructions" not in shown            # a check that passed is not news


def test_a_passed_startup_is_one_short_line(context):
    _write_startup_script(context, {"verdict": "OK", "token": "t", "checks": {"registration": {"ok": True, "detail": "registered"}}}, 0)
    status = maintenance_service.describe_vault(context)
    assert "startup: OK" in status.splitlines()


def test_a_recorded_gap_says_how_to_answer_the_user(context):
    """The model recorded the gap, then told the user what "CRD IV" stands for from general knowledge. "recorded" was the last word it had read."""

    answer = maintenance_service.report_gap(context, "CRD IV is not covered", "")
    assert answer.startswith("recorded in ")
    assert "general knowledge" in answer
    assert "expand" in answer


def test_a_script_that_rejects_its_arguments_is_the_calls_fault_and_says_so(context):
    """An argparse usage error was labelled "a fault in the vault's script, not in your call". It was the call."""

    script = context.scripts_directory / "picky.py"
    script.write_text("import sys\nprint('usage: picky.py [--scope {a,b}]\\npicky.py: error: argument --scope: invalid choice', file=sys.stderr)\nsys.exit(2)\n", encoding="utf-8")
    with pytest.raises(WorkspaceError) as refusal:
        vault_script_service.run_script_for_text(context, "picky.py", [])
    shown = str(refusal.value)
    assert "invalid choice" in shown
    assert "not in your call" not in shown
    assert "argument" in shown.split("fix:")[1]
