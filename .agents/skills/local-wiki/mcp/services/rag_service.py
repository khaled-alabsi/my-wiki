"""The vault's semantic index: the search that finds a note phrased in words nobody searched for."""

import subprocess

from models.server_context import ServerContext
from models.workspace_errors import WorkspaceError
from utils import output_utils

MISSING_INDEX_FIX = "run `bash .rag/bootstrap.sh && .rag/bin/rag update` in the vault, then search again"


# The most hits, and the most lines per hit, one semantic search returns whatever the call asks for.
HITS_MAX = 20
HIT_LINES_MAX = 20

def _require_rag(context: ServerContext) -> str:
    if context.rag_executable is None or not context.rag_executable.is_file():
        raise WorkspaceError("this vault has no working semantic index (.rag/bin/rag)", MISSING_INDEX_FIX)

    return str(context.rag_executable)


def _run_rag(context: ServerContext,
             arguments: list[str]) -> str:
    completed = subprocess.run([_require_rag(context), *arguments], cwd=str(context.root),
                               capture_output=True, text=True, timeout=context.command_timeout_s)
    if completed.returncode != 0:
        raise WorkspaceError(completed.stderr.strip() or f"rag exited {completed.returncode}", MISSING_INDEX_FIX)

    return output_utils.fit_answer(completed.stdout.rstrip("\n"), context.max_output_chars,
                                   "pass a smaller k or fewer lines, or limit the search with path='<folder>/**'")


def search_vault(context: ServerContext,
                 query: str,
                 k: int,
                 path: str | None,
                 lines: int) -> str:
    """Search the notes by meaning; every hit names the file it came from, which is what you open next."""

    if not query.strip():
        raise WorkspaceError("query is empty", "vault_search(query='a full sentence, not a keyword')")
    # `--json` is a TOP-LEVEL rag flag and must come before the subcommand; after it, argparse refuses.
    arguments = ["search", query, "-k", str(output_utils.clamp_count(k, HITS_MAX)), "--lines", str(output_utils.clamp_count(lines, HIT_LINES_MAX))]
    if path:
        arguments += ["--path", path]

    return _run_rag(context, arguments)


def describe_index(context: ServerContext) -> str:
    """What the semantic index currently holds, and when it was last refreshed."""

    return _run_rag(context, ["status"])


def refresh_index(context: ServerContext) -> str:
    """Re-embed what changed since the last run. Called once after a run that wrote, never per file."""

    return _run_rag(context, ["update", "--quiet"]) or "semantic index refreshed"
