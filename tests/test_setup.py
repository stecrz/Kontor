"""The setup (#setup): how far each step is -- one place says it (App.setup_steps) and the page, "Einrichtung prüfen" and the
way through the pages show the same -- and the whole way from an empty installation to its end at the Mac, by the bar every
page of it has. Random ways of random worlds: test_random_ways (a job of the night). (Random edits of areas, accounts and
rules, the steps recounted after each: test_sequences.check_setup.)"""
import copy
import os
import random
import shutil
import sys
import tempfile
import threading
import time
import unittest
from datetime import date
from http.server import ThreadingHTTPServer

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
__import__("program")  # the program's parts on the path (src/<area>/), also when run alone
import fixtures as F                                                                               # noqa: E402
import core                                                                                        # noqa: E402
import data_worlds as D                                                                            # noqa: E402
import mm_categories                                                                               # noqa: E402
import service                                                                                     # noqa: E402
from mm_bridge import MoneyMoneyNotRunning, as_read                                                         # noqa: E402
from service import App, make_handler                                                              # noqa: E402
from test_e2e import MockBridge, config_for_test, new_store, patch_today, reset_mock, until, wait_shell          # noqa: E402

NEEDED = ["connect", "areas", "accounts", "categories"]
OPTIONAL = ["webapp", "history", "rules", "properties", "tax", "receipts", "iphone", "assistant"]
PASSWORD = "sehr-geheimes-passwort"
DRAWN = "NAV.at === location.hash && !ROUTE_LIVE"                    # the page of this address stands (set at once, its hashchange comes a moment later)
FOUND = []                                  # ways a night found -- once fixed, their number goes here
# each step's page, and its name as the bar beside it calls it
PAGES = {"connect": ("#settings/moneymoney", "MoneyMoney"), "areas": ("#accounts/areas", "Bereiche"), "accounts": ("#accounts", "Konten"),
         "categories": ("#accounts/positions", "Cashflow-Positionen"), "webapp": ("#settings", "App und Design"), "history": ("#accounts/history", "Historische Kontostände"),
         "rules": ("#accounts/rules", "Buchungsregeln"), "properties": ("#properties", "Investitionen"), "tax": ("#accounts/tax", "Steuer"),
         "receipts": ("#settings/receipts", "Belege"), "iphone": ("#settings/access", "iPhone-Zugriff"), "assistant": ("#settings/assistant", "KI-Assistent")}
OWN = ("webapp", "assistant")               # what the page adds of its own (Kontor opened as an app, the model)
BAR = """() => { const b = document.querySelector('#setup-bar'), box = b.getBoundingClientRect(), h = document.querySelector('.topbar').getBoundingClientRect();
  return b.classList.contains('hidden') ? null : {at: b.querySelector('a').textContent, says: b.querySelector('.w').textContent, look: b.querySelector('.w').className.split(' ')[1] || '',
    back: b.querySelector('#setup-back').title, next: b.querySelector('#setup-next').title, buttons: [...b.querySelectorAll('button')].map(x => x.textContent),
    place: [Math.round(box.left), Math.round(box.width), Math.round(h.bottom - box.bottom)], wide: document.documentElement.scrollWidth - innerWidth}; }"""


def fixed_day(t):
    """The mock's day and world for this test, the real day again after it (another file of the same run asks for it)."""
    was = core.date, service.date, service.is_running

    def back():
        core.date, service.date, service.is_running = was
    t.addCleanup(back)
    reset_mock(); patch_today()


def beside(step, d):
    group = NEEDED if step in NEEDED else OPTIONAL
    i = group.index(step) + d
    return group[i] if 0 <= i < len(group) else None


def bar_agrees(t, pg, app, step):
    """The bar on a step's page: which step of how many, what is open there as the service says it, back and on -- and at the
    same place on every page. (It follows a change a moment later: asked until it does.)"""
    group = NEEDED if step in NEEDED else OPTIONAL
    name = lambda x: PAGES[x][1] if x else "Einrichtung"

    def wrong(b, s):
        if b is None:
            return "no bar"
        if b["at"] != "Schritt %d von %d%s" % (group.index(step) + 1, len(group), "" if step in NEEDED else " · optional"):
            return "at"
        if b["buttons"] != ["Zurück", "Weiter"] or b["back"] != "Zurück: %s" % name(beside(step, -1)) or ": %s" % name(beside(step, 1)) not in b["next"]:
            return "back and on"
        error = any(f["severity"] == "error" for f in s["findings"])
        if (b["look"] == "bad") != error or b["says"].startswith("Zu prüfen:") != bool(s["findings"]):
            return "what does not fit"
        if step not in OWN and not s["findings"] and (b["says"] == "eingerichtet") != s["done"]:
            return "done"
        if step in ("areas", "accounts", "categories") and not s["done"] and not s["findings"] and s["open"] and not b["says"].startswith("%d " % s["open"]):
            return "how many wait"
        return "nothing said" if not b["says"] else "too wide" if b["wide"] > 0 else ""
    t0 = time.time()
    while True:
        b, s = pg.evaluate(BAR), app.setup_steps()[step]
        why = wrong(b, s)
        if not why:
            return b["place"]
        if time.time() - t0 > 15:
            t.fail("the bar at %s (%s): %s -- the service: %s" % (step, why, b, s))
        pg.wait_for_timeout(100)


class Tree:
    """MoneyMoney's categories as you change them there: each by its id -- made, renamed, moved, deleted, made anew at its place."""

    def __init__(self, cats=()):
        self.cats = [dict(c) for c in cats]                       # {uuid, name, in (the folder's uuid or None), group}
        self.made = len(self.cats)

    def rows(self, at=None, depth=0):
        """As MoneyMoney lists them: folder by folder, by their depth."""
        out = []
        for c in self.cats:
            if c["in"] == at:
                out.append({"uuid": c["uuid"], "name": as_read(c["name"]), "indentation": depth, "group": c["group"]})
                out += self.rows(c["uuid"], depth + 1)
        return out

    def read(self):
        return mm_categories.with_paths(self.rows())

    def paths(self):
        return {c["uuid"]: core.norm_cat(c["path"]) for c in self.read()}

    def below(self, u):
        return [u] + [x for c in self.cats if c["in"] == u for x in self.below(c["uuid"])]

    def add(self, name, at=None, group=False):
        self.made += 1
        self.cats.append({"uuid": "id-%d" % self.made, "name": name, "in": at, "group": group})
        return self.cats[-1]["uuid"]

    def of(self, u):
        return next(c for c in self.cats if c["uuid"] == u)

    def drop(self, u):
        gone = set(self.below(u))
        self.cats = [c for c in self.cats if c["uuid"] not in gone]

    def edit(self, rnd):
        """One change of yours in MoneyMoney."""
        leaves, folders = [c["uuid"] for c in self.cats if not c["group"]], [c["uuid"] for c in self.cats if c["group"]]
        what = rnd.choice(["leaf", "leaf", "folder", "rename", "rename", "move", "move", "delete", "anew", "swap"])
        at = rnd.choice(folders + [None])
        if what in ("leaf", "folder") or not leaves:
            self.add(rnd.choice(["Neu", "Miete", "Strom %d" % self.made, "Gehalt", "Haus / Hof", "Ä ö"]) + rnd.choice(["", " %d" % self.made]), at, what == "folder")
        elif what == "rename":
            self.of(rnd.choice(leaves + folders))["name"] = rnd.choice(["Anders %d" % rnd.randint(0, 9), "Miete", "Gehalt"])
        elif what == "move":
            u = rnd.choice(leaves + folders)
            if at not in self.below(u):
                self.of(u)["in"] = at
        elif what == "delete":
            self.drop(rnd.choice(leaves + folders))
        elif what == "anew":                                          # deleted and made again, by the same name at the same place
            c = self.of(rnd.choice(leaves)); self.drop(c["uuid"]); self.add(c["name"], c["in"])
        elif len(leaves) > 1:                                         # two exchange their names
            a, b = (self.of(u) for u in rnd.sample(leaves, 2)); a["name"], b["name"] = b["name"], a["name"]
        return what


def ways_to(cats):
    """The path of each of a world's categories (name, depth, folder, more), as MoneyMoney writes it."""
    out, path = [], []
    for name, indent, *_ in cats:
        path = path[:indent] + [name]; out.append("\\".join(path))
    return out


def confirm_accounts(app, but=()):
    """Every account confirmed as the page Konten saves it."""
    cfg = copy.deepcopy(app.config)
    zu = cfg.setdefault("balance", {}).setdefault("accounts_mapping", {})
    for a in app.ledger.accounts.values():
        if not a.group and a.uuid not in but:
            zu["%s | %s" % (a.uuid, a.name)] = {"confirmed": True}
    app.save_config(cfg)


class Steps(unittest.TestCase):
    """App.setup_steps: what counts as done, what waits, what no longer fits."""

    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="kontor-setup-"); self.addCleanup(shutil.rmtree, self.dir, True)
        fixed_day(self)

    def app(self, cfg=None, read=True):
        store = new_store(self.dir)
        store.save("config.json", cfg if cfg is not None else {"updates": {"check_mode": "aus"}})
        app = App(store, self.dir, bridge_factory=MockBridge)
        if read:
            app.refresh_ledger()
        return app

    def save(self, app, change):
        cfg = copy.deepcopy(app.config); change(cfg)
        app.save_config(cfg)
        return app.setup_steps()

    def done(self, steps):
        return [k for k, s in steps.items() if s["done"]]

    def test_nothing_read_yet(self):
        steps = self.app(read=False).setup_steps()
        self.assertEqual(sorted(steps), sorted(NEEDED + OPTIONAL))
        self.assertEqual(self.done(steps), [])
        self.assertTrue(all(s["open"] == 0 and s["findings"] == [] for s in steps.values()), steps)

    def test_step_by_step(self):
        app = self.app(); steps = app.setup_steps()
        accounts = sum(1 for a in app.ledger.accounts.values() if not a.group)
        self.assertEqual(self.done(steps), ["connect"])
        self.assertEqual((steps["areas"]["open"], steps["accounts"]["open"]), (3, accounts))          # proposed: one per group on top
        cfg = config_for_test(os.path.join(self.dir, "Belege"))
        steps = self.save(app, lambda c: c.update(areas=cfg["areas"]))
        self.assertEqual((self.done(steps), steps["areas"]["open"]), (["connect", "areas"], 0))
        last = F.uid("priv.giro") if F.uid("priv.giro") in app.ledger.accounts else next(a.uuid for a in app.ledger.accounts.values() if not a.group)
        confirm_accounts(app, but=(last,))
        self.assertEqual((app.setup_steps()["accounts"]["done"], app.setup_steps()["accounts"]["open"]), (False, 1))
        confirm_accounts(app)
        steps = app.setup_steps()
        self.assertEqual(self.done(steps), ["connect", "areas", "accounts"])
        # the positions: proposed is not taken over -- confirmed, or one of your own
        self.assertIn("categories", self.done(self.save(app, lambda c: c.setdefault("cashflow", {}).update(positions_confirmed=True))))
        self.assertNotIn("categories", self.done(self.save(app, lambda c: c["cashflow"].update(positions_confirmed=False, positions={}))))
        self.assertIn("categories", self.done(self.save(app, lambda c: c["cashflow"].update(positions={"Wohnen\\Miete": "housing"}))))
        self.assertEqual([k for k in self.done(app.setup_steps()) if k in OPTIONAL], [])                                # none counted by itself
        self.assertIn("rules", self.done(self.save(app, lambda c: c.update(loans=cfg["loans"]))))
        self.assertIn("tax", self.done(self.save(app, lambda c: c.update(tax=cfg["tax"]))))
        self.assertIn("iphone", self.done(self.save(app, lambda c: c["ui"].update(bind="tailscale"))))
        self.assertIn("receipts", self.done(self.save(app, lambda c: c["receipts"].update(folder_confirmed=True))))
        self.assertIn("webapp", self.done(self.save(app, lambda c: c["ui"].update(webapp=True))))
        self.assertFalse(app.setup_steps()["assistant"]["done"])                                                       # (the page knows the model)

    def test_an_account_new_in_moneymoney(self):
        app = self.app(config_for_test(os.path.join(self.dir, "Belege"))); confirm_accounts(app)
        self.assertTrue(app.setup_steps()["accounts"]["done"])
        MockBridge.state["accounts"].append(F.acc("neu", "Tagesgeld Neu", 0))
        app.refresh_ledger()
        s = app.setup_steps()["accounts"]
        self.assertEqual((s["done"], s["open"]), (False, 1))

    def taken(self):
        """An app whose cash flow positions were taken over, with a small tree of its own: (app, tree, look -- MoneyMoney read again,
        what waits then --, the folder "Wohnen", "Miete" in it)."""
        app = self.app(config_for_test(os.path.join(self.dir, "Belege"))); confirm_accounts(app)
        tree = Tree(); house = tree.add("Wohnen", group=True); rent = tree.add("Miete", house); tree.add("Gehalt")
        app.take_categories(tree.read())
        self.save(app, lambda c: c["cashflow"].update(positions_confirmed=True)); app.see_categories(None)

        def look():
            app.take_categories(tree.read())
            step, new = app.setup_steps()["categories"], [c["path"] for c in app.categories_new()]
            self.assertEqual((step["open"], step["done"], app.status(True)["categories_new"]), (len(new), not new, len(new)))
            return new
        self.assertEqual(look(), [])
        return app, tree, look, house, rent

    def test_a_category_new_in_moneymoney(self):
        """Only what is new waits, by its id: a category renamed, moved, or whose folder was -- the one you know; a new folder holds
        no transactions of its own: what is new in it waits."""
        app, tree, look, house, rent = self.taken()
        tree.of(rent)["name"] = "Kaltmiete"; self.assertEqual(look(), [])
        tree.of(rent)["in"] = None; self.assertEqual(look(), [])
        tree.of(house)["name"] = "Haus"; self.assertEqual(look(), [])
        other = tree.add("Freizeit", group=True); self.assertEqual(look(), [])
        tree.of(rent)["in"] = other; self.assertEqual(look(), [])
        power = tree.add("Strom", house); self.assertEqual(look(), ["Haus / Strom"])
        # named the same as one you know, at the place it left: another one, all the same
        tree.of(rent)["in"] = house; tree.add("Kaltmiete", other); self.assertEqual(look(), ["Haus / Strom", "Freizeit / Kaltmiete"])
        # still waiting under another name, at another place; gone: nothing to look at
        tree.of(power)["name"] = "Energie"; tree.of(power)["in"] = None; self.assertEqual(sorted(look()), ["Energie", "Freizeit / Kaltmiete"])
        tree.drop(power); self.assertEqual(look(), ["Freizeit / Kaltmiete"])
        app.see_categories(None); self.assertEqual(look(), [])
        # deleted and made again at its place (MoneyMoney's categories imported anew): what you set there holds for it -- not new
        for u in list(tree.paths()):
            c = tree.of(u); c["uuid"] = "anew-" + u
            for x in tree.cats:
                x["in"] = "anew-" + u if x["in"] == u else x["in"]
        self.assertEqual(look(), [])
        # MoneyMoney's own "no category" is none to place
        tree.cats.append({"uuid": "std", "name": "Ohne", "in": None, "group": False})
        app.take_categories([dict(c, default=c["uuid"] == "std") for c in tree.read()]); self.assertEqual(app.categories_new(), [])

    def test_what_the_page_showed_is_looked_at(self):
        """A category that came to MoneyMoney after the page was drawn stays new; not taken over, nothing is looked at."""
        app, tree, look, house, _rent = self.taken()
        a = tree.add("Strom", house); look(); tree.add("Gas", house)
        self.assertEqual(look(), ["Wohnen / Strom", "Wohnen / Gas"])
        app.see_categories([a, "gibt es nicht"]); self.assertEqual(look(), ["Wohnen / Gas"])
        self.assertNotIn("gibt es nicht", app.store.load("state.json")["categories_seen"])
        app.see_categories([]); self.assertEqual(look(), ["Wohnen / Gas"])
        app2 = App(app.store, self.dir, bridge_factory=MockBridge); app2.categories_raw = app.categories_raw          # (kept over a restart)
        self.assertEqual([c["path"] for c in app2.categories_new()], ["Wohnen / Gas"])
        # before the positions were taken over the whole step waits: no single category of it
        self.save(app, lambda c: c["cashflow"].update(positions_confirmed=False, positions={}))
        s = app.setup_steps()["categories"]; self.assertEqual((s["done"], s["open"]), (False, 0))

    def test_positions_taken_over_before_it_was_kept(self):
        """An installation from before: what was there with its first read is known, only what comes then is new. Unreadable: the same."""
        app, tree, look, house, _rent = self.taken()
        for bad in (None, "x", 5, {"a": 1}):
            app.store.update("state.json", lambda st: st.pop("categories_seen", None) if bad is None else st.update(categories_seen=bad), {})
            self.assertEqual((app.categories_new(), app.setup_steps()["categories"]["done"]), ([], True), bad)
            u = tree.add("Neu %s" % type(bad).__name__, house); self.assertEqual(look(), ["Wohnen / " + tree.of(u)["name"]], bad)
            app.see_categories(None); self.assertEqual(look(), [])

    def test_random_trees(self):
        """Any changes in MoneyMoney, several between two reads: what waits is what was made since you last took the positions over,
        by its id -- worked out here from what was done, not from the paths."""
        for seed in F.fuzz_seeds("Neue Kategorien", "KONTOR_FUZZ_SEEDS", 60, []):
            with self.subTest(seed=seed), F.case(seed):
                rnd, tree, seen, raw = random.Random("tree %d" % seed), Tree(), None, []
                for _ in range(rnd.randint(0, 12)):
                    tree.edit(rnd)
                known, waits = set(), set()
                for step in range(12):
                    was = tree.paths()
                    if step:
                        for _ in range(rnd.randint(0, 4)):
                            tree.edit(rnd)
                    now, leaves = tree.paths(), {c["uuid"] for c in tree.cats if not c["group"]}
                    cats = tree.read(); seen = core.categories_seen(seen, raw, cats); raw = cats
                    known |= set(now) if not step else {u for u in now if u not in was and now[u] in {was[k] for k in known if k in was and k not in now}}
                    waits = (leaves - known) if step else set()
                    new = core.categories_new(raw, seen)
                    self.assertEqual({c["id"] for c in new}, waits, step)
                    self.assertEqual([c["path"] for c in new], [p for u, p in now.items() if u in waits])
                    if rnd.random() < 0.3:                                # taken over: all, or what the page showed
                        shown = [u for u in now if rnd.random() < 0.7]; seen, known = seen + shown, known | set(shown)

    def test_what_no_longer_fits_is_not_done(self):
        """An error stands at the step whose page settles it and takes its tick; a warning stands there and leaves it."""
        app = self.app(config_for_test(os.path.join(self.dir, "Belege"))); confirm_accounts(app)
        self.assertEqual([k for k, s in app.setup_steps().items() if any(f["severity"] == "error" for f in s["findings"])], [])
        for step, change in (("rules", lambda c: c["loans"][0].update(loan_account="Gibt es nicht")),
                             ("areas", lambda c: c["areas"][1].update(accounts=["Gibt es nicht"])),
                             ("tax", lambda c: c["tax"].update(property_loans={"Gibt es nicht": "Parkweg"}))):
            kept = copy.deepcopy(app.config)
            s = self.save(app, change)
            errors = [f["text"] for f in s[step]["findings"] if f["severity"] == "error"]
            self.assertTrue(errors and not s[step]["done"], (step, s[step]))
            self.assertIn("Gibt es nicht", errors[0]); self.assertNotIn("'", errors[0])                # (a sentence, not Python's quotes)
            self.assertEqual([k for k in s if k != step and any(f["severity"] == "error" for f in s[k]["findings"])], [], step)
            app.save_config(kept)
        s = self.save(app, lambda c: c["balance"].update(merged=[{"id": "g1", "name": "Giro", "accounts": [F.uid("ga.kk"), F.uid("gb.kk")]}]))["accounts"]
        self.assertEqual((s["done"], [f["severity"] for f in s["findings"]]), (True, ["warning"]))

    def test_the_same_as_the_check(self):
        """Every finding of the check stands at exactly one step -- none lost, none twice, none another."""
        app = self.app(config_for_test(os.path.join(self.dir, "Belege")))
        self.save(app, lambda c: (c["loans"][0].update(loan_account="Weg 1"), c["areas"][2].update(accounts=["Weg 2"]), c["tax"].update(property_loans={"Weg 3": "X"}),
                                  c["cashflow"].update(positions={"Einnahmen\\Gehalt": "gibt es nicht"}, category_to_account={"Miete": "Weg 4"}),
                                  c.update(real_estate=[{"id": "o1", "name": "Lindenhof 1", "property_account": "Weg 5"}])))
        want = [f for f in core.check_config(app.ledger, app.categories_raw, app.config) if f["severity"] in ("error", "warning")]
        steps = app.setup_steps()
        key = lambda f: (f["severity"], f["text"])
        self.assertEqual(sorted(map(key, want)), sorted(key(f) for s in steps.values() for f in s["findings"]))
        for step, name in (("rules", "Weg 1"), ("areas", "Weg 2"), ("tax", "Weg 3"), ("categories", "Weg 4"), ("properties", "Weg 5")):
            self.assertTrue(any(name in f["text"] for f in steps[step]["findings"]), (step, steps[step]))


class Page:
    """The page Einrichtung against the service."""

    def agree(self, pg, app):
        """The page (open on #setup) against the service: each step's mark, the count, what is missing, the finish."""
        steps = app.setup_steps()
        seen = pg.evaluate("""() => ({
          rows: Object.fromEntries([...document.querySelectorAll('.srow[data-step]')].map(r => [r.dataset.step, {done: r.classList.contains('done'), next: r.classList.contains('next'),
            mark: r.querySelector('.n').getAttribute('aria-label'), bad: !!r.querySelector('.n.bad'), findings: r.querySelectorAll('.findings > :not(.hint)').length, optional: !!r.closest('#setup-optional')}])),
          said: document.querySelector('#setup-said').textContent, now: +document.querySelector('.setup-prog [role=progressbar]').getAttribute('aria-valuenow'),
          missing: [...document.querySelectorAll('#setup-missing a')].map(a => [a.textContent, a.getAttribute('href')]),
          closed: document.querySelector('#setup-done').disabled, buttons: [...document.querySelectorAll('.srow.next button')].length})""")
        self.assertEqual(sorted(seen["rows"]), sorted(NEEDED + OPTIONAL))
        done = [k for k in NEEDED if steps[k]["done"]]
        for k, r in seen["rows"].items():
            self.assertEqual(r["optional"], k in OPTIONAL, k)
            if k in OWN:
                continue
            self.assertEqual(r["done"], steps[k]["done"], (k, r, steps[k]))
            self.assertEqual(r["bad"], any(f["severity"] == "error" for f in steps[k]["findings"]), k)
            self.assertEqual(r["findings"], min(6, len(steps[k]["findings"])), k)
            self.assertEqual(r["mark"] == "eingerichtet", steps[k]["done"], (k, r))
        self.assertEqual(seen["now"], len(done))
        self.assertEqual(seen["said"], "%d von %d erledigt" % (len(done), len(NEEDED)))
        miss = [k for k in NEEDED if k not in done]
        self.assertEqual([k for k, r in seen["rows"].items() if r["next"]], miss[:1])                 # the next needed step, large
        self.assertEqual(seen["buttons"], 1)
        self.assertEqual([h for _t, h in seen["missing"]], [PAGES[k][0] for k in miss])                   # what the locked finish waits for, as links
        self.assertEqual(seen["closed"], bool(miss))
        return miss


class TheWay(Page, unittest.TestCase):
    """From the empty installation to "Einrichtung abschließen", in the browser at the Mac: at every stop the page says what
    the service and the check say, and the bar leads on."""

    def test_from_nothing_to_the_end(self):
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            self.skipTest("playwright missing")
        d = tempfile.mkdtemp(prefix="kontor-way-"); self.addCleanup(shutil.rmtree, d, True)
        store = new_store(d)
        store.save("config.json", {"updates": {"check_mode": "aus"}, "schedule": {"automatic": False}, "receipts": {"folder": os.path.join(d, "Belege")}})
        fixed_day(self)
        self.addCleanup(setattr, MockBridge, "CATS", MockBridge.CATS); self.addCleanup(setattr, MockBridge, "extra_cats", [])
        closed = [False]

        def bridge(dry_run=True, timeout=0):
            if closed[0]:
                raise MoneyMoneyNotRunning("MoneyMoney is not running (a test)")
            return MockBridge(dry_run, timeout)
        app = App(store, d, bridge_factory=bridge)
        srv = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(app)); threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(lambda: (app.stop.set(), srv.shutdown(), srv.server_close()))
        with sync_playwright() as p:
            b = p.chromium.launch(); pg = b.new_page(viewport={"width": 1440, "height": 900})
            errors = []; pg.on("pageerror", lambda e: errors.append(str(e)))
            pg.goto("http://127.0.0.1:%d/" % srv.server_address[1])
            pg.fill("#login-pw", PASSWORD); pg.fill("#login-pw2", PASSWORD); pg.click("#login-btn")
            wait_shell(pg); pg.wait_for_selector("#setup-needed")

            def setup():
                pg.evaluate("location.hash === '#setup' ? route() : (location.hash = '#setup')"); pg.wait_for_selector("#setup-needed")
                until(pg, "S.tab === 'setup' && !document.querySelector('.busy-ov')")

            def check():                                     # "Einrichtung prüfen": the same said once more, from MoneyMoney read anew
                pg.click("#check-btn"); pg.wait_for_selector("#findings-e > div:not(.working)", timeout=30000)
                return pg.inner_text("#findings-e")
            self.assertEqual(self.agree(pg, app), NEEDED)
            places = []

            def at(step):
                until(pg, "location.hash === '%s' && %s" % (PAGES[step][0], DRAWN), 60)
                places.append(bar_agrees(self, pg, app, step))
            # a later step first: its page says what comes before it
            pg.evaluate("location.hash = '#accounts'"); at("accounts"); self.assertIn("Erst MoneyMoney verbinden", pg.inner_text("#setup-bar")); setup()
            # MoneyMoney closed: "Weiter" says so and stays; then it reads the accounts and goes on
            pg.click(".srow.next button"); at("connect")
            closed[0] = True
            pg.click("#setup-next"); pg.wait_for_selector("#w-findings .error"); at("connect")
            closed[0] = False
            pg.click("#setup-next"); at("areas"); self.assertFalse(app.setup_steps()["areas"]["done"])
            self.assertIn("3 vorgeschlagene Bereiche", pg.inner_text("#setup-bar"))
            # the page Einrichtung in between: the bar's first words lead there; the check says the same
            pg.click("#setup-bar a"); pg.wait_for_selector("#setup-needed"); self.assertIsNone(pg.evaluate(BAR))
            self.assertEqual(self.agree(pg, app), NEEDED[1:])
            self.assertIn("3 vorgeschlagene Bereiche", pg.inner_text(".srow.next .w"))
            said = check()
            self.assertIn("Es fehlt noch: Bereiche, Konten, Cashflow-Positionen", said)
            self.assertEqual(self.agree(pg, app), NEEDED[1:])
            pg.click(".srow.next button"); at("areas")
            # an area without a name: said on the page, nothing saved, still here
            pg.fill("#bereiche .item:last-child .b-name", ""); pg.click("#setup-next"); pg.wait_for_selector("#findings-b .error"); at("areas")
            self.assertEqual(app.config.get("areas") or [], [])
            pg.fill("#bereiche .item:last-child .b-name", "Beta GbR"); pg.click("#setup-next"); at("accounts")
            self.assertEqual(len(app.config["areas"]), 3)
            pg.click("#setup-back"); at("areas"); pg.click("#setup-next"); at("accounts")                    # done by now: it only goes on
            # the help read in between, the page loaded anew: the bar is there again
            pg.evaluate("location.hash = '#help/setup'"); until(pg, "S.tab === 'help' && " + DRAWN); self.assertIsNone(pg.evaluate(BAR))
            pg.evaluate("location.hash = '#accounts'"); at("accounts")
            pg.reload(); wait_shell(pg); at("accounts")
            pg.click("#setup-next"); at("categories"); self.assertTrue(app.setup_steps()["accounts"]["done"])
            pg.click("#setup-next"); until(pg, "location.hash === '#setup' && S.CFG.cashflow.positions_confirmed === true"); pg.wait_for_selector("#setup-needed")
            self.assertEqual(self.agree(pg, app), [])
            # the optional ones, a way of their own: from the first to the last and back to the page; another page leaves the way
            pg.click("#setup-optional .srow[data-step='webapp'] a button")
            for step in OPTIONAL:
                at(step); pg.click("#setup-next")
            pg.wait_for_selector("#setup-needed"); self.assertEqual(len(set(map(tuple, places))), 1, "the bar at the same place on every page: %s" % places)
            pg.click("#setup-optional .srow[data-step='rules'] a button"); at("rules")
            pg.click("#nav a[href='#overview']"); until(pg, "S.tab === 'overview' && " + DRAWN); self.assertIsNone(pg.evaluate(BAR))
            pg.evaluate("location.hash = '#accounts'"); until(pg, "S.tab === 'accounts' && " + DRAWN); self.assertIsNone(pg.evaluate(BAR))      # left: no bar
            setup()
            self.assertIn("Alles in Ordnung", check())
            pg.click("#setup-done"); until(pg, "location.hash === '#overview' && S.CFG.ui.setup_done === true")
            ui = store.load("config.json")["ui"]
            self.assertEqual(sorted(ui["setup_known"]), sorted(NEEDED + OPTIONAL))
            # closed: only what is new -- nothing; then an account appears in MoneyMoney, a loan's account goes
            pg.evaluate("location.hash = '#setup'"); pg.wait_for_selector("#setup-again")
            news = "[...document.querySelectorAll('[data-ex=\"setup.news\"] .srow[data-step]')].map(r => r.dataset.step)"
            pg.click("details.setup-all summary"); pg.click("details.setup-all .srow[data-step='areas'] a button")          # finished: no bar any more
            until(pg, "location.hash === '#accounts/areas' && " + DRAWN); self.assertIsNone(pg.evaluate(BAR))
            pg.evaluate("location.hash = '#setup'"); pg.wait_for_selector("#setup-again")
            self.assertEqual(pg.evaluate(news), []); self.assertIn("nichts Neues", pg.inner_text("[data-ex='setup.news']"))
            self.assertFalse(pg.evaluate("document.querySelector('details.setup-all').open"))
            MockBridge.state["accounts"].append(F.acc("neu", "Tagesgeld Neu", 0))
            self.assertIn("Es fehlt noch: Konten.", check()); until(pg, "%s.join() === 'accounts'" % news)
            self.assertIn("1 Konto", pg.inner_text("[data-ex='setup.news']"))
            # a category new in MoneyMoney, one renamed beside it: only the new one, on every page that says what is open
            MockBridge.CATS = [(("Kaltmiete", i, g, dict(x, uuid=F.uid("cat:Miete"))) if n == "Miete" else (n, i, g, x)) for n, i, g, x in MockBridge.CATS]
            MockBridge.extra_cats = [("Garten", 0, False, {}), ("Neuer Ordner", 0, True, {})]
            check(); until(pg, "%s.join() === 'accounts,categories' && document.querySelector('#findings-e').innerText.includes('Es fehlt noch: Konten, Cashflow-Positionen.')" % news)
            self.assertIn("1 neue Kategorie prüfen und übernehmen", pg.inner_text("[data-ex='setup.news']"))
            pg.evaluate("location.hash = '#overview'"); until(pg, "S.tab === 'overview' && " + DRAWN)
            pg.click("a[href='#accounts/positions']:has-text('1 neue Kategorie')"); until(pg, "location.hash === '#accounts/positions' && " + DRAWN)
            self.assertEqual(pg.evaluate("[...document.querySelectorAll('.kp-table tr.neu')].map(r => r.dataset.p + (r.querySelector('.tag') || {textContent: ''}).textContent)"), ["Gartenneu"])
            self.assertIn("1 neue Kategorie noch nicht bestätigt: Garten", pg.inner_text("[data-ex='accounts.positions.new']"))
            pg.click(".kp-go"); self.assertEqual(pg.evaluate("document.activeElement.closest('tr').dataset.p"), "Garten")
            # another one comes while the page is open: not looked at with it
            MockBridge.extra_cats.append(("Keller", 0, False, {})); app.refresh_ledger()
            self.assertFalse(pg.is_disabled("#kp-save")); pg.click("#kp-save")
            until(pg, "(document.querySelector('[data-ex=\"accounts.positions.new\"]') || {innerText: ''}).innerText.includes('Keller') && " + DRAWN)
            self.assertEqual(pg.evaluate("[...document.querySelectorAll('.kp-table tr.neu')].map(r => r.dataset.p)"), ["Keller"])
            pg.click("#kp-save"); until(pg, "!document.querySelector('[data-ex=\"accounts.positions.new\"]') && !document.querySelector('.kp-table tr.neu') && " + DRAWN)
            self.assertTrue(pg.is_disabled("#kp-save")); self.assertTrue(app.setup_steps()["categories"]["done"])
            pg.evaluate("location.hash = '#overview'"); until(pg, "S.tab === 'overview' && " + DRAWN); self.assertNotIn("neue Kategorie", pg.inner_text("#main"))
            pg.evaluate("location.hash = '#setup'"); pg.wait_for_selector("#setup-again"); until(pg, "%s.join() === 'accounts'" % news)
            # a step that came with an update is new until it was seen
            pg.evaluate("S.CFG.ui.setup_known = MODULES.map(m => m.id); MODULES.push({id: 'x-new', t: 'Neuer Schritt', d: 'Wozu', href: '#settings', optional: true}); route()")
            until(pg, "%s.join() === 'accounts,x-new' && !document.querySelector('#nav-setup').classList.contains('hidden')" % news)
            pg.click("#setup-seen"); until(pg, "%s.join() === 'accounts' && !setupUnseen().length" % news)
            pg.evaluate("location.hash = '#overview'"); until(pg, "S.tab === 'overview' && document.querySelector('#nav-setup').classList.contains('hidden')")
            pg.evaluate("location.hash = '#setup'"); pg.wait_for_selector("#setup-again"); pg.evaluate("MODULES.pop()"); pg.click("#setup-again"); pg.wait_for_selector("#setup-needed")
            self.assertEqual(self.agree(pg, app), ["accounts"])
            self.assertEqual(errors, [])
            b.close()


class Ways(Page, unittest.TestCase):
    """Random ways through the setup of random worlds (any accounts, groups, categories, or none), on a Mac or an iPhone's
    screen: on and back, detours, the help, the page loaded anew, MoneyMoney closed or with a new account, areas without a
    name -- after every step the page or the bar against the service; at the end the needed steps one after the other: done,
    or what keeps one open stands on its page. KONTOR_FUZZ_SEED=<number> walks one again."""

    def test_random_ways(self):
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            self.skipTest("playwright missing")
        with sync_playwright() as p:
            b = p.chromium.launch()
            try:
                for seed in F.fuzz_seeds("Wege durch die Einrichtung", "KONTOR_CLICK_SEEDS", 2, FOUND):
                    with self.subTest(seed=seed), F.case(seed):
                        log = []
                        try:
                            self.walk(b, seed, log)
                        except Exception as e:
                            raise AssertionError("seed %d: %s\nWeg: %s" % (seed, e, " → ".join(log))) from e
            finally:
                b.close()

    def walk(self, b, seed, log):
        rnd, w = random.Random("way %d" % seed), D.World(seed=seed)
        d = tempfile.mkdtemp(prefix="kontor-ways-")
        dated, running, open_mm = [(m, m.date) for m in (core, service)], service.is_running, [True]

        class Today(date):
            @classmethod
            def today(cls):
                return w.today
        for m, _ in dated:
            m.date = Today
        service.is_running = lambda: open_mm[0]

        def bridge(dry_run=True, timeout=0):
            if not open_mm[0]:
                raise MoneyMoneyNotRunning("MoneyMoney is not running (a test)")
            return w.bridge(dry_run, timeout)
        store = new_store(d)
        store.save("config.json", {"updates": {"check_mode": "aus"}, "schedule": {"automatic": False}, "receipts": {"folder": os.path.join(d, "Belege")}})
        app = App(store, d, bridge_factory=bridge)
        srv = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(app)); threading.Thread(target=srv.serve_forever, daemon=True).start()
        phone = rnd.random() < 0.4
        log.append("%s, %s" % (w.describe(), "iPhone" if phone else "Mac"))
        ctx = b.new_context(**({"viewport": {"width": 390, "height": 844}, "is_mobile": True, "has_touch": True} if phone else {"viewport": {"width": rnd.choice([1024, 1440]), "height": 900}}))
        try:
            pg = ctx.new_page(); errors = []; pg.on("pageerror", lambda e: errors.append(str(e)))
            pg.on("dialog", lambda x: x.accept())                       # (what is not saved is thrown away)
            pg.goto("http://127.0.0.1:%d/" % srv.server_address[1])
            pg.fill("#login-pw", PASSWORD); pg.fill("#login-pw2", PASSWORD); pg.click("#login-btn")
            wait_shell(pg); pg.wait_for_selector("#setup-needed")
            places = {}
            still = lambda: until(pg, DRAWN + " && !WALK.busy && !document.querySelector('.busy-ov')", 120)

            def goto(h):
                pg.evaluate("h => { location.hash === h ? route() : (location.hash = h); }", h)
                until(pg, "location.hash === '%s'" % h); still()

            def here():                                                    # the step whose page is open, "setup" or None
                h = pg.evaluate("location.hash")
                return "setup" if h == "#setup" else next((k for k, (x, _n) in PAGES.items() if x == h), None)

            def look():
                still(); k = here()
                if k == "setup":
                    pg.evaluate("route()"); still(); pg.wait_for_selector("#setup-needed"); self.agree(pg, app); self.assertIsNone(pg.evaluate(BAR))
                elif k is None:
                    self.assertIsNone(pg.evaluate(BAR), "a bar off the way")
                elif pg.evaluate("WALK.on"):
                    places[k] = tuple(bar_agrees(self, pg, app, k))
                self.assertLessEqual(len(set(places.values())), 1, "the bar at another place: %s" % places)
                self.assertEqual(errors, [])

            def fill_areas():                                              # what only you can say: a name, a legal form, an account
                if not pg.query_selector("#bereiche .item"):
                    pg.click("#add-bereich")
                pg.evaluate("""() => document.querySelectorAll('#bereiche .item').forEach((it, i) => {
                  const n = it.querySelector('.b-name'), a = it.querySelector('.b-art'), k = [...it.querySelectorAll('.b-k')];
                  if (!n.value.trim()) n.value = 'Bereich ' + (i + 1);
                  if (!a.value) { a.value = 'corporation'; a.dispatchEvent(new Event('change', {bubbles: true})); }
                  if (k.length && !k.some(x => x.checked)) k.find(x => !x.disabled).click(); })""")

            def on():
                k = here()
                if k == "areas":
                    fill_areas()
                pg.click("#setup-next"); pg.wait_for_timeout(50); still()
                return k

            def why():                                                     # a step that stays open says so on its page
                return pg.evaluate("[...document.querySelectorAll('#main .findings')].map(f => f.innerText).join(' ').trim()")
            tree_rnd = random.Random("tree of the way %d" % seed)            # (its own: the ways stay as they were)
            path = []
            for i, (name, indent, group, extra) in enumerate(w.cats):         # each category by an id that stays, whatever it is called
                path = path[:indent] + [name]; w.cats[i] = (name, indent, group, dict({"uuid": F.uid("cat:" + "\\".join(path))}, **extra))

            def tree():
                """You change MoneyMoney's categories and Kontor reads them: only what is new waits, on every page that says so."""
                before, folders, leaves = {c["id"] for c in app.categories_new()}, [i for i, c in enumerate(w.cats) if c[2]], [i for i, c in enumerate(w.cats) if not c[2] and not c[3].get("default")]
                what = tree_rnd.choice(["new", "new", "new in a folder", "folder", "rename", "move"]); log[-1] += " +category " + what
                n = "%d" % len(w.cats); new = set()
                with w.lock:
                    if what in ("new", "new in a folder", "folder"):
                        u = "way-%d-%s" % (seed, n)
                        at, depth = (lambda i: (i + 1, w.cats[i][1] + 1))(tree_rnd.choice(folders)) if what == "new in a folder" and folders else (len(w.cats), 0)
                        w.cats.insert(at, (tree_rnd.choice(["Sonstiges ", "Strom ", "Honorar / Rest ", "<b>Neu</b> "]) + n, depth, what == "folder", {"uuid": u}))
                        new = {u} if what != "folder" else set()
                    elif leaves:
                        was, i = dict(zip([c[3]["uuid"] for c in w.cats], ways_to(w.cats))), tree_rnd.choice(leaves)
                        if what == "rename":
                            w.cats[i] = ("Umbenannt " + n,) + w.cats[i][1:]
                        else:                                                   # to the end of the list, out of its folder
                            c = w.cats.pop(i); w.cats.append((c[0], 0) + c[2:])
                        now = dict(zip([c[3]["uuid"] for c in w.cats], ways_to(w.cats)))
                        to = {was[u]: now[u] for u in was}
                        for x in w.txs:
                            x["categoryPath"] = to.get(x["categoryPath"], x["categoryPath"]); x["category"] = x["categoryPath"].split("\\")[-1]
                goto("#setup"); pg.click("#check-btn"); pg.wait_for_selector("#findings-e > div:not(.working)", timeout=60000)
                waits = {c["id"] for c in app.categories_new()}
                self.assertEqual(waits, before | new if app.positions_taken() else set(), what)
                still(); goto("#setup"); self.agree(pg, app)
                if waits:
                    if pg.query_selector(".srow.next[data-step='categories']"):         # (the next one says what waits; one below it only what it is for)
                        self.assertIn("%d neue Kategorie" % len(waits), pg.inner_text(".srow.next"))
                    goto("#accounts/positions")
                    rows = pg.evaluate("[...document.querySelectorAll('.kp-table tr.neu')].flatMap(r => r.dataset.ids.split(','))")
                    self.assertEqual(set(rows), waits); self.assertTrue(pg.query_selector("[data-ex='accounts.positions.new']")); self.assertFalse(pg.is_disabled("#kp-save"))
            for _ in range(int(os.environ.get("KONTOR_WAY_STEPS") or (24 if os.environ.get("KONTOR_FUZZ_MINUTES") else 9))):
                k = here(); bar = pg.evaluate(BAR) is not None
                what = rnd.choice(["on"] * 5 + ["back", "row", "row", "detour", "help", "reload", "closed", "new", "noname", "setup"])
                log.append("%s@%s" % (what, k))
                if what == "on" and bar:
                    before = app.setup_steps(); on(); now = here()
                    if now == k:                                           # not on: the page says why
                        self.assertFalse(app.setup_steps()[k]["done"] and before[k]["done"], k); self.assertTrue(why(), "%s stays without a word" % k)
                    else:
                        self.assertEqual(now, beside(k, 1) or "setup"); self.assertTrue(k in OPTIONAL or k == "categories" or app.setup_steps()[k]["done"] or why() is not None, k)
                elif what == "back" and bar:
                    pg.click("#setup-back"); pg.wait_for_timeout(50); still(); self.assertEqual(here(), beside(k, -1) or "setup")
                elif what == "detour":
                    goto(rnd.choice(["#overview", "#cashflow", "#settings/updates", "#categories"])); look(); goto("#setup")
                elif what == "help":
                    goto("#help/setup"); self.assertIsNone(pg.evaluate(BAR)); goto(PAGES[k][0] if k in PAGES else "#setup")
                    self.assertEqual(pg.evaluate(BAR) is not None, bar)
                elif what == "reload":
                    pg.reload(); wait_shell(pg); until(pg, "document.querySelector('#main').childElementCount > 0 && !document.querySelector('#main .loading')", 60); still(); self.assertEqual((here(), pg.evaluate(BAR) is not None), (k, bar))
                elif what == "closed":
                    goto(PAGES["connect"][0]); open_mm[0] = False
                    if pg.evaluate(BAR) is not None and not app.setup_steps()["connect"]["done"]:
                        on(); self.assertEqual(here(), "connect"); self.assertTrue(why())
                    open_mm[0] = True
                elif what == "new" and app.ledger is not None:
                    with w.lock:
                        w.accounts.append(dict(F.acc("way%d-%d" % (seed, len(w.accounts)), "Konto %d" % len(w.accounts), 0)))
                    goto("#setup"); pg.click("#check-btn"); pg.wait_for_selector("#findings-e > div:not(.working)", timeout=60000)
                elif what == "noname":
                    goto("#setup"); pg.click(".srow[data-step='areas'] a button"); until(pg, "location.hash === '#accounts/areas'"); still()
                    if pg.query_selector("#bereiche .item"):
                        kept = copy.deepcopy(app.config.get("areas"))
                        pg.fill("#bereiche .item:last-child .b-name", " "); pg.click("#setup-next"); pg.wait_for_selector("#findings-b .error"); still()
                        self.assertEqual((here(), app.config.get("areas")), ("areas", kept))
                elif what == "row":
                    goto("#setup"); step = rnd.choice(NEEDED + OPTIONAL); log[-1] += ":" + step
                    pg.evaluate("s => document.querySelector(`.srow[data-step='${s}'] .a a`).click()", step); pg.wait_for_timeout(50); still()
                    self.assertEqual(here(), step); self.assertIsNotNone(pg.evaluate(BAR))
                else:
                    goto("#setup")
                look()
                if app.ledger is not None and tree_rnd.random() < 0.3:
                    tree(); look()
            # the needed ones, one after the other, as the page asks for them
            for _ in range(8):
                goto("#setup"); miss = self.agree(pg, app); log.append("missing %s" % ",".join(miss))
                if not miss:
                    break
                pg.click(".srow.next .a button"); until(pg, "location.hash !== '#setup'"); still(); look()
                k = on()
                if here() == k:                                            # it stays open: said on the page, and why
                    self.assertTrue(why(), "%s stays without a word" % k); break
            else:
                self.fail("the setup does not come to an end")
            if not miss:
                pg.click("#setup-done"); until(pg, "location.hash === '#overview' && S.CFG.ui.setup_done === true"); still()
                goto(PAGES[rnd.choice(NEEDED + OPTIONAL)][0]); self.assertIsNone(pg.evaluate(BAR))
            self.assertEqual(errors, [])
        finally:
            ctx.close(); srv.shutdown(); srv.server_close(); app.stop.set()
            service.is_running = running
            for m, x in dated:
                m.date = x
            shutil.rmtree(d, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
