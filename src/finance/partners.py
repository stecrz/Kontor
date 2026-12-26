"""A partnership's partners and what falls to each: their shares as kept at the area (Konten & Regeln -> Bereiche), also through a
year in which they changed.

areas[].partners is the list of today, areas[].partners_before the lists before it, each with the last day it held ("until"):
[{"until": "2026-06-30", "partners": [{name, share_percent, tax_rate_percent, me?}]}]. A partnership that lets property pays no
income tax: its result is its partners', each by the share held when the money came in or went out (income and expenses count when
they are paid, § 11 EStG; who was no partner then has no part in them -- BFH IX S 5/83). So a year with a change is split at it:

  * a payment to the day it was booked (one counted in another year than it was paid: at that year's edge);
  * AfA by the months it is for, a month with a change by its days;
  * what has no day (upkeep spread over years, the owners' association's reserve, AfA you entered) evenly over the year.

The spans' parts add up to the year's result to the cent, and so do the partners' parts of each. Another split needs an
agreement of all partners before the year begins (BFH IX R 35/17) -- not counted here, the page names it."""
import calendar
from datetime import date, timedelta
from fractions import Fraction
from typing import Any, Dict, Iterable, List, Optional, Tuple

from model import cents, part

TOLERANCE = 0.05          # the shares make up the whole: 100 % as far as two digits hold it (3 x 33.33)
BEFORE_MAX = 30           # earlier lists kept
RATE = 42.0               # the tax rate (%) a property's account and calculation take where a partner has none (realestate.gesellschafter)


def day(v: Any) -> Optional[date]:
    """A date as stored ("2026-06-30"), else none."""
    try:
        d = date.fromisoformat(v) if isinstance(v, str) and len(v) == 10 else None
    except ValueError:
        return None
    return d if d and 1900 <= d.year <= 2200 else None


def valid(lst: Any) -> List[dict]:
    """The partners of a list that have a share."""
    return [x for x in lst if isinstance(x, dict) and isinstance(x.get("share_percent"), (int, float)) and not isinstance(x["share_percent"], bool)
            and 0 < x["share_percent"] <= 100] if isinstance(lst, list) else []


def shares(amount: float, partners: List[dict]) -> List[dict]:
    """An amount among the partners by their shares, to the cent -- where the shares make up the whole, the parts do too (the
    rest of the rounding to the largest). partners: [{name, share_percent}]."""
    total = sum(Fraction(str(x["share_percent"])) for x in partners)
    whole = bool(partners) and abs(total - 100) <= Fraction(str(TOLERANCE))
    out = [{"name": str(x.get("name") or ""), "percent": float(x["share_percent"]),
            "amount": part(amount, x["share_percent"], float(total) if whole else 100)} for x in partners]
    if whole:
        top = max(range(len(out)), key=lambda i: out[i]["percent"])
        out[top]["amount"] = cents(out[top]["amount"] + amount - sum(x["amount"] for x in out))
    return out


def _same(a: List[dict], b: List[dict]) -> bool:
    key = lambda lst: [(str(x.get("name") or "").strip().casefold(), x["share_percent"], x.get("me") is True) for x in lst]
    return key(a) == key(b)


def _lists(area: Optional[dict]) -> Tuple[List[Tuple[date, List[dict]]], List[dict]]:
    """An area's former lists with their last day, oldest first (one that names nobody says nothing: left out), and today's --
    you are you in each: a partner marked as you in one list is so in every list that marks nobody but has the name."""
    area = area or {}
    kept = area.get("partners_before") if isinstance(area.get("partners_before"), list) else []
    before = sorted(((day(x.get("until")), valid(x.get("partners"))) for x in kept if isinstance(x, dict) and day(x.get("until")) and valid(x.get("partners"))), key=lambda x: x[0])
    now = valid(area.get("partners"))
    name = lambda x: str(x.get("name") or "").strip().casefold()
    me = {name(x) for lst in [now] + [p for _, p in before] for x in lst if x.get("me") is True} - {""}

    def told(lst: List[dict]) -> List[dict]:
        same = [i for i, x in enumerate(lst) if name(x) in me]
        if len(same) != 1 or any(x.get("me") is True for x in lst):
            return lst
        return [dict(x, me=True) if i == same[0] else x for i, x in enumerate(lst)]
    return [(d, told(lst)) for d, lst in before], told(now)


def spans(area: Optional[dict], year: int, span: Optional[Tuple[date, date]] = None) -> List[dict]:
    """The parts of a year with the partners of each: [{"from", "until", "partners"}] -- one, where nothing changed in it. span: a
    business year that is not the calendar year, its first and last day."""
    before, now = _lists(area)
    out: List[dict] = []
    start, end = span or (date(year, 1, 1), date(year, 12, 31))
    for until, lst in before + [(date.max, now)]:
        if until < start:
            continue
        last = min(until, end)
        if out and _same(out[-1]["partners"], lst):
            out[-1]["until"], out[-1]["partners"] = last, lst           # (only a tax rate changed: the later one counts for the year)
        else:
            out.append({"from": start, "until": last, "partners": lst})
        start = last + timedelta(days=1)
        if start > end:
            break
    return out


def months(span: dict, year: int, first: int = 1, last: int = 12) -> Fraction:
    """The part of the months first..last of a year that lies in a span; a month with a change by its days."""
    got = Fraction(0)
    for m in range(first, last + 1):
        n = calendar.monthrange(year, m)[1]
        a, b = max(span["from"], date(year, m, 1)), min(span["until"], date(year, m, n))
        if a <= b:
            got += Fraction((b - a).days + 1, n)
    return got / (last - first + 1)


def _c(x: float) -> int:
    return round(cents(x) * 100)


def _half(q: Fraction) -> int:
    """Rounded, half away from zero (as in commerce)."""
    n = int(abs(q) + Fraction(1, 2))
    return -n if q < 0 else n


def split(total: float, sp: List[dict], year: int, dated: Optional[Dict[date, float]] = None,
          windows: Iterable[Tuple[int, int, float]] = ()) -> List[float]:
    """A year's amount among its spans, to the cent: dated -- what was booked on which day, windows -- (first month, last month,
    amount) spread over those months; what is left of the total evenly over the year. The last span takes the rounding."""
    if len(sp) < 2:
        return [cents(total)] * len(sp)
    whole, got = _c(total), [Fraction(0)] * len(sp)
    rest = Fraction(whole)
    for d, amount in (dated or {}).items():
        d = min(max(d, sp[0]["from"]), sp[-1]["until"])
        i = next(k for k, s in enumerate(sp) if d <= s["until"])
        got[i] += _c(amount); rest -= _c(amount)
    for first, last, amount in windows:
        for i, s in enumerate(sp):
            got[i] += _c(amount) * months(s, year, first, last)
        rest -= _c(amount)
    out = [_half(g + rest * months(s, year)) for g, s in zip(got[:-1], sp)]
    return [x / 100 for x in out + [whole - sum(out)]]


def by_days(total: float, sp: List[dict], until: Optional[date] = None) -> List[float]:
    """An amount earned evenly from the first day of the spans to a day (else the last), among them, to the cent; the last span with a
    part takes the rounding."""
    end = min(until or sp[-1]["until"], sp[-1]["until"])
    days = [max((min(s["until"], end) - s["from"]).days + 1, 0) for s in sp]
    if not sum(days):
        return [cents(total)] + [0.0] * (len(sp) - 1)
    out = [_half(Fraction(_c(total) * n, sum(days))) for n in days]
    top = max(i for i, n in enumerate(days) if n)
    out[top] += _c(total) - sum(out)
    return [x / 100 for x in out]


def of_year(sp: List[dict], amounts: List[float]) -> List[dict]:
    """Each partner's part of a year from its spans' amounts, in the order of the last list: [{"name", "me", "rate" (the latest
    given), "percent" (None: it changed in the year), "steps": [{"from", "until", "percent", "amount"}], "amount"}] -- a partner
    is the same by name (or as "me") in every span."""
    rows: Dict[tuple, dict] = {}
    for s, amount in zip(sp, amounts):
        seen: Dict[tuple, int] = {}
        for i, (g, x) in enumerate(zip(s["partners"], shares(amount, s["partners"]))):
            me = g.get("me") is True
            k: tuple = ("", "me") if me else (x["name"].strip().casefold(),)
            seen[k] = seen.get(k, 0) + 1
            r = rows.setdefault(k + (seen[k],), {"steps": [], "amount": 0.0, "rate": None})
            rate = g.get("tax_rate_percent")
            r.update(name=x["name"], me=me, amount=cents(r["amount"] + x["amount"]),
                     rate=float(rate) if isinstance(rate, (int, float)) and not isinstance(rate, bool) else r["rate"], at=(-s["from"].toordinal(), i))
            step = {"from": s["from"].isoformat(), "until": s["until"].isoformat(), "percent": x["percent"], "amount": x["amount"]}
            was = r["steps"][-1] if r["steps"] else None
            if was and was["percent"] == step["percent"] and day(was["until"]) + timedelta(days=1) == s["from"]:     # (only others changed)
                was.update(until=step["until"], amount=cents(was["amount"] + step["amount"]))
            else:
                r["steps"].append(step)
    out = sorted(rows.values(), key=lambda r: r["at"])           # (as listed last; who left after them)
    for r in out:
        r.pop("at")
        x = r["steps"][0]
        r["percent"] = x["percent"] if (x["from"], x["until"]) == (sp[0]["from"].isoformat(), sp[-1]["until"].isoformat()) else None
    return out


def of_objects(sp: List[dict], objects: Iterable[dict]) -> List[dict]:
    """Each partner's part of what a year's objects brought (tax.build_tax: "result", in a year with a change "split", one amount
    per span) -- none where no partner is named, or the figures are older than the shares."""
    objects = list(objects)
    per = [o["split"] if len(sp) > 1 else [o["result"]] for o in objects if len(sp) == 1 or len(o.get("split") or []) == len(sp)]
    if not any(s["partners"] for s in sp) or not per or len(per) != len(objects):
        return []
    return of_year(sp, [cents(sum(x[i] for x in per)) for i in range(len(sp))])


def others(area: Optional[dict], sp: List[dict], obj: dict) -> List[dict]:
    """What a year's object (as of_objects) brought each partner, where they were not today's all year, their shares or tax rates
    others: [{"name", "me", "rate" (as given, None: none), "amount"}] -- none where the year is as today, or not all of the result
    is someone's (a time that names nobody, shares that make up no whole)."""
    key = lambda lst: [(str(x.get("name") or "").strip().casefold(), x["share_percent"], RATE if x.get("tax_rate_percent") is None else x["tax_rate_percent"], x.get("me") is True) for x in lst]
    if len(sp) == 1 and key(sp[0]["partners"]) == key(_lists(area)[1]):
        return []
    out = [{k: x[k] for k in ("name", "me", "rate", "amount")} for x in of_objects(sp, [obj])]
    return out if _c(sum(x["amount"] for x in out)) == _c(obj["result"]) else []


def marked(area: Optional[dict]) -> bool:
    """Is one partner of the area marked as you, today or before?"""
    before, now = _lists(area)
    return any(g.get("me") is True for lst in [now] + [p for _, p in before] for g in lst)


def yours(sp: List[dict], amounts: Optional[List[float]] = None) -> dict:
    """The row that is you in a year (of_year) -- none: you were no partner then (0 %)."""
    got = next((x for x in of_year(sp, amounts or [0.0] * len(sp)) if x["me"]), None)
    return got or {"name": "", "me": True, "rate": None, "percent": 0.0, "steps": [], "amount": 0.0}
