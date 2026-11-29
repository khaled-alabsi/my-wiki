#!/usr/bin/env python3
"""The map and resume record of one big source file while it is filed or integrated part by part.

`start` reads the source itself and cuts it into parts, so the worker never reads the whole file and
never decides where a part ends. A part holds at most 1000 lines and at most 20 images still to read;
it ends at a heading when it can, otherwise at a blank line, never inside a code block or a diagram,
and never between an image and the paragraphs around it. A table too long for one part is cut
between rows, its header repeated. Every image is opened and read: an identical picture (same bytes)
is read once and its reading is used at every place it appears, and small images are listed together
so several are opened in one look. A part counts as checked only when its gates pass: every image has
a reading and an outcome with evidence in a note, every diagram became mermaid that validates, every
line the coverage check flags has an answer, and no note holds a ticket number.

The record is `.wiki/progress/<source-name>.json`, written only by this script. Growth class: queue;
`done` deletes it once every part is checked.

Usage (every command takes --vault <vault>):
  progress.py start <source>                       build the map; a small file needs no record
  progress.py part <source>                        begin the next part: prints its read command and images
  progress.py image <source> <id> --reading "<what it shows>" --outcome redrawn|kept|text --note <p>
                    [--sentence "<the note's sentence that already says it>"]   (--sentence for text)
  progress.py unit <source> "<piece>" --note <p>   one piece of the current part written into note p
  progress.py gap <source> <unit-number> --answer "<where it is now, or why it is covered>"
  progress.py decide <source> "<decision>"         a decision later parts must keep
  progress.py report <source> "<item>"             an item for the end report
  progress.py part-done <source>                   run the gates; the part is checked when all pass
  progress.py show [<source>] [--decisions]        a short board: what is done and the next step
  progress.py done <source>                        every part is checked: delete the record
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
from datetime import datetime
from pathlib import Path

LINES_MAX = 1000
IMAGES_MAX = 20                       # images still to read in one part
SMALL_IMAGE_BYTES = 4096              # listed together, so several are opened in one look
DIAGRAM_LANGS = {"mermaid", "plantuml", "puml", "drawio", "dot", "graphviz"}
SHOWN_DECISIONS = 10
SHOWN_WAITING = 3
TICKET_RE = re.compile(r"\b[A-Z][A-Z0-9]{1,9}-\d{1,6}\b")
IMAGE_RES = (re.compile(r"!\[[^\]]*\]\(\s*<?([^)\s>]+)>?(?:\s+\"[^\"]*\")?\s*\)"),
             re.compile(r"<img\b[^>]*\bsrc=[\"']([^\"']+)[\"']", re.I),
             re.compile(r"!\[\[([^\]|#]+)"))
FENCE_RE = re.compile(r"^\s*(`{3,}|~{3,})\s*([\w+-]*)")
HEADING_RE = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$")
MACRO_DIAGRAM_RE = re.compile(r"ac:name=[\"'](gliffy|drawio)", re.I)
HERE = Path(__file__).resolve().parent


class Refusal(Exception):
    pass


# --- the record ---------------------------------------------------------------------------------

def _slug(source: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "-", source.strip().strip("/")).strip("-") or "source"


def _record_path(vault: Path, source: str) -> Path:
    return vault / ".wiki" / "progress" / f"{_slug(source)}.json"


def _now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M")


def _load(vault: Path, source: str) -> dict:
    path = _record_path(vault, source)
    if not path.exists():
        raise Refusal(f"{source}: no progress record. Build its map first: start {source}")
    return json.loads(path.read_text(encoding="utf-8"))


def _save(vault: Path, record: dict) -> None:
    """Write the whole record to a temporary file, then put it in place, so a kill never leaves half a file."""

    path = _record_path(vault, record["source"])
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


def _hash_file(path: Path) -> str:
    digest = hashlib.sha1()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 16), b""):
            digest.update(chunk)
    return digest.hexdigest()


# --- reading the source into blocks -------------------------------------------------------------

def _find_image(source_path: Path, raw: str) -> Path | None:
    raw = raw.split("?")[0].split("#")[0]
    candidate = (source_path.parent / raw).resolve()
    if candidate.is_file():
        return candidate
    if "/" not in raw:
        for found in source_path.parent.rglob(raw):
            if found.is_file():
                return found
    return None


def _read_blocks(lines: list[str]) -> list[dict]:
    """Blocks the cutter never splits (except an oversized table or block): a heading, a paragraph,
    a fenced block, a table. Blank lines belong to no block."""

    blocks, index = [], 0
    while index < len(lines):
        line = lines[index]
        if not line.strip():
            index += 1
            continue
        start = index
        heading = HEADING_RE.match(line)
        fence = FENCE_RE.match(line)
        if heading:
            blocks.append({"kind": "heading", "first": start, "last": start,
                           "level": len(heading.group(1)), "text": heading.group(2)})
            index += 1
            continue
        if fence:
            marker, lang = fence.group(1), fence.group(2).lower()
            index += 1
            while index < len(lines) and not lines[index].strip().startswith(marker):
                index += 1
            body = "\n".join(lines[start:index + 1])
            is_diagram = lang in DIAGRAM_LANGS or "@startuml" in body or "mxGraphModel" in body
            blocks.append({"kind": "diagram" if is_diagram else "code", "first": start,
                           "last": min(index, len(lines) - 1)})
            index += 1
            continue
        if line.lstrip().startswith("|"):
            while index + 1 < len(lines) and lines[index + 1].lstrip().startswith("|"):
                index += 1
            has_header = start + 1 <= index and re.match(r"^\s*\|?\s*:?-{3,}", lines[start + 1] or "")
            blocks.append({"kind": "table", "first": start, "last": index,
                           "header": [start, start + 1] if has_header else None})
            index += 1
            continue
        while (index + 1 < len(lines) and lines[index + 1].strip()
               and not HEADING_RE.match(lines[index + 1]) and not FENCE_RE.match(lines[index + 1])
               and not lines[index + 1].lstrip().startswith("|")):
            index += 1
        blocks.append({"kind": "paragraph", "first": start, "last": index})
        index += 1
    return blocks


def _scan_images(source_path: Path, lines: list[str], blocks: list[dict], images: dict) -> None:
    """Give each block its image places, each picture one id by its bytes, and each diagram macro a count."""

    by_key = {}
    for image_id, image in images.items():
        by_key[image["key"]] = image_id
    for block in blocks:
        block["places"], block["macros"] = [], 0
        for number in range(block["first"], block["last"] + 1):
            text = lines[number]
            block["macros"] += len(MACRO_DIAGRAM_RE.findall(text))
            for pattern in IMAGE_RES:
                for match in pattern.finditer(text):
                    raw = match.group(1).strip()
                    remote = raw.startswith(("http://", "https://", "data:"))
                    found = None if remote else _find_image(source_path, raw)
                    key = _hash_file(found) if found else f"{'remote' if remote else 'missing'}:{raw}"
                    if key not in by_key:
                        image_id = f"I{len(images) + 1}"
                        by_key[key] = image_id
                        images[image_id] = {
                            "key": key, "path": str(found) if found else raw,
                            "state": "to-read" if found else ("remote" if remote else "missing"),
                            "small": bool(found and found.stat().st_size < SMALL_IMAGE_BYTES),
                            "places": 0, "reading": "", "outcome": "", "note": "", "sentence": ""}
                    images[by_key[key]]["places"] += 1
                    block["places"].append({"line": number + 1, "id": by_key[key]})


def _new_ids(block: dict, images: dict, seen: set) -> set:
    return {p["id"] for p in block["places"] if images[p["id"]]["state"] == "to-read" and p["id"] not in seen}


def _split_oversized(block: dict, images: dict, seen: set) -> list[dict]:
    """A block over a limit is cut by lines (a table between rows, its header kept) into chunks."""

    chunks, start = [], block["first"]
    header = block.get("header")
    while start <= block["last"]:
        end, new = start, set()
        while end <= block["last"] and end - start < LINES_MAX - 2:
            line_new = {p["id"] for p in block["places"] if p["line"] == end + 1
                        and images[p["id"]]["state"] == "to-read" and p["id"] not in seen | new}
            if new and len(new | line_new) > IMAGES_MAX:
                break
            new |= line_new
            end += 1
        end = max(end - 1, start)
        chunk = dict(block, first=start, last=end,
                     places=[p for p in block["places"] if start + 1 <= p["line"] <= end + 1],
                     repeat_header=header if header and chunks else None)
        chunks.append(chunk)
        seen |= new
        start = end + 1
    return chunks


def _cut_parts(blocks: list[dict], images: dict) -> list[list[dict]]:
    parts, current, seen = [], [], set()

    def size(group):
        return (group[-1]["last"] - group[0]["first"] + 1) if group else 0

    def new_count(group):
        found = set()
        for block in group:
            found |= _new_ids(block, images, seen | found)
        return len(found)

    def best_cut(group):
        """Where to end the group: the last heading in its second half, else the last boundary with no
        image on either side, else the end."""
        half = size(group) / 2
        for k in range(len(group) - 1, 0, -1):
            if group[k]["kind"] == "heading" and group[k - 1]["last"] - group[0]["first"] >= half:
                return k
        for k in range(len(group) - 1, 0, -1):
            if not group[k]["places"] and not group[k - 1]["places"]:
                return k
        return len(group)

    for block in blocks:
        alone_lines = block["last"] - block["first"] + 1
        if alone_lines > LINES_MAX or len(_new_ids(block, images, seen)) > IMAGES_MAX:
            if current:
                parts.append(current)
                for b in current:
                    seen |= _new_ids(b, images, seen)
                current = []
            for chunk in _split_oversized(block, images, seen):
                parts.append([chunk])
            continue
        trial = current + [block]
        while current and (size(trial) > LINES_MAX or new_count(trial) > IMAGES_MAX):
            k = best_cut(current)
            parts.append(current[:k])
            for b in current[:k]:
                seen |= _new_ids(b, images, seen)
            current = current[k:]
            trial = current + [block]
        current = trial
    if current:
        parts.append(current)
    return parts


def _label(lines: list[str], group: list[dict], path_at_start: list[str]) -> str:
    if path_at_start:
        return " > ".join(path_at_start)
    first = next((b for b in group if b["kind"] == "paragraph"), group[0])
    words = " ".join(lines[first["first"]].split()[:8])
    return words or f"lines {group[0]['first'] + 1}-{group[-1]['last'] + 1}"


def build_map(vault: Path, source: str) -> dict | None:
    source_path = (vault / source) if not Path(source).is_absolute() else Path(source)
    if not source_path.is_file():
        raise Refusal(f"{source}: no such file")
    lines = source_path.read_text(encoding="utf-8", errors="replace").splitlines()
    blocks = _read_blocks(lines)
    images: dict = {}
    _scan_images(source_path, lines, blocks, images)
    to_read = sum(1 for image in images.values() if image["state"] == "to-read")
    if len(lines) <= LINES_MAX and to_read <= IMAGES_MAX:
        return None
    groups = _cut_parts(blocks, images)
    parts, stack, block_index = [], [], 0
    previous_last = -1
    for number, group in enumerate(groups, 1):
        while block_index < len(blocks) and blocks[block_index]["first"] < group[0]["first"]:
            if blocks[block_index]["kind"] == "heading":
                level = blocks[block_index]["level"]
                stack = [h for h in stack if h[0] < level] + [(level, blocks[block_index]["text"])]
            block_index += 1
        path_at_start = [text for _level, text in stack]
        if group[0]["kind"] == "heading":
            level = group[0]["level"]
            path_at_start = [t for lv, t in stack if lv < level] + [group[0]["text"]]
        first = previous_last + 1
        last = group[-1]["last"] if number < len(groups) else len(lines) - 1
        header = group[0].get("repeat_header")
        places = [p for block in group for p in block["places"]]
        parts.append({
            "n": number, "first": first + 1, "last": last + 1, "label": _label(lines, group, path_at_start),
            "header": [header[0] + 1, header[1] + 1] if header else None,
            "images": sorted({p["id"] for p in places}, key=lambda i: int(i[1:])),
            "places": len(places),
            "diagrams": sum(1 for b in group if b["kind"] == "diagram") + sum(b["macros"] for b in group),
            "tables": sum(1 for b in group if b["kind"] == "table"),
            "state": "waiting", "units": [], "gaps": {}, "failed": []})
        previous_last = last
    first_part = {}
    for part in parts:
        for image_id in part["images"]:
            first_part.setdefault(image_id, part["n"])
    for image_id, image in images.items():
        image["first_part"] = first_part.get(image_id, 0)
    return {"source": source, "lines": len(lines), "started": _now(), "parts": parts, "images": images,
            "decisions": [], "report": [], "source_hash": _hash_file(source_path)}


# --- the commands -------------------------------------------------------------------------------

def _current(record: dict) -> dict:
    for part in record["parts"]:
        if part["state"] == "reading":
            return part
    raise Refusal(f"{record['source']}: no part is being read. Begin the next one: part {record['source']}")


def _read_command(record: dict, part: dict) -> str:
    ranges = (f"{part['header'][0]},{part['header'][1]}p;" if part["header"] else "") + f"{part['first']},{part['last']}p"
    return f"sed -n '{ranges}' '{record['source']}'"


def _to_open(record: dict, part: dict) -> list[str]:
    return [image_id for image_id in part["images"]
            if record["images"][image_id]["state"] == "to-read" and not record["images"][image_id]["reading"]]


def run_start(vault: Path, args: argparse.Namespace) -> int:
    if _record_path(vault, args.source).exists():
        print(f"{args.source}: already in progress, resume it:")
        return run_show(vault, argparse.Namespace(source=args.source, decisions=False))
    record = build_map(vault, args.source)
    if record is None:
        print(f"{args.source}: small file ({LINES_MAX} lines or less, {IMAGES_MAX} images or less): "
              "no record needed, file it in one go")
        return 0
    _save(vault, record)
    to_read = sum(1 for image in record["images"].values() if image["state"] == "to-read")
    places = sum(image["places"] for image in record["images"].values())
    print(f"{args.source}: {record['lines']} lines, {len(record['parts'])} parts, "
          f"{places} image places, {to_read} distinct images to read")
    return run_show(vault, argparse.Namespace(source=args.source, decisions=False))


def run_part(vault: Path, args: argparse.Namespace) -> int:
    record = _load(vault, args.source)
    for part in record["parts"]:
        if part["state"] == "reading":
            raise Refusal(f"part {part['n']} is still being read. Finish it first: part-done {args.source}")
    waiting = [part for part in record["parts"] if part["state"] == "waiting"]
    if not waiting:
        raise Refusal(f"{args.source}: every part is begun; run done once all are checked")
    part = waiting[0]
    part["state"] = "reading"
    _save(vault, record)
    print(f"part {part['n']} of {len(record['parts'])}: {part['label']} (lines {part['first']}-{part['last']})")
    print(f"  read: {_read_command(record, part)}")
    _print_images(record, part)
    return 0


def _print_images(record: dict, part: dict) -> None:
    to_open = _to_open(record, part)
    small = [i for i in to_open if record["images"][i]["small"]]
    large = [i for i in to_open if not record["images"][i]["small"]]
    for image_id in large:
        print(f"  open {image_id}: {record['images'][image_id]['path']}")
    if small:
        print(f"  open together (small): " + ", ".join(f"{i} {record['images'][i]['path']}" for i in small))
    reused = [i for i in part["images"] if record["images"][i]["reading"] and i not in to_open]
    if reused:
        print(f"  already read, reuse the reading: {', '.join(reused)}")
    lost = [i for i in part["images"] if record["images"][i]["state"] in ("missing", "remote")]
    if lost:
        print("  not readable (goes to the report): "
              + ", ".join(f"{i} {record['images'][i]['state']} {record['images'][i]['path']}" for i in lost))


def run_image(vault: Path, args: argparse.Namespace) -> int:
    record = _load(vault, args.source)
    image = record["images"].get(args.id)
    if image is None:
        raise Refusal(f"{args.id}: no such image in {args.source}")
    if args.outcome == "text" and not args.sentence:
        raise Refusal("--outcome text needs --sentence: the note's sentence that already says what the image shows")
    image.update(reading=" ".join(args.reading.split()), outcome=args.outcome, note=args.note,
                 sentence=" ".join((args.sentence or "").split()))
    _save(vault, record)
    print(f"{args.id}: read, {args.outcome} -> {args.note} ({image['places']} place(s) use this reading)")
    return 0


def run_unit(vault: Path, args: argparse.Namespace) -> int:
    record = _load(vault, args.source)
    part = _current(record)
    part["units"].append({"piece": " ".join(args.piece.split()), "note": args.note})
    _save(vault, record)
    print(f"part {part['n']}: piece {len(part['units'])} written into {args.note}")
    return 0


def run_gap(vault: Path, args: argparse.Namespace) -> int:
    record = _load(vault, args.source)
    part = _current(record)
    part["gaps"][f"{int(args.unit):04d}"] = " ".join(args.answer.split())
    _save(vault, record)
    print(f"part {part['n']}: unit {int(args.unit):04d} answered")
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


# --- the gates ----------------------------------------------------------------------------------

def _note_text(vault: Path, note: str) -> str | None:
    path = vault / note
    return path.read_text(encoding="utf-8", errors="replace") if path.is_file() else None


def _flat(text: str) -> str:
    return " ".join(text.split()).casefold()


def _gate_images(vault: Path, record: dict, part: dict) -> list[str]:
    failures = []
    for image_id in part["images"]:
        image = record["images"][image_id]
        if image["state"] != "to-read":
            continue
        if not image["reading"]:
            failures.append(f"{image_id} has no reading: open {image['path']}, then run image")
            continue
        text = _note_text(vault, image["note"])
        if text is None:
            failures.append(f"{image_id}: its note {image['note']} does not exist")
        elif image["outcome"] == "redrawn" and "```mermaid" not in text and not re.search(r"^\s*\|", text, re.M):
            failures.append(f"{image_id}: redrawn, but {image['note']} holds no mermaid diagram and no table")
        elif image["outcome"] == "kept" and Path(image["path"]).name not in text:
            failures.append(f"{image_id}: kept, but {image['note']} does not link {Path(image['path']).name}")
        elif image["outcome"] == "text" and _flat(image["sentence"]) not in _flat(text):
            failures.append(f"{image_id}: the sentence it names is not in {image['note']}")
    return failures


def _part_notes(record: dict, part: dict) -> list[str]:
    notes = [unit["note"] for unit in part["units"]]
    notes += [record["images"][i]["note"] for i in part["images"] if record["images"][i]["note"]]
    return sorted(set(notes))


def _gate_diagrams(vault: Path, record: dict, part: dict) -> list[str]:
    notes = [n for n in _part_notes(record, part) if (_note_text(vault, n) or "").count("```mermaid")]
    if part["diagrams"] and not notes:
        return [f"the part holds {part['diagrams']} diagram(s), and no note written for it holds a mermaid diagram"]
    if not notes:
        return []
    done = subprocess.run([sys.executable, str(HERE / "mermaid_validator.py"), "--quiet",
                           *[str(vault / n) for n in notes]], capture_output=True, text=True)
    return [] if done.returncode == 0 else [f"mermaid validator failed: {(done.stdout + done.stderr).strip()[:600]}"]


def _gate_coverage(vault: Path, record: dict, part: dict) -> list[str]:
    source_path = vault / record["source"] if not Path(record["source"]).is_absolute() else Path(record["source"])
    lines = source_path.read_text(encoding="utf-8", errors="replace").splitlines()
    work = vault / ".wiki" / ".second-pass"
    work.mkdir(parents=True, exist_ok=True)
    cut = work / f"{_slug(record['source'])}.part-{part['n']}.md"
    units = work / f"{_slug(record['source'])}.part-{part['n']}.units.md"
    cut.write_text("\n".join(lines[part["first"] - 1:part["last"]]) + "\n", encoding="utf-8")
    script = str(HERE / "extract_units.py")
    subprocess.run([sys.executable, script, "extract", str(cut), "--out", str(units)], capture_output=True, text=True)
    notes = [str(vault / n) for n in _part_notes(record, part) if (vault / n).is_file()]
    if not notes:
        flagged = re.findall(r"^(\d{4})", units.read_text(encoding="utf-8"), re.M) if units.exists() else []
    else:
        done = subprocess.run([sys.executable, script, "cover", "--units", str(units), "--notes", *notes,
                               "--limit", "100000"], capture_output=True, text=True)
        flagged = re.findall(r"^(\d{4}) UNCOVERED", done.stdout, re.M)
    open_units = [u for u in flagged if u not in part["gaps"]]
    if not open_units:
        cut.unlink(missing_ok=True)
        units.unlink(missing_ok=True)
        return []
    return [f"{len(open_units)} unit(s) the coverage check flags have no answer: {', '.join(open_units[:15])}"
            f"{' ...' if len(open_units) > 15 else ''}. Read them in {units}, write what is missing, then gap"]


def _gate_tickets(vault: Path, record: dict, part: dict) -> list[str]:
    failures = []
    for note in _part_notes(record, part):
        text = _note_text(vault, note) or ""
        prose = re.sub(r"```.*?```", "", text, flags=re.S)
        found = sorted(set(TICKET_RE.findall(prose)))
        if found:
            failures.append(f"{note} holds ticket number(s) {', '.join(found[:5])}: remove them")
    return failures


def run_part_done(vault: Path, args: argparse.Namespace) -> int:
    record = _load(vault, args.source)
    part = _current(record)
    failures = (_gate_images(vault, record, part) + _gate_diagrams(vault, record, part)
                + _gate_tickets(vault, record, part) + _gate_coverage(vault, record, part))
    part["failed"] = failures
    if failures:
        _save(vault, record)
        print(f"part {part['n']} is not checked yet:", file=sys.stderr)
        for failure in failures:
            print(f"  - {failure}", file=sys.stderr)
        return 3
    part["state"] = "checked"
    _save(vault, record)
    print(f"part {part['n']} checked: images, diagrams, tickets and coverage all pass")
    return 0


# --- show and done ------------------------------------------------------------------------------

def _collapse(numbers: list[int]) -> str:
    runs, start = [], None
    for index, number in enumerate(numbers):
        if start is None:
            start = number
        if index + 1 == len(numbers) or numbers[index + 1] != number + 1:
            runs.append(f"{start}" if start == number else f"{start}-{number}")
            start = None
    return ", ".join(runs)


def _next_step(record: dict) -> str:
    reading = [p for p in record["parts"] if p["state"] == "reading"]
    if reading:
        part = reading[0]
        if _to_open(record, part):
            return f"open the images listed above and run image for each; then file the part and run part-done"
        if part["failed"]:
            return "fix what part-done listed, then run part-done again"
        return f"file lines {part['first']}-{part['last']} ({_read_command(record, part)}), then run part-done"
    if any(p["state"] == "waiting" for p in record["parts"]):
        return f"begin the next part: progress.py part '{record['source']}'"
    return "every part is checked: run the file's closing steps, then progress.py done"


def _print_record(vault: Path, record: dict, all_decisions: bool) -> None:
    parts = record["parts"]
    checked = [p["n"] for p in parts if p["state"] == "checked"]
    print(f"== {record['source']}: {record['lines']} lines, {len(parts)} parts, {len(checked)} checked "
          f"(updated {record['updated']})")
    source_path = vault / record["source"] if not Path(record["source"]).is_absolute() else Path(record["source"])
    if source_path.is_file() and _hash_file(source_path) != record["source_hash"]:
        print("  warning: the source changed since its map was built; the line ranges may be off")
    if checked:
        print(f"  checked: parts {_collapse(checked)}")
    for part in parts:
        if part["state"] != "reading":
            continue
        print(f"  NOW part {part['n']}: {part['label']} (lines {part['first']}-{part['last']}, "
              f"{part['places']} image place(s), {part['diagrams']} diagram(s), {part['tables']} table(s))")
        print(f"    read: {_read_command(record, part)}")
        for number, unit in enumerate(part["units"], 1):
            print(f"    {number}. {unit['piece']} -> {unit['note']}")
        _print_images(record, part)
        for failure in part["failed"]:
            print(f"    failed: {failure}")
    for part in [p for p in parts if p["state"] == "waiting"][:SHOWN_WAITING]:
        print(f"  waiting part {part['n']}: {part['label']} (lines {part['first']}-{part['last']}, "
              f"{len(_to_open(record, part))} image(s) to read)")
    decisions = record["decisions"] if all_decisions else record["decisions"][-SHOWN_DECISIONS:]
    for decision in decisions:
        print(f"  decided: {decision}")
    if len(record["decisions"]) > len(decisions):
        print(f"  ... and {len(record['decisions']) - len(decisions)} earlier decision(s): show --decisions")
    if record["report"]:
        print(f"  for the report: {len(record['report'])} item(s)")
    print(f"  NEXT: {_next_step(record)}")


def run_show(vault: Path, args: argparse.Namespace) -> int:
    if args.source:
        _print_record(vault, _load(vault, args.source), args.decisions)
        return 0
    folder = vault / ".wiki" / "progress"
    paths = sorted(folder.glob("*.json")) if folder.exists() else []
    if not paths:
        print("no source in progress")
        return 0
    for path in paths:
        _print_record(vault, json.loads(path.read_text(encoding="utf-8")), args.decisions)
    return 0


def run_done(vault: Path, args: argparse.Namespace) -> int:
    path = _record_path(vault, args.source)
    if not path.exists():
        print(f"{args.source}: no progress record, nothing to clear")
        return 0
    record = json.loads(path.read_text(encoding="utf-8"))
    open_parts = [p["n"] for p in record["parts"] if p["state"] != "checked"]
    if open_parts:
        raise Refusal(f"{args.source}: parts {_collapse(open_parts)} are not checked yet")
    for item in record["report"]:
        print(f"  for the report: {item}")
    lost = [i for i, image in record["images"].items() if image["state"] in ("missing", "remote")]
    if lost:
        print(f"  for the report: {len(lost)} image(s) could not be opened: "
              + ", ".join(record["images"][i]["path"] for i in lost[:20]))
    path.unlink()
    print(f"{args.source}: progress file cleared")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="The map and resume record of one big source file.")
    parser.add_argument("--vault", required=True)
    sub = parser.add_subparsers(dest="command", required=True)
    for name, run in (("start", run_start), ("part", run_part), ("part-done", run_part_done), ("done", run_done)):
        command = sub.add_parser(name)
        command.add_argument("source")
        command.set_defaults(run=run)
    image = sub.add_parser("image")
    image.add_argument("source")
    image.add_argument("id")
    image.add_argument("--reading", required=True)
    image.add_argument("--outcome", choices=["redrawn", "kept", "text"], required=True)
    image.add_argument("--note", required=True)
    image.add_argument("--sentence")
    image.set_defaults(run=run_image)
    unit = sub.add_parser("unit")
    unit.add_argument("source")
    unit.add_argument("piece")
    unit.add_argument("--note", required=True)
    unit.set_defaults(run=run_unit)
    gap = sub.add_parser("gap")
    gap.add_argument("source")
    gap.add_argument("unit")
    gap.add_argument("--answer", required=True)
    gap.set_defaults(run=run_gap)
    for name, run in (("decide", run_decide), ("report", run_report)):
        command = sub.add_parser(name)
        command.add_argument("source")
        command.add_argument("text")
        command.set_defaults(run=run)
    show = sub.add_parser("show")
    show.add_argument("source", nargs="?")
    show.add_argument("--decisions", action="store_true")
    show.set_defaults(run=run_show)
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
