"""
The code checks on an analysis (C1 to C10, docs/eval_rubric.md): the recorded analysis passes
them all, and each fault planted in it is caught by the check meant for it.
"""
import copy
import json
import sys
from types import SimpleNamespace

import pytest

from services import agents
from services import quality_checks as qc


def failed(group, case, analysis) -> set[str]:
    results = qc.code_checks(group["items"], analysis, case["history"], group["snapshot_date"])
    return {check for check, result in results.items() if result["pass"] is False}


def test_the_example_with_calculation_passes_every_code_check(group, case, analysis):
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


def test_an_item_named_without_the_suppliers_name_in_front_is_named(group, case, analysis):
    """In a report on Sandori Foods, "Pork Dumpling 1kg" is Sandori Pork Dumpling 1kg. The summary
    names its Critical items that way, and C7 passes once the checks are told whose report it is."""
    assert group["supplier"] == "Sandori Foods"
    analysis["summary"] = analysis["summary"].replace("Sandori ", "")
    assert "Sandori" not in analysis["summary"]

    def c7(supplier=None):
        return qc.code_checks(group["items"], analysis, case["history"], group["snapshot_date"], supplier)["C7"]

    assert c7("Sandori Foods")["pass"]
    assert not c7()["pass"]                   # with no supplier given, only the name as the stock data gives it

    # the rest of the name still has to be there
    analysis["summary"] = analysis["summary"].replace("Pork Dumpling 1kg", "The dumplings")
    result = c7("Sandori Foods")
    assert not result["pass"]
    assert "Sandori Pork Dumpling 1kg" in result["detail"] and "Gochujang" not in result["detail"]


@pytest.mark.parametrize("item_name, supplier, short", [
    ("Dasomgol Anchovy Stock Tablets 100g", "Dasomgol Foods", "anchovystocktablets100g"),
    ("Dasomgol Foods Soy Sauce 1.8L", "Dasomgol Foods", "soysauce18l"),
    ("Rice Cake 500g", "Marusol Foods", ""),          # the name does not begin with the supplier's name
    ("Dasomgol", "Dasomgol Foods", ""),               # nothing is left that could name the item
    ("Dasomgol Soy Sauce 1.8L", None, ""),            # no supplier given
])
def test_the_suppliers_name_is_taken_off_the_front_of_an_items_name(item_name, supplier, short):
    assert qc._name_without_supplier(item_name, supplier) == short


# Use synthetic changes to isolate the factor check. C5 allows a difference of 1 case plus
# 0.05% of the original quantity (1 + 1.3 = 2.3 cases here): what writing the factor rounded to three
# decimals, and rounding up, can make.
@pytest.mark.parametrize("factor, proposed", [
    (1.25, 3250),            # exact
    (1.123077, 2920),        # 2,600 + 320 = 2,920, its factor 1.1230769... written rounded: 2,920.0002
    (1.25, 3252),            # 2 cases off, within the 2.3 allowed
])
def test_a_factor_written_rounded_still_adds_up(group, case, analysis, factor, proposed):
    change = analysis["quantity_changes"][0]
    change["factor"], change["proposed_quantity"] = factor, proposed
    change["calculation"] = f"2600 + {proposed - 2600}"
    assert "C5" not in failed(group, case, analysis)


@pytest.mark.parametrize("factor, proposed", [
    (1.1, 2920),             # a factor to one decimal: 2,860, 60 cases off
    (1.12, 2920),            # to two decimals: 2,912, 8 cases off
    (1.124, 2920),           # to three decimals but 2,922.4, 2.4 cases off: just beyond the 2.3 allowed
    (1.25, 3254),            # the right factor and a quantity 4 cases off
])
def test_a_quantity_beyond_the_allowance_does_not_add_up(group, case, analysis, factor, proposed):
    change = analysis["quantity_changes"][0]
    change["factor"], change["proposed_quantity"] = factor, proposed
    change["calculation"] = f"2600 + {proposed - 2600}"
    assert "C5" in failed(group, case, analysis)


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


def judge_items(prompt):
    rows = json.loads(prompt.split(qc._ITEM_LABEL, 1)[1].splitlines()[0])
    return {row["item_code"]: row for row in rows}


def test_the_judge_is_shown_the_figures_code_worked_out_after_the_changes(group, case, analysis, stand_in_judge):
    qc.evaluate_analysis(group["supplier"], group["items"], analysis, case["history"], judge="stand-in",
                         snapshot_date=group["snapshot_date"])
    prompt = stand_in_judge[0]
    rows = judge_items(prompt)
    lead = rows[analysis["lead_time_changes"][0]["items"][0]]
    qty = rows[analysis["quantity_changes"][0]["item_code"]]
    assert lead["original"]["lead_time_weeks"] == 18
    assert lead["proposed"]["lead_time_weeks"] == 22
    assert qty["original"]["suggested_quantity"] == 2600
    assert qty["proposed"]["suggested_quantity"] == 3243
    assert len(rows) == len(group["items"])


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
    assert "C1 (Output format): planted; J1a (History reflects the documented facts and meaning): planted" in rows[2]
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


@pytest.mark.parametrize("check", ["J2a", "J2b"])
def test_a_problem_in_the_history_taken_up_nowhere_sends_the_analysis_back(state, monkeypatch, check):
    """J2 covers problems in both cited and unused documents."""
    asked = []

    def judge(spec, prompt, checks, retries=2):
        asked.extend(checks)
        return {c: {"pass": c != check, "evidence": "stand-in", "note": "a problem the analysis takes up nowhere"}
                for c in checks}

    monkeypatch.setattr(qc, "run_judge", judge)
    monkeypatch.setattr(qc, "applicable_judge_checks", lambda *a, **k: ["J1a", check])
    update = agents.evaluation_node({**state, "analysis_rewrites_done": 0, "analysis_code_rewrites": 0})
    assert check in asked
    assert check in update["analysis_feedback"]
    assert update["analysis_attempts"][0]["sent_back_by"] == "judge"


def test_independent_errors_in_one_check_reach_the_writer_and_count_once(state, monkeypatch):
    reasons = "Finding 1 invents a closure.\nFinding 2 adds a delivery date absent from document 1."
    sent = []

    def reply(provider, model, system, prompt, checks, *args, **kwargs):
        assert "J8" in checks
        return {"output": json.dumps({
            c: {"pass": c not in ("J1a", "J8"), "evidence": reasons if c == "J1a" else "other",
                "note": "buyer note"} for c in checks})}

    def rewrite(messages):
        sent.extend(messages)
        return {"unparsed_output": "keep the previous draft"}

    monkeypatch.setattr(qc, "_judge_call", reply)
    monkeypatch.setattr(agents, "_analysis_call", rewrite)
    update = agents.evaluation_node(state)
    assert update["analysis_attempts"][0]["blocking_failed"] == 1
    assert agents.after_evaluation(update) == "rewrite"
    agents.rewrite_node({**state, **update})
    assert reasons in sent[-1].content == update["analysis_feedback"]
    assert "J8" not in sent[-1].content and "buyer note" not in sent[-1].content
    assert sent[-2].type == "ai"


@pytest.mark.parametrize("labelled", [True, False])
def test_analysis_writer_and_judge_use_the_same_business_rules(labelled):
    from services import prompts

    rules = prompts.ANALYSIS_PURCHASING_RULES
    assert agents.ANALYSIS_AGENT_SYSTEM.count(rules) == 1
    assert rules in qc.judge_prompt_texts()["analysis_judge_rules"]
    assert "sells in the UK" in rules and "unspecified forecast" in rules
    assert "Today is planning_date" in rules and "today for a past deadline (overdue)" in rules
    assert "26 weeks" in rules and "at most two weeks" in rules
    assert "HISTORY" not in rules and "2. OUTPUT" not in rules
    # Even inventory-only drafts must be judged with the same UK sales context.
    for docs in ([], [{"supplier": "S", "text": "Temporary delay."}]):
        analysis = {"critical_questions": [{"question": "Can you deliver to the UK?"}]}
        checks = qc.applicable_judge_checks([], docs, analysis=analysis)
        prompt = qc.judge_prompt("S", [], docs, analysis, checks, labelled, snapshot_date="2026-04-18")
        assert prompt.count(rules) == 1
        assert prompt.index(rules) < prompt.index("INPUTS")
        assert "- J5:" in prompt and "- J4:" in prompt


def test_purchasing_rules_preserve_line_endings_and_reject_missing_or_ambiguous_boundaries():
    from services.prompts import _purchasing_rules

    policy = "PURCHASING RULES\r\nStock"
    assert _purchasing_rules(policy + "\r\nHISTORY\r\nWriter only") == policy
    for invalid in (policy, "HISTORY", "HISTORY\n" + policy,
                    "PURCHASING RULES\n\nHISTORY", policy + "\nHISTORY\nHISTORY"):
        with pytest.raises(ValueError):
            _purchasing_rules(invalid)


def test_analysis_judge_retains_original_schema_for_all_checks(monkeypatch):
    ids = "J1a J1b J1c J2a J2b J3a J3b J3c J4 J5 J6 J8".split()
    assert [c for c in qc.CHECK_NAMES if c.startswith("J")] == ids
    assert [c for c in ids if qc.SEVERITY[c] == qc.WARNING] == ["J8"]
    api = {}

    def create(**kwargs):
        api.update(kwargs)
        return SimpleNamespace(stop_reason="end_turn", content=[],
                               usage=SimpleNamespace(input_tokens=0, output_tokens=0))

    client = SimpleNamespace(messages=SimpleNamespace(create=create))
    monkeypatch.setitem(sys.modules, "anthropic", SimpleNamespace(Anthropic=lambda **kw: client))
    monkeypatch.setattr(qc, "_key", lambda *args: "test")
    qc._call_anthropic("model", "system", "input", ids)
    schema = api["output_config"]["format"]["schema"]
    assert schema["required"] == ids
    for check in ids:
        entry = schema["properties"][check]
        assert list(entry["properties"]) == ["evidence", "pass", "note"]
        assert entry["required"] == ["evidence", "pass"]
        assert entry["additionalProperties"] is False


def test_coverage_checks_include_unchanged_demand_and_partly_used_documents():
    docs = [{"supplier": "S", "item_codes": ["A"], "text": "Summer increase. Open complaint."},
            {"supplier": "S", "text": "Closed hold."}]
    analysis = {"findings": [{"id": 1, "basis": {"documents": [1]}}],
                "critical_questions": [{"findings": [1]}]}
    checks = qc.applicable_judge_checks([], docs, analysis=analysis)
    assert checks == ["J1a", "J1b", "J1c", "J2a", "J2b", "J4", "J5", "J8"]
    prompt = qc.judge_prompt("S", [], docs, analysis, checks, False)
    assert "Documents not linked to a decision: [2]" in prompt
    assert "demand changes only for a limited period" in prompt
    assert "each distinct issue" in prompt
    assert "corrections" not in prompt
    assert "J2b" in qc.applicable_judge_checks([], docs, analysis={})
    assert "J2b" not in qc.applicable_judge_checks([], docs[1:], analysis={})


def test_inventory_only_shortage_uses_final_arrival_and_keeps_valid_cover_separate():
    items = [{"item_code": "A", "risk_level": "High", "recommended_latest_delivery_date": "2026-05-21"}]
    final = [dict(items[0], risk_level="Critical", lead_time_weeks=21)]
    action = {"action": "Secure cover before stock runs out."}
    analysis = {"lead_time_changes": [{"items": ["A"]}], "recommended_actions": [action]}
    checks = qc.applicable_judge_checks(items, [], analysis=analysis)
    assert set(checks) == {"J1a", "J3a", "J3b", "J3c", "J4", "J5", "J6"}

    def prompt():
        return qc.judge_prompt("S", items, [], analysis, checks, False, final, "2026-01-01")

    proposed = judge_items(prompt())["A"]["proposed"]
    assert proposed["recommended_latest_delivery_date"] == "2026-05-21"
    assert proposed["regular_arrival_date"] == "2026-05-28"
    assert "review interval direction" not in prompt()
    action["action"] = "Bridge the gap before stock runs out."
    assert "review interval direction in actions (1-based): [1]" in prompt()
    assert prompt().count(action["action"]) == 1


def test_a_real_document_with_the_wrong_content_survives_c4_but_can_fail_j1b(state, monkeypatch):
    docs = state["history_docs"]
    finding = next(f for f in state["analysis_output"]["findings"] if f["basis"].get("documents"))
    docs.append({"supplier": state["supplier"], "text": "Office reception closes at 5pm."})
    finding["basis"]["documents"] = [len(docs)]
    reason = f"Finding {finding['id']} cites an unrelated office notice."

    def judge(spec, prompt, checks, retries=2):
        assert docs[-1]["text"] in prompt and "J1b" in checks
        return {c: {"pass": c != "J1b", "evidence": reason if c == "J1b" else "ok"} for c in checks}

    monkeypatch.setattr(qc, "run_judge", judge)
    update = agents.evaluation_node(state)
    assert update["evaluation_result"]["checks"]["C4"]["pass"]
    assert update["evaluation_result"]["failed"] == ["J1b"]
    assert reason in update["analysis_feedback"]


def test_an_opinion_is_only_a_warning_and_a_missing_verdict_is_not_rewrite_feedback():
    checks = {"J8": {"pass": False, "detail": "opinion in finding 5"}}
    assert qc.verdict(checks)["verdict"] == "ready"
    checks["J1a"] = {"pass": None, "detail": "judge unavailable"}
    assert qc.verdict(checks)["verdict"] == "needs_review"
    assert agents._blocking_failures(checks) == []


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


# ----- with no rewrite left, the attempt that failed the fewest checks goes on

def with_faults(analysis: dict, *faults) -> dict:
    """A copy of the recorded analysis with these faults planted in it."""
    output = copy.deepcopy(analysis)
    for fault in faults:
        fault(output)
    return output


def sent_back_by_code(number: int, state, output: dict) -> dict:
    """An attempt the code checks sent back, as the evaluation step records it."""
    checks = qc.code_checks(state["items"], output, state["history_docs"], state["snapshot_date"])
    blocking = sum(1 for check, result in checks.items()
                   if qc.SEVERITY[check] == qc.BLOCKING and result["pass"] is False)
    return {"attempt": number, "output": output, "blocking_failed": blocking, "checks": checks, "judged": False,
            "feedback": "the code checks' reasons", "sent_back_by": "code"}


def checked_by_the_judge(number: int, state, output: dict, judge_failed: tuple = ("J1a",)) -> dict:
    """An attempt the judge checked too, failing these of its blocking checks."""
    record = sent_back_by_code(number, state, output)
    checks = {**record["checks"], **{check: {"pass": check not in judge_failed, "detail": "planted"}
                                     for check in ("J1a", "J1b")}}
    return {**record, "checks": checks, "judged": True, "sent_back_by": "judge",
            "blocking_failed": record["blocking_failed"] + len(judge_failed)}


def code_rewrites_used_up(state, output: dict, earlier: list[dict], rewrites: int = 2) -> dict:
    """The state in which output, the latest attempt, is checked with no rewrite for the code checks left."""
    return {**state, "analysis_output": copy.deepcopy(output), "analysis_attempts": earlier,
            "analysis_rewrites_done": rewrites, "analysis_code_rewrites": 2}


def test_with_the_code_checks_rewrites_used_up_the_judge_is_given_the_attempt_that_failed_the_fewest(
        state, analysis, stand_in_judge):
    one = with_faults(analysis, wrong_starting_quantity)
    two = with_faults(analysis, wrong_starting_quantity, unknown_item_code)
    first, second = sent_back_by_code(1, state, one), sent_back_by_code(2, state, two)
    assert 0 < first["blocking_failed"] < second["blocking_failed"]
    update = agents.evaluation_node(code_rewrites_used_up(state, two, [first, second]))
    assert len(stand_in_judge) == 1                        # the first attempt: it is not checked a second time
    assert update["analysis_output"] == one and update["analysis_used_attempt"] == 1
    given, last = update["analysis_attempts"]
    assert (given["attempt"], given["judged"], given["judged_after"]) == (1, True, 3)
    assert (given["feedback"], given["sent_back_by"]) == ("the code checks' reasons", "code")  # its first check's, kept
    assert (last["attempt"], last["judged"], last["judge_given"]) == (3, False, 1)
    assert update["evaluation_result"]["checks"]["C2"]["pass"] is True     # the first attempt names no unknown item
    assert last["checks"]["C2"]["pass"] is False
    assert first["judged"] is False and "judged_after" not in first        # the earlier record itself is not changed


def test_the_judges_rewrite_starts_from_the_attempt_it_was_given(state, analysis, judge_that_fails):
    one = with_faults(analysis, wrong_starting_quantity)
    two = with_faults(analysis, wrong_starting_quantity, unknown_item_code)
    update = agents.evaluation_node(code_rewrites_used_up(state, two, [sent_back_by_code(1, state, one),
                                                                       sent_back_by_code(2, state, two)]))
    given = update["analysis_attempts"][0]
    assert update["analysis_output"] == one                # what the rewrite is given as the previous answer
    assert "J1a" in update["analysis_feedback"] and "C3" in update["analysis_feedback"]
    assert "C2" not in update["analysis_feedback"]         # the last attempt's failure, not this one's
    assert given["judge_feedback"] == update["analysis_feedback"] and given["sent_back_by_judge"] is True
    assert "analysis_used_attempt" not in update           # not decided yet: a rewrite follows


def test_of_attempts_equal_in_blocking_failures_the_one_with_fewer_warnings_goes_to_the_judge(
        state, analysis, stand_in_judge):
    plain = with_faults(analysis, wrong_starting_quantity)
    wordy = with_faults(analysis, wrong_starting_quantity, summary_too_long)
    first, second = sent_back_by_code(1, state, wordy), sent_back_by_code(2, state, plain)
    assert first["blocking_failed"] == second["blocking_failed"]
    assert first["checks"]["C8"]["pass"] is False and second["checks"]["C8"]["pass"] is True
    update = agents.evaluation_node(code_rewrites_used_up(state, wordy, [first, second]))
    assert update["analysis_output"] == plain and update["analysis_used_attempt"] == 2


def test_of_attempts_equal_in_every_count_the_last_goes_to_the_judge(state, analysis, stand_in_judge):
    same = with_faults(analysis, wrong_starting_quantity)
    update = agents.evaluation_node(code_rewrites_used_up(state, same, [sent_back_by_code(1, state, same),
                                                                        sent_back_by_code(2, state, same)]))
    assert [(a["attempt"], a["judged"]) for a in update["analysis_attempts"]] == [(3, True)]
    assert "analysis_output" not in update and "analysis_used_attempt" not in update
    assert "judge_given" not in update["analysis_attempts"][0]


def test_an_attempt_set_aside_for_another_is_not_taken_up_again(state, analysis, judge_that_fails):
    """The judge was given attempt 1 after attempt 3; attempt 2 failed fewer code checks than
    the rewrite that followed, and is still not the one the judge is given now."""
    one = with_faults(analysis, wrong_starting_quantity)
    two = with_faults(analysis, wrong_starting_quantity, unknown_item_code)
    earlier = [{**checked_by_the_judge(1, state, one), "sent_back_by": "code", "judged_after": 3},
               sent_back_by_code(2, state, one), {**sent_back_by_code(3, state, two), "judge_given": 1}]
    update = agents.evaluation_node(code_rewrites_used_up(state, two, earlier, rewrites=3))
    assert [(a["attempt"], a["judged"], a["sent_back_by"]) for a in update["analysis_attempts"]] == [(4, True, "judge")]
    assert "analysis_output" not in update


def test_with_every_rewrite_used_up_only_attempts_the_judge_checked_are_compared(state, analysis, judge_that_fails):
    """Attempts 1 and 2 had the code checks only, so fewer failures are recorded for them than
    for attempts 3 to 5, which failed one of the judge's checks as well."""
    one = with_faults(analysis, wrong_starting_quantity)
    earlier = [sent_back_by_code(1, state, one), sent_back_by_code(2, state, one),
               checked_by_the_judge(3, state, one), checked_by_the_judge(4, state, one)]
    assert earlier[0]["blocking_failed"] < earlier[2]["blocking_failed"]
    update = agents.evaluation_node(code_rewrites_used_up(state, one, earlier, rewrites=4))
    assert update["analysis_feedback"] == "" and len(judge_that_fails) == 1
    assert "analysis_used_attempt" not in update and "analysis_output" not in update   # 3 to 5 are equal: the last


def test_an_earlier_attempt_the_judge_checked_is_used_when_it_failed_fewer_checks(state, analysis, judge_that_fails):
    one = with_faults(analysis, wrong_starting_quantity)
    two = with_faults(analysis, wrong_starting_quantity, unknown_item_code)
    earlier = [sent_back_by_code(1, state, two), sent_back_by_code(2, state, two),
               checked_by_the_judge(3, state, one), checked_by_the_judge(4, state, two, judge_failed=("J1a", "J1b"))]
    update = agents.evaluation_node(code_rewrites_used_up(state, two, earlier, rewrites=4))
    assert update["analysis_used_attempt"] == 3 and update["analysis_output"] == one
    assert len(judge_that_fails) == 2                      # the last attempt, then the one used, checked again
    assert update["evaluation_result"]["checks"]["C2"]["pass"] is True


def test_rewrites_that_fail_more_code_checks_leave_the_first_attempt_to_go_on(state, analysis, judge_that_fails,
                                                                              monkeypatch):
    """Every rewrite fails one code check more than the first attempt: the judge is given the
    first attempt, its rewrites start from it, and it is the one the documents use."""
    one = with_faults(analysis, wrong_starting_quantity)
    two = with_faults(analysis, wrong_starting_quantity, unknown_item_code)
    rewritten_from = []

    def rewrite(input_json, docs, previous, feedback):
        rewritten_from.append(copy.deepcopy(previous))
        return copy.deepcopy(two)

    monkeypatch.setattr(agents, "run_analysis_rewrite", rewrite)
    state["analysis_output"] = copy.deepcopy(one)
    while True:
        agents.merge_update(state, agents.evaluation_node(state))
        if not state["analysis_feedback"]:
            break
        agents.merge_update(state, agents.rewrite_node(state))
    attempts = state["analysis_attempts"]
    assert [a["attempt"] for a in attempts] == [1, 2, 3, 4, 5]
    assert [a["judged"] for a in attempts] == [True, False, False, True, True]
    assert attempts[0]["judged_after"] == 3 and attempts[2]["judge_given"] == 1
    assert rewritten_from == [one, two, one, two]          # the third rewrite, the judge's first, starts from attempt 1
    assert state["analysis_used_attempt"] == 1 and state["analysis_output"] == one


def test_an_attempt_recorded_again_replaces_its_record():
    first, again, second, third = ({"attempt": 1, "judged": False}, {"attempt": 1, "judged": True},
                                   {"attempt": 2, "judged": False}, {"attempt": 3, "judged": False})
    assert agents.add_attempts([first, second], [again, third]) == [again, second, third]
    state = {}
    agents.merge_update(state, {"analysis_attempts": [first]})
    agents.merge_update(state, {"analysis_attempts": [second]})
    agents.merge_update(state, {"analysis_attempts": [again, third]})
    assert state["analysis_attempts"] == [again, second, third]


def test_the_attempts_table_says_which_attempt_the_judge_was_given():
    rows, document = attempts_table([{**attempt(1, failed=("C1",)), "judged_after": 3},
                                     attempt(2, failed=("C1", "C2"), judged=False),
                                     {**attempt(3, failed=("C1", "C2"), judged=False), "judge_given": 1}], used_attempt=1)
    assert rows[0].startswith("| 1 | yes (after attempt 3) | 1 |") and rows[0].endswith("| yes |")
    assert rows[1].startswith("| 2 | no (a code check failed first) | 2 |")
    assert rows[2].startswith("| 3 | no (the judge was given attempt 1, which failed fewer code checks) | 2 |")
    assert ("built from attempt 1, the one with the fewest blocking failures among the attempts the judge checked "
            "(of equal ones, the one with the fewest warnings, then the latest).") in document


def test_the_purchase_request_judge_is_told_how_to_read_the_input(monkeypatch):
    """The judge gets the same explanation of the document and of the input as the agent that wrote the
    request, before the input itself, as the analysis judge gets the meaning of the stock figures first."""
    seen = {}

    def judge(spec, prompt, checks, retries=2):
        seen["prompt"] = prompt
        return {c: {"pass": True, "evidence": "", "note": ""} for c in checks}

    monkeypatch.setattr(qc, "run_judge", judge)
    text = {"purpose": "Approval is requested to buy 1,300 units.", "justification": "One reason. Another reason."}
    result = qc.approval_checks({"items": [{"requested_quantity": 1300}]}, text, [], judge="any")
    prompt = seen["prompt"]
    order = [prompt.index(part) for part in ("BACKGROUND", "HOW TO READ THE INPUT", "INPUT GIVEN TO THE WRITER",
                                             "TEXT WRITTEN", "CHECKS")]
    assert order == sorted(order)
    assert prompt.startswith("BACKGROUND")
    assert "Every part but Purpose and Justification is filled in separately and is not shown to you" in prompt
    assert "requested_quantity is the quantity the approvers are asked to approve" in prompt
    assert result["checks"]["P1a"]["pass"]


def test_the_purchase_request_judge_reads_the_justification_as_written(monkeypatch):
    """Entries with their headings, as JSON: a heading is text the approvers read, and the judge checks it."""
    seen = {}

    def judge(spec, prompt, checks, retries=2):
        seen["prompt"] = prompt
        return {c: {"pass": True, "evidence": "", "note": ""} for c in checks}

    monkeypatch.setattr(qc, "run_judge", judge)
    text = {"purpose": "Approval is requested.", "justification": [{"heading": "Revised lead time", "text": "One reason."}]}
    qc.approval_checks({}, text, [], judge="any")
    assert '"heading": "Revised lead time"' in seen["prompt"] and '"text": "One reason."' in seen["prompt"]


def test_the_purchase_request_length_is_counted_in_words(monkeypatch):
    """P2: Purpose in no more than 100 words, Justification in under 700, its headings counted."""
    monkeypatch.setattr(qc, "run_judge", lambda spec, prompt, checks, retries=2:
                        {c: {"pass": True, "evidence": "", "note": ""} for c in checks})
    words = lambda n: " ".join(["word"] * n)  # noqa: E731
    entry = lambda n: {"heading": "Two words", "text": words(n - 2)}  # noqa: E731
    within = {"purpose": words(100), "justification": [entry(350), entry(349)]}
    over = {"purpose": words(101), "justification": [entry(350), entry(350)]}
    p2 = lambda text: {k: v for k, v in qc.approval_checks({}, text, [], judge="any")["checks"]["P2"].items()  # noqa: E731
                       if k in ("pass", "detail")}
    assert p2(within) == {"pass": True, "detail": "within the word limits"}
    assert p2(over) == {"pass": False, "detail": (
        "purpose has 101 words (asked for no more than 100); justification has 700 words (asked for under 700)")}
    assert p2({"purpose": words(10), "justification": words(700)})["pass"] is False  # one string, counted the same


def test_what_is_only_a_warning():
    """Everything else sends its draft back to be rewritten."""
    assert {c for c, s in qc.SEVERITY.items() if s == qc.WARNING} == {"C8", "J8", "P2", "E5"}
    named = {**qc.CHECK_NAMES, **qc.APPROVAL_CHECK_NAMES, **qc.EMAIL_CHECK_NAMES}
    assert set(qc.SEVERITY) == set(named)


def test_items_passed_over_are_asked_about_only_when_the_document_may_cover_another_item():
    """J3c: always with a lead-time change; with a quantity change only, when a document behind it
    names several items or none."""
    quantity = {"findings": [{"id": 1, "basis": {"documents": [2]}}],
                "quantity_changes": [{"item_code": "100001", "original_quantity": 100, "factor": 1.1, "findings": [1]}]}
    lead_time = {"lead_time_changes": [{"items": ["100001"], "lead_time_weeks": 22}]}
    supplier = {"supplier_lead_time": {"lead_time_weeks": 22}}

    def asked(analysis, *codes):
        docs = [{"supplier": "S Foods", "item_codes": []}, {"supplier": "S Foods", "item_codes": list(codes)}]
        return {c for c in qc.applicable_judge_checks([], docs, analysis=analysis) if c.startswith("J3")}

    assert asked({}) == set()
    assert asked(quantity, "100001") == {"J3a", "J3b"}
    assert asked(quantity, "100001", "100002") == asked(quantity) == {"J3a", "J3b", "J3c"}
    assert asked(lead_time) == asked(supplier) == asked({**quantity, **lead_time}, "100001") == {"J3a", "J3b", "J3c"}


def test_supplier_risk_can_be_addressed_without_a_mandatory_question():
    writer = " ".join(agents.ANALYSIS_AGENT_SYSTEM.split())
    rule = qc.check_text("J2a", [], labelled=True)
    for text in (writer, rule):
        assert "each unresolved supplier-wide problem" in text
        assert "a question, proposed change or action" in text
        assert "risk to this order" in text
        assert "step to identify them" in text
    assert qc.check_text("J2a", [], labelled=False).startswith(rule)
    assert qc.SEVERITY["J2a"] == qc.BLOCKING


def test_the_judge_of_a_changes_size_is_given_the_date_each_items_order_is_planned_to_arrive():
    items = [{"item_code": "1", "recommended_latest_delivery_date": "2026-06-06"}, {"item_code": "2"}]
    after = [{**items[0], "lead_time_weeks": 21}, {**items[1], "lead_time_weeks": 18}]
    # the order date has passed (6 June less 21 weeks is 3 January): the snapshot date plus the lead time
    assert qc.planned_arrivals(after, "2026-03-07") == {"1": "2026-08-01", "2": "2026-07-11"}
    # the order date is still ahead: that date plus the lead time, which is the latest delivery date
    ahead = [{"item_code": "3", "recommended_latest_po_date": "2026-05-02",
              "recommended_latest_delivery_date": "2026-09-05", "lead_time_weeks": 18}]
    assert qc.planned_arrivals(ahead, "2026-03-07") == {"3": "2026-09-05"}
    ask = lambda analysis, checks: qc.judge_prompt("S", items, [], analysis, checks, False, after=after,  # noqa: E731
                                                   snapshot_date="2026-03-07")
    quantity = {"quantity_changes": [{"item_code": "1"}]}
    lead_time_only = {"quantity_changes": [], "lead_time_changes": [{"items": ["1"], "lead_time_weeks": 21}]}
    for obj in (quantity, lead_time_only):
        rows = judge_items(ask(obj, ["J3b", "J6"]))
        assert rows["1"]["proposed"]["regular_arrival_date"] == "2026-08-01"
        assert rows["2"]["proposed"]["regular_arrival_date"] is None


def test_original_and_proposed_match_by_code_and_preserve_shared_context():
    items = [{"item_code": "A", "item_name": "Rice", "available_stock": 40, "data_issues": ["estimate"],
              "note": "review", "recommended_latest_po_date": "2026-05-02"}, {"item_code": "B"}]
    before = copy.deepcopy(items)
    after = [dict(items[1], lead_time_weeks=20), dict(items[0], lead_time_weeks=19)]
    rows = qc._judge_items(items, after, "2026-03-07")
    assert items == before
    assert rows[0]["original"]["note"] == "review" and rows[0]["data_issues"] == ["estimate"]
    assert rows[0]["available_stock"] == 40 and "available_stock" not in rows[0]["original"]
    assert rows[0]["proposed"]["regular_arrival_date"] == "2026-09-12"
    assert rows[1]["proposed"]["lead_time_weeks"] == 20
    assert qc._judge_items(items, None, None)[0]["proposed"]["regular_arrival_date"] is None
    unknown = dict(items[0], recommended_latest_po_date="N/A", recommended_latest_delivery_date="N/A")
    assert qc._judge_items([unknown], None, "2026-03-07")[0]["proposed"]["regular_arrival_date"] is None


@pytest.mark.parametrize("claim", [
    "The latest order date is 25 September 2027. An order placed on that date is due on 22 January 2028.",
    "With a latest order date of 2027-09-25 and a planned regular arrival of 2028-02-05.",
])
def test_c10_checks_regular_arrival_even_without_a_change(claim):
    items = [{"item_code": "A", "recommended_latest_po_date": "2027-09-25"}]
    finding = {"id": 11, "items": ["A"], "basis": {"stock": True}, "text": claim}
    result = qc.code_checks(items, {"findings": [finding]}, snapshot_date="2027-01-01")["C10"]
    assert not result["pass"]
    assert "finding 11, A" in result["detail"] and "2027-09-25 plus 18 weeks gives 2028-01-29" in result["detail"]


@pytest.mark.parametrize("wording", [
    "Planned regular arrival is on 29 January 2028.",
    "The latest required delivery is on 22 January 2028.",
    "Expedited supply has a planned arrival on 22 January 2028.",
    "If ordered on 18 September 2027, planned regular arrival is on 22 January 2028.",
    "At a 17-week lead time planned regular arrival is on 22 January 2028.",
    "Planned regular arrival is on 22 January 2028 to 29 January 2028.",
    "The original planned regular arrival of 22 January 2028 has changed.",
    "Does a planned regular arrival of 22 January 2028 work?",
    "Planned regular arrival is on 32 January 2028.",
    "A second deadline is 18 September 2027. An order placed on that date is due on 22 January 2028.",
])
def test_c10_leaves_other_dates_and_ambiguous_claims_to_j4(wording):
    items = {"A": {"item_code": "A", "recommended_latest_po_date": "2027-09-25"}}
    f = {"items": ["A"], "basis": {"stock": True}, "text": "The latest order date is 25 September 2027. " + wording}
    assert not qc._arrival_errors([f], items, "2027-01-01")


def test_c10_only_checks_the_current_single_item_stock_basis():
    items = {"A": {"item_code": "A", "recommended_latest_po_date": "2026-01-01", "lead_time_weeks": 21}}
    f = {"items": ["A"], "basis": {"stock": True}, "text": "The latest order date is 7 March 2026. "
         "An order placed on that date at the revised lead time is due on 25 July 2026."}
    assert "2026-08-01" in qc._arrival_errors([f], items, "2026-03-07")[0]
    assert not qc._arrival_errors([dict(f, items=["A", "B"]), dict(f, items=[]),
                                   dict(f, basis={"stock": True, "documents": [1]})], items, "2026-03-07")


def test_arrival_feedback_goes_to_the_writer_and_a_corrected_draft_reaches_the_judge(state, stand_in_judge):
    item = next(it for it in state["items"] if it["recommended_latest_po_date"])
    code, snap = item["item_code"], state["snapshot_date"]
    draft = state["analysis_output"]
    final = qc.figures_after_changes(state["items"], draft, snap)
    order = next(it["recommended_latest_po_date"] for it in final if it["item_code"] == code)
    expected = qc.planned_arrivals(final, snap)[str(code)]
    f = {"items": [code], "id": 99, "basis": {"stock": True, "documents": []},
         "text": f"The latest order date is {order}. Planned regular arrival is on 2099-05-05."}
    draft["findings"].append(f)
    update = agents.evaluation_node(state)
    assert not stand_in_judge and "C10" in update["analysis_feedback"] and expected in update["analysis_feedback"]
    f["text"] = f["text"].replace("2099-05-05", expected)
    agents.evaluation_node({**state, **update, "analysis_rewrites_done": 1})
    assert len(stand_in_judge) == 1 and "2099-05-05" not in stand_in_judge[0]


def test_identical_judge_calls_and_transport_retries_send_no_prior_verdict(monkeypatch):
    requests = []

    def create(**kwargs):
        requests.append(copy.deepcopy(kwargs))
        if len(requests) == 1:
            raise ValueError("unreadable response")
        text = json.dumps({"J4": {"pass": len(requests) == 2, "evidence": "private feedback"}})
        return SimpleNamespace(stop_reason="end_turn", content=[SimpleNamespace(type="text", text=text)],
                               usage=SimpleNamespace(input_tokens=10, output_tokens=3))

    client = SimpleNamespace(messages=SimpleNamespace(create=create))
    monkeypatch.setitem(sys.modules, "anthropic", SimpleNamespace(Anthropic=lambda **kw: client))
    monkeypatch.setattr(qc, "_key", lambda *args: "test")
    monkeypatch.setattr(qc.time, "sleep", lambda _: None)
    for expected in (True, False):
        result = qc.run_judge("anthropic:model?effort=medium", "draft", ["J4"], retries=1)
        assert result["J4"]["pass"] is expected
    assert len(requests) == 3 and requests[0] == requests[1] == requests[2]
    assert requests[0]["messages"] == [{"role": "user", "content": "draft"}]
