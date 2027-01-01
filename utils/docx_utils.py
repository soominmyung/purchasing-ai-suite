"""
Save markdown/plain text to Word (.docx).
Output folders: output/analysis, output/pr, output/email_draft, output/evaluation, output/not_completed.
Markdown pipe tables (| a | b |) are converted to real Word tables, as wide as the text, each
column's width following what it holds.
markdown_to_docx_bytes() builds .docx in memory (no disk) for stream/base64 download.
"""
import io
import re
from pathlib import Path

from docx import Document
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT, WD_ROW_HEIGHT_RULE
from docx.enum.text import WD_COLOR_INDEX
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Mm, Pt, RGBColor

OUTPUT_ROOT = Path(__file__).resolve().parent.parent / "output"
ANALYSIS_DIR = OUTPUT_ROOT / "analysis"
PR_DIR = OUTPUT_ROOT / "pr"
EMAIL_DRAFT_DIR = OUTPUT_ROOT / "email_draft"
EVALUATION_DIR = OUTPUT_ROOT / "evaluation"
NOT_COMPLETED_DIR = OUTPUT_ROOT / "not_completed"
# The kinds of document and the folder each is saved in. The kind is also the file name's prefix.
OUTPUT_DIRS = {"analysis": ANALYSIS_DIR, "pr": PR_DIR, "email_draft": EMAIL_DRAFT_DIR,
               "evaluation": EVALUATION_DIR, "not_completed": NOT_COMPLETED_DIR}


def _ensure_dirs() -> None:
    for directory in OUTPUT_DIRS.values():
        directory.mkdir(parents=True, exist_ok=True)


def name_part(name: str) -> str:
    """A supplier's name as part of a file name. Letters and digits of any language, hyphens and
    underscores are kept; anything else, spaces included, becomes one underscore
    ("Smith & Sons" -> "Smith_Sons")."""
    return re.sub(r"[^\w\-]+", "_", name).strip("_") or "unknown"


def unique_name_parts(names: list[str]) -> dict[str, str]:
    """name_part for each name. Names that would give the same part ("Smith/Sons", "Smith Sons")
    are told apart with -2, -3, …, so that two suppliers in one run never share a file name.
    Compared without regard to case, as file names are on Windows."""
    parts: dict[str, str] = {}
    taken: set[str] = set()
    for name in names:
        if name in parts:
            continue
        part = candidate = name_part(name)
        n = 1
        while candidate.lower() in taken:
            n += 1
            candidate = f"{part}-{n}"
        taken.add(candidate.lower())
        parts[name] = candidate
    return parts


def docx_filename(kind: str, snapshot_date: str, supplier_part: str, run_id: str = "") -> str:
    """<kind>_<snapshot date>_<supplier>[_<run id>].docx. The run id keeps a rerun from
    overwriting an earlier run's file."""
    return f"{kind}_{snapshot_date}_{supplier_part}" + (f"_{run_id}" if run_id else "") + ".docx"


def _is_table_row(line: str) -> bool:
    """True if line looks like a markdown table row: | cell | cell |."""
    s = line.strip()
    return len(s) >= 2 and s.startswith("|") and s.endswith("|") and "|" in s[1:-1]


def _is_separator_row(line: str) -> bool:
    """True if line is markdown table separator: | --- | --- |."""
    s = line.strip()
    if not (s.startswith("|") and s.endswith("|")):
        return False
    inner = s[1:-1].strip()
    # Only pipes, dashes, spaces, colons
    return bool(re.match(r"^[\s|\-:]+$", inner))


def _parse_table_row(line: str) -> list[str]:
    """Split a table row into cell strings (strip each). A <br> in a cell becomes a newline, which
    _add_runs writes as a line break."""
    s = line.strip()
    if not s.startswith("|") or not s.endswith("|"):
        return []
    parts = s[1:-1].split("|")
    return [p.strip().replace("<br>", "\n") for p in parts]


# Inline marks, in paragraphs, headings and table cells: **bold**, *italic*, ==highlight==
# (yellow), [[red]]...[[/red]] and [[blue]]...[[/blue]]. Each mark toggles; they can be combined. An asterisk with a
# space on both sides, or between two figures or brackets, multiplies ("2600 * (1 + 0.25 * 180/182)")
# and is written as it stands.
_TIMES = r"(?:(?<=\s)\*(?=\s)|(?<=[\d)])\*(?=[\d(]))"
_INLINE = re.compile(rf"(\*\*|(?!{_TIMES})\*|==|\[\[/?(?:red|blue)\]\])")
RED = RGBColor(0xC0, 0x00, 0x00)
BLUE = RGBColor(0x36, 0x5F, 0x91)  # the blue of the section headings


def _add_runs(paragraph, text: str, bold: bool = False, size: float | None = None) -> None:
    """Write text into a paragraph as runs, applying the inline marks. A newline in the text
    becomes a line break inside the paragraph; size is the font size in points."""
    state = {"**": bold, "*": False, "==": False, "red": False, "blue": False}
    for part in _INLINE.split(text):
        if part in ("**", "*", "=="):
            state[part] = not state[part]
            continue
        if part in ("[[red]]", "[[/red]]", "[[blue]]", "[[/blue]]"):
            state[part.strip("[]/")] = "/" not in part
            continue
        for number, piece in enumerate(part.split("\n")):
            if not piece and not number:
                continue
            run = paragraph.add_run()
            if number:
                run.add_break()
            if piece:
                run.add_text(piece)
            run.bold = state["**"] or None
            run.italic = state["*"] or None
            if size:
                run.font.size = Pt(size)
            if state["=="]:
                run.font.highlight_color = WD_COLOR_INDEX.YELLOW
            if state["red"] or state["blue"]:
                run.font.color.rgb = RED if state["red"] else BLUE


def markdown_for_web(text: str) -> str:
    """Markdown for the web page: colour, highlight and line breaks in table cells are docx-only,
    so colour is dropped, the highlighted values shown in bold and a cell's lines put on one."""
    text = re.sub(r"\[\[/?(?:red|blue)\]\]", "", text or "").replace("<br>", " ")
    return re.sub(r"==(.+?)==", r"**\1**", text)


NOT_WORD_NOTE = ("This document could not be converted to Word, so it is sent as plain text. "
                 "The wording is complete; only the layout is missing. What would be red in Word "
                 "starts with [red].")


def markdown_to_text_bytes(content: str) -> bytes:
    """A document as a plain text file, for when it cannot be made into a Word file: NOT_WORD_NOTE,
    then the text without its markup. Red text keeps a mark, which shows the note to delete and the
    warnings; its end is marked too when other text follows on the line. Written as
    Windows reads it in any language (UTF-8 with a byte order mark, CRLF)."""
    content = re.sub(r"\[\[/red\]\](?=[ \t]*$)", "", content or "", flags=re.MULTILINE)
    content = content.replace("[[red]]", "[red] ").replace("[[/red]]", " [/red]")
    lines = []
    for line in markdown_for_web(content).split("\n"):
        if _is_table_row(line) and _is_separator_row(line):
            continue
        line = re.sub(r"^#{1,3} ", "", line.rstrip()).replace("**", "")
        lines.append(re.sub(rf"(?!{_TIMES})(\*|`)(.+?)(?!{_TIMES})\1", r"\2", line))
    return "\r\n".join([NOT_WORD_NOTE, "", *lines]).encode("utf-8-sig")


# The page: A4 with 20 mm side margins, which leaves the text and the tables 170 mm.
PAGE_WIDTH, PAGE_HEIGHT, SIDE_MARGIN = Mm(210), Mm(297), Mm(20)
TABLE_FONT_PT = 9.5      # tables are set a point and a half under the body text
CELL_PADDING_PT = 5.4    # Word's left and right margin inside a cell (0.19 cm)
LINE_FILL = 0.85         # how full a wrapped line of words is on average
TIDY = 0.2               # what a line saved inside a cell is worth, against a line off the row's height
SIGNING_ROW_HEIGHT = Mm(15)  # a row that is signed by hand: about three lines of the body text
# The table of history documents (services/documents._docs_table) has set widths, not widths that
# follow what it holds: a file name has no spaces, and the longest would push the other columns
# narrower than a date. The date stays on one line, "About" is DOCS_ABOUT_WIDTH wide, and the file
# name takes the room left, where a long one runs onto a second line.
DOCS_TABLE_HEADER = ["#", "File", "Date", "About"]
DOCS_ABOUT_WIDTH = Mm(60)

# Advance widths of Cambria, the body font, in thousandths of the font size. A column's width is
# worked out from these, so that a date or a figure is never given less room than it needs.
_EM = dict(zip(
    " 0123456789abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ-.,:;'\"()[]/_%&—–→`",
    (220, 554, 554, 554, 554, 554, 554, 554, 554, 554, 554,
     488, 547, 441, 555, 488, 303, 494, 552, 278, 266, 524, 271, 832, 558, 531, 556, 547, 414, 430, 338, 552, 504, 774, 483, 504, 455,
     623, 611, 563, 662, 575, 537, 611, 687, 324, 307, 629, 537, 815, 681, 653, 568, 653, 621, 496, 593, 648, 604, 921, 571, 570, 538,
     332, 205, 205, 264, 264, 237, 393, 382, 382, 350, 350, 490, 371, 890, 688, 1000, 500, 838, 285)))


def _new_document() -> Document:
    doc = Document()
    section = doc.sections[0]
    section.page_width, section.page_height = PAGE_WIDTH, PAGE_HEIGHT
    section.left_margin = section.right_margin = SIDE_MARGIN
    return doc


def _text_width(text: str, bold: bool = False) -> float:
    """The width of a table cell's text (of its longest line, if it has line breaks) without
    wrapping, in points, a little on the generous side. Characters outside the table of widths count
    as 0.6 of the font size, Korean and other full-width characters as the whole of it."""
    em = max(sum(_EM.get(c, 1000 if ord(c) > 0x2E7F else 600) for c in line)
             for line in _INLINE.sub("", text).split("\n"))
    return em * TABLE_FONT_PT / 1000 * (1.09 if bold or "**" in text else 1.0) * 1.03


def _is_change(text: str) -> bool:
    """True for a short cell that holds a change on its first line, such as "2025-04-19 → 2025-04-05"
    or "18 → 22 weeks"; a sentence that happens to contain an arrow is not one."""
    plain = _INLINE.sub("", text).split("\n")[0]
    return "→" in plain and len(plain) <= 40


def _unbroken(text: str) -> list[str]:
    """The pieces of a cell's text that stay on one line: its words, or, in a change, each side of
    the arrow, the arrow staying with the side before it ("2025-04-19 →", "2025-04-05")."""
    plain = _INLINE.sub("", text)
    if not _is_change(text):
        return plain.split()
    change, *below = plain.split("\n")
    sides = [side.strip() for side in change.split("→")]
    return [side + " →" for side in sides[:-1]] + sides[-1:] + " ".join(below).split()


def _to_fill_in(rows: list[list[str]]) -> bool:
    """True for a table left to be filled in by hand, such as the approval block with its names,
    signatures and dates: under the header, every row holds text in its first cell only."""
    return (len(rows) > 1 and max(len(row) for row in rows) > 1
            and not any("".join(row[1:]).strip() for row in rows[1:]))


def _column_widths(rows: list[list[str]], total: float) -> list[float]:
    """Column widths in points that add up to total, the width of the text on the page.

    Every column starts at the width of its longest word (_unbroken), so that no date or figure is split.
    The room left is then handed out a little at a time, each time to the column where it shortens
    the table most for its width: a column of long sentences gets wide, and a column of short
    values (a date, "Pass", a quantity) gets what puts each value on one line and no more. What is
    left over goes to the columns that still wrap, or to all of them when none does; in a table to
    fill in by hand it goes to the empty columns, which are the ones written in."""
    count = max(len(row) for row in rows)
    padding = 2 * CELL_PADDING_PT
    text = [[_text_width(row[j], i == 0) if j < len(row) else 0.0 for j in range(count)] for i, row in enumerate(rows)]
    widths = [max((_text_width(word, i == 0) for i, row in enumerate(rows) if j < len(row)
                   for word in _unbroken(row[j])), default=0.0) + padding for j in range(count)]
    if sum(widths) >= total:  # too many columns for the page: every column shrinks alike
        return [width * total / sum(widths) for width in widths]

    def lines(needed: float, width: float) -> float:
        """The lines a cell's text takes in a column of this width."""
        inner = width - padding
        return 1.0 if needed <= inner else max(2.0, needed / (LINE_FILL * inner))

    step = (total - sum(widths)) / 150
    while True:
        spare = total - sum(widths)
        cells = [[lines(needed, width) for needed, width in zip(row, widths)] for row in text]
        best = (0.0, 0, 0.0)  # what a point of width saves, column, points to add
        for j in range(count):
            others = [max((c for k, c in enumerate(row) if k != j), default=0.0) for row in cells]
            # either a small step, or exactly what puts one more of the column's cells on one line
            for add in {step} | {row[j] + padding - widths[j] + 0.01 for row in text if row[j] + padding > widths[j]}:
                if add > spare + 1e-6:
                    continue
                # a row is as tall as its tallest cell; a cell on fewer lines counts too, for less
                saved = sum(max(row[j], other) - max(new, other) + TIDY * (row[j] - new)
                            for row, other, new in zip(cells, others, (lines(r[j], widths[j] + add) for r in text)))
                best = max(best, (saved / add, j, add))
        if best[0] <= 1e-9:
            break
        widths[best[1]] += best[2]
    spare = total - sum(widths)
    wrapping = [j for j in range(count) if any(row[j] > widths[j] - padding for row in text)]
    share = wrapping or (list(range(1, count)) if _to_fill_in(rows) else list(range(count)))
    return [width + (spare / len(share) if j in share else 0.0) for j, width in enumerate(widths)]


def _docs_table_widths(rows: list[list[str]], total: float) -> list[float]:
    """Widths in points of the table of history documents (DOCS_TABLE_HEADER): the number and the
    date as wide as their longest entry, a date at least as wide as any date, "About" at
    DOCS_ABOUT_WIDTH, and the file name the rest of the text's width."""
    padding = 2 * CELL_PADDING_PT
    number = max(_text_width(row[0], i == 0) for i, row in enumerate(rows)) + padding
    date = max([_text_width("2026-12-31")] + [_text_width(row[2], i == 0) for i, row in enumerate(rows)]) + padding
    about = DOCS_ABOUT_WIDTH / Pt(1)
    return [number, total - number - date - about, date, about]


def _add_table_to_doc(doc: Document, rows: list[list[str]]) -> None:
    """Add a Word table with the given rows, as wide as the text, its columns sized by
    _column_widths (the table of history documents by _docs_table_widths). First row is header
    (bold). A table to fill in by hand gets rows high enough to sign in, and stays on one page."""
    if not rows:
        return
    num_rows = len(rows)
    num_cols = max(len(r) for r in rows) if rows else 0
    if num_cols == 0:
        return
    section = doc.sections[-1]
    total = (section.page_width - section.left_margin - section.right_margin) / Pt(1)
    widths = _docs_table_widths(rows, total) if rows[0] == DOCS_TABLE_HEADER else _column_widths(rows, total)
    table = doc.add_table(rows=num_rows, cols=num_cols)
    table.style = "Table Grid"
    table.autofit = False
    # Word hangs a table's border out into the margin by the cell's own margin; this indent puts
    # the border on the edge of the text, on both sides.
    indent = OxmlElement("w:tblInd")
    indent.set(qn("w:w"), str(round(CELL_PADDING_PT * 20)))
    indent.set(qn("w:type"), "dxa")
    table._tbl.tblPr.append(indent)
    for j, width in enumerate(widths):
        table.columns[j].width = Pt(width)
    by_hand = _to_fill_in(rows)
    for i, row_cells in enumerate(rows):
        if by_hand and i > 0:
            table.rows[i].height, table.rows[i].height_rule = SIGNING_ROW_HEIGHT, WD_ROW_HEIGHT_RULE.AT_LEAST
        for j in range(num_cols):
            cell = table.rows[i].cells[j]
            cell.width = Pt(widths[j])
            if by_hand:
                cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
                # each row stays with the one after it, so that the block is signed on one page
                cell.paragraphs[0].paragraph_format.keep_with_next = i < num_rows - 1
            cell_text = row_cells[j] if j < len(row_cells) else ""
            # a change that does not fit on one line ("2025-04-19 → 2025-04-05") breaks after its arrow
            if _is_change(cell_text) and _text_width(cell_text, i == 0) > widths[j] - 2 * CELL_PADDING_PT:
                cell_text = re.sub(r"\s*→\s*", " →\n", cell_text)
            _add_runs(cell.paragraphs[0], cell_text, bold=(i == 0), size=TABLE_FONT_PT)  # bold header row
    doc.add_paragraph()


def _content_to_docx_paragraphs(doc: Document, content: str) -> None:
    """Convert markdown/plain to docx: headings, paragraphs, and real Word tables for pipe tables.
    Blank lines at the end add nothing, and a table that ends the document is followed by no
    more than Word requires, so that a full last page is not followed by an empty one."""
    lines = content.replace("\r\n", "\n").rstrip().split("\n")
    i = 0
    while i < len(lines):
        line = lines[i]
        stripped = line.strip()
        if not stripped:
            blank = doc.add_paragraph()
            # the empty line under a heading stays with it, as the heading stays with what follows:
            # a heading is not left at the foot of a page with its table or text on the next
            if i > 0 and re.match(r"^#{1,3} ", lines[i - 1].strip()):
                blank.paragraph_format.keep_with_next = True
            i += 1
            continue
        heading = re.match(r"^(#{1,3}) (.*)$", stripped)
        if heading:
            _add_runs(doc.add_heading("", level=len(heading.group(1)) - 1), heading.group(2).strip())
            i += 1
            continue
        if stripped.startswith("- "):
            entry = [stripped[2:]]
            # a line that ends in two spaces goes on, indented, on the next line of the same bullet
            while lines[i].endswith("  ") and i + 1 < len(lines) and lines[i + 1].startswith("  ") and lines[i + 1].strip():
                i += 1
                entry.append(lines[i].strip())
            _add_runs(doc.add_paragraph(style="List Bullet"), "\n".join(entry))
            i += 1
            continue
        if _is_table_row(stripped):
            table_rows: list[list[str]] = []
            while i < len(lines) and _is_table_row(lines[i]):
                row_line = lines[i]
                if _is_separator_row(row_line):
                    i += 1
                    continue
                table_rows.append(_parse_table_row(row_line))
                i += 1
            if table_rows:
                _add_table_to_doc(doc, table_rows)
            continue
        # indented lines keep their indent (continuations of a numbered entry)
        _add_runs(doc.add_paragraph(), line.rstrip() if line.startswith(" ") else stripped)
        i += 1
    if _is_table_row(lines[-1]):
        # Word keeps a paragraph after a table that ends the document. One point high and without
        # spacing it stays on the table's page; at full height it can be left alone on a new page.
        closing = doc.paragraphs[-1].paragraph_format
        closing.space_before = closing.space_after = Pt(0)
        closing.line_spacing = Pt(1)


def save_markdown_to_docx(file_path: Path, content: str) -> Path:
    """Save markdown content as .docx file."""
    doc = _new_document()
    _content_to_docx_paragraphs(doc, content)
    file_path.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(file_path))
    return file_path


def markdown_to_docx_bytes(content: str) -> bytes:
    """Build .docx in memory (no disk), for files returned base64-encoded."""
    doc = _new_document()
    _content_to_docx_paragraphs(doc, content)
    buffer = io.BytesIO()
    doc.save(buffer)
    buffer.seek(0)
    return buffer.read()


def save_docx(kind: str, filename: str, content: str) -> str:
    """Save one document as a Word file in its kind's folder (OUTPUT_DIRS). Returns the saved
    file's path."""
    _ensure_dirs()
    path = OUTPUT_DIRS[kind] / filename
    save_markdown_to_docx(path, content)
    return str(path)
