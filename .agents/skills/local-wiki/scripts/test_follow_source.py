#!/usr/bin/env python3
"""Tests for follow_source.py. Stdlib only, no framework — run it directly.

    python3 test_follow_source.py

The cases that carry the feature's promise:

  ONLY-CHANGED  after a file is filed and one section changes, `next` hands over that section only,
                and names it changed; an untouched file is never handed over again.
  ACROSS        several repositories and modules are worked one file at a time, and the progress
                page counts done files per module, so a worker that lost its context goes on.
  NO-PATH       a note's code-sources line names the repository and module, never the file's path,
                and no other byte of the note changes.
  REMOVED       a file that left the folder is handed over with the notes it fed, and `done` then
                drops its record.
  SKIP          a skipped file stays out until it changes again.
"""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from pathlib import Path

TOOL = Path(__file__).resolve().parent / "follow_source.py"

_failures: list[str] = []
_passed = 0


def check(name: str, condition: bool, detail: str = "") -> None:
    global _passed
    if condition:
        _passed += 1
        print(f"  ok    {name}")
    else:
        _failures.append(f"{name}: {detail}")
        print(f"  FAIL  {name}  {detail}")


def run(vault: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(TOOL), "--vault", str(vault), *args],
                          capture_output=True, text=True)


def run_next(vault: Path, *args: str) -> dict | None:
    proc = run(vault, "next", "--json", *args)
    if proc.returncode != 0:
        raise AssertionError(proc.stderr)
    return json.loads(proc.stdout)


def make_world(tmp: Path) -> tuple[Path, Path, Path]:
    """A vault with two notes, and two analysis folders outside it."""
    vault = tmp / "vault"
    (vault / ".wiki").mkdir(parents=True)
    (vault / "technical").mkdir()
    (vault / "technical" / "orders.md").write_text("---\ntags: [orders]\n---\n# Orders\n\nBody.\n")
    (vault / "technical" / "plain.md").write_text("# Plain\n\nNo frontmatter.\n")
    first = tmp / "repo-a" / "analysis"
    (first / "orders").mkdir(parents=True)
    (first / "orders" / "trace.md").write_text(
        "# Orders module\n\nIntro.\n\n## Endpoints\n\nGET /orders lists orders.\n\n"
        "## Rules\n\nAn order needs a depot.\n\n```\n# not a heading\n```\n")
    (first / "payments").mkdir()
    (first / "payments" / "trace.md").write_text("# Payments\n\nPays.\n")
    second = tmp / "repo-b" / "analysis"
    second.mkdir(parents=True)
    (second / "summary.md").write_text("# Summary\n\nAll of it.\n")
    return vault, first, second


def file_everything(vault: Path) -> int:
    """Play the worker: take `next` until nothing is left, recording every file as filed."""
    count = 0
    while True:
        item = run_next(vault)
        if item is None:
            return count
        done = run(vault, "done", item["repository"], item["file"], "--derived", "technical/orders.md")
        if done.returncode != 0:
            raise AssertionError(done.stderr)
        count += 1


def test_only_changed_sections_come_back() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        vault, first, _second = make_world(Path(tmp))
        run(vault, "add", "wpfe-orders", "--path", str(first))
        item = run_next(vault)
        check("ONLY-CHANGED a new file is handed over whole", item["status"] == "new"
              and "GET /orders" in (vault / item["delta"]).read_text(), json.dumps(item))
        check("ONLY-CHANGED a heading inside a code block is no section",
              not any("not a heading" in key for key in item["sections_new"]), json.dumps(item["sections_new"]))
        filed = file_everything(vault)
        check("ONLY-CHANGED nothing is pending once all are done", run_next(vault) is None, str(filed))

        trace = first / "orders" / "trace.md"
        trace.write_text(trace.read_text().replace("An order needs a depot.", "An order needs a depot and a PIN."))
        item = run_next(vault)
        delta = (vault / item["delta"]).read_text()
        check("ONLY-CHANGED the changed section is named", item["sections_changed"] == ["Orders module > Rules"],
              json.dumps(item))
        check("ONLY-CHANGED the delta holds the new text", "a PIN" in delta, delta)
        check("ONLY-CHANGED the delta leaves the unchanged section out", "GET /orders" not in delta, delta)
        check("ONLY-CHANGED the delta keeps the parent heading", delta.startswith("# Orders module"), delta)
        old = run(vault, "old", "wpfe-orders", "orders/trace.md", "--section", "Orders module > Rules")
        check("ONLY-CHANGED the old text of the section is kept", "needs a depot." in old.stdout, old.stdout)
        full = run_next(vault, "--full")
        check("ONLY-CHANGED --full hands the changed file over whole",
              "GET /orders" in (vault / full["delta"]).read_text(), json.dumps(full))


def test_many_repositories_are_worked_one_file_at_a_time() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        vault, first, second = make_world(Path(tmp))
        run(vault, "add", "wpfe-orders", "--path", str(first))
        run(vault, "add", "wpfe-summary", "--path", str(second), "--module-from", "file")
        item = run_next(vault)
        check("ACROSS next counts every pending file", item["pending_files"] == 3, json.dumps(item))
        run(vault, "done", item["repository"], item["file"], "--derived", "technical/orders.md")
        progress = (vault / ".wiki" / "follow-progress.md").read_text()
        check("ACROSS the progress page counts done files per module", "| orders | 1 of 1 |" in progress
              and "| payments | 0 of 1 |" in progress and "Done: 1 of 3 files." in progress, progress)
        check("ACROSS the progress page names the next file", "Next: wpfe-orders, payments/trace.md" in progress,
              progress)
        check("ACROSS the rule 'file' makes each file its module", "| summary | 0 of 1 |" in progress, progress)
        local = json.loads((vault / ".wiki" / "followed-paths.local.json").read_text())
        settings = (vault / ".wiki" / "followed-sources" / "wpfe-orders" / "source.json").read_text()
        check("ACROSS the folder's path stays in the local file only",
              str(first) in local.values() and str(first) not in settings, settings)


def test_note_names_repository_and_module_never_the_path() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        vault, first, _second = make_world(Path(tmp))
        run(vault, "add", "wpfe-orders", "--path", str(first))
        before = (vault / "technical" / "orders.md").read_text()
        run(vault, "done", "wpfe-orders", "orders/trace.md", "--derived", "technical/orders.md", "technical/plain.md")
        run(vault, "done", "wpfe-orders", "payments/trace.md", "--derived", "technical/orders.md")
        run(vault, "done", "wpfe-orders", "orders/trace.md", "--derived", "technical/orders.md")
        note = (vault / "technical" / "orders.md").read_text()
        check("NO-PATH the note names repository and module",
              "code-sources:\n  - wpfe-orders / orders\n  - wpfe-orders / payments\n" in note, note)
        check("NO-PATH the note never names the analysis file", "trace.md" not in note, note)
        check("NO-PATH the rest of the note is unchanged", note.replace(
            "code-sources:\n  - wpfe-orders / orders\n  - wpfe-orders / payments\n", "") == before, note)
        plain = (vault / "technical" / "plain.md").read_text()
        check("NO-PATH a note with no frontmatter gets one",
              plain == "---\ncode-sources:\n  - wpfe-orders / orders\n---\n# Plain\n\nNo frontmatter.\n", plain)
        checked = run(vault, "check")
        check("NO-PATH check passes", checked.returncode == 0, checked.stdout)
        refused = run(vault, "done", "wpfe-orders", "orders/trace.md", "--derived", "technical/none.md")
        check("NO-PATH a missing note is refused", refused.returncode == 2 and "none.md" in refused.stderr,
              refused.stderr)


def test_removed_file_hands_over_its_notes() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        vault, first, _second = make_world(Path(tmp))
        run(vault, "add", "wpfe-orders", "--path", str(first))
        file_everything(vault)
        (first / "payments" / "trace.md").unlink()
        item = run_next(vault)
        check("REMOVED a removed file is handed over with its notes", item["status"] == "removed"
              and item["notes_it_fed"] == ["technical/orders.md"], json.dumps(item))
        run(vault, "done", "wpfe-orders", "payments/trace.md")
        check("REMOVED done drops its record", run_next(vault) is None, "still pending")


def test_skipped_file_waits_for_a_change() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        vault, first, _second = make_world(Path(tmp))
        run(vault, "add", "wpfe-orders", "--path", str(first))
        run(vault, "skip", "wpfe-orders", "orders/trace.md", "--reason", "only a table of contents")
        item = run_next(vault)
        check("SKIP a skipped file is not handed over", item["file"] == "payments/trace.md", json.dumps(item))
        (first / "orders" / "trace.md").write_text("# Orders module\n\nNew text.\n")
        item = run_next(vault)
        check("SKIP it comes back once it changes", item["file"] == "orders/trace.md", json.dumps(item))


def test_redo_hands_filed_files_back_whole() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        vault, first, _second = make_world(Path(tmp))
        run(vault, "add", "wpfe-orders", "--path", str(first))
        file_everything(vault)
        run(vault, "redo", "wpfe-orders", "orders/trace.md")
        item = run_next(vault)
        check("REDO the file comes back whole", item["status"] == "redo"
              and "GET /orders" in (vault / item["delta"]).read_text(), json.dumps(item))
        run(vault, "done", "wpfe-orders", "orders/trace.md", "--derived", "technical/orders.md")
        check("REDO done clears it", run_next(vault) is None, "still pending")


def main() -> int:
    print("follow_source.py")
    for test in (test_only_changed_sections_come_back, test_many_repositories_are_worked_one_file_at_a_time,
                 test_note_names_repository_and_module_never_the_path, test_removed_file_hands_over_its_notes,
                 test_skipped_file_waits_for_a_change, test_redo_hands_filed_files_back_whole):
        try:
            test()
        except Exception as error:  # a crash is a failure of that test, and the others still run
            _failures.append(f"{test.__name__} raised {error!r}")
            print(f"  ERROR {test.__name__}: {error!r}")
    print()
    if _failures:
        print(f"{len(_failures)} failed, {_passed} passed")
        for line in _failures:
            print(f"  - {line}")
        return 1
    print(f"all {_passed} checks passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
