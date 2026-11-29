from dataclasses import dataclass
from dataclasses import field
from pathlib import Path

from models.server_context import ServerContext


@dataclass
class CommandCheckHandles:
    """Scratch for checking one command string: where cd has moved the working directory, and the violations so far."""

    context: ServerContext
    command: str
    working_directory: Path = None      # starts at the root; set in __post_init__
    violations: list[str] = field(default_factory=list)

    def __post_init__(self) -> None:
        if self.working_directory is None:
            self.working_directory = self.context.root
