"""
Tables in the Word files (utils/docx_utils.py): as wide as the text, each column's width following
what it holds, so that a column of short values does not take room from a column of sentences, and
no date is split across two lines.
"""
import io

import pytest
from docx import Document
from docx.shared import Mm, Pt

from utils import docx_utils
from utils.docx_utils import (CELL_PADDING_PT, SIGNING_ROW_HEIGHT, _column_widths, _text_width, _to_fill_in,
                              markdown_to_docx_bytes)

TEXT_WIDTH_PT = 170 / 25.4 * 72  # A4 less the two 20 mm side margins

CHECKS = [
    ["Check", "Severity", "Result", "Reason"],
    ["Output format (C1)", "blocking", "Pass", "all required fields present"],
    ["History not distorted (J1b)", "blocking", "Pass",
     "Finding 1 says lead times 'four weeks longer' and 'expected to last until the end of 2025', matching "
     "document 1. Finding 2 says 'held for three weeks' and 'updated its export paperwork checks', matching "
     "document 2. Finding 3 says 'forecasts weekly UK sales 25% above the current level', matching document 3."],
    ["Summary within about 100 words (C8)", "warning", "Pass", "82 words"],
]
ITEMS = [
    ["Item", "Code", "Risk", "Weeks to stockout", "Lead time", "Quantity", "Order by", "Deliver by"],
    ["Sandori Gochujang 1kg", "610002", "==High → [[red]]**Critical**[[/red]]==", "20", "==18 → 22 weeks==", "2,600",
     "==2025-04-19 → 2025-04-05==\n[[red]](overdue)\n2-week gap[[/red]]", "2025-08-23"],
    ["Sandori Seasoned Seaweed 40g", "610003", "High", "24", "==18 → 22 weeks==", "==2,600 → 3,250==",
     "==2025-05-17 → 2025-04-19==", "2025-09-20"],
]
APPROVAL = [
    ["Role", "Name", "Signature", "Date"],
    ["Purchasing Manager", "", "", ""],
    ["Operations Director", "", "", ""],
    ["Finance Officer", "", "", ""],
]


def as_markdown(rows):
    lines = ["| " + " | ".join(row) + " |" for row in rows]
    lines = [line.replace("\n", "<br>") for line in lines]  # a line break inside a cell
    return "\n".join([lines[0], "| " + " | ".join("---" for _ in rows[0]) + " |", *lines[1:]]) + "\n"


def table_of(rows):
    return Document(io.BytesIO(markdown_to_docx_bytes(as_markdown(rows)))).tables[0]


def test_the_page_is_a4_with_20_mm_side_margins():
    section = Document(io.BytesIO(markdown_to_docx_bytes("# Title\n"))).sections[0]
    close = lambda length, mm: length == pytest.approx(Mm(mm), abs=Mm(0.05))  # Word stores twentieths of a point
    assert close(section.page_width, 210) and close(section.page_height, 297)
    assert close(section.left_margin, 20) and close(section.right_margin, 20)


@pytest.mark.parametrize("rows", [CHECKS, ITEMS, APPROVAL])
def test_a_table_is_as_wide_as_the_text(rows):
    assert sum(_column_widths(rows, TEXT_WIDTH_PT)) == pytest.approx(TEXT_WIDTH_PT)
    table = table_of(rows)
    assert sum(cell.width for cell in table.rows[0].cells) == pytest.approx(Mm(170), abs=Mm(0.2))
    # every row carries the same widths
    assert all([c.width for c in row.cells] == [c.width for c in table.rows[0].cells] for row in table.rows)


def test_the_column_of_sentences_gets_the_room_the_short_columns_do_not_need():
    check, severity, result, reason = _column_widths(CHECKS, TEXT_WIDTH_PT)
    assert reason > TEXT_WIDTH_PT / 2
    assert reason > check > severity > result
    # "blocking" and "Pass" sit on one line, with little to spare
    assert _text_width("blocking") + 2 * CELL_PADDING_PT <= severity < 60
    assert _text_width("Result", bold=True) + 2 * CELL_PADDING_PT <= result < 50


def test_a_date_is_never_given_less_than_its_width():
    widths = _column_widths(ITEMS, TEXT_WIDTH_PT)
    date = _text_width("2025-08-23") + 2 * CELL_PADDING_PT
    assert widths[7] >= date                                                   # Deliver by
    assert widths[6] >= _text_width("2025-04-19 →") + 2 * CELL_PADDING_PT       # Order by: each side of a change
    assert widths[1] >= _text_width("610002") + 2 * CELL_PADDING_PT            # Code


def test_a_change_that_does_not_fit_on_one_line_breaks_after_its_arrow():
    table = table_of(ITEMS)
    order_by = table.rows[1].cells[6]
    assert order_by.text == "2025-04-19 →\n2025-04-05\n(overdue)\n2-week gap"
    assert "w:br" in order_by._tc.xml
    assert table.rows[1].cells[7].text == "2025-08-23"  # a single date is left alone
    # with only two columns the same change has room, and stays on one line
    assert table_of([["Item", "Order by"], ITEMS[1][::6]]).rows[1].cells[1].text == (
        "2025-04-19 → 2025-04-05\n(overdue)\n2-week gap")


def test_the_lines_of_a_cell_are_measured_one_by_one():
    cell = "2025-04-19 → 2025-04-05\n(overdue)\n2-week gap"
    assert _text_width(cell) == _text_width("2025-04-19 → 2025-04-05")
    assert docx_utils._unbroken(cell) == ["2025-04-19 →", "2025-04-05", "(overdue)", "2-week", "gap"]


def test_a_line_break_in_a_cell_becomes_a_space_outside_word():
    row = "| ==2025-04-05==<br>[[red]](overdue)<br>12-week gap[[/red]] |"
    assert docx_utils.markdown_for_web(row) == "| **2025-04-05** (overdue) 12-week gap |"
    assert "2025-04-05 [red] (overdue) 12-week gap" in docx_utils.markdown_to_text_bytes(row).decode("utf-8-sig")


def test_a_sentence_with_an_arrow_in_it_is_not_treated_as_a_change():
    sentence = "The lead time moves 18 → 22 weeks for all five items, which the proposal's reason states in full."
    rows = [["Check", "Reason"], ["Proposed changes (C5)", sentence]]
    assert not docx_utils._is_change(sentence)
    assert table_of(rows).rows[1].cells[1].text == sentence
    assert _column_widths(rows, TEXT_WIDTH_PT)[1] < TEXT_WIDTH_PT


def test_more_columns_than_the_page_holds_still_add_up_to_the_text_width():
    rows = [[f"Supercalifragilistic{n}" for n in range(12)], [str(n) for n in range(12)]]
    widths = _column_widths(rows, TEXT_WIDTH_PT)
    assert sum(widths) == pytest.approx(TEXT_WIDTH_PT) and min(widths) > 0


def test_korean_text_is_counted_as_full_width():
    assert _text_width("한바다식품") > _text_width("Sandori")
    widths = _column_widths([["품목", "수량"], ["산도리 고추장 1kg", "2,600"]], TEXT_WIDTH_PT)
    assert widths[0] > widths[1]


def test_inline_marks_do_not_count_towards_a_cells_width():
    assert _text_width("==2,600 → 3,250==") == _text_width("2,600 → 3,250")
    assert _text_width("[[red]]*overdue*[[/red]]") == _text_width("overdue")


def test_blank_lines_at_the_end_add_no_paragraph():
    assert len(Document(io.BytesIO(markdown_to_docx_bytes("One line.\n\n\n"))).paragraphs) == 1


def test_a_table_that_ends_the_document_cannot_leave_an_empty_page_after_it():
    document = Document(io.BytesIO(markdown_to_docx_bytes("# Title\n\n" + as_markdown(CHECKS) + "\n")))
    *_, table, closing, section = document.element.body
    assert table.tag.endswith("}tbl") and closing.tag.endswith("}p") and section.tag.endswith("}sectPr")
    # the one paragraph Word keeps after the table: empty, a point high, with no space around it
    last = document.paragraphs[-1]
    assert last.text == "" and last.paragraph_format.line_spacing == Pt(1)
    assert last.paragraph_format.space_before == 0 and last.paragraph_format.space_after == 0
    # a table in the middle of a document keeps an ordinary line after it
    middle = Document(io.BytesIO(markdown_to_docx_bytes(as_markdown(CHECKS) + "\nText after the table.\n")))
    assert all(paragraph.paragraph_format.line_spacing is None for paragraph in middle.paragraphs)


def test_a_table_with_only_its_first_column_written_is_one_to_fill_in_by_hand():
    assert _to_fill_in(APPROVAL)
    assert not _to_fill_in(CHECKS) and not _to_fill_in(ITEMS)
    assert not _to_fill_in(APPROVAL[:1])                                        # a header alone
    assert not _to_fill_in(APPROVAL[:2] + [["Finance Officer", "", "", "2025-04-06"]])  # one date already given


def test_the_rows_of_the_approval_block_are_high_enough_to_sign_in():
    table = table_of(APPROVAL)
    assert table.rows[0].height is None                                         # the header keeps its own height
    assert all(row.height == pytest.approx(SIGNING_ROW_HEIGHT, abs=Mm(0.05)) for row in table.rows[1:])
    assert all("w:hRule" not in row._tr.xml or 'w:hRule="atLeast"' in row._tr.xml for row in table.rows[1:])
    assert all('w:vAlign w:val="center"' in cell._tc.xml for row in table.rows for cell in row.cells)
    # a table of values keeps the height of its text
    assert all(row.height is None for row in table_of(CHECKS).rows)


def test_the_room_in_the_approval_block_goes_to_the_columns_that_are_written_in():
    role, name, signature, date = _column_widths(APPROVAL, TEXT_WIDTH_PT)
    # the roles get the width of the longest of them and no more
    assert role == pytest.approx(max(_text_width(row[0]) for row in APPROVAL[1:]) + 2 * CELL_PADDING_PT, abs=0.1)
    assert min(name, signature, date) > role
    assert signature > name                                                     # by its longer heading


def test_the_approval_block_stays_on_one_page_with_its_heading():
    document = Document(io.BytesIO(markdown_to_docx_bytes("Text.\n\n## Approval\n\n" + as_markdown(APPROVAL))))
    table = document.tables[0]
    kept = [[cell.paragraphs[0].paragraph_format.keep_with_next for cell in row.cells] for row in table.rows]
    assert kept == [[True] * 4] * 3 + [[False] * 4]                             # every row but the last
    heading, blank = document.paragraphs[2], document.paragraphs[3]
    assert heading.style.paragraph_format.keep_with_next and blank.text == ""
    assert blank.paragraph_format.keep_with_next                                # the empty line under the heading
    assert document.paragraphs[1].paragraph_format.keep_with_next is None       # an empty line under text is free


DOCS = [
    ["#", "File", "Date", "About"],
    ["1", "2026-08-24_production_stop_notice.txt", "2026-08-24", "Eunbitgol Foods (supplier-wide)"],
    ["2", "2026-08-13_galbi_marinade_500g_and_cinnamon_ginger_punch_500ml_12_pack_call_notes.txt", "2026-08-13",
     "Eunbitgol Foods — Eunbitgol Galbi Marinade 500g, Eunbitgol Cinnamon Ginger Punch 500ml 12-pack"],
]


def test_the_documents_table_is_the_one_the_documents_are_listed_in():
    from services import documents
    header = documents._docs_table([])[0]
    assert [cell.strip() for cell in header.strip("|").split("|")] == docx_utils.DOCS_TABLE_HEADER


def test_in_the_documents_table_a_long_file_name_takes_no_room_from_the_date_or_about():
    number, name, date, about = (cell.width.pt for cell in table_of(DOCS).rows[1].cells)
    assert date - 2 * CELL_PADDING_PT > _text_width("2026-08-13") - 0.1  # the date on one line (Word keeps twentieths of a point)
    assert about == pytest.approx(docx_utils.DOCS_ABOUT_WIDTH / Pt(1), abs=0.1)
    assert number + name + date + about == pytest.approx(TEXT_WIDTH_PT, abs=0.5)
    assert name - 2 * CELL_PADDING_PT < _text_width(DOCS[2][1])  # the longest name runs onto a second line


@pytest.mark.parametrize("sum_", ["2600 * (1 + 0.25 * 180/182) gives 3243", "2600*(1+0.25*180/182) gives 3243"])
def test_a_multiplication_sign_is_kept_and_sets_nothing_in_italics(sum_):
    runs = Document(io.BytesIO(markdown_to_docx_bytes(f"{sum_}, *as proposed*"))).paragraphs[0].runs
    assert "".join(r.text for r in runs) == f"{sum_}, as proposed"
    assert [r.text for r in runs if r.italic] == ["as proposed"]
    assert f"{sum_}, as proposed" in docx_utils.markdown_to_text_bytes(f"{sum_}, *as proposed*").decode("utf-8-sig")


def test_a_blue_label_is_bold_and_blue_in_word_and_bold_on_the_web():
    line = "[[blue]]**F1. Supplier**[[/blue]] — said so"
    runs = [r for r in Document(io.BytesIO(markdown_to_docx_bytes(line))).paragraphs[0].runs if r.text]
    assert [(r.text, bool(r.bold), r.font.color.rgb) for r in runs] == [
        ("F1. Supplier", True, docx_utils.BLUE), (" — said so", False, None)]
    assert docx_utils.markdown_for_web(line) == "**F1. Supplier** — said so"
    assert "F1. Supplier — said so" in docx_utils.markdown_to_text_bytes(line).decode("utf-8-sig")


def test_a_bullet_that_goes_on_below_stays_one_bullet():
    bullets = "- **Seaweed 40g**  \n  Purchase quantity: 3,243\n- **Sesame Oil**  \n  Purchase quantity: 2,600\n"
    paragraphs = Document(io.BytesIO(markdown_to_docx_bytes(bullets))).paragraphs
    assert [(p.style.name, p.text) for p in paragraphs] == [
        ("List Bullet", "Seaweed 40g\nPurchase quantity: 3,243"), ("List Bullet", "Sesame Oil\nPurchase quantity: 2,600")]
