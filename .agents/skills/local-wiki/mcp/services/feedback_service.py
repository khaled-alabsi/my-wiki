import json
from datetime import datetime
from datetime import timezone

from models.server_context import ServerContext
from models.workspace_errors import WorkspaceError

PROBLEM_KINDS = ("deadlock", "missing_tool", "insufficient_tool", "confusing_refusal", "wrong_instruction",
                 "missing_instruction", "contradiction", "wasted_effort", "other")
NUDGE_THRESHOLD = 3


def report_problem(context: ServerContext,
                   kind: str,
                   summary: str,
                   detail: str) -> str:
    """Append a problem report to the feedback file; a repeat of the same kind and summary raises its count instead."""

    if kind not in PROBLEM_KINDS:
        raise WorkspaceError(f"unknown kind '{kind}'; the kinds are: {', '.join(PROBLEM_KINDS)}",
                             f"report_problem(kind='other', summary='{summary[:60]}')")
    if not summary.strip():
        raise WorkspaceError("summary is empty", "report_problem(kind=..., summary='<one sentence>')")
    feedback_file = context.feedback_file
    feedback_file.parent.mkdir(parents=True, exist_ok=True)
    records = [json.loads(line) for line in feedback_file.read_text().splitlines() if line.strip()] if feedback_file.exists() else []
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    existing = next((record for record in records if record["kind"] == kind and record["summary"] == summary), None)
    if existing is None:
        existing = {"first_seen": now, "last_seen": now, "kind": kind, "summary": summary, "detail": detail, "count": 1}
        records.append(existing)
    else:
        existing["count"] += 1
        existing["last_seen"] = now
        existing["detail"] = detail or existing["detail"]
    feedback_file.write_text("".join(json.dumps(record, ensure_ascii=False) + "\n" for record in records))
    message = f"recorded ({kind}, reported {existing['count']} time(s)); the operator reads this file"
    if existing["count"] >= NUDGE_THRESHOLD:
        message += ". It is already recorded - IF YOUR WORK IS FINISHED, stop calling tools and answer."

    return message
