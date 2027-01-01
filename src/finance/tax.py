"""Steuer-Jahresauswertung je Entitaet (je Bereich in seiner Rechtsform: privat, GbR, GmbH …) aus den MoneyMoney-Daten.

Keine Steuerberatung, sondern die geordnete Zusammenstellung dessen, was in
MoneyMoney kategorisiert ist -- je Jahr und Entitaet:

* Kategoriesummen (ohne Umbuchungen), Betraege ohne Kategorie als Pruefposten
* Vermietung je Objekt: Kategorien nach dem Muster  <Vermietung> \\ <Objekt> \\ <Art>
  (z.B. "Vermietung\\Musterstrasse\\Mieteinnahmen"); Objekte entstehen allein aus
  den Kategorienamen -- beliebig viele je Entitaet, nichts ist fest verdrahtet
* Schuldzinsen je Darlehenskonto (Zins-/Gebuehrenbuchungen), Objekt-Zuordnung
  ueber tax.property_loans oder automatisch bei genau einem Objekt
* AfA je Objekt und Jahr: von Hand (tax.depreciation), sonst aus dem Anlagenverzeichnis der Immobilie (depreciation.py: aus den
  Buchungen ihres Asts, je Buchung aufteilbar), sonst aus der aktiven Kalkulation
* Privat: Zuordnung der Kategorien zu Steuerpositionen (Anlage N/KAP/V,
  Sonderausgaben, aussergewoehnliche Belastungen, §35a, Spenden, Steuern)
  ueber tax.positions, mit Namensheuristik als Standard
* Anteil des Gesellschafters (aus den Beteiligungsregeln) am GbR-Ergebnis
* Jahreswechsel (§ 11 EStG, 10-Tage-Regel): regelmaessige Zahlungen vom 22.12. bis 10.01. mit dem Jahr, zu dem sie gehoeren --
  Kontor schlaegt vor, das Jahr wechselt erst mit deiner Wahl (tax.year_of je Umsatz, tax.year_rules je Zahlungsreihe)
* Vorfaelligkeitsentschaedigung: Schuldzinsen nur, wenn die Immobilie nach einer Umschuldung vermietet bleibt -- das sagen die
  Buchungen nicht, du waehlst es je Buchung (tax.penalty_of); bei einem Verkauf (und bis zur Wahl) zaehlt sie nicht
"""
from __future__ import annotations

import bisect
import re
from collections import defaultdict
from dataclasses import replace
from datetime import date, timedelta
from functools import cache, lru_cache
from typing import Callable, Dict, Iterable, List, Optional, Set, Tuple

from model import Ledger, Tx, norm_cat
from report import ASSET_LIKE, ASSET_ROLES, COST_WORDS, PARTNERSHIPS, POS, PARTNER_TAXES, account_roles, area_form, asset_payments, below, beside_the_bank, called, deposit_category, fold_text, investment_branches, foreign_currency, position_of, property_branch, property_part, purchase_kind, reader, said_level, purchase_mixed, pays_vat, row_names, _RENT_ZINS, _is_cost
from model import MARK, kontor_made, marks_in, own_marks, part
from i18n import tr
import depreciation
import kept
import partners

POSITION_HINTS = [
    ("gehalt", "Anlage N (Arbeitslohn)"), ("lohn", "Anlage N (Arbeitslohn)"), ("tantieme", "Anlage N (Arbeitslohn)"),
    ("kapitalertr", "Anlage KAP"), ("dividend", "Anlage KAP"), ("zinsertr", "Anlage KAP"), ("zinseinnahm", "Anlage KAP"),
    ("ausschütt", "Anlage KAP / GbR-Anteil"), ("ausschuett", "Anlage KAP / GbR-Anteil"),
    ("krankenversicherung", "Sonderausgaben: Vorsorge (Basis)"), ("pflegeversicherung", "Sonderausgaben: Vorsorge (Basis)"),
    ("rentenversicherung", "Sonderausgaben: Altersvorsorge"), ("altersvorsorge", "Sonderausgaben: Altersvorsorge"),
    ("haftpflicht", "Sonderausgaben: weitere Vorsorge"), ("unfallversicherung", "Sonderausgaben: weitere Vorsorge"),
    ("berufsunf", "Sonderausgaben: weitere Vorsorge"), ("rechtsschutz", "nicht abziehbar (privat)"),
    ("spende", "Sonderausgaben: Spenden"), ("kirchensteuer", "Sonderausgaben: Kirchensteuer"),
    ("handwerker", "§ 35a: Handwerker"), ("haushaltsnah", "§ 35a: haushaltsnahe Dienstleistungen"),
    ("gesundheit", "Außergewöhnliche Belastungen (ggf.)"), ("arzt", "Außergewöhnliche Belastungen (ggf.)"),
    ("steuern", "Gezahlte Steuern / Vorauszahlungen"), ("finanzamt", "Gezahlte Steuern / Vorauszahlungen"),
    ("bildung", "Werbungskosten (ggf.)"), ("arbeitsmittel", "Werbungskosten (ggf.)"),
    ("invest", "Umschichtung (nicht relevant)"), ("depot", "Umschichtung (nicht relevant)"), ("wertpapier", "Umschichtung (nicht relevant)"),
    ("sparen", "Umschichtung (nicht relevant)"), ("tilgung", "Umschichtung (nicht relevant)"),
    ("wohnen", "nicht abziehbar (privat)"), ("miete", "nicht abziehbar (privat)"), ("lebensmittel", "nicht abziehbar (privat)"),
    ("gastro", "nicht abziehbar (privat)"), ("kleidung", "nicht abziehbar (privat)"), ("urlaub", "nicht abziehbar (privat)"),
    ("geschenk", "nicht abziehbar (privat)"), ("abos", "nicht abziehbar (privat)"), ("mobilit", "nicht abziehbar (privat)"),
    ("sonstiges", "nicht abziehbar (privat)"), ("anderes", "nicht abziehbar (privat)"), ("strom", "nicht abziehbar (privat)"),
    ("internet", "nicht abziehbar (privat)"), ("rundfunk", "nicht abziehbar (privat)"),
]

GENERIC = {"nicht abziehbar (privat)": "tax_nicht_abziehbar", "Umschichtung (nicht relevant)": "tax_umschichtung"}   # shown in the user's language


def _NO_TAX() -> Tuple[str, ...]:
    """The positions that count nowhere in a private tax return -- as Kontor names them in the language set, and as written in
    a position of yours (German)."""
    return tuple(GENERIC) + (tr("tax_nicht_abziehbar"), tr("tax_umschichtung"), tr("tax_ohne_zuordnung"))


# ---------------------------------------------------------------------------
# Jahreswechsel: § 11 Abs. 1 S. 2 / Abs. 2 S. 2 EStG
# ---------------------------------------------------------------------------
# Cash basis: a payment counts in the year it is paid -- except a regularly recurring one paid within ten days of the turn of the
# year (22.12.-10.01.) that belongs to the other year (and falls due within those days too): it counts in the year it belongs to.
# Only where the cash basis holds: the private area and partnerships (a corporation keeps books, its year follows the service).
TURN_FORMS = ("private", "asset_partnership", "trading_partnership")
# positions a private payment is no case for: wages (their year follows the pay period, § 38a), capital income (the bank's
# certificate), donations and church tax (no period they belong to), taxes paid, and what counts for no tax at all
_TURN_SKIP = ("Anlage N", "Anlage KAP", "Sonderausgaben: Spenden", "Sonderausgaben: Kirchensteuer", "Gezahlte Steuern")
# paid afterwards for the time before (interest, fees, a VAT return: the month's, by the 10th of the next): due at the end of
# the period -- else paid in advance (rent, Hausgeld, insurance), due at its start
ARREARS_WORDS = ("zins", "interest", "entgelt", "gebühr", "gebuehr", "kontoführung", "kontofuehrung", "abschluss", "provision",
                 "bereitstellung", "umsatzsteuer", "vorsteuer", "ust-voranmeldung", "#kontor-zins")
RHYTHMS = ((26, 35), (85, 98), (175, 190), (355, 375))          # days between two payments: monthly, quarterly, half-yearly, yearly
_MONTHS = {"januar": 1, "jan": 1, "january": 1, "februar": 2, "feb": 2, "february": 2, "märz": 3, "maerz": 3, "mär": 3, "mrz": 3,
           "march": 3, "april": 4, "apr": 4, "mai": 5, "may": 5, "juni": 6, "jun": 6, "june": 6, "juli": 7, "jul": 7, "july": 7,
           "august": 8, "aug": 8, "september": 9, "sep": 9, "sept": 9, "oktober": 10, "okt": 10, "october": 10, "oct": 10,
           "november": 11, "nov": 11, "dezember": 12, "dez": 12, "december": 12, "dec": 12}
_MONTH_RE = re.compile(r"(?<![\w])(" + "|".join(sorted(_MONTHS, key=len, reverse=True)) + r")\.?(?:\s*/?\s*(20\d{2}|\d{2})(?!\d))?(?![\w])", re.I)
# (several months, also without a blank between: "11/2026,12/2026" -- but no month in "11/2026,50")
_NUM_RE = re.compile(r"(?:(?<![\d.,/-])|(?<=\d[/.]20\d\d,))(0?[1-9]|1[0-2])\s?[/.]\s?(20\d{2})(?!\d|[.,]\d(?!\d?[/.]\s?20\d\d))"
                     r"|(?:(?<![\d.,/-])|(?<=20\d\d[-/]\d\d,))(20\d{2})[-/](0[1-9]|1[0-2])(?![\d-])")
_QUARTER_RE = re.compile(r"(?<![\w])(?:q\s?([1-4])|([1-4])\s?\.?\s?quartal|quartal\s?([1-4])|([1-4])\s?\.?\s?quarter)(?:\s*/?\s*(20\d{2}))?(?![\w])", re.I)


def turn_side(d: date) -> str:
    """'dec' for 22.-31.12., 'jan' for 1.-10.01., else ''."""
    if d.month == 12 and d.day >= 22:
        return "dec"
    if d.month == 1 and d.day <= 10:
        return "jan"
    return ""


def _near_year(month: int, day: date) -> int:
    """The year of a month named without one: the one that brings it closest to the day it was paid."""
    return min((day.year - 1, day.year, day.year + 1), key=lambda y: abs((y * 12 + month) - (day.year * 12 + day.month)))


def period_refs(text: str, day: date) -> List[Tuple[int, int]]:
    """The months a payment's text names it for (year, month): "Miete Januar", "Jan 2027", "01/2027", "2027-01", "Q4 2026",
    "4. Quartal" -- a day of a date (31.12.2026) is no month named."""
    out: List[Tuple[int, int]] = []
    for m in _MONTH_RE.finditer(text or ""):
        mo = _MONTHS[m.group(1).lower()]
        y = m.group(2)
        out.append(((int(y) + 2000 if len(y) == 2 else int(y)) if y else _near_year(mo, day), mo))
    for m in _NUM_RE.finditer(text or ""):
        if m.group(1):
            out.append((int(m.group(2)), int(m.group(1))))
        else:
            out.append((int(m.group(3)), int(m.group(4))))
    for m in _QUARTER_RE.finditer(text or ""):
        q = int(next(g for g in m.groups()[:4] if g))
        y = int(m.group(5)) if m.group(5) else _near_year(3 * q, day)
        out.extend((y, mo) for mo in range(3 * q - 2, 3 * q + 1))
    return [r for r in out if abs((r[0] * 12 + r[1]) - (day.year * 12 + day.month)) <= 24]       # (a year far off: some other number)


def around(days: List[date], day: date) -> List[date]:
    """Of a series (its days in order, day among them) the other payments up to a year and some days before or after: all that
    recurring and turn_suggestion look at -- never the whole series for each payment of ten years."""
    out = days[bisect.bisect_left(days, day - timedelta(days=375)):bisect.bisect_right(days, day + timedelta(days=375))]
    out.remove(day)
    return out


def recurring(day: date, others: List[date], count: Optional[int] = None) -> bool:
    """Regularly recurring: another payment of the same series a month, a quarter, half a year or a year before or after -- and,
    for the short rhythms, at least two others (two one-off payments a month apart are no series). count: how many others there
    are in all, where others are only those around it."""
    gaps = [abs((o - day).days) for o in others]
    if any(355 <= g <= 375 or 175 <= g <= 190 for g in gaps):
        return True
    return (len(others) if count is None else count) >= 2 and any(lo <= g <= hi for g in gaps for lo, hi in RHYTHMS[:2])


def turn_suggestion(day: date, arrears: bool, others: List[date], refs: List[Tuple[int, int]], extended: bool = False) -> Optional[Tuple[int, str, str]]:
    """Kontor's proposal for a recurring payment at the turn of the year: (the year it belongs to, why, the month named) -- or
    None where it belongs to the year it was paid in (then it is no case). extended: a VAT return's payment with the permanent
    extension -- due by 10 January is November's (December's only by 10 February: no case)."""
    y, side = day.year, turn_side(day)
    if side == "dec":
        if refs:
            if all(r >= (y + 1, 1) for r in refs):            # paid for next year: a case only for January (due within the ten days)
                return (y + 1, "text", "%04d-01" % (y + 1)) if min(refs) == (y + 1, 1) else None
            if all(r <= (y, 12) for r in refs):
                return None
        if arrears:
            return None                                        # interest for December, paid in December
        early = any(o.year == y and o.month == 12 and o.day < 22 for o in others)
        jan = any(o.year == y + 1 and o.month == 1 and o.day <= 25 for o in others)
        if jan:
            return None                                        # January has its own payment: this one was December's (or an extra)
        return (y + 1, "double" if early else "advance", "")
    if side == "jan":
        if refs:
            if all(r <= (y - 1, 12) for r in refs):            # paid for last year: a case only when due at its end (interest)
                due = (y - 1, 11 if extended else 12)
                return (y - 1, "text", "%04d-%02d" % due) if arrears and max(refs) == due else None
            if all(r >= (y, 1) for r in refs):
                return None
        if not arrears:
            return None                                        # January's payment in advance, or December's paid late (due early in December)
        if any(o.year == y - 1 and o.month == 12 and o.day >= 22 for o in others):
            return None                                        # December's was paid in December: this one is January's
        return (y - 1, "arrears", "")
    return None


def _party(t: Tx) -> str:
    return (t.counter_iban or "").replace(" ", "").upper() or re.sub(r"[^0-9a-zäöüß]+", "", (t.name or "").lower())


def year_rules(st: dict) -> Dict[Tuple[str, str], bool]:
    """Your rules for a series at one turn of the year: (series, 'dec'|'jan') -> moved (True) or kept (False)."""
    out: Dict[Tuple[str, str], bool] = {}
    for r in st.get("year_rules") or []:
        if isinstance(r, dict) and isinstance(r.get("series"), str) and r.get("side") in ("dec", "jan") and isinstance(r.get("move"), bool):
            out[(r["series"], r["side"])] = r["move"]
    return out


def chosen_year(t: Tx, side: str, st: dict) -> Optional[int]:
    """The year you chose for one payment (tax.year_of) -- only the year it was paid in or the one next to it at that turn."""
    v = (st.get("year_of") or {}).get(str(t.id))
    y = t.booking_date.year
    return v if isinstance(v, int) and not isinstance(v, bool) and v in (y, y + 1 if side == "dec" else y - 1) else None


def object_name(im: dict) -> str:
    """What the overview calls a property: its category's last level, without one (its categories side by side, no branch) its own name."""
    return (norm_cat(str(im["category"])).split(" / ")[-1] if im.get("category") else "") or str(im.get("name") or "")


def _private_position(path: str, mapping: Dict[str, str], config: dict) -> str:
    """The tax position of a private category: yours, else by its name -- a name that says nothing by the position you chose for it
    in the cash flow (as if it were called that), else not assigned."""
    got = _position_for(path, mapping, called(path, config))
    if got != tr("tax_ohne_zuordnung"):
        return got
    pos, yours = position_of(path, config, {})
    return _position_for(POS[pos][1], {}) if yours and pos in POS else got


def tax_position(path: str, mapping: Dict[str, str], config: dict) -> str:
    """The tax position a private category counts in ("" where nothing says it)."""
    got = _private_position(path, mapping, config)
    return "" if got == tr("tax_ohne_zuordnung") else got


def _position_for(path: str, mapping: Dict[str, str], name: str = "") -> str:
    """name: what the category is called for Kontor (report.called), where not as it is now."""
    low = path.lower()
    for k, v in mapping.items():
        if k.startswith("_"):
            continue
        kl = norm_cat(k).lower()                         # "A\\B", "A / B" or "A › B" (as the page shows it)
        if low == kl or low.startswith(kl + " / ") or low.split(" / ")[0] == kl:
            return v
    low = name.lower() or low
    for hint, pos in POSITION_HINTS:
        if hint in low:
            return tr(GENERIC[pos]) if pos in GENERIC else pos       # the tax forms' names stay German
    return tr("tax_ohne_zuordnung")


RENTAL_ASIDE = ("buy", "deposit", "repayment", "partners")      # (report.property_part: no income or expense of letting it)
LETTING = ("private", "asset_partnership")                       # who has income from letting (§ 21 EStG) -- a business has a profit
# An early repayment charge (Vorfälligkeitsentschädigung) is what the bank takes for the money no longer lent: with the property
# still let after refinancing, interest on its debt (§ 9 Abs. 1 S. 3 Nr. 1 EStG); paid because the property is sold, a cost of the
# sale, no expense of letting it (BFH IX R 42/13). The bookings do not tell which: your choice for each (tax.penalty_of) -- "let"
# or "sold"; until you choose it counts nowhere. A business deducts it either way.
TAX_NOT_INTEREST = ("vorfälligkeit", "vorfaelligkeit")
PENALTY_CHOICES = ("let", "sold")
# what a partnership that only manages its assets books for itself and is no income of letting nor an expense of it (area_rental):
# interest it earns, money of its partners, investments and loans, transfers
AREA_NOT_RENTAL = ("capital_income", "partners", "saving", "repayment", "loan_interest", "transfer", "ignore")
# the owners' association (Wohnungseigentümergemeinschaft): what is paid to it each month -- and in it the contribution to its
# reserve, no expense when paid, only when the association spends it on upkeep (BFH IX R 19/24; the guide to Anlage V, lines 55 to
# 72): a category of its own never counts, a share of the monthly payment as you name it (tax.hoa)
HOA_WORDS = ("hausgeld", "wohngeld")
HOA_FIELDS = ("admin", "reserve", "used")


def reserve_category(rel: str) -> bool:
    """A category for the contributions to the reserve of the owners' association ("Erhaltungsrücklage") -- by the levels below
    the property's (folded). Not its interest."""
    return "ruecklage" in rel and "zins" not in rel


def reserve_interest(rel: str) -> bool:
    """A category for the interest that reserve earns ("Zinsen Instandhaltungsrücklage"), by the same levels: income from capital
    (§ 20 EStG; R 21.2 Abs. 2 EStR), never of letting. Other interest below a property (a tenant's default interest, a building society
    contract tied to it) is income of letting (§ 20 Abs. 8 EStG) and stays there."""
    return "ruecklage" in rel and "zins" in rel


def is_penalty(text: str) -> bool:
    low = text.lower()
    return any(w in low for w in TAX_NOT_INTEREST)


def penalty_choice(tx_id: object, st: dict) -> str:
    """What you chose for an early repayment charge ("" where you have not)."""
    v = st.get("penalty_of")
    v = v.get(str(tx_id)) if isinstance(v, dict) else None
    return v if v in PENALTY_CHOICES else ""


def hoa_of(config: dict, area: str, name: str, year: int) -> Dict[str, float]:
    """What you entered from the association's annual statement for an area's object and year (tax.hoa[area][object][year]: two
    areas may each have an object of that name): admin (of the monthly payments, not passed on to the tenants), reserve (of them,
    paid into the reserve), used (spent from the reserve on upkeep) -- 0 where nothing is set or it cannot be read."""
    v = (config.get("tax") or {}).get("hoa")
    v = v.get(str(area)) if isinstance(v, dict) else None
    v = v.get(name) if isinstance(v, dict) else None
    v = v.get(str(year)) if isinstance(v, dict) else None
    out = {}
    for k in HOA_FIELDS:
        x = v.get(k) if isinstance(v, dict) else None
        out[k] = round(float(x), 2) if isinstance(x, (int, float)) and not isinstance(x, bool) and 0 <= x <= 1e9 else 0.0
    return out


def _hoa_apply(objects: Dict[str, dict], names: List[str], paid: Dict[str, Dict[str, float]], h: Dict[str, float], used: Dict[str, Dict[str, float]]) -> None:
    """What the association's statement says (h: hoa_of) of the objects named, one after the other: the reserve off what was paid to
    it (paid: object -> kind -> amount), never more than that, what it spent as an expense of the first. used: gets each one's part."""
    if not names or not any(h.values()):
        return
    left, admin = h["reserve"], h["admin"]
    for i, name in enumerate(names):
        whole = max(round(-sum(paid[name].values()), 2), 0.0)
        mine = {"admin": 0.0, "reserve": round(min(left, whole), 2), "used": h["used"] if i == 0 else 0.0}
        rest = mine["reserve"]
        for label, v in paid[name].items():
            take = round(min(rest, max(-v, 0.0)), 2)
            objects[name]["kinds"][label] += take
            rest = round(rest - take, 2)
        mine["admin"] = round(min(admin, whole - mine["reserve"]), 2)
        left, admin = round(left - mine["reserve"], 2), round(admin - mine["admin"], 2)
        if mine["used"]:
            objects[name]["kinds"][tr("tax_ruecklage_verwendet")] -= mine["used"]
        used[name] = mine


@lru_cache(maxsize=8192)
def _partner_money(path: str) -> bool:
    """A partnership's money to or from its partners (withdrawals, deposits, their taxes): no case for the turn of the year."""
    low = path.lower()
    return any(w in low for w in ("entnahme", "einlage", "ausschütt", "ausschuett", "gesellschafter")) or \
        any(w in low.replace(" ", "") for w in PARTNER_TAXES)


def _penalties(rows: List[Tuple[Tx, str, str]], st: dict, rental: Callable[[str, float], Optional[Tuple[str, str, str]]],
               rental_rel: Callable[[str], Tuple[str, str]]) -> Tuple[List[Tuple[Tx, str, str]], List[dict]]:
    """The early repayment charges of one entity that lets property, each with your choice: (the rows without those of a loan's
    account that do not count -- one that does is the loan's interest --, the list for the page). One booked by a category of a
    property stays a row of its category: it counts or stands aside by your choice (build_tax)."""
    kept_rows: List[Tuple[Tx, str, str]] = []
    out: List[dict] = []
    for t, what, path in rows:
        if what != "penalty":
            r = rental(path, t.amount) if what == "cat" else None
            if not r or r[2] in RENTAL_ASIDE or not (is_penalty(rental_rel(path)[0]) or (r[2] == "interest" and is_penalty(t.text))):
                kept_rows.append((t, what, path))
                continue
        choice = penalty_choice(t.id, st)
        if what == "cat":
            kept_rows.append((t, what, path))
        elif choice == "let":
            kept_rows.append((t, "interest", path))
        out.append({"id": t.id, "date": t.booking_date.isoformat(), "name": t.name, "purpose": (t.purpose or "")[:200],
                    "category": path if what == "cat" else "", "loan": "" if what == "cat" else path, "amount": round(t.amount, 2), "choice": choice})
    out.sort(key=lambda r: (r["date"], r["id"]))
    return kept_rows, out


def _turn(kind: str, rows: List[Tuple[Tx, str, str]], st: dict, rules: Dict[Tuple[str, str], bool], private: Callable[[str], str], said: Callable[[str], str],
          rental: Callable[[str, float], Optional[Tuple[str, str, str]]], extended: bool = False) -> Tuple[Dict[int, int], List[dict]]:
    """The payments of one entity (extended: it has the VAT's permanent extension) at a turn of the year (22.12.-10.01.) that may belong to the other year: each with Kontor's
    proposal (always the other year), your choice (for it alone, or for its series as a rule) and the year it counts in. Returns (transaction id -> the
    year it counts in, where that is not the year it was paid in; the list for the page). A proposal alone moves nothing."""
    if kind not in TURN_FORMS:
        return {}, []
    series: Dict[str, List[date]] = defaultdict(list)
    keyed = []
    for t, what, path in rows:
        if what == "interest":
            key = "loan:" + t.account_uuid
        elif what == "cat":
            r = rental(path, t.amount)
            if r:
                if r[2] in RENTAL_ASIDE:
                    continue
            elif kind == "private":
                pos = private(path)
                if pos.startswith(_TURN_SKIP) or pos in _NO_TAX():
                    continue
            elif _partner_money(said(path)):
                continue
            key = "cat:%s|%s|%s" % (path, _party(t), "+" if t.amount > 0 else "-")
        else:
            continue
        series[key].append(t.booking_date)
        if turn_side(t.booking_date):
            keyed.append((t, key, what, path))
    for days in series.values():
        days.sort()
    moved: Dict[int, int] = {}
    out: List[dict] = []
    for t, key, what, path in keyed:
        day, side = t.booking_date, turn_side(t.booking_date)
        y = day.year
        other = y + 1 if side == "dec" else y - 1
        others = around(series[key], day)
        sug = None
        if recurring(day, others, len(series[key]) - 1):
            words = _RENT_ZINS.sub(r"\1e", (said(path) + " " + t.text).lower())      # ("Mietzins Januar" is rent, paid in advance)
            arrears = what == "interest" or any(w in words for w in ARREARS_WORDS)
            sug = turn_suggestion(day, arrears, others, period_refs(t.purpose + " " + t.booking_text, day),
                                  extended and what == "cat" and pays_vat(said(path), t.name, t.text))
        chosen = chosen_year(t, side, st)
        rule = rules.get((key, side))
        if sug is None and chosen is None and rule is None:
            continue
        year = chosen if chosen is not None else (other if rule else y) if rule is not None else None
        if year is not None and year != y:
            moved[t.id] = year
        out.append({"id": t.id, "date": day.isoformat(), "name": t.name, "purpose": (t.purpose or "")[:200],
                    "category": "" if what == "interest" else path, "loan": path if what == "interest" else "",
                    "amount": round(t.amount, 2), "side": side, "series": key,
                    # (the years follow from the day and the side: 22.-31.12. may count in the next, 1.-10.01. in the last -- no
                    # figures of their own, which the search filter would take for amounts of yours)
                    "proposed": sug is not None, "reason": sug[1] if sug else "", "period": sug[2] if sug else "",
                    "year": year, "by": "tx" if chosen is not None else "rule" if rule is not None else ""})
    out.sort(key=lambda r: (r["date"], r["id"]))
    return moved, out


def entity_rows(ledger: Ledger, leaves: list, roles: Dict[str, str], transfer_cat, cost_words: List[str],
                beside: Tuple[Dict[int, str], Set[int]] = ({}, frozenset())) -> Tuple[List[Tuple[Tx, str, str]], list]:
    """What each booked transaction of an area's accounts (leaves) is for the tax: ("interest", loan) on a loan or receivable
    account -- ("penalty", loan) for an early repayment charge there --, ("none", "") without a category, ("cat", "A / B / C") -- the rest (portfolios, value bookings, transfers) counts
    nowhere; and the accounts in another currency (their amounts are not added to euros: Kontor does not convert -- named, so the
    page says so). The tax evaluation's and the VAT return's (vat.py) one source."""
    aside, settled = beside
    leaf_ids = {a.uuid for a in leaves}
    names = row_names(leaves)                             # (two loans of one name: told apart by their path, as in the cash flow)
    own_ibans = {a.iban.replace(" ", "").upper() for a in leaves if a.iban}
    fx = [a for a in leaves if foreign_currency(a) and not a.portfolio and roles.get(a.uuid) not in ASSET_ROLES]
    fx_ids = {a.uuid for a in fx}
    rows: List[Tuple[Tx, str, str]] = []
    for t in ledger.txs:
        if not t.booked or t.account_uuid not in leaf_ids or t.account_uuid in fx_ids:
            continue
        acc = ledger.accounts[t.account_uuid]
        role = roles.get(acc.uuid)
        # Kontor's mark counts in the purpose only of a booking as Kontor makes them (the purpose of a payment is written by
        # whoever sends it: "Miete April #kontor-gk-1" stays rent); the comment is yours and Kontor's alone
        marked = t.purpose if kontor_made(t) else ""       # (model.kontor_made: the one test, as in the cash flow)
        is_transfer = (t.counter_iban and t.counter_iban in own_ibans) or \
                      (bool(t.category_path) and transfer_cat(t.category_path)) or \
                      any(tag.startswith(MARK + "tx-") for tag in marks_in(marked + " " + t.comment)) or \
                      any(tag.startswith((MARK + "wert-", MARK + "gk-", MARK + "gb-")) for tag in own_marks(t))
        if acc.portfolio or t.id in settled:
            continue
        path = t.category_path.replace("\\", " / ")
        if role in ("liabilities", "receivables"):
            if is_penalty(t.text):
                rows.append((t, "penalty", names[acc.uuid]))
            elif aside.get(t.id) == "cat":               # (paid for you by somebody else: its category says what)
                rows.append((t, "cat", path))
            elif _is_cost(t, cost_words) or t.id in aside:
                rows.append((t, "interest", names[acc.uuid]))
            continue
        if role in ASSET_ROLES and aside.get(t.id) == "cat":
            rows.append((t, "cat", path))
            continue
        if role in ASSET_ROLES:
            continue          # Wertbuchungen sind keine Einkuenfte
        if is_transfer:
            continue
        rows.append((t, "cat", path) if path else (t, "none", ""))
    return rows, fx


def _assigned(im: dict) -> dict:
    """The bookings of a property you assigned in its register (depreciation.tx: a booking's id -> what it is)."""
    dep = im.get("depreciation")
    tx = dep.get("tx") if isinstance(dep, dict) else None
    return tx if isinstance(tx, dict) else {}


REGISTERS = kept.Results(400)                          # the properties' registers (depreciation.build), by all that goes into them


def _mixed(path: str, im: dict) -> bool:
    """A category of a property for all that is put into it (report.purchase_mixed), read below its branch."""
    b = property_branch(path, [norm_cat(str(im["category"]))]) if im.get("category") else ""
    if b:
        return purchase_mixed(path, b)
    parts = path.split(" / ")                            # ("Vermietung / ‹Objekt› / ‹Art›", or a further category of its own)
    return purchase_mixed(" / ".join(parts[2:]) if len(parts) >= 3 else path, True)


def _into(ledger: Ledger, config: dict, area: dict, roles: Dict[str, str], props: List[dict], prop_of: Callable[[str], Optional[int]],
          paths: Dict[str, Tuple[int, str, str]], there: Set[int], settled: Set[int], rental_rel: Callable) -> dict:
    """What was paid for the properties of an area by way of the account that holds their worth (report.asset_payments): booked there
    as the other side of a payment that says no more than "transfer" (or nothing), or paid by a loan directly to the seller. The
    register had none of it -- the building was written off from a part of its price. An account nobody chose for a property counts by
    the category of the payment, or of the booking there (as on the property's page: investments.account, "its"). there: the bookings
    entity_rows read in a property's branch; one it left out as a transfer (it names the IBAN of the property's account) counts in its own category here. settled: those that only give somebody his money back. {"rows": booking -> (payment, "cat", its
    path)}, each under a path of its own below the property's branch (paths gets it: "… / → ‹account›"); "first": the bookings the
    account began with (every payment, also one with a category of the branch); "ask": payments into an account several properties
    share that name none of them. Not what is no payment for it: into the association's reserve, a deposit; moved there from an
    account for down payments that was paid under the property's category, or is the property's too (it counted when it was paid)."""
    out: dict = {"rows": {}, "first": set(), "ask": set()}
    said = reader(config)
    bid = str(area["id"])
    at: Dict[str, List[int]] = defaultdict(list)         # account -> the property (or several) whose worth it holds
    main: Set[str] = set()                               # ... as its own account, not a further one
    aside = lambda s: reserve_category(fold_text(s)) or deposit_category(s)
    for i, im in enumerate(props):
        if str(im.get("area") or "") not in ("", bid):
            continue
        for ref in [im.get("property_account")] + [x for x in im.get("accounts") or [] if isinstance(x, str)]:
            try:
                u = ledger.resolve(str(ref)).uuid if ref else None
            except KeyError:
                u = None
            if u and roles.get(u) in ASSET_ROLES:
                if ref == im.get("property_account"):
                    main.add(u)
                elif aside(ledger.accounts[u].name):
                    continue
                if i not in at[u]:
                    at[u].append(i)
    if not any(str(im.get("area") or "") in ("", bid) for im in props):
        return out
    taken: Set[str] = set()                              # (the accounts of what else you hold: none of them a property's)
    for x in config.get("investments") or []:
        for ref in ([x.get("account")] + [r for r in x.get("accounts") or [] if isinstance(r, str)]) if isinstance(x, dict) else []:
            try:
                taken.add(ledger.resolve(str(ref)).uuid if ref else "")
            except KeyError:
                pass
    said_for = lambda t: prop_of(norm_cat(t.category_path)) if t.category_path else None
    all_paid = asset_payments(ledger, config, area, roles)
    paid_on = {(v, i): sum(-t.amount for t, _, _ in lst if said_for(t) == i) for v, lst in all_paid.items() for i in {said_for(t) for t, _, _ in lst} - {None}}
    kinds = lambda t, o: {rental_rel(norm_cat(b.category_path))[1] for b in (t, o) if b is not None and b.category_path}
    bought = {(v, i) for v, lst in all_paid.items() for t, o, _ in lst if t.amount < 0 and kinds(t, o) - {"", "sale", "sale_costs"}
              for i in (said_for(b) for b in (t, o) if b is not None)}         # (the accounts the property's own price went into)
    for u, lst in all_paid.items():
        if u not in at and (u in taken or roles.get(u) not in ASSET_ROLES):          # ("other": a partner's account, mostly)
            continue
        name = ledger.accounts[u].name
        for t, o, began in lst:
            if u in at:
                i = at[u][0]
            else:
                if {t.id, o.id if o is not None else t.id} & (there | settled):
                    continue                             # (read in its branch already: what somebody else paid for you, too)
                whose = {said_for(b) for b in (t, o) if b is not None and b.category_path and rental_rel(norm_cat(b.category_path))[1]} - {None}          # (its purchase: a cost goes through a partner's account, too)
                here = {b.account_uuid for b in (t, o) if b is not None} - {u}
                if kinds(t, o) & {"sale", "sale_costs"} or any((v, i) in bought for v in here for i in whose):
                    continue                             # (out of the property: sold, or moved on from the account it was paid into -- no price)
                if len(whose) != 1 or str(props[min(whose)].get("area") or "") not in ("", bid):
                    continue
                i = min(whose)
            if len(at.get(u, ())) > 1:                           # (whose? the one its category, or its text, names)
                text = fold_text(" ".join(x for b in (t, o) if b is not None for x in (b.name, b.purpose, b.category_path) if x))
                named = list(dict.fromkeys(x for x in (said_for(b) for b in (t, o) if b is not None) if x in at[u])) or \
                    [x for x in at[u] if props[x].get("name") and fold_text(str(props[x]["name"])) in text]
                if len(named) == 1:
                    i = named[0]
                else:
                    out["ask"].add(t.id)
            im = props[i]
            top = norm_cat(str(im["category"])) if im.get("category") else str(im.get("name") or "")
            if o is not None and roles.get(t.account_uuid) in ASSET_ROLES and roles.get(o.account_uuid) in ASSET_LIKE:
                v = o.account_uuid
                if i in at.get(v, ()) or paid_on.get((v, i), 0.0) >= -t.amount - 0.005:
                    continue
            words = " ".join(x for b in (t, o) if b is not None for x in (b.name, b.purpose) if x)
            if aside(words) and not depreciation.said(fold_text(words)):
                continue
            if began and u in main:
                out["first"].add(t.id)
            if t.category_path and prop_of(norm_cat(t.category_path)) is not None:
                if o is None or roles.get(t.account_uuid) == "cash":
                    own_path = norm_cat(t.category_path)
                    if t.id in there or t.id in settled or aside(said(own_path)):
                        continue                         # (it stands in a property's branch: read there)
                    if rental_rel(own_path)[1] or _mixed(said(own_path), im):
                        out["rows"][t.id] = (t, "cat", own_path)
                        continue
            path = "%s / → %s" % (top, name)
            paths[path] = (i, top.split(" / ")[-1], "→ " + name)
            if o is not None:                            # (what either booking says)
                own = [said(norm_cat(x.category_path)).split(" / ")[-1] for x in (t, o)]
                own = [c for c in own if purchase_kind(c, True) and not purchase_mixed(c, True)]
                t = replace(t, name=t.name or o.name, purpose=" · ".join(dict.fromkeys(x for x in (t.purpose, o.purpose, *own) if x)))
            out["rows"][t.id] = (t, "cat", path)
    return out


def _registers(work: list, years: List[int], config: dict, st: dict, prop_of: Callable, rental: Callable, rental_rel: Callable,
               vat_mod, charges: Optional[Dict[int, List[dict]]] = None, first: Iterable[int] = (), ask: Iterable[int] = (), roles: Optional[Dict[str, str]] = None) -> Dict[int, dict]:
    """The registers (depreciation.build) of the properties, each once over the areas given (work: build_tax's): its bookings in
    the area it names (in any, where it names none), found by the branch they are booked in (prop_of: its own category, its further
    ones, else "Vermietung / ‹Objekt›"). Property (its index in real_estate) -> {im, name (its object as rental() names it), reg,
    owner (the area whose tax counts its AfA: its own; where it names none, the one that paid its price, else the first with a
    booking of it), counted}. counted: it has a booking there or what you entered (an asset, the transfer) -- one only planned (its
    calculation alone) is shown on its page, never in the tax. Its rows: the costs in its categories and what is part of buying it
    (a refund too), each with what its words say, the VAT in it (where the area files a VAT return the payment's own (tax.vat_of),
    else its category's rate -- then the input tax comes back --, else Kontor's proposal) and the text of its booking. charges:
    given, it gets each property's bookings of its rent and costs (either way, not its purchase or loan) for its service charge
    statements (service_charges.py). first: the payments a property's account began with (report.asset_payments); ask: those that may be another property's (_into); roles: what
    the accounts are (a booking in one that is no money stands beside the bank: depreciation.moved_on)."""
    props = [im for im in config.get("real_estate") or [] if isinstance(im, dict)]
    chosen, said = vat_mod.rates(config), reader(config)
    rows: Dict[int, List[dict]] = defaultdict(list)
    seen: Dict[int, List[str]] = defaultdict(list)          # the areas with a booking of it (any: rent too)
    named: Dict[int, str] = {}
    kind_of = {str(e["id"]): e["kind"] for e, _, _, _ in work}
    beside = lambda u: "" if (roles or {}).get(u, "cash") == "cash" else "asset" if roles[u] in ASSET_LIKE else "other"
    for e, _, by_year, _ in work:
        vat_on = vat_mod.settings(config, e["id"]) is not None
        for y, lst in by_year.items():
            for t, what, path in lst:
                if what != "cat":
                    continue
                i = prop_of(path)
                r = rental(path, t.amount) if i is not None else None
                if r is None:
                    continue
                im = props[i]
                if str(im.get("area") or "") not in ("", str(e["id"])):
                    continue
                if str(e["id"]) not in seen[i]:
                    seen[i].append(str(e["id"]))
                named.setdefault(i, r[0])
                if r[2] not in ("buy", ""):
                    continue
                rel, pk = rental_rel(path)
                into = pk == "into"                    # (put into its account: no category of its own says what for)
                if not into and _mixed(said(path), im):
                    pk = "mixed"
                if reserve_category(rel) and str(t.id) not in _assigned(im):
                    continue                           # (paid into the association's reserve: no expense yet, no upkeep)
                if e["kind"] in LETTING and r[2] == "" and reserve_interest(rel):
                    continue                           # (what the reserve earns: no upkeep paid back)
                text = " · ".join(x for x in (t.name, t.purpose) if x)
                if vat_on:                             # (a payment's own VAT, chosen in its side panel, before its category's)
                    mark = vat_mod.mark_of(st.get("vat_of") or {}, t)
                    rate = (mark.split(":")[1] if ":" in mark else "none") if mark in vat_mod.CHOICES else "none" if into else vat_mod.choice_for(t, path, chosen, False)[1]
                    deduct = rate in ("19", "7")
                else:
                    rate, deduct = "none" if into else vat_mod.not_in(t, vat_mod.proposed_rate(*chosen.read(path))), False
                if charges is not None and r[2] == "":
                    charges[i].append({"id": t.id, "date": t.booking_date.isoformat(), "amount": t.amount, "path": path, "rel": rel,
                                       "text_shown": text[:160], "rate": int(rate) if rate in ("19", "7") else 0, "area": str(e["id"])})
                if r[2] == "" and t.amount >= 0:
                    # money in, in a category of its rent or costs: its rent -- but a refund of an asset or of upkeep (or one you
                    # assigned) is the register's
                    mine = str(t.id) in _assigned(im)
                    if not mine and depreciation.default_kind(rel, pk, fold_text(text))[0] not in ("inventory", "repair", "building"):
                        continue
                rows[i].append({"id": t.id, "date": t.booking_date.isoformat(), "amount": t.amount, "path": path, "rel": rel, "purchase": pk,
                                "text": fold_text(text), "text_shown": text[:160], "name": t.name, "rate": int(rate) if rate in ("19", "7") else 0,
                                "deduct": deduct, "area": str(e["id"]), "first": t.id in first, "ask": t.id in ask, "beside": beside(t.account_uuid)})
    out: Dict[int, dict] = {}
    for i, im in enumerate(props):
        area = str(im.get("area") or "")
        if area and area not in kind_of:
            continue                                   # (its area is not among those asked for)
        dep = im.get("depreciation") if isinstance(im.get("depreciation"), dict) else {}
        if area:
            owner = area
        else:
            paid = [r["area"] for r in sorted(rows.get(i, []), key=lambda r: (r["date"], r["id"])) if r["purchase"] in ("price",) + depreciation.OPEN and r["amount"] < 0]
            owner = paid[0] if paid else (seen[i][0] if seen.get(i) else None)
        counted = bool(seen.get(i)) or (bool(dep.get("items") or dep.get("from")) and owner is not None)
        calc = next((k for k in im.get("calcs") or [] if isinstance(k, dict) and k.get("active")), None)
        business = owner is not None and kind_of.get(owner) not in ("private", "asset_partnership")
        given = [dep, depreciation.calc_facts((calc or {}).get("inputs")), rows.get(i, []), list(years), business]
        reg = REGISTERS.get(given, lambda: depreciation.build(*given))          # (a new booking: only its own property's anew)
        if not reg["own"]:
            continue
        if not counted:
            reg["hints"].append({"kind": "plan_only", "level": "info"})
        elif not area and len(seen.get(i) or []) > 1:
            reg["hints"].append({"kind": "areas", "level": "warn"})
        reg["open"] = sum(1 for h in reg["hints"] if h["level"] == "warn")
        reg["counted"], reg["owner"] = counted, owner
        nm = named.get(i) or object_name(im)
        out[i] = {"im": im, "name": nm, "reg": reg, "owner": owner, "counted": counted}
    return out


def area_rows(ledger: Ledger, config: dict, area: dict, roles: Dict[str, str]) -> Tuple[List[Tuple[Tx, str, str]], list]:
    """entity_rows of one area (bereiche_for), as build_tax reads them, and its accounts in another currency -- for the VAT
    return (vat.py)."""
    from report import transfer_check
    kf = config.get("cashflow", {}) or {}
    cost_words = [w.lower() for w in (kf.get("costs_texts") or COST_WORDS)]
    leaves = [a for a in area["leaves"] if roles.get(a.uuid) not in ("ignore", "contingent")]
    rows, fx = entity_rows(ledger, leaves, roles, transfer_check(config), cost_words, beside_the_bank(ledger, config, area, roles))
    return [(t, "interest" if what == "penalty" else what, path) for t, what, path in rows], fx      # (neither bears VAT)


def build_tax(ledger: Ledger, config: dict, today: date, bereiche: Optional[List[dict]] = None, roles: Optional[Dict[str, str]] = None,
              immo_afa: Optional[Dict[str, Dict[str, float]]] = None, collect: Optional[dict] = None,
              registers: Optional[dict] = None, charges: Optional[dict] = None, forms: Optional[dict] = None) -> dict:
    """immo_afa: Objektname -> {Jahr: AfA} aus den Immobilienkalkulationen (gilt, wenn tax.depreciation nichts vorgibt und die
    Immobilie kein Anlagenverzeichnis hat). registers: given, it gets property id -> its register as depreciation.build made it
    (the page of a property and the package read it; the dataset only a summary). charges: given, it gets property id -> the
    bookings of its rent and costs with their VAT rate (its service charge statements, service_charges.py).
    collect: given, it gets (area id, tax year) -> every payment of that year as (tx, what, path, position, counts) -- what:
    "cat", "interest" or "none"; position: its position as in "positions" (cat only); counts: in tx_ids (the package for the
    tax advisor reads them, the page never: the dataset stays as it is).
    forms: given, it gets (area id, tax year) -> {object: what its result is made of} for the lines of its form (rental_form.py):
    "props" (the ids of its properties), "parts" ([(tx, path, rel, what, amount, whether its category brings money in over all
    years)] -- what: "cat", "vat", "interest", of a booking with a register "expense", "repair", "now", "asset_vat"), "spread"
    (§ 82b: [{origin, amount, total}]), "afa" ({building, inventory, gwg}), "interest" (loan -> amount), "hoa" (tax.hoa as it
    counts), "result"."""
    if bereiche is None:
        from core import bereiche_for
        bereiche = bereiche_for(ledger, config)
    immo_afa = immo_afa or {}
    st = config.get("tax", {}) or {}
    kf = config.get("cashflow", {}) or {}
    verm = (st.get("rental_category") or "Vermietung").lower()
    # a property's categories: its branch as linked on its page (named by its own last level, as its calculation's AfA and the
    # loans you assign to it), only the levels below it saying what each payment was for -- the same reading as the cash flow
    # (report.property_part); without a linked branch, the rental category's: "Vermietung / ‹Objekt› / ‹Art›"
    branches = {norm_cat(str(im.get("category"))): norm_cat(str(im.get("category"))).split(" / ")[-1]
                for im in config.get("real_estate") or [] if isinstance(im, dict) and im.get("category")}
    # ... and the further categories you named for it on its page (its VAT kept for the whole area, say): read by their own
    # names, as they name no building
    further: Dict[str, str] = {}
    for im in config.get("real_estate") or []:
        if isinstance(im, dict) and object_name(im):
            for c in im.get("categories") or []:
                if isinstance(c, str) and norm_cat(c) and norm_cat(c) not in further:
                    further[norm_cat(c)] = object_name(im)

    said = reader(config)                                # (a category as it is to be read: what you chose it is for, else its name)

    # what went into a property's account without a category of its branch (_into): the path it stands under -> the property (its
    # index in real_estate, its object, the account)
    into_path: Dict[str, Tuple[int, str, str]] = {}

    # (each category once: rental, prop_of and rental_rel are asked for every booking of every area)
    @cache
    def levels_let(path: str) -> List[str]:
        """The levels of a category in the rental category -- where it lies, or lay before it was moved in MoneyMoney; [] in none."""
        return next((x for x in (path.split(" / "), called(path, config, "").split(" / ")) if x[0].lower() == verm), [])

    @cache
    def same_named() -> Dict[Tuple[str, str], List[str]]:
        """(object, a kind's name) -> the categories booked that are called so: more than one where a tree has the same folders below
        every property ("Einnahmen / Zinsen" beside "Ausgaben / Zinsen")."""
        out: Dict[Tuple[str, str], List[str]] = defaultdict(list)
        for p in sorted({norm_cat(t.category_path) for t in ledger.txs if t.category_path}):
            r = _rental_of(p, True)                      # (its object and name: the same whichever way its money went)
            if r:
                out[(r[0], r[1])].append(p)
        return out

    def rental_of(path: str, income: bool) -> Optional[Tuple[str, str, str]]:
        """... each kind named by its category's last level -- by as many levels as tell it apart where another category of the
        object is called the same: under one name the two were one sum, and what one brought was taken off what the other cost."""
        r = _rental_of(path, income)
        same = same_named().get((r[0], r[1]), ()) if r and path not in into_path else ()
        if len(same) > 1:
            parts = path.split(" / ")
            for k in range(2, len(parts) + 1):
                if sum(1 for q in same if q.split(" / ")[-k:] == parts[-k:]) == 1:
                    return r[0], " \u203a ".join(parts[-k:]), r[2]
        return r

    def _rental_of(path: str, income: bool) -> Optional[Tuple[str, str, str]]:
        if path in into_path:
            return into_path[path][1], into_path[path][2], "buy"
        b = property_branch(path, branches)
        if b:
            return branches[b], path.split(" / ")[-1], property_part(said(path), b, income)
        b = property_branch(path, further)
        if b:
            return further[b], path.split(" / ")[-1], property_part(said(path), True, income)
        parts = levels_let(path)
        if not parts:
            return None
        return (parts[1] if len(parts) >= 3 else "(allgemein)", parts[-1] if len(parts) >= 2 else tr("tax_ohne_art"),
                property_part(said(path), True, income) if len(parts) >= 2 else "")

    def rental(path: str, amount: float) -> Optional[Tuple[str, str, str]]:
        """(object, kind, part) of a category of a property you let (report.property_part), else None."""
        return rental_of(path, amount > 0)

    @cache
    def rental_rel(path: str) -> Tuple[str, str]:
        """(the levels below a property's category that say what a payment was for, folded; report.purchase_kind of it) -- the
        same reading as rental()."""
        if path in into_path:
            return "", "into"
        b = property_branch(path, branches)
        if b:
            return fold_text(below(said(path), b) or ""), purchase_kind(said(path), b)
        if property_branch(path, further) or said(path) != path:
            return fold_text(said(path)), purchase_kind(said(path), True)
        parts = levels_let(path) or path.split(" / ")         # ("Vermietung / Hausgeld": no object named, the second level is the kind)
        return fold_text(" / ".join(parts[2:] if len(parts) >= 3 else parts[1:])), purchase_kind(path, True)

    # the property a booking is of (its index in real_estate, for its register): by the branch it is booked in -- its own category,
    # its further ones --, else in the rental category by the object's name (its category's last level, else its own name)
    props = [im for im in config.get("real_estate") or [] if isinstance(im, dict)]
    by_branch: Dict[str, int] = {}
    by_further: Dict[str, int] = {}
    by_name: Dict[str, int] = {}
    for i, im in enumerate(props):
        if im.get("category"):
            by_branch[norm_cat(str(im["category"]))] = i
        for c in im.get("categories") or [] if object_name(im) else ():
            if isinstance(c, str) and norm_cat(c):
                by_further.setdefault(norm_cat(c), i)
        for nm in (object_name(im), str(im.get("name") or "")):
            if nm:
                by_name.setdefault(nm, i)

    @cache
    def prop_of(path: str) -> Optional[int]:
        if path in into_path:
            return into_path[path][0]
        b = property_branch(path, by_branch)
        if b:
            return by_branch[b]
        b = property_branch(path, further)
        if b:
            return by_further.get(b)
        parts = path.split(" / ")
        return by_name.get(parts[1]) if parts[0].lower() == verm and len(parts) >= 3 else None

    def area_rental(path: str, amount: float, kind: str, area: str) -> Optional[Tuple[str, str, str]]:
        """What a partnership that only manages its assets books for itself as a whole, not below one property: it earns from
        letting alone, so with the option to tax the VAT received with the rent is income of letting and the VAT paid an
        expense of it, and tax advice, bank fees, its founding are expenses of letting -- of no single property ("(allgemein)").
        Not interest it earns (capital income), money of its partners (their own taxes too), investments, loans, transfers --
        by the category's position as the cash flow has it (your choice first), from its sum in the year."""
        if kind != "asset_partnership" or not path:
            return None
        pos = position_of(path, config, {path: amount}, True, kind, stakes=investment_branches(config, area))[0]
        if pos in AREA_NOT_RENTAL:
            return None
        return "(allgemein)", path.split(" / ")[-1], "vat" if pos == "vat" else ""
    from report import transfer_check
    transfer_cat = transfer_check(config)          # the same transfer categories as the cash flow (your positions first)
    cost_words = [w.lower() for w in (kf.get("costs_texts") or COST_WORDS)]
    afa_cfg = st.get("depreciation") or {}
    # (a calculation's AfA counts in the area of its property alone -- one of a partnership you paid a bill for from your own account
    # is not written off a second time)
    known, afa_area = {str(b["id"]) for b in config.get("areas") or [] if isinstance(b, dict) and b.get("id")}, {}
    for im in config.get("real_estate") or []:
        if isinstance(im, dict):
            nm = object_name(im)
            afa_area.setdefault(nm, set()).add(str(im.get("area") or ""))
    afa_area = {n: a for n, a in afa_area.items() if a <= known}      # (one without an area, or of one that is gone: in any)
    pos_map = st.get("positions") or {}

    @cache
    def private(path: str) -> str:
        return _private_position(path, pos_map, config)

    # Objekt-Zuordnung der Darlehen (Referenz -> Objektname)
    loan_obj: Dict[str, str] = {}
    for ref, obj in (st.get("property_loans") or {}).items():
        if ref.startswith("_"):
            continue
        try:
            loan_obj[ledger.resolve(ref).uuid] = str(obj)
        except KeyError:
            pass
    # ... where none is set there, the property whose loan it is on its page (one link for both: its account, its tax)
    for im in config.get("real_estate") or []:
        if not isinstance(im, dict) or not (im.get("category") or im.get("categories")):
            continue
        for ref in (im.get("loan_accounts") or {}).values():
            try:
                u = ledger.resolve(str(ref)).uuid if ref else None
            except KeyError:
                u = None
            if u and u not in loan_obj:
                loan_obj[u] = object_name(im)
    # entities = areas, of the legal form you set (Bereiche -> Rechtsform) -- never read from the name; a company whose form you
    # have not set is "company"
    ents: List[dict] = []
    for b in bereiche or []:
        art = area_form(b) or ("private" if b.get("kind") == "private" else "company")
        ents.append({"id": b["id"], "name": b["name"], "leaves": b["leaves"], "kind": art, "area": b,
                     "share": b.get("share") if b.get("share") not in (None, "", 0) else None,
                     "of": next((x for x in config.get("areas") or [] if isinstance(x, dict) and str(x.get("id")) == str(b["id"])), {}) if art in PARTNERSHIPS else {}})

    out = {"years": [], "entities": [], "rental_category": st.get("rental_category") or "Vermietung", "registers": {}}
    roles = roles if roles is not None else account_roles(ledger, config)
    rules = year_rules(st)
    all_years = {t.booking_date.year for t in ledger.txs if t.booked} | {today.year}
    first: Set[int] = set()                              # the payments a property's account began with: its price
    ask: Set[int] = set()                                # ... those that may be another property's
    import vat as vat_mod
    work = []
    for e in ents:
        leaves = [a for a in e["leaves"] if roles.get(a.uuid) not in ("ignore", "contingent")]
        e["marked"] = partners.marked(e["of"])
        ent = {"name": e["name"], "uuid": e["id"], "kind": e["kind"], "share": e["share"], "marked": e["marked"], "years": {}}
        beside = beside_the_bank(ledger, config, e["area"], roles)
        rows, fx = entity_rows(ledger, leaves, roles, transfer_cat, cost_words, beside)
        if fx:
            ent["not_converted"] = [{"account": a.name, "currency": (a.currency or "").upper()} for a in fx]
        # early repayment charges: booked in the loan's account, or by a category of a property
        letting = e["kind"] in LETTING
        rows, penalties = _penalties(rows, st, rental, rental_rel) if letting else ([(t, "interest" if w == "penalty" else w, p) for t, w, p in rows], [])
        if penalties:
            ent["penalties"] = penalties
        held = {x["id"]: x["choice"] for x in penalties}
        e["aside"] = {i for i, c in held.items() if c != "let"}
        # the turn of the year: the year each payment counts in, where you chose another than the one it was paid in (a charge
        # paid once recurs in no series)
        tax_year, turn = _turn(e["kind"], [r for r in rows if r[0].id not in held], st, rules, private, said, rental,
                               bool((vat_mod.settings(config, e["id"]) or {}).get("extension")))
        if e["kind"] in TURN_FORMS:
            ent["turn"] = turn
        by_year: Dict[int, List[Tuple[Tx, str, str]]] = defaultdict(list)
        taken = _into(ledger, config, e["area"], roles, props, prop_of, into_path, {t.id for t, w, p in rows if w == "cat" and prop_of(p) is not None}, set(beside[1]), rental_rel)
        for r in rows:
            if r[0].id not in taken["rows"]:
                by_year[tax_year.get(r[0].id, r[0].booking_date.year)].append(r)
        for r in taken["rows"].values():
            by_year[r[0].booking_date.year].append(r)
        first |= taken["first"]
        ask |= taken["ask"]
        all_years |= set(by_year)
        work.append((e, ent, by_year, leaves))
    years = list(range(min(all_years), max(all_years) + 1))      # (a year without any booking between them too: its AfA counts)
    out["years"] = years
    no_tax = _NO_TAX()                                   # privately: what counts nowhere in the tax
    # each property's register once, over all areas; its AfA (and upkeep spread) counts in the area that owns it
    rows_c: Optional[Dict[int, List[dict]]] = defaultdict(list) if charges is not None else None
    regs_all = _registers(work, years, config, st, prop_of, rental, rental_rel, vat_mod, rows_c, first, ask, roles)
    if charges is not None:                              # (property id -> the bookings of its rent and costs: service_charges.py)
        for i, lst in rows_c.items():
            charges[str(props[i].get("id"))] = lst
    tx_reg = {b["id"]: x for x in regs_all.values() for b in x["reg"]["bookings"]}
    for x in regs_all.values():
        if registers is not None:
            registers[str(x["im"].get("id"))] = x["reg"]
        out["registers"][str(x["im"].get("id"))] = depreciation.summary(x["reg"])
    for e, ent, by_year, leaves in work:
        own: Dict[str, List[dict]] = defaultdict(list)          # object -> its registers counted here (one name may be two)
        own_ids: Dict[str, List[str]] = defaultdict(list)
        for x in regs_all.values():
            if x["counted"] and x["owner"] == str(e["id"]):
                own[x["name"]].append(x["reg"])
                own_ids[x["name"]].append(str(x["im"].get("id")))
        whole: Dict[str, float] = defaultdict(float)             # each category over all years: brings it money in, or does it cost
        if forms is not None:
            for lst in by_year.values():
                for t, what, path in lst:
                    if what == "cat":
                        whole[path] += t.amount
        for y in years:
            cats: Dict[str, Dict[str, float]] = defaultdict(lambda: {"amount": 0.0, "count": 0})
            no_cat = {"amount": 0.0, "count": 0}
            objekte: Dict[str, dict] = {}
            schuldzinsen: Dict[str, float] = defaultdict(float)
            sp = partners.spans(e["of"], y) if e["of"] else []                 # (the year's partners -- more than one span: they changed in it)
            when: Dict[str, Dict[date, float]] = defaultdict(lambda: defaultdict(float))         # object -> what was booked on which day
            owed: Dict[str, Dict[date, float]] = defaultdict(lambda: defaultdict(float))         # ... the interest per loan
            counted: List[int] = []                          # the payments that count for the tax (their receipts: the tax page's)
            sums: Dict[str, float] = defaultdict(float)       # each category's sum in the year: where it counts (area_rental)
            aside_amt: Dict[str, float] = defaultdict(float)  # ... of a category, what is so (a booking may be split)
            capital: Set[str] = set()                         # the categories of interest a reserve earns (income from capital)
            made: Dict[str, List[tuple]] = defaultdict(list)  # object -> its parts for the form (forms)
            hoa_paid: Dict[str, Dict[str, float]] = defaultdict(lambda: defaultdict(float))      # object -> kind -> paid to the association
            for t, what, path in by_year.get(y, ()):
                if what == "cat":
                    sums[path] += t.amount
            for t, what, path in by_year.get(y, ()):
                if e["kind"] != "private" or what == "interest" or (what == "cat" and (path.split(" / ")[0].lower() == verm
                                                                                       or rental(path, t.amount) is not None       # (a property's own branch too)
                                                                                       or private(path) not in no_tax)):
                    counted.append(t.id)
                if what == "interest":
                    schuldzinsen[path] += t.amount
                    owed[path][t.booking_date] += t.amount
                    continue
                if what == "none":
                    no_cat["amount"] += t.amount; no_cat["count"] += 1
                    continue
                cats[path]["amount"] += t.amount; cats[path]["count"] += 1
                r = rental(path, t.amount)
                # (price, purchase costs and building work that raises its value are no income-related expenses: they are written
                # off -- AfA; its sale and what selling it cost are no income from letting it (a private sale: § 23 EStG); a
                # deposit is owed back; a loan's repayment and the partners' money are neither) -- shown as a position of their
                # own, in no sum of income or expenses. Its VAT counts (with the option to tax: the VAT received is income, the
                # VAT paid to the tax office an expense), as interest booked by category does.
                r = r or area_rental(path, sums[path], e["kind"], str(e["id"]))
                rec = tx_reg.get(t.id) if r else None
                split = rec["reg"]["tax_parts"].get(t.id) if rec else None
                rel = rental_rel(path)[0] if r and rental(path, t.amount) else fold_text(said(path))

                def took(label: str, kind: str, amt: float) -> None:
                    o = objekte.setdefault(r[0], {"kinds": defaultdict(float), "debt_interest": {}, "depreciation": 0.0})
                    o["kinds"][label] += amt
                    when[r[0]][t.booking_date] += amt
                    if any(w in rel for w in HOA_WORDS):
                        hoa_paid[r[0]][label] += amt
                    if forms is not None:
                        made[r[0]].append((t, path, rel, kind, amt, whole[path] > 0))
                if r and r[2] == "" and e["kind"] in LETTING and reserve_interest(rel):
                    capital.add(path)                  # (income of the year, but not of letting: a position of its own)
                elif split is not None:
                    # a booking of a property with a register: each of its parts where it counts -- an asset's (written off) and a
                    # sale's beside the income and expenses, upkeep spread over years there by its parts (§ 82b), the rest an
                    # expense of the year: under its category, a part split off a purchase as "sofort abziehbar", the VAT in an
                    # asset that comes back as input tax
                    deductible = rec["reg"]["deductible"].get(t.id)
                    for kind, amt, spread in split:
                        if kind in depreciation.ASIDE or spread:
                            aside_amt[path] += amt
                            continue
                        if kind == "vat":
                            took(tr("dep_tax_vorsteuer"), "asset_vat", amt)
                        else:
                            took(r[1] if deductible else tr("dep_tax_sofort") % r[1], "repair" if kind == "repair" else "expense" if deductible else "now", amt)
                elif r and (r[2] in RENTAL_ASIDE or (r[2] == "" and reserve_category(rel)) or t.id in e["aside"]):
                    aside_amt[path] += t.amount
                elif r:
                    took(r[1], r[2] or "cat", t.amount)
            aside = {p for p, v in aside_amt.items() if abs(v) >= 0.005 or abs(cats[p]["amount"] - v) < 0.005}
            # what the registers spread over years (§ 82b) and write off: in each year of theirs, if it has bookings or not
            for name, lst in own.items():
                for reg in lst:
                    ry = reg["years"].get(str(y)) or {}
                    if ry.get("spread") or ry.get("afa"):
                        o = objekte.setdefault(name, {"kinds": defaultdict(float), "debt_interest": {}, "depreciation": 0.0})
                        if ry.get("spread"):
                            o["kinds"][tr("dep_tax_82b")] -= ry["spread"]
            # Schuldzinsen den Objekten zuordnen
            obj_names = list(objekte.keys())
            loan_ids = {n: u for u, n in row_names(leaves).items()}
            for loan_name, amt in schuldzinsen.items():
                loan_uuid = loan_ids.get(loan_name)
                target = loan_obj.get(loan_uuid)
                if target is None and len(obj_names) == 1:
                    target = obj_names[0]
                if target is None:
                    target = tr("tax_darlehen_ohne_objekt")
                o = objekte.setdefault(target, {"kinds": defaultdict(float), "debt_interest": {}, "depreciation": 0.0})
                o["debt_interest"][loan_name] = round(amt, 2)
                for d, a in owed[loan_name].items():
                    when[target][d] += a
            # of what was paid to the owners' association: its reserve is no expense yet, what it spent from it is one (tax.hoa) --
            # with a single object what is booked for the whole area is its own too (as in its form: rental_form.merged)
            hoa_used: Dict[str, Dict[str, float]] = {}
            real = [n for n in objekte if n not in ("(allgemein)", tr("tax_darlehen_ohne_objekt"))]
            for n in real if len(real) != 1 else []:
                _hoa_apply(objekte, [n], hoa_paid, hoa_of(config, e["id"], n, y), hoa_used)
            if len(real) != 1:
                real = []
            _hoa_apply(objekte, real + [n for n in ("(allgemein)",) if n in objekte], hoa_paid,
                       hoa_of(config, e["id"], real[0] if real else "(allgemein)", y), hoa_used)
            # AfA (manuell) und Ergebnis je Objekt
            obj_out = {}
            for name, o in objekte.items():
                afa_val = 0.0
                afa_quelle = ""
                a = afa_cfg.get(name)
                if isinstance(a, dict) and a.get(str(y)) not in (None, ""):
                    try:
                        afa_val = float(a.get(str(y)) or 0.0); afa_quelle = "manual"
                    except (TypeError, ValueError):       # (no number: as if nothing was entered)
                        afa_val = 0.0
                elif a is not None and not isinstance(a, dict):
                    try:
                        afa_val = float(a); afa_quelle = "manual"
                    except (TypeError, ValueError):
                        afa_val = 0.0
                if not afa_quelle and name in own:
                    afa_val = round(sum(float((reg["years"].get(str(y)) or {}).get("afa") or 0.0) for reg in own[name]), 2); afa_quelle = "register"
                if not afa_quelle and name in immo_afa and str(y) in immo_afa[name] and str(e["id"]) in afa_area.get(name, (str(e["id"]),)):
                    afa_val = abs(float(immo_afa[name][str(y)])); afa_quelle = "calc"
                einnahmen = round(sum(v for v in o["kinds"].values() if v > 0), 2)
                werbung = round(sum(v for v in o["kinds"].values() if v < 0), 2)
                zinsen = round(sum(o["debt_interest"].values()), 2)
                ergebnis = round(einnahmen + werbung + zinsen - afa_val, 2)
                obj_out[name] = {"kinds": {k: round(v, 2) for k, v in sorted(o["kinds"].items())},
                                 "debt_interest": o["debt_interest"], "depreciation": afa_val, "depreciation_source": afa_quelle, "income_sum": einnahmen,
                                 "deductible_costs": werbung, "loan_interest": zinsen, "result": ergebnis,
                                 "share_result": part(ergebnis, e["share"]) if e["share"] else None}       # (a share: as everywhere, half a cent up)
                if sp:                             # a partnership: by its partners of the year (partners.py)
                    if afa_quelle == "register" and len(sp) > 1:
                        for reg in own.get(name, []):
                            for d, v in depreciation.at_once(reg, y).items():
                                when[name][d] -= v
                    owned = [x for reg in own.get(name, []) for x in depreciation.windows(reg, y)] if afa_val and len(sp) > 1 else []
                    if owned and afa_quelle != "register":          # (entered by hand: evenly, but only over the months there was something to write off)
                        owned = [(min(a for a, _, _ in owned), max(b for _, b, _ in owned), afa_val)]
                    cut = partners.split(ergebnis, sp, y, when[name], [(a, b, -v) for a, b, v in owned])
                    if len(sp) > 1:
                        obj_out[name]["split"] = cut
                    among = partners.others(e["of"], sp, obj_out[name])
                    if among:                      # (not as today: the property's account and its statement by year tax these)
                        obj_out[name]["among"] = among
                    if e["marked"]:                # (your share: the row that is you, as it was then -- none: you were no partner)
                        obj_out[name]["share_result"] = partners.yours(sp, cut)["amount"]
                if hoa_paid.get(name) or name in hoa_used:
                    obj_out[name]["hoa"] = hoa_used.get(name) or dict.fromkeys(HOA_FIELDS, 0.0)
                if forms is not None:
                    ry = [reg["years"].get(str(y)) or {} for reg in own.get(name, [])]
                    ids = list(dict.fromkeys(own_ids.get(name, []) + [str(props[i].get("id")) for i in (prop_of(m[1]) for m in made[name]) if i is not None]))
                    forms.setdefault((e["id"], y), {})[name] = {
                        "props": ids, "parts": made[name], "interest": dict(o["debt_interest"]), "hoa": hoa_used.get(name), "result": ergebnis, "split": obj_out[name].get("split"),
                        "spread": [{"origin": min(int(k) for k in sp["parts"]), "amount": sp["parts"][str(y)], "total": sp["cost"], "name": sp["name"]}
                                   for reg in own.get(name, []) for sp in reg["spread"] if str(y) in sp["parts"]],
                        "afa": {k: round(sum(float(r_.get(k) or 0.0) for r_ in ry), 2) for k in ("building", "inventory", "gwg")}
                        if afa_quelle == "register" else {"building": round(afa_val, 2), "inventory": 0.0, "gwg": 0.0}}
            # Positionen (privat) bzw. Kategorien
            positionen: Dict[str, dict] = defaultdict(lambda: {"amount": 0.0, "categories": []})
            for path, v in cats.items():
                rest = v["amount"] - aside_amt.get(path, 0.0)
                if path in aside:              # (its part that is no income or expense; the rest of a split one below)
                    pos = tr("tax_pos_anschaffung")
                    amt = aside_amt[path] if abs(rest) >= 0.005 else v["amount"]
                    positionen[pos]["amount"] += amt
                    positionen[pos]["categories"].append({"path": path, "amount": round(amt, 2), "count": v["count"]})
                    if abs(rest) < 0.005:
                        continue
                    v = {"amount": rest, "count": v["count"]}
                if path in capital:
                    pos = "Anlage KAP" if e["kind"] == "private" else "Anlage FE-KAP"
                elif rental(path, v["amount"]) or area_rental(path, v["amount"], e["kind"], str(e["id"])):
                    pos = "Anlage V (Vermietung)"
                else:
                    pos = private(path) if e["kind"] == "private" else said_level(path, e["name"])
                positionen[pos]["amount"] += v["amount"]
                positionen[pos]["categories"].append({"path": path, "amount": round(v["amount"], 2), "count": v["count"]})
            for pos in positionen.values():
                pos["amount"] = round(pos["amount"], 2)
                pos["categories"].sort(key=lambda c: -abs(c["amount"]))
            if collect is not None:
                # each payment in one group: the position where it counts -- of a category split (a register's parts), the
                # purchase only for a payment that is wholly aside
                anschaffung, cset = tr("tax_pos_anschaffung"), set(counted)
                rest_pos = {c["path"]: k for k, P in positionen.items() if k != anschaffung for c in P["categories"]}
                aside_pos = {c["path"] for c in (positionen[anschaffung]["categories"] if anschaffung in positionen else [])}

                def group_of(t: Tx, path: str) -> str:
                    if t.id in e["aside"]:
                        return anschaffung
                    rec = tx_reg.get(t.id)
                    split = rec["reg"]["tax_parts"].get(t.id) if rec else None
                    wholly = all(k in depreciation.ASIDE or sp for k, _, sp in split) if split is not None else path not in rest_pos
                    return anschaffung if path in aside_pos and wholly else rest_pos.get(path) or (anschaffung if path in aside_pos else "")
                collect[(e["id"], y)] = [(t, what, path, group_of(t, path) if what == "cat" else "", t.id in cset) for t, what, path in by_year.get(y, ())]
            # what falls to each partner of the income from letting (a loan alone: nothing let)
            lets = e["kind"] == "asset_partnership" and any(n != tr("tax_darlehen_ohne_objekt") for n in obj_out)
            ent["years"][str(y)] = {
                "partners": partners.of_objects(sp, obj_out.values()) if lets else [],
                **({"yours": {k: v for k, v in partners.yours(sp).items() if k in ("percent", "steps")}} if e["marked"] else {}),
                "categories": sorted([{"path": k, "amount": round(v["amount"], 2), "count": v["count"]} for k, v in cats.items()],
                                     key=lambda c: -abs(c["amount"])),
                "uncategorized_flag": {"amount": round(no_cat["amount"], 2), "count": no_cat["count"]},
                "tx_ids": sorted(counted),
                "properties_list": obj_out,
                "debt_interest": {k: round(v, 2) for k, v in schuldzinsen.items()},
                "positions": dict(sorted(positionen.items())),
                "sum_income": round(sum(v["amount"] - aside_amt.get(k, 0.0) for k, v in cats.items()
                                        if v["amount"] - aside_amt.get(k, 0.0) > 0.005), 2),
                "sum_expenses": round(sum(v["amount"] - aside_amt.get(k, 0.0) for k, v in cats.items()
                                          if v["amount"] - aside_amt.get(k, 0.0) < -0.005), 2),
            }
        out["entities"].append(ent)
    return out
