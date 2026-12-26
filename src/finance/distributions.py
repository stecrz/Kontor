"""What a partnership that only lets property can pay its partners for their tax (Steuer → Ausschüttung): pure calculation, no
data of its own -- the service gathers it (service.distribution).

The partnership pays no income tax itself; each partner taxes the own part of its result, also where the money went into the
repayment of its loans. So a proposal per year:

  * tax: each one's part of the result (partners.of_objects) x the rate set for the partner at the area -- an assumption, named
    as one; no rate: unknown, and so is the proposal; a loss: none;
  * at least each partner's tax, in proportion to the shares (of a year in which they changed: weighted by the days) -- the one
    with the highest tax per share sets the level --, less what each already took out for the year;
  * never more than what is there: the cash accounts less the rates, VAT, events and the reserve of the next months. A loan's rate
    is the one paid lately in its own rhythm (rhythm) -- the planning's average of twelve months would count a new loan's too low --,
    unless a rate is planned: by a property's calculation, or entered. Where the money is not enough, all get up to the same
    level per share, and each one's missing tax is named.

A corporation pays its own tax; its owners get profit (payout): at most the net retained profit of the annual accounts -- typed in,
Kontor does not keep them (§ 29 GmbHG) -- and at most the money there; it withholds 25 % and the solidarity surcharge for them.

A trading partnership (GmbH & Co. KG, KG, OHG) or sole trader pays trade tax itself, its partners the income tax (business): the
profit of the year before trade tax -- out of its bookkeeping, or typed in --, the trade tax on it (trade_tax) and each partner's tax
less what of the trade tax is set off against it (§ 35 EStG); the rest as for a partnership that lets property.

Nothing here pays or books."""
import re
from calendar import monthrange
from collections import defaultdict
from datetime import date, timedelta
from fractions import Fraction
from functools import lru_cache
from statistics import median_low, multimode
from typing import Any, Dict, Iterable, List, Optional, Tuple

from model import cents, part
from partners import shares
from report import fold_text

MONTHS = 3                 # the next months whose obligations are kept back (tax.distribution, 1 to 12)
MONTHS_MAX = 12
WITHHELD = 25              # % of a corporation's distribution it withholds for the owner (§ 43a EStG), the surcharge on it (§ 4 SolZG)
SURCHARGE = Fraction(11, 2)
ALLOWANCE = 2450000        # trade tax: the allowance of partnerships and sole traders, in cents (§ 11 Abs. 1 S. 3 Nr. 1 GewStG)
BASE_RATE = Fraction(35, 1000)            # ... the base of it (§ 11 Abs. 2 GewStG)
SET_OFF = 4                # ... at most four times the base is set off against the income tax (§ 35 Abs. 1 EStG)
MULTIPLIER_MAX = 1000      # % a municipality can ask for (the highest there are: 900)
# a corporation as partner: its legal form is part of its name by law (§ 4 GmbHG, § 4 AktG); "GmbH & Co. KG" is a partnership
# -- where a name holds several, the last one is its own (Muster GmbH KG, Muster & Co. GmbH); "GmbH & Co" without more is a partnership
_FORM = re.compile(r"(?<!\w)(?:((?i:g?gmbh|mbh|kgaa)|UG|AG|SE|eG|e\. ?G\.)|(?i:ohg|e?gbr|partg(?:mbb)?|kg)|&\s*(?i:co)\.?(?=\s*$))(?!\w)")
NOBODY = "-"               # your choice for a payment: no partner's (it counts for none)


def settings(config: dict, area: str) -> dict:
    """{"months", "reserve"} of an area (tax.distribution) -- as you set them, else the standard."""
    all_ = (config.get("tax") or {}).get("distribution")
    v = all_.get(str(area)) if isinstance(all_, dict) else None
    return dict({"months": MONTHS, "reserve": 0.0}, **(v if isinstance(v, dict) else {}))


def clean(raw: Any) -> dict:
    """tax.distribution as Kontor keeps it: {area: {"months": 1-12, "reserve": amount}} -- anything else is dropped."""
    out = {}
    for area, v in raw.items() if isinstance(raw, dict) else ():
        got: dict = {}
        if isinstance(v, dict):
            m, r = v.get("months"), v.get("reserve")
            if isinstance(m, int) and not isinstance(m, bool) and 1 <= m <= MONTHS_MAX:
                got["months"] = m
            if isinstance(r, (int, float)) and not isinstance(r, bool) and 0 <= r <= 1e9:
                got["reserve"] = round(float(r), 2)
        if got:
            out[str(area)[:80]] = got
    return out


def clean_profit(raw: Any) -> dict:
    """tax.profit as Kontor keeps it: {area: {"2025": {"profit": net retained profit, "paid": of it paid out already}}} -- of the
    annual accounts, a loss below 0; anything else is dropped."""
    out: dict = {}
    num = lambda v, low: isinstance(v, (int, float)) and not isinstance(v, bool) and low <= v <= 1e12
    for area, ys in raw.items() if isinstance(raw, dict) else ():
        for y, v in ys.items() if isinstance(ys, dict) else ():
            if re.fullmatch(r"(19|20|21)[0-9]{2}", str(y)) and isinstance(v, dict):
                got = {k: round(float(v[k]), 2) for k, low in (("profit", -1e12), ("paid", 0)) if num(v.get(k), low)}
                if got:
                    out.setdefault(str(area)[:80], {})[str(y)] = got
    return out


def payout(profit: Optional[float], paid: float, share: Optional[float], available: Optional[float]) -> dict:
    """What a corporation can pay out of a year's profit: "gross" -- the net retained profit less what was paid out of it, at most
    the money there, never below 0 --, and a row for you (share: yours, 0 to 1) and one for the others: gross, the tax withheld
    (25 %, to the cent) and the surcharge on it (5.5 %, fractions of a cent left out: § 4 SolZG), net. None: unknown."""
    c = lambda x: round(x * 100)
    out: dict = {"open": None if profit is None else max(c(profit) - c(paid), 0) / 100, "gross": None, "rows": [], "short": False}
    if profit is None or available is None:
        return out
    free, there = max(c(profit) - c(paid), 0), max(c(available), 0)
    gross = min(free, there)
    you = None if share is None else int(Fraction(str(share)) * gross + Fraction(1, 2))
    parts = [("all", gross)] if you is None else [("you", you), ("others", gross - you)]
    for who, g in parts:
        tax = int(Fraction(g * WITHHELD, 100) + Fraction(1, 2))
        extra = int(tax * SURCHARGE / 100)
        if who != "others" or share < 1:
            out["rows"].append({"who": who, "gross": g / 100, "tax": tax / 100, "surcharge": extra / 100, "net": (g - tax - extra) / 100})
    out.update(gross=gross / 100, short=there < free)
    return out


def clean_trade(raw: Any) -> dict:
    """tax.trade as Kontor keeps it: {area: {"2025": {"profit": the year's profit for tax before trade tax, "multiplier": the
    municipality's rate in % (0: no trade tax, a liberal profession), "base": the assessed base}}} -- anything else is dropped."""
    out: dict = {}
    num = lambda v, low, high: isinstance(v, (int, float)) and not isinstance(v, bool) and low <= v <= high
    for area, ys in raw.items() if isinstance(raw, dict) else ():
        for y, v in ys.items() if isinstance(ys, dict) else ():
            if re.fullmatch(r"(19|20|21)[0-9]{2}", str(y)) and isinstance(v, dict):
                got = {k: round(float(v[k]), 2) for k, low, high in (("profit", -1e12, 1e12), ("multiplier", 0, MULTIPLIER_MAX), ("base", 0, 1e10)) if num(v.get(k), low, high)}
                if got:
                    out.setdefault(str(area)[:80], {})[str(y)] = got
    return out


def trade_tax(profit: Optional[float], multiplier: Optional[float], base: Optional[float] = None) -> Tuple[Optional[float], Optional[float]]:
    """(base, trade tax) of a year's profit before trade tax, of a partnership or a sole trader: the profit down to full 100 euros,
    less the allowance, x 3.5 %, down to full euros (GewStR R 14.1), x the municipality's multiplier. base: as assessed (what is
    added and taken off for trade tax is in it, Kontor does not know that), it goes before. A multiplier of 0: no trade tax. None: unknown."""
    if multiplier == 0:
        return 0.0, 0.0
    if base is None:
        if profit is None:
            return None, None
        over = round(profit * 100) // 10000 * 10000 - ALLOWANCE
        base = float(int(over * BASE_RATE / 100)) if over > 0 else 0.0
    return base, 0.0 if base == 0 else None if multiplier is None else part(base, multiplier, 100)


def corporate(name: str) -> bool:
    """Whether a partner is a corporation, by the legal form in its name: it has no income tax to set trade tax off against."""
    forms = [m.group(1) for m in _FORM.finditer(re.sub(r"\([^()]*\)", " ", name or ""))]          # ("(vormals ... KG)" is not its form)
    return bool(forms and forms[-1])


def set_off(people: List[dict], last: List[dict], base: Optional[float], tax: Optional[float]) -> None:
    """Writes each partner's tax into people (partners.of_year): "gross" on the own part of the profit, "credit" -- the part of the
    trade tax set off against it: four times the own part of the base, at most the own part of the trade tax and the tax itself
    (§ 35 EStG) --, "due" the rest. The parts go by the shares of the partners at the year's end (last): who left before has none
    (BFH IV R 5/14); a corporation has none. None: unknown (no rate, or the trade tax is not known)."""
    mine = lambda v: {(str(g.get("name") or "").strip().casefold(), g.get("me") is True): x["amount"] for g, x in zip(last, shares(v, last))} if v is not None else None
    bases, taxes = mine(base), mine(tax)
    for p in people:
        k = (p["name"].strip().casefold(), p["me"])
        gross = tax_on(p["amount"], p["rate"])
        if gross is None:
            credit = None
        elif gross == 0 or corporate(p["name"]):
            credit = 0.0
        elif bases is None or taxes is None:
            credit = None
        else:
            credit = max(min(round(SET_OFF * bases.get(k, 0.0), 2), taxes.get(k, 0.0), gross), 0.0)
        p.update(gross=gross, credit=credit, due=None if gross is None or credit is None else cents(gross - credit))


def tax_on(amount: float, rate: Optional[float]) -> Optional[float]:
    """The tax on a partner's part of the result, to the cent -- a loss: none, without a rate: unknown."""
    if amount <= 0:
        return 0.0
    return None if rate is None else part(amount, rate, 100)


def weight(p: dict, year: int, today: Optional[date] = None, span: Optional[Tuple[date, date]] = None) -> Fraction:
    """A partner's share of a year (partners.of_year), weighted by the days it was held -- of a year still running those so far, as
    its result goes. span: a business year that is not the calendar year, its first and last day."""
    first, last = span or (date(year, 1, 1), date(year, 12, 31))
    end = today if today is not None and first <= today < last else last
    held = lambda s, end: max((min(date.fromisoformat(s["until"]), end) - date.fromisoformat(s["from"])).days + 1, 0)
    got = sum((Fraction(str(s["percent"])) * held(s, end) for s in p["steps"]), Fraction(0)) / ((end - first).days + 1)
    return got or sum((Fraction(str(s["percent"])) * held(s, last) for s in p["steps"]), Fraction(0)) / ((last - first).days + 1)


def propose(taxes: List[int], weights: List[Fraction], taken: List[int], available: int) -> dict:
    """In cents: {"even": per partner what all taxes need in proportion to the shares, "payout": of it, less what was taken, as far
    as the money goes, "gap": tax per partner that neither what was taken nor the payout covers, "short"}. weights > 0. The
    payouts never add up to more than what is available."""
    level = max((Fraction(t) / w for t, w in zip(taxes, weights)), default=Fraction(0))
    even = [int(level * w + Fraction(1, 2)) for w in weights]
    full = [max(v - e, 0) for v, e in zip(even, taken)]
    pay, there = full, max(available, 0)
    if sum(full) > there:
        # up to which level the money goes: those who took out less so far come first, till all stand level per share
        order = sorted(range(len(full)), key=lambda i: Fraction(taken[i]) / weights[i])
        reached = Fraction(0)
        for n in range(1, len(order) + 1):
            in_ = order[:n]
            reached = Fraction(there + sum(taken[i] for i in in_)) / sum(weights[i] for i in in_)
            if n == len(order) or reached <= Fraction(taken[order[n]]) / weights[order[n]]:
                break
        exact = [max(reached * w - e, Fraction(0)) for w, e in zip(weights, taken)]
        pay = [min(int(x), f) for x, f in zip(exact, full)]
        left = there - sum(pay)
        for i in sorted(range(len(pay)), key=lambda i: (int(exact[i]) - exact[i], i)):          # (the rest of the cents: the largest fraction first)
            if left > 0 and exact[i] > 0 and pay[i] < full[i]:
                pay[i] += 1; left -= 1
    return {"even": even, "payout": pay, "gap": [max(t - e - p, 0) for t, e, p in zip(taxes, taken, pay)], "short": sum(full) > there}


def words(text: str) -> set:
    return {w for w in re.split(r"[^a-z0-9]+", fold_text(text)) if len(w) > 1}


def learn(payments: Iterable[dict], choices: Dict[str, str]) -> Dict[Tuple[str, str], str]:
    """Whose the payments you gave a partner are, of every year: (receiving account, "") and (receiving account, name) -> the
    partner; one given to two: none."""
    seen: Dict[Tuple[str, str], set] = defaultdict(set)
    for x in payments:
        c = choices.get(str(x["id"]))
        if c and c != NOBODY and x["iban"]:
            seen[x["iban"], ""].add(c)
            seen[x["iban"], fold_text(x["name"])].add(c)
    return {k: next(iter(v)) for k, v in seen.items() if len(v) == 1}


def assign(payments: List[dict], people: List[dict], choices: Dict[str, str], learned: Dict[Tuple[str, str], str]) -> None:
    """Whose withdrawal each payment is, written into it: "partner" (a name, None: nobody's yet) and "by" -- "own" your choice,
    "iban" the same receiving account as one you chose (learn; one that names another partner only if the name was the same too),
    "name" the partner's whole name in the recipient, the category or the capital account, "account" it went to an account of
    yours and names no other partner; never a guess between two. payments: [{"id", "iban", "mine", "name", "category", "capital"}]."""
    names = {p["name"] for p in people}
    me = next((p["name"] for p in people if p["me"]), None)
    for x in payments:
        c = choices.get(str(x["id"]))
        if c == NOBODY or c in names:
            x.update(partner=None if c == NOBODY else c, by="own")
            continue
        text = words("%s %s %s" % (x["name"], x["category"], x.get("capital") or ""))
        hit = [n for n in names if words(n) and words(n) <= text]
        known = learned.get((x["iban"], fold_text(x["name"]))) or (learned.get((x["iban"], "")) if len(hit) != 1 else None)
        if known in names:
            x.update(partner=known, by="iban")
        elif len(hit) == 1:
            x.update(partner=hit[0], by="name")
        elif x["mine"] and me and not hit:
            x.update(partner=me, by="account")
        else:
            x.update(partner=None, by="")


def sent_back(payments: List[dict], receipts: List[dict]) -> Tuple[List[dict], List[dict]]:
    """Without the withdrawals that came back: the same amount from the same side within a month (a transfer returned) -- neither
    a withdrawal nor a contribution. Both lists as {"date", "amount", "iban", "name"}."""
    left, back = list(payments), []
    for r in sorted(receipts, key=lambda x: x["date"]):
        d = date.fromisoformat(r["date"])
        same = [p for p in left if abs(p["amount"] + r["amount"]) < 0.005 and 0 <= (d - date.fromisoformat(p["date"])).days <= 31
                and ((p["iban"] and p["iban"] == r["iban"]) or (words(p["name"]) and words(p["name"]) == words(r["name"])))]
        if same:
            left.remove(max(same, key=lambda p: p["date"]))
        else:
            back.append(r)
    return left, back


def year_named(text: str, booked: int) -> int:
    """The year a withdrawal is for: the one its text names (one alone, at most five before the booking -- a tax bill comes late),
    else the one it was booked in."""
    got = {int(y) for y in re.findall(r"(?<!\d)(20\d\d)(?!\d)", text or "")}
    y = got.pop() if len(got) == 1 else booked
    return y if booked - 5 <= y <= booked + 1 else booked


def result(year: int, people: List[dict], payments: Optional[Iterable[dict]], available: Optional[float], today: Optional[date] = None,
           span: Optional[Tuple[date, date]] = None) -> dict:
    """What falls to each partner of a year, the tax on it, what each took out and what is proposed -- people: as
    partners.of_year has them, payments: the year's (assign), None: not known, available: None if unknown. A figure that cannot
    be told is None: the tax of a partner without a rate, and with it every proposal. A partner whose tax is worked out already
    (set_off) brings it as "due"."""
    c = lambda x: round(x * 100)
    taken: Dict[str, int] = defaultdict(int)
    left = 0
    for x in payments or ():
        if x["partner"]:
            taken[x["partner"]] += c(-x["amount"])
        elif x["by"] != "own":
            left += c(-x["amount"])
    first = {p["name"]: i for i, p in reversed(list(enumerate(people)))}          # (two of one name -- the settings refuse it --: counted once)
    took = [taken[p["name"]] if first[p["name"]] == i else 0 for i, p in enumerate(people)]
    known = payments is not None
    rows = [dict(p, tax=p["due"] if "due" in p else tax_on(p["amount"], p["rate"]), taken=t / 100 if known else None, even=None, payout=None, gap=None) for p, t in zip(people, took)]
    out = {"partners": rows, "unassigned": left / 100, "tax": None, "taken": sum(took) / 100 if known else None, "payout": None, "gap": None,
           "short": False, "uneven": False}
    if not rows or any(r["tax"] is None for r in rows):
        return out
    taxes = [c(r["tax"]) for r in rows]
    out["tax"] = sum(taxes) / 100
    if available is None or not known:
        return out
    got = propose(taxes, [weight(p, year, today, span) for p in people], took, c(available))
    for r, even, pay, gap in zip(rows, got["even"], got["payout"], got["gap"]):
        r.update(even=even / 100, payout=pay / 100, gap=gap / 100)
    out.update(payout=sum(got["payout"]) / 100, gap=sum(got["gap"]) / 100, short=got["short"],
               uneven=sum(got["gap"]) > 0 and sum(max(t - e, 0) for t, e in zip(taxes, took)) <= c(available))
    return out


GRACE = 20           # days after its day a payment may still be missing; then its rhythm has ended
LATELY = 100         # days a single payment is named
YEAR = 366 + GRACE   # ... of a loan still owed: it may be paid once a year


def _on(month: int, day: int) -> date:
    """The day of a month (year x 12 + month - 1), in a shorter one its last."""
    y, m = divmod(month, 12)
    return date(y, m + 1, min(day, monthrange(y, m + 1)[1]))


def _off(booked: date, due: date) -> float:
    """How badly a booking fits a day it would be due: not at all on the next working day (as banks do), a little on that day itself
    at a weekend or on the working day before, else by the days between -- early ones count more than late ones (a holiday)."""
    after, before = due, due
    while after.weekday() > 4:
        after += timedelta(days=1)
    while before.weekday() > 4:
        before -= timedelta(days=1)
    n = (booked - after).days
    return 0.0 if n == 0 else 0.25 if booked == due else 0.5 if booked == before else 1.0 + (n if n > 0 else -3 * n)


@lru_cache(maxsize=4096)
def _fits(booked: date) -> Tuple[Tuple[float, int], ...]:
    """For a payment due on the 31st, the 30th ... the 1st: how badly the day it was booked fits, and the month it is for."""
    k = booked.year * 12 + booked.month - 1
    return tuple(min((_off(booked, _on(m, day)), m) for m in (k - 1, k, k + 1)) for day in range(31, 0, -1))


def _due_day(at: List[date]) -> Tuple[int, List[int]]:
    """The day of the month payments booked on these days are due, and the month each is for -- what is due on the 31st can be booked
    on the 1st to 4th of the month after. The day that explains them best (_off), no month twice; of several the last: the next
    payment is due the sooner then."""
    best: Tuple[float, int, List[int]] = (1e9, 1, [])
    for day, fits in zip(range(31, 0, -1), zip(*map(_fits, at))):
        months = [m for _, m in fits]
        cost = sum(off for off, _ in fits) + 1000 * (len(months) - len(set(months)))
        if cost < best[0] - 1e-9:
            best = cost, day, months
    return best[1], best[2]


def _beat(at: List[date]) -> Optional[Tuple[int, int, int]]:
    """The months between two payments, the day of the month and the month last paid, from the days they were booked; None: only
    one, or no rhythm clear yet."""
    day, months = _due_day(at[-12:])
    gaps = [b - a for a, b in zip(months, months[1:]) if b > a][-4:]
    common = multimode(gaps)
    return (common[0], day, months[-1]) if len(common) == 1 else None


def _too_early(d: date, due: date, at: List[date], day: int, other: bool = False) -> bool:
    """Whether a payment comes too early to be the one due then: a bank's debit (four or more, none of them before its day) is never
    early but for a weekend or a holiday, one made by hand up to six days -- not one of another amount than all of them so far (three or more: other)."""
    friday = lambda x: x - timedelta(days=max(x.weekday() - 4, 0))
    bank = len(at) >= 4 and all(x >= friday(_on(m, day)) for x, m in zip(at[-12:], _due_day(at[-12:])[1]))
    return d < (friday(due) - timedelta(days=1) if bank or other else due - timedelta(days=6))


def _alike(a: float, b: float) -> bool:
    return abs(a - b) <= max(a, b) * 0.01


def _between(s: List[Tuple[date, float]], d: date, a: float) -> bool:
    """Whether the second one of a series just begun was an extra repayment: this one is as high as the first and a month, a quarter,
    half a year or a year after it, that one is not as high."""
    if len(s) != 2 or not _alike(a, s[0][1]) or _alike(s[1][1], s[0][1]):
        return False
    first = s[0][0]
    return any(abs((d - _on(first.year * 12 + first.month - 1 + n, first.day)).days) <= 4 for n in (1, 3, 6, 12))


def _tidy(s: List[Tuple[date, float]]) -> Tuple[List[Tuple[date, float]], List[Tuple[date, float]]]:
    """A series without the one payment that breaks its rhythm of a quarter, half a year or a year -- an extra repayment about as
    high, on a day that is none of the rate's --, and that one."""
    gaps = lambda x: (lambda day, months: ([b - a for a, b in zip(months, months[1:])][-4:], day))(*_due_day([d for d, _ in x[-12:]]))
    if len(s) < 4 or len(set(gaps(s)[0])) == 1:
        return s, []
    for n in range(len(s) - 1, -1, -1):
        rest, (d, _) = s[:n] + s[n + 1:], s[n]
        steps, day = gaps(rest)
        k = d.year * 12 + d.month - 1
        if len(set(steps)) == 1 and steps[0] in (3, 6, 12) and min(abs((d - _on(m, day)).days) for m in (k - 1, k, k + 1)) > 4:
            return rest, [s[n]]
    return s, []


def rhythm(payments: Iterable[Tuple[date, float]], today: date) -> Tuple[List[dict], List[Tuple[date, float]], List[Tuple[date, float]]]:
    """What a loan still takes, from the payments booked for it (the day, the amount). Told apart by their amounts and their days --
    interest every month and a repayment every quarter are two series, each with its own rhythm --: [{"each": the last one, or the
    middle one of the last three where that is higher, "step": months between two, "day": of the month, "last": the month last paid,
    "first": the first one's day}]; the single payments no rhythm is known for (an extra repayment, also one in one booking with a
    rate; the first of a new loan; the first of a rate raised a lot); and the last payment of each series that has ended -- its next
    one missing for more than GRACE days -- with no other in its place."""
    series: List[List[Tuple[date, float]]] = []
    beats: List[Optional[Tuple[int, int, int]]] = []
    def put(n: int, s: List[Tuple[date, float]]) -> None:
        series[n:n + 1], beats[n:n + 1] = [s], [_beat([d for d, _ in s])]
    for d, a in sorted(p for p in payments if p[1] > 0.005 and p[0] <= today and (today - p[0]).days < 1100):
        near, swap = [], next((n for n, s in enumerate(series) if _between(s, d, a)), None)
        for n, s in enumerate(series) if swap is None else ():
            ratio, since, at, beat = max(a / s[-1][1], s[-1][1] / a), (d - s[-1][0]).days, [x for x, _ in s], beats[n]
            if ratio > 1.6:
                continue
            other = len(s) >= 3 and not _alike(a, s[-1][1]) and all(_alike(x, s[-1][1]) for _, x in s)
            if since >= 24 and not (beat and _too_early(d, _on(beat[2] + beat[0], beat[1]), at, beat[1], other)):
                # (of two as high: the one it is due for, before one that stands alone about whole months ago)
                off = abs((d - _on(beat[2] + beat[0], beat[1])).days) if beat else abs(since - 30.4 * round(since / 30.4))
                near.append((round(ratio, 3), 0 if beat and off <= 6 else 1, off, -since, n))
            elif len(s) > 2 and since < 24:                            # (nearer to the day due than the one taken for it: that one was the extra)
                was = _beat(at[:-1])
                due = _on(was[2] + was[0], was[1]) if was else None
                if due and abs((d - due).days) <= 6 and _off(d, due) < _off(at[-1], due):
                    swap = n
        if near:
            n = min(near)[4]
            put(n, series[n] + [(d, a)])
        elif swap is not None:
            extra_ = series[swap][-1]
            put(swap, series[swap][:-1] + [(d, a)])
            put(len(series), [extra_])
        else:
            put(len(series), [(d, a)])
    found, once = [], []
    for s, extra in map(_tidy, series):
        once += extra
        day, months = _due_day([d for d, _ in s[-12:]])
        gaps = [b - a for a, b in zip(months, months[1:]) if b > a][-4:]
        if not gaps:
            once += s
            continue
        common = multimode(gaps)
        # the day by those in the rhythm it keeps now: one before them, out of step, says nothing of it
        keep = len(months) - 1
        while len(set(gaps)) == 1 and keep and months[keep] - months[keep - 1] == gaps[0]:
            keep -= 1
        if len(set(gaps)) == 1 and keep and len(months) - keep >= 3:
            day, months = _due_day([d for d, _ in s[-12:]][keep:])
        found.append({"each": max(s[-1][1], median_low([a for _, a in s[-3:]])), "step": common[0] if len(common) == 1 else median_low(gaps),
                      "day": day, "last": months[-1], "first": s[0][0], "paid": s[-1]})
    due = lambda s: _on(s["last"] + s["step"], s["day"])
    for s in found:                    # (paid by one that stands alone: as much a few days off, or more -- the rate and an extra in one booking, or a new rate -- on its day)
        for x in sorted(once):
            n, same = (x[0] - due(s)).days, abs(x[1] - s["each"]) <= s["each"] * 0.01
            if same and abs(n) <= 6:
                once.remove(x)
            elif not (x[1] >= s["each"] * 0.9 and -max(due(s).weekday() - 4, 0) <= n <= 6):
                continue
            s["last"], s["paid"] = s["last"] + s["step"], x
    live = [s for s in found if (today - due(s)).days <= GRACE]
    # in its place: one that began about the day its next was due, or one about as high since its last
    instead = lambda s, o: s["paid"][0] < o["first"] and (o["first"] - due(s)).days <= GRACE and (
        (o["first"] - due(s)).days >= -6 or max(o["each"] / s["each"], s["each"] / o["each"]) <= 1.6)
    ended = [s["paid"] for s in found if s not in live and not any(instead(s, o) for o in found if o is not s)]
    return live, sorted(once), sorted(ended)


def loan_rates(rows: List[dict], payments: Dict[str, List[Tuple[date, float]]], today: date, cur: str, ahead: List[str],
               debts: Dict[str, float]) -> Tuple[List[dict], List[dict]]:
    """The rates of an area's loans up to the end of the months ahead, one entry per loan (key: its account, else "row " and the
    cash flow's row): what it took from the accounts lately, in its rhythm -- payments: the bookings on them. Where you planned it
    (_planned), as planned; never more than what is owed. [{"lbl", "row", "account", "amount", "this_month": due up to this month and
    not booked yet, "parts": [{"each", "count"}] (None: not simply so many rates), "planned", "once": single payments, not counted,
    "ended": the last ones of what is no longer paid beside it, not counted}] -- with an amount of 0 where nothing is due in these
    months, but there is one to name --; and those no rate is known for: [{"lbl", "row", "account", "last"}]."""
    num = lambda mk: int(mk[:4]) * 12 + int(mk[5:7]) - 1
    loans: Dict[str, List[dict]] = {}
    for z in rows:
        loans.setdefault(z.get("account") or "row " + z["row"], []).append(z)
    out, unknown = [], []
    say = lambda x: {"date": x[0].isoformat(), "amount": cents(x[1])}
    for key, zs in loans.items():
        plans = [z.get("plan") or {} for z in zs]
        if any((p.get("rule") or {}).get("from") == "loan" for p in plans):
            continue                                                   # (by category, planned with the loan's own rows now: counted there)
        plan = lambda mk: -min(sum((p.get("amounts") or {}).get(mk) or 0.0 for p in plans), 0.0)
        live, once, ended = rhythm(payments.get(key) or [], today)
        dues: Dict[int, float] = defaultdict(float)
        parts = []
        for s in live:
            months = range(s["last"] + s["step"], num(ahead[-1] if ahead else cur) + 1, s["step"])
            for k in months:
                dues[max(k, num(cur))] += s["each"]
            if len(months):
                parts.append({"each": cents(s["each"]), "count": len(months)})
        how, entered = _planned(plans), next((p["payment"] for p in plans if p.get("payment")), None)
        if how:
            open_ = dues.get(num(cur), 0.0) > 0
            # (no interest booked yet: the planning has no row for it, only the repayment's part of the rate)
            by = (lambda mk: entered) if how == "payment" or (entered and not any(z.get("kind") == "interest" for z in zs)) else plan
            dues = {num(mk): by(mk) for mk in ahead}
            dues[num(cur)] = by(ahead[0]) if open_ and ahead else 0.0
        else:
            for mk in ahead:                                           # (a value of your own for one month: that month's)
                if any(mk in (p.get("overwritten") or ()) for p in plans):
                    dues[num(mk)], how = plan(mk), "month"
        amount, now = sum(dues.values()), dues.get(num(cur), 0.0)
        owed = debts.get(zs[0].get("account") or "")
        rest = owed is not None and amount > owed + 0.005              # (its last rates: no more than what is left)
        if rest:
            amount, now = owed, min(now, owed)
        owes = (owed or 0.0) > 0.005
        # (a year back only while it is owed, and not what a series began with -- a part of its first month)
        single = [say(x) for x in once if (today - x[0]).days <= (YEAR if owes and not any(0 < (s["first"] - x[0]).days <= 35 for s in live) else LATELY)]
        gone = [say(x) for x in ended if owes or (owed is None and (today - x[0]).days <= LATELY)]
        head = {"lbl": zs[0].get("lbl"), "row": zs[0]["row"], "account": zs[0].get("account")}
        if amount > 0.005 or (live and not how and (owes or owed is None) and (single or gone)):
            out.append(dict(head, amount=cents(amount), this_month=cents(now), parts=None if how or rest else parts, planned=bool(how), once=single, ended=[] if how else gone))
        elif not how and not live:
            last = max(payments.get(key) or [], default=None)
            if owes or (owed is None and last and (today - last[0]).days <= LATELY):
                unknown.append(dict(head, last=say(last) if last else None))
    return out, unknown


def _planned(plans: List[dict]) -> str:
    """How a loan's rows are planned by someone -- not by an average of what was: "payment" the rate entered for it (set by the
    service; without an interest rate the planning does not use it), "plan" the calculation of its property, that rate with its
    interest, a rule of its own for the row or one of its categories; "" by nobody."""
    rules = [p.get("rule") or {} for p in plans]
    if any(p.get("payment") for p in plans):
        return "plan" if any(r.get("from") == "fixed" for r in rules) else "payment"
    return "plan" if any(r.get("method") == "property" or r.get("from") == "position" for r in rules) or any(p.get("own_cats") for p in plans) else ""


def funds(b: dict, vat: List[dict], months: int, reserve: float, payments: Dict[str, List[Tuple[date, float]]], equity: Iterable[str] = ()) -> dict:
    """The money an area can do without: its cash accounts as they stand, less what is known to be due -- b: the area's figures
    with its planning (report.apply_plan, over at least these months). The rates of its loans (loan_rates; payments: what was booked
    for them), its planned events of the next months, the VAT owed and the reserve you set. Income to come and running costs are
    not counted, nor what the planning itself pays out. equity: the partners' capital accounts -- no loans. "no_rate": loans no rate
    is known for. "available": None if a balance is not known."""
    cur, ahead, equity = b["actual_until"], list(b.get("plan_months") or [])[:months], set(equity)
    leaves = [r for r in b["balance"]["rows"] if not r["group"]]
    accounts = [{"name": r["name"], "amount": r["amounts"].get(cur)} for r in leaves if r["role"] == "cash"]
    loans, events = [], []
    for sec in b["cashflow"]["sections"]:
        for z in sec["rows"]:
            if z.get("kind") == "event":
                due = sum(min(((z.get("plan") or {}).get("amounts") or {}).get(m) or 0.0, 0.0) for m in ahead)
                if due < -0.005:
                    events.append({"lbl": z.get("lbl"), "row": z["row"], "amount": cents(-due)})
            elif sec["name"] == "financing" and z.get("kind") in ("interest", "repayment") and z.get("account") not in equity:
                loans.append(z)
    debts = {r["id"]: max(-r["amounts"][cur], 0.0) for r in leaves if r["role"] == "liabilities" and r["amounts"].get(cur) is not None}
    rates, unknown = loan_rates(loans, payments, date.fromisoformat(str(b["today"])[:10]), cur, ahead, debts)
    # (a loan never paid has no row: named with those whose payments show no rate)
    has, names = {z.get("account") for z in loans}, {r["id"]: r["name"] for r in leaves}
    unknown = [dict(x, name=names.get(x["account"])) for x in unknown] + [
        {"lbl": None, "row": None, "account": u, "name": names[u], "last": None} for u, v in debts.items() if v > 0.005 and u not in has and u not in equity]
    out = {"accounts": accounts, "rates": rates, "events": events, "vat": vat, "reserve": reserve, "months": months, "today": b.get("today"),
           "until": ahead[-1] if ahead else cur, "no_rate": unknown, "cash": None, "available": None}
    if accounts and all(a["amount"] is not None for a in accounts):
        out["cash"] = cents(sum(a["amount"] for a in accounts))
        out["available"] = cents(out["cash"] - sum(x["amount"] for k in ("rates", "events", "vat") for x in out[k]) - reserve)
    return out
