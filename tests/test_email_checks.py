"""
The check on the supplier email before it is given to the buyer (services/agents.py check_email):
what code catches on its own, what the email judge is shown, and which of its verdicts send the
email back. The judge is replaced by a stand-in, so these tests cover what is sent to it and how
its verdicts are used.
"""
import json
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from services import agents, documents, quality_checks as qc

OTHER_ITEMS = [{"item_code": "610005", "item_name": "Sandori Dried Kelp 500g"}]
POINT = "Do the revised export-paperwork checks address the cause of the November hold?"
PAYLOAD = {"supplier": "Sandori Foods", "points_to_clarify": [{"question": POINT, "applies_to": "supplier"}], "ask_earliest_dispatch": [],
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


def test_email_scope_and_checks_are_shared_by_the_writer_judge_and_run_record(judge):
    from services.prompts import EMAIL_DRAFT_AGENT_SYSTEM, EMAIL_SCOPE
    text = "Could you confirm both dates?"
    agents.check_email(requests(text), OTHER_ITEMS, PAYLOAD)
    prompt = judge.calls[0].prompt
    assert prompt == qc.email_judge_prompt(PAYLOAD, text)
    recorded = qc.judge_prompt_texts()
    assert EMAIL_DRAFT_AGENT_SYSTEM.count(EMAIL_SCOPE) == prompt.count(EMAIL_SCOPE) == 1
    assert recorded["email_judge_background"] in prompt
    assert recorded["email_judge_checks"] in prompt
    assert list(qc.EMAIL_CHECK_NAMES) == judge.calls[0].checks


@pytest.mark.parametrize("text", [
    "What are your current stock levels for these items?",
    "Could you confirm the stock level you hold?",
    "What stock levels are available for dispatch?",
])
def test_supplier_stock_or_unclear_owner_goes_to_judge(judge, text):
    response = agents.check_email(requests(text), OTHER_ITEMS, PAYLOAD)
    assert response["check"] == "judge" and len(judge.calls) == 1
    assert text in judge.calls[0].prompt


@pytest.mark.parametrize("text", [
    "Our current stock levels are low.",
    "Could you confirm the stock level we hold?",
    "What are your stock levels? Our stock level is very low.",
    "Our warehouse stock level is too low.",
])
def test_explicit_buyer_stock_stops_in_code(judge, text):
    response = agents.check_email(requests(text), OTHER_ITEMS, PAYLOAD)
    assert not response["passed"] and response["check"] == "keywords"
    assert not judge.calls


def test_reworded_buyer_information_can_still_be_blocked_by_e1(judge):
    judge.fails = {"E1": "The buyer reveals an imminent shortage."}
    response = agents.check_email(requests("We will run out next week."), OTHER_ITEMS, PAYLOAD)
    assert response["check"] == "judge" and not response["passed"]
    assert response["result"]["failed"] == ["E1"]


def test_selected_models_and_efforts():
    roles = agents.agents_used()
    assert roles["analysis"] == roles["approval"] == {"model": "gpt-6.2-sol", "effort": "medium"}
    assert roles["email_draft"] == roles["email_rewrite"] == {"model": "claude-sonnet-5-6", "effort": "medium"}
    assert agents.judge_for("email_judge") == "openai:gpt-6-luna?effort=low"
    assert agents.judge_for("analysis_judge") == agents.judge_for("approval_judge") == (
        "anthropic:claude-haiku-5-5?effort=medium"
    )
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


def test_format_is_advisory_and_a_commitment_still_blocks(judge):
    judge.fails = {"E5": "Repeats the item list."}
    text = requests("Could you confirm the items listed above?")
    response = agents.check_email(text, OTHER_ITEMS, PAYLOAD)
    assert response["passed"] and not response["feedback"]
    judge.fails["E7"] = "Promises to place an order."
    response = agents.check_email(text, OTHER_ITEMS, PAYLOAD)
    assert not response["passed"] and response["problems"] == 1
    assert response["result"]["warnings"] == ["E5"]
    assert response["feedback"] == judge.fails["E7"]


def test_repeated_feedback_once_and_distinct_omissions_together(judge):
    text = requests("Can you supply these items?")
    judge.fails = {"E4": "Missing early supply.", "E6": "Missing early supply."}
    response = agents.check_email(text, OTHER_ITEMS, PAYLOAD)
    assert response["result"]["failed"] == ["E4", "E6"]  # raw decisions retained
    assert response["feedback"] == "Missing early supply." and response["problems"] == 1
    judge.fails["E4"] = "Missing freight cost."
    response = agents.check_email(text, OTHER_ITEMS, PAYLOAD)
    assert response["problems"] == 2
    assert response["feedback"] == "Missing freight cost. Missing early supply."


def test_cross_item_figures_and_month_changes_reach_e2(judge):
    payload = {**PAYLOAD, "items": [
        {"item_name": "Noodles", "quantity": 8840, "requested_delivery_date": "2026-06-20"},
        {"item_name": "Pepper", "quantity": 1950, "requested_delivery_date": "2026-07-18"},
    ]}
    judge.fails = {"E2": "The noodle quantity and delivery month are wrong."}
    response = agents.check_email(requests("Can you supply 1,950 Noodles by 20 July 2026?"), [], payload)
    assert response["check"] == "judge" and response["result"]["failed"] == ["E2"]
    assert response["feedback"] == judge.fails["E2"]


def test_judge_receives_supplier_questions_only_for_the_order_scope(judge, group, analysis):
    # Include a supplier-wide question alongside item-specific and internal questions.
    analysis["critical_questions"].append({"ask": "supplier", "items": [],
                                            "question": "Can you confirm the payment terms?"})
    state = {"snapshot_date": group["snapshot_date"], "supplier": group["supplier"], "items": group["items"],
             "analysis_output": analysis, "email_text": requests("Could you confirm the dates?"), "iteration_count": 1}
    update = agents.validator_node(state)
    assert update["is_valid_email"] is True
    prompt = judge.calls[0].prompt
    for question in analysis["critical_questions"]:
        in_scope = question["ask"] == "supplier" and question["items"] != ["610005"]  # kelp is excluded
        assert (question["question"] in prompt) is in_scope
    points = documents.email_input(group["snapshot_date"], group["supplier"], group["items"], analysis)["points_to_clarify"]
    assert points and all(p["question"] in prompt for p in points)
    assert points[0]["applies_to"] == ["Sandori Pork Dumpling 1kg", "Sandori Gochujang 1kg"]
    assert points[1]["applies_to"] == "supplier"


def test_email_writer_and_judge_share_only_in_scope_points(monkeypatch, judge, group, analysis):
    linked = "Will you supply the dumplings without the usual linked kelp purchase?"
    outside = "What shelf life would remain on receipt?"
    analysis["critical_questions"] = [
        {"ask": "supplier", "items": ["610005"], "question": outside},
        {"ask": "supplier", "items": ["610005", 610001, "610001"], "question": linked},
        {"ask": "supplier", "items": [], "question": POINT},
        {"ask": "internal", "items": ["610001"], "question": "What is our budget?"},
    ]
    state = {"snapshot_date": group["snapshot_date"], "supplier": group["supplier"],
             "items": group["items"], "analysis_output": analysis}
    seen = []
    def draft(payload):
        seen.append(payload)
        return requests("Can you supply the dumplings independently?")
    monkeypatch.setattr(agents, "run_email_draft_agent", draft)
    state.update(agents.email_draft_node(state))
    agents.validator_node(state)
    assert seen[0]["points_to_clarify"] == [
        {"applies_to": ["Sandori Pork Dumpling 1kg"], "question": linked},
        {"applies_to": "supplier", "question": POINT},
    ]
    assert json.dumps(seen[0], ensure_ascii=False, indent=2) in judge.calls[0].prompt
    assert outside not in judge.calls[0].prompt
    assert analysis["critical_questions"][0]["question"] == outside
    assert analysis["critical_questions"][1]["items"] == ["610005", 610001, "610001"]


def test_outside_question_becomes_relevant_after_lead_time_change():
    items = [{"item_code": "1", "item_name": "Ramen", "risk_level": "High", "wks_to_oos": 20},
             {"item_code": "2", "item_name": "Tea", "risk_level": "Low", "wks_to_oos": 36}]
    analysis = {"critical_questions": [{"ask": "supplier", "items": ["2"], "question": "When can you ship?"}]}
    assert documents.email_input("2026-01-01", "S", items, analysis)["points_to_clarify"] == []
    analysis["lead_time_changes"] = [{"items": ["2"], "lead_time_weeks": 24}]
    after = documents.email_input("2026-01-01", "S", items, analysis)
    assert after["points_to_clarify"] == [{"applies_to": ["Tea"], "question": "When can you ship?"}]
    assert after["other_items"] == []


@pytest.mark.parametrize("content", [
    [], [{"type": "thinking", "thinking": "private"}],
    [{"type": "text", "text": "   "}],
    [{"type": "text", "text": "first"}, {"type": "text", "text": "second"}],
    [{"type": "tool_use", "input": "not email"}],
])
def test_no_ambiguous_or_empty_email_answer(content):
    with pytest.raises(ValueError, match="single non-empty text"):
        agents._email_text(SimpleNamespace(content=content))


def test_split_email_can_only_form_one_request():
    def split(a, b):
        return [{"type": "thinking", "thinking": "hidden"},
                {"type": "text", "text": a}, {"type": "text", "text": b}]

    text = requests("Can you confirm delivery?")
    assert agents._email_text(split(text[:15], text[15:])) == text
    for blocks in (split(text, text), split('{"requests":"a",', '"requests":"b"}'),
                   split('{"requests":', '" "}'), split(text, "") + [{"type": "tool_use"}]):
        with pytest.raises(ValueError):
            agents._email_text(blocks)


def test_unusable_writer_response_has_one_format_retry(monkeypatch):
    llm = Mock()
    monkeypatch.setattr(agents, "_llm", lambda *args: llm)
    llm.invoke.return_value.content = []
    with pytest.raises(ValueError):
        agents.run_email_draft_agent(PAYLOAD)
    assert llm.invoke.call_count == 2


@pytest.fixture
def email_run(monkeypatch, group, analysis):
    writer = Mock()
    writer.invoke.return_value.content = requests("Could you confirm delivery?")
    monkeypatch.setattr(agents, "_llm", lambda *args: writer)
    judge_call = Mock()
    monkeypatch.setattr(qc, "_judge_call", judge_call)
    monkeypatch.setattr(qc.time, "sleep", lambda seconds: None)

    def run():
        state = agents.email_graph.invoke({"snapshot_date": "2025-04-05", "supplier": group["supplier"],
                                           "items": group["items"], "analysis_output": analysis})
        state.update(agents.finish_node(state))
        return state
    return run, writer.invoke, judge_call


def _partial_verdict(missing, failure=None):
    return {"output": json.dumps({c: {"pass": c != failure, "evidence": "Ask about early delivery."}
                                  for c in qc.EMAIL_CHECK_NAMES if c != missing})}


def test_timeout_keeps_draft_unapproved_and_alerts_buyer_once(email_run):
    run, write, check = email_run
    check.side_effect = TimeoutError("Request timed out.")
    state = run()
    assert check.call_count == agents.settings.judge_retries + 1
    assert write.call_count == 1 and not state["is_valid_email"]
    assert state["email_check"]["verdict"] == "needs_review" and not state["correction_feedback"]
    assert "Request timed out." in state["email_check"]["checks"]["E1"]["detail"]
    assert state["email_md"].count("could not be completed automatically") == 1
    assert "incomplete" in qc.email_markdown(state["email_check"], False, 1)
    for text in ("Request timed out.", "judge error", "rewrite limit", "must be corrected"):
        assert text not in state["email_md"]


@pytest.mark.parametrize("missing,valid", [("E7", False), ("E5", True)])
def test_one_unanswered_check_is_for_manual_review_only(email_run, missing, valid):
    run, write, check = email_run
    check.return_value = _partial_verdict(missing)
    state = run()
    assert state["is_valid_email"] is valid and write.call_count == 1
    assert "no verdict" not in state["email_md"]
    assert state["email_md"].count(documents._PLAIN_AREA[missing]) == 1


def test_only_actual_failure_goes_to_rewrite_then_keep_unverified_revision(email_run):
    run, write, check = email_run
    check.side_effect = [_partial_verdict("E7", "E6"), _partial_verdict("E7")]
    corrected = requests("Can you arrange an early delivery?")
    write.side_effect = [SimpleNamespace(content=requests("When can you deliver?")),
                         SimpleNamespace(content=[]), SimpleNamespace(content=corrected)]
    state = run()
    assert write.call_count == 3 and state["iteration_count"] == 2
    assert state["validation_log"][0]["feedback"] == "Ask about early delivery."
    assert "no verdict" not in write.call_args.args[0][1].content
    assert state["email_text"] == corrected and not state["is_valid_email"]
    assert "rewrite limit" not in state["email_md"]


def test_unanswered_and_failed_checks_stay_distinct_at_rewrite_limit(email_run):
    run, write, check = email_run
    check.return_value = _partial_verdict("E7", "E6")
    state = run()
    assert write.call_count == 3 and not state["is_valid_email"]
    assert state["email_md"].count("Ask about early delivery.") == 1
    assert state["email_md"].count("could not be completed automatically") == 1
    assert "rewrite limit" in state["email_md"] and "no verdict" not in state["email_md"]


def test_email_graph_extracts_only_visible_text_on_both_attempts(monkeypatch, judge, group, analysis):
    from langchain_core.messages import AIMessage

    initial = requests("When can the goods arrive?")
    corrected = requests("When can you deliver an expedited partial shipment?")
    calls = []

    def writer(model, effort):
        assert (model, effort) == ("claude-sonnet-5-6", "medium")
        def invoke(messages):
            calls.append(messages)
            judge.fails = {"E6": "Ask about expedited delivery."} if len(calls) == 1 else {}
            return AIMessage(content=[
                {"type": "thinking", "thinking": "private reasoning", "signature": "hidden signature"},
                {"type": "text", "text": initial if len(calls) == 1 else corrected},
            ])
        return SimpleNamespace(invoke=invoke)

    monkeypatch.setattr(agents, "_llm", writer)
    state = agents.email_graph.invoke({"snapshot_date": "2025-04-05", "supplier": group["supplier"],
                                       "items": group["items"], "analysis_output": analysis})
    assert len(calls) == len(judge.calls) == 2
    assert "Ask about expedited delivery." in calls[1][1].content
    assert all(c.spec == "openai:gpt-6-luna?effort=low" for c in judge.calls)
    assert [entry["email_text"] for entry in state["validation_log"]] == [initial, corrected]
    assert state["is_valid_email"] and state["email_text"] == corrected
    assert "expedited partial shipment" in state["email_md"]
    for text in [state["email_md"], *(c.prompt for c in judge.calls), calls[1][1].content]:
        assert "private reasoning" not in text and "hidden signature" not in text


def test_email_dates_share_the_inventory_clock_through_rewrite(monkeypatch, judge, group, analysis):
    state = {"snapshot_date": "2025-04-05", "supplier": group["supplier"],
             "items": group["items"], "analysis_output": analysis}
    messages = []
    def write(turn):
        messages.append(turn)
        return SimpleNamespace(content=requests("Can you deliver by the requested dates?"))

    monkeypatch.setattr(agents, "_llm", lambda *_: SimpleNamespace(invoke=write))
    for fails in ({"E2": "Keep the requested deadline."}, {}):
        judge.fails = fails
        state.update(agents.email_draft_node(state))
        state.update(agents.validator_node(state))

    assert len(messages) == len(judge.calls) == 2
    assert "Keep the requested deadline." in messages[1][1].content
    payload = json.loads(messages[0][1].content)
    assert payload["snapshot_date"] == state["snapshot_date"]
    for turn, call in zip(messages, judge.calls):
        assert json.JSONDecoder().raw_decode(turn[1].content)[0] == payload
        assert json.dumps(payload, ensure_ascii=False, indent=2) in call.prompt
        for prompt in (turn[0].content, call.prompt):
            assert "Today is planning_date if given, otherwise snapshot_date. Keep the inventory review private." in prompt


def test_internal_date_does_not_authorize_new_figures_or_block_valid_deadlines(judge):
    payload = {**PAYLOAD, "snapshot_date": "2026-07-29",
               "items": [{"item_name": "Ramen", "quantity": 100, "requested_delivery_date": "2026-08-29"}]}
    assert agents.figures_not_given("Can you supply 7 cases?", payload) == ["7"]
    assert agents.check_email(requests("See snapshot_date."), [], payload)["check"] == "keywords"
    assert agents.check_email(requests("Can you deliver by 29 August 2026?"), [], payload)["passed"]
    assert len(judge.calls) == 1


def test_unresolved_references_are_not_supplier_wide_or_known_outside(group, analysis):
    analysis["critical_questions"] = [
        {"ask": "supplier", "items": ["610005", "unknown"], "question": "Which lot is affected?"},
        {"ask": "supplier", "question": "Can you confirm?"},
        {"ask": "supplier", "items": [], "question": "   "},
    ]
    result = documents.email_input(group["snapshot_date"], group["supplier"], group["items"], analysis)
    assert result["points_to_clarify"] == [
        {"applies_to": None, "question": "Which lot is affected?"},
        {"applies_to": None, "question": "Can you confirm?"},
    ]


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


@pytest.mark.parametrize("text, wrong", [
    ("Could you deliver 1,450 cases by 3 May 2026?", []),
    ("Could you deliver 1450 cases by May 3?", []),
    ("Could you deliver 1,540 cases by 3 May 2026?", ["1,540"]),
    ("Could you deliver 1,450 cases by 13 May 2026?", ["13"]),
])
def test_a_figure_the_email_agent_was_not_given_is_caught_in_code_without_the_judge(judge, text, wrong):
    payload = {**PAYLOAD, "items": [{"item_name": "Ramen", "quantity": 1450, "requested_delivery_date": "2026-05-03"}]}
    result = agents.check_email(requests(text), OTHER_ITEMS, payload)
    assert result["passed"] is (not wrong) and result["check"] == ("figures" if wrong else "judge")
    assert all(w in result["feedback"] for w in wrong) and len(judge.calls) == (0 if wrong else 1)


@pytest.mark.parametrize("check", ["E1", "E2", "E3", "E4", "E6", "E7"])
def test_every_blocking_judge_check_sends_the_email_back(judge, check):
    judge.fails = {check: "Reason."}
    assert agents.check_email(requests("Could you confirm the paperwork?"), OTHER_ITEMS, PAYLOAD)["passed"] is False
