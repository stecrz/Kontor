"""Side by side: periods, areas, properties and companies in one table, made comparable where professionals would -- every figure
taken from the part that reckons it (report.py, property_years.py, accounting.figures_view), none reckoned anew. Here only: which
months are compared, the average month where periods differ in length, rent per m², margins, the difference in amount and percent
against the first column. What is unknown stays None, and so does every difference that rests on it; what makes a column
incomplete is said (in English, for the assistant). Pure: no file, no connection, no clock."""
from __future__ import annotations

import re
from typing import Any, Callable, Dict, List, Optional, Tuple

MOST = 6                                               # columns side by side
MONTH = re.compile(r"(?:19|20)\d\d-(?:0[1-9]|1[0-2])")

# (figure, kind): "flow" money of a period, "cost" the same below zero, "stock" money of a day, "debt" the same below zero,
# "ratio" percent (its difference: percentage points), "sqm" money per m² and month, "times" a multiple
AREA = (("income", "flow"), ("expenses", "cost"), ("surplus", "flow"), ("saving_rate", "ratio"), ("investing", "flow"), ("financing", "flow"), ("interest", "cost"),
        ("value_changes", "flow"), ("net_worth_change", "flow"), ("net_worth", "stock"), ("assets", "stock"), ("liabilities", "debt"), ("liquid_assets", "stock"), ("equity_ratio", "ratio"))
PROPERTY = (("rent", "flow"), ("costs", "cost"), ("interest", "cost"), ("depreciation", "cost"), ("result", "flow"), ("tax", "cost"), ("result_after_tax", "flow"),
            ("repayment", "cost"), ("cashflow", "flow"), ("rent_per_sqm_month", "sqm"), ("costs_per_sqm_month", "sqm"), ("costs_of_rent", "ratio"),
            ("value", "stock"), ("debt", "debt"), ("equity", "stock"), ("rent_of_value", "ratio"), ("debt_of_value", "ratio"), ("return_on_equity", "ratio"))
COMPANY = (("revenue", "flow"), ("gross", "flow"), ("gross_margin", "ratio"), ("ebitda", "flow"), ("ebitda_margin", "ratio"), ("result", "flow"), ("result_margin", "ratio"),
           ("liquidity", "stock"), ("working_capital", "stock"), ("net_debt", "stock"), ("equity", "stock"), ("equity_ratio", "ratio"), ("net_debt_to_ebitda", "times"))
PER_TIME = ("flow", "cost")


class Unclear(ValueError):
    """What was asked for cannot be read or compared: why, for the assistant."""


def number(m: str) -> int:
    return int(m[:4]) * 12 + int(m[5:7]) - 1


def month(n: int) -> str:
    return "%04d-%02d" % (n // 12, n % 12 + 1)


def span(lo: str, hi: str) -> List[str]:
    return [month(n) for n in range(number(lo), number(hi) + 1)]


def period(text: Any) -> Tuple[str, str]:
    """"2025", "2025-03" or "2025-01..2025-06" as its first and last month."""
    s = re.sub(r"\s+", "", str(text or ""))
    if re.fullmatch(r"(19|20)\d\d", s):
        return s + "-01", s + "-12"
    ends = s.split("..")
    if len(ends) > 2 or not all(MONTH.fullmatch(e) for e in ends) or ends[0] > ends[-1]:
        raise Unclear("periods: YYYY, YYYY-MM or YYYY-MM..YYYY-MM, not %r" % str(text)[:40])
    return ends[0], ends[-1]


def whole_year(p: Tuple[str, str]) -> bool:
    return p[0][:4] == p[1][:4] and (p[0][5:], p[1][5:]) == ("01", "12")


def same_months(periods: List[Tuple[str, str]], known: List[str]) -> Tuple[List[Tuple[str, str]], Optional[Tuple[str, str]]]:
    """Whole years of which one is not over (or begins before the first known month): each cut to the months all of them have --
    a year with its Christmas is no measure for one without. known: the closed months. The second value: (from, to) as "MM",
    None where nothing was cut."""
    if len(periods) < 2 or not known or not all(whole_year(p) for p in periods):
        return periods, None
    lo, hi = 1, 12
    for a, b in periods:
        got = [m for m in known if a <= m <= b]
        if not got:
            return periods, None                       # (one without any month: nothing to align to, it says so itself)
        lo, hi = max(lo, int(got[0][5:])), min(hi, int(got[-1][5:]))
    if lo > hi or (lo, hi) == (1, 12):
        return periods, None
    return [("%s-%02d" % (a[:4], lo), "%s-%02d" % (a[:4], hi)) for a, _ in periods], ("%02d" % lo, "%02d" % hi)


def share(part: Optional[float], whole: Optional[float]) -> Optional[float]:
    """In percent, one digit; None without a whole above nothing."""
    return None if part is None or whole is None or whole <= 0 else round(100 * part / whole, 1) + 0.0


def cents(v: Optional[float]) -> Optional[float]:
    return None if v is None else round(v, 2) + 0.0


# -- one column each ----------------------------------------------------------------------------------------------------------
def of_area(b: dict, lo: str, hi: str, sides: Callable[[dict, str], dict], named: Callable[[dict], str]) -> dict:
    """An area's figures of a period (b: its part of the dataset). sides: assets, debts and liquid assets of a month as the
    pages show them; named: a cash flow row's name. {"from", "to", "months", "values", "rows": {(section, row): amount}, "flags"}."""
    known, sums, bal = b["months"], b["cashflow"].get("sums") or {}, b["balance"]
    wanted = span(lo, hi)
    sel = [m for m in wanted if m in set(known)]
    if not sel:
        return {"from": lo, "to": hi, "months": 0, "values": {}, "rows": {}, "flags": ["no figures for this period (known %s to %s)" % (known[0], known[-1])]}
    tot = lambda f: cents(sum((sums.get(m) or {}).get(f) or 0 for m in sel))
    end, nw = sel[-1], bal.get("net_worth") or {}
    values: Dict[str, Optional[float]] = {k: tot(f) for k, f in (("income", "income"), ("expenses", "expenses"), ("surplus", "operating"), ("investing", "investing"), ("financing", "financing"),
                                                               ("interest", "Zinsen"), ("value_changes", "valuation"), ("net_worth_change", "net_worth_delta"))}
    quote = (((bal.get("equity_ratio") or {}).get("months") or {}).get(end) or {}).get("quote")
    values.update({k: v for k, v in sides(bal, end).items() if k in ("assets", "liabilities", "liquid_assets")}, net_worth=cents(nw.get(end)),
                  saving_rate=share(values["surplus"], values["income"]), equity_ratio=round(100 * quote, 1) if isinstance(quote, (int, float)) else None)
    flags = []
    if len(sel) < len(wanted):
        flags.append("figures only for %s to %s (%d of %d months)" % (sel[0], end, len(sel), len(wanted)))
    if b["actual_until"] in sel:
        flags.append("%s is not over yet" % b["actual_until"])
    if tot("unclear"):
        flags.append("%.2f not assigned to income or expenses (unclear)" % tot("unclear"))
    back = [r["name"] for r in bal.get("rows") or [] if (r.get("projected_before") or "") > end]
    if back:
        flags.append("balance not known yet at %s, the first known one is carried back: %s" % (end, ", ".join(back[:4]) + (" and %d more" % (len(back) - 4) if len(back) > 4 else "")))
    rows: Dict[Tuple[str, str], float] = {}
    for sec in b["cashflow"].get("sections") or []:
        for r in (sec.get("rows") or []) if sec["name"] in ("income", "expenses") else []:
            v = sum((r.get("amounts") or {}).get(m) or 0 for m in sel)
            key = (sec["name"], named(r))
            rows[key] = rows.get(key, 0.0) + v
    return {"from": sel[0], "to": end, "months": len(sel), "values": values, "rows": {k: cents(v) for k, v in rows.items()}, "flags": flags}


def of_property(acc: Optional[dict], year: int, sqm: float) -> dict:
    """A property's figures of a year (acc: property_years.account). "whole": a full year of it -- bought, sold or first booked
    within it, or still running, its sums are no year's."""
    none = {"from": str(year), "to": str(year), "months": 0, "values": {}, "rows": {}}
    kinds = {c["year"]: c["kind"] for c in reversed((acc or {}).get("columns") or []) if c["kind"] != "total"}
    if acc is None or year not in kinds:
        return dict(none, flags=["no figures for this year" + (" (known: %d to %d)" % (min(kinds), max(kinds)) if kinds else "")])
    part = lambda y: "p" if kinds.get(y) == "plan" else "a"
    rows = {r["key"]: r for r in acc["rows"] if not r.get("sub")}
    at = lambda k, y=year: rows[k][part(y)].get(str(y), None if k == "roe" else 0.0) if k in rows and y in kinds else None if k in ("roe",) else 0.0
    v: Dict[str, Optional[float]] = {k: at(k) for k, _ in PROPERTY if k in rows}
    flags, planned = [], kinds[year] == "plan"
    hints = {h["kind"]: h for h in acc.get("hints") or []}
    if planned:
        flags.append("planned by the calculation, not booked")
    else:
        if "shared" in hints or "no_category" in hints:   # (its rent and costs cannot be told apart: unknown, never nothing)
            v.update({k: None for k in ("rent", "costs", "interest", "depreciation", "result", "tax", "result_after_tax", "cashflow", "repayment") if not v.get(k) or "shared" in hints})
            flags.append("its bookings are not known: " + ("shares its category with another property" if "shared" in hints else "no category linked"))
        if "loans" in hints:
            v.update({k: None for k in ("debt", "equity", "repayment")})          # (what is owed there is not known: never "no debt")
            flags.append("a loan of the calculation has no linked account: debt, equity and repayment are not known, interest may be missing")
        if "other_area" in hints:
            flags.append("part of it is booked in another area and not in here (%.2f)" % hints["other_area"]["amount"])
        if "foreign" in hints:
            flags.append("accounts in another currency are not in it")
    running = kinds[year] == "todate"
    first = str((hints.get("since") or {}).get("month") or "")
    came, went = bool(at("value")) and not at("value", year - 1), bool(at("value", year - 1)) and not at("value")
    # (its worth says it too, where the price has no category; the first year there is may have begun within it: no measure either)
    partly = [w for w, yes in (("bought", bool(at("purchase")) and not at("value", year - 1)), ("sold", bool(at("sale")) or went)) if yes]
    if not partly and not planned and (came or year == min(kinds) or first[:4] == str(year) and first[5:] > "01"):
        partly = ["the first with figures, perhaps not a full one"]
    if running:
        flags.append("the running year, booked to date (%s)" % acc["today"])
    if partly:
        flags.append("the year it was " + " and ".join(partly) if partly[0] in ("bought", "sold") else "the year is " + partly[0])
    whole = not running and not partly
    if whole and sqm > 0:
        v.update({k + "_per_sqm_month": None if v.get(k) is None else cents(v[k] / sqm / 12) for k in ("rent", "costs")})
    rent, costs, worth, debt, roe = v.get("rent"), v.get("costs"), v.get("value"), v.get("debt"), at("roe")
    v.update(costs_of_rent=share(None if costs is None else -costs, rent), debt_of_value=share(None if debt is None else -debt, worth),
             rent_of_value=share(rent, worth) if whole else None, return_on_equity=None if roe is None or not whole else round(100 * roe, 1))
    return {"from": str(year), "to": str(year), "months": 12 if whole else 0, "values": v, "rows": {}, "flags": flags, "whole": whole,
            "until": acc["today"] if running and not partly else "", "net": bool(acc.get("net")) or planned}


def of_company(f: Optional[dict], asked: str) -> dict:
    """A company's figures from its books (accounting.figures_view)."""
    if not f:
        return {"from": "", "to": asked, "months": 0, "values": {}, "rows": {}, "flags": ["no bookkeeping file says anything about this period"]}
    v: Dict[str, Optional[float]] = {k: x["v"] if x else None for k, x in f["flows"].items()}
    v.update({k: x["v"] for k, x in f["stocks"].items()}, **{k: x[0] for k, x in f["shares"].items()}, result_margin=share(v.get("result"), v.get("revenue")), net_debt_to_ebitda=f["times"])
    files = f["files"].values()
    flags = [t for t, yes in (("some figures are put together from trial balances and income statements", any(x and x["mixed"] for x in f["flows"].values())),
                              ("the start of its business year is assumed", f["assumed"]),
                              ("lines not counted yet or accounts without an item in its files", any(x["open"] or x["loose"] for x in files)),
                              ("debit and credit of a file differ", any(x["off"] for x in files)),
                              ("no balance sheet of this month", not f["stocks"])) if yes]
    return {"from": f["from"], "to": f["to"], "months": len(span(f["from"], f["to"])), "values": v, "rows": {}, "flags": flags}


# -- the table ----------------------------------------------------------------------------------------------------------------
def percent(kind: str, now: Optional[float], base: Optional[float]) -> Optional[float]:
    """How much more or less: of a cost or a debt by its size (+14: more spent), else against a base above nothing -- against
    a loss, from a gain to a loss or against next to nothing a percentage says nothing: None."""
    if now is None or base is None or abs(base) < 1 or kind in ("ratio", "times"):
        return None
    if kind in ("cost", "debt"):
        return round((abs(now) - abs(base)) / abs(base) * 100, 1) + 0.0 if now <= 0 and base < 0 else None
    return round((now - base) / base * 100, 1) + 0.0 if base > 0 and now >= 0 else None


def row(name: str, kind: str, values: List[Optional[float]], months: List[int], alike: List[bool]) -> dict:
    """One figure: its values, and each one's difference to the first -- of the average month where the periods differ in
    length. alike: whether a column's sums can be held against the first one's at all."""
    out: Dict[str, Any] = {"figure": name, "values": values}
    by = values
    if kind in PER_TIME and len({m for m in months if m}) > 1:
        out["per_month"] = by = [None if v is None or not m else cents(v / m) for v, m in zip(values, months)]
    timed = kind in PER_TIME
    diff = [None if i == 0 or v is None or by[0] is None or timed and not alike[i] else v - by[0] for i, v in enumerate(by)]
    out["change"] = [None if d is None else (round(d, 1) + 0.0 if kind in ("ratio", "times") else cents(d)) for d in diff]
    if kind not in ("ratio", "times"):
        out["percent"] = [None if d is None else percent(kind if kind != "sqm" or (by[0] or 0) > 0 else "cost", v, by[0]) for v, d in zip(by, diff)]
    return out


def table(columns: List[dict], figures: Tuple[Tuple[str, str], ...], most_rows: int = 0) -> dict:
    """The columns side by side: {"columns", "rows"[, "positions"]} -- figures nobody has are left out. most_rows: the lines of
    income and expenses too, the ones furthest apart first ("more_positions": how many are left out)."""
    months = [c["months"] for c in columns]
    whole = [c.get("whole", True) and bool(c["values"]) for c in columns]
    until = [c.get("until") or "" for c in columns]
    # (years not over of one and the same year, booked to the same day, compare with each other -- never with a full one)
    alike = [i == 0 or (whole[i] and whole[0]) or bool(until[0]) and until[i] == until[0] and columns[i]["from"] == columns[0]["from"] for i in range(len(columns))]
    rows = []
    for name, kind in figures:
        values = [c["values"].get(name) for c in columns]
        if any(v is not None for v in values) and (any(values) or kind in ("ratio", "times")):
            rows.append(row(name, kind, values, months, alike))
    out: Dict[str, Any] = {"columns": [dict({"name": c["name"], "from": c["from"], "to": c["to"]}, **({"months": c["months"]} if len(c["from"]) == 7 else {}), **(c.get("about") or {}),
                                            **({"incomplete": c["flags"]} if c["flags"] else {})) for c in columns], "rows": rows}
    if most_rows:
        lines = []
        for sec, name in dict.fromkeys(k for c in columns for k in c["rows"]):
            values = [c["rows"].get((sec, name), 0.0) if c["values"] else None for c in columns]
            if any(values):
                lines.append(dict(row(name, "cost" if sec == "expenses" else "flow", values, months, alike), section=sec))
        lines.sort(key=lambda r: -max([abs(x) for x in r["change"] if x is not None] or [0.0]))
        out["positions"] = lines[:most_rows]
        if len(lines) > most_rows:
            out["more_positions"] = len(lines) - most_rows
    return out
