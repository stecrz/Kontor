"""Worlds of special cases for the pages and the assistant -- not only for the money logic (tests/test_data_worlds.py).

Each world is a MoneyMoney of its own in memory (accounts in their order, categories, transactions, portfolios; what Kontor
writes stays in it), with Kontor's settings for it and a day that is "today" there. What a world holds is told by its kinds:

  long   long names everywhere: areas, accounts, categories five deep, payees, purposes of several hundred characters,
         securities -- and one word of over fifty letters without a place to break it
  large  large amounts: a company with about 100 million turnover a year, a property of 250 million, a loan of 180 million,
         single bookings of 99,999,999.99 -- and single cents
  empty  empty areas: a company whose accounts never had a booking, an area whose group holds no account at all, an account
         with a balance but no booking ever
  full   very full: six companies, an area with forty accounts and thousands of bookings, a category tree of over a hundred,
         a portfolio of many securities
  fx     other currencies: an account in US dollars, one in Swiss francs, a credit card in pounds, a portfolio in dollars,
         money moved between euro and dollar
  edge   month and year ends: today is a 31 Dec, 1 Jan, 29 Feb, the 1st or the last of a month; bookings on 31 Dec, 1 Jan and
         29 Feb, a transfer over the year end, salary on the month's last day, an account opened today, a company founded
         this month
  bare   a new user: one account and a few bookings of this month ("nothing": not even those; "void": a MoneyMoney without
         a single account)

and by more kinds, the lives of accounts and of whole installations (MORE; drawn apart from the seed's own draws):

  swing  accounts on both sides of zero: one with an overdraft, above and below zero within every month; a credit card
         settled to exactly 0.00 once a month; a company that owes more than it owns all the time (a negative net worth),
         its account now above, now below zero; a company worth exactly nothing, flat at 0.00
  rest   accounts that rest: one at 0.00 all the time until a few days ago, one emptied long ago and silent since (closed),
         one that lived for ten days in the middle
  many   very many areas: twenty-four more companies, their accounts all of one name, some months without a booking
  nocat  a MoneyMoney without categories (none at all, or only its own "Unkategorisiert"): every booking is to assign
  allcat every booking has its category: nothing to assign
  odd    names as people type them: HTML, quotes and an ampersand, a slash in a category's name (" / " is how Kontor writes
         a path), emoji, line breaks and tabs, "{0}" and "%s"; names of what every object in JavaScript has ("__proto__",
         "constructor") for an account, categories and payees; a right-to-left mark, zero width spaces, one name twice with
         and without a combining accent, a payee only invisible; two accounts of one name in one area; a booking of 0.00; a
         booking not yet booked (in no balance)
  old    fifteen years (ten in some random worlds) instead of one to four

FIXED names the worlds every run builds; World(seed=...) draws one at random (its kinds, today, how many companies, months
and bookings) -- the night builds new ones until its time is up (nightly.yml); a failure names its world ("seed …",
KONTOR_FUZZ_SEED=<number> builds it again). All names and amounts are made up; the IBANs are made at run time and are no
one's account.
"""
from __future__ import annotations

import copy
import random
import re
import threading
import uuid as _uuid
from datetime import date, datetime, timedelta, timezone
from typing import Dict, List, Optional

import program

assert program.SOURCES, "src/ holds the program's parts"          # (on the path now: what the stand-ins take from it)
import mm_bridge  # noqa: E402
from mm_bridge import read_names  # noqa: E402
from report import FORMS  # noqa: E402
import rental_form  # noqa: E402
import vat as vat_mod  # noqa: E402


def area_partners(key: str, kind: str, share: Optional[float]) -> dict:
    """A partnership's partners (Konten & Regeln -> Bereiche) from the area's key, not the world's chance: you with its share, the
    rest one or two others (a tax rate or none); every third names none -- so its property calculations take them, or their own."""
    n = sum(map(ord, key))
    if kind != "private" and FORMS[1 + n % 4] not in ("asset_partnership", "trading_partnership") and n % 5 < 2:
        # a corporation that was a partnership: its lists of then stay in the settings and count for nothing
        two = [{"name": "Ich", "share_percent": 50, "tax_rate_percent": 42, "me": True}, {"name": "Partner A", "share_percent": 50, "tax_rate_percent": None}]
        return {"partners": two, "partners_before": [{"until": "2025-%02d-20" % (1 + n % 12), "partners": [dict(two[0], share_percent=25), dict(two[1], share_percent=75)]}]}
    if kind == "private" or share is None or FORMS[1 + n % 4] not in ("asset_partnership", "trading_partnership") or n % 3 == 0:
        return {}
    me = round(share * 100, 2)
    out, rest = [{"name": "Ich", "share_percent": me, "tax_rate_percent": 42, "me": True}], round(100 - me, 2)
    if rest > 0 and n % 2:
        out.append({"name": "Partner A", "share_percent": rest, "tax_rate_percent": None})
    elif rest > 0:
        half = round(rest / 2, 2)
        out += [{"name": "Partner A", "share_percent": half, "tax_rate_percent": 30}, {"name": "Partner B", "share_percent": round(rest - half, 2), "tax_rate_percent": 47.475}]
    if n % 7 in (1, 2):                 # ... whose shares changed before today, on one or two days -- one of them was another partner
        days = ["2025-%02d-%02d" % (1 + n % 12, 1 + n % 28), "2024-%02d-15" % (1 + n % 7)][:1 + n % 2]
        first = [{"name": "Ich", "share_percent": 25, "tax_rate_percent": 35, "me": True}, {"name": "Partner C", "share_percent": 75, "tax_rate_percent": None}]
        return {"partners": out, "partners_before": [{"until": d, "partners": first if i == 0 else first[1:] + [dict(first[0], me=False, name="Partner D")]} for i, d in enumerate(days)]}
    return {"partners": out}

KINDS = ("long", "large", "empty", "full", "fx", "edge")
MORE = ("swing", "rest", "many", "nocat", "allcat", "odd", "old")
# the worlds of every run: name -> (kinds, today)
FIXED = {"lang": (("long",), date(2026, 11, 4)),
         "gross": (("large",), date(2026, 11, 4)),
         "leer": (("empty",), date(2026, 11, 4)),
         "voll": (("full",), date(2026, 11, 4)),
         "waehrung": (("fx",), date(2026, 11, 4)),
         "jahreswechsel": (("edge",), date(2027, 1, 1)),
         "silvester": (("edge", "long"), date(2026, 12, 31)),
         "schaltjahr": (KINDS, date(2028, 2, 29)),
         "neu": (("bare",), date(2026, 11, 4)),
         "nichts": (("bare", "nothing"), date(2027, 1, 1)),
         "dispo": (("swing", "rest"), date(2026, 11, 4)),
         "viele": (("many", "odd"), date(2026, 11, 4)),
         "ohne-kategorien": (("nocat",), date(2026, 11, 4)),
         "fuenfzehn-jahre": (("old", "allcat"), date(2026, 11, 4)),
         "keine-konten": (("bare", "void"), date(2026, 11, 4))}
EDGE_DAYS = [date(2026, 12, 31), date(2027, 1, 1), date(2028, 2, 29), date(2027, 3, 1), date(2027, 1, 31), date(2026, 6, 30),
             date(2027, 2, 28), date(2026, 11, 30), date(2028, 1, 1)]
# what nobody would type on purpose, and a browser or a template could take for its own (the pages show it as text: Pages)
ODD_ACCOUNT = '<b>Konto</b> & "Söhne" \'GmbH\''
ODD_PAYEE = '<img src=x onerror="window.__xss=1"> & Co. KG'
ODD_PURPOSE = "Rechnung\nzweite Zeile\tmit Tab  und  doppelten  Leerzeichen <script>window.__xss=2</script> ' \" %s {0} %d 100 % 🏦"
ODD_CATEGORIES = [("Auto / Verkehr", 0, True, {}), ("Tanken & Laden <Strom>", 1, False, {}), ("Maut \u203a Vignette / F\u00e4hre", 1, False, {}),
                  ("/ Wartung /", 1, False, {}), ("\"Sonstiges\" 'privat' 🏠", 0, False, {}),
                  ("__proto__", 0, True, {}), ("constructor", 1, False, {}), ("hasOwnProperty", 0, False, {})]
ODD_KEYS = ("__proto__", "constructor", "toString", "hasOwnProperty", "valueOf")       # what every object in JavaScript has: as names
ODD_UNICODE = ("Cafe\u0301 Me\u0301tro", "Caf\u00e9 M\u00e9tro",                         # one name twice: with a combining accent and without
               "\u202eHbmG\u202c Rechts\u200blinks", "\u200b", "\u00a0", "Null\u200dBreite \ufeff")   # right-to-left, zero width, only an invisible one
LONG_WORD = "Grundstücksverwaltungsgesellschaftsbeteiligungsverrechnungskonto"          # 64 letters, nowhere to break

CATEGORIES = [("Unkategorisiert", 0, False, {"default": True}), ("Umbuchung", 0, False, {}),
              ("Einnahmen", 0, True, {}), ("Gehalt", 1, False, {}), ("Kapitalerträge", 1, False, {}), ("Dividenden", 1, False, {}),
              ("Wohnen", 0, True, {}), ("Miete", 1, False, {"budget": {"amount": 1500.0, "period": "monthly"}}), ("Nebenkosten", 1, False, {}),
              ("Finanzierung", 0, True, {}), ("Zinsen", 1, False, {}),
              ("Lebenshaltung", 0, True, {}), ("Lebensmittel", 1, False, {"budget": {"amount": 650.0, "period": "monthly"}}), ("Freizeit", 1, False, {}), ("Reisen", 1, False, {}),
              ("Versicherungen", 0, True, {}), ("Haftpflicht", 1, False, {}),
              ("Investments", 0, True, {}), ("ETF", 1, False, {}),
              ("Vermietung", 0, True, {}), ("Objekt", 1, True, {}), ("Mieteinnahmen", 2, False, {}), ("Bewirtschaftung", 2, False, {}),
              ("Betrieb", 0, True, {}), ("Umsatzerlöse", 1, False, {}), ("Wareneinkauf", 1, False, {}), ("Büromiete", 1, False, {}),
              ("Geschäftsführergehalt", 1, False, {}), ("Erlöse Schweiz", 1, False, {}),
              ("Steuern", 0, True, {}), ("Umsatzsteuer", 1, False, {}), ("Körperschaftsteuer", 1, False, {})]
# five deep, with long names (kind "long"): the path of the last one is what bookings of "Lange Kategorie" carry
LONG_CATEGORIES = [("Sonstige betriebliche Aufwendungen und Erträge aus gewöhnlicher Geschäftstätigkeit", 0, True, {}),
                   ("Aufwendungen für Grundstücke, Gebäude und grundstücksgleiche Rechte einschließlich Nebenkosten", 1, True, {}),
                   ("Instandhaltung und Instandsetzung der Wohn- und Geschäftsräume", 2, True, {}),
                   ("Laufende Wartung technischer Anlagen (Heizung, Aufzug, Lüftung, Brandschutz)", 3, True, {}),
                   (LONG_WORD, 4, False, {})]
LONG_CATEGORY = "\\".join(c[0] for c in LONG_CATEGORIES)
# the categories only bookings in another currency carry: never in a sum in euros (tax, categories, searches)
FX_CATEGORIES = ("Einnahmen\\Dividenden", "Lebenshaltung\\Reisen", "Betrieb\\Erlöse Schweiz")

COMPANIES = [("Nordwind GmbH", "Nordwind Vermögensverwaltungs- und Beteiligungsgesellschaft mit beschränkter Haftung & Co. Kommanditgesellschaft"),
             ("Lindenhof GbR", "Grundstücksgemeinschaft Lindenhof Wohn- und Gewerbeimmobilien Gesellschaft bürgerlichen Rechts"),
             ("Sonnental KG", "Sonnental Handels- und Dienstleistungsgesellschaft für Erneuerbare Energien Kommanditgesellschaft"),
             ("Bergblick UG", "Bergblick Softwareentwicklung und Beratung Unternehmergesellschaft (haftungsbeschränkt)"),
             ("Seeufer GmbH & Co. KG", "Seeufer Hotel- und Gastronomiebetriebsgesellschaft mbH & Co. KG"),
             ("Talweg eGbR", "Talweg eingetragene Gesellschaft bürgerlichen Rechts zur Verwaltung eigenen Vermögens"),
             ("Feldmark AG", "Feldmark Agrar- und Forstwirtschaftliche Beteiligungen Aktiengesellschaft")]
PAYEES = {"employer": ("Arbeitgeber AG", "Arbeitgeber Aktiengesellschaft Zentrale Personalabrechnung und Entgeltbuchhaltung Standort Süd"),
          "market": ("Biomarkt", "Biomarkt Naturkost und Feinkost Filiale Hauptbahnhof Untergeschoss Einkaufspassage"),
          "landlord": ("Vermieter", "Hausverwaltung und Vermietungsgesellschaft für Wohnungseigentum Musterstadt mbH"),
          "insurer": ("Versicherung Nord", "Versicherung Nord Versicherungsverein auf Gegenseitigkeit Abteilung Haftpflicht"),
          "bank": ("Hausbank", "Hausbank Genossenschaftsbank eG Darlehensabteilung Baufinanzierung"),
          "customer": ("Kunde Süd KG", "Großkunde Süd Industrie- und Handelsgesellschaft mbH & Co. KG Rechnungseingang"),
          "supplier": ("Großhandel Meyer", "Großhandel Meyer Lebensmittel- und Getränkegroßhandel GmbH Niederlassung Nord"),
          "seller": ("Verkäufer", "Verkäufergemeinschaft Erbengemeinschaft Grundstück Lindenhof vertreten durch Testamentsvollstrecker"),
          "tenant": ("Mieter", "Mieter Gewerbeeinheit Erdgeschoss links Einzelhandel und Gastronomie"),
          "tax": ("Finanzamt", "Finanzamt Musterstadt Körperschaftsteuerstelle")}
CREDITOR = "DE98" + "ZZZ09999999999"          # the sample creditor id of the documentation (written in two parts: it is no IBAN)
SEPA = ("EREF+2026-%06d-RE-NR-%06d MREF+M-%08d CRED+" + CREDITOR + " SVWZ+Rechnung vom %s Kundennummer 0012345678 Vertrag "
        "Rahmenvertrag Lieferung und Leistung gemäß Angebot, Abschlag %d von 12, zahlbar ohne Abzug, bei Rückfragen bitte "
        "Referenz angeben. Dies ist ein besonders langer Verwendungszweck, der über mehrere Zeilen geht und auf keine Seite passt.")
SECURITIES = [("Welt-Aktien-ETF", "Weltindex Aktien Industrieländer und Schwellenländer UCITS ETF thesaurierend physisch replizierend Anteilsklasse A"),
              ("Anleihen-ETF", "Euro Staatsanleihen Laufzeit sieben bis zehn Jahre UCITS ETF ausschüttend"),
              ("Schwellenländer-ETF", "Schwellenländer Aktien kleine und mittlere Unternehmen UCITS ETF")]

_NS = _uuid.UUID("0c7e6c39-5a1f-4b8e-9f2d-3e6b1a4d7c58")


def uid(key: str) -> str:
    return str(_uuid.uuid5(_NS, "kontor-data-world/" + key))


def stamp(d: date) -> datetime:
    """As MoneyMoney exports a day: its local midnight, as a time in UTC without a zone (a 1 Jan is a 31 Dec in UTC)."""
    return datetime(d.year, d.month, d.day).astimezone(timezone.utc).replace(tzinfo=None)


def local_day(t: datetime) -> date:
    return t.replace(tzinfo=timezone.utc).astimezone().date()


def months_back(d: date, n: int) -> date:
    """The first day of the month n months before d's."""
    k = d.year * 12 + d.month - 1 - n
    return date(k // 12, k % 12 + 1, 1)


def month_end(d: date) -> date:
    return months_back(d, -1) - timedelta(1)


OLD_NAME = "Altername"          # what an account was called when the settings were saved (World.renamed)


def old_names(text: str) -> List[str]:
    """Where a text names an account as it was called once, not as MoneyMoney calls it now: neither a setting handed on as it is
    stored ("id | name") nor the note that says so ("heißt jetzt")."""
    return sorted({m.group() for m in re.finditer(r"(?<![0-9a-f]{12} \| )%s [\w.]+(?![\w.]*(?:“|”) (?:heißt jetzt|is now called))" % OLD_NAME, text)})


class World:
    """One world: from a name in FIXED, or at random from a seed."""
    renamed = False          # (one built another way, large_world.LargeWorld: its settings name its accounts as they are)

    def __init__(self, name: Optional[str] = None, seed: Optional[int] = None):
        if name is not None:
            kinds, today = FIXED[name]
            rnd = random.Random("data world " + name)
            self.label = name
        else:
            rnd = random.Random(seed)
            kinds = [k for k in KINDS if rnd.random() < 0.35] + (["bare"] if rnd.random() < 0.08 else [])
            if "bare" in kinds and rnd.random() < 0.3:
                kinds.append("nothing")
            today = rnd.choice(EDGE_DAYS) if "edge" in kinds else date(2025, 6, 1) + timedelta(rnd.randrange(1300))
            self.label = "seed %d" % seed
            # the lives of accounts (MORE): drawn apart, so a seed's world stays the one it built before, with more in it
            more = random.Random("more kinds %d" % seed)
            kinds += [k for k in MORE if more.random() < 0.15]
            if "nocat" in kinds and "allcat" in kinds:
                kinds.remove("allcat")
            if "bare" in kinds and more.random() < 0.25:
                kinds.append("void")
        self.rnd, self.kinds, self.today = rnd, set(kinds), today
        # every other world: its transactions come as MoneyMoney's text, read by Kontor's own way (mm_plist)
        self.by_text = random.Random("by text " + self.label).random() < 0.5
        # every other world: its accounts were renamed in MoneyMoney since the settings were saved (beside each id the name it had then)
        self.renamed = random.Random("renamed " + self.label).random() < 0.5
        self.lock = threading.Lock()
        self.layout: List[tuple] = []           # (key, name, indent, type, group, iban, bank code, portfolio, currency)
        self.opening: Dict[str, float] = {}     # key -> balance before its first booking
        self.opened: Dict[str, date] = {}       # key -> its first day (where later than the world's)
        self.txs: List[dict] = []
        self.not_in_mm: List[str] = []          # categories Kontor sent that MoneyMoney does not have so (Bridge._known): must stay empty
        self.portfolios: Dict[str, List[dict]] = {}
        self.areas: List[tuple] = []            # (key, name, kind, share)
        self.companies: List[tuple] = []        # (area key, participation key)
        self.loans: List[dict] = []
        self.properties: List[dict] = []
        self.cats = list(CATEGORIES) + (LONG_CATEGORIES if "long" in self.kinds else [])
        if "nocat" in self.kinds:               # no category at all, or only MoneyMoney's own
            self.cats = [] if random.Random("nocat " + self.label).random() < 0.5 else [CATEGORIES[0]]
        self._id = 700000
        self._iban = 0
        self.ibans: Dict[str, str] = {}
        self.notes: List[str] = []              # what is special (for a failure's message)
        self.pending: List[tuple] = []          # transfers on their way today: (from, to, day out, amount)
        if "bare" in self.kinds:
            self.months = 0
        elif name is not None:
            self.months = 36 if "full" in self.kinds else 14
        else:
            self.months = rnd.choice([1, 3, 13, 14, 25, 48])
        if "old" in self.kinds and "bare" not in self.kinds:
            self.months = 180 if name is not None else random.Random("old " + self.label).choice([120, 180])
        self.start = months_back(today, self.months)
        if "edge" in self.kinds and name is not None:
            self.start = date(today.year - 1, 1, 1) if today.month > 1 or today.day > 1 else date(today.year - 2, 1, 1)
            self.months = (today.year - self.start.year) * 12 + today.month - self.start.month
        self._build()
        self.accounts = self._accounts()

    # -- names and amounts ---------------------------------------------------------------------------------------------------
    def nm(self, short: str, long: str) -> str:
        return long if "long" in self.kinds else short

    def payee(self, k: str) -> str:
        return self.nm(*PAYEES[k])

    def purpose(self, short: str, d: date, n: int = 1) -> str:
        if "long" not in self.kinds:
            return short
        return "%s – %s" % (short, SEPA % (n, d.toordinal() % 999999, n * 7919 % 10 ** 8, d.isoformat(), d.month))

    def amt(self, x: float, big: float = 1000.0) -> float:
        return round(x * big, 2) if "large" in self.kinds else round(x, 2)

    def new_iban(self, key: str) -> str:
        self._iban += 1
        self.ibans[key] = "DE%02d%018d" % (40 + self._iban % 50, 900000000000000000 + self._iban)
        return self.ibans[key]

    # -- accounts and bookings -----------------------------------------------------------------------------------------------
    def group(self, key: str, name: str, indent: int) -> str:
        self.layout.append((key, name, indent, "Kontengruppe", True, None, "", False, "EUR"))
        return key

    def account(self, key: str, name: str, typ: str, opening: float = 0.0, bank: bool = True, currency: str = "EUR",
                portfolio: bool = False, since: Optional[date] = None, indent: int = 2) -> str:
        iban = self.new_iban(key) if bank and not portfolio else None
        self.layout.append((key, name, indent, typ, False, iban, "10000000" if bank else "", portfolio, currency))
        self.opening[key] = round(opening, 2)
        if since:
            self.opened[key] = since
        return key

    def tx(self, key: str, d: date, amount: float, name: str = "", purpose: str = "", category: str = "", counter: str = "",
           currency: Optional[str] = None, zero: bool = False, booked: bool = True) -> None:
        if d > self.today or d < self.opened.get(key, self.start) or not (amount or zero):
            return
        if "nocat" in self.kinds:
            category = ""
        elif "allcat" in self.kinds and not category:
            category = "Lebenshaltung\\Freizeit"
        self._id += 1
        cur = currency or next(x[8] for x in self.layout if x[0] == key)
        self.txs.append({"id": self._id, "accountUuid": uid(key), "bookingDate": stamp(d), "valueDate": stamp(d), "amount": round(amount, 2),
                         "currency": cur, "name": name, "purpose": purpose, "category": category.split("\\")[-1], "categoryPath": category,
                         "categoryUuid": "", "accountNumber": self.ibans.get(counter, ""), "bankCode": "", "booked": booked,
                         "checkmark": False, "comment": "", "bookingText": ""})
        if self.ibans.get(counter) and self._id % 3 == 0:        # SEPA references as a bank gives them (from the id: no draw of the world's)
            self.txs[-1].update(bankCode="TESTDEFF%03d" % (self._id % 1000), mandateReference="MREF-%d" % self._id,
                                creditorId="DE%02dZZZ%011d" % (self._id % 97, self._id), endToEndReference="NOTPROVIDED" if self._id % 2 else "E2E-%d" % self._id)

    def move(self, src: str, dst: str, d: date, x: float, what: str, dst_day: Optional[date] = None, x_dst: Optional[float] = None) -> None:
        """Money from one bank account to another (both with their IBANs: Kontor pairs them)."""
        self.tx(src, d, -x, self.nm("Umbuchung", "Umbuchung zwischen eigenen Konten"), what, "Umbuchung", dst)
        if d <= self.today < (dst_day or d) and d >= self.opened.get(src, self.start):
            self.pending.append((src, dst, d, x))                       # on its way today: out, not yet in
        self.tx(dst, dst_day or d, x if x_dst is None else x_dst, self.nm("Umbuchung", "Umbuchung zwischen eigenen Konten"), what, "Umbuchung", src)

    def days(self, lo: date, hi: date):
        d = lo
        while d <= hi:
            yield d
            d += timedelta(1)

    def month_starts(self):
        d = self.start.replace(day=1)
        while d <= self.today:
            yield d
            d = months_back(d, -1)

    def on(self, m: date, n: int) -> date:
        """The n-th of month m (the 31st: its last day)."""
        return min(date(m.year, m.month, 1) + timedelta(n - 1), month_end(m))

    # -- the world -----------------------------------------------------------------------------------------------------------
    def _build(self) -> None:
        rnd, k = self.rnd, self.kinds
        self.group("root", "Alle Konten", 0)
        priv = self.group("priv", self.nm("Privat", "Privatvermögen Familie Mustermann-Beispielhausen einschließlich Treuhandvermögen der Kinder"), 1)
        self.areas.append((priv, self.layout[-1][1], "private", None))
        if "void" in k:                                                  # MoneyMoney just installed: a group, no account
            self.notes.append("no account at all")
            return
        giro = self.account("priv.giro", self.nm("Hausbank Giro", "Hausbank Girokonto Gemeinschaftskonto Haushalt und laufende Ausgaben"), "Girokonto",
                            self.amt(4800.0, 25.0))
        if "bare" in k:
            if "nothing" not in k:
                first = self.today.replace(day=1)
                self.tx(giro, first, 2500.0, self.payee("employer"), "Gehalt", "Einnahmen\\Gehalt")
                self.tx(giro, max(first, self.today - timedelta(1)), -84.20, self.payee("market"), "Einkauf", "Lebenshaltung\\Lebensmittel")
                self.tx(giro, self.today, -19.99, "Onlinehandel", "Bestellung", "")
            self.notes.append("new user")
            return
        tg = self.account("priv.tg", self.nm("Tagesgeld", "Tagesgeldkonto Notgroschen und Rücklage für größere Anschaffungen"), "Sparkonto", self.amt(20000.0, 50.0))
        depot_ccy = "USD" if "fx" in k else "EUR"
        depot = self.account("priv.depot", self.nm("Depot", "Wertpapierdepot Altersvorsorge langfristig thesaurierend"), "Portfolio", 0.0,
                             currency=depot_ccy, portfolio=True)
        self.account("priv.immo", self.nm("Wohnung", "Eigentumswohnung Lindenallee 12, drittes Obergeschoss rechts, mit Tiefgaragenstellplatz"),
                            "Offline-Konto", self.amt(420000.0, 600.0), bank=False)
        loan = self.account("priv.darl", self.nm("Darlehen Wohnung", "Annuitätendarlehen Eigentumswohnung Lindenallee Zinsbindung zehn Jahre"),
                            "Darlehenskonto", -self.amt(250000.0, 720.0))
        n_comp = 0 if self.months < 1 else (6 if "full" in k else rnd.choice([1, 2, 2, 3]))
        names = rnd.sample(COMPANIES, n_comp)
        comps = []
        for i, (short, long) in enumerate(names):
            key = "c%d" % i
            name = self.nm(short, long)
            self.group(key, name, 1)
            share = rnd.choice([1.0, 0.5, 0.25, 1 / 3, 0.749, 0.005])
            self.areas.append((key, name, "company", share))
            since = None
            if "edge" in k and i == 1:                                  # founded this month: its first booking on the 1st
                since = self.today.replace(day=1)
                self.notes.append("%s founded this month" % short)
            self.account(key + ".kk", self.nm("Geschäftskonto", "Geschäftskonto Kontokorrent Hauptniederlassung Zahlungsverkehr Inland"),
                         "Girokonto", 0.0 if since else self.amt(50000.0, 1500.0), since=since)
            stake = self.account("priv.bet.%s" % key, self.nm("Beteiligung ", "Gesellschaftsanteil an der ") + short, "Offline-Konto", 0.0,
                                 bank=False, indent=2)
            comps.append((key, short, since))
            if i == 0:
                self.companies.append((key, stake))
        # the private bookings, month by month
        paid_by = comps[0][0] + ".kk" if comps and not comps[0][2] else None
        for n, m in enumerate(self.month_starts()):
            pay_day = month_end(m) if "edge" in k else self.on(m, 28)
            if paid_by:
                self.tx(paid_by, pay_day, -self.amt(6500.0, 40.0), self.nm("Geschäftsführer", "Geschäftsführergehalt laut Anstellungsvertrag"),
                        self.purpose("Gehalt %02d/%d" % (m.month, m.year), m, n), "Betrieb\\Geschäftsführergehalt", giro)
                self.tx(giro, pay_day, self.amt(6500.0, 40.0), self.nm(*names[0]),
                        self.purpose("Gehalt %02d/%d" % (m.month, m.year), m, n), "Einnahmen\\Gehalt", paid_by)
            else:
                self.tx(giro, pay_day, self.amt(6500.0, 40.0), self.payee("employer"), self.purpose("Gehalt", m, n), "Einnahmen\\Gehalt")
            self.tx(giro, self.on(m, 1), -self.amt(1500.0, 720.0), self.payee("bank"), self.purpose("Annuität", m, n), "Umbuchung", loan)
            self.tx(loan, self.on(m, 1), self.amt(1500.0, 720.0), self.payee("bank"), "Annuität", "Umbuchung", giro)
            self.tx(loan, self.on(m, 1), -self.amt(610.0, 720.0), self.payee("bank"), "Zinsen", "Finanzierung\\Zinsen")
            for day, x in ((6, 142.30), (13, 167.85), (20, 121.40), (27, 188.10)):
                self.tx(giro, self.on(m, day), -self.amt(x, 25.0), self.payee("market"), self.purpose("Einkauf", m, n), "Lebenshaltung\\Lebensmittel")
            self.tx(giro, self.on(m, 5), -self.amt(96.0, 25.0), self.payee("insurer"), self.purpose("Privathaftpflicht", m, n), "Versicherungen\\Haftpflicht")
            self.tx(giro, self.on(m, 8), -self.amt(180.0, 25.0), self.nm("Stadtwerke", "Stadtwerke Musterstadt Energie- und Wasserversorgung GmbH"),
                    self.purpose("Strom", m, n), "Wohnen\\Nebenkosten")
            self.tx(giro, self.on(m, 4), -self.amt(500.0, 100.0), self.nm("Broker", "Onlinebroker Wertpapierabrechnung Sparplanausführung"),
                    self.purpose("Sparplan", m, n), "Investments\\ETF")
            self.tx(giro, self.on(m, 15), -self.amt(48.90, 25.0), self.nm("Baumarkt", "Baumarkt und Gartencenter Heimwerkerbedarf Filiale Gewerbegebiet Nord"),
                    self.purpose("Werkzeug", m, n), "")                                           # without a category: to assign
            if "long" in k:
                self.tx(giro, self.on(m, 18), -self.amt(77.70, 25.0), self.payee("landlord"), self.purpose("Wartung Heizung", m, n), LONG_CATEGORY)
            if n % 3 == 0:
                self.move(giro, tg, self.on(m, 2), self.amt(500.0, 25.0), self.purpose("Sparen", m, n))
        if "large" in k:                                                 # single bookings of almost 100 million, and single cents
            d = max(self.start, self.today - timedelta(40))
            self.move(tg, giro, d, 99999999.99, "Umschichtung")
            self.move(giro, tg, d + timedelta(1), 99999999.99, "Umschichtung zurück")
            self.tx(giro, self.today, 0.01, "Bank", "Zinsgutschrift", "Einnahmen\\Kapitalerträge")
            self.tx(giro, self.today, -0.01, "Bank", "Rundung", "")
            self.notes.append("bookings of 99,999,999.99")
        if "edge" in k:
            self._edges(giro, tg)
        if "fx" in k:
            self._currencies(giro, comps)
        if "empty" in k:
            self._empty()
        if "swing" in k:
            self._swing(giro)
        if "rest" in k:
            self._rest(giro)
        if "many" in k:
            self._many()
        if "odd" in k:
            self._odd()
        for key, short, since in comps:
            self._company(key, short, since, giro)
        if comps and "full" in k:
            self._full(comps[0][0])
        # the portfolio: values in its currency now; the savings plan bought into it
        secs = SECURITIES + ([("Einzelaktie %02d" % i, "Einzelaktie Nummer %02d Stammaktie Inhaber" % i) for i in range(1, 25)] if "full" in k else [])
        pos = []
        for i, (short, long) in enumerate(secs):
            q, p = 10.0 + 37 * i, round(112.40 / (1 + i % 5), 2)
            if "large" in k:
                q *= 900
            pos.append({"name": self.nm(short, long), "isin": "XX%010d" % (4711 + i), "quantity": q, "marketPrice": p,
                        "marketValue": round(q * p, 2), "purchaseValue": round(q * p * 0.83, 2), "currency": depot_ccy, "assetClass": "ETF" if i < 3 else "Aktie"})
        self.portfolios[depot] = pos
        self.opening[depot] = round(sum(x["marketValue"] for x in pos), 2)

    def _edges(self, giro: str, tg: str) -> None:
        """Bookings on the edges of months and years; an account opened today."""
        for y in range(self.start.year, self.today.year + 1):
            self.tx(giro, date(y, 12, 31), -self.amt(99.99, 25.0), self.nm("Feuerwerk", "Feuerwerk und Silvesterbedarf Fachhandel"), "Silvester", "Lebenshaltung\\Freizeit")
            self.tx(giro, date(y, 1, 1), self.amt(0.01, 1.0), "Bank", "Zinsen Vorjahr", "Einnahmen\\Kapitalerträge")
            if date(y, 12, 31) < self.today:                            # over the year end: out on 31 Dec, in on 2 Jan
                self.move(giro, tg, date(y, 12, 31), self.amt(1000.0, 25.0), "Jahresübertrag", dst_day=date(y + 1, 1, 2))
            if y % 4 == 0:
                self.tx(giro, date(y, 2, 29), -self.amt(29.02, 25.0), "Onlinehandel", "Schalttag", "Lebenshaltung\\Freizeit")
        new = self.account("priv.neu", self.nm("Neues Konto", "Neues Gemeinschaftskonto heute eröffnet für gemeinsame Ausgaben"), "Girokonto", 0.0,
                           since=self.today)
        self.move(giro, new, self.today, self.amt(100.0, 25.0), "Erste Einzahlung")
        self.notes.append("today %s, an account opened today" % self.today)

    def _currencies(self, giro: str, comps: list) -> None:
        usd = self.account("priv.usd", self.nm("Dollarkonto", "Fremdwährungskonto US-Dollar Verrechnungskonto Dividenden"), "Girokonto",
                           self.amt(3200.0, 25.0), currency="USD")
        gbp = self.account("priv.gbp", self.nm("Kreditkarte GBP", "Kreditkarte Pfund Sterling Reisekonto Vereinigtes Königreich"), "Kreditkarte",
                           -self.amt(150.0, 25.0), currency="GBP")
        for n, m in enumerate(self.month_starts()):
            self.tx(usd, self.on(m, 15), self.amt(350.0, 25.0), self.nm("Dividende", "Quellensteuerpflichtige Dividendenzahlung"), "Dividende",
                    "Einnahmen\\Dividenden")
            if n % 2 == 0:                                               # euros into dollars: two amounts for one transfer
                self.move(giro, usd, self.on(m, 10), self.amt(1000.0, 25.0), "Devisen", x_dst=self.amt(1085.37, 25.0))
            self.tx(gbp, self.on(m, 12), -self.amt(64.50, 25.0), "London Café", "Card", "Lebenshaltung\\Reisen")
            self.tx(usd, self.on(m, 28), -2.50, "Bank", "Kontoführung", "")              # without a category, as one in euros of the same name:
            self.tx(giro, self.on(m, 28), -4.90, "Bank", "Kontoführung", "")             # two groups to assign, never one sum of both
        if comps:
            chf = self.account(comps[0][0] + ".chf", self.nm("Konto CHF", "Geschäftskonto Schweizer Franken Niederlassung Basel"), "Girokonto",
                               self.amt(12000.0, 1000.0), currency="CHF")
            self._chf = chf
        self.notes.append("accounts in USD, GBP, CHF; a portfolio in USD")

    def _empty(self) -> None:
        """An area without any booking, an area whose group holds no account, an account with a balance and no booking."""
        self.account("priv.alt", self.nm("Altes Sparbuch", "Altes Sparbuch aus Kindertagen ohne Umsätze seit Jahren"), "Sparkonto", 1234.56, bank=False)
        self.group("ruhe", self.nm("Ruhende GbR", "Ruhende Gesellschaft bürgerlichen Rechts ohne Geschäftstätigkeit seit Gründung"), 1)
        self.areas.append(("ruhe", self.layout[-1][1], "company", 0.5))
        self.account("ruhe.kk", self.nm("Geschäftskonto", "Geschäftskonto ohne Umsätze"), "Girokonto", 0.0)
        self.group("leer", self.nm("Leere Holding", "Leere Holding ohne ein einziges Konto in MoneyMoney"), 1)
        self.areas.append(("leer", self.layout[-1][1], "company", 1.0))
        self.notes.append("an area without bookings, one without accounts")

    def _swing(self, giro: str) -> None:
        """Accounts on both sides of zero; a company that owes more than it owns; one worth exactly nothing."""
        dispo = self.account("priv.dispo", self.nm("Konto mit Dispo", "Girokonto mit eingeräumter Überziehung für den laufenden Zahlungsverkehr"),
                             "Girokonto", self.amt(250.0, 25.0))
        card = self.account("priv.karte", self.nm("Kreditkarte", "Kreditkarte mit monatlicher Abrechnung über das Girokonto"), "Kreditkarte", 0.0)
        for n, m in enumerate(self.month_starts()):                      # +250, -1550, +200, -1600 ...: below zero and back every month
            self.tx(dispo, self.on(m, 3), -self.amt(1800.0, 25.0), self.payee("landlord"), self.purpose("Miete", m, n), "Wohnen\\Miete")
            self.tx(dispo, self.on(m, 17), self.amt(1750.0, 25.0), self.payee("employer"), self.purpose("Honorar", m, n), "Einnahmen\\Gehalt")
            spent = 0.0
            for day, x in ((7, 61.20), (14, 240.0), (21, 18.99)):
                if self.start <= self.on(m, day) <= self.today:
                    self.tx(card, self.on(m, day), -self.amt(x, 25.0), self.payee("market"), "Kartenzahlung", "Lebenshaltung\\Freizeit")
                    spent = round(spent + self.amt(x, 25.0), 2)
            if spent and self.start <= self.on(m, 26) <= self.today:      # settled: exactly 0.00 until the next payment
                self.move(giro, card, self.on(m, 26), spent, self.purpose("Kreditkartenabrechnung", m, n))
        name = self.nm("Schulden GmbH", "Überschuldete Projektgesellschaft mit Rangrücktritt der Gesellschafterdarlehen mbH")
        self.group("schuld", name, 1)
        self.areas.append(("schuld", name, "company", 1.0))
        kk = self.account("schuld.kk", self.nm("Geschäftskonto", "Geschäftskonto der Projektgesellschaft"), "Girokonto", self.amt(1200.0, 100.0))
        self.account("schuld.darl", self.nm("Bankdarlehen", "Endfälliges Bankdarlehen Projektfinanzierung"), "Darlehenskonto", -self.amt(480000.0, 500.0))
        for n, m in enumerate(self.month_starts()):
            self.tx(kk, self.on(m, 12), -self.amt(900.0, 100.0), self.payee("bank"), self.purpose("Zinsen", m, n), "Finanzierung\\Zinsen")
            if n % 4 == 3:
                self.tx(kk, self.on(m, 20), self.amt(3000.0, 100.0), self.payee("customer"), self.purpose("Rechnung", m, n), "Betrieb\\Umsatzerlöse")
        name = self.nm("Mantel UG", "Vorratsgesellschaft ohne Vermögen und ohne Geschäftsbetrieb UG (haftungsbeschränkt)")
        self.group("null", name, 1)
        self.areas.append(("null", name, "company", 1.0))
        kk = self.account("null.kk", self.nm("Geschäftskonto", "Geschäftskonto der Vorratsgesellschaft"), "Girokonto", 0.0)
        first = next(iter(self.month_starts()))
        self.tx(kk, self.on(first, 28), 100.0, self.payee("customer"), "Rechnung", "Betrieb\\Umsatzerlöse")
        self.tx(kk, self.on(first, 28) + timedelta(1), -100.0, self.payee("supplier"), "Wareneinkauf", "Betrieb\\Wareneinkauf")
        self.notes.append("accounts above and below zero, a company with a negative net worth, one worth 0.00")

    def _rest(self, giro: str) -> None:
        """An account at 0.00 until a few days ago, one emptied long ago (closed), one that lived for ten days."""
        span = (self.today - self.start).days
        late = self.account("priv.spaet", self.nm("Neues Sparkonto", "Neues Sparkonto für die Rücklage, lange ungenutzt"), "Sparkonto", 0.0)
        self.move(giro, late, max(self.start, self.today - timedelta(3)), self.amt(500.0, 25.0), "Erste Sparrate")
        had = self.amt(3000.0, 25.0)
        old = self.account("priv.zu", self.nm("Aufgelöstes Konto", "Aufgelöstes Girokonto bei der früheren Hausbank"), "Girokonto", had)
        self.tx(old, self.start, 12.34, self.payee("bank"), "Abschlusszinsen", "Einnahmen\\Kapitalerträge")
        self.move(old, giro, self.start + timedelta(span // 4), round(had + 12.34, 2), "Kontoauflösung")
        if span >= 30:
            mid = self.start + timedelta(span // 2)
            short = self.account("priv.kurz", self.nm("Zwischenkonto", "Zwischenkonto für die Abwicklung eines einzelnen Geschäfts"), "Girokonto", 0.0, since=mid)
            self.move(giro, short, mid, self.amt(100.0, 25.0), "Einzahlung")
            self.move(short, giro, mid + timedelta(10), self.amt(100.0, 25.0), "Auszahlung und Auflösung")
        self.notes.append("an account at 0.00 until now, a closed one, one of ten days")

    def _many(self) -> None:
        """Twenty-four more companies, each with an account of the same name; a third of the months without a booking."""
        for i in range(24):
            key = "m%02d" % i
            name = self.nm("Objekt %02d GbR" % (i + 1), "Objektgesellschaft Nummer %02d Grundstücksverwaltung Gesellschaft bürgerlichen Rechts" % (i + 1))
            self.group(key, name, 1)
            self.areas.append((key, name, "company", [1.0, 0.5, 0.1, 1 / 3][i % 4]))
            kk = self.account(key + ".kk", self.nm("Mietkonto", "Mietkonto der Objektgesellschaft für Mieten und Bewirtschaftung"), "Girokonto",
                              self.amt(1000.0 * (i % 5), 100.0))
            for n, m in enumerate(self.month_starts()):
                if (n + i) % 3:
                    self.tx(kk, self.on(m, 3), self.amt(800.0 + 10 * i, 100.0), self.payee("tenant"), self.purpose("Miete", m, n), "Vermietung\\Objekt\\Mieteinnahmen")
                    self.tx(kk, self.on(m, 9), -self.amt(120.0 + i, 100.0), "Hausverwaltung", "Bewirtschaftung", "Vermietung\\Objekt\\Bewirtschaftung")
        self.notes.append("%d areas" % len(self.areas))

    def _odd(self) -> None:
        """Odd names (ODD_...), names of what every object in JavaScript has, invisible and right-to-left marks, two accounts of
        one name in one area, a booking of 0.00, one not yet booked."""
        a1 = self.account("priv.odd1", ODD_ACCOUNT, "Girokonto", 100.0)
        a2 = self.account("priv.odd2", ODD_ACCOUNT, "Sparkonto", 200.0)
        if "nocat" not in self.kinds:
            self.cats += ODD_CATEGORIES
        for n, m in enumerate(self.month_starts()):
            # (Kontor's own marks between levels within names, " / " and "\u203a", also at a name's edge: one category each, as in MoneyMoney)
            self.tx(a1, self.on(m, 11), -45.67, ODD_PAYEE, ODD_PURPOSE, "Auto / Verkehr\\" + ODD_CATEGORIES[1 + n % 3][0])
            self.tx(a2, self.on(m, 12), -1.0, "O'Neil & Söhne \"Handel\"", "x", ODD_CATEGORIES[4][0])
            self.tx(a1, self.on(m, 13), -9.99, ODD_PAYEE, "", "")
        a3 = self.account("priv.odd3", ODD_KEYS[0], "Girokonto", 0.0)              # an account named as what every object has
        a4 = self.account("priv.odd4", ODD_UNICODE[0], "Kreditkarte", 0.0, bank=False)
        self.account("priv.odd5", ODD_UNICODE[1], "Kreditkarte", 0.0, bank=False)
        for n, m in enumerate(self.month_starts()):
            self.tx(a3, self.on(m, 14), -12.5, ODD_KEYS[n % len(ODD_KEYS)], ODD_KEYS[(n + 1) % len(ODD_KEYS)], "__proto__\\constructor")
            self.tx(a4, self.on(m, 15), -7.0, ODD_UNICODE[n % len(ODD_UNICODE)], ODD_UNICODE[(n + 2) % len(ODD_UNICODE)], "hasOwnProperty")
        self.tx(a1, self.today, 0.0, self.payee("bank"), "Rechnungsabschluss ohne Betrag", "", zero=True)
        self.tx(a1, self.today, -33.33, "Vorgemerkt & Co.", "Kartenzahlung, noch nicht gebucht", "", booked=False)
        self.notes.append("odd names, a booking of 0.00, one not yet booked")

    def _company(self, key: str, short: str, since: Optional[date], giro: str) -> None:
        kk = key + ".kk"
        gbr = "GbR" in short
        if since:                                                        # founded this month: the share capital, the first invoice
            self.move(giro, kk, since, self.amt(25000.0, 40.0), "Stammeinlage")
        for n, m in enumerate(self.month_starts()):
            sales = self.amt(9000.0 + 250.0 * (n % 12), 940.0)
            for day, payee, share in ((5, "customer", 0.55), (15, "customer", 0.25), (24, "customer", 0.20)):
                self.tx(kk, self.on(m, day), round(sales * share, 2), self.payee(payee), self.purpose("Rechnung %02d/%d" % (m.month, m.year), m, n),
                        "Betrieb\\Umsatzerlöse")
            self.tx(kk, self.on(m, 8), -round(sales * 0.32, 2), self.payee("supplier"), self.purpose("Wareneinkauf", m, n), "Betrieb\\Wareneinkauf")
            self.tx(kk, self.on(m, 2), -self.amt(950.0, 300.0), self.nm("Bürogemeinschaft", "Bürogemeinschaft und Coworking Space am Hafen"),
                    self.purpose("Miete Büro", m, n), "Betrieb\\Büromiete")
            self.tx(kk, self.on(m, 10), -round(sales * 0.11, 2), self.payee("tax"), self.purpose("Umsatzsteuer", m, n), "Steuern\\Umsatzsteuer")
            if getattr(self, "_chf", None) and self._chf.startswith(key + "."):
                self.tx(self._chf, self.on(m, 20), self.amt(2100.0, 1000.0), "Kunde Basel AG", "Rechnung", "Betrieb\\Erlöse Schweiz")
        buy = date(self.today.year - 1, 11, 20)                         # as such purchases go: in November, paid off from January
        if gbr and not self.properties and not since and self.start <= buy:          # a property bought with a seller's loan, paid off by a rule
            price = self.amt(1500000.0, 166.67)                         # large: 250 million
            immo = self.account(key + ".immo", self.nm("Immobilie Lindenhof", "Wohn- und Geschäftshaus Lindenhof 3–7 mit Hinterhaus und Gewerbeeinheiten"),
                                "Festgeldanlage", 0.0, bank=False)
            vd = self.account(key + ".vd", self.nm("Kaufpreisdarlehen", "Kaufpreisdarlehen der Verkäufergemeinschaft mit jährlicher Zinsabrechnung"),
                              "Darlehenskonto", 0.0, bank=False)
            seller = "seller." + key
            self.ibans[seller] = "DE%02d%018d" % (91, 800000000000000000 + len(self.ibans))
            down = round(price * 0.02, 2)
            self.tx(immo, buy, price, self.payee("seller"), "Kauf")
            self.tx(kk, buy, -down, self.payee("seller"), self.purpose("Anzahlung Kaufpreis", buy))
            self.tx(vd, buy, -round(price - down, 2), self.payee("seller"), "Kaufpreisstundung")
            first = date(self.today.year, 1, 1)                         # (the interest of a year: on its first day's balance)
            annuity = round(price * 0.004, 2)
            for m in self.month_starts():
                if m >= first:
                    self.tx(kk, m, -annuity, self.payee("seller"), self.purpose("Annuität Kaufpreisdarlehen Lindenhof", m), "Umbuchung", seller)
                    self.tx(kk, self.on(m, 5), round(price * 0.0063, 2), self.payee("tenant"), self.purpose("Miete", m), "Vermietung\\Objekt\\Mieteinnahmen")
                    self.tx(kk, self.on(m, 6), -round(price * 0.0005, 2), "Hausverwaltung", "Bewirtschaftung", "Vermietung\\Objekt\\Bewirtschaftung")
            self.loans.append({"name": self.layout[-1][1], "area": key, "loan": vd, "source": kk, "seller": seller, "from": first, "buy": buy,
                               "price": price})
            self.properties.append({"area": key, "account": immo, "price": price, "buy": buy, "annuity": annuity, "loan": round(price - down, 2)})

    def _full(self, key: str) -> None:
        """Forty accounts in one area and thousands of card payments over them; a category tree of over a hundred."""
        for g in range(12):
            self.cats.append(("Kostenstelle %02d" % (g + 1), 0, True, {}))
            for s in range(9):
                self.cats.append(("Kostenart %02d.%d" % (g + 1, s + 1), 1, False, {}))
        accs = []
        for i in range(40):
            typ, bank = [("Girokonto", True), ("Kreditkarte", True), ("Sparkonto", True), ("Offline-Konto", False)][i % 4]
            accs.append(self.account("%s.a%02d" % (key, i), "%s %02d" % ({"Girokonto": "Unterkonto", "Kreditkarte": "Firmenkarte",
                                                                           "Sparkonto": "Rücklage", "Offline-Konto": "Kasse"}[typ], i + 1),
                                     typ, self.amt(1000.0 * (i % 7), 100.0), bank=bank))
        rnd = random.Random(self.label + " full")
        lo = max(self.start, self.today - timedelta(730))
        for d in self.days(lo, self.today):
            for _ in range(rnd.choice([2, 3, 4, 5, 6])):
                g, s = rnd.randrange(12), rnd.randrange(9)
                x = rnd.choice([3.50, 12.99, 49.0, 250.0, 1999.99]) * (1 if rnd.random() < 0.9 else -1)
                self.tx(rnd.choice(accs), d, -x, "Händler %03d" % rnd.randrange(400), "Kartenzahlung",
                        "" if rnd.random() < 0.05 else "Kostenstelle %02d\\Kostenart %02d.%d" % (g + 1, g + 1, s + 1))
        self.notes.append("forty accounts, %d bookings" % len(self.txs))

    # -- for Kontor ----------------------------------------------------------------------------------------------------------
    def ordered_layout(self) -> List[tuple]:
        """MoneyMoney's order: each area's group, then its accounts (the private ones and the stakes in the private group)."""
        groups = [x for x in self.layout if x[4] and x[2] == 1]
        out = [self.layout[0]]
        for g in groups:
            out.append(g)
            out += [x for x in self.layout if not x[4] and x[0].split(".")[0] == g[0]]
        return out

    def _accounts(self) -> List[dict]:
        bal = dict(self.opening)
        keys = {uid(x[0]): x[0] for x in self.layout}
        for t in self.txs:
            k = keys[t["accountUuid"]]
            if k not in self.portfolios and t["booked"]:              # (what is not yet booked is in no balance)
                bal[k] = round(bal.get(k, 0.0) + t["amount"], 2)
        fetched = stamp(self.today)
        return [{"uuid": uid(key), "name": name, "indentation": indent, "type": typ, "group": group,
                 "balance": [[0.0 if group else bal.get(key, 0.0), cur]], "currency": cur, "accountNumber": iban or "", "bankCode": bank,
                 "iban": iban, "owner": "Inhaber", "portfolio": portfolio, "attributes": {},
                 "refreshTimestamp": fetched if (bank or portfolio) else None, "icon": b""}
                for key, name, indent, typ, group, iban, bank, portfolio, cur in self.ordered_layout()]

    def name_of(self, key: str) -> str:
        return next(x[1] for x in self.layout if x[0] == key)

    def ref(self, key: str) -> str:
        return "%s | %s" % (uid(key), "%s %s" % (OLD_NAME, key) if self.renamed else self.name_of(key))

    def counters(self) -> List[dict]:
        """A counter booking rule: an account of an area with an IBAN -> one kept by hand there that no other rule books into, for
        an IBAN nobody pays from (the world's bookings stay what they are)."""
        taken = {stake for _c, stake in self.companies} | {ln["loan"] for ln in self.loans}
        for k, *_ in self.areas:
            own = [x for x in self.layout if x[0].startswith(k + ".") and not x[4] and x[8] == "EUR"]
            pays, kept = next((x[0] for x in own if x[5] and x[6]), None), next((x[0] for x in own if not x[5] and not x[6] and not x[7] and x[0] not in taken), None)
            if pays and kept:
                return [{"accounts": [self.ref(pays)], "target": self.ref(kept), "ibans": ["DE02100100100006820101"], "direction": "both", "from_date": "all"}]
        return []

    def letterheads(self) -> Dict[str, dict]:
        """An area's letterhead names an account of it (none with a property: which account its rent goes to stays as it was)."""
        out = {}
        for k, *_ in self.areas:
            acc = next((x[0] for x in self.layout if x[0].startswith(k + ".") and not x[4] and x[5]), None)
            if acc and not any(p["area"] == k for p in self.properties):
                out[k] = {"letterhead": {"account": self.ref(acc)}}
        return out

    def valuation(self, c: str) -> Dict:
        """How a company is valued (from its key and the world's day, not its chance: the fixed worlds stay): two of five by EBITDA,
        one by its net asset value, the others as ever by the state of the area."""
        n = (sum(map(ord, c)) + self.today.toordinal()) % 5
        if n < 2:
            v = {"method": "ebitda", "multiples": [{"from_date": "", "factor": 5.5}, {"from_date": "%d-01-01" % self.today.year, "factor": 6}],
                 "adjustments": [{"amount": -24000, "per": "year", "from": "%d-01" % (self.today.year - 1), "to": "", "reason": "Übliches Gehalt"},
                                 {"amount": 1000.01, "per": "once", "from": "%d-01" % self.today.year, "to": "%d-03" % self.today.year, "reason": "Umzug"}]}
            return {"valuation": dict(v, period="year", year_end=6) if n else v}
        own = [x[0] for x in self.layout if n == 2 and x[0].startswith(c + ".") and not x[4]]
        return {"valuation": {"method": "substance", "worths": [{"account": self.ref(k), "amount": 123456.78, "from_date": "%d-02-01" % self.today.year, "reason": "Gutachten"}
                                                                for k in own[:1]]}} if n == 2 else {}

    def config(self, receipts_dir: str) -> Dict:
        cfg = {
            "dry_run": False, "notifications": False,
            "schedule": {"interval_minutes": 30, "automatic": False},
            # (the legal form from the area's key, not the world's chance: a company's any of the four -- the fixed worlds stay)
            "areas": [dict({"id": uid(k), "name": name, "kind": kind, "main_area": i == 0, "accounts": [self.ref(k)],
                            "form": "private" if kind == "private" else FORMS[1 + sum(map(ord, k)) % 4]},
                           **({"share": round(share, 4)} if share is not None else {}), **area_partners(k, kind, share), **self.letterheads().get(k, {})) for i, (k, name, kind, share) in enumerate(self.areas)],
            "companies": [dict({"area": uid(c), "participation": self.ref(stake), "retroactive_from": "all"}, **self.valuation(c)) for c, stake in self.companies],
            "counter_bookings": self.counters(),
            "loans": [{"name": ln["name"], "loan_account": self.ref(ln["loan"]), "source_accounts": [self.ref(ln["source"])],
                       "detection": {"counter_iban": self.ibans[ln["seller"]]}, "from_date": ln["from"].isoformat(),
                       "interest": {"model": "yearly_base", "rate_list": [{"from_date": ln["buy"].isoformat(), "percent": 3.0}], "booking_day": "with_payment"},
                       "booking": {"counterparty": self.payee("seller"), "category_repayment": "Umbuchung", "category_interest": "Finanzierung\\Zinsen"}}
                      for ln in self.loans],
            "balance": {"months_back": max(13, min(60, self.months + 1)), "merged": self.merged()},
            "cashflow": {"category_to_account": {"Investments\\ETF": self.ref("priv.depot")}} if any(x[0] == "priv.depot" for x in self.layout) else {},
            "real_estate": [self._property(i, p) for i, p in enumerate(self.properties)],
            "updates": {"check_mode": "aus"},
            "receipts": {"folder": receipts_dir, "subfolder": "{year}/{entity}", "folder_confirmed": True},
            "ui": {"lock_minutes": 15, "port": 0},
            "tax": dict(self.vat(), returns=self.returns(), **self.rental()),
            "deadlines": self.own_dates(),
        }
        cfg["tax"]["trade"] = {uid(k): {"2025": {"multiplier": 410.0, **({"profit": 1000.01 * (sum(map(ord, k)) - 300)} if sum(map(ord, k)) % 2 else {})}, "2026": {"profit": 98765.43}} for k, *_ in self.areas if sum(map(ord, k)) % 4}
        cfg["tax"]["distribution"] = {uid(k): {"months": 1 + sum(map(ord, k)) % 12, "reserve": [0, 1234.56][sum(map(ord, k)) % 2]} for k, *_ in self.areas if sum(map(ord, k)) % 3}
        cfg["tax"]["profit"] = {uid(k): {str(y): {"profit": 7654.32 * (y % 5 - 1), "paid": 1000.01 * (y % 2)} for y in range(self.start.year, self.today.year + 1) if y % 4} for k, *_ in self.areas}
        return cfg

    def vat(self) -> Dict:
        """The VAT return (Steuer -> Umsatzsteuer): from each company's key whether it files one, monthly or quarterly, on payments or
        invoices, with or without the extension; from a category's path its own rate (some), from a payment's number its own
        VAT (one in nine: another rate, § 13b, the special prepayment, a correction under § 17, none); some change their basis in
        a month, rent of the leases given up as uncollectible (_leases) -- the world stays the one it was."""
        out: Dict[str, dict] = {"vat": {}, "vat_rates": {}, "vat_of": {}}
        for k, _name, kind, _share in self.areas:
            n, of = sum(map(ord, k)), sum(map(ord, self.label))
            lets = any(p["area"] == k for p in self.properties) and of % 4 != 0          # (an area with leases: most of them file one, most by what was agreed)
            if kind != "private" and (n % 3 or lets):
                out["vat"][uid(k)] = {"mode": ("monthly", "quarterly")[n % 2], "basis": ("ist", "soll")[of % 5 > 0 if lets else n // 2 % 2], "extension": n % 5 < 2}
                if lets and of % 3 == 0:
                    out["vat"][uid(k)]["since"] = "%04d-%02d" % (self.today.year, 1 + of % 12)
        if not out["vat"]:
            return {}
        if sum(map(ord, self.label)) % 4 < 2:
            out["vat_lost"] = {"dw%d|%s" % (i, x): {"%04d-01" % self.today.year: "%04d-%02d" % (self.today.year, self.today.month)}
                               for i in range(len(self.properties)) for x in ("l1", "l2")}
        marks = vat_mod.MARKS
        for path in self.category_paths().values():
            n = sum(map(ord, path))
            if n % 4 == 0:
                out["vat_rates"][path.replace("\\", " / ")] = vat_mod.CHOICES[n // 4 % len(vat_mod.CHOICES)]
        out["vat_of"] = {str(x["id"]): marks[x["id"] // 9 % len(marks)] for x in self.txs if x["id"] % 9 == 4}
        return out

    def returns(self) -> Dict:
        """Who files each area's tax returns (Konten & Regeln -> Steuer), from its key: yourself, an adviser, none, not said; since
        a year ago or since today."""
        since = (self.today.replace(year=self.today.year - 1, day=1).isoformat(), self.today.isoformat())
        n = {k: sum(map(ord, k)) for k, _name, _kind, _share in self.areas}
        return {uid(k): {"by": ("self", "advisor", "none")[v % 4], "since": since[v // 4 % 2]} for k, v in n.items() if v % 4 < 3}

    def own_dates(self) -> Dict:
        """Dates of your own (Fristen & Termine), from the areas' and properties' keys: past, today, the last day of the list, 29
        February each year, one long ago each year, one far ahead; with long text, markup, umlauts."""
        y, own = self.today.year, []
        owners = ["", "area:" + uid(self.areas[0][0]), "area:weg"] + ["property:dw%d" % i for i in range(len(self.properties))]
        days = [("%d-02-29" % (y // 4 * 4), True), (self.today.isoformat(), False), ("%d-11-30" % (y - 9), True), ((self.today - timedelta(days=9)).isoformat(), False),
                ((self.today - timedelta(days=500)).isoformat(), False), ("%d-12-31" % (y + 1), False), ("%d-01-01" % (y + 5), True)]
        texts = ["Heizung prüfen", "<b>Müller & Söhne</b>; \\ , \"x\"", "Ä" * 200, "Versicherung kündigen"]
        for i, (d, yearly) in enumerate(days):
            n = i + len(self.areas) + len(self.properties)
            own.append({"id": "own%d" % i, "text": texts[n % len(texts)], "date": d, "yearly": yearly, "owner": owners[n % len(owners)], "added": self.start.isoformat()})
        return {"own": own, "done": {}}

    def rental(self) -> Dict:
        """Steuer -> Anlage V: a line of its own for one category in five, from its path; what the owners' association's statement
        says of the property in each year, from the year -- the world stays the one it was."""
        paths = [p.replace("\\", " / ") for p in self.category_paths().values()]
        rows = rental_form.CHOICES["in"] + rental_form.CHOICES["out"]
        return {"rental_rows": {p: rows[sum(map(ord, p)) // 5 % len(rows)] for p in paths if sum(map(ord, p)) % 5 == 1},
                "hoa": {area: {"Objekt": {str(y): {"admin": 10.5 * (y % 4), "reserve": 33.33 * (y % 3), "used": 12.34 * (y % 5)} for y in range(self.start.year, self.today.year + 1)}} for area in (uid(a[0]) for a in self.areas)}}

    def merged(self) -> List[dict]:
        """Accounts shown as one (Konten & Regeln -> Konten): drawn from the label alone (the world stays the one it was) --
        none, or up to three lines of two to four accounts, at times of several areas or positions, an account in two lines."""
        rnd = random.Random("merged " + self.label)
        leaves = [x[0] for x in self.ordered_layout() if not x[4]]
        out = []
        for i in range(rnd.choice([0, 0, 1, 2, 3]) if len(leaves) > 1 else 0):
            keys = rnd.sample(leaves, min(len(leaves), rnd.choice([2, 2, 3, 4])))
            out.append({"id": "dw%d" % i, "name": rnd.choice(["", "", "Zusammen %d" % (i + 1)]), "accounts": [self.ref(k) for k in keys]})
        return out

    def _leases(self, p: dict) -> List[dict]:
        """The leases of a property (tab Mieter; the VAT by what was agreed): its tenant's -- as it pays, a little more or less, or without a
        payer --, and one of a tenant who never pays, taxable or not, ended or not: from the world's name (it stays the one it was)."""
        n, first = sum(map(ord, self.label)), date(self.today.year, 1, 1)
        if n % 5 == 4:
            return []
        net = round(p["price"] * 0.0063 / 1.19 * (1.0, 1.0, 1.04, 0.97)[n % 4], 2)
        start = "%04d-%02d" % ((p["buy"].year, p["buy"].month) if n % 3 else (first.year, 1))
        lease = lambda i, tenant, x, vat, payers, end="": {"id": i, "tenant": tenant, "start": start, "end": end, "vat": vat, "payers": payers,
                                                           "units": [{"name": "Einheit " + i, "kind": "commercial" if vat == "taxable" else "housing", "area_sqm": 80}],
                                                           "rents": [{"from": start, "net": round(x * 0.9, 2), "utilities": round(x - round(x * 0.9, 2), 2), "reason": "start"}]}
        tenant = self.payee("tenant")
        out = [lease("l1", tenant, net, "taxable", [{"name": tenant}] if n % 7 else [])]
        if n % 3 == 1 and self.today.month > 3:                  # another rent from two months ago on, agreed this month
            out[0]["rents"].append(dict(out[0]["rents"][0], **{"from": "%04d-%02d" % (first.year, self.today.month - 2), "net": round(net * 0.95, 2), "reason": "agreement",
                                                               "agreed": "%04d-%02d" % (first.year, self.today.month)}))
        if n % 2:
            out.append(lease("l2", self.nm("Ohne Zahlung e. K.", "Zahlungsunwillige Handelsgesellschaft für Waren aller Art mit beschränkter Haftung"), round(net / 7, 2),
                             "taxable" if n % 3 else "exempt", [{"name": "Niemand Unbekannt"}], "%04d-%02d" % (first.year, max(1, self.today.month - 2)) if n % 4 == 1 and not n % 3 else ""))
        return out

    def _property(self, i: int, p: dict) -> dict:
        name = self.nm("Lindenhof", "Wohn- und Geschäftshaus Lindenhof 3–7 mit Hinterhaus")
        price = p["price"]
        # a loan's fixed rate that ends: from the property's own figures (not the world's chance), three months ago to 21 months ahead
        ends = self.today.year * 12 + self.today.month - 1 + int(price) // 1000 % 25 - 3
        return {"id": "dw%d" % i, "name": name, "area": uid(p["area"]), "category": "Vermietung\\Objekt", "property_account": self.ref(p["account"]),
                "loan_accounts": {}, "in_planning": False, "documents": [], "notes": "", "leases": self._leases(p),
                # (its worth by its rent: a multiple for two in three, one of them left as it is last year)
                **([{}, {"worth_factor": 14.5}, {"worth_factor": 22.0, "worth_skipped": self.today.year - 1}][int(price) // 1000 % 3] if i % 2 else {"worth_factor": 16.25}),
                "calcs": [{"id": "k1", "name": self.nm("Basis", "Basisrechnung mit vorsichtigen Annahmen zur Mietentwicklung"), "created": p["buy"].isoformat() + " 10:00",
                           "active": True, "inputs": {
                               "name": name, "kind": "commercial", "purchase_price": price, "transfer_date": p["buy"].isoformat(), "horizon_years": 20,
                               "closing_costs": {"transfer_tax_percent": 3.5, "notary": round(price * 0.005, 2), "land_register": round(price * 0.002, 2)},
                               "building_share_percent": 70, "depreciation_percent": 2,
                               "rent": {"net_rent_month": round(price * 0.0063, 2), "utilities_month": round(price * 0.0005, 2),
                                        "index": {"kind": "cpi", "cpi_base": 120.0, "cpi_current": 120.0, "cpi_increase_percent": 2.0, "factor": 1, "threshold_percent": 0}},
                               "costs": {"non_recoverable_pa": round(price * 0.0016, 2), "reserve_pa": round(price * 0.0027, 2), "increase": "cpi"},
                               "loans": [{"name": "Kaufpreisdarlehen", "amount": p["loan"], "interest_percent": 3.0, "kind": "annuity",
                                          "annuity_month": p["annuity"], "settlement": "yearly",
                                          "fixed_rate_until": "%04d-%02d" % (ends // 12, ends % 12 + 1)}],
                               "partners": [{"name": "A", "share_percent": 50, "tax_rate_percent": 42}, {"name": "B", "share_percent": 50, "tax_rate_percent": 42}],
                               "distribution_percent": 50, "tax_refund_in_cashflow": False}}]}

    def state(self) -> Dict:
        return {"seen": {"id": 0, "tag": "2000-01-01"}}

    def categories(self) -> List[dict]:
        out, path = [], []
        for name, indent, group, extra in self.cats:
            path = path[:indent] + [name]
            out.append(dict({"name": name, "indentation": indent, "group": group, "uuid": uid("cat:" + "\\".join(path))}, **extra))
        return out

    def category_paths(self) -> Dict[str, str]:
        out, path = {}, []
        for name, indent, _, _ in self.cats:
            path = path[:indent] + [name]
            out[uid("cat:" + "\\".join(path))] = "\\".join(path)
        return out

    def describe(self) -> str:
        return "%s: %s, today %s, from %s, %d areas, %d accounts, %d bookings%s" % (
            self.label, "+".join(sorted(self.kinds)) or "plain", self.today, self.start, len(self.areas),
            sum(1 for x in self.layout if not x[4]), len(self.txs), ("; " + "; ".join(self.notes)) if self.notes else "")

    def bridge(self, dry_run: bool = True, timeout: int = 0) -> "Bridge":
        """Called like mm_bridge.Bridge (Kontor's bridge_factory)."""
        return Bridge(self, dry_run)


def as_answer(rows: List[dict]) -> str:
    """Transactions as MoneyMoney answers: a property list as text (what plistlib.dumps writes, only faster)."""
    esc = lambda s: s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    out = ['<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">\n'
           '<plist version="1.0">\n<dict>\n\t<key>creator</key>\n\t<string>MoneyMoney</string>\n\t<key>transactions</key>\n\t<array>\n']
    for r in rows:
        out.append("\t\t<dict>\n")
        for k, v in r.items():
            out.append("\t\t\t<key>%s</key>\n\t\t\t%s\n" % (esc(k), ("<string>%s</string>" % esc(v)) if isinstance(v, str) else ("<true/>" if v else "<false/>") if isinstance(v, bool)
                                                         else "<integer>%d</integer>" % v if isinstance(v, int) else "<real>%r</real>" % v if isinstance(v, float)
                                                         else "<date>%sZ</date>" % v.strftime("%Y-%m-%dT%H:%M:%S")))
        out.append("\t\t</dict>\n")
    return "".join(out) + "\t</array>\n</dict>\n</plist>\n"


def through_kontor(text: str, known=None) -> List[dict]:
    """MoneyMoney's answer as Kontor's own bridge reads it."""
    real = mm_bridge.Bridge()
    real._call = lambda method, args: text
    return real.export_transactions(date(2000, 1, 1), **({} if known is None else {"known": known}))          # (.claude/tools/same.py: a state before it too)


class Bridge:
    """The world's MoneyMoney: the calls of mm_bridge.Bridge, answered from memory; what Kontor writes stays there (as MoneyMoney:
    bookings only into accounts without a bank, categories only)."""

    def __init__(self, world: World, dry_run: bool = True):
        self.world, self.dry_run, self.written, self.quiet = world, dry_run, [], False
        self.by_text = getattr(world, "by_text", False)

    def export_accounts(self) -> List[dict]:
        with self.world.lock:
            return copy.deepcopy(self.world.accounts)

    # the names as mm_bridge.Bridge reads them (" / " or "\u203a" within a name: its look-alike, MoneyMoney's own beside it: read_names);
    # what Kontor sends must be MoneyMoney's own text (an id, a name or a path there) -- anything else is noted (World.not_in_mm)
    def export_categories(self) -> List[dict]:
        return read_names(self.world.categories(), ("name", "path"), keep=True)

    def _known(self, category: str) -> str:
        w = self.world
        paths = w.category_paths()
        if category and category not in set(paths) | set(paths.values()) | {n for n, _, _, _ in w.cats}:
            w.not_in_mm.append(category)
        return paths.get(category, category)

    def export_transactions(self, from_date: date, to_date: Optional[date] = None, account: Optional[str] = None, known=None) -> List[dict]:
        with self.world.lock:
            rows = [copy.deepcopy(x) for x in self.world.txs if local_day(x["bookingDate"]) >= from_date
                    and (to_date is None or local_day(x["bookingDate"]) <= to_date) and (not account or x["accountUuid"] == account)]
        return through_kontor(as_answer(rows), known) if self.by_text else read_names(rows, ("category", "categoryPath"))

    def export_portfolio(self, account: str) -> List[dict]:
        return copy.deepcopy(next((v for k, v in self.world.portfolios.items() if uid(k) == account), []))

    def add_transaction(self, account_ref: str, booking_date: date, payee: str, amount: float, purpose: str = "", category: Optional[str] = None) -> None:
        self.written.append(("add", account_ref, booking_date, amount))
        if self.dry_run:
            return
        w = self.world
        with w.lock:
            acc = next((a for a in w.accounts if a["uuid"] == account_ref and not a["group"]), None)
            if acc is None or acc.get("iban") or acc.get("portfolio"):
                raise ValueError("only offline accounts")
            path = self._known(category or "")
            w._id += 1
            w.txs.append({"id": w._id, "accountUuid": account_ref, "bookingDate": stamp(booking_date), "valueDate": stamp(booking_date),
                          "amount": round(float(amount), 2), "currency": acc["currency"], "name": payee, "purpose": purpose,
                          "category": path.split("\\")[-1], "categoryPath": path, "categoryUuid": "", "accountNumber": "", "bankCode": "",
                          "booked": True, "checkmark": False, "comment": "", "bookingText": ""})
            acc["balance"][0][0] = round(acc["balance"][0][0] + float(amount), 2)

    def set_transaction(self, tx_id: int, category: Optional[str] = None) -> None:
        self.written.append(("set", tx_id, category))
        if self.dry_run:
            return
        w = self.world
        with w.lock:
            for x in w.txs:
                if x["id"] == int(tx_id) and category is not None:
                    path = self._known(category)
                    x["category"], x["categoryPath"] = path.split("\\")[-1], path
