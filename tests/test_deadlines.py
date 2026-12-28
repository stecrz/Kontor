"""Fristen & Termine (deadlines.py): the date of each source -- weekends, holidays, the turn of the year, 29 February --, what
is overdue, what is ticked off, your own dates; the service's request (reading, saving, ticking) and what it keeps to itself; the
calendar file (calendar_file.py) by RFC 5545.
(Random worlds through the service: test_data_worlds.check_deadlines; the page: test_e2e.test_deadlines_page.)"""
import copy
import os
import random
import re
import sys
import unittest
from datetime import date, datetime, timedelta

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
__import__("program")  # the program's parts on the path (src/<area>/), also when run alone
import calendar_file as C  # noqa: E402
import core                # noqa: E402
import deadlines as D      # noqa: E402
import leases              # noqa: E402
import realestate          # noqa: E402
import reminders           # noqa: E402
import report              # noqa: E402
import service_charges     # noqa: E402
import vat                 # noqa: E402
from model import Tx, fmt_eur  # noqa: E402

GMBH = {"id": "a1", "name": "Muster GmbH", "form": "corporation"}
FILED = {"2024-01": {"at": "2024-02-10", "kz": {}}}


def brief(items, *fields):
    return [tuple(x[f] for f in fields or ("kind", "date")) for x in items]


class Days(unittest.TestCase):
    def test_tax_returns_by_the_law(self):
        """§ 149 Abs. 2, 3 AO with § 108 Abs. 3 AO: a Sunday, a Saturday, a leap year, and a day that is none of these."""
        for year, by, want in ((2025, "self", date(2026, 7, 31)), (2026, "self", date(2027, 8, 2)), (2027, "self", date(2028, 7, 31)),
                               (2025, "advisor", date(2027, 3, 1)), (2026, "advisor", date(2028, 2, 29)), (2027, "advisor", date(2029, 2, 28)),
                               (2030, "advisor", date(2032, 3, 1))):          # (29.2.2032 is a Sunday)
            self.assertEqual(D.return_day(year, by), want, (year, by))

    def test_next_working_day(self):
        for d, want in ((date(2026, 12, 25), date(2026, 12, 28)), (date(2027, 1, 1), date(2027, 1, 4)), (date(2026, 4, 3), date(2026, 4, 7)),
                        (date(2026, 6, 10), date(2026, 6, 10)), (date(2027, 5, 17), date(2027, 5, 18)), (date(2026, 10, 3), date(2026, 10, 5))):
            self.assertEqual(vat.working_day(d), want)

    def test_the_lists_last_day(self):
        self.assertEqual(D.until(date(2026, 12, 25)), date(2027, 12, 31))
        self.assertEqual(D.until(date(2027, 2, 28)), date(2028, 2, 29))
        self.assertEqual(D.until(date(2028, 2, 29)), date(2029, 2, 28))

    def test_yearly_on_29_february(self):
        self.assertEqual([D.yearly(date(2024, 2, 29), y).isoformat() for y in (2026, 2028)], ["2026-02-28", "2028-02-29"])


def returns(today, mode="monthly", extension=False, filed=None, rows=None):
    """What vat.build_vat makes of three years for one area with a rent of 1190 € a month since January 2024."""
    sett = {"mode": mode, "basis": "soll", "extension": extension}
    if rows is None:
        rows = [Tx(id=y * 100 + m, account_uuid="a", booking_date=date(y, m, 3), value_date=date(y, m, 3), amount=1190.0, currency="EUR", name="Mieter", purpose="")
                for y in range(2024, today.year + 1) for m in range(1, 13) if date(y, m, 3) <= today]
    rows = [r if isinstance(r, tuple) else (r, "cat", "Miete") for r in rows]
    return {y: vat.build_vat(rows, y, sett, {"Miete": "out:19", "Voraus": "in:svz"}, {}, filed or {}, today) for y in (today.year - 1, today.year, today.year + 1)}


class Vat(unittest.TestCase):
    def dates(self, today, **k):
        return D.gather(D.vat(GMBH, returns(today, **k), k.get("filed"), today, True), {}, today)

    def test_over_the_turn_of_the_year(self):
        """On 25.12.2026: December is due on Monday 11.01.2027 (the 10th is a Sunday), then month by month to November 2027."""
        got = self.dates(date(2026, 12, 25))
        self.assertEqual([x["date"] for x in got], ["2027-01-11", "2027-02-10", "2027-03-10", "2027-04-12", "2027-05-10", "2027-06-10", "2027-07-12",
                                                    "2027-08-10", "2027-09-10", "2027-10-11", "2027-11-10", "2027-12-10"])
        self.assertEqual(got[0]["key"], "vat:a1:2026-12")
        self.assertEqual({(x["amount"], x["now"], x["overdue"], x["tick"]) for x in got}, {(None, False, False, False)})

    def test_the_one_due_now_with_its_payment(self):
        x = self.dates(date(2026, 12, 5))[0]
        self.assertEqual((x["key"], x["date"], x["amount"], x["now"], x["overdue"]), ("vat:a1:2026-11", "2026-12-10", -190.0, True, False))

    def test_a_refund_comes_in(self):
        today = date(2026, 12, 5)
        rows = [Tx(id=1, account_uuid="a", booking_date=date(2026, 11, 3), value_date=date(2026, 11, 3), amount=-1190.0, currency="EUR", name="Bau", purpose="")]
        years = {y: vat.build_vat([(rows[0], "cat", "Bau")], y, {"mode": "monthly", "basis": "soll", "extension": False}, {"Bau": "in:19"}, {}, {}, today) for y in (2025, 2026, 2027)}
        x = D.vat(GMBH, years, {}, today, True)[0]
        self.assertEqual((x["key"], x["amount"]), ("vat:a1:2026-11", 190.0))

    def test_with_the_extension_a_month_later(self):
        got = self.dates(date(2026, 12, 25), extension=True)
        self.assertEqual((got[0]["key"], got[0]["date"]), ("vat:a1:2026-11", "2027-01-11"))
        self.assertEqual((got[1]["key"], got[1]["date"]), ("vat:a1:2026-12", "2027-02-10"))

    def test_quarterly(self):
        got = self.dates(date(2026, 12, 25), mode="quarterly")
        self.assertEqual(brief(got, "key", "date"), [("vat:a1:2026-Q4", "2027-01-11"), ("vat:a1:2027-Q1", "2027-04-12"), ("vat:a1:2027-Q2", "2027-07-12"), ("vat:a1:2027-Q3", "2027-10-11")])
        self.assertIn("4. Quartal 2026", got[0]["title"])

    def test_overdue_as_under_offen(self):
        """Never one marked filed: nothing is called overdue; from the first one marked on: what is missing since."""
        today = date(2026, 12, 25)
        self.assertFalse(any(x["overdue"] for x in self.dates(today)))
        kz = {"2026-09": {"at": "2026-10-09", "kz": returns(today)[2026]["periods"][8]["kz"]}}
        got = [x["key"] for x in self.dates(today, filed=kz) if x["overdue"]]
        self.assertEqual(got, ["vat:a1:2026-10", "vat:a1:2026-11"])

    def test_the_hint_switched_off_stays_in_the_list(self):
        today = date(2026, 12, 5)
        self.assertFalse(D.vat(GMBH, returns(today), {}, today, False)[0]["now"])


class SpecialPrepayment(unittest.TestCase):
    def dates(self, today, filed=None, **k):
        return D.gather(D.special_prepayment(GMBH, returns(today, filed=filed, **dict({"extension": True}, **k)), filed, today), {}, today)

    def test_by_the_tenth_of_february(self):
        """1/11 of the year before's twelve payments of 190 €; known only once that year is over."""
        x, = self.dates(date(2026, 12, 25))
        self.assertEqual((x["key"], x["date"], x["amount"], x["tick"]), ("svz:a1:2027", "2027-02-10", None, True))
        x, = self.dates(date(2027, 1, 5))
        self.assertEqual((x["date"], x["amount"]), ("2027-02-10", -207.27))
        x, *_ = self.dates(date(2029, 1, 5))
        self.assertEqual(x["date"], "2029-02-12")          # (the 10th is a Saturday)

    def test_a_year_begun_later_is_not_reckoned(self):
        """Who began within the year: § 47 Abs. 2 UStDV scales -- the amount stays open."""
        rows = [Tx(id=1, account_uuid="a", booking_date=date(2026, 6, 3), value_date=date(2026, 6, 3), amount=1190.0, currency="EUR", name="Mieter", purpose="")]
        x, = self.dates(date(2027, 1, 5), rows=rows)
        self.assertIsNone(x["amount"])

    def test_only_monthly_with_the_extension(self):
        self.assertEqual(self.dates(date(2027, 1, 5), extension=False), [])
        self.assertEqual(self.dates(date(2027, 1, 5), mode="quarterly"), [])

    def test_done_once_paid_and_overdue_only_for_who_marks(self):
        today = date(2027, 3, 1)
        self.assertEqual([x["key"] for x in self.dates(today)], ["svz:a1:2028"])
        self.assertEqual([(x["key"], x["overdue"]) for x in self.dates(today, filed=FILED)], [("svz:a1:2027", True), ("svz:a1:2028", False)])
        base = [(Tx(id=y * 100 + m, account_uuid="a", booking_date=date(y, m, 3), value_date=date(y, m, 3), amount=1190.0, currency="EUR", name="Mieter", purpose=""), "cat", "Miete")
                for y, m in [(2026, m) for m in range(1, 13)] + [(2027, 1), (2027, 2)]]
        paid = (Tx(id=1, account_uuid="a", booking_date=date(2027, 2, 9), value_date=date(2027, 2, 9), amount=-207.27, currency="EUR", name="Finanzamt", purpose="Sondervorauszahlung 2027"), "cat", "Voraus")
        self.assertEqual([x["key"] for x in self.dates(today, filed=FILED, rows=base + [paid])], ["svz:a1:2028"])
        begun = {"2027-01": {"on": "2027-02-20", "kz": {"83": 100.0}}}          # (the first return marked is of this year: what was due before is not called missed)
        self.assertEqual([x["key"] for x in self.dates(today, filed=begun)], ["svz:a1:2028"])


class TaxReturns(unittest.TestCase):
    TODAY = date(2026, 12, 25)

    def of(self, by, since="2026-01-01", form="corporation", files_vat=False, today=TODAY):
        return D.gather(D.tax_returns(dict(GMBH, form=form), {"by": by, "since": since}, files_vat, today), {}, today)

    def test_with_and_without_an_adviser(self):
        self.assertEqual(brief(self.of("self"), "key", "date", "overdue"), [("returns:a1:2025", "2026-07-31", True), ("returns:a1:2026", "2027-08-02", False)])
        self.assertEqual(brief(self.of("advisor"), "key", "date", "overdue"), [("returns:a1:2025", "2027-03-01", False)])
        self.assertEqual(brief(self.of("advisor", today=date(2027, 6, 1)), "key", "date"), [("returns:a1:2025", "2027-03-01"), ("returns:a1:2026", "2028-02-29")])

    def test_what_was_due_before_you_chose_is_not_called_missing(self):
        self.assertEqual(brief(self.of("self", since="2026-12-25"), "key"), [("returns:a1:2026",)])
        self.assertEqual(brief(self.of("self", since=""), "key"), [("returns:a1:2026",)])

    def test_nothing_without_your_choice(self):
        for c in (None, {}, {"by": "none"}, {"by": "x"}, "self", 5):
            self.assertEqual(D.tax_returns(GMBH, c, True, self.TODAY), [], c)

    def test_years_before_2025_had_other_days(self):
        self.assertEqual(self.of("self", today=date(2025, 6, 1), since="2020-01-01"), [])          # (2024: 31.7.2025 by the law, but not reckoned)

    def test_which_returns(self):
        for form, files_vat, want in (("private", False, "Einkommensteuer"), ("asset_partnership", True, "Feststellungserklärung, Umsatzsteuer"),
                                      ("corporation", False, "Körperschaftsteuer, Gewerbesteuer"), ("", False, ""), ("", True, "Umsatzsteuer")):
            self.assertEqual(self.of("self", form=form, files_vat=files_vat)[0]["detail"], want)
        self.assertEqual(self.of("advisor")[0]["detail"], "Körperschaftsteuer, Gewerbesteuer · mit Steuerberater")


class Loans(unittest.TestCase):
    TODAY = date(2026, 12, 25)

    def dates(self, today=TODAY, sale=None, **loan):
        inputs = {"transfer_date": "2020-01-01", "purchase_price": 300000, "loans": [dict({"name": "Bank", "amount": 100000, "interest_percent": 2.0, "kind": "annuity",
                                                                                          "initial_repayment_percent": 2.0}, **loan)]}
        if sale:
            inputs["sale"] = {"year": sale}
        im = {"id": "o1", "name": "Lindenhof 1", "area": "a1", "calcs": [{"id": "k1", "active": True, "inputs": inputs}]}
        self.res = realestate.berechne(inputs, today)
        rates = reminders.fixed_rates([im], core.immo_active, lambda i, x: self.res, today)
        return D.gather(D.fixed_rates(rates, {"o1": "a1"}, True) + D.loans(im, inputs, self.res, today, rates), {}, today)

    def left(self, month):
        return next(m for m in self.res["months"] if m["month"] == month)["loans"]["Bank"]["balance_amount"]

    def test_the_fixed_rate_with_the_debt_left(self):
        x, = self.dates(fixed_rate_until="2027-06")
        self.assertEqual((x["key"], x["date"], x["month_only"], x["amount"], x["now"], x["tick"], x["area"]), ("rate:o1:Bank:2027-06", "2027-06-30", True, self.left("2027-06"), True, True, "a1"))
        self.assertLess(x["amount"], -80000)
        self.assertEqual(self.dates(fixed_rate_until="2028-01"), [])
        self.assertEqual(self.dates(fixed_rate_until="2028-02", today=date(2027, 2, 28))[0]["date"], "2028-02-29")

    def test_falling_due(self):
        x, = self.dates(maturity="2027-03", maturity_kind="open")
        self.assertEqual((x["key"], x["date"], x["amount"]), ("loan_end:o1:Bank:2027-03", "2027-03-31", self.left("2027-03")))
        x, = self.dates(maturity="2027-03", maturity_kind="payback")          # (paid back that month: what is paid, not the zero left)
        self.assertEqual((x["kind"], self.left("2027-03")), ("loan_end", 0.0))
        self.assertAlmostEqual(-x["amount"], -self.left("2027-02"), delta=400)
        self.assertEqual(brief(self.dates(maturity="2027-06", fixed_rate_until="2027-06"), "kind"), [("rate",)])          # (the same month: one line)
        x, = self.dates(maturity="2027-06", fixed_rate_until="2027-06", maturity_kind="payback")          # (paid back then: no follow-up to find, but the money to pay)
        self.assertEqual((x["kind"], x["amount"] < -80000), ("loan_end", True))
        x, = self.dates(maturity="2027-06", fixed_rate_until="2027-06", maturity_kind="open", sale=2027)          # (sold later that year: paid by then all the same)
        self.assertEqual((x["kind"], x["amount"]), ("loan_end", self.left("2027-06")))

    def test_planned_special_repayments_as_the_calculation_makes_them(self):
        got = self.dates(special_repayments=[{"date": "2027-02-01", "amount": 5000}, {"date": "2027-02-01", "amount": 1000}, {"date": "2026-11-01", "amount": 700}, {"date": "2028-02-01", "amount": 5}])
        self.assertEqual(brief(got, "key", "date", "amount"), [("extra:o1:Bank:2027-02", "2027-02-28", -6000.0)])
        got = self.dates(special_repayments=[{"date": "2027-02-01", "amount": 6000}], special_repayment_max_pa=5000)
        self.assertEqual(brief(got, "kind", "amount"), [("limit", 5000.0), ("extra", -5000.0)])          # (cut to the contract's limit)

    def test_the_yearly_right_until_the_end_of_the_year(self):
        x, = self.dates(special_repayment_max_pa=5000, special_repayments=[{"date": "2026-03-01", "amount": 2000}])
        self.assertEqual((x["key"], x["date"], x["amount"], x["month_only"]), ("limit:o1:Bank:2026", "2026-12-31", 3000.0, False))          # (a right, no payment: without a minus)
        self.assertEqual(self.dates(special_repayment_max_pa=5000, special_repayments=[{"date": "2026-03-01", "amount": 5000}]), [])
        self.assertEqual(self.dates(special_repayment_max_pa=None), [])          # (no limit known: nothing said)

    def test_sold_or_paid_off(self):
        self.assertEqual(self.dates(sale=2026, maturity="2027-06", fixed_rate_until="2027-06", special_repayments=[{"date": "2027-02-01", "amount": 5000}]), [])
        self.assertEqual(self.dates(annuity_month=3000, initial_repayment_percent=None, maturity="2027-06", special_repayment_max_pa=5000), [])


def lease(**more):
    return dict({"id": "l1", "tenant": "Muster Laden GmbH", "start": "2024-01", "units": [{"name": "Laden", "kind": "commercial", "area_sqm": 80}],
                 "rents": [{"from": "2024-01", "net": 1000, "reason": "start"}], "vat": "taxable"}, **more)


class Tenancies(unittest.TestCase):
    TODAY = date(2026, 12, 25)
    SERIES = {"2024-01": 117.6, "2026-10": 124.0}

    def dates(self, *ls, told=None, due=None, today=TODAY, series=SERIES):
        items, self.bad = D.tenancies({"id": "o1", "name": "Lindenhof 1", "area": "a1", "leases": list(ls)}, series, told or {}, due or {}, today)
        return D.gather(items, {}, today)

    def index(self, effective="notice_second", **more):
        return lease(adjust={"kind": "index", "index": {"base_month": "2024-01", "threshold_percent": 5, "effective": effective, "min_months": 12}}, **more)

    def test_the_index_and_the_last_day_the_letter_may_arrive(self):
        """§ 557b Abs. 3 BGB: with the tenant in December, owed from February; the lease saying "from the next month": January."""
        x, = self.dates(self.index())
        self.assertEqual((x["key"], x["date"], x["now"], x["per_month"], x["overdue"]), ("index:o1:l1:2027-02", "2026-12-31", True, True, False))
        self.assertEqual(x["amount"], round(leases.index_net(1000, 117.6, 124.0, 100) - 1000, 2))
        self.assertEqual(self.dates(self.index("notice_next"))[0]["key"], "index:o1:l1:2027-01")
        x, = self.dates(self.index("auto"))          # (by itself from the month after the index's: in force, still to be entered)
        self.assertEqual((x["key"], x["date"], x["overdue"]), ("index:o1:l1:2026-11", "2026-11-01", True))

    def test_not_before_a_year_unchanged(self):
        """The net rent last changed in June 2026: raised from June 2027 at the earliest -- the letter there by the end of April. A
        changed advance alone is no change of the rent (§ 557b Abs. 2 with § 560 BGB): it does not hold a rise back for a year."""
        x, = self.dates(self.index(rents=[{"from": "2024-01", "net": 990, "reason": "start"}, {"from": "2026-06", "net": 1000, "reason": "index", "index_month": "2024-01", "index_value": 117.6}]))
        self.assertEqual((x["key"], x["date"]), ("index:o1:l1:2027-06", "2027-04-30"))
        x, = self.dates(self.index(rents=[{"from": "2024-01", "net": 1000, "reason": "start"}, {"from": "2026-06", "net": 1000, "utilities": 5, "reason": "utilities"}]))
        self.assertEqual((x["key"], x["date"]), ("index:o1:l1:2027-02", "2026-12-31"))

    def test_below_the_threshold_nothing(self):
        self.assertEqual(self.dates(self.index(), series={"2024-01": 117.6, "2026-10": 118.0}), [])
        self.assertEqual(self.dates(self.index(), series={}), [])

    def test_a_rent_set_and_still_to_be_told(self):
        rents = [{"from": "2024-01", "net": 1000, "reason": "start"}, {"from": "2027-03", "net": 1054.42, "reason": "index", "index_month": "2026-10", "index_value": 124.0}]
        got = self.dates(self.index(rents=rents))
        self.assertEqual(brief(got, "key", "date", "amount", "overdue"), [("index:o1:l1:2027-03:tell", "2027-01-31", 54.42, False), ("rent:o1:l1:2027-03", "2027-03-01", 54.42, False)])
        self.assertEqual(brief(self.dates(self.index(rents=rents), told={("o1", "l1"): [("2027-03", 1054.42)]}), "kind"), [("rent",)])
        got = self.dates(self.index(rents=rents), today=date(2027, 2, 3))
        self.assertEqual((got[0]["key"], got[0]["overdue"]), ("index:o1:l1:2027-03:tell", True))
        self.assertIn("April 2027", got[0]["detail"])

    def test_steps_and_percent(self):
        steps = lease(adjust={"kind": "steps", "steps": [{"from": "2026-12", "net": 1050}, {"from": "2027-02", "net": 1100}, {"from": "2027-12", "net": 1200}, {"from": "2028-01", "net": 1300}]})
        got = self.dates(steps)
        self.assertEqual(brief(got, "key", "date", "amount", "overdue", "now"), [("rent:o1:l1:2026-12", "2026-12-01", 50.0, True, True), ("rent:o1:l1:2027-02", "2027-02-01", 50.0, False, True),
                                                                               ("rent:o1:l1:2027-12", "2027-12-01", 100.0, False, False)])
        steps["rents"].append({"from": "2027-02", "net": 1100, "reason": "step"})          # (entered: the step before it is past asking)
        self.assertEqual(brief(self.dates(steps), "key", "amount", "now"), [("rent:o1:l1:2027-02", 100.0, False), ("rent:o1:l1:2027-12", 100.0, False)])
        got = self.dates(lease(adjust={"kind": "percent", "percent": 3, "every_months": 12}, rents=[{"from": "2024-01", "net": 1000, "reason": "start"}, {"from": "2026-05", "net": 1100, "reason": "agreement"}]))
        self.assertEqual(brief(got, "key", "amount"), [("rent:o1:l1:2027-05", 33.0)])
        got = self.dates(lease(adjust={"kind": "percent", "percent": 10, "every_months": 6}, start="2026-10", rents=[{"from": "2026-10", "net": 1000, "reason": "start"}]))
        self.assertEqual(brief(got, "key", "amount", "overdue"), [("rent:o1:l1:2027-04", 100.0, False), ("rent:o1:l1:2027-10", 110.0, False)])          # (each on top of the one before)
        got = self.dates(lease(adjust={"kind": "percent", "percent": 10, "every_months": 6}, start="2025-06", rents=[{"from": "2025-06", "net": 1000, "reason": "start"}]))
        self.assertEqual(brief(got, "key", "overdue"), [("rent:o1:l1:2025-12", True), ("rent:o1:l1:2027-06", False), ("rent:o1:l1:2027-12", False)])          # (of those begun: the next to enter)

    def test_the_end_and_what_comes_after_it(self):
        got = self.dates(lease(end="2027-02", adjust={"kind": "steps", "steps": [{"from": "2027-06", "net": 1100}]}))
        self.assertEqual(brief(got, "key", "date", "tick"), [("lease_end:o1:l1:2027-02", "2027-02-28", True)])
        self.assertEqual(self.dates(lease(end="2028-02"), today=date(2027, 2, 1))[0]["date"], "2028-02-29")
        self.assertEqual(self.dates(lease(end="2026-11")), [])
        self.assertEqual(self.dates(lease(end="2028-01")), [])

    def test_the_invoice_to_replace(self):
        for m, want in (("2027-02", ("2027-02-01", False, False)), ("2026-12", ("2026-12-31", True, False)), ("2026-11", ("2026-11-01", False, True)), (None, None)):
            got = self.dates(lease(), due={"l1": m})
            self.assertEqual(brief(got, "date", "month_only", "overdue", "now"), [want + (False,)] if want else [])
            # its hint is on (Einstellungen → Allgemein): said under "Offen" already, not once more among the next dates
            got = D.tenancies({"id": "o1", "name": "Lindenhof 1", "area": "a1", "leases": [lease()]}, {}, {}, {"l1": m}, self.TODAY, True)[0]
            self.assertEqual(brief(got, "date", "month_only", "overdue", "now"), [want + (True,)] if want else [])

    def test_one_that_cannot_be_read_is_counted(self):
        self.assertEqual(self.dates({"id": "x"}, None, lease(end="2027-02"))[0]["key"], "lease_end:o1:l1:2027-02")
        self.assertEqual(self.bad, 2)


class Charges(unittest.TestCase):
    def test_twelve_months_after_the_period(self):
        im = {"id": "o1", "name": "Lindenhof 1", "area": "a1", "leases": [lease(id="l1", rents=[{"from": "2024-01", "net": 1000, "utilities": 200, "reason": "start"}], charges="advance"),
                                                                       lease(id="l2", rents=[{"from": "2024-01", "net": 900, "utilities": 100, "reason": "start"}])]}
        for today, start in ((date(2026, 12, 25), 1), (date(2027, 1, 2), 1), (date(2029, 3, 1), 3)):
            im["charges"] = {"start": start}
            due = service_charges.due_list(im, [], today)
            got = D.gather(D.charges(im, due), {}, today)
            self.assertEqual({(x["date"], x["overdue"]) for x in got}, {(x["deadline"], x["overdue"]) for x in due}, today)
            self.assertEqual(len(got), len({x["period"] for x in due}))
            self.assertTrue(got and all(x["now"] for x in got))
            self.assertIn("2 Mieter", got[-1]["detail"])
        self.assertEqual(max(x["date"] for x in got), "2030-02-28")          # (a period from March to February)


class Planning(unittest.TestCase):
    TODAY = date(2026, 12, 25)

    def dates(self, *evs, today=TODAY):
        return D.gather(D.events(GMBH, list(evs), today, report._event_months), {}, today)

    def test_events(self):
        got = self.dates({"id": "e1", "text": "Dach", "kind": "expense", "amount": 20000, "month": "2027-02", "recurrence": "once"},
                         {"id": "e2", "text": "Bonus", "kind": "income", "amount": 5000, "month": "2025-12", "recurrence": "yearly"},
                         {"id": "e3", "text": "Rate", "kind": "expense", "amount": 100, "month": "2026-01", "recurrence": "quarterly"},
                         {"id": "e4", "text": "Aus", "kind": "expense", "amount": 1, "month": "2027-03", "active": False},
                         {"id": "e5", "text": "Vorbei", "kind": "expense", "amount": 1, "month": "2026-11", "recurrence": "once"},
                         {"id": "e6", "text": "", "kind": "reallocation", "amount": 70, "month": "2027-12"},
                         {"id": "e7", "text": "Zu spät", "kind": "income", "amount": 70, "month": "2028-01"}, {"id": "e8", "month": "13"}, None)
        self.assertEqual(brief(got, "key", "date", "amount"), [("event:a1:e2:2026-12", "2026-12-31", 5000.0), ("event:a1:e3:2027-01", "2027-01-31", -100.0), ("event:a1:e1:2027-02", "2027-02-28", -20000.0),
                                                              ("event:a1:e2:2027-12", "2027-12-31", 5000.0), ("event:a1:e6:2027-12", "2027-12-31", 70.0)])
        self.assertTrue(all(x["month_only"] and not x["tick"] for x in got))

    def test_the_bank_balance_below_zero(self):
        x, = D.cash(GMBH, {"month": "2028-02", "amount": -310.5}, date(2027, 2, 28), True)
        self.assertEqual((x["key"], x["date"], x["amount"], x["now"]), ("cash:a1:2028-02", "2028-02-29", -310.5, True))
        for low in (None, {}, {"month": "2028-03", "amount": -1}, {"month": "2027-01", "amount": -1}, {"month": "x", "amount": 1}):
            self.assertEqual(D.cash(GMBH, low, date(2027, 2, 28), True), [], low)


class Own(unittest.TestCase):
    TODAY = date(2026, 12, 25)

    def dates(self, done=None, today=TODAY, **e):
        e = dict({"id": "d1", "text": "Versicherung", "date": "2027-03-01", "yearly": False, "owner": "", "added": "2026-06-01"}, **e)
        return D.gather(D.own([e], {"area:a1": "Muster GmbH", "property:o1": "Lindenhof 1", "investment:i1": "Fonds"}, today, {"area:a1": "a1", "property:o1": "a1"}), done, today)

    def test_once(self):
        x, = self.dates(owner="property:o1")
        self.assertEqual((x["key"], x["date"], x["where"], x["property"], x["overdue"]), ("own:d1:2027-03-01", "2027-03-01", "Lindenhof 1", "o1", False))
        self.assertEqual([self.dates(owner=o)[0]["area"] for o in ("property:o1", "area:a1", "investment:i1", "", "property:weg")], ["a1", "a1", "", "", ""])          # (found under its area)
        self.assertTrue(self.dates(date="2026-12-24")[0]["overdue"])
        self.assertFalse(self.dates(date="2026-12-25")[0]["overdue"])          # (the day itself: still in time)
        self.assertEqual(self.dates(date="2028-01-01"), [])                    # (later than the list: the page keeps it apart)
        self.assertEqual(self.dates(owner="property:weg")[0]["where"], "")

    def test_yearly(self):
        self.assertEqual(brief(self.dates(date="2020-12-26", yearly=True), "date", "overdue"), [("2026-12-26", False), ("2027-12-26", False)])
        self.assertEqual(brief(self.dates(date="2020-11-30", yearly=True), "date", "overdue"), [("2026-11-30", True), ("2027-11-30", False)])
        self.assertEqual(brief(self.dates(date="2020-11-30", yearly=True, added="2026-12-01"), "date"), [("2027-11-30",)])          # (entered after it: not asked for)
        self.assertEqual(brief(self.dates(date="2024-02-29", yearly=True, added="2027-06-01", today=date(2027, 6, 1)), "date"), [("2028-02-29",)])
        self.assertEqual(brief(self.dates(date="2024-02-29", yearly=True), "date"), [("2027-02-28",)])
        self.assertEqual(self.dates(date="2030-03-01", yearly=True), [])

    def test_ticks(self):
        x, = self.dates(date="2026-12-01", done={"own:d1:2026-12-01": "2026-12-01"})
        self.assertEqual((x["done"], x["overdue"]), (True, False))
        self.assertEqual(self.dates(date="2025-12-01", done={"own:d1:2025-12-01": "2025-12-01"}), [])          # (done more than a year ago)
        self.assertTrue(self.dates(date="2020-12-01", done={"own:d1:2020-12-01": "2026-12-24"})[0]["done"])      # (long overdue, ticked yesterday: can be taken back)
        got = self.dates(date="2020-11-30", yearly=True, done={"own:d1:2026-11-30": "2026-11-30"})
        self.assertEqual(brief(got, "date", "done"), [("2026-11-30", True), ("2027-11-30", False)])            # (next year's is asked for again)


class Gather(unittest.TestCase):
    def test_what_only_happens_is_over_and_no_key_twice(self):
        today = date(2026, 12, 25)
        a, b = D.item("vat", "a", date(2026, 12, 1), "A"), D.item("vat", "b", date(2026, 12, 1), "B", overdue=True)
        self.assertEqual(brief(D.gather([a, b, b], {"vat:b": "2026-12-01"}, today), "key", "done"), [("vat:b", False)])          # (none that can be ticked)

    def test_in_order(self):
        rnd, today = random.Random(7), date(2026, 12, 25)
        for _ in range(200):
            xs = [D.item(rnd.choice(D.KINDS), "k%d" % i, today + timedelta(days=rnd.randrange(-40, 400)), "T%d" % rnd.randrange(3), overdue=rnd.random() < 0.3) for i in range(12)]
            got = D.gather(xs, {x["key"]: x["date"] for x in xs if rnd.random() < 0.3}, today)
            self.assertEqual([x["date"] for x in got], sorted(x["date"] for x in got))
            self.assertTrue(all(x["date"] >= today.isoformat() or x["overdue"] or x["done"] for x in got))
            self.assertFalse(any(x["done"] and (x["overdue"] or not x["tick"]) for x in got))


def read_calendar(t, raw):
    """A calendar file read strictly by RFC 5545, by this test's own reader: every line at most 75 octets, whole characters, ended with
    CRLF; the parts nested; what an event must have once; every text escaped as it must be. The events: [{"UID", "SUMMARY", ...}]."""
    t.assertTrue(raw.endswith(b"\r\n") and b"\n" not in raw.replace(b"\r\n", b"") and b"\r" not in raw.replace(b"\r\n", b""), "line ends")
    lines = []
    for octets in raw[:-2].split(b"\r\n"):
        t.assertTrue(0 < len(octets) <= 75, octets)
        line = octets.decode("utf-8")                    # (a character cut in two would not read)
        t.assertFalse([c for c in line if ord(c) < 32 and c != "\t" or 127 <= ord(c) < 160], line)
        if line[0] == " ":
            lines[-1] += line[1:]
        else:
            lines.append(line)
    t.assertEqual((lines[0], lines[1], lines[-1]), ("BEGIN:VCALENDAR", "VERSION:2.0", "END:VCALENDAR"))
    t.assertEqual(sum(x.startswith("PRODID:") for x in lines), 1)
    out, now = [], None
    for x in lines[1:-1]:
        m = re.fullmatch(r"([A-Z-]+)((?:;[A-Z-]+=[^;:,]+)*):(.*)", x)
        t.assertTrue(m, x)
        name, params, v = m.groups()
        if x == "BEGIN:VEVENT":
            t.assertIsNone(now)
            now = {}
        elif x == "END:VEVENT":
            t.assertTrue({"UID", "DTSTAMP", "DTSTART", "DTEND", "SUMMARY", "SEQUENCE", "TRANSP"} <= set(now), now)
            t.assertRegex(now["DTSTAMP"], r"^\d{8}T\d{6}Z$")
            a, b = (datetime.strptime(now[k], "%Y%m%d").date() for k in ("DTSTART", "DTEND"))
            t.assertEqual((b - a).days, 1)
            out.append(dict(now, date=a.isoformat()))
            now = None
        elif now is not None:
            t.assertNotIn(name, now)
            t.assertEqual(params, ";VALUE=DATE" if name in ("DTSTART", "DTEND") else "")
            if name in ("SUMMARY", "DESCRIPTION"):
                t.assertTrue(re.fullmatch(r"(?:[^\\;,]|\\[\\;,n])+", v), v)
                v = re.sub(r"\\(.)", lambda e: "\n" if e.group(1) == "n" else e.group(1), v)
            now[name] = v
    t.assertIsNone(now)
    t.assertEqual(len({e["UID"] for e in out}), len(out))
    return out


class CalendarFile(unittest.TestCase):
    """The .ics (calendar_file.py): valid by RFC 5545, by default without a name, a text of yours or a sum; read in again, nothing twice."""
    TODAY, NOW, MARK = date(2026, 12, 25), datetime(2026, 12, 25, 9, 30, 5), "0f" * 16

    def items(self, *more, today=TODAY, done=None):
        base = [D.item("vat", "a1:2026-12", date(2027, 1, 11), "Umsatzsteuer-Voranmeldung Dezember 2026", "an das Finanzamt", -1234.5, where="Muster GmbH", area="a1"),
                D.item("index", "o1:l1:2027-03", date(2027, 1, 29), "Mieterhöhung nach Index möglich", "Muster Laden · ab März", 51.0, per_month=True, where="Lindenhof 1", area="a1", property="o1"),
                D.item("event", "a1:e1:2027-04", date(2027, 4, 30), "Dach Lindenhof", "geplant", -20000.0, month_only=True, where="Muster GmbH", area="a1")]
        return D.gather(base + list(more), done, today)

    def own(self, **e):
        return D.own([dict({"id": "d1", "text": "Heizung", "date": "2027-02-10", "yearly": False, "owner": "property:o1", "added": "2026-01-01"}, **e)], {"property:o1": "Lindenhof 1"}, self.TODAY)

    def file(self, items, names=False, now=NOW, today=TODAY, mark=MARK):
        return read_calendar(self, C.calendar(C.wanted(items, today), names, now, fmt_eur, mark))

    def test_only_what_and_when_unless_asked_for_more(self):
        items = self.items(*self.own())
        raw = C.calendar(C.wanted(items, self.TODAY), False, self.NOW, fmt_eur, self.MARK).decode().replace("\r\n ", "")
        for word in ("Muster", "Lindenhof", "Laden", "Dach", "Heizung", "1.234", "20.000", "51", "€", "DESCRIPTION", "o1", "d1", "a1"):
            self.assertNotIn(word, re.sub(r"(UID|DTSTAMP|SEQUENCE):.*", "", raw), word)
        self.assertEqual([(e["date"], e["SUMMARY"]) for e in self.file(items)], [("2027-01-11", "Umsatzsteuer-Voranmeldung Dezember 2026"), ("2027-01-29", "Mieterhöhung nach Index möglich"),
                                                                                 ("2027-02-10", "Eigener Termin"), ("2027-04-30", "Geplantes Ereignis (Tag offen)")])          # (only its month is known: at the month's end, said)
        got = self.file(items, True)
        self.assertEqual([(e["SUMMARY"], e.get("DESCRIPTION")) for e in got], [("Umsatzsteuer-Voranmeldung Dezember 2026 · Muster GmbH", "an das Finanzamt\n-1.234,50 €"),
                         ("Mieterhöhung nach Index möglich · Lindenhof 1", "Muster Laden · ab März\n51,00 € im Monat"), ("Heizung · Lindenhof 1", None), ("Dach Lindenhof (Tag offen) · Muster GmbH", "geplant\n-20.000,00 €")])
        self.assertEqual({e["UID"] for e in got}, {e["UID"] for e in self.file(items)})          # (the one file replaces the other's events)

    def test_what_begins_today_is_in(self):
        """A rent step that begins today is to be entered already ("overdue" in the list) -- and still a date of today: in the file."""
        step = lambda d: D.item("rent", "o1:l1:%s" % d.isoformat()[:7], d, "Neue Miete eintragen", overdue=True)
        self.assertIn(self.TODAY.isoformat(), [e["date"] for e in self.file(self.items(step(self.TODAY)))])
        self.assertNotIn("Neue Miete eintragen", [e["SUMMARY"] for e in self.file(self.items(step(self.TODAY - timedelta(days=1))))])

    def test_what_is_over_done_or_only_a_forecast_stays_out(self):
        late = D.item("svz", "a1:2026", date(2026, 2, 10), "Sondervorauszahlung 2026", overdue=True)
        cash = D.item("cash", "a1:2027-05", date(2027, 5, 31), "Geldstand unter null", month_only=True)
        items = self.items(late, cash, *self.own(), done={"own:d1:2027-02-10": "2026-12-24"})
        self.assertEqual(len(items), 6)
        self.assertEqual([e["date"] for e in self.file(items)], ["2027-01-11", "2027-01-29", "2027-04-30"])
        self.assertEqual([e["date"] for e in self.file(self.items(*self.own(date="2026-12-25")))][0], "2026-12-25")          # (today: still)

    def test_every_character(self):
        for word in ("a;b,c\\d", "\\n ist kein Umbruch", "Zeile 1\nZeile 2", "\r\nBEGIN:VEVENT", "🏠" * 60, "ä" * 200, "x" * 400, "e\u0301" * 90, "tab\tda", "\x00\x07\x1b\u2028\ufeff\ud800weg", ":;=\"',"):
            got, = self.file([dict(D.item("own", "d1:2027-02-10", date(2027, 2, 10), word, own="d1"), done=False)], True)
            self.assertEqual(got["SUMMARY"], re.sub("[\x00-\x08\x0b-\x1f\u2028\ufeff\ud800]", "", word.replace("\r\n", "\n")), word)

    def test_folded_at_75_octets_never_in_a_character(self):
        rnd = random.Random(5)
        for _ in range(400):
            line = "".join(rnd.choice("aB 1äß€🏠\u0301;") for _ in range(rnd.randint(1, 400)))
            parts = C.fold(line).split("\r\n")
            self.assertEqual(parts[0] + "".join(p[1:] for p in parts[1:]), line)
            self.assertTrue(all(len(p.encode()) <= 75 for p in parts) and all(p[0] == " " for p in parts[1:]), parts)
            self.assertTrue(all(len(p.encode()) >= 72 for p in parts[:-1]), parts)          # (no shorter than it must be)

    def test_read_in_again_nothing_twice(self):
        """A calendar keeps an event by its UID: the next file moves it, it never adds a second one."""
        first = {e["UID"]: e for e in self.file(self.items(*self.own()))}
        later = self.NOW + timedelta(days=40)
        moved = self.file(self.items(*self.own(date="2027-03-20", text="Anders")), now=later)
        self.assertEqual({e["UID"] for e in moved}, set(first))
        self.assertTrue(all(int(e["SEQUENCE"]) > int(first[e["UID"]]["SEQUENCE"]) and e["DTSTAMP"] > first[e["UID"]]["DTSTAMP"] for e in moved))
        self.assertLess(int(moved[0]["SEQUENCE"]), 2 ** 31)
        self.assertEqual({e["UID"]: e for e in moved}[next(u for u, e in first.items() if e["date"] == "2027-02-10")]["date"], "2027-03-20")
        # a loan's or a lease's one date in another month: the same event; a rent still to be told is another matter than the next raise
        one = lambda kind, key, d=date(2027, 3, 31): self.file([dict(D.item(kind, key, d, "x"), done=False)])[0]["UID"]
        for kind in ("rate", "loan_end", "index", "lease_end", "invoice", "event"):
            self.assertEqual(one(kind, "o1:Bank: A:2027-03"), one(kind, "o1:Bank: A:2027-09"), kind)
            self.assertNotEqual(one(kind, "o1:Bank: A:2027-03"), one(kind, "o1:Bank: B:2027-03"), kind)
        self.assertNotEqual(one("index", "o1:l1:2027-03"), one("index", "o1:l1:2027-03:tell"))
        self.assertEqual(one("index", "o1:l1:2027-03:tell"), one("index", "o1:l1:2027-04:tell"))
        for kind in ("rent", "extra", "vat", "svz", "returns", "charges"):          # (several a lease, a loan, an area: each its own)
            self.assertNotEqual(one(kind, "o1:l1:2027-03"), one(kind, "o1:l1:2027-09"), kind)
        # a yearly event each year its own; a date of yours made yearly later: its first day stays the event it was
        year = lambda d: self.file([dict(D.item("event", "a1:e1:" + d.isoformat()[:7], d, "x", yearly=True), done=False)])[0]["UID"]
        self.assertNotEqual(year(date(2027, 3, 31)), year(date(2028, 3, 31)))
        self.assertEqual(year(date(2027, 3, 31)), year(date(2027, 5, 31)))
        once, twice = self.file(self.own(date="2026-12-26")), self.file(self.own(date="2026-12-26", yearly=True))
        self.assertEqual([(e["date"], e["UID"] == once[0]["UID"]) for e in twice], [("2026-12-26", True), ("2027-12-26", False)])
        # another Kontor (the demo, too): another mark, so no event of the one takes the other's place
        self.assertFalse({e["UID"] for e in self.file(self.items())} & {e["UID"] for e in self.file(self.items(), mark="ab" * 16)})
        # each year of a yearly one is its own; two loans of one name in one property stay two
        self.assertEqual([e["date"] for e in self.file(D.gather(self.own(date="2020-12-26", yearly=True), {}, self.TODAY))], ["2026-12-26", "2027-12-26"])
        self.assertEqual(len(self.file(D.gather([D.item("rate", "o1::2027-03", date(2027, 3, 31), "x"), D.item("rate", "o1::2027-06", date(2027, 6, 30), "x")], {}, self.TODAY))), 2)


class Settings(unittest.TestCase):
    def test_what_is_kept(self):
        good = {"id": "d1", "text": "A", "date": "2027-03-01", "yearly": True, "owner": "area:a1", "added": "2026-12-01"}
        got = D.clean({"own": [good, dict(good), {"id": "d2", "text": " a \n b ", "date": "2027-02-29"}, {"id": "d3", "text": "", "date": "2027-03-01"}, dict(good, id="d4", owner="x:1", added="gestern", text="  a \n b "),
                               7, None, dict(good, id="d5", date="1027-01-01"), dict(good, id="../x")], "done": {"own:d1:2027-03-01": "2027-03-01", "vat:a:1": "2027-01-01", "returns:a:1": "nie", "x" * 500: "2027-01-01"}, "more": 1})
        self.assertEqual(got, {"own": [good, dict(good, id="d4", owner="", added="", text="a b"), dict(good, id="x")], "done": {"own:d1:2027-03-01": "2027-03-01"}})
        for odd in (None, [], 5, "x", {"own": {}, "done": []}):
            self.assertEqual(D.clean(odd), {"own": [], "done": {}})
        self.assertEqual(len(D.clean({"own": [dict(good, id="d%d" % i) for i in range(900)]})["own"]), D.MOST_OWN)

    def test_as_the_configuration_reads_them(self):
        cfg = core.merged_config({"deadlines": {"own": 5, "done": {"own:a:1": "x"}}, "tax": {"returns": {"a1": {"by": "self", "since": "2026-02-30"}, "a2": {"by": "nobody"}, "a3": 1, "a4": {"by": "none", "x": 1}}}})
        self.assertEqual(cfg["deadlines"], {"own": [], "done": {}})
        self.assertEqual(cfg["tax"]["returns"], {"a1": {"by": "self", "since": ""}, "a4": {"by": "none", "since": ""}})
        self.assertEqual(core.merged_config({})["deadlines"], {"own": [], "done": {}})

    def test_the_mark_of_the_calendar_file(self):
        mark = "0123456789abcdef" * 2
        self.assertEqual(core.merged_config({"deadlines": {"own": [], "done": {}, "calendar": mark}})["deadlines"], {"own": [], "done": {}, "calendar": mark})
        for bad in ("", "x" * 32, mark + "0", 5, None, [mark]):
            self.assertEqual(D.clean({"calendar": bad}), {"own": [], "done": {}}, bad)
        self.assertNotIn(mark, repr(core.export_package(core.merged_config({"deadlines": {"calendar": mark}}))))

    def test_yours_stay_out_of_a_package(self):
        cfg = core.merged_config({"deadlines": {"own": [{"id": "d1", "text": "Geheim", "date": "2027-03-01"}], "done": {}}})
        pack = core.export_package(cfg)
        self.assertNotIn("Geheim", repr(pack))
        pack["config"]["deadlines"] = {"own": [], "done": {}}
        for mode in ("replace", "merge"):
            new = core.import_package(copy.deepcopy(cfg), copy.deepcopy(pack), None, mode)[0]
            self.assertEqual([e["text"] for e in core.merged_config(new)["deadlines"]["own"]], ["Geheim"], mode)

    def test_a_package_says_who_files_from_today_on(self):
        # who files the tax returns goes along -- not since when: what was due before is not told as missed here
        cfg = core.merged_config({"tax": {"returns": {"a1": {"by": "self", "since": "2026-01-01"}, "a2": {"by": "none", "since": "2026-02-02"}}}})
        pack = core.export_package(core.merged_config({"tax": {"returns": {"a1": {"by": "self", "since": "2020-01-01"}, "a2": {"by": "self", "since": "2020-01-01"}, "a3": {"by": "advisor", "since": "2020-01-01"}}}}))
        for mode in ("replace", "merge"):
            new = core.merged_config(core.import_package(copy.deepcopy(cfg), copy.deepcopy(pack), None, mode)[0])["tax"]["returns"]
            today = core.date.today().isoformat()          # (Kontor's own clock: another test of the same run may have set it to its world's day)
            self.assertEqual(new, {"a1": {"by": "self", "since": "2026-01-01"}, "a2": {"by": "self", "since": today}, "a3": {"by": "advisor", "since": today}}, mode)

    def test_old_ticks_go(self):
        """... but never one of a date still kept: it would be overdue again."""
        old = {"own:a:2020-01-01": "2020-01-01", "own:b:2020-01-01": "2020-01-02", "returns:x:2025": "2026-08-01"}
        self.assertEqual(D.pruned(old, [{"id": "b", "date": "2020-01-01"}], date(2029, 12, 25)), {"own:b:2020-01-01": "2020-01-02", "returns:x:2025": "2026-08-01"})
        self.assertGreater(D.KEEP_TICKS, 3 * 366 + 366)          # (the tax returns: up to three years back)


if __name__ == "__main__":
    unittest.main()
