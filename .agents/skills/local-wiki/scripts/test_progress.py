#!/usr/bin/env python3
"""Checks for progress.py: a big source's resume record survives, shows what is next, and is cleared."""

from __future__ import annotations

import subprocess
import sys
import tempfile
from pathlib import Path

SCRIPT = Path(__file__).with_name("progress.py")
FAILED = []


def check(name: str, condition: bool, detail: str = "") -> None:
    print(f"  {'ok  ' if condition else 'FAIL'}  {name}" + ("" if condition else f"\n        {detail}"))
    if not condition:
        FAILED.append(name)


def run(vault: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(SCRIPT), "--vault", str(vault), *args],
                          capture_output=True, text=True)


def test_a_source_is_resumed_and_cleared() -> None:
    vault = Path(tempfile.mkdtemp())
    source = ".input/confluence/big page.md"
    check("1 start succeeds", run(vault, "start", source, "--lines", "2400").returncode == 0)
    check("1 the record lives in .wiki/progress/",
          (vault / ".wiki" / "progress" / ".input-confluence-big-page.md.json").exists(),
          str(list((vault / ".wiki").rglob("*"))))
    run(vault, "part", source, "1-980")
    run(vault, "unit", source, "account opening steps", "--note", "processes/onboarding.md")
    run(vault, "decide", source, "the page's KYC is written as identity check")
    run(vault, "report", source, "the page's limit contradicts limits.md")
    shown = run(vault, "show", source).stdout
    check("2 show names the written piece and its note",
          "1. account opening steps -> processes/onboarding.md" in shown, shown)
    check("2 show keeps the decision and the report item",
          "decided: the page's KYC is written as identity check" in shown
          and "for the report: the page's limit contradicts limits.md" in shown, shown)
    check("2 show says the next step", "NEXT: read lines 1-980 and file them" in shown, shown)
    second = run(vault, "part", source, "981-1900")
    check("3 a second part is refused while the first is still being read", second.returncode == 2, second.stderr)
    run(vault, "part-done", source)
    check("3 after a part is done, next names the following line",
          "NEXT: name the next part, from line 981" in run(vault, "show").stdout)
    again = run(vault, "start", source, "--lines", "2400")
    check("4 a second start resumes instead of starting over",
          "already in progress" in again.stdout and "part 1-980: done" in again.stdout, again.stdout)
    run(vault, "part", source, "981-2400")
    run(vault, "part-done", source)
    check("5 after the last part, next says to close the file",
          "every line is filed" in run(vault, "show", source).stdout)
    cleared = run(vault, "done", source)
    check("6 done clears the progress file",
          "progress file cleared" in cleared.stdout
          and not list((vault / ".wiki" / "progress").glob("*.json")), cleared.stdout)
    check("6 show then says nothing is in progress", run(vault, "show").stdout.strip() == "no source in progress")


def test_a_piece_needs_a_part() -> None:
    vault = Path(tempfile.mkdtemp())
    run(vault, "start", "a.md", "--lines", "1500")
    refused = run(vault, "unit", "a.md", "x", "--note", "n.md")
    check("7 a piece before any part is refused", refused.returncode == 2 and "no part is being read" in refused.stderr,
          refused.stderr)
    missing = run(vault, "show", "b.md")
    check("7 an unknown source is refused with the start command",
          missing.returncode == 2 and "start b.md --lines" in missing.stderr, missing.stderr)


if __name__ == "__main__":
    test_a_source_is_resumed_and_cleared()
    test_a_piece_needs_a_part()
    print(f"\n{'all checks passed' if not FAILED else f'{len(FAILED)} check(s) failed'}")
    sys.exit(1 if FAILED else 0)
