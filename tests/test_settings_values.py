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
import base64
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
import categorize                     # noqa: E402
import realestate                     # noqa: E402
import service                        # noqa: E402
import vat                            # noqa: E402
from service import App               # noqa: E402
from test_data_worlds import PASSWORD, Running, at_night, finite, get_requests  # noqa: E402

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
# the model a question to Claude goes to: ids of Anthropic's (kept as named), and what is none (the one from the factory holds)
CLAUDE_IDS = ("claude-opus-5-6", "claude-opus-5-5", "claude-nova-7", "claude-haiku-4-5-20251001", "claude", "claude-", "claude--5", "claude-opus-5-6\n", "Claude-Opus-5-6",
              "claude-opus-5-6\", \"max_tokens\": 9", "claude-" + "x" * 13, "claude" + "-a" * 6, "gpt-6", "claude-ömega-1", "claude-१")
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
    handed = {"_update_plan": service._plan_update, "set": A.Assistant._changed}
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
        out += [("/api/assistant/settings", ("claude",), {"model": v}) for v in CLAUDE_IDS]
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
            if path == ("claude",) and isinstance(value, dict) and "model" in value:       # (kept as named where it is an id of Anthropic's)
                named = re.fullmatch("claude(-[a-z0-9]{1,12}){1,5}", value["model"], re.ASCII)
                self.t.assertEqual((code, app.assistant.settings()["claude"]["model"]), (200, value["model"] if named else "claude-opus-5-6"), what)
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


class Forms(Settings):
    """The pages that save something of their own -- a property with its calculations, leases, register and service charges, the
    receipts, the access, a password, a backup read back: a valid request each, and every value in it at every depth. Refused:
    nothing Kontor holds has changed. Taken: a backup made now is read back whole, the report builds, the property's pages and
    the receipts answer, a new start reads what was saved (after). Then all is as before."""
    FILES = ("config.json", "plan.json", "receipts.json", "letters.json", "categories.json", service.MM_HISTORY_FILE)
    KEPT = ("history", "snapshots", "depot_days")           # ... and of state.json what a backup brings
    GET = ("/api/properties/depreciation?id=%s", "/api/properties/charges?id=%s", "/api/properties/invoices?id=%s", "/api/properties/documents?id=%s",
           "/api/receipts?files=1", "/api/transactions?limit=50")

    def __init__(self, t, world):
        super().__init__(t, world)
        run, app, year = self.run, self.run.app, world.today.year
        ok = lambda path, body: self._ok(path, body)
        im = next(x for x in app.config["real_estate"] if x.get("calcs"))
        self.im = pid = im["id"]
        lease = {"tenant": "Mieter A GmbH", "address": "Musterweg 1\n12345 Musterstadt", "contract": "MV 1", "units": [{"name": "EG", "kind": "commercial", "area_sqm": 120.5}],
                 "start": "%d-01" % (year - 2), "end": "", "vat": "taxable", "vat_rate": 19, "due_day": 3, "due_workday": True, "in_advance": True, "deposit": 3000,
                 "rents": [{"from": "%d-01" % (year - 2), "net": 1500, "utilities": 200, "heating": 80, "other": 10, "reason": "start", "note": ""},
                           {"from": "%d-01" % year, "net": 1600, "utilities": 200, "heating": 80, "other": 10, "reason": "index", "index_month": "%d-11" % (year - 1), "index_value": 121.5}],
                 "payers": [{"iban": "DE02 1001 0010 0006 8201 01", "name": "Mieter A"}],
                 "adjust": {"kind": "index", "index": {"base_month": "%d-01" % (year - 2), "base_value": 118.0, "effective": "notice_second", "threshold_percent": 5}}}
        cfg = copy.deepcopy(app.config)
        next(a for a in cfg["areas"] if a["id"] == im["area"])["letterhead"] = {"name": "Muster GbR", "street": "Musterweg 1", "zip": "12345", "city": "Musterstadt",
                                                                               "tax_number": "123/456/78901", "prefix": "MV"}
        app.save_config(cfg)
        had = {x["id"] for x in im.get("leases") or []}          # (the world's own property may be let already)
        lid = next(x["id"] for x in ok("/api/properties", {"action": "lease_save", "id": pid, "lease": lease, "wait": True})["property"]["leases"] if x["id"] not in had)
        lease = dict(lease, id=lid)
        ok("/api/properties", {"action": "charges_item", "id": pid, "period": "%d-01" % (year - 1), "item": {"name": "Grundsteuer", "amount": 600, "rate": 0, "kind": "1", "key": "area"}})
        ok("/api/properties", {"action": "afa_item", "id": pid, "item": {"name": "K\u00fcche", "kind": "inventory", "amount": 5000, "month": "%d-03" % (year - 1), "life": 10}, "wait": True})
        ok("/api/properties/invoice", {"id": pid, "lease_id": lid, "month": "%d-01" % year, "reason": ""})
        txs = [x["id"] for x in run.call("/api/transactions?limit=5000")[1]["transactions"][:3]]
        pdf = base64.b64encode(b"%PDF-1.4 Beleg").decode()
        rec = ok("/api/receipts/upload", {"tx_id": txs[0], "file_name": "Rechnung.pdf", "content": pdf, "create_folder": True})["entry"]
        main = next(k for k, a in (app.dataset().get("areas") or {}).items() if (a.get("plan_months") or []))
        rows = next(x for x in app.dataset()["areas"][main]["cashflow"]["sections"] if x["rows"])
        ok("/api/plan", {"area": main, "row": "%s/%s" % (rows["name"], rows["rows"][0]["row"]), "month": app.dataset()["areas"][main]["plan_months"][0], "value": 100})
        ok("/api/plan", {"area": main, "event": {"text": "Dach", "month": "%d-06" % (year + 1), "amount": -5000, "kind": "expense"}})
        inputs = realestate.normalize(im["calcs"][0]["inputs"])
        inputs["loans"][0].update(initial_repayment_percent=2, followup_rate_percent=4, followup_repayment_percent=2, special_repayments=[{"date": "%d-06" % (year + 1), "amount": 1000}],
                                  special_repayment_max_pa=5000, special_repayment_month=100, special_repayment_from="%d-01" % (year + 1), repayment_free_until="", begin="", maturity="", account="")
        inputs["costs"]["items"] = [{"name": "Versicherung", "amount_pa": 500, "note": "Angebot vom Mai"}]
        inputs["notes"] = {"purchase_price": "Exposé"}
        inputs.update(area_sqm=500, units=4, sale={"year": year + 10, "costs_percent": 3, "price_factor": 18, "prepayment_penalty": 1000, "tax_rule": "private"}, remaining_life_years=None)
        ok("/api/properties", {"action": "calc_save", "id": pid, "calc": {"id": "k1", "name": "Basis", "inputs": inputs, "active": True}, "wait": True})
        reg = run.call("/api/properties/depreciation?id=" + pid)[1]["register"]
        book = next((b for b in reg["bookings"] if b["amount"]), {"id": 1, "amount": -10.0})
        st = run.call("/api/properties/charges?id=%s&period=%d-01" % (pid, year - 1))[1]["charges"]
        P = "/api/properties"
        prop = lambda act, **kw: (act, P, dict({"action": act, "id": pid, "wait": True}, **kw))
        code, enc = run.call("/api/backup", {"password": "sicherung-123"})
        t.assertEqual(code, 200, enc)
        self.backup = service.backup_decrypt(enc, "sicherung-123")
        self.forms = [
            ("calculate", P + "/calculate", {"id": pid, "inputs": inputs, "sensitivity": True, "without_months": True}),
            prop("calc_save", calc={"id": "k1", "name": "Basis", "inputs": inputs, "active": True}), prop("calc_activate", calc_id="k1"), prop("calc_delete", calc_id="k1"),
            prop("update", name="Haus", area=im["area"], category=im["category"], notes="Notiz", address="Musterweg 2", property_account=im["property_account"], loan_accounts={"Darlehen": ""},
                 in_planning=True, accounts=[], loans=[], categories=[im["category"]], worth_factor=22.5, worth_skipped=year - 1),
            ("create", P, {"action": "create", "name": "Neu", "area": im["area"], "category": "", "property_account": "", "notes": "", "wait": True}),
            prop("lease_save", lease=lease), prop("lease_apply", lease_id=lid, what="index"), prop("lease_delete", lease_id=lid),
            prop("afa_settings", settings={"completed": 1990, "share": 70, "rate": 2, "life": 40, "from": "%d-01" % (year - 1), "sold": "", "housing": True, "degressive": True,
                                           "construction_start": "2024-01", "linear_from": year + 5}),
            prop("afa_tx", tx_id=book["id"], override={"parts": [{"kind": "repair", "amount": book["amount"]}], "net": abs(book["amount"]), "years": 3, "life": 10, "near": True, "ok": True}),
            prop("afa_near", ids=[book["id"]]), prop("afa_item", item={"name": "Herd", "kind": "inventory", "amount": 900, "month": "%d-04" % (year - 1), "life": 8, "net": 800}),
            prop("afa_item_remove", item_id="h1"),
            prop("charges_settings", start=1, area=500, units=4),
            prop("charges_cat", path=(next((x["path"] for x in st["items"] if x.get("path")), "Vermietung / Grundsteuer")),
                 setting={"kind": "6", "key": "consumption", "fixed": 40, "unit": "kWh", "s35a": "craft", "labour": 50}),
            prop("charges_period", period="%d-01" % (year - 1), persons={lid: 2}, prepaid={lid: 1200}, persons_total=8, values={"h1": {lid: 100, "total": 500}}),
            prop("charges_item", period="%d-01" % (year - 1), item={"id": "h1", "name": "Grundsteuer", "amount": 700, "rate": 19, "kind": "13", "key": "units", "fixed": 0, "unit": "", "s35a": "service", "labour": 0}),
            prop("charges_item_remove", period="%d-01" % (year - 1), item_id="h1"), prop("charges_skip", period="%d-01" % (year - 1), tx_id=book["id"], skip=True),
            prop("charges_done", period="%d-01" % (year - 1), lease_id=lid, done=True),
            prop("charges_advance", period="%d-01" % (year - 1), lease_id=lid, month="%d-02" % (year + 1), utilities=210, heating=90),
            ("invoice", P + "/invoice", {"id": pid, "lease_id": lid, "month": "%d-03" % year, "reason": "Neue Miete"}),
            ("letter", P + "/charges/letter", {"id": pid, "lease_id": lid, "period": "%d-01" % (year - 1)}),
            ("index letter", P + "/index_letter", {"id": pid, "lease_id": lid, "month": "%d-03" % year, "by_hand": True}),
            ("investment", "/api/investments", {"action": "create", "name": "Anlage", "kind": "fund", "area": im["area"], "accounts": [], "loans": [], "categories": ["Vermietung"], "wait": True}),
            ("upload", "/api/receipts/upload", {"tx_id": txs[1], "file_name": "Quittung.pdf", "content": pdf, "note": "Notiz"}),
            ("upload several", "/api/receipts/upload", {"tx_ids": txs[:2], "file_name": "Quittung.pdf", "content": pdf, "note": "Notiz"}),
            ("link", "/api/receipts/link", {"tx_id": txs[2], "path": rec["path"], "note": "", "external": False}),
            ("receipt", "/api/receipts/update", {"id": rec["id"], "note": "Notiz", "name": "Handwerker", "date": "%d-01-05" % year, "amount": -12.5, "kind": "invoice", "invoice_date": "%d-01-04" % year, "tx_id": txs[0]}),
            ("receipts", "/api/receipts/update", {"items": [{"id": rec["id"], "kind": "document", "invoice_date": "%d-01-04" % year, "was": ""}]}),
            ("receipt off", "/api/receipts/remove", {"id": rec["id"], "delete_file": False}),
            ("export", "/api/receipts/export", {"year": str(year), "entity": im["area"], "tx_ids": txs[:1]}),
            ("package", "/api/receipts/tax-package", {"year": str(year), "entity": im["area"], "groups": [], "receipts": [rec["id"]], "documents": []}),
            ("access", "/api/remote", {"action": "settings", "offline_copy": True, "passkey_only": False}),
            ("device link", "/api/devices/pair", {"action": "new", "changes": True}), ("device rights", "/api/devices/set", {"id": "d0", "changes": True}),
            ("device off", "/api/devices/remove", {"id": "d0"}),
            ("password", "/api/password", {"old": PASSWORD, "new": PASSWORD}),
            ("Time Machine", "/api/timemachine-exclusion", {"exclude": False}),
            ("backup", "/api/backup", {"password": "sicherung-123"}),
            ("restore", "/api/backup/restore", {"backup": self.backup, "password": "", "with_receipts": True, "wait": True}),
        ]
        self.kept = {n: app.store.read_raw(n) for n in self.FILES}
        st = app.store.load("state.json", {})
        self.kept_state = {k: copy.deepcopy(st[k]) for k in self.KEPT if k in st}
        self.base = copy.deepcopy(app.config)
        self.kinds = kinds(self.own())

    def _ok(self, path, body):
        code, r = self.run.call(path, body)
        self.t.assertEqual(code, 200, "%s %s: %s" % (path, str(body)[:200], r))
        return r

    def held(self):
        app = self.run.app
        st = app.store.load("state.json", {}) or {}
        return json.dumps([app.config] + [app.store.load(n, None) for n in self.FILES] + [st.get(k) for k in self.KEPT], sort_keys=True, default=str)

    def own(self):
        """What the forms save, the settings' own values aside (EveryValue)."""
        app = self.run.app
        return [app.config.get("real_estate"), app.config.get("investments")] + [app.store.load(n, None) for n in ("receipts.json", "letters.json")]

    def all_cases(self):
        """(form, where, value): every key of every request -- in tables whose keys are data (accounts, months, ids) the first two."""
        out = []
        for name, path, body in self.forms:
            for p in few_paths(body):
                if p[0] == "wait" or (name == "restore" and p[:2] == ("backup", "config") and len(p) > 3):      # (the settings' own values: EveryValue)
                    continue
                out += [(name, p, v) for v in VALUES + [MISSING]]
        return out

    def one(self, kind, path, value, *more):
        """One form with this value there (more: further places and values in the same request, where the first left room)."""
        run, app = self.run, self.run.app
        _, url, body = next(f for f in self.forms if f[0] == kind)
        body, said = copy.deepcopy(body), []
        for p, v in ((path, value),) + more:
            if put(body, p, v if v is MISSING else copy.deepcopy(v)):          # (its own: the same value put into itself by the next place went round in a circle)
                said.append("%s = %s" % ("/".join(map(str, p)), json.dumps(v, default=lambda o: "<missing>")[:80]))
        what = "%s: %s" % (kind, ", ".join(said))
        self.t.assertTrue(said, (kind, path))
        was = self.held()
        if kind == "password":                                                       # (five wrong ones shut Kontor for five minutes, whatever the next says: test_auth)
            app.sessions.clear_fails("127.0.0.1")
        code, r = run.call(url, body)
        self.t.assertIn(code, ANSWERS + (401, 403), "%s: %s" % (what, r))           # (401, 403: a wrong password)
        finite(r, what)
        if kind == "password" and code == 200:                                       # (as it was: the next case signs in with it)
            self._ok("/api/password", {"old": str(json.loads(json.dumps(body["new"]))), "new": PASSWORD})          # (as it came over: a key 0 is "0" there)
        now = self.held()
        if code != 200:
            self.t.assertTrue(r.get("error"), "%s: refused without a word: %s" % (what, r))
            self.t.assertEqual(now, was, "%s: refused (%s), changed all the same" % (what, r.get("error")))
            return
        if now == was:                               # (nothing saved: what it answered is all there is)
            return
        if kind != "restore":
            for p, got in kinds(self.own()).items():
                want = self.kinds.get(p, {None})
                self.t.assertTrue(None in got | want or got & want, "%s: keeps %s where %s belongs, at %s" % (what, sorted(got), sorted(want), "/".join(map(str, p))))
        self.good_backup(what)
        self.after(what)
        there = any(str(x.get("id")) == self.im for x in app.config.get("real_estate") or [])            # (a backup without it: not found)
        for p in self.GET:
            code, r = run.call(p % self.im if "%s" in p else p)
            self.t.assertEqual(code, 200 if there or "%s" not in p else 404, "%s: %s: %s" % (what, p, r))
            finite(r, "%s: %s" % (what, p))

    def good_backup(self, what):
        """A backup made now holds everything in the form it is read back in, and its settings come back as they are."""
        app = self.run.app
        st = app.store.load("state.json", {}) or {}
        sich = json.loads(json.dumps({"config": app.config, "plan": app.plan_all(), "categories": app.store.load("categories.json", {}) or {}, "history": st.get("history") or {},
                                      "snapshots": st.get("snapshots") or {}, "depot_days": st.get("depot_days") or {}, "receipts": app.store.load("receipts.json", {}) or {},
                                      "letters": app.store.load("letters.json", {}) or {}}))
        try:
            service.backup_parts(sich)
        except ValueError as e:
            raise AssertionError("%s: saved, and a backup made now is not read back: %s" % (what, e))
        back = service.merged_config(service.restored_config(app.config, sich["config"]))
        self.t.assertEqual(json.dumps(back.get("real_estate"), sort_keys=True), json.dumps(app.config.get("real_estate"), sort_keys=True), "%s: the property comes back from a backup otherwise" % what)

    def reset(self):
        """As before the first case: the settings, the files, what a backup brings into state.json."""
        app = self.run.app
        if app.config != self.base:
            app.save_config(copy.deepcopy(self.base))
        for n, raw in self.kept.items():
            if n != "config.json" and app.store.read_raw(n) != raw:
                app.store.put_raw(n, raw)

        def back(st):
            for k in self.KEPT:
                st.pop(k, None)
            st.update(copy.deepcopy(self.kept_state))
        st = app.store.load("state.json", {}) or {}
        if {k: st[k] for k in self.KEPT if k in st} != self.kept_state:
            app.store.update("state.json", back, {})


def kinds(x, path=()):
    """What stands where, by its kind (text, number, yes/no, list, group) -- the entries of a list together. A text that is
    empty or reads as a number may stand where a number belongs (realestate._is_num: read as one)."""
    kind = {bool: "yes/no", int: "number", float: "number", str: "text", list: "list", dict: "group"}.get(type(x))
    out = {path: {"text", "number"} if kind == "text" and realestate._is_num(x) else {kind}}
    for k, v in x.items() if isinstance(x, dict) else (("#", v) for v in x) if isinstance(x, list) else ():
        out.update(kinds(v, path + (k,)))
    return out


def few_paths(x, path=()):
    """paths_of -- of a table whose keys are data (more than 24, or ids, accounts, months) only the first two."""
    out = [path] if path else []
    if isinstance(x, dict):
        keys = list(x)
        if len(keys) > 24 or any(SPECIFIC.search(str(k)) or re.fullmatch(r"\d{4}-\d\d(-\d\d)?|-?\d+", str(k)) for k in keys):
            keys = keys[:2]
        for k in keys:
            out += few_paths(x[k], path + (k,))
    elif isinstance(x, list):
        for i, v in enumerate(x[:1]):
            out += few_paths(v, path + (i,))
    return out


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
                ("tax.vat_forms", lambda c: c["tax"].__setitem__("vat_forms", {"2031": {k: 13 + i for i, k in enumerate(vat.KZ)}, "2032": {"81": 13}, "2033": 7, "2026": {k: 1 for k in vat.KZ}, "x": {}}),
                 lambda c: c["tax"]["vat_forms"] == {"2031": {k: 13 + i for i, k in enumerate(vat.KZ)}}),
                ("tax.trade", lambda c: c["tax"].__setitem__("trade", {"A": 3, "B": {"2025": {"profit": "6"}}, "C": {"2025": {"profit": -7, "multiplier": -1, "base": 5}, "x": {}}}),
                 lambda c: c["tax"]["trade"] == {"C": {"2025": {"profit": -7.0, "base": 5.0}}}),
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
                           ("/api/categories/positions", {"confirmed": True, "shown": "x"}), ("/api/categories/positions", {"confirmed": True, "shown": [5]}),
                           ("/api/categories/positions", {"confirmed": True, "shown": {"x": 1}}),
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
        s = Settings(self, D.World("voll"))                  # (every run: the ids of Claude's models -- the rest is a sample by day)
        try:
            for v in ("claude-opus-5-5", "claude-nova-7", "claude-opus-5-6\n", "gpt-6"):
                s.one("/api/assistant/settings", ("claude",), {"model": v})
        finally:
            s.close()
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


class EveryForm(unittest.TestCase):
    def test_each_value_the_pages_save(self):
        """At night: every value at every place of every request that saves something of its own (Forms), shared among the
        night's jobs (KONTOR_SETTINGS_SHARD "i/n"), then two or three values at once in one request, drawn anew until the time
        is up. Every run: a sample (KONTOR_SETTINGS_SAMPLE, default 30)."""
        night = at_night()
        until = time.monotonic() + 60 * float(os.environ.get("KONTOR_FUZZ_MINUTES") or 0)         # (counted from the start of the test)
        with NothingOut():
            s = Forms(self, D.World("voll"))
            try:
                cases = s.all_cases()
                if night:
                    i, n = (int(x) for x in (os.environ.get("KONTOR_SETTINGS_SHARD") or "1/1").split("/"))
                    few = [c for c in cases if int(hashlib.sha256(repr((c[0], c[1], json.dumps(c[2], default=str))).encode()).hexdigest(), 16) % n == i - 1]
                else:
                    few = random.Random("forms").sample(cases, int(os.environ.get("KONTOR_SETTINGS_SAMPLE") or 30))
                for c in few:
                    self.case(s, c)
                for seed in F.fuzz_seeds("Was die Seiten speichern", fixed_env="KONTOR_SETTINGS_SEEDS", fixed_default=0 if night else 5, found=[]):
                    if night and time.monotonic() > until:
                        break
                    rnd = random.Random("forms %s" % seed)
                    kind = rnd.choice(sorted({c[0] for c in cases}))
                    mine = [c for c in cases if c[0] == kind]
                    drawn = rnd.sample(mine, min(len(mine), rnd.choice((2, 2, 3))))
                    with F.case(seed):
                        self.case(s, drawn[0] + tuple(c[1:] for c in drawn[1:]), seed=seed)
            finally:
                s.close()

    def case(self, s, c, **say):
        with self.subTest(form="%s %s" % (c[0], "/".join(map(str, c[1]))), **say):
            try:
                s.one(*c)
            except Exception as e:
                if os.environ.get("KONTOR_SETTINGS_LOG"):
                    with open(os.environ["KONTOR_SETTINGS_LOG"], "a", encoding="utf-8") as f:
                        f.write("%s | %s\n" % (c[0], str(e).replace("\n", " ")[:400]))
                raise
            finally:
                s.reset()


class FoundInForms(unittest.TestCase):
    """What EveryForm found, as fixed cases. A service error (500): a group or a list of a property's calculation as a text, a
    calculation, an asset, a lease or the chosen bookings as a number or a text. Taken and kept, though of no kind the pages know:
    a loan's, partner's or cost item's name as a list, "deductible" and the tax refund as a text, a VAT rate and a loan's
    settlement as false. "deductible": null counted as
    no, where the page shows yes. A backup whose learned patterns are null was taken, and the next
    report that did not learn them anew had an error for each area."""

    def test_forms_of_the_wrong_kind(self):
        with NothingOut():
            s = Forms(self, D.World("voll"))
            try:
                bad = [("calculate", ("inputs",), "x"), ("calculate", ("inputs", "loans"), "x"), ("calculate", ("inputs", "loans"), [1]), ("calculate", ("inputs", "costs"), 5),
                       ("calculate", ("inputs", "rent"), [1]), ("calculate", ("inputs", "rent", "index"), 3), ("calculate", ("inputs", "costs", "items"), {"a": 1}), ("calculate", ("inputs", "sale"), "2030"),
                       ("calc_save", ("calc",), 5), ("calc_save", ("calc", "inputs"), "x"), ("calc_save", ("calc", "inputs", "loans"), "x"), ("calc_save", ("calc", "name"), 5),
                       ("calc_save", ("calc", "inputs", "loans", 0, "name"), ["a"]), ("calc_save", ("calc", "inputs", "loans", 0, "deductible"), ""), ("calc_save", ("calc", "inputs", "loans", 0, "special_repayments"), "x"),
                       ("calc_save", ("calc", "inputs", "costs", "items", 0, "name"), {"a": 1}), ("calc_save", ("calc", "inputs", "partners"), [{"name": ["a"], "share_percent": 100}]),
                       ("calc_save", ("calc", "inputs", "tax_refund_in_cashflow"), "ja"),
                       ("calc_save", ("calc", "inputs", "loans", 0, "settlement"), False), ("charges_item", ("item", "rate"), False),
                       ("afa_item", ("item",), 1), ("afa_item", ("item",), "x"), ("lease_save", ("lease",), "0"), ("lease_save", ("lease",), [1]), ("afa_near", ("ids",), 5)]
                for kind, path, value in bad:
                    with self.subTest(form=kind, path=path, value=value):
                        _, url, body = next(f for f in s.forms if f[0] == kind)
                        body = copy.deepcopy(body)
                        self.assertTrue(put(body, path, value))
                        was = s.held()
                        code, r = s.run.call(url, body)
                        self.assertEqual((code, bool(r.get("error"))), (400, True), r)
                        self.assertEqual(s.held(), was)
                # nothing said about the interest or the refund: yes, as the page shows it
                _, url, body = next(f for f in s.forms if f[0] == "calculate")
                body = copy.deepcopy(body)
                body["inputs"]["loans"][0]["deductible"] = True; body["inputs"]["tax_refund_in_cashflow"] = True
                figures = lambda: {k: v for k, v in s._ok(url, body).items() if k != "inputs"}
                yes = figures()
                body["inputs"]["loans"][0]["deductible"] = None; body["inputs"]["tax_refund_in_cashflow"] = None
                self.assertEqual(figures(), yes)
                body["inputs"]["loans"][0]["deductible"] = False
                self.assertNotEqual(figures(), yes)
                for path in (("backup", "categories", "rules"), ("backup", "categories", "assignment"), ("backup", "categories", "learned_at")):
                    with self.subTest(path=path):
                        s.one("restore", path, None)
                        s.reset()
                store = s.run.app.store
                store.save("categories.json", dict(store.load("categories.json", {}), rules=None, assignment=None, conflicts=None, learned_at="2026-01-01 00:00"))
                kat = categorize.load(store)
                self.assertEqual((kat["rules"], kat["assignment"], kat["conflicts"]), ([], {}, {}))
                self.assertEqual(len(categorize._rule_index(kat)), 3)
            finally:
                s.close()


if __name__ == "__main__":
    unittest.main()
