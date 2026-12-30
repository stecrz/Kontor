"""Kontor's pages in macOS's own WebKit -- the engine of Kontor's Mac app, where the user mostly works -- on GitHub's Mac
(tests/mac_webview.swift drives it like a person). What Playwright's WebKit on Linux does not do the way the Mac does:

  * a right click selects the word under the pointer (Safari, the Mac app) -- the assistant's reference must still be the cell
    or figure with its row, column and what the place shows, never just that word (3.17.2: "„505,24“" without its place);
  * every main page opens in it without a script error.

And in Kontor's Mac app itself (InTheApp: its own code, src/macapp/mac_app.swift, with tests/mac_app_drive.swift in place of its
start): its menu and every key in it, once each and never twice, on and off as the page says; typing, copying, cutting and pasting
through macOS's clipboard -- text, IBANs one per line, a picture as a receipt; the wheel over a page, a wide table and a page
beside the assistant.

Runs only on a Mac with swiftc (the macOS job); skipped elsewhere -- but for that the driver still fits the app's code (TheDriver:
everywhere). All data made up (tests/fixtures.py)."""
import base64
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))
__import__("program")  # the program's parts on the path (src/<area>/), also when run alone

ON_MAC = sys.platform == "darwin" and shutil.which("swiftc") is not None
HERE = os.path.dirname(os.path.abspath(__file__))
START = "let args = CommandLine.arguments\n"           # mac_app.swift: from here on its start -- the driver's own instead
STORE = "WKWebsiteDataStore.default()"                 # ... and its cookies: gone with the run (each run signs in anew)


def app_with_driver():
    """The app's own code with the driver behind it: one Swift file (its private parts are the driver's too)."""
    import program
    with open(program.path("mac_app.swift"), encoding="utf-8") as f:
        app = f.read()
    with open(os.path.join(HERE, "mac_app_drive.swift"), encoding="utf-8") as f:
        drive = f.read()
    assert app.count(START) == 1 and app.count(STORE) == 1, "mac_app.swift: its start or its store reads otherwise -- the driver to be fitted"
    return app.split(START)[0].replace(STORE, "WKWebsiteDataStore.nonPersistent()") + drive


class TheDriver(unittest.TestCase):
    def test_the_driver_fits_the_app(self):
        """What the driver takes from the app's code is there (seen here already, not only once GitHub's Mac builds it)."""
        text = app_with_driver()
        self.assertEqual(text.count(START), 1)
        for piece in ("final class Shell: NSObject", "private var window: NSWindow!", "private var web: Web!", "init(check: String?)", "let prefs = UserDefaults.standard",
                      "static func report(_ text: String, ok: Bool) -> Never", "i.representedObject = c[\"id\"] as? String", "prefs.string(forKey: \"url\")", "@objc func reload(_ sender: Any?)"):
            self.assertIn(piece, text)
        self.assertNotIn(".default()\n        conf.applicationName", text)


@unittest.skipUnless(ON_MAC, "macOS's WebKit only on a Mac")
class OnMac(unittest.TestCase):
    SETTINGS = {}

    @classmethod
    def build(cls):
        cls.bin = os.path.join(cls.dir, "mac_webview")
        subprocess.run(["swiftc", "-O", "-o", cls.bin, os.path.join(HERE, "mac_webview.swift")], check=True)

    @classmethod
    def setUpClass(cls):
        import test_e2e as T
        from service import App, make_handler
        cls.dir = tempfile.mkdtemp(prefix="kontor-webkit-")
        os.makedirs(os.path.join(cls.dir, "Belege"))                 # (there: nothing to ask before the first receipt)
        store = T.new_store(cls.dir)
        store.save("config.json", dict(T.config_for_test(os.path.join(cls.dir, "Belege")), **cls.SETTINGS))
        store.save("state.json", dict(T.ALL_NEW))
        T.reset_mock()
        T.patch_today()
        cls.app = App(store, cls.dir, bridge_factory=T.MockBridge)
        cls.app.do_run(False, True)
        cls.srv = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(cls.app))
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        cls.url = "http://127.0.0.1:%d/" % cls.srv.server_address[1]
        cls.build()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        cls.srv.server_close()
        shutil.rmtree(cls.dir, ignore_errors=True)

    def drive(self, steps):
        path = os.path.join(self.dir, "steps.json")
        with open(path, "w") as f:
            json.dump(steps, f)
        r = subprocess.run([self.bin, self.url, path], capture_output=True, text=True, timeout=300)
        self.assertEqual(r.returncode, 0, r.stdout[-2000:] + r.stderr[-2000:])
        return json.loads(r.stdout)["steps"]

    # signed in once the page knows its state (SESSION): sets the password on the first start, else signs in with it -- with
    # the password even where Touch ID is on (LOGIN.pw), never turning Touch ID on. Answers true, or what the page shows.
    SIGN_IN = [{"js": "window.__errors = []; window.addEventListener('error', e => window.__errors.push(String(e.message))); "
                      "window.addEventListener('unhandledrejection', e => window.__errors.push(String(e.reason))); "
                      "const ready = () => typeof SESSION !== 'undefined' && SESSION && !document.querySelector('#login').classList.contains('hidden'); "
                      "for (let i = 0; i < 300 && !ready(); i++) await new Promise(r => setTimeout(r, 100)); "
                      "if (!ready()) return ['no login page', document.body.innerText.slice(0, 300)]; "
                      "const setup = !!SESSION.setup_needed; if (!setup && SESSION.touchid) { LOGIN.pw = true; showLogin(); } "
                      "const cb = document.querySelector('#setup-tid-cb'); if (cb) cb.checked = false; "
                      "document.querySelector('#login-pw').value = 'sehr-geheimes-passwort'; "
                      "if (setup) document.querySelector('#login-pw2').value = 'sehr-geheimes-passwort'; "
                      "document.querySelector('#login-btn').click(); "
                      "for (let i = 0; i < 300 && document.querySelector('#shell').classList.contains('hidden'); i++) await new Promise(r => setTimeout(r, 100)); "
                      "return !document.querySelector('#shell').classList.contains('hidden') "
                      "|| ['not signed in', setup, document.querySelector('#login-err').textContent, window.__errors.slice()];"}]

    def test_pages_open_without_script_errors(self):
        steps = list(self.SIGN_IN)
        for page in ("overview", "balance", "cashflow", "planning", "properties", "tax", "accounting", "transactions", "bookings", "categories", "accounts", "settings", "help"):
            steps.append({"js": "location.hash = '#%s'; " % page
                          + "for (let i = 0; i < 150 && (!document.querySelector('#main').childElementCount || document.querySelector('#main .loading')); i++) await new Promise(r => setTimeout(r, 100)); "
                          + "await new Promise(r => setTimeout(r, 400)); return [location.hash, window.__errors.slice()];"})
        out = self.drive(steps)
        self.assertIs(out[0], True, out)
        for hash_, errors in out[1:]:
            self.assertEqual(errors, [], hash_)

    def test_a_right_click_keeps_the_place_not_the_word_webkit_selects(self):
        """A real right click (the mouse's event, through the window) on a figure of the cash flow table: WebKit selects the word
        under the pointer -- the reference is still the cell, with its row and column, and the word is not left selected."""
        hook = ("const o = window.refAt; window.refAt = e => (window.__ref = o(e)); "          # what the right click hands the assistant
                "const n = document.querySelector('#main .cf-pair table.cf-names'), v = document.querySelector('#main .cf-pair table.cf-tbl:not(.cf-names)'); "
                "const tr = [...n.tBodies[0].rows].find(r => r.getClientRects().length && +r.dataset.depth > 0 && refLabel(r.cells[0]) && refVal(v.rows[r.rowIndex].cells[1])); "
                "const c = [...v.rows[tr.rowIndex].cells].reverse().find(x => refVal(x) && x.getClientRects().length && !x.classList.contains('cf-ph')); "   # (the newest month: in view, not under the names)
                "c.id = 'ref-cell'; return [refLabel(tr.cells[0]), refVal(c)];")
        out = self.drive(list(self.SIGN_IN) + [
            {"js": "location.hash = '#cashflow'; for (let i = 0; i < 150 && !document.querySelector('#main .cf-pair table.cf-names'); i++) await new Promise(r => setTimeout(r, 100)); "
                   "await new Promise(r => setTimeout(r, 600)); return true;"},
            {"js": hook},
            {"right": "#ref-cell"},
            {"js": "const r = window.__ref || {}; return [r.label || '', r.text || '', r.ex || [], getSelection().toString(), !!document.querySelector('#ctx')];"},
        ])
        self.assertIs(out[0], True, out)
        self.assertIsInstance(out[2], list, out)
        row, val = out[2]
        label, text, ex, selected, menu = out[4]
        self.assertTrue(menu, out)                                  # Kontor's own menu, not the system's
        self.assertFalse(label.startswith("„"), label)             # not "the selected text"
        self.assertIn(row, label); self.assertIn(val, label)
        self.assertIn("Spalte: ", text); self.assertIn("Zeile: %s" % row, text)
        self.assertTrue(ex and ex[-1] == "cashflow", ex)
        self.assertEqual(selected, "")                              # the word the click selected: not left marked


UNTIL = "const until = async (f, n) => { for (let i = 0; i < (n || 100); i++) { try { if (f()) return true; } catch (e) {} await new Promise(r => setTimeout(r, 100)); } return false; }; "
HERE_NOW = "[location.hash, (document.querySelector('#main .loading') ? 'loading' : ''), window.__errors.slice()]"
PNG = base64.b64encode(bytes.fromhex(          # a picture of one point
    "89504e470d0a1a0a0000000d4948445200000001000000010802000000907753de0000000c49444154789c63f8cfc0000003010100c9fe92ef0000000049454e44ae426082")).decode()


@unittest.skipUnless(ON_MAC, "Kontor's Mac app only on a Mac")
class InTheApp(OnMac):
    """Kontor's own Mac app, built from its own code: what a person does with its menu, the keyboard, the clipboard, the wheel."""
    SETTINGS = {"assistant": {"enabled": True}}                       # (its panel beside the page: ⌘K)
    test_pages_open_without_script_errors = None                      # (OnMac's: seen there)
    test_a_right_click_keeps_the_place_not_the_word_webkit_selects = None

    @classmethod
    def build(cls):
        src = os.path.join(cls.dir, "KontorDriven.swift")
        with open(src, "w", encoding="utf-8") as f:
            f.write(app_with_driver())
        cls.bin = os.path.join(cls.dir, "KontorDriven")
        subprocess.run(["swiftc", "-O", "-o", cls.bin, src], check=True)

    def run_app(self, steps):
        """Signed in, then the steps; what each one saw, by its place in the list."""
        out = self.drive(list(self.SIGN_IN) + [{"js": UNTIL + "return await until(() => S.DATA && AS.st && !document.querySelector('#main .loading'));"}] + steps)
        self.assertEqual(out[:2], [True, True], out[:2])
        return out[2:]

    @staticmethod
    def at(page):
        """The page opened (a step), its drawing done."""
        return {"js": UNTIL + "location.hash = '#%s'; await until(() => location.hash === '#%s' && document.querySelector('#main').childElementCount && !document.querySelector('#main .loading')); "
                      "await new Promise(r => setTimeout(r, 500)); return %s;" % (page, page, HERE_NOW)}

    @staticmethod
    def seen(cond, value="true"):
        """Waits (up to 10 s) until it holds: the value then, else what stands there."""
        return {"js": UNTIL + "const ok = await until(() => %s); return ok ? %s : ['not so', %s, document.activeElement.id, String(document.activeElement.value || '').slice(0, 40)];" % (cond, value, HERE_NOW)}

    def test_the_menu_as_the_page_gives_it(self):
        """Every command of the page once in the menu, with its words and its key, on or off as the page says; the menus in macOS's
        order, no key twice; each entry chosen does what it says."""
        said = "cmds().map(c => [c.id, c.t, (c.alt ? '⌥' : (c.shift ? '⇧' : '') + '⌘') + c.key, cmdFree(c)])"
        pages = {"js": "return cmds().filter(c => c.href).map(c => [c.id, c.href]);"}
        out = self.run_app([self.at("accounts/rules"), {"js": "return [%s, Object.fromEntries(Object.entries(SHELL_MENU).map(([k, v]) => [k, t(v)]))];" % said}, {"menus": True}, pages,
                            {"menu": "find"}, self.seen("document.activeElement.id === 'find-q'"), {"menu": "find"}, self.seen("!document.querySelector('#find')"),
                            {"menu": "assistant"}, self.seen("AS.open"), {"menu": "assistant"}, self.seen("!AS.open"),
                            {"menu": "openSettings:"}, self.seen("location.hash.startsWith('#settings')"), {"menu": "openHelp:"}, self.seen("location.hash.startsWith('#help')"),
                            {"menu": "back"}, self.seen("location.hash.startsWith('#settings')"), {"menu": "forward"}, self.seen("location.hash.startsWith('#help')"),
                            {"menu": "zoomIn:"}, {"state": True}, {"menu": "zoomOut:"}, {"menu": "zoomOut:"}, {"state": True}, {"menu": "zoomReset:"}, {"state": True},
                            {"menu": "performClose:"}, {"state": True}, {"menu": "page2"}, {"state": True}, self.seen("location.hash === cmds().find(c => c.id === 'page2').href")])
        (mine, words), menus, hrefs = out[1], out[2], out[3]
        self.assertEqual(out[0][2], [], out[0])
        flat = [i for m in menus for x in m["items"] for i in [x] + x.get("items", [])]
        for id_, title, key, on in mine:
            got = [(i["title"], i["key"], i["on"]) for i in flat if i["id"] == id_]
            self.assertEqual(got, [(title, key, on)], id_)
        self.assertEqual([m["title"] for m in menus][1:], [words[k] for k in ("file", "edit", "view", "go", "window", "help")])
        own = {"openSettings:": "⌘,", "terminate:": "⌘q", "performClose:": "⌘w", "printMenu:": "⌘p", "undo:": "⌘z", "redo:": "⇧⌘z", "cut:": "⌘x", "copy:": "⌘c", "paste:": "⌘v",
               "selectAll:": "⌘a", "reload:": "⌘r", "zoomReset:": "⌘0", "zoomIn:": "⌘+", "zoomOut:": "⌘-", "performMiniaturize:": "⌘m", "openHelp:": "⌘?"}
        for id_, key in own.items():
            self.assertEqual([i["key"].replace("⇧⌘Z", "⇧⌘z") for i in flat if i["id"] == id_ and i["key"]], [key], id_)
        keys = [i["key"] for i in flat if i["id"] in own or i["id"] in [m[0] for m in mine]]
        self.assertEqual(sorted(k for k in keys if keys.count(k) > 1), [])
        self.assertGreater(len(hrefs), 5)
        for i, x in enumerate(out[4:], 4):
            self.assertFalse(isinstance(x, dict) and (x.get("error") or x.get("on") is False) or isinstance(x, list), (i, x))
        zoom = [x["zoom"] for x in out if isinstance(x, dict) and "zoom" in x]
        self.assertGreater(zoom[0], 1.05); self.assertLess(zoom[1], 0.95); self.assertEqual(zoom[2], 1)
        shown = [x["visible"] for x in out if isinstance(x, dict) and "visible" in x][-2:]
        self.assertEqual(shown, [False, True])                      # ⌘W closes the window, the app stays; a page chosen shows it again

    def test_every_key_does_its_thing_once(self):
        """The keys as the keyboard sends them -- the page sees them first, then the menu: none counts twice (⌘K opens the panel and
        leaves it open, ⇧⌘R syncs once, ⌘S saves once and only what changed), and in a field that is typed in they work as well."""
        count = {"js": "window.__n = {sync: 0, save: 0}; const o = syncNow; window.syncNow = (...a) => { window.__n.sync++; return o(...a); }; "
                       "document.addEventListener('click', e => { if (e.target.closest('#main [data-cmd-s]')) window.__n.save++; }, true); return cmds().filter(c => c.href).map(c => c.href);"}
        anew = {"js": UNTIL + "const shell = () => !document.querySelector('#shell').classList.contains('hidden'); "
                              "return [await until(() => !window.__old && typeof S !== 'undefined' && S.DATA && shell(), 300), location.hash.split('/')[0], "
                              "{old: !!window.__old, ready: document.readyState, data: typeof S !== 'undefined' && !!S.DATA, shell: shell(), dirty: typeof DIRTY !== 'undefined' && DIRTY.on}];"}
        steps = [count]
        for i in range(1, 7):
            steps += [{"key": str(i), "mods": "⌘"}, {"js": UNTIL + "const h = cmds().find(c => c.id === 'page%d').href; return await until(() => location.hash === h && !document.querySelector('#main .loading')) || [h, location.hash];" % i}]
        steps += [{"key": "[", "mods": "⌘"}, self.seen("location.hash === cmds().find(c => c.id === 'page5').href"), {"key": "]", "mods": "⌘"}, self.seen("location.hash === cmds().find(c => c.id === 'page6').href"),
                  {"key": "k", "mods": "⌘"}, self.seen("AS.open"), {"key": "k", "mods": "⌘"}, self.seen("!AS.open"),
                  # the quick search over everything: open once with the field focused; another command and it gives way
                  {"key": "space", "mods": "⌥"}, self.seen("document.querySelector('#seek') && document.activeElement.id === 'seek-q'"), {"key": "space", "mods": "⌥"}, self.seen("!document.querySelector('#seek')"),
                  {"key": "space", "mods": "⌥"}, self.seen("document.querySelector('#seek') && document.activeElement.closest('#seek')"), {"key": "k", "mods": "⌘"}, self.seen("AS.open && !document.querySelector('#seek')"),
                  {"key": "k", "mods": "⌘"}, self.seen("!AS.open"),
                  self.at("accounts/rules"),
                  {"key": "s", "mods": "⌘"}, {"js": "return window.__n.save;"},                                   # nothing changed: nothing saved
                  {"js": UNTIL + "const d = document.querySelector('.co-card'); d.open = true; const f = d.querySelector('.c-sw'); f.focus(); f.select(); return document.activeElement === f;"},
                  {"key": "7"}, self.seen("!document.querySelector('#save-rules').disabled"), {"key": "s", "mods": "⌘"},
                  self.seen("document.querySelector('#save-rules').disabled && !DIRTY.on && String(S.CFG.companies[0].threshold) === '7'"), {"js": "return window.__n.save;"},
                  # (rules saved sync by themselves: that one done, counted from here on)
                  self.seen("window.__n.sync > 0 && !SYNC.busy && cmds().find(c => c.id === 'sync').on"), {"wait": 500}, {"js": "window.__n.sync = 0; return 'counted anew';"},
                  {"key": "r", "mods": "⇧⌘"}, self.seen("window.__n.sync > 0 && !SYNC.busy", "window.__n.sync"),
                  # find on the page: the bar, what is typed marked, ⌘G and ⇧⌘G on and back, Esc closes it
                  self.at("cashflow"), {"key": "f", "mods": "⌘"}, self.seen("document.activeElement.id === 'find-q'"), {"key": "e"}, {"key": "n"},
                  self.seen("FIND.hits.length > 2 && document.querySelectorAll('#find-marks i').length > 2 && document.querySelector('#find-marks i.now')", "FIND.i"), {"key": "g", "mods": "⌘"}, {"js": "return [FIND.i, FIND.hits.length];"}, {"key": "g", "mods": "⇧⌘"}, {"js": "return [FIND.i, FIND.hits.length];"},
                  {"key": "esc"}, self.seen("!document.querySelector('#find')"),
                  {"key": "-", "mods": "⌘"}, {"key": "0", "mods": "⌘"}, {"key": "plus", "mods": "⌘"}, {"key": "0", "mods": "⌘"},
                  {"key": ",", "mods": "⌘"}, self.seen("location.hash.startsWith('#settings')"),
                  # ⌘R: the page made anew, the same one -- and by the menu's own entry (each says where it stood, if not)
                  {"js": "window.__old = true; return true;"}, {"key": "r", "mods": "⌘", "pause": 3000}, anew,
                  {"js": "window.__old = true; return true;"}, {"menu": "reload:", "pause": 3000}, anew, {"state": True},
                  {"key": "l", "mods": "⌘"}, self.seen("!document.querySelector('#login').classList.contains('hidden')")]
        out = self.run_app(steps)
        bad = [(i, steps[i], x) for i, x in enumerate(out) if isinstance(x, dict) and x.get("error") or isinstance(x, list) and x and x[0] == "not so"]
        self.assertEqual(bad, [], out)
        values = [x for i, x in enumerate(out) if "js" in steps[i]]
        self.assertEqual(values[1:7], [True] * 6)
        i = next(i for i, x in enumerate(steps) if x.get("js", "") == "return window.__n.save;")
        self.assertEqual(out[i], 0)
        j = next(j for j in range(i + 1, len(steps)) if steps[j].get("js", "") == "return window.__n.save;")
        self.assertEqual(out[j], 1); self.assertEqual(out[out.index("counted anew") + 2], 1, out)          # one ⌘S: one click; one ⇧⌘R: one sync
        g = [out[i] for i, x in enumerate(steps) if x.get("js", "") == "return [FIND.i, FIND.hits.length];"]
        at = next(out[i] for i, x in enumerate(steps) if "FIND.hits.length > 2" in x.get("js", ""))
        self.assertEqual([x[0] for x in g], [(at + 1) % g[0][1], at], (at, g))
        zoom = [out[i]["zoom"] for i, x in enumerate(steps) if x.get("key") in ("-", "0", "plus")]
        self.assertLess(zoom[0], 0.95); self.assertGreater(zoom[2], 1.05); self.assertEqual((zoom[1], zoom[3]), (1, 1))
        self.assertEqual([out[i][:2] for i, x in enumerate(steps) if x is anew], [[True, "#settings"]] * 2, out)          # by its key, by its entry

    def test_typing_and_the_clipboard(self):
        """Typed, chosen, copied, cut, put back, undone -- by the keys, through macOS's clipboard; two IBANs pasted one per line stay
        two; a picture pasted beside a booking's side window is its receipt (WebKit lets a page paste outside a field only if it
        asks for it: beforepaste), one pasted while a field is typed in is not."""
        field = "document.querySelector('[data-find]')"
        ibans = "[...document.querySelectorAll('#counters .b-ibans')].map(f => f.value)"
        out = self.run_app([
            self.at("transactions"), {"key": "f", "mods": "⌘"}, self.seen("document.activeElement === %s" % field),
            {"key": "x"}, {"key": "y"}, {"key": "z"}, self.seen("%s.value === 'xyz'" % field),
            {"key": "a", "mods": "⌘"}, {"key": "c", "mods": "⌘"}, {"clipboard": True}, {"key": "x", "mods": "⌘"}, self.seen("%s.value === ''" % field),
            # (the second only once the first is there: what comes in one turn of the app's loop macOS undoes as one; and once its
            # search has drawn the page anew: the field stays the same one, so what was typed is still taken back)
            {"key": "v", "mods": "⌘"}, self.seen("%s.value === 'xyz'" % field), {"wait": 600}, {"key": "v", "mods": "⌘"}, self.seen("%s.value === 'xyzxyz'" % field, "%s.value" % field), {"wait": 600}, {"key": "z", "mods": "⌘"},
            {"js": UNTIL + "return await until(() => %s.value === 'xyz') || ['not so', %s.value];" % (field, field)},
            # ... and done again, the hits come and the page drawn anew in between (once each redraw put a new field there, which knew of nothing to take back)
            {"wait": 1500}, {"key": "z", "mods": "⇧⌘"}, self.seen("%s.value === 'xyzxyz'" % field),
            {"key": "a", "mods": "⌘"}, {"key": "delete"}, self.seen("%s.value === '' && document.querySelector('#ums-rows tr[data-id] td.c-name')" % field),
            # a booking's side window: first a picture while its field is typed in, then outside
            {"js": UNTIL + "const u = UMS.transactions.find(x => x.id > 0); await openDrawer(u.id); window.__tx = u.id; return await until(() => document.querySelector('#drawer.open #dr-ext'));"},
            {"js": "document.querySelector('#dr-ext').focus(); return true;"}, {"clip": "", "png": PNG}, {"key": "v", "mods": "⌘", "pause": 1200},
            {"js": "const r = (await api('/api/receipts?files=1')).files.length; document.activeElement.blur(); return r;"},
            {"key": "v", "mods": "⌘", "pause": 1500},
            {"js": UNTIL + "await until(() => /Bildschirmfoto/.test(document.querySelector('#toast').textContent), 50); "
                   "return [document.querySelector('#toast').textContent, (await api('/api/receipts?files=1')).files.map(f => f.linked)];"},
            {"key": "esc"}, self.seen("!document.querySelector('#drawer').classList.contains('open')"),
            # IBANs
            self.at("accounts/rules"), {"js": "document.querySelectorAll('#rules details, #main details').forEach(d => { d.open = true; }); const f = document.querySelector('#counters .b-ibans'); "
                                              "if (!f) { document.querySelector('#add-counter, [data-add=counter]') && document.querySelector('#add-counter, [data-add=counter]').click(); } return true;"},
            {"js": UNTIL + "await until(() => document.querySelector('#counters .b-ibans')); const f = document.querySelector('#counters .b-ibans'); f.focus(); f.select(); return document.activeElement === f;"},
            {"clip": " DE02 1001 0010 0006 8201 01\nde02 1001 0010 0006 8201 02\n"}, {"key": "v", "mods": "⌘"}, {"js": "return %s;" % ibans},
            {"key": "tab"}, {"js": "return %s;" % ibans}, {"js": "return window.__errors.slice();"}])
        bad = [(i, x) for i, x in enumerate(out) if isinstance(x, dict) and x.get("error") or isinstance(x, list) and x and x[0] == "not so"]
        self.assertEqual(bad, [], out)
        self.assertIn("xyz", out)                                    # copied: on macOS's clipboard
        texts = [x for x in out if isinstance(x, list) and x and isinstance(x[0], str) and "Bildschirmfoto" in x[0]]
        self.assertEqual(len(texts), 1, out); self.assertEqual(texts[0][1], [True], out)          # one receipt, from the one pasted outside a field
        self.assertEqual([x for x in out if x == 0 and x is not False], [0], out)
        got = [x for x in out if isinstance(x, list) and x and str(x[0]).startswith("DE02")]
        self.assertEqual([got[0][0], got[1][:2]], ["DE02100100100006820101;DE02100100100006820102", ["DE02100100100006820101", "DE02100100100006820102"]], out)
        self.assertEqual(out[-1], [])

    def test_the_wheel(self):
        """The wheel over a page moves it and nothing else, over a wide table its columns -- the names stay, the page too --, over the
        page beside the assistant the page, not the panel; and back again."""
        wrap = "document.querySelector('#main .cf-pair').closest('.wrap')"
        where = "const w = %s; return [Math.round(pageY()), Math.round(w.scrollLeft), w.scrollWidth - w.clientWidth, Math.round(document.querySelector('#main .cf-pair .cf-names').getBoundingClientRect().left - w.getBoundingClientRect().left)];" % wrap
        out = self.run_app([
            self.at("cashflow"), {"js": where}, {"scroll": "#main", "dy": -400}, {"js": where}, {"scroll": "#main", "dy": 2000}, {"js": where},
            {"js": wrap + ".style.maxWidth = '620px'; await new Promise(r => setTimeout(r, 300)); " + where}, {"scroll": "#main .cf-pair", "dx": 6000}, {"js": where},
            {"scroll": "#main .cf-pair", "dx": -160}, {"js": where},
            {"js": UNTIL + "asShow(true); await until(() => pageDocked()); await new Promise(r => setTimeout(r, 500)); return pageDocked();"},
            {"js": "pageTo(0); return [Math.round(pageY()), document.querySelector('.as-body').scrollTop, Math.round(scrollY)];"}, {"scroll": "#main", "dy": -300},
            {"js": "return [Math.round(pageY()), document.querySelector('.as-body').scrollTop, Math.round(scrollY)];"}])
        self.assertEqual([x for x in out if isinstance(x, dict) and x.get("error")], [], out)
        start, down, up, narrow, left, right = out[1], out[3], out[5], out[6], out[8], out[10]
        self.assertGreater(6000, narrow[1], out)                                         # (it opens at the newest months: far enough to come to the first)
        self.assertEqual(start[0], 0); self.assertGreater(down[0], 100, out); self.assertEqual(up[0], 0, out)
        self.assertEqual(down[1:], start[1:], out)                                       # (the table where it was)
        self.assertGreater(narrow[2], 200, out); self.assertEqual(left[1], 0, out); self.assertGreater(right[1], 80, out)
        self.assertEqual({x[0] for x in (narrow, left, right)}, {0}, out); self.assertEqual({x[3] for x in (narrow, left, right)}, {start[3]}, out)
        if out[11]:                                                                      # (a screen wide enough for both)
            self.assertEqual(out[12], [0, 0, 0], out); self.assertGreater(out[14][0], 100, out); self.assertEqual(out[14][1:], [0, 0], out)


if __name__ == "__main__":
    unittest.main()
