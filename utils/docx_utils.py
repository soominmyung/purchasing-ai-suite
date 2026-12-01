"""
Save markdown/plain text to Word (.docx).
Output folders: output/analysis, output/pr, output/email_draft, output/evaluation.
Markdown pipe tables (| a | b |) are converted to real Word tables.
markdown_to_docx_bytes() builds .docx in memory (no disk) for stream/base64 download.
"""
import io
import re
from pathlib import Path

from docx import Document
from docx.enum.text import WD_COLOR_INDEX
from docx.shared import RGBColor

OUTPUT_ROOT = Path(__file__).resolve().parent.parent / "output"
ANALYSIS_DIR = OUTPUT_ROOT / "analysis"
PR_DIR = OUTPUT_ROOT / "pr"
EMAIL_DRAFT_DIR = OUTPUT_ROOT / "email_draft"
EVALUATION_DIR = OUTPUT_ROOT / "evaluation"
# The kinds of document and the folder each is saved in. The kind is also the file name's prefix.
OUTPUT_DIRS = {"analysis": ANALYSIS_DIR, "pr": PR_DIR, "email_draft": EMAIL_DRAFT_DIR,
               "evaluation": EVALUATION_DIR}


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
    """Split a table row into cell strings (strip each)."""
    s = line.strip()
    if not s.startswith("|") or not s.endswith("|"):
        return []
    parts = s[1:-1].split("|")
    return [p.strip() for p in parts]


# Inline marks, in paragraphs, headings and table cells: **bold**, *italic*, ==highlight==
# (yellow) and [[red]]...[[/red]]. Each mark toggles; they can be combined.
_INLINE = re.compile(r"(\*\*|\*|==|\[\[red\]\]|\[\[/red\]\])")
RED = RGBColor(0xC0, 0x00, 0x00)


def _add_runs(paragraph, text: str, bold: bool = False) -> None:
    """Write text into a paragraph as runs, applying the inline marks."""
    state = {"**": bold, "*": False, "==": False, "red": False}
    for part in _INLINE.split(text):
        if part in ("**", "*", "=="):
            state[part] = not state[part]
            continue
        if part in ("[[red]]", "[[/red]]"):
            state["red"] = part == "[[red]]"
            continue
        if not part:
            continue
        run = paragraph.add_run(part)
        run.bold = state["**"] or None
        run.italic = state["*"] or None
        if state["=="]:
            run.font.highlight_color = WD_COLOR_INDEX.YELLOW
        if state["red"]:
            run.font.color.rgb = RED


def markdown_for_web(text: str) -> str:
    """Markdown for the web page: red and highlight are docx-only, so they are dropped and
    the highlighted values shown in bold."""
    text = re.sub(r"\[\[/?red\]\]", "", text or "")
    return re.sub(r"==(.+?)==", r"**\1**", text)


def _add_table_to_doc(doc: Document, rows: list[list[str]]) -> None:
    """Add a Word table with the given rows. First row is header (bold)."""
    if not rows:
        return
    num_rows = len(rows)
    num_cols = max(len(r) for r in rows) if rows else 0
    if num_cols == 0:
        return
    table = doc.add_table(rows=num_rows, cols=num_cols)
    table.style = "Table Grid"
    for i, row_cells in enumerate(rows):
        for j, cell_text in enumerate(row_cells):
            if j < num_cols:
                paragraph = table.rows[i].cells[j].paragraphs[0]
                _add_runs(paragraph, cell_text, bold=(i == 0))  # bold header row
    doc.add_paragraph()


def _content_to_docx_paragraphs(doc: Document, content: str) -> None:
    """Convert markdown/plain to docx: headings, paragraphs, and real Word tables for pipe tables."""
    lines = content.replace("\r\n", "\n").split("\n")
    i = 0
    while i < len(lines):
        line = lines[i]
        stripped = line.strip()
        if not stripped:
            doc.add_paragraph()
            i += 1
            continue
        heading = re.match(r"^(#{1,3}) (.*)$", stripped)
        if heading:
            _add_runs(doc.add_heading("", level=len(heading.group(1)) - 1), heading.group(2).strip())
            i += 1
            continue
        if stripped.startswith("- "):
            _add_runs(doc.add_paragraph(style="List Bullet"), stripped[2:])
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


def save_markdown_to_docx(file_path: Path, content: str) -> Path:
    """Save markdown content as .docx file."""
    doc = Document()
    _content_to_docx_paragraphs(doc, content)
    file_path.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(file_path))
    return file_path


def markdown_to_docx_bytes(content: str) -> bytes:
    """Build .docx in memory (no disk), for files returned base64-encoded."""
    doc = Document()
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
