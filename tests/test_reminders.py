"""What Kontor points out by itself under "Offen" (reminders.py): VAT returns due, fixed rates that end, each with its switch.
(The plan's bank balance below zero: test_cashflow.test_random_plans_add_up; random worlds through the service:
test_data_worlds.check_reminders; the page: test_e2e.test_hints_of_the_overview.)"""
import os
import sys
import unittest
from datetime import date

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
__import__("program")  # the program's parts on the path (src/<area>/), also when run alone
import core            # noqa: E402
import realestate      # noqa: E402
import reminders as R  # noqa: E402
import vat             # noqa: E402

MARK = {"at": "2026-05-10", "kz": {}}


def periods(*what):
    return [{"key": k, "due": "2026-12-10", "state": s} for k, s in what]


class VatDue(unittest.TestCase):
    def keys(self, ps, filed):
        return {k: [p["key"] for p in v] for k, v in R.vat_due(ps, filed).items() if v}

    def test_who_never_marks_one_filed_is_told_of_the_running_one_only(self):
        """The tax adviser files them: a year's worth of "overdue" would be noise -- the one due now is said all the same."""
        ps = periods(("2026-09", "overdue"), ("2026-10", "overdue"), ("2026-11", "open"), ("2026-12", "running"))
        for filed in (None, {}, [], {"2026-09": None}, {"x": MARK}, {"2026-13": MARK}):
            self.assertEqual(self.keys(ps, filed), {"open": ["2026-11"]}, filed)

    def test_overdue_from_the_first_one_filed_on(self):
        ps = periods(("2026-07", "overdue"), ("2026-08", "filed"), ("2026-09", "overdue"), ("2026-10", "changed"), ("2026-11", "open"))
        self.assertEqual(self.keys(ps, {"2026-08": MARK, "2026-10": MARK}), {"overdue": ["2026-09"], "changed": ["2026-10"], "open": ["2026-11"]})
        self.assertEqual(R.vat_due(ps, {"2026-08": MARK})["overdue"], [{"key": "2026-09", "due": "2026-12-10"}])

    def test_monthly_now_quarterly_before(self):
        """What a return of the other kind covers is filed; the months after it are due."""
        ps = periods(("2026-06", "overdue"), ("2026-07", "overdue"), ("2026-08", "overdue"), ("2026-09", "overdue"), ("2026-10", "overdue"))
        self.assertEqual(self.keys(ps, {"2026-Q3": MARK}), {"overdue": ["2026-10"]})
        self.assertEqual(self.keys(periods(("2026-Q2", "overdue"), ("2026-Q3", "overdue"), ("2026-Q4", "open")), {"2026-04": MARK, "2026-05": MARK, "2026-06": MARK}),
                         {"overdue": ["2026-Q3"], "open": ["2026-Q4"]})

    def test_with_the_returns_of_two_years(self):
        """Over vat.build_vat: in January the last year's December is due, with the extension November and December."""
        from model import Tx
        rows = [(Tx(id=1, account_uuid="a", booking_date=date(2025, 11, 3), value_date=date(2025, 11, 3), amount=1190.0, currency="EUR", name="Mieter", purpose="Miete"), "cat", "Miete")]
        for extension, want in ((False, ["2025-12"]), (True, ["2025-11", "2025-12"])):
            sett = {"mode": "monthly", "basis": "soll", "extension": extension}
            ps = [p for y in (2025, 2026) for p in vat.build_vat(rows, y, sett, {"Miete": "out:19"}, {}, {}, date(2026, 1, 9))["periods"]]
            self.assertEqual(self.keys(ps, {}), {"open": want}, extension)


class FixedRates(unittest.TestCase):
    TODAY = date(2026, 12, 25)

    def prop(self, *loans, sale=None, **more):
        inputs = {"transfer_date": "2020-01-01", "purchase_price": 300000, "loans": [dict({"name": "Darlehen %d" % i, "amount": 100000, "interest_percent": 2.0, "kind": "annuity",
                                                                                "initial_repayment_percent": 2.0}, **l) for i, l in enumerate(loans, 1)]}
        if sale:
            inputs["sale"] = {"year": sale}
        return dict({"id": "o1", "name": "Lindenhof 1", "calcs": [{"id": "k1", "active": True, "inputs": inputs}]}, **more)

    def due(self, *props):
        return [(x["loan"], x["until"]) for x in R.fixed_rates(list(props), core.immo_active, lambda im, e: realestate.berechne(e, self.TODAY), self.TODAY)]

    def test_within_twelve_months(self):
        im = self.prop({"fixed_rate_until": "2026-11-30"}, {"fixed_rate_until": "2026-12-31"}, {"fixed_rate_until": "2027-12"}, {"fixed_rate_until": "2028-01-31"}, {},
                       {"fixed_rate_until": "bald"}, {"fixed_rate_until": "2027-06-30"})
        self.assertEqual(self.due(im), [("Darlehen 2", "2026-12"), ("Darlehen 7", "2027-06"), ("Darlehen 3", "2027-12")])

    def test_paid_off_or_sold_by_then_needs_none(self):
        self.assertEqual(self.due(self.prop({"fixed_rate_until": "2027-06-30", "annuity_month": 1500, "initial_repayment_percent": None})), [])         # (paid off within seven years)
        self.assertEqual(self.due(self.prop({"fixed_rate_until": "2027-06-30"}, sale=2027)), [])
        self.assertEqual(self.due(self.prop({"fixed_rate_until": "2027-06-30"}, sale=2025)), [])
        self.assertEqual(self.due(self.prop({"fixed_rate_until": "2027-06-30"}, sale=2028)), [("Darlehen 1", "2027-06")])

    def test_only_the_active_calculation(self):
        im = self.prop({"fixed_rate_until": "2027-06-30"})
        im["calcs"].insert(0, {"id": "k0", "active": False, "inputs": self.prop({"fixed_rate_until": "2027-03-31"})["calcs"][0]["inputs"]})
        self.assertEqual(self.due(im), [("Darlehen 1", "2027-06")])

    def test_what_cannot_be_calculated_says_its_date_all_the_same(self):
        im = self.prop({"fixed_rate_until": "2027-06-30", "interest_percent": "viel"})
        self.assertEqual(self.due(im), [("Darlehen 1", "2027-06")])
        for odd in (None, 5, "x", [None, 3, {}, {"calcs": []}, {"calcs": [{"active": True}]}, {"calcs": [{"active": True, "inputs": {"loans": [None, 7]}}]}]):
            self.assertEqual(R.fixed_rates(odd, core.immo_active, lambda im, e: {}, self.TODAY), [], odd)


class Switches(unittest.TestCase):
    def test_on_unless_switched_off(self):
        for cfg in ({}, {"reminders": None}, {"reminders": {}}, {"reminders": {"vat": True}}, core.DEFAULT_CONFIG):
            self.assertTrue(all(R.on(cfg, k) for k in R.KINDS), cfg)
        self.assertFalse(R.on({"reminders": {"vat": False}}, "vat"))
        self.assertEqual(set(core.DEFAULT_CONFIG["reminders"]), set(R.KINDS))
        self.assertTrue(core.merged_config({"reminders": {"cash": "nein"}})["reminders"]["cash"])          # (of the wrong kind: as delivered)
        self.assertFalse(core.merged_config({"reminders": {"cash": False}})["reminders"]["cash"])


if __name__ == "__main__":
    unittest.main()
