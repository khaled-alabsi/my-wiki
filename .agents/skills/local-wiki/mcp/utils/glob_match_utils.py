import re
from pathlib import PurePosixPath

BRACE_PATTERN = re.compile(r"\{([^{}]*)\}")


def expand_braces(pattern: str) -> list[str]:
    """Expand '{a,b}' alternatives, innermost first: '*.{ts,tsx}' -> ['*.ts', '*.tsx']."""

    match = BRACE_PATTERN.search(pattern)
    if match is None:
        return [pattern]
    expanded = []
    for alternative in match.group(1).split(","):
        expanded += expand_braces(pattern[:match.start()] + alternative + pattern[match.end():])

    return expanded


def is_path_matching_glob(relative_path: str,
                          pattern: str) -> bool:
    """Match a '/'-separated relative path the way .gitignore globs read: a pattern without '/' matches the file name
    at any depth, one with '/' matches the whole path from the root, and '**' spans any number of folders."""

    path = PurePosixPath(relative_path)
    for alternative in expand_braces(pattern.removeprefix("./")):
        if "/" not in alternative:
            if path.match(alternative):
                return True
        elif path.full_match(alternative):
            return True

    return False
