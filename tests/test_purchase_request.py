"""
The purchase request's Justification (services/documents.py). The approval agent writes it as one
block of two to four sentences, one reason to a sentence; the document sets each sentence as a
paragraph of its own, so that the approvers read the reasons one at a time.
"""
import io

from docx import Document

from services import documents
from services.documents import _sentence_paragraphs
from utils.docx_utils import markdown_to_docx_bytes


def justification_of(markdown: str) -> list[str]:
    """The paragraphs under the Justification heading."""
    section = markdown.split("## Justification\n", 1)[1].split("\n## ", 1)[0]
    return [paragraph for paragraph in section.strip().split("\n\n")]


def purchase_request(group, case, analysis, approval) -> str:
    markdown, problems = documents.render_purchase_request(
        group["supplier"], group["snapshot_date"], group["items"], analysis, case["history"], approval, "a-run")
    assert problems == []
    return markdown


def test_each_sentence_of_the_justification_is_a_paragraph_of_its_own(group, case, analysis, record):
    approval = record["outputs"]["approval"]
    paragraphs = justification_of(purchase_request(group, case, analysis, approval))
    assert [paragraph.split()[:3] for paragraph in paragraphs] == [
        ["Sandori", "Foods", "announced"],          # the longer lead time and the order dates it moves
        ["Sandori", "Pork", "Dumpling"],            # the two items already overdue, and cover for the gap
        ["The", "proposed", "increase"],            # the larger Seaweed quantity and what it depends on
        ["Supplier", "delivery", "commitments"],    # what the supplier is asked to commit to
    ]
    assert all(paragraph.endswith(("].", ".")) for paragraph in paragraphs)
    # nothing is added, dropped or reworded: the text is the agent's, with its document numbers put in order
    (_, numbered), _, _ = documents.renumber_citations([approval["purpose"], approval["justification"]], len(case["history"]))
    assert " ".join(paragraphs) == numbered.strip()


def test_the_paragraphs_are_separate_paragraphs_in_the_word_file(group, case, analysis, record):
    markdown = purchase_request(group, case, analysis, record["outputs"]["approval"])
    in_word = [paragraph.text for paragraph in Document(io.BytesIO(markdown_to_docx_bytes(markdown))).paragraphs]
    assert all(paragraph in in_word for paragraph in justification_of(markdown))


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
    assert justification_of(purchase_request(group, case, analysis, {"purpose": "Approval is requested."})) == ["(not written)"]


def test_the_items_requested_come_before_the_purpose_and_the_justification(group, case, analysis, record):
    markdown = purchase_request(group, case, analysis, record["outputs"]["approval"])
    assert [line for line in markdown.splitlines() if line.startswith("#")] == [
        "# Purchase Request — Sandori Foods",
        "## Items Requested (snapshot 2025-04-05)",     # what is asked for, with its notes on overdue items
        "## Purpose",
        "## Justification",
        "## Supporting Documents",                     # the documents the Justification cites
        "## Approval",
    ]
    table, purpose = markdown.index("| Sandori Pork Dumpling 1kg |"), markdown.index("## Purpose")
    assert table < markdown.index("Unit price and total") < purpose
