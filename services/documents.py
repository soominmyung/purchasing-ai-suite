"""
The documents the pipeline produces, assembled in code from the analysis agent's fields:

- the analysis report, for the buyer: facts first (Findings), then the judgements that cite
  them (Critical Questions, Proposals, Recommended Actions), then the figures per item
- the purchase request, for the approvers: a draft with the open questions and actions in a
  red note, the items table, the approval agent's Purpose and Justification and the
  documents Justification cites
- the supplier email: the email agent's text with the item lines written here

Also the inputs of the approval and email agents, chosen here so that each receives only
what its part of the document needs.

Inline marks (**bold**, *italic*, ==highlight==, [[red]]…[[/red]], [[blue]]…[[/blue]]) and line
breaks in table cells (<br>) are rendered by utils/docx_utils.py.
"""
import json
import math
import re
from datetime import date, timedelta
from typing import Any

from config import run_date
from services.item_grouping import (DATA_ISSUES_HEADING, RISK_ORDER, TOTAL_LEAD_WEEKS,
                                    _build_timing_label_from_weeks, risk_level_from_weeks,
                                    planning_fields, projected_gap, remaining_cover)

REQUESTED_RISKS = ("Critical", "High", "Medium")  # Low is not requested; order dates are months away
APPROVERS = ("Purchasing Manager", "Operations Director", "Finance Officer")
PR_NOTE = ("Draft — to be revised once the questions and actions below are resolved, with current "
           "quantities, dates and figures. Delete this note before submitting.")
EMAIL_NOTE = "Supplier email draft — review and edit internally before use, then delete this note."


# ----------------------------------------------------------------------------- small helpers

def _num(v: Any) -> str:
    if v is None or v == "":
        return "N/A"
    if isinstance(v, (int, float)):
        return f"{v:,.0f}" if float(v).is_integer() else f"{v:,.1f}"
    return str(v)


def _risk(level: str) -> str:
    """Critical in bold red in tables and headings (not inside the model's sentences)."""
    return "[[red]]**Critical**[[/red]]" if level == "Critical" else (level or "N/A")


def _changed(original: Any, proposed: Any) -> str:
    """A proposed change: pipeline value → proposed value, highlighted as a whole."""
    return f"=={_num(original)} → {_num(proposed)}=="


def _red(text: str) -> str:
    return f"[[red]]*{text}*[[/red]]"


def _label(text: str) -> str:
    """What a line is about, at its start, in bold blue: a date's name, a finding's number and
    subject, a question's or an action's number, what a proposal changes."""
    return f"[[blue]]**{text}**[[/blue]]"


def _bold_names(text: str, items: list[dict]) -> str:
    """The items' names in bold where the text gives them in full (the longest first, as one name
    can begin with another)."""
    names = sorted({str(it.get("item_name")) for it in items if it.get("item_name")}, key=len, reverse=True)
    if not names:
        return text
    return re.sub(r"(?<!\w)(" + "|".join(map(re.escape, names)) + r")(?!\w)", r"**\1**", text)


def _cell(text: Any) -> str:
    return str(text).replace("|", "/").replace("\n", " ")


def _list(value: Any) -> list:
    return value if isinstance(value, list) else []


def _codes(entry: dict) -> list[str]:
    return [str(c) for c in _list(entry.get("items"))]


def _risk_of(it: dict) -> str:
    """The item's risk level after any lead-time change (its pipeline level otherwise)."""
    return it.get("risk_new") or it.get("risk_level")


def ordered_items(items: list[dict]) -> list[dict]:
    """Most urgent first: by risk level (after any lead-time change), then by weeks to stockout."""
    def key(it: dict):
        level = _risk_of(it)
        wks = it.get("wks_to_oos")
        return (RISK_ORDER.index(level) if level in RISK_ORDER else len(RISK_ORDER),
                wks if isinstance(wks, (int, float)) else math.inf)
    return sorted(items, key=key)


def requested_items(items: list[dict]) -> list[dict]:
    return [it for it in ordered_items(items) if _risk_of(it) in REQUESTED_RISKS]


# Written into the analysis report's Summary when every item is still Low after the analysis; the
# run ends with the report
NOTHING_TO_REQUEST = ("**No purchase request or supplier email was prepared:** every item is Low risk after this "
                      "analysis, with its latest order date months away.")


def items_to_request(items: list[dict], analysis: dict, snapshot_date: str | None) -> list[dict]:
    """The items due for a purchase request, by their risk level after the analysis's lead-time
    changes (an item Low at 18 weeks may not be at the analysis's lead time)."""
    return requested_items(with_lead_times(items, analysis if isinstance(analysis, dict) else {}, snapshot_date))


def changes_by_item(analysis: dict) -> dict[str, dict[str, dict]]:
    """{item_code: {"qty": change}}; the first quantity change per item counts."""
    out: dict[str, dict[str, dict]] = {}
    for ch in _list(analysis.get("quantity_changes")):
        if isinstance(ch, dict) and ch.get("item_code") is not None:
            out.setdefault(str(ch["item_code"]), {}).setdefault("qty", ch)
    return out


def _proposed_quantity(item: dict, ch: dict) -> Any:
    return ch.get("qty", {}).get("proposed_quantity", item.get("suggested_quantity")) if ch.get("qty") else item.get("suggested_quantity")


# ----------------------------------------------------------------------------- lead times

def lead_time_entries(analysis: dict) -> dict[str, dict]:
    """{item_code: its lead_time_changes entry}; an item's first entry counts (two are a check failure)."""
    out: dict[str, dict] = {}
    for e in _list((analysis or {}).get("lead_time_changes")):
        if isinstance(e, dict):
            for code in _codes(e):
                out.setdefault(code, e)
    return out


def _weeks(v: Any) -> float | None:
    return v if isinstance(v, (int, float)) and not isinstance(v, bool) and v > 0 else None


def with_lead_times(items: list[dict], analysis: dict, snapshot_date: str | None) -> list[dict]:
    """Each item with its final lead time and what follows from it, calculated here: the risk
    level (Critical below the lead time, High below lead time + 8, Medium below lead time + 17)
    and the latest order date (latest delivery date minus the lead time). Weeks to stockout, the
    latest delivery date and the suggested quantity do not change. An order date that would fall
    before the planning date is set to the planning date and marked, with the date it should
    have been placed by; an item overdue at the default lead time is given that date too."""
    entries = lead_time_entries(analysis)
    out = []
    for it in items:
        e = dict(it)
        entry = entries.get(str(it.get("item_code")))
        lead = _weeks((entry or {}).get("lead_time_weeks")) or TOTAL_LEAD_WEEKS
        e["lead_time_weeks"] = lead
        delivery = it.get("recommended_latest_delivery_date")
        if lead == TOTAL_LEAD_WEEKS:
            if snapshot_date and it.get("recommended_latest_po_timing") == "overdue":
                e["po_should_have"] = (date.fromisoformat(delivery) - timedelta(weeks=lead)).isoformat()
        else:
            e["lead_time_changed"] = True
            new_risk = risk_level_from_weeks(remaining_cover(it), lead)
            if new_risk != it.get("risk_level") and new_risk != "N/A":
                e["risk_new"] = new_risk
            if snapshot_date and delivery and delivery != "N/A":
                new_po = date.fromisoformat(delivery) - timedelta(days=round(lead * 7))
                snap = date.fromisoformat(it.get("planning_date") or snapshot_date)
                if new_po < snap:
                    e["po_new"], e["po_should_have"] = snap.isoformat(), new_po.isoformat()
                    e["po_timing_new"] = "overdue"
                else:
                    e["po_new"] = new_po.isoformat()
                    e["po_timing_new"] = _build_timing_label_from_weeks((new_po - snap).days / 7)
        out.append(e)
    return out


def items_after_changes(items: list[dict], changes: dict, snapshot_date: str | None) -> list[dict]:
    """The items as the second analysis step sees them: the figures after the first step's
    changes, in the same fields as the pipeline's (lead time, risk level, latest order date and
    its timing, the gap, and the proposed quantity where one was proposed)."""
    qty = changes_by_item(changes)
    out = []
    for it in with_lead_times(items, changes, snapshot_date):
        e = {k: v for k, v in it.items()
             if k not in ("risk_new", "po_new", "po_should_have", "po_timing_new", "lead_time_changed")}
        e["risk_level"] = _risk_of(it)
        if it.get("po_new"):
            e["recommended_latest_po_date"] = it["po_new"]
            e["recommended_latest_po_timing"] = it.get("po_timing_new") or it.get("recommended_latest_po_timing")
        wks = it.get("wks_to_oos")
        if isinstance(wks, (int, float)) and not isinstance(wks, bool):
            e["expected_stockout_weeks"] = projected_gap(it, it["lead_time_weeks"])
        ch = qty.get(str(it.get("item_code")))
        if ch:
            e["suggested_quantity"] = _proposed_quantity(it, ch)
        out.append(e)
    return out


def _risk_cell(it: dict) -> str:
    if it.get("risk_new"):
        return f"=={_risk(it.get('risk_level'))} → {_risk(it['risk_new'])}=="
    return _risk(it.get("risk_level"))


def _lead_cell(it: dict) -> str:
    lead = it.get("lead_time_weeks") or TOTAL_LEAD_WEEKS
    if it.get("lead_time_changed"):
        return f"=={_num(TOTAL_LEAD_WEEKS)} → {_num(lead)} weeks=="
    return f"{_num(lead)} weeks"


def _overdue_notes(items: list[dict]) -> list[str]:
    """In red, below a table: the date each overdue order should have been placed by, which the
    table does not show (see _order_by)."""
    return [_red(f"{it.get('item_name')} should have been ordered by {it['po_should_have']} "
                 f"(lead time {_num(it.get('lead_time_weeks'))} weeks).")
            for it in items if it.get("po_should_have")]


# ----------------------------------------------------------------------------- findings

def number_findings(analysis: dict, items: list[dict], supplier: str) -> list[dict]:
    """
    The findings as the report shows them, numbered F1, F2, … in two groups: those from the
    documents first, then those from the stock figures; in each, findings about the supplier as a
    whole first, then items most urgent first (by risk after any lead-time change), each item's
    findings in the order written.
    Findings are the facts worth reporting; an item no document names gets no line saying so
    (removed: it repeated one sentence per item and was not a finding).
    Each entry: {label, id (the model's id), items, text, documents, stock}.
    """
    order = {str(it.get("item_code")): n for n, it in enumerate(ordered_items(with_lead_times(items, analysis, None)))}
    names = {str(it.get("item_code")): str(it.get("item_name")) for it in items}
    entries = []
    for n, f in enumerate(_list(analysis.get("findings"))):
        if not isinstance(f, dict):
            continue
        basis = f.get("basis") if isinstance(f.get("basis"), dict) else {}
        codes = [c for c in _codes(f) if c in names]
        entries.append({"id": f.get("id"), "items": codes, "text": str(f.get("text") or "").strip(),
                        "documents": [d for d in _list(basis.get("documents")) if isinstance(d, int)],
                        "stock": bool(basis.get("stock")),
                        "_group": min((order[c] for c in codes), default=-1), "_n": n})
    entries.sort(key=lambda e: (e["stock"], e["_group"], e["_n"]))
    for k, e in enumerate(entries, 1):
        e["label"] = f"F{k}"
        subject = ", ".join(names[c] for c in e["items"]) if e["items"] else supplier
        text = e["text"]
        if text.lower().startswith(subject.lower() + " "):
            text = text[len(subject) + 1:]
        source = "".join(f"[{d}]" for d in e["documents"])  # the group heading says when it is the stock figures
        text = _highlight_changes(text, analysis)
        e["subject"], e["body"] = subject, text
        e["line"] = f"{subject} — {text}" + (f" {source}" if source else "")
        del e["_group"], e["_n"]
    return entries


def _finding_line(entry: dict) -> str:
    """"F3. Item — fact [3]", its number and subject as a label."""
    subject, dash, fact = entry["line"].partition(" — ")
    if not dash:
        return f"{_label(entry['label'] + '.')} {entry['line']}"
    return f"{_label(entry['label'] + '. ' + subject)} — {fact}"


def _findings_lines(numbered: list[dict], analysis: dict) -> list[str]:
    """The report's Findings: the facts from the documents, then those from the stock figures (after
    the proposed changes, when there are any), each under its own heading; an empty group is left out."""
    changed = bool(_list(analysis.get("lead_time_changes")) or _list(analysis.get("quantity_changes")))
    groups = (("From the documents", [e for e in numbered if not e["stock"]]),
              ("From the stock figures" + (" (after the proposed changes)" if changed else ""),
               [e for e in numbered if e["stock"]]))
    out = []
    for title, entries in groups:
        if entries:
            out += [f"### {title}", ""] + [_finding_line(e) for e in entries] + [""]
    return out or ["No findings.", ""]


def _labels(numbered: list[dict]) -> dict[Any, str]:
    return {e["id"]: e["label"] for e in numbered if e["id"] is not None}


def _highlight_changes(text: str, analysis: dict) -> str:
    """Highlight each "pipeline value → proposed value" in the model's text that is one of its
    proposed changes, as the tables do (an arrow that is not a change is left as written; the
    quality check C9 reports it)."""
    from services.quality_checks import ARROW, _figure, change_pairs
    pairs = change_pairs(analysis)
    def mark(m: re.Match) -> str:
        if (_figure(m.group(1)), _figure(m.group(2))) not in pairs:
            return m.group(0)
        start, end = m.start(), m.end()
        if text[max(0, start - 2):start] == "==" and text[end:end + 2] == "==":
            return m.group(0)
        return f"=={m.group(1)} → {m.group(2)}=="  # one arrow form, as in the tables
    return ARROW.sub(mark, text or "")


def _cites(entry: dict, labels: dict[Any, str]) -> str:
    cited = [labels.get(i, f"F? (id {i})") for i in _list(entry.get("findings"))]
    return f" [{', '.join(cited)}]" if cited else ""  # square brackets, as the document numbers


# ----------------------------------------------------------------------------- report sections

def _questions_lines(analysis: dict, supplier: str, labels: dict, keep=None, cite: bool = True,
                     headings: bool = True) -> list[str]:
    """The supplier's questions, then the company's own, each group under a heading of its own, as
    the findings are. headings=False, for the note on top of the purchase request: a bold line,
    with an empty line between the groups."""
    qs = [q for q in _list(analysis.get("critical_questions"))
          if isinstance(q, dict) and str(q.get("question") or "").strip() and (keep is None or keep(q))]
    lines, n = [], 0
    for ask, title in (("supplier", f"Ask {supplier}"), ("internal", "Check internally")):
        group = [q for q in qs if (q.get("ask") == "supplier") == (ask == "supplier")]
        if not group:
            continue
        if lines:
            lines.append("")
        lines += [f"### {title}", ""] if headings else [f"**{title}**"]
        for q in group:
            n += 1
            number = _label(f"{n}.") if headings else f"{n}."
            lines.append(f"{number} {_highlight_changes(q['question'].strip(), analysis)}" + (_cites(q, labels) if cite else ""))
    return lines


def _actions_lines(analysis: dict, labels: dict, keep=None, cite: bool = True, label: bool = True) -> list[str]:
    """label=False: plain numbers, for the red note on top of the purchase request."""
    acts = [a for a in _list(analysis.get("recommended_actions"))
            if isinstance(a, dict) and str(a.get("action") or "").strip() and (keep is None or keep(a))]
    return [f"{_label(f'{n}.') if label else f'{n}.'} {_highlight_changes(a['action'].strip(), analysis)}" + (_cites(a, labels) if cite else "")
            for n, a in enumerate(acts, 1)]


def _proposal_lines(items: list[dict], analysis: dict, labels: dict, supplier: str = "") -> list[str]:
    """Lead times (the supplier's expected one, then each item's final one) and quantity changes."""
    lines, names = [], {str(it.get("item_code")): it.get("item_name") for it in items}

    def add(subject: str, text: str) -> None:
        lines.append(f"{_label(f'{len(lines) + 1}. {subject}')}{text}")

    sl = analysis.get("supplier_lead_time")
    if isinstance(sl, dict) and _weeks(sl.get("lead_time_weeks")):
        add(f"Lead time, {supplier} overall (expected)", f": =={_num(TOTAL_LEAD_WEEKS)} → {_num(sl['lead_time_weeks'])} weeks==: "
            f"{_highlight_changes(str(sl.get('reason') or '').strip(), analysis)}{_cites(sl, labels)}")
    for e in _list(analysis.get("lead_time_changes")):
        if not isinstance(e, dict) or not _weeks(e.get("lead_time_weeks")):
            continue
        who = ", ".join(str(names.get(c, c)) for c in _codes(e))
        weeks = e["lead_time_weeks"]
        shown = (f"{_num(weeks)} weeks (unchanged)" if weeks == TOTAL_LEAD_WEEKS
                 else f"=={_num(TOTAL_LEAD_WEEKS)} → {_num(weeks)} weeks==")
        add(f"Lead time, {who}", f": {shown}: {_highlight_changes(str(e.get('reason') or '').strip(), analysis)}{_cites(e, labels)}")
    for it in ordered_items(items):
        ch = changes_by_item(analysis).get(str(it.get("item_code")), {})
        if ch.get("qty"):
            c = ch["qty"]
            factor = c.get("factor")
            times = f" (×{factor:g})" if isinstance(factor, (int, float)) else ""
            expression = c.get("calculation")
            if isinstance(expression, str) and expression.strip():
                # Asterisks would be read as emphasis by the report renderer.
                display = expression.strip().replace("*", "×").replace("/", "÷")
                times = f" (before rounding up: {display})"
            add(f"{it.get('item_name')} quantity", f" {_changed(c.get('original_quantity'), c.get('proposed_quantity'))}"
                f"{times}: {_highlight_changes(str(c.get('reason') or '').strip(), analysis)}{_cites(c, labels)}")
    return lines


def _order_by(it: dict) -> str:
    """The latest order date: after a lead-time change "old → new", highlighted. An overdue order
    shows the planning date and, in red on the lines below it, "(overdue)" and the weeks the item is
    expected to be out of stock, if any; _overdue_notes gives the date it should have been placed by."""
    old = it.get("recommended_latest_po_date") or "N/A"
    new = it.get("po_new")
    shown = old if not new else f"=={old}==" if new == old else f"=={old} → {new}=="
    if not it.get("po_should_have"):
        return shown
    gap = projected_gap(it, it["lead_time_weeks"]) or 0
    return f"{shown}<br>[[red]](overdue)" + (f"<br>{_num(gap)}-week gap" if gap > 0 else "") + "[[/red]]"


def _quantity(it: dict, ch: dict) -> str:
    if ch.get("qty"):
        return _changed(ch["qty"].get("original_quantity"), ch["qty"].get("proposed_quantity"))
    return _num(it.get("suggested_quantity"))


def _doc_about(doc: dict) -> str:
    """What a history document is about, as shown in the Referenced Documents table."""
    items = ", ".join(doc.get("items") or doc.get("item_codes") or [])
    supplier = doc.get("supplier") or "-"
    return f"{supplier} — {items}" if items else f"{supplier} (supplier-wide)"


def _docs_table(rows: list[tuple[int, dict]]) -> list[str]:
    lines = ["| # | File | Date | About |", "| --- | --- | --- | --- |"]
    for n, d in rows:
        lines.append(f"| {n} | {_cell(d.get('source') or '(file name not recorded)')} | "
                     f"{d.get('date') or '-'} | {_cell(_doc_about(d))} |")
    return lines


CHECK_NOTES = "<!-- check notes -->"  # replaced by fill_check_notes once every check has run


# For the buyer, in plain words and without check ids: what a failed code check means. The
# check's own detail (items and figures) follows.
_PLAIN_CODE = {
    "C1": "The analysis could not be read in full, so parts of this draft may be missing",
    "C2": "An item that is not part of this order is named",
    "C3": "A proposed change does not start from the calculated figure",
    "C4": "A statement rests on a source that does not support it",
    "C5": "A proposed change is incomplete or does not add up",
    "C6": "No action is given for an item that will run out before a new order can arrive",
    "C7": "The summary does not name every item that will run out before a new order can arrive",
    "C8": "The summary is longer than intended",
    "C9": "A changed figure in the text does not match the proposed change",
    "C10": "A figure worked out after a lead-time change is wrong",
    "P2": "Purpose or Justification is longer than intended",
    "P3": "The request has an invalid entry or source reference",
}
# What a judge check looks at, for when the judge could not answer.
_PLAIN_AREA = {
    "J1a": "Whether the analysis faithfully reports past events",
    "J1b": "Whether each historical finding cites the right documents",
    "J1c": "Whether past documents are applied to the right supplier and items",
    "J2a": "Whether the analysis addresses supplier-wide risks to this order",
    "J2b": "Whether the items' problems are addressed by a question, a change or an action",
    "J3a": "Whether each proposed change goes the way its reasons point",
    "J3b": "Whether each proposed change is the right size",
    "J3c": "Whether the same change was left out for an item it also applies to",
    "J4": "The stock figures and timing of shortages in the text",
    "J5": "Whether questions and actions have sound premises and cited reasons",
    "J6": "Whether the actions can be taken in time and bridge critical shortages",
    "J8": "Whether the findings state facts only",
    "P1a": "Purpose and Justification",
    "P1b": "The figures in Purpose and Justification",
    "P1c": "The supporting documents for each Justification entry",
    "E1": "Whether the email reveals anything internal",
    "E2": "Whether facts, figures and conditions match the enquiry",
    "E3": "Whether the email mentions an item outside it",
    "E4": "Whether the email asks every point to clarify",
    "E5": "Whether the email repeats requests or has formatting problems",
    "E6": "Whether the email asks about early supply for every urgent item",
    "E7": "Whether the email commits the buyer, assigns blame or applies pressure",
}


def _plain(cid: str, v: dict) -> str:
    if v.get("pass") is None:
        return f"{_PLAIN_AREA.get(cid, 'One part')} could not be checked automatically; please review it."
    if cid in _PLAIN_CODE:
        return f"{_PLAIN_CODE[cid]}: {v.get('detail') or ''}".rstrip(": ")
    return v.get("note") or f"{_PLAIN_AREA.get(cid, 'One part')} may be wrong; please review it."


def check_note_lines(results: list[dict]) -> list[str]:
    """In red, for the draft, in plain words: what must be corrected (blocking checks not passed
    after the analysis rewrites) and what to check (warnings). Each result is {"checks": {id:
    {pass, detail, severity, note}}}; check ids stay in the quality-check document."""
    from services.quality_checks import BLOCKING
    blocking, incomplete, warnings = [], [], []
    for result in results:
        for cid, v in ((result or {}).get("checks") or {}).items():
            if v.get("pass") is True:
                continue
            group = blocking if v.get("severity") == BLOCKING else warnings
            if v.get("pass") is None and v.get("severity") == BLOCKING:
                group = incomplete
            group.append(f"- {_plain(cid, v)}")
    out = []
    if blocking:
        out += [_red("**Must be corrected before use**")] + [_red(x) for x in blocking] + [""]
    if incomplete:
        out += [_red("**Manual review required before use**")] + [_red(x) for x in incomplete] + [""]
    if warnings:
        out += [_red("**Please check**")] + [_red(x) for x in warnings] + [""]
    return out


def not_made_note(names: list[str]) -> list[str]:
    """The line at the top of the analysis report when another draft could not be made, so that the
    buyer does not take the drafts received for all of them."""
    if not names:
        return []
    them = "it" if len(names) == 1 else "them"
    return [_red(f"**Not made because of an error:** {' and '.join(names)}. Run this supplier again, or write {them} by hand."), ""]


def render_not_completed(supplier: str, snapshot_date: str, items: list[dict], run_id: str) -> str:
    """For the buyer, in place of the drafts of a supplier whose run stopped on an error."""
    return "\n".join([
        f"# Not completed — {supplier}", "", *_date_header(snapshot_date, items), "",
        _red("**This supplier was not completed because of an error.** There is no analysis report, purchase request "
             "or supplier email for it in this run. Run it again, or review it by hand. If it stops again, give the "
             "operator the run id below."), "",
        "## Items not reviewed", "", *[f"- {it.get('item_name')} ({it.get('item_code')})" for it in items], "",
        f"Run id: {run_id}"]) + "\n"


def rewrite_limit_note(result: dict | None, what: str) -> list[str]:
    """The line above the problems of an analysis that still failed a blocking check once its
    rewrites were used up. Nothing for one that passed, or whose checks could only not be answered:
    neither came from the limit. what: how the line starts, in the words of the document it is for."""
    from services.quality_checks import BLOCKING
    failed = any(v.get("severity") == BLOCKING and v.get("pass") is False
                 for v in ((result or {}).get("checks") or {}).values())
    return [_red(f"{what} produced after the rewrite limit was reached. The remaining problems are listed below."),
            ""] if failed else []


def fill_check_notes(markdown: str, results: list[dict], first: list[str] | None = None) -> str:
    """first: lines placed before the check results (not_made_note, rewrite_limit_note)."""
    lines = (first or []) + check_note_lines(results)
    return (markdown or "").replace(CHECK_NOTES + "\n", "\n".join(lines) + ("\n" if lines else ""))


def _plan_day(items: list[dict]) -> str:
    return planning_fields(items).get("planning_date") or run_date().isoformat()


def _requested_day(it: dict) -> str:
    # A missed stockout date remains visible internally, never ask for delivery in the past.
    due = it.get("recommended_latest_delivery_date") or "N/A"
    return max(due, it.get("planning_date") or "") if due != "N/A" else due


def _date_header(snapshot_date: str, items: list[dict]) -> list[str]:
    today = date.fromisoformat(_plan_day(items))
    age = (today - date.fromisoformat(snapshot_date)).days if snapshot_date else 0
    line = f"{_label('Snapshot date:')} {snapshot_date}"
    if age > 0:
        line += f" ({age} day{'s' if age != 1 else ''} before this report)"
    return [line, "", f"{_label('Report date:')} {today.isoformat()}"]


# ----------------------------------------------------------------------------- analysis report

def render_analysis_report(supplier: str, snapshot_date: str, items: list[dict], analysis: dict,
                           history_docs: list[dict], window: dict | None,
                           data_issue_lines: list[str], run_id: str) -> str:
    analysis = analysis if isinstance(analysis, dict) else {}
    numbered = number_findings(analysis, items, supplier)
    labels = _labels(numbered)
    changes = changes_by_item(analysis)
    items = with_lead_times(items, analysis, snapshot_date)
    # CHECK_NOTES: the analysis checks not passed, filled in by agents.finish_node (empty when all
    # passed), so a buyer sees at the top whether the conclusion needs checking
    out = [f"# Purchasing Analysis — {supplier}", "", *_date_header(snapshot_date, items), "", CHECK_NOTES]
    if data_issue_lines:
        out += [DATA_ISSUES_HEADING, *[f"- {ln}" for ln in data_issue_lines], ""]
    out += ["## Summary", ""] + ([NOTHING_TO_REQUEST, ""] if not requested_items(items) else []) + [
        _bold_names(_highlight_changes(str(analysis.get("summary") or "(no summary was returned)").strip(), analysis), items), ""]

    out += ["## Items", "", "| Item | Risk | Weeks to stockout | Lead time | Order by | Quantity |",
            "| --- | --- | --- | --- | --- | --- |"]
    for it in ordered_items(items):
        ch = changes.get(str(it.get("item_code")), {})
        out.append(f"| {_cell(it.get('item_name'))} ({it.get('item_code')}) | {_risk_cell(it)} | "
                   f"{_num(it.get('wks_to_oos'))} | {_lead_cell(it)} | {_order_by(it)} | {_quantity(it, ch)} |")
    out += [""] + _overdue_notes(ordered_items(items)) + ([""] if _overdue_notes(items) else [])

    out += ["## Findings", ""] + _findings_lines(numbered, analysis)
    out += ["## Critical Questions", ""] + (_questions_lines(analysis, supplier, labels)
                                            or ["No open questions for this order."]) + [""]
    out += ["## Proposals", ""] + (_proposal_lines(items, analysis, labels, supplier) or ["No changes proposed."]) + [""]
    out += ["## Recommended Actions", ""] + (_actions_lines(analysis, labels)
                                             or ["No action needed beyond ordering by the recommended dates."]) + [""]

    out += ["## Item Details", ""]
    for it in ordered_items(items):
        ch = changes.get(str(it.get("item_code")), {})
        out += [f"### {it.get('item_name')} ({it.get('item_code')}) — {_risk_cell(it)}", "",
                "| Measure | Value |", "| --- | --- |",
                f"| Available stock | {_num(it.get('available_stock'))} |",
                f"| Weeks to stockout | {_num(it.get('wks_to_oos'))} |",
                f"| Lead time | {_lead_cell(it)} |",
                f"| Order by | {_order_by(it)} |",
                f"| Deliver by | {it.get('recommended_latest_delivery_date') or 'N/A'} |",
                f"| Suggested quantity | {_quantity(it, ch)} |", ""] + _overdue_notes([it]) + (
                [""] if it.get("po_should_have") else [])

    out += ["## Referenced Documents", ""]
    if window:
        rule = (f"History searched: documents dated {window['from']} to {window['to']} "
                f"(last {window['window_months']} months) for this supplier, at most {window['per_scope']} "
                f"supplier-wide and {window['per_scope']} per item.")
        if window.get("left_out"):
            rule += (f" {window['in_window']} documents fell in that period; the {window['left_out']} oldest "
                     "beyond that limit are not included.")
        out += [rule, ""]
    out += (_docs_table(list(enumerate(history_docs, 1))) if history_docs
            else ["No history was found for this supplier or these items."]) + [""]
    out += [f"Run id: {run_id}"]
    return "\n".join(out) + "\n"


# ----------------------------------------------------------------------------- approval agent

def _concerns(entry_codes: list[str], codes: set[str]) -> bool:
    """An entry about the supplier as a whole (no items) or about one of these items."""
    return not entry_codes or bool(set(entry_codes) & codes)


def approval_input(supplier: str, items: list[dict], analysis: dict, history_docs: list[dict],
                   snapshot_date: str | None = None) -> dict:
    """What the approval agent receives: the requested items with their figures, and the
    findings, changes and actions about them or about the supplier as a whole. Findings carry
    the numbers of their documents, which Justification cites. Figures are after any change to the
    lead time or quantity."""
    numbered = number_findings(analysis, items, supplier)
    items = with_lead_times(items, analysis, snapshot_date)
    req = requested_items(items)
    codes = {str(it.get("item_code")) for it in req}
    by_item = changes_by_item(analysis)
    # Resolve analysis references before the writer or judge sees them. A linked purchase may
    # depend on facts about an item outside the request, including facts with no history document.
    labels = _labels(numbered)
    linked = set()

    def documents_for(finding: dict) -> list[int]:
        return list(dict.fromkeys(n for n in finding["documents"]
                                  if type(n) is int and 1 <= n <= len(history_docs)))

    by_label = {e["label"]: documents_for(e) for e in numbered}

    def sources(entry: dict) -> list[int]:
        selected = [labels[i] for i in _list(entry.get("findings"))
                    if type(i) in (int, str) and i in labels]
        linked.update(selected)
        return list(dict.fromkeys(n for label in selected for n in by_label[label]))

    changes = []
    entries = lead_time_entries(analysis)
    for it in req:
        ch = by_item.get(str(it.get("item_code")), {})
        if it.get("lead_time_changed"):
            lead = entries.get(str(it.get("item_code")), {})
            changes.append({"item": it.get("item_name"), "what": "lead time (weeks)",
                            "source_document_ids": sources(lead),
                            "from": TOTAL_LEAD_WEEKS, "to": it.get("lead_time_weeks"),
                            "reason": lead.get("reason"),
                            "order_by": {"from": it.get("recommended_latest_po_date"), "to": it.get("po_new")}})
        if ch.get("qty"):
            changes.append({"item": it.get("item_name"), "what": "quantity",
                            "source_document_ids": sources(ch["qty"]),
                            "from": ch["qty"].get("original_quantity"), "to": ch["qty"].get("proposed_quantity"),
                            "reason": ch["qty"].get("reason")})
            if ch["qty"].get("calculation"):
                changes[-1]["calculation"] = ch["qty"]["calculation"]
    actions = [{"action": a.get("action"), "items": _codes(a), "source_document_ids": sources(a)}
               for a in _list(analysis.get("recommended_actions")) if isinstance(a, dict) and _concerns(_codes(a), codes)]
    findings = [{"about": e["subject"], "text": e["body"], "stock": e["stock"],
                 "source_document_ids": by_label[e["label"]]}
                for e in numbered if _concerns(e["items"], codes) or e["label"] in linked]
    return {
        "supplier": supplier,
        "snapshot_date": snapshot_date,
        **planning_fields(items),
        "items": [{"item_name": it.get("item_name"), "item_code": it.get("item_code"),
                   "available_stock": it.get("available_stock"),
                   "risk_level": _risk_of(it), "weeks_to_stockout": it.get("wks_to_oos"),
                   "lead_time_weeks": it.get("lead_time_weeks"),
                   "expected_stockout_weeks": projected_gap(it, it["lead_time_weeks"])
                   if isinstance(it.get("wks_to_oos"), (int, float)) else it.get("expected_stockout_weeks"),
                   "requested_quantity": _proposed_quantity(it, by_item.get(str(it.get("item_code")), {})),
                   "order_by": it.get("po_new") or it.get("recommended_latest_po_date"),
                   "order_by_timing": it.get("po_timing_new") or it.get("recommended_latest_po_timing"),
                   "deliver_by": _requested_day(it),
                   **({"projected_stockout_date": it["recommended_latest_delivery_date"]}
                      if it.get("days_to_stockout", 0) < 0 else {})} for it in req],
        "findings": findings,
        "changes": changes,
        "actions": actions,
    }


_DOC_CITE = re.compile(r"\[(\d+(?:\s*,\s*\d+)*)\]")


def renumber_citations(texts: list[str], n_docs: int) -> tuple[list[str], list[int], list[str]]:
    """Document numbers in the approval text renumbered 1, 2, … in order of first citation.
    Returns (texts, document ids in their new order, problems)."""
    order: list[int] = []
    problems: list[str] = []

    def sub(m: re.Match) -> str:
        new = []
        for raw in re.split(r"\s*,\s*", m.group(1)):
            d = int(raw)
            if not 1 <= d <= n_docs:
                problems.append(f"cited document [{d}] was not given")
                new.append("?")
                continue
            if d not in order:
                order.append(d)
            new.append(str(order.index(d) + 1))
        return "[" + ", ".join(new) + "]"

    return [_DOC_CITE.sub(sub, t or "") for t in texts], order, problems


# Short forms that end in a full stop without ending a sentence.
_NOT_A_SENTENCE_END = re.compile(r"\b(?:Co|Ltd|Inc|Corp|Mr|Mrs|Ms|Dr|St|No|vs|approx|e\.g|i\.e|[A-Za-z])\.$")


def _sentence_paragraphs(text: str) -> str:
    """The text with each of its sentences as a paragraph of its own. A sentence ends where a full
    stop, question mark or exclamation mark is followed by a space and a capital letter. After a
    short form or a single letter ("Co.", "U.K.") the paragraph runs on: two sentences in one
    paragraph read better than a sentence cut in two."""
    paragraphs: list[str] = []
    for piece in re.split(r"(?<=[.!?])\s+(?=[A-Z])", (text or "").strip()):
        if paragraphs and _NOT_A_SENTENCE_END.search(paragraphs[-1]):
            paragraphs[-1] += " " + piece
        elif piece:
            paragraphs.append(piece)
    return "\n\n".join(paragraphs)


def justification_entries(justification: Any) -> list[tuple[str, str]] | None:
    """The approval agent's Justification as its entries in order, (heading, text) each: it is
    asked for a list of {"heading", "text"} (prompts/approval_request.md), and an entry written as
    plain text has no heading. None when Justification came as one string."""
    if not isinstance(justification, list):
        return None
    entries = []
    for entry in justification:
        heading, text = (entry.get("heading"), entry.get("text")) if isinstance(entry, dict) else ("", entry)
        # one line each: the heading's colon and the bullet are the document's
        heading = " ".join(str(heading or "").split()).rstrip(":")
        text = re.sub(r"^[-•*]\s+", "", " ".join(str(text or "").split()))
        if heading or text:
            entries.append((heading, text))
    return entries


_INLINE_SOURCE = re.compile(r"\[\s*(?:F?\d+|\?)(?:\s*,\s*F?\d+)*\s*\]|\bF\d+\b")


def request_citations(payload: dict, approval: dict, n_docs: int | None = None) -> tuple[dict, list[str]]:
    """Validate the writer's evidence and add original document numbers to a display copy only.
    The judge and any rewrite see the writer's unchanged text and source_document_ids.
    """
    problems = []
    allowed = set()
    for finding in _list(payload.get("findings")):
        docs = finding.get("source_document_ids") if isinstance(finding, dict) else None
        if not isinstance(docs, list):
            problems.append("input finding has no source document list")
            continue
        for number in docs:
            if type(number) is not int or number < 1 or (n_docs is not None and number > n_docs):
                problems.append(f"input refers to an unavailable document {str(number)[:50]}")
            else:
                allowed.add(number)

    def prose(value: Any, place: str) -> str:
        if not isinstance(value, str) or not value.strip():
            problems.append(f"{place} must be non-empty text")
            return ""
        if _INLINE_SOURCE.search(value):
            problems.append(f"{place}: remove inline citations and use only the entry's source_document_ids")
            return _INLINE_SOURCE.sub("", value).strip()
        return value

    if any(field in approval for field in ("source_document_ids", "finding_ids")):
        problems.append("Supply source_document_ids only inside individual Justification entries")
    purpose = prose(approval.get("purpose"), "Purpose")
    entries = _list(approval.get("justification"))
    if not entries:
        problems.append("Justification must contain a list of entries with heading, text and source_document_ids")
    rendered = []
    for index, entry in enumerate(entries, 1):
        place = f"Justification entry {index}"
        if not isinstance(entry, dict):
            problems.append(f"{place} must have heading, text and source_document_ids")
            continue
        heading = prose(entry.get("heading"), f"{place} heading")
        text = prose(entry.get("text"), f"{place} text")
        if "finding_ids" in entry:
            problems.append(f"{place}: replace finding_ids with source_document_ids")
        ids = entry.get("source_document_ids")
        if not isinstance(ids, list):
            problems.append(f"{place}: supply source_document_ids as a list, [] for stock figures alone")
        numbers = []
        for number in _list(ids):
            if type(number) is not int or number not in allowed:
                problems.append(f"{place}: unavailable document ID {str(number)[:50]}")
            elif number not in numbers:
                numbers.append(number)
        if numbers and text:
            text += " [" + ", ".join(map(str, numbers)) + "]"
        rendered.append({"heading": heading, "text": text})
    return {"purpose": purpose, "justification": rendered}, problems


def render_purchase_request(supplier: str, snapshot_date: str, items: list[dict], analysis: dict,
                            history_docs: list[dict], approval: dict | None, run_id: str, *,
                            legacy_citations: bool = False) -> tuple[str, list[str]]:
    """The purchase request draft: the items table first, then the approval agent's Purpose and
    Justification (a bullet to an entry, its heading in bold; one sentence to a paragraph when it
    came as one string). Returns (markdown, problems in the approval text)."""
    analysis = analysis if isinstance(analysis, dict) else {}
    original_items = items
    labels = _labels(number_findings(analysis, items, supplier))
    items = with_lead_times(items, analysis, snapshot_date)
    req = requested_items(items)
    codes = {str(it.get("item_code")) for it in req}
    keep = lambda e: _concerns(_codes(e), codes)
    out = [_red(PR_NOTE), "", CHECK_NOTES]
    questions = _questions_lines(analysis, supplier, labels, keep=keep, cite=False, headings=False)
    actions = _actions_lines(analysis, labels, keep=keep, cite=False, label=False)
    if questions:
        out += [_red("**Critical Questions**")] + [_red(q) if q else "" for q in questions] + [""]
    if actions:
        out += [_red("**Recommended Actions**")] + [_red(a) for a in actions] + [""]
    out += [f"# Purchase Request — {supplier}", "", f"{_label('Request date:')} {_plan_day(items)}", "",
            f"{_label('Requested by:')} *[Your name here]*", "", f"{_label('Analysis reference:')} run {run_id}", ""]
    if not req:
        out += ["No item is due for a purchase request: every item is Low risk, with order dates months away."]
        return "\n".join(out) + "\n", []

    approval = approval if isinstance(approval, dict) else {}
    problems = []
    if not legacy_citations:  # Only archived requests used inline document numbers.
        payload = approval_input(supplier, original_items, analysis, history_docs, snapshot_date)
        approval, problems = request_citations(payload, approval, len(history_docs))
    entries = justification_entries(approval.get("justification"))
    texts = [str(approval.get("purpose") or "")] + (
        [part for entry in entries for part in entry] if entries is not None else [str(approval.get("justification") or "")])
    # document numbers in order of first citation: Purpose, then each entry's heading and text
    texts, cited, invalid = renumber_citations(texts, len(history_docs))
    problems.extend(invalid)
    purpose = texts[0]
    if entries is None:  # one string: a paragraph to a sentence
        justification = _sentence_paragraphs(texts[1])
    else:  # a bullet to an entry, which begins with its heading in bold
        justification = "\n\n".join(f"- **{heading}:** {text}" if heading else f"- {text}"
                                    for heading, text in zip(texts[1::2], texts[2::2]))
    changes = changes_by_item(analysis)
    if legacy_citations:
        out += [f"## Items Requested (snapshot {snapshot_date})", ""]
    else:
        out += ["## Items Requested", "",
                f"Stock figures are based on the inventory snapshot dated {snapshot_date}. "
                "The table reflects any proposed adjustments explained below.", ""]
    out += ["| Item | Code | Risk | Weeks to stockout | Lead time | Quantity | Order by | Deliver by |",
            "| --- | --- | --- | --- | --- | --- | --- | --- |"]
    for it in req:
        ch = changes.get(str(it.get("item_code")), {})
        out.append(f"| {_cell(it.get('item_name'))} | {it.get('item_code')} | {_risk_cell(it)} | "
                   f"{_num(it.get('wks_to_oos'))} | {_lead_cell(it)} | {_quantity(it, ch)} | {_order_by(it)} | "
                   f"{_requested_day(it)} |")
    out += [""] + _overdue_notes(req) + ([""] if _overdue_notes(req) else [])
    out += ["Unit price and total: to be confirmed with the supplier.", ""]
    out += ["## Purpose", "", purpose.strip() or "(not written)", "",
            "## Justification", "", justification or "(not written)", ""]
    if cited:
        out += ["## Supporting Documents", ""] + _docs_table([(n, history_docs[d - 1]) for n, d in enumerate(cited, 1)]) + [""]
    out += ["## Approval", "", "| Role | Name | Signature | Date |", "| --- | --- | --- | --- |"]
    out += [f"| {role} |  |  |  |" for role in APPROVERS]
    return "\n".join(out) + "\n", problems


# ----------------------------------------------------------------------------- supplier email

def email_input(snapshot_date: str, supplier: str, items: list[dict], analysis: dict) -> dict:
    """What the email agent receives: the items being enquired about (name, quantity after any
    proposed change, requested delivery date), the questions for the supplier, and the
    Critical items for which it also asks the earliest dispatch date. No stock figures, risk
    levels, findings or internal questions are sent as fields. A supplier point may still
    contain internal context that must stay out of the requests."""
    items = with_lead_times(items, analysis, snapshot_date)
    req = requested_items(items)
    changes = changes_by_item(analysis)
    other = [it for it in ordered_items(items) if it not in req]
    return {
        "snapshot_date": snapshot_date,
        **planning_fields(items),
        "supplier": supplier,
        "items": [{"item_name": it.get("item_name"),
                   "quantity": _proposed_quantity(it, changes.get(str(it.get("item_code")), {})),
                   "requested_delivery_date": _requested_day(it)} for it in req],
        "points_to_clarify": _email_points(analysis, req, other),
        "ask_earliest_dispatch": [it.get("item_name") for it in req if _risk_of(it) == "Critical"],
        # named so the agent can leave them out where a point mentions them
        "other_items": [it.get("item_name") for it in other],
    }


def _email_points(analysis: dict, requested: list[dict], other: list[dict]) -> list[dict]:
    """Keep the analyst's wording for linked terms. Scope it to the current enquiry by code."""
    outside = {str(it["item_code"]) for it in other if it.get("item_code") is not None}
    points = []
    for q in _list(analysis.get("critical_questions")):
        if not isinstance(q, dict) or q.get("ask") != "supplier":
            continue
        question = str(q.get("question") or "").strip()
        codes = set(_codes(q))
        if not question or (codes and codes <= outside):
            continue
        names = [it["item_name"] for it in requested
                 if str(it.get("item_code")) in codes and it.get("item_name")]
        # Only an explicit empty list means supplier-wide. A failed C2 check may leave
        # unresolved codes. Preserve the question without assigning it to every item.
        scope = "supplier" if q.get("items") == [] else names or None
        points.append({"applies_to": scope, "question": question})
    return points


def email_other_items(snapshot_date: str | None, items: list[dict], analysis: dict) -> list[dict]:
    """The supplier's items that are not part of the email (as email_input's other_items), with
    their codes, for the email check that none of them is named."""
    items = with_lead_times(items, analysis, snapshot_date)
    req = requested_items(items)
    return [{"item_name": str(it.get("item_name") or ""), "item_code": str(it.get("item_code") or "")}
            for it in ordered_items(items) if it not in req]


def items_named(text: str, refs: list[dict]) -> list[str]:
    """The items of refs that text names, by name or by code. A name matches whatever its case and
    whether its parts are joined, spaced or hyphenated ("SesameOil", "sesame oil", "Sesame-Oil"),
    as a whole word only."""
    found = []
    for r in refs:
        name, code = r.get("item_name") or "", r.get("item_code") or ""
        parts = re.findall(r"[A-Z]+(?=[A-Z][a-z])|[A-Z]?[a-z]+|[A-Z]+|\d+", name) or ([name] if name else [])
        pats = []
        if parts:
            pats.append(r"\b" + r"[\s\-_]?".join(re.escape(p) for p in parts) + r"(?:e?s)?\b")  # plural too
        if code:
            pats.append(r"\b" + re.escape(code) + r"\b")
        if any(re.search(p, text or "", re.I) for p in pats):
            found.append(name or code)
    return found


def email_item_lines(items: list[dict], analysis: dict) -> list[str]:
    """A bullet to an item: its name, and on the line below it the quantity and the delivery date,
    so that every entry has the same shape however long the name is."""
    changes = changes_by_item(analysis)
    items = with_lead_times(items, analysis, None)  # which items are requested; dates do not change
    lines = []
    for it in requested_items(items):
        ch = changes.get(str(it.get("item_code")), {})
        qty = _num(_proposed_quantity(it, ch))
        if ch.get("qty"):
            qty = f"=={qty}=="
        lines.append(f"- **{it.get('item_name')}**  \n  Purchase quantity: {qty}; "
                     f"requested delivery date: {_requested_day(it)}")
    return lines


# The email's fixed parts, written in code: the agent writes only the requests.
EMAIL_PURPOSE = ("We are planning a possible order of the following items and would be grateful for your "
                 "input before we issue a formal purchase order.")
EMAIL_CLOSING = "Thank you in advance; we look forward to your reply."
SIGNATURE = ("Best regards,", "Company K Purchasing Team")
EMAIL_PARTS = ("requests",)


def email_parts(email_text: str) -> tuple[dict[str, str], list[str]]:
    """The email agent's part (requests) from its JSON answer. Returns (parts, problems); text
    that is not that JSON is kept whole as the requests."""
    raw = (email_text or "").strip()
    m = re.search(r"\{[\s\S]*\}", raw)
    try:
        data = json.loads(m.group(0), strict=False) if m else None  # line breaks inside the string too
    except ValueError:
        data = None
    if not isinstance(data, dict):
        return {"requests": raw}, ["the email agent did not return its JSON; its text was kept as it is"]
    parts = {k: str(data.get(k) or "").strip() for k in EMAIL_PARTS}
    return parts, [f"the email agent left {k} empty" for k in EMAIL_PARTS if not parts[k]]


def email_for_check(email_text: str) -> str:
    """What the code checks read: the agent's own text, without the item lines."""
    parts, _ = email_parts(email_text)
    return "\n\n".join(parts[k] for k in EMAIL_PARTS if parts[k])


def render_email(email_text: str, items: list[dict], analysis: dict, supplier: str,
                 check_failure: str = "", drafts: int = 0, unchecked: list[str] | None = None) -> tuple[str, list[str]]:
    """The email draft, assembled in a fixed order: the draft note, the greeting, the purpose,
    the item lines, the agent's requests, the closing and the signature. Only the requests come
    from the agent. check_failure: the reason when the draft used still fails a blocking check
    (after the last rewrite), shown in the draft note for the buyer. Returns (markdown, problems)."""
    parts, problems = email_parts(email_text)
    note = _red(EMAIL_NOTE)
    if check_failure:
        note += "  \n" + _red(f"This email was produced after the rewrite limit was reached ({drafts} drafts). "
                               f"The remaining problems must be corrected before sending: {check_failure}")
    if unchecked:
        from services.quality_checks import EMAIL_CHECK_NAMES
        if set(unchecked) == set(EMAIL_CHECK_NAMES):
            message = "Email checks could not be completed automatically. Please review the draft before sending."
        else:
            areas = ". ".join(_PLAIN_AREA[cid] for cid in unchecked)
            message = f"Some email checks could not be completed automatically. Please review before sending: {areas}."
        note += "  \n" + _red(message)
        problems.append(message)
    # CHECK_NOTES: the warnings not passed, filled in by agents.finish_node
    blocks = [note + "\n\n" + CHECK_NOTES, f"Dear {supplier} Team,", EMAIL_PURPOSE, "\n".join(email_item_lines(items, analysis)),
              parts["requests"], EMAIL_CLOSING, "\n".join(SIGNATURE)]
    return "\n\n".join(b for b in blocks if b) + "\n", problems
