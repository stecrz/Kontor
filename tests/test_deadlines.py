"""Fristen & Termine (deadlines.py): the date of each source -- weekends, holidays, the turn of the year, 29 February --, what
is overdue, what is ticked off, your own dates; the service's request (reading, saving, ticking) and what it keeps to itself.
(Random worlds through the service: test_data_worlds.check_deadlines; the page: test_e2e.test_deadlines_page.)"""
import copy
import os
import random
import sys
import unittest
from datetime import date, timedelta

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
__import__("program")  # the program's parts on the path (src/<area>/), also when run alone
import core                # noqa: E402
import deadlines as D      # noqa: E402
import leases              # noqa: E402
import realestate          # noqa: E402
import reminders           # noqa: E402
import report              # noqa: E402
import service_charges     # noqa: E402
import vat                 # noqa: E402
from model import Tx       # noqa: E402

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
        """The rent last changed in June 2026: raised from June 2027 at the earliest -- the letter there by the end of April."""
        x, = self.dates(self.index(rents=[{"from": "2024-01", "net": 1000, "reason": "start"}, {"from": "2026-06", "net": 1000, "utilities": 5, "reason": "utilities"}]))
        self.assertEqual((x["key"], x["date"]), ("index:o1:l1:2027-06", "2027-04-30"))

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
            self.assertEqual(brief(got, "date", "month_only", "overdue"), [want] if want else [])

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
