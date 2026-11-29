"""The agent's own record of what it decided and how that turned out. Never the vault's knowledge."""

from models.server_context import ServerContext
from models.workspace_errors import WorkspaceError
from services import vault_script_service

SCRIPT = "memory.py"
DECISIONS = ("place", "split", "merge", "link", "dedupe-skip", "new-folder")
# The local skill's modes that record decisions. A model on these tools has no skill loaded, so each carries its meaning.
MODES = {
    "intake": "filing something from the inbox",
    "update": "filing material the user handed over in the conversation",
    "integrate": "making a file the user copied straight into the vault part of the wiki, where it sits",
    "reshape": "restructuring notes that already exist",
    "tag": "tagging notes",
}
OUTCOMES = ("confirmed", "corrected")
# The kinds of decision the memory script files under. A model cannot guess these, so they are checked here and named in the refusal.
SCOPES = ("placement", "linking", "splitting", "glossary", "intake", "answering")


def _require_known_scope(scope: str | None,
                         tool_name: str) -> None:
    if scope is not None and scope not in SCOPES:
        raise WorkspaceError(f"unknown scope '{scope}'; a scope is a kind of decision, one of: {', '.join(SCOPES)}",
                             f"{tool_name}() with no scope covers all of them, or {tool_name}(scope='{SCOPES[0]}')")


def _memory_arguments(context: ServerContext,
                      subcommand: str,
                      arguments: list[str]) -> list[str]:
    return ["--vault", str(context.root), subcommand, *arguments]


def record_decision(context: ServerContext,
                    mode: str,
                    decision: str,
                    target: str,
                    alternatives: str | None,
                    rationale: str | None,
                    applied_rule: str | None) -> str:
    """Log one reversible decision and get its id back, so a later correction can close it."""

    if mode not in MODES:
        kinds = "; ".join(f"{name} = {meaning}" for name, meaning in MODES.items())
        raise WorkspaceError(f"unknown mode '{mode}'. mode is the kind of work the decision was made in: {kinds}",
                             f"memory_record(mode='intake', decision='{decision}', target='{target}', ...)")
    if decision not in DECISIONS:
        raise WorkspaceError(f"unknown decision '{decision}'; they are: {', '.join(DECISIONS)}",
                             "memory_record(decision='place', ...)")
    arguments = ["--mode", mode, "--decision", decision, "--target", target, "--quiet"]
    for flag, value in (("--alternatives", alternatives), ("--rationale", rationale), ("--applied-rule", applied_rule)):
        if value:
            arguments += [flag, value]
    episode_id = vault_script_service.run_script_for_text(context, SCRIPT, _memory_arguments(context, "record", arguments)).strip()
    next_step = (f"recorded, and nothing more is owed now. It stays open until the user reacts: "
                 f"memory_close(episode_id='{episode_id}', outcome='confirmed') when they accept it, "
                 f"outcome='corrected' with correction='<what they changed>' when they move or change it")

    return f"{episode_id}\n{next_step}"


def close_decision(context: ServerContext,
                   episode_id: str,
                   outcome: str,
                   correction: str | None) -> str:
    """Say how a decision turned out. A correction outranks any amount of silent success."""

    if outcome not in OUTCOMES:
        raise WorkspaceError(f"outcome must be one of: {', '.join(OUTCOMES)}",
                             "memory_close(episode_id='EP-238', outcome='corrected', correction='<where it should have gone>')")
    arguments = ["--id", episode_id, "--outcome", outcome]
    if correction:
        arguments += ["--correction", correction]

    return vault_script_service.run_script_for_text(context, SCRIPT, _memory_arguments(context, "close", arguments))


def query_episodes(context: ServerContext,
                   scope: str | None,
                   outcome: str | None,
                   since: str | None,
                   limit: int) -> str:
    """A bounded look at recent decisions. Never the whole log."""

    _require_known_scope(scope, "memory_query")
    arguments = ["--limit", str(limit), "--json"]
    for flag, value in (("--scope", scope), ("--outcome", outcome), ("--since", since)):
        if value:
            arguments += [flag, value]

    return vault_script_service.run_script_for_text(context, SCRIPT, _memory_arguments(context, "query", arguments))


def list_rules(context: ServerContext,
               scope: str | None) -> str:
    """The validated rules loaded for one scope. Only these may change a decision, and each one must then be named."""

    _require_known_scope(scope, "memory_rules")
    arguments = ["--json"] + (["--scope", scope] if scope else [])

    return vault_script_service.run_script_for_text(context, SCRIPT, _memory_arguments(context, "rules", arguments))


def run_promotion_gate(context: ServerContext,
                       is_dry_run: bool) -> str:
    """Apply the evidence gate. Run at the end of every writing run, and announce every promotion it reports."""

    arguments = ["--json"] + (["--dry-run"] if is_dry_run else [])

    return vault_script_service.run_script_for_text(context, SCRIPT, _memory_arguments(context, "promote", arguments))
