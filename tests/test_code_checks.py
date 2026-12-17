"""
The code checks on an analysis (C1 to C10, docs/eval_rubric.md): the recorded analysis passes
them all, and each fault planted in it is caught by the check meant for it.
"""
import copy

import pytest

from services import agents
from services import quality_checks as qc


def failed(group, case, analysis) -> set[str]:
    results = qc.code_checks(group["items"], analysis, case["history"], group["snapshot_date"])
    return {check for check, result in results.items() if result["pass"] is False}


def test_the_recorded_analysis_passes_every_code_check(group, case, analysis):
    results = qc.code_checks(group["items"], analysis, case["history"], group["snapshot_date"])
    assert sorted(results) == sorted(f"C{n}" for n in range(1, 11))
    assert all(result["pass"] for result in results.values())


def remove_summary(a):
    del a["summary"]


def unknown_item_code(a):
    a["critical_questions"][0]["items"] = ["999999"]


def wrong_starting_quantity(a):
    a["quantity_changes"][0]["original_quantity"] = 1000        # code suggests 2,600 for this item


def finding_that_does_not_exist(a):
    a["critical_questions"][0]["findings"] = [99]


def supplier_wide_change_missing_an_item(a):
    a["lead_time_changes"][0]["items"] = a["lead_time_changes"][0]["items"][:-1]


def no_action_for_a_critical_item(a):
    a["recommended_actions"] = [x for x in a["recommended_actions"] if "610001" not in x.get("items", [])]


def summary_without_the_critical_items(a):
    a["summary"] = "Orders are needed soon."


def summary_too_long(a):
    a["summary"] += " word" * 120


def arrow_that_matches_no_change(a):
    a["summary"] += " Lead time 18 → 30 weeks."


def wrong_figure_after_the_change(a):
    a["figures_after_changes"][0]["new_gap_weeks"] = 5          # code works out 12 weeks


@pytest.mark.parametrize("fault, check", [
    (remove_summary, "C1"),                          # a required field is missing
    (unknown_item_code, "C2"),                       # an item code that is not in the stock CSV
    (wrong_starting_quantity, "C3"),                 # a quantity change that does not start from code's figure
    (finding_that_does_not_exist, "C4"),             # a citation that resolves to nothing
    (supplier_wide_change_missing_an_item, "C5"),    # a supplier-wide lead time not applied to every item
    (no_action_for_a_critical_item, "C6"),           # a Critical item with no action on its stock position
    (summary_without_the_critical_items, "C7"),      # the summary does not name the Critical items
    (summary_too_long, "C8"),                        # the summary runs over about 100 words
    (arrow_that_matches_no_change, "C9"),            # "18 → 30" in the text, but no such change proposed
    (wrong_figure_after_the_change, "C10"),          # the model's figure differs from code's recalculation
])
def test_a_planted_fault_is_caught_by_its_check(group, case, analysis, fault, check):
    fault(analysis)
    assert check in failed(group, case, analysis)


def test_a_citation_fault_fails_no_unrelated_check(group, case, analysis):
    finding_that_does_not_exist(analysis)
    assert failed(group, case, analysis) == {"C4"}


@pytest.fixture
def state(group, case, analysis):
    return {"supplier": group["supplier"], "snapshot_date": group["snapshot_date"], "items": group["items"],
            "analysis_output": analysis, "history_docs": case["history"], "analysis_rewrites_done": 0}


@pytest.fixture
def code_check_runs(monkeypatch):
    """Counts how often the code checks are run."""
    runs, real = [], qc.code_checks

    def counted(*args, **kwargs):
        runs.append(1)
        return real(*args, **kwargs)

    monkeypatch.setattr(qc, "code_checks", counted)
    monkeypatch.setattr(agents, "code_checks", counted)
    return runs


def test_the_evaluation_step_runs_the_code_checks_once_then_the_judge(state, stand_in_judge, code_check_runs):
    update = agents.evaluation_node(state)
    assert len(code_check_runs) == 1
    assert len(stand_in_judge) == 1
    assert update["analysis_feedback"] == ""
    checks = update["evaluation_result"]["checks"]
    assert {c for c in checks if c.startswith("C")} == {f"C{n}" for n in range(1, 11)}
    assert any(c.startswith("J") for c in checks)


def test_a_failed_code_check_sends_the_analysis_back_without_calling_the_judge(state, stand_in_judge, code_check_runs):
    unknown_item_code(state["analysis_output"])
    update = agents.evaluation_node(state)
    assert len(code_check_runs) == 1
    assert stand_in_judge == []
    assert "C2" in update["analysis_feedback"] and "999999" in update["analysis_feedback"]


def test_with_no_rewrite_left_the_judge_still_checks_a_failing_analysis(state, stand_in_judge):
    unknown_item_code(state["analysis_output"])
    update = agents.evaluation_node({**state, "analysis_rewrites_done": 2, "analysis_code_rewrites": 2})
    assert len(stand_in_judge) == 1
    assert update["analysis_feedback"] == ""
    assert update["evaluation_result"]["checks"]["C2"]["pass"] is False


def test_the_judge_is_shown_the_figures_code_worked_out_after_the_changes(group, case, analysis, stand_in_judge):
    qc.evaluate_analysis(group["supplier"], group["items"], analysis, case["history"], judge="stand-in",
                         snapshot_date=group["snapshot_date"])
    prompt = stand_in_judge[0]
    assert "Figures after the proposed changes" in prompt
    assert '"lead_time_weeks": 22' in prompt and '"suggested_quantity": 3250' in prompt


def attempt(number: int, failed: tuple = (), judged: bool = True) -> dict:
    """An attempt as the evaluation step records it, failing the given blocking checks."""
    return {"attempt": number, "judged": judged, "blocking_failed": len(failed),
            "checks": {check: {"pass": check not in failed, "detail": "planted" if check in failed else ""}
                       for check in ("C1", "C2", "J1a")}}


def attempts_table(attempts: list[dict], used_attempt: int | None = None) -> tuple[list[str], str]:
    """The rows of the quality-check document's Attempts table, and the document."""
    result = {"checks": {"C1": {"pass": True, "detail": "", "severity": "blocking"}}, "failed": [], "warnings": []}
    document = qc.evaluation_markdown("Sandori Foods", result, attempts=attempts, used_attempt=used_attempt)
    table = document.split("## Attempts\n\n", 1)[1].split("\n\n", 1)[0].splitlines()
    assert table[0] == ("| Attempt | Judge run | Blocking checks failed | Failed checks and reasons | "
                        "Used for the documents |")
    return table[2:], document


def test_an_analysis_that_passes_at_once_is_one_attempt_with_no_failure():
    rows, document = attempts_table([attempt(1)])
    assert rows == ["| 1 | yes | 0 | none | yes |"]
    assert "rewrites were used up" not in document


def test_an_analysis_that_passes_after_a_rewrite_is_built_from_the_rewrite():
    rows, document = attempts_table([attempt(1, failed=("C2",), judged=False), attempt(2)])
    assert rows == ["| 1 | no (a code check failed first) | 1 | C2 (Items match the input): planted | no |",
                    "| 2 | yes | 0 | none | yes |"]
    assert "rewrites were used up" not in document


def test_a_stopped_run_names_the_attempt_its_results_belong_to():
    """The second attempt was sent back by code, so the judge's results are the first one's."""
    result = {"checks": {"J1a": {"pass": False, "detail": "planted", "severity": "blocking"}}, "failed": ["J1a"], "warnings": []}
    document = qc.evaluation_markdown("Sandori Foods", result, stopped="on RuntimeError: timeout", attempts=[
        attempt(1, failed=("J1a",)), attempt(2, failed=("C1",), judged=False)])
    assert "**Run stopped:** on RuntimeError: timeout" in document
    assert "**Result (attempt 1):** Needs review: 1 of 1" in document and "## Analysis Checks (attempt 1)" in document
    assert "| 2 | no (a code check failed first) | 1 | C1 (Output format): planted |" in document
    assert "Used for the documents" not in document


def test_each_attempt_shows_how_many_blocking_checks_it_failed_and_which_one_is_used():
    rows, document = attempts_table([attempt(1, failed=("C1", "C2"), judged=False), attempt(2, failed=("C1",), judged=False),
                                     attempt(3, failed=("C1", "J1a"))], used_attempt=2)
    assert [row.split(" | ")[2] for row in rows] == ["2", "1", "2"]             # blocking checks failed
    assert [row.split(" | ")[4].rstrip(" |") for row in rows] == ["no", "yes", "no"]  # used for the documents
    assert "C1 (Output format): planted; J1a (History statements found in the documents): planted" in rows[2]
    assert "The rewrites were used up; the documents are built from attempt 2" in document


def test_the_last_attempt_is_named_as_the_one_used_when_it_still_fails():
    rows, document = attempts_table([attempt(1, failed=("C1", "C2"), judged=False), attempt(2, failed=("C1", "C2"), judged=False),
                                     attempt(3, failed=("J1a",))])
    assert [row.split(" | ")[4].rstrip(" |") for row in rows] == ["no", "no", "yes"]
    assert "The rewrites were used up; the documents are built from attempt 3" in document


# ----- the code checks and the judge's checks each have two rewrites of their own

@pytest.fixture
def judge_that_fails(monkeypatch):
    """The judge replaced by a stand-in that fails one blocking check (J1a) and passes the rest;
    returns the prompts it was sent."""
    prompts = []

    def judge(spec, prompt, checks, retries=2):
        prompts.append(prompt)
        return {c: {"pass": c != "J1a", "evidence": "stand-in", "note": "a statement the documents do not make"}
                for c in checks}

    monkeypatch.setattr(qc, "run_judge", judge)
    return prompts


def code_failures(state) -> int:
    """How many blocking code checks the state's analysis fails."""
    results = qc.code_checks(state["items"], state["analysis_output"], state["history_docs"], state["snapshot_date"])
    return sum(result["pass"] is False for result in results.values())


def test_rewrites_spent_on_code_checks_leave_the_judge_its_own(state, judge_that_fails):
    """Both rewrites for the code checks are used; the analysis now passes them and fails a judge's check."""
    update = agents.evaluation_node({**state, "analysis_rewrites_done": 2, "analysis_code_rewrites": 2})
    assert "J1a" in update["analysis_feedback"]
    assert update["analysis_attempts"][0]["sent_back_by"] == "judge"
    assert "analysis_code_rewrites" not in update          # the rewrite is the judge's, not a third for the code checks


def test_a_code_check_still_failing_goes_back_with_what_the_judge_found(state, judge_that_fails):
    unknown_item_code(state["analysis_output"])
    update = agents.evaluation_node({**state, "analysis_rewrites_done": 2, "analysis_code_rewrites": 2})
    assert len(judge_that_fails) == 1                      # no rewrite left for the code checks: the judge runs
    assert "C2" in update["analysis_feedback"] and "J1a" in update["analysis_feedback"]
    assert update["analysis_attempts"][0]["blocking_failed"] == code_failures(state) + 1  # both kinds in one count


def test_the_judge_asks_for_two_rewrites_and_no_more(state, judge_that_fails):
    update = agents.evaluation_node({**state, "analysis_rewrites_done": 2, "analysis_code_rewrites": 0})
    assert update["analysis_feedback"] == ""
    assert update["analysis_attempts"][0]["sent_back_by"] is None
    assert update["evaluation_result"]["checks"]["J1a"]["pass"] is False


def test_a_code_check_is_sent_back_after_the_judges_rewrites_are_used(state, judge_that_fails):
    unknown_item_code(state["analysis_output"])
    update = agents.evaluation_node({**state, "analysis_rewrites_done": 2, "analysis_code_rewrites": 0})
    assert judge_that_fails == []                          # a rewrite for the code checks is left: no judge yet
    assert "C2" in update["analysis_feedback"] and update["analysis_code_rewrites"] == 1


def test_an_analysis_that_keeps_failing_both_is_tried_five_times(state, judge_that_fails, monkeypatch):
    """The first attempt, two rewrites for the code checks, two for the judge's checks."""
    unknown_item_code(state["analysis_output"])
    monkeypatch.setattr(agents, "run_analysis_rewrite", lambda input_json, docs, previous, feedback: copy.deepcopy(previous))
    while True:
        agents.merge_update(state, agents.evaluation_node(state))
        if not state["analysis_feedback"]:
            break
        agents.merge_update(state, agents.rewrite_node(state))
    attempts = state["analysis_attempts"]
    assert [a["sent_back_by"] for a in attempts] == ["code", "code", "judge", "judge", None]
    assert [a["judged"] for a in attempts] == [False, False, True, True, True]
    code = code_failures(state)                            # an attempt the judge did not see counts these alone
    assert [a["blocking_failed"] for a in attempts] == [code, code, code + 1, code + 1, code + 1]
    assert state["analysis_rewrites_done"] == 4 and state["analysis_code_rewrites"] == 2
