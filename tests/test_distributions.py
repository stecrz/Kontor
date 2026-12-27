"""What a partnership that lets property can pay its partners for their tax (distributions.py, service.distribution): each one's tax
on the own part of the result, the money there after rates, VAT, events and reserve, what was taken out already -- the proposal never
more than what is there. All names and amounts are made up; what is expected is worked out by hand."""
import calendar
import copy
import json
import os
import random
import shutil
import sys
import tempfile
import unittest
import unittest.mock
from datetime import date, timedelta
from fractions import Fraction

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
__import__("program")  # the program's parts on the path (src/<area>/), also when run alone
import accounting               # noqa: E402
import fixtures as F            # noqa: E402
import core                     # noqa: E402
import distributions as D       # noqa: E402
import partners as PA           # noqa: E402
import report                   # noqa: E402
import service                  # noqa: E402
import test_cashflow as C       # noqa: E402  (its ledger, its areas)
from test_partners import HALVES, THREE, area, cents   # noqa: E402

T3 = [dict(x, tax_rate_percent=r) for x, r in zip(THREE, (42, 30, 35))]


def people(lst, amount, year=2025):
    return PA.of_year(PA.spans(area(lst), year), [amount])


def paid(*lst):
    """Withdrawals: (partner, amount)."""
    return [{"partner": n, "by": "own" if n else "", "amount": -a} for n, a in lst]


def figures(r):
    return [(p["tax"], p["taken"], p["payout"], p["gap"]) for p in r["partners"]]


class ProposalByHand(unittest.TestCase):
    def test_two_partners(self):
        """A result of 10,000, half each, 42 % and 30 %: 2,100 and 1,500 of tax -- by shares 2,100 each."""
        r = D.result(2025, people(HALVES, 10000.0), [], 9000.0)
        self.assertEqual(figures(r), [(2100.0, 0.0, 2100.0, 0.0), (1500.0, 0.0, 2100.0, 0.0)])
        self.assertEqual((r["tax"], r["payout"], r["gap"], r["short"]), (3600.0, 4200.0, 0.0, False))
        # exactly what is needed; a cent less
        self.assertEqual(D.result(2025, people(HALVES, 10000.0), [], 4200.0)["payout"], 4200.0)
        r = D.result(2025, people(HALVES, 10000.0), [], 4199.99)
        self.assertEqual((figures(r), r["payout"], r["gap"], r["uneven"]), ([(2100.0, 0.0, 2100.0, 0.0), (1500.0, 0.0, 2099.99, 0.0)], 4199.99, 0.0, False))

    def test_three_partners(self):
        """22,700 at 40/40/20 %: 9,080 x 42 % = 3,813.60, 9,080 x 30 % = 2,724, 4,540 x 35 % = 1,589 -- 95.34 per percent of share."""
        r = D.result(2025, people(T3, 22700.0), [], 25000.0)
        self.assertEqual(figures(r), [(3813.6, 0.0, 3813.6, 0.0), (2724.0, 0.0, 3813.6, 0.0), (1589.0, 0.0, 1906.8, 0.0)])
        self.assertEqual([p["even"] for p in r["partners"]], [3813.6, 3813.6, 1906.8])
        self.assertEqual((r["tax"], r["payout"]), (8126.6, 9534.0))

    def test_a_loss_and_no_rate(self):
        r = D.result(2025, people(HALVES, -5000.0), [], 9000.0)
        self.assertEqual((figures(r), r["payout"]), ([(0.0, 0.0, 0.0, 0.0)] * 2, 0.0))
        # a partner without a rate: unknown, and no proposal for anyone -- with a loss nothing is missing
        r = D.result(2025, people(THREE, 1000.0), [], 9000.0)
        self.assertEqual([p["tax"] for p in r["partners"]], [168.0, 120.0, None])
        self.assertEqual((r["tax"], r["payout"], [p["payout"] for p in r["partners"]]), (None, None, [None] * 3))
        self.assertEqual(D.result(2025, people(THREE, -1.0), [], 9000.0)["payout"], 0.0)
        # what is there is unknown: the tax stands, no proposal
        r = D.result(2025, people(HALVES, 10000.0), [], None)
        self.assertEqual((r["tax"], r["payout"], r["gap"]), (3600.0, None, None))
        self.assertEqual(D.result(2025, [], [], 5.0)["partners"], [])

    def test_too_little_money(self):
        """The money went into the repayment: 3,000 there for 3,600 of tax -- 1,500 each, 600 missing for Anna. With 3,700 the tax of
        both could be paid, not by shares: 1,850 each, 250 missing -- said so. Nothing there, or less: nothing proposed."""
        r = D.result(2025, people(HALVES, 10000.0), [], 3000.0)
        self.assertEqual((figures(r), r["gap"], r["short"], r["uneven"]), ([(2100.0, 0.0, 1500.0, 600.0), (1500.0, 0.0, 1500.0, 0.0)], 600.0, True, False))
        r = D.result(2025, people(HALVES, 10000.0), [], 3700.0)
        self.assertEqual((figures(r), r["uneven"]), ([(2100.0, 0.0, 1850.0, 250.0), (1500.0, 0.0, 1850.0, 0.0)], True))
        for there in (0.0, -4000.0):
            r = D.result(2025, people(HALVES, 10000.0), [], there)
            self.assertEqual((figures(r), r["payout"], r["gap"]), ([(2100.0, 0.0, 0.0, 2100.0), (1500.0, 0.0, 0.0, 1500.0)], 0.0, 3600.0))
        # cents that do not divide: 100 among three thirds
        third = [{"name": n, "share_percent": 33.33, "tax_rate_percent": 40} for n in "ABC"]
        self.assertEqual([p["payout"] for p in D.result(2025, people(third, 9000.0), [], 100.0)["partners"]], [33.34, 33.33, 33.33])

    def test_taken_already(self):
        """Anna took 1,000: 1,100 left for her, Bernd 2,100. With 1,500 there: both up to 1,250 -- 250 and 1,250. More taken than due:
        nothing more for her, the others all the same; a payment to nobody known is not counted, one that is no withdrawal neither."""
        P = people(HALVES, 10000.0)
        r = D.result(2025, P, paid(("Anna", 400.0), ("Anna", 600.0)), 9000.0)
        self.assertEqual(figures(r), [(2100.0, 1000.0, 1100.0, 0.0), (1500.0, 0.0, 2100.0, 0.0)])
        self.assertEqual(r["taken"], 1000.0)
        self.assertEqual(figures(D.result(2025, P, paid(("Anna", 1000.0)), 1500.0)), [(2100.0, 1000.0, 250.0, 850.0), (1500.0, 0.0, 1250.0, 250.0)])
        self.assertEqual(figures(D.result(2025, P, paid(("Anna", 5000.0)), 9000.0)), [(2100.0, 5000.0, 0.0, 0.0), (1500.0, 0.0, 2100.0, 0.0)])
        self.assertEqual(figures(D.result(2025, P, paid(("Anna", 2000.0)), 500.0)), [(2100.0, 2000.0, 0.0, 100.0), (1500.0, 0.0, 500.0, 1000.0)])
        r = D.result(2025, P, paid((None, 300.0)) + [{"partner": None, "by": "own", "amount": -70.0}], 9000.0)
        self.assertEqual((r["unassigned"], r["taken"], r["payout"]), (300.0, 0.0, 4200.0))

    def test_shares_that_changed(self):
        """Halves up to 30 June 2025 (181 days), then 40/40/20 (184 days); 5,100 before, 2,100 after: Anna 2,550 + 840 = 3,390, Clara
        420. By days Anna holds (181 x 50 + 184 x 40) / 365 = 44.9589 %, Clara 10.0822 %. The level: Anna's 1,423.80."""
        sp = PA.spans(area(T3, ("2025-06-30", HALVES)), 2025)
        r = D.result(2025, PA.of_year(sp, [5100.0, 2100.0]), [], 9000.0)
        self.assertEqual([(p["name"], p["amount"], p["tax"]) for p in r["partners"]], [("Anna", 3390.0, 1423.8), ("Bernd", 3390.0, 1017.0), ("Clara", 420.0, 147.0)])
        w = Fraction(181 * 50 + 184 * 40, 365)
        self.assertEqual(D.weight(r["partners"][0], 2025), w)
        self.assertEqual([p["payout"] for p in r["partners"]], [1423.8, 1423.8, round(1423.8 * float(Fraction(184 * 20, 365) / w), 2)])

    def test_whose_payment(self):
        P = people(HALVES, 0.0) + [{"name": "Eva Muster", "me": False}, {"name": "Tom Muster", "me": False}]
        pay = lambda i, name="", iban="", category="", mine=False: {"id": i, "iban": iban, "mine": mine, "name": name, "category": category, "amount": -1.0}
        lst = [pay(1, "MUSTER, EVA"), pay(2, "Muster"), pay(3, "Bernds Laden"), pay(4, "Bernd"), pay(5, "x", "DE9"), pay(6, "y", "DE9"), pay(7, "x", "DE1", mine=True),
               pay(8, "Eva und Tom Muster"), pay(9, "Bernd"), pay(10, "", category="Eigenkapital / Entnahme Tom Muster"), pay(11, "Bernd")]
        choices = {"5": "Tom Muster", "9": "-", "11": "wer weg ist", "20": "Eva Muster", "21": "Eva Muster", "22": "Bernd"}
        learned = D.learn(lst + [pay(20, iban="DE7"), pay(21, iban="DE8"), pay(22, iban="DE8")], choices)
        self.assertEqual({k: v for k, v in learned.items() if not k[1]}, {("DE9", ""): "Tom Muster", ("DE7", ""): "Eva Muster"})     # (DE8 given to two: nobody's)
        D.assign(lst, P, choices, learned)
        self.assertEqual([(x["partner"], x["by"]) for x in lst], [("Eva Muster", "name"), (None, ""), (None, ""), ("Bernd", "name"), ("Tom Muster", "own"), ("Tom Muster", "iban"),
                                                                  ("Anna", "account"), (None, ""), (None, "own"), ("Tom Muster", "name"), ("Bernd", "name")])
        # an account learned in another year; your account, but the name is another partner's, or two partners'; the capital account's name
        more = [pay(30, "x", "DE7"), pay(31, "Bernd", "DE1", mine=True), pay(32, "Eva u Tom Muster", "DE1", mine=True), dict(pay(33, "Umbuchung"), capital="Kapitalkonto Bernd")]
        # an account learned for one, but the name says another: the name's -- unless you gave that very name to the first
        more += [pay(34, "Bernd", "DE9"), pay(35, "Bernd", "DE10")]
        learned["DE10", ""] = learned["DE10", "bernd"] = "Eva Muster"
        D.assign(more, P, choices, learned)
        self.assertEqual([(x["partner"], x["by"]) for x in more], [("Eva Muster", "iban"), ("Bernd", "name"), (None, ""), ("Bernd", "name"), ("Bernd", "name"), ("Eva Muster", "iban")])
        for text, booked, want in (("Einkommensteuer 2023", 2026, 2023), ("seit 2020", 2026, 2026), ("Entnahme 2025", 2026, 2025), ("Entnahme", 2026, 2026), ("2024 und 2025", 2026, 2026), ("Vertrag 2010", 2026, 2026), ("Rg 120254", 2026, 2026), ("fuer 2027", 2026, 2027)):
            self.assertEqual(D.year_named(text, booked), want, text)

    def test_a_loans_rhythm(self):
        """What a loan still takes, from the days and amounts of its payments: how often, how much, what of this month is open."""
        def said(today, *paid_, ahead=3):
            live, once, ended = D.rhythm([(date.fromisoformat(d), float(a)) for d, a in paid_], date.fromisoformat(today))
            cur = int(today[:4]) * 12 + int(today[5:7]) - 1
            due = lambda x: list(range(x["last"] + x["step"], cur + ahead + 1, x["step"]))
            return [(x["each"], sum(k <= cur for k in due(x)), sum(k > cur for k in due(x))) for x in live], [a for _, a in once] + [-a for _, a in ended]
        fifth = lambda *ms, a=1500: [("%04d-%02d-05" % (2025 + (m - 1) // 12, (m - 1) % 12 + 1), a) for m in ms]          # (13: January 2026)
        t = "2026-06-21"
        for want, paid_ in ((([(1500, 0, 3)], []), fifth(14, 15, 16, 17, 18)), (([(1500, 1, 3)], []), fifth(14, 15, 16, 17)), (([(1500, 0, 3)], []), fifth(17, 18)),
                            # an extra repayment beside a rate, with it in one booking, this month instead of the rate still open
                            (([(1500, 0, 3)], [3000]), fifth(14, 15, 16, 17, 18) + [("2026-05-20", 3000)]), (([(1500, 0, 3)], [4500]), fifth(14, 15, 16) + [("2026-05-05", 4500)] + fifth(18)),
                            (([(1500, 1, 3)], [3000]), [("2026-0%d-28" % m, 1500) for m in range(1, 6)] + [("2026-06-10", 3000)]),
                            (([(1500, 0, 3)], [4000]), fifth(14, 15, 16, 17) + [("2026-06-05", 4000)]),          # (rate and more, or a new rate: this month's is paid; named)
                            (([(1500, 1, 3)], [10000]), [("2026-0%d-25" % m, 1500) for m in range(1, 6)] + [("2026-06-19", 10000)]),          # (an extra days before the rate: no rate)
                            # an extra as high as the rate: named, the rate's rhythm stays; also just before a rate -- and that one, once it is there
                            (([(4500, 1, 1)], [5000]), [("2025-06-30", 4500), ("2025-09-29", 4500), ("2025-12-29", 4500), ("2026-03-30", 4500), ("2026-05-15", 5000)]),
                            (([(1500, 0, 3)], [1600]), fifth(12, 13, 14, 15, 16) + [("2026-05-04", 1600)] + fifth(17, 18)),
                            # ... exactly as high, long before: the rates booked after a weekend stay the rate's
                            (([(1500, 1, 3)], [1500]), [("2025-%s" % d, 1500) for d in ("08-22", "09-22", "10-22", "11-24", "12-22")] + [("2026-%s" % d, 1500) for d in ("01-22", "02-23", "02-24", "03-23", "04-22", "05-22")]),
                            (([(1500, 0, 3)], [1600]), [("2026-0%d-%s" % (m, d), 1500) for m, d in ((1, "02"), (2, "02"), (3, "02"), (4, "02"), (5, "04"), (6, "02"))] + [("2026-04-30", 1600)]),
                            # an extra between the first two rates, higher or lower: the rate's rhythm begins with the first, the extra is named
                            (([(1500, 0, 3)], [1900]), [("2026-03-04", 1500), ("2026-03-28", 1900), ("2026-04-06", 1500), ("2026-05-04", 1500), ("2026-06-04", 1500)]),
                            (([(1500, 1, 3)], [1100]), [("2026-03-25", 1500), ("2026-04-19", 1100), ("2026-04-27", 1500), ("2026-05-25", 1500)]),
                            (([(4500, 0, 1)], [5000]), [("2025-03-03", 4500), ("2025-04-17", 5000)] + [(d, 4500) for d in ("2025-06-02", "2025-09-01", "2025-12-01", "2026-03-02", "2026-06-01")]),
                            (([(4500, 1, 0)], [5500]), [("2024-12-30", 4500), ("2025-03-22", 5500), ("2025-06-30", 4500), ("2025-12-30", 4500)]),
                            # ... a few days before the next rate, after three of them
                            (([(1500, 1, 3)], [1200]), [("2026-03-20", 1500), ("2026-04-20", 1500), ("2026-05-20", 1500), ("2026-06-14", 1200)]),
                            # quarterly: open, paid; half a year; a year
                            (([(4500, 1, 1)], []), fifth(12, 15, a=4500)), (([(4500, 0, 1)], []), fifth(12, 15, 18, a=4500)), (([(900, 0, 0)], []), fifth(3, 15, a=900)),
                            # interest every month, repayment every quarter: both, each in its rhythm; seen once only: named
                            (([(200, 0, 3), (3000, 1, 1)], []), fifth(*range(7, 19), a=200) + [("2025-09-30", 3000), ("2025-12-30", 3000), ("2026-03-30", 3000)]),
                            (([(200, 0, 3)], [3000]), fifth(*range(14, 19), a=200) + [("2026-03-30", 3000)]),
                            # two loans of one category, the same amount on two days
                            (([(1500, 0, 3), (1500, 1, 3)], []), fifth(*range(10, 19)) + [("2026-0%d-25" % m, 1500) for m in range(1, 6)]),
                            # ... and one of them missing for over 20 days, or a loan paid off beside another: the last one named as ended
                            (([(200, 0, 3)], [-3000]), fifth(*range(7, 19), a=200) + [("2025-08-29", 3000), ("2025-11-28", 3000), ("2026-02-27", 3000)]),
                            (([(1500, 0, 3)], [-500]), fifth(*range(10, 19)) + [("2026-0%d-20" % m, 500) for m in range(1, 5)]),
                            # raised: as much as the last one; a lot: from the second new one on, the old one not named as ended; interest and
                            # repayment in one booking from now on; another day of the month: likewise
                            (([(2000, 0, 3)], []), fifth(13, 14, 15, 16, 17) + fifth(18, a=2000)), (([(3000, 0, 3)], []), fifth(12, 13, 14, 15, 16) + fifth(17, 18, a=3000)),
                            (([(1500, 0, 3)], []), fifth(12, 13, 14, 15, 16, a=700) + fifth(12, 13, 14, 15, 16, a=800) + fifth(17, 18)),
                            (([(1500, 0, 3)], []), [("2026-0%d-28" % m, 1500) for m in range(1, 5)] + [("2026-05-15", 1500), ("2026-06-15", 1500)]),
                            # raised a little, twice; ended; paid once: no rhythm
                            (([(1200, 0, 3)], []), fifth(14, 15, 16, a=1000) + fifth(17, 18, a=1200)), (([], [-1500]), fifth(13, 14, 15, 16)), (([], [1500]), fifth(18)), (([], []), [])):
            self.assertEqual(said(t, *paid_), want, paid_)
        # due on the last day, booked on the next working day: 31 January 2026 a Saturday, 28 February too, 31 May a Sunday
        last = [("2025-10-31", 1500), ("2025-12-01", 1500), ("2025-12-31", 1500), ("2026-02-02", 1500), ("2026-03-02", 1500), ("2026-03-31", 1500), ("2026-04-30", 1500), ("2026-06-01", 1500)]
        for today, want in (("2026-01-08", (1500, 1, 3)), ("2026-02-10", (1500, 1, 3)), ("2026-03-20", (1500, 1, 3)), ("2026-04-29", (1500, 1, 3)), ("2026-06-01", (1500, 1, 3)), ("2026-04-30", (1500, 0, 3))):
            self.assertEqual(said(today, *[x for x in last if x[0] <= today]), ([want], []), today)

    def test_money_that_came_back(self):
        x = lambda d, a, name="Bernd", iban="": {"date": "2026-%s" % d, "amount": a, "name": name, "iban": iban}
        out, back = D.sent_back([x("03-01", -400.0), x("04-01", -400.0), x("04-02", -90.0)], [x("04-03", 400.0), x("04-04", 90.0, "Clara"), x("06-01", 400.0)])
        self.assertEqual(([p["date"] for p in out], [(p["date"], p["amount"]) for p in back]), (["2026-03-01", "2026-04-02"], [("2026-04-04", 90.0), ("2026-06-01", 400.0)]))

    def test_the_year_so_far(self):
        """Clara half up to 31 March, then Bernd, 21 June: 90 of 172 days Clara, 82 Bernd -- not of 365; two of one name: counted once."""
        people_ = lambda *n: [{"name": x, "share_percent": 50, "tax_rate_percent": 40} for x in n]
        P = PA.of_year(PA.spans(area(people_("Anna", "Bernd"), ("2026-03-31", people_("Anna", "Clara"))), 2026), [1000.0, 0.0])
        w = {p["name"]: D.weight(p, 2026, date(2026, 6, 21)) for p in P}
        self.assertEqual(w, {"Anna": Fraction(50), "Clara": Fraction(50 * 90, 172), "Bernd": Fraction(50 * 82, 172)})
        self.assertEqual({p["name"]: D.weight(p, 2026) for p in P}["Clara"], Fraction(50 * 90, 365))
        self.assertEqual({p["name"]: D.weight(p, 2026, date(2027, 1, 5)) for p in P}["Clara"], Fraction(50 * 90, 365))
        same = [dict(p, name="Anna Muster") for p in people(HALVES, 1000.0)]
        self.assertEqual([p["taken"] for p in D.result(2025, same, paid(("Anna Muster", 300.0)), 900.0)["partners"]], [300.0, 0.0])
        r = D.result(2025, people(HALVES, 1000.0), None, 900.0)
        self.assertEqual((r["tax"], r["taken"], r["payout"], [p["taken"] for p in r["partners"]]), (360.0, None, None, [None, None]))

    def test_settings(self):
        ok = core._shape({"tax": {"distribution": {"m": {"months": 6, "reserve": 1000.555}, "n": {"months": 0, "reserve": -1}, "o": 3}, "partner_of": {"12": "Anna", "x": "Bernd", "13": 4, "14": "-"}}})["tax"]
        self.assertEqual((ok["distribution"], ok["partner_of"]), ({"m": {"months": 6, "reserve": round(1000.555, 2)}}, {"12": "Anna", "14": "-"}))
        self.assertEqual(D.settings({"tax": ok}, "m")["months"], 6); self.assertEqual(D.settings({"tax": ok}, "z"), {"months": 3, "reserve": 0.0})
        for junk in (5, {"distribution": 3}, {"distribution": {"m": None}}):
            self.assertEqual(D.settings({"tax": junk if isinstance(junk, dict) else {}}, "m"), {"months": 3, "reserve": 0.0})
        self.assertTrue({"distribution", "partner_of"} <= set(core.KEPT_TAX))                  # (your own payments: never in a package)

    def test_a_corporation(self):
        """10,000.01 of profit, 60 % yours, money enough: 6,000.01 and 4,000.00 gross; 25 % 1,500.00 and 1,000.00; the surcharge 5.5 %
        of it 82.50 and 55.00; net 4,417.51 and 2,945.00. The surcharge's fractions of a cent are left out, the tax is rounded."""
        rows = lambda r: [(x["who"], x["gross"], x["tax"], x["surcharge"], x["net"]) for x in r["rows"]]
        r = D.payout(10000.01, 0.0, 0.6, 50000.0)
        self.assertEqual((r["open"], r["gross"], r["short"], rows(r)), (10000.01, 10000.01, False, [("you", 6000.01, 1500.0, 82.5, 4417.51), ("others", 4000.0, 1000.0, 55.0, 2945.0)]))
        # 100 %: you alone; 333.33 -> 83.3325 = 83.33, 4.58315 = 4.58, 245.42; no share known: one row for all
        self.assertEqual(rows(D.payout(333.33, 0.0, 1.0, 333.33)), [("you", 333.33, 83.33, 4.58, 245.42)])
        self.assertEqual(rows(D.payout(333.33, 0.0, None, 333.33)), [("all", 333.33, 83.33, 4.58, 245.42)])
        # paid out already; more than the profit; too little money; none; a loss
        self.assertEqual([D.payout(5000.0, p, 1.0, m)[k] for p, m, k in ((2000.0, 9000.0, "gross"), (6000.0, 9000.0, "gross"), (0.0, 1200.0, "gross"), (0.0, 1200.0, "short"), (0.0, -3.0, "gross"))],
                         [3000.0, 0.0, 1200.0, True, 0.0])
        self.assertEqual((D.payout(-700.0, 0.0, 1.0, 900.0)["gross"], D.payout(-700.0, 0.0, 1.0, 900.0)["short"]), (0.0, False))
        # unknown stays unknown
        r = D.payout(None, 0.0, 0.5, 900.0); self.assertEqual((r["open"], r["gross"], r["rows"]), (None, None, []))
        r = D.payout(800.0, 0.0, 0.5, None); self.assertEqual((r["open"], r["gross"], r["rows"]), (800.0, None, []))
        self.assertEqual(D.clean_profit({"m": {"2025": {"profit": -5.555, "paid": -1}, "25": {"profit": 1}, "2024": {"profit": "7"}, "2023": 4}, "n": 3, "o": {"2025": {"paid": 2, "x": 1}}}),
                         {"m": {"2025": {"profit": round(-5.555, 2)}}, "o": {"2025": {"paid": 2.0}}})
        self.assertIn("profit", core.KEPT_TAX)

    def test_trade_tax(self):
        """140,000.00: less 24,500 = 115,500 x 3.5 % = 4,042.50 -> 4,042; x 410 % = 16,572.20. 24,699.99 -> 24,600 - 24,500 = 100 x 3.5 % =
        3.50 -> 3; the assessed base goes before; 0 % is none at all; unknown stays unknown, but below the allowance nothing is due."""
        self.assertEqual(D.trade_tax(140000.0, 410.0), (4042.0, 16572.2))
        self.assertEqual(D.trade_tax(24699.99, 400.0), (3.0, 12.0))
        self.assertEqual([D.trade_tax(v, 400.0) for v in (24599.99, 0.0, -5000.01)], [(0.0, 0.0)] * 3)
        self.assertEqual(D.trade_tax(140000.0, 410.0, 5000.0), (5000.0, 20500.0))
        self.assertEqual(D.trade_tax(140000.0, 0.0, 5000.0), (0.0, 0.0))
        self.assertEqual((D.trade_tax(140000.0, None), D.trade_tax(20000.0, None), D.trade_tax(None, 410.0), D.trade_tax(None, 0.0)), ((4042.0, None), (0.0, 0.0), (None, None), (0.0, 0.0)))
        self.assertEqual([n for n in ("Muster GmbH", "Muster GmbH & Co. KG", "Muster UG (haftungsbeschränkt)", "Anna Ag", "Beispiel AG", "Muster GmbH & Co. KGaA", "Agnes Seeger", "") if D.corporate(n)],
                         ["Muster GmbH", "Muster UG (haftungsbeschränkt)", "Beispiel AG", "Muster GmbH & Co. KGaA"])
        # several forms in one name: the last one is its own; a partnership of companies pays trade tax itself, its partners take none off
        for name, want in (("Muster GmbH KG", False), ("Muster Holding GmbH (vormals Muster KG)", True), ("Muster GmbH (KG-Komplementärin)", True), ("Muster KG (vormals Muster GmbH)", False), ("Muster & Co. GmbH", True), ("Muster GmbH & Co", False), ("Muster AG & Co. OHG", False), ("gGmbH Musterhaus", True), ("Muster gGmbH", True),
                           ("Wohnbau Muster eG", True), ("Muster GbR", False), ("Muster eGbR", False), ("Muster SE & Co. KGaA", True), ("Kanzlei Muster PartG mbB", False), ("Agathe Seidel", False)):
            self.assertEqual(D.corporate(name), want, name)
        self.assertEqual(D.clean_trade({"m": {"2025": {"profit": -5.555, "multiplier": 1001, "base": -1}, "25": {"base": 1}, "2024": {"multiplier": 0}, "2023": 4}, "n": 3, "o": {"2025": {"base": True}}}),
                         {"m": {"2025": {"profit": round(-5.555, 2)}, "2024": {"multiplier": 0.0}}})
        self.assertIn("trade", core.KEPT_TAX)

    def test_what_is_set_off(self):
        """70,000 each: 29,400 and 21,000 of income tax; four times 2,021 = 8,084 is less than the half of 16,572.20: 21,316 and 12,916 are
        left. At 280 % the trade tax itself is the limit: 5,658.80. A GmbH, a loss, and who left before the end: nothing."""
        def of(amount, mult, lst=HALVES):
            p = people(lst, amount); base, tax = D.trade_tax(amount, mult)
            D.set_off(p, PA.spans(area(lst), 2025)[-1]["partners"], base, tax)
            return [(x["gross"], x["credit"], x["due"]) for x in p]
        self.assertEqual(of(140000.0, 410.0), [(29400.0, 8084.0, 21316.0), (21000.0, 8084.0, 12916.0)])
        self.assertEqual(of(140000.0, 280.0), [(29400.0, 5658.8, 23741.2), (21000.0, 5658.8, 15341.2)])
        self.assertEqual(of(-1000.0, 410.0), [(0.0, 0.0, 0.0)] * 2)
        self.assertEqual(of(140000.0, None), [(29400.0, None, None), (21000.0, None, None)])
        self.assertEqual(of(140000.0, 410.0, [HALVES[0], dict(HALVES[1], tax_rate_percent=2)])[1], (1400.0, 1400.0, 0.0))              # (never more than the tax itself)
        self.assertEqual(of(140000.0, 410.0, [HALVES[0], dict(HALVES[1], name="Muster GmbH")])[1], (21000.0, 0.0, 21000.0))
        self.assertEqual(of(140000.0, 410.0, [HALVES[0], {k: v for k, v in HALVES[1].items() if k != "tax_rate_percent"}])[1], (None, None, None))
        # Clara was a partner till the end of June with Anna, then Bernd: 181 and 184 days of 365 of 140,000; the base goes to the partners of December alone
        a = area(HALVES, ("2025-06-30", [HALVES[0], dict(HALVES[1], name="Clara")]))
        sp = PA.spans(a, 2025); amounts = PA.by_days(140000.0, sp)
        self.assertEqual(amounts, [69424.66, 70575.34])
        p = PA.of_year(sp, amounts); D.set_off(p, sp[-1]["partners"], 4042.0, 16572.2)
        self.assertEqual({x["name"]: (x["amount"], x["credit"]) for x in p}, {"Anna": (70000.0, 8084.0), "Bernd": (35287.67, 8084.0), "Clara": (34712.33, 0.0)})
        # so far, up to the end of March: all of it before the change
        self.assertEqual(PA.by_days(900.0, sp, date(2025, 3, 31)), [900.0, 0.0])

    def test_random_distributions(self):
        """Random partners, rates, withdrawals, money: the proposals never add up to more than what is there, no one gets less than
        nothing, every missing cent of tax is named, nothing is held back while someone's need is open; with enough money each tax is
        covered in proportion. Every third case through the service, with a ledger, loans, events and a plan; every
        third the rates and the VAT due, counted from what they were drawn with."""
        for seed in F.fuzz_seeds("Ausschüttung"):
            rnd = random.Random("Ausschüttung %s" % seed)
            with self.subTest(seed=seed), F.case(seed):
                n = rnd.randint(1, 5)
                weights = [Fraction(rnd.randint(1, 10000), 100) for _ in range(n)]
                taxes, taken = [rnd.choice([0, rnd.randint(0, 900000)]) for _ in range(n)], [rnd.choice([0, 0, rnd.randint(0, 900000)]) for _ in range(n)]
                there = rnd.choice([-5, 0, 1, rnd.randint(0, 3000000), 10 ** 9])
                r = D.propose(taxes, weights, taken, there)
                pay, need = r["payout"], [max(v - e, 0) for v, e in zip(r["even"], taken)]
                self.assertLessEqual(sum(pay), max(there, 0))
                self.assertEqual(sum(pay), min(sum(need), max(there, 0)))
                self.assertTrue(all(0 <= p <= x for p, x in zip(pay, need)), (pay, need))
                self.assertEqual(r["gap"], [max(t - e - p, 0) for t, e, p in zip(taxes, taken, pay)])
                self.assertEqual(r["short"], sum(need) > max(there, 0))
                if not r["short"]:
                    self.assertEqual(sum(r["gap"]), 0)
                # by shares: who gets something stands, with what was taken, no higher per share than anyone still short (a cent aside)
                got = [Fraction(e + p) / w for e, p, w in zip(taken, pay, weights)]
                for i in range(n):
                    for k in range(n):
                        if pay[i] > 0 and pay[k] < need[k]:
                            self.assertLessEqual(got[i] - got[k], Fraction(1) / weights[i] + Fraction(1) / weights[k], (i, k))
                # a corporation: never more than the profit left and the money, the tax and what is paid out make it up to the cent
                profit, paid_, share, money = rnd.choice([None, rnd.randint(-10 ** 6, 10 ** 8)]), rnd.choice([0, rnd.randint(0, 10 ** 6)]), rnd.choice([None, 1.0, rnd.randint(1, 9999) / 10000]), rnd.choice([None, there])
                r = D.payout(None if profit is None else profit / 100, paid_ / 100, share, None if money is None else money / 100)
                self.assertEqual(r["gross"] is None, profit is None or money is None)
                if r["gross"] is not None:
                    self.assertEqual(cents(r["gross"]), min(max(profit - paid_, 0), max(money, 0)))
                    self.assertEqual(sum(cents(x["gross"]) for x in r["rows"]), cents(r["gross"]))
                    for x in r["rows"]:
                        g, tax, extra = cents(x["gross"]), cents(x["tax"]), cents(x["surcharge"])
                        self.assertEqual(cents(x["net"]), g - tax - extra)
                        self.assertLessEqual(abs(4 * tax - g), 2); self.assertTrue(0 <= 55 * tax - 1000 * extra < 1000, x)
                self.business(rnd, n)
                if seed % 3 == 0:
                    TheProposal.world(self, rnd)
                    TheProposal.business_world(self, rnd)
                if seed % 3 == 1:
                    TheProposal.owed_world(self, rnd)


    def business(self, rnd, n):
        """Trade tax and what of it is set off, worked out a second way: no one gets more than four times the own part of the base, the own
        part of the trade tax or the own tax; and exactly the least of the three (the rounding of the parts aside)."""
        profit = rnd.choice([rnd.randint(-10 ** 7, 10 ** 9), rnd.randint(2440000, 2480000)])
        mult, typed = rnd.choice([0, 200, 410.5, 900, rnd.randint(1, 1000)]), rnd.choice([None, None, rnd.randint(0, 10 ** 7) / 100])
        base, tax = D.trade_tax(profit / 100, float(mult), typed)
        want = 0 if not mult else typed if typed is not None else max(0, (profit // 10000 - 245) * 35 // 10)
        self.assertEqual(base, want, (profit, mult))
        self.assertLessEqual(abs(Fraction(str(tax)) - Fraction(str(base)) * Fraction(str(mult)) / 100), Fraction(1, 200))
        cut = sorted(rnd.sample(range(1, 10000), n - 1)); pct = [(b - a) / 100 for a, b in zip([0] + cut, cut + [10000])]
        lst = [{"name": "P%d" % i + rnd.choice(["", " GmbH"]), "share_percent": x, "tax_rate_percent": rnd.choice([0, 14, 42, 47.5])} for i, x in enumerate(pct)]
        p = people(lst, profit / 100)
        D.set_off(p, lst, base, tax)
        self.assertEqual(sum(cents(x["amount"]) for x in p), profit)
        for x, g in zip(p, lst):
            part = lambda v: Fraction(str(v)) * Fraction(str(g["share_percent"])) / 100
            least = Fraction(0) if g["name"].endswith("GmbH") else min(4 * part(base), part(tax), Fraction(str(x["gross"])))
            self.assertLessEqual(abs(Fraction(str(x["credit"])) - least), Fraction(4 * n + 4, 100), (x, g))          # (the largest share takes the rounding of the others)
            self.assertEqual(cents(x["due"]), cents(x["gross"]) - cents(x["credit"])); self.assertGreaterEqual(x["due"], 0)


class Store:
    def __init__(self, files):
        self.files = files

    def load_shared(self, name, default=None):
        return self.files.get(name, default)

    load = load_shared


class TheProposal(unittest.TestCase):
    """Through Kontor: the result of the tax page, the money of the report with its planning, the bookings to the partners."""
    RENT, OUT = "Vermietung\\Parkweg\\Miete", "Eigenkapital\\Entnahmen Gesellschafter"

    @classmethod
    def app(cls, txs, a, tax_=None, plan=None, today=C.TODAY, balance=None, more_areas=(), leases=(), books=None):
        cfg = core._shape(core.merged_config({"balance": dict({"roles": {k: v[2] for k, v in C.ACCOUNTS.items()}}, **(balance or {})), "areas": [
            {"id": "p", "name": "Privat", "kind": "private", "form": "private", "main_area": True, "accounts": ["Privat"]}, copy.deepcopy(a), *more_areas], "tax": tax_ or {},
            "cashflow": {"positions": {"Eigenkapital": "partners"}}, "real_estate": [{"id": "w", "name": "Parkweg", "category": "Vermietung\\Parkweg", "area": "m", "leases": copy.deepcopy(list(leases))}]}))
        led = C.make_ledger(txs)
        ds = {b["id"]: report.build_dataset(led, cfg, {}, today, b, {k: v[2] for k, v in C.ACCOUNTS.items()}) for b in core.bereiche_for(led, cfg)}
        ids = {k: b["cashflow"].pop("cf_ids") for k, b in ds.items()}
        return type("App", (), {"ledger": led, "config": cfg, "keep": lambda self, name, make, files=(): make(), "store": Store({"dataset.json": {"areas": ds}, "cf-ids.json": ids}), "plan_for": lambda self, k: (plan or {}) if k == "m" else {}, "letters_issued": lambda self: [], "books": books})()

    @classmethod
    def books(cls, test, *lists, begins=None):
        """Bookkeeping files of the area "m": (the title of a trial balance, revenue, costs, trade tax in it), amounts in euros."""
        d = tempfile.mkdtemp(prefix="kontor-aus-"); test.addCleanup(shutil.rmtree, d, ignore_errors=True)
        b, de = accounting.Books(F.new_store(d), None), lambda v: ("%.2f" % v).replace(".", ",")
        for i, (title, revenue, costs, tax) in enumerate(lists):
            rows = [("0800", "Gezeichnetes Kapital", -1000.0), ("1200", "Bank", 1000.0 + revenue - costs - tax), ("4210", "Miete", costs), ("4320", "Gewerbesteuer", tax), ("8400", "Umsatzerlöse", -revenue)]
            b.add("m", "SuSa %d.csv" % i, ("Summen- und Saldenliste %s\nKonto;Bezeichnung;Saldo\n" % title + "".join("%s;%s;%s\n" % (n, t, de(v)) for n, t, v in rows)).encode())
        if begins:
            b.arrange("m", begins=begins)
        return b

    def test_a_trading_partnership(self):
        """2025's list: 200,000 - 60,000 - 12,345.67 of trade tax: 127,654.33, before that tax 140,000. At 410 %: 16,572.20 of trade tax;
        21,316 and 12,916 left to pay (test_what_is_set_off). One month ahead 2,500 is there: 1,250 each."""
        trading = dict(area(HALVES), form="trading_partnership")
        books = self.books(self, ("Januar - Dezember 2025", 200000.0, 60000.0, 12345.67))
        app = self.app(self.txs(), trading, {"trade": {"m": {"2025": {"multiplier": 410}}}, "distribution": {"m": {"months": 1}}}, books=books)
        r = self.get(app, 2025); w = r["business"]
        self.assertEqual((w["books"]["result"], w["books"]["tax"], w["books"]["profit"], w["profit"], w["base"], w["trade_tax"], r["running"]), (127654.33, 12345.67, 140000.0, 140000.0, 4042.0, 16572.2, False))
        self.assertEqual((w["books"]["from"], w["books"]["to"], w["books"]["end"], w["books"]["ready"]), ("2025-01", "2025-12", "2025-12", True))
        self.assertEqual([(p["amount"], p["gross"], p["credit"], p["tax"], p["payout"], p["gap"]) for p in r["partners"]],
                         [(70000.0, 29400.0, 8084.0, 21316.0, 1250.0, 20066.0), (70000.0, 21000.0, 8084.0, 12916.0, 1250.0, 11666.0)])
        self.assertEqual((r["tax"], r["payout"], r["money"]["available"], r["result"]), (34232.0, 2500.0, 2500.0, 140000.0))
        # this year: no bookkeeping -- unknown, not nothing; the multiplier holds on; the year before is named
        r = self.get(app, 2026)
        self.assertEqual((r["business"]["profit"], r["partners"], r["payout"], r["business"]["multiplier"], r["business"]["multiplier_since"], r["before"]), (None, [], None, 410.0, "2025", 34232.0))
        # typed in: it goes before the bookkeeping, and the assessed base before the one worked out (5,000 x 410 % = 20,500; 4 x 2,500)
        r = self.get(self.app(self.txs(), trading, {"trade": {"m": {"2025": {"multiplier": 410, "profit": 150000, "base": 5000}}}}, books=books), 2025)
        self.assertEqual((r["result"], r["business"]["base_worked_out"], r["business"]["trade_tax"], [p["credit"] for p in r["partners"]], r["partners"][0]["tax"]), (150000.0, 4392.0, 20500.0, [10000.0, 10000.0], 21500.0))
        # no multiplier: no trade tax, no proposal; below the allowance none is needed
        r = self.get(self.app(self.txs(), trading, books=books), 2025)
        self.assertEqual((r["business"]["trade_tax"], [p["tax"] for p in r["partners"]], r["payout"], [p["gross"] for p in r["partners"]]), (None, [None, None], None, [29400.0, 21000.0]))
        r = self.get(self.app(self.txs(), trading, {"trade": {"m": {"2025": {"profit": 20000}}}}, books=self.books(self)), 2025)
        self.assertEqual((r["business"]["trade_tax"], [p["tax"] for p in r["partners"]]), (0.0, [4200.0, 3000.0]))
        # a loss: no tax; a sole trader: all of it; no partners entered: said
        r = self.get(self.app(self.txs(), trading, {"trade": {"m": {"2025": {"profit": -20000, "multiplier": 410}}}}, books=books), 2025)
        self.assertEqual((r["tax"], r["payout"], r["business"]["trade_tax"]), (0.0, 0.0, 0.0))
        r = self.get(self.app(self.txs(), dict(area([dict(HALVES[0], share_percent=100)]), form="trading_partnership"), {"trade": {"m": {"2025": {"multiplier": 410}}}}, books=books), 2025)
        self.assertEqual([(p["gross"], p["credit"], p["tax"]) for p in r["partners"]], [(58800.0, 16168.0, 42632.0)])
        r = self.get(self.app(self.txs(), dict(area([]), form="trading_partnership"), books=books), 2025); self.assertEqual((r["names"], r["partners"]), ([], []))
        self.assertIsNone(self.get(self.app(self.txs(), area(HALVES), books=books), 2025)["business"])

    def test_how_far_the_bookkeeping_goes(self):
        """Up to April: the profit so far. A business year from July: the one that ends in the year counts, its shares by its own days. A
        first short year: only what the user said tells when it ends."""
        trading = dict(area(HALVES), form="trading_partnership")
        get = lambda y, books, a=trading: self.get(self.app(self.txs(), a, {"trade": {"m": {"2024": {"multiplier": 400}}}}, books=books), y)
        r = get(2026, self.books(self, ("Januar - April 2026", 90000.0, 30000.0, 0.0), ("Januar - März 2026", 50000.0, 30000.0, 0.0), ("Januar - Dezember 2025", 80000.0, 30000.0, 0.0)))
        self.assertEqual((r["result"], r["running"], r["business"]["books"]["to"], r["business"]["books"]["end"], r["business"]["asof"]), (60000.0, True, "2026-04", "2026-12", "2026-04-30"))
        late = self.books(self, ("Juli 2025 - Juni 2026", 100000.0, 40000.0, 0.0), begins=7)
        a = dict(area(HALVES, ("2025-12-31", [HALVES[0], dict(HALVES[1], name="Clara")])), form="trading_partnership")
        r = get(2026, late, a)              # (184 of 365 days: 30,246.58 of 60,000 with Clara)
        self.assertEqual((r["result"], r["business"]["span"], {p["name"]: p["amount"] for p in r["partners"]}), (60000.0, ["2025-07-01", "2026-06-30"], {"Anna": 30000.0, "Bernd": 14876.71, "Clara": 15123.29}))
        self.assertIsNone(get(2025, late, a)["business"]["profit"])
        # March to December 2025, the first year: said to begin in January it belongs to 2025
        self.assertEqual(get(2025, self.books(self, ("März - Dezember 2025", 70000.0, 30000.0, 0.0), begins=1))["result"], 40000.0)

    @classmethod
    def business_world(cls, test, rnd):
        """A random trading partnership through Kontor: its profit out of random lists, the proposal within the money."""
        lst, lists = rnd.choice([HALVES, T3, THREE]), []
        for m in sorted(rnd.sample(range(1, 13), rnd.randint(0, 3))):
            lists.append((m, round(rnd.uniform(0, 400000), 2), round(rnd.uniform(0, 200000), 2), round(rnd.choice([0, rnd.uniform(0, 30000)]), 2)))
        mult, typed = rnd.choice([None, 0, 410, 380.5]), rnd.choice([None, None, round(rnd.uniform(-50000, 300000), 2)])
        mine = {k: v for k, v in (("multiplier", mult), ("profit", typed)) if v is not None}
        months = ["Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September", "Oktober", "November", "Dezember"]
        books = cls.books(test, *[("Januar - %s 2025" % months[m - 1] if m > 1 else "Januar 2025", a, b, c) for m, a, b, c in lists], begins=1)
        paid_ = round(rnd.uniform(1, 900), 2)
        app = cls.app(cls.txs(cls) + [(300, "kk", date(2026, 2, 15), -paid_, {"cat": cls.OUT, "name": "Anna", "purpose": "Entnahme 2025"})], dict(area(lst), form="trading_partnership"),
                      {"trade": {"m": {"2025": mine}}, "distribution": {"m": {"months": rnd.randint(1, 3)}}}, books=books)
        r = service.distribution(app, "m", 2025, C.TODAY); w = r["business"]
        want = typed if typed is not None else round(lists[-1][1] - lists[-1][2], 2) if lists else None          # (revenue less costs: the trade tax booked does not count)
        test.assertEqual(w["profit"], want, lists)
        if want is None:
            test.assertEqual((r["partners"], r["payout"]), ([], None))
            return
        test.assertEqual((w["base"], w["trade_tax"]), D.trade_tax(want, None if mult is None else float(mult)))
        test.assertEqual(sum(cents(p["amount"]) for p in r["partners"]), cents(want))
        test.assertEqual(next(p["taken"] for p in r["partners"] if p["name"] == "Anna"), paid_)
        test.assertEqual(r["payout"] is None, any(p["tax"] is None for p in r["partners"]))
        if r["payout"] is not None:
            test.assertLessEqual(cents(r["payout"]), max(cents(r["money"]["available"]), 0))
            test.assertTrue(all(cents(p["tax"]) == cents(p["gross"]) - cents(p["credit"]) for p in r["partners"]))

    def txs(self):
        """Rent 2,000 a month, a loan paid with 1,500 a month: 200 of interest, 1,300 of repayment -- January to June 2026 (the
        first rate, all of it repayment, in December 2025)."""
        out = [(1, "vd", date(2025, 12, 1), -60000.0, {}), (2, "kk", date(2025, 12, 1), 2500.0, {"cat": "Eigenkapital\\Einlagen"}),
               (3, "kk", date(2025, 12, 5), -1500.0, {"purpose": "Rate", "cat": "Umbuchung"}), (4, "vd", date(2025, 12, 5), 1500.0, {"purpose": "Rate", "cat": "Umbuchung"})]
        for m in range(1, 7):
            out += [(10 * m, "kk", date(2026, m, 3), 2000.0, {"cat": self.RENT, "name": "Erika Beispiel"}), (10 * m + 1, "kk", date(2026, m, 5), -1500.0, {"purpose": "Rate", "cat": "Umbuchung"}),
                    (10 * m + 2, "vd", date(2026, m, 5), 1500.0, {"purpose": "Rate", "cat": "Umbuchung"}), (10 * m + 3, "vd", date(2026, m, 5), -200.0, {"purpose": "Zinsen"})]
        return out

    def get(self, app, y=2026, today=C.TODAY):
        r = service.distribution(app, "m", y, today)
        json.dumps(r)
        return r

    def test_the_money(self):
        """The result so far 6 x 1,800 = 10,800 (the repayment does not lower it): 5,400 each, tax 2,268 and 1,620. On the account
        1,000 + 6 x 500 = 4,000, three rates of 1,500 to come: -500 -- nothing to pay out, 3,888 missing."""
        r = self.get(self.app(self.txs(), area(HALVES)))
        self.assertEqual((r["result"], [o["name"] for o in r["objects"]], r["running"]), (10800.0, ["Parkweg"], True))
        self.assertEqual([p["tax"] for p in r["partners"]], [2268.0, 1620.0])
        m = r["money"]
        self.assertEqual((m["cash"], [(x["amount"], x["this_month"]) for x in m["rates"]], m["available"], m["until"]), (4000.0, [(4500.0, 0.0)], -500.0, "2026-09"))
        self.assertEqual((r["payout"], r["gap"], m["no_rate"], r["put_in"]), (0.0, 3888.0, [], 0.0))
        # one month ahead: 2,500 there -- 1,250 each; with a reserve of 500: 1,000 each
        app = self.app(self.txs(), area(HALVES), {"distribution": {"m": {"months": 1}}})
        r = self.get(app)
        self.assertEqual((r["money"]["available"], [p["payout"] for p in r["partners"]], [p["gap"] for p in r["partners"]]), (2500.0, [1250.0, 1250.0], [1018.0, 370.0]))
        r = self.get(self.app(self.txs(), area(HALVES), {"distribution": {"m": {"months": 1, "reserve": 500}}}))
        self.assertEqual([p["payout"] for p in r["partners"]], [1000.0, 1000.0])
        # June's rate not booked yet: 1,500 more on the account, and a rate more to come
        r = self.get(self.app([x for x in self.txs() if x[0] not in (61, 62, 63)], area(HALVES)))
        self.assertEqual((r["money"]["cash"], [(x["amount"], x["this_month"]) for x in r["money"]["rates"]], r["money"]["available"]), (5500.0, [(6000.0, 1500.0)], -500.0))
        # a planned event that costs money counts, one that brings some does not
        ev = {"events": [{"text": "Dach", "kind": "expense", "amount": 700, "month": "2026-08"}, {"text": "Zuschuss", "kind": "income", "amount": 5000, "month": "2026-08"}]}
        r = self.get(self.app(self.txs(), area(HALVES), plan=ev))
        self.assertEqual(([x["amount"] for x in r["money"]["events"]], r["money"]["available"]), ([700.0], -1200.0))

    def vat(self, txs, extension=False, today=C.TODAY, basis="ist", leases=(), **st):
        class Day(date):
            @classmethod
            def today(cls):
                return today
        app = self.app(txs, area(HALVES), dict({"vat": {"m": {"mode": "monthly", "basis": basis, "extension": extension}}, "vat_rates": {"Vermietung / Parkweg / Miete": "out:19"}}, **st), today=today, leases=leases)
        with unittest.mock.patch("service.date", Day):
            owed, unpaid = service._vat_owed(app, "m", today)
            return [(x["key"][5:], x["amount"]) for x in owed], [x["key"][5:] for x in unpaid], self.get(app, today=today)

    def test_vat_owed(self):
        """Rent of 2,000 with 19 % VAT: 1,680 of whole euros net, 319.20 a month, the same every month -- each payment covers one
        month. With the extension: paid on 10 March, 10 April, 11 May and 10 June (April's): May's is owed, and June's so far.
        Without it, nothing ever marked filed: April's and May's not paid, April's past its day by over a month only named."""
        office = lambda i, m, d, a=-319.2, cat="Steuern\\Umsatzsteuer": (400 + i, "kk", date(2026, m, d), a, {"cat": cat, "name": "Finanzamt"})
        dues = [office(0, 3, 10), office(1, 4, 10), office(2, 5, 11), office(3, 6, 10)]
        owed, unpaid, r = self.vat(self.txs() + dues, True)
        self.assertEqual((owed, unpaid), ([("05", 319.2), ("06", 319.2)], []))
        self.assertEqual((r["money"]["available"], r["money"]["vat"][0]["due"], [x["running"] for x in r["money"]["vat"]], r["money"]["vat_special"]), (round(4000 - 4 * 319.2 - 4500 - 638.4, 2), "2026-07-10", [False, True], False))
        kz = lambda v: {n: 0 for n in ("48", "66", "86", "73", "74", "67", "50", "37", "39")} | {"81": 1680, "83": v}
        filed = lambda v=319.2, *months: {"vat_filed": {"m": {"2026-%02d" % m: {"at": "2026-06-09", "kz": kz(v)} for m in months}}}
        self.assertEqual(self.vat(self.txs() + dues, True, **filed(319.2, 5))[0], [("05", 319.2), ("06", 319.2)])          # (filed, not paid yet)
        on_time = [office(0, 2, 10), office(1, 3, 10), office(2, 4, 10)]
        self.assertEqual(self.vat(self.txs() + on_time)[:2], ([("05", 319.2), ("06", 319.2)], ["04"]))
        self.assertEqual(self.vat(self.txs() + on_time, **filed(319.2, 3))[:2], ([("04", 319.2), ("05", 319.2), ("06", 319.2)], []))       # ("Offen" asks for April's)
        # a payment of another amount that names the VAT: something else was filed; one that does not: none of it
        self.assertEqual(self.vat(self.txs() + on_time + [office(3, 5, 10, -300.0), office(4, 6, 10, -290.0, "Steuern")])[:2], ([("05", 319.2), ("06", 319.2)], []))
        # a craftsman's bill, a loan's rate or a fee of just that amount: no VAT paid; without a category it may be
        for cat, name in (("Vermietung\\Parkweg\\Reparatur", "Handwerker"), ("Vermietung\\Parkweg\\Tilgung", "Beispielbank"), ("Kosten\\Steuerberatung", "Kanzlei Muster")):
            self.assertEqual(self.vat(self.txs() + on_time + [office(3, 5, 10, cat=cat)[:4] + ({"cat": cat, "name": name},)])[1], ["04"], cat)
        self.assertEqual(self.vat(self.txs() + on_time + [office(3, 5, 10)[:4] + ({"cat": "", "name": "Stadtkasse"},)])[:2], ([("05", 319.2), ("06", 319.2)], []))
        # changed since it was filed: what is more than was paid
        self.assertEqual(self.vat(self.txs() + on_time + [office(3, 5, 10), office(4, 6, 10, -100.0)], **filed(100.0, 5))[:2], ([("05", 219.2), ("06", 319.2)], []))
        self.assertEqual(self.vat(self.txs() + on_time + [office(3, 5, 10)], **filed(100.0, 5))[0], [("05", 319.2), ("06", 319.2)])
        # with the extension the special prepayment of 10 February is none for January; one for a year long gone is none for this one
        early = lambda *more: self.vat(self.txs() + list(more), True, date(2026, 2, 20), vat_filed={"m": {"2025-12": {"at": "2026-02-09", "kz": kz(0)}}})[0]
        self.assertEqual((early(), early(office(0, 2, 10, -500.0))), ([("01", 319.2), ("02", 319.2)],) * 2)
        # as tax offices write it in a debit; a craftsman's bill that names the VAT is none
        self.assertEqual([report.pays_vat(*x) for x in (("Finanzen", "Finanzamt Musterstadt", "UMS.ST MAI.26"), ("", "Finanzamt Musterstadt", "Umsatzst. 05/26"), ("", "Handwerker", "Ums.St 19 %"), ("", "Finanzamt Musterstadt", "Einkommensteuer"))], [True, True, False, False])
        self.assertEqual(self.vat(self.txs() + on_time + [office(3, 5, 10, -300.0)[:4] + ({"cat": "Steuern\\Umsatzsteuer", "name": "Finanzamt", "purpose": "Umsatzsteuer 2023"},)])[1], ["04"])
        # the special prepayment of the extension falls into the months ahead: named
        self.assertEqual([self.vat(self.txs(), ext, date(2026, 11, 20))[2]["money"]["vat_special"] for ext in (True, False)], [True, False])
        self.assertEqual(service._vat_owed(self.app(self.txs(), area(HALVES)), "m", C.TODAY), ([], []))

    def test_vat_owed_on_rent_agreed(self):
        """A shop let for 1,000 and 190 of VAT a month, paid from January to April, then no longer; the VAT paid for January to
        April. Taxed by what was agreed, May's and June's are owed all the same; by what was received, nothing is."""
        shop = {"id": "l1", "tenant": "Muster Handel GmbH", "start": "2026-01", "units": [{"name": "Laden", "kind": "commercial", "area_sqm": 100}], "due_workday": False,
                "rents": [{"from": "2026-01", "net": 1000, "utilities": 0, "reason": "start"}], "vat": "taxable", "payers": [{"iban": "DE77", "name": ""}]}
        txs = [(1, "kk", date(2025, 12, 1), 5000.0, {"cat": "Eigenkapital\\Einlagen"})]
        for m in range(1, 5):
            txs += [(10 * m, "kk", date(2026, m, 3), 1190.0, {"cat": self.RENT, "name": "Muster Handel GmbH", "iban": "DE77"}),
                    (10 * m + 1, "kk", date(2026, m + 1, 10), -190.0, {"cat": "Steuern\\Umsatzsteuer", "name": "Finanzamt"})]
        owed, unpaid, r = self.vat(txs, basis="soll", leases=[shop])
        self.assertEqual((owed, unpaid, r["money"]["available"]), ([("05", 190.0), ("06", 190.0)], [], 5000.0 + 4 * 1000 - 380))
        owed, unpaid, r = self.vat(txs, leases=[shop])
        self.assertEqual((owed, unpaid, r["money"]["available"]), ([], [], 9000.0))

    def test_what_a_loan_takes(self):
        """The rates as they left the account, whatever the planning's average makes of them; one entered in the planning as entered."""
        rate = lambda n, y, m, d, a=1500.0, zins=200.0: [(n, "kk", date(y, m, d), -a, {"purpose": "Rate", "cat": "Umbuchung"}), (n + 1, "vd", date(y, m, d), a, {"purpose": "Rate", "cat": "Umbuchung"})] \
            + ([(n + 2, "vd", date(y, m, 1), -zins, {"purpose": "Zinsen"})] if zins else [])
        start = [(1, "vd", date(2026, 2, 20), -100000.0, {}), (2, "kk", date(2025, 1, 5), 50000.0, {"cat": "Eigenkapital\\Einlagen"})]
        def money(*lists, plan=None):
            m = self.get(self.app(start + [x for l in lists for x in l], area(HALVES), None, plan))["money"]
            self.assertEqual(cents(m["available"]), cents(m["cash"]) - sum(cents(x["amount"]) for k in ("rates", "events", "vat") for x in m[k]))
            return [(x["amount"], x["this_month"], x["parts"] and [(p["count"], p["each"]) for p in x["parts"]], x["planned"]) for x in m["rates"]], [(x["name"] or x["row"], (x["last"] or {}).get("amount")) for x in m["no_rate"]]
        spring = rate(10, 2026, 3, 5) + rate(20, 2026, 4, 5) + rate(30, 2026, 5, 5)
        june, three = rate(40, 2026, 6, 5), [(4500.0, 0.0, [(3, 1500.0)], False)]
        # an account since 2025, the loan since March: 3 x 1,500 all the same; paid once so far: named with it
        self.assertEqual(money(spring, june), (three, []))
        self.assertEqual(money(june), ([], [("Verkäuferdarlehen", 1500.0)]))
        # this month: the rate went out, the interest is not charged yet -- nothing open; the interest charged, the rate not (most of it
        # interest, or all of it): the whole rate
        self.assertEqual(money(spring, rate(40, 2026, 6, 5, zins=0))[0], three)
        for zins in (200.0, 1100.0, 1500.0):
            paid_ = [x for m in (3, 4, 5) for x in rate(m * 10, 2026, m, 28, zins=zins)]
            self.assertEqual(money(paid_, rate(60, 2026, 6, 28, zins=zins)[2:])[0], [(6000.0, 1500.0, [(4, 1500.0)], False)], zins)
        # an extra repayment in May: named, no rate
        m = self.get(self.app(start + spring + [(50, "kk", date(2026, 5, 20), -3000.0, {"cat": "Umbuchung", "purpose": "Sondertilgung"}), (51, "vd", date(2026, 5, 20), 3000.0, {"cat": "Umbuchung", "purpose": "Sondertilgung"})] + june, area(HALVES)))["money"]
        self.assertEqual([(x["amount"], x["once"]) for x in m["rates"]], [(4500.0, [{"date": "2026-05-20", "amount": 3000.0}])])
        # quarterly, June's still open; a rate that came back unpaid the day after
        self.assertEqual(money(rate(10, 2025, 12, 15, 4500.0) + rate(20, 2026, 3, 15, 4500.0))[0], [(9000.0, 4500.0, [(2, 4500.0)], False)])
        self.assertEqual(money(spring, june, [(60, "kk", date(2026, 6, 8), 1500.0, {"purpose": "Rate", "cat": "Umbuchung"}), (61, "vd", date(2026, 6, 8), -1500.0, {"purpose": "Rate", "cat": "Umbuchung"})])[0], [(6000.0, 1500.0, [(4, 1500.0)], False)])
        # the planning: a rate entered, with its interest and without; a rule for the row; a value for one month; "none"
        rows = lambda **k: {"rows": {"financing/Verkäuferdarlehen / " + n: v for n, v in k.items()}}
        self.assertEqual(money(spring, june, plan={"loans": {"Verkäuferdarlehen": {"payment": 1800, "interest_percent_pa": 2}}})[0], [(5400.0, 0.0, None, True)])
        self.assertEqual(money(spring, june, plan={"loans": {"Verkäuferdarlehen": {"payment": 1800}}})[0], [(5400.0, 0.0, None, True)])
        self.assertEqual(money(spring, june, plan=rows(Tilgung={"method": "fix", "amount": -1700}, Zinsen={"method": "fix", "amount": -100}))[0], [(5400.0, 0.0, None, True)])
        self.assertEqual(money(spring, june, plan=rows(Tilgung={"amounts": {"2026-08": -5000}}, Zinsen={"amounts": {"2026-08": -200}}))[0], [(8200.0, 0.0, None, True)])          # (1,500 + 5,200 + 1,500)
        self.assertEqual(money(spring, june, plan=rows(Tilgung={"amounts": {"2027-01": -5000}}))[0], three)
        self.assertEqual(money(spring, june, plan=rows(Tilgung={"method": "none"}, Zinsen={"method": "none"})), ([], []))
        # ... with its interest, but none booked yet: the whole rate, not only its repayment
        self.assertEqual(money(*[rate(m * 10, 2026, m, 5, zins=0) for m in (3, 4, 5, 6)], plan={"loans": {"Verkäuferdarlehen": {"payment": 1500, "interest_percent_pa": 3}}})[0], [(4500.0, 0.0, None, True)])
        # interest every month, the repayment every half year: one so far, or June's missing -- named, however long ago, while it is owed
        zins = lambda until: [x for k in range(24304, until) for x in [(9000 + 2 * k, "kk", date(k // 12, k % 12 + 1, 2), -200.0, {"cat": "Umbuchung"}), (9001 + 2 * k, "vd", date(k // 12, k % 12 + 1, 2), 200.0, {"cat": "Umbuchung"})]]
        old = [(1, "vd", date(2025, 3, 20), -100000.0, {}), start[1]]
        once = lambda *l: [(x["amount"], [o["amount"] for o in x["once"]], [(o["date"], o["amount"]) for o in x["ended"]]) for x in self.get(self.app(old + [x for y in l for x in y], area(HALVES)))["money"]["rates"]]
        self.assertEqual(once(zins(24318), rate(10, 2025, 12, 30, 3000.0, 0)), [(600.0, [3000.0], [])])
        self.assertEqual(once(zins(24318), *[rate(n * 10, y, m, 27, 3000.0, 0) for n, (y, m) in enumerate(((2025, 8), (2025, 11), (2026, 2)), 1)]), [(600.0, [], [("2026-02-27", 3000.0)])])
        # nothing due in these months, but an extra paid: the loan stands there with 0 and names it
        self.assertEqual(once(rate(10, 2025, 4, 28, 6000.0, 0), rate(20, 2026, 4, 28, 6000.0, 0), rate(30, 2026, 5, 20, 900.0, 0)), [(0.0, [900.0], [])])
        # the last of the debt; never paid: named
        small = [(1, "vd", date(2026, 2, 20), -8000.0, {}), start[1]]
        m = self.get(self.app(small + spring + june, area(HALVES)))["money"]
        self.assertEqual([(x["amount"], x["parts"], x["planned"]) for x in m["rates"]], [(2800.0, None, False)])                     # (8,000 - 4 x 1,300)
        self.assertEqual(money(), ([], [("Verkäuferdarlehen", None)]))
        # by category, no account of its own: as paid; with a rule for the category as planned; ended in April: named, not deducted
        cat = lambda *ms: [(70 + m, "kk", date(2026, m, 5), -1500.0, {"cat": "Kredit\\Rate"}) for m in ms]
        got = lambda txs, plan=None: (lambda m: ([(x["amount"], x["this_month"], x["account"]) for x in m["rates"]], [x["last"] for x in m["no_rate"]]))(self.get(self.app(start[1:] + txs, area(HALVES), None, plan))["money"])
        self.assertEqual(got(cat(2, 3, 4, 5, 6)), ([(4500.0, 0.0, None)], []))
        row = next(z["row"] for sec in service._funds_plan(self.app(start[1:] + cat(5, 6), area(HALVES)), "m")["cashflow"]["sections"] if sec["name"] == "financing" for z in sec["rows"] if z["kind"] == "repayment")
        self.assertEqual(got(cat(2, 3, 4, 5, 6), {"rows": {"financing/" + row: {"categories": {"Kredit / Rate": {"method": "fix", "amount": -1800}}}}}), ([(5400.0, 0.0, None)], []))
        self.assertEqual(got(cat(1, 2, 3, 4)), ([], [{"date": "2026-04-05", "amount": 1500.0}]))
        # the planning shorter than the months ahead: all of them all the same; events of this month that take money: named, not deducted
        r = self.get(self.app(start + spring + june, area(HALVES), {"distribution": {"m": {"months": 12}}}, {"horizon_months": 3, "events": [
            {"text": "Dach", "kind": "expense", "amount": 7000, "month": "2026-06"}, {"text": "Fenster", "kind": "expense", "amount": 900, "month": "2027-06"},
            {"text": "Sondertilgung", "kind": "reallocation", "amount": 800, "month": "2026-06", "after": "vd"}, {"text": "Zwischen Konten", "kind": "reallocation", "amount": 5, "month": "2026-06", "after": "kk"},
            {"text": "Zuschuss", "kind": "income", "amount": 6, "month": "2026-06"}]}))
        self.assertEqual(([x["amount"] for x in r["money"]["rates"]], r["money"]["events_now"], [x["amount"] for x in r["money"]["events"]]),
                         ([18000.0], [{"text": "Dach", "amount": 7000.0}, {"text": "Sondertilgung", "amount": 800.0}], [900.0]))

    def test_a_partners_loan(self):
        """What the partnership pays back of a partner's loan is its rate, no withdrawal; its name aside, like any other loan."""
        with unittest.mock.patch.dict(C.ACCOUNTS, {"gd": ("Gesellschafterdarlehen Bernd", "Muster GbR", "liabilities", None, "offline")}):
            txs = self.txs() + [(900, "gd", date(2025, 12, 2), -20000.0, {})]
            for m in range(1, 7):
                txs += [(900 + 2 * m, "kk", date(2026, m, 7), -500.0, {"cat": "Umbuchung", "name": "Bernd", "purpose": "Tilgung"}), (901 + 2 * m, "gd", date(2026, m, 7), 500.0, {"cat": "Umbuchung", "name": "Bernd", "purpose": "Tilgung"})]
            r = self.get(self.app(txs, area(HALVES)))
        self.assertEqual(([p["taken"] for p in r["partners"]], sorted(x["amount"] for x in r["money"]["rates"])), ([0.0, 0.0], [1500.0, 4500.0]))

    def test_a_capital_account(self):
        """A withdrawal booked against the partner's capital account (as an account transfer or without a category): the partner's, no
        loan's rate; a contribution through it named."""
        for cat in ("Umbuchung", ""):
            both = lambda i, d, a, name: [(i, "kk", d, a, {"cat": cat, "name": name, "purpose": "Kapital"}), (i + 1, "kap", d, -a, {"cat": cat, "name": name, "purpose": "Kapital"})]
            r = self.get(self.app(self.txs() + both(300, date(2026, 5, 10), -1000.0, "Bernd") + both(302, date(2026, 5, 12), 5000.0, "Anna"), area(HALVES)))
            self.assertEqual(([p["taken"] for p in r["partners"]], r["unassigned"], r["put_in"], [x["amount"] for x in r["money"]["rates"]], r["money"]["no_rate"]), ([0.0, 1000.0], 0.0, 5000.0, [4500.0], []), cat)

    def test_withdrawals_not_known(self):
        """No report yet, or only the last months read: what was taken out is unknown -- no proposal, and nothing said of last year."""
        more = [(100, "kk", date(2026, 2, 1), -300.0, {"cat": self.OUT, "name": "Bernd"}), (200, "kk", date(2025, 12, 20), 1000.0, {"cat": self.RENT})]
        app = self.app(self.txs() + more, area(HALVES)); app.store.files.clear()
        r = self.get(app); self.assertEqual((r["taken"], r["payout"], r["before"], r["money"]), (None, None, None, None))
        app = self.app(self.txs() + more, area(HALVES), balance={"months_back": 2})
        r = self.get(app); self.assertEqual((r["taken"], r["payout"], r["before"], r["since"]), (None, None, None, "2026-04"))
        self.assertEqual(self.get(self.app(self.txs() + more, area(HALVES), balance={"months_back": 5}))["taken"], 300.0)
        # another private area's account is not yours; a planning that cannot be calculated: by the standard
        a = {"id": "k", "name": "Kinder", "kind": "private", "form": "private", "accounts": ["Kinder"]}
        app = self.app(self.txs() + [(100, "kk", date(2026, 2, 1), -300.0, {"cat": self.OUT, "name": "Haushalt", "iban": "DE31"})], area(HALVES), more_areas=[a])
        self.assertEqual([(x["partner"], x["by"]) for x in self.get(app)["payments"]], [(None, "")])

    def test_what_was_taken(self):
        """Withdrawals from the bookings: by name, to an account of yours, by your choice; one that names the year before counts there;
        a contribution is only named."""
        more = [(100, "kk", date(2026, 2, 1), -300.0, {"cat": self.OUT, "name": "Bernd", "iban": "DE99"}), (101, "kk", date(2026, 3, 1), -200.0, {"cat": self.OUT, "name": "Haushalt", "iban": "DE99"}),
                (102, "kk", date(2026, 4, 1), -400.0, {"cat": self.OUT, "name": "ich selbst", "iban": "DE11"}), (103, "giro", date(2026, 4, 1), 400.0, {"cat": "Umbuchung", "iban": "DE21"}),
                (104, "kk", date(2026, 4, 9), -50.0, {"cat": self.OUT, "name": "Unklar"}), (105, "kk", date(2026, 1, 9), -80.0, {"cat": self.OUT, "name": "Bernd", "purpose": "Entnahme 2025"}),
                (106, "kk", date(2026, 5, 9), 900.0, {"cat": "Eigenkapital\\Einlagen", "name": "Bernd"})]
        r = self.get(self.app(self.txs() + more, area(HALVES)))
        self.assertEqual([(x["id"], x["partner"], x["by"]) for x in r["payments"]], [(100, "Bernd", "name"), (101, None, ""), (102, "Anna", "account"), (104, None, "")])
        self.assertEqual(([p["taken"] for p in r["partners"]], r["unassigned"], r["put_in"]), ([400.0, 300.0], 250.0, 900.0))
        r = self.get(self.app(self.txs() + more, area(HALVES), {"partner_of": {"100": "Bernd", "104": "-"}}))
        self.assertEqual(([(x["partner"], x["by"]) for x in r["payments"]], r["unassigned"]), ([("Bernd", "own"), ("Bernd", "iban"), ("Anna", "account"), (None, "own")], 0.0))
        self.assertEqual([p["taken"] for p in r["partners"]], [400.0, 500.0])
        self.assertEqual([(x["id"], x["partner"]) for x in self.get(self.app(self.txs() + more, area(HALVES)), 2025)["payments"]], [(105, "Bernd")])

    def test_the_year_before(self):
        """Tax of the year before that no withdrawal covers is named: the same money cannot pay both."""
        txs = self.txs() + [(200, "kk", date(2025, 12, 20), 1000.0, {"cat": self.RENT})]
        self.assertEqual(self.get(self.app(txs, area(HALVES)))["before"], 360.0)                                      # (500 x 42 % + 500 x 30 %)
        taken = [(201, "kk", date(2026, 1, 20), -360.0, {"cat": self.OUT, "name": "Anna", "purpose": "Steuer 2025"})]
        self.assertEqual(self.get(self.app(txs + taken, area(HALVES)))["before"], 150.0)                              # (Anna took more than her tax: Bernd's 150)
        self.assertIsNone(self.get(self.app(self.txs(), area(HALVES)))["before"])

    def test_a_corporation_s_profit(self):
        """A GmbH: 9,000 of profit typed in for 2025, 1,000 of it paid out; 4,000 on the account, one rate of 1,500 ahead: 2,500 at
        most -- 80 % yours: 2,000 gross, 1,472.50 net. No profit typed in: unknown, the money all the same; what went to the
        shareholders in the year after is named."""
        a = {"id": "m", "name": "Muster GmbH", "kind": "company", "form": "corporation", "share": 0.8, "accounts": ["Muster GbR"]}
        st = {"distribution": {"m": {"months": 1}}, "profit": {"m": {"2025": {"profit": 9000, "paid": 1000}}}}
        r = self.get(self.app(self.txs(), a, st), 2025)
        c = r["corporation"]
        self.assertEqual((r["partners"], c["profit"], c["paid"], c["open"], c["gross"], c["short"], c["share"]), (None, 9000.0, 1000.0, 8000.0, 2500.0, True, 0.8))
        self.assertEqual([(x["who"], x["gross"], x["tax"], x["surcharge"], x["net"]) for x in c["rows"]], [("you", 2000.0, 500.0, 27.5, 1472.5), ("others", 500.0, 125.0, 6.87, 368.13)])
        r = self.get(self.app(self.txs() + [(100, "kk", date(2026, 2, 1), -300.0, {"cat": self.OUT, "name": "Anna"})], a, st), 2024)
        self.assertEqual((r["corporation"]["profit"], r["corporation"]["gross"], r["corporation"]["rows"], r["money"]["available"], r["since"]), (None, None, [], 2200.0, 0.0))
        self.assertEqual(self.get(self.app(self.txs() + [(100, "kk", date(2026, 2, 1), -300.0, {"cat": self.OUT, "name": "Anna"})], a, st), 2025)["since"], 300.0)
        # 2024's 2,000 left are part of 2025's 9,000: only those are still to pay out; without a later profit, 2024's stand
        st["profit"]["m"]["2024"] = {"profit": 2000}
        got = lambda y: (lambda c: (c["profit"], c["open"], c["gross"], len(c["rows"]), c["later"]))(self.get(self.app(self.txs(), a, st), y)["corporation"])
        self.assertEqual((got(2024), got(2025)), ((2000.0, None, None, 0, 2025), (9000.0, 8000.0, 2500.0, 2, None)))
        st["profit"]["m"]["2025"] = {"paid": 5}
        self.assertEqual(got(2024), (2000.0, 2000.0, 2000.0, 2, None))

    def test_what_is_missing(self):
        """No partners, no result, an area that is none of these, no such area: said, never guessed."""
        self.assertIsNone(service.distribution(self.app(self.txs(), area(HALVES)), "weg", 2026, C.TODAY))
        r = self.get(self.app(self.txs(), dict(area(HALVES), form="nonprofit"))); self.assertEqual((r["partners"], r["corporation"], r["business"]), (None, None, None))
        self.assertIsNone(service.distribution(self.app(self.txs(), area(HALVES)), "p", 2026, C.TODAY)["partners"])
        r = self.get(self.app(self.txs(), area([])))
        self.assertEqual((r["partners"], r["names"], r["payout"]), ([], [], None))
        r = self.get(self.app(self.txs(), area(HALVES)), 2020)
        self.assertEqual((r["partners"], r["names"], r["result"]), ([], ["Anna", "Bernd"], 0))
        app = self.app(self.txs(), area(HALVES)); app.store.files.clear()                                             # (no report yet)
        r = self.get(app)
        self.assertEqual((r["money"], r["payout"], [p["tax"] for p in r["partners"]]), (None, None, [2268.0, 1620.0]))

    @classmethod
    def world(cls, test, rnd):
        """One random world: what a withdrawal was, the money and the sums, counted a second way from the bookings."""
        lst = rnd.choice([HALVES, T3, THREE])
        a = area(lst, *([((date(2026, 1, 1) + timedelta(days=rnd.randrange(0, 160))).isoformat(), HALVES)] if rnd.random() < 0.4 else []))
        txs, i = [(1, "vd", date(2025, 11, 1), -60000.0, {})], 10
        for m in range(1, 7):
            pay = round(rnd.uniform(500, 2500), 2)
            txs += [(i, "kk", date(2026, m, 2), round(rnd.uniform(500, 5000), 2), {"cat": cls.RENT}), (i + 1, "kk", date(2026, m, 5), -pay, {"cat": "Umbuchung", "purpose": "Rate"}),
                    (i + 2, "vd", date(2026, m, 5), pay, {"cat": "Umbuchung", "purpose": "Rate"}), (i + 3, "vd", date(2026, m, 5), -round(rnd.uniform(1, 400), 2), {"purpose": "Zinsen"})]
            i += 10
        who = {}
        for k in range(rnd.randint(0, 5)):
            n = rnd.choice(["Anna", "Bernd", "Clara", "Fremd"])
            who[300 + k] = n
            txs.append((300 + k, "kk", date(2026, rnd.randint(1, 6), 15), -round(rnd.uniform(1, 900), 2), {"cat": cls.OUT, "name": n}))
        months, reserve = rnd.randint(1, 12), round(rnd.choice([0, rnd.uniform(0, 3000)]), 2)
        app = cls.app(txs, a, {"distribution": {"m": {"months": months, "reserve": reserve}}})
        r = service.distribution(app, "m", 2026, C.TODAY)
        m = r["money"]
        test.assertEqual(cents(m["cash"]), sum(cents(x[3]) for x in txs if x[1] == "kk"))
        test.assertEqual(cents(m["available"]), cents(m["cash"]) - cents(reserve) - sum(cents(x["amount"]) for k in ("rates", "events", "vat") for x in m[k]))
        test.assertEqual(sum(cents(p["amount"]) for p in r["partners"]), cents(r["result"]))
        known = {p["name"] for p in r["partners"]}
        want = {n: sum(-cents(x[3]) for x in txs if who.get(x[0]) == n) for n in known}
        test.assertEqual({p["name"]: cents(p["taken"]) for p in r["partners"]}, want)
        test.assertEqual(cents(r["unassigned"]), sum(-cents(x[3]) for x in txs if x[0] in who and who[x[0]] not in known))
        if r["payout"] is not None:
            test.assertEqual(sum(cents(p["payout"]) for p in r["partners"]), cents(r["payout"]))
            test.assertLessEqual(cents(r["payout"]), max(cents(m["available"]), 0))
            for p in r["partners"]:
                test.assertGreaterEqual(cents(p["taken"]) + cents(p["payout"]) + cents(p["gap"]), cents(p["tax"]))
        else:
            test.assertTrue(any(p["tax"] is None for p in r["partners"]))

    @classmethod
    def owed_world(cls, test, rnd):
        """One random world of what is due: a loan with one or two series of payments (a rate; interest every month, the repayment
        every quarter), each due on a day of its own and booked on the next working day, begun lately or long ago, this month's paid
        or not, an extra repayment, the interest charged on any day, sometimes nearly paid off -- and VAT, the same every month, with
        some months paid, beside bills that name it. Counted a second way: from what the world was drawn with."""
        def booked_on(k, d):
            at = date(k // 12, k % 12 + 1, min(d, calendar.monthrange(k // 12, k % 12 + 1)[1]))
            while at.weekday() > 4:
                at += timedelta(days=1)
            return at
        cur = C.TODAY.year * 12 + C.TODAY.month - 1
        txs, i, ahead = [(1, "kk", date(2024, 1, 3), 90000.0, {"cat": "Eigenkapital\\Einlagen"})], 1000, rnd.randint(1, 12)
        rate, zins = round(rnd.uniform(900, 3000), 2), round(rnd.uniform(1, 200), 2)
        wants, begun, paid_, days_, dues_ = {0}, cur, [], [], []
        for amount, step in ([(rate, rnd.choice([1, 1, 3]))] if rnd.random() < 0.6 else [(zins, 1), (rate, rnd.choice([3, 6]))]):
            day, first = rnd.randint(1, 31), cur - step * rnd.randint(3, 8) - rnd.randrange(step)
            due = [(k, booked_on(k, day)) for k in range(first, cur + ahead + 1, step)]
            paid_ += [(d, amount) for _, d in due if d <= C.TODAY]; days_ += [booked_on(k, day) for k in range(first, cur + 2)]
            dues_ += [date(k // 12, k % 12 + 1, min(day, calendar.monthrange(k // 12, k % 12 + 1)[1])) for k in range(first, cur + 2)]
            # (due on the 31st or on the 1st: the few payments so far can be booked on the same days either way -- then either count)
            past = [k for k, d in due if d <= C.TODAY]
            alike = [(o, x) for o in (-1, 0, 1) for x in range(1, 32) if all(booked_on(k + o, x) == d for k, d in due if d <= C.TODAY)]
            open_ = {sum(1 for k in range(past[-1] + o + step, cur + ahead + 1, step)) for o, _ in alike}
            wants = {w + cents(amount) * n for w in wants for n in open_}
            begun = min(begun, first)
        extra = None
        if rnd.random() < 0.6:                                               # (an extra repayment, as high as the rate or much higher; not within a week of a payment: that could be it)
            day_ = date(begun // 12, begun % 12 + 1, 1) + timedelta(days=rnd.randrange((C.TODAY - date(begun // 12, begun % 12 + 1, 1)).days))
            if all(abs((day_ - d).days) > 7 for d in days_):
                extra = (day_, round(rate * rnd.choice([rnd.uniform(0.65, 1.55), rnd.uniform(1.65, 9)]), 2))
                # (as high as the rate to the hundredth and a few days before its day, a Saturday: by design the rate itself -- seed 931963171)
                if abs(extra[1] - rate) <= rate * 0.011 and any(abs((day_ - d).days) <= 7 for d in dues_):
                    extra = None
                else:
                    paid_.append(extra)
        for d, a in paid_:
            txs += [(i, "kk", d, -a, {"cat": "Umbuchung", "purpose": "Rate"}), (i + 1, "vd", d, a, {"cat": "Umbuchung", "purpose": "Rate"})]
            i += 2
        for k in range(begun, cur + 1):
            txs.append((i, "vd", min(date(k // 12, k % 12 + 1, rnd.randint(1, 28)), C.TODAY), -zins, {"purpose": "Zinsen"})); i += 1
        debt = rnd.choice([cents(rate) * 40, rnd.randint(1, cents(rate) * 4)])
        txs.append((i, "vd", date(begun // 12, begun % 12 + 1, 1), -(sum(cents(x[3]) for x in txs if x[1] == "vd") + debt) / 100, {})); i += 1
        wants = {min(w, debt) for w in wants}
        for _ in range(rnd.randint(0, 3)):                                   # (bills that name the VAT: no payment of it)
            txs.append((i, "kk", date(2026, rnd.randint(1, 6), rnd.randint(1, 20)), -round(rnd.uniform(1, 300), 2), {"cat": "Vermietung\\Parkweg\\Reparatur", "name": "Handwerker", "purpose": "Rechnung inkl. 19 % USt"})); i += 1
        months = sorted(rnd.sample(range(1, 6), rnd.randint(0, 5)))          # (the months whose VAT is paid)
        for m in range(1, 7):
            txs.append((i, "kk", date(2026, m, 3), 1190.0, {"cat": cls.RENT})); i += 1
        for m in months:
            txs.append((i, "kk", date(2026, m + 1, rnd.randint(8, 13)), -190.0, {"cat": "Steuern\\Umsatzsteuer", "name": "Finanzamt"})); i += 1
        app = cls.app(txs, area(HALVES), {"distribution": {"m": {"months": ahead}}, "vat": {"m": {"mode": "monthly", "basis": "ist"}},
                                          "vat_rates": {cls.RENT.replace("\\", " / "): "out:19", "Vermietung / Parkweg / Reparatur": "none"}})
        class Day(date):
            @classmethod
            def today(cls):
                return C.TODAY
        with unittest.mock.patch("service.date", Day):
            r = service.distribution(app, "m", 2026, C.TODAY)
        m = r["money"]
        want = sum(cents(x["amount"]) for x in m["rates"])
        test.assertIn(want, wants, (paid_, ahead, debt, m["rates"]))
        if extra and (C.TODAY - extra[0]).days <= 100:                       # (named, not counted)
            test.assertIn({"date": extra[0].isoformat(), "amount": extra[1]}, [o for x in m["rates"] for o in x["once"]], (paid_, m["rates"]))
        # as many months owed as there are without a payment, June's running with them; none twice, none lost
        test.assertEqual(len(m["vat"]) + len(m["vat_unpaid"]), 6 - len(months), (months, m["vat"], m["vat_unpaid"]))
        test.assertTrue(all(x["amount"] == 190.0 for x in m["vat"] + m["vat_unpaid"]), m["vat"])
        test.assertEqual(cents(m["available"]), cents(m["cash"]) - want - 19000 * len(m["vat"]))


if __name__ == "__main__":
    unittest.main()
