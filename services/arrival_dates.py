"""Recognise explicit regular-order date pairs in single-item stock findings.

A partial grammar, not a general date parser. Do not infer an arrival from a stockout,
a required delivery, a gap or a date alone. The judge still reads every finding.
"""
import re
from datetime import date

_MONTHS = "January February March April May June July August September October November December".split()
_DATE = r"\b(?:\d{4}-\d{2}-\d{2}|\d{1,2} (?:" + "|".join(_MONTHS) + r") \d{4})\b"
_ORDER = re.compile(
    r"\b(?:(?:latest (?:order|recommended) date|order deadline)"
    r"(?: for [^.;]{1,100}?)?(?: is overdue and(?: is)? shown as| is| of|,)"
    r"|(?:placement|ordering|orders|ordered|placed) (?:on|by)) (" + _DATE + ")", re.I)
_ARRIVAL = re.compile(
    r"\b(?:planned (?:regular )?arrival (?:of|on|is(?: on)?)|regular arrival is planned for"
    r"|(?:order placed (?:on (?:that date|the latest (?:order|recommended) date of " + _DATE + r")|that day)"
    r"(?: at the revised lead time)?|regular supply(?: ordered on that date)?)"
    r" is (?:(?:planned|projected|due) to arrive|due) on)"
    r" (?:the projected stockout date of )?(" + _DATE + ")", re.I)
_AMBIGUOUS = re.compile(
    r"[?]|\b(?:not|never|instead|previous|original|earlier|alternative|expedited|partial|"
    r"historical|prior|would|could|might|may be|unless|otherwise|between|either|or)\b"
    r"|\bif (?!ordered on that date|purchasing orders on )", re.I)


def _iso(matched: str) -> str:
    if "-" in matched:
        return date.fromisoformat(matched).isoformat()
    day, month, year = matched.split()
    return date(int(year), _MONTHS.index(month.title()) + 1, int(day)).isoformat()


def stated_arrival(finding: dict, order_date: str, lead_weeks: float) -> str | None:
    """Return a date only for a single, unambiguous claim tied to this order and lead time."""
    basis = finding.get("basis")
    if not isinstance(basis, dict) or basis.get("stock") is not True or basis.get("documents"):
        return None
    text = " ".join(str(finding.get("text", "")).lower().split())
    if _AMBIGUOUS.search(text):
        return None
    for weeks in re.findall(r"\b(\d+(?:\.\d+)?)[ -]weeks? lead time\b", text):
        if float(weeks) != lead_weeks:
            return None
    orders = list(_ORDER.finditer(text))
    arrivals = list(_ARRIVAL.finditer(text))
    if len(orders) != 1 or len(arrivals) != 1:
        return None
    order, arrival = orders[0], arrivals[0]
    if any(re.match(r"\s*(?:to\b|[-–])", text[m.end():]) for m in (order, arrival)):
        return None
    if "that date" in arrival[0] or "that day" in arrival[0]:
        if order.end() > arrival.start() or re.search(_DATE, text[order.end():arrival.start()], re.I):
            return None
    try:
        return _iso(arrival[1]) if _iso(order[1]) == order_date else None
    except ValueError:
        return None
