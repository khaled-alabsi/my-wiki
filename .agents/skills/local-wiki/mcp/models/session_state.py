from dataclasses import dataclass
from dataclasses import field


@dataclass
class SessionState:
    """What the server remembers between calls of one client session: reads already served, and repeated calls."""

    read_stamps: dict[str, list[int]] = field(default_factory=dict)       # "path|offset|limit" -> [mtime_ns, size]
    last_call_key: str = ""                                                 # tool name plus its arguments as JSON
    last_call_result: str = ""                                              # what that call returned or raised
    repeat_count: int = 0                                                   # how many times in a row it came out the same
