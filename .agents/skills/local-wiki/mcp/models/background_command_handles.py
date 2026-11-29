import subprocess
import threading
from collections import deque
from dataclasses import dataclass
from dataclasses import field


@dataclass
class RunningCommand:
    """One background command: its process, the command text, and the newest output lines a reader thread collects."""

    command: str
    process: subprocess.Popen
    output_lines: deque = field(default_factory=lambda: deque(maxlen=2000))
    reader_thread: threading.Thread | None = None
    was_stopped: bool = False


@dataclass
class BackgroundCommandHandles:
    """The live background processes of one server process, by id. Live objects: never written to disk."""

    commands: dict[str, RunningCommand] = field(default_factory=dict)
    next_id: int = 1
