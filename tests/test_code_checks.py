"""
The code checks on an analysis (C1 to C10, docs/eval_rubric.md): the recorded analysis passes
them all, and each fault planted in it is caught by the check meant for it.
"""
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
    update = agents.evaluation_node({**state, "analysis_rewrites_done": 2})
    assert len(stand_in_judge) == 1
    assert update["analysis_feedback"] == ""
    assert update["evaluation_result"]["checks"]["C2"]["pass"] is False


def test_the_judge_is_shown_the_figures_code_worked_out_after_the_changes(group, case, analysis, stand_in_judge):
    qc.evaluate_analysis(group["supplier"], group["items"], analysis, case["history"], judge="stand-in",
                         snapshot_date=group["snapshot_date"])
    prompt = stand_in_judge[0]
    assert "Figures after the proposed changes" in prompt
    assert '"lead_time_weeks": 22' in prompt and '"suggested_quantity": 3250' in prompt
