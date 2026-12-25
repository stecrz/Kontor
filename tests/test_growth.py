"""How the work grows with the data: twice as many bookings may take a good twice as many steps, never four times as many (ROADMAP,
"4. Gesellschaften": fast with hundreds of thousands of bookings). Steps are counted, not timed -- the same number on any
machine and under any load: Python's own (each function begun, each turn of a loop, each call; sys.monitoring) and, for what
C does in one call (sorted, sum, set, dict …), as many as the call was given. What is measured in seconds, on a world of
100,000 bookings and with the pages: .claude/tools/tempo.py.

Three worlds each time, every one with twice the bookings of the one before (tests/large_world.py, small): as many days, or as
many bookings a day. What the second doubling adds is held against what the first one added -- the fixed part of the work (the
accounts, the properties, the page) cannot hide what grows too fast."""
import itertools
import os
import random
import sys
import threading
import time
import unittest
from collections import Counter
from datetime import date, timedelta
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
__import__("program")  # the program's parts on the path (src/<area>/), also when run alone
import categorize  # noqa: E402
import data_worlds as D  # noqa: E402
import fixtures as F  # noqa: E402
import service  # noqa: E402
import test_data_worlds as T  # noqa: E402
from large_world import LargeWorld, requests  # noqa: E402
from model import Account, Ledger, Tx  # noqa: E402

TOOL = 4                                                            # (sys.monitoring's numbers 0 to 2 and 5 have names: debuggers, coverage)
WHOLE = {sorted, sum, min, max, any, all, list, tuple, set, frozenset, dict, Counter}      # C reads all of what these are given
MOST = 2.6                                                          # the second doubling adds at most this many times the steps of the
                                                                    # first (as the data: 2; sorted: a little more; every pair: 4)
FREE = 100_000                                                      # fewer steps than this for all of it: nobody waits for them


def steps(fn):
    """(what fn returns, the steps it took -- in every thread)"""
    m, ev, n = sys.monitoring, sys.monitoring.events, itertools.count()
    big = [0]

    def one(*_):
        next(n)

    def call(code, offset, what, arg0):
        next(n)
        try:
            if what in WHOLE and hasattr(arg0, "__len__"):
                big[0] += len(arg0)
        except TypeError:                                           # (not hashable)
            pass
    def settled():
        """Until what was begun in the background is through (the cache on the disk ...): counted all of it or nothing, never as much
        as the machine happened to get done meanwhile."""
        for t in threading.enumerate():
            if t.name.startswith("kontor-") and t is not threading.current_thread():
                t.join(600)
    settled()
    m.use_tool_id(TOOL, "steps")
    try:
        for e, f in ((ev.PY_START, one), (ev.PY_RESUME, one), (ev.JUMP, one), (ev.CALL, call)):
            m.register_callback(TOOL, e, f)
        m.set_events(TOOL, ev.PY_START | ev.PY_RESUME | ev.JUMP | ev.CALL)
        try:
            out = fn()
            settled()
        finally:
            m.set_events(TOOL, 0)
    finally:
        m.free_tool_id(TOOL)
    return out, next(n) + big[0]


class Grown:
    """Kontor on one size of the world: a sync done, the report built, signed in -- then each stage counted from the state a
    change leaves behind (one more booking read, one assigned: what was kept from before is out of date)."""

    def __init__(self, bookings, months, seed=1):
        self.w = LargeWorld(bookings, months, seed=seed, small=True)
        self.r = T.Running(self.w)
        self.app = self.r.app
        self.app.price_refresh_soon = lambda: None                  # (nothing goes out)
        self.quiet()
        ds = self.app.dataset()
        self.info = {"today": self.w.today.isoformat(), "areas": list(ds["areas"]), "account": D.uid("h0.kk0"),
                     "accounts": [a["uuid"] for a in self.w.accounts if not a["group"]], "properties": [p["id"] for p in self.app.config["real_estate"]]}

    def quiet(self):
        a = self.app
        with a.rebuild_cv:
            a.rebuild_cv.wait_for(lambda: not a.rebuild_running and not a.rebuild_pending, timeout=600)
        while a._warm_on or a._warm_due:
            time.sleep(0.002)

    def held(self, on):
        """The background waits (on) while a stage is counted: what follows it is a stage of its own."""
        for k in ("request_rebuild", "warm_categories"):
            if on:
                setattr(self.app, k, lambda *a, **k: None)
            else:
                self.app.__dict__.pop(k, None)

    def stages(self):
        """{stage: steps}"""
        a, out = self.app, {}

        def count(name, fn):
            got, out[name] = steps(fn)
            return got
        self.held(True)
        try:
            a.do_run(False, False)                                  # (what the first sync booked by rule: read back)
            a._rebuild_now()
            count("sync, nothing new", lambda: a.do_run(False, False, full=False))
            count("sync, everything read again", lambda: a.do_run(False, False, full=True))
            count("report, nothing new", a._rebuild_now)
            self.w.add("h0.kk0", self.w.today, -100.5, "Neuer Händler", "Rechnung")
            count("sync, one new", lambda: a.do_run(False, False, full=False))
            count("report, one new", a._rebuild_now)
            count("categorise: open and suggestions", lambda: service.open_category_items(a, None, None, None, 300, None, None, ""))
            count("categorise: rules proposed", lambda: a.rule_proposals(categorize.load(a.store)))
            count("categorise: doubts", lambda: service.category_doubts(a))
            t = next(t for t in reversed(a.ledger.txs) if t.category_path.startswith("Betrieb"))
            count("one assigned", lambda: service.assign_categories(a, [t.id], "Betrieb / Energie", "auto"))
            count("report, one assigned", a._rebuild_now)
            for path in requests(self.info):
                name = path.split("?")[0] + "".join(" " + x.split("=")[0] for x in path.partition("?")[2].split("&") if x)
                while name in out:
                    name += " (another)"
                code, _ = count(name, lambda: self.r.call(path, raw=True))
                assert code == 200, (path, code)
        finally:
            self.held(False)
        return out

    def close(self):
        self.r.close()


def counted(bookings, months, seed=1):
    # (a counterparty's amounts are split by its latest 2,000 bookings: as many steps for each of its bookings until it has
    # that many -- here reached at the smallest size already)
    with mock.patch.object(categorize, "STUMP_TEXTS", 60):
        g = Grown(bookings, months, seed)
        try:
            return g.stages()
        finally:
            g.close()


def too_fast(a, b, c):
    """The stages whose steps grow faster than the data -- a, b, c: counted, each with twice the data of the one before."""
    # (a first doubling that adds next to nothing says nothing: taken as an eighth of all of it at least -- so what adds less than a third
    # with twice the data is never too fast)
    return {k: (a[k], b[k], c[k]) for k in a if c[k] > FREE and c[k] - b[k] > MOST * max(b[k] - a[k], b[k] / 8)}


def grows_too_fast(sizes, seed=1):
    """The stages too fast over three sizes -- [(bookings, months), ...], each twice the one before -- and over the next one too:
    what makes the first step up small by chance (which counterparties are large enough by now) does not go on, what pairs
    every booking with every other does."""
    got = [counted(n, m, seed) for n, m in sizes[:3]]
    bad = too_fast(*got)
    if bad:
        got.append(counted(*sizes[3], seed))
        again = too_fast(*got[1:])
        bad = {k: v + (got[3][k],) for k, v in bad.items() if k in again}
    return bad


class Growth(unittest.TestCase):
    def test_counting(self):
        """What counts as a step, and that a pair loop is found -- beside a fixed part ten times its size."""
        rows = {n: list(range(n)) for n in (100, 200, 400)}
        once = {n: steps(lambda: [x + 1 for x in rows[n]])[1] for n in rows}
        self.assertTrue(100 <= once[100] <= 130 and 400 <= once[400] <= 430, once)
        self.assertTrue(400 <= steps(lambda: sorted(rows[400]))[1] <= 430)                  # (in one call of C: as many as it was given)
        self.assertEqual(steps(lambda: sorted(rows[400]))[0], rows[400])

        def pairs(n):
            for _ in range(2_000_000 // 10):
                pass
            return sum(1 for x in rows[n] for y in rows[n] if x == y)
        got = [{"pairs": steps(lambda: pairs(n))[1], "once": steps(lambda: [x for x in rows[n] for _ in range(300)])[1]} for n in rows]
        self.assertEqual(list(too_fast(*got)), ["pairs"])

    def test_one_booking_of_a_large_counterparty(self):
        """Auffällig: whether one booking's category makes sense takes as many steps however many bookings its counterparty has
        (a payment service, a wholesaler: thousands) -- its past is counted once, not anew for each booking without it."""
        def asked(n):
            d0 = date(2026, 1, 1)
            acc = {"giro": Account(uuid="giro", name="Giro", type="Giro", group=False, indentation=0, balance=0.0, currency="EUR", iban="DE00")}
            cats = ["Werbung"] * 19 + ["Reisekosten"]
            L = Ledger(acc, [Tx(id=i + 1, account_uuid="giro", booking_date=d0 + timedelta(i % 300), value_date=None, amount=-10.0 - i % 97, currency="EUR",
                                name="Zahlungsdienst Mittelland", purpose="Sammelbuchung", category_path=cats[i % 20], counter_iban="DE02120300000000202051")
                             for i in range(n)])
            h = categorize.Hints(categorize.empty(), L, {"giro": "1"})
            odd = [t for t in L.txs if t.category_path == "Reisekosten"]
            self.assertEqual(categorize.doubt_of(h, odd[0], "Reisekosten")["category"], "Werbung")
            return steps(lambda: [categorize.doubt_of(h, t, "Reisekosten") for t in odd[-10:]])[1]
        with mock.patch.object(categorize, "STUMP_TEXTS", 60):
            few, many = asked(500), asked(8000)
        self.assertLess(many, 1.5 * few)

    def test_twice_the_bookings_a_day(self):
        self.assertEqual(grows_too_fast([(2000 * 2 ** i, 24) for i in range(4)]), {})

    def test_twice_the_time(self):
        self.assertEqual(grows_too_fast([(3000 * 2 ** i, 24 * 2 ** i) for i in range(4)]), {})

    def test_random_growth(self):
        """At night: other worlds, larger ones, over other times."""
        for seed in F.fuzz_seeds("Große Datenmengen · Wachstum", "KONTOR_GROWTH_SEEDS", 0, []):
            with self.subTest(seed=seed), F.case(seed):
                rnd = random.Random(seed)
                n, m, longer = rnd.choice((3000, 5000, 9000, 15000)), rnd.randrange(12, 30), rnd.random() < 0.5
                got = grows_too_fast([(n * k, m * k if longer else m) for k in (1, 2, 4, 8)], seed)
                self.assertEqual(got, {}, "seed %d: %d bookings over %d months, then twice and four times as many%s"
                                 % (seed, n, m, ", over as many times the months" if longer else ""))


if __name__ == "__main__":
    unittest.main()
