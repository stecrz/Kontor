"""Random runs of the booking rules against a simulated MoneyMoney: approving parts, not booking (and proposing again), deleting,
changing, moving and unmarking Kontor's bookings there, changing, deleting or entering again your own bookings (a mirrored
original, a loan payment), new payments, booking fully automatically -- and after every step what must always hold:

  * a mark exists at most once per account (nothing is ever booked twice),
  * Kontor only adds bookings, only into the offline accounts of its rules, each with its mark,
  * nothing that was in MoneyMoney is changed or removed by Kontor,
  * what is booked on approval is exactly what the approval list showed,
  * in the end everything settles: nothing left to book, the participation equals share x value of the company, every booking
    of a mirrored account has its counterpart.

All names and amounts are made up (see fixtures.py)."""
import copy
import os
import random
import shutil
import sys
import tempfile
import time
import unittest
from collections import Counter
from datetime import date, timedelta

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))
__import__("program")  # the program's parts on the path (src/<area>/), also when run alone

import fixtures as F  # noqa: E402
import core  # noqa: E402
import rules  # noqa: E402
from model import TAG_RE, shown_eur, marks_in  # noqa: E402
from fixtures import new_store  # noqa: E402
from test_e2e import TODAY, MockBridge, config_for_test, patch_today, reset_mock  # noqa: E402

BET, MINE, THEIRS, LOAN = "priv.bet.ga", "priv.bet.gb", "gb.kap.a", "ga.vd"
TARGETS = {F.uid(k) for k in (BET, MINE, THEIRS, LOAN)}             # the only accounts the rules of this test may book into


class FuzzTests(unittest.TestCase):
    today = TODAY                       # the day Kontor runs on (test_rule_worlds: each world its own)

    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="kontor-fuzz-")
        self.store = new_store(self.dir)
        reset_mock(); patch_today()

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    # -- the simulated MoneyMoney ------------------------------------------------------------------------------------------
    def txs(self):
        return MockBridge.state["txs"]

    def kontor_txs(self):
        return [t for t in self.txs() if marks_in(t.get("purpose"))]

    def balance(self, uuid):
        return next(a for a in MockBridge.state["accounts"] if a["uuid"] == uuid)["balance"][0]

    def remove(self, t):
        self.txs().remove(t); b = self.balance(t["accountUuid"]); b[0] = round(b[0] - t["amount"], 2)
        self.frozen.pop(t["id"], None)

    def add(self, key, day, amount, text):
        t = F.tx(key, day, amount, "Test", text); self.txs().append(t)
        b = self.balance(F.uid(key)); b[0] = round(b[0] + amount, 2)
        self.frozen[t["id"]] = copy.deepcopy(t)
        return t

    def mine(self, keys):
        """Your own bookings (no mark of Kontor's) in some accounts."""
        uu = {F.uid(k) for k in keys}
        return [t for t in self.txs() if t["accountUuid"] in uu and not marks_in(t.get("purpose")) and "#geaendert" not in (t.get("purpose") or "")]

    # -- what must always hold ---------------------------------------------------------------------------------------------
    def check(self, where):
        seen = Counter((t["accountUuid"], m) for t in self.txs() for m in marks_in(t.get("purpose")))
        twice = [k for k, n in seen.items() if n > 1]
        self.assertEqual(twice, [], "%s: a mark twice in an account" % where)
        for t in self.kontor_txs():
            self.assertIn(t["accountUuid"], TARGETS, "%s: booked into an account outside the rules" % where)
        for b in MockBridge.instances:
            self.assertFalse([w for w in b.written if w[0] == "set"], "%s: an existing booking was changed" % where)
        now = {t["id"]: t for t in self.txs()}
        for i, t in self.frozen.items():                    # everything that was not made by Kontor is as it was
            self.assertEqual(now.get(i), t, "%s: a booking of yours changed" % where)

    def run_once(self, cfg, dry, approve=None):
        r = core.run_once(self.store, cfg, self.today, dry=dry, force=True, bridge_factory=MockBridge, approve=approve, with_report=False)
        self.assertEqual(r["status"], "ok", r)
        self.assertFalse([w for w in r["warnings"] if "nach Buchung" in w], r["warnings"])        # balances after booking as planned
        # what only waits for its transfer is apart from the warnings: nothing to do, no dot beside Auto bookings
        self.assertFalse([w for w in r["warnings"] if "zu welcher Überweisung" in w or "auf deren Überweisung" in w], r["warnings"])
        self.assertTrue(all("Spiegelbuchung" in w for w in r["waits"]), r["waits"])
        return r

    def approve(self, cfg, rnd, part=True):
        r = self.run_once(cfg, True)
        rows = r["proposals"]
        if not rows:
            return
        hold = {p["key"] for p in rows if part and rnd.random() < 0.4}
        led = core.fetch(MockBridge(True), cfg, self.today)
        shown = core.plan_pending(led, cfg, self.store.load("state.json") or {}, self.today, hold)
        self.assertFalse(hold & {p["key"] for p in shown})
        before = len(self.txs())
        r = self.run_once(cfg, False, {p["key"]: {"shown": p["amount"]} for p in shown})
        self.assertNotIn(core.tr("s_betraege_geaendert"), r["warnings"])          # booked is what was shown
        self.assertEqual(len(self.txs()) - before, len(shown)); self.assertEqual(r["booked_count"], len(shown))
        made = {t["accountUuid"] + "|" + m: t["amount"] for t in self.txs() for m in marks_in(t.get("purpose"))}
        for p in shown:
            self.assertAlmostEqual(made[p["key"]], p["amount"], 2)

    def scenario(self, seed):
        rnd = random.Random(seed)
        cfg = core.merged_config(config_for_test(os.path.join(self.dir, "Belege")))
        cfg["companies"] = [
            dict(area=F.uid("ga"), participation=F.uid(BET) + " | B", retroactive_from=rnd.choice(["", "2026-06-01", "all"]), cycle=rnd.choice(["daily", "monthly"])),
            dict(area=F.uid("gb"))]
        cfg["account_mirrors"] = [{"a": F.uid(MINE) + " | M", "b": F.uid(THEIRS) + " | T", "from_date": rnd.choice(["", "all"])}]
        self.store.save("config.json", cfg)
        for d, amt in ((date(2026, 8, 3), -700.0), (date(2026, 9, 9), 250.0)):          # there before the mirror is set up
            F_t = F.tx(THEIRS, d, amt, "Ich", "früher"); self.txs().append(F_t)
        self.frozen = {t["id"]: copy.deepcopy(t) for t in self.txs()}
        steps = []
        touched_mirror = False
        renumbered = {}                                     # an original's old number -> its booking entered again
        for i in range(18):
            auto = rnd.random() < 0.35
            cfg["dry_run"] = not auto
            act = rnd.choice(["sync", "sync", "approve", "approve", "reject", "delete", "change", "pay", "mirror", "again", "unmark",
                              "redate", "original", "renumber", "paydel"])
            steps.append(act + ("/auto" if auto else ""))
            where = "seed %d step %d (%s)" % (seed, i, " ".join(steps[-4:]))
            if act == "sync":
                self.run_once(cfg, not auto)
            elif act == "approve":
                self.approve(cfg, rnd)
            elif act == "reject":                                                   # "Don't book" (settings)
                rows = self.run_once(cfg, True)["proposals"]
                if rows:
                    p = rnd.choice(rows)
                    cfg["not_book"] = [x for x in cfg.get("not_book") or [] if x["key"] != p["key"]] + [core.not_booked_entry(p, p["key"])]
            elif act == "delete" and self.kontor_txs():
                self.remove(rnd.choice(self.kontor_txs()))                      # you delete a booking of Kontor's in MoneyMoney
            elif act == "change":
                vals = [t for t in self.kontor_txs() if any(rules.is_value_tag(m) for m in marks_in(t["purpose"]))]
                if vals:
                    t = rnd.choice(vals); d = rnd.choice([-40.0, 15.5])
                    t["amount"] = round(t["amount"] + d, 2); b = self.balance(t["accountUuid"]); b[0] = round(b[0] + d, 2)
            elif act == "pay":                                                      # the company's value moves
                self.add("ga.kk", TODAY - timedelta(days=rnd.randint(0, 50)), rnd.choice([-1234.5, 800.0, 96.25]), "Zahlung")
            elif act == "mirror":                                                   # a new booking in one of the mirrored accounts
                self.add(rnd.choice([MINE, THEIRS]), TODAY - timedelta(days=rnd.randint(0, 20)), rnd.choice([-300.0, 120.0, 55.55]), "Einlage/Entnahme")
            elif act == "again" and cfg.get("not_book"):                       # "Propose again"
                cfg["not_book"].remove(rnd.choice(cfg["not_book"]))
            elif act == "unmark" and self.kontor_txs():                             # you remove Kontor's mark from a booking's text
                t = rnd.choice(self.kontor_txs())
                t["purpose"] = TAG_RE.sub("", t["purpose"]).strip(" ·")
            elif act == "redate" and self.kontor_txs():                             # you move a booking of Kontor's by a few days
                t = rnd.choice(self.kontor_txs())
                t["bookingDate"] = t["valueDate"] = t["bookingDate"] + timedelta(days=rnd.choice([-3, -1, 2]))
            elif act == "original" and self.mine([MINE, THEIRS]):                   # you change or delete a mirrored original
                t = rnd.choice(self.mine([MINE, THEIRS])); touched_mirror = True
                if rnd.random() < 0.5:
                    self.remove(t)
                else:
                    d = rnd.choice([-10.0, 33.3]); t["amount"] = round(t["amount"] + d, 2); b = self.balance(t["accountUuid"]); b[0] = round(b[0] + d, 2)
                    self.frozen[t["id"]] = copy.deepcopy(t)
            elif act == "renumber" and self.mine([MINE, THEIRS, "ga.kk"]):         # deleted and entered again in MoneyMoney: a new number
                t = rnd.choice(self.mine([MINE, THEIRS, "ga.kk"]))
                self.remove(t)
                again = self.add(next(k for k, u in F.U.items() if u == t["accountUuid"]), date(2026, 1, 1), t["amount"], t["purpose"])
                again.update({k: t[k] for k in ("bookingDate", "valueDate", "name", "accountNumber", "category", "categoryPath")})
                self.frozen[again["id"]] = copy.deepcopy(again)
                renumbered[t["id"]] = again
            elif act == "paydel":                                                   # a loan payment deleted in MoneyMoney
                pays = [t for t in self.mine(["ga.kk"]) if t.get("accountNumber") == F.SELLER_IBAN]
                if pays:
                    self.remove(rnd.choice(pays))
            self.check(where)
        # in the end: everything approved until nothing is left
        cfg["dry_run"] = True

        cfg["not_book"] = []          # everything under "Not booked" proposed again
        for _ in range(8):
            if not self.run_once(cfg, True)["proposals"]:
                break
            self.approve(cfg, rnd, part=False)
            self.check("seed %d settling" % seed)
        end = self.run_once(cfg, True)
        self.assertEqual(end["proposals"], [], "seed %d: something is still to book" % seed)
        led = core.fetch(MockBridge(True), cfg, TODAY)
        value = sum(a.balance for a in led.descendants(F.uid("ga")))
        if cfg["companies"][0]["cycle"] == "daily":          # daily: the participation is at share x value now
            self.assertAlmostEqual(led.accounts[F.uid(BET)].balance, round(0.4 * value, 2), 2, "seed %d: participation off" % seed)
        else:                                                        # monthly: at the end of last month
            end_of = date(TODAY.year, TODAY.month, 1) - timedelta(days=1)
            then = sum(led.balance_at(a.uuid, end_of) for a in led.descendants(F.uid("ga")))
            self.assertAlmostEqual(led.balance_at(F.uid(BET), end_of), round(0.4 * then, 2), 2, "seed %d: participation off at month end" % seed)
        # every booking of the mirrored accounts has its counterpart: the two balances moved by the same amounts
        mine = sorted(round(t["amount"], 2) for t in self.txs() if t["accountUuid"] == F.uid(MINE))
        theirs = sorted(round(-t["amount"], 2) for t in self.txs() if t["accountUuid"] == F.uid(THEIRS))
        # a mirrored booking you moved further than rules.MIRROR_MOVED_DAYS from its original, which then got a new number: by
        # design another booking -- the original is mirrored anew, the moved one is a note ("no original any more", delete it)
        moved = []
        for t in self.kontor_txs():
            oid = next((int(m[len("#kontor-gk-"):]) for m in marks_in(t.get("purpose")) if m.startswith("#kontor-gk-")), None)
            if oid not in renumbered:
                continue
            o = renumbered[oid]
            while o["id"] in renumbered:
                o = renumbered[o["id"]]
            if o in self.txs() and abs((t["bookingDate"] - o["bookingDate"]).days) > rules.MIRROR_MOVED_DAYS:
                moved.append(t)
        for t in moved:          # (another booking of yours of that amount up to MIRROR_MOVED_DAYS from it: taken for its original, the note "does not match")
            near = [o for o in self.txs() if o["accountUuid"] in {F.uid(MINE), F.uid(THEIRS)} - {t["accountUuid"]} and not marks_in(o.get("purpose")) and abs(o["amount"] + t["amount"]) < 0.005
                    and abs((o["bookingDate"] - t["bookingDate"]).days) <= rules.MIRROR_MOVED_DAYS]
            self.assertTrue([w for w in end["warnings"] if shown_eur(t["amount"]) in w and ("kein Original mehr" in w or near and "passt nicht mehr zum Original" in w)],
                            "seed %d: a moved mirrored booking without its original, no note" % seed)
        if cfg["account_mirrors"][0]["from_date"] == "all" and not touched_mirror and not moved:      # (an original you changed: a note, Kontor changes nothing)
            self.assertEqual(mine, theirs, "seed %d: mirror incomplete" % seed)
        return steps

    def test_random_runs(self):
        for seed in F.fuzz_seeds("Buchungsregeln"):          # more: KONTOR_FUZZ_SEEDS / _RANDOM / _MINUTES (nightly.yml), one again: KONTOR_FUZZ_SEED
            reset_mock(); MockBridge.instances = []
            for name in ("state.json",):
                self.store.save(name, {})
            with self.subTest(seed=seed), F.case(seed):
                self.scenario(seed)


class FetchRounds(unittest.TestCase):
    """A fetch in MoneyMoney while Kontor looks and reads (service: App.capture, core.all_fetched, core.fetch): random accounts,
    fetched in random order and at random moments, accounts left behind for weeks, deleted ones, MoneyMoney changing while Kontor
    reads."""

    def test_random_fetches(self):
        for seed in F.fuzz_seeds("Abruf in MoneyMoney"):
            with self.subTest(seed=seed), F.case(seed):
                self.rounds(seed)
                self.reads(seed)
                self.pieces(seed)

    def pieces(self, seed: int) -> None:
        """MoneyMoney answering nothing when asked for too much at once (core.read_transactions): read in pieces, every
        transaction since the start comes back exactly once -- whether MoneyMoney's end date counts its day or not, with rows
        without an id, the next read starting in pieces; a single month still too much: an error naming the period, nothing
        read is used."""
        from mm_bridge import MoneyMoneyEmpty
        r = random.Random("pieces %d" % seed)
        today = date(2026, 1, 1) + timedelta(r.randrange(400))
        start = today - timedelta(days=r.choice((20, 200, 800, 3000, 9500)))
        rows = []
        for i in range(r.choice((0, 5, 60, 400, 1500))):
            d = start - timedelta(days=30) + timedelta(days=r.randrange((today - start).days + 60))       # some before the start, some after today
            rows.append({"id": 0 if r.random() < 0.03 else 1000 + i, "accountUuid": r.choice("ab"), "bookingDate": d,
                         "amount": round(r.uniform(-500, 500), 2), "purpose": "row %d" % i})
            if not rows[-1]["id"] and r.random() < 0.3:
                rows.append(dict(rows[-1]))                      # the same twice without an id: both stay
        def day(x):
            return x["bookingDate"]
        inclusive, limit = r.random() < 0.5, r.choice((None, 3, 20, 100, 700))
        calls = []

        class Limited:
            def export_transactions(self, from_date, to_date=None, account=None):
                got = [dict(x) for x in rows if day(x) >= from_date and (to_date is None or (day(x) <= to_date if inclusive else day(x) < to_date))
                       and (not account or x["accountUuid"] == account)]
                calls.append((from_date, to_date))
                if limit is not None and len(got) > limit:
                    raise MoneyMoneyEmpty("empty")
                return got
        core._SPAN.clear()
        for account in (None, "a"):
            want = sorted(repr(sorted(x.items())) for x in rows if day(x) >= start and (not account or x["accountUuid"] == account))
            for again in range(2):
                calls.clear()
                try:
                    got = core.read_transactions(Limited(), start, today, account=account)
                except MoneyMoneyEmpty as e:
                    lo, hi = calls[-1]
                    crowded = [x for x in rows if day(x) >= lo and (hi is None or day(x) <= hi)]
                    self.assertGreater(len(crowded), limit or 0, "seed %d: given up although each piece fits" % seed)
                    self.assertLessEqual(((hi or today) - lo).days, core.SPLIT_DAYS, "seed %d: given up on a long piece" % seed)
                    self.assertIn(lo.strftime("%d.%m.%Y"), str(e))
                    continue
                self.assertEqual(sorted(repr(sorted(x.items())) for x in got), want,
                                 "seed %d: %s (%s end date, at most %s rows, read %s)" % (seed, account, "inclusive" if inclusive else "exclusive", limit, again))
                if again == 0 and (limit is None or len(want) <= limit):
                    self.assertEqual(len(calls), 1, "seed %d: split without need" % seed)
        core._SPAN.clear()

    def rounds(self, seed: int) -> None:
        """Through exactly once the last account still waited for is fetched -- never before, whatever the order, however long
        ago the fetch before was, whoever is left behind (more than a week behind it: not waited for), deleted or kept by hand,
        whoever read the first accounts (a look or a sync); a fetch of fewer accounts never is."""
        from datetime import datetime as dt
        r = random.Random(seed)
        t0 = dt(2026, 11, 4, 8, 0) + timedelta(minutes=r.randrange(0, 60 * 24 * 30))
        online = ["on%d" % i for i in range(r.randint(1, 9))]
        prev = t0 - timedelta(minutes=r.choice((r.randrange(11, 120), r.randrange(120, 60 * 24 * 6), r.randrange(60 * 24 * 8, 60 * 24 * 90))))
        before = {u: prev - timedelta(seconds=r.randrange(0, 300)) for u in online}                   # the fetch before
        behind = set(r.sample(online, r.randint(1, len(online) - 1)) if len(online) > 1 and r.random() < 0.4 else [])
        for u in sorted(behind):                                   # (sorted: the same case in every process)
            before[u] = prev - timedelta(days=r.randint(8, 400))                                       # a connection dead for weeks
        manual = {"off%d" % i: t0 - timedelta(days=r.randint(0, 50)) for i in range(r.randint(0, 3))}  # kept by hand: never waited for
        gone = r.choice(online) if len(online) > 2 and r.random() < 0.2 else None
        now = dict(before, **manual)
        if gone:
            now.pop(gone)
        waited = [u for u in online if u not in behind and u != gone]
        if not waited:
            return
        order = r.sample(waited, len(waited)) + r.sample(sorted(behind), r.randint(0, len(behind)))
        if r.random() < 0.3:                                       # a fetch of some accounts only (one by hand): never through
            order = order[:r.randint(0, len(waited) - 1)]
        keep = r.choice(waited)                                    # the fetch before as Kontor saw it (after a restart not every
        seen = {u: t for u, t in before.items() if u == keep or r.random() < 0.8}     # account's: one at least)
        at = t0
        for i, u in enumerate(order):
            at += timedelta(seconds=r.randint(1, 50))              # one fetch of all: well inside ten minutes
            now[u] = at
            for m in list(manual):
                if r.random() < 0.1:
                    now[m] = at                                    # a booking in a manual account moves its time too
            fetched = set(order[:i + 1])
            self.assertEqual(core.all_fetched(now, set(online), seen, 600, 7), set(waited) <= fetched,
                             "seed %d: after %s of %s (behind %s, gone %s, before %s)" % (seed, sorted(fetched), waited, sorted(behind), gone, prev))

    def reads(self, seed: int) -> None:
        """MoneyMoney changes at random while Kontor reads: what fetch gives back is always one state -- the accounts after the
        read as before it --, or nothing at all (MoneyMoneyBusy) when it changed during every read."""
        r = random.Random(seed)
        p = r.choice((0.0, 0.2, 0.5, 0.9, 1.0))
        accounts = F.accounts_raw({})
        plain = [a for a in accounts if not a.get("group")]
        txs = F.ga_transactions(TODAY)
        seen = {"changes": 0}

        class Moving:
            def export_accounts(self):
                if r.random() < p:                                 # a bank fetched meanwhile
                    a = r.choice(plain)
                    a["balance"][0][0] += r.choice((-1, 1)) * r.randint(1, 10 ** 6) / 100
                    if a.get("refreshTimestamp") is not None and r.random() < 0.5:
                        a["refreshTimestamp"] += timedelta(seconds=r.randint(1, 600))
                    seen["changes"] += 1
                return copy.deepcopy(accounts)

            def export_transactions(self, from_date, to_date=None, account=None):
                return [t for t in txs if not account or t["accountUuid"] == account]

            def export_portfolio(self, uuid):
                return []

        try:
            led = core.fetch(Moving(), config_for_test(), TODAY, with_portfolio=r.random() < 0.5)
        except core.MoneyMoneyBusy:
            self.assertGreaterEqual(seen["changes"], core.SETTLE_TRIES, "seed %d: given up without changes" % seed)
            return
        self.assertEqual(led.acc_sig, core.account_sig(core.accounts_from_export(copy.deepcopy(accounts))),
                         "seed %d: a state read while MoneyMoney changed was used" % seed)


class ModelDownloads(unittest.TestCase):
    """Loading a model of the assistant (llm_local.LocalAI.download_model) that breaks off, is cancelled, goes on after Kontor
    ended, meets a server that starts over, a model gone at the source or a picture part on the disk that is not right -- at
    random points, in the picture part or in the model (one file or several). After every try what must always hold:

      * one progress over the whole download: the same total in every view (picture part and model), done never above it,
      * nothing here whole and right is loaded again: a picture part that is right is read and checked, not fetched,
      * nothing lies there unnamed: what is on the disk is exactly what the leftovers name (begun); deleting takes all of it,
      * once through: every file exactly as published, nothing left over."""

    def test_random_downloads(self):
        for seed in F.fuzz_seeds("Modell-Download"):
            with self.subTest(seed=seed), F.case(seed):
                self.downloads(seed)

    def downloads(self, seed: int) -> None:
        import hashlib
        import io
        import json
        import urllib.error
        import llm_local as L
        r = random.Random(seed)
        blob = lambda tag, n: tag + bytes(r.randrange(256) for _ in range(n))
        lfs = lambda d: {"oid": hashlib.sha256(d).hexdigest(), "size": len(d)}
        several = r.random() < 0.4
        if several:
            mid, repo, k = "qwen3.8-flash-next", "unsloth/Qwen3.8-Flash-Next-GGUF", r.randint(2, 4)
            names = ["Qwen3.8-Flash-Next-UD-IQ4_XS-%05d-of-%05d.gguf" % (i, k) for i in range(1, k + 1)]
            paths = ["UD-IQ4_XS/" + n for n in names]
            tree = [{"type": "directory", "path": "UD-IQ4_XS", "size": 0}]
        else:
            mid, repo = "qwen3.6-35b-a3b", "unsloth/Qwen3.6-35B-A3B-GGUF"
            names = paths = ["Qwen3.6-35B-A3B-UD-Q4_K_M.gguf"]
            tree = []
        data = [blob(b"GGUF", r.randint(1, 2500)) for _ in names]
        tree += [{"type": "file", "path": p, "size": len(d), "lfs": lfs(d)} for p, d in zip(paths, data)]
        base = "https://huggingface.co/%s/resolve/main/" % repo
        files = {base + p: d for p, d in zip(paths, data)}
        eyes = blob(b"GGUF-eyes", r.randint(1, 900)) if r.random() < 0.8 else None
        if eyes is not None:
            tree.append({"type": "file", "path": "mmproj-F16.gguf", "size": len(eyes), "lfs": lfs(eyes)})
            files[base + "mmproj-F16.gguf"] = eyes
        whole = sum(map(len, data)) + (len(eyes) if eyes is not None else 0)
        tmp = tempfile.mkdtemp(prefix="kontor-dl-")
        new_ai = lambda: L.LocalAI(os.path.join(tmp, "assistant"), tmp, tmp + "-prog")
        net = {"ai": new_ai(), "calls": [], "views": [], "cut": None, "no_range": False, "gone": False}

        class Resp:
            def __init__(self, name, body, start):
                self.io, self.name, self.start = io.BytesIO(body), name, start
                self.status, self.headers = 206 if start else 200, {}

            def read(self, n=-1):
                net["views"].append(net["ai"].job_view())
                cut = net["cut"]
                at = self.start + self.io.tell()
                if cut and cut[0] == self.name and at >= cut[1]:
                    net["cut"] = None
                    if cut[2] == "break":
                        raise OSError("connection lost")
                    net["ai"].cancel_job()                  # cancelled: the download ends before its next piece
                return self.io.read(min(n, r.randint(1, 300)))

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

        def answer(url, kind, headers=None, timeout=30):
            assert L.host_allowed(url, kind), url
            plain = url.split("?")[0]
            if plain == "https://huggingface.co/api/models/%s/tree/main" % repo:
                body = io.BytesIO(json.dumps(tree).encode())
                return type("Tree", (), {"read": lambda s, n=-1: body.read(n), "status": 200, "headers": {},
                                         "__enter__": lambda s: s, "__exit__": lambda s, *a: False})()
            name = plain.rsplit("/", 1)[-1]
            if plain not in files or (net["gone"] and name != "mmproj-F16.gguf"):
                raise urllib.error.HTTPError(url, 404, "Not Found", {}, None)
            rng = (headers or {}).get("Range")
            start = int(rng.split("=")[1].rstrip("-")) if rng and not net["no_range"] else 0
            net["calls"].append((name, start))
            return Resp(name, files[plain][start:], start)

        place = lambda n: net["ai"].model_path(repo, n)
        folder = os.path.dirname(place(names[0]))
        on_disk = lambda: sum(os.path.getsize(os.path.join(folder, x)) for x in os.listdir(folder)) if os.path.isdir(folder) else 0
        orig = L._open
        L._open = answer
        try:
            tries = r.randint(1, 6)
            for i in range(tries + 1):
                last = i == tries                            # the last try: nothing in its way
                if r.random() < 0.3:
                    net["ai"] = new_ai()                     # Kontor ended and started again: nothing in memory, the disk as it was
                at = place("mmproj-F16.gguf")
                if eyes is not None and os.path.isfile(at) and r.random() < 0.25:
                    with open(at, "wb") as f:                # the part on the disk not right (the same size or another)
                        f.write(blob(b"x", len(eyes) - 1 if r.random() < 0.5 else r.randint(0, 900)))
                part_right = eyes is not None and os.path.isfile(at) and open(at, "rb").read() == eyes
                net["no_range"] = not last and r.random() < 0.15
                net["gone"] = not last and r.random() < 0.1
                hit = r.choice(["mmproj-F16.gguf"] * (eyes is not None) + names)
                net["cut"] = None if last else (hit, r.randint(0, len(files[base + ("mmproj-F16.gguf" if hit == "mmproj-F16.gguf" else paths[names.index(hit)])])),
                                                r.choice(("break", "cancel")))
                net["calls"].clear(); net["views"].clear()
                net["ai"].download_model(mid)
                t0 = time.time()
                while net["ai"].job["state"] == "running" and time.time() - t0 < 20:
                    time.sleep(0.002)
                v = net["ai"].job_view()
                case = "try %d of %d, %s, cut %s, no range %s, gone %s: %s" % (i + 1, tries + 1, "several" if several else "one file", net["cut"], net["no_range"], net["gone"], v)
                for w in net["views"] + [v]:                 # one progress over all of it
                    self.assertEqual(w["total"], whole, case)
                    self.assertTrue(0 <= w["done"] <= whole, case)
                if part_right:                               # what is here and right is not loaded again
                    self.assertNotIn("mmproj-F16.gguf", [n for n, _ in net["calls"]], case)
                if last:
                    self.assertEqual(v["state"], "done", case)
                    break
                self.assertIn(v["state"], ("done", "error", "cancelled"), case)
                if v["state"] == "done":
                    break
                self.assertEqual(on_disk(), (net["ai"].begun().get(mid) or {}).get("bytes", 0), case)     # nothing unnamed
                if r.random() < 0.15:                        # what was begun deleted: all of it
                    net["ai"].delete_model(mid)
                    self.assertEqual((os.path.exists(folder), net["ai"].begun()), (False, {}), case)
            m = net["ai"].models()[mid]
            for n, d in zip(names, data):
                with open(place(n), "rb") as f:
                    self.assertEqual(f.read(), d)
            if eyes is not None:
                with open(m["mmproj_path"], "rb") as f:
                    self.assertEqual(f.read(), eyes)
            self.assertEqual((net["ai"].begun(), sorted(os.listdir(folder))), ({}, sorted(names + ["mmproj-F16.gguf"] * (eyes is not None))))
            net["ai"].delete_model(mid)
            self.assertFalse(os.path.exists(folder))
        finally:
            L._open = orig
            shutil.rmtree(tmp, ignore_errors=True)


class Seeds(unittest.TestCase):
    """Which cases a random test runs: the fixed ones, those found before, and new ones drawn anew every run; one again by its number."""

    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="kontor-seeds-"); self.addCleanup(shutil.rmtree, self.dir, True)

    def test_fixed_found_and_new(self):
        from unittest import mock
        env = {k: v for k, v in os.environ.items() if not k.startswith("KONTOR_FUZZ")}
        with mock.patch.dict(os.environ, env, clear=True), mock.patch.object(F, "FOUND", [1234567]):
            self.assertEqual(list(F.fuzz_seeds()), list(range(40)) + [1234567])                # a push: the 40 fixed ones and the found
            os.environ.update(KONTOR_FUZZ_SEEDS="5", KONTOR_FUZZ_RANDOM="300")
            a, b = list(F.fuzz_seeds()), list(F.fuzz_seeds())
            self.assertEqual(a[:6], [0, 1, 2, 3, 4, 1234567]); self.assertEqual(len(a), 306)
            self.assertTrue(all(10 ** 6 <= x < 10 ** 9 for x in a[6:]))                          # never one of the fixed ones
            self.assertNotEqual(a[6:], b[6:])                                                   # new every run
            # as many as fit into the time: drawn until it is over, then the numbers into GitHub's summary of the run
            os.environ.update(KONTOR_FUZZ_SEEDS="0", KONTOR_FUZZ_RANDOM="0", KONTOR_FUZZ_MINUTES="0.002",
                              GITHUB_STEP_SUMMARY=os.path.join(self.dir, "summary.md"))
            t0 = time.monotonic(); n = sum(1 for _ in F.fuzz_seeds("Probe"))
            self.assertGreater(n, 1); self.assertGreaterEqual(time.monotonic() - t0, 0.11)
            with open(os.environ["GITHUB_STEP_SUMMARY"], encoding="utf-8") as f:
                self.assertEqual(f.read(), "- Probe: 0 feste, 1 gefundene, %d neue Fälle\n" % (n - 1))
            # none twice: one found that is a fixed one as well, one drawn again
            os.environ.update(KONTOR_FUZZ_SEEDS="2", KONTOR_FUZZ_RANDOM="2", KONTOR_FUZZ_MINUTES="0")
            drawn = iter([2000000, 9000000, 2000000, 3000000])
            with mock.patch.object(F.random, "SystemRandom", lambda: mock.Mock(randrange=lambda a, b: next(drawn))):
                self.assertEqual(list(F.fuzz_seeds(found=[1, 9000000, 9000000])), [0, 1, 9000000, 2000000, 3000000])
            os.environ["KONTOR_FUZZ_SEED"] = "5551234, 7"
            self.assertEqual(list(F.fuzz_seeds()), [5551234, 7])                                # just these again
        # a failure names its case, also where pytest does not show the subtest (Python 3.9)
        for err in (AssertionError("1 != 2"), KeyError("x")):
            with self.assertRaisesRegex(AssertionError, "^seed 5551234: "):
                with F.case(5551234):
                    raise err
        with self.assertRaisesRegex(AssertionError, "^seed 7 step 3"):          # named already: unchanged
            with F.case(7):
                raise AssertionError("seed 7 step 3 (x)")


if __name__ == "__main__":
    unittest.main(verbosity=1)
