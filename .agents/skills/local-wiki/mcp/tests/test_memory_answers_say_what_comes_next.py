"""A model with no wiki skill loaded cannot know what `mode` means or when an episode is closed, unless the tool says so.

These run the vault's real memory script, copied into the throwaway vault.
"""

import shutil
from pathlib import Path

import pytest

from models.workspace_errors import WorkspaceError
from services import memory_service

REAL_SCRIPTS = Path(__file__).resolve().parents[2] / "scripts"


@pytest.fixture
def memory_context(context):
    for script in REAL_SCRIPTS.glob("*.py"):
        shutil.copy(script, context.scripts_directory / script.name)

    return context


def test_an_unknown_mode_is_refused_with_the_real_list(memory_context):
    """Three runs in a row guessed `mode`: once "intake", twice "place", and every guess was stored."""

    with pytest.raises(WorkspaceError) as refusal:
        memory_service.record_decision(memory_context, "place", "place", "products/pip.md", None, None, None)
    shown = str(refusal.value)
    for mode in memory_service.MODES:
        assert mode in shown
    assert "memory_record(mode='intake'" in shown


def test_a_recorded_decision_says_when_to_close_it(memory_context):
    """A model wrote: "I think I need to wait for a memory_promote call or similar", and left the episode open."""

    answer = memory_service.record_decision(memory_context, "intake", "place", "products/pip.md", None, None, None)
    episode_id = answer.splitlines()[0]
    assert episode_id.startswith("EP-")
    assert f"memory_close(episode_id='{episode_id}'" in answer
    assert "confirmed" in answer and "corrected" in answer


def test_an_unknown_scope_is_refused_with_the_real_list(memory_context):
    """A model asked for the rules of scope "escalation" and got a raw command-line usage error back."""

    for call in (lambda: memory_service.list_rules(memory_context, "escalation"),
                 lambda: memory_service.query_episodes(memory_context, "escalation", None, None, 20)):
        with pytest.raises(WorkspaceError) as refusal:
            call()
        shown = str(refusal.value)
        assert "usage:" not in shown
        for scope in memory_service.SCOPES:
            assert scope in shown


def test_no_scope_at_all_is_still_every_scope(memory_context):
    """The lookalike: leaving scope out is legal and asks about all of them."""

    assert memory_service.list_rules(memory_context, None) is not None
