"""The quick search (web/app.js: SEEK, ⌥Leertaste): every page, tab and setting is found by the name it is shown with -- read from the
code and from the pages drawn, so that nothing new is forgotten --, every kind of data is found and its place opened and marked;
keys, what stays on the device, locked (nothing found), and that typing never waits."""
import json
import os
import re
import shutil
import sys
import tempfile
import threading
import time
import unittest
from http.server import ThreadingHTTPServer
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)
import program  # noqa: E402
import fixtures as F  # noqa: E402
import i18n  # noqa: E402
import receipts  # noqa: E402
import test_assistant as TA  # noqa: E402
import test_e2e as T  # noqa: E402

PASSWORD = "sehr-geheimes-passwort"
MAC = {"viewport": {"width": 1440, "height": 900}}
IPHONE = {"viewport": {"width": 390, "height": 844}, "is_mobile": True, "has_touch": True, "device_scale_factor": 2}
# labels of the settings and rules pages that are no setting of their own -- each with the reason. A new label stands in SEEK_SET
# (web/app.js) or here
NO_SETTING = {
    "name": "the name of a row (an area, a partner, a package): the row is found by it", "anteil_3": "a partner's share, a column of Gesellschafter",
    "b_ges_bis": "the day an earlier list of Gesellschafter ends",
    "steuersatz": "a partner's tax rate, a column of Gesellschafter", "alle_abstand": "the word before a number", "die_letzten": "the word before a number",
    "fw_jahresende": "the words before the month a financial year ends in, beside EBITDA aus",
    "nach_2": "the word before a number", "ph_passwort_wiederholen": "the second field of Neues Passwort", "neu_in_0": "what a version brings: the changelog",
    "zugeordnet": "the folded part of a list", "l_aktiv": "each rule's own switch", "gegenpartei": "a field of each rule", "kategorie": "a field of each rule",
    "art": "a field of each rule", "ust_b_seit": "the word before a month, part of Versteuerung (found by its words)"}


def source() -> str:
    with open(os.path.join(program.ROOT, "web", "app.js"), encoding="utf-8") as f:
        return f.read()


def plain(key: str) -> str:
    """As seekLabel (web/app.js): a text without marks and gaps."""
    s = re.sub(r"<[^>]*>|\{\d+\}|%s", "", i18n.tr(key))
    return re.sub(r"^[\s:]+|[\s:(…]+$", "", re.sub(r"\s+", " ", s))


def registered(src: str) -> dict:
    """SEEK_SET read from the code: address -> its keys."""
    block = src[src.index("const SEEK_SET = {"):src.index("const SEEK_IF = {")]
    parts = re.split(r"'((?:settings|accounts)(?:/\w+)?)':", block)
    return {parts[i]: re.findall(r"'(\w+)'", parts[i + 1]) for i in range(1, len(parts), 2)}


def shown_labels(src: str) -> dict:
    """Every heading, label, legend and foldable part (with its text's key) in the functions that draw Einstellungen and
    Konten & Regeln -- followed from the two that draw them, through whatever they use."""
    bodies, fn = {}, None
    for line in src.split("\n"):
        m = re.match(r"(?:async )?function (\w+)|(?:const|let) (\w+) = ", line)
        if m:
            fn = m.group(1) or m.group(2)
            bodies[fn] = ""
        elif re.match(r"\S", line) and not line.startswith(("}", "]", ")", "//")):
            fn = None
        if fn:
            bodies[fn] += re.sub(r"(^|\s)//.*$", "", line) + "\n"
    out, seen, todo = {}, set(), ["vEinstellungen", "vKontenRegeln"]
    while todo:
        f = todo.pop()
        if f in seen:
            continue
        seen.add(f)
        # (a heading, a label -- or a field of a rule: f(t('…'), …))
        for k in re.findall(r"(?:<(?:label|h[234]|summary|legend)\b[^>]*>(?:<(?:b|span|h2)\b[^>]*>)?\$\{|(?<![\w.])f\()t\('(\w+)'", bodies[f]):
            out.setdefault(k, f)
        for n in set(re.findall(r"(?<![\w$.'-])([a-z]\w*)\b(?!\s*[:'])", bodies[f])):
            # (what draws a part of a page: not what opens or binds, nor another page's parts)
            if n in bodies and n != "route" and n not in seen and re.search(r"`[^`]*<\w", bodies[n]) and not re.match(r"open|bind|cf|bil|ums|as[A-Z]|tx|drw|immo|seek", n):
                todo.append(n)
    return out


class Registry(unittest.TestCase):
    """SEEK_SET against the code: a setting added to a page is found, or this test names it."""

    def setUp(self):
        self.src = source()
        i18n.set_lang("de")

    def test_every_label_of_the_settings_is_registered(self):
        labels = shown_labels(self.src)
        self.assertGreater(len(labels), 60, "the labels of the settings pages are no longer found in the code")
        known = {plain(k).lower() for ks in registered(self.src).values() for k in ks}
        miss = sorted("%s (%s, %r)" % (k, f, plain(k)) for k, f in labels.items() if k not in NO_SETTING and plain(k).lower() not in known)
        self.assertEqual(miss, [], "shown on a settings page, but the quick search does not find it: add it to SEEK_SET (web/app.js) or, if it is no setting, to NO_SETTING")

    def test_every_registered_key_is_a_text_shown_somewhere(self):
        cat = i18n._load()
        reg = registered(self.src)
        code = self.src[:self.src.index("const SEEK_SET = {")] + self.src[self.src.index("const SEEK_IF = {"):]
        for route, keys in reg.items():
            self.assertEqual(len(keys), len(set(keys)), route)
            for k in keys:
                self.assertIn(k, cat, "%s: no such text" % k)
                stems = [k[:m.end()] for m in re.finditer("_", k)]           # (put together in the code: 'lh_' + f, 'ki_r_' + r)
                self.assertTrue("'%s'" % k in code or any("'%s'" % x in code or "`%s$" % x in code for x in stems), "%s is shown nowhere any more: take it out of SEEK_SET" % k)

    def test_every_word_beside_belongs_to_something(self):
        """seek_w_…: the further words of a setting, a page or a tab -- of one that is there."""
        reg = {k for ks in registered(self.src).values() for k in ks}
        titles = set(re.findall(r"(\w+): (?:t\(|')", self.src[self.src.index("const TITLES = {"):][:1500]))
        subs = self.src[self.src.index("const SUB_LABEL = {"):][:2500]
        for k in (x[7:] for x in i18n._load() if x.startswith("seek_w_")):
            tab, _, sub = k.partition("_")
            self.assertTrue(k in reg or k in titles or (tab in titles and re.search(r"\b%s: '" % re.escape(sub), subs)), "seek_w_%s belongs to nothing" % k)


def world(d: str) -> dict:
    """Settings with one of everything the quick search finds (made up)."""
    cfg = T.config_for_test(os.path.join(d, "Belege"))
    cfg["real_estate"] = [{"id": "o1", "name": "Parkweg", "area": F.uid("ga"), "address": "Parkweg 10, 12345 Musterstadt",
                           "documents": [{"id": "d1", "title": "Teilungserklärung", "path": "/Users/x/Documents/scan-0815.pdf", "kind": "Vertrag", "added": "2026-10-01 10:00"}],
                           "leases": [{"id": "l1", "tenant": "Muster Laden GmbH", "address": "Handelsweg 5\n54321 Beispielstadt", "start": "2026-01",
                                       "units": [{"name": "Laden EG", "kind": "commercial"}], "vat": "taxable", "vat_rate": 19,
                                       "rents": [{"from": "2026-01", "net": 9500, "utilities": 500, "reason": "start"}]},
                                      {"id": "l2", "tenant": "Familie Übermuth", "start": "2026-02", "units": [{"name": "Dachgeschoss", "kind": "housing"}],
                                       "rents": [{"from": "2026-02", "net": 800, "utilities": 150, "reason": "start"}]}]}]
    cfg["investments"] = [{"id": "iv1", "name": "Weingut Sonnenhang", "kind": "participation", "area": F.uid("priv"), "notes": "", "accounts": [], "loans": [], "categories": [],
                           "documents": [{"id": "d2", "title": "Gesellschaftsvertrag", "path": "/Users/x/Documents/vertrag.pdf", "kind": "Vertrag", "added": "2026-10-01 10:00"}]}]
    cfg["account_mirrors"] = [{"a": F.uid("priv.bet.ga") + " | Beteiligung an Alpha GbR", "b": F.uid("ga.kk") + " | Stadtbank Kontokorrent"}]
    cfg["counter_bookings"] = [{"name": "Umbuchung Sparplan", "accounts": [F.uid("priv.depot") + " | Depot"], "ibans": ["DE02100100100006820101"], "direction": "both"}]
    cfg["companies"][0]["valuation"] = {"method": "ebitda", "period": "year", "multiples": [{"from_date": "", "factor": 6.5}]}          # (with the fields of a method)
    return cfg


# to a hit (by its id) -- and what was marked there: [ms, address, marked texts, in view]
JUMP = """async id => { const it = seekItems().find(x => x.id === id); if (!it) return null;
  document.querySelectorAll('.seek-hit').forEach(x => x.classList.remove('seek-hit')); const t0 = performance.now(), base = it.to.split('?')[0]; seekGo(it);
  while (performance.now() - t0 < 12000) { await new Promise(r => setTimeout(r, 20)); const h = [...document.querySelectorAll('.seek-hit')];
    const at = '#' + S.tab + (S.sub ? '/' + S.sub : ''), there = !it.to || at === base || (it.to.startsWith('#settings') && location.hash === it.to);
    if (it.mark ? h.length : there && asDrawn()) { const b = h[0] && h[0].getBoundingClientRect(); return [Math.round(performance.now() - t0), location.hash, h.map(e => asLabel(e)), !b || (b.bottom > 0 && b.top < innerHeight)]; } }
  return [-1, location.hash, [], false]; }"""
# the hits for what is typed: [group, title, where] in the order shown
HITS = """async q => { const f = document.querySelector('#seek-q'); f.value = q; f.dispatchEvent(new Event('input'));
  for (let i = 0; i < 1500 && (SEEK.due || seekWaits()); i++) await new Promise(r => setTimeout(r, 4));
  return SEEK.rows.filter(r => !r.more).map(r => [r.g, r.t, r.s || '', r.id]); }"""


# what is typed is answered: drawn, with what the service found
SETTLED = "SEEK.open && !SEEK.due && !seekWaits()"

# the labels and headings a settings page shows: texts of Kontor's own (web/i18n.js, whatever stands for a {0}), not names of the
# data nor what a tick beside its label says
# (an account in a list to tick is a name of the data as well)
LABELS = r"""() => { document.querySelectorAll('#main details').forEach(d => { d.open = true; });
  const plain = x => asNorm(x.replace(/<[^>]*>/g, '')), quote = x => x.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
  const own = window.OWN || (window.OWN = Object.values(I18N).map(v => plain(v[0]).split(/\{\d+\}/)).filter(x => /[a-zäöü]{3}/.test(x.join(''))).map(x => new RegExp('^' + x.map(quote).join('.*') + '$')));
  const all = [...document.querySelectorAll('#main label:not(label + label.chk), #main h2, #main h3, #main h4, #main legend')].filter(e => e.getClientRects().length && !e.closest('#cl-list, .cl, table, .md'));
  const picked = e => e.closest('.am-list') && S.KONTEN.some(k => asNorm(k.name) === asLabel(e)); all.splice(0, all.length, ...all.filter(e => !picked(e)));
  return [...new Set(all.map(asLabel))].filter(x => x && own.some(r => r.test(x)) && !Object.values(S.DATA.area_names).some(n => asNorm(n) === x)); }"""


class SeekBrowserTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            raise unittest.SkipTest("playwright fehlt")
        cls.dir = tempfile.mkdtemp(prefix="kontor-seek-")
        store = T.new_store(cls.dir)
        store.save("config.json", world(cls.dir))
        T.reset_mock()
        T.patch_today()
        cls.app = T.App(store, cls.dir, bridge_factory=T.MockBridge)
        with mock.patch.object(T.App, "_read_back", lambda self, ledger, rows: ledger):          # (MoneyMoney not to be asked right after booking:
            cls.app.do_run(False, True)                                                            # what was booked stands there without its number until the next sync)
        TA.install(cls.app, speech=True)
        cls.srv = ThreadingHTTPServer(("127.0.0.1", 0), T.make_handler(cls.app))
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        cls.base = "http://127.0.0.1:%d/" % cls.srv.server_address[1]
        cls.pw = sync_playwright().start()
        cls.browser = cls.pw.chromium.launch()

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.pw.stop()
        cls.srv.shutdown()
        cls.srv.server_close()
        cls.app.assistant_stop()                      # (its stand-in models: they went on running after the tests)
        cls.app.stop.set()
        shutil.rmtree(cls.dir, ignore_errors=True)

    def page(self, device=None, sign_in=True):
        ctx = self.browser.new_context(**(device or MAC))
        self.addCleanup(ctx.close)
        pg = ctx.new_page()
        self.errors, self.posts = [], []
        pg.on("pageerror", lambda e: self.errors.append(str(e)))
        pg.on("request", lambda r: self.posts.append(r.url.split("/", 3)[3]) if r.method != "GET" else None)
        pg.goto(self.base)
        if sign_in:
            self.sign_in(pg)
        return pg

    def sign_in(self, pg):
        pg.wait_for_selector("#login-pw")
        pg.fill("#login-pw", PASSWORD)
        if pg.is_visible("#login-pw2"):
            pg.fill("#login-pw2", PASSWORD)
        pg.click("#login-btn")
        T.wait_shell(pg)
        T.until(pg, "S.CFG && S.DATA && S.KONTEN.length && S.KATS.length && S.tab && asDrawn()")

    def open(self, pg):
        pg.keyboard.press("Alt+Space")
        pg.wait_for_selector("#seek-q")
        T.until(pg, "!!SEEK.help && SEEK.got.has('')")

    # ------------------------------------------------------------------ pages, tabs, settings
    def test_every_page_tab_and_setting_is_found_by_its_name(self):
        """Every entry of the menu, every tab of every page and every label of the settings and rules pages, as drawn: typed in as
        it is shown, it is found and leads to that very page."""
        pg = self.page()
        want = [tuple(x) for x in pg.evaluate("[...document.querySelectorAll('#nav a[href^=\"#\"]')].filter(a => a.getClientRects().length).map(a => [a.querySelector('span') ? a.querySelector('span').textContent : a.textContent, a.getAttribute('href')])")]
        self.assertGreater(len(want), 10)
        todo, labels = [h for _, h in want] + ["#properties/o1"], []
        seen = set()
        while todo:
            h = todo.pop(0)
            if h in seen:
                continue
            seen.add(h)
            pg.evaluate("h => go(h)", h)
            T.until(pg, "('#' + S.tab + (S.sub ? '/' + S.sub : '')) === %s && asDrawn() && !document.querySelector('#main .spin')" % json.dumps(h))
            for name, to in pg.evaluate("[...document.querySelectorAll('#main .tabs button[data-next]')].map(b => { const c = b.cloneNode(true); c.querySelectorAll('.count, .pill, .badge, .dot, .due').forEach(x => x.remove()); return [c.textContent.replace(/\\s*\\(?\\d+\\)?\\s*$/, '').trim(), b.dataset.next]; })"):
                want.append((name, to))
                todo.append(to)
            if h.startswith(("#settings", "#accounts")):
                labels += [(h, x) for x in pg.evaluate(LABELS)]
        self.assertGreater(len(seen), 25)
        self.assertGreater(len(labels), 90)
        self.open(pg)
        miss = []
        for name, to in dict.fromkeys(want):
            hits = pg.evaluate(HITS, name)
            mine = pg.evaluate("to => { const i = SEEK.rows.findIndex(r => r.g === 'page' && (r.to === to || r.to === to + '/')); return i; }", to)
            if not 0 <= mine < 5:
                miss.append("%s (%s): %s" % (name, to, hits[:5]))
        # a label on the page: an entry of that page with this text -- or it is no setting (NO_SETTING), one's own name, or a word around a number
        free = {plain(k).lower() for k in NO_SETTING}
        for h, text in labels:
            if text in free or any(text.startswith(f + " ") for f in free if len(f) > 3):
                continue
            ok = pg.evaluate("""([h, text]) => { SEEK.all = {set: true}; const own = seekItems().filter(x => x.g === 'set' && x.to === h).map(x => [asNorm(x.t), x]);
              const it = own.find(([s]) => s === text) || own.find(([s]) => s.length > 3 && text.startsWith(s)); if (!it) return 'not registered';
              const found = seekFind(it[1].t).find(g => g.g === 'set'); return found && found.items.slice(0, 12).includes(it[1]) ? '' : 'registered, but not found'; }""", [h, text])
            if ok:
                miss.append("%s on %s: %s" % (text, h, ok))
        self.assertEqual(miss, [], "the quick search does not find what is shown (SEEK_SET in web/app.js, or NO_SETTING here):\n" + "\n".join(miss))
        self.assertEqual(self.errors, [])

    def jumps(self, part, of):
        """Every entry that has a place of its own on a page: opened, there, marked and in view -- and nothing changed by it."""
        pg = self.page()
        self.posts.clear()
        ids = pg.evaluate("seekItems().filter(x => x.mark).map(x => x.id)")
        self.assertGreater(len(ids), 150)
        self.assertEqual(pg.evaluate("seekItems().filter(x => [x.t, x.s].some(s => /(^|\\W)[a-z]+_[a-z_0-9]+|\\{\\d\\}|undefined|<[a-z]/.test(s))).map(x => [x.id, x.t, x.s])"), [])          # (texts, no keys nor marks)
        bad = []
        for i in ids[part::of]:
            r = pg.evaluate(JUMP, i)
            if not r or r[0] < 0 or not r[2] or not r[3]:
                bad.append((i, r))
        self.assertEqual(bad, [])
        self.assertEqual(self.errors, [])
        # it only looks: nothing was sent to Kontor that changes anything
        self.assertEqual([p for p in self.posts if not p.startswith(("api/rules/preview", "api/assistant/listen"))], [])          # (what a rule would book, worked out for its page; the model for dictating loaded with the assistant)

    def test_before_moneymoney_is_connected(self):
        """No account, no area yet: the places of some settings are not on their page -- what the page says instead is marked (once
        nothing at all: the areas' legal form, their letterhead and more; click path 307)."""
        d = os.path.join(self.dir, "leer"); os.makedirs(d)
        store = T.new_store(d)
        store.save("config.json", {"dry_run": True, "notifications": False, "updates": {"check_mode": "aus"}, "schedule": {"automatic": False}, "ui": {"port": 0}})
        self.addCleanup(T.reset_mock)
        T.MockBridge.state = {"accounts": [], "txs": []}
        app = T.App(store, d, bridge_factory=T.MockBridge); self.addCleanup(app.stop.set)
        app.do_run(False, True)
        srv = ThreadingHTTPServer(("127.0.0.1", 0), T.make_handler(app)); threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.server_close); self.addCleanup(srv.shutdown)
        self.base = "http://127.0.0.1:%d/" % srv.server_address[1]          # (this test's own)
        pg = self.page(sign_in=False)
        pg.wait_for_selector("#login-pw2"); pg.fill("#login-pw", PASSWORD); pg.fill("#login-pw2", PASSWORD); pg.click("#login-btn")
        T.wait_shell(pg); T.until(pg, "S.CFG && S.tab && asDrawn() && !S.KONTEN.length")
        seen = pg.evaluate("""async () => { const out = [];
          for (const to of [...new Set(seekItems().filter(x => x.mark).map(x => x.to))]) { go(to);
            for (let i = 0; i < 200; i++) { await new Promise(r => setTimeout(r, 50)); if (location.hash === to && !ROUTE_LIVE && asDrawn() && !$('#main .spin')) break; }
            await new Promise(r => setTimeout(r, 250));
            for (const it of seekItems().filter(x => x.mark && x.to === to)) { const e = await it.mark(true); out.push([it.id, e && e.length && e[0].getClientRects().length ? e[0].textContent.trim() : '']); } }
          return out; }""")
        self.assertGreater(len(seen), 150)
        self.assertEqual([i for i, text in seen if not text], [])
        self.assertIn(i18n._load()["noch_keine_konten_geladen_zuerst"][0][:24], dict(seen)["s:accounts/areas:lh_email"])
        r = pg.evaluate(JUMP, "s:accounts/areas:lh_email")          # ... and led there by the search itself
        self.assertTrue(r and r[0] >= 0 and r[3], r)
        self.assertEqual(self.errors, [])

    def test_every_place_is_opened_and_marked_1(self):
        self.jumps(0, 3)

    def test_every_place_is_opened_and_marked_2(self):
        self.jumps(1, 3)

    def test_every_place_is_opened_and_marked_3(self):
        self.jumps(2, 3)

    # ------------------------------------------------------------------ data
    def test_every_kind_of_data(self):
        pg = self.page()
        self.open(pg)
        # what is typed -> the group and title that must be the first of its group, and among the first two groups
        cases = [("alpha", "area", "Alpha GbR"), ("Hausbank", "acc", "Hausbank Giro"), ("kontokorrent", "acc", "Stadtbank Kontokorrent"),
                 ("parkweg", "inv", "Parkweg"), ("Soll/Ist", "page", "Rechnung"), ("sonnenhang", "inv", "Weingut Sonnenhang"), ("Musterstadt", "inv", "Parkweg"),
                 ("muster laden", "lease", "Muster Laden GmbH"), ("übermuth", "lease", "Familie Übermuth"), ("uebermuth", "lease", "Familie Übermuth"), ("ubermuth", "lease", "Familie Übermuth"),
                 ("dachgeschoss", "lease", "Familie Übermuth"), ("handelsweg", "lease", "Muster Laden GmbH"),
                 ("teilungserklaerung", "doc", "Teilungserklärung"), ("scan-0815", "doc", "Teilungserklärung"), ("gesellschaftsvertrag", "doc", "Gesellschaftsvertrag"),
                 ("verkäuferdarlehen", "set", "Verkäuferdarlehen"), ("umbuchung sparplan", "set", "Umbuchung Sparplan"),
                 ("arbeitseinkommen", "pos", "Arbeitseinkommen"), ("objektkosten", "pos", "Objektkosten"),
                 ("dunkelmodus", "set", "Erscheinungsbild"), ("backup", "set", "Sicherung"), ("kennwort", "set", "Passwort"), ("ustva", "page", "Umsatzsteuer"),
                 ("unternehmenswert", "set", "Firmenwert nach"), ("ebitda", "set", "EBITDA aus"), ("geschäftsführergehalt", "set", "Bereinigungen"),
                 ("dashboard", "page", "Übersicht"), ("handy", "set", "Zugriff vom iPhone"), ("face id", "help", None),
                 # mistyped, half typed
                 ("bilqnz", "page", "Bilanz"), ("passwrot", "set", "Passwort"), ("hasubank", "acc", "Hausbank Giro"), ("umsatzstuer", "page", "Umsatzsteuer"), ("eins", "page", "Einstellungen"), ("teilungserkl", "doc", "Teilungserklärung")]
        bad = []
        for q, g, title in cases:
            hits = pg.evaluate(HITS, q)
            order = list(dict.fromkeys(h[0] for h in hits))
            first = next((h for h in hits if h[0] == g), None)
            if not first or (title and first[1] != title) or order.index(g) > 2:
                bad.append((q, g, title, hits[:6]))
        self.assertEqual(bad, [], "\n".join(map(str, bad)))
        # an account by its IBAN, with and without spaces
        iban = pg.evaluate("S.KONTEN.find(k => k.iban && k.name === 'Hausbank Giro').iban")
        self.assertEqual(pg.evaluate(HITS, iban)[0][1], "Hausbank Giro")
        self.assertEqual(pg.evaluate(HITS, re.sub(r"(.{4})", r"\1 ", iban))[0][1], "Hausbank Giro")
        # words of several places must all fit: not the one without the other
        self.assertNotIn("Alpha GbR", [h[1] for h in pg.evaluate(HITS, "alpha hausbank") if h[0] != "tx"])          # (a payment to it from that account is one)
        # a setting that is not on its page now, nor what it belongs to: the page's tab is marked
        self.assertEqual(pg.evaluate("[seekPlace('ki_tavily', '', false), typeof seekPlace('ki_tavily', '', true)[0]]"), [None, "object"])
        # nothing at all: said so, and the assistant offered last
        none = pg.evaluate(HITS, "xqzzyv")
        self.assertEqual([h[0] for h in none], ["ask"])
        self.assertTrue(pg.is_visible(".seek-none"))
        self.assertIn("xqzzyv", none[0][1])
        # the accounts' pages: transactions of that account alone, a depot in the balance sheet, a category with what is below it
        pg.keyboard.press("Escape")
        uid = pg.evaluate("S.KONTEN.find(k => k.name === 'Hausbank Giro').uuid")
        pg.evaluate("S.uf.q = 'etwas'")
        pg.evaluate(JUMP, "a:" + uid)
        T.until(pg, "S.tab === 'transactions' && asDrawn()")
        self.assertEqual(pg.evaluate("[S.uf.account, S.uf.q]"), [uid, ""])
        cat = pg.evaluate("S.KATS.find(k => !k.default && k.path.includes(' / ')).path")
        pg.evaluate(JUMP, "k:" + cat)
        T.until(pg, "S.tab === 'transactions' && asDrawn()")
        self.assertEqual(pg.evaluate("[S.uf.kats, S.uf.account || '']"), [[cat], ""])          # (drawn anew on the same page: the account's filter is gone)
        # an area: the overview of that area
        pg.evaluate(JUMP, "b:" + F.uid("gb"))
        T.until(pg, "S.tab === 'overview' && S.area === %s && asDrawn()" % json.dumps(F.uid("gb")))
        # a tenant: its lease in the property's tab
        r = pg.evaluate(JUMP, "l:o1:l2")
        self.assertIn("familie übermuth", " ".join(r[2]).lower())
        self.assertEqual(pg.evaluate("[location.hash, IM.tab]"), ["#properties/o1", "leases"])
        self.assertEqual(self.errors, [])

    # ------------------------------------------------------------------ the window
    def test_its_key_among_what_is_typed(self):
        """⌥Leertaste: from within a field, too, without a space left in it; held down it opens once; ⇧⌘K is free again. Not with the ⌥
        still held that typed a character ("Rewe | Edeka": | is ⌥7), nor in a password. In the Mac app the page answers it as well,
        its menu gets it with ⌥."""
        pg = self.page()
        pg.evaluate("go('#transactions')"); T.until(pg, "S.tab === 'transactions' && asDrawn() && !!document.querySelector('#main [data-find]')")
        pg.focus("#main [data-find]"); pg.keyboard.type("ab"); pg.keyboard.press("Alt+Space"); pg.wait_for_selector("#seek-q")
        self.assertEqual(pg.evaluate("[document.activeElement.id, document.querySelector('#seek-q').value, document.querySelector('#main [data-find]').value]"), ["seek-q", "", "ab"])
        pg.keyboard.press("Escape")
        pg.keyboard.down("Alt"); pg.keyboard.down("Space"); pg.keyboard.down("Space"); pg.keyboard.down("Space")          # (held: repeated)
        self.assertTrue(pg.is_visible("#seek-q")); pg.keyboard.up("Space"); pg.keyboard.up("Alt")
        pg.keyboard.press("Alt+Space"); T.until(pg, "!document.querySelector('#seek')")
        pg.keyboard.press("Meta+Shift+K"); self.assertFalse(pg.evaluate("SEEK.open"))
        says = """([key, code, el]) => { const e = new KeyboardEvent('keydown', {key, code, altKey: true, bubbles: true, cancelable: true}); (el ? document.querySelector(el) : document.body).dispatchEvent(e); return [e.defaultPrevented, SEEK.open]; }"""
        pg.evaluate(says, ["Alt", "AltLeft", ""]); pg.evaluate(says, ["|", "Digit7", ""])
        self.assertEqual(pg.evaluate(says, ["\u00a0", "Space", ""]), [False, False])
        pg.evaluate("document.body.insertAdjacentHTML('beforeend', '<input type=\"password\" id=\"pw-x\">')")
        pg.evaluate(says, ["Alt", "AltLeft", ""])          # (⌥ pressed anew)
        self.assertEqual(pg.evaluate(says, ["\u00a0", "Space", "#pw-x"]), [False, False])
        self.assertEqual(pg.evaluate(says, ["\u00a0", "Space", ""]), [True, True])
        pg.keyboard.press("Escape")
        self.assertEqual(pg.evaluate("(c => [c.key, !!c.shift, c.alt, keyText(c)])(cmds().find(c => c.id === 'seek'))"), [" ", False, True, "⌥Leertaste"])
        self.assertEqual(self.errors, [])

    def test_keys(self):
        pg = self.page()
        self.assertTrue(pg.is_visible("#seek-btn"))
        self.assertEqual(pg.inner_text("#seek-key"), "⌥Leertaste")
        pg.focus("#nav a[href='#balance']")
        self.open(pg)
        self.assertEqual(pg.evaluate("document.activeElement.id"), "seek-q")
        self.assertEqual(pg.evaluate("[document.querySelectorAll('#seek .seek-i').length, document.querySelector('#seek-q').getAttribute('aria-expanded')]"), [0, "false"])          # (nothing opened yet: only the field)
        pg.keyboard.type("umsatz"); T.until(pg, SETTLED)
        now = "(o => o && [o.id, document.querySelector('#seek-q').getAttribute('aria-activedescendant') === o.id, SEEK.rows[+o.dataset.n].id === SEEK.sel, document.querySelectorAll('.seek-i[aria-selected=\"true\"]').length])(document.querySelector('.seek-i[aria-selected=\"true\"]'))"
        self.assertEqual(pg.evaluate(now), ["seek-o-0", True, True, 1])
        n = pg.evaluate("SEEK.rows.length")
        self.assertGreater(n, 6)
        pg.keyboard.press("ArrowDown")
        self.assertEqual(pg.evaluate(now), ["seek-o-1", True, True, 1])
        pg.keyboard.press("ArrowUp"); pg.keyboard.press("ArrowUp")
        self.assertEqual(pg.evaluate(now), ["seek-o-%d" % (n - 1), True, True, 1])          # (from the first to the last)
        self.assertTrue(pg.evaluate("(([l, o]) => o.top >= l.top - 1 && o.bottom <= l.bottom + 1)([document.querySelector('#seek-list'), document.querySelector('.seek-i[aria-selected=\"true\"]')].map(e => e.getBoundingClientRect()))"))
        pg.keyboard.press("ArrowDown")
        self.assertEqual(pg.evaluate(now)[0], "seek-o-0")
        # Tab stays in the window, the page below is not reached
        for _ in range(4):
            pg.keyboard.press("Tab")
            self.assertTrue(pg.evaluate("!!document.activeElement.closest('#seek')"))
        pg.focus("#seek-q")
        # the pointer resting over a row does not take the choice away from the arrows; moved, it does
        pg.keyboard.press("ArrowDown")
        pg.hover("#seek-o-3")
        self.assertEqual(pg.evaluate(now)[0], "seek-o-3")
        pg.keyboard.press("ArrowDown")
        self.assertEqual(pg.evaluate(now)[0], "seek-o-4")
        # the rest of a group: shown on the spot, on from there
        more = pg.evaluate("SEEK.rows.findIndex(r => r.more)")
        self.assertGreaterEqual(more, 0)
        pg.click("#seek-o-%d" % more)
        self.assertGreater(pg.evaluate("SEEK.rows.length"), n)
        self.assertEqual(pg.evaluate("document.activeElement.id"), "seek-q")
        # Esc closes: the focus back where it was, nothing changed below
        pg.keyboard.press("Escape")
        self.assertEqual(pg.evaluate("[!!document.querySelector('#seek'), SEEK.open, SEEK.q, SEEK.items, location.hash, document.activeElement.getAttribute('href')]"), [False, False, "", None, "#overview", "#balance"])
        # Enter opens the first hit
        self.open(pg)
        pg.keyboard.type("bilanz"); pg.keyboard.press("Enter")
        T.until(pg, "S.tab === 'balance' && !document.querySelector('#seek') && asDrawn()")
        # the same key closes it again; a click beside it, too; ⌘K stays the assistant's
        self.open(pg); pg.keyboard.press("Alt+Space"); T.until(pg, "!document.querySelector('#seek')")
        pg.click("#seek-btn"); pg.wait_for_selector("#seek-q"); pg.mouse.click(8, 890); T.until(pg, "!document.querySelector('#seek')")
        self.open(pg); pg.keyboard.press("Meta+k"); T.until(pg, "!document.querySelector('#seek') && AS.open")
        pg.keyboard.press("Meta+k"); T.until(pg, "!AS.open")
        # Esc closes the window alone, not the side window below it
        pg.evaluate("go('#transactions')"); T.until(pg, "S.tab === 'transactions' && asDrawn() && !!document.querySelector('#ums tbody tr[data-id], #main tbody tr[data-id]')")
        pg.click("#main tbody tr[data-id] td:nth-child(2)"); T.until(pg, "!!document.querySelector('#drawer.open')")
        self.open(pg); pg.keyboard.press("Escape")
        self.assertEqual(pg.evaluate("[!!document.querySelector('#seek'), !!document.querySelector('#drawer.open')]"), [False, True])
        # not over a question that is open
        pg.evaluate("void choose('Frage', [['ja', 'Ja'], ['nein', 'Nein']])"); pg.wait_for_selector(".dlg-back")
        pg.keyboard.press("Alt+Space")
        self.assertFalse(pg.evaluate("!!document.querySelector('#seek')"))
        self.assertEqual(self.errors, [])

    def test_names_for_voiceover(self):
        import test_tour
        pg = self.page()
        self.open(pg)
        pg.fill("#seek-q", "darlehen"); T.until(pg, SETTLED)
        self.assertEqual(pg.evaluate(test_tour.NAMED), [])
        a = pg.evaluate("""() => { const q = document.querySelector('#seek-q'), l = document.querySelector('#seek-list');
          return {role: q.getAttribute('role'), dlg: document.querySelector('#seek [role=dialog]').getAttribute('aria-label'), list: q.getAttribute('aria-controls') === l.id, lname: l.getAttribute('aria-label'),
            groups: [...l.querySelectorAll('[role=group]')].every(g => document.getElementById(g.getAttribute('aria-labelledby')).textContent), opts: [...l.querySelectorAll('[role=option]')].every(o => o.textContent.trim()), said: document.querySelector('#seek-say').textContent}; }""")
        self.assertEqual((a["role"], a["dlg"], a["list"], a["lname"], a["groups"], a["opts"]), ("combobox", "Schnellsuche", True, "Treffer", True, True))
        self.assertRegex(a["said"], r"^\d+ Treffer$")
        pg.fill("#seek-q", "xqzzyv"); T.until(pg, SETTLED)
        self.assertEqual(pg.inner_text("#seek-say"), "Nichts gefunden")

    def test_iphone(self):
        pg = self.page(IPHONE)
        pg.tap("#menu-btn"); pg.wait_for_selector("#seek-btn", state="visible")
        self.assertTrue(pg.evaluate("document.querySelector('#seek-btn').getBoundingClientRect().bottom <= document.querySelector('#nav').getBoundingClientRect().top + 1"))          # (above the menu's entries)
        self.assertFalse(pg.is_visible("#seek-key"))
        pg.tap("#seek-btn"); pg.wait_for_selector("#seek-q")
        r = pg.evaluate("(([w, q]) => [w.left, Math.round(w.right), w.top, document.activeElement.id, parseFloat(getComputedStyle(document.querySelector('#seek-q')).fontSize) >= 16])([document.querySelector('.seek').getBoundingClientRect()])")
        self.assertEqual(r, [0, 390, 0, "seek-q", True])          # (the whole width; no zoom into the field)
        T.until(pg, "!!SEEK.help")
        pg.fill("#seek-q", "darlehen"); T.until(pg, SETTLED)
        self.assertEqual(pg.evaluate("[document.documentElement.scrollWidth <= 390, document.querySelector('.seek').getBoundingClientRect().bottom <= innerHeight + 1]"), [True, True])
        pg.tap("#seek-x"); T.until(pg, "!document.querySelector('#seek')")
        pg.tap("#seek-btn"); pg.wait_for_selector("#seek-q"); T.until(pg, "!!SEEK.help")
        pg.fill("#seek-q", "automatische sperre"); T.until(pg, SETTLED); pg.tap(".seek-i")
        T.until(pg, "location.hash === '#settings/access' && !!document.querySelector('.seek-hit') && !document.querySelector('.side.open')")
        self.assertEqual(self.errors, [])

    def test_a_position_without_a_figure_in_the_months_shown(self):
        """A position of the cash flow whose figures all lie before the first month shown (a house bought two years ago): the table
        leaves its row out -- the jump shows the empty rows, the row marked; once it led to a table without it."""
        pg = self.page()
        name = pg.evaluate("""() => { const b = B(), at = new Set(cols(b).flatMap(c => c.months)), z = cfSecs(b).flatMap(s => s.rows).find(z => !z.members && zLabel(z) && !z.nw);
          for (const x of [z, ...(z.details || [])]) { for (const m of Object.keys(x.amounts || {})) if (at.has(m)) x.amounts[m] = 0; if (x.plan) x.plan.amounts = {}; }
          CF.vals = CF.dets = null; S.all = false; return z.mlabel || zLabel(z); }""")
        pg.evaluate("go('#cashflow')"); T.until(pg, "location.hash === '#cashflow' && asDrawn()")
        self.open(pg)
        pg.keyboard.type(name); T.until(pg, SETTLED)          # (its transactions found too: the rows stand)
        i = pg.evaluate("n => SEEK.rows.findIndex(r => r.id === 'c:' + n)", name); self.assertGreaterEqual(i, 0)
        pg.click(".seek-i[data-n='%d']" % i)
        T.until(pg, "!!document.querySelector('#main .seek-hit') && S.all && document.querySelector('#alle-zeilen').checked")
        self.assertIn(name.split(" › ")[-1], pg.evaluate("[...document.querySelectorAll('#main .seek-hit')].map(e => e.innerText.trim()).join()"))
        self.assertEqual(self.errors, [])

    def test_opened_while_a_page_is_on_its_way(self):
        """The quick search opened right after a page was asked for -- one that shortens its own address as it opens (?tab=leases) --
        stays open and takes what is typed; gone back to another page it closes."""
        pg = self.page()
        self.open(pg)
        pg.fill("#seek-q", "Muster Laden"); T.until(pg, "SEEK.rows.length && SEEK.rows[0].to"); to = pg.evaluate("SEEK.rows[0].to")          # (drawn a moment later: the service is asked too)
        self.assertIn("?", to)
        pg.keyboard.press("Escape"); T.until(pg, "!SEEK.open")
        pg.evaluate("to => { window.__moved = 0; addEventListener('hashchange', () => window.__moved++); go(to); seekShow(); }", to)          # (in one go: the page's own turn comes after)
        T.until(pg, "window.__moved > 0 && asDrawn() && !location.hash.includes('?')")
        self.assertTrue(pg.evaluate("SEEK.open && document.activeElement.id === 'seek-q'"))
        pg.keyboard.type("Bilanz"); pg.keyboard.press("Enter")
        T.until(pg, "!SEEK.open && location.hash === '#balance' && asDrawn()")
        self.open(pg)
        pg.evaluate("history.back()"); T.until(pg, "!SEEK.open && location.hash.startsWith('#properties/')")
        self.assertEqual(self.errors, [])

    # ------------------------------------------------------------------ what stays, and what the lock takes
    def test_opened_last_and_locked(self):
        pg = self.page()
        for q in ("Hausbank Giro", "Muster Laden", "Bilanz"):
            self.open(pg)
            pg.keyboard.type(q); pg.keyboard.press("Enter"); T.until(pg, "!SEEK.open && asDrawn()")
        self.open(pg)
        self.assertEqual(pg.evaluate("SEEK.rows.map(r => r.t)"), ["Bilanz", "Muster Laden GmbH", "Hausbank Giro"])          # (the last first)
        kept = pg.evaluate("localStorage.getItem('kontor.seek')")
        self.assertEqual(len(json.loads(kept)), 3)
        self.assertTrue(all(re.fullmatch(r"[0-9a-z]{6,12}", x) for x in json.loads(kept)), kept)          # (a sign of the place: no name, no address, no account)
        pg.keyboard.press("ArrowDown"); pg.keyboard.press("Enter")
        T.until(pg, "location.hash === '#properties/o1' && !SEEK.open")
        self.open(pg)
        self.assertEqual(pg.evaluate("SEEK.rows.map(r => r.t)"), ["Muster Laden GmbH", "Bilanz", "Hausbank Giro"])          # (opened again: at the top, once)
        # locked with the window open: it is gone, with what was typed, what it knew and what was opened last
        pg.keyboard.type("hausbank")
        pg.evaluate("document.querySelector('#lock-btn').click()")
        pg.wait_for_selector("#login:not(.hidden)")
        self.assertEqual(pg.evaluate("[!!document.querySelector('#seek'), SEEK.open, SEEK.q, SEEK.items, SEEK.rows.length, SEEK.help, localStorage.getItem('kontor.seek')]"), [False, False, "", None, 0, None, None])
        pg.keyboard.press("Alt+Space")
        pg.evaluate("seekShow()")
        self.assertFalse(pg.evaluate("!!document.querySelector('#seek')"))
        self.assertNotIn("Hausbank", pg.evaluate("document.body.textContent"))
        self.sign_in(pg)
        self.open(pg)
        self.assertEqual(pg.evaluate("SEEK.rows.length"), 0)
        self.assertEqual(self.errors, [])

    def test_before_the_sign_in_nothing(self):
        pg = self.page(sign_in=False)
        pg.wait_for_selector("#login-pw")
        pg.evaluate("localStorage.setItem('kontor.seek', '[\"abc123\"]')")          # (left by a page closed without locking)
        pg.reload(); pg.wait_for_selector("#login-pw")
        pg.keyboard.press("Alt+Space"); pg.evaluate("seekShow()")
        self.assertEqual(pg.evaluate("[!!document.querySelector('#seek'), document.querySelector('#seek-btn').getClientRects().length, localStorage.getItem('kontor.seek')]"), [False, 0, None])
        self.assertFalse(pg.evaluate("cmds().some(c => c.id === 'seek' && c.on)"))
        self.assertEqual(pg.evaluate("Promise.all(['/api/find?q=hausbank', '/api/find?tx=1&receipts=', '/api/find'].map(u => fetch(u).then(async r => [r.status, /hausbank|transactions/i.test(await r.text())])))"), [[401, False]] * 3)

    def test_the_user_goes_first(self):
        """A jump still on its way stops at what is done meanwhile -- another page, another jump."""
        pg = self.page()
        pg.evaluate("() => { seekGo(seekItems().find(x => x.id === 's:accounts/rules:l_zinsmodell')); go('#balance'); }")
        T.until(pg, "S.tab === 'balance' && asDrawn()")
        pg.evaluate("() => { seekGo(seekItems().find(x => x.id === 's:settings:sprache_label')); seekGo(seekItems().find(x => x.id === 's:settings/receipts:belegordner_0')); }")
        T.until(pg, "!!document.querySelector('.seek-hit')")
        self.assertEqual(pg.evaluate("[location.hash, asLabel(document.querySelector('.seek-hit'))]"), ["#settings/receipts", "belegordner"])
        self.assertEqual(self.errors, [])

    def test_a_slow_service(self):
        """The page behind a hit comes late: marked there once it stands -- not looked for on the page before."""
        import time
        pg = self.page()
        for i in ("s:settings/access:automatische_sperre", "d:o1:d1", "s:accounts/positions:kategorie_in_moneymoney"):
            pg.evaluate("go('#overview')"); T.until(pg, "S.tab === 'overview' && !ROUTE_LIVE && asDrawn()")
            slow = lambda r: (time.sleep(.9), r.continue_())  # noqa: E731
            pg.route("**/api/**", slow)
            r = pg.evaluate(JUMP, i)
            pg.unroute("**/api/**", slow)
            self.assertTrue(r[0] >= 0 and r[2] and r[3], (i, r))
        self.assertEqual(self.errors, [])

    def test_the_page_drawn_anew_under_the_mark(self):
        """New figures come in just after the jump and the page is drawn anew: the place is marked there, too."""
        pg = self.page()
        self.assertGreaterEqual(pg.evaluate(JUMP, "s:settings/access:automatische_sperre")[0], 0)
        pg.evaluate("document.querySelector('.seek-hit').dataset.was = '1'")
        pg.evaluate("route()")
        T.until(pg, "(h => !!h && !h.dataset.was && asLabel(h) === 'automatische sperre')(document.querySelector('.seek-hit'))", 3)
        T.until(pg, "!document.querySelector('.seek-hit, .seek-row') && !SEEK.els", 6)          # (gone by itself)
        self.assertEqual(self.errors, [])

    # ------------------------------------------------------------------ transactions and receipts (the service looks them up)
    def receipt(self, title, tx=None, note=""):
        os.makedirs(os.path.join(self.dir, "receipts"), exist_ok=True)
        bl = receipts.Belege(self.app.store, self.app.config)
        e = bl.add_bytes(tx, title, b"%PDF-1.4 " + title.encode(), note)
        self.addCleanup(lambda: self.app.store.save("receipts.json", {"entry_list": []}))
        return e

    def test_transactions(self):
        """By name, purpose, amount and day; the row opens the transaction's panel over the page one is on; it is there again
        among those opened last -- by its number alone -- until the lock; the group's last row shows all on their page."""
        pg = self.page()
        t = pg.evaluate("api('/api/transactions?limit=400').then(r => { const u = r.transactions.filter(x => x.name === 'Supermarkt')[3]; return [u.id, u.date, u.amount]; })")
        self.open(pg)
        y, m, d = t[1].split("-")
        for q in ("supermarkt", "einkauf", "600", "600,00", "-600", "%s.%s.%s supermarkt" % (d, m, y), "supermarkt %s.%s." % (d, m), "supermarkt %s" % y, "supermrakt"):
            hits = [h for h in pg.evaluate(HITS, q) if h[0] == "tx"]
            self.assertTrue(hits and all(h[1] == "Supermarkt" or h[3] == "all:tx" for h in hits), (q, hits))
        self.assertEqual(pg.evaluate(HITS, "supermarkt")[0][0], "tx")          # (nothing else is called so: at the top)
        self.assertEqual(pg.evaluate("SEEK.rows.map(r => r.id).indexOf('all:tx')"), 5)          # (five, then all of them)
        self.assertEqual([h for h in pg.evaluate(HITS, "600,01") if h[0] == "tx"], [])
        hits = [h for h in pg.evaluate(HITS, "supermarkt %s.%s.%s" % (d, m, y)) if h[0] == "tx"]
        self.assertEqual([h[3] for h in hits], ["t:%d" % t[0]])
        pg.keyboard.press("Enter")
        T.until(pg, "!SEEK.open && !!document.querySelector('#drawer.open') && DRW.key === 'tx:%d'" % t[0])
        self.assertEqual(pg.evaluate("location.hash"), "#overview")
        kept = json.loads(pg.evaluate("localStorage.getItem('kontor.seek')"))
        self.assertEqual(kept, ["t:%d" % t[0]])
        self.open(pg)
        T.until(pg, "SEEK.rows.length === 1")
        self.assertEqual(pg.evaluate("[SEEK.rows[0].id, SEEK.rows[0].t]"), ["t:%d" % t[0], "Supermarkt"])
        # all of them: the page with the same search, the drawer closed
        pg.evaluate(HITS, "supermarkt %s" % y)
        pg.click("#seek .seek-more:has-text('Alle unter Umsätze')")
        T.until(pg, "S.tab === 'transactions' && asDrawn() && !document.querySelector('#drawer.open') && !!document.querySelector('#main tbody tr[data-id]')")
        self.assertEqual(pg.evaluate("S.uf.q"), "supermarkt (%s|datum:%s)" % (y, y))
        self.assertEqual(pg.evaluate("[...new Set([...document.querySelectorAll('#main tbody tr[data-id]')].map(r => /Supermarkt/.test(r.textContent)))]"), [True])
        self.assertEqual(json.loads(pg.evaluate("localStorage.getItem('kontor.seek')")), kept)          # (a list of hits is no place)
        self.assertEqual(self.errors, [])
        self.assertEqual([p for p in self.posts if not p.startswith(("api/login", "api/assistant/listen"))], [])

    def test_a_planned_one_booked_meanwhile(self):
        """A booking Kontor plans, found -- and booked by a sync (another number) before the click, planned anew (its number another
        booking's now) or planned no more: the very same one opens, or Kontor says it is gone; never nothing, never another one. Its
        number is not kept among those opened last."""
        ums = self.app.umsatzliste()
        planned = [u for u in ums if u["id"] < 0]
        key = lambda u: (u["date"], u["name"], u["amount"], u["account_name"])
        mine = next(u for u in planned if u["name"] and [key(x) for x in ums].count(key(u)) == 1)
        other = next(u for u in planned if u["name"] != mine["name"])
        swap = {mine["id"]: other["id"], other["id"]: mine["id"]}
        for what, now, want in (("as it was", ums, mine["id"]), ("booked", [dict(u, id=990001) if u is mine else u for u in ums], 990001),
                                ("planned anew", [dict(u, id=swap.get(u["id"], u["id"])) for u in ums], other["id"]),
                                ("gone", [u for u in ums if u is not mine], None),
                                ("gone, its number another's", [dict(u, id=mine["id"]) if u is other else u for u in ums if u is not mine], None)):
            with self.subTest(what):
                pg = self.page()
                self.open(pg)
                d = mine["date"].split("-")
                self.assertIn("t:%d" % mine["id"], [h[3] for h in pg.evaluate(HITS, "%s %s.%s.%s" % (mine["name"], d[2], d[1], d[0]))])
                pg.evaluate("i => seekChoose(SEEK.rows.findIndex(r => r.id === i))", "t:%d" % mine["id"])
                self.app.umsaetze = now                      # (what a sync leaves behind it)
                try:
                    pg.keyboard.press("Enter")
                    if want is None:
                        T.until(pg, "document.querySelector('#toast').textContent === t('umsatz_weg')")
                        self.assertFalse(pg.evaluate("!!document.querySelector('#drawer.open')"))
                    else:
                        T.until(pg, "!!document.querySelector('#drawer.open') && DRW.key === 'tx:%d'" % want)
                        self.assertEqual(pg.inner_text("#drawer h2"), mine["name"])
                        self.assertIn(mine["account_name"], pg.inner_text("#drawer"))
                finally:
                    self.app.umsaetze = ums
                self.assertNotIn("t:", pg.evaluate("localStorage.getItem('kontor.seek') || ''"))
                self.assertEqual(self.errors, [])

    def test_receipts(self):
        tx = self.app.umsatzliste()[4]
        a, b = self.receipt("Wartungsvertrag Heizung.pdf", tx, "bis 2031"), self.receipt("Übergabeprotokoll.pdf")
        pg = self.page()
        self.open(pg)
        for q in ("wartungsvertrag", "heizung", "bis 2031", "wartungsvetrag"):
            hits = [h for h in pg.evaluate(HITS, q) if h[0] == "rec"]
            self.assertEqual([(h[1], h[3]) for h in hits], [("Wartungsvertrag Heizung.pdf", "e:" + a["id"])], q)
        pg.keyboard.press("Enter")
        T.until(pg, "!!document.querySelector('#drawer.open .beleg.seek-hit[data-id=\"%s\"]')" % a["id"])
        # without a transaction: the file itself, in a window of its own
        self.open(pg)
        self.assertEqual([h[3] for h in pg.evaluate(HITS, "uebergabeprotokoll") if h[0] == "rec"], ["e:" + b["id"]])
        pg.evaluate("window.open = u => { window.OPENED = u; }")
        pg.keyboard.press("Enter")
        T.until(pg, "!!window.OPENED")
        self.assertEqual(pg.evaluate("window.OPENED"), "/api/receipts/file?id=" + b["id"])
        self.assertEqual(self.errors, [])

    def test_the_service_answers_late(self):
        """What the page knows itself is there at once; what comes later goes below it and moves nothing; Enter waits for the
        likeliest instead of taking the last row; without an answer the rest is found all the same."""
        pg = self.page()
        self.open(pg)
        pg.evaluate("""() => { const f = window.fetch; window.ANSWERS = []; window.LATE = true;          // (an answer comes when let go)
          window.fetch = (u, o) => window.LATE && u.includes('/api/find?q=') ? new Promise(r => window.ANSWERS.push(r)).then(() => f(u, o)) : f(u, o); }""")
        go = lambda: (T.until(pg, "ANSWERS.length > 0"), pg.evaluate("ANSWERS.splice(0).forEach(r => r())"))  # noqa: E731
        pg.fill("#seek-q", "miete")
        T.until(pg, "SEEK.rows.length > 1 && !SEEK.due")
        first = pg.evaluate("[SEEK.rows.filter(r => r.g !== 'ask').map(r => r.id), SEEK.rows.some(r => r.g === 'tx')]")
        self.assertFalse(first[1])
        pg.keyboard.press("ArrowDown")
        chosen = pg.evaluate("SEEK.sel")
        go(); T.until(pg, SETTLED)
        self.assertEqual(pg.evaluate("n => SEEK.rows.slice(0, n).map(r => r.id)", len(first[0])), first[0])
        self.assertTrue(pg.evaluate("SEEK.rows.some(r => r.g === 'tx') && SEEK.rows[SEEK.rows.length - 1].g === 'ask'"))
        self.assertEqual(pg.evaluate("SEEK.sel"), chosen)
        # only the service has it: nothing is said to be missing before it answered, and Enter opens the transaction, not the assistant
        pg.fill("#seek-q", "supermarkt"); pg.keyboard.press("Enter")
        self.assertEqual(pg.evaluate("[SEEK.open, !!document.querySelector('.seek-none'), document.querySelector('#seek-say').textContent]"), [True, False, ""])
        go(); T.until(pg, "!SEEK.open && !!document.querySelector('#drawer.open') && /^tx:/.test(DRW.key)")
        self.assertFalse(pg.evaluate("AS.open"))
        pg.keyboard.press("Escape")
        # typed on after Enter: nothing is opened behind one's back
        self.open(pg)
        pg.fill("#seek-q", "supermarkt"); pg.keyboard.press("Enter"); pg.keyboard.type("x")
        go(); go(); T.until(pg, SETTLED)
        self.assertTrue(pg.evaluate("SEEK.open && !document.querySelector('#drawer.open')"))
        pg.evaluate("window.LATE = false")
        # not reached
        pg.route("**/api/find?**", lambda r: r.abort())
        self.assertEqual(pg.evaluate(HITS, "bilanz")[0][:2], ["page", "Bilanz"])
        self.assertEqual({h[0] for h in pg.evaluate(HITS, "werkzeug")} - {"help"}, {"ask"})
        self.assertEqual([h[0] for h in pg.evaluate(HITS, "xqzzyv")], ["ask"])
        self.assertEqual(pg.inner_text(".seek-none"), pg.evaluate("t('seek_weg')"))          # (never "nothing found" where nobody looked)
        pg.unroute("**/api/find?**")                                                            # there again: asked again with the next letter
        self.assertTrue(any(h[0] == "tx" for h in pg.evaluate(HITS, "werkzeug")))
        self.assertFalse(pg.is_visible(".seek-none"))
        self.assertEqual([e for e in self.errors if "Failed to load" not in e], [])

    def test_by_meaning(self):
        """With the model for it: a moment after the hits of the words, below them, what fits by meaning -- in the quick search,
        beside the help's field and the transactions', never counted there; amounts and signs ask nothing; without the model as before."""
        a = self.app.assistant
        pg = self.page()
        self.open(pg)
        pg.fill("#seek-q", "heimwerker"); T.until(pg, SETTLED + " && Date.now() < MEANT.off")          # (no model: asked once a minute at most)
        self.assertNotIn("mean", pg.evaluate("SEEK.rows.map(r => r.g)"))
        pg.keyboard.press("Escape")
        TA.L._open = TA.Net().open
        a.ai.download_model("qwen3-embedding-0.6b")
        self.addCleanup(a.ai.delete_model, "qwen3-embedding-0.6b")
        self.assertEqual(TA.wait_job(a.ai)["state"], "done", a.ai.job)
        t0 = time.time()
        while a._indexing:
            self.assertLess(time.time() - t0, 60); time.sleep(.05)
        with mock.patch.dict(a._help, {lang: [{"title": "Werkzeug", "anchor": "accounts", "parts": ["Werkzeug"]}, {"title": "Sperren", "anchor": "access", "parts": ["Passwort"]}] for lang in ("de", "en")}):
            key = a._meaning_key(memory=False)
            while a._indexing or a.help_vecs.missing(key, a._help_texts()) or a.tx_vecs.missing(key, a._tx_texts()):
                self.assertLess(time.time() - t0, 60); a.index_notes(); time.sleep(.05)
            pg.evaluate("MEANT.off = 0")
            self.open(pg)
            pg.fill("#seek-q", "heimwerker")
            T.until(pg, "SEEK.rows.some(r => r.g === 'mean')")
            rows = pg.evaluate("SEEK.rows.map(r => [r.g, r.t, r.s])")
            self.assertEqual([r[1] for r in rows if r[0] == "mean"][-1], "Baumarkt")
            self.assertRegex(next(r[2] for r in rows if r[1] == "Baumarkt"), r"^\d+ Umsätze$")
            self.assertEqual(rows[-1][0], "ask")
            self.assertLess(max([i for i, r in enumerate(rows) if r[0] not in ("mean", "ask")], default=-1), [r[0] for r in rows].index("mean"))          # (below the words' hits)
            # never counted, and the hit chosen stays the chosen one: "ask" is what stood there to be chosen
            self.assertEqual([r[0] for r in rows if r[0] not in ("mean", "ask")], [])
            self.assertEqual(pg.evaluate("[SEEK.sel, SEEK.rows[+document.querySelector('.seek-i[aria-selected=true]').dataset.n].g]"), ["ask", "ask"])
            self.assertRegex(pg.evaluate("document.querySelector('#seek-say').textContent"), r"^Nichts gefunden – Nach Bedeutung: \d+$")
            self.assertEqual(pg.evaluate("document.querySelectorAll('#seek-list .seek-none').length"), 1)
            # an answer made of what is no longer there (the figures loaded anew, another right, locked) is not taken
            took = pg.evaluate("""async () => { const real = window.fetch, out = [];
              for (const change of [() => { S.DATA = {...S.DATA}; }, () => { AS.st = JSON.parse(JSON.stringify(AS.st)); AS.st.settings.rights.navigate = !AS.st.settings.rights.navigate; }, () => {}]) {
                let go; window.fetch = (u, o) => String(u).includes('/find/meaning') ? new Promise(r => { go = () => real(u, o).then(r); }) : real(u, o);
                MEANT.got.clear(); const p = meantAsk('names', 'heimwerker', '', () => true); await new Promise(r => setTimeout(r, 30)); change(); go(); out.push([!!await p, MEANT.got.size]); }
              window.fetch = real; return out; }""")
            self.assertEqual(took, [[False, 0], [False, 0], [True, 1]])
            # asked again while its model only starts; not once it is no longer wanted
            again = pg.evaluate("""async () => { const real = window.fetch; let n = 0; const said = [{help: [], names: [], wait: true}, {help: [], names: [], wait: true}, {help: [], names: []}];
              window.fetch = (u, o) => String(u).includes('/find/meaning') ? Promise.resolve(new Response(JSON.stringify(said[n++]), {headers: {'Content-Type': 'application/json'}})) : real(u, o);
              const r = await meantAsk('names', 'streaming', '', () => true), a = [n, !!r]; n = 0; const none = await meantAsk('names', 'streamings', '', () => n < 1); window.fetch = real; return [a, n, none]; }""")
            self.assertEqual(again, [[3, True], 1, None])
            pg.fill("#seek-q", "heimwerke"); pg.fill("#seek-q", "heimwerker"); T.until(pg, "SEEK.rows.some(r => r.g === 'mean')")
            pg.evaluate("window.n0 = [...SEEK.got.keys()].length; window.asked = 0; const f = window.fetch; window.fetch = (u, o) => { if (String(u).includes('/find/meaning')) window.asked++; return f(u, o); }; 0")
            for q in ("1.200", "name:heimwerker", "12.03.2026", '"heimwerker"'):
                pg.fill("#seek-q", q); T.until(pg, SETTLED); pg.wait_for_function("() => new Promise(r => setTimeout(() => r(true), 400))")
            self.assertEqual(pg.evaluate("window.asked"), 0)
            pg.fill("#seek-q", "heimwerker"); T.until(pg, SETTLED + " && SEEK.rows.some(r => r.id === 'n:Baumarkt')")          # (known already: there at once)
            self.assertEqual(pg.evaluate("window.asked"), 0)
            pg.evaluate("seekPick(SEEK.rows.find(r => r.id === 'n:Baumarkt'))")
            T.until(pg, "S.tab === 'transactions' && asDrawn() && S.uf.q === 'name:\"Baumarkt\"' && UMS.hits > 0")
            self.assertTrue(pg.evaluate("[...UV.rows.values()].every(u => u.name === 'Baumarkt')"))
            self.assertEqual(pg.evaluate("JSON.parse(localStorage.getItem('kontor.seek') || '[]').length"), 0)          # (no place to come back to: not kept)
            # beside the transactions' field: links, none of them counted
            pg.fill("#uf-q", "heimwerker"); T.until(pg, "document.querySelector('#uf-mean button') && asDrawn()")
            self.assertEqual(pg.evaluate("[UMS.hits, document.querySelector('#uf-mean button').textContent.replace(/\\d+/, 'n')]"), [0, "Baumarkt (n)"])
            # typed letter by letter: the words are searched as it goes, the meaning only once the typing pauses
            pg.evaluate("""() => { const f = window.fetch; window.ASKED = []; window.fetch = (u, o) => { if (String(u).includes('/find/meaning')) ASKED.push(new URLSearchParams(String(u).split('?')[1]).get('q')); return f(u, o); }; MEANT.got.clear(); }""")
            pg.fill("#uf-q", ""); T.until(pg, "asDrawn() && !UFQ.timer && !S.uf.q"); pg.click("#uf-q"); pg.keyboard.type("heimwerker", delay=90)
            T.until(pg, "document.querySelector('#uf-mean button') && asDrawn()"); self.assertEqual(pg.evaluate("ASKED"), ["heimwerker"])
            pg.click("#uf-mean button"); T.until(pg, "asDrawn() && S.uf.q === 'name:\"Baumarkt\"' && UMS.hits > 0 && !document.querySelector('#uf-mean').textContent")
            # another filter chosen while the answer is on its way: nothing of the old one over the new list; "Alle" only as the words are searched as a rule
            pg.evaluate("""() => { const f = window.fetch; window.WAITING = []; window.fetch = (u, o) => String(u).includes('/find/meaning') ? new Promise(r => WAITING.push(() => f(u, o).then(r))) : f(u, o); MEANT.got.clear(); }""")
            pg.fill("#uf-q", "heimwerker"); T.until(pg, "WAITING.length === 1 && asDrawn()")
            pg.evaluate("S.uf.qnot = true; route()"); T.until(pg, "asDrawn() && UMS.hits > 0"); pg.evaluate("WAITING.shift()()")
            T.until(pg, "!MEANT.busy"); self.assertEqual(pg.evaluate("document.querySelector('#uf-mean').textContent"), "")
            pg.evaluate("window.fetch = (f => (u, o) => { setTimeout(() => WAITING.splice(0).forEach(g => g()), 0); return f(u, o); })(window.fetch); S.uf.qnot = false; route()"); T.until(pg, "!!document.querySelector('#uf-mean button')")
            # beside the help's
            pg.evaluate("go('#help')"); pg.wait_for_selector("#help-q"); pg.fill("#help-q", "heimwerker")
            pg.click("#help-mean button")
            T.until(pg, "location.hash === '#help/accounts' && asDrawn() && !document.querySelector('#help-q').value")
            T.until(pg, "document.querySelector('#hl-accounts').getBoundingClientRect().top < innerHeight")          # (scrolled there once it is drawn)
            self.assertTrue(pg.evaluate("(r => r.top >= 0 && r.top < innerHeight)(document.querySelector('#hl-accounts').getBoundingClientRect())"))
            # a chapter whose heading alone stands there, over the part that was found: opened whole, no longer searched
            hit = pg.evaluate("""async () => { const f = window.fetch; window.fetch = (u, o) => String(u).includes('/find/meaning') ? Promise.resolve(new Response(JSON.stringify({help: [], names: []}), {headers: {'Content-Type': 'application/json'}})) : f(u, o);
              const q = document.querySelector('#help-q'), sub = [...document.querySelectorAll('#main h4[id^="hl-"]')].map(h => h.textContent.trim());
              for (const s of sub) { q.value = s; q.dispatchEvent(new Event('input')); const h = [...document.querySelectorAll('#main h3[id^="hl-"]')].find(x => !x.classList.contains('hidden') && !HELP.hits.includes(x.id.slice(3))); if (h) return h.id.slice(3); } return ''; }""")
            self.assertTrue(hit)
            pg.evaluate("a => go('#help/' + a)", hit); T.until(pg, "asDrawn() && location.hash === '#help/%s'" % hit)
            self.assertEqual(pg.evaluate("[document.querySelector('#help-q').value, document.querySelectorAll('#main [id^=\"hl-\"].hidden').length]"), ["", 0])
            # locked: nothing of it stays
            pg.evaluate("lockScreen()"); T.until(pg, "WIPE.locked || !S.csrf"); self.assertEqual(pg.evaluate("[MEANT.got.size, MEANT.of, MEANT.may]"), [0, None, ""])
        self.assertEqual(self.errors, [])

    def test_ask_the_assistant(self):
        """The last entry asks what was typed; what stands in the assistant's own field stays there."""
        pg = self.page()
        T.until(pg, "asOn()")          # (what the assistant can do is known a moment after the page: until then nothing offers it, and nothing opens)
        pg.evaluate("asShow(true)"); pg.wait_for_selector("#as-in")
        pg.fill("#as-in", "ein Entwurf")
        self.open(pg)
        pg.fill("#seek-q", "Wie hoch ist mein Vermögen?"); T.until(pg, SETTLED)
        self.assertEqual(pg.evaluate("SEEK.rows[SEEK.rows.length - 1].t"), "Den Assistenten fragen: „Wie hoch ist mein Vermögen?“")
        pg.click(".seek-i:last-child >> nth=-1")
        T.until(pg, "AS.msgs.length >= 2 && !AS.busy")
        self.assertEqual(pg.evaluate("[AS.msgs[0].role, AS.msgs[0].text, document.querySelector('#as-in').value, location.hash]"), ["user", "Wie hoch ist mein Vermögen?", "ein Entwurf", "#overview"])
        # switched off: not offered
        self.assertEqual(pg.evaluate("""() => { const st = AS.st.settings, keep = st.enabled; st.enabled = false; try { seekShow(); const f = document.querySelector('#seek-q'); f.value = 'Bilanz'; f.dispatchEvent(new Event('input')); seekDraw(); return [seekItems().some(x => x.id === 'p:assistant'), SEEK.rows.some(r => r.g === 'ask')]; } finally { seekShut(); st.enabled = keep; } }"""), [False, False])
        self.assertEqual(self.errors, [])

    def test_typing_never_waits(self):
        """With far more of everything than anyone has, each letter typed is answered within a frame or two (measured on the page,
        the middle one of all letters: a busy computer does not decide)."""
        pg = self.page()
        self.open(pg)
        ms = pg.evaluate("""() => { const im = S.CFG.real_estate[0], l = im.leases[0], acc = S.KONTEN.find(k => k.name === 'Hausbank Giro'), keep = [im.leases, S.KATS, S.KONTEN];
          im.leases = im.leases.concat(Array.from({length: 1200}, (_, i) => Object.assign({}, l, {id: 'x' + i, tenant: 'Mieter Nummer ' + i})));
          S.KATS = S.KATS.concat(Array.from({length: 600}, (_, i) => ({name: 'Kategorie ' + i, path: 'Gruppe / Kategorie ' + i})));
          S.KONTEN = S.KONTEN.concat(Array.from({length: 400}, (_, i) => Object.assign({}, acc, {uuid: 'u' + i, name: 'Tagesgeld ' + i})));
          const f = document.querySelector('#seek-q'), times = [], t0 = performance.now(); SEEK.items = null; seekItems(); const made = performance.now() - t0, n = SEEK.items.length;
          for (const w of ['mieter nummer 88', 'kategorie 17', 'darlehen lindenstrasse', 'qwertzuiopa', 'umsatzstuer voranmeldung']) for (let i = 1; i <= w.length; i++) { f.value = w.slice(0, i); const t = performance.now(); f.dispatchEvent(new Event('input')); if (SEEK.due) seekDraw(); document.body.offsetHeight; times.push(performance.now() - t); }
          [im.leases, S.KATS, S.KONTEN] = keep; SEEK.items = null; times.sort((a, b) => a - b); return {n, made, mid: times[times.length >> 1], high: times[Math.floor(times.length * .9)]}; }""")
        self.assertGreater(ms["n"], 2200)
        self.assertLess(ms["mid"], 50, ms)
        self.assertLess(ms["made"], 500, ms)


if __name__ == "__main__":
    unittest.main()
