"""The setup (#setup): how far each step is -- one place says it (App.setup_steps) and the page, "Einrichtung prüfen" and the
way through the pages show the same -- and the whole way from an empty installation to its end at the Mac.
(Random edits of areas, accounts and rules, the steps recounted after each: test_sequences.check_setup.)"""
import copy
import os
import shutil
import sys
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
__import__("program")  # the program's parts on the path (src/<area>/), also when run alone
import fixtures as F                                                                               # noqa: E402
import core                                                                                        # noqa: E402
from service import App, make_handler                                                              # noqa: E402
from test_e2e import MockBridge, config_for_test, new_store, patch_today, reset_mock, until, wait_shell          # noqa: E402

NEEDED = ["connect", "areas", "accounts", "categories"]
OPTIONAL = ["webapp", "history", "rules", "properties", "tax", "receipts", "iphone", "assistant"]
PASSWORD = "sehr-geheimes-passwort"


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
        reset_mock(); patch_today()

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


class TheWay(unittest.TestCase):
    """From the empty installation to "Einrichtung abschließen", in the browser at the Mac: at every stop the page says what
    the service and the check say."""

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
            if k in ("webapp", "assistant"):
                continue                                     # (what the page adds of its own)
            self.assertEqual(r["done"], steps[k]["done"], (k, r, steps[k]))
            self.assertEqual(r["bad"], any(f["severity"] == "error" for f in steps[k]["findings"]), k)
            self.assertEqual(r["findings"], min(6, len(steps[k]["findings"])), k)
            self.assertEqual(r["mark"] == "eingerichtet", steps[k]["done"], (k, r))
        self.assertEqual(seen["now"], len(done))
        self.assertEqual(seen["said"], "%d von %d erledigt" % (len(done), len(NEEDED)))
        miss = [k for k in NEEDED if k not in done]
        self.assertEqual([k for k, r in seen["rows"].items() if r["next"]], miss[:1])                 # the next needed step, large
        self.assertEqual(seen["buttons"], 1)
        href = {"connect": "#settings/moneymoney", "areas": "#accounts/areas", "accounts": "#accounts", "categories": "#accounts/positions"}
        self.assertEqual([h for _t, h in seen["missing"]], [href[k] for k in miss])                   # what the locked finish waits for, as links
        self.assertEqual(seen["closed"], bool(miss))
        return miss

    def test_from_nothing_to_the_end(self):
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            self.skipTest("playwright missing")
        d = tempfile.mkdtemp(prefix="kontor-way-"); self.addCleanup(shutil.rmtree, d, True)
        store = new_store(d)
        store.save("config.json", {"updates": {"check_mode": "aus"}, "schedule": {"automatic": False}, "receipts": {"folder": os.path.join(d, "Belege")}})
        reset_mock(); patch_today()
        app = App(store, d, bridge_factory=MockBridge)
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
            pg.click(".srow.next button"); pg.wait_for_selector("#w-check"); pg.click("#w-check"); pg.wait_for_selector("#w-findings .ok", timeout=30000)
            setup(); self.assertEqual(self.agree(pg, app), NEEDED[1:])
            self.assertIn("3 vorgeschlagene Bereiche", pg.inner_text(".srow.next .w"))
            said = check()
            self.assertIn("Es fehlt noch: Bereiche, Konten, Cashflow-Positionen", said)
            self.assertEqual(self.agree(pg, app), NEEDED[1:])
            pg.click(".srow.next button"); pg.wait_for_selector("#save-bereiche"); pg.click("#save-bereiche")
            until(pg, "(S.CFG.areas || []).length === 3", 60)
            setup(); self.assertEqual(self.agree(pg, app), NEEDED[2:])
            pg.click(".srow.next button"); pg.wait_for_selector("#save-konten"); pg.click("#save-konten")
            until(pg, "!!S.DATA && !(S.DATA.accounts_new || []).length", 90)
            setup(); self.assertEqual(self.agree(pg, app), NEEDED[3:])
            pg.click(".srow.next button"); pg.wait_for_selector("#kp-next"); pg.click("#kp-next")
            until(pg, "S.CFG.cashflow.positions_confirmed === true")
            setup(); self.assertEqual(self.agree(pg, app), [])
            self.assertIn("Alles in Ordnung", check())
            pg.click("#setup-done"); until(pg, "location.hash === '#overview' && S.CFG.ui.setup_done === true")
            ui = store.load("config.json")["ui"]
            self.assertEqual(sorted(ui["setup_known"]), sorted(NEEDED + OPTIONAL))
            # closed: only what is new -- nothing; then an account appears in MoneyMoney, a loan's account goes
            pg.evaluate("location.hash = '#setup'"); pg.wait_for_selector("#setup-again")
            news = "[...document.querySelectorAll('[data-ex=\"setup.news\"] .srow[data-step]')].map(r => r.dataset.step)"
            self.assertEqual(pg.evaluate(news), []); self.assertIn("nichts Neues", pg.inner_text("[data-ex='setup.news']"))
            self.assertFalse(pg.evaluate("document.querySelector('details.setup-all').open"))
            MockBridge.state["accounts"].append(F.acc("neu", "Tagesgeld Neu", 0))
            self.assertIn("Konten", check()); until(pg, "%s.join() === 'accounts'" % news)
            self.assertIn("1 Konto", pg.inner_text("[data-ex='setup.news']"))
            # a step that came with an update is new until it was seen
            pg.evaluate("S.CFG.ui.setup_known = MODULES.map(m => m.id); MODULES.push({id: 'x-new', t: 'Neuer Schritt', d: 'Wozu', href: '#settings', optional: true}); route()")
            until(pg, "%s.join() === 'accounts,x-new' && !document.querySelector('#nav-setup').classList.contains('hidden')" % news)
            pg.click("#setup-seen"); until(pg, "%s.join() === 'accounts' && !setupUnseen().length" % news)
            pg.evaluate("location.hash = '#overview'"); until(pg, "S.tab === 'overview' && document.querySelector('#nav-setup').classList.contains('hidden')")
            pg.evaluate("location.hash = '#setup'"); pg.wait_for_selector("#setup-again"); pg.evaluate("MODULES.pop()"); pg.click("#setup-again"); pg.wait_for_selector("#setup-needed")
            self.assertEqual(self.agree(pg, app), ["accounts"])
            self.assertEqual(errors, [])
            b.close()


if __name__ == "__main__":
    unittest.main()
