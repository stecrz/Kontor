"""What a property is worth by its rent (src/finance/property_worth.py): the net rent of the last full calendar year as agreed in
its leases × the multiple set for it, against its account at the end of that year -- reckoned by hand to the cent; what is not
known is said, never guessed; booked as proposed, its account shows the worth and nothing is proposed any more, and neither the
tax nor any payment moves. Random worlds reckon it a second way (test_data_worlds.check_property_worth). All made up."""
import os
import sys
import unittest
from datetime import date
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
__import__("program")  # the program's parts on the path (src/<area>/), also when run alone
import core                   # noqa: E402
import property_worth         # noqa: E402
import test_cashflow as C     # noqa: E402  (the module: its cases do not run here again)
import test_property_years as Y   # noqa: E402

TODAY = date(2026, 3, 15)


def lease(i="l1", start="2024-08", end="", net=2000.0, **more):
    return dict({"id": i, "tenant": "Mieter " + i, "start": start, "end": end,
                 "rents": [{"from": start, "net": net, "utilities": 250, "heating": 30, "other": 20}], "payers": [{"name": "Mieter " + i}]}, **more)


class Worth(unittest.TestCase):
    """Parkweg, bought for 400.000 in July 2024 (test_property_years.life): its account holds 400.000 at the end of 2025."""
    maxDiff = None

    def setUp(self):
        self.txs = Y.life()

    def of(self, today=TODAY, txs=None, **prop):
        """(the proposal, the ledger, the settings)"""
        cfg = Y.gbr(**dict({"leases": [lease()], "worth_factor": 20}, **prop))
        with mock.patch.dict(C.ACCOUNTS, Y.MORE):
            led = C.make_ledger(txs or self.txs)
        return property_worth.overview(led, cfg, today, {}).get("p1"), led, cfg

    def test_a_years_net_rent_times_the_multiple(self):
        """Net rent alone (no charges, heating, other, VAT), month by month from its stages: 7 × 2.000 + 5 × 2.100,50 = 24.502,50 × 20,5."""
        rents = [{"from": "2024-08", "net": 2000, "utilities": 250}, {"from": "2025-08", "net": 2100.5, "utilities": 300, "reason": "agreement"}]
        got = self.of(leases=[lease(rents=rents, vat="taxable")], worth_factor=20.5)[0]
        self.assertEqual((got["state"], got["year"], got["day"], got["rent"], got["worth"], got["held"], got["diff"]),
                         ("offer", 2025, "2025-12-31", 24502.5, 502301.25, 400000.0, 102301.25))
        self.assertEqual(got["booking"], {"name": "Wertanpassung", "purpose": "Wertanpassung 2025: Jahresnettomiete 24.502,50 € × 20,5 = 502.301,25 €"})
        self.assertEqual((got["account_name"], got["manual"], got["skipped"], got["unclaimed"]), ("Haus Parkweg", True, False, 0))

    def test_several_leases_one_after_the_other(self):
        """One tenant until April, the next from May on, a garage let for three months: each for its own months."""
        got = self.of(leases=[lease(end="2025-04"), lease("l2", "2025-05", net=2200), lease("l3", "2025-02", "2025-04", 50)])[0]
        self.assertEqual([(r["id"], r["months"], r["rent"]) for r in got["leases"]], [("l1", 4, 8000.0), ("l2", 8, 17600.0), ("l3", 3, 150.0)])
        self.assertEqual((got["rent"], got["diff"]), (25750.0, 115000.0))

    def test_what_is_not_known_is_said(self):
        why = lambda **kw: (lambda g: (g["state"], g.get("why"), g.get("missing"), "worth" in g))(self.of(**kw)[0])
        self.assertEqual(why(leases=[]), ("unknown", "leases", None, False))
        self.assertEqual(why(leases=[lease(net=0)]), ("unknown", "leases", None, False))
        self.assertEqual(why(leases=[lease(start="2026-01")]), ("unknown", "leases", None, False))
        self.assertEqual(why(leases=[lease(start="2025-03")]), ("unknown", "months", ["2025-01", "2025-02"], False))
        self.assertEqual(why(leases=[lease(end="2025-10"), lease("l2", "2025-12")]), ("unknown", "months", ["2025-11"], False))
        self.assertEqual(why(leases=[lease(), {"tenant": "Kaputt"}]), ("unknown", "unread", None, False))
        for gone in ("", "Gibt es nicht", None):
            self.assertEqual(why(property_account=gone), ("unknown", "account", None, False))
        self.assertEqual(why(accounts=["Gibt es nicht"]), ("unknown", "account", None, False))
        # bought in 2024: at the end of 2023 its account held nothing, whoever rented it then
        self.assertEqual(why(today=date(2024, 12, 31), leases=[lease(start="2020-01")]), ("unknown", "before", None, False))

    def test_no_multiple_no_proposal(self):
        for off in (None, "", 0, -3, "20", True, float("nan"), float("inf"), 100.01):
            self.assertIsNone(self.of(worth_factor=off)[0], off)
            self.assertNotIn("worth_factor", core.merged_config(Y.gbr(worth_factor=off))["real_estate"][0])
        for on in (0.5, 20, 100):
            self.assertEqual(core.merged_config(Y.gbr(worth_factor=on, worth_skipped=2025))["real_estate"][0]["worth_factor"], on)
        self.assertNotIn("worth_skipped", core.merged_config(Y.gbr(worth_skipped="2025"))["real_estate"][0])
        self.assertEqual(property_worth.overview(None, {"real_estate": "x"}, TODAY), {})

    def test_sold_or_left_as_it_is(self):
        got, led, cfg = self.of(worth_skipped=2025)
        self.assertEqual((got["state"], got["skipped"]), ("offer", True))
        self.assertFalse(self.of(worth_skipped=2024)[0]["skipped"])          # (the year before: proposed again)
        self.assertEqual(property_worth.overview(led, cfg, TODAY, {}, lambda pid: "2026-02"), {})

    def test_its_further_accounts_hold_part_of_it(self):
        """Land in an account of its own: together they held 400.000 + 50.000; what is missing is booked in the property's own."""
        txs = self.txs + [(900, "hlh", date(2025, 2, 1), 50000.0, {})]
        got = self.of(txs=txs, accounts=["Haus Lindenhof", "Haus Parkweg"])[0]
        self.assertEqual((got["held"], got["diff"], got["account_name"]), (450000.0, 30000.0, "Haus Parkweg"))

    def test_rent_no_lease_claims_is_said(self):
        rows = lambda *days: [{"first": a, "last": b} for a, b in days]
        cfg = Y.gbr(leases=[lease()], worth_factor=20)
        led = self.of()[1]
        n = lambda r: property_worth.proposal(led, cfg, cfg["real_estate"][0], TODAY, r)["unclaimed"]
        self.assertEqual(n(rows(("2025-02-01", "2025-06-01"), ("2025-12-30", "2026-02-01"), ("2026-01-02", "2026-03-01"))), 2)

    def test_booked_as_proposed(self):
        """Once booked: its account shows the worth, nothing more is proposed; what came after the year's end stays on top; the tax,
        the register and every payment are what they were -- only the change in value grew by it."""
        later = self.txs + [(901, "hpk", date(2026, 2, 1), 12000.0, {"cat": "Umbuchung"})]
        got, led, cfg = self.of(txs=later)
        self.assertEqual((got["held"], got["diff"]), (400000.0, 80000.0))
        booked = later + [(902, "hpk", date(2025, 12, 31), got["diff"], dict(got["booking"]))]
        again, led2, _ = self.of(txs=booked)
        self.assertEqual((again["state"], again["held"], again["diff"]), ("fits", 480000.0, 0.0))
        self.assertEqual(led2.balance_at(got["account"], TODAY), 492000.0)
        with mock.patch.dict(C.ACCOUNTS, Y.MORE):
            (was,), (now,) = C.years_of(later, cfg), C.years_of(booked, cfg)
        self.assertEqual((now.obj, now.tax), (was.obj, was.tax))
        worth = lambda x: {r["key"]: r["a"] for r in x.acc["rows"]}
        self.assertEqual({k: v for k, v in worth(now).items() if k not in ("value", "equity", "roe")}, {k: v for k, v in worth(was).items() if k not in ("value", "equity", "roe")})
        self.assertEqual(({y: now_ - worth(was)["value"][y] for y, now_ in worth(now)["value"].items()}), {"2024": 0.0, "2025": 80000.0, "2026": 80000.0})
        self.assertEqual(now.inv["result"] - was.inv["result"], 80000.0)


if __name__ == "__main__":
    unittest.main()
