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
import tax                                                          # noqa: E402
import test_cashflow as C                                           # noqa: E402  (the module: pytest would run its cases here again)
import test_growth as G                                             # noqa: E402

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
PRICE = ("Kaufpreis", "Kauf", "Erwerb", "Kauf\\Kaufpreis", "Kaufpreis (Notaranderkonto)", "Anschaffung", "Anschaffungskosten", "Kauf 2024", "Kaufpreiszahlung", "Investitionen\\Kaufpreis")
TOGETHER = ("Kaufpreis & Investitionen", "Kaufpreis und Modernisierung", "Investitionen", "Kauf & Ausbau", "Investitionen 2024")      # all put into it in one category
PRICE_TEXT = ("Kaufpreis laut Vertrag", "", "Überweisung", "Rate laut Vertrag", "Zahlung auf Notaranderkonto")
COSTS = ("Kaufnebenkosten", "Kaufnebenkosten\\{}", "Kauf\\{}", "Erwerbsnebenkosten", "Anschaffungsnebenkosten\\{}", "Investitionen\\Kaufnebenkosten", "Investitionen\\{}")
COST_KINDS = ("Notar", "Grunderwerbsteuer", "Grundbuch", "Makler")
WORKS = ("Modernisierung", "Umbau", "Ausbau", "Investitionen\\Bad", "Kernsanierung", "Investitionen\\Modernisierung")
SALE = ("Verkauf", "Verkaufserlös", "Veräußerung", "Verkauf\\Kaufpreis", "Investitionen\\Verkauf")
SALE_COSTS = ("Verkaufskosten", "Verkauf\\Makler", "Verkauf\\Notar", "Veräußerungskosten", "Investitionen\\Verkaufskosten")
RENTS = ("Miete", "Mieteinnahmen", "Erträge", "Kaltmiete", "Einnahmen\\Miete")
RUNNING = ("Hausgeld", "Kosten\\Verwaltung", "Grundsteuer", "Versicherung", "Kosten", "Ausgaben\\Hausgeld", "Ausgaben\\Verwaltung")
UPKEEP = ("Instandhaltung", "Reparatur", "Kosten\\Instandhaltung", "Renovierung", "Ausgaben\\Reparatur")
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
        self.want = defaultdict(float)              # the investment's lines
        self.flow = defaultdict(float)              # the cash flow's sections
        self.value = self.debt = 0.0
        self.kinds = {}                             # booking -> what it was for the register, and whether its words say so
        self.moved = []                             # ... what the bank paid itself (no payment of yours): (booking, amount, what it was)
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
        out = {}
        for i, key, _, _, extra in self.txs:
            cat = report.norm_cat(extra.get("cat") or "")
            if key == self.asset and cat == report.norm_cat(self.s["value"]):       # (its worth alone, in a category of its own)
                out[cat] = "value"
            if not cat.startswith(report.norm_cat(self.branch) + " / "):
                continue
            if self.kinds.get(i, ("",))[0] in ("price", "acq", "building") or i in self.back:
                out[cat] = "put"
            elif key == self.asset:
                out.setdefault(cat, "value")
            elif key == self.bank:
                out[cat] = "runs"
        return out

    # --- the settings and what comes out ---
    def config(self):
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


def read(case):
    """Every place's reading of a case: the datasets by area name, the investment, the property's register and its tax lines."""
    led = C.make_ledger(case.txs)
    roles = {k: v[2] for k, v in C.ACCOUNTS.items()}
    config = core.merged_config(dict({"balance": {"roles": roles}}, **case.config()))
    areas = core.bereiche_for(led, config)
    dss = {str(b["id"]): report.build_dataset(led, config, {}, TODAY, b, roles) for b in areas}
    regs = {}
    overview = tax.build_tax(led, config, TODAY, areas, roles, registers=regs)
    invs = {i["name"]: i for i in investments.build(led, config, dss, areas, roles, overview)}
    inv = invs[case.name]
    case.next_door = (invs.get("Bahnweg"), regs.get("p2"))
    named = {b["name"]: dss[str(b["id"])] for b in areas}
    ent = next(e for e in overview["entities"] if e["name"] == case.area)
    objs = {int(y): (d.get("properties_list") or {}).get(case.name) or {} for y, d in ent["years"].items()}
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
            c = seen[path]
            if what in ("put", "value"):
                self.assertEqual(c["own"] or c["proposal"], "saving", "categories: %s" % path)
                self.assertTrue(c["purchase"] or what == "value", "categories: %s is a purchase or a sale" % path)
            else:
                self.assertNotEqual(c["proposal"], "saving", "categories: %s" % path)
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

    def test_random_entered_by_hand(self):
        for seed in F.fuzz_seeds("Notation: entered by hand"):
            with self.subTest(seed=seed), F.case(seed):
                self.check(random.Random(seed))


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


if __name__ == "__main__":
    unittest.main()
