"""
The figures code works out from the stock CSV (docs/stock_figures.md): risk level, the gap,
the latest order and delivery dates, the suggested quantity, and the same figures after a
proposed lead-time change.
"""
import pytest

from services import documents
from services.item_grouping import build_item, group_by_supplier_and_recommend
from utils.csv_utils import SnapshotDateError, parse_csv_rows

HEADER = "ItemCode,ItemName,SupplierName,AvailableStock,WksToOOS\n"
SNAPSHOT = "SnapshotDate,2025-04-05\n\n"


# W = weeks to stockout, L = lead time (18 weeks): Critical if W < L, High if W < L + 8,
# Medium if W < L + 17, otherwise Low. The gap is L - W for a Critical item.
@pytest.mark.parametrize("weeks, risk, gap", [
    (0, "Critical", 18), (10, "Critical", 8), (17.9, "Critical", 0.1),
    (18, "High", 0), (25.9, "High", 0),
    (26, "Medium", 0), (34.9, "Medium", 0),
    (35, "Low", 0), (50, "Low", 0),
])
def test_risk_level_and_gap_at_each_boundary(weeks, risk, gap):
    item = build_item("2025-04-05", "1", "Item", "100", str(weeks))
    assert item["risk_level"] == risk
    assert item["expected_stockout_weeks"] == pytest.approx(gap)


# The example case, item by item: order by = snapshot + (W - 18) weeks, never before the snapshot
# date; deliver by = snapshot + W weeks; quantity = 26 weeks of sales, where weekly sales are
# stock / W.
@pytest.mark.parametrize("code, risk, gap, order_by, deliver_by, quantity", [
    ("610001", "Critical", 8, "2025-04-05", "2025-06-14", 1300),
    ("610002", "High", 0, "2025-04-19", "2025-08-23", 2600),
    ("610003", "High", 0, "2025-05-17", "2025-09-20", 2600),
    ("610004", "Medium", 0, "2025-06-14", "2025-10-18", 2600),
    ("610005", "Low", 0, "2025-11-15", "2026-03-21", 2340),
])
def test_example_case_figures(group, code, risk, gap, order_by, deliver_by, quantity):
    item = next(i for i in group["items"] if i["item_code"] == code)
    assert item["risk_level"] == risk
    assert item["expected_stockout_weeks"] == gap
    assert item["recommended_latest_po_date"] == order_by
    assert item["recommended_latest_delivery_date"] == deliver_by
    assert item["suggested_quantity"] == quantity


def test_an_item_already_past_its_order_date_is_marked_overdue(group):
    dumpling = next(i for i in group["items"] if i["item_code"] == "610001")
    assert dumpling["recommended_latest_po_timing"] == "overdue"


@pytest.mark.parametrize("stock, weeks, quantity", [
    ("100", "26", 100),      # exactly 26 weeks of sales
    ("100", "18", 145),      # 144.4 rounded up
    ("100", "17.9", 146),    # 145.3 rounded up
    ("500", "10", 1300),
])
def test_suggested_quantity_covers_26_weeks_and_rounds_up(stock, weeks, quantity):
    assert build_item("2025-04-05", "1", "Item", stock, weeks)["suggested_quantity"] == quantity


def test_no_quantity_is_suggested_when_sales_cannot_be_worked_out():
    assert build_item("2025-04-05", "1", "Item", "0", "0")["suggested_quantity"] is None


def test_items_are_grouped_by_supplier_and_the_group_takes_its_worst_risk():
    rows = parse_csv_rows(SNAPSHOT + HEADER + "1,A,Supplier X,100,10\n2,B,Supplier X,100,60\n3,C,Supplier Y,100,60\n",
                          "stock.csv")
    groups = {g["supplier"]: g for g in group_by_supplier_and_recommend(rows)}
    assert [i["item_code"] for i in groups["Supplier X"]["items"]] == ["1", "2"]
    assert groups["Supplier X"]["risk_level"] == "Critical"
    assert groups["Supplier Y"]["risk_level"] == "Low"


def test_a_row_with_an_unusable_figure_is_left_out_and_reported():
    rows = parse_csv_rows(SNAPSHOT + HEADER + "1,Item A,Supplier X,100,10\n2,Item B,Supplier X,,12\n"
                          "3,Item C,Supplier X,abc,5\n9,Item I,,10,10\n", "stock.csv")
    group = group_by_supplier_and_recommend(rows)[0]
    assert [i["item_code"] for i in group["items"]] == ["1"]
    lines = " ".join(group["data_issue_lines"])
    assert "Item B" in lines and "AvailableStock is missing" in lines
    assert "Item C" in lines and "'abc' is invalid" in lines
    assert "SupplierName is missing" in lines


def test_the_snapshot_date_comes_from_its_line_or_else_from_the_file_name():
    from_line = parse_csv_rows(SNAPSHOT + HEADER + "1,A,S,100,10\n", "stock.csv")
    from_name = parse_csv_rows(HEADER + "1,A,S,100,10\n", "Urgent_Stock_050425.csv")
    assert from_line[0]["pipeline_snapshot_date"] == "2025-04-05"
    assert from_name[0]["pipeline_snapshot_date"] == "2025-04-05"


@pytest.mark.parametrize("csv, name", [
    (HEADER + "1,A,S,100,10\n", "stock.csv"),                                   # no date anywhere
    ("SnapshotDate,2999-01-01\n\n" + HEADER + "1,A,S,100,10\n", "stock.csv"),   # a date in the future
])
def test_a_missing_or_future_snapshot_date_is_refused(csv, name):
    with pytest.raises(SnapshotDateError):
        parse_csv_rows(csv, name)


# The recorded analysis proposes 22 weeks instead of 18 for all five items, and 25% more of one
# item. Code works every figure out again; the model's own figures are only compared with these.
@pytest.mark.parametrize("code, risk, gap, order_by, quantity", [
    ("610001", "Critical", 12, "2025-04-05", 1300),   # was Critical with a gap of 8 weeks
    ("610002", "Critical", 2, "2025-04-05", 2600),    # was High
    ("610003", "High", 0, "2025-04-19", 3250),        # order date four weeks earlier; quantity 2,600 x 1.25
    ("610004", "High", 0, "2025-05-17", 2600),        # was Medium
    ("610005", "Low", 0, "2025-10-18", 2340),
])
def test_figures_after_the_proposed_changes(group, analysis, code, risk, gap, order_by, quantity):
    from services.quality_checks import figures_after_changes
    after = {i["item_code"]: i for i in figures_after_changes(group["items"], analysis, group["snapshot_date"])}
    item = after[code]
    assert item["lead_time_weeks"] == 22
    assert item["risk_level"] == risk
    assert item["expected_stockout_weeks"] == gap
    assert item["recommended_latest_po_date"] == order_by
    assert item["suggested_quantity"] == quantity


@pytest.mark.parametrize("code, should_have", [("610001", "2025-01-11"), ("610002", "2025-03-22")])
def test_an_overdue_order_keeps_the_date_it_should_have_been_placed(group, analysis, code, should_have):
    after = {i["item_code"]: i for i in documents.with_lead_times(group["items"], analysis, group["snapshot_date"])}
    assert after[code]["po_should_have"] == should_have
    assert after[code]["po_new"] == group["snapshot_date"]     # shown as the snapshot date, marked overdue


def test_only_items_that_need_ordering_go_into_the_request(group, analysis):
    after = documents.with_lead_times(group["items"], analysis, group["snapshot_date"])
    assert [i["item_code"] for i in documents.requested_items(after)] == ["610001", "610002", "610003", "610004"]
