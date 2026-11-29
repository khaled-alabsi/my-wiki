"""Tags: a tree of nodes, and the one tool allowed to write a note's tags: line.

The agent decides which tags a note carries; `tags.py` carries the decision out and refuses the ones
that would let the notes and the tree drift apart. Its exit codes are the contract: 1 drift, 2
refused with the next command named, 3 the tree is at its cap. The script names that next command as a
shell line, because it is also run by hand. A model on these tools has no shell, so every such line
is restated here as the tool call that does the same thing.
"""

import json
import re
import shlex

from models.server_context import ServerContext
from models.workspace_errors import WorkspaceError
from services import vault_script_service
from utils import output_utils

SCRIPT = "tags.py"
# All three read text tags.py renders; tests/test_tag_answers_use_tool_names.py runs the real script against them.
COMMAND_LINE_PATTERN = re.compile(r"python3 .*?tags\.py --vault .+? (add|move|drop|set|pending)\b(.*)$", re.MULTILINE)
SCAN_LINE_PATTERN = re.compile(r"python3 .*?scan_vault\.py .*$", re.MULTILINE)
MISSING_NODE_PATTERN = re.compile(r"tag_add_node\(tag='([^']+)'")
WRITTEN_TAGS_PATTERN = re.compile(r"tags \[(.*?)\]")
EXIT_DRIFT = 1
EXIT_REFUSED = 2
EXIT_FULL = 3


def _tag_arguments(context: ServerContext,
                   subcommand: str,
                   arguments: list[str]) -> list[str]:
    return ["--vault", str(context.root), subcommand, *arguments]


def _restate_command(match: re.Match) -> str:
    """One `tags.py <subcommand> <words>` line, as the tool call that does the same thing."""

    subcommand, words = match.group(1), shlex.split(match.group(2))
    if subcommand == "add":
        return f"tag_add_node(tag='{words[0]}', meaning='<what it covers>')"
    if subcommand == "move":
        return f"tag_move(old='{words[0]}', new='{words[1]}')"
    if subcommand == "drop":
        return f"tag_drop(tag='{words[0]}')"
    if subcommand == "set":
        return f"tag_set(note='{words[0]}', add=['<a well-formed tag>'])"

    return "tag_pending(retag=true)"


def _restate_commands(message: str) -> str:
    restated = COMMAND_LINE_PATTERN.sub(_restate_command, message)

    return SCAN_LINE_PATTERN.sub("vault_scan()", restated)


def _run_tags(context: ServerContext,
              subcommand: str,
              arguments: list[str],
              ok_codes: tuple[int, ...] = (0,)) -> str:
    result = vault_script_service.run_script(context, SCRIPT, _tag_arguments(context, subcommand, arguments))
    if result.exit_code in ok_codes:
        return output_utils.fit_answer(result.stdout, context.max_output_chars, vault_script_service.NARROW_HINT)
    message = _restate_commands(result.stderr or result.stdout or f"tags.py exited {result.exit_code}")
    if result.exit_code == EXIT_REFUSED:
        raise WorkspaceError(message, "make the call the message names, then try this call again")
    if result.exit_code == EXIT_FULL:
        raise WorkspaceError(message, "merge the leaves the message lists with tag_move, or raise tag_nodes_max in .wiki/wiki-config.json")

    raise WorkspaceError(message, vault_script_service.build_script_fault_fix(SCRIPT))


def _build_missing_node_refusal(note: str,
                                missing_nodes: list[str]) -> WorkspaceError:
    """The script's refusal names shell commands. A model on these tools has tag_tree and tag_add_node instead."""

    parent = missing_nodes[0].rpartition("/")[0]
    calls = ", then ".join(f"tag_add_node(tag='{node}', meaning='<what it covers>')" for node in missing_nodes)
    message = (f"refused: {note}: not in the tag tree: {', '.join(missing_nodes)}. Prefer a node that exists: "
               f"walk tag_tree and pick the closest one. List a new node only when no existing one covers the subject")
    fix = f"tag_tree(tag='{parent}') to pick an existing node; or {calls}, then tag_set again"

    return WorkspaceError(message, fix)


def _restate_check_fix(failure: dict) -> str:
    """The script writes each fix as its own command line. The same fix, as the tool call that does it."""

    kind, tag, notes = failure["kind"], failure["tag"], failure["notes"]
    if kind == "unlisted":
        return (f"tag_add_node(tag='{tag}', meaning='<what it covers>') when the node belongs in the tree; "
                f"or tag_set(note='{notes[0]}', remove=['{tag}']) when the note should not carry it")
    if kind == "unused":
        return f"tag_drop(tag='{tag}') when no note will carry it; leave it when notes are still to be tagged"
    if kind == "orphan":
        return f"tag_add_node(tag='{tag.rpartition('/')[0]}', meaning='<what it covers>')"
    if kind == "malformed" and notes:
        return f"tag_set(note='{notes[0]}', remove=['{tag}'], add=['<a well-formed tag>'])"

    # What is left is a hand edit of the tree file, which no tool here may write.
    return f"no tool here edits .wiki/tags.md; tell the user: {failure['fix']}"


def _describe_unwritten_ancestors(requested_tags: list[str],
                                  answer: str) -> str:
    """One line per requested tag the script left off because a descendant beside it implies it."""

    written = WRITTEN_TAGS_PATTERN.search(answer)
    if written is None:
        return ""
    written_tags = [tag.strip() for tag in written.group(1).split(",")]
    lines = []
    for requested in requested_tags:
        requested_tag = requested.strip().strip("/").casefold()
        descendants = [tag for tag in written_tags if tag.startswith(requested_tag + "/")]
        if requested_tag not in written_tags and descendants:
            lines.append(f"not written: {requested_tag} (implied by {descendants[0]}; "
                         f"tag_search(tag='{requested_tag}') still finds this note)")

    return "".join(f"\n{line}" for line in lines)


def set_note_tags(context: ServerContext,
                  note: str,
                  add: list[str] | None,
                  remove: list[str] | None) -> str:
    """Add or remove tags on one note. Every tag added must already be a node in the tree."""

    if not add and not remove:
        raise WorkspaceError("nothing to add or remove", "tag_set(note='a/b.md', add=['regulation/mifid'])")
    arguments = [note]
    for tag in add or []:
        arguments += ["--add", tag]
    for tag in remove or []:
        arguments += ["--remove", tag]
    try:
        answer = _run_tags(context, "set", arguments)
    except WorkspaceError as refusal:
        missing_nodes = MISSING_NODE_PATTERN.findall(refusal.message)
        if not missing_nodes:
            raise
        raise _build_missing_node_refusal(note, missing_nodes) from refusal

    return answer + _describe_unwritten_ancestors(add or [], answer)


def add_tag_node(context: ServerContext,
                 tag: str,
                 meaning: str | None,
                 aka: str | None) -> str:
    """List a new node in the tree. Do this before tag_set, never after it refuses."""

    arguments = [tag]
    if meaning:
        arguments += ["--meaning", meaning]
    if aka:
        arguments += ["--aka", aka]

    return _run_tags(context, "add", arguments)


def move_tag_node(context: ServerContext,
                  old: str,
                  new: str) -> str:
    """Rename, re-parent or merge a node, rewriting the tags: line of every note that carries it."""

    return _run_tags(context, "move", [old, new])


def drop_tag_node(context: ServerContext,
                  tag: str) -> str:
    """Remove an empty leaf. A node any note still carries is refused."""

    return _run_tags(context, "drop", [tag])


def check_tags(context: ServerContext) -> str:
    """Report where the notes and the tree disagree. Drift is an answer, not a failure."""

    # Parsed from the script's whole output, then fitted: a report cut at a character would not parse.
    result = vault_script_service.run_script(context, SCRIPT, _tag_arguments(context, "check", ["--json"]))
    if result.exit_code not in (0, EXIT_DRIFT):
        raise WorkspaceError(result.stderr or result.stdout or f"tags.py exited {result.exit_code}",
                             vault_script_service.build_script_fault_fix(SCRIPT))
    report = json.loads(result.stdout)
    for failure in report["failures"]:
        failure["fix"] = _restate_check_fix(failure)

    return output_utils.fit_answer(json.dumps(report, indent=2), context.max_output_chars,
                                   "fix the failures shown, then run tag_check again for the rest")


def list_pending_notes(context: ServerContext,
                       scope: str | None,
                       limit: int,
                       is_retag: bool) -> str:
    """The notes still to tag, as outlines, so they can be tagged without opening each one."""

    arguments = ["--limit", str(limit), "--index", context.index_name, "--json"]
    if scope:
        arguments += ["--scope", scope]
    if is_retag:
        arguments.append("--retag")

    return _run_tags(context, "pending", arguments)
