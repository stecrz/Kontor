"""What Kontor points out by itself under "Offen" (reminders.py): VAT returns due, fixed rates that end, each with its switch.
(The plan's bank balance below zero: test_cashflow.test_random_plans_add_up; random worlds through the service:
test_data_worlds.check_reminders; the page: test_e2e.test_hints_of_the_overview.)"""
import copy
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

    class Kept:
        """The store as far as the wrong sign-ins need it: closed until opened, and a disk that may fail."""
        def __init__(self, **files):
            self.files, self.is_open, self.full, self.writes = files, True, False, 0

        def load(self, name, default=None):
            return copy.deepcopy(self.files.get(name, default))

        def update(self, name, fn, default=None):
            if self.full:
                raise OSError("disk full")
            d = self.load(name, default); fn(d); self.files[name] = d; self.writes += 1

        def delete(self, name):
            self.files.pop(name, None)

    def rows(self, tries):
        return {"away" if x["away"] else "mac": x["count"] for x in tries.told()}

    def test_wrong_sign_ins(self):
        t, st = self.NOW, self.Kept(); T = SF.Tries(st)
        for i in range(4):
            T.wrong("127.0.0.1", False, t + i * 60)
        self.assertEqual((T.told(), st.writes), ([], 0))                                       # (too few: nothing said, nothing written)
        T.wrong("127.0.0.1", False, t + 240)
        self.assertEqual(T.told(), [{"kind": "tries", "away": False, "count": 5, "at": t + 240, "last": "2026-12-25 09:04"}])
        self.assertEqual(st.files[SF.FILE], {"tries": {"mac": {"times": [t + i * 60 for i in range(5)], "more": 0}}})          # kept at once, no sign-in needed
        # a row once told goes on until it is confirmed, however late the next; a right sign-in does not end it; a new start knows it
        T.right("127.0.0.1", False); T.wrong("127.0.0.1", False, t + 9e5); self.assertEqual((self.rows(T), self.rows(SF.Tries(st))), ({"mac": 6}, {"mac": 6}))
        # a slip a day before starts no row
        T = SF.Tries(self.Kept())
        for i in range(4):
            T.wrong("x", True, t + i)
        T.wrong("x", True, t + 90000); self.assertEqual((T.told(), len(T._rows["away"])), ([], 1))

    def test_a_right_sign_in_speaks_for_its_own_place(self):
        """Signing in at the Mac says nothing about tries from elsewhere: four there, a sign-in at the Mac, one more -- told."""
        T = SF.Tries(self.Kept())
        for i in range(4):
            T.wrong("100.64.0.9", True, self.NOW + i); T.wrong("127.0.0.1", False, self.NOW + i)
        T.right("::1", False); T.right("100.64.0.7", True)                                     # (the Mac's slips gone, those of the other device not)
        T.wrong("127.0.0.1", False, self.NOW + 9); T.wrong("100.64.0.9", True, self.NOW + 9); self.assertEqual(self.rows(T), {"away": 5})
        T = SF.Tries(self.Kept())
        for i in range(4):
            T.wrong("100.64.0.9", True, self.NOW + i)
        T.right("100.64.0.9", True); T.wrong("100.64.0.9", True, self.NOW + 9); self.assertEqual(T.told(), [])
        # two devices: each one's own slips go with its own sign-in, whatever the other did meanwhile
        T = SF.Tries(self.Kept()); T.wrong("100.64.0.7", True, self.NOW)
        for i in range(3):
            T.wrong("100.64.0.9", True, self.NOW + 9 * i + 1); T.right("100.64.0.9", True)
        T.wrong("100.64.0.9", True, self.NOW + 60); self.assertEqual((T.told(), len(T._rows["away"])), ([], 2))

    def test_told_is_told_after_a_new_start_whatever_lies_between(self):
        """A right sign-in takes one's own slip out of the middle: a day or more lies between two of the rest then. Told so before a
        new start of the service, told so after it (night of 3.18.398: the row was gone, or shorter)."""
        T = SF.Tries(st := self.Kept())
        for who, at in (("a", 0), ("a", 60), ("b", 80000), ("a", 150000), ("a", 150060)):
            T.wrong(who, True, self.NOW + at)
            if who == "b":
                later = lambda: T.right("b", True)
        T._rows["away"].pop(); later(); T.wrong("a", True, self.NOW + 150060); T.wrong("a", True, self.NOW + 150120)
        self.assertEqual((self.rows(T), self.rows(SF.Tries(st))), ({"away": 5}, {"away": 5}))
        many = {"away": {"times": [self.NOW + i * 2 * SF.DAY for i in range(SF.MANY + 7)], "more": 3}}      # (longer than Kontor writes it)
        T = SF.Tries(self.Kept(**{SF.FILE: {"tries": many}})); self.assertEqual((self.rows(T), len(T._rows["away"])), ({"away": SF.MANY + 10}, SF.MANY))

    def test_only_those_shown_are_confirmed(self):
        T = SF.Tries(st := self.Kept()); go = lambda n, at: [T.wrong("100.64.0.9", True, at + i) for i in range(n)]
        go(5, self.NOW); shown = T.told()[0]; go(6, self.NOW + 60)
        self.assertEqual((T.mine(True, shown["at"]), self.rows(T)), (5, {"away": 6}))
        self.assertEqual((T.mine(True, shown["at"]), self.rows(T)), (0, {"away": 6}))          # the same page in another window: what stands there now is new
        now = T.told()[0]; self.assertEqual((T.mine(False, now["at"]), T.mine(True, now["at"]), T.told(), st.files[SF.FILE]), (0, 6, [], {"tries": {}}))
        go(5, self.NOW + 90); now = T.told()[0]; go(2, self.NOW + 99)
        self.assertEqual((T.mine(True, now["at"]), T.told()), (5, [])); T.right("100.64.0.7", True)
        go(3, self.NOW + 120); self.assertEqual(self.rows(T), {"away": 5})                     # two that came after it count on
        # two windows with different looks: the one showing more never takes away what came after it
        T = SF.Tries(self.Kept()); go(6, self.NOW); a = T.told()[0]; go(5, self.NOW + 60); b = T.told()[0]
        self.assertEqual((T.mine(True, a["at"]), self.rows(T)), (6, {"away": 5})); go(3, self.NOW + 120)
        self.assertEqual((T.mine(True, b["at"]), T.told(), len(T._rows["away"])), (5, [], 3)); go(2, self.NOW + 180); self.assertEqual(self.rows(T), {"away": 5})
        for odd in ((None, 1.0), (True, "1"), (True, None), (True, True), (1, 1.0)):
            with self.assertRaises(ValueError):
                T.mine(*odd)

    def test_before_anyone_signed_in_and_a_disk_that_fails(self):
        """Closed: they count in memory, what was kept before is added once the data are open. A write that fails harms nothing."""
        t = self.NOW; st = self.Kept(**{SF.FILE: {"backup": "2026-01-02", "tries": {"mac": {"times": [t - 9e6 + i for i in range(5)], "more": 2}}}})
        kept = lambda: st.files[SF.FILE]["tries"]["mac"]["more"] + len(st.files[SF.FILE]["tries"]["mac"]["times"])
        st.is_open = False; T = SF.Tries(st)
        for i in range(3):
            T.wrong("127.0.0.1", False, t + i * 90000)
        self.assertEqual((T.told(), st.writes), ([], 0)); st.is_open = True; T.right("127.0.0.1", False)
        self.assertEqual((self.rows(T), kept(), st.files[SF.FILE]["backup"]), ({"mac": 10}, 10, "2026-01-02"))
        st.full = True
        with self.assertLogs("kontor", "WARNING"):
            T.wrong("127.0.0.1", False, t + 3e5)
        self.assertEqual((self.rows(T), kept()), ({"mac": 11}, 10))
        st.full = False; T.right("127.0.0.1", False); self.assertEqual(kept(), 11)                                          # (made up for)
        T.forget(); self.assertEqual((T.told(), st.files), ([], {})); T.wrong("127.0.0.1", False, t); self.assertEqual((T.told(), st.files), ([], {}))
        # the data open and nobody signed in to Kontor itself (the demo): written then, a new start knows them
        st = self.Kept(); st.is_open = False; T = SF.Tries(st)
        for i in range(6):
            T.wrong("127.0.0.1", False, t + i)
        st.is_open = True; T.opened(); self.assertEqual(self.rows(SF.Tries(st)), {"mac": 6})
        # the file cannot be read at the sign-in: nothing lost, the next look adds what stands in it
        st = self.Kept(**{SF.FILE: {"tries": {"mac": {"times": [t - 99.0] * 7, "more": 0}, "away": {"times": [t - 99.0] * 12, "more": 0}}}}); st.is_open = False; T = SF.Tries(st)
        T.wrong("127.0.0.1", False, t); st.is_open = True
        with unittest.mock.patch.object(st, "load", side_effect=OSError("busy")), self.assertLogs("kontor", "WARNING"):
            T.right("127.0.0.1", False)
        self.assertEqual(self.rows(T), {"mac": 7, "away": 12}); self.assertEqual(self.rows(SF.Tries(st)), {"mac": 7, "away": 12})
        for odd in ("x", 5, [], {"mac": 5}, {"mac": {"times": ["5"] * 5, "more": 0}}, {"mac": {"times": [t] * 5}}, {"mac": {"times": [t] * 5, "more": -1}}, {"mac": {"times": [], "more": 9}}, {"away": {"times": [t] * 3, "more": 0}}):
            T = SF.Tries(self.Kept(**{SF.FILE: {"tries": odd}})); T.wrong("127.0.0.1", False, t); self.assertEqual(T.told(), [], odd)
        many = SF.Tries(self.Kept())
        for i in range(1500):
            many.wrong("127.0.0.1", False, t + i)
        self.assertEqual((self.rows(many), len(many._rows["mac"])), ({"mac": 1500}, 200)); shown = many.told()[0]; many.wrong("127.0.0.1", False, t + 2000)
        self.assertEqual((many.mine(False, shown["at"]), many.told()), (1500, []))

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
        """Random wrong and right sign-ins at the Mac and on two devices, confirmations with more coming in meanwhile, new starts of the
        service: told and kept is what a list by hand says; random Macs: each line has its reason."""
        for seed in F.fuzz_seeds("Sicherheitslage"):
            with self.subTest(seed=seed), F.case(seed):
                rnd = random.Random(seed)
                # counted against a list by hand: tries at the Mac and from two devices, sign-ins, confirmations, new starts (open or not yet)
                at, st = self.NOW - 1e7, self.Kept(); T = SF.Tries(st)
                hand = {"mac": [], "away": []}               # [when, from where] of each row
                for _ in range(rnd.randint(0, 60)):
                    at += rnd.choice((5, 600, 80000, 90000)) * rnd.uniform(0.5, 1.5)
                    where = rnd.choice(("127.0.0.1", "127.0.0.1", "100.64.0.7", "100.64.0.9")); o = "mac" if where == "127.0.0.1" else "away"
                    what = rnd.choices(("wrong", "right", "mine", "start"), (10, 1, 1, 1))[0]
                    if what == "wrong":
                        if len(hand[o]) < SF.LEAST and hand[o] and at - hand[o][-1][0] >= SF.DAY:
                            hand[o] = []
                        hand[o].append((at, where)); T.wrong(where, o == "away", at)
                    elif what == "right":
                        if len(hand[o]) < SF.LEAST:
                            hand[o] = [x for x in hand[o] if x[1] != where]
                        T.right(where, o == "away")
                    elif what == "mine" and len(hand[o]) >= SF.LEAST:
                        shown = [x for x in T.told() if x["away"] == (o == "away")][0]; more = rnd.randint(0, 7)
                        n, hand[o] = len(hand[o]), [(at + 1 + i, where) for i in range(more)]
                        for i in range(more):
                            T.wrong(where, o == "away", at + 1 + i)
                        self.assertEqual((T.mine(o == "away", shown["at"]), shown["count"]), (n, n)); at += 8
                    elif what == "start":                    # what was too little to tell is gone with the service
                        T = SF.Tries(st); hand = {k: v if len(v) >= SF.LEAST else [] for k, v in hand.items()}
                    self.assertEqual(self.rows(T), {k: len(v) for k, v in hand.items() if len(v) >= SF.LEAST})
                    self.assertEqual({k: v["more"] + len(v["times"]) for k, v in (st.files.get(SF.FILE) or {}).get("tries", {}).items()}, self.rows(T))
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

    def test_paid_twice_with_something_else_of_that_amount(self):
        """Another payment of the same amount between the two hides nothing; two different ones long ago make nothing usual; and an
        income that is as high every month is no refund (night of 3.18.398) -- one from the payee, or from anyone who never paid that before, is."""
        D = date(2026, 12, 14)
        bill = lambda day, purpose="Rechnung 4711-20889", **kw: tx(day, -238.0, "Dachdecker Muster", purpose, **kw)
        two = [bill(D - timedelta(5)), bill(D)]
        self.assertEqual(self.kinds(two + [bill(D - timedelta(2), "Rechnung 4711-30000")]), [("twice", 238.0, None)])
        self.assertEqual(self.kinds(two + [bill(date(2026, 5, 4), "Karte 11111"), bill(date(2026, 5, 9), "Karte 22222")]), [("twice", 238.0, None)])
        salary = self.monthly([238.0] * 8, last=date(2026, 12, 12), name="Mieterin Beispiel", purpose="Miete")
        self.assertEqual(self.kinds(two + salary), [("twice", 238.0, None)])
        self.assertEqual(self.kinds(two + salary + [tx(D + timedelta(3), 238.0, "Dachdecker Muster", "zurück")]), [])
        self.assertEqual(self.kinds(two + salary + [tx(D + timedelta(3), 238.0, "Zahlungsdienst", "Erstattung")]), [])
        self.assertEqual(self.kinds(two + [tx(D - timedelta(200), 238.0, "Dachdecker Muster", "zurück"), tx(D + timedelta(3), 238.0, "Dachdecker Muster", "zurück")]), [])
        # two courses by turns, each its number: that is how it is with this payee
        self.assertEqual(self.kinds([bill(D - timedelta(7 * i), "Kurs %d" % (10001 + i % 2)) for i in range(12)]), [])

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
        day, cards = today - timedelta(700), set()
        while day < today:                                          # shops: any day, any amount within their usual
            day += timedelta(rnd.randint(1, 9))
            if day <= today:
                spent, shop, card = -round(rnd.uniform(9, 60), 2), rnd.choice(("Supermarkt", "Tankstelle", "Bäcker")), rnd.randint(1, 10 ** 6)
                while card in cards:                                # (each its own number: one of five digits twice, a year apart, is a yearly contract -- rightly told as risen)
                    card += 1
                cards.add(card); rows.append(tx(day, spent, shop, "Karte %d" % card))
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
