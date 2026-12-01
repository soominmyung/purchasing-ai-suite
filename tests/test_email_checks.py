"""
The check on the supplier email before it is given to the buyer (services/agents.py check_email):
what code catches on its own, and what the validator model is shown. The model is replaced by a
stand-in, so these tests cover what is sent to it and how its answer is read.
"""
from types import SimpleNamespace

import pytest

from services import agents, documents

OTHER_ITEMS = [{"item_code": "610005", "item_name": "Sandori Dried Kelp 500g"}]
POINTS = ["Do the revised export-paperwork checks address the cause of the November hold?"]


@pytest.fixture
def validator(monkeypatch):
    """The validator model replaced by a stand-in; returns what it was sent, and takes the answer
    it is to give."""
    sent = SimpleNamespace(messages=[], answer="PASS")

    def stand_in(model, effort=None):
        def invoke(messages):
            sent.messages.append(messages)
            return SimpleNamespace(text=sent.answer)
        return SimpleNamespace(invoke=invoke)

    monkeypatch.setattr(agents, "_llm", stand_in)
    return sent


def requests(text: str) -> str:
    return '{"requests": "' + text + '"}'


def test_the_validator_is_shown_the_email_the_points_it_was_asked_to_cover_and_the_items_left_out(validator):
    result = agents.check_email(requests("Could you confirm how the export paperwork will be checked?"),
                                OTHER_ITEMS, POINTS)
    assert result == {"passed": True, "check": "llm", "feedback": ""}
    prompt = validator.messages[0][1].content
    assert "Could you confirm how the export paperwork will be checked?" in prompt
    assert "- " + POINTS[0] in prompt
    assert "Sandori Dried Kelp 500g" in prompt
    assert "{points}" not in prompt and "{email}" not in prompt and "{other_items}" not in prompt


def test_with_no_point_to_clarify_the_validator_is_told_so(validator):
    agents.check_email(requests("Please confirm availability."), [], [])
    assert "Points to clarify the email was asked to cover:\n(none)" in validator.messages[0][1].content


def test_a_fail_comes_back_with_the_validators_reason(validator):
    validator.answer = "**FAIL: The draft says the problem is still going on, which the points do not say.**"
    result = agents.check_email(requests("As the paperwork problem continues, please explain."), OTHER_ITEMS, POINTS)
    assert result["passed"] is False and result["check"] == "llm"
    assert result["feedback"].startswith("The draft says the problem is still going on")


@pytest.mark.parametrize("text, check, word", [
    ("Our stock level for this item is low, so please hurry.", "keywords", "stock level"),
    ("Please also quote for Sandori Dried Kelp 500g.", "items", "Sandori Dried Kelp 500g"),
])
def test_internal_terms_and_items_outside_the_order_are_caught_in_code_without_the_model(validator, text, check, word):
    result = agents.check_email(requests(text), OTHER_ITEMS, POINTS)
    assert result["passed"] is False and result["check"] == check and word in result["feedback"]
    assert validator.messages == []


def test_the_points_given_to_the_validator_are_the_questions_marked_for_the_supplier(validator, group, analysis):
    state = {"snapshot_date": group["snapshot_date"], "supplier": group["supplier"], "items": group["items"],
             "analysis_output": analysis, "email_text": requests("Could you confirm the dates?"), "iteration_count": 1}
    update = agents.validator_node(state)
    assert update["is_valid_email"] is True
    prompt = validator.messages[0][1].content
    for question in analysis["critical_questions"]:
        assert (question["question"] in prompt) is (question["ask"] == "supplier")
    points = documents.email_input(group["snapshot_date"], group["supplier"], group["items"], analysis)["points_to_clarify"]
    assert points and all(f"- {p}" in prompt for p in points)
