"""A property's account by year (src/finance/property_years.py, the tab "Rechnung" of a property): reckoned by hand to the cent --
bought and sold within a year, several loans, a partnership with its partners, with a calculation and without, with VAT, a
payment counted in another year, the owners' association's reserve, upkeep spread --, and what is not known said, never guessed.
What holds for every one of them (the tax overview's result, the account's cash, worth and debt, the calculation's plan) checks
test_worlds.check_years: here, on random lives of a property (test_cashflow.PropertyLikeADepot) and on every random world
(test_data_worlds). All names and amounts are made up."""
import copy
import os
import sys
import unittest
from datetime import date
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
__import__("program")  # the program's parts on the path (src/<area>/), also when run alone
import property_years         # noqa: E402
import test_cashflow as C     # noqa: E402  (the module: its cases do not run here again)
import test_worlds as W       # noqa: E402

V = "Immobilien\\Parkweg\\"
MORE = {"hpk": ("Haus Parkweg", "Muster GbR", "real_estate", None, "offline"), "hlh": ("Haus Lindenhof", "Muster GbR", "real_estate", None, "offline"),
        "gd": ("Darlehen GbR", "Muster GbR", "liabilities", "DE22", "bank"), "ge": ("Zweites Darlehen", "Muster GbR", "liabilities", "DE23", "bank")}
# bought in the middle of 2024 for 400.000 (25.000 costs, 1.000 of them deductible at once), two loans, two partners
CALC = {"purchase_price": 400000, "transfer_date": "2024-07-01", "horizon_years": 5, "building_share_percent": 75, "depreciation_percent": 2,
        "closing_costs": {"transfer_tax_percent": 5, "notary": 4000, "immediately_deductible": 1000},
        "rent": {"net_rent_month": 2000, "utilities_month": 300, "vacancy_percent": 0, "index": {"kind": "none"}},
        "costs": {"non_recoverable_pa": 2400, "reserve_pa": 1200, "increase": "none"},
        "loans": [{"name": "Bank A", "amount": 200000, "interest_percent": 3, "kind": "bullet"},
                  {"name": "Bank B", "amount": 60000, "interest_percent": 4, "kind": "repayment", "repayment_month": 500}],
        "partners": [{"name": "Anna", "share_percent": 60, "tax_rate_percent": 42, "me": True}, {"name": "Bert", "share_percent": 40, "tax_rate_percent": 30}],
        "distribution_percent": 0, "tax_refund_in_cashflow": False, "appreciation_percent": 0}


def gbr(calc=None, **prop):
    """The settings of a partnership with one property (`prop`: more of it), its calculation with what `calc` changes."""
    im = {"id": "p1", "name": "Parkweg", "area": "m", "category": "Immobilien\\Parkweg", "property_account": "Haus Parkweg",
          "loan_accounts": {"Bank A": "Darlehen GbR", "Bank B": "Zweites Darlehen"}}
    if calc is not False:
        im["calcs"] = [{"id": "k", "name": "Basis", "active": True, "inputs": dict(copy.deepcopy(CALC), **(calc or {}))}]
    return {"areas": C.LegalForms.areas("asset_partnership"), "real_estate": [dict(im, **prop)]}


def life(rent=2300.0):
    """What was booked: bought with money of the partners and two loans, let from August 2024 on, the partners' withdrawals."""
    out, n = [], [0]

    def add(key, y, m, d, amount, **extra):
        n[0] += 1
        out.append((n[0], key, date(y, m, d), amount, extra))

    def loan(key, iban, y, m, interest, repaid):
        add(key, y, m, 28, -interest, purpose="Zinsen")
        add("kk", y, m, 28, -(interest + repaid), iban=iban, cat="Umbuchung"); add(key, y, m, 28, interest + repaid, iban="DE21")
    add("kk", 2024, 6, 20, 180000.0, cat="Gesellschafter\\Einlagen", name="Anna")
    for key, iban, a in (("gd", "DE22", 200000.0), ("ge", "DE23", 60000.0)):
        add(key, 2024, 7, 1, -a); add("kk", 2024, 7, 1, a, iban=iban)
    add("kk", 2024, 7, 1, -400000.0, cat=V + "Kaufpreis"); add("hpk", 2024, 7, 1, 400000.0)
    add("kk", 2024, 7, 10, -24000.0, cat=V + "Kaufnebenkosten\\Grunderwerbsteuer")
    for y, months, tax, admin, kept, a, b, repaid, out_ in ((2024, range(8, 13), 1500.0, 700.0, 600.0, 2500.0, 1000.0, 2500.0, 1000.0),
                                                            (2025, range(1, 13), 3600.0, 2500.0, 1200.0, 6000.0, 2180.0, 6000.0, 5000.0),
                                                            (2026, range(1, 7), 1800.0, 600.0, 600.0, 2500.0, 820.0, 2500.0, 0.0)):
        for m in months:
            add("kk", y, m, 3, rent, cat=V + "Miete", name="Mieter")
        last = min(max(months), 5) if y == 2026 else max(months)
        add("kk", y, last, 10, -tax, cat=V + "Grundsteuer"); add("kk", y, last, 11, -admin, cat=V + "Verwaltung")
        add("kk", y, last, 12, -kept, cat=V + "Instandhaltungsrücklage")
        loan("gd", "DE22", y, last, a, 0.0); loan("ge", "DE23", y, last, b, repaid)
        if out_:
            add("kk", y, last, 20, -out_, cat="Gesellschafter\\Entnahmen", name="Anna")
    return out


PASSED = {"cats": {"Immobilien / Parkweg / Grundsteuer": {"kind": "1"}, "Immobilien / Parkweg / Verwaltung": {"kind": ""}}}


class PropertyYears(unittest.TestCase):
    maxDiff = None

    def years(self, txs, cfg, today=C.TODAY, n=0, more=None):
        """The account of its first property (or the n-th), checked against what it is taken from (check_years)."""
        with mock.patch.dict(C.ACCOUNTS, more or MORE):
            all_ = C.years_of(txs, cfg, today)
        for x in all_:
            shared = "shared" in {h["kind"] for h in x.acc["hints"]}
            W.check_years(self, x.acc, x.inv, {} if shared else x.obj, x.calc, x.inv["name"], None if shared else x.rate)
            W.check_years_excel(self, x.acc, x.inv["name"])
        return all_[n].acc

    def assertColumn(self, acc, year, kind, want):
        """Every row of a column, to the cent (rows not named hold nothing)."""
        got = W.year_table(acc, plan=True)[(year, kind)]
        self.assertEqual({k: v for k, v in got.items() if v != 0.0 or k in want}, want, (year, kind))

    @staticmethod
    def hints(acc):
        return {h["kind"]: {k: v for k, v in h.items() if k != "kind"} for h in acc["hints"]}

    def test_a_partnership_with_two_loans_from_its_purchase_on(self):
        """Bought in July 2024: the year as booked and as planned, a whole year, the running one as booked and with the plan of
        July to December, the rest planned -- each figure reckoned by hand."""
        acc = self.years(life(), gbr(charges=PASSED))
        self.assertEqual([(c["year"], c["kind"]) for c in acc["columns"]], [(2024, "actual"), (2025, "actual"), (2026, "todate"), (2026, "total"), (2027, "plan"), (2028, "plan")])
        self.assertEqual((acc["both_years"], acc["hints"], acc["net"], acc["unknown"]), ([2024, 2025, 2026], [], False, []))
        names = {r["key"]: (r.get("name"), r.get("me")) for r in acc["rows"] if r.get("name")}
        self.assertEqual(names, {"loan:0": ("Bank A", None), "loan:1": ("Bank B", None), "partner:0": ("Anna", True), "partner:1": ("Bert", None)})
        # five rents of 2.300; AfA 2 % of 75 % of 424.000 for six months; the return: 4.200 on the 164.000 of their own put in
        self.assertColumn(acc, 2024, "actual", {
            "rent": 11500.0, "costs": -2200.0, "recoverable": -1500.0, "interest": -3500.0, "loan:0": -2500.0, "loan:1": -1000.0, "depreciation": -3180.0, "result": 2620.0,
            "tax": -974.64, "partner:0": -660.24, "partner:1": -314.4, "result_after_tax": 1645.36,
            "paid": 9300.0, "reserve": -600.0, "cash_interest": -3500.0, "repayment": -2500.0, "cash_before": 2700.0, "distribution": -1000.0, "cashflow": 1700.0,
            "purchase": -424000.0, "drawdown": 260000.0, "own": -161300.0, "contributions": 180000.0,
            "value": 400000.0, "debt": -257500.0, "equity": 142500.0, "wealth_build": 4200.0, "roe": 0.0256})
        # planned: six months of 2.000 + 300; loan B 4 % on 60.000 falling by 500 a month: 1.175
        self.assertColumn(acc, 2024, "plan", {
            "rent": 13800.0, "costs": -4000.0, "recoverable": -1800.0, "now": -1000.0, "interest": -4175.0, "loan:0": -3000.0, "loan:1": -1175.0, "depreciation": -3180.0,
            "result": 2445.0, "tax": -909.54, "partner:0": -616.14, "partner:1": -293.4, "result_after_tax": 1535.46,
            "paid": 10800.0, "reserve": -600.0, "cash_interest": -4175.0, "repayment": -3000.0, "cash_before": 3025.0, "cashflow": 3025.0,
            "purchase": -425000.0, "drawdown": 260000.0, "own": -161975.0,
            "value": 400000.0, "debt": -257000.0, "equity": 143000.0, "wealth_build": 6025.0, "roe": 0.0365})
        self.assertColumn(acc, 2025, "actual", {
            "rent": 27600.0, "costs": -6100.0, "recoverable": -3600.0, "interest": -8180.0, "loan:0": -6000.0, "loan:1": -2180.0, "depreciation": -6360.0, "result": 6960.0,
            "tax": -2589.12, "partner:0": -1753.92, "partner:1": -835.2, "result_after_tax": 4370.88,
            "paid": 21500.0, "reserve": -1200.0, "cash_interest": -8180.0, "repayment": -6000.0, "cash_before": 6120.0, "distribution": -5000.0, "cashflow": 1120.0,
            "own": 6120.0, "value": 400000.0, "debt": -251500.0, "equity": 148500.0, "wealth_build": 7120.0, "roe": 0.0423})
        # the running year: six rents, the AfA of the whole year as the tax has it
        self.assertColumn(acc, 2026, "todate", {
            "rent": 13800.0, "costs": -2400.0, "recoverable": -1800.0, "interest": -3320.0, "loan:0": -2500.0, "loan:1": -820.0, "depreciation": -6360.0, "result": 1720.0,
            "tax": -639.84, "partner:0": -433.44, "partner:1": -206.4, "result_after_tax": 1080.16,
            "paid": 11400.0, "reserve": -600.0, "cash_interest": -3320.0, "repayment": -2500.0, "cash_before": 4980.0, "cashflow": 4980.0,
            "own": 4980.0, "value": 400000.0, "debt": -249000.0, "equity": 151000.0, "wealth_build": 7480.0, "roe": 0.0427})
        # ... and July to December as planned: rent 13.800, costs 3.000, interest 3.000 + 935, 3.000 repaid -- its AfA once
        self.assertColumn(acc, 2026, "total", {
            "rent": 27600.0, "costs": -5400.0, "recoverable": -3600.0, "interest": -7255.0, "loan:0": -5500.0, "loan:1": -1755.0, "depreciation": -6360.0, "result": 8585.0,
            "tax": -3193.62, "partner:0": -2163.42, "partner:1": -1030.2, "result_after_tax": 5391.38,
            "paid": 22200.0, "reserve": -1200.0, "cash_interest": -7255.0, "repayment": -5500.0, "cash_before": 8245.0, "cashflow": 8245.0,
            "own": 8245.0, "value": 400000.0, "debt": -246000.0, "equity": 154000.0, "wealth_build": 13745.0, "roe": 0.0784})
        # booked less planned: 2025 its rent as planned, 110 less of a result -- the running year with the rest of its plan
        d = {r["key"]: r["d"] for r in acc["rows"]}
        self.assertEqual((d["rent"], d["result"]["2025"], d["result"]["2026"], d["debt"]["2025"]), ({"2024": -2300.0}, -110.0, 8585.0 - 7310.0, -500.0))

    def test_partners_who_were_others_before(self):
        """The booked years fall to who was a partner then (areas[].partners_before), each at their own tax rate -- by hand: the shares
        changed on 31 May 2025; Carl, a partner until then, has a row of his own, Bert has none of the year before he came."""
        cfg = gbr()
        cfg["areas"][1]["partners"] = [{"name": "Anna", "share_percent": 60, "tax_rate_percent": 42, "me": True}, {"name": "Bert", "share_percent": 40, "tax_rate_percent": 30}]
        same = copy.deepcopy(cfg)
        cfg["areas"][1]["partners_before"] = [{"until": "2025-05-31", "partners": [{"name": "Anna", "share_percent": 50, "tax_rate_percent": 42, "me": True},
                                                                                {"name": "Carl", "share_percent": 50, "tax_rate_percent": None}]}]
        acc = self.years(life(), cfg)
        self.assertEqual([(r["key"], r["name"], r.get("me")) for r in acc["rows"] if r["key"].startswith("partner:")],
                         [("partner:0", "Anna", True), ("partner:1", "Bert", None), ("partner:2", "Carl", None)])
        T, of = W.year_table(acc, plan=True), lambda c: [c.get(k, 0.0) for k in ("result", "tax", "partner:0", "partner:1", "partner:2", "result_after_tax")]
        self.assertEqual(of(T[(2024, "actual")]), [2620.0, -1100.4, -550.2, 0.0, -550.2, 1519.6])
        # until May five rents less 2.650 of AfA: 8.850, half each; from June seven rents, all costs, all interest, 3.710 of AfA:
        # -1.890, 60 to 40 -- Anna 3.291, Carl 4.425, Bert a loss of 756 at 30 %
        self.assertEqual(of(T[(2025, "actual")]), [6960.0, -3013.92, -1382.22, 226.8, -1858.5, 3946.08])
        self.assertEqual(of(T[(2026, "todate")]), [1720.0, -639.84, -433.44, -206.4, 0.0, 1080.16])                      # as today
        self.assertEqual(of(T[(2024, "plan")])[:5], [2445.0, -909.54, -616.14, -293.4, 0.0])                             # a calculation: today's
        own = copy.deepcopy(cfg)                                                       # a scenario with partners of its own: every year by its list
        own["real_estate"][0]["calcs"][0]["inputs"].update(partners_from_area=False, partners=[{"name": "Dora", "share_percent": 100, "tax_rate_percent": 10}])
        acc = self.years(life(), own)
        self.assertEqual([W.year_table(acc)[(y, "actual")]["tax"] for y in (2024, 2025)], [-262.0, -696.0])
        self.assertEqual([r["key"] for r in acc["rows"] if r["key"].startswith("partner:")], [])
        cfg["areas"][1]["partners_before"][0]["partners"] = copy.deepcopy(cfg["areas"][1]["partners"])                  # nothing changed: as without
        self.assertEqual(self.years(life(), cfg)["rows"], self.years(life(), same)["rows"])
        cfg["areas"][1]["partners_before"][0]["partners"] = [{"name": "Carl", "share_percent": 50, "tax_rate_percent": 10}]              # half of it nobody's: as today
        self.assertEqual(self.years(life(), cfg)["rows"], self.years(life(), same)["rows"])

    def test_partners_of_one_name(self):
        """Father and son both called Karl, one of them you; partners without a name: each keeps a row of his own -- by hand on 2024,
        2.620. A calculation that fails (its own list makes 90 %): as without one, the partners of the time."""
        two = lambda a, b, name="Karl": [{"name": name, "share_percent": a[0], "tax_rate_percent": a[1]}, {"name": name, "share_percent": b[0], "tax_rate_percent": b[1], "me": True}]
        cfg = gbr()
        cfg["areas"][1].update(partners=two((50, 45), (50, 30)), partners_before=[{"until": "2024-12-31", "partners": two((80, 45), (20, 30))}])
        of = lambda cfg, y=2024: {k: v for k, v in W.year_table(self.years(life(), cfg))[(y, "actual")].items() if k == "tax" or k.startswith("partner:")}
        self.assertEqual(of(cfg), {"tax": -1100.4, "partner:0": -943.2, "partner:1": -157.2})
        for a in cfg["areas"][1]["partners"] + cfg["areas"][1]["partners_before"][0]["partners"]:
            a["name"] = ""
        self.assertEqual(of(cfg), {"tax": -1100.4, "partner:0": -943.2, "partner:1": -157.2})
        bad = gbr({"partners_from_area": False, "partners": [{"name": "Dora", "share_percent": 90, "tax_rate_percent": 10}]})
        none = gbr(False)
        for c in (bad, none):
            c["areas"][1].update(partners=two((50, 45), (50, 30)), partners_before=[{"until": "2024-12-31", "partners": two((80, 45), (20, 30))}])
        self.assertEqual([of(bad), of(bad, 2025)], [of(none), of(none, 2025)]); self.assertEqual(of(bad)["tax"], -2436.0)          # (no AfA then: 5.800, 80 % at 45 % and 20 % at 30 %)

    def test_partners_changed_in_the_running_year(self):
        """Anna alone until 31 March 2026: what is booked falls to who was a partner, the rest of the plan to today's -- by hand:
        until March 6.900 of rent less 1.590 of AfA; from April 6.900 less 2.400, 3.320 and 4.770; 6.865 still planned."""
        cfg = gbr()
        cfg["areas"][1]["partners"] = [{"name": "Anna", "share_percent": 60, "tax_rate_percent": 42, "me": True}, {"name": "Bert", "share_percent": 40, "tax_rate_percent": 30}]
        cfg["areas"][1]["partners_before"] = [{"until": "2026-03-31", "partners": [{"name": "Anna", "share_percent": 100, "tax_rate_percent": 42}]}]
        T = W.year_table(self.years(life(), cfg), plan=True)
        of = lambda c: [c.get(k, 0.0) for k in ("result", "tax", "partner:0", "partner:1", "result_after_tax")]
        self.assertEqual([of(T[(y, "actual")])[:4] for y in (2024, 2025)], [[2620.0, -1100.4, -1100.4, 0.0], [6960.0, -2923.2, -2923.2, 0.0]])
        self.assertEqual(of(T[(2026, "todate")]), [1720.0, -894.72, -1325.52, 430.8, 825.28])
        self.assertEqual(of(T[(2026, "total")]), [8585.0, -3448.5, -3055.5, -393.0, 5136.5])
        self.assertEqual(of(T[(2027, "plan")])[1], of(W.year_table(self.years(life(), gbr()), plan=True)[(2027, "plan")])[1])

    def test_what_nobody_decided_is_unknown(self):
        """A cost not yet said to be passed on or not: the part passed on is unknown in that year -- and which category it is."""
        acc = self.years(life(), gbr(charges={"cats": {"Immobilien / Parkweg / Grundsteuer": {"kind": "1"}}}))
        r = next(r for r in acc["rows"] if r["key"] == "recoverable")
        self.assertEqual((r["a"], r["t"], r["d"]["2025"]), ({"2024": None, "2025": None, "2026": None}, None, None))
        self.assertEqual(self.hints(acc), {"charges": {"names": ["Immobilien / Parkweg / Verwaltung"]}})

    def test_without_a_calculation_only_what_was_booked(self):
        """No plan, no loans named by one: the partners' shares and rates of the area tax it (no rate named: 42 %, as there) --
        privately, nothing says the tax rate: unknown."""
        cfg = gbr(False, loans=["Darlehen GbR", "Zweites Darlehen"], charges=PASSED)
        cfg["areas"][1]["partners"] = [{"name": "Anna", "share_percent": 50, "tax_rate_percent": 40}, {"name": "Bert", "share_percent": 50}]
        acc = self.years(life(), cfg)
        self.assertEqual([(c["year"], c["kind"]) for c in acc["columns"]], [(2024, "actual"), (2025, "actual"), (2026, "todate")])
        self.assertEqual((acc["both_years"], set(self.hints(acc))), ([], {"no_calc"}))
        c = W.year_table(acc)[(2025, "actual")]
        # nothing says how much of the price the building is: no AfA -- the result is rent, costs and interest
        self.assertEqual((c["depreciation"], c["result"], c["tax"], c["partner:0"], c["partner:1"]), (0.0, 13320.0, -5461.2, -2664.0, -2797.2))
        private = {"real_estate": [{"id": "p1", "name": "Parkweg", "area": "g-Privat", "category": "Immobilien\\Parkweg"}]}
        acc = self.years([(1, "giro", date(2025, 3, 1), 900.0, {"cat": V + "Miete"})], private)
        c = W.year_table(acc)[(2025, "actual")]
        self.assertEqual((c["rent"], c["result"], c["tax"], c["result_after_tax"], c["value"]), (900.0, 900.0, None, None, None))
        self.assertLessEqual({"no_calc", "no_rate"}, set(self.hints(acc)))
        self.assertIn("value", acc["unknown"])               # (no account says what it is worth)

    def test_sold_within_a_year(self):
        """Sold in April 2026: nothing planned after it, the loan paid off from the proceeds apart from what was repaid before,
        nothing owned or owed at the year's end."""
        P = C.PropertyLikeADepot
        cfg, txs = P.life("Immobilien")
        cfg["real_estate"][0]["calcs"] = [{"id": "k", "name": "A", "active": True, "inputs": dict(CALC, transfer_date="2024-02-01", loans=[], horizon_years=10)}]
        acc = self.years(txs, cfg, more=P.MORE)
        self.assertEqual([(c["year"], c["kind"]) for c in acc["columns"]], [(2024, "actual"), (2025, "actual"), (2026, "todate")])
        self.assertEqual(self.hints(acc)["sold"], {"month": "2026-04"})
        c = W.year_table(acc)[(2026, "todate")]
        self.assertEqual({k: c.get(k) for k in ("cash_interest", "repayment", "cash_before", "sale", "payoff", "own", "value", "debt", "wealth_build")},
                         {"cash_interest": -4000.0, "repayment": 0.0, "cash_before": -4000.0, "sale": 405000.0, "payoff": -199500.0, "own": 201500.0,
                          "value": 0.0, "debt": 0.0, "wealth_build": -4000.0})
        # the AfA runs to the month before the sale's end as the register has it, also through a year without any booking
        a = next(r["a"] for r in acc["rows"] if r["key"] == "depreciation")
        self.assertEqual(sorted(a), ["2024", "2025", "2026"])
        self.assertLess(a["2025"], a["2026"])

    def test_planned_to_be_bought_and_sold(self):
        """Not bought yet: only the plan. Bought in June, a second part of the plan still to come this year -- and sold in the plan
        at the end of this year: the sale, the loans paid off and nothing left at the year's end."""
        acc = self.years([(1, "kk", date(2025, 1, 1), 1.0, {"cat": "Sonstiges"})], gbr({"transfer_date": "2027-03-01"}))
        self.assertEqual([c["kind"] for c in acc["columns"]], ["plan"] * 5)
        self.assertEqual((acc["columns"][0]["year"], acc["both_years"], self.hints(acc)), (2027, [], {}))
        acc = self.years(life(), gbr({"sale": {"year": 2026, "costs_percent": 5, "price_factor": 20, "prepayment_penalty": 1500}}, charges=PASSED))
        self.assertEqual([(c["year"], c["kind"]) for c in acc["columns"]], [(2024, "actual"), (2025, "actual"), (2026, "todate"), (2026, "total")])
        c = W.year_table(acc)[(2026, "total")]
        # 20 x 24.000 less 5 % and 1.500; the debt as booked less what the plan repays until then
        self.assertEqual({k: c[k] for k in ("sale", "payoff", "value", "debt", "equity", "own")},
                         {"sale": 454500.0, "payoff": -246000.0, "value": 0.0, "debt": 0.0, "equity": 0.0, "own": 8245.0 + 454500.0 - 246000.0})
        # the purchase planned for later this year: it and its loans in the running year with its plan, none of it as booked
        acc = self.years([(1, "kk", date(2026, 5, 2), -500.0, {"cat": V + "Gutachten"})], gbr({"transfer_date": "2026-10-01"}, charges=PASSED))
        T = W.year_table(acc)
        self.assertEqual((T[(2026, "todate")]["costs"], T[(2026, "todate")]["purchase"]), (-500.0, 0.0))
        c = T[(2026, "total")]
        self.assertEqual((c["purchase"], c["drawdown"], c["costs"], c["rent"], c["value"], c["debt"]), (-425000.0, 260000.0, -500.0 - 600.0 - 900.0 - 1000.0, 6900.0, 400000.0, -258500.0))

    def test_december_has_nothing_left_to_plan(self):
        txs = [t for t in life() if t[2] <= date(2025, 12, 15)]
        acc = self.years(txs, gbr(), date(2025, 12, 15))
        self.assertEqual([(c["year"], c["kind"]) for c in acc["columns"]][:3], [(2024, "actual"), (2025, "todate"), (2026, "plan")])

    def test_vat_in_rent_and_costs(self):
        """An area that files a VAT return: with the VAT it paid on booked to the property, rent and costs stand without it and the
        VAT in a row of its own, the result as in the tax overview; booked for the whole area only (one return for several
        properties): net as well, that row with what came in, said with how much; no return set up: with it, said -- also where
        only a lease says there is VAT in the rent."""
        def txs(where):
            return [(1, "kk", date(2025, 2, 1), 1190.0, {"cat": V + "Miete"}), (2, "kk", date(2025, 2, 5), -119.0, {"cat": V + "Reparatur"}),
                    (3, "kk", date(2025, 2, 6), -300.0, {"cat": V + "Grundsteuer"}), (4, "kk", date(2025, 4, 10), -100.0, {"cat": where, "name": "Finanzamt"})]
        vat = {"tax": {"vat": {"m": {"mode": "quarterly"}}}}
        acc = self.years(txs(V + "Umsatzsteuer"), dict(gbr(False), **vat))
        c = W.year_table(acc)[(2025, "actual")]
        self.assertTrue(acc["net"])
        self.assertEqual((c["rent"], c["costs"], c["vat"], c["result"], c["paid"]), (1000.0, -400.0, 190.0 - 19.0 - 100.0, 671.0, 671.0))
        self.assertFalse({"vat_general", "vat_unset"} & set(self.hints(acc)))
        # ... also where the area keeps one category for it and it was added to the property on its page
        same = self.years(txs("Umsatzsteuer"), dict(gbr(False, categories=["Umsatzsteuer"]), **vat))
        self.assertEqual((same["net"], W.year_table(same)[(2025, "actual")]), (True, c))
        acc = self.years(txs("Umsatzsteuer"), dict(gbr(False), **vat))
        c = W.year_table(acc)[(2025, "actual")]
        self.assertEqual((acc["net"], c["rent"], c["costs"], c.get("vat", 0.0), c["result"]), (True, 1000.0, -400.0, 171.0, 771.0))
        self.assertEqual((self.hints(acc)["vat_general"], self.hints(acc)["general"]), ({"amount": 171.0}, {"amount": -100.0}))
        acc = self.years(txs(V + "Umsatzsteuer"), gbr(False))
        c = W.year_table(acc)[(2025, "actual")]
        self.assertEqual((acc["net"], c["rent"], c["costs"], c["vat"], c["result"]), (False, 1190.0, -419.0, -100.0, 671.0))
        self.assertIn("vat_unset", self.hints(acc))
        for kind, said in (("taxable", True), ("exempt", False)):
            acc = self.years(txs("Umsatzsteuer")[:3], gbr(False, leases=[{"id": "w", "tenant": "Mieter", "start": "2025-01", "vat": kind}]))
            self.assertEqual((acc["net"], "vat_unset" in self.hints(acc)), (False, said))

    def test_a_payment_counted_in_another_year(self):
        """January's rent paid in December, counted in January's year for the tax: the result follows, the cash stays where it was paid."""
        rent = [(i, "kk", date(2025, i, 2), 900.0, {"cat": V + "Miete", "name": "Mieter", "iban": "DE98"}) for i in range(1, 13)]
        rent += [(13, "kk", date(2025, 12, 30), 900.0, {"cat": V + "Miete", "name": "Mieter", "iban": "DE98"}),
                 (14, "kk", date(2026, 2, 2), 900.0, {"cat": V + "Miete", "name": "Mieter", "iban": "DE98"})]
        T = W.year_table(self.years(rent, dict(gbr(False), tax={"year_of": {"13": 2026}})))
        self.assertEqual([(T[k]["rent"], T[k]["paid"]) for k in ((2025, "actual"), (2026, "todate"))], [(10800.0, 11700.0), (1800.0, 900.0)])

    def test_the_association_and_spread_upkeep(self):
        """Of the fee to the owners' association its statement says what went into the reserve, what of the rest is not passed on
        and what was spent from the reserve: the reserve no cost, but cash; upkeep spread over three years (§ 82b): a third of it a
        cost of each, all of it paid in the first."""
        txs = [(1, "kk", date(2024, 2, 1), 12000.0, {"cat": V + "Miete"}), (2, "kk", date(2024, 3, 1), -3600.0, {"cat": V + "Hausgeld"}),
               (3, "kk", date(2024, 5, 1), -900.0, {"cat": V + "Reparatur"}), (4, "kk", date(2025, 2, 1), 12000.0, {"cat": V + "Miete"})]
        cfg = gbr(False, charges={"cats": {"Immobilien / Parkweg / Reparatur": {"kind": ""}}}, depreciation={"housing": True, "tx": {"3": {"years": 3}}})
        cfg["tax"] = {"hoa": {"m": {"Parkweg": {"2024": {"admin": 700, "reserve": 900, "used": 450}}}}}
        T = W.year_table(self.years(txs, cfg))
        c = T[(2024, "actual")]
        self.assertEqual({k: c[k] for k in ("rent", "costs", "recoverable", "spread", "result", "paid", "reserve", "cash_before")},
                         {"rent": 12000.0, "costs": -(3600.0 - 900.0 + 450.0 + 300.0), "recoverable": -2000.0, "spread": -300.0, "result": 8550.0,
                          "paid": 12000.0 - 2700.0 - 900.0, "reserve": -900.0, "cash_before": 7500.0})
        self.assertEqual([(T[k]["costs"], T[k]["spread"], T[k]["paid"]) for k in ((2025, "actual"), (2026, "todate"))], [(-300.0, -300.0, 12000.0), (-300.0, -300.0, 0.0)])

    def test_two_properties_of_one_partnership(self):
        """What belongs to neither is shared out to neither, and said: the partners' withdrawals (one booked below its category is
        its own), the partnership's own costs. Two of the same last level: nothing says whose the tax result is -- unknown."""
        cfg = gbr(charges=PASSED)
        cfg["real_estate"].append({"id": "p2", "name": "Lindenhof", "area": "m", "category": "Immobilien\\Lindenhof", "property_account": "Haus Lindenhof"})
        txs = life() + [(900, "kk", date(2025, 6, 1), -250.0, {"cat": V + "Entnahmen"}), (901, "kk", date(2025, 6, 2), -80.0, {"cat": "Steuerberatung"}),
                        (902, "kk", date(2025, 6, 3), 700.0, {"cat": "Immobilien\\Lindenhof\\Miete"})]
        acc = self.years(txs, cfg)
        self.assertEqual(self.hints(acc), {"partners": {"amount": -6000.0}, "general": {"amount": -80.0}})
        T = W.year_table(acc)
        self.assertEqual([T[(y, "actual")]["distribution"] for y in (2024, 2025)], [0.0, -250.0])
        self.assertEqual(W.year_table(self.years(txs, cfg, n=1))[(2025, "actual")]["rent"], 700.0)
        cfg["real_estate"][1]["category"] = "Vermietung\\Parkweg"
        acc = self.years(txs, cfg)
        self.assertEqual(self.hints(acc)["shared"], {"name": "Parkweg"})
        c = W.year_table(acc)[(2025, "actual")]
        self.assertEqual((c["rent"], c["result"], c["tax"], c["paid"], c["cash_interest"]), (None, None, None, 21500.0, -8180.0))

    def test_what_is_not_linked_is_said(self):
        """A planned loan without its account: its interest unknown, not nothing (an account of the area no property names stands
        by its own name, as the tax overview counts it) -- booked by category it is known. A payment for the property from another
        area of yours is named. No category linked: that is said."""
        acc = self.years(life(), gbr(charges=PASSED, loan_accounts={"Bank A": "Darlehen GbR"}))
        self.assertEqual(self.hints(acc)["loans"], {"names": ["Bank B"]})
        T = W.year_table(acc)
        self.assertEqual([T[(2025, "actual")][k] for k in ("loan:0", "loan:1", "loan:2", "interest")], [-6000.0, None, -2180.0, -8180.0])
        self.assertEqual(next(r["name"] for r in acc["rows"] if r["key"] == "loan:2"), "Zweites Darlehen")
        txs = [(1, "kk", date(2025, 2, 1), 900.0, {"cat": V + "Miete"}), (2, "kk", date(2025, 2, 2), -70.0, {"cat": V + "Zinsen"}),
               (3, "giro", date(2025, 2, 3), -40.0, {"cat": V + "Reparatur"})]
        acc = self.years(txs, gbr(loan_accounts={}))
        self.assertNotIn("loans", self.hints(acc))
        self.assertEqual(self.hints(acc)["other_area"], {"areas": ["p"], "amount": -40.0})
        c = W.year_table(acc)[(2025, "actual")]
        self.assertEqual((c["loan:cat"], c["interest"], c["result"] - c["depreciation"], c["paid"], c["cash_interest"]), (-70.0, -70.0, 830.0, 900.0, -70.0))
        acc = self.years([(1, "kk", date(2025, 2, 1), 900.0, {"cat": "Anderes"})], gbr(category=""))
        self.assertIn("no_category", self.hints(acc))
        self.assertEqual({c["kind"] for c in acc["columns"]}, {"plan"})

    def test_kept_in_another_currency(self):
        """A loan in dollars: named, its interest and the debt unknown -- the euros stand as booked (Kontor does not convert)."""
        usd = dict(MORE, ge=("Zweites Darlehen", "Muster GbR", "liabilities", "DE23", "bank"))
        plain = C.make_ledger
        with mock.patch.object(C, "make_ledger", lambda txs, currency=None: plain(txs, {"ge": "USD"})):
            acc = self.years([t for t in life() if t[1] != "ge"] + [(990, "ge", date(2024, 7, 1), -65000.0, {})], gbr(charges=PASSED), more=usd)
        self.assertEqual(self.hints(acc)["foreign"], {"names": ["Zweites Darlehen"], "unknown": ["debt"]})
        c = W.year_table(acc)[(2025, "actual")]
        self.assertEqual((c["loan:0"], c["loan:1"], c["debt"], c["equity"], c["rent"]), (-6000.0, None, None, None, 27600.0))

    def test_the_workbook(self):
        """Two sheets, as on the page: the years, then each year planned, booked and the difference."""
        every, both = property_years.sheets(self.years(life(), gbr(charges=PASSED)))
        self.assertEqual((every.name, every.header), ("Rechnung", ["", "2024 Ist", "2025 Ist", "2026 bis heute", "2026 mit Plan", "2027 Plan", "2028 Plan"]))
        self.assertEqual((both.name, both.header[:7], both.header[-2:]), ("Soll - Ist", ["", "2024 Soll", "2024 Ist", "2024 \u0394", "2025 Soll", "2025 Ist", "2025 \u0394"], ["2026 mit Plan", "2026 \u0394"]))
        rows = {r[0].strip(): r[1:] for r in both.rows}
        self.assertEqual((rows["Ergebnis"][3:6], rows["Anna (ich)"][3:6]), ([7070.0, 6960.0, -110.0], [-1781.64, -1753.92, 27.72]))
        self.assertEqual([r for r in every.rows if len(r) == 1], [["Ergebnis (Steuer)"], ["Cashflow"], ["Kauf, Verkauf, Darlehen"], ["Vermögen"]])

    def test_a_purchase_the_bookings_do_not_show(self):
        """Held before the data begin: no return on the equity (nobody knows what it cost), all else as booked."""
        txs = [t for t in life() if t[2] > date(2024, 7, 10)] + [(990, "hpk", date(2024, 7, 20), 400000.0, {"purpose": "Bestand"}),
                                                                  (991, "gd", date(2024, 7, 20), -200000.0, {"purpose": "Bestand"}), (992, "ge", date(2024, 7, 20), -60000.0, {"purpose": "Bestand"})]
        acc = self.years(txs, gbr(charges=PASSED))
        self.assertEqual(acc["unknown"], ["purchase"])
        c = W.year_table(acc)[(2025, "actual")]
        self.assertEqual((c["roe"], c["wealth_build"], c["result"]), (None, 7120.0, 27600.0 - 6100.0 - 8180.0 - 6360.0))


if __name__ == "__main__":
    unittest.main()
