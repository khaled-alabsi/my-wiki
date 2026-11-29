from models.server_context import ServerContext

# writes every command legitimately needs wherever it runs: discarding output, the terminal, and the temp folders
ALWAYS_WRITABLE_RULES = ('(allow file-write* (literal "/dev/null") (literal "/dev/zero") (literal "/dev/tty") '
                         '(literal "/dev/stdout") (literal "/dev/stderr") '
                         '(subpath "/private/tmp") (subpath "/private/var/folders"))')


def _quote_profile_path(path) -> str:
    quoted = str(path).replace("\\", "\\\\").replace('"', '\\"')

    return f'"{quoted}"'


def build_write_sandbox_profile(context: ServerContext) -> str:
    """Build a macOS sandbox profile that allows reads and denies every write outside the writable areas."""

    rules = ["(version 1)", "(allow default)", '(deny file-write* (subpath "/"))', ALWAYS_WRITABLE_RULES]
    # the last matching rule wins, so areas go from widest to most specific
    for area in sorted(context.access_areas, key=lambda area: len(area.path.parts)):
        action = "allow" if area.is_writable else "deny"
        filter_name = "subpath" if area.path.is_dir() else "literal"
        rules.append(f"({action} file-write* ({filter_name} {_quote_profile_path(area.path)}))")
    profile = "".join(rules)

    return profile
