"""Kontor on worlds of special cases (tests/data_worlds.py): long names, large amounts, empty and very full areas, other
currencies, month and year ends, a new user -- through the whole service, not only the money logic:

  * the sync and the figures: no area fails, every area and month adds up (net worth and cash explained to the cent), the net
    worth now is what the accounts in euro hold, nothing is NaN or infinite, accounts in another currency stand apart in their
    currency (never converted, never in a euro sum);
  * every request the pages make answers (no error, valid JSON -- a NaN would break the page), the downloads too;
  * every tool of the assistant that reads answers on every area, account and month (also before the world began and on its
    last day), its figures are those of the pages, and a whole question runs through it (llama.cpp's stand-in);
  * the texts of its transactions made searchable by meaning in the background: each one once, no pause while many are still
    to go, the rest and everything beside an answer throttled;
  * every page in the browser (a tour as in test_tour: menu and sub-pages) on the world's day as today: no script error, the
    page never scrolls sideways, no raw text key, no undefined/NaN.

Every run: the fixed worlds (data_worlds.FIXED) and a few random ones; the pages of each fixed world in one view (they
take turns: Mac dark, iPhone light, Mac light, iPhone dark; one in English). At night (nightly.yml) new random worlds until
the time is up, pages in every view. A failure names its world ("seed …"; KONTOR_FUZZ_SEED=<number> builds it again)."""
import base64
import copy
import io
import itertools
from collections import Counter
import json
import math
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from datetime import date, datetime, timedelta, timezone
from http.cookiejar import CookieJar
from http.server import ThreadingHTTPServer

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))
__import__("program")  # the program's parts on the path (src/<area>/), also when run alone
import fixtures as F                  # noqa: E402
import data_worlds as D               # noqa: E402
import test_worlds                    # noqa: E402  (the module: its cases do not run here again)
import core                           # noqa: E402
import fake_llama                     # noqa: E402
import leases                         # noqa: E402
import property_worth                 # noqa: E402
import made                           # noqa: E402
import service                        # noqa: E402
import categorize                     # noqa: E402
from mm_bridge import MoneyMoneyLocked, MoneyMoneyNotRunning  # noqa: E402
from model import Ledger, marks_in, own_marks  # noqa: E402
import assistant as A                 # noqa: E402
import realestate                     # noqa: E402
import valuation                      # noqa: E402
from test_valuation import adds_up    # noqa: E402
import receipts                       # noqa: E402
import rental_form                    # noqa: E402
import deadlines                      # noqa: E402
import vat as vat_mod                 # noqa: E402
from service import App, make_handler  # noqa: E402

PASSWORD = "sehr-geheimes-passwort"
VIEWS = [("mac", "dark", "de"), ("iphone", "light", "de"), ("mac", "light", "de"), ("iphone", "dark", "de"), ("mac", "dark", "en")]
DATED = (core, service, A, realestate, receipts)            # the modules that ask for today
NIGHT_PAGES = {"ohne-kategorien", "fuenfzehn-jahre"}        # fixed worlds whose pages are walked at night only (a push: few minutes)
# an axis never says the same twice: its lines are no finer than its labels (any range, any number of lines; app.js: niceTicks, Fk)
AXES = r"""(() => { const bad = []; let x = 12345;
  const rnd = () => (x = (x * 1103515245 + 12345) % 2147483648) / 2147483648;
  for (let i = 0; i < 4000 && bad.length < 5; i++) {
    const mid = (rnd() < 0.5 ? -1 : 1) * Math.pow(10, rnd() * 10.5), span = Math.pow(10, rnd() * 9 - 1), min = mid - span * rnd(), max = min + span;
    const n = 2 + Math.floor(rnd() * 6), least = rnd() < 0.5 ? 0 : 3, ts = niceTicks(min, max, n, least), ref = Math.max(...ts.map(Math.abs));
    const labs = ts.map(v => Fk(v, ref));
    if (!ts.length || new Set(labs).size < labs.length || ts.some(v => !isFinite(v))) bad.push(JSON.stringify([min, max, n, least, labs]));
  }
  return bad; })()"""
# all the page says: its texts (folded ones and a menu's choices too), what a pointer or VoiceOver is told, a field's grey text
SAID = r"""[...document.querySelectorAll('#main, #drawer')].map(e => e.textContent).concat([...document.querySelectorAll('#main *, #drawer *')]
  .flatMap(e => ['title', 'aria-label', 'placeholder'].map(a => e.getAttribute(a) || ''))).filter(Boolean).join('\n')"""
# the total cash flow's amounts: shortened only where it saves room -- below 1.000 always whole, never "0,4T" (app.js: cfFlowAmt)
FLOW_SHORT = r"""[...document.querySelectorAll('#cf-flow .cf-fl-v')].map(e => e.textContent.trim()).filter(s => /^[-−]?0[.,]\d+\s?(T|k)$/.test(s))"""
AREA_BAR = r"""(() => { const seg = document.querySelector('#bereich-seg:not(.hidden)'); if (!seg) return '';
  const em = parseFloat(getComputedStyle(seg).fontSize), s = seg.getBoundingClientRect(), sel = seg.querySelector('select');
  const want = Object.keys(S.DATA.areas).map(k => S.DATA.area_names[k] || '');
  // never scrolls: where the buttons do not fit, a menu -- every area in it, in their order, the chosen one shown, within the window
  if (seg.scrollWidth > seg.clientWidth + 1) return 'scrollt (' + seg.scrollWidth + ' statt ' + seg.clientWidth + ' px)';
  if (sel) { const r = sel.getBoundingClientRect(), got = [...sel.options].map(o => o.textContent);
    if (seg.querySelector('button')) return 'Knöpfe und Liste zugleich';
    if (JSON.stringify(got) !== JSON.stringify(want)) return 'Liste nennt ' + got.length + ' statt ' + want.length + ' Bereiche oder in anderer Reihenfolge';
    if (sel.value !== S.area) return 'Liste zeigt „' + sel.value + '“, gewählt ist „' + S.area + '“';
    if (!sel.getAttribute('aria-label')) return 'Liste ohne Namen (VoiceOver)';
    if (r.left < -1 || r.right > innerWidth + 1 || r.width < 3 * em) return 'Liste nicht im Blick (' + Math.round(r.left) + '..' + Math.round(r.right) + ' von ' + innerWidth + ' px)';
    return ''; }
  const bs = [...seg.querySelectorAll('button')];
  if (JSON.stringify(bs.map(b => b.textContent)) !== JSON.stringify(want)) return 'Knöpfe nennen ' + bs.length + ' statt ' + want.length + ' Bereiche oder in anderer Reihenfolge';
  for (const b of bs) { const cut = b.scrollWidth > b.clientWidth + 1, r = b.getBoundingClientRect();
    if (cut && r.width < 4.5 * em) return '„' + b.textContent + '“ auf ' + Math.round(r.width) + ' px gekürzt';
    // (the chosen one: whole and in view -- else the menu)
    if (b.classList.contains('on') && (cut || r.left < s.left - 1 || r.right > s.right + 1)) return 'der gewählte Bereich „' + b.textContent.slice(0, 40) + '“ ist gekürzt oder nicht im Blick (' + Math.round(r.left - s.left) + '..' + Math.round(r.right - s.left) + ' von ' + Math.round(s.width) + ' px)'; }
  return ''; })()"""

# the assistant's main switch (settings): a row of its own, its text whole and first, bold and dark enough to be read as the row's
# title (not grey), the switch at the row's right end and on the text's line, a click on the text switches it, its "?" outside both
# labels (a tap on it must not switch) -- on every device, light and dark, in either language
MASTER = r"""(() => { const row = document.querySelector('#main .as-master .as-item'); if (!row) return [];
  const bad = [], txt = row.querySelector('label[for="as-enabled"]'), sw = row.querySelector('label.switch'), box = row.closest('.as-list');
  if (!txt || !sw || txt.control !== document.querySelector('#as-enabled')) return ['Text oder Schalter fehlt'];
  const shown = el => el.getClientRects().length && (!el.checkVisibility || el.checkVisibility());
  if (!shown(txt) || !shown(sw)) return ['nicht zu sehen'];
  const r = row.getBoundingClientRect(), a = txt.getBoundingClientRect(), b = sw.querySelector('i').getBoundingClientRect();
  if (txt.scrollWidth > txt.clientWidth + 1 || a.right > r.right || a.left < r.left) bad.push('Text abgeschnitten');
  if (a.right > b.left) bad.push('Text nicht vor dem Schalter');
  if (r.right - b.right > 28) bad.push('Schalter nicht am rechten Rand (' + Math.round(r.right - b.right) + ' px davor)');
  if (Math.abs((a.top + a.bottom) / 2 - (b.top + b.bottom) / 2) > 4) bad.push('Schalter nicht auf der Höhe des Texts');
  const st = getComputedStyle(txt.querySelector('b') || txt);
  if (parseInt(st.fontWeight, 10) < 600) bad.push('Text nicht fett (' + st.fontWeight + ')');
  const rgb = c => (c.match(/[\d.]+/g) || []).map(Number), lum = c => { const v = rgb(c).slice(0, 3).map(x => { x /= 255; return x <= 0.03928 ? x / 12.92 : Math.pow((x + 0.055) / 1.055, 2.4); });
    return 0.2126 * v[0] + 0.7152 * v[1] + 0.0722 * v[2]; };
  const bg = getComputedStyle(box).backgroundColor, fg = st.color;
  if ((rgb(bg)[3] ?? 1) === 1 && (rgb(fg)[3] ?? 1) === 1) { const [x, y] = [lum(fg), lum(bg)].sort((p, q) => q - p), k = (x + 0.05) / (y + 0.05);
    if (k < 7) bad.push('Text zu blass (Kontrast ' + k.toFixed(1) + ')'); }
  const q = row.querySelector('.hq'); if (!q || q.closest('label')) bad.push('„?“ fehlt oder liegt in einem Label');
  return bad; })()"""


def seeds(name):
    """Random worlds: a few on every run (fewer than the money logic's: each is a whole service), at night as many as fit."""
    env = os.environ.get
    got = F.fuzz_seeds(name)
    if not (env("KONTOR_FUZZ_SEED") or env("KONTOR_FUZZ_MINUTES") or env("KONTOR_FUZZ_RANDOM")):
        return itertools.islice(got, 4)
    return got


def at_night():
    return bool(os.environ.get("KONTOR_FUZZ_MINUTES") or os.environ.get("KONTOR_FUZZ_SEED") or os.environ.get("KONTOR_FUZZ_RANDOM"))


def no_nan(text):
    """JSON as a browser reads it: NaN, Infinity are no JSON (JSON.parse fails on them)."""
    def bad(c):
        raise ValueError("%s in JSON" % c)
    return json.loads(text, parse_constant=bad)


def finite(x, at=""):
    """Every number in it finite."""
    if isinstance(x, float):
        assert math.isfinite(x), "%s: %r" % (at, x)
    elif isinstance(x, dict):
        for k, v in x.items():
            finite(v, "%s.%s" % (at, k))
    elif isinstance(x, list):
        for i, v in enumerate(x):
            finite(v, "%s[%d]" % (at, i))


class Running:
    """Kontor on one world: its own data folder, the world's day as today, its MoneyMoney; a sync done, the report built;
    the service on a free port, signed in."""

    def __init__(self, w, http=True):
        self.w = w
        self.dir = tempfile.mkdtemp(prefix="kontor-dw-")
        self.kept = [(m, m.date) for m in DATED] + [(service, None)]
        self._is_running = service.is_running
        day = w.today

        class Today(date):
            @classmethod
            def today(cls):
                return day
        for m in DATED:
            m.date = Today
        service.is_running = lambda: True
        store = F.new_store(self.dir)
        store.save("config.json", w.config(os.path.join(self.dir, "Belege")))
        store.save("state.json", w.state())
        self.app = App(store, self.dir, bridge_factory=w.bridge)
        self.result = self.app.do_run(False, True)
        self.app.rebuild_report(wait=True)
        self.srv = None
        if http:
            self.srv = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(self.app))
            threading.Thread(target=self.srv.serve_forever, daemon=True).start()
            self.base = "http://127.0.0.1:%d" % self.srv.server_address[1]
            self.opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(CookieJar()))
            self.csrf = None
            code, r = self.call("/api/setup", {"password": PASSWORD})
            assert code == 200, r
            self.csrf = r["csrf"]

    def call(self, path, body=None, raw=False):
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(self.base + path, data=data, method="POST" if data is not None else "GET")
        if data is not None:
            req.add_header("Content-Type", "application/json")
        if self.csrf:
            req.add_header("X-CSRF-Token", self.csrf)
        try:
            with self.opener.open(req, timeout=120) as r:
                payload = r.read()
                return r.status, (payload if raw else no_nan(payload.decode() or "{}"))
        except urllib.error.HTTPError as e:
            payload = e.read()
            return e.code, (payload if raw else no_nan(payload.decode() or "{}"))

    def wait_report(self):
        with self.app.rebuild_cv:
            self.app.rebuild_cv.wait_for(lambda: not self.app.rebuild_running and not self.app.rebuild_pending, timeout=120)

    def close(self):
        try:
            self.app.assistant_stop()
        except Exception:
            pass
        if self.srv:
            self.srv.shutdown(); self.srv.server_close()
        for m, d in self.kept:
            if d is not None:
                m.date = d
        service.is_running = self._is_running
        shutil.rmtree(self.dir, ignore_errors=True)


# -- what every world must show -------------------------------------------------------------------------------------------
def check_figures(t, run):
    """The sync and the report: no failure, everything adds up, other currencies apart."""
    w, app = run.w, run.app
    t.assertNotEqual(run.result.get("status"), "error", run.result)
    ds = app.dataset()
    t.assertFalse(ds.get("empty"), "no report")
    no_nan(json.dumps(ds, default=str))
    finite(ds, "dataset")
    names = {a["id"]: a["name"] for a in w.config("")["areas"]}
    t.assertEqual(sorted(ds["area_names"].values()), sorted(names.values()))
    accounts = {a["uuid"]: a for a in w.accounts}
    for key, area in ds["areas"].items():
        at = names.get(key, key)
        t.assertNotIn("error", area, at)
        for m, u in (area.get("cashflow") or {}).get("reconciliation", {}).items():
            for check, why in (("unexplained", "reasons"), ("diff_cash", "reasons_cash")):
                reasons = {g[0] for g in u.get(why) or []}
                t.assertTrue(abs(u[check]) < 0.005 or (reasons and reasons <= {"ue_unterwegs"}), "%s %s: %s=%s %s" % (at, m, check, u[check], u.get(why)))
        # nothing unclear -- but a transfer on its way today (out, not yet in): its booking without a counterpart, as it is
        unclear = {z["row"]: {m: round(v, 2) for m, v in z["amounts"].items() if abs(v) >= 0.005}
                   for sec in (area.get("cashflow") or {}).get("sections") or [] if sec["name"] == "unclear" for z in sec["rows"]}
        expect = {}
        for src, dst, d, x in w.pending:
            if uid_area(w, src) == key:
                row = expect.setdefault("Umbuchung nach %s ohne Gegenbuchung" % w.name_of(dst), {})
                row[d.strftime("%Y-%m")] = round(row.get(d.strftime("%Y-%m"), 0.0) - x, 2)
        t.assertEqual({k: v for k, v in unclear.items() if v}, expect, "%s: unclear" % at)
        # the net worth now: what the area's accounts in euro hold (the stakes Kontor books included; other currencies apart)
        nw = (area.get("balance") or {}).get("net_worth") or {}
        if nw:
            group = w.config("")["areas"][[a["id"] for a in w.config("")["areas"]].index(key)]["accounts"][0].split(" | ")[0]
            mine = members(w, group)
            euro = round(sum(a["balance"][0][0] for a in w.accounts if a["uuid"] in mine and not a["group"] and a["currency"] == "EUR"), 2)
            now = max(m for m in nw if m <= w.today.strftime("%Y-%m"))
            t.assertAlmostEqual(nw[now], euro, 2, "%s: net worth %s" % (at, now))
        check_merged(t, w, area, at)
        check_merged_cashflow(t, area, at)
        check_merged_transactions(t, app, area, at)
        check_merged_no_history(t, run, area, at)
        out = (area.get("balance") or {}).get("outside") or []
        for r in out:
            if accounts.get(r.get("id"), {}).get("currency", "EUR") != "EUR":
                t.assertEqual(r.get("role"), "foreign_currency", r)
                t.assertEqual(r.get("currency"), accounts[r["id"]]["currency"], r)
    # the tax overview: amounts in another currency in no sum (they have categories of their own here), those accounts named
    fx_paths = {p.replace("\\", " / ") for p in D.FX_CATEGORIES}
    for e in (ds.get("tax") or {}).get("entities") or []:
        for y, v in (e.get("years") or {}).items():
            t.assertEqual({c["path"] for c in v.get("categories") or []} & fx_paths, set(), "tax %s %s: another currency added to euros" % (e["name"], y))
        group = next(a["accounts"][0].split(" | ")[0] for a in w.config("")["areas"] if a["id"] == e["uuid"])
        named = sorted(a["name"] for a in w.accounts if a["uuid"] in members(w, group) and not a["group"] and a["currency"] != "EUR" and not a["portfolio"])
        t.assertEqual(sorted(x["account"] for x in e.get("not_converted") or []), named, "tax %s: accounts not converted" % e["name"])
    foreign = [a for a in w.accounts if not a["group"] and a["currency"] != "EUR"]
    if foreign:
        shown = {r.get("id") for area in ds["areas"].values() for r in (area.get("balance") or {}).get("outside") or []}
        t.assertLessEqual({a["uuid"] for a in foreign}, shown, "other currencies apart")
    return ds


def check_merged(t, w, area, at):
    """Accounts shown as one: of each line the accounts of this area, by position (two or more each, an account in one row
    only, in the order of the balance sheet); each month the sum of what its accounts show (unknown where none is known), the
    plan likewise -- and the accounts themselves stay rows of their own (only shown as one)."""
    bal = area.get("balance") or {}
    rows = [r for r in bal.get("rows") or [] if not r.get("group") and not r.get("transit")]
    at_row = {r["id"]: i for i, r in enumerate(rows)}
    proj = {r["id"]: r.get("amounts") or {} for r in (bal.get("projection") or {}).get("rows") or [] if not r.get("group")}
    want, taken = [], set()
    for g in core.shape(w.config(""))["balance"]["merged"]:           # (as saved: an account in the first line only)
        us = [u for u in dict.fromkeys(r.split(" | ")[0] for r in g["accounts"]) if u in at_row and u not in taken]
        roles = sorted({rows[at_row[u]]["role"] for u in us}, key=lambda role: min(at_row[u] for u in us if rows[at_row[u]]["role"] == role))          # (as the balance sheet: not by name)
        for role in roles:
            mine = sorted((u for u in us if rows[at_row[u]]["role"] == role), key=at_row.get)
            if len(mine) > 1:
                taken.update(mine)
                want.append(("m:" + g["id"] + (":" + role if len(roles) > 1 else ""), role, mine))
    got = bal.get("merged") or []
    t.assertEqual([(m["id"], m["role"], m["members"]) for m in got], want, "%s: combined accounts" % at)
    for m in got:
        for key, series in (("amounts", lambda u: rows[at_row[u]].get("amounts") or {}), ("plan", lambda u: proj.get(u) or {})):
            months = {k for u in m["members"] for k in series(u)}
            t.assertEqual(set(m[key]), months, "%s %s: months of %s" % (at, m["id"], key))
            for k in months:
                known = [series(u)[k] for u in m["members"] if series(u).get(k) is not None]
                if known:
                    t.assertAlmostEqual(m[key][k], round(sum(known), 2), 2, "%s %s %s %s" % (at, m["id"], key, k))
                else:
                    t.assertIsNone(m[key][k], "%s %s %s %s: unknown" % (at, m["id"], key, k))


def check_merged_cashflow(t, area, at):
    """Accounts shown as one in the cash flow and planning (report.merged_cashflow): every row that is the own of an account
    of a combination (report.MERGE_KINDS) in exactly one of its lines, with the rows of the same kind and label of the same
    combination (in investing and financing: of the same group), the rows themselves as they are; no other row in one."""
    import report
    combo = {u: m["id"] for m in (area.get("balance") or {}).get("merged") or [] for u in m["members"]}
    secs = {s["name"]: {z["row"]: z for z in s["rows"]} for s in (area.get("cashflow") or {}).get("sections") or []}
    seen = {}
    for m in (area.get("cashflow") or {}).get("merged") or []:
        t.assertTrue(m["members"], "%s %s: a line without rows" % (at, m["id"]))
        for r in m["members"]:
            z = secs[m["section"]][r]
            t.assertNotIn((m["section"], r), seen, "%s: %s in two lines" % (at, r))
            seen[(m["section"], r)] = m["id"]
            t.assertEqual((combo.get(z.get("account")), z["kind"], (z.get("lbl") or [None])[0]), (m["combo"], m["kind"], m["lbl"]), "%s %s: %s" % (at, m["id"], r))
            t.assertEqual(None if m["section"] == "valuation" else z["group"], m["group"], "%s %s: group of %s" % (at, m["id"], r))
    for name, rows in secs.items():
        for r, z in rows.items():
            own = z.get("account") in combo and (z.get("lbl") or [None])[0] in report.MERGE_KINDS.get(z["kind"], ())
            t.assertEqual((name, r) in seen, own, "%s: %s %s %s" % (at, name, r, "not shown as one" if own else "shown as one"))
    lines = {}
    for (name, r), i in seen.items():
        lines.setdefault(i, set()).add(name)
    t.assertTrue(all(len(v) == 1 for v in lines.values()), "%s: one line in two sections" % at)


def check_merged_transactions(t, app, area, at):
    """Accounts combined in the account menu of Umsätze & Belege ("m:<id>,<id>", as the balance sheet shows them): the bookings
    of all of them; their balance together after each booking -- where each of them has one and all in one currency --, from
    the sum of today's balances backwards over all their bookings, to the cent."""
    L = app.ledger.accounts
    for m in (area.get("balance") or {}).get("merged") or []:
        ref = "m:" + ",".join(m["members"])
        hits = service.filter_transactions(app, {"account": ref})[0]
        each = [x["id"] for u in m["members"] for x in service.filter_transactions(app, {"account": u})[0]]
        t.assertEqual(sorted(x["id"] for x in hits), sorted(each), "%s %s: bookings" % (at, m["id"]))
        run = service.running_balances(app, ref)
        one = all(service.running_balances(app, u) is not None for u in m["members"]) and len({(L[u].currency or "EUR").upper() for u in m["members"]}) == 1
        t.assertEqual(run is not None, one, "%s %s: balance column" % (at, m["id"]))
        txs = sorted((x for u in m["members"] for x in app.ledger.transactions(u)), key=lambda x: (x.booking_date, x.id), reverse=True)
        if run and txs:
            t.assertAlmostEqual(run[txs[0].id], round(sum(round(L[u].balance, 2) for u in m["members"]), 2), 2, "%s %s: today" % (at, m["id"]))
            for a, b in zip(txs, txs[1:]):
                t.assertAlmostEqual(run[b.id], round(run[a.id] - a.amount, 2), 2, "%s %s: after %s" % (at, m["id"], a.id))


def check_merged_no_history(t, run, area, at):
    """Accounts shown as one are only their sum (3.18.181): no history is shown for the combination, none entered for it,
    none imported into it -- by its id or by a mapping --, and none ever stored under its id; its accounts keep theirs."""
    import urllib.parse
    for m in (area.get("balance") or {}).get("merged") or []:
        q = urllib.parse.quote(m["id"])
        t.assertEqual(run.call("/api/history?account=" + q)[0], 400, "%s %s: history shown" % (at, m["id"]))
        t.assertEqual(run.call("/api/history", {"account": m["id"], "amounts": {"2020-01": 1.0}, "wait": True})[0], 400, "%s %s: entered" % (at, m["id"]))
        t.assertEqual(run.call("/api/history/import", {"account": m["id"], "csv": "Datum;Saldo\n31.01.2020;1,00\n", "take_over": True})[0], 400, at)
        code, r = run.call("/api/history/import", {"csv": "Datum;Konto;Saldo\n31.01.2020;Zusammen;1,00\n", "assignment": {"Zusammen": m["id"] + " | x"}, "take_over": True, "wait": True})
        t.assertEqual((code, r.get("taken_over")), (200, 0), "%s %s: imported" % (at, m["id"]))
        t.assertEqual(run.call("/api/history?account=" + urllib.parse.quote(m["members"][0]))[0], 200, at)
    st = run.app.store.load("state.json", {}) or {}
    t.assertFalse([u for u in (st.get("history") or {}) if str(u).startswith("m:")], "%s: a combination stored" % at)


def uid_area(w, key):
    """The area (its id) an account of the world is in."""
    for a in w.config("")["areas"]:
        if D.uid(key) in members(w, a["accounts"][0].split(" | ")[0]):
            return a["id"]
    return None


def members(w, group_uuid):
    """The accounts under a group (MoneyMoney's order and indentation)."""
    out, inside, level = set(), False, 0
    for a in w.accounts:
        if a["uuid"] == group_uuid:
            inside, level = True, a["indentation"]
            continue
        if inside:
            if a["indentation"] <= level:
                break
            out.add(a["uuid"])
    return out


def get_requests(w, ds):
    """Every request the pages read with (GET), for this world."""
    year = str(w.today.year)
    out = ["/api/status", "/api/status?fresh=1", "/api/dataset", "/api/config", "/api/accounts", "/api/categories",
           "/api/reminders", "/api/deadlines", "/api/sync", "/api/runs", "/api/log", "/api/actions", "/api/receipts?files=1", "/api/assistant/status", "/api/assistant/chats",
           "/api/assistant/changes", "/api/help", "/api/categories/proposals", "/api/categories/written", "/api/categories/positions",
           "/api/categories/unassigned?min=", "/api/categories/unassigned?year=%s&min=" % year, "/api/offline/verifier", "/api/timemachine", "/api/python", "/api/accounting",
           "/api/transactions", "/api/transactions?limit=5000", "/api/transactions?q=" + urllib.parse.quote(D.LONG_WORD[:20]),
           "/api/transactions?q=" + urllib.parse.quote("99.999.999,99"), "/api/package/export",
           "/api/categories/outcome?wait=1&ids=" + ",".join([str(x["id"]) for x in w.txs[:3]] + ["1", "987654321"])]
    for key in ds.get("areas") or {}:
        q = urllib.parse.quote(key)
        out += ["/api/transactions?year=%s&uncategorized=1&limit=1&entity=%s" % (year, q),
                "/api/transactions?year=%s&without_receipt=1&direction=out&limit=1&entity=%s" % (year, q)]
        for kind in ("balance", "cashflow", "planning", "tax", "transactions", "holdings", "accounts"):
            out.append("/api/export/%s.xlsx?area=%s" % (kind, q))
        out.append("/api/export/cashflow.xlsx?area=%s&mode=years" % q)
        if ((ds.get("area_info") or {}).get(key) or {}).get("kind") != "private":
            out += ["/api/accounting/statement?area=" + q, "/api/accounting/figures?area=" + q, "/api/accounting/figures?area=%s&span=12" % q, "/api/accounting/beside?area=" + q]
    for a in w.accounts:
        if not a["group"]:
            out.append("/api/history?account=" + urllib.parse.quote(a["uuid"]))
    return out


def check_saving_targets(t, run, ds):
    """Money that arrives as a booking on none of your accounts (Cashflow-Positionen, "Umschichtungen ohne Gegenbuchung"), in
    every world: the accounts to choose from are the area's assets -- never a bank account or a loan, where money arrives as a
    booking --, each recipient says how many of his payments went nobody knows where (never more than he has, their categories
    among his), whoever has an account has one of those to choose from, and "no account in MoneyMoney" can be set for a
    whole category: the category's payments are then open nowhere, and taking it back leaves the settings as they were."""
    code, r = run.call("/api/accounts")
    t.assertEqual(code, 200, r)
    kind = {a["uuid"]: a for a in r["accounts"]}
    asset = lambda u: u in kind and not kind[u].get("group") and (kind[u].get("depot") or kind[u].get("role") in ("securities", "term_investments", "real_estate", "participations", "tangibles", "other"))
    saving = set()
    for area, d in (ds.get("areas") or {}).items():
        cf = d.get("cashflow") or {}
        for u in cf.get("saving_targets") or []:
            t.assertTrue(asset(u), "%s: an account to choose that takes no money: %s" % (area, kind.get(u)))
        for a in cf.get("saving_recipients") or []:
            t.assertTrue(0 <= a["open"] <= a["count"] and set(a["open_categories"]) <= set(a["categories"]), "%s: %s" % (area, a))
            if a["how"] != "mixed":
                t.assertEqual(a["open"], a["count"] if a["how"] == "" else 0, "%s: %s" % (area, a))
            if a["target"]:
                t.assertIn(a["target"], cf.get("saving_targets") or [], "%s: %s" % (area, a))
            t.assertTrue(a["chosen"] in ("", "external") or a["chosen"] in kind, "%s: the choice the report counted is no account: %s" % (area, a))
            saving.update(a["categories"])
    code, r = run.call("/api/categories/positions")
    t.assertEqual(code, 200, r)
    mine = sorted(c["path"] for c in r["categories"] if c["path"] in saving and (c["own"] or c["proposal"]) == "saving")[:1]
    listed = lambda: {area: (d.get("cashflow") or {}).get("saving_recipients") or [] for area, d in (run.app.dataset().get("areas") or {}).items()}
    rests = lambda: {(area, mk) for area, d in (run.app.dataset().get("areas") or {}).items()
                     for mk, u in ((d.get("cashflow") or {}).get("reconciliation") or {}).items() if any(g[0] == "ue_rest" for g in u["reasons"] + u["reasons_cash"])}
    before, rest0 = listed(), rests()
    for path in mine:                                    # one saving category of the world: no account in MoneyMoney, and back
        was = next(c["account"] for c in r["categories"] if c["path"] == path)
        code, got = run.call("/api/categories/positions", {"accounts": {path: "external"}})
        t.assertEqual(code, 200, got)
        run.app.rebuild_report(wait=True, grund="test")
        under = lambda c: c == path or c.startswith(path + " / ")
        for area, recs in listed().items():
            for a in recs:
                t.assertFalse([c for c in a["open_categories"] if under(c)], "%s: open though %r has no account in MoneyMoney: %s" % (area, path, a))
        t.assertLessEqual(rests(), rest0, "a rest in the check with %r set to no account" % path)
        code, got = run.call("/api/categories/positions", {"accounts": {path: was}})
        t.assertEqual(code, 200, got)
        run.app.rebuild_report(wait=True, grund="test")
        t.assertEqual(listed(), before, "taking it back for %r left the list changed" % path)


def check_group_choices(t, run):
    """A position chosen for a group (it has no transactions of its own) is chosen for every category in it, whatever these say
    themselves: the figures are those of the same position chosen for each, and the positions page names the group as the one that
    counts; back to "per subcategory", everything is as before -- also what the categories had of their own. For an investment's
    branch, or above it, income or a cost rules none of its levels."""
    import report
    from model import norm_cat
    rows = lambda: {c["path"]: c for c in run.call("/api/categories/positions")[1]["categories"]}
    figures = lambda: json.dumps([{a: (d.get("cashflow") or {}).get("sections") for a, d in (run.app.dataset().get("areas") or {}).items()},
                                  run.app.dataset().get("tax")], sort_keys=True, default=str)
    was, kept = rows(), copy.deepcopy((run.app.config.get("cashflow") or {}).get("positions") or {})
    rnd = random.Random("groups %d %s" % (len(was), run.w.label))
    within = lambda g: [p for p in was if p.startswith(g + " / ")]
    groups = sorted(p for p, c in was.items() if within(p) and not c["count"] and any(was[q]["count"] for q in within(p)) and not c["by"])
    if not groups:
        return

    def choose(positions):
        code, got = run.call("/api/categories/positions", {"positions": positions, "wait": True})
        t.assertEqual(code, 200, got)
    before, plain = figures(), lambda k: report.plain_choice(k)
    for g in rnd.sample(groups, min(2 if at_night() else 1, len(groups))):
        kids = within(g)
        k = rnd.choice(["living", "saving", "ignore", "transfer", "taxes", "other_income", "operations"])
        some = {q: rnd.choice(["housing", "transfer", "other_expenses"]) for q in rnd.sample(kids, min(len(kids), 2))}
        choose(some); own, before_g = figures(), rows()
        choose({g: k}); now, got = rows(), figures()
        free = {q for q in kids if plain(k) and now[q]["branch_levels"] >= len(g.split(" / "))}          # (an investment's levels)
        for q in kids:
            t.assertEqual(now[q]["by"], before_g[q]["by"] if q in free else g, (g, k, q)); t.assertEqual(now[q]["own"], some.get(q, was[q]["own"]), (g, k, q))
            if q not in free:
                t.assertEqual(now[q]["counts"], k, (g, k, q))
        if not free:                                     # the same chosen for each category itself, none for a group
            choose(dict({q: "" for q in kids if q in some or was[q]["own"]}, **{g: ""}))
            choose({q: k for q in kids if was[q]["count"]})
            t.assertEqual(figures(), got, "%s chosen for the group %s: other figures than chosen for each category in it" % (k, g))
            choose(dict({q: some.get(q) or was[q]["own"] or "" for q in kids}, **{g: k}))
            t.assertEqual(figures(), got, "%s: what its categories say themselves counts beside the group's" % g)
        choose({g: was[g]["own"] or ""})
        t.assertEqual(figures(), own, "the group %s back to each on its own: other figures than before" % g)
        choose({q: was[q]["own"] or "" for q in kids})
        t.assertEqual(figures(), before, "all taken back below %s: other figures than before" % g)
    t.assertEqual((run.app.config.get("cashflow") or {}).get("positions") or {}, {norm_cat(p): v for p, v in kept.items()} if kept else {})


def check_investment_links(t, run):
    """Investitionen: what counts for an investment is only what was linked -- a property's category (a suggestion by a word of
    its name never counts), an equity stake's categories by their target account. The positions page names the investment of
    every category below such a branch and of no other (also one of an investment you set up, a property's further one); a property
    unlinked no longer counts its category, and linked again the figures are as before; a category whose target account is a
    stake counts for it, taken away the list is as before."""
    from model import norm_cat
    code, r = run.call("/api/categories/positions")
    t.assertEqual(code, 200, r)
    rows = {c["path"]: c for c in r["categories"]}
    roots = {p for p, c in rows.items() if c.get("investment_root")}
    for p, c in rows.items():
        t.assertIn(c.get("side"), ("in", "out"), p)
        t.assertIn(c.get("buy"), ("price", "costs", "improvement", ""), p)
        t.assertEqual(bool(c.get("investment")), any(p == q or p.startswith(q + " / ") for q in roots), "an investment without its branch: %s" % c)
    cfg = run.app.config
    for x in (cfg.get("real_estate") or []) + (cfg.get("investments") or []):     # what you linked, each a branch named by its investment
        for cat in [norm_cat(str(c or "")) for c in [x.get("category")] + list(x.get("categories") or [])]:
            if cat in rows:
                t.assertTrue(rows[cat]["investment_root"], "a category of an investment is no branch on the positions page: %s" % cat)
    cash = lambda: {a: [(z["row"], z.get("property_name"), z["amounts"]) for sec in (d.get("cashflow") or {}).get("sections") or [] for z in sec.get("rows") or []]
                    for a, d in (run.app.dataset().get("areas") or {}).items()}
    one = next((im for im in cfg.get("real_estate") or [] if im.get("category")), None)
    if one:                                              # unlinked: none of its rows; linked again: as before
        before = cash()
        code, got = run.call("/api/properties", {"action": "update", "id": one["id"], "category": "", "wait": True})
        t.assertEqual(code, 200, got)
        cat = norm_cat(str(one["category"]))             # (its rows may stay: rent without a category is estimated for it)
        x = next(x for x in run.app.dataset().get("investments") or [] if x.get("property") == one["id"])
        t.assertNotIn(cat, x["categories"], "a property without a category still counts what it had")
        code, r2 = run.call("/api/categories/positions")
        t.assertFalse([c for c in r2["categories"] if c["path"] == cat and c.get("investment_root")], "its old category is still its branch")
        im = next(x for x in run.app.dataset().get("real_estate") or [] if x["id"] == one["id"])
        t.assertFalse(im.get("category"), "a suggestion counted as the property's category: %s" % im)
        code, got = run.call("/api/properties", {"action": "update", "id": one["id"], "category": one["category"], "wait": True})
        t.assertEqual(code, 200, got)
        t.assertEqual(cash(), before, "the property linked again: other figures than before")
    invs = lambda: [(x["id"], sorted(x["categories"]), x["lines"]) for x in run.app.dataset().get("investments") or []]
    stake = next((x for x in run.app.dataset().get("investments") or [] if x["id"].startswith("account:")), None)   # (a participation by itself)
    free = sorted(p for p, c in rows.items() if c["count"] and not c.get("investment") and not c.get("account"))
    if stake and free:                                   # a category with the stake as its target account, then taken away
        before, cat = invs(), free[len(free) // 2]
        code, got = run.call("/api/categories/positions", {"accounts": {cat: stake["account"]}, "wait": True})
        t.assertEqual(code, 200, got)
        now = next(x for x in run.app.dataset().get("investments") or [] if x["id"] == stake["id"])
        t.assertIn(cat, now["categories"], "a category added to a stake does not count for it")
        code, r2 = run.call("/api/categories/positions")
        t.assertEqual(next(c for c in r2["categories"] if c["path"] == cat).get("investment"), now["name"], "the positions page does not name the stake")
        code, got = run.call("/api/categories/positions", {"accounts": {cat: ""}, "wait": True})
        t.assertEqual(code, 200, got)
        t.assertEqual(invs(), before, "a category taken away from a stake: the investments not as before")


def check_company_values(t, run, ds):
    """What each company is worth (Investitionen, Buchungsregeln): by the method set for it, every line adding up to the next sum
    and to your share, to the cent -- or unknown with a reason; the bookings named for it have no category; the rules page
    shows the value its rule books."""
    cfg, ids = run.app.config, {x.id: x for x in run.app.ledger.txs}
    how = {str(c["area"]): (c.get("valuation") or {}).get("method", "area") for c in cfg.get("companies") or [] if c.get("participation")}
    code, pv = run.call("/api/rules/preview", {"config": copy.deepcopy(cfg)})
    t.assertEqual(code, 200, pv)
    soll = {p["area"]: p["soll"] for p in pv["preview"] if p["kind"] == "participation"}
    for values in (ds["valuations"], pv["values"]):
        finite(values, "valuations")
        for area, d in values.items():
            t.assertEqual((d["area"], d["method"]), (area, how[area]))
            adds_up(t, d)
            t.assertTrue(all(ids[x].category_path == "" for x in d["ids"] if x > 0), area)
            t.assertTrue(all(valuation.text(r) != r[0] for r in d["unknown"] + d["notes"] + [x["lbl"] for x in d["lines"] if x.get("lbl")]), d)
    for area, d in pv["values"].items():
        t.assertEqual(soll[area], d["target"], area)


def check_after_tax(t, run):
    """A property with an active calculation has its account after tax: each year's tax is its result in the tax overview (its
    area, its object: the last level of its linked branch, wherever that stands) at the calculation's rate, a loss saving tax -- in a
    year with other partners, shares or rates than today's each part at that partner's (42 % where none is given); the
    result after it the result plus the tax, the return after tax unknown where the result is. Without a rate, none of it."""
    from model import norm_cat
    d = run.app.dataset()
    tax = d.get("tax") or {}
    calc = {im["id"]: (im.get("figures") or {}).get("tax_rate") for im in d.get("real_estate") or []}
    for x in d.get("investments") or []:
        if x.get("kind") != "property":
            t.assertNotIn("tax", x, x["name"])
            continue
        im = next(p for p in run.app.config.get("real_estate") or [] if p.get("id") == x["property"])
        obj = norm_cat(str(im.get("category") or "")).split(" / ")[-1]
        rate = calc.get(x["property"])
        ent = next((e for e in tax.get("entities") or [] if str(e["uuid"]) == x["area"]), None)
        if rate is None or not obj or ent is None:
            t.assertNotIn("tax", x, x["name"])
            continue
        t.assertTrue(0 <= rate <= 1, rate)
        first = (x.get("first") or "")[:4]
        want = {}
        for y, yd in ent["years"].items():
            o = (yd.get("properties_list") or {}).get(obj)
            v = round(-o["result"] * rate, 2) if o else 0.0
            if o and o.get("among") and not core.own_partners(im) and y in x["years"] and not (first and y < first):
                parts = [round(-p["amount"] * (42.0 if p["rate"] is None else p["rate"]) / 100, 2) for p in o["among"]]
                t.assertAlmostEqual(sum(p["amount"] for p in o["among"]), o["result"], 2, "the partners' parts are not the result")
                got = x["tax"]["years"].get(y, 0.0)
                t.assertAlmostEqual(got, sum(parts), delta=0.011 * len(parts))          # (each part rounded for itself, half a cent either way)
                v = got
            if abs(v) >= 0.005 and y in x["years"] and not (first and y < first):
                want[y] = v
        t.assertEqual(x["tax"]["years"], want, x["name"])
        t.assertAlmostEqual(x["tax"]["total"], sum(want.values()), 2)
        if x["result"] is None:
            t.assertEqual((x["result_after_tax"], x["irr_after_tax"]), (None, None))
        else:
            t.assertAlmostEqual(x["result_after_tax"], x["result"] + x["tax"]["total"], 2)


def check_property_years(t, run):
    """Each property's account by year (its tab Rechnung) on this world: to the cent the tax overview's result, its investment
    account's cash, worth and debt and its calculation's plan (test_worlds.check_years) -- an object two properties of an area
    share is said and not known; its Excel holds the same years and figures."""
    from model import norm_cat
    d = run.app.dataset()
    config = run.app.config
    calcs = core.immo_results(config, run.w.today)
    props = config.get("real_estate") or []
    name = lambda im: (norm_cat(str(im.get("category") or "")).split(" / ")[-1] or im.get("name"), str(im.get("area") or ""))
    for im, e in zip(props, d.get("real_estate") or []):
        inv = next(x for x in d["investments"] if x["id"] == "property:%s" % im["id"])
        shared = sum(1 for x in props if name(x) == name(im)) > 1
        ent = next((x for x in (d.get("tax") or {}).get("entities") or [] if str(x["uuid"]) == inv["area"]), None) or {"years": {}}
        obj = {} if shared else {y: v["properties_list"][name(im)[0]] for y, v in ent["years"].items() if name(im)[0] in (v.get("properties_list") or {})}
        calc = calcs.get(str(im["id"]))
        calc = calc if calc and "error" not in calc else None
        if core.own_partners(im):                              # (its own list of partners: every year is taxed by it)
            obj = {y: {k: v for k, v in o.items() if k != "among"} for y, o in obj.items()}
        t.assertIn("account", e, im["name"])
        t.assertEqual("shared" in {h["kind"] for h in e["account"]["hints"]}, shared, im["name"])
        test_worlds.check_years(t, e["account"], inv, obj, calc, im["name"], None if shared or calc is None else calc["figures"]["tax_rate"])
        test_worlds.check_years_excel(t, e["account"], im["name"])


def check_vat_planned_once(t, run):
    """The VAT in what each property's rows of the cash flow were paid, as the report keeps it, reckoned here from the bookings behind
    them; and planned by its calculation (net), rent and costs get it back where payments of VAT are planned -- by as much on
    average as was in them, growing as the payments --, else they stay the calculation's."""
    import report
    app, cfg = run.app, run.app.config
    kept, txs = app.store.load("cf-ids.json", {}) or {}, {x.id: x for x in app.ledger.txs}
    calcs = core.immo_results(cfg, run.w.today)
    taken_in = dict(cfg, real_estate=[dict(im, in_planning=True) for im in cfg.get("real_estate") or []])
    for aid, d in (app.dataset().get("areas") or {}).items():
        files, mine = vat_mod.settings(cfg, aid) is not None, []
        for s in (d.get("cashflow") or {}).get("sections") or []:
            for z in s["rows"]:
                want = {}
                for mk, ids in ((kept.get(aid) or {}).get(s["name"] + "\u001f" + z["row"]) or {}).items() if files and z.get("property_name") else ():
                    held = 0
                    for x in (txs[i] for i in ids if i in txs):
                        rate = vat_mod.rate_in(cfg, aid, x, core.norm_cat(x.category_path), s["name"] == "income") or 0
                        held += round(x.amount * 100) - round(round(x.amount / (100 + rate) * 100, 2) * 100)
                    if held:
                        want[mk] = held / 100.0
                t.assertEqual({mk: round(v, 2) for mk, v in (z.get("vat_in") or {}).items()}, want, (aid, z["row"]))
                if z.get("property_name"):
                    mine.append((s["name"], z["row"]))
        if not mine:
            continue
        plan, got = {"horizon_months": 12, "inflation_percent_pa": 2}, []
        for with_vat in (True, False):
            b = copy.deepcopy(d)
            for s in b["cashflow"]["sections"]:
                for z in s["rows"]:
                    if not with_vat:
                        z.pop("vat_in", None)
            report.apply_plan(b, plan, cfg, immo=core.immo_for_plan(taken_in, aid, calcs), ledger_resolve=app.ledger.resolve)
            got.append((b, {(s["name"], z["row"]): z for s in b["cashflow"]["sections"] for z in s["rows"]}))
        (b, new), (_, old) = got
        passed = any(any(z["plan"]["amounts"].values()) for z in new.values() if (z.get("lbl") or [""])[0] == "pos_vat" and z.get("plan"))
        window = [mk for mk in b["months"] if mk < b["actual_until"]][-12:]
        for k in mine:
            if new[k]["plan"]["method"] != "property":
                continue
            each = sum((new[k].get("vat_in") or {}).get(mk, 0.0) for mk in window) / len(window) if window and passed else 0.0
            for i, mk in enumerate(b["plan_months"]):
                t.assertAlmostEqual(new[k]["plan"]["amounts"][mk] - old[k]["plan"]["amounts"][mk], each * 1.02 ** ((i + 1) / 12.0), delta=0.011, msg=(aid, k, mk))
            t.assertEqual(bool(new[k]["plan"].get("vat")), abs(each) >= 0.005, (aid, k))


def check_made(t, run):
    """What Kontor made in MoneyMoney: every order holds the same bookings, in their order, and all that carry its mark; and of any of
    them gone from MoneyMoney exactly those count as deleted (made.look) -- none where its account is not in the read, none when the
    newest payments of the banks are gone with them (an older database restored)."""
    led, lists = run.app.ledger, []
    mine = sorted((x.account_uuid, x.booking_date.isoformat(), round(x.amount * 100)) for x in led.txs if own_marks(x))
    for by in ("date", "created"):
        for way in ("desc", "asc"):
            code, r = run.call("/api/runs?sort=%s&dir=%s" % (by, way))
            t.assertEqual((code, r["created_n"], len(r["created_at"])), (200, len(mine), min(500, len(mine))))
            at = [x[by] for x in r["created_at"]]
            t.assertEqual(at, sorted(at, reverse=way == "desc"), "not in the order asked for: %s %s" % (by, way))
            lists.append(sorted((x["account_id"], x["date"], round(x["amount"] * 100)) for x in r["created_at"]))
    if len(mine) <= 500:
        t.assertEqual(lists, [mine] * 4, "sorted, other bookings")
    doc, gone = made.look(None, led)
    t.assertEqual((gone, made.look(doc, led)), ([], (doc, [])), "looked at twice, something counts as deleted")
    keys = made.in_moneymoney(led)
    if not keys:
        return
    rnd = random.Random(len(led.txs))
    off = set(rnd.sample(sorted(keys), rnd.randint(1, len(keys))))
    marks = {tuple(k.split("|")) for k in off}
    left = [x for x in led.txs if not any((x.account_uuid, m) in marks for m in marks_in(x.purpose))]
    new, gone = made.look(doc, Ledger(led.accounts, left))
    t.assertEqual({e["key"] for e in gone}, off, "not exactly what was deleted")
    t.assertEqual(set(made.items(new)), set(keys) - off)
    acc = min(off).partition("|")[0]
    part = Ledger({u: a for u, a in led.accounts.items() if u != acc}, [x for x in left if x.account_uuid != acc])
    if acc not in {x[1] for x in doc.get("top") or []}:
        t.assertEqual({e["key"] for e in made.look(doc, part)[1]}, {k for k in off if k.partition("|")[0] != acc}, "an account not read, its bookings deleted")
    if doc.get("top"):
        cut = min(x[0] for x in doc["top"])
        t.assertEqual(made.look(doc, Ledger(led.accounts, [x for x in led.txs if 0 < x.id < cut]))[1], [], "an older database, something deleted")


def check_requests(t, run, ds):
    for path in get_requests(run.w, ds):
        raw = "/export/" in path or "/package/" in path
        code, body = run.call(path, raw=raw)
        t.assertEqual(code, 200, "%s: %s" % (path, body if not raw else body[:300]))
        if raw:
            t.assertGreater(len(body), 100, path)
        else:
            finite(body, path)
            t.assertEqual(D.old_names(json.dumps(body, ensure_ascii=False)), [], "%s: an account renamed since by its old name" % path)
    # the status (asked every second while a sync runs): of the bookings waiting only their number -- the bookings themselves
    # with Auto-Buchungen (/api/runs), as many as the status says
    st, lr = run.call("/api/status")[1], (run.call("/api/runs")[1].get("last_run") or {})
    for key in ("last_run", "last_result"):
        if isinstance(st.get(key), dict):
            t.assertNotIn("proposals", st[key], key)
    if isinstance(st.get("last_run"), dict) and "proposals" in lr:
        t.assertEqual(st["last_run"]["proposals_n"], len(lr["proposals"]))
    check_made(t, run)
    # transactions: each in its account's currency, the sum in euros only, other currencies apart
    cur = {a["uuid"]: a["currency"] for a in run.w.accounts}
    code, r = run.call("/api/transactions?limit=5000")
    for x in r["transactions"]:
        t.assertEqual(x.get("currency"), None if cur[x["account"]] == "EUR" else cur[x["account"]], x)
    if r["hits"] == len(r["transactions"]):
        t.assertAlmostEqual(r["sum"], round(sum(x["amount"] for x in r["transactions"] if not x.get("currency")), 2), 2)
        other = {}
        for x in r["transactions"]:
            if x.get("currency"):
                other[x["currency"]] = round(other.get(x["currency"], 0.0) + x["amount"], 2)
        t.assertEqual({k: round(v, 2) for k, v in r["sum_other"].items()}, other)
    # to assign: another currency in a group of its own, its sum in it
    by_name = {}
    for a in run.w.accounts:
        by_name.setdefault(a["name"], set()).add(a["currency"])
    code, r = run.call("/api/categories/unassigned?year=%d&min=" % run.w.today.year)
    for g in r.get("groups") or []:
        for x in g["transactions"]:
            t.assertEqual(by_name.get(x["account"], {"EUR"}), {g.get("currency", "EUR")}, "a group mixes currencies: %s" % g["name"])
    code, r = run.call("/api/categories")
    fx_paths = {p.replace("\\", " / ") for p in D.FX_CATEGORIES}
    for c in r.get("categories") or []:
        if str(c.get("path") or "").replace("\\", " / ") in fx_paths:
            t.assertFalse(c.get("sum_12m"), "a category of another currency summed in euros: %s" % c)
    check_category_tree(t, run, r.get("categories") or [])
    check_transaction_list(t, run)
    check_quick_find(t, run)
    check_saving_targets(t, run, ds)
    check_doubt_groups(t, run)
    check_investment_links(t, run)
    check_group_choices(t, run)
    check_after_tax(t, run)
    check_company_values(t, run, ds)
    check_property_years(t, run)
    check_vat_planned_once(t, run)
    # what the pages ask with a body (reading only)
    for path, body in (("/api/report", {}), ("/api/rules/preview", {"config": {}}), ("/api/categories/areas", {"without": [], "wait": True}),
                       ("/api/categories/areas", {"period": {"from": "", "to": ""}, "wait": True})):
        code, r = run.call(path, body)
        t.assertIn(code, (200, 202), "%s: %s" % (path, r))


def check_doubt_groups(t, run):
    """Kategorisieren -> Auffällig on this world: a group holds only what is alike -- the same IBAN and the same name (as Kontor
    reads names: case, digits and signs aside), the same category in one currency; every transaction in one group only; each
    group's count and sum are those of its transactions, to the cent."""
    from categorize import norm_name, purpose_key
    code, r = run.call("/api/categories/doubts")
    t.assertEqual(code, 200, r)
    finite(r, "/api/categories/doubts")
    rows = {x["id"]: x for x in run.call("/api/transactions?limit=100000&extra=counter_iban")[1]["transactions"]}
    seen = set()
    for g in r["groups"]:
        ids = list(g["ids"])
        t.assertFalse(seen & set(ids), "a transaction in two groups: %s" % g["key"])
        seen |= set(ids)
        t.assertEqual((g["count"], len(set(ids))), (len(ids), len(ids)), g["key"])
        if len(g["transactions"]) == len(ids):
            t.assertEqual(sorted(x["id"] for x in g["transactions"]), sorted(ids), g["key"])
            t.assertEqual(int(round(g["sum"] * 100)), sum(int(round(x["amount"] * 100)) for x in g["transactions"]), g["key"])
        mine = [rows[i] for i in ids if i in rows]
        if all(len(x["name"]) < 80 and len(x["purpose"]) < 140 for x in mine):       # (the list gives names and purposes shortened)
            who = {((x.get("counter_iban") or "").replace(" ", "").upper(), norm_name(x["name"]) or purpose_key(x["purpose"], 4)) for x in mine}
            t.assertLessEqual(len(who), 1, "a group of transactions with other IBANs or names: %s" % sorted(who))
        t.assertLessEqual(len({x.get("currency") for x in mine}), 1, g["key"])
        t.assertTrue(all(x.get("currency") == g.get("currency") for x in mine), g["key"])
    if len(r["groups"]) == r["groups_total"]:
        t.assertEqual(r["count"], sum(g["count"] for g in r["groups"]))


def check_category_tree(t, run, mine):
    """Kontor's categories as MoneyMoney's tree, whatever their names hold (" / " or "\u203a" within a name, Kontor's marks between
    levels: one category at its level, under its name -- read as mm_bridge.as_read reads it): the list, and the positions page
    (Konten & Regeln -> Cashflow-Positionen), each at the level MoneyMoney gives it."""
    from mm_bridge import as_read
    from model import norm_cat
    t.assertEqual([(c.get("name"), c.get("depth")) for c in mine], [(as_read(c["name"]), c["indentation"]) for c in run.w.categories()],
                  "the categories are not MoneyMoney's tree")
    depth = {}
    for c in mine:
        parts = norm_cat(str(c.get("path") or "")).split(" / ")
        t.assertEqual((len(parts), parts[-1]), (c["depth"] + 1, str(c["name"]).strip()), "a category at another level than in MoneyMoney: %s" % c)
        depth[norm_cat(c["path"])] = c["depth"]
    code, r = run.call("/api/categories/positions")
    rows = r.get("categories") or []
    for p in rows:
        if p["path"] in depth:
            t.assertEqual((p["depth"], p["name"]), (depth[p["path"]], p["path"].split(" / ")[-1]), "positions: a category at another level: %s" % p["path"])
    # every category of MoneyMoney, in its order -- also one without bookings yet (its position chosen before the first); after
    # them only those with bookings MoneyMoney no longer lists
    want = list(dict.fromkeys(norm_cat(str(c.get("path") or "")) for c in mine if not c.get("default")))
    t.assertEqual([p["path"] for p in rows][:len(want)], want, "positions: not every category of MoneyMoney, or not in its order")
    t.assertTrue(all(p["count_all"] for p in rows[len(want):]), "positions: a category MoneyMoney does not list, without bookings")
    folders = {p["path"].rsplit(" / ", 1)[0] for p in rows if " / " in p["path"]}
    for p in rows:
        if not p["count_all"]:                   # none yet: no figures; Kontor's proposal by its name, unless it is a folder
            t.assertEqual((p["count"], p["sum_12m"], p["proposal_also"]), (0, 0.0, []), p)
            t.assertEqual(bool(p["proposal"]), p["path"] not in folders, "positions: the proposal of one without bookings: %s" % p)
    t.assertEqual(run.w.not_in_mm, [], "sent to MoneyMoney as a category it has no such (only its own id, name or path go there)")
    check_positions_twelve(t, run, rows)


def check_positions_twelve(t, run, rows):
    """Cashflow-Positionen, the last 12 months: what came in and what went out, each booking by its sign -- the two add up to the
    sum to the cent, a parent holds its subcategories, and each figure is the sum of the bookings a click on it lists (income:
    from 0, expenses: up to 0; as counted there, in euros)."""
    for p in rows:
        t.assertGreaterEqual(p["in_12m"], 0, p); t.assertLessEqual(p["out_12m"], 0, p)
        t.assertEqual(round(p["in_12m"] + p["out_12m"], 2), round(p["sum_12m"], 2), "positions: income and expenses do not add up: %s" % p)
        if not p["count_all"]:
            t.assertEqual((p["in_12m"], p["out_12m"]), (0, 0), p)
        kids = [q for q in rows if q["path"].startswith(p["path"] + " / ") and q["depth"] == p["depth"] + 1]
        if kids and not p["count"]:              # a folder only: exactly what its subcategories have
            t.assertEqual((round(sum(q["in_12m"] for q in kids), 2), round(sum(q["out_12m"] for q in kids), 2)), (p["in_12m"], p["out_12m"]), p["path"])
    today = run.w.today
    since = (today.replace(day=28) if today.month == 2 and today.day == 29 else today).replace(year=today.year - 1) + timedelta(days=1)
    rnd = random.Random(len(rows) * 104729 + sum(p["count_all"] for p in rows))
    for p in rnd.sample([p for p in rows if p["count_all"]], min(6, sum(1 for p in rows if p["count_all"]))):
        for way, want in (("min=0", p["in_12m"]), ("max=0", p["out_12m"])):
            q = "/api/transactions?limit=100000&counted=1&categories=%s&from=%s&to=%s&%s" % (urllib.parse.quote(json.dumps([p["path"]])), since, today, way)
            got = run.call(q)[1]
            t.assertEqual(round(got["sum"], 2), round(want, 2), "positions: the figure is not what a click on it lists: %s %s" % (p["path"], way))
            t.assertTrue(all((x["amount"] >= 0) if way == "min=0" else (x["amount"] <= 0) for x in got["transactions"]), (p["path"], way))


def _de(x):
    """An amount as one writes it in German: 1.234,50."""
    return ("%.2f" % x).replace(".", ",") if abs(x) < 1000 else "{:,.2f}".format(x).replace(",", "#").replace(".", ",").replace("#", ".")


def check_quick_find(t, run):
    """The quick search in this world: what it shows of the transactions is what their page finds for the search it hands over --
    as many as there are, up to its few --, by an amount as written, a day, a month by its name, a word of the name or the purpose; by its
    number a transaction opened before is there again."""
    import random
    rows = run.call("/api/transactions?limit=100000")[1]["transactions"]
    rnd = random.Random(len(rows) * 104729 + len(run.w.txs))
    find = lambda q: run.call("/api/find?q=" + urllib.parse.quote(q))[1]
    months = "Januar Februar März April Mai Juni Juli August September Oktober November Dezember".split()
    for x in rnd.sample(rows, min(15, len(rows))):
        y, m, d = x["date"].split("-")
        said = [w for w in ((x.get("name") or "") + " " + (x.get("purpose") or "")).split() if len(w) >= 4 and w.isalnum()]
        for q in [_de(abs(x["amount"])), ("-" if x["amount"] < 0 else "+") + _de(abs(x["amount"])) + " €", "%s.%s.%s" % (d, m, y), "%s.%s." % (d, m), "%s %s" % (months[int(m) - 1], y)] + rnd.sample(said, min(2, len(said))):
            got = find(q)
            ids = [r["id"] for r in got["transactions"]]
            page = {r["id"] for r in run.call("/api/transactions?limit=100000&q=" + urllib.parse.quote(got["q"]))[1]["transactions"]}
            t.assertLessEqual(set(ids), page, (q, got["q"]))
            t.assertEqual((len(ids), got["more"]), (min(len(page), service.QUICK_N), len(page) > service.QUICK_N), (q, got["q"]))
            t.assertIn(x["id"], page, (q, got["q"]))
    some = rnd.sample(rows, min(5, len(rows)))
    again = run.call("/api/find?receipts=&tx=" + ",".join(str(x["id"]) for x in some))[1]["transactions"]
    t.assertEqual(sorted(x["id"] for x in again), sorted(x["id"] for x in some))
    t.assertEqual(find("zqxjzqxj")["transactions"], [])


def check_transaction_list(t, run):
    """Umsätze & Belege on this world, as in MoneyMoney: every column's order either way holds the same rows, a page is the start
    of the whole list; a search finds a transaction by its amount as written (with and without sign, compared), by a word of its
    whole purpose, its IBAN in groups of four and its references -- and every hit fits; its details give all MoneyMoney has of it."""
    import random
    code, r = run.call("/api/transactions?limit=100000")
    rows = r["transactions"]
    t.assertEqual(len(rows), r["hits"])
    ids = sorted(x["id"] for x in rows)
    keys = {"date": lambda x: (x["date"], x["booked_count"] is False, x["id"]),          # (within a day a pending one after the booked ones)
            "amount": lambda x: x["amount"], "name": lambda x: (x.get("name") or "").lower(),
            "account": lambda x: (x.get("account_name") or "").lower(), "category": lambda x: (x.get("category") or "~").lower()}
    for key, f in keys.items():
        for d in ("asc", "desc"):
            got = run.call("/api/transactions?limit=100000&sort=%s&dir=%s" % (key, d))[1]["transactions"]
            t.assertEqual(sorted(x["id"] for x in got), ids, key + " " + d)
            ks = [f(x) for x in got]
            t.assertEqual(ks, sorted(ks, reverse=d == "desc"), key + " " + d)
            part = run.call("/api/transactions?limit=7&sort=%s&dir=%s" % (key, d))[1]
            t.assertEqual([x["id"] for x in part["transactions"]], [x["id"] for x in got[:7]], key + " " + d)
    raw = {x["id"]: x for x in run.w.txs}
    rnd = random.Random(len(rows) * 7919 + len(run.w.txs))
    found = lambda q: run.call("/api/transactions?limit=100000&q=" + urllib.parse.quote(q))[1]["transactions"]
    for x in rnd.sample(rows, min(20, len(rows))):
        a, src = x["amount"], raw.get(x["id"]) or {}
        hits = found(_de(abs(a)))
        t.assertIn(x["id"], [h["id"] for h in hits], _de(abs(a)))
        t.assertTrue(all(abs(abs(h["amount"]) - abs(a)) < 0.005 for h in hits), _de(abs(a)))
        signed = ("-" if a < 0 else "+") + _de(abs(a))
        hits = found(signed)
        t.assertIn(x["id"], [h["id"] for h in hits], signed)
        t.assertTrue(all(abs(h["amount"] - a) < 0.005 for h in hits), signed)
        if abs(a) >= 0.02:
            below = _de(abs(a) - 0.01)
            t.assertIn(x["id"], [h["id"] for h in found(">" + below)], ">" + below)
            t.assertNotIn(x["id"], [h["id"] for h in found("<" + below)], "<" + below)
        words = [w for w in (src.get("purpose") or "").split() if len(w) >= 4 and w.isalnum()]
        if words:
            w = rnd.choice(words)
            t.assertIn(x["id"], [h["id"] for h in found(w)], w)
            if w[0].isalpha():                      # "-word": every row the word does not find; "a | b": the rows of either
                every, have = {h["id"] for h in found("")}, {h["id"] for h in found(w)}
                t.assertEqual({h["id"] for h in found("-" + w)}, every - have, "-" + w)
                t.assertEqual(found(w + " -" + w), [], w + " -" + w)
                other = rnd.choice([v for v in (raw.get(rnd.choice(rows)["id"], {}).get("name") or "zzzz").split()          # (a word as typed:
                                    if v[:1].isalpha() and '"' not in v and "|" not in v] or ["zzzz"])                           # no quote, no bar in it)
                both = {h["id"] for h in found(other)} | have
                for q in (w + " | " + other, w + "|" + other, other + " || " + w):
                    t.assertEqual({h["id"] for h in found(q)}, both, q)
        code, det = run.call("/api/transaction?id=%d" % x["id"])
        if x["id"] <= 0:                     # a booking Kontor plans (not in MoneyMoney yet): nothing more than its row
            t.assertEqual(code, 404, x)
            continue
        t.assertEqual(code, 200, x)
        t.assertEqual(det["purpose"], src.get("purpose") or "", x["id"])
        iban = str(src.get("accountNumber") or "").replace(" ", "").upper()
        t.assertEqual(det["counter_iban"], iban)
        ref = {"mandate": src.get("mandateReference") or "", "creditor_id": src.get("creditorId") or "", "counter_bic": src.get("bankCode") or "",
               "e2e": "" if (src.get("endToEndReference") or "") == "NOTPROVIDED" else src.get("endToEndReference") or ""}
        t.assertEqual({k: det[k] for k in ref}, ref, x["id"])
        if iban:
            grouped = " ".join(iban[i:i + 4] for i in range(0, len(iban), 4))
            t.assertIn(x["id"], [h["id"] for h in found(grouped)], grouped)
        if ref["mandate"]:
            t.assertIn(x["id"], [h["id"] for h in found(ref["mandate"])], ref["mandate"])
    check_account_list(t, run, rows, rnd)
    check_balance_chart(t, run)
    check_mm_reread(t, run)
    check_extra_columns(t, run, rows, rnd)
    check_selection(t, run, rnd)
    check_parts(t, run, rnd)
    check_amount_filter(t, run, rows, rnd)
    check_receipt_filter(t, run, rnd)
    check_tax_package(t, run, rnd)
    check_filters_together(t, run, random.Random("filters %s" % run.w.label))          # (its own: the checks after it draw as before)
    check_vat(t, run, random.Random(len(rows) * 7919 + 5))
    check_forms(t, run, random.Random(len(rows) * 7907 + 3))
    check_reminders(t, run, random.Random(len(rows) * 6113 + 7))
    check_deadlines(t, run, random.Random(len(rows) * 6121 + 13))
    check_payments(t, run, random.Random(len(rows) * 7127 + 11))
    check_search_options(t, run, rows, random.Random(len(rows) * 104729 + 11))


def _fold(s):
    """A text as the search reads it (as umlauts are written without them: ä = ae, ß = ss; accents off) -- the test's own."""
    import unicodedata
    s = (s or "").lower()
    for a, b in (("ä", "ae"), ("ö", "oe"), ("ü", "ue"), ("ß", "ss"), ("\xa0", " ")):
        s = s.replace(a, b)
    return "".join(c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c))


def check_search_options(t, run, rows, rnd):
    """The search's options on this world (the button in its field, the word's own field "name:"): limited to a field, a word
    finds exactly the rows with it in that field (the purpose whole, not as cut in the list); "-name:" the others; a field
    typed before the word is the same as that field chosen; "one word enough" is the rows of either, "all but the matches" the
    rest; whole words find fewer, never more; a day, a month, a year in the date; an amount in the amount alone; a name
    written without its umlauts finds it (ä = ae)."""
    def ids(q, o=""):                        # the rows a search finds -- o: its options as the page sends them ("q_in=name&q_not=1")
        return {h["id"] for h in run.call("/api/transactions?limit=100000&q=" + urllib.parse.quote(q) + ("&" + o if o else ""))[1]["transactions"]}
    raw = {x["id"]: x for x in run.w.txs}
    every = {x["id"] for x in rows}
    # name and purpose whole (the list's rows have their start only; a booking Kontor only plans: what its row has)
    of = lambda x, k: (raw.get(x["id"]) or {}).get(k) if x["id"] > 0 else x.get(k)
    full = {x["id"]: (_fold(of(x, "name")), _fold(of(x, "purpose"))) for x in rows}
    for x in rnd.sample(rows, min(8, len(rows))):
        name, purpose = full[x["id"]]
        for field, text, key in (("name", name, 0), ("purpose", purpose, 1)):
            words = [w for w in text.split() if len(w) >= 3 and w.isalnum()]
            if not words:
                continue
            w = rnd.choice(words)
            want = {i for i, v in full.items() if w in v[key]}
            got = ids(w, "q_in=" + field)
            t.assertEqual(got, want, "%s in %s" % (w, field))
            t.assertIn(x["id"], got, w)
            pre = {"name": "name:", "purpose": rnd.choice(["zweck:", "verwendungszweck:", "purpose:"])}[field]
            t.assertEqual(ids(pre + w), want, pre + w)
            t.assertEqual(ids("-" + pre + w), every - want, "-" + pre + w)
            t.assertEqual(ids(w, "q_in=" + field + "&q_not=1"), every - want, w + " umgekehrt")
            whole = ids(w, "q_in=" + field + "&q_whole=1")
            t.assertTrue(whole <= want and x["id"] in whole, w + " ganze Wörter")          # (a word of its own in the text: found whole too)
            if len(w) >= 5:
                part = w[1:-1]
                t.assertEqual(ids(part, "q_in=" + field + "&q_whole=1"), {i for i, v in full.items() if re.search(r"(?<![^\W_])%s(?![^\W_])" % re.escape(part), v[key])}, part + " ganz")
            other = rnd.choice(list(full.values()))[0].split() or ["zzzz"]
            o = rnd.choice(other)
            if o[:1].isalpha() and '"' not in o and "|" not in o:
                t.assertEqual(ids(w + " " + o, "q_any=1"), ids(w) | ids(o), w + " oder " + o)
                t.assertEqual(ids(w + " " + o, "q_any=1&q_not=1"), every - (ids(w) | ids(o)), "weder " + w + " noch " + o)
        # the day, its month and year -- in the date chosen; the day as written also among all fields
        d = x["date"]
        de = "%s.%s.%s" % (d[8:10], d[5:7], d[:4])
        on = lambda f: {r["id"] for r in rows if f(r["date"])}
        t.assertEqual(ids("datum:" + de), on(lambda v: v == d), de)
        t.assertEqual(ids(de, "q_in=date"), on(lambda v: v == d), de)
        t.assertIn(x["id"], ids(de), de)
        t.assertEqual(ids("date:" + d[:7]), on(lambda v: v[:7] == d[:7]), d[:7])
        t.assertEqual(ids("datum:%s.%s" % (d[5:7], d[:4])), on(lambda v: v[:7] == d[:7]), d[:7])
        t.assertEqual(ids("datum:" + d[:4]), on(lambda v: v[:4] == d[:4]), d[:4])
        t.assertEqual(ids("datum:>=" + d), on(lambda v: v >= d), ">=" + d)
        t.assertEqual(ids("datum:<" + de), on(lambda v: v < d), "<" + de)
        t.assertEqual(ids("datum:%s.%s." % (d[8:10], d[5:7])), on(lambda v: v[5:] == d[5:]), "Tag ohne Jahr")
        # the amount: there alone, as written; not a word of a text in it
        a = _de(abs(x["amount"]))
        t.assertEqual(ids(a, "q_in=amount"), {r["id"] for r in rows if abs(abs(r["amount"]) - abs(x["amount"])) < 0.005}, a)
        t.assertEqual(ids("betrag:" + a), ids(a, "q_in=amount"), "betrag:" + a)
        letters = [w for w in name.split() if w.isalpha()]
        if letters:
            t.assertEqual(ids(letters[0], "q_in=amount"), set(), "ein Wort im Betrag")
        # a field chosen and the word's own field: the word's own wins
        if letters:
            t.assertEqual(ids("name:" + letters[0], "q_in=purpose"), ids("name:" + letters[0]), "name: vor der Wahl")
    # a name with an umlaut: found written without it (Müller = Mueller), and the other way round
    for x in rows:
        n = (raw.get(x["id"]) or {}).get("name") or ""
        m = re.search(r"\w*[äöüÄÖÜß]\w*", n)
        if m:
            w = m.group(0)
            plain = w.lower().replace("ä", "ae").replace("ö", "oe").replace("ü", "ue").replace("ß", "ss")
            t.assertIn(x["id"], ids(plain), plain)
            t.assertEqual(ids(plain), ids(w), w + " = " + plain)
            break
    # nonsense for the options: all fields, as without them
    t.assertEqual(ids("a", "q_in=x,y,,amountx"), ids("a"), "unbekannte Felder")
    check_search_logic(t, ids, full, every, rnd)


def check_search_logic(t, ids, full, every, rnd):
    """Brackets, words side by side, ^ (exactly one) and | on this world: a random search of its words finds what the sets of
    its words say -- side by side binds closest, then ^, then |, with or without spaces; "-" before a word or a bracket: all
    the others; a field before a bracket: each word in it there (its own wins); a word right after | or ^ without one: the field
    of the word right before it. The search written as a tree first, then as text, the rows each word finds alone combined."""
    pool = sorted({w for v in full.values() for w in (v[0] + " " + v[1]).split() if len(w) >= 3 and w.isalpha()})[:300] + ["zzzz"]
    pre = {"name": "name:", "purpose": rnd.choice(["zweck:", "purpose:"])}
    seen = {}

    def got(q):
        if q not in seen:
            seen[q] = ids(q)
        return seen[q]
    prec = lambda n: {"all": 3, "one": 2, "any": 1}.get(n[0], 4)

    def build(depth):
        r = rnd.random()
        if depth == 0 or r < 0.3:
            return ("w", rnd.choice(pool), rnd.choice([None, None, None, "name", "purpose"]), rnd.random() < 0.15)
        if r < 0.38:
            return ("not", build(depth - 1))
        if r < 0.45:
            return ("in", rnd.choice(["name", "purpose"]), build(depth - 1))
        return (rnd.choice(["all", "one", "any"]), [build(depth - 1) for _ in range(rnd.randint(2, 3))])

    def render(n, inherit, scope):          # -> the text, the rows it finds, the field the word last in it took (for one after | or ^)
        if n[0] == "w":
            _, w, f, neg = n
            at = f or inherit or scope
            s = got((pre[at] if at else "") + w)
            return ("-" if neg else "") + (pre[f] if f else "") + w, (every - s) if neg else s, f or inherit
        if n[0] == "not":
            x, s, _ = render(n[1], None, scope)
            return "-(" + x + ")", every - s, None
        if n[0] == "in":
            x, s, _ = render(n[2], None, n[1])
            return pre[n[1]] + "(" + x + ")", s, None
        op, text, sets, last = n[0], "", [], None
        for i, c in enumerate(n[1]):
            wrap = prec(c) < prec(n) or (op == "one" and c[0] == "one") or rnd.random() < 0.15          # (^ of ^ in brackets: exactly one of two, not of all)
            x, s, l = render(c, None if wrap else (inherit if i == 0 else None if op == "all" else last), scope)
            if wrap:
                x, l = "(" + x + ")", None
            text += x if i == 0 else (" " if op == "all" else rnd.choice([" | ", "|", " |"] if op == "any" else [" ^ ", "^", "^ "])) + x
            sets.append(s); last = l
        s = (set.intersection(*sets) if op == "all" else set.union(*sets) if op == "any"
             else {i for i in every if sum(i in x for x in sets) == 1})
        return text, s, last

    for _ in range(5):
        q, want, _ = render(build(rnd.randint(1, 3)), None, None)
        t.assertEqual(got(q), want, q)


def fits_alone(app, q, x, counts):
    """One transaction against the page's whole filter, each criterion read by itself -- as service.filter_transactions reads the
    list criterion by criterion."""
    ids = lambda v: {int(i) for i in v.split(",")}
    path = categorize.norm_cat(x.get("category") or "")
    open_one = x.get("needs", True) and not x.get("transfer")
    if "ids" in q and x["id"] not in ids(q["ids"]) or "sel" in q and x["id"] not in ids(q["sel"]) or "unsel" in q and x["id"] in ids(q["unsel"]):
        return False
    if "categories" in q and not any(path == c or path.startswith(c + " / ") for c in map(categorize.norm_cat, json.loads(q["categories"])) if path) \
            and not (q.get("with_uncategorized") and not path and open_one and not x.get("other_area")):
        return False
    if q.get("counted") and not (x.get("booked_count") and x.get("source") == "moneymoney") or q.get("uncategorized") and (x["category"] or not open_one):
        return False
    if not x["date"].startswith(q.get("year", "")) or x["date"] < q.get("from", "") or x["date"] > q.get("to", "9999") or x["entity"] != q.get("entity", x["entity"]):
        return False
    if "account" in q and x["account"] not in service.filter_accounts(app, q["account"]) or q.get("without_receipt") and counts.get(x["id"]) \
            or q.get("with_receipt") and not counts.get(x["id"]):
        return False
    if not categorize.amount_fits(x["amount"], categorize.amount_bound(q.get("min")), categorize.amount_bound(q.get("max")), q.get("direction", "")):
        return False
    f = service.search_fold
    n, p, bt, c, refs = service._search_index(app).get(x["id"]) or (f(x["name"]), f(x["purpose"]), "", "", "")
    rec = service.SearchRec(n, p, bt, c, f(x["category"]), f(x["account_name"]), refs, x["amount"], x["date"])
    return service.search_match(service.search_compile(service.search_parse(q.get("q", ""))), rec, service.search_scope(q.get("q_in")),
                                q.get("q_any") == "1", q.get("q_whole") == "1", q.get("q_not") == "1")


def check_filters_together(t, run, rnd):
    """Umsätze & Belege with any filters at once -- area, year, days, account, categories, amount, receipts, chosen rows, words with
    and without their options: exactly the bookings that fit every one of them alone, in the order of the list."""
    app = run.app
    ums = app.umsatzliste()
    if not ums:
        return
    counts = service.Belege(app.store, app.config).counts()
    for n in range(40):
        x, y = rnd.choice(ums), rnd.choice(ums)
        some = lambda: ",".join(str(z["id"]) for z in rnd.sample(ums, min(len(ums), rnd.choice([1, 5, 60]))))
        words = [w for z in (x, y) for w in (z["name"] or "").split()[:2] + (z["purpose"] or "").split()[:2] + (z["category"] or "").split(" / ") + [z["account_name"] or ""] if w]
        can = {"ids": some, "sel": some, "unsel": some, "categories": lambda: json.dumps([z["category"].rsplit(" / ", rnd.choice([0, 1]))[0] for z in (x, y)]),
               "with_uncategorized": lambda: "1", "counted": lambda: "1", "uncategorized": lambda: "1", "year": lambda: x["date"][:4],
               "from": lambda: min(x["date"], y["date"]), "to": lambda: max(x["date"], y["date"]), "entity": lambda: x["entity"], "account": lambda: x["account"],
               "without_receipt": lambda: "1", "with_receipt": lambda: "1", "min": lambda: "%.2f" % min(x["amount"], y["amount"]),
               "max": lambda: "%.2f" % max(x["amount"], y["amount"]), "direction": lambda: rnd.choice(["in", "out"])}
        q = {k: can[k]() for k in rnd.sample(sorted(can), rnd.choice([0, 0, 1, 1, 2, 3]))}
        if words and rnd.random() < 0.7:
            w = rnd.choice(words)
            q["q"] = rnd.choice([w, w[:4], w[1:], w + " " + rnd.choice(words), '"%s"' % w, "-" + w, "%.2f" % abs(x["amount"]), x["date"], w.upper(), "ä" + w, w + "\u00a0"])
            for k in ("q_any", "q_whole", "q_not"):
                if rnd.random() < 0.1:
                    q[k] = "1"
            if rnd.random() < 0.15:
                q["q_in"] = ",".join(rnd.sample(service.SEARCH_FIELDS, 2))
        fit = [z["id"] for z in ums if fits_alone(app, q, z, counts)]
        for few in (0, len(ums), service.FEW_ROWS):          # (searched word by word, one by one, as the length of the list has it)
            with mock.patch.object(service, "FEW_ROWS", few):
                t.assertEqual([z["id"] for z in service.filter_transactions(app, q)[0]], fit, "the filter %s (%d)" % (q, few))
        if n % 4 == 0:                                   # what the list says of all its matches: added up one by one
            code, got = run.call("/api/transactions?" + urllib.parse.urlencode(dict(q, limit=1, list="new")))
            mine, accs = [z for z in ums if fits_alone(app, q, z, counts)], service.filter_accounts(app, q["account"]) if q.get("account") else None
            abroad, other = [z for z in mine if z.get("currency")], {}
            for z in abroad:
                other[z["currency"]] = round(other.get(z["currency"], 0.0) + z["amount"], 2)
            t.assertEqual((code, got["hits"], got["sum"], got["sum_other"], got["hits_other"], got["total"], got["years"]),
                          (200, len(mine), round(sum(z["amount"] for z in mine if not z.get("currency")), 2), other, len(abroad), len(ums), sorted({z["date"][:4] for z in ums}, reverse=True)), q)
            t.assertEqual(got["widest"]["amount"], service.tx_widest(mine, "amount"), q)
            t.assertEqual(got["usual"], service.tx_usual([z for z in ums if (accs is None or z["account"] in accs) and q.get("entity") in (None, z["entity"])]), q)
    hits = service.filter_transactions(app, {})[0]
    t.assertIsNot(hits, ums, "the service's own list given away")
    # searches as nobody would type them all: words, amounts, days, numbers in fields of their own, joined in every way, brackets in
    # brackets, each option -- word by word over the list as each booking asked alone
    f, idx = service.search_fold, service._search_index(app)
    recs = []
    for x in ums:
        n, p, bt, c, refs = idx.get(x["id"]) or (f(x["name"]), f(x["purpose"]), "", "", "")
        recs.append((x["id"], service.SearchRec(n, p, bt, c, f(x["category"]), f(x["account_name"]), refs, x["amount"], x["date"])))
    fields = sorted(service.SEARCH_PREFIX)

    def atom():
        x = rnd.choice(ums)
        texts = [w for w in ((x["name"] or "") + " " + (x["purpose"] or "") + " " + (x["category"] or "") + " " + (x["account_name"] or "")).split() if w]
        w, a, (y, m, d) = rnd.choice(texts or ["x"]), abs(x["amount"]), x["date"].split("-")
        refs = next((r_.refs for i, r_ in recs if i == x["id"]), "")
        got = rnd.choice([w, w, w[:3], w[-3:], '"%s"' % w.replace('"', ""), "%.2f" % a, "%d" % a, "-%.2f" % a, "+%.2f" % a, ("%.2f" % a).replace(".", ","), ">%d" % a, "<=%.2f" % a, "0",
                          "0,00", "%s.%s.%s" % (d, m, y), "%s.%s." % (d, m), y, "%s-%s" % (y, m), "<%s.%s" % (m, y), ">=" + x["date"], refs[2:9], refs[:4], "e", "nirgends"]) or "e"
        return ("-" if rnd.random() < 0.1 else "") + (rnd.choice(fields) + ":" if rnd.random() < 0.2 else "") + got

    def typed(deep):
        if deep == 0 or rnd.random() < 0.4:
            return atom()
        got = rnd.choice([" ", " | ", " ^ ", "|", "^"]).join(typed(deep - 1) for _ in range(rnd.choice([2, 2, 3])))
        return rnd.choice(["%s", "(%s)", "-(%s)", rnd.choice(fields) + ":(%s)"]) % got
    for _ in range(80 if len(ums) < 3000 else 20):
        q = {"q": typed(3), **{k: "1" for k in ("q_any", "q_whole", "q_not") if rnd.random() < 0.2}}
        if rnd.random() < 0.25:
            q["q_in"] = ",".join(rnd.sample(service.SEARCH_FIELDS, rnd.choice([1, 2, 5])))
        words, scope = service.search_compile(service.search_parse(q["q"])), service.search_scope(q.get("q_in"))
        fit = [i for i, rec in recs if service.search_match(words, rec, scope, "q_any" in q, "q_whole" in q, "q_not" in q)]
        for few in (0, len(ums)):
            with mock.patch.object(service, "FEW_ROWS", few):
                t.assertEqual([z["id"] for z in service.filter_transactions(app, q)[0]], fit, "the search %s (%d)" % (q, few))
    # an amount as the page shows it, copied into the search: its minus finds what the hyphen finds, that booking among it
    for x in [x for x in ums if x["amount"] < 0][:3]:
        shown = [[z["id"] for z in service.filter_transactions(app, {"q": s + ("%.2f" % -x["amount"]).replace(".", ",")})[0]] for s in ("-", "\u2212")]
        t.assertEqual(shown[0], shown[1], x["amount"])
        t.assertIn(x["id"], shown[1])


def check_receipt_filter(t, run, rnd):
    """The receipt button's states on this world (without, with, all), with a search, a direction or an order at random: without
    and with split the list -- each row in exactly one of them, in the list's order; with: each row has a receipt, without: none.
    First a receipt for a few transactions at random (the worlds have none)."""
    mm = [x for x in run.call("/api/transactions?limit=100000")[1]["transactions"] if x["id"] > 0]
    for x in rnd.sample(mm, min(len(mm), rnd.randint(1, 3))):
        code, r = run.call("/api/receipts/upload", {"tx_id": x["id"], "file_name": "beleg-%d.pdf" % x["id"], "content": base64.b64encode(b"%PDF-1.4 x").decode(),
                                                    "create_folder": True})
        t.assertEqual(code, 200, r)
    q = rnd.choice(["", "&direction=out", "&direction=in", "&sort=amount&dir=asc", "&sort=name&dir=desc", "&q=" + urllib.parse.quote(rnd.choice("aeinr"))])
    rows = run.call("/api/transactions?limit=100000" + q)[1]["transactions"]
    for key, has in (("without_receipt", False), ("with_receipt", True)):
        got = run.call("/api/transactions?limit=100000&%s=1%s" % (key, q))[1]
        t.assertEqual([x["id"] for x in got["transactions"]], [x["id"] for x in rows if bool(x["receipts"]) == has], (key, q))
        t.assertEqual(got["hits"], len(got["transactions"]), (key, q))


def check_vat(t, run, rnd):
    """Steuer -> Umsatzsteuer on this world (each area that files a return, a year at random): each period's figures are the sum
    of its payments -- each at most once in the year, on a day of its period (the special prepayment on the year's last, a
    correction under § 17 on its own) --, whole euros where the form asks for them, § 13b owed and deducted alike (19 % of Kz 73),
    Kz 83 what the figures leave; a payment with a VAT of its own counts as that (none: not at all), and its side window shows
    it; the form's numbers each once in its order, the link ELSTER's. With leases and taxed by what was agreed: the rent in the
    return is each tenant's, no payment the leases explain counts by itself, what is owed less what is paid is what is missing."""
    st = run.app.config.get("tax") or {}
    own = st.get("vat_of") or {}
    for area in sorted(st.get("vat") or {}):
        y = rnd.choice(sorted({run.w.today.year, run.w.today.year - 1, run.w.start.year}))
        code, r = run.call("/api/vat?entity=%s&year=%d" % (urllib.parse.quote(area), y))
        t.assertEqual(code, 200, (area, y, r))
        f = r["form"]
        t.assertEqual((sorted(f["order"]), f["url"]), (sorted(vat_mod.KZ), vat_mod.ELSTER_URL))
        t.assertEqual(f["checked"], y in vat_mod.FORMS and bool(vat_mod.FORMS[y].get("checked")), y)
        seen, matched, last = set(), set(), r["periods"][-1]["to"] if r["periods"] else ""
        for p in r["periods"]:
            ex, kz = p["exact"], p["kz"]
            t.assertEqual(list(kz), list(vat_mod.KZ), p["key"])
            t.assertEqual({n: kz[n] for n in vat_mod.WHOLE}, {n: int(ex[n]) for n in vat_mod.WHOLE}, p["key"])
            t.assertEqual(kz["74"], round(kz["73"] * 0.19, 2), p["key"])
            t.assertEqual(kz["67"], kz["74"], p["key"])
            t.assertAlmostEqual(kz["83"], round(p["tax"]["81"] + p["tax"]["86"] + kz["74"] - kz["66"] - kz["67"] - kz["39"], 2), 2, p["key"])
            sums = {n: 0.0 for n in ex}
            rent = p.get("rent") or {"tenants": [], "owed": [], "lost": [], "fits": []}
            t.assertEqual(p.get("rent") is not None, r["settings"]["basis"] == "soll" or bool(r["settings"].get("since")), p["key"])
            for x in rent["tenants"]:
                t.assertAlmostEqual(x["due"] - x["paid"], x["diff"], 2, (p["key"], x))
                t.assertTrue(0 <= x["paid"] <= x["due"] + 0.004 and 0 <= x["lost"] <= x["diff"] + 0.004, (p["key"], x))
            t.assertTrue(all(x["open"] > 0 and x["at"][:7] <= p["to"][:7] for x in rent["owed"]), rent["owed"])
            matched |= {x["id"] for x in rent["fits"]} | {row["id"] for row in p["rows"] if row.get("lease") and row["id"] is not None}
            for row in p["rows"]:
                if row.get("lease"):                                            # (the rent of a lease, by month or as it was paid)
                    t.assertTrue(p["from"] <= row["day"] <= p["to"], (p["key"], row))
                    t.assertAlmostEqual(row["amount"], row["net"] + row["vat"], 2, row)
                    t.assertEqual((row["mark"], row.get("also")), ("", "50" if row["by"] == "lost" and row["kz"] != "48" else None), row)
                    t.assertIn(row["kz"], ("81", "86", "48"), row)
                    sums[row["kz"]] += row["net"]
                    if row.get("also"):
                        sums["50"] -= row["net"]
                    continue
                t.assertNotIn(row["id"], seen, "a payment twice in %s" % y)
                seen.add(row["id"])
                t.assertTrue(p["from"] <= row["day"] <= p["to"], (p["key"], row))
                t.assertEqual(row["mark"], own.get(str(row["id"]), ""), row)
                t.assertNotEqual(row["mark"], "none", row)
                if row["by"] == "svz":
                    t.assertEqual((row["kz"], row["day"]), ("39", last), row)
                if row["by"] == "17":
                    t.assertEqual(row["day"], row["date"], row)
                if row["kz"] == "73":
                    t.assertEqual(row["vat"], round(row["net"] * 0.19, 2), row)
                sums[row["kz"]] += row["net"] if row["kz"] in vat_mod.WHOLE else row["vat"]
                lowers = (row["vat"] if row["kz"] == "66" else row["net"]) < 0          # (Kz 50/37: only a reduction, of a taxable sale or of input tax)
                t.assertEqual(row.get("also"), ("37" if row["kz"] == "66" else "50") if row["mark"] == "17u" and row["kz"] in ("81", "86", "66") and lowers else None, row)
                if row.get("also"):
                    sums[row["also"]] -= row["vat"] if row["kz"] == "66" else row["net"]
            for n, v in sums.items():
                t.assertLess(abs(v - ex[n]), 0.006, (p["key"], n, v, ex[n]))
        t.assertFalse(seen & matched, "a payment of a lease counted by itself too")
        for i in rnd.sample(sorted(matched), min(3, len(matched))):
            t.assertTrue((run.call("/api/transaction?id=%s" % i)[1].get("vat") or {}).get("lease"), i)
        for i in rnd.sample(sorted(seen), min(4, len(seen))) + rnd.sample(sorted(own), min(3, len(own))):
            code, det = run.call("/api/transaction?id=%s" % i)
            if code != 200 or det.get("vat") is None:
                t.assertNotIn(int(i), seen, i)          # (a payment of the return: its window offers its VAT)
                continue
            t.assertIn(det["vat"]["area"], st["vat"], i)
            t.assertEqual(det["vat"]["mark"], own.get(str(i), ""), i)


def check_reminders(t, run, rnd):
    """What Kontor points out by itself (the user's hints under "Offen"), with returns marked filed at random: of each area's
    returns those due now, those past their day only from the first one filed on, those whose figures changed -- as the tax
    page's states say, oldest first; the loans whose fixed rate ends within twelve months, as they stand in the calculations;
    a kind switched off says nothing, the others as before; the settings are put back."""
    app = run.app
    was = copy.deepcopy(app.config)
    try:
        now = run.w.today.year
        areas = sorted((app.config.get("tax") or {}).get("vat") or {})
        years = {a: [p for y in (now - 1, now) for p in run.call("/api/vat?entity=%s&year=%d" % (urllib.parse.quote(a), y))[1]["periods"]] for a in areas}
        filed = {}
        for a in areas:
            for p in years[a]:
                if p["state"] in ("overdue", "open") and rnd.random() < 0.3:          # (one in four of them with other figures: changed since)
                    filed.setdefault(a, {})[p["key"]] = {"at": p["due"], "kz": dict(p["kz"], **({"66": p["kz"]["66"] + 1.0} if rnd.random() < 0.25 else {}))}
        app.config.setdefault("tax", {})["vat_filed"] = filed
        code, r = run.call("/api/reminders")
        t.assertEqual(code, 200, r)
        got = {x["area"]: x for x in r["vat"]}
        for a in areas:
            mine = [p for y in (now - 1, now) for p in run.call("/api/vat?entity=%s&year=%d" % (urllib.parse.quote(a), y))[1]["periods"]]
            first = min((p["from"] for p in mine if p["key"] in filed.get(a, {})), default="9999")
            want = {"overdue": [p["key"] for p in mine if p["state"] == "overdue" and p["from"] > first],
                    "open": [p["key"] for p in mine if p["state"] == "open"], "changed": [p["key"] for p in mine if p["state"] == "changed"]}
            x = got.pop(a, {"overdue": [], "open": [], "changed": []})
            t.assertEqual({k: [p["key"] for p in x[k]] for k in want}, want, a)
        t.assertEqual(got, {}, "an area that files none")
        m0 = "%04d-%02d" % (now, run.w.today.month)
        m1 = "%04d-%02d" % (now + 1, run.w.today.month)
        ends = sorted((l["fixed_rate_until"], im["id"]) for im in app.config.get("real_estate") or [] for c in im["calcs"] if c.get("active")
                      for l in c["inputs"]["loans"] if m0 <= l["fixed_rate_until"] <= m1)
        t.assertEqual(sorted((x["until"], x["property"]) for x in r["fixed_rate"]), ends)
        off = rnd.choice(("vat", "fixed_rate", "cash", "payments", "rent_invoice", "safety"))
        app.config["reminders"] = {off: False}
        t.assertEqual(run.call("/api/reminders")[1], dict(r, **({off: []} if off in r else {})), off)
    finally:
        app.config = was


def check_deadlines(t, run, rnd):
    """Fristen & Termine on this world, with leases, planned events and special repayments made up for it: in order, no key
    twice, nothing past its day unless overdue or done, nothing beyond the last day; no source fell over (none is left out in
    silence); each source's dates are its own page's -- the returns' due days (a Sunday, a holiday moved), what "Offen" calls
    due or overdue, the loans, the statements --; your own dates each on every day they fall on; a tick kept and taken back,
    a date of your own entered, changed, deleted: the list as before; the settings are put back."""
    app, today = run.app, run.w.today
    was = copy.deepcopy(app.config)
    month = lambda n: "%04d-%02d" % ((today.year * 12 + today.month - 1 + n) // 12, (today.year * 12 + today.month - 1 + n) % 12 + 1)
    try:
        cfg = copy.deepcopy(app.config)
        for im in cfg.get("real_estate") or []:
            im["charges"] = {"start": rnd.choice([1, 1, 7, 12])}
            im["leases"] = []
            for k in range(rnd.randint(1, 3)):
                first = month(-rnd.randint(1, 60))
                adjust = rnd.choice([{"kind": "none"}, {"kind": "index", "index": {"base_month": first, "threshold_percent": rnd.choice([0, 5, 10]), "min_months": rnd.choice([0, 12]), "effective": rnd.choice(["notice_second", "notice_next", "auto"])}},
                                     {"kind": "steps", "steps": [{"from": month(n), "net": rnd.choice([700, 900.5, 1000])} for n in sorted(rnd.sample(range(-3, 20), 3))]},
                                     {"kind": "percent", "percent": rnd.choice([1.5, 3]), "every_months": rnd.choice([6, 12, 24])}])
                rents = [{"from": first, "net": rnd.choice([350.0, 812.5, 99999.99]), "utilities": rnd.choice([0, 88.88]), "reason": "start"}]
                if rnd.random() < 0.4:
                    rents.append({"from": month(rnd.randint(1, 14)), "net": rnd.choice([400.0, 900.0]), "reason": rnd.choice(["agreement", "step"])})
                im["leases"].append(dict({"id": "l%d" % k, "tenant": rnd.choice(["Mieter %d" % k, "", "A · B GmbH"]), "units": [{"name": "Einheit %d" % k, "kind": rnd.choice(["housing", "commercial"]), "area_sqm": 50}],
                                          "start": first, "rents": rents, "adjust": adjust}, **({"end": month(rnd.randint(-1, 14))} if rnd.random() < 0.4 else {})))
            for c in im["calcs"]:
                for ln in c["inputs"].get("loans") or []:
                    ln.update(rnd.choice([{}, {"special_repayment_max_pa": 5000}, {"special_repayments": [{"date": month(rnd.randint(0, 12)) + "-15", "amount": 1000}]}, {"maturity": month(rnd.randint(0, 13)), "maturity_kind": "payback"},
                                          (lambda m: {"maturity": m, "fixed_rate_until": m, "maturity_kind": rnd.choice(["payback", "open"])})(month(rnd.randint(0, 13)))]))
        app.config = core.merged_config(cfg)
        code, r = run.call("/api/deadlines")
        t.assertEqual(code, 200, r)
        items, last = r["items"], date.fromisoformat(r["until"])
        t.assertEqual((r["today"], last), (today.isoformat(), deadlines.until(today)))
        t.assertEqual([g["text"] for g in r["gaps"] if service.tr("dl_luecke", "").strip(" :–") in g["text"]], [], "a source fell over")
        t.assertEqual([x["date"] for x in items], sorted(x["date"] for x in items))
        t.assertEqual(len({x["key"] for x in items}), len(items))
        for x in items:
            d = date.fromisoformat(x["date"])
            t.assertTrue(d >= today or x["overdue"], x)
            t.assertLessEqual(d, last, x)
            t.assertTrue(x["title"] and (x["href"].startswith("#") or x.get("own")), x)
            t.assertFalse(x["done"], x)
            if x["month_only"]:
                t.assertEqual((d + timedelta(days=1)).day, 1, x)
        kind = lambda k: [x for x in items if x["kind"] == k]
        # the VAT returns: the tax page's periods, each on its due day; "now" those "Offen" names
        point = {x["area"]: x for x in run.call("/api/reminders")[1]["vat"]}
        areas = sorted((app.config.get("tax") or {}).get("vat") or {})
        for a in areas:
            ps = {p["key"]: p for y in (today.year - 1, today.year, today.year + 1) for p in run.call("/api/vat?entity=%s&year=%d" % (urllib.parse.quote(a), y))[1]["periods"]}
            mine = {x["key"].split(":")[-1]: x for x in kind("vat") if x["area"] == a}
            named = {p["key"] for k in ("overdue", "open") for p in point.get(a, {}).get(k) or []}
            t.assertEqual({k: x["date"] for k, x in mine.items()}, {k: p["due"] for k, p in ps.items() if k in named or p["state"] in ("running", "ahead", "open") and today <= date.fromisoformat(p["due"]) <= last}, a)
            t.assertEqual({k for k, x in mine.items() if x["now"]}, named, a)
            for x in mine.values():
                d = date.fromisoformat(x["date"])
                t.assertTrue(d.weekday() < 5 and d not in vat_mod.holidays(d.year), x)
        t.assertEqual({x["area"] for x in kind("vat")} - set(areas), set())
        # the tax returns: only where you said who files them, the statutory day for that year
        chosen = app.config["tax"].get("returns") or {}
        for x in kind("returns"):
            y = int(x["key"].split(":")[-1])
            d = date(y + 1, 7, 31) if chosen[x["area"]]["by"] == "self" else date(y + 2, 3, 1) - timedelta(days=1)
            while d.weekday() > 4 or d in vat_mod.holidays(d.year):
                d += timedelta(days=1)
            t.assertEqual(x["date"], d.isoformat(), x)
        # the loans whose fixed rate ends; the statements due
        rates = run.call("/api/reminders")[1]["fixed_rate"]
        t.assertEqual(sorted((x["property"], x["date"][:7]) for x in kind("rate")), sorted((x["property"], x["until"]) for x in rates))
        # a loan that falls due with something still owed is never left out: under its fixed rate's end that month, else by itself
        for im in app.config.get("real_estate") or []:
            inputs = (core.immo_active(im) or {}).get("inputs") or {}
            for ln in [x for x in inputs.get("loans") or [] if str(x.get("maturity") or "")[:7] and today.strftime("%Y-%m") <= str(x["maturity"])[:7] <= last.strftime("%Y-%m")]:
                m = str(ln["maturity"])[:7]
                res = next((x["loans"].get(str(ln.get("name") or "")) for x in realestate.berechne(core.property_inputs(app.config, im, inputs), today)["months"] if x["month"] == m), None)
                owed = res["special_repayment" if ln.get("maturity_kind") == "payback" else "balance_amount"] if res else 0
                end = (date(int(m[:4]) + int(m[5:]) // 12, int(m[5:]) % 12 + 1, 1) - timedelta(days=1)).isoformat()
                there = [x for x in items if x["kind"] in ("loan_end", "rate") and x.get("property") == im["id"] and x["date"] == end and x["key"].split(":")[2] == str(ln.get("name") or "")]
                if end <= last.isoformat() and owed <= -0.5:
                    t.assertEqual(len(there), 1, (im["name"], ln, owed))
        dues = app.charges_due()
        t.assertEqual(sorted((x["property"], x["date"]) for x in kind("charges")), sorted({(p, x["deadline"]) for p, xs in dues.items() for x in xs}))
        # your own dates: each day one falls on -- counted anew, day by day
        for e in r["own"]:
            first, days = date.fromisoformat(e["date"]), set()
            for n in range((last - today).days + 1):
                d = today + timedelta(days=n)
                feb = e["date"][5:] == "02-29" and (d + timedelta(days=1)).strftime("%m-%d") == "03-01" and d.month == 2
                if d == first or e["yearly"] and d >= first and (d.isoformat()[5:] == e["date"][5:] or feb):
                    days.add(d.isoformat())
            t.assertEqual({x["date"] for x in kind("own") if x["own"] == e["id"] and not x["overdue"]}, days, e)
        t.assertEqual(sum(1 for x in kind("own") if x["overdue"] and x["own"] == "own3"), 1)
        of = {o["id"]: o["area"] for o in r["owners"]}          # (each under the area of what it belongs to)
        kept = {e["id"]: e["owner"] for e in r["own"]}
        t.assertEqual([x for x in kind("own") if x["area"] != of.get(kept[x["own"]], "")], [])
        t.assertEqual({o["id"][5:]: o["area"] for o in r["owners"] if o["id"].startswith("area:")}, {a: a for a in (o["id"][5:] for o in r["owners"] if o["id"].startswith("area:"))})
        # ticked off and taken back; one Kontor sees by itself takes no tick
        for x in rnd.sample(items, min(4, len(items))):
            code, got = run.call("/api/deadlines", {"action": "done", "key": x["key"], "on": True})
            if not x["tick"]:
                t.assertEqual(code, 400, x)
                continue
            t.assertEqual(code, 200, got)
            t.assertEqual([(y["done"], y["overdue"]) for y in got["items"] if y["key"] == x["key"]], [(True, False)], x)
            t.assertEqual(run.call("/api/deadlines", {"action": "done", "key": x["key"], "on": False})[1]["items"], items, x)
        # the calendar file: valid, the dates still to come and no others, each area's its own; without a name unless asked for
        import test_deadlines as TD
        coming = lambda a, xs=items: [x for x in xs if x["date"] >= today.isoformat() and x["kind"] != "cash" and (not a or x["area"] == a)]
        uids = {}
        for a in [""] + sorted({x["area"] for x in items if x["area"]}):
            for names in ("0", "1"):
                code, raw = run.call("/api/export/deadlines.ics?names=%s&area=%s" % (names, urllib.parse.quote(a)), raw=True)
                if not coming(a):
                    t.assertEqual(code, 404, raw)
                    continue
                t.assertEqual(code, 200, raw)
                evs = TD.read_calendar(t, raw)
                t.assertEqual([e["date"] for e in evs], [x["date"] for x in coming(a)])
                t.assertEqual(uids.setdefault(a, [e["UID"] for e in evs]), [e["UID"] for e in evs])
                t.assertLessEqual({e["UID"] for e in evs}, set(uids[""]))
                if names == "0":
                    t.assertEqual([(e["SUMMARY"], e.get("DESCRIPTION")) for e in evs],
                                  [({"own": service.tr("ics_eigener"), "event": service.tr("dl_event")}.get(x["kind"], x["title"]) + (" " + service.tr("ics_tag_offen")) * x["month_only"], None) for x in coming(a)])
        mark = app.config["deadlines"].get("calendar")
        t.assertEqual(bool(mark), bool(uids), "made with the first file")
        # one of your own: entered, changed, deleted
        day = (today + timedelta(days=rnd.randint(0, 300))).isoformat()
        new = {"text": " Neu \n <i>é</i> ", "date": day, "yearly": rnd.random() < 0.5, "owner": rnd.choice([o["id"] for o in r["owners"]] + [""])}
        got = run.call("/api/deadlines", {"action": "own_save", "entry": new})[1]
        mine = next(e for e in got["own"] if e not in r["own"])
        t.assertEqual((mine["text"], mine["date"], mine["owner"]), ("Neu <i>é</i>", day, new["owner"]))
        t.assertEqual(len(got["own"]), len(r["own"]) + 1)
        got = run.call("/api/deadlines", {"action": "own_save", "entry": dict(mine, date=last.isoformat(), yearly=False)})[1]
        t.assertEqual([x["date"] for x in got["items"] if x.get("own") == mine["id"]], [last.isoformat()])
        evs = TD.read_calendar(t, run.call("/api/export/deadlines.ics?names=1", raw=True)[1])          # (the ones exported before keep their UID: read in again, none twice)
        t.assertEqual(set(uids.get("", [])) - {e["UID"] for e in evs}, set())
        t.assertEqual((len(evs), sum("Neu <i>é</i>" in e["SUMMARY"] for e in evs)), (len(coming("")) + 1, 1))
        t.assertEqual(run.call("/api/deadlines", {"action": "own_save", "entry": dict(mine, date="2026-02-30")})[0], 400)
        got = run.call("/api/deadlines", {"action": "own_delete", "id": mine["id"]})[1]
        t.assertEqual((got["items"], got["own"]), (items, r["own"]))
        t.assertEqual(run.call("/api/deadlines", {"action": "own_delete", "id": mine["id"]})[0], 404)
        t.assertIn(mark, (None, app.config["deadlines"].get("calendar")), "kept, whatever is changed")
    finally:
        app.save_config(was)


def check_distribution(t, run, area, y, e):
    """Steuer -> Ausschüttung on this world: a letting partnership's result among its partners as the tax page has it, the money
    there from its parts, proposals that never exceed it, every missing cent of tax named; unknown stays unknown."""
    code, r = run.call("/api/tax/distribution?entity=%s&year=%d" % (urllib.parse.quote(area), y))
    t.assertEqual(code, 200, (area, y, r))
    t.assertEqual(r["partners"] is None, e["kind"] not in ("asset_partnership", "trading_partnership"), (area, e["kind"]))
    t.assertEqual(r["business"] is None, e["kind"] != "trading_partnership", (area, e["kind"]))
    t.assertEqual(r["corporation"] is None, e["kind"] != "corporation", (area, e["kind"]))
    if r["corporation"]:
        g, m = r["corporation"], r["money"]
        t.assertEqual(g["gross"] is None, g["profit"] is None or g["later"] is not None or not m or m["available"] is None, (area, y))          # (a later profit holds what is left of this one)
        if g["gross"] is not None:
            t.assertLessEqual(round(g["gross"] * 100), max(round(m["available"] * 100), 0))
            t.assertEqual(sum(round(x[k] * 100) for x in g["rows"] for k in ("tax", "surcharge", "net")), round(g["gross"] * 100), (area, y, g))
    if not r["partners"]:
        return
    J, c = ((e.get("years") or {}).get(str(y)) or {}), lambda x: round(x * 100)
    if r["business"]:                         # (its profit as typed in; what is set off is never more than the tax or the trade tax)
        w = r["business"]
        t.assertEqual(sum(c(p["amount"]) for p in r["partners"]) == c(w["profit"]) or abs(sum(p["steps"][-1]["percent"] for p in r["partners"]) - 100) > 0.05 or len({len(p["steps"]) for p in r["partners"]}) > 1, True, (area, y))
        for p in r["partners"]:
            t.assertEqual(p["tax"] is None, p["gross"] is None or p["credit"] is None, p)
            if p["tax"] is not None:
                t.assertEqual(c(p["tax"]), c(p["gross"]) - c(p["credit"])); t.assertTrue(0 <= p["credit"] <= p["gross"], p)
        if w["trade_tax"] is not None and all(p["credit"] is not None for p in r["partners"]):
            t.assertLessEqual(sum(c(p["credit"]) for p in r["partners"]), c(w["trade_tax"]) + len(r["partners"]), (area, y))
    else:
        t.assertEqual(c(r["result"]), sum(c(o["result"]) for o in J["properties_list"].values()), (area, y))
    if J.get("partners") and not r["business"]:
        t.assertEqual([(p["name"], p["amount"]) for p in r["partners"]], [(p["name"], p["amount"]) for p in J["partners"]], (area, y))
    m = r["money"]
    if m and m["available"] is not None:
        t.assertEqual(c(m["available"]), c(m["cash"]) - c(m["reserve"]) - sum(c(x["amount"]) for k in ("rates", "events", "vat") for x in m[k]), (area, m))
        t.assertTrue(all(x["amount"] > 0 for k in ("rates", "events", "vat") for x in m[k]), m)
        # a rate as lately: so many times the payment; each loan once
        for x in m["rates"]:
            if x["parts"]:
                t.assertEqual(c(x["amount"]), sum(c(p["each"]) * p["count"] for p in x["parts"]), x)
            t.assertLessEqual(c(x["this_month"]), c(x["amount"]), x)
        t.assertEqual(len({x["account"] or x["row"] for x in m["rates"]}), len(m["rates"]), m["rates"])
    t.assertEqual(r["taken"] is None, not m or (r["since"] or "") > "%d-01" % y, (area, y, r["since"]))
    if r["taken"] is not None:
        t.assertEqual(sum(c(-x["amount"]) for x in r["payments"] if x["partner"] or x["by"] != "own"), c(r["taken"]) + c(r["unassigned"])
                      + sum(c(-x["amount"]) for x in r["payments"] if x["partner"] and x["partner"] not in {p["name"] for p in r["partners"]}), (area, y))
    unknown = not m or m["available"] is None or r["taken"] is None or any(p["tax"] is None for p in r["partners"])
    t.assertEqual(r["payout"] is None, unknown, (area, y))
    if not unknown:
        t.assertEqual(sum(c(p["payout"]) for p in r["partners"]), c(r["payout"]))
        t.assertLessEqual(c(r["payout"]), max(c(m["available"]), 0), (area, y))
        for p in r["partners"]:
            t.assertEqual(c(p["gap"]), max(c(p["tax"]) - c(p["taken"]) - c(p["payout"]), 0), p)


def check_payments(t, run, rnd):
    """Payments that stand out on this world (Kategorisieren -> Auffällig, "Offen"): each made of transactions that are there, in one
    currency, on bank accounts of an area you categorise; what it says holds on them to the cent; the hint and the tab's number count
    them; one you said is fine is gone, the others stay; a settings file with it is read back; switched off: none. A payment made
    twice and a contract that got dearer are put among the world's own, on a bank account of an area you categorise."""
    app = run.app
    was, kat, txs = copy.deepcopy(app.config), app.store.load("categories.json", None), app.ledger.txs
    try:
        areas = service.bereiche_for(app.ledger, app.config)
        off, roles = service.assign_skipped(app.config, areas), service.account_roles(app.ledger, app.config)
        free = [a.uuid for b in areas if str(b["id"]) not in off for a in b["leaves"] if a.uuid in service.bank_accounts(roles)
                and (a.currency or "EUR") == "EUR"]
        want = []
        if free:
            from model import Tx
            from payments import add_months
            top, today = max([t.id for t in txs], default=0), run.w.today
            made = [(today - timedelta(d), -321.09, "Dachdecker Probe", "Rechnung 4711-20889") for d in (rnd.randint(8, 20), rnd.randint(0, 7))]
            made += [(add_months(today - timedelta(3), -i), -61.5 if i else -70.0, "Telefon Probe", "Anschluss") for i in range(rnd.randint(4, 9))]
            u = rnd.choice(free)
            app.ledger.txs = txs + [Tx(id=top + 1 + i, account_uuid=u, booking_date=d, value_date=d, amount=a, currency="EUR", name=n, purpose=p)
                                    for i, (d, a, n, p) in enumerate(made)]
            want = [("raised", "Telefon Probe", 70.0), ("twice", "Dachdecker Probe", 321.09)]
        code, r = run.call("/api/categories/doubts")
        t.assertEqual(code, 200, r)
        got = r["payments"]
        finite(got, "payments")
        rows = {x.id: x for x in app.ledger.txs}
        cents = lambda v: int(round(v * 100))
        t.assertEqual(len({f["key"] for f in got}), len(got))
        t.assertEqual(sorted((f["kind"], f["name"], f["amount"]) for f in got if f["name"].endswith(" Probe")), want)
        for f in got:
            mine = [rows[i] for i in f["ids"]]
            t.assertEqual([x["id"] for x in f["transactions"]], list(reversed(f["ids"])), f)
            t.assertEqual([cents(x["amount"]) for x in f["transactions"]], [cents(x.amount) for x in reversed(mine)], f)
            t.assertEqual({(x.currency or "EUR") for x in mine}, {f["currency"]}, f)
            t.assertTrue(f["name"] or f["kind"] in ("twice", "high"), f)
            t.assertLessEqual(max(x.booking_date for x in mine), run.w.today)
            a = [abs(cents(x.amount)) for x in mine]
            t.assertEqual({x.amount > 0 for x in mine}, {f["kind"] == "missing"}, f)
            t.assertEqual(cents(f["amount"]), a[-1], f)
            if f["kind"] == "twice":
                t.assertEqual((len(a), a[0]), (2, a[1]), f)
            elif f["kind"] == "raised":
                t.assertIn(cents(f["before"]), a + [cents(f["before"])] * (a.count(a[-1]) == len(a)), f)
                t.assertEqual(cents(f["per_year"]), (a[-1] - cents(f["before"])) * {"month": 12, "quarter": 4, "half": 2, "year": 1}[f["rhythm"]], f)
            elif f["kind"] == "high":
                t.assertGreater(a[-1], 3 * max(a[:-1]), f)
        t.assertEqual(run.call("/api/categories/unassigned")[1]["doubts"], r["groups_total"] + len(got))
        t.assertEqual([x["key"] for x in run.call("/api/reminders")[1]["payments"]], [x["key"] for x in got])
        if got:
            fine = rnd.choice(got)["key"]
            t.assertEqual(run.call("/api/categories/doubts", {"payments_ok": [fine, "unknown", 7]})[0], 200)
            t.assertEqual([x["key"] for x in run.call("/api/categories/doubts")[1]["payments"]], [x["key"] for x in got if x["key"] != fine])
            t.assertEqual(sorted(app.store.load("categories.json")["payment_ok"]), [fine])
        app.config["reminders"] = {"payments": False}
        t.assertEqual(run.call("/api/categories/doubts")[1]["payments"], [])
        t.assertEqual(run.call("/api/categories/unassigned")[1]["doubts"], r["groups_total"])
    finally:
        app.config, app.ledger.txs = was, txs
        app.store.save("categories.json", kat) if kat is not None else None
        app._unusual = None


def check_rent_unclaimed(t, ledger, cfg, today):
    """Rent no lease claims in this world, its properties let to made-up tenants: money in, booked below the property, on its area's
    accounts, each payment once, by payer to the cent -- every payer given to a lease of its property: nothing left, and all of it theirs."""
    from model import norm_cat
    bereiche = core.bereiche_for(ledger, cfg)
    txs = {tx.id: (b["id"], tx) for b in bereiche for a in b["leaves"] if not getattr(a, "group", False) for tx in ledger.transactions(a.uuid)}
    ims = {im["id"]: im for im in cfg.get("real_estate") or []}
    got, seen = leases.unclaimed(ledger, cfg, bereiche, today), set()
    for pid, rows in got.items():
        area = [leases.normalized(lz) for im in ims.values() if im.get("area") == ims[pid]["area"] for lz in im["leases"]]
        for r in rows:
            its = [txs[i] for i in r["ids"]]
            t.assertFalse(seen & set(r["ids"]), r); seen |= set(r["ids"])
            t.assertEqual((r["count"], r["sum"], r["last"]), (len(its), round(sum(tx.amount for _, tx in its), 2), max(tx.booking_date for _, tx in its).isoformat()))
            for owner, tx in its:
                t.assertEqual(owner, ims[pid]["area"]); t.assertGreater(tx.amount, 0)
                t.assertTrue(norm_cat(tx.category_path).startswith(norm_cat(ims[pid]["category"])), (tx.category_path, ims[pid]["category"]))
                t.assertFalse(any(leases.pays(lz, tx) for lz in area), r)
    given = copy.deepcopy(cfg)
    for im in given.get("real_estate") or []:
        im["leases"][0]["payers"] += [{"iban": r["iban"]} if r["iban"] else {"name": r["name"]} for r in got.get(im["id"], [])]
    left = leases.unclaimed(ledger, given, bereiche, today)
    t.assertEqual([r for rows in left.values() for r in rows if r["iban"] or len(r["name"].strip()) >= 3], [])


def check_property_worth(t, ledger, cfg, today):
    """What each property is worth by its rent, reckoned a second way from the leases and bookings as they stand: each month of last
    year its lease's last stage (net alone), the sum × the multiple exactly, its accounts on 31 December from today's balance
    back; unknown wherever a month has no lease, a lease cannot be read, its account is none or held nothing yet; booked as
    proposed it shows the worth, and nothing more is proposed."""
    from decimal import ROUND_HALF_UP, Decimal
    from model import Tx
    dec, year, out = lambda x: Decimal(repr(float(x))), today.year - 1, 0
    day, months = date(year, 12, 31), ["%d-%02d" % (year, m) for m in range(1, 13)]
    got = property_worth.overview(ledger, cfg, today, leases.unclaimed(ledger, cfg, core.bereiche_for(ledger, cfg), today))
    t.assertEqual(set(got), {str(im["id"]) for im in cfg.get("real_estate") or [] if im.get("worth_factor")})
    for im in cfg.get("real_estate") or []:
        w = got.get(str(im["id"]))
        if w is None:
            continue
        rent, let = Decimal(0), set()
        for lz in im.get("leases") or []:
            for m in months:
                if lz["start"] <= m and not (lz.get("end") and lz["end"] < m):
                    let.add(m)
                    rent += dec(max((r for r in lz["rents"] if r["from"] <= m), key=lambda r: r["from"])["net"])
        accs = {}
        for ref in [im.get("property_account")] + (im.get("accounts") or []):
            try:
                a = ledger.resolve(ref or ""); accs[a.uuid] = a
            except KeyError:
                accs[None] = None
        fine = None not in accs and not any(a.group or (a.currency or "EUR") != "EUR" for a in accs.values())
        held = None
        if fine:
            held = sum((dec(a.balance) - sum(dec(x.amount) for x in ledger.transactions(u) if x.booking_date > day) for u, a in accs.items()
                        if not ledger.transactions(u) or any(x.booking_date <= day for x in ledger.transactions(u))), Decimal(0)).quantize(Decimal("0.01"), ROUND_HALF_UP)
        known = fine and rent and len(let) == 12 and held > 0
        t.assertEqual(w["state"] != "unknown", bool(known), (w, held, sorted(let)))
        t.assertEqual(dec(w["rent"]), rent.quantize(Decimal("0.01"), ROUND_HALF_UP))
        if not known:
            t.assertTrue(w["why"] in ("account", "currency", "leases", "months", "before") and "worth" not in w, w)
            continue
        worth = (rent * dec(im["worth_factor"])).quantize(Decimal("0.01"), ROUND_HALF_UP)
        t.assertEqual((dec(w["worth"]), dec(w["held"]), dec(w["diff"])), (worth, held, worth - held), im["id"])
        t.assertEqual(w["state"], "fits" if abs(worth - held) < 1 else "offer")
        t.assertLessEqual(len(w["booking"]["purpose"]), 500)
        if w["state"] == "offer":
            out += 1
            a = ledger.accounts[w["account"]]
            led = type(ledger)({u: copy.copy(x) for u, x in ledger.accounts.items()}, list(ledger.txs) + [Tx(max([x.id for x in ledger.txs] + [0]) + 1, a.uuid, day, day, w["diff"], "EUR", **w["booking"])])
            led.accounts[a.uuid].balance = float(dec(a.balance) + dec(w["diff"]))
            t.assertEqual(property_worth.overview(led, cfg, today)[str(im["id"])]["state"], "fits")
    return out


def check_forms(t, run, rnd):
    """Steuer -> Anlage V on this world (each area, two of its years): the lines of every object add up to the tax page's result to
    the cent, what a line is made of to the line, the typed sums to the typed lines, a partnership's shares to its surplus; a
    category on the line you chose. The same with leases made up for its properties (another split of the rent, the same result)."""
    app = run.app
    ents = {e["uuid"]: e for e in ((app.dataset().get("tax") or {}).get("entities") or [])}
    mine = (app.config.get("tax") or {}).get("rental_rows") or {}
    cfg = copy.deepcopy(app.config)
    for im in cfg.get("real_estate") or []:
        rent = rnd.choice([350.0, 812.5, 1100.0, 99999.99])
        im["leases"] = [{"id": "l%d" % k, "tenant": "Mieter %d" % k, "units": [{"name": "Einheit", "kind": rnd.choice(["housing", "commercial", "parking"]), "area_sqm": 50}],
                         "start": "%d-01" % run.w.start.year, "rents": [{"from": "%d-01" % run.w.start.year, "net": rent, "utilities": rnd.choice([0, 88.88])}],
                         "payers": [{"name": rnd.choice(["Mieter", "GmbH", "a"])}]} for k in range(rnd.randint(1, 2))]
    leased = type("App", (), {"ledger": app.ledger, "config": cfg, "keep": lambda self, name, make, files=(): make(), "letters_issued": lambda self: []})()          # (nothing kept: worked out, no letter written)
    check_rent_unclaimed(t, app.ledger, cfg, run.w.today)
    nobody = copy.deepcopy(cfg)                  # (the same with leases that know no payer yet: all of the rent)
    for im in nobody.get("real_estate") or []:
        for lz in im["leases"]:
            lz["payers"] = []
    check_rent_unclaimed(t, app.ledger, nobody, run.w.today)
    valued = copy.deepcopy(cfg)                  # (the same with a multiple, some of them let from last year on or later)
    for im in valued.get("real_estate") or []:
        im["worth_factor"] = rnd.choice([0.5, 12, 18.75, 22, 33.3])
        if rnd.random() < 0.3:
            im["leases"][0].update(start="%d-%02d" % (run.w.today.year - 1, rnd.randint(1, 12)))
            im["leases"][0]["rents"][0]["from"] = im["leases"][0]["start"]
    check_property_worth(t, app.ledger, valued, run.w.today)
    check_property_worth(t, app.ledger, app.config, run.w.today)          # (the world's own)
    for area, e in sorted(ents.items()):
        for y in sorted({run.w.today.year, rnd.randint(run.w.start.year, run.w.today.year)}):
            check_distribution(t, run, area, y, e)
            code, r = run.call("/api/tax/forms?entity=%s&year=%d" % (urllib.parse.quote(area), y))
            t.assertEqual(code, 200, (area, y, r))
            t.assertEqual(r["form"] is None, e["kind"] not in rental_form.ENTITIES, (area, e["kind"]))
            if r["form"] is None:
                continue
            P = ((e.get("years") or {}).get(str(y)) or {}).get("properties_list") or {}
            for got in (r, service.rental_forms(leased, area, y)):
                if got["objects"] or not all("ohne Objekt" in n or "without property" in n for n in P):
                    t.assertAlmostEqual(got["result"], sum(p["result"] for p in P.values()), 2, (area, y))
                for o in got["objects"]:
                    rows = {x["row"]: x for x in o["rows"]}
                    t.assertEqual(o["diff"], 0.0, (area, y, o))
                    for x in o["rows"]:
                        if x["items"]:
                            t.assertAlmostEqual(sum(i["amount"] for i in x["items"]), x["amount"], 2, x)
                    t.assertEqual(rows["surplus"]["typed"], rows["sum_income"]["typed"] - rows["sum_costs"]["typed"])
                    t.assertEqual(rows["sum_income"]["typed"], sum(x["typed"] for k, x in rows.items() if k in rental_form.INCOME))
                    t.assertEqual(rows["sum_costs"]["typed"], sum(x["typed"] for k, x in rows.items() if k in rental_form.COSTS))
                    for c in o["categories"]:
                        t.assertEqual(c["own"], rental_form.chosen(c["path"], mine) != "", c)
                        t.assertEqual(c["row"], rental_form.chosen(c["path"], mine) or c["suggested"], c)
                if got["partners"] and (any(p["percent"] is None for p in got["partners"]) or abs(sum(p["percent"] for p in got["partners"]) - 100) < 1e-9):
                    t.assertAlmostEqual(sum(p["amount"] for p in got["partners"]), got["surplus"], 2, got["partners"])
            # the tax page's: each partner's part of the year, a year with a change split at it -- to the cent the objects' results
            J = (e.get("years") or {}).get(str(y)) or {}
            for p in J.get("partners") or []:
                t.assertAlmostEqual(sum(x["amount"] for x in p["steps"]), p["amount"], 2, p)
            if J.get("partners"):
                t.assertAlmostEqual(sum(p["amount"] for p in J["partners"]), sum(o["result"] for o in P.values()), 2, (area, y))
            for o in P.values():
                t.assertAlmostEqual(sum(o.get("split", [o["result"]])), o["result"], 2, o)


def check_tax_package(t, run, rnd):
    """The package for the tax advisor of an area and a year at random (after check_receipt_filter: a few receipts): its groups
    split the year's payments -- each in one group, the tax page's counted ones all in groups ticked at first, each group's sum
    that of its payments --, its receipts only those of these payments; made with groups and receipts at random: the overview
    names each payment of the groups chosen once, numbered in the order of the day, and the archive holds exactly the files of
    the receipts chosen, each once, under the number of its payment."""
    ents = [e for e in ((run.app.dataset().get("tax") or {}).get("entities") or []) if e.get("years")]
    if not ents:
        return
    e = rnd.choice(ents)
    y = rnd.choice(sorted(e["years"]))
    code, r = run.call("/api/tax/package?entity=%s&year=%s" % (urllib.parse.quote(e["uuid"]), y))
    t.assertEqual(code, 200, r)
    ids = [i for g in r["groups"] for i in g["ids"]]
    t.assertEqual(len(ids), len(set(ids)), "a payment in two groups")
    t.assertLessEqual(set(e["years"][y]["tx_ids"]), {i for g in r["groups"] if g["on"] for i in g["ids"]})
    txs = {x["id"]: x for x in run.call("/api/transactions?limit=100000")[1]["transactions"]}
    for g in r["groups"]:
        t.assertEqual(g["count"], len(g["ids"]))
        t.assertAlmostEqual(g["amount"], sum(txs[i]["amount"] for i in g["ids"]), 2, g["label"])
    t.assertTrue(all(x["tx_id"] in set(ids) for x in r["receipts"]))
    if not r["groups"]:
        return
    groups = rnd.sample(r["groups"], rnd.randint(1, len(r["groups"])))
    chosen = {i for g in groups for i in g["ids"]}
    pick = [x["id"] for x in r["receipts"] if rnd.random() < 0.7]
    code, res = run.call("/api/receipts/tax-package", {"year": y, "entity": e["uuid"], "groups": [g["key"] for g in groups], "receipts": pick, "create_folder": True})
    t.assertEqual(code, 200, res)
    order = sorted(chosen, key=lambda i: (txs[i]["date"], i))
    nr = {i: str(n).zfill(max(3, len(str(len(order))))) for n, i in enumerate(order, 1)}
    with zipfile.ZipFile(res["file"]) as z:
        files = [n for n in z.namelist() if n.startswith(("Belege/", "Receipts/"))]
        book = zipfile.ZipFile(io.BytesIO(z.read([n for n in z.namelist() if n.endswith(".xlsx")][0])))
        rows = book.read("xl/worksheets/sheet2.xml").decode()
    t.assertEqual(rows.count("<row "), len(order) + 1)
    # one file of several receipts (the same bytes uploaded twice, one file for several payments): in it once, under the number of
    # the first payment that has it
    from receipts import Belege
    bl = Belege(run.app.store, run.app.config)
    entry = {x.get("id"): x for x in bl.entries()}
    first: dict = {}
    for i in order:
        for x in r["receipts"]:
            if x["tx_id"] == i and x["id"] in pick and x["there"]:
                first.setdefault(os.path.realpath(bl.servable(entry[x["id"]]) or ""), nr[i])
    t.assertEqual(len(files), len(first), (files, first))
    t.assertEqual(len(files), len(set(files)))
    t.assertEqual(sorted(f.split("/", 1)[1].split("_", 1)[0].split("-")[0] for f in files), sorted(first.values()))


def check_amount_filter(t, run, rows, rnd):
    """The amount filter on this world (Umsätze & Belege, Kategorisieren): the amount with its sign from .. to, both included to the
    cent (expenses: up to 0, income: from 0), sent as a page or by hand sends it (a comma, -0, the wrong way round: swapped; not a
    number: no limit), with or without the strict direction (expenses below 0, income 0 and more: the assistant, the overview) --
    exactly the rows of the whole list that fit, in its order, their sum; under Kategorisieren exactly the open transactions that
    fit, the progress counting the same."""
    vals = sorted({round(x["amount"], 2) for x in rows}) or [0.0]
    cents = lambda v: int(round(v * 100))
    amount = {x["id"]: x["amount"] for x in rows}
    base = run.call("/api/categories/unassigned?limit=5000")[1]
    complete = len(base.get("groups") or []) == base.get("groups_total", 0) and not base.get("hint")
    for _ in range(6):
        way = rnd.choice(["", "", "out", "in"])
        pick = lambda d: rnd.choice([None, None, 0.0, rnd.choice(vals), -rnd.choice(vals), round(rnd.choice(vals) + d, 2)])
        lo, hi = pick(-0.01), pick(0.01)
        sent = lambda v: rnd.choice(["%.2f" % v, ("%.2f" % v).replace(".", ","), repr(v)] + (["-0"] if v == 0 else []))
        q = {"direction": way, "min": "" if lo is None else sent(lo), "max": rnd.choice(["", "abc"]) if hi is None else sent(hi)}
        a, b = lo, hi
        if a is not None and b is not None and a > b:
            a, b = b, a
        fits = lambda v: (way != "out" or v < 0) and (way != "in" or v >= 0) and (a is None or cents(v) >= cents(a)) and (b is None or cents(v) <= cents(b))
        want = [x for x in rows if fits(x["amount"])]
        r = run.call("/api/transactions?limit=100000&" + urllib.parse.urlencode(q))[1]
        t.assertEqual([x["id"] for x in r["transactions"]], [x["id"] for x in want], q)
        t.assertEqual(r["hits"], len(want), q)
        t.assertAlmostEqual(r["sum"], round(sum(x["amount"] for x in want if not x.get("currency")), 2), 2, q)
        if not complete:
            continue
        got = run.call("/api/categories/unassigned?limit=5000&" + urllib.parse.urlencode(q))[1]
        ids = sorted(i for g in got["groups"] for i in g["ids"])
        t.assertEqual(ids, sorted(i for g in base["groups"] for i in g["ids"] if fits(amount[i])), q)
        t.assertEqual(got["open"], len(ids), q)
        t.assertTrue(all(fits(x["amount"]) for g in got["groups"] for x in g["transactions"]), q)


def check_extra_columns(t, run, rows, rnd):
    """The list's columns chosen beyond its own on this world: some of them, in an order and with a filter at random -- the same
    rows in the same order as without them, each with what its details give of it (a booking Kontor plans: empty), only those asked."""
    cols = ["value_date", "booking_text", "e2e", "counter_iban", "comment"]
    want = rnd.sample(cols, rnd.randint(1, 5)) + rnd.choice([[], ["name"], ["nonsense"]])
    q = rnd.choice(["", "&sort=amount&dir=asc", "&direction=out", "&limit=50"])
    plain = run.call("/api/transactions?limit=100000" + q)[1]["transactions"]
    got = run.call("/api/transactions?limit=100000%s&extra=%s" % (q, ",".join(want)))[1]["transactions"]
    t.assertEqual([x["id"] for x in got], [x["id"] for x in plain], (want, q))
    asked = [c for c in cols if c in want]
    for x, y in zip(got, plain):
        t.assertEqual({k: v for k, v in x.items() if k not in asked}, y, x["id"])
    for x in rnd.sample(got, min(25, len(got))):
        if x["id"] <= 0:                     # a booking Kontor plans: nothing of MoneyMoney yet
            t.assertEqual({c: x[c] for c in asked}, {c: (None if c == "value_date" else "") for c in asked}, x)
            continue
        det = run.call("/api/transaction?id=%d" % x["id"])[1]
        t.assertEqual({c: x[c] for c in asked}, {c: det[c] for c in asked}, x["id"])


def check_parts(t, run, rnd):
    """The list of the transactions page in parts (loaded as it is scrolled), on this world with a filter, an order and an account
    at random: the parts of one list (its token), asked for in any order and of any size, put together are the list as one
    answer gives it -- each row at its place, with its receipts and balance, none twice, none left out; a part past the end is
    empty; the widest values the service names are the least and greatest of each currency (the column wide enough for rows not
    loaded); a list is kept only when asked for; another filter with the token, or a token not known: a list of its own."""
    q = rnd.choice(["", "&sort=amount&dir=asc", "&direction=out", "&sort=name&dir=desc", "&without_receipt=1", "&sort=category&dir=asc",
                    "&q=" + urllib.parse.quote(rnd.choice("aeinr"))])
    some = run.call("/api/transactions?limit=100000")[1]["transactions"]
    if some and "sort=" not in q and rnd.random() < 0.5:                  # one account in the order of time: with its balance after each
        q += "&account=" + rnd.choice(some)["account"]
    whole = run.call("/api/transactions?limit=100000" + q)[1]
    n, size = whole["hits"], rnd.randint(1, 40)
    t.assertNotIn("list", whole, q)
    first = run.call("/api/transactions?offset=0&limit=%d&list=new%s" % (size, q))[1]
    tok, parts = first["list"], {0: first["transactions"]}
    t.assertEqual((first["offset"], first["hits"], first["total"]), (0, n, whole["total"]), q)
    offs = list(range(size, n, size))
    rnd.shuffle(offs)
    for o in offs:
        r = run.call("/api/transactions?offset=%d&limit=%d&list=%s%s" % (o, size, tok, q))[1]
        t.assertEqual((r["list"], r["offset"], r["hits"], len(r["transactions"])), (tok, o, n, min(size, n - o)), (q, o))
        parts[o] = r["transactions"]
    t.assertEqual([u for o in sorted(parts) for u in parts[o]], whole["transactions"], q)
    past = run.call("/api/transactions?offset=%d&limit=5&list=%s%s" % (n + rnd.randint(0, 9), tok, q))[1]
    t.assertEqual((past["transactions"], past["offset"], past["list"]), ([], n, tok), q)
    for key in ("amount", "balance_after"):
        by = {}
        for u in whole["transactions"]:
            if u.get(key) is not None:
                by.setdefault(u.get("currency") or "", []).append(u[key])
        t.assertEqual(sorted(map(tuple, first["widest"][key])), sorted({(v, c) for c, vs in by.items() for v in (min(vs), max(vs))}), (key, q))
    # the longest texts the columns usually have: texts of the account's bookings (not only of the matches), the longest first, at most
    # six; what is longer than the first: none (accounts, areas) or at most a twentieth of the rows with a text (names, categories)
    acc = re.search(r"&account=([^&]+)", q)
    base = [u for u in run.call("/api/transactions?limit=100000")[1]["transactions"] if not acc or u["account"] == acc.group(1)]
    t.assertEqual(sorted(first["usual"]), ["account_name", "category", "category_end", "entity", "name"])
    for key, few in (("account_name", 0), ("entity", 0), ("name", 0.05), ("category", 0.05), ("category_end", 0.05)):
        have, us = [x for x in ((u["category"] or "").split(" / ")[-1] if key == "category_end" else u[key] or "" for u in base) if x], first["usual"][key]
        t.assertEqual(bool(us), bool(have), (key, q)); t.assertTrue(set(us) <= set(have) and len(us) == len(set(us)) <= (40 if key in ("account_name", "entity") else 6), (key, us))
        t.assertEqual([len(x) for x in us], sorted((len(x) for x in us), reverse=True))
        if us:
            t.assertLessEqual(sum(1 for x in have if len(x) > len(us[0])), len(have) * few, (key, q))
    other = run.call("/api/transactions?offset=0&limit=3&list=%s&year=1901%s" % (tok, q))[1]          # (another filter: none match)
    t.assertNotEqual(other["list"], tok); t.assertEqual(other["hits"], 0)
    for bad in ("0" * 16, "new", "x" * 99, "%00"):
        r = run.call("/api/transactions?offset=1&limit=3&list=%s%s" % (bad, q))[1]
        t.assertNotIn(r["list"], (tok, bad)); t.assertEqual(r["transactions"], whole["transactions"][1:4], (bad, q))


def check_selection(t, run, rnd):
    """The list's selection on this world, with a filter and an order at random: every match chosen (the heading's checkbox) --
    the ids of the matches in the list's order, each with its amount, currency and date as the list gives them; some chosen (for
    the exports) -- those matches alone, in the same order; all but some -- the others; ids that are no match change nothing."""
    q = rnd.choice(["", "&sort=amount&dir=asc", "&direction=out", "&without_receipt=1", "&q=" + urllib.parse.quote(rnd.choice("aeinr")), "&sort=name&dir=desc"])
    rows = run.call("/api/transactions?limit=100000" + q)[1]["transactions"]
    sel = run.call("/api/transactions?select=1" + q)[1]
    t.assertEqual(sel["hits"], len(rows), q)
    t.assertEqual(sel["selection"], [[x["id"], x["amount"], x.get("currency") or "", x["date"]] for x in rows], q)
    ids = [x["id"] for x in rows]
    some = rnd.sample(ids, min(len(ids), rnd.randint(0, 30))) + [10 ** 9 + rnd.randint(1, 99)]          # (and one that is no booking)
    for key, keep in (("sel", lambda i: i in some), ("unsel", lambda i: i not in some)):
        got = run.call("/api/transactions?limit=100000&%s=%s%s" % (key, ",".join(map(str, some)), q))[1]
        t.assertEqual([x["id"] for x in got["transactions"]], [i for i in ids if keep(i)], (key, q))
        t.assertEqual(got["hits"], len([i for i in ids if keep(i)]), (key, q))
        code, raw = run.call("/api/export/transactions.xlsx?area=&mode=months&%s=%s%s" % (key, ",".join(map(str, some)), q), raw=True)
        t.assertEqual(code, 200, (key, q))
        with zipfile.ZipFile(io.BytesIO(raw)) as z:                                        # the file: the heading and those rows alone
            t.assertEqual(z.read("xl/worksheets/sheet1.xml").decode().count("<row "), 1 + len([i for i in ids if keep(i)]), (key, q))
    # the columns the table shows, at random and in any order: those in the file, in that order -- each date Excel's date of that
    # day, each amount the row's in its currency (euros: "€", another: its code), the receipts a whole number
    import table_text as X
    keys = ["date", "value_date", "entity", "account", "name", "purpose", "booking_text", "e2e", "counter_iban", "comment", "amount", "category", "receipts"]
    cols = rnd.sample(keys, rnd.randint(1, len(keys)))
    some = rnd.sample(ids, min(len(ids), rnd.randint(1, 12))) if ids else []
    code, raw = run.call("/api/export/transactions.xlsx?area=&mode=months&sel=%s&cols=%s%s" % (",".join(map(str, some)), ",".join(cols), q), raw=True)
    t.assertEqual(code, 200, (cols, q))
    cells = X.read_xlsx(raw)["sheets"][0]["cells"]
    t.assertEqual(len([c for (r, c) in cells if r == 0]), len(cols), (cols, q))
    rows = [x for x in rows if x["id"] in set(some)]
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        styles, sheet = z.read("xl/styles.xml").decode(), z.read("xl/worksheets/sheet1.xml").decode()
    codes = dict(re.findall(r'<numFmt numFmtId="(\d+)" formatCode="([^"]*)"/>', styles))
    xfs = re.findall(r'<xf numFmtId="(\d+)" fontId="\d" fillId="0" borderId="0" xfId="0"', styles)
    for i, x in enumerate(rows, start=1):
        for j, c in enumerate(cols):
            got = cells.get((i, j))
            if c == "date":
                t.assertEqual(got[:2], ("d", x["date"]), (i, cols, q))
            elif c == "receipts":
                t.assertEqual((got[0], got[1]), ("n", str(x["receipts"])), (i, cols, q))
            elif c == "amount":
                t.assertAlmostEqual(float(got[1]), x["amount"], places=2, msg=(i, cols, q))
                ref = "%s%d" % (chr(65 + j), i + 1)
                fmt = codes.get(xfs[int(re.search(r'<c r="%s" s="(\d+)"' % ref, sheet).group(1))], "")
                t.assertIn("&quot;%s&quot;" % ("€" if not x.get("currency") else x["currency"]), fmt, (i, cols, q))


def check_mm_reread(t, run):
    """Reading MoneyMoney's database again on this world (core.merge_mm_history, 3.18.180): each account the new read
    recognised holds exactly what it read now -- months, opening, securities, days, never mixed with the earlier read --, each
    one it missed keeps all the earlier read had of it (named as kept, in that read's order), nothing else is in it; an
    earlier file of any shape never stops it. Served: a kept depot's history still shows the earlier read's months."""
    import copy
    import random
    led = run.app.ledger
    rnd = random.Random(len(run.w.accounts) * 104729 + len(run.w.txs))          # (its own: the checks before keep their draws)
    leaves = [a for a in led.accounts.values() if not a.group]
    if not leaves:
        return
    today = run.w.today
    month = lambda n: "%04d-%02d" % ((today.year * 12 + today.month - 1 - n) // 12, (today.year * 12 + today.month - 1 - n) % 12 + 1)

    def read(us):
        out = {k: {} for k in core.MM_HISTORY_PARTS}
        for u in us:
            out["accounts"][u] = {month(n): round(rnd.uniform(-5e5, 5e5), 2) for n in rnd.sample(range(1, 40), rnd.randint(1, 6))}
            if rnd.random() < 0.7:
                out["opening"][u] = round(rnd.uniform(-1e4, 1e4), 2)
            if (u in led.accounts and led.accounts[u].portfolio) or rnd.random() < 0.2:
                out["days"][u] = {(today - timedelta(days=rnd.randint(1, 900))).isoformat(): round(rnd.uniform(0, 1e6), 2) for _ in range(rnd.randint(0, 5))}
                if rnd.random() < 0.5:
                    out["securities"][u] = [{"name": "Unbenannt %d" % i, "amounts": {month(1): 1.0}} for i in range(rnd.randint(1, 3))]
        return out
    gone = "00000000-0000-4000-8000-%012d" % rnd.randint(0, 10 ** 9)          # an account no longer in MoneyMoney
    for _ in range(4):
        before = rnd.sample(leaves, rnd.randint(0, len(leaves)))
        now = rnd.sample(leaves, rnd.randint(0, len(leaves)))
        prev = read([a.uuid for a in before] + ([gone] if rnd.random() < 0.3 else []))
        if rnd.random() < 0.2:
            prev["accounts"][rnd.choice(leaves).uuid] = {}                     # (an empty entry: nothing to keep)
        found = read([a.uuid for a in now])
        shape = rnd.choice(("as read", "none", "list", "parts missing"))
        given = {"as read": prev, "none": None, "list": [], "parts missing": {"accounts": prev["accounts"]}}[shape]
        alive = rnd.choice((None, set(led.accounts), {a.uuid for a in rnd.sample(leaves, rnd.randint(0, len(leaves)))}))
        out, kept = core.merge_mm_history(copy.deepcopy(given), copy.deepcopy(found), "2026-01-01 00:00", alive)
        old = given if isinstance(given, dict) else {}
        want_kept = [u for u, v in (old.get("accounts") or {}).items() if u not in found["accounts"] and isinstance(v, dict) and v
                     and (alive is None or u in alive)]
        t.assertEqual(kept, want_kept, shape)
        t.assertEqual(set(out["accounts"]), set(found["accounts"]) | set(want_kept), shape)
        for k in core.MM_HISTORY_PARTS:
            for u in found["accounts"]:
                t.assertEqual(out[k].get(u), found[k].get(u), (shape, k))
            for u in want_kept:
                t.assertEqual(out[k].get(u), (old.get(k) or {}).get(u), (shape, k))
    # served: a depot the new read missed still shows the earlier read's months in its history
    depots = [a for a in leaves if a.portfolio]
    if not depots:
        return
    dep = rnd.choice(depots)
    keep = run.app.store.load(core.MM_HISTORY_FILE, None)
    try:
        prev = read([dep.uuid])
        out, kept = core.merge_mm_history(prev, read([a.uuid for a in leaves if a is not dep and rnd.random() < 0.5]), "2026-01-01 00:00", set(led.accounts))
        t.assertEqual(kept, [dep.uuid])
        run.app.store.save(core.MM_HISTORY_FILE, out)
        code, h = run.call("/api/history?account=" + dep.uuid)
        t.assertEqual(code, 200)
        t.assertEqual(h["moneymoney"], prev["accounts"][dep.uuid])
    finally:
        if keep is None:
            run.app.store.delete(core.MM_HISTORY_FILE)
        else:
            run.app.store.save(core.MM_HISTORY_FILE, keep)


def check_balance_chart(t, run):
    """The chart above the transactions on this world (/api/transactions/balance): the balance at the end of each day with
    bookings -- of one account the column Saldo's last of that day, today's balance at the end; of a group or any accounts the
    sum, each day to the cent against the ledger's own way back (Ledger.balance_at), an account counting from its first booking
    when everything was read; other currencies left out (named), never estimated; a period: only its days, the balance before
    it as the day before's. A depot or a history from balances (3.18.55): on any day the balance sheet's month ends -- a depot
    its last known one (today's from today on; before the first, MoneyMoney's opening if its record starts there, else unknown:
    then left out beside others, named with that month), another account its bookings moved by what its month's end adds."""
    import copy
    import random
    led, cfg = run.app.ledger, run.app.config
    rnd = random.Random(len(run.w.accounts) * 7919 + len(run.w.txs))          # (its own: the checks before keep their draws)
    full = int(((cfg.get("balance") or {}).get("months_back", 0) or 0)) <= 0
    today = run.w.today
    cur = "%04d-%02d" % (today.year, today.month)
    srcs, mmh, own = {}, {}, {}

    def read_settings():
        srcs.clear()
        for ref, src in ((cfg.get("balance") or {}).get("history_source") or {}).items():
            try:
                if src in ("transactions", "balances"):
                    srcs[led.resolve(ref).uuid] = src
            except KeyError:
                pass
        mmh.clear()
        mmh.update(run.app.store.load_shared(core.MM_HISTORY_FILE, {}) or {})
        own.clear()
        own.update((run.app.store.load_shared("state.json", {}) or {}).get("depot_days") or {})
        hists.clear()
    from_bal = lambda u: srcs.get(u, "balances" if led.accounts[u].portfolio else "transactions") == "balances"
    hists = {}
    read_settings()
    hist = lambda u: hists.get(u) or hists.setdefault(u, run.call("/api/history?account=" + u)[1])
    me = lambda mk: (date(int(mk[:4]), int(mk[5:7]), 1) + timedelta(days=31)).replace(day=1) - timedelta(days=1)
    curve = lambda ids, frm="", to="": run.call("/api/transactions/balance?" + urllib.parse.urlencode({"accounts": ",".join(ids), "from": frm, "to": to}))[1]
    first = first_day = {u: min((x.booking_date for x in led.transactions(u)), default=None) for u in led.accounts}

    def ref(u, d):          # the balance at the end of day d as the chart must have it; None: unknown
        a = led.accounts[u]
        if not from_bal(u):
            return 0.0 if full and first[u] and d < first[u] else led.balance_at(u, d)
        h = hist(u)
        am = h["amounts"]
        if a.portfolio:          # the latest value known by d: a day's (MoneyMoney's over Kontor's record), a month's end as in the balance sheet
            if d >= today:
                return round(a.balance, 2)
            known = {}
            for row in (own.get(u) or {}, (mmh.get("days") or {}).get(u) or {}):
                known.update({date.fromisoformat(k): v for k, v in row.items() if date.fromisoformat(k) < today})
            known.update({me(k): am[k] for k in h["anchor"] if k < cur and am.get(k) is not None})
            ks = [x for x in known if x <= d]
            if ks:
                return round(known[max(ks)], 2)
            op, mm = (mmh.get("opening") or {}).get(u), [k for k, v in ((mmh.get("accounts") or {}).get(u) or {}).items() if v is not None]
            return op if op is not None and mm and h["anchor"][0] >= min(mm) else None
        mk = max("%04d-%02d" % (d.year, d.month), min(am))
        return round(led.balance_at(u, d) + (0.0 if mk >= cur else round(am[mk] - led.balance_at(u, me(mk)), 2)), 2)

    def at_every_day(r, counted, what):          # on sampled days, every point's and every month's end: the sum of ref
        s, e = date.fromisoformat(r["start"]), date.fromisoformat(r["end"])
        at = lambda d: next((v for x, v in reversed(r["points"]) if x <= d.isoformat()), r["opening"])
        want = lambda d: [ref(u, d) for u in counted]
        o = want(s - timedelta(days=1))
        t.assertNotIn(None, o, (what, "opening"))
        t.assertEqual(r["opening"], round(sum(o), 2), (what, "opening"))
        span = (e - s).days
        days = {s + timedelta(days=rnd.randint(0, span)) for _ in range(30)} | {date.fromisoformat(x) for x, _ in rnd.sample(r["points"], min(30, len(r["points"])))}
        m = date(s.year, s.month, 1)
        while m <= e and len(days) < 120:
            days.add(me("%04d-%02d" % (m.year, m.month)))
            m = (m + timedelta(days=31)).replace(day=1)
        for d in sorted(x for x in days if s <= x <= e):
            w = want(d)
            t.assertNotIn(None, w, (what, d))
            t.assertEqual(at(d), round(sum(w), 2), (what, d))

    def left_out_right(r, ids):
        out = {x["uuid"]: x for x in r["left_out"]}
        for u, x in out.items():
            a = led.accounts[u]
            t.assertIn(x["why"], ("currency", "from"), a.name)
            if x["why"] == "currency":
                t.assertNotEqual((a.currency or "EUR").upper(), r["currency"] or "EUR", a.name)
            else:          # a depot unknown before its first known day: named with its month
                t.assertTrue(a.portfolio and from_bal(u), a.name)
                days = list(own.get(u) or {}) + list((mmh.get("days") or {}).get(u) or {})
                first = min([x2 for x2 in days if x2 < today.isoformat()] + [me(hist(u)["anchor"][0]).isoformat() if hist(u)["anchor"][0] < cur else today.isoformat()])
                t.assertEqual(x["from"], first[:7], a.name)
                if r["start"]:
                    t.assertGreaterEqual(first, r["start"], a.name)
        counted = [u for u in dict.fromkeys(ids) if u not in out and not led.accounts[u].group]
        t.assertEqual(r["counted"], len(counted), ids)
        # what begins within the days shown (its first booking, nothing on it before or everything read): named, with its balance that evening
        s, e = (date.fromisoformat(r["start"]), date.fromisoformat(r["end"])) if r["start"] else (today, today)
        new = {u: first_day[u] for u in counted if not from_bal(u) and first_day[u] and s < first_day[u] <= e
               and (full or abs(led.balance_at(u, first_day[u] - timedelta(days=1))) < 0.005)}
        t.assertEqual({x["uuid"]: (x["name"], x["day"], x["amount"]) for x in r["begins"]},
                      {u: (led.accounts[u].name, d.isoformat(), led.balance_at(u, d)) for u, d in new.items()}, ids)
        t.assertEqual([x["day"] for x in r["begins"]], sorted(x["day"] for x in r["begins"]))
        return counted

    leaves = [u for u, a in led.accounts.items() if not a.group]
    groups = [u for u, a in led.accounts.items() if a.group]

    def sweep(singles):
        for u in singles:
            acc, r = led.accounts[u], curve([u])
            col = run.call("/api/transactions?limit=100000&account=" + u)[1]
            if not col["balance_column"]:          # a depot or a history from balances: the balance sheet's month ends
                counted = left_out_right(r, [u])
                if counted and r["start"]:
                    at_every_day(r, counted, acc.name)
                continue
            t.assertEqual((r["counted"], r["left_out"], r["currency"]), (1, [], "" if (acc.currency or "EUR").upper() == "EUR" else acc.currency.upper()), acc.name)
            closing = {}
            for x in col["transactions"]:          # newest first: a day's first row with a balance is its closing balance
                if x.get("balance_after") is not None and x["date"] not in closing:
                    closing[x["date"]] = x["balance_after"]
            t.assertEqual(dict(r["points"]), {d: v for d, v in closing.items() if r["start"] <= d <= r["end"]}, acc.name)
            if r["points"] and r["end"] >= max(closing):
                t.assertEqual(r["points"][-1][1], round(acc.balance, 2), acc.name)
        picks = [[x.uuid for x in led.descendants(g)] for g in rnd.sample(groups, min(2, len(groups)))]
        picks += [rnd.sample(leaves, min(len(leaves), rnd.randint(2, 6))) for _ in range(2)]
        for ids in picks:
            days = sorted({x.booking_date for u in ids for x in led.transactions(u)})
            periods = [("", "")]
            if days:
                a, b = sorted(rnd.sample(days, 2)) if len(days) > 1 else (days[0], days[0])
                periods.append(((a - timedelta(days=rnd.randint(0, 40))).isoformat(), (b + timedelta(days=rnd.randint(0, 40))).isoformat()))
            for frm, to in periods:
                r = curve(ids, frm, to)
                counted = left_out_right(r, ids)
                if not r["start"]:
                    continue
                s, e = date.fromisoformat(r["start"]), date.fromisoformat(r["end"])
                t.assertTrue((not frm or r["start"] >= frm) and (not to or r["end"] <= to) and s <= e, (frm, to, r["start"], r["end"]))
                at_every_day(r, counted, (ids, frm, to))
                plain = [u for u in counted if not from_bal(u)]
                want = sorted({x.booking_date for u in plain for x in led.transactions(u) if s <= x.booking_date <= e})
                got = [p[0] for p in r["points"]]
                if len(plain) == len(counted):          # only accounts from bookings: a point on each day with bookings, no other
                    t.assertEqual(got, [d.isoformat() for d in want], (ids, frm, to))
                else:
                    t.assertFalse({d.isoformat() for d in want} - set(got), (ids, frm, to))
                for d, v in rnd.sample(r["points"], min(40, len(r["points"]))):
                    t.assertEqual(v, round(sum(ref(u, date.fromisoformat(d)) for u in counted), 2), (ids, d))
    sweep(rnd.sample(leaves, min(5, len(leaves))))
    # balances entered (Konten & Regeln): month ends of a depot or two (MoneyMoney's opening before them in half of the worlds),
    # an account from bookings switched to its history from balances with a month's end moved -- the same checks once more
    depots = [u for u in leaves if led.accounts[u].portfolio and from_bal(u)]
    booked = [u for u in leaves if not led.accounts[u].portfolio and not from_bal(u) and led.transactions(u)]
    if not depots and not booked:
        return
    was = run.app.store.load_shared("state.json", {}) or {}
    keep = (copy.deepcopy(was.get("history") or {}), copy.deepcopy(dict(mmh)), copy.deepcopy(cfg.get("balance")), copy.deepcopy(was.get("depot_days") or {}))
    months = sorted("%04d-%02d" % (y, m + 1) for y, m in (divmod(today.year * 12 + today.month - 1 - n, 12) for n in range(1, 20)))          # the last 19 months
    entered = {u: {k: round(led.accounts[u].balance * (0.6 + rnd.random() * 0.5), 2) for k in rnd.sample(months, 3)} for u in depots[:2]}
    switched = rnd.sample(booked, min(1, len(booked)))
    for u in switched:
        k = rnd.choice(months)
        entered[u] = {k: round(led.balance_at(u, me(k)) + rnd.choice((-1, 1)) * rnd.randint(1, 500000) / 100, 2)}
        cfg.setdefault("balance", {}).setdefault("history_source", {})["%s | %s" % (u, led.accounts[u].name)] = "balances"

    # a value per day of a depot: Kontor's own record on some days, MoneyMoney's on others (some days both: MoneyMoney's counts)
    day = lambda: today - timedelta(days=rnd.randint(1, 560))
    recorded = {u: {day().isoformat(): round(led.accounts[u].balance * (0.6 + rnd.random() * 0.5), 2) for _ in range(rnd.randint(0, 8))} for u in depots[:2]}

    def put(st):
        st.setdefault("history", {}).update(copy.deepcopy(entered))
        for u, row in recorded.items():
            st.setdefault("depot_days", {}).setdefault(u, {}).update(row)
    try:
        run.app.store.update("state.json", put, {})
        if depots and rnd.random() < 0.5:
            first = min(entered[depots[0]])
            mine = {k: v for k, v in recorded[depots[0]].items() if k[:7] >= first}
            mm_days = {**{k: round(v * 1.01, 2) for k, v in list(mine.items())[:2]}, **{day().isoformat(): round(led.accounts[depots[0]].balance * 0.9, 2) for _ in range(3)}}
            run.app.store.save(core.MM_HISTORY_FILE, {"accounts": {depots[0]: {first: entered[depots[0]][first]}}, "opening": {depots[0]: 0.0},
                                                      "days": {depots[0]: {k: v for k, v in mm_days.items() if k[:7] >= first}}})
        read_settings()
        sweep(depots[:2] + switched)
    finally:
        def restore(st):          # only what was entered here, as it was
            for key, was_there, which in (("history", keep[0], entered), ("depot_days", keep[3], recorded)):
                h = st.setdefault(key, {})
                for u in which:
                    if u in was_there:
                        h[u] = was_there[u]
                    else:
                        h.pop(u, None)
        run.app.store.update("state.json", restore, {})
        run.app.store.save(core.MM_HISTORY_FILE, keep[1])
        if keep[2] is None:
            cfg.pop("balance", None)
        else:
            cfg["balance"] = keep[2]


def check_account_list(t, run, rows, rnd):
    """The account list beside the transactions on this world: an account's own transactions with the balance after each,
    backwards from today's balance to the cent -- every month's end as the balance sheet has it, none beside a pending one or
    one Kontor only plans; a depot or a history from balances: none; a group: the transactions of every account below it."""
    led = run.app.ledger
    by_balances = set()
    for ref, src in ((run.app.config.get("balance") or {}).get("history_source") or {}).items():
        try:
            if src == "balances":
                by_balances.add(led.resolve(ref).uuid)
        except KeyError:
            pass
    leaves = [a for a in run.w.accounts if not a["group"]]
    for a in rnd.sample(leaves, min(5, len(leaves))):
        uuid, acc = a["uuid"], led.accounts.get(a["uuid"])
        r = run.call("/api/transactions?limit=100000&account=" + uuid)[1]
        got = r["transactions"]
        t.assertEqual([x["id"] for x in got], [x["id"] for x in rows if x["account"] == uuid], a["name"])
        t.assertEqual(r["balance_column"], acc is not None and not acc.portfolio and uuid not in by_balances, a["name"])
        if not r["balance_column"]:
            t.assertTrue(all("balance_after" not in x for x in got))
            continue
        shown = [x for x in got if x["balance_after"] is not None]
        t.assertTrue(all(not x["booked_count"] or x["id"] <= 0 for x in got if x["balance_after"] is None), a["name"])
        if shown:
            t.assertEqual(shown[0]["balance_after"], round(acc.balance, 2), a["name"])
        for p, q in zip(shown, shown[1:]):
            t.assertEqual(q["balance_after"], round(p["balance_after"] - p["amount"], 2), (a["name"], q["id"]))
        months = sorted({x["date"][:7] for x in shown})
        ends = led.month_end_balances(uuid, [(int(m[:4]), int(m[5:])) for m in months])
        for m in months:
            t.assertEqual(next(x for x in shown if x["date"][:7] <= m)["balance_after"], ends[m], (a["name"], m))
        asc = run.call("/api/transactions?limit=100000&sort=date&dir=asc&account=" + uuid)[1]["transactions"]
        t.assertEqual([(x["id"], x["balance_after"]) for x in asc], [(x["id"], x["balance_after"]) for x in got][::-1], a["name"])
    groups = [a for a in run.w.accounts if a["group"] and a["uuid"] in led.accounts]
    for g in rnd.sample(groups, min(3, len(groups))):
        below = {x.uuid for x in led.descendants(g["uuid"])}
        r = run.call("/api/transactions?limit=100000&account=" + g["uuid"])[1]
        t.assertFalse(r["balance_column"])
        t.assertEqual([x["id"] for x in r["transactions"]], [x["id"] for x in rows if x["account"] in below], g["name"])


def check_booking_by_hand_waits(t, run, form, key, n0):
    """... with MoneyMoney closed or locked: two alike wait (nothing in MoneyMoney, in the list nor in a balance), both are booked once
    it runs, exactly as typed, each once; a third like them, typed there by hand meanwhile: not booked, said and dropped."""
    w, app = run.w, run.app
    path, factory = "/api/transactions/manual", app.bridge_factory
    states = lambda: sorted(x["state"] for x in run.call(path)[1]["items"])

    def closed(dry_run=True, timeout=0):
        raise (MoneyMoneyNotRunning if n0 % 2 else MoneyMoneyLocked)("closed (a test)")

    def opened():
        app.bridge_factory = factory
        app.flush_by_hand(); run.wait_report()
    ready, app.mm_ready = app.mm_ready, lambda: False          # (booked when told to here, not by the look beside it)
    try:
        app.bridge_factory = closed
        two = [dict(form, key=key()) for _ in range(2)]
        for f in two:
            code, r = run.call(path, f)
            t.assertEqual((code, r.get("ok"), r.get("waits")), (200, True, True), r)
        t.assertEqual(states(), ["waits", "waits"])
        with w.lock:
            t.assertEqual(len(w.txs), n0, "in MoneyMoney though it was closed")
        opened()
        with w.lock:
            new = [dict(x) for x in w.txs[n0:]]
        t.assertEqual([(x["accountUuid"], x["amount"], x["name"], x["purpose"]) for x in new], [(form["account"], form["amount"], form["name"], form["purpose"])] * 2)
        t.assertEqual(states(), [])
        t.assertEqual([run.call(path, f)[1].get("again") for f in two], [True, True])
        app.bridge_factory = closed
        third = dict(form, key=key()); run.call(path, third)
        with w.lock:
            w._id += 1
            w.txs.append(dict(new[0], id=w._id, name="Dort getippt", purpose=""))
            next(a for a in w.accounts if a["uuid"] == form["account"])["balance"][0][0] += form["amount"]
        opened(); opened()
        t.assertEqual(states(), ["there"])
        with w.lock:
            t.assertEqual(len(w.txs), n0 + 3, "booked beside the same one typed there")
        t.assertEqual(run.call(path + "/withdraw", {"keys": [third["key"]]})[1].get("withdrawn"), 1)
        t.assertEqual(states(), [])
    finally:
        app.bridge_factory, app.mm_ready = factory, ready


def check_booking_by_hand(t, run):
    """Buchung von Hand on this world, last (it changes the world): into an offline account exactly what was typed, once -- the same
    form again gets the first answer and writes nothing -- read again and in the list (with the balance after it, today's balance
    at the top); a category only by MoneyMoney's path; into an account with a bank, a depot or a group: refused, nothing written."""
    import random
    import mm_categories
    w, app = run.w, run.app
    led = app.ledger
    rnd = random.Random(len(w.txs) * 31 + len(w.accounts))
    key = lambda: "dw%018d" % rnd.randrange(10 ** 18)
    ok = [u for u, a in led.accounts.items() if not a.group and led.writable(u, app.config)]
    with w.lock:
        n0 = len(w.txs)
    for u in rnd.sample([u for u in led.accounts if u not in ok], min(4, len(led.accounts) - len(ok))):
        code, r = run.call("/api/transactions/manual", {"key": key(), "account": u, "date": w.today.isoformat(), "name": "Hand", "amount": -1.0})
        t.assertEqual(code, 403, (led.accounts[u].name, r))
    with w.lock:
        t.assertEqual(len(w.txs), n0, "a booking by hand where none may go")
    if not ok:
        return
    u = rnd.choice(ok)
    since = getattr(led, "since", None) or w.start
    day = w.today - timedelta(days=rnd.randint(0, max(0, min(400, (w.today - max(since, w.start)).days))))
    idx = mm_categories.index(app.categories_raw)
    cats = sorted(p for p, c in idx.items() if mm_categories.assignable(idx, p) is None)
    cat = rnd.choice(cats) if cats and rnd.random() < 0.7 else ""
    form = {"key": key(), "account": u, "date": day.isoformat(), "name": "Hand " + D.LONG_WORD[:rnd.randint(1, 40)],
            "purpose": rnd.choice(["", "Zweck", "Zeile 1\nZeile 2", "ä" * 500]), "amount": round(rnd.choice([-1, 1]) * rnd.uniform(0.01, 99999.99), 2), "category": cat}
    code, r = run.call("/api/transactions/manual", form)
    t.assertEqual((code, r.get("ok")), (200, True), r)
    t.assertEqual(run.call("/api/transactions/manual", form)[1].get("again"), True)
    t.assertEqual(run.call("/api/transactions/manual", dict(form, amount=round(form["amount"] + 0.01, 2)))[0], 409)      # its key, other figures
    t.assertEqual(run.call("/api/transactions/manual", dict(form, key=key(), amount=form["amount"] + 0.005))[0], 400)    # more than cents
    check_booking_by_hand_waits(t, run, dict(form, amount=round(form["amount"] + 7.77, 2)), key, n0 + 1)
    with w.lock:
        w.txs, more = w.txs[:n0 + 1], w.txs[n0 + 1:]          # (what waited, taken out again: the checks below look at the first one)
        next(a for a in w.accounts if a["uuid"] == u)["balance"][0][0] -= sum(x["amount"] for x in more)
    app.set_ledger(service.refresh_accounts(w.bridge(False), app.ledger, app.config, w.today, {u}))
    with w.lock:
        t.assertEqual(len(w.txs), n0 + 1, "booked once")
        new = dict(w.txs[-1])
    t.assertEqual((new["accountUuid"], new["amount"], new["name"], new["purpose"], new["categoryPath"]),
                  (u, form["amount"], form["name"], form["purpose"], idx[cat]["mm_path"] if cat else ""))          # (as MoneyMoney writes it: a name with " / " or "›" as typed there)
    t.assertNotIn("#kontor", (new["purpose"] + new["name"]).lower())
    run.wait_report()
    r = run.call("/api/transactions?limit=100000&account=" + u)[1]
    row = next((x for x in r["transactions"] if x["id"] == new["id"]), None)
    t.assertIsNotNone(row, "not in the list after the booking"); t.assertEqual(row["amount"], form["amount"])
    if r["balance_column"]:
        shown = [x for x in r["transactions"] if x["balance_after"] is not None]
        with w.lock:
            held = round(next(a for a in w.accounts if a["uuid"] == u)["balance"][0][0], 2)
        t.assertEqual(shown[0]["balance_after"], held, "today's balance at the top")
        for p, q in zip(shown, shown[1:]):
            t.assertEqual(q["balance_after"], round(p["balance_after"] - p["amount"], 2))


def tool_calls(w, ds):
    """The assistant's reading tools with arguments from this world: every area, account and month the user could name --
    the first and the last, one before the world began, the year's end and start."""
    names = [a["name"] for a in w.config("")["areas"]]
    accs = [a["name"] for a in w.accounts if not a["group"]]
    now, first = w.today.strftime("%Y-%m"), w.start.strftime("%Y-%m")
    before = D.months_back(w.start, 2).strftime("%Y-%m")
    dec, jan = "%d-12" % (w.today.year - 1), "%d-01" % w.today.year
    year = str(w.today.year)
    out = [("calculate", {"expression": "99999999.99 * 12 + 0.01"}), ("get_overview", {}), ("get_status", {}), ("get_securities", {}),
           ("list_accounts", {}), ("get_rules", {}), ("get_categories", {}), ("get_categories", {"text": D.LONG_WORD}), ("get_uncategorized", {}),
           ("get_auto_bookings", {}), ("get_real_estate", {}), ("get_real_estate", {"year": year}), ("get_planning", {}), ("get_tax", {}),
           ("get_deadlines", {}), ("get_deadlines", {"from": now, "to": now}), ("get_deadlines", {"text": D.LONG_WORD}),
           ("get_company_books", {}), ("get_company_value", {}), ("get_vat", {}), ("get_distribution", {}), ("get_actions", {}), ("get_actions", {"text": D.LONG_WORD}), ("get_actions", {"from": before, "to": now}),
           ("search_help", {"query": "Fremdwährung"}), ("search_help", {"query": D.LONG_WORD}), ("get_current_page", {}),
           ("read_kontor_files", {}), ("read_kontor_files", {"find": "Anteilswertanpassung"}), ("read_kontor_files", {"find": D.LONG_WORD}),
           ("read_kontor_files", {"find": '"', "in": "src"}), ("read_kontor_files", {"file": "rules.py", "line": 1}),
           ("read_kontor_files", {"file": "assistant.py", "line": 10 ** 6, "lines": 150}), ("read_kontor_files", {"file": "CHANGELOG.md", "lines": 150}),
           ("read_kontor_files", {"file": (accs or [D.LONG_WORD])[0]}), ("read_kontor_files", {"find": (accs or [D.LONG_WORD])[-1], "in": "docs"}),
           ("read_kontor_files", {"find": "read_kontor_files", "in": "security.md"}), ("read_kontor_files", {"file": "security.md", "line": 13, "part": 5}),
           ("search_transactions", {"text": D.LONG_WORD}), ("search_transactions", {"text": "Umschichtung"}), ("search_transactions", {"text": "Dividende"}),
           ("search_transactions", {"uncategorized": True}), ("search_transactions", {"from": dec, "to": jan}),
           ("get_cashflow", {"from": before, "to": now, "group_by": "month", "detail": "categories"}), ("get_changes", {}),
           *[("compare", dict(x, what=k)) for k in ("areas", "properties", "companies") for x in ({}, {"periods": [year, dec[:4]]}, {"periods": [before, now], "positions": True}, {"names": [D.LONG_WORD]})],
           ("get_net_worth_drivers", {"from": dec, "to": jan})]
    for n in names:
        out += [("get_overview", {"area": n}), ("get_balance", {"area": n}), ("get_balance", {"area": n, "month": first}),
                ("get_balance", {"area": n, "month": before}), ("get_balance", {"area": n, "month": now, "positions_only": True}),
                ("get_balance_history", {"area": n, "months": 60}), ("get_balance_history", {"area": n, "yearly": True}),
                ("get_cashflow", {"area": n, "group_by": "year", "detail": "rows"}), ("get_cashflow", {"area": n, "from": dec, "to": jan, "group_by": "month"}),
                ("get_cashflow", {"area": n, "with_plan": True}), ("get_changes", {"area": n, "against": "year_before"}),
                ("compare", {"what": "areas", "names": [n], "periods": [dec[:4], year], "positions": True}), ("compare", {"what": "areas", "names": [n, names[0]]}), ("compare", {"what": "companies", "names": [n]}),
                ("get_net_worth_drivers", {"area": n}), ("get_planning", {"area": n}), ("get_tax", {"area": n, "year": year}),
                ("get_vat", {"area": n, "period": year}), ("get_vat", {"area": n, "period": now}), ("get_vat", {"area": n, "period": year + "-Q1"}),
                ("get_distribution", {"area": n}), ("get_distribution", {"area": n, "year": str(w.today.year - 1)}),
                ("get_company_value", {"company": n}), ("get_company_books", {"company": n, "open_items_of": "customers"}), ("get_company_books", {"company": n}), ("get_company_books", {"company": n, "period": "last_12_months", "accounts_of": "other_expense"}),
                ("get_uncategorized", {"area": n, "year": year}), ("get_deadlines", {"area": n}), ("list_accounts", {"area": n}), ("search_transactions", {"area": n})]
    for a in accs[:60]:                  # by name alone (several of one name: the tool asks for the path)
        out += [("get_account_history", {"account": a, "months": 60}), ("get_balance_history", {"row": a}), ("search_transactions", {"account": a})]
    return out


def tool_musts(w, ds):
    """Calls that must answer without an error: every account by its path, every account in euro as a row of its area's
    balance sheet (another currency: said so, with where its balances are)."""
    names = {a["id"]: a["name"] for a in w.config("")["areas"]}
    by_uuid = {a["uuid"]: a for a in w.accounts}
    out = []
    twice = {p for p, n in Counter(a["path"] for a in ds.get("accounts") or [] if not a.get("group")).items() if n > 1}
    for acc in (ds.get("accounts") or [])[:80]:
        if acc.get("group"):
            continue
        ref = acc["uuid"] if acc["path"] in twice else acc["path"]          # two of one name in one area: by their id
        out += [("get_account_history", {"account": ref, "months": 60}), ("search_transactions", {"account": ref})]
        mine = by_uuid.get(acc["uuid"])
        area = next((k for k in names if mine and acc["uuid"] in members(w, next(x["accounts"][0].split(" | ")[0] for x in w.config("")["areas"] if x["id"] == k))), None)
        if mine and area and mine["currency"] == "EUR":
            out.append(("get_balance_history", {"area": names[area], "row": acc["name"]}))
    return out


def check_compare(t, a, ds, ctx):
    """The table side by side (compare.py) against the pages' own figures: each area's year is its months added up, its lines add up to
    its income and expenses, every difference follows from the values shown; a property's column is its tab Rechnung."""
    import compare
    names, areas = ds.get("area_names") or {}, ds.get("areas") or {}
    ready = [k for k in names if areas.get(k) and "error" not in areas[k]]

    def differences(got):
        for r in got["rows"] + got.get("positions", []):
            by = r.get("per_month") or r["values"]
            t.assertEqual(len(r["values"]), len(got["columns"]), r)
            t.assertTrue(r["change"][0] is None and r.get("percent", [None])[0] is None, r)
            for i, d in enumerate(r["change"]):
                if d is not None:
                    t.assertAlmostEqual(d, by[i] - by[0], delta=0.051 if "percent" not in r else 0.0051 + 1e-9 * abs(by[0]), msg=str(r))
                elif i and by[i] is not None and by[0] is not None:       # (withheld only where the column says why)
                    t.assertTrue(got["columns"][i].get("incomplete") or got["columns"][0].get("incomplete"), r)
    for k in ready:
        b = areas[k]
        years = sorted({m[:4] for m in b["months"]})[-2:]
        if len(years) < 2:
            continue
        for whole in ("%s-01..%s-12", "%.4s%.0s"):                        # (each year as given; as a year: the same months of both)
            got = a.t_compare({"what": "areas", "names": [k], "periods": [whole % (y, y) for y in years], "positions": True}, ctx)
            differences(got)
            of = {r["figure"]: r["values"] for r in got["rows"]}
            lines = [r for r in got["positions"]]
            for i, c in enumerate(got["columns"]):
                sel = [m for m in b["months"] if c["from"] <= m <= c["to"]]
                t.assertEqual(len(sel), c["months"], c)
                for f, key in (("income", "income"), ("expenses", "expenses"), ("surplus", "operating"), ("net_worth_change", "net_worth_delta")):
                    want = sum((b["cashflow"]["sums"].get(m) or {}).get(key) or 0 for m in sel)
                    t.assertAlmostEqual((of.get(f) or [0.0] * 9)[i], want, delta=0.0051 + 1e-9 * abs(want), msg="%s %s %s" % (names[k], f, c))
                    if key in ("income", "expenses") and "more_positions" not in got:
                        t.assertAlmostEqual(sum(r["values"][i] for r in lines if r["section"] == key), want, delta=0.0051 * (len(lines) + 1) + 1e-9 * abs(want), msg="%s lines %s" % (names[k], c))
                if (b["balance"].get("net_worth") or {}).get(c["to"]):
                    t.assertAlmostEqual(of["net_worth"][i], b["balance"]["net_worth"][c["to"]], delta=0.0051, msg=str(c))
            if whole != "%s-01..%s-12":
                t.assertTrue("same_months" not in got or len({c["months"] for c in got["columns"]}) == 1, got["columns"])
    if len(ready) > 1:
        differences(a.t_compare({"what": "areas"}, ctx))
    for p in [p for p in ds.get("real_estate") or [] if p.get("account")][:4]:
        cols = {c["year"]: c["kind"] for c in p["account"]["columns"] if c["kind"] in ("actual", "todate")}
        hints = {h["kind"] for h in p["account"]["hints"]}
        for y in cols:
            col = compare.of_property(p["account"], y, 100.0)
            for r in p["account"]["rows"]:
                if r["key"] in ("rent", "costs", "result", "cashflow", "value", "debt") and not hints & {"shared", "no_category"} and not (r["key"] == "debt" and "loans" in hints):
                    t.assertEqual(col["values"].get(r["key"]), r["a"].get(str(y), 0.0), (p["name"], y, r["key"]))
            if col["values"].get("rent_per_sqm_month") is not None:
                t.assertEqual(cols[y], "actual")
                t.assertAlmostEqual(col["values"]["rent_per_sqm_month"], col["values"]["rent"] / 1200, delta=0.0051)


def check_assistant(t, run, ds):
    """Every reading tool answers; its figures are the pages'; a whole question runs through it."""
    import test_assistant as TA
    keep, told = TA.L._open, None
    try:
        TA.install(run.app, quick=True)                 # (with a second, small model: chosen for quick explanations below)
        a = run.app.assistant
        told = TA.Told(a).__enter__()                    # "Denkt nach …" only while the model runs, in every answer below
        a.set({"rights": {k: True for k in ("figures", "transactions", "help", "page", "navigate")}})
        job = A.Job()
        ctx = {"job": job, "conv": a.conv, "area": "", "page": {"route": "#overview"}}
        for name, args in tool_calls(run.w, ds):
            out = a._use(job, name, json.dumps(args, ensure_ascii=False), ctx)
            # too long for the model's room (the smallest: a small context): its lists shortened, saying so -- never cut in the middle
            t.assertNotIn("[cut:", out, "%s %s: cut (%d characters)" % (name, args, len(out)))
            res = no_nan(out)
            t.assertNotIn("That did not work", out, "%s %s: %s" % (name, args, out[:300]))
            t.assertNotIn("There is no tool", out, name)
            t.assertEqual(D.old_names(out), [], "%s %s: an account renamed since by its old name" % (name, args))
            if isinstance(res, dict) and "error" in res:
                t.assertTrue(args, "%s without arguments: %s" % (name, res))       # an error only for something the user named
        # the deadlines: read on with skip, the page's list and nothing else, the overdue first
        got, skip = [], 0
        while True:
            res = json.loads(a._use(job, "get_deadlines", json.dumps({"skip": skip}), ctx))
            got += [(x["date"], x["what"], bool(x.get("overdue"))) for x in res["deadlines"]]
            if "more" not in res:
                break
            t.assertGreater(len(got), skip, res["more"])
            skip = len(got)
        page = run.call("/api/deadlines")[1]
        t.assertEqual(got, sorted(((x["date"], x["title"], x["overdue"]) for x in page["items"] if not x["done"]), key=lambda x: not x[2]))
        t.assertEqual(res["missing"], [g["text"] for g in page["gaps"]])
        check_compare(t, a, ds, ctx)
        for name, args in tool_musts(run.w, ds):
            out = a._use(job, name, json.dumps(args, ensure_ascii=False), ctx)
            t.assertFalse(out.startswith('{"error"'), "%s %s: %s" % (name, args, out[:300]))
        # a question typed on a page that names a place of it: its description comes with it (_bearing) -- short, only that page's
        # places (or its side panel's), whatever this world's names are (an account may be called like a place)
        names = [x["name"] for x in run.w.accounts if not x["group"]][:20]
        for route in ("#overview", "#balance", "#cashflow", "#bookings", "#settings", "#assistant", ""):
            a.set_page({"route": route})
            for q in ["Was heißt Unklar?", "Was zeigt Geldtransit?", D.LONG_WORD] + ["Was ist mit %s?" % n for n in names]:
                b = a._bearing(q)
                keys = re.findall(r"\n## [^\n]*\((\S+)\)", b)
                t.assertLessEqual(len(keys), A.BEARING_FOUND, b)
                t.assertTrue(all(k.split(".")[0] == route[1:] or (k.startswith("drawer.") and route[1:] in A.PAGES) for k in keys), (route, q, keys))
                t.assertLessEqual(len(b), A.BEARING_FOUND * (A.BEARING_EACH + 120) + 150, q)
        a.set_page({"route": "#cashflow"})
        t.assertIn("(cashflow.table.unclear)", a._bearing("Was heißt Unklar?"))
        a.set_page({"route": "#overview"})
        # two accounts of one name in one area: asked by name or path, the tool names both with their ids (each of them then
        # answers: tool_musts); the list of accounts gives these ids, and no others
        listed = {x.get("id"): x for x in a.t_list_accounts({}, ctx)["accounts"]}
        same = {}
        for x in ds.get("accounts") or []:
            if not x.get("group"):
                same.setdefault(x["path"], []).append(x["uuid"])
        t.assertEqual({k for k in listed if k}, {u for us in same.values() if len(us) > 1 for u in us})
        for path, us in same.items():
            if len(us) > 1:
                out = a._use(job, "get_account_history", json.dumps({"account": path}, ensure_ascii=False), ctx)
                t.assertTrue(out.startswith('{"error"') and all(u in out for u in us[:8]), "two accounts of one name: %s" % out[:400])
        paths = {x["uuid"]: x["path"] for x in ds.get("accounts") or []}
        for acc in run.w.accounts:      # another currency: in no balance sheet in euros -- the tool says so and where its balances are
            if not acc["group"] and acc["currency"] != "EUR":
                out = a._use(job, "get_balance_history", json.dumps({"row": acc["name"]}, ensure_ascii=False), ctx)
                t.assertIn(acc["currency"], out, out[:300]); t.assertIn("get_account_history", out, out[:300])
                got = no_nan(a._use(job, "get_account_history", json.dumps({"account": paths[acc["uuid"]]}, ensure_ascii=False), ctx))
                t.assertEqual(got.get("currency"), acc["currency"], got)            # its balances: said to be in its currency
        found = no_nan(a._use(job, "search_transactions", json.dumps({"text": "Dividende"}), ctx))
        if "fx" in run.w.kinds and found.get("count"):         # only dollars: nothing in the euro sums, all in other_currencies
            t.assertEqual((found["sum"], found["sum_in"]), (0, 0), found)
            t.assertEqual(found["other_currencies"]["USD"]["count"], found["count"], found)
            t.assertTrue(all(x.get("currency") == "USD" for x in found["transactions"]), found)
        cats = no_nan(a._use(job, "get_categories", "{}", ctx))
        for c in cats.get("categories") or []:
            if str(c["category"]).replace("\\", " / ") in {p.replace("\\", " / ") for p in D.FX_CATEGORIES}:
                t.assertFalse(c.get("sum_last_12_months"), c)
        fx_names = {x["name"] for x in run.w.accounts if not x["group"] and x["currency"] != "EUR"}
        for n in ds["area_names"].values():          # what moved the net worth in euros: never an amount in another currency
            got = no_nan(a._use(job, "get_net_worth_drivers", json.dumps({"area": n}, ensure_ascii=False), ctx))
            t.assertFalse([x for x in got.get("largest_transactions") or [] if x.get("account") in fx_names], got.get("largest_transactions"))
        main = ds["main_area"]
        over = a.t_get_overview({"area": ds["area_names"][main]}, ctx)
        t.assertIn(ds["area_names"][main], json.dumps(over, ensure_ascii=False))
        accs = json.dumps(a.t_list_accounts({}, ctx), ensure_ascii=False)
        for acc in run.w.accounts:
            if not acc["group"] and acc["currency"] != "EUR":
                t.assertIn(acc["currency"], accs, acc["name"])
        # the long word stands only in the long category's path: a world without categories ("nocat") or bookings ("bare") has
        # it nowhere (a night, 3.17.148: 41 such worlds) -- asked of the bookings the world has
        if any(D.LONG_WORD in "%s %s %s" % (x["name"], x["purpose"], x["categoryPath"]) for x in run.w.txs):
            found = a.t_search_transactions({"text": D.LONG_WORD}, ctx)
            t.assertTrue(found.get("transactions") or found.get("count") or found.get("hits"), found)
        # every auto booking waiting for approval within reach of the assistant: page by page (skip), each once and in order, and
        # found by its account's name (it found only made ones: two of 27 stayed out of reach); each names its kind
        lr = run.app.status(True).get("last_run") or {}
        waiting = [p for p in lr.get("proposals") or [] if isinstance(p, dict)] if lr.get("dry_run") else []
        ids, skip = [], 0
        for _ in range(len(waiting) + 2):
            got = no_nan(a._use(job, "get_auto_bookings", json.dumps({"skip": skip}), ctx))
            page = got["waiting_for_approval"]
            ids += [x["id"] for x in page]
            t.assertTrue(all(x.get("kind") in ("repayment", "interest", "value", "mirror") for x in page), page[:3])
            if "more_waiting" not in got:
                break
            skip += len(page)
        t.assertEqual(ids, [A._booking_id(p) for p in waiting])
        for p in waiting[:6]:
            got = no_nan(a._use(job, "get_auto_bookings", json.dumps({"text": p.get("account_name") or p.get("text")}, ensure_ascii=False), ctx))
            t.assertTrue(A._booking_id(p) in [x["id"] for x in got["waiting_for_approval"]] or got.get("more_waiting"), (p.get("account_name"), got.get("more_waiting")))
        # Kontor opened at the Mac: the model starts and reads the base package ahead -- in every world (its areas and names in
        # the system text, its rights in the tools) exactly as the question after it begins (else llama.cpp reads it all anew)
        rt = os.path.dirname(a.ai.runtime()["path"])
        open(os.path.join(rt, "record"), "w").close()
        t.assertTrue(a.wake() or a.ai.proc is not None)
        t0 = time.time()
        while not (os.path.exists(os.path.join(rt, "primes.jsonl")) and a._priming is None):
            t.assertLess(time.time() - t0, 60); time.sleep(0.05)
        with open(os.path.join(rt, "primes.jsonl")) as f:
            primed = json.loads(f.read().splitlines()[-1])
        q = "\n".join("call %s %s" % (n, json.dumps(x, ensure_ascii=False)) for n, x in
                      [("get_overview", {}), ("list_accounts", {}), ("get_balance", {"area": ds["area_names"][main]})])
        r = a.ask({"question": q})
        evs = TA.events(a, r["job"], seconds=60)
        t.assertEqual(evs[-1]["type"], "done", evs[-3:])
        with open(os.path.join(rt, "request.json")) as f:
            asked = json.load(f)
        t.assertEqual((asked["messages"][0], asked["tools"]), (primed["messages"][0], primed["tools"]), "the base read ahead is not how the question begins")
        # under the answer: the model that answered, and how much it read anew -- less than all of it (the base was kept)
        t.assertTrue(evs[-1].get("model"), evs[-1])
        t.assertLess(evs[-1]["fresh"], evs[-1]["size"], evs[-1])
        t.assertTrue(TA.text_of(evs).startswith("Ergebnis: "), TA.text_of(evs)[:300])
        t0 = time.time()
        while not a.job.done:                            # the answer over, the look at what to remember too: idle again after AUTO_IDLE
            t.assertLess(time.time() - t0, 60); time.sleep(0.02)
        used = [(p, p.last_used) for p in (a.ai, a.speech, a.embedder)]
        for p, _ in used:
            p.last_used = time.time() - A.AUTO_IDLE - 5
        t.assertTrue(a.idle(), (a.job.done, [(p.busy, p.state) for p, _ in used]))
        for p, at in used:
            p.last_used = at
        # a second model for quick explanations: in every world it explains places of the world while the chat answers, on its
        # own place and process -- and the chat's model keeps what it has read (the same question again reads little anew;
        # had the quick explanations been asked of it, it would have read everything anew)
        a.set({"quick_model": TA.QUICK_ID})
        slow = a.ask({"question": "slow"})
        TA.events(a, slow["job"], seconds=60, until="delta")
        for n in list(ds["area_names"].values())[:3] + [D.LONG_WORD]:
            ref = {"label": "%s: %s" % (n, "Nettovermögen"), "page": "Bilanz", "text": "Zeile: %s" % n, "go": {"route": "#balance"}}
            got = a.ask({"question": "Erkläre in ein, zwei Sätzen, was das ist.", "quick": True, "refs": [ref], "page": {"route": "#balance", "area": main}})
            evs = TA.events(a, got["job"], seconds=60)
            t.assertEqual((evs[-1]["type"], a.quick_job.id, evs[-1].get("model")), ("done", got["job"], "Qwen3.5 4B"), evs[-2:])
            t.assertTrue(TA.text_of(evs).startswith("Antwort: "), TA.text_of(evs)[:200])
        t.assertFalse(a.job.done)                        # the chat's answer went on all the while
        a.stop(slow["job"])
        TA.events(a, slow["job"], seconds=60)
        r = a.ask({"question": q})
        evs = TA.events(a, r["job"], seconds=60)
        t.assertEqual(evs[-1]["type"], "done", evs[-3:])
        t.assertLess(evs[-1]["fresh"], evs[-1]["size"], evs[-1])
        # ended meanwhile (the minutes without a question): "Modell wird gestartet …" first, "Denkt nach …" once it runs
        a.stop_all()
        evs = TA.events(a, a.ask({"question": q})["job"], seconds=60)
        t.assertEqual(([e["state"] for e in evs if e["type"] == "status"], evs[0].get("state"), evs[-1]["type"]), (["loading", "thinking"], "loading", "done"), evs[-3:])
        # written while an answer runs, at random in every world: each message once -- inside the answer, asked next or back
        # in the field --, in the order written (drawn from the world's name: its own figures stay as they were)
        for k in range(2):
            TA.check_meanwhile(t, a, random.Random("meanwhile %d %s" % (k, run.w.label)))
        told.check(t)
        a.stop_all()
        t.assertEqual((a.ai.proc, a.quicker.proc), (None, None))
    finally:
        if told is not None:
            told.__exit__()
        TA.L._open = keep


def check_meant(t, run):
    """What the search fields show by meaning in this world (all texts made): the counterparties worked out booking by booking --
    half of theirs fit, not all found by the words, no transfer, none of Kontor's --, each found by the search a click makes."""
    import random
    a = run.app.assistant
    rows = run.app.umsatzliste()
    key, rnd = a._meaning_key(memory=False), random.Random(len(rows) * 31 + 7)
    near = sorted(w for w in fake_llama.SAME if len(w) > 3)
    for word in rnd.sample(near, 4) + [w for r in rnd.sample(rows, min(4, len(rows))) for w in (r["name"] + " " + r["purpose"]).split() if w.isalpha() and len(w) > 3][:4]:
        code, got = run.call("/api/find/meaning?q=" + urllib.parse.quote(word))
        t.assertEqual(code, 200, word)
        if not A.plain_words(word):
            t.assertEqual(got, {"help": [], "names": []}, word); continue
        q = a._query_vec(word, A.TX_TASK, memory=False)[1]
        found = {r["id"] for r in service.filter_transactions(run.app, {"q": word})[0]}
        by = {}
        for r in rows:
            if (r["name"] or "").strip() and '"' not in r["name"] and not r.get("kontor") and not r.get("transfer"):
                by.setdefault(" ".join(r["name"].lower().split()), []).append(r)
        want = {}
        for name, rs in by.items():
            v = a.tx_vecs.vectors(key, {A.memory_mod.Library.key(A._tx_text(r)) for r in rs})
            like = [sum(x * y for x, y in zip(q, v[k])) / (sum(x * x for x in q) * sum(y * y for y in v[k])) ** .5 for k in (A.memory_mod.Library.key(A._tx_text(r)) for r in rs)]
            if sum(x >= .5 for x in like) * 2 >= len(rs) and not all(r["id"] in found for r in rs):
                want[name] = round(max(like), 3)
        t.assertNotIn("wait", got); t.assertNotIn("part", got)
        names = {" ".join(x["name"].lower().split()): x["like"] for x in got["names"]}
        t.assertEqual(len(names), min(len(want), A.MEANT_NAMES), (word, names, want))
        for k, like in names.items():
            t.assertAlmostEqual(like, want[k], 2, (word, k))
        t.assertGreaterEqual(min(names.values(), default=1) + .002, max([want[k] for k in want if k not in names], default=0), word)
        for x in got["names"]:
            code, page = run.call("/api/transactions?limit=1&q=" + urllib.parse.quote('name:"%s"' % x["name"]))
            t.assertEqual((code, page["hits"]), (200, x["n"]), x)                  # (the number beside it: what its click shows)
            hits = {r["id"] for r in service.filter_transactions(run.app, {"q": 'name:"%s"' % x["name"]})[0]}
            t.assertLessEqual({r["id"] for r in by[" ".join(x["name"].lower().split())]}, hits, x)


def check_meaning_work(t, run):
    """The texts of the world's transactions made searchable by meaning in the background, the model for it loaded now: each
    one gets its embedding; at half speed while at least INDEX_BULK are still to go and nothing else of the assistant runs
    (shown so): within a stretch of INDEX_STRETCH seconds no pause after a batch, at its end one as long -- else a pause after
    each batch (twice the batch's time, at most INDEX_REST_MAX). Both drawn from the world: the limit none, half, all or more
    than all of its texts; the stretch none (a pause after each batch, as long) or longer than the run. Then made anew beside
    an answer: every batch with its pause. Then your "Pausieren" after a batch drawn from the world: nothing more is made until
    "Fortsetzen" (not by a note or a question), the line says how far it came; then it counts on, to the end."""
    import random
    import test_assistant as TA
    from unittest import mock
    a, keep, halt = run.app.assistant, TA.L._open, run.app.assistant._index_halt
    seen, made_seen, pause_at = [], [], [0]

    class Seen(threading.Event):                         # each pause noted (with what was left, shown, and whether an answer ran)
        def wait(self, timeout=None):
            w = dict(a._index_work)
            seen.append((timeout, w.get("left"), w.get("bulk"), a._in_use()))
            made_seen.append(int(w.get("made") or 0))
            if pause_at[0] and len(seen) == pause_at[0]:
                a.set({"meaning_paused": True})          # "Pausieren" -- right after this batch
            return halt.wait(0)
        def set(self):
            halt.set()
        def clear(self):
            halt.clear()
        def is_set(self):
            return halt.is_set()

    def to_end():
        t0 = time.time()
        while True:                                      # a run (begun now, or running) to its end -- then, what is left, by another one
            a.index_notes()
            while a._indexing:
                t.assertLess(time.time() - t0, 120); time.sleep(0.02)
            if not a.tx_vecs.missing(a._meaning_key(memory=False), a._tx_texts()):
                return
            t.assertLess(time.time() - t0, 120)

    t0 = time.time()
    while a.job is not None and not a.job.done:                             # (the question before: over, also the look at what to remember)
        t.assertLess(time.time() - t0, 60); time.sleep(0.02)
    n = len(a._tx_texts())
    rnd = random.Random(n * 7919 + len(run.w.accounts))
    bulk = rnd.choice([1, max(1, n // 2), max(1, n), n + 1])
    stretch = rnd.choice([0.0, 1e9])
    try:
        a._index_halt = Seen()
        with mock.patch.object(A, "INDEX_BULK", bulk), mock.patch.object(A, "INDEX_STRETCH", stretch):
            TA.L._open = TA.Net().open
            a.ai.download_model("qwen3-embedding-0.6b")                      # (its arrival begins the run)
            t.assertEqual(TA.wait_job(a.ai, 60)["state"], "done", a.ai.job)
            to_end()
            for pause, left, half, busy in seen:
                if left is not None and left >= bulk and not busy:           # many to go: at half speed
                    t.assertTrue(half, (pause, left, bulk))
                    t.assertEqual(pause > 0, stretch == 0, (pause, left, stretch))      # (no stretch: as long a pause; one longer than the run: none)
                else:
                    t.assertFalse(half, (pause, left, bulk, busy))           # (notes, conversations: a few, never at half speed here)
                    t.assertGreater(pause, 0, (left, bulk, busy)); t.assertLessEqual(pause, A.INDEX_REST_MAX)
            if n > 16 and bulk <= n - 16:
                t.assertTrue(any(x[2] for x in seen), (n, bulk, seen[:5]))
            del seen[:]
            a.tx_vecs.drop_all()
            a.job = A.Job()                                                  # an answer under way: every batch with its pause
            try:
                to_end()
            finally:
                a.job.done = True
            t.assertTrue(all(x[0] > 0 and not x[2] for x in seen), seen[:5])
            t.assertGreaterEqual(len([x for x in seen if x[1] is not None]), (n + 15) // 16, (n, len(seen)))
            # paused after a batch drawn from the world, then resumed
            key = a._meaning_key(memory=False)
            del seen[:], made_seen[:]
            a.tx_vecs.drop_all()
            pause_at[0] = rnd.randint(1, max(1, (n + 15) // 16))
            a.index_notes()
            t0 = time.time()
            while a._indexing:
                t.assertLess(time.time() - t0, 120); time.sleep(0.02)
            pause_at[0] = 0
            if seen:                                                         # (a world without transactions: nothing to pause)
                t.assertTrue(a.settings()["meaning_paused"]); t.assertEqual(len(seen), len(made_seen))
                work, left = a.meaning_work(), len(a.tx_vecs.missing(key, a._tx_texts()))
                t.assertEqual((work["paused"], work["bulk"]), (True, False), work); t.assertEqual(work["made"], made_seen[-1])
                t.assertGreater(work["made"], 0)
                a.index_notes()                                              # a note typed, the memory opened: not begun again
                t.assertFalse(a._indexing)
                t.assertEqual(len(a.tx_vecs.missing(key, a._tx_texts())), left)
                start = len(made_seen)
                a.set({"meaning_paused": False})                             # "Fortsetzen"
                to_end()
                if left:
                    t.assertGreater(made_seen[start], work["made"], (start, made_seen[:start + 2]))      # counted on
            t.assertFalse(a.settings()["meaning_paused"])
            t.assertEqual(a.tx_vecs.missing(key, a._tx_texts()), [])
        check_meant(t, run)
    finally:
        a._index_halt = halt
        TA.L._open = keep
        if a.settings()["meaning_paused"]:
            a.set({"meaning_paused": False})


class Shortened(unittest.TestCase):
    """A tool's result too long for the model's room: its longest lists end early, saying how many are left out -- whole JSON,
    the outer lists first; without a list to shorten: None (the text is then cut)."""

    def test_lists_end_early_and_say_so(self):
        res = {"year": 2026, "areas": [{"area": "Bereich %d" % i, "positions": [{"category": "Kostenart %02d.%d" % (i, k), "amount": 1234.56 * k}
                                                                               for k in range(40)]} for i in range(9)], "note": "n"}
        for most in (7000, 3000):
            out = A._shortened(res, most)
            self.assertLessEqual(len(out), most)
            got = no_nan(out)
            self.assertEqual((got["year"], got["note"]), (2026, "n"))
            self.assertEqual([x["area"] for x in got["areas"]], ["Bereich %d" % i for i in range(9)])      # every area, in order
            for i, x in enumerate(got["areas"]):                                         # each its first positions, the rest said
                self.assertEqual(x["positions"], res["areas"][i]["positions"][:len(x["positions"])])
                self.assertEqual(got["left_out"]["areas[%d].positions" % i], 40 - len(x["positions"]))
            self.assertLessEqual(max(len(x["positions"]) for x in got["areas"]) - min(len(x["positions"]) for x in got["areas"]), 1)    # alike: alike shares
        self.assertEqual(len(res["areas"]), 9)                                            # the tool's own result untouched
        self.assertIsNone(A._shortened({"text": "x" * 9000}, 7000))                      # nothing to shorten: cut as before
        self.assertIsNone(A._shortened(["a"] * 9000, 7000))
        # series side by side with their months: never shortened (a value must not slip to another month) -- cut as before
        self.assertIsNone(A._shortened({"months": ["2026-%02d" % m for m in range(1, 13)] * 5, "series": {k: [1234.56] * 60 for k in "abcdefghij"}}, 2000))

    def test_structures_too_many_for_their_own_fields_end_early(self):
        """Nightly 3.17.162: groups each with a long name and two examples, beside a long list of names -- their own fields alone
        are more than the room: the first ones whole as far as they fit, how many are left out said, never cut."""
        group = lambda i: {"group": "g%02d" % i, "counterparty": "Gegenpartei mit einem sehr langen Namen Nummer %02d GmbH & Co. KG" % i,
                           "examples": [{"date": "2026-07-%02d" % k, "purpose": "Verwendungszweck %02d.%d" % (i, k)} for k in (1, 2)]}
        res = {"period": "p", "by_counterparty": [group(i) for i in range(40)], "names": ["Kategorie %03d" % i for i in range(150)]}
        out = A._shortened(res, 7000)
        self.assertIsNotNone(out); self.assertLessEqual(len(out), 7000)
        got = no_nan(out)
        kept = got["by_counterparty"]
        self.assertTrue(0 < len(kept) < 40, len(kept))
        self.assertEqual([g["group"] for g in kept], ["g%02d" % i for i in range(len(kept))])          # the first ones, in order
        self.assertEqual(got["left_out"]["by_counterparty"], 40 - len(kept))
        self.assertFalse([k for k in got["left_out"] if k.startswith("by_counterparty[") and int(k[16:k.index("]")]) >= len(kept)])   # nothing said of what is not there
        self.assertEqual(got["names"], res["names"])                                     # plain values: as they are

    def test_every_part_of_a_structure_keeps_its_share(self):
        """One large section beside small ones: every section stays, the large one is shortened, the small ones whole."""
        row = lambda name, k: {"row": "%s %d" % (name, k), "amounts": {"2026-%02d" % m: -123.45 * m for m in range(1, 13)}}
        res = {"area": "Privat", "sections": [{"name": "income", "rows": [row("Gehalt", k) for k in range(2)]},
                                              {"name": "expenses", "rows": [row("Kostenart", k) for k in range(60)]},
                                              {"name": "investing", "rows": [row("Depot", k) for k in range(2)]},
                                              {"name": "financing", "rows": [row("Darlehen", k) for k in range(2)]}]}
        got = no_nan(A._shortened(res, 7000))
        self.assertEqual([x["name"] for x in got["sections"]], ["income", "expenses", "investing", "financing"])
        self.assertEqual(got["sections"][0], res["sections"][0])                           # small ones whole
        self.assertEqual(got["sections"][3], res["sections"][3])
        kept = len(got["sections"][1]["rows"])
        self.assertTrue(10 < kept < 60, kept)
        self.assertEqual(got["left_out"], {"sections[1].rows": 60 - kept})
        self.assertLessEqual(len(json.dumps(got, ensure_ascii=False, separators=(",", ":"))), 7000)
        # lists side by side in one object: each in its share, not one emptied and another whole
        many = {"accounts": [{"account": "Konto %02d" % i, "balance": 1000.0 * i} for i in range(80)],
                "categories": [{"category": "Kategorie %03d" % i, "sum": -12.5 * i} for i in range(160)]}
        got = no_nan(A._shortened(many, 3000))
        self.assertTrue(got["accounts"] and got["categories"], got["left_out"])
        self.assertEqual(set(got["left_out"]), {"accounts", "categories"})


class Figures(unittest.TestCase):
    """Sync, report, requests and the assistant on every world (no browser)."""

    def world(self, w):
        run = Running(w)
        try:
            ds = check_figures(self, run)
            check_requests(self, run, ds)
            check_assistant(self, run, ds)
            check_meaning_work(self, run)
            check_booking_by_hand(self, run)          # last: it changes the world
        finally:
            run.close()

    def test_fixed_worlds(self):
        for name in F.share(D.FIXED):
            w = D.World(name)
            with self.subTest(world=name):
                try:
                    self.world(w)
                except AssertionError as e:
                    raise AssertionError("%s -- %s" % (w.describe(), e)) from e

    def test_random_worlds(self):
        for seed in seeds("Datenwelten (Zahlen, Anfragen, Assistent)"):
            w = D.World(seed=seed)
            with self.subTest(seed=seed), F.case(seed):
                try:
                    self.world(w)
                except AssertionError as e:
                    raise AssertionError("seed %d: %s -- %s" % (seed, w.describe(), e)) from e


RELEASES_FOUND: list = []           # cases of the release lists a night has found: run on every push from then on


class Releases(unittest.TestCase):
    """llama.cpp's releases at random (the fixed cases: test_assistant.AutoUpdate): any number of them, an hour or a few apart,
    drafts, releases without a build for this Mac or with one from another address, tags that are no plain name, dates that
    cannot be read, builds that did not start here, pages GitHub serves shorter -- with and without "updated by itself" (only
    a build out for two days). latest_runtime takes the first that fits in GitHub's order, asks page after page only while
    none fits and GitHub names a next one, never more than RELEASES_PAGES; refuses the newest that fits if it is from
    another address instead of taking an older one; and says why it found none."""

    def setUp(self):
        import llm_local as L
        self.L, keep = L, L._open
        self.addCleanup(setattr, L, "_open", keep)
        self.dir = tempfile.mkdtemp(prefix="kontor-releases-"); self.addCleanup(shutil.rmtree, self.dir, True)
        self.ai = L.LocalAI(os.path.join(self.dir, "assistant"), self.dir, self.dir + "-prog")

    def lists(self, seed):
        """A world of releases: (pages as GitHub serves them, min_age, builds that did not start here)."""
        import random
        L, r = self.L, random.Random(seed)
        per, mine = L.RELEASES_PER_PAGE, L.asset_tag()
        n = r.choice([0, 1, r.randint(2, per), r.randint(per, 4 * per), r.randint(4 * per, (L.RELEASES_PAGES + 3) * per)])
        gap, hours, num = r.choice([0.2, 0.7, 1.5, 6.0]), r.uniform(0, 5), 20000 + r.randint(0, 999)
        min_age = r.choice([0, A.AUTO_AGE])
        rels = []
        for _ in range(n):
            kind = r.choices(["build", "draft", "none", "other", "foreign", "badtag", "undated", "garbled", "junk"],
                             weights=[78, 3, 4, 4, 1, 1, 3, 1, 1])[0]
            if abs(hours * 3600 - min_age) < 300:          # never a build right at two days (the clock moves on while the case runs)
                hours += 0.2
            tag = "b%d" % num
            name = "llama-%s-bin-%s.tar.gz" % (tag, "win-cpu-x64" if kind == "other" else mine)
            url = ("https://example.com/" if kind == "foreign" else "https://github.com/ggml-org/llama.cpp/releases/download/%s/" % tag) + name
            rel = {"tag_name": "../" + tag if kind == "badtag" else tag, "draft": kind == "draft", "prerelease": True,
                   "published_at": (datetime.now(timezone.utc) - timedelta(hours=hours)).strftime("%Y-%m-%dT%H:%M:%SZ"),
                   "assets": [] if kind == "none" else [{"name": name, "browser_download_url": url, "size": 1000 + num,
                                                          "digest": "sha256:" + ("%064x" % (num * 7919))}]}
            if kind == "undated":
                del rel["published_at"]                    # (not named at all: counts as old enough)
            elif kind == "garbled":
                rel["published_at"] = r.choice(["soon", "2999-01-01T00:00:00Z", ""])
            rels.append(r.choice(["x", None, 7]) if kind == "junk" else rel)
            hours += gap * r.uniform(0.3, 1.7)
            num -= r.randint(1, 9)
        pages = [rels[i:i + per] for i in range(0, len(rels), per)] or [[]]
        for pg in pages:                                   # a page GitHub serves shorter (drafts left out after counting)
            if len(pg) > 2 and r.random() < 0.1:
                del pg[r.randrange(len(pg))]
        tags = [x["tag_name"] for pg in pages for x in pg if isinstance(x, dict)]
        bad = r.sample(tags, min(len(tags), r.choice([0, 0, 1, 3]))) if tags else []
        return pages, min_age, bad

    def case(self, seed):
        import test_assistant as TA
        L = self.L
        pages, min_age, bad = self.lists(seed)
        calls = []

        def answer(url, kind, headers=None, timeout=30):
            self.assertTrue(L.host_allowed(url, kind), url)
            calls.append(url)
            page = int(urllib.parse.parse_qs(urllib.parse.urlsplit(url).query).get("page", ["1"])[0])
            more = {"Link": '<%s&page=%d>; rel="next"' % (L.RELEASES_URL, page + 1)} if page < len(pages) else {}
            return TA.Resp(json.dumps(pages[page - 1] if page <= len(pages) else []).encode(), headers=more)
        L._open = answer
        self.ai._save("runtime-bad.json", {"tags": bad})
        self.ai.min_age = min_age
        # what it ought to find: the first in GitHub's order that fits, on the pages it may ask for
        want, young, at = None, False, min(len(pages), L.RELEASES_PAGES)
        for i, pg in enumerate(pages[:L.RELEASES_PAGES]):
            for x in pg:
                if not isinstance(x, dict) or x["draft"] or x["tag_name"] in bad:
                    continue
                if not any(a["name"].endswith("-bin-%s.tar.gz" % L.asset_tag()) for a in x["assets"]):
                    continue
                when = x.get("published_at")
                old = when is None or (when[:2] == "20" and when < "2900" and
                                       (datetime.now(timezone.utc) - datetime.strptime(when, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)).total_seconds() >= min_age)
                if min_age and not old:
                    young = True
                    continue
                want, at = x, i + 1
                break
            if want:
                break
        asked = [L.RELEASES_URL] + [L.RELEASES_URL + "&page=%d" % p for p in range(2, at + 1)]
        refused = want is not None and (want["tag_name"].startswith("../") or "example.com" in want["assets"][0]["browser_download_url"])
        if want is None or refused:
            with self.assertRaises(ValueError) as cm:
                self.ai.latest_runtime()
            said = L.tr("s_ki_build_zu_neu") if want is None and young else L.tr("s_ki_kein_build") % L.asset_tag()
            self.assertEqual(str(cm.exception), said)
        else:
            got = self.ai.latest_runtime()
            a = want["assets"][0]
            self.assertEqual((got["tag"], got["url"], got["size"], got["sha256"]),
                             (want["tag_name"], a["browser_download_url"], a["size"], a["digest"][7:]))
        self.assertEqual(calls, asked)
        self.assertLessEqual(len(calls), L.RELEASES_PAGES)

    def test_random_release_lists(self):
        got = F.fuzz_seeds("llama.cpp-Fassungen", fixed_env="KONTOR_RELEASE_SEEDS", fixed_default=200, found=RELEASES_FOUND)
        for seed in itertools.islice(got, 200 + len(RELEASES_FOUND) + (20000 if at_night() else 0)):     # (a few ms each: not the whole night)
            with self.subTest(seed=seed), F.case(seed):
                self.case(seed)


# the quick search on a world: every item found by its name (among the hits of its kind), the ids unique, the accounts, areas,
# properties and categories of the world all there, the window's list with its text as text
SEEK_ALL = r"""(async () => { const out = [], its = seekItems(), ids = new Set();
  await seekHelpLoad();
  for (const x of its) { if (ids.has(x.id)) out.push('doppelt: ' + x.id); ids.add(x.id); if (!x.to && !x.run) out.push('führt nirgendwohin: ' + x.id); if (!SEEK_G[x.g]) out.push('ohne Gruppe: ' + x.id);
    if ([x.t, x.s].some(s => String(s).split(/[ ·→]+/).some(w => /^[a-z]+(_[a-z0-9]+)+$/.test(w) && w in I18N)) || /\{\d\}|undefined|NaN/.test(x.g === 'cat' || x.g === 'acc' ? '' : x.t + x.s)) out.push('Schlüssel oder Platzhalter statt Text: ' + x.t + ' · ' + x.s); }
  for (const k of S.KONTEN) if (!k.group && String(k.name || '').trim() && !ids.has('a:' + k.uuid)) out.push('Konto fehlt: ' + k.name);
  for (const k of Object.keys((S.DATA || {}).areas || {})) if (String(BN(k) || '').trim() && !ids.has('b:' + k)) out.push('Bereich fehlt: ' + k);
  for (const im of S.CFG.real_estate || []) if (im.name && !its.some(x => x.g === 'inv' && x.t === im.name.trim())) out.push('Objekt fehlt: ' + im.name);
  for (const k of S.KATS) if (!k.default && String(k.name || '').trim() && !ids.has('k:' + k.path)) out.push('Kategorie fehlt: ' + k.path);
  const step = Math.max(1, Math.floor(its.length / 250));          // (of many: evenly some)
  for (let i = 0; i < its.length; i += step) { const x = its[i]; if (!seekWords(x.t).length) continue; if (!seekFind(x.t).some(g => g.g === x.g && g.items.includes(x))) out.push('nicht unter dem eigenen Namen gefunden: ' + x.id + ' ' + x.t); }
  // the odd names drawn: text, nothing of them an element
  seekShow(); if (!SEEK.open) return out.concat('öffnet nicht');
  const f = document.querySelector('#seek-q');
  for (const x of its.filter(x => /[<>&"{%]/.test(x.t + x.s)).slice(0, 20)) { f.value = x.t; f.dispatchEvent(new Event('input')); const o = [...document.querySelectorAll('#seek .seek-t')].map(e => e.textContent);
    if (SEEK.rows.some(r => r.id === x.id) && !o.includes(x.t)) out.push('nicht gezeigt, wie es heißt: ' + x.t); if (document.querySelector('#seek-list img, #seek-list b, #seek-list script')) out.push('ein Name als HTML gelesen: ' + x.t); }
  seekShut(); if (document.querySelector('#seek')) out.push('schließt nicht');
  return out.slice(0, 12); })()"""


class Hangs(unittest.TestCase):
    """A page that never answers ends the world it is in, not the night (F.watched): said where it stood, and whether the page was
    at work (a loop) or waited."""

    def test_a_page_that_never_answers_is_ended_and_named(self):
        from test_tour import _playwright
        with _playwright()() as p:
            for js, said in (("while (true) {}", "rechnet"), ("new Promise(() => {})", "wartet")):
                b = p.chromium.launch()
                try:
                    pg = b.new_page()
                    with self.assertRaises(AssertionError) as e, F.watched(lambda: "#probe", minutes=0.05):
                        pg.evaluate("() => { %s }" % js if "while" in js else "() => " + js)
                    self.assertRegex(str(e.exception), r"^hängt seit 0\.05 min: #probe, Browser %s.*, in test_data_worlds\.py:\d+" % said)
                    self.assertFalse(b.is_connected())          # (the loops over the worlds start another one)
                finally:
                    b.close()
            b = p.chromium.launch()
            try:
                pg = b.new_page()
                with F.watched(lambda: "", minutes=0.05):          # (nothing hangs: nothing ended, now or later)
                    self.assertEqual(pg.evaluate("1 + 1"), 2)
                pg.wait_for_timeout(4000)
                self.assertEqual(pg.evaluate("1 + 1"), 2)
                with self.assertRaisesRegex(AssertionError, "^anders$"), F.watched(lambda: "", minutes=5):          # (its own failures stay as they are)
                    self.fail("anders")
            finally:
                b.close()

    def test_python_that_never_ends_is_ended_as_by_ctrl_c(self):
        r = subprocess.run([sys.executable, "-c", "import sys; sys.path.insert(0, %r); import fixtures as F\nwith F.watched(lambda: 'Rechnung', minutes=0.02, last=0.5):\n    while True: pass"
                            % os.path.dirname(os.path.abspath(__file__))], capture_output=True, text=True, timeout=60)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("KeyboardInterrupt", r.stderr)
        self.assertIn("hängt seit 0.02 min: Rechnung, Browser wartet", r.stderr)


class Pages(unittest.TestCase):
    """Every page in the browser on the world's day."""

    @classmethod
    def setUpClass(cls):
        from test_tour import _playwright
        cls.browsers = staticmethod(_playwright())

    def tour(self, browser, w, views):
        problems, reached, at = [], set(), ["Start"]
        with F.watched(lambda: at[0]):
            self.toured(browser, w, views, problems, reached, at)
        self.assertGreater(len(reached), 10, "too few pages: %s" % sorted(reached))
        self.assertEqual(problems, [], "\n".join(problems))

    def receipts_open(self, pg, w, settle):
        """What the overview counts without a receipt: this year's, and until 31 July last year's -- each line opens as many, all of that
        year and all going out -> what is not so. (New Year's Day dropped last year's.)"""
        wrong, years = [], [str(w.today.year)] + ([str(w.today.year - 1)] if w.today.month <= 7 else [])
        for text, href in pg.evaluate("B() ? openItems(B()).then(l => l.filter(i => i[3] === 'receipts').map(i => [i[1], i[2]])) : []"):
            pg.evaluate("h => { location.hash = h; }", href); settle(pg, timeout=40)
            hits, rows = pg.evaluate("[UMS.hits, UMS.transactions.filter(Boolean).map(t => [t.date.slice(0, 4), t.amount])]")
            if re.sub(r"\D", "", text.split()[0]) != str(hits) or not rows or any(y not in years or y not in text or a > 0 for y, a in rows):
                wrong.append("Hinweis und Liste uneins: %s -> %d, %s" % (text, hits, sorted({y for y, _ in rows})))
        # ... and another link of the overview shows both directions again (the limit stayed: income without a category was missing)
        pg.evaluate("location.hash = '#transactions?uncategorized=1'"); settle(pg, timeout=40)
        if pg.evaluate("S.uf.max !== '' || S.uf.min !== ''"):
            wrong.append("Ausgabenfilter bleibt nach dem nächsten Verweis")
        pg.evaluate("[S.uf.ohne_beleg = false, S.uf.uncategorized_flag = false, S.uf.max = '', S.uf.date_from = '', S.uf.date_to = '', S.uf.entity = '', location.hash = '#overview']"); settle(pg, timeout=40)
        return wrong

    def toured(self, browser, w, views, problems, reached, at):
        """The world's pages in each view -> problems, the pages reached; at: the page looked at now (said when it hangs)."""
        from test_tour import CHECKS, DEVICES, settle
        run = Running(w)
        try:
            for device, theme, lang in views:
                run.app.config.setdefault("ui", {})["language"] = lang
                view = "%s/%s/%s" % (device, theme, lang)
                ctx = browser.new_context(**DEVICES[device])
                ctx.add_init_script("try { localStorage.setItem('kontor.theme', %s); localStorage.setItem('kontor.lang', %s); } catch (e) {}"
                                    % (json.dumps(theme), json.dumps(lang)))
                ctx.clock.set_system_time(datetime(w.today.year, w.today.month, w.today.day, 11, 0))
                pg = ctx.new_page()
                errors = []
                pg.on("pageerror", lambda e: errors.append("Skriptfehler: %s" % e))
                pg.on("console", lambda m: errors.append("Konsole: %s" % m.text) if m.type == "error" else None)
                pg.goto(run.base + "/")
                pg.fill("#login-pw", PASSWORD)
                pg.click("#login-btn")
                pg.wait_for_selector("#shell:not(.hidden)", timeout=30000)
                settle(pg)
                problems += ["%s: Achse mit doppelter Beschriftung: %s" % (view, x) for x in pg.evaluate(AXES)]
                problems += ["%s: %s" % (view, x) for x in self.receipts_open(pg, w, settle)]
                todo = pg.evaluate("[...document.querySelectorAll('#nav a[href^=\"#\"]')].map(a => a.getAttribute('href'))")
                self.assertGreater(len(todo), 5, "menu not found")
                seen = set()
                while todo:
                    h = todo.pop(0)
                    if h in seen:
                        continue
                    seen.add(h); errors.clear(); at[0] = "%s %s" % (view, h)
                    pg.evaluate("h => { location.hash = h; }", h)
                    try:
                        settle(pg, timeout=40)
                    except AssertionError as e:
                        problems.append("%s %s: %s" % (view, h, e)); continue
                    tab = h[1:].split("/")[0]
                    todo += [s for s in pg.evaluate("tab => [...new Set([...document.querySelectorAll('#main a[href^=\"#' + tab + '/\"]')].map(a => a.getAttribute('href').split('?')[0]))]", tab) if s not in seen]
                    if h == "#settings":          # (its tabs are buttons, no links: the assistant's page, with its main switch, by name)
                        todo += [s for s in ["#settings/assistant"] if s not in seen]
                    r = pg.evaluate(CHECKS)
                    problems += ["%s %s: %s" % (view, h, e) for e in errors]
                    if r["overflow"]:
                        problems.append("%s %s: seitlich zu breit %s" % (view, h, r["overflow"]))
                    problems += ["%s %s: Textschlüssel statt Text: %s" % (view, h, k) for k in r["keys"]]
                    # (the odd purpose holds "{0}" and "%s" itself: shown as it is, it is no placeholder left over)
                    problems += ["%s %s: Text mit undefined/NaN/Platzhalter: %s" % (view, h, j) for j in r["junk"] if "zweite Zeile" not in j]
                    from test_tour import NAMED, KEYS, FOUND_MARKED, CAT_ROWS, standards
                    problems += ["%s %s: Bedienelement ohne Namen (VoiceOver): %s" % (view, h, x) for x in pg.evaluate(NAMED)]
                    problems += ["%s %s: mit der Tastatur nicht zu erreichen: %s" % (view, h, x) for x in pg.evaluate(KEYS)]
                    problems += ["%s %s: Suche auf der Seite: %s" % (view, h, x) for x in pg.evaluate(FOUND_MARKED)]
                    if h in ("#cashflow", "#planning"):
                        problems += ["%s %s: %s" % (view, h, x) for x in pg.evaluate(CAT_ROWS)]; settle(pg, timeout=40)
                    # the focus seen, Esc and Enter in every question, less motion (questions on the menu's pages: as they look here)
                    problems += ["%s %s: %s" % (view, h, x) for x in standards(pg, colours_only="/" in h or lang != "de")]
                    # the areas' bar: a name shortened for lack of room keeps its first letters (27 areas: 26 times "O…"), the
                    # chosen one is whole and in view; it never scrolls -- where the buttons do not fit, a menu with every area
                    problems += ["%s %s: Gesamtcashflow kürzt einen Betrag unter 1.000: %s" % (view, h, x) for x in pg.evaluate(FLOW_SHORT)]
                    bar = pg.evaluate(AREA_BAR)
                    if bar:
                        problems.append("%s %s: Bereichsleiste: %s" % (view, h, bar))
                    problems += ["%s %s: Hauptschalter des KI-Assistenten: %s" % (view, h, x) for x in pg.evaluate(MASTER)]
                    # an account renamed in MoneyMoney is called as it is called now, everywhere (not as the settings once noted it)
                    problems += ["%s %s: alter Name eines umbenannten Kontos: %s" % (view, h, x) for x in D.old_names(pg.evaluate(SAID))]
                    if "odd" in w.kinds:            # names with HTML in them are text: nothing of them runs, nothing becomes an element
                        got = pg.evaluate("[window.__xss || 0, document.querySelectorAll('img[src=\"x\"]').length, [...document.querySelectorAll('#main b, #drawer b')].filter(b => b.textContent === 'Konto').length]")
                        if got != [0, 0, 0]:
                            problems.append("%s %s: ein Name mit HTML wurde als HTML gelesen %s" % (view, h, got))
                # the quick search: everything this world holds is found by its own name -- short, long, odd names, dozens of areas,
                # names twice -- , each item once, none leading nowhere; the names are text in it, too
                at[0] = "%s Schnellsuche" % view
                problems += ["%s Schnellsuche: %s" % (view, x) for x in pg.evaluate(SEEK_ALL)]
                # ... and shown as typed: the booking's text with its "{0}" and "%s" (nothing filled in) -- where the world has it (a
                # "bare" one builds no odd bookings: a night, 3.17.148)
                if "odd" in w.kinds and any(x["purpose"] == D.ODD_PURPOSE for x in w.txs):
                    pg.evaluate("location.hash = '#transactions'"); settle(pg, timeout=40)
                    pg.fill("#uf-q", "zweite Zeile")
                    # the search is taken a moment after the typing (ufqWait): until the table shows only what it found (the first row
                    # clicked before -- a booking without that text -- opened the wrong side panel, a night, 3.18.48)
                    end = time.time() + 40
                    while not pg.evaluate("""(() => { const ids = [...document.querySelectorAll('#ums-table tbody tr[data-id]')].map(r => +r.dataset.id);
                            return S.uf.q === 'zweite Zeile' && ids.length > 0 && ids.every(id => ((UMS.transactions.find(u => u.id === id) || {}).purpose || '').includes('zweite Zeile')); })()"""):
                        if time.time() > end:
                            problems.append("%s #transactions: die Suche nach „zweite Zeile“ zeigt nicht nur ihre Buchungen" % view)
                            break
                        pg.wait_for_timeout(100)
                    settle(pg, timeout=40)
                    # (where the purpose has no column -- the iPhone's standard, 3.18.39: in the DOM no longer, not only hidden --
                    # it is read in the booking's side panel)
                    where = "#main"
                    if not pg.query_selector("#ums-table td.c-purpose") and pg.query_selector("#ums-table tbody tr[data-id] td.c-name"):
                        pg.click("#ums-table tbody tr[data-id] td.c-name"); pg.wait_for_selector("#drawer.open .kv"); where = "#drawer"
                    if not pg.evaluate("([s, t]) => document.querySelector(s).textContent.replace(/\\s+/g, ' ').includes(t)", [where, "' \" %s {0} %d 100 % 🏦"]):
                        problems.append("%s #transactions: der Buchungstext mit „{0}“ und „%%s“ steht nicht da, wie er ist" % view)
                reached |= seen
                ctx.close()
        finally:
            run.close()

    # every fixed world, in three tests: side by side on GitHub's four cores they take a third of the time (.github/side_by_side.py)
    def test_fixed_worlds(self):
        self.fixed(0)

    def test_fixed_worlds_second_third(self):
        self.fixed(1)

    def test_fixed_worlds_last_third(self):
        self.fixed(2)

    def fixed(self, third):
        with self.browsers() as p:
            b = p.chromium.launch()
            try:
                for i, name in enumerate(D.FIXED):
                    if i % 3 != third:
                        continue
                    if name in NIGHT_PAGES and not at_night():
                        continue                    # (its figures, requests and tools on every push: Figures)
                    if not b.is_connected():
                        b = p.chromium.launch()          # (ended for a world that hung: F.watched)
                    w = D.World(name)
                    views = VIEWS if at_night() else [VIEWS[i % len(VIEWS)]]
                    with self.subTest(world=name):
                        try:
                            self.tour(b, w, views)
                        except AssertionError as e:
                            raise AssertionError("%s -- %s" % (w.describe(), e)) from e
            finally:
                b.close()

    def test_random_worlds(self):
        if not at_night():
            self.skipTest("pages of random worlds: at night (nightly.yml)")
        with self.browsers() as p:
            b = p.chromium.launch()
            try:
                for i, seed in enumerate(seeds("Datenwelten (Seiten)")):
                    if not b.is_connected():
                        b = p.chromium.launch()          # (ended for a world that hung: F.watched)
                    w = D.World(seed=seed)
                    with self.subTest(seed=seed), F.case(seed):
                        try:
                            self.tour(b, w, [VIEWS[i % len(VIEWS)], VIEWS[(i + 1) % len(VIEWS)]])
                        except AssertionError as e:
                            raise AssertionError("seed %d: %s -- %s" % (seed, w.describe(), e)) from e
            finally:
                b.close()


if __name__ == "__main__":
    unittest.main()
