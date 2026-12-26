"""Your planning follows its names (plan_names.py): an account renamed in MoneyMoney, an area or a property in Kontor -- rules,
values of your own, a loan's terms and an account's growth go with it; nothing is moved twice, nothing taken from another.
(Random worlds: test_cashflow.test_random_plans_add_up; through the service, renamed in MoneyMoney: test_sequences.)"""
import copy
import os
import sys
import tempfile
import unittest
from datetime import date

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import core                                                         # noqa: E402
import plan_names                                                   # noqa: E402
import test_cashflow as C                                           # noqa: E402  (the module: pytest would run its cases here again)
from storage import Store                                           # noqa: E402


def account(id_, name, role="cash", path=None, row_name=None):
    return dict({"id": id_, "name": name, "path": path or "Privat / " + name, "group": False, "role": role}, **({"row_name": row_name} if row_name else {}))


def ds(accounts, rows=(), areas=None, properties=()):
    """A report's dataset as plan_names reads it: the area "p" (and "g", without accounts of interest)."""
    sections = {}
    for section, row, kind, acc in rows:
        sections.setdefault(section, []).append({"row": row, "kind": kind, "account": acc})
    return {"areas": {"p": {"balance": {"rows": [{"id": "pos:cash", "group": True, "name": "Liquidität"}] + accounts},
                            "cashflow": {"sections": [{"name": s, "rows": r} for s, r in sections.items()]}},
                      "g": {"balance": {"rows": [account("kk", "Kontokorrent", path="Muster / Kontokorrent")]}, "cashflow": {"sections": []}}},
            "area_names": areas or {"p": "Privat", "g": "Muster GbR"}, "real_estate": [{"id": i, "name": n} for i, n in properties]}


def plan(**parts):
    return {"areas": {"p": parts}}


class Follows(unittest.TestCase):
    def move(self, p, before, now):
        """followed once: what changed -- and a second time over the same reports: nothing."""
        self.assertTrue(plan_names.follow(p, before, now))
        kept = copy.deepcopy(p)
        self.assertFalse(plan_names.follow(p, before, now)); self.assertFalse(plan_names.follow(p, now, now))
        self.assertEqual(p, kept)
        return p["areas"]["p"]

    def test_an_account(self):
        """Every row of a renamed account, its loan's terms, its growth (from then on under its id); the rest stays as it stands."""
        rows = {"financing/Kredit / Tilgung": {"method": "fix"}, "financing/Kredit / Zinsen": {"amounts": {"2026-07": -5}}, "financing/Kredit / Aufnahme": {"method": "zero"},
                "valuation/Kredit / Korrektur Kontostand": {"method": "zero"}, "investing/Einlage/Entnahme Muster GbR / Kredit": {"method": "last"},
                "financing/Einlage/Entnahme Muster GbR / Kredit / Tilgung": {"method": "fix", "amount": 7}, "investing/Sparen → Kredit": {"method": "fix", "amount": 8},
                "expenses/Kredit": {"method": "avg"}, "financing/Kreditkarte / Tilgung": {"method": "fix", "amount": 1}, "income/Arbeitseinkommen": {"method": "avg"}}
        before = ds([account("k", "Kredit", "liabilities"), account("c", "Kreditkarte", "liabilities")])
        now = ds([account("k", "Hauskredit", "liabilities"), account("c", "Kreditkarte", "liabilities")])
        a = self.move(plan(rows=copy.deepcopy(rows), loans={"Kredit": {"payment": 900}, "Kreditkarte": {"payment": 1}}, appreciation={"Kredit": {"percent_pa": 1}, "c": {"percent_pa": 2}}),
                      before, now)
        self.assertEqual(list(a["rows"].items()), [(k.replace("/Kredit /", "/Hauskredit /").replace("GbR / Kredit", "GbR / Hauskredit").replace("→ Kredit", "→ Hauskredit"), v)
                                                   for k, v in rows.items()])
        self.assertIn("expenses/Kredit", a["rows"])          # (a position of expenses is no account)
        self.assertEqual((a["loans"], a["appreciation"]), ({"Hauskredit": {"payment": 900}, "Kreditkarte": {"payment": 1}}, {"c": {"percent_pa": 2}, "k": {"percent_pa": 1}}))

    def test_two_swapped(self):
        """Two accounts that took each other's name: each keeps its own -- and is not swapped back by the next report."""
        before, now = ds([account("a", "Alt", "liabilities"), account("b", "Neu", "liabilities")]), ds([account("a", "Neu", "liabilities"), account("b", "Alt", "liabilities")])
        a = self.move(plan(rows={"financing/Alt / Tilgung": {"amount": 1}, "financing/Neu / Tilgung": {"amount": 2}}, loans={"Alt": {"payment": 1}, "Neu": {"payment": 2}},
                           appreciation={"Alt": {"percent_pa": 1}, "Neu": {"percent_pa": 2}}), before, now)
        self.assertEqual(a, {"rows": {"financing/Neu / Tilgung": {"amount": 1}, "financing/Alt / Tilgung": {"amount": 2}},
                             "loans": {"Neu": {"payment": 1}, "Alt": {"payment": 2}}, "appreciation": {"a": {"percent_pa": 1}, "b": {"percent_pa": 2}}})

    def test_one_name_for_two(self):
        """Another account comes to have the name: the rows are called by the path then (report.row_names), the rule goes along and
        back again. Loans share the terms under a common name: renamed, one keeps them as the other does."""
        one = ds([account("a", "Depot", "securities")])
        two = ds([account("a", "Depot", "securities", row_name="Privat / Depot"), account("b", "Depot", "securities", "Privat / Alt / Depot", "Privat / Alt / Depot")])
        p = plan(rows={"investing/Depot": {"amount": -50}})
        self.assertEqual(self.move(p, one, two)["rows"], {"investing/Privat / Depot": {"amount": -50}})
        self.assertTrue(plan_names.follow(p, two, one))
        self.assertEqual(p["areas"]["p"]["rows"], {"investing/Depot": {"amount": -50}})
        shared = ds([account("a", "Kredit", "liabilities"), account("b", "Kredit", "liabilities"), account("g", "Kredit")])
        apart = ds([account("a", "Kredit", "liabilities"), account("b", "Autokredit", "liabilities"), account("g", "Girokonto")])
        a = self.move(plan(loans={"Kredit": {"payment": 900}}), shared, apart)
        self.assertEqual(a["loans"], {"Kredit": {"payment": 900}, "Autokredit": {"payment": 900}})        # (the bank account of that name: no loan)
        a["loans"]["Kredit"]["payment"] = 1
        self.assertEqual(a["loans"]["Autokredit"], {"payment": 900})                                       # (each its own from here on)
        # a loan renamed to a name another one has terms under: those are its own and stay
        a = self.move(plan(loans={"Kredit": {"payment": 1}, "Autokredit": {"payment": 2}}), apart,
                      ds([account("a", "Autokredit", "liabilities"), account("b", "Autokredit", "liabilities")]))
        self.assertEqual(a["loans"], {"Autokredit": {"payment": 2}})

    def test_two_loans_of_one_name_keep_their_own_terms(self):
        """Two loans of one name, each with its terms under the name of its rows (Muster / Kredit): one renamed takes its own along --
        never the other's."""
        two = ds([account("a", "Kredit", "liabilities", "Privat / Alt / Kredit", "Alt / Kredit"), account("b", "Kredit", "liabilities", "Privat / Neu / Kredit", "Neu / Kredit")])
        apart = ds([account("a", "Kredit", "liabilities", "Privat / Alt / Kredit"), account("b", "Autokredit", "liabilities", "Privat / Neu / Autokredit")])
        got = self.move(plan(loans={"Alt / Kredit": {"payment": 1}, "Neu / Kredit": {"payment": 2}}), two, apart)
        self.assertEqual(got["loans"], {"Kredit": {"payment": 1}, "Autokredit": {"payment": 2}})

    def test_growth_by_name_or_path(self):
        """Its growth stood under its name or its path, by its name first (as the plan reads it): moved in MoneyMoney's tree, too."""
        before = ds([account("a", "Auto", "tangibles", "Privat / Auto"), account("b", "Boot", "tangibles", "Privat / Boot")])
        now = ds([account("a", "Auto", "tangibles", "Privat / Dinge / Auto"), account("b", "Jolle", "tangibles", "Privat / Dinge / Jolle")])
        a = self.move(plan(appreciation={"Auto": {"percent_pa": -10}, "Privat / Boot": {"percent_pa": -3}, "Boot": {"percent_pa": -5}, "b": {"percent_pa": 9}}), before, now)
        self.assertEqual(a["appreciation"], {"Auto": {"percent_pa": -10}, "b": {"percent_pa": -5}})
        a = self.move(plan(appreciation={"Privat / Auto": {"percent_pa": -10}}), before, now)
        self.assertEqual(a["appreciation"], {"a": {"percent_pa": -10}})

    def test_growth_is_never_anothers_of_the_same_name(self):
        """An account called for a while as another one: the growth under that name stays the other one's, also once it is called
        differently again -- and the other one's own, should that be renamed first."""
        named = lambda a, b: ds([account("a", a, "tangibles", "Privat / " + a), account("b", b, "liabilities", "Privat / " + b)])
        for steps in ([("Auto", "Auto"), ("Auto", "Hauskredit")], [("Auto", "Auto"), ("Wagen", "Auto")], [("Auto", "Auto"), ("Wagen", "Hauskredit")]):
            for growth in ({"Auto": {"percent_pa": -10}}, {"Privat / Auto": {"percent_pa": -10}}):
                p, last = plan(appreciation=copy.deepcopy(growth)), named("Auto", "Kredit")
                for step in steps:
                    now = named(*step); plan_names.follow(p, last, now); last = now
                self.assertEqual(p["areas"]["p"]["appreciation"], {"a": {"percent_pa": -10}}, (steps, growth))

    def test_growth_of_a_name_another_takes(self):
        """Another account comes to have the name (renamed so, or new): the growth stays with the one it was typed for -- under its
        id, before the other one grows with it, and before both are told apart again."""
        one = ds([account("a", "Depot", "securities", "Privat / Depot"), account("k", "Kredit", "liabilities", "Privat / Kredit")])
        two = ds([account("a", "Depot", "securities", "Privat / Depot"), account("k", "Depot", "liabilities", "Privat / Depot")])
        for key in ("Depot", "Privat / Depot"):
            p = plan(appreciation={key: {"percent_pa": 2}})
            self.assertEqual(self.move(p, one, two)["appreciation"], {"a": {"percent_pa": 2}}, key)
            plan_names.follow(p, two, ds([account("a", "Fonds", "securities"), account("k", "Depot", "liabilities")]))
            self.assertEqual(p["areas"]["p"]["appreciation"], {"a": {"percent_pa": 2}}, key)
        new = ds([account("a", "Depot", "securities"), account("k", "Kredit", "liabilities"), account("n", "Depot", "securities", "Privat / Neu / Depot")])
        self.assertEqual(self.move(plan(appreciation={"Depot": {"percent_pa": 2}}), one, new)["appreciation"], {"a": {"percent_pa": 2}})

    def test_called_like_another_ones_row(self):
        """An account called "Kredit / Zinsen" beside one called "Kredit": its own rows (investing, valuation) are never the other's
        interest (financing) -- renamed, each has its rules."""
        before = ds([account("k", "Kredit", "liabilities"), account("x", "Kredit / Zinsen", "participations"), account("y", "Kredit / Korrektur Kontostand", "participations")])
        now = ds([account("k", "Kredit", "liabilities"), account("x", "Beteiligung", "participations"), account("y", "Anteil", "participations")])
        rows = {"financing/Kredit / Zinsen": 1, "valuation/Kredit / Zinsen": 2, "investing/Kredit / Zinsen": 3, "investing/Kredit / Korrektur Kontostand": 4, "valuation/Kredit / Korrektur Kontostand": 5}
        a = self.move(plan(rows={k: {"amount": v} for k, v in rows.items()}), before, now)
        self.assertEqual({k: v["amount"] for k, v in a["rows"].items()}, {"financing/Kredit / Zinsen": 1, "valuation/Beteiligung": 2, "investing/Beteiligung": 3,
                                                                          "investing/Anteil": 4, "valuation/Kredit / Korrektur Kontostand": 5})          # (the last one: whose it was is not said)

    def test_an_area_and_a_property(self):
        """An area renamed in Kontor: the rows of the money to and from it; a property: its rent and its costs (a category there named
        alike in another section: untouched)."""
        acc = [account("s", "Beteiligung", "participations"), account("usd", "Dollar")]
        before = ds(acc, [("investing", "Fremdwährung Dollar", "external", "usd")], properties=[("h", "Haus"), ("w", "Wohnung")])
        now = ds([acc[0], account("usd", "Dollarkonto")], [("investing", "Fremdwährung Dollarkonto", "external", "usd")], {"p": "Ich", "g": "Muster KG"}, [("h", "Haus am See"), ("w", "Wohnung")])
        rows = {"investing/Einlage/Entnahme Muster GbR": 1, "investing/Einlage/Entnahme Muster GbR / Beteiligung": 2, "income/Haus · Miete": 3, "expenses/Haus · Kosten": 4,
                "income/Haus · Kosten": 5, "income/Wohnung · Miete": 6, "investing/Fremdwährung Dollar": 7}
        a = self.move(plan(rows={k: {"amount": v} for k, v in rows.items()}), before, now)
        self.assertEqual({k: v["amount"] for k, v in a["rows"].items()},
                         {"investing/Einlage/Entnahme Muster KG": 1, "investing/Einlage/Entnahme Muster KG / Beteiligung": 2, "income/Haus am See · Miete": 3,
                          "expenses/Haus am See · Kosten": 4, "income/Haus · Kosten": 5, "income/Wohnung · Miete": 6, "investing/Fremdwährung Dollarkonto": 7})

    def test_a_category_of_that_name(self):
        """A saving category called like the account: its row still stands under the name -- the rule stays with it; the account
        renamed to a category's name does not replace the category's rule."""
        cat = ("investing", "Depot", "category", None)
        before, now = ds([account("a", "Depot", "securities")]), ds([account("a", "Wertpapiere", "securities")], [cat])
        self.assertEqual(self.move(plan(rows={"investing/Depot": {"amount": 1}}), before, now)["rows"], {"investing/Depot": {"amount": 1}})
        a = self.move(plan(rows={"investing/Wertpapiere": {"amount": 1}, "investing/Depot": {"amount": 2}}), now, ds([account("a", "Depot", "securities")], [cat]))
        self.assertEqual(a["rows"]["investing/Depot"], {"amount": 2})
        # nothing of that name set for the category: the account's goes along
        a = self.move(plan(rows={"investing/Wertpapiere": {"amount": 1}}), now, ds([account("a", "Depot", "securities")], [cat]))
        self.assertEqual(a["rows"], {"investing/Depot": {"amount": 1}})

    def test_names_wait_for_the_next_report(self):
        """An area whose report failed: its planning stands in the names it had, and follows with the next one that is built. A backup
        from before the renaming follows as well -- by the names it holds."""
        before, now = ds([account("a", "Alt")]), ds([account("a", "Neu")])
        p = plan(rows={"investing/Alt": {"amount": 1}})
        failed = copy.deepcopy(now); failed["areas"]["p"] = {"error": "x"}
        self.assertTrue(plan_names.follow(p, before, failed))
        self.assertEqual(p["areas"]["p"]["rows"], {"investing/Alt": {"amount": 1}})
        backup = copy.deepcopy(p)
        self.assertTrue(plan_names.follow(p, failed, now))
        self.assertEqual(p["areas"]["p"]["rows"], {"investing/Neu": {"amount": 1}})
        self.assertTrue(plan_names.follow(backup, now, now))         # (restored now: the last report has the new name already)
        self.assertEqual(backup, p)
        # an account MoneyMoney no longer has: its entries stand -- and an area without anything named keeps no names
        self.assertEqual(self.move(copy.deepcopy(backup), now, ds([account("z", "Anderes")]))["rows"], {"investing/Neu": {"amount": 1}})
        # ... and come back under a third name it is known still; another account of its old name meanwhile keeps its own
        away = ds([account("z", "Neu")])
        self.assertTrue(plan_names.follow(backup, now, away))
        for back, want in ((ds([account("a", "Dritter")]), "investing/Dritter"), (ds([account("a", "Dritter"), account("z", "Neu")]), "investing/Neu")):
            q = copy.deepcopy(backup)
            self.assertTrue(plan_names.follow(q, away, back))
            self.assertEqual(q["areas"]["p"]["rows"], {want: {"amount": 1}})
        p["areas"]["p"]["rows"] = {}
        self.assertTrue(plan_names.follow(p, now, now)); self.assertEqual(p, {"areas": {"p": {"rows": {}}}})
        self.assertFalse(plan_names.follow(p, now, now))

    def test_out_of_form(self):
        """A file changed by hand, a report without anything: nothing raises, and what is not in form counts as not there."""
        now = ds([account("a", "Neu")])
        for bad in (None, [], {}, {"areas": []}, {"areas": {"p": []}}, {"areas": {"p": {"rows": []}}}, {"areas": {"p": {"loans": 3, "horizon_months": 12}}}):
            was = copy.deepcopy(bad)
            self.assertFalse(plan_names.follow(bad, now, now), was); self.assertEqual(bad, was)
        for names in (7, [], {"p": 1}, {"p": {"accounts": {"a": "Alt"}}}, {"p": {"accounts": {"a": ["Alt", 1, None]}, "areas": [], "properties": {"h": 4}}}):
            p = dict(plan(rows={"investing/Alt": {"amount": 1}, 5: "x"}), names=names)
            self.assertTrue(plan_names.follow(p, None, now), names)
            self.assertEqual(p["areas"]["p"]["rows"], {"investing/Alt": {"amount": 1}, 5: "x"}); self.assertEqual(p["names"]["p"]["accounts"]["a"][1], "Neu")
        for nothing in (None, {}, {"areas": None}, {"areas": {"p": {"error": "x"}}}):
            plan_names.follow(plan(rows={"investing/Alt": {}}), nothing, nothing)

    def test_a_category(self):
        """Saving has a row per category, called by its path: renamed or moved in MoneyMoney, its rule goes along (core.follow_plan)."""
        p = plan(rows={"investing/Sparen / ETF": {"amount": 1}, "investing/Sparen / ETF → extern": {"amount": 2}, "investing/Sparen / ETF 2": {"amount": 3}, "income/Sparen / ETF": {"amount": 4},
                       "investing/Vorsorge": {"amount": 5}, "expenses/Wohnen": {"categories": {"Sparen / ETF": {"amount": 6}}}, 5: "x"})
        self.assertTrue(core.follow_plan(p, {"Sparen / ETF": "Vorsorge", "Vorsorge": "Rente"}))
        self.assertEqual(p["areas"]["p"]["rows"], {"investing/Vorsorge": {"amount": 1}, "investing/Vorsorge → extern": {"amount": 2}, "investing/Sparen / ETF 2": {"amount": 3},
                                                   "income/Sparen / ETF": {"amount": 4}, "investing/Rente": {"amount": 5}, "expenses/Wohnen": {"categories": {"Vorsorge": {"amount": 6}}}, 5: "x"})
        self.assertFalse(core.follow_plan(p, {"Sparen / ETF": "Vorsorge"}))


class InTheReport(unittest.TestCase):
    """core.build_report: the report that shows the new name leaves the planning in it -- and stands whatever plan.json holds."""

    def test_report_and_planning(self):
        d = tempfile.TemporaryDirectory(); self.addCleanup(d.cleanup)
        store, today = Store(d.name), date(2026, 6, 20)
        txs = [(i, k, date(2026, m, 5), a, x) for i, (k, m, a, x) in enumerate(
            [("giro", 2, 9000.0, {"cat": "Gehalt"}), ("darl", 1, -90000.0, {}), ("giro", 3, -700.0, {"iban": "DE13"}), ("darl", 3, 700.0, {"iban": "DE11"}),
             ("giro", 4, -700.0, {"iban": "DE13"}), ("darl", 4, 700.0, {"iban": "DE11"})], 1)]
        config = core.merged_config({"balance": {"roles": {k: v[2] for k, v in C.ACCOUNTS.items()}}})
        build = lambda led: core.build_report(store, led, config, {}, today, [])
        build(C.make_ledger(txs))
        row = "financing/Darlehen Hausbau / Tilgung"
        self.assertIn(row, ["%s/%s" % (s["name"], z["row"]) for s in store.load("dataset.json")["areas"]["g-Privat"]["cashflow"]["sections"] for z in s["rows"]])
        store.save("plan.json", {"areas": {"g-Privat": {"rows": {row: {"amounts": {"2026-07": -1234.0}}}, "loans": {"Darlehen Hausbau": {"payment": 800.0}}}}})
        led = C.make_ledger(txs)
        led.accounts["darl"].name, led.accounts["darl"].path = "Baukredit", "Privat / Baukredit"
        build(led)
        got = store.load("plan.json")
        self.assertEqual(got["areas"]["g-Privat"], {"rows": {"financing/Baukredit / Tilgung": {"amounts": {"2026-07": -1234.0}}}, "loans": {"Baukredit": {"payment": 800.0}}})
        self.assertEqual(got["names"]["g-Privat"]["accounts"]["darl"], ["Baukredit", "Baukredit", "Privat / Baukredit"])
        at = os.stat(store.path("plan.json")).st_mtime_ns
        build(led)
        self.assertEqual((store.load("plan.json"), os.stat(store.path("plan.json")).st_mtime_ns), (got, at))       # (nothing changed: not written again)
        with open(store.path("plan.json"), "wb") as f:                      # damaged: the report is built all the same
            f.write(b"{kaputt")
        with self.assertLogs("kontor.core", "ERROR"):
            build(C.make_ledger(txs))
        self.assertIn(row, ["%s/%s" % (s["name"], z["row"]) for s in store.load("dataset.json")["areas"]["g-Privat"]["cashflow"]["sections"] for z in s["rows"]])
        store.delete("plan.json")
        build(led)
        self.assertIsNone(store.load("plan.json", None))                    # (no planning: none begun)


if __name__ == "__main__":
    unittest.main()
