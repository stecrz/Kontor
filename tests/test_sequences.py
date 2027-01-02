"""Random sequences of edits through the service (the user, 2026-12-01): assign categories and take them back, change rules,
areas and settings, values of the planning, MoneyMoney changing in between (your own categories, new and deleted bookings, renamed accounts, not
reachable), syncs between them; the planning, receipts, properties (leases, register, service charges, calculations), bookings
that wait approved or refused, and part of it from an added iPhone (Phone: only confirmed, once, for that very request) --
also what makes no sense and nobody would think of (unknown or negative transactions,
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
10^15 let Kontor count month by month without end; a receipt took any value as its name, note, day and amount (no backup or
export could be read after it); a calculation deleted meanwhile, set active, left the property without one that counts.

Every run: a few short fixed sequences (KONTOR_SEQ_SEEDS, default 3; 14 steps); at night (nightly.yml) 20 fixed ones and
new ones until the time is up, 60 steps each (KONTOR_SEQ_STEPS). A failure names its case ("seed …"; KONTOR_FUZZ_SEED=<number> runs it again) and
the steps up to it."""
import base64
import copy
import hashlib
import json
import math
import os
import random
import re
import shutil
import sys
import tempfile
import threading
import time
import unittest
import zlib
import zipfile
from collections import Counter
from datetime import date, datetime, timedelta

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))
__import__("program")  # the program's parts on the path (src/<area>/), also when run alone
import fixtures as F                  # noqa: E402
import data_worlds as D               # noqa: E402
import einvoices                      # noqa: E402
import categorize                     # noqa: E402
import category_rules                 # noqa: E402
from mm_bridge import as_read          # noqa: E402
import mm_categories                  # noqa: E402
import core                           # noqa: E402
import journal                        # noqa: E402
import service                        # noqa: E402
import report                         # noqa: E402
import webauthn                       # noqa: E402
import leases                         # noqa: E402
import made as made_file              # noqa: E402
import rules                          # noqa: E402
from mm_bridge import MoneyMoneyNotRunning  # noqa: E402
from test_data_worlds import PASSWORD, Running, finite, get_requests, no_nan  # noqa: E402
from test_kept import kept_requests   # noqa: E402

FOUND = [444030935, 780602242, 503440098, 899213934, 718516315, 935124292, 57891836, 214873279, 543891969, 191136445, 234760281, 616329600, 597838139, 192296836, 166534435, 835169298]          # sequences a night found -- once fixed, their number goes here; 3.18.1: a share above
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


class Phone:
    """An added iPhone (its passkey in software: test_passkeys.SoftKey), its requests from another address over https -- the
    checks of the service behind it are the real ones. Every change goes through three doors first: as it is, confirmed for another
    request, and -- once taken -- the same confirmation again: each refused, and nothing changed."""

    def __init__(self, seq):
        import tls_cert
        from test_passkeys import PORT, RP, Client, SoftKey
        self.seq, self.run, self.key, self.away = seq, seq.run, SoftKey(), False
        app = self.run.app                           # (its address and certificate, made up: as set up under Zugang)
        cfg = copy.deepcopy(app.config)
        cfg["ui"] = dict(cfg.get("ui") or {}, bind="100.64.1.2", tls_cert="/tmp/tls/%s.crt" % RP, tls_key="/tmp/tls/%s.key" % RP, port=PORT)
        app.save_config(cfg)
        app.tailscale = lambda fresh=False: {"found": False}
        self.kept = (service.auth.is_loopback, service.tls_connection, tls_cert.exposure)
        service.auth.is_loopback = lambda addr: not self.away and addr in ("127.0.0.1", "::1", "localhost")
        service.tls_connection = lambda conn: self.away
        tls_cert.exposure = lambda port, own=(): {"serve": "none", "lock": None, "port": port}
        self.client = Client(self.run.srv.server_address[1])
        code, r = self.run.call("/api/devices/pair", {"action": "new", "changes": True})
        seq.t.assertEqual(code, 200, r)
        token, b64 = r["url"].split("#pair=")[1], webauthn.b64u
        code, opt = self.ask("/api/pair/begin", {"token": token, "name": "Testgerät", "password": PASSWORD})
        seq.t.assertEqual(code, 200, opt)
        cdj, att = self.key.create(webauthn.b64u_decode(opt["challenge"]))
        code, r = self.ask("/api/pair/finish", {"token": token, "id": b64(self.key.cred), "client_data": b64(cdj), "attestation": b64(att)})
        seq.t.assertEqual(code, 200, r)
        self.client.csrf = r["csrf"]

    def close(self):
        import tls_cert
        service.auth.is_loopback, service.tls_connection, tls_cert.exposure = self.kept

    def ask(self, path, body, headers=None):
        self.away = True
        try:
            return self.client.call(path, body, headers=headers)
        finally:
            self.away = False

    def held(self):
        """What Kontor holds that a change could touch: settings, planning, receipts, letters, what was booked. (Not the names the planning
        is written in, plan_names.NAMES: the report made in the background keeps those, and lets go an area's whose planning was reset.)"""
        app = self.run.app
        return json.dumps([app.config, app.plan_all().get("areas"), app.store.load("receipts.json", {}), app.letters_issued(), [x for b in self.seq.bridges for x in b.written if x[0] == "add"]],
                          sort_keys=True, default=str)

    def confirm(self, path, raw, want=200):
        code, c = self.ask("/api/confirm", {"method": "POST", "path": path, "body": hashlib.sha256(raw).hexdigest()})
        self.seq.t.assertEqual(code, want, "%s: %s" % (path, c))
        if want != 200:
            return None
        cdj, ad, sig = self.key.get(webauthn.b64u_decode(c["challenge"]))
        return {"X-Kontor-Confirm": ".".join(webauthn.b64u(x) for x in (self.key.cred, cdj, ad, sig))}

    def doors(self, rnd):
        """What stays at the Mac: refused from here, no challenge for it either. "Ändern" not ticked for this iPhone: every change
        refused, confirmed or not -- ticked again: as before."""
        t, was = self.seq.t, self.held()
        path = rnd.choice(sorted(service.MAC_ONLY))
        code, r = self.ask(path, {})
        t.assertEqual((code, r.get("mac_only")), (403, True), "%s from the iPhone: %s" % (path, r))
        t.assertEqual(self.ask("/api/confirm", {"method": "POST", "path": path, "body": "0" * 64})[0], 400, "a confirmation offered for %s" % path)
        did = self.run.app.devices.all()[0]["id"]
        t.assertEqual(self.run.call("/api/devices/set", {"id": did, "changes": False}), (200, {"ok": True}))
        body = {"items": []}
        sure = self.confirm("/api/receipts/update", json.dumps(body).encode(), 403)
        code, r = self.ask("/api/receipts/update", body, sure)
        t.assertEqual((code, r.get("read_only")), (403, True), "not allowed to change anything: %s" % r)
        t.assertEqual(self.run.call("/api/devices/set", {"id": did, "changes": True}), (200, {"ok": True}))
        t.assertEqual(self.held(), was, "refused from the iPhone, changed all the same")

    def change(self, path, body):
        t, raw = self.seq.t, json.dumps(body).encode()
        if not service.remote_change(path, body):
            return self.ask(path, raw)
        # (a report being made in the background moves the planning to an account's new name when it is done: not this request's doing)
        with self.run.app.rebuild_cv:
            self.run.app.rebuild_cv.wait_for(lambda: not self.run.app.rebuild_running and not self.run.app.rebuild_pending, timeout=60)
        was = self.held()
        code, r = self.ask(path, raw)
        t.assertEqual((code, r.get("confirm")), (403, "needed"), "from the iPhone without Face ID: %s %s" % (path, r))
        other = json.dumps(dict(body, note="another request")).encode()
        code, r = self.ask(path, raw, self.confirm(path, other))
        t.assertEqual((code, r.get("confirm")), (403, "needed"), "confirmed for another request, taken all the same: %s" % path)
        t.assertEqual(self.held(), was, "refused from the iPhone, changed all the same: %s" % path)
        sure = self.confirm(path, raw)
        got = self.ask(path, raw, sure)
        t.assertNotEqual(got[1].get("confirm"), "needed", "confirmed with Face ID, refused: %s %s" % (path, got))
        code, r = self.ask(path, raw, sure)
        t.assertEqual((code, r.get("confirm")), (403, "needed"), "one confirmation, used twice: %s" % path)
        return got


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
        self.einv_rnd = random.Random("receipt rule %d" % seed)  # ... and electronic invoices linked by themselves
        self.receipt_rnd = random.Random("receipts %d" % seed)  # its own as well: receipts for one transaction or a selection
        self.queue_rnd = random.Random("queue %d" % seed)       # its own as well: in the background as the pages, the question for
        #                                                          a change that waits, withdrawing one, MoneyMoney asked by the writer
        self.outside = None                         # a folder outside the receipts folder (files linked at the Mac)
        self.back_rnd = random.Random("back %d" % seed)         # its own as well: back to Kontor at the Mac, a fetch without news
        self.race_rnd = random.Random("meanwhile %d" % seed)    # its own as well: a small change of the settings while a sync runs
        self.plan_rnd = random.Random("planning %d" % seed)     # its own as well: values of the planning, on rows called after an account
        self.auto_rnd = random.Random("rules for categories %d" % seed)     # (its own: the numbers' sequences stay as they were)
        self.ruled = {}                             # transaction -> the accounts' areas when a rule entered it (written later, once MoneyMoney runs)
        self.auto = {}                                                      # rule -> (its categories, what it matches, its areas)
        self.by_rule = {}                           # transaction -> what a rule entered there: once, whatever comes later
        self.areas_were = {}                        # account -> area, as at the last look
        self.undo_rnd = random.Random("planning undone %d" % seed)     # ... and which of them are taken back
        self.planned = {}                           # (area, section, account, kind) -> (month, the value typed in)
        self.run_rnd = random.Random("planning, running month %d" % seed)     # its own as well: which of them are for the running month
        self.rule_rnd = random.Random("planning settings %d" % seed)   # its own as well: the planning's rules, events, rates, values of any row
        self.prop_rnd = random.Random("properties %d" % seed)   # its own as well: leases, register, service charges, calculations
        self.made = []                              # ... the letters made: (property, lease, number, the file)
        self.book_rnd = random.Random("approval %d" % seed)     # its own as well: proposed bookings approved, changed, turned down
        self.paper_rnd = random.Random("receipts' fields %d" % seed)       # its own as well: a receipt's fields, exports, packages
        self.phone_rnd = random.Random("iPhone %d" % seed)      # its own as well: a step's changes from an added iPhone
        self.phone, self.from_phone = None, False   # (the iPhone once it is added; its step is on)
        self.run = Running(self.w)
        self.run.app.mm_ready = lambda: not self.offline_mm     # (as at the Mac: closed, its process is not there)
        self.check_writes(sync=True)

    def close(self):
        if self.phone:
            self.phone.close()
        self.run.close()
        if self.outside:
            shutil.rmtree(self.outside, ignore_errors=True)

    # -- the service, as the pages ask it --------------------------------------------------------------------------------
    def call(self, path, body=None):
        code, r = self.phone.change(path, body) if self.from_phone and body is not None else self.run.call(path, body)
        if self.from_phone and code == 403 and body.get("external"):         # what stays at the Mac: refused even with Face ID
            return code, r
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
        if code == 200 and (r.get("mm") or {}).get("queued"):
            self.what_came(ids)
            if not pend:                                      # (else another answer may have sent them anew)
                self.what_came(r["mm"]["later_ids"], cat)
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

    def what_came(self, ids, cat=None):
        """What the page is told of what it just sent (/api/categories/outcome), asked at once: answered within seconds, a word for
        each -- and it is true: "waiting" waits, "conflict" stands under Konflikte, "entered" and "there already" are in MoneyMoney.
        cat: these went out with this category -- "entered" means just that one stands there now."""
        ids = list(dict.fromkeys(i for i in ids if isinstance(i, int) and not isinstance(i, bool) and i > 0))[:2000]
        t0 = time.time()
        code, r = self.call("/api/categories/outcome?wait=10&ids=" + ",".join(map(str, ids)))
        self.t.assertEqual(code, 200, r)
        self.t.assertEqual(set(r["items"]), set(map(str, ids)), "told of others than asked")
        self.t.assertLess(time.time() - t0, 20, "the outcome takes too long")
        self.t.assertLessEqual(set(r["items"].values()), {"", "waiting", "written", "equal", "conflict", "foreign", "gone", "lacking", "error"})
        if not r["settled"]:
            return
        kat = categorize.load(self.run.app.store)
        waits, conf = {i for i, z in kat["assignment"].items() if categorize.waiting(z)}, set(kat.get("conflicts") or {})
        with self.w.lock:
            there = {str(x["id"]): x["categoryPath"] for x in self.w.txs}
        self.t.assertEqual(r["mm"] if "waiting" in r["items"].values() else "", r["mm"], "why it waits, though nothing does")
        for i, word in r["items"].items():
            self.t.assertEqual(word == "waiting", i in waits, "%s: %r" % (i, word))
            self.t.assertTrue(word != "conflict" or i in conf, i)
            self.t.assertTrue(word not in ("written", "equal") or there.get(i), "%s: %r, MoneyMoney shows no category" % (i, word))
            if cat is not None and word in ("written", "equal"):
                self.t.assertEqual(categorize.norm_cat(there.get(i) or ""), categorize.norm_cat(cat), "%s: %r, MoneyMoney shows another one" % (i, word))
        if self.offline_mm:
            self.t.assertEqual({w for w in r["items"].values()} & {"written", "error"}, set(), "MoneyMoney is closed")

    def check_list(self, settled=True):
        """Umsätze right after the step, the report still on its way (settled=False): every booking Kontor read, with the category it
        counts with now -- which accounts belong to an area is the report's to say (areas changed: with the next one)."""
        app = self.run.app
        if app.ledger is None or app.umsatzliste() is None:
            return

        def counts(led):
            kat = categorize.load(app.store)
            return {t.id: categorize.effective(kat, t) for t in led.txs}
        for _ in range(20):                        # (the writer works beside it: a state that holds from before the list to after it)
            led = app.ledger
            now, rows = counts(led), app.umsatzliste()
            if led is app.ledger and counts(led) == now and all((x["category"], x["source"]) == now.get(x["id"]) for x in rows):
                break
            time.sleep(0.02)
        try:
            inside = {a.uuid for b in service.bereiche_for(led, app.config) for a in b["leaves"]}
        except Exception:                          # (an area that names an account no longer there: the list waits for the settings)
            return
        if not settled:
            inside &= {x["account"] for x in rows}
            rows = [x for x in rows if x["account"] in inside]
        self.t.assertEqual({x["id"] for x in rows}, {t.id for t in led.txs if t.account_uuid in inside}, "the list is not what was read")
        for x in rows:
            self.t.assertEqual((x["category"], x["source"]), now[x["id"]], "the list shows another category than counts: %s" % x["id"])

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
        shown = {str(x["id"]) for x in r["items"] if x.get("pending")}
        self.t.assertEqual(r["pending"], len(waits), "Eingetragen: counts not what waits")
        self.t.assertEqual(shown if len(waits) <= 2000 else (len(shown), shown - waits), waits if len(waits) <= 2000 else (2000, set()), "Eingetragen: not what waits")          # (at most 2000 lines, and how many there are)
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

    def auto_rules(self):
        """Kategorisieren -> Regeln: a proposal confirmed, a rule switched, let go on, removed -- and what makes no sense. Where none is
        proposed, now and then two bookings of one counterparty are assigned first, so there is one with something left to enter."""
        rnd = self.auto_rnd
        code, r = self.call("/api/categories/proposals")
        self.t.assertEqual(code, 200, r)
        able, mine = [p for p in r["proposals"] if p.get("auto")], r.get("rules") or []
        if not any(p["auto"]["open"] for p in able) and rnd.random() < 0.7:
            ids, leaves, known = self.shop(rnd, [x["name"] for x in mine if x["on"]]), self.leaf_categories(), {i for t in self.auto.values() for i in self.named(t[1])}
            if len(ids) > 2 and leaves and not known & set(ids):
                ids, cat = ids[:2], rnd.choice(leaves)
                self.note("two of one counterparty: %s -> %r" % (ids, cat[:40]))
                self.remember(ids, cat)
                self.call("/api/categories/assign", {"ids": ids, "category": cat, "wait": True})
                self.done_writing()
            self.check()
            code, r = self.call("/api/categories/proposals")
            able, mine = [p for p in r["proposals"] if p.get("auto")], r.get("rules") or []
        able.sort(key=lambda p: (-p["auto"]["open"], p["key"]))
        one = rnd.choice(mine) if mine else None
        body = rnd.choice([{"add": p["key"], "sig": p["auto"]["sig"]} for p in able[:1]] * 6
                          + ([{"id": one["id"], "on": not one["on"], "sig": one["sig"]}] * 2 + [{"id": one["id"], "go_on": True, "sig": one["sig"]}] * (3 if one["rest"] == "clash" else 1)
                             + [{"id": one["id"], "remove": True}] if one else [{"on": True}, {"go_on": 1}, {"remove": True}])
                          + [{"add": rnd.choice([None, "x", 5, ["a"], {"p": {}}])}, {"id": rnd.choice([None, -1, "0" * 12]), "on": "ja"}][:1 + (rnd.random() < 0.5)])
        shown = next((x["auto"] for x in able if x["key"] == body.get("add")), one if body.get("id") else None)
        stale = bool(body.get("sig")) and rnd.random() < 0.15        # ... from a page shown before something changed
        if stale:
            body["sig"] = rnd.choice(["", "0" * 12, None, 7, ["x"]])
        self.note("rule for categories %s" % str(body)[:120])
        code, got = self.call("/api/categories/rules", body)
        self.t.assertIn(code, (200, 400), got)
        if body.get("on") is False and one:
            self.t.assertEqual(code, 200, got)               # (off, whatever the page showed)
        elif stale:
            self.t.assertEqual(code, 400, "confirmed, though the page showed something else: %s" % got)
        elif body.get("sig"):
            self.t.assertEqual(code, 200, got)
            self.t.assertIn(got["entered"], (0, shown["open"]), "entered something else than was shown")      # (0: after the report)
        self.done_writing()
        if rnd.random() < 0.4:
            self.rule_by_card()

    SHOPS = (("Werkzeughandel Nordlicht", "DE02100100100006820102"), ("Buchladen Seeblick", ""), ("PayPal Europe", ""))

    def shop(self, rnd, ruled):
        """New bookings of one invented shop in MoneyMoney, none with a category, and a sync -- the later ones are what a rule is for."""
        w = self.w
        with w.lock:
            into = [a for a in w.accounts if a.get("iban") and not a["group"] and not a.get("portfolio")]
            if not into:
                return []
            a, (name, iban), ids = rnd.choice(into[:2] or into), rnd.choice([x for x in self.SHOPS if x[0] in ruled] * 4 + list(self.SHOPS)), []
            for _ in range(rnd.randint(1, 5)):
                day, amount = max(w.start, w.today - timedelta(rnd.randrange(0, 60))), -round(rnd.uniform(1, 300), 2)
                w._id += 1
                w.txs.append({"id": w._id, "accountUuid": a["uuid"], "bookingDate": D.stamp(day), "valueDate": D.stamp(day), "amount": amount,
                              "currency": a["currency"], "name": name, "purpose": rnd.choice(["Einkauf", "Rechnung 4711", "Bestellung Seekiste", ""]),
                              "category": "", "categoryPath": "", "categoryUuid": "", "accountNumber": iban, "bankCode": "", "booked": rnd.random() < 0.95,
                              "checkmark": False, "comment": "", "bookingText": ""})
                if w.txs[-1]["booked"]:
                    a["balance"][0][0] = round(a["balance"][0][0] + amount, 2)
                self.cats[w._id] = {""}
                ids.append(w._id)
            self.note("MoneyMoney: %d bookings of %s" % (len(ids), name))
        self.sync()
        self.done_writing()
        self.check(sync=True)          # (your booking rules book with it, too)
        return ids

    def rule_by_card(self):
        """The assistant's card "from now on, too" after the click -- for what stands under Offen --, and sometimes taken back again."""
        rnd, app, leaves = self.auto_rnd, self.run.app, self.leaf_categories()
        groups = (app.assistant.hooks["uncategorized"](None, None) or {}).get("groups") or []
        if not groups or not leaves:
            return
        ids, cat = [int(i) for i in rnd.choice(groups)["ids"]], rnd.choice(leaves)
        got = app.rule_for(ids, cat)
        self.note("card: %s always %r: %s" % (str(ids)[:40], cat[:40], got.get("why") or got["said"]))
        if got.get("rule") is None:
            self.t.assertIn(got["why"], ("there", "unsafe", "against"))
            if got["why"] == "against":          # (together they would enter nothing: another rule of yours has to be there)
                self.t.assertTrue(any(r["on"] for r in category_rules.listed(categorize.load(app.store))), got)
            return
        every = ids + [m["id"] for m in got["more"]]
        self.remember(every, cat)
        before = categorize.load(app.store).get("auto") or []
        res = service.assistant_assign_categories(app, every, cat, True)
        try:
            was = app.rule_keep(got["rule"])
        except ValueError:                              # (something left the rule would enter or rest over -- one that MoneyMoney showed otherwise by now)
            self.done_writing()
            self.t.assertEqual([r for r in category_rules.listed(categorize.load(app.store)) if r["id"] not in {x["id"] for x in before}], [], "a rule all the same")
            return
        self.done_writing()
        if rnd.random() < 0.5:
            self.check()
            try:
                service.unassign_categories(app, res["done"], cat, True)
            except ValueError:
                pass
            app.rule_back(was)
            self.t.assertEqual([(r["id"], r["on"], r["areas"]) for r in category_rules.listed(categorize.load(app.store))],
                               [(r["id"], r["on"], r["areas"]) for r in category_rules.listed({"auto": before})], "the rules as before the card")
            self.done_writing()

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
        code, r = self.call("/api/categories/undo", body)
        if code == 200 and r.get("queued_ids") and body.get("background"):
            self.what_came(r["queued_ids"])
        self.done_writing()

    def conflicts(self):
        code, r = self.call("/api/categories/conflicts")
        items = [x.get("id") for x in r.get("items") or [] if isinstance(x, dict)]
        ids = items[:3] if items and self.rnd.random() < 0.8 else copy.deepcopy(self.rnd.choice(ODD_IDS))
        take = self.rnd.choice(["mm", "mine", "mine", "x", None])
        self.note("conflicts %s %r" % (str(ids)[:40], take))
        self.remember(ids, "")
        code, r = self.call("/api/categories/conflicts", {"ids": ids, "take": take, "background": self.queue_rnd.random() < 0.5})
        if code == 200:
            self.t.assertLessEqual(set(r["queued_ids"]), set(items), "sent, though it was no conflict")
            if r["queued_ids"]:
                self.what_came(r["queued_ids"])
        self.done_writing()

    def sync(self):
        self.note("sync")
        before = self.run.app.bericht_status().get("as_of")
        self.syncing = True
        try:
            res = self.run.app.do_run(False, True)
        finally:
            self.syncing = False
        self.check_writes(sync=True)          # (here, whoever syncs: what is booked after it is not the sync's)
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

    def named(self, p):
        """The transactions of the counterparty a rule names (plainly: the name's words, the IBAN)."""
        words = categorize._fold(p.get("name") or "").split()
        with self.w.lock:
            return {x["id"] for x in self.w.txs if all(w in categorize._fold(as_read(str(x.get("name") or ""))) for w in words)
                    and (not p.get("iban") or str(x.get("accountNumber") or "").replace(" ", "").upper() == p["iban"])}

    def entered_by_rule(self, tid, by, *areas):
        """What only a rule entered: in one of its areas, no transfer within an area, and never a second time."""
        with self.w.lock:
            x = next(x for x in self.w.txs if x["id"] == tid)
            own = {str(a.get("iban") or "").replace(" ", "").upper(): a["uuid"] for a in self.w.accounts if a.get("iban")}
        self.t.assertNotIn(tid, self.by_rule, "a rule entered twice")
        self.by_rule[tid] = by
        self.t.assertTrue(any(m.get(x["accountUuid"]) in self.auto[i][2] for m in areas for i in by), "a rule outside its areas: %s" % x)
        other = own.get(str(x.get("accountNumber") or "").replace(" ", "").upper())
        if other and other != x["accountUuid"]:
            self.t.assertFalse(all(m.get(other) is not None and m.get(other) == m.get(x["accountUuid"]) for m in areas), "a rule on a transfer: %s" % x)
        self.t.assertTrue(x.get("booked", True), "a rule on a booking not booked yet: %s" % x)

    def check_writes(self, sync):
        """What reached MoneyMoney since the last look: categories only on your transactions (one you chose or one it had
        before), bookings only into accounts without a bank -- and only in a sync."""
        app = self.run.app
        for r in category_rules.listed(categorize.load(app.store)):          # (each category a rule had: renamed in MoneyMoney, it follows)
            ks, _, areas = self.auto.setdefault(r["id"], (set(), r["p"], set()))
            ks.add(r["k"]); areas.update(r["areas"])
        areas_now = app.area_of(app.ledger, app.config) if app.ledger is not None else {}
        areas_were, self.areas_were = self.areas_were or areas_now, areas_now
        for tid, z in categorize.load(app.store)["assignment"].items():          # (with MoneyMoney closed it waits: an area changed meanwhile takes nothing back)
            if z.get("r") and categorize.waiting(z):
                self.ruled.setdefault(int(tid), (areas_were, areas_now))
        written = [x for b in self.bridges for x in b.written]
        new, self.seen_written = written[self.seen_written:], len(written)
        offline = {a["uuid"] for a in self.w.accounts if not a["group"] and not a.get("iban") and not a.get("portfolio")}
        paths = self.w.category_paths()
        for x in new:
            if x[0] == "set":
                tid, cat = int(x[1]), self.plain(paths.get(x[2] or "", x[2] or ""))
                # a rule you confirmed: its category, only for the counterparty it names and only where there was none
                by = [i for i, (ks, p, _) in self.auto.items() if cat in {self.plain(k, mm=False) for k in ks} and tid in self.named(p)
                      and "" in {self.plain(c) for c in self.cats.get(tid, {""})}]
                if by and tid not in self.mine:
                    self.entered_by_rule(tid, by, areas_were, areas_now, *self.ruled.get(tid, ()))
                if by:
                    continue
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

    # -- the planning's settings: a value on any row or a category in it, a rule, the area's default, a model, rates, a loan,
    # an event, a change in value -- also what makes no sense ----------------------------------------------------------------
    def plan_settings(self):
        """As the page saves them: refused, only looked at ("check") or asked about first -- nothing changed; taken -- it stands,
        the row shows the value typed in that month, no entry a backup could not read back, and typing it again changes nothing."""
        rnd, app = self.rule_rnd, self.run.app
        areas = {k: a for k, a in (app.dataset().get("areas") or {}).items() if "error" not in a and a.get("plan_months")}
        if not areas:
            return
        key = rnd.choice(sorted(areas))
        a, months = areas[key], areas[key]["plan_months"]
        rows = [(sec["name"], z) for sec in a["cashflow"]["sections"] for z in sec["rows"] if (z.get("plan") or {}).get("amounts")]
        odd = rnd.random() < 0.3
        num = lambda lo, hi: rnd.choice(ODD_NUMBERS) if odd and rnd.random() < 0.6 else round(rnd.uniform(lo, hi), 2)
        month = rnd.choice(ODD_DATES + ["2026-13", "0000-01"]) if odd and rnd.random() < 0.3 else rnd.choice(months)
        kind = rnd.choice(["value", "value", "months", "gone", "rule", "rule", "category", "defaults", "model", "rates", "event", "event", "event off",
                           "loan", "appreciation", "reset"] if rows else ["defaults", "model", "rates", "event", "loan", "reset"])
        if month in months and self.run_rnd.random() < 0.25:                  # the running month: planned beside what is booked of it
            month = a["actual_until"]
        body = {"area": key}
        sec, z = rnd.choice(rows) if rows else (None, None)
        typed = None                                 # (row, category or None, month, value): what must show
        if kind in ("value", "months", "gone", "rule", "category"):
            body["row"] = "%s/%s" % (sec, z["row"])
        if kind == "value":
            v = num(-9000, 9000)
            body.update(month=month, value=v)
            typed = (None, month, v)
        elif kind == "months":
            vals = {m: num(-900, 900) for m in rnd.sample(months, min(len(months), rnd.randint(1, 12)))}
            body["months"] = vals
        elif kind == "gone":
            body.update(rnd.choice([{"clear_all_overrides": True}, {"month": month, "value": ""}, {"month": month, "value": None}]))
        elif kind in ("rule", "category"):
            m = rnd.choice(["rolling12", "rolling6", "prev_year", "fix", "yearly_amount", "budget", "none", "", "x"])
            body.update({k: v for k, v in (("method", m), ("amount", num(-5000, 5000)), ("increase", num(-20, 20))) if rnd.random() < 0.7} or {"method": m})
            if kind == "category":
                cats = [d.get("category") or "" for d in z.get("details") or []]
                body["category"] = rnd.choice(cats) if cats and rnd.random() < 0.85 else rnd.choice(ODD_CATEGORIES)
        elif kind == "defaults":
            body["defaults"] = {side: {k: v for k, v in (("method", rnd.choice(["rolling12", "rolling6", "prev_year", "budget", "none", "", "fix"])), ("increase", num(-20, 20))) if rnd.random() < 0.7}
                                for side in rnd.sample(["income", "expenses"], rnd.randint(1, 2))}
        elif kind == "model":
            body["model"] = rnd.choice(["even", "careful", "prev_year", "budget", "x"])
        elif kind == "rates":
            body["parameter"] = {k: num(-10, 30) for k in rnd.sample(["inflation_percent_pa", "income_increase_percent_pa", "expense_increase_percent_pa", "return_percent_pa",
                                                                       "fi_real_return_percent"], rnd.randint(1, 3))}
            if rnd.random() < 0.4:
                body["parameter"]["horizon_months"] = rnd.choice([1, 12, 60, 240, 0, -5, 10 ** 9, "x", ""])
        elif kind == "event":
            accs = ["%s | %s" % (x["uuid"], x["name"]) for x in self.w.accounts if not x["group"]]
            body["event"] = {"text": rnd.choice(ODD_NAMES + ["Dach"]), "month": month, "amount": num(-90000, 90000), "kind": rnd.choice(["reallocation", "income", "expense", "x"]),
                             "recurrence": rnd.choice(["once", "monthly", "quarterly", "yearly", None]), "date_to": rnd.choice(["", "", rnd.choice(months)]), "active": rnd.random() < 0.9}
            if accs and rnd.random() < 0.7:
                body["event"].update(date_from=rnd.choice(accs), after=rnd.choice(accs))
        elif kind == "event off":
            evs = (app.plan_for(key).get("events") or [])
            body["event"] = {"delete": True, "id": rnd.choice(evs)["id"] if evs else "e-none"}
        elif kind == "loan":
            names = [str(x.get("name")) for x in app.config.get("loans") or []] + ["Gibt es nicht"]          # (a rule saved "anyway" may have none)
            body["loans"] = {rnd.choice(names): {"interest_percent_pa": num(0, 12), "payment": num(0, 5000), "model": rnd.choice(["remaining_debt_monthly", "yearly_base", "x"])}}
        elif kind == "appreciation":
            body["appreciation"] = {rnd.choice([x["name"] for x in self.w.accounts if not x["group"]] or ["Konto"]): {"percent_pa": num(-10, 20), "share": num(0, 1)}}
        elif kind == "reset":
            body["reset_flag"] = True
        if kind in ("rule", "category", "defaults", "model") and rnd.random() < 0.6:
            body["conflicts"] = rnd.choice(["ask", "check"])
        self.note("planning %s %s%s" % (kind, json.dumps({k: v for k, v in body.items() if k != "area"}, default=str)[:110], " (odd)" if odd else ""))
        before, own = app.plan_all(), json.dumps(app.plan_for(key), sort_keys=True)
        self.t.assertTrue(service._plan_form(before), "planning settings a backup would not read back, before the step")
        code, r = self.call("/api/plan", body)
        now = json.dumps(app.plan_for(key), sort_keys=True)
        if code == 200 and r.get("ok") is False and rnd.random() < 0.7:      # what it would replace, shown: yes, all of it
            self.t.assertEqual(now, own, "asked first, saved all the same")
            self.note("... replace %d values, %d rules" % (len(r["conflicts"]["values"]), len(r["conflicts"]["rules"])))
            code, r = self.call("/api/plan", dict(body, conflicts="replace", confirmed=r["conflicts"]))
            self.t.assertTrue(code == 200 and r.get("ok"), "what was shown a moment ago is not taken: %s" % r)
            now = json.dumps(app.plan_for(key), sort_keys=True)
        elif code != 200 or r.get("ok") is False or body.get("conflicts") == "check":
            self.t.assertEqual(now, own, "refused or only looked at, changed all the same: %s" % r)
            return
        self.t.assertTrue(service._plan_form(app.plan_all()), "saved, a backup would not read it back: %s" % body)
        others = lambda p: {k: v for k, v in (p.get("areas") or {}).items() if k != key and v}
        self.t.assertEqual(others(app.plan_all()), others(before), "another area's planning changed")
        if now != own and kind != "event off":       # the same once more: nothing new (an event: under the number it got)
            again = dict(body)
            if kind == "event":
                again["event"] = dict(body["event"], id=(r["plan"].get("events") or [{}])[-1].get("id"))
            again.pop("conflicts", None)
            code, r = self.call("/api/plan", again)
            self.t.assertEqual(code, 200, r)
            self.t.assertEqual(json.dumps(app.plan_for(key), sort_keys=True), now, "the same saved twice is not the same")
        for (k, *rest) in [x for x in self.planned if x[0] == key]:       # (what this step took out or typed over is not looked for any more)
            self.planned.pop((k, *rest))
        b = (app.dataset().get("areas") or {}).get(key) or {}
        self.t.assertNotIn("error", b, "the planning cannot be calculated any more")
        if kind == "reset":
            self.t.assertEqual(app.plan_for(key), {})
        if typed and typed[2] not in (None, "", True) and not isinstance(typed[2], (list, dict)):
            show = next((x for q in b["cashflow"]["sections"] if q["name"] == sec for x in q["rows"] if x["row"] == z["row"]), None)
            stands = ((app.plan_for(key).get("rows") or {}).get(body["row"]) or {}).get("amounts") or {}
            if show is not None and show["plan"].get("method") == "loans" and stands.get(typed[1]) is not None:          # (a loan with a rate: it knows itself which way
                now = (show["plan"].get("running") or {}).get("plan") if typed[1] == b.get("actual_until") else (show["plan"].get("amounts") or {}).get(typed[1])          # its rate goes, 500 typed
                if now is not None and (show["kind"] != "repayment" or abs(now) >= abs(stands[typed[1]])):          # is 500 paid -- and never repays more than is owed)
                    stands = dict(stands, **{typed[1]: math.copysign(stands[typed[1]], now)})
                elif now is not None:
                    stands = dict(stands, **{typed[1]: now})
            if show is not None and typed[1] in b.get("plan_months") or []:
                self.t.assertAlmostEqual((show["plan"].get("amounts") or {}).get(typed[1]), stands.get(typed[1]), 2, "the row does not show the value typed in: %s %s" % (body["row"], typed))
            elif show is not None and typed[1] == b.get("actual_until") and b.get("plan_running") not in (show["plan"].get("ignored") or []):
                self.t.assertAlmostEqual((show["plan"].get("running") or {}).get("plan"), stands.get(typed[1]), 2, "the running month's plan is not the value typed in: %s %s" % (body["row"], typed))

    # -- properties: leases, their rents and letters, the register (AfA), service charges, calculations --------------------------
    def lease(self, rnd, odd):
        start = "%04d-%02d" % (self.w.today.year - rnd.randint(0, 4), rnd.randint(1, 12))
        num = lambda lo, hi: rnd.choice(ODD_NUMBERS) if odd and rnd.random() < 0.3 else round(rnd.uniform(lo, hi), 2)
        rents = [{"from": start, "net": num(100, 9000), "utilities": num(0, 500), "heating": num(0, 300), "other": num(0, 50)}]
        if rnd.random() < 0.5:
            rents.append({"from": "%04d-%02d" % (self.w.today.year + rnd.randint(-1, 1), rnd.randint(1, 12)), "net": num(100, 9000), "utilities": num(0, 500), "heating": 0, "other": 0,
                          "reason": rnd.choice(["agreement", "step", "index", "x"] if odd else ["agreement", "utilities"])})
        steps = {"kind": "steps", "steps": [{"from": "%04d-%02d" % (self.w.today.year + 1, rnd.randint(1, 12)), "net": num(100, 9000)}]}
        adj = rnd.choice([{"kind": "none"}, {"kind": "index", "index": {"base_month": start}}, steps, {"kind": "percent"}] + ([{"kind": "x"}, {"kind": "index"}] if odd else []))
        return {"tenant": rnd.choice(ODD_NAMES + ["Mieter A", "Mieter B GmbH", "Mieter C"]), "address": "Musterweg 1\n12345 Musterstadt", "contract": rnd.choice(["", "MV 1"]),
                "units": [{"name": rnd.choice(["EG", "1. OG", ""]), "kind": rnd.choice(["housing", "commercial", "parking"]), "area_sqm": num(20, 400)} for _ in range(rnd.randint(0, 3))],
                "start": rnd.choice(ODD_DATES) if odd and rnd.random() < 0.2 else start, "end": rnd.choice(["", "", "", "%04d-12" % self.w.today.year, "1990-01" if odd else ""]),
                "rents": rents, "vat": rnd.choice(["exempt", "taxable"]), "due_day": rnd.choice([1, 3, 28] + ([0, 99] if odd else [])), "deposit": num(0, 9000), "adjust": adj}

    def properties(self):
        """A change on a property's pages, as the page saves it: refused with a message -- nothing changed; taken -- it stands,
        nothing else of the settings moved, and its pages answer (check_properties)."""
        rnd, app = self.prop_rnd, self.run.app
        props = [x for x in app.config.get("real_estate") or []]
        odd = rnd.random() < 0.25
        kinds = ["lease_save"] * 4 + ["lease_edit"] * 2 + ["lease_delete", "lease_apply", "afa_settings", "afa_tx", "afa_tx", "afa_item", "afa_item_remove", "charges_settings", "charges_cat", "charges_cat",
                 "charges_period", "charges_item", "charges_item_remove", "charges_skip", "charges_done", "charges_advance", "calc_save", "calc_copy", "calc_delete", "calc_activate",
                 "update", "invoice", "invoice", "letter", "letter"]
        kind = rnd.choice(kinds) if props and rnd.random() < 0.93 else rnd.choice(["create", "create", "delete"] if props else ["create"])
        im = rnd.choice(props) if props else {}
        if any(kind.startswith(x) for x in ("lease_edit", "lease_delete", "lease_apply", "charges", "invoice", "letter")) and rnd.random() < 0.85:
            im = rnd.choice([x for x in props if x.get("leases")] or props)          # (mostly where there is a lease)
        lzs = im.get("leases") or []
        lz = rnd.choice(lzs) if lzs else None
        if kind in ("invoice", "letter") and rnd.random() < 0.9:                    # (the area's letterhead, filled in under Bereiche)
            cfg = copy.deepcopy(app.config)
            for b in cfg.get("areas") or []:
                if b.get("id") == im.get("area") and not b.get("letterhead"):
                    b["letterhead"] = {"name": "Muster GbR", "street": "Musterweg 1", "zip": "12345", "city": "Musterstadt", "tax_number": "123/456/78901", "prefix": "MV"}
            app.save_config(cfg)
        num = lambda lo, hi: rnd.choice(ODD_NUMBERS) if odd and rnd.random() < 0.5 else round(rnd.uniform(lo, hi), 2)
        period = "%04d-%02d" % (self.w.today.year - rnd.randint(0, 2), (im.get("charges") or {}).get("start") or 1)
        path, body = "/api/properties", {"action": kind, "id": im.get("id") if not odd or rnd.random() < 0.8 else "im-none", "wait": True}
        reg = (self.call("/api/properties/depreciation?id=%s" % im["id"])[1].get("register") or {}) if im and kind.startswith("afa") else {}
        st = (self.call("/api/properties/charges?id=%s&period=%s" % (im["id"], period))[1].get("charges") or {}) if im and (kind.startswith("charges") or kind == "letter") else {}
        lid = (lz or {}).get("id") or "l-none"
        if kind == "create":
            area = rnd.choice([x["id"] for x in app.config.get("areas") or []] or [""])
            body.update(name=rnd.choice(ODD_NAMES + ["Haus Nord"]), area=area, category=rnd.choice(["", "Vermietung"] + sorted({v.rsplit("\\", 1)[0] for v in self.w.category_paths().values()})), id=None)
        elif kind == "lease_save":
            body["lease"] = self.lease(rnd, odd)
        elif kind == "lease_edit":
            if lz is None:
                return
            body.update(action="lease_save", lease=dict(self.lease(rnd, odd), id=lz["id"]) if rnd.random() < 0.5 else dict(copy.deepcopy(lz), tenant="Mieter D"))
        elif kind in ("lease_delete", "lease_apply"):
            body.update(lease_id=lid, what=rnd.choice(["index", "step", "x"]))
        elif kind == "afa_settings":
            body["settings"] = {k: v for k, v in (("share", num(5, 95)), ("rate", rnd.choice([2, 2.5, 3, None, 0, 200])), ("housing", rnd.choice([True, False, None])), ("degressive", rnd.choice([True, False])),
                                                  ("from", rnd.choice(["2024-05", "", None, "x"])), ("sold", rnd.choice(["", "", None, "2026-06"]))) if rnd.random() < 0.4}
        elif kind == "afa_tx":
            books = reg.get("bookings") or []
            b = rnd.choice(books) if books else {"id": -1, "amount": 0, "parts": [{"kind": "repair", "amount": 0}]}
            k = lambda: rnd.choice(["price", "acq", "land", "building", "inventory", "repair", "expense", "sale", "twice", "x"] if odd else ["building", "repair", "inventory", "expense", "acq", "twice"])
            half = round(b["amount"] / 3, 2)
            body.update(tx_id=b["id"], override=rnd.choice([None, {"parts": [{"kind": k(), "amount": b["amount"]}]}, {"parts": [{"kind": k(), "amount": half}, {"kind": k(), "amount": round(b["amount"] - half, 2)}]},
                                                            {"parts": [{"kind": k(), "amount": half}]}, {"parts": [{"kind": "repair", "amount": b["amount"]}], "years": rnd.randint(2, 6)}]))
        elif kind == "afa_item":
            body["item"] = {"name": "Küche", "kind": rnd.choice(["price", "acq", "land", "building", "inventory"] + (["x"] if odd else [])), "amount": num(100, 200000),
                            "month": rnd.choice(["2025-03", "%04d-06" % (self.w.today.year - 1)] + (["", "2025-13"] if odd else [])), "life": rnd.choice([10, 13, None] + ([0] if odd else []))}
        elif kind == "afa_item_remove":
            items = ((im.get("depreciation") or {}).get("items") or [])
            body["item_id"] = rnd.choice(items)["id"] if items else "h-none"
        elif kind == "charges_settings":
            body.update({k: v for k, v in (("start", rnd.choice([1, 1, 7, 13, True])), ("area", num(50, 5000)), ("units", rnd.choice([1, 4, 2.5, None]))) if rnd.random() < 0.6})
        elif kind == "charges_cat":
            cats = [x["path"] for x in st.get("items") or [] if x.get("path")]
            body.update(path=rnd.choice(cats) if cats else "Vermietung / Grundsteuer",
                        setting=rnd.choice([None, {"kind": rnd.choice(["", "1", "2", "4", "7", "8", "17", "admin", "upkeep"] + (["x"] if odd else [])), "key": rnd.choice(["area", "units", "persons", "direct", "consumption"] + (["x"] if odd else []))},
                                            {"kind": "6", "key": "consumption", "fixed": num(30, 50), "unit": "kWh"}]), period=period)
        elif kind == "charges_period":
            ids = [x["id"] for x in lzs] or ["l-none"]
            body.update(period=period, persons={rnd.choice(ids): num(1, 6)}, prepaid={rnd.choice(ids): num(0, 3000)} if rnd.random() < 0.3 else {}, persons_total=num(1, 20) if rnd.random() < 0.4 else None)
            its = [x["id"] for x in st.get("items") or []]
            if its and rnd.random() < 0.6:
                body["values"] = {rnd.choice(its): {rnd.choice(ids + ["total"]): num(0, 900)}}
        elif kind == "charges_item":
            body.update(period=period, item={"name": rnd.choice(["Grundsteuer", "", "Müll"]), "amount": num(10, 4000), "rate": rnd.choice([0, 7, 19]), "kind": rnd.choice(["1", "8", "13", "admin"] + (["", "x"] if odd else [])), "key": rnd.choice(["area", "units", "persons", "direct"])})
        elif kind == "charges_item_remove":
            its = [x["id"] for x in st.get("items") or [] if x.get("source") != "cat"]
            body.update(period=period, item_id=rnd.choice(its) if its else "h9")
        elif kind == "charges_skip":
            bk = st.get("bookings") or []
            body.update(period=period, tx_id=rnd.choice(bk)["id"] if bk else -1, skip=rnd.random() < 0.7)
        elif kind == "charges_done":
            body.update(period=period, lease_id=lid, done=rnd.random() < 0.7)
        elif kind == "charges_advance":
            body.update(period=period, lease_id=lid, month="%04d-%02d" % (self.w.today.year + 1, rnd.randint(1, 12)), utilities=num(0, 600), heating=num(0, 400))
        elif kind in ("calc_save", "calc_copy"):
            c = copy.deepcopy(rnd.choice(im["calcs"])) if im.get("calcs") else {"id": "", "name": "Neu", "inputs": {}}
            for k in rnd.sample(["purchase_price", "horizon_years", "building_share_percent", "depreciation_percent", "distribution_percent"], 2):
                c["inputs"][k] = num(1, 90) if k != "purchase_price" else num(50000, 3000000)
            if kind == "calc_copy":
                c["id"] = ""
            body.update(action="calc_save", calc={"id": c["id"], "name": rnd.choice(ODD_NAMES[:8] + ["Variante"]), "inputs": c["inputs"], "active": rnd.random() < 0.4})
            stale = False
            if c["id"]:          # (as the page saves it by itself: what it knew as saved with it -- another window's change since: refused; its loans' accounts too)
                known = next(k["inputs"] for k in im["calcs"] if k["id"] == c["id"])
                stale = zlib.crc32(json.dumps(body, sort_keys=True, default=str).encode()) % 4 == 0          # (from the step itself: the other steps keep their chance)
                body["base"] = dict(known, purchase_price=-1) if stale else copy.deepcopy(known)
                if not stale:
                    accs = ["%s | %s" % (x["uuid"], x["name"]) for x in self.w.accounts if not x["group"]]
                    body["loan_accounts"] = {"Bank": accs[len(c["inputs"]) % len(accs)]} if accs else {}
        elif kind in ("calc_delete", "calc_activate"):
            body["calc_id"] = rnd.choice(im["calcs"])["id"] if im.get("calcs") and not odd else "k999"         # (deleted meanwhile on another device)
        elif kind == "update":
            accs = ["%s | %s" % (x["uuid"], x["name"]) for x in self.w.accounts if not x["group"]]
            body.update({k: v for k, v in (("name", rnd.choice(ODD_NAMES + ["Haus Süd"])), ("notes", rnd.choice(ODD_NAMES)), ("in_planning", rnd.random() < 0.5), ("address", "Musterweg 2"),
                                           ("property_account", rnd.choice(accs or [""]))) if rnd.random() < 0.5})
            n = zlib.crc32(json.dumps(body, sort_keys=True, default=str).encode())          # (from the step itself: the other steps keep their chance)
            if n % 3 == 0:                       # its worth by its rent: a multiple, none, one that is none; the year left as it is
                body["worth_factor"] = (22, 17.5, "", None, 0, 101, "zwanzig", True)[n // 3 % 8]
            if n % 5 == 0:
                body["worth_skipped"] = (self.w.today.year - 1, "", 1, "2025")[n // 5 % 4]
        elif kind == "invoice":
            path, body = "/api/properties/invoice", {"id": im.get("id"), "lease_id": lid, "month": "%04d-%02d" % (self.w.today.year, rnd.randint(1, 12)), "reason": rnd.choice(["", "Neue Miete"])}
        elif kind == "letter":
            path, body = "/api/properties/charges/letter", {"id": im.get("id"), "lease_id": lid, "period": period}
        self.note("property %s: %s%s" % (im.get("id") or "new", json.dumps({k: v for k, v in body.items() if k not in ("id", "wait", "calc")}, default=str)[:130], " (odd)" if odd else ""))
        rest = lambda c: json.dumps({k: v for k, v in c.items() if k != "real_estate"}, sort_keys=True, default=str)
        mine = lambda c: re.sub(r'"changed": "[-0-9: ]*", ', "", json.dumps(c.get("real_estate") or [], sort_keys=True, default=str))      # (but when a calculation was saved)
        before, letters0 = copy.deepcopy(app.config), json.dumps(app.letters_issued(), sort_keys=True, default=str)
        code, r = self.call(path, body)
        after = app.config
        if code != 200:
            self.t.assertTrue(r.get("error"), r)
            self.t.assertEqual(mine(after), mine(before), "refused (%s), changed all the same" % r.get("error"))
            self.t.assertEqual(json.dumps(app.letters_issued(), sort_keys=True, default=str), letters0, "refused, a letter noted all the same")
            return
        self.t.assertEqual(rest(after), rest(before), "a property's change touched other settings")
        same = lambda c: json.dumps([x for x in c.get("real_estate") or [] if x.get("id") not in (im.get("id"), (r.get("property") or {}).get("id"))], sort_keys=True, default=str)
        self.t.assertEqual(same(after), same(before), "another property changed")
        now = next((x for x in after.get("real_estate") or [] if x.get("id") == im.get("id")), None)
        if kind in ("lease_edit", "lease_save"):
            lease = next(x for x in now["leases"] if x["id"] == lz["id"]) if kind == "lease_edit" else now["leases"][-1]
            self.t.assertEqual(lease, leases.normalized(dict(body["lease"], id=lease["id"])), "the lease saved is not the one sent")
            self.t.assertEqual(len(now["leases"]), len(lzs) + (kind == "lease_save"))
            body["lease"] = dict(body["lease"], id=lease["id"])
        if kind == "afa_tx" and body["override"] is not None:
            self.t.assertEqual(now["depreciation"]["tx"][str(body["tx_id"])]["parts"], body["override"]["parts"])
        if kind == "calc_save" and "base" in body:
            self.t.assertFalse(stale, "saved over what another window had saved")
            self.t.assertEqual(now["loan_accounts"], body["loan_accounts"], "the loans' accounts not saved with the calculation")
            body["base"] = copy.deepcopy(next(k["inputs"] for k in now["calcs"] if k["id"] == body["calc"]["id"]))
        if kind == "calc_save" and not body["calc"].get("id"):          # (a copy: under the number it got -- never by its name, another may bear it)
            body["calc"] = dict(body["calc"], id=now["calcs"][-1]["id"])
        if kind in ("lease_edit", "lease_save", "afa_settings", "afa_tx", "charges_settings", "charges_cat", "charges_period", "charges_skip", "charges_done", "calc_save", "calc_activate", "update"):
            stands = mine(app.config)
            code, r2 = self.call(path, body)
            self.t.assertEqual(code, 200, r2)
            self.t.assertEqual(mine(app.config), stands, "the same saved twice is not the same")
        if kind in ("invoice", "letter"):
            e = r["letter"]
            self.t.assertNotIn((im["id"], e["number"]), [(x[0], x[2]) for x in self.made], "a letter's number given twice")
            self.made.append((im["id"], lid, e["number"], json.dumps(e, sort_keys=True, default=str)))

    def check_properties(self):
        """What holds of every property after every change: numbers of its own for each lease and calculation, one calculation
        that counts; the register adds up (each booking's parts are its amount, a year's AfA its three parts, what is written
        off and what is left are the cost); a statement's costs are the tenants' and the owner's; a letter made stays as it was."""
        app = self.run.app
        for im in app.config.get("real_estate") or []:
            for name in ("leases", "calcs"):
                ids = [str(x.get("id")) for x in im.get(name) or []]
                self.t.assertEqual(len(ids), len(set(ids)), "%s: one number twice in %s" % (im["id"], name))
            if im.get("calcs"):
                self.t.assertEqual(sum(1 for x in im["calcs"] if x.get("active")), 1, "%s: calculations that count" % im["id"])
            code, r = self.run.call("/api/properties/depreciation?id=%s" % im["id"])
            self.t.assertEqual(code, 200, r)
            finite(r, "depreciation")
            reg = r.get("register") or {}
            for b in reg.get("bookings") or []:
                self.t.assertEqual(round(sum(p["amount"] for p in b["parts"]) * 100), round(b["amount"] * 100), "%s: a booking's parts" % im["id"])
            off = 0
            for y, v in sorted((reg.get("years") or {}).items()):
                self.t.assertEqual(round(v["afa"] * 100), round((v["building"] + v["inventory"] + v["gwg"]) * 100), "%s %s: AfA" % (im["id"], y))
                off += round(v["building"] * 100)
                self.t.assertGreaterEqual(v["building_book"], 0, "%s %s: less than nothing left" % (im["id"], y))
            for path in ["/api/properties/invoices?id=%s" % im["id"]] + ["/api/properties/charges?id=%s&period=%s" % (im["id"], p) for p in ("", "%04d-%02d" % (self.w.today.year - 1, (im.get("charges") or {}).get("start") or 1))]:
                code, r = self.run.call(path)
                self.t.assertEqual(code, 200, "%s: %s" % (path, r))
                finite(r, path)
                st = r.get("charges") or {}
                for it in st.get("items") or []:     # (with the VAT in it: a business tenant's own line is without)
                    if it.get("owner") is not None:
                        theirs = [ln["gross"] for x in st["leases"] for ln in x["lines"] if ln["item"] == it["id"]]
                        self.t.assertEqual(round((sum(theirs) + it["owner"]) * 100), round(it["gross"] * 100), "%s %s: shares of %s" % (im["id"], st["period"], it["name"]))
        for pid, lid, number, was in self.made:
            now = [x for x in app.letters_issued() if x.get("property") == pid and x.get("number") == number]
            self.t.assertEqual([json.dumps(x, sort_keys=True, default=str) for x in now], [was], "a letter made is not what it was: %s" % number)
            f = json.loads(was).get("path") or json.loads(was).get("file")
            if f and not os.path.isabs(f):
                f = os.path.join(self.run.dir, "Belege", f)
            self.t.assertTrue(not f or os.path.isfile(f), "a letter's file is gone: %s" % f)

    # -- Auto-Buchungen: what waits for you approved (as shown or changed), left out, turned down, proposed again ---------------
    def approval(self):
        rnd, app, w = self.book_rnd, self.run.app, self.w
        if self.offline_mm:
            return False
        gone, lost = set(), []
        with w.lock:                                 # something Kontor booked deleted in MoneyMoney: not proposed again until you say so
            own = [x for x in w.txs if "#kontor-" in (x.get("purpose") or "")]
            for x in rnd.sample(own, min(len(own), rnd.choice([0, 1, 2, 3]))):
                a = next((a for a in w.accounts if a["uuid"] == x["accountUuid"]), None)
                w.txs.remove(x); lost.append(x)
                if a is not None:
                    a["balance"][0][0] = round(a["balance"][0][0] - x["amount"], 2)
                self.deleted.add(x["id"])
                gone |= {"%s|%s" % (x["accountUuid"], m) for m in rules.TAG_RE.findall(x["purpose"])}
                self.note("MoneyMoney: Kontor's booking %.2f of %s deleted" % (x["amount"], x["bookingDate"].date()))
            gone -= {"%s|%s" % (x["accountUuid"], m) for x in w.txs for m in rules.TAG_RE.findall(x.get("purpose") or "")}
            byhand = []                              # ... and now and then entered by hand instead, as it was: never booked against, the amount twice
            for x in lost:
                if random.Random("hand %s" % x["id"]).random() < 0.4:
                    w._id += 1
                    y = dict(x, id=w._id, purpose=rules.TAG_RE.sub("", x["purpose"]).strip(" ·"))
                    a = next((a for a in w.accounts if a["uuid"] == x["accountUuid"]), None)
                    if a is not None:
                        w.txs.append(y); byhand.append(y); a["balance"][0][0] = round(a["balance"][0][0] + y["amount"], 2)
                        self.note("... and entered by hand")
        added = lambda: [x for b in self.bridges for x in b.written if x[0] == "add"]
        n0 = len(added())

        def test_run(full=None):
            self.syncing = True
            try:
                return app.do_run(True, True, full=full)
            finally:
                self.syncing = False
        res = test_run()
        self.t.assertEqual(len(added()), n0, "a test run booked")
        turned = lambda: {x["key"] for x in app.config.get("not_book") or [] if x.get("how") == made_file.HOW}
        if gone - turned() and res.get("status") == "ok" and app.ledger.incremental:
            # a quick read has the accounts of your rules whole, of any other only the last weeks (core.fetch): an older booking deleted
            # there -- no rule would make it again -- is noticed by the next full read
            old, ruled = (w.today - timedelta(days=core.INCREMENT_DAYS)).isoformat(), core.rule_accounts(app.ledger, app.config)
            late = {"%s|%s" % (x["accountUuid"], m) for x in lost for m in rules.TAG_RE.findall(x["purpose"]) if x["accountUuid"] not in ruled and x["bookingDate"].date().isoformat() < old}
            if gone & late - turned():
                self.t.assertFalse([p for p in res.get("proposals") or [] if "%s|%s" % (p.get("account_id"), p.get("tag")) in late], "deleted, not read yet and proposed again")
                res = test_run(full=True)
                self.t.assertEqual(len(added()), n0, "a test run booked")
        rows = res.get("proposals") or []
        if gone and res.get("status") == "ok":
            held = turned()
            same = {"%s|%s" % (x["accountUuid"], m) for x in lost for m in rules.TAG_RE.findall(x["purpose"]) if any(y["purpose"] and y["purpose"] in x["purpose"] for y in byhand)}
            self.t.assertLessEqual(gone - same, held, "deleted in MoneyMoney, not noticed")          # (not read back yet and entered by hand: as if you had taken its mark out)
            self.t.assertEqual([p["key"] for p in rows if p["key"] in held], [], "deleted in MoneyMoney, proposed all the same")
        rnd2 = random.Random("%s %s" % (sorted(gone), n0))          # (its own: the walks of the fixed cases stay)
        if gone and rnd2.random() < 0.7:             # "Gelöschte wieder vorschlagen", or one of them: what is still needed waits again
            one = rnd2.random() < 0.3 and rnd2.choice(sorted(gone))
            mine = {x["key"] for x in app.config.get("not_book") or [] if x.get("how") != made_file.HOW}
            code, r = self.call("/api/bookings/restore", {"key": one} if one else {"deleted": True})
            self.t.assertEqual(code, 200, r)
            left = {x["key"] for x in app.config.get("not_book") or []}
            self.t.assertFalse(left & ({one} if one else gone), "proposed again, still on the list")
            self.t.assertLessEqual(mine, left, "turned down, gone with the deleted ones")
            res = test_run()
            rows = res.get("proposals") or []
            self.t.assertFalse({x["key"] for x in app.config.get("not_book") or []} & ({one} if one else gone), "proposed again, noted as deleted once more")
            self.note("%d deleted proposed again" % (1 if one else len(gone)))
        back = {"%s%d" % (rules.MIRROR_TAG, y["id"]) for y in byhand}
        self.t.assertEqual([p for p in rows if p["key"].split("|")[-1] in back and not p.get("note")], [], "entered by hand instead of Kontor's, mirrored back")
        self.check_created()
        self.note("test run: %d wait" % len(rows))
        off = [str(x.get("key")) for x in app.config.get("not_book") or []]
        self.t.assertEqual([p["key"] for p in rows if p["key"] in off], [], "turned down, proposed all the same")
        if not rows:
            if off:
                self.t.assertEqual(self.call("/api/bookings/restore", {"key": rnd.choice(off)})[0], 200)
                self.note("proposed again")
            return True
        pick = rnd.sample(rows, rnd.randint(1, len(rows)))
        if rnd.random() < 0.35:                       # turned down: off the list, never booked -- until "proposed again"
            keys = [p["key"] for p in pick[:rnd.randint(1, min(3, len(pick)))]]
            self.note("turned down %d" % len(keys))
            code, r = self.call("/api/bookings/reject", {"keys": keys})
            self.t.assertEqual(code, 200, r)
            self.t.assertTrue(set(keys) <= {x["key"] for x in app.config.get("not_book") or []}, "turned down, not noted")
            left = (app.store.load("state.json", {}).get("last_run") or {}).get("proposals") or []
            self.t.assertEqual([p["key"] for p in left if p["key"] in keys], [], "turned down, still in the list")
            self.t.assertEqual(len(added()), n0, "turning down booked")
            if rnd.random() < 0.4:
                self.t.assertEqual(self.call("/api/bookings/restore", {"key": keys[0]})[0], 200)
                self.t.assertNotIn(keys[0], [x["key"] for x in app.config.get("not_book") or []], "proposed again, still turned down")
                self.note("one proposed again")
            return True
        hold = [p["key"] for p in rows if p not in pick]
        code, r = self.call("/api/bookings/plan", {"hold": hold, "changes": {}})
        self.t.assertEqual(code, 200, r)
        shown = {p["key"]: p for p in r["proposals"]}
        self.t.assertEqual([k for k in hold if k in shown], [], "left out, planned all the same")
        if not shown:
            return True
        take = {k: {"shown": p["amount"]} for k, p in shown.items()}
        changed, stale = {}, rnd.random() < 0.2
        if stale:                                    # MoneyMoney moved on since: another amount than shown -- nothing at all is booked
            k = rnd.choice(sorted(take))
            take[k]["shown"] = round(take[k]["shown"] + 0.01, 2)
        elif rnd.random() < 0.4:
            k = rnd.choice(sorted(take))
            own = round(shown[k]["amount"] * rnd.choice([0.5, 1.5, 2]) or 1.0, 2) or 0.01
            changed[k] = own if shown[k]["kind"] in rules.EDIT_AMOUNT else shown[k]["amount"]      # (a value adjustment follows the account: as planned)
            take = {k: {"amount": own, "shown": changed[k]}}          # (as the page sends it: one that comes to something else without the others is not booked)
        self.note("approved %d of %d%s%s" % (len(take), len(rows), ", one with another amount" if changed else "", ", one shown otherwise" if stale else ""))
        self.syncing = True
        try:
            code, r = self.call("/api/run", {"dry_run": False, "approval": take})
            self.t.assertEqual(code, 202, r)
            end = time.time() + 120
            while time.time() < end and (app.running or app.last_result is None):
                time.sleep(0.02)
            self.t.assertFalse(app.running, "the run never ended")
        finally:
            self.syncing = False
        got = added()[n0:]
        res = app.last_result or {}
        if stale:
            self.t.assertEqual(got, [], "an amount other than shown, booked all the same")
            return True
        if res.get("status") == "ok" and not res.get("warnings"):
            self.t.assertEqual(len(got), len(take), "approved %d, booked %d: %s" % (len(take), len(got), res))
        want = sorted((k.split("|")[0], changed.get(k, p["amount"])) for k, p in shown.items() if k in take)
        self.t.assertTrue(all((x[1], round(x[3], 2)) in want for x in got), "booked otherwise than approved: %s, approved %s" % (got, want))
        return True

    def check_created(self):
        """"Von Kontor angelegt": in every order the same bookings, exactly those in MoneyMoney with Kontor's mark; each made in this
        walk names when, never later than now; sorted by it, those of unknown time stand at the old end."""
        lists = {}
        for by in ("date", "created"):
            for way in ("asc", "desc"):
                code, r = self.call("/api/runs?sort=%s&dir=%s" % (by, way))
                self.t.assertEqual(code, 200, r)
                lists[by, way] = r["created_at"]
                self.t.assertEqual(r["created_n"], len(made_file.bookings(self.run.app.ledger)))
                at = [x["created" if by == "created" else "date"] for x in r["created_at"]]
                self.t.assertEqual(at, sorted(at, reverse=way == "desc"), (by, way))
        ident = lambda rows: sorted(json.dumps(x, sort_keys=True) for x in rows)
        if len(lists["date", "asc"]) < 500:
            self.t.assertEqual(len({json.dumps(ident(v)) for v in lists.values()}), 1, "sorted, other bookings")
        now = datetime.now().strftime("%Y-%m-%d %H:%M")
        self.t.assertEqual([x for x in lists["created", "asc"] if not x["created"] or x["created"] > now], [], "made here, its time not known")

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
        if self.from_phone and body.get("external"):    # a file outside the folder: chosen at the Mac only
            self.t.assertEqual((code, after), (403, before), r)
            return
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

    def receipt_fields(self):
        """A receipt's fields changed (note, name, day, amount, kind, invoice date, another transaction), several at once, a
        year's export, the package for the tax advisor -- also with values of the wrong kind: refused, nothing changed; taken --
        it stands, and a backup reads the receipts back."""
        rnd, app = self.paper_rnd, self.run.app
        before = self.receipt_entries()
        kind = rnd.choice(["one", "one", "one", "many", "export", "chosen", "package"] if before else ["export", "package"])
        odd = rnd.random() < 0.3
        if kind in ("export", "chosen", "package"):
            year = str(rnd.choice([self.w.today.year, self.w.today.year - 1]) if not odd else rnd.choice(["", "x", "20", 2026, None, "99999"]))
            areas = [k for k in app.dataset().get("areas") or {}]
            path, body = "/api/receipts/export", {"year": year, "entity": rnd.choice(areas + [""]), "create_folder": True}
            if kind == "chosen":
                body["tx_ids"] = [e.get("tx_id") for e in rnd.sample(before, rnd.randint(1, len(before)))]
                body["tx_ids"] = [i for i in body["tx_ids"] if i is not None] + ([10 ** 12] if odd else [])
            if kind == "package":
                path, body["entity"] = "/api/receipts/tax-package", rnd.choice(areas or [""])
            self.note("%s %s" % (path.split("/")[-1], json.dumps(body, default=str)[:90]))
            code, r = self.call(path, body)
            if code == 200:
                with zipfile.ZipFile(r["file"]) as z:
                    self.t.assertIsNone(z.testzip())
                    names = z.namelist()
                    self.t.assertEqual(len(names), len({n.casefold() for n in names}), "one name twice in the archive: %s" % names)
            self.t.assertEqual(self.receipt_entries(), before, "%s changed the receipts" % kind)
            return
        text = lambda: rnd.choice(ODD_NUMBERS + [{"a": 1}, 5]) if odd and rnd.random() < 0.5 else rnd.choice(ODD_NAMES)
        day = lambda: rnd.choice(ODD_DATES + [5, ["2026-01-01"]]) if odd and rnd.random() < 0.5 else (self.w.today - timedelta(rnd.randrange(900))).isoformat()
        fields = {"note": text, "name": text, "date": day, "amount": lambda: rnd.choice(ODD_NUMBERS + ["12,50"]) if odd and rnd.random() < 0.5 else round(rnd.uniform(-900, 900), 2),
                  "kind": lambda: rnd.choice(["invoice", "document", ""] + (["x", 1] if odd else [])), "invoice_date": day}
        if kind == "one":
            e = rnd.choice(before)
            some = {k: fields[k]() for k in rnd.sample(sorted(fields), rnd.randint(1, 3))}
            if rnd.random() < 0.25:
                ids = [t["id"] for t in (self.call("/api/transactions?limit=100000")[1].get("transactions") or [])]
                some["tx_id"] = rnd.choice(ids + [None]) if not odd else rnd.choice([10 ** 12, "x", True])
            body = dict(some, id=e["id"])
        else:
            e, some = None, {}
            body = {"items": [{"id": x["id"], "invoice_date": day(), "was": x.get("invoice_date") or ""} for x in rnd.sample(before, rnd.randint(1, min(4, len(before))))]
                             + ([{"id": "gibt-es-nicht"}] if odd and rnd.random() < 0.3 else [])}
        self.note("receipt changed: %s" % json.dumps(body, default=str)[:140])
        code, r = self.call("/api/receipts/update", body)
        after = self.receipt_entries()
        self.t.assertTrue(service._receipts_form(app.store.load("receipts.json", {})), "a backup would not read the receipts back: %s" % body)
        if code != 200:
            self.t.assertEqual(after, before, "refused, changed all the same: %s" % r)
            return
        if e is not None:
            now = next(x for x in after if x["id"] == e["id"])
            for k, v in some.items():
                if k in ("kind", "invoice_date"):
                    self.t.assertEqual(now.get(k) or "", v or "", k)
                elif k == "tx_id":
                    self.t.assertEqual(now.get(k), v, k)
            rest = lambda xs: [x for x in xs if x["id"] != e["id"]]
            self.t.assertEqual(rest(after), rest(before), "another receipt changed")

    def pay_invoices(self, rnd):
        """You paid a few invoices, each with its own number in the purpose, and a sync: what the rule for receipts is for (the bookings
        of the world itself repeat amount, name and number, so none of them is the only one that fits)."""
        w, ids = self.w, []
        with w.lock:
            into = [a for a in w.accounts if a.get("iban") and not a["group"] and not a.get("portfolio") and a["currency"] == "EUR"]
            for _ in range(rnd.randint(1, 3) if into else 0):
                a, day = rnd.choice(into[:2]), max(w.start, w.today - timedelta(rnd.randrange(0, 40)))
                amount = -round(rnd.uniform(20, 3000), 2)
                w._id += 1
                w.txs.append({"id": w._id, "accountUuid": a["uuid"], "bookingDate": D.stamp(day), "valueDate": D.stamp(day), "amount": amount,
                              "currency": a["currency"], "name": rnd.choice(["Werkzeughandel Nordlicht", "Dachdeckerei Möwe GmbH"]),
                              "purpose": "Rechnung %d" % rnd.randrange(410000, 990000), "category": "", "categoryPath": "", "categoryUuid": "",
                              "accountNumber": rnd.choice(["", "DE02100100100006820102"]), "bankCode": "", "booked": True, "checkmark": False,
                              "comment": "", "bookingText": ""})
                a["balance"][0][0] = round(a["balance"][0][0] + amount, 2)
                self.cats[w._id] = {""}
                ids.append(w._id)
            self.note("MoneyMoney: %d invoices paid" % len(ids))
        self.sync()
        return ids

    def receipts_by_rule(self):
        """Electronic invoices put into the receipts folder, some that name a booking of the world as it is, some a little otherwise: switched
        on, the rule links only one that fits its transaction in everything, only what the page showed; taken away, it stays away; off again."""
        rnd, app = self.einv_rnd, self.run.app
        folder = os.path.join(self.run.dir, "Belege")
        os.makedirs(folder, exist_ok=True)
        paid = self.pay_invoices(rnd) if rnd.random() < 0.8 else []
        named = [(t, m.group(0)) for t in app.ledger.txs if t.booked and t.id > 0 and abs(t.amount) >= 1 and (t.currency or "EUR") == "EUR" and re.search(r"[A-Za-z]{3}", t.name or "")
                 for m in [re.search(r"(?<![0-9A-Za-z])[0-9]{5,12}(?![0-9A-Za-z])", t.purpose or "")] if m] if app.ledger is not None else []
        put = {}
        for t, number in rnd.sample(named, min(len(named), 3)) + [x for x in named if x[0].id in paid]:
            cents, odd = int(round(abs(t.amount) * 100)), rnd.random() < 0.3
            inv = einvoices.of(cents + odd, number=number, date=(t.booking_date - timedelta(rnd.randint(0, 20))).isoformat(), due_date="", delivered="",
                               type="380" if t.amount < 0 else "381", seller=dict(einvoices.SELLER, name=t.name.strip()[:60] or "X"), iban=[t.counter_iban] if t.counter_iban else [])
            name = "rechnung-%d-%d.xml" % (t.id, rnd.randrange(10 ** 6))
            with open(os.path.join(folder, name), "wb") as f:
                f.write(einvoices.cii(inv))
            put[name] = (t, number, odd)
        app.receipts_auto_run()
        before = self.receipt_entries()
        had = {e.get("tx_id") for e in before}
        code, v = self.call("/api/receipts/auto")
        self.t.assertEqual((code, v["on"]), (200, False), v)
        if not v["report"]:
            return
        self.note("%d electronic invoices put into the folder, %d to be linked by the rule" % (len(put), v["open"]))
        self.t.assertEqual(self.receipt_entries(), before, "off, linked all the same")
        code, r = self.call("/api/receipts/auto", {"on": True, "sig": v["sig"]})
        after = self.receipt_entries()
        new = [e for e in after if e["id"] not in {x["id"] for x in before}]
        if code != 200:                                      # (a report began meanwhile)
            self.t.assertEqual(new, []); return
        self.t.assertEqual(sorted((e["path"], e["tx_id"]) for e in new), sorted((x["file"], x["tx"]) for x in v["items"]), "linked otherwise than shown")
        for e in new:
            self.t.assertTrue(e.get("auto") and e["tx_id"] not in had, e)
            if e["path"] in put:
                t, number, odd = put[e["path"]]
                self.t.assertFalse(odd, "a cent apart, linked all the same")
                got = next(x for x in app.ledger.txs if x.id == e["tx_id"])
                self.t.assertTrue(number in re.sub(r"\s", "", got.purpose or "") and abs(got.amount) == abs(t.amount), (e, number))
        away = [e for e in new if rnd.random() < 0.5]
        for e in away:
            code, r = self.call("/api/receipts/auto", {"undo": e["id"]})
            self.t.assertEqual(code, 200, r)
        app.receipts_auto_run()
        left = {(e["path"], e["tx_id"]) for e in self.receipt_entries()}
        self.t.assertFalse(left & {(e["path"], e["tx_id"]) for e in away}, "taken away, linked again")
        self.t.assertEqual(self.call("/api/receipts/auto", {"on": False})[0], 200)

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

    def check_journal(self):
        """Protokoll -> Aktionen (journal.py): as many categories and bookings as MoneyMoney was asked to write and wrote -- not one
        missing, not one twice; a rule named where a rule entered it."""
        entries = (self.run.app.store.load(journal.FILE, {}) or {}).get("entries") or []
        if len(entries) >= journal.KEEP:
            return
        n = lambda *kinds: sum(e["n"] for e in entries if e["kind"] in kinds)
        asked = Counter(x[0] for b in self.bridges for x in b.written)
        self.t.assertEqual((n("category", "category_back"), n("booking", "by_hand")), (asked["set"], asked["add"]), "the journal against what reached MoneyMoney")
        for e in entries:
            self.t.assertTrue(e["by"] != "rule" or e["kind"] == "category", e)
            self.t.assertLessEqual(len(e["rows"]), min(e["n"], journal.ROWS))

    def check(self, sync=False, every_request=False):
        self.check_writes(sync)
        self.check_journal()
        self.check_list(settled=False)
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
        self.check_list()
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
        was = json.loads(json.dumps(self.run.app.plan_for(key)))
        code, r = self.call("/api/plan", {"area": key, "row": "%s/%s" % (k[0], row), "month": month, "value": v})
        self.t.assertEqual(code, 200, r)
        if self.undo_rnd.random() < 0.3 and r.get("undo"):          # taken back at once: exactly what was -- and set again (another step than the first)
            now, step = self.run.app.plan_for(key), r["undo"]
            code, back = self.call("/api/plan", {"area": key, "undo": step})
            self.t.assertEqual((code, self.run.app.plan_for(key)), (200, was), back)
            code, back = self.call("/api/plan", {"area": key, "undo": step})          # (a step is taken back once)
            self.t.assertEqual((code, self.run.app.plan_for(key)), (400, was), back)
            code, r = self.call("/api/plan", {"area": key, "row": "%s/%s" % (k[0], row), "month": month, "value": v})
            self.t.assertEqual((code, self.run.app.plan_for(key)), (200, now), r)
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
        # the running month as planned: what is booked of it and what is still to come, in every area, whatever was changed
        for key, area in (ds.get("areas") or {}).items():
            run, cur = area.get("plan_running"), area.get("actual_until")
            if "error" in area or not run:
                continue
            self.t.assertEqual(run, cur + ".", key)
            for sec in area["cashflow"]["sections"]:
                for z in sec["rows"]:
                    p = z.get("plan") or {}
                    if (p.get("running") or {}).get("as"):       # (a planned event whose payment stands in another row of the section: that part of the event)
                        got = p["running"]
                        self.t.assertEqual((z["kind"], z["amounts"].get(cur) or 0.0), ("event", 0.0), "%s %s" % (key, z["row"]))
                        self.t.assertTrue(0 < got["booked"] / got["plan"] <= 1, "%s %s: %s" % (key, z["row"], got))
                        self.t.assertTrue(any(((x.get("amounts") or {}).get(cur) or 0.0) / got["booked"] > 0.999 for r in sec["rows"] if r is not z
                                                    for x in [r] + (r.get("details") or [])), "%s %s: no such payment: %s" % (key, z["row"], got))
                    elif p.get("running"):
                        self.t.assertAlmostEqual(p["running"]["booked"], z["amounts"].get(cur) or 0.0, 2, "%s %s: booked" % (key, z["row"]))
            sums, proj = area["cashflow"]["sums"], area["balance"]["projection"]
            self.t.assertAlmostEqual(proj["cash"][run] - sums[cur]["bank"], sums[run]["cash_change"] - sums[cur]["cash_change"], 2, "%s: the bank balance at the end of the running month" % key)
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
        index = service._search_texts(app)[::2]                # (what a search reads: taken over from the state before, transaction by transaction)
        app._search_idx = None
        self.t.assertTrue(index == service._search_texts(app)[::2], "the search reads what a transaction said before")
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

    def by_iphone(self, step):
        """A step, now and then from an added iPhone: each change goes only confirmed for exactly that request (Phone.change)."""
        if self.phone_rnd.random() < 0.3:
            if self.phone is None:
                self.phone = Phone(self)
            if self.phone_rnd.random() < 0.3:
                self.phone.doors(self.phone_rnd)
            self.note("[iPhone]")
            self.from_phone = True
        try:
            return step()
        finally:
            self.from_phone = False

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
                if self.einv_rnd.random() < 0.08:
                    self.by_iphone(self.receipts_by_rule)
                if self.receipt_rnd.random() < 0.2:
                    self.by_iphone(self.receipts)
                    self.check_receipts()
                if self.queue_rnd.random() < 0.15:
                    self.write_queue()
                    self.check()
                if self.auto_rnd.random() < 0.25:
                    self.auto_rules()
                    self.check()
                if self.back_rnd.random() < 0.15:
                    self.check(sync=self.back_to_kontor())
                if self.plan_rnd.random() < 0.2:
                    self.planning()
                    self.check()
                if self.race_rnd.random() < 0.1:
                    self.meanwhile()
                    self.check()
                if self.rule_rnd.random() < 0.2:
                    self.by_iphone(self.plan_settings)
                    self.check()
                if self.paper_rnd.random() < 0.2:
                    self.by_iphone(self.receipt_fields)
                    self.check()
                if self.prop_rnd.random() < 0.3:
                    self.by_iphone(self.properties)
                    self.check_properties()
                    self.check()
                if self.book_rnd.random() < 0.1:
                    self.check(sync=bool(self.by_iphone(self.approval)))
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
