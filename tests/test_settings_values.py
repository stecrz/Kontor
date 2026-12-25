"""Every value of every setting (the user, 2026-12-01: the program never falls over, whatever value and setting): each key
Kontor keeps in its settings -- every key of the configuration, also inside rules, areas, properties and lists, the key
missing or one it does not know --, and every field of the other pages that change settings (planning, the assistant,
cash flow positions, the areas and period to assign, the language, how an account is fetched), set to values valid and
invalid: other types, empty, absurd numbers and dates, markup, very long, the default. Each is saved or rejected with a
message -- never a service error. Then:

  * what Kontor shows it takes back unchanged (saving the read-back settings again changes nothing);
  * the report builds, a sync runs, the pages' requests answer;
  * Kontor starts anew on what it saved (the service after a restart);
  * nothing leaves this machine (any connection outside 127.0.0.1 fails the test).

The fields of a page are read from the service's own code (what its handler takes from the request), so a new one is in
it from the start. Every run: a sample of the values (KONTOR_SETTINGS_SAMPLE, default 30) on one fixed world; at night every value
of every setting of the fixed worlds, shared among three jobs (KONTOR_SETTINGS_SHARD), then random worlds until the time is up. A failure names the setting and the value."""
import copy
import hashlib
import inspect
import json
import os
import random
import re
import socket
import sys
import time
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))
__import__("program")  # the program's parts on the path (src/<area>/), also when run alone
import fixtures as F                  # noqa: E402
import data_worlds as D               # noqa: E402
import assistant as A                 # noqa: E402
import service                        # noqa: E402
from service import App               # noqa: E402
from test_data_worlds import Running, at_night, finite, get_requests  # noqa: E402

ANSWERS = (200, 202, 400, 404, 409)     # saved, or rejected with a message -- never a service error
VALUES = [None, True, False, 0, -1, 1, 2, 0.5, -0.01, 1e15, -1e15, 10 ** 18, "", " ", "x", "0", "-1", "1,5", "1e400", "NaN", "Infinity",
          "2026-02-30", "9999-12-31", "0000-00-00", "2026-01-01", "<script>alert(1)</script>", "a" * 5000, "x | y", "{year}/{x}", "😀",
          "‮ltr", [], [None], ["x"], [1, "x"], [[]], [{}], {}, {"x": 1}, {"": None}]
MISSING = object()                      # the key taken away
UNKNOWN = ("__unbekannt__", {"x": [1, None]})
# settings whose values are places on this machine: only places inside the test's own folder (a page cannot send others
# to a Mac's Kontor than its own -- and the test must not scan or create folders elsewhere)
PLACES = {("receipts", "folder"), ("ui", "tls_cert"), ("ui", "tls_key")}
# a key that names one thing of a world (an account, a category, a list's place): the same setting in every world
SPECIFIC = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-|\\| \| |^dw\d+$|^k\d+$|^b\d+$")
# the pages that change settings -- what each takes from the request is read from the service's code
PAGES = ("/api/plan", "/api/assistant/settings", "/api/categories/positions", "/api/categories/areas", "/api/language", "/api/sync", "/api/deadlines")


def page_fields(path):
    """The fields a page's handler takes from the request: in its own branch of the service and in the functions it hands the
    request to (body.get("x"), body["x"], "x" in body)."""
    src = inspect.getsource(service.make_handler)
    block, at = "", 0
    while True:                                          # (each branch for it: the demo's and Kontor's own)
        i = src.find('if path == "%s":' % path, at)
        if i < 0:
            break
        indent = len(src[:i]) - len(src[:i].rstrip(" "))
        m = re.compile(r"\n {0,%d}\S" % indent).search(src, i + 1)
        block += src[i:m.start() if m else len(src)]
        at = i + 1
    handed = {"_update_plan": service._plan_update}
    for name in set(re.findall(r"(\w+)\((?:[^()]*,\s*)?body\b", block)):     # plan_update(app, body), a.set(body), save_positions(.., body, ..)
        for fn in [handed.get(name)] + [getattr(o, name, None) for o in (service, service.App, A.Assistant)]:
            if callable(fn):
                try:
                    block += inspect.getsource(fn)
                except (OSError, TypeError):
                    pass
    keys = set(re.findall(r'body\.get\("([a-z_]+)"', block)) | set(re.findall(r'body\["([a-z_]+)"\]', block)) | \
        set(re.findall(r'"([a-z_]+)" in body', block))
    return sorted(keys)


def paths_of(x, path=()):
    """Every key of a setting, inside dicts and lists (the first items of a list), and each node as a whole."""
    out = [path] if path else []
    if isinstance(x, dict):
        for k, v in x.items():
            out += paths_of(v, path + (k,))
    elif isinstance(x, list):
        for i, v in enumerate(x[:2]):
            out += paths_of(v, path + (i,))
    return out


def put(cfg, path, value):
    """cfg with value at path (MISSING: the key taken away); False when the path is no longer there."""
    node = cfg
    for k in path[:-1]:
        if isinstance(node, dict) and k in node or isinstance(node, list) and isinstance(k, int) and k < len(node):
            node = node[k]
        else:
            return False
    k = path[-1]
    if isinstance(node, dict):
        if value is MISSING:
            node.pop(k, None)
        else:
            node[k] = value
        return True
    if isinstance(node, list) and isinstance(k, int) and k < len(node):
        if value is MISSING:
            node.pop(k)
        else:
            node[k] = value
        return True
    return False


class NothingOut:
    """Any connection outside this machine fails (a setting must never make Kontor reach out in a test)."""

    def __enter__(self):
        self.real = socket.socket.connect
        real = self.real

        def connect(sock, address):
            host = address[0] if isinstance(address, tuple) else address
            if isinstance(host, str) and host not in ("127.0.0.1", "::1", "localhost") and not host.startswith("/"):
                raise AssertionError("a connection out of this machine: %r" % (address,))
            return real(sock, address)
        socket.socket.connect = connect
        return self

    def __exit__(self, *exc):
        socket.socket.connect = self.real


class Settings:
    """One world, its service; settings changed one at a time, each checked, then put back."""

    def __init__(self, t, world):
        self.t, self.w = t, world
        self.run = Running(world)
        self.places = [os.path.join(self.run.dir, "neu"), os.path.join(self.run.dir, "<b>x</b>"), os.path.join(self.run.dir, "a" * 200), "", None, 5, []]
        self.base = copy.deepcopy(self.run.app.config)

    def close(self):
        self.run.close()

    def call(self, path, body, what):
        code, r = self.run.call(path, body)
        self.t.assertIn(code, ANSWERS, "%s: %s" % (what, r))
        finite(r, what)
        return code, r

    def all_cases(self):
        """(where, value) for every key of the configuration and every field of the pages that change settings."""
        out = []
        for p in paths_of(self.base):
            if p[0] == "assistant":
                continue                                        # (its own page: /api/assistant/settings)
            values = self.places if p[:2] in PLACES and len(p) == 2 else VALUES
            out += [("config", p, v) for v in values + [MISSING]]
        out += [("config", (k,), UNKNOWN[1]) for k in (UNKNOWN[0],)]
        for page in PAGES:
            fields = set(page_fields(page)) - {"wait"}
            if page == "/api/assistant/settings":
                fields |= set(self.run.app.assistant.settings())          # each of its settings by name
            for field in sorted(fields):
                out += [(page, (field,), v) for v in VALUES + [MISSING]]
        return out

    def one(self, kind, path, value):
        what = "%s %s = %s" % (kind, "/".join(map(str, path)), json.dumps(value, default=lambda o: "<missing>")[:80])
        app = self.run.app
        if kind == "config":
            cfg = copy.deepcopy(app.config)
            if not put(cfg, path, value):
                return
            body = {"config": cfg, "rules_seen": [app.config.get(k) or [] for k in service.RULE_SECTIONS]}
            code, r = self.call("/api/config", body, what)
            if code == 409 and r.get("findings"):
                code, r = self.call("/api/config", dict(body, anyway=True), what + " (anyway)")
        else:
            body = {} if value is MISSING else {path[0]: value}
            if kind == "/api/sync":
                acc = next((a["uuid"] for a in self.w.accounts if not a["group"]), "")
                body = dict({"account": acc}, **body)
            code, r = self.call(kind, body, what)
        self.after(what)

    def after(self, what):
        """What must hold after any setting: shown and taken back unchanged, a report, a sync, the requests, a new start."""
        run, app = self.run, self.run.app
        code, shown = run.call("/api/config")
        self.t.assertEqual(code, 200, "%s: settings not shown: %s" % (what, shown))
        again = {"config": shown["config"] if "config" in shown else shown, "rules_seen": [app.config.get(k) or [] for k in service.RULE_SECTIONS]}
        before = json.dumps(app.config, sort_keys=True, default=str)
        code, r = run.call("/api/config", again)
        self.t.assertIn(code, (200, 409), "%s: what Kontor shows, saved again: %s" % (what, r))
        if code == 200:
            self.t.assertEqual(json.dumps(app.config, sort_keys=True, default=str), before, "%s: saving what it shows changed it" % what)
        ok, err = app.rebuild_report(wait=True, grund="test")
        ds = app.dataset()
        finite(ds, what)
        for key, area in (ds.get("areas") or {}).items():
            self.t.assertNotIn("error", area, "%s: area %s" % (what, key))
        res = app.do_run(True, True)
        self.t.assertNotEqual(res.get("status"), "error", "%s: sync: %s" % (what, res))
        for path in ["/api/status", "/api/dataset", "/api/accounts", "/api/categories", "/api/assistant/status"] + \
                self.rnd_requests(ds):
            raw = "/export/" in path
            code, body = run.call(path, raw=raw)
            self.t.assertEqual(code, 200, "%s: %s answers %s" % (what, path, body if not raw else body[:200]))
        # the automatic sync: the interval shown is the one the schedule keeps (at least 5 minutes); off, nothing is due
        code, st = run.call("/api/status")
        auto, every = st["service"]["automatic"], st["service"]["interval_minutes"]
        self.t.assertEqual((every, isinstance(auto, bool)), (app.interval_minutes(), True), "%s: interval shown %r" % (what, every))
        self.t.assertGreaterEqual(every, 5, what)
        now = time.time()
        self.t.assertEqual(app._sync_due(now + every * 60)[0], auto, "%s: due after the interval" % what)
        if every > 5:
            self.t.assertFalse(app._sync_due(app.last_run_at + every * 60 - 61)[0], "%s: due before the interval" % what)
        # Kontor started anew on what it saved (a restart reads it back from its encrypted folder)
        anew = App(app.store, run.dir, bridge_factory=self.w.bridge)
        try:
            anew.config.get("ui")
        finally:
            try:
                anew.assistant_stop()
            except Exception:
                pass

    def rnd_requests(self, ds):
        paths = [p for p in get_requests(self.w, ds) if "/history?" not in p]
        return random.Random(len(paths)).sample(paths, min(4, len(paths)))

    def reset(self):
        """Back to the world's own settings (and its plan and assistant as they were)."""
        app = self.run.app
        body = {"config": copy.deepcopy(self.base), "rules_seen": [app.config.get(k) or [] for k in service.RULE_SECTIONS], "anyway": True}
        code, r = self.run.call("/api/config", body)
        self.t.assertEqual(code, 200, "settings put back: %s" % r)


class Found(unittest.TestCase):
    """What the sweep found, as fixed cases -- each was a service error (500) or a NaN on a page: a section or setting of the
    wrong kind (ui = 1, updates = "-1", tax.property_loans = -1, schedule.full_read_days = [], a category's account a number,
    a property's account a number, its loan accounts {"x": 1}); a loan's counter IBANs as a list (the rule reads them so, the
    check expected a text); the planning's tables as texts or numbers; cash flow positions not as a table; one of the
    assistant's settings as a list; "NaN" as an amount of a property's calculation."""

    @classmethod
    def setUpClass(cls):
        cls.svc = Running(D.World("voll"))

    @classmethod
    def tearDownClass(cls):
        cls.svc.close()

    def save(self, change):
        app = self.svc.app
        cfg = copy.deepcopy(app.config)
        change(cfg)
        return self.svc.call("/api/config", {"config": cfg, "rules_seen": [app.config.get(k) or [] for k in service.RULE_SECTIONS], "anyway": True})

    def test_settings_of_the_wrong_kind(self):
        base = copy.deepcopy(self.svc.app.config)
        for name, change, kept in (
                ("ui", lambda c: c.__setitem__("ui", 1), lambda c: isinstance(c["ui"], dict)),
                ("updates", lambda c: c.__setitem__("updates", "-1"), lambda c: c["updates"]["repo"] == "stecrz/Kontor"),
                ("tax.property_loans", lambda c: c["tax"].__setitem__("property_loans", -1), lambda c: c["tax"]["property_loans"] == {}),
                ("tax.distribution", lambda c: c["tax"].__setitem__("distribution", {"A": 3, "B": {"months": "6", "reserve": -1}, "C": {"months": 13, "reserve": 5}}),
                 lambda c: c["tax"]["distribution"] == {"C": {"reserve": 5.0}}),
                ("tax.profit", lambda c: c["tax"].__setitem__("profit", {"A": 3, "B": {"2025": {"profit": "6"}}, "C": {"2025": {"profit": -7, "paid": -1}, "x": {}}}),
                 lambda c: c["tax"]["profit"] == {"C": {"2025": {"profit": -7.0}}}),
                ("tax.partner_of", lambda c: c["tax"].__setitem__("partner_of", {"A": "x", "5": ["x"], "6": "Anna", "7": " "}), lambda c: c["tax"]["partner_of"] == {"6": "Anna"}),
                ("tax.rental_rows", lambda c: c["tax"].__setitem__("rental_rows", {"A": 3, "B": ["admin"], "C": "admin", "D": "afa_building"}), lambda c: c["tax"]["rental_rows"] == {"C": "admin"}),
                ("tax.hoa", lambda c: c["tax"].__setitem__("hoa", {"m": {"A": {"2025": {"reserve": "x", "admin": -1, "used": 5}, "25": {"used": 5}}, "B": 3, "C": {"2025": []}}, "p": 3}),
                 lambda c: c["tax"]["hoa"] == {"m": {"A": {"2025": {"used": 5.0}}}}),
                ("tax.returns", lambda c: c["tax"].__setitem__("returns", {"a": 5, "b": {"by": ["self"]}, "c": {"by": "self", "since": 7}}), lambda c: c["tax"]["returns"] == {"c": {"by": "self", "since": ""}}),
                ("deadlines", lambda c: c.__setitem__("deadlines", 5), lambda c: len(c["deadlines"]["own"]) == 7),          # (changed on its own page only)
                ("schedule.full_read_days", lambda c: c["schedule"].__setitem__("full_read_days", []), lambda c: c["schedule"]["full_read_days"] == 30),
                ("dry_run", lambda c: c.__setitem__("dry_run", "no"), lambda c: c["dry_run"] is True),
                ("a category's account", lambda c: c["cashflow"].setdefault("category_to_account", {}).__setitem__("X\\Y", 2),
                 lambda c: "X\\Y" not in c["cashflow"]["category_to_account"]),
                # 3.18.1 (a night): a table or a list among the transfer categories stopped Kategorisieren ("unhashable type")
                ("cashflow.transfer_categories", lambda c: c["cashflow"].__setitem__("transfer_categories", [{"": None}, [1, "x"], None, 5, "Umbuchung"]),
                 lambda c: c["cashflow"]["transfer_categories"] == ["Umbuchung"])):
            with self.subTest(name):
                try:
                    code, r = self.save(change)
                    self.assertEqual(code, 200, r)                      # saved -- the value of the wrong kind as its default
                    self.assertTrue(kept(self.svc.app.config), self.svc.app.config)
                    self.svc.app.rebuild_report(wait=True, grund="test")
                    for path in ("/api/categories/unassigned?min=", "/api/dataset", "/api/categories"):
                        code, r = self.svc.call(path)
                        self.assertEqual(code, 200, "%s: %s" % (path, r))
                finally:
                    self.save(lambda c: c.clear() or c.update(copy.deepcopy(base)))

    def test_a_property_and_a_loan(self):
        app = self.svc.app
        if app.config.get("real_estate"):
            for v in (1, True, ["x"], {"x": 1}):
                code, r = self.save(lambda c, v=v: c["real_estate"][0].__setitem__("property_account", v))
                self.assertEqual(code, 200, r)
                self.assertNotIn("property_account", app.config["real_estate"][0])
            code, r = self.save(lambda c: c["real_estate"][0].__setitem__("loan_accounts", {"x": 1, "y": "a | b"}))
            self.assertEqual(code, 200, r)
            self.assertEqual(app.config["real_estate"][0]["loan_accounts"], {"y": "a | b"})
        cfg = copy.deepcopy(app.config)
        if cfg.get("loans"):                                     # counter IBANs as a list: each checked, as the rule reads them
            cfg["loans"][0]["detection"] = {"counter_iban": ["x", "DE00"]}
            found = service.check_config(app.ledger, app.categories_raw, service.merged_config(cfg))
            self.assertEqual(sum(1 for f in found if f["severity"] == "error" and "IBAN" in f["text"]), 2, found)

    def test_pages_with_tables_of_the_wrong_kind(self):
        area = (self.svc.app.config.get("areas") or [{}])[0].get("id")
        for path, body in (("/api/plan", {"area": area, "parameter": "x"}), ("/api/plan", {"area": area, "loans": 1.5}),
                           ("/api/plan", {"area": area, "loans": {"a": "x"}}), ("/api/plan", {"area": area, "appreciation": []}),
                           ("/api/plan", {"area": area, "event": "x"}), ("/api/plan", {"area": area, "appreciation": {"a": {"percent_pa": "NaN"}}}),
                           ("/api/categories/positions", {"positions": "x"}), ("/api/categories/positions", {"accounts": 5}),
                           ("/api/categories/positions", {"positions": {"Lebenshaltung": ["x"]}}),
                           ("/api/deadlines", {"action": "own_save", "entry": "x"}), ("/api/deadlines", {"action": "own_save", "entry": {"text": ["x"], "date": 5}}),
                           ("/api/deadlines", {"action": "own_save", "entry": {"text": "x", "date": "2026-02-30"}}), ("/api/deadlines", {"action": ["done"]}),
                           ("/api/deadlines", {"action": "done", "key": "vat:a:2026-01"}), ("/api/deadlines", {"action": "done", "key": ["own:x"]}),
                           ("/api/assistant/settings", {"check_mode": ["daily"]}), ("/api/assistant/settings", {"sandbox": {"x": 1}})):
            with self.subTest(path=path, body=body):
                code, r = self.svc.call(path, body)
                self.assertEqual(code, 400, r)
                self.assertTrue(r.get("error"), r)

    def test_a_new_start_reads_its_cache(self):
        """Started anew, the thread that reads the cached state ran before the service had all it needs (mm_probe) and fell
        over -- the cache was not read. Now it starts last."""
        import threading
        caught, before = [], threading.excepthook
        threading.excepthook = lambda a: caught.append(a)
        try:
            anew = App(self.svc.app.store, self.svc.dir, bridge_factory=self.svc.w.bridge)
            for t in [t for t in threading.enumerate() if t.name == "kontor-cache"]:
                t.join(30)
            anew.assistant_stop()
        finally:
            threading.excepthook = before
        self.assertEqual([repr(a.exc_value) for a in caught if a.thread is not None and a.thread.name == "kontor-cache"], [])

    def test_no_number_is_none(self):
        import realestate
        for v in ("NaN", "nan", "Infinity", "1e400", float("nan"), float("inf")):
            self.assertEqual(realestate._f(v, 7.0), 7.0, v)
        self.assertEqual(realestate._f("1,5"), 1.5)


class EveryValue(unittest.TestCase):
    def test_fields_are_read_from_the_code(self):
        """The pages' fields come from the service's code: each page names some, the planning its main ones."""
        for page in PAGES:
            self.assertTrue(page_fields(page), page)
        self.assertTrue({"parameter", "loans", "event"} <= set(page_fields("/api/plan")), page_fields("/api/plan"))
        self.assertTrue({"rights", "web_trusted"} <= set(page_fields("/api/assistant/settings")), page_fields("/api/assistant/settings"))

    def test_every_value_of_every_setting(self):
        """At night: every value of every setting of the fixed worlds (each setting once, in the first world that has it),
        shared among the night's jobs (KONTOR_SETTINGS_SHARD "i/n"), then random worlds until the time is up. Every run: a
        sample (KONTOR_SETTINGS_SAMPLE, default 30) on one world."""
        night = at_night()
        with NothingOut():
            if not night:
                return self.sweep(D.World("voll"), int(os.environ.get("KONTOR_SETTINGS_SAMPLE") or 30))
            i, n = (int(x) for x in (os.environ.get("KONTOR_SETTINGS_SHARD") or "1/1").split("/"))
            until = time.monotonic() + 60 * float(os.environ.get("KONTOR_FUZZ_MINUTES") or 0)     # (counted from the start of the test)
            seen = set()
            for name in D.FIXED:
                self.sweep(D.World(name), None, seen=seen, shard=(i - 1, n))
            for seed in F.fuzz_seeds("Einstellungen", fixed_env="KONTOR_SETTINGS_SEEDS", fixed_default=0, found=[]):
                if time.monotonic() > until:
                    break
                with self.subTest(seed=seed), F.case(seed):
                    self.sweep(D.World(seed=seed), 300)

    def sweep(self, w, sample, seen=None, shard=None):
        s = Settings(self, w)
        try:
            cases = s.all_cases()
            if seen is not None:                         # each setting and value once over the fixed worlds, then this job's share
                fresh = []
                for c in cases:
                    key = (c[0], tuple("*" if isinstance(p, int) or SPECIFIC.search(str(p)) else p for p in c[1]), json.dumps(c[2], default=str))
                    if key not in seen:
                        seen.add(key)
                        fresh.append((key, c))
                cases = [c for key, c in fresh if shard is None or int(hashlib.sha256(repr(key).encode()).hexdigest(), 16) % shard[1] == shard[0]]
            if sample is not None:
                cases = random.Random(w.label).sample(cases, min(sample, len(cases)))
            for kind, path, value in cases:
                with self.subTest(world=w.label, setting="%s %s" % (kind, "/".join(map(str, path)))):
                    try:
                        s.one(kind, path, value)
                    except Exception as e:                   # (KONTOR_SETTINGS_LOG: each finding at once, also of a run cut short)
                        if os.environ.get("KONTOR_SETTINGS_LOG"):
                            with open(os.environ["KONTOR_SETTINGS_LOG"], "a", encoding="utf-8") as f:
                                f.write("%s | %s\n" % (w.label, str(e).replace("\n", " ")[:400]))
                        raise
                    finally:
                        s.reset()
        finally:
            s.close()


if __name__ == "__main__":
    unittest.main()
