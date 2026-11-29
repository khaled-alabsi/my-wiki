#!/usr/bin/env python3
"""Tests for keep_source.py. Stdlib only, no framework — run it directly.

    python3 test_keep_source.py

The cases that carry the feature's whole promise:

  BODY       the kept copy's body is byte-identical to the source. Frontmatter is added; not one
             byte of the body moves. A keep that reflows, re-fences or re-heads has silently
             replaced the artifact the owner wanted kept.
  RESOURCE   an image referenced as `images/a.png` lands at exactly `images/a.png` inside the kept
             folder, so the link resolves without the body ever being rewritten.
  ESCAPE     `../shared/a.png` lands one level up inside the mirror folder — same relative position,
             still resolving, body still untouched.
  COLLISION  a second source with the same slug and different bytes never overwrites the first.
  IDEMPOTENT the same bytes dropped twice is a no-op, not a second folder.
  OUTSIDE    a file that is not under a reserved inbox folder is refused: this script is the only
             writer of the mirror folders, so it is where that boundary has to hold.
  ENHANCE    an article improved from other inbox material is recorded with `enhanced`: check then
             passes, and the ledger still holds the original body's hash.
"""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import tempfile
from pathlib import Path

TOOL = Path(__file__).resolve().parent / "keep_source.py"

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
    return subprocess.run(
        [sys.executable, str(TOOL), "--vault", str(vault), *args],
        capture_output=True, text=True,
    )


def vault_with(article: str, extra: dict[str, bytes] | None = None) -> Path:
    root = Path(tempfile.mkdtemp())
    (root / ".input" / "articles").mkdir(parents=True)
    (root / ".wiki").mkdir()
    (root / ".input" / "articles" / "my-article.md").write_text(article, encoding="utf-8")
    for rel, data in (extra or {}).items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    return root


BODY = "# Heading\n\nA   line   with   odd   spacing.\n\n![fig](images/a.png)\n\n```js\nlet x=1\n```\n"


def test_body_is_byte_identical() -> None:
    root = vault_with(BODY, {".input/articles/images/a.png": b"PNG"})
    result = run(root, "keep", str(root / ".input/articles/my-article.md"))
    check("BODY keep exits 0", result.returncode == 0, result.stderr.strip())
    kept = root / "articles" / "my-article" / "my-article.md"
    check("BODY kept file exists", kept.is_file(), str(kept))
    text = kept.read_text(encoding="utf-8")
    body = text.split("---\n", 2)[-1]
    check("BODY body unchanged", body == BODY, repr(body[:90]))
    check("BODY frontmatter marks it", "kept_source: articles" in text, text[:120])
    check("BODY records the source path", "source_file: .input/articles/my-article.md" in text, text[:200])


def test_resources_land_where_the_link_points() -> None:
    root = vault_with(BODY, {".input/articles/images/a.png": b"PNG"})
    run(root, "keep", str(root / ".input/articles/my-article.md"))
    check("RESOURCE image copied in place",
          (root / "articles/my-article/images/a.png").read_bytes() == b"PNG",
          "images/a.png missing under the kept folder")


def test_escaping_resource_keeps_resolving() -> None:
    body = "# H\n\n![fig](../shared/a.png)\n"
    root = vault_with(body, {".input/shared/a.png": b"PNG"})
    run(root, "keep", str(root / ".input/articles/my-article.md"))
    check("ESCAPE copied one level up inside the mirror",
          (root / "articles/shared/a.png").is_file(),
          "articles/shared/a.png missing")
    kept = (root / "articles/my-article/my-article.md").read_text(encoding="utf-8")
    check("ESCAPE body still says ../shared/a.png", "../shared/a.png" in kept, kept[-80:])


def test_missing_resource_is_reported_not_invented() -> None:
    root = vault_with("# H\n\n![fig](images/gone.png)\n")
    result = run(root, "keep", str(root / ".input/articles/my-article.md"))
    check("MISSING keep still succeeds", result.returncode == 0, result.stderr.strip())
    check("MISSING reported in the record", "gone.png" in result.stdout, result.stdout[:200])
    check("MISSING logged as a gap",
          "gone.png" in (root / ".wiki/wiki_gaps.md").read_text(encoding="utf-8"),
          "nothing in wiki_gaps.md")


def test_same_bytes_twice_is_a_noop() -> None:
    root = vault_with(BODY, {".input/articles/images/a.png": b"PNG"})
    run(root, "keep", str(root / ".input/articles/my-article.md"))
    second = run(root, "keep", str(root / ".input/articles/my-article.md"))
    check("IDEMPOTENT reported as already kept", '"already-kept"' in second.stdout, second.stdout[:160])
    folders = sorted(p.name for p in (root / "articles").iterdir() if p.is_dir())
    check("IDEMPOTENT no second folder", folders == ["my-article"], str(folders))


def test_collision_never_overwrites() -> None:
    root = vault_with(BODY, {".input/articles/images/a.png": b"PNG"})
    run(root, "keep", str(root / ".input/articles/my-article.md"))
    (root / ".input/articles/my-article.md").write_text("# Different\n", encoding="utf-8")
    run(root, "keep", str(root / ".input/articles/my-article.md"))
    first = (root / "articles/my-article/my-article.md").read_text(encoding="utf-8")
    check("COLLISION first kept untouched", "# Heading" in first, first[:80])
    check("COLLISION second kept beside it",
          (root / "articles/my-article-2/my-article.md").is_file(),
          "my-article-2 missing")


def test_a_file_outside_a_reserved_folder_is_refused() -> None:
    root = vault_with(BODY)
    loose = root / ".input" / "loose.md"
    loose.write_text("# Loose\n", encoding="utf-8")
    result = run(root, "keep", str(loose))
    check("OUTSIDE refused", result.returncode != 0, result.stdout[:120])
    check("OUTSIDE nothing written", not (root / "articles" / "loose").exists(), "a folder appeared")


def test_derived_notes_and_check() -> None:
    root = vault_with(BODY, {".input/articles/images/a.png": b"PNG"})
    run(root, "keep", str(root / ".input/articles/my-article.md"), "--derived", "a/b.md")
    kept = (root / "articles/my-article/my-article.md").read_text(encoding="utf-8")
    check("DERIVED in frontmatter", "- a/b.md" in kept, kept[:220])
    run(root, "link", "articles/my-article/my-article.md", "--derived", "a/c.md")
    kept = (root / "articles/my-article/my-article.md").read_text(encoding="utf-8")
    check("LINK is additive", "- a/b.md" in kept and "- a/c.md" in kept, kept[:260])
    check("LINK leaves the body alone", kept.split("---\n", 2)[-1] == BODY, repr(kept.split("---\n", 2)[-1][:80]))
    ok = run(root, "check")
    check("CHECK passes on a good vault", ok.returncode == 0, ok.stdout.strip())
    (root / "articles/my-article/my-article.md").write_text(
        kept.replace("A   line   with   odd   spacing.", "A line with normal spacing."), encoding="utf-8")
    bad = run(root, "check")
    check("CHECK catches a reworded body", bad.returncode != 0 and "body changed" in bad.stdout,
          bad.stdout.strip())


def test_an_enhanced_article_is_recorded_and_passes_check() -> None:
    root = vault_with(BODY, {".input/articles/images/a.png": b"PNG"})
    run(root, "keep", str(root / ".input/articles/my-article.md"), "--derived", "a/b.md")
    kept_path = root / "articles/my-article/my-article.md"
    added_line = "\nThe limit is 500 EUR for retail clients.\n"
    kept_path.write_text(kept_path.read_text(encoding="utf-8") + added_line, encoding="utf-8")
    unrecorded = run(root, "check")
    check("ENHANCE an unrecorded change still fails check",
          unrecorded.returncode != 0 and "body changed" in unrecorded.stdout, unrecorded.stdout.strip())
    result = run(root, "enhanced", "articles/my-article/my-article.md",
                 "--from", ".input/limits/retail-limits.md")
    check("ENHANCE exits 0", result.returncode == 0, result.stderr.strip())
    kept = kept_path.read_text(encoding="utf-8")
    check("ENHANCE names the material in frontmatter",
          "enhanced_from:" in kept and "- .input/limits/retail-limits.md" in kept, kept[:320])
    check("ENHANCE keeps the added line", kept.endswith(added_line), repr(kept[-80:]))
    check("ENHANCE keeps the derived notes", "- a/b.md" in kept, kept[:320])
    recorded = run(root, "check")
    check("ENHANCE check passes after it is recorded", recorded.returncode == 0, recorded.stdout.strip())
    ledger = json.loads((root / ".wiki/kept-sources.json").read_text(encoding="utf-8"))["kept"][0]
    original_body_hash = hashlib.sha256(BODY.encode("utf-8")).hexdigest()
    check("ENHANCE keeps the original body's hash",
          ledger.get("original_body_sha256") == original_body_hash, json.dumps(ledger)[:300])
    check("ENHANCE ledger lists the material",
          ledger.get("enhanced_from") == [".input/limits/retail-limits.md"], json.dumps(ledger)[:300])


def test_folders_are_created_not_demanded() -> None:
    root = Path(tempfile.mkdtemp())
    (root / ".wiki").mkdir(parents=True)
    result = run(root, "folders")
    check("FOLDERS exits 0", result.returncode == 0, result.stderr.strip())
    for rel in (".input/articles", ".input/code-analysis", "articles", "code-analysis"):
        check(f"FOLDERS created {rel}", (root / rel).is_dir(), rel)


def test_config_can_register_a_third_kind() -> None:
    root = vault_with(BODY)
    (root / ".wiki/wiki-config.json").write_text(
        json.dumps({"kept_sources": {"papers": "papers"}}), encoding="utf-8")
    (root / ".input/papers").mkdir(parents=True)
    (root / ".input/papers/p.md").write_text("# P\n", encoding="utf-8")
    result = run(root, "keep", str(root / ".input/papers/p.md"))
    check("CONFIG third kind kept", (root / "papers/p/p.md").is_file(), result.stdout[:160])
    refused = run(root, "keep", str(root / ".input/articles/my-article.md"))
    check("CONFIG replaces the defaults", refused.returncode != 0, refused.stdout[:120])


def main() -> int:
    for test in (
        test_body_is_byte_identical,
        test_resources_land_where_the_link_points,
        test_escaping_resource_keeps_resolving,
        test_missing_resource_is_reported_not_invented,
        test_same_bytes_twice_is_a_noop,
        test_collision_never_overwrites,
        test_a_file_outside_a_reserved_folder_is_refused,
        test_derived_notes_and_check,
        test_an_enhanced_article_is_recorded_and_passes_check,
        test_folders_are_created_not_demanded,
        test_config_can_register_a_third_kind,
    ):
        print(test.__name__)
        test()
    print(f"\n{_passed} passed, {len(_failures)} failed")
    for failure in _failures:
        print("  " + failure)
    return 1 if _failures else 0


if __name__ == "__main__":
    sys.exit(main())
