"""The demo's example questions: answered without a model, so that the assistant shows something in the demo where none is set up.

Each answer is a text made here (web/i18n.js) around figures the demo's own calculations give -- the same lookups the assistant uses
(assistant.t_...): nothing about its world is written down here, another day or another demo gives other figures. The page marks them as
examples. Nothing is asked, kept or changed; only the demo answers it (service.DEMO_GET, the request below)."""
from datetime import date
from typing import Any, Callable, Dict, List, Optional

from i18n import lang, tr

__all__ = ["IDS", "answer"]
DEADLINES = 5              # named in the answer, the next ones


class _Shown:
    """In place of the running answer: keeps what a lookup shows on the page (a chart)."""

    def __init__(self) -> None:
        self.parts: List[dict] = []

    def emit(self, what: str, /, **ev: Any) -> None:
        self.parts.append(dict(ev, k=what))


def _eur(v: Optional[float], sign: bool = False) -> str:
    """Whole euros as the page writes them -- unknown stays unknown."""
    if v is None:
        return tr("s_ki_ex_unbekannt")
    n = int(round(abs(v)))
    s = "{:,}".format(n)
    if lang() != "en":
        s = s.replace(",", ".")
    return ("−" if v < 0 and n else "+" if sign and n else "") + s + " €"


def _percent(part: float, whole: float) -> str:
    s = "%.1f" % (100.0 * part / whole)
    return (s if lang() == "en" else s.replace(".", ",")).replace("-", "−") + " %"


def _day(d: str) -> str:
    """YYYY-MM-DD or YYYY-MM as the page writes it."""
    p = d.split("-")
    return ("/" if lang() == "en" and len(p) == 3 else "." if len(p) == 3 else "/").join(reversed(p))


def _table(head: List[str], rows: List[List[str]]) -> str:
    cell = lambda x: str(x).replace("|", "/").replace("\n", " ")
    return "\n".join(["| %s |" % " | ".join(map(cell, r)) for r in [head, ["---"] + ["---:"] * (len(head) - 1)] + rows])


def _wealth(a: Any, area: str) -> List[dict]:
    """The net worth over the last twelve closed months, and what moved it."""
    job = _Shown()
    o = next(x for x in a.t_get_overview({"area": area}, _ctx())["areas"] if x["area"] == area)
    y = o["last_12_closed_months"]
    a.t_show_chart({"what": "balance", "area": area, "items": ["net_worth"], "from": y["from"], "to": y["to"]}, _ctx(job))
    rows = [[tr("s_ki_ex_ueberschuss"), _eur(y["surplus"], True)], [tr("zinsen"), _eur(y["interest"], True)], [tr("s_ki_ex_wert"), _eur(y["value_changes"], True)]]
    rest = y["net_worth_change"] - y["surplus"] - y["interest"] - y["value_changes"]
    if abs(rest) >= 0.5:
        rows.append([tr("s_ki_ex_uebriges"), _eur(rest, True)])
    return [{"k": "text", "text": tr("s_ki_ex_wealth", area, _day(y["from"]), _day(y["to"]), _eur(y["net_worth_change"], True), _eur(o["net_worth"]))},
            *job.parts, {"k": "text", "text": _table([tr("s_ki_ex_wodurch"), tr("betrag")], rows)}]


def _spent(a: Any, area: str) -> List[dict]:
    """What most was spent on this year -- in January: last year (of the new one there is little or nothing yet)."""
    job, today = _Shown(), date.today()
    year = today.year - (today.month == 1)
    told = a.t_show_chart({"what": "breakdown", "section": "expenses", "area": area, "from": "%d-01" % year, "to": min("%d-12" % year, today.isoformat()[:7])}, _ctx(job))
    total, top = sum(b["amount"] for b in told["bars"]), told["bars"][0]          # (the largest first, the rest together: they add up to the whole)
    return [{"k": "text", "text": tr("s_ki_ex_spent" if year == today.year else "s_ki_ex_spent_last", area, year, _eur(-total), top["name"], _eur(-top["amount"]), _percent(top["amount"], total))}, *job.parts]


def _low(a: Any, area: str) -> List[dict]:
    """The lowest planned cash of every area, and how long it covers the expenses."""
    rows = []
    for x in a.t_get_overview({}, _ctx())["areas"]:
        low = a.t_get_planning({"area": x["area"]}, _ctx()).get("lowest_planned_bank_balance") or {}
        spent = x["last_12_closed_months"]["expenses"] / 12
        rows.append([x["area"], _eur(low.get("amount")), _day(low["month"]) if low.get("month") else "–", _eur(-spent), low.get("amount")])
    known = [r for r in rows if r[4] is not None]
    tight = min(known, key=lambda r: r[4])
    said = tr("s_ki_ex_low_minus", tight[0], tight[2], tight[1]) if tight[4] < 0 else tr("s_ki_ex_low", tight[0], tight[1], tight[2])
    return [{"k": "text", "text": said + "\n\n" + _table([tr("bereich"), tr("s_ki_ex_tiefster"), tr("monat_2"), tr("s_ki_ex_ausgaben_monat")], [r[:4] for r in rows])}]


def _due(a: Any, area: str) -> List[dict]:
    """The deadlines that come next, and what is overdue."""
    all_ = a.t_get_deadlines({}, _ctx())["deadlines"]
    late, nxt = [d for d in all_ if d.get("overdue")], [d for d in all_ if not d.get("overdue")][:DEADLINES]
    line = lambda d: "- **%s** %s%s" % (_day(d["date"]), d["what"], " – " + d["belongs_to"] if d.get("belongs_to") else "")
    out = [tr("s_ki_ex_due_late") + "\n" + "\n".join(map(line, late))] if late else []
    out.append((tr("s_ki_ex_due") + "\n" + "\n".join(map(line, nxt))) if nxt else tr("s_ki_ex_due_none"))
    return [{"k": "text", "text": "\n\n".join(out)}]


def _property(a: Any, area: str) -> List[dict]:
    """What the property earns, by its calculation."""
    p = a.t_get_real_estate({"year": str(date.today().year)}, _ctx())["properties"][0]
    f, y = p["figures"], p["years"][0]
    rows = [[tr("s_ki_ex_miete"), _eur(y["rent"])], [tr("s_ki_ex_kosten"), _eur(y["costs"])],
            *([[tr("ruecklage"), _eur(y["reserve"])]] if y.get("reserve") else []), [tr("zinsen"), _eur(y["interest"])],
            [tr("tilgung"), _eur(y["repayment"] + (y.get("special_repayment") or 0))], [tr("s_ki_ex_vor_steuer"), _eur(y["cashflow_pre_tax"], True)]]
    text = tr("s_ki_ex_property", p["property"], _percent(f["net_rental_yield"], 1), _eur(y["cashflow_pre_tax"], True), y["year"], _eur(abs(y["remaining_debt"])))
    return [{"k": "text", "text": text + "\n\n" + _table([str(y["year"]), tr("betrag")], rows)}]


def _ctx(job: Optional[_Shown] = None) -> dict:
    return {"area": "", "conv": {}, "job": job or _Shown()}


_ANSWERS: Dict[str, Callable[[Any, str], List[dict]]] = {"wealth": _wealth, "spent": _spent, "low": _low, "due": _due, "property": _property}
IDS = tuple(_ANSWERS)      # the page names them ki_ask_... / ki_ex_property


def answer(assistant: Any, area: str, which: Any) -> Optional[dict]:
    """The parts of one answer as the page draws them (None: no such question). area: the name of the area it speaks of (your own)."""
    make = _ANSWERS.get(which) if isinstance(which, str) else None
    return {"parts": make(assistant, area)} if make else None
