"""A search from the vault root is a search of the notes. The vault's machinery is searched only when it is named.

The chassis searched every hidden folder but `.git`. In a vault that is the server's own source, the
skill's references, the trash copies of every edited note and the inbox, all answering beside the notes.
"""

import dataclasses

import pytest

from models.workspace_errors import WorkspaceError
from services import ripgrep_service
from services import search_service

DECOY = "UNIQUE_DECOY_PHRASE about escalation thresholds"


@pytest.fixture
def searchable_context(context):
    """The throwaway vault with a real ripgrep, and the decoy phrase in one note and in three machinery folders."""

    (context.root / "regulatory" / "escalation.md").write_text(f"# Escalation\n\n{DECOY}\n", encoding="utf-8")
    (context.root / ".agents" / "skills" / "local-wiki" / "scripts" / "decoy.py").write_text(f"# {DECOY}\n", encoding="utf-8")
    (context.root / ".wiki" / ".trash").mkdir()
    (context.root / ".wiki" / ".trash" / "escalation.md").write_text(f"{DECOY}\n", encoding="utf-8")
    (context.root / ".input").mkdir()
    (context.root / ".input" / "scrap.md").write_text(f"{DECOY}\n", encoding="utf-8")

    return dataclasses.replace(context, ripgrep_executable=ripgrep_service.ensure_ripgrep())


def test_a_text_search_from_the_root_finds_the_note_and_no_machinery(searchable_context):
    found = search_service.search_text(searchable_context, "UNIQUE_DECOY_PHRASE", ".", None, False, 100)
    assert "regulatory/escalation.md" in found
    assert ".agents" not in found
    assert ".trash" not in found
    assert ".input" not in found


def test_a_name_search_from_the_root_lists_notes_and_no_machinery(searchable_context):
    found = search_service.find_files(searchable_context, "**/*", ".", 200)
    assert "regulatory/escalation.md" in found
    assert "decoy.py" not in found
    assert ".trash" not in found


def test_a_hidden_folder_is_still_searched_when_it_is_named(searchable_context):
    """The lookalike: the inbox is read through these tools, so naming it has to keep working."""

    found = search_service.search_text(searchable_context, "UNIQUE_DECOY_PHRASE", ".input", None, False, 100)
    assert ".input/scrap.md" in found


def test_a_search_that_finds_nothing_says_so_and_offers_no_option_the_tool_lacks(searchable_context):
    """The chassis' hint sent a model on 35 more calls: it read as "there is more to search"."""

    answer = search_service.search_text(searchable_context, "NO_SUCH_PHRASE_ANYWHERE", ".", None, False, 100)
    assert "no note contains" in answer
    assert "include_ignored" not in answer
    # An empty search is the usual last step before "the vault does not cover it", so the rule about that answer rides on it.
    assert "general knowledge" in answer


def test_a_note_git_ignores_is_still_a_note(searchable_context):
    """A folder kept out of version control is still part of the vault, and a search that skips it misses notes in silence."""

    (searchable_context.root / ".git").mkdir()
    (searchable_context.root / ".gitignore").write_text("private/\n", encoding="utf-8")
    (searchable_context.root / "private").mkdir()
    (searchable_context.root / "private" / "plan.md").write_text("UNIQUE_PRIVATE_PHRASE\n", encoding="utf-8")
    assert "private/plan.md" in search_service.search_text(searchable_context, "UNIQUE_PRIVATE_PHRASE", ".", None, False, 100)
    assert "private/plan.md" in search_service.find_files(searchable_context, "**/plan.md", ".", 200)


def test_a_regex_with_dot_star_is_a_regex_not_a_file_name_glob(searchable_context):
    """`open.*break` was refused four times in one run as "a file-name glob". It is the most ordinary regex there is."""

    found = search_service.search_text(searchable_context, "UNIQUE.*PHRASE", ".", None, False, 100)
    assert "regulatory/escalation.md" in found


def test_a_real_file_name_glob_is_still_sent_to_the_name_search(searchable_context):
    """The lookalike: `*.md` and `notes/**/*.md` search names, so they are still pointed at find_notes."""

    for glob_pattern in ("*.md", "regulatory/**/*.md"):
        with pytest.raises(WorkspaceError) as refusal:
            search_service.search_text(searchable_context, glob_pattern, ".", None, False, 100)
        assert "find_notes(" in str(refusal.value)
