"""Reads what a company's bookkeeping hands out -- a trial balance (Summen- und Saldenliste, "susa"), a short-term income
statement (BWA, "bwa"), a statement of values (Wertenachweis, "proof") -- from a table already read by table_text (CSV,
Excel) or pdf_tables (PDF).

The one rule: never a figure nobody wrote, and none counted that is not certain. Which column is what is proven by the
file's own arithmetic, line by line: opening balance + debit - credit = balance. A line that does not add up, whose side
(debit or credit) nobody can tell, whose figure is no figure, or that stands there twice, is not counted: it is listed for the
user to look at (unsure), who enters its balance or leaves it out (fixes).

Money is whole cents; a balance is positive in debit (Soll), negative in credit (Haben). Everything the file holds is data:
bounded work, nothing evaluated, nothing written, no connection."""
from __future__ import annotations

import bisect
import re
import threading
import time
import zlib
from decimal import Decimal, InvalidOperation
from typing import Any, Dict, Iterable, List, Optional, Tuple

import pdf_tables
import skr
import table_text
from skr import fold

V = 4                                                    # raised whenever the same file is read differently: Kontor then reads its table anew
KINDS = ("susa", "bwa", "proof", "items")
MAX_LINES = 60000                                        # accounts of one file at most
MAX_UNSURE = 2000                                        # lines listed for the user at most
MAX_CENTS = 10 ** 15                                     # ten thousand billion: no amount of a company, a misread figure
HEAD_ROWS = 40                                           # lines from the top in which a title may stand

MAX_PERIODS = 60                                         # columns of a statement, each a period of its own
MAX_SECONDS = 15                                         # reading one file at most this long

Cell = Tuple[str, str, str]
_due = threading.local()                                 # (read: until when the file this thread is reading may take, when its company's business year begins)


def _in_time() -> None:
    """Asked in the loops that grow with the file: a prepared one must not keep the service busy."""
    if time.monotonic() > getattr(_due, "at", float("inf")):
        raise table_text.Unreadable("reading the file takes too long")


# -- periods ------------------------------------------------------------------------------------------------------------------
_MONTHS = {"jan": 1, "feb": 2, "mae": 3, "mrz": 3, "mar": 3, "apr": 4, "mai": 5, "may": 5, "jun": 6, "jul": 7, "aug": 8, "sep": 9, "okt": 10, "oct": 10,
           "nov": 11, "dez": 12, "dec": 12}
_M = (r"(jan(?:uar|uary)?|feb(?:ruar|ruary)?|maerz?|march|mrz|mae|mar|apr(?:il)?|mai|may|june|juni?|july|juli?|aug(?:ust)?|sept?(?:ember)?|okt(?:ober)?|oct(?:ober)?"
      r"|nov(?:ember)?|dez(?:ember)?|dec(?:ember)?)\.?")
_Y = r"((?:19|20)\d\d)"
_TO = r"\s*(?:-|–|—|bis(?: zum)?|to)\s*"
_DAY = r"(\d{1,2})\.\s?(\d{1,2})\.\s?" + _Y
_RANGES = [
    (re.compile(r"\b%s\s*[/ .']?\s*%s?%s%s\s*[/ .']?\s*%s\b" % (_M, _Y, _TO, _M, _Y)), "names"),
    (re.compile(r"(?<!\d)(\d{1,2})\.\s?(\d{1,2})\.\s?(?:%s)?%s%s(?!\d)" % (_Y, _TO, _DAY)), "days"),
    (re.compile(r"(?<![\d.])0?(\d{1,2})[/.]%s%s0?(\d{1,2})[/.]%s(?!\d)" % (_Y, _TO, _Y)), "numbers"),
    (re.compile(r"(?<![\d.])0?1\.%s(\d{1,2})\.\s?(\d{1,2})\.\s?%s(?!\d)" % (_TO, _Y)), "month's days"),          # (1.-31.10.2026)
    (re.compile(r"(?<![\d./-])0?(\d{1,2})\.?%s0?(\d{1,2})[/.]%s(?!\d)" % (_TO, _Y)), "months"),                    # (01-10/2026, 1.-10.2026)
    (re.compile(r"(?<!\d)%s-(\d\d)(?:-\d\d)?%s%s-(\d\d)(?:-\d\d)?(?!\d)" % (_Y, _TO, _Y)), "iso"),
]
_PRINTED = re.compile(r"\b(?:datum|date|gedruckt|druck(?:datum)?|erstellt|erstellungsdatum|ausgabe|ausgedruckt|export(?:iert)?|angelegt)(?: am| vom)?\W{0,3}"
                      r"(?:\d{1,2}[./]\s?\d{1,2}[./]\s?\d{2,4}|(?:19|20)\d\d-\d\d-\d\d)(?:\W{0,3}\d{1,2}:\d\d(?::\d\d)?)?")


def ym(y: int, m: int) -> str:
    return "%04d-%02d" % (y, m)


def month_no(s: str) -> int:
    """2026-10 as a number of months, to reckon with."""
    return int(s[:4]) * 12 + int(s[5:7]) - 1


def shift(s: str, months: int) -> str:
    n = month_no(s) + months
    return ym(n // 12, n % 12 + 1)


def year_of(to: str, first: int = 0) -> str:
    """The first month of the business year a month is in: as the user said for the company (first; read), else January."""
    first = first or getattr(_due, "first", 0) or 1
    return ym(int(to[:4]) - (int(to[5:7]) < first), first)


def is_month(s: Any) -> bool:
    return isinstance(s, str) and re.fullmatch(r"(?:19|20)\d\d-(?:0[1-9]|1[0-2])", s) is not None


def _last_day(y: int, m: int) -> int:
    return 31 if m in (1, 3, 5, 7, 8, 10, 12) else 30 if m != 2 else 29 if y % 4 == 0 and (y % 100 != 0 or y % 400 == 0) else 28


def periods(text: str) -> List[Tuple[str, str, str]]:
    """The periods a text names, as (from, to, how): "range" (Jan/2026 - Okt/2026), "month" (Oktober 2026, 10/2026), "day" (the
    last day of a month: a balance sheet's day -- any other day is no period: the day it was printed), "year" (Geschäftsjahr
    2025). A year of a business that crosses the calendar's is a range like any other."""
    t = _PRINTED.sub(" ", fold(text)[:400])
    out: List[Tuple[str, str, str]] = []

    def add(y0: int, m0: int, y1: int, m1: int, how: str) -> None:
        if 1 <= m0 <= 12 and 1 <= m1 <= 12 and 0 <= (y1 * 12 + m1) - (y0 * 12 + m0) <= 23:
            out.append((ym(y0, m0), ym(y1, m1), how))
    for rx, how in _RANGES:
        for m in rx.finditer(t):
            g = m.groups()
            if how == "names":
                a, b, y1 = _MONTHS[g[0][:3]], _MONTHS[g[2][:3]], int(g[3])
                add(int(g[1]) if g[1] else y1 - (a > b), a, y1, b, "range")
            elif how == "days":
                y1 = int(g[5])
                if int(g[0]) == 1 and int(g[4]) in range(1, 13) and int(g[3]) == _last_day(y1, int(g[4])):
                    add(int(g[2]) if g[2] else y1, int(g[1]), y1, int(g[4]), "range")
            elif how == "numbers":
                add(int(g[1]), int(g[0]), int(g[3]), int(g[2]), "range")
            elif how == "month's days":
                if int(g[1]) in range(1, 13) and int(g[0]) == _last_day(int(g[2]), int(g[1])):
                    add(int(g[2]), int(g[1]), int(g[2]), int(g[1]), "range")
            elif how == "months":
                add(int(g[2]), int(g[0]), int(g[2]), int(g[1]), "range")
            else:
                add(int(g[0]), int(g[1]), int(g[2]), int(g[3]), "range")
        t = rx.sub(" ", t)
    for m in re.finditer(r"(?<!\d)(\d{1,2})\.\s?(?:(\d{1,2})\.|%s)\s?%s" % (_M, _Y), t):
        mon, y = int(m.group(2)) if m.group(2) else _MONTHS[m.group(3)[:3]], int(m.group(4))
        if 1 <= mon <= 12 and int(m.group(1)) == _last_day(y, mon):
            add(y, mon, y, mon, "day")
    t = re.sub(r"(?<!\d)\d{1,2}\.\s?(?:\d{1,2}\.|%s)\s?%s" % (_M, _Y), " ", t)
    for m in re.finditer(r"(?<!\d)%s-(\d\d)-(\d\d)(?!\d)" % _Y, t):
        y, mon, day = int(m.group(1)), int(m.group(2)), int(m.group(3))
        if 1 <= mon <= 12 and day in (1, _last_day(y, mon)):           # (a heading that is a date in Excel: the month's first or last day)
            add(y, mon, y, mon, "month" if day == 1 else "day")
    t = re.sub(r"(?<!\d)%s-\d\d-\d\d(?!\d)" % _Y, " ", t)
    for m in re.finditer(r"\b%s\s*[/ .'_-]?\s*%s\b" % (_M, _Y), t):
        add(int(m.group(2)), _MONTHS[m.group(1)[:3]], int(m.group(2)), _MONTHS[m.group(1)[:3]], "month")
    for m in re.finditer(r"(?<![\d.])0?(\d{1,2})[/._-]%s(?!\d)|(?<!\d)%s[-_/](\d\d)(?!\d)" % (_Y, _Y), t):
        mon, y = (int(m.group(1)), int(m.group(2))) if m.group(1) else (int(m.group(4)), int(m.group(3)))
        add(y, mon, y, mon, "month")
    for m in re.finditer(r"\b(?:geschaeftsjahr|wirtschaftsjahr|kalenderjahr|jahr|jahresabschluss|jahresuebersicht)\s*%s(?![-/\d])" % _Y, t):
        add(int(m.group(1)), 1, int(m.group(1)), 12, "year")
    return out


def _period(title: List[str], heads: List[str], name: str) -> dict:
    """The period of a file: from its title, else its columns' headings, else its name. {"from", "to", "by": "file" | "name" |
    "", "assumed": the start is January because only the month (or the day) is named; "year": only its business year is, "end": that year and
    how far in it; "begin": that year's first month, where a stretch in it is named too}.
    Two different ends in the title, and none of them above a column: nobody can tell -- none (the user says it)."""
    here = [p for t in title for p in periods(t)]
    above = [p for t in heads for p in periods(t)]
    none = {"from": "", "to": "", "by": "", "assumed": False}
    by = "file"
    years = {(p[0], p[1]) for p in here if month_no(p[1]) - month_no(p[0]) == 11}
    if len(years) == 1:                                  # its business year is named: how far in it the figures go
        a, b = next(iter(years))
        rest = [p for p in here if (p[0], p[1]) != (a, b)]
        if not rest:
            if (getattr(_due, "first", 0) or 1) != 1 and all(p[2] == "year" for p in here):
                return none                              # (the user said it begins in another month: 2025 may be the year that begins or the one that ends in it)
            said = _in_year(title, a)
            if said:
                return {"from": said[0], "to": said[1], "by": "file", "assumed": False, "end": said[2]}
            if said is None:                             # (something is said of it that nobody can read)
                return none
            inside = {p[1] for p in above if a <= p[1] <= b}
            mine = {p[1] for p in _named(name) if a <= p[1] <= b and p[2] in ("month", "range", "day")}
            if len(mine) == 1 and not inside - mine:
                return {"from": a, "to": mine.pop(), "by": "name", "assumed": False, "end": True}
            return {"from": a, "to": max(inside), "by": "file", "assumed": False, "end": True} if inside else {"from": a, "to": b, "by": "file", "assumed": False, "year": True}
        if all(a <= p[1] <= b for p in rest) and len({p[1] for p in rest}) == 1:
            starts = [p[0] for p in rest if p[2] == "range"]
            return {"from": min(starts or [a]), "to": rest[0][1], "by": "file", "assumed": False, "end": not starts, "begin": a}
    ends = {p[1] for p in here}
    if len(ends) > 1:
        both = ends & {p[1] for p in above}
        ends = {max(both)} if both else set()
    elif not here and above:
        ends = {max(p[1] for p in above)}
    elif not here:
        here = _named(name)
        by, ends = "name", {p[1] for p in here}
    if len(ends) != 1:
        return none
    to = ends.pop()
    starts = [p[0] for p in here + above if p[1] == to and p[2] in ("range", "year")]
    for t in title + heads if not starts else ():        # Jan - Okt, Januar bis Oktober: the year stands elsewhere
        for a, b in _month_names(_PRINTED.sub(" ", fold(t)[:400])):
            if b == int(to[5:]):
                starts.append(ym(int(to[:4]) - (a > b), a))
    out = {"from": min(starts) if starts else year_of(to), "to": to, "by": by, "assumed": not starts}
    return {**out, "year": True} if here and all(p[2] == "year" for p in here) else out


_NAMES = re.compile(r"\b%s%s%s(?!\s*[/ .']?\s*\d)" % (_M, _TO, _M))


def _month_names(t: str) -> List[Tuple[int, int]]:
    """Jan - Okt, Januar bis Oktober: months without a year."""
    return [(_MONTHS[m.group(1)[:3]], _MONTHS[m.group(2)[:3]]) for m in _NAMES.finditer(t)]


_PERIOD_NO = re.compile(r"\b(?:buchungs|berichts|abrechnungs)?(?:period[ea]?n?|zeitraum|monate?n?)\b\.?\W{0,3}(?:von\s*)?(?:0*(\d{1,2})\.?\s*(?:-|–|/|bis(?: zum)?)\s*)?0*(\d{1,2})\b(?![./]\s?\d)")
_QUARTER = re.compile(r"\b(?:(iv|i{1,3}|[1-4])\.?\s*(?:-|–|bis(?: zum)?)\s*)?(iv|i{1,3}|[1-4])\.?\s*quartal|\bquartal\s*([1-4])\b|\bq\s?([1-4])\b")
_HALF = re.compile(r"\b(?:(1|i|erstes)|(2|ii|zweites))\.?\s*halbjahr")
_MONTH_SAID = re.compile(r"(?:\b(?:monat|stand|buchungsstand|per|ende|zum|bis|einschl\w*|inkl\w*)\W{1,3}|^\W*)%s(?=\W*$|\W*[|,;(]|\s+(?:geschaefts|wirtschafts)jahr)" % _M)
_MONTH_LONG = re.compile(r"\b(?:januar|februar|maerz|april|juni|juli|august|september|oktober|november|dezember)\b")
_ROMAN = {"i": 1, "ii": 2, "iii": 3, "iv": 4}


def _in_year(title: List[str], start: str) -> Any:
    """How far in the business year a title says its figures go, where it names no other year: (from, to) -- Periode 4 bis 6, Jan - Okt,
    Stand Oktober, 1. - 3. Quartal --, and whether it only names the end; () when it says nothing, None when what it says cannot be told."""
    found, doubt, only = set(), False, set()             # (only: an end, no start)
    calendar = start[5:] == "01"
    at = lambda n: shift(start, (n - int(start[5:])) % 12)          # a month of the calendar in that year
    for text in title:
        t = _RANGES[0][0].sub(lambda m: " " if any(month_no(b) - month_no(a) == 11 for a, b, _ in periods(m.group(0))) else m.group(0), _PRINTED.sub(" ", fold(text)[:400]))          # (Juli 2025 bis Juni 2026, Januar - Dezember 2025: the year itself)
        for m in _PERIOD_NO.finditer(t):
            a, b = int(m.group(1) or 1), int(m.group(2))
            if 1 <= a <= b <= 16:                        # (13 to 16: the closing entries)
                only |= {b} if not m.group(1) else set()
                found.add((shift(start, min(a, 12) - 1), shift(start, min(b, 12) - 1)))
            else:
                doubt = True
        names = _month_names(t)
        found |= {(at(a), at(b)) for a, b in names}
        q = [m.groups() for m in _QUARTER.finditer(t)]
        for a, b, c, d in q:
            n = lambda x: _ROMAN.get(x) or int(x)
            end = n(b or c or d)
            found.add((shift(start, 3 * (n(a) if a else end) - 3), shift(start, 3 * end - 1)))
        half = [m.group(2) for m in _HALF.finditer(t)]
        found |= {(shift(start, 6 if h else 0), shift(start, 11 if h else 5)) for h in half}
        doubt = doubt or bool(q or half) and not calendar
        if not names:
            one = _MONTH_SAID.search(t)
            if one:
                only.add(one.group(1))
                found.add((start, at(_MONTHS[one.group(1)[:3]])))
            elif _MONTH_LONG.search(t):
                doubt = True
    if doubt or len({b for _, b in found}) > 1 or any(a > b for a, b in found):
        return None
    return (*max(found), len(only) == len(found)) if found else ()


def _named(name: str) -> List[Tuple[str, str, str]]:
    """The periods a file's name says."""
    stem = re.sub(r"\.\w{2,5}$", "", name)
    return periods(re.sub(r"[_]", " ", stem)) or periods(stem) or _loose(stem)


def _loose(stem: str) -> List[Tuple[str, str, str]]:
    """What only a file's name says that way: 202610, 2025."""
    m = re.search(r"(?<!\d)((?:19|20)\d\d)(0[1-9]|1[0-2])(?!\d)", stem)
    if m:
        return [(m.group(1) + "-" + m.group(2), m.group(1) + "-" + m.group(2), "month")]
    years = set(re.findall(r"(?<!\d)(?<!\d[-_.])((?:19|20)\d\d)(?![-_.]?\d)", stem))
    return [(y + "-01", y + "-12", "year") for y in years] if len(years) == 1 else []


# -- cells --------------------------------------------------------------------------------------------------------------------
_NOTHING = re.compile(r"^\s*[-–−—.]*\s*$")
_MARKS = {"s": 1, "soll": 1, "d": 1, "h": -1, "haben": -1, "c": -1}
_NO = re.compile(r"^\d{3,9}$")
_NO_APART = re.compile(r"^(\d{4,5}) (\d{1,4})$")         # 8400 00: a longer number, printed in two parts
_NO_NAME = re.compile(r"^(\d{3,9})\s+([^\W\d_].*)$", re.S)
LETTERS = re.compile(r"[^\W\d_]{2}")


class Bad(Exception):
    """A cell where a figure should stand, and none can be told."""


def cents(cell: Optional[Cell]) -> Optional[int]:
    """A cell as whole cents (Soll positive, Haben negative where it carries its mark); None: nothing stands there. Bad: something
    does that is no such amount -- a text, a third decimal, another money, per cent, an error, a formula without its value."""
    if cell is None or (cell[0] == "t" and _NOTHING.match(cell[1])):
        return None
    kind, text = cell[0], cell[1]
    side = 1
    if kind == "m":
        text, _, mark = text.partition(" ")
        if mark not in ("S", "H") or text.startswith("-"):             # (-500 H: a credit, or the debit it takes back? nobody can tell)
            raise Bad()
        side = 1 if mark == "S" else -1
    elif kind != "n":
        raise Bad()
    try:
        d = Decimal(text) * 100
        c = int(d.to_integral_value())
    except (InvalidOperation, ValueError, OverflowError):
        raise Bad()
    if abs(d - c) > Decimal("0.0001") or abs(c) > MAX_CENTS:           # (0.0001: what adding in floats leaves behind)
        raise Bad()
    return side * c


def _account(cell: Optional[Cell]) -> Tuple[str, str]:
    """(number, name) when the cell holds an account's number -- alone, or with the name behind it --, else ("", "")."""
    if cell is None:
        return "", ""
    t = re.sub(r"\s+", " ", cell[1]).strip()
    if cell[0] == "n":
        return (t, "") if re.fullmatch(r"[1-9]\d{0,8}", t) else ("", "")
    if cell[0] != "t":
        return "", ""
    if _NO.match(t):
        return t, ""
    m = _NO_APART.match(t)
    if m:
        return m.group(1) + m.group(2), ""
    m = _NO_NAME.match(t)
    return (m.group(1), m.group(2)) if m else ("", "")


def _text(cell: Optional[Cell]) -> str:
    return re.sub(r"\s+", " ", cell[1]).strip() if cell and cell[0] in ("t", "d", "n", "m", "p") else ""


def _texts_read(sh: dict) -> dict:
    """An Excel sheet whose figures are texts (exports write 1.234,56 S so): read by the rules of a document's figures -- in the
    notation the sheet shows; where it shows none, 12.345 stays a text."""
    texts = [v[1] for v in sh["cells"].values() if v[0] == "t" and len(v[1]) <= 40 and re.search(r"\d", v[1])]
    figures = [re.sub(r"\s?[SH]$", "", t.strip()) for t in texts]
    sign = table_text.notation_of([t for t in figures if table_text._FIGURISH.match(t)])
    cells = dict(sh["cells"])
    for at, v in sh["cells"].items():
        if v[0] == "t" and len(v[1]) <= 40 and re.search(r"\d", v[1]) and not re.fullmatch(r"\s*\d+\s*", v[1]):
            kind, text = pdf_tables.figure(v[1], de=sign != ".", unsure=sign == "?")
            if kind in ("n", "m", "d"):
                cells[at] = (kind, text, v[2])
    return {**sh, "cells": cells}


_SIDE_FIRST = re.compile(r"^\s*(S|H|Soll|Haben)\.?\s*(\d{1,3}(?:\.\d{3})*|\d+),(\d\d)\s*$")
_SIDE_LAST = re.compile(r"^\s*(\d{1,3}(?:\.\d{3})*|\d+),(\d\d)\s*(Soll|Haben)\s*$")


def _sides_read(sh: dict) -> dict:
    """S 1.234,56 and 1.234,56 Haben, as some programs write a balance: a figure with its mark like 1.234,56 H."""
    cells = None
    for at, v in sh["cells"].items():
        if v[0] == "t" and len(v[1]) <= 40:
            m, n = _SIDE_FIRST.match(v[1]), _SIDE_LAST.match(v[1])
            if m or n:
                cells = cells or dict(sh["cells"])
                a, b, side = (m.group(2), m.group(3), m.group(1)) if m else (n.group(1), n.group(2), n.group(3))
                cells[at] = ("m", "%s.%s %s" % (a.replace(".", ""), b, side[0].upper()), v[2] or v[1])
    return sh if cells is None else {**sh, "cells": cells}


_TITLE = re.compile(r"nachweis|saldenliste|\bsusa\b|auswertung|erfolgsrechnung|\bbwa\b|(geschaefts|wirtschafts)jahr")


class _Sheet:
    """A sheet of the table, by lines."""

    def __init__(self, i: int, sh: dict) -> None:
        self.i, self.sh, self.name = i, sh, str(sh.get("name") or "")
        self.rows: Dict[int, Dict[int, Cell]] = {}
        for (r, c), v in sh["cells"].items():
            if r >= 0 and c >= 0 and (v[1].strip() or v[2]):
                self.rows.setdefault(r, {})[c] = v
        self.order = sorted(self.rows)
        self.named: Dict[str, set] = {}                  # (_lines_named)

    def where(self, r: int) -> dict:
        return {"src": "%d:%d" % (self.i, r), "sheet": self.name, "row": r + 1}

    def line(self, r: int) -> str:
        return " | ".join(_text(v) or v[1] for _, v in sorted(self.rows[r].items()))[:200]

    def label(self, r: int) -> str:
        return next((_text(v) for _, v in sorted(self.rows[r].items()) if v[0] == "t" and LETTERS.search(v[1])), "")

    def accounts(self) -> Tuple[Optional[int], Dict[int, Tuple[str, str]]]:
        """The column of the account numbers and each line's (number, name behind it). It is the one headed "Konto", else the
        first in which enough lines have one with something behind it -- never a column of amounts."""
        best, where, found = 0.0, None, {}
        for c in range(0, 8):
            mine: Dict[int, Tuple[str, str]] = {}
            other = 0
            for r in self.order:
                cell = self.rows[r].get(c)
                if cell is None:
                    continue
                no = _account(cell)
                if no[0] and any(k > c for k in self.rows[r]):
                    mine[r] = no
                elif cell[0] in ("n", "m", "p"):
                    other += 1
            if len(mine) < 3 or other > 0.2 * len(mine) + 1:
                continue
            headed = any(re.match(r"^(sach|personen)?(konto|kto)\b|^kontonummer|^konto-?nr|^account", fold(self.rows[r][c][1])) for r in self.order[:HEAD_ROWS]
                         if c in self.rows[r] and self.rows[r][c][0] == "t")
            score = len(mine) * (3.0 if headed else 1.0) * (1.0 - 0.05 * c)
            if score > best:
                best, where, found = score, c, mine
        return where, found

    def amounts(self, lines: Iterable[int], after: int) -> List[int]:
        """The columns behind `after` that hold figures in those lines."""
        have: Dict[int, List[int]] = {}
        for r in lines:
            for c, v in self.rows[r].items():
                if c > after:
                    n = have.setdefault(c, [0, 0])
                    n[0] += v[0] in ("n", "m") or (v[0] == "t" and _NOTHING.match(v[1]) is not None)
                    n[1] += v[0] == "t" and LETTERS.search(v[1]) is not None and fold(v[1]) not in _MARKS
        return [c for c, (n, words) in sorted(have.items()) if n and n >= words]

    def heads(self, first: int, cols: List[int], after: int = -1, sided: bool = True) -> List[Dict[int, str]]:
        """What stands above each column (between the lines after and first), in two readings: as it stands, and with a heading that
        spans several columns (Okt/2026 above Soll and Haben) said for each of them. sided: Soll and Haben are debit and credit, each above
        its own column (in a BWA Soll is the plan, and may span)."""
        rows = []
        for r in reversed([r for r in self.order if after < r < first][-8:]):
            row = {c: _text(v) for c, v in self.rows[r].items() if v[0] in ("t", "d") or (v[0] == "n" and re.fullmatch(r"(?:19|20)\d\d", v[1]))}
            if len(self.rows[r]) == 1 and any(len(t) > 40 or _TITLE.search(fold(t)) for t in row.values()):          # (the title, standing where a column begins)
                continue
            row = {c: t for c, t in row.items() if cols and c >= cols[0] and not re.match(r"(?i)\W*(seite|blatt|datum|w[aä]hrung|mandant|berater)\b", t)}
            if any(c in cols for c in row):
                rows.append(row)
        rows.reverse()
        plain = {c: " ".join(row[c] for row in rows if c in row) for c in cols}
        spread: Dict[int, List[str]] = {c: [] for c in cols}
        for row in rows:
            sides = sided and any(re.search(r"\b(soll|haben|debit|credit)\b|^[sh]$", fold(t)) for t in row.values())
            last = ""
            for c in sorted({*cols, *row}):
                last = row.get(c, "" if sides else last)
                if last and c in spread:
                    spread[c].append(last)
        return [plain, {c: " ".join(v) for c, v in spread.items()}]

    def title(self, first: int) -> List[str]:
        return [_text(v) for r in self.order if r < first and r < HEAD_ROWS for _, v in sorted(self.rows[r].items()) if v[0] in ("t", "d")]

    def top(self, first: int, cols: List[int]) -> int:
        """The line the columns' headings begin in (first: none says so)."""
        for r in self.order:
            if r >= first:
                break
            for c, v in self.rows[r].items():
                t = fold(_text(v)) if v[0] == "t" else ""
                if re.match(r"(sach)?(konto|kto|konten)(-?(nr|nummer|bezeichnung|name)?\.?)?$|bezeichnung$|beschriftung$", t) \
                        or c in cols and "liste" not in t and any(rx.search(t) for rx in (_BAL, _OPEN, _SOLL, _HABEN)):
                    return r
        return first


# -- what kind of file --------------------------------------------------------------------------------------------------------
_KIND = [("proof", re.compile(r"wertenachweis|kontennachweis")),
         ("items", re.compile(r"\bopos\b|\bopos-?liste|offene[nr]? ?-?posten|\bop-?listen?\b|faelligkeitsliste|open items")),
         ("susa", re.compile(r"summen-? ?(und|u\.|&|\+|/)? ?salden|saldenliste|\bsusa\b")),
         ("bwa", re.compile(r"betriebswirtschaftliche auswertung|kurzfristige erfolgsrechnung|\bbwa\b"))]


def _kind(sheets: List[_Sheet], name: str) -> str:
    """What the file says it is -- in its title, then in its name --, else what it is built like."""
    top = fold(" · ".join(t for s in sheets for t in s.title(HEAD_ROWS) + [s.name])[:20000])
    first = [(m.start(), k) for k, rx in _KIND for m in [rx.search(top)] if m]
    if first:
        return next(k for k, rx in _KIND if rx.search(top))
    stem = fold(re.sub(r"[_\-]+", " ", name))
    for k, rx in _KIND:
        if rx.search(stem) or (k == "susa" and "summen" in stem and "salden" in stem):
            return k
    if any(s.accounts()[0] is not None for s in sheets):
        return "susa"
    known = sum(1 for s in sheets for r in s.order if bwa_key(s.label(r)))
    return "bwa" if known >= 4 else ""


def read(book: dict, name: str = "", kind: str = "", fixes: Optional[Dict[str, Any]] = None, seen: str = "", first: int = 0) -> dict:
    """_read, within MAX_SECONDS (table_text.Unreadable: it takes longer, or shows more periods than any statement does). first: the month the
    company's business year begins with, where the user said it (year_of)."""
    _due.at, _due.first = time.monotonic() + MAX_SECONDS, first
    try:
        r = _read(book, name, kind, fixes, seen)
        if first and r["assumed"] and r["from"] != r["to"] and not r.get("named"):
            r["assumed"] = False                         # (the user said when its business year begins; "named": the heading says another -- _since)
        return r
    finally:
        del _due.at, _due.first


OWN = ("Konto", "Bezeichnung", "EB-Wert", "Soll", "Haben", "Saldo")          # the one layout Kontor itself writes (warehouse.as_file): nothing in it is to be recognised


def read_own(book: dict) -> dict:
    """A trial balance Kontor wrote itself out of the data warehouse, every line proven there: column by column as it stands, and proven once more --
    no heading, name or sum in it means anything else. table_text.Unreadable: it is no such table."""
    cells = (book.get("sheets") or [{}])[0].get("cells") or {}
    text = lambda r, c: str(cells.get((r, c), ("", "", ""))[1])
    rows = 1 + max((r for r, _ in cells), default=0)
    lines: List[dict] = []
    if tuple(text(0, c) for c in range(len(OWN))) != OWN or rows < 2 or rows > MAX_LINES:
        raise table_text.Unreadable("no table of Kontor's own")
    for r in range(1, rows):
        try:
            a, s, h, b = (int(Decimal(text(r, c)).scaleb(2).to_integral_exact()) for c in (2, 3, 4, 5))
        except (InvalidOperation, ValueError, OverflowError):
            raise table_text.Unreadable("no amount")
        no = text(r, 0)
        if not re.fullmatch(r"\d{1,9}", no) or a + s - h != b or max(map(abs, (a, s, h, b))) > MAX_CENTS:
            raise table_text.Unreadable("a line that does not add up")
        lines.append({"src": "0:%d" % r, "sheet": "", "row": r + 1, "no": no, "name": text(r, 1), "a": a, "b": b})
    zero = [d for d in skr.DIGITS if sum(1 for e in lines if len(e["no"]) <= d and e["b"]) >= 3 and sum(e["b"] for e in lines if len(e["no"]) <= d) == 0]
    chart, digits, sure = skr.recognise([(e["no"], e["name"]) for e in lines], zero)
    out: Dict[str, Any] = {"v": V, "kind": "susa", "from": "", "to": "", "by": "", "assumed": False, "unsure": [], "title": "", "chart": chart, "digits": digits, "digits_sure": sure,
                           "lines": [e for e in lines if len(e["no"]) <= digits], "personal": [e for e in lines if len(e["no"]) > digits]}
    debit, diff = sum(e["b"] for e in out["lines"] if e["b"] > 0), sum(e["b"] for e in out["lines"])
    out["checks"] = {"debit": debit, "credit": debit - diff, "diff": diff, "with_personal": diff + sum(e["b"] for e in out["personal"]), "sums": 0, "sums_equal": 0, "sums_wrong": [],
                     "proven": len(lines), "fixed": 0, "left_out": 0}
    return out


def _read(book: dict, name: str, kind: str, fixes: Optional[Dict[str, Any]], seen: str) -> dict:
    """What a table (table_text, pdf_tables) says as a company's figures. kind: what the user says it is ("": as recognised);
    fixes: what the user said about lines listed as unsure -- {src: {"v": cents, "no": account} | {"out": True}}, and about the whole list
    where it does not tell: "side": what a minus means (1 credit, -1 debit), "columns": which column is the balance (_choices), "sheet": which
    sheet counts. seen: the month the file was loaded in: a business year that ends later is no period yet."""
    written = book.get("source") in ("csv", "pages")     # (read there by the same rules already: what is left as text is unsure)
    every = [_Sheet(i, _sides_read(sh if written else _texts_read(sh))) for i, sh in enumerate(book.get("sheets") or []) if sh.get("cells")]
    sheets = [s for s in every if not s.sh.get("hidden")] or every
    kind = kind if kind in KINDS else _kind(sheets, name)
    out: Dict[str, Any] = {"v": V, "kind": kind, "from": "", "to": "", "by": "", "assumed": False, "unsure": [], "checks": {},
                           "title": _said([t for s in sheets[:1] for t in s.title(8)])}
    if scanned(book):
        out["scan"] = True
    money = _money(sheets) if kind else ""
    if money:                                            # figures in thousands are rounded, those in dollars are no euros: none counts
        out.update(_period([t for s in sheets[:1] for t in s.title(8)], [], name), money=money, empty=True, lines=[], personal=[], chart="", digits=4, cols=[], rows=[],
                   checks={"debit": 0, "credit": 0, "diff": 0, "with_personal": 0, "sums": 0, "sums_equal": 0, "sums_wrong": []})
    elif kind:
        import open_items                                # (it is built on what stands here)
        {"susa": _susa, "bwa": _bwa, "proof": _proof, "items": open_items.read}[kind](sheets, name, out, _Fixes(fixes), book.get("source") == "pages")
    out.pop("end", None); out.pop("begin", None)
    if out.pop("year", False) and seen and out["to"] > seen:
        out.update({"from": "", "to": "", "by": "", "assumed": False})
    return out


_THOUSANDS = re.compile(r"\b[tk][ .-]?(?:eur(?:o|os)?\b|€)|\btsd\b\.? ?(?:eur|€)|\btausend ?(?:eur|€)|\bmio\.? ?(?:eur|€)|\bmillionen (?:eur|€)|\b(?:in|je|x|mal) (?:tsd\b|tausend|1[. ]?000\b|t€)"
                        r"|(?:eur|€) ?(?:['’‘´`.]|in )?0?00\b(?! ?\d)|(?:['’‘´`]|^|\()000s? ?(?:eur|€)|\b1[. ]000 ?(?:eur|€)\)")
_CODES = "usd|chf|gbp|dkk|sek|nok|pln|czk|huf|ron|try|jpy|cny|dm"
_FOREIGN = re.compile(r"(?:waehrung|whrg|whg|betraege|werte|angaben|alle)\b[^|]{0,14}?\b(%s)\b|\bin (us-?dollar|usd|chf|gbp|schweizer franken)\b" % _CODES)
_HEADED = re.compile(r"^\W*(?:%s)\W*$|(?:saldo|soll|haben|betrag|wert|eb|ist|bestand|umsatz|summe|\d{4})\b[^|]*?\b(%s)\W*$" % (_CODES, _CODES))          # (a column's heading: Saldo CHF, USD)


def _money(sheets: List[_Sheet]) -> str:
    """The unit a file says its figures are in, where that is not whole euros: "TEUR", "USD"; "" else."""
    for s in sheets:
        for r in s.order[:HEAD_ROWS]:
            head = not any(v[0] in ("n", "m") and v[1] != "0" and not re.fullmatch(r"(?:19|20)\d\d", v[1]) for v in s.rows[r].values())          # (no line of figures)
            t = fold(" | ".join(v[1][:200] for v in s.rows[r].values() if v[0] == "t"))
            if _THOUSANDS.search(t):
                return "TEUR"
            m = _FOREIGN.search(t)
            if m:
                return (m.group(1) or m.group(2)).upper()
            for c, v in s.rows[r].items():               # (a column of its own: Währg | USD)
                if v[0] != "t":
                    continue
                f = fold(v[1])
                m = _HEADED.search(f) if head and len(f) <= 60 else None
                if m and (m.group(1) or v[1].strip(" ()[]").isupper()):
                    return (m.group(1) or f.strip(" ()[].")).upper()
                if re.match(r"^(waehr|whrg|whg|currency)", f):
                    said = {_text(s.rows[q].get(c)).upper() for q in s.order if q > r and s.rows[q].get(c)}
                    other = sorted(x for x in said if re.fullmatch(r"[A-Z]{3}", x) and x != "EUR")
                    if other:
                        return other[0]
    return ""


def scanned(book: dict) -> bool:
    """Its words were recognised from a picture: a digit may be misread, however clear it looks."""
    return bool(book.get("scan") or (book.get("how") or {}).get("ocr"))


def _said(title: List[str]) -> str:
    """What the file says above its table: the company, the kind, the period (shown, and compared with the areas' names)."""
    return " · ".join(dict.fromkeys(t for t in title if t))[:400]


class _Fixes:
    def __init__(self, fixes: Optional[Dict[str, dict]]) -> None:
        self.by = fixes if isinstance(fixes, dict) else {}
        self.side = self.by.get("side") if self.by.get("side") in (1, -1) else 0

    def of(self, src: str) -> Optional[dict]:
        f = self.by.get(src)
        return f if isinstance(f, dict) and (f.get("out") or isinstance(f.get("v"), int)) else None


def _add_unsure(out: dict, line: dict) -> None:
    if len(out["unsure"]) >= MAX_UNSURE:
        out["more_unsure"] = out.get("more_unsure", 0) + 1
    else:
        out["unsure"].append(line)


def _unsure(out: dict, s: _Sheet, r: int, why: str, no: str = "", name: str = "", col: Optional[int] = None, **more: Any) -> None:
    """A line (or, in a statement of values, one of its cells) the user has to look at."""
    if len(out["unsure"]) >= MAX_UNSURE:
        out["more_unsure"] = out.get("more_unsure", 0) + 1
        return
    at = s.where(r)
    if col is not None:
        at["src"] += ":%d" % col
    cells = [s.rows[r].get(col)] if col is not None else [s.rows[r][c] for c in sorted(s.rows[r])]
    said = [t for t in (re.sub(r"\s+", " ", (c[2] or c[1]) if c else "").strip() for c in cells) if t and t not in (no, name.strip())]          # (what stands there but its number and name)
    out["unsure"].append({**at, "no": no, "name": name[:120], "why": why, "text": " | ".join(said)[:200], **more})


# -- the trial balance --------------------------------------------------------------------------------------------------------
_OPEN = re.compile(r"\beb\b|eb-?wert|eroeffnung|anfangs(bestand|saldo|wert)|\banfang\b|saldo ?vortrag|\bvortrag|opening|vormonat|vorperiode|\balte[rn]? saldo|sald[oi] alt\b|sald[oi] vor\b")
_BAL = re.compile(r"\bsaldo\b|\bsalden\b|\bsaldi\b|saldo$|saldo |end(bestand|saldo|wert)|schluss(bestand|saldo)|balance")
_NET = re.compile(r"(?<!vor)monatssaldo|\bmonats? saldo|sald[oi] (des |im )?(monats?|berichts\w*|laufende\w*)\b(?!.*(kum|jahr))|perioden-?saldo|sald[oi] (?:der |des |im )?(?:\w*periode|\w*zeitraums?)\b(?! ?\d)|verkehrssaldo|umsatzsaldo|bewegung")
_SOLL = re.compile(r"\bsoll\b|\bdebit\b|^s$|\bbelastung")
_HABEN = re.compile(r"\bhaben\b|\bcredit\b|^h$|\bgutschrift")
_AKTIVA, _PASSIVA = re.compile(r"\baktiva\b|\baktiv\b"), re.compile(r"\bpassiva\b|\bpassiv\b")          # (DATEV: EB-Wert Aktiva, EB-Wert Passiva)
_CUMULATED = re.compile(r"kum\b|kumul|aufgelaufen|jahres|\bjahr\b|\bjvz\b|\bbis\b|gesamt|01\.01\.|per\. ?1 ?-")
_CURRENT = re.compile(r"kum\b|kumul|aufgelaufen|jahressaldo|gesamt|\bneu|aktuell|\bend|schluss")
_MONTHLY = re.compile(r"\bmonats?|\bmvz\b|berichts(monat|zeitraum|periode)|\blfd\b|laufend")
_FLOW = re.compile(r"umsatz|umsaetze|verkehr|\bjvz\b|\bmvz\b|bewegung|\bsummen?\b|buchung|\binkl|einschl")          # (what was booked, no balance)
_OTHER = re.compile(r"%|prozent|anteil|abweich|veraend|differenz|vorjahr|\bvj\b|\bplan|budget|menge|anzahl|steuerschl|ust-?s|fremdwaehrung|\bfw\b|waehrungsbetrag|in waehrung|\bkurs\b|kostenst|\bkst\b|\bzeile\b|funktion|\bblatt\b")
_SURE_NAMES = re.compile(r"^erloes|umsatzerloes|gezeichnetes kapital|stammkapital|wareneingang|gehaelter|^loehne|abschreibung")       # (never on the other side)
_DEBIT_NAMES = re.compile(r"^kasse\b|forderung|wareneingang|gehaelter|^loehne|^miete\b|abschreibung|vorsteuer|buerobedarf|^porto|^telefon")
_CREDIT_NAMES = re.compile(r"erloes|gezeichnetes kapital|verbindlichkeit|rueckstellung|^umsatzsteuer|gewinnvortrag|stammkapital")


class _Column:
    """A column of amounts, with the column of marks (S/H) that belongs to it."""

    def __init__(self, s: _Sheet, c: int, mark: Optional[int], lines: Iterable[int]) -> None:
        self.s, self.c, self.mark = s, c, mark
        cells = [s.rows[r].get(c) for r in lines]
        self.minus = any(v is not None and v[0] == "n" and v[1].startswith("-") for v in cells)
        full = [v for v in cells if v is not None and v[1].strip("-0. SH")]
        said = [v for v in full if v[0] == "m"]
        credits = bool(said) and len(full) - len(said) >= 3 and all(v[1].endswith(" H") for v in said)          # (only the credits say it: a figure without is a debit)
        self.sided = 2 * len(said) >= max(1, len(full)) or credits         # (S and H said in the cells themselves)
        self.every = self.sided and not credits
        self.signed = mark is not None or self.sided or self.minus
        some = [v for v in cells if v is not None and v[0] == "n" and v[1].strip("-0.")]
        self.tally = (sum(v[1].startswith("-") for v in some), len(some))              # (figures below nought, figures -- with those of the pages before: follow)

    @property
    def turned(self) -> bool:
        """Every figure negative: credits written as what they are."""
        return self.tally[1] >= 3 and self.tally[0] == self.tally[1]

    def follow(self, before: "_Column") -> None:
        """The same column of the page before: how a list writes its credits, all of it says -- a last page may hold just one, or none: where
        a minus says it before, a figure without one is a debit here as well."""
        self._as(before)
        self.tally = (self.tally[0] + before.tally[0], self.tally[1] + before.tally[1])

    def _as(self, other: "_Column") -> None:
        if other.minus and self.mark is None:
            self.minus = self.signed = True

    def at(self, r: int) -> Optional[int]:
        v = cents(self.s.rows[r].get(self.c))
        if v and (self.every if self.s.rows[r][self.c][0] != "m" else self.mark is not None):          # (no side where the others have theirs, or two of them)
            raise Bad()
        if v is None or self.mark is None or v == 0:
            return v
        side = _MARKS.get(fold(_text(self.s.rows[r].get(self.mark))))
        if side is None or v < 0:
            raise Bad()
        return side * v


Pair = Tuple[_Column, Optional[_Column]]                 # (one column with its sign, None) or (debit, credit)


def _pair_at(p: Pair, r: int, balance: bool = False) -> Optional[int]:
    """What stands there, debit positive. balance: a negative figure on one side of a balance is nothing anybody can read."""
    if p[1] is None:
        return p[0].at(r)
    a, b = _side_at(p[0], r), _side_at(p[1], r)
    if a is None and b is None:
        return None
    a, b = a or 0, -(b or 0) if p[1].turned and not p[0].turned else b or 0
    if balance and (a < 0 or b < 0):
        raise Bad()
    return a - b


def _side_at(col: _Column, r: int) -> Optional[int]:
    """A figure of a debit or credit column as an amount on that side. One marked for the other side (500,00 H under Soll) is Bad;
    a negative one takes back (a correction)."""
    v = col.at(r)
    if v is not None and (col.mark is not None or col.s.rows[r][col.c][0] == "m"):
        raise Bad()
    return v


class _Layout:
    """Which columns are the opening balance (and one more to add to it: the months before), the debit and credit booked since, the
    balance."""

    def __init__(self, opening: Optional[Pair], move: Optional[Pair], bal: Optional[Pair], flip: int = 1, more: Optional[Pair] = None) -> None:
        self.opening, self.move, self.bal, self.flip, self.more = opening, move, bal, flip, more
        self.beside: List[Pair] = []                     # what was booked besides (where it does not prove the balance, or proves it just as well): a line with no balance at all is then no nought
        self.ok = self.count = self.told = self.held = 0

    def parts(self) -> List[Optional[Pair]]:
        return [self.opening, self.more, self.move, self.bal]

    def columns(self) -> List[_Column]:
        return [c for p in self.parts() if p for c in p if c]

    def line(self, r: int) -> Tuple[str, Optional[int]]:
        """("", balance in cents) when the line is certain, else (why not, None): figure, sum, side."""
        try:
            os = [_pair_at(p, r) or 0 for p in (self.opening, self.more) if p]
            m = _pair_at(self.move, r) if self.move else 0
            b = _pair_at(self.bal, r, True) if self.bal else None
        except Bad:
            return "figure", None
        m = m or 0
        o = sum(v * (self.flip if p[1] is None else 1) for v, p in zip(os, [p for p in (self.opening, self.more) if p]))
        o_sure = self.opening is None or self.opening[1] is not None or self.opening[0].signed
        b_sure = self.bal is None or self.bal[1] is not None or self.bal[0].signed
        if self.bal is None:
            return ("side", None) if o and not o_sure else ("", o + m)
        if b is None and self.beside and not o + m and self._booked(r):
            return "sum", None
        b = b or 0
        if self.bal[1] is None:
            b *= self.flip
        if self.move is None:
            return ("side", None) if b and not b_sure else ("", b)
        fits = {x + m for x in ({o} if o_sure else {o, -o}) if x + m == b or (not b_sure and x + m == -b)}
        return ("", fits.pop()) if len(fits) == 1 else ("side" if fits else "sum", None)

    def prove(self, lines: List[int]) -> "_Layout":
        """How many of the lines (with something in them) hold -- and how many of the telling ones, where every part has a figure."""
        self.ok = self.count = self.told = self.held = 0
        _in_time()
        for r in lines:
            why, b = self.line(r)
            if b == 0 and not why and self.move and self._empty(r):
                continue
            self.count += 1
            self.ok += not why
            if self.move and all(any(c.s.rows[r].get(c.c, ("", "0", ""))[1].split(" ")[0].strip("-0.") for c in p if c) for p in self.parts() if p):
                self.told += 1
                self.held += not why
        return self

    def _booked(self, r: int) -> bool:
        try:
            return any(_pair_at(p, r) for p in self.beside)
        except Bad:
            return True

    def said(self, r: int) -> Optional[int]:
        """The figure of a balance whose side nobody can tell, to look at."""
        try:
            return abs(_pair_at(self.bal, r) or 0) if self.bal else None
        except Bad:
            return None

    def _empty(self, r: int) -> bool:
        return all((c.s.rows[r].get(c.c) or ("n", "0", ""))[1] in ("0", "-", "") for c in self.columns())

    def proven(self) -> bool:
        """Its lines prove it: opening + debit - credit = balance on most of them, and on most of those that tell. Without an opening
        balance on nearly all: that a cost has none is no proof for the bank."""
        if self.move is None or self.bal is None or self.ok < 3:
            return False
        if self.opening is None:
            return self.ok >= 0.9 * self.count
        return self.ok >= 0.6 * self.count and (self.held >= 0.6 * self.told if self.told >= 4 else self.count - self.ok <= max(1, 0.1 * self.count))


def _pairs(cols: List[_Column], head: Dict[int, str]) -> List[Pair]:
    """Debit and credit side by side among the columns, by their headings."""
    out: List[Pair] = []
    for i, c in enumerate(cols[:-1]):
        a, b = fold(head.get(c.c, "")), fold(head.get(cols[i + 1].c, ""))
        if any(x.search(a) and not y.search(a) and y.search(b) and not x.search(b) for x, y in ((_SOLL, _HABEN), (_AKTIVA, _PASSIVA))):
            out.append((c, cols[i + 1]))
    return out


def _dated(text: str, when: dict) -> Tuple[str, str]:
    """What a column's heading says about time, as (how, up to when): "day" (31.10.2026), "month" (Okt 2026, Saldo Okt, Per. 10), "range"
    (Jan - Okt, Per. 1 - 10), "year" (Saldo 2026), "start" (01.01.2026, 1.1.: what stood the day before), "odd" (a day within a month);
    ("", "") nothing. A month without a year is of the file's; when that is not known either, only how is said."""
    seen, t = periods(text), _PRINTED.sub(" ", fold(text)[:400])
    if seen:
        last = max(seen, key=lambda p: (p[1], p[2] == "range"))
        return last[2], last[1]
    year = (when["to"] or "")[:4]
    mine = lambda n: ym(int(year) - (n > int(when["to"][5:])), n) if year else ""
    m = re.search(r"(?<![\d.])0?1\.\s?0?(\d{1,2})\.\s?%s?(?!\s?\d)" % _Y, t)
    if m and 1 <= int(m.group(1)) <= 12:
        y = m.group(2) or (mine(int(m.group(1))) or "")[:4]
        return "start", shift("%s-%02d" % (y, int(m.group(1))), -1) if y else ""
    if re.search(r"(?<![\d.])\d{1,2}\.\s?\d{1,2}\.", t):
        return "odd", ""
    m = re.search(r"(?<!\d)((?:19|20)\d\d)(?!\d)", t)
    if m:
        return "year", m.group(1) + "-12"
    names = _month_names(t)
    if names:
        return "range", mine(names[0][1])
    m = re.search(r"\bper(?:iode|\.)? ?(?:(\d{1,2}) ?- ?)?(\d{1,2})\b", t)
    if m and 1 <= int(m.group(2)) <= 12:
        return "range" if m.group(1) else "month", mine(int(m.group(2)))
    m = re.search(r"\b%s\b" % _M, t)
    return ("month", mine(_MONTHS[m.group(1)[:3]])) if m else ("", "")


class _Said:
    """What the headings of a sheet's columns say, in one of their readings: the balances, the opening ones, what was booked."""

    def __init__(self, cols: List[_Column], head: Dict[int, str], when: dict) -> None:
        self.head, self.when = head, when
        self.to = "" if when.get("year") else when["to"]
        said = self.said = {c.c: fold(head.get(c.c, "")) for c in cols}
        self.dated = {c.c: _dated(head.get(c.c, ""), when) for c in cols}
        use = [c for c in cols if not _OTHER.search(said[c.c])]
        first = self.to or (when["from"] if when.get("year") else "")

        def before(c: _Column) -> bool:                  # a balance of before: what the period began with
            how, e = self.dated[c.c]
            return how == "start" or bool(first and e and e < first)
        is_bal = lambda c: bool(_BAL.search(said[c.c]))
        is_net = lambda c: bool(_NET.search(said[c.c])) or is_bal(c) and bool(_TURNOVER.search(said[c.c])) and not _INCLUDED.search(said[c.c])
        is_open = lambda c: bool(_OPEN.search(said[c.c])) or is_bal(c) and not is_net(c) and before(c)
        both = lambda t: not _AKTIVA.search(t) and not _PASSIVA.search(t) and bool(_SOLL.search(t)) == bool(_HABEN.search(t))         # (Saldo S/H, Saldo: one column with its sign)
        opens, bals = [c for c in use if is_open(c)], [c for c in use if is_bal(c) and not is_open(c) and not is_net(c)]
        nets = [c for c in use if is_net(c) and not is_open(c)]
        alone = lambda some: _pairs(some, head) + [(c, None) for c in some if both(said[c.c])]
        self.opens: List[Pair] = alone(opens)
        self.bals: List[Pair] = alone(bals)
        self.nets: List[Pair] = alone(nets)
        paired = {c.c for p in self.nets for c in p if c}
        self.halves: List[Pair] = [(c, None) for c in nets if c.c not in paired]          # (Saldo Monat Soll, its Haben without a figure anywhere: no column)
        rest = [c for c in use if not is_open(c) and not is_bal(c)]
        self.moves: List[Pair] = _pairs(rest, head)[:6]
        self.booked = [c for c in rest if _SOLL.search(said[c.c]) or _HABEN.search(said[c.c])]          # (also one of the two alone, the other without a figure anywhere)
        known = {c.c for p in self.opens + self.bals for c in p if c}
        self.whole = all(c.c in known for c in opens + bals)          # (every column headed as a balance found its place)
        self.plain: List[Pair] = [(c, None) for c in rest if both(said[c.c]) and not is_net(c)]          # (one column of figures, headed by a date, a word, nothing)

    def text(self, p: Pair) -> str:
        return " ".join(self.said[c.c] for c in p if c)

    def on(self, p: Pair) -> Tuple[str, str]:
        return self.dated[p[0].c]

    def span(self, m: Pair, lines: List[int]) -> str:
        """Whether what was booked is that of the "year" so far or of the "month" alone: by its heading, by the balance of the month beside it that
        is just what was booked, else by the file's title; "" when none says."""
        t, how, w = self.text(m), self.on(m)[0], self.when
        if _CUMULATED.search(t) or how == "range":
            seen = [p for p in periods(self.head.get(m[0].c, "")) if p[2] == "range"]
            return "month" if seen and all(p[0] == p[1] for p in seen) else "year"
        if _MONTHLY.search(t) or how in ("month", "day") or any(re.search(r"monat|\bmvz\b", self.text(n)) and _alike(n, m, lines, abs) for n in self.nets + self.halves):
            return "month"
        if not w["to"] or w.get("year") or w.get("end") or w["assumed"]:
            return ""
        return "year" if w["from"] != w["to"] else "month"

    def since(self, o: Pair, lines: List[int]) -> frozenset:
        """What an opening balance stands before: the "year" (the accounts of the year's result have none then), the "month"; empty when nobody
        can tell."""
        t, e, w, to = self.text(o), self.on(o)[1], self.when, self.to
        out = set()
        if e:
            first = w["from"] if to and not w["assumed"] and w["from"] != to else year_of(to) if to else shift(e, 1)
            out |= {"month"} if to and e == shift(to, -1) else set()
            out |= {"year"} if e == shift(first, -1) and first[5:] in ("01", w["from"][5:]) else set()
        elif re.search(r"vormonat|vorperiode", t):
            out = {"month"}
        elif _BEGIN.search(t):
            out = {"year"}
        return frozenset() if "year" in out and _results(o, lines) else frozenset(out)

    def ways(self) -> List[_Layout]:
        """Every way to read the balance from these columns, for the user to choose from: the likely ones first."""
        some = [_Layout(None, None, p) for p in self.bals + self.plain[:6]]
        some += [_Layout(o, m, None) for o in self.opens[:4] + self.bals[:3] for m in self.moves[:4]]
        return some + [_Layout(None, None, p) for p in self.nets[:3] + self.opens[:3] + self.moves[:4]]

    def proofs(self, bal: Pair, lines: List[int]) -> Optional[_Layout]:
        """The layout whose lines prove that this is the balance: an opening one (whatever it is headed) + debit - credit = it, where without the
        opening one it does not hold as often."""
        some = lines if len(lines) <= 300 else lines[::len(lines) // 200]          # (a long list: tried on lines from all of it, the best then on every one)
        ahead = self.opens[:4] + [p for p in self.bals[:4] + self.plain[:3] if p[0].c != bal[0].c]
        opens: List[Tuple[Pair, Optional[Pair]]] = [(o, None) for o in ahead] + [(a, b) for i, a in enumerate(self.opens[:4]) for b in self.opens[i + 1:4] if a[0].c != b[0].c]
        tried = []
        for m in self.moves[:4]:
            bare = _Layout(None, m, bal).prove(some).ok
            tried += [x for o, more in opens if not self._later(o, bal) for flip in (1, -1) for x in [_Layout(o, m, bal, flip, more).prove(some)] if x.ok > bare and x.proven()]
        tried.sort(key=lambda x: (x.ok, x.flip), reverse=True)
        good = [x for x in tried[:3] if some is lines or x.prove(lines).proven()]
        if not good:
            return None
        # (in January the month's columns and the year's prove it alike -- on this page; on the next, customers and suppliers may have the year's alone)
        best = max(good, key=lambda x: (x.ok, x.flip, self.on(x.move)[0] == "range" or bool(_CUMULATED.search(self.text(x.move)))))
        best.beside = [x.move for x in tried if x.move is not best.move and x.opening is best.opening and x.more is best.more and x.flip == best.flip]
        return best

    def adds_up(self, bal: Pair, lines: List[int]) -> Optional[_Layout]:
        """The layout the headings mean -- the opening balance, all that was booked since, this balance -- where its lines hold, but too many
        do not for a proof (a short list, several figures misread): then each has to add up by itself, none counts as it stands."""
        some = []
        for o in self.opens[:4]:
            for m in self.moves[:4]:
                span = self.span(m, lines)
                if span and (span in self.since(o, lines) or span == "month" and (self.to or self.on(m)[1]).endswith("-01") and "year" in self.since(o, lines)):
                    bare = _Layout(None, m, bal).prove(lines).ok
                    some += [x for flip in (1, -1) for x in [_Layout(o, m, bal, flip).prove(lines)]
                             if x.ok > bare and x.ok >= 0.6 * x.count and x.held >= 2 and 3 * x.held >= x.told]
        return max(some, key=lambda x: (x.ok, x.flip)) if some else None

    def _later(self, o: Pair, bal: Pair) -> bool:
        """Whether a balance is of a day after another one (the Saldo 2026 beside the Saldo 2025 of the year before): then it opens nothing."""
        (a, x), (b, y) = self.on(o), self.on(bal)
        return any(o is p for p in self.bals) and a == b and bool(x and y) and x > y

    def balance(self, lines: List[int]) -> Tuple[Optional[_Layout], bool]:
        """(the layout of the one balance that is the period's, whether that is certain by itself -- proven by the lines, or the capital stands
        in it); (None, False) when the headings and the figures leave a doubt."""
        strong = lambda p: 2 if _CURRENT.search(self.text(p)) or self.on(p)[0] in ("day", "year") else 1 if not self.on(p)[0] else 0
        some: List[Pair] = []
        for p in sorted(self.bals, key=strong, reverse=True)[:8]:
            if not any(_alike(p, q, lines) for q in some):
                some.append(p)
        proven = [(p, x) for p in some[:4] for x in [self.proofs(p, lines)] if x]
        if len(proven) > 1:                              # (read backwards, with the other sign, the same lines hold as well: the accounts' names say which way it goes)
            fits = [(p, x) for p, x in proven if _by_names(x, lines)]
            proven = fits or proven
        pick, doubt = self._headed(some, strong, lines)
        if proven and (pick is None or not any(p is pick for p, _ in proven)):          # the figures say another one than the headings, or say it alone
            if len(proven) > 1 or pick is not None and not doubt and not any(o is not None and o[0].c == pick[0].c for o in (proven[0][1].opening, proven[0][1].more)):
                return None, False
            return proven[0][1], True
        if pick is None or doubt and not proven or self.on(pick)[0] == "odd" and not proven:
            return None, False
        for p, x in proven:
            if p is pick:
                return x, True
        stands = _capital(pick, lines)
        if stands is False or not self.whole:            # the capital is listed, and has none: what was booked, no balance
            return None, False
        adds = self.adds_up(pick, lines)
        if adds is not None:
            return adds, True
        booked = [x for m in self.moves for x in [_Layout(None, m, pick).prove(lines)] if x.proven() or x.ok == x.count and x.ok]
        # (debit and credit under one another's heading, or only one of the two a column: where the other stays empty)
        if not self.to and self.on(pick)[1] and any(c.c > pick[0].c for c in [m[0] for m in self.moves] + self.booked):
            return None, False                           # (Saldo 30.09.2026, then debit and credit, in a file that names no month: what the month after began with?)
        if stands is None and (booked or not strong(pick)):          # every balance is what was booked: of the month alone? without what was before?
            return None, False
        if booked and _capital(booked[0].move, lines):
            return booked[0], True                       # (what was booked holds the opening balances: the capital stands in it as well)
        only = _Layout(None, None, pick)
        only.beside = self.moves[-1:]
        return only.prove(lines), bool(stands)

    def _headed(self, some: List[Pair], strong: Any, lines: List[int]) -> Tuple[Optional[Pair], bool]:
        """The one balance the headings say is the period's, and whether they leave a doubt."""
        top = [p for p in some if strong(p) == 2]
        plain, weak = [p for p in some if strong(p) == 1], [p for p in some if strong(p) == 0]
        ends = lambda ps: [self.on(p)[1] for p in ps]
        if len(top) > 1:
            fits = [p for p in top if self.to and self.on(p) in (("day", self.to), ("year", self.to[:4] + "-12"))] if not all(ends(top)) else [p for p in top if self.on(p)[1] == max(ends(top))]
            top = fits if len(fits) == 1 else top
        if len(top) == 1:
            how, e = self.on(top[0])
            loose = bool(e) and not self.to and not _CURRENT.search(self.text(top[0])) and bool(plain or weak)          # (Saldo beside Saldo 31.12.2025: which is now?)
            return top[0], loose or bool(e and self.to and how == "day" and e > self.to)
        if top or len(plain) > 1 or not some:
            return None, True
        if plain:
            return plain[0], any(_capital(p, lines) is not False for p in weak)
        last = [p for p in weak if self.on(p)[1] == max(ends(weak))] if all(ends(weak)) else weak
        return (last[0], any(_capital(p, lines) is not True for p in weak) if len(weak) > 1 else False) if len(last) == 1 else (None, True)


_BEGIN = re.compile(r"\beb\b|eb-?wert|eroeffnung|anfang|vortrag|opening|beginn")
_TURNOVER = re.compile(r"umsatz|umsaetze|verkehr|\bjvz\b|\bmvz\b|bewegung")
_INCLUDED = re.compile(r"\binkl|einschl")
_CAPITAL = re.compile(r"gezeichnetes kapital|stammkapital|grundkapital|kommanditkapital|festkapital|kapitalruecklage")          # accounts nothing is booked on for years
_RESULT = re.compile(r"^erloes|umsatzerloes|^wareneingang|gehaelter|^loehne|^abschreibung(?!.*kumul)")          # accounts that begin each year at nothing


def _lines_named(s: _Sheet, lines: List[int], rx: Any) -> List[int]:
    """The lines whose account is called so."""
    if rx.pattern not in s.named:
        s.named[rx.pattern] = {r for r in s.order if rx.search(re.sub(r"^[\d\s]+", "", fold(s.label(r))))}
    return [r for r in lines if r in s.named[rx.pattern]]


def _capital(p: Pair, lines: List[int]) -> Optional[bool]:
    """Whether the capital stands in a column: True -- these are balances: nothing is booked on it for years --, False -- it is listed and has
    none: what was booked, no balance --, None: it is not listed (or not to be read)."""
    seen = None
    for r in _lines_named(p[0].s, lines, _CAPITAL):
        try:
            if _pair_at(p, r):
                return True
        except Bad:
            return None
        seen = False
    return seen


def _results(p: Pair, lines: List[int]) -> bool:
    """Whether an account of the year's result has a figure in what is headed as an opening balance: then it is another year's, or a month's."""
    try:
        return any(_pair_at(p, r) for r in _lines_named(p[0].s, lines, _RESULT))
    except Bad:
        return True


def _by_names(lay: _Layout, lines: List[int]) -> bool:
    """Whether the balances stand on the side their accounts' names say: revenue in credit, wages in debit."""
    good, bad = _votes((fold(lay.bal[0].s.label(r)), b) for r in lines for why, b in [lay.line(r)] if b)
    return good > bad


def _votes(some: Iterable[Tuple[str, int]]) -> List[int]:
    """How many balances (name, cents) stand on the side their names say, how many on the other: the names that are never on the other side
    three times."""
    votes = [0, 0]
    for f, b in some:
        side = 1 if _DEBIT_NAMES.search(f) and not _CREDIT_NAMES.search(f) else -1 if _CREDIT_NAMES.search(f) and not _DEBIT_NAMES.search(f) else 0
        if side and b:
            votes[(b > 0) != (side > 0)] += 3 if _SURE_NAMES.search(f) else 1
    return votes


def _alike(a: Pair, b: Pair, lines: List[int], by: Any = int) -> bool:
    try:
        return all(by(_pair_at(a, r) or 0) == by(_pair_at(b, r) or 0) for r in lines)
    except Bad:
        return False


class _Reading:
    """How a sheet's columns are read: the layout; ask: only the user can say whether it is that one (why the headings leave it open);
    weak: it holds only if the whole list does; sure: the lines prove it, not the headings alone. said: what the headings say (of when)."""

    def __init__(self, lay: Optional[_Layout], ask: bool = False, weak: bool = False, choices: Iterable[_Layout] = (), sure: bool = False, said: Optional[_Said] = None) -> None:
        self.lay, self.ask, self.weak, self.choices, self.sure, self.said = lay, ask, weak, list(choices), sure, said

    def tells(self) -> Optional[set]:
        """The columns whose headings say of when the figures are: the balance, and what was booked -- never an opening balance's, last year's."""
        if self.said is None:
            return None
        lay = None if self.ask else self.lay
        return {c.c for p in self.said.moves + ([p for p in (lay.move, lay.bal) if p] if lay else []) for c in p if c}

    def after(self) -> List[str]:
        """The months the opening balances are of: the list goes on after them."""
        lay = None if self.ask else self.lay
        return [e for p in (lay.opening, lay.more) if p for e in [self.said.on(p)[1]] if e] if lay and self.said else []

    def on(self) -> str:
        """The month the heading of the balance says; "" for none, or a year alone."""
        how, e = self.said.on(self.lay.bal) if self.said and self.lay and not self.ask and self.lay.bal else ("", "")
        return e if how in ("day", "month", "range") else ""


def _read_columns(cols: List[_Column], heads: List[Dict[int, str]], lines: List[int], when: dict) -> _Reading:
    """Which columns say the balance -- by the headings, proven by the lines where they can be; never by guessing: a list that shows
    several balances, or only what was booked, is asked about (choices)."""
    every = [_as_said(_Said(cols, head, when), lines) for head in heads]
    # (as it stands, or a heading said for the columns under it: the one the lines prove, else the one without a doubt)
    found = [x for x in every if x is not None]
    single = [_Layout(None, None, (c, None)) for c in cols]
    if found:
        best = max(found, key=lambda x: (x.sure and not x.ask, not x.ask))
        if best.ask:
            best.choices = [c for x in found for c in x.choices] or single
        return best
    if any(t for head in heads for t in head.values()):  # headed as something else (last year's, a plan): no balance
        return _Reading(None, True, choices=single)
    if len(cols) == 1:
        return _Reading(single[0].prove(lines), _capital((cols[0], None), lines) is False, choices=single, sure=bool(_capital((cols[0], None), lines)))
    lay, doubt = _by_sums(cols, lines)
    return _Reading(None, True, choices=single) if lay is None or doubt else _Reading(lay, sure=True)


def _as_said(said: _Said, lines: List[int]) -> Optional[_Reading]:
    ask = _Reading(None, True, choices=said.ways(), said=said)
    if said.bals:
        lay, sure = said.balance(lines)
        return _Reading(lay, sure=sure, said=said) if lay else ask
    if said.opens and said.moves:                        # no balance, but what it is made of -- where each says it is the year's, or the month's
        fits = [_Layout(o, m, None) for o in said.opens for m in said.moves if said.span(m, lines) in said.since(o, lines) and not _INCLUDED.search(said.text(m))]
        if fits and said.whole and all(x.line(r) == fits[0].line(r) for x in fits[1:] for r in lines):
            return _Reading(fits[0].prove(lines), sure=bool(_capital(fits[0].opening, lines)), said=said)
        return ask
    if said.moves:
        only = said.moves[0]
        if len(said.moves) == 1 and not said.nets and not _FLOW.search(said.text(only)) and not said.on(only)[0] and not _MONTHLY.search(said.text(only)) \
                and _one_sided(only, lines) and _capital(only, lines):
            return _Reading(_Layout(None, None, only).prove(lines), weak=True, choices=said.ways(), said=said)      # each account on one side: balances in two columns -- when the whole list balances
        return ask
    if not said.plain:
        return ask if said.nets or said.opens else None
    stands = [_capital(p, lines) for p in said.plain]
    if len(said.plain) == 1:
        only, how = said.plain[0], said.on(said.plain[0])[0]
        if said.nets or said.opens or _FLOW.search(said.text(only)) or how in ("odd", "start") or said.to and "" < said.on(only)[1] < said.to \
                or stands[0] is False or stands[0] is None and how in ("month", "range"):
            return ask
        return _Reading(_Layout(None, None, only).prove(lines), sure=bool(stands[0]), said=said)
    ends = [said.on(p)[1] for p in said.plain]
    if all(ends) and len(set(ends)) == len(ends) and all(x is not False for x in stands) and (all(stands) or all(said.on(p)[0] == "day" for p in said.plain)) \
            and not (said.to and max(ends) != said.to):          # a column per month: balances, where the capital stands in each
        return _Reading(_Layout(None, None, said.plain[ends.index(max(ends))]).prove(lines), sure=all(stands), said=said)
    return ask if any(said.said.values()) else None


def _one_sided(p: Pair, lines: List[int]) -> bool:
    try:
        return not any(p[0].at(r) and p[1] and p[1].at(r) for r in lines)
    except Bad:
        return False


def _by_sums(cols: List[_Column], lines: List[int]) -> Tuple[Optional[_Layout], bool]:
    """No heading says which column is which: the one order of columns under which the lines add up -- nine in ten of them, and three at
    least with a figure in every part (to the cent: never by chance). (None, False) when there is none; True: two orders do, and give
    other balances -- or the list has more columns than the order takes, and no opening balance among them."""
    some, best, n = lines[:400], [], len(cols)
    if n > 9:
        return None, False
    for d in range(n - 1):
        for c in range(d + 1, n):
            for b in range(c + 1, n):
                for o in [None] + list(range(d)):
                    for flip in (1, -1):
                        lay = _Layout((cols[o], None) if o is not None else None, (cols[d], cols[c]), (cols[b], None), flip).prove(some)
                        if lay.ok >= 3 and lay.ok >= 0.9 * lay.count and lay.held >= 3:
                            best.append(lay)
    if not best:
        return None, False
    top = max(best, key=lambda x: (x.ok, x.opening is not None, x.flip))
    other = any(x.ok == top.ok and x.bal and top.bal and x.bal[0].c != top.bal[0].c and not _alike(x.bal, top.bal, some) for x in best)
    return top.prove(lines), other or (top.opening is None and n > 3)


def _choices(p: dict) -> List[dict]:
    """What the user is asked: each way to read the balance, in the file's own words, and what one account says by it. id: the places of its
    columns -- "4" | "3-4" the balance (debit-credit), "0+2-3" opening balance and what was booked -- and a mark of their headings: an answer
    holds for these columns, never for others that stand in their place on another sheet."""
    place, heads, out = {c: i for i, c in enumerate(p["cols"])}, p["said"], []
    word = lambda c: heads.get(c.c) or "[%s]" % _letter(c.c)
    text = lambda q: word(q[0]) if q[1] is None else "%s − %s" % (word(q[0]), word(q[1]))
    mark = lambda q: "-".join(str(place[c.c]) for c in q if c)
    lays: Dict[str, _Layout] = {}
    for x in p["read"].choices:
        q = [y for y in ([x.bal] if x.bal else [x.opening, x.move]) if y]
        label = " + ".join(text(y) for y in q)
        key = label if all(heads.get(c.c) for y in q for c in y if c) else "%s of %d" % (label, len(place))          # (no headings: the same places among as many columns)
        lays.setdefault("%s~%06x" % ("+".join(mark(y) for y in q), zlib.crc32(key.encode("utf-8")) & 0xffffff), x)
        if len(lays) >= 16:
            break
    rows = [(r, [x.line(r)[1] for x in lays.values()]) for r in p["lines"][:400]]
    show = max(rows, key=lambda t: (len({v for v in t[1]}), sum(1 for v in t[1] if v), -t[0]), default=None)
    for i, (n, x) in enumerate(lays.items()):
        e = {"id": n, "label": " + ".join(text(y) for y in ([x.bal] if x.bal else [x.opening, x.move]) if y)[:160], "lay": x}
        if show and show[1][i] is not None:
            e.update(name=(p["accounts"][show[0]][1] or p["s"].label(show[0]))[:60], v=show[1][i])
        out.append(e)
    return out


def _asked(some: List[dict], said: Any) -> Optional[dict]:
    """The choice the user made (fixes: "columns"): by its columns, else by their headings alone (a page with a column less)."""
    if not isinstance(said, str) or "~" not in said:
        return None
    of = said.split("~")[1]
    like = [c for c in some if c["id"].split("~")[1] == of]
    return next((c for c in some if c["id"] == said), like[0] if len(like) == 1 else None)


def _letter(c: int) -> str:
    out = ""
    c += 1
    while c:
        c, r = divmod(c - 1, 26)
        out = chr(65 + r) + out
    return out


def _marks(s: _Sheet, lines: List[int], after: int) -> List[int]:
    have: Dict[int, List[int]] = {}
    for r in lines:
        for c, v in s.rows[r].items():
            if c > after:
                n = have.setdefault(c, [0, 0])
                n[0] += 1
                n[1] += v[0] == "t" and fold(v[1]) in _MARKS
    return [c for c, (n, m) in sorted(have.items()) if m >= 2 and m >= 0.8 * n]


def _marks_of(cols: List[int], marks: List[int], other: Iterable[int]) -> Dict[int, int]:
    """Which column of marks (S/H) belongs to which of amounts: to the one right before it, else to the one right behind. other: columns that
    hold something else -- a mark right behind one of them (amounts nobody can read) belongs to none."""
    of: Dict[int, int] = {}
    ahead = bool(marks and cols) and marks[0] < cols[0]          # (the first stands before all amounts: each before its own)
    for m in marks:
        if m - 1 in other:
            continue
        near = max((c for c in cols if c < m and not ahead), default=None)
        if near is None or near in of:
            near = min((c for c in cols if c > m), default=None)
        if near is not None:
            of[near] = m
    return of


_YEAR_ITSELF = re.compile(r"(?<!laufendes )(?<!aktuelles )\b(rumpf)?(?:geschaefts|wirtschafts)jahr:? *(?:vom |von )?(?=\d\d?[./]|(?:jan|feb|maer|mrz|apr|mai|jun|jul|aug|sep|okt|nov|dez))")


def _is_year(text: str, a: str, b: str) -> bool:
    """Whether a heading names this stretch as the business year itself: the word, and right after it these dates -- not the year first and then a
    stretch in it ("Wirtschaftsjahr 2025/2026 01.06.2026 - 30.06.2026"), and one month only where it is called a short year."""
    said = " ".join(fold(text).split())
    for m in _YEAR_ITSELF.finditer(said):
        first = next(iter(periods(said[m.end():])), None)
        if first == (a, b, "range") and (m.group(1) or a != b):
            return True
    return False


def _since(when: dict, parts: List[dict], title: List[str]) -> dict:
    """The period of a trial balance, from where the accounts of the year's result run: a list that balances holds them since the last closing,
    whatever stretch its heading says (01.10. - 31.10.) -- the start of the business year then ("named": what the heading says): the one the
    heading names, the one the user said, else January. That they had no opening balance proves nothing: those of 1 January have none either.
    As the heading says where the stretch is the business year itself (a short one too: _is_year), or is neither a month nor a quarter and either
    starts before the year the user said -- an earlier one, before it was moved -- or nobody said one: assumed then, unless it goes past a
    January (July to March: the year does not begin with January)."""
    a, to = when["from"], when["to"]
    said = when.pop("begin", "")
    begin = said or (year_of(to) if to else "")
    if not to or when["assumed"] or a == begin or "end" in when and not said or when.get("year"):
        return when
    if said:
        return {**when, "from": said, "named": a}
    if any(_is_year(t, a, to) for t in title):
        return when
    ran = any(lay and lay.opening and lay.move and not p["read"].ask and _lines_named(p["s"], p["lines"], _RESULT) and _results(lay.opening, p["lines"])
              for p in parts for lay in [p["read"].lay])          # (they had something when the stretch began)
    n = month_no(to) - month_no(a) + 1
    usual = n == 1 or n == 3 and a[5:] in ("01", "04", "07", "10")
    if not usual and (a < begin or not _due.first and not ran):
        return {**when, "assumed": True} if a > begin else when
    return {**when, "from": begin, "assumed": not (_due.first and (usual or ran)), "named": a}


def _susa(sheets: List[_Sheet], name: str, out: dict, fixes: _Fixes, pages: bool) -> None:
    parts: List[dict] = []
    last: Optional[dict] = None
    for s in sheets:
        _in_time()
        p = _susa_sheet(s, last, name)
        if p:
            parts.append(p)
            last = p
    out["lines"], out["personal"], out["chart"], out["digits"] = [], [], "", 4
    if not parts:
        out["empty"] = True
        return
    title = [t for p in parts[:1] for t in p["title"]]
    if not pages and len(parts) > 1:                     # a workbook with a sheet per month: the same accounts again are another period, never added
        parts, when = _one_period(parts, name, fixes, out)
        title = [t for p in parts[:1] for t in p["title"]]
        _agree(parts, fixes, out)
    else:
        _agree(parts, fixes, out)
        when = _when(parts, title + [p["s"].name for p in parts[:1]], name)
    if out.get("which_columns") and when["to"] and not any(p[1] == when["to"] for t in title for p in periods(t)) and any(p[1] > when["to"] and p[2] != "year" for p in _named(name)):
        when = {"from": "", "to": "", "by": "", "assumed": False}          # ("Saldo Sep 2026" beside what was booked, in a file called October: that of the month before, maybe -- its month waits for the columns)
    out.update(_since(when, parts, title), title=_said(title))
    lines: List[dict] = []
    count = {"proven": 0, "fixed": 0, "left_out": 0}
    groups = [e for p in parts for e in _numbered_sums(p)]
    twice = _twice(parts)
    for p in parts:
        s, lay = p["s"], p["read"].lay
        month = next((m for m in p["months"] if m[1] == when["to"]), None)
        for r in p["lines"]:
            no, own = p["accounts"][r]
            label = (own or _text(s.rows[r].get(p["name"])) if p["name"] is not None else own)[:120]
            why, b = lay.line(r) if lay and not p["read"].ask else ("columns", None)
            if not why and any(not _NOTHING.match(s.rows[r].get(c, ("", "", ""))[1]) for c in p["lost"]):
                why, b = "figure", None                  # a column headed as a balance holds something here that is no figure
            entry = {**s.where(r), "no": no, "name": label, "b": b}
            fix = fixes.of(entry["src"])
            if fix:
                why = why or ("double" if no in twice else "scan" if out.get("scan") else "group" if len(no) <= 3 else "side")
                if fix.get("out"):
                    count["left_out"] += 1
                    _unsure(out, s, r, why, no, label, fixed="out")
                    continue
                entry.update(b=fix["v"], no=str(fix.get("no") or no), hand=True)
                count["fixed"] += 1
                _unsure(out, s, r, why, entry["no"], label, fixed="value", v=fix["v"])
            elif why:
                _unsure(out, s, r, why, no, label, **({"v": lay.said(r)} if lay and why == "side" else {}))
                continue
            elif no in twice:                            # an account standing there more than once: a line printed again, a sub-account, their sum
                _unsure(out, s, r, "double", no, label, v=b)
                continue
            else:
                count["proven"] += bool(lay and lay.move and lay.bal)
            if month:
                try:
                    entry["m"] = _pair_at(month[0], r) or 0
                except Bad:
                    pass
            lines.append(entry)
            if len(lines) >= MAX_LINES:
                break
    turned = False
    if any(_by_sign(p) for p in parts):
        out["side"] = fixes.side
        turned = _sides(lines, out)
    groups += _group_sums(lines, out, [(p, r) for p in parts for r in p["odd"]], turned)
    for p, r in ((p, r) for p in parts for r in p["odd"]):          # figures, but no number in front, and no sum either
        s = p["s"]
        if s.where(r)["src"] in {e["src"] for e in groups}:
            continue
        fix = fixes.of(s.where(r)["src"])
        if fix and fix.get("out"):
            count["left_out"] += 1
            _unsure(out, s, r, "account", "", s.label(r), fixed="out")
        elif fix and fix.get("no"):
            count["fixed"] += 1
            _unsure(out, s, r, "account", str(fix["no"]), s.label(r), fixed="value", v=fix["v"])
            lines.append({**s.where(r), "no": str(fix["no"]), "name": s.label(r)[:120], "b": fix["v"], "hand": True})
        else:
            _unsure(out, s, r, "account", "", s.label(r))
    if out.get("scan") and sum(e["b"] for e in lines if not e.get("hand")) and not all(p["read"].lay and p["read"].lay.proven() for p in parts):
        for e in lines:                                  # recognised from a picture, proven neither by the lines nor by the whole: each to be looked at
            if not e.get("hand") and e["b"]:
                _add_unsure(out, {k: e[k] for k in ("src", "sheet", "row", "no", "name")} | {"why": "scan", "text": "", "v": e["b"]})
        lines = [e for e in lines if e.get("hand") or not e["b"]]
    names = [(e["no"], e["name"]) for e in lines] + [(u["no"], u["name"]) for u in out["unsure"] if u["no"] and not u.get("fixed")]
    zero = [d for d in skr.DIGITS if sum(1 for e in lines if len(e["no"]) <= d and e["b"]) >= 3 and sum(e["b"] for e in lines if len(e["no"]) <= d) == 0]
    out["chart"], out["digits"], out["digits_sure"] = skr.recognise(names, zero)
    if not out["chart"] and _PEOPLE_ONLY.search(fold(" ".join(title) + " " + name)) or names and all(len(no) >= 5 and no[0] in "123456789" for no, _ in names) and not out["chart"] \
            and not any(_CREDIT_NAMES.search(fold(n)) or _DEBIT_NAMES.search(fold(n)) for _, n in names) and _same_length(names):
        out["people_only"], out["digits"] = True, 4      # a list of customers or suppliers alone: no company's trial balance
        out.pop("which_side", None)
        out["unsure"] = [u for u in out["unsure"] if u["why"] != "side"]
    for e in lines:
        (out["lines"] if len(e["no"]) <= out["digits"] and not out.get("people_only") else out["personal"]).append(e)
    out["checks"] = _susa_checks(parts, out, count, turned, groups)


def _tells(p: dict) -> List[str]:
    """The headings that say of when a sheet's figures are: those of the columns that count."""
    cols = p["read"].tells()
    return [h[c] for h in p["all heads"] for c in p["cols"] if h.get(c) and (cols is None or c in cols)]


def _when(parts: List[dict], title: List[str], name: str) -> dict:
    """The period of a trial balance; none where the columns that count contradict it: an opening balance of that day or later, a balance of
    another one."""
    when = _period(title, [t for p in parts for t in _tells(p)], name)
    ends, of = [e for p in parts for e in p["read"].after()], {p["read"].on() for p in parts} - {""}
    if when["to"] and (any(e >= (when["from"] if when.get("year") else when["to"]) for e in ends) or of - {when["to"]}):
        return {"from": "", "to": "", "by": "", "assumed": False}
    return when


_PEOPLE_ONLY = re.compile(r"\b(debitoren|kreditoren|personenkonten|offene posten|opos)(liste|salden)?\b(?!.*sachkonten)")


def _same_length(names: List[Tuple[str, str]]) -> bool:
    return len({len(no) for no, _ in names}) == 1


def _twice(parts: List[dict]) -> frozenset:
    seen: Dict[str, int] = {}
    for p in parts:
        for r in p["lines"]:
            no = p["accounts"][r][0]
            seen[no] = seen.get(no, 0) + 1
    return frozenset(no for no, n in seen.items() if n > 1)


def _by_sign(p: dict) -> bool:
    """The balance is one column whose sign nothing else explains: what a minus means has to be told."""
    lay = p["read"].lay
    return bool(lay and not p["read"].ask and lay.move is None and lay.bal and lay.bal[1] is None and lay.bal[0].minus and lay.bal[0].mark is None and not lay.bal[0].sided)


def _agree(parts: List[dict], fixes: _Fixes, out: dict) -> None:
    """The pages of one list are read one way: what the lines of one prove holds for all with the same headings; where one leaves a
    doubt, those that rest on their headings or on the whole list only wait with it. And what the user said about the columns holds before all else."""
    said = fixes.by.get("columns")
    for p, q in zip(reversed(parts[:-1]), reversed(parts[1:])):          # (what the later pages say of how credits are written, for those before)
        if q["follows"] and len(p["cols"]) == len(q["cols"]):
            was = [(c.turned, c.signed) for c in p["columns"]]
            for a, b in zip(p["columns"], q["columns"]):
                a.tally = b.tally
                a._as(b)
            if p["read"].lay and was != [(c.turned, c.signed) for c in p["columns"]]:
                p["read"].lay.prove(p["lines"])
    sure: Dict[Tuple, dict] = {}
    for p in parts:
        if p["read"].lay and not p["read"].ask and p["read"].sure and p["shape"]:
            sure.setdefault((len(p["cols"]), tuple(p["headed"])), p)

    def like(p: dict) -> Optional[_Layout]:
        q = sure.get((len(p["cols"]), tuple(p["headed"])))
        return _same(p["columns"], q["shape"]) if q else None
    for p in parts:
        same = like(p) if p["read"].ask or p["read"].weak else None
        if same is not None:
            p["read"].lay, p["read"].ask, p["read"].weak, p["read"].sure = same.prove(p["lines"]), False, False, True
    weak = [p for p in parts if p["read"].weak]
    if weak:                                             # balances in two columns nobody calls so: the whole list has to balance
        total = lambda: sum(b or 0 for p in weak for r in p["lines"] for why, b in [p["read"].lay.line(r)] if not why)
        if len(weak) < len(parts) or total():
            for p in weak:
                p["read"].ask = True
    if any(p["read"].ask for p in parts):
        for p in parts:
            p["read"].ask = p["read"].ask or not p["read"].sure
    asked: Dict[str, dict] = {}
    of: Dict[str, dict] = {}
    for p in parts:
        if not p["read"].ask:
            continue
        some = _choices(p)
        mine = _asked(some, said)
        if mine is None:
            asked.update({c["id"]: c for c in some if c["id"] not in asked})
            continue
        out["columns_by"] = said
        of.update({c["id"]: c for c in some if c["id"] not in of})
        p["read"].lay, p["read"].ask = mine["lay"].prove(p["lines"]), False
    told = lambda some: [{k: v for k, v in c.items() if k != "lay"} for c in list(some.values())[:16]]
    if of:
        out["columns_of"] = told(of)
    if asked:
        out["which_columns"] = told(asked)


def _all_accounts(lines: List[Tuple[str, Optional[int]]], sums: List[int], lengths: List[int]) -> bool:
    """Whether what looks like sums (their places in lines: number, amount) are accounts: a list's accounts together are nought. With them
    it is, without them not -- 0640 whose nought was lost, beside a 6400 that shows just as much by chance. (Sums of every class come to
    nought as well: then the accounts do without them.) The accounts of customers and suppliers, longer numbers, may stand beside."""
    if not sums or any(b is None for _, b in lines):
        return False
    off = set(sums)
    total = lambda n, every: sum(b for i, (no, b) in enumerate(lines) if len(no) <= n and (every or i not in off))
    return any(total(n, True) == 0 != total(n, False) for n in lengths)


def _numbered_sums(p: dict) -> List[dict]:
    """Sums that carry a number like accounts do and stand with their accounts, right behind them or right before: 135 behind 1350 and 1355,
    13 behind 0130 (its nought lost: 130), 8 behind all of class 8. Taken off the sheet's accounts: what the lines beginning with that number
    say together, to the cent, is no account."""
    s, lay = p["s"], p["read"].lay
    if not lay or p["read"].ask:
        return []
    short = {r: t for r in p["odd"] for t in [_text(s.rows[r].get(p["first"]))] if re.fullmatch(r"\d{1,3}", t)}
    every = [(r, p["accounts"][r][0] if r not in short else short[r]) for r in sorted(p["lines"] + list(short))]
    lengths = sorted({len(no) for _, no in every if 4 <= len(no) <= 8})
    said: Dict[int, Optional[int]] = {}
    for r, _ in every:
        why, b = lay.line(r)
        said[r] = lay.said(r) if why == "side" else None if why else b
    gone: Dict[int, int] = {}
    for i, (r, no) in enumerate(every):
        longer = [k for k in lengths if k > len(no)]     # (0420 beside 042000: the sum of its accounts)
        if said[r] is None or not longer or len(no) > 3 and not said[r]:
            continue
        for step in (-1, 1):
            _in_time()
            for g in [no.zfill(k) for k in range(len(no), max(4, len(no) + 1))]:
                total, n, j = 0, 0, i + step
                while 0 <= j < len(every) and said[every[j][0]] is not None:
                    q, other = every[j]
                    if n % 1000 == 999:
                        _in_time()
                    if q not in gone:
                        if q in short or len(other) <= len(no) or not any(len(other) <= k and other.zfill(k).startswith(g) for k in longer):
                            break
                        total, n = total + said[q], n + 1
                    j += step
                if n and total == said[r] and (total or step < 0):
                    gone[r] = said[r]
                    break
            if r in gone:
                break
    if _all_accounts([(p["accounts"][r][0], said[r]) for r in p["lines"]], [i for i, r in enumerate(p["lines"]) if r in gone], lengths):
        gone = {r: b for r, b in gone.items() if r in short}
    p["lines"] = [r for r in p["lines"] if r not in gone]
    p["odd"] = [r for r in p["odd"] if r not in gone]
    return [{**s.where(r), "no": (p["accounts"].get(r) or (short.get(r, ""),))[0], "b": b} for r, b in gone.items()]


def _group_sums(lines: List[dict], out: dict, odd: List[Tuple[dict, int]], turned: bool) -> List[dict]:
    """The same where they stand elsewhere -- all at the end, say --: a shorter number that says to the cent what the accounts beginning with
    it say together. Where several are, one that does not fit is no account either: to be looked at. odd: the other lines with figures, whose
    number is no account's."""
    longer = [e for e in lines if len(e["no"]) >= 4]
    lengths = sorted({len(e["no"]) for e in longer})
    beside = lambda no: any(k >= len(no) + 2 and (k, no) in under for k in lengths)          # (0420 with 042000, never 1000 with the customer 10000)
    under: Dict[Tuple[int, str], List[int]] = {}
    for e in longer:
        for k in range(1, len(e["no"])):
            under.setdefault((len(e["no"]), e["no"][:k]), []).append(e["b"])
    short = [e for e in lines if not e.get("hand") and (len(e["no"]) <= 3 or e["b"] and beside(e["no"]))]
    for p, r in odd:
        front, lay = _text(p["s"].rows[r].get(p["first"])), p["read"].lay
        if re.fullmatch(r"\d{1,3}", front) and lay and not p["read"].ask:
            why, b = lay.line(r)
            if not why:
                short.append({**p["s"].where(r), "no": front, "name": p["s"].label(r)[:120], "b": -(b or 0) if turned else b, "odd": True})
    if not short or not lengths:
        return []
    zeros = any(e["no"].startswith("0") for e in longer)          # (noughts kept in front: a shorter number is none that lost them)
    has = lambda e: [sum(under[(n, e["no"])]) for n in lengths if (n, e["no"]) in under and n >= len(e["no"]) + (2 if len(e["no"]) > 3 else 1)]
    found = [e for e in short if e["b"] and e["b"] in has(e)]
    rest = [e for e in short if e not in found]
    if not zeros:                                        # (class 0 where the noughts are lost: 420 is 0420)
        low = [e for e in rest if not e.get("odd")]
        found += [e for e in rest if e["no"].strip("0") == "" and e["b"] and len(low) >= 2 and e["b"] == sum(x["b"] for x in low)]
    little = {e["src"] for e in short}
    if any(not e.get("odd") for e in found) and _all_accounts([(e["no"], e["b"]) for e in lines], [i for i, e in enumerate(lines) if e["src"] in little], lengths):
        return [e for e in found if e.get("odd")]
    behind = {e["src"] for a, e in zip(lines, lines[1:]) if len(a["no"]) >= 4 and a["no"].startswith(e["no"])}          # (right behind an account it could be the sum of)
    gone = [e for e in rest if e not in found and not e.get("odd") and has(e) and (zeros or found or e["src"] in behind)]
    for e in gone:
        _add_unsure(out, {k: e[k] for k in ("src", "sheet", "row", "no", "name")} | {"why": "group", "text": "", "v": e["b"]})
    off = {e["src"] for e in found + gone}
    lines[:] = [e for e in lines if e["src"] not in off]
    return found


def _as_before(s: _Sheet, cols: List[int], col: int, label: Optional[int], last: dict) -> Optional[_Sheet]:
    """The sheet with its columns numbered as the page before has them: each column of figures is the one that ends where it does. One of noughts
    alone may end a mark's width off (0 where the page before has 500,00 S): whichever it is, it adds nothing -- but not to know the others by
    their place left the side of a balance to its line."""
    here, before = s.sh.get("ends") or [], last["s"].sh.get("ends") or []
    at = {col: last["first"]}
    if label is not None and last["name"] is not None:
        at[label] = last["name"]
    more = {c for row in s.rows.values() for c, v in row.items() if v[0] in ("n", "m")} - {*cols, *at}          # (only the sums below have a figure there)
    for c in [*cols, *sorted(more)]:
        x = here[c] if c < len(here) else None
        near = [q for q in last["cols"] if x is not None and q < len(before) and before[q] is not None and abs(before[q] - x) <= 4.0]
        if not near and x is not None and all(v[0] == "n" and not v[1].strip("-0.") for row in s.rows.values() for v in [row.get(c)] if v is not None):
            near = sorted((q for q in last["cols"] if q < len(before) and before[q] is not None and abs(before[q] - x) <= 24.0), key=lambda q: abs(before[q] - x))[:1]
        if len(near) != 1 or near[0] in at.values():
            return None
        at[c] = near[0]
    if any(c not in at for row in s.rows.values() for c in row):
        return None
    return _Sheet(s.i, {**s.sh, "cells": {(r, at[c]): v for (r, c), v in s.sh["cells"].items() if c in at}, "ends": before})


def _side_empty(s: _Sheet, lines: List[int], col: int, cols: List[int], marks: Any) -> List[int]:
    """A debit or credit column without a figure on this page (one of assets: nothing under "Saldo Haben"), right beside the other one and
    headed as it: one of the columns all the same -- without it the page was read otherwise than the ones after it, and all of them asked about."""
    held = {c for r in lines for c, v in s.rows[r].items() if _text(v).strip()}
    empty = sorted({c + d for c in cols for d in (1, -1) if c + d not in held and c + d not in marks and c + d > col})
    head = s.heads(lines[0], sorted({*cols, *empty}))[0] if empty else {}
    side = lambda c: next((x for x, y in ((_SOLL, _HABEN), (_HABEN, _SOLL)) if x.search(fold(head.get(c, ""))) and not y.search(fold(head.get(c, "")))), None)
    rest = lambda c: " ".join(side(c).sub(" ", fold(head[c])).split())
    pair = lambda a, b: side(a) is _SOLL and side(b) is _HABEN and rest(a) == rest(b)
    return [c for c in empty if c - 1 in cols and pair(c - 1, c) or c + 1 in cols and pair(c, c + 1)]


def _susa_sheet(s: _Sheet, last: Optional[dict], name: str, moved: bool = False) -> Optional[dict]:
    """The accounts of a sheet and which of its columns is what."""
    col, accounts = s.accounts()
    if col is None and last:                             # (the end of a list that goes on from the page before: too few lines to tell by themselves)
        accounts = {r: _account(s.rows[r].get(0)) for r in s.order if _account(s.rows[r].get(0))[0] and len(s.rows[r]) > 1}
        col = 0 if accounts else None
    if col is None:
        return None
    lines = sorted(accounts)[:MAX_LINES]
    marks = _marks(s, lines, col)
    cols = [c for c in s.amounts(lines, col) if c not in marks]
    cols = sorted(cols + _side_empty(s, lines, col, cols, marks))
    texts = {c: sum(1 for r in lines if LETTERS.search(_text(s.rows[r].get(c)))) for c in range(col + 1, col + 5) if c not in cols and c not in marks}
    label = max(texts, key=lambda c: (texts[c], -c)) if any(texts.values()) else None
    of = _marks_of(cols, marks, {c for r in lines for c in s.rows[r] if c > col} - {label, *cols, *marks})
    columns = [_Column(s, c, of.get(c), lines) for c in cols]
    heads = s.heads(lines[0], cols)
    title = s.title(s.top(lines[0], cols))
    place = {c: i for i, c in enumerate(cols)}
    headed = any(t for h in heads for t in h.values())
    if not headed and last and 0 < len(cols) < len(last["cols"]) and not marks and not moved:          # a page on which a column stays empty: which these are, their place says
        there = _as_before(s, cols, col, label, last)
        if there is not None:
            return _susa_sheet(there, last, name, True)
    if moved and last:
        cols = [c for c in last["cols"]]
        columns = [_Column(s, c, None, lines) for c in cols]
        place = {c: i for i, c in enumerate(cols)}
    names = [h[c] for h in heads for c in cols if h.get(c)]
    follows = bool(last) and len(last["cols"]) == len(cols) and (not headed or names == last["headed"])
    if follows:
        for a, b in zip(columns, last["columns"]):
            a.follow(b)
    read = None
    if not headed and last and len(last["cols"]) == len(cols) and last["shape"]:          # no heading here: the columns of the sheet before
        same = _same(columns, last["shape"])
        if same is not None and same.prove(lines).ok >= 0.6 * max(1, same.count):
            read = _Reading(same, last["read"].ask, last["read"].weak, [same] + [_Layout(None, None, (c, None)) for c in columns])
    if read is None:
        read = _read_columns(columns, heads, lines, _period(title + [s.name], [], name))
    lay = read.lay
    said = s.heads(lines[0], sorted({c for r in lines for c in s.rows[r] if c > col}))
    lost = [c for c, t in said[0].items() if c not in cols and c not in marks and c != label and not (t and _OTHER.search(fold(t)))
            and any(rx.search(fold(t)) for rx in (_OPEN, _BAL, _SOLL, _HABEN))]
    if lay is not None and lay.proven():
        lost = []                                        # (every line is proven by the others)
    elif lay is not None and lay.bal is None:            # an opening balance the headings name, and not among those added up
        used = [c.c for c in lay.columns()]
        lost += [c for c, t in said[0].items() if c in cols and c not in used and _OPEN.search(fold(t))]
    months = []
    for head in heads:
        for pair in _pairs([c for c in columns if not any(rx.search(fold(head.get(c.c, ""))) for rx in (_OPEN, _BAL, _OTHER))], head):
            own = [p for p in periods(head[pair[0].c]) if p[2] == "month"]
            if own and not any(p[2] == "range" for p in periods(head[pair[0].c])):
                months.append((pair, own[0][1]))
    if not months and not headed and last and len(last["cols"]) == len(cols):
        months = [((columns[last["cols"].index(a.c)], columns[last["cols"].index(b.c)]), m) for (a, b), m in last["months"]]
    known = set(lines)
    top = max((r for r in s.order if r < lines[0] and any(v[0] in ("t", "d") and v[1].strip() for c, v in s.rows[r].items() if c in cols)), default=-1)          # (the headings)
    figures = lambda r: any(v[0] in ("n", "m") and v[1] != "0" for c, v in s.rows[r].items() if c in cols)
    odd = [r for r in s.order if r not in known and figures(r) and (r > lines[0] or (r > top if top >= 0 else re.match(r"\s*\d", _text(s.rows[r].get(col))) is not None))
           and not _is_sum(s, r, col)]
    if odd:
        proven = _sums_among(s, lines, odd, columns)
        odd = [r for r in odd if r not in proven]
    return {"s": s, "lines": lines, "accounts": accounts, "name": label, "read": read, "months": months, "odd": odd, "title": title, "columns": columns, "said": {c: " ".join(t.split()) for c, t in (heads[1] if any(heads[1].values()) else heads[0]).items()},
            "headed": names, "follows": follows, "all heads": heads, "first": col, "lost": lost, "cols": cols,
            "shape": _shape(lay, place) if lay else (last["shape"] if last and not headed else None)}


def _sums_among(s: _Sheet, lines: List[int], odd: List[int], columns: List[_Column]) -> frozenset:
    """Of the lines without an account those that say in every column what two or more accounts right before them say together: sums, however
    they are called (Erloeskonten)."""
    out, known = set(), set(lines)
    for r in odd:
        _in_time()
        if re.search(r"\d", _text(s.rows[r].get(min(s.rows[r])))):
            continue                                     # (a number stands in front: an account misread, or one written in another way)
        want = {c.c: s.rows[r][c.c] for c in columns if c.c in s.rows[r]}
        total: Dict[int, int] = {c: 0 for c in want}
        try:
            goal = {c: cents(v) or 0 for c, v in want.items()}
            n = 0
            before = bisect.bisect_left(lines, r)
            for q in reversed(lines[max(0, before - 400):before]):
                n += 1
                for c in total:
                    total[c] += cents(s.rows[q].get(c)) or 0
                if n >= 2 and total == goal and any(goal.values()):
                    out.add(r)
                    break
        except Bad:
            continue
    return frozenset(out - known)


def _shape(lay: _Layout, place: Dict[int, int]) -> Tuple:
    at = lambda p: None if p is None else (place[p[0].c], place[p[1].c] if p[1] else None)
    return at(lay.opening), at(lay.move), at(lay.bal), lay.flip, at(lay.more), [at(p) for p in lay.beside if all(c is None or c.c in place for c in p)]


def _same(columns: List[_Column], shape: Optional[Tuple]) -> Optional[_Layout]:
    if shape is None:
        return None
    get = lambda p: None if p is None else (columns[p[0]], columns[p[1]] if p[1] is not None else None)
    try:
        lay = _Layout(get(shape[0]), get(shape[1]), get(shape[2]), shape[3], get(shape[4]))
        lay.beside = [get(p) for p in shape[5]]
        return lay
    except IndexError:
        return None


_SUM_LINE = re.compile(r"^\W*((konten)?(klassen|gruppen|zwischen|gesamt|seiten|end|teil|blatt)?-?(summen?|salden|saldo)\b|summe|gesamt|total|insgesamt|uebertrag|vortrag\b|(konten)?(klasse|gruppe)\b|aktiva\b|passiva\b"
                       r"|bilanz|guv\b|gewinn-? und verlust|(vorlaeufige[rs]? )?(gewinn|verlust|ergebnis|jahresueberschuss|jahresfehlbetrag|ueberschuss)\b(?!.*vortrag)|kontrolle|differenz|abstimm"
                       r"|(alle |summe )?(sachkonten|debitoren|kreditoren|personenkonten|bestandskonten|erfolgskonten)\b|soll\b|haben\b|seite\b|blatt\b|stand\b)")


def _is_sum(s: _Sheet, r: int, col: int) -> bool:
    """A line without an account number: a sum, a carry-over, a heading of its own -- by its first word, or nothing written in it."""
    words = [fold(_text(v)) for c, v in sorted(s.rows[r].items()) if v[0] == "t" and LETTERS.search(v[1])]
    front = _text(s.rows[r].get(col))
    if re.match(r"\s*\d", front) and not (words and _SUM_LINE.search(words[0])):
        return False                                     # (84O0, 8.4, 3980-01: a number misread or written in another way)
    return not words or _SUM_LINE.search(words[0]) is not None


def _one_period(parts: List[dict], name: str, fixes: _Fixes, out: dict) -> Tuple[List[dict], dict]:
    """Sheets whose accounts stand in another one already are other periods (or another company): the one with the latest period
    counts -- by its title, its name (Okt, 2026, Vorjahr) --, or the one the user says; the others are named. When nothing tells them
    apart, none counts until the user says which."""
    groups: List[dict] = []
    for p in parts:
        nos = {p["accounts"][r][0] for r in p["lines"]}
        home = next((g for g in groups if _apart(nos, g["nos"]) or _whole(p) and any(_whole(q) for q in g["also"])), None)
        if home:
            home["also"].append(p)
        else:
            groups.append({"nos": nos, "also": [p]})
    file = _period([], [], name)
    when = _when(parts, parts[0]["title"] + [parts[0]["s"].name], name)
    keep = []
    chosen = fixes.by.get("sheet")
    for g in groups:
        every = g["also"]
        if len(every) == 1:
            keep.append(every[0])
            continue
        own = []
        for p in every:
            w = _when([p], p["title"] + [p["s"].name], "")
            if not w["to"]:
                how, to = _dated(p["s"].name, file)
                to = "" if re.search(r"vorjahr|\bvj\b|\balt|\bplan|budget", fold(p["s"].name)) or how in ("start", "odd") else to
                w = {"from": year_of(to), "to": to, "by": "file", "assumed": True} if to else w
            own.append(w)
        old = [bool(re.search(r"vorjahr|\bvj\b|\balt|\bplan|budget|vormonat", fold(p["s"].name))) for p in every]
        best = next((i for i, p in enumerate(every) if p["s"].i == chosen), None) if type(chosen) is int else None
        if best is None:
            left = [i for i, o in enumerate(old) if not o]
            fits = [i for i in left if file["to"] and own[i]["to"] == file["to"]]
            last = [i for i in left if own[i]["to"] and own[i]["to"] == max(own[j]["to"] for j in left)] if all(own[i]["to"] for i in left) else []
            pick = next((x for x in (left, fits, last) if len(x) == 1), None)
            best = pick[0] if pick else None
        out["sheets"] = [{"i": p["s"].i, "name": p["s"].name} for p in every][:60]
        if best is None:
            out["which_sheet"] = True
            for p in every:
                p["lines"], p["odd"] = [], []
            keep.append(every[0])
        else:
            keep.append(every[best])
            out["sheet"] = every[best]["s"].i
            when = own[best] if own[best]["to"] and not (file["to"] and own[best]["assumed"] and own[best]["to"][:4] == file["to"][:4] and own[best]["to"][5:] == "12") else file if file["to"] else when
    return keep, when


def _apart(a: set, b: set) -> bool:
    """Whether two sheets are two lists, by their account numbers: they share many -- or one, where each has others of the same length
    (customers with the one account that is their sum go with the general ones)."""
    both = a & b
    if len(both) > 0.5 * min(len(a), len(b)):
        return True
    size = {len(no) for no in both}
    return bool(both) and all(sum(1 for no in x - both if len(no) in size) >= 2 for x in (a, b))


def _whole(p: dict) -> bool:
    """Whether a sheet balances by itself, debit and credit: a whole list, no part of one."""
    lay = p["read"].lay
    if "whole" not in p:
        got = [lay.line(r) for r in p["lines"]] if lay and not p["read"].ask else []
        p["whole"] = sum(1 for why, b in got if b) >= 3 and not any(why for why, _ in got) and sum(b for _, b in got) == 0
    return p["whole"]


def _sides(lines: List[dict], out: dict) -> bool:
    """A list of balances with signs, and nothing beside them that proves which sign is debit: the accounts' names do (revenue,
    capital and liabilities stand in credit, cash and costs in debit), or the user (fixes: "side", 1 a minus is credit, -1 it is
    debit) -- or nobody can tell, and no line counts. True: a minus is debit here (the balances were turned)."""
    said = out.pop("side", 0)
    good, bad = _votes((fold(e["name"]), e["b"]) for e in lines if not e.get("hand")) if not said else [9, 0] if said > 0 else [0, 9]
    if good >= 3 and good >= 4 * bad:
        return False
    if bad >= 3 and bad >= 4 * good:                     # (a minus is debit here)
        for e in lines:
            if not e.get("hand"):
                e["b"] = -e["b"]
        return True
    out["which_side"] = True
    keep = [e for e in lines if e.get("hand") or not e["b"]]
    for e in lines:
        if not e.get("hand") and e["b"]:
            _add_unsure(out, {k: e[k] for k in ("src", "sheet", "row", "no", "name")} | {"why": "side", "text": "", "v": abs(e["b"])})
    lines[:] = keep
    return False


def _susa_checks(parts: List[dict], out: dict, count: dict, turned: bool, groups: List[dict]) -> dict:
    """What the list proves about itself: debit and credit over all general accounts, the sums printed in it."""
    diff = sum(e["b"] for e in out["lines"])
    every = diff + sum(e["b"] for e in out["personal"])
    debit = sum(e["b"] for e in out["lines"] if e["b"] > 0)
    said = {u["src"]: u["v"] * (-1 if turned else 1) for u in out["unsure"] if u.get("fixed") == "value" and u.get("v") is not None}
    sums, equal, wrong = _list_sums(_susa_rows(parts, said, {e["src"] for e in groups}))
    return {"debit": debit, "credit": debit - diff, "diff": diff, "with_personal": every, "sums": sums, "sums_equal": equal, "sums_wrong": wrong, **count}


SUM_BLOCKS = 200                                        # groups a sum is tried against, counted back from it


def _list_sums(rows: List[Tuple[dict, Dict[int, Cell]]]) -> Tuple[int, int, List[dict]]:
    """The sums of a trial balance -- each line without an account -- against the accounts before it: those since the last sum, or
    since any one before (a class, all of them). How many figures, how many fit, and those that do not, by how much against the
    accounts since the last sum -- only where sums of several accounts do fit: else the file adds up in a way of its own, which
    proves nothing. After a line whose figure nobody can tell, a sum that fits nothing says nothing either. rows: (where, {0: account, 1: label, 2/3: opening, 4/5: debit and credit, 6/7: balance}); a balance in two
    columns may be summed in each of them or as what is left of both."""
    count = equal = 0
    wrong: List[dict] = []
    for a in (2, 4, 6):
        if not any(a in row or a + 1 in row for _, row in rows):
            continue
        acc = (0, 0)
        before, some = [(0, 0)], [0]                     # what stood before each group, and how many accounts (with a figure)
        n = fits = 0
        off: List[dict] = []
        real = lost = False
        for at, row in rows:
            try:
                x, y = cents(row.get(a)), cents(row.get(a + 1))
            except Bad:
                x = y = None
                if 0 in row:                             # what this line adds nobody can tell: sums from before it on prove nothing
                    before, some, lost = [], [], True
            if 0 in row:
                acc = (acc[0] + (x or 0), acc[1] + (y or 0))
                n += bool(x or y)
                continue
            label = row[1][1] if 1 in row else ""
            if before and (x is not None or y is not None):
                v = (x or 0, y or 0)
                tries = list(range(len(before) - 1, max(-1, len(before) - 1 - SUM_BLOCKS), -1)) + [0]
                hit = next((i for i in tries if _adds_up(v, acc, before[i])), None)
                if hit is not None:
                    fits += 1
                    real = real or n - some[hit] >= 2
                elif not lost:
                    d, c = v[0] - (acc[0] - before[-1][0]), v[1] - (acc[1] - before[-1][1])
                    off.append({**at, "label": label[:80], "by": d - c if a != 4 else d or c})
            if not table_text._CARRY_WORD.match(label):
                before.append(acc)
                some.append(n)
        if real:
            count, equal, wrong = count + fits + len(off), equal + fits, wrong + (off if len(off) <= max(2, fits) else [])
    return count, equal, wrong[:20]


def _adds_up(v: Tuple[int, int], acc: Tuple[int, int], before: Tuple[int, int]) -> bool:
    d, c = acc[0] - before[0], acc[1] - before[1]
    return v == (d, c) or (v[0] - v[1] == d - c and (v[0] == 0 or v[1] == 0))


def _own_sums(rows: List[Tuple[dict, Dict[int, Cell]]]) -> Tuple[int, int, List[dict]]:
    """The sums the file prints, against its lines (table_text.checks) -- over all its pages or sheets as one list, for a sum at the
    end stands for the lines of every page: how many, how many fit, and those that do not. rows: (where, {0: account, 1: label,
    2...: figures})."""
    cells = {(i, c): v for i, (_, row) in enumerate(rows) for c, v in row.items()}
    if not cells:
        return 0, 0, []
    sh = {"name": "", "hidden": False, "cells": cells, "rows": len(rows), "cols": max(c for _, c in cells) + 1, "merged": [], "hidden_rows": set(), "hidden_cols": [], "no_value": 0}
    try:
        said = table_text.checks(sh).get("sums") or {}
    except (ValueError, ArithmeticError, KeyError, TypeError):
        return 0, 0, []
    wrong: List[dict] = []
    for e in said.get("not_equal") or []:
        try:
            by = cents(("n", e["more_than_its_lines"], ""))
        except Bad:
            by = None
        at = table_text._addr(e["cell"])
        wrong.append({**(rows[at[0]][0] if at else {}), "label": e["label"], "by": by})
    return said.get("checked", 0), said.get("equal", 0), wrong[:20]


def _marked(col: _Column, r: int) -> Optional[Cell]:
    """A figure with its mark in one cell, as the checks read it."""
    v = col.s.rows[r].get(col.c)
    if v is None or col.mark is None or v[0] != "n":
        return v
    side = _MARKS.get(fold(_text(col.s.rows[r].get(col.mark))))
    return ("m", "%s %s" % (v[1], "S" if side == 1 else "H"), "") if side else v


def _susa_rows(parts: List[dict], said: Dict[str, int], groups: Iterable[str] = ()) -> List[Tuple[dict, Dict[int, Cell]]]:
    """Every line of the list with its figures in the columns _list_sums reads. said: the balances the user entered, as the file writes them
    ({src: cents}). groups: lines that are sums, though a number stands in front."""
    out: List[Tuple[dict, Dict[int, Cell]]] = []
    for p in parts:
        s, lay = p["s"], p["read"].lay
        if not lay or p["read"].ask or not p["lines"]:
            continue
        slots = [c for pair in (lay.opening or (None, None), lay.move or (None, None), lay.bal or (None, None)) for c in pair]
        for r in s.order:
            if not out and r < p["lines"][0]:            # (above the first account of all: headings -- on the pages after it a sum may lead)
                continue
            row = {2 + i: v for i, c in enumerate(slots) if c is not None for v in [_marked(c, r)] if v is not None}
            for i in (2, 6):                             # a balance without its side (proven by the line, or not): nothing to add up
                if i in row and slots[i - 1] is None and not slots[i - 2].signed and row[i][1] != "0":
                    row[i] = ("t", "?", "")
            at = s.where(r)
            if at["src"] in said:
                v = said[at["src"]]
                row.pop(6, None); row.pop(7, None)
                row[7 if v < 0 and slots[5] is not None else 6] = ("n", "%.2f" % ((abs(v) if slots[5] is not None else v) / 100), "")
            own = r in p["accounts"] and at["src"] not in groups
            if own:
                row[0] = ("t", p["accounts"][r][0], "")
            label = s.label(r) or ("Summe" if row and not own else "")
            if label:
                row[1] = ("t", label, "")
            if row:
                out.append((at, row))
    return out


# -- the short-term income statement -----------------------------------------------------------------------------------------
_BWA = [(k, re.compile(p)) for k, p in (
    ("revenue", r"^(umsatzerloese|umsaetze?|erloese)\b"),
    ("stock", r"^(best\.? ?verdg|bestandsver|bestandsveraend|best\.? ?veraend)"),
    ("own_work", r"^(akt(ivierte|\.)? ?eigenl)"),
    ("output", r"^gesamtleistung"),
    ("material", r"^(mat\.? ?/ ?wareneink|material|wareneinsatz|wareneinkauf|materialaufwand)"),
    ("gross", r"^rohertrag"),
    ("other_operating", r"^(so\.?|sonst\.?|sonstige) ?(betr\.?|betriebliche) ?(erloese|ertraege|erl\.)"),
    ("operating_gross", r"^betriebl(icher|\.)? ?rohertrag"),
    ("staff", r"^personalk"),
    ("rooms", r"^raumk"),
    ("operating_taxes", r"^betriebl(iche|\.)? ?steuern"),
    ("insurance", r"^versich"),
    ("special", r"^besondere ko"),
    ("cars", r"^(kfz|fahrzeug)-? ?k"),
    ("travel", r"^werbe-? ?/? ?reisek|^werbe- und reise"),
    ("delivery", r"^kosten (der )?warenabgabe"),
    ("depreciation", r"^abschreib"),
    ("repairs", r"^rep(aratur|\.) ?/? ?(und )?instandh"),
    ("other_costs", r"^(sonstige|sonst\.) ?kosten"),
    ("costs", r"^gesamtkosten"),
    ("operating", r"^betriebsergebnis"),
    ("interest_paid", r"^zinsaufw"),
    ("other_neutral_costs", r"^(sonst(ige|iger|\.)?|uebr(ige|iger|\.)?) ?neutr(aler|ale|\.)? ?aufw"),
    ("neutral_costs", r"^neutr(aler|\.) ?aufw"),
    ("interest_earned", r"^zinsertr"),
    ("other_neutral_income", r"^(sonst(ige|iger|\.)?|uebr(ige|iger|\.)?) ?neutr(aler|ale|\.)? ?ertr"),
    ("imputed", r"^verr(echnete|\.)? ?kalk"),
    ("neutral_income", r"^neutr(aler|\.) ?ertr"),
    ("unassigned", r"^kontenkl"),
    ("before_tax", r"^ergebnis vor (ertrag)?steuern"),
    ("income_tax", r"^steuern (vom |v\. ?)?eink"),
    ("result", r"^(vorlaeufiges|vorl\.) ?ergebnis"),
)]
_COSTS = ("staff", "rooms", "operating_taxes", "insurance", "special", "cars", "travel", "delivery", "depreciation", "repairs", "other_costs")
# what adds up to what in the statement: (line, those added, those taken off)
BWA_SUMS = (("output", ("revenue", "stock", "own_work"), ()),
            ("gross", ("output",), ("material",)),
            ("operating_gross", ("gross", "other_operating"), ()),
            ("costs", _COSTS + ("?costs",), ()),
            ("operating", ("operating_gross",), ("costs",)),
            ("neutral_costs", ("interest_paid", "other_neutral_costs"), ()),
            ("neutral_income", ("interest_earned", "other_neutral_income", "imputed"), ()),
            ("before_tax", ("operating", "neutral_income"), ("neutral_costs", "unassigned")),
            ("result", ("before_tax",), ("income_tax",)))


def bwa_key(label: str) -> str:
    """Which line of the statement a label names ("" for one of the company's own)."""
    f = re.sub(r"^[\d.\s]*(?=[a-z])", "", fold(label))
    return next((k for k, rx in _BWA if rx.search(f)), "")


def _head_again(s: _Sheet, lines: List[int]) -> List[Tuple[int, int, int]]:
    """A sheet's blocks, each under headings of its own (a statement printed page by page with other months on each): (first
    line of the block, its first line of figures, the last line)."""
    heads = [r for r in s.order if sum(1 for v in s.rows[r].values() if v[0] in ("t", "d") and periods(v[1])) >= 2
             and not any(v[0] in ("n", "m") for v in s.rows[r].values())]
    out: List[Tuple[int, int, int]] = []
    low, at = -1, 0
    for i, r in enumerate(lines):
        n = at
        while at < len(heads) and heads[at] < r:
            at += 1
        if i == 0 or any(h > lines[i - 1] for h in heads[n:at]):
            if out:
                out[-1] = (out[-1][0], out[-1][1], lines[i - 1])
            out.append((low, r, lines[-1]))
        low = r
    return out


_NO_PERIOD = re.compile(r"%|veraend|abweich|\babw\b|\bvar\b|differenz|\bdiff|\bdelta\b|anteil|quote|\bindex\b|\bplan|\bbudget|prognose|hochrechnung|forecast|zielwert")
_PLANNED = re.compile(r"\bsoll\b|\bziel\b")             # (in a BWA beside Ist: the plan)
_MOVED = re.compile(r"\bafa\b|abschreib|zugaeng|\bzugang|abgaeng|\babgang|\bahk\b|\bak\b|anschaffung|herstellungsk|umbuch|zuschreib")          # how a fixed asset came to its value: not that value
_SO_FAR = re.compile(r"kum\b|kumul|aufgelaufen|\b(lfd|laufendes|akt|aktuelles)\b\.? (geschaefts|wirtschafts)?jahr|\b(geschaefts|wirtschafts|berichts)?jahr\b|jahreswert|jahresverkehr|\bjvz\b|\bytd\b|jahresbeginn|\bseit jan")
_THE_MONTH = re.compile(r"\bmonats?|\b(lfd|akt)\b\.? monat|berichtsmonat|monatswert|\bmvz\b")


_YEAR = re.compile(r"(?<!/)\b(20\d\d)\b(?:/(?:20)?\d\d\b)?")         # (2025/2026: the business year that began in 2025)
_JUST_YEAR = re.compile(r"(?<!lfd )(?<!lfd\. )(?<!laufendes )(?<!akt\. )(?<!aktuelles )\b(?:geschaefts|wirtschafts|berichts)?jahr\b")
_IN_A_YEAR = re.compile(r"(?:\W|\d|eur\b|ist\b|(?:geschaefts|wirtschafts|berichts)?jahr\b)*")
_TWO_YEARS = re.compile(r"\b20\d\d/(?:20)?\d\d\b")
_LAST_YEAR = re.compile(r"\bvorjahr\w*|\bvj\b")
_ACROSS = re.compile(r"(?:(?:wirtschafts|geschaefts)jahr|\b[wg]j)\b\W{0,3}(?:von )?(?:19|20)\d\d ?[/-] ?(?:20)?\d\d\b(?![./-])")


def _columns_by_period(s: _Sheet, cols: List[int], first: int, title: List[str], name: str, after: int = -1, left: Optional[List[str]] = None,
                       balance: bool = False) -> Dict[int, Tuple[str, str]]:
    """The period each column of a statement stands for, from its heading -- its own and the one that spans it (Ist, Plan, Vorjahr above
    Monat and Kumuliert); a column of percentages, differences or a plan has none (balance: nor has one of what was added to an item of the
    balance sheet). Without any period above the columns: one column of amounts stands for what the title says. left: the headings of
    columns nobody can tell the period of."""
    plain, spread = s.heads(first, cols, after, balance)
    own, wide = ({c: fold(h.get(c, "")) for c in cols} for h in (plain, spread))
    never = _MOVED if balance else _PLANNED
    said = [c for c in cols if not any(rx.search(own[c] + " " + wide[c]) for rx in (_NO_PERIOD, never))]
    title = [t for t in title if not any(t in plain.get(c, "") for c in cols)]          # (its last lines are the columns' headings)
    file = _period(title, [plain.get(c, "") for c in said if periods(plain.get(c, ""))], "")
    to = "" if file.get("year") else file["to"]
    named = {p[1] for p in _named(name) if p[2] in ("month", "range", "day")}
    if len(named) == 1 and to < max(named) and not any(periods(t) for t in title):          # (only last year's column says a date, the file's name says October)
        to = max(named)
    when = _When(to, file, any(_ACROSS.search(fold(t)) for t in title + [name]), balance)
    when.whole = bool(file.get("year")) and not any(_THE_MONTH.search(wide[c]) or re.search(_M, wide[c]) or "kum" in wide[c] for c in said)
    out: Dict[int, Tuple[str, str]] = {}
    now: Optional[Tuple[str, str]] = None                # the period of the last column that is not of the year before
    beside = []                                          # columns headed Vorjahr and no more: of the year before that one
    for c in said:
        p, how = when.of(own[c], wide[c])
        if how == "beside" and now is None:
            beside.append(c)
        elif how == "beside":
            p = (shift(now[0], -12), shift(now[1], -12))
        if p:
            out[c] = p
            now = now if how else p
    if beside and len({p for c, p in out.items()}) == 1 and now:
        out.update({c: (shift(now[0], -12), shift(now[1], -12)) for c in beside})
    if not out and len(said) == 1 and not _words(wide[said[0]]) and not re.search(_YEAR, wide[said[0]]):
        told = {(p[0], p[1]) for t in title for p in periods(t)}
        if len(told) == 1:
            out[said[0]] = told.pop()
    if left is not None:
        left += [t for c in said if c not in out for t in [_shown(plain.get(c) or spread.get(c), c)] if t not in left]
    return {c: out[c] for c in cols if c in out}


def _words(t: str) -> bool:
    return any(re.search(rx, t) for rx in (_SO_FAR, _THE_MONTH, _LAST_YEAR, _M))


class _When:
    """What a column's heading says of when, read with the end the title, the file's name or the other headings say."""

    def __init__(self, to: str, file: dict, across: bool, balance: bool) -> None:
        self.to, self.file, self.across, self.balance, self.whole = to, file, across, balance, False
        end = to or file["to"]
        first = file["from"] if file["from"] and not file["assumed"] and file["from"] != file["to"] else year_of(end) if end else ""
        self.full = bool(first) and end == shift(first, 11)          # the end is the last month of the business year

    def _start(self, end: str) -> str:
        """The first month of the business year, for the figures so far; "" when it runs over two calendar years and nobody says from when."""
        f = self.file
        return f["from"] if end == f["to"] and self.to == f["to"] and not f["assumed"] and f["from"] != end else "" if self.across and not getattr(_due, "first", 0) else year_of(end)

    def of(self, own: str, wide: str) -> Tuple[Optional[Tuple[str, str]], str]:
        """(its period, None when nobody can tell; how: "" of now, "old" of the year before, "beside": the year before the column beside it)."""
        near = own if _words(_LAST_YEAR.sub(" ", own)) or not _words(_LAST_YEAR.sub(" ", wide)) else wide          # (Monat above 2026 and 2025, Kumuliert above Ist and Vorjahr)
        old = bool(_LAST_YEAR.search(own + " " + wide))
        rest, how = _LAST_YEAR.sub(" ", near), "old" if old else ""
        far = bool(_SO_FAR.search(rest)) and not _THE_MONTH.search(rest)
        exact = [p for p in periods(own) if p[2] != "year"]
        above = [p for p in periods(wide) if p[2] != "year"] if not exact else []
        if exact or above:
            _, b, kind = last = max(exact or above, key=lambda p: (p[2] == "range", p[1], p[0]))
            p = (self._start(b), b) if far and kind in ("month", "day") else last[:2]
            if old and above:                            # (Oktober 2026 above Ist and Vorjahr)
                p = (shift(p[0], -12), shift(p[1], -12)) if p[0] else p
            if not p[0] or old and exact and b == self.to or old and above and self.balance and not self.full:          # (Vorjahr above, this year's month below: which?)
                return None, how
            return p, how
        years = {int(y) for y in re.findall(_YEAR, own) or re.findall(_YEAR, wide)}
        p, weak = None, False
        months, names = {_MONTHS[m[:3]] for m in re.findall(_M, rest)}, _month_names(rest)
        if self.to:
            y, m = int(self.to[:4]), int(self.to[5:])
            if names:
                a, b = names[0]
                p = (ym(y - (b > m) - (a > b), a), ym(y - (b > m), b))
            elif _THE_MONTH.search(rest):
                p = (self.to, self.to)
            elif far:
                p, weak = (self._start(self.to), self.to), not _SO_FAR.search(_JUST_YEAR.sub(" ", rest))
            elif len(months) == 1:
                n = months.pop()
                p = (ym(y - (n > m), n),) * 2
        elif self.whole and _IN_A_YEAR.fullmatch(rest) and (years or "jahr" in rest):
            p = (self.file["from"], self.file["to"])     # (2026 beside 2025, in the statement of a year)
        if p is None and old and not years:
            return None, "beside" if not self.balance or self.full else how          # (the Vorjahr of a balance sheet within the year: of its last day, or of the same one?)
        if p is None or not p[0] or len(years) > 1 or years and not self.whole and _TWO_YEARS.search(near):          # (two years in one heading; a business year, and how far in it?)
            return None, how
        by = 12 * (min(years) - int((self.to or self.file["from"])[:4])) if years else -12 if old else 0
        if by and (weak and not self.full or old and self.balance and not self.full):          # (Jahr 2025 beside October 2026: all of it, or up to October?)
            return None, how
        return (shift(p[0], by), shift(p[1], by)), "old" if by < 0 else how


def _shown(text: Optional[str], c: int) -> str:
    """A column's heading as the user is shown it, its letter when it has none."""
    return re.sub(r"\b(\d{4})-(\d\d)-(\d\d)\b", r"\3.\2.\1", text)[:60] if text else "[%s]" % _letter(c)


def _few(cols: List[Tuple[str, str]]) -> None:
    if len(cols) > MAX_PERIODS:
        raise table_text.Unreadable("too many periods")


def _bwa(sheets: List[_Sheet], name: str, out: dict, fixes: _Fixes, pages: bool) -> None:
    cols: List[Tuple[str, str]] = []                     # each period once, however many sheets show it
    rows: List[dict] = []
    at: Dict[str, dict] = {}
    titles, heads = [], []
    before: List[Optional[Tuple[str, str]]] = []         # the periods of the columns of the block before
    loose: List[str] = []                                # headings of columns whose period nobody can tell
    differ = set()
    for s in sheets:
        labels = {r: s.label(r) for r in s.order}
        figures = {r: any(v[0] in ("n", "m") for v in s.rows[r].values()) for r in s.order}
        every = [r for r in s.order if figures[r] and bwa_key(labels[r])]
        if len(every) < (1 if before else 3):
            continue
        start = 0
        for low, first, end in _head_again(s, every):
            _in_time()
            known = [r for r in every[start:start + bisect.bisect_right(every[start:], end)] if r >= first]
            start += len(known)
            left = min(c for r in known for c, v in s.rows[r].items() if v[0] == "t" and LETTERS.search(v[1]))
            amounts = [c for c in s.amounts(known, left) if not _numbers(s, known, c)]
            title = s.title(every[0])
            miss: List[str] = []
            by = _columns_by_period(s, amounts, first, title, name, low, miss)
            if not by and len(before) == len(amounts):   # (the next page of a list, its headings said once)
                by, miss = {c: p for c, p in zip(amounts, before) if p}, []
            loose += [t for t in miss if t not in loose]
            before = [by.get(c) for c in amounts]
            titles += title if not titles else []
            heads += [t for c, t in s.heads(first, amounts, low, False)[1].items() if c in by]
            for c in amounts:
                if c in by and by[c] not in cols:
                    cols.append(by[c])
            _few(cols)
            for r in s.order[bisect.bisect_left(s.order, first):bisect.bisect_right(s.order, end)]:
                if labels[r] and any(s.rows[r].get(c) is not None for c in by):
                    _bwa_row(s, r, labels[r], by, at, rows, out, fixes, differ)
    when = _period(titles, heads, name)
    if loose:
        out["left"] = loose[:12]
    cols.sort(key=lambda p: (p[1], p[0]), reverse=True)
    out.update(when)
    out["empty"] = not rows or not cols
    turned = [p for p in cols if p not in differ and _turned(rows, p)]
    if turned:
        out["turned"] = len(turned)
    out["title"] = _said(titles)
    out["cols"] = [{"from": a, "to": b, **bwa_proof(rows, (a, b), (a, b) in differ)} for a, b in cols]
    out["rows"] = [{**{k: r[k] for k in ("src", "sheet", "row", "key", "label")}, "v": [r["v"].get(p) for p in cols]} for r in rows]
    if cols and out["to"] != cols[0][1] and when["by"] != "file":
        out["to"] = cols[0][1]
    if cols and out["assumed"]:                          # the longest period up to the end that the columns show
        out["from"] = min((a for a, b in cols if b == out["to"]), default=out["from"])
        out["assumed"] = out["from"] == out["to"]


def _bwa_row(s: _Sheet, r: int, label: str, by: Dict[int, Tuple[str, str]], at: Dict[str, dict], rows: List[dict], out: dict, fixes: _Fixes, differ: set) -> None:
    key = bwa_key(label)
    row = at.get(key or fold(label))
    if row is None:
        row = at[key or fold(label)] = {**s.where(r), "key": key, "label": label[:80], "v": {}}
        rows.append(row)
    for c, p in by.items():
        try:
            v, why = cents(s.rows[r].get(c)), ""
        except Bad:
            v, why = None, "figure"
            fix = fixes.of("%s:%d" % (s.where(r)["src"], c))
            if fix:
                v = None if fix.get("out") else fix["v"]
                _unsure(out, s, r, why, "", label, c, fixed="out" if fix.get("out") else "value", **({} if v is None else {"v": v}))
            else:
                _unsure(out, s, r, why, "", label, c)
                row.setdefault("bad", []).append(p)
        if v is None:
            continue
        if p in row["v"] and row["v"][p] != v:           # two pages say two different things about one line and period: neither counts until you say which
            fix = fixes.of("%s:%d" % (s.where(r)["src"], c))
            _unsure(out, s, r, "differs", "", label, c, **({"fixed": "out"} if fix and fix.get("out") else {"fixed": "value", "v": fix["v"]} if fix else {"v": v}))
            if fix and not fix.get("out"):
                row["v"][p] = fix["v"]
            elif not fix:
                differ.add(p)
        row["v"].setdefault(p, v)


# the lines a statement may print as negative figures (costs as what they take away): turned, so that every statement reads the same
_TAKES = ("material",) + _COSTS + ("costs", "interest_paid", "other_neutral_costs", "neutral_costs", "unassigned", "income_tax")


def _turned(rows: List[dict], col: Tuple[str, str]) -> bool:
    """Turns the costs of a column that prints them negative -- only where it then adds up in every sum, and did not before."""
    if bwa_proof(rows, col)["ok"]:
        return False
    a, b = _own_costs(rows)
    mine = [r for i, r in enumerate(rows) if (r["key"] in _TAKES or (not r["key"] and a < i < b)) and r["v"].get(col)]

    def turn() -> None:
        for r in mine:
            r["v"][col] = -r["v"][col]
    turn()
    if bwa_proof(rows, col)["ok"]:
        return True
    turn()
    return False


def _own_costs(rows: List[dict]) -> Tuple[int, int]:
    """Between which rows the costs stand (those of the company's own among them): after the operating gross profit, before their sum."""
    order = [r["key"] for r in rows]
    a = next((order.index(k) for k in ("operating_gross", "other_operating", "gross") if k in order), -1)
    b = order.index("costs") if "costs" in order else -1
    return (a, b) if 0 <= a < b else (0, 0)


def _numbers(s: _Sheet, lines: List[int], c: int) -> bool:
    """A column of line numbers (1020, 1040 ...), no amounts: whole numbers that only rise."""
    have = [s.rows[r][c] for r in lines if c in s.rows[r]]
    if len(have) < 3 or any(v[0] != "n" or not re.fullmatch(r"\d{1,5}", v[1]) for v in have):
        return False
    v = [int(x[1]) for x in have]
    return all(a < b for a, b in zip(v, v[1:]))


def bwa_proof(rows: List[dict], col: Tuple[str, str], differs: bool = False) -> dict:
    """Whether a column of the statement adds up by itself: each of its sums against the lines it is made of. {"ok": True only when
    every sum that stands there fits (the operating result among them) and no figure in it is unsure, "wrong": [{key, by}]}."""
    v = {r["key"]: r["v"].get(col) for r in rows if r["key"]}
    a, b = _own_costs(rows)
    own = [r for r in rows[a + 1:b] if not r["key"]]     # cost lines of the company's own, among the others
    v["?costs"] = sum(r["v"].get(col) or 0 for r in own) if own else None
    wrong, held = [], set()
    for key, plus, minus in BWA_SUMS:
        if not any(v.get(k) is not None for k in plus + minus):
            continue
        if v.get(key) is None:                           # (a sum the statement does not print: made of its lines, for those below it)
            v[key] = sum(v.get(k) or 0 for k in plus) - sum(v.get(k) or 0 for k in minus)
            continue
        got = sum(v.get(k) or 0 for k in plus) - sum(v.get(k) or 0 for k in minus)
        if got == v[key]:
            held.add(key)
        else:
            wrong.append({"key": key, "by": v[key] - got})
    bad = differs or any(col in r.get("bad", ()) for r in rows)
    return {"ok": not wrong and not bad and "operating" in held and "gross" in held, "wrong": wrong}


# -- the statement of values --------------------------------------------------------------------------------------------------
def _proof(sheets: List[_Sheet], name: str, out: dict, fixes: _Fixes, pages: bool) -> None:
    """Accounts under the line of the balance sheet or income statement they belong to, with a value per period."""
    cols: List[Tuple[str, str]] = []
    lines: List[dict] = []
    titles, heads, parts = [], [], []
    held: Dict[Tuple[str, str], dict] = {}
    pos, by, now, came = "", {}, {}, None                # (came: the sheet and columns the periods were last said on)
    loose: List[str] = []
    table: List[Tuple[dict, dict]] = []
    found: List[Tuple[_Sheet, int, Dict[int, Tuple[str, str]], List[int]]] = []
    for s in sheets:
        col, accounts = s.accounts()
        if col is None and found:
            col = found[-1][1]
            accounts = {r: _account(s.rows[r].get(col)) for r in s.order if _account(s.rows[r].get(col))[0] and len(s.rows[r]) > 1}
        if col is not None and accounts:
            found.append((s, col, accounts, sorted(accounts)[:MAX_LINES]))
    one, astray = _one_column_each([(s, col, mine) for s, col, _, mine in found], loose)
    for s, (_, col, accounts, mine) in zip(one, found):
        marks = _marks(s, mine, col)
        amounts = [c for c in s.amounts(mine, col) if c not in marks]
        of = _marks_of(amounts, marks, {c for r in mine for c, v in s.rows[r].items() if c > col and not LETTERS.search(v[1])} - {*amounts, *marks})
        columns = {c: _Column(s, c, of.get(c), mine) for c in amounts}
        title = s.title(mine[0])
        titles += title if not titles else []
        parts.append({"s": s, "first": col})
        blocks = _head_again(s, mine)
        lost = False
        for r in s.order:
            label = s.label(r)
            if blocks and r > blocks[0][0]:              # the next headings: which column is which period from here on
                low, first, end = blocks.pop(0)
                miss: List[str] = []
                now = _columns_by_period(s, amounts, first, title, name, low, miss, True)
                if s.i in astray:
                    now, by, miss = {}, by or {-1: ("", "")}, []
                elif not now and by:
                    now, miss = _as_columns_before(s, amounts, came, by), []
                lost = not now and bool(by)
                by, came = (now, (s, amounts)) if now else (by, came)
                now = _unsaid_columns(s, now, amounts, [q for q in mine if first <= q <= end], columns, miss)
                now = _own_columns(s, now, [q for q in mine if first <= q <= end], columns, miss)
                loose += [t for t in miss if t not in loose]
                heads += [t for c, t in s.heads(first, amounts, low)[1].items() if c in now]
                cols += [now[c] for c in amounts if c in now and now[c] not in cols]
                _few(cols)
                _in_time()
            if lost and r in accounts:                   # (a page whose columns stand elsewhere, and nothing says which they are)
                fix = fixes.of(s.where(r)["src"])
                _unsure(out, s, r, "columns", accounts[r][0], accounts[r][1] or label, **({"fixed": "out"} if fix else {}))
                continue
            row = {("p", p): _marked(columns[c], r) for c, p in now.items() if s.rows[r].get(c) is not None}
            if row and (label or r in accounts):
                table.append((s.where(r), {**({0: ("t", accounts[r][0], "")} if r in accounts else {}), 1: ("t", label or accounts[r][1], ""), **row}))
            if r not in accounts:
                if label and not re.search(r"^\W*(summe|gesamt|uebertrag|zwischen)", fold(label)) and r > mine[0] - 4 and not periods(label):
                    pos = label[:80]
                continue
            no, own = accounts[r]
            entry = {**s.where(r), "no": no, "name": (own or label)[:120], "pos": pos, "v": {}}
            for c, p in now.items():
                fix = fixes.of("%s:%d" % (entry["src"], c))
                try:
                    v = columns[c].at(r)
                except Bad:
                    v = None
                    if fix:
                        v = None if fix.get("out") else fix["v"]
                        _unsure(out, s, r, "figure", no, entry["name"], c, fixed="out" if fix.get("out") else "value", **({} if v is None else {"v": v}))
                    else:
                        _unsure(out, s, r, "figure", no, entry["name"], c)
                if v is not None:
                    entry["v"][p] = v
            if (no, pos) in held:
                if held[(no, pos)]["v"] != entry["v"]:   # (the first one counts; seen by the user: said so)
                    _unsure(out, s, r, "double", no, entry["name"], first=held[(no, pos)]["row"], **({"fixed": "out"} if fixes.of(entry["src"]) else {}))
                continue
            held[(no, pos)] = entry
            lines.append(entry)
    when = _period(titles, heads, name)
    out.update(when, title=_said(titles))
    if loose:
        out["left"] = loose[:12]
    out["empty"] = not (lines and cols or out["unsure"])
    out["cols"] = [{"from": a, "to": b} for a, b in cols]
    out["lines"] = [{**e, "v": [e["v"].get(p) for p in cols]} for e in lines]
    out["chart"], out["digits"], out["digits_sure"] = skr.recognise([(e["no"], e["name"]) for e in lines])
    sums, equal, wrong = _own_sums([(at, {c if isinstance(c, int) else 2 + cols.index(c[1]): v for c, v in row.items()}) for at, row in table])
    out["checks"] = {"sums": sums, "sums_equal": equal, "sums_wrong": wrong}


class _Sides:
    """How a page of a statement of values says debit and credit. had: its columns of amounts, those with a heading alone too; pairs: (debit,
    credit) of one balance each; out: columns with a side that belong to no such pair."""

    def __init__(self, s: _Sheet, had: List[int], pairs: List[Tuple[int, int]], out: List[int]) -> None:
        self.s, self.had, self.pairs, self.out = s, had, pairs, out


_SIDE_WORDS = re.compile(r"(?i)\b(soll|haben|debit|credit|belastung(en)?|gutschrift(en)?|aktiva?|passiva?|[sh])\b")
_ALL_HEADINGS = re.compile(r"\b(konto|kontonummer|(konto)?bezeichnung|beschriftung|kontoname)\b")          # (beside both sides, above the names: every heading in that one cell)
_BALANCE_BESIDE = re.compile(r"\bsaldo\b|\bsalden\b|bestand\b|buchwert|balance")


def _side_of(text: str) -> Optional[int]:
    """1: a heading of debits (Soll, Aktiva), -1: of credits (Haben, Passiva), 0: both, None: neither."""
    t = re.sub(r"\b(eur|(konto)?bezeichnung|beschriftung|kontoname)\b|[\d./:€()\s-]+", " ", fold(text)).strip()          # (S 31.12.2026; Bezeichnung S)
    if re.fullmatch(r"[sh]( [sh])+", t):                 # (S and H of two columns, run into one on the page of a PDF)
        return ("s" in t) - ("h" in t)
    debit, credit = bool(_SOLL.search(t) or _AKTIVA.search(t)), bool(_HABEN.search(t) or _PASSIVA.search(t))
    return int(debit) - int(credit) if debit or credit else None


def _sideless(text: str) -> str:
    return re.sub(r"\s+", " ", _SIDE_WORDS.sub(" ", text)).strip(" -/|:")


def _one_column_each(pages: List[Tuple[_Sheet, int, List[int]]], left: List[str]) -> Tuple[List[_Sheet], set]:
    """Soll | Haben or Aktiva | Passiva, each balance on its side: every page with one column for the two of them, the figure with its side
    (500.00 H). Only where the headings say both sides and no account of the whole file has a figure on both -- that is what was booked, no
    balance. Columns with a side that make no such pair are taken out and listed in left: read alone, a debit of nothing would be a balance of
    nothing. Second: the pages (_Sheet.i) without headings of which nobody can tell which column is which."""
    for booked in (False, True):
        out: List[_Sheet] = []
        said: List[str] = []
        astray: set = set()
        before: Optional[_Sides] = None
        both = False
        for s, col, mine in pages:
            sides, texts = _sides_said(s, col, mine, booked)
            if sides is None and before is not None and not _own_periods(s, col, mine):
                stood = _where_it_stood(s, col, mine, before)
                if stood is None:
                    astray.add(s.i)
                else:
                    s, by = stood
                    both = both or any(_both(s, mine, (a + by, b + by)) for a, b in before.pairs)
                    s = _put_together(s, mine, before, by)
            elif sides is not None:
                before = sides
                both = both or any(_both(s, mine, p) for p in sides.pairs)
                s = _put_together(s, mine, sides)
            else:
                before = None
            out.append(s)
            said += [t for t in texts if t not in said]
        if not both:
            break
    left += [t for t in said if t not in left]
    return out, astray


def _both(s: _Sheet, lines: List[int], p: Tuple[int, int]) -> bool:
    return bool(_filled(s, p[0], lines) & _filled(s, p[1], lines))


def _own_periods(s: _Sheet, col: int, mine: List[int]) -> bool:
    """Whether a page names a period of its own above each of its columns, no two the same: a table of its own."""
    amounts = s.amounts(mine, col)
    said = [tuple(periods(t)) for t in s.heads(mine[0], amounts)[0].values()] if amounts else []
    return bool(said) and all(said) and len(set(said)) == len(said)


def _sides_said(s: _Sheet, col: int, mine: List[int], booked: bool) -> Tuple[Optional[_Sides], List[str]]:
    """What the headings of a page say of debit and credit, None: nothing; and the headings of the columns taken out."""
    words = [c for c in {c for r in mine for c in s.rows[r]} if 2 * sum(1 for r in mine for v in [s.rows[r].get(c)] if v and v[0] == "t" and LETTERS.search(v[1])) > len(mine)]
    amounts = s.amounts(mine, col)
    named: Dict[int, int] = {}
    for r in [r for r in s.order if r < mine[0]][-8:]:
        here = {c: x for c, v in s.rows[r].items() if c > col and v[0] == "t" for x in [_side_of(v[1])] if x is not None and (x or c not in words or _ALL_HEADINGS.search(fold(v[1])))}
        if len(set(here.values())) > 1:                  # (a heading of both sides: two that ran into one -- which is whose?)
            named = {c: x for c, x in here.items() if c not in words}
        elif here and not any(here.values()) and not _marks(s, mine, col):          # (each of them of both, on the page of a PDF, one of the two
            bare = [c for c in amounts if (c in here or c not in s.rows[r]) and not any(v[0] == "m" or v[1].startswith("-") for q in mine for v in [s.rows[q].get(c)] if v)]
            named = {c: 0 for c in bare} or named        # empty throughout, or all headings in one cell: no figure says its side)
    if not named:
        return None, []
    cols = sorted({*amounts, *named})
    plain, wide = s.heads(mine[0], cols)
    rest = {c: fold(_sideless(plain.get(c, ""))) for c in named}
    order, pairs = sorted(named), []
    beside = list(zip(order[::2], order[1::2]))
    if 0 in named.values():
        pass
    elif len(order) % 2 == 0 and all(named[a] != named[b] and not any(a < c < b for c in cols) and (rest[a] == rest[b] or not periods(rest[a]) or not periods(rest[b])) for a, b in beside):
        pairs = beside
    else:                                                # (Soll of two days, then Haben of both)
        for t in dict.fromkeys(rest.values()):
            same = [c for c in order if rest[c] == t]
            if len(same) == 2 and named[same[0]] != named[same[1]]:
                pairs.append((same[0], same[1]))
    pairs = [(a, b) if named[a] > 0 else (b, a) for a, b in pairs]
    other = any(_BALANCE_BESIDE.search(fold(plain.get(c, ""))) for c in amounts if c not in named)          # (Soll, Haben, Saldo: the balance stands beside them)
    again = {(c, _side_of(v[1])) for r in s.order if r > mine[0] for c, v in s.rows[r].items() if c in named and v[0] == "t" and _side_of(v[1]) is not None}
    pairs = [p for p in pairs if not booked and not other and all(named[c] == x for c, x in again if c in p)
             and not any(rx.search(fold(h.get(c, ""))) for rx in (_FLOW, _OPEN) for h in (plain, wide) for c in p)]
    out = [c for c in order if not any(c in p for p in pairs)]
    return _Sides(s, cols, pairs, out), [_shown(plain.get(c), c) for c in out if c in amounts]


def _where_it_stood(s: _Sheet, col: int, mine: List[int], before: _Sides) -> Optional[Tuple[_Sheet, int]]:
    """A page that goes on without headings, its columns of amounts numbered as on the page before, and how far to the right of them; None when nobody can tell which is which."""
    amounts, here, there = s.amounts(mine, col), s.sh.get("ends"), before.s.sh.get("ends")
    if len(amounts) == len(before.had):                  # (as many as before: in their order)
        at = dict(zip(amounts, before.had))
    elif here and there:
        near = {c: [q for q in before.had if c < len(here) and here[c] is not None and q < len(there) and there[q] is not None and abs(there[q] - here[c]) <= 4.0] for c in amounts}
        at = {c: q[0] for c, q in near.items() if len(q) == 1}
    else:
        at = {c: c for c in amounts if c in before.had}
    if len(at) < len(amounts) or len(set(at.values())) < len(at):
        return None
    if all(c == q for c, q in at.items()) and not (here and there):
        return s, 0
    by = 1 + max(c for r in s.order for c in s.rows[r])          # (behind everything that stands on the page)
    cells = {(r, by + at[c] if c in at else c): v for (r, c), v in s.sh["cells"].items()}
    return _Sheet(s.i, {**s.sh, "cells": cells, "ends": [None] * by + list(there) if there else []}), by


def _put_together(s: _Sheet, mine: List[int], sides: _Sides, by: int = 0) -> _Sheet:
    """The page with one column for each pair, where the first of the two stands, and without the columns taken out. by: how far to the right
    of the page before its columns stand."""
    cells = dict(s.sh["cells"])
    for c in sides.out:
        for r in s.order:
            if r >= mine[0]:
                cells.pop((r, c + by), None)
    for debit, credit in ((a + by, b + by) for a, b in sides.pairs):
        pair, to = (_Column(s, debit, None, mine), _Column(s, credit, None, mine)), min(debit, credit)
        for r in s.order:
            two = [s.rows[r].get(c) for c in sorted((debit, credit))]
            if two == [None, None]:
                continue
            cells.pop((r, debit), None)
            cells.pop((r, credit), None)
            if r < mine[0] or not any(v and v[0] in ("n", "m") for v in two):          # a heading: once, without the side
                texts = list(dict.fromkeys(t for v in two if v for t in [_sideless(_text(v) or v[1])] if t))
                if len(texts) == 1 and any(v and v[0] != "t" for v in two):
                    cells[(r, to)] = next(v for v in two if v and v[0] != "t")
                elif texts:
                    cells[(r, to)] = ("t", " ".join(texts), "")
                continue
            try:
                v = _pair_at(pair, r, True)
            except Bad:                                  # (as it stands there: for the user to look at)
                cells[(r, to)] = ("t", " | ".join(t for x in two if x for t in [(x[2] or _text(x) or x[1]).strip()]), "")
                continue
            if v is not None:
                cells[(r, to)] = ("m", "%d.%02d %s" % (abs(v) // 100, abs(v) % 100, "S" if v > 0 else "H"), "") if v else ("n", "0", "")
    return _Sheet(s.i, {**s.sh, "cells": cells})


def _as_columns_before(s: _Sheet, amounts: List[int], came: Optional[Tuple[_Sheet, List[int]]], by: Dict[int, Tuple[str, str]]) -> Dict[int, Tuple[str, str]]:
    """The periods of a page without headings of its own: its columns are those of the page before -- as many of them, or, where one stays
    empty, by where they end. {} when nobody can tell."""
    if came is None:
        return {}
    last, had = came
    if len(had) == len(amounts):
        return {c: by[q] for c, q in zip(amounts, had) if q in by}
    here, before = s.sh.get("ends"), last.sh.get("ends")
    out: Dict[int, Tuple[str, str]] = {}
    for c in amounts:
        if here and before:                              # (pages of a PDF: numbered anew on each)
            near = [q for q in had if c < len(here) and here[c] is not None and q < len(before) and before[q] is not None and abs(before[q] - here[c]) <= 4.0]
        else:
            near = [q for q in had if q == c]
        if len(near) != 1:
            return {}
        if near[0] in by:
            out[c] = by[near[0]]
    return out


def _filled(s: _Sheet, c: int, lines: List[int]) -> set:
    return {r for r in lines if (s.rows[r].get(c) or ("", "0", ""))[1].strip("-0. ")}


def _unsaid_columns(s: _Sheet, by: Dict[int, Tuple[str, str]], amounts: List[int], lines: List[int], columns: Dict[int, _Column], left: List[str]) -> Dict[int, Tuple[str, str]]:
    """EUR | Geschäftsjahr EUR: the accounts' own values under a heading that says no period, and beside them the sums of the lines of the
    balance sheet, on the last account of each. Where the sums add up, the values are of the sums' period -- else neither is read."""
    out, plain = dict(by), s.heads(lines[0], amounts)[0] if lines else {}
    for c in amounts:
        text = fold(plain.get(c, ""))
        if c in by or not lines or _NO_PERIOD.search(text) or _MOVED.search(text):
            continue
        d = next((q for q in amounts if q > c and q in by), None)
        mine, sums = _filled(s, c, lines), _filled(s, d, lines) if d is not None else set()
        if not sums or not sums < mine:
            continue
        try:
            now, fits = 0, True
            for r in lines:
                now += columns[c].at(r) or 0
                if r in sums:
                    fits, now = fits and now == columns[d].at(r), 0
        except Bad:
            fits = False
        shown = _shown(plain.get(c), c)
        if fits:
            out[c] = by[d]
            if shown in left:
                left.remove(shown)
        else:
            out.pop(d, None)
            left += [t for t in (shown, _shown(plain.get(d), d)) if t not in left]
    return out


def _own_columns(s: _Sheet, by: Dict[int, Tuple[str, str]], lines: List[int], columns: Dict[int, _Column], left: List[str]) -> Dict[int, Tuple[str, str]]:
    """Of two columns under one day the one of the accounts' own values: the other holds the sums of the lines of the balance sheet, on the
    last account of each -- and so does one of another day filled on those lines only. Two that are filled alike and say different things:
    neither."""
    filled = {c: _filled(s, c, lines) for c in by}
    out, sums = dict(by), []
    for p in dict.fromkeys(by.values()):
        same = [c for c in by if by[c] == p]
        if len(same) < 2:
            continue
        most = max(len(filled[c]) for c in same)
        full = [c for c in same if len(filled[c]) == most]
        keep = full[:1] if all(_alike((columns[full[0]], None), (columns[c], None), lines) for c in full[1:]) else []
        sums += [c for c in same if c not in full]
        for c in same:
            if c not in keep:
                out.pop(c, None)
        if not keep:
            left += [t for c in full for t in [_shown(s.heads(lines[0], [c])[0].get(c), c)] if t not in left]
    for c in [c for c in out if sums and filled[c] and filled[c] <= set().union(*(filled[q] for q in sums)) and len(filled[c]) < max(len(filled[q]) for q in out)]:
        out.pop(c)
        left.append(_shown(s.heads(lines[0], [c])[0].get(c), c))
    return out


# -- kept beside the file ----------------------------------------------------------------------------------------------------
_KEPT = ("name", "hidden", "rows", "cols", "merged", "row_pages", "ends")


def pack(book: dict) -> dict:
    """The table as it is kept (JSON): read anew from there whenever Kontor reads better, without the Mac's helper for PDFs."""
    return {"source": book.get("source", ""), "scan": scanned(book), "sheets": [{**{k: sh[k] for k in _KEPT if k in sh}, "cells": [[r, c, v[0], v[1], v[2][:200]] for (r, c), v in sh["cells"].items()]}
                                                         for sh in book.get("sheets") or []]}


def unpack(kept: Any) -> dict:
    """The table back from what was kept -- also from a backup somebody changed: only cells of the right kind, within the limits.
    ValueError when it is no such table."""
    if not isinstance(kept, dict) or not isinstance(kept.get("sheets"), list) or len(kept["sheets"]) > 400:
        raise ValueError("no table")
    sheets, count = [], 0
    for sh in kept["sheets"]:
        if not isinstance(sh, dict) or not isinstance(sh.get("cells"), list):
            raise ValueError("no table")
        cells: Dict[Tuple[int, int], Cell] = {}
        for e in sh["cells"]:
            if not (isinstance(e, list) and len(e) == 5 and type(e[0]) is int and type(e[1]) is int and 0 <= e[0] < 1048576 and 0 <= e[1] < 16384
                    and e[2] in ("n", "d", "p", "t", "b", "e", "m", "") and isinstance(e[3], str) and isinstance(e[4], str)):
                raise ValueError("no table")
            if e[2] in ("n", "m") and not re.fullmatch(r"-?\d{1,40}(?:\.\d{1,40})?(?: [A-Z€$£]{1,4})?", e[3]):
                raise ValueError("no table")
            cells[(e[0], e[1])] = (e[2], e[3], e[4])
            count += 1
            if count > table_text.MAX_CELLS * 2:
                raise ValueError("too many cells")
        ends = sh.get("ends")
        if not isinstance(ends, list) or len(ends) > 16384 or not all(e is None or type(e) in (int, float) and abs(e) < 1e6 for e in ends):
            ends = []
        sheets.append({"ends": ends, "name": str(sh.get("name") or "")[:200], "hidden": sh.get("hidden") is True, "cells": cells, "merged": [], "hidden_rows": set(), "hidden_cols": [], "no_value": 0,
                       "rows": max((r for r, _ in cells), default=-1) + 1, "cols": max((c for _, c in cells), default=-1) + 1})
    return {"source": str(kept.get("source") or "")[:20], "scan": kept.get("scan") is True, "sheets": sheets, "date1904": False}
