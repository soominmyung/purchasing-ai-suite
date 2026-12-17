"""
Agents and the pipeline graph: Analysis, Approval (the purchase request's
narrative), Email Draft with its check, and the evaluation node's judge. The analysis
report, the rest of the purchase request and the email's item lines are assembled in code
(services/documents.py).
"""
import json
import re
from typing import Any, TypedDict, Annotated
import operator

import copy
import time

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, BaseMessage
from langgraph.graph import StateGraph, END
from langchain_openai import ChatOpenAI

from config import settings
from services import documents
from services.item_grouping import data_issue_lines
# The purchase request and the email are written from their prompts' rules alone: no example
# documents are retrieved as style samples.
from services.vector_store import search_history, similar_supplier_documents
from services.prompts import (
    ANALYSIS_AGENT_SYSTEM,
    ANALYSIS_REVISION_REQUEST,
    APPROVAL_AGENT_SYSTEM,
    EMAIL_DRAFT_AGENT_SYSTEM,
    EMAIL_REVISION_REQUEST_TEMPLATE,
    EMAIL_REVISION_SYSTEM_SUFFIX,
)
from services.quality_checks import (
    BLOCKING, CHECK_NAMES, SEVERITY, approval_checks, approval_markdown, code_checks, email_checks, email_markdown,
    evaluate_analysis, evaluation_markdown, judge_spec,
)
from services.run_record import failed_step, instrument


# Model per agent, recorded with every run (services/run_record.py).
AGENT_MODELS = {
    # chosen in three steps (README, Model choice): the candidates that got the figures wrong, ran
    # over the time limit or were refused by the provider were ruled out on two test cases with a
    # known right answer; of the three left (with claude-sonnet-5-5 and gpt-6-luna) it wrote the
    # most specific questions and actions from the history; its first answers were then checked
    # on the 25 evaluation cases
    "analysis": "gpt-6.1-sol",
    # chosen over gpt-6-luna, gpt-5.4-mini and gpt-4o on the same 25 inputs, at set efforts
    # (every output reviewed): carries facts, figures and wording over without additions
    "approval": "gpt-6.1-sol",
    # chosen over gpt-5.4-mini and gpt-6-luna at set efforts, on 25 inputs in three rounds
    # (every email reviewed): writes the analyst's points as plain questions about this order, as
    # the prompt sets out; gpt-5.4-mini copied them in whatever the prompt said
    "email_draft": "gpt-6.1-sol",
    "email_rewrite": "gpt-6.1-sol",
    # The judges, one call per output. The analysis and the purchase request: the settings in
    # config.py (judge_model, judge_effort).
    "analysis_judge": settings.judge_model,
    "approval_judge": settings.judge_model,
    # The email: its own judge, of another family than the email writer, for the blocking checks
    # (a failure sends the draft back to be rewritten) and the warnings alike
    "email_judge": "claude-haiku-5-5",
}
# Reasoning effort per agent, set explicitly so a change of API default cannot change a run unseen
# (left to the API, the default differs by model: medium on
# gpt-6.1-sol and gpt-6-luna, high on claude-sonnet-5-5). None: the model takes no effort setting,
# or it is left to the API. Recorded with every run (scripts/run_dev_case.py).
AGENT_EFFORT = {
    "analysis": "medium",
    "approval": "low",  # no issue in 25 at low as at medium, in less than half the time
    "email_draft": "low",
    "email_rewrite": "low",
    "analysis_judge": settings.judge_effort,
    "approval_judge": settings.judge_effort,
    "email_judge": "medium",
}


def judge_for(role: str) -> str:
    """One judge's model and effort, as services/quality_checks.run_judge takes them."""
    return judge_spec(AGENT_MODELS[role], AGENT_EFFORT.get(role))


def judge_label(role: str) -> str:
    """One judge as the quality-check document names it."""
    effort = AGENT_EFFORT.get(role)
    return f"`{AGENT_MODELS[role]}`" + (f" (effort {effort})" if effort else "")


def agents_used() -> dict[str, dict[str, Any]]:
    """Each agent's model and effort: one entry per agent, recorded with every run
    (services/run_record.py, scripts/run_dev_case.py)."""
    return {role: {"model": model, "effort": AGENT_EFFORT.get(role)} for role, model in AGENT_MODELS.items()}


def _llm(model: str, effort: str | None = None):
    """A chat model by name: OpenAI by default, Anthropic for "claude-..." (or "anthropic:..."),
    Google for "gemini-...". effort: the reasoning effort (low, medium, high, ...) for the models
    that take one; None leaves it to the API."""
    if model.startswith("gemini-"):
        from langchain_google_genai import ChatGoogleGenerativeAI
        from services.quality_checks import _key
        return ChatGoogleGenerativeAI(model=model, google_api_key=_key("GEMINI_API_KEY", "GOOGLE_API_KEY"),
                                      temperature=0, timeout=settings.llm_timeout_seconds,
                                      max_retries=settings.llm_retries)
    if model.startswith(("claude-", "anthropic:")):
        from langchain_anthropic import ChatAnthropic
        from services.quality_checks import _key
        extra = {"output_config": {"effort": effort}} if effort else {}
        return ChatAnthropic(model=model.removeprefix("anthropic:"), api_key=_key("ANTHROPIC_API_KEY", "CLAUDE_API_KEY"),
                             max_tokens=16000, timeout=settings.llm_timeout_seconds,  # thinking counts; default temperature only
                             max_retries=settings.llm_retries, **extra)
    if model.startswith("local:"):
        # vLLM's OpenAI-compatible server. Thinking is switched off where a model's chat template
        # has it (Qwen3.5), as the training targets are final answers.
        # Mistral models use vLLM's Mistral tokenizer, which takes no chat-template arguments.
        name = model.removeprefix("local:")
        extra = {} if "ministral" in name.lower() else {"chat_template_kwargs": {"enable_thinking": False}}
        return ChatOpenAI(model=name, base_url=settings.local_llm_url,
                          api_key=settings.local_llm_api_key or "none", temperature=0,
                          max_tokens=settings.local_llm_max_tokens,
                          timeout=max(settings.llm_timeout_seconds, 300), max_retries=settings.llm_retries,
                          extra_body=extra)
    # gpt-5 and later reasoning models take an effort, and temperature 0 only at effort "none" (no
    # reasoning); at any other effort only their default temperature
    kwargs = {} if model.startswith(("gpt-5", "gpt-6")) else {"temperature": 0}
    if effort and model.startswith(("gpt-5", "gpt-6")):
        kwargs["reasoning_effort"] = effort
        if effort == "none":
            kwargs["temperature"] = 0
    return ChatOpenAI(model=model, api_key=settings.openai_api_key,
                      timeout=settings.llm_timeout_seconds, max_retries=settings.llm_retries, **kwargs)


# ----- History retrieval for the Analysis Agent -----
# One retrieval, in code, before the model is called: the documents about this supplier or
# these items from the window before the snapshot date, a few per scope (see search_history).
# Each document keeps the supplier and items named in its header, so the model is told what
# it applies to rather than guessing it. The model never writes a search query.
def retrieve_history(supplier: str, items: list[dict], as_of: str) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    pairs = [(str(i.get("item_code") or ""), str(i.get("item_name") or "")) for i in items]
    return search_history(supplier, pairs, as_of=as_of, months=settings.history_window_months,
                          per_scope=settings.history_docs_per_scope)


def history_notes(supplier: str, as_of: str) -> list[str]:
    """For the report's opening section: documents dated in the retrieval period that are filed
    under a supplier name like this one but not the same, and so were not retrieved. They are
    pointed out, not added: whether it is the same supplier is for a person to say."""
    lines = []
    for other in similar_supplier_documents(supplier, as_of, settings.history_window_months):
        n = other["in_period"]
        if n == 1:
            lines.append(f"History: 1 document dated in the period searched is filed under a similar supplier "
                         f"name, '{other['name']}', and was not used in this analysis. If it is the same supplier "
                         f"as '{supplier}', correct the name on its Supplier line so that it is found.")
        elif n > 1:
            lines.append(f"History: {n} documents dated in the period searched are filed under a similar supplier "
                         f"name, '{other['name']}', and were not used in this analysis. If it is the same supplier "
                         f"as '{supplier}', correct the name on their Supplier line so that they are found.")
    return lines


def history_for_model(docs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """What the model sees of each document: a number (cited by proposed changes, resolved back
    to the file name by code), its header fields and its text."""
    return [{"id": n, "supplier": d.get("supplier") or "", "items": d.get("items") or [],
             "item_codes": d.get("item_codes") or [], "date": d.get("date") or "", "text": d.get("text") or ""}
            for n, d in enumerate(docs, 1)]


def _extract_json_from_text(text: str) -> dict | list:
    """Extract JSON block from markdown/text."""
    # ```json ... ``` or ``` ... ```
    m = re.search(r"```(?:json)?\s*([\s\S]*?)```", text)
    if m:
        return json.loads(m.group(1).strip())
    # {...} or [...]
    m = re.search(r"(\{[\s\S]*\}|\[[\s\S]*\])", text)
    if m:
        return json.loads(m.group(1))
    return json.loads(text.strip())


# ----- Referenced documents (recorded by code, not by the model) -----
def document_references(docs: list[dict[str, Any]]) -> list[dict[str, str]]:
    """One row per history document the analysis was given."""
    return [{"source": d.get("source") or "(file name not recorded)",
             "supplier": d.get("supplier") or "",
             "items": ", ".join(d.get("items") or d.get("item_codes") or []),
             "date": d.get("date") or ""} for d in docs]


# ----- The analysis -----
# One call, its output fields in the order the model is to work in: the findings from the
# documents, the changes, each changed item's figures after them, the stock findings, then the
# questions, actions and summary written from those figures. The report is assembled in code, so
# the order of the fields does not have to follow the report's.

def analysis_history(input_json: dict[str, Any],
                     history_override: list[dict[str, Any]] | None = None) -> tuple[list[dict[str, Any]], dict | None]:
    """The history documents for the analysis: retrieved in code, or supplied as documents
    (history_override) for evaluation and training."""
    if history_override is not None:
        return history_override, None
    return retrieve_history(str(input_json.get("supplier") or ""), input_json.get("items", []),
                            str(input_json.get("snapshot_date") or ""))


def from_model(out: dict[str, Any]) -> dict[str, Any]:
    """The model writes the stock findings in their own field, after the changes; the rest of the
    pipeline takes all findings from "findings"."""
    if not isinstance(out, dict) or "unparsed_output" in out:
        return out
    out = dict(out)
    stock = out.pop("stock_findings", None)
    if isinstance(stock, list) and isinstance(out.get("findings"), list):
        out["findings"] = out["findings"] + stock
    return out


def to_model(analysis: dict[str, Any]) -> dict[str, Any]:
    """An analysis as the model wrote it, for a rewrite: stock findings back in their own field and
    the fields in the model's order."""
    found = [f for f in analysis.get("findings") or [] if isinstance(f, dict)]
    stock = [f for f in found if isinstance(f.get("basis"), dict) and f["basis"].get("stock")]
    shown = {"findings": [f for f in found if f not in stock]}
    for k in ("supplier_lead_time", "lead_time_changes", "quantity_changes", "figures_after_changes"):
        shown[k] = analysis.get(k)
    shown["stock_findings"] = stock
    for k in ("critical_questions", "recommended_actions", "summary"):
        shown[k] = analysis.get(k)
    return {**shown, **{k: v for k, v in analysis.items() if k not in shown and k not in ("references",)}}


def _analysis_call(messages: list[BaseMessage]) -> dict[str, Any]:
    answer = _llm(AGENT_MODELS["analysis"], AGENT_EFFORT["analysis"]).invoke(messages)
    # .text joins the text blocks; Claude models with thinking return a list of blocks as content
    text = answer.text if hasattr(answer, "text") else str(answer)
    try:
        out = _extract_json_from_text(text)
    except Exception:
        out = None
    # not JSON: kept for the run record; the format check (C1) fails it
    return from_model(out) if isinstance(out, dict) else {"unparsed_output": text}


def run_analysis_agent(
    input_json: dict[str, Any],
    history_override: list[dict[str, Any]] | None = None,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """
    Analysis Agent: input = { snapshot_date, supplier, items[] }.
    History is retrieved in code (or supplied for evaluation and training) and passed with the
    items in one call. Returns (analysis, history_docs): the documents exactly as the model was
    given them, for the evaluation node.
    """
    docs, window = analysis_history(input_json, history_override)
    user_text = json.dumps({**input_json, "history": history_for_model(docs)}, ensure_ascii=False)
    analysis = _analysis_call([SystemMessage(content=ANALYSIS_AGENT_SYSTEM), HumanMessage(content=user_text)])
    if "unparsed_output" not in analysis:
        analysis["references"] = {"documents": document_references(docs), "window": window}
    return analysis, docs


def run_approval_agent(payload: dict[str, Any]) -> dict[str, Any]:
    """Approval Agent: the purchase request's Purpose and Justification, for the approvers.
    payload comes from documents.approval_input."""
    user = json.dumps(payload, ensure_ascii=False)
    out = _llm(AGENT_MODELS["approval"], AGENT_EFFORT["approval"]).invoke([
        SystemMessage(content=APPROVAL_AGENT_SYSTEM),
        HumanMessage(content=user),
    ])
    text = out.content if hasattr(out, "content") else str(out)
    try:
        result = _extract_json_from_text(text)
        return result if isinstance(result, dict) else {"unparsed_output": text}
    except Exception:
        return {"unparsed_output": text}


def run_email_draft_agent(payload: dict[str, Any]) -> str:
    """Email Draft Agent: plain-text supplier email. payload comes from documents.email_input."""
    llm = _llm(AGENT_MODELS["email_draft"], AGENT_EFFORT["email_draft"])
    user = json.dumps(payload, ensure_ascii=False)
    out = llm.invoke([
        SystemMessage(content=EMAIL_DRAFT_AGENT_SYSTEM),
        HumanMessage(content=user),
    ])
    return out.content if hasattr(out, "content") else str(out)


def run_evaluation_agent(
    supplier: str,
    items: list[dict],
    analysis_output: dict[str, Any],
    history_docs: list[dict[str, Any]] | None = None,
    snapshot_date: str | None = None, code: dict[str, Any] | None = None,
) -> tuple[str, dict[str, Any]]:
    """
    Check the analysis against the rubric in services/quality_checks.py: deterministic
    checks in code, judgement checks by a model other than the one that wrote it.
    Returns (report markdown, structured result). code: the code checks, when already run.
    """
    result = evaluate_analysis(supplier, items, analysis_output, history_docs or [],
                               judge=judge_for("analysis_judge"), snapshot_date=snapshot_date,
                               retries=settings.judge_retries, code=code)
    return evaluation_markdown(supplier, result, judge=judge_label("analysis_judge")), result
# ----- LangGraph Implementation -----

class PurchasingState(TypedDict):
    """LangGraph state definition."""
    snapshot_date: str
    supplier: str
    items: list[dict]
    # Problems in the input data, written by code and placed first in the report
    data_issue_lines: list[str]
    # Documents filed under a similar supplier name and so not retrieved, listed with them
    history_notes: list[str]

    # Inter-agent result passing
    analysis_output: dict[str, Any]
    report_md: str
    approval: dict[str, Any]          # the approval agent's Purpose and Justification
    approval_input: dict[str, Any]    # what the approval agent was given, for its check
    approval_check: dict[str, Any]    # checks on its text (P1-P3)
    pr_md: str
    email_text: str                   # the email agent's text, as checked
    email_md: str                     # the email draft with its item lines and note
    email_check: dict[str, Any]       # the email judge's checks on its requests (E1-E7)
    # Problems found while assembling the documents (bad citations, missing placeholder)
    document_issues: Annotated[list[str], operator.add]
    # The purchase request or the email when an error kept it from being made: document, step, error
    failed_documents: Annotated[list[dict], operator.add]
    # The run id, shown at the foot of the report and in the purchase request
    run_id: str
    evaluation_md: str
    evaluation_result: dict[str, Any]
    
    # Loop control
    iteration_count: int
    correction_feedback: str
    is_valid_email: bool
    # Every email check, for the run record only (the rewrite receives correction_feedback)
    validation_log: Annotated[list[dict], operator.add]
    
    # History documents supplied instead of retrieved, for evaluation and training (optional)
    history_override: list[dict]

    # History documents the Analysis Agent was given, passed to the evaluation node
    history_docs: list[dict]
    # The analysis rewrite loop: every attempt (output, checks, the feedback sent), the feedback
    # waiting for the next rewrite, how many rewrites have been made, and how many of those a
    # failed code check asked for (the judge's checks asked for the rest)
    analysis_attempts: Annotated[list[dict], operator.add]
    analysis_feedback: str
    analysis_rewrites_done: int
    analysis_code_rewrites: int
    analysis_used_attempt: int          # set when an earlier attempt is used for the documents

# The state keys with a reducer above: a node's update adds to them instead of replacing them
ACCUMULATED_KEYS = ("validation_log", "document_issues", "analysis_attempts", "failed_documents")


def merge_update(state: dict[str, Any], update: dict[str, Any] | None) -> None:
    """One node's update folded into a state kept outside the graph (the API's run record, a
    development run), as the graph does it: the accumulated lists are extended, every other key
    is replaced."""
    for k, v in (update or {}).items():
        if k in ACCUMULATED_KEYS:
            state.setdefault(k, []).extend(v)
        else:
            state[k] = v


def analysis_node(state: PurchasingState):
    input_json = {
        "snapshot_date": state["snapshot_date"],
        "supplier": state["supplier"],
        "items": state["items"],
    }
    out, history_docs = run_analysis_agent(input_json, history_override=state.get("history_override"))
    # only when the history was retrieved from the store, not supplied with the case
    notes = ([] if state.get("history_override") is not None
             else history_notes(state["supplier"], state["snapshot_date"]))
    return {"analysis_output": out, "history_docs": history_docs, "analysis_rewrites_done": 0,
            "analysis_code_rewrites": 0, "history_notes": notes}


def _blocking_failures(checks: dict[str, dict[str, Any]]) -> list[str]:
    """Blocking checks that failed, as lines for the rewrite request. A check the judge could
    not answer is not one: there is nothing to correct."""
    return [f"{k} ({CHECK_NAMES.get(k, k)}): {v.get('detail') or ''}" for k, v in checks.items()
            if SEVERITY.get(k) == BLOCKING and v.get("pass") is False]


def run_analysis_rewrite(input_json: dict[str, Any], docs: list[dict[str, Any]], previous: dict[str, Any],
                         feedback: str) -> dict[str, Any]:
    """The analysis agent corrects its own output: the same input, its previous answer, and the
    checks it failed. It returns the whole analysis again: findings are cited by the questions,
    changes and actions, so correcting one part alone can leave the citations pointing at the wrong
    finding. The references carry over."""
    user_text = json.dumps({**input_json, "history": history_for_model(docs)}, ensure_ascii=False)
    out = _analysis_call([
        SystemMessage(content=ANALYSIS_AGENT_SYSTEM),
        HumanMessage(content=user_text),
        AIMessage(content=json.dumps(to_model(previous), ensure_ascii=False)),
        HumanMessage(content=feedback),
    ])
    if "unparsed_output" in out:
        return previous  # an answer that is not JSON changes nothing; the checks still fail
    out["references"] = previous.get("references")
    return out


def evaluation_node(state: PurchasingState):
    """Checks the analysis; a blocking failure sends it back for a rewrite. The code checks and
    the judge's checks each have rewrites of their own (analysis_rewrites for each), so that
    rewrites spent on a code check leave what the judge finds its chance to be corrected.

    Code checks come first: if one fails and a rewrite for the code checks is left, the judge is
    not called, as the analysis will change. Otherwise the judge's checks run too; a blocking one
    that fails sends the analysis back while a rewrite for the judge's checks is left, with every
    blocking failure of the attempt, a code check's included."""
    analysis, items = state["analysis_output"], state["items"]
    docs, snapshot = state.get("history_docs") or [], state["snapshot_date"]
    started = time.perf_counter()
    done, code_done = state.get("analysis_rewrites_done", 0), state.get("analysis_code_rewrites", 0)
    code = code_checks(items, analysis, docs, snapshot)
    code_failed = _blocking_failures(code)
    result, sent_back_by = None, None  # the checks that ask for the rewrite: "code" or "judge"
    if code_failed and code_done < settings.analysis_rewrites:
        checks, failed, judged, sent_back_by = code, code_failed, False, "code"
    else:
        report, result = run_evaluation_agent(state["supplier"], items, analysis, history_docs=docs,
                                              snapshot_date=snapshot, code=code)
        checks, failed, judged = result["checks"], _blocking_failures(result["checks"]), True
        judge_failed = _blocking_failures({k: v for k, v in checks.items() if k not in code})
        if judge_failed and done - code_done < settings.analysis_rewrites:
            sent_back_by = "judge"
    feedback = (ANALYSIS_REVISION_REQUEST.replace("{failures}", "\n".join(f"- {line}" for line in failed))
                if sent_back_by else "")
    attempt = {"attempt": done + 1, "output": copy.deepcopy(analysis),
               "blocking_failed": len(failed),
               "checks": checks, "judged": judged, "feedback": feedback or None, "sent_back_by": sent_back_by,
               "seconds": round(time.perf_counter() - started, 2)}
    update = {"analysis_attempts": [attempt], "analysis_feedback": feedback}
    if sent_back_by == "code":
        update["analysis_code_rewrites"] = code_done + 1
    if result is not None:
        update.update({"evaluation_md": report, "evaluation_result": result})
    if not feedback and failed:
        # Rewrites used up and still failing: the documents use the attempt with the fewest blocking
        # failures (a later one can be worse, for example findings renumbered and citations broken).
        tried = (state.get("analysis_attempts") or []) + [attempt]
        best = min(tried, key=lambda a: (a.get("blocking_failed", 99), a["attempt"]))
        if best["attempt"] != attempt["attempt"]:
            best_report, best_result = run_evaluation_agent(state["supplier"], items, best["output"],
                                                            history_docs=docs, snapshot_date=snapshot)
            update.update({"analysis_output": best["output"], "analysis_used_attempt": best["attempt"],
                           "evaluation_md": best_report, "evaluation_result": best_result})
    return update


def rewrite_node(state: PurchasingState):
    """The analysis agent corrects what the checks found."""
    out = run_analysis_rewrite({"snapshot_date": state["snapshot_date"], "supplier": state["supplier"],
                                "items": state["items"]}, state.get("history_docs") or [],
                               state["analysis_output"], state["analysis_feedback"])
    return {"analysis_output": out, "analysis_rewrites_done": state.get("analysis_rewrites_done", 0) + 1}


def after_evaluation(state: PurchasingState):
    return "rewrite" if state.get("analysis_feedback") else "documents"


def report_node(state: PurchasingState):
    """The analysis report, assembled in code."""
    analysis = state["analysis_output"]
    lines = state.get("data_issue_lines")
    if lines is None:
        lines = data_issue_lines(state["items"])
    md = documents.render_analysis_report(
        state["supplier"], state["snapshot_date"], state["items"], analysis,
        state.get("history_docs") or [], (analysis.get("references") or {}).get("window"),
        list(lines) + (state.get("history_notes") or []), state.get("run_id") or "")
    return {"report_md": md}

def approval_node(state: PurchasingState):
    """The purchase request: the approval agent writes Purpose and Justification, code the rest.
    Reached only when an item is due for a request after the analysis (after_report)."""
    analysis, items, docs = state["analysis_output"], state["items"], state.get("history_docs") or []
    approval, payload = None, {}
    if documents.items_to_request(items, analysis, state["snapshot_date"]):
        payload = documents.approval_input(state["supplier"], items, analysis, docs, state["snapshot_date"])
        approval = run_approval_agent(payload)
    md, problems = documents.render_purchase_request(
        state["supplier"], state["snapshot_date"], items, analysis, docs, approval, state.get("run_id") or "")
    return {"approval": approval or {}, "approval_input": payload, "pr_md": md,
            "document_issues": [f"purchase request: {p}" for p in problems]}

def approval_check_node(state: PurchasingState):
    """Checks on the purchase request's text, added to the quality-check document. Runs beside
    the email steps, since nothing waits for it."""
    if not state.get("approval"):
        return {}
    problems = [p.removeprefix("purchase request: ") for p in state.get("document_issues") or []
                if p.startswith("purchase request: ")]
    result = approval_checks(state.get("approval_input") or {}, state["approval"], problems,
                             judge=judge_for("approval_judge"), retries=settings.judge_retries)
    return {"approval_check": result}

def finish_node(state: PurchasingState):
    """Runs once the evaluation and both document branches are done. The purchase request's red
    draft note gets the blocking checks not passed and the warnings, which the buyer settles
    before submitting (the judge's results arrive only now, as the documents do not wait for
    them). The analysis report gets the analysis checks not passed at its top, so a buyer who
    receives only the report (every item Low) still sees when its conclusion needs checking; its
    top also names a document that an error kept from being made. Both say so when the analysis
    still failed once its rewrites were used up.
    The quality-check document, with every result, goes to the operator."""
    evaluation = state.get("evaluation_result") or {}
    failed = {d["document"] for d in state.get("failed_documents") or []}
    not_made = documents.not_made_note([name for key, name in DOCUMENT_NAMES.items() if key in failed])
    update = {"report_md": documents.fill_check_notes(
                  state.get("report_md") or "", [evaluation],
                  first=not_made + documents.rewrite_limit_note(evaluation, "This analysis was")),
              "pr_md": documents.fill_check_notes(
                  state.get("pr_md") or "", [evaluation, state.get("approval_check") or {}],
                  first=documents.rewrite_limit_note(evaluation, "This purchase request is based on an analysis"))
              if state.get("pr_md") else ""}  # no purchase request when every item is still Low
    if state.get("evaluation_result"):
        md = evaluation_markdown(state["supplier"], state["evaluation_result"], judge=judge_label("analysis_judge"),
                                 run_id=state.get("run_id") or "",
                                 snapshot_date=state.get("snapshot_date") or "",
                                 attempts=state.get("analysis_attempts") or [],
                                 used_attempt=state.get("analysis_used_attempt"))
        update["evaluation_md"] = md + document_sections(state)
    if state.get("email_md"):
        # the note lists the warnings; a blocking check still failed is in the note already (email_doc_node)
        warnings = {c: v for c, v in ((state.get("email_check") or {}).get("checks") or {}).items()
                    if v.get("severity") != BLOCKING}
        update["email_md"] = documents.fill_check_notes(state["email_md"], [{"checks": warnings}])
    return update

def email_draft_node(state: PurchasingState):
    """The email agent's text. After a failed check, rewritten with the reasons it failed
    (AGENT_MODELS["email_rewrite"])."""
    payload = documents.email_input(state["snapshot_date"], state["supplier"], state["items"],
                                    state["analysis_output"])
    if state.get("correction_feedback") and state["iteration_count"] > 0:
        llm = _llm(AGENT_MODELS["email_rewrite"], AGENT_EFFORT["email_rewrite"])
        feedback_prompt = EMAIL_REVISION_REQUEST_TEMPLATE.replace("{feedback}", state["correction_feedback"])
        out = llm.invoke([
            SystemMessage(content=EMAIL_DRAFT_AGENT_SYSTEM + EMAIL_REVISION_SYSTEM_SUFFIX),
            HumanMessage(content=json.dumps(payload, ensure_ascii=False) + feedback_prompt),
        ])
        email_text = out.content if hasattr(out, "content") else str(out)
    else:
        email_text = run_email_draft_agent(payload)
    return {"email_text": email_text, "iteration_count": state.get("iteration_count", 0) + 1}

LEAK_KEYWORDS = ["stock level", "weeks to oos", "risk level", "internal analysis", "replenishment timeline", "wks_to_oos"]


def check_email(email_text: str, other_refs: list[dict], payload: dict[str, Any]) -> dict[str, Any]:
    """The check on the email agent's own text (the item lines, written in code, are not part of
    it). In code: internal terms, and items outside the email named by name or code. Then the
    email judge (AGENT_MODELS["email_judge"]), one call for E1-E7 against the email agent's input
    (payload): E1-E3 are blocking, E4-E7 warnings. Returns passed (no blocking check failed),
    check (keywords, items or judge), feedback (the reasons of the blocking checks failed) and,
    when the judge ran, result (its verdicts)."""
    email = documents.email_for_check(email_text)
    leaks = [k for k in LEAK_KEYWORDS if k in email.lower()]
    if leaks:
        return {"passed": False, "check": "keywords", "feedback": f"Found internal terminology: {', '.join(leaks)}"}
    named = documents.items_named(email, other_refs)
    if named:
        return {"passed": False, "check": "items",
                "feedback": f"Names {', '.join(named)}, which {'is' if len(named) == 1 else 'are'} not part of this "
                            f"order; leave {'it' if len(named) == 1 else 'them'} out."}
    requests = documents.email_parts(email_text)[0]["requests"]
    result = email_checks(payload, requests, judge=judge_for("email_judge"), retries=settings.judge_retries)
    reasons = [str(result["checks"][c].get("note") or result["checks"][c].get("detail") or "").strip()
               for c in result["failed"]]
    return {"passed": not result["failed"], "check": "judge", "feedback": " ".join(r for r in reasons if r),
            "result": result}


def validator_node(state: PurchasingState):
    """The email's check (check_email); a blocking failure sends the email back to be rewritten.
    The judge's verdicts on the draft are kept: those on the last draft give the warnings in the
    email's note and the email's part of the quality-check document."""
    refs = documents.email_other_items(state["snapshot_date"], state["items"], state["analysis_output"])
    payload = documents.email_input(state["snapshot_date"], state["supplier"], state["items"], state["analysis_output"])
    res = check_email(state["email_text"], refs, payload)
    return {"is_valid_email": res["passed"], "correction_feedback": res["feedback"],
            "email_check": res.get("result") or {},  # none when code stopped the draft
            "validation_log": [{"attempt": state.get("iteration_count", 0), "check": res["check"],
                                "passed": res["passed"], "feedback": res["feedback"]}]}

def should_continue(state: PurchasingState):
    if state.get("is_valid_email") or state.get("iteration_count", 0) >= 3:
        return "email_doc"
    return "email_draft"

def email_doc_node(state: PurchasingState):
    """The email draft: everything but the requests is written in code (greeting, purpose, item
    lines, closing, signature, draft note); the check sees only the agent's requests. When the
    last draft still failed a blocking check, it is kept and the draft note says why."""
    failure = "" if state.get("is_valid_email") else (state.get("correction_feedback") or "the reason was not recorded")
    md, problems = documents.render_email(state.get("email_text") or "", state["items"], state["analysis_output"],
                                          state["supplier"], check_failure=failure,
                                          drafts=state.get("iteration_count", 0))
    if failure:
        problems = problems + [f"the email check still failed after the last rewrite: {failure}"]
    return {"email_md": md, "document_issues": [f"email: {p}" for p in problems]}

# Build the graph.
# The analysis is checked, and rewritten on a blocking failure (code or judge), before any
# document is written, so the documents come only from an analysis that passed or used up its
# rewrites. The documents are one node of the main graph, a graph of their own inside it: the
# report, then the purchase request and the supplier email side by side.

# Each branch is a graph of its own, run as one node. LangGraph runs a graph in steps, and a step
# ends only when every node in it has finished, so two branches laid side by side in one graph wait
# for each other at every step (measured: about 30 s for the documents, as when the
# email waited for the purchase request). As one node each, the documents take as long as the
# longer branch. The email's input comes from the analysis and code's figures, not from the
# purchase request, so neither branch needs the other.

# The purchase request and its check
pr_flow = StateGraph(PurchasingState)
pr_flow.add_node("approval", instrument("approval", approval_node))
pr_flow.add_node("approval_check", instrument("approval_check", approval_check_node))
pr_flow.set_entry_point("approval")
pr_flow.add_edge("approval", "approval_check")
pr_flow.add_edge("approval_check", END)
pr_graph = pr_flow.compile()

# The supplier email: the draft, its check in code and by the email judge (a blocking failure
# sends it back to be rewritten), and the assembly in code
email_flow = StateGraph(PurchasingState)
email_flow.add_node("email_draft", instrument("email_draft", email_draft_node))
email_flow.add_node("validator", instrument("validator", validator_node))
email_flow.add_node("email_doc", instrument("email_doc", email_doc_node))
email_flow.set_entry_point("email_draft")
email_flow.add_edge("email_draft", "validator")
email_flow.add_conditional_edges("validator", should_continue, {"email_draft": "email_draft", "email_doc": "email_doc"})
email_flow.add_edge("email_doc", END)
email_graph = email_flow.compile()

PR_KEYS = ("approval", "approval_input", "pr_md", "approval_check")
EMAIL_KEYS = ("email_text", "email_md", "email_check", "iteration_count", "correction_feedback", "is_valid_email")
ADDED_KEYS = ("document_issues", "validation_log")  # lists both branches add to


def branch(graph, keys: tuple[str, ...], document: str):
    """A branch run as one node. It hands back only the keys it writes and, of the lists both
    branches add to, only its own additions: a subgraph returns the whole state, and two branches
    writing the same key in one step would conflict.

    An error in a branch stops that branch only: the analysis report and the other document are
    made all the same. The branch then hands back no document, not even one its check had not
    finished with, but what it added to the lists and the error (failed_documents)."""
    def run(state: PurchasingState):
        out, update = state, {}
        try:
            for out in graph.stream(state, stream_mode="values"):  # the whole state after each step
                pass
            update = {k: out[k] for k in keys if k in out}
        except Exception as e:
            update["failed_documents"] = [{"document": document, "step": failed_step(e, graph.nodes),
                                           "error": f"{type(e).__name__}: {e}"}]
        for k in ADDED_KEYS:
            added = (out.get(k) or [])[len(state.get(k) or []):]
            if added:
                update[k] = added
        return update
    return run


documents_flow = StateGraph(PurchasingState)
documents_flow.add_node("report", instrument("report", report_node))
documents_flow.add_node("purchase_request", branch(pr_graph, PR_KEYS, "pr"))
documents_flow.add_node("email", branch(email_graph, EMAIL_KEYS, "email_draft"))
documents_flow.set_entry_point("report")


def after_report(state: PurchasingState) -> str | list[str]:
    """Every item still Low after the analysis: the run ends with the analysis report, whose Summary
    says so; no purchase request, check or email. Otherwise both branches start."""
    if not documents.items_to_request(state["items"], state["analysis_output"], state["snapshot_date"]):
        return "end"
    return ["purchase_request", "email"]


documents_flow.add_conditional_edges("report", after_report,
                                     {"purchase_request": "purchase_request", "email": "email", "end": END})
documents_flow.add_edge("purchase_request", END)
documents_flow.add_edge("email", END)
documents_graph = documents_flow.compile()

# What the documents step hands back to the main graph
DOCUMENT_KEYS = ("report_md", "approval", "approval_input", "approval_check", "pr_md",
                 "email_text", "email_md", "email_check", "iteration_count", "correction_feedback", "is_valid_email")


def documents_node(state: PurchasingState):
    out = documents_graph.invoke(state)
    update = {k: out[k] for k in DOCUMENT_KEYS if k in out}
    # lists the main graph accumulates: only what the documents added
    update["validation_log"] = out.get("validation_log") or []
    update["document_issues"] = out.get("document_issues") or []
    update["failed_documents"] = out.get("failed_documents") or []
    return update


workflow = StateGraph(PurchasingState)
workflow.add_node("analysis", instrument("analysis", analysis_node))
workflow.add_node("evaluation", instrument("evaluation", evaluation_node))
workflow.add_node("rewrite", instrument("rewrite", rewrite_node))
workflow.add_node("documents", documents_node)
workflow.add_node("finish", finish_node)
workflow.set_entry_point("analysis")
workflow.add_edge("analysis", "evaluation")
# a blocking failure, code or judge, sends the analysis back before any document is written
workflow.add_conditional_edges("evaluation", after_evaluation, {"rewrite": "rewrite", "documents": "documents"})
workflow.add_edge("rewrite", "evaluation")
workflow.add_edge("documents", "finish")
workflow.add_edge("finish", END)

purchasing_graph = workflow.compile()


# The graph's steps as the quality-check document names them, when a run stops in one
STEP_NAMES = {
    "analysis": "the analysis", "evaluation": "the checks on the analysis", "rewrite": "the rewrite of the analysis",
    "report": "the analysis report", "approval": "the purchase request",
    "approval_check": "the check on the purchase request", "email_draft": "the supplier email",
    "validator": "the check on the supplier email", "email_doc": "the assembly of the supplier email",
}


# The two documents that can fail on their own, as the notes name them
DOCUMENT_NAMES = {"pr": "the purchase request", "email_draft": "the supplier email"}


def _where_and_why(step: str, error: str) -> str:
    reason = " ".join(error.split())
    if len(reason) > 500:  # an API error can carry a whole response; the run record holds it all
        reason = reason[:500] + "..."
    return f"at {STEP_NAMES.get(step, step)}, on {reason}" if step else f"on {reason}"


def document_sections(state: dict[str, Any]) -> str:
    """The quality-check document's parts on the purchase request and the supplier email: the
    results of its checks, or where and why it stopped when it was not made."""
    failed = {d["document"]: f"**Not made:** stopped {_where_and_why(d['step'], d['error'])}\n"
              for d in state.get("failed_documents") or []}
    md = ""
    if "pr" in failed:
        md += "\n## Purchase Request Text\n\n" + failed["pr"]
    elif state.get("approval_check"):
        md += approval_markdown(state["approval_check"])
    if "email_draft" in failed:
        md += "\n## Supplier Email\n\n" + failed["email_draft"]
    elif state.get("email_check"):
        md += email_markdown(state["email_check"], state.get("is_valid_email"), state.get("iteration_count", 0))
    return md


def stopped_evaluation(state: dict[str, Any], supplier: str, snapshot_date: str, run_id: str,
                       error: Exception) -> str:
    """The quality-check document of a run that stopped on an error, from the state it had reached:
    where it stopped and why, and the results of the checks done until then."""
    stopped = _where_and_why(failed_step(error), f"{type(error).__name__}: {error}")
    md = evaluation_markdown(supplier, state.get("evaluation_result"), judge=judge_label("analysis_judge"),
                             run_id=run_id, snapshot_date=snapshot_date, attempts=state.get("analysis_attempts") or [],
                             used_attempt=state.get("analysis_used_attempt"), stopped=stopped)
    if "report_md" not in state:
        return md + ("\n## Purchase Request and Supplier Email\n\n"
                     "No results: the run stopped before the documents were finished.\n")
    return md + document_sections(state)
