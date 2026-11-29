import difflib

MAX_DIFF_CHARS = 2500


def render_change_summary(path: str,
                          old_text: str,
                          new_text: str) -> str:
    """Render '+added -removed' and a unified diff of the change, cut when long, so the model can confirm its edit."""

    diff_lines = list(difflib.unified_diff(old_text.splitlines(), new_text.splitlines(), f"a/{path}", f"b/{path}",
                                           n=2, lineterm=""))
    added_count = sum(1 for line in diff_lines if line.startswith("+") and not line.startswith("+++"))
    removed_count = sum(1 for line in diff_lines if line.startswith("-") and not line.startswith("---"))
    diff_text = "\n".join(diff_lines[2:])
    if len(diff_text) > MAX_DIFF_CHARS:
        diff_text = diff_text[:MAX_DIFF_CHARS] + "\n..."
    summary = f"+{added_count} -{removed_count}\n{diff_text}"

    return summary
