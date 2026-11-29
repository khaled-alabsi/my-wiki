from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class AccessArea:
    """One folder or file the tools may reach, and whether mutations are allowed inside it. The most specific area wins."""

    path: Path                          # resolved absolute folder or file
    is_writable: bool                   # False: read and search only; write, edit, move and delete are refused
