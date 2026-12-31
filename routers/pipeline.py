"""
Pipeline API: stock CSV -> item grouping -> analysis -> analysis report, purchase request and supplier
email. Generated files can be returned base64-encoded in the response or the stream, for clients
that do not fetch them from the server.
"""
import asyncio
from concurrent.futures import ThreadPoolExecutor
import contextvars
from datetime import date
import base64
import json
import queue
import time
from pathlib import Path
from typing import Any, Callable, NamedTuple

from fastapi import APIRouter, File, HTTPException, Request, UploadFile, Depends
from fastapi.responses import StreamingResponse
from langsmith import traceable

from services.security import verify_api_access, verify_api_key
from config import run_date, settings
from schemas import RunPipelineRequest, RunPipelineResponse
from utils.csv_utils import (
    SNAPSHOT_DATE_KEY, SNAPSHOT_SOURCE_KEY, SNAPSHOT_WARNINGS_KEY, SnapshotDateError, parse_csv_rows,
)
from utils.docx_utils import (
    OUTPUT_DIRS,
    docx_filename,
    markdown_for_web,
    markdown_to_docx_bytes,
    markdown_to_text_bytes,
    save_docx,
    unique_name_parts,
)
from services.documents import render_not_completed
from services.item_grouping import group_by_supplier_and_recommend, screen_rows
from services.agents import (
    agents_used,
    missing_model_keys,
    merge_update,
    purchasing_graph,
    stopped_evaluation,
)
from services.run_record import RunRecord, client_ip
from tracing import trace_config

router = APIRouter()

WORD_RETRY_SECONDS = 1.0  # before the second try at a Word file: a folder on the network can be gone for a moment


@traceable(run_type="chain", name="Purchasing_Pipeline")
def _run_pipeline(
    csv_content: str,
    csv_filename: str,
    progress_callback: Callable[[str, dict[str, Any]], None] | None = None,
    embed_files: bool = False,
    ip: str = "unknown",
) -> RunPipelineResponse:
    """Run the pipeline and keep a run record (services/run_record.py), also when it fails."""
    record = RunRecord(csv_content, csv_filename or "", ip, agents_used())
    try:
        response = _run_pipeline_inner(csv_content, csv_filename, progress_callback, embed_files, record)
    except Exception as e:
        record.finish(error=e)
        raise
    record.finish()
    return response


def _run_pipeline_inner(
    csv_content: str,
    csv_filename: str,
    progress_callback: Callable[[str, dict[str, Any]], None] | None,
    embed_files: bool,
    record: RunRecord,
) -> RunPipelineResponse:
    """Run the pipeline on the content and file name of a CSV, calling progress_callback(step, detail).
    When streaming (progress_callback given) or with embed_files=True, the .docx files are built in
    memory and returned base64-encoded instead of being saved to disk. Up to
    settings.suppliers_at_once suppliers are run at the same time, so progress of several comes
    interleaved; the response keeps the order of the CSV. An error with one supplier
    leaves the others to be run, and one with the purchase request or the email leaves the
    supplier's other documents: the response names what is missing in failures, and the buyer is
    told in the files themselves (a notice in place of the supplier's drafts, or a line at the top
    of its analysis report). Only when every supplier fails as a whole does the run end with an
    error, the first one."""
    stream_mode = progress_callback is not None
    in_memory = stream_mode or embed_files

    def progress(step: str, detail: dict[str, Any] | None = None) -> None:
        if progress_callback:
            progress_callback(step, detail or {})

    progress("csv_parsing", {})
    try:
        rows = parse_csv_rows(csv_content, csv_filename)
    except SnapshotDateError as e:
        raise HTTPException(status_code=400, detail=str(e))
    if not rows:
        raise HTTPException(
            status_code=400,
            detail="No valid CSV rows. Ensure columns: SupplierName, ItemCode, ItemName, AvailableStock, WksToOOS (or similar).",
        )
    record.set_snapshot(rows, (SNAPSHOT_DATE_KEY, SNAPSHOT_SOURCE_KEY, SNAPSHOT_WARNINGS_KEY))
    _require_fresh_snapshot(rows[0][SNAPSHOT_DATE_KEY])
    progress("item_grouping", {})
    groups = group_by_supplier_and_recommend(rows, planning_date=run_date().isoformat())
    if not groups:
        _, excluded = screen_rows(rows)
        reasons = " ".join(e["line"] for e in excluded[:10])
        raise HTTPException(status_code=400, detail=f"No row could be analysed. {reasons}")
    progress("item_grouping_done", {"count": len(groups)})

    # Each supplier's name as it appears in its file names, no two the same
    name_parts = unique_name_parts([g["supplier"] for g in groups])
    with ThreadPoolExecutor(max_workers=max(1, settings.suppliers_at_once)) as pool:
        runs = []
        for group in groups:
            # A copy of this context for each supplier: the run record collects its nodes in its own
            # entry, started here so that the entries are in the order of the CSV, and its LangSmith
            # trace stays under this run's
            context = contextvars.copy_context()
            entry = context.run(record.start_group, group)
            runs.append(pool.submit(context.run, _run_supplier, group, name_parts[group["supplier"]], record,
                                    entry, progress, in_memory))
        results = [run.result() for run in runs]
    if all(r.error for r in results):
        raise results[0].error
    notices: dict[str, list[dict[str, Any]]] = {"not_completed": []}
    for group, r in zip(groups, results):
        if r.error:
            _add_file("not_completed", render_not_completed(group["supplier"], group["snapshot_date"], group["items"],
                                                            record.run_id),
                      "markdown", group, name_parts[group["supplier"]], record.run_id, progress, in_memory, r.files,
                      notices)

    def made(kind: str) -> list[dict[str, Any]]:
        return [document for r in results for document in r.made[kind]]

    response = RunPipelineResponse(
        groups=groups,
        reports=notices["not_completed"] + made("analysis"),
        requests=made("pr"),
        emails=made("email_draft"),
        evaluations=made("evaluation"),
        failures=[f for r in results for f in r.failures],
        run_id=record.run_id,
    )
    if stream_mode:
        progress("complete", {"result": response.model_dump()})
    return response


class SupplierResult(NamedTuple):
    made: dict[str, list[dict[str, Any]]]  # for the response, by kind of document; none when error is set
    files: dict[str, str]                  # the file names, for the run record
    failures: list[dict[str, Any]]         # what could not be made, as the response names it
    error: Exception | None                # what stopped the supplier as a whole


def _run_supplier(group: dict[str, Any], name_part: str, record: RunRecord, entry: dict[str, Any],
                  progress: Callable[..., None], in_memory: bool) -> SupplierResult:
    """One supplier from its items to its documents, and its entry in the run record. An error is
    returned, not raised: the other suppliers are run all the same."""
    supplier = group["supplier"]
    # Filled in as the run goes, so that a run that fails part-way is recorded with what it reached
    final_state: dict[str, Any] = {}
    files: dict[str, str] = {}
    made: dict[str, list[dict[str, Any]]] = {kind: [] for kind in ("analysis", "pr", "email_draft", "evaluation")}
    try:
        _run_graph(group, record.run_id, progress, final_state)
        _add_documents(group, name_part, record.run_id, progress, in_memory, final_state, files, made)
    except Exception as e:
        _save_stopped_evaluation(group, name_part, record.run_id, final_state, files, e)
        record.finish_group(entry, final_state, files, error=e)
        failure = {"supplier": supplier, "document": None, "error": f"{type(e).__name__}: {e}"}
        progress("supplier_failed", failure)
        return SupplierResult({kind: [] for kind in made}, files, [failure], e)
    record.finish_group(entry, final_state, files)
    failures = [{"supplier": supplier, "document": missing["document"], "error": missing["error"]}
                for missing in final_state.get("failed_documents") or []]
    for failure in failures:
        progress("document_failed", failure)
    return SupplierResult(made, files, failures, None)


def _run_graph(group: dict[str, Any], run_id: str, progress: Callable[..., None], final_state: dict[str, Any]) -> None:
    """One supplier through the graph, reporting progress as each node finishes and keeping the
    state the nodes return in final_state."""
    supplier = group["supplier"]
    for event in purchasing_graph.stream(
        {
            "snapshot_date": group["snapshot_date"],
            "supplier": supplier,
            "items": group["items"],
            "data_issue_lines": group.get("data_issue_lines", []),
            "run_id": run_id,
            "iteration_count": 0,
            "is_valid_email": False,
        },
        config=trace_config("Purchasing-Workflow", run_id, "production", supplier),
    ):
        # event: {node_name: {state_key: value}}
        node_name = list(event.keys())[0]
        progress(node_name, {"supplier": supplier})
        merge_update(final_state, event[node_name])


def _make_file(kind: str, filename: str, text: str, to_disk: bool) -> tuple[str, str, bytes, str]:
    """One document as a Word file, built in memory or saved on the server. After a second try that
    fails too, as a plain text file, so that a finished text always reaches its reader. Returns the
    file name, the path saved at (empty when in memory, or when the folder cannot be written to),
    the content, and why it is not a Word file (empty when it is)."""
    for attempt in (1, 2):
        try:
            if not to_disk:
                return filename, "", markdown_to_docx_bytes(text), ""
            saved_path = save_docx(kind, filename, text)
            return filename, saved_path, Path(saved_path).read_bytes(), ""
        except Exception as e:
            reason = f"{type(e).__name__}: {e}"
            if attempt == 1:
                time.sleep(WORD_RETRY_SECONDS)
    filename, content, saved_path = f"{Path(filename).stem}.txt", markdown_to_text_bytes(text), ""
    if to_disk:
        path = OUTPUT_DIRS[kind] / filename
        try:
            path.with_suffix(".docx").unlink(missing_ok=True)  # what a save that broke off may have left
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(content)
            saved_path = str(path)
        except OSError as e:
            reason += f"; not saved as text either ({type(e).__name__})"
    return filename, saved_path, content, reason


def _add_file(
    kind: str,
    text: str,
    text_key: str,
    group: dict[str, Any],
    supplier_part: str,
    run_id: str,
    progress: Callable[..., None],
    in_memory: bool,
    files: dict[str, str],
    outputs: dict[str, list[dict[str, Any]]],
) -> str:
    """One file for the buyer, added to files (for the run record) and outputs (for the response).
    Returns why it is not a Word file, empty when it is."""
    files[kind], saved_path, content, reason = _make_file(
        kind, docx_filename(kind, group["snapshot_date"], supplier_part, run_id), text, to_disk=not in_memory)
    b64 = base64.b64encode(content).decode("ascii")
    outputs[kind].append({
        "snapshot_date": group["snapshot_date"], "supplier": group["supplier"], text_key: markdown_for_web(text),
        "filename": files[kind], "saved_path": saved_path, "content_base64": b64,
    })
    if in_memory:
        progress("file_ready", {"supplier": group["supplier"], "filename": files[kind], "content_base64": b64})
    return reason


def _add_documents(
    group: dict[str, Any],
    supplier_part: str,
    run_id: str,
    progress: Callable[..., None],
    in_memory: bool,
    final_state: dict[str, Any],
    files: dict[str, str],
    outputs: dict[str, list[dict[str, Any]]],
) -> None:
    """One supplier's documents as Word files: each file name goes into files (for the run record)
    and each document into outputs (for the response). progress does nothing unless the client is
    streaming, so file_ready reaches only a streaming client."""
    snapshot_date, supplier = group["snapshot_date"], group["supplier"]

    def note_issue(kind: str, reason: str) -> None:
        if reason:  # kept in the run record
            final_state.setdefault("document_issues", []).append(f"{kind}: no Word file, plain text instead: {reason}")

    def add_draft(kind: str, text: str, text_key: str) -> None:
        note_issue(kind, _add_file(kind, text, text_key, group, supplier_part, run_id, progress, in_memory,
                                   files, outputs))

    # The evaluation report is the operator's. Always saved on the server beside the run record;
    # sent with the drafts only when deliver_evaluation_report is on.
    evaluation_md = final_state.get("evaluation_md", "")
    evaluation_name, evaluation_saved_path, content, reason = _make_file(
        "evaluation", docx_filename("evaluation", snapshot_date, supplier_part, run_id), evaluation_md, to_disk=True)
    note_issue("evaluation", reason)
    if evaluation_saved_path:
        files["evaluation"] = evaluation_name
    if settings.deliver_evaluation_report:
        b64 = base64.b64encode(content).decode("ascii")
        outputs["evaluation"].append({
            "snapshot_date": snapshot_date, "supplier": supplier, "markdown": evaluation_md,
            "checks": final_state.get("evaluation_result"),
            "filename": evaluation_name, "saved_path": "" if in_memory else evaluation_saved_path,
            "content_base64": b64,
        })
        progress("file_ready", {"supplier": supplier, "filename": evaluation_name, "content_base64": b64})

    add_draft("analysis", final_state.get("report_md", ""), "markdown")

    pr_md, email_md = final_state.get("pr_md", ""), final_state.get("email_md", "")
    if not pr_md and not email_md and not final_state.get("failed_documents"):
        # Every item still Low after the analysis: the run ended with the analysis report, whose
        # Summary says so; no purchase request or email file
        progress("nothing_to_request", {"supplier": supplier})
        return
    if pr_md:
        add_draft("pr", pr_md, "markdown")
    if email_md:
        add_draft("email_draft", email_md, "text")


def _save_stopped_evaluation(
    group: dict[str, Any],
    supplier_part: str,
    run_id: str,
    final_state: dict[str, Any],
    files: dict[str, str],
    error: Exception,
) -> None:
    """The quality-check document of a supplier whose run stopped on an error, saved where that of
    a finished run is. A failure here is only printed: the error to report is the one that stopped
    the run."""
    try:
        text = stopped_evaluation(final_state, group["supplier"], group["snapshot_date"], run_id, error)
        name, saved_path, _, reason = _make_file(
            "evaluation", docx_filename("evaluation", group["snapshot_date"], supplier_part, run_id), text, to_disk=True)
        if saved_path:
            files["evaluation"] = name
        if reason:
            print(f"quality-check document not made as a Word file: {reason}")
    except Exception as e:
        print(f"quality-check document not written: {type(e).__name__}")


def _require_fresh_snapshot(snapshot_date: str) -> None:
    """Refuse stock data older than max_snapshot_age_days: the analysis is as of the snapshot
    date, and an older snapshot no longer describes the stock."""
    if not settings.require_fresh_snapshot:
        return
    # run_date() is the actual date of the run, unless RUN_DATE is set to run fixed past data
    # (the example case).
    age = (run_date() - date.fromisoformat(snapshot_date)).days
    if age > settings.max_snapshot_age_days:
        raise HTTPException(
            status_code=400,
            detail=(f"The stock data is from {snapshot_date}, {age} days ago; at most "
                    f"{settings.max_snapshot_age_days} days is accepted. Export a current CSV from SAP and run again."),
        )


def _require_model_keys() -> None:
    missing = missing_model_keys()
    if missing:
        raise HTTPException(status_code=500, detail=f"{', '.join(missing)} not configured")


@router.post("/run", response_model=RunPipelineResponse, dependencies=[Depends(verify_api_access)])
async def run_pipeline_upload(request: Request, file: UploadFile = File(..., description="Stock CSV")):
    """
    Run the pipeline on an uploaded stock CSV. The snapshot date comes from the SnapshotDate line,
    or else from a DDMMYY date in the file name (050425 -> 2025-04-05). The drafts come back
    base64-encoded in the JSON response, not saved on the server; the evaluation report is saved
    on the server in any case.
    """
    _require_model_keys()

    if not file.filename or not file.filename.lower().endswith(".csv"):
        raise HTTPException(status_code=400, detail="CSV file required. Upload a .csv file.")

    content = await file.read()
    try:
        csv_content = content.decode("utf-8")
    except UnicodeDecodeError:
        csv_content = content.decode("cp1252", errors="replace")  # fallback

    csv_filename = file.filename or "stock.csv"
    return _run_pipeline(csv_content, csv_filename, progress_callback=None, embed_files=True,
                         ip=client_ip(request))


async def _stream_pipeline_events(csv_content: str, csv_filename: str, ip: str = "unknown"):
    """Yield the progress events of the pipeline as Server-Sent Events."""
    q: queue.Queue = queue.Queue()

    def progress(step: str, detail: dict[str, Any]) -> None:
        q.put({"step": step, **detail})

    def run_sync() -> None:
        try:
            _run_pipeline(csv_content, csv_filename, progress_callback=progress, ip=ip)
        except Exception as e:
            q.put({"step": "error", "error": str(e)})

    loop = asyncio.get_event_loop()
    task = loop.run_in_executor(None, run_sync)

    while True:
        try:
            msg = await loop.run_in_executor(None, lambda: q.get(block=True, timeout=0.3))
        except queue.Empty:
            if task.done():
                break
            await asyncio.sleep(0.05)
            continue
        if msg.get("step") == "complete":
            yield f"data: {json.dumps(msg)}\n\n"
            break
        if msg.get("step") == "error":
            yield f"data: {json.dumps(msg)}\n\n"
            break
        yield f"data: {json.dumps(msg)}\n\n"

    await task


@router.post("/run/stream", dependencies=[Depends(verify_api_access)])
async def run_pipeline_stream(request: Request, file: UploadFile = File(..., description="Stock CSV")):
    """
    Run the pipeline and stream its progress as Server-Sent Events.
    step: csv_parsing, item_grouping, item_grouping_done; then per supplier the graph's nodes as they
    finish (analysis, evaluation, rewrite, documents, finish), file_ready for each draft, or
    nothing_to_request when every item is Low, document_failed when an error kept its purchase
    request or email from being made, or supplier_failed when its run stopped on an error; complete
    at the end, or error when no supplier could be finished. Several suppliers run at the same time
    and their events come interleaved, each with the supplier's name.
    """
    _require_model_keys()
    if not file.filename or not file.filename.lower().endswith(".csv"):
        raise HTTPException(status_code=400, detail="CSV file required.")
    content = await file.read()
    try:
        csv_content = content.decode("utf-8")
    except UnicodeDecodeError:
        csv_content = content.decode("cp1252", errors="replace")
    csv_filename = file.filename or "stock.csv"
    return StreamingResponse(
        _stream_pipeline_events(csv_content, csv_filename, client_ip(request)),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache, no-store, must-revalidate",
            "X-Accel-Buffering": "no",
            "Connection": "keep-alive",
        },
    )


@router.post("/run/json", response_model=RunPipelineResponse, dependencies=[Depends(verify_api_access)])
def run_pipeline_json(req: RunPipelineRequest, request: Request):
    """
    Run the pipeline on CSV content and a file name sent as JSON (for scripts). To upload a file,
    use POST /api/run.
    """
    _require_model_keys()

    return _run_pipeline(req.csv_content, req.csv_filename or "", ip=client_ip(request))


@router.post("/group-only", dependencies=[Depends(verify_api_key)])
def run_group_only(req: RunPipelineRequest):
    """
    Parse the CSV and group the items only (no LLM call): the recommended order and delivery
    dates and quantities.
    """
    try:
        rows = parse_csv_rows(req.csv_content, req.csv_filename or "")
    except SnapshotDateError as e:
        raise HTTPException(status_code=400, detail=str(e))
    if not rows:
        raise HTTPException(status_code=400, detail="No valid CSV rows.")
    groups = group_by_supplier_and_recommend(rows, planning_date=run_date().isoformat())
    return {"groups": groups}


