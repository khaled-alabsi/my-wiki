"""Routing reports what the index SAYS, and says nothing when the index claims nothing."""

import pytest

from models.workspace_errors import WorkspaceError
from services import index_service


def test_a_known_subject_routes_to_the_folder_that_claims_it(context):
    answer = index_service.route_material(context, "the escalation threshold for a breach", 5)
    assert answer.startswith("regulatory/")


def test_a_candidate_carries_the_place_here_line_it_rests_on(context):
    answer = index_service.route_material(context, "a new instrument's disclosure sheet", 5)
    assert "Place here:" in answer


def test_a_subject_nothing_claims_is_reported_as_uncovered(context):
    answer = index_service.route_material(context, "photosynthesis chlorophyll stomata", 5)
    assert "no folder in the index claims" in answer
    assert "regulatory/" in answer            # it still says what the folders ARE


def test_empty_material_is_refused_by_name(context):
    with pytest.raises(WorkspaceError) as refusal:
        index_service.route_material(context, "   ", 5)
    assert "empty" in str(refusal.value)


def test_a_glossary_term_resolves_to_this_vaults_meaning(context):
    assert "Product Information Paper" in index_service.look_up_term(context, "PIP")


def test_an_alias_finds_its_entry(context):
    assert "PIP" in index_service.look_up_term(context, "product-information-paper")


def test_an_unknown_term_is_not_defined_from_general_knowledge(context):
    answer = index_service.look_up_term(context, "EBITDA")
    assert "not in this vault's glossary" in answer
    assert "earnings" not in answer.lower()


def test_a_vault_with_no_index_refuses_rather_than_guessing(context):
    (context.root / "index.md").unlink()
    with pytest.raises(WorkspaceError) as refusal:
        index_service.route_material(context, "anything", 5)
    assert "has no index.md" in str(refusal.value)


def test_a_spelling_slip_is_answered_with_the_closest_entries_never_resolved_in_silence(context):
    """A model dropped one letter of a 23-letter alias and was told the term is not in the glossary at all."""

    answer = index_service.look_up_term(context, "product-informaton-paper")
    assert "is not in this vault's glossary" in answer
    assert "Closest" in answer
    assert "**PIP**" in answer


def test_an_unrelated_unknown_term_gets_no_suggestion(context):
    """The lookalike: nothing close means nothing offered, so a term the vault lacks is not nudged toward a wrong one."""

    answer = index_service.look_up_term(context, "EBITDA")
    assert "is not in this vault's glossary" in answer
    assert "Closest" not in answer


def test_material_naming_a_glossary_term_routes_to_the_folder_that_term_lives_in(context):
    """"TARGET holidays" was routed to the MiFID folder on the word "target", though the glossary defines the term from the calendar note."""

    answer = index_service.route_material(context, "a regulation update that mentions the PIP", 5)
    first_candidate = answer.split("\n\n")[0]
    assert first_candidate.startswith("products/")
    assert "glossary: **PIP**" in first_candidate
    assert "products/pip.md" in first_candidate
    assert "regulatory/" in answer                    # the word match is still offered, after it


def test_a_word_inside_another_word_is_not_a_glossary_term(context):
    """The lookalike: "pipeline" contains "pip" and is not the PIP."""

    answer = index_service.route_material(context, "the regulation pipeline", 5)
    assert "glossary:" not in answer
