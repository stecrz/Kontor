"""What goes to MoneyMoney says so at once: what became of a category on its way (/api/categories/outcome: entered,
there already, another one there by now, MoneyMoney closed, locked or not answering ...), the list of transactions that follows at once --
not only with the next report --, bookings read back under MoneyMoney's own numbers, the writer before the report, and the look at
MoneyMoney while Kontor is open in front. All made up; MoneyMoney is the stand-in of test_e2e."""
import os
import sys
import threading
import time
import unittest
from datetime import date
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))
__import__("program")  # the program's parts on the path (src/<area>/), also when run alone
import categorize                                                                     # noqa: E402
import fixtures as F                                                                  # noqa: E402
import service                                                                        # noqa: E402
import test_e2e as T                                                                  # noqa: E402
from model import marks_in                                                            # noqa: E402
from mm_bridge import MoneyMoneyError, MoneyMoneyLocked, MoneyMoneyNotRunning, MoneyMoneyTimeout   # noqa: E402

WORK, GARDEN = "Haushalt / Werkzeug", "Haushalt / Garten"


class Mock(T.MockBridge):
    """The stand-in, with a MoneyMoney that refuses (fails: the error each call raises) or takes its time (gate: writing waits for it)."""
    fails, refuses, gate = None, None, None

    def _up(self):
        if Mock.fails is not None:
            raise Mock.fails("no")

    def export_accounts(self):
        self._up()
        return super().export_accounts()

    def export_categories(self):
        self._up()
        return super().export_categories()

    def export_transactions(self, *a, **kw):
        self._up()
        return super().export_transactions(*a, **kw)

    def set_transaction(self, tx_id, category=None):
        self._up()
        if Mock.gate is not None:
            Mock.gate.wait(20)
        if Mock.refuses is not None:
            raise Mock.refuses("no")
        super().set_transaction(tx_id, category)


class AtOnce(T._AppBase):
    def setUp(self):
        super().setUp()
        Mock.fails = Mock.refuses = Mock.gate = None
        self.addCleanup(lambda: [setattr(Mock, k, None) for k in ("fails", "refuses", "gate")])
        self.on = True
        self.app.bridge_factory = Mock
        self.app.mm_ready = lambda: self.on
        p = mock.patch.object(service, "is_running", lambda: self.on); p.start(); self.addCleanup(p.stop)
        self.app.config.setdefault("schedule", {})["automatic"] = True
        self.login(); self.run_and_wait()
        T.MockBridge.state["txs"] += [F.tx("priv.giro", date(2026, 10, 20 + n), -10.0 - n, name, "Einkauf")
                                      for n, name in enumerate(("Bauhaus", "Samenhandel", "Gartenmarkt", "Eisenwaren", "Blumenladen"))]
        T.MockBridge.extra_cats = [("Haushalt", 0, True, {}), ("Werkzeug", 1, False, {}), ("Garten", 1, False, {})]
        T.synced(self.app, True, False, full=True)
        self.app.rebuild_report(wait=True)
        self.raw = {t["name"]: t for t in T.MockBridge.state["txs"]}
        self.ids = [self.raw[n]["id"] for n in ("Bauhaus", "Samenhandel", "Gartenmarkt", "Eisenwaren", "Blumenladen")]

    def assign(self, ids, cat=WORK, **more):
        code, r = self.call("/api/categories/assign", dict({"ids": ids, "category": cat, "background": True, "wait": False}, **more))
        self.assertEqual(code, 200, r)
        return r["mm"]

    def outcome(self, ids, wait=8):
        code, r = self.call("/api/categories/outcome?wait=%d&ids=%s" % (wait, ",".join(map(str, ids))))
        self.assertEqual(code, 200, r)
        return r

    def words(self, ids, wait=8):
        return [self.outcome(ids, wait)["items"][str(i)] for i in ids]

    def shown(self):
        return {x["id"]: x for x in self.call("/api/transactions?limit=5000")[1]["transactions"]}

    def mm(self, name, path):
        self.raw[name].update(category=path.split("\\")[-1], categoryPath=path)


class Outcome(AtOnce):
    def test_entered_and_there_already(self):
        a, b = self.ids[:2]
        self.assertTrue(self.assign([a])["queued"])
        r = self.outcome([a])
        self.assertEqual((r["items"], r["settled"], r["mm"]), ({str(a): "written"}, True, ""))
        self.assertEqual(self.raw["Bauhaus"]["categoryPath"], "Haushalt\\Werkzeug")
        # set by hand in MoneyMoney meanwhile, the same one: nothing to write -- and that is fine
        n = sum(len(x.written) for x in T.MockBridge.instances)
        self.mm("Samenhandel", "Haushalt\\Werkzeug")
        self.assign([b]); self.assertEqual(self.words([b]), ["equal"])
        self.assertEqual(sum(len(x.written) for x in T.MockBridge.instances), n)
        # what nobody assigned is not known -- and nothing is waited for
        t0 = time.time()
        self.assertEqual(self.words([self.ids[3], 99999999]), ["", ""]); self.assertLess(time.time() - t0, 3)

    def test_answered_the_moment_it_is_known(self):
        """The page asks once and is answered when MoneyMoney has it -- neither before nor at the end of its wait."""
        a = self.ids[0]
        Mock.gate, got = threading.Event(), []
        self.assign([a])
        self.assertEqual(self.words([a], 0), ["waiting"])                       # (asked without waiting: as it is)
        t = threading.Thread(target=lambda: got.append((self.outcome([a], 10), time.time()))); t0 = time.time(); t.start()
        time.sleep(0.6); self.assertEqual(got, [])
        opened = time.time(); Mock.gate.set(); t.join(12)
        self.assertEqual(got[0][0]["items"], {str(a): "written"}); self.assertLess(got[0][1] - opened, 3); self.assertGreater(got[0][1] - t0, 0.5)

    def test_another_one_there_meanwhile(self):
        """Chosen in MoneyMoney between Kontor's last read and now: yours waits under Konflikte; the assistant's card gives way."""
        a, b = self.ids[:2]
        self.mm("Bauhaus", "Haushalt\\Garten"); self.mm("Samenhandel", "Haushalt\\Garten")
        self.assign([a])
        self.assertEqual(self.words([a]), ["conflict"])
        with categorize.LOCK:
            kat = categorize.load(self.store)
            self.app.sent_off([b])
            categorize.set_waiting(kat, [b], WORK, only_empty=True, by_id={t.id: t for t in self.app.ledger.txs}); categorize.save(self.store, kat)
        self.app.write_waiting()
        self.assertEqual(self.words([b]), ["foreign"])
        self.assertEqual([self.raw[n]["categoryPath"] for n in ("Bauhaus", "Samenhandel")], ["Haushalt\\Garten"] * 2)
        # decided under Konflikte: on its way anew, the old word no longer counts -- entered
        Mock.gate = threading.Event()
        code, r = self.call("/api/categories/conflicts", {"ids": [a], "take": "mine", "confirmed": {str(a): GARDEN}, "background": True, "wait": False})
        self.assertEqual(code, 200, r)
        self.assertEqual(self.words([a], 0), ["waiting"])
        Mock.gate.set(); self.assertEqual(self.words([a]), ["written"])
        # ... and taken back again
        code, r = self.call("/api/categories/undo", {"ids": [a], "background": True, "wait": False})
        self.assertEqual(code, 200, r); self.assertEqual(self.words([a]), ["written"])
        self.assertEqual(self.raw["Bauhaus"]["categoryPath"], "Haushalt\\Garten")

    def test_only_what_was_sent_is_named(self):
        """What goes to MoneyMoney is named (later_ids, queued_ids): the page asks for these alone -- another one chosen with them that
        stays as it is there still has what came of it once ("written"), and that is not what came of this click."""
        a, b, c = self.ids[:3]
        self.assign([a, b, c], GARDEN); self.assertEqual(self.words([a, b, c]), ["written"] * 3)
        self.mm("Bauhaus", "Haushalt\\Werkzeug"); T.synced(self.app, True, False, full=True)
        m = self.assign([b, self.ids[3]], WORK)
        self.assertEqual((sorted(m["later_ids"]), m["foreign"]), (sorted([b, self.ids[3]]), []))
        self.assertEqual(self.words([b, self.ids[3]]), ["written"] * 2)
        m = self.assign([a, b], GARDEN)
        self.assertEqual((m["later_ids"], [x["id"] for x in m["foreign"]]), ([b], [a])); self.assertEqual(self.words([b]), ["written"])
        # taken back: the one changed there stays as it is there, and is said so
        code, r = self.call("/api/categories/undo", {"ids": [a, b, c], "background": True, "wait": False})
        self.assertEqual((code, r["queued"], sorted(r["queued_ids"])), (200, 3, sorted([a, b, c])))
        self.assertEqual(self.words([a, b, c]), ["foreign", "written", "written"]); self.assertEqual(self.raw["Bauhaus"]["categoryPath"], "Haushalt\\Werkzeug")
        # a conflict decided: yours sent, MoneyMoney's kept -- nothing goes out for that one
        for n, i in (("Eisenwaren", self.ids[3]), ("Blumenladen", self.ids[4])):
            self.mm(n, "Haushalt\\Garten"); self.assign([i], WORK, mode="overwrite", confirmed={str(i): "Haushalt / Werkzeug" if i == self.ids[3] else ""})
        self.assertEqual(self.words(self.ids[3:]), ["conflict"] * 2)
        code, r = self.call("/api/categories/conflicts", {"ids": [self.ids[3]], "take": "mm", "background": True})
        self.assertEqual((code, r["kept"], r["queued_ids"]), (200, 1, []))
        code, r = self.call("/api/categories/conflicts", {"ids": [self.ids[4]], "take": "mine", "background": True, "confirmed": {str(self.ids[4]): "Haushalt / Garten"}})
        self.assertEqual((code, r["queued_ids"]), (200, [self.ids[4]])); self.assertEqual(self.words([self.ids[4]]), ["written"])

    def test_gone_and_lacking(self):
        a, b, c = self.ids[:3]
        T.MockBridge.state["txs"].remove(self.raw["Bauhaus"])
        self.assign([a]); self.assertEqual(self.words([a]), ["gone"])
        Mock.refuses = MoneyMoneyError                    # not taken by MoneyMoney just now: it waits, and that is what is said
        self.assign([c]); r = self.outcome([c]); self.assertEqual((r["items"], r["mm"]), ({str(c): "waiting"}, "busy"))
        Mock.refuses = None
        Mock.fails, self.on = MoneyMoneyNotRunning, False
        self.assign([b]); self.assertEqual(self.outcome([b])["mm"], "off")
        Mock.fails, self.on = None, True                  # MoneyMoney opened again, without that category
        T.MockBridge.extra_cats = [x for x in T.MockBridge.extra_cats if x[0] != "Werkzeug"]
        T.synced(self.app, True, False, full=True); self.assertEqual(self.words([b]), ["lacking"])
        self.assertEqual(self.raw["Samenhandel"]["categoryPath"], "")

    def test_moneymoney_closed_locked_or_busy(self):
        """Said at once what it waits for; entered as soon as that is over."""
        for kind, on, word in ((MoneyMoneyNotRunning, False, "off"), (MoneyMoneyLocked, True, "locked"), (MoneyMoneyTimeout, True, "busy")):
            i = self.ids[("off", "locked", "busy").index(word)]
            Mock.fails, self.on = kind, on
            t0 = time.time(); self.assign([i]); r = self.outcome([i])
            self.assertEqual((r["items"], r["settled"], r["mm"]), ({str(i): "waiting"}, True, word)); self.assertLess(time.time() - t0, 6, word)
            self.assertEqual(self.shown()[i]["category"].replace(" › ", " / "), WORK)          # (counts in Kontor already)
            Mock.fails, self.on = None, True
            self.assign([i])                                                    # chosen once more: tried anew, not only at the next sync
            self.assertEqual(self.words([i]), ["written"], word)

    def test_what_is_asked_for(self):
        ok = str(self.ids[0])
        for bad in ("", "ids=", "ids=x", "ids=," * 3, "ids=" + ",".join(map(str, range(1, 2003)))):
            self.assertEqual(self.call("/api/categories/outcome?" + bad)[0], 400, bad[:30])
        t0 = time.time()
        for wait in ("x", "-5", "1e9", "99999999", ""):
            self.assertEqual(self.call("/api/categories/outcome?ids=%s&wait=%s" % (ok, wait))[0], 200, wait)
        self.assertLess(time.time() - t0, 5)
        self.assertEqual(self.call("/api/categories/outcome?ids=%s,%s, %s" .replace(" ", "") % (ok, ok, ok))[0], 200)
        self.csrf, self.opener = None, __import__("urllib.request").request.build_opener()
        self.assertEqual(self.call("/api/categories/outcome?ids=" + ok)[0], 401)          # not signed in: nothing

    def test_signed_out_while_it_waits(self):
        a = self.ids[0]
        Mock.gate, got = threading.Event(), []
        self.assign([a])
        t = threading.Thread(target=lambda: got.append(self.app.category_outcome([a], 10))); t.start()
        time.sleep(0.3)
        with mock.patch.object(type(self.store), "is_open", new_callable=mock.PropertyMock, return_value=False):
            t.join(5)
        self.assertEqual(got, [{"items": {}, "settled": True, "mm": ""}])
        Mock.gate.set(); self.assertTrue(self.app.writing_done())

    def test_kept_for_the_last_ones_only(self):
        with mock.patch.object(service, "OUTCOMES_MAX", 2):
            for i in self.ids[:3]:
                self.assign([i]); self.assertEqual(self.words([i]), ["written"])
        self.assertEqual(self.words(self.ids[:3]), ["", "written", "written"])


class ListFollows(AtOnce):
    """The list of transactions (Umsätze, the search, what the page's filters read) without waiting for the report: it is held back here
    the whole time."""

    def setUp(self):
        super().setUp()
        self.app.rebuild_report(wait=True)
        service.REPORT_LOCK.acquire(); self.held = True
        self.addCleanup(lambda: self.held and service.REPORT_LOCK.release())

    def let(self):
        self.held = False
        service.REPORT_LOCK.release(); self.wait_report()

    def rev(self):
        return self.call("/api/status")[1]["lists"]

    def test_a_category(self):
        a, b = self.ids[:2]
        before, rev = self.shown(), self.rev()
        self.assertEqual(self.rev(), rev)                                        # (nothing happened: the page draws nothing anew)
        self.assign([a, b])
        now = self.shown()
        self.assertEqual([now[i]["category"].replace(" › ", " / ") for i in (a, b)], [WORK] * 2)
        self.assertEqual({i for i in now if now[i] != before[i]}, {a, b})         # only these
        self.assertGreater(self.rev()["transactions"], rev["transactions"]); self.assertEqual(self.rev()["read"], rev["read"])
        self.assertEqual(self.words([a, b]), ["written"] * 2)
        now = self.shown(); self.assertEqual({now[i]["source"] for i in (a, b)}, {"moneymoney"})
        code, r = self.call("/api/categories/undo", {"ids": [a], "background": True, "wait": False})
        self.assertEqual(self.words([a]), ["written"]); self.assertEqual(self.shown()[a]["category"], "")
        self.let()
        self.assertEqual({i: x["category"] for i, x in self.shown().items()}, {i: x["category"] for i, x in {**now, a: before[a]}.items()})

    def test_a_booking_in_moneymoney(self):
        """Read: there at once -- in the list, the search, to categorise --, and one deleted there gone; the report only confirms it."""
        rev = self.rev()
        new = F.tx("priv.giro", date(2026, 10, 30), -48.0, "Fahrradladen Nord", "Schlauch")
        T.MockBridge.state["txs"].append(new); T.MockBridge.state["txs"].remove(self.raw["Eisenwaren"])
        res = self.app.do_run(True, False, full=True); self.assertNotEqual(res["status"], "error", res)
        now = self.shown()
        self.assertIn(new["id"], now); self.assertNotIn(self.raw["Eisenwaren"]["id"], now)
        self.assertEqual((now[new["id"]]["name"], now[new["id"]]["amount"]), ("Fahrradladen Nord", -48.0))
        self.assertEqual([x["id"] for x in self.call("/api/transactions?q=fahrradladen")[1]["transactions"]], [new["id"]])
        self.assertIn("Fahrradladen Nord", [g["name"] for g in self.call("/api/categories/unassigned")[1]["groups"]])
        self.assertGreater(self.rev()["read"], rev["read"]); self.assertGreater(self.rev()["transactions"], rev["transactions"])
        self.let()
        strip = lambda l: {i: (x["category"], x["amount"], x["name"]) for i, x in l.items()}
        self.assertEqual(strip(self.shown()), strip(now))

    def test_an_older_report_does_not_bring_the_old_list_back(self):
        """A report begun before the booking came, or before you assigned, ends after it: what is newer stays on top."""
        a = self.ids[0]
        self.let()
        real, going, go = service.build_report, threading.Event(), threading.Event()

        def slow(*args, **kw):
            out = real(*args, **kw)                      # (built from the state before ...)
            going.set(); go.wait(20)
            return out
        with mock.patch.object(service, "build_report", slow):
            self.app.request_rebuild("test"); self.assertTrue(going.wait(20))
            new = F.tx("priv.giro", date(2026, 10, 30), -48.0, "Fahrradladen Nord", "Schlauch")
            T.MockBridge.state["txs"].append(new)
            self.app.do_run(True, False, full=True); self.assign([a])
            self.assertIn(new["id"], self.shown())
            go.set()
            for _ in range(20):                          # ... and put down meanwhile
                now = self.shown()
                self.assertIn(new["id"], now); self.assertEqual(now[a]["category"].replace(" › ", " / "), WORK)
                time.sleep(0.05)
        self.wait_report(); self.assertIn(new["id"], self.shown())

    def test_a_sync_ends_while_the_list_is_brought_up_to_date(self):
        """A new state taken just as the list follows the one before: the list is not taken for that of the new one."""
        real, new = self.app.store.stamp, F.tx("priv.giro", date(2026, 10, 30), -48.0, "Fahrradladen Nord", "Schlauch")
        self.assign(self.ids[:1]); self.assertEqual(self.words(self.ids[:1]), ["written"])
        todo, follow, inside = [True], self.app._list_follow, []

        def stamp(name):
            out = real(name)
            if todo and inside and name == service.categorize.FILE:          # (the state it follows is read by now)
                todo.clear(); T.MockBridge.state["txs"].append(new)
                self.app.do_run(True, False, full=True)
            return out

        def following():
            inside.append(1)
            try:
                follow()
            finally:
                inside.clear()
        with mock.patch.object(self.app.store, "stamp", stamp), mock.patch.object(self.app, "_list_follow", following):
            self.app._list_cat = None                    # (a category just entered: looked at again)
            self.app.umsatzliste()
        self.assertFalse(todo, "no sync came in between"); self.assertIn(new["id"], self.shown())

    def test_after_a_restart(self):
        """The list kept in its file is the last report's: a category that came after it stands there all the same."""
        a = self.ids[0]; self.assign([a]); self.assertEqual(self.words([a]), ["written"])
        self.app.umsaetze, self.app._list_from, self.app._list_cat, self.app.ledger_from_cache = None, None, None, True
        self.assertEqual((self.shown()[a]["category"].replace(" › ", " / "), self.shown()[a]["source"]), (WORK, "moneymoney"))

    def test_settings_that_do_not_resolve_leave_the_list_to_the_report(self):
        with mock.patch.object(service, "compact_transactions", side_effect=KeyError("x")):
            before = self.shown()
            self.app.do_run(True, False, full=True)
            self.assertEqual(self.shown(), before)


class Beside(AtOnce):
    def test_by_hand_stands_there_at_once(self):
        """Booked by hand from Kontor: under its own number in the list, before the report."""
        with service.REPORT_LOCK:
            code, r = self.call("/api/transactions/manual", {"account": F.uid("ga.vd"), "date": "2026-10-28", "amount": -12.5, "name": "Notar Seeblick", "purpose": "Gebühr",
                                                             "category": "", "key": "a1b2c3d4e5f60718", "wait": False})
            self.assertEqual(code, 200, r); self.assertTrue(r.get("ok"), r)
            hit = [x for x in self.shown().values() if x["name"] == "Notar Seeblick"]
        self.assertEqual([(x["amount"], x["id"] > 0) for x in hit], [(-12.5, True)])

    def test_read_back(self):
        """_read_back: taken only if every booking is there; MoneyMoney not answering: the state stays as it was."""
        led = self.app.ledger.without_planned()
        rows = [{"account_id": F.uid("ga.vd"), "tag": "x"}]
        Mock.fails = MoneyMoneyTimeout
        self.assertIs(self.app._read_back(led, rows), led)
        Mock.fails = None
        self.assertIs(self.app._read_back(led, rows), led)                       # (its mark is not there yet)
        with mock.patch.object(service, "present_marks", lambda got: {(F.uid("ga.vd"), "x")}):
            got = self.app._read_back(led, rows)
        self.assertIsNot(got, led); self.assertEqual(len(got.txs), len(led.txs))

    def test_the_writer_goes_first(self):
        """A report asked for while categories are on their way waits for them -- but never longer than WRITER_FIRST."""
        a, b = self.ids[:2]
        Mock.gate, began = threading.Event(), []
        real = self.app._rebuild_now
        with mock.patch.object(self.app, "_rebuild_now", lambda: (began.append((time.time(), self.raw["Bauhaus"]["categoryPath"])), real())[1]), \
                mock.patch.object(service, "WRITER_FIRST", 1.0):
            t0 = time.time(); self.assign([a])
            time.sleep(0.3); self.assertEqual(began, [])
            Mock.gate.set(); self.wait_report()
            self.assertEqual(began[0][1], "Haushalt\\Werkzeug")
            Mock.gate = threading.Event()                 # (MoneyMoney hangs: the figures come all the same)
            t0 = time.time(); self.assign([b]); del began[:]
            while not began and time.time() - t0 < 10:
                time.sleep(0.02)
            self.assertTrue(0.8 < began[0][0] - t0 < 5, began[0][0] - t0)
            Mock.gate.set(); self.assertTrue(self.app.writing_done()); self.wait_report()

    def test_what_rests_on_a_category_is_proposed_at_once(self):
        """Entered: the approval list planned again right away (a value or interest may rest on it) -- after a sync that runs just then,
        never from the state before it; booking by itself: as always, with the next sync."""
        a, b = self.ids[:2]
        with mock.patch.object(service, "replan_waiting") as again:
            self.app.config["dry_run"] = True
            self.assign([a]); self.assertEqual(self.words([a]), ["written"]); self.assertTrue(self.app.writing_done())
            self.assertEqual(again.call_args_list, [mock.call(self.app, now=False)])
            self.app.config["dry_run"] = False
            self.assign([b]); self.assertEqual(self.words([b]), ["written"]); self.assertTrue(self.app.writing_done())
            self.assertEqual(again.call_count, 1)

    def test_looks_often_while_you_look(self):
        """Kontor open in front at the Mac: MoneyMoney looked at every ten seconds; else as always -- and not while it is locked."""
        app = self.app
        app._mm_seen, app.mm_probe, app._change_since, app._round_since, app.mm_retry_at = True, (time.time(), False), None, None, None
        app._watched = 0.0; self.assertEqual(app._next_look(), 30)
        self.call("/api/status"); self.assertEqual(app._next_look(), service.ROUND_LOOK)
        app.mm_probe = (time.time(), True); self.assertEqual(app._next_look(), 30)
        app.mm_probe = (time.time(), False); app._watched = time.time() - service.WATCHED - 1; self.assertEqual(app._next_look(), 30)
        app._watched = time.time() + 3600; self.assertEqual(app._next_look(), 30)          # (the clock set back)

    def test_typed_by_hand_in_moneymoney_is_read_at_once(self):
        """A balance moved in an account without a bank only: read at once; a bank account with it, a change that settles already, or
        rules that book by themselves: with the pause, as always."""
        app, bal = self.app, {a["uuid"]: a["balance"][0] for a in T.MockBridge.state["accounts"]}
        giro, off = F.uid("priv.giro"), F.uid("ga.vd")
        self.assertIn(off, app._offline()); self.assertNotIn(giro, app._offline())

        def look(*moved, dry=True):
            app._change_since = app._round_since = app.mm_retry_at = None
            app.capture()
            app._change_since = app._round_since = app.mm_retry_at = None
            app.config["dry_run"] = dry
            for u in moved:
                bal[u][0] = round(bal[u][0] + 1, 2)
            app.capture()
            return app.mm_retry_at - time.time()
        self.assertLess(look(off), 0.5)
        # what Kontor booked itself and read back is no news: the sync after it comes as always -- with one typed there beside it, at once
        other = next(u for u in sorted(app._offline()) if u != off and u in bal)
        look(off); bal[off][0] = round(bal[off][0] + 1, 2)
        app.set_ledger(service.refresh_accounts(Mock(True), app.ledger, app.config, date.today(), {off}))
        app._change_since = app._round_since = app.mm_retry_at = None; app.capture()
        self.assertGreater(app.mm_retry_at - time.time(), 2)
        bal[off][0] = round(bal[off][0] + 1, 2)
        app.set_ledger(service.refresh_accounts(Mock(True), app.ledger, app.config, date.today(), {off})); self.assertLess(look(other), 0.5)
        self.assertGreater(look(off, giro), 2); self.assertGreater(look(giro), 2); self.assertGreater(look(off, dry=False), 2)
        app.config["dry_run"] = True


class ReadBack(T._AppBase):
    """What the rules booked stands in Kontor under MoneyMoney's own number right after the sync -- to be found, categorised and counted
    like any other --, not as a stand-in until the next one. MoneyMoney cannot be asked again just then: as before, the stand-in."""

    def booked(self):
        self.login(); self.run_and_wait()
        self.assertGreater(self.app.last_result["booked_count"], 0)
        made = [t for t in T.MockBridge.state["txs"] if marks_in(t.get("purpose") or "")]
        self.assertGreaterEqual(len(made), self.app.last_result["booked_count"])
        return {t["id"] for t in made}, {t.id for t in self.app.ledger.txs}

    def test_under_its_own_number_at_once(self):
        made, held = self.booked()
        self.assertLessEqual(made, held)
        self.assertLessEqual(made, {x["id"] for x in self.call("/api/transactions?limit=5000")[1]["transactions"]})
        n = len(self.app.ledger.txs); bal = {u: a.balance for u, a in self.app.ledger.accounts.items()}
        T.synced(self.app, True, False, full=True)               # the next sync finds just that
        self.assertEqual((len(self.app.ledger.txs), {u: a.balance for u, a in self.app.ledger.accounts.items()}), (n, bal))

    def test_not_to_be_asked_again(self):
        with mock.patch.object(service, "refresh_accounts", side_effect=MoneyMoneyTimeout("x")):
            made, held = self.booked()
            self.assertFalse(made & held)
        self.assertNotEqual(self.app.last_result["status"], "error")
        T.synced(self.app, True, False, full=True)
        self.assertLessEqual(made, {t.id for t in self.app.ledger.txs})


if __name__ == "__main__":
    unittest.main()
