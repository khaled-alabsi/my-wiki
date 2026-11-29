import shutil
import subprocess
import sys
from pathlib import Path

from models.workspace_errors import WorkspaceError

# Test seams: the binary name looked up, and the command that installs it into the running interpreter's
# environment. The PyPI "ripgrep" wheel ships the rg binary into that environment's bin directory.
RIPGREP_NAME = "rg"
INSTALL_COMMAND = [sys.executable, "-m", "pip", "install", "--quiet", "ripgrep"]


def _find_ripgrep() -> str | None:
    on_path = shutil.which(RIPGREP_NAME)
    if on_path:
        return on_path
    beside_interpreter = Path(sys.executable).parent / RIPGREP_NAME
    if beside_interpreter.is_file():
        return str(beside_interpreter)

    return None


def ensure_ripgrep() -> str:
    """Return the rg binary, pip-installing ripgrep into this environment first when it is missing."""

    found = _find_ripgrep()
    if found:
        return found
    # stdout belongs to the MCP stdio protocol, so installer output goes to stderr
    completed = subprocess.run(INSTALL_COMMAND, stdout=sys.stderr, stderr=sys.stderr, check=False)
    installed = _find_ripgrep()
    if completed.returncode != 0 or installed is None:
        raise WorkspaceError(f"ripgrep is not installed and could not install ripgrep with: {' '.join(INSTALL_COMMAND)}")

    return installed
