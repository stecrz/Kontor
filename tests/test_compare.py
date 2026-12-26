"""Side by side (src/finance/compare.py): what is compared with what, the average month, rent per m², the difference in amount and percent --
and what is withheld because it is not known or no year of its own. All names and amounts are made up. That its figures are the pages'
own: test_data_worlds.check_compare, in every world; as the assistant's tool: test_assistant.Tools.test_compare*."""
import os
import random
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
__import__("program")  # the program's parts on the path (src/<area>/), also when run alone
import compare as C  # noqa: E402


def account(rows, columns, hints=(), today="2026-10-15", net=False):
    return {"today": today, "net": net, "hints": [dict({"kind": h}) if isinstance(h, str) else h for h in hints],
            "columns": [{"year": y, "kind": k} for y, k in columns],
            "rows": [{"key": k, "a": {str(y): v for y, v in a.items()}, "p": {str(y): v for y, v in p.items()}} for k, (a, p) in rows.items()]}


class Periods(unittest.TestCase):
    def test_read(self):
        self.assertEqual([C.period(x) for x in ("2025", " 2025-03", "2025-01 .. 2025-06")], [("2025-01", "2025-12"), ("2025-03", "2025-03"), ("2025-01", "2025-06")])
        for bad in ("", None, "25", "2025-13", "2025-06..2025-01", "2025-01..2025-02..2025-03", "letztes Jahr", "2025-01..", 2025.5):
            with self.assertRaises(C.Unclear):
                C.period(bad)

    def test_a_year_not_over_is_held_against_the_same_months(self):
        known = C.span("2024-04", "2026-09")
        self.assertEqual(C.same_months([C.period("2025"), C.period("2026")], known), ([("2025-01", "2025-09"), ("2026-01", "2026-09")], ("01", "09")))
        self.assertEqual(C.same_months([C.period("2025"), C.period("2024")], known), ([("2025-04", "2025-12"), ("2024-04", "2024-12")], ("04", "12")))
        for same in (["2025"], ["2025", "2023"], ["2025-01..2025-12", "2026-01"], ["2024-05", "2026-05"]):          # (one alone, one unknown, not whole years)
            self.assertEqual(C.same_months([C.period(x) for x in same], known), ([C.period(x) for x in same], None))


class Differences(unittest.TestCase):
    def test_percent(self):
        for kind, now, base, want in (("flow", 110, 100, 10.0), ("cost", -114, -100, 14.0), ("debt", -90, -100, -10.0), ("cost", 0, -100, -100.0), ("flow", 5, -100, None), ("flow", -5, 100, None), ("flow", 0, 100, -100.0),
                                      ("cost", 5, -100, None), ("flow", 5, 0, None), ("flow", None, 5, None), ("ratio", 5, 4, None), ("flow", 5, 0.5, None)):
            self.assertEqual(C.percent(kind, now, base), want, (kind, now, base))

    def test_periods_of_another_length_by_the_month(self):
        r = C.row("income", "flow", [1200.0, 900.0], [12, 6], [True, True])
        self.assertEqual((r["per_month"], r["change"], r["percent"]), ([100.0, 150.0], [None, 50.0], [None, 50.0]))
        r = C.row("net_worth", "stock", [1200.0, 900.0], [12, 6], [True, True])          # (a day's figure has no month)
        self.assertEqual((r.get("per_month"), r["change"]), (None, [None, -300.0]))
        self.assertEqual(C.row("expenses", "cost", [-10.0, None, -20.0], [1, 1, 1], [True] * 3)["change"], [None, None, -10.0])

    def test_random_rows(self):
        for seed in range(300):
            rnd = random.Random(seed)
            n = rnd.randint(2, 6)
            months, kind = [rnd.choice((0, 1, 6, 12)) for _ in range(n)], rnd.choice(("flow", "cost", "stock", "debt", "ratio", "sqm"))
            values = [None if rnd.random() < 0.2 else round(rnd.uniform(-1e6, 1e6), 2) for _ in range(n)]
            alike = [True] + [rnd.random() < 0.8 for _ in range(n - 1)]
            r = C.row("x", kind, values, months, alike)
            by = r.get("per_month", r["values"])
            for i in range(n):
                known = i and by[i] is not None and by[0] is not None and (alike[i] or kind not in C.PER_TIME)
                self.assertEqual(r["change"][i] is not None, bool(known), (seed, r))
                if known:
                    self.assertAlmostEqual(r["change"][i], by[i] - by[0], delta=0.051 if kind == "ratio" else 0.0051)


class Properties(unittest.TestCase):
    ROWS = {"rent": ({2024: 6000.0, 2025: 24000.0, 2026: 18000.0}, {2027: 26000.0}), "costs": ({2024: -1000.0, 2025: -6000.0, 2026: -5000.0}, {2027: -6500.0}),
            "purchase": ({2024: -400000.0}, {}), "sale": ({}, {}), "value": ({2024: 400000.0, 2025: 400000.0, 2026: 400000.0}, {2027: 400000.0}),
            "debt": ({2024: -260000.0, 2025: -250000.0, 2026: -240000.0}, {2027: -230000.0}), "roe": ({2025: 0.0512}, {2027: 0.06})}
    COLUMNS = [(2024, "actual"), (2025, "actual"), (2026, "todate"), (2026, "total"), (2027, "plan")]

    def col(self, year, sqm=200.0, **kw):
        return C.of_property(account(self.ROWS, self.COLUMNS, **kw), year, sqm)

    def test_a_whole_year(self):
        c = self.col(2025)
        v = c["values"]
        self.assertEqual((c["whole"], c["flags"]), (True, []))
        self.assertEqual((v["rent_per_sqm_month"], v["costs_per_sqm_month"], v["costs_of_rent"], v["rent_of_value"], v["debt_of_value"], v["return_on_equity"]), (10.0, -2.5, 25.0, 6.0, 62.5, 5.1))
        self.assertNotIn("rent_per_sqm_month", self.col(2025, sqm=0)["values"])          # (no area known: none guessed)

    def test_years_that_are_none(self):
        """Bought within the year, still running, planned, none at all: said; nothing per year or per m² out of a part of one."""
        bought, now, plan, none = self.col(2024), self.col(2026), self.col(2027), self.col(2019)
        self.assertEqual((bought["whole"], bought["flags"]), (False, ["the year it was bought"]))
        self.assertEqual((now["whole"], now["flags"]), (False, ["the running year, booked to date (2026-10-15)"]))
        self.assertEqual((plan["whole"], plan["values"]["rent"], plan["flags"]), (True, 26000.0, ["planned by the calculation, not booked"]))
        self.assertEqual((none["values"], none["flags"]), ({}, ["no figures for this year (known: 2024 to 2027)"]))
        for c in (bought, now):
            self.assertEqual((c["values"].get("rent_per_sqm_month"), c["values"]["rent_of_value"], c["values"]["return_on_equity"]), (None, None, None))
        full = self.col(2025)
        rent = lambda *cols: next(r for r in C.table([dict(c, name="x") for c in cols], C.PROPERTY)["rows"] if r["figure"] == "rent")
        self.assertEqual((rent(full, bought)["change"], rent(full, now)["change"], rent(full, plan)["percent"]), ([None, None], [None, None], [None, 8.3]))
        self.assertEqual(rent(now, self.col(2026))["change"], [None, 0.0])          # (two running years, booked to the same day)
        self.assertEqual(self.col(2024, hints=[{"kind": "since", "month": "2024-01"}])["flags"], ["the year it was bought"])

    def test_a_first_year_is_not_taken_for_a_full_one(self):
        """Bought in November without a category on the price, one month's rent: its worth begins within the year -- no rent per m² out of it."""
        rows = {"rent": ({2024: 8000.0, 2025: 96000.0, 2026: 0.0}, {}), "costs": ({}, {}), "value": ({2024: 1500000.0, 2025: 1500000.0}, {})}
        col = lambda y, today="2027-02-01": C.of_property(account(rows, [(2024, "actual"), (2025, "actual"), (2026, "actual")], today=today), y, 520.0)
        self.assertEqual([(col(y)["whole"], col(y)["values"].get("rent_per_sqm_month")) for y in (2024, 2025, 2026)], [(False, None), (True, 15.38), (False, None)])
        self.assertEqual((col(2024)["flags"], col(2026)["flags"]), (["the year is the first with figures, perhaps not a full one"], ["the year it was sold"]))

    def test_unknown_is_not_nothing(self):
        c = self.col(2025, hints=["loans"])["values"]          # (a loan nobody linked: what is owed is unknown, not nothing)
        self.assertEqual((c["debt"], c["equity"] if "equity" in c else None, c["debt_of_value"], c["rent"]), (None, None, None, 24000.0))
        for hint in ("shared", "no_category"):
            rows = dict(self.ROWS, rent=({}, {}), costs=({}, {}))
            c = C.of_property(account(rows, self.COLUMNS, hints=[hint]), 2025, 200.0)
            self.assertEqual((c["values"]["rent"], c["values"]["costs"], c["values"]["costs_of_rent"], c["values"]["value"]), (None, None, None, 400000.0), hint)
            self.assertTrue(c["flags"], hint)
        self.assertEqual(C.of_property(None, 2025, 200.0)["values"], {})


if __name__ == "__main__":
    unittest.main()
