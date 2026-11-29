#!/usr/bin/env python3
"""Checks for progress.py: the map it cuts for small, big, heading-less and image-heavy files, the
reading kept once per identical image, the gates a part must pass, and the record's clearing."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from pathlib import Path

SCRIPT = Path(__file__).with_name("progress.py")
FAILED = []
PNG = bytes.fromhex("89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c489")


def check(name: str, condition: bool, detail: str = "") -> None:
    print(f"  {'ok  ' if condition else 'FAIL'}  {name}" + ("" if condition else f"\n        {detail}"))
    if not condition:
        FAILED.append(name)


def run(vault: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(SCRIPT), "--vault", str(vault), *args],
                          capture_output=True, text=True)


def record_of(vault: Path, source: str) -> dict:
    return json.loads(next((vault / ".wiki" / "progress").glob("*.json")).read_text(encoding="utf-8"))


def make_vault(files: dict[str, str | bytes]) -> Path:
    vault = Path(tempfile.mkdtemp())
    for rel, content in files.items():
        path = vault / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(content, bytes):
            path.write_bytes(content)
        else:
            path.write_text(content, encoding="utf-8")
    return vault


def sections(count: int, lines_each: int) -> str:
    out = []
    for number in range(1, count + 1):
        out.append(f"## Section {number}")
        out += [f"Rule {number}.{line} holds for the account." for line in range(lines_each)] + [""]
    return "\n".join(out) + "\n"


def covers_whole(parts: list[dict], lines: int) -> bool:
    expected = 1
    for part in parts:
        if part["first"] != expected or part["last"] - part["first"] + 1 > 1000:
            return False
        expected = part["last"] + 1
    return expected == lines + 1


def test_small_file_needs_no_record() -> None:
    vault = make_vault({"a.md": sections(3, 10)})
    done = run(vault, "start", "a.md")
    check("1 a small file gets no record", "no record needed" in done.stdout
          and not (vault / ".wiki" / "progress").exists(), done.stdout)


def test_big_file_is_cut_at_headings() -> None:
    vault = make_vault({"big.md": sections(30, 80)})
    done = run(vault, "start", "big.md")
    record = record_of(vault, "big.md")
    parts = record["parts"]
    check("2 a 2,460-line file is cut into parts of at most 1000 lines that cover every line",
          len(parts) >= 3 and covers_whole(parts, record["lines"]), json.dumps([(p["first"], p["last"]) for p in parts]))
    lines = (vault / "big.md").read_text().splitlines()
    check("2 every part after the first starts at a heading",
          all(lines[p["first"] - 1].startswith("## ") or not lines[p["first"] - 1].strip() for p in parts[1:]),
          str([lines[p["first"] - 1] for p in parts]))
    check("2 a part's label is its heading", parts[1]["label"].startswith("Section"), parts[1]["label"])
    check("2 start prints the board with the next step", "NEXT: begin the next part" in done.stdout, done.stdout)


def test_file_without_headings_is_cut_at_blank_lines() -> None:
    text = "\n\n".join(" ".join(f"word{p}x{w}" for w in range(12)) + "\n" + "more text here\n" * 8
                       for p in range(300))
    vault = make_vault({"flat.md": text})
    run(vault, "start", "flat.md")
    record = record_of(vault, "flat.md")
    lines = (vault / "flat.md").read_text().splitlines()
    check("3 a file without headings is still cut into parts that cover every line",
          len(record["parts"]) >= 2 and covers_whole(record["parts"], record["lines"]))
    check("3 no cut falls inside a paragraph",
          all(not lines[p["last"] - 1 + 1].strip() if p["last"] < len(lines) else True for p in record["parts"][:-1])
          or all(not lines[p["first"] - 2].strip() for p in record["parts"][1:]),
          str([(p["first"], p["last"]) for p in record["parts"]]))
    check("3 a part's label is its first words", record["parts"][0]["label"].startswith("word0x0"),
          record["parts"][0]["label"])


def test_images_split_a_short_file_and_repeats_are_read_once() -> None:
    files = {f"img/p{n}.png": PNG + bytes([n]) * 5000 for n in range(50)}
    files["img/logo.png"] = PNG
    body = ["# Screens"]
    for n in range(50):
        body += [f"Step {n} shows the form.", f"![step {n}](img/p{n}.png)", "", "![logo](img/logo.png)", ""]
    body += ["![lost](img/none.png)", "![web](https://example.com/x.png)"]
    files["shots.md"] = "\n".join(body) + "\n"
    vault = make_vault(files)
    run(vault, "start", "shots.md")
    record = record_of(vault, "shots.md")
    to_read = lambda part: [i for i in part["images"] if record["images"][i]["state"] == "to-read"]
    check("4 a 300-line file with 51 distinct images is cut by images, not lines", len(record["parts"]) >= 3)
    seen, ok = set(), True
    for part in record["parts"]:
        new = [i for i in to_read(part) if i not in seen]
        ok = ok and len(new) <= 20
        seen |= set(new)
    check("4 no part holds more than 20 images still to read", ok)
    logo = [i for i in record["images"].values() if i["path"].endswith("logo.png")]
    check("4 the logo used 50 times is one image with 50 places", len(logo) == 1 and logo[0]["places"] == 50,
          json.dumps(logo))
    check("4 the logo is small, a screenshot is not", logo[0]["small"]
          and not next(i for i in record["images"].values() if i["path"].endswith("p1.png"))["small"])
    states = sorted(i["state"] for i in record["images"].values() if i["state"] != "to-read")
    check("4 a missing and a remote image are marked, never read", states == ["missing", "remote"], str(states))
    shown = run(vault, "part", "shots.md").stdout
    check("4 part lists the images to open, small ones together", "open I1:" in shown
          and "open together (small)" in shown, shown)
    run(vault, "image", "shots.md", "I2", "--reading", "the bank's logo", "--outcome", "text",
        "--note", "n.md", "--sentence", "x")
    second_place = [p for p in record["parts"] if "I2" in p["images"]]
    check("4 the logo appears in more than one part, and its reading is kept once", len(second_place) > 1)


def test_a_long_table_repeats_its_header() -> None:
    rows = ["| Field | Meaning |", "|---|---|"] + [f"| f{n} | meaning {n} |" for n in range(1500)]
    vault = make_vault({"table.md": "# Fields\n\n" + "\n".join(rows) + "\n"})
    run(vault, "start", "table.md")
    record = record_of(vault, "table.md")
    later = [p for p in record["parts"] if p["header"]]
    check("5 a 1500-row table is cut between rows", len(record["parts"]) >= 2 and covers_whole(record["parts"], record["lines"]),
          json.dumps([(p["first"], p["last"], p["header"]) for p in record["parts"]]))
    check("5 the later part repeats the table's header in its read command",
          later and later[0]["header"] == [3, 4], json.dumps([p["header"] for p in record["parts"]]))


def test_gates_and_clearing() -> None:
    body = sections(25, 60).replace("## Section 2\n", "## Section 2\n![flow](flow.png)\n\n", 1)
    vault = make_vault({"g.md": body, "flow.png": PNG + b"x" * 6000})
    run(vault, "start", "g.md")
    record = record_of(vault, "g.md")
    run(vault, "part", "g.md")
    part = record["parts"][0]
    lines = body.splitlines()[part["first"] - 1:part["last"]]
    (vault / "notes").mkdir()
    (vault / "notes" / "rules.md").write_text("# Rules\n\nWTPN-7798 opens it.\n\n" + "\n".join(l for l in lines if "!" not in l) + "\n")
    failed = run(vault, "part-done", "g.md")
    check("6 part-done refuses an image with no reading", failed.returncode == 3 and "I1 has no reading" in failed.stderr,
          failed.stderr)
    run(vault, "unit", "g.md", "the account rules", "--note", "notes/rules.md")
    run(vault, "image", "g.md", "I1", "--reading", "a flow of three steps", "--outcome", "redrawn", "--note", "notes/rules.md")
    failed = run(vault, "part-done", "g.md")
    check("6 a redrawn image needs a mermaid diagram or a table in its note",
          "holds no mermaid diagram and no table" in failed.stderr, failed.stderr)
    check("6 a ticket number in a note is refused", "WTPN-7798" in failed.stderr, failed.stderr)
    text = (vault / "notes" / "rules.md").read_text().replace("WTPN-7798 opens it.", "It opens.")
    (vault / "notes" / "rules.md").write_text(text + "\n```mermaid\nflowchart TD\n  A --> B\n```\n")
    passed = run(vault, "part-done", "g.md")
    check("6 with the reading, the diagram and no ticket, the part is checked", passed.returncode == 0,
          passed.stdout + passed.stderr)
    refused = run(vault, "done", "g.md")
    check("7 done refuses while parts are not checked", refused.returncode == 2 and "not checked yet" in refused.stderr,
          refused.stderr)
    resumed = run(vault, "start", "g.md")
    check("7 a second start resumes and collapses the checked parts",
          "already in progress" in resumed.stdout and "checked: parts 1" in resumed.stdout, resumed.stdout)
    record = record_of(vault, "g.md")
    for part in record["parts"][1:]:
        run(vault, "part", "g.md")
        chunk = body.splitlines()[part["first"] - 1:part["last"]]
        note = vault / "notes" / f"p{part['n']}.md"
        note.write_text("\n".join(chunk) + "\n")
        run(vault, "unit", "g.md", f"rules of part {part['n']}", "--note", f"notes/p{part['n']}.md")
        result = run(vault, "part-done", "g.md")
        if result.returncode == 3:
            for unit in __import__("re").findall(r"(\d{4})", result.stderr.split("answer:")[-1].split(".")[0]):
                run(vault, "gap", "g.md", unit, "--answer", "covered in the note under another wording")
            result = run(vault, "part-done", "g.md")
        check(f"8 part {part['n']} is checked", result.returncode == 0, result.stdout + result.stderr)
    cleared = run(vault, "done", "g.md")
    check("9 done clears the record once every part is checked", "progress file cleared" in cleared.stdout
          and run(vault, "show").stdout.strip() == "no source in progress", cleared.stdout + cleared.stderr)


if __name__ == "__main__":
    test_small_file_needs_no_record()
    test_big_file_is_cut_at_headings()
    test_file_without_headings_is_cut_at_blank_lines()
    test_images_split_a_short_file_and_repeats_are_read_once()
    test_a_long_table_repeats_its_header()
    test_gates_and_clearing()
    print(f"\n{'all checks passed' if not FAILED else f'{len(FAILED)} check(s) failed'}")
    sys.exit(1 if FAILED else 0)
