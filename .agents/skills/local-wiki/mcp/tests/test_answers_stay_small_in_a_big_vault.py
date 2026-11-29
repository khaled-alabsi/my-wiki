"""No answer may flood the agent that asked for it, however big the vault grows and however greedy the call.

Every case here asks for far more than fits, and asserts the same five things: the answer is within
the cap, it is cut at a whole line or is still valid JSON, it says how much it left out, it names the
call that gets the rest, and a small answer is returned untouched.
"""

import dataclasses
import json
import shutil
import types
from pathlib import Path

import anyio
import pytest

from services import file_read_service
from services import graph_service
from services import intake_service
from services import maintenance_service
from services import ripgrep_service
from services import search_service
from services import tag_service
from services import vault_script_service
from tools import wiki_tools
from utils import output_utils

REAL_SCRIPTS = Path(__file__).resolve().parents[2] / "scripts"
BIG_FOLDER_FILES = 3000
LONG_NOTE_LINES = 5000
DRIFTED_NOTES = 400


@pytest.fixture
def big_context(context):
    """A folder of 3,000 notes, one 5,000-line note, a 2,000-file inbox, and a real ripgrep."""

    big_folder = context.root / "big"
    big_folder.mkdir()
    for number in range(BIG_FOLDER_FILES):
        (big_folder / f"note-{number:04d}.md").write_text(f"# Note {number}\n\nFINDABLE_WORD in note {number}\n", encoding="utf-8")
    long_lines = "\n".join(f"line {number:05d} " + "x" * 80 for number in range(1, LONG_NOTE_LINES + 1))
    (context.root / "products" / "long.md").write_text(long_lines + "\n", encoding="utf-8")
    inbox = context.root / ".input"
    inbox.mkdir()
    for number in range(2000):
        (inbox / f"scrap-{number:04d}.md").write_text("x\n", encoding="utf-8")

    return dataclasses.replace(context, ripgrep_executable=ripgrep_service.ensure_ripgrep())


def _assert_whole_lines_within_cap(answer: str,
                                   cap: int) -> None:
    assert len(answer) <= cap
    assert "\n...\n" not in answer          # the old cut: the middle silently missing


def test_a_small_answer_is_returned_untouched():
    assert output_utils.fit_answer("three\nshort\nlines", 8000, "narrow it") == "three\nshort\nlines"
    assert output_utils.fit_answer('{"results": [1, 2]}', 8000, "narrow it") == '{"results": [1, 2]}'


def test_a_long_text_is_cut_at_a_whole_line_and_says_what_is_missing():
    text = "\n".join(f"row {number}" for number in range(10000))
    answer = output_utils.fit_answer(text, 2000, "ask with a smaller limit")
    _assert_whole_lines_within_cap(answer, 2000)
    assert answer.startswith("row 0\nrow 1\n")
    assert "ask with a smaller limit" in answer
    shown = sum(1 for line in answer.splitlines() if line.startswith("row "))
    assert f"{10000 - shown} more lines" in answer


def test_a_long_json_answer_is_shrunk_and_still_parses():
    payload = {"query": "orphans", "count": 5000, "results": [{"path": f"notes/note-{number}.md"} for number in range(5000)]}
    answer = output_utils.fit_answer(json.dumps(payload), 2000, "pass a smaller limit")
    assert len(answer) <= 2000
    parsed = json.loads(answer)
    assert parsed["count"] == 5000
    assert 0 < len(parsed["results"]) < 5000
    assert parsed["answer_cut"]["results"] == {"shown": len(parsed["results"]), "of": 5000}
    assert "pass a smaller limit" in parsed["answer_cut"]["narrow"]


def test_one_line_longer_than_the_cap_is_cut_inside_the_line_and_says_so():
    answer = output_utils.fit_answer("y" * 50000, 1000, "read fewer lines")
    assert len(answer) <= 1000
    assert "50000" in answer


def test_reading_more_lines_than_fit_stops_at_a_whole_line_and_names_the_next_offset(big_context):
    answer = file_read_service.read_file(big_context, "products/long.md", 1, LONG_NOTE_LINES)
    _assert_whole_lines_within_cap(answer, big_context.max_output_chars)
    shown = [line for line in answer.splitlines() if "\tline " in line]
    assert shown[0].startswith("1\tline 00001")
    last_shown = int(shown[-1].split("\t")[0])
    assert len(shown) == last_shown                      # consecutive from the first, none skipped
    assert f"offset={last_shown + 1}" in answer
    assert f"{LONG_NOTE_LINES - last_shown} more lines" in answer


def test_listing_a_huge_folder_gives_the_total_and_the_way_to_narrow(big_context):
    answer = file_read_service.list_directory(big_context, "big")
    _assert_whole_lines_within_cap(answer, big_context.max_output_chars)
    assert str(BIG_FOLDER_FILES) in answer
    assert "find_notes(" in answer


def test_a_huge_inbox_keeps_its_counts_and_says_how_many_rows_it_left_out(big_context):
    answer = intake_service.list_inbox(big_context)
    _assert_whole_lines_within_cap(answer, big_context.max_output_chars)
    assert answer.startswith("2000 file(s), 2000 pending")
    assert "more" in answer


def test_a_greedy_text_search_is_bounded_whatever_limit_it_asks_for(big_context):
    answer = search_service.search_text(big_context, "FINDABLE_WORD", ".", None, False, 10_000_000)
    _assert_whole_lines_within_cap(answer, big_context.max_output_chars)
    assert "big/note-0000.md" in answer
    assert "narrow" in answer


def test_a_greedy_name_search_is_bounded_whatever_limit_it_asks_for(big_context):
    answer = search_service.find_files(big_context, "**/*.md", ".", 10_000_000)
    _assert_whole_lines_within_cap(answer, big_context.max_output_chars)
    assert "narrow" in answer


def test_a_graph_answer_over_a_big_vault_is_bounded_and_still_json(big_context):
    for script in REAL_SCRIPTS.glob("*.py"):
        shutil.copy(script, big_context.scripts_directory / script.name)
    maintenance_service.scan_vault(big_context)
    answer = graph_service.query_graph(big_context, "orphans", None, 10_000_000, None)
    assert len(answer) <= big_context.max_output_chars
    parsed = json.loads(answer)
    assert parsed["count"] >= BIG_FOLDER_FILES
    assert len(parsed["results"]) < parsed["count"]


def test_a_drift_report_with_hundreds_of_failures_is_bounded_and_still_json(context):
    for script in REAL_SCRIPTS.glob("*.py"):
        shutil.copy(script, context.scripts_directory / script.name)
    vault_script_service.run_script(context, "tags.py", ["--vault", str(context.root), "init"])
    for number in range(DRIFTED_NOTES):
        (context.root / "products" / f"drifted-{number:03d}.md").write_text(f"---\ntags: [unlisted/node-{number:03d}]\n---\n\n# D\n", encoding="utf-8")
    answer = tag_service.check_tags(context)
    assert len(answer) <= context.max_output_chars
    parsed = json.loads(answer)
    assert 0 < len(parsed["failures"]) < DRIFTED_NOTES
    assert parsed["answer_cut"]["failures"]["of"] >= DRIFTED_NOTES


def test_an_audit_of_a_big_vault_fits_as_a_whole(big_context):
    for script in REAL_SCRIPTS.glob("*.py"):
        shutil.copy(script, big_context.scripts_directory / script.name)
    vault_script_service.run_script(big_context, "tags.py", ["--vault", str(big_context.root), "init"])
    maintenance_service.scan_vault(big_context)
    answer = maintenance_service.report_audit(big_context, 10_000_000)
    assert len(answer) <= big_context.max_output_chars
    assert "## orphans" in answer and "## tag drift" in answer


def test_the_server_cuts_any_answer_a_tool_forgot_to_bound(context):
    """The net under every tool: whatever a service returns, the model never receives more than the cap."""

    server = wiki_tools.build_server(context)
    middleware = server.middleware[-1]
    huge = "\n".join(f"row {number}" for number in range(200000))

    async def call_next(_ctx):
        return {"content": [{"type": "text", "text": huge}], "isError": False}

    async def run_call():
        return await middleware(types.SimpleNamespace(method="tools/call", params={"name": "note_list", "arguments": {}}), call_next)

    result = anyio.run(run_call)
    text = result["content"][0]["text"]
    assert len(text) <= context.max_output_chars
    assert text.startswith("row 0\n")
    assert "more lines" in text
