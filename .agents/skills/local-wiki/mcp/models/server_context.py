from dataclasses import dataclass
from dataclasses import field
from pathlib import Path

from models.access_area import AccessArea
from models.background_command_handles import BackgroundCommandHandles
from models.session_state import SessionState


@dataclass(frozen=True)
class ServerContext:
    """What every tool needs for the life of the server process: which vault it serves and what it may do there."""

    root: Path                          # the vault root; every relative path argument starts here
    vault_name: str                     # the slug this server answers as, so two vaults are never confused
    index_name: str                     # the vault's routing map, normally index.md
    capabilities: frozenset[str]        # granted capability names, see models/access_modes.py
    scripts_directory: Path             # <vault>/.agents/skills/local-wiki/scripts, the machinery this server drives
    python_executable: str              # the interpreter those scripts run under; the rag venv when there is one
    rag_executable: Path | None         # <vault>/.rag/bin/rag, or None when the vault has no semantic index
    command_timeout_s: float            # upper bound for one script or shell call; a tool argument can only lower it
    max_output_chars: int               # a longer tool result keeps its head and tail around a "..." line
    ripgrep_executable: str             # the rg binary the literal-text search tool runs
    access_areas: tuple[AccessArea, ...]  # the vault plus every extra area; nothing outside them is reachable
    is_shell_guarded: bool              # run_command parses each command and refuses what leaves the vault
    feedback_file: Path | None = None   # where report_problem appends; None means the tool is not offered
    can_ask_user: bool = False          # offer ask_user, which asks through the client when it supports elicitation
    background_commands: BackgroundCommandHandles = field(default_factory=BackgroundCommandHandles)  # live, never serialised
    session_state: SessionState = field(default_factory=SessionState)  # a fresh session is always empty, so this default is always right
