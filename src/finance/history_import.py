"""Import von Saldenverlaeufen aus Tabellen (CSV/XLSX): Langformat (Datum, Konto, Saldo), Matrix
(Zeilen = Konten, Spalten = Stichtage) oder transponiert (Zeilen = Stichtage, Spalten = Konten).
Ohne Fremdbibliotheken: XLSX liest table_text (Shared Strings, Datumsformate, Grenzen)."""
from __future__ import annotations

import csv
import io
import re
from datetime import date, datetime
from typing import Any, Dict, List, Optional, Tuple

from i18n import tr

MONTHS = {"jan": 1, "januar": 1, "january": 1, "feb": 2, "februar": 2, "february": 2, "mär": 3, "mrz": 3, "maerz": 3, "märz": 3, "mar": 3, "march": 3,
          "apr": 4, "april": 4, "mai": 5, "may": 5, "jun": 6, "juni": 6, "june": 6, "jul": 7, "juli": 7, "july": 7, "aug": 8, "august": 8,
          "sep": 9, "sept": 9, "september": 9, "okt": 10, "oct": 10, "oktober": 10, "october": 10, "nov": 11, "november": 11, "dez": 12, "dec": 12, "dezember": 12, "december": 12}

_RE_ISO = re.compile(r"^(\d{4})-(\d{1,2})(?:-(\d{1,2}))?(?:[T ].*)?$")
_RE_DE = re.compile(r"^(\d{1,2})\.(\d{1,2})\.(\d{2,4})\.?$")
_RE_MY = re.compile(r"^(\d{1,2})[./](\d{4})$")
_RE_TEXT = re.compile(r"^([A-Za-zÄÖÜäöü]{3,9})\.?\s*[ '’]?\s*(\d{2,4})$")


def parse_date_cell(v: Any) -> Optional[Tuple[str, str]]:
    """-> (JJJJ-MM, TT) oder None. Akzeptiert datetime/date, ISO, TT.MM.JJJJ, MM/JJJJ, 'Jan 2024', 'Januar 2024'."""
    if isinstance(v, datetime):
        return "%04d-%02d" % (v.year, v.month), "%02d" % v.day
    if isinstance(v, date):
        return "%04d-%02d" % (v.year, v.month), "%02d" % v.day
    if not isinstance(v, str):
        return None
    s = v.strip()
    if not s:
        return None
    m = _RE_ISO.match(s)
    if m and 1900 <= int(m.group(1)) <= 2200 and 1 <= int(m.group(2)) <= 12:
        return "%s-%02d" % (m.group(1), int(m.group(2))), "%02d" % int(m.group(3) or 1)
    m = _RE_DE.match(s)
    if m:
        y = int(m.group(3)); y = y + 2000 if y < 100 else y
        if 1 <= int(m.group(2)) <= 12 and 1 <= int(m.group(1)) <= 31:
            return "%04d-%02d" % (y, int(m.group(2))), "%02d" % int(m.group(1))
    m = _RE_MY.match(s)
    if m and 1 <= int(m.group(1)) <= 12:
        return "%s-%02d" % (m.group(2), int(m.group(1))), "31"
    m = _RE_TEXT.match(s)
    if m:
        mo = MONTHS.get(m.group(1).lower())
        if mo:
            y = int(m.group(2)); y = y + 2000 if y < 100 else y
            return "%04d-%02d" % (y, mo), "31"
    return None


def _no_such_day(v: Any) -> bool:
    """A date by its form whose day there is not (31.02.25, 30.02.2025, 13.13.2025, 31.03.225): a slip -- of which month nobody can tell."""
    m = (_RE_DE.match(v.strip()) or _RE_ISO.match(v.strip())) if isinstance(v, str) else None
    if m is None or m.group(3) is None:
        return False
    d, mo, y = (int(x) for x in (m.groups() if m.re is _RE_DE else reversed(m.groups())))
    y = y + 2000 if y < 100 else y
    try:
        date(y, mo, d)
    except ValueError:
        return True
    return not 1900 <= y <= 2200


def _checked_day(v: Any) -> None:
    if _no_such_day(v):
        raise ValueError(tr("s_tag_gibt_es_nicht") % str(v).strip()[:20])


# "1,234" and "1.234": a thousand, or one and a bit (an export with every decimal) -- the other amounts of the table say which
_EITHER = re.compile(r"-?[1-9]\d{0,2}([.,])\d{3}")
_COMMA_CENTS = re.compile(r"\.\d{3},\d|(?<![,\d])\d+,(?:\d{1,2}|\d{4,})(?!\d)|(?<!\d)0,\d")
_POINT_CENTS = re.compile(r",\d{3}\.\d|(?<![.\d])\d+\.(?:\d{1,2}|\d{4,})(?!\d)|(?<!\d)0\.\d")


def decimal_sign(cells: List[Any]) -> str:
    """How this table writes its amounts: "," (1.234,56), "." (1,234.56), "" where nothing shows it, "?" where both are there."""
    texts = [_bare(c) for c in cells if isinstance(c, str) and parse_number(c) is not None and parse_date_cell(c) is None]
    comma, point = any(_COMMA_CENTS.search(x) for x in texts), any(_POINT_CENTS.search(x) for x in texts)
    return "?" if comma and point else "," if comma else "." if point else ""


def _bare(v: str) -> str:
    """An amount without its currency and spaces, its minus in front and as Python writes it (1.234,56- and −5 are read, too)."""
    s = re.sub(r"[\s\u00a0\u202f]", "", v.replace("€", "").replace("EUR", "")).replace("\u2212", "-")
    s = s[1:] if s[:1] == "+" and s[1:2].isdigit() else s                  # (+1.234,56: a bank's plus is no part of the number)
    return "-" + s[:-1] if len(s) > 1 and s.endswith("-") and s[0].isdigit() else s


def parse_number(v: Any, sign: str = "") -> Optional[float]:
    """The number in a cell, in German or English notation (sign: the table's decimal sign, decimal_sign -- it only decides where
    a cell alone could be either: 1,234 is a thousand unless the table writes 5,50; "?": refused) -- only one Kontor calculates with: finite and within the largest
    amount it takes (model.AMOUNT_MAX, as a balance entered on the page). "nan", "inf" and "1e999" read as numbers too and
    were saved as balances: the area's figures could not be shown, and the history window could not read its own answer."""
    from model import AMOUNT_MAX
    fits = lambda x: x if x == x and abs(x) <= AMOUNT_MAX else None
    if isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        try:
            return fits(float(v))
        except OverflowError:                            # (a whole number beyond what a float holds)
            return None
    if not isinstance(v, str):
        return None
    s = _bare(v)
    if not s or s in ("-", "–"):
        return None
    neg = s.startswith("(") and s.endswith(")")
    s = s.strip("()")
    either = _EITHER.fullmatch(s)
    if either and sign == "?":
        raise ValueError(tr("s_betrag_unklar") % v.strip()[:20])
    if either and sign != either.group(1):               # a thousand
        s = s.replace(either.group(1), "")
    elif either:
        s = s.replace(",", ".")
    elif re.match(r"^-?[1-9]\d{0,2}(,\d{3}){2,}$", s):    # (1,234,567)
        s = s.replace(",", "")
    elif re.match(r"^-?[1-9]\d{0,2}(\.\d{3})+(,\d+)?$", s) or ("," in s and "." not in s):
        s = s.replace(".", "").replace(",", ".")
    elif re.match(r"^-?[1-9]\d{0,2}(,\d{3})+(\.\d+)?$", s):
        s = s.replace(",", "")
    try:
        x = fits(float(s))
    except ValueError:
        return None
    return None if x is None else -x if neg else x


# ---------------------------------------------------------------------------
# XLSX lesen (table_text: ohne Fremdbibliotheken, mit Grenzen)
# ---------------------------------------------------------------------------

MAX_GRID = 2_000_000                   # cells of one sheet up to its last value (rows times columns) at most


def read_xlsx(data: bytes) -> Dict[str, List[List[Any]]]:
    """Blattname -> Zeilen (Listen von Werten: str, float, datetime, None). Read by table_text -- within its limits (unpacked
    size, parts, cells, time; no XML entities, no part outside the file): the reader of its own that stood here had none, a
    file of a few KB could unpack to gigabytes or name a cell in row 999,999,999 (found by tests/test_attacks.py). A file that
    is no Excel file or too large: ValueError with Kontor's message."""
    import table_text
    try:
        book = table_text.read_xlsx(data)
    except table_text.Unreadable as e:                   # (a limit broken: said as such -- the file itself may be fine)
        raise ValueError(tr("s_excel_zu_gross" if re.search(r"more than|too large|too long|too many", str(e)) else "s_excel_unlesbar"))
    out: Dict[str, List[List[Any]]] = {}
    too_large = False
    for sh in book.get("sheets") or []:
        cells = {rc: v for rc, v in (sh.get("cells") or {}).items() if rc[0] >= 0 and rc[1] >= 0}     # (a cell before any row: none)
        if not cells:
            out[sh["name"]] = []
            continue
        rows, cols = max(r for r, _ in cells) + 1, max(c for _, c in cells) + 1
        if rows * cols > MAX_GRID:                       # this sheet left out, the others read
            too_large = True
            continue
        grid: List[List[Any]] = [[None] * cols for _ in range(rows)]
        for (r, c), (kind, text, _formula) in cells.items():
            grid[r][c] = _cell(kind, text)
        out[sh["name"]] = grid
    if too_large and not any(out.values()):
        raise ValueError(tr("s_excel_zu_gross"))
    return out


def _cell(kind: str, text: str) -> Any:
    """A cell of table_text as the tables here are read: a number as float, a date as datetime, a text as it is."""
    if kind == "n":
        try:
            return float(text)
        except ValueError:
            return text
    if kind == "d":
        m = re.match(r"^(\d{4})-(\d{2})-(\d{2})(?: (\d{2}):(\d{2}))?$", text)
        if m:
            try:
                return datetime(*(int(x) for x in m.groups() if x is not None))
            except ValueError:
                return text
        return text
    if kind == "b":
        return text == "TRUE"
    return text or None


# ---------------------------------------------------------------------------
# Tabellen interpretieren
# ---------------------------------------------------------------------------

def read_csv_rows(text: str) -> List[List[Any]]:
    text = text.lstrip("﻿")
    if not text.strip():
        return []
    sample = text[:3000]
    counts = {d: sample.count(d) for d in (";", "\t", ",")}
    delim = max(counts, key=lambda d: counts[d]) if any(counts.values()) else ";"
    try:                              # (newline="": a line break inside quotes, or a lone CR, read as csv means it)
        rows = [r for r in csv.reader(io.StringIO(text, newline=""), delimiter=delim) if any(str(c).strip() for c in r)]
    except csv.Error:                 # a field past csv's limit, a NUL byte, quotes that never end: no table
        raise ValueError(tr("s_csv_unlesbar"))
    if delim == ",":                  # a comma inside an amount (1,234.56 or 1234,56) not in quotes cuts it in two -- nothing rather than wrong figures
        why = _comma_trouble(rows)
        if why:
            raise ValueError(tr(why))
    return rows


# a currency beside an amount: before it a sign or a code (¥1, CHF1), behind it also a short word (234.56 Fr., 56 Euro, 12 kr)
_CUR_SIGN = r"[^\w\s.,;:()+\-−'\"]{1,3}"
_AMOUNT = re.compile(r"[(+\-−]?\s*(?:%s|[A-Z]{3})?\s*[+\-−]?\d[\d.'\u00a0 ]{0,17}?\s*(?:%s|[^\W\d_]{1,5}\.?)?\s*[+\-−)]?" % (_CUR_SIGN, _CUR_SIGN))
_AMOUNT_HEAD = re.compile(r"[(+\-−]?\s*(?:%s|[A-Z]{3})?\s*[+\-−]?\d{1,3}" % _CUR_SIGN)
_AMOUNT_TAIL = re.compile(r"\d{3}\.\d+\s*(?:%s|[^\W\d_]{1,5}\.?)?\s*[+\-−)]?" % _CUR_SIGN)
_AMOUNT_REST = re.compile(r"\d{1,3}(?:\.\d{1,2})?\s*(?:%s|[^\W\d_])" % _CUR_SIGN)      # the rest of an amount with words behind it (56 EUR Haben, 56 € S)
# heads that name the balance itself -- the ones that say "balance" before the ones that only say "amount" (Betrag;Saldo: the
# balance is read) -- and heads that name the column of the accounts' names
_VALUE_HEADS = ("saldo", "kontostand", "balance", "stand", "wert", "value", "betrag", "amount")
_ACCOUNT_HEADS = ("konto", "account", "bezeichnung")
_NAME_HEADS = frozenset(("konto", "kontoname", "account", "account name", "bezeichnung", "name"))
# heads of what stands beside a balance and names no account (Datum;Saldo;Notiz read the notes as accounts' names)
_NOTE_HEADS = frozenset("""notiz notizen note notes bemerkung bemerkungen anmerkung anmerkungen kommentar kommentare comment comments
    memo hinweis hinweise verwendungszweck zweck purpose text buchungstext beschreibung description währung currency waehrung status quelle source herkunft art typ type stichtag datum date""".split())
_LETTERS = re.compile(r"[^\W\d_]+")


def _value_head(h: Any) -> Optional[int]:
    """Does this head name the balance itself -- one of _VALUE_HEADS as a whole word (Saldo, Saldo EUR, Kontostand)? Never as a
    part of a word: Depotwert, Wertpapierdepot, Bausparer Bestand are accounts' names, the figures below them their balances.
    Returns its place in _VALUE_HEADS (the lower, the more a balance), None when it is none."""
    got = [_VALUE_HEADS.index(w) for w in _LETTERS.findall(h.lower()) if w in _VALUE_HEADS] if isinstance(h, str) else []
    return min(got) if got else None


def _value_part(h: Any) -> Optional[int]:
    """Does this head name the balance also as the last part of a word (Kontosaldo, Endsaldo, Kurswert -- not Wertpapier-Nr.)?
    Only for a column beside the accounts' names: no account is named there. Its place in _VALUE_HEADS, None when it is none."""
    words = _LETTERS.findall(h.lower()) if isinstance(h, str) else []
    got = [i for i, w in enumerate(_VALUE_HEADS) if any(x.endswith(w) for x in words)]
    return min(got) if got else None


def _note_head(h: Any) -> bool:
    """Does this head name what only stands beside a balance (Notiz, Währung, Verwendungszweck)? Then its cells name no account."""
    words = _LETTERS.findall(h.lower()) if isinstance(h, str) else []
    return bool(words) and words[0] in _NOTE_HEADS


def _account_head(h: Any, below: List[Any], valued: bool, told: bool = False) -> bool:
    """Does this head name the column of the accounts' names (Konto, Account, Bezeichnung)? Only over cells that are text:
    below "Girokonto" stand that account's balances -- each row would be an account named after its amount. Beside a column of
    the balance (valued) bare account numbers are names too -- beside one that says so as a part of a word (told: Kontosaldo)
    only under the word itself (Konto, Konto-Nr., Kontonummer, Account), never under "Girokonto"."""
    if not isinstance(h, str) or not any(k in h.lower() for k in _ACCOUNT_HEADS) or _value_head(h) is not None:
        return False
    filled = [c for c in below if c is not None and str(c).strip()]
    bare = lambda c: not isinstance(c, bool) and (isinstance(c, int) or isinstance(c, float) and c.is_integer()
                                                  or isinstance(c, str) and c.strip().isascii() and c.strip().isdigit())
    words = _LETTERS.findall(h.lower())                  # (never "Konto Kinder": an account's own name, its balances below)
    plain = any(w in ("konto", "kontonummer", "account") for w in words) and all(w in ("konto", "kontonummer", "account", "nr", "nummer", "no", "number", "id") for w in words)
    return bool(filled) and (sum(1 for c in filled if _is_text(c)) * 2 >= len(filled)
                             or (valued or told and plain) and all(bare(c) for c in filled))


def _comma_trouble(rows: List[List[Any]]) -> Optional[str]:
    """With a comma between the cells, an amount written 1,234.56 or 1234,56 without quotes is cut in two -- and the file reads
    as if it held two figures. Returns the text of the refusal where that can be, None where it cannot: never a wrong figure.
    Refused: a row wider than the head of its table (_slipped); one to three digits right before three digits with cents
    (1 before 234.56); a figure right before the rest of one with words behind it (1234 before 56 EUR Haben); a row with its
    date and more than one figure, unless the line above names each of their columns as an account (Datum,Giro,Depot or
    Datum,Tagesgeld,Depotwert -- not Datum,Saldo,Notiz: _value_head) and the row is as wide as that line; a row of several
    balances under dates that is narrower than its head. A cell counts as a figure also with a currency beside it (234.56 Fr., ¥1)."""
    if _slipped(rows):
        return "s_csv_spalten_ungleich"
    cells = [[str(c).strip() for c in r] for r in rows]
    dated = [[j for j, c in enumerate(r) if parse_date_cell(c) is not None] for r in cells]

    def figure(c: str) -> bool:
        return bool(c) and parse_date_cell(c) is None and (parse_number(c) is not None or _AMOUNT.fullmatch(c) is not None)
    first = next((i for i, d in enumerate(dated) if d and any(figure(c) for c in cells[i])), None)      # the first row with its date and a figure
    head = cells[first - 1] if first and not dated[first - 1] and any(_is_text(c) for c in cells[first - 1]) else None
    valued = any(_value_head(h) is not None for h in head or [])
    account = next((j for j, h in enumerate(head or [])
                    if _account_head(h, [r[j] for r, d in zip(cells, dated) if d and j < len(r)], valued)), None)
    # (a head with "Saldo": one balance per row -- for trusting several figures in a row also as a part of a word, "Endsaldo",
    # "Buchungsbetrag": no account is called so, and the next column may be a note left empty)
    names = head is not None and not valued and not any(k in h.lower() for h in head for k in ("saldo", "betrag", "balance", "amount"))
    above = None                                         # the head of rows of several balances: the line with their dates
    for r, d in zip(cells, dated):
        if any(_AMOUNT_HEAD.fullmatch(a) and _AMOUNT_TAIL.fullmatch(b) for a, b in zip(r, r[1:])):
            return "s_csv_spalten_ungleich"
        if (d or above is not None) and any(figure(a) and a[-1:].isdigit() and j + 1 != account and j + 1 not in d and not figure(b)
                                            and _AMOUNT_REST.match(b) for j, (a, b) in enumerate(zip(r, r[1:]))):
            return "s_csv_spalten_ungleich"
        figures = [j for j, c in enumerate(r) if j != account and figure(c)]
        if len(d) >= 2 and not figures:
            above = r
        elif d:                                          # (also with two days in it: booking and value date)
            if len(figures) > 1 and not (names and len(r) == len(head) and all(_is_text(head[j]) for j in figures)):
                return "s_csv_mehrere_zahlen"
        elif above is not None and len(r) < len(above) and len(figures) > 1:
            return "s_csv_mehrere_zahlen"
    return None


def _slipped(rows: List[List[Any]]) -> bool:
    """A row of figures wider than the head of its table: a comma in an amount split it. The head is the line before the first row
    that starts with a date (Datum,Saldo), else the first line with dates in it (Konto,2025-01-31,...); lines above it (a title) and
    rows as wide as it or narrower do not count."""
    starts = [i for i, r in enumerate(rows) if r and parse_date_cell(str(r[0]).strip()) is not None]
    if starts:
        head = len(rows[starts[0] - 1]) if starts[0] > 0 else min(len(rows[i]) for i in starts)      # no head: the narrowest row of figures
        return any(len(rows[i]) > head for i in starts)
    dated = next((i for i, r in enumerate(rows) if sum(1 for c in r if parse_date_cell(str(c).strip()) is not None) >= 2), None)
    return dated is not None and any(len(r) > len(rows[dated]) for r in rows[dated + 1:])


def _is_text(v: Any) -> bool:
    return isinstance(v, str) and v.strip() != "" and parse_number(v) is None and parse_date_cell(v) is None


def _one_day(rows: List[List[Any]]) -> List[Tuple[int, List[Tuple[int, Tuple[str, str]]]]]:
    """The head of a table of one day -- the accounts' names, beside them their balances under the date --: its line and the date's
    column, as balances_from_rows notes such lines; [] where the table is no such one."""
    dated = [(i, j) for i, r in enumerate(rows) for j, c in enumerate(r) if parse_date_cell(c)]
    if len(dated) != 1:
        return []
    i, j = dated[0]
    below = [r for r in rows[i + 1:] if r[j] is not None and str(r[j]).strip()]
    if any(c is not None and str(c).strip() and not _is_text(c) for k, c in enumerate(rows[i]) if k != j) or not below \
            or not all(parse_number(r[j]) is not None and any(_is_text(c) for k, c in enumerate(r) if k != j) for r in below):
        return []
    return [(i, [(j, parse_date_cell(rows[i][j]))])]


def _in_order(hits: list, value) -> list:
    """The rows of a list by day with the last of each day at the end: a statement starting with the newest is turned round --
    its first row of a day is that day's balance. A list whose order cannot be told (every row of one day, or as often up as
    down) with two different values on one day: ValueError, no guess."""
    days = [(mk, day) for _, (mk, day) in hits]
    up, down = sum(a < b for a, b in zip(days, days[1:])), sum(a > b for a, b in zip(days, days[1:]))
    if down > up:
        return hits[::-1]
    if up == down:
        first: Dict[Tuple[str, str], Any] = {}
        for i, (mk, day) in hits:
            v = value(i)
            if v is not None and first.setdefault((mk, day), v) != v:
                raise ValueError(tr("s_tag_mehrere_werte") % ("%s.%s.%s" % (day[-2:], mk[5:7], mk[:4])))
    return hits


def balances_from_rows(rows: List[List[Any]]) -> Dict[str, Dict[str, float]]:
    """Kontoname -> {JJJJ-MM: Saldo} (letzter Wert je Monat). Erkennt Matrix (Stichtage in einer Zeile oder Spalte)
    und Langformat (Datum, [Konto], Saldo)."""
    if not rows:
        return {}
    width = max(len(r) for r in rows)
    rows = [list(r) + [None] * (width - len(r)) for r in rows]
    best: Dict[str, Dict[str, Tuple[str, float]]] = {}
    sign = decimal_sign([c for r in rows for c in r])
    num = lambda v: parse_number(v, sign)

    def put(name: str, mk: str, day: str, v: float):
        cur = best.setdefault(name, {}).get(mk)
        if cur is None or day >= cur[0]:
            best[name][mk] = (day, v)

    # 1. Stichtage in einer Zeile (Konten als Zeilen): mindestens zwei Stichtage, Mehrheit der belegten Zellen
    date_rows = []
    for i, r in enumerate(rows):
        cols = [(j, parse_date_cell(c)) for j, c in enumerate(r) if parse_date_cell(c)]
        filled = sum(1 for c in r if c not in (None, "") and str(c).strip())
        if len(cols) >= 2 and len(cols) * 2 >= filled:
            date_rows.append((i, cols))
    # 2. Stichtage in einer Spalte (Konten als Spalten oder Langformat)
    date_cols = []
    for j in range(width):
        hits = [(i, parse_date_cell(rows[i][j])) for i in range(len(rows)) if parse_date_cell(rows[i][j])]
        filled = sum(1 for i in range(len(rows)) if rows[i][j] not in (None, "") and str(rows[i][j]).strip())
        if hits and len(hits) * 2 >= filled - 1:
            date_cols.append((j, hits))
    if not date_rows and sum(len(h) for _, h in date_cols) <= 1:          # one day over one column of balances (Konto;31.12.2025)
        date_rows = _one_day(rows)
        date_cols = [] if date_rows else date_cols
    date_rows.sort(key=lambda x: -len(x[1]))
    date_cols.sort(key=lambda x: -len(x[1]))
    if date_rows and (not date_cols or len(date_rows[0][1]) > len(date_cols[0][1])):
        hi, cols = date_rows[0]
        named = next((j for j, h in enumerate(rows[hi]) if isinstance(h, str) and h.strip().lower() in _NAME_HEADS), None)      # (Konto;Bank;31.01.2025)
        for i in range(hi + 1, len(rows)):
            r = rows[i]
            name_cells = [c for j, c in enumerate(r) if j not in {jj for jj, _ in cols} and _is_text(c)]
            if not name_cells:
                continue
            name = str(r[named]).strip() if named is not None and _is_text(r[named]) else str(name_cells[-1]).strip() if len(name_cells) > 1 and all(len(str(c)) < 6 for c in name_cells[:-1]) else str(name_cells[0]).strip()
            n = 0
            for j, c in enumerate(rows[hi]):             # (a figure under a day that there is not)
                if num(r[j]) is not None:
                    _checked_day(c)
            for j, (mk, day) in cols:
                v = num(r[j])
                if v is not None:
                    put(name, mk, day, v); n += 1
            if n == 0:
                best.pop(name, None)
        return {name: {mk: v for mk, (day, v) in m.items()} for name, m in best.items() if m}
    if date_cols:
        dj, hits = date_cols[0]
        first_row = hits[0][0]
        for r in rows:                                   # (a figure beside a day that there is not)
            if any(num(c) is not None for j, c in enumerate(r) if j != dj):
                _checked_day(r[dj])
        header_row = None
        for i in range(first_row - 1, -1, -1):
            if sum(1 for c in rows[i] if _is_text(c)) >= 1:
                header_row = i
                break
        lower = [str(c).strip().lower() if isinstance(c, str) else "" for c in (rows[header_row] if header_row is not None else [""] * width)]
        # Langformat mit Kontospalte?
        # the balance's column by its head -- a whole word (_value_head: "Wertpapierdepot" and "Depotwert" are accounts, each read
        # under its name below), the one that says "balance" most; the accounts' names by theirs, over cells that are text
        # (_account_head: "Kontostand" heads the balance, below "Girokonto" stand balances)
        ranks = {j: _value_head(h) for j, h in enumerate(lower) if j != dj and _value_head(h) is not None}
        val_col = min(ranks, key=lambda j: (ranks[j], j)) if ranks else None
        told = any(_value_part(h) is not None for j, h in enumerate(lower) if j != dj)
        acct_col = next((j for j, h in enumerate(lower) if j != dj and _account_head(h, [rows[i][j] for i, _ in hits], val_col is not None, told)), None)
        if acct_col is None:
            # Spalte mit ueberwiegend Text neben den Stichtagen = Kontoname (Langformat ohne Kopfzeile)
            for j in range(width):
                if j == dj or _note_head(lower[j]):
                    continue
                texts = sum(1 for i, _ in hits if _is_text(rows[i][j]))
                if texts and texts * 2 >= len(hits):
                    acct_col = j
                    break
        if acct_col is not None and val_col is None:
            # beside the accounts' names a figure is a balance, whatever its head says (Datum;Konto;Kontosaldo was a series
            # named "Kontosaldo" with the last account's balances): the column whose head says balance as a part of a word
            # (Kontosaldo, Endsaldo, Kurswert), else the only one with figures; of several with no head over them the last (no
            # head line); of several under heads none of which says so (Soll, Haben) nobody can tell -- none
            nums = [j for j in range(width) if j not in (dj, acct_col) and any(num(rows[i][j]) is not None for i, _ in hits)]
            part = {j: _value_part(lower[j]) for j in nums if _value_part(lower[j]) is not None}
            if part:
                val_col = min(part, key=lambda j: (part[j], j))
            elif len(nums) == 1 or not any(lower[j] for j in nums):
                val_col = nums[-1] if nums else None
            else:
                return {}
        if acct_col is not None and val_col is not None and val_col != dj:
            by_name: Dict[str, list] = {}
            for h in hits:
                by_name.setdefault(str(rows[h[0]][acct_col] or "").strip(), []).append(h)
            for name, own in by_name.items():                     # (one account after the other, or mixed: each in its own order)
                for i, (mk, day) in _in_order(own, lambda i: num(rows[i][val_col])):
                    v = num(rows[i][val_col])
                    if v is not None:
                        put(name, mk, day, v)
            return {name: {mk: v for mk, (day, v) in m.items()} for name, m in best.items() if m}
        numeric_cols = [j for j in range(width) if j != dj and sum(1 for i, _ in hits if num(rows[i][j]) is not None) >= 1]
        if val_col is not None and acct_col is None and val_col in numeric_cols:
            numeric_cols = [val_col]
            header_row = None            # 'Saldo' ist kein Kontoname: eine namenlose Serie
        if header_row is None or all(not _is_text(rows[header_row][j]) for j in numeric_cols):
            # keine Kontonamen: eine Serie (letzte numerische Spalte)
            if numeric_cols:
                j = numeric_cols[-1]
                for i, (mk, day) in _in_order(hits, lambda i: num(rows[i][j])):
                    v = num(rows[i][j])
                    if v is not None:
                        put("", mk, day, v)
            return {name: {mk: v for mk, (day, v) in m.items()} for name, m in best.items() if m}
        for j in numeric_cols:
            name = str(rows[header_row][j]).strip() if _is_text(rows[header_row][j]) else ""
            if not name:
                continue
            for i, (mk, day) in _in_order(hits, lambda i: num(rows[i][j])):
                v = num(rows[i][j])
                if v is not None:
                    put(name, mk, day, v)
        return {name: {mk: v for mk, (day, v) in m.items()} for name, m in best.items() if m}
    return {}


def balances_from_file(filename: str, data: bytes) -> Tuple[Dict[str, Dict[str, float]], List[str]]:
    """-> (Kontoname -> Monatswerte, Hinweise). XLSX: das Blatt mit den meisten Werten gewinnt."""
    fn = (filename or "").lower()
    if fn.endswith((".xlsx", ".xlsm")) or data[:2] == b"PK":
        sheets = read_xlsx(data)
        best: Dict[str, Dict[str, float]] = {}
        best_name, wrong = "", None
        for name, rows in sheets.items():
            try:
                res = balances_from_rows(rows)
            except ValueError as e:                      # (said where no other sheet has balances)
                wrong = wrong or e
                continue
            except Exception:
                continue
            if sum(len(v) for v in res.values()) > sum(len(v) for v in best.values()):
                best, best_name = res, name
        if wrong is not None and not best:
            raise wrong
        return best, ([tr("s_blatt_verwendet") % best_name] if best_name else [tr("s_keine_stichtage")])
    for enc in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
        try:
            text = data.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    else:
        text = data.decode("utf-8", errors="replace")
    return balances_from_rows(read_csv_rows(text)), []


def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", (s or "").lower().replace("ä", "ae").replace("ö", "oe").replace("ü", "ue").replace("ß", "ss")).strip()


def match_account(name: str, accounts: Dict[str, str]) -> Optional[str]:
    """Kontoname aus der Tabelle -> UUID (exakt, enthalten, Wortueberlappung)."""
    n = _norm(name)
    if not n:
        return None
    by_norm = {_norm(k): v for k, v in accounts.items()}
    if n in by_norm:
        return by_norm[n]
    toks = set(n.split())
    best, score = None, 0.0
    for k, u in by_norm.items():
        if not k:
            continue
        if k in n or n in k:
            s = 0.8 + min(len(k), len(n)) / max(len(k), len(n)) * 0.2
        else:
            kt = set(k.split())
            s = len(toks & kt) / max(1, len(toks | kt))
        if s > score:
            best, score = u, s
    return best if score >= 0.5 else None
