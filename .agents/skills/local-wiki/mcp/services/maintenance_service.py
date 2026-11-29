"""Keeping the vault's derived state in step, and reporting what has gone wrong in it.

The manifest, the graph and the semantic index are all caches of the markdown. Nothing here is a
source of truth, and nothing here changes a note.
"""

import dataclasses
import json
from datetime import datetime
from datetime import timezone

from models import access_modes
from models.server_context import ServerContext
from models.workspace_errors import WorkspaceError
from services import graph_service
from services import path_service
from services import rag_service
from services import tag_service
from services import vault_script_service

MANIFEST = ".wiki/manifest.json"
GAPS_FILE = ".wiki/wiki_gaps.md"
# Room for a section's "## heading" line and the blank line between sections.
AUDIT_HEADING_ROOM = 40
AUDIT_QUESTIONS = ("orphans", "broken", "oneway", "components")


def _manifest_age(context: ServerContext) -> str:
    manifest_path = context.root / MANIFEST
    if not manifest_path.is_file():
        return "manifest: absent — run vault_scan before trusting any routing answer"
    # Never read the manifest to learn its age; the filesystem already knows.
    scanned = datetime.fromtimestamp(manifest_path.stat().st_mtime, tz=timezone.utc)
    hours = (datetime.now(timezone.utc) - scanned).total_seconds() / 3600

    return f"manifest: last scanned {scanned.strftime('%Y-%m-%d %H:%M')}Z ({hours:.1f}h ago)"


def _render_startup_answer(answer: dict) -> str:
    """The gate's verdict in words, with only the checks that did not pass.

    The gate is the vault owner's setup, done from a terminal. A model on these tools cannot run any
    of it, so its raw answer, a verdict of BLOCKED beside command lines, reads as an order to stop
    and then offers nothing to do. What is open is named, and whose move it is.
    """

    open_checks = [(name, check) for name, check in answer.get("checks", {}).items() if not check.get("ok", False)]
    if not open_checks:
        return f"startup: {answer.get('verdict', 'OK')}"
    lines = [f"startup: {answer.get('verdict', 'incomplete')}. Setup the vault's owner still has to do from a terminal; "
             f"no tool here does it. Reading, searching and filing still work: tell the user once what is open, then carry on."]
    for name, check in open_checks:
        owner_action = f" (owner runs: {check['action']})" if check.get("action") else ""
        lines.append(f"  open: {name}: {check.get('detail', 'not done')}{owner_action}")

    return "\n".join(lines)


def _startup_state(context: ServerContext) -> str:
    """The startup gate's answer, or why there is none. An older vault has no startup.py, and that is a line, not a crash."""

    # --mcp: a client of this server never loads the skill, so the skill-read check is not its to pass.
    try:
        result = vault_script_service.run_script(context, "startup.py", ["--vault", str(context.root), "check", "--json", "--mcp"])
    except WorkspaceError as error:
        return f"startup: unavailable — {error.message}"
    # Exit code 3 means the startup gate is incomplete, which is an answer, not a failure.
    try:
        parsed = json.loads(result.stdout)
    except json.JSONDecodeError:
        return f"startup: {result.stdout or result.stderr or 'no answer'}"

    return _render_startup_answer(parsed)


def describe_vault(context: ServerContext) -> str:
    """Where this server is pointed, what it may do there, and whether the derived state is current."""

    granted = ", ".join(sorted(context.capabilities))
    lines = [f"vault: {context.root} (served as '{context.vault_name}')",
             f"index: {context.index_name}",
             f"capabilities: {granted}",
             f"shell guard: {'on' if context.is_shell_guarded else 'OFF'}",
             _manifest_age(context)]
    if access_modes.WRITE not in context.capabilities:
        lines.insert(3, f"writes: none. {access_modes.NO_WRITE_NOTICE}")
    try:
        lines.append("rag: " + rag_service.describe_index(context).splitlines()[0])
    except WorkspaceError as error:
        lines.append(f"rag: unavailable — {error.message}")
    lines.append(_startup_state(context))

    return "\n".join(lines)


def scan_vault(context: ServerContext) -> str:
    """Rebuild the manifest and the graph from the notes. Run this after anything outside this server wrote."""

    manifest_path = context.root / MANIFEST
    arguments = ["--root", str(context.root), "--out", str(manifest_path)]
    if manifest_path.is_file():
        arguments += ["--previous", str(manifest_path)]
    scan_output = vault_script_service.run_script_for_text(context, "scan_vault.py", arguments)
    graph_output = graph_service.rebuild_graph(context)

    return f"{scan_output}\n{graph_output}"


def refresh_semantic_index(context: ServerContext) -> str:
    """Re-embed what changed. Once per run that wrote, never per file."""

    return rag_service.refresh_index(context)


def report_audit(context: ServerContext,
                 limit: int) -> str:
    """What is wrong in the vault: notes nothing links to, dead links, one-way links, islands, tag drift."""

    # The sections share ONE answer, so each is asked to fit its share of the cap, headings and gaps included.
    section_count = len(AUDIT_QUESTIONS) + 1
    section_chars = context.max_output_chars // section_count - AUDIT_HEADING_ROOM
    section_context = dataclasses.replace(context, max_output_chars=section_chars)
    blocks = []
    for question in AUDIT_QUESTIONS:
        try:
            blocks.append(f"## {question}\n{graph_service.query_graph(section_context, question, None, limit, None)}")
        except WorkspaceError as error:
            blocks.append(f"## {question}\nunavailable — {error.message}")
    try:
        blocks.append(f"## tag drift\n{tag_service.check_tags(section_context)}")
    except WorkspaceError as error:
        blocks.append(f"## tag drift\nunavailable — {error.message}")

    return "\n\n".join(blocks)


def query_contributors(context: ServerContext,
                       path: str | None,
                       user_id: str | None,
                       since_hours: float,
                       limit: int) -> str:
    """One bounded question about who changed what. The log is never opened whole."""

    arguments = ["--vault", str(context.root), "query", "--limit", str(limit)]
    if path:
        arguments += ["--path", path, "--since-hours", str(since_hours)]
    elif user_id:
        arguments += ["--user-id", user_id]
    else:
        arguments.append("--stats")

    return vault_script_service.run_script_for_text(context, "contributors.py", arguments)


def report_gap(context: ServerContext,
               summary: str,
               detail: str) -> str:
    """Record something the vault does not cover, where the vault's owner will find it."""

    if not summary.strip():
        raise WorkspaceError("summary is empty", "report_gap(summary='<one sentence: what the vault cannot answer>')")
    gaps_path = context.root / GAPS_FILE
    gaps_path.parent.mkdir(parents=True, exist_ok=True)
    if not gaps_path.exists():
        gaps_path.write_text("# Knowledge gaps\n\nWhat the vault does not cover yet. Close an entry by writing the note.\n", encoding="utf-8")
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    entry = f"\n- [ ] {stamp} — {summary.strip()}"
    if detail.strip():
        entry += f"\n      {detail.strip()}"
    # A blind append: correctness does not depend on what is already in the file, so it is never read.
    with gaps_path.open("a", encoding="utf-8") as handle:
        handle.write(entry + "\n")

    # The model reads this last before it answers, so the rule about the answer is repeated here.
    return (f"recorded in {path_service.render_path(context, gaps_path)}\n"
            "Now tell the user the vault does not cover this, and stop there. Add nothing from general knowledge: "
            "do not define the subject, do not expand an abbreviation, and do not describe what is missing beyond naming it.")
