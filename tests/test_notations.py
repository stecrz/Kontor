"""One truth, every way to write it down: what happens to an investment -- a property or a company share is bought, paid for by
a loan, improved, let, written up and down, sold -- is the same whatever MoneyMoney's bookings of it are called. Each event is
booked in every way a person might choose (the bank's side with its purpose, "Umbuchung" or no category; the other side in the
offline account without one, as "Umbuchung", with the payment's own, with one of its own such as "Wertanpassung"; all put into
it in one category or apart; any names), and every place that reads the bookings -- cash flow, balance, the investment's
account, the register of its depreciation, the tax overview, its account by year -- must show the truth, known here from the
events alone. What the bookings do not say may be asked ("unclear"), never be silently wrong. All names and amounts made up."""
import os
import random
import sys
import unittest
from collections import defaultdict
from datetime import date, timedelta
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))
__import__("program")  # the program's parts on the path (src/<area>/), also when run alone

import core                                                         # noqa: E402
import fixtures as F                                                # noqa: E402
import investments                                                  # noqa: E402
import leases                                                       # noqa: E402
import report                                                       # noqa: E402
import service                                                      # noqa: E402
import tax                                                          # noqa: E402
import test_cashflow as C                                           # noqa: E402  (the module: pytest would run its cases here again)
import test_growth as G                                             # noqa: E402
import valuation                                                    # noqa: E402
import vat                                                          # noqa: E402

TODAY = C.TODAY
T = "Umbuchung"
# the accounts of the world: (cash, the asset's, its loan's) per area
MORE = {"haus": ("Haus Parkweg", "Privat", "real_estate", None, "offline"), "hdarl": ("Darlehen Parkweg", "Privat", "liabilities", None, "offline"),
        "hpk": ("Haus Parkweg GbR", "Muster GbR", "real_estate", None, "offline"), "gd": ("Darlehen GbR", "Muster GbR", "liabilities", None, "offline"),
        "bet": ("Beteiligung Alpha", "Privat", "participations", None, "offline"), "bdarl": ("Verkäuferdarlehen Alpha", "Privat", "liabilities", None, "offline"),
        "gbet": ("Beteiligung Beta", "Muster GbR", "participations", None, "offline"), "gbd": ("Verkäuferdarlehen Beta", "Muster GbR", "liabilities", None, "offline"),
        "bhaus": ("Haus Bahnweg", "Privat", "real_estate", None, "offline"), "bhd": ("Kredit Bahnweg", "Privat", "liabilities", None, "offline"),
        "anz": ("Anzahlungen", "Privat", "tangibles", None, "offline"), "ganz": ("Anzahlungen GbR", "Muster GbR", "tangibles", None, "offline"),
        "rl": ("Rücklage Parkweg", "Privat", "term_investments", None, "offline"), "grl": ("Rücklage Parkweg GbR", "Muster GbR", "term_investments", None, "offline"),
        "bar": ("Barkasse", "Privat", "other", None, "offline"),
        "ghaus": ("Objekt Bahnweg", "Muster GbR", "real_estate", None, "offline"), "ghd": ("Kredit Bahnweg GbR", "Muster GbR", "liabilities", None, "offline")}

# --- the ways to write an event down ---------------------------------------------------------------------------------------
TOPS = ("Vermietung", "Immobilien", "Immobilien & Beteiligungen", "Muster GbR\\Immobilien", "Objekte\\Zinshaus", "Beteiligungen", "Investitionen", "Kauf 2023", "Privat\\Investitionen", "Muster GbR\\Investitionen")
# the offline account's side of a payment: none, a transfer, the payment's own category, one of its own for that account
OTHER = ("none", "transfer", "same", "value")
VALUE = ("Wertanpassung", "Wertänderung", "Wertveränderung", "Neubewertung", "Bewertung", "Marktwert", "Kursgewinne", "Wertsteigerung", "Wertzuwachs",
         "Abschreibung", "AfA", "Wertverlust", "Wertberichtigung", "Aufwertung", "Zuschreibung", "Immobilienwert", "Firmenwert", "Beteiligungswert",
         "Anteilswertanpassung", "Buchwert", "Korrektur Wert", "Wertentwicklung", "Unrealisierte Gewinne")
PRICE = ("Kaufpreis", "Kauf", "Erwerb", "Kauf\\Kaufpreis", "Kaufpreis (Notaranderkonto)", "Anschaffung", "Anschaffungskosten", "Kauf 2024", "Kaufpreiszahlung", "Investitionen\\Kaufpreis",
         "Kauf/Verkauf\\Kaufpreis", "Kauf/Verkauf", "An- und Verkauf")
TOGETHER = ("Kaufpreis & Investitionen", "Kaufpreis und Modernisierung", "Investitionen", "Kauf & Ausbau", "Investitionen 2024")      # all put into it in one category
PRICE_TEXT = ("Kaufpreis laut Vertrag", "", "Überweisung", "Rate laut Vertrag", "Zahlung auf Notaranderkonto")
COSTS = ("Kaufnebenkosten", "Kaufnebenkosten\\{}", "Kauf\\{}", "Erwerbsnebenkosten", "Anschaffungsnebenkosten\\{}", "Investitionen\\Kaufnebenkosten", "Investitionen\\{}",
         "Kauf/Verkauf\\Kaufnebenkosten", "Kauf/Verkauf\\{}")
COST_KINDS = ("Notar", "Grunderwerbsteuer", "Grundbuch", "Makler")
WORKS = ("Modernisierung", "Umbau", "Ausbau", "Investitionen\\Bad", "Kernsanierung", "Investitionen\\Modernisierung", "Kauf/Verkauf\\Modernisierung", "Kauf/Verkauf\\Modernisierung/Investition")
SALE = ("Verkauf", "Verkaufserlös", "Veräußerung", "Verkauf\\Kaufpreis", "Investitionen\\Verkauf", "Kauf/Verkauf\\Verkaufspreis", "Kauf/Verkauf\\Verkauf")
SALE_COSTS = ("Verkaufskosten", "Verkauf\\Makler", "Verkauf\\Notar", "Veräußerungskosten", "Investitionen\\Verkaufskosten", "Kauf/Verkauf\\Verkaufskosten", "Kauf/Verkauf\\Verkaufsnebenkosten", "Kauf/Verkauf\\Verkauf\\Makler")
RENTS = ("Miete", "Mieteinnahmen", "Erträge", "Kaltmiete", "Einnahmen\\Miete", "Einnahmen\\Bruttomiete")
RUNNING = ("Hausgeld", "Kosten\\Verwaltung", "Grundsteuer", "Versicherung", "Kosten", "Ausgaben\\Hausgeld", "Ausgaben\\Verwaltung", "Ausgaben\\WEG/Hausgeld", "Ausgaben\\Sonstige Ausgaben")
UPKEEP = ("Instandhaltung", "Reparatur", "Kosten\\Instandhaltung", "Renovierung", "Ausgaben\\Reparatur", "Ausgaben\\Wartung & Instandhaltung")
PAID_OUT = ("Ausschüttung", "Erträge", "Dividende", "Erträge\\Ausschüttung", "Gewinnausschüttung", "Ausschüttungen", "Einnahmen\\Ausschüttung")
FEES = ("Kosten", "Kosten\\Beratung", "Steuerberatung", "Ausgaben\\Steuerberatung", "Ausgaben\\Beratung")
INTEREST = ("Zinsen", "Darlehenszinsen", "Finanzierung\\Zinsen", "Ausgaben\\Zinsen")
LOAN = (None, T, "Darlehen\\Auszahlung", "Darlehen", "Tilgung")


class Case:
    """The bookings of one life of an investment and what they must come to. style: how each kind of event is written (Style)."""

    def __init__(self, kind, area, style, rnd):
        self.kind, self.area, self.s, self.rnd = kind, area, style, rnd
        gbr = area == "Muster GbR"
        self.bank = "kk" if gbr else "giro"
        self.asset, self.loan = {("property", False): ("haus", "hdarl"), ("property", True): ("hpk", "gd"),
                                 ("share", False): ("bet", "bdarl"), ("share", True): ("gbet", "gbd")}[(kind, gbr)]
        self.name = "Parkweg" if kind == "property" else "Alpha"
        self.branch = style["top"] + "\\" + self.name
        self.txs, self.n, self.lent, self.back = [], 0, 0.0, set()
        self.items = []                              # assets entered by hand in its register
        self.dep = {}                                # ... its other settings
        self.more = {}                               # further settings of the property (accounts ...)
        self.second = None                           # another property beside it: what must come out for it
        self.names = {}                              # its categories under other names, anywhere in the tree (called): old path -> new
        self.links = {}                              # ... the property's (investment's) categories then: its branch, further ones
        self.follow = False                          # ... renamed in MoneyMoney after the settings were made (nothing chosen)
        self.want = defaultdict(float)              # the investment's lines
        self.flow = defaultdict(float)              # the cash flow's sections
        self.value = self.debt = 0.0
        self.kinds = {}                             # booking -> what it was for the register, and whether its words say so
        self.moved = []                             # ... what the bank paid itself (no payment of yours): (booking, amount, what it was)
        self.roles = {}                             # an account's position where it is another than its usual one
        self.returned = set()                       # paying somebody back what he paid for you (advanced): its bookings
        self.years = defaultdict(float)             # rent, costs and interest by the year they were paid in, for the tax

    def add(self, key, day, amount, cat=None, **extra):
        self.n += 1
        cat = self.s["moves"] if cat == T else cat
        self.txs.append((self.n, key, day, round(amount, 2), dict(extra, **({"cat": cat} if cat else {}))))
        return self.n

    def under(self, name):
        return self.branch + "\\" + name

    def pay(self, day, amount, cat, booked=False, other=None, **extra):
        """A payment from (to) the bank, and -- booked -- its other side in the asset's account, as the style writes it."""
        i = self.add(self.bank, day, amount, cat, **extra)
        if booked:
            self.add(self.asset, day + timedelta(days=self.s["gap"]), -amount, self.other(cat, other))
            self.value = round(self.value - amount, 2)
        return i

    def other(self, cat, how=None):
        how = how or self.s["other"]
        return {"none": None, "transfer": T, "same": cat, "value": self.s["value"]}[how]

    # --- the events ---
    def start_money(self, day, amount):
        self.add(self.bank, day, amount, ("Muster GbR\\" if self.s["tree"] else "") + "Gesellschafter\\Einlagen" if self.area == "Muster GbR" else self.own("Gehalt", True))
        self.flow["financing" if self.area == "Muster GbR" else "operating"] += amount

    def loan_out(self, day, amount):
        self.add(self.bank, day, amount, self.s["loan"], name="Hausbank")
        self.add(self.loan, day, -amount, T if self.s["loan_other"] == "transfer" else self.s["loan"] if self.s["loan_other"] == "same" else None)
        self.want["drawdown"] += amount
        self.flow["financing"] += amount
        self.debt = round(self.debt + amount, 2)

    def loan_direct(self, day, amount):
        """The bank pays the seller (the seller waits for the rest): booked on the loan and on the asset, no money of yours moves."""
        a, b = self.s["direct"]
        cats = {"none": None, "transfer": T, "price": self.under(self.s["price"]), "value": self.s["value"]}
        i = self.add(self.loan, day, -amount, cats[a])
        if self.s["one_booking"]:                    # (the asset's account shows the loan's part and yours as one booking: buy)
            self.lent = amount
        else:
            i = self.add(self.asset, day + timedelta(days=self.s["gap"]), amount, cats[b])
        self.want["drawdown"] += amount
        self.want["price"] -= amount
        self.value, self.debt = round(self.value + amount, 2), round(self.debt + amount, 2)
        self.moved.append((i, amount, "price"))

    def buy(self, day, amount):
        cat = {"purpose": self.under(self.s["price"]), "together": self.under(self.s["together"]), "transfer": T, "none": None}[self.s["buy"]]
        said = dict(name="Verkäufer", purpose=self.s["price_text"])
        if self.lent:                                # (the whole price in the asset's account at once: the loan's part and yours)
            i = self.add(self.bank, day, -amount, self.under(self.s["price"]), **said)
            self.add(self.asset, day + timedelta(days=self.s["gap"]), amount + self.lent, self.other(self.under(self.s["price"])))
            self.value, self.lent = round(self.value + amount, 2), 0.0
        else:
            i = self.pay(day, -amount, cat, booked=self.s["price_booked"] or cat in (None, T), **said)
        self.want["price"] -= amount
        self.flow["investing"] -= amount
        self.kinds[i] = ("price", amount)

    def costs(self, day, amount, what):
        """What buying it cost: under a category of its own, in the one for all put into it, or without one, booked in the account."""
        how = self.s["costs"]
        if how == "transfer" and not self.s["costs_booked"]:
            how = "purpose"
        cat = {"purpose": self.under(self.s["cost"].format(what)), "together": self.under(self.s["together"]), "transfer": T}[how]
        names = {"Notar": ("Notarin Beispiel", "Kostenrechnung Kaufvertrag"), "Grunderwerbsteuer": ("Finanzamt Musterstadt", "Grunderwerbsteuer"),
                 "Grundbuch": ("Justizkasse", "Grundbuch Eintragung"), "Makler": ("Makler Muster", "Courtage"), "Anwalt": ("Kanzlei Muster", "Beratung Kauf")}
        i = self.pay(day, -amount, cat, booked=self.s["costs_booked"], name=names[what][0], purpose=names[what][1])
        self.want["purchase_costs"] -= amount
        self.flow["investing"] -= amount
        self.kinds[i] = ("acq", amount)

    def improve(self, day, amount):
        how = self.s["work"]
        if how == "transfer" and not self.s["work_booked"]:
            how = "purpose"
        cat = {"purpose": self.under(self.s["works"]), "together": self.under(self.s["together"]), "transfer": T}[how]
        name, text = self.s["work_text"]
        i = self.pay(day, -amount, cat, booked=self.s["work_booked"], name=name, purpose=text)
        self.want["price"] -= amount
        self.flow["investing"] -= amount
        self.kinds[i] = ("building", amount)

    def adjust(self, day, amount):
        """Its value written up or down in its account: a change in value, whatever it is called."""
        cat = {"none": None, "transfer": T, "value": self.s["value"], "branch": self.under(self.s["value"])}[self.s["adjust"]]
        self.add(self.asset, day, amount, cat, purpose=self.s["adjust_text"])
        self.value = round(self.value + amount, 2)

    def earn(self, day, amount, cat, line="income", **extra):
        i = self.add(self.bank, day, amount, self.under(cat), **extra)
        self.want["earned"] += amount
        self.flow["investing" if self.kind == "share" and line == "income" else "operating"] += amount
        self.years[day.year] += amount
        if line == "upkeep":
            self.kinds[i] = ("repair", -amount)
        elif line == "costs" and amount < 0:
            self.kinds[i] = ("expense", -amount)

    def paid_out(self, day, amount):
        """A distribution: income -- where its account shows it leaving, its value falls by it."""
        cat = self.under(self.s["paid_out"])
        self.pay(day, amount, cat, booked=self.s["paid_out_booked"], name="Alpha GmbH", purpose="Gewinnausschüttung")
        self.want["earned"] += amount
        self.flow["investing"] += amount

    def own(self, cat, income):
        """A category of the area itself: as it is, or in a tree of its own per area ("Muster GbR / Ausgaben / Buchhaltung")."""
        return "%s\\%s\\%s" % (self.area, "Einnahmen" if income else "Ausgaben", cat) if self.s["tree"] else cat

    def beside(self, day, rnd):
        """What else goes on in the area: income and costs of its own that belong to no investment, and a second property under the
        same group, with its account and its loan, bought on the same day -- none of it may touch this one's figures."""
        r = lambda lo, hi: round(rnd.uniform(lo, hi), 2)
        how = self.s["beside"]
        if how in ("general", "both"):
            for cat, name, text, sign in (("Verwaltung\\Buchhaltung", "Kanzlei Muster", "Buchführung", -1), ("Bankgebühren", "Hausbank", "Kontoführung", -1),
                                          ("Versicherungen", "Muster Versicherung", "Rechtsschutz", -1), ("Sonstige Einnahmen", "Muster GmbH", "Vergütung", 1)):
                a = sign * r(20, 900)
                cat = self.own(cat, sign > 0)
                self.add(self.bank, day + timedelta(days=rnd.randrange(200)), a, cat, name=name, purpose=text)
                self.flow["operating"] += a
        if how in ("second", "both"):
            house, loan = ("bhaus", "bhd") if self.area == "Privat" else ("ghaus", "ghd")
            under = self.s["top"] + "\\Bahnweg\\"
            lent, price, cost, work, rent, run = r(30000, 90000), r(100000, 200000), r(500, 9000), r(3000, 9000), r(500, 1500), r(50, 400)
            self.add(loan, day, -lent, T)
            self.add(self.bank, day, lent, T, name="Hausbank", purpose="Auszahlung")
            how = rnd.choice((under + "Kaufpreis", T, None))
            self.add(self.bank, day, -price, how, name="Verkäuferin", purpose="Kaufpreis")
            self.add(house, day, price, rnd.choice((how, T, None)))
            self.add(self.bank, day + timedelta(days=12), -cost, under + "Kaufnebenkosten", name="Notarin Beispiel", purpose="Kaufvertrag")
            self.add(self.bank, day + timedelta(days=90), -work, under + "Modernisierung", name="Bau Muster GmbH", purpose="Bad")
            self.add(self.bank, day + timedelta(days=45), rent, under + "Miete", name="Mieterin Beispiel", purpose="Miete")
            self.add(self.bank, day + timedelta(days=50), -run, under + "Kosten\\Hausgeld", name="Verwaltung Muster", purpose="Abschlag")
            self.flow["financing"] += lent
            self.flow["investing"] -= price + cost + work
            self.flow["operating"] += rent - run
            self.second = {"account": MORE[house][0], "loan": MORE[loan][0], "category": self.s["top"] + "\\Bahnweg", "price": -(price + work), "costs": -cost,
                           "earned": rent - run, "base": (price + cost) * 0.5 + work}

    def interest_once(self, day, amount):
        """The interest of a year paid at once: from the bank under its category alone, or charged on the loan and paid to it."""
        how = self.s["interest_once"]
        cat = self.under(self.s["interest"])
        if how == "bank":
            self.add(self.bank, day, -amount, cat, name="Hausbank", purpose="Zinsen für das Jahr")
        else:
            self.add(self.loan, day, -amount, cat if how == "said" else None, purpose="Zinsen für das Jahr")
            self.add(self.bank, day, -amount, T if how != "none" else None, name="Hausbank", purpose="Lastschrift Darlehen")
            self.add(self.loan, day, amount, T if how == "transfer" else None)
        self.want["interest"] -= amount
        self.flow["financing"] -= amount
        self.years[day.year] -= amount

    def rate(self, day, amount, interest):
        how = self.s["rate"]
        cat = {"none": None, "transfer": T, "repayment": "Darlehen\\Tilgung", "own": self.under("Tilgung")}[how]
        self.add(self.loan, day, -interest, {"none": None, "own": self.under(self.s["interest"]), "area": self.s["interest"]}[self.s["interest_cat"]], purpose="Zinsen")
        self.add(self.bank, day, -amount, cat, name="Hausbank", purpose="Rate")
        self.add(self.loan, day, amount, {"none": None, "transfer": T, "same": cat}[self.s["loan_other"]])
        self.want["interest"] -= interest
        self.years[day.year] -= interest
        self.want["repayment"] -= amount - interest
        self.flow["financing"] -= amount
        self.debt = round(self.debt + interest - amount, 2)

    def sell(self, day, amount, cost):
        self.adjust(day - timedelta(days=1), round(amount - self.value, 2))
        cat = self.under(self.s["price"] if self.s["sale_same"] and self.s["buy"] == "purpose" else self.s["sale"])
        self.back = {self.pay(day, amount, cat, booked=True, name="Käufer", purpose="Kaufpreis")}
        self.want["proceeds"] += amount
        self.flow["investing"] += amount
        self.back.add(self.add(self.bank, day + timedelta(days=5), -cost, self.under(self.s["sale_cost"]), name="Makler Muster", purpose="Courtage Verkauf"))
        self.want["sale_costs"] -= cost
        self.flow["investing"] -= cost

    @property
    def said(self):
        """What each category below its own was used for: "put" (into it, or back from it), "value" (its worth alone), "runs"."""
        out, back = {}, {v: k for k, v in self.names.items()}      # (by the names of the notation it was written in)
        for i, key, _, _, extra in self.txs:
            cat = report.norm_cat(back.get(extra.get("cat"), extra.get("cat")) or "")
            if i in self.returned:
                continue
            if key == self.asset and cat == report.norm_cat(self.s["value"]):       # (its worth alone, in a category of its own)
                out[cat] = "value"
            if not cat.startswith(report.norm_cat(self.branch) + " / "):
                continue
            if self.kinds.get(i, ("",))[0] in ("price", "acq", "building") or i in self.back:
                out[cat] = "put"
            elif key == self.asset:
                out.setdefault(cat, "value")
            elif key in (self.bank, "kap", "kredit"):
                out[cat] = "runs"
        return out

    # --- the settings and what comes out ---
    def config(self):
        out = self.plain()
        if not self.names:
            return out
        if self.follow:                              # (Kontor follows each category by MoneyMoney's own id)
            ids = lambda paths: [{"uuid": "K%d" % n, "path": p} for n, p in enumerate(paths)]
            old, back = sorted(self.names), {v: k for k, v in self.names.items()}
            roles = {k: v[2] for k, v in C.ACCOUNTS.items()}
            was = core.merged_config(dict({"balance": {"roles": roles}}, **out))
            before = C.make_ledger([(i, key, day, a, dict(x, cat=back[x["cat"]]) if x.get("cat") else x) for i, key, day, a, x in self.txs])
            top = [b for b, x in self.links.items() if x.get("category") or x["categories"][0].startswith("Ast")]
            now = [self.names[p] for p in old] + ["Ast %d" % list(self.links).index(b) for b in top]
            if all(n.startswith("Ast") for n in now[len(old):]) and len(now) > len(old):
                old = old + top
            got = core.follow_categories(was, ids(old), ids(now[:len(old)]), core.booked_sides(before, was))
            return got if got is not None else out
        out.setdefault("cashflow", {})["positions"] = {self.names[p]: self.purpose(p) for p in self.names if self.purpose(p)}
        for x in out["real_estate"] + out.get("investments", []):
            branch = x.pop("category", None) or x["categories"][0]
            x.update(self.links[branch])
        return out

    def purpose(self, path):
        """What a category of the usual notation (BASE) is for, as you would choose it under Cashflow-Positionen."""
        for name, what in PURPOSE.items():
            if path == name or path.endswith("\\" + name) or ("\\" + name + "\\") in "\\" + path:
                return what
        return None

    def plain(self):
        area = "m" if self.area == "Muster GbR" else "p"
        cat = self.branch
        out = {"areas": C.LegalForms.areas(self.s["form"])}
        if self.s["position"]:                       # (your own choice for the branch above: its default, never for the purchase)
            out["cashflow"] = {"positions": {self.s["top"]: self.s["position"]}}
        out["real_estate"] = []
        if self.kind == "property":
            out["real_estate"] = [{"id": "p1", "name": self.name, "area": area, "category": cat, "property_account": MORE[self.asset][0],
                                   "loan_accounts": {"Bank": MORE[self.loan][0]}, "depreciation": dict({"share": 75, "completed": 1990, "items": self.items}, **self.dep), **self.more}]
        else:
            out["investments"] = [{"id": "iv1", "name": self.name, "kind": "participation", "area": area, "accounts": [MORE[self.asset][0]],
                                   "loans": [MORE[self.loan][0]], "categories": [cat]}]
        if self.second:
            out["real_estate"].append({"id": "p2", "name": "Bahnweg", "area": area, "category": self.second["category"], "property_account": self.second["account"],
                                       "loan_accounts": {"Bank": self.second["loan"]}, "depreciation": {"share": 50, "completed": 1990}})
        return out


# what each category of the usual notation is for (longest names first), and names that say something else, or nothing
PURPOSE = {"Kaufpreis & Investitionen": "invested", "Kaufnebenkosten": "purchase_costs", "Kaufpreis": "purchase_price", "Modernisierung": "improvement",
           "Aufstockung": "purchase_price", "Miete": "rent", "Hausgeld": "hoa", "Instandhaltung": "upkeep", "Zinsen": "loan_interest", "Tilgung": "repayment",
           "Verkaufskosten": "sale_costs", "Verkauf": "sale", "Wertanpassung": "value", "Ausschüttung": "capital_income", "Umbuchung": "transfer",
           "Buchhaltung": "administration", "Bankgebühren": "administration", "Versicherungen": "insurance", "Sonstige Einnahmen": "other_income",
           "Gehalt": "work_income", "Einlagen": "partners", "Entnahmen": "partners", "Auslagen": "advances", "Kosten": "other_expenses"}
MISLEADING = ("Kaufpreis", "Miete", "Notar", "Hausgeld", "Rücklage", "Kaution", "Zinsen", "Tilgung", "Verkauf", "Umsatzsteuer", "Wertanpassung", "Ausschüttung", "Modernisierung",
              "Umbuchung", "Gehalt", "Spenden", "Steuern", "Einbauküche", "Investitionen", "Einlagen", "Maklerkosten", "Abschreibung", "Lebenshaltung", "Reparatur", "Einnahmen",
              "Dividende", "Versicherung", "Beteiligung", "Darlehen", "Vermietung", "Immobilien", "Sonstiges", "Kosten", "Auslagen")


def called(case, rnd, layout):
    """The case with every category under another name: one that says nothing ("Topf 7") or something else (the rent under
    "Kaufpreis") -- layout: "below" (below the property's own branch, itself renamed), "flat" (all side by side, no tree at all),
    "spread" (anywhere, in folders that mean nothing). What each is for stands in the settings alone."""
    used = sorted({x[4]["cat"] for x in case.txs if x[4].get("cat")})
    wrong = rnd.sample(MISLEADING, len(MISLEADING))
    new, branches = {}, [case.branch] + ([case.second["category"]] if case.second else [])
    for n, p in enumerate(used):
        name = "%s %d" % (rnd.choice(("Topf", "XY", "Neu", wrong[n % len(wrong)])), n) if rnd.random() < 0.6 or n >= len(wrong) else wrong[n]
        b = next((b for b in branches if p.startswith(b + "\\")), None)
        if layout == "below" and b:
            new[p] = "Ast %d\\%s" % (branches.index(b), name)
        elif layout == "spread":
            new[p] = "\\".join(rnd.sample(("Allerlei", "Kaufpreis Ordner", "Kosten und mehr", "Sammlung", "Miete alt"), rnd.randint(0, 2)) + [name])
        else:
            new[p] = name
    for n, b in enumerate(branches):
        mine = [new[p] for p in used if p.startswith(b + "\\")]
        inv = case.kind == "share" and n == 0
        case.links[b] = {"categories": mine} if inv else {"category": "Ast %d" % n} if layout == "below" else {"categories": mine}
        if inv and layout == "below":
            case.links[b] = {"categories": ["Ast %d" % n]}
    case.names = new
    case.txs = [(i, key, day, amount, dict(x, cat=new[x["cat"]]) if x.get("cat") else x) for i, key, day, amount, x in case.txs]
    return case


def read(case):
    """Every place's reading of a case: the datasets by area name, the investment, the property's register and its tax lines."""
    led = C.make_ledger(case.txs)
    roles = dict({k: v[2] for k, v in C.ACCOUNTS.items()}, **case.roles)
    config = core.merged_config(dict({"balance": {"roles": {C.ACCOUNTS[k][0]: r for k, r in roles.items()}}}, **case.config()))
    areas = core.bereiche_for(led, config)
    dss = {str(b["id"]): report.build_dataset(led, config, {}, TODAY, b, roles) for b in areas}
    regs = {}
    overview = tax.build_tax(led, config, TODAY, areas, roles, registers=regs)
    invs = {i["name"]: i for i in investments.build(led, config, dss, areas, roles, overview)}
    inv = invs[case.name]
    case.next_door = (invs.get("Bahnweg"), regs.get("p2"))
    named = {b["name"]: dss[str(b["id"])] for b in areas}
    ent = next(e for e in overview["entities"] if e["name"] == case.area)
    link = config["real_estate"][0] if case.kind == "property" else {}
    label = report.norm_cat(link.get("category") or "").split(" / ")[-1] or case.name
    objs = {int(y): (d.get("properties_list") or {}).get(label) or {} for y, d in ent["years"].items()}
    case.seen = (led, config, roles)
    return named, inv, regs.get("p1"), objs


class Notations(C.Reconciles):
    """Every notation reads as the truth (check)."""

    def check(self, case):
        with mock.patch.dict(C.ACCOUNTS, MORE):
            data, inv, reg, objs = read(case)
        ds = data[case.area]
        self.assertAddsUp({case.area: ds}, allow=("ue_unterwegs",))       # (paid on the 31st, booked in the asset's account on the 1st: named)
        near = lambda got, want, what: self.assertAlmostEqual(got, round(want, 2), 2, what)
        # the cash flow: rent and costs, what was put in and came back, the loan -- each in its section, nothing left unclear
        sums = defaultdict(float)
        for s in ds["cashflow"]["sections"]:
            for z in s["rows"]:
                sums["operating" if s["name"] in ("income", "expenses") else s["name"]] += sum(z["amounts"].values())
        self.assertEqual(round(sums["unclear"], 2), 0, "cash flow: unclear")
        if case.roles:                                       # (what the company is owed stands under investing)
            sums["investing"], sums["financing"] = 0.0, sums["investing"] + sums["financing"]
            case.flow["investing"], case.flow["financing"] = 0.0, case.flow["investing"] + case.flow["financing"]
        for k in ("operating", "investing", "financing"):
            near(sums[k], case.flow[k], "cash flow: " + k)
        # the investment's account
        got = {k: inv["lines"][k]["total"] for k in investments.CASH}
        near(got["income"] + got["costs"], case.want["earned"], "investment: income and costs")
        near(got["price"] + got["purchase_costs"], case.want["price"] + case.want["purchase_costs"], "investment: paid for it")
        if case.s["costs"] == "purpose":                     # (the categories say what was what)
            near(got["purchase_costs"], case.want["purchase_costs"], "investment: purchase costs")
        for k in ("proceeds", "sale_costs", "interest"):
            near(got[k], case.want[k], "investment: " + k)
        near(got["drawdown"] + got["repayment"], case.want["drawdown"] + case.want["repayment"], "investment: loan")
        self.assertEqual((inv["value"], inv["debt"]), (case.value, case.debt), "investment: value and debt")
        near(inv["result"], case.value - case.debt + sum(case.want.values()), "investment: result")
        if case.kind == "property":
            self.check_register(case, reg)
            self.check_calculation(case)
            for y, o in objs.items():                       # (by the year each was paid in, § 11 EStG: also a whole year's at once)
                near(o.get("income_sum", 0) + o.get("deductible_costs", 0) + o.get("loan_interest", 0), case.years[y], "tax: rent, costs, interest %s" % y)
        self.check_categories(case)
        if case.second:
            inv2, reg2 = case.next_door
            got = {k: inv2["lines"][k]["total"] for k in investments.CASH}
            near(got["price"], case.second["price"], "second property: price")
            near(got["purchase_costs"], case.second["costs"], "second property: purchase costs")
            near(got["income"] + got["costs"], case.second["earned"], "second property: income and costs")
            self.assertAlmostEqual(reg2["building"]["cost"], case.second["base"], msg="second property: register", delta=0.03)
        return data, inv, reg, objs

    def check_calculation(self, case):
        """What the calculation is compared with (its years, planned and actual): rent, costs and interest of each year, no payment
        for the property itself, no change in its value -- what you owe as it stands."""
        led, config, roles = case.seen
        soll = {"rent": 0.0, "costs": 0.0, "reserve": 0.0, "interest": 0.0, "remaining_debt": 0.0}
        with mock.patch.dict(C.ACCOUNTS, MORE):
            got = core.immo_soll_ist(led, config, config["real_estate"][0], {"years": [dict(soll, year=y) for y in (2024, 2025, 2026)]}, roles, TODAY)
        self.assertTrue(got, "calculation: no year")
        for g in got:
            self.assertAlmostEqual(g["rent_actual"] + g["costs_actual"] + g["interest_actual"], round(case.years[g["year"]], 2), 2, "calculation: %s" % g["year"])
        self.assertAlmostEqual(got[-1]["remaining_debt_actual"], case.debt, 2, "calculation: debt")

    def check_categories(self, case):
        """Categories -> cash flow positions says of each category what the cash flow makes of it: what was put into the investment,
        its sale and its value written up or down are never rent, income or a cost; the rest never the investment."""
        led, config, _ = case.seen
        with mock.patch.dict(C.ACCOUNTS, MORE):
            seen = {c["path"]: c for c in core.positions_overview(led, config, [], TODAY)["categories"]}
        for path, what in case.said.items():
            c = seen[report.norm_cat(case.names.get(path.replace(" / ", "\\"), path))]
            counts = report.PURPOSES.get(c["own"], (c["own"],))[0] or c["proposal"]
            if what in ("put", "value"):
                self.assertEqual(counts, "saving", "categories: %s" % path)
                self.assertTrue(c["purchase"] or what == "value", "categories: %s is a purchase or a sale" % path)
            else:
                self.assertNotEqual(counts, "saving", "categories: %s" % path)
                self.assertFalse(c["purchase"], "categories: %s is no purchase" % path)
            self.assertNotIn("mixed", c, "categories: %s stands out" % path)

    def check_register(self, case, reg):
        """Each payment for the property is in its register once, as what it was -- or marked unclear, for you to say."""
        by_id = {b["id"]: b for b in reg["bookings"]}
        self.assertEqual(len(by_id), len(reg["bookings"]), "register: a booking twice")
        pool = {"price": 0.0, "acq": 0.0, "building": 0.0}
        unclear = False
        for i, (kind, amount) in list(case.kinds.items()) + [(i, (k, a)) for i, a, k in case.moved]:
            b = by_id.get(i)
            self.assertIsNotNone(b, "register: booking %s (%s) is missing" % (i, kind))
            same = {"price": ("price",), "acq": ("acq", "price")}.get(kind, (kind,))      # (price and closing costs: written off alike)
            if b["default"] not in same:
                self.assertTrue(b["unclear"], "register: %s read as %s, unasked" % (kind, b["default"]))
                unclear = True
            if kind in pool:
                pool[kind] += amount
        if not unclear:
            cost = (pool["price"] + pool["acq"]) * 0.75 + pool["building"]
            # (each payment over a year after the transfer is split, and rounded, by itself: half a cent each)
            self.assertAlmostEqual(reg["building"]["cost"], cost, msg="register: cost of the building", delta=0.03)
            self.assertAlmostEqual(reg["land"], (pool["price"] + pool["acq"]) * 0.25, msg="register: land", delta=0.03)
        hints = {h["kind"] for h in reg["hints"]}
        self.assertNotIn("from_calc", hints)


def life(kind, area, style, rnd, sold=False):
    """The same events every time (amounts and days by rnd), written as the style says."""
    c = Case(kind, area, style, rnd)
    r = lambda lo, hi: round(rnd.uniform(lo, hi), 2)
    d = date(2024, 2, 5) + timedelta(days=rnd.randrange(20))
    c.start_money(d - timedelta(days=20), 900000.0)
    c.loan_out(d - timedelta(days=2), r(80000, 150000))
    if style["direct"]:
        c.loan_direct(d, r(40000, 120000))
    whole = r(150000, 300000)
    if style["stages"] == "deposit":                 # (a part first, the rest at the transfer)
        c.buy(d, round(whole * 0.1, 2))
        c.buy(d + timedelta(days=30), round(whole * 0.9, 2))
    else:
        c.buy(d, whole)
    if style["beside"]:
        c.beside(d, rnd)
    kinds = COST_KINDS if kind == "property" else ("Notar", "Anwalt")
    for k, what in enumerate(kinds):
        c.costs(d + timedelta(days=5 + 9 * k), r(500, 15000), what)
    if kind == "property":
        c.earn(d + timedelta(days=40), r(900, 2000), style["rent"], name="Mieter Muster", purpose="Miete")
        if style["late"]:                            # (nothing collected for months, then all of it at once -- in the next year)
            c.earn(date(2025, 3, 14), -r(2000, 5000), style["running"], "costs", name="Verwaltung Muster", purpose="Nachforderung 03/2024 bis 02/2025")
            c.earn(date(2025, 4, 3), r(5000, 9000), style["rent"], name="Mieter Muster", purpose="Miete 10/2024 bis 04/2025")
        else:
            c.earn(d + timedelta(days=41), -r(100, 400), style["running"], "costs", name="Verwaltung Muster", purpose="Abschlag")
        c.earn(d + timedelta(days=60), -r(200, 900), style["upkeep"], "upkeep", name="Handwerk Muster", purpose="Rechnung")
        c.improve(d + timedelta(days=style["work_after"]), r(20000, 60000))
    else:
        c.improve(d + timedelta(days=200), r(5000, 30000))
        c.paid_out(d + timedelta(days=150), r(1000, 9000))
        c.earn(d + timedelta(days=160), -r(100, 900), style["fee"], "costs", name="Kanzlei Muster", purpose="Beratung")
    for k in range(3):
        c.rate(d + timedelta(days=45 + 30 * k), r(900, 1500), r(100, 300))
    if style["stages"] == "more":                    # (more of it bought a year later, with costs of its own)
        c.buy(date(2025, 2, 11), r(20000, 90000))
        c.costs(date(2025, 2, 20), r(500, 3000), kinds[0])
    c.interest_once(date(2024, 12, 30) if style["late"] else date(2024, 11, 5), r(500, 1500))
    c.adjust(date(2024, 12, 31), r(-9000, 20000))
    c.adjust(date(2025, 6, 30), -r(100, 900))
    if sold:
        c.sell(date(2025, 9, 10), r(200000, 500000), r(1000, 9000))
    return c


BASE = {"top": "Vermietung", "form": "asset_partnership", "gap": 0, "other": "none", "value": "Wertanpassung", "buy": "purpose", "price": "Kaufpreis",
        "together": "Kaufpreis & Investitionen", "cost": "Kaufnebenkosten\\{}", "costs": "purpose", "costs_booked": False, "work": "purpose", "works": "Modernisierung",
        "work_booked": False, "work_text": ("Bau Muster GmbH", "Modernisierung Bad"), "adjust": "none", "adjust_text": "Wertanpassung", "rent": "Miete",
        "running": "Hausgeld", "upkeep": "Instandhaltung", "paid_out": "Ausschüttung", "paid_out_booked": False, "fee": "Kosten", "rate": "none",
        "interest": "Zinsen", "interest_cat": "none", "loan": None, "loan_other": "none", "direct": None, "sale": "Verkauf", "sale_same": False,
        "sale_cost": "Verkaufskosten", "price_text": "Kaufpreis laut Vertrag", "price_booked": True, "stages": "", "one_booking": False, "late": False,
        "work_after": 200, "interest_once": "bank", "position": "", "beside": "", "moves": T, "tree": False}
# every value of every way to write something (each alone, on the usual notation; a random world mixes them)
WAYS = {"top": TOPS, "form": ("asset_partnership", "trading_partnership", "corporation"), "gap": (0, 1, 3), "other": OTHER, "value": VALUE,
        "buy": ("purpose", "together", "transfer", "none"), "price": PRICE, "together": TOGETHER, "cost": COSTS, "costs": ("purpose", "together", "transfer"),
        "costs_booked": (False, True), "work": ("purpose", "together", "transfer"), "works": WORKS, "work_booked": (False, True),
        "work_text": (("Bau Muster GmbH", "Modernisierung Bad"), ("Elektro Muster", "Rechnung 4711"), ("Muster Haustechnik", ""), ("Sanitär Muster", "Abschlag 2 Umbau")),
        "adjust": ("none", "transfer", "value", "branch"), "adjust_text": ("Wertanpassung", "", "Neuer Wert laut Gutachten", "Zuschreibung 2024"),
        "rent": RENTS, "running": RUNNING, "upkeep": UPKEEP, "paid_out": PAID_OUT, "paid_out_booked": (False, True), "fee": FEES,
        "rate": ("none", "transfer", "repayment", "own"), "interest": INTEREST, "interest_cat": ("none", "own", "area"), "loan": LOAN,
        "loan_other": ("none", "transfer", "same"),
        "direct": (None, ("none", "none"), ("transfer", "transfer"), ("none", "transfer"), ("transfer", "none"), ("transfer", "price"), ("price", "price"),
                   ("none", "price"), ("none", "value"), ("transfer", "value")),
        "sale": SALE, "sale_same": (False, True), "sale_cost": SALE_COSTS, "price_text": PRICE_TEXT, "price_booked": (True, False),
        "stages": ("", "deposit", "more"), "one_booking": (False, True), "late": (False, True), "work_after": (200, 20, 400),
        "interest_once": ("bank", "none", "transfer", "said"), "beside": ("", "general", "second", "both"),
        "moves": (T, "Muster GbR\\Umbuchung", "Umbuchungen", "Privat\\Umbuchung"), "tree": (False, True), "position": ("", "rental", "property_costs")}
SHARE_TOPS = ("Beteiligungen", "Immobilien & Beteiligungen", "Investitionen", "Firmen", "Muster Holding", "Privat\\Investitionen", "Muster GbR\\Investitionen")


def usable(kind, style):
    """A combination a person could have written: what the asset's account does not show needs its purpose."""
    s = dict(style)
    if s["one_booking"]:
        s["direct"] = s["direct"] or ("none", "none")
        s["buy"], s["price_booked"] = "purpose", True
    if kind == "share":
        s["position"] = ""
        if s["top"] not in SHARE_TOPS:
            s["top"] = "Beteiligungen"
        s["works"], s["work_text"] = "Kaufpreis" if s["price"] == "Kauf\\Kaufpreis" else "Aufstockung", ("Alpha GmbH", "Kapitalerhöhung")
        s["cost"] = s["cost"] if "{}" not in s["cost"] or "Kauf" in s["cost"] else "Kaufnebenkosten\\{}"
    return s


class EveryWay(Notations):
    """Each way alone (the matrix): a wrong reading names the way it was written."""

    def test_each_way_of_writing_it(self):
        for kind in ("property", "share"):
            for area in ("Privat", "Muster GbR"):
                for way, values in WAYS.items():
                    for value in values:
                        for sold in (False, True):
                            style = usable(kind, {**BASE, "top": "Vermietung" if kind == "property" else "Beteiligungen", way: value})
                            if way == "together":
                                style.update(buy="together", costs="together", work="together")
                            with self.subTest(kind=kind, area=area, way=way, value=value, sold=sold):
                                self.check(life(kind, area, style, random.Random(7), sold))


class Around(C.Reconciles):
    """What stands beside the payments for a property -- money paid back, a reserve, a down payment by way of another account, an
    account two properties share, several loans, a loan of yours for something else -- is never taken for its price, its sale or
    a second payment: the register comes to the truth, or asks."""

    def register(self, case, which="p1"):
        with mock.patch.dict(C.ACCOUNTS, MORE):
            roles = {k: v[2] for k, v in C.ACCOUNTS.items()}
            led = C.make_ledger(case.txs)
            config = core.merged_config(dict({"balance": {"roles": roles}}, **case.config()))
            regs = {}
            tax.build_tax(led, config, TODAY, core.bereiche_for(led, config), roles, registers=regs)
            return regs.get(which)

    def case(self, rnd, **ways):
        s = {way: rnd.choice(values) for way, values in WAYS.items()}
        s.update(dict({"beside": rnd.choice(("", "general")), "direct": None, "one_booking": False}, **ways))
        area = rnd.choice(("Privat", "Muster GbR"))
        return life("property", area, usable("property", s), rnd)

    def asked(self, reg, ids):
        return {b["id"] for b in reg["bookings"] if b["unclear"]} & set(ids)

    def same(self, reg, building, land, what):
        self.assertAlmostEqual(reg["building"]["cost"], building, msg=what + ": building", delta=0.05)
        self.assertAlmostEqual(reg["land"], land, msg=what + ": land", delta=0.05)

    def paid_back(self, rnd):
        """A part of the price or of its costs comes back, in every way: never the property sold."""
        c = self.case(rnd)
        plain = self.register(c)
        amount = round(rnd.uniform(100, 5000), 2)
        text = rnd.choice(("Erstattung Kaufpreis Mangel", "Gutschrift", "Auszahlung 4711", "Rückzahlung", "Minderung Kaufpreis", "Korrektur", ""))
        cat = rnd.choice((T, None, c.under("Kaufpreis"), c.under("Kaufpreis & Investitionen"), c.under("Investitionen"), c.under("Kaufnebenkosten")))
        day = date(2025, rnd.randint(1, 12), 9)
        i = c.pay(day, amount, cat, booked=cat in (T, None) or rnd.random() < 0.5, name="Muster", purpose=text)
        reg = self.register(c)
        self.assertIsNone(reg["settings"]["sold"], "sold for %s of the price: %r in %r" % (amount, text, cat))
        if not self.asked(reg, [i]):
            got = (plain["building"]["cost"] + plain["land"]) - (reg["building"]["cost"] + reg["land"])
            self.assertAlmostEqual(got, amount, msg="paid back", delta=0.05)

    def price_by_hand(self, rnd):
        """Bought before the bookings begin, its price by hand: a small sum that comes back sells nothing; work on it is work."""
        c = Case("property", "Privat", dict(BASE), rnd)
        c.items = [{"id": "h1", "kind": "price", "name": "Kauf", "month": "2015-03", "amount": 300000.0}]
        c.start_money(date(2024, 1, 5), 90000.0)
        c.add("haus", date(2024, 1, 2), 300000.0)
        i = c.pay(date(2025, 5, 6), round(rnd.uniform(500, 9000), 2), rnd.choice((T, None)), booked=True, purpose=rnd.choice(("Auszahlung 4711", "", "Rückzahlung")))
        w = round(rnd.uniform(9000, 40000), 2)
        j = c.add("giro", date(2025, 6, 6), -w, c.under("Investitionen"), purpose="Rechnung 4711")
        reg = self.register(c)
        self.assertIsNone(reg["settings"]["sold"])
        self.assertEqual(self.asked(reg, [i, j]), {i})
        self.assertEqual({b["id"]: b["default"] for b in reg["bookings"]}[j], "building")

    def reserve(self, rnd):
        """Paid each month into the owners' reserve, an account of its own the property names: no part of what the property cost."""
        c = self.case(rnd)
        plain = self.register(c)
        u = "rl" if c.area == "Privat" else "grl"
        c.more = {"accounts": [MORE[u][0]]} if rnd.random() < 0.8 else {}
        ids = []
        for m in range(1, 7):
            ids.append(c.add(c.bank, date(2025, m, 3), -500.0, rnd.choice((T, None)), purpose=rnd.choice(("Zuführung Erhaltungsrücklage", "Rücklage", "Dauerauftrag"))))
            c.add(u, date(2025, m, 3), 500.0, rnd.choice((T, None)))
        reg = self.register(c)
        self.same(reg, plain["building"]["cost"], plain["land"], "reserve")
        self.assertFalse({b["id"] for b in reg["bookings"]} & set(ids))

    def down_payment(self, rnd):
        """A part of the price by way of an account for down payments: once in the register, whichever of its bookings say what for."""
        c = self.case(rnd, buy=rnd.choice(("purpose", "transfer")), price_text="Kaufpreis laut Vertrag")
        plain = self.register(c)
        u = "anz" if c.area == "Privat" else "ganz"
        c.more = {"accounts": [MORE[u][0]]} if rnd.random() < 0.5 else {}
        amount = round(rnd.uniform(5000, 30000), 2)
        price = c.under("Kaufpreis")
        first = rnd.choice((T, price))
        day = date(2024, 6, 3)
        ids = [c.add(c.bank, day, -amount, first, name="Verkäufer", purpose="Kaufpreis Anzahlung"), c.add(u, day, amount, rnd.choice((T, None)))]
        ids += [c.add(u, day + timedelta(days=20), -amount, T, purpose="Kaufpreis Anzahlung"), c.add(c.asset, day + timedelta(days=20), amount, T)]
        reg = self.register(c)
        if self.asked(reg, ids):
            return
        self.same(reg, plain["building"]["cost"] + amount * 0.75, plain["land"] + amount * 0.25, "down payment")

    def one_account(self, rnd):
        """Two properties that share the account of their worth: each payment stands at the one it names, or is asked about."""
        c = self.case(rnd, beside=rnd.choice(("second", "both")), buy=rnd.choice(("purpose", "transfer")))
        one, two = self.register(c), self.register(c, "p2")
        asset = c.asset
        shared = [(i, asset if k == ("bhaus" if c.area == "Privat" else "ghaus") else k, d, a, e) for i, k, d, a, e in c.txs]
        amount = round(rnd.uniform(5000, 90000), 2)
        who = rnd.choice(("Bahnweg", "Parkweg", ""))
        c.txs = shared
        c.second["account"] = MORE[asset][0]
        i = c.add(c.bank, date(2025, 4, 4), -amount, T, name="Bau Muster GmbH", purpose=("Umbau " + who).strip())
        c.add(asset, date(2025, 4, 4), amount, T)
        got = {"Parkweg": self.register(c), "Bahnweg": self.register(c, "p2")}
        at = [n for n, reg in got.items() if i in {b["id"] for b in reg["bookings"]}]
        self.assertEqual(len(at), 1, "a payment stands at one of them")
        if who:
            self.assertEqual(at, [who])
        else:
            self.assertTrue(self.asked(got[at[0]], [i]))
        for name, plain in (("Parkweg", one), ("Bahnweg", two)):
            ids = [b["id"] for b in got[name]["bookings"]]
            if not self.asked(got[name], ids) and not self.asked(plain, ids):
                more = amount if at == [name] else 0.0
                self.same(got[name], plain["building"]["cost"] + more, plain["land"], "shared account: " + name)

    def several_loans(self, rnd):
        """The price in the property's account as one sum, paid by one to three loans and by you: all of it in the register."""
        c = Case("property", "Privat", dict(BASE), rnd)
        r = lambda lo, hi: round(rnd.uniform(lo, hi), 2)
        c.start_money(date(2024, 1, 5), 900000.0)
        day, lent, own = date(2024, 3, 4), [r(20000, 90000) for _ in range(rnd.randint(1, 3))], [r(10000, 90000) for _ in range(rnd.randint(1, 2))]
        for k, a in zip(("hdarl", "kredit", "bhd"), lent):
            c.add(k, day, -a, rnd.choice((None, T)))
        for a in own:
            c.add("giro", day, -a, c.under("Kaufpreis"), name="Verkäufer", purpose="Kaufpreis")
        c.add("haus", day, sum(lent) + sum(own), rnd.choice((None, c.under("Kaufpreis"))))
        whole = sum(lent) + sum(own)
        self.same(self.register(c), whole * 0.75, whole * 0.25, "%d loans" % len(lent))

    def another_loan(self, rnd):
        """A loan of yours for something else, on the days the property's value is written up by as much: none of its price."""
        c = self.case(rnd)
        plain = self.register(c)
        if c.area != "Privat":
            return
        amount = round(rnd.uniform(3000, 20000), 2)
        c.add("kredit", date(2025, 12, 30), -amount, rnd.choice((None, T)), purpose="Darlehen")
        c.add("haus", date(2025, 12, 31), amount, "Wertanpassung", purpose="Wertanpassung")
        self.same(self.register(c), plain["building"]["cost"], plain["land"], "another loan")

    def begun_with_a_balance(self, rnd):
        """The property's account begins with its worth entered as a booking: the invoice paid days later is not its price."""
        c = Case("property", "Privat", dict(BASE), rnd)
        c.start_money(date(2024, 1, 5), 90000.0)
        c.add("haus", date(2024, 2, 1), 400000.0, rnd.choice((None, "Anfangsbestand", "Wertanpassung")))
        i = c.pay(date(2024, 2, 1) + timedelta(days=rnd.randint(1, 6)), -round(rnd.uniform(500, 9000), 2), rnd.choice((T, None)), booked=True, purpose="Rechnung 4711")
        self.assertEqual(self.asked(self.register(c), [i]), {i})

    def test_random_accounts_around(self):
        for seed in F.fuzz_seeds("Notation: beside the payments"):
            rnd = random.Random(seed)
            for what in (self.paid_back, self.price_by_hand, self.reserve, self.down_payment, self.one_account, self.several_loans, self.another_loan, self.begun_with_a_balance):
                with self.subTest(seed=seed, what=what.__name__), F.case(seed):
                    what(rnd)

    def test_a_loan_with_many_bookings(self):
        """Read once for each day, not once for every pair: four times the bookings take about four times the steps."""
        def count(n):
            c = Case("property", "Privat", dict(BASE), random.Random(3))
            for k in range(n):
                day = date(2019, 1, 1) + timedelta(days=k // 4)
                c.add("hdarl", day, -100.0 - k % 7)
                c.add("haus", day, 5000.0 + k % 11, "Wertanpassung")
                if not k % 5:
                    c.add("giro", day, -300.0 - k % 13, c.under("Kaufpreis"))
            with mock.patch.dict(C.ACCOUNTS, MORE):
                led = C.make_ledger(c.txs)
            roles = {k: v[2] for k, v in {**C.ACCOUNTS, **MORE}.items()}
            return G.steps(lambda: report.lent_in_whole(led.txs, roles, {}, {}, set(), [], lambda t: bool(t.category_path), set()))[1]
        few, many = count(500), count(2000)
        self.assertLess(many, few * 6)


class Names(unittest.TestCase):
    """What a category's name means below a property and anywhere: a thing bought for it, its upkeep and what only sounds like a
    purchase are never its price -- each beside the names that are (PRICE, COSTS, WORKS)."""
    NOT = ("Anschaffungen", "Anschaffungen\\Möbel", "Anschaffung\\Möbel", "Anschaffung & Reparatur", "Kauf (Küche)", "Kauf & Reparatur", "Einkauf", "Einkäufe", "Verkauf",
           "Möbel", "Einbauküche", "Hausgeld", "Maklerprovision Vermietung", "Notar", "Reparatur", "Kaufberatung", "Kautionen", "Zinsen Kaufpreisdarlehen", "Miete", "Rücklage")
    ANYWHERE = ("Lebensmittel\\Einkauf", "Kleidung\\Kauf", "Auto\\Kauf", "Technik\\Anschaffungen", "Büro\\Anschaffungen", "Einnahmen\\Verkauf", "Haushalt\\Anschaffung",
                "Waren\\Ankauf", "Fuhrpark\\Anschaffungskosten", "Verkaufserlöse", "Privat\\Ausgaben\\Einkauf", "Muster GmbH\\Ausgaben\\Anschaffungen", "Bewirtung", "Notar",
                "Rechtsanwalt", "Beratung", "Kosten\\Anwalt", "Verwaltung\\Gebühren")

    def test_what_is_no_purchase(self):
        for name in self.NOT:
            for top in TOPS:
                branch = report.norm_cat(top + "\\Parkweg")
                path = report.norm_cat(top + "\\Parkweg\\" + name)
                with self.subTest(path=path):
                    self.assertNotIn(report.purchase_kind(path, branch), ("price", "costs", "improvement"))
        for name in self.ANYWHERE:
            with self.subTest(path=name):
                self.assertEqual(report.purchase_kind(report.norm_cat(name)), "")

    def test_what_is_a_change_in_value(self):
        for name in VALUE:
            self.assertTrue(report.value_change(name), name)
        for name in ("Wertgutachten", "Bewertungskosten", "Werbung", "Verwertungsgebühr", "Miete", "Schwerter", "Antwerpen", "Wertstoffhof", "Wertpapiere", "Kurse", "Sprachkurs",
                     "Skikurs", "Kurs", "Geschenk", "Diverses", "Wertsachenversicherung"):
            self.assertFalse(report.value_change(name), name)


class OwnTree(C.Reconciles):
    """A tree of categories of its own per area ("Privat / Einnahmen / ...", "Muster GmbH / Ausgaben / ...") reads as the same
    categories without it: the same rows of the cash flow, the same lines of the tax, in every legal form."""
    IN = ("Gehalt", "Kapitalerträge", "Kapitalerträge\\Dividenden", "Zinsen", "Steuererstattung", "Honorar", "Kindergeld", "Sonstiges", "Mieteinnahmen", "Umsatzerlöse")
    OUT = ("Versicherungen\\Krankenversicherung", "Krankenversicherung", "Spenden", "Steuern\\Einkommensteuer", "Kinderbetreuung", "Handwerker", "Fortbildung", "Arbeitsmittel",
           "Rentenversicherung", "Steuerberatung", "Kirchensteuer", "Lebenshaltung\\Lebensmittel", "Wohnen\\Miete", "Mobilität\\Tanken", "Freizeit", "Buchhaltung", "Kontoführung",
           "Umsatzsteuer", "Gewerbesteuer", "Körperschaftsteuer", "Rechtsberatung", "Personal\\Löhne", "Wareneinkauf", "Darlehenszinsen", "Büromaterial")

    def read(self, booked, tree, form):
        txs = []
        for i, (key, cat, amount, day) in enumerate(booked, 1):
            top = "Privat" if key == "giro" else "Muster GbR"
            txs.append((i, key, day, amount, {"cat": "%s\\%s\\%s" % (top, "Einnahmen" if amount > 0 else "Ausgaben", cat) if tree else cat}))
        roles = {k: v[2] for k, v in C.ACCOUNTS.items()}
        config = core.merged_config({"balance": {"roles": roles}, "areas": C.LegalForms.areas(form)})
        led = C.make_ledger(txs)
        areas = core.bereiche_for(led, config)
        bare = lambda p: p.split(" / ", 2)[2] if tree and p.count(" / ") > 1 else p
        flows = {b["name"]: {(s["name"], bare(z["row"])): z["amounts"] for s in report.build_dataset(led, config, {}, TODAY, b, roles)["cashflow"]["sections"] for z in s["rows"]} for b in areas}
        lines = {(e["name"], y, pos): (P["amount"], sorted((bare(c["path"]), c["amount"]) for c in P["categories"]))
                 for e in tax.build_tax(led, config, TODAY, areas, roles)["entities"] for y, d in e["years"].items() for pos, P in d["positions"].items()}
        return flows, lines

    def test_random_own_trees(self):
        for seed in F.fuzz_seeds("Notation: a tree per area"):
            rnd = random.Random(seed)
            booked = []
            for _ in range(rnd.randint(5, 30)):
                key, inc = rnd.choice(("giro", "kk")), rnd.random() < 0.4
                cat = rnd.choice(self.IN if inc else self.OUT)
                booked.append((key, cat, round((1 if inc else -1) * rnd.uniform(5, 900), 2), date(rnd.choice((2024, 2025)), rnd.randint(1, 12), rnd.randint(1, 28))))
            form = rnd.choice(("asset_partnership", "trading_partnership", "corporation"))
            with self.subTest(seed=seed, form=form), F.case(seed):
                flat, tree = self.read(booked, False, form), self.read(booked, True, form)
                self.assertEqual(flat[0], tree[0], "cash flow")
                self.assertEqual({k: v for k, v in flat[1].items() if k[0] == "Privat"}, {k: v for k, v in tree[1].items() if k[0] == "Privat"}, "tax: private")
                self.assertEqual(flat[1], tree[1], "tax")


class CashBox(C.Reconciles):
    def test_a_category_counts_there(self):
        """Paid from a cash box kept by hand: spent, whatever the category is called -- as it would be from the bank."""
        for name in ("Diverses", "Geschenke", "Lebensmittel", "Xyz", "Ausflug Muster", "Kleinkram\\Dies und das"):
            with self.subTest(name=name), mock.patch.dict(C.ACCOUNTS, MORE):
                rows = {}
                for key in ("bar", "giro"):
                    txs = [(1, "giro", date(2025, 1, 3), 500.0, {"cat": "Gehalt"}), (2, "giro", date(2025, 1, 5), -100.0, {"cat": T}), (3, "bar", date(2025, 1, 5), 100.0, {"cat": T}),
                           (4, key, date(2025, 1, 9), -40.0, {"cat": name})]
                    ds = C.build(txs, {"balance": {"roles": {k: v[2] for k, v in C.ACCOUNTS.items()}}})["Privat"]
                    rows[key] = {z["row"]: round(sum(z["amounts"].values()), 2) for s in ds["cashflow"]["sections"] if s["name"] == "expenses" for z in s["rows"]}
                self.assertEqual(rows["bar"], rows["giro"])
                self.assertEqual(sum(rows["bar"].values()), -40.0)


class EnteredByHand(C.Reconciles):
    """What the register did not read before -- the price paid as a transfer, or by the loan directly -- may stand in it by hand:
    each payment, or several as one asset, counts once; a price by hand beside another one paid is asked about, never added up."""

    def register(self, case):
        with mock.patch.dict(C.ACCOUNTS, MORE):
            return read(case)[2]

    def check(self, rnd):
        s = {way: rnd.choice(values) for way, values in WAYS.items()}
        s.update(buy=rnd.choice(("transfer", "none")), costs=rnd.choice(("transfer", "purpose")), costs_booked=True, one_booking=False, price_text="Kaufpreis laut Vertrag")
        case = life("property", rnd.choice(("Privat", "Muster GbR")), usable("property", s), rnd)
        plain = self.register(case)
        into = [b for b in plain["bookings"] if "→" in b["path"] and b["amount"] < 0 and b["default"] in ("price", "acq")]
        self.assertTrue(into)
        months = [b["date"][:7] for b in into]
        item = lambda bs: {"id": "h%d" % bs[0]["id"], "kind": bs[0]["default"], "name": "von Hand", "month": bs[0]["date"][:7], "amount": round(-sum(b["amount"] for b in bs), 2)}
        price = [b for b in into if b["default"] == "price"]
        close = len(price) <= 4 and all(b["date"][:4] == price[0]["date"][:4] for b in price)
        for entered in ([[b] for b in into], [price] if close else [price[:1]]):       # (each by itself; the whole price as one)
            case.items = [item(bs) for bs in entered if bs]
            got = self.register(case)
            self.assertAlmostEqual(got["building"]["cost"], plain["building"]["cost"], 1, (case.items, months))
            self.assertAlmostEqual(got["land"], plain["land"], 1, (case.items, months))
            self.assertIn("hand_same", {h["kind"] for h in got["hints"]})
        # work on it paid in many parts by transfer, by hand as one asset: once -- and with another sum: asked
        parts = [round(rnd.uniform(500, 9000), 2) for _ in range(rnd.randint(4, 9))]
        ids = [case.pay(date(2025, 1 + k, 7), -a, T, booked=True, name="Bau Muster GmbH", purpose="Umbau Abschlag %d" % (k + 1)) for k, a in enumerate(parts)]
        case.items = []
        plain2 = self.register(case)
        case.items = [{"id": "w", "kind": "building", "name": "Umbau", "month": "2025-05", "amount": round(sum(parts), 2)}]
        got = self.register(case)
        if not all(b["unclear"] for b in got["bookings"] if b["id"] in ids):
            self.assertAlmostEqual(got["building"]["cost"], plain2["building"]["cost"], 1)
        case.items = [dict(case.items[0], amount=round(sum(parts) + 777.77, 2))]
        got = {b["id"]: b for b in self.register(case)["bookings"]}
        self.assertTrue(all(got[i]["unclear"] for i in ids))
        case.items = [dict(item(price[:1]), amount=round(-price[0]["amount"] + 1234.56, 2))]       # (another sum: which of them counts?)
        got = {b["id"]: b for b in self.register(case)["bookings"]}
        self.assertTrue(all(got[b["id"]]["unclear"] for b in price))

    def test_what_adds_up_by_chance_is_asked(self):
        # a price by hand that a notary, a builder and a rate of the price happen to come to: never left out without a word; the rates
        # of a price, or all there is, are it
        from depreciation import entered
        row = lambda i, day, amount, text: {"id": i, "date": day, "amount": -amount, "purchase": "into", "text": report.fold_text(text)}
        rows = [row(1, "2024-02-12", 200000.0, "Kaufpreis Rate 1"), row(2, "2024-02-17", 3000.0, "Notar Muster"), row(3, "2024-06-10", 1500.0, "Umbau Elektro"), row(4, "2024-08-11", 50000.0, "Kaufpreis Rate 2")]
        item = lambda amount: [{"id": "h", "kind": "price", "month": "2024-02", "amount": amount}]
        self.assertEqual(entered(item(54500.0), rows), (set(), {2, 3, 4}))
        self.assertEqual(entered(item(250000.0), rows), ({1, 4}, set()))
        self.assertEqual(entered(item(254500.0), rows), ({1, 2, 3, 4}, set()))
        self.assertEqual(entered(item(50000.0), rows), ({4}, set()))
        self.assertEqual(entered(item(203000.0), rows), ({1, 2}, set()))          # (what buying it cost belongs to the price)
        plain = [rows[0], row(2, "2024-02-17", 3000.0, "Notar Muster"), row(3, "2024-06-10", 1500.0, "Rechnung 17"), row(4, "2024-08-11", 50000.0, "Muster GmbH")]
        self.assertEqual(entered(item(54500.0), plain), (set(), {2, 3, 4}))          # (none of them says it is the price, another one does)

    def test_random_entered_by_hand(self):
        for seed in F.fuzz_seeds("Notation: entered by hand"):
            with self.subTest(seed=seed), F.case(seed):
                self.check(random.Random(seed))

    # texts of a price that hold a word of building work or of a street; of a sale; of building work, and what else may stand by hand
    PRICES = ("Wohnung Bad Musterstadt", "Grund und Boden Parkweg", "Muster Bau GmbH Wohnung 12", "Neubau Parkweg 4", "Dachgeschosswohnung Parkweg", "Wohnung Malerweg 5",
              "Haus Schreinerstr. 7", "Überweisung", "Wohnung Fliesenallee")
    SALES = ("Verkaufserlös Wohnung Bad Musterstadt", "Notar Muster Auskehrung Verkaufserlös", "Verkauf Malerweg 5", "Käufer Fensterbau Muster", "Fensterbau Muster zahlt")
    ROOF = ("Dachsanierung", "Umbau Elektro", "Neue Heizung", "Notar Beispiel", "Grunderwerbsteuer")

    def test_random_words_by_hand(self):
        """Money into and out of the property's account whose text alone says what it was: a word that a price or a sale may hold as
        well never makes it building work without a question; an asset by hand never swallows a payment for something else."""
        from depreciation import build, settings
        for seed in F.fuzz_seeds("Register: words of a payment"):
            rnd = random.Random(seed)
            price, back, small = (round(rnd.uniform(a, b), 2) for a, b in ((60000, 400000), (200000, 900000), (800, 9000)))
            row = lambda i, day, amount, text, first=False: {"id": i, "date": day, "amount": amount, "path": "V / P / → K", "rel": "", "purchase": "into", "text": report.fold_text(text),
                                                              "text_shown": text, "name": "x", "rate": 0, "deduct": False, "area": "m", "first": first, "ask": False}
            text, sold, roof = rnd.choice(self.PRICES), rnd.choice(self.SALES), rnd.choice(self.ROOF)
            with self.subTest(seed=seed, text=text, sold=sold, roof=roof), F.case(seed):
                raw = {"completed": 1990, "share": 80, "from": "2023-01"}
                read = lambda rows, **more: build(settings(dict(raw, **more)), None, rows, range(2023, 2027))
                kinds = lambda reg: {b["id"]: (b["parts"][0]["kind"], bool(b["unclear"])) for b in reg["bookings"]}
                bought = row(1, "2023-01-10", -price, text, True)
                got = read([bought, row(2, "2025-06-01", back, sold)])
                self.assertEqual(kinds(got)[1], ("price", False))
                self.assertAlmostEqual(got["land"], price * 0.2, 1)
                self.assertEqual(kinds(got)[2][0], "sale")
                self.assertTrue(kinds(got)[2][1] or any(w in report.fold_text(sold) for w in ("verkauf", "kaeufer")))       # (only a payment that says so is taken for it without a question)
                # a second instalment with such a text: asked about, whatever it is taken for
                later = kinds(read([bought, row(2, "2023-05-10", -small, rnd.choice(self.PRICES))]))
                self.assertTrue(later[2][1], later)
                # sold for a little, or given for building work: never the end of the property
                part = kinds(read([bought, row(2, "2024-02-10", round(price * rnd.uniform(0.001, 0.09), 2), rnd.choice(("Verkauf alte Heizung", "Verkauf Möbel", "Baustoffe Verkauf Reste", "Makler Verkauf")))]))
                self.assertTrue(part[2][0] != "sale" and part[2][1], part)
                given = kinds(read([bought, row(2, "2024-02-10", price * 0.8, rnd.choice(("KfW Zuschuss Sanierung", "BAFA Förderung Heizung", "Versicherung Dachschaden")))]))
                self.assertEqual(given[2][0], "building")
                # an architect before the purchase: what was paid later, and more, is the price
                early = kinds(read([row(1, "2023-01-10", -small, "Architekt Muster Begehung", True), row(2, "2023-02-28", -price, "Eheleute Beispiel")]))
                self.assertEqual((early[1], early[2][0]), (("building", True), "price"))
                # a builder's instalment names the trade: asked
                self.assertTrue(kinds(read([row(1, "2023-01-10", -price, "Kaufpreis Rate 1", True), row(2, "2023-06-10", -small, "Rate 3 Fenster Heizung Sanitär")]))[2][1])
                # the price by hand, paid to whomever: once
                once = read([row(1, "2023-01-10", -price, rnd.choice(("Notar Muster UR-Nr. 12/2023", "Haus Maler Muster", "Überweisung")), True)], items=[{"id": "h", "kind": "price", "month": "2023-01", "amount": price, "name": "Kauf"}])
                self.assertAlmostEqual(once["land"], price * 0.2, 1)
                # a kitchen by hand beside a payment of the very amount: once where the payment says so or nothing, else both, and asked
                kitchen = [{"id": "h", "kind": "inventory", "month": "2023-06", "amount": small, "name": "Küche"}]
                for said, once in ((rnd.choice(("Küche Muster", "Überweisung", "Einbauküche Rate", "Schreiner Muster", "Tischlerei Muster Einbauschränke")), True), (roof, False)):
                    reg = read([bought, row(2, "2023-09-01", -small, said)], items=kitchen)
                    plain = read([bought] + ([] if once else [row(2, "2023-09-01", -small, said)]))
                    self.assertAlmostEqual(reg["building"]["cost"], plain["building"]["cost"], 2, said)
                    self.assertEqual({h["kind"] for h in reg["hints"]} & {"hand_same", "unclear"}, {"hand_same"} if once else {"unclear"}, said)


def mixed(rnd):
    """A style with every way drawn by itself -- as a person might who writes each payment as it comes."""
    kind = rnd.choice(("property", "property", "share"))
    s = {way: rnd.choice(values) for way, values in WAYS.items()}
    if kind == "share":
        s["top"] = rnd.choice(SHARE_TOPS)
    return kind, rnd.choice(("Privat", "Muster GbR")), usable(kind, s)


class AnyMixture(Notations):
    def test_random_notations(self):
        """Every way drawn anew for each kind of event (nightly.yml: a job of its own)."""
        for seed in F.fuzz_seeds("Any notation"):
            rnd = random.Random(seed)
            kind, area, style = mixed(rnd)
            with self.subTest(seed=seed, kind=kind, area=area, style=style), F.case(seed):
                self.check(life(kind, area, style, rnd, sold=rnd.random() < 0.4))


def usual(rnd):
    """The usual names (BASE), every other way of writing drawn by itself."""
    kind, names = rnd.choice(("property", "property", "share")), ("top", "value", "price", "together", "cost", "works", "rent", "running", "upkeep", "paid_out", "fee",
                                                                  "interest", "loan", "sale", "sale_cost", "position", "moves", "tree")
    s = {way: BASE[way] if way in names else rnd.choice(values) for way, values in WAYS.items()}
    return kind, rnd.choice(("Privat", "Muster GbR")), usable(kind, dict(s, top="Vermietung" if kind == "property" else "Beteiligungen"))


class AnyName(Notations):
    """What you chose a category is for counts, never what it is called or where it lies: every category renamed at random -- to
    nothing, or to what another one is --, moved anywhere or all of them side by side, and every place still shows the truth."""

    def test_random_names(self):
        for seed in F.fuzz_seeds("Any name, chosen"):
            rnd = random.Random(seed)
            kind, area, style = usual(rnd)
            layout = rnd.choice(("below", "flat", "spread"))
            with self.subTest(seed=seed, kind=kind, area=area, layout=layout, style=style), F.case(seed):
                self.check(called(life(kind, area, style, rnd, sold=rnd.random() < 0.4), rnd, layout))

    def test_random_renaming_in_moneymoney(self):
        """Nothing chosen, everything read by its name -- then renamed and moved in MoneyMoney: no figure changes."""
        for seed in F.fuzz_seeds("Renamed in MoneyMoney"):
            rnd = random.Random(seed)
            kind, area, style = usual(rnd)
            layout = rnd.choice(("below", "flat", "spread"))
            with self.subTest(seed=seed, kind=kind, area=area, layout=layout, style=style), F.case(seed):
                case = called(life(kind, area, style, rnd, sold=rnd.random() < 0.4), rnd, layout)
                case.follow = True
                self.check(case)

    def test_random_service_renaming(self):
        """The same through Kontor itself: read by a sync or by "check", the list of categories read late or first after a restart -- what
        the category was for is known from the bookings before."""
        import copy
        import shutil
        import tempfile
        import test_e2e as E
        B = E.MockBridge
        for seed in F.fuzz_seeds("Renamed, by the service", "KONTOR_SERVICE_SEEDS", 3, []):
            rnd = random.Random(seed)
            how, late, restart = rnd.choice(("sync", "sync", "check")), rnd.random() < 0.3, rnd.random() < 0.3
            old_ones = rnd.random() < 0.5                    # (older than what a quick read takes)
            old, new = rnd.choice(("Kaufpreis", "Hausgeld", "Modernisierung", "Kaufnebenkosten")), rnd.choice(("Topf 7", "Miete alt", "Zinsen 3"))
            with self.subTest(seed=seed, how=how, late=late, restart=restart, old=old, new=new), F.case(seed):
                d = tempfile.mkdtemp(prefix="kontor-names-")
                cats, export, today = list(B.CATS), B.export_categories, (core.date, service.date)
                try:
                    cfg = E.config_for_test(os.path.join(d, "B"))
                    cfg["real_estate"] = [{"id": "pw", "name": "Bahnweg", "area": F.uid("ga"), "category": "Objekte\\Bahnweg"}]
                    st = E.new_store(d)
                    st.save("config.json", cfg)
                    E.reset_mock()
                    E.patch_today()
                    tree = lambda name: [("Objekte", 0, True, {}), ("Bahnweg", 1, True, {}), (name, 2, False, {"uuid": "U-1"})]
                    B.extra_cats = tree(old)
                    B.state["txs"] += [F.tx("ga.kk", E.TODAY - timedelta(days=(20 + k, 200 + k)[old_ones]), -round(rnd.uniform(100, 40000), 2), "Max Muster", "", "Objekte\\Bahnweg\\" + old) for k in range(3)]
                    app = E.App(st, d, bridge_factory=B)
                    app.do_run(False, True)

                    def lines():
                        app.rebuild_report(wait=True)
                        return {k: v["total"] for k, v in next(i for i in st.load("dataset.json")["investments"] if i["name"] == "Bahnweg")["lines"].items() if v.get("total")}
                    was = lines()
                    self.assertTrue(was)
                    B.extra_cats = tree(new)
                    for t in B.state["txs"]:
                        if t.get("categoryPath") == "Objekte\\Bahnweg\\" + old:
                            t["categoryPath"], t["category"] = "Objekte\\Bahnweg\\" + new, new
                    if restart:
                        app = E.App(st, d, bridge_factory=B)
                        app.categories_raw = copy.deepcopy(st.load("state.json")["categories_raw"])
                    read = lambda: app.do_run(False, True) if how == "sync" else app.refresh_ledger()
                    if how == "sync" and rnd.random() < 0.4:              # (the settings cannot be saved once)
                        save = app.save_config

                        def full(*a, **k):
                            app.save_config = save
                            raise OSError(28, "No space left on device")
                        app.save_config = full
                        read()
                        app.save_config = save
                    if late:                             # (the bookings came, their categories did not)
                        def none(b):
                            raise core.MoneyMoneyError("locked")
                        B.export_categories = none
                        read()
                        B.export_categories = export
                    read()
                    self.assertEqual(lines(), was)
                    self.assertEqual(app.config["cashflow"].get("names"), {"Objekte / Bahnweg / " + new: old})
                finally:
                    B.CATS, B.extra_cats, B.export_categories = cats, [], export
                    core.date, service.date = today
                    shutil.rmtree(d, ignore_errors=True)


# --- paid (or collected) for you by somebody else: a partner for the company, a lender, your parents ------------------------
# how paying it back is written: (its category at the bank, on the account that shows what you owe); "same": the one of what was paid
BACK = {"transfer": (T, T), "none": (None, None), "same": ("same", "same"), "bank": ("same", T), "bank_only": ("same", None), "account": (T, "same"),
        "partners": ("Gesellschafter\\Entnahmen", None), "outlay": ("Auslagen", "Auslagen")}
# how the booking on that account came to be: by hand, or by Kontor (an account mirror, a counter-booking) and given a category since
MADE = ("", " #kontor-gk-900001", " #kontor-gb-900002")


def advanced(case, rnd, back=None, made=None, all_=False):
    """The case with some of its payments made by somebody else: booked under their category on the account of what you owe him
    alone (a partner's capital account in the company, a loan from a friend at home) on the day he paid -- and paid back later: at
    once, in two parts, in the next year, or never. It was paid for on that day, once: every place shows what it did before; what
    he put in, and got back, is financing."""
    owed = "kap" if case.area == "Muster GbR" else "kredit"
    # the payments with their other side in the asset's account
    if owed == "kap" and rnd.random() < 0.3:             # (he owes the company more than it owes him: Kontor's position for his account then)
        case.roles["kap"] = "participations"
    booked = {a[0] for a, b in zip(case.txs, case.txs[1:]) if a[1] == case.bank and b[1] in (case.asset, "bhaus", "ghaus") and round(a[3] + b[3], 2) == 0}
    out, later = [], []
    for i, key, day, amount, extra in case.txs:
        cat = extra.get("cat") or ""
        named = cat and "mbuchung" not in cat and not any(w in cat for w in ("Darlehen\\", "Einlagen", "Gehalt", "Tilgung"))
        if key != case.bank or not named or extra.get("name") in (None, "Hausbank") or i in case.back or not (all_ or rnd.random() < 0.5) \
                or (owed == "kredit" and (i in booked or (case.s["one_booking"] and case.kinds.get(i, ("",))[0] == "price"))):       # (a lender who paid the seller: Case.loan_direct)
            out.append((i, key, day, amount, extra))
            continue
        how = made if made is not None else rnd.choice(MADE)
        out.append((i, owed, day, amount, dict(extra, purpose=(extra.get("purpose") or "") + how)))
        case.flow["financing"] -= amount
        way = (back or rnd.choice(list(BACK) + [""])).replace("partners", "partners" if case.area == "Muster GbR" else "transfer")
        if way:
            later.append((day + timedelta(days=rnd.choice((1, 9, 31, 60, 330))), amount, cat, way))
    case.txs = out
    for day, amount, cat, way in later:
        at_bank, at_account = (cat if c == "same" else c for c in BACK[way])
        part = round(amount * rnd.choice((1, 1, 0.4)), 2)
        for a in (part, round(amount - part, 2)):
            if a and day <= TODAY:
                case.returned.add(case.add(case.bank, day, a, at_bank, name="Max Muster", purpose="Erstattung"))
                case.returned.add(case.add(owed, day, -a, at_account, purpose="Erstattung"))
                case.flow["financing"] += a
            day += timedelta(days=20)
    return case


class PaidForYou(Notations):
    """What somebody else paid for you is paid for on that day -- once, wherever it is read, however paying him back is written."""

    def test_each_way_of_paying_back(self):
        for kind in ("property", "share"):
            for area in ("Privat", "Muster GbR"):
                for way in list(BACK) + [""]:
                    for made in MADE:
                        with self.subTest(kind=kind, area=area, way=way, made=made):
                            style = usable(kind, dict(BASE, top="Vermietung" if kind == "property" else "Beteiligungen", beside="general", price_booked=False))
                            self.check(advanced(life(kind, area, style, random.Random(5)), random.Random(3), way or None, made, True))

    def test_random_paid_by_somebody_else(self):
        for seed in F.fuzz_seeds("Paid by somebody else"):
            rnd = random.Random(seed)
            kind, area, style = mixed(rnd)
            with self.subTest(seed=seed, kind=kind, area=area, style=style), F.case(seed):
                self.check(advanced(life(kind, area, style, rnd, sold=rnd.random() < 0.4), rnd))

    def test_random_any_name_paid_for_you(self):
        for seed in F.fuzz_seeds("Paid by somebody else, any name"):
            rnd = random.Random(seed)
            kind, area, style = usual(rnd)
            with self.subTest(seed=seed, kind=kind, area=area, style=style), F.case(seed):
                case = called(advanced(life(kind, area, style, rnd, sold=rnd.random() < 0.4), rnd), rnd, rnd.choice(("below", "flat", "spread")))
                case.follow = rnd.random() < 0.5
                self.check(case)


class CostsOfOneBesideAnother(unittest.TestCase):
    """What buying one investment cost, and the costs somebody paid for another added to that one's worth, of the same amount within
    days: each counts where its category puts it -- whatever holds the worth, a participation or a property, under any category
    (13364268, a night: the notary's bill of the property counted at the participation as well)."""

    def test_each_its_own(self):
        account = {"gbet": "Beteiligung Beta", "ghaus": "Haus GbR"}
        for first, second in (("investments", "real_estate"), ("investments", "investments"), ("real_estate", "investments"), ("real_estate", "real_estate")):
            for payer in ("kk", "kap"):
                for gap in (0, 2):
                    for tree in (False, True):
                        cats = [("Alpha\\Kaufnebenkosten", "Bahnweg\\Kaufnebenkosten") if tree else ("Topf 1", "Topf 2")][0]
                        home = lambda kind, n, name, own, cat: dict({"id": "x%d" % n, "name": name, "area": "m"}, **(
                            {"category": name if tree else "%s eigen" % name, "categories": [cat], "property_account": account[own]} if kind == "real_estate"
                            else {"kind": "participation", "accounts": [account[own]], "loans": [], "categories": [name if tree else cat]}))
                        homes = {"real_estate": [], "investments": []}
                        homes[first].append(home(first, 1, "Alpha", "gbet", cats[0])); homes[second].append(home(second, 2, "Bahnweg", "ghaus", cats[1]))
                        day = date(2025, 2, 26)
                        txs = [(1, "kk", date(2025, 1, 5), 900000.0, {"cat": "Gesellschafter\\Einlagen"}),
                               (2, "kk", day, -4886.65, {"cat": cats[1], "name": "Notarin Beispiel", "purpose": "Kaufvertrag"}),
                               (3, payer, day + timedelta(days=gap), -4886.65, {"cat": cats[0], "name": "Kanzlei Muster", "purpose": "Beratung Kauf"}),
                               (4, "gbet", day + timedelta(days=gap), 4886.65, {"cat": "Wertanpassung"})]
                        with self.subTest(first=first, second=second, payer=payer, gap=gap, tree=tree), mock.patch.dict(C.ACCOUNTS, MORE):
                            led, roles = C.make_ledger(txs), {k: v[2] for k, v in C.ACCOUNTS.items()}
                            config = core.merged_config(dict({"balance": {"roles": {C.ACCOUNTS[k][0]: r for k, r in roles.items()}}, "areas": C.LegalForms.areas("asset_partnership"),
                                                               "cashflow": {} if tree else {"positions": {c: "purchase_costs" for c in cats}}}, **homes))
                            areas = core.bereiche_for(led, config)
                            dss = {str(b["id"]): report.build_dataset(led, config, {}, TODAY, b, roles) for b in areas}
                            overview = tax.build_tax(led, config, TODAY, areas, roles, registers={})
                            got = {i["name"]: round(sum(i["lines"][k]["total"] for k in ("price", "purchase_costs")), 2) for i in investments.build(led, config, dss, areas, roles, overview)
                                   if i["name"] in ("Alpha", "Bahnweg")}
                            self.assertEqual(got, {"Alpha": -4886.65, "Bahnweg": -4886.65})


class OutOfAProperty(unittest.TestCase):
    """What leaves a property's own account -- its price sold for, or moved on -- is never a price paid for it, whichever account holds it
    next: the register counted a sale paid out to a partner as building work of that amount."""
    OWN = {"oa": ("Objekt A", "Muster GbR", "real_estate", "DE77", "offline"), "ob": ("Objekt B", "Muster GbR", "real_estate", "DE78", "offline")}
    IBAN = {"oa": "DE77", "ob": "DE78", "kap": "DE83"}

    def register(self, txs, linked):
        with mock.patch.dict(C.ACCOUNTS, dict(self.OWN, kap=C.ACCOUNTS["kap"][:3] + (self.IBAN["kap"], "offline"))):
            led = C.make_ledger([(i + 1,) + t for i, t in enumerate(txs)])
            home = dict({"id": "h1", "name": "Objekt A", "area": "m", "category": "Muster GbR\\Objekt A", "depreciation": {"completed": 1980, "share": 80}}, **({"property_account": "Objekt A"} if linked else {}))
            cfg = core._shape(core.merged_config({"balance": {"roles": {k: v[2] for k, v in C.ACCOUNTS.items()}}, "areas": C.LegalForms.areas("asset_partnership"), "real_estate": [home]}))
            regs = {}
            tax.build_tax(led, cfg, date(2026, 12, 1), core.bereiche_for(led, cfg), report.account_roles(led, cfg), registers=regs)
        return regs["h1"]

    def test_sold_to_whoever_holds_the_money(self):
        for to in ("kap", "ob"):
            for word in ("Verkauf", "Kaufpreis"):
                for side in ("oa", to, "both"):          # (the booking that has the category)
                    for ibans in (("oa", to), ("oa",), (to,)):
                        for linked in (False, True):
                            cat = lambda k: {"cat": "Muster GbR\\Objekt A\\" + word} if side in (k, "both") else {}
                            txs = [("kk", date(2025, 1, 5), -500000.0, {"cat": "Muster GbR\\Objekt A\\Kaufpreis"}), ("oa", date(2025, 1, 5), 500000.0, {}),
                                   (to, date(2026, 3, 5), 600000.0, dict(cat(to), **({"iban": self.IBAN["oa"]} if to in ibans else {}))),
                                   ("oa", date(2026, 3, 5), -600000.0, dict(cat("oa"), **({"iban": self.IBAN[to]} if "oa" in ibans else {})))]
                            with self.subTest(to=to, word=word, side=side, ibans=ibans, linked=linked):
                                paid = round(sum(-b["amount"] for b in self.register(txs, linked)["bookings"] if b["amount"] < 0), 2)
                                self.assertEqual(paid, 500000.0)


class PaidByAPartner(unittest.TestCase):
    """A partner pays part of a property straight to the seller, or is paid out of its sale: his capital account is no loan of it. (Booked
    "Umbuchung" on both sides, as one does, all the capital account held stood there as the property's debt.)"""
    B = "Muster GbR\\Objekt A\\"
    HERE = {"oa": ("Objekt A", "Muster GbR", "real_estate", "DE77", "offline"), "kap": C.ACCOUNTS["kap"][:3] + ("DE83", "offline"),
            "anz": ("Anzahlungen", "Muster GbR", "tangibles", None, "offline")}

    def read(self, txs, loans=(), role="tangibles", chosen=True, assigned=None):
        with mock.patch.dict(C.ACCOUNTS, self.HERE):
            led = C.make_ledger([(i + 1, k, d, a, {"cat": c or ""}) for i, (k, d, a, c) in enumerate(txs)])
            home = {"id": "h1", "name": "Objekt A", "area": "m", "category": "Muster GbR\\Objekt A", "depreciation": {"completed": 1980, "share": 80, "tx": assigned or {}},
                    "loans": [C.ACCOUNTS[k][0] for k in loans], **({"property_account": "Objekt A"} if chosen else {})}
            cfg = core._shape(core.merged_config({"balance": {"roles": {v[0]: role if k == "anz" else v[2] for k, v in C.ACCOUNTS.items()}}, "areas": C.LegalForms.areas("asset_partnership"), "real_estate": [home]}))
            roles, areas, regs = report.account_roles(led, cfg), core.bereiche_for(led, cfg), {}
            dss = {str(b["id"]): report.build_dataset(led, cfg, {}, TODAY, b, roles) for b in areas}
            inv = next(i for i in investments.build(led, cfg, dss, areas, roles, tax.build_tax(led, cfg, TODAY, areas, roles, registers=regs)) if i["id"] == "property:h1")
        self.reg, self.gap = regs.get("h1"), inv.get("not_counted")
        return dict({k: round(inv["lines"][k]["total"], 2) for k in ("price", "proceeds", "drawdown", "repayment")}, **{k: inv[k] for k in ("value", "debt", "equity", "result", "by_loan", "loans")})

    def test_each_way(self):
        D, k, v = date, self.B + "Kaufpreis", self.B + "Verkauf"
        cash = [("kk", D(2025, 1, 2), 400000.0, T), ("kap", D(2025, 1, 2), -400000.0, T)]
        for a, b in ((T, T), (k, None), (k, T), (k, k)):
            with self.subTest("brought in", kap=a, home=b):
                got = self.read(cash + [("kap", D(2025, 1, 5), -300000.0, a), ("oa", D(2025, 1, 5), 300000.0, b)])
                self.assertEqual(got, {"price": -300000.0, "proceeds": 0, "drawdown": 0, "repayment": 0, "value": 300000.0, "debt": 0, "equity": 300000.0, "result": 0.0, "by_loan": 0, "loans": []})
        for a, b in ((T, T), (None, v), (T, v), (v, v)):
            with self.subTest("paid out", home=a, kap=b):
                got = self.read(cash + [("kk", D(2025, 1, 5), -300000.0, k), ("oa", D(2025, 1, 5), 300000.0, None), ("oa", D(2026, 3, 5), -300000.0, a), ("kap", D(2026, 3, 5), 300000.0, b)])
                self.assertEqual((got["price"], got["proceeds"], got["repayment"], got["debt"], got["result"]), (-300000.0, 300000.0, 0, 0, 0.0))
        with self.subTest("you named the account as a loan of it"):
            got = self.read([("kap", D(2025, 1, 5), -300000.0, T), ("oa", D(2025, 1, 5), 300000.0, T)], loans=("kap",))
            self.assertEqual((got["debt"], got["by_loan"], got["drawdown"]), (300000.0, 300000.0, 300000.0))

    def payers(self, rnd):
        """The bank, a partner and a loan pay a property in any order: its debt is the loan's alone, whatever the partner has in the company."""
        k, day, paid, lent = self.B + "Kaufpreis", date(2025, 1, 5), 0.0, 0.0
        start = round(rnd.uniform(0, 900000), 2)
        txs = [("kk", day, start, T), ("kap", day, -start, T)] if rnd.random() < 0.8 else []
        for payer in rnd.choices(("kk", "kap", "vd"), (3, 4, 2), k=rnd.randint(1, 5)):
            day, amount = day + timedelta(days=rnd.randint(8, 40)), round(rnd.uniform(1000, 400000), 2)
            a, b = rnd.choice(((T, T), (k, None), (k, T), (k, k)))
            txs += [(payer, day, -amount, a), ("oa", day + timedelta(days=rnd.choice((0, 0, 1, 2))), amount, b)]
            paid, lent = round(paid + amount, 2), round(lent + (amount if payer == "vd" else 0.0), 2)
        got = self.read(txs)
        self.assertEqual((got["price"], got["value"], got["result"]), (-paid, paid, 0.0))
        self.assertEqual((got["debt"], got["drawdown"], got["by_loan"], got["equity"]), (lent, lent, lent, round(paid - lent, 2)))

    def as_the_help_says(self, rnd):
        """A down payment kept in an account of its own first ("Anzahlungen"): the purchase's category on the payment from the bank, none on the
        other three bookings (docs/help.de.md, "Anzahlung über ein eigenes Konto") -- it counts once, on its page and in its register, whichever
        position the account has and whether the property's own is chosen; and a sale paid straight to a partner, its category there."""
        k, day, paid, txs = self.B + "Kaufpreis", date(2025, 1, 5), 0.0, []
        for _ in range(rnd.randint(1, 3)):
            amount, there = round(rnd.uniform(1000, 90000), 2), day + timedelta(days=rnd.choice((0, 0, 1, 2, 3, 5)))
            on = there + timedelta(days=rnd.randint(0, 60))
            txs += [("kk", day, -amount, k), ("anz", there, amount, None), ("anz", on, -amount, None), ("oa", on + timedelta(days=rnd.choice((0, 0, 1))), amount, None)]
            paid, day = round(paid + amount, 2), day + timedelta(days=rnd.randint(8, 50))
        rest, day = round(rnd.uniform(100000, 500000), 2), date(2025, 9, 7)
        txs, paid = txs + [("kk", day, -rest, k), ("oa", day, rest, None)], round(paid + rest, 2)
        chosen, sold = rnd.random() < 0.6, rnd.random() < 0.5
        if sold:
            txs += [("oa", date(2026, 3, 5), -paid, rnd.choice((None, T))), ("kap", date(2026, 3, 5), paid, self.B + "Verkauf")]
        got = self.read(txs, role=rnd.choice(("tangibles", "other")), chosen=chosen)
        self.assertEqual((got["price"], got["proceeds"], got["debt"]), (-paid, paid if sold else 0, 0))
        self.assertIn(got["result"], (0.0, None))
        self.assertEqual((round(self.reg["building"]["cost"] + self.reg["land"], 2), [b["id"] for b in self.reg["bookings"] if b["unclear"]], self.reg["settings"]["sold"]),
                         (paid, [], "2026-03" if sold else None))

    def test_random_payers(self):
        for seed in F.fuzz_seeds("Notation: paid by a partner"):
            rnd = random.Random(seed)
            with self.subTest(seed=seed), F.case(seed):
                self.payers(rnd)
                self.as_the_help_says(rnd)
                self.counted_or_said(rnd)

    def register(self):
        return round(self.reg["building"]["cost"] + self.reg["land"], 2)

    def settled(self, txs, paid, **how):
        """Whatever way it is booked: the page counts what was paid, or says what is missing to the cent; the register has all of it, or
        the page says what is missing, or it asks -- never silently twice, or sold; each "doppelt?" answered "once" leaves no more
        than was paid, "both" what it was. Returns what the page said."""
        got, gap = self.read(txs, **how), self.gap
        self.assertEqual(round(-got["price"] + (gap or {}).get("in", 0.0), 2), paid, (gap, got))
        self.assertNotIn("out", gap or {})
        again, before = [b for b in self.reg["bookings"] if b.get("again")], self.register()
        self.assertEqual([len(h["ids"]) for h in self.reg["hints"] if h["kind"] == "again"], [len(again)] if again else [])
        if before != paid or self.reg["settings"]["sold"]:
            self.assertTrue(again or [b for b in self.reg["bookings"] if b["unclear"]] or (gap and before < paid), (before, paid))
        if again:
            self.read(txs, assigned={str(b["id"]): {"parts": [{"kind": "twice", "amount": b["amount"]}]} for b in again}, **how)
            self.assertEqual([b["id"] for b in self.reg["bookings"] if b.get("again")], [])
            self.assertLessEqual(self.register(), paid)
            self.assertTrue(all([k for k, _, _ in self.reg["tax_parts"][b["id"]]] == ["twice"] for b in again))
            if all(b["amount"] < 0 for b in again) and not self.reg["settings"]["sold"]:
                self.assertEqual(self.register(), round(before + sum(b["amount"] for b in again), 2))
            self.read(txs, assigned={str(b["id"]): {"ok": True} for b in again}, **how)     # (two payments after all: both count, nothing asked)
            self.assertEqual((self.register(), [b["id"] for b in self.reg["bookings"] if b.get("again")]), (before, []))
        return gap

    def counted_or_said(self, rnd):
        """One to three down payments by way of an account of their own, each of its four bookings with the purchase's category, a
        transfer's or none -- as a person may choose --, then the rest from the bank."""
        k, day, paid, txs = self.B + "Kaufpreis", date(2025, 1, 5), 0.0, []
        for _ in range(rnd.randint(1, 3)):
            amount, there = round(rnd.uniform(1000, 90000), 2), day + timedelta(days=rnd.choice((0, 0, 1, 2)))
            on, a, b, c, d = there + timedelta(days=rnd.randint(4, 28)), *(rnd.choice((k, T, None)) for _ in range(4))
            txs += [("kk", day, -amount, a), ("anz", there, amount, b), ("anz", on, -amount, c), ("oa", on + timedelta(days=rnd.choice((0, 0, 1))), amount, d)]
            paid, day = round(paid + amount, 2), day + timedelta(days=rnd.randint(40, 60))
        rest = round(rnd.uniform(100000, 500000), 2)
        self.settled(txs + [("kk", date(2025, 9, 7), -rest, k), ("oa", date(2025, 9, 7), rest, None)], round(paid + rest, 2), role=rnd.choice(("tangibles", "other")))

    def test_every_way_of_a_down_payment(self):
        D, k = date, self.B + "Kaufpreis"
        said = 0
        for a in (k, T, None):
            for b in (k, T, None):
                for c in (k, T, None):
                    for d in (k, T, None):
                        with self.subTest(bank=a, there=b, on=c, home=d):
                            txs = [("kk", D(2025, 1, 5), -90000.0, a), ("anz", D(2025, 1, 6), 90000.0, b), ("anz", D(2025, 2, 3), -90000.0, c), ("oa", D(2025, 2, 3), 90000.0, d),
                                   ("kk", D(2025, 3, 5), -410000.0, k), ("oa", D(2025, 3, 5), 410000.0, None)]
                            gap = self.settled(txs, 500000.0)
                            said += bool(gap)
                            self.assertIn(gap, (None, {"in": 90000.0, "name": "Anzahlungen"}))
                            self.assertEqual(gap is None, k in (a, b))       # (the category on the payment, or on its other side: it counts)
        self.assertEqual(said, 36)

    def test_a_sale_paid_to_a_partner_is_counted_or_said(self):
        D, k, v = date, self.B + "Kaufpreis", self.B + "Verkauf"
        for a in (v, T, None):
            for b in (v, T, None):
                with self.subTest(home=a, kap=b):
                    got = self.read([("kk", D(2025, 1, 5), -300000.0, k), ("oa", D(2025, 1, 5), 300000.0, None), ("oa", D(2026, 3, 5), -300000.0, a), ("kap", D(2026, 3, 5), 300000.0, b)])
                    self.assertEqual(round(got["proceeds"] + (self.gap or {}).get("out", 0.0), 2), 300000.0)
                    self.assertEqual(self.gap, None if b == v or (a, b) == (T, T) else {"out": 300000.0, "name": "Kapitalkonto"})
        for a in (k, T, None):                       # a partner pays the seller straight
            for b in (k, T, None):
                with self.subTest("bought", kap=a, home=b):
                    got = self.read([("kk", D(2025, 1, 2), 400000.0, T), ("kap", D(2025, 1, 2), -400000.0, T), ("kap", D(2025, 1, 5), -300000.0, a), ("oa", D(2025, 1, 5), 300000.0, b)])
                    self.assertEqual(round(-got["price"] + (self.gap or {}).get("in", 0.0), 2), 300000.0)

    def test_what_is_no_question(self):
        """Two instalments from the bank, costs of one amount paid months apart, a change in value, money moved between two things that
        are not the property: nothing said, nothing asked."""
        D, k = date, self.B + "Kaufpreis"
        both = [("kk", D(2025, 1, 5), -90000.0, k), ("oa", D(2025, 1, 5), 90000.0, None), ("kk", D(2025, 1, 25), -90000.0, k), ("oa", D(2025, 1, 25), 90000.0, None)]
        for more in ([], [("oa", D(2025, 6, 1), 5000.0, "Wertanpassung"), ("anz", D(2025, 6, 1), -5000.0, "Wertanpassung")],
                     [("anz", D(2025, 6, 1), 700.0, None), ("kap", D(2025, 6, 1), -700.0, None)]):
            with self.subTest(more=len(more)):
                self.assertEqual(self.read(both + more)["price"], -180000.0)
                self.assertEqual((self.gap, [b.get("again") for b in self.reg["bookings"] if b.get("again")], self.register()), (None, [], 180000.0))
        late = [("kk", D(2025, 1, 5), -90000.0, T), ("anz", D(2025, 1, 5), 90000.0, k), ("anz", D(2025, 2, 6), -90000.0, T), ("oa", D(2025, 2, 6), 90000.0, T)]
        self.read(late)                                                                    # (more than a month between them: no longer asked)
        self.assertEqual([b.get("again") for b in self.reg["bookings"]], [None, None])


class RefundsInEveryWay(unittest.TestCase):
    """What a partner paid for the company and got back, beside what the company paid itself: each cost counts once, on the day it was
    paid -- however late, early or together the refund is booked; what a mirror repeats and what the lender charges stay what they are."""
    CATS = ("Verwaltung\\Hausverwaltung", "Bürobedarf", "Beratung\\Steuerberatung", "Reisekosten")
    FOUND = [221796488, 262941659, 293208951, 39443296, 436691777, 495500377, 497319612, 570202027, 643286786, 705209996, 806236885, 83656154, 896980704]
    ANY = ("Büro", "Kosten", "Bankgebühren", "Sonstiges", "Versicherungen", "Finanzierung\\Kosten", "Betriebsausgaben")

    HOME = ("Haushalt\\Lebensmittel", "Kleidung", "Gesundheit\\Apotheke", "Freizeit\\Restaurant", "Reisen")
    CARD = {"card": ("Kreditkarte Muster", "Privat", "liabilities", "DE19", "bank"), "bro": ("Konto Bruder", "Privat", "liabilities", None, "offline")}

    def at_home(self, txs):
        """What Privat spent and earned in the cash flow."""
        with mock.patch.dict(C.ACCOUNTS, self.CARD):
            led = C.make_ledger(txs)
            cfg = core.merged_config({"balance": {"roles": {v[0]: v[2] for v in C.ACCOUNTS.values()}}})
        area = next(b for b in core.bereiche_for(led, cfg) if b["name"] == "Privat")
        ds = report.build_dataset(led, cfg, {}, TODAY, area, report.account_roles(led, cfg))
        return round(sum(sum(z["amounts"].values()) for s in ds["cashflow"]["sections"] if s["name"] in ("income", "expenses") for z in s["rows"]), 2)

    def test_a_card_and_a_brother(self):
        D, L, P = date, self.HOME[0], self.HOME[2]
        card, giro, bro, tg = ((lambda key: lambda i, day, a, cat=None, **x: (i, key, day, a, dict({"cat": cat} if cat else {}, **x)))(k) for k in ("card", "giro", "bro", "tg"))
        bought = [card(1, D(2025, 2, 3), -30, L), card(2, D(2025, 2, 10), -50, P)]
        for name in ("Kreditkarte", "Kreditkartenabrechnung", "Rückzahlung", "Sonstiges"):       # (a category of its own for the statement)
            for there in (name, T, None):
                for paid in (80, 60):
                    with self.subTest(name=name, there=there, paid=paid):
                        self.assertEqual(self.at_home(bought + [giro(3, D(2025, 3, 1), -paid, name), card(4, D(2025, 3, 1), paid, there)]), -80)
        for gap in range(4):                             # savings of the same amount beside it, named by their IBAN
            for there in (T, None):
                with self.subTest(gap=gap, there=there):
                    day = D(2025, 2, 10) + timedelta(days=gap)
                    self.assertEqual(self.at_home([bro(1, D(2025, 1, 20), -20, P), giro(2, D(2025, 2, 10), -20, P), bro(3, D(2025, 2, 10), 20, there),
                                                   giro(4, day, -20, T, iban="DE12"), tg(5, day, 20, T, iban="DE11")]), -20)
        for gap in (0, 1, 3, 4, 7, 8):                   # a shop's credit on the card beside savings of that amount
            with self.subTest(credit=gap):
                self.assertEqual(self.at_home([card(1, D(2025, 8, 1), -120, P), giro(2, D(2025, 8, 19), -100, T, iban="DE12"), tg(3, D(2025, 8, 19), 100, T, iban="DE11"),
                                               card(4, D(2025, 8, 19) + timedelta(days=gap), 100, P)]), -20)
        with mock.patch.dict(C.ACCOUNTS, {"sis": ("Konto Schwester", "Privat", "liabilities", None, "offline")}):       # (paid back on the wrong account)
            self.assertEqual(self.at_home([bro(1, D(2025, 1, 20), -60, P), giro(2, D(2025, 2, 10), -60, P), (3, "sis", D(2025, 2, 10), 60, {"cat": P})]), -60)
        for text in ("Bearbeitungsgebühr Führerschein", "Versandgebühr Powerbank", "Pachtzins Kleingarten", "Buchungsgebühr Flug, zinsfrei", "Mahngebühr Sparkassenplatz 3"):
            self.assertEqual(self.at_home([bro(1, D(2025, 1, 20), -60, "Freizeit", purpose=text)]), -60, text)

    def test_random_card_at_home(self):
        """A year at home: the card's statement in one sum under whatever it is called, a brother who pays and gets it back, savings,
        credits, own payments -- every amount its own: spent is what was bought, once."""
        for seed in F.fuzz_seeds("A card and a brother"):
            rnd = random.Random(seed)
            name, there = rnd.choice(((T, T), (T, None), ("Kreditkarte", "Kreditkarte"), ("Kreditkarte", T), ("Kreditkarte", None), ("Rückzahlung", "Rückzahlung")))
            with self.subTest(seed=seed, name=name, there=there), F.case(seed):
                txs, truth, used = [], [], set()

                def new(low, high):
                    while True:
                        a = round(rnd.uniform(low, high), 2)
                        if a not in used and not used.add(a):
                            return a

                def add(key, day, amount, cat, spent=False, **more):
                    txs.append((len(txs) + 1, key, day, round(amount, 2), dict({"cat": cat} if cat else {}, **more)))
                    if spent:
                        truth.append(amount)
                for m in range(1, 13):
                    total = 0.0
                    for _ in range(rnd.randint(1, 5)):
                        a = new(3, 400) * (-1 if rnd.random() < 0.9 else 0.1)
                        a = round(a, 2)
                        add("card", date(2025, m, rnd.randint(1, 28)), a, rnd.choice(self.HOME), True)
                        total += a
                    paid = date(2025, m, 28) + timedelta(days=rnd.randint(3, 6))
                    if total < 0:
                        add("giro", paid, total, name)
                        add("card", paid + timedelta(days=rnd.randint(0, 2)), -total, there)
                    if rnd.random() < 0.5:
                        a, c, day, back = new(5, 900), rnd.choice(self.HOME), date(2025, m, rnd.randint(1, 28)), rnd.choice(("same", T, None))
                        add("bro", day, -a, c, True)
                        if rnd.random() < 0.8:
                            day += timedelta(days=rnd.randint(1, 50))
                            add("giro", day, -a, c)
                            add("bro", day + timedelta(days=rnd.randint(0, 3)), a, c if back == "same" else back)
                    if rnd.random() < 0.6:
                        a, day = new(10, 2000), date(2025, m, rnd.randint(1, 28))
                        add("giro", day, -a, T, iban="DE12")
                        add("tg", day + timedelta(days=rnd.randint(0, 2)), a, T, iban="DE11")
                    for _ in range(rnd.randint(0, 3)):
                        add("giro", date(2025, m, rnd.randint(1, 28)), -new(5, 900), rnd.choice(self.HOME), True)
                self.assertAlmostEqual(self.at_home(txs), sum(truth), 2)

    def read(self, txs, form="corporation"):
        with mock.patch.dict(C.ACCOUNTS, MORE):
            led = C.make_ledger(txs)
            cfg = core.merged_config({"balance": {"roles": {v[0]: v[2] for v in C.ACCOUNTS.values()}}, "areas": C.LegalForms.areas(form)})
        roles = report.account_roles(led, cfg)
        area = next(b for b in core.bereiche_for(led, cfg) if b["name"] == "Muster GbR")
        rows = tax.area_rows(led, cfg, area, roles)[0]
        costs, interest = defaultdict(float), 0.0
        for t, what, path in rows:
            if what == "cat" and "mbuchung" not in path:
                costs[(path, t.booking_date.year)] += t.amount
            interest += t.amount if what == "interest" else 0
        ret = vat.build_vat(rows, 2025, {"mode": "quarterly", "basis": "ist", "extension": False}, vat.rates(cfg), {}, {}, TODAY, {})
        ds = report.build_dataset(led, cfg, {}, TODAY, area, roles)["cashflow"]["sections"]
        flow = {s["name"]: round(sum(sum(z["amounts"].values()) for z in s["rows"]), 2) for s in ds}
        return {k: round(v, 2) for k, v in costs.items() if round(v, 2)}, round(interest, 2), sum(p["exact"]["66"] for p in ret["periods"]), flow

    def check(self, txs, truth, interest=0.0):
        costs, charged, vat_in, flow = self.read(txs)
        self.assertEqual(costs, {(report.norm_cat(c), y): round(a, 2) for (c, y), a in truth.items() if round(a, 2)})
        self.assertAlmostEqual(charged, interest, 2)
        self.assertAlmostEqual(flow.get("income", 0) + flow.get("expenses", 0), sum(truth.values()), 2)
        self.assertAlmostEqual(vat_in, sum(-a + a / 1.19 for (_, y), a in truth.items() if y == 2025), delta=0.35)

    def test_what_was_counted_twice_or_never(self):
        D, A, B = date, *self.CATS[:2]
        pay, his = (lambda i, day, a, cat=None, **x: (i, "kk", day, a, dict({"cat": cat} if cat else {}, **x))), (lambda i, day, a, cat=None, **x: (i, "kap", day, a, dict({"cat": cat} if cat else {}, **x)))
        own = {"iban": "DE11", "name": "Max Muster"}
        for what, txs, truth in (
                ("booked on his account five days after", [his(1, D(2025, 1, 10), -119, A), pay(2, D(2025, 2, 10), -119, A), his(3, D(2025, 2, 15), 119)], {(A, 2025): -119}),
                ("what he paid booked after he got it back", [his(1, D(2025, 2, 20), -119, A), pay(2, D(2025, 2, 10), -119, A), his(3, D(2025, 2, 10), 119)], {(A, 2025): -119}),
                ("two at once, the bank names one", [his(1, D(2025, 1, 10), -119, A), his(4, D(2025, 1, 11), -50, B), pay(2, D(2025, 2, 10), -169, A), his(3, D(2025, 2, 10), 169)], {(A, 2025): -119, (B, 2025): -50}),
                ("two at once as a transfer, then a payment of its own", [his(1, D(2025, 1, 10), -119, A), his(4, D(2025, 1, 12), -81, B), pay(5, D(2025, 2, 1), -200, T), his(6, D(2025, 2, 1), 200, T),
                                                                         pay(2, D(2025, 9, 10), -119, A, **own)], {(A, 2025): -238, (B, 2025): -81}),
                ("never paid back, long after a payment of its own", [his(1, D(2024, 1, 10), -119, A), pay(2, D(2025, 9, 10), -119, A, **own)], {(A, 2024): -119, (A, 2025): -119}),
                ("the bank's payment repeated on his account", [pay(1, D(2025, 3, 3), -595, B), his(2, D(2025, 3, 3), 595, B)], {(B, 2025): -595}),
                ("... by Kontor's own mirror", [pay(1, D(2025, 3, 3), -595, B), his(2, D(2025, 3, 3), 595, B, purpose="Miete #kontor-gk-1")], {(B, 2025): -595}),
                ("a withdrawal beside it is none of it", [his(1, D(2025, 1, 10), -100, A), pay(2, D(2025, 2, 5), -100, A), his(3, D(2025, 2, 11), 100, T), pay(4, D(2025, 2, 11), -100, T)], {(A, 2025): -200}),
                ("on the same day, paying back first", [his(1, D(2025, 3, 3), 119, A), his(2, D(2025, 3, 3), -119, A), pay(3, D(2025, 3, 3), -119, A)], {(A, 2025): -119}),
                ("the supplier pays the bank back", [his(1, D(2025, 1, 10), -595, B), pay(2, D(2025, 1, 14), 595, B)], {}),
                ("... on the same day", [his(1, D(2025, 1, 10), -595, B), pay(2, D(2025, 1, 10), 595, B)], {}),
                ("the supplier pays him back", [pay(1, D(2025, 2, 3), -595, B), his(2, D(2025, 2, 8), 595, B)], {}),
                ("a withdrawal of the amount before it is paid back", [his(1, D(2025, 1, 10), -500, A), pay(2, D(2025, 2, 1), -500, T), his(3, D(2025, 2, 1), 500, T), pay(4, D(2025, 2, 15), -500, A), his(5, D(2025, 2, 15), 500, A)], {(A, 2025): -500}),
                ("two halves, booked after both", [his(1, D(2025, 2, 20), -200, A), pay(2, D(2025, 2, 8), -100, A), his(3, D(2025, 2, 8), 100, A), pay(4, D(2025, 2, 9), -100, A), his(5, D(2025, 2, 9), 100, A)], {(A, 2025): -200}),
                ("one sum, both booked after it", [his(1, D(2025, 2, 20), -119, A), his(4, D(2025, 2, 20), -50, A), pay(2, D(2025, 2, 8), -169, A), his(3, D(2025, 2, 8), 169, A)], {(A, 2025): -169}),
                ("one sum beside what stays open", [his(1, D(2025, 1, 10), -119, A), his(2, D(2025, 1, 12), -50, B), his(3, D(2025, 2, 2), -30, "Reisekosten"), pay(4, D(2025, 2, 5), -169, A), his(5, D(2025, 2, 5), 169)],
                 {(A, 2025): -119, (B, 2025): -50, ("Reisekosten", 2025): -30}),
                ("a bill and a withdrawal on one day", [his(1, D(2025, 1, 10), -500, A), pay(2, D(2025, 2, 1), -500, A), pay(3, D(2025, 2, 1), -500, T), his(4, D(2025, 2, 1), 500, T)], {(A, 2025): -1000}),
                ("the bank pays each, one sum on his account", [his(1, D(2025, 1, 10), -119, A), his(2, D(2025, 1, 12), -50, B), pay(3, D(2025, 2, 5), -119, A), pay(4, D(2025, 2, 5), -50, B), his(5, D(2025, 2, 5), 169, T)], {(A, 2025): -119, (B, 2025): -50}),
                ("the bank pays one sum, each on his account", [his(1, D(2025, 1, 10), -119, A), his(2, D(2025, 1, 12), -50, B), pay(3, D(2025, 2, 5), -169, T), his(4, D(2025, 2, 5), 119, A), his(5, D(2025, 2, 5), 50, B)], {(A, 2025): -119, (B, 2025): -50}),
                ("Kontor's mirror beside an open one", [his(1, D(2025, 1, 10), -600, B), pay(2, D(2025, 2, 3), -595, B), his(3, D(2025, 2, 3), 595, B, purpose="Miete #kontor-gk-2")], {(B, 2025): -1195})):
            with self.subTest(what):
                self.check(txs, truth)
        with mock.patch.dict(C.ACCOUNTS, {"kap2": ("Kapitalkonto Beta", "Muster GbR", "liabilities", None, "offline")}):
            self.check([his(1, D(2025, 1, 10), -100, A), pay(2, D(2025, 2, 8), -100, A), (3, "kap2", D(2025, 2, 8), 100, {"cat": T}), his(4, D(2025, 2, 10), 100, T)], {(A, 2025): -100})
        for cat in self.ANY:                             # (the bank's own booking on its loan)
            with self.subTest(cat):
                self.check([(1, "gd", D(2025, 1, 31), -1190, {"cat": cat, "purpose": "Sollzinsen Januar"})], {}, -1190)
        for text, his_own in (("Gebühr Sparkasse Musterstadt", True), ("Avalprovision", True), ("Kontoführungsgebühr", True), ("Eintrittsgebühr, Kreditkarte", False), ("Gebühr Parkbank Stadtpark", False), ("Anmeldegebühr Datenbankkurs", False)):
            self.assertEqual(bool(report._lender_takes(C.make_ledger([(1, "gd", D(2025, 1, 31), -80, {"cat": "Sonstiges", "purpose": text})]).txs[0])), his_own, text)
        # a fee the lender paid for you is no charge of his
        self.check([(1, "gd", D(2025, 1, 31), -119, {"cat": self.CATS[0], "purpose": "Gebühr Hausmeister"})], {(self.CATS[0], 2025): -119})

    def test_paid_back_on_its_day_whatever_comes_later(self):
        """A word that names no cost closes what is open then -- not what later payments leave of it."""
        D, A, B = date, *self.CATS[:2]

        def rows(*lst):
            return [(i, key, day, a, {"cat": cat} if cat else {}) for i, (key, day, a, cat) in enumerate(lst, 1)]
        for word in ("Auslagen", "Auslagenerstattung", "Verauslagt", "Rückzahlung", "Erstattung Gesellschafter", "Reisekosten"):
            for there in (T, None, word):
                first = [("kap", D(2025, 1, 10), -100, A), ("kk", D(2025, 2, 1), -100, word), ("kap", D(2025, 2, 1), 100, there)]
                with self.subTest(word=word, there=there):
                    self.check(rows(*first), {(A, 2025): -100})
                    self.check(rows(*first, ("kk", D(2025, 5, 1), -100, T), ("kap", D(2025, 5, 1), 100, T)), {(A, 2025): -100})
                    self.check(rows(*first, ("kap", D(2025, 6, 1), -200, A), ("kk", D(2025, 7, 1), -80, A), ("kap", D(2025, 7, 1), 80, T)), {(A, 2025): -300})
        months = [x for m in range(24) for x in (("kap", D(2024 + m // 12, m % 12 + 1, 10), -100, A), ("kk", D(2024 + m // 12, m % 12 + 1, 20), -100, "Auslagen" if m % 2 else A),
                                                 ("kap", D(2024 + m // 12, m % 12 + 1, 20), 100, T))]
        self.check(rows(*months), {(A, 2024): -1200, (A, 2025): -1200})
        two = [("kap", D(2025, 1, 10), -119, A), ("kap", D(2025, 1, 12), -50, B)]
        for order in ((0, 1, 2), (1, 0, 2), (0, 2, 1)):  # (a bill of its own between them that day)
            bank = [("kk", D(2025, 2, 5), -119, A), ("kk", D(2025, 2, 5), -350, "Reisekosten"), ("kk", D(2025, 2, 5), -50, B)]
            self.check(rows(*two, ("kap", D(2025, 2, 5), 169, T), *(bank[i] for i in order)), {(A, 2025): -119, (B, 2025): -50, ("Reisekosten", 2025): -350})
            his = [("kap", D(2025, 2, 5), 119, A), ("kap", D(2025, 2, 5), 700, "Umsatzerlöse"), ("kap", D(2025, 2, 5), 50, B)]
            flow = self.read(rows(*two, ("kk", D(2025, 2, 5), -169, T), *(his[i] for i in order)))[3]
            self.assertEqual((flow["income"], flow["expenses"]), (700, -169))
        flow = self.read(rows(*two, ("kk", D(2025, 2, 5), -119, A), ("kk", D(2025, 2, 5), -50, B), ("kap", D(2025, 2, 5), 169, T), ("kap", D(2025, 2, 4), 50, "Umsatzerlöse")))[3]
        self.assertEqual((flow["income"], flow["expenses"]), (50, -169))
        # (paid back before it is booked, beside something else open)
        self.check(rows(("kap", D(2025, 1, 10), -600, A), ("kk", D(2025, 2, 1), -180, A), ("kap", D(2025, 2, 1), 180, T), ("kk", D(2025, 2, 5), -600, A), ("kap", D(2025, 2, 5), 600, T),
                        ("kap", D(2025, 2, 7), -180, A)), {(A, 2025): -780})

    def test_two_paid_back_in_the_same_days(self):
        # a withdrawal booked as a transfer and a cost paid back without a word, crossing: each with its own -- and where the days say
        # which is whose, they do
        D, A = date, self.CATS[0]
        with mock.patch.dict(C.ACCOUNTS, {"kap2": ("Kapitalkonto Beta", "Muster GbR", "liabilities", None, "offline")}):
            def back(*days):
                p, m, n, q = days
                txs = [(1, "kap", D(2025, 2, 20), -100.0, {"cat": A}), (2, "kap2", D(2025, 2, 22), -100.0, {"cat": A}), (3, "kk", p, -100.0, {"cat": A}), (4, "kap", m, 100.0, {"cat": T}),
                       (5, "kk", n, -100.0, {"cat": T}), (6, "kap2", q, 100.0, {})]
                got = {}
                real = report.paid_back

                def seen(*a, **k):
                    r = real(*a, **k); got.update({frozenset((x.id, y.id)): 1 for x, y in r[2]}); return r
                with mock.patch.object(report, "paid_back", seen):
                    self.read(txs, "asset_partnership")
                return {tuple(sorted(x)) for x in got}
            self.assertIn((3, 4), back(D(2025, 3, 31), D(2025, 3, 31), D(2025, 4, 2), D(2025, 4, 2)))
            self.assertIn((3, 6), back(D(2025, 3, 8), D(2025, 3, 9), D(2025, 3, 7), D(2025, 3, 10)))

    def test_paid_back_in_the_same_words_beside_the_same_amount(self):
        """Paid back without a category on either side, in the same words on the same day -- beside a credit he took that day and a bill of
        the bank's own a day later, all of one amount: what says the same belongs together, the two others count (a night of 3.18.476)."""
        D, A, B = date, *self.CATS[:2]
        for text in ("Erstattung", "Danke"):
            for gap in (0, 1, 2):
                rows = [(1, "kap", D(2025, 8, 15), -100.0, {"cat": A, "purpose": "Rechnung 1"}), (2, "kap", D(2025, 9, 14), 100.0, {"cat": B, "purpose": "Gutschrift"}),
                        (3, "kk", D(2025, 9, 14), -100.0, {"purpose": text}), (4, "kap", D(2025, 9, 14), 100.0, {"purpose": text}),
                        (5, "kk", D(2025, 9, 14 + gap), -100.0, {"cat": A, "purpose": "Rechnung 2"}),
                        (6, "kk", D(2025, 10, 14), 100.0, {"cat": T, "purpose": text}), (7, "kap", D(2025, 10, 14), -100.0, {"cat": T, "purpose": text}),
                        (8, "kk", D(2025, 3, 3), -400.0, {"cat": B, "purpose": "Rechnung 0"})]          # (what the credit is for)
                with self.subTest(text=text, gap=gap):
                    self.check(rows, {(A, 2025): -200, (B, 2025): -300})

    def test_random_refunds_all_at_once(self):
        """One after the other without a pause, between two partners: whatever overlaps -- reports of several months, the same amount
        again, withdrawals and deposits, a supplier's credit -- each cost once."""
        KINDS = ("report", "report", "single", "same_day", "parts", "each", "each_there", "withdrawal", "deposit", "own", "monthly", "open", "credit")
        for seed in F.fuzz_seeds("Refunds, overlapping", found=self.FOUND):
            rnd = random.Random(seed)
            with self.subTest(seed=seed), F.case(seed), mock.patch.dict(C.ACCOUNTS, {"kap2": ("Kapitalkonto Beta", "Muster GbR", "liabilities", None, "offline")}):
                there, monthly, txs, truth, kinds = rnd.choice(("same", T, None)), rnd.choice((100.0, 250.0, round(rnd.uniform(50, 900), 2))), [], defaultdict(float), []
                new = lambda: monthly if rnd.random() < 0.25 else round(rnd.uniform(5, 1500), 2)

                def add(key, day, amount, cat, cost=False):
                    txs.append((len(txs) + 1, key, day, round(amount, 2), dict({"purpose": "", "name": "Muster"}, **({"cat": cat} if cat else {}))))
                    if cost:
                        truth[(cat, day.year)] += amount
                for m in range(14):
                    day, who, kind, c, a = date(2024, 1, 3) + timedelta(days=30 * m + rnd.randint(0, 9)), rnd.choice(("kap", "kap", "kap2")), rnd.choice(KINDS), rnd.choice(self.CATS), new()
                    kinds.append(kind)
                    says = lambda cat: cat if there == "same" else there
                    word = rnd.choice((None, None, "Auslagen", "Rückzahlung"))         # (which of them, it does not say)
                    vague = word if a != monthly else None             # (of the same amount as another bill, nobody can tell)
                    paid = day + timedelta(days=rnd.randint(1, 38))
                    if kind in ("report", "each", "each_there"):
                        some = [(rnd.choice(self.CATS), new()) for _ in range(rnd.randint(2, 4) if kind == "report" else 2)]
                        paid += timedelta(days=8)
                        for i, (c, a) in enumerate(some):
                            add(who, day + timedelta(days=2 * i), -a, c, True)
                        total, named = sum(a for _, a in some), word or rnd.choice((T, some[0][0]))
                        for key, sign, cat, apart in (("kk", -1, named, kind == "each"), (who, 1, T if kind == "each" else says(named), kind == "each_there")):
                            for c, a in some if apart else [(cat, total)]:
                                add(key, paid, sign * a, c)
                    elif kind in ("single", "same_day"):
                        paid = day if kind == "same_day" else paid
                        for k in rnd.sample(range(3), 3):          # (which one is booked first, nobody knows)
                            add(*((who, day, -a, c, True), ("kk", paid, -a, vague or c), (who, paid + timedelta(days=0 if kind == "same_day" else rnd.randint(0, 3)), a, says(vague or c)))[k])
                    elif kind == "parts":
                        half = round(a * rnd.choice((0.5, 0.3)), 2)
                        add(who, day, -a, c, True)
                        for k, x in enumerate((half, round(a - half, 2))):
                            add("kk", day + timedelta(days=20 * k + 20), -x, c)
                            add(who, day + timedelta(days=20 * k + 20), x, says(c))
                    elif kind in ("withdrawal", "deposit"):
                        a, cat = a if kind == "withdrawal" else -a, rnd.choice((T, "Gesellschafter\\Entnahmen"))
                        add("kk", day, -a, cat)
                        add(who, day + timedelta(days=rnd.randint(0, 2)), a, cat)
                    elif kind == "credit":
                        add(who, day, -a, c, True)
                        add("kk", day + timedelta(days=rnd.randint(4, 14)), a, c, True)
                    else:
                        add("kk" if kind != "open" else who, day, -(monthly if kind == "monthly" else a), self.CATS[0] if kind == "monthly" else c, True)
                flow = self.read(txs)[3]
                self.assertAlmostEqual(flow.get("income", 0) + flow.get("expenses", 0), sum(truth.values()), 2, kinds)

    def test_random_refunds_in_every_way(self):
        for seed in F.fuzz_seeds("Refunds in every way"):
            rnd = random.Random(seed)
            with self.subTest(seed=seed), F.case(seed):
                txs, truth, n, interest = [], defaultdict(float), 0, 0.0

                def add(key, day, amount, cat=None, text=""):
                    nonlocal n
                    n += 1
                    txs.append((n, key, day, round(amount, 2), dict({"purpose": text, "name": "Muster"}, **({"cat": cat} if cat else {}))))

                def cost(key, day, amount, cat, text=""):
                    add(key, day, -amount, cat, text)
                    truth[(cat, day.year)] -= amount
                day, monthly = date(2024, 1, 5), round(rnd.uniform(20, 900), 2)
                while day < date(2025, 11, 1):
                    new = lambda: monthly if rnd.random() < 0.3 else round(rnd.uniform(5, 3000), 2)
                    some = [(rnd.choice(self.CATS), new()) for _ in range(rnd.choice((1, 1, 2, 3)))]
                    way = rnd.choice(("one", "late", "all", "transfer", "bank", "mirror"))
                    if way in ("bank", "mirror"):        # (paid by the company itself -- repeated on his account, in a category of its own)
                        c, a = ("Raumkosten", new()) if way == "mirror" else some[0]
                        cost("kk", day, a, c)
                        if way == "mirror":
                            add("kap", day + timedelta(days=rnd.randint(0, 3)), a, c, rnd.choice(("", "#kontor-gk-9", "#kontor-gb-9")))
                    else:
                        if way in ("one", "late"):
                            some = some[:1]
                        total = round(sum(a for _, a in some), 2)
                        paid = day + timedelta(days=rnd.randint(8, 40))
                        for k, (c, a) in enumerate(some):
                            cost("kap", paid + timedelta(days=rnd.randint(1, 20)) if way == "late" else day + timedelta(days=k), a, c)
                        cat = T if way == "transfer" else some[0][0]
                        add("kk", paid, -total, cat, "Erstattung")
                        add("kap", paid + timedelta(days=rnd.randint(0, 3 if way == "transfer" else 6)), total, rnd.choice((None, T, cat)), "Erstattung")
                    if rnd.random() < 0.3:
                        a = new()
                        add("gd", day, -a, rnd.choice(self.ANY), rnd.choice(("Sollzinsen", "Zinsen Darlehen", "Bereitstellungszinsen")))
                        interest -= a
                    day += timedelta(days=rnd.randint(55, 80))
                self.check(txs, truth, interest)


# --- saving into what MoneyMoney shows no bookings of: a depot, a pension kept as one -------------------------------------
SAVED = {"tr": ("Broker Konto", "Privat", "cash", "DE41", "bank"), "trd": ("Broker Depot", "Privat", "securities", None, "portfolio"),
         "rente": ("Rentenversicherung Muster", "Privat", "securities", None, "portfolio")}
S_TOPS = ("Sparen & Anlegen", "Sparen", "Vermögensaufbau", "Geldanlage", "Wertpapiere", "Altersvorsorge", "Privat\\Investitionen", "Investitionen")
S_WAYS = {"top": S_TOPS, "depot": ("Broker", "Depot", "ETF", "Broker Depot", "Aktien & Fonds", "Wertpapierkauf"),
          "pension": ("Rentenversicherung", "Private Rente", "Muster Leben", "Altersvorsorge"),
          "split": (False, True),                    # purchases and sales in one category, or a savings plan, orders, sales apart
          "how": ("category", "transfer", "none"), "target": ("category", "recipient"),
          "texts": (("Savings plan execution IE00B4L5Y983 Welt-ETF, quantity: 0.5", "Buy trade DE000BASF111 Muster SE, quantity: 5", "Sell trade IE00B4L5Y983 Welt-ETF"),
                    ("Sparplan ausgeführt", "Wertpapierkauf", "Wertpapierverkauf"), ("Sparplan ausgeführt", "Kauforder", "Verkaufsorder"), ("", "", "")),
          "dividend": ("Kapitalerträge", "Kapitalerträge\\Dividenden", "Dividenden", "Zinsen & Dividenden"), "count": (3, 8)}
S_BASE = {"top": "Sparen & Anlegen", "depot": "Broker", "pension": "Rentenversicherung", "split": False, "how": "category", "target": "category",
          "texts": S_WAYS["texts"][1], "dividend": "Kapitalerträge\\Dividenden", "count": 8}


class Deposits(unittest.TestCase):
    """A tenant's deposit comes in on the bank account and is owed in an account of its own: whatever category either side carries -- none,
    a transfer, a category for deposits, below the property or not --, and once it is given back: never rent, never a cost, in no
    tax and no VAT; the cash flow shows it as money owed."""
    CATS = (None, "Umbuchung", "Kaution", "Mietkaution", "{}\\Kaution", "{}\\Einnahmen\\Kaution", "{}\\Mietkaution")
    TODAY = date(2026, 3, 1)

    def check(self, area, top, bank, owed, amount, gap=0, back=None, text="Kaution", kept=0.0):
        """bank, owed: the category of either side. back: days until it is given back (None: not yet). kept: of it for damage, a cost
        the tenant pays -- booked in the deposit's account under the repair it paid for."""
        gbr, home = area == "m", top + "\\Immobilie X"
        key, house = ("kk", "hpk") if gbr else ("giro", "haus")
        accounts = {"kaut": ("Kaution Muster", "Muster GbR" if gbr else "Privat", "liabilities", None, "offline"), **C.PropertyLikeADepot.MORE, **C.PropertyLikeADepot.GBR}
        cat = lambda c: {"cat": c.format(home)} if c else {}
        start = date(2025, 3, 10)
        txs = [(1, key, start - timedelta(days=30), -200000.0, {"cat": home + "\\Kauf/Verkauf\\Kaufpreis"}), (2, house, start - timedelta(days=30), 200000.0, {}),
               (3, key, start, amount, {"name": "Max Muster", "purpose": text, **cat(bank)}), (4, "kaut", start + timedelta(days=gap), -amount, {"purpose": text, **cat(owed)}),
               (5, key, start + timedelta(days=20), 1000.0, {"name": "Max Muster", "cat": home + "\\Einnahmen\\Bruttomiete"})]
        if back is not None:
            d, given = start + timedelta(days=back), round(amount - kept, 2)
            txs += [(6, key, d, -given, {"name": "Max Muster", "purpose": text, **cat(bank)}), (7, "kaut", d + timedelta(days=gap), given, {"purpose": text, **cat(owed)})]
            if kept:
                txs.append((8, "kaut", d, kept, {"cat": home + "\\Ausgaben\\Instandhaltung"}))
        with mock.patch.dict(C.ACCOUNTS, accounts):
            cfg = core.merged_config({"balance": {"roles": {k: v[2] for k, v in C.ACCOUNTS.items()}}, "areas": C.LegalForms.areas("asset_partnership"),
                                      "real_estate": [{"id": "p1", "name": "Immobilie X", "area": "m" if gbr else "p", "category": home}]})
            cfg["tax"]["vat"] = {"m": {"mode": "quarterly", "basis": "ist"}} if gbr else {}
            cfg = core._shape(cfg)
            led = C.make_ledger(txs)
            roles, areas = report.account_roles(led, cfg), core.bereiche_for(led, cfg)
            mine = next(b for b in areas if str(b["id"]) == ("m" if gbr else "p"))
            ds = report.build_dataset(led, cfg, {}, self.TODAY, mine, roles)
            flow = {s["name"]: round(sum(sum(z["amounts"].values()) for z in s["rows"]), 2) for s in ds["cashflow"]["sections"]}
            self.assertEqual((flow.get("income", 0), flow.get("expenses", 0), flow.get("unclear", 0)), (round(1000 + kept, 2), 0, 0), flow)
            self.assertEqual(flow.get("financing", 0), 0 if back is not None else amount, flow)      # (what was kept paid back too: with it he paid the repair)
            self.assertEqual(flow.get("investing", 0), -200000.0, flow)
            year = [e for e in tax.build_tax(led, cfg, self.TODAY, areas, roles)["entities"] if e["name"] == mine["name"]][0]["years"]
            let = [(y.get("properties_list") or {}).get("Immobilie X") or {} for y in year.values()]
            self.assertEqual(round(sum(o.get("income_sum", 0) + o.get("deductible_costs", 0) for o in let), 2), round(1000 + kept, 2))
            if gbr:
                ret = vat.build_vat(tax.area_rows(led, cfg, mine, roles)[0], 2025, vat.settings(cfg, "m"), vat.rates(cfg), {}, {}, self.TODAY, {"8": "none"})
                self.assertAlmostEqual(sum(p["exact"]["81"] for p in ret["periods"]), 1000 / 1.19, delta=0.02)      # (what was kept is damages: "ohne Umsatzsteuer", as chosen for it)
                self.assertEqual(sum(p["exact"]["66"] for p in ret["periods"]), 0)

    def test_each_way_of_booking_it(self):
        for area in ("m", "p"):
            for bank in self.CATS:
                for owed in self.CATS:
                    for gap, back in ((0, None), (2, None), (0, 200)):
                        with self.subTest(area=area, bank=bank, owed=owed, gap=gap, back=back):
                            self.check(area, "Muster GbR" if area == "m" else "Privat", bank, owed, 3000.0, gap, back)

    def test_random_deposits(self):
        """... whatever the amount, a part of it kept for a repair, with any words on it."""
        for seed in F.fuzz_seeds("Deposits in every way"):
            rnd = random.Random(seed)
            area, amount = rnd.choice(("m", "p")), round(rnd.uniform(200, 9000), 2)
            back = rnd.choice((None, 40, 200, 330))
            how = dict(area=area, top=rnd.choice(("Muster GbR", "Privat", "Vermietung", "Zinsen")), bank=rnd.choice(self.CATS), owed=rnd.choice(self.CATS), amount=amount, gap=rnd.randint(0, 3), back=back,
                       text=rnd.choice(("Kaution", "Mietsicherheit", "", "Überweisung", "Kaution und erste Miete")), kept=round(rnd.uniform(1, amount / 2), 2) if back and rnd.random() < 0.4 else 0.0)
            with self.subTest(seed=seed, **how), F.case(seed):
                self.check(**how)


class WorthOfAnySize(unittest.TestCase):
    """What a property is worth, booked into its account without a category (or as a transfer), is yours to choose -- the price, less, twice
    as much, on the day or weeks later, changed again later: the price paid is what the bank paid, on the property's page (its account
    chosen for it there or not), in the cash flow, in the tax, in the write-down. The rest is a change in value, no payment.
    Four properties, two in a partnership, two at home: every folder below them has the same name."""
    HOMES = (("w1", "m", "kk", "Muster GbR", "Objekt A"), ("w2", "m", "kk", "Muster GbR", "Objekt B"), ("w3", "p", "giro", "Privat", "Objekt C"), ("w4", "p", "giro", "Privat", "Objekt D"))
    LINES = {"Kauf/Verkauf\\Kaufpreis": "price", "Kauf/Verkauf\\Modernisierung/Investition": "price", "Kauf/Verkauf\\Kaufnebenkosten": "purchase_costs", "Einnahmen\\Bruttomiete": "income",
             "Einnahmen\\Sonstige Einnahmen": "income", "Ausgaben\\WEG/Hausgeld": "costs", "Ausgaben\\Grundsteuer": "costs", "Ausgaben\\Sonstige Ausgaben": "costs"}
    TODAY = date(2027, 3, 1)

    def figures(self, txs, linked):
        accounts = {h: (n, "Muster GbR" if a == "m" else "Privat", "real_estate", None, "offline") for h, a, _, _, n in self.HOMES}
        with mock.patch.dict(C.ACCOUNTS, accounts):
            cfg = core._shape(core.merged_config({"balance": {"roles": {k: v[2] for k, v in C.ACCOUNTS.items()}}, "areas": C.LegalForms.areas("asset_partnership"), "real_estate": [
                dict({"id": h, "name": n, "area": a, "category": top + "\\" + n, "depreciation": {"completed": 1980, "share": 80, "from": "2025-01"}}, **({"property_account": n} if h in linked else {}))
                for h, a, _, top, n in self.HOMES]}))
            led = C.make_ledger(txs)
            roles, areas = report.account_roles(led, cfg), core.bereiche_for(led, cfg)
            dss = {str(b["id"]): report.build_dataset(led, cfg, {}, self.TODAY, b, roles) for b in areas}
            pages = {i["name"]: {k: round(i["lines"][k]["total"], 2) for k in set(self.LINES.values())} for i in investments.build(led, cfg, dss, areas, roles)}
            taxes = {(e["name"], y, n): tuple(round(o.get(k) or 0, 2) for k in ("income_sum", "deductible_costs", "depreciation"))
                     for e in tax.build_tax(led, cfg, self.TODAY, areas, roles)["entities"] for y, v in e["years"].items() for n, o in (v.get("properties_list") or {}).items()}
            flow = {(k, s["name"]): round(sum(sum(z["amounts"].values()) for z in s["rows"]), 2) for k, ds in dss.items() for s in ds["cashflow"]["sections"]}
            return pages, taxes, flow

    def test_the_price_is_said_on_either_side(self):
        # worth exactly what was paid, on its day: a transfer for Kontor (its row in the cash flow is the account's). Which property
        # it was for, the category says -- at the bank, or at the property's account --, its account chosen for it or not
        price, rent = "Privat\\Objekt C\\Kauf/Verkauf\\Kaufpreis", (2, "giro", date(2025, 6, 2), 900.0, {"cat": "Privat\\Objekt C\\Einnahmen\\Bruttomiete", "name": "Muster"})
        for bank, there in ((price, None), (price, "Umbuchung"), ("Umbuchung", price), (None, price), (price, price)):
            for linked in (set(), {"w3"}):
                with self.subTest(bank=bank, there=there, linked=sorted(linked)):
                    cat = lambda c: {"cat": c, "name": "Muster"} if c else {"name": "Muster"}
                    pages, _, flow = self.figures([(1, "giro", date(2025, 4, 20), -300000.0, cat(bank)), rent, (3, "w3", date(2025, 4, 20), 300000.0, cat(there))], linked)
                    self.assertEqual((pages["Objekt C"]["price"], pages["Objekt C"]["income"]), (-300000.0, 900.0))
                    self.assertEqual({k: v["price"] for k, v in pages.items() if k != "Objekt C"}, {"Objekt A": 0, "Objekt B": 0, "Objekt D": 0}, "nobody else's")
                    self.assertEqual((flow.get(("p", "investing"), 0), flow.get(("p", "valuation"), 0), flow.get(("p", "unclear"), 0)), (-300000.0, 0, 0))

    def test_the_price_of_one_is_not_the_worth_of_the_next(self):
        # two bought days apart, one worth what the other cost: each payment stays with the property its category names
        price = lambda n: {"cat": "Muster GbR\\Objekt %s\\Kauf/Verkauf\\Kaufpreis" % n, "name": "Muster"}
        for gap in (0, 1, 3):
            for there in ({}, {"cat": "Umbuchung"}):
                with self.subTest(gap=gap, there=there):
                    day = date(2025, 5, 11)
                    pages, _, flow = self.figures([(1, "kk", day + timedelta(days=gap), -270000.0, price("A")), (2, "kk", day, -135000.0, price("B")), (3, "w2", day, 270000.0, there)], {"w2"})
                    self.assertEqual((pages["Objekt A"]["price"], pages["Objekt B"]["price"]), (-270000.0, -135000.0))
                    self.assertEqual((flow[("m", "investing")], flow[("m", "valuation")]), (-405000.0, -135000.0))

    def test_random_worths(self):
        for seed in F.fuzz_seeds("Worth of any size"):
            rnd = random.Random(seed)
            paid, n, prices = [], 0, {}
            for h, _, bank, top, name in self.HOMES:
                day = date(2025, rnd.randint(1, 6), rnd.randint(1, 28))
                prices[h] = (day, float(rnd.randint(80, 900) * 1000))
                for c, line in self.LINES.items():
                    for _ in range(1 if c.endswith("Kaufpreis") else rnd.randint(1, 3)):
                        n += 1
                        a = prices[h][1] if c.endswith("Kaufpreis") else round(rnd.uniform(20, 9000), 2)
                        paid.append((n, bank, day if c.endswith("Kaufpreis") else day + timedelta(days=rnd.randint(1, 500)), a if line == "income" else -a, {"cat": "\\".join((top, name, c)), "name": "Muster"}))
            worth = {}
            for h, _, _, _, _ in self.HOMES:
                day, price = prices[h]
                n += 1
                worth[h] = [(n, h, day + timedelta(days=rnd.choice((0, 0, 0, 1, 6, 40))), round(price * rnd.choice((1, 1, 0.6, 0.95, 1.0001, 1.08, 2)), 2),
                             dict({"purpose": rnd.choice(("", "Immobilienwert", "Objektwert"))}, **rnd.choice(({}, {}, {"cat": "Umbuchung"}))))]
                if rnd.random() < 0.5:
                    n += 1
                    worth[h].append((n, h, day + timedelta(days=450), round(rnd.uniform(-30000, 60000), 2), {"purpose": "Wertanpassung"}))
            linked = {h for h, *_ in self.HOMES if rnd.random() < 0.5}
            with self.subTest(seed=seed, linked=sorted(linked)), F.case(seed):
                pages, taxes, flow = self.figures(paid + [t for x in worth.values() for t in x], linked)
                for h, area, _, top, name in self.HOMES:
                    want = {k: round(sum(t[3] for t in paid if t[4]["cat"].startswith(top + "\\" + name + "\\") and self.LINES[t[4]["cat"].split("\\", 2)[2]] == k), 2) for k in set(self.LINES.values())}
                    self.assertEqual(pages[name], want, (name, prices[h], worth[h]))
                for area in ("m", "p"):
                    mine = [h for h, a, *_ in self.HOMES if a == area]
                    into = sum(pages[name]["price"] + (pages[name]["purchase_costs"] if h in linked else 0) for h, a, _, _, name in self.HOMES if h in mine)
                    self.assertAlmostEqual(flow.get((area, "valuation"), 0), sum(t[3] for h in mine for t in worth[h]) + into, 2, "worth less what was put into it")
                self.assertEqual(taxes, self.figures(paid + [(worth[h][0][0], h, prices[h][0], prices[h][1], {}) for h in worth], {h for h in worth})[1], "the tax goes by what was paid")


class SavingInEveryWay(C.Reconciles):
    """A depot (savings plan, orders, sales -- money in and out) and a pension insurance kept as a depot, each with one category for
    all of it or several, as transfers or without one: money put aside is no expense, a sale no income, a dividend is; each
    account gets its own, nothing is unclear."""

    def check(self, s, rnd):
        r = lambda lo, hi: round(rnd.uniform(lo, hi), 2)
        cat = lambda name: {"category": "%s\\%s" % (s["top"], name), "transfer": T, "none": None}[s["how"]]
        # (a contribution to an insurance says of itself that it is one, never that it is saved: it needs its category -- by design)
        pension = cat(s["pension"]) or "%s\\%s" % (s["top"], s["pension"])
        txs = [(1, "giro", date(2025, 1, 3), 50000.0, {"cat": "Gehalt"}), (2, "giro", date(2025, 1, 8), -20000.0, {"cat": T, "iban": "DE41"}),
               (3, "tr", date(2025, 1, 8), 20000.0, {"cat": T, "iban": "DE11"})]
        put = {"trd": 0.0, "rente": 0.0}

        def book(u, key, day, amount, category, **extra):
            txs.append((len(txs) + 1, key, day, amount, dict(extra, **({"cat": category} if category else {}))))
            put[u] = round(put[u] - amount, 2)
        plan, buy, sell = s["texts"]
        d = date(2025, 2, 3) + timedelta(days=rnd.randrange(25))
        one = lambda what: s["depot"] + ("\\" + what if s["split"] and s["how"] == "category" else "")
        for k in range(s["count"]):                  # (every week, over month ends)
            book("trd", "tr", d + timedelta(days=7 * k), -r(20, 200), cat(one("Sparplan")), name="Broker Bank", purpose=plan)
        book("trd", "tr", d + timedelta(days=9), -r(300, 3000), cat(one("Kauf")), name="Broker Bank", purpose=buy)
        book("trd", "tr", d + timedelta(days=70), r(100, 5000), cat(one("Verkauf")), name="Broker Bank", purpose=sell)
        for k in range(5):
            book("rente", "giro", date(2025, 2 + k, 1), -50.0, pension, name="Muster Lebensversicherung", purpose="Beitrag 4711")
        earned = r(3, 90)
        txs.append((len(txs) + 1, "tr", d + timedelta(days=40), earned, {"cat": s["dividend"], "name": "Broker Bank", "purpose": "Dividende"}))
        cfg = {}
        if s["target"] == "category" and s["how"] == "category":      # (a category, and with it those below it: to its account)
            cfg = {"cashflow": {"category_to_account": {cat(s["depot"]): "Broker Depot", cat(s["pension"]): "Rentenversicherung Muster"}}}
        else:
            keys = {u: report.party_key(t) for t in C.make_ledger(txs).txs for u, who in (("trd", "Broker Bank"), ("rente", "Muster Leben")) if t.name.startswith(who)}
            cfg = {"cashflow": {"recipient_to_account": {"p": {keys["trd"]: "Broker Depot", keys["rente"]: "Rentenversicherung Muster"}}}}
        cfg["areas"] = C.LegalForms.areas("asset_partnership")
        ds = C.datasets(C.make_ledger(txs), cfg)["Privat"]
        self.assertAddsUp({"Privat": ds}, allow=("ue_unterwegs",))
        rows = [(x["name"], z) for x in ds["cashflow"]["sections"] for z in x["rows"]]
        total = lambda pick: round(sum(sum(z["amounts"].values()) for sec, z in rows if pick(sec, z)), 2)
        self.assertEqual(total(lambda sec, z: sec == "unclear"), 0, "unclear")
        self.assertEqual(total(lambda sec, z: sec in ("income", "expenses")), 50000.0, "income and expenses")
        self.assertEqual(total(lambda sec, z: z.get("kind") == "capital_income"), earned, "dividend")
        self.assertEqual(total(lambda sec, z: sec == "investing" and z.get("kind") != "capital_income"), -round(sum(put.values()), 2), "saving")
        for u, amount in put.items():
            self.assertEqual(total(lambda sec, z: sec == "investing" and z.get("account") == u), -amount, "paid into " + u)

    def usable(self, s):
        """Without a category the text has to say outright that it is a trade (report._TRADE_SURE): "Kauforder" alone may be any order,
        and no text says nothing -- those stand openly as "without a category"."""
        s = dict(s)
        if s["how"] == "none":
            s["texts"] = s["texts"] if s["texts"] in S_WAYS["texts"][:2] else S_BASE["texts"]
        if s["depot"] == s["pension"]:
            s["pension"] = "Rentenversicherung"
        return s

    def test_each_way_of_saving(self):
        with mock.patch.dict(C.ACCOUNTS, SAVED):
            for how in S_WAYS["how"]:
                for way, values in S_WAYS.items():
                    for value in values:
                        s = self.usable({**S_BASE, "how": how, way: value})
                        with self.subTest(how=how, way=way, value=value):
                            self.check(s, random.Random(3))

    def test_random_savings(self):
        with mock.patch.dict(C.ACCOUNTS, SAVED):
            for seed in F.fuzz_seeds("Saving in any notation"):
                rnd = random.Random(seed)
                s = self.usable({way: rnd.choice(values) for way, values in S_WAYS.items()})
                with self.subTest(seed=seed, style=s), F.case(seed):
                    self.check(s, rnd)


# --- paid at another time than it is for ----------------------------------------------------------------------------------
class PaidAtOnce(unittest.TestCase):
    """Money rarely comes in the month it is for: nothing for months, then all of it at once (or in a few sums), in the next year.
    What depends on the day paid (tax: § 11 EStG) goes by it -- life(late) above --; what depends on the months it is for
    (the tenant's account, the service charge statement) comes to the same as if each had been paid in its month."""

    def lump(self, rnd):
        """Rent due since a month, paid for a while, then not, then in one to three sums that name the months, some or none."""
        start, now = date(2025, rnd.randint(1, 8), 1), date(2026, 6, 20)
        net = round(rnd.uniform(300, 2500), 2)
        lz = C.Leases.lease(start="%04d-%02d" % (start.year, start.month), vat="exempt", rents=[{"from": "%04d-%02d" % (start.year, start.month), "net": net, "reason": "start"}])
        first = leases.month_key(lz["start"])
        due = [first + k for k in range(leases.month_key("2026-06") - first + 1)]
        good = rnd.randrange(0, len(due) - 2)                # (so many months paid in their month)
        txs, i = [], 0
        for m in due[:good]:
            i += 1
            txs.append(C.Leases.tx(i, leases.first_day(leases.month_of(m)) + timedelta(days=1), net, iban="DE0012345678", purpose="Miete"))
        rest, day = due[good:], date(2026, 6, 3)
        parts = sorted(rnd.sample(range(1, len(rest)), min(rnd.randrange(3), len(rest) - 1)))
        name = lambda m: "%02d/%d" % (m % 12 + 1, m // 12)
        style = rnd.choice(("", "Miete", "Nachzahlung", "Rückstand", "span", "until"))
        for a, b in zip([0] + parts, parts + [len(rest)]):
            i += 1
            text = {"span": "Miete %s bis %s" % (name(rest[a]), name(rest[b - 1])), "until": "Nachzahlung Miete bis %s" % name(rest[b - 1])}.get(style, style)
            txs.append(C.Leases.tx(i, day, round(net * (b - a), 2), iban="DE0012345678", purpose=text))
            day += timedelta(days=rnd.randrange(6))
        return lz, txs, now, net, rest, style

    def test_random_rent_paid_at_once(self):
        """The tenant's account: before the sum comes every month left out is open, after it none is, none is late -- whatever it says."""
        for seed in F.fuzz_seeds("Rent paid at once"):
            rnd = random.Random(seed)
            lz, txs, now, net, rest, style = self.lump(rnd)
            with self.subTest(seed=seed, style=style), F.case(seed):
                account = lambda got, today: leases.account_many([lz], got, "2025-01", "2026-06", today, C.holidays, C.Leases.refs)[0]
                a = account(txs, now)
                self.assertEqual((a["late"], round(sum(m["open"] for m in a["months"]), 2)), ([], 0), [(t.booking_date, t.amount, t.purpose) for t in txs])
                self.assertAlmostEqual(sum(m["paid"] for m in a["months"]), sum(t.amount for t in txs), 2)
                before = account([t for t in txs if t.booking_date < date(2026, 6, 3)], date(2026, 6, 2))
                self.assertAlmostEqual(sum(m["open"] for m in before["months"]), net * len(rest), 2)

    def test_random_costs_paid_at_once(self):
        """The service charge statement: a year's costs paid month by month, or all at once in the year after -- left out there and
        entered by hand in the year they are for: the same statement for both years, to the cent."""
        SC = C.ServiceCharges()
        path = "Vermietung / Parkweg / Hausgeld"
        for seed in F.fuzz_seeds("Costs paid at once"):
            rnd = random.Random(seed)
            with self.subTest(seed=seed), F.case(seed):
                month = round(rnd.uniform(40, 600), 2)
                lz = SC.lease("a", "2024-06", 80, rents=[{"from": "2024-06", "net": 700, "utilities": rnd.randint(50, 500)}])
                row = lambda i, day, amount: {"id": i, "date": day.isoformat(), "amount": -amount, "path": path, "rel": "hausgeld", "rate": 0}
                paid = {"a": {"%d-%02d" % (y, m): 700 + lz["rents"][0]["utilities"] for y in (2025, 2026) for m in range(1, 13)}}
                this = [row(100 + m, date(2026, m, 3), month) for m in range(1, 13)]
                monthly = [row(m, date(2025, m, 3), month) for m in range(1, 13)] + this
                whole = round(month * 12, 2)
                lump = [row(1, date(2026, rnd.randint(1, 12), rnd.randint(1, 28)), whole)] + this
                raw = {"area": 80 + rnd.randint(0, 120), "cats": {path: {"kind": "1", "key": "area"}}}
                hand = {"2025-01": {"items": [{"id": "h1", "name": "Hausgeld 2025", "kind": "1", "amount": whole, "rate": 0, "key": "area"}]}, "2026-01": {"skip": [1]}}
                for y in ("2025-01", "2026-01"):
                    a, b = SC.statement(raw, y, [lz], monthly, paid), SC.statement(dict(raw, periods=hand), y, [lz], lump, paid)
                    what = lambda st: (st["costs"], st["owner"], [(x["costs"], x["total"], x["balance"], x["advances_paid"]) for x in st["leases"]])
                    self.assertEqual(what(a), what(b), y)


# --- a partnership with two properties, let with VAT, and one return for both ----------------------------------------------
HOUSES = ("Kanalstraße", "Wasserweg")                 # (streets that sound like costs: nothing is ever read from a property's name)
# what is paid for a property in a year: category -> (its purpose, in or out, the VAT in it, the lines of the form it may stand on)
LET = {"Bruttomiete": ("rent", 1, None, ("rent_home", "rent_other", "advances")), "Nebenkostenabrechnung": ("settle", 0, None, ("settle",)),
       "Hausgeld": ("hoa", -1, "none", ("allocable", "admin", "other_costs")), "Grundsteuer": ("running", -1, "none", ("allocable",)),
       "Versicherung": ("running", -1, "none", ("allocable",)), "Verwaltung": ("running", -1, "in:19", ("admin",)),
       "Instandhaltung": ("upkeep", -1, "in:19", ("upkeep",))}
OWN = {"Umsatzsteuer": ("vat", 0, "none"), "Steuerberatung": ("administration", -1, "in:19"), "Kontoführung": ("administration", -1, "none"),
       "Registerkosten": ("administration", -1, "none")}                   # (paid to an authority: no VAT in it, whatever its category says)


class TwoHouses(unittest.TestCase):
    """One partnership, two properties, rents paid with VAT (or one of them free of it), one payment to the tax office -- or refund --
    for both, and the statement of the service charges paid later or back: the cash flow, each property's page, the lines of the form,
    the return itself show the same, whatever the categories are called, wherever they lie, whoever paid."""
    YEAR = 2025
    TODAY = date(2027, 3, 20)

    def draw(self, rnd, rates=None):
        """A year of it: [(house or None, category, day, amount)], and the rate of each house's rent."""
        rates = rates or {h: rnd.choice((19, 19, 7, 0)) for h in HOUSES}
        y, out = self.YEAR, []
        day = lambda: date(y, rnd.randint(2, 11), rnd.randint(11, 20))      # (away from the turn of the year: a rule of its own)
        for h in HOUSES:
            rent = round(rnd.uniform(700, 3000), 2)
            out += [(h, "Bruttomiete", date(y, m, 15), rent) for m in range(1, 13)]
            out += [(h, "Nebenkostenabrechnung", day(), round(rnd.choice((-1, 1)) * rnd.uniform(20, 600), 2)) for _ in range(rnd.randint(0, 2))]
            for c, (_, sign, _, _) in LET.items():
                if sign < 0:
                    out += [(h, c, day(), -round(rnd.uniform(30, 900), 2)) for _ in range(rnd.randint(1, 4))]
        out += [(None, "Umsatzsteuer", date(y, m, 14), round(rnd.choice((-1, -1, -1, 1)) * rnd.uniform(50, 900), 2)) for m in rnd.sample(range(2, 12), rnd.randint(1, 8))]
        out += [(None, "Steuerberatung", day(), -round(rnd.uniform(100, 900), 2)), (None, "Kontoführung", day(), -round(rnd.uniform(5, 60), 2)),
                (None, "Registerkosten", day(), -round(rnd.uniform(20, 400), 2))]
        return out, rates

    def world(self, paid, rates, rnd=None, layout="", follow=False, partner=False):
        """(ledger, settings): the usual names -- or, with a layout, any names in any place, what they are for chosen (follow: not
        chosen, but renamed in MoneyMoney, as Kontor follows it: the VAT of its costs is read by the first name too). partner: some of it paid by a partner, and given back to him."""
        plain = {(h, c): "\\".join(["Haus GbR"] + ([h] if h else []) + [c]) for h, c, _, _ in paid}
        path, links, positions = dict(plain), {h: {"category": "Haus GbR\\" + h} for h in HOUSES}, {}
        if layout:
            words = rnd.sample(MISLEADING, len(MISLEADING))
            for n, (h, c) in enumerate(plain):
                name = "%s %d" % (rnd.choice(("Topf", "Neu", words[n % len(words)])), n)
                path[(h, c)] = "Ast %d\\%s" % (HOUSES.index(h), name) if h and layout == "below" else "Ordner Kosten\\" + name if layout == "spread" and rnd.random() < 0.5 else name
            for n, h in enumerate(HOUSES):
                links[h] = {"category": "Ast %d" % n} if layout == "below" else {"categories": [p for (x, _), p in path.items() if x == h]}
            if not follow:
                positions = {path[k]: (LET[k[1]] if k[0] else OWN[k[1]])[0] for k in plain}
        rate = lambda h, c: ({19: "out:19", 7: "out:7", 0: "out:free"}[rates[h]] if h and LET[c][2] is None else LET[c][2] if h else OWN[c][2])
        said = bool(layout) and not follow                   # (else Kontor's proposals: insurance and bank fees bear none, a repair 19 %)
        areas = C.TurnOfYear.AREAS()
        areas[1]["partners"] = [{"name": "Anna", "share_percent": 50}, {"name": "Bernd", "share_percent": 50}]
        config = {"balance": {"roles": {k: v[2] for k, v in C.ACCOUNTS.items()}}, "areas": areas, "cashflow": {"positions": positions},
                  "real_estate": [dict({"id": "h%d" % n, "name": h, "area": "m"}, **links[h]) for n, h in enumerate(HOUSES)]}
        cfg = core.merged_config(config)
        cfg["tax"].update({"vat": {"m": {"mode": "quarterly", "basis": "ist"}}, "vat_rates": {
            report.norm_cat(path[k]): rate(*k) for k in plain if said or not (k[0] is None or LET[k[1]][2] or rates[k[0]] == 19)}})
        txs, n = [(1, "kk", date(self.YEAR - 1, 12, 1), 50000.0, {"cat": "Gesellschafter\\Einlagen"})], 1
        for h, c, day, amount in paid:
            n += 1
            his = partner and rnd.random() < 0.3
            who = "Justizkasse Musterstadt" if c == "Registerkosten" else "Max Muster"
            txs.append((n, "kap" if his else "kk", day, amount, {"cat": path[(h, c)], "name": who}))
            if his and rnd.random() < 0.8:
                cat = rnd.choice(("Umbuchung", None, path[(h, c)]))
                for key, a in (("kk", amount), ("kap", -amount)):
                    n += 1
                    txs.append((n, key, day + timedelta(days=30), a, {"purpose": "Erstattung", **({"cat": cat if key == "kk" or rnd.random() < 0.5 else "Umbuchung"} if cat else {})}))
        led = C.make_ledger(txs)
        if follow:                                           # (renamed in MoneyMoney after the settings were made: core.follow_categories)
            old = {v: k for k, v in path.items()}
            before = C.make_ledger([(i, a, d, x, dict(e, cat=plain[old[e["cat"]]]) if e.get("cat") in old else e) for i, a, d, x, e in txs])
            was = core.merged_config(dict(config, real_estate=[{"id": "h%d" % n, "name": h, "area": "m", "category": "Haus GbR\\" + h} for n, h in enumerate(HOUSES)]))
            ids = lambda names: [{"path": p, "uuid": "c%d" % i} for i, p in enumerate(names)]
            got = core.follow_categories(was, ids(plain.values()), ids(path.values()), core.booked_sides(before, was))
            cfg["cashflow"] = dict(cfg["cashflow"], names=(got.get("cashflow") or {}).get("names") or {})
        return led, core._shape(cfg)

    def check(self, paid, rates, led, cfg):
        near = lambda got, want, what: self.assertAlmostEqual(got, round(want, 2), 2, what)
        total = lambda *cs, h=0: round(sum(a for x, c, _, a in paid if c in cs and (h == 0 or x == h)), 2)
        roles = report.account_roles(led, cfg)
        areas = core.bereiche_for(led, cfg)
        dss = {str(b["id"]): report.build_dataset(led, cfg, {}, self.TODAY, b, roles) for b in areas}
        rows = {s["name"]: s["rows"] for s in dss["m"]["cashflow"]["sections"]}
        self.assertFalse([z for z in rows.get("unclear") or [] if any(z["amounts"].values())], "cash flow: unclear")
        near(sum(sum(z["amounts"].values()) for s in ("income", "expenses") for z in rows[s]), sum(a for *_, a in paid), "cash flow: all of it")
        # each property's page: what came in and what it cost
        invs = {i["name"]: i for i in investments.build(led, cfg, dss, areas, roles)}
        for h in HOUSES:
            got = {k: invs[h]["lines"][k]["total"] for k in investments.CASH}
            near(got["income"] + got["costs"] + got["vat"], total(*LET, h=h), "%s: rent and costs" % h)
            near(sum(v for k, v in got.items() if k not in ("income", "costs", "vat")), 0, "%s: nothing bought, nothing owed" % h)
        # the form: a sheet per property, the partnership's own costs and the tax office apart
        app = type("A", (), {"ledger": led, "config": cfg, "keep": lambda self, name, make, files=(): make(), "letters_issued": lambda self: []})()
        r = service.rental_forms(app, "m", self.YEAR)
        lines = {o["name"]: {x["row"]: x["amount"] for x in o["rows"]} for o in r["objects"]}
        self.assertEqual({o["diff"] for o in r["objects"]}, {0.0})
        for h in HOUSES:
            net = {c: sum(round(a / (1 + rates[h] / 100), 2) for x, k, _, a in paid if (x, k) == (h, c)) for c in ("Bruttomiete", "Nebenkostenabrechnung")}
            got = next(v for k, v in lines.items() if h in k or k == "Ast %d" % HOUSES.index(h))
            near(sum(got.get(x, 0) for x in ("rent_home", "rent_other", "advances")), net["Bruttomiete"], "%s: rent without VAT" % h)
            near(got.get("settle", 0), net["Nebenkostenabrechnung"], "%s: statement" % h)
            near(got.get("vat_in", 0), total("Bruttomiete", "Nebenkostenabrechnung", h=h) - sum(net.values()), "%s: VAT received" % h)
            near(got["sum_costs"], -sum(total(c, h=h) for c, x in LET.items() if x[1] < 0), "%s: costs" % h)
            near(got["upkeep"], -total("Instandhaltung", h=h), "%s: upkeep" % h)
            near(got["surplus"], total(*LET, h=h), "%s: surplus" % h)
        own = next(v for k, v in lines.items() if not any(h in k for h in HOUSES) and not k.startswith("Ast"))
        office = [a for _, c, _, a in paid if c == "Umsatzsteuer"]
        near(own.get("vat_out", 0), -sum(a for a in office if a < 0), "VAT paid to the tax office")
        near(own.get("vat_refund", 0), sum(a for a in office if a > 0), "VAT refunded")
        near(own["surplus"], total(*OWN), "the partnership's own")
        near(r["result"], sum(a for *_, a in paid), "surplus of the partnership")
        # the return: the sales of both at their rates, the input tax of both and the partnership's own -- the payments to the tax office in none
        area = next(b for b in areas if str(b["id"]) == "m")
        got = vat.build_vat(tax.area_rows(led, cfg, area, roles)[0], self.YEAR, vat.settings(cfg, "m"), vat.rates(cfg), {}, {}, self.TODAY, {})
        kz = {k: sum(p["exact"][k] for p in got["periods"]) for k in ("81", "86", "48", "66")}
        for k, rate in (("81", 19), ("86", 7), ("48", 0)):
            self.assertAlmostEqual(kz[k], sum(a / (1 + rate / 100) for x, c, _, a in paid if x and LET[c][2] is None and rates[x] == rate), delta=0.35, msg="return: %s" % k)
        self.assertAlmostEqual(kz["66"], -sum(a - a / 1.19 for x, c, _, a in paid if (LET[c] if x else OWN[c])[2] == "in:19"), delta=0.35, msg="return: input tax")

    def test_one_payment_for_both(self):
        """The usual names, as recommended: every sum by hand."""
        for rates in ((19, 19), (19, 0), (7, 19), (0, 0)):
            with self.subTest(rates=rates):
                paid, got = self.draw(random.Random(7), dict(zip(HOUSES, rates)))
                self.check(paid, got, *self.world(paid, got))

    def test_random_two_houses(self):
        for seed in F.fuzz_seeds("Two properties, one VAT return"):
            rnd = random.Random(seed)
            layout, follow, partner = rnd.choice(("", "below", "flat", "spread")), rnd.random() < 0.4, rnd.random() < 0.5
            with self.subTest(seed=seed, layout=layout, follow=follow, partner=partner), F.case(seed):
                paid, rates = self.draw(rnd)
                self.check(paid, rates, *self.world(paid, rates, rnd, layout, follow and bool(layout), partner))

    def test_random_position_says_no_vat(self):
        """A position of the cash flow chosen for a category, or a folder above it, says nothing about VAT: Kontor's proposal is the one
        its name has without it -- no input tax from interest, a deposit, the tax office."""
        spent = [p for p, x in report.POS.items() if x[0] in ("income", "expenses") and p != "vat"]
        names = ("Kreditzinsen", "Zinserträge", "Mietkaution", "Darlehensrate", "Immobilienkauf", "Dividenden", "Steuern\\Umsatzsteuer", "Versicherung", "Bürobedarf", "Wasser", "Beratung", "Grundsteuer", "Darlehen Tilgung")
        for seed in F.fuzz_seeds("Positions and VAT"):
            rnd = random.Random(seed)
            with self.subTest(seed=seed), F.case(seed):
                cats = [rnd.choice(("", "Ausgaben\\", "Haus GbR\\Kosten\\")) + c for c in rnd.sample(names, 6)]
                mine = {rnd.choice((c, c.rpartition("\\")[0] or c)): rnd.choice(spent) for c in cats}
                plain, chosen = (vat.rates(core.merged_config({"cashflow": {"positions": p}})) for p in ({}, mine))
                for c in cats:
                    for income in (True, False):
                        self.assertEqual(vat.choice_of(report.norm_cat(c), chosen, income), vat.choice_of(report.norm_cat(c), plain, income), (c, mine))

    def test_whose_bill_and_which_office(self):
        """A statement of the service charges is the tenant's below a let property alone; an authority is named, not lived beside."""
        rate = lambda path, name, purpose="", cfg=None: ":".join(vat.choice_for(C.make_ledger([(1, "kk", date(2025, 2, 3), -1190.0, {"cat": path, "name": name, "purpose": purpose})]).txs[0], report.norm_cat(path), vat.rates(core.merged_config(cfg or {})), False)[:2])
        let = {"real_estate": [{"id": "h", "name": "Parkweg", "area": "m", "category": "Vermietung\\Parkweg"}]}
        self.assertEqual(rate("Büro\\Nebenkostenabrechnung", "Vermieter Muster"), "in:19")
        self.assertEqual(rate("Raumkosten\\Nebenkosten Nachzahlung", "Vermieter Muster"), "in:19")
        self.assertEqual(rate("Vermietung\\Parkweg\\Nebenkostenabrechnung", "Mieter Beispiel", cfg=let), "out:19")
        for path in ("Mieteinnahmen\\Nebenkostenabrechnung", "Mieter\\Nebenkostenabrechnung", "Immobilien\\Parkweg\\Nebenkostenabrechnung", "Vermietung\\Betriebs- und Heizkostenabrechnung"):
            self.assertEqual(rate(path, "Beispiel"), "out:19", path)
        self.assertEqual(rate("Topf 7", "Beispiel", cfg={"cashflow": {"positions": {"Topf 7": "settle"}}}), "out:19")        # (you said what it is)
        self.assertEqual(rate("Vermietung\\Parkweg\\Heizkostenabrechnung", "Messdienst Muster", cfg=let), "in:19")
        for name, purpose, want in (("Kanzlei Muster", "RE 12 Anzeige Grunderwerbsteuer", "19"), ("Rechtsanwälte am Amtsgericht", "", "19"), ("Parkhaus am Landgericht", "", "19"), ("Beispiel Treuhand GmbH", "Grunderwerbsteuer", "19"),
                                    ("Amtsgericht Musterstadt", "", "none"), ("Landesjustizkasse Musterland", "", "none"), ("Stadt Musterstadt am Main Stadtkasse", "", "none"), ("Handelsregister beim Amtsgericht Musterstadt", "", "none"), ("Finanzkasse beim Finanzamt Musterstadt", "", "none"), ("Finanzamt Musterstadt", "", "none"), ("Amtsgericht Musterstadt AG Mitte", "", "none"), ("Amtsgericht Musterstadt Grundbuchamt, Partnerschaftsregister", "", "none"), ("Freistaat Musterland", "Grunderwerbsteuer", "none")):
            self.assertEqual(rate("Beratung", name, purpose), "in:" + want, name)


# a tree as a person builds it, with folders for income, costs and buying below each property: category -> what it was, amount
HOME = "Muster GbR\\Immobilie X"
TREE = {HOME + "\\Einnahmen\\Bruttomiete": ("income", 1190.0), HOME + "\\Einnahmen\\Abrechnung NK u.ä.": ("costs", -119.0), HOME + "\\Einnahmen\\Sonstige Einnahmen": ("income", 70.0),
        HOME + "\\Ausgaben\\WEG/Hausgeld": ("costs", -300.0), HOME + "\\Ausgaben\\Zinsen": ("interest", -200.0), HOME + "\\Ausgaben\\Grundsteuer": ("costs", -90.0),
        HOME + "\\Ausgaben\\Wartung & Instandhaltung": ("costs", -400.0), HOME + "\\Ausgaben\\Sonstige Ausgaben": ("costs", -33.0),
        HOME + "\\Kauf/Verkauf\\Kaufpreis": ("price", -100000.0), HOME + "\\Kauf/Verkauf\\Kaufnebenkosten": ("purchase_costs", -7000.0),
        HOME + "\\Kauf/Verkauf\\Modernisierung/Investition": ("price", -5000.0), HOME + "\\Kauf/Verkauf\\Verkaufspreis": ("proceeds", 150000.0),
        HOME + "\\Kauf/Verkauf\\Verkaufsnebenkosten": ("sale_costs", -3000.0),
        "Muster GbR\\Einnahmen\\Kapitalerträge": ("", 12.0), "Muster GbR\\Ausgaben\\Kontoführung": ("", -9.0), "Muster GbR\\Ausgaben\\Bankzinsen": ("", -8.0),
        "Muster GbR\\Ausgaben\\Beratung": ("", -500.0), "Muster GbR\\Ausgaben\\GbR-bezogen": ("", -60.0), "Muster GbR\\Ausgaben\\Sonstige Ausgaben": ("", -21.0),
        "Muster GbR\\Umsatzsteuer": ("", -190.0)}
# ... and what it is for the return without a choice: nothing in the price, the interest, the insurance-like and the office's own
NO_VAT_IN = ("WEG/Hausgeld", "Zinsen", "Grundsteuer", "Kaufpreis", "Verkaufspreis", "Kapitalerträge", "Kontoführung", "Bankzinsen", "Umsatzsteuer")


class OwnFolders(unittest.TestCase):
    """The property's category chosen, nothing else set: each category of the tree is read as what it is -- on the property's page, in
    the cash flow, on the form, in the return. The same tree with its folders called something else, or without them."""

    def read(self, rename=lambda c: c):
        areas = C.TurnOfYear.AREAS()
        areas[1]["partners"] = [{"name": "Anna", "share_percent": 50}, {"name": "Bernd", "share_percent": 50}]
        cfg = core.merged_config({"balance": {"roles": {k: v[2] for k, v in C.ACCOUNTS.items()}}, "areas": areas, "real_estate": [{"id": "p1", "name": "Immobilie X", "area": "m", "category": HOME}]})
        cfg["tax"]["vat"] = {"m": {"mode": "quarterly", "basis": "ist", "extension": False}}
        cfg = core._shape(cfg)
        led = C.make_ledger([(i, "kk", date(2025, 3, 3 + i % 20), a, {"cat": rename(c), "name": "Max Muster"}) for i, (c, (_, a)) in enumerate(TREE.items(), 1)])
        roles, today = report.account_roles(led, cfg), date(2026, 3, 1)
        areas = core.bereiche_for(led, cfg)
        dss = {str(b["id"]): report.build_dataset(led, cfg, {}, today, b, roles) for b in areas}
        page = next(i for i in investments.build(led, cfg, dss, areas, roles) if i["name"] == "Immobilie X")["lines"]
        app = type("A", (), {"ledger": led, "config": cfg, "keep": lambda self, name, make, files=(): make(), "letters_issued": lambda self: []})()
        sheets = {o["name"]: {x["row"]: x["amount"] for x in o["rows"]} for o in service.rental_forms(app, "m", 2025)["objects"]}
        ret = vat.build_vat(tax.area_rows(led, cfg, next(b for b in areas if str(b["id"]) == "m"), roles)[0], 2025, vat.settings(cfg, "m"), vat.rates(cfg), {}, {}, today, {})
        flow = {(s["name"], tuple(z.get("lbl") or ())): round(sum(z["amounts"].values()), 2) for s in dss["m"]["cashflow"]["sections"] for z in s["rows"]}
        return {k: page[k]["total"] for k in investments.CASH}, sheets["Immobilie X"], {c["path"].split(" / ")[-1]: (c["side"], c["rate"]) for c in ret["rates"]}, flow, ret["periods"][0]["exact"]

    def test_read_as_what_it_is(self):
        total = lambda what: round(sum(a for w, a in TREE.values() if w == what), 2)
        folders = {"Einnahmen": "Rein", "Ausgaben": "Raus", "Kauf/Verkauf": "An- und Verkauf"}
        for name, rename in (("as it is", lambda c: c), ("folders renamed", lambda c: "\\".join(folders.get(p, p) for p in c.split("\\"))),
                             ("no folders below the property", lambda c: "\\".join(p for p in c.split("\\") if p not in folders) if c.startswith(HOME) else c)):
            with self.subTest(name):
                page, form, rates, flow, exact = self.read(rename)
                self.assertEqual({k: v for k, v in page.items() if v}, {k: total(k) for k in ("income", "costs", "interest", "price", "purchase_costs", "proceeds", "sale_costs")})
                self.assertFalse([k for k in flow if k[0] == "unclear" and flow[k]], "nothing left to ask")
                self.assertEqual(flow[("expenses", ("pos_vat",))], -190)
                self.assertEqual({k: form[k] for k in ("rent_home", "settle", "vat_in", "other_income", "interest", "upkeep", "allocable")},
                                 {"rent_home": 1000, "settle": -100, "vat_in": 171, "other_income": 70, "interest": 200, "upkeep": 400, "allocable": 390})
                self.assertEqual({c for c, (_, r) in rates.items() if r == "none"}, set(NO_VAT_IN))
                self.assertEqual({c for c, (s, _) in rates.items() if s == "out"}, {"Bruttomiete", "Abrechnung NK u.ä.", "Sonstige Einnahmen", "Kapitalerträge", "Verkaufspreis"})
                self.assertAlmostEqual(exact["81"], round((1190 - 119 + 70) / 1.19, 2), 1)


# --- every category there is, renamed ---------------------------------------------------------------------------------------
# what people call things, by where it stands: at home, below a property, in a company -- name: 1 comes in, -1 goes out, 0 both
AT_HOME = {"Gehalt": 1, "Bonus": 1, "Kapitalerträge\\Dividenden": 1, "Kapitalerträge\\Zinserträge": 1, "Gewinnausschüttung": 1, "Rente": 1, "Kindergeld": 1, "Verkäufe": 1,
           "Lebenshaltung\\Lebensmittel": -1, "Lebenshaltung\\Restaurant": -1, "Mobilität\\Tanken": -1, "Mobilität\\Bahn": -1, "Wohnen\\Strom": -1, "Wohnen\\Kaltmiete": -1,
           "Versicherungen\\Haftpflicht": -1, "Versicherungen\\Krankenversicherung": -1, "Altersvorsorge\\Rürup": -1, "Bildung\\Kita": -1, "Geschenke": 0, "Spenden": -1,
           "Steuern\\Einkommensteuer": 0, "Steuern\\Steuerberatung": -1, "Handwerker Haushalt": -1, "Arbeitsmittel": -1, "Fortbildung": -1, "Gesundheit\\Zahnarzt": -1,
           "Freizeit\\Urlaub": -1, "Depot\\Wertpapierkauf": -1, "Auslagen": 0, "Darlehen\\Zinsen": -1, "Darlehen\\Tilgung": -1, "Mietkaution": 0, "Bankgebühren": -1, "Umbuchung": 0}
BELOW = {"Miete": 1, "Nebenkostenvorauszahlung": 1, "Stellplatzmiete": 1, "Nebenkostenabrechnung": 0, "Hausgeld": -1, "Grundsteuer": -1, "Gebäudeversicherung": -1, "Wasser": -1,
         "Müllabfuhr": -1, "Hausverwaltung": -1, "Reparatur": -1, "Schornsteinfeger": -1, "Heizung": -1, "Erhaltungsrücklage": -1, "Zinsen Erhaltungsrücklage": 1, "Kaution": 0,
         "Zinsen": -1, "Tilgung": -1, "Kaufpreis": -1, "Kaufnebenkosten\\Notar": -1, "Kaufnebenkosten\\Grunderwerbsteuer": -1, "Modernisierung": -1, "Einbauküche": -1, "Verkauf": 1,
         "Verkaufskosten\\Makler": -1, "Umsatzsteuer": 0, "Fahrtkosten": -1, "Anwalt": -1, "Sonstiges": 0, "Vorfälligkeitsentschädigung": -1}
AT_WORK = {"Umsatzerlöse": 1, "Provisionen": 1, "Wareneinkauf": -1, "Personal\\Gehälter": -1, "Personal\\Sozialversicherung": -1, "Raumkosten": -1, "Büromaterial": -1, "Telefon": -1,
           "Werbung": -1, "Umsatzsteuer": 0, "Umsatzsteuer-Sondervorauszahlung": -1, "Gewerbesteuer": -1, "Körperschaftsteuer": -1, "Steuerberatung GbR": -1, "Kontoführung": -1,
           "Notar Gründung": -1, "Transparenzregister": -1, "Gesellschafter\\Einlagen": 1, "Gesellschafter\\Entnahmen": -1, "Fördermittel": 1, "Leasing": -1, "Zinsaufwand": -1,
           "Abschreibung": -1, "Versicherung Betrieb": -1, "Beratung": -1, "Investitionen\\Maschinen": -1}
FORMS = ("asset_partnership", "asset_partnership", "trading_partnership", "gmbh")


class AnyTree(unittest.TestCase):
    """Whatever categories you have: renamed, moved, put into one flat list in MoneyMoney -- no figure changes anywhere: the cash flow
    and its positions, the taxes and their positions, the lines of the form, the registers, the service charges, the VAT return, what
    a property brought, what the company earned. The same bookings read twice, before and after."""
    TODAY = date(2027, 3, 20)

    @staticmethod
    def draw(rnd):
        """(the bookings, the categories, the properties' branches) of a home and a company over three years."""
        homes = {"Parkweg": rnd.choice(("Vermietung\\Parkweg", "Immobilien\\Parkweg", "Parkweg")), "Bahnweg": rnd.choice(("Muster GbR\\Bahnweg", "Vermietung\\Bahnweg", "Objekte\\GbR\\Bahnweg"))}
        some = lambda d: rnd.sample(list(d.items()), rnd.randint(3, len(d)))
        cats = [("giro", c, s) for c, s in some(AT_HOME)] + [("kk", c, s) for c, s in some(AT_WORK)]
        cats += [(acc, homes[h] + "\\" + c, s) for acc, h in (("giro", "Parkweg"), ("kk", "Bahnweg")) for c, s in some(BELOW)]
        txs, n = [], 0
        for acc, c, sign in cats:
            regular, size = rnd.random() < 0.25, rnd.choice((40, 300, 2500))
            for m in range(rnd.randint(1, 6) if not regular else 18):
                n += 1
                day = date(2025 + m // 12, m % 12 + 1, 3) if regular else date(rnd.randint(2024, 2026), rnd.randint(1, 12), rnd.randint(1, 28))
                a = round(rnd.uniform(0.3, 1) * size, 2) * (sign or rnd.choice((1, -1)))
                key = acc if rnd.random() < 0.95 else {"giro": "kredit", "kk": "kap"}[acc]
                txs.append((n, key, day, a, {"cat": c, "name": rnd.choice(("Max Muster", "Muster AG", "Finanzamt", "Erika Beispiel")), "purpose": rnd.choice(("", "Rechnung 17", "Abschlag"))}))
        return txs, sorted({c for _, c, _ in cats}), homes

    @staticmethod
    def renamed(rnd, cats, homes):
        """{category: what it is called now}, and the folders MoneyMoney lists besides."""
        layout, words = rnd.choice(("below", "flat", "spread", "swapped")), rnd.sample(MISLEADING, len(MISLEADING))
        new = {}
        for n, c in enumerate(cats):
            b = next((b for b in homes.values() if c.startswith(b + "\\")), None)
            name = "%s %d" % (rnd.choice(("Topf", "Neu", words[n % len(words)])), n)
            if layout in ("below", "swapped") and b:
                at = list(homes.values()).index(b)
                new[c] = "%s\\%s" % ("Ast %d" % at if layout == "below" else b, name)
            else:
                new[c] = "Ordner %s\\%s" % (words[n % 5], name) if layout == "spread" and rnd.random() < 0.6 else name
        return layout, new

    def config(self, homes, form):
        areas = C.TurnOfYear.AREAS(form)
        areas[1]["partners"] = [{"name": "Anna", "share_percent": 40}, {"name": "Bernd", "share_percent": 60}]
        cfg = core.merged_config({"balance": {"roles": {k: v[2] for k, v in C.ACCOUNTS.items()}}, "areas": areas, "real_estate": [
            {"id": "p1", "name": "Parkweg", "area": "p", "category": homes["Parkweg"], "depreciation": {"share": 80, "completed": 1990}},
            {"id": "p2", "name": "Bahnweg", "area": "m", "category": homes["Bahnweg"]}]})
        cfg["tax"]["vat"] = {"m": {"mode": "quarterly", "basis": "ist", "extension": False}}
        return core._shape(cfg)

    def read(self, led, cfg, labels, listed):
        """Every figure of every place, by where it stands -- what is called by a category stands under "*"; listed: MoneyMoney's list."""
        roles = report.account_roles(led, cfg)
        areas = core.bereiche_for(led, cfg)
        dss = {str(b["id"]): report.build_dataset(led, cfg, {}, self.TODAY, b, roles) for b in areas}
        regs = {}
        over = tax.build_tax(led, cfg, self.TODAY, areas, roles, registers=regs)
        out = {}
        for a, ds in dss.items():
            for s in ds["cashflow"]["sections"]:
                for z in s["rows"]:
                    for k, v in z["amounts"].items():
                        at = ("cash flow", a, s["name"], str(z.get("position") or z.get("key") or ""), str(k)[:4])
                        out[at] = round(out.get(at, 0) + v, 2)
        app = type("A", (), {"ledger": led, "config": cfg, "keep": lambda self, name, make, files=(): make(), "letters_issued": lambda self: []})()
        forms = {(a, y): service.rental_forms(app, a, y) for a in ("p", "m") for y in (2024, 2025, 2026)}
        area = next(b for b in areas if str(b["id"]) == "m")
        rows = tax.area_rows(led, cfg, area, roles)[0]
        returns = {y: vat.build_vat(rows, y, vat.settings(cfg, "m"), vat.rates(cfg), {}, {}, self.TODAY, {}) for y in (2024, 2025, 2026)}
        earned = valuation.cashflow_earnings(led, area, roles, cfg, self.TODAY)
        places = {"tax": over["entities"], "form": list(forms.items()), "register": regs, "investment": investments.build(led, cfg, dss, areas, roles, over),
                  "return": {y: [dict(p["exact"], **p["kz"]) for p in r["periods"]] for y, r in returns.items()},
                  "rates": [(c["side"], c["rate"], c["amount"]) for y in returns for c in returns[y]["rates"]], "earned": dict(vars(earned), months={m: list(v.values()) for m, v in earned.months.items()})}

        def walk(at, v):
            if isinstance(v, dict):
                for k, x in v.items():
                    walk(at + ("*" if str(k) in labels else str(k),), x)
            elif isinstance(v, (list, tuple, set)):
                for x in v:
                    walk(at, x)
            elif isinstance(v, float):
                out.setdefault(at, []).append(round(v, 2) + 0.0)
        for name, v in places.items():
            walk((name,), v)
        rows = core.positions_overview(led, cfg, [{"uuid": "c%d" % i, "path": p, "name": p.split("\\")[-1]} for i, p in enumerate(listed)], self.TODAY)["categories"]
        out[("positions",)] = [tuple(str(r.get(k)) for k in ("proposal", "buy", "property_name", "investment", "side", "count", "sum_12m")) for r in rows if r["count"]]          # (not the folders)
        # (a company's tax positions are its first levels: put elsewhere, one is two -- their sum stays)
        return {k: round(sum(v), 2) if k[0] == "tax" and "positions" in k else sorted(v) if isinstance(v, list) else v for k, v in out.items()}

    def test_random_renaming_everything(self):
        for seed in F.fuzz_seeds("Every category renamed"):
            rnd = random.Random(seed)
            form = rnd.choice(FORMS)
            txs, cats, homes = self.draw(rnd)
            layout, new = self.renamed(rnd, cats, homes)
            with self.subTest(seed=seed, layout=layout, form=form), F.case(seed):
                was = self.config(homes, form)
                before = C.make_ledger(txs)
                after = C.make_ledger([(i, a, d, x, dict(e, cat=new[e["cat"]])) for i, a, d, x, e in txs])
                old, now = list(cats), [new[c] for c in cats]
                if layout == "below":
                    old, now = old + list(homes.values()), now + ["Ast 0", "Ast 1"]
                ids = lambda names: [{"path": p, "uuid": "c%d" % i} for i, p in enumerate(names)]
                then = core.follow_categories(was, ids(old), ids(now), core.booked_sides(before, was))
                labels = {x for c in old + now for p in (report.norm_cat(c),) for x in [p] + p.split(" / ")}
                a, b = self.read(before, was, labels, cats), self.read(after, core._shape(then), labels, [new[c] for c in cats])
                self.assertEqual({k: v for k, v in a.items() if b.get(k) != v}, {k: v for k, v in b.items() if a.get(k) != v})


# --- three folders are enough -------------------------------------------------------------------------------------------------
# (five positions at first, 3.18.455 -- the same day decided otherwise: interest is one of an investment's costs, a tree keeps it
# under "Ausgaben"; a repayment needs a category of its own only for a loan without an account. The tests below changed with it.)
# what an investment pays and brings: line of the truth -> the names a fine tree gives it, each with the finer choice it stands for
FINE = {"property": {"income": (("Einnahmen\\Bruttomiete", "rent"), ("Einnahmen\\Stellplatzmiete", "rent"), ("Einnahmen\\Sonstige Einnahmen", None)),
                     "costs": (("Ausgaben\\Grundsteuer", "running"), ("Ausgaben\\Verwaltung", "running"), ("Ausgaben\\Sonstige Ausgaben", None)),
                     "invested": (("Kauf/Verkauf\\Kaufpreis", "purchase_price"), ("Kauf/Verkauf\\Kaufnebenkosten", "purchase_costs")),
                     "interest": (("Ausgaben\\Zinsen", "loan_interest"), ("Finanzierung\\Darlehenszinsen", "loan_interest")), "repayment": (("Ausgaben\\Tilgung", "repayment"),)},
        "stake": {"income": (("Einnahmen\\Ausschüttung", None), ("Einnahmen\\Gewinnanteil", None)), "costs": (("Ausgaben\\Beratung", None), ("Ausgaben\\Sonstige Ausgaben", None)),
                  "invested": (("Kauf/Verkauf\\Kaufpreis", "purchase_price"), ("Kauf/Verkauf\\Kaufnebenkosten", "purchase_costs")),
                  "interest": (("Ausgaben\\Zinsen", "loan_interest"),), "repayment": (("Ausgaben\\Tilgung", "repayment"),)}}
COARSE = {"income": ("Einnahmen", "Erträge", "Einkünfte"), "costs": ("Ausgaben", "Kosten", "Aufwand"), "invested": ("Kauf/Verkauf", "Kauf & Verkauf", "Kaufpreis & Investitionen", "An- und Verkauf")}
FOLDERS = {"income": "Einnahmen", "costs": "Ausgaben", "invested": "Kauf/Verkauf"}             # the three of a tree, as FINE names them
BASE_OF = {"income": "inv_income", "costs": "inv_costs", "invested": "inv_price", "interest": "inv_costs"}      # (interest: one of its costs; a repayment: none of the three)
LINES = ("income", "costs", "invested", "interest", "repayment")
EXACT = ("fine names", "folders named", "fine chosen")                # ways that say what each payment was for, to the line
COARSELY = ("coarse names", "coarse chosen", "folders chosen")        # ... ways that say which of the three (the interest among the costs)
LOOSE = ("one category", "none", "wrong")                             # ... and ways that do not


class CompanyBought(C.Reconciles):
    """A company bought privately, as people pay for one: a loan from a friend (paid back month by month, with interest), a loan the
    seller gives (the deposit credited to it), a second stage paid directly, notary and lawyer in stages, a dividend and a salary.
    However the deposit is booked, the investment's page says its price once, what buying cost apart, the dividend as what it
    brought -- the salary is work, not the investment's --, its value and what is still owed; the cash flow moves the bank's money,
    not a cent more."""
    TODAY = date(2026, 12, 1)
    OWN = {"bet": ("Beteiligung Firma X", "Privat", "participations", None, "offline"), "vd": ("Verkäuferdarlehen", "Privat", "liabilities", None, "offline"),
           "kd": ("Darlehen Kollege", "Privat", "liabilities", None, "offline")}
    X, U = "Privat\\Firma X\\", "Umbuchung"
    # the deposit: its category at the bank, at the loan (None: none, False: not booked there), the loan booked with its whole amount?
    WAYS = {"a transfer on both sides": (U, U, True), "price at the bank, nothing said at the loan": (X + "Kauf/Verkauf\\Kaufpreis", None, True),
            "price at the bank, a transfer at the loan": (X + "Kauf/Verkauf\\Kaufpreis", U, True),
            "the loan booked with what is left only": (X + "Kauf/Verkauf\\Kaufpreis", False, False)}

    def figures(self, way, start=date(2026, 1, 5), price=100000.0, deposit=20000.0, second=30000.0, costs=(1500.0, 2500.0), lent=40000.0, rate=4000.0, paid=10,
                interest=900.0, dividend=5000.0, salary=4000.0):
        at_bank, at_loan, whole = self.WAYS[way]
        c = lambda k: {"name": "Muster", "cat": k} if k else {"name": "Muster"}
        day = lambda n: start + timedelta(days=n)
        txs = [("giro", day(0), lent, c(self.U)), ("kd", day(0), -lent, c(self.U)),
               ("vd", day(5), -(price if whole else price - deposit), {}), ("bet", day(5), price, {}), ("giro", day(7), -deposit, c(at_bank))]
        if at_loan is not False:
            txs.append(("vd", day(7), deposit, c(at_loan)))
        txs += [("giro", day(56), -second, c(self.X + "Kauf/Verkauf\\Kaufpreis")), ("bet", day(56), second, {})]
        txs += [("giro", day(15 + 31 * i), -x, c(self.X + "Kauf/Verkauf\\Kaufnebenkosten")) for i, x in enumerate(costs)]
        for i in range(paid):
            txs += [("giro", day(27 + 30 * i), -rate, c(self.U)), ("kd", day(27 + 30 * i), rate, c(self.U))]
        txs += [("giro", day(300), -interest, c(self.X + "Ausgaben\\Zinsen")), ("giro", day(160), dividend, c(self.X + "Einnahmen\\Gewinnausschüttung")),
                ("giro", day(170), salary, c("Privat\\Einnahmen\\Gehalt"))]
        txs = [(i + 1,) + t for i, t in enumerate(txs)]
        with mock.patch.dict(C.ACCOUNTS, self.OWN):
            cfg = core._shape(core.merged_config({"balance": {"roles": {k: v[2] for k, v in C.ACCOUNTS.items()}}, "areas": C.LegalForms.areas("asset_partnership"), "investments": [
                {"id": "i1", "name": "Firma X", "area": "p", "kind": "participation", "accounts": ["Beteiligung Firma X"], "loans": ["Verkäuferdarlehen", "Darlehen Kollege"],
                 "categories": ["Privat\\Firma X"]}]}))
            led = C.make_ledger(txs)
            roles, areas = report.account_roles(led, cfg), core.bereiche_for(led, cfg)
            dss = {str(b["id"]): report.build_dataset(led, cfg, {}, self.TODAY, b, roles) for b in areas}
            page = next(i for i in investments.build(led, cfg, dss, areas, roles) if i["name"] == "Firma X")
        self.assertAddsUp({b["name"]: dss[str(b["id"])] for b in areas})
        flow = {s["name"]: round(sum(v for z in s["rows"] for v in z["amounts"].values()), 2) for s in dss["p"]["cashflow"]["sections"]}
        work = sum(v for s in dss["p"]["cashflow"]["sections"] for z in s["rows"] if z.get("row") == "pos_work_income" or "pos_work_income" in (z.get("lbl") or []) for v in z["amounts"].values())
        bank = round(sum(t[3] for t in txs if t[1] == "giro"), 2)
        return {k: v["total"] for k, v in page["lines"].items() if isinstance(v, dict) and v.get("total")}, (page.get("value"), page.get("debt")), flow, work, bank

    def test_a_company_bought_in_stages(self):
        got = {way: self.figures(way) for way in self.WAYS}
        for way, (lines, worth, flow, work, bank) in got.items():
            with self.subTest(way=way):
                self.assertEqual({k: lines.get(k) for k in ("price", "purchase_costs", "income", "interest")},
                                 {"price": -130000.0, "purchase_costs": -4000.0, "income": 5000.0, "interest": -900.0}, "the price once, the salary not its income")
                self.assertEqual(worth, (130000.0, 80000.0), "worth what was paid for it, owed: the seller's loan less its deposit")
                self.assertEqual(round(sum(flow[k] for k in ("income", "expenses", "investing", "financing")), 2), bank, "the cash flow moves the bank's money")
                self.assertEqual((work, flow["unclear"]), (4000.0, 0))
        # (the loan booked in full: the same rows, however the deposit is said)
        self.assertEqual(len({tuple(sorted(got[w][2].items())) for w in list(self.WAYS)[:3]}), 1, {w: got[w][2] for w in self.WAYS})
        # interest booked as part of the price is part of the price: said in the help, nothing Kontor can know
        self.assertEqual(self.figures("a transfer on both sides", interest=0.0)[0].get("interest"), None)

    def test_random_company_purchases(self):
        for seed in F.fuzz_seeds("Unternehmenskauf"):
            rnd = random.Random(seed)
            with self.subTest(seed=seed), F.case(seed):
                price, second = rnd.randrange(20, 400) * 1000.0, rnd.choice([0.0, rnd.randrange(1, 90) * 1000.0])
                deposit = round(price * rnd.choice([0.05, 0.1, 0.2, 0.5]), 2)
                rate, n = rnd.randrange(5, 60) * 100.0, rnd.randrange(1, 10)
                paid = rnd.randrange(0, n + 1)
                costs = tuple(rnd.randrange(3, 90) * 100.0 for _ in range(rnd.randrange(0, 4)))
                args = dict(start=date(2025, 1, 1) + timedelta(days=rnd.randrange(0, 370)), price=price, deposit=deposit, second=second or 1000.0, costs=costs, lent=rate * n, rate=rate, paid=paid,
                            interest=rnd.randrange(0, 40) * 50.0, dividend=rnd.randrange(0, 30) * 500.0, salary=rnd.randrange(1, 9) * 1000.0)
                second = args["second"]
                for way in rnd.sample(sorted(self.WAYS), 2):
                    lines, worth, flow, work, bank = self.figures(way, **args)
                    want = {"price": -(price + second), "purchase_costs": -sum(costs), "income": args["dividend"], "interest": -args["interest"]}
                    self.assertEqual({k: lines.get(k) or 0 for k in want}, {k: v or 0 for k, v in want.items()}, (way, args))
                    self.assertEqual(worth, (price + second, round(price - deposit + rate * (n - paid), 2)), (way, args))
                    self.assertEqual(round(sum(flow[k] for k in ("income", "expenses", "investing", "financing")), 2), bank, (way, args))
                    self.assertEqual((work, flow["unclear"]), (args["salary"], 0), (way, args))


class CoarseIsEnough(C.Reconciles):
    """Three folders are enough for whatever an investment pays or brings (core.INVESTMENT_BASE: its income, its costs, its purchase
    and sale): a category of any name, at any depth, given one of them counts exactly there -- on the investment's page, in the cash
    flow, in the tax --, the same as the finest tree of speaking names, but for the one thing only a finer category says: the
    interest of its loan stands among its costs (the sums the same). Only the repayment of a loan without an account is none of
    the three -- no cost: a category of its own. A folder's choice is the default for what lies in it: a level there that names its
    loan, its purchase, a deposit counts as that ("folders named": the tree as it is, each folder given its position). And with
    nothing categorised at all, with everything in one category or in the wrong one, no cent is lost: every month still adds up."""
    TODAY = date(2027, 3, 1)
    THINGS = (("property", "m", "kk", "Muster GbR\\Objekt A"), ("property", "p", "giro", "Privat\\Objekt C"), ("stake", "p", "giro", "Privat\\Firma Alpha"))

    def life(self, rnd):
        """What happens to each thing: [(thing, line of the truth, which of its fine names, day, amount)]."""
        out = []
        for n, (kind, _, _, _) in enumerate(self.THINGS):
            bought = date(2025, rnd.randint(1, 6), rnd.randint(1, 28))
            for line, names in FINE[kind].items():
                for k in range(len(names)):
                    for _ in range(rnd.randint(1, 4) if line != "invested" else 1):
                        a = float(rnd.randint(80, 600) * 1000) if line == "invested" and k == 0 else round(rnd.uniform(20, 900), 2)
                        out.append((n, line, k, bought + timedelta(days=0 if line == "invested" else rnd.randint(1, 500)), a if line == "income" else -a))
        return out

    def says_more(self, name, n, base):
        """Whether a category of this name says something finer within what it is chosen for ("Rücklage" among the costs): it is read
        so then (test_a_name_may_say_more) -- every other name says nothing there."""
        branch = self.THINGS[n][3]
        key = next((k for k, x, y in core.INVESTMENT_BASE if base in (x, y) and base not in report.PURPOSES), None)
        reads = report.read_for(report.norm_cat(branch + "\\" + name + " 0"), self.config(False), base in ("rental", "capital_income"))
        return reads in dict(core.INVESTMENT_FINER).get(key, ()) and reads not in ("rent", "running")

    def written(self, life, way, rnd):
        """The bookings of a life in one way of writing them down, and what is chosen under Cashflow-Positionen for it."""
        txs, chosen, pots = [], {}, {}

        def pot(key, n, said):
            if key not in pots:
                name = rnd.choice(MISLEADING)
                while self.says_more(name, n, said):
                    name = rnd.choice(MISLEADING)
                pots[key] = "%s %d" % (name, len(pots))
            return pots[key]
        every = [b + "\\" + c for kind, _, _, b in self.THINGS for names in FINE[kind].values() for c, _ in names]
        coarse = {(n, line): rnd.choice(names) for n in range(len(self.THINGS)) for line, names in COARSE.items()}
        of = lambda kind, line: "repayment" if line == "repayment" else next(v for key, a, b in core.INVESTMENT_BASE for v in ((a if kind == "property" else b),) if key == BASE_OF[line])
        for i, (n, line, k, day, amount) in enumerate(life, 1):
            kind, _, bank, branch = self.THINGS[n]
            base, kept = of(kind, line), "costs" if line == "interest" else line           # (kept: the folder a coarse tree has for it)
            fine, finer = FINE[kind][line][k]
            said = (finer or base) if way == "fine chosen" else base
            if way in ("fine names", "folders named"):
                cat = branch + "\\" + fine
                if way == "folders named":                    # (the tree as it is, each of its three folders given its position)
                    chosen.update({branch + "\\" + f: of(kind, l) for l, f in FOLDERS.items()})
            elif way == "coarse names":
                cat = branch + "\\" + (coarse[(n, kept)] if line != "repayment" else "Tilgung")
            elif way in ("coarse chosen", "fine chosen"):
                cat = branch + "\\" + (pot((n, line, k), n, said) if way == "fine chosen" else pot((n, kept, 0), n, said))
                chosen[cat] = said
            elif way == "folders chosen":
                folder = branch + "\\" + pot((n, kept, 0), n, said)
                cat, chosen[folder] = "%s\\Topf %d" % (folder, k), said
            else:
                cat = {"one category": branch, "none": "", "wrong": rnd.choice(every)}[way]
            txs.append((i, bank, day, amount, dict({"name": "Muster", "purpose": rnd.choice(("", "Rechnung", "Zahlung"))}, **({"cat": cat} if cat else {}))))
        return txs, chosen

    OWN = {"oa": ("Objekt A", "Muster GbR", "real_estate", None, "offline"), "oc": ("Objekt C", "Privat", "real_estate", None, "offline"),
           "fa": ("Firma Alpha", "Privat", "participations", None, "offline")}

    def config(self, linked):
        with mock.patch.dict(C.ACCOUNTS, self.OWN):
            homes = [dict({"id": "h%d" % n, "name": b.split("\\")[-1], "area": a, "category": b, "depreciation": {"completed": 1980, "share": 80, "from": "2025-01"}},
                          **({"property_account": b.split("\\")[-1]} if linked else {})) for n, (kind, a, _, b) in enumerate(self.THINGS) if kind == "property"]
            return core.merged_config({"balance": {"roles": {k: v[2] for k, v in C.ACCOUNTS.items()}}, "areas": C.LegalForms.areas("asset_partnership"), "real_estate": homes,
                                       "investments": [{"id": "iv1", "name": "Firma Alpha", "kind": "participation", "area": "p", "accounts": ["Firma Alpha"], "categories": ["Privat\\Firma Alpha"]}]})

    def figures(self, txs, chosen, linked):
        with mock.patch.dict(C.ACCOUNTS, self.OWN):
            cfg, led = self.config(linked), C.make_ledger(txs)
            cfg = core._shape(core.save_positions(cfg, {"positions": chosen}, led))            # (as the page saves them: each one is a choice it offers)
            roles, areas = report.account_roles(led, cfg), core.bereiche_for(led, cfg)
            dss = {str(b["id"]): report.build_dataset(led, cfg, {}, self.TODAY, b, roles) for b in areas}
            over = tax.build_tax(led, cfg, self.TODAY, areas, roles)
            pages = {}
            for i in investments.build(led, cfg, dss, areas, roles, over):
                x = {k: round(i["lines"][k]["total"], 2) for k in investments.CASH}
                pages[i["name"]] = {"income": x["income"], "costs": x["costs"], "invested": round(x["price"] + x["purchase_costs"] + x["proceeds"] + x["sale_costs"], 2),
                                    "interest": x["interest"], "repayment": x["repayment"], "else": round(x["vat"] + x["drawdown"], 2)}
            # (what is written off is the same but for one thing only a finer category says: what buying it cost has its share of land,
            # building work has none -- a payment in a category for both is read as the work)
            taxes = {(e["name"], y, n): (round(o.get("income_sum") or 0, 2), round(o.get("deductible_costs") or 0, 2), round(o.get("loan_interest") or 0, 2))
                     for e in over["entities"] for y, v in e["years"].items() for n, o in (v.get("properties_list") or {}).items()}
            flow = {(k, s["name"]): round(sum(sum(z["amounts"].values()) for z in s["rows"]), 2) for k, ds in dss.items() for s in ds["cashflow"]["sections"] if s["name"] in report.CASH_SECTIONS}
            return pages, taxes, {k: v for k, v in flow.items() if v}, {b["name"]: dss[str(b["id"])] for b in areas}

    def test_the_menu_is_whole(self):
        """Every choice the menu of an investment's category offers is one Kontor takes, each once; the three lead it."""
        self.assertEqual([k for k, _, _ in core.INVESTMENT_BASE], ["inv_income", "inv_costs", "inv_price"])
        for is_property in (True, False):
            m = core.investment_menu(is_property)
            offered = [v for _, v in m["base"]] + [v for _, vs in m["finer"] for v in vs] + m["loan"] + m["other"]
            self.assertEqual(m["loan"], ["loan_interest", "repayment"], "its loan without an account: apart from the three")
            self.assertEqual(len(offered), len(set(offered)), "nothing offered twice")
            self.assertEqual([k for k, _ in m["base"]], [k for k, _, _ in core.INVESTMENT_BASE])
            self.assertTrue(all(v in report.POS or v in report.PURPOSES or v == "transfer" for v in offered), offered)
            core.save_positions({}, {"positions": {"Topf %d" % n: v for n, v in enumerate(offered)}}, None)
        self.assertEqual(set(report.PURPOSES) - set(v for _, vs in core.investment_menu(True)["finer"] for v in vs) - set(core.INVESTMENT_OTHER), {"invested"}, "each finer purpose has its place")
        self.assertTrue({k for k, _ in core.INVESTMENT_FINER} <= {k for k, _, _ in core.INVESTMENT_BASE}, "finer only below one of the three")

    def test_recommended_is_what_can_be_chosen(self):
        """The recommended categories of an investment are the three its menu leads with: the same rows in the same order (web/app.js,
        KB_ROWS), under the same names (web/i18n.js: kb_<key> the card's, kp_b_<key> the menu's) -- and every choice has its text."""
        import json
        import re
        web = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web")
        js, txt = (open(os.path.join(web, n), encoding="utf-8").read() for n in ("app.js", "i18n.js"))
        cat = json.loads(txt[txt.index("{"):txt.rindex("}") + 1])
        tree = js[js.index("const KB_ROWS = ["):]
        self.assertEqual(re.findall(r"\['(inv_\w+)'", tree[:tree.index("];")]), [k for k, _, _ in core.INVESTMENT_BASE])
        for k, _, _ in core.INVESTMENT_BASE:
            self.assertEqual(cat["kp_b_" + k][0], cat["kb_" + k][0], k)                       # (German: one name for both)
            self.assertIn(cat["kp_b_" + k][1].lower(), cat["kb_" + k][1].lower(), k)          # (English: the card names the German category, with the menu's word)
            self.assertIn("kb_%s_tip" % k, cat)
        for is_property in (True, False):
            m = core.investment_menu(is_property)
            self.assertFalse([v for v in [x for _, vs in m["finer"] for x in vs] + m["loan"] + m["other"] if "pos_" + v not in cat])

    def test_named_as_it_is_read(self):
        """What Kontor reads from a name stands in the menu as what it is: rent where the name says rent, else the property's income."""
        for rel, reads, shown in (("Einnahmen / Bruttomiete", "rent", "rent"), ("Einnahmen / Sonstige Einnahmen", "rent", "rental"), ("Erträge", "rent", "rental"),
                                  ("Guthabenzinsen", "rent", "rental"), ("Erstattung Versicherung", "rent", "rental"), ("Stellplatzmiete", "rent", "rent"),
                                  ("Ausgaben / Grundsteuer", "running", "property_costs"), ("Hausgeld", "hoa", "hoa"), ("Kaufpreis", "purchase_price", "purchase_price")):
            self.assertEqual(core.shown_reading(reads, rel, True), shown, rel)
        self.assertIsNone(core.shown_reading("rent", "Topf", False)); self.assertEqual(core.shown_reading("purchase_price", "Kauf", False), "purchase_price")

    # what lies in the folders of an investment, some of it where it does not belong: (folder, name, line of its page, money in)
    LAID = {"property": (("Einnahmen", "Miete", "income", 1), ("Einnahmen", "Immobilienverkauf", "invested", 1), ("Ausgaben", "Grundsteuer", "costs", -1), ("Ausgaben", "Tilgung", "repayment", -1),
                         ("Ausgaben", "Zinsen", "interest", -1), ("Ausgaben", "Kaufpreis", "invested", -1), ("Kauf", "Kaufnebenkosten", "invested", -1)),
            "stake": (("Einnahmen", "Gewinnausschüttung", "income", 1), ("Einnahmen", "Verkauf", "invested", 1), ("Ausgaben", "Beratung", "costs", -1), ("Ausgaben", "Tilgung", "repayment", -1),
                      ("Ausgaben", "Zinsen", "interest", -1), ("Ausgaben", "Kaufpreis", "invested", -1), ("Kauf", "Kaufpreis", "invested", -1))}

    def laid(self, rnd, beside):
        """An investment's payments in three folders, each named by what it is -> (bookings, truth per thing, per section). beside: the
        folders of Objekt C stand by themselves, without a branch of its own ("Weitere Kategorien")."""
        txs, pages, flow = [], {}, defaultdict(float)
        for n, (kind, area, bank, branch) in enumerate(self.THINGS):
            page = pages[branch.split("\\")[-1]] = {k: 0.0 for k in ("income", "costs", "invested", "interest", "repayment", "else")}
            for folder, name, line, way in self.LAID[kind]:
                for _ in range(rnd.randint(1, 3)):
                    amount = way * round(rnd.uniform(20, 900) * (100 if line == "invested" else 1), 2)
                    at = "Privat\\C " if beside and branch == "Privat\\Objekt C" else branch + "\\"
                    txs.append((len(txs) + 1, bank, date(2025, 1, 5) + timedelta(days=rnd.randint(0, 600)), amount, {"name": "Muster", "cat": at + folder + "\\" + name}))
                    page[line] = round(page[line] + amount, 2)
                    flow[(area, {"costs": "expenses", "invested": "investing", "income": "income" if kind == "property" else "investing"}.get(line, "financing"))] += amount
        return txs, pages, {k: round(v, 2) for k, v in flow.items() if round(v, 2)}

    def besides(self, on):
        """... Objekt C with its folders beside each other, no branch."""
        plain = self.config

        def config(linked):
            cfg = plain(linked)
            for x in cfg["real_estate"] if on else ():
                if x.get("category") == "Privat\\Objekt C":
                    x.pop("category"); x["categories"] = ["Privat\\C " + f for f in ("Einnahmen", "Ausgaben", "Kauf")]
            return cfg
        return mock.patch.object(self, "config", config)

    def moved(self, txs, chosen, to):
        """The same after categories were renamed or moved in MoneyMoney (to: old path -> new) and Kontor followed."""
        paths = sorted({t[4]["cat"] for t in txs} | {t[4]["cat"].rsplit("\\", 1)[0] for t in txs} | {b for _, _, _, b in self.THINGS} | {"Privat", "Muster GbR"})
        cats = lambda new: [{"uuid": "U%d" % i, "path": to.get(p, p) if new else p} for i, p in enumerate(paths)]
        with mock.patch.dict(C.ACCOUNTS, self.OWN):
            led, cfg = C.make_ledger(txs), self.config(False)
            cfg = core._shape(core.save_positions(cfg, {"positions": chosen}, led))
            cfg = core.follow_categories(cfg, cats(False), cats(True), core.booked_sides(led, cfg)) or cfg
        with mock.patch.object(self, "config", lambda linked: cfg), mock.patch.object(core, "save_positions", lambda c, body, led: c):
            return self.figures([(i, a, d, v, dict(x, cat=to.get(x["cat"], x["cat"]))) for i, a, d, v, x in txs], {}, False)

    def test_random_folders_chosen_and_moved(self):
        """Income or costs chosen for a folder of an investment, or for its whole branch, never takes its loan, its purchase or sale with
        it -- a property's, a stake's, one whose folders stand beside each other --, no row of these is locked, and what is moved out of the
        folder in MoneyMoney or renamed stays what it was: a repayment is no cost, neither before nor after, in no year."""
        for seed in F.fuzz_seeds("Folders of an investment, chosen and moved"):
            rnd = random.Random(seed)
            beside = rnd.random() < 0.4
            with self.subTest(seed=seed, beside=beside), F.case(seed), self.besides(beside):
                txs, pages, flow = self.laid(rnd, beside)
                chosen, home, whole = {}, {}, set()
                for n, (kind, _, _, b) in enumerate(self.THINGS):
                    side = beside and b == "Privat\\Objekt C"
                    at = "Privat\\C " if side else b + "\\"
                    says = {f: (y if kind == "property" else z) for f, (_, y, z) in zip(("Einnahmen", "Ausgaben", "Kauf"), core.INVESTMENT_BASE)}
                    chosen.update({at + f: v for f, v in says.items() if rnd.random() < 0.7})
                    if not side and rnd.random() < 0.3:
                        chosen[b] = says["Einnahmen"]
                        whole |= {b.split("\\")[-1]} if kind == "stake" else set()       # (its costs: named by nothing, the default of the whole counts for them)
                    home.update({at + f + "\\" + name: b if not side else "Privat" for f, name, _, _ in self.LAID[kind]})
                same = lambda got: {n: dict(x, income=0, costs=round(x["income"] + x["costs"], 2)) if n in whole else x for n, x in got.items()}
                all_in = lambda f: {k: v for k, v in f.items() if not (whole and k[0] == "p" and k[1] in ("expenses", "investing"))}
                got = self.figures(txs, chosen, False)
                self.assertAddsUp(got[3])
                self.assertEqual((same(got[0]), all_in(got[2])), (same(pages), all_in(flow)), chosen)
                self.assertEqual(got[1], self.figures(txs, {}, False)[1], "the tax: as with nothing chosen")
                with mock.patch.dict(C.ACCOUNTS, self.OWN):
                    led = C.make_ledger(txs)
                    cfg = core._shape(core.save_positions(self.config(False), {"positions": chosen}, led))
                    rows = core.positions_overview(led, cfg, [{"uuid": "U%d" % i, "path": p} for i, p in enumerate(sorted({t[4]["cat"] for t in txs}))], self.TODAY)["categories"]
                self.assertEqual({r["path"]: r["by"] for r in rows if r["path"].split(" / ")[-1] in ("Tilgung", "Zinsen", "Kaufpreis", "Verkauf", "Immobilienverkauf") and r["by"]
                                  and "Kauf" not in r["by"].split(" / ")[-1]}, {}, "locked")
                to = {}
                for i, p in enumerate(sorted(home)):
                    name = p.split("\\")[-1]
                    if rnd.random() < 0.5:
                        to[p] = rnd.choice((home[p] + "\\%s %d" % (name, i), home[p] + "\\Topf %d" % i, p.rsplit("\\", 1)[0] + "\\Topf %d" % i, home[p] + "\\Kredit\\%s %d" % (name, i)))
                after = self.moved(txs, chosen, to)
                self.assertAddsUp(after[3])
                self.assertEqual(after[:3], got[:3], (chosen, to))

    def test_random_stakes_in_the_tax(self):
        """A stake of yours and one of the partnership's, income or costs chosen for its folders or for all of it: in the tax its purchase,
        its sale and its loan are what they are with nothing chosen -- no expense of letting, no income from capital --, and a payment to
        your own company in such a category stays what it is there as well."""
        things = (("stake", "p", "giro", "Privat\\Firma Alpha"), ("stake", "m", "kk", "Muster GbR\\Beta"))
        apart = ("Verkauf", "Kaufpreis", "Tilgung")
        for seed in F.fuzz_seeds("Stakes in the tax, chosen by folder"):
            rnd = random.Random(seed)
            with self.subTest(seed=seed), F.case(seed), mock.patch.object(self, "THINGS", things):
                txs, _, _ = self.laid(rnd, False)
                for a, rel in ((1, "Ausgaben\\Tilgung"), (2, "Ausgaben\\Kaufpreis"), (3, "Einnahmen\\Verkauf")):          # (to and from the partnership: one account's booking and the other's)
                    v, day = round(rnd.uniform(1000, 9000), 2) * (1 if a == 3 else -1), date(2025, 6, a)
                    txs += [(len(txs) + 1, "giro", day, v, {"name": "Muster", "cat": "Privat\\Firma Alpha\\" + rel, "iban": "DE21"}),
                            (len(txs) + 2, "kk", day, -v, {"name": "Muster", "cat": "Muster GbR\\Gesellschafter", "iban": "DE11"})]
                chosen = {}
                for _, _, _, b in things:
                    chosen.update({b + "\\" + f: v for f, v in (("Einnahmen", "capital_income"), ("Ausgaben", "other_expenses")) if rnd.random() < 0.7})
                    if rnd.random() < 0.3:
                        chosen[b] = "capital_income"
                got = []
                for said in ({}, chosen):
                    cfg = self.config(False)
                    cfg["real_estate"] = []
                    cfg["investments"].append({"id": "iv2", "name": "Beta", "kind": "participation", "area": "m", "accounts": [], "categories": ["Muster GbR\\Beta"]})
                    with mock.patch.dict(C.ACCOUNTS, self.OWN):
                        led = C.make_ledger(txs)
                        cfg = core._shape(core.save_positions(cfg, {"positions": said}, led))
                        roles, areas = report.account_roles(led, cfg), core.bereiche_for(led, cfg)
                        over = tax.build_tax(led, cfg, self.TODAY, areas, roles)
                        dss = {str(b["id"]): report.build_dataset(led, cfg, {}, self.TODAY, b, roles) for b in areas}
                        self.assertAddsUp({b["name"]: dss[str(b["id"])] for b in areas})
                    years = [(e["name"], y, v) for e in over["entities"] for y, v in e["years"].items()]
                    got.append(({(n, y, pos, c["path"]): c["amount"] for n, y, v in years for pos, x in v["positions"].items() for c in x["categories"] if c["path"].split(" / ")[-1] in apart},
                                {(n, y, k): round(sum(o.get(k) or 0 for o in (v.get("properties_list") or {}).values()), 2) for n, y, v in years for k in ("income_sum", "loan_interest")},
                                {z["row"]: z["amounts"] for z in next(s for s in dss["m"]["cashflow"]["sections"] if s["name"] == "financing")["rows"]},
                                {z["row"]: z["amounts"] for s in dss["p"]["cashflow"]["sections"] for z in s["rows"] if "Einlage" in z["row"]}))
                self.assertEqual(got[1], got[0], chosen)
                self.assertTrue(got[0][3], "your own company's money: paid in")
                self.assertFalse([k for k in got[0][0] if "Vermietung" in k[2] or "KAP" in k[2]])

    def test_paid_for_what_another_area_holds(self):
        """The partnership pays for a property and a stake that are yours: the position proposed for a folder, chosen for it, changes no
        figure of its cash flow or its tax -- its purchase, its sale, its loan there stay what they are without a choice."""
        for thing, says in (("Privat\\Objekt C", {"Einnahmen": "rental", "Ausgaben": "property_costs"}), ("Privat\\Firma Alpha", {"Einnahmen": "other_income", "Ausgaben": "other_expenses"})):
            txs = [(i, "kk", date(2025, 3, i), v, {"name": "Muster", "cat": thing + "\\" + rel}) for i, (rel, v) in enumerate(
                (("Ausgaben\\Tilgung", -1000.0), ("Ausgaben\\Kaufpreis", -5500.0), ("Ausgaben\\Zinsen", -40.0), ("Einnahmen\\Verkauf", 2000.0)), 1)]
            got = [self.figures(txs, chosen, False) for chosen in ({}, {thing + "\\" + f: v for f, v in says.items()})]
            for g in got:
                self.assertAddsUp(g[3])
            self.assertEqual(got[1][:3], got[0][:3], thing)
            self.assertEqual(got[0][2][("m", "financing")], -1040.0, thing)

    def test_random_price_whatever_account_is_chosen(self):
        """A property's price and what buying it cost, paid from the bank or by the seller's loan, booked on the property's account too or
        only named by its IBAN, the category on this side or that: its page says the same with its account chosen as with its category alone."""
        own = {"oa": ("Objekt A", "Muster GbR", "real_estate", "DE77", "offline"), "sd": ("Darlehen Zwei", "Muster GbR", "liabilities", None, "offline"),
               "td": ("Darlehen Eins", "Muster GbR", "liabilities", None, "offline"),
               "vd": ("Verkäuferdarlehen", "Muster GbR", "liabilities", "DE79", "offline")}
        for seed in F.fuzz_seeds("Price with and without the property's account"):
            rnd = random.Random(seed)
            with self.subTest(seed=seed), F.case(seed), mock.patch.dict(C.ACCOUNTS, own):
                txs, want, at = [], defaultdict(float), "Muster GbR\\Objekt A\\Kauf\\"
                if rnd.random() < 0.5:                          # (a loan paid off by another one later: no purchase)
                    old = float(rnd.randint(10, 300) * 1000 + 7)
                    txs += [(1, "sd", date(2026, 3, 4), -old, {"name": "Bank"}), (2, "td", date(2026, 3, 4), old, {"name": "Bank", "cat": "Muster GbR\\Objekt A\\Ausgaben\\Tilgung"}), (3, "td", date(2024, 1, 2), -old, {"name": "Anfangsstand"})]
                for i, (name, line) in enumerate((("Kaufpreis", "price"), ("Kaufnebenkosten", "purchase_costs"), ("Kaufpreis", "price"))):
                    day, v = date(2025, 2 + 3 * i, rnd.randint(1, 25)), float(rnd.randint(10, 300) * 1000 + i)
                    lent = rnd.random() < 0.4
                    way = rnd.choice(["both", "there", "loan"]) if lent else rnd.choice(["both", "iban", "there"])
                    txs.append((len(txs) + 1, "vd" if lent else "kk", day, -v, {"name": "Muster", "cat": at + name if way not in ("there", "loan") else "Muster GbR\\Darlehen" if way == "loan" else "Umbuchung", **({"iban": "DE77"} if way in ("iban", "loan") else {})}))
                    if way != "iban":
                        txs.append((len(txs) + 1, "oa", day, v, {"name": "Muster", **({"cat": at + name} if way in ("there", "loan") else {}), **({"iban": "DE79"} if way == "loan" else {})}))
                    want[line] -= v
                    want["drawdown"] += v if lent else 0.0
                for linked in (True, False):
                    home = dict({"id": "h", "name": "Objekt A", "area": "m", "category": "Muster GbR\\Objekt A", "depreciation": {"completed": 1980, "share": 80}}, **({"property_account": "Objekt A"} if linked else {}))
                    cfg = core._shape(core.merged_config({"balance": {"roles": {k: v[2] for k, v in C.ACCOUNTS.items()}}, "areas": C.LegalForms.areas("asset_partnership"), "real_estate": [home]}))
                    led = C.make_ledger(txs)
                    roles, areas = report.account_roles(led, cfg), core.bereiche_for(led, cfg)
                    dss = {str(b["id"]): report.build_dataset(led, cfg, {}, self.TODAY, b, roles) for b in areas}
                    self.assertAddsUp({b["name"]: dss[str(b["id"])] for b in areas})
                    regs = {}
                    page = investments.build(led, cfg, dss, areas, roles, tax.build_tax(led, cfg, self.TODAY, areas, roles, registers=regs))[0]
                    self.assertEqual({k: x["total"] for k, x in page["lines"].items() if x["total"]}, {k: v for k, v in want.items() if v}, "account chosen: %s, %s" % (linked, txs))
                    # the register of its depreciation knows the very same payments, each as what it was
                    whole = -want["price"] - want["purchase_costs"]
                    self.assertAlmostEqual(-sum(b["amount"] for b in regs["h"]["bookings"]), whole, 2, "account chosen: %s, %s" % (linked, txs))
                    self.assertAlmostEqual(regs["h"]["building"]["cost"] + regs["h"]["land"], whole, 1, "account chosen: %s, %s" % (linked, txs))

    def test_a_folders_choice_leaves_the_loan_alone(self):
        """... each of the three by itself, and the VAT proposed follows the choice that counts, not one kept without effect below it."""
        rnd = random.Random(1)
        for beside, b, chosen in ((True, "Objekt C", {"Privat\\C Ausgaben": "property_costs"}), (False, "Firma Alpha", {"Privat\\Firma Alpha\\Einnahmen": "capital_income"}),
                                  (False, "Objekt C", {"Privat\\Objekt C\\Ausgaben": "property_costs"})):
            with self.besides(beside):
                txs, pages, flow = self.laid(rnd, beside)
                self.assertEqual(self.figures(txs, chosen, False)[0][b], pages[b], chosen)
                at = next(p for p in (t[4]["cat"] for t in txs) if p.endswith("\\Tilgung") and p.startswith(("Privat\\C ", "Privat\\" + b)))
                after = self.moved(txs, chosen, {at: "Privat\\%sTilgung alt" % ("" if beside else b + "\\")})
                self.assertEqual((after[0][b], after[2]), (pages[b], flow), chosen)
        import vat
        group, c = "Muster GbR / Abgaben", "Muster GbR / Abgaben / Büro"
        for own in ({}, {c: "operations"}):
            cfg = {"cashflow": {"positions": dict({group: "vat"}, **own)}}
            self.assertEqual(vat.choice_of(c, vat.rates(cfg), False)[1], "none", own)

    def test_a_name_may_say_more(self):
        """A choice is never overruled by a name: chosen as a cost of the property, a category counts there. Its name may only say
        which cost (what is paid into the reserve is no expense yet, a kitchen is written off) -- exactly as if you had chosen that
        finer one for a category of any name; and the finer choice counts against the name."""
        for name, finer in (("Rücklage", "reserve"), ("Einbauküche", "inventory")):
            got = {}
            for way, cat, said in (("the name", name, "property_costs"), ("the choice", "Topf", finer), ("against the name", name, "running"), ("nothing said", "Topf", "property_costs")):
                txs = [(1, "giro", date(2025, 3, 3), -300000.0, {"name": "Muster", "cat": "Privat\\Objekt C\\Kauf\\Kaufpreis"}),
                       (2, "giro", date(2025, 6, 2), 900.0, {"name": "Muster", "cat": "Privat\\Objekt C\\Miete"}),
                       (3, "giro", date(2025, 7, 1), -1200.0, {"name": "Muster", "cat": "Privat\\Objekt C\\" + cat})]
                pages, taxes, flow, named = self.figures(txs, {"Privat\\Objekt C\\" + cat: said}, False)
                self.assertAddsUp(named)
                self.assertEqual((pages["Objekt C"]["costs"], flow[("p", "expenses")]), (-1200.0, -1200.0), "%s, %s: a cost of the property" % (name, way))
                got[way] = taxes[("Privat", "2025", "Objekt C")]
            self.assertEqual(got["the name"], got["the choice"], name)
            self.assertEqual(got["against the name"], got["nothing said"], name)
            self.assertEqual(got["nothing said"][1], -1200.0, "an expense of the year")
            self.assertEqual(got["the name"][1], 0, "%s: no expense of the year" % name)

    def test_the_same_name_twice_is_two_kinds(self):
        """A tree with the same folders below every property has names twice ("Einnahmen / Sonstiges", "Ausgaben / Sonstiges"): in the
        tax each is a kind of its own -- under one name what one brought was taken off what the other cost (income and expenses both
        too low, the result alone right)."""
        txs = [(1, "giro", date(2025, 6, 2), 900.0, {"name": "Muster", "cat": "Privat\\Objekt C\\Einnahmen\\Sonstiges"}),
               (2, "giro", date(2025, 7, 1), -350.0, {"name": "Muster", "cat": "Privat\\Objekt C\\Ausgaben\\Sonstiges"}),
               (3, "giro", date(2025, 8, 1), -40.0, {"name": "Muster", "cat": "Privat\\Objekt C\\Ausgaben\\Grundsteuer"})]
        with mock.patch.dict(C.ACCOUNTS, self.OWN):
            cfg, led = self.config(False), C.make_ledger(txs)
            areas = core.bereiche_for(led, cfg)
            o = next(e for e in tax.build_tax(led, cfg, self.TODAY, areas, report.account_roles(led, cfg))["entities"] if e["name"] == "Privat")["years"]["2025"]["properties_list"]["Objekt C"]
        self.assertEqual((o["income_sum"], o["deductible_costs"]), (900.0, -390.0))
        self.assertEqual(o["kinds"], {"Einnahmen › Sonstiges": 900.0, "Ausgaben › Sonstiges": -350.0, "Grundsteuer": -40.0})

    def test_a_folder_is_the_default_in_it(self):
        """A position chosen for a folder counts for what lies in it -- but a level there that names the repayment of its loan, its
        interest, its purchase or a deposit counts as that, shown as Kontor's reading on its own row: "Ausgaben" given the property's
        costs never makes "Ausgaben / Tilgung" a cost (deducted in the tax, silently). The folder's own name is no word of the levels
        in it; chosen for such a category itself, the position counts whatever the name; a finer choice for the folder holds for all
        in it -- as the folder's does for every level that names nothing of the kind, whatever is chosen for that one."""
        def read(folder, said, level, on=None):
            txs = [(1, "giro", date(2025, 3, 3), -300000.0, {"name": "Muster", "cat": "Privat\\Objekt C\\Kauf\\Kaufpreis"}),
                   (2, "giro", date(2025, 6, 2), 900.0, {"name": "Muster", "cat": "Privat\\Objekt C\\Miete"}),
                   (3, "giro", date(2025, 7, 1), -1200.0, {"name": "Muster", "cat": "Privat\\Objekt C\\%s\\%s" % (folder, level)}),
                   (4, "giro", date(2025, 7, 2), -500.0, {"name": "Muster", "cat": "Privat\\Firma Alpha\\%s\\%s" % (folder, level)})]
            chosen = {"Privat\\Objekt C\\" + folder: said, "Privat\\Firma Alpha\\" + folder: "other_expenses" if said == "property_costs" else said}
            if on:
                chosen.update({"Privat\\Objekt C\\%s\\%s" % (folder, level): on, "Privat\\Firma Alpha\\%s\\%s" % (folder, level): "other_expenses" if on == "property_costs" else on})
            pages, taxes, flow, named = self.figures(txs, chosen, False)
            self.assertAddsUp(named)
            return {k: v for k, v in pages["Objekt C"].items() if v and k not in ("income", "invested")}, {k: v for k, v in pages["Firma Alpha"].items() if v}, taxes[("Privat", "2025", "Objekt C")]
        for level, line in (("Tilgung", "repayment"), ("Zinsen", "interest"), ("Darlehenszins", "interest")):
            home, firm, taxed = read("Ausgaben", "property_costs", level)
            self.assertEqual((home, firm), ({line: -1200.0}, {line: -500.0}), level)
            self.assertEqual(taxed, (900.0, -1200.0 if line == "interest" else 0, 0), "%s: interest is an expense of the year, a repayment none" % level)
            home, firm, taxed = read("Ausgaben", "property_costs", level, "property_costs")       # (chosen for the category itself: final)
            self.assertEqual((home, firm, taxed), ({"costs": -1200.0}, {"costs": -500.0}, (900.0, -1200.0, 0)), level)
        self.assertEqual(read("Ausgaben", "property_costs", "Grundsteuer")[:2], ({"costs": -1200.0}, {"costs": -500.0}))
        self.assertEqual(read("Tilgung", "property_costs", "Topf 1")[:2], ({"costs": -1200.0}, {"costs": -500.0}), "the folder's own name says nothing about what is in it")
        self.assertEqual(read("Tilgung", "property_costs", "Zinsen")[:2], ({"interest": -1200.0}, {"interest": -500.0}))
        self.assertEqual(read("Ausgaben", "running", "Tilgung")[0], {"costs": -1200.0}, "a finer choice for the folder holds against the names in it")
        # a group's choice holds for every category in it, over what one says for itself (report.ruling) -- but for these levels:
        # what is chosen for "Grundsteuer" there is kept without effect, what is chosen for "Tilgung" counts (above)
        home, firm, taxed = read("Ausgaben", "property_costs", "Grundsteuer", "repayment")
        self.assertEqual((home, firm, taxed), ({"costs": -1200.0}, {"costs": -500.0}, (900.0, -1200.0, 0)), "the folder's choice rules what names nothing more")
        self.assertEqual(read("Ausgaben", "running", "Tilgung", "repayment")[0], {"costs": -1200.0}, "a finer choice for the folder rules all in it")
        self.assertEqual(read("Ausgaben", "property_costs", "Kaufnebenkosten")[0], {}, "what buying it cost: with its price")

    def check(self, seed):
        rnd = random.Random(seed)
        life, linked = self.life(rnd), rnd.random() < 0.5
        truth = {b.split("\\")[-1]: {line: round(sum(a for m, l, _, _, a in life if m == n and l == line), 2) for line in LINES} for n, (_, _, _, b) in enumerate(self.THINGS)}
        paid = {(a, s): round(sign * sum(x for m, l, _, _, x in life if l == "interest" and self.THINGS[m][1] == a), 2) for a in {t[1] for t in self.THINGS} for s, sign in (("expenses", 1), ("financing", -1))}
        first = None
        for way in EXACT + COARSELY:
            with self.subTest(seed=seed, way=way, linked=linked):
                txs, chosen = self.written(life, way, random.Random(seed))
                pages, taxes, flow, named = self.figures(txs, chosen, linked)
                self.assertFalse([k for k in flow if k[1] == "unclear"], "nothing left to ask")
                self.assertAddsUp(named)
                if way in EXACT:
                    self.assertEqual(pages, {n: dict(t, **{"else": 0.0}) for n, t in truth.items()}, "the investment's page")
                    first = first or (way, taxes, flow)
                    self.assertEqual(taxes, first[1], "the tax as with %s" % first[0])
                    self.assertEqual(flow, first[2], "the cash flow as with %s" % first[0])
                else:                         # (the interest among the costs: every sum the same, to the cent)
                    self.assertEqual(pages, {n: dict(t, costs=round(t["costs"] + t["interest"], 2), interest=0.0, **{"else": 0.0}) for n, t in truth.items()}, "the investment's page")
                    self.assertEqual(taxes, first[1], "the tax as with %s (interest booked by category is an expense of the year either way)" % first[0])
                    moved = {k: round(first[2].get(k, 0) + paid.get(k, 0), 2) for k in {*first[2], *paid}}
                    self.assertEqual(flow, {k: v for k, v in moved.items() if v}, "the cash flow: the interest among the expenses")
        total = round(sum(a for *_, a in life), 2)
        for way in LOOSE:
            with self.subTest(seed=seed, way=way, linked=linked):
                txs, chosen = self.written(life, way, random.Random(seed))
                pages, _, flow, named = self.figures(txs, chosen, linked)
                self.assertAddsUp(named)
                self.assertAlmostEqual(sum(flow.values()), total, 2, "every payment counts once")
                if way == "one category":
                    for n, (_, _, _, b) in enumerate(self.THINGS):
                        self.assertAlmostEqual(sum(pages[b.split("\\")[-1]].values()), sum(a for m, *_, a in life if m == n), 2, "all of it on its page")

    def test_each_way_once(self):
        self.check(1)

    def test_random_coarse_and_fine(self):
        for seed in F.fuzz_seeds("Three folders are enough"):
            with F.case(seed):
                self.check(seed)


if __name__ == "__main__":
    unittest.main()
