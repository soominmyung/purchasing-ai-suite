"""
What code puts into the three documents (services/documents.py): the item tables, the numbers that
tie a statement to its source, and the email's item lines. The run's checks read only what the models
wrote, before it is set into a document, so a value that code puts in the wrong place would reach the
buyer unseen. The values here are those of the worked example, written out by hand: its supplier's
lead time goes from 18 to 22 weeks, and one quantity from 2,600 to 3,243.
"""
import re

import pytest

from services import documents

LOW_ITEM = "Sandori Dried Kelp 500g"    # still Low after the change, so it is not ordered


def plain(text: str) -> str:
    """The text without its marks for bold, highlight and colour."""
    return re.sub(r"\*\*|==|\[\[/?(?:red|blue)\]\]", "", text).strip()


def table(markdown: str, first_cells: str) -> list[list[str]]:
    """The rows of the first table whose heading row starts with these cells."""
    lines = markdown.splitlines()
    start = next(n for n, line in enumerate(lines) if line.startswith(first_cells)) + 2
    rows = []
    for line in lines[start:]:
        if not line.startswith("|"):
            break
        rows.append([plain(cell) for cell in line.strip().strip("|").split(" | ")])
    return rows


def section(markdown: str, heading: str) -> str:
    return markdown.split(f"## {heading}\n", 1)[1].split("\n## ", 1)[0]


@pytest.fixture
def report(group, case, analysis) -> str:
    return documents.render_analysis_report(group["supplier"], group["snapshot_date"], group["items"], analysis,
                                            case["history"], None, [], "a-run")


@pytest.fixture
def request_draft(group, case, analysis, record) -> str:
    return documents.render_purchase_request(group["supplier"], group["snapshot_date"], group["items"], analysis,
                                             case["history"], record["outputs"]["approval"], "a-run")[0]


@pytest.fixture
def email(group, analysis, record) -> str:
    return documents.render_email(record["outputs"]["email_text"], group["items"], analysis, group["supplier"])[0]


# ----------------------------------------------------------------------------- the analysis report

def test_the_reports_table_gives_each_items_figures_before_and_after_the_changes(report):
    assert table(report, "| Item | Risk |") == [
        ["Sandori Pork Dumpling 1kg (610001)", "Critical", "10", "18 → 22 weeks",
         "2025-04-06<br>(overdue)<br>12.1-week gap", "1,300"],
        ["Sandori Gochujang 1kg (610002)", "High → Critical", "20", "18 → 22 weeks",
         "2025-04-19 → 2025-04-06<br>(overdue)<br>2.1-week gap", "2,600"],
        ["Sandori Seasoned Seaweed 40g (610003)", "High", "24", "18 → 22 weeks",
         "2025-05-17 → 2025-04-19", "2,600 → 3,243"],
        ["Sandori Sesame Oil 320ml (610004)", "Medium → High", "28", "18 → 22 weeks",
         "2025-06-14 → 2025-05-17", "2,600"],
        [f"{LOW_ITEM} (610005)", "Low", "50", "18 → 22 weeks", "2025-11-15 → 2025-10-18", "2,340"],
    ]


def test_without_a_change_the_reports_table_gives_the_calculated_figures(group, case):
    unchanged = documents.render_analysis_report(group["supplier"], group["snapshot_date"], group["items"], {},
                                                 case["history"], None, [], "a-run")
    rows = table(unchanged, "| Item | Risk |")
    assert rows[0][1:] == ["Critical", "10", "18 weeks", "2025-04-06<br>(overdue)<br>8.1-week gap", "1,300"]
    assert rows[2][1:] == ["High", "24", "18 weeks", "2025-05-17", "2,600"]
    assert "→" not in str(rows)


def test_an_items_details_are_its_own(report):
    details = section(report, "Item Details").split("### ")[1:]
    assert [plain(part.splitlines()[0]).split(" — ")[0] for part in details] == [
        "Sandori Pork Dumpling 1kg (610001)", "Sandori Gochujang 1kg (610002)", "Sandori Seasoned Seaweed 40g (610003)",
        "Sandori Sesame Oil 320ml (610004)", f"{LOW_ITEM} (610005)"]
    assert table(details[2], "| Measure |") == [
        ["Available stock", "2,400"], ["Weeks to stockout", "24"], ["Lead time", "18 → 22 weeks"],
        ["Order by", "2025-05-17 → 2025-04-19"], ["Deliver by", "2025-09-20"], ["Suggested quantity", "2,600 → 3,243"]]


def test_the_findings_a_question_or_an_action_cites_are_those_it_was_written_on(report, analysis):
    """The model numbers its findings its own way; the report numbers them again, as F1, F2, …"""
    analysis_text = {f["id"]: f["text"] for f in analysis["findings"]}
    shown = dict(re.findall(r"^(F\d+)\. (.*)$", plain(report), re.M))
    for heading, field, entries in (("Critical Questions", "question", analysis["critical_questions"]),
                                    ("Recommended Actions", "action", analysis["recommended_actions"])):
        lines = section(report, heading).splitlines()
        for entry in entries:
            line = next(line for line in lines if entry[field] in plain(line))
            labels = re.search(r"\[([F\d, ]+)\]$", line).group(1).split(", ")
            assert len(labels) == len(entry["findings"])
            for label, finding in zip(labels, entry["findings"]):
                assert analysis_text[finding][-60:] in plain(shown[label])


def test_findings_numbered_out_of_order_keep_their_citations(group, case, analysis):
    """The same, with the model's numbers and its order of writing turned round."""
    turned = {f["id"]: 10 * (9 - f["id"]) for f in analysis["findings"]}
    for f in analysis["findings"]:
        f["id"] = turned[f["id"]]
    analysis["findings"].reverse()
    for field in ("critical_questions", "recommended_actions", "lead_time_changes", "quantity_changes"):
        for entry in analysis[field]:
            entry["findings"] = [turned[i] for i in entry["findings"]]
    analysis["supplier_lead_time"]["findings"] = [turned[i] for i in analysis["supplier_lead_time"]["findings"]]
    again = documents.render_analysis_report(group["supplier"], group["snapshot_date"], group["items"], analysis,
                                             case["history"], None, [], "a-run")
    test_the_findings_a_question_or_an_action_cites_are_those_it_was_written_on(again, analysis)


def test_a_question_stands_under_whom_it_is_for(report, analysis):
    supplier, internal = section(report, "Critical Questions").split("### Check internally")
    assert supplier.strip().startswith("### Ask Sandori Foods")
    for question in analysis["critical_questions"]:
        assert question["question"] in (supplier if question["ask"] == "supplier" else internal)


def test_what_each_line_is_about_stands_out_at_its_start(report, request_draft, email):
    label = lambda text: f"[[blue]]**{text}**[[/blue]]"  # noqa: E731
    assert f"{label('Snapshot date:')} 2025-04-05" in report and f"{label('Report date:')} 2025-04-06" in report
    assert "**Sandori Pork Dumpling 1kg** and **Sandori Gochujang 1kg**" in section(report, "Summary")
    for line in section(report, "Findings").splitlines():
        assert not line or line.startswith("### ") or re.match(r"\[\[blue\]\]\*\*F\d+\. [^*]+\*\*\[\[/blue\]\] — ", line)
    assert label("1.") in section(report, "Critical Questions") and label("1.") in section(report, "Recommended Actions")
    assert f"{label('3. Sandori Seasoned Seaweed 40g quantity')} ==2,600 → 3,243==" in section(report, "Proposals")
    for name in ("Request date:", "Requested by:", "Analysis reference:"):
        assert f"{label(name)} " in request_draft
    assert "[[blue]]" not in email


def test_a_name_that_begins_with_another_is_bold_as_a_whole():
    items = [{"item_name": "Green Tea"}, {"item_name": "Green Tea 40g"}]
    assert documents._bold_names("Order Green Tea 40g, then Green Tea.", items) == "Order **Green Tea 40g**, then **Green Tea**."


def test_the_reports_documents_are_numbered_as_the_model_was_given_them(report, case):
    assert [row[:3] for row in table(report, "| # | File |")] == [
        ["1", "sandori_lead_time_notice_2025-03.docx", "2025-03-12"],
        ["2", "sandori_customs_hold_2024-11.docx", "2024-12-02"],
        ["3", "sandori_seaweed_new_listings_2025-03.docx", "2025-03-20"]]


# ----------------------------------------------------------------------------- the purchase request

def test_the_requests_table_holds_the_items_due_with_their_figures_after_the_changes(request_draft):
    assert table(request_draft, "| Item | Code |") == [
        ["Sandori Pork Dumpling 1kg", "610001", "Critical", "10", "18 → 22 weeks", "1,300",
         "2025-04-06<br>(overdue)<br>12.1-week gap", "2025-06-14"],
        ["Sandori Gochujang 1kg", "610002", "High → Critical", "20", "18 → 22 weeks", "2,600",
         "2025-04-19 → 2025-04-06<br>(overdue)<br>2.1-week gap", "2025-08-23"],
        ["Sandori Seasoned Seaweed 40g", "610003", "High", "24", "18 → 22 weeks", "2,600 → 3,243",
         "2025-05-17 → 2025-04-19", "2025-09-20"],
        ["Sandori Sesame Oil 320ml", "610004", "Medium → High", "28", "18 → 22 weeks", "2,600",
         "2025-06-14 → 2025-05-17", "2025-10-18"],
    ]


def test_each_document_number_leads_to_the_document_the_agent_cited(group, case, analysis):
    """Numbered again in the order of citing: the agent's documents 3 and 1 are the request's 1 and 2."""
    approval = {"purpose": "Approval is requested.",
                "justification": "Two chains listed the seaweed [3]. The packaging line is being refitted [1]."}
    markdown, problems = documents.render_purchase_request(
        group["supplier"], group["snapshot_date"], group["items"], analysis, case["history"], approval, "a-run", legacy_citations=True)
    assert problems == []
    assert "listed the seaweed [1]." in markdown and "being refitted [2]." in markdown
    assert [row[:2] for row in table(markdown, "| # | File |")] == [
        ["1", "sandori_seaweed_new_listings_2025-03.docx"], ["2", "sandori_lead_time_notice_2025-03.docx"]]


# ----------------------------------------------------------------------------- the supplier email

def test_the_emails_item_lines_give_the_quantity_after_the_change_and_the_delivery_date(email):
    assert re.findall(r"^- (.+?) *\n  (.+)$", plain(email), re.M) == [
        ("Sandori Pork Dumpling 1kg", "Purchase quantity: 1,300; requested delivery date: 2025-06-14"),
        ("Sandori Gochujang 1kg", "Purchase quantity: 2,600; requested delivery date: 2025-08-23"),
        ("Sandori Seasoned Seaweed 40g", "Purchase quantity: 3,243; requested delivery date: 2025-09-20"),
        ("Sandori Sesame Oil 320ml", "Purchase quantity: 2,600; requested delivery date: 2025-10-18"),
    ]


def test_the_emails_parts_stand_in_order_around_the_agents_requests(email, record):
    requests = documents.email_parts(record["outputs"]["email_text"])[0]["requests"]
    parts = ["Dear Sandori Foods Team,", documents.EMAIL_PURPOSE, "- **Sandori Pork Dumpling 1kg**", requests,
             documents.EMAIL_CLOSING, "Best regards,"]
    places = [email.index(part) for part in parts]
    assert places == sorted(places)


def test_an_item_that_is_not_due_is_in_neither_the_requests_table_nor_the_email(request_draft, email):
    assert LOW_ITEM not in str(table(request_draft, "| Item | Code |")) and LOW_ITEM not in email


# ----------------------------------------------------------------------------- the note to the buyer

def test_every_check_of_the_judge_has_words_for_the_buyer_when_it_was_not_answered():
    """The note names what could not be checked, so the buyer knows what to review."""
    from services.quality_checks import CHECK_NAMES, SEVERITY
    by_judge = [c for c in SEVERITY if c not in documents._PLAIN_CODE]
    assert {c for c in CHECK_NAMES if c.startswith("J")} <= set(by_judge)
    assert [c for c in by_judge if c not in documents._PLAIN_AREA] == []


def test_incomplete_review_is_not_a_confirmed_draft_error():
    checks = {cid: {"severity": "blocking", "pass": None, "detail": "private diagnostic"}
              for cid in ("J4", "P1a")}
    note = "\n".join(documents.check_note_lines([{"checks": checks}]))
    assert "Manual review required" in note and "Must be corrected" not in note
    assert "private diagnostic" not in note
    assert all(documents._PLAIN_AREA[cid] in note for cid in checks)
