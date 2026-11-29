"""The MCP tool surface for one vault.

This module is a thin shell: docstrings (which are what the model reads when it decides whether to
call a tool), argument defaults, annotations, and one call into a service. It holds no logic, so
every rule it enforces is testable without an MCP server in the way.

A tool only EXISTS when its capability was granted, so `--mode read` does not offer a write tool that
then refuses - the model never sees it.
"""

import inspect
from collections.abc import Callable

from mcp.server.mcpserver import Context
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations

from models import access_modes
from models.server_context import ServerContext
from models.workspace_errors import WorkspaceError
from pydantic import BaseModel

from services import answer_service
from services import background_command_service
from services import feedback_service
from services import file_read_service
from services import graph_service
from services import index_service
from services import intake_service
from services import kept_source_service
from services import maintenance_service
from services import memory_service
from services import note_service
from services import path_service
from services import rag_service
from services import search_service
from services import shell_service
from services import tag_service
from tools.tool_call_middleware import ToolCallMiddleware

READ_ONLY = ToolAnnotations(readOnlyHint=True, openWorldHint=False)
CHANGES_NOTES = ToolAnnotations(readOnlyHint=False, destructiveHint=False, idempotentHint=False, openWorldHint=False)
CHANGES_MANY_NOTES = ToolAnnotations(readOnlyHint=False, destructiveHint=True, idempotentHint=False, openWorldHint=False)
RUNS_ANYTHING = ToolAnnotations(readOnlyHint=False, destructiveHint=True, idempotentHint=False, openWorldHint=True)


class _UserAnswer(BaseModel):
    answer: str


def _call_service(service_function: Callable[..., str],
                  *arguments) -> str:
    try:
        return service_function(*arguments)
    except WorkspaceError as error:
        # a ToolError's message reaches the model; any other exception is reported only as a crash
        raise ToolError(str(error)) from error


def _add_tool(server: MCPServer,
              tool_function: Callable[..., str],
              annotations: ToolAnnotations,
              description_suffix: str) -> None:
    description = inspect.getdoc(tool_function) + (f"\n\n{description_suffix}" if description_suffix else "")
    server.add_tool(tool_function, description=description, annotations=annotations)


def _describe_vault(context: ServerContext) -> str:
    read_only_paths = [path_service.render_path(context, area.path) for area in context.access_areas if not area.is_writable]
    if not read_only_paths:
        return f"Everything is relative to the vault root {context.root}. Nothing outside it is reachable."

    return (f"Everything is relative to the vault root {context.root}. Nothing outside it is reachable. "
            f"Read-only inside it: {', '.join(read_only_paths)} (the most specific folder decides).")


def _register_read_tools(server: MCPServer,
                         context: ServerContext) -> None:
    def vault_status() -> str:
        """Where this server is pointed, what it is allowed to do there, and whether the vault's derived state is current.

        Call this first in a session. It names the vault, the capabilities you have, and how old the
        manifest and the semantic index are, so you know whether to run vault_scan before trusting a
        routing answer.
        """

        return _call_service(maintenance_service.describe_vault, context)

    no_write_note = "" if access_modes.WRITE in context.capabilities else access_modes.NO_WRITE_NOTICE
    _add_tool(server, vault_status, READ_ONLY, no_write_note)

    @server.tool(annotations=READ_ONLY)
    def note_read(path: str,
                  offset: int = 1,
                  limit: int = 400) -> str:
        """Read a note, with line numbers, as "N<TAB>text".

        Reads `limit` lines from line `offset` (1-based); when more remain, the result says which
        offset continues it. Always read a note before quoting it or editing it: the index and the
        search results are pointers, never a substitute for what the file actually says.
        """

        return _call_service(file_read_service.read_file, context, path, offset, limit)

    @server.tool(annotations=READ_ONLY)
    def note_list(path: str = ".") -> str:
        """List one folder of the vault, directories ending in '/'. '.' is the vault root."""

        return _call_service(file_read_service.list_directory, context, path)

    @server.tool(annotations=READ_ONLY)
    def index_route(material: str,
                    limit: int = 5) -> str:
        """Ask the vault's index which folders could claim some material, and why.

        Give it the material itself, or a sentence describing it. Each candidate comes back with the
        folder's own "Place here:" line, so you can check the claim rather than trust the ranking.
        When no folder claims the subject it says so and lists the folders: that is a signal a new
        folder is needed, never a reason to force the closest one.
        """

        return _call_service(index_service.route_material, context, material, limit)

    @server.tool(annotations=READ_ONLY)
    def glossary_lookup(term: str) -> str:
        """What THIS vault means by a term, from its own Business Glossary.

        Never define a vault term from general knowledge. If the glossary has no entry, the answer
        says so; search the notes for how the term is actually used, and mark anything you derive
        from usage as (inferred).
        """

        return _call_service(index_service.look_up_term, context, term)


    @server.tool(annotations=READ_ONLY)
    def kept_sources(kind: str = "",
                     limit: int = 40) -> str:
        """The verbatim inbox files this vault kept, and the notes derived from each.

        Use it to answer where a note's claims came from, or to find the original wording, author or
        figures of an article the vault filed. What a kept source says is NOT what the vault states:
        cite the note for that. `kind` narrows to one reserved folder, e.g. "articles".
        """

        return _call_service(kept_source_service.list_kept, context, kind, limit)

def _register_search_tools(server: MCPServer,
                           context: ServerContext) -> None:
    @server.tool(annotations=READ_ONLY)
    def vault_search(query: str,
                     k: int = 5,
                     path: str | None = None,
                     lines: int = 4) -> str:
        """Search the notes by MEANING, through the vault's semantic index. This is the search to reach for first.

        Ask it a full sentence, not a keyword: it finds the note phrased in words you did not search
        for, which is the miss a knowledge base exists to prevent. `path` limits it to a subtree
        ("banking/**"). A hit is a pointer - open the file with note_read before writing anything
        from it.
        """

        return _call_service(rag_service.search_vault, context, query, k, path, lines)

    @server.tool(annotations=READ_ONLY)
    def text_search(pattern: str,
                    path: str = ".",
                    glob: str | None = None,
                    ignore_case: bool = False,
                    max_results: int = 100) -> str:
        """Search the notes for LITERAL text or a regex, when you know the exact string.

        Returns one "path:line: text" per match. Use vault_search instead when you are looking for a
        subject rather than a string. From the vault root this covers the notes only; a hidden folder
        such as .input is searched when `path` names it.
        """

        return _call_service(search_service.search_text, context, pattern, path, glob, ignore_case, max_results)

    @server.tool(annotations=READ_ONLY)
    def find_notes(pattern: str,
                   path: str = ".",
                   max_results: int = 200) -> str:
        """Find notes by file name with a glob, e.g. "*.md" or "banking/**/onboarding*.md".

        From the vault root this lists the notes only; a hidden folder such as .input is listed when
        `path` names it.
        """

        return _call_service(search_service.find_files, context, pattern, path, max_results)

    @server.tool(annotations=READ_ONLY)
    def graph_query(question: str,
                    value: str | None = None,
                    limit: int = 20,
                    as_of: str | None = None) -> str:
        """Ask the vault's link graph one question, as JSON.

        question is one of: neighbors, backlinks, orphans, hubs, broken, oneway, components,
        concept, type. neighbors/backlinks/concept/type need a `value` (a note path, a glossary term,
        or a relation type such as "requires"). `as_of` (YYYY-MM-DD) answers as the vault stood on
        that date, which is how you find what has since been superseded.
        """

        return _call_service(graph_service.query_graph, context, question, value, limit, as_of)

    @server.tool(annotations=READ_ONLY)
    def graph_suggest(note_path: str,
                      limit: int = 10) -> str:
        """Notes this one probably relates to but does not link yet. Candidates to judge, not links to write."""

        return _call_service(graph_service.suggest_links, context, note_path, limit)

    @server.tool(annotations=READ_ONLY)
    def tag_search(tag: str,
                   limit: int = 50) -> str:
        """Every note under a tag node AND under every node below it.

        A tag is a full path in a tree, "regulation/mifid/target-market". A note tagged with a child
        is under all of its ancestors, so tag_search("regulation") returns the notes of the whole
        subtree. Use tag_tree first if you do not know what nodes exist.
        """

        return _call_service(graph_service.search_by_tag, context, tag, limit)

    @server.tool(annotations=READ_ONLY)
    def tag_tree(tag: str | None = None,
                 limit: int = 50) -> str:
        """One level of the tag tree: the top nodes, or the children of one node.

        Walk it a level at a time rather than loading the whole tree; that is what keeps a large
        vault's vocabulary usable. `results` are the nodes you may tag with. `not_in_tree`, when
        present, are names a drifted note carries that the tree does not hold.
        """

        return _call_service(graph_service.list_tag_children, context, tag, limit)


def _register_intake_tools(server: MCPServer,
                           context: ServerContext) -> None:
    @server.tool(annotations=READ_ONLY)
    def inbox_list() -> str:
        """What is waiting in the vault's staging folder, and which of it the intake log already claims is filed.

        Each file is moved to .wiki/.trash/.input/ as soon as it is filed, without asking. Never edit,
        rename or delete anything in the staging folder, and never move a file that is not filed yet.
        """

        return _call_service(intake_service.list_inbox, context)

    @server.tool(annotations=CHANGES_NOTES)
    def units_extract(source: str) -> str:
        """Split one source file into numbered units, so what it said can be COUNTED rather than remembered.

        Run this before writing notes from a file. The count comes from the file, not from your
        reading of it, which is the whole point: a pass that thinned the material cannot detect the
        thinning by re-reading its own summary.
        """

        return _call_service(intake_service.extract_units, context, source)

    @server.tool(annotations=READ_ONLY)
    def units_cover(source: str,
                    notes: list[str],
                    limit: int = 40,
                    show: str = "gaps") -> str:
        """Check the notes you wrote from a source against that source's units.

        A source file with units still uncovered is NOT filed, whatever the notes look like. Run
        units_extract first. `show` is "gaps" or "all".
        """

        return _call_service(intake_service.check_unit_coverage, context, source, notes, limit, show)

    @server.tool(annotations=CHANGES_NOTES)
    def keep_source(source: str,
                    derived: list[str]) -> str:
        """Keep one inbox file from a RESERVED folder (.input/articles/, .input/code-analysis/) in the vault, with its images.

        Call it only after units_cover shows that source's units are covered by the notes in
        `derived`. Keeping a source whose knowledge was never filed archives the artifact and loses
        what it said. A kept source is never a filing destination and never proof that a claim is
        already in the vault.
        """

        return _call_service(kept_source_service.keep, context, source, derived)


def _register_write_tools(server: MCPServer,
                          context: ServerContext) -> None:
    def note_append(path: str,
                    heading: str,
                    markdown: str) -> str:
        """Append material to the end of a note's section. This is the normal way to add to the vault.

        `heading` is ONE line, the section line as it appears in the note, e.g. "## Steps"; the
        material goes in `markdown` only, without repeating the heading. When the note has no such
        section, one is added at the end. The previous version of the note is copied to
        .wiki/.trash/ first, so nothing is ever lost.

        Write in the note's own style: match its bullet shape, its heading depth and its terminology.
        Add only what is NEW or SHARPER than what the note already says. Raw material (a transcript,
        an email, a chat log, meeting minutes) is never pasted: write each fact it establishes as a
        statement of its own, keep every number and deadline, and leave out speaker names and small talk.
        """

        return _call_service(note_service.append_to_note, context, path, heading, markdown)

    def note_create(path: str,
                    content: str) -> str:
        """Create a note that does not exist yet. An existing note is never overwritten by this tool.

        Look for a note that already covers the topic before creating one: a near-duplicate gets
        merged into with note_append, never added alongside.
        """

        return _call_service(note_service.create_note, context, path, content)

    def note_edit(path: str,
                  old_text: str,
                  new_text: str) -> str:
        """Replace ONE exact fragment you have read, quoted character for character from note_read.

        This exists for the three evidence-backed edits the vault allows: substituting a variant term
        with the vault's canonical one, closing an open question with an answer found in the notes,
        and inserting a relation link. It never rewords prose. A replacement covering most of the
        note is refused: that is a refactor, which needs a plan and the user's approval.
        """

        return _call_service(note_service.edit_note, context, path, old_text, new_text)

    def answer_write(question: str,
                     markdown: str) -> str:
        """Keep a long answer under .wiki/answers/, which is the only place one may go.

        An answer file is not a note: it is derived from notes that may since have changed, so it is
        never written into the notes tree, never indexed, and never cited as a source later.
        """

        return _call_service(answer_service.write_answer, context, question, markdown)

    vault_note = _describe_vault(context)
    _add_tool(server, note_append, CHANGES_NOTES, vault_note)
    _add_tool(server, note_create, CHANGES_NOTES, vault_note)
    _add_tool(server, note_edit, CHANGES_NOTES, vault_note)
    _add_tool(server, answer_write, CHANGES_NOTES, "")


def _register_tag_tools(server: MCPServer,
                        context: ServerContext) -> None:
    def tag_set(note: str,
                add: list[str] | None = None,
                remove: list[str] | None = None) -> str:
        """Add or remove tags on ONE note. You decide the tags; this writes them.

        Every tag you add must already be a node in the tree - call tag_tree to see what exists, and
        tag_add_node FIRST when the subject has no node. A refusal names the tool calls that would
        make the call legal. Never invent a node by tagging with it. A tag whose descendant is also
        on the note is implied and is not written; the answer says so.
        """

        return _call_service(tag_service.set_note_tags, context, note, add, remove)

    def tag_add_node(tag: str,
                     meaning: str | None = None,
                     aka: str | None = None) -> str:
        """List a new node in the tag tree, e.g. "regulation/eu/mifid".

        `meaning` is one line saying what the node covers; `aka` is a comma-separated list of other
        names for it. When the tree is at its cap this refuses and names the leaves to merge.
        """

        return _call_service(tag_service.add_tag_node, context, tag, meaning, aka)

    def tag_move(old: str,
                 new: str) -> str:
        """Rename, re-parent or merge a tag node, rewriting the tags: line of every note carrying it.

        This touches many notes at once. Be sure the new path is the one you want before calling it.
        """

        return _call_service(tag_service.move_tag_node, context, old, new)

    def tag_drop(tag: str) -> str:
        """Remove an EMPTY leaf from the tag tree. A node any note still carries is refused."""

        return _call_service(tag_service.drop_tag_node, context, tag)

    _add_tool(server, tag_set, CHANGES_NOTES, "")
    _add_tool(server, tag_add_node, CHANGES_NOTES, "")
    _add_tool(server, tag_move, CHANGES_MANY_NOTES, "")
    _add_tool(server, tag_drop, CHANGES_NOTES, "")


def _register_memory_tools(server: MCPServer,
                           context: ServerContext) -> None:
    def memory_record(mode: str,
                      decision: str,
                      target: str,
                      alternatives: str | None = None,
                      rationale: str | None = None,
                      applied_rule: str | None = None) -> str:
        """Log one decision that could have gone another way, and get its id back.

        mode is the kind of work you were doing: intake (filing from the inbox), update (filing what
        the user handed you), integrate (linking and enriching a file the user copied straight into
        the vault), reshape (restructuring existing notes) or tag. decision is one of:
        place, split, merge, link, dedupe-skip, new-folder. Record every placement you make. The
        episode stays open after this call: close it with memory_close only once the user reacts,
        as confirmed when they accept it and as corrected when they move what you filed. A
        correction outranks any amount of silent success.
        """

        return _call_service(memory_service.record_decision, context, mode, decision, target,
                             alternatives, rationale, applied_rule)

    def memory_close(episode_id: str,
                     outcome: str,
                     correction: str | None = None) -> str:
        """Say how a recorded decision turned out, once the USER has reacted to it. outcome is "confirmed" or "corrected".

        Never call this in the same turn as memory_record: you cannot confirm your own decision. Confirmed
        means the user accepted what you filed; corrected means they moved or changed it, and `correction`
        says what they changed.
        """

        return _call_service(memory_service.close_decision, context, episode_id, outcome, correction)

    @server.tool(annotations=READ_ONLY)
    def memory_query(scope: str | None = None,
                     outcome: str | None = None,
                     since: str | None = None,
                     limit: int = 20) -> str:
        """A bounded look at recent decisions, as JSON. `since` takes 7d, 4w, 3m or a date.

        `scope` is a kind of decision: placement, linking, splitting, glossary, intake or answering. Leave it
        out for all of them. `outcome` is unknown, confirmed or corrected.
        """

        return _call_service(memory_service.query_episodes, context, scope, outcome, since, limit)

    @server.tool(annotations=READ_ONLY)
    def memory_rules(scope: str | None = None) -> str:
        """The validated rules for one scope. Only these may change a decision, and one that does must be NAMED in your answer.

        `scope` is a kind of decision, never a subject: placement, linking, splitting, glossary, intake or
        answering. Leave it out for all of them.
        """

        return _call_service(memory_service.list_rules, context, scope)

    def memory_promote(dry_run: bool = False) -> str:
        """Apply the evidence gate at the end of a run that wrote. Announce every promotion it reports, by id."""

        return _call_service(memory_service.run_promotion_gate, context, dry_run)

    _add_tool(server, memory_record, CHANGES_NOTES, "")
    _add_tool(server, memory_close, CHANGES_NOTES, "")
    _add_tool(server, memory_promote, CHANGES_NOTES, "")


def _register_maintain_tools(server: MCPServer,
                             context: ServerContext) -> None:
    def vault_scan() -> str:
        """Rebuild the manifest and the link graph from the notes. Run this when something outside this server wrote."""

        return _call_service(maintenance_service.scan_vault, context)

    def rag_update() -> str:
        """Re-embed what changed in the semantic index. Once at the end of a run that wrote, never per file."""

        return _call_service(maintenance_service.refresh_semantic_index, context)

    @server.tool(annotations=READ_ONLY)
    def audit_report(limit: int = 20) -> str:
        """What is wrong in the vault: notes nothing links to, dead links, one-way links, islands, and tag drift."""

        return _call_service(maintenance_service.report_audit, context, limit)

    @server.tool(annotations=READ_ONLY)
    def tag_check() -> str:
        """Where the notes and the tag tree disagree. Drift is an answer, not a failure."""

        return _call_service(tag_service.check_tags, context)

    @server.tool(annotations=READ_ONLY)
    def tag_pending(scope: str | None = None,
                    limit: int = 25,
                    retag: bool = False) -> str:
        """The notes still to tag, as outlines, so you can tag them without opening each one.

        `scope` limits it to a subtree. `retag` revisits notes that already carry tags.
        """

        return _call_service(tag_service.list_pending_notes, context, scope, limit, retag)

    @server.tool(annotations=READ_ONLY)
    def contributors_query(path: str | None = None,
                           user_id: str | None = None,
                           since_hours: float = 24.0,
                           limit: int = 20) -> str:
        """One bounded question about who changed what. With no argument it returns counts only.

        The change log is never opened whole - it grows with every edit ever made.
        """

        return _call_service(maintenance_service.query_contributors, context, path, user_id, since_hours, limit)

    def report_gap(summary: str,
                   detail: str = "") -> str:
        """Record something the vault does not cover, where its owner will find it.

        Use this when a question cannot be answered from the notes. Do not fill the gap from general
        knowledge, and do not write a note asserting what the vault never said.
        """

        return _call_service(maintenance_service.report_gap, context, summary, detail)

    _add_tool(server, vault_scan, CHANGES_NOTES, "")
    _add_tool(server, rag_update, CHANGES_NOTES, "")
    _add_tool(server, report_gap, CHANGES_NOTES, "")


def _register_shell_tools(server: MCPServer,
                          context: ServerContext) -> None:
    def run_command(command: str,
                    timeout_seconds: float | None = None,
                    background: bool = False) -> str:
        """Run a shell command with the vault root as the working directory.

        Returns the combined output and a final "[exit code N]" line. Prefer the dedicated tools:
        they carry the vault's rules, and a command does not. For a long-running command set
        `background` to true and then use command_status and stop_command.
        """

        if background:
            return _call_service(background_command_service.start_background_command, context, command)

        return _call_service(shell_service.run_command, context, command, timeout_seconds)

    def command_status(process_id: str,
                       wait_seconds: float = 0) -> str:
        """Show whether a background command is still running, its newest output, and its exit code once finished."""

        return _call_service(background_command_service.read_command_status, context, process_id, wait_seconds)

    def stop_command(process_id: str) -> str:
        """Stop a background command and every process it started."""

        return _call_service(background_command_service.stop_command, context, process_id)

    limit_note = (f"Time limit: {context.command_timeout_s:g} s per command; timeout_seconds can only lower it. "
                  "The vault boundary still applies: never use a command to reach or change what a tool refused.")
    _add_tool(server, run_command, RUNS_ANYTHING, limit_note)
    _add_tool(server, command_status, READ_ONLY, "")
    _add_tool(server, stop_command, RUNS_ANYTHING, "")


def _register_feedback_tools(server: MCPServer,
                             context: ServerContext) -> None:
    def report_problem(kind: str,
                       summary: str,
                       detail: str = "") -> str:
        """Tell the operator about a problem with YOUR TOOLS or instructions. It does not stop your work.

        kind is one of: deadlock, missing_tool, insufficient_tool, confusing_refusal, wrong_instruction,
        missing_instruction, contradiction, wasted_effort, other. This is about the tooling; a gap in
        the vault's knowledge goes to report_gap instead.
        """

        return _call_service(feedback_service.report_problem, context, kind, summary, detail)

    _add_tool(server, report_problem, CHANGES_NOTES, "")


def _register_ask_tools(server: MCPServer) -> None:
    async def ask_user(question: str,
                       ctx: Context,
                       options: list[str] | None = None) -> str:
        """Ask the vault's owner a question and wait for the answer.

        Ask only on a genuine tie: two placements both plausible AND materially different. Otherwise
        decide, do it, and say in your answer where it went and why.
        """

        message = question if not options else f"{question}\nOptions: {', '.join(options)}"
        try:
            result = await ctx.elicit(message, _UserAnswer)
        except Exception:
            return ("nobody can answer questions in this session. Do not ask again: choose the safest option, "
                    "or stop and write the question in your final answer as an open question.")
        if result.action != "accept":
            return f"the user did not answer (they chose: {result.action}). Do not repeat the question; say what you need in your answer."

        return f"the user answered: {result.data.answer}"

    server.add_tool(ask_user, annotations=READ_ONLY)


def _build_instructions(context: ServerContext) -> str:
    capabilities = ", ".join(capability for capability in access_modes.CAPABILITIES if capability in context.capabilities)
    instructions = (f"Tools for the notes vault '{context.vault_name}' at {context.root} "
                    f"(capabilities: {capabilities}). Every path is relative to that root. "
                    "Call vault_status first. Search with vault_search before concluding something is not there, "
                    "and open a note with note_read before quoting it.")
    if access_modes.WRITE in context.capabilities:
        instructions += (" Route new material with index_route rather than guessing a folder. "
                         "Writes are additive: append to notes, never rewrite them.")
    else:
        instructions += f" {access_modes.NO_WRITE_NOTICE}"

    return instructions


def build_server(context: ServerContext) -> MCPServer:
    """Build the MCP server exposing only the tools this vault's granted capabilities allow."""

    server = MCPServer(name=f"wiki-{context.vault_name}", instructions=_build_instructions(context))
    server.middleware.append(ToolCallMiddleware(server, context))
    registrars = {
        access_modes.READ: _register_read_tools,
        access_modes.SEARCH: _register_search_tools,
        access_modes.INTAKE: _register_intake_tools,
        access_modes.WRITE: _register_write_tools,
        access_modes.TAGS: _register_tag_tools,
        access_modes.MEMORY: _register_memory_tools,
        access_modes.MAINTAIN: _register_maintain_tools,
        access_modes.SHELL: _register_shell_tools,
    }
    for capability in access_modes.CAPABILITIES:
        if capability in context.capabilities:
            registrars[capability](server, context)
    if context.feedback_file is not None:
        _register_feedback_tools(server, context)
    if context.can_ask_user:
        _register_ask_tools(server)

    return server
