#!/usr/bin/env python3
"""The resume record of one big source file while it is filed or integrated part by part.

A source over 1000 lines is read in parts. A compaction in the middle of a part loses which pieces
of it were already written, where they went, and what was decided. This script keeps that in
`.wiki/progress/<source-name>.json`, one file per source, so a worker with no memory of the last
hour runs `show` and goes on from its next step.

Growth class: queue. A file exists only while its source is in progress; `done` deletes it, and the
closeout checks that none is left behind.

Usage (every command takes --vault <vault>):
  progress.py start <source> --lines <n>          begin, or say it is already in progress
  progress.py part <source> <first>-<last>        the part now being read
  progress.py unit <source> "<piece>" --note <p>  one piece of the current part written into note p
  progress.py decide <source> "<decision>"        a decision later parts must keep (a term, a folder)
  progress.py report <source> "<item>"            an item for the end report (a contradiction, a gap)
  progress.py part-done <source>                  the current part is filed, second pass included
  progress.py next <source> "<step>"              the next step, in one line
  progress.py show [<source>]                     what is done and what is next; all sources without one
  progress.py done <source>                       the source is filed: delete its progress file
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import tempfile
from datetime import datetime
from pathlib import Path

PROGRESS_PARTS = (".wiki", "progress")


class Refusal(Exception):
    pass


def _progress_dir(vault: Path) -> Path:
    return vault.joinpath(*PROGRESS_PARTS)


def _slug(source: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "-", source.strip().strip("/")).strip("-") or "source"


def _progress_path(vault: Path, source: str) -> Path:
    return _progress_dir(vault) / f"{_slug(source)}.json"


def _now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M")


def _load(vault: Path, source: str) -> dict:
    path = _progress_path(vault, source)
    if not path.exists():
        raise Refusal(f"{source}: no progress file. Start it first:\n  "
                      f"python3 {sys.argv[0]} --vault {vault} start {source} --lines <n>")
    return json.loads(path.read_text(encoding="utf-8"))


def _save(vault: Path, record: dict) -> None:
    """Write the whole record to a temporary file, then put it in place, so a kill never leaves half a file."""

    path = _progress_path(vault, record["source"])
    path.parent.mkdir(parents=True, exist_ok=True)
    record["updated"] = _now()
    handle, temp_name = tempfile.mkstemp(dir=str(path.parent), prefix=".progress-", suffix=".tmp")
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as fh:
            json.dump(record, fh, ensure_ascii=False, indent=1)
        os.replace(temp_name, path)
    except OSError:
        if os.path.exists(temp_name):
            os.unlink(temp_name)
        raise


def _current_part(record: dict) -> dict:
    current = [part for part in record["parts"] if part["state"] == "current"]
    if not current:
        raise Refusal(f"{record['source']}: no part is being read. Name it first: part {record['source']} <first>-<last>")
    return current[0]


def run_start(vault: Path, args: argparse.Namespace) -> int:
    path = _progress_path(vault, args.source)
    if path.exists():
        print(f"{args.source}: already in progress, resume it:")
        return run_show(vault, argparse.Namespace(source=args.source))
    _save(vault, {"source": args.source, "lines": args.lines, "started": _now(), "parts": [],
                  "decisions": [], "report": [], "next": "name the first part"})
    print(f"{args.source}: started, {args.lines} lines")
    return 0


def run_part(vault: Path, args: argparse.Namespace) -> int:
    match = re.fullmatch(r"(\d+)-(\d+)", args.range)
    if not match or int(match.group(1)) > int(match.group(2)):
        raise Refusal(f"{args.range}: a part is <first>-<last>, such as 1-980")
    record = _load(vault, args.source)
    for part in record["parts"]:
        if part["state"] == "current":
            raise Refusal(f"{record['source']}: part {part['range']} is still being read. "
                          f"Finish it first: part-done {record['source']}")
    record["parts"].append({"range": args.range, "state": "current", "units": []})
    record["next"] = f"read lines {args.range} and file them"
    _save(vault, record)
    print(f"{args.source}: part {args.range} started")
    return 0


def run_unit(vault: Path, args: argparse.Namespace) -> int:
    record = _load(vault, args.source)
    part = _current_part(record)
    part["units"].append({"piece": " ".join(args.piece.split()), "note": args.note})
    _save(vault, record)
    print(f"{args.source}: part {part['range']}, piece {len(part['units'])} written into {args.note}")
    return 0


def _append(vault: Path, source: str, key: str, text: str) -> int:
    record = _load(vault, source)
    record[key].append(" ".join(text.split()))
    _save(vault, record)
    print(f"{source}: {key} {len(record[key])} kept")
    return 0


def run_decide(vault: Path, args: argparse.Namespace) -> int:
    return _append(vault, args.source, "decisions", args.text)


def run_report(vault: Path, args: argparse.Namespace) -> int:
    return _append(vault, args.source, "report", args.text)


def run_part_done(vault: Path, args: argparse.Namespace) -> int:
    record = _load(vault, args.source)
    part = _current_part(record)
    part["state"] = "done"
    last = int(part["range"].split("-")[1])
    record["next"] = ("every line is filed: run the file's closing steps, then done"
                      if last >= record["lines"] else f"name the next part, from line {last + 1}")
    _save(vault, record)
    print(f"{args.source}: part {part['range']} done; next: {record['next']}")
    return 0


def run_next(vault: Path, args: argparse.Namespace) -> int:
    record = _load(vault, args.source)
    record["next"] = " ".join(args.text.split())
    _save(vault, record)
    print(f"{args.source}: next: {record['next']}")
    return 0


def _print_record(record: dict) -> None:
    print(f"== {record['source']} ({record['lines']} lines, updated {record['updated']})")
    for part in record["parts"]:
        print(f"  part {part['range']}: {part['state']}, {len(part['units'])} piece(s) written")
        if part["state"] == "current":
            for number, unit in enumerate(part["units"], 1):
                print(f"    {number}. {unit['piece']} -> {unit['note']}")
    for decision in record["decisions"]:
        print(f"  decided: {decision}")
    for item in record["report"]:
        print(f"  for the report: {item}")
    print(f"  NEXT: {record['next']}")


def run_show(vault: Path, args: argparse.Namespace) -> int:
    if args.source:
        _print_record(_load(vault, args.source))
        return 0
    folder = _progress_dir(vault)
    paths = sorted(folder.glob("*.json")) if folder.exists() else []
    if not paths:
        print("no source in progress")
        return 0
    for path in paths:
        _print_record(json.loads(path.read_text(encoding="utf-8")))
    return 0


def run_done(vault: Path, args: argparse.Namespace) -> int:
    path = _progress_path(vault, args.source)
    if not path.exists():
        print(f"{args.source}: no progress file, nothing to clear")
        return 0
    path.unlink()
    print(f"{args.source}: progress file cleared")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="The resume record of one big source file.")
    parser.add_argument("--vault", required=True)
    sub = parser.add_subparsers(dest="command", required=True)
    start = sub.add_parser("start", help="begin a source")
    start.add_argument("source")
    start.add_argument("--lines", type=int, required=True)
    start.set_defaults(run=run_start)
    part = sub.add_parser("part", help="the part now being read")
    part.add_argument("source")
    part.add_argument("range")
    part.set_defaults(run=run_part)
    unit = sub.add_parser("unit", help="one piece of the current part written")
    unit.add_argument("source")
    unit.add_argument("piece")
    unit.add_argument("--note", required=True)
    unit.set_defaults(run=run_unit)
    for name, run, helptext in (("decide", run_decide, "a decision later parts must keep"),
                                ("report", run_report, "an item for the end report"),
                                ("next", run_next, "the next step")):
        command = sub.add_parser(name, help=helptext)
        command.add_argument("source")
        command.add_argument("text")
        command.set_defaults(run=run)
    part_done = sub.add_parser("part-done", help="the current part is filed")
    part_done.add_argument("source")
    part_done.set_defaults(run=run_part_done)
    show = sub.add_parser("show", help="what is done and what is next")
    show.add_argument("source", nargs="?")
    show.set_defaults(run=run_show)
    done = sub.add_parser("done", help="delete the source's progress file")
    done.add_argument("source")
    done.set_defaults(run=run_done)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return args.run(Path(args.vault).expanduser(), args)
    except Refusal as refusal:
        print(f"refused: {refusal}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
