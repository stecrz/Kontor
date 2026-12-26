"""Payments that stand out: what a regular payment costs more, what was paid twice, what no longer comes in, what is far higher than ever
before -- shown under Kategorisieren → Auffällig and, as one line, under "Offen" (reminders.py, kind "payments").

Fixed rules on the bookings as they are -- no model, nothing estimated, nothing changed. Built to stay silent in doubt: a rhythm counts
only where every payment of the last ones keeps it, a payer of several contracts only where the bookings tell them apart, and what was
usual before is no news. One you said is fine stays out (its key: made of what it rests on, so a further rise is said anew).

* raised   a regular expense, always the same before, is higher since the last weeks (2 % and 12 € a year at least)
* twice    the same amount to the same payee with the same purpose within days -- not where that was so before, and not where the
           money came back
* missing  a regular income has not come though its day is well past -- by what the bank account is known to, never by today alone;
           not where the same payer or the same amount came after all, and not the rent of a lease (leases.py tells of it)
* high     a payee paid at least six times in two years: now more than three times the highest of them, and 300 € more"""
from __future__ import annotations

import hashlib
import itertools
import re
from collections import defaultdict
from datetime import date, timedelta
from statistics import median
from typing import Any, Dict, Iterable, List, Optional, Set, Tuple

from categorize import doubt_group, norm_name
from tax import _MONTHS, RHYTHMS

KINDS = ("raised", "twice", "missing", "high")
RHYTHM_NAMES = ("month", "quarter", "half", "year")
MONTHS = (1, 3, 6, 12)                          # of a rhythm
NEED = (4, 3, 3, 2)                             # payments in a row that make a rhythm
NEED_IN = (4, 3, 3, 3)                          # ... of an income one could miss
SAME_BEFORE = (3, 2, 2, 1)                      # payments of the same amount before a rise
LATE = (10, 21, 30, 45)                         # days an income may be late
NEWS = 62                                       # days a rise or a payment made twice is news
HIGH_NEWS = 31
GONE = 45                                       # days a missing income is told of: after that the series has ended
LOOK_BACK = 3 * 366 + 60
LIMIT = 50
_NOT_GIVEN = {"", "NOTPROVIDED", "NICHTANGEGEBEN"}


def _cents(v: float) -> int:
    return int(round(v * 100))


def _iban(t: Any) -> str:
    return (t.counter_iban or "").replace(" ", "").upper()


def _tokens(s: str) -> List[str]:
    return [w for w in re.split(r"[^0-9a-zäöüß]+", (s or "").lower()) if w]


def _numbers(s: str) -> Set[str]:
    """The numbers of a purpose that name something (a contract, an invoice): five digits or more in one word."""
    return {w for w in _tokens(s) if sum(ch.isdigit() for ch in w) >= 5}


def _shape(purpose: str, keep: Set[str]) -> Tuple[str, ...]:
    """A purpose without what changes from one payment of a contract to the next: months, dates, running numbers (keep: numbers
    several payments of the payee share -- the contract's own)."""
    return tuple(w for w in _tokens(purpose) if w in keep or not (any(ch.isdigit() for ch in w) or w in _MONTHS))[:8]


def add_months(d: date, n: int) -> date:
    y, m = divmod(d.year * 12 + d.month - 1 + n, 12)
    last = (date(y + (m == 11), (m + 1) % 12 + 1, 1) - timedelta(days=1)).day
    return date(y, m + 1, min(d.day, last))


def _tail(rows: list, need: Tuple[int, ...]) -> Optional[Tuple[int, list]]:
    """The last payments in one rhythm: (which, they in order) -- None: the last ones keep none, or too few."""
    if len(rows) < 2:
        return None
    gap = lambda i: (rows[i].booking_date - rows[i - 1].booking_date).days
    k = next((n for n, (lo, hi) in enumerate(RHYTHMS) if lo <= gap(len(rows) - 1) <= hi), None)
    if k is None:
        return None
    i = len(rows) - 1
    while i > 0 and RHYTHMS[k][0] <= gap(i) <= RHYTHMS[k][1]:
        i -= 1
    run = rows[i:]
    return (k, run) if len(run) >= need[k] else None


def series(rows: list, need: Tuple[int, ...] = NEED) -> List[Tuple[int, list, Tuple[str, ...]]]:
    """The regular payments of one payee (rows in order): (rhythm, the payments, what tells them from the payee's others) -- all of
    them together, or, where that is no rhythm, each contract its purposes tell apart."""
    whole = _tail(rows, need)
    if whole is not None:
        return [whole + ((),)]
    if len(rows) < min(need):
        return []
    times: Dict[str, int] = defaultdict(int)
    for t in rows:
        for w in _numbers(t.purpose):
            times[w] += 1
    keep = {w for w, n in times.items() if n >= 2}
    parts: Dict[Tuple[str, ...], list] = defaultdict(list)
    for t in rows:
        parts[_shape(t.purpose, keep)].append(t)
    if len(parts) < 2:
        return []
    return [got + (shape,) for shape, part in parts.items() for got in [_tail(part, need)] if got is not None]


def _key(*what: Any) -> str:
    return hashlib.sha1("|".join(str(x) for x in what).encode()).hexdigest()[:16]


def _raised(k: int, run: list, today: date) -> Optional[dict]:
    a = [abs(_cents(t.amount)) for t in run]
    i = len(a) - 1
    while i > 0 and a[i - 1] == a[-1]:
        i -= 1
    if i == 0:
        return None
    before, n = a[i - 1], 0
    while i - 1 - n >= 0 and a[i - 1 - n] == before:
        n += 1
    more = a[-1] - before
    if n < SAME_BEFORE[k] or more * (12 // MONTHS[k]) < 1200 or more * 100 < 2 * before or not 0 <= (today - run[i].booking_date).days <= NEWS:
        return None
    return {"kind": "raised", "amount": a[-1] / 100, "before": before / 100, "per_year": more * (12 // MONTHS[k]) / 100, "rhythm": RHYTHM_NAMES[k],
            "date": run[i].booking_date.isoformat(), "ids": [t.id for t in run[-6:]]}


def _twice(rows: list, credits: Dict[int, list], today: date) -> List[dict]:
    """rows: the expenses of one payee and amount, in order. Each is held against the last one before it that says the same (or has
    the same reference) -- whatever else of that amount lies between them."""
    out, said = [], [" ".join(_tokens(t.purpose)) for t in rows]
    refs = [re.sub(r"\W", "", t.e2e or "").upper() for t in rows]
    same_ref = lambda i, j: refs[i] == refs[j] and refs[i] not in _NOT_GIVEN
    two = lambda p, q: bool(p.mandate and q.mandate and p.mandate != q.mandate)          # (two contracts)
    gap = lambda i, j: (rows[j].booking_date - rows[i].booking_date).days
    lately = lambda j: itertools.takewhile(lambda i: gap(i, j) <= 24, range(j - 1, -1, -1))
    before = [next((i for i in lately(j) if (said[i] == said[j] or same_ref(i, j)) and not two(rows[i], rows[j])), None) for j in range(len(rows))]
    near = [i is not None and gap(i, j) <= 14 and said[i] == said[j] for j, i in enumerate(before)]
    usual = any(near[j] and near[i] for j, i in enumerate(before) if i is not None)       # (three in a row: a weekly course, a parking fee)
    for j, i in enumerate(before):
        if i is None or usual:
            continue
        p, q = rows[i], rows[j]
        if (today - q.booking_date).days > NEWS:
            usual = True                                 # (paid so before: how it is with this payee)
            continue
        if gap(i, j) > (21 if _numbers(p.purpose) or same_ref(i, j) else 7 if said[i] else 1) or not 0 <= (today - q.booking_date).days <= NEWS:
            continue
        if any(_paid_back(c, p, q, credits) for c in credits.get(abs(_cents(p.amount)), [])):
            continue
        out.append({"kind": "twice", "amount": abs(q.amount), "before": None, "date": q.booking_date.isoformat(), "last": p.booking_date.isoformat(),
                    "ids": [p.id, q.id]})
    return out


def _paid_back(c: Any, p: Any, q: Any, credits: Dict[int, list]) -> bool:
    """Whether c gives the money of p or q back: from the payee, or the same sum on their account from someone else (a payment
    service) -- not from one who paid that sum before: a regular income that happens to be as high."""
    if c.booking_date < p.booking_date:
        return False
    if (_iban(c) and _iban(c) == _iban(p)) or doubt_group(c) == doubt_group(p):
        return True
    return c.account_uuid in (p.account_uuid, q.account_uuid) and not any(
        x.booking_date < p.booking_date and doubt_group(x) == doubt_group(c) for x in credits[_cents(c.amount)])


def _high(rows: list, today: date) -> List[dict]:
    """rows: the expenses of one payee, in order."""
    out = []
    for i, t in enumerate(rows):
        if not 0 <= (today - t.booking_date).days <= HIGH_NEWS:
            continue
        had = [abs(_cents(x.amount)) for x in rows[:i] if (t.booking_date - x.booking_date).days <= 731]
        a = abs(_cents(t.amount))
        if len(had) >= 6 and a > 3 * max(had) and a >= max(had) + 30000:
            out.append({"kind": "high", "amount": a / 100, "before": max(had) / 100, "date": t.booking_date.isoformat(),
                        "ids": [x.id for x in rows[max(0, i - 5):i + 1]]})
    return out


def _missing(k: int, run: list, incomes: list, known: Dict[str, date], today: date) -> Optional[dict]:
    last = run[-1]
    asof = min(today, known.get(last.account_uuid, last.booking_date))
    due = add_months(last.booking_date, MONTHS[k])
    late = (asof - due).days
    usual = median(abs(_cents(t.amount)) for t in run[-6:])
    if not LATE[k] < late <= LATE[k] + GONE or usual < 5000:
        return None
    names, ibans = {norm_name(t.name) for t in run} - {""}, {_iban(t) for t in run} - {""}
    amounts = {_cents(t.amount) for t in run[-3:]}
    for t in incomes:                                    # (the payer under another name, another account, or the same sum from anyone)
        if t.booking_date > last.booking_date and t.id != last.id and \
                (_iban(t) in ibans or norm_name(t.name) in names or _cents(t.amount) in amounts):
            return None
    return {"kind": "missing", "amount": abs(last.amount), "before": None, "rhythm": RHYTHM_NAMES[k], "date": due.isoformat(),
            "last": last.booking_date.isoformat(), "ids": [t.id for t in run[-6:]]}


def find(txs: Iterable, area_of: Dict[str, Any], known: Dict[str, date], today: date, rent: Iterable[int] = (), ok: Iterable[str] = ()) -> List[dict]:
    """The payments that stand out, the latest first: {key, kind, area, name, currency, amount, before, per_year, rhythm, date, last,
    ids}. txs: booked payments of your bank accounts, transfers between them left out; area_of: account -> its area; known: account ->
    the day its bookings are known to; rent: ids of payments a lease expects; ok: keys you said are fine. Changes nothing."""
    since, rent, ok = today - timedelta(days=LOOK_BACK), set(rent), set(ok)
    rows = sorted((t for t in txs if t.booking_date >= since and abs(t.amount) >= 0.005), key=lambda t: (t.booking_date, t.id))
    out_by, in_by, same = defaultdict(list), defaultdict(list), defaultdict(list)
    incomes: Dict[str, list] = defaultdict(list)
    credits: Dict[int, list] = defaultdict(list)
    for t in rows:
        cur, who = (t.currency or "EUR").upper(), doubt_group(t)
        group = (str(area_of.get(t.account_uuid)), cur, who, t.mandate or "")
        if t.amount < 0:
            out_by[group].append(t)
            if t.amount <= -10:
                same[(cur, who, _cents(t.amount))].append(t)
        else:
            incomes[cur].append(t)
            credits[_cents(t.amount)].append(t)
            if t.id not in rent:
                in_by[group].append(t)
    found: List[dict] = []

    def add(got: Optional[dict], t: Any, *what: Any) -> None:
        if got is None:
            return
        key = _key(got["kind"], *what)
        if key not in ok:
            found.append(dict(got, key=key, area=area_of.get(t.account_uuid), name=(t.name or t.purpose or "").strip()[:80],
                              currency=(t.currency or "EUR").upper()))
    fresh = lambda its: (today - its[-1].booking_date).days <= NEWS          # (the others say nothing: not looked at)
    for group, its in out_by.items():
        if not fresh(its):
            continue
        for k, run, shape in series(its):
            add(_raised(k, run, today), run[-1], group, shape, _cents(run[-1].amount))
        for got in _high(its, today):
            add(got, its[-1], got["ids"][-1])
    for (cur, who, cents), its in same.items():
        for got in _twice(its, credits, today) if len(its) > 1 and fresh(its) else ():
            add(got, its[-1], *got["ids"])
    for group, its in in_by.items():
        for k, run, shape in series(its, NEED_IN):
            add(_missing(k, run, incomes[group[1]], known, today), run[-1], group, shape, run[-1].booking_date)
    # a payment told of twice (paid twice and higher than ever): once, as the first of KINDS says
    seen: Set[int] = set()
    out = []
    for f in sorted(found, key=lambda f: (KINDS.index(f["kind"]), f["date"], f["key"])):
        if f["kind"] == "high" and f["ids"][-1] in seen:
            continue
        if f["kind"] in ("raised", "twice"):
            seen.update(f["ids"][-1:])
        out.append(f)
    out.sort(key=lambda f: (f["date"], f["amount"], f["key"]), reverse=True)
    return out[:LIMIT]
