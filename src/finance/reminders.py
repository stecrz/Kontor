"""What Kontor points out by itself under "Offen" (overview, an empty conversation): deadlines and money running short.

Fixed rules on Kontor's own figures -- no model, nothing estimated, nothing sent or booked. Each kind has its switch
(config "reminders", Einstellungen → Allgemein):

* vat         the VAT returns of an area that files them (tax.vat): the period that ended and is due now; those past their day
              and those whose figures changed since -- only from the first return you marked filed on: who never marks any
              (the tax adviser files them) is told of the running one only, never of a year's worth of missed ones
* fixed_rate  a property loan whose fixed rate ends within twelve months (its active calculation) and that is not paid off or
              sold by then -- the follow-up is negotiated before
* payments    payments that stand out: one that rose, one made twice, an income that stayed out, one far higher than ever (payments.py)
* rent_invoice  a lease whose Dauermietrechnung no longer holds (letters.proposal) -- where Kontor made one for the area before
* safety      wrong sign-ins, FileVault off, no backup, an iPhone not used any more that may change things (safety.py)
* cash        the plan's bank balance falls below zero within twelve months (report.plan_figures "below_zero"; the page's own)
"""
from __future__ import annotations

from datetime import date
from typing import Any, Callable, Dict, List, Optional, Tuple

KINDS = ("vat", "fixed_rate", "cash", "payments", "rent_invoice", "safety")
AHEAD_MONTHS = 12                             # a fixed rate that ends within so many months


def on(config: dict, kind: str) -> bool:
    """Is this kind of reminder switched on (as delivered: yes)?"""
    chosen = config.get("reminders")
    return not isinstance(chosen, dict) or chosen.get(kind) is not False


def _months(key: str) -> Optional[Tuple[int, int]]:
    """The months a VAT period covers, first and last, counted from year 0 ("2026-11", "2026-Q4") -- None: no period's name."""
    y, _, rest = str(key).partition("-")
    if not (len(y) == 4 and y.isascii() and y.isdigit()):
        return None
    quarter = rest[:1] == "Q"
    n = rest[1:] if quarter else rest
    if not (n.isascii() and n.isdigit() and 1 <= int(n) <= (4 if quarter else 12)):
        return None
    first = int(y) * 12 + ((int(n) - 1) * 3 if quarter else int(n) - 1)
    return first, first + (2 if quarter else 0)


def vat_due(periods: List[dict], filed: Any) -> Dict[str, List[dict]]:
    """The returns of one area to look at, oldest first: {"overdue", "open", "changed": [{"key", "due"}]}. periods: those of
    vat.build_vat (one year after another); filed: tax.vat_filed[area] -- also of periods the area does not file by any more
    (monthly now, quarterly before): what one of them covers is filed."""
    out: Dict[str, List[dict]] = {"overdue": [], "open": [], "changed": []}
    marked = [m for m in (_months(k) for k, v in (filed if isinstance(filed, dict) else {}).items() if isinstance(v, dict)) if m]
    since = min((a for a, _ in marked), default=None)
    for p in periods:
        span = _months(p["key"])
        if p["state"] not in out or span is None:
            continue
        if p["state"] != "changed" and any(a <= span[1] and span[0] <= b for a, b in marked):
            continue
        if p["state"] == "overdue" and (since is None or span[0] < since):
            continue
        out[p["state"]].append({"key": p["key"], "due": p["due"]})
    return out


def vat_missing(periods: List[dict], due: Dict[str, List[dict]]) -> Optional[dict]:
    """The input tax without an invoice in Kontor in the returns to look at (vat_due): {"count", "vat", "key" (the first of them)}; None: none."""
    keys = {p["key"] for l in due.values() for p in l}
    got = [p for p in periods if p["key"] in keys and (p.get("no_invoice") or {}).get("count")]
    return {"count": sum(p["no_invoice"]["count"] for p in got), "vat": round(sum(p["no_invoice"]["vat"] for p in got), 2),
            "key": min(got, key=lambda p: p["due"])["key"]} if got else None


def fixed_rates(properties: Any, active: Callable[[dict], Optional[dict]], calculate: Callable[[dict, dict], dict], today: date) -> List[dict]:
    """The property loans whose fixed rate ends in this month or one of the next twelve, soonest first: {"property", "name", "loan",
    "until": "2027-03", "debt": what is left of the loan then (None: not calculated)}. active: a property's active calculation; calculate: its result (only for a property with such a
    loan) -- a loan paid off or a property sold by the end of that year needs no follow-up."""
    now, out = today.year * 12 + today.month - 1, []
    for im in properties if isinstance(properties, list) else []:
        inputs = ((active(im) or {}) if isinstance(im, dict) else {}).get("inputs")
        loans = inputs.get("loans") if isinstance(inputs, dict) else None
        ending = []
        for l in loans if isinstance(loans, list) else []:
            until = _months(str(l.get("fixed_rate_until") or "")[:7]) if isinstance(l, dict) else None
            if until and now <= until[0] <= now + AHEAD_MONTHS:
                ending.append((until[0], str(l.get("name") or "")))
        if not ending:
            continue
        try:
            res = calculate(im, inputs)
            years = {j["year"]: j for j in res["years"]}
            sold = max(years) if years and res["figures"]["sold"] else None
            months = {m["month"]: m["loans"] for m in res.get("months") or []}
        except Exception:                      # (a calculation that cannot be made says so itself: the date stands all the same)
            years, sold, months = {}, None, {}
        for until, name in ending:
            year = until // 12
            loan = (years.get(year) or {}).get("loans", {}).get(name)
            if (sold is not None and sold <= year) or (loan is not None and abs(loan["balance_amount"]) < 0.5):
                continue
            key = "%04d-%02d" % (until // 12, until % 12 + 1)
            then = (months.get(key) or {}).get(name)
            out.append({"property": str(im.get("id") or ""), "name": str(im.get("name") or ""), "loan": name, "until": key,
                        "debt": -then["balance_amount"] + 0.0 if then else None})
    return sorted(out, key=lambda x: (x["until"], x["name"], x["loan"]))
