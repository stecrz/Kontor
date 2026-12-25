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

import re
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


def month_of(k: int) -> str:
    return "%04d-%02d" % (k // 12, k % 12 + 1)


def add_months(m: str, n: int) -> str:
    return month_of(month_key(m) + n)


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
    pct = (now / base_value - 1) * 100
    pts = now - base_value
    reached = (ix.get("threshold_points") is not None and abs(pts) >= ix["threshold_points"] - 1e-9) if ix.get("threshold_points") is not None \
        else abs(pct) >= (ix.get("threshold_percent") or 0) - 1e-9 and abs(pct) > 1e-9
    net = last_change(lease)["net"]
    new_net = index_net(net, base_value, now, ix["factor_percent"])
    # how soon: not before min_months after the rent was last changed (§ 557b Abs. 2 BGB for a home: a year unchanged)
    last_from = last_change(lease)["from"]
    this_month = "%04d-%02d" % (today.year, today.month)
    eff = ix["effective"]
    nxt = add_months(this_month, 2 if eff == "notice_second" else 1)
    if eff == "auto":
        nxt = add_months(newest, 1)
    earliest_by_time = add_months(last_from, ix["min_months"]) if ix["min_months"] else last_from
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
    """With a graduated rent: each step not yet entered as a rent -- due soon (within ahead_days) or already begun."""
    a = lease.get("adjust") or {}
    if a.get("kind") != "steps":
        return []
    have = {r["from"] for r in lease["rents"]}
    horizon = today + timedelta(days=ahead_days)
    out = []
    for s in a["steps"]:
        d = first_day(s["from"])
        if s["from"] not in have and d <= horizon:
            out.append({"from": s["from"], "net": s["net"], "begun": d <= today})
    return out


def percent_steps(lease: dict, today: date, ahead_days: int) -> List[dict]:
    """With a fixed yearly raise: those to come within ahead_days, each on top of the one before -- first the next one not yet
    entered, which may have begun already (of several begun only this one: entering it brings up the next)."""
    a, out = lease.get("adjust") or {}, []
    if a.get("kind") != "percent" or not a.get("percent"):
        return []
    last = last_change(lease)
    m, net = last["from"], last["net"]
    while True:
        m, net = add_months(m, a["every_months"]), part(net, 100 + a["percent"], 100)
        if first_day(m) > today + timedelta(days=ahead_days):
            return out
        begun = first_day(m) <= today
        if not begun or not out:
            out.append({"from": m, "net": net, "begun": begun})


def percent_check(lease: dict, today: date) -> Optional[dict]:
    """With a fixed yearly raise: the next one not yet entered -- due soon (within two months) or already begun."""
    return next(iter(percent_steps(lease, today, 62)), None)


def _norm_iban(s: str) -> str:
    return re.sub(r"\s+", "", s or "").upper()


def _fold(s: str) -> str:
    from report import fold_text
    return fold_text(s or "")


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


class Back:
    """A payment that went back (a returned debit) as the one that came in: its amount turned round, for its lease (pays)."""

    def __init__(self, t: Any) -> None:
        self.amount, self.booking_date = -t.amount, t.booking_date
        self.counter_iban, self.name = getattr(t, "counter_iban", ""), getattr(t, "name", "")


BACK_DAYS = 70                   # a direct debit goes back within eight weeks (its payer may ask that long), and a few days
BACK_FEE = 15.0                  # what the bank adds to a debit it returns, at most
# what a bank calls it (fold_text): never any other money sent to a tenant -- a deposit, a balance of the service charges
_BACK = re.compile(r"ruecklast|rueckgabe|rueckbuch|rueckbelast|rueckueberw|ruecklaeufer|retour|\breturned\b|\brls\b")


def _text(t: Any) -> str:
    return _fold("%s %s" % (getattr(t, "purpose", "") or "", getattr(t, "booking_text", "") or ""))


def gone_back(payer: Callable[[Any], List[int]], txs: List[Any]) -> List[Tuple[Any, Any]]:
    """The tenants' payments that went back, each with the booking that took it: [(payment, return)]. A return is an amount
    going out to a payer of the leases whose text calls it one; it takes the payment of the same amount before it (the newest),
    else one it exceeds by no more than a bank's fee -- each payment once. One that fits none takes nothing."""
    out, taken = [], set()
    returns = [(t, set(payer(Back(t)))) for t in txs if t.amount < 0]
    for r, whose in sorted(((t, w) for t, w in returns if w and _BACK.search(_fold(getattr(t, "name", "") or "") + " " + _text(t))),
                           key=lambda x: (x[0].booking_date, str(x[0].id))):
        fits = []
        for t in txs:
            days = (r.booking_date - t.booking_date).days
            if t.amount > 0 and 0 <= days <= BACK_DAYS and 0 <= cents(-r.amount - t.amount) <= BACK_FEE and id(t) not in taken and whose & set(payer(t)):
                fits.append((cents(-r.amount - t.amount), days, str(t.id), t))
        if fits:
            t = min(fits, key=lambda x: x[:3])[3]
            taken.add(id(t))
            out.append((t, r))
    return out


# a payment its text calls something else than rent: the deposit, the balance of a service charge statement (never where it speaks of
# the rent as well, or of an advance)
_RENT = re.compile(r"(?:^|[^a-z])(?:kalt|warm|grund|netto|brutto|monats)?mieten?(?:[^a-z]|$)|vorauszahlung|abschlag")
_DEPOSIT = re.compile(r"kaution|mietsicherheit|sicherheitsleistung|genossenschaftsanteil")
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


AHEAD_DAYS = 21                  # a month to come, named without its year, is meant this long before it begins at most
AHEAD_MOST = 62                  # ... and with its year this long
_SPAN = re.compile(r"(?:^|[^a-z])(?:ab|seit|bis|since|from|until)[^a-z]")     # "Miete ab 06/2024", "bis 12/2027": one month named so is none paid
LATE_DAYS = 10                   # a payment up to this many days after a month's due day is that month's, not the next one's paid ahead
EARLY_DAYS = 7                   # one this many days before a month begins is that month's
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


def known_days(ledger, config: dict, group: List[dict], leaves: List[Any], since: date) -> List[Optional[date]]:
    """Per lease of an area the first day every account its rent goes to is known from: the accounts its tenant paid into since
    then -- none yet: every account of the area with an IBAN. One kept by hand counts only where there is no other. None: no
    account with a booking."""
    here = [a for a in leaves if not getattr(a, "group", False) and not getattr(a, "portfolio", False)]
    first = {a.uuid: ledger.earliest_tx(a.uuid) for a in here}
    online = {a.uuid for a in here if ledger.fetch_kind(a.uuid, config)[0] != "offline"}
    payer, into = payers_of(group), [set() for _ in group]
    for a in here:
        for t in ledger.transactions(a.uuid):
            if t.amount > 0 and t.booking_date >= since:
                for i in by_iban(group, t, payer(t)):
                    into[i].add(a.uuid)
    out: List[Optional[date]] = []
    for got in into:
        use = got or {a.uuid for a in here if a.iban} or {a.uuid for a in here}
        days = [first[u] for u in (use & online or use) if first[u]]
        out.append(max(days) if days else None)
    return out


def _how_often(months: set) -> int:
    """In how many months (numbers) the same text came -- the same one of another year ("Miete April", every spring) not counted."""
    kept: List[int] = []
    for k in sorted(months):
        if not any(k - j > 1 and (k - j) % 12 in (0, 1, 11) for j in kept):
            kept.append(k)
    return len(kept)


def _meant(group: List[dict], who: Tuple[int, ...], t: Any, amount: float, targets: List[Tuple[int, str]], want) -> Optional[int]:
    """Which of its payer's leases a payment is for: the one alone whose rooms its text names, else the one it pays to the cent
    (its oldest open month, or its oldest two, three ...) where it does not pay all of them so. None: not to be told."""
    text = " %s " % re.sub(r"[^a-z0-9]+", " ", _text(t))
    words = []
    for i in who:
        ws = set()
        for u in group[i].get("units") or []:
            name = re.sub(r"[^a-z0-9]+", " ", _fold(u.get("name") or "")).strip()
            ws |= set(_ROOMS.get(u.get("kind") or "", ())) | ({name} if len(name) >= 3 else set())
        words.append(ws)
    hits = [i for n, i in enumerate(who) if any(" " + w in text for w in words[n] - set().union(*(x for k, x in enumerate(words) if k != n)))]
    if len(hits) == 1:
        return hits[0]
    sums: Dict[Optional[int], float] = {}
    whole = None
    for i, m in targets:
        for key in (None, i):
            sums[key] = cents(sums.get(key, 0.0) + want(i, m))
            if sums[key] == amount and sums[key] > 0:
                if key is None:
                    return None
                whole = key if whole is None else whole
    return whole


def account_many(group: List[dict], txs: Iterable, frm: str, to: str, today: date, holidays=None, refs=None,
                 known: Optional[List[Optional[date]]] = None) -> List[dict]:
    """Soll and Ist: each month's rent due (frm..to, months up to today's) against the payments of the tenants. Leases with a
    payer in common are reckoned together: a payment goes to the months its text names (months_named) of the leases it is
    from, else to the oldest due of them not yet paid in full -- of the lease it is meant for first (_meant) -- what is left
    over is credit (of the first lease it is from). Rent paid ahead, its text naming a month to come, is that month's: credit
    until it begins, never an older month's (the tenant says what a payment is for, § 366 (1) BGB). A text that names the same
    month time after time ("Miete Juni 2025") names none. Left out: a payment that went back
    (gone_back), one that is no rent by its text (not_rent), one naming only months before frm, and one that paid the month
    before the first (up to LATE_DAYS after its due day, or until EARLY_DAYS before the first begins while it is not paid).
    known: per lease the first day its payments are known from (known_days); left out: always. Months before (first_known) that
    nothing seen has paid are "unknown": never late, in no sum, and no later payment is taken for them.
    Per lease: {"months": [{month, due, gross, paid, open, late, unknown}], "due", "paid", "open", "credit", "late", "returned":
    [{date, amount, back}] -- its payments that went back, back: the day --, "aside": [{id, why, amount}] -- its payments no month
    from the first known on was paid with, or with a part of them only: "deposit", "charges" (a statement's balance), "older" (an
    older month), "ahead" (a month to come); amount: how much of it (of a payment for several leases at the first of them)}"""
    txs = list(txs)
    payer = payers_of(group)
    sched = [[s for s in schedule(lz, frm, to, holidays) if first_day(s["month"]) <= today] for lz in group]
    paid = [{s["month"]: 0.0 for s in sc} for sc in sched]
    gross = [{s["month"]: s["gross"] for s in sc} for sc in sched]
    begun = [set(p) for p in paid]                                # (months to come join gross and paid as payments name them)
    credit = [0.0 for _ in group]
    aside: List[Dict[Any, dict]] = [{} for _ in group]
    his = lambda t: by_iban(group, t, payer(t))
    back = gone_back(his, txs)
    gone = {id(t) for t, _ in back}
    start, turn, prior = [], [], []                               # per lease: its first month known, the last day the month before was
    known = known or [date.min] * len(group)
    for lz, day in zip(group, known):                             # paid (none before: from when on a payment counts), what is open of that
        k = first_known(lz, frm, to, day, holidays)
        r = rent_in(lz, month_of(k - 1))
        start.append(k)
        turn.append(_closes(lz, k - 1, holidays) if r or k == month_key(frm) else first_day(month_of(k)) - timedelta(days=FIRST_DAYS + 1))
        prior.append(r["gross"] if r and day is not None and day <= _closes(lz, k - 2, holidays) else 0.0)
    want = lambda i, m: cents(gross[i][m] - paid[i][m])
    mine = sorted(((t, who) for t, who in ((t, payer(t)) for t in txs) if who), key=lambda x: (x[0].booking_date, str(x[0].id)))
    came: List[Tuple[Any, Tuple[int, ...], List[str]]] = []       # each payment: whose, the months its text names
    for t, who in mine:
        who = by_iban(group, t, who)
        if id(t) not in gone:
            came.append((t, tuple(who), months_named(t, refs)))
    again: Dict[tuple, set] = {}                                  # in which months the same text, or the same months named, came
    said = lambda t, who: ((who, _text(t).strip()), (who, tuple(refs(t)) if refs is not None else ()))
    for t, who, nm in came:
        for key in said(t, who):
            again.setdefault(key, set()).add(t.booking_date.year * 12 + t.booking_date.month)
    often = {key: _how_often(ks) for key, ks in again.items()}

    def leave(t: Any, i: int, why: str, amount: float) -> None:
        x = aside[i].setdefault(t.id, {"id": t.id, "why": why, "amount": 0.0})
        x["amount"] = cents(x["amount"] + amount)

    def put(t: Any, targets: Iterable[Tuple[int, str]], left: float) -> float:
        for i, m in targets:
            take = min(want(i, m), left)
            if take > 0:
                paid[i][m] = cents(paid[i][m] + take)
                left = cents(left - take)
                if m not in begun[i]:
                    leave(t, i, "ahead", take)
        return left

    for t, who, nm in came:
        why, times = not_rent(t), max(often[key] for key in said(t, who)) if nm else 0
        nm, once = nm if times < 3 else [], times == 1             # (three months on the same text: it never changes, and names none)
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
            for i in who:
                k = start[i]
                while i not in now and t.booking_date <= _closes(group[i], k - 1, holidays):
                    k -= 1
                if k < start[i] and month_of(k) in begun[i]:
                    left = put(t, [(i, month_of(k))], left)
                elif start[i] - 1 <= k and t.booking_date < first_day(month_of(start[i])) - timedelta(days=EARLY_DAYS):
                    take = min(prior[i], left)
                    prior[i], left = cents(prior[i] - take), cents(left - take)
                    if take > 0:
                        leave(t, i, "older", take)
            if not now:
                if left > 0:
                    leave(t, who[0], "older", left)
                continue
        rest = sorted(((i, s["month"]) for i in now for s in sched[i] if month_key(s["month"]) >= start[i] and (i, s["month"]) not in named),
                      key=lambda x: (next(s["due"] for s in sched[x[0]] if s["month"] == x[1]), x[0]))
        if len(who) > 1 and left > 0:
            i = _meant(group, who, t, left, [x for x in named or rest if want(*x) > 0], want)
            if i is not None:
                named.sort(key=lambda x: x[0] != i)
                rest.sort(key=lambda x: x[0] != i)
        left = put(t, named + later + rest, left)
        if left > 0:
            credit[who[0]] = cents(credit[who[0]] + left)
    out = []
    for i, sc in enumerate(sched):
        credit[i] = cents(credit[i] + sum(p for m, p in paid[i].items() if m not in begun[i]))
        rows = []
        for s in sc:
            o = want(i, s["month"])
            unknown = o > 0.005 and month_key(s["month"]) < start[i]
            late = o > 0.005 and not unknown and date.fromisoformat(s["due"]) < today
            rows.append({"month": s["month"], "due": s["due"], "gross": s["gross"], "paid": paid[i][s["month"]], "open": o, "late": late, "unknown": unknown})
        sure = [r for r in rows if not r["unknown"]]
        tot_due = cents(sum(r["gross"] for r in sure))
        tot_paid = cents(sum(r["paid"] for r in sure))
        out.append({"months": rows, "due": tot_due, "paid": tot_paid, "open": cents(tot_due - tot_paid), "credit": credit[i],
                    "late": [r["month"] for r in rows if r["late"]],
                    "returned": [{"date": t.booking_date.isoformat(), "amount": cents(t.amount), "back": r.booking_date.isoformat()}
                                 for t, r in back if i in his(t)],
                    "aside": [x for x in aside[i].values() if x["amount"] or x["why"] != "ahead"]})
    return out


def _this_month(today: date) -> str:
    return "%04d-%02d" % (today.year, today.month)


def apply(lease: dict, what: str, today: date, series: Dict[str, float]) -> dict:
    """The lease with the rent change Kontor proposes now entered (after the click): "index" (the raise its index clause
    allows, from its earliest month), "step" (the next step of a graduated rent), "percent" (the next fixed raise) -- the
    other parts of the rent (utilities, heating, other) as they were. ValueError when there is none to enter."""
    lz = normalized(lease)
    last = last_change(lz)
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
    if month_key(row["from"]) <= month_key(last["from"]):
        raise ValueError("rents.from")
    for p in PARTS[1:]:
        row[p] = last[p]
    out = dict(lease)
    out["rents"] = list(lease.get("rents") or []) + [row]
    return normalized(out)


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


def status(ledger, config: dict, bereiche: List[dict], today: date, series: Dict[str, float], holidays=None, refs=None,
           told: Optional[Dict[Tuple[str, str], list]] = None, since: str = "") -> Dict[str, List[dict]]:
    """Each property's leases as they stand today: the rent now, Soll and Ist since January of last year -- or since the month
    given, for the report of an earlier period (area_report.py) -- (the payments into the accounts of the property's area -- the
    leases of an area reckoned together, so a payer of two leases is counted once), what is late, what its clause lets change
    now, and a rent set by the index the tenant is still to be told of (told: the (month, net) of the declarations made, per
    (property, lease)). A lease that cannot be read stands with its error (the page says which field)."""
    now = _this_month(today)
    frm = since or "%04d-01" % (today.year - 1)
    out, areas = by_area(config)
    for area, items in areas.items():
        b = next((x for x in bereiche if str(x.get("id")) == area), None)
        txs = [t for a in (b["leaves"] if b else []) if not getattr(a, "group", False) for t in ledger.transactions(a.uuid)] if ledger else []
        group = [lz for _, _, lz in items]
        known = known_days(ledger, config, group, b["leaves"], first_day(frm) - timedelta(days=62)) if ledger and b else None
        accs = account_many(group, txs, frm, now, today, holidays, refs, known)
        for (pid, k, lz), acc in zip(items, accs):
            ended = bool(lz["end"]) and month_key(lz["end"]) < month_key(now)
            year = [m for m in acc["months"] if m["month"].startswith("%04d-" % today.year) and not m["unknown"]]
            out[pid][k] = {"id": out[pid][k]["id"], "tenant": lz["tenant"], "units": lz["units"], "start": lz["start"], "end": lz["end"],
                           "ended": ended, "vat": lz["vat"], "rent": rent_in(lz, now), "months": acc["months"],
                           "year": {"due": cents(sum(m["gross"] for m in year)), "paid": cents(sum(m["paid"] for m in year)),
                                    "open": cents(sum(m["open"] for m in year))},
                           "open": acc["open"], "credit": acc["credit"], "late": acc["late"], "returned": acc["returned"],
                           "aside": acc["aside"],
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
    from report import below, fold_text, property_branch, property_part
    import rental_form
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
        if got and im.get("category"):
            letting[norm_cat(str(im["category"]))] = str(im.get("id"))
    branches = {norm_cat(str(im["category"])) for im in ims if im.get("category")}
    rent: Dict[str, str] = {}

    def property_of(path: str) -> str:                   # the property whose rent a category is ("": none's)
        if path not in rent:
            b = property_branch(path, branches)
            rel = fold_text(below(path, b) or "") if b else ""
            row = rental_form.chosen(path, mine) or (rental_form.proposed(rel, True) if rel else "")
            rent[path] = letting.get(b, "") if b and row in rental_form.RENT + ("advances", "arrears", "family_advances") \
                and not property_part(path, b, True) else ""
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
