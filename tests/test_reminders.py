"""What Kontor points out by itself under "Offen" (reminders.py): VAT returns due, fixed rates that end, each with its switch.
(The plan's bank balance below zero: test_cashflow.test_random_plans_add_up; random worlds through the service:
test_data_worlds.check_reminders; the page: test_e2e.test_hints_of_the_overview.)"""
import os
import random
import sys
import unittest
import unittest.mock
from datetime import date, datetime, timedelta

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
__import__("program")  # the program's parts on the path (src/<area>/), also when run alone
import core            # noqa: E402
import fixtures as F   # noqa: E402
import payments as PY  # noqa: E402
import realestate      # noqa: E402
import reminders as R  # noqa: E402
import safety as SF    # noqa: E402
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

    def test_input_tax_without_an_invoice_in_the_returns_due(self):
        """Only in those to look at, the first of them named; none missing: nothing."""
        ps = periods(("2026-08", "filed"), ("2026-10", "changed"), ("2026-11", "open"), ("2026-12", "running"))
        for p, (n, v) in zip(ps, ((5, 99.0), (0, 0), (2, 38.1), (7, 70.0))):
            p["no_invoice"] = {"count": n, "vat": v}
        due = R.vat_due(ps, {"2026-08": MARK, "2026-10": MARK})
        self.assertEqual(R.vat_missing(ps, due), {"count": 2, "vat": 38.1, "key": "2026-11"})
        ps[1].update(no_invoice={"count": 1, "vat": 0.05}, due="2026-11-10")
        self.assertEqual(R.vat_missing(ps, due), {"count": 3, "vat": 38.15, "key": "2026-10"})
        self.assertIsNone(R.vat_missing(ps, {"overdue": [], "open": [], "changed": []}))
        self.assertIsNone(R.vat_missing(periods(("2026-11", "open")), {"open": [{"key": "2026-11", "due": ""}]}))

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


class Safety(unittest.TestCase):
    """The state of safety (safety.py): what is told, and that nothing is told where nothing is wrong or nothing known."""
    TODAY = date(2026, 12, 25)
    NOW = datetime(2026, 12, 25, 9, 0).timestamp()

    def of(self, backup=None, devices=(), **mac):
        return [(x["kind"],) + tuple(v for k, v in x.items() if k != "kind") for x in SF.of_mac(mac, backup, list(devices), self.TODAY)]

    def test_wrong_sign_ins(self):
        t = self.NOW
        self.assertIsNone(SF.told(SF.count_wrong(None, [])))
        self.assertIsNone(SF.told(SF.count_wrong(None, [(t + i, False) for i in range(4)])))
        five = SF.count_wrong(None, [(t + i * 60, False) for i in range(5)])
        self.assertEqual(SF.told(five), {"kind": "tries", "count": 5, "last": "2026-12-25 09:04", "away": False})
        # a slip a day before starts no row; a row once told goes on until it is confirmed, however late the next
        self.assertEqual(SF.count_wrong({"count": 4, "last": t - 90000, "away": True}, [(t, False)]), {"count": 1, "last": t, "away": False})
        self.assertEqual(SF.count_wrong(dict(five, away=True), [(t + 9e5, False)])["count"], 6); self.assertTrue(SF.count_wrong(five, [(t + 9e5, True)])["away"])
        for odd in ("x", 5, [], {"count": "5", "last": t}, {"count": 5}):
            self.assertEqual(SF.count_wrong(odd, [(t, False)])["count"], 1, odd)

    def test_this_mac_and_its_iphones(self):
        self.assertEqual(self.of(), [])                                                         # (nothing answered: nothing said)
        self.assertEqual(self.of(filevault="unknown", time_machine="unknown", destination=None), [])
        self.assertEqual(self.of(filevault="on", time_machine="backed_up", destination=True), [])
        self.assertEqual(self.of(filevault="off"), [("filevault",)])
        self.assertEqual(self.of(time_machine="excluded", destination=True), [("backup", None, "left_out")])
        self.assertEqual(self.of("2026-01-02", time_machine="backed_up", destination=False), [("backup", "2026-01-02", "nowhere")])
        self.assertEqual(self.of("2026-06-25", destination=False), []); self.assertEqual(len(self.of("2026-06-24", destination=False)), 1)      # (half a year)
        old = {"name": "iPhone alt", "changes": True, "added": "2026-01-01 10:00", "used": "2026-09-20 08:00"}
        self.assertEqual(self.of(devices=[old, dict(old, changes=False), dict(old, used="2026-10-01 08:00"), {"name": "x", "changes": True}]), [("device", "iPhone alt", "2026-09-20")])
        self.assertEqual(self.of(devices=[dict(old, used=None)]), [("device", "iPhone alt", "2026-01-01")])
        self.assertEqual([SF.later(a, b, self.TODAY) for a, b in ((None, None), ("2026-02-01", "2026-03-01 10:00"), ("2026-02-01", "2999-01-01"), ("x", 5))],
                         [None, "2026-03-01", "2026-02-01", None])

    def test_what_macos_answers(self):
        """The two questions to macOS, as it answers them (its English words; it has no others): anything else is "not known"."""
        done = lambda out, err="", code=0: lambda *a, **k: unittest.mock.Mock(stdout=out, stderr=err, returncode=code)
        def gone(*a, **k):
            raise FileNotFoundError("no such program")
        for run, want in ((done("FileVault is On.\n"), "on"), (done("FileVault is Off.\n"), "off"), (done("FileVault is On.\nEncryption in progress: Percent completed = 40\n"), "on"),
                          (done("FileVault is Off, but will be enabled after the next restart.\n"), "unknown"), (done("", "Error", 1), "unknown"), (gone, "unknown")):
            with unittest.mock.patch.object(SF.subprocess, "run", run):
                self.assertEqual(SF.filevault(), want)
        for run, want in ((done("", "tmutil: No destinations configured.\n"), False), (done("tmutil: No destinations configured.\n", code=1), False),
                          (done("====\nName          : Backup\nKind          : Local\nID            : 0A1B\n"), True), (done("", "not permitted", 80), None), (gone, None)):
            with unittest.mock.patch.object(SF.subprocess, "run", run):
                self.assertIs(SF.destination(), want)

    def test_random_safety(self):
        """Random rows of wrong sign-ins, kept in random parts as the sign-ins between them cut them: the same told as counted in one
        go; never fewer than LEAST told, never one that ended a day before the next; random Macs: each line has its reason."""
        for seed in F.fuzz_seeds("Sicherheitslage"):
            with self.subTest(seed=seed), F.case(seed):
                rnd = random.Random(seed)
                at, wrong = self.NOW - 1e7, []
                for _ in range(rnd.randint(0, 25)):
                    at += rnd.choice((5, 600, 80000, 90000, 5e5)) * rnd.uniform(0.5, 1.5); wrong.append((at, rnd.random() < 0.3))
                kept, i = None, 0
                while i < len(wrong):
                    n = rnd.randint(1, 6); kept, i = SF.count_wrong(kept, wrong[i:i + n]), i + n
                self.assertEqual(kept, SF.count_wrong(None, wrong))
                got = SF.told(kept)
                run, best = 0, 0                              # the row by hand: LEAST with less than a day between each two, then all after
                for j, (t, _) in enumerate(wrong):
                    run = run + 1 if j and (t - wrong[j - 1][0] < SF.DAY or run >= SF.LEAST) else 1
                    best = max(best, run)
                self.assertEqual(got["count"] if got else 0, run if run >= SF.LEAST else 0); self.assertEqual(bool(got), best >= SF.LEAST)
                day = lambda: (self.TODAY - timedelta(days=rnd.randint(0, 400))).isoformat()
                mac = {"filevault": rnd.choice(("on", "off", "unknown")), "time_machine": rnd.choice(("excluded", "backed_up", "unknown")), "destination": rnd.choice((True, False, None))}
                last, devs = rnd.choice((None, day())), [{"name": "i%d" % k, "changes": rnd.random() < 0.5, "added": day(), "used": rnd.choice((None, day()))} for k in range(rnd.randint(0, 4))]
                told = SF.of_mac(mac, last, devs, self.TODAY); kinds = [x["kind"] for x in told]
                self.assertEqual(kinds.count("filevault"), int(mac["filevault"] == "off"))
                bare = mac["time_machine"] == "excluded" or mac["destination"] is False
                self.assertEqual(kinds.count("backup"), int(bare and (last is None or (self.TODAY - date.fromisoformat(last)).days > 183)))
                self.assertEqual([x["name"] for x in told if x["kind"] == "device"],
                                 [d["name"] for d in devs if d["changes"] and (self.TODAY - date.fromisoformat(d["used"] or d["added"])).days > 90])


def tx(day, amount, name="Stromwerk", purpose="Abschlag", iban="", n=[0], **more):
    from model import Tx
    n[0] += 1
    return Tx(id=n[0], account_uuid=more.pop("account", "giro"), booking_date=day, value_date=day, amount=amount, currency=more.pop("currency", "EUR"),
              name=name, purpose=purpose, counter_iban=iban, **more)


class StandsOut(unittest.TestCase):
    """Payments that stand out (payments.find): one that rose, one made twice, an income that stayed out, one far higher than ever --
    and, above all, silence where nothing is wrong."""
    TODAY = date(2026, 12, 20)

    def find(self, txs, today=None, known=None, **kw):
        today = today or self.TODAY
        return PY.find(txs, {"giro": "p", "gbr": "g"}, {"giro": known or today, "gbr": known or today}, today, **kw)

    def kinds(self, *a, **kw):
        return [(f["kind"], f["amount"], f["before"]) for f in self.find(*a, **kw)]

    def monthly(self, amounts, last=date(2026, 12, 3), **kw):
        return [tx(PY.add_months(last, i - len(amounts) + 1), a, **kw) for i, a in enumerate(amounts)]

    def test_a_regular_expense_that_rose(self):
        [f] = self.find(self.monthly([-79.0] * 5 + [-92.5] * 2))
        self.assertEqual({k: f[k] for k in ("kind", "area", "name", "currency", "amount", "before", "per_year", "rhythm", "date")},
                         {"kind": "raised", "area": "p", "name": "Stromwerk", "currency": "EUR", "amount": 92.5, "before": 79.0, "per_year": 162.0, "rhythm": "month", "date": "2026-11-03"})
        for amounts in ([-79.0] * 7, [-79.0, -79.0, -92.5], [-92.5] * 4 + [-79.0], [-79.0, -80.0, -79.0, -81.0, -92.5], [-500.0] * 5 + [-509.0], [-5.0] * 5 + [-5.9],
                        [79.0] * 5 + [92.5], [-79.0] * 5 + [-92.5, -79.0], [-79.0] * 5 + [-92.5] * 4):
            self.assertEqual(self.kinds(self.monthly(amounts)), [], amounts)
        # a yearly one: last year's is enough; a quarter's by its own year
        year = lambda *a: [tx(date(2026 - len(a) + 1 + i, 12, 1 + i), x, "Versicherung", "Beitrag") for i, x in enumerate(a)]
        self.assertEqual(self.kinds(year(-120.0, -138.0)), [("raised", 138.0, 120.0)]); self.assertEqual(self.kinds(year(-120.0, -120.0)), [])
        quarter = [tx(PY.add_months(date(2026, 12, 15), -3 * i), a, "Gemeinde", "Grundsteuer") for i, a in enumerate((-150.0, -120.0, -120.0, -120.0))]
        self.assertEqual([(f["rhythm"], f["per_year"]) for f in self.find(quarter)], [("quarter", 120.0)])

    def test_two_contracts_of_one_payee(self):
        """Told apart by the mandate, or by their purposes (the months and running numbers in them aside, the contract's own number
        kept) -- where nothing tells them apart, nothing is said."""
        a = [tx(PY.add_months(date(2026, 12, 1), -i), -20.0 if i else -26.0, "Versicherer", "Vertrag 7712345 Haftpflicht %02d/2026" % (12 - i)) for i in range(6)]
        b = [tx(PY.add_months(date(2026, 12, 1), -i), -55.0, "Versicherer", "Vertrag 7799999 Hausrat %02d/2026" % (12 - i)) for i in range(6)]
        self.assertEqual(self.kinds(a + b), [("raised", 26.0, 20.0)])
        for t in a + b:
            t.purpose = "Beitrag"
        self.assertEqual(self.kinds(a + b), [])
        for t in a:
            t.mandate = "M-1"
        for t in b:
            t.mandate = "M-2"
        self.assertEqual(self.kinds(a + b), [("raised", 26.0, 20.0)])

    def test_paid_twice(self):
        D = date(2026, 12, 14)
        bill = lambda day, purpose="Rechnung 4711-20889", amount=-238.0, **kw: tx(day, amount, "Dachdecker Muster", purpose, **kw)
        [f] = self.find([bill(date(2026, 12, 4)), bill(D)])
        self.assertEqual((f["kind"], f["amount"], f["last"], f["date"]), ("twice", 238.0, "2026-12-04", "2026-12-14"))
        self.assertEqual(self.kinds([bill(date(2026, 12, 4)), bill(D, account="gbr")]), [("twice", 238.0, None)])            # (from two accounts, two areas)
        self.assertEqual(self.kinds([bill(D, "Einkauf"), bill(D, "Einkauf")]), [("twice", 238.0, None)])
        self.assertEqual(self.kinds([bill(D, "", e2e="RE-20889"), bill(D + timedelta(4), "x", e2e="RE-20889")]), [("twice", 238.0, None)])
        quiet = {"another invoice": [bill(date(2026, 12, 4)), bill(D, "Rechnung 4711-20890")], "another amount": [bill(D), bill(D, amount=-238.5)],
                 "a month apart": [bill(date(2026, 11, 14)), bill(D)], "no number, ten days apart": [bill(date(2026, 12, 4), "Honorar"), bill(D, "Honorar")],
                 "no purpose, days apart": [bill(date(2026, 12, 10), ""), bill(D, "")], "small": [bill(D, amount=-9.9), bill(D, amount=-9.9)],
                 "money back": [bill(date(2026, 12, 4)), bill(D), tx(D + timedelta(2), 238.0, "Bank", "Rueckgabe")],
                 "long ago": [bill(date(2026, 9, 4)), bill(date(2026, 9, 5))], "two contracts": [bill(D, mandate="A"), bill(D, mandate="B")],
                 "money in": [bill(date(2026, 12, 4), amount=238.0), bill(D, amount=238.0)],
                 "no reference given": [bill(D, "a", e2e="NOTPROVIDED"), bill(D, "b", e2e="NOTPROVIDED")]}
        for what, txs in quiet.items():
            self.assertEqual(self.kinds(txs), [], what)
        # so it is with this payee: every week the same, or always two on one day
        self.assertEqual(self.kinds([bill(D - timedelta(7 * i), "Training") for i in range(20)]), [])
        self.assertEqual(self.kinds([bill(PY.add_months(D, -i), "Sparplan") for i in range(6) for _ in (1, 2)]), [])
        self.assertEqual(self.kinds([bill(D - timedelta(7 * i), "Kurs") for i in range(3)]), [])                   # (a course begun three weeks ago)

    def test_an_income_that_stayed_out(self):
        pay = self.monthly([3200.0] * 6, last=date(2026, 11, 2), name="Arbeitgeber", purpose="Gehalt")
        [f] = self.find(pay)
        self.assertEqual({k: f[k] for k in ("kind", "amount", "rhythm", "last", "date")}, {"kind": "missing", "amount": 3200.0, "rhythm": "month", "last": "2026-11-02", "date": "2026-12-02"})
        self.assertEqual(self.kinds(pay, today=date(2026, 12, 12)), [])                                 # (ten days it may be late)
        self.assertEqual(self.kinds(pay, known=date(2026, 12, 11)), [])                                 # (the bank not asked since)
        self.assertEqual(PY.find(pay, {}, {}, self.TODAY), [])                                          # (... or not known when)
        self.assertEqual(self.kinds(pay, today=date(2027, 3, 1)), [])                                   # (the series has ended)
        self.assertEqual(self.kinds(pay, rent=[t.id for t in pay]), [])                                 # (a lease's)
        for came in (dict(name="Arbeitgeber", amount=1500.0), dict(name="Holding", amount=3200.0), dict(name="Arbeitgeber AG", amount=3000.0, iban="DE1")):
            for t in pay:
                t.counter_iban = came.get("iban", "")
            more = tx(date(2026, 12, 9), came.pop("amount"), purpose="Lohn", account="gbr", **came)
            self.assertEqual(self.kinds(pay + [more]), [], came)
        self.assertEqual(self.kinds(self.monthly([20.0] * 6, last=date(2026, 11, 2))), [])
        self.assertEqual(self.kinds(self.monthly([3200.0] * 3, last=date(2026, 11, 2))), [])
        self.assertEqual(self.kinds(self.monthly([-3200.0] * 6, last=date(2026, 11, 2))), [])

    def test_far_higher_than_ever(self):
        shop = [tx(date(2026, 1, 9) + timedelta(23 * i), -40.0 - i, "Versandhaus", "Bestellung %d" % (1000 + i)) for i in range(12)]
        self.assertEqual(self.kinds(shop + [tx(date(2026, 12, 10), -900.0, "Versandhaus", "Bestellung 2000")]), [("high", 900.0, 51.0)])
        for more in (-150.0, -350.0, 900.0):
            self.assertEqual(self.kinds(shop + [tx(date(2026, 12, 10), more, "Versandhaus", "x")]), [], more)
        self.assertEqual(self.kinds(shop[:5] + [tx(date(2026, 12, 10), -900.0, "Versandhaus", "x")]), [])
        self.assertEqual(sorted(self.kinds(shop + [tx(date(2026, 12, 10), -900.0, "Versandhaus", "Anzahlung"), tx(date(2026, 12, 11), -900.0, "Versandhaus", "Anzahlung")]), reverse=True),
                         [("twice", 900.0, None), ("high", 900.0, 51.0)])                                # (the second: told of once)

    def test_one_you_said_is_fine(self):
        """Out of the list by its key -- a further rise, the next month that stays out: a key of its own."""
        rose = self.monthly([-79.0] * 5 + [-92.5])
        [f] = self.find(rose)
        self.assertEqual(self.find(rose, ok={f["key"]: "2026-12-20"}), [])
        again = rose + [tx(date(2027, 1, 3), -92.5)]
        self.assertEqual(self.find(again, today=date(2027, 1, 5), ok=[f["key"]]), [])
        self.assertNotEqual(self.find(self.monthly([-79.0] * 5 + [-95.0]))[0]["key"], f["key"])
        self.assertEqual(self.find(rose)[0]["key"], f["key"])

    def test_random_payments_that_stand_out(self):
        """Random years of an ordinary account -- regular payments in every rhythm (days shifted by weekends), shops of any amount,
        two contracts of one payee, transfers between payees of one name -- say nothing; one thing put wrong is found, and it alone,
        in any order of the bookings."""
        for seed in F.fuzz_seeds("Zahlungen, die auffallen"):
            with self.subTest(seed=seed), F.case(seed):
                self.random_case(random.Random("payments %d" % seed))

    def random_case(self, rnd):
        today = date(2026, 1, 1) + timedelta(rnd.randint(0, 700))
        names = ["Stromwerk", "Telefon AG", "Verein", "Versicherer", "Gemeinde", "Streaming", "Fitness", "Bausparkasse", "Schule", "Stiftung", "Zeitung", "Wasserwerk"]
        rnd.shuffle(names)
        work = lambda d: d + timedelta(max(0, 7 - d.weekday()) if d.weekday() >= 5 else 0)
        rows, regular = [], []
        for n in range(rnd.randint(2, 9)):
            step = rnd.choice((1, 1, 1, 3, 6, 12)); sign = -1 if rnd.random() < 0.75 else 1
            amount = round(sign * rnd.choice((rnd.uniform(15, 90), rnd.uniform(60, 3000))), 2)
            last = today - timedelta(rnd.randint(0, 24)); count = {1: 14, 3: 6, 6: 4, 12: 4}[step]
            iban = "DE%020d" % n if rnd.random() < 0.6 else ""
            say = lambda d: rnd.choice(("%s %02d/%d", "%s %02d.%d")) % (names[n], d.month, d.year) if rnd.random() < 0.5 else names[n] + " Beitrag"
            run = [tx(work(PY.add_months(last - timedelta(3), -step * i)), amount, names[n], "", iban, account=rnd.choice(("giro", "giro", "gbr")) if n % 2 else "giro") for i in range(count)][::-1]
            for t in run:
                t.purpose = say(t.booking_date)
                t.account_uuid = run[0].account_uuid
            rows += run; regular.append((step, run))
        day = today - timedelta(700)
        while day < today:                                          # shops: any day, any amount within their usual
            day += timedelta(rnd.randint(1, 9))
            if day <= today:
                rows.append(tx(day, -round(rnd.uniform(9, 60), 2), rnd.choice(("Supermarkt", "Tankstelle", "Bäcker")), "Karte %d" % rnd.randint(1, 10 ** 6)))
        mixed = lambda: rnd.sample(rows, len(rows))
        self.assertEqual(self.find(mixed(), today), [])
        what = rnd.choice(("raised", "twice", "missing", "high"))
        out = [(s, r) for s, r in regular if r[0].amount < 0]; inn = [(s, r) for s, r in regular if r[0].amount > 0 and s < 12 and r[0].amount >= 50]
        if what == "raised" and out:
            step, run = rnd.choice(out); was = -run[0].amount
            for t in run[-1:]:
                t.amount = -round(was * rnd.uniform(1.05, 1.4) + 12.5, 2)
            want = [("raised", -run[-1].amount, was)]
        elif what == "missing" and inn:
            step, run = rnd.choice(inn)
            late = {1: 10, 3: 21, 6: 30}[step]
            gone = PY.add_months(run[-1].booking_date, step) + timedelta(late + rnd.randint(1, 45))
            rows = [t for t in rows if t.amount < 0 or any(t is x for x in run)]            # (the others would be late by then too)
            got = self.find(mixed(), gone)
            self.assertEqual([(f["kind"], f["amount"]) for f in got if f["kind"] == "missing"], [("missing", run[-1].amount)])
            self.assertEqual([f for f in self.find(mixed(), PY.add_months(run[-1].booking_date, step) + timedelta(late)) if f["kind"] == "missing"], [])
            return
        elif what == "twice":
            t = rnd.choice([x for x in rows if x.amount <= -10 and (today - x.booking_date).days <= 60])
            again = tx(min(today, t.booking_date + timedelta(rnd.randint(0, 6))), t.amount, t.name, t.purpose, t.counter_iban, account=t.account_uuid)
            rows.append(again); want = [("twice", -t.amount, None)]
        else:
            shop = [t for t in rows if t.name == "Supermarkt" and (today - t.booking_date).days <= 700]
            if len(shop) < 6:
                return
            top = max(-t.amount for t in shop)
            rows.append(tx(today, -round(round(3 * top, 2) + 300, 2), "Supermarkt", "Karte")); want = [("high", round(round(3 * top, 2) + 300, 2), top)]
        self.assertEqual(self.kinds(mixed(), today), want)


if __name__ == "__main__":
    unittest.main()
