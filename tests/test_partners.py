"""A partnership's partners through the year (partners.py): shares that changed on a day, the year split there -- payments by the
day they were booked, AfA by its months, what has no day evenly --, each partner's part to the cent, on the tax page, the form for
letting, the package for the tax advisor. All names and amounts are made up; what is expected is worked out by hand."""
import copy
import json
import math
import os
import random
import sys
import unittest
from datetime import date, timedelta
from fractions import Fraction

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
__import__("program")  # the program's parts on the path (src/<area>/), also when run alone
import fixtures as F            # noqa: E402
import core                     # noqa: E402
import depreciation             # noqa: E402
import partners as PA           # noqa: E402
import service                  # noqa: E402
import tax                      # noqa: E402
import test_cashflow as C       # noqa: E402  (its ledger, its areas)

HALVES = [{"name": "Anna", "share_percent": 50, "tax_rate_percent": 42, "me": True}, {"name": "Bernd", "share_percent": 50, "tax_rate_percent": 30}]
THREE = [{"name": "Anna", "share_percent": 40, "tax_rate_percent": 42, "me": True}, {"name": "Bernd", "share_percent": 40, "tax_rate_percent": 30},
         {"name": "Clara", "share_percent": 20, "tax_rate_percent": None}]


def area(now, *before):
    return {"id": "m", "name": "Muster GbR", "kind": "company", "form": "asset_partnership", "accounts": ["Muster GbR"], "partners": now,
            "partners_before": [{"until": d, "partners": p} for d, p in before]}


def cents(x):
    return round(x * 100)


class SharesOfAYear(unittest.TestCase):
    """The split itself."""

    def test_shares_make_up_the_whole(self):
        third = [{"name": n, "share_percent": 33.33} for n in "ABC"]
        self.assertEqual([x["amount"] for x in PA.shares(100.0, third)], [33.34, 33.33, 33.33])          # (99.99 %: the whole all the same)
        self.assertEqual([x["amount"] for x in PA.shares(-100.01, HALVES)], [-50.0, -50.01])
        self.assertEqual([x["amount"] for x in PA.shares(100.0, [{"name": "A", "share_percent": 60}, {"name": "B", "share_percent": 30}])], [60.0, 30.0])
        self.assertEqual(PA.shares(5.0, []), [])

    def test_spans(self):
        a = area(THREE, ("2025-06-30", HALVES))
        got = PA.spans(a, 2025)
        self.assertEqual([(x["from"], x["until"], len(x["partners"])) for x in got], [(date(2025, 1, 1), date(2025, 6, 30), 2), (date(2025, 7, 1), date(2025, 12, 31), 3)])
        self.assertEqual([len(PA.spans(a, y)[0]["partners"]) for y in (2024, 2026)], [2, 3])
        self.assertEqual([len(PA.spans(a, y)) for y in (2024, 2026)], [1, 1])
        # the last day of a year: no year is split; only a tax rate changed: no split either, the later rate counts
        self.assertEqual([len(PA.spans(area(THREE, ("2025-12-31", HALVES)), y)) for y in (2025, 2026)], [1, 1])
        rate = [dict(HALVES[0], tax_rate_percent=20), HALVES[1]]
        got = PA.spans(area(HALVES, ("2025-06-30", rate)), 2025)
        self.assertEqual((len(got), PA.of_year(got, [10.0])[0]["rate"]), (1, 42.0))
        # two changes in a year, in any order in the settings; junk plays no part
        a = area(THREE, ("2025-09-30", HALVES), ("2025-03-31", THREE), ("2025-02-30", HALVES), ("", HALVES))
        self.assertEqual([x["until"].isoformat() for x in PA.spans(a, 2025)], ["2025-03-31", "2025-09-30", "2025-12-31"])
        for junk in (None, {}, {"partners": 3, "partners_before": "x"}, {"partners_before": [1, {"until": 5}]}):
            self.assertEqual([x["partners"] for x in PA.spans(junk, 2025)], [[]])

    def test_split_by_hand(self):
        """Rent 1,000 a month on the 5th, a repair of 3,000 in September, AfA 1,200 for the year, 600 of upkeep spread: 7,200. The
        shares change after 30 June: 6,000 - 600 - 300 = 5,100 before, 6,000 - 3,000 - 600 - 300 = 2,100 after."""
        sp = PA.spans(area(THREE, ("2025-06-30", HALVES)), 2025)
        dated = {date(2025, m, 5): 1000.0 for m in range(1, 13)}
        dated[date(2025, 9, 10)] = -3000.0
        got = PA.split(7200.0, sp, 2025, dated, [(1, 12, -1200.0)])
        self.assertEqual(got, [5100.0, 2100.0])
        rows = PA.of_year(sp, got)
        self.assertEqual([(r["name"], r["amount"], r["percent"], r["rate"], r["me"]) for r in rows],
                         [("Anna", 2550.0 + 840.0, None, 42.0, True), ("Bernd", 2550.0 + 840.0, None, 30.0, False), ("Clara", 420.0, None, None, False)])
        self.assertEqual(rows[2]["steps"], [{"from": "2025-07-01", "until": "2025-12-31", "percent": 20.0, "amount": 420.0}])
        # a change within a month: its days; AfA from April on (a flat bought then), 900: 15 of April's 30 days -> 50, May to December 850
        sp = PA.spans(area(THREE, ("2025-04-15", HALVES)), 2025)
        self.assertEqual(PA.split(-900.0, sp, 2025, {}, [(4, 12, -900.0)]), [-50.0, -850.0])
        # a payment counted in this year but paid in the next or the one before: at the year's edge
        self.assertEqual(PA.split(30.0, sp, 2025, {date(2024, 12, 30): 10.0, date(2026, 1, 3): 20.0}), [10.0, 20.0])
        self.assertEqual(PA.split(7.0, PA.spans(area(HALVES), 2025), 2025), [7.0])
        # who left stands last, who stays without a change keeps one share
        sp = PA.spans(area([HALVES[0], {"name": "Clara", "share_percent": 50}], ("2025-06-30", HALVES)), 2025)
        rows = PA.of_year(sp, [100.0, 300.0])
        self.assertEqual([(r["name"], r["percent"], r["amount"], len(r["steps"])) for r in rows], [("Anna", 50.0, 200.0, 1), ("Clara", None, 150.0, 1), ("Bernd", None, 50.0, 1)])

    def test_settings(self):
        """What Kontor keeps of the lists before a change, and what it says about a wrong one."""
        C_ = lambda a: core.merged_config({"areas": [{"id": "p", "name": "Privat", "form": "private", "main_area": True, "accounts": ["Privat"]}, a]})
        cfg = C_(area(THREE, ("2024-06-30", HALVES), ("2025-06-30", HALVES + [7]), ("morgen", "x")))
        before = cfg["areas"][1]["partners_before"]
        self.assertEqual([(x["until"], len(x["partners"])) for x in before], [("2025-06-30", 2), ("2024-06-30", 2), ("", 0)])
        self.assertEqual(before[0]["partners"][1], {"name": "Bernd", "share_percent": 50, "tax_rate_percent": 30})
        self.assertEqual(cfg["areas"][1]["share"], 0.4)
        self.assertEqual(core.merged_config(copy.deepcopy(cfg))["areas"], cfg["areas"])
        led = C.make_ledger([])
        said = lambda a: [f["text"] for f in core.check_config(led, [], C_(a)) if f["severity"] == "error"]
        self.assertEqual(said(area(THREE, ("2025-06-30", HALVES))), [])
        tomorrow = (date.today() + timedelta(days=1)).isoformat()
        for a, want in ((area(THREE, ("", HALVES)), "letzter Tag"), (area(THREE, (tomorrow, HALVES)), "Vergangenheit"), (area([], ("2025-06-30", HALVES)), "heutigen"),
                        (area(THREE, ("2025-06-30", HALVES), ("2025-06-30", THREE)), "Zwei frühere"), (area(THREE, ("2025-06-30", [])), "fehlen die Gesellschafter"),
                        (area(THREE, ("2025-06-30", HALVES[:1])), "50.00 %"), (area(THREE, ("2025-06-30", [dict(x, me=True) for x in HALVES])), "ich"),
                        (area([HALVES[0], dict(HALVES[1], name=" anna")]), "heißen"),
                        (area(THREE, ("2025-06-30", [dict(HALVES[0], tax_rate_percent=101), HALVES[1]])), "Steuersatz")):
            self.assertTrue(any(want in x for x in said(a)), (want, said(a)))
        self.assertEqual(said(dict(area([], ("", [])), form="corporation")), [])                    # (another form: it does not count)


class SharesOnThePages(unittest.TestCase):
    """The same split through Kontor: the tax page, the form for letting."""
    RENT, COST = "Vermietung\\Parkweg\\Miete", "Vermietung\\Parkweg\\Reparatur"

    def app(self, txs, a, tax_=None, depreciation_=None):
        cfg = core.merged_config({"balance": {"roles": {k: v[2] for k, v in C.ACCOUNTS.items()}}, "areas": [
            {"id": "p", "name": "Privat", "kind": "private", "form": "private", "main_area": True, "accounts": ["Privat"]}, copy.deepcopy(a)],
            "tax": tax_ or {}, "real_estate": [dict({"id": "w", "name": "Parkweg", "category": "Vermietung\\Parkweg", "area": "m"},
                                                    **({"depreciation": depreciation_} if depreciation_ else {}))]})
        return type("App", (), {"ledger": C.make_ledger(txs), "config": core._shape(cfg), "keep": lambda self, name, make, files=(): make(), "letters_issued": lambda self: []})()          # (nothing kept: worked out, no letter written)

    def year(self, app, y=2025):
        out = tax.build_tax(app.ledger, app.config, C.TODAY, core.bereiche_for(app.ledger, app.config))
        return next(e for e in out["entities"] if e["uuid"] == "m")["years"][str(y)], out

    def txs(self):
        """Rent 1,000 a month, a loan's interest of 100 a month, a repair of 1,000.01 in November."""
        return [(m, "kk", date(2025, m, 3), 1000.0, {"cat": self.RENT, "name": "Erika Beispiel"}) for m in range(1, 13)] + \
               [(20 + m, "vd", date(2025, m, 28), -100.0, {"purpose": "Zinsen", "name": "Bank"}) for m in range(1, 13)] + \
               [(40, "kk", date(2025, 11, 4), -1000.01, {"cat": self.COST})]

    def test_change_in_the_year(self):
        """9,799.99 without AfA; 1,200 of AfA you entered: 8,599.99 -- before the change after 30 September 9 x 900 less 900 of AfA =
        7,200, after it 3 x 900 - 1,000.01 - 300 = 1,399.99."""
        app = self.app(self.txs(), area(THREE, ("2025-09-30", HALVES)), {"depreciation": {"Parkweg": {"2025": 1200}}})
        y, out = self.year(app)
        o = y["properties_list"]["Parkweg"]
        self.assertEqual((o["result"], o["split"]), (8599.99, [7200.0, 1399.99]))
        self.assertEqual([(p["name"], p["amount"]) for p in y["partners"]], [("Anna", 4159.99), ("Bernd", 4160.0), ("Clara", 280.0)])
        self.assertEqual(o["share_result"], 4159.99)                                          # (yours: the same figure as your row of the partners)
        self.assertEqual([(s["until"], s["percent"]) for s in y["yours"]["steps"]], [("2025-09-30", 50.0), ("2025-12-31", 40.0)])
        self.assertEqual(round(sum(p["amount"] for p in y["partners"]), 2), 8599.99)
        r = service.rental_forms(app, "m", 2025)
        # typed in whole euros: income 12,000, costs 1,001 + 1,200 + 1,200 = 8,599: the missing 0.99 evenly over the year (0.74/0.25)
        self.assertEqual((r["result"], r["surplus"]), (8599.99, 8599))
        self.assertEqual([(p["name"], p["amount"]) for p in r["partners"]], [("Anna", 4159.52), ("Bernd", 4159.53), ("Clara", 279.95)])
        self.assertEqual(service._partner_label("Anna", r["partners"][0]), "Anna (50 % bis 30.09.2025, 40 % ab 01.10.2025)")
        self.assertEqual(service._partner_label("Clara", r["partners"][2]), "Clara (20 % ab 01.10.2025)")
        json.dumps((out, r))

    def test_year_before_and_after(self):
        """A year wholly before the change goes by its own shares; you were no partner then: nothing of it is yours; nobody marked as
        you: the area's share, as before."""
        txs = [(1, "kk", date(2024, 5, 3), 1000.0, {"cat": self.RENT}), (2, "kk", date(2026, 5, 3), 1000.0, {"cat": self.RENT})]
        others = [{"name": "Bernd", "share_percent": 75}, {"name": "Doris", "share_percent": 25}]
        app = self.app(txs, area(THREE, ("2025-06-30", others)))
        then, now = self.year(app, 2024)[0], self.year(app, 2026)[0]
        self.assertEqual([(p["name"], p["amount"], p["percent"]) for p in then["partners"]], [("Bernd", 750.0, 75.0), ("Doris", 250.0, 25.0)])
        self.assertEqual((then["properties_list"]["Parkweg"]["share_result"], now["properties_list"]["Parkweg"]["share_result"]), (0.0, 400.0))
        self.assertEqual([p["amount"] for p in now["partners"]], [400.0, 400.0, 200.0])
        self.assertNotIn("split", now["properties_list"]["Parkweg"])
        plain = dict(area([dict(x, me=False) for x in THREE], ("2025-06-30", others)), share=0.4)
        self.assertEqual(self.year(self.app(txs, plain), 2024)[0]["properties_list"]["Parkweg"]["share_result"], 400.0)
        self.assertEqual(self.year(self.app(txs, dict(area([]), share=0.5)), 2024)[0]["partners"], [])

    def test_afa_of_the_register(self):
        """A flat bought on 1 April 2025 for 300,000 (building 80 %, 2 %): AfA 4,800 a year, 3,600 in 2025 for nine months. The
        shares change after 30 June: three of the nine months before it, 1,200; an oven of 700 net (a GWG) in August after it."""
        txs = [(1, "kk", date(2025, 4, 1), -300000.0, {"cat": "Vermietung\\Parkweg\\Kaufpreis"}), (2, "kk", date(2025, 8, 5), -700.0, {"cat": "Vermietung\\Parkweg\\Möbel"})] + \
              [(10 + m, "kk", date(2025, m, 3), 1500.0, {"cat": self.RENT}) for m in range(4, 13)]
        app = self.app(txs, area(THREE, ("2025-06-30", HALVES)), depreciation_={"share": 80, "from": "2025-04", "rate": 2})
        o = self.year(app)[0]["properties_list"]["Parkweg"]
        self.assertEqual((o["depreciation"], o["depreciation_source"], o["result"]), (4300.0, "register", 9200.0))
        self.assertEqual(o["split"], [4500.0 - 1200.0, 9000.0 - 2400.0 - 700.0])
        regs = {}
        tax.build_tax(app.ledger, app.config, C.TODAY, core.bereiche_for(app.ledger, app.config), registers=regs)
        self.assertEqual((depreciation.windows(regs["w"], 2025), depreciation.at_once(regs["w"], 2025)), ([(4, 12, 3600.0)], {date(2025, 8, 5): 700.0}))
        self.assertEqual(depreciation.windows(regs["w"], 2026), [(1, 12, 4800.0)])
        # entered by hand (900): over the same nine months -- 300 of it before the change, nothing for who had left before the purchase
        for until, want in (("2025-06-30", [4500.0 - 300.0, 9000.0 - 600.0]), ("2025-03-31", [0.0, 13500.0 - 900.0])):
            app = self.app(txs, area(THREE, (until, HALVES)), {"depreciation": {"Parkweg": {"2025": 900}}}, {"share": 80, "from": "2025-04", "rate": 2})
            o = self.year(app)[0]["properties_list"]["Parkweg"]
            self.assertEqual((o["depreciation"], o["depreciation_source"], o["split"]), (900.0, "manual", want))

    def test_afa_ends_and_small_assets_on_their_day(self):
        """A kitchen of 12,000 bought in April 2015 (10 years): AfA 300 in 2025, January to March -- all of it before a change after
        30 June. A small asset paid after the change (on the 20th, the change after the 10th) is of those who were there then."""
        txs = [(1, "kk", date(2015, 4, 2), -12000.0, {"cat": "Vermietung\\Parkweg\\Möbel"}), (2, "kk", date(2025, 1, 3), 0.01, {"cat": self.RENT})]
        o = self.year(self.app(txs, area(THREE, ("2025-06-30", HALVES)), depreciation_={"share": 80}))[0]["properties_list"]["Parkweg"]
        self.assertEqual((o["depreciation"], o["split"]), (300.0, [-299.99, 0.0]))
        txs = [(1, "kk", date(2025, 8, 20), -700.0, {"cat": "Vermietung\\Parkweg\\Möbel"}), (2, "kk", date(2025, 1, 3), 100.0, {"cat": self.RENT})]
        o = self.year(self.app(txs, area(THREE, ("2025-08-10", HALVES)), depreciation_={"share": 80}))[0]["properties_list"]["Parkweg"]
        self.assertEqual((o["depreciation"], o["split"]), (700.0, [100.0, -700.0]))
        # a building at 25 % from March 2021: written off by the end of February 2025, 2 of 12 months -- 160 of 960 a year; a later
        # part of it (December 2023) never shortens a year before
        txs = [(1, "kk", date(2021, 3, 1), -4800.0, {"cat": "Vermietung\\Parkweg\\Kaufpreis"}), (2, "kk", date(2025, 1, 3), 100.0, {"cat": self.RENT})]
        app = self.app(txs, area(THREE, ("2025-06-30", HALVES)), depreciation_={"share": 80, "from": "2021-03", "rate": 25})
        o = self.year(app)[0]["properties_list"]["Parkweg"]
        self.assertEqual((o["depreciation"], o["split"]), (160.0, [-60.0, 0.0]))

    def test_other_legal_forms(self):
        """Former lists stay with an area that is no partnership any more, and count for nothing there: its form and its package are
        still made (they stopped before). A trading partnership names your share too."""
        old = area(THREE, ("2025-09-30", HALVES))
        for form in ("private", "corporation"):
            app = self.app(self.txs(), dict(old, form=form, kind="private" if form == "private" else "company"))
            y = self.year(app)[0]
            self.assertNotIn("split", y["properties_list"].get("Parkweg", {}))
            self.assertEqual(len(service._partner_spans(app.config, "m", 2025)), 1)
            self.assertIsNotNone(service.rental_forms(app, "m", 2025), form)
        y = self.year(self.app(self.txs(), dict(old, form="trading_partnership")))[0]
        self.assertEqual((y["partners"], [s["percent"] for s in y["yours"]["steps"]]), ([], [50.0, 40.0]))
        y = self.year(self.app(self.txs(), dict(area(THREE), form="trading_partnership")))[0]
        self.assertEqual((y["yours"]["percent"], y["properties_list"]["Parkweg"]["share_result"]), (40.0, 3919.99))
        third = [dict(HALVES[0], share_percent=33.33), dict(HALVES[1], share_percent=33.33), {"name": "Clara", "share_percent": 33.33}]
        y = self.year(self.app([(1, "kk", date(2025, 5, 3), 100000.0, {"cat": self.RENT})], area(third)))[0]          # (one figure for you, not two)
        self.assertEqual((y["partners"][0]["amount"], y["properties_list"]["Parkweg"]["share_result"]), (33333.34, 33333.34))

    def test_you_in_one_list_only(self):
        """Marked as you in today's list, the same name without the mark before: you were that partner. A former list that names
        nobody says nothing. A gap between two shares is written out."""
        plain = [{k: v for k, v in x.items() if k != "me"} for x in HALVES]
        txs = [(m, "kk", date(2025, m, 3), 1000.0, {"cat": self.RENT}) for m in range(1, 13)]
        y = self.year(self.app(txs, area(THREE, ("2025-06-30", plain))))[0]
        self.assertEqual([(p["name"], p["me"], p["amount"]) for p in y["partners"]], [("Anna", True, 5400.0), ("Bernd", False, 5400.0), ("Clara", False, 1200.0)])
        self.assertEqual(y["properties_list"]["Parkweg"]["share_result"], 5400.0)
        self.assertEqual(sum(p["amount"] for p in self.year(self.app(txs, area(HALVES, ("2025-06-30", []))))[0]["partners"]), 12000.0)
        me = [dict(HALVES[0], name="ich"), {"name": "ME", "share_percent": 50}]                       # (a partner called "ME" is not you)
        self.assertEqual([(x["name"], x["me"]) for x in PA.of_year(PA.spans(area(me), 2025), [10.0])], [("ich", True), ("ME", False)])
        alone = [{"name": "Bernd", "share_percent": 100}]
        gap = PA.yours(PA.spans(area(alone, ("2025-09-30", THREE), ("2025-06-30", alone), ("2025-03-31", HALVES)), 2025))
        self.assertEqual(service._share_steps(gap), "50 % bis 31.03.2025, 40 % vom 01.07.2025 bis 30.09.2025")

    def ends_of_afa(self, seed):
        """The months an asset's AfA is for, against its course month by month: from the month it was bought, over its life, up to a sale."""
        rnd = random.Random("Gesellschafter-AfA %s" % seed)
        at, life, cost = 2018 * 12 + rnd.randrange(0, 90), rnd.choice([1, 2, 3, 4.5, 5, 8, 10]), round(rnd.uniform(1200, 60000), 2)
        sold = at + rnd.randrange(0, 80) if rnd.random() < 0.3 else None
        item = {"id": "h1", "kind": "inventory", "name": "Küche", "month": depreciation.month_text(at), "amount": cost, "life": life}
        reg = depreciation.build(dict({"items": [item], "from": "2018-01"}, **({"sold": depreciation.month_text(sold)} if sold else {})), None, [], range(2018, 2037))
        end = at + math.ceil(12 * life) - 1
        for y in range(2018, 2037):
            want = [m for m in range(y * 12, y * 12 + 12) if at <= m <= min(end, sold if sold is not None else end)]
            got = depreciation.windows(reg, y)
            self.assertEqual([(a, b) for a, b, _ in got], [(want[0] % 12 + 1, want[-1] % 12 + 1)] if want else [], (seed, y, at, life, sold))

    def test_random_partner_years(self):
        """Random payments, AfA, changes of the shares at random days (none, one or several in a year): the spans' parts add up to
        each result, the partners' to the year's, on the tax page and on the form (its whole euros); every payment to those who
        were partners on its day -- counted a second way, day by day."""
        for seed in F.fuzz_seeds("Gesellschafter"):
            with F.case(seed):
                self.ends_of_afa(seed)
            rnd = random.Random("Gesellschafter %s" % seed)
            names = ["Anna", "Bernd", "Clara", "Doris", "Emil"]

            def people():
                who = rnd.sample(names, rnd.randint(1, 4))
                cuts = sorted(rnd.sample(range(1, 10000), len(who) - 1))
                per = [(b - a) / 100 for a, b in zip([0] + cuts, cuts + [10000])]
                me = rnd.choice(who + [None])
                return [dict({"name": n, "share_percent": p, "tax_rate_percent": rnd.choice([None, 0, 30, 42, 47.475])}, **({"me": True} if n == me else {})) for n, p in zip(who, per)]
            days = rnd.sample([date(2023, 12, 31) + timedelta(days=i) for i in range(0, 900)], rnd.choice([0, 1, 1, 2, 3]))
            a = area(people(), *[(d.isoformat(), people()) for d in days])
            objs = rnd.sample(["Parkweg", "Lindenhof", "Ostweg"], rnd.randint(1, 3))
            txs = [(i, "kk", date(2024, 1, 1) + timedelta(days=rnd.randrange(0, 730)), round(rnd.uniform(-3000, 3000), 2) or 1.0,
                    {"cat": "Vermietung\\%s\\%s" % (rnd.choice(objs), rnd.choice(["Miete", "Reparatur", "Verwaltung", "Kaufpreis", "Möbel", "Kaution"]))}) for i in range(1, rnd.randint(3, 60))]
            txs += [(100 + i, "vd", date(2024, 1, 1) + timedelta(days=rnd.randrange(0, 730)), -round(rnd.uniform(1, 500), 2), {"purpose": "Zinsen"}) for i in range(rnd.randint(0, 6))]
            t_ = {"depreciation": {"Parkweg": {"2025": rnd.choice([0, 999.99])}} if rnd.random() < 0.3 else {},
                  "hoa": {"m": {"Parkweg": {"2024": {"reserve": 123.45, "used": 50.0}}}} if rnd.random() < 0.3 else {}}
            app = self.app(txs, a, t_, rnd.choice([None, {"share": 70}, {"share": 85.5, "from": "2024-05", "sold": "2025-08"}]))
            with self.subTest(seed=seed), F.case(seed):
                forms, regs = {}, {}
                out = tax.build_tax(app.ledger, app.config, C.TODAY, core.bereiche_for(app.ledger, app.config), forms=forms, registers=regs)
                for reg in regs.values():                      # (a year's AfA lies wholly in its months and days; an asset's ends with its life)
                    for y in range(2023, 2027):
                        w, d = depreciation.windows(reg, y), depreciation.at_once(reg, y)
                        self.assertEqual(sum(cents(x[2]) for x in w) + sum(map(cents, d.values())), cents((reg["years"].get(str(y)) or {"afa": 0})["afa"]), y)
                        self.assertTrue(all(1 <= a_ <= b_ <= 12 for a_, b_, _ in w) and all(x.year == y for x in d), (w, d))
                years = next(e for e in out["entities"] if e["uuid"] == "m")["years"]
                for y in (2024, 2025):
                    if str(y) not in years:                    # (no payment in it: no year of the tax)
                        self.assertFalse(any(t.booking_date.year == y for t in app.ledger.txs)); continue
                    sp, J = PA.spans(app.config["areas"][1], y), years[str(y)]
                    self.assertEqual(sum((s["until"] - s["from"]).days + 1 for s in sp), 366 if y == 2024 else 365)
                    for n, o in J["properties_list"].items():
                        parts = o.get("split", [o["result"]])
                        self.assertEqual((len(parts), sum(map(cents, parts))), (len(sp), cents(o["result"])), (y, n))
                        self.assertEqual("split" in o, len(sp) > 1)
                    if J["partners"]:
                        self.assertEqual(sum(cents(p["amount"]) for p in J["partners"]), sum(cents(o["result"]) for o in J["properties_list"].values()))
                        for p in J["partners"]:
                            self.assertEqual(sum(cents(x["amount"]) for x in p["steps"]), cents(p["amount"]), p)
                    r = service.rental_forms(app, "m", y)
                    if r["partners"]:
                        self.assertEqual(sum(cents(p["amount"]) for p in r["partners"]), r["surplus"] * 100)
                    # the second way: every booked part to the shares of its day, the rest by the days of each month
                    f = forms.get(("m", y)) or {}
                    for n, g in f.items():
                        want = [Fraction(0)] * len(sp)
                        for t, _, _, _, amount, _ in g["parts"]:
                            want[next(i for i, s in enumerate(sp) if t.booking_date <= s["until"])] += Fraction(cents(amount))
                        got = J["properties_list"][n]
                        if len(sp) > 1 and not got["depreciation"] and not g["interest"] and not g["spread"] and not g["hoa"]:
                            self.assertEqual([cents(x) for x in got["split"]], [int(x) for x in want], (y, n))


if __name__ == "__main__":
    unittest.main()
