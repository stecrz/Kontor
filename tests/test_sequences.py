"""Random sequences of edits through the service (the user, 2026-12-01): assign categories and take them back, change rules,
areas and settings, values of the planning, MoneyMoney changing in between (your own categories, new and deleted bookings, renamed accounts, not
reachable), syncs between them -- also what makes no sense and nobody would think of (unknown or negative transactions,
categories that are not there or are folders, the same twice, an area without accounts or one account in two areas, names of
nothing but spaces or markup, absurd numbers and dates). After every step:

  * no service error: every answer is a result or a rejection with a message (never 500), valid JSON;
  * every figure adds up: no area fails, every month explained to the cent (cash and net worth), the net worth now is what the
    accounts of the area in euro hold -- as the areas stand after the step;
  * the pages' requests answer (a sample each step, all of them at the end);
  * MoneyMoney holds nothing Kontor may not write: a category only on a transaction you assigned or took back, and only one you
    chose or that it had before; bookings only into accounts without a bank and only in a sync; nothing else changed.

Found so far: ids that are no numbers were a service error; an area's share of 10^15 was saved (only the sync
refused the booking it led to); an area whose accounts were only MoneyMoney's root showed nothing, unnamed; months_back of
10^15 let Kontor count month by month without end.

Every run: a few short fixed sequences (KONTOR_SEQ_SEEDS, default 3; 14 steps); at night (nightly.yml) 20 fixed ones and
new ones until the time is up, 60 steps each (KONTOR_SEQ_STEPS). A failure names its case ("seed …"; KONTOR_FUZZ_SEED=<number> runs it again) and
the steps up to it."""
import base64
import copy
import json
import os
import random
import shutil
import sys
import tempfile
import threading
import time
import unittest
from datetime import date, timedelta

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))
__import__("program")  # the program's parts on the path (src/<area>/), also when run alone
import fixtures as F                  # noqa: E402
import data_worlds as D               # noqa: E402
import categorize                     # noqa: E402
from mm_bridge import as_read          # noqa: E402
import mm_categories                  # noqa: E402
import core                           # noqa: E402
import service                        # noqa: E402
import report                         # noqa: E402
from mm_bridge import MoneyMoneyNotRunning  # noqa: E402
from test_data_worlds import Running, finite, get_requests, no_nan  # noqa: E402
from test_kept import kept_requests   # noqa: E402

FOUND = [444030935, 780602242, 503440098, 899213934, 718516315]          # sequences a night found -- once fixed, their number goes here; 3.18.1: a share above
# 100 % saved anyway stopped the report (old figures stayed), a world with one booking stopped the walk itself; 3.18.42: a world
# without accounts stopped the booking by hand, a category with a long path was refused as too long; 3.18.298: a suggestion kept
# from before the report paired its counter-booking with another transfer
ANSWERS = (200, 202, 400, 404, 409)     # a result or a rejection with a message -- never a service error
# names as nobody would choose them -- and some that look like something else
ODD_NAMES = ["", " ", "\t\n", "<b>x</b>", "<script>alert(1)</script>", "a" * 400, "Privat", "Privat", "{0}", "%s", "x / y", "x\\y",
             "😀", "Ünïcödé ß", "null", "0", "-", "...", "Bereich mit Leer", "‮ltr"]
ODD_CATEGORIES = ["", " ", "Gibt\\Es\\Nicht", "Lebenshaltung", "\\", "\\\\", "<i>x</i>", "a" * 300, "Umbuchung\\", " / ", "Nicht / Da",
                  "0", "😀"]
ODD_IDS = [[], [-1], [0], [10 ** 12], ["abc"], [None], [1.5], ["7"], [True], [[1]], [{"a": 1}], list(range(2001)), "5", 5, None, {"a": 1}]
ODD_DATES = ["", "2026-02-30", "0001-01-01", "9999-12-31", "gestern", "2026-13-01", "26-01-01", None, 5, "2026-01-01T00:00:00"]
ODD_NUMBERS = [0, -1, 1e15, -1e15, 0.001, "x", "", None, [], {}, True, "3,5", "1e400", 10 ** 30]


def steps_per_sequence():
    env = os.environ.get
    if env("KONTOR_SEQ_STEPS"):
        return int(env("KONTOR_SEQ_STEPS"))
    return 60 if env("KONTOR_FUZZ_MINUTES") or env("KONTOR_FUZZ_SEED") or env("KONTOR_FUZZ_RANDOM") else 14


class Sequence:
    """One world, one service, a random order of edits; checked after every one."""

    def __init__(self, t, seed):
        self.t, self.seed = t, seed
        self.rnd = random.Random("edits %d" % seed)
        self.w = D.World(seed=seed)
        self.bridges, self.offline_mm = [], False
        made = self.w.bridge

        def bridge(dry_run=True, timeout=0):        # Kontor's bridge_factory: every bridge kept, for what it wrote
            if self.offline_mm:
                raise MoneyMoneyNotRunning("MoneyMoney is not running (a test)")
            b = made(dry_run, timeout)
            self.bridges.append(b)
            return b
        self.w.bridge = bridge
        self.cats = {x["id"]: {x.get("categoryPath") or ""} for x in self.w.txs}      # what each transaction had in MoneyMoney
        self.none = {categorize.norm_cat(as_read(n)) for n, _i, _g, extra in self.w.cats if extra.get("default")}   # MoneyMoney's "no category"
        self.mine = set()                           # transactions you assigned, took back or solved
        self.chosen = {}                            # ... and the categories you chose for them
        self.deleted, self.steps, self.seen_written = set(), [], 0
        self.syncing, self.synced = False, True
        self.hand_rnd = random.Random("by hand %d" % seed)      # its own: the other edits go as they went before
        self.hand = []                              # (account, day) of each booking by hand MoneyMoney was asked for
        self.wait_rnd = random.Random("by hand waits %d" % seed)       # its own as well: what becomes of one that waits for MoneyMoney
        self.waits = {}                             # ... by its key: (the form as sent, the id of one typed in MoneyMoney meanwhile or None)
        self.receipt_rnd = random.Random("receipts %d" % seed)  # its own as well: receipts for one transaction or a selection
        self.queue_rnd = random.Random("queue %d" % seed)       # its own as well: in the background as the pages, the question for
        #                                                          a change that waits, withdrawing one, MoneyMoney asked by the writer
        self.outside = None                         # a folder outside the receipts folder (files linked at the Mac)
        self.back_rnd = random.Random("back %d" % seed)         # its own as well: back to Kontor at the Mac, a fetch without news
        self.race_rnd = random.Random("meanwhile %d" % seed)    # its own as well: a small change of the settings while a sync runs
        self.plan_rnd = random.Random("planning %d" % seed)     # its own as well: values of the planning, on rows called after an account
        self.planned = {}                           # (area, section, account, kind) -> (month, the value typed in)
        self.run = Running(self.w)
        self.run.app.mm_ready = lambda: not self.offline_mm     # (as at the Mac: closed, its process is not there)
        self.check_writes(sync=True)

    def close(self):
        self.run.close()
        if self.outside:
            shutil.rmtree(self.outside, ignore_errors=True)

    # -- the service, as the pages ask it --------------------------------------------------------------------------------
    def call(self, path, body=None):
        code, r = self.run.call(path, body)
        self.t.assertIn(code, ANSWERS, "%s %s: %s" % (path, json.dumps(body, default=str)[:300], r))
        finite(r, path)
        return code, r

    def note(self, what):
        self.steps.append(what)

    def where(self):
        return "%s; steps: %s" % (self.w.describe(), " → ".join(self.steps[-25:]))

    # -- the edits ---------------------------------------------------------------------------------------------------------
    def leaf_categories(self):
        """The categories one can choose, as the pages offer them: their names as Kontor reads them (mm_bridge.as_read)."""
        return [as_read(p) for p in self.w.category_paths().values() if not any(q.startswith(p + "\\") for q in self.w.category_paths().values())]

    def some_ids(self):
        txs = [x["id"] for x in self.w.txs]
        r = self.rnd.random()
        if not txs or r < 0.12:
            return copy.deepcopy(self.rnd.choice(ODD_IDS))
        n = 1 if r < 0.6 or len(txs) < 2 else self.rnd.randint(2, min(40, len(txs)))     # (a world with a single booking)
        ids = self.rnd.sample(txs, min(n, len(txs)))
        if self.rnd.random() < 0.1:
            ids = ids + ids                         # the same twice
        if self.rnd.random() < 0.1 and self.deleted:
            ids.append(self.rnd.choice(sorted(self.deleted)))   # one MoneyMoney no longer has
        return ids

    def assign(self):
        ids = self.some_ids()
        leaves = self.leaf_categories()
        cat = self.rnd.choice(leaves) if leaves and self.rnd.random() < 0.8 else self.rnd.choice(ODD_CATEGORIES + list(self.w.category_paths().values()) or [""])
        body = {"ids": ids, "category": cat, "wait": True}
        if self.rnd.random() < 0.15:
            body["mode"] = self.rnd.choice(["overwrite", "empty", "x", None])
        back = self.queue_rnd.random() < 0.5                  # as the pages: written in the background, the answer at once
        if back:
            body["background"] = self.queue_rnd.choice([True, True, "yes", 1])     # (only true itself counts)
        self.note("assign %s → %r%s" % (str(ids)[:60], cat[:40], " (background)" if back else ""))
        self.remember(ids, cat)
        code, r = self.call("/api/categories/assign", body)
        pend = ((r.get("mm") or {}).get("pending") or []) if code == 200 else []
        if pend and self.queue_rnd.random() < 0.6:            # a change of yours waits for some already: the question -- replace it
            self.note("replace %d" % len(pend))
            code2, r2 = self.call("/api/categories/assign", dict(body, ids=[x["id"] for x in pend], replace=True))
            self.t.assertEqual(((r2.get("mm") or {}).get("pending") if code2 == 200 else []), [], "asked again after replacing")
        self.done_writing()
        foreign = ((r.get("mm") or {}).get("foreign") or []) if code == 200 else []
        if foreign and self.rnd.random() < 0.6:   # the question: yes, overwrite what MoneyMoney showed
            conf = {str(f["id"]): f["mm"] for f in foreign}
            if self.rnd.random() < 0.15:
                conf = {k: "Etwas\\Anderes" for k in conf}          # ... answered on a stale page: MoneyMoney shows another one
            self.note("overwrite %d" % len(conf))
            self.call("/api/categories/assign", {"ids": [f["id"] for f in foreign], "category": cat, "mode": "overwrite", "confirmed": conf, "wait": True,
                                                 "background": back})
            self.done_writing()

    def done_writing(self):
        """The writing in the background has ended (it never stops, nor writes twice)."""
        self.t.assertTrue(self.run.app.writing_done(60), "the background writing did not end")

    def write_queue(self):
        """MoneyMoney asked for what waits (the writer, or the scheduler once MoneyMoney runs again): with MoneyMoney running and
        answering, nothing is left waiting -- written, the same there already, a conflict, or dropped with a note; Eingetragen
        shows exactly what waits as "ausstehend"."""
        self.note("write what waits")
        res = self.run.app.flush_pending_categories()
        waiting = lambda: {k for k, z in categorize.load(self.run.app.store)["assignment"].items() if categorize.waiting(z)}
        waits = waiting()
        if not self.offline_mm and not res["open"]:
            self.t.assertEqual(waits, set(), "left waiting with MoneyMoney running: %s" % res)
        for _ in range(50):                        # (MoneyMoney running again, the look writes by itself meanwhile: a state that holds)
            self.done_writing()
            waits = waiting()
            code, r = self.call("/api/categories/written")
            if waiting() == waits:
                break
        self.t.assertEqual({str(x["id"]) for x in r["items"] if x.get("pending")}, waits, "Eingetragen: not what waits")
        self.t.assertEqual(r["pending"], len(waits))

    def written_by_itself(self):
        """MoneyMoney runs again after it was closed while something of yours waited for it: tried within seconds by itself
        (_write_watch) -- not only at the next sync or after minutes."""
        app = self.run.app
        if self.offline_mm or app._write_retry is None or app._write_waits_for != "start":
            return
        end = time.time() + 4 * service.WRITE_LOOK + 10
        while time.time() < end and app._write_retry is not None and app._write_waits_for == "start":
            time.sleep(0.05)
        self.t.assertFalse(app._write_retry is not None and app._write_waits_for == "start", "MoneyMoney runs again: what waited was not tried")
        self.done_writing()

    def remember(self, ids, cat):
        if isinstance(ids, list):
            for i in ids:
                if isinstance(i, int) and not isinstance(i, bool):
                    self.mine.add(i)
                    self.chosen.setdefault(i, set()).add(str(cat or ""))        # (as typed: compared in check_writes)

    def undo(self):
        code, r = self.call("/api/categories/written")
        items = [x for x in r.get("items") or [] if not x.get("pending")]
        pend = [x["id"] for x in r.get("items") or [] if x.get("pending")]
        if items and self.rnd.random() < 0.85:
            ids = [x["id"] for x in self.rnd.sample(items, self.rnd.randint(1, min(5, len(items))))]
        else:
            ids = copy.deepcopy(self.rnd.choice(ODD_IDS))
        body = {"ids": ids, "wait": True}
        if pend and self.queue_rnd.random() < 0.4:           # what still waits ("ausstehend"): withdrawn, nothing in MoneyMoney
            body["withdraw"] = self.queue_rnd.sample(pend, self.queue_rnd.randint(1, min(3, len(pend))))
        if self.queue_rnd.random() < 0.5:
            body["background"] = True
        self.note("undo %s%s" % (str(ids)[:60], " withdraw %s" % body["withdraw"] if body.get("withdraw") else ""))
        self.remember(ids, "")
        self.call("/api/categories/undo", body)
        self.done_writing()

    def conflicts(self):
        code, r = self.call("/api/categories/conflicts")
        items = [x.get("id") for x in r.get("items") or [] if isinstance(x, dict)]
        ids = items[:3] if items and self.rnd.random() < 0.8 else copy.deepcopy(self.rnd.choice(ODD_IDS))
        take = self.rnd.choice(["mm", "mine", "mine", "x", None])
        self.note("conflicts %s %r" % (str(ids)[:40], take))
        self.remember(ids, "")
        self.call("/api/categories/conflicts", {"ids": ids, "take": take, "background": self.queue_rnd.random() < 0.5})
        self.done_writing()

    def sync(self):
        self.note("sync")
        before = self.run.app.bericht_status().get("as_of")
        self.syncing = True
        try:
            res = self.run.app.do_run(False, True)
        finally:
            self.syncing = False
        forced = any(f["severity"] == "error" for f in service.check_config(self.run.app.ledger, self.run.app.categories_raw, self.run.app.config)) \
            if self.run.app.ledger is not None else False
        if not self.offline_mm and not forced:          # (settings saved "anyway" despite errors: a rule may refuse -- said, nothing written)
            self.t.assertNotEqual(res.get("status"), "error", "sync: %s" % res)
        self.synced = res.get("status") not in ("error", "unavailable")
        self.run.app.rebuild_report(wait=True)
        # each report its own as_of: the page draws anew only when it differs from the one it holds (to the second, a report built
        # within the second of the one before stayed unshown)
        self.t.assertNotEqual(self.run.app.bericht_status().get("as_of"), before, "a report built anew with the as_of of the one before")

    def moneymoney(self):
        """You, in MoneyMoney: a category of your own, a new booking, one deleted, an account renamed -- or it is not running."""
        w, rnd = self.w, self.rnd
        accounts = [a for a in w.accounts if not a["group"] and not a.get("portfolio")]
        kind = rnd.choice(["category", "category", "booking", "booking", "delete", "rename", "offline"])
        with w.lock:
            if kind == "category" and w.txs:
                x = rnd.choice(w.txs)
                paths = list(w.category_paths().values())
                x["categoryPath"] = rnd.choice(paths) if paths and rnd.random() < 0.8 else ""
                x["category"] = x["categoryPath"].split("\\")[-1]
                self.cats.setdefault(x["id"], set()).add(x["categoryPath"])
                self.note("MoneyMoney: category of %d" % x["id"])
            elif kind == "booking" and accounts:
                a = rnd.choice(accounts)
                amount = rnd.choice([0.0, 0.01, -0.01, round(rnd.uniform(-5000, 5000), 2), 9999999.99, -9999999.99])
                day = rnd.choice([w.today, w.today - timedelta(rnd.randrange(1, 400)), w.start, D.month_end(w.today)])
                day = max(day, w.start)
                w._id += 1
                w.txs.append({"id": w._id, "accountUuid": a["uuid"], "bookingDate": D.stamp(day), "valueDate": D.stamp(day),
                              "amount": amount, "currency": a["currency"], "name": rnd.choice(ODD_NAMES[:12]) or "Neu", "purpose": "",
                              "category": "", "categoryPath": "", "categoryUuid": "", "accountNumber": "", "bankCode": "",
                              "booked": True, "checkmark": False, "comment": "", "bookingText": ""})
                a["balance"][0][0] = round(a["balance"][0][0] + amount, 2)
                self.cats[w._id] = {""}
                self.note("MoneyMoney: booking %.2f on %s" % (amount, day))
            elif kind == "delete" and w.txs:
                x = rnd.choice(w.txs)
                a = next((a for a in w.accounts if a["uuid"] == x["accountUuid"]), None)
                w.txs.remove(x)
                if a is not None and x.get("booked", True):
                    a["balance"][0][0] = round(a["balance"][0][0] - x["amount"], 2)
                self.deleted.add(x["id"])
                self.note("MoneyMoney: deleted %d" % x["id"])
            elif kind == "rename" and accounts:
                a = rnd.choice(accounts)
                a["name"] = rnd.choice(ODD_NAMES[1:]) or "Konto"
                self.note("MoneyMoney: account renamed")
            elif kind == "offline":
                self.offline_mm = not self.offline_mm
                self.note("MoneyMoney %s" % ("not running" if self.offline_mm else "running again"))
        if kind == "offline":
            self.written_by_itself()
            self.check_waits()

    def back_to_kontor(self):
        """You come back to Kontor at the Mac (/api/sync/look) -- now and then after a fetch in MoneyMoney that brought nothing new,
        a while after the last read or right after it. Read longer ago than RETURN_SYNC, MoneyMoney running, the automatic sync
        on, nothing waiting for MoneyMoney: synced (what the steps changed in MoneyMoney before -- categories, bookings, names --
        read: the balances checked after it are MoneyMoney's); just read and nothing new: not -- the sync is due once the minute
        is up. Either way the times at the bottom left are the last read's ("MM -> Kontor") and the newest fetch of what was read
        ("Banken -> MM"). (A category read on coming back, and the times after a restart: tests/test_e2e.py.)"""
        rnd, app = self.back_rnd, self.run.app
        if rnd.random() < 0.4:
            with self.w.lock:                       # a fetch in MoneyMoney without anything new: only the fetch times move
                for a in self.w.accounts:
                    if a.get("refreshTimestamp") is not None and rnd.random() < 0.7:
                        a["refreshTimestamp"] = a["refreshTimestamp"] + timedelta(minutes=rnd.randint(1, 600))
            self.note("MoneyMoney: fetched, nothing new")
        old = rnd.random() < 0.7
        if old and app.ledger_time is not None:
            app.ledger_time -= timedelta(seconds=service.RETURN_SYNC + rnd.randint(1, 86400))
        before, waiting = app.ledger_time, app.mm_retry_at is not None and app.retry_reason not in ("new data", "back to Kontor")
        stale = app.read_stale(__import__("time").time())          # (also from a look before that did not sync)
        news = not self.offline_mm and service.account_sig(service.accounts_from_export(self.w.bridge(True).export_accounts())) != app._capture_sig
        sched = app.config.get("schedule") if isinstance(app.config.get("schedule"), dict) else None
        had = sched.get("automatic", True) if sched is not None else None
        auto = rnd.random() < 0.85                  # (the worlds keep it off: no scheduler runs in the tests -- on for this look)
        if sched is not None:
            sched["automatic"] = auto
        else:
            auto = app.config.get("schedule") is None or bool((app.config.get("schedule") or {}).get("automatic", True))
        self.note("back to Kontor (%s%s)" % ("read long ago" if stale else "just read", "" if auto else ", automatic sync off"))
        real = service.is_running
        service.is_running = lambda: not self.offline_mm
        self.syncing = True
        try:
            app._captured_at = 0
            started = app.look_now()
            for th in [x for x in __import__("threading").enumerate() if x.name == "kontor-look"]:
                th.join(60)
        finally:
            service.is_running = real
            self.syncing = False
            if sched is not None:
                sched["automatic"] = had
        self.t.assertEqual(started, auto and not app.running, "back to Kontor: looked")
        new_data = app.last_result is not None and app.ledger_time != before
        if auto and stale and not self.offline_mm and not waiting and app.ledger is not None:
            self.t.assertTrue(new_data or (app.last_result or {}).get("status") in ("error", "unavailable"),
                              "back to Kontor after a while: not synced (%s)" % app.last_result)
        if not stale and not news and not waiting:      # (new balances or fetch times: synced at once, as before)
            self.t.assertEqual(app.ledger_time, before, "back to Kontor right after a read: synced again")
            if auto and not self.offline_mm and app.ledger_time is not None:
                self.t.assertEqual(app.retry_reason, "back to Kontor", "back to Kontor right after a read: no sync to follow")
                self.t.assertLessEqual(app.mm_retry_at, app.ledger_time.timestamp() + service.RETURN_SYNC + 0.01)
        self.synced = new_data and (app.last_result or {}).get("status") not in ("error", "unavailable")
        self.check_times()
        return new_data

    def check_times(self):
        """The bottom left: "MM -> Kontor" the last read, "Banken -> MM" as the ledger read holds it -- not an older answer kept."""
        app = self.run.app
        code, st = self.call("/api/status")
        mm = st.get("moneymoney") or {}
        self.t.assertEqual(mm.get("as_of"), app.ledger_time.strftime("%Y-%m-%d %H:%M") if app.ledger_time else None, "MM -> Kontor")
        shown = (mm.get("bank_fetch") or {}).get("newest")
        app._bankabruf_cache = (None, None)
        fresh = (app.bankabruf() or {}).get("newest")
        self.t.assertEqual(shown, fresh, "Banken -> MM: an older answer kept")

    def save_config(self, cfg, rules=False):
        body = {"config": cfg}
        if rules:
            body["rules_seen"] = [self.run.app.config.get(k) or [] for k in service.RULE_SECTIONS]
        code, r = self.call("/api/config", body)
        if code == 409 and r.get("findings") and self.rnd.random() < 0.5:
            self.note("anyway")
            body["anyway"] = True
            code, r = self.call("/api/config", body)
        if code == 200:
            self.call("/api/report/rebuild", {})          # as the page does after saving
        return code, r

    def areas(self):
        cfg = copy.deepcopy(self.run.app.config)
        areas = cfg.setdefault("areas", [])
        rnd = self.rnd
        refs = ["%s | %s" % (a["uuid"], a["name"]) for a in self.w.accounts]
        kind = rnd.choice(["rename", "move", "add", "remove", "order", "main", "share", "kind", "twice", "empty"])
        if kind == "rename" and areas:
            rnd.choice(areas)["name"] = rnd.choice(ODD_NAMES)
        elif kind == "move" and areas and refs:
            a = rnd.choice(areas)
            a["accounts"] = list(a.get("accounts") or []) + [rnd.choice(refs)]
            for b in areas:
                if b is not a and rnd.random() < 0.5:
                    b["accounts"] = [x for x in b.get("accounts") or [] if x not in a["accounts"]]
        elif kind == "add":
            areas.append({"id": "seq-%d" % rnd.randrange(10 ** 6), "name": rnd.choice(ODD_NAMES), "kind": rnd.choice(["private", "company", "gbr", "x", ""]),
                          "accounts": [rnd.choice(refs)] if refs and rnd.random() < 0.6 else []})
        elif kind == "remove" and areas:
            areas.remove(rnd.choice(areas))
        elif kind == "order":
            rnd.shuffle(areas)
        elif kind == "main" and areas:
            for a in areas:
                a["main_area"] = rnd.random() < 0.3
        elif kind == "share" and areas:
            rnd.choice(areas)["share"] = rnd.choice(ODD_NUMBERS + [0.5, 1, 0.3333])
        elif kind == "kind" and areas:
            v = rnd.choice(["private", "company", "gbr", "person", "", None, 5])
            a = rnd.choice(areas)
            a["kind"] = v
            # its legal form as well (Bereiche -> Rechtsform: one of the list, or a value none of them) -- drawn apart from the
            # sequence's own chance, so the sequences found before stay as they were
            a["form"] = random.Random("%s|%s|%s" % (a.get("id"), a.get("name"), v)).choice(list(report.FORMS) + ["", "gbr", "Kapitalgesellschaft", None, 5, []])
        elif kind == "twice" and len(areas) > 1 and areas[0].get("accounts"):
            areas[1]["accounts"] = list(areas[1].get("accounts") or []) + [areas[0]["accounts"][0]]
        elif kind == "empty" and areas:
            rnd.choice(areas)["accounts"] = []
        self.note("areas: %s" % kind)
        self.save_config(cfg)
        # whatever was sent: an area keeps a legal form of the list or none, and its kind follows the form it has
        for x in self.run.app.config.get("areas") or []:
            f = x.get("form")
            self.t.assertTrue(f is None or f in report.FORMS, "a form not of the list kept: %r" % (f,))
            self.t.assertTrue(f is None or x.get("kind") == ("private" if f == "private" else "company"), "kind %r beside form %r" % (x.get("kind"), f))

    def rules(self):
        cfg = copy.deepcopy(self.run.app.config)
        rnd = self.rnd
        sec = rnd.choice(list(service.RULE_SECTIONS))
        rules = cfg.setdefault(sec, [])
        kind = rnd.choice(["remove", "twice", "field", "field", "date", "empty"])
        if kind == "remove" and rules:
            rules.remove(rnd.choice(rules))
        elif kind == "twice" and rules:
            rules.append(copy.deepcopy(rnd.choice(rules)))
        elif kind in ("field", "date") and rules:
            r = rnd.choice(rules)
            keys = [k for k in r if not isinstance(r[k], (dict, list))] or list(r)
            if keys:
                k = rnd.choice(keys)
                r[k] = rnd.choice(ODD_DATES) if kind == "date" else rnd.choice(ODD_NUMBERS + ODD_NAMES[:6])
            if isinstance(r.get("interest"), dict) and rnd.random() < 0.5:
                for x in r["interest"].get("rate_list") or []:
                    x["percent"] = rnd.choice([-5, 0, 1000, "x", None, 3.25])
        elif kind == "empty":
            rules.append({})
        self.note("rules: %s %s" % (sec, kind))
        self.save_config(cfg, rules=True)

    def settings(self):
        rnd = self.rnd
        kind = rnd.choice(["period", "without", "positions", "dry_run", "balance"])
        self.note("settings: %s" % kind)
        if kind == "period":
            self.call("/api/categories/areas", {"period": {"from": rnd.choice(ODD_DATES + ["2025-01-01", ""]), "to": rnd.choice(ODD_DATES + ["2026-12-31", ""])}, "wait": True})
        elif kind == "without":
            ids = [a["id"] for a in self.run.app.config.get("areas") or []]
            self.call("/api/categories/areas", {"without": rnd.sample(ids, rnd.randint(0, len(ids))) if rnd.random() < 0.8 else rnd.choice([["x"], [5], "x", None]), "wait": True})
        elif kind == "positions":
            leaves = self.leaf_categories()
            cat = rnd.choice(leaves + ODD_CATEGORIES) if leaves else rnd.choice(ODD_CATEGORIES)
            self.call("/api/categories/positions", {"positions": {cat: rnd.choice(["Gehalt", "", "x", None, 5, "Sonstige Ausgaben"])}, "wait": True})
        elif kind == "dry_run":
            cfg = copy.deepcopy(self.run.app.config)
            cfg["dry_run"] = rnd.choice([True, False, False])
            self.save_config(cfg)
        elif kind == "balance":
            cfg = copy.deepcopy(self.run.app.config)
            cfg.setdefault("balance", {})["months_back"] = rnd.choice(ODD_NUMBERS + [1, 13, 60, 600])
            self.save_config(cfg)

    def meanwhile(self):
        """A small change of the settings (the language, the areas you categorise and their period) while the sync follows
        MoneyMoney (it reads the settings under RULES_LOCK and saves them a moment later): read, changed and saved in one go
        under the same lock -- the sync's older copy does not take it back (before, the language went back and an iPhone that
        had chosen English came back to a German sign-in)."""
        rnd = self.race_rnd
        ids = [a.get("id") for a in self.run.app.config.get("areas") or [] if isinstance(a.get("id"), str)]
        without = sorted(set(rnd.sample(ids, rnd.randint(0, len(ids)))))
        day = date(2026, 1, 1) + timedelta(days=rnd.randrange(300))
        period = {"from": rnd.choice(["", day.isoformat()]), "to": rnd.choice(["", (day + timedelta(days=rnd.randrange(400))).isoformat()])}
        lang, hold = rnd.choice(["de", "en"]), rnd.random() * 0.2
        self.note("meanwhile: language %s, areas left out %d, period %s–%s" % (lang, len(without), period["from"], period["to"]))
        started, failed = threading.Event(), []

        def follow():                                   # as the sync does when it follows a category renamed in MoneyMoney
            try:
                with service.RULES_LOCK:
                    cfg = copy.deepcopy(self.run.app.config)
                    started.set()
                    time.sleep(hold)
                    self.run.app.save_config(cfg)
            except BaseException as e:                  # (raised below, where the step is checked)
                failed.append(e)
                started.set()
        th = threading.Thread(target=follow)
        th.start()
        self.t.assertTrue(started.wait(60))
        try:
            got = [self.call("/api/language", {"language": lang}), self.call("/api/categories/areas", {"without": without, "period": period})]
            th.join(60)
            self.t.assertFalse(th.is_alive(), "the save meanwhile did not end")
            if failed:
                raise failed[0]
            self.t.assertEqual([c for c, _r in got], [200, 200], got)
            for cfg in (self.run.app.config, self.run.app.store.load("config.json")):
                self.t.assertEqual(((cfg.get("ui") or {}).get("language"), cfg.get("assign_without"), cfg.get("assign_from"), cfg.get("assign_to")),
                                   (lang, without, period["from"], period["to"]), "a change of the settings saved meanwhile was lost")
        finally:
            th.join(60)
            self.call("/api/language", {"language": "de"})

    # -- what must hold after every step ---------------------------------------------------------------------------------
    def plain(self, cat, mm=True):
        """A category to compare: as MoneyMoney has it (its names read as Kontor reads them, mm_bridge.as_read) -- or, mm=False,
        as you chose it on Kontor's pages."""
        c = categorize.norm_cat(as_read(str(cat or "")) if mm else str(cat or ""))
        return "" if c in self.none else c

    def check_writes(self, sync):
        """What reached MoneyMoney since the last look: categories only on your transactions (one you chose or one it had
        before), bookings only into accounts without a bank -- and only in a sync."""
        written = [x for b in self.bridges for x in b.written]
        new, self.seen_written = written[self.seen_written:], len(written)
        offline = {a["uuid"] for a in self.w.accounts if not a["group"] and not a.get("iban") and not a.get("portfolio")}
        paths = self.w.category_paths()
        for x in new:
            if x[0] == "set":
                tid, cat = int(x[1]), self.plain(paths.get(x[2] or "", x[2] or ""))
                self.t.assertIn(tid, self.mine, "a category on a transaction you did not assign: %s" % (x,))
                # (one you chose: as the pages write it -- or, typed with MoneyMoney's backslashes, as MoneyMoney writes it: mm_categories.resolve)
                ok = {self.plain(c) for c in self.cats.get(tid, set())} | {self.plain(c, mm="\\" in c) for c in self.chosen.get(tid, set())}
                self.t.assertIn(cat, ok, "a category you did not choose: %s (allowed %s)" % (x, sorted(ok)))
            elif x[0] == "add":
                self.t.assertIn(x[1], offline, "a booking into an account with a bank: %s" % (x,))
                if (x[1], x[2]) in self.hand:          # one you typed in and clicked (Buchung von Hand): once, any time
                    self.hand.remove((x[1], x[2]))
                    continue
                self.t.assertTrue(sync, "a booking outside a sync: %s" % (x,))
            else:
                self.t.fail("MoneyMoney was asked to write %s" % (x,))
        self.t.assertEqual(self.w.not_in_mm, [], "sent to MoneyMoney as a category it has no such (only its own id, name or path go there)")
        with self.w.lock:                          # what MoneyMoney holds now: each category one it may hold
            for x in self.w.txs:
                self.cats.setdefault(x["id"], set()).add(x.get("categoryPath") or "")

    def by_hand(self):
        """Buchung von Hand, now and then between the edits: into an offline account it is booked once, exactly as typed (the
        same form again writes nothing); into one with a bank, a depot, with no amount or a category MoneyMoney lacks: refused
        with a message, nothing written. While MoneyMoney is closed it waits instead (waits_by_hand)."""
        rnd, w, app = self.hand_rnd, self.w, self.run.app
        with w.lock:
            accs = [a for a in w.accounts if not a["group"]]
            n0 = len(w.txs)
        offline = [a["uuid"] for a in accs if not a.get("iban") and not a.get("portfolio")]
        if not accs:                               # (a world without accounts by now -- none to book into, none to refuse)
            return
        acc = rnd.choice(offline if offline and rnd.random() < 0.75 else [a["uuid"] for a in accs])
        leaves = [p for p, c in mm_categories.index(app.categories_raw).items() if mm_categories.assignable(mm_categories.index(app.categories_raw), p) is None]
        day = w.today - timedelta(days=rnd.randint(0, 90))
        body = {"key": "seq%017d" % rnd.randrange(10 ** 17), "account": acc, "date": day.isoformat(),
                "name": rnd.choice(["Hand", "Bargeld", "", "Ä" * 120, "Kiosk\u2028\u202e"]), "purpose": rnd.choice(["", "Zweck", "Zeile 1\nZeile 2"]),
                "amount": rnd.choice([-12.34, 0.01, 999.99, -250.0, 0, 0.004, 1.005, -0.125, 664430465.69, -1234567890.12]),
                "category": rnd.choice(["", "", "Gibt es nicht"] + rnd.sample(leaves, min(2, len(leaves))))}
        if not body["name"] and not body["purpose"]:
            body["purpose"] = "Zweck"
        led = app.ledger
        cents = body["amount"] in (-12.34, 0.01, 999.99, -250.0, 664430465.69, -1234567890.12)     # whole cents (1,005: refused -- shown 1,01, it would book 1,00)
        fine = (led is not None and acc in offline and led.writable(acc, app.config) and abs(body["amount"]) >= 0.005 and cents
                and (not body["category"] or body["category"] in leaves))
        self.note("by hand %s into %s" % (body["amount"], "an offline account" if acc in offline else "an account with a bank"))
        self.hand.append((acc, day))
        code, r = self.run.call("/api/transactions/manual", body)
        self.t.assertIn(code, (200, 400, 403, 409, 503), r)
        with w.lock:
            n1 = len(w.txs)
            new = dict(w.txs[-1]) if n1 > n0 else None
        if not (code == 200 and r.get("ok")):
            self.hand.remove((acc, day))
            self.t.assertFalse(fine, "refused: %s %s" % (code, r))
            self.t.assertTrue(r.get("error") or r.get("text"), r)
            self.t.assertEqual(n1, n0, "written though refused: %s" % r)
            return
        self.t.assertTrue(acc in offline and abs(body["amount"]) >= 0.005 and cents, "booked where it may not: %s" % body)
        if self.offline_mm:
            self.t.assertEqual((r.get("waits"), n1), (True, n0), r)
            return self.waits_by_hand(body)
        self.t.assertEqual(n1, n0 + 1)
        name = body["name"].replace("\u2028", "").replace("\u202e", "")                # (control and format characters dropped)
        self.t.assertEqual((new["accountUuid"], new["amount"], new["name"], new["purpose"]), (acc, body["amount"], name, body["purpose"]))
        code, again = self.run.call("/api/transactions/manual", body)
        self.t.assertEqual((code, again.get("again"), again.get("ok")), (200, True, True), again)
        code, other = self.run.call("/api/transactions/manual", dict(body, amount=round(body["amount"] - 1, 2)))     # its key, other figures
        self.t.assertEqual(code, 409, other)
        with w.lock:
            self.t.assertEqual(len(w.txs), n1, "the same form booked twice")

    def waits_by_hand(self, body):
        """One that waits for MoneyMoney: kept once; now and then withdrawn, or the same typed in MoneyMoney by hand meanwhile
        (named otherwise there). Two alike at a time: test_e2e (test_booking_by_hand_waits_while_moneymoney_is_closed)."""
        rnd, w, key = self.wait_rnd, self.w, body["key"]
        slot = lambda b: (b["account"], b["date"], b["amount"])
        self.note("... waits for MoneyMoney")
        code, again = self.run.call("/api/transactions/manual", body)
        self.t.assertEqual((code, again.get("again"), again.get("waits")), (200, True, True), again)
        self.t.assertEqual(self.run.call("/api/transactions/manual", dict(body, amount=round(body["amount"] - 1, 2)))[0], 409)
        if rnd.random() < 0.25 or any(slot(b) == slot(body) for b, _ in self.waits.values()):
            self.note("... withdrawn")
            code, r = self.run.call("/api/transactions/manual/withdraw", {"keys": [key]})
            self.t.assertEqual((code, r.get("withdrawn"), r.get("busy")), (200, 1, 0), r)
            self.t.assertEqual(self.run.call("/api/transactions/manual", body)[0], 409)          # (that form books no more)
            self.hand.remove((body["account"], date.fromisoformat(body["date"])))
            return
        typed = None
        if rnd.random() < 0.35:
            with w.lock:
                a = next(a for a in w.accounts if a["uuid"] == body["account"])
                w._id += 1
                typed = w._id
                day = date.fromisoformat(body["date"])
                w.txs.append({"id": typed, "accountUuid": a["uuid"], "bookingDate": D.stamp(day), "valueDate": D.stamp(day), "amount": body["amount"],
                              "currency": a["currency"], "name": "Dort getippt", "purpose": "", "category": "", "categoryPath": "", "categoryUuid": "",
                              "accountNumber": "", "bankCode": "", "booked": True, "checkmark": False, "comment": "", "bookingText": ""})
                a["balance"][0][0] = round(a["balance"][0][0] + body["amount"], 2)
                self.cats[typed] = {""}
            self.note("... typed in MoneyMoney meanwhile")
        self.waits[key] = (body, typed)

    def check_waits(self):
        """What waited is in MoneyMoney exactly once, within seconds of it running again -- or not, with the reason, where MoneyMoney
        has one like it by then or refuses it; closed: still waiting, nothing of it there."""
        if not self.waits:
            return
        state = lambda: {x["key"]: x for x in self.run.call("/api/transactions/manual")[1]["items"]}
        end = time.time() + 4 * service.WRITE_LOOK + 40
        kept = state()
        while not self.offline_mm and time.time() < end and any(x["state"] in ("waits", "tried") for x in kept.values()):
            time.sleep(0.05); kept = state()
        self.done_writing()
        for key, (body, typed) in list(self.waits.items()):
            x, day = kept.get(key), date.fromisoformat(body["date"])
            name = body["name"].replace("\u2028", "").replace("\u202e", "")
            with self.w.lock:
                like = [t for t in self.w.txs if t["accountUuid"] == body["account"] and t["bookingDate"] == D.stamp(day) and t["amount"] == body["amount"]]
            sent = [b for br in self.bridges for b in br.written if b[0] == "add" and b[1:4] == (body["account"], day, body["amount"])]
            if self.offline_mm:
                self.t.assertEqual((x or {}).get("state"), "waits", "a booking by hand that waits: %s" % x)
                continue
            if x is None:                              # booked: there, as typed
                self.t.assertTrue(sent, "gone from what waits, never booked: %s" % body)
                self.t.assertTrue(any((t["name"], t["purpose"]) == (name, body["purpose"]) for t in like), "not as typed: %s" % body)
                self.t.assertFalse(typed and any(t["id"] == typed for t in like), "booked beside the same one typed there")
            else:
                self.t.assertIn(x["state"], ("there", "refused"), x); self.t.assertTrue(x["why"], x)
                if x["state"] == "there":
                    self.t.assertTrue(like, "said to be there, it is not: %s" % body)
                    self.t.assertFalse(typed is None and all(t["name"] == name and t["purpose"] == body["purpose"] for t in like) and sent, "booked and said not to be")
                self.t.assertEqual(self.run.call("/api/transactions/manual/withdraw", {"keys": [key]})[1].get("withdrawn"), 1)
                self.hand.remove((body["account"], day))
            del self.waits[key]

    # -- receipts: a file for one transaction or for a selection (stored once, linked to each), linked at the Mac or out of the
    # receipts folder, taken off again (with the file or without) --------------------------------------------------------------
    RECEIPT_BYTES = [b"%PDF-1.4 Rechnung A", b"%PDF-1.4 Rechnung B", b"\x89PNG\r\n\x1a\n Quittung"]

    def receipts(self):
        rnd = self.receipt_rnd
        listed = [t["id"] for t in (self.call("/api/transactions?limit=100000")[1].get("transactions") or [])]
        before = self.receipt_entries()
        kind = rnd.choice(["upload", "upload", "upload", "folder", "outside", "remove", "remove"])
        if kind == "remove":
            if not before:
                return
            e = rnd.choice(before)
            delete = rnd.random() < 0.6
            self.note("receipt %s off %s%s" % (e["id"][:6], e.get("tx_id"), " with its file" if delete else ""))
            code, r = self.call("/api/receipts/remove", {"id": e["id"], "delete_file": delete})
            self.t.assertTrue(code == 200 and r.get("ok"), r)
            after = self.receipt_entries()
            self.t.assertEqual(len(after), len(before) - 1)
            full = self.receipt_file(e)
            if delete and not e.get("external") and not any(self.receipt_file(x) == full for x in after):
                self.t.assertFalse(os.path.exists(full), "the file of the last link stays: %s" % e["path"])
            else:                                       # still linked to another, kept, or outside the folder: never deleted
                self.t.assertTrue(os.path.exists(full), "a file still linked, kept or outside was deleted: %s" % e["path"])
            return
        n = 1 if rnd.random() < 0.3 or len(listed) < 2 else rnd.randint(2, min(6, len(listed)))
        ids = rnd.sample(listed, min(n, len(listed))) if listed else []
        odd = rnd.random() < 0.12
        if odd:
            ids = ids + [rnd.choice([10 ** 12, -987654, "x", None, 1.5])]          # one Kontor does not hold, or no id at all
        if rnd.random() < 0.1 and ids:
            ids = ids + ids[:1]                                                      # the same twice: linked once
        body = {"tx_ids": ids} if len(ids) != 1 or rnd.random() < 0.5 else {"tx_id": ids[0]}
        if kind == "upload":
            data = rnd.choice(self.RECEIPT_BYTES)
            path, body = "/api/receipts/upload", dict(body, file_name=rnd.choice(["Rechnung.pdf", "r.pdf", "Quittung.png"]) if data[:4] == b"%PDF" else "Quittung.png",
                                                      content=base64.b64encode(data).decode(), create_folder=True)
        elif kind == "folder":
            rel = "eigen/%s.pdf" % rnd.choice(["a", "b", "c"])
            full = os.path.join(self.run.dir, "Belege", rel)
            os.makedirs(os.path.dirname(full), exist_ok=True)
            if not os.path.exists(full):
                with open(full, "wb") as f:
                    f.write(b"%PDF-1.4 " + rel.encode())
            path, body = "/api/receipts/link", dict(body, path=rel)
            if "tx_id" in body:                                                      # one transaction: the old way links again (as before)
                body = {"tx_ids": [body["tx_id"]], "path": rel}
        else:
            if self.outside is None:
                self.outside = tempfile.mkdtemp(prefix="kontor-outside-")
            full = os.path.join(self.outside, "%s.pdf" % rnd.choice(["Vertrag", "Police"]))
            if not os.path.exists(full):
                with open(full, "wb") as f:
                    f.write(b"%PDF-1.4 " + os.path.basename(full).encode())
            path, body = "/api/receipts/link", {"tx_ids": body.get("tx_ids") or [body.get("tx_id")], "path": full, "external": True}
        self.note("receipt %s for %s" % (kind, json.dumps(ids, default=str)[:80]))
        code, r = self.call(path, body)
        after = self.receipt_entries()
        sent = body.get("tx_ids") if "tx_ids" in body else [body.get("tx_id")]
        known = all(isinstance(i, int) and not isinstance(i, bool) and i in listed for i in sent)
        if "tx_id" in body and body["tx_id"] is None:   # one transaction named as none: filed without one (as the page does)
            known = True
        if not known or not sent:
            self.t.assertEqual(code, 400, r)
            self.t.assertEqual(after, before, "a refused receipt changed the index")
            return
        self.t.assertEqual(code, 200, r)
        got = r.get("entries") or [r["entry"]]
        self.t.assertEqual([e["tx_id"] for e in got], list(dict.fromkeys(sent)))              # one entry each, in the order sent
        files = {self.receipt_file(e) for e in got}
        self.t.assertEqual(len(files), 1, "one file for all of them: %s" % files)
        self.t.assertTrue(os.path.isfile(files.pop()))
        new = [e for e in after if e["id"] not in {x["id"] for x in before}]
        self.t.assertEqual(len(new), len([e for e in got if e.get("same") != "had"]), "a transaction linked to the file already got a second link")

    def receipt_entries(self):
        code, r = self.call("/api/receipts")
        self.t.assertEqual(code, 200, r)
        return sorted(r.get("entry_list") or [], key=lambda e: e["id"])

    def receipt_file(self, e):
        return os.path.normpath(e["path"] if e.get("external") else os.path.join(self.run.dir, "Belege", e["path"]))

    def check_receipts(self):
        """Every receipt Kontor keeps: its file is there (one in the receipts folder in it), a transaction links one file at most
        once through a selection, and the list of transactions counts them as the index does."""
        entries = self.receipt_entries()
        folder = os.path.realpath(os.path.join(self.run.dir, "Belege"))
        for e in entries:
            full = self.receipt_file(e)
            self.t.assertTrue(os.path.isfile(full), "a linked file is gone: %s" % e["path"])
            if not e.get("external"):
                self.t.assertTrue(os.path.realpath(full).startswith(folder + os.sep), e["path"])
        pairs = [(e.get("tx_id"), self.receipt_file(e)) for e in entries]
        self.t.assertEqual(len(pairs), len(set(pairs)), "one file linked twice to a transaction")
        counts = {}
        for e in entries:
            if e.get("tx_id") is not None:
                counts[e["tx_id"]] = counts.get(e["tx_id"], 0) + 1
        listed = {t["id"]: t.get("receipts", 0) for t in (self.call("/api/transactions?limit=100000")[1].get("transactions") or [])}
        for tid, n in counts.items():
            if tid in listed:
                self.t.assertEqual(listed[tid] or 0, n, "receipts of %s" % tid)

    def check(self, sync=False, every_request=False):
        self.check_writes(sync)
        run, app = self.run, self.run.app
        if app.ledger is not None:                           # (while the report of the step is still being built: check_kept looks again after it)
            for p in self.few_pages():
                self.call(p)
        if sync and self.synced and not self.offline_mm and app.ledger is not None:   # what Kontor read is what MoneyMoney holds (without what it plans)
            with self.w.lock:
                held = {a["uuid"]: round(a["balance"][0][0], 2) for a in self.w.accounts if not a["group"]}
            read = {u: round(a.balance, 2) for u, a in app.ledger.fork().without_planned().accounts.items() if u in held}
            self.t.assertEqual(read, {u: v for u, v in held.items() if u in read}, "balances after the sync")
        run.wait_report()
        ds = app.dataset()
        no_nan(json.dumps(ds, default=str))
        finite(ds, "dataset")
        if ds.get("empty"):
            return
        resolved = {b["id"]: {a.uuid for a in b["leaves"]} for b in service.bereiche_for(app.ledger, app.config)} if app.ledger is not None else {}
        for key, area in (ds.get("areas") or {}).items():
            self.t.assertNotIn("error", area, key)
            for m, u in (area.get("cashflow") or {}).get("reconciliation", {}).items():
                for check, why in (("unexplained", "reasons"), ("diff_cash", "reasons_cash")):
                    reasons = {g[0] for g in u.get(why) or []}       # a difference: each part named (an opening balance, a correction ...)
                    self.t.assertTrue(abs(u[check]) < 0.005 or (reasons and "ue_rest" not in reasons), "%s %s: %s=%s %s" % (key, m, check, u[check], u.get(why)))
            nw = (area.get("balance") or {}).get("net_worth") or {}
            mine = resolved.get(key)                    # the area's accounts as Kontor resolves them (groups, the root)
            if nw and mine is not None and app.ledger is not None:
                accs = app.ledger.accounts
                euro = round(sum(a.balance for u, a in accs.items() if u in mine and not getattr(a, "group", False) and a.currency == "EUR"), 2)
                now = max((m for m in nw if m <= self.w.today.strftime("%Y-%m")), default=None)
                if now is not None:
                    self.t.assertAlmostEqual(nw[now], euro, 2, "%s: net worth %s" % (key, now))
        self.check_open_list()
        self.check_setup(ds)
        self.check_kept()
        self.check_planning()
        paths = get_requests(self.w, ds)
        for path in paths if every_request else ["/api/status", "/api/dataset", "/api/config", "/api/categories/written",
                                                 "/api/categories/unassigned?min="] + self.rnd.sample(paths, min(5, len(paths))):
            raw = "/export/" in path or "/package/" in path
            code, body = run.call(path, raw=raw)
            self.t.assertEqual(code, 200, "%s: %s" % (path, body if not raw else body[:300]))
            if not raw:
                finite(body, path)

    def account_rows(self, area):
        """The rows of an area's planning called after an account: (section, account, kind) -> the row (one a category shares: not)."""
        out = {}
        for sek in ((area.get("cashflow") or {}).get("sections") or []):
            for z in sek["rows"]:
                if sek["name"] in ("investing", "financing") and z.get("account") and z["kind"] in ("account", "payback", "repayment", "interest", "drawdown") and not z.get("details"):
                    out[(sek["name"], z["account"], z["kind"])] = z["row"]
        return out

    def planning(self):
        """A value of your own in the planning, on a row called after an account (as the page saves it)."""
        ds = self.run.app.dataset()
        rows = [(key, k, row, a["plan_months"]) for key, a in (ds.get("areas") or {}).items() if "error" not in a and a.get("plan_months")
                for k, row in sorted(self.account_rows(a).items())]
        if not rows:
            return
        key, k, row, months = self.plan_rnd.choice(rows)
        month, v = self.plan_rnd.choice(months[:12]), round(self.plan_rnd.uniform(-900, 900), 2)
        self.note("plan %s/%s %s" % (k[0], row[:30], month))
        code, r = self.call("/api/plan", {"area": key, "row": "%s/%s" % (k[0], row), "month": month, "value": v})
        self.t.assertEqual(code, 200, r)
        self.planned[(key,) + k] = (month, v)
        if self.plan_rnd.random() < 0.6:            # ... and the account renamed in MoneyMoney (by chance it is hardly ever this one)
            with self.w.lock:
                acc = next((x for x in self.w.accounts if x["uuid"] == k[1]), None)
                if acc is not None:
                    acc["name"] = self.plan_rnd.choice(ODD_NAMES[1:] + ["Neu benannt", "Neu benannt"]) or "Konto"
                    self.note("MoneyMoney: its account renamed")

    def check_planning(self):
        """What you typed into the planning still stands on its account's row, whatever that is called by now (plan_names) -- as long
        as the account is in that area and has the row."""
        ds = self.run.app.dataset()
        for (key, *k), (month, v) in list(self.planned.items()):
            area = (ds.get("areas") or {}).get(key)
            row = self.account_rows(area).get(tuple(k)) if area and "error" not in area else None
            mine = (self.run.app.plan_for(key).get("rows") or {})
            if row is None:                         # (no row, no account there any more: what becomes of it then is not looked at)
                self.planned.pop((key, *k))
                continue
            stands = (mine.get("%s/%s" % (k[0], row)) or {}).get("amounts") or {}
            self.t.assertEqual(stands.get(month), v, "planning: %s/%s does not hold its own value; there: %s" % (k[0], row, sorted(mine)))

    def check_setup(self, ds):
        """The setup's steps after every edit: each finding of the check at exactly one step, no step done with an error, the
        accounts that wait those of the page Konten, the areas done as soon as some are saved."""
        app = self.run.app
        code, r = self.call("/api/setup/steps")
        self.t.assertEqual(code, 200, r)
        steps, cfg = r["steps"], app.config
        for k, s in steps.items():
            self.t.assertFalse(s["done"] and any(f["severity"] == "error" for f in s["findings"]), "%s done with an error: %s" % (k, s))
        if app.ledger is None:
            return
        want = [(f["severity"], f["text"]) for f in core.check_config(app.ledger, app.categories_raw, cfg) if f["severity"] in ("error", "warning")]
        self.t.assertEqual(sorted((f["severity"], f["text"]) for s in steps.values() for f in s["findings"]), sorted(want), "the steps against the check")
        fits = lambda k: not any(f["severity"] == "error" for f in steps[k]["findings"])
        accounts = [a for a in app.ledger.accounts.values() if not a.group]
        self.t.assertEqual(steps["accounts"]["open"], len(ds.get("accounts_new") or []), "accounts to confirm")
        self.t.assertEqual(steps["accounts"]["done"], bool(accounts) and not steps["accounts"]["open"] and fits("accounts"))
        self.t.assertEqual(steps["connect"]["done"], bool(accounts) and fits("connect"))
        self.t.assertEqual(steps["areas"]["done"], bool(cfg.get("areas")) and fits("areas"))
        self.t.assertEqual(steps["rules"]["done"], any(cfg.get(x) for x in service.RULE_SECTIONS) and fits("rules"))

    def state(self):
        """What the service works its pages out from (the look writing by itself or a report finishing meanwhile changes it: a
        comparison is then made once more)."""
        app = self.run.app
        return (json.dumps(categorize.load(app.store), sort_keys=True, default=str), id(app.ledger), app.rebuild_running,
                tuple((t.id, t.mm_category_path, t.category_path) for t in app.ledger.txs), app.bericht_status().get("as_of"))

    def few_pages(self):
        paths = kept_requests(self.run.app, self.w.today)
        return paths[:3] + sorted(paths[3:], key=lambda p: random.Random("%d %s" % (self.seed, p)).random())[:4]

    def check_kept(self):
        """What the service keeps of its pages (App.keep: the report, the tax, the VAT returns, the positions, what is due) is what
        it works out now, whatever the steps changed -- the same few pages after every step, so each was kept before it."""
        app = self.run.app
        if app.ledger is None:
            return
        few = self.few_pages()
        app.writing_done(60)
        index = service._search_index(app)[::2]                # (what a search reads: taken over from the state before, transaction by transaction)
        app._search_idx = None
        self.t.assertTrue(index == service._search_index(app)[::2], "the search reads what a transaction said before")
        for _ in range(20):
            before = self.state()
            now = {p: self.call(p) for p in few}
            app.kept.clear()
            fresh = {p: self.call(p) for p in few}
            if self.state() != before:
                app.writing_done(60); self.run.wait_report()
                continue
            for p in few:
                self.t.assertEqual(now[p], fresh[p], "%s: kept is not what it is now" % p)
            return
        self.t.fail("the pages kept: what they rest on never stood still for a comparison")

    def check_open_list(self):
        """Kategorisieren as the service keeps it -- worked out ahead in the background, kept while nothing it rests on changed --
        is what it works out fresh now, whatever the steps changed (assignments, MoneyMoney, areas, settings, a sync)."""
        app = self.run.app
        if app.ledger is None:
            return
        app.writing_done(60)
        q = "/api/categories/unassigned?min=&max=&level=" + self.rnd.choice(["", "", "high", "low"])
        same = ("groups", "groups_total", "groups_shown", "levels", "open", "assigned", "assigned_sum", "open_sum", "period", "rule_proposals", "doubts")
        for _ in range(20):
            before = self.state()
            code, kept = self.call(q)
            with app._open_lock, app._hints_lock, app._proposals_lock:
                app._open_items = app._hints = app._proposals = app._doubts = None
            code2, fresh = self.call(q)
            if self.state() != before:
                app.writing_done(60); self.run.wait_report()
                continue
            self.t.assertEqual((code, {k: kept.get(k) for k in same}), (code2, {k: fresh.get(k) for k in same}), "Kategorisieren kept is not what it is now")
            return
        self.t.fail("Kategorisieren: what the list rests on never stood still for a comparison")

    def play(self, n):
        edits = [(self.assign, 5), (self.undo, 2), (self.conflicts, 1), (self.sync, 3), (self.moneymoney, 3), (self.areas, 2),
                 (self.rules, 2), (self.settings, 2)]
        for _ in range(n):
            edit = self.rnd.choices([e for e, _w in edits], [w for _e, w in edits])[0]
            try:
                edit()
                self.check(sync=edit == self.sync)
                if self.hand_rnd.random() < 0.15:
                    self.by_hand()
                    self.check()
                if self.receipt_rnd.random() < 0.2:
                    self.receipts()
                    self.check_receipts()
                if self.queue_rnd.random() < 0.15:
                    self.write_queue()
                    self.check()
                if self.back_rnd.random() < 0.15:
                    self.check(sync=self.back_to_kontor())
                if self.plan_rnd.random() < 0.2:
                    self.planning()
                    self.check()
                if self.race_rnd.random() < 0.1:
                    self.meanwhile()
                    self.check()
            except AssertionError as e:
                raise AssertionError("%s -- %s" % (e, self.where())) from None
        self.offline_mm = False
        self.note("sync at the end")
        try:
            self.check_waits()
        except AssertionError as e:
            raise AssertionError("%s -- %s" % (e, self.where())) from None
        self.sync()
        try:
            self.check(sync=True, every_request=True)
        except AssertionError as e:
            raise AssertionError("%s -- %s" % (e, self.where())) from None


class Found(unittest.TestCase):
    """What the sequences found, as fixed cases: ids that are no transaction numbers are rejected with a message (they were a
    service error); an area's share must be above 0 and at most all of it (10^15 was saved and only the sync refused the
    booking it led to); an area whose chosen accounts hold no account is named."""

    @classmethod
    def setUpClass(cls):
        cls.svc = Running(D.World("voll"))

    @classmethod
    def tearDownClass(cls):
        cls.svc.close()

    def test_ids_that_are_none(self):
        tx = self.svc.w.txs[0]["id"]
        for path in ("/api/categories/assign", "/api/categories/undo", "/api/categories/conflicts"):
            for ids in ([[1]], [{"a": 1}], [None], [True], [1.5], "5", 5, {"a": 1}):
                with self.subTest(path=path, ids=ids):
                    code, r = self.svc.call(path, {"ids": ids, "category": "Lebenshaltung", "take": "mm"})
                    self.assertEqual(code, 400, r)
                    self.assertTrue(r.get("error"), r)
        code, r = self.svc.call("/api/categories/undo", {"ids": [str(tx), tx]})       # digits as a text: a number
        self.assertEqual(code, 200, r)
        # an id named more than once is worked on once (it was taken back -- and counted -- once per mention), in the order sent
        code, r = self.svc.call("/api/categories/undo", {"ids": [str(tx), tx, " %d " % tx]})
        self.assertEqual((code, r["undone"] + r["changed"] + r["error"] + r["open"]), (200, 1), r)
        self.assertEqual(service.id_list([7, "7", 3, 7, " 3 ", -3, 12]), [7, 3, -3, 12])
        self.assertEqual(service.id_list(["7", -3, 12]), [7, -3, 12])
        self.assertEqual(service.id_list(None), [])
        # a text is a number only as a sign and digits 0-9: anything else gets Kontor's own message (not "invalid literal for int()")
        for ids in (["--5"], ["²"], ["٣"], ["1" * 5000], ["1e3"], ["0x10"], [""], ["+5"], ["5.0"], ["1_000"]):
            with self.subTest(ids=str(ids)[:20]):
                code, r = self.svc.call("/api/categories/assign", {"ids": ids, "category": "Lebenshaltung"})
                self.assertEqual((code, r.get("error")), (400, service.tr("s_umsaetze_ungueltig")))
        self.assertEqual(service.id_list([" 7 ", "-3", "0"]), [7, -3, 0])

    def test_share_of_an_area(self):
        app = self.svc.app
        # (no number at all -- a text, true -- is dropped when the settings are read, as every value of the wrong kind: no share)
        for share, bad in ((1e15, True), (0, True), (-0.5, True), (1.0000001, True), ("x", False), (True, False), (0.5, False), (1, False), (None, False)):
            cfg = copy.deepcopy(app.config)
            cfg["areas"][0]["share"] = share
            got = [f for f in service.check_config(app.ledger, app.categories_raw, service.merged_config(cfg)) if f["severity"] == "error" and "Anteil" in f["text"]]
            self.assertEqual(bool(got), bad, (share, got))
            # named by the check, but none for the figures and the rules (3.18.1: saved anyway, 10^30 stopped the report -- the tax
            # took the result times the share -- and a participation would have been booked with it)
            area = next((b for b in service.bereiche_for(app.ledger, service.merged_config(cfg)) if b["id"] == str(cfg["areas"][0].get("id"))), None)
            if area is not None:
                self.assertEqual(area["share"], None if bad or isinstance(share, bool) or not isinstance(share, (int, float)) else float(share), share)
        # a company with a participation: a wrong share named once, with its area -- not again as missing; none: missing
        co = next((g for g in app.config.get("companies") or [] if g.get("participation")), None)
        if co is not None:
            for share, missing in ((2, False), (0, False), (10 ** 30, False), (None, True), (0.25, False)):
                cfg = copy.deepcopy(app.config)
                for b in cfg["areas"]:
                    if str(b.get("id")) == str(co.get("area")):
                        b["share"] = share
                texts = [f["text"] for f in service.check_config(app.ledger, app.categories_raw, service.merged_config(cfg)) if f["severity"] == "error"]
                fehlt = service.tr("s_s_anteil_fehlt").split("%s")[-1].strip()[:12]
                self.assertEqual(any(fehlt in x for x in texts), missing, (share, texts))
        before = copy.deepcopy(app.config)
        save = lambda c: self.svc.call("/api/config", {"config": c, "rules_seen": [app.config.get(k) or [] for k in service.RULE_SECTIONS], "anyway": True})
        try:
            cfg = copy.deepcopy(before)
            cfg["areas"][0]["share"] = 10 ** 30
            code, r = save(cfg)
            self.assertEqual(code, 200, r)
            ok, err = app.rebuild_report(wait=True, grund="test")
            self.assertTrue(ok, err)
        finally:
            save(before)

    def test_area_without_any_account(self):
        app = self.svc.app
        root = next(a for a in self.svc.w.accounts if a["group"] and a["indentation"] == 0)
        cfg = copy.deepcopy(app.config)
        cfg["areas"].append({"id": "nur-wurzel", "name": "Nur die Wurzel", "accounts": ["%s | %s" % (root["uuid"], root["name"])]})
        found = service.check_config(app.ledger, app.categories_raw, cfg)
        if not any(b["id"] == "nur-wurzel" and b["leaves"] for b in service.bereiche_for(app.ledger, cfg)):
            self.assertIn(("warning", "Nur die Wurzel"), [(f["severity"], "Nur die Wurzel") for f in found if "Nur die Wurzel" in f["text"]])


class TypedAsMoneyMoneyWrites(unittest.TestCase):
    """A category chosen as MoneyMoney writes it -- its path with backslashes, a name with " / " or "\u203a" in it -- is the one
    category Kontor holds: written by its id, and the check of the sequences counts it as yours (it took the levels apart once)."""

    def test_a_path_of_a_name_with_kontors_marks(self):
        for seed in range(40):                           # the first random world with MoneyMoney's odd names (data_worlds.ODD_CATEGORIES)
            seq = Sequence(self, seed)
            try:
                paths = sorted(p for p in seq.w.category_paths().values() if p.startswith("Auto / Verkehr\\"))
                if not paths:
                    continue
                self.assertEqual(len(paths), 3, paths)
                free = [x["id"] for x in seq.w.txs if not x.get("categoryPath")]
                for tid, cat in zip(free, paths):
                    seq.remember([tid], cat)
                    code, r = seq.call("/api/categories/assign", {"ids": [tid], "category": cat, "wait": True})
                    self.assertEqual((code, r["mm"]["written"]), (200, 1), (cat, r))
                seq.check_writes(sync=False)
                return
            finally:
                seq.close()
        self.fail("no world with MoneyMoney's odd names")


class Months(unittest.TestCase):
    """A huge number of months (balance.months_back 10^15) let Kontor count month by month without end: the sequence hung."""

    def test_months_in_one_step(self):
        import model
        for y, m in ((2026, 1), (2026, 12), (1999, 6)):
            d = date(y, m, 15)
            for n in range(-150, 151):
                yy, mm = y, m + n                   # the old way, month by month
                while mm > 12:
                    yy, mm = yy + 1, mm - 12
                while mm < 1:
                    yy, mm = yy - 1, mm + 12
                self.assertEqual(model.add_months(d, n), (yy, mm), (d, n))
        y, m = model.add_months(date(2026, 3, 1), -12 * 10 ** 15)        # at once, not month by month
        self.assertEqual((y, m), (2026 - 10 ** 15, 3))

    def test_months_a_setting_may_name(self):
        for v, kept in ((24, True), (0, True), (1200, True), (1201, False), (1e15, False), (-1, False), ("12", False), (True, False)):
            got = service.merged_config({"balance": {"months_back": v}})["balance"]["months_back"]
            self.assertEqual(got == v and type(got) is type(v), kept, (v, got))


class Sequences(unittest.TestCase):
    def test_random_sequences(self):
        n = steps_per_sequence()
        for seed in F.fuzz_seeds("Bearbeitungsfolgen", fixed_env="KONTOR_SEQ_SEEDS", fixed_default=3, found=FOUND):
            with self.subTest(seed=seed), F.case(seed):
                s = Sequence(self, seed)
                try:
                    s.play(n)
                finally:
                    s.close()


if __name__ == "__main__":
    unittest.main()
