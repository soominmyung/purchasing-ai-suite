"""
Shared set-up for the tests.

The tests call no model and write nothing into the repository's data/, output/ or runs/ folders:
the history store, the generated files and the logs go to temporary folders. Where a model would
be called, a stand-in gives a fixed answer.
"""
import copy
import io
import json
import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

# The settings the tests run with, whatever a local .env holds: no tracing, a known API key, and
# the run date left to the actual date unless a test sets one.
os.environ.update({
    "LANGCHAIN_TRACING_V2": "false", "LANGSMITH_TRACING": "false",
    "API_ACCESS_TOKEN": "test-key", "RUN_DATE": "",
    "OPENAI_API_KEY": "test-openai", "ANTHROPIC_API_KEY": "test-anthropic",
    "JUDGE_MODEL": "claude-haiku-5-5", "JUDGE_EFFORT": "medium",
    "DELIVER_EVALUATION_REPORT": "false", "TRUST_FORWARDED_FOR": "false",
})

EXAMPLE_RUN = ROOT / "dev/runs/2026-12-31_113647_sandori-current"
API_KEY = {"X-API-Key": "test-key"}


def write_pdf(path: Path, text: str) -> Path:
    """A one-page PDF holding the given lines of plain text, written out by hand so that the tests
    need no library to make their documents. pypdf reads it, as it reads documents in the pipeline."""
    def escaped(line: str) -> str:
        return line.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")

    stream = "BT /F1 11 Tf 14 TL 72 760 Td " + " ".join(f"({escaped(line)}) Tj T*" for line in text.split("\n")) + " ET"
    objects = [
        "<< /Type /Catalog /Pages 2 0 R >>",
        "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R "
        "/Resources << /Font << /F1 5 0 R >> >> >>",
        f"<< /Length {len(stream)} >>\nstream\n{stream}\nendstream",
        "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>",
    ]
    out, offsets = b"%PDF-1.4\n", []
    for number, body in enumerate(objects, 1):
        offsets.append(len(out))
        out += f"{number} 0 obj\n{body}\nendobj\n".encode("latin-1")
    xref = len(out)
    out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()
    out += b"".join(f"{offset:010d} 00000 n \n".encode() for offset in offsets)
    out += f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(out)
    return path


def history_text(supplier: str, date: str, text: str, item: str = "", code: str = "") -> str:
    """A history document as it is written: header lines, then the text."""
    return (f"Supplier: {supplier}\n" + (f"Item: {item}\n" if item else "") + (f"ItemCode: {code}\n" if code else "")
            + f"Date: {date}\n\n{text}")


@pytest.fixture(scope="session")
def case() -> dict:
    """The worked example: one supplier's stock CSV and three history documents."""
    return json.load(io.open(ROOT / "dev/cases/sandori_foods.json", encoding="utf-8"))


@pytest.fixture(scope="session")
def record() -> dict:
    """The recorded run of the worked example."""
    return json.load(io.open(EXAMPLE_RUN / "record.json", encoding="utf-8"))


@pytest.fixture
def group(case) -> dict:
    """The example's supplier with its items, as code works them out from the stock CSV."""
    from services.item_grouping import group_by_supplier_and_recommend
    from utils.csv_utils import parse_csv_rows
    return group_by_supplier_and_recommend(parse_csv_rows(case["csv"], "sandori_foods.csv"),
                                           planning_date=case["run_date"])[0]


@pytest.fixture
def analysis(record) -> dict:
    """Each test may change the draft without changing the shared record."""
    return copy.deepcopy(record["outputs"]["analysis"])


@pytest.fixture
def store(tmp_path, monkeypatch):
    """An empty history store in a temporary folder."""
    import services.vector_store as vs
    monkeypatch.setattr(vs, "_CHROMA_DIR", tmp_path / "chroma")
    monkeypatch.setattr(vs, "_history", None)
    (tmp_path / "chroma").mkdir()
    yield vs
    monkeypatch.setattr(vs, "_history", None)


@pytest.fixture
def output_dirs(tmp_path):
    """The folders generated Word files are saved in, pointed at a temporary folder."""
    import utils.docx_utils as dx
    original = dict(dx.OUTPUT_DIRS)
    for kind in original:
        dx.OUTPUT_DIRS[kind] = tmp_path / "output" / kind
    yield dx.OUTPUT_DIRS
    dx.OUTPUT_DIRS.update(original)


@pytest.fixture
def stand_in_judge(monkeypatch):
    """The judge replaced by a stand-in that passes every check; returns the prompts it was sent."""
    from services import quality_checks as qc
    prompts = []

    def judge(spec, prompt, checks, retries=2):
        prompts.append(prompt)
        return {c: {"pass": True, "evidence": "stand-in", "note": ""} for c in checks}

    monkeypatch.setattr(qc, "run_judge", judge)
    return prompts
