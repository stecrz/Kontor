"""Umsatzsteuer-Voranmeldung (USt 1 A) je Bereich, der zur Umsatzsteuer angemeldet ist (tax.vat[<Bereich>]) -- die Werte je
ELSTER-Kennzahl zum Übertragen, aus den Zahlungen des Bereichs (tax.entity_rows), dem Steuersatz je Kategorie (tax.vat_rates, sonst
Kontors Vorschlag) und dem Rechnungsdatum der Belege. Kontor rechnet nur; abgegeben wird in ELSTER, von Hand.

* Je Kategorie, was sie ist (tax.vat_rates, sonst Kontors Vorschlag): Einnahme (Umsatz) oder Ausgabe (Vorsteuer) -- vorgeschlagen
  nach dem Vorzeichen ihrer Summe -- und der Satz; eine Zahlung gegen die Richtung ist eine Erstattung bzw. Gutschrift (mindert).
* Umsätze: 19 % -> Kz 81, 7 % -> Kz 86 (je die Bemessungsgrundlage ohne Umsatzsteuer, aus dem Bruttobetrag herausgerechnet),
  steuerfrei ohne Vorsteuerabzug (§ 4 Nr. 8-29 UStG, etwa Wohnraummiete) -> Kz 48; im Monat der Zahlung (Ist-Versteuerung) bzw.
  dem früheren Monat, für den der Verwendungszweck sie nennt ("Miete Januar", am 03.02. gezahlt: Januar), sonst dem der Zahlung
  (Soll-Versteuerung; im Voraus gezahlt zählt sie im Monat der Zahlung, § 13 Abs. 1 Nr. 1 a S. 4 UStG).
* Miete mit Mietvertrag in Kontor bei Soll-Versteuerung: nach dem Vertrag, Monat für Monat -- die Zahlungen werden nur abgeglichen
  (vat_rent.py: dort steht, wie); alles andere zählt nach der Zahlung. Wechsel der Versteuerung: tax.vat[...].since (basis_in).
* Vorsteuer mit 19 % oder 7 % -> Kz 66, im Monat des Rechnungsdatums ihres Belegs (mehrere: das späteste), ohne eines im Monat der
  Zahlung -- gezählt und gemeldet.
* Kz 81 und 86: volle Euro (die Cent abgerundet, wie ELSTER sie nimmt); die Steuer darauf rechnet ELSTER (19 % bzw. 7 %); Kz 83 =
  Umsatzsteuer - Vorsteuer.
* "ohne": weder Umsatz noch Vorsteuer (Zinsen, Darlehen, Grundsteuer, Versicherung, Hausgeld, Geld der Gesellschafter, Kaution,
  Kaufpreis); ohne Kategorie: nicht enthalten, gezählt.
* Kauf eines Grundstücks mit Option (§ 9 Abs. 3, § 13b Abs. 2 Nr. 3 und Abs. 5 UStG; je Kategorie "in:13b" oder je Zahlung): der
  Käufer schuldet die Steuer -- die gezahlte Bemessungsgrundlage in Kz 73 (volle Euro), die Steuer darauf (19 %) in Kz 74, dieselbe
  als Vorsteuer in Kz 67 (§ 15 Abs. 1 Satz 1 Nr. 4 UStG; voll abziehbar angenommen, wie bei der Option); im Monat des
  Rechnungsdatums (der notarielle Vertrag), sonst der Zahlung.
* Sondervorauszahlung bei Dauerfristverlängerung (je Kategorie "in:svz" oder je Zahlung): ihre Zahlung -- im Jahr, das der Zweck
  nennt (das Jahr der Zahlung oder das nächste), sonst dem der Zahlung -- in Kz 39 der letzten Voranmeldung des Jahres.
* Berichtigung nach § 17 UStG (je Zahlung, tax.vat_of: "17"; "17u": wegen Uneinbringlichkeit, § 17 Abs. 2 Nr. 1): im Monat der
  Zahlung (Abs. 1 Satz 7: wann sich die Bemessungsgrundlage ändert), nie im Monat, den der Zweck nennt, oder dem einer Rechnung;
  uneinbringlich zusätzlich in Kz 50 (Umsatz) bzw. Kz 37 (Vorsteuer) -- beide in den Zeilen darüber schon enthalten.
* Je Zahlung lässt sich auch Satz und Seite wählen (tax.vat_of, einer der CHOICES) oder "ohne" -- statt dem ihrer Kategorie; eine
  Zahlung ohne Kategorie zählt so gekennzeichnet mit.
* Das Formular des Jahres (FORMS): Zeile und Name jeder Kennzahl, wie das amtliche Vordruckmuster sie nennt -- nur Daten, ein
  neues Formular ist ein neuer Eintrag; ein Jahr ohne eigenen Eintrag: der neueste, "ungeprüft".
"""
from __future__ import annotations

import re
from collections import Counter
from datetime import date, timedelta
from functools import lru_cache
from typing import Dict, Iterable, List, Optional, Set, Tuple

from model import Tx
from report import deposit_category, fold_text, purchase_kind

RATES = ("19", "7", "free", "none")           # a category's VAT: 19 %, 7 %, tax-free (no input tax), none (not in the return)
# what you choose for a category: its side (out: sales; in: input tax) and its rate -- or none; "in:13b": a plot bought with the
# option, the buyer owes the tax (§ 13b); "in:svz": the special prepayment of the permanent extension (Kz 39)
CHOICES = ("out:19", "out:7", "out:free", "in:19", "in:7", "in:13b", "in:svz", "none")
# what you choose for one payment (tax.vat_of): a choice of its own, or a correction under § 17 (u: as uncollectible)
MARKS = CHOICES + ("17", "17u")
PERCENT = {"19": 19, "7": 7}
MODES = ("monthly", "quarterly")
BASES = ("soll", "ist")
_MONTH_KEY = re.compile(r"(?:19|20|21)[0-9]{2}-(?:0[1-9]|1[0-2])")
KZ = ("81", "86", "48", "73", "74", "50", "66", "67", "37", "39", "83")      # every number Kontor fills
KZ_SHOWN = ("81", "86", "48", "66", "83")           # always on the page (and in each set of figures marked filed); the rest where not 0
WHOLE = ("81", "86", "48", "73", "50")              # a base in whole euros (the cents cut off, as ELSTER takes it); the rest to the cent
# Kontor's proposal for a category: what bears no VAT, by its words (folded: ä -> ae ...) -- everything else 19 %; 7 % only water
NO_VAT = ("zins", "darlehen", "tilgung", "kredit", "steuer", "finanzamt", "versicher", "hausgeld", "wohngeld", "ruecklage", "gebuehr",
          "bank", "kontofuehrung", "lohn", "gehalt", "sozialversicherung", "spende", "rundfunk", "grunderwerb", "abwasser", "kanal",
          "muell", "abfall", "strassenreinigung", "grundbesitzabgabe", "entnahme", "einlage", "ausschuett", "gesellschafter", "kaution",
          "gericht")
WITH_VAT = ("steuerberat", "notar", "makler", "verwalt")      # (a word above inside them: they bear VAT all the same)
SEVEN = ("wasser",)


# The form of each year (Vordruckmuster USt 1 A, as the BMF publishes it for the year): the line and the name of each number Kontor
# fills, as ELSTER's form names it -- only what was checked against an official source. A new form: a new entry here, nothing else.
_NAMES = {"81": "Steuerpflichtige Lieferungen und sonstige Leistungen (19 %)",
          "86": "Steuerpflichtige Lieferungen und sonstige Leistungen (7 %)",
          "48": "Steuerfreie Umsätze ohne Vorsteuerabzug",
          "73": "Leistungsempfänger als Steuerschuldner (Grunderwerbsteuergesetz) – Bemessungsgrundlage",
          "74": "Leistungsempfänger als Steuerschuldner (Grunderwerbsteuergesetz) – Steuer",
          "66": "Abziehbare Vorsteuerbeträge aus Rechnungen anderer Unternehmer (§ 15 Abs. 1 Satz 1 Nr. 1 UStG)",
          "67": "Abziehbare Vorsteuerbeträge aus Leistungen im Sinne des § 13b UStG",
          "39": "Abzug der festgesetzten Sondervorauszahlung für Dauerfristverlängerung",
          "83": "Verbleibende Umsatzsteuer-Vorauszahlung / Verbleibender Überschuss",
          "50": "Ergänzende Angaben zu § 17 UStG: Minderung der Bemessungsgrundlage",
          "37": "Ergänzende Angaben zu § 17 UStG: Minderung der abziehbaren Vorsteuerbeträge"}


def _lines(names: Optional[Dict[str, str]] = None, **at: int) -> Dict[str, tuple]:
    """number -> (line, name): the names of _NAMES, or the year's own (names); "§ 13b" and "19 %" kept on one line (a space that
    does not break)."""
    tied = lambda n: n.replace("§ ", "§\u00a0").replace(" %", "\u00a0%")
    return {kz[1:]: (line, tied((names or {}).get(kz[1:]) or _NAMES[kz[1:]])) for kz, line in at.items()}


# 2023: the lines on § 17 under "Sonstige Angaben" (from 2024 a section of their own)
_OTHER_2023 = {"50": "Sonstige Angaben: Minderung der Bemessungsgrundlage",
               "37": "Sonstige Angaben: Minderung der abziehbaren Vorsteuerbeträge"}


# (Checked against ELSTER's "Anleitung zur Umsatzsteuer-Voranmeldung" of each year, elster.de help_ustva_<year>: the lines it
# names -- 48, Vorsteuer 66 and 67, Verrechnung --, the ranges it names in the order of its numbers -- 81, 86, 87, 35; 46, 73, 84 --;
# between Kz 69 and Verrechnung five lines: the sum, 39 and 83 (ELSTER's help on the extension: lines 48 and 49 in 2023), 50, 37.
# From 2025 every line from 12 on one further down (the Kleinunternehmer's date in line 12: Verrechnung 52 -> 53, Vorsteuer 37 ->
# 38); 2026 as 2025 in every line its Anleitung names -- it names none from line 48 on, so 39, 83, 50 and 37 are 2025's
# ("assumed": each marked "ungeprüft" until checked); 2027 as 2026, word for word where it names a line.)
FORMS: Dict[int, dict] = {
    2023: {"checked": True, "source": "ELSTER, Anleitung zur Umsatzsteuer-Voranmeldung 2023 (help_ustva_2023)",
           "lines": _lines(_OTHER_2023, k81=12, k86=13, k48=22, k73=30, k74=30, k66=37, k67=40, k39=48, k83=49, k50=50, k37=51)},
    2024: {"checked": True, "source": "ELSTER, Anleitung zur Umsatzsteuer-Voranmeldung 2024 (help_ustva_2024)",
           "lines": _lines(k81=12, k86=13, k48=22, k73=30, k74=30, k66=37, k67=40, k39=48, k83=49, k50=50, k37=51)},
    2025: {"checked": True, "source": "ELSTER, Anleitung zur Umsatzsteuer-Voranmeldung 2025 (help_ustva_2025)",
           "lines": _lines(k81=13, k86=14, k48=23, k73=31, k74=31, k66=38, k67=41, k39=49, k83=50, k50=51, k37=52)},
    2026: {"checked": True, "source": "ELSTER, Anleitung zur Umsatzsteuer-Voranmeldung 2026 (help_ustva_2026)",
           "lines": _lines(k81=13, k86=14, k48=23, k73=31, k74=31, k66=38, k67=41, k39=49, k83=50, k50=51, k37=52),
           "assumed": {"from": 2025, "kz": ("39", "83", "50", "37")}},
    2027: {"checked": True, "source": "ELSTER, Anleitung zur Umsatzsteuer-Voranmeldung 2027 (help_ustva_2027)",
           "lines": _lines(k81=13, k86=14, k48=23, k73=31, k74=31, k66=38, k67=41, k39=49, k83=50, k50=51, k37=52),
           "assumed": {"from": 2025, "kz": ("39", "83", "50", "37")}},
}
# ELSTER's form (opened in your browser by a link -- Kontor itself never connects to ELSTER)
ELSTER_URL = "https://www.elster.de/eportal/formulare-leistungen/alleformulare/ustvaeru"


def form(year: int) -> dict:
    """The form of the year: {"year": the form's year, "checked": whether it is the year's own (else the newest one, "ungeprüft"),
    "lines": {number: {"line", "name", "checked" (that line checked against the year's own source), "from" (where not: the year
    it is taken from)}}, "order": the numbers by their line (as you fill it in from the top), "url"}."""
    own = year in FORMS
    y = year if own else max(FORMS) if FORMS else year
    f = FORMS.get(y) or {"lines": {}}
    took = f.get("assumed") or {}
    ok = own and bool(f.get("checked"))
    lines = {kz: dict({"line": n, "name": name, "checked": ok and kz not in took.get("kz", ())},
                      **({"from": took["from"]} if kz in took.get("kz", ()) else {})) for kz, (n, name) in f["lines"].items()}
    order = sorted(KZ, key=lambda kz: (kz not in lines, lines[kz]["line"] if kz in lines else 0, KZ.index(kz)))
    return {"year": y, "checked": own and bool(f.get("checked")), "lines": lines, "order": order, "url": ELSTER_URL}


def settings(config: dict, area_id: str) -> Optional[dict]:
    """The area's VAT return as you set it (tax.vat[area]) -- None: it files none."""
    v = ((config.get("tax") or {}).get("vat") or {}).get(area_id)
    if not isinstance(v, dict) or v.get("mode") not in MODES:
        return None
    out = {"mode": v["mode"], "basis": v.get("basis") if v.get("basis") in BASES else "soll", "extension": v.get("extension") is True}
    if _MONTH_KEY.fullmatch(str(v.get("since") or "")):
        out["since"] = v["since"]                    # the month the basis holds from (before it: the other one) -- none: always
    return out


def basis_in(sett: dict, m: int) -> str:
    """The basis for what is performed in month m (year * 12 + month - 1): the one you chose -- before the month it holds from the
    other one (§ 20 UStG: what was performed under the one stays with it, nothing twice, nothing left out)."""
    s = sett.get("since")
    if s and m < int(s[:4]) * 12 + int(s[5:]) - 1:
        return "ist" if sett["basis"] == "soll" else "soll"
    return sett["basis"]


@lru_cache(maxsize=8192)            # (by its words alone; asked for every booking of a property)
def proposed_rate(path: str) -> str:
    """Kontor's proposal for a category's VAT, by its words: none for what bears none, 7 % for water, else 19 %."""
    low = fold_text(path)
    if deposit_category(path) or purchase_kind(path) == "price":
        return "none"
    if any(w in low for w in WITH_VAT):
        return "19"
    if any(w in low for w in NO_VAT):
        return "none"
    return "7" if any(w in low for w in SEVEN) else "19"


@lru_cache(maxsize=8192)
def proposed_choice(path: str, brings_in: bool) -> str:
    """Kontor's proposal for a category: its side by the sign of its payments' sum, its rate by its words -- the special
    prepayment by its name (never a purchase under § 13b: that only as you choose it)."""
    if "sondervorauszahl" in fold_text(path).replace(" ", "") and not brings_in:
        return "in:svz"
    rate = proposed_rate(path)
    return "none" if rate == "none" else "%s:%s" % ("out" if brings_in else "in", rate)


def mark_of(marks: dict, t: Tx) -> str:
    """Your VAT for one payment (tax.vat_of: its id -> one of MARKS) -- "" where none."""
    v = marks.get(str(t.id)) if isinstance(marks, dict) else None
    return v if v in MARKS else ""


def _year_named(t: Tx) -> int:
    """The year a special prepayment is for: the one its purpose names alone -- the year paid, the next ("Sondervorauszahlung
    2027" paid in December 2026) or the one before (paid late: "Sondervorauszahlung 2026" in January 2027) --, else the year
    paid."""
    got = {int(y) for y in re.findall(r"(?<![0-9])(20[0-9]{2})(?![0-9])", "%s %s" % (t.purpose, t.booking_text))}
    y = t.booking_date.year
    return got.pop() if len(got) == 1 and next(iter(got)) in (y - 1, y, y + 1) else y


def choice_of(path: str, chosen: dict, brings_in: bool) -> Tuple[str, str, bool]:
    """(side, rate, whether it is only Kontor's proposal) of a category -- yours (tax.vat_rates) where set. side: "out" (sales)
    or "in" (input tax); with no VAT the side its sum gives."""
    v = chosen.get(path) if isinstance(chosen, dict) else None
    proposed = v not in CHOICES
    v = proposed_choice(path, brings_in) if proposed else v
    side, rate = v.split(":") if ":" in v else ("out" if brings_in else "in", "none")
    return side, rate, proposed


def _easter(y: int) -> date:
    """Easter Sunday (the Gregorian computus, as Gauß and the "anonymous" one give it)."""
    a, b, c = y % 19, y // 100, y % 100
    d, e = b // 4, b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l) // 451
    month = (h + l - 7 * m + 114) // 31
    return date(y, month, (h + l - 7 * m + 114) % 31 + 1)


def holidays(y: int) -> set:
    """The public holidays all over Germany (a state's own ones not: the day a return is due may lie a day later there)."""
    e = _easter(y)
    return {date(y, 1, 1), e - timedelta(days=2), e + timedelta(days=1), date(y, 5, 1), e + timedelta(days=39), e + timedelta(days=50),
            date(y, 10, 3), date(y, 12, 25), date(y, 12, 26)}


def working_day(d: date) -> date:
    """The day a deadline of the tax office ends that would end on d: on a Saturday, Sunday or public holiday the next working
    day (§ 108 Abs. 3 AO)."""
    while d.weekday() >= 5 or d in holidays(d.year):
        d += timedelta(days=1)
    return d


def due_day(last: date, extension: bool) -> date:
    """The day a return is due: the 10th after the period ends (with the permanent extension a month later), on a Saturday, Sunday
    or public holiday the next working day (§ 18 UStG, § 108 Abs. 3 AO)."""
    n = last.year * 12 + last.month + (2 if extension else 1)          # (the month after, as months since year 0, 1-based)
    return working_day(date((n - 1) // 12, (n - 1) % 12 + 1, 10))


def periods(year: int, mode: str) -> List[Tuple[str, date, date]]:
    """(key, first day, last day) of each period of the year: "2026-01" … or "2026-Q1" …"""
    out = []
    step = 3 if mode == "quarterly" else 1
    for i in range(0, 12, step):
        first = date(year, i + 1, 1)
        nxt = date(year + 1, 1, 1) if i + step == 12 else date(year, i + step + 1, 1)
        out.append(("%d-Q%d" % (year, i // 3 + 1) if step == 3 else "%d-%02d" % (year, i + 1), first, nxt - timedelta(days=1)))
    return out


def _text_month(t: Tx) -> Optional[date]:
    """The month a sale's purpose names it for, where it names one alone, before the month paid and at most two months before
    ("Miete Januar" paid on 03.02.) -- the month of the service (Soll). Paid in advance it counts in the month paid (§ 13 Abs. 1
    Nr. 1 a S. 4 UStG); the payer's name is no month ("Jan Meier", "August Schmidt")."""
    from tax import period_refs
    refs = set(period_refs("%s %s" % (t.purpose, t.booking_text), t.booking_date))
    if len(refs) != 1:
        return None
    y, m = refs.pop()
    back = (t.booking_date.year * 12 + t.booking_date.month) - (y * 12 + m)
    return date(y, m, 1) if 1 <= back <= 2 else None


def with_receipt(txs: Iterable[Tx], receipts: Iterable[Tuple[int, str]]) -> Set[int]:
    """The payments of txs whose input tax has its paper in Kontor. receipts: (transaction, kind) of each receipt -- the payment a
    invoice is linked to; a document (a contract is an invoice for each of its months: UStAE 14.1 Abs. 2) covers the payments of
    this amount to this payee (IBAN, else name) from its own on -- where there are several: a single one's document proves none."""
    kinds: Dict[int, Set[str]] = {}
    for i, kind in receipts:
        kinds.setdefault(i, set()).add(kind)

    def who(t: Tx) -> tuple:
        return "".join((t.counter_iban or "").split()).upper() or " ".join((t.name or "").lower().split()), round(t.amount, 2)
    txs = list(txs)
    since: Dict[tuple, date] = {}
    for t in txs:
        if "document" in kinds.get(t.id, ()) and who(t)[0]:
            since[who(t)] = min(t.booking_date, since.get(who(t), t.booking_date))
    again = Counter(who(t) for t in txs if t.booking_date >= since.get(who(t), date.max))
    return {t.id for t in txs if "invoice" in kinds.get(t.id, ()) or (again[who(t)] > 1 and t.booking_date >= since[who(t)])}


def build_vat(rows: List[Tuple[Tx, str, str]], year: int, sett: dict, chosen: dict, invoices: Dict[int, List[str]], filed: dict,
              today: date, marks: Optional[dict] = None, rent=None, backed: Optional[Set[int]] = None) -> dict:
    """The VAT return of one area for each period of the year. rows: tax.entity_rows; chosen: tax.vat_rates (category -> rate);
    invoices: transaction id -> the invoice dates of its invoices ("": one without); filed: tax.vat_filed[area] (period -> {"at",
    "kz"}) -- the figures as they were when you marked it filed; marks: tax.vat_of (a payment's own VAT); rent: the area's leases
    (vat_rent.book) -- what they say goes into each month, the payments they explain count no more by themselves; backed: the
    payments with a receipt of their own or under a contract (with_receipt) -- the others' input tax has no invoice yet (§ 15 Abs. 1
    S. 1 Nr. 1 UStG): counted all the same, and said ("no_invoice"; None: not looked at)."""
    soll_in = lambda d: basis_in(sett, d.year * 12 + d.month - 1) == "soll"
    side: Dict[str, float] = {}
    for t, what, path in rows:
        if what == "cat":
            side[path] = side.get(path, 0.0) + t.amount
    plan = periods(year, sett["mode"])
    first_paid = min((t.booking_date for t, _, _ in rows), default=None)      # (before it: no return to file -- "before")
    key_of = lambda d: next((k for k, a, b in plan if a <= d <= b), None)
    per: Dict[str, dict] = {k: {"rows": [], "exact": {n: 0.0 for n in ("81", "86", "48", "73", "50", "66", "37", "39")}, "no_date": 0,
                                "uncategorized": 0, "by_payment": 0, "no_invoice": []} for k, _, _ in plan}
    cats: Dict[str, dict] = {}
    of_path: Dict[str, Tuple[str, str, bool]] = {}            # (a category's choice, worked out once: the same for each of its payments)
    for t, what, path in rows:
        if what == "interest":
            continue
        mark = mark_of(marks or {}, t)
        if rent is not None and t.id in rent.taken and t.id not in rent.loose:
            continue
        if what == "none" and mark not in CHOICES:
            k = key_of(t.booking_date)
            if k:
                per[k]["uncategorized"] += 1
            continue
        if mark in CHOICES:                                   # yours for this payment
            sd, rate = mark.split(":") if ":" in mark else ("out" if t.amount > 0 else "in", "none")
            proposed = False
        else:
            if path not in of_path:
                of_path[path] = choice_of(path, chosen, side[path] > 0)
            sd, rate, proposed = of_path[path]
        out = sd == "out"                                      # sales (else input tax)
        fix = mark in ("17", "17u")                            # a correction under § 17: in the month it is paid
        day, by = t.booking_date, "17" if fix else "booking"
        if rate == "svz":                                      # the special prepayment: the year's last return
            if _year_named(t) != year:
                continue
            day, by = plan[-1][2], "svz"
        elif fix:
            pass
        elif out and (sett["basis"] == "soll" or sett.get("since")):
            if not 1 <= (t.booking_date.year - year) * 12 + t.booking_date.month <= 14:       # (its text names one of the two months before at most:
                continue                                       # paid outside the year and the two months after it, it is none of this year's -- not read)
            m = None if rent is not None and t.id in rent.by_day else _text_month(t)
            if m and soll_in(m):
                day, by = m, "text"
        elif not out:
            got = sorted(d for d in invoices.get(t.id) or [] if d)
            if got:
                day, by = date.fromisoformat(got[-1]), "invoice"
        k = key_of(day)
        if k is None:
            continue
        if what == "cat" and mark not in CHOICES:             # (a category's list: the payments its choice counts)
            c = cats.setdefault(path, {"path": path, "side": "out" if out else "in", "rate": rate, "proposed": proposed, "count": 0, "amount": 0.0})
            c["count"] += 1; c["amount"] += t.amount
        if rate == "none" or (rate == "free" and not out):
            continue
        row = {"id": t.id, "date": t.booking_date.isoformat(), "day": day.isoformat(), "by": by, "name": t.name, "path": path,
               "amount": round(t.amount, 2), "rate": rate, "mark": mark}
        if rate == "svz":
            row.update(kz="39", net=0.0, vat=round(-t.amount, 2))
        elif rate == "13b":                                    # what was paid is the base; the tax on it owed and deducted
            base = round(-t.amount, 2)
            row.update(kz="73", net=base, vat=round(base * 0.19, 2))
        elif out:
            p = PERCENT.get(rate, 0)
            net = round(t.amount * 100 / (100 + p), 2)
            row.update(kz="48" if rate == "free" else "81" if rate == "19" else "86", net=net, vat=round(t.amount - net, 2))
        else:
            p = PERCENT[rate]
            vst = round(-t.amount * p / (100 + p), 2)
            row.update(kz="66", net=round(-t.amount - vst, 2), vat=vst)
            if by == "booking":
                per[k]["no_date"] += 1
                if backed is not None and vst > 0 and t.id not in backed:
                    row["no_invoice"] = True
                    per[k]["no_invoice"].append(row)
        per[k]["exact"][row["kz"]] += row["net"] if row["kz"] in WHOLE else row["vat"]
        lowers = (row["vat"] if row["kz"] == "66" else row["net"]) < 0
        if mark == "17u" and row["kz"] in ("81", "86", "66") and lowers:       # (only a reduction, of a taxable sale or of input tax)
            row["also"] = "37" if row["kz"] == "66" else "50"
            per[k]["exact"][row["also"]] += row["vat"] if row["kz"] == "66" else row["net"]
        per[k]["rows"].append(row)
        if rent is not None and out and row["kz"] in ("81", "86", "48") and not mark and t.id not in rent.by_day and soll_in(date.fromisoformat(row["day"])) and rent.rental(path):
            per[k]["by_payment"] += 1                         # (a rent no lease in Kontor explains)
    index = lambda d: d.year * 12 + d.month - 1
    for k, a, b in plan if rent is not None else ():
        for m in range(index(a), index(b) + 1):
            for row in rent.rows.get(m, ()):
                per[k]["exact"][row["kz"]] += row["net"]
                if row.get("also"):
                    per[k]["exact"][row["also"]] += row["net"]
                per[k]["rows"].append(row)
    out_periods = []
    for k, first, last in plan:
        p = per[k]
        ex = {kz: round(v, 2) for kz, v in p["exact"].items()}
        kz = {n: int(v) if n in WHOLE else v for n, v in ex.items()}      # (whole euros: the cents dropped)
        tax = {"81": round(kz["81"] * 0.19, 2), "86": round(kz["86"] * 0.07, 2)}
        kz["74"] = kz["67"] = round(kz["73"] * 0.19, 2)                    # (owed and deducted alike: § 13b, § 15 Abs. 1 S. 1 Nr. 4)
        kz["83"] = round(tax["81"] + tax["86"] + kz["74"] - kz["66"] - kz["67"] - kz["39"], 2)
        kz = {n: kz[n] for n in KZ}
        due = due_day(last, sett["extension"])
        mine = (filed or {}).get(k) if isinstance(filed, dict) else None
        was = mine.get("kz") if isinstance(mine, dict) and isinstance(mine.get("kz"), dict) else None
        changed = [n for n in KZ if was is not None and abs(float(was.get(n) or 0) - kz[n]) > 0.004]
        state = ("changed" if changed else "filed") if was is not None else "running" if today <= last else \
            "before" if first_paid is None or last < first_paid else "overdue" if today > due else "open"
        p["rows"].sort(key=lambda r: (r["day"], r["id"] or 0))
        more = {"rent": dict(rent.view(index(first), index(last), last, was is not None), by_payment=p["by_payment"])} if rent is not None else {}
        out_periods.append({"key": k, "from": first.isoformat(), "to": last.isoformat(), "due": due.isoformat(), "state": state,
                            "filed_at": mine.get("at", "") if was is not None else "", "filed": was, "changed": changed, "kz": kz, "tax": tax, "exact": ex,
                            "rows": p["rows"], "no_date": p["no_date"], "uncategorized": p["uncategorized"],
                            "no_invoice": {"count": len(p["no_invoice"]), "vat": round(sum(r["vat"] for r in p["no_invoice"]), 2)},
                            "special": sett["extension"] and sett["mode"] == "monthly" and last.month == 12 and not ex["39"], **more})   # (Kz 39: none marked)
    rates = sorted(({**c, "amount": round(c["amount"], 2)} for c in cats.values()), key=lambda c: (c["side"] != "out", -abs(c["amount"])))
    return {"year": year, "settings": sett, "periods": out_periods, "rates": rates, "form": form(year)}


def category_rates(rows: List[Tuple[Tx, str, str]], chosen: dict) -> List[dict]:
    """Every category of an area's payments (all years) with its side (sales or input tax) and VAT -- yours or Kontor's proposal
    (suggested) -- for the list under Konten & Regeln → Steuer."""
    got: Dict[str, dict] = {}
    for t, what, path in rows:
        if what == "cat":
            c = got.setdefault(path, {"path": path, "sum": 0.0, "count": 0})
            c["sum"] += t.amount; c["count"] += 1
    out = []
    for path, c in got.items():
        side, rate, proposed = choice_of(path, chosen, c["sum"] > 0)
        out.append({"path": path, "side": side, "rate": rate, "proposed": proposed, "suggested": proposed_choice(path, c["sum"] > 0),
                    "count": c["count"]})
    return sorted(out, key=lambda c: (c["side"] != "out", c["path"].lower()))
