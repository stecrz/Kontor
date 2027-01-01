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
* Hängt an einer Ausgabe mit 19 % oder 7 % eine E-Rechnung, die aufgeht (einvoices, einvoice_read.facts), zählt deren Umsatzsteuer
  statt des Satzes der Kategorie (einvoice_vat): genau so viel, wie von ihr gezahlt ist (Teilzahlung, Skonto, Anzahlung: im
  Verhältnis zum Brutto), auf den Cent zusammen nie mehr als sie ausweist. Reverse Charge und innergemeinschaftlicher Erwerb,
  Kleinunternehmer, steuerfrei: keine; Umsatzsteuer eines anderen Landes ist keine Vorsteuer. Passt die Zahlung nicht zu ihr,
  zählt auch dann nie mehr, als sie ausweist (§ 15 Abs. 1 Satz 1 Nr. 1 UStG), und die Seite sagt es; was darüber hinausgeht, zählt mit
  dem Satz der Kategorie nur, wenn noch eine andere Rechnung daran hängt. Eine Anzahlungs- oder Abschlagsrechnung (Art 386, 326,
  875): erst im Monat der Zahlung (§ 15 Abs. 1 Satz 1 Nr. 1 Satz 3 UStG). Was du für die Zahlung selbst gewählt hast, gilt vor ihr.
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
  uneinbringlich zusätzlich in Kz 50 (Umsatz) bzw. Kz 37 (Vorsteuer) -- beide in den Zeilen darüber schon enthalten, dort mit
  Minus; hier als Minderung, also positiv (ELSTER nimmt in beiden nichts Negatives an).
* Geld zurück (gegen die Richtung seiner Kategorie, keine Rücklastschrift), das nach deinem Rechnungsdatum oder dem Monat im Zweck in
  einem anderen Zeitraum zählt als dem der Zahlung: bleibt dort -- was du eingetragen hast, gilt --, aber beide Zeiträume nennen es
  ("late") und die Seite bietet die Berichtigung nach § 17 an (Abs. 1 Satz 8, BFH V R 56/06: erst, wenn das Geld zurück ist).
* Je Zahlung lässt sich auch Satz und Seite wählen (tax.vat_of, einer der CHOICES) oder "ohne" -- statt dem ihrer Kategorie; eine
  Zahlung ohne Kategorie zählt so gekennzeichnet mit.
* Das Formular des Jahres (FORMS): Zeile und Name jeder Kennzahl, wie das amtliche Vordruckmuster sie nennt -- nur Daten, ein
  neues Formular ist ein neuer Eintrag. Ein Jahr ohne Eintrag: das vom Nutzer aus dem PDF des BMF eingelesene (tax.vat_forms,
  gelesen von vat_form.py), sonst das neueste bekannte, "ungeprüft".
"""
from __future__ import annotations

import itertools
import math
import re
from collections import Counter
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal
from fractions import Fraction
from functools import lru_cache
from typing import Any, Callable, Dict, Iterable, List, Optional, Set, Tuple

from model import Tx, norm_cat
from report import _main_branches, _property_branches, _RENT_ZINS, below, deposit_category, fold_text, further_categories, called, my_choices, POS, property_branch, purchase_kind, PURPOSES, read_in, reader, ruling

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
          "gericht", "kapitalertr", "dividend")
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
# 38). 2026 and 2027: every line read off the form itself, the ministry's Vordruckmuster USt 1 A.
# "assumed": lines taken from another year -- each marked "ungeprüft" until checked; none at present.)
FORMS: Dict[int, dict] = {
    2023: {"checked": True, "source": "ELSTER, Anleitung zur Umsatzsteuer-Voranmeldung 2023 (help_ustva_2023)",
           "lines": _lines(_OTHER_2023, k81=12, k86=13, k48=22, k73=30, k74=30, k66=37, k67=40, k39=48, k83=49, k50=50, k37=51)},
    2024: {"checked": True, "source": "ELSTER, Anleitung zur Umsatzsteuer-Voranmeldung 2024 (help_ustva_2024)",
           "lines": _lines(k81=12, k86=13, k48=22, k73=30, k74=30, k66=37, k67=40, k39=48, k83=49, k50=50, k37=51)},
    2025: {"checked": True, "source": "ELSTER, Anleitung zur Umsatzsteuer-Voranmeldung 2025 (help_ustva_2025)",
           "lines": _lines(k81=13, k86=14, k48=23, k73=31, k74=31, k66=38, k67=41, k39=49, k83=50, k50=51, k37=52)},
    2026: {"checked": True, "source": "BMF, Vordruckmuster USt 1 A 2026 (29.12.2025, III C 3 - S 7344/00039/007/036)",
           "lines": _lines(k81=13, k86=14, k48=23, k73=31, k74=31, k66=38, k67=41, k39=49, k83=50, k50=51, k37=52)},
    2027: {"checked": True, "source": "BMF, Vordruckmuster USt 1 A 2027 (18.12.2026, III C 3 - S 7344/00039/008/033)",
           "lines": _lines(k81=13, k86=14, k48=23, k73=31, k74=31, k66=38, k67=41, k39=49, k83=50, k50=51, k37=52)},
}
MINISTRY_URL = "https://www.bundesfinanzministerium.de/Web/DE/Themen/Steuern/Steuerarten/steuerarten.html"      # where the ministry's PDF of a form is found (opened in your browser)
# ELSTER's form (opened in your browser by a link -- Kontor itself never connects to ELSTER)
ELSTER_URL = "https://www.elster.de/eportal/formulare-leistungen/alleformulare/ustvaeru"


def own_forms(got: Any) -> Dict[int, Dict[str, int]]:
    """The forms you gave Kontor yourself (tax.vat_forms: year -> {number: line}) -- only whole ones, of years Kontor has none for."""
    out = {}
    for y, lines in (got.items() if isinstance(got, dict) else ()):
        if re.fullmatch(r"20[0-9]{2}", str(y)) and int(y) not in FORMS and isinstance(lines, dict) and set(lines) == set(KZ) \
                and all(type(n) is int and 1 <= n <= 200 for n in lines.values()):
            out[int(y)] = {kz: lines[kz] for kz in KZ}
    return out


def form(year: int, given: Any = None) -> dict:
    """The form of the year (given: tax.vat_forms -- those you read in yourself, for years Kontor holds none of):
    {"year": the form's year, "checked": whether it is the year's own (else the newest one, "ungeprüft"), "ministry": where to find it,
    "lines": {number: {"line", "name", "checked" (that line checked against the year's own source), "from" (where not: the year
    it is taken from)}}, "order": the numbers by their line (as you fill it in from the top), "url"}."""
    forms = {**{y: {"checked": True, "lines": _lines(**{"k" + kz: n for kz, n in ln.items()})} for y, ln in own_forms(given).items()}, **FORMS}
    own = year in forms
    y = year if own else max((y for y in forms if y in FORMS or y < year), default=year)
    f = forms.get(y) or {"lines": {}}
    took = f.get("assumed") or {}
    ok = own and bool(f.get("checked"))
    lines = {kz: dict({"line": n, "name": name, "checked": ok and kz not in took.get("kz", ())},
                      **({"from": took["from"]} if kz in took.get("kz", ()) else {})) for kz, (n, name) in f["lines"].items()}
    order = sorted(KZ, key=lambda kz: (kz not in lines, lines[kz]["line"] if kz in lines else 0, KZ.index(kz)))
    return {"year": y, "checked": own and bool(f.get("checked")), "lines": lines, "order": order, "url": ELSTER_URL, "ministry": MINISTRY_URL}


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
def proposed_rate(path: str, inside: bool = False) -> str:
    """Kontor's proposal for a category's VAT, by its words: none for what bears none, 7 % for water, else 19 %. inside: the levels below
    an investment's branch alone (Rates.read) -- the street's name says nothing ("Kanalstraße / Miete")."""
    low = _RENT_ZINS.sub(r"\1e", fold_text(path))              # ("Mietzins" is rent)
    if deposit_category(path) or purchase_kind(path, inside) in ("price", "sale"):      # (a let property sold: no taxable supply as a rule, § 1 Abs. 1a UStG)
        return "none"
    if any(w in low for w in WITH_VAT):
        return "19"
    if any(w in low for w in NO_VAT):
        return "none"
    return "7" if any(w in low for w in SEVEN) else "19"


_LETTING = re.compile(r"vermiet|mieter|mieteinnahm|mietertrae|immobilie")


@lru_cache(maxsize=8192)
def proposed_choice(path: str, brings_in: bool, inside: bool = False) -> str:
    """Kontor's proposal for a category: its side by the sign of its payments' sum, its rate by its words -- the special
    prepayment by its name (never a purchase under § 13b: that only as you choose it). The statement of the service charges is
    the tenant's, also where more is paid back than in: it lowers what he paid for (§ 17 UStG), no input tax -- a let property's alone
    (what an office of your own is charged later is a cost, as is the metering service's bill: "Heizkostenabrechnung")."""
    from rental_form import SETTLE
    if "sondervorauszahl" in fold_text(path).replace(" ", "") and not brings_in:
        return "in:svz"
    rate = proposed_rate(path, inside)
    low = fold_text(path).replace(" / ", " ")
    brings_in = brings_in or ((inside or bool(_LETTING.search(low))) and ("heizkosten" not in low or bool(re.search("betriebs|nebenkosten", low))) and bool(SETTLE.search(low)))
    return "none" if rate == "none" else "%s:%s" % ("out" if brings_in else "in", rate)


def _proposed(path: str, chosen: dict, brings_in: bool) -> str:
    name, inside = chosen.read(path) if isinstance(chosen, Rates) else (path, False)
    if isinstance(chosen, Rates) and chosen.mine(path) == "settle":      # (you said it is the tenant's statement, whatever its name)
        inside = True
    return proposed_choice(name, brings_in, inside)


def mark_of(marks: dict, t: Tx) -> str:
    """Your VAT for one payment (tax.vat_of: its id -> one of MARKS) -- "" where none."""
    v = marks.get(str(t.id)) if isinstance(marks, dict) else None
    return v if v in MARKS else ""


# what an authority takes bears no VAT, whatever its category says -- the land transfer tax and the land registry in "Kaufnebenkosten",
# the transparency register in "Sonstige Ausgaben": by who was paid, the land transfer tax also by its text (not a notary's bill naming it)
_AUTHORITY = re.compile(r"finanzamt|steuerkasse|bundeskasse|justizkasse|gerichtskasse|gerichtszahlstelle|landesoberkasse|hauptzollamt|stadtkasse|gemeindekasse"
                        r"|(?:amts|land|register)gericht|grundbuchamt")
_TRANSFER_TAX = re.compile(r"grunderwerbs?steuer|\bgrest\b")
_COURT = ("gericht", "grundbuchamt")
_BESIDE_IT = re.compile(r"\b(am|an dem|nahe|gegenueber|hinter dem|neben dem)( (alten|neuen|ehemaligen))?\s*$")      # ("Parkhaus am Landgericht")
_BILLS = re.compile(r"notar|kanzlei|anwalt|anwaelt|steuerberat|beratung|treuhand|partner|makler|gmbh|\bmbh\b|\bmbb\b|\b(ag|kg|ohg|ug|gbr|se)\b")


def to_authority(t: Tx) -> bool:
    """Whether a payment went to an authority (its taxes, its fees): no VAT in it."""
    who = fold_text(t.name)
    bills = bool(_BILLS.search(who))
    itself = lambda m: not m.group(0).endswith(_COURT) or m.start() == 0 or not (bills or _BESIDE_IT.search(who[:m.start()]))
    return any(itself(m) for m in _AUTHORITY.finditer(who)) or (not bills and bool(_TRANSFER_TAX.search(fold_text(t.purpose))))


def choice_for(t: Tx, path: str, chosen: dict, brings_in: bool) -> Tuple[str, str, bool]:
    """choice_of for one payment of a category: input tax only proposed is none in what an authority took."""
    side, rate, proposed = choice_of(path, chosen, brings_in)
    return side, not_in(t, rate) if proposed and side == "in" else rate, proposed


def not_in(t: Tx, rate: str) -> str:
    """A rate only proposed, for one payment: none in what an authority took (7 % stays: water, which a town sells too)."""
    return "none" if rate == "19" and to_authority(t) else rate


def _year_named(t: Tx) -> int:
    """The year a special prepayment is for: the one its purpose names alone -- the year paid, the next ("Sondervorauszahlung
    2027" paid in December 2026) or the one before (paid late: "Sondervorauszahlung 2026" in January 2027) --, else the year
    paid."""
    got = {int(y) for y in re.findall(r"(?<![0-9])(20[0-9]{2})(?![0-9])", "%s %s" % (t.purpose, t.booking_text))}
    y = t.booking_date.year
    return got.pop() if len(got) == 1 and next(iter(got)) in (y - 1, y, y + 1) else y


class Rates(dict):
    """Your VAT per category (tax.vat_rates: category -> rate), and how a category without one is read (report.reader)."""

    def __init__(self, config: dict) -> None:
        got = (config.get("tax") or {}).get("vat_rates")
        super().__init__(got if isinstance(got, dict) else {})
        self._config, self._said, self._props, self._mine = config, reader(config), _property_branches(config), my_choices(config)
        self._rules = ruling(config)
        self._branches, self._beside, self._read = _main_branches(config), further_categories(config), {}

    def mine(self, path: str) -> Optional[str]:
        """What you chose for a category in the cash flow, as it counts there: its own, or its group's (report.ruling)."""
        return self._mine.get(self._rules(path))

    def _position_only(self, path: str) -> bool:
        """You chose a position of income or expenses for it (or above it), not what its payments are for: that says where it counts
        in the cash flow, nothing about VAT -- its words do ("Kreditzinsen" under "Sonstige Ausgaben")."""
        v = self.mine(path)
        return v not in (None, "transfer", "vat") and v not in PURPOSES and (POS.get(v) or ("",))[0] in ("income", "expenses")

    def read(self, path: str) -> Tuple[str, bool]:
        """A category as its VAT is proposed from it: (its words, whether they stand below an investment) -- of one below a property's
        or an investment's branch only the levels below it, the branch's own name being a street's or a company's."""
        if path not in self._read:
            name = called(path, self._config) if self._position_only(path) else self._said(path)
            b = read_in(path, self._config, self._branches) or bool(property_branch(path, self._beside))
            rel = (below(name, b) if isinstance(b, str) and b else None)
            self._read[path] = (rel, True) if rel else ("", True) if path in self._props and name == path else (name, bool(b))
        return self._read[path]


def rates(config: dict) -> Rates:
    return Rates(config)


def choice_of(path: str, chosen: dict, brings_in: bool) -> Tuple[str, str, bool]:
    """(side, rate, whether it is only Kontor's proposal) of a category -- yours (rates) where set. side: "out" (sales)
    or "in" (input tax); with no VAT the side its sum gives."""
    v = chosen.get(path) if isinstance(chosen, dict) else None
    proposed = v not in CHOICES
    v = _proposed(path, chosen, brings_in) if proposed else v
    side, rate = v.split(":") if ":" in v else ("out" if brings_in else "in", "none")
    return side, rate, proposed


def rate_in(config: dict, area_id: str, t: Tx, path: str, brings_in: bool, chosen: Optional[Rates] = None) -> Optional[int]:
    """The VAT rate in a payment as its area's VAT return reads it: your choice for the payment, else its category's -- 0: none in
    it, None: the area files no return. chosen: rates(config), for many payments made once."""
    if settings(config, area_id) is None:
        return None
    st = config.get("tax") or {}
    mark = mark_of(st.get("vat_of") or {}, t)
    rate = (mark.split(":")[1] if ":" in mark else "none") if mark in CHOICES else choice_for(t, path, chosen if chosen is not None else rates(config), brings_in)[1]
    return PERCENT.get(rate, 0)


def beside_in(config: dict, t: Tx) -> float:
    """The interest and costs of a reminder in what a tenant paid (tax.vat_beside: core.with_beside) -- damages, no consideration: no
    VAT in them (UStAE 1.3). 0: none, or you said yourself what VAT the payment holds."""
    st = config.get("tax") or {}
    return 0.0 if mark_of(st.get("vat_of") or {}, t) else (st.get("vat_beside") or {}).get(str(t.id), 0.0)


def net_in(config: dict, area_id: str, t: Tx, path: str, brings_in: bool, chosen: Optional[Rates] = None) -> float:
    """A payment without the VAT in it, as its area's VAT return reads it (rate_in, beside_in)."""
    free = beside_in(config, t)
    return round(net_of(t.amount - free, rate_in(config, area_id, t, path, brings_in, chosen)) + free, 2)


def in_property_rows(config: dict, area_id: str, cashflow: dict, tx_of: Callable[[int], Any]) -> None:
    """On each row a property has in the cash flow (its rent, its costs -- gross, as paid): the VAT in what was paid, per month
    ("vat_in", signed as the row; only where there is any). A property's calculation reckons net: the planning puts this VAT back on
    where it plans the payments to the tax office too (report._with_vat). Nothing where the area files no return."""
    if settings(config, area_id) is None:
        return
    ids, chosen = cashflow.get("cf_ids") or {}, rates(config)
    for sec in cashflow.get("sections") or []:
        for z in sec["rows"]:
            if not z.get("property_name"):
                continue
            got: Dict[str, float] = {}
            for mk, some in (ids.get(sec["name"] + "\u001f" + z["row"]) or {}).items():
                txs = [t for t in map(tx_of, some) if t is not None]
                v = round(sum(t.amount - net_in(config, area_id, t, norm_cat(t.category_path), sec["name"] == "income", chosen) for t in txs), 2)
                if v:
                    got[mk] = v
            if got:
                z["vat_in"] = got


def net_of(amount: float, rate: Optional[int]) -> float:
    """A payment without the VAT in it, to the cent (rate: in per cent, None or 0: none in it)."""
    return round(amount / (1 + (rate or 0) / 100.0), 2) + 0.0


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


def _period(d: date, mode: str) -> str:
    """The key of the period d is in (periods)."""
    return "%d-Q%d" % (d.year, (d.month + 2) // 3) if mode == "quarterly" else "%d-%02d" % (d.year, d.month)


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


def _foreign(f: dict) -> bool:
    """The tax of another country: of a seller with a VAT number (else an address) of another country."""
    return bool(f.get("country")) and f["country"] != "DE"


def _own_rates(f: dict) -> bool:
    """Only rates Germany had when it was written (16 and 5 % in the second half of 2020 -- its invoices came until the end of 2021)."""
    was = ("19", "7") + (("16", "5") if "2020-07-01" <= str(f.get("date")) <= "2021-12-31" else ())
    return all(v["rate"] in was for v in f["vat"] if v["cat"] == "S")


ADVANCES = ("386", "326", "875")                    # an invoice before the service is done: prepayment, partial (also of a construction contract)


def _days_between(a: str, b: str) -> int:
    return (date.fromisoformat(b) - date.fromisoformat(a)).days


class _Stated:
    """An electronic invoice while its payments go through, in signed cents (a credit note: less than nothing). Two parts of it are
    paid: what was paid before it (`pre`: by payments older than it -- they count here only where they are linked to it --, by one the
    bank booked just after it, or, where nothing is left to pay, by any) and what it leaves to pay (`rest`; less than nothing: it pays
    back). share: the tax in each cent of it; None: it says of none (its gross is 0)."""

    def __init__(self, f: dict):
        sign, gross, rates = -1 if f["credit"] else 1, f["gross"], {v["rate"] for v in f["vat"] if v["cat"] == "S"}
        tax = 0 if _foreign(f) else sum(v["tax"] for v in f["vat"] if v["cat"] == "S")
        self.odd = bool(tax) and not _own_rates(f)                      # a rate Germany did not have: at most the tax it owes by law (§ 14c UStG)
        if self.odd:
            tax = min(abs(tax), (abs(gross) * 38 + 119) // 238) * (1 if tax > 0 else -1)
        self.f, self.pre, self.rest = f, sign * f.get("prepaid", 0), sign * (gross - f.get("prepaid", 0))
        self.share: Optional[Fraction] = Fraction(tax, gross) if gross else Fraction(0) if not rates or _foreign(f) else None
        extra = sign * f["due"] - self.rest                             # to pay beyond that: rounded, or (more than a euro) collected for others
        self.third, self.rounding = (extra, 0) if abs(extra) > 100 else (0, extra)
        self.early = self.paid = self.others = self.over = self.given = 0          # paid: of `pre`, of `rest`, of the money for others, beyond all -- and the tax given out

    def state(self) -> Tuple[int, int, int, int]:
        return self.early, self.paid, self.others, self.over

    def had(self) -> int:
        return self.early + self.paid

    def _older(self, day: str) -> bool:
        return day < self.f["date"] or not self.rest

    def open(self, day: str) -> int:
        """What a payment of this day can pay of it."""
        return (self.pre - self.early if self._older(day) else 0) or self.rest - self.paid

    def ways(self, day: str) -> List[Tuple[int, str]]:
        """What it asks for or gives back exactly, as (cents, which): nothing, what is open -- with the money for others and rounded, or without, less a
        discount it grants --, what was paid too much, else all of what was paid."""
        left, ahead, out = self.rest - self.paid, self.pre - self.early, [(0, "")]
        if ahead and self._older(day):                                  # (older than the invoice: by its own word of what was paid before)
            out.append((ahead, "pre"))
        elif left:
            asks = left + self.third - self.others + self.rounding
            out += [(asks, "open"), (left, "rest")]
            out += [(int((Decimal(asks) * (100 - Decimal(p)) / 100).quantize(Decimal(1), ROUND_HALF_UP)), "less") for p in self.f.get("skonto") or []]
        if ahead and not self.paid and not self._older(day) and _days_between(self.f["date"], day) <= 14:
            out.append((ahead, "pre"))                                  # (a card's payment, booked after the invoice was written)
        if self.over:                                                   # (that goes back first)
            out.append((-self.over, "over"))
        elif self.had():
            out += [(-self.had() - self.others, "back"), (-self.had() - self.others - self.rounding, "back")]
        return [(c, w) for c, w in {c: w for c, w in reversed(out) if c or not w}.items()][::-1]          # (each amount once, as named first)

    def take(self, cents: int, which: str = "", day: str = "") -> None:
        """Cents of a payment go to it: one of the `ways`, else (no word) as part of what is open that day, or of what was paid back."""
        if which == "pre":
            self.early = self.pre
        elif which == "open":
            self.paid, self.others = self.rest, self.third
        elif which == "rest":
            self.paid = self.rest
        elif which == "less":
            now = self.paid + cents - (self.third - self.others); self.others = self.third
            self.paid = self.rest if abs(now) > abs(self.rest) else now      # (rounded up beyond its gross: no more tax than it states)
        elif which == "back":
            self.early = self.paid = self.others = 0
        elif which == "over":
            self.over = 0
        elif self._older(day) and self.pre != self.early and cents * (self.pre - self.early) > 0:
            self.early += cents
        elif cents * self.paid < 0 and abs(cents) > abs(self.paid) and self.early * self.paid > 0:
            self.early += cents + self.paid; self.paid = 0
        else:
            self.paid += cents


def _settle(cs: List[_Stated], cents: int, day: str) -> Tuple[int, bool]:
    """One payment (a refund: negative) towards its invoices -> (what is left that none of them asks for, whether it is clear what it
    pays). Clear: just what one, some or all of them ask for or give back; a part of one, or of several with the same share of tax.
    Else as little input tax as it can be: the least taxed first, a refund the most taxed first, money for others before all; with a
    credit note taken off, or not."""
    every = [x.ways(day) for x in cs]
    if math.prod(len(w) for w in every) <= 5000:
        tries = itertools.product(*every)
    else:                                                                # (many: all of what they ask for, or less all their discounts)
        asks = [next((w for w in ways if w[1] and w[0] * x.open(day) > 0), ways[0]) for x, ways in zip(cs, every)]
        tries = iter([tuple(asks), tuple(next((w for w in ways if w[1] == "less"), a) for a, ways in zip(asks, every))])
    old = [x.state() for x in cs]

    def tax() -> Fraction:                                               # what this payment adds as it stands now; and back again
        got = sum((x.share or Fraction(0)) * (x.had() - o[0] - o[1]) for x, o in zip(cs, old))
        for x, o in zip(cs, old):
            x.early, x.paid, x.others, x.over = o
        return got
    tried: List[Tuple[Fraction, tuple]] = []
    for ways in tries:
        discounts = sum(w[1] == "less" for w in ways)
        if any(w[1] for w in ways) and abs(sum(w[0] for w in ways) - cents) <= (0 if discounts < 2 else 1 if discounts < 5 else discounts // 2):
            for x, w in zip(cs, ways):
                x.take(w[0], w[1]) if w[1] else None
            tried.append((tax(), ways))
    if tried:
        least = min(tried, key=lambda t: t[0])
        clear = max(t[0] for t in tried) - least[0] <= 1
        use = next((t for t in tried if clear and all(w[1] == "open" for w in t[1])), least)          # (just what all ask for: that, not a cent less by another sum of theirs)
        for x, w in zip(cs, use[1]):
            x.take(w[0], w[1]) if w[1] else None
        return 0, clear
    if len({x.open(day) > 0 for x in cs if x.open(day)}) < 2:
        return _part(cs, cents, day)
    _part(cs, cents, day); without = tax()
    _part(cs, cents, day, True); less = tax()
    left, clear = _part(cs, cents, day, less < without)
    return left, clear and abs(without - less) <= 1


def _part(cs: List[_Stated], cents: int, day: str, net: bool = False) -> Tuple[int, bool]:
    """A payment that is not just what its invoices ask for, given out among them (_settle) -> the same. net: what goes the other way
    (a credit note beside invoices to pay) is taken off first, the most taxed first."""
    share = lambda x: x.share or Fraction(0)
    way, clear = 1 if cents > 0 else -1, True
    if net:
        spare = max(0, way * sum(x.open(day) for x in cs if way * x.open(day) > 0) - abs(cents))          # (no more than the others can take)
        for x in sorted((x for x in cs if way * x.open(day) < 0), key=share, reverse=way > 0):
            p = -way * min(spare, abs(x.open(day))); x.take(p, "", day); cents -= p; spare -= abs(p)
    part = lambda have: way * min(abs(cents), max(0, way * have))
    for x in cs:                                                          # what was paid too much, then the money for others
        p = part(-x.over); x.over += p; cents -= p
        p = part(x.third - x.others) if way * x.open(day) > 0 else 0
        x.others += p; cents -= p; clear = clear and not p
    asking = sorted((x for x in cs if way * x.open(day) > 0), key=share, reverse=way < 0)
    if any(share(x) != share(asking[0]) for x in asking) and abs(cents) < abs(sum(x.open(day) for x in asking)):
        clear = False
    for x in asking:
        while part(x.open(day)):                                          # (twice where it is older than the invoice: of its advances, then of the rest)
            p = part(x.open(day)); x.take(p, "", day); cents -= p
    back = sorted((x for x in cs if way * x.had() < 0), key=share, reverse=way < 0)
    if any(share(x) != share(back[0]) for x in back) and abs(cents) < abs(sum(x.had() for x in back)):
        clear = False
    for x in back:
        p = part(-x.had()); x.take(p); cents -= p
        p = part(-x.others); x.others += p; cents -= p
    if cents < 0 and not back and all(x.rest > 0 and not x.had() for x in cs):          # (paid by a payment that has no link to them)
        for x in sorted(cs, key=share, reverse=True):
            p = part(-x.rest); x.take(p); cents -= p
    return (cents if abs(cents) > 1 + sum(abs(x.rounding) for x in cs) else 0), clear


def einvoice_vat(paid: List[Tuple[int, int, int, str]], einvoices: Dict[int, List[Optional[dict]]]) -> Dict[int, dict]:
    """The input tax of payments their electronic invoices state: of each invoice's tax the share paid, together its tax to the cent
    and never more -- only that may be deducted (§ 15 Abs. 1 S. 1 Nr. 1 UStG), whatever the category's rate says. paid: (transaction
    id, cents paid; a refund negative, the category's per cent, the day), in the order paid; einvoices: transaction id -> the facts of its
    electronic invoices (einvoice_read.facts, usable ones only), None for each other invoice linked to it. -> {id: {"vat": cents,
    "numbers": [...], "reverse": you owe the tax, "foreign": another country's, "advance": an invoice before the service, "rest":
    cents that count at the category's rate -- beyond the invoices, with another one beside them, or a refund they know nothing of --,
    "why": "amount" | "currency" | "rate" where they do not fit the payment}}.

    One payment after the other: a later one never changes what an earlier one counts (a return may be filed with it). One that brings
    back to the cent all that was paid for these invoices takes back all the tax counted for it, however it was given out among them."""
    out: Dict[int, dict] = {}
    known: Dict[tuple, _Stated] = {}
    went: Dict[tuple, List[Tuple[frozenset, int, int, int, int]]] = {}         # an invoice -> its payments: (the invoices of each, its id, cents, the tax, of them at the category's rate)
    for i, cents, percent, day in paid:
        got = einvoices.get(i) or []
        mine = {(str(f["seller"]).casefold(), f["number"], f["date"], f["gross"], f["credit"]): f for f in got if f}       # (the .xml and the PDF of one invoice: once)
        if not mine or not cents:
            continue
        cs, beside = [known.setdefault(k, _Stated(f)) for k, f in sorted(mine.items(), key=lambda m: (m[1]["date"], m[0]))], None in got          # (the oldest first, in whatever order they are linked)
        by_rate = lambda c: int((Decimal(c * percent) / (100 + percent)).quantize(Decimal(1), ROUND_HALF_UP))
        none = not beside and all(x.share == 0 for x in cs)                # no tax to deduct in any of them, whatever is paid
        before, rest, why = [(x.early, x.paid) for x in cs], 0, ""
        those = {w for k in mine for w in went.get(k, ())}
        undone = bool(those) and all(w[0] == frozenset(mine) for w in those) and sum(w[2] for w in those) == -cents
        if undone:
            vat, rest = -sum(w[3] for w in those), -sum(w[4] for w in those)
            why = "currency" if not none and any(x.f["currency"] != "EUR" for x in cs) else ""
            for x in cs:
                x.early = x.paid = x.others = x.over = x.given = 0
        elif not none and any(x.f["currency"] != "EUR" for x in cs):         # what it is in euros it does not say: the share of its tax, at most the category's
            vat = min(int(abs(cents) * min(x.share or Fraction(0) for x in cs)), abs(by_rate(cents))) * (1 if cents > 0 else -1)
            why = "currency"
        else:
            rest, clear = _settle(cs, cents, day)
            moved = [x.had() - a - b for x, (a, b) in zip(cs, before)]
            if rest > 0 and rest == sum(a + b for a, b in before):      # (paid in part before, now as a whole: the other one may be its copy)
                clear = False
            if rest > 0 and not (beside and any(moved)):                   # (more than they ask for: no tax in it -- beside another invoice: that one's, unless they were paid already)
                cs[0].over += rest; rest, clear = 0, False
            elif rest and not beside:
                clear = False
            raw = [(x.share or Fraction(0)) * x.had() for x in cs]         # (each invoice's tax for its part paid: whole cents, together the rounded sum)
            whole = [math.floor(v) for v in raw]
            more = math.floor(sum(raw) + Fraction(1, 2)) - sum(whole)
            for j in sorted(range(len(cs)), key=lambda j: whole[j] - raw[j])[:more]:
                whole[j] += 1
            vat = sum(whole) - sum(x.given for x in cs)
            for x, v in zip(cs, whole):
                x.given = v
            why = "" if none else "rate" if any(x.odd for x in cs) else "" if clear else "amount"
            rest = 0 if none else rest + sum(m for x, m in zip(cs, moved) if x.share is None)
            vat += by_rate(rest)
        used = [x for x, was in zip(cs, before) if (x.early, x.paid) != was] or cs
        out[i] = {"vat": vat, "numbers": sorted(x.f["number"] for x in used), "reverse": any(v["cat"] in ("AE", "K") for x in used for v in x.f["vat"]),
                  "foreign": any(_foreign(x.f) and x.f["tax"] for x in used), "advance": all(x.f.get("type") in ADVANCES for x in cs)}
        out[i].update({k: v for k, v in (("why", why), ("rest", rest)) if v})
        for k in mine:
            went[k] = [] if undone else went.get(k, []) + [(frozenset(mine), i, cents, vat, rest)]
    return out


def einvoice_payments(rows: List[Tuple[Tx, str, str]], chosen: dict, marks: Optional[dict], einvoices: Optional[Dict[int, List[Optional[dict]]]]) -> Dict[int, dict]:
    """einvoice_vat for an area's payments (rows: all of them, of every year -- an invoice may be paid in parts): the expenses whose
    category bears 19 or 7 % and that have no VAT of their own chosen by you."""
    if not einvoices:
        return {}
    side: Dict[str, float] = {}
    for t, what, path in rows:
        if what == "cat":
            side[path] = side.get(path, 0.0) + t.amount
    costs = []
    for t, what, path in rows:
        if what == "cat" and t.id in einvoices and mark_of(marks or {}, t) not in CHOICES:
            sd, rate, _ = choice_for(t, path, chosen, side[path] > 0)
            if sd == "in" and rate in PERCENT:
                costs.append((t.booking_date, t.id, int(round(-t.amount * 100)), PERCENT[rate], t.booking_date.isoformat()))
    return einvoice_vat([x[1:] for x in sorted(costs)], einvoices)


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
    out = {t.id for t in txs if "invoice" in kinds.get(t.id, ())}
    if since:                                                 # (no document: nobody's payments to look for)
        under = [(k, t.id) for t in txs for k in (who(t),) if k in since and t.booking_date >= since[k]]
        again = Counter(k for k, _ in under)
        out |= {i for k, i in under if again[k] > 1}
    return out


def build_vat(rows: List[Tuple[Tx, str, str]], year: int, sett: dict, chosen: dict, invoices: Dict[int, List[str]], filed: dict,
              today: date, marks: Optional[dict] = None, rent=None, einvoices: Optional[Dict[int, List[Optional[dict]]]] = None,
              backed: Optional[Set[int]] = None, beside: Optional[Dict[str, float]] = None) -> dict:
    """The VAT return of one area for each period of the year. rows: tax.entity_rows; chosen: tax.vat_rates (category -> rate);
    invoices: transaction id -> the invoice dates of its invoices ("": one without); filed: tax.vat_filed[area] (period -> {"at",
    "kz"}) -- the figures as they were when you marked it filed; marks: tax.vat_of (a payment's own VAT); rent: the area's leases
    (vat_rent.book) -- what they say goes into each month, the payments they explain count no more by themselves; einvoices:
    transaction id -> the facts of the electronic ones among its invoices (einvoice_vat; None: another invoice), "dated" where its
    date is the one that counts; backed: the payments with a receipt of their own or under a contract (with_receipt) -- the others'
    input tax has no invoice yet (§ 15 Abs. 1 S. 1 Nr. 1 UStG): counted all the same, and said ("no_invoice"; None: not looked at);
    beside: the interest and costs of a reminder in what a tenant paid (leases.beside) -- damages, no consideration (UStAE 1.3): no
    sale, and named in the period they came in ("beside"). Money back that counts by the date of its invoice or the month its purpose
    names, in another period than the one it was paid in: named in both ("late": {"id", "date", "name", "amount", "in", "paid_in": the
    periods, "by", "fix": a correction under § 17 would count it at the same rate})."""
    from vat_rent import _returned
    soll_in = lambda d: basis_in(sett, d.year * 12 + d.month - 1) == "soll"
    side: Dict[str, float] = {}
    for t, what, path in rows:
        if what == "cat":
            side[path] = side.get(path, 0.0) + t.amount
    plan = periods(year, sett["mode"])
    first_paid = min((t.booking_date for t, _, _ in rows), default=None)      # (before it: no return to file -- "before")
    key_of = lambda d: next((k for k, a, b in plan if a <= d <= b), None)
    per: Dict[str, dict] = {k: {"rows": [], "exact": {n: 0.0 for n in ("81", "86", "48", "73", "50", "66", "37", "39")}, "no_date": 0,
                                "uncategorized": 0, "by_payment": 0, "unfit": 0, "reverse": 0, "no_invoice": [], "beside": [], "late": []} for k, _, _ in plan}
    cats: Dict[str, dict] = {}
    of_path = {k: choice_of(k, chosen, x > 0) for k, x in side.items()}          # (a category's choice, worked out once: the same for each of its payments)
    by_er = einvoice_payments(rows, chosen, marks, einvoices)
    for t, what, path in rows:
        if what == "interest":
            continue
        # paid outside the year and the two months after it: of this year only by an invoice's date, by your choice for the payment or as
        # a special prepayment -- most payments of ten years are none of it
        if not 1 <= (t.booking_date.year - year) * 12 + t.booking_date.month <= 14 and t.id not in invoices and not mark_of(marks or {}, t) and \
                (what == "none" or of_path[path][1] != "svz"):
            continue
        mark = mark_of(marks or {}, t)
        free = 0.0 if mark else (beside or {}).get(str(t.id), 0.0)
        if free and key_of(t.booking_date):
            per[key_of(t.booking_date)]["beside"].append({"id": t.id, "date": t.booking_date.isoformat(), "name": t.name, "amount": free})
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
            if not 1 <= (t.booking_date.year - year) * 12 + t.booking_date.month <= 14:       # (its text names one of the two months before at most)
                continue
            m = None if rent is not None and t.id in rent.by_day else _text_month(t)
            if m and soll_in(m):
                day, by = m, "text"
        elif not out:
            got = sorted(d for d in invoices.get(t.id) or [] if d)
            if got:
                day, by = date.fromisoformat(got[-1]), "invoice"
                if any(f and f.get("dated") and f["date"] == got[-1] for f in (einvoices or {}).get(t.id) or []):
                    by = "einvoice"
                    if t.amount > 0:          # (money back: a change of the invoice, a credit note alike, counts once it comes -- § 17 Abs. 1 S. 8 UStG, BFH V R 56/06)
                        day, by = t.booking_date, "refund"
            if by_er.get(t.id, {}).get("advance") and t.booking_date > day:          # (paid before the service: once paid)
                day, by = t.booking_date, "advance"
        k, paid = key_of(day), None
        if by in ("invoice", "text") and (t.amount > 0) != out and _period(day, sett["mode"]) != _period(t.booking_date, sett["mode"]) and not _returned(t):
            paid = key_of(t.booking_date)                     # money back: the law counts it in the month it is paid
            back = {"id": t.id, "date": t.booking_date.isoformat(), "name": t.name, "amount": round(t.amount, 2), "by": by, "in": _period(day, sett["mode"]),
                    "paid_in": _period(t.booking_date, sett["mode"]), "fix": what == "cat" and (not mark or of_path[path][:2] == (sd, rate))}
        else:
            back = None
        if k is None and paid is None:
            continue
        if k and what == "cat" and mark not in CHOICES:             # (a category's list: the payments its choice counts)
            c = cats.setdefault(path, {"path": path, "side": "out" if out else "in", "rate": rate, "proposed": proposed, "count": 0, "amount": 0.0})
            c["count"] += 1; c["amount"] += t.amount
        if proposed and not out:
            rate = not_in(t, rate)
        if rate == "none" or (rate == "free" and not out):
            continue
        for p in (k, paid) if back else ():
            if p:
                per[p]["late"].append(back)
        if k is None:
            continue
        row = {"id": t.id, "date": t.booking_date.isoformat(), "day": day.isoformat(), "by": by, "name": t.name, "path": path,
               "amount": round(t.amount, 2), "rate": rate, "mark": mark}
        if rate == "svz":
            row.update(kz="39", net=0.0, vat=round(-t.amount, 2))
        elif rate == "13b":                                    # what was paid is the base; the tax on it owed and deducted
            base = round(-t.amount, 2)
            row.update(kz="73", net=base, vat=round(base * 0.19, 2))
        elif out:
            p, sale = PERCENT.get(rate, 0), round(t.amount - free, 2)
            if not sale:
                continue
            net = round(sale * 100 / (100 + p), 2)
            row.update(amount=sale, kz="48" if rate == "free" else "81" if rate == "19" else "86", net=net, vat=round(sale - net, 2))
        else:
            p, er = PERCENT[rate], by_er.get(t.id)
            vst = er["vat"] / 100 if er else round(-t.amount * p / (100 + p), 2)
            row.update(kz="66", net=round(-t.amount - vst, 2), vat=vst)
            if er:                                             # its electronic invoice: its tax -- or why that is not the payment's
                row["einvoice"] = {k: v for k, v in er.items() if k in ("why", "numbers", "reverse", "foreign", "rest") and v}
                per[k]["unfit"] += "why" in er
                per[k]["reverse"] += bool(er.get("reverse"))
            if by == "booking":
                per[k]["no_date"] += 1
                if backed is not None and vst > 0 and t.id not in backed:
                    row["no_invoice"] = True
                    per[k]["no_invoice"].append(row)
        per[k]["exact"][row["kz"]] += row["net"] if row["kz"] in WHOLE else row["vat"]
        lowers = (row["vat"] if row["kz"] == "66" else row["net"]) < 0
        if mark == "17u" and row["kz"] in ("81", "86", "66") and lowers:       # (only a reduction, of a taxable sale or of input tax)
            row["also"] = "37" if row["kz"] == "66" else "50"
            per[k]["exact"][row["also"]] -= row["vat"] if row["kz"] == "66" else row["net"]
        per[k]["rows"].append(row)
        if rent is not None and out and row["kz"] in ("81", "86", "48") and not mark and t.id not in rent.by_day and soll_in(date.fromisoformat(row["day"])) and rent.rental(path):
            per[k]["by_payment"] += 1                         # (a rent no lease in Kontor explains)
    index = lambda d: d.year * 12 + d.month - 1
    used = {k for k, p in per.items() if p["rows"]}           # (by a payment: its invoice may be older than the first one)
    for k, a, b in plan if rent is not None else ():
        for m in range(index(a), index(b) + 1):
            for row in rent.rows.get(m, ()):
                per[k]["exact"][row["kz"]] += row["net"]
                if row.get("also"):
                    per[k]["exact"][row["also"]] -= row["net"]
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
        if was is not None:                                # (marked filed by a Kontor that still showed these two with a minus: the same figure)
            was = {n: abs(v) if n in ("50", "37") else v for n, v in was.items()}
        changed = [n for n in KZ if was is not None and abs(float(was.get(n) or 0) - kz[n]) > 0.004]
        state = ("changed" if changed else "filed") if was is not None else "running" if today <= last else \
            "before" if k not in used and (first_paid is None or last < first_paid) else "overdue" if today > due else "open"
        p["rows"].sort(key=lambda r: (r["day"], r["id"] or 0))
        more = {"rent": dict(rent.view(index(first), index(last), last, was is not None), by_payment=p["by_payment"])} if rent is not None else {}
        out_periods.append({"key": k, "from": first.isoformat(), "to": last.isoformat(), "due": due.isoformat(), "state": state,
                            "filed_at": mine.get("at", "") if was is not None else "", "filed": was, "changed": changed, "kz": kz, "tax": tax, "exact": ex,
                            "rows": p["rows"], "no_date": p["no_date"], "uncategorized": p["uncategorized"],
                            "unfit": p["unfit"], "beside": p["beside"], "late": p["late"], "reverse": p["reverse"],          # (payments their e-invoices do not fit; those whose tax you owe: not in the figures)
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
        out.append({"path": path, "side": side, "rate": rate, "proposed": proposed, "suggested": _proposed(path, chosen, c["sum"] > 0),
                    "count": c["count"]})
    return sorted(out, key=lambda c: (c["side"] != "out", c["path"].lower()))
