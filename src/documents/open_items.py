"""The list of open items (OPOS-Liste) an accountant hands out: every invoice of a customer or supplier that is not settled yet, with the
day it is due -- read out of a table already read by table_text or pdf_tables (accounting_files._read), and what it makes: how much is due
when, and whether it is what the trial balance of the same day says of the same customers and suppliers.

Nothing is estimated: a line without a day it is due has none (a term of payment is no day), an amount nobody can read, one without its side
or a line of which nobody knows whose it is counts only after the user said what it is. Amounts in cents, debit positive -- a claim on
a customer, a credit note of a supplier -- and credit negative."""
from __future__ import annotations

import re
from datetime import date
from typing import Any, Dict, List, Optional, Tuple

import accounting_files as files
import table_text
from accounting_files import Bad, Cell, _Column, _Sheet, _text, _unsure, fold

WHO = ("customers", "suppliers")
BUCKETS = ("later", "soon", "o30", "o60", "o90", "older", "none")          # due in more than 30 days, within 30, overdue 1-30, 31-60, 61-90, longer; no day said

_CUSTOMERS, _SUPPLIERS = re.compile(r"debitor|kunden?\b|kundin|forderung|receivable|customer"), re.compile(r"kreditor|lieferant|verbindlichkeit|payable|supplier|vendor")
_NO_ROLE = re.compile(r"\btagen?\b|\bseit\b|mahn|skonto|gezahlt|bezahlt|zahlung(?! faellig)|waehrung|\bust\b|umsatzst|\bmwst\b|steuer|status|notiz|bemerk|\bnetto\b(?! ?faellig)|kurs|nicht faellig|ueberfaellig"
                      r"|\d ?(?:-|bis) ?\d|\bab \d|\bueber \d|> ?\d|text\b")
_PAID = re.compile(r"(?<!un)(?<!nicht )(?:be|ge)zahlt|teilzahl|^zahlung(en)?$|zahlungs(betrag|eingang|ausgang|datum)|\bpaid\b|^payments?$|^(?!.*\bdue\b).*\bpayments? (amount|date|received|made)\b")          # (beside a plain amount: what is open is less, or nothing)
_NOT_PAID = re.compile(r"[-–—\s]*|0+([.,]0+)?( ?(€|eur))?|nein|no|offen|open|unbezahlt")
_DUE = re.compile(r"faellig|zahlbar bis|zahlbar am|\bdue\b")
_DATE = re.compile(r"datum\b|\bdat\b|\bdate\b|\btag\b")
_REF = re.compile(r"(rechnung|beleg|\bre\b|\brg\b|\brech|\bop\b|posten|dokument|invoice)\w*[-. /]*(nr|nummer|no|number)\b|belegfeld|^(rechnung|beleg|posten|invoice)$")
_ACCOUNT = re.compile(r"^(personen-?|debitoren-?|kreditoren-?|kunden-?|lieferanten-?)?(konto|kto|account)\b(?!.*(bez|name|beschr))|^(debitor|kreditor|kunde|lieferant|personenkonto)\w*[-. ]*(nr|nummer|no)\b|^(debitor|kreditor)$")
_ACCOUNT_TOO = re.compile(r"^(konto|kto)\b.* (name|bezeichnung|rechnung\w*|beleg\w*)\b")
_NAME = re.compile(r"bezeichnung|\w*name\b|beschriftung|^(kunde|lieferant|firma|geschaeftspartner|customer|supplier)$")
_OPEN = re.compile(r"\boffen|\brest|\bopen\b|\bop-?betrag")
_SALDO = re.compile(r"\bsaldo\b|\bbalance\b")
_AMOUNT = re.compile(r"betrag|brutto|\bamount\b|^eur$|^€$|^wert$")
_DAY_AND_FIGURE = re.compile(r"^\s*\d{1,2}\.\d{1,2}\.(\d{4}|\d\d)?\s+[-+]?[\d.]+,\d\d(\s*(-|S|H|EUR|€))*\s*$|^\s*\d{4}-\d\d-\d\d\s+[-+]?[\d.,]+\s*$")
_SUM_AT = re.compile(r"^\W*(end-?|zwischen)?(summe|gesamtsumme|gesamt|saldo|salden|total)\W*(per|zum|am|bis|vom|stand)\b")
_SUM_DAY = re.compile(r"^\W*(end-?|zwischen)?(summen?|gesamtsumme|gesamtsaldo|gesamtbetrag|gesamt|saldo|salden|total|offene posten)\b")
_SUM = re.compile(r"^\W*(end-?)?(summe|gesamt|uebertrag|zwischen|saldo\b|salden\b|total\b)")
_AS_OF = re.compile(r"(?<!faellig )\b(?:stand|stichtag|per|zum|as of)\b\D{0,14}?(\d\d?)\. ?(\d\d?)\. ?(\d{4}|\d\d)\b")


def last_day(month: str) -> str:
    """The last day of a month ("2026-10" -> "2026-10-31")."""
    y, m = int(month[:4]), int(month[5:])
    return date.fromordinal(date(y + m // 12, m % 12 + 1, 1).toordinal() - 1).isoformat()


def _iso(y: str, m: str, d: str) -> str:
    try:
        return date(int(y) + (2000 if len(y) == 2 else 0), int(m), int(d)).isoformat()
    except ValueError:
        return ""


def day(cell: Optional[Cell]) -> str:
    """The day a cell says, "" when it says none that can be read."""
    if cell is None:
        return ""
    if cell[0] == "d":
        m = re.match(r"(\d{4})-(\d\d)-(\d\d)", cell[1])
        return _iso(*m.groups()) if m else ""
    m = re.fullmatch(r"\s*(\d\d?)[./-] ?(\d\d?)[./-] ?(\d{4}|\d\d)\s*", cell[1]) if cell[0] == "t" else None
    return _iso(m.group(3), m.group(2), m.group(1)) if m else ""


SAID = 200                 # characters of a cell a heading is looked for in


def _who_said(text: str) -> str:
    """Whose items a heading names: "customers", "suppliers", "" -- neither, or both."""
    t = fold(text[:2 * SAID])
    c, s = bool(_CUSTOMERS.search(t)), bool(_SUPPLIERS.search(t))
    return "" if c == s else WHO[0] if c else WHO[1]


def who_of(no: str, said: str = "") -> str:
    """Whose account it is: as the heading says; else by its number (DATEV: of five digits and more, 1-6 at the front customers, 7-9 suppliers)."""
    return said or ("" if len(no) < 5 or no[0] == "0" else WHO[0] if no[0] in "123456" else WHO[1])


def _roles(texts: Dict[int, str]) -> Dict[str, int]:
    """What each column holds, by its heading: due, date, ref, account, name, and of the amounts soll and haben, open, saldo, amount;
    beside a balance alone the column whose heading names an amount among other things ("beside": two headings run into one on a page), or
    an amount that is not the item's ("aside": a discount, a reminder's fee, another currency -- no figure in it leaves nothing open)."""
    out: Dict[str, int] = {}
    dates, named, balances = [], [], set()
    for c, text in sorted(texts.items()):
        f = fold(text[:SAID]).strip(" .:")
        if not f:
            continue
        if _PAID.search(f):
            out.setdefault("paid", c)
            continue
        amount = _AMOUNT.search(f) or _SALDO.search(f)
        if re.search(r"(betrag|brutto|amount)\b", f):
            named.append((bool(_NO_ROLE.search(f)), c))          # (a discount's amount only where no other is named)
        side = files._side_of(f)
        if side == 0 and not re.search(r"\bsoll (.* )?haben\b|\bhaben (.* )?soll\b", f):          # (S/H: a column of marks; two headings run into one on a page: the one column of amounts there is)
            continue
        amount = amount or side == 0
        if _DUE.search(f) and re.search(r"datum .*faellig|faellig\w*( am)? (rechnungs|beleg)", f):          # (two days under one heading: which one stands there?)
            role = "either"
        elif side and _DUE.search(f):                      # (Fälligkeit Soll: the same -- the day stands under it)
            role = "due"
        elif side:
            role = "soll" if side > 0 else "haben"
        elif _DUE.search(f) and not amount and not re.search(r"\btagen?\b|\bseit\b|nicht|ueberfaellig|skonto|status|\d", f):
            role = "due"
        elif _NO_ROLE.search(f):
            continue
        elif _ACCOUNT_TOO.search(f):                     # (Konto Bezeichnung, Konto Name Rechnung: one column of them)
            for role in ["account"] + ["ref"] * bool(re.search(r"rechnung|beleg", f)) + ["name"] * bool(re.search(r"\bname\b|bezeichnung", f)):
                out.setdefault(role, c)
            continue
        elif _DATE.search(f):
            dates.append((0 if re.search(r"rechnung|\bre\b|\brg\b|invoice", f) else 1 if "beleg" in f else 2, c))
            continue
        elif _OPEN.search(f) and "nr" not in f and "nummer" not in f:
            role = "open"
            balances |= {c} if _SALDO.search(f) else set()
        elif _REF.search(f):
            role = "ref"
        elif amount:
            role = "saldo" if _SALDO.search(f) else "amount"
        elif _ACCOUNT.search(f):
            role = "account"
        elif _NAME.search(f):
            role = "name"
        else:
            continue
        out.setdefault(role, c)
    if dates:
        out["date"] = min(dates)[1]
    if out.get("open") in balances and "amount" in out and not {"saldo", "soll", "haben"} & set(out):          # ("Offener Saldo" beside the amount: may be the sum so far as any other)
        out["saldo"] = out.pop("open")
    named = [x for x in named if x[1] != out.get("saldo")]
    if named and "saldo" in out and not {"amount", "open", "soll", "haben"} & set(out):
        out["aside" if min(named)[0] else "beside"] = min(named)[1]
    return out


def _is_head(roles: Dict[str, int]) -> bool:
    return bool({"soll", "haben", "open", "saldo", "amount"} & set(roles)) and len({"due", "date", "either", "ref", "account", "name"} & set(roles)) >= 2


class _Page:
    """The lines under one heading: which column is what."""

    def __init__(self, s: _Sheet, roles: Dict[str, int], lines: List[int], runs: bool = False) -> None:
        self.s, self.roles, self.lines, self.runs = s, roles, lines, runs          # (runs: another page of the list shows that its balance is the sum so far)
        self.pair: Optional[Tuple[_Column, Optional[_Column]]] = None
        self.beside: Optional[_Column] = None
        self.way, self.open, self.alone = 1, False, False
        if "saldo" in roles and not {"amount", "open", "soll", "haben"} & set(roles):          # (a page may run "Fällig" and "Betrag" into one: the balance may still be the sum so far of the figures there)
            c = next((c for c in sorted({c for r in lines for c in s.rows[r]} - set(roles.values()) | {roles[k] for k in ("beside", "aside") if k in roles}) if self._in_every_line(c, c == roles.get("aside")) and self._runs(c, roles["saldo"])), None)
            self.roles = roles = {**roles, **({} if c is None else {"amount": c})}
            if c is None:                                # (one line alone shows neither: with its amount run into the day beside it, whether the balance is its own nobody can tell)
                into = next((c for c in sorted({c for r in lines for c in s.rows[r]} - set(roles.values()) | {roles[k] for k in ("aside",) if k in roles}) if any(_DAY_AND_FIGURE.match(_text(v)) for r in lines for v in [s.rows[r].get(c)] if v is not None)), None)
                self.beside = None if into is None else self._column(into)
        if len({"soll", "haben"} & set(roles)) == 1 and "open" not in roles:          # (one side alone: every figure is on it)
            self.way, c = (1, roles["soll"]) if "soll" in roles else (-1, roles["haben"])
            self.one, self.cols = _Column(s, c, None, lines), [c]
            self.sided, self.plain = True, False
            return
        if "soll" in roles and "open" not in roles:
            self.pair = _Column(s, roles["soll"], None, lines), _Column(s, roles["haben"], None, lines)
            self.cols = [roles["soll"], roles["haben"]]
        else:
            c = roles.get("open", roles.get("saldo", roles.get("amount", -1)))
            if "open" not in roles and "saldo" in roles and "amount" in roles:
                way, own = self._way(roles["amount"], roles["saldo"])
                self.runs = runs or way == "runs"
                self.open = not runs and (way == "mixed" or way == "runs" and own)          # (the sum so far or each its own: both could be, or neither is)
                self.alone = way == "off" and own           # (the balance is no sum so far, and can be each line's own)
                c = roles["amount"] if self.runs else c
                self.beside = None if self.runs else self._column(roles["amount"])
            elif "open" not in roles and "saldo" in roles and "beside" in roles:          # (Fälligkeitsdatum Betrag: "08.07.2026 30.904,21" -- the line's amount is there, the balance may be the sum so far)
                self.beside = self._column(roles["beside"])
            self.one, self.cols = self._column(c), [c]
        self.sided = self.pair is not None or self.one.mark is not None or self.one.sided
        self.plain = self.pair is None and self.cols == [roles.get("amount")]          # (the invoice's amount: what of it is open, no column says)

    def _column(self, c: int) -> _Column:
        mark = files._marks_of([c], [m for m in files._marks(self.s, self.lines, -1) if m > c][:1], []).get(c)
        return _Column(self.s, c, mark, self.lines)

    def _runs(self, amount: int, saldo: int) -> bool:
        return self._way(amount, saldo)[0] == "runs"

    def _in_every_line(self, c: int, other: bool) -> bool:
        """Whether a column whose heading says no amount could hold the items' amounts all the same: each item has one there. A reminder's fee
        of 5,00 can be by chance just what the next balance is more -- and where the heading names such a thing (other), one line that adds up
        is no proof: the balance begins with the first amount, or it adds up more than once."""
        rows = [r for r in self.lines if self.told(r) and self.cell(r, "saldo") is not None]
        if any(not re.search(r"\d", _text(v)) if v is not None and v[0] == "t" else v is None for r in rows for v in [self.s.rows[r].get(c)]):
            return False
        if not other:
            return True
        a, b, figures = self._column(c), self._column(self.roles["saldo"]), []
        for r in rows:
            try:
                figures.append((a.at(r), b.at(r)))
            except Bad:                                      # (the day and the amount run into one: the line's amount is there -- "2 %", "80,00 USD" are none)
                if not _DAY_AND_FIGURE.match(_text(self.s.rows[r].get(c))):
                    return False
                figures.append((None, None))
        return any(x == y for x, y in figures[:1] + figures[-1:]) or any(
            sum(f[k][1] + f[k + 1][0] == f[k + 1][1] for k in range(len(f) - 1) if None not in f[k] + f[k + 1]) > 1 for f in (figures, figures[::-1]))

    def _way(self, amount: int, saldo: int) -> Tuple[str, bool]:
        """What the balance beside the amounts is: "runs" (the sum so far, from the first line down or -- the newest first -- from the last
        one up), "mixed" (it adds up for one customer here and not there), "off" (nowhere), "" (nothing says); second: could each be what is left
        of its amount? What was paid of a line, in a column of its own, is no part of the sum any more."""
        paid = self._column(self.roles["paid"]) if "paid" in self.roles else None
        a, b, figures, block, total = self._column(amount), self._column(saldo), [], 0, None
        for r in self.lines:
            texts = [_text(v) for v in self.s.rows[r].values() if v[0] == "t"]
            if any(_SUM.search(fold(t)) for t in texts) and not self.told(r):          # (a customer may be called "Gesamtschule")
                try:
                    total = b.at(r)                         # (the last one: of the whole list)
                except Bad:
                    total = None
                continue
            who, x, y = _text(self.cell(r, "account")).strip() if "account" in self.roles else "?%d" % r, None, None
            try:
                y = b.at(r)
                x = a.at(r)
                off = paid.at(r) if paid and x is not None else None
                x = x if not off or x is None else x - abs(off) * (1 if x > 0 else -1)
            except Bad:                      # (a page may run the day and the amount into one: the sum goes on from the balance there)
                figures.append((who or block, None, y))
                continue
            if x is None or y is None:
                block += 1                                 # (an account's own line above its items)
                continue
            figures.append((who or block, x, y))
        own = all(x is None or y is None or (x > 0) == (y > 0) and abs(y) <= abs(x) for _, x, y in figures)
        if own and total is not None and all(x is not None and y is not None for _, x, y in figures):          # (both could be: the list's own total says which figures it adds up)
            whole, left = sum(x for _, x, _ in figures), sum(y for _, _, y in figures)
            if total == left != whole:
                return "off", own
            own = total != whole                         # (a list of what is left adds up what is left)
        said = [self._so_far(f) for f in (figures, figures[::-1])]
        return next((w for w in ("runs", "mixed", "") if w in said), "off"), own

    @staticmethod
    def _so_far(figures: List[Tuple[Any, Optional[int], Optional[int]]]) -> str:
        """... in the order given. Within one customer every line has to add up; from one to the next the sum goes on or starts anew."""
        fits, fails, on, off, before, last = 0, 0, 0, 0, None, None
        for who, x, y in figures:
            if before is not None and x is not None and y is not None:
                adds = before + x == y
                if who == last:
                    fits, fails = fits + (adds and x != y), fails + (not adds)
                else:
                    on, off = on + (adds and x != y), off + (not adds and x != y)
            before, last = y, who
        return "runs" if not fails and (fits or on and not off) else "mixed" if fits else "off" if fails or off else ""

    def dated_sum(self, r: int) -> bool:
        """A total with the day it is reckoned to ("Summe per 31.10.2026"), of no customer: no item, though it has a day. (Whether it is one,
        what stands above it says: sum_there.)"""
        return bool(_SUM_DAY.search(self._said(r))) and not files._account(self.cell(r, "account"))[0]

    def _said(self, r: int) -> str:
        return fold(" ".join(_text(v) for _, v in sorted(self.s.rows[r].items()) if v[0] == "t"))

    def sum_there(self, r: int, fits: bool, customer: bool) -> bool:
        """... it is one where it comes to what stands above it (fits); else only in the words of one -- "Saldo vom 31.12." below a
        customer's name is what he owed before, an item of his."""
        said = self._said(r)
        return self.dated_sum(r) and (fits or bool(_SUM_AT.search(said)) and not (customer and re.search(r"^\W*sald(o|en)\b", said)))

    def told(self, r: int) -> bool:
        """Whether a line is an item: it has a day, or a customer and an invoice."""
        ref = _text(self.cell(r, "ref"))
        return not self.dated_sum(r) and (any(day(self.cell(r, k)) for k in ("date", "due", "either")) or
                                          bool(ref) and bool(files._account(self.cell(r, "account"))[0] or self.roles.get("name") != self.roles.get("account") and _text(self.cell(r, "name"))))

    def has(self, r: int) -> bool:
        return any(not files._NOTHING.match(v[1]) for c in self.cols for v in [self.s.rows[r].get(c)] if v is not None)

    def at(self, r: int) -> Optional[int]:
        return files._pair_at(self.pair, r) if self.pair else self._one_at(r)

    def _one_at(self, r: int) -> Optional[int]:
        if self.open and self.has(r):                    # (either way the same figure: nothing to ask)
            whole = self._column(self.roles["amount"]).at(r) if "amount" in self.roles else None
            if whole is None or self._column(self.roles["saldo"]).at(r) != whole or self.cell(r, "paid") is not None and not files._NOTHING.match(self.cell(r, "paid")[1]):
                raise Bad
            return whole * self.way
        if self.beside is not None:                      # (an amount that cannot be read beside a balance: whether that is the line's own or the sum so far, nobody can tell -- Bad)
            whole = self.beside.at(r)
            open_ = self.one.at(r)
            if self.cols == [self.roles.get("saldo")] and "amount" in self.roles and whole and open_ and abs(open_) > abs(whole):          # (more open than it was: the sum so far, or more than this item)
                raise Bad
        v = self.one.at(r)
        return v if v is None else v * self.way

    def paid(self, r: int) -> bool:
        """Whether something was paid of this line's amount, by a column beside it -- what is open of it nobody can tell then."""
        v = self.cell(r, "paid") if self.plain else None
        return v is not None and not _NOT_PAID.fullmatch(fold(_text(v)).strip()) and not files._NOTHING.match(v[1])

    def cell(self, r: int, role: str) -> Optional[Cell]:
        return self.s.rows[r].get(self.roles[role]) if role in self.roles else None


def _pages(sheets: List[_Sheet]) -> Tuple[List[_Page], List[Tuple[_Sheet, List[int]]]]:
    """Each sheet cut where its headings stand. A sheet without any goes on in the columns of the one before, when it has as many; second:
    those of which nobody can tell -- also where no day stands in its column of days, or a figure in that of the days due (as many columns, but others: one split, two run into one)."""
    out: List[_Page] = []
    astray: List[Tuple[_Sheet, List[int]]] = []
    for s in sheets:
        cuts: List[Tuple[int, Dict[str, int]]] = []      # (a heading's last line, the columns under it)
        above: Dict[int, str] = {}
        for i, r in enumerate(s.order):
            files._in_time()
            cells = s.rows[r]
            if any(v[0] in ("n", "m") for v in cells.values()):
                above = {}
                continue
            mine = {c: _text(v)[:SAID] for c, v in cells.items() if v[0] == "t"}
            above = {c: t[-2 * SAID:] for c, t in above.items()}          # (a heading of a few lines, however long the text above it)
            both = {c: " ".join(t for t in (above.get(c), mine.get(c)) if t) for c in {*above, *mine}}
            said = max((_roles(mine), _roles(both) if _roles(mine) and not any(files._account(v)[0] for v in cells.values()) else {}), key=lambda x: (_is_head(x), len(x)))
            if _is_head(said):
                if cuts and i and cuts[-1][0] == s.order[i - 1]:
                    cuts.pop()                           # (a heading of two lines)
                cuts.append((r, said))
            above = both if above else mine
            if len(mine) < 2 and not _is_head(said):
                above = {}
        if not cuts:
            rows = [r for r in s.order if any(v[0] in ("n", "m") for v in s.rows[r].values())]
            last = out[-1] if out else None
            if last and rows:
                width = lambda x, lines: sorted({c for r in lines for c in x.rows[r]})
                here, there = width(s, rows), width(last.s, last.lines)
                at = dict(zip(there, here))
                days = [[v for r in rows for v in [s.rows[r].get(at.get(last.roles.get(k, -1), -1))] if v is not None and not files._NOTHING.match(v[1])] for k in ("date", "either")]
                figure = lambda x, lines, c: any(v is not None and v[0] in ("n", "m") and not day(v) for r in lines for v in [x.rows[r].get(c)])
                late = last.roles.get("due", -1)
                moved = late in at and figure(s, rows, at[late]) and not figure(last.s, last.lines, late)
                stands = lambda x, c: (x.sh.get("ends") or [None] * (c + 1))[c:][:1] or [None]          # (where the figures of a column end on the page: debit and credit run into one column on
                other = any(a is not None and b is not None and abs(a - b) > 4 for k in ("soll", "haben", "open", "saldo", "amount") if last.roles.get(k, -1) in at          # each page, the
                            for a, b in zip(stands(last.s, last.roles[k]), stands(s, at[last.roles[k]])))          # one there, the other here)
                if len(here) == len(there) and not moved and not other and all(any(day(v) for v in col) for col in days if col):
                    out.append(_Page(s, {k: at[c] for k, c in last.roles.items() if c in at}, s.order))
                else:
                    astray.append((s, rows))
            continue
        for i, (r, said) in enumerate(cuts):
            end = cuts[i + 1][0] if i + 1 < len(cuts) else 1 << 30
            lines = [q for q in s.order if r < q < end]
            if lines:
                out.append(_Page(s, said, lines))
    # (a last page of one line cannot show it itself: its balance was taken for what is open of that line)
    running, unclear = [p.roles for p in out if p.runs and not p.open], [p.roles for p in out if p.runs and p.open]
    for i, p in enumerate(out):
        like = lambda those: next((q for q in those if set(q) == set(p.roles) or set(q) == {*p.roles, "amount"} and q["saldo"] == p.roles["saldo"]), None)
        if p.runs and not p.open:
            continue
        if like(running) and p.alone or not like(running) and like(unclear) and not p.alone:          # (the pages contradict each other; or the other one could be either, and so could this: asked)
            p.open = True
        elif like(running):
            like = like(running)
            out[i] = _Page(p.s, {"amount": like["amount"], **p.roles}, p.lines, True)
    return out, astray


def as_of(texts: List[str], name: str) -> str:
    """The day the list is of, where it names one (Stand, per, zum)."""
    for t in [fold(x)[:400] for x in texts] + [fold(re.sub(r"[_]+", " ", name))]:
        days = {_iso(y, m, d) for d, m, y in _AS_OF.findall(files._PRINTED.sub(" ", t))} - {""}
        if len(days) == 1:
            return days.pop()
        if days:
            return ""
    return ""


def read(sheets: List[_Sheet], name: str, out: dict, fixes: Any, pages: bool) -> None:
    """The lines of the list into out: {"src", "row", "no", "name", "who", "ref", "date", "due", "v"}, with the day it is of ("asof"), whose
    items it holds ("who") and its own sums."""
    parts, astray = _pages(sheets)
    head = {p.s.i: p.lines[0] for p in reversed(parts)}
    titles = [t for s in sheets if s.i in head or s is sheets[0] for t in s.title(head.get(s.i, files.HEAD_ROWS))]
    asof = as_of(titles, name)
    when = {"from": asof[:7], "to": asof[:7], "by": "file", "assumed": False} if asof else dict(files._period(titles, [], name), assumed=False)
    when.pop("year", None); when.pop("end", None); when.pop("begin", None)
    when["from"] = when["to"]
    out.update(when, title=files._said(titles), asof=asof or (last_day(when["to"]) if when["to"] else ""))
    general = _who_said(" ".join(titles[:12] + [re.sub(r"[_\-]+", " ", name)]))
    items: List[dict] = []
    balances: List[dict] = []                            # (an account with its balance alone: the sum of its items, or all that is said of it)
    checks = {"sums": 0, "sums_equal": 0, "sums_wrong": []}
    now = {"no": "", "name": ""}
    since = part = 0                                     # (the items since the last account and the last sum of several)
    sheet, section = -1, general
    for p in parts:
        s = p.s
        files._in_time()
        if s.i != sheet:
            sheet, section = s.i, _who_said(s.name) or general
            above = [_who_said(t) for t in s.title(p.lines[0])]          # (once a sheet, of its first lines)
            section = next((w for w in reversed(above) if w), section)
        for r in p.lines:
            if len(items) >= files.MAX_LINES:                # (never a list read in part)
                raise table_text.Unreadable("more than %d items" % files.MAX_LINES)
            if not r % 256:
                files._in_time()
            cells = s.rows[r]
            no, own = files._account(p.cell(r, "account"))
            word = p.cell(r, "account") if not no else None
            two = p.roles.get("name") == p.roles.get("account")
            label = ("" if two else _text(p.cell(r, "name"))) or own or (_text(word) if word and word[0] == "t" else "")
            ref = _text(p.cell(r, "ref"))
            if p.roles.get("ref", -1) == p.roles.get("account"):
                ref, label = ("", label) if no else (ref, "")
            told = any(day(p.cell(r, k)) for k in ("date", "due", "either")) or bool(no or label) and bool(ref)
            amount, first = p.has(r), s.label(r)
            if not amount and not told:                  # a customer or supplier, a part of the list -- or nothing
                got = next(((n, m or next((_text(v) for k, v in sorted(cells.items()) if k > c and v[0] == "t"), "")) for c, v in sorted(cells.items()) for n, m in [files._account(v)] if n), None)
                if got and got[1]:
                    now, since = {"no": got[0], "name": got[1][:120]}, len(items)
                elif _who_said(first) and not any(v[0] in ("n", "m") for v in cells.values()):
                    section, now = _who_said(first), {"no": "", "name": ""}
                continue
            fix = fixes.of(s.where(r)["src"])
            v, bad = None, False
            try:
                v = p.at(r)
            except Bad:
                bad = True
            summed = next((t for t in (_text(x) for _, x in sorted(cells.items()) if x[0] == "t") if _SUM.search(fold(t))), "")
            over = lambda: next((x for x in (items[since:], items[part:], [i for i in items if i["part"] == (sheet, section)], [i for i in items if i["sheet no"] == sheet], items) if x and abs(sum(i["raw"] for i in x)) == abs(v or 0)), None)
            if told and p.dated_sum(r) and p.sum_there(r, bool(v) and over() is not None, bool(now["no"] or now["name"]) and items[since:] == []):
                told, summed = False, summed or first
            if not told and (summed or not (no or label)):
                if bad or v is None:
                    continue
                scope = over()
                if scope is not None:
                    checks["sums"] += 1
                    checks["sums_equal"] += 1
                    for i in scope:
                        i["proven"] = True
                elif summed:
                    checks["sums"] += 1
                    checks["sums_wrong"].append({"row": r + 1, "label": summed[:80], "by": abs(v) - abs(sum(i["raw"] for i in items[since:]))})
                elif fix is None or fix.get("out"):
                    _unsure(out, s, r, "group", **({"fixed": "out"} if fix else {}), v=v)
                else:
                    items.append({**s.where(r), **now, "ref": "", "date": "", "due": "", "v": fix["v"], "raw": fix["v"], "sided": True, "said": section, "part": (sheet, section), "sheet no": sheet, "proven": True})
                    _unsure(out, s, r, "group", now["no"], now["name"], fixed="value", v=fix["v"])
                part = len(items) if summed and scope is not None else part
                continue
            if no or label:
                if (no, label) != (now["no"], now["name"]) and not (no and no == now["no"]):
                    since = len(items)
                now = {"no": no, "name": label[:120]} if no != now["no"] or not no else {"no": no, "name": now["name"] or label[:120]}
            x = {**s.where(r), **now, "ref": ref[:60], "date": day(p.cell(r, "date")), "due": day(p.cell(r, "due")), "v": v, "raw": v or 0, "sided": p.sided, "said": section,
                 "part": (sheet, section), "sheet no": sheet, "proven": False}
            late = p.cell(r, "due") or p.cell(r, "either")
            if (late is not None and not files._NOTHING.match(late[1]) and not x["due"]) or (x["due"] and x["date"] and x["due"] < x["date"]):
                x["due"], x["unread"] = "", True         # (something stands there that is no day, or one before the invoice)
            if bad or v is None:
                if fix and not fix.get("out"):
                    x.update(v=fix["v"], raw=fix["v"], sided=True, proven=True, no=fix.get("no") or x["no"])
                    items.append(x)
                _unsure(out, s, r, "figure", x["no"], x["name"], **({} if not fix else {"fixed": "out"} if fix.get("out") else {"fixed": "value", "v": fix["v"]}))
                continue
            if fix:
                if not fix.get("out"):
                    items.append(dict(x, v=fix["v"], raw=v, sided=True, proven=True, no=fix.get("no") or x["no"], fix=True))
                else:
                    _unsure(out, s, r, "figure", x["no"], x["name"], fixed="out", v=v)
                continue
            if v and p.paid(r):
                _unsure(out, s, r, "paid", x["no"], x["name"], v=v)
                continue
            if not told and no:
                balances.append(dict(x, at=len(items)))
                continue
            if v:
                items.append(x)
    for b in balances:                                   # 10000 Meier 1.200,00 above or below its items
        mine = [i for i in items if i["no"] == b["no"] and i["part"][0] == b["part"][0]]
        if not mine:
            items += [b] if b["v"] else []
            continue
        checks["sums"] += 1
        if abs(sum(i["raw"] for i in mine)) == abs(b["raw"]):
            checks["sums_equal"] += 1
            for i in mine:
                i["proven"] = True
        else:
            checks["sums_wrong"].append({"row": b["row"], "label": ("%s %s" % (b["no"], b["name"]))[:80], "by": abs(b["raw"]) - abs(sum(i["raw"] for i in mine))})
    for s, rows in astray:
        for r in rows:
            fix = fixes.of(s.where(r)["src"])
            if fix and not fix.get("out"):
                items.append({**s.where(r), "no": fix.get("no") or "", "name": s.label(r)[:120], "ref": "", "date": "", "due": "", "v": fix["v"], "raw": fix["v"], "sided": True, "said": general, "proven": True})
            _unsure(out, s, r, "columns", "", s.label(r), **({} if not fix else {"fixed": "out"} if fix.get("out") else {"fixed": "value", "v": fix["v"]}))
    lines = _with_sides(items, out, {s.i: s for s in sheets}, fixes)
    out["lines"] = [{**{k: x[k] for k in ("src", "sheet", "row", "no", "name", "who", "ref", "date", "due", "v")}, **({"unread": True} if x.get("unread") else {})} for x in lines]
    out["who"] = [w for w in WHO if any(x["who"] == w for x in lines)]
    out["empty"] = not (lines or out["unsure"])
    out["checks"] = checks


def _with_sides(items: List[dict], out: dict, sheets: Dict[int, _Sheet], fixes: Any) -> List[dict]:
    """The items with whose they are and their side. A column with a sign and no side: customers owe what stands there plain; a list of suppliers shows
    what is owed plain too, unless most of it is negative -- then the minus is a credit, as in a ledger. Where the list does not tell (also: too much of
    it could not be read): asked once."""
    for x in items:
        x["who"] = who_of(x["no"], x["said"])
        if not x["who"] and x["proven"] and x["sided"] and (x.get("fix") or fixes.of(x["src"])):
            x["who"] = WHO[0] if x["v"] >= 0 else WHO[1]          # (what the user said it is)
    turn = {}
    for w in WHO:
        some = [x["raw"] for x in items if x["who"] == w and not x["sided"]]
        plus, total = sum(1 if v > 0 else -1 for v in some), sum(some)
        mixed = w == WHO[1] and any(not x["said"] and not x["sided"] and x["who"] == WHO[0] for x in items)          # (customers in the same column: a plain figure may be owed, or a debit)
        way = 1 if plus > 0 and total > 0 else -1 if plus < 0 and total < 0 else 0
        unread = sum(1 for u in out["unsure"] if u["why"] == "figure" and not u.get("fixed") and who_of(u["no"]) in (w, ""))
        way = way if abs(plus) > unread else 0           # (figures nobody could read may be the other ones: two of three are not most of ten)
        turn[w] = fixes.side or ({1: 1, 0: 1, -1: 0} if w == WHO[0] else {1: 0 if mixed else -1, -1: 1, 0: 0})[way] if some else 1
    if fixes.side or any(not t for t in turn.values()):
        out["which_side"] = not fixes.side
    lines = []
    for x in items:
        s, fixed = sheets[int(x["src"].split(":")[0])], bool(fixes.of(x["src"]))
        if x["who"] and not x["sided"]:
            x["v"] = x["raw"] * turn[x["who"]]
        why = "account" if not x["who"] else "side" if not x["sided"] and not turn[x["who"]] else "scan" if out.get("scan") and not x["proven"] else ""
        if x.get("fix"):
            _unsure(out, s, x["row"] - 1, "scan" if out.get("scan") else "figure", x["no"], x["name"], fixed="value", v=x["v"])
        if why and not fixed:
            _unsure(out, s, x["row"] - 1, why, x["no"], x["name"], **({"v": x["v"]} if why == "scan" else {"v": x["raw"]} if why == "side" else {}))
        else:
            lines.append(x)
    if not out.get("which_side"):
        out.pop("which_side", None)
    return lines


# -- what it makes -----------------------------------------------------------------------------------------------------------
def bucket(due: str, asof: str) -> str:
    """When it is due, seen from the list's day (BUCKETS)."""
    if not due:
        return "none"
    n = (date.fromisoformat(asof) - date.fromisoformat(due)).days
    return "later" if n < -30 else "soon" if n <= 0 else "o30" if n <= 30 else "o60" if n <= 60 else "o90" if n <= 90 else "older"


def aged(lines: List[dict], who: str, asof: str) -> dict:
    """How much of the customers' or suppliers' items is due when, what is owed positive in both: {"sum", "overdue", "buckets", "people":
    [{"no", "name", "sum", "overdue", "items": [...]}] the most overdue first}. The buckets add up to the sum."""
    sign, buckets = 1 if who == WHO[0] else -1, dict.fromkeys(BUCKETS, 0)
    people: Dict[Tuple[str, str], dict] = {}
    for x in lines:
        if x["who"] != who:
            continue
        v, b = sign * x["v"], bucket(x["due"], asof)
        buckets[b] += v
        p = people.setdefault((x["no"].lstrip("0"), "" if x["no"] else x["name"]), {"no": x["no"], "name": x["name"], "sum": 0, "overdue": 0, "items": []})
        p["name"] = p["name"] or x["name"]
        p["sum"] += v
        p["overdue"] += v if b in BUCKETS[2:6] else 0
        p["items"].append({"ref": x["ref"], "date": x["date"], "due": x["due"], "v": v, "in": b, **({"unread": True} if x.get("unread") else {})})
    for p in people.values():
        p["items"].sort(key=lambda i: (i["due"] or "9999", i["date"], i["ref"]))
    return {"sum": sum(buckets.values()), "overdue": sum(buckets[b] for b in BUCKETS[2:6]), "buckets": buckets,
            "people": sorted(people.values(), key=lambda p: (-p["overdue"], -p["sum"], p["no"], p["name"]))}


def against(lines: List[dict], who: str, susa: dict, collective: Optional[int]) -> Optional[dict]:
    """The items held against the trial balance of the same day: per customer or supplier where it lists them, else their sum against the
    collective account (cents, debit positive; None: it has none). {"of": "people" | "account", "items", "books", "by", "diffs": [{"no", "name",
    "items", "books", "by"}]}, what is owed positive; None: nothing to hold it against."""
    sign = 1 if who == WHO[0] else -1
    mine: Dict[str, List[Any]] = {}
    for x in lines:
        if x["who"] == who:
            e = mine.setdefault(x["no"].lstrip("0"), [x["name"], 0])
            e[1] += sign * x["v"]
    total = sum(v for _, v in mine.values())
    have = {str(p["no"]).lstrip("0"): (p["name"], sign * p["b"]) for p in susa.get("personal") or [] if who_of(str(p["no"]).lstrip("0").ljust(5, "0")) == who}
    if have:
        books, diffs = sum(v for _, v in have.values()), []
        for no in sorted({*mine, *have} if "" not in mine else ()):          # (items of names alone: only the sums can be compared)
            a, b = mine.get(no, ["", 0])[1], have.get(no, ("", 0))[1]
            if a != b:
                diffs.append({"no": no, "name": (have.get(no) or mine.get(no))[0], "items": a, "books": b, "by": a - b})
        return {"of": "people", "items": total, "books": books, "by": total - books, "diffs": diffs}
    if collective is None:
        return None
    return {"of": "account", "items": total, "books": sign * collective, "by": total - sign * collective, "diffs": []}
