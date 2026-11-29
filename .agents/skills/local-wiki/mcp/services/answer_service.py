"""Where a long answer is kept: `.wiki/answers/`, and nowhere else.

An answer file is not a note. It is derived from notes that may since have changed, so it never goes
into the notes tree, is never indexed, and is never cited as a source by a later run.
"""

import re
from datetime import date

from models.server_context import ServerContext
from models.workspace_errors import WorkspaceError
from services import path_service

ANSWERS_DIRECTORY = ".wiki/answers"
SLUG_ALLOWED = re.compile(r"[^a-z0-9]+")


def _slugify(question: str) -> str:
    slug = SLUG_ALLOWED.sub("-", question.strip().lower()).strip("-")

    return slug[:60] or "answer"


def write_answer(context: ServerContext,
                 question: str,
                 markdown: str) -> str:
    """Keep a long answer under .wiki/answers/, named for the question and the day it was answered."""

    if not question.strip():
        raise WorkspaceError("question is empty", "answer_write(question='<what was asked>', markdown=...)")
    if not markdown.strip():
        raise WorkspaceError("there is no answer to write", "answer_write(question=..., markdown='<the answer, with its citations>')")
    answers = context.root / ANSWERS_DIRECTORY
    answers.mkdir(parents=True, exist_ok=True)
    stem = f"{date.today().isoformat()}-{_slugify(question)}"
    destination = answers / f"{stem}.md"
    # Re-asking the same question on the same day is normal, and the older answer is evidence of what
    # the notes said then. Never overwrite it.
    attempt = 2
    while destination.exists():
        destination = answers / f"{stem}-{attempt}.md"
        attempt += 1
    body = f"# {question.strip()}\n\n_Answered {date.today().isoformat()}. Derived from the notes as they stood that day; not a source._\n\n{markdown.rstrip()}\n"
    destination.write_text(body, encoding="utf-8")

    return f"answer kept at {path_service.render_path(context, destination)} — it is not a note and is never indexed"
