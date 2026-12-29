"""Leases (Mietverträge) of a property: who rents what, for how much, and how the rent changes -- and what follows from it:
the rent due each month (Soll), the payments that came in for it (Ist), when an index clause lets the rent rise, when a step
of a graduated rent begins. Pure data in, plain results out: no file, no network, no clock (today is given).

A lease (config: real_estate[i].leases[j]):
{
  "id": "l1", "tenant": "…", "address": "…" (lines), "units": [{"name": "…", "kind": "commercial|housing|parking|storage|other",
  "area_sqm": 0}], "contract": "Mietvertrag vom … samt Nachträgen …" (its reference, as an invoice names it),
  "start": "2026-05", "end": "" (the last month; empty: open-ended),
  "rents": [{"from": "2026-05", "net": 0, "utilities": 0, "heating": 0, "other": 0, "reason": "start|index|step|agreement|utilities",
             "note": "", "index_month": "", "index_value": null,            -- the rent as it changed: the truth for every month
             "agreed": ""}],           -- (a change agreed later than it holds from: the month it was agreed in, for the VAT)
  "vat": "taxable|exempt" (taxable: the landlord opted, § 9 UStG -- never a home; exempt: § 4 Nr. 12 UStG), "vat_rate": 19,
  "due_day": 3, "due_workday": true (the n-th working day of the month, else the n-th day), "in_advance": true,
  "payers": [{"iban": "", "name": ""}],                                     -- who pays it (any of them)
  "deposit": 0,
  "adjust": {"kind": "none|index|steps|percent",
             "index": {"base_month": "2025-09", "base_value": null, "threshold_percent": 5, "threshold_points": null,
                       "factor_percent": 100, "min_months": 12, "effective": "notice_second|notice_next|auto"},
             "steps": [{"from": "2027-05", "net": 0}], "percent": 0, "every_months": 12}
}

Months are "YYYY-MM". Amounts in euro, to the cent. VAT on a taxable lease: on net rent, utilities, heating and other alike.
"""
from __future__ import annotations

import functools
import re
import unicodedata
from datetime import date, timedelta
from decimal import Context, Decimal
from typing import Any, Callable, Dict, Iterable, List, Optional, Tuple

from model import cents, part

KINDS = ("commercial", "housing", "parking", "storage", "other")
REASONS = ("start", "index", "step", "agreement", "utilities")
ADJUST = ("none", "index", "steps", "percent")
EFFECTIVE = ("notice_second", "notice_next", "auto")
NOTICE = {"notice_second": 2, "notice_next": 1, "auto": 0}      # months from the declaration's month to the first changed one
PARTS = ("net", "utilities", "heating", "other")
_MONTH = re.compile(r"^(\d{4})-(\d{2})$")


def month_key(m: str) -> int:
    """A month as a number (months since year 0) -- "2026-05" → 24317; ValueError for anything else."""
    g = _MONTH.match(str(m or ""))
    if not g or not 1 <= int(g.group(2)) <= 12:
        raise ValueError("month %r" % (m,))
    return int(g.group(1)) * 12 + int(g.group(2)) - 1


def is_month(m: Any) -> bool:
    try:
        return isinstance(m, str) and month_key(m) >= 0
    except ValueError:
        return False


def month_of(k: int) -> str:
    return "%04d-%02d" % (k // 12, k % 12 + 1)


def add_months(m: str, n: int) -> str:
    return month_of(month_key(m) + n)


def add_months_to(d: date, n: int) -> date:
    """The same day n months on (of a shorter month: its last)."""
    m = add_months(d.isoformat()[:7], n)
    return min(first_day(m) + timedelta(days=d.day - 1), first_day(add_months(m, 1)) - timedelta(days=1))


def first_day(m: str) -> date:
    k = month_key(m)
    return date(k // 12, k % 12 + 1, 1)


def _num(v, lo: float = 0.0, hi: float = 1e13) -> Optional[float]:
    if v in (None, ""):
        return None
    if isinstance(v, bool):
        raise ValueError("number %r" % (v,))
    x = float(v)
    if x != x or not lo <= x <= hi:
        raise ValueError("number %r" % (v,))
    return x


def normalized(lease: dict) -> dict:
    """The lease with every field present and checked -- ValueError (its message: which field) for what cannot be."""
    if not isinstance(lease, dict):
        raise ValueError("lease")
    out = {"id": str(lease.get("id") or "")[:40]}          # (only the fields of a lease: nothing else a page sends is kept)
    out["tenant"] = str(lease.get("tenant") or "").strip()[:200]
    out["address"] = str(lease.get("address") or "").strip()[:500]
    out["contract"] = str(lease.get("contract") or "").strip()[:500]
    units = []
    for u in lease.get("units") or []:
        if not isinstance(u, dict):
            raise ValueError("units")
        kind = u.get("kind") or "commercial"
        if kind not in KINDS:
            raise ValueError("units.kind")
        units.append({"name": str(u.get("name") or "").strip()[:200], "kind": kind, "area_sqm": _num(u.get("area_sqm"), 0, 1e7) or 0.0})
    out["units"] = units
    month_key(lease.get("start"))
    out["start"] = lease["start"]
    end = lease.get("end") or ""
    if end and month_key(end) < month_key(out["start"]):
        raise ValueError("end")
    out["end"] = end
    rents = []
    for r in lease.get("rents") or []:
        if not isinstance(r, dict):
            raise ValueError("rents")
        month_key(r.get("from"))
        reason = r.get("reason") or "agreement"
        if reason not in REASONS:
            raise ValueError("rents.reason")
        row = {"from": r["from"], "reason": reason, "note": str(r.get("note") or "")[:500]}
        for p in PARTS:
            row[p] = cents(_num(r.get(p), 0) or 0.0)
        if r.get("agreed"):
            month_key(r["agreed"])
            row["agreed"] = r["agreed"]             # (a change agreed later than it holds from: its VAT is that month's -- vat_rent.py)
        if r.get("index_month"):
            month_key(r["index_month"])
            row["index_month"] = r["index_month"]
            row["index_value"] = _num(r.get("index_value"), 0.01, 10000)
        rents.append(row)
    if not rents:
        raise ValueError("rents")
    rents.sort(key=lambda r: month_key(r["from"]))
    if len({r["from"] for r in rents}) != len(rents):
        raise ValueError("rents.from")              # (two rents from the same month: which one holds?)
    if month_key(rents[0]["from"]) > month_key(out["start"]):
        raise ValueError("rents.first")             # (a month of the lease without a rent)
    out["rents"] = rents
    vat = lease.get("vat") or "exempt"
    if vat not in ("taxable", "exempt"):
        raise ValueError("vat")
    if vat == "taxable" and units and all(u["kind"] == "housing" for u in units):
        raise ValueError("vat.housing")             # (letting a home is exempt, the option is closed to it: § 9 Abs. 2 UStG)
    out["vat"] = vat
    out["vat_rate"] = _num(lease.get("vat_rate"), 0, 100) if lease.get("vat_rate") not in (None, "") else 19.0
    out["due_day"] = int(_num(lease.get("due_day"), 1, 28) or 3)
    out["due_workday"] = bool(lease.get("due_workday", True))
    out["in_advance"] = bool(lease.get("in_advance", True))
    payers = []
    for p in lease.get("payers") or []:
        if isinstance(p, dict) and (p.get("iban") or p.get("name")):
            payers.append({"iban": re.sub(r"\s+", "", str(p.get("iban") or "")).upper()[:34], "name": str(p.get("name") or "").strip()[:200]})
    out["payers"] = payers
    out["deposit"] = cents(_num(lease.get("deposit"), 0) or 0.0)
    adj = lease.get("adjust") if isinstance(lease.get("adjust"), dict) else {}
    kind = adj.get("kind") or "none"
    if kind not in ADJUST:
        raise ValueError("adjust.kind")
    a = {"kind": kind}
    ix = adj.get("index") if isinstance(adj.get("index"), dict) else {}
    if kind == "index":
        if ix.get("base_month"):
            month_key(ix["base_month"])
        if not ix.get("base_month") and _num(ix.get("base_value"), 0.01, 10000) is None:
            raise ValueError("adjust.index.base")
        eff = ix.get("effective") or "notice_second"
        if eff not in EFFECTIVE:
            raise ValueError("adjust.index.effective")
        a["index"] = {"base_month": ix.get("base_month") or "", "base_value": _num(ix.get("base_value"), 0.01, 10000),
                      "threshold_percent": _num(ix.get("threshold_percent"), 0, 100),
                      "threshold_points": _num(ix.get("threshold_points"), 0, 1000),
                      "factor_percent": _num(ix.get("factor_percent"), 0, 100) if ix.get("factor_percent") not in (None, "") else 100.0,
                      "min_months": int(_num(ix.get("min_months"), 0, 120) if ix.get("min_months") not in (None, "") else 12),
                      "effective": eff}
    if kind == "steps":
        steps = []
        for s in adj.get("steps") or []:
            if not isinstance(s, dict):
                raise ValueError("adjust.steps")
            month_key(s.get("from"))
            steps.append({"from": s["from"], "net": cents(_num(s.get("net"), 0) or 0.0)})
        if not steps:
            raise ValueError("adjust.steps")
        a["steps"] = sorted(steps, key=lambda s: month_key(s["from"]))
    if kind == "percent":
        a["percent"] = _num(adj.get("percent"), -50, 100) or 0.0
        a["every_months"] = int(_num(adj.get("every_months"), 1, 120) or 12)
    out["adjust"] = a
    return out


def rent_in(lease: dict, m: str) -> Optional[dict]:
    """The rent of month m as agreed then ({net, utilities, heating, other, vat, gross, from}) -- None outside the lease."""
    k = month_key(m)
    if k < month_key(lease["start"]) or (lease.get("end") and k > month_key(lease["end"])):
        return None
    cur = None
    for r in lease["rents"]:
        if month_key(r["from"]) <= k:
            cur = r
    if cur is None:
        return None
    netto = cents(sum(cur[p] for p in PARTS))
    vat = part(netto, lease["vat_rate"], 100) if lease["vat"] == "taxable" else 0.0
    return {"from": cur["from"], **{p: cur[p] for p in PARTS}, "total_net": netto, "vat": vat, "gross": cents(netto + vat)}


def due_date(lease: dict, m: str, holidays=None) -> date:
    """The day the rent of month m is due: the n-th working day (Monday to Friday, no public holiday all over Germany) or the
    n-th day of that month -- of the month before when it is paid at its end (not in advance)."""
    k = month_key(m) - (0 if lease.get("in_advance", True) else -1)
    d = date(k // 12, k % 12 + 1, 1)
    n = lease.get("due_day") or 3
    if not lease.get("due_workday", True):
        return d + timedelta(days=n - 1)
    hol = holidays or (lambda y: set())
    seen = 0
    while True:
        if d.weekday() < 5 and d not in hol(d.year):
            seen += 1
            if seen == n:
                return d
        d += timedelta(days=1)


def schedule(lease: dict, frm: str, to: str, holidays=None) -> List[dict]:
    """Each month of the lease from frm to to: its rent and the day it is due."""
    out = []
    for k in range(month_key(frm), month_key(to) + 1):
        m = month_of(k)
        r = rent_in(lease, m)
        if r is not None:
            out.append({"month": m, **r, "due": due_date(lease, m, holidays).isoformat()})
    return out


def last_change(lease: dict) -> dict:
    """The rent last agreed (the last entry of rents)."""
    return lease["rents"][-1]


def net_since(lease: dict) -> str:
    """The month from which the net rent agreed last holds: a changed advance alone is no change of it (§ 557b Abs. 2 BGB)."""
    rows = lease["rents"]
    i = len(rows) - 1
    while i > 0 and cents(rows[i - 1]["net"]) == cents(rows[-1]["net"]):
        i -= 1
    return rows[i]["from"]


def index_check(lease: dict, series: Dict[str, float], today: date) -> Optional[dict]:
    """With an index clause: how far the index moved since the rent was last set to it, and whether that lets the rent rise
    (or makes it fall) now -- the newest month the index is known for against its value then (the month of the last rent set
    by index, else the base the lease names). None without such a clause or without an index for those months.
    {"index_month", "index_value", "base_month", "base_value", "change_percent", "change_points", "reached", "new_net",
    "raise_net", "earliest", "waiting_months"}"""
    a = lease.get("adjust") or {}
    if a.get("kind") != "index" or not series:
        return None
    ix = clause(lease)
    newest = max(series, key=month_key)
    base_month, base_value, start = _base(lease, series, None)
    if not base_value:
        return None
    moved = _rebased(lease, base_month, start, len(lease["rents"]))
    if moved:                                        # (the net rent agreed anew since its base: measured from there, not from the base)
        return {"rebase": moved, "reached": False}
    if base_month and month_key(newest) <= month_key(base_month):
        return None
    now = series[newest]
    # how soon: not before min_months after the net rent was last changed (§ 557b Abs. 2 BGB for a home: a year unchanged), at the
    # earliest the month after it -- a changed advance alone holds nothing up
    this_month = "%04d-%02d" % (today.year, today.month)
    eff = ix["effective"]
    earliest_by_time = add_months(net_since(lease), max(ix["min_months"] or 0, 1))

    def reaches(value: float) -> bool:
        if ix.get("threshold_points") is not None:
            return abs(value - base_value) >= ix["threshold_points"] - 1e-9
        p = (value / base_value - 1) * 100
        return abs(p) >= (ix.get("threshold_percent") or 0) - 1e-9 and abs(p) > 1e-9
    if eff == "auto":                                # (by itself: the first month the index reached it changed the rent, not the newest)
        newest = next((m for m in sorted(series, key=month_key) if (not base_month or month_key(m) > month_key(base_month)) and reaches(series[m])
                       and month_key(m) + 1 >= month_key(earliest_by_time)), newest)
        now = series[newest]
    pct = (now / base_value - 1) * 100
    pts = now - base_value
    reached = reaches(now)
    net = last_change(lease)["net"]
    new_net = index_net(net, base_value, now, ix["factor_percent"])
    nxt = add_months(newest, 1) if eff == "auto" else add_months(this_month, 2 if eff == "notice_second" else 1)
    earliest = nxt if month_key(nxt) >= month_key(earliest_by_time) else earliest_by_time
    waiting = max(0, month_key(earliest_by_time) - month_key(this_month))
    return {"index_month": newest, "index_value": now, "base_month": base_month, "base_value": base_value,
            "change_percent": round(pct, 2), "change_points": round(pts, 2), "reached": bool(reached),
            "new_net": new_net, "raise_net": cents(new_net - net), "earliest": earliest, "waiting_months": waiting}


_EXACT = Context(prec=60)


def index_net(net: float, base: float, now: float, factor_percent: float) -> float:
    """The net rent the index lets it be: net x (base + (now - base) x factor) / base -- computed exactly (the index values as
    published, one decimal) and only then rounded to the cent, half a cent away from zero; with the whole change passed on,
    net x now / base, as the tenant checks it with a calculator."""
    b, n, f = (Decimal(repr(float(x))) for x in (base, now, factor_percent))
    return part(net, _EXACT.add(b, _EXACT.divide(_EXACT.multiply(_EXACT.subtract(n, b), f), Decimal(100))), b)


def index_stage(lease: dict, month: Optional[str] = None) -> Optional[Tuple[dict, dict]]:
    """The rent set by the index from month (none given: the last one set by it) and the rent before it -- None where there
    is none (the first rent of a lease is its start, never one set by the index)."""
    rows = lease["rents"]
    for i in range(len(rows) - 1, 0, -1):
        r = rows[i]
        if r.get("reason") == "index" and r.get("index_month") and r.get("index_value") and (month is None or r["from"] == month):
            return r, rows[i - 1]
    return None


def housing(lease: dict) -> bool:
    """Is a home let (any unit of it)? Then § 557b BGB holds for its index clause."""
    return any(isinstance(u, dict) and u.get("kind") == "housing" for u in lease.get("units") or [])


def clause(lease: dict) -> dict:
    """The index clause as it holds: for a home § 557b BGB, whatever the lease says -- the changed rent owed from the month after
    next once the tenant has the declaration (Abs. 3: never sooner, never by itself) and the rent a year unchanged before
    (Abs. 2); otherwise as agreed."""
    ix = dict(((lease.get("adjust") or {}).get("index") or {}))
    if housing(lease):
        ix["effective"] = "notice_second"
        ix["min_months"] = max(int(ix.get("min_months") or 0), 12)
    return ix


def _base(lease: dict, series: Dict[str, float], stage: Optional[dict]) -> Tuple[str, Optional[float], int]:
    """The index a rent set by it from stage (none: one set now) is measured against: the month and value of the rent set by the
    index before it -- its value as it was set, as the tenant was told -- else the base the lease names (its value as the index
    holds it, else the one typed), also where that base is later (the rent agreed anew and the base moved with it); and from which
    rent on a change of the net rent would move the base (_rebased)."""
    rows = lease["rents"]
    end = rows.index(stage) if stage is not None else len(rows)
    ix = (lease.get("adjust") or {}).get("index") or {}
    m0 = ix.get("base_month") or ""
    i = next((k for k in range(end - 1, 0, -1) if rows[k].get("reason") == "index" and rows[k].get("index_month")), 0)
    if i and not (m0 and month_key(m0) > month_key(rows[i]["index_month"])
                  and (stage is None or month_key(m0) < month_key(stage.get("index_month") or stage["from"]))):
        r = rows[i]
        return r["index_month"], r.get("index_value") or series.get(r["index_month"]), i + 1
    return m0, (series.get(m0) if m0 else None) or ix.get("base_value"), 1


def _rebased(lease: dict, base_month: str, start: int, end: int) -> str:
    """The first month the net rent was set anew after its base month otherwise than by the index (agreed, a step) among the
    rents start..end-1 -- "" where none (or no base month: a base given as a value alone says no month to measure from)."""
    rows = lease["rents"]
    if not base_month:
        return ""
    for k in range(max(start, 1), end):
        r = rows[k]
        if r.get("reason") != "index" and cents(r["net"]) != cents(rows[k - 1]["net"]) and month_key(r["from"]) > month_key(base_month):
            return r["from"]
    return ""


def index_base(lease: dict, stage: dict, series: Dict[str, float]) -> Tuple[str, Optional[float], str]:
    """The index the rent set from stage's month was measured against, as index_check measured it (_base): its month and value,
    and the month the net rent was agreed anew after it ("" where not -- then the base no longer holds)."""
    m, v, start = _base(lease, series, stage)
    return m, v, _rebased(lease, m, start, lease["rents"].index(stage))


def told_by(lease: dict, month: str) -> Optional[date]:
    """The last day a declaration of a rent change from month may reach the tenant -- § 557b Abs. 3 BGB: the changed rent is
    owed from the start of the month after next ("notice_second", for a home always); a lease that says so: from the next
    ("notice_next") -- None where its clause changes the rent by itself ("auto": the letter only tells of it)."""
    n = NOTICE[clause(lease).get("effective") or "notice_second"]
    return first_day(add_months(month, 1 - n)) - timedelta(days=1) if n else None


def told_from(lease: dict, today: date) -> str:
    """The first month a declaration made today can change the rent from (told_by the other way round)."""
    return add_months(_this_month(today), NOTICE[clause(lease).get("effective") or "notice_second"])


def notice(lease: dict, today: date, told=()) -> Optional[dict]:
    """The rent last set by the index, while the tenant is still to be told of it: no declaration made or noted for it (told:
    the (month, net) of those) and its month begun at most two months ago (older: set before Kontor knew, told on paper) -- once
    the day it had to reach the tenant has passed, as "late" (the rent is not owed so: the stage is to be moved). {"month",
    "net", "before", "by" (the last day it may reach the tenant, "": no such day), "late" (that day passed), "earliest" (the
    first month a declaration today reaches)}. None: nothing to tell."""
    a = lease.get("adjust") or {}
    if a.get("kind") != "index" or (lease.get("end") and month_key(lease["end"]) < month_key(_this_month(today))):
        return None
    st = index_stage(lease)
    if st is None:
        return None
    r, prev = st
    if (r["from"], cents(r["net"])) in {(m, cents(n)) for m, n in told}:
        return None
    if month_key(r["from"]) < month_key(_this_month(today)) - 2:
        return None
    by = told_by(lease, r["from"])
    return {"month": r["from"], "net": r["net"], "before": prev["net"], "by": by.isoformat() if by else "",
            "late": bool(by and today > by), "earliest": told_from(lease, today)}


def steps_check(lease: dict, today: date, ahead_days: int = 62) -> List[dict]:
    """With a graduated rent: each step not yet entered as a rent -- due soon (within ahead_days) or already begun. Entered: the
    net rent of its month is the step's, or was set from that very month (a changed advance from it is not its step)."""
    a = lease.get("adjust") or {}
    if a.get("kind") != "steps":
        return []
    rows = lease["rents"]

    def entered(s: dict) -> bool:
        i = max((k for k, r in enumerate(rows) if month_key(r["from"]) <= month_key(s["from"])), default=-1)
        if i <= 0:                                   # (the rent the lease begins with, or before it)
            return i == 0 and (rows[0]["from"] == s["from"] or cents(rows[0]["net"]) == cents(s["net"]))
        r = rows[i]
        return cents(r["net"]) == cents(s["net"]) or r["from"] == s["from"] and (r.get("reason") == "step" or cents(r["net"]) != cents(rows[i - 1]["net"]))
    horizon = today + timedelta(days=ahead_days)
    out = []
    for s in a["steps"]:
        d = first_day(s["from"])
        if d <= horizon and not entered(s):
            out.append({"from": s["from"], "net": s["net"], "begun": d <= today})
    return out


def percent_steps(lease: dict, today: date, ahead_days: int) -> List[dict]:
    """With a fixed yearly raise: those to come within ahead_days, each on top of the one before -- first the next one not yet
    entered, which may have begun already (of several begun only this one: entering it brings up the next)."""
    a, out = lease.get("adjust") or {}, []
    if a.get("kind") != "percent" or not a.get("percent"):
        return []
    m, net = net_since(lease), last_change(lease)["net"]
    while True:
        m, was, net = add_months(m, a["every_months"]), net, part(net, 100 + a["percent"], 100)
        if first_day(m) > today + timedelta(days=ahead_days) or net == was:          # (a few cents of rent: their raise is less than one -- none to enter)
            return out
        begun = first_day(m) <= today
        if not begun or not out:
            out.append({"from": m, "net": net, "begun": begun})


def percent_check(lease: dict, today: date) -> Optional[dict]:
    """With a fixed yearly raise: the next one not yet entered -- due soon (within two months) or already begun."""
    return next(iter(percent_steps(lease, today, 62)), None)


def _norm_iban(s: str) -> str:
    return re.sub(r"\s+", "", s or "").upper()


_LETTERS = str.maketrans({"ı": "i", "ł": "l", "ø": "o", "đ": "d", "ð": "d", "þ": "th", "æ": "ae", "œ": "oe"})


def _fold(s: str) -> str:
    """fold_text, and as a bank writes a name: without accents ("Ayşe Yılmaz" is "AYSE YILMAZ" in a booking)."""
    from report import fold_text
    if (s or "").isascii():
        return fold_text(s or "")
    s = fold_text(unicodedata.normalize("NFC", s)).translate(_LETTERS)
    return "".join(c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c))


_NO_NAME = {"herr", "frau", "familie", "firma", "gesellschaft", "gmbh", "ohg", "gbr", "mbh", "verwaltung", "deutschland", "germany", "und", "der", "die", "das",
            "den", "dem", "des", "von", "van", "vom", "zum", "zur", "fuer", "inh", "geb", "ltd", "inc", "str", "bank", "eur", "iban", "bic", "ref",
            "jan", "feb", "mar", "mrz", "apr", "mai", "jun", "jul", "aug", "sep", "sept", "okt", "nov", "dez"}


@functools.lru_cache(maxsize=4096)
def name_words(name: str) -> frozenset:
    """The words of a name that tell it apart in a booking: three letters on, no legal form, no word or month every booking has."""
    from report import PROPERTY_STOP
    return frozenset(w for w in re.findall(r"[a-z]{3,}", _fold(name)) if w not in PROPERTY_STOP and w not in _NO_NAME)


def pays(lease: dict, tx) -> bool:
    """Is a payment (into the property's accounts) from this lease's tenant? By the IBAN it came from, else by a payer's name
    in its name -- an amount coming in, never one going out."""
    return bool(payers_of([lease])(tx))


def payers_of(group: List[dict]) -> Callable[[Any], List[int]]:
    """payment -> the leases (their places in the group) it is from, as pays() has it: the payers folded once, and each
    counterparty (IBAN and name) looked at once, however many payments it made."""
    who = [([p["iban"] for p in lz.get("payers") or [] if p.get("iban")],
            [n for n in (_fold(p["name"]) for p in lz.get("payers") or [] if p.get("name")) if len(n) >= 3]) for lz in group]
    known: Dict[Tuple[str, str], List[int]] = {}

    def of(tx) -> List[int]:
        if tx.amount <= 0:
            return []
        key = (getattr(tx, "counter_iban", "") or "", getattr(tx, "name", "") or "")
        got = known.get(key)
        if got is None:
            iban, nm = _norm_iban(key[0]), _fold(key[1])
            got = known[key] = [i for i, (ibans, names) in enumerate(who) if (iban and iban in ibans) or any(n in nm for n in names)]
        return got
    return of


def by_iban(group: List[dict], tx, who: List[int]) -> List[int]:
    """Of several leases a payment is from (payers_of) those that name its very IBAN -- none does: all of them (two tenants of
    one surname, each with an IBAN of their own, stay apart)."""
    iban = _norm_iban(getattr(tx, "counter_iban", "")) if len(who) > 1 else ""
    return [i for i in who if iban and any(p.get("iban") == iban for p in group[i].get("payers") or [])] or who


def whose(group: List[dict]) -> Callable[[Any], List[int]]:
    """payment -> the leases it is from: payers_of, told apart by by_iban."""
    payer = payers_of(group)
    return lambda t: by_iban(group, t, payer(t))


class Back:
    """A payment that went back (a returned debit) as the one that came in: its amount turned round, for its lease (pays)."""

    def __init__(self, t: Any) -> None:
        self.amount, self.booking_date = -t.amount, t.booking_date
        self.counter_iban, self.name = getattr(t, "counter_iban", ""), getattr(t, "name", "")


BACK_DAYS = 70                   # a direct debit goes back within eight weeks (its payer may ask that long), and a few days
BACK_FEE = 15.0                  # what the bank adds to a debit it returns, at most
# what a bank calls it (fold_text): never any other money sent to a tenant -- a deposit, a balance of the service charges
_BACK = re.compile(r"ruecklast|rueckgabe|rueckbuch|rueckbelast|rueckueberw|ruecklaeufer|retour|\breturned\b|\brls\b")


# what the landlord sends back: a rent paid twice or too much -- the text says both that it is rent and that it goes back
_REPAID = re.compile(r"doppel|ueberzahl|zu viel|zuviel|rueckzahl|rueckerstatt|erstatt")
_NOT_RENT_BACK = re.compile(r"kaution|mietsicherheit|nebenkosten|betriebskosten|heizkosten|guthaben|abrechn|minder|(?:^|[^a-z])(?:nk|bk|hk)(?:[^a-z]|$)")


def _goes_back(t: Any) -> bool:
    """Does an amount going out to a tenant say that it is a payment of theirs going back: a returned debit, or a rent repaid?"""
    text = _text(t)
    return bool(_BACK.search(text) or _REPAID.search(text) and _RENT.search(text) and not _NOT_RENT_BACK.search(text))


def _text(t: Any) -> str:
    return _fold("%s %s" % (getattr(t, "purpose", "") or "", getattr(t, "booking_text", "") or ""))


def gone_back(payer: Callable[[Any], List[int]], txs: List[Any], refs: Any = None) -> List[Tuple[Any, Any]]:
    """The tenants' payments that went back, each with the booking that took it: [(payment, return)]. A return is an amount
    going out to a payer of the leases whose text calls it one; it takes the payment of the same amount before it (the newest),
    else one it exceeds by no more than a bank's fee -- first of those that name a month its own text names (refs: months_named; with the fee it
    may be just what another month's was) -- each payment once. One that fits none takes nothing."""
    out, taken = [], set()
    returns = [(t, set(payer(Back(t)))) for t in txs if t.amount < 0]
    for r, whose in sorted(((t, w) for t, w in returns if w and (_BACK.search(_fold(getattr(t, "name", "") or "")) or _goes_back(t))),
                           key=lambda x: (x[0].booking_date, str(x[0].id))):
        fits, named = [], set(months_named(r, refs))
        for t in txs:
            days = (r.booking_date - t.booking_date).days
            if t.amount > 0 and 0 <= days <= BACK_DAYS and 0 <= cents(-r.amount - t.amount) <= BACK_FEE and id(t) not in taken and whose & set(payer(t)):
                fits.append((not named & set(months_named(t, refs)) if named else True, cents(-r.amount - t.amount), days, str(t.id), t))
        if fits:
            t = min(fits, key=lambda x: x[:4])[4]
            taken.add(id(t))
            out.append((t, r))
    return out


# a payment its text calls something else than rent: the deposit, the balance of a service charge statement (never where it speaks of
# the rent as well, or of an advance)
_RENT = re.compile(r"(?:^|[^a-z])(?:kalt|warm|grund|netto|brutto|monats)?mieten?(?:[^a-z]|$)|vorauszahlung|abschlag")
_DEPOSIT = re.compile(r"kaution|mietsicherheit|sicherheitsleistung|genossenschaftsanteil")
_COSTS = re.compile(r"zins|mahn|auslage|porto|gebuehr|(?:^|[^a-z])(?:pauschal|kosten)")
_BALANCE = re.compile(r"(?:nebenkosten|betriebskosten|heizkosten|(?:^|[^a-z])(?:nk|bk|hk)(?:[^a-z]|$)).*(?:nachzahl|abrechn)|"
                      r"(?:nachzahl|abrechn).*(?:nebenkosten|betriebskosten|heizkosten|(?:^|[^a-z])(?:nk|bk|hk)(?:[^a-z]|$))")


def not_rent(t: Any) -> str:
    """What a tenant's payment says it is instead of rent: "deposit", "charges" (a statement's balance) or ""."""
    text = _text(t)
    if _RENT.search(text):
        return ""
    return "deposit" if _DEPOSIT.search(text) else "charges" if _BALANCE.search(text) else ""


# words that tell a payer's leases apart where a payment names one (beside each unit's own name): the kind of its rooms
_ROOMS = {"parking": ("stellpl", "parkpl", "garage", "tiefgarage", "carport"), "storage": ("lager", "keller"),
          "commercial": ("laden", "buero", "gewerbe", "praxis", "halle"), "housing": ("wohnung",)}


def account(lease: dict, txs: Iterable, frm: str, to: str, today: date, holidays=None, refs=None) -> dict:
    """Soll and Ist of one lease (account_many with it alone)."""
    return account_many([lease], txs, frm, to, today, holidays, refs)[0]


CLAIM_DAYS = 180                 # a payment of exactly what a letter asked for, interest and costs in it, counts as its answer so long
AHEAD_DAYS = 21                  # a month to come, named without its year, is meant this long before it begins at most
AHEAD_MOST = 62                  # ... and with its year this long
_SPAN = re.compile(r"(?:^|[^a-z])(?:ab|seit|bis|since|from|until)[^a-z]")     # "Miete ab 06/2024", "bis 12/2027": one month named so is none paid
LATE_DAYS = 10                   # a payment up to this many days after a month's due day is that month's, not the next one's paid ahead
EARLY_DAYS = 7                   # one this many days before a month begins is that month's
SAME_TEXT = 9                    # the same text again within this many months is no other year's
FIRST_DAYS = 62                  # the first rent of a lease is paid this long before it begins at most


def months_named(tx, refs) -> List[str]:
    """The months a payment's text names, "YYYY-MM" (refs: tx -> [(year, month)]; none: []). A month to come counts when its
    year is written too (within AHEAD_MOST) or it begins within AHEAD_DAYS: a standing order that always says "Miete Januar" pays
    November in November -- not January two months on (nothing is taken as named then). "ab 06/2024" names none either."""
    out = ["%04d-%02d" % ym for ym in refs(tx)] if refs is not None else []
    if len(set(out)) == 1 and _SPAN.search(_text(tx)):
        return []
    if out and first_day(min(out)) > tx.booking_date + timedelta(days=AHEAD_DAYS):
        text = "%s %s" % (getattr(tx, "purpose", "") or "", getattr(tx, "booking_text", "") or "")
        if first_day(min(out)) > tx.booking_date + timedelta(days=AHEAD_MOST) or not re.search(r"(?<!\d)(?:20)?%s(?!\d)" % min(out)[2:4], text):
            return []
    return out


class _Unnamed:
    """A payment as its months are read: without the tenants' names in its text."""

    def __init__(self, t: Any, drop: Callable[[str], str]) -> None:
        self.booking_date, self.purpose, self.booking_text = t.booking_date, drop(getattr(t, "purpose", "") or ""), drop(getattr(t, "booking_text", "") or "")


def nameless(group: List[dict], refs):
    """refs (tx -> the months its text names), where a tenant of these leases or a payer is called like a month: "Miete Jan Muster-Ott"
    is no rent of January -- Jan beside the name's next word is the name. "Miete Jan" alone stays a month."""
    if refs is None:
        return None
    from tax import _MONTHS
    called = {n for lz in group for n in [lz.get("tenant") or ""] + [p.get("name") or "" for p in lz.get("payers") or []]}
    found = set()
    for words in ([w.lower() for w in re.findall(r"[^\W\d_]+", n)] for n in called | {_fold(n) for n in called}):          # (as a bank writes it, too: Müller, MUELLER)
        for k, w in enumerate(words):
            if w in _MONTHS:
                found |= {x for x in (k and (words[k - 1], w), k + 1 < len(words) and (w, words[k + 1])) if x}
    if not found:
        return refs
    rx = re.compile("|".join(r"\b%s[\W_]+%s\b" % (re.escape(a), re.escape(b)) for a, b in sorted(found)), re.I)
    drop = lambda s: rx.sub(" - ", s)
    return lambda t: refs(_Unnamed(t, drop) if rx.search("%s %s" % (getattr(t, "purpose", "") or "", getattr(t, "booking_text", "") or "")) else t)


def _closes(lease: dict, k: int, holidays=None) -> date:
    """The last day a payment naming no month is taken for month k (month_key) -- from the next day on it may be the next one's."""
    return due_date(lease, month_of(k), holidays) + timedelta(days=LATE_DAYS)


def first_known(lease: dict, frm: str, to: str, day: Optional[date], holidays=None) -> int:
    """The first month of a lease (month_key; from frm on) whose payments are all seen, the accounts its rent goes to being
    known from this day on (None: not at all -- the month after to): the time the month before was paid in closes after it."""
    k, last = max(month_key(frm), month_key(lease["start"])), month_key(to) + 1
    while k < last and (day is None or day > _closes(lease, k - 1, holidays)):
        k += 1
    return k


def known_days(ledger, config: dict, group: List[dict], leaves: List[Any], since: List[date]) -> List[Optional[date]]:
    """Per lease of an area the first day every account its rent goes to is known from: the accounts its tenant paid rent into since
    a day (since, per lease); before their first payment seen every account of the area with an IBAN (which one it was then, nothing tells). One kept
    by hand counts only where there is no other. None: no account with a booking."""
    here = [a for a in leaves if not getattr(a, "group", False) and not getattr(a, "portfolio", False)]
    first = {a.uuid: ledger.earliest_tx(a.uuid) for a in here}
    online = {a.uuid for a in here if ledger.fetch_kind(a.uuid, config)[0] != "offline"}
    payer, into = whose(group), [set() for _ in group]
    began: List[Optional[date]] = [None for _ in group]
    for a in here:
        for t in ledger.transactions(a.uuid):
            its = payer(t)
            for i in its if its and not not_rent(t) else ():
                began[i] = min(began[i] or t.booking_date, t.booking_date)
                if t.booking_date >= since[i]:
                    into[i].add(a.uuid)
    known = lambda use: max((first[u] for u in (use & online or use) if first[u]), default=None)
    every = known({a.uuid for a in here if a.iban} or {a.uuid for a in here})
    out: List[Optional[date]] = []
    for got, day in zip(into, began):
        mine = known(got) if got else None
        out.append(every if mine is None else max(mine, min(every or day, day)))
    return out


def _how_often(came: set) -> int:
    """In how many months the same text came ((month it came in, the month it names or 0), both as numbers) -- the same one of another
    year ("Miete April", every spring; "April" paid in June, the next one in March: over three months later, naming another April) not counted."""
    kept: List[Tuple[int, int]] = []
    for k, named in sorted(came):
        if not any(k == j or k - j > 1 and ((k - j) % 12 in (0, 1, 11) or k - j > 3 and named != other) for j, other in kept):
            kept.append((k, named))
    return len(kept)


def lease_named(group: List[dict], who: Tuple[int, ...], t: Any) -> Optional[int]:
    """Which of these leases a payment's text names, by its rooms or its tenant's name (a payer of two tenants says whose rent
    it is; the sender's own name says nothing): the one alone that it names -- "Wohnung 12" is not "Wohnung 1", "Muster Handel GmbH"
    not "Muster GmbH". None: none, or several."""
    plain = lambda x: re.sub(r"[^a-z0-9]+", " ", _fold(x)).strip()
    text = " %s " % re.sub(r"[^a-z0-9]+", " ", _text(t)).strip()
    there, sender = set(text.split()), name_words(getattr(t, "name", "") or "")
    names = [name_words(group[i].get("tenant") or "") - sender for i in who]
    kinds = [{w for u in group[i].get("units") or [] for w in _ROOMS.get(u.get("kind") or "", ())} for i in who]
    whole = [{x for x in [plain(u.get("name") or "") for u in group[i].get("units") or []] + ([plain(group[i].get("tenant") or "")] if names[n] else [])
              if len(x) >= 3 and " %s " % x in text} for n, i in enumerate(who)]
    own = lambda sets, n: sets[n] - set().union(*(x for k, x in enumerate(sets) if k != n))
    hits = [i for n, i in enumerate(who) if any(" " + w in text for w in own(kinds, n)) or own(names, n) & there or
            any(not any(" %s " % x in " %s " % y for k, ys in enumerate(whole) if k != n for y in ys) for x in whole[n])]
    return hits[0] if len(hits) == 1 else None


def _meant(amount: float, targets: List[Tuple[int, str]], want, quiet: Iterable[int] = ()) -> Optional[int]:
    """Which of its payer's leases a payment that names none (lease_named) is for: the one it pays to the cent
    (its oldest open month, or its oldest two, three ...) -- one that no payment ever names first (quiet: the others' are named)
    -- where it does not pay all of them so (the oldest of several together: 1,000 are 500 + 500 -- unless one alone, no newer, is owed
    just that: its rent of 1,000, whichever of a day's payments the bank lists first). None: not to be told."""
    targets = list(targets)
    for i in quiet:
        so_far = 0.0
        for m in (m for j, m in targets if j == i):
            so_far = cents(so_far + want(i, m))
            if so_far == amount:
                return i
    sums: Dict[Optional[int], float] = {}
    whole = None
    for n, (i, m) in enumerate(targets):
        for key in (None, i):
            sums[key] = cents(sums.get(key, 0.0) + want(i, m))
            if sums[key] == amount and sums[key] > 0:
                if key is None:
                    return next((j for j, x in targets[n + 1:] if x <= m and j not in sums and want(j, x) == amount), None) if set(sums) - {None, i} else None          # (several leases' rents together)
                whole = key if whole is None else whole
    return whole


def _after(month: str) -> str:
    return month_of(month_key(month) + 1)


def _whose(amount: float, named: List[Tuple[int, str]], open_: List[Tuple[int, str]], month: str, want, full, quiet: Iterable[int] = (), now: str = "9999") -> Optional[int]:
    """_meant, of the months a payment names, else of those open: first those begun by its month (none: the next one). One lease's
    rent in advance only where nothing begun is paid in part: that rest is paid before a month to come -- unless it is
    just the next rent of one of them, that one's then: what the other is short of stays the other's (full: a month's rent, want: what is open of it; now: the month that runs, none after it is known on the tab)."""
    if named:
        return _meant(amount, named, want, quiet)
    last = max(month, min((m for _i, m in open_), default=month))
    begun = [x for x in open_ if x[1] <= last]
    i = _meant(amount, begun, want, quiet)
    if i is not None:
        return i
    if any(want(*x) < full(*x) for x in begun):
        whole = {i for i, m in open_ if m <= min(_after(month), now) and cents(full(i, m)) == cents(amount) and want(i, m) == full(i, m)}
        return whole.pop() if len(whole) == 1 else None
    return _meant(amount, open_, want, quiet)


def account_many(group: List[dict], txs: Iterable, frm: str, to: str, today: date, holidays=None, refs=None,
                 known: Optional[List[Optional[date]]] = None, extras: Optional[List[List[dict]]] = None) -> List[dict]:
    """Soll and Ist: each month's rent due (frm..to, months up to today's) against the payments of the tenants. Leases with a
    payer in common are reckoned together: a payment goes to the months its text names (months_named) of the leases it is
    from, else to the oldest due of them not yet paid in full -- of the lease it names (lease_named; of one day those first, then those naming a month) or is meant for (_meant) before the others -- what is left over is credit (of the first lease it is from). Rent paid ahead, its text naming a month to come, is that month's: credit
    until it begins, never an older month's (the tenant says what a payment is for, § 366 (1) BGB). A text that names the same
    month time after time ("Miete Juni 2025"), or came before too early to mean it (taken), names none. Left out: a payment that went back
    (gone_back), one that is no rent by its text (not_rent), one naming only months before frm, and one that paid the month
    before the first (up to LATE_DAYS after its due day, or until EARLY_DAYS before the first begins while it is not paid).
    known: per lease the first day its payments are known from (known_days); left out: always. Months before (first_known) that
    nothing seen has paid are "unknown": never late, in no sum, and no later payment is taken for them. The same for those the
    first payment known skips, naming a later month, where paid as long ahead they would have come before that day.
    extras: per lease its letters that asked for interest or costs beside the rent (extras_of): a payment of exactly the sum one
    asked for is that -- the rent of its months, the rest none --, one of exactly the interest and costs no rent at all.
    Per lease: {"months": [{month, due, gross, paid, open, late, unknown, by}] (by: the day of the last payment for it), "due", "paid", "open", "credit", "late", "returned":
    [{date, amount, back}] -- its payments that went back, back: the day --, "aside": [{id, why, amount}] -- its payments no month
    from the first known on was paid with, or with a part of them only: "deposit", "charges" (a statement's balance), "older" (an
    older month), "ahead" (a month to come), "extra" (interest and costs a letter asked for, with its months before frm); amount: how much of it (of a
    payment for several leases at the first of them)}], "beside": {id: amount} -- the interest and costs alone in a payment a letter
    asked for, "spare": {id: amount} -- its payments (or a part of them) no month was open
    for, "shared": {id: (month, amount)} -- those of a payer in common that went to another lease: the newest month they paid there, how much}"""
    txs, refs = list(txs), nameless(group, refs)
    payer = payers_of(group)
    sched = [[s for s in schedule(lz, frm, to, holidays) if first_day(s["month"]) <= today] for lz in group]
    paid = [{s["month"]: 0.0 for s in sc} for sc in sched]
    gross = [{s["month"]: s["gross"] for s in sc} for sc in sched]
    begun = [set(p) for p in paid]                                # (months to come join gross and paid as payments name them)
    by: List[Dict[str, str]] = [{} for _ in group]
    credit = [0.0 for _ in group]
    aside: List[Dict[Any, dict]] = [{} for _ in group]
    spare: List[Dict[Any, float]] = [{} for _ in group]
    beside: List[Dict[Any, float]] = [{} for _ in group]
    went: Dict[Any, Dict[int, Tuple[str, float]]] = {}            # a payment -> per lease the newest month it paid there, how much
    his = whose(group)
    back = gone_back(his, txs, refs)
    gone = {id(t) for t, _ in back}
    start, turn, prior, unseen = [], [], [], []                   # per lease: its first month known, the last day the month before was
    known = known or [date.min] * len(group)
    for lz, day in zip(group, known):                             # paid (none before: from when on a payment counts), what is open of that
        k = first_known(lz, frm, to, day, holidays)
        r = rent_in(lz, month_of(k - 1))
        start.append(k)
        early = first_day(month_of(k)) - timedelta(days=1 + (EARLY_DAYS if k == month_key(frm) else FIRST_DAYS))      # (a lease has no month before its first)
        turn.append(_closes(lz, k - 1, holidays) if r else min(early, _closes(lz, k - 1, holidays)))
        prior.append(r["gross"] if r and day is not None and day <= _closes(lz, k - 2, holidays) else 0.0)
        unseen.append(r["gross"] if r and not prior[-1] else 0.0)          # ... or may be, nothing tells: just its rent still is that month's, not another lease's
    want = lambda i, m: cents(gross[i][m] - paid[i][m])
    mine = sorted(((t, who) for t, who in ((t, payer(t)) for t in txs) if who), key=lambda x: (x[0].booking_date, str(x[0].id)))
    came: List[Tuple[Any, Tuple[int, ...], List[str]]] = []       # each payment: whose, the months its text names
    for t, who in mine:
        who = by_iban(group, t, who)
        if id(t) not in gone:
            came.append((t, tuple(who), months_named(t, refs)))
    names = {t.id: lease_named(group, who, t) for t, who, _ in came if len(who) > 1}
    # (one day's of several leases: those that name their lease, then those that name their month -- as the tax return, vat_rent._turn)
    came.sort(key=lambda x: (x[0].booking_date, len(x[1]) > 1 and names[x[0].id] is None, len(x[1]) > 1 and not x[2]))
    called = {names[t.id] for t, _, _ in came if names.get(t.id) is not None}
    again: Dict[tuple, set] = {}                                  # in which months the same text, or the same months named, came
    ahead: Dict[tuple, set] = {}                                  # ... and on which days too long before the month it names to mean it
    said = lambda t, who: ((who, _text(t).strip()), (who, tuple(refs(t)) if refs is not None else ()))
    for t, who, nm in came:
        for key in said(t, who):
            again.setdefault(key, set()).add((t.booking_date.year * 12 + t.booking_date.month, month_key(max(nm)) if nm else 0))
            if not nm and refs is not None and refs(t) and not _SPAN.search(_text(t)):
                ahead.setdefault(key, set()).add(t.booking_date)
    often = {key: _how_often(ks) for key, ks in again.items()}

    def taken(t: Any, who: Tuple[int, ...], nm: List[str]) -> Tuple[List[str], bool]:
        """The months a payment's text names, taken at its word, and whether that text came this once. None: a text that never changes --
        three months on the same, or it came some months before already (or weeks: on 1 and 29 March), too early to mean the month it names."""
        if not nm:
            return [], False
        times, at = max(often[key] for key in said(t, who)), t.booking_date.year * 12 + t.booking_date.month
        if times >= 3 or any(0 < at - (d.year * 12 + d.month) <= SAME_TEXT or timedelta(days=21) <= t.booking_date - d <= timedelta(days=31) for key in said(t, who) for d in ahead.get(key, ())):
            return [], False
        return nm, times == 1

    for i, day in enumerate(known):                               # paid a month ahead, the first payment seen: the one before it came
        seen = [(t, taken(t, who, nm)[0]) for t, who, nm in came if i in who and names.get(t.id, i) in (None, i)]   # before anything was
        if day is None or not seen or not seen[0][1]:             # known -- what that one was for is unknown, not missing
            continue
        first, m0 = seen[0][0].booking_date, month_key(min(seen[0][1]))
        k = start[i]
        while k < m0 and add_months_to(first, k - m0) - timedelta(days=EARLY_DAYS) < day:
            k += 1
        if k > start[i] and not any(start[i] <= month_key(m) < k for _, nm in seen for m in nm):
            start[i], turn[i], prior[i] = k, _closes(group[i], k - 1, holidays), 0.0

    claims = [list(x) for x in extras or [[] for _ in group]]

    def claimed(t: Any, who: Tuple[int, ...], nm: List[str]) -> Optional[Tuple[int, dict]]:
        """The letter a payment answers to the cent (that whose months its text names, then the newest first; of the lease its text names) -- it and the older ones about
        its months ask no more. The whole sum: not where its text names no month and it is a month's rent as well, or names other
        months (its own and the letter's day: only where it is not their rent). The interest and costs alone: where the text says so;
        names no month, the sum being no month's rent; or names months of the letter that are paid already."""
        amount, text = cents(t.amount), _text(t)
        rent, costs = any(amount in gross[j].values() for j in who), bool(_COSTS.search(text))
        for i in who if names.get(t.id) is None else (names[t.id],):
            for c in sorted(reversed(claims[i]), key=lambda c: not nm or not set(nm) <= set(c["months"])):          # (two asked for the same sum: the one whose months it names)
                if not c["date"] <= t.booking_date <= c["date"] + timedelta(days=CLAIM_DAYS):
                    continue
                ms, its = set(c["months"]), bool(nm) and set(nm) <= set(c["months"])
                if amount == c["total"] and (its or (set(nm) & (ms | {c["date"].isoformat()[:7]}) and amount != cents(sum(gross[i].get(m, 0.0) for m in set(nm)))
                                                     if nm else not rent)) or \
                        amount == c["extra"] and (costs and not (rent and _RENT.search(text)) or not nm and not rent or
                                                  its and all(want(i, m) <= 0 for m in nm if m in begun[i])):
                    claims[i] = [x for x in claims[i] if x["date"] > c["date"] or not set(x["months"]) & set(c["months"])]
                    return i, c
        return None

    def leave(t: Any, i: int, why: str, amount: float) -> None:
        x = aside[i].setdefault(t.id, {"id": t.id, "why": why, "amount": 0.0})
        x["amount"] = cents(x["amount"] + amount)

    def put(t: Any, targets: Iterable[Tuple[int, str]], left: float) -> float:
        for i, m in targets:
            take = min(want(i, m), left)
            if take > 0:
                paid[i][m] = cents(paid[i][m] + take)
                left = cents(left - take)
                by[i][m] = t.booking_date.isoformat()
                at = went.setdefault(t.id, {})
                at[i] = (max(m, at[i][0]), cents(at[i][1] + take)) if i in at else (m, take)
                if m not in begun[i]:
                    leave(t, i, "ahead", take)
        return left

    for t, who, nm in came:
        got = claimed(t, who, nm)
        if got is not None:
            i, c = got
            left = cents(t.amount - c["extra"])
            older = min(left, cents(sum(o for m, o in c["months"].items() if month_key(m) < month_key(frm))))       # (its months before the first)
            leave(t, i, "extra", cents(c["extra"] + older))
            beside[i][t.id] = c["extra"]
            left = put(t, [(i, m) for m in c["months"] if m in begun[i]], cents(left - older))
            left = put(t, sorted(((j, s["month"]) for j in who for s in sched[j] if month_key(s["month"]) >= start[j]),
                                 key=lambda x: (x[0] != i, x[1], x[0])), left)
            credit[i] = cents(credit[i] + left)
            if left > 0:
                spare[i][t.id] = left
            continue
        why = not_rent(t)
        nm, once = taken(t, who, nm)
        named = [(i, m) for m in nm for i in who if m in begun[i] and (month_key(m) >= start[i] or once and t.booking_date <= turn[i])]
        if not why and not named and once and nm and all(month_key(m) < month_key(frm) and known[i] and known[i] <= first_day(m) for m in nm for i in who):
            why = "older"                                         # (a month before the accounts were known: nothing tells -- by its day)
        if why:
            for i in who:
                leave(t, i, why, cents(t.amount) if i == who[0] else 0.0)
            continue
        later = []
        for m in nm if once else ():
            for i in who:
                r = rent_in(group[i], m) if first_day(m) > today else None
                if r is not None:
                    gross[i][m] = r["gross"]
                    paid[i].setdefault(m, 0.0)
                    later.append((i, m))
        left, now = cents(t.amount), list(who)
        if not named and not later:                               # (by its day: a month before the first one, or from that on)
            now = [i for i in who if t.booking_date > turn[i]]
            for i in who if names.get(t.id) is None else (names[t.id],):
                k = start[i]
                while i not in now and t.booking_date <= _closes(group[i], k - 1, holidays):
                    k -= 1
                if k < start[i] and month_of(k) in begun[i]:
                    left = put(t, [(i, month_of(k))], left)
                elif start[i] - 1 <= k and (i not in now or t.booking_date < first_day(month_of(start[i])) - timedelta(days=EARLY_DAYS)):
                    if i not in now and left == cents(unseen[i]) > 0:          # (two months before the payer's next lease begins: not that one's first rent)
                        prior[i], unseen[i] = left, 0.0
                    take = min(prior[i], left)
                    prior[i], left = cents(prior[i] - take), cents(left - take)
                    if take > 0:
                        leave(t, i, "older", take)
            if not now:
                if left > 0:
                    leave(t, who[0], "older", left)
                continue
        rest = sorted(((i, s["month"]) for i in now for s in sched[i] if month_key(s["month"]) >= start[i] and (i, s["month"]) not in named),
                      key=lambda x: (max(x[1], t.booking_date.isoformat()[:7]), next(s["due"] for s in sched[x[0]] if s["month"] == x[1]), x[0]))
        # (a month begun by then before one to come, and that before the next, whichever lease is due first: else a month seen paid was open again once the next began)
        if len(who) > 1 and left > 0:
            i = names[t.id] if names[t.id] is not None else _whose(left, [x for x in named if want(*x) > 0], [x for x in rest if want(*x) > 0], t.booking_date.isoformat()[:7], want, lambda j, m: gross[j][m], [j for j in who if j not in called] if called & set(who) else ())
            if i is not None:
                named.sort(key=lambda x: x[0] != i)
                rest.sort(key=lambda x: x[0] != i)
        left = put(t, named + later, left)
        k = min((month_key(m) for _, m in named), default=0)
        free = lambda m: not any((rent_in(group[i], m) or {}).get("gross") for i in who)
        while once and left > 0 and k and min(nm) < month_of(k) and (month_of(k - 1) in nm or free(month_of(k - 1))):      # (names the months right before
            k -= 1                                                    # as well -- none of rent between them: those before the first, up to their rent)
            for i in who if k < month_key(frm) and names.get(t.id) is None else (names[t.id],) if k < month_key(frm) else ():
                old = min(left, (rent_in(group[i], month_of(k)) or {}).get("gross") or 0.0)
                left = cents(left - old)
                if old > 0:
                    leave(t, who[0], "older", old)
        left = put(t, rest, left)
        if left > 0:
            credit[who[0]] = cents(credit[who[0]] + left)
            spare[who[0]][t.id] = left
    shared: List[Dict[Any, Tuple[str, float]]] = [{} for _ in group]
    for t, who, _nm in came:
        at = went.get(t.id) or {} if len(who) > 1 else {}
        for i in who:
            others = [x for j, x in at.items() if j != i]
            if others:
                shared[i][t.id] = (max(x[0] for x in others), cents(sum(x[1] for x in others)))
    out = []
    for i, sc in enumerate(sched):
        credit[i] = cents(credit[i] + sum(p for m, p in paid[i].items() if m not in begun[i]))
        rows = []
        for s in sc:
            o = want(i, s["month"])
            unknown = o > 0.005 and month_key(s["month"]) < start[i]
            late = o > 0.005 and not unknown and date.fromisoformat(s["due"]) < today
            rows.append({"month": s["month"], "due": s["due"], "gross": s["gross"], "paid": paid[i][s["month"]], "open": o, "late": late,
                         "unknown": unknown, "by": by[i].get(s["month"], "")})
        sure = [r for r in rows if not r["unknown"]]
        tot_due = cents(sum(r["gross"] for r in sure))
        tot_paid = cents(sum(r["paid"] for r in sure))
        out.append({"months": rows, "due": tot_due, "paid": tot_paid, "open": cents(tot_due - tot_paid), "credit": credit[i],
                    "late": [r["month"] for r in rows if r["late"]],
                    "returned": [{"date": t.booking_date.isoformat(), "amount": cents(t.amount), "back": r.booking_date.isoformat()}
                                 for t, r in back if i in his(t)],
                    "aside": [x for x in aside[i].values() if x["amount"] or x["why"] != "ahead"], "beside": beside[i], "spare": spare[i], "shared": shared[i]})
    return out


def _this_month(today: date) -> str:
    return "%04d-%02d" % (today.year, today.month)


def apply(lease: dict, what: str, today: date, series: Dict[str, float]) -> dict:
    """The lease with the rent change Kontor proposes now entered (after the click): "index" (the raise its index clause
    allows, from its earliest month), "step" (the next step of a graduated rent), "percent" (the next fixed raise) -- the
    other parts of the rent (utilities, heating, other) as they were. ValueError when there is none to enter."""
    lz = normalized(lease)
    if what == "index":
        ix = index_check(lz, series, today)
        if not ix or not ix["reached"]:
            raise ValueError("adjust.index.none")
        row = {"from": ix["earliest"], "net": ix["new_net"], "reason": "index", "index_month": ix["index_month"], "index_value": ix["index_value"]}
    elif what == "step":
        st = steps_check(lz, today)
        if not st:
            raise ValueError("adjust.steps.none")
        row = {"from": st[0]["from"], "net": st[0]["net"], "reason": "step"}
    elif what == "percent":
        pc = percent_check(lz, today)
        if not pc:
            raise ValueError("adjust.percent.none")
        row = {"from": pc["from"], "net": pc["net"], "reason": "step"}
    else:
        raise ValueError("adjust")
    out = dict(lease)
    out["rents"] = _entered(lz["rents"], row)
    return normalized(out)


def _entered(rows: List[dict], row: dict) -> List[dict]:
    """The rents with a new net rent from row's month: a new entry with the other parts as they were -- or, where one of that
    month changed only them (a new advance), that one with the new net; entries after it that kept the old net get it, too."""
    k = month_key(row["from"])
    before = [r for r in rows if month_key(r["from"]) < k]
    if not before:
        raise ValueError("rents.from")
    old = before[-1]
    same = next((r for r in rows if month_key(r["from"]) == k), None)
    if same is not None and cents(same["net"]) != cents(old["net"]):
        raise ValueError("rents.from")
    later = [dict(r) for r in rows if month_key(r["from"]) > k]
    for r in later:
        if cents(r["net"]) != cents(old["net"]):
            break
        r["net"] = row["net"]
    return before + [dict({p: (same or old)[p] for p in PARTS[1:]}, **row)] + later


def wants_index(config: Any, today: date) -> bool:
    """Does a lease that runs (not ended before this month) follow the index? Then Kontor keeps the index up to date by itself
    (service.py: lease_prices) -- the hints on the tab Mieter need its newest month. What cannot be read counts as no."""
    now = month_key(_this_month(today))
    ims = config.get("real_estate") if isinstance(config, dict) else None
    for im in ims if isinstance(ims, list) else []:
        ls = im.get("leases") if isinstance(im, dict) else None
        for raw in ls if isinstance(ls, list) else []:
            try:
                lz = normalized(raw)
            except (ValueError, TypeError):
                continue
            if lz["adjust"]["kind"] == "index" and not (lz["end"] and month_key(lz["end"]) < now):
                return True
    return False


def told_of(issued: Any) -> Dict[Tuple[str, str], list]:
    """The declarations of a rent set by the index made so far (the register of letters.json: "issued"), per (property,
    lease): their (month, net) -- what status and notice take as told. What cannot be read counts as none."""
    out: Dict[Tuple[str, str], list] = {}
    for x in issued if isinstance(issued, list) else []:
        if isinstance(x, dict) and x.get("kind") == "index_letter" and isinstance(x.get("net"), (int, float)) and not isinstance(x.get("net"), bool):
            out.setdefault((str(x.get("property")), str(x.get("lease"))), []).append((str(x.get("month")), float(x["net"])))
    return out


def letter_day(entry: dict) -> Optional[date]:
    """The day a letter in the register was made (None: none that can be)."""
    try:
        d = date.fromisoformat(entry.get("date"))
    except (ValueError, TypeError):
        return None
    return d if 2000 <= d.year < 2200 else None


REMIND_BACK = 36                 # months: what a reminder this old was about is looked at still (rent falls under the statute of limitations after three years)


def reminded_since(issued: Any, today: date) -> Dict[Tuple[str, str], str]:
    """Per (property, lease) the oldest month a reminder of the last three years was about (without those never sent): the
    account of the lease reaches back to it, so rent asked for is not gone with the turn of the year."""
    out: Dict[Tuple[str, str], str] = {}
    first = add_months(_this_month(today), -REMIND_BACK)
    for x in issued if isinstance(issued, list) else []:
        if isinstance(x, dict) and x.get("kind") == "rent_reminder" and not x.get("void") and letter_day(x) and isinstance(x.get("months"), list):
            key = (str(x.get("property")), str(x.get("lease")))
            for m in x["months"]:
                m = m.get("month") if isinstance(m, dict) else None
                if is_month(m):
                    out[key] = max(first, min(out.get(key) or m, m))
    return out


def extras_of(issued: Any) -> Dict[Tuple[str, str], List[dict]]:
    """The reminders in the register that asked for interest or costs beside the rent, per (property, lease), oldest first:
    {date, total, extra, months: {month: what was open}} -- what account_many takes as extras. Without those never sent or noted
    by hand; what cannot be read counts as none."""
    num = lambda x: float(x) if isinstance(x, (int, float)) and not isinstance(x, bool) and 0 <= x < 1e12 else 0.0
    out: Dict[Tuple[str, str], List[dict]] = {}
    for x in issued if isinstance(issued, list) else []:
        if not isinstance(x, dict) or x.get("kind") != "rent_reminder" or x.get("void") or not isinstance(x.get("months"), list):
            continue
        extra = cents(sum(num(x.get(k)) for k in ("interest", "costs", "flat")))
        day = letter_day(x)
        if day and extra > 0 and num(x.get("total")) > extra:
            out.setdefault((str(x.get("property")), str(x.get("lease"))), []).append(
                {"date": day, "total": cents(num(x["total"])), "extra": extra, "months": {str(m["month"]): num(m.get("open")) for m in x["months"] if isinstance(m, dict) and is_month(m.get("month"))}})
    return {k: sorted(v, key=lambda c: c["date"]) for k, v in out.items()}


def beside(ledger, config: dict, bereiche: List[dict], issued: Any, today: date, holidays=None, refs=None) -> Dict[Any, float]:
    """The interest and costs of a reminder in what the tenants paid, per payment (its id), of every area: what account_many finds,
    from the first month any of the area's letters asked for on -- however long ago: a VAT return filed stays as it was."""
    asked, out = extras_of(issued), {}
    for area, items in (by_area(config)[1] if asked and ledger else {}).items():
        extras = [asked.get((pid, lz["id"])) or [] for pid, _, lz in items]
        months = [m for x in extras for c in x for m in c["months"]]
        b = next((x for x in bereiche if str(x.get("id")) == area), None)
        if not months or b is None:
            continue
        group, frm = [lz for _, _, lz in items], min(months)
        txs = [t for a in b["leaves"] if not getattr(a, "group", False) for t in ledger.transactions(a.uuid)]
        known = known_days(ledger, config, group, b["leaves"], [first_day(frm) - timedelta(days=62)] * len(group))
        for at, theirs in apart(group, txs):
            if any(extras[i] for i in at):
                for acc in account_many([group[i] for i in at], theirs, frm, _this_month(today), today, holidays, refs, [known[i] for i in at], [extras[i] for i in at]):
                    out.update(acc["beside"])
    return out


def by_area(config: Any) -> Tuple[Dict[str, List[dict]], Dict[str, List[Tuple[str, int, dict]]]]:
    """The leases of every property, those of an area together (they are reckoned together: account_many): ({property: a row
    per lease, {"id"} -- with the tenant and the error where it cannot be read}, {area: [(property, row's place, lease as
    read)]})."""
    out: Dict[str, List[dict]] = {}
    areas: Dict[str, List[Tuple[str, int, dict]]] = {}
    ims = config.get("real_estate") if isinstance(config, dict) else None
    for im in ims if isinstance(ims, list) else []:
        if not isinstance(im, dict) or not isinstance(im.get("leases"), list) or not im["leases"]:
            continue
        rows = out.setdefault(str(im.get("id")), [])
        for raw in im["leases"]:
            lid, tenant = str((raw or {}).get("id") or "") if isinstance(raw, dict) else "", str((raw or {}).get("tenant") or "") if isinstance(raw, dict) else ""
            try:
                lz = normalized(raw)
            except (ValueError, TypeError) as e:
                rows.append({"id": lid, "tenant": tenant, "error": str(e)})
                continue
            rows.append({"id": lid})
            areas.setdefault(str(im.get("area") or ""), []).append((str(im.get("id")), len(rows) - 1, lz))
    return out, areas


def apart(group: List[dict], txs: List[Any]) -> List[Tuple[List[int], List[Any]]]:
    """The leases of an area by whose payments touch: those with a payer in common together (their places), each with the
    bookings of its payers -- what one of them is asked for says nothing about the others."""
    payer, top = whose(group), list(range(len(group)))

    def of(i: int) -> int:
        while top[i] != i:
            i = top[i]
        return i
    seen = [(t, w) for t in txs for w in [payer(t if t.amount > 0 else Back(t))] if w]      # (whichever way the money goes)
    for w in {tuple(w) for _, w in seen}:
        for i in w[1:]:
            a, b = sorted((of(w[0]), of(i)))
            top[b] = a
    out: Dict[int, Tuple[List[int], List[Any]]] = {}
    for i in range(len(group)):
        out.setdefault(of(i), ([], []))[0].append(i)
    for t, w in seen:
        out[of(w[0])][1].append(t)
    return list(out.values())


def status(ledger, config: dict, bereiche: List[dict], today: date, series: Dict[str, float], holidays=None, refs=None,
           told: Optional[Dict[Tuple[str, str], list]] = None, since: str = "", extras: Optional[Dict[Tuple[str, str], List[dict]]] = None,
           reminded: Optional[Dict[Tuple[str, str], str]] = None) -> Dict[str, List[dict]]:
    """Each property's leases as they stand today: the rent now, Soll and Ist since January of last year -- or since the month
    given, for the report of an earlier period (area_report.py); where a letter reminded of an older month, since that (reminded:
    reminded_since) -- (the payments into the accounts of the property's area -- its leases with a payer in common reckoned
    together, so his payments are counted once: apart), what is late, what its clause lets change
    now, and a rent set by the index the tenant is still to be told of (told: the (month, net) of the declarations made, per
    (property, lease); extras: extras_of). A lease that cannot be read stands with its error (the page says which field)."""
    now = _this_month(today)
    frm = since or "%04d-01" % (today.year - 1)
    out, areas = by_area(config)
    for area, items in areas.items():
        b = next((x for x in bereiche if str(x.get("id")) == area), None)
        txs = [t for a in (b["leaves"] if b else []) if not getattr(a, "group", False) for t in ledger.transactions(a.uuid)] if ledger else []
        group = [lz for _, _, lz in items]
        parts, starts, accs = apart(group, txs), [""] * len(group), [{}] * len(group)
        for at, _ in parts:
            for i in at:
                starts[i] = min([frm] + [(reminded or {}).get((items[j][0], group[j]["id"])) or now for j in at])
        known = known_days(ledger, config, group, b["leaves"], [first_day(f) - timedelta(days=62) for f in starts]) if ledger and b else None
        for at, theirs in parts:
            for i, acc in zip(at, account_many([group[i] for i in at], theirs, starts[at[0]], now, today, holidays, refs, known and [known[i] for i in at],
                                               [(extras or {}).get((items[i][0], group[i]["id"])) or [] for i in at])):
                accs[i] = acc
        for (pid, k, lz), acc in zip(items, accs):
            ended = bool(lz["end"]) and month_key(lz["end"]) < month_key(now)
            year = [m for m in acc["months"] if m["month"].startswith("%04d-" % today.year) and not m["unknown"]]
            out[pid][k] = {"id": out[pid][k]["id"], "tenant": lz["tenant"], "units": lz["units"], "start": lz["start"], "end": lz["end"],
                           "ended": ended, "vat": lz["vat"], "rent": rent_in(lz, now), "months": acc["months"],
                           "year": {"due": cents(sum(m["gross"] for m in year)), "paid": cents(sum(m["paid"] for m in year)),
                                    "open": cents(sum(m["open"] for m in year))},
                           "open": acc["open"], "credit": acc["credit"], "late": acc["late"], "returned": acc["returned"],
                           "aside": acc["aside"], "spare": acc["spare"], "shared": acc["shared"],
                           "index": None if ended else index_check(lz, series, today),
                           "notice": None if ended else notice(lz, today, (told or {}).get((pid, lz["id"])) or ()),
                           "steps": [] if ended else steps_check(lz, today),
                           "percent": None if ended else percent_check(lz, today)}
    return out


def unclaimed(ledger, config: dict, bereiche: List[dict], today: date) -> Dict[str, List[dict]]:
    """Rent no lease claims, per property that has leases: the payments since January of last year booked in a category of rent
    below the property's own (rental_form: your line, else by its words -- deposits, VAT, purchase and grants are none) from someone
    who is a payer of no lease of the area -- by payer, the latest first: [{name, iban, count, sum, amount, first, last, ids}]
    (amount: the last one). Changes nothing: whose rent it is, you say (a payer added to a lease)."""
    from model import norm_cat
    from report import below, fold_text, property_branch, property_part, reader
    import rental_form
    said = reader(config if isinstance(config, dict) else {})
    ims = [im for im in (config.get("real_estate") if isinstance(config, dict) and isinstance(config.get("real_estate"), list) else []) if isinstance(im, dict)]
    mine = ((config if isinstance(config, dict) else {}).get("tax") or {}).get("rental_rows") or {}
    lzs: Dict[str, List[dict]] = {}
    letting: Dict[str, str] = {}                         # a property's category -> the property, where it has leases
    for im in ims:
        got = []
        for raw in im["leases"] if isinstance(im.get("leases"), list) else []:
            try:
                got.append(normalized(raw))
            except (ValueError, TypeError):
                continue
        lzs.setdefault(str(im.get("area") or ""), []).extend(got)
        for c in [im.get("category")] + list(im.get("categories") or []) if got else ():
            if isinstance(c, str) and norm_cat(c):
                letting.setdefault(norm_cat(c), str(im.get("id")))
    main = {norm_cat(str(im["category"])) for im in ims if im.get("category")}
    branches = main | {norm_cat(c) for im in ims for c in im.get("categories") or [] if isinstance(c, str) and norm_cat(c)}
    rent: Dict[str, str] = {}

    def property_of(path: str) -> str:                   # the property whose rent a category is ("": none's)
        if path not in rent:
            b = property_branch(path, branches)
            rel = fold_text((below(said(path), b) or "") if b in main else said(path)) if b else ""
            row = rental_form.chosen(path, mine) or (rental_form.proposed(rel, True) if rel else "")
            rent[path] = letting.get(b, "") if b and row in rental_form.RENT + ("advances", "arrears", "family_advances") \
                and not property_part(said(path), b if b in main else True, True) else ""
        return rent[path]
    out: Dict[str, List[dict]] = {}
    since = date(today.year - 1, 1, 1)
    for b in bereiche if ledger else []:
        area = str(b.get("id"))
        if not lzs.get(area):
            continue
        by: Dict[Tuple[str, str], list] = {}
        for a in b["leaves"]:
            for t in [] if getattr(a, "group", False) else ledger.transactions(a.uuid):
                if t.amount <= 0 or not t.category_path or not since <= t.booking_date <= today:
                    continue
                pid = property_of(norm_cat(t.category_path))
                if pid and not any(pays(lz, t) for lz in lzs[area]):
                    by.setdefault((pid, _norm_iban(t.counter_iban) or _fold(t.name)), []).append(t)
        for (pid, _), its in by.items():
            its.sort(key=lambda t: (t.booking_date, t.id))
            last = its[-1]
            out.setdefault(pid, []).append({"name": (last.name or "").strip()[:200], "iban": _norm_iban(last.counter_iban)[:34], "count": len(its),
                                            "sum": cents(sum(t.amount for t in its)), "amount": cents(last.amount), "first": its[0].booking_date.isoformat(),
                                            "last": last.booking_date.isoformat(), "ids": [t.id for t in its[-200:]]})
    for rows in out.values():
        rows.sort(key=lambda r: (r["last"], r["sum"], r["name"], r["iban"]), reverse=True)
    return out
