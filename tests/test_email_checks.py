"""
The check on the supplier email before it is given to the buyer (services/agents.py check_email):
what code catches on its own, what the email judge is shown, and which of its verdicts send the
email back. The judge is replaced by a stand-in, so these tests cover what is sent to it and how
its verdicts are used.
"""
from types import SimpleNamespace

import pytest

from services import agents, documents, quality_checks as qc

OTHER_ITEMS = [{"item_code": "610005", "item_name": "Sandori Dried Kelp 500g"}]
POINT = "Do the revised export-paperwork checks address the cause of the November hold?"
PAYLOAD = {"supplier": "Sandori Foods", "points_to_clarify": [POINT], "ask_earliest_dispatch": [],
           "other_items": ["Sandori Dried Kelp 500g"]}


@pytest.fixture
def judge(monkeypatch):
    """The email judge replaced by a stand-in; records what it was sent and fails the checks named
    in `fails`, with the note given."""
    sent = SimpleNamespace(calls=[], fails={})

    def stand_in(spec, prompt, checks, retries=2):
        sent.calls.append(SimpleNamespace(spec=spec, prompt=prompt, checks=list(checks)))
        return {c: {"pass": c not in sent.fails, "evidence": "read", "note": sent.fails.get(c, "")} for c in checks}

    monkeypatch.setattr(qc, "run_judge", stand_in)
    return sent


def requests(text: str) -> str:
    return '{"requests": "' + text + '"}'


def test_the_judge_is_shown_the_requests_and_the_email_agents_input_in_one_call(judge):
    result = agents.check_email(requests("Could you confirm how the export paperwork will be checked?"),
                                OTHER_ITEMS, PAYLOAD)
    assert result["passed"] is True and result["check"] == "judge" and result["feedback"] == ""
    assert len(judge.calls) == 1
    call = judge.calls[0]
    assert call.checks == ["E1", "E2", "E3", "E4", "E5", "E6", "E7"]
    assert "Could you confirm how the export paperwork will be checked?" in call.prompt
    assert POINT in call.prompt and "Sandori Dried Kelp 500g" in call.prompt


def test_the_email_judge_is_haiku_at_medium_effort():
    assert agents.agents_used()["email_judge"] == {"model": "claude-haiku-5-5", "effort": "medium"}
    assert "email_validator" not in agents.agents_used()


def test_a_blocking_check_failed_sends_the_email_back_with_its_reason(judge):
    judge.fails = {"E2": "The draft says the problem is still going on, which the points do not say."}
    result = agents.check_email(requests("As the paperwork problem continues, please explain."), OTHER_ITEMS, PAYLOAD)
    assert result["passed"] is False and result["check"] == "judge"
    assert result["feedback"] == "The draft says the problem is still going on, which the points do not say."
    assert result["result"]["failed"] == ["E2"]


def test_a_warning_does_not_send_the_email_back(judge):
    judge.fails = {"E5": "The dispatch question is asked twice."}
    result = agents.check_email(requests("When can you dispatch? And when can you dispatch?"), OTHER_ITEMS, PAYLOAD)
    assert result["passed"] is True and result["feedback"] == ""
    assert result["result"]["warnings"] == ["E5"] and result["result"]["failed"] == []


@pytest.mark.parametrize("text, check, word", [
    ("Our stock level for this item is low, so please hurry.", "keywords", "stock level"),
    ("Please also quote for Sandori Dried Kelp 500g.", "items", "Sandori Dried Kelp 500g"),
])
def test_internal_terms_and_items_outside_the_order_are_caught_in_code_without_the_judge(judge, text, check, word):
    result = agents.check_email(requests(text), OTHER_ITEMS, PAYLOAD)
    assert result["passed"] is False and result["check"] == check and word in result["feedback"]
    assert judge.calls == [] and "result" not in result


def test_the_points_given_to_the_judge_are_the_questions_marked_for_the_supplier(judge, group, analysis):
    state = {"snapshot_date": group["snapshot_date"], "supplier": group["supplier"], "items": group["items"],
             "analysis_output": analysis, "email_text": requests("Could you confirm the dates?"), "iteration_count": 1}
    update = agents.validator_node(state)
    assert update["is_valid_email"] is True
    prompt = judge.calls[0].prompt
    for question in analysis["critical_questions"]:
        assert (question["question"] in prompt) is (question["ask"] == "supplier")
    points = documents.email_input(group["snapshot_date"], group["supplier"], group["items"], analysis)["points_to_clarify"]
    assert points and all(p in prompt for p in points)


def test_the_verdicts_on_the_draft_are_kept_for_the_note_and_the_quality_report(judge, group, analysis):
    judge.fails = {"E5": "The dispatch question is asked twice."}
    state = {"snapshot_date": group["snapshot_date"], "supplier": group["supplier"], "items": group["items"],
             "analysis_output": analysis, "email_text": requests("Could you confirm the dates?"), "iteration_count": 1}
    update = agents.validator_node(state)
    assert update["is_valid_email"] is True
    assert set(update["email_check"]["checks"]) == {"E1", "E2", "E3", "E4", "E5", "E6", "E7"}
    assert update["email_check"]["checks"]["E1"]["severity"] == "blocking"
    assert update["email_check"]["checks"]["E5"]["severity"] == "warning"


def test_the_email_branch_has_one_check_and_no_second_judge_step():
    assert "email_check" not in agents.email_graph.get_graph().nodes
    assert {"email_draft", "validator", "email_doc"} <= set(agents.email_graph.get_graph().nodes)
