import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

from models import access_modes
from models.access_area import AccessArea
from models.server_context import ServerContext
from models.transport_context import TransportContext
from models.workspace_errors import WorkspaceError
from services import ripgrep_service

DEFAULT_COMMAND_TIMEOUT_S = 180
DEFAULT_MAX_OUTPUT_CHARS = 30_000
DEFAULT_INDEX_NAME = "index.md"
DEFAULT_MODE = "full"
# serve.py hands the vault's UI a port from (10000, 19999). This range never overlaps it, and the
# derivation below is salted, so a vault's UI and its MCP server can never land on one number.
MCP_PORT_RANGE = (20000, 29999)
PORT_SALT = "#mcp"
CONFIG_FILE = ".wiki/wiki-config.json"
SCRIPTS_DIRECTORY = ".agents/skills/local-wiki/scripts"
RAG_LAUNCHER = ".rag/bin/rag"
RAG_PYTHON = ".rag/.venv/bin/python"
FEEDBACK_FILE = ".wiki/agent-memory/mcp-feedback.jsonl"
# The vault's own machinery is readable but never writable through these tools: it is changed by the
# scripts that own it, and a model editing a manifest by hand is how a cache starts lying.
READ_ONLY_AREAS = (".wiki", ".rag", ".agents", ".input", ".git")
SLUG_SEPARATOR = re.compile(r"[^a-z0-9]+")


def derive_vault_name(vault: Path) -> str:
    """The name this server answers as, taken from the vault's own folder so two vaults are never confused."""

    slug = SLUG_SEPARATOR.sub("-", vault.name.lower()).strip("-")

    return slug or "vault"


def derive_port(vault: Path) -> int:
    """A stable port of this vault's own, derived from its absolute path.

    Two vaults must never default to one port. A collision is not merely a failed bind: the server
    that loses the race is gone, and every later request to that number is answered by the OTHER
    vault, so an agent reads someone else's notes believing they are yours.
    """

    low, high = MCP_PORT_RANGE
    digest = hashlib.sha256(f"{vault}{PORT_SALT}".encode("utf-8")).digest()

    return low + int.from_bytes(digest[:4], "big") % (high - low + 1)


def read_vault_settings(vault: Path) -> dict:
    """The vault's committed MCP settings, so every contributor's client agrees. A bad file falls back, never refuses."""

    config_path = vault / CONFIG_FILE
    try:
        return json.loads(config_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _find_python(vault: Path) -> str:
    """The interpreter the vault's scripts run under: its rag venv when there is one, else this process's."""

    candidate = vault / RAG_PYTHON

    return str(candidate) if candidate.is_file() else sys.executable


def _build_parser() -> argparse.ArgumentParser:
    mode_lines = "\n".join(
        f"  {name:<13} {', '.join(sorted(capabilities)):<48} {access_modes.MODE_DESCRIPTIONS[name]}"
        for name, capabilities in access_modes.MODES.items())
    parser = argparse.ArgumentParser(prog="wiki-mcp",
                                     description="MCP server giving any agent the tools to read, file into and maintain ONE notes vault.",
                                     epilog=f"modes:\n{mode_lines}",
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--vault", required=True, help="the vault root; every path is confined to it")
    parser.add_argument("--mode", choices=list(access_modes.MODES), help="a named set of capabilities, see below")
    parser.add_argument("--capabilities", help=f"comma-separated custom set instead of --mode: {','.join(access_modes.CAPABILITIES)}")
    parser.add_argument("--index", help=f"the vault's routing map (default: its wiki-config.json, else {DEFAULT_INDEX_NAME})")
    parser.add_argument("--ask-user", action="store_true",
                        help="offer ask_user; clients that support MCP elicitation show the question to the vault's owner")
    parser.add_argument("--shell-guard", choices=["on", "off"],
                        help="on: run_command parses each command and refuses what leaves the vault (default: on)")
    parser.add_argument("--command-timeout", type=float, default=DEFAULT_COMMAND_TIMEOUT_S, help="max seconds per script or command")
    parser.add_argument("--max-output-chars", type=int, default=DEFAULT_MAX_OUTPUT_CHARS, help="tool results longer than this are cut")
    parser.add_argument("--transport", choices=["stdio", "http"], default="stdio",
                        help="stdio when a client spawns the server (default), http for a long-running service")
    parser.add_argument("--host", default="127.0.0.1", help="http only: interface to bind")
    parser.add_argument("--port", type=int, help="http only: port to listen on; defaults to this vault's own derived port")

    return parser


def _parse_capabilities(parser: argparse.ArgumentParser,
                        arguments: argparse.Namespace,
                        settings: dict) -> frozenset[str]:
    if arguments.mode and arguments.capabilities:
        parser.error("pass --mode or --capabilities, not both")
    requested_mode = arguments.mode or (None if arguments.capabilities else settings.get("mcp_capabilities", DEFAULT_MODE))
    if requested_mode is not None:
        if requested_mode not in access_modes.MODES:
            parser.error(f"unknown mode '{requested_mode}'; the modes are: {', '.join(access_modes.MODES)}")

        return access_modes.MODES[requested_mode]
    requested = {name.strip() for name in arguments.capabilities.split(",") if name.strip()}
    unknown = sorted(requested - set(access_modes.CAPABILITIES))
    if unknown:
        parser.error(f"unknown capabilities: {', '.join(unknown)}; known: {', '.join(access_modes.CAPABILITIES)}")
    if not requested:
        parser.error("--capabilities is empty")

    return frozenset(requested)


def _build_access_areas(vault: Path) -> tuple[AccessArea, ...]:
    """The vault is writable; its machinery folders are not. Nothing outside the vault is an area at all."""

    areas = [AccessArea(path=vault, is_writable=True)]
    for name in READ_ONLY_AREAS:
        candidate = vault / name
        if candidate.exists():
            areas.append(AccessArea(path=candidate, is_writable=False))

    return tuple(areas)


def parse_contexts(argv: list[str]) -> tuple[ServerContext, TransportContext]:
    """Build the server and transport contexts, refusing a missing vault or an unusable one by name."""

    parser = _build_parser()
    arguments = parser.parse_args(argv)
    vault = Path(arguments.vault).expanduser().resolve()
    if not vault.is_dir():
        parser.error(f"--vault {arguments.vault} is not a directory")
    scripts_directory = vault / SCRIPTS_DIRECTORY
    if not scripts_directory.is_dir():
        parser.error(f"{vault} has no local wiki skill at {SCRIPTS_DIRECTORY}; "
                     "run the wiki skill's init or adopt mode against it first")

    # STEP 1: the vault's committed settings decide what a flag does not override
    settings = read_vault_settings(vault)
    capabilities = _parse_capabilities(parser, arguments, settings)
    index_name = arguments.index or settings.get("index_name") or DEFAULT_INDEX_NAME
    shell_guard = arguments.shell_guard or settings.get("mcp_shell_guard", "on")

    # STEP 2: locate the machinery this server drives, without demanding that all of it be present
    rag_launcher = vault / RAG_LAUNCHER
    ripgrep_executable = ""
    if access_modes.SEARCH in capabilities:
        try:
            ripgrep_executable = ripgrep_service.ensure_ripgrep()
        except WorkspaceError as error:
            parser.error(str(error))

    # STEP 3: the transport, whose port is this vault's own unless one was given
    port = arguments.port if arguments.port is not None else settings.get("mcp_port") or derive_port(vault)
    server_context = ServerContext(root=vault,
                                   vault_name=derive_vault_name(vault),
                                   index_name=index_name,
                                   capabilities=capabilities,
                                   scripts_directory=scripts_directory,
                                   python_executable=_find_python(vault),
                                   rag_executable=rag_launcher if rag_launcher.is_file() else None,
                                   command_timeout_s=arguments.command_timeout,
                                   max_output_chars=arguments.max_output_chars,
                                   ripgrep_executable=ripgrep_executable,
                                   access_areas=_build_access_areas(vault),
                                   is_shell_guarded=shell_guard == "on",
                                   feedback_file=vault / FEEDBACK_FILE,
                                   can_ask_user=arguments.ask_user)
    transport_context = TransportContext(transport=arguments.transport,
                                         host=arguments.host,
                                         port=int(port))

    return server_context, transport_context
