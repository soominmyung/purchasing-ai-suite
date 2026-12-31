"""
The purchase request's Justification (services/documents.py). The approval agent writes it as a list
of entries, one matter to an entry, each a heading and its text (prompts/approval_request.md); the
document shows each entry as a bullet that begins with its heading in bold, so that the approvers
read the matters one at a time. A Justification written as one string is set one sentence to a
paragraph.
"""
import copy
import io

import pytest

from docx import Document

from services import documents
from services.documents import _sentence_paragraphs
from utils.docx_utils import markdown_to_docx_bytes

# The agent's documents 3 (the seaweed listings) and 1 (the lead-time notice), cited in that order
APPROVAL = {"purpose": "Approval is requested.", "justification": [
    {"heading": "Seaweed quantity",
     "text": "Two chains listed Sandori Seasoned Seaweed 40g [3], and the larger quantity rests on UK Sales confirming it."},
    {"heading": "Revised lead time",
     "text": "Sandori Foods extended its lead time by four weeks during a packaging-line refit [1]."},
]}


def justification_of(markdown: str) -> list[str]:
    """The paragraphs under the Justification heading."""
    section = markdown.split("## Justification\n", 1)[1].split("\n## ", 1)[0]
    return [paragraph for paragraph in section.strip().split("\n\n")]


def purchase_request(group, case, analysis, approval) -> str:
    markdown, problems = documents.render_purchase_request(
        group["supplier"], group["snapshot_date"], group["items"], analysis, case["history"], approval, "a-run", legacy_citations=True)
    assert problems == []
    return markdown


def test_each_entry_is_a_bullet_that_begins_with_its_heading(group, case, analysis):
    """Nothing is added, dropped or reworded: the text is the agent's, its document numbers put in order."""
    assert justification_of(purchase_request(group, case, analysis, APPROVAL)) == [
        "- **Seaweed quantity:** Two chains listed Sandori Seasoned Seaweed 40g [1], and the larger quantity rests "
        "on UK Sales confirming it.",
        "- **Revised lead time:** Sandori Foods extended its lead time by four weeks during a packaging-line refit [2].",
    ]


def test_the_entries_are_bullets_in_the_word_file_with_their_headings_in_bold(group, case, analysis):
    markdown = purchase_request(group, case, analysis, APPROVAL)
    bullets = [p for p in Document(io.BytesIO(markdown_to_docx_bytes(markdown))).paragraphs if p.style.name == "List Bullet"]
    assert [p.text.split(":")[0] for p in bullets] == ["Seaweed quantity", "Revised lead time"]
    assert all(p.runs[0].bold and p.runs[0].text.endswith(":") and not p.runs[-1].bold for p in bullets)


def test_an_entry_is_one_line_with_no_marks_of_its_own(group, case, analysis):
    """The bullet and the heading's colon are the document's; an entry written as plain text has no heading."""
    approval = {"purpose": "Approval is requested.", "justification": [
        {"heading": "Revised lead time:", "text": "- Sandori Foods extended its lead time\nby four weeks."},
        "A matter written without a heading.",
        {"heading": "", "text": ""},
    ]}
    assert justification_of(purchase_request(group, case, analysis, approval)) == [
        "- **Revised lead time:** Sandori Foods extended its lead time by four weeks.",
        "- A matter written without a heading.",
    ]


def test_a_justification_written_as_one_string_is_a_paragraph_to_a_sentence(group, case, analysis):
    approval = {"purpose": "Approval is requested.",
                "justification": "Two chains listed the seaweed [3]. The packaging line is being refitted [1]."}
    assert justification_of(purchase_request(group, case, analysis, approval)) == [
        "Two chains listed the seaweed [1].", "The packaging line is being refitted [2]."]


def test_the_purpose_stays_one_paragraph(group, case, analysis, record):
    approval = record["outputs"]["approval"]
    markdown = purchase_request(group, case, analysis, approval)
    assert markdown.split("## Purpose\n\n", 1)[1].split("\n\n", 1)[0] == approval["purpose"].strip()


def test_a_sentence_that_ends_with_a_citation_or_an_item_name_ends_its_paragraph():
    text = ("The supplier announced a four-week extension during a refit [1]. Sandori Gochujang 1kg has "
            "20 weeks to stockout. Approval is requested for 2,600 units of Sandori Sesame Oil 320ml. "
            "Is the quantity confirmed? Sales has asked for it.")
    assert _sentence_paragraphs(text).split("\n\n") == [
        "The supplier announced a four-week extension during a refit [1].",
        "Sandori Gochujang 1kg has 20 weeks to stockout.",
        "Approval is requested for 2,600 units of Sandori Sesame Oil 320ml.",
        "Is the quantity confirmed?",
        "Sales has asked for it.",
    ]


def test_a_full_stop_after_a_short_form_does_not_start_a_paragraph():
    text = ("Sandori Foods Co. Ltd. announced a longer lead time for U.K. Sales orders, e.g. Gochujang. "
            "The order date moves to 5 April 2025.")
    assert _sentence_paragraphs(text).split("\n\n") == [
        "Sandori Foods Co. Ltd. announced a longer lead time for U.K. Sales orders, e.g. Gochujang.",
        "The order date moves to 5 April 2025.",
    ]


def test_a_figure_with_a_decimal_point_or_a_date_is_not_a_sentence_end():
    text = "Weekly sales rose from 3.5 to 4.2 cases by 5 April 2025; the order is due by 19 April 2025."
    assert _sentence_paragraphs(text) == text


def test_a_justification_that_was_not_written_is_marked(group, case, analysis):
    assert _sentence_paragraphs("") == ""
    for approval in ({"purpose": "Approval is requested."}, {"purpose": "Approval is requested.", "justification": []}):
        assert justification_of(purchase_request(group, case, analysis, approval)) == ["(not written)"]


def test_the_items_requested_come_before_the_purpose_and_the_justification(group, case, analysis, record):
    markdown, problems = documents.render_purchase_request(
        group["supplier"], group["snapshot_date"], group["items"], analysis, case["history"],
        record["outputs"]["approval"], "a-run")
    assert problems == []
    assert [line for line in markdown.splitlines() if line.startswith("#")] == [
        "# Purchase Request — Sandori Foods",
        "## Items Requested",     # what is asked for, with its notes on overdue items
        "## Purpose",
        "## Justification",
        "## Supporting Documents",                     # the documents the Justification cites
        "## Approval",
    ]
    assert "inventory snapshot dated 2025-04-05" in markdown
    table, purpose = markdown.index("| Sandori Pork Dumpling 1kg |"), markdown.index("## Purpose")
    assert table < markdown.index("Unit price and total") < purpose


def request_data(group, case, analysis):
    return documents.approval_input(group["supplier"], group["items"], analysis, case["history"], group["snapshot_date"])


def test_document_links_preserve_related_items_without_exposing_analysis_ids(group, case, analysis):
    for i, text in ((90, "Related product."), (91, "Unrelated product."), (92, "Another related fact.")):
        analysis["findings"].append({"id": i, "items": ["610005"], "text": text, "basis": {"documents": [2]}})
    analysis["recommended_actions"].append({"items": ["610001", "610005"], "action": "Review the bundle.",
                                            "findings": [90, 92]})
    payload = request_data(group, case, analysis)
    assert payload["actions"][-1]["source_document_ids"] == [2]
    assert "Related product." in str(payload) and "Unrelated product." not in str(payload)
    assert payload["snapshot_date"] == group["snapshot_date"]
    assert all("id" not in f for f in payload["findings"])
    assert "finding_ids" not in str(payload)
    assert all(row["source_document_ids"] for row in payload["changes"])
    for it in payload["items"]:
        orig = next(x for x in group["items"] if x["item_code"] == it["item_code"])
        assert it["available_stock"] == orig["available_stock"]


def test_code_numbers_documents_in_first_use_order_and_keeps_the_writer_output(group, case, analysis):
    draft = {"purpose": "Please approve.", "justification": [
        {"heading": "Quantity", "text": "New listings.", "source_document_ids": [3, 3]},
        {"heading": "Schedule", "text": "The refit and listings.", "source_document_ids": [1, 3]},
        {"heading": "Cover", "text": "Stock runs out.", "source_document_ids": []},
        {"heading": "Dates", "text": "See table.", "source_document_ids": []}]}
    saved = copy.deepcopy(draft)
    md, problems = documents.render_purchase_request(
        group["supplier"], group["snapshot_date"], group["items"], analysis, case["history"], draft, "test")
    assert problems == [] and saved == draft
    assert md.count("inventory snapshot dated " + group["snapshot_date"]) == 1
    assert justification_of(md) == ["- **Quantity:** New listings. [1]", "- **Schedule:** The refit and listings. [2, 1]",
                                    "- **Cover:** Stock runs out.", "- **Dates:** See table."]
    assert md.count("sandori_seaweed_new_listings_2025-03.docx") == 1
    assert md.index("sandori_seaweed_new_listings") < md.index("sandori_lead_time_notice")
    word = Document(io.BytesIO(markdown_to_docx_bytes(md)))
    text = "\n".join(p.text for p in word.paragraphs)
    assert text.count("inventory snapshot dated " + group["snapshot_date"]) == 1
    assert "The refit and listings. [2, 1]" in text
    assert "Stock runs out. [" not in text
    assert "source_document_ids" not in text


@pytest.mark.parametrize("field", ["source_document_ids", "finding_ids"])
def test_references_must_be_on_the_individual_entries(field):
    draft = {"purpose": "Approval.", field: [1],
             "justification": [{"heading": "Cover", "text": "Stock runs out.", "source_document_ids": []}]}
    _, problems = documents.request_citations({}, draft)
    assert len(problems) == 1 and "individual" in problems[0]


@pytest.mark.parametrize("edit", [{"source_document_ids": ["F99"]}, {"source_document_ids": "F1"}, {"source_document_ids": [True]}, {"source_document_ids": [0]}, {"source_document_ids": ["1"]}, {"source_document_ids": [99]},
                                   {"source_document_ids": None}, {"source_document_ids": [[]]}, {"text": "See [3]."},
                                   {"heading": "See F2"}, {"text": ""}])
def test_p3_rejects_invalid_references_even_if_the_judge_passes(edit, group, case, analysis, stand_in_judge):
    from services.quality_checks import approval_checks
    payload = request_data(group, case, analysis)
    draft = {"purpose": "Approval.", "justification": [{"heading": "Item", "text": "Fact.", "source_document_ids": [], **edit}]}
    result = approval_checks(payload, draft, [], "mock")
    assert result["failed"] == ["P3"]
    assert "source_document_ids" in stand_in_judge[0]


def test_multiple_sources_and_missing_reference_metadata():
    payload = {"findings": [{"source_document_ids": [3, 2]}, {"source_document_ids": [2, 4]}]}
    draft = {"purpose": "Approval.", "justification": [{"heading": "A", "text": "Reason.", "source_document_ids": [3, 2, 2, 4]}]}
    display, issues = documents.request_citations(payload, draft, 3)
    assert display["justification"][0]["text"] == "Reason. [3, 2]"
    assert issues and "unavailable" in issues[0]
    del draft["justification"][0]["source_document_ids"]
    assert documents.request_citations(payload, draft)[1]
    assert documents.request_citations(payload, {})[1]


@pytest.mark.parametrize("bad", [{"id": "F1"}, {"source_document_ids": None}, None, {"documents": [1]}])
def test_malformed_source_is_not_treated_as_a_stock_finding(bad):
    draft = {"purpose": "Approval.", "justification": [{"heading": "A", "text": "Reason.", "source_document_ids": [1]}]}
    assert documents.request_citations({"findings": [bad]}, draft)[1]


def test_approval_and_rewrite_read_text_blocks(monkeypatch):
    import json
    from langchain_core.messages import AIMessage
    from services import agents

    draft = {"purpose": "Approval.", "justification": [{"heading": "A", "text": "Reason.", "source_document_ids": [1]}]}

    class Client:
        def invoke(self, messages):
            return AIMessage(content=[{"type": "thinking", "thinking": "ignore"},
                                      {"type": "text", "text": json.dumps(draft)}])

    monkeypatch.setattr(agents, "_llm", lambda *args: Client())
    assert agents.run_approval_agent({}) == draft
    assert agents.run_approval_rewrite({}, {}, "Fix.") == draft


def test_stock_only_request_has_no_supporting_document_or_id(group, case, analysis):
    draft = {"purpose": "Approval.", "justification": [{"heading": "Gap", "text": "Cover.", "source_document_ids": []}]}
    text, errors = documents.render_purchase_request(
        group["supplier"], group["snapshot_date"], group["items"], analysis, case["history"], draft, "test")
    assert not errors
    assert "## Supporting Documents" not in text
    assert "- **Gap:** Cover." in text


def test_p3_checks_only_allowed_documents_and_rejects_obsolete_ids():
    payload = {"findings": [{"source_document_ids": [2]}]}
    for ids in [{"source_document_ids": [1]}, {"finding_ids": ["F2"]}, {"source_document_ids": [], "finding_ids": []}]:
        entry = {"heading": "A", "text": "Reason.", **ids}
        assert documents.request_citations(payload, {"purpose": "Approval.", "justification": [entry]}, 2)[1]


def test_approval_judge_boundaries_and_source_validation(group, case, analysis, stand_in_judge):
    from services import quality_checks as q
    payload = request_data(group, case, analysis)
    draft = {"purpose": "Approval.", "justification": [{"heading": "A", "text": "Reason.", "source_document_ids": []}]}
    result = q.approval_checks(payload, draft, [], "mock")
    assert set(result["checks"]) == {"P1a", "P1b", "P1c", "P2", "P3"}
    assert "finding_ids" not in stand_in_judge[0] and "source_document_ids" in stand_in_judge[0]
    assert "qualifiers" in q._P1_TEXT["P1a"] and "units" in q._P1_TEXT["P1b"]
    assert q._P1_TEXT["P1c"] in stand_in_judge[0]


def test_pr_judge_distinguishes_required_and_optional_sources():
    from services import quality_checks as q

    payload = {
        "findings": [{"text": "Supplier expects longer lead times.", "source_document_ids": [1]}],
        "actions": [{"action": "Cover expected sales until delivery.", "source_document_ids": [1]}],
    }
    draft = {"purpose": "Approval.", "justification": [
        {"heading": "Interim supply", "text": "Cover expected sales until delivery.", "source_document_ids": [1]},
    ]}
    prompt = q.approval_judge_prompt(payload, draft)
    rule = prompt.split("- P1c: ", 1)[1].split("\n", 1)[0]
    assert "Check each Justification entry independently" in rule
    assert "Require citations only for document-derived facts and reasons explicitly stated in the entry" in rule
    assert "once per entry" in rule
    assert "cover expected sales does not itself report a forecast" in rule
    assert "Accept other relevant supporting documents" in rule
    assert "A document linked to an action or change is not automatically required" in rule
    assert "need not prescribe the action" in rule
    assert "missing required sources and unrelated documents" in rule


def test_writer_and_judge_share_approval_scope():
    from services import prompts, quality_checks as q

    scope = prompts.APPROVAL_SCOPE
    assert prompts.APPROVAL_AGENT_SYSTEM.count(scope) == 1
    assert q.judge_prompt_texts()["approval_judge_background"].count(scope) == 1
    assert "even when they involve another product" in scope
    assert "add cost, change how these items are sourced" in scope
    assert "require checks before" in scope and "or during order placement" in scope
    assert "only the parts affecting this purchase" in scope
    assert "Omit independent orders and routine follow-up" in scope
    assert "reasons for any changes" not in scope
    assert "WRITING RULES" not in scope and "Return ONLY this JSON" not in scope
    with pytest.raises(ValueError):
        prompts._shared_section(scope, "APPROVAL SCOPE", "WRITING RULES")


def test_pr_judge_checks_stated_actions_and_approval_conditions():
    from services import quality_checks as q
    from services.prompts import APPROVAL_SCOPE

    payload = {
        "items": [{"item_code": "A", "item_name": "Noodles"}],
        "changes": [{"what": "quantity", "reason": "Higher forecast sales."}],
        "actions": [{"items": ["A", "B"], "action": "Confirm A now and B before its separate order."}],
        "findings": [{"text": "Extra noodles require a linked purchase of tea."}],
    }
    prompt = q.approval_judge_prompt(payload, {"purpose": "Approve A.", "justification": []})
    assert prompt.count(APPROVAL_SCOPE) == 1
    assert prompt.index(APPROVAL_SCOPE) < prompt.index("INPUT GIVEN TO THE WRITER")
    rule = prompt.split("- P1a: ", 1)[1].split("\n- P1b:", 1)[0]
    assert "Review findings, changes and actions for missing purchase conditions" in rule
    assert "Flag an omitted action only if APPROVAL SCOPE requires it" in rule
    assert "unsupported fact, action" in rule
    assert "the actions described are supported by the input" in rule
    assert "Higher forecast sales." in prompt
    assert "Confirm A now and B" in prompt and "linked purchase of tea" in prompt


def test_overdue_deadline_is_shown_once_without_requiring_restatement(group, case, analysis):
    from services import quality_checks as q
    from services.prompts import APPROVAL_AGENT_SYSTEM

    payload = request_data(group, case, analysis)
    item = next(it for it in payload["items"] if it["item_code"] == "610001")
    assert item["order_by"] == case["run_date"] and item["order_by_timing"] == "overdue"
    draft = {"purpose": "Place the order now.", "justification": []}
    markdown, _ = documents.render_purchase_request(
        group["supplier"], group["snapshot_date"], group["items"], analysis, case["history"], draft, "test")
    assert markdown.count("should have been ordered by 2025-01-11") == 1
    prompt = q.approval_judge_prompt(payload, draft)
    assert "order_by means order now" in APPROVAL_AGENT_SYSTEM and "order_by means order now" in prompt
    assert "Today is planning_date if given, otherwise snapshot_date" in prompt
    assert "No restatement is required" in prompt
    assert "missed deadline as today or still ahead" in prompt
