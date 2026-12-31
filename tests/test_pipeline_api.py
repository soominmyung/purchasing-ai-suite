"""
The run from a stock CSV to the documents returned (routers/pipeline.py), the download of saved
files (routers/output.py), and the run date. The model graph is replaced by a stand-in that
returns fixed documents, so these tests cover what code does around the models.
"""
import base64
import copy
import io
import json
import threading
import time

import docx
import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

import routers.pipeline as pipeline
import services.agents as agents
import services.run_record as run_record
from services import quality_checks as qc
import utils.docx_utils as docx_utils
from config import run_date, settings
from conftest import API_KEY, ROOT

CSV_HEAD = "SnapshotDate,2025-04-05\n\nItemCode,ItemName,SupplierName,AvailableStock,WksToOOS\n"
TWO_SUPPLIERS = CSV_HEAD + "1,Item A,Sandori Foods,500,10\n2,Item B,Second Supplier,300,12\n"
THREE_SUPPLIERS = TWO_SUPPLIERS + "3,Item C,Third Supplier,200,9\n"


def attempt(number: int) -> dict:
    return {"attempt": number, "judged": False, "checks": {}}


class StandInGraph:
    """In place of the model graph: the node events the real graph gives, with fixed documents.
    fail_on: the suppliers whose model calls fail."""

    def __init__(self, nothing_to_order=False, fail_on=()):
        self.nothing_to_order, self.fail_on, self.started_with = nothing_to_order, fail_on, []

    def stream(self, state, config=None):
        self.started_with.append(state)
        supplier = state["supplier"]
        yield {"analysis": {"analysis_output": {"summary": "s"}, "analysis_attempts": [attempt(1)]}}
        if supplier in self.fail_on:
            raise RuntimeError(f"model call failed for {supplier}")
        yield {"evaluation": {"evaluation_result": {"ready": True}, "analysis_attempts": [attempt(2)]}}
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
    monkeypatch.setattr(pipeline, "WORD_RETRY_SECONDS", 0)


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


# ----- several suppliers at once

FIVE_SUPPLIERS = THREE_SUPPLIERS + "4,Item D,Fourth Supplier,200,9\n5,Item E,Fifth Supplier,200,9\n"


class MeetingGraph(StandInGraph):
    """Each supplier waits inside its run until as many as `together` are there, so the run can only
    finish when that many are run at the same time. Counts the most there at once."""

    def __init__(self, together, finish_last=None):
        super().__init__()
        self.meeting, self.lock = threading.Barrier(together, timeout=10), threading.Lock()
        self.now = self.most = 0
        self.finish_last, self.others_done = finish_last, threading.Event()

    def stream(self, state, config=None):
        with self.lock:
            self.now += 1
            self.most = max(self.most, self.now)
        self.meeting.wait()
        if state["supplier"] == self.finish_last:
            self.others_done.wait(timeout=10)
        yield from super().stream(state, config)
        with self.lock:
            self.now -= 1
            if self.now == 1:
                self.others_done.set()


def test_three_suppliers_are_run_at_the_same_time_and_come_back_in_the_order_of_the_csv(run):
    graph = MeetingGraph(together=3, finish_last="Sandori Foods")
    response, events, _ = run(THREE_SUPPLIERS, mode="stream", graph=graph)
    assert graph.most == 3
    names = ["Sandori Foods", "Second Supplier", "Third Supplier"]
    for kind in ("reports", "requests", "emails"):
        assert [d["supplier"] for d in response[kind]] == names
    assert [d["supplier"] for step, d in events if step == "finish"][-1] == "Sandori Foods"   # the last to finish
    assert {d["supplier"] for step, d in events if step == "file_ready"} == set(names)


@pytest.mark.parametrize("limit, most", [(1, 1), (2, 2), (3, 3)])
def test_no_more_suppliers_are_run_at_once_than_the_setting_allows(run, monkeypatch, limit, most):
    monkeypatch.setattr(settings, "suppliers_at_once", limit)
    graph = MeetingGraph(together=1)
    real_stream = graph.stream

    def slow(state, config=None):
        for event in real_stream(state, config):
            time.sleep(0.02)
            yield event
    graph.stream = slow
    response, _, _ = run(FIVE_SUPPLIERS, graph=graph)
    assert graph.most == most and len(response["reports"]) == 5


def test_suppliers_run_at_once_are_recorded_apart(monkeypatch, output_dirs, tmp_path):
    """Each supplier's steps, tokens and error in its own entry, the entries in the order of the CSV."""
    monkeypatch.setattr(run_record, "RUNS_DIR", tmp_path)
    meeting = threading.Barrier(3, timeout=10)

    def analysis(state):
        meeting.wait()
        run_record.note_usage("model", 100 * (1 + NAMES.index(state["supplier"])), 1)
        meeting.wait()
        if state["supplier"] == "Second Supplier":
            raise RuntimeError("model call failed")
        return {"report_md": f"# Report for {state['supplier']}"}

    class Graph:
        def stream(self, state, config=None):
            yield {"analysis": run_record.instrument("analysis", analysis)(state)}

    NAMES = ["Sandori Foods", "Second Supplier", "Third Supplier"]
    monkeypatch.setattr(pipeline, "purchasing_graph", Graph())
    response = pipeline._run_pipeline(THREE_SUPPLIERS, "stock.csv", embed_files=True)
    recorded = json.loads((tmp_path / f"{response.run_id}.json").read_text(encoding="utf-8"))["groups"]
    assert [g["supplier"] for g in recorded] == NAMES
    assert [g["status"] for g in recorded] == ["completed", "failed", "completed"]
    for n, g in enumerate(recorded, 1):
        assert [step["node"] for step in g["nodes"]] == ["analysis"]
        assert g["totals"]["tokens"] == {"model": {"input_tokens": 100 * n, "output_tokens": 1}}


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
    assert state["analysis_attempts"] == [attempt(1), attempt(2)]       # added to by two nodes
    assert state["document_issues"] == ["issue", "another issue"]
    assert state["report_md"] == "# Report for Sandori Foods"


@pytest.mark.parametrize("mode", ["embed", "stream", "disk"])
def test_one_supplier_failing_leaves_the_others_to_be_run(run, mode):
    response, events, _ = run(csv=THREE_SUPPLIERS, mode=mode, graph=StandInGraph(fail_on=["Second Supplier"]))
    failure = {"supplier": "Second Supplier", "document": None, "error": "RuntimeError: model call failed for Second Supplier"}
    assert response["failures"] == [failure]
    notice, *reports = response["reports"]
    for drafts in (reports, response["requests"], response["emails"]):
        assert [d["supplier"] for d in drafts] == ["Sandori Foods", "Third Supplier"]
    # the failed supplier has a file of its own in place of its drafts
    assert notice["filename"] == "not_completed_2025-04-05_Second_Supplier_RUN.docx"
    text = word_text(io.BytesIO(base64.b64decode(notice["content_base64"])))
    assert "This supplier was not completed because of an error." in text and "Item B (2)" in text and "Run id: RUN" in text
    if mode == "stream":
        assert ("supplier_failed", failure) in events and events[-1][0] == "complete"
        assert notice["filename"] in [detail["filename"] for step, detail in events if step == "file_ready"]


def test_a_run_with_no_failure_names_none(run):
    assert run()[0]["failures"] == []


def test_a_run_in_which_every_supplier_fails_ends_with_the_first_error(run):
    graph = StandInGraph(fail_on=["Sandori Foods", "Second Supplier"])
    with pytest.raises(RuntimeError, match="model call failed for Sandori Foods"):
        run(graph=graph)
    assert [state["supplier"] for state in graph.started_with] == ["Sandori Foods", "Second Supplier"]


def word_conversion_failing(monkeypatch, text: str, times: int) -> list:
    """Makes the conversion to Word of the given text fail the given number of times; returns the
    tries made at it."""
    to_word, tries = pipeline.markdown_to_docx_bytes, []

    def convert(content):
        if content == text:
            tries.append(content)
            if len(tries) <= times:
                raise ValueError("cannot convert")
        return to_word(content)

    monkeypatch.setattr(pipeline, "markdown_to_docx_bytes", convert)
    return tries


def test_a_word_file_that_fails_once_is_made_at_the_second_try(run, monkeypatch):
    tries = word_conversion_failing(monkeypatch, "# Request for Sandori Foods", times=1)
    response, _, record = run()
    assert len(tries) == 2 and response["requests"][0]["filename"].endswith(".docx")
    assert not any("plain text" in issue for issue in record.finished["Sandori Foods"]["state"]["document_issues"])


def test_a_draft_that_cannot_be_made_into_a_word_file_is_sent_as_plain_text(run, monkeypatch):
    word_conversion_failing(monkeypatch, "# Request for Sandori Foods", times=2)
    response, _, record = run()
    draft = response["requests"][0]
    assert draft["filename"] == "pr_2025-04-05_Sandori_Foods_RUN.txt"
    text = base64.b64decode(draft["content_base64"]).decode("utf-8-sig")
    assert text.startswith("This document could not be converted to Word") and "\r\nRequest for Sandori Foods" in text
    # every other draft is as usual, and the operator finds the reason in the run record
    assert response["failures"] == [] and response["reports"][0]["filename"].endswith(".docx")
    assert ("pr: no Word file, plain text instead: ValueError: cannot convert"
            in record.finished["Sandori Foods"]["state"]["document_issues"])


def test_a_word_file_that_cannot_be_saved_is_saved_as_text_and_can_be_downloaded(run, api, monkeypatch, output_dirs):
    save = pipeline.save_docx

    def save_docx(kind, filename, content):
        if kind != "pr":
            return save(kind, filename, content)
        (output_dirs["pr"] / filename).write_bytes(b"half a file")
        raise OSError("connection lost")

    monkeypatch.setattr(pipeline, "save_docx", save_docx)
    run(csv=CSV_HEAD + "1,Item A,Sandori Foods,500,10\n", mode="disk")
    name = "pr_2025-04-05_Sandori_Foods_RUN.txt"
    assert [f.name for f in output_dirs["pr"].iterdir()] == [name]
    download = api.get("/api/output/download", params={"filename": name}, headers=API_KEY)
    assert download.status_code == 200 and download.headers["content-type"].startswith("text/plain")
    assert "Request for Sandori Foods" in download.content.decode("utf-8-sig")


def nothing_can_be_saved(monkeypatch, output_dirs, tmp_path):
    """The output folder cannot be written to: a file stands where it should be."""
    (tmp_path / "blocked").write_text("")
    for kind in output_dirs:
        output_dirs[kind] = tmp_path / "blocked" / kind


def test_a_quality_report_that_cannot_be_saved_does_not_cost_the_buyer_the_drafts(run, monkeypatch, output_dirs, tmp_path):
    nothing_can_be_saved(monkeypatch, output_dirs, tmp_path)
    response, _, record = run()
    assert len(response["reports"]) == len(response["requests"]) == len(response["emails"]) == 2
    assert "evaluation" not in record.finished["Sandori Foods"]["files"]


def test_the_plain_text_version_reads_without_the_markup_but_marks_what_would_be_red():
    text = docx_utils.markdown_to_text_bytes(
        "## Items\n\n[[red]]***Delete** this*[[/red]]\nKeep [[red]]*not this*[[/red]] that\n\n"
        "| Item | Lead |\n| --- | --- |\n| 김치 | ==22== weeks |\n").decode("utf-8-sig")
    assert text.split("\r\n")[2:] == ["Items", "", "[red] Delete this", "Keep [red] not this [/red] that", "",
                                      "| Item | Lead |", "| 김치 | 22 weeks |", ""]


def test_a_failed_supplier_is_recorded_with_its_error(run):
    _, _, record = run(graph=StandInGraph(fail_on=["Second Supplier"]))
    assert record.finished["Sandori Foods"]["error"] is None
    failed = record.finished["Second Supplier"]
    assert isinstance(failed["error"], RuntimeError)
    assert failed["state"]["analysis_attempts"] == [attempt(1)]


# ----- errors on the way, through the real graph

def model_call_failed(*args, **kwargs):
    raise RuntimeError("model call failed")


def word_text(source) -> str:
    """The text of a Word file: its paragraphs, then its tables."""
    document = docx.Document(source)
    cells = [cell.text for table in document.tables for row in table.rows for cell in row.cells]
    return "\n".join([p.text for p in document.paragraphs] + cells)


@pytest.fixture
def real_run(case, record, analysis, monkeypatch, output_dirs, stand_in_judge, tmp_path):
    """Runs the example through the real graph, with the recorded answers in place of the models and
    the given functions of services/agents replaced; returns the response (None when the run ends
    with an error), the text of the quality report saved and the supplier's run record."""
    # Keep the simulated clock consistent with the recorded analysis.
    monkeypatch.setattr(settings, "run_date", case["run_date"])

    def run_example(**replaced):
        answers = {"run_analysis_agent": lambda *a, **k: (copy.deepcopy(analysis), copy.deepcopy(case["history"])),
                   "run_analysis_rewrite": model_call_failed,
                   "run_approval_agent": lambda payload: {
                       "purpose": record["outputs"]["approval"]["purpose"],
                       "justification": [{"heading": "Lead time", "text": "The refit adds four weeks.",
                                          "source_document_ids": [1]}]},
                   "run_email_draft_agent": lambda payload: record["outputs"]["email_text"],
                   "history_notes": lambda *a: []}
        for name, answer in {**answers, **replaced}.items():
            monkeypatch.setattr(agents, name, answer)
        monkeypatch.setattr(run_record, "RUNS_DIR", tmp_path / "runs")
        try:
            response = pipeline._run_pipeline(case["csv"], "stock.csv", embed_files=True).model_dump()
        except RuntimeError as e:
            assert str(e) == "model call failed"
            response = None
        [saved] = output_dirs["evaluation"].iterdir()
        [run_file] = (tmp_path / "runs").glob("*.json")
        kept = json.loads(run_file.read_text(encoding="utf-8"))
        [supplier] = kept["groups"]
        assert kept["status"] == supplier["status"]
        assert supplier["outputs"]["files"]["evaluation"] == saved.name
        return response, word_text(str(saved)), supplier

    return run_example


def report_text(response: dict) -> str:
    return word_text(io.BytesIO(base64.b64decode(response["reports"][0]["content_base64"])))


def test_a_run_without_errors_is_recorded_as_completed(real_run):
    response, quality, supplier = real_run()
    assert supplier["status"] == "completed" and supplier["error"] is None and response["failures"] == []
    assert "Not made" not in report_text(response) and "Not made" not in quality
    assert "rewrite limit" not in report_text(response)


def test_an_error_with_the_email_leaves_the_report_and_the_request(real_run):
    response, quality, supplier = real_run(run_email_draft_agent=model_call_failed)
    assert len(response["reports"]) == len(response["requests"]) == 1 and response["emails"] == []
    assert response["failures"] == [{"supplier": "Sandori Foods", "document": "email_draft",
                                     "error": "RuntimeError: model call failed"}]
    assert ("Not made because of an error: the supplier email. Run this supplier again, or write it by hand."
            in report_text(response))
    assert "Not made: stopped at the supplier email, on RuntimeError: model call failed" in quality
    assert "Purchase request uses valid source document IDs (P3)" in quality        # the request's checks kept
    assert supplier["status"] == "incomplete" and supplier["error"] == "email_draft: RuntimeError: model call failed"
    assert sorted(supplier["outputs"]["files"]) == ["analysis", "evaluation", "pr"]


def test_an_error_with_the_request_leaves_the_report_and_the_email(real_run):
    response, quality, _ = real_run(run_approval_agent=model_call_failed)
    assert len(response["reports"]) == len(response["emails"]) == 1 and response["requests"] == []
    assert "Not made because of an error: the purchase request." in report_text(response)
    assert "Not made: stopped at the purchase request" in quality and "(E4)" in quality


def test_errors_with_both_leave_the_report(real_run):
    response, quality, supplier = real_run(run_approval_agent=model_call_failed, run_email_draft_agent=model_call_failed)
    assert len(response["reports"]) == 1 and response["requests"] == response["emails"] == []
    assert {f["document"] for f in response["failures"]} == {"pr", "email_draft"}
    assert "the purchase request and the supplier email. Run this supplier again, or write them by hand." in report_text(response)
    # the same error in both, each named with the step it stopped at
    assert "stopped at the purchase request, on" in quality and "stopped at the supplier email, on" in quality
    assert {f["step"] for f in supplier["failed_documents"]} == {"approval", "email_draft"}
    assert supplier["status"] == "incomplete"


def test_a_request_whose_check_stops_on_an_error_is_not_delivered_unchecked(real_run):
    response, quality, supplier = real_run(approval_checks=model_call_failed)
    assert response["requests"] == [] and len(response["emails"]) == 1
    assert "stopped at the check on the purchase request" in quality
    assert not supplier["outputs"]["pr_md"]


LIMIT = "produced after the rewrite limit was reached"


def test_drafts_made_after_the_rewrite_limit_say_so_above_the_remaining_problems(real_run, analysis):
    analysis["summary"] = None
    response, _, supplier = real_run(run_analysis_rewrite=lambda *a: copy.deepcopy(analysis))
    assert len(supplier["analysis_attempts"]) == 3                              # the first and two rewrites
    request = word_text(io.BytesIO(base64.b64decode(response["requests"][0]["content_base64"])))
    for text, line in ((report_text(response), f"This analysis was {LIMIT}."),
                       (request, f"This purchase request is based on an analysis {LIMIT}.")):
        assert f"{line} The remaining problems are listed below." in text
        assert text.index(line) < text.index("Must be corrected before use")


def test_an_email_made_after_the_rewrite_limit_says_so_with_the_remaining_problem(real_run):
    class SameAgain:
        def invoke(self, messages):
            return "Could you confirm the stock level we hold?"
    response, _, supplier = real_run(run_email_draft_agent=lambda payload: "Could you confirm the stock level we hold?",
                                     _llm=lambda *a, **k: SameAgain())
    email = word_text(io.BytesIO(base64.b64decode(response["emails"][0]["content_base64"])))
    assert f"This email was {LIMIT} (3 drafts)." in email and "Found internal terminology: stock level" in email
    assert LIMIT not in report_text(response)                                   # the analysis itself passed


def three_drafts(real_run, fails: dict[str, set[str]]):
    """A run whose email drafts are the keys of fails, in their order; each one fails the checks named
    with it, and one that names the stock level is stopped by code before the judge."""
    texts = list(fails)

    class Rewrite:
        drafts = iter(texts[1:])

        def invoke(self, messages):
            return next(self.drafts)

    def judge(payload, requests, **kw):
        checks = {c: {"pass": c not in fails[requests], "detail": "", "note": f"{c} is wrong in: {requests}"}
                  for c in qc.EMAIL_CHECK_NAMES}
        return {**qc.verdict(checks), "checks": checks}

    writer = Rewrite()
    response, quality, supplier = real_run(run_email_draft_agent=lambda payload: texts[0],
                                           _llm=lambda *a, **k: writer, email_checks=judge)
    return word_text(io.BytesIO(base64.b64decode(response["emails"][0]["content_base64"]))), quality, supplier


@pytest.mark.parametrize("fails, used", [
    ({"Draft one?": {"E1", "E2"}, "Draft two?": {"E2"}, "Draft three?": {"E1", "E2", "E3"}}, 2),
    # code found one term, but what else is wrong with that draft was not checked
    ({"Draft one?": {"E1", "E2"}, "What is our stock level?": set(), "Draft three?": {"E1", "E2", "E3"}}, 1),
    ({"Draft one?": {"E2", "E5"}, "Draft two?": {"E2"}, "Draft three?": {"E2", "E5"}}, 2),  # fewest warnings
])
def test_the_email_is_the_draft_with_the_fewest_problems_once_the_rewrites_are_used_up(real_run, fails, used):
    email, quality, supplier = three_drafts(real_run, fails)
    text = list(fails)[used - 1]
    assert text in email and not any(other in email.split("Dear ")[1] for other in fails if other != text)
    assert f"This email was {LIMIT} (3 drafts)." in email and f"E2 is wrong in: {text}" in email
    assert f"(3 drafts; draft {used} used, the one with the fewest problems)" in quality
    record = supplier["email_validation"]
    assert record["used_draft"] == used and record["attempts"] == 3 and record["passed"] is False
    assert [d["email_text"] for d in record["log"]] == list(fails)              # every draft is kept


def test_of_email_drafts_with_as_many_problems_the_latest_is_used(real_run):
    email, quality, supplier = three_drafts(real_run, {"Draft one?": {"E2"}, "Draft two?": {"E1"}, "Draft three?": {"E3"}})
    assert "Draft three?" in email and supplier["email_validation"]["used_draft"] is None
    assert "(3 drafts).  " in quality or "(3 drafts)." in quality


def test_an_email_code_stopped_every_time_is_still_in_the_quality_report(real_run):
    drafts = {"What are our stock level and risk level?": set(), "What is our risk level?": set(),
              "Is our stock level or our internal analysis of use?": set()}
    email, quality, supplier = three_drafts(real_run, drafts)
    assert "What is our risk level?" in email and supplier["email_validation"]["used_draft"] == 2
    assert "still failed after the last rewrite (3 drafts): Found internal terminology: risk level." in quality


def test_a_run_stopped_after_the_analysis_checks_keeps_their_results_in_the_quality_report(real_run, monkeypatch):
    monkeypatch.setattr(agents.documents, "render_analysis_report", model_call_failed)
    response, quality, supplier = real_run()
    assert response is None and supplier["status"] == "failed"
    assert "Run stopped: at the analysis report, on RuntimeError: model call failed" in quality
    assert "Result (attempt 1): Ready: all" in quality
    assert "History findings cite the supporting documents (J1b)" in quality                             # the judge's checks included
    assert "No results: the run stopped before the documents were finished." in quality


def test_a_run_stopped_before_any_check_says_so_in_the_quality_report(real_run):
    response, quality, _ = real_run(run_analysis_agent=model_call_failed)
    assert response is None
    assert "Run stopped: at the analysis, on RuntimeError: model call failed" in quality
    assert "No results: the run stopped before the first checks were finished." in quality


def test_a_run_stopped_at_the_rewrite_shows_what_the_code_checks_found(real_run, analysis):
    analysis["summary"] = None
    _, quality, _ = real_run()
    assert "at the rewrite of the analysis" in quality
    assert "Not decided: the run stopped before the judge's checks were finished." in quality
    assert "Output format (C1)" in quality and "Fail" in quality
    assert "(J1b)" not in quality


def test_a_quality_report_that_cannot_be_saved_does_not_hide_the_error_that_stopped_the_run(
        monkeypatch, output_dirs, tmp_path, capsys):
    nothing_can_be_saved(monkeypatch, output_dirs, tmp_path)
    monkeypatch.setattr(pipeline, "purchasing_graph", StandInGraph(fail_on=["Sandori Foods"]))
    record = StandInRecord()
    with pytest.raises(RuntimeError, match="model call failed"):
        pipeline._run_pipeline_inner(CSV_HEAD + "1,Item A,Sandori Foods,500,10\n", "stock.csv", None, True, record)
    assert record.finished["Sandori Foods"]["files"] == {}
    assert "not saved as text either" in capsys.readouterr().out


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


def request_judge(*failing):
    """Stands in for the checks on the purchase request: draft n fails the checks in failing[n - 1]
    (the last entry for every later draft)."""
    from services.quality_checks import APPROVAL_CHECK_NAMES, verdict
    drafts = []

    def checks(payload, approval, problems, judge, retries):
        fails = failing[min(len(drafts), len(failing) - 1)]
        drafts.append(approval["purpose"])
        results = {c: {"pass": c not in fails, "detail": f"{c} read", "note": f"{c} is wrong." if c in fails else ""}
                   for c in APPROVAL_CHECK_NAMES}
        return {**verdict(results), "checks": results}
    return checks


def request_rewriter(sent):
    """Stands in for the approval agent's rewrite: a new purpose each time; keeps the feedback sent."""
    def rewrite(payload, previous, feedback):
        sent.append(feedback)
        return {**previous, "purpose": f"Approval is requested, draft {len(sent) + 1}."}
    return rewrite


def test_a_purchase_request_that_fails_a_blocking_check_is_rewritten(real_run):
    sent = []
    response, quality, supplier = real_run(approval_checks=request_judge({"P1b"}, set()),
                                           run_approval_rewrite=request_rewriter(sent))
    request = word_text(io.BytesIO(base64.b64decode(response["requests"][0]["content_base64"])))
    [feedback] = sent
    assert "P1b (Purchase request quotes figures as given): P1b read" in feedback and "P1a" not in feedback
    assert "Approval is requested, draft 2." in request and "The text of this purchase request was" not in request
    assert len(supplier["approval_attempts"]) == 2 and supplier["approval_used_attempt"] is None
    assert supplier["outputs"]["approval"]["purpose"] == "Approval is requested, draft 2."
    assert "Drafts: 2." in quality


def test_a_purchase_request_that_keeps_failing_is_the_draft_with_the_fewest_failures_and_says_so(real_run):
    sent = []
    response, quality, supplier = real_run(approval_checks=request_judge({"P1a", "P1b"}, {"P1c"}, {"P1a", "P1b"}),
                                           run_approval_rewrite=request_rewriter(sent))
    request = word_text(io.BytesIO(base64.b64decode(response["requests"][0]["content_base64"])))
    assert len(sent) == 2 and len(supplier["approval_attempts"]) == 3 and supplier["approval_used_attempt"] == 2
    assert "Approval is requested, draft 2." in request
    assert f"The text of this purchase request was {LIMIT}." in request and "P1c is wrong." in request
    assert "P1b is wrong." not in request and "draft 2 used, the one with the fewest blocking failures" in quality


def test_a_warning_alone_does_not_rewrite_the_purchase_request(real_run):
    _, _, supplier = real_run(approval_checks=request_judge({"P2"}), run_approval_rewrite=model_call_failed)
    assert supplier["status"] == "completed" and len(supplier["approval_attempts"]) == 1


def test_only_the_problems_of_the_draft_used_are_reported(real_run):
    def rewrite(payload, previous, feedback):
        return {**previous, "justification": [{**previous["justification"][0], "source_document_ids": [1]}]}

    def first_draft(payload):
        return {"purpose": "Approval is requested.", "justification": [
            {"heading": "Lead time", "text": "The refit adds four weeks.", "source_document_ids": [99]}]}

    def checks(payload, approval, problems, judge, retries):
        return request_judge({"P3"} if problems else set())(payload, approval, problems, judge, retries)
    _, _, supplier = real_run(run_approval_agent=first_draft, run_approval_rewrite=rewrite, approval_checks=checks)
    assert supplier["approval_attempts"][0]["problems"] and not supplier["approval_attempts"][1]["problems"]
    assert not [i for i in supplier["document_issues"] if i.startswith("purchase request")]


def test_wrong_but_valid_document_reaches_p1c_and_rewrite_replaces_the_document(real_run, monkeypatch):
    from services import quality_checks as qc

    def first(payload):
        wrong = 3
        return {"purpose": "Please approve.", "justification": [
            {"heading": "Lead time", "text": "The refit adds four weeks.", "source_document_ids": [wrong]}]}

    def judge(spec, prompt, checks, retries=2):
        verdicts = {key: {"pass": True, "evidence": "ok"} for key in checks}
        if "P1c" in checks:
            draft = json.loads(prompt.split("TEXT WRITTEN\n")[1].split("\n\nCHECKS")[0])
            payload = json.loads(prompt.split("INPUT GIVEN TO THE WRITER\n")[1].split("\n\nTEXT WRITTEN")[0])
            if draft == first(payload):
                verdicts["P1c"] = {"pass": False, "evidence": "Wrong source.", "note": "Check the refit notice."}
        return verdicts

    def rewrite(inputs, previous, feedback):
        assert "Wrong source." in feedback
        right = 1
        return {**previous, "justification": [{**previous["justification"][0], "source_document_ids": [right]}]}

    monkeypatch.setattr(qc, "run_judge", judge)
    _, _, supplier = real_run(run_approval_agent=first, run_approval_rewrite=rewrite)
    original, revised = supplier["approval_attempts"]
    assert original["checks"]["P3"]["pass"] and not original["checks"]["P1c"]["pass"]
    assert revised["checks"]["P1c"]["pass"] and revised["checks"]["P3"]["pass"]
    assert "sandori_seaweed_new_listings" in original["pr_md"]
    assert "sandori_lead_time_notice" in revised["pr_md"]
    assert "sandori_seaweed_new_listings" not in revised["pr_md"]
