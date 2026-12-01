"""
The shared-folder sync (scripts/sync_history_folder.py) and its yearly log: what each run adds,
replaces and removes, what fails and why, the files it does not read, and the warnings that stay
in the log until someone corrects the document.
"""
import csv
import time

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

import sync_history_folder as sync
from conftest import API_KEY, history_text, write_pdf


@pytest.fixture
def folder(tmp_path, store):
    """A shared folder: two suppliers, one document misfiled, one spelt differently, one with no
    supplier line, one that cannot be read, and a Word file."""
    root = tmp_path / "shared"
    write_pdf(root / "Kestrel Components/k.pdf", history_text("Kestrel Components", "2025-03-01", "A notice."))
    write_pdf(root / "Kestrel Components/wrong_folder.pdf", history_text("Sandori Foods", "2025-03-05", "Misfiled."))
    write_pdf(root / "Sandori Foods/lead_time_notice.pdf", history_text("Sandori Foods", "2025-03-12", "Four weeks longer."))
    write_pdf(root / "Sandori Foods/listing.pdf",
              history_text("Sandori Foods", "2025-03-20", "New listings.", item="Sandori Seasoned Seaweed 40g"))
    write_pdf(root / "Sandori Foods/variant.pdf", history_text("Sandori Foods Ltd", "2025-03-25", "Spelt differently."))
    write_pdf(root / "2025/memo_no_supplier.pdf", "Date: 2025-02-01\n\nA memo that names no supplier.")
    (root / "2025/broken.pdf").write_bytes(b"%PDF-1.7\nnot a pdf\n" + bytes(range(256)) * 10)
    (root / "Sandori Foods/price_change.docx").write_bytes(b"a Word file")
    (root / "Sandori Foods/~$price_change.docx").write_bytes(b"an Office lock file")
    (root / "Thumbs.db").write_bytes(b"a system file")
    return root


@pytest.fixture
def run(folder, tmp_path, monkeypatch, capsys):
    """Runs the sync on the folder; returns (exit code, what it printed, the log's rows so far)."""
    logs = tmp_path / "logs"

    def run_sync(*options, log_dir=logs):
        monkeypatch.setattr("sys.argv", ["sync_history_folder.py", "--root", str(folder), "--local",
                                         "--log-dir", str(log_dir), *options])
        code = 0
        try:
            sync.main()                     # a dry run returns; a real run ends with its exit code
        except SystemExit as stopped:
            code = stopped.code or 0
        return code, capsys.readouterr().out, rows(log_dir)

    return run_sync


def rows(log_dir):
    files = sorted(f for f in log_dir.glob("history_sync_*.csv") if f.is_file())
    if not files:
        return []
    with open(files[0], encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def results(some):
    return sorted(row["result"] for row in some)


def test_the_first_run_records_every_file(run, tmp_path):
    code, printed, log = run()
    by_path = {row["path"]: row for row in log}
    assert code == 1                                            # two files failed
    assert [f.name for f in (tmp_path / "logs").iterdir()] == [f"history_sync_{time.strftime('%Y')}.csv"]
    assert list(log[0]) == ["time", "path", "result", "supplier", "items", "date", "message", "modified", "ip"]
    assert results(log) == ["added"] * 5 + ["failed"] * 2 + ["not read"]

    listing = by_path["Sandori Foods/listing.pdf"]              # the header as it was read
    assert (listing["supplier"], listing["items"], listing["date"]) == (
        "Sandori Foods", "Sandori Seasoned Seaweed 40g", "2025-03-20")
    assert "expected a 'Supplier:' line" in by_path["2025/memo_no_supplier.pdf"]["message"]
    assert by_path["2025/broken.pdf"]["result"] == "failed" and by_path["2025/broken.pdf"]["message"]
    assert by_path["Sandori Foods/price_change.docx"]["message"].startswith("Not a PDF")
    assert all(row["time"] and row["modified"] for row in log)
    assert "log: " in printed and '"not_read": 1' in printed


def test_a_document_spelt_differently_is_stored_with_a_warning(run):
    _, printed, log = run()
    by_path = {row["path"]: row for row in log}
    variant = by_path["Sandori Foods/variant.pdf"]
    assert variant["result"] == "added" and variant["supplier"] == "Sandori Foods Ltd"
    assert "the store holds 3 under a similar name, 'Sandori Foods'" in variant["message"]
    assert "similar name" not in by_path["Sandori Foods/listing.pdf"]["message"]       # the usual spelling
    assert "Filed under folder 'Kestrel Components'" in by_path["Kestrel Components/wrong_folder.pdf"]["message"]
    assert printed.count("WARNING") == 2


def test_what_is_not_put_right_is_recorded_again_on_every_run(run):
    _, _, first = run()
    _, _, log = run()
    again = log[len(first):]
    assert results(again) == ["failed", "failed", "not read", "warning", "warning"]
    assert {(row["path"], row["supplier"]) for row in again if row["result"] == "warning"} == {
        ("Kestrel Components/wrong_folder.pdf", "Sandori Foods"), ("Sandori Foods/variant.pdf", "Sandori Foods Ltd")}


def test_a_corrected_header_is_replaced_and_its_warning_goes(run, folder):
    _, _, first = run()
    time.sleep(1.1)
    write_pdf(folder / "Sandori Foods/variant.pdf", history_text("Sandori Foods", "2025-03-25", "Now spelt as the others."))
    _, _, second = run()
    _, _, third = run()
    corrected = [row for row in second[len(first):] if row["path"].endswith("variant.pdf")]
    assert [(row["result"], row["message"]) for row in corrected] == [("replaced", "")]
    assert [row for row in third[len(second):] if row["path"].endswith("variant.pdf")] == []


def test_a_changed_and_a_deleted_file_are_recorded(run, folder):
    _, _, first = run()
    time.sleep(1.1)
    write_pdf(folder / "Sandori Foods/lead_time_notice.pdf", history_text("Sandori Foods", "2025-03-12", "Five weeks longer."))
    (folder / "Sandori Foods/listing.pdf").unlink()
    _, _, log = run()
    new = {row["path"]: row["result"] for row in log[len(first):]}
    assert new["Sandori Foods/lead_time_notice.pdf"] == "replaced"
    assert new["Sandori Foods/listing.pdf"] == "removed"


def test_the_log_may_be_kept_in_the_shared_folder_itself(run, folder):
    run(log_dir=folder)
    _, _, log = run(log_dir=folder)
    assert log and all("history_sync_" not in row["path"] for row in log)


def test_a_dry_run_and_no_log_record_nothing(run, tmp_path):
    _, printed, log = run("--dry-run")
    assert log == [] and "[new] Sandori Foods/listing.pdf" in printed
    _, printed, log = run("--no-log")
    assert log == [] and "log: " not in printed


def test_a_log_that_cannot_be_written_does_not_stop_the_sync(run, tmp_path):
    blocked = tmp_path / "blocked"
    (blocked / f"history_sync_{time.strftime('%Y')}.csv").mkdir(parents=True)     # a folder where the file should be
    code, printed, _ = run(log_dir=blocked)
    assert "The log could not be written" in printed and '"added": 7' in printed
    assert code == 1                                            # the two unreadable files, as on any run


# ----- the same documents through the API

@pytest.fixture
def api(store):
    from routers import ingest
    app = FastAPI()
    app.include_router(ingest.router, prefix="/api/ingest")
    return TestClient(app)


def test_an_unreadable_pdf_is_reported_as_failed_not_as_a_server_error(api):
    response = api.put("/api/ingest/history/folder", data={"path": "Sandori Foods/broken.pdf"}, headers=API_KEY,
                       files={"file": ("broken.pdf", b"%PDF-1.7\nnot a pdf\n" + bytes(range(256)) * 10, "application/pdf")})
    assert response.status_code == 200
    assert response.json()["ok"] is False and response.json()["error"]


def test_an_upload_under_the_less_usual_spelling_comes_back_with_a_warning(api, tmp_path):
    def upload(name, supplier):
        pdf = write_pdf(tmp_path / name, history_text(supplier, "2025-03-28", "An uploaded document."))
        return api.post("/api/ingest/history", headers=API_KEY,
                        files={"files": (name, pdf.read_bytes(), "application/pdf")}).json()["results"][0]

    assert upload("a.pdf", "Sandori Foods")["warning"] is None
    assert upload("b.pdf", "Sandori Foods")["warning"] is None
    result = upload("c.pdf", "Sandori Foods Co., Ltd.")
    assert result["ok"] and result["supplier"] == "Sandori Foods Co., Ltd."
    assert "the store holds 2 under a similar name, 'Sandori Foods'" in result["warning"]


def test_the_history_routes_need_the_api_key(api):
    assert api.get("/api/ingest/history/folder").status_code == 403
    assert api.get("/api/ingest/history/folder", headers=API_KEY).status_code == 200
