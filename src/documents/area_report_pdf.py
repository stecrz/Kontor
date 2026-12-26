"""The monthly or yearly report of an area as a PDF (figures: area_report.py): one or two A4 pages as a CFO hands them over -- the
main points in three to five sentences written by fixed rules (no model: every sentence is a figure of the report), assets and
debts with their course, the cash flow, what differs most from before, the properties, what is due, what a reader must know about
the data. Black on white with drawn charts (pdf_write), readable on any printer; the colour and logo of the area's letterhead
where it has them.

However much an area holds, the report has two pages at most: the largest rows are shown, the rest stands summed up in one row
("Übrige (12)") -- every table still adds up; nothing is cut off. The texts are German like every document Kontor writes for
others. The same input gives the same bytes."""
from __future__ import annotations

import math
from datetime import date
from typing import Any, Callable, Iterable, List, NamedTuple, Optional, Sequence, Tuple

import area_report as A
import pdf_write as P
from letters import DEFAULT_COLOR, MONTHS_DE

LEFT, RIGHT, TOP, FOOT = 20 * P.MM, 18 * P.MM, 16 * P.MM, 20 * P.MM
WIDTH = P.PAGE_W - LEFT - RIGHT
SIZE, SMALL, LEAD = 9.0, 8.0, 12.2
CHART_W, GAP = 142.0, 16.0                      # the chart beside a table, and the room between the two
MAX_PAGES = 2
UNKNOWN = "unbekannt"
ROLES_DE = {"cash": "Zahlungsmittel", "securities": "Wertpapiere", "term_investments": "Festanlagen", "real_estate": "Immobilien",
            "participations": "Beteiligungen", "tangibles": "Sachwerte", "receivables": "Forderungen", "other": "Sonstiges",
            "liabilities": "Verbindlichkeiten"}
GAPS_DE = {"ue_ignoriert": "nicht berücksichtigte Kategorie", "ue_unterwegs": "Geld unterwegs über das Monatsende", "ue_korrektur": "Korrektur eines Kontostands",
           "ue_anfangssaldo": "Anfangssaldo eines neu erfassten Kontos", "ue_wert": "Wertänderung", "ue_unbekannt": "Kontostand unbekannt", "ue_rest": "ohne erkannte Ursache"}
# (rows shown at most: accounts per position, deviations, properties, points due; then the height of a chart below its table, 0:
# none -- from the most to the least, until it fits. A section is never torn apart, so a tall one can leave much of a page empty)
LIMITS = [(4, 8, 12, 9, 84), (3, 7, 10, 8, 84), (2, 6, 8, 7, 84), (1, 6, 7, 6, 84), (0, 5, 6, 5, 84), (0, 4, 4, 4, 84), (0, 3, 3, 3, 84),
          (0, 3, 3, 3, 56), (0, 3, 3, 3, 0), (0, 2, 2, 2, 0), (0, 1, 1, 1, 0)]


# -- texts --------------------------------------------------------------------------------------------------------------------
def number(v: int) -> str:
    """123450 (cents) -> 1.234,50"""
    whole, frac = divmod(abs(v), 100)
    return "%s%s,%02d" % ("-" if v < 0 else "", "{:,}".format(whole).replace(",", "."), frac)


def amount(v: Optional[int], plus: bool = False) -> str:
    return UNKNOWN if v is None else ("+" if plus and v > 0 else "") + number(v)


def euro(v: int, plus: bool = False) -> str:
    return amount(v, plus) + " €"


def month_de(mk: str) -> str:
    return "%s %s" % (MONTHS_DE[int(mk[5:7]) - 1], mk[:4])


def month_short(mk: str) -> str:
    return "%s/%s" % (mk[5:7], mk[2:4])


def last_day(mk: str) -> str:
    n = A.month_no(mk) + 1
    return "%02d.%s.%s" % ((date(n // 12, n % 12 + 1, 1) - date(int(mk[:4]), int(mk[5:7]), 1)).days, mk[5:7], mk[:4])


def day_de(iso: str) -> str:
    """"2026-12-10" -> 10.12.2026, "2026-12" -> Dezember 2026"""
    return "%s.%s.%s" % (iso[8:10], iso[5:7], iso[:4]) if len(iso) >= 10 else month_de(iso) if len(iso) == 7 else iso


def period_de(key: str) -> str:
    return "%s. Quartal %s" % (key[6:], key[:4]) if "-Q" in key else month_de(key) if len(key) == 7 else key


def title_of(f: dict) -> str:
    return "%s %s" % ("Monatsbericht" if f["kind"] == "month" else "Jahresbericht", period_de(f["period"]))


def category_de(path: str) -> str:
    return path.replace(" / ", " › ") if path else "Ohne Kategorie"


def short(s: str, most: int = 60) -> str:
    """A name within a sentence: as it is, only one beyond every measure shortened."""
    s = " ".join(str(s).split())
    return s if len(s) <= most else s[:most - 1].rstrip() + "…"


def _names(items: List[str], most: int = 3) -> str:
    items = [short(x, 40) for x in items]
    if len(items) > most:
        return "%s und %d weitere" % (", ".join(items[:most]), len(items) - most)
    return " und ".join(x for x in (", ".join(items[:-1]), items[-1]) if x) if items else ""


def without_de(w: dict) -> str:
    """"ohne Depot Muster" -- the accounts the known net worth leaves out."""
    u = w["unknown"]
    return "ohne %s" % (_names([x["name"] for x in u], 2) if len(u) <= 2 else "%d Konten mit unbekanntem Stand" % len(u))


# (each part of the wealth bridge: after "durch", and by itself; by the sign of its amount)
_BY = {"operating": (("den Überschuss aus Einnahmen und Ausgaben", "Überschuss aus Einnahmen und Ausgaben"), ("den Fehlbetrag aus Einnahmen und Ausgaben", "Fehlbetrag aus Einnahmen und Ausgaben")),
       "capital_income": (("Kapitalerträge", "Kapitalerträge"), ("Kosten der Geldanlagen", "Kosten der Geldanlagen")), "interest": (("erhaltene Zinsen", "erhaltene Zinsen"), ("gezahlte Zinsen", "gezahlte Zinsen")),
       "external": (("Einlagen und Entnahmen", "Einlagen und Entnahmen"),) * 2,
       "foreign": (("Überträge von Konten in fremder Währung", "Überträge von Konten in fremder Währung"), ("Überträge auf Konten in fremder Währung", "Überträge auf Konten in fremder Währung")),
       "loans": (("aufgenommene Darlehen ohne zugeordnetes Konto", "aufgenommene Darlehen ohne zugeordnetes Konto"),
                 ("die Tilgung von Darlehen ohne zugeordnetes Konto", "Tilgung von Darlehen ohne zugeordnetes Konto")),
       "saved": (("Rückflüsse aus Investitionen ohne zugeordnetes Konto", "Rückflüsse aus Investitionen ohne zugeordnetes Konto"),
                 ("Investitionen ohne zugeordnetes Konto", "Investitionen ohne zugeordnetes Konto")), "value": (("Wertzuwächse", "Wertzuwächse"), ("Wertverluste", "Wertverluste")),
       "opening": (("Anfangssalden neu erfasster Konten", "Anfangssalden neu erfasster Konten"),) * 2,
       "correction": (("Korrekturen von Kontoständen", "Korrekturen von Kontoständen"),) * 2, "unclear": (("ungeklärte Umbuchungen", "ungeklärte Umbuchungen"),) * 2,
       "rest": (("Unterschiede zwischen Bilanz und Geldfluss", "Unterschiede zwischen Bilanz und Geldfluss"),) * 2}
# (both ways in one period: named as what they come to together)
_BOTH = {"loans": "Aufnahme und Tilgung von Darlehen ohne zugeordnetes Konto", "saved": "Investitionen ohne zugeordnetes Konto und Rückflüsse daraus"}


def _driver(br: dict, k: str, alone: bool) -> str:
    v, both = br["parts"][k], k in br["mixed"]
    said = _BOTH[k] if both and k in _BOTH else _BY[k][0 if v > 0 else 1][1 if alone else 0]
    more = ""
    same = [x for x in br["values"] if (x[1] > 0) == (v > 0)] if k == "value" else []
    if same:
        more = ", bei %s" % short(same[0][0], 40) if len(br["values"]) == 1 else ", am stärksten %s mit %s" % (short(same[0][0], 40), euro(same[0][1]))
    return "%s (%s%s%s)" % (said, "saldiert " if both else "", euro(v), more)


def _s_wealth(f: dict, on: set) -> str:
    """The net worth and what moved it -- by what: only where the cash flow is in the report and every balance is known (what was
    booked on an account left out would count among the causes, but not in the change)."""
    w, br = f["wealth"], f["bridge"]
    when = "im %s" % month_de(f["period"]) if f["kind"] == "month" else "im Jahr %s" % f["period"]
    what = "Das Nettovermögen"
    if br is None:                                          # (nothing before it in the data)
        now = w["net_worth"][0]
        if now is None:
            return "Das Nettovermögen am %s ist unbekannt; %s beträgt es %s." % (last_day(w["cols"][0]), without_de(w), euro(w["known_part"][0]))
        return "Das Nettovermögen beträgt am %s %s; für die Zeit vor %s liegen keine Stände vor." % (last_day(w["cols"][0]), euro(now), month_de(f["first"]))
    if not br["whole"]:
        now = w["net_worth"][0]                            # (known at the end, only not before: then it is said)
        what = "Das gesamte Nettovermögen ist unbekannt; %s" % without_de(w) if now is None else \
            "Das Nettovermögen beträgt am %s %s; %s (frühere Stände unbekannt)" % (last_day(w["cols"][0]), euro(now), without_de(w))
    d = br["delta"]
    if not d:
        return "%s blieb %s%s unverändert bei %s." % (what, "" if br["whole"] else "es ", when, euro(br["end"]))
    s = "%s %s%s um %s auf %s" % (what, "stieg " if d > 0 else "sank ", ("" if br["whole"] else "es ") + when, euro(abs(d)), euro(br["end"]))
    if "cash" not in on or not br["whole"]:
        return s + "."
    drivers = sorted((k for k, v in br["parts"].items() if v and (v > 0) == (d > 0)), key=lambda k: -abs(br["parts"][k]))
    against = sorted((k for k, v in br["parts"].items() if v and (v > 0) != (d > 0)), key=lambda k: -abs(br["parts"][k]))
    main = [k for k in drivers[:2] if 2 * abs(br["parts"][k]) >= abs(br["parts"][drivers[0]])]
    s += ", vor allem durch %s" % " und ".join(_driver(br, k, False) for k in main)
    if against and 4 * abs(br["parts"][against[0]]) >= abs(br["parts"][main[0]]):
        s += "; gegenläufig: %s" % _driver(br, against[0], True)
    return s + "."


def _result(v: int) -> str:
    return "ein Überschuss von %s" % euro(v) if v > 0 else "ein Fehlbetrag von %s" % euro(-v) if v < 0 else "weder Überschuss noch Fehlbetrag"


def _s_cash(f: dict, on: set) -> str:
    now, base = f["cash"]["cols"][0], f["cash"]["cols"][1]
    v = now["income"] + now["expenses"]
    s = "Einnahmen von %s standen Ausgaben von %s gegenüber: %s" % (euro(now["income"]), euro(-now["expenses"]), _result(v))
    if base["n"]:
        was = base["income"] + base["expenses"]
        of = "im Durchschnitt der %s davor" % ("%d Monate" % base["n"] if base["n"] < 12 else "zwölf Monate") if f["kind"] == "month" and base["n"] > 1 else \
            "im Monat davor" if f["kind"] == "month" else "im Vorjahr"
        if v == was:
            s += ", wie %s" % of
        elif (v > 0) == (was > 0) and v and was:            # (more of the same: a larger surplus, a larger deficit)
            s += ", %s %s als %s (%s)" % (euro(abs(abs(v) - abs(was))), "mehr" if abs(v) > abs(was) else "weniger", of, euro(abs(was)))
        else:
            s += "; %s %s" % (of, _result(was))
    return s + "."


def _s_deviation(f: dict, on: set) -> str:
    dv = f["deviations"]
    top = dv["rows"][0] if dv and dv["rows"] else None
    if not top or not top["diff"]:
        return ""
    return "Die größte Abweichung liegt bei „%s“: %s statt %s%s." % (short(top["row"] or category_de(top["category"])), euro(top["now"]), euro(top["base"]),
                                                                   " im Durchschnitt" if f["kind"] == "month" and f["cash"]["cols"][1]["n"] > 1 else " im Monat davor" if f["kind"] == "month" else " im Vorjahr")


def _s_cash_debts(f: dict, on: set) -> str:
    """Cash and debts, each as an amount above zero is read -- debts by "more" and "less" (the table has them below zero). No debt
    in the balance sheet: nothing said of it (one in another currency, or kept by its payments only, may be there all the same)."""
    w = f["wealth"]
    then = "Vormonat" if f["kind"] == "month" else "Vorjahr"
    if w["cash"][0] is None or w["debts"][0] is None:
        return ""

    def more(vals: List[Optional[int]]) -> str:
        if vals[1] is None:
            return ""
        d = abs(vals[0] or 0) - abs(vals[1])
        return " (%s als im %s)" % ("%s %s" % (euro(abs(d)), "mehr" if d > 0 else "weniger"), then) if d else " (unverändert zum %s)" % then
    cash, debts = w["cash"], w["debts"]
    s = "Die Zahlungsmittel betrugen am %s %s%s" % (last_day(w["cols"][0]), euro(cash[0]), "" if cash[1] is None else " (%s zum %s)" % (
        euro(cash[0] - cash[1], True) if cash[0] != cash[1] else "unverändert", then))
    if debts[0] > 0 or (debts[1] or 0) > 0 or not (debts[0] or debts[1]):            # (none -- or overpaid: the table has it)
        return s + "."
    return s + ", die Verbindlichkeiten %s%s." % (euro(-debts[0]), more(debts))


def _s_rent(f: dict, on: set) -> str:
    rows = [r for r in f["properties"] if "due" in r]
    if not rows or any(r[k] is None for r in rows for k in ("due", "paid", "late")):
        return ""
    want, got, late = (sum(r[k] for r in rows) for k in ("due", "paid", "late"))
    if not want and not late:
        return ""
    part = any(r.get("unseen") for r in rows)          # (of months before the bookings known nothing is claimed)
    return "Von der laut Mietverträgen fälligen Miete (%s) sind %s eingegangen; %s." % (
        euro(want), euro(got), ("in den bekannten Monaten bestehen keine Rückstände" if part else "Rückstände aus diesen Verträgen bestehen nicht") if not late else
        "aus diesen Verträgen sind %s insgesamt %s rückständig" % ("in den bekannten Monaten" if part else "bis Ende des Zeitraums", euro(late)))


# (of Fristen & Termine: what it is, what its amount is -- None: none is said --, and what several of a day are)
DATED = {"date_returns": ("Steuererklärungen {}", None, ""), "date_svz": ("Umsatzsteuer-Sondervorauszahlung {}", "", ""),
         "date_loan_end": ("Darlehen fällig", "Restschuld ", "Darlehen"), "date_extra": ("Sondertilgung geplant", "", "Darlehen"),
         "date_limit": ("Sondertilgungsrecht {} verfällt", "noch frei ", "Darlehen"), "date_lease_end": ("Mietvertrag endet", None, "Mietverhältnisse"),
         "date_invoice": ("Dauerrechnung erneuern", None, "Mietverhältnisse")}


def due_text(x: dict) -> str:
    """What is to do, in words -- without its date."""
    name, n = short(x.get("name") or "", 80), x.get("n") or 1
    many = " (%d Mietverhältnisse)" % n if n > 1 else ""
    k = x["kind"]
    if k == "unread":
        return "Nicht alle Fristen konnten berechnet werden."
    if k.startswith("vat_"):
        return "Umsatzsteuer-Voranmeldung %s%s" % (period_de(x["period"]), ": Zahlen seit der Abgabe geändert" if k == "vat_changed" else "")
    if k == "charges":
        return "Nebenkostenabrechnung %s, Zeitraum bis %s%s" % (name, month_de(x["to"]), many)
    if k == "rent_late":
        return "Rückständige Miete %s: %s%s" % (name, euro(x["amount"]), many)
    if k == "rent_notice":
        return "Neue Indexmiete ab %s mitteilen: %s%s" % (month_de(x["month"]), name, many)
    if k == "rent_index":
        return "Miete kann an den Index angepasst werden: %s%s" % (name, many)
    if k == "rent_step":
        return "Nächste vereinbarte Mietstufe: %s%s" % (name, many)
    if k == "fixed_rate":
        return "Zinsbindung endet: %s" % " · ".join(y for y in (short(x.get("loan") or "", 60), name) if y)
    if k in DATED:
        amount = " (%s%s)" % (DATED[k][1], euro(x["amount"])) if x["amount"] and DATED[k][1] is not None else ""
        many = " (%d %s)" % (n, DATED[k][2]) if n > 1 else ""
        return DATED[k][0].replace("{}", str(x.get("year") or "")) + (": " + name if name else "") + many + amount
    return "Zahlungsmittel laut Planung unter null (%s)" % euro(x["amount"])


def due_date(x: dict) -> str:
    when = day_de(x["date"]) if x["date"] else ""
    if x["kind"] == "date_limit":
        return "bis " + when
    if x["kind"] == "rent_step" and when:
        return "ab " + when
    if x["kind"] == "rent_index" and when:
        return "frühestens " + when
    if x.get("late"):
        return "überfällig" + (" seit " + when if when else "")
    return when if x["kind"] != "vat_changed" else "offen"


# (what a point due tells of: it is left out with that part of the report -- the others, VAT returns, belong to none)
ABOUT = {"rent_late": {"properties"}, "rent_notice": {"properties"}, "rent_index": {"properties"}, "rent_step": {"properties"}, "charges": {"properties"},
         "fixed_rate": {"properties"}, "cash_low": {"wealth", "cash"},
         **{"date_" + k: {"properties"} for k in ("loan_end", "extra", "limit", "lease_end", "invoice")}}


def due_in(f: dict, on: Iterable[str]) -> List[dict]:
    """The points due that go with the sections chosen."""
    on = set(on)
    return [x for x in f["due"] if x["kind"] not in ABOUT or ABOUT[x["kind"]] & on]


def _s_due(f: dict, on: set) -> str:
    todo = [x for x in due_in(f, on) if x["kind"] != "unread"]
    if not todo:
        return ""
    x, n = todo[0], len(todo)
    return "Zu tun%s: %s (%s)." % (" sind %d Punkte, zuerst" % n if n > 1 else " ist", due_text(x), due_date(x)) if due_date(x) else "Zu tun: %s." % due_text(x)


def sentences(f: dict, sections: Iterable[str]) -> List[str]:
    """The main points, three to five where the sections chosen hold as many -- each by a fixed rule from a figure of the report;
    none about a section left out."""
    on = set(sections)
    # (how much each matters, where it stands, its section, the sentence)
    rules = [(0, 0, "wealth", _s_wealth), (1, 1, "cash", _s_cash), (2, 3, "wealth", _s_cash_debts), (3, 4, "properties", _s_rent), (4, 5, "due", _s_due), (5, 2, "deviations", _s_deviation)]
    got = [(rank, at, s) for rank, at, sec, rule in rules if sec in on for s in [rule(f, on)] if s]
    return [s for _, _, s in sorted(sorted(got)[:5], key=lambda x: x[1])]


# -- laying out: each part of a page is a block -- its height, and how it is drawn from a top edge -------------------------------
class Block(NamedTuple):
    height: float
    draw: Callable[[P.Page, float], None]


class Cell(NamedTuple):
    text: str
    bold: bool = False


class Sheet:
    """The parts of one report: tables, texts and charts measured with its fonts."""

    def __init__(self, fonts) -> None:
        self.fonts = fonts

    def width(self, s: str, size: float, bold: bool = False) -> float:
        return self.fonts[1 if bold else 0].width(s, size)

    def lines(self, s: str, most: float, size: float, bold: bool = False, at_most: int = 0) -> List[str]:
        """A text in lines -- with at_most, one beyond every measure shortened in its last line."""
        got = P.wrap(s, most, size, bold, self.fonts[1 if bold else 0])
        if at_most and len(got) > at_most:
            got = got[:at_most - 1] + [P.fit(got[at_most - 1] + "…" + " " * 400, most, size, bold, self.fonts[1 if bold else 0]) or "…"]
        return got

    def text(self, s: str, size: float = SIZE, bold: bool = False, x: float = LEFT, most: float = WIDTH, after: float = 0.0, mark: str = "") -> Block:
        lead = size * 1.36
        indent = 9.0 if mark else 0.0
        ls = self.lines(s, most - indent, size, bold)

        def draw(p: P.Page, y: float) -> None:
            if mark:
                p.text(x, y - size, mark, size)
            for i, ln in enumerate(ls):
                p.text(x + indent, y - size - i * lead, ln, size, bold)
        return Block(len(ls) * lead + after, draw)

    def table(self, head: List[str], rows: List[Tuple[str, List[str], str]], x: float = LEFT, most: float = WIDTH, first: float = 96.0,
              grow: bool = True) -> Tuple[Block, float]:
        """A table: a heading per column (the first left, the others right), rows (name, numbers, kind) -- "row", "sub" (a part of
        the row above it, smaller and set in), "sum" (bold, a rule above). Each column of numbers as wide as its widest entry
        (never broken), the names take the rest and wrap; smaller where the numbers would leave the names no room. (block, width)."""
        n = len(head) - 1
        size = SIZE
        while True:
            def wide(c: int) -> float:
                heads = [self.width(w, size - 1.5) for w in head[c + 1].split("\n")]
                return max(heads + [self.width(r[1][c], size - 0.8 if r[2] == "sub" else size, r[2] == "sum") for r in rows]) + 9
            cols = [wide(c) for c in range(n)]
            if sum(cols) + first <= most or size <= 5.0:
                break
            size -= 0.25
        name_w = most - sum(cols)
        if not grow:                                    # (no wider than its longest name needs)
            name_w = min(name_w, max(first, max((self.width(r[0], size, r[2] == "sum") for r in rows), default=0) + 14))
        total = name_w + sum(cols)
        lead, hs = size * LEAD / SIZE, size - 1.5
        heads = [self.lines(h, name_w if i == 0 else 1e9, hs) if "\n" not in h else h.split("\n") for i, h in enumerate(head)]
        hh = max(len(h) for h in heads) * hs * 1.25 + 4
        laid = []
        for name, vals, kind in rows:
            sz, ind = (size - 0.8, 9.0) if kind == "sub" else (size, 0.0)
            ls = self.lines(name, name_w - ind - 6, sz, kind == "sum", 3)
            laid.append((ls, vals, kind, sz, ind, len(ls) * lead * (0.94 if kind == "sub" else 1) + (3.5 if kind == "sum" else 0)))

        def draw(p: P.Page, y: float) -> None:
            xs, at = [], x + name_w
            for c in cols:
                at += c
                xs.append(at)
            for i, h in enumerate(heads):
                for j, ln in enumerate(h):
                    p.text(x if i == 0 else xs[i - 1], y - hs - j * hs * 1.25, ln, hs, align="left" if i == 0 else "right")
            y -= hh
            p.line(x, y + 1.5, x + total, y + 1.5, 0.5, 0.35)
            for ls, vals, kind, sz, ind, h in laid:
                top = y
                if kind == "sum":
                    p.line(x, y - 0.8, x + total, y - 0.8, 0.4, 0.35)
                    top -= 3.5
                for j, ln in enumerate(ls):
                    p.text(x + ind, top - sz - 0.6 - j * lead, ln, sz, kind == "sum")
                for c, v in enumerate(vals):
                    p.text(xs[c], top - sz - 0.6, v, sz, kind == "sum", align="right")
                y -= h
        return Block(hh + sum(r[5] for r in laid), draw), total

    # -- charts: one series each, black on white, a few quiet lines for the scale -------------------------------------------------
    def chart(self, title: str, points: List[Tuple[str, Optional[int]]], bars: bool, x: float, w: float, h: float, mark: Optional[set] = None) -> Block:
        known = [v for _, v in points if v is not None]
        top, foot = 13.0, 12.5

        def draw(p: P.Page, y: float) -> None:
            unit, div = scale(known)
            p.text(x, y - 7.5, P.fit("%s, %s" % (title, unit), w, 7.5, font=self.fonts[0]), 7.5)
            if len(known) < 2:
                for i, line in enumerate(self.lines("Zu wenige Monate für einen Verlauf", w, 7.5)):
                    p.text(x, y - 24 - 10 * i, line, 7.5)
                return
            lo, hi = min(known), max(known)
            if bars:
                lo, hi = min(lo, 0), max(hi, 0)
            ticks = nice(lo, hi)
            lo, hi = min(lo, ticks[0]), max(hi, ticks[-1])
            says = [tick(t, div, ticks) for t in ticks]
            lab = max(self.width(s, 6.8) for s in says) + 4
            x0, x1, y0, y1 = x + lab, x + w, y - h + foot, y - top - 5
            at = lambda v: y0 + (v - lo) / (hi - lo) * (y1 - y0)
            every = math.ceil(8.4 / (at(ticks[1]) - at(ticks[0])))      # (a low chart names only as many as stand clear of each other)
            zero = ticks.index(0) if 0 in ticks else 0
            for t, s in [(t, s) for i, (t, s) in enumerate(zip(ticks, says)) if (i - zero) % every == 0]:
                p.line(x0, at(t), x1, at(t), 0.3, 0.45 if bars and t == 0 else 0.82)
                p.text(x0 - 4, at(t) - 2.4, s, 6.8, align="right")
            step = (x1 - x0) / max(len(points) - (0 if bars else 1), 1)
            if bars:
                for i, (mk, v) in enumerate(points):
                    if v:
                        a, b = x0 + i * step + step * 0.18, x0 + (i + 1) * step - step * 0.18
                        p.shape([(a, at(0)), (b, at(0)), (b, at(v)), (a, at(v))], fill=0.1 if not mark or mk in mark else 0.62)
                p.line(x0, at(0), x1, at(0), 0.5, 0.35)
            else:
                run: List[Tuple[float, float]] = []
                for i, (_, v) in enumerate(points + [("", None)]):
                    if v is not None:
                        run.append((x0 + i * step, at(v)))
                        continue
                    p.shape(run, stroke=0.0, w=1.3, close=False)
                    if len(run) == 1:
                        _dot(p, run[0], 1.4)
                    run = []
                last = max(i for i, (_, v) in enumerate(points) if v is not None)
                _dot(p, (x0 + last * step, at(points[last][1])), 2.0)
            half = step / 2 if bars else 0
            for mk, at_x in ((points[0][0], x0 + half), (points[-1][0], x1 - half)):        # (the first and last month, within the chart)
                says_w = self.width(month_short(mk), 6.8)
                p.text(min(max(at_x - says_w / 2, x0 - lab / 2), x1 - says_w), y0 - 10.5, month_short(mk), 6.8)
        return Block(h, draw)


def _dot(p: P.Page, at: Tuple[float, float], r: float) -> None:
    p.shape([(at[0] + r * math.cos(i * math.pi / 8), at[1] + r * math.sin(i * math.pi / 8)) for i in range(16)], fill=0.0, stroke=1.0, w=0.5)


def scale(known: List[int]) -> Tuple[str, int]:
    """The unit a chart's amounts (cents) are written in, and how many cents one of it is."""
    most = max((abs(v) for v in known), default=0)
    return ("in Mio. €", 10 ** 8) if most >= 10 ** 9 else ("in Tsd. €", 10 ** 5) if most >= 10 ** 6 else ("in €", 100)


def nice(lo: int, hi: int) -> List[int]:
    """Three to six round values that cover lo..hi (cents)."""
    span = max(hi - lo, 1000)
    step = 10 ** int(math.floor(math.log10(span / 3.0)))
    step = next(s * step for s in (1, 2, 5, 10) if span / (s * step) <= 4)
    step = max(int(step), 1)
    a = math.floor(lo / step) * step
    out = [a]
    while out[-1] < hi or len(out) < 2:
        out.append(out[-1] + step)
    return out


def tick(t: int, div: int, ticks: List[int]) -> str:
    """A value of the scale in the chart's unit, with as many decimals as the steps between them need."""
    step = ticks[1] - ticks[0]
    n = next((k for k in range(6) if step * 10 ** k % div == 0), 6)
    s = "{:,.{n}f}".format(abs(t) / div, n=n).replace(",", "_").replace(".", ",").replace("_", ".")
    return ("-" if t < 0 else "") + s


# -- the sections -----------------------------------------------------------------------------------------------------------------
def _diff(a: Optional[int], b: Optional[int]) -> Optional[int]:
    return None if a is None or b is None else a - b


def _group(rows: List[dict], most: int) -> Tuple[List[dict], List[dict]]:
    """The first rows, and those summed up in one ("Übrige") -- never a rest of one: it takes the same room by itself."""
    return (rows, []) if len(rows) <= most + 1 else (rows[:most], rows[most:])


def _add(vals: Iterable[Optional[int]]) -> Optional[int]:
    vals = list(vals)
    return None if any(v is None for v in vals) else sum(vals)


def _wealth_table(f: dict, most: int) -> Tuple[List[str], List[Tuple[str, List[str], str]], List[str]]:
    w = f["wealth"]
    there = [mk >= f["first"] for mk in w["cols"]]                # (a date before the area's data: no column, a word below)
    if f["kind"] == "month":
        head = [last_day(w["cols"][0])] + [h for h, ok in zip(("± Vormonat", "± Vorjahr"), there[1:]) if ok]
        cells = lambda v: [amount(v[0])] + [amount(_diff(v[0], x), True) for x, ok in zip(v[1:], there[1:]) if ok]
    else:
        head = [last_day(w["cols"][0])] + ([last_day(w["cols"][1]), "Veränderung"] if there[1] else [])
        cells = lambda v: [amount(v[0])] + ([amount(v[1]), amount(_diff(v[0], v[1]), True)] if there[1] else [])
    rows = []

    def put(r: dict) -> None:
        rows.append((ROLES_DE[r["role"]], cells(r["amounts"]), "row"))
        if most and len(r["accounts"]) > 1:
            shown, rest = _group(r["accounts"], most)
            rows.extend((a["name"], cells(a["amounts"]), "sub") for a in shown)
            if rest:
                rows.append(("Übrige (%d)" % len(rest), cells([_add(a["amounts"][i] for a in rest) for i in range(len(w["cols"]))]), "sub"))
    for r in w["rows"]:
        if r["role"] != "liabilities":
            put(r)
    if any(r["role"] == "liabilities" for r in w["rows"]):
        rows.append(("Summe Vermögen", cells(w["assets"]), "sum"))
        for r in w["rows"]:
            if r["role"] == "liabilities":
                put(r)
    rows.append(("Nettovermögen", cells(w["net_worth"]), "sum"))
    if w["known_part"]:
        rows.append(("Nettovermögen " + without_de(w), cells(w["known_part"]), "row"))
    below = []
    if not all(there):
        below.append("Daten ab %s, frühere Stände sind unbekannt." % month_de(f["first"]))
    for u in w["unknown"][:3]:
        below.append("%s: vor %s ist kein Stand bekannt." % (short(u["name"]), month_de(u["since"])))
    if len(w["unknown"]) > 3:
        below.append("Bei %d weiteren Konten beginnen die bekannten Stände erst in den letzten zwölf Monaten." % (len(w["unknown"]) - 3))
    return [""] + head, rows, below


def _cash_table(f: dict) -> Tuple[List[str], List[Tuple[str, List[str], str]], List[str]]:
    cols = [c for c in f["cash"]["cols"] if c["n"]]
    head = [""]
    for c in cols:
        ms = c["months"]
        if c["id"] == "average":
            head.append("Ø Monat\n%s–%s" % (month_short(ms[0]), month_short(ms[-1])) if c["n"] > 1 else month_de(ms[0]).replace(" ", "\n"))
        else:
            head.append(month_de(ms[0]).replace(" ", "\n") if f["kind"] == "month" else ms[0][:4])
    if f["kind"] == "year" and len(cols) == 2:
        head.append("Veränderung")

    def cells(get: Callable[[dict], Optional[int]]) -> List[str]:
        vals = [get(c) for c in cols]
        return [amount(v) for v in vals] + ([amount(_diff(vals[0], vals[1]), True)] if f["kind"] == "year" and len(cols) == 2 else [])
    rows = [("Einnahmen", cells(lambda c: c["income"]), "row"), ("Ausgaben", cells(lambda c: c["expenses"]), "row"),
            ("Überschuss", cells(lambda c: c["income"] + c["expenses"]), "sum")]

    def part(name: str, key: str) -> None:
        if any(c[key] for c in cols):
            rows.append((name, cells(lambda c: c[key]), "sub"))
    rows.append(("Investitionen", cells(lambda c: c["investing"]), "row"))
    part("davon Kapitalerträge", "capital_income")
    rows.append(("Finanzierung", cells(lambda c: c["financing"]), "row"))
    part("davon neue Darlehen", "drawdown")
    part("davon Tilgung", "repayment")
    part("davon Zinsen", "interest")
    if any(c["unclear"] for c in cols):
        rows.append(("Ungeklärte Umbuchungen", cells(lambda c: c["unclear"]), "row"))
    flow = lambda c: sum(c[k] for k in A.FLOWS)
    rows.append(("Zahlungsfluss gesamt", cells(flow), "sum"))
    below = []
    if any(c["gap"] for c in cols):                          # (what the balance sheet shows beyond the flows: named, never left out)
        rows.append(("Abgleich mit der Bilanz", cells(lambda c: c["gap"]), "row"))
        rows.append(("Veränderung der Zahlungsmittel", cells(lambda c: None if c["gap"] is None else flow(c) + c["gap"]), "sum"))
        why = [GAPS_DE[k] for k, _ in f["cash"]["gaps"] if k in GAPS_DE][:3]
        if why:
            below.append("Abgleich mit der Bilanz: %s." % ", ".join(why))
    if f["kind"] == "month" and not f["cash"]["cols"][1]["n"]:
        below.append("Keine früheren Monate in den Daten: kein Vergleich.")
    if f["kind"] == "year" and not f["cash"]["cols"][1]["n"]:
        below.append("%d ist nicht vollständig in den Daten: kein Vergleich." % (int(f["period"]) - 1))
    if f["since"]:
        below.append("%s umfasst die Monate ab %s." % (f["period"], month_de(f["since"])))
    return head, rows, below


def _deviation_table(f: dict, most: int) -> Tuple[List[str], List[Tuple[str, List[str], str]]]:
    dv, base = f["deviations"], f["cash"]["cols"][1]
    head = [""] + ([month_de(f["period"]), ("Ø %s–%s" if base["n"] > 1 else "%s") % ((month_short(base["months"][0]), month_short(base["months"][-1])) if base["n"] > 1 else month_de(base["months"][0]))]
                   if f["kind"] == "month" else [f["period"], base["months"][0][:4]]) + ["Abweichung"]
    changed = [r for r in dv["rows"] if r["diff"]]
    same = [r for r in dv["rows"] if not r["diff"]]
    shown, rest = _group(changed, most)
    rest = rest + same
    if len(rest) == 1:                                      # (one alone is shown by its name)
        shown, rest = shown + rest, []
    cells = lambda now, was: [amount(now), amount(was), amount(now - was, True)]
    rows = [(r["row"] or category_de(r["category"]), cells(r["now"], r["base"]), "row") for r in shown]
    if rest:
        rows.append(("Übrige (%d)" % len(rest), cells(sum(r["now"] for r in rest), sum(r["base"] for r in rest)), "row"))
    rows.append(("Überschuss", cells(dv["now"], dv["base"]), "sum"))
    return head, rows


PROPERTY_COLS = (("due", "Miete Soll"), ("paid", "Miete Ist"), ("late", "Rückstand"), ("interest", "Zinsen"), ("debt", "Restschuld"))


def _property_table(f: dict, most: int) -> Tuple[List[str], List[Tuple[str, List[str], str]], List[str]]:
    props = sorted(f["properties"], key=lambda r: (-(r.get("late") or 0), -(r.get("debt") or 0), -(r.get("due") or r.get("paid") or 0), r["name"]))
    keys = [(k, h) for k, h in PROPERTY_COLS if any(k in r for r in props)]
    cell = lambda r, k: amount(r[k]) if k in r else "–"

    def total(rs: List[dict]) -> dict:
        return {k: _add(r[k] for r in rs if k in r) for k, _ in keys if any(k in r for r in rs)}
    shown, rest = _group(props, most)
    rows = [(r["name"] + (" *" if r.get("booked") else ""), [cell(r, k) for k, _ in keys], "row") for r in shown]
    if rest:
        rows.append(("Übrige (%d)%s" % (len(rest), " *" if any(r.get("booked") for r in rest) else ""), [cell(total(rest), k) for k, _ in keys], "row"))
    if len(props) > 1:
        rows.append(("Summe", [cell(total(props), k) for k, _ in keys], "sum"))
    below = []
    if any("due" in r for r in props):
        below.append("Miete laut Mietverträgen mit Nebenkosten und Umsatzsteuer; Rückstand: bis Ende des Zeitraums fällig und heute noch offen%s." % (
            ", ohne Monate vor den ersten bekannten Buchungen" if any(r.get("unseen") for r in props) else ""))
    if any(r.get("booked") for r in props):
        below.append("* Ohne hinterlegten Mietvertrag: gebuchte Einnahmen, Soll und Rückstand sind unbekannt.")
    return ["Objekt"] + [h for _, h in keys], rows, below


# (each note in words; the accounts by name only where the report names accounts)
NOTE = {"foreign": lambda n, on: "Nicht enthalten, da in fremder Währung geführt: %s." % _names(n["names"]),
        "contingent": lambda n, on: "Außerhalb des Nettovermögens: Avale und Bürgschaften über %s." % euro(n["amount"]),
        "loan_unseen": lambda n, on: "Darlehen ohne zugeordnetes Konto sind nur als Zahlungen erfasst; ihre Restschuld ist im Nettovermögen nicht abgezogen.",
        "no_category": lambda n, on: "Umsätze ohne Kategorie, je Monat und Position saldiert: %s. Wo sie im Geldfluss stehen, ist geschätzt." % " und ".join(
            "%s %s" % (euro(n[k]), of) for k, of in (("amount", "im Zeitraum"), ("before", "in den Vergleichsmonaten")) if n[k]),
        "behind": lambda n, on: "Vor dem Ende des Zeitraums zuletzt abgerufen, spätere Umsätze fehlen: %s." % (
            _names(["%s (%s)" % (short(a["name"], 40), day_de(a["day"])) for a in n["accounts"]]) if "wealth" in on else
            "%d Konten" % len(n["accounts"]) if len(n["accounts"]) > 1 else "ein Konto")}


def _blocks(sh: Sheet, f: dict, sections: Sequence[str], limits: Tuple[int, int, int, int, int], made: date) -> List[Block]:
    """The report's sections as blocks, none of which is torn apart over two pages."""
    on, out = set(sections), []

    def section(title: str, parts: List[Block]) -> None:
        head = sh.text(title, 10.5, True, after=3)
        out.append(_stack([head] + parts, 11))

    def with_chart(tb: Tuple[List[str], list, List[str]], chart: Callable[[float, float, float], Block]) -> List[Block]:
        """A table and its chart: side by side where the numbers leave the room, else the chart below it."""
        head, rows, below = tb
        side = WIDTH - CHART_W - GAP
        table, wide = sh.table(head, rows, most=side, first=104)
        need = sh.table(head, rows)[0]
        if table.height <= need.height * 1.12 + 1 and _readable(sh, rows, side):
            ch = chart(LEFT + side + GAP, CHART_W, min(max(table.height, 78), 128))
            both = Block(max(table.height, ch.height), lambda p, y: (table.draw(p, y), ch.draw(p, y)) and None)
            parts = [both]
        else:
            parts = [need] + ([_gap(6), chart(LEFT, WIDTH, limits[4])] if limits[4] else [])
        return parts + [_gap(2)] * bool(below) + [sh.text(b, 7.5) for b in below]
    if "summary" in on:
        said = sentences(f, sections)
        if said:
            section("Das Wichtigste", [sh.text(s, 9.5, mark="•", after=2.5) for s in said])
    if "wealth" in on:
        w = f["wealth"]
        name = "Nettovermögen" + (" (Teil)" if w["known_part"] else "")
        section("Vermögen und Schulden", with_chart(_wealth_table(f, limits[0]), lambda x, ww, h: sh.chart(name, [(s["month"], s["amount"]) for s in w["series"]], False, x, ww, h)))
    if "cash" in on:
        section("Geldfluss", with_chart(_cash_table(f), lambda x, ww, h: sh.chart("Überschuss je Monat", [(s["month"], s["amount"]) for s in f["cash"]["bars"]], True, x, ww, h,
                                                                                set(f["months"]) if f["kind"] == "month" else None)))
    if "deviations" in on and f["deviations"] and f["deviations"]["rows"]:
        n = f["cash"]["cols"][1]["n"]
        to = "zum Vorjahr" if f["kind"] == "year" else "zum Monat davor" if n == 1 else "zum Durchschnitt der %s Monate davor" % ("zwölf" if n == 12 else n)
        section("Größte Abweichungen " + to, [sh.table(*_deviation_table(f, limits[1]))[0] if any(r["diff"] for r in f["deviations"]["rows"]) else
                                              sh.text("Keine: jede Kategorie steht wie im Vergleich.")])
    if "properties" in on and f["properties"]:
        head, rows, below = _property_table(f, limits[2])
        section("Immobilien", [sh.table(head, rows)[0], _gap(2)] + [sh.text(b, 7.5) for b in below])
    if "due" in on:
        section("Was ansteht (Stand %s)" % day_de(f["today"] or made.isoformat()), _due(sh, due_in(f, on), limits[3]))
    notes = [NOTE[n["kind"]](n, on) for n in f["notes"] if not n["sections"] or on & set(n["sections"])]
    if notes and on - {"summary", "due"}:
        section("Hinweise zu den Daten", [sh.text(n, 7.5) for n in notes])
    return out


def _readable(sh: Sheet, rows: list, most: float) -> bool:
    """Do the numbers of a table fit in full size beside a chart, with room for the names?"""
    n = len(rows[0][1])
    return sum(max(sh.width(r[1][c], SIZE, r[2] == "sum") for r in rows) + 9 for c in range(n)) + 96 <= most


def _due(sh: Sheet, items: List[dict], most: int) -> List[Block]:
    if not items:
        return [sh.text("Zum Inhalt dieses Berichts sind keine offenen Punkte und Fristen erfasst.")]
    shown, rest = _group(items, most)
    when = [due_date(x) for x in shown]
    col = min(max([sh.width(s, SIZE) for s in when] + [60]) + 14, 160)

    def line(d: str, s: str) -> Block:
        t = sh.text(s, x=LEFT + col, most=WIDTH - col, after=1.5)
        return Block(t.height, lambda p, y: (p.text(LEFT, y - SIZE, d, SIZE), t.draw(p, y)) and None)
    return [line(d, due_text(x)) for d, x in zip(when, shown)] + ([line("", "und %d weitere" % len(rest))] if rest else [])


def _gap(h: float) -> Block:
    return Block(h, lambda p, y: None)


def _stack(parts: List[Block], after: float) -> Block:
    def draw(p: P.Page, y: float) -> None:
        for b in parts:
            b.draw(p, y)
            y -= b.height
    return Block(sum(b.height for b in parts) + after, draw)


def _head(sh: Sheet, f: dict, made: date, color: str, logo) -> Block:
    """Whose report, of what period, how fresh the data are -- the letterhead's logo on the right."""
    lw = lh = 0.0
    if logo is not None:
        k = min(46 * P.MM / logo.w, 16 * P.MM / logo.h)
        lw, lh = logo.w * k, logo.h * k
    most = WIDTH - (lw + 14 if lw else 0)
    name = sh.lines(f["area"]["name"] or "Bereich", most, 17, True, 2)
    when = f["as_of"]
    fresh = "Stand der Daten: %s" % ("%s, %s Uhr (letzter Bankabruf)" % (day_de(when), when[11:16]) if when and when[11:16] not in ("", "00:00") else "%s (letzter Bankabruf)" % day_de(when) if when
                                     else "%s (Konten ohne Bankabruf)" % day_de(f["today"]) if f["today"] else UNKNOWN)
    lines = [sh.text(title_of(f), 12, after=3, most=most), sh.text("%s · erstellt am %s · alle Beträge in Euro" % (fresh, day_de(made.isoformat())), 8, most=most)]
    h = max(len(name) * 21 + sum(b.height for b in lines), lh) + 7

    def draw(p: P.Page, y: float) -> None:
        if lw:
            p.image(logo, P.PAGE_W - RIGHT - lw, y - lh, lw, lh)
        at = y
        for ln in name:
            p.text(LEFT, at - 16, ln, 17, True)
            at -= 21
        for b in lines:
            b.draw(p, at)
            at -= b.height
        p.line(LEFT, y - h + 1, P.PAGE_W - RIGHT, y - h + 1, 1.0, color=color)
    return Block(h + 11, draw)


def _pages(blocks: List[Block]) -> List[List[Block]]:
    """The blocks on as few pages as they need, in their order."""
    room = P.PAGE_H - TOP - FOOT
    out: List[List[Block]] = [[]]
    left = room
    for b in blocks:
        if out[-1] and b.height - 11 > left + 1e-6:                  # (the space after the last block may lie in the margin)
            out.append([])
            left = room
        out[-1].append(b)
        left -= b.height
    return out


def add(w: P.Writer, f: dict, sections: Sequence[str], made: date, color: str = "", logo=None) -> int:
    """One area's report on pages of its own; how many it took."""
    sh = Sheet(w.fonts)
    color = color or DEFAULT_COLOR
    head = _head(sh, f, made, color, logo)
    for limits in LIMITS:
        pages = _pages([head] + _blocks(sh, f, sections, limits, made))
        if len(pages) <= MAX_PAGES:
            break
    foot = "%s · %s" % (title_of(f), f["area"]["name"])
    for i, blocks in enumerate(pages, 1):
        p = w.page()
        y = P.PAGE_H - TOP
        for b in blocks:
            b.draw(p, y)
            y -= b.height
        p.line(LEFT, FOOT - 12, P.PAGE_W - RIGHT, FOOT - 12, 0.4, color=color)
        says = "Seite %d von %d" % (i, len(pages))
        p.text(LEFT, FOOT - 22, P.fit(foot, WIDTH - sh.width(says, 7.5) - 20, 7.5, font=w.fonts[0]), 7.5)
        p.text(P.PAGE_W - RIGHT, FOOT - 22, says, 7.5, align="right")
    return len(pages)


def chosen(sections: Any) -> List[str]:
    """The sections asked for, in their order (area_report.SECTIONS) -- ValueError("sections"): none, or one that is not."""
    got = [str(s) for s in sections] if isinstance(sections, (list, tuple)) else []
    if not got or any(s not in A.SECTIONS for s in got) or got == ["summary"]:
        raise ValueError("sections")
    return [s for s in A.SECTIONS if s in got]


def build(reports: List[Tuple[dict, str, Any]], sections: Sequence[str], made: date, fonts=None) -> bytes:
    """The PDF of these reports one after the other: [(figures, colour, logo)] -- each on pages (and page numbers) of its own."""
    first = reports[0][0]
    names = ", ".join(f["area"]["name"] for f, _, _ in reports)
    w = P.Writer(title="%s – %s" % (title_of(first), names), author=first["area"]["name"] if len(reports) == 1 else "", subject=title_of(first),
                 created=made.strftime("%Y%m%d") + "000000", fonts=fonts)
    for f, color, logo in reports:
        add(w, f, sections, made, color, logo)
    return w.bytes()
