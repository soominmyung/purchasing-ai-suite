"""C5 checks the arithmetic, J3b assesses the basis for it."""
import pytest

from services import agents, documents, quality_checks as qc
from services.quantity_calculation import calculated_quantity


@pytest.mark.parametrize(("expression", "quantity"), [
    ("250 * 26", 6500),
    ("3120 + (170 - 120) * 153 / 7", 4213),
    ("5200 + (450 - 200) * 9 / 7", 5522),
    ("5200 * 0.85", 4420),
    ("100 * 1.1", 110),  # binary floating point would round this up to 111
    ("3 / 7 + 4 / 7", 1),
    ("8 / 4 / 2", 1),
    ("30 - 10 - 2", 18),
    ("1 + 0.00000000000000001", 2),
])
def test_uses_exact_numbers_and_rounds_only_the_final_result(expression, quantity):
    assert calculated_quantity(expression) == quantity


@pytest.mark.parametrize("bad", [
    None, 6500, True, [], {}, "", "  ", "6500", "(6500)", "2 / (4-4)", "0 * 26", "1 - 2",
    "2 +", "2 3", "2(3)", "(2+3", "5+5)", "2**4", "1 // 2", "2 + -3", "3e2 * 4", "2,000 * 3",
    "2 × 4", "2 * 3 = 6", "2 * 3 cases", "2 + 3\n", "2\t+3", "2**999999", "2 + 3 # comment",
    "round(1.3)", "factor * 30", "__import__('os')", "1+" * 128 + "2",
])
def test_rejects_invalid_quantities_and_non_arithmetic_input(bad):
    with pytest.raises(ValueError):
        calculated_quantity(bad)


@pytest.mark.parametrize("bad", [None, "3250", "2600 * 1.251", "2600 * 1.2499 - 1", "1/0"])
def test_formula_failure_is_blocking_and_reaches_rewrite_before_judge(
        bad, group, case, analysis, stand_in_judge):
    change = analysis["quantity_changes"][0]
    if bad is None:
        del change["calculation"]
    else:
        change["calculation"] = bad
    update = agents.evaluation_node({**group, "history_docs": case["history"], "analysis_output": analysis})
    attempt = update["analysis_attempts"][0]
    assert not stand_in_judge and attempt["sent_back_by"] == "code"
    assert qc.verdict(attempt["checks"])["failed"] == ["C5"]
    assert "610003" in update["analysis_feedback"] and "calculation" in update["analysis_feedback"]


@pytest.mark.parametrize("field, value", [
    ("proposed_quantity", 3250.5), ("proposed_quantity", True), ("factor", float("nan")),
    ("factor", True), ("factor", 10**400),
])
def test_invalid_numbers_do_not_pass_c5(group, case, analysis, field, value):
    analysis["quantity_changes"][0][field] = value
    assert not qc.code_checks(group["items"], analysis, case["history"], group["snapshot_date"])["C5"]["pass"]


@pytest.mark.parametrize("extra", ["duplicate", "invalid"])
def test_unusable_quantity_rows_cannot_be_silently_discarded(group, case, analysis, extra):
    changes = analysis["quantity_changes"]
    changes.append(changes[0].copy() if extra == "duplicate" else "3250")
    assert not qc.code_checks(group["items"], analysis, case["history"], group["snapshot_date"])["C5"]["pass"]


def test_unchanged_quantity_needs_no_expression(group, case, analysis):
    analysis["quantity_changes"] = []
    assert qc.code_checks(group["items"], analysis, case["history"], group["snapshot_date"])["C5"]["pass"]


def test_a_valid_expression_does_not_bypass_the_judge(group, case, analysis, stand_in_judge):
    # Arithmetically correct, but a circular calculation. It still needs semantic review.
    analysis["quantity_changes"][0]["calculation"] = "3243 * 1"
    agents.evaluation_node({**group, "history_docs": case["history"], "analysis_output": analysis})
    assert len(stand_in_judge) == 1
    assert '"calculation": "3243 * 1"' in stand_in_judge[0]
    assert "- J3b:" in stand_in_judge[0]


def test_expression_survives_rewrites_and_appears_with_the_proposal(group, case, analysis):
    copy = agents.from_model(agents.to_model(analysis))
    expression = "2600 * (1 + (25 / 100) * (180 / 182))"
    assert copy["quantity_changes"][0]["calculation"] == expression
    lines = documents._proposal_lines(group["items"], copy, {})
    assert any("2600 × (1 + (25 ÷ 100) × (180 ÷ 182))" in line for line in lines)
    payload = documents.approval_input(group["supplier"], group["items"], copy,
                                       case["history"], group["snapshot_date"])
    assert [c["calculation"] for c in payload["changes"] if c["what"] == "quantity"] == [expression]
    # Exercise the factor-only display for records saved without an expression.
    old = agents.from_model(agents.to_model(analysis))
    change = old["quantity_changes"][0]
    change.pop("calculation")
    change.update(factor=1.25, proposed_quantity=3250)
    assert any("×1.25" in line for line in documents._proposal_lines(group["items"], old, {}))
