"""What Kontor made in MoneyMoney (made.py): when each booking was made, in every order; one deleted there is not proposed again --
and nothing counts as deleted that was not: an account that is not there, a period not read, a booking moved or taken over by you, an
older database of MoneyMoney. All names and amounts made up."""
import copy
import os
import random
import re
import shutil
import sys
import tempfile
import threading
import time
import unittest
from datetime import date, datetime, timedelta
from http.server import ThreadingHTTPServer
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fixtures as F                  # noqa: E402  -- first: Kontor's folders on the search path
import core                           # noqa: E402
import journal                        # noqa: E402
import made                           # noqa: E402
import service                        # noqa: E402
import test_e2e as T                  # noqa: E402
import test_rules as R                # noqa: E402
from i18n import trn                  # noqa: E402
from model import Ledger, Tx, accounts_from_export            # noqa: E402

OFF, OTHER, BANK = "0ff11111-aaaa", "0ff22222-aaaa", "ba331111-bbbb"
WHEN = re.compile(r"\d{4}-\d{2}-\d{2} \d{2}:\d{2}")


def acc(uuid, offline=True):
    raw = F.accounts_raw({})
    like = next(a for a in raw if a["uuid"] == F.uid("ga.vd" if offline else "ga.kk"))
    return dict(copy.deepcopy(like), uuid=uuid, name="Konto " + uuid[:4], indentation=0)


def ledger(txs, accounts=(OFF, OTHER, BANK), since=None):
    led = Ledger(accounts_from_export([acc(u, u != BANK) for u in accounts]), txs)
    if since:
        led.since = since
    return led


def tx(i, mark="", amount=10.0, day=date(2026, 5, 4), account=OFF, text="Zinsen 05/2026", **more):
    return Tx(id=i, account_uuid=account, booking_date=day, value_date=day, amount=amount, currency="EUR", name="Muster",
              purpose=text + (" " + mark if mark else ""), **more)


M1, M2, M3 = "#kontor-zins-2026-05", "#kontor-tx-71", "#kontor-wert-20260504-1"
PAY = tx(900, account=BANK, text="Miete", counter_iban="DE02120300000000202051")


class Look(unittest.TestCase):
    """What a read of MoneyMoney says against what was kept."""

    def seen(self, txs, doc=None, **k):
        return made.look(doc, ledger(txs, **k))

    def test_deleted_is_named_once(self):
        doc, gone = self.seen([PAY, tx(1, M1), tx(2, M2, -5.0)])
        self.assertEqual(gone, []); self.assertEqual(set(made.items(doc)), {OFF + "|" + M1, OFF + "|" + M2})
        again, gone = self.seen([PAY, tx(1, M1), tx(2, M2, -5.0)], doc)
        self.assertEqual((again, gone), (doc, []))                                          # nothing changed: nothing to save
        doc, gone = self.seen([PAY, tx(2, M2, -5.0)], doc)
        self.assertEqual([(e["key"], e["d"], e["a"], e["p"]) for e in gone], [(OFF + "|" + M1, "2026-05-04", 10.0, "Zinsen 05/2026")])
        self.assertEqual(self.seen([PAY, tx(2, M2, -5.0)], doc)[1], [], "named a second time")
        # the first look at all, or a file lost: nothing counts as deleted
        self.assertEqual(self.seen([PAY], None)[1], []); self.assertEqual(self.seen([PAY], {})[1], [])

    def test_what_is_not_deleted(self):
        doc, _ = self.seen([PAY, tx(1, M1)])
        key = OFF + "|" + M1
        cases = {"its account not in this read": ([PAY], dict(accounts=(OTHER, BANK)), True),
                 "before the period read": ([PAY], dict(since=date(2026, 6, 1)), True),
                 "changed there, its mark kept": ([PAY, tx(1, M1, 99.0, date(2026, 5, 9), text="anders")], {}, True),
                 "entered anew with the same mark": ([PAY, tx(55, M1)], {}, True),
                 "its mark taken out: yours now": ([PAY, tx(1)], {}, False),
                 "its mark taken out, another amount": ([PAY, tx(1, amount=11.0)], {}, False),
                 "moved to another account": ([PAY, tx(1, M1, account=OTHER)], {}, False),
                 "a sender wrote the mark into a payment": ([PAY, tx(1, M1), tx(77, M1, account=OFF, booking_text="Lastschrift")], {}, True)}
        for what, (txs, k, kept) in cases.items():
            with self.subTest(what):
                new, gone = self.seen(txs, doc, **k)
                self.assertEqual(gone, []); self.assertEqual(key in made.items(new), kept)
        # ... but its number given to another booking after it: deleted
        for other in (tx(1, M2), tx(1, amount=3.0, day=date(2026, 7, 1)), tx(1, account=BANK, counter_iban="DE02120300000000202051")):
            self.assertEqual([e["key"] for e in self.seen([PAY, other], doc)[1]], [key], other)

    def test_moved_keeps_its_time(self):
        doc = {}
        made.book(doc, [{"account_id": OFF, "tag": M1, "date": "2026-05-04", "amount": 10, "text": "Zinsen " + M1, "time": "2026-06-01 08:15:09"}])
        doc, gone = self.seen([PAY, tx(1, M1)], doc)
        self.assertEqual((made.when(doc, OFF + "|" + M1), gone), ("2026-06-01 08:15:09", []))
        doc, gone = self.seen([PAY, tx(1, M1, account=OTHER)], doc)
        self.assertEqual((made.when(doc, OTHER + "|" + M1), list(made.items(doc)), gone), ("2026-06-01 08:15:09", [OTHER + "|" + M1], []))

    def test_an_older_database_of_moneymoney(self):
        """Restored from a backup: the newest payment of a bank is gone as well -- nothing was deleted by you."""
        doc, _ = self.seen([tx(800, account=BANK, text="alt", counter_iban="X"), PAY, tx(1, M1), tx(901, M2)])
        old = [tx(800, account=BANK, text="alt", counter_iban="X"), tx(1, M1)]
        new, gone = self.seen(old, doc)
        self.assertEqual(gone, []); self.assertEqual([x[:2] for x in new["top"]], [[800, BANK]]); self.assertNotIn(OFF + "|" + M2, made.items(new))
        self.assertEqual([e["key"] for e in self.seen(old[:1], new)[1]], [OFF + "|" + M1])        # from then on as always
        # that bank account itself gone, or more payments since: no older database
        for txs, k in (([tx(1, M1)], dict(accounts=(OFF, OTHER))), ([PAY, tx(950, account=BANK, counter_iban="X"), tx(1, M1)], {})):
            self.assertEqual([e["key"] for e in self.seen(txs, doc, **k)[1]], [OFF + "|" + M2])
        # a payment not booked yet comes and goes: it is no such sign
        doc, _ = self.seen([PAY, tx(990, account=BANK, booked=False), tx(1, M1)])
        self.assertEqual([x[:2] for x in doc["top"]], [[900, BANK]]); self.assertEqual(len(self.seen([PAY], doc)[1]), 1)

    def test_an_older_database_with_payments_fetched_since(self):
        """Restored from a backup, then the banks fetched: other payments stand under the numbers that were lost, more than before."""
        pays = self.PAYS
        old = pays(3, 800, date(2026, 4, 1))
        own = [tx(810 + i, "#kontor-tx-%d" % (70 + i), day=date(2026, 5, 1) + timedelta(days=i)) for i in range(24)]
        doc, _ = self.seen(old + own + [PAY])
        for n in (0, 1, 27, 200):                              # (the lost numbers begin anew at 803)
            new, gone = self.seen(old + pays(n, 803, date(2026, 5, 1)), doc)
            self.assertEqual([e["key"] for e in gone], [], n)
        self.assertEqual(len(self.seen(old + [PAY], doc)[1]), 24)                                  # (the newest payment stands: deleted)
        other = tx(870, account="ba332222-bbbb", amount=-3.0, counter_iban="X")
        doc, _ = self.seen(old + own + [PAY, other], accounts=(OFF, OTHER, BANK, "ba332222-bbbb"))
        self.assertEqual(self.seen(old + pays(200, 803, date(2026, 5, 1)), doc)[1], [], "the newest payment's account not in the backup")

    PAYS = staticmethod(lambda n, first, day: [tx(first + i, account=BANK, amount=-float(i % 7 + 1), day=day + timedelta(days=i), text="Kauf", counter_iban="X") for i in range(n)])

    def test_random_deleted(self):
        """By chance (a job of the night): what counts as deleted, an older database restored or not; Kontor's mirrored bookings
        deleted, some entered by hand instead."""
        for seed in F.fuzz_seeds("In MoneyMoney gelöscht"):
            with self.subTest(seed=seed):
                self.older_or_deleted(random.Random(seed)); self.mirrors_by_hand(random.Random(seed))

    def older_or_deleted(self, rnd):
        """Bookings of Kontor among payments, all seen; then some of Kontor's deleted, or a backup of any moment before restored (what
        came after it gone, the banks fetched anew under the same numbers) -- a booking deleted is named, one lost with payments
        after it never."""
        txs, i = [], 100
        for n in range(rnd.randint(4, 60)):
            i += rnd.randint(1, 4); day = date(2026, 1, 1) + timedelta(days=n)
            txs.append(tx(i, account=BANK, amount=-float(rnd.randint(1, 5)), day=day, text="Kauf", counter_iban="X") if rnd.random() < 0.5 else tx(i, "#kontor-tx-%d" % i, day=day))
        doc, _ = self.seen(txs)
        own, bank = lambda t: t.account_uuid == OFF, lambda t: t.account_uuid == BANK
        if rnd.random() < 0.4:
            deleted = [t for t in txs if own(t) and rnd.random() < 0.3]
            more = self.PAYS(rnd.choice([0, 1, 5]), i + 1, date(2026, 6, 1))
            self.assertEqual({e["i"] for e in self.seen([t for t in txs if t not in deleted] + more, doc)[1]}, {t.id for t in deleted})
            return
        cut = rnd.randint(1, len(txs)); held, lost = txs[:cut], txs[cut:]
        new, gone = self.seen(held + self.PAYS(rnd.choice([0, 1, 5, 80]), held[-1].id + 1, date(2026, 6, 1)), doc)
        self.assertFalse({e["i"] for e in gone} & {t.id for t in lost if own(t) and any(bank(x) and x.id > t.id for x in lost)}, "lost with the backup, taken for deleted")
        self.assertFalse({e["i"] for e in gone} & {t.id for t in held}, "it stands there")
        self.assertEqual(self.seen(held, dict(new, items={k: e for k, e in made.items(new).items()}))[1], [])

    def mirrors_by_hand(self, rnd):
        """Two offline accounts mirrored both ways; of Kontor's bookings some deleted (on the list, "deleted"), some of these entered by
        hand on the same day, some days later: the first a pair, the last a question -- the amount never twice without one."""
        a, b, today = "gb.kap.a", "priv.bet.gb", date(2026, 11, 4)
        cfg = R.company_cfg(companies=[], account_mirrors=[{"a": F.uid(b) + " | B", "b": F.uid(a) + " | A", "from_date": "all"}])
        txs = [F.tx(rnd.choice([a, b]), date(2026, 9, 1) + timedelta(days=rnd.randint(0, 12)), rnd.choice([100.0, -100.0, 250.0, 33.33]), "Ich", "Einlage %d" % n) for n in range(rnd.randint(1, 9))]
        first = R.plan_all(R.booked_ledger(txs), cfg, today)
        names = {F.uid(a): a, F.uid(b): b}
        mine = [(p, F.tx(names[p.account_uuid], p.booking_date, p.amount, p.payee, p.purpose)) for p in first.proposals]
        deleted = [(p, t) for p, t in mine if rnd.random() < 0.5]
        hand, later, missing = [], 0, 0
        for p, t in deleted:
            how = rnd.choice(["same day", "same day", "later", "not"])
            off = rnd.randint(1, 5) if how == "later" else 0
            later += how == "later"; missing += how == "not"
            if how != "not":
                hand.append(F.tx(names[p.account_uuid], p.booking_date + timedelta(days=off), p.amount, "Ich", "von Hand"))
        led = R.booked_ledger(txs + [t for p, t in mine if (p, t) not in deleted] + hand)
        for auto in (False, True):
            res = R.plan_all(led.fork(), dict(cfg, not_book=[{"key": p.key, "how": "deleted"} for p, _ in deleted]), today, auto=auto)
            self.assertFalse({q.key for q in res.proposals} & {p.key for p, _ in deleted}, "deleted, proposed again")
            if not later:
                self.assertEqual([(q.booking_date, q.amount, q.note) for q in res.proposals], [], "entered by hand instead, mirrored back")
            self.assertLessEqual(len(res.proposals), later)
            self.assertEqual([(q.booking_date, q.amount) for q in res.proposals if not q.note], [], "on another day: without a question")

    def test_not_read_back_yet(self):
        """Booked, and before the next sync its mark taken out or moved by you: it stands there -- gone, or another one: deleted."""
        key = OFF + "|" + M1
        doc = {"top": self.seen([PAY])[0]["top"]}
        made.book(doc, [{"account_id": OFF, "tag": M1, "date": "2026-05-04", "amount": 10, "text": "Zinsen 05/2026 " + M1, "time": "2026-06-01 08:15:09"}])
        for txs, n in (([tx(5, M1)], 0), ([tx(5)], 0), ([tx(5, M1, account=OTHER)], 0), ([], 1), ([tx(5, amount=11.0)], 1), ([tx(5, M2)], 1), ([tx(5, account=BANK, counter_iban="X")], 1)):
            self.assertEqual([e["key"] for e in self.seen([PAY] + txs, copy.deepcopy(doc))[1]], [key] * n, txs)

    def test_a_damaged_file_never_stops_it(self):
        for doc in ([], "x", {"items": []}, {"items": {"x": None, OFF + "|" + M1: 5}}, {"items": {OFF + "|" + M1: {}}, "top": "x", "times": 7}, {"items": {OFF + "|" + M2: {"d": "2026-05-04"}}, "top": [["x", 1, 2, 3], [1, None, None, None], 5]},
                    {"items": {OFF + "|" + M2: {"t": None, "d": None, "a": None, "i": None}}, "top": [None]}):
            with self.subTest(str(doc)[:50]):
                try:
                    new, _ = self.seen([PAY, tx(1, M1)], doc)
                except (TypeError, ValueError, AttributeError) as e:
                    self.fail("%s: %s" % (type(e).__name__, e))
                self.assertIn(OFF + "|" + M1, made.items(new))


class When(unittest.TestCase):
    """The times: kept, found in the journal, in a backup -- never guessed; and the list in every order."""

    def test_sorted_by_when_it_was_made(self):
        doc = {}
        rows = [(1, M1, "2026-06-01 08:15:09"), (2, M2, "2026-06-02 07:00:00"), (3, M3, "")]
        made.book(doc, [{"account_id": OFF, "tag": m, "date": "2026-05-04", "amount": 1, "text": "", "time": t} for _, m, t in rows])
        led = ledger([tx(3, M3, day=date(2026, 9, 1)), tx(1, M1, day=date(2026, 1, 2)), tx(2, M2, day=date(2026, 1, 1)), tx(4, "#kontor-gk-9"), tx(5), PAY])
        order = lambda *a: [r["mark"] for r in made.bookings(led, doc, *a)]
        self.assertEqual(order(), [M3, "#kontor-gk-9", M1, M2]); self.assertEqual(order("date", True), order()[::-1])
        self.assertEqual(order("created"), [M2, M1, "#kontor-gk-9", M3])                     # unknown: the oldest, as MoneyMoney got them
        self.assertEqual(order("created", True), order("created")[::-1])
        self.assertEqual([r["created"] for r in made.bookings(led, doc, "created")], ["2026-06-02 07:00", "2026-06-01 08:15", "", ""])
        self.assertEqual({r["mark"]: r["kind"] for r in made.bookings(led)}, {M1: "interest", M2: "repayment", M3: "value", "#kontor-gk-9": "mirror"})
        self.assertEqual(made.bookings(None), [])
        # just written, not read back yet (numbers of Kontor's own, counted down): the newest of the same second
        made.book(doc, [{"account_id": OFF, "tag": "#kontor-tx-%d" % n, "date": "2026-05-04", "amount": 1, "text": "", "time": "2026-06-02 07:00:00"} for n in (80, 81)])
        led = ledger([tx(2, M2), tx(-1, "#kontor-tx-80"), tx(-2, "#kontor-tx-81")])
        self.assertEqual([r["mark"] for r in made.bookings(led, doc, "created")], ["#kontor-tx-81", "#kontor-tx-80", M2])

    def test_from_the_journal_only_what_is_certain(self):
        led = ledger([tx(1, M1), tx(2, M2, -5.0, text="Rate"), tx(3, M3, 7.0, text="Wert"), tx(4, "#kontor-tx-5", 8.0, text="doppelt"), tx(5, "#kontor-tx-6", 8.0, text="doppelt"), tx(6, "#kontor-gk-6", 9.0, text="Tage")])
        row = lambda s, t, d="2026-05-04", a=OFF: {"d": d, "n": "Muster", "s": s, "a": a, "t": t}
        entries = [{"kind": "booking", "time": "2026-05-05 09:01:02", "rows": [row(10.0, "Zinsen 05/2026")]},
                   {"kind": "booking", "time": "2026-05-06 10:00:00", "until": "2026-05-06 10:09:00", "rows": [row(-5.0, "Rate"), row(8.0, "doppelt")]},
                   {"kind": "booking", "time": "2026-05-07 23:59:00", "until": "2026-05-08 00:04:00", "rows": [row(9.0, "Tage")]},
                   {"kind": "booking", "time": "2026-05-08 08:00:00", "rows": [row(7.0, "Wert")]}, {"kind": "booking", "time": "2026-05-09 08:00:00", "rows": [row(7.0, "Wert")]},
                   {"kind": "by_hand", "time": "2026-05-09 08:00:00", "rows": [row(-5.0, "Rate")]}, {"kind": "booking", "time": "kaputt", "rows": [row(10.0, "Zinsen 05/2026")]}, None, {"kind": "booking"}]
        # one entry; one over several minutes (the day); over midnight, named twice, two alike: unknown
        self.assertEqual(made.from_journal(entries, led), {OFF + "|" + M1: "2026-05-05 09:01:02", OFF + "|" + M2: "2026-05-06"})
        doc, _ = made.look(None, led, made.from_journal(entries, led))
        self.assertEqual({k.split("|")[1]: e["t"] for k, e in made.items(doc).items()},
                         {M1: "2026-05-05 09:01:02", M2: "2026-05-06", M3: "", "#kontor-tx-5": "", "#kontor-tx-6": "", "#kontor-gk-6": ""})

    def test_a_backup_brings_times_never_deletions(self):
        there = {"items": {OFF + "|" + M1: {"t": "2026-05-05 09:01:02", "d": "2026-05-04", "a": 10.0, "p": "Zinsen", "i": 1},
                           OTHER + "|" + M2: {"t": "2026-05-06", "d": "2026-05-04", "a": 1, "p": "", "i": 0},
                           OFF + "|" + M3: {"t": "", "d": "2026-05-04", "a": 1.5, "p": "", "i": 3}}}
        self.assertTrue(made.backup_form(there))
        # onto an empty Kontor: what is not in MoneyMoney was never seen there -- not deleted; the rest gets its time
        doc = made.restored(None, there)
        self.assertEqual(made.items(doc), {})
        doc, gone = made.look(doc, ledger([PAY, tx(1, M1)], accounts=(OFF, BANK)))
        self.assertEqual((gone, made.when(doc, OFF + "|" + M1)), ([], "2026-05-05 09:01:02"))
        doc, gone = made.look(doc, ledger([PAY, tx(1, M1), tx(9, M2, account=OTHER)]))          # (that account came later)
        self.assertEqual((gone, made.when(doc, OTHER + "|" + M2)), ([], "2026-05-06")); self.assertNotIn("times", doc)
        # beside what is known here: that stays, only an unknown time is filled in
        here, _ = made.look({"items": {OFF + "|" + M1: {"t": "2026-07-01 01:01:01", "d": "2026-05-04", "a": 10.0, "p": "", "i": 1}}}, ledger([PAY, tx(1, M1), tx(3, M3)]))
        got = made.restored(here, dict(there, items=dict(there["items"], **{OFF + "|" + M3: {"t": "2026-05-09", "d": "2026-05-04", "a": 1.5, "p": "", "i": 3}})))
        self.assertEqual([made.when(got, OFF + "|" + m) for m in (M1, M3)], ["2026-07-01 01:01:01", "2026-05-09"]); self.assertEqual(got["top"], here["top"])
        good = there["items"][OFF + "|" + M1]
        for bad in ([], {}, {"items": []}, {"items": {"x": good}}, {"items": {OFF + "|x": good}}, {"items": {"|" + M1: good}}, *(
                {"items": {OFF + "|" + M1: dict(good, **b)}} for b in ({"t": "gestern"}, {"t": None}, {"d": "2026-02-30"}, {"d": 5}, {"a": True}, {"a": 1e99}, {"a": float("nan")}, {"a": "1"}, {"i": 1.5}, {"i": True}, {"p": 7}))):
            self.assertFalse(made.backup_form(bad), bad)


class Deleted(unittest.TestCase):
    """The real service over MoneyMoney's stand-in: booked, deleted there, not proposed again -- until you say so."""

    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="kontor-made-")
        self.addCleanup(shutil.rmtree, self.dir, ignore_errors=True)
        self.store = F.new_store(self.dir)
        self.store.save("config.json", T.config_for_test(os.path.join(self.dir, "Belege"))); self.store.save("state.json", dict(T.ALL_NEW))
        T.reset_mock(); T.patch_today()
        self.app = T.App(self.store, self.dir, bridge_factory=T.MockBridge)
        self.t0 = datetime.now().strftime("%Y-%m-%d %H:%M")
        self.assertEqual(self.app.do_run(False, True)["status"], "ok")

    def tearDown(self):
        with self.app.rebuild_cv:
            self.app.rebuild_cv.wait_for(lambda: not self.app.rebuild_running and not self.app.rebuild_pending, timeout=60)

    def booked(self, kind=""):
        return [t for t in T.MockBridge.state["txs"] if "#kontor-" + kind in (t.get("purpose") or "")]

    def day(self, t):
        return T.mm_bridge.local_date(t["bookingDate"]).isoformat()

    def key(self, t):
        return t["accountUuid"] + "|" + made.TAG_RE.search(t["purpose"]).group(0)

    def delete(self, *txs):
        for t in txs:
            T.MockBridge.state["txs"].remove(t)
            a = next(a for a in T.MockBridge.state["accounts"] if a["uuid"] == t["accountUuid"])
            a["balance"][0][0] = round(a["balance"][0][0] - t["amount"], 2)

    def put(self, *txs):
        for t in txs:
            T.MockBridge.state["txs"].append(t)
            a = next(a for a in T.MockBridge.state["accounts"] if a["uuid"] == t["accountUuid"])
            a["balance"][0][0] = round(a["balance"][0][0] + t["amount"], 2)

    def held(self):
        return {x["key"]: x for x in self.app.config.get("not_book") or []}

    def rows(self, res):
        return {p["key"] for p in res.get("proposals") or []} if res.get("dry_run") else set()

    def test_every_booking_names_when(self):
        doc = self.store.load(made.FILE)
        self.assertEqual(set(made.items(doc)), {self.key(t) for t in self.booked()})
        for by in ("date", "created"):
            for r in made.bookings(self.app.ledger, doc, by):
                self.assertRegex(r["created"], WHEN); self.assertGreaterEqual(r["created"], self.t0)
        with open(self.store.path(made.FILE), "rb") as f:
            self.assertNotIn(b"Annuit", f.read(), "in the data folder only encrypted")
        # read back from MoneyMoney and synced again: the same times
        self.app.do_run(False, True); self.app.do_run(True, True)
        self.assertEqual({k: e["t"] for k, e in made.items(self.store.load(made.FILE)).items()}, {k: e["t"] for k, e in made.items(doc).items()})

    def test_deleted_is_not_proposed_again(self):
        """Fully automatic and with approval, any kind; said once; taken off the list it is proposed again and booked anew."""
        for auto in (True, False):
            for kind in ("tx-", "zins-", "wert-"):
                with self.subTest(auto=auto, kind=kind):
                    self.app.config["dry_run"] = not auto
                    t = self.booked(kind)[0]
                    key = self.key(t)
                    self.delete(t)
                    res = self.app.do_run(not auto, True)
                    self.assertNotIn(key, self.rows(res)); self.assertNotIn(key, {self.key(x) for x in self.booked()})
                    e = self.held()[key]
                    self.assertEqual((e["how"], e["date"], e["amount"], e["kind"]), ("deleted", self.day(t), t["amount"], made.kind_of(key.split("|")[1])))
                    self.assertTrue(e["account"]); self.assertTrue(e["text"]); self.assertNotIn("#kontor-", e["text"])
                    note = trn("s_n_geloescht_nicht_wieder", 1)
                    self.assertEqual(res["waits"][0], note); self.assertNotIn(note, res["warnings"])
                    res = self.app.do_run(not auto, True)
                    self.assertNotIn(note, res["waits"], "said a second time"); self.assertNotIn(key, self.rows(res))
                    # proposed again: waits for approval, never booked by itself; approved, it stands there with its new time
                    self.assertEqual(service.restore_bookings(self.app, [key]), 1)
                    res = self.app.do_run(not auto, True)
                    if kind == "wert-" and auto:                              # (the next adjustment made it up already: nothing is missing)
                        self.assertNotIn(key, self.held())
                        self.delete(*[x for x in self.booked("wert-") if x["accountUuid"] == t["accountUuid"]]); self.put(t)
                        self.app.do_run(True, True); self.app.config["not_book"] = []
                    else:
                        self.assertIn(key, self.rows(res)); self.assertNotIn(key, {self.key(x) for x in self.booked()})
                        self.app.do_run(False, True, approve={p["key"]: {"shown": p["amount"]} for p in res["proposals"]})
                        self.assertIn(key, {self.key(x) for x in self.booked()})
                        self.assertRegex(made.when(self.store.load(made.FILE), key), WHEN)
                    self.assertEqual(self.held(), {})
                    self.assertEqual(len({self.key(x) for x in self.booked()}), len(self.booked()), "a booking twice")

    def test_the_value_of_a_participation_stays_right(self):
        """A value adjustment deleted: not proposed on its day, the next one makes it up -- the balance is what it should be."""
        t = self.booked("wert-")[0]
        self.delete(t)
        self.app.do_run(False, True)
        self.assertIn(self.key(t), self.held())
        balance = lambda: next(a["balance"][0][0] for a in T.MockBridge.state["accounts"] if a["uuid"] == t["accountUuid"])
        off = balance()
        later = type("Later", (T._FixedDate,), {"today": classmethod(lambda cls: T.TODAY + timedelta(days=3))})
        self.put(F.tx("ga.kk" if t["accountUuid"] == F.uid("priv.bet.ga") else "gb.kk", T.TODAY + timedelta(days=2), 1000.0, "Mieter", "Miete", ""))
        with mock.patch.object(core, "date", later), mock.patch.object(service, "date", later):
            self.app.do_run(False, True)
        self.assertAlmostEqual(balance(), off + t["amount"] + 1000 * 0.4, 2)

    def test_back_again_or_taken_over_it_leaves_the_list(self):
        t = self.booked("zins-")[0]
        self.delete(t); self.app.do_run(False, True)
        self.assertEqual(list(self.held()), [self.key(t)])
        when = self.held()[self.key(t)]["since"]
        self.put(t); res = self.app.do_run(False, True)                       # ⌘Z in MoneyMoney
        self.assertEqual((self.held(), self.rows(res)), ({}, set())); self.assertTrue(when)
        t["purpose"] = made.TAG_RE.sub("", t["purpose"])                      # its mark taken out: your own booking now, not a deleted one
        self.app.do_run(False, True)
        self.assertEqual(self.held(), {})

    def test_what_you_turned_down_stays_yours(self):
        """"Gelöschte wieder vorschlagen" takes only those; and many deleted at once never push out what you turned down."""
        t = self.booked("zins-")
        mine = {"key": F.uid("ga.vd") + "|#kontor-zins-2025-01", "since": "2026-01-01 10:00", "date": "2025-01-31", "amount": -1.0}
        with service.RULES_LOCK:
            self.app.save_config(dict(copy.deepcopy(self.app.config), not_book=[mine]))
        self.delete(*t[:3]); res = self.app.do_run(False, True)
        self.assertEqual(res["waits"][0], trn("s_n_geloescht_nicht_wieder", 3))
        self.assertEqual(len(self.held()), 4)
        self.assertEqual(service.restore_deleted(self.app), 3); self.assertEqual(list(self.held()), [mine["key"]])
        cfg = core.merged_config(dict(self.app.config, not_book=[mine] + [{"key": "%s|#kontor-tx-%d" % (OFF, n), "how": "deleted"} for n in range(6000)]))
        self.assertEqual((len(cfg["not_book"]), cfg["not_book"][0]["key"], cfg["not_book"][-1]["key"]), (5001, mine["key"], OFF + "|#kontor-tx-5999"))

    def test_book_today_after_deleting_todays(self):
        """"Heute buchen" is a newer word than the adjustment of today you deleted: it books today again."""
        self.app.config["companies"][0].update(cycle="monthly"); area = self.app.config["companies"][0]["area"]
        key = lambda: [self.key(t) for t in self.booked("wert-") if t["accountUuid"] == F.uid("priv.bet.ga")]
        t = next(t for t in self.booked("wert-") if t["accountUuid"] == F.uid("priv.bet.ga"))
        self.assertEqual(self.day(t), T.TODAY.isoformat())
        soll = next(a["balance"][0][0] for a in T.MockBridge.state["accounts"] if a["uuid"] == t["accountUuid"])          # (today's value: just adjusted to it)
        self.delete(t); self.app.do_run(False, True)
        self.assertEqual((key(), self.key(t) in self.held()), ([], True))
        code, r = self.app.book_today(area, soll)
        self.assertEqual((code, r.get("started")), (202, True), r)
        end = time.time() + 60
        while self.app.running and time.time() < end:
            time.sleep(0.01)
        self.assertEqual(key(), [self.key(t)]); self.assertRegex(made.when(self.store.load(made.FILE), self.key(t)), WHEN)
        self.app.do_run(False, True); self.assertEqual(self.held(), {}, "there again")

    def test_nothing_deleted_when_something_goes_wrong(self):
        t = self.booked("zins-")[0]
        self.delete(t)
        with mock.patch.object(made, "look", side_effect=RuntimeError("x")):
            self.assertEqual(self.app.do_run(False, True)["status"], "ok")
        self.assertEqual((self.held(), self.key(t) in {self.key(x) for x in self.booked()}), ({}, False))          # (it waits for you as something older, never booked by itself)
        # a full disk while the register is saved: the decision stands, the sync goes on
        real = self.store.save

        def full(name, obj):
            if name == made.FILE:
                raise OSError(28, "No space left on device")
            real(name, obj)
        with mock.patch.object(self.store, "save", side_effect=full):
            self.assertEqual(self.app.do_run(False, True)["status"], "ok")
        self.assertIn(self.key(t), self.held())
        self.assertEqual(self.app.do_run(False, True)["status"], "ok"); self.assertEqual(len(self.held()), 1)

    def test_an_older_state_of_moneymoney(self):
        """Its backup restored: what is missing then waits for approval again, nothing is held back."""
        old = copy.deepcopy(T.MockBridge.state)
        last = max(self.booked("tx-"), key=lambda t: t["id"])
        T.MockBridge.state["txs"].append(F.tx("priv.giro", T.TODAY, -12.0, "Kiosk", "Zeitung")); self.app.do_run(False, True)
        T.MockBridge.state.update(accounts=old["accounts"], txs=[t for t in old["txs"] if t["id"] != last["id"]])
        res = self.app.do_run(False, True, full=True)
        self.assertEqual(self.held(), {}); self.assertIn(self.key(last), self.rows(res))

    def test_replaced_by_hand(self):
        """Kontor's booking deleted and entered by hand instead (no mark): it counts as before -- nothing more is booked or proposed for
        it, fully automatically and with approval, whatever its kind; proposed again, neither."""
        for auto in (True, False):
            for kind in ("tx-", "zins-", "wert-"):
                with self.subTest(auto=auto, kind=kind):
                    self.app.config.update(dry_run=not auto, not_book=[])
                    t = self.booked(kind)[-1]; n = len(T.MockBridge.state["txs"])
                    self.delete(t)
                    self.put(dict(t, id=t["id"] + 500000, purpose=made.TAG_RE.sub("", t["purpose"]).strip(" ·")))
                    for again in (False, True):
                        res = self.app.do_run(not auto, True)
                        self.assertEqual((self.rows(res), len(T.MockBridge.state["txs"])), (set(), n), res.get("proposals"))
                        if not again:
                            service.restore_deleted(self.app)

    def test_interest_after_a_deleted_repayment(self):
        """The interest is worked out from the debt as MoneyMoney has it: the repayment you deleted is not in it. Proposed again and
        booked, the interest booked meanwhile no longer fits -- said, with the right amount."""
        self.app.config["loans"][0]["interest"]["model"] = "remaining_debt_monthly"
        self.app.config["dry_run"] = True
        self.delete(*self.booked("zins-"))
        t = self.booked("tx-")[0]
        self.delete(t); self.app.do_run(True, True)
        self.assertEqual(service.restore_bookings(self.app, [k for k in self.held() if "zins" in k]) > 0, True)
        res = self.app.do_run(True, True)
        self.assertNotIn(self.key(t), self.rows(res)); self.assertTrue([k for k in self.rows(res) if "zins" in k])
        self.app.do_run(False, True, approve={p["key"]: {"shown": p["amount"]} for p in res["proposals"]})
        self.assertFalse([w for w in self.app.do_run(True, True)["warnings"] if "passen nicht mehr" in w])
        service.restore_bookings(self.app, [self.key(t)])
        res = self.app.do_run(True, True); self.assertIn(self.key(t), self.rows(res))
        self.app.do_run(False, True, approve={p["key"]: {"shown": p["amount"]} for p in res["proposals"]})
        self.assertTrue([w for w in self.app.do_run(True, True)["warnings"] if "passen nicht mehr" in w])

    def test_a_damaged_register_loses_no_entry_of_the_journal(self):
        t = self.booked("zins-")[0]
        self.delete(t); self.app.do_run(False, True); service.restore_bookings(self.app, [self.key(t)])
        res = self.app.do_run(True, True)
        with open(self.store.path(made.FILE), "wb") as f:
            f.write(b"kaputt")
        count = lambda: sum(len(e.get("rows") or []) for e in self.store.load(journal.FILE)["entries"] if e["kind"] == "booking")
        n = count()
        self.assertEqual(self.app.do_run(False, True, approve={p["key"]: {"shown": p["amount"]} for p in res["proposals"]})["status"], "ok")
        self.assertEqual(count(), n + len(res["proposals"]))

    def test_a_backup_from_before_brings_nothing_deleted_back(self):
        """With approval as well: what you deleted in MoneyMoney since stays on the list; ✕ and what the file holds as before."""
        gone, mine = {"key": OFF + "|" + M1, "how": "deleted", "since": "2026-05-05 10:00"}, {"key": OFF + "|" + M2, "since": "2026-05-05 10:00"}
        file = {"key": OFF + "|" + M3, "since": "2026-01-01 10:00"}
        for dry, want in ((True, [M3, M1]), (False, [M3, M1, M2])):
            cur = core.merged_config(dict(self.app.config, dry_run=dry, not_book=[gone, mine]))
            cfg = service.restored_config(cur, {"dry_run": dry, "not_book": [file, dict(gone, since="x")]})
            self.assertEqual([x["key"].split("|")[1] for x in cfg["not_book"]], want)
        # a file changed by hand: what the page could not show is left out
        cfg = core.merged_config(dict(self.app.config, not_book=[dict(gone, since=5, text=True, amount="x", date=7, account="Konto")]))
        self.assertEqual(cfg["not_book"], [{"key": gone["key"], "how": "deleted", "account": "Konto"}])

    def test_a_booking_moneymoney_made_after_all_has_its_time(self):
        """No answer in time, booked all the same: its time is when Kontor sent it."""
        t = self.booked("tx-")[0]
        self.delete(t); self.app.do_run(False, True); service.restore_bookings(self.app, [self.key(t)])
        res = self.app.do_run(True, True); real = T.MockBridge.add_transaction

        def late(bridge, *a, **k):
            real(bridge, *a, **k); raise service.MoneyMoneyError("no answer in time")
        with mock.patch.object(T.MockBridge, "add_transaction", late):
            self.assertEqual(self.app.do_run(False, True, approve={self.key(t): {"shown": next(p["amount"] for p in res["proposals"] if p["key"] == self.key(t))}})["status"], "error")
        before = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        self.app.do_run(False, True)
        at = made.when(self.store.load(made.FILE), self.key(t))
        self.assertRegex(at, WHEN); self.assertLessEqual(at, before); self.assertGreaterEqual(at[:16], self.t0); self.assertEqual(self.held(), {})

    def test_times_of_before_from_the_journal(self):
        """The first sync of this version: times the journal still knows, none made up -- and what is missing already stays proposed."""
        one = self.booked("zins-")[0]
        self.store.save(made.FILE, {}); os.remove(self.store.path(made.FILE))
        self.delete(one)
        res = self.app.do_run(False, True)
        self.assertEqual(self.held(), {}); self.assertIn(self.key(one), self.rows(res))
        times = [r["created"] for r in made.bookings(self.app.ledger, self.store.load(made.FILE), "created")]
        entry, = [e for e in self.store.load(journal.FILE)["entries"] if e["kind"] == "booking"][:1]
        self.assertTrue(any(times)); self.assertLessEqual({x[:10] for x in times if x}, {entry["time"][:10], T.TODAY.isoformat()})


class Asked(unittest.TestCase):
    """Over HTTP and on the page."""

    @classmethod
    def setUpClass(cls):
        cls.dir = tempfile.mkdtemp(prefix="kontor-made-")
        cls.store = F.new_store(cls.dir)
        cls.store.save("config.json", T.config_for_test(os.path.join(cls.dir, "Belege"))); cls.store.save("state.json", dict(T.ALL_NEW))
        T.reset_mock(); T.patch_today()
        cls.app = T.App(cls.store, cls.dir, bridge_factory=T.MockBridge); cls.app.do_run(False, True); cls.app.rebuild_report(wait=True)
        cls.srv = ThreadingHTTPServer(("127.0.0.1", 0), T.make_handler(cls.app)); threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        cls.base = "http://127.0.0.1:%d" % cls.srv.server_address[1]

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown(); shutil.rmtree(cls.dir, ignore_errors=True)

    def test_sorted_on_the_page_and_all_deleted_proposed_again(self):
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            self.skipTest("playwright fehlt")
        doc = self.store.load(made.FILE); keys = sorted(made.items(doc))
        rnd = random.Random(5)
        for n, k in enumerate(keys):                                          # made on different days, one at an unknown time
            doc["items"][k]["t"] = "" if n == 0 else (datetime(2026, 11, 1, 8, 0) + timedelta(hours=rnd.randrange(200))).strftime("%Y-%m-%d %H:%M:%S")
        self.store.save(made.FILE, doc)
        want = {way: [r["mark"] for r in made.bookings(self.app.ledger, doc, "created", way == "asc")] for way in ("asc", "desc")}
        marks = "[...document.querySelectorAll('.bk-made tbody tr:not(.bk-g) td:last-child')].map(x => x.textContent)"
        with sync_playwright() as p:
            b = p.chromium.launch(); pg = b.new_page(viewport={"width": 1360, "height": 900}); errors = []
            pg.on("pageerror", lambda e: errors.append(str(e)))
            pg.goto(self.base + "/#bookings")
            pg.fill("#login-pw", "sehr-geheimes-passwort"); pg.fill("#login-pw2", "sehr-geheimes-passwort"); pg.click("#login-btn"); T.wait_shell(pg); T.quiet(pg)
            pg.wait_for_selector(".bk-made")
            self.assertEqual(pg.get_attribute(".bk-made th:first-child", "aria-sort"), "descending")          # by booking day at first
            for way in ("desc", "asc"):
                pg.click('.bk-made .th-sort[data-sort="created"]')
                T.until(pg, "document.querySelector('.bk-made th:nth-child(2)').getAttribute('aria-sort') === '%sending'" % way)
                self.assertEqual(pg.evaluate(marks), want[way])
                self.assertEqual(pg.evaluate("document.activeElement.dataset.sort"), "created")
            self.assertEqual(pg.locator(".bk-made tbody tr:first-child td:nth-child(2)").inner_text(), "–")     # unknown: said so, the oldest
            self.assertIn("nicht bekannt", pg.get_attribute(".bk-made tbody tr:first-child td:nth-child(2) span", "title"))
            pg.reload(); T.wait_shell(pg); T.quiet(pg); pg.wait_for_selector(".bk-made")
            self.assertEqual(pg.evaluate(marks), want["asc"], "the order is kept on this device")
            # the iPhone: both headings, the time in the second line, nothing wider than the screen
            pg.set_viewport_size({"width": 390, "height": 844}); T.until(pg, "!!document.querySelector('.bk-made .bk-l2')"); T.quiet(pg)
            self.assertEqual(pg.locator(".bk-made .th-sort").count(), 2); self.assertIn("angelegt", pg.locator(".bk-made").inner_text())
            self.assertLessEqual(pg.evaluate("document.documentElement.scrollWidth - innerWidth"), 0)
            pg.click('.bk-made .th-sort[data-sort="date"]'); T.until(pg, "BOOK.sort.by === 'date'"); T.quiet(pg)
            # unfolded, a booking of a group stays at two lines: made at another time than the rest, it says so in the first
            pg.evaluate("document.querySelectorAll('.bk-made .disc[aria-expanded=false]').forEach(d => d.click())"); T.quiet(pg)
            rows = pg.evaluate("[...document.querySelectorAll('.bk-made tr[data-in]')].map(r => [r.dataset.in, r.offsetHeight, /\\d:\\d\\d/.test(r.querySelector('.bk-l1').textContent)])")
            self.assertTrue(rows); self.assertLessEqual(max(h for _, h, _ in rows), 50); self.assertTrue(any(said for _, _, said in rows))
            # the Mac out of reach, an order this device never kept: the page stays, in one it has; no other to choose meanwhile
            pg.evaluate("""() => { window.API = api; OFFLINE.mode = true; bkSortBy('created');
                api = async (p, ...a) => { if (p.startsWith('/api/runs?')) throw new Error('nicht gespeichert'); const r = await API(p, ...a); OFFLINE.mode = true; return r; }; return route(); }""")
            T.until(pg, "BOOK.sort.by === 'date' && !!document.querySelector('.bk-made .th-sort:disabled')")
            self.assertEqual(pg.locator(".bk-made .th-sort:not(:disabled)").count(), 0)
            pg.evaluate("() => { api = window.API; OFFLINE.mode = false; return route(); }"); T.until(pg, "!!document.querySelector('.bk-made .th-sort:not(:disabled)')"); T.quiet(pg)
            # deleted in MoneyMoney: under "Nicht gebucht", said so; all of them proposed again with one click
            txs = T.MockBridge.state["txs"]
            for t in [t for t in txs if "#kontor-zins-" in (t.get("purpose") or "")][:3]:
                txs.remove(t); a = next(a for a in T.MockBridge.state["accounts"] if a["uuid"] == t["accountUuid"]); a["balance"][0][0] = round(a["balance"][0][0] - t["amount"], 2)
            self.app.config["dry_run"] = True; self.app.do_run(True, True)
            for w in (390, 1360):
                pg.set_viewport_size({"width": w, "height": 900}); pg.evaluate("route()"); T.quiet(pg)
                pg.wait_for_selector("#nb-list"); self.assertIn("3 Buchungen in MoneyMoney gelöscht", pg.inner_text("[data-ex='bookings.notes']"))
                if pg.get_attribute("#nb-list", "open") is None:
                    pg.click("#nb-list summary")
                self.assertEqual(pg.locator("#nb-list .pill", has_text="in MoneyMoney gelöscht").count(), 3)
                self.assertLessEqual(pg.evaluate("document.documentElement.scrollWidth - innerWidth"), 0)
            pg.click("#re-book-all"); T.until(pg, "!document.querySelector('#nb-list')", )
            self.assertEqual(self.app.config["not_book"], []); self.assertEqual(errors, [])
            b.close()


if __name__ == "__main__":
    unittest.main()
