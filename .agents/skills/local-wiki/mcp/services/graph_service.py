"""The link and tag graph: what relates to what, what mandates a thing, what replaced it, what a tag covers."""

import json

from models.server_context import ServerContext
from models.workspace_errors import WorkspaceError
from services import vault_script_service
from utils import output_utils

SCRIPT = "graph.py"
# graph.py exits 1 when a query found nothing. That is an answer ("no backlinks", "a leaf has no children"),
# so it is returned like any other; every other non-zero code is still a refusal.
EXIT_NOTHING_FOUND = 1
QUERY_OK_CODES = (0, EXIT_NOTHING_FOUND)
# The most rows one graph answer carries, whatever limit the call asks for. The answer still gives the full count.
RESULTS_MAX = 200
NARROW_HINT = "pass a smaller limit, or ask about one note, one tag or one folder instead of the whole vault"
QUESTIONS = ("neighbors", "backlinks", "orphans", "hubs", "broken", "oneway", "components", "concept", "type")


def _graph_arguments(context: ServerContext,
                     subcommand: str,
                     arguments: list[str]) -> list[str]:
    return [subcommand, "--vault", str(context.root), *arguments]


def query_graph(context: ServerContext,
                question: str,
                value: str | None,
                limit: int,
                as_of: str | None) -> str:
    """Ask the graph one question. The question name is the graph.py flag, without its dashes."""

    if question not in QUESTIONS:
        raise WorkspaceError(f"unknown question '{question}'; the questions are: {', '.join(QUESTIONS)}",
                             "graph_query(question='neighbors', value='<a note path>')")
    takes_value = question in ("neighbors", "backlinks", "concept", "type")
    if takes_value and not value:
        raise WorkspaceError(f"the '{question}' question needs a value", f"graph_query(question='{question}', value='<note path or term>')")
    flag = [f"--{question}", value] if takes_value else [f"--{question}"]
    arguments = _graph_arguments(context, "query", [*flag, "--json", "--limit", str(output_utils.clamp_count(limit, RESULTS_MAX))])
    if as_of:
        arguments += ["--as-of", as_of]

    return vault_script_service.run_script_for_text(context, SCRIPT, arguments, QUERY_OK_CODES, NARROW_HINT)


def search_by_tag(context: ServerContext,
                  tag: str,
                  limit: int) -> str:
    """Notes under a tag node AND under every node below it, because a note under a child is under its ancestors."""

    if not tag.strip():
        raise WorkspaceError("tag is empty", "tag_search(tag='regulation/mifid')")
    arguments = _graph_arguments(context, "query", ["--tag", tag, "--json", "--limit", str(output_utils.clamp_count(limit, RESULTS_MAX))])

    return vault_script_service.run_script_for_text(context, SCRIPT, arguments, QUERY_OK_CODES, NARROW_HINT)


def list_tag_children(context: ServerContext,
                      tag: str | None,
                      limit: int) -> str:
    """One level of the tag tree: the top nodes, or the children of one node. Walk it, never load it whole."""

    level = ["--tag-tree"] if not tag else ["--tag-tree", tag]
    arguments = _graph_arguments(context, "query", [*level, "--json", "--limit", str(output_utils.clamp_count(limit, RESULTS_MAX))])
    # Parsed from the script's whole output, then fitted: a level cut at a character would not parse.
    result = vault_script_service.run_script(context, SCRIPT, arguments)
    if result.exit_code not in QUERY_OK_CODES:
        raise WorkspaceError(result.stderr or result.stdout or f"graph.py exited {result.exit_code}",
                             vault_script_service.build_script_fault_fix(SCRIPT))
    answer = json.loads(result.stdout)
    # A node that only a note's tags: line names is drift, not vocabulary. Shown among the real
    # nodes it reads as usable, and tag_set then refuses it.
    unlisted_nodes = [node for node in answer["results"] if not node["listed"]]
    if unlisted_nodes:
        answer["results"] = [node for node in answer["results"] if node["listed"]]
        answer["count"] = len(answer["results"])
        answer["not_in_tree"] = unlisted_nodes
        answer["not_in_tree_note"] = ("named by a note's tags: line but NOT a node of the tree; tag_set refuses these. "
                                      "Pick from results, or list one with tag_add_node first")

    return output_utils.fit_answer(json.dumps(answer), context.max_output_chars, "walk one node at a time: tag_tree(tag='<one child>')")


def suggest_links(context: ServerContext,
                  note_path: str,
                  limit: int) -> str:
    """Notes this one probably relates to but does not link yet."""

    arguments = _graph_arguments(context, "suggest", ["--path", note_path, "-k", str(limit)])

    return vault_script_service.run_script_for_text(context, SCRIPT, arguments)


def rebuild_graph(context: ServerContext) -> str:
    """Rebuild the edge store from the manifest. The markdown is the source of truth; this is only its cache."""

    arguments = _graph_arguments(context, "scan", [])

    return vault_script_service.run_script_for_text(context, SCRIPT, arguments)


def load_json(text: str) -> dict | list:
    """Parse a graph answer that was asked for --json, for callers that need the values rather than the page."""

    return json.loads(text)
