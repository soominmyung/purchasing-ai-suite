"""
The run from a stock CSV to the documents returned (routers/pipeline.py), the download of saved
files (routers/output.py), and the run date. The model graph is replaced by a stand-in that
returns fixed documents, so these tests cover what code does around the models.
"""
import base64

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

import routers.pipeline as pipeline
import utils.docx_utils as docx_utils
from config import run_date, settings
from conftest import API_KEY, ROOT

CSV_HEAD = "SnapshotDate,2025-04-05\n\nItemCode,ItemName,SupplierName,AvailableStock,WksToOOS\n"
TWO_SUPPLIERS = CSV_HEAD + "1,Item A,Sandori Foods,500,10\n2,Item B,Second Supplier,300,12\n"


class StandInGraph:
    """In place of the model graph: the node events the real graph gives, with fixed documents."""

    def __init__(self, nothing_to_order=False, fail_on=None):
        self.nothing_to_order, self.fail_on, self.started_with = nothing_to_order, fail_on, []

    def stream(self, state, config=None):
        self.started_with.append(state)
        supplier = state["supplier"]
        yield {"analysis": {"analysis_output": {"summary": "s"}, "analysis_attempts": [{"attempt": 1}]}}
        if supplier == self.fail_on:
            raise RuntimeError(f"model call failed for {supplier}")
        yield {"evaluation": {"evaluation_result": {"ready": True}, "analysis_attempts": [{"attempt": 2}]}}
        documents = {"report_md": f"# Report for {supplier}", "evaluation_md": f"# Checks for {supplier}",
                     "pr_md": "" if self.nothing_to_order else f"# Request for {supplier}",
                     "email_md": "" if self.nothing_to_order else f"Email for {supplier}",
                     "document_issues": ["issue"], "validation_log": [{"attempt": 1}]}
        yield {"documents": documents}
        yield {"finish": {"document_issues": ["another issue"]}}


class StandInRecord:
    run_id = "RUN"

    def __init__(self):
        self.finished = {}

    def set_snapshot(self, rows, keys):
        pass

    def start_group(self, group):
        return {"supplier": group["supplier"]}

    def finish_group(self, entry, final_state, files, error=None):
        self.finished[entry["supplier"]] = {"state": dict(final_state), "files": dict(files), "error": error}


@pytest.fixture(autouse=True)
def example_day(monkeypatch):
    """The stock CSVs here are from 2025-04-05, so the runs are taken to be made the day after."""
    monkeypatch.setattr(settings, "run_date", "2025-04-06")


@pytest.fixture
def run(monkeypatch, output_dirs):
    """Runs the pipeline function with the stand-in graph; returns the response, the progress
    events and the run record."""
    def run_pipeline(csv=TWO_SUPPLIERS, mode="embed", graph=None):
        graph = graph or StandInGraph()
        monkeypatch.setattr(pipeline, "purchasing_graph", graph)
        events, record = [], StandInRecord()
        callback = (lambda step, detail: events.append((step, detail))) if mode == "stream" else None
        response = pipeline._run_pipeline_inner(csv, "stock.csv", callback, mode == "embed", record)
        return response.model_dump(), events, record

    return run_pipeline


def saved_files(output_dirs):
    return sorted(f.name for folder in output_dirs.values() if folder.exists() for f in folder.iterdir())


# ----- what a run returns

def test_one_set_of_documents_per_supplier(run):
    response, _, _ = run()
    assert [g["supplier"] for g in response["groups"]] == ["Sandori Foods", "Second Supplier"]
    assert [r["supplier"] for r in response["reports"]] == ["Sandori Foods", "Second Supplier"]
    assert len(response["requests"]) == len(response["emails"]) == 2
    assert response["run_id"] == "RUN"


def test_files_come_back_in_the_response_and_only_the_quality_report_is_saved(run, output_dirs):
    response, _, _ = run(mode="embed")
    report = response["reports"][0]
    assert report["filename"] == "analysis_2025-04-05_Sandori_Foods_RUN.docx" and report["saved_path"] == ""
    assert base64.b64decode(report["content_base64"]).startswith(b"PK")        # a Word file
    assert saved_files(output_dirs) == ["evaluation_2025-04-05_Sandori_Foods_RUN.docx",
                                        "evaluation_2025-04-05_Second_Supplier_RUN.docx"]


def test_files_saved_on_the_server_are_the_ones_named_in_the_response_and_the_record(run, output_dirs):
    response, _, record = run(mode="disk")
    assert len(saved_files(output_dirs)) == 8                                   # 2 suppliers x 4 documents
    request = response["requests"][1]
    assert request["saved_path"].endswith("pr_2025-04-05_Second_Supplier_RUN.docx")
    with open(request["saved_path"], "rb") as f:
        assert base64.b64encode(f.read()).decode() == request["content_base64"]
    assert sorted(name for done in record.finished.values() for name in done["files"].values()) == saved_files(output_dirs)


def test_the_quality_report_is_returned_only_when_the_setting_is_on(run, monkeypatch):
    assert run()[0]["evaluations"] == []
    monkeypatch.setattr(settings, "deliver_evaluation_report", True)
    evaluations = run()[0]["evaluations"]
    assert [e["filename"] for e in evaluations] == ["evaluation_2025-04-05_Sandori_Foods_RUN.docx",
                                                    "evaluation_2025-04-05_Second_Supplier_RUN.docx"]
    assert evaluations[0]["checks"] == {"ready": True} and evaluations[0]["content_base64"]


def test_a_supplier_with_nothing_to_order_gets_the_report_only(run):
    response, events, record = run(mode="stream", graph=StandInGraph(nothing_to_order=True))
    assert len(response["reports"]) == 2 and response["requests"] == [] and response["emails"] == []
    assert ("nothing_to_request", {"supplier": "Sandori Foods"}) in events
    assert sorted(record.finished["Sandori Foods"]["files"]) == ["analysis", "evaluation"]


def test_progress_is_reported_step_by_step_when_streaming(run):
    _, events, _ = run(csv=CSV_HEAD + "1,Item A,Sandori Foods,500,10\n", mode="stream")
    steps = [step for step, _ in events]
    assert steps == ["csv_parsing", "item_grouping", "item_grouping_done", "analysis", "evaluation", "documents",
                     "finish", "file_ready", "file_ready", "file_ready", "complete"]
    assert events[2][1] == {"count": 1}
    assert [detail["filename"].split("_")[0] for step, detail in events if step == "file_ready"] == ["analysis", "pr", "email"]


def test_the_graph_is_started_with_the_figures_code_worked_out(run):
    graph = StandInGraph()
    run(csv=CSV_HEAD + "1,Item A,Sandori Foods,500,10\n", graph=graph)
    state = graph.started_with[0]
    assert (state["supplier"], state["snapshot_date"], state["run_id"]) == ("Sandori Foods", "2025-04-05", "RUN")
    assert state["items"][0]["risk_level"] == "Critical" and state["items"][0]["suggested_quantity"] == 1300


def test_the_record_keeps_what_each_node_returned(run):
    _, _, record = run()
    state = record.finished["Sandori Foods"]["state"]
    assert state["analysis_attempts"] == [{"attempt": 1}, {"attempt": 2}]       # added to by two nodes
    assert state["document_issues"] == ["issue", "another issue"]
    assert state["report_md"] == "# Report for Sandori Foods"


def test_a_model_failure_ends_the_run_with_its_error(run):
    with pytest.raises(RuntimeError, match="Second Supplier"):
        run(graph=StandInGraph(fail_on="Second Supplier"))


def test_a_failed_supplier_is_recorded_with_its_error(monkeypatch, output_dirs):
    monkeypatch.setattr(pipeline, "purchasing_graph", StandInGraph(fail_on="Second Supplier"))
    record = StandInRecord()
    with pytest.raises(RuntimeError):
        pipeline._run_pipeline_inner(TWO_SUPPLIERS, "stock.csv", None, True, record)
    assert record.finished["Sandori Foods"]["error"] is None
    failed = record.finished["Second Supplier"]
    assert isinstance(failed["error"], RuntimeError) and failed["files"] == {}
    assert failed["state"]["analysis_attempts"] == [{"attempt": 1}]


# ----- what is refused before any model is called

def test_a_csv_with_no_usable_row_is_refused(run):
    with pytest.raises(HTTPException) as refused:
        run(csv=CSV_HEAD)
    assert refused.value.status_code == 400


def test_stock_data_more_than_three_days_old_is_refused(run, monkeypatch):
    monkeypatch.setattr(settings, "run_date", "2025-04-09")                     # four days after the snapshot
    with pytest.raises(HTTPException) as refused:
        run()
    assert refused.value.status_code == 400 and "4 days ago" in refused.value.detail


def test_the_run_date_is_the_actual_date_unless_one_is_set(monkeypatch):
    from datetime import date
    monkeypatch.setattr(settings, "run_date", None)
    assert run_date() == date.today()
    monkeypatch.setattr(settings, "run_date", "2025-04-06")
    assert run_date() == date(2025, 4, 6)


def test_the_example_case_brings_its_own_run_date(monkeypatch, tmp_path, case):
    import run_dev_case
    assert case["run_date"] == "2025-04-06"
    monkeypatch.setattr(settings, "run_date", None)
    monkeypatch.setattr(run_dev_case, "RUNS_DIR", tmp_path)
    during = {}
    monkeypatch.setattr(run_dev_case, "full_run",
                        lambda case, group, folder: during.update(date=str(run_date())) or {"seconds": 0})
    monkeypatch.setattr("sys.argv", ["run_dev_case.py", str(ROOT / "dev/cases/sandori_foods.json"),
                                     "--label", "run date"])
    run_dev_case.main()
    assert during["date"] == "2025-04-06"


# ----- file names

@pytest.mark.parametrize("supplier, part", [
    ("Sandori Foods", "Sandori_Foods"), ("Smith & Sons", "Smith_Sons"), ("A.B. (UK) Ltd", "A_B_UK_Ltd"),
    ("O'Brien Ltd", "O_Brien_Ltd"), ("Müller GmbH", "Müller_GmbH"), ("한바다식품", "한바다식품"),
    ("../../.env", "env"), ("///", "unknown"),
])
def test_a_supplier_name_as_part_of_a_file_name(supplier, part):
    assert docx_utils.name_part(supplier) == part


def test_two_suppliers_never_share_a_file_name():
    parts = docx_utils.unique_name_parts(["Smith/Sons", "Smith Sons", "smith sons", "Smith_Sons-2", "Sandori Foods"])
    assert parts == {"Smith/Sons": "Smith_Sons", "Smith Sons": "Smith_Sons-2", "smith sons": "smith_sons-3",
                     "Smith_Sons-2": "Smith_Sons-2-2", "Sandori Foods": "Sandori_Foods"}


def test_suppliers_whose_names_differ_only_in_punctuation_keep_separate_files(run, output_dirs):
    csv = CSV_HEAD + "1,Item A,Smith/Sons,100,10\n2,Item B,Smith Sons,100,10\n"
    response, _, _ = run(csv=csv, mode="disk")
    assert len(saved_files(output_dirs)) == 8
    for report in response["reports"]:
        with open(report["saved_path"], "rb") as f:
            assert base64.b64encode(f.read()).decode() == report["content_base64"]
    assert response["reports"][0]["filename"] != response["reports"][1]["filename"]


# ----- downloads and access

@pytest.fixture
def api(output_dirs, tmp_path):
    from routers import output
    app = FastAPI()
    app.include_router(pipeline.router, prefix="/api")
    app.include_router(output.router, prefix="/api")
    for kind, folder in output_dirs.items():
        folder.mkdir(parents=True)
    (output_dirs["analysis"] / "analysis_2025-04-05_Sandori_Foods_RUN.docx").write_bytes(b"report")
    (output_dirs["analysis"] / "analysis_2025-04-05_한바다식품_RUN.docx").write_bytes(b"report")
    (output_dirs["analysis"] / "analysis_2025-04-05_Smith_&_Sons_RUN.docx").write_bytes(b"an older file name")
    (output_dirs["analysis"] / "notes.docx").write_bytes(b"not a generated document")
    (tmp_path / "output" / "analysis_outside.docx").write_bytes(b"outside the output folders")
    return TestClient(app)


@pytest.mark.parametrize("name", ["analysis_2025-04-05_Sandori_Foods_RUN.docx", "analysis_2025-04-05_한바다식품_RUN.docx",
                                  "analysis_2025-04-05_Smith_&_Sons_RUN.docx"])
def test_a_saved_file_is_downloaded_whatever_language_its_name_is_in(api, name):
    response = api.get("/api/output/download", params={"filename": name}, headers=API_KEY)
    assert response.status_code == 200 and response.content


@pytest.mark.parametrize("name", ["../analysis_outside.docx", "..\\analysis_outside.docx", "analysis_outside.docx",
                                  "analysis_/../../analysis_outside.docx", "notes.docx", "analysis_missing.docx",
                                  "analysis_x.txt", "../../.env", "analysis_\x00.docx", ""])
def test_nothing_outside_the_output_folders_can_be_downloaded(api, name):
    assert api.get("/api/output/download", params={"filename": name}, headers=API_KEY).status_code in (404, 422)


def test_downloads_and_grouping_need_the_api_key(api):
    name = "analysis_2025-04-05_Sandori_Foods_RUN.docx"
    assert api.get("/api/output/download", params={"filename": name}).status_code == 403
    body = {"csv_content": CSV_HEAD + "1,Item A,Sandori Foods,500,10\n", "csv_filename": "stock.csv"}
    assert api.post("/api/group-only", json=body).status_code == 403
    grouped = api.post("/api/group-only", json=body, headers=API_KEY)
    assert grouped.status_code == 200 and grouped.json()["groups"][0]["items"][0]["risk_level"] == "Critical"
