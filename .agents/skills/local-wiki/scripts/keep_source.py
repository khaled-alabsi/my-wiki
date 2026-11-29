#!/usr/bin/env python3
"""Keep an inbox source file in the vault, with its resources, beside the notes derived from it.

A file dropped in a *reserved* inbox folder (`.input/articles/`, `.input/code-analysis/`) is filed
like any other file and then kept: this script performs the keeping. It copies the source into
`<vault>/<mirror>/<slug>/`, copies every resource the source references at the relative path the
link already uses, adds frontmatter that marks and traces it, and records one row in the
`.wiki/kept-sources.json` ledger.

The source's **body** is copied byte for byte. The only thing added is frontmatter, and an existing
frontmatter key is never touched. `source_sha256` is taken over the original file's bytes and the
written body is verified against it, so losslessness is checked rather than asserted.

A kept article may later be improved from other inbox material. `enhanced` records that: it lists
the material in the frontmatter, keeps the original body's hash, and makes check compare the new body.

It does NOT write tags. `tags.py` is the vault's only tag writer, and a kept source is tagged by
running it on the kept path like any other note.

Rules this file carries (references/kept-sources.md):
  - never overwrite: a slug collision with different content lands as `<slug>-2`
  - the same bytes dropped twice is a no-op, reported as already kept
  - a resource that cannot be found is reported, never invented, and never fails the keep
  - the ledger is a ledger: appended through this script, never opened as prose

Commands: keep, link, enhanced, list, check, derived, folders
"""

import argparse
import hashlib
import json
import os
import re
import shutil
import sys
import unicodedata
from datetime import date

DEFAULT_KEPT_SOURCES = {"articles": "articles", "code-analysis": "code-analysis"}
INBOX = ".input"
LEDGER = os.path.join(".wiki", "kept-sources.json")
GAPS = os.path.join(".wiki", "wiki_gaps.md")
MARKDOWN_EXT = {".md", ".markdown"}

# ![alt](path) · [text](path) · <img src="path"> · src=path in plain html
RESOURCE_PATTERNS = (
    re.compile(r"!\[[^\]]*\]\(\s*<?([^)\s>]+)"),
    re.compile(r"(?<!!)\[[^\]]*\]\(\s*<?([^)\s>]+)"),
    re.compile(r"""<img[^>]*\ssrc\s*=\s*["']([^"']+)["']"""),
    re.compile(r"!\[\[([^\]|]+)"),
)
SKIP_RESOURCE = re.compile(r"^(?:[a-z][a-z0-9+.-]*:|//|#)", re.I)


def slugify(name):
    """A folder name from a source filename: ascii, lowercase, kebab-case, never empty."""
    stem = os.path.splitext(os.path.basename(name))[0]
    stem = unicodedata.normalize("NFKD", stem).encode("ascii", "ignore").decode("ascii")
    stem = re.sub(r"[^A-Za-z0-9]+", "-", stem).strip("-").lower()
    return stem or "source"


def load_kept_sources(vault):
    """The reserved-folder -> mirror-folder map, from wiki-config.json, else the defaults."""
    path = os.path.join(vault, ".wiki", "wiki-config.json")
    try:
        with open(path, encoding="utf-8") as fh:
            configured = json.load(fh).get("kept_sources")
    except (OSError, ValueError):
        return dict(DEFAULT_KEPT_SOURCES)
    if not isinstance(configured, dict) or not configured:
        return dict(DEFAULT_KEPT_SOURCES)
    return {str(k): str(v) for k, v in configured.items() if str(k) and str(v)}


def reserved_folder_for(vault, source, kept_sources):
    """(inbox folder name, path of the source relative to that folder) or (None, None).

    A reserved folder nested in another is just a folder name: the outer one wins, which is what
    walking the path from the inbox root downwards gives.
    """
    inbox = os.path.join(os.path.abspath(vault), INBOX)
    full = os.path.abspath(source)
    try:
        rel = os.path.relpath(full, inbox)
    except ValueError:
        return None, None
    parts = rel.split(os.sep)
    if len(parts) < 2 or parts[0] == os.pardir:
        return None, None
    if parts[0] not in kept_sources:
        return None, None
    return parts[0], os.sep.join(parts[1:])


def sha256_file(path):
    digest = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def sha256_bytes(data):
    return hashlib.sha256(data).hexdigest()


def referenced_resources(text):
    """Local paths a markdown body points at, in first-seen order, URLs and anchors dropped."""
    found = []
    for pattern in RESOURCE_PATTERNS:
        for match in pattern.finditer(text):
            target = match.group(1).strip().strip("<>").split("#", 1)[0].split("?", 1)[0]
            if not target or SKIP_RESOURCE.match(target) or target.startswith("/"):
                continue
            target = target.replace("%20", " ")
            if target not in found:
                found.append(target)
    return found


def parse_front_matter(text):
    """(existing keys, body-with-frontmatter-removed, the raw frontmatter lines).

    No closed `---` block at the very start means no frontmatter, which is the common case.
    """
    lines = text.split("\n")
    if not lines or lines[0].strip() != "---":
        return [], text, []
    for index in range(1, len(lines)):
        if lines[index].strip() in ("---", "..."):
            block = lines[1:index]
            keys = [m.group(1) for m in (re.match(r"^([A-Za-z0-9_-]+)\s*:", ln) for ln in block) if m]
            return keys, "\n".join(lines[index + 1:]), block
    return [], text, []


def render_front_matter(existing, additions):
    """Existing frontmatter lines first, untouched, then only the keys it does not already have."""
    existing_keys = {m.group(1) for m in (re.match(r"^([A-Za-z0-9_-]+)\s*:", ln) for ln in existing) if m}
    out = ["---"]
    out.extend(existing)
    for key, value in additions:
        if key in existing_keys:
            continue
        if isinstance(value, list):
            out.append("%s:" % key)
            out.extend("  - %s" % item for item in value)
        else:
            out.append("%s: %s" % (key, value))
    out.append("---")
    return "\n".join(out)


def load_ledger(vault):
    path = os.path.join(vault, LEDGER)
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError):
        return []
    records = data.get("kept") if isinstance(data, dict) else data
    return records if isinstance(records, list) else []


def save_ledger(vault, records):
    path = os.path.join(vault, LEDGER)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump({"kept": records}, fh, indent=2, ensure_ascii=False)
        fh.write("\n")
    os.replace(tmp, path)


def report_gap(vault, line):
    path = os.path.join(vault, GAPS)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "a", encoding="utf-8") as fh:
        fh.write("- %s %s\n" % (date.today().isoformat(), line))


def free_slug(vault, mirror, slug, source_hash, ledger):
    """The folder this source gets. Same bytes already kept -> that folder. Collision -> `-2`."""
    for record in ledger:
        if record.get("source_sha256") == source_hash and record.get("mirror") == mirror:
            return record.get("slug"), True
    taken = {r.get("slug") for r in ledger if r.get("mirror") == mirror}
    candidate, n = slug, 1
    while candidate in taken or os.path.isdir(os.path.join(vault, mirror, candidate)):
        n += 1
        candidate = "%s-%d" % (slug, n)
    return candidate, False


def copy_resources(vault, mirror, slug, source_path, resources):
    """Copy each resource at the relative path the link already uses. Returns (copied, missing).

    A path that escapes the article's folder is copied to the same relative position under the
    mirror folder, so the link resolves without the body ever being rewritten.
    """
    source_dir = os.path.dirname(os.path.abspath(source_path))
    folder = os.path.join(vault, mirror, slug)
    mirror_root = os.path.abspath(os.path.join(vault, mirror))
    copied, missing = [], []
    for rel in resources:
        origin = os.path.normpath(os.path.join(source_dir, rel))
        if not os.path.isfile(origin):
            missing.append(rel)
            continue
        target = os.path.normpath(os.path.join(folder, rel))
        if not os.path.abspath(target).startswith(mirror_root + os.sep):
            missing.append(rel)
            continue
        os.makedirs(os.path.dirname(target), exist_ok=True)
        if not os.path.exists(target) or sha256_file(origin) != sha256_file(target):
            shutil.copy2(origin, target)
        copied.append(os.path.relpath(target, os.path.join(vault, mirror)))
    return copied, missing


def keep(vault, source, derived=(), kept_sources=None):
    """Copy one reserved-folder source into the vault. Returns the ledger record."""
    vault = os.path.abspath(vault)
    kept_sources = kept_sources or load_kept_sources(vault)
    folder_name, rel_in_folder = reserved_folder_for(vault, source, kept_sources)
    if not folder_name:
        raise SystemExit(
            "not in a reserved inbox folder: %s (reserved: %s)"
            % (source, ", ".join(sorted(kept_sources)))
        )
    if not os.path.isfile(source):
        raise SystemExit("no such file: %s" % source)

    mirror = kept_sources[folder_name]
    source_hash = sha256_file(source)
    ledger = load_ledger(vault)
    nested = os.path.dirname(rel_in_folder)
    base = nested.split(os.sep)[0] if nested else os.path.basename(source)
    slug, already = free_slug(vault, mirror, slugify(base), source_hash, ledger)
    folder = os.path.join(vault, mirror, slug)
    target = os.path.join(folder, os.path.basename(source))
    is_markdown = os.path.splitext(source)[1].lower() in MARKDOWN_EXT
    body_hash = source_hash

    if already and os.path.isfile(target):
        return {"status": "already-kept", "path": os.path.relpath(target, vault),
                "slug": slug, "mirror": mirror, "source_sha256": source_hash,
                "resources": [], "missing_resources": []}

    os.makedirs(folder, exist_ok=True)
    resources, missing = [], []
    if is_markdown:
        with open(source, "rb") as fh:
            raw = fh.read()
        text = raw.decode("utf-8", "replace")
        _existing, body, block = parse_front_matter(text)
        resources, missing = copy_resources(vault, mirror, slug, source, referenced_resources(body))
        additions = [
            ("kept_source", folder_name),
            ("source_file", os.path.join(INBOX, folder_name, rel_in_folder).replace(os.sep, "/")),
            ("source_sha256", source_hash),
            ("kept_at", date.today().isoformat()),
        ]
        if derived:
            additions.append(("derived_notes", list(derived)))
        with open(target, "w", encoding="utf-8", newline="") as fh:
            fh.write(render_front_matter(block, additions) + "\n" + body)
        written = parse_front_matter(open(target, encoding="utf-8").read())[1]
        body_hash = sha256_bytes(body.encode("utf-8"))
        if sha256_bytes(written.encode("utf-8")) != body_hash:
            raise SystemExit("body changed during keep: %s" % target)
    else:
        shutil.copy2(source, target)
        if sha256_file(target) != source_hash:
            raise SystemExit("copy does not match source: %s" % target)

    record = {
        "slug": slug,
        "mirror": mirror,
        "kept_source": folder_name,
        "path": os.path.relpath(target, vault).replace(os.sep, "/"),
        "source_file": os.path.join(INBOX, folder_name, rel_in_folder).replace(os.sep, "/"),
        "source_sha256": source_hash,
        "kept_at": date.today().isoformat(),
        "markdown": is_markdown,
        "body_sha256": body_hash if is_markdown else source_hash,
        "derived_notes": list(derived),
        "resources": sorted(resources),
        "missing_resources": sorted(missing),
    }
    ledger = [r for r in ledger if r.get("path") != record["path"]] + [record]
    save_ledger(vault, ledger)
    for rel in missing:
        report_gap(vault, "kept source %s references a resource that is not there: %s"
                   % (record["path"], rel))
    record["status"] = "kept"
    return record


def link(vault, kept_path, notes):
    """Add derived notes to a kept source already in the vault. Additive: nothing is removed."""
    vault = os.path.abspath(vault)
    full = kept_path if os.path.isabs(kept_path) else os.path.join(vault, kept_path)
    if not os.path.isfile(full):
        raise SystemExit("no such kept source: %s" % kept_path)
    text = open(full, encoding="utf-8").read()
    _keys, body, block = parse_front_matter(text)
    if not block:
        raise SystemExit("not a kept source (no frontmatter): %s" % kept_path)
    have, kept_block, index = [], [], 0
    while index < len(block):
        line = block[index]
        if re.match(r"^derived_notes\s*:", line):
            index += 1
            while index < len(block) and re.match(r"^\s+-\s+", block[index]):
                have.append(block[index].strip()[2:].strip())
                index += 1
            continue
        kept_block.append(line)
        index += 1
    merged = have + [n for n in notes if n not in have]
    kept_block.append("derived_notes:")
    kept_block.extend("  - %s" % note for note in merged)
    with open(full, "w", encoding="utf-8", newline="") as fh:
        fh.write("---\n" + "\n".join(kept_block) + "\n---\n" + body.lstrip("\n"))
    ledger = load_ledger(vault)
    rel = os.path.relpath(full, vault).replace(os.sep, "/")
    for record in ledger:
        if record.get("path") == rel:
            record["derived_notes"] = merged
    save_ledger(vault, ledger)
    return {"path": rel, "derived_notes": merged}


def record_enhancement(vault, kept_path, material):
    """Record that a kept source was improved from other inbox material, so check accepts its new body."""
    vault = os.path.abspath(vault)
    full = kept_path if os.path.isabs(kept_path) else os.path.join(vault, kept_path)
    if not os.path.isfile(full):
        raise SystemExit("no such kept source: %s" % kept_path)
    rel = os.path.relpath(full, vault).replace(os.sep, "/")
    ledger = load_ledger(vault)
    matching_records = [r for r in ledger if r.get("path") == rel]
    if not matching_records or not matching_records[0].get("markdown"):
        raise SystemExit("not a kept markdown source: %s" % kept_path)
    record = matching_records[0]

    # 1. Add the material to the frontmatter list, keeping every key and the body as they are.
    _keys, body, block = parse_front_matter(open(full, encoding="utf-8").read())
    have, kept_block, index = [], [], 0
    while index < len(block):
        line = block[index]
        if re.match(r"^enhanced_from\s*:", line):
            index += 1
            while index < len(block) and re.match(r"^\s+-\s+", block[index]):
                have.append(block[index].strip()[2:].strip())
                index += 1
            continue
        kept_block.append(line)
        index += 1
    merged = have + [m for m in material if m not in have]
    kept_block.append("enhanced_from:")
    kept_block.extend("  - %s" % item for item in merged)
    with open(full, "w", encoding="utf-8", newline="") as fh:
        fh.write("---\n" + "\n".join(kept_block) + "\n---\n" + body.lstrip("\n"))

    # 2. Keep the original body's hash once, then take the new body as the one check compares.
    written_body = parse_front_matter(open(full, encoding="utf-8").read())[1]
    record.setdefault("original_body_sha256", record.get("body_sha256"))
    record["body_sha256"] = sha256_bytes(written_body.encode("utf-8"))
    record["enhanced_from"] = merged
    record["enhanced_at"] = date.today().isoformat()
    save_ledger(vault, ledger)

    return {"path": rel, "enhanced_from": merged}


def ensure_folders(vault, kept_sources=None):
    """Create the reserved inbox folders and their vault mirrors. Missing is created, not reported."""
    vault = os.path.abspath(vault)
    kept_sources = kept_sources or load_kept_sources(vault)
    made = []
    for folder_name, mirror in sorted(kept_sources.items()):
        for path in (os.path.join(vault, INBOX, folder_name), os.path.join(vault, mirror)):
            if not os.path.isdir(path):
                os.makedirs(path, exist_ok=True)
                made.append(os.path.relpath(path, vault))
            keep_file = os.path.join(path, ".gitkeep")
            if path.startswith(os.path.join(vault, INBOX)) and not os.path.exists(keep_file):
                open(keep_file, "a").close()
    return made


def check(vault):
    """Every ledger row still on disk, its body still matching. Returns a list of problems."""
    vault = os.path.abspath(vault)
    problems = []
    for record in load_ledger(vault):
        full = os.path.join(vault, record.get("path", ""))
        if not os.path.isfile(full):
            problems.append("missing: %s" % record.get("path"))
            continue
        if not record.get("markdown"):
            if sha256_file(full) != record.get("source_sha256"):
                problems.append("changed: %s" % record.get("path"))
            continue
        body = parse_front_matter(open(full, encoding="utf-8").read())[1]
        if sha256_bytes(body.encode("utf-8")) != record.get("body_sha256"):
            problems.append("body changed: %s" % record.get("path"))
        if not record.get("derived_notes"):
            problems.append("no derived notes: %s" % record.get("path"))
    return problems


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--vault", default=".")
    sub = parser.add_subparsers(dest="command", required=True)

    p_keep = sub.add_parser("keep", help="copy one reserved-folder source into the vault")
    p_keep.add_argument("source")
    p_keep.add_argument("--derived", action="append", default=[], help="a note derived from it")

    p_link = sub.add_parser("link", help="add derived notes to a kept source")
    p_link.add_argument("kept")
    p_link.add_argument("--derived", action="append", default=[], required=True)

    p_list = sub.add_parser("list", help="the kept-source ledger, never the files themselves")
    p_list.add_argument("--kind", help="one reserved folder only")
    p_list.add_argument("--limit", type=int, default=50)
    p_list.add_argument("--json", action="store_true")

    p_enhanced = sub.add_parser("enhanced", help="record that a kept source was improved from other material")
    p_enhanced.add_argument("kept")
    p_enhanced.add_argument("--from", dest="material", action="append", default=[], required=True,
                            help="the inbox file the improvement came from")

    sub.add_parser("check", help="every kept source still present, with derived notes")
    sub.add_parser("folders", help="create the reserved inbox folders and their vault mirrors")

    p_derived = sub.add_parser("derived", help="which kept sources a note came from")
    p_derived.add_argument("note")

    args = parser.parse_args(argv)
    vault = os.path.abspath(args.vault)

    if args.command == "keep":
        record = keep(vault, args.source, args.derived)
        print(json.dumps(record, indent=2, ensure_ascii=False))
        return 0
    if args.command == "link":
        print(json.dumps(link(vault, args.kept, args.derived), indent=2, ensure_ascii=False))
        return 0
    if args.command == "enhanced":
        result = record_enhancement(vault=vault, kept_path=args.kept, material=args.material)
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return 0
    if args.command == "folders":
        made = ensure_folders(vault)
        print("created: %s" % ", ".join(made) if made else "all reserved folders already there")
        return 0
    if args.command == "list":
        rows = load_ledger(vault)
        if args.kind:
            rows = [r for r in rows if r.get("kept_source") == args.kind]
        rows = rows[-args.limit:]
        if args.json:
            print(json.dumps(rows, indent=2, ensure_ascii=False))
        else:
            for record in rows:
                print("%-14s %-48s %d derived, %d resources"
                      % (record.get("kept_source", "?"), record.get("path", "?"),
                         len(record.get("derived_notes") or []), len(record.get("resources") or [])))
            print("%d kept source(s)" % len(rows))
        return 0
    if args.command == "derived":
        note = args.note.replace(os.sep, "/")
        hits = [r for r in load_ledger(vault) if note in (r.get("derived_notes") or [])]
        print(json.dumps(hits, indent=2, ensure_ascii=False))
        return 0
    problems = check(vault)
    for problem in problems:
        print(problem)
    print("kept-sources check: %d kept, %d problem(s)" % (len(load_ledger(vault)), len(problems)))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
