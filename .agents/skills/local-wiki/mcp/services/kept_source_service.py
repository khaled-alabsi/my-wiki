"""Kept sources: the verbatim copies of inbox files the vault holds beside the notes from them.

A file dropped in a reserved inbox folder (`.input/articles/`, `.input/code-analysis/`) is filed
like any other and then KEPT: copied into `<vault>/articles/<slug>/` or
`<vault>/code-analysis/<slug>/` with its resources, body byte-identical, wired to the notes derived
from it. `keep_source.py` is the only writer; this service launches it and reads its ledger.

What a kept source is never used for matters as much as what it is: it is not a filing destination,
not counted as a note, and NEVER evidence that a claim is already covered. A claim that exists only
in a kept source is not in the vault's notes.
"""

from models.server_context import ServerContext
from models.workspace_errors import WorkspaceError
from services import path_service
from services import vault_script_service

SCRIPT = "keep_source.py"
INBOX_DIRECTORY = ".input"


def list_kept(context: ServerContext,
              kind: str = "",
              limit: int = 40) -> str:
    """The vault's kept sources and the notes derived from each. A ledger read, never the files themselves."""

    arguments = ["--vault", str(context.root), "list", "--limit", str(max(1, min(limit, 200)))]
    if kind:
        arguments += ["--kind", kind]
    return vault_script_service.run_script_for_text(context, SCRIPT, arguments)


def keep(context: ServerContext,
         source: str,
         derived: list[str] | None = None) -> str:
    """Keep one reserved-folder inbox file in the vault, with its resources.

    Call it only AFTER that source's units are covered by the notes you wrote: keeping a source
    whose knowledge was never filed archives an artifact and loses what it said.
    """

    resolved = path_service.resolve_readable_path(context, source)
    shown = path_service.render_path(context, resolved).replace("\\", "/")
    if not shown.startswith(INBOX_DIRECTORY + "/"):
        raise WorkspaceError(
            f"'{shown}' is not in this vault's staging folder",
            "keep_source only ever copies a file out of .input/<reserved folder>/; "
            "use inbox_list to see what is there")
    arguments = ["--vault", str(context.root), "keep", str(resolved)]
    for note in derived or []:
        arguments += ["--derived", note]

    return vault_script_service.run_script_for_text(context, SCRIPT, arguments)


def provenance(context: ServerContext,
               note: str) -> str:
    """Which kept source a note's claims were extracted from, if any."""

    return vault_script_service.run_script_for_text(
        context, SCRIPT, ["--vault", str(context.root), "derived", note])
