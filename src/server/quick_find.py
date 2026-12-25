"""The quick search's look through many rows (transactions, receipts): the first that fit, in the rows' own order, in a few
milliseconds among a hundred thousand. What fits is not decided here -- the caller's own test does (the transactions page's
search) --, only which rows can fit at all: the rows' texts stand in two long strings, their amounts and days in lists, and a word
is looked for in those, not row by row. Nothing is kept beyond what the service holds of the bookings anyway."""
from __future__ import annotations

import math
import re
import time
from array import array
from bisect import bisect_left, bisect_right
from collections import Counter
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

SEP = "\x1f"                 # between two texts of a row: no word reaches from one into the next
MANY = 4000                  # an amount "over 5": so many rows that each is looked at as it comes
LETTERS = "abcdefghijklmnopqrstuvwxyz"


class _Texts:
    """The rows' texts, one after the other: the next row from one on that has a word in it."""

    def __init__(self, parts: List[str]):
        self.starts = array("q", [0])
        at = 0
        for p in parts:
            at += len(p) + 1
            self.starts.append(at)
        self.all = SEP.join(parts)
        self.n = len(parts)

    def next(self, w: str, row: int) -> int:
        i = self.all.find(w, self.starts[row]) if row < self.n else -1
        return self.n if i < 0 else bisect_right(self.starts, i) - 1


class _Src:
    """The rows a word (or an amount, a day, one of several) can stand in, in their order: next(row) -- the first from row on.
    Asked for rows that only go up; what was found last is kept until it is passed."""

    def __init__(self, find: Callable[[int], int]):
        self.find, self.asked, self.got = find, -1, -1

    def next(self, row: int) -> int:
        if not self.asked <= row <= self.got:
            self.asked, self.got = row, self.find(row)
        return self.got


def _listed(rows: Sequence[int], n: int) -> _Src:
    def find(row: int) -> int:
        i = bisect_left(rows, row)
        return rows[i] if i < len(rows) else n
    return _Src(find)


def _either(srcs: List[_Src], n: int) -> _Src:
    return _Src(lambda row: min((s.next(row) for s in srcs), default=n))


class Rows:
    """recs: what a search reads of each row (service.SearchRec: name, purpose, type, comment, category, account, refs -- folded --,
    amount, date), newest first."""

    def __init__(self, recs: list):
        self.recs, self.n = recs, len(recs)
        self.names = _Texts([r.name for r in recs])
        self.rest = _Texts([SEP.join((r.purpose, r.type, r.comment, r.category, r.account)) for r in recs])
        self.refs = _Texts([r.refs for r in recs])
        self.cents: Dict[int, array] = {}
        days: Dict[str, array] = {}
        for i, r in enumerate(recs):
            c = round(abs(r.amount) * 100) if r.amount == r.amount else -1          # (none, a receipt's: found by no amount)
            if c < 0:
                pass
            elif c in self.cents:
                self.cents[c].append(i)
            else:
                self.cents[c] = array("l", (i,))
            if r.date in days:
                days[r.date].append(i)
            else:
                days[r.date] = array("l", (i,))
        self.sums, self.days = sorted(self.cents), days
        self._words: Optional[Tuple[Counter, List[str]]] = None

    # -- where a term can stand ------------------------------------------
    def _amount(self, amt: Tuple[str, Any]) -> Optional[_Src]:
        kind, v = amt
        x = v[1]
        if not math.isfinite(x) or x > 1e15:
            return _listed((), self.n) if kind != "cmp" else None
        if kind == "cmp":
            at = bisect_left(self.sums, int(x * 100) - 1), bisect_right(self.sums, int(x * 100) + 2)
            sums = self.sums[:at[1]] if v[0][0] == "<" else self.sums[at[0]:]
            if sum(len(self.cents[c]) for c in sums[:MANY + 1]) > MANY or len(sums) > MANY:
                return None
        else:
            sums = [c for c in range(int(x * 100) - 1, int(x * 100) + 3) if c in self.cents]
        return _listed(sorted(i for c in sums for i in self.cents[c]), self.n)

    def _day(self, d: Tuple[str, str, str, bool]) -> Optional[_Src]:
        op, first, last, _ = d
        if op not in ("", "dm"):
            return None                                # (before or after a day: most rows)
        days = [k for k in self.days if (k[5:10] == first if op == "dm" else first <= k <= last)]
        return _listed(sorted(i for k in days for i in self.days[k]), self.n)

    def _word(self, w: Any, scope: frozenset, all_fields: frozenset) -> Optional[_Src]:
        srcs: List[Optional[_Src]] = []
        if w.amt is not None and "amount" in scope:
            srcs.append(self._amount(w.amt))
        if w.date is not None and "date" in scope and (w.date[3] or scope != all_fields):
            srcs.append(self._day(w.date))
        if w.text:
            if "name" in scope:
                srcs.append(_Src(lambda row: self.names.next(w.text, row)))
            if scope & {"purpose", "type", "comment", "category", "account"}:
                srcs.append(_Src(lambda row: self.rest.next(w.text, row)))
            if "refs" in scope and w.refs and not (w.short and "amount" in scope):
                srcs.append(_Src(lambda row: self.refs.next(w.refs, row)))
        got = [s for s in srcs if s is not None]
        return None if len(got) < len(srcs) else got[0] if len(got) == 1 else _either(got, self.n)

    def _term(self, term: Tuple[str, Any], scope: frozenset, all_fields: frozenset) -> Optional[_Src]:
        """None: any row can fit it (all but a word, an amount over 1)."""
        k, v = term
        if k == "w":
            return self._word(v, scope, all_fields)
        if k == "in":
            return self._term(v[1], v[0], all_fields)
        if k in ("any", "one"):
            subs = [self._term(x, scope, all_fields) for x in v]
            got = [s for s in subs if s is not None]
            return _either(got, self.n) if len(got) == len(subs) else None
        if k == "all":
            got = [s for s in (self._term(x, scope, all_fields) for x in v) if s is not None]
            return _Src(lambda row: self._meet(got, row)) if got else None
        return None

    def _meet(self, srcs: List[_Src], row: int) -> int:
        """The first row from row on that all of them have."""
        while row < self.n:
            to = row
            for s in srcs:
                to = max(to, s.next(to))
            if to == row:
                return row
            row = to
        return self.n

    def find(self, terms: list, fits: Callable[[Any], bool], scope: frozenset, all_fields: frozenset, limit: int, until: float = math.inf) -> List[int]:
        """The first `limit` rows that fit (terms: service.search_compile's; fits: the exact test of a row). until: no longer
        than to then (time.monotonic) -- a search of many signs that nearly every row could fit; what is found by then."""
        srcs = [s for s in (self._term(t, scope, all_fields) for t in terms) if s is not None]
        out: List[int] = []
        row, looked = self._meet(srcs, 0), 0
        while row < self.n and len(out) < limit:
            looked += 1
            if looked % 64 == 0 and time.monotonic() > until:
                break
            if fits(self.recs[row]):
                out.append(row)
            row = self._meet(srcs, row + 1)
        return out

    # -- a word mistyped ---------------------------------------------------
    def words(self) -> Tuple[Counter, List[str]]:
        """The words of the rows (letters only, from four on) with how often each stands there, and in order."""
        if self._words is None:
            only = {i: " " for i in range(128) if not chr(i).isalpha()}
            count: Counter = Counter()
            for t in (self.names, self.rest):
                count.update(t.all.translate(only).split())
            for w in [w for w in count if not 4 <= len(w) <= 30]:
                del count[w]
            self._words = (count, sorted(count))
        return self._words

    def has(self, w: str) -> bool:
        return self.names.next(w, 0) < self.n or self.rest.next(w, 0) < self.n

    def near(self, w: str) -> str:
        """The word meant by one that stands nowhere: a letter wrong, missing, too many or two of them swapped (from eight
        letters on: two of these, the first letter right) -- the most frequent; also the start of a longer one (still being
        typed). "": none."""
        if not re.fullmatch(r"[a-z]{4,24}", w):
            return ""
        count, order = self.words()
        cut = [(w[:i], w[i:]) for i in range(len(w) + 1)]
        near = {a + b[1:] for a, b in cut if b} | {a + b[1] + b[0] + b[2:] for a, b in cut if len(b) > 1}
        near |= {a + c + b[1:] for a, b in cut if b for c in LETTERS} | {a + c + b for a, b in cut for c in LETTERS}
        whole = [x for x in near if x in count]
        if whole:
            return max(whole, key=lambda x: (count[x], x))
        starts = []
        for x in near:
            i = bisect_left(order, x)
            if len(x) >= 4 and i < len(order) and order[i].startswith(x):
                starts.append((count[order[i]], x))
        if starts:
            return max(starts)[1]
        if len(w) < 8:
            return ""
        lo, hi = bisect_left(order, w[0]), bisect_left(order, w[0] + "{")
        got = [(count[x], x) for x in order[lo:hi] if abs(len(x) - len(w)) <= 2 and len(set(x) ^ set(w)) <= 4 and _two(w, x)]
        return max(got)[1] if got else ""


def _two(a: str, b: str) -> bool:
    """At most two letters wrong, missing, too many or swapped."""
    p2: List[int] = []
    p1 = list(range(len(b) + 1))
    for i, c in enumerate(a, 1):
        row = [i]
        for j, d in enumerate(b, 1):
            v = min(p1[j] + 1, row[j - 1] + 1, p1[j - 1] + (c != d))
            if i > 1 and j > 1 and c == b[j - 2] and a[i - 2] == d:
                v = min(v, p2[j - 2] + 1)
            row.append(v)
        if min(row) > 2:
            return False
        p2, p1 = p1, row
    return p1[-1] <= 2
