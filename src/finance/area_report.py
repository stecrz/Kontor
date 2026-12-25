"""The figures of an area's monthly or yearly report (the PDF: area_report_pdf.py) -- from the figures the pages show, nothing worked
out a second time: the balance sheet and the cash flow of the dataset (report.py), rent due and paid (leases.py), interest and
debt of the properties (investments.py), what is due (reminders.py, service_charges.py, leases.py). No file, no clock, no net.

Every amount is a whole number of cents, so that sums hold exactly; None is "unknown" -- never estimated, never left out. Unknown
is a balance before an account's first one: carried back by the pages (they mark it "vor Nov 26 unbekannt"), or none there because
its bookings begin with a balance of its own (the cash flow's row "Anfangssaldo"; the pages count nothing before it). A paper for
others says "unknown" for both, and beside it the net worth without these accounts, the same accounts at every date.

A period is one closed month ("2026-10") or one closed calendar year ("2026"). A month is compared with the average of the twelve
months before it and with the same month a year before, a year with the year before."""
from __future__ import annotations

from datetime import date, timedelta
from typing import Any, Dict, Iterable, List, Optional, Tuple

import investments
from report import CASH_SECTIONS, OFF_BALANCE, ROLES

SECTIONS = ("summary", "wealth", "cash", "deviations", "properties", "due")        # what can be left out, in their order on the paper
BACK = 12                                       # months a report looks back: the average, the charts
Cents = Optional[int]


def cents(v: Any) -> int:
    return int(round(float(v or 0.0) * 100))


def month_no(mk: str) -> int:
    return int(mk[:4]) * 12 + int(mk[5:7]) - 1


def month_of(n: int) -> str:
    return "%04d-%02d" % (n // 12, n % 12 + 1)


def before(mk: str, n: int = 1) -> str:
    return month_of(month_no(mk) - n)


def shares(sums: List[int], n: int, total: Optional[int] = None) -> List[int]:
    """Each sum over n months as an amount per month, in cents that add up exactly: to `total`, or to the whole sum's average."""
    if total is None:
        total = _half(sum(sums), n)
    parts = [divmod(s, n) for s in sums]
    out, left = [q for q, _ in parts], total - sum(q for q, _ in parts)
    order = sorted(range(len(sums)), key=lambda i: (-parts[i][1], i))
    k = 0
    while left and order:                        # (what rounding down left over goes where it cut most; at most a cent each)
        i = order[k % len(order)] if left > 0 else order[-1 - k % len(order)]
        out[i] += 1 if left > 0 else -1
        left += -1 if left > 0 else 1
        k += 1
    return out


def _half(s: int, n: int) -> int:
    """s / n to the nearest cent, half away from zero (as amounts are rounded by hand)."""
    q = (2 * abs(s) + n) // (2 * n)
    return q if s >= 0 else -q


def closed(ds: dict) -> List[str]:
    """The months of the area's data that are over."""
    return [m for m in ds.get("months") or [] if m < str(ds.get("actual_until") or "")]


def periods(datasets: Iterable[dict]) -> Dict[str, List[str]]:
    """What a report can be made for: the closed months and calendar years any of these areas has data in, the newest first."""
    months, years = set(), set()
    for ds in datasets:
        if not isinstance(ds, dict) or "error" in ds:
            continue
        got = closed(ds)
        months.update(got)
        years.update(m[:4] for m in got if m[:4] < str(ds.get("actual_until") or "")[:4])
    return {"month": sorted(months, reverse=True), "year": sorted(years, reverse=True)}


def kind_of(period: str) -> str:
    """"month" or "year" of a period's name -- ValueError: neither."""
    p = str(period)
    if len(p) == 4 and p.isascii() and p.isdigit() and "1900" <= p < "2200":
        return "year"
    if len(p) == 7 and p.isascii() and p[4] == "-" and p[:4].isdigit() and p[5:].isdigit() and "1900" <= p[:4] < "2200" and "01" <= p[5:] <= "12":
        return "month"
    raise ValueError("period")


def _leaves(ds: dict) -> List[dict]:
    return [r for r in (ds.get("balance") or {}).get("rows") or [] if not r.get("group") and r.get("role") not in OFF_BALANCE]


TRANSIT = "Geldtransit"                         # (the balance sheet's own row: its name there is in the page's language)


def _name(r: dict) -> str:
    return TRANSIT if r.get("transit") else str(r.get("name") or "")


class _Balance:
    """The balance sheet at a closed month's end: positions, accounts and totals -- unknown where the page's figure rests on a
    balance carried back, or on none before an account's opening balance."""

    def __init__(self, ds: dict) -> None:
        self.bal = ds.get("balance") or {}
        self.months = closed(ds)
        self.has = set(self.months)
        self.leaves = _leaves(ds)
        self.groups = {r["role"]: r for r in self.bal.get("rows") or [] if r.get("group")}
        self.since: Dict[str, str] = {r["id"]: r["projected_before"] for r in self.leaves if r.get("projected_before")}
        for z in _rows(ds, "valuation"):
            if z.get("kind") == "opening" and z.get("account"):
                mk = min((m for m, v in (z.get("amounts") or {}).items() if cents(v)), default="")
                self.since[z["account"]] = max(self.since.get(z["account"], ""), mk)

    def missing(self, mk: str) -> List[dict]:
        """The accounts whose balance at this month's end is not known."""
        return [r for r in self.leaves if mk < self.since.get(r["id"], "")]

    def account(self, r: dict, mk: str) -> Cents:
        """What an account held -- nothing where it was not there yet, None where that is not known."""
        if mk not in self.has or mk < self.since.get(r["id"], ""):
            return None
        return cents((r.get("amounts") or {}).get(mk))

    def position(self, role: str, mk: str) -> Cents:
        if mk not in self.has or any(r.get("role") == role for r in self.missing(mk)):
            return None
        return cents((self.groups[role].get("amounts") or {}).get(mk)) if role in self.groups else 0

    def total(self, what: str, mk: str) -> Cents:
        """"assets", "liabilities_side" or "net_worth" as the balance sheet has it."""
        gone = {r.get("role") == "liabilities" for r in self.missing(mk)}
        if mk not in self.has or (gone if what == "net_worth" else (what == "liabilities_side") in gone):
            return None
        return cents((self.bal.get(what) or {}).get(mk))

    def without(self, out: set, mk: str) -> Cents:
        """The net worth without these accounts (their ids)."""
        if mk not in self.has:
            return None
        return cents((self.bal.get("net_worth") or {}).get(mk)) - sum(cents((r.get("amounts") or {}).get(mk)) for r in self.leaves if r["id"] in out)


def _wealth(b: _Balance, cols: List[str], shown: List[str]) -> dict:
    """Assets and debts at the dates of the columns, by position and account, and the net worth at each month end shown."""
    rows = []
    for role in ROLES:
        if role in OFF_BALANCE or role not in b.groups:
            continue
        amounts = [b.position(role, mk) for mk in cols]
        accs = []
        for r in b.leaves:
            if r.get("role") == role:
                vals = [b.account(r, mk) for mk in cols]
                if any(v is None or v for v in vals):
                    accs.append({"id": r["id"], "name": _name(r), "amounts": vals, "since": b.since.get(r["id"], "")})
        if any(v is None or v for v in amounts) or accs:
            rows.append({"role": role, "amounts": amounts, "accounts": sorted(accs, key=lambda a: -max(abs(v or 0) for v in a["amounts"]))})
    have = [mk for mk in shown if mk in b.has]
    out = {r["id"]: r for mk in have for r in b.missing(mk)}
    names = [{"name": _name(r), "since": b.since[r["id"]]} for r in b.leaves if r["id"] in out]
    return {"cols": cols, "rows": rows, "assets": [b.total("assets", mk) for mk in cols], "debts": [b.total("liabilities_side", mk) for mk in cols],
            "net_worth": [b.total("net_worth", mk) for mk in cols], "cash": [b.position("cash", mk) for mk in cols],
            "unknown": names, "known_part": [b.without(set(out), mk) for mk in cols] if out else None,
            "series": [{"month": mk, "amount": b.without(set(out), mk)} for mk in shown], "out": sorted(out)}


def _rows(ds: dict, section: str) -> List[dict]:
    return next((s.get("rows") or [] for s in (ds.get("cashflow") or {}).get("sections") or [] if s.get("name") == section), [])


def _sum(z: dict, months: Iterable[str]) -> int:
    return sum(cents((z.get("amounts") or {}).get(mk)) for mk in months)


# what moves the net worth: the rows of the cash flow that count in it, by their kind -- each of its own name on the paper. A loan
# taken up or saving paid in without an account it goes to is no gain or loss in value, money moved to an account in another
# currency no withdrawal.
PARTS = ("operating", "capital_income", "interest", "external", "foreign", "loans", "saved", "value", "opening", "correction", "unclear", "rest")


def _bridge(ds: dict, b: _Balance, months: List[str], out: set) -> Optional[dict]:
    """What moved the net worth over the period (as the wealth bridge of the page Cashflow), without the accounts in `out`: the
    parts (PARTS) add up to the change; "mixed": those that hold both ways (a loan taken up and repaid). None: the balance before
    the period is not in the data."""
    start = before(months[0])
    if start not in b.has:
        return None
    ways: Dict[str, List[int]] = {"loans": [_sum(z, months) for z in _rows(ds, "financing") if z.get("kind") in ("drawdown", "repayment") and not z.get("account")], "saved": []}
    parts = {k: 0 for k in PARTS}
    abroad = {a.get("id") for a in b.bal.get("outside") or [] if a.get("role") == "foreign_currency"}
    values: Dict[str, int] = {}
    for sec in (ds.get("cashflow") or {}).get("sections") or []:
        for z in sec.get("rows") or []:
            if not z.get("nw"):
                continue
            v, name, kind = _sum(z, months), sec.get("name"), z.get("kind")
            if name == "valuation":
                if z.get("account") in out:
                    continue                                # (worth not known: neither is its gain)
                if kind in ("opening", "correction"):
                    parts[kind] += v
                elif kind in ("no_account", "no_target"):
                    parts["loans" if kind == "no_account" else "saved"] += v
                    ways["loans" if kind == "no_account" else "saved"] += [_sum(z, [mk]) for mk in months]
                else:
                    parts["value"] += v
                    values[str(z.get("group") or z.get("row") or "")] = values.get(str(z.get("group") or z.get("row") or ""), 0) + v
            elif kind in ("interest", "capital_income"):
                parts[kind] += v
            elif name in ("income", "expenses", "unclear"):
                parts["unclear" if name == "unclear" else "operating"] += v
            elif name == "investing" and kind == "category" and z.get("account") not in abroad:
                parts["saved"] += v
                ways["saved"] += [_sum(z, [mk]) for mk in months]
            else:
                parts["foreign" if z.get("account") in abroad else "external"] += v
    end = months[-1]
    delta = (b.without(out, end) or 0) - (b.without(out, start) or 0)
    parts["rest"] = delta - sum(parts.values())
    ways["value"] = list(values.values())
    return {"mixed": sorted(k for k, vs in ways.items() if vs and min(vs) < 0 < max(vs)), "start": b.without(out, start), "end": b.without(out, end), "delta": delta, "parts": parts, "whole": not out,
            "values": sorted(([k, v] for k, v in values.items() if v), key=lambda x: (-abs(x[1]), x[0]))}


FLOWS = ("income", "expenses", "unclear", "investing", "financing")
KINDS = {"capital_income": ("investing", "capital_income"), "drawdown": ("financing", "drawdown"), "repayment": ("financing", "repayment"),
         "interest": ("financing", "interest")}


def _flows(ds: dict, b: _Balance, months: List[str]) -> Dict[str, int]:
    """The cash flow of these months: each section's sum, what is named within them, and what lies between it and the change of
    cash the balance sheet shows (None where that is not known: a month without one before it in the data, an account of cash
    whose balance is not known at one of their ends)."""
    out: Dict[str, Any] = {k: sum(_sum(z, months) for z in _rows(ds, k)) for k in FLOWS}
    for k, (sec, kind) in KINDS.items():
        out[k] = sum(_sum(z, months) for z in _rows(ds, sec) if z.get("kind") == kind)
    rec = (ds.get("cashflow") or {}).get("reconciliation") or {}
    out["gap"] = None if any(mk not in rec or b.position("cash", mk) is None or b.position("cash", before(mk)) is None for mk in months) else sum(cents(rec[mk].get("diff_cash")) for mk in months)
    return out


def _per_month(f: Dict[str, int], n: int) -> Dict[str, Any]:
    """The same per month over n months -- the sections (and the gap) adding up to the cent."""
    keys = [k for k in FLOWS] + (["gap"] if f["gap"] is not None else [])
    out: Dict[str, Any] = dict(zip(keys, shares([f[k] for k in keys], n)))
    out.setdefault("gap", None)
    for k in KINDS:
        out[k] = _half(f[k], n)
    return out


def _cash(ds: dict, b: _Balance, months: List[str], kind: str) -> dict:
    """The cash flow of the period and of what it is compared with: cols [{"id", "months", "n", ...figures}] -- "period", then for
    a month "average" (of the up to twelve months before) and "year" (the same month a year before), for a year "before" (the
    year before, only where all of it is in the data)."""
    have = closed(ds)
    cols = [dict(_flows(ds, b, months), id="period", months=months, n=len(months))]
    first = months[0]
    if kind == "month":
        past = [mk for mk in have if mk < first][-BACK:]
        past = [mk for mk in past if month_no(mk) >= month_no(first) - BACK]
        cols.append(dict(_per_month(_flows(ds, b, past), len(past)), id="average", months=past, n=len(past)) if past else {"id": "average", "months": [], "n": 0})
        old = before(first, 12)
        cols.append(dict(_flows(ds, b, [old]), id="year", months=[old], n=1) if old in have else {"id": "year", "months": [], "n": 0})
        bars = past + months
    else:
        y = "%04d" % (int(first[:4]) - 1)
        old_y = [mk for mk in have if mk[:4] == y]
        cols.append(dict(_flows(ds, b, old_y), id="before", months=old_y, n=12) if len(old_y) == 12 else {"id": "before", "months": [], "n": 0})
        bars = months
    gaps: Dict[str, int] = {}
    for mk in months:
        for key, amount, _ in ((ds.get("cashflow") or {}).get("reconciliation") or {}).get(mk, {}).get("reasons_cash") or []:
            gaps[key] = gaps.get(key, 0) + cents(amount)
    surplus = [{"month": mk, "amount": sum(_sum(z, [mk]) for k in ("income", "expenses") for z in _rows(ds, k))} for mk in bars]
    return {"cols": cols, "bars": surplus, "gaps": sorted(([k, v] for k, v in gaps.items() if v), key=lambda x: (-abs(x[1]), x[0]))}


NO_CATEGORY = "Ohne Kategorie"                  # the row (report.classify) of payments Kontor finds no position for


def _categories(ds: dict, section: str, months: List[str]) -> Dict[Tuple[str, str], int]:
    """Income or expenses by category ((category, "")): what a row holds beyond its categories under the row's name (("", row));
    payments without a category in MoneyMoney are ("", "")."""
    out: Dict[Tuple[str, str], int] = {}
    for z in _rows(ds, section):
        left = _sum(z, months)
        for d in z.get("details") or []:
            v = _sum(d, months)
            left -= v
            key = (str(d.get("category") or ""), "")
            out[key] = out.get(key, 0) + v
        if left:
            key = ("", "" if z.get("row") == NO_CATEGORY else str(z.get("row") or ""))
            out[key] = out.get(key, 0) + left
    return out


def _deviations(ds: dict, cash: dict, kind: str) -> Optional[dict]:
    """Income and expenses by category against what they are compared with (a month: the average of the months before; a year:
    the year before), the largest difference first. The rows add up to the surplus of both columns. None: nothing to compare."""
    now, base = cash["cols"][0], cash["cols"][1]
    if not base["n"]:
        return None
    rows = []
    for sec in ("income", "expenses"):
        a, was = _categories(ds, sec, now["months"]), _categories(ds, sec, base["months"])
        keys = sorted(set(a) | set(was))
        old = [was.get(k, 0) for k in keys]
        per = shares(old, base["n"], base[sec]) if kind == "month" else old
        for k, p in zip(keys, per):
            v = a.get(k, 0)
            if v or p:
                rows.append({"section": sec, "category": k[0], "row": k[1], "now": v, "base": p, "diff": v - p})
    rows.sort(key=lambda r: (-abs(r["diff"]), r["section"], r["category"], r["row"]))
    return {"rows": rows, "now": now["income"] + now["expenses"], "base": base["income"] + base["expenses"]}


def _debt(b: _Balance, inv: dict, at: dict, mk: str) -> Cents:
    """What a property's loans owe at a month's end: as its account has it (investments.at_month) -- which knows none of a loan
    before its first booking, where the balance sheet does: not taken up yet, or (its opening balance) unknown."""
    rows = {r["id"]: r for r in b.leaves}
    if at["by_category"] or any(u not in rows for u in inv.get("loans") or []):
        return None if at["debt"] is None else cents(at["debt"])
    owed = [b.account(rows[u], mk) for u in set(inv.get("loans") or [])]
    return None if any(v is None for v in owed) else -sum(v or 0 for v in owed)


def _properties(ds: dict, b: _Balance, area: str, invs: List[dict], leases: Dict[str, List[dict]], months: List[str], rent_from: str) -> List[dict]:
    """The area's properties over the period: rent due and paid (its leases), what is late up to the period's end (as known
    today), interest paid, debt at its end. A key that does not apply (no lease, no loan) is missing; None is unknown; "booked":
    no lease -- "paid" is then its income as booked."""
    out = []
    end = months[-1]
    for inv in invs:
        if inv.get("kind") != "property" or str(inv.get("area")) != area:
            continue
        row: Dict[str, Any] = {"id": str(inv.get("property")), "name": str(inv.get("name") or "")}
        ls = leases.get(row["id"]) or []
        if ls:
            known = months[0] >= rent_from and not any("error" in x for x in ls)
            ms = [m for x in ls if "error" not in x for m in x.get("months") or []]
            mine = [m for m in ms if m["month"] in months]
            row["due"] = sum(cents(m["gross"]) for m in mine) if known else None
            seen = known and not any(m.get("unknown") for m in mine)          # (a month before the bookings known: paid or not, nobody can say)
            row["paid"] = sum(cents(m["paid"]) for m in mine) if seen else None
            row["late"] = sum(cents(m["open"]) for m in ms if m["month"] <= end and m.get("late")) if seen else None
            row["unseen"] = any(m.get("unknown") for m in ms if m["month"] <= end)
        at = investments.at_month(ds, inv, invs, months)
        if at["loans"]:
            row["interest"] = -cents(at["interest"])
            row["debt"] = _debt(b, inv, at, end)
        elif at["interest"]:
            row["interest"] = -cents(at["interest"])
        if not ls and at["income"]:                  # (no lease kept in Kontor: what was booked for it, by the month it was booked in)
            row.update(paid=cents(at["income"]), booked=True)
        if any(row.get(k, 0) is None or row.get(k, 0) for k in ("due", "paid", "late", "interest", "debt")):
            out.append(row)
    return out


AHEAD = 92                                    # days: what of Fristen & Termine the report names beforehand (what is late: always)
DATED = ("returns", "svz", "loan_end", "extra", "limit", "lease_end", "invoice")          # its kinds not reckoned below already. Left out:
#   your own dates and planned events (free words that may name somebody), and a rent to come (nothing to do)


def due(area: str, ds: dict, today: date, reminders: Optional[dict] = None, charges: Optional[Dict[str, List[dict]]] = None,
        leases: Optional[Dict[str, List[dict]]] = None, properties: Optional[Dict[str, str]] = None, plan: bool = True,
        dates: Optional[Iterable[dict]] = None, unread: bool = False) -> List[dict]:
    """What the area has before it as of today, the most urgent first: [{"kind", "date" (a day or month, "": none), "name" (the
    property), "n", ...}] -- from what the pages point out: VAT returns, fixed rates (reminders), service charge statements,
    leases (rent late, a change due, a raise to tell), the plan's bank balance, and of Fristen & Termine (dates: deadlines.gather)
    the DATED ones not ticked off, late or within the next AHEAD days -- unread: some of its dates could not be reckoned, said as the last one.
    properties: id -> name of those of the area.
    Tenants are counted, never named."""
    rem, props, out = reminders or {}, properties or {}, []
    day = today.isoformat()
    for v in rem.get("vat") or []:
        if str(v.get("area")) == area:
            for state in ("overdue", "open", "changed"):
                out += [{"kind": "vat_" + state, "date": p["due"], "period": p["key"], "late": state == "overdue"} for p in v.get(state) or []]
    for f in rem.get("fixed_rate") or []:
        if str(f.get("property")) in props:
            out.append({"kind": "fixed_rate", "date": f["until"], "name": props[str(f["property"])], "loan": str(f.get("loan") or "")})
    grouped: Dict[tuple, dict] = {}

    def add(kind: str, when: str, name: str, amount: int = 0, late: bool = False, **more) -> None:
        got = grouped.setdefault((kind, when, name, late, tuple(sorted(more.items()))), dict({"kind": kind, "date": when, "name": name, "n": 0, "amount": 0, "late": late}, **more))
        got["n"] += 1
        got["amount"] += amount
    for pid, name in props.items():
        for c in (charges or {}).get(pid) or []:
            add("charges", c["deadline"], name, late=bool(c.get("overdue")), to=c["to"])
        for x in (leases or {}).get(pid) or []:
            if "error" in x:
                continue
            if x.get("late"):
                late = set(x["late"])
                add("rent_late", "", name, sum(cents(m["open"]) for m in x.get("months") or [] if m["month"] in late), late=True)
            if x.get("notice"):
                add("rent_notice", x["notice"].get("by") or x["notice"]["month"], name, late=bool(x["notice"].get("late")), month=x["notice"]["month"])
            ix = x.get("index")
            if ix and ix.get("reached"):
                add("rent_index", str(ix.get("earliest") or ""), name)
            for st in (x.get("steps") or [])[:1] or ([x["percent"]] if x.get("percent") else []):
                add("rent_step", st["from"], name, late=bool(st.get("begun")))
    last = (today + timedelta(days=AHEAD)).isoformat()
    for x in dates or []:
        if x["kind"] not in DATED or str(x["area"]) != area or x["done"] or not (x["overdue"] or x["date"] <= last):
            continue
        when, amount = x["date"][:7] if x["month_only"] else x["date"], 0 if x["amount"] is None else abs(cents(x["amount"]))
        add("date_" + x["kind"], when, props.get(str(x["property"])) or "", amount, bool(x["overdue"]),
            **({"year": x["key"].rpartition(":")[2]} if x["kind"] in ("returns", "svz", "limit") else {}))
    out += grouped.values()
    low = (ds.get("plan_figures") or {}).get("below_zero")
    if plan and low:
        out.append({"kind": "cash_low", "date": low["month"], "amount": cents(low["amount"])})
    # late first, then by day (a month: its first day), what has no day last
    order = {k: i for i, k in enumerate(("rent_late", "vat_overdue", "charges", "vat_open", "vat_changed", "rent_notice", "rent_step", "rent_index", "fixed_rate", "date_svz", "date_returns", "date_loan_end", "date_extra", "date_limit", "date_lease_end", "date_invoice", "cash_low"))}
    out.sort(key=lambda x: (not x.get("late"), (x["date"] + "-01")[:10] if x["date"] else day, order.get(x["kind"], 99), str(x.get("name") or ""), str(x.get("period") or x.get("year") or "")))
    return out + [{"kind": "unread", "date": ""}] * bool(unread)


def _loan_unseen(ds: dict, b: _Balance, end: str) -> bool:
    """Is money owed that no account of the balance sheet shows -- a loan kept by its payments only, with one in the twelve months
    up to the period's end, or more taken up than repaid? (Not said where a loan's balances are kept without its bookings: it may
    be that one.)"""
    if any(r.get("role") == "liabilities" and r.get("history_source") == "balances" for r in b.leaves):
        return False
    per = {mk: sum(cents((z.get("amounts") or {}).get(mk)) for z in _rows(ds, "valuation") if z.get("kind") == "no_account") for mk in b.months if mk <= end}
    return any(v for mk, v in per.items() if month_no(mk) > month_no(end) - BACK) or sum(per.values()) > 0


def _uncategorised(ds: dict, months: Iterable[str]) -> int:
    """The payments without a category in these months: per month and row what they come to, whatever its sign."""
    months = list(months)
    return sum(abs(cents((d.get("amounts") or {}).get(mk))) for sec in CASH_SECTIONS for z in _rows(ds, sec) for mk in months
               for d in ([z] if z.get("row") == NO_CATEGORY else [d for d in z.get("details") or [] if not d.get("category")]))


def _notes(ds: dict, b: _Balance, cash: dict, months: List[str], fetched: Optional[dict]) -> List[dict]:
    """What a reader has to know about the data, each with the sections it belongs to ((): any): {"kind", "sections", ...}."""
    out: List[dict] = []
    outside = (ds.get("balance") or {}).get("outside") or []
    fx = [a for a in outside if a.get("role") == "foreign_currency"]
    if fx:
        out.append({"kind": "foreign", "sections": ("wealth",), "names": ["%s (%s)" % (a.get("name"), a.get("currency")) for a in fx]})
    aval = [cents((a.get("amounts") or {}).get(months[-1])) for a in outside if a.get("role") == "contingent"]
    if any(aval):
        out.append({"kind": "contingent", "sections": ("wealth",), "amount": abs(sum(aval)), "n": sum(1 for v in aval if v)})
    if _loan_unseen(ds, b, months[-1]):
        out.append({"kind": "loan_unseen", "sections": ("wealth",)})
    beside = {mk for c in cash["cols"][1:] for mk in c["months"]} - set(months)
    loose, was = _uncategorised(ds, months), _uncategorised(ds, beside)
    if loose or was:
        out.append({"kind": "no_category", "sections": ("cash", "deviations"), "amount": loose, "before": was})
    end = month_no(months[-1]) + 1                              # (fetched before the period was over: something may be missing)
    mine = {r["id"]: r for r in b.leaves}
    behind = [a for a in (fetched or {}).get("accounts") or [] if a.get("uuid") in mine and a.get("kind") == "online" and not a.get("old")
              and a.get("time") and month_no(str(a["time"])[:7]) < end]
    if behind:
        out.append({"kind": "behind", "sections": (), "accounts": [{"name": mine[a["uuid"]].get("name") or a.get("name"), "day": str(a["time"])[:10]} for a in behind]})
    return out


def as_of(ds: dict, fetched: Optional[dict]) -> str:
    """How fresh the area's data are: the newest time a bank answered for one of its accounts ("YYYY-MM-DD HH:MM") -- "" where
    none of them is fetched from a bank."""
    mine = {r["id"] for r in (ds.get("balance") or {}).get("rows") or [] if not r.get("group")}
    return max((str(a["time"]) for a in (fetched or {}).get("accounts") or [] if a.get("uuid") in mine and a.get("kind") == "online" and a.get("time")), default="")


def figures(ds: dict, period: str, invs: Iterable[dict] = (), leases: Optional[Dict[str, List[dict]]] = None, rent_from: str = "",
            todo: Iterable[dict] = (), fetched: Optional[dict] = None) -> dict:
    """Everything the report of one area says about a period, in cents. ds: the area's dataset with its plan applied; invs: the
    investments of all areas; leases: property id -> its leases with their months since rent_from; todo: due(...); fetched:
    when each account was last fetched. ValueError("period"): no closed month of it in the area's data."""
    kind = kind_of(period)
    if "error" in ds:
        raise ValueError("period")
    have = closed(ds)
    months = [mk for mk in have if mk == period or (kind == "year" and mk[:4] == period)]
    if not months or (kind == "year" and period >= str(ds.get("actual_until") or "")[:4]):
        raise ValueError("period")
    invs = list(invs)
    b = _Balance(ds)
    end = months[-1]
    cols = [end, before(end), before(end, 12)] if kind == "month" else [end, before(end, 12)]
    shown = [before(end, i) for i in range(BACK, -1, -1)]
    area = ds.get("area") or {}
    aid = str(area.get("id"))
    wealth = _wealth(b, cols, shown)
    # (what moved the net worth: of all of it where both ends are known, else without the accounts the sheet leaves out)
    out = set(wealth.pop("out")) if b.missing(end) or b.missing(before(months[0])) else set()
    cash = _cash(ds, b, months, kind)
    return {"area": {"id": aid, "name": str(area.get("name") or ""), "kind": area.get("kind")}, "kind": kind, "period": period,
            "months": months, "first": have[0], "since": months[0] if kind == "year" and len(months) < 12 else "", "as_of": as_of(ds, fetched), "today": str(ds.get("today") or ""),
            "wealth": wealth, "bridge": _bridge(ds, b, months, out), "cash": cash, "deviations": _deviations(ds, cash, kind),
            "properties": _properties(ds, b, aid, invs, leases or {}, months, rent_from), "due": list(todo),
            "notes": _notes(ds, b, cash, months, fetched)}
