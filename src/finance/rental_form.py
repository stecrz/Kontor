"""The lines of the income tax form for letting property, per object and year: Anlage V (yours; up to 2024 also a partnership's,
with its Feststellungserklärung), from 2025 on Anlage FE-V-Objekt of a partnership. Each payment of the object (as the tax
overview counts it: tax.build_tax, forms) goes to one line of the form -- by your choice for its category, else by what Kontor
knows of it: its lease (rent, advances for utilities, VAT: split as agreed for the month), its register (upkeep, § 82b, AfA), its
service charge statement (costs passed on), its words. The lines add up to the tax overview's result to the cent; what is typed
into the form is in whole euros, rounded in your favour (as the guide to the return allows: income down, expenses up).
Pure data in, plain results out: no file, no network, no clock.

Config: tax.rental_rows {category path: row} -- your choice of a line for a category (else Kontor's proposal); tax.hoa: tax.py.
"""
from __future__ import annotations

import math
import re
from collections import defaultdict
from typing import Any, Callable, Dict, Iterable, List, Optional, Tuple

import leases
import service_charges
from model import cents, part
from report import fold_text
from tax import HOA_WORDS

GENERAL = "(allgemein)"                              # (tax.build_tax: an area's own costs of letting, of no single property)
ENTITIES = ("private", "asset_partnership")          # who declares letting property on this form -- a business has a profit

INCOME = ("rent_home", "rent_other", "rent_family", "advances", "settle", "family_advances", "family_settle", "arrears", "spaces",
          "vat_in", "vat_refund", "other_income")
COSTS = ("afa_building", "afa_assets", "interest", "finance", "annuity", "upkeep", "spread_now", "spread_4", "spread_3", "spread_2",
         "spread_1", "allocable", "admin", "vat_out", "other_costs")
# the lines in the order of the form: what goes in, its sum; what goes out (the whole of the upkeep to spread beside the year's
# share), its sum, the input tax in it; the surplus
ORDER = INCOME + ("sum_income",) + COSTS[:6] + ("spread_total",) + COSTS[6:] + ("sum_costs", "input_vat", "surplus")
NOTES = ("spread_total", "input_vat")                # named on the form, in no sum of it
SUMS = ("sum_income", "sum_costs", "surplus")
# the lines you can choose for a category: one that brings money in, one that costs
CHOICES = {"in": ("rent_home", "rent_other", "rent_family", "advances", "settle", "family_advances", "family_settle", "arrears",
                  "spaces", "vat_in", "vat_refund", "other_income"),
           "out": ("allocable", "admin", "upkeep", "interest", "finance", "annuity", "vat_out", "other_costs", "settle")}
RENT = ("rent_home", "rent_other", "rent_family", "spaces")

# the names as the form has them (it is German, whatever the page speaks); {0}: the year, {1}: the year the upkeep was paid in
NAMES = {
    "rent_home": "Mieteinnahmen für Wohnungen (ohne Umlagen, ohne Umsatzsteuer)",
    "rent_other": "Einnahmen für andere Räume (ohne Umlagen, ohne Umsatzsteuer)",
    "rent_family": "Einnahmen für an Angehörige vermietete Wohnungen (ohne Umlagen)",
    "advances": "Umlagen: laufende Neben- und Betriebskosten",
    "settle": "Umlagen: erhaltene Nachzahlungen, geleistete Erstattungen",
    "family_advances": "Angehörige: laufende Neben- und Betriebskosten",
    "family_settle": "Angehörige: erhaltene Nachzahlungen, geleistete Erstattungen",
    "arrears": "Mieten für frühere Jahre, verrechnete Mietkautionen",
    "spaces": "Garagen, Werbeflächen, Grund und Boden für Kioske usw.",
    "vat_in": "Vereinnahmte Umsatzsteuer",
    "vat_refund": "Vom Finanzamt erstattete Umsatzsteuer",
    "other_income": "Zuschüsse, Guthabenzinsen, sonstige Einnahmen",
    "sum_income": "Summe der Einnahmen",
    "afa_building": "Absetzung für Abnutzung für Gebäude",
    "afa_assets": "Absetzung für Abnutzung für andere Wirtschaftsgüter",
    "interest": "Schuldzinsen (ohne Tilgung)",
    "finance": "Geldbeschaffungskosten (z. B. Schätz-, Notar-, Grundbuchgebühren)",
    "annuity": "Renten, dauernde Lasten",
    "upkeep": "{0} voll abzuziehende Erhaltungsaufwendungen",
    "spread_total": "Zu verteilende Erhaltungsaufwendungen: Gesamtaufwand {0}",
    "spread_now": "Zu verteilende Erhaltungsaufwendungen: davon {0} abzuziehen",
    "spread_4": "Erhaltungsaufwendungen aus {1}", "spread_3": "Erhaltungsaufwendungen aus {1}",
    "spread_2": "Erhaltungsaufwendungen aus {1}", "spread_1": "Erhaltungsaufwendungen aus {1}",
    "allocable": "Umgelegte Kosten (z. B. Grundsteuer, Wasser, Müllabfuhr, Versicherung)",
    "admin": "Nicht umgelegte Kosten (z. B. Verwaltungskosten, Kontogebühren)",
    "vat_out": "An das Finanzamt gezahlte Umsatzsteuer",
    "other_costs": "Sonstige Kosten",
    "sum_costs": "Summe der Werbungskosten",
    "input_vat": "In den Werbungskosten enthaltene abziehbare Vorsteuer",
    "surplus": "Überschuss",
}


# -- the forms ---------------------------------------------------------------------------------------------------------------
def _v(shift: int) -> Dict[str, tuple]:
    """The lines of Anlage V: row -> (line or lines, number). Two lines: "direkt zugeordnet" (where the amount goes) and
    "Abzugsfähige Werbungskosten" (its result). shift: 1 from 2024 on (one more line for other assets' AfA) -- 0 in 2023."""
    s = shift
    return {"rent_home": ((15,), "01"), "rent_other": ((18,), "02"), "rent_family": ((19,), "03"), "advances": ((20,), "04"), "settle": ((21,), "11"),
            "family_advances": ((22,), "05"), "family_settle": ((23,), "12"), "arrears": ((25,), "06"), "spaces": ((26,), "07"),
            "vat_in": ((27,), "09"), "vat_refund": ((28,), "10"), "other_income": ((29, 31), "08"), "sum_income": ((32,), ""),
            "afa_building": ((33, 35), "30"), "afa_assets": ((42, 44 + s), "60"), "interest": ((45 + s, 47 + s), "33"),
            "finance": ((48 + s, 50 + s), "34"), "annuity": ((51 + s, 53 + s), "35"), "upkeep": ((54 + s,), "36"), "spread_total": ((56 + s,), "57"),
            "spread_now": ((57 + s, 59 + s), "38"), "spread_4": ((60 + s, 62 + s), "39"), "spread_3": ((63 + s, 65 + s), "40"),
            "spread_2": ((66 + s, 68 + s), "41"), "spread_1": ((69 + s, 71 + s), "42"), "allocable": ((72 + s, 74 + s), "52"),
            "admin": ((75 + s, 77 + s), "48"), "vat_out": ((78 + s,), "58"), "other_costs": ((79 + s, 81 + s), "49"), "sum_costs": ((82 + s,), ""),
            "input_vat": ((83 + s,), "59"), "surplus": ((84 + s,), "")}


# Anlage FE-V-Objekt (from 2025), as the form has them. The shares of earlier years' upkeep have no number of their own there, only
# their sum (line 71, 155)
_FE = {"rent_home": ((13,), "110"), "rent_other": ((16,), "111"), "rent_family": ((17,), "112"), "advances": ((18,), "113"), "settle": ((19,), "114"),
       "family_advances": ((20,), "115"), "family_settle": ((21,), "116"), "arrears": ((23,), "118"), "spaces": ((24,), "119"), "vat_in": ((25,), "120"),
       "vat_refund": ((26,), "121"), "other_income": ((27, 29), "122"), "sum_income": ((30,), ""), "afa_building": ((31, 33), "140"),
       "afa_assets": ((40, 43), "143"), "interest": ((44, 46), "144"), "finance": ((47, 49), "145"), "annuity": ((50, 52), "146"),
       "upkeep": ((53,), "147"), "spread_total": ((55,), "149"), "spread_now": ((56, 58), "150"), "spread_4": ((59, 61), ""), "spread_3": ((62, 64), ""),
       "spread_2": ((65, 67), ""), "spread_1": ((68, 70), ""), "allocable": ((72, 74), "156"), "admin": ((75, 77), "157"), "vat_out": ((78,), "158"),
       "other_costs": ((79, 81), "159"), "sum_costs": ((82,), ""), "input_vat": ((86,), "197"), "surplus": ((85,), "199")}
# what the guide of a later year does not name line by line (only the section, or not at all): taken over from the form of 2025
_FE_ASSUMED = ("upkeep", "spread_total", "spread_now", "spread_4", "spread_3", "spread_2", "spread_1", "input_vat", "surplus",
               "vat_refund", "sum_income", "finance", "annuity", "vat_out", "sum_costs")

# "v": Anlage V, checked line by line against the official blank form (formulare-bfinv.de, 034032 of 2023, 2024 and 2025); 2026
# against ELSTER's guide, which names the same lines as 2025. "fe": Anlage FE-V-Objekt, 2025 line by line against the official form;
# 2026 against ELSTER's guide to the Feststellungserklärung, which names no numbers and not every line ("assumed").
FORMS: Dict[str, Dict[int, dict]] = {
    "v": {2023: {"checked": True, "source": "Vordruck Anlage V 2023 (formulare-bfinv.de)", "lines": _v(0)},
          2024: {"checked": True, "source": "Vordruck Anlage V 2024 (formulare-bfinv.de)", "lines": _v(1)},
          2025: {"checked": True, "source": "Vordruck Anlage V 2025 (formulare-bfinv.de)", "lines": _v(1)},
          2026: {"checked": True, "source": "ELSTER, Anleitung zur Anlage V 2026 (help_est_ufa_10_2026)", "lines": _v(1)}},
    "fe": {2025: {"checked": True, "source": "Vordruck Anlage FE-V-Objekt 2025 (2025FEVObj001 bis 004, September 2025; fragdenstaat.de)", "lines": _FE},
           2026: {"checked": True, "source": "ELSTER, Anleitung zur Feststellungserklärung 2026 (help_fein_2026)",
                  "lines": {row: (n, "") for row, (n, kz) in _FE.items()}, "assumed": _FE_ASSUMED}},
}
# ELSTER's returns the form belongs to (opened in your browser by a link -- Kontor itself never connects to ELSTER)
ELSTER_URL = {"private": "https://www.elster.de/eportal/formulare-leistungen/alleformulare/est",
              "asset_partnership": "https://www.elster.de/eportal/formulare-leistungen/alleformulare/fein90"}
FORM_NAMES = {"v": "Anlage V", "fe": "Anlage FE-V-Objekt"}


def form(entity: str, year: int) -> dict:
    """The form of an entity (its legal form) and year: {"kind": "v" or "fe", "name", "year": the form's year, "checked": whether it
    is the year's own (else the nearest one Kontor knows, "ungeprüft"), "lines": {row: {"line": "33/35", "kz", "name", "checked": that
    line itself}}, "order", "url"}."""
    kind = "fe" if entity == "asset_partnership" and year >= 2025 else "v"
    known = FORMS[kind]
    own = year in known
    y = year if own else min(known, key=lambda k: (abs(k - year), k))
    f = known[y]
    ok = own and bool(f["checked"])
    lines = {}
    for row, (n, kz) in f["lines"].items():
        name = NAMES[row].replace("{0}", str(year)).replace("{1}", str(year - int(row[-1])) if row.startswith("spread_") and row[-1].isdigit() else "")
        lines[row] = {"line": "/".join(str(x) for x in n), "kz": kz, "name": name,
                      "checked": ok and row not in f.get("assumed", ())}
    return {"kind": kind, "name": FORM_NAMES[kind], "year": y, "checked": ok, "lines": lines, "order": sorted(ORDER, key=lambda r: f["lines"][r][0]), "url": ELSTER_URL[entity]}


# -- which line a category goes to --------------------------------------------------------------------------------------------
ADVANCE = re.compile(r"nebenkosten|betriebskosten|umlage|vorauszahl|heizkosten|\bnk\b|\bbk\b")
SETTLE = re.compile(r"(nebenkosten|betriebskosten|heizkosten|umlagen?|\bnk|\bbk)[ -]?(ab ?rechnung|erstattung|rueckerstattung|rueckzahlung|nachzahlung|nachforderung|guthaben)"
                    r"|(nachzahlung|nachforderung|guthaben|erstattung|abrechnung|saldo)( aus| der| zur| fuer)*( die| der)? (nebenkosten|betriebskosten|heizkosten|umlagen?|nk|bk)\b"
                    r"|mieterguthaben|guthaben mieter|erstattung(en)? (an )?mieter")
SPACES = re.compile(r"garage|stellplatz|stellplaetze|parkplatz|parkplaetze|carport|werbeflaeche|werbetafel|plakat|antenne|mobilfunk|funkmast|kiosk")
GRANT = re.compile(r"zuschuss|zuschuesse|foerder|guthabenzins|zinsen|versicherung|entschaedig|schadenersatz|einspeis|photovoltaik|sonstig")
OTHER_ROOMS = re.compile(r"gewerbe|buero|laden|praxis|lager|halle|gastro|restaurant|kanzlei")
HOME = re.compile(r"wohnung|wohnen|wohnraum")
FAMILY = re.compile(r"angehoerig")
# rent in a category's name ("Miete inkl. NK", "Kaltmiete"): the lease splits it, whatever else the name says; a place in it ("Garten-
# wohnung", "Wasserstraße 5") says nothing of what was paid
RENTED = re.compile(r"\b\w*(miete|mieten|mietzins|mieteinnahmen?|mietertrag|mietertraege|mietzahlung|mietzahlungen|mieteingang|mieteingaenge|mietvorauszahlung|mietvorauszahlungen"
                    r"|pacht|pachten|pachtzins)\b")
PLACE = re.compile(r"\b\w*(wohnung|wohnungen|appartement|apartment|strasse|str|gasse|allee|weg)\b|\bgartenhaus\b")
FINANCE = re.compile(r"geldbeschaff|bereitstellung|grundschuld|schaetz|wertgutachten|bearbeitungsgebuehr|finanzierungskost|finanzierungsneben|darlehensgebuehr|kreditgebuehr")
INTEREST = re.compile(r"schuldzins|darlehenszins|kreditzins|damnum|disagio|erbbauzins|\bzins")
ANNUITY = re.compile(r"leibrente|dauernde last|\brente")
ADMIN = re.compile(r"verwalt|kontofuehr|kontogebuehr|bankgebuehr|kontokosten|bankspesen|geldverkehr|porto|mietausfall")
REPAIR = re.compile(r"instandhalt|instandsetz|reparatur|renovier|sanier|erhaltung|handwerk|maler|schoenheitsrep")
UPKEEP = re.compile(REPAIR.pattern + "|wartung")
TAX_OFFICE = re.compile(r"umsatzsteuer|mehrwertsteuer|\bust\b|vorsteuer|finanzamt")


def chosen(path: str, mine: Any) -> str:
    """Your line for a category or for the nearest one above it ("" where you chose none)."""
    if not isinstance(mine, dict):
        return ""
    parts = path.split(" / ")
    for i in range(len(parts), 0, -1):
        v = mine.get(" / ".join(parts[:i]))
        if v in INCOME or v in COSTS:
            return v
    return ""


def proposed(rel: str, brings: bool, what: str = "cat", cat: Optional[dict] = None, home: bool = True) -> str:
    """Kontor's line for a category: by what its property's service charges say of it (cat: its setting there), else by the words
    of its levels below the property's (rel, folded), the last one that says something first. brings: it brings money in (over all
    years -- a refund makes a cost no income); what: its part as the tax counts it; home: a rent whose words do not say what is
    let is a home's."""
    if what == "vat" or (what == "cat" and TAX_OFFICE.search(rel) and "grundsteuer" not in rel):
        return "vat_refund" if brings else "vat_out"
    if what == "interest":
        return "finance" if FINANCE.search(rel) else "interest"
    kind = (cat or {}).get("kind")
    if kind and not brings:
        return kind if kind in ("admin", "upkeep") else "allocable"
    if SETTLE.search(rel.replace(" / ", " ")):
        return "settle"
    levels = rel.split(" / ")[::-1]
    if brings:
        for x in levels:
            if SPACES.search(x) and not HOME.search(x):
                return "spaces"
            if RENTED.search(x) or FAMILY.search(x):
                break
            if ADVANCE.search(x) or service_charges.guess(PLACE.sub(" ", x)) not in ("", "13", "15"):
                return "advances"
            if GRANT.search(x):
                return "other_income"
        if FAMILY.search(rel):
            return "rent_family"
        if any(SPACES.search(x) and not HOME.search(x) for x in levels):      # ("Garage / Miete")
            return "spaces"
        return "rent_other" if OTHER_ROOMS.search(rel) else "rent_home" if home or HOME.search(rel) else "rent_other"
    if what == "repair":
        return "upkeep"
    for i, x in enumerate(levels):
        row = _cost(x, cat is None)
        if row:                                              # ("Instandhaltung / Heizung" is upkeep, not heating)
            return "upkeep" if row == "allocable" and any(REPAIR.search(y) for y in levels[i + 1:]) else row
    return "other_costs"


def _cost(x: str, unset: bool) -> str:
    """The line a level of a cost's category names ("" where it says nothing). unset: its service charges do not say it is not passed on."""
    if FINANCE.search(x):
        return "finance"
    if INTEREST.search(x):
        return "interest"
    if ANNUITY.search(x):
        return "annuity"
    if unset and any(w in x for w in HOA_WORDS):
        return "allocable"
    if ADMIN.search(x):
        return "admin"
    if REPAIR.search(x):
        return "upkeep"
    if unset and (service_charges.guess(PLACE.sub(" ", x)) or ADVANCE.search(x)):
        return "allocable"
    return "upkeep" if UPKEEP.search(x) else ""


# -- a payment's parts --------------------------------------------------------------------------------------------------------
def split(amount: float, weights: List[Tuple[str, float]]) -> List[Tuple[str, float]]:
    """An amount by weights, to the cent: the first part takes the rest of the rounding."""
    total = sum(w for _, w in weights)
    if total <= 0:
        return [(weights[0][0], cents(amount))] if weights else []
    out = [(k, part(amount, w, total)) for k, w in weights[1:]]
    first = cents(amount - sum(v for _, v in out))
    return [(k, v) for k, v in [(weights[0][0], first)] + out if v]


def lease_row(lz: dict) -> str:
    """The line of a lease's rent: a home, a parking space alone, else other rooms."""
    kinds = {u["kind"] for u in lz.get("units") or []}
    return "spaces" if kinds == {"parking"} else "rent_home" if "housing" in kinds else "rent_other" if kinds else ""


def _month_of(t: Any, named: List[Tuple[int, int]]) -> str:
    """The month a rent is for: the one its text names first, else the one it was paid in (from the 20th on: the next)."""
    if named:
        return "%04d-%02d" % named[0]
    d = t.booking_date
    k = d.year * 12 + d.month - 1 + (1 if d.day >= 20 else 0)
    return leases.month_of(k)


class _Back:
    """A payment of rent that went back (a returned debit) as the one that came in: its amount turned round, for its lease (leases.pays)."""

    def __init__(self, t: Any) -> None:
        self.amount, self.booking_date = -t.amount, t.booking_date
        self.counter_iban, self.name = getattr(t, "counter_iban", ""), getattr(t, "name", "")


def rent_parts(t: Any, amount: float, row: str, lzs: List[dict], named: List[Tuple[int, int]], rate: Optional[int], separate: bool, own: bool,
               year: int) -> List[Tuple[str, float]]:
    """A payment of rent by the lines it goes to: the rent, the advances for utilities, the VAT -- as its lease has them for the
    month (exactly, where it pays the whole rent, or the rent or the advances alone; else in their proportion). row: the line of
    its category; own: you chose it (the lease's kind of rooms does not change it); separate: the advances have a category of
    their own; rate: the VAT in it as the VAT return reads it (None: the area files none -- the lease's). No lease of its payer:
    all of it rent (less its VAT). A rent for months of earlier years only goes to the line for those. A category for parking spaces
    holds their rent alone, whatever else its payer rents. Paid back (a returned debit): off the lines it came in on."""
    if amount < 0:
        back = _Back(t)
        return [(k, -v) for k, v in rent_parts(back, -amount, row, lzs, named, rate, separate, own, year)]
    who = [lz for lz in lzs if leases.pays(lz, t)]
    m = _month_of(t, named)
    rents = []
    for lz in who:
        k = max(leases.month_key(m), leases.month_key(lz["start"]))
        if lz["end"]:
            k = min(k, leases.month_key(lz["end"]))
        r = leases.rent_in(lz, leases.month_of(k))
        if r and r["gross"] > 0:
            rents.append((lz, r))
    late = bool(named) and all(y < year for y, _ in named)
    base = lambda lz: "arrears" if late else row if own else lease_row(lz) or row
    vat_of = lambda lz: lz["vat_rate"] if lz["vat"] == "taxable" else 0.0
    got: List[Tuple[str, float]] = []
    lease_rate = max((vat_of(lz) for lz, _ in rents), default=0.0)
    if row == "spaces" and any(lease_row(lz) != "spaces" for lz, _ in rents):
        rents = [(lz, r) for lz, r in rents if lease_row(lz) == "spaces"]
    exact = None
    for lz, r in rents:
        f, adv = 1 + vat_of(lz) / 100, r["utilities"] + r["heating"]
        rent = r["net"] + r["other"]
        for want in ("gross", "rent", "advances"):
            x = r["gross"] if want == "gross" else cents(rent * f) if want == "rent" else cents(adv * f)
            if x > 0 and abs(x - amount) < 0.005:
                exact = (lz, rent if want != "advances" else 0.0, adv if want != "rent" else 0.0)
                break
        if exact:
            break
    if exact:
        lz, rent, adv = exact
        got, lease_rate = [(base(lz), rent), ("advances", adv)], vat_of(lz)
    elif rents:
        for lz, r in rents:
            got.append((base(lz), r["net"] + r["other"]))
            if not separate:
                got.append(("advances", r["utilities"] + r["heating"]))
    else:
        got = [("arrears" if late else row, 1.0)]
    p = lease_rate if rate is None else float(rate)
    vat = cents(amount - amount / (1 + p / 100)) if p else 0.0
    out = split(cents(amount - vat), [g for g in got if g[1] > 0] or [(row, 1.0)])
    if row == "rent_family":
        out = [("family_advances" if k == "advances" else k, v) for k, v in out]
    return out + ([("vat_in", vat)] if vat else [])


# -- an object's lines ----------------------------------------------------------------------------------------------------------
def merged(objs: Dict[str, dict], loose: Iterable[str]) -> Tuple[Dict[str, List[dict]], List[str]]:
    """The objects of an area and year with what belongs to none of them: its own costs of letting, a loan without an object -- with
    one object they are its own, else a block of their own (still to be shared out among the objects). A loan alone: nothing let
    (as the tax page has it)."""
    if all(n in set(loose) for n in objs):
        return {}, []
    none = [n for n in objs if n == GENERAL or n in set(loose)]
    real = [n for n in objs if n not in none]
    if len(real) == 1:
        return {real[0]: [objs[real[0]]] + [objs[n] for n in none]}, []
    return dict([(n, [objs[n]]) for n in real] + [(n, [objs[n]]) for n in none]), none if real else []


def lines(got: List[dict], year: int, ctx: dict) -> dict:
    """The lines of one object: got: what its result is made of (tax.build_tax, forms); ctx: "mine" (tax.rental_rows), "cats" (its
    service charges' settings per category), "home" (what a rent is of where nothing says it), "leases" (normalized), "vat" (tx, path,
    brings -> the VAT rate in it as the VAT return reads it, None: the area files none), "refs" (tx -> the months its text names).
    Returns {"rows": {row: amount to the cent, costs positive}, "items": {row: [{label, amount, count, kind}]}, "categories":
    [{path, side, row, proposed, amount, count}], "result", "input_vat"}."""
    sums: Dict[str, float] = defaultdict(float)
    items: Dict[str, Dict[Tuple[str, str], List[float]]] = defaultdict(dict)
    cats: Dict[str, dict] = {}
    vat_in_costs = 0.0

    def put(row: str, amount: float, kind: str, label: str, n: int = 1) -> None:
        """amount: as it changes the result (money in: positive)."""
        if not amount:
            return
        sums[row] += amount
        it = items[row].setdefault((kind, label), [0.0, 0])
        it[0] += amount
        it[1] += n

    plans = []
    to_hoa: Dict[int, Dict[str, float]] = {}                 # what was paid to the owners' association, by the line it stands on
    for g in got:
        for t, path, rel, what, amount, brings in g["parts"]:
            own = "" if what in ("asset_vat", "now") else chosen(path, ctx["mine"])
            if what == "asset_vat":
                row = "other_costs"
            else:
                row = own or proposed(rel, brings, what if what in ("vat", "interest", "repair") else "cat", ctx["cats"].get(path), ctx["home"])
            plans.append((t, path, rel, what, amount, brings, row, bool(own)))
            if row in COSTS and any(w in rel for w in HOA_WORDS):
                by = to_hoa.setdefault(id(g), {})
                by[row] = by.get(row, 0.0) - amount
    separate = any(row == "advances" and amount > 0 for _, _, _, _, amount, _, row, _ in plans)
    for t, path, rel, what, amount, brings, row, own in plans:
        if what not in ("asset_vat", "now"):
            c = cats.setdefault(path, {"path": path, "side": "in" if brings else "out", "row": row, "own": own, "amount": 0.0, "count": 0,
                                       "suggested": proposed(rel, brings, what if what in ("vat", "interest", "repair") else "cat", ctx["cats"].get(path), ctx["home"])})
            c["amount"] += amount
            c["count"] += 1
        rate = ctx["vat"](t, path, brings)
        if row in RENT or (row in ("advances", "settle", "arrears", "family_advances", "family_settle") and rate and amount):
            named = ctx["refs"](t)
            text = fold_text("%s %s" % (t.purpose, t.booking_text))
            if row in RENT and not own and SETTLE.search(text):
                row = "settle"                               # (a statement's balance paid with the rent's category: its text names it)
            if row in RENT:
                for k, v in rent_parts(t, amount, row, ctx["leases"], named, rate, separate, own, year):
                    put(k, v, "cat", path)
                continue
            vat = cents(amount - amount / (1 + rate / 100.0)) if rate else 0.0
            put(row, cents(amount - vat), "cat", path)
            put("vat_in", vat, "cat", path)
            continue
        if row in ("vat_out", "vat_refund") and not own:
            row = "vat_refund" if amount > 0 else "vat_out"  # (paid and refunded each on its own line, never one off the other)
        put(row, amount, "vat_asset" if what == "asset_vat" else "now" if what == "now" else "cat", path)
        if what == "asset_vat":
            vat_in_costs -= amount
        elif rate and row in COSTS and row not in ("vat_out", "interest"):
            vat_in_costs -= cents(amount - amount / (1 + rate / 100.0))
    for g in got:
        for loan, amount in g["interest"].items():
            put("interest", amount, "loan", loan)
        for sp in g["spread"]:
            n = year - sp["origin"]
            put("spread_now" if n == 0 else "spread_%d" % n if 1 <= n <= 4 else "upkeep", -sp["amount"], "spread", sp["name"])
            if n == 0:
                sums["spread_total"] -= sp["total"]
        put("afa_building", -g["afa"]["building"], "afa", "building")
        put("afa_assets", -g["afa"]["inventory"], "afa", "inventory")
        put("other_costs", -g["afa"]["gwg"], "afa", "gwg")
        h = g.get("hoa")
        if h:
            # of what was paid to the owners' association: the part not passed on, the reserve paid in (no expense yet), what
            # it spent from the reserve -- taken off the line (yours or Kontor's) its payments stand on, the largest first
            paid = sorted(((row, a) for row, a in to_hoa.pop(id(g), {}).items() if a > 0), key=lambda x: (-x[1], x[0])) or [("allocable", 0.0)]
            left = h["reserve"] + h["admin"]
            for i, (row, a) in enumerate(paid):
                off = cents(left if i == len(paid) - 1 else min(left, a))
                put(row, off, "hoa", "moved")
                left -= off
            put("admin", -h["admin"], "hoa", "admin")
            put("upkeep", -h["used"], "hoa", "used")
    # a line of costs that brought money in: refunds of earlier years' costs are income of the year (the costs passed on keep
    # theirs: the guide has their refunds on the same line)
    for row in ("finance", "annuity", "interest", "upkeep", "admin", "other_costs"):
        if cents(sums.get(row, 0.0)) > 0:
            sums["other_income"] += sums.pop(row)
            for k, it in items.pop(row, {}).items():
                o = items["other_income"].setdefault(k, [0.0, 0])
                o[0] += it[0]; o[1] += it[1]
    rows = {k: cents(-v if k in COSTS or k == "spread_total" else v) for k, v in sums.items()}
    rows = {k: v for k, v in rows.items() if v}
    if cents(vat_in_costs) > 0:
        rows["input_vat"] = cents(vat_in_costs)
    return {"rows": rows, "result": cents(sum(g["result"] for g in got)),
            "items": {row: [{"kind": k, "label": label, "amount": cents(-a if row in COSTS else a), "count": int(n)}
                            for (k, label), (a, n) in sorted(x.items(), key=lambda i: -abs(i[1][0])) if cents(a)] for row, x in items.items() if row in rows},
            "categories": [dict(c, amount=cents(c["amount"])) for c in sorted(cats.values(), key=lambda c: (c["side"] != "in", c["path"].lower()))]}


def typed(rows: Dict[str, float]) -> Dict[str, int]:
    """What goes into the form, in whole euros, each line rounded in your favour (income down, costs up); the sums are of the
    lines so rounded, as ELSTER adds them."""
    out: Dict[str, int] = {}
    for k, v in rows.items():
        out[k] = math.floor(round(v * 100) / 100) if k in INCOME or k == "input_vat" else math.ceil(round(v * 100) / 100)
    out["sum_income"] = sum(out.get(k, 0) for k in INCOME)
    out["sum_costs"] = sum(out.get(k, 0) for k in COSTS)
    out["surplus"] = out["sum_income"] - out["sum_costs"]
    return out


def complete(rows: Dict[str, float]) -> Dict[str, float]:
    """The lines with their sums, to the cent."""
    a, b = cents(sum(rows.get(k, 0.0) for k in INCOME)), cents(sum(rows.get(k, 0.0) for k in COSTS))
    return dict(rows, sum_income=a, sum_costs=b, surplus=cents(a - b))


def shares(amount: float, partners: List[dict]) -> List[dict]:
    """The surplus among the partners by their shares, to the cent -- where the shares make up the whole, the parts do too (the
    rest of the rounding to the largest). partners: [{name, share_percent}]."""
    out = [{"name": str(x.get("name") or ""), "percent": float(x["share_percent"]), "amount": part(amount, x["share_percent"], 100)} for x in partners]
    if out and abs(sum(x["percent"] for x in out) - 100) < 1e-9:
        top = max(range(len(out)), key=lambda i: out[i]["percent"])
        out[top]["amount"] = cents(out[top]["amount"] + amount - sum(x["amount"] for x in out))
    return out


def area_forms(objs: Dict[str, dict], entity: str, year: int, loose: Iterable[str], ctx_of: Callable[[List[str]], dict], partners: List[dict]) -> dict:
    """The forms of an area and year: one per object (and, with several, a block for what belongs to none of them), each with its
    lines (to the cent and as typed), what they are made of, its categories; the area's surplus and its partners' shares."""
    f = form(entity, year)
    blocks, none = merged(objs, loose)
    out = []
    for name, got in blocks.items():
        ids = list(dict.fromkeys(i for g in got for i in g["props"]))
        x = lines(got, year, ctx_of(ids))
        rows, whole = complete(x["rows"]), typed(x["rows"])
        out.append({"name": name, "props": ids, "open": name in none, "rows": [
            dict({"row": r, "amount": rows.get(r, 0.0), "typed": whole.get(r, 0)}, items=x["items"].get(r, []))
            for r in f["order"] if r in SUMS or rows.get(r)], "categories": x["categories"], "result": x["result"],
            "diff": cents(rows["surplus"] - x["result"]), "hoa": next((g["hoa"] for g in got if g.get("hoa")), None),
            "association": any(g.get("hoa") or any(w in p[2] for w in HOA_WORDS for p in g["parts"]) for g in got),
            "no_advances": not any(rows.get(k) for k in ("advances", "family_advances")) and bool(rows.get("allocable")) and
            any(rows.get(k) for k in RENT)})
    out.sort(key=lambda o: (o["open"], o["name"].lower()))
    total = cents(sum(o["result"] for o in out))
    surplus = sum(next(r["typed"] for r in o["rows"] if r["row"] == "surplus") for o in out)
    return {"form": f, "objects": out, "result": total, "surplus": surplus,
            "partners": shares(float(surplus), partners) if entity == "asset_partnership" else []}
