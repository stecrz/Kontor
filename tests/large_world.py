"""One world as large as Kontor has to carry it (ROADMAP, "4. Gesellschaften": hundreds of thousands of bookings) -- what the
measuring tool (.claude/tools/tempo.py) and the growth tests (tests/test_growth.py) work on.

LargeWorld(bookings=100_000): ten years, a hundred accounts in ten areas (the private one, five trading companies, four property
partnerships), three hundred categories, twenty properties with their leases, loans and calculations, a portfolio, loans Kontor
books by rule. A fixed part (rents, costs, instalments, salaries, savings: about 17,000 bookings with ten years) and, up to the
number asked for, the daily business: customers and suppliers paid by bank transfer, card payments, transfers between the own
accounts, a few without a category. Half of it falls on the largest company, as with real ones.

The same numbers build the same world (its chance comes from the seed); fewer months, accounts or properties: `small=`. All of
it is made up, as in tests/data_worlds.py (its Bridge stands in for MoneyMoney here too).
"""
from __future__ import annotations

import pickle
import random
import time
import urllib.parse
from datetime import date, timedelta
from typing import Dict, Iterator, List, Optional

import data_worlds as D

TRADERS = ("Nordwind Handel GmbH", "Seeufer Gastro GmbH", "Bergblick Software UG", "Sonnental Energie KG", "Feldmark Agrar AG")
HOLDERS = ("Lindenhof GbR", "Talweg GbR", "Parkweg GbR", "Mühlbach GbR")
STREETS = ("Lindenallee", "Talweg", "Parkweg", "Mühlbachstraße", "Bergstraße", "Seeblick", "Marktplatz", "Gartenweg", "Hafenstraße", "Schulgasse")
COSTS = ("Mieteinnahmen", "Bewirtschaftung", "Instandhaltung", "Grundsteuer", "Versicherung", "Hausgeld")
PRIVATE = (("Einnahmen", ("Gehalt", "Kapitalerträge", "Dividenden", "Erstattungen")),
           ("Wohnen", ("Miete", "Nebenkosten", "Strom", "Internet", "Einrichtung")),
           ("Finanzierung", ("Zinsen",)),
           ("Lebenshaltung", ("Lebensmittel", "Freizeit", "Reisen", "Kleidung", "Gesundheit", "Restaurant", "Bücher")),
           ("Versicherungen", ("Haftpflicht", "Krankenversicherung", "Kfz")),
           ("Mobilität", ("Tanken", "Bahn", "Werkstatt")),
           ("Sparen & Anlegen", ("Depot", "Tagesgeld")))
BUSINESS = ("Umsatzerlöse", "Wareneinkauf", "Löhne", "Büromiete", "Energie", "Werbung", "Reisekosten", "IT", "Beratung", "Fuhrpark")
TAXES = ("Umsatzsteuer", "Körperschaftsteuer", "Gewerbesteuer", "Einkommensteuer")
CATEGORIES = 300
OTHERS = 1500                                                       # counterparties of the daily business
SYLLABLES = ("ba", "do", "fi", "gu", "ke", "lo", "mi", "nu", "re", "sa", "ti", "wo")


def named(nr: int) -> str:
    """Counterparty nr's name -- letters only: Kontor knows a counterparty by the words of its name, never by a number in it."""
    out = "".join(SYLLABLES[nr // 12 ** k % 12] for k in range(3))
    return (out + "lm" if nr % 2 else out + "rt").capitalize()


class LargeWorld(D.World):
    """ten years, 100 accounts, 10 areas, 300 categories, 20 properties -- and `bookings` transactions."""

    def __init__(self, bookings: int = 100_000, months: int = 120, seed: int = 1, today: date = date(2026, 6, 17), small: bool = False,
                 homes: int = 0):
        self.want, self.seed, self.small, self.by_text, self.homes = int(bookings), seed, small, True, homes          # (homes: properties per holding area)
        self.units = 3 if bookings >= 25_000 or small else 1      # tenants per property (few bookings: one, its costs paid by the quarter)
        self.rnd = random.Random("large world %d" % seed)
        self.label, self.kinds, self.today, self.months = "large %d" % bookings, set(), today, months
        self.lock = D.threading.Lock()
        self.layout: List[tuple] = []
        self.opening: Dict[str, float] = {}
        self.opened: Dict[str, date] = {}
        self.txs: List[dict] = []
        self.not_in_mm: List[str] = []
        self.portfolios: Dict[str, List[dict]] = {}
        self.areas: List[tuple] = []
        self.companies: List[tuple] = []
        self.loans: List[dict] = []
        self.properties: List[dict] = []
        self.cats: List[tuple] = []
        self.ibans: Dict[str, str] = {}
        self.notes: List[str] = []
        self.pending: List[tuple] = []
        self._id, self._iban = 700000, 0
        self._stamps: Dict[date, D.datetime] = {}
        self._cur: Dict[str, str] = {}          # an account's key -> its id
        self.start = D.months_back(today, months).replace(day=1)
        self._build()
        self.txs.sort(key=lambda x: (x["bookingDate"], x["id"]))
        self.accounts = self._accounts()
        self._paths = self.category_paths()

    # -- the same as in World, once per day or account instead of per booking (hundreds of thousands of them) ----------------
    def tx(self, key: str, d: date, amount: float, name: str = "", purpose: str = "", category: str = "", counter: str = "",
           text: str = "") -> None:
        if d > self.today or d < self.start or not amount:
            return
        at = self._stamps.get(d)
        if at is None:
            at = self._stamps[d] = D.stamp(d)
        self._id += 1
        n = self._id
        iban = self.ibans.get(counter, "")
        self.txs.append({"id": n, "accountUuid": self._cur[key], "bookingDate": at, "valueDate": at,
                         "amount": round(amount, 2), "currency": "EUR", "name": name, "purpose": purpose, "category": category.split("\\")[-1],
                         "categoryPath": category, "categoryUuid": "", "accountNumber": iban, "bankCode": "TESTDEFF%03d" % (n % 1000) if iban else "",
                         "booked": True, "checkmark": False, "comment": "", "bookingText": text,
                         "endToEndReference": "E2E-%d" % n if iban else ""})

    def category_paths(self) -> Dict[str, str]:
        got = self.__dict__.get("_paths")
        return got if got is not None else D.World.category_paths(self)

    def _between(self, src: str, dst: str, d: date, x: float, what: str = "Umbuchung") -> None:
        self.tx(src, d, -x, "Umbuchung", what, "Umbuchung", dst, "Überweisung")
        self.tx(dst, d + timedelta(1 if self._id % 4 == 0 else 0), x, "Umbuchung", what, "Umbuchung", src, "Gutschrift")

    # -- the world -----------------------------------------------------------------------------------------------------------
    def _build(self) -> None:
        self.cats = [("Unkategorisiert", 0, False, {"default": True}), ("Umbuchung", 0, False, {})]
        for group, names in PRIVATE:
            self.cats.append((group, 0, True, {}))
            self.cats += [(n, 1, False, {"budget": {"amount": 400.0, "period": "monthly"}} if n in ("Lebensmittel", "Reisen") else {}) for n in names]
        self.cats.append(("Betrieb", 0, True, {}))
        self.cats += [(n, 1, False, {}) for n in BUSINESS]
        self.cats.append(("Steuern", 0, True, {}))
        self.cats += [(n, 1, False, {}) for n in TAXES]
        n_traders, n_holders, per_holder = (2, 1, self.homes or 2) if self.small else (5, 4, self.homes or 5)
        self.houses = []
        self.cats.append(("Vermietung", 0, True, {}))
        for i in range(n_holders * per_holder):
            name = "%s %d" % (STREETS[i % len(STREETS)], 3 + 7 * i)
            self.houses.append(name)
            self.cats.append((name, 1, True, {}))
            self.cats += [(c, 2, False, {}) for c in COSTS]
        centres = []                                             # cost centres of the trading companies: up to three hundred in all
        while len(self.cats) < CATEGORIES:
            if not centres or len(centres[-1]) == 9:
                self.cats.append(("Kostenstelle %02d" % (len(centres) + 1), 0, True, {}))
                centres.append([])
                continue
            self.cats.append(("Kostenart %02d.%d" % (len(centres), len(centres[-1]) + 1), 1, False, {}))
            centres[-1].append("Kostenstelle %02d\\%s" % (len(centres), self.cats[-1][0]))
        self.cost_paths = [p for c in centres for p in c]
        self._accounts_of_areas(n_traders, n_holders, per_holder)
        self._cur = {x[0]: D.uid(x[0]) for x in self.layout}
        self._fixed(n_traders, n_holders, per_holder)
        self._daily(n_traders)

    def _accounts_of_areas(self, n_traders: int, n_holders: int, per_holder: int) -> None:
        a = self.account
        self.group("root", "Alle Konten", 0)
        self.group("priv", "Privat", 1)
        self.areas.append(("priv", "Privat", "private", None))
        a("priv.giro", "Hausbank Giro", "Girokonto", 12000.0)
        a("priv.giro2", "Zweitkonto", "Girokonto", 3000.0)
        a("priv.karte", "Kreditkarte", "Kreditkarte", 0.0)
        a("priv.tg", "Tagesgeld", "Sparkonto", 40000.0)
        a("priv.bar", "Bargeld", "Offline-Konto", 300.0, bank=False)
        a("priv.depot", "Depot", "Portfolio", 0.0, portfolio=True)
        a("priv.immo", "Wohnung", "Offline-Konto", 420000.0, bank=False)
        a("priv.darl", "Darlehen Wohnung", "Darlehenskonto", -250000.0)
        for i in range(n_traders):
            key = "h%d" % i
            self.group(key, TRADERS[i], 1)
            self.areas.append((key, TRADERS[i], "company", [1.0, 0.5, 0.25, 1 / 3, 0.749][i]))
            for j in range(1 if self.small else 5 if i else 7):
                a("%s.kk%d" % (key, j), "Geschäftskonto %d" % (j + 1), "Girokonto", 80000.0)
            for j in range(1 if self.small else 2):
                a("%s.fk%d" % (key, j), "Firmenkarte %d" % (j + 1), "Kreditkarte", 0.0)
            a(key + ".rl", "Rücklage", "Sparkonto", 150000.0)
            a(key + ".kasse", "Kasse", "Offline-Konto", 500.0, bank=False)
            stake = a("priv.bet.h%d" % i, "Beteiligung " + TRADERS[i], "Offline-Konto", 0.0, bank=False)
            if i == 0:
                self.companies.append((key, stake))
        for i in range(n_holders):
            key = "g%d" % i
            self.group(key, HOLDERS[i], 1)
            self.areas.append((key, HOLDERS[i], "company", [0.5, 1.0, 0.25, 0.5][i]))
            a(key + ".kk", "Mietkonto", "Girokonto", 30000.0)
            a(key + ".rl", "Rücklage", "Sparkonto", 20000.0)
            for j in range(per_holder):
                a("%s.immo%d" % (key, j), "Immobilie " + self.houses[i * per_holder + j], "Festgeldanlage", 0.0, bank=False)
                if j < (1 if self.small else 2):
                    a("%s.vd%d" % (key, j), "Kaufpreisdarlehen " + self.houses[i * per_holder + j], "Darlehenskonto", 0.0, bank=False)
            a("priv.bet.g%d" % i, "Beteiligung " + HOLDERS[i], "Offline-Konto", 0.0, bank=False)

    def _fixed(self, n_traders: int, n_holders: int, per_holder: int) -> None:
        """What comes every month whatever the number of bookings: rents, costs, instalments, salaries, savings, taxes."""
        buy = (self.start + timedelta(45)).replace(day=20)
        for i in range(n_holders):
            for j in range(per_holder):
                key, name = "g%d" % i, self.houses[i * per_holder + j]
                price = 900000.0 + 70000.0 * (i * per_holder + j)
                owed, annuity, seller = round(price * 0.8, 2), round(price * 0.004, 2), "seller.%s.%d" % (key, j)
                self.ibans[seller] = "DE%02d%018d" % (91, 800000000000000000 + len(self.ibans))
                for k in range(self.units):
                    self.ibans["tenant.%s.%d.%d" % (key, j, k)] = "DE%02d%018d" % (92, 810000000000000000 + len(self.ibans))
                self.tx("%s.immo%d" % (key, j), buy, price, "Verkäufer", "Kauf " + name)
                self.tx(key + ".kk", buy, -round(price - owed, 2), "Verkäufer", "Anzahlung Kaufpreis " + name)
                p = {"area": key, "name": name, "account": "%s.immo%d" % (key, j), "price": price, "buy": buy, "annuity": annuity, "loan": owed}
                if j < (1 if self.small else 2):
                    vd = "%s.vd%d" % (key, j)
                    self.tx(vd, buy, -owed, "Verkäufer", "Kaufpreisstundung " + name)
                    self.loans.append({"name": "Kaufpreisdarlehen " + name, "area": key, "loan": vd, "source": key + ".kk", "seller": seller,
                                       "from": D.months_back(self.today, 5).replace(day=1), "buy": buy, "price": price})
                    p["loan_account"] = vd
                self.properties.append(p)
        for n, m in enumerate(self.month_starts()):
            self.tx("priv.giro", self.on(m, 28), 6500.0, TRADERS[0], "Gehalt %02d/%d" % (m.month, m.year), "Einnahmen\\Gehalt", "h0.kk0")
            self.tx("h0.kk0", self.on(m, 28), -6500.0, "Geschäftsführer", "Gehalt %02d/%d" % (m.month, m.year), "Betrieb\\Löhne", "priv.giro")
            self.tx("priv.giro", self.on(m, 1), -1500.0, "Hausbank", "Annuität", "Umbuchung", "priv.darl")
            self.tx("priv.darl", self.on(m, 1), 1500.0, "Hausbank", "Annuität", "Umbuchung", "priv.giro")
            self.tx("priv.darl", self.on(m, 1), -610.0, "Hausbank", "Zinsen", "Finanzierung\\Zinsen")
            self.tx("priv.giro", self.on(m, 4), -500.0, "Broker", "Sparplan", "Sparen & Anlegen\\Depot")
            self._between("priv.giro", "priv.tg", self.on(m, 2), 300.0, "Sparen")
            self.tx("priv.giro", self.on(m, 5), -96.0, "Versicherung Nord", "Privathaftpflicht", "Versicherungen\\Haftpflicht")
            for i in range(n_traders):
                key = "h%d" % i
                self._between(key + ".kk0", key + ".rl", self.on(m, 12), 1000.0 + 100 * i, "Rücklage")
                self.tx(key + ".kk0", self.on(m, 10), -round(9000.0 + 37.5 * ((n * 7 + i) % 40), 2), "Finanzamt", "Umsatzsteuer %02d/%d" % (m.month, m.year), "Steuern\\Umsatzsteuer")
                self.tx(key + ".kk0", self.on(m, 27), -round(21000.0 + 11.3 * ((n * 5 + i) % 60), 2), "Löhne", "Lohnlauf", "Betrieb\\Löhne")
            for x in range(n_holders * per_holder):
                i, j = divmod(x, per_holder)
                key, branch, p = "g%d" % i, "Vermietung\\%s\\" % self.houses[x], self.properties[x]
                if m <= p["buy"]:
                    continue
                for k in range(self.units):
                    late = 9 if (n + x + k) % 23 == 0 else 0
                    self.tx(key + ".kk", self.on(m, 3 + late), self.rent(p, k), "Mieter %d.%d" % (x, k), "Miete %02d/%d Einheit %d" % (m.month, m.year, k + 1), branch + COSTS[0],
                            "tenant.%s.%d.%d" % (key, j, k), "Dauerauftrag")
                if self.units > 1 or (n + x) % 3 == 0:
                    self.tx(key + ".kk", self.on(m, 9), -round(p["price"] * 0.0004, 2), "Hausverwaltung", "Bewirtschaftung", branch + COSTS[1])
                self.tx(key + ".kk", self.on(m, 1), -p["annuity"], "Verkäufer", "Annuität " + p["name"], "Umbuchung", "seller.%s.%d" % (key, j))
                if n % 3 == 1:
                    self.tx(key + ".kk", self.on(m, 15), -round(p["price"] * 0.0003, 2), "Stadtkasse", "Grundsteuer", branch + COSTS[3])
                if (n + x) % 6 == 2:
                    self.tx(key + ".kk", self.on(m, 18), -round(p["price"] * 0.0007, 2), "Handwerker %d" % (x % 7), "Reparatur", branch + COSTS[2])
        secs = [("Wertpapier %02d" % i, 10.0 + 37 * i, round(112.40 / (1 + i % 5), 2)) for i in range(1, 31)]
        self.portfolios["priv.depot"] = [{"name": n, "isin": "XX%010d" % (4711 + i), "quantity": q, "marketPrice": p, "marketValue": round(q * p, 2),
                                          "purchaseValue": round(q * p * 0.83, 2), "currency": "EUR", "assetClass": "ETF" if i < 3 else "Aktie"}
                                         for i, (n, q, p) in enumerate(secs)]
        self.opening["priv.depot"] = round(sum(x["marketValue"] for x in self.portfolios["priv.depot"]), 2)

    @staticmethod
    def rent(p: dict, k: int) -> float:
        return round(p["price"] * 0.0021, 0) + 10.0 * k

    def _daily(self, n_traders: int) -> None:
        """The daily business, up to the number of bookings asked for: spread evenly over the days and always of the same mix, so
        that twice the bookings are twice of everything."""
        rnd, days = self.rnd, (self.today - self.start).days + 1
        weights = [("priv", 15)] + [("h%d" % i, 50 if i == 0 else 9) for i in range(n_traders)]
        who, cum = [w[0] for w in weights], []
        for _, w in weights:
            cum.append((cum[-1] if cum else 0) + w)
        accs = {"priv": ["priv.giro", "priv.giro", "priv.giro2", "priv.karte"]}
        for i in range(n_traders):
            own = [x[0] for x in self.layout if x[0].startswith("h%d." % i)]
            accs["h%d" % i] = [k for k in own if ".kk" in k] * 3 + [k for k in own if ".fk" in k or ".kasse" in k]
        for n in range(OTHERS):
            self.ibans["other.%d" % n] = "DE%02d%018d" % (93, 820000000000000000 + n)
        private = ["%s\\%s" % (g, n) for g, names in PRIVATE[1:-1] for n in names if n != "Zinsen"]
        left = self.want - len(self.txs)
        while left > 0:
            d = self.start + timedelta(rnd.randrange(days))
            area = rnd.choices(who, cum_weights=cum)[0]
            acc, r = rnd.choice(accs[area]), rnd.random()
            nr = int(OTHERS * rnd.random() ** 2.5)                          # (a few get a lot, most a little: the first one in twenty)
            cents = rnd.randrange(100, 60000) / 100.0
            if r < 0.04 and left >= 2:                                      # a transfer within the area
                other = rnd.choice(accs[area])
                if other != acc and self.ibans.get(acc) and self.ibans.get(other):
                    before = len(self.txs)
                    self._between(acc, other, d, round(cents * 3, 2))
                    left -= len(self.txs) - before
                    continue
            if r < 0.08 and left >= 2 and n_traders > 1:                    # ... or between two companies
                a, b = rnd.sample(range(n_traders), 2)
                before = len(self.txs)
                self._between("h%d.kk0" % a, "h%d.kk0" % b, d, round(cents * 5, 2), "Verrechnung")
                left -= len(self.txs) - before
                continue
            if area == "priv":
                cat = "" if r > 0.96 else rnd.choice(private)
                self.tx(acc, d, -cents / 5, "Markt " + named(nr), "Kartenzahlung %s Beleg %d" % (d.isoformat(), nr * 7), cat, "", "Kartenzahlung")
            elif r < 0.45 and ".fk" not in acc:
                self.tx(acc, d, round(cents * 7, 2), named(nr) + " GmbH", "Rechnung %d-%05d Kundennummer %d" % (d.year, self._id % 100000, nr),
                        "Betrieb\\Umsatzerlöse", "other.%d" % nr if acc.split(".")[1][:2] == "kk" else "", "Gutschrift")
            elif rnd.random() < 0.1:                                       # a payment service: one name for a lot, now and then another category
                self.tx(acc, d, -round(cents * 1.7, 2), "Zahlungsdienst Mittelland", "Sammelbuchung %s" % d.strftime("%m.%Y"),
                        "Betrieb\\Werbung" if rnd.random() < 0.95 else rnd.choice(self.cost_paths), "other.1", "Lastschrift")
            else:
                cat = "" if r > 0.97 else rnd.choice(self.cost_paths) if r > 0.6 else "Betrieb\\" + BUSINESS[1 + nr % (len(BUSINESS) - 1)]
                self.tx(acc, d, -round(cents * 2.1, 2), named(nr) + " Lieferungen", "Rechnung %05d vom %s" % (self._id % 100000, d.strftime("%d.%m.%Y")), cat,
                        "other.%d" % nr if ".kk" in acc and nr % 3 else "", "Lastschrift" if nr % 2 else "Überweisung")
            left -= 1

    # -- for Kontor ----------------------------------------------------------------------------------------------------------
    def config(self, receipts_dir: str) -> Dict:
        cfg = D.World.config(self, receipts_dir)
        cfg["balance"]["months_back"] = 0
        cfg["cashflow"] = {"category_to_account": {"Sparen & Anlegen\\Depot": self.ref("priv.depot"), "Sparen & Anlegen\\Tagesgeld": self.ref("priv.tg")}}
        for area in sorted({p["area"] for p in cfg["real_estate"]}):          # (taxed by what was agreed: every rent of ten years matched, vat_rent.py)
            cfg["tax"].setdefault("vat", {})[area] = {"mode": "monthly", "basis": "soll"}
        return cfg

    def merged(self) -> List[dict]:
        return []

    def rental(self) -> Dict:
        return {}

    def _property(self, i: int, p: dict) -> dict:
        out = D.World._property(self, i, p)
        name = p["name"]
        out.update(name=name, category="Vermietung\\" + name)
        out["calcs"][0]["inputs"]["name"] = name
        if p.get("loan_account"):
            out["loan_accounts"] = {"Kaufpreisdarlehen": self.ref(p["loan_account"])}
        start, key, j = D.month_end(p["buy"]) + timedelta(1), p["area"], int(p["account"].rpartition("immo")[2])
        out["leases"] = [{"id": "m%d" % k, "tenant": "Mieter %d.%d" % (i, k), "start": start.strftime("%Y-%m"), "vat": "exempt" if k else "taxable",
                          "units": [{"name": "Einheit %d" % (k + 1), "kind": "commercial" if k == 0 else "housing", "area_sqm": 60 + 20 * k}],
                          "rents": [{"from": start.strftime("%Y-%m"), "net": self.rent(p, k) - 150.0, "utilities": 150.0}],
                          "payers": [{"iban": self.ibans["tenant.%s.%d.%d" % (key, j, k)], "name": "Mieter %d.%d" % (i, k)}]} for k in range(self.units)]
        out["charges"] = {"start": 1, "area": 240, "cats": {"Vermietung / %s / %s" % (name, c): {"kind": kind, "key": "area"}
                                                            for c, kind in (("Grundsteuer", "1"), ("Versicherung", "13"))}}
        return out

    def add(self, key: str, d: date, amount: float, name: str = "Nachzügler", purpose: str = "Nachgereicht", category: str = "") -> int:
        """One more booking, as a bank fetches it: in the account's list and in its balance. -> its id"""
        with self.lock:
            n = len(self.txs)
            self.tx(key, d, amount, name, purpose, category)
            assert len(self.txs) == n + 1, "a booking outside the world's days"
            acc = next(a for a in self.accounts if a["uuid"] == D.uid(key))
            acc["balance"][0][0] = round(acc["balance"][0][0] + round(amount, 2), 2)
            return self.txs[-1]["id"]

    def pack(self) -> None:
        """The bookings as MoneyMoney would hold them -- outside Kontor's memory: pickled month by month, so that what the
        service holds can be measured (.claude/tools/tempo.py). Read, added and changed as before (LargeBridge)."""
        months: Dict[str, List[dict]] = {}
        for x in self.txs:
            months.setdefault(x["bookingDate"].strftime("%Y-%m"), []).append(x)
        self.packed = {m: pickle.dumps(rows, pickle.HIGHEST_PROTOCOL) for m, rows in sorted(months.items())}
        self.txs = []

    def rows(self, since: Optional[D.datetime] = None) -> Iterator[dict]:
        """Every booking (since: those of its month and after), the packed ones first."""
        for m, raw in getattr(self, "packed", {}).items():
            if since is None or m >= since.strftime("%Y-%m"):
                yield from pickle.loads(raw)
        yield from self.txs

    def bridge(self, dry_run: bool = True, timeout: int = 0) -> "LargeBridge":
        return LargeBridge(self, dry_run)


class LargeBridge(D.Bridge):
    """As D.Bridge, its answer always the text MoneyMoney gives (read by Kontor's own way, mm_plist); what that answer takes to
    write here is counted apart (World.answering, seconds): no time of Kontor's."""

    def export_transactions(self, from_date: date, to_date: Optional[date] = None, account: Optional[str] = None, known=None) -> List[dict]:
        t0, w = time.perf_counter(), self.world
        lo, hi = D.stamp(from_date), D.stamp(to_date) if to_date else None              # (a day's local midnight, as each booking's)
        with w.lock:
            text = D.as_answer([x for x in w.rows(lo) if x["bookingDate"] >= lo and (hi is None or x["bookingDate"] <= hi) and (not account or x["accountUuid"] == account)])
        w.answering = getattr(w, "answering", 0.0) + time.perf_counter() - t0
        return D.through_kontor(text, known)

    def set_transaction(self, tx_id: int, category: Optional[str] = None) -> None:
        w = self.world
        if not self.dry_run and getattr(w, "packed", None):
            with w.lock:
                for m, raw in w.packed.items():
                    rows = pickle.loads(raw)
                    hit = next((x for x in rows if x["id"] == int(tx_id)), None)
                    if hit is not None and category is not None:
                        path = self._known(category)
                        hit["category"], hit["categoryPath"] = path.split("\\")[-1], path
                        w.packed[m] = pickle.dumps(rows, pickle.HIGHEST_PROTOCOL)
                        break
        super().set_transaction(tx_id, category)


def requests(info: dict) -> List[str]:
    """What the pages read with (GET), as they ask it -- one of each kind. info: today (ISO), the areas' keys (as in the
    report), an account, all accounts, the properties' ids."""
    y, q = info["today"][:4], urllib.parse.quote
    big, home, let = info["areas"][1], info["areas"][0], info["areas"][-1]
    out = ["/api/status", "/api/dataset", "/api/config", "/api/accounts", "/api/categories", "/api/sync", "/api/runs", "/api/receipts",
           "/api/reminders", "/api/deadlines", "/api/help", "/api/categories/unassigned?limit=300", "/api/categories/proposals", "/api/categories/doubts",
           "/api/categories/positions", "/api/categories/written", "/api/categories/conflicts", "/api/categories/outcome?wait=1&ids=1,2,3",
           "/api/transactions?limit=300", "/api/transactions?limit=300&entity=" + q(big), "/api/transactions?limit=300&q=" + q(named(42) + " GmbH"),
           "/api/transactions?limit=300&q=nirgends-zu-finden", "/api/transactions?limit=300&q=123", "/api/transactions?limit=300&year=%s&entity=%s" % (y, q(big)),
           "/api/find?q=" + q(named(42) + " GmbH"), "/api/find?q=1.200", "/api/find?q=nirgends-zu-finden",
           "/api/transactions/balance?accounts=" + info["account"], "/api/transactions/balance?accounts=" + ",".join(info["accounts"]),
           "/api/history?account=" + info["account"], "/api/price_index?area=%s&from=2016-06&to=%s-06" % (q(home), y),
           "/api/vat/rates?areas=" + ",".join(info["areas"][1:]), "/api/properties/charges?id=" + info["properties"][0],
           "/api/properties/depreciation?id=" + info["properties"][0], "/api/properties/invoices?id=" + info["properties"][0]]
    for a in (big, let):
        out += ["/api/vat?entity=%s&year=%s" % (q(a), y), "/api/tax/forms?entity=%s&year=%d" % (q(a), int(y) - 1), "/api/tax/package?entity=%s&year=%d" % (q(a), int(y) - 1)]
    out += ["/api/export/%s.xlsx?area=%s" % (k, q(big)) for k in ("balance", "cashflow", "planning", "tax", "transactions", "accounts")]
    out += ["/api/area_reports", "/api/area_report.pdf?areas=%s&period=%d&sections=summary,wealth,cash,deviations,properties,due" % (q(home + "," + big), int(y) - 1)]
    return out
