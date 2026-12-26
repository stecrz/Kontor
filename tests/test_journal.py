"""Protokoll -> Aktionen (journal.py): what Kontor did -- categories entered and taken back, bookings, rules switched, with the
assistant's changes among them --, each once, with what set it off; never in the plain-text log, never stopping the action."""
import json
import os
import random
import shutil
import sys
import tempfile
import threading
import unittest
from datetime import datetime, timedelta
from http.server import ThreadingHTTPServer
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import program                        # noqa: E402,F401  -- Kontor's folders on the search path
import fixtures as F                  # noqa: E402
import journal                        # noqa: E402
import service                        # noqa: E402
import test_e2e as T                  # noqa: E402

NOW = datetime(2026, 5, 4, 12, 0, 0)
GIRO, KASSE = "11111111-aaaa", "22222222-bbbb"


def entered(n, new="Wohnen / Miete", rule="", first=1):
    return [dict({"id": first + i, "new": new, "old": "", "t": [GIRO, "2026-05-%02d" % (1 + i % 28), -100 * (i + 1), "Laden %d" % i]},
                 **({"r": rule} if rule else {})) for i in range(n)]


class Entries(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="kontor-journal-")
        self.addCleanup(shutil.rmtree, self.dir, ignore_errors=True)
        self.store = F.new_store(self.dir)

    def kept(self):
        return (self.store.load(journal.FILE, {}) or {}).get("entries") or []

    def note(self, entries, at=NOW):
        journal.note(self.store, entries, at)

    def test_one_entry_per_category_and_cause(self):
        got = journal.categories(entered(2) + entered(1, "Umbuchung", first=5) + entered(3, rule="ab12", first=9), rule_name={"ab12": "Bäckerei Blum"}.get)
        self.assertEqual([(e["kind"], e["by"], e["title"], e["n"], e.get("rule")) for e in got],
                         [("category", "you", "Wohnen / Miete", 2, None), ("category", "you", "Umbuchung", 1, None), ("category", "rule", "Wohnen / Miete", 3, "Bäckerei Blum")])
        self.assertEqual(got[0]["rows"][1], {"d": "2026-05-02", "n": "Laden 1", "s": -2.0, "a": GIRO})
        # taken back: always your click; named by what was taken away, and what stands there again
        gone = [dict(w, old="Wohnen / Miete", new=n) for w, n in zip(entered(4, rule="ab12"), ("Unkategorisiert", "Unkategorisiert", "Umbuchung", ""))]
        back = journal.categories(gone, back=True, rule_name={"ab12": "Bäckerei Blum"}.get, none="Unkategorisiert")
        self.assertEqual([(e["kind"], e["by"], e["title"], e["to"], e["n"], "rule" in e) for e in back],
                         [("category_back", "you", "Wohnen / Miete", "", 3, False), ("category_back", "you", "Wohnen / Miete", "Umbuchung", 1, False)])

    def test_what_goes_on_is_one_entry_what_comes_later_another(self):
        for k in range(4):                                # entered part by part
            self.note(journal.categories(entered(20, first=1 + 20 * k)), NOW + timedelta(minutes=9 * k))
        self.note(journal.categories(entered(1, "Umbuchung")), NOW + timedelta(minutes=28))
        self.note(journal.categories(entered(1)), NOW + timedelta(minutes=30))                                       # (another in between: still the same)
        got = self.kept()
        self.assertEqual([(e["title"], e["n"], e["time"], e.get("until")) for e in got],
                         [("Wohnen / Miete", 81, "2026-05-04 12:00:00", "2026-05-04 12:30:00"), ("Umbuchung", 1, "2026-05-04 12:28:00", None)])
        self.assertEqual(len(got[0]["rows"]), journal.ROWS)
        self.note(journal.categories(entered(1)), NOW + timedelta(minutes=41))
        self.note(journal.categories(entered(1), back=True), NOW + timedelta(minutes=41))
        self.note(journal.rule("off", "Laden", "Umbuchung") + journal.rule("on", "Laden", "Umbuchung"), NOW + timedelta(minutes=41))
        self.note(journal.rule("off", "Laden", "Umbuchung"), NOW + timedelta(minutes=41))                             # each switch its own
        self.note(journal.categories(entered(1)), NOW - timedelta(days=1))                                            # (the clock set back: never joined)
        self.assertEqual([e["kind"] for e in self.kept()], ["category", "category", "category", "category_back", "rule", "rule", "rule", "category"])

    def test_bookings_with_their_sum(self):
        row = {"date": "2026-05-01", "counterparty": "Alpha GbR", "amount": -10.1, "account_id": KASSE, "text": "Tilgung · #kontor-tx-20260501-1"}
        self.note(journal.bookings([row, dict(row, amount=30.35)], auto=True)); self.note(journal.bookings([row], auto=False))
        self.note(journal.bookings([], auto=False))
        self.note(journal.by_hand({"account": KASSE, "date": "2026-05-02", "amount": 12.5, "name": " Laden\n Nord ", "purpose": "x" * 500, "category": ""}))
        a, b, c = self.kept()
        self.assertEqual((a["by"], a["n"], a["sum"], a["rows"][0]), ("auto", 2, 20.25, {"d": "2026-05-01", "n": "Alpha GbR", "s": -10.1, "a": KASSE, "t": "Tilgung"}))
        self.assertEqual((b["by"], b["n"], b["sum"]), ("you", 1, -10.1))
        self.assertEqual((c["kind"], c["sum"], c["rows"][0]["n"], len(c["rows"][0]["t"])), ("by_hand", 12.5, "Laden Nord", journal.TEXT))

    def test_each_booking_by_hand_is_its_own(self):
        """Two within ten minutes were one entry: the first one's name with the sum of both, the second nowhere to be seen."""
        for k, (name, amount) in enumerate((("Miete", 100.0), ("Strom", -30.0))):
            self.note(journal.by_hand({"account": KASSE, "date": "2026-05-04", "amount": amount, "name": name}), NOW + timedelta(minutes=5 * k))
        self.assertEqual([(e["n"], e["sum"], [r["n"] for r in e["rows"]]) for e in self.kept()], [(1, 100.0, ["Miete"]), (1, -30.0, ["Strom"])])

    def test_no_sum_over_two_currencies(self):
        rows = [{"date": "2026-05-01", "counterparty": "A", "amount": a, "account_id": acc} for a, acc in ((10, GIRO), (20, KASSE), (5, GIRO))]
        got = journal.bookings(rows, True, {GIRO: "EUR", KASSE: "USD"}.get)
        self.assertEqual([(e.get("c"), e["n"], e["sum"]) for e in got], [(None, 2, 15), ("USD", 1, 20)])
        for x in (got, journal.by_hand({"account": KASSE, "date": "2026-05-02", "amount": 12.5, "name": "A"}, "USD")):
            self.note(x)
        seen = journal.view(self.store, {GIRO: ("Giro", "EUR"), KASSE: ("Dollarkonto", "USD")})
        self.assertEqual([(e["kind"], e.get("c"), e["rows"][0].get("c"), e["rows"][0]["account"]) for e in seen],
                         [("by_hand", "USD", "USD", "Dollarkonto"), ("booking", "USD", "USD", "Dollarkonto"), ("booking", None, None, "Giro")])

    def test_the_newest_are_kept(self):
        with mock.patch.object(journal, "KEEP", 5):
            for k in range(9):
                self.note(journal.categories(entered(1, "Kategorie %d" % k)), NOW + timedelta(hours=k))
        self.assertEqual([e["title"] for e in self.kept()], ["Kategorie %d" % k for k in range(4, 9)])

    def test_a_damaged_file_is_put_aside_a_full_disk_costs_only_the_entry(self):
        self.note(journal.categories(entered(1)))
        with open(self.store.path(journal.FILE), "wb") as f:
            f.write(b"no journal")
        self.store._cache.clear()
        aside = lambda: len([n for n in os.listdir(self.dir) if n.startswith(journal.FILE) and "damaged" in n])
        self.assertEqual([(e["kind"], e["by"]) for e in journal.view(self.store, {})], [("anew", "kontor")])          # the page says so, no error
        self.note(journal.categories(entered(2)))
        self.assertEqual([(e["kind"], e["n"]) for e in self.kept()], [("anew", 1), ("category", 2)]); self.assertEqual(aside(), 1)
        for k, bad in enumerate(({"entries": "x"}, [1], "x")):                                                       # another form: as good as damaged
            self.store.save(journal.FILE, bad)
            self.note(journal.categories(entered(1)))
            self.assertEqual([e["kind"] for e in self.kept()], ["anew", "category"], bad); self.assertEqual(aside(), 2 + k)
        self.store.save(journal.FILE, {"entries": [1, None, {"kind": "category"}, {"kind": "else", "n": 1}]})         # odd entries in it: passed over
        self.note(journal.categories(entered(1)))
        self.assertEqual(self.kept()[-1]["n"], 1); self.assertEqual(len(journal.view(self.store, {})), 2)
        with self.assertLogs("kontor.journal", "WARNING") as said:                                                    # what goes wrong while it is made: only the entry
            self.note(lambda: journal.by_hand({"account": KASSE, "amount": "Laden"}))
        self.assertNotIn("Laden", " ".join(said.output))
        with mock.patch.object(self.store, "save", side_effect=OSError(28, "No space left on device")), self.assertLogs("kontor.journal", "WARNING") as said:
            self.note(journal.categories(entered(1)))
        self.assertNotIn("Laden", " ".join(said.output))

    def test_a_damaged_file_is_put_aside_once_whoever_comes_first(self):
        for k in range(10):
            with self.subTest(k):
                self.damaged_for_eight(k + 1)

    def damaged_for_eight(self, times):
        with open(self.store.path(journal.FILE), "wb") as f:
            f.write(b"no journal")
        go, n = threading.Barrier(8), []

        def one(k):
            go.wait()
            journal.view(self.store, {}) if k % 2 else journal.note(self.store, journal.rule("on", "Regel %d" % k, "Umbuchung"))
            n.append(k)
        ts = [threading.Thread(target=one, args=(k,)) for k in range(8)]
        for t in ts:
            t.start()
        for t in ts:
            t.join(30)
        self.assertEqual(sorted(n), list(range(8)))
        self.assertEqual(len([x for x in os.listdir(self.dir) if x.startswith(journal.FILE) and "damaged" in x]), times)
        self.assertEqual((self.kept()[0]["kind"], sorted(e["rule"] for e in self.kept()[1:])), ("anew", ["Regel %d" % k for k in (0, 2, 4, 6)]))

    def test_the_page_newest_first_with_the_assistant_among_them(self):
        self.note(journal.categories(entered(1)), NOW)
        self.note(journal.rule("new", "Laden", "Umbuchung"), NOW + timedelta(minutes=30))
        more = [{"id": "x", "time": "2026-05-04 12:10:00", "kind": "event", "title": "Buchung", "state": "undone"}, "no entry"]
        got = journal.view(self.store, {GIRO: ("Haushaltskonto", "EUR")}, more)
        self.assertEqual([(e["kind"], e.get("change")) for e in got], [("rule", None), ("assistant", "event"), ("category", None)])
        self.assertEqual(got[2]["rows"][0]["account"], "Haushaltskonto")
        self.assertNotIn(GIRO, json.dumps(got))
        self.assertEqual(journal.view(self.store, {})[1]["rows"][0]["account"], "")           # an account that is gone
        # a category or booking of its card: listed as what came of it, not twice -- only what is older than the journal still as the card
        cards = [{"id": str(k), "time": t, "kind": kind, "title": "Karte"} for k, (t, kind) in enumerate((
            ("2026-05-04 11:59:58", "category"), ("2026-05-04 12:20:00", "book"), ("2026-05-04 12:20:00", "hold"), ("2026-05-03 09:00:00", "book")))]
        self.assertEqual([(e["time"][:16], e.get("change")) for e in journal.view(self.store, {}, cards)],
                         [("2026-05-04 12:30", None), ("2026-05-04 12:20", "hold"), ("2026-05-04 12:00", None), ("2026-05-03 09:00", "book")])
        self.store.save(journal.FILE, {})
        self.assertEqual(len(journal.view(self.store, {}, cards)), 4)

    def test_any_order_of_actions_adds_up(self):
        """Nightly: random actions at random times -- what the entries count is what happened, per category and cause, whatever was
        joined; never more rows than counted, the newest last."""
        for seed in F.fuzz_seeds("journal", fixed_default=40):
            with self.subTest(seed=seed):
                rnd, at = random.Random("journal %d" % seed), NOW
                self.store.save(journal.FILE, {})
                want, total, hands = {}, 0.0, 0
                for _ in range(rnd.randint(1, 60)):
                    at += timedelta(seconds=rnd.choice((0, 1, 30, 590, 601, 4000)))
                    kind = rnd.choice(("category", "category", "category_back", "booking", "by_hand", "rule"))
                    if kind == "by_hand":
                        hands += 1
                    if kind.startswith("category"):
                        ws = [w for _ in range(rnd.randint(1, 3)) for w in entered(rnd.randint(1, 40), rnd.choice(("Wohnen / Miete", "Umbuchung", "")), rnd.choice(("", "r1", "r2")))]
                        ws = [dict(w, old="Alt" if kind == "category_back" else "") for w in ws]
                        es = journal.categories(ws, kind == "category_back", lambda r: {"r1": "Laden"}.get(r, ""))
                        for w in ws:
                            k = ("category_back", "you", "Alt", w["new"]) if kind == "category_back" else (kind, "rule" if w.get("r") else "you", w["new"], None)
                            want[k] = want.get(k, 0) + 1
                    elif kind == "rule":
                        es, k = journal.rule(rnd.choice(("new", "on", "off")), "Laden", "Umbuchung"), ("rule", "you", "Umbuchung", None)
                        want[k] = want.get(k, 0) + 1
                    else:
                        cents = [rnd.randint(-10 ** 9, 10 ** 9) for _ in range(rnd.randint(1, 40) if kind == "booking" else 1)]
                        auto = rnd.random() < 0.5
                        es = journal.bookings([{"date": "2026-05-01", "counterparty": "A", "amount": c / 100, "account_id": KASSE} for c in cents], auto) if kind == "booking" \
                            else journal.by_hand({"account": KASSE, "date": "2026-05-01", "amount": cents[0] / 100, "name": "A"})
                        k = (kind, "auto" if auto and kind == "booking" else "you", None, None)
                        want[k] = want.get(k, 0) + len(cents); total += sum(cents)
                    self.note(es, at)
                got, kept = {}, self.kept()
                for e in kept:
                    k = (e["kind"], e["by"], e.get("title"), e.get("to"))
                    got[k] = got.get(k, 0) + e["n"]
                    self.assertLessEqual(len(e["rows"]) if e["kind"] != "rule" else 0, min(e["n"], journal.ROWS))
                self.assertEqual(got, want)
                self.assertEqual(sum(e["kind"] == "by_hand" for e in kept), hands)                 # ... each by hand to be seen
                self.assertEqual(sum(round(e.get("sum", 0) * 100) for e in kept), round(total))
                self.assertEqual([e["time"] for e in kept], sorted(e["time"] for e in kept))
                shown = [e.get("until") or e["time"] for e in journal.view(self.store, {})]
                self.assertEqual(shown, sorted(shown, reverse=True))


class Happened(unittest.TestCase):
    """The real service over MoneyMoney's stand-in: what it does is in the journal once, and nowhere it should not be."""

    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="kontor-journal-")
        self.addCleanup(shutil.rmtree, self.dir, ignore_errors=True)
        self.store = F.new_store(self.dir)
        self.store.save("config.json", T.config_for_test(os.path.join(self.dir, "Belege"))); self.store.save("state.json", dict(T.ALL_NEW))
        T.reset_mock(); T.patch_today()
        logs = self.assertLogs(level="DEBUG"); self.said = logs.__enter__(); self.addCleanup(logs.__exit__, None, None, None)
        self.app = T.App(self.store, self.dir, bridge_factory=T.MockBridge)
        self.app.do_run(False, True)
        self.settle()

    def settle(self):
        for _ in range(4):
            with self.app.rebuild_cv:
                self.app.rebuild_cv.wait_for(lambda: not self.app.rebuild_running and not self.app.rebuild_pending, timeout=60)
            self.assertTrue(self.app.writing_done())

    def entries(self):
        return (self.store.load(journal.FILE, {}) or {}).get("entries") or []

    def shop(self):
        return sorted(t.id for t in self.app.ledger.txs if t.name == "Baumarkt")

    def test_a_run_a_category_a_rule_and_all_of_it_taken_back(self):
        booked = [t for t in T.MockBridge.state["txs"] if "#kontor-" in (t.get("purpose") or "")]
        first, = self.entries()                          # the first run booked by itself (dry_run off, no approval)
        self.assertEqual((first["kind"], first["by"], first["n"], first["sum"]), ("booking", "auto", len(booked), round(sum(t["amount"] for t in booked), 2)))
        self.assertNotIn("#kontor-", json.dumps(first))
        ids, cat = self.shop(), "Vermietung / Parkweg / Hausgeld"
        service.assign_categories(self.app, ids[:2], cat); self.settle()
        self.assertEqual([(e["kind"], e["by"], e["title"], e["n"]) for e in self.entries()[1:]], [("category", "you", cat, 2)])
        p = next(x for x in self.app.rules_view()["proposals"] if x["category"] == cat)
        rid = self.app.rule_change({"add": p["key"], "sig": p["auto"]["sig"]})["id"]; self.settle()
        self.assertEqual([(e["kind"], e.get("what"), e["by"], e["n"], e.get("rule")) for e in self.entries()[2:]],
                         [("rule", "new", "you", 1, "Baumarkt"), ("category", None, "rule", len(ids) - 2, "Baumarkt")])
        self.assertEqual(service.undo_written(self.app, ids[2:4], [])["undone"], 2); self.settle()
        self.assertEqual([(e["kind"], e["by"], e["title"], e["to"], e["n"]) for e in self.entries()[4:]], [("category_back", "you", cat, "", 2)])
        for _ in range(2):                               # (off once more: nothing happened)
            self.app.rule_change({"id": rid, "on": False})
        self.app.rule_change({"id": rid, "remove": True}); self.settle()
        self.assertEqual([e.get("what") for e in self.entries()[-3:]], [None, "off", "removed"])
        with self.assertRaises(ValueError):              # refused: nothing happened, nothing noted
            self.app.rule_change({"id": "ffffffffffff", "on": False})
        n = len(self.entries())
        self.app.do_run(False, True); self.settle()
        self.assertEqual(len(self.entries()), n, "a sync without news")
        self.assertNotIn("Baumarkt", "\n".join(self.said.output), "the plain-text log names no one")
        with open(self.store.path(journal.FILE), "rb") as f:
            self.assertNotIn(b"Baumarkt", f.read(), "in the data folder only encrypted")

    def rule_on(self):
        """The rule for the shop's transactions, confirmed: (its id, how many it entered)."""
        ids, cat = self.shop(), "Vermietung / Parkweg / Hausgeld"
        service.assign_categories(self.app, ids[:2], cat); self.settle()
        p = next(x for x in self.app.rules_view()["proposals"] if x["category"] == cat)
        return p, ids, cat

    def test_kontor_stopped_while_a_rule_enters_nothing_twice(self):
        """A rule's categories are kept as sent before they are, the journal hears of them part by part: Kontor stopped in
        between, the next sync finds them in MoneyMoney -- only those not noted yet are noted then."""
        import mm_categories
        p, ids, cat = self.rule_on()
        n = len(ids) - 2
        self.assertGreaterEqual(n, 3)
        real, parts = self.app.log_categories, []

        def stops(written):
            if parts:
                raise RuntimeError("stopped")
            parts.append(len(written)); real(written)
        with mock.patch.object(mm_categories, "LOG_STEP", 1), mock.patch.object(self.app, "log_categories", side_effect=stops):
            try:
                self.app.rule_change({"add": p["key"], "sig": p["auto"]["sig"]})
            except RuntimeError:
                pass
            self.app.writing_done()
        self.assertEqual(sum(e["n"] for e in self.entries() if e.get("by") == "rule"), 1)
        self.app.do_run(False, True); self.settle()
        wrote = sum(t["categoryPath"] == cat.replace(" / ", "\\") for t in T.MockBridge.state["txs"] if t["id"] in ids)
        self.assertEqual(wrote, len(ids))
        self.assertEqual(sum(e["n"] for e in self.entries() if e["kind"] == "category" and e["by"] == "rule"), n)
        self.assertFalse((self.store.load("state.json", {}) or {}).get(mm_categories.TRIED_KEY))

    def test_a_booking_moneymoney_made_after_all_is_noted_once(self):
        """No answer in time: the run ends with an error, MoneyMoney booked all the same -- noted at the sync that finds its mark."""
        T.reset_mock(); T.patch_today()
        for name in ("state.json", journal.FILE):
            self.store.save(name, dict(T.ALL_NEW) if name == "state.json" else {})
        app = self.app = T.App(self.store, self.dir, bridge_factory=T.MockBridge)
        real, calls = T.MockBridge.add_transaction, []

        def late(bridge, *a, **k):
            calls.append(a); real(bridge, *a, **k)
            if len(calls) == 2:
                raise service.MoneyMoneyError("no answer in time")
        with mock.patch.object(T.MockBridge, "add_transaction", late):
            self.assertEqual(app.do_run(False, True)["status"], "error")
        self.settle()
        self.assertEqual([(e["kind"], e["n"]) for e in self.entries()], [("booking", 1)])
        self.assertEqual(len((self.store.load("state.json", {}) or {})[service.BOOKING_TRIED]), 1)
        for _ in range(3):
            app.do_run(False, True); self.settle()
        booked = [t for t in T.MockBridge.state["txs"] if "#kontor-" in (t.get("purpose") or "")]
        got = [e for e in self.entries() if e["kind"] == "booking"]
        self.assertEqual(sum(e["n"] for e in got), len(booked))
        self.assertAlmostEqual(sum(e["sum"] for e in got), sum(t["amount"] for t in booked), places=2)
        self.assertEqual({e["by"] for e in got}, {"auto"})
        self.assertNotIn(service.BOOKING_TRIED, self.store.load("state.json", {}))

    def test_a_booking_refused_for_good_is_not_noted_until_made(self):
        T.reset_mock(); T.patch_today()
        for name in ("state.json", journal.FILE):
            self.store.save(name, dict(T.ALL_NEW) if name == "state.json" else {})
        app = self.app = T.App(self.store, self.dir, bridge_factory=T.MockBridge)
        with mock.patch.object(T.MockBridge, "add_transaction", side_effect=service.MoneyMoneyError("locked")):
            app.do_run(False, True)
        self.settle()
        self.assertEqual(self.entries(), [])
        app.do_run(False, True); self.settle()
        booked = [t for t in T.MockBridge.state["txs"] if "#kontor-" in (t.get("purpose") or "")]
        self.assertGreater(len(booked), 1)
        self.assertEqual(sum(e["n"] for e in self.entries()), len(booked))
        self.assertNotIn(service.BOOKING_TRIED, self.store.load("state.json", {}))

    def test_a_rule_switched_off_by_settings_from_a_file(self):
        p, ids, cat = self.rule_on()
        self.app.rule_change({"add": p["key"], "sig": p["auto"]["sig"]}); self.settle()
        with mock.patch.object(service, "_same_areas", return_value=set()):
            service._rules_off_where_moved(self.app, {}, {})
        self.assertEqual({k: self.entries()[-1][k] for k in ("kind", "what", "by", "rule", "title")},
                         {"kind": "rule", "what": "off", "by": "moved", "rule": "Baumarkt", "title": cat})
        n = len(self.entries())
        service._rules_off_where_moved(self.app, {}, {})
        self.assertEqual(len(self.entries()), n)

    def test_damaged_at_the_sign_in_the_journal_says_so_itself(self):
        """Never in a backup: the page's note "best restore a backup" would lead nowhere."""
        self.app._set_aside(journal.FILE)
        self.assertEqual([e["kind"] for e in self.entries()], ["anew"])
        self.assertTrue(service.REBUILT.fullmatch(journal.FILE))

    def test_a_full_disk_never_stops_the_category(self):
        real = self.store.save

        def full(name, obj):
            if name == journal.FILE:
                raise OSError(28, "No space left on device")
            real(name, obj)
        with mock.patch.object(self.store, "save", side_effect=full):
            service.assign_categories(self.app, self.shop()[:2], "Umbuchung"); self.settle()
        self.assertEqual([t["categoryPath"] for t in T.MockBridge.state["txs"] if t["id"] in self.shop()[:2]], ["Umbuchung"] * 2)
        self.assertEqual(len(self.entries()), 1)


class Page(unittest.TestCase):
    def test_actions_on_the_page(self):
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            self.skipTest("playwright fehlt")
        d = tempfile.mkdtemp(prefix="kontor-journal-"); self.addCleanup(shutil.rmtree, d, ignore_errors=True)
        store = F.new_store(d); store.save("config.json", T.config_for_test(os.path.join(d, "Belege"))); store.save("state.json", dict(T.ALL_NEW))
        T.reset_mock(); T.patch_today()
        app = T.App(store, d, bridge_factory=T.MockBridge); app.do_run(False, True); app.rebuild_report(wait=True)
        ids = sorted(t.id for t in app.ledger.txs if t.name == "Baumarkt")
        service.assign_categories(app, ids[:3], "Vermietung / Parkweg / Hausgeld"); app.writing_done()
        journal.note(store, journal.rule("goes_on", "<b>Laden</b>", "Umbuchung") + journal.categories([dict(entered(1)[0], new="", r="weg")])
                     + journal.categories([dict(entered(1)[0], old="Wohnen / Miete", new="")], back=True)
                     + journal.by_hand({"account": "", "date": "2026-05-04", "amount": 100, "name": "Parkplatz"})
                     + journal.by_hand({"account": "", "date": "2026-05-04", "amount": -30, "name": "Zählermiete"}, "USD"))
        app.assistant._log_change({"id": "c1", "card": {"kind": "event", "title": "Dachsanierung", "sub": "Haus", "rows": []}}, "")
        srv = ThreadingHTTPServer(("127.0.0.1", 0), T.make_handler(app)); threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.shutdown)
        with sync_playwright() as p:
            b = p.chromium.launch()
            pg = b.new_page(viewport={"width": 1400, "height": 900}); errors = []
            pg.on("pageerror", lambda e: errors.append(str(e)))
            pg.goto("http://127.0.0.1:%d/#log" % srv.server_address[1])
            pg.fill("#login-pw", "sehr-geheimes-passwort"); pg.fill("#login-pw2", "sehr-geheimes-passwort"); pg.click("#login-btn"); T.wait_shell(pg)
            pg.wait_for_selector("table.act")
            rows = [r.inner_text() for r in pg.query_selector_all("table.act > tbody > tr")]
            self.assertEqual(len(rows), 8, rows)
            by_hand = [r for r in rows if "Buchung von Hand" in r]
            self.assertEqual([("Parkplatz" in r, "100,00" in r, "Zählermiete" in r, "USD -30,00" in r.replace("−", "-")) for r in sorted(by_hand, key=lambda r: "Zähler" in r)],
                             [(True, True, False, False), (False, False, True, True)], by_hand)
            self.assertTrue(pg.locator("#diag2").is_visible())                                    # the diagnosis file: where the help and Einstellungen lead
            text = "\n".join(rows)
            for want in ("In MoneyMoney gebucht", "Von selbst (Buchungsregeln)", "Kategorie eingetragen · Vermietung › Parkweg › Hausgeld", "3 Umsätze", "<b>Laden</b> → Umbuchung",
                         "Kategorie eingetragen · ohne Kategorie", "Kategorie zurückgenommen · Wohnen › Miete → ohne Kategorie", "Deine Regel (entfernt)", "Dachsanierung", "Du (Karte des Assistenten)"):
                self.assertIn(want, text)
            fold = pg.locator("table.act details", has_text="3 Umsätze")
            fold.locator("summary").click()
            self.assertEqual(fold.locator("tbody tr").count(), 3)
            self.assertIn("Baumarkt", fold.locator("tbody").inner_text())
            pg.click("#log-refresh"); pg.wait_for_timeout(400)                                    # drawn anew: it stays open
            self.assertTrue(pg.locator("table.act details[open]").count() == 1)
            pg.click('#log-min [data-min="1"]'); pg.wait_for_selector("pre.log")                  # the technical log, as before
            self.assertNotIn("Baumarkt", pg.inner_text("pre.log"))
            pg.click('#log-min [data-min="act"]'); pg.wait_for_selector("table.act")
            pg.set_viewport_size({"width": 390, "height": 844}); pg.wait_for_timeout(300)         # iPhone: cause under the action, nothing wider
            self.assertLessEqual(pg.evaluate("document.documentElement.scrollWidth - innerWidth"), 0)
            self.assertTrue(pg.locator(".act-by").first.is_visible())
            self.assertEqual(errors, [])
            b.close()


if __name__ == "__main__":
    unittest.main()
