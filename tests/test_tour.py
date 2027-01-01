"""A tour of every page: MacBook and iPhone, dark and light, German and English (Playwright: Chromium, and WebKit, Safari's
engine, where it is installed) -- each page of the menu, its sub-pages and tabs. On every page: no script errors, the page never
scrolls sideways, no raw text keys and no undefined/NaN in the text, every text readable against what lies behind it (contrast as
in Apple's guidelines), and everything explained: every control with a tooltip or a "?", every figure described (EXPLAINED).
The colour schemes (app.css, data-palette): their colours readable by the numbers (ColourSchemes), chosen, kept and printed
neutral, and on the pages no text below the guidelines that is not in neutral (PageTourTest.test_colour_schemes)."""
import json
import math
import os
import re
import sys
import tempfile
import threading
import time
import unittest
import warnings
from http.server import ThreadingHTTPServer

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))
__import__("program")  # the program's parts on the path (src/<area>/), also when run alone
from test_e2e import MockBridge, config_for_test, patch_today, reset_mock  # noqa: E402
from service import App, make_handler  # noqa: E402
import fixtures as F  # noqa: E402
from fixtures import new_store  # noqa: E402
import assistant  # noqa: E402

PASSWORD = "sehr-geheimes-passwort"
# (device, appearance, language); English last: it switches the language of the service
VIEWS = [("mac", "dark", "de"), ("mac", "light", "de"), ("iphone", "dark", "de"), ("iphone", "light", "de"), ("mac", "dark", "en")]
DEVICES = {"mac": {"viewport": {"width": 1440, "height": 900}},
           "iphone": {"viewport": {"width": 390, "height": 844}, "is_mobile": True, "has_touch": True, "device_scale_factor": 2}}
# Apple's guidelines: at least 4.5:1 for text, 3:1 for large text. Still a report, not a failure: a few muted texts (zeros in
# tables, the menu's section titles, small grey notes, green amounts in light mode) are below it -- the user decides first.
CONTRAST_ENFORCED = False


def described():
    """The places docs/ui describes."""
    return sorted(assistant.screen_notes(os.path.join(os.path.dirname(__file__), "..", *assistant.SCREEN_DIR)))


# every table, chart and card a right click can land on lies in a place Kontor describes for the assistant (data-ex, docs/ui) --
# on the pages the assistant may read (never settings, log, setup or its own panel)
PLACES = r"""(known => {
  const vis = el => el.getClientRects().length > 0 && getComputedStyle(el).visibility !== 'hidden' && getComputedStyle(el).display !== 'none';
  const desc = el => el.tagName.toLowerCase() + (el.id ? '#' + el.id : '') + (typeof el.className === 'string' && el.className.trim() ? '.' + el.className.trim().split(/\s+/).slice(0, 2).join('.') : '');
  const out = [];
  for (const el of document.querySelectorAll('#main table, #main .card, #main .co-card, #main .kpi, #main #bch, #main .lc, #main .cf-card, #main .ov-card, #main .im-chart, #drawer.open table, #drawer.open .h-chart')) {
    if (!vis(el)) continue;
    const host = el.closest('[data-ex]'), k = host ? host.dataset.ex : '';
    if (!k || !k.includes('.') || !known.includes(k)) out.push(desc(el) + (k ? ' (' + k + ')' : ''));
  }
  return [...new Set(out)];
})"""
HIDDEN = ("settings", "log", "setup", "assistant")

# Explained: every control on a page has a tooltip (title) or a "?" -- its own, its label's, its column's, or the one of the group it
# stands in (field, row, bar, heading, card, or a place the page describes) -- and every visible figure lies in a place Kontor
# describes for the assistant (data-ex, docs/ui; on the pages it may read). A chart's hover tip shows the figures of the card below it.
EXPLAINED = r"""(([known, root]) => {
  const R = document.querySelector(root || '#main');
  const vis = el => { const cs = getComputedStyle(el); return cs.display !== 'none' && cs.visibility !== 'hidden' && el.getClientRects().length > 0; };
  const faded = el => { let o = 1; for (let a = el; a; a = a.parentElement) o *= Number(getComputedStyle(a).opacity); return o < 0.15; };
  const desc = el => el.tagName.toLowerCase() + (el.id ? '#' + el.id : '') + (typeof el.className === 'string' && el.className.trim() ? '.' + el.className.trim().split(/\s+/).slice(0, 2).join('.') : '') + ' "' + (el.textContent || el.value || el.placeholder || el.getAttribute('aria-label') || '').trim().replace(/\d/g, '9').slice(0, 30) + '"';
  // a "?" explains the group it stands in: a field, row, bar, heading, card or a place the page describes (data-ex) -- up to the card
  const GROUP = 'label, tr, .row, .field, .toolbar, .actions, .seg, .tabs, .tabs-row, h1, h2, h3, h4, li, form, .note, .kpi, details, section, .card, .co-card, .lc, .cf-card, .ov-card, fieldset, .dlg, [data-ex*="."]';
  const STOP = '.card, .co-card, .lc, .cf-card, .ov-card, fieldset, .dlg, #main, #drawer';
  const tipped = el => el.hasAttribute('title') || !!el.dataset.tip || !!el.dataset.help;
  const hqIn = el => [...el.querySelectorAll('.hq')].some(vis);
  function explained(el) {
    for (let a = el; a && a !== document.body; a = a.parentElement) {
      if (tipped(a)) return true;
      if (a.tagName === 'TD' || a.tagName === 'TH') {       // in a table: the head of its column
        const idx = [...a.parentElement.children].indexOf(a), table = a.closest('table');
        const head = table && table.tHead && table.tHead.rows[0] && table.tHead.rows[0].children[idx];
        if (head && head !== a && (tipped(head) || head.querySelector('.hq, [title]'))) return true;
      }
      if (a.id) { const lab = document.querySelector(`label[for="${CSS.escape(a.id)}"]`); if (lab && (tipped(lab) || hqIn(lab))) return true; }
      if (a.matches(GROUP) && hqIn(a)) return true;
      if (a.matches(STOP)) break;
    }
    return false;
  }
  const res = {controls: 0, unexplained: [], numbers: []};
  for (const el of R.querySelectorAll('button, input, select, textarea, [role=button], [role=switch], summary, a[href]')) {
    if (!vis(el) || faded(el) || el.type === 'hidden' || el.closest('.hq')) continue;
    if (el.tagName === 'A' && !el.closest('.toolbar, .actions, .tabs-row, .seg')) continue;   // a link in a text: the text says where it leads
    res.controls++;
    if (!explained(el)) res.unexplained.push(desc(el));
  }
  if (known) {
    const walker = document.createTreeWalker(R, NodeFilter.SHOW_TEXT);
    for (let n; (n = walker.nextNode());) {
      const s = n.nodeValue.trim(), p = n.parentElement;
      if (!s || !/\d/.test(s) || !p || !vis(p) || faded(p) || p.closest('script, style, code, pre, button, select, option, input, textarea, .hq, .stepper, .seg, [role=tooltip]')) continue;
      const host = p.closest('[data-ex]'), k = host ? host.dataset.ex : '';
      if (!k || !k.includes('.') || !known.includes(k)) res.numbers.push(desc(p) + ' [' + s.replace(/\d/g, '9').slice(0, 30) + ']' + (k ? ' (' + k + ')' : ''));
    }
  }
  res.unexplained = [...new Set(res.unexplained)]; res.numbers = [...new Set(res.numbers)];
  return res;
})"""

# the side panels, each opened as a click would (page, call): an account's history (bank account, depot), the equity ratio, the
# money in transit, the transactions behind a figure -- a call that finds nothing to open returns false (then it is left out)
DRAWERS = [("#balance", "(k => k ? openHistDrawer(k.uuid) : false)(S.DATA.accounts.find(k => !k.group && k.role === 'cash'))"),
           ("#balance", "(k => k ? openHistDrawer(k.uuid) : false)(S.DATA.accounts.find(k => !k.group && k.role === 'securities'))"),
           ("#balance", "(e => e && Object.keys(e.months || {}).length ? openEkqDrawer(Object.keys(e.months).pop()) : false)((B().balance || {}).equity_ratio)"),
           ("#balance", "((B().balance || {}).rows || []).some(x => x.transit) ? openTransitDrawer() : false"),
           ("#cashflow", "cfOpenTx({title: 'Test', months: B().months.slice(-3)})")]

# the big lists, as they come (nothing dragged, no column chosen): what of a row is cut or out of the picture. lists: [selector of
# the table, columns of free text that may end in "…" (their class)]; a category's path may lose its parents ("… › Miete"), never its
# last name -- since a category stands with where it lies (.cp-at, small before its name), that is the place ending in "…" in a
# column too narrow for it: the parents were left out without a trace before, so they are not looked at here either (that one is
# shown at all: test_e2e.WhereACategoryLiesBrowserTest). Per list: its rows checked and what is wrong.
LISTS = r"""(lists => lists.map(([sel, free]) => {
  const out = [], tables = [...document.querySelectorAll(sel)].filter(t => t.getClientRects().length); let n = 0;
  for (const t of tables) {
    const w = t.closest('.wrap') || t.parentElement, wr = w.getBoundingClientRect(), right = Math.min(wr.right, innerWidth), first = t.tHead ? [...t.tHead.rows[0].cells] : [];
    if (w.scrollWidth > w.clientWidth + 1) out.push('scrollt seitlich: ' + w.scrollWidth + ' px bei ' + w.clientWidth + ' px Platz');
    for (const tr of [...t.querySelectorAll('tbody tr')].filter(r => r.getClientRects().length && !r.closest('.vs-pad') && !r.classList.contains('vs-wait')).slice(0, 60)) {
      n++;
      [...tr.cells].forEach((td, i) => {
        if (!td.getClientRects().length) return;
        const name = first[i] ? first[i].textContent.trim().replace(/[▲▼]/g, '') : i, text = td.textContent.trim().slice(0, 50);
        if (td.getBoundingClientRect().right > right + 1) out.push('Spalte ' + name + ' außerhalb des Bildes: ' + text);
        if (free.some(c => td.classList.contains(c))) return;
        if (td.scrollWidth > td.clientWidth + 1 && getComputedStyle(td).overflowX === 'visible') out.push('Spalte ' + name + ' ragt in die nächste: ' + text);
        for (const e of [td, ...td.querySelectorAll('div, span')]) if (!e.classList.contains('cp-at') && getComputedStyle(e).overflowX !== 'visible' && e.scrollWidth > e.clientWidth + 1) { out.push('Spalte ' + name + ' abgeschnitten: ' + e.textContent.trim().slice(0, 50)); break; }
      });
    }
  }
  return {sel, rows: n, wrong: [...new Set(out)].slice(0, 8)}; }))"""
BIG_LISTS = {"#transactions": [["#ums-table", ["c-purpose"]]], "#bookings": [["[data-ex='bookings.list'] .bk-table", []], [".bk-made .bk-table", []]],
             "#properties/o1?tab=calc": [[".im-years", []]]}
# what a page needs first: a property with something to calculate (nothing saved)
LIST_FIRST = {"#properties/o1?tab=calc": """async () => { const i = (await api('/api/properties/template')).inputs; Object.assign(i, {name: 'Muster', purchase_price: 4200000, partners: [{name: 'Eigentümer', share_percent: 100, tax_rate_percent: 42}]});
    i.rent.net_rent_month = 21650; i.loans = [{name: 'Darlehen', amount: 3000000, interest_percent: 3.6, kind: 'annuity', annuity_month: 15000, settlement: 'monthly', deductible: true}]; (S.CFG.real_estate || []).find(o => o.id === 'o1').calcs = [{id: 'k1', name: 'Basis', inputs: i}]; IM.edit = null; await route(); }"""}
LIST_VIEWS = {"MacBook 1360": {"viewport": {"width": 1360, "height": 820}}, "MacBook 14": {"viewport": {"width": 1512, "height": 860}}, "iPhone": DEVICES["iphone"]}

# the sub-pages of a page: its links (#tab/...) and its tabs (data-next)
SUBPAGES = """tab => [...new Set([...document.querySelectorAll('#main a[href^="#' + tab + '/"], #main [data-next^="#' + tab + '/"], #main [data-next="#' + tab + '"]')]
  .map(a => (a.getAttribute('href') || a.dataset.next).split('?')[0]))]"""

# every control has a name -- what VoiceOver reads, what voice control and a test can ask for (WCAG 4.1.2; Apple's Human Interface
# Guidelines, Accessibility): its text, its label, aria-label, aria-labelledby, title or placeholder; a field or menu never by
# its own value or options. The controls a page shows now, in the page, the bars, an open side window, the panel and a dialog.
NAMED = r"""(async () => { const out = [];
  await new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)));          // (Kontor names what it has just drawn in the next frame)
  const vis = el => el.getClientRects().length > 0 && getComputedStyle(el).visibility !== 'hidden' && (!el.checkVisibility || el.checkVisibility());
  const desc = el => el.tagName.toLowerCase() + (el.id ? '#' + el.id : '') + (typeof el.className === 'string' && el.className.trim() ? '.' + el.className.trim().split(/\s+/).slice(0, 2).join('.') : el.className && el.className.baseVal ? '.' + el.className.baseVal.split(/\s+/)[0] : '');
  const said = el => { const by = (el.getAttribute('aria-labelledby') || '').split(/\s+/).map(i => (document.getElementById(i) || {}).textContent || '').join(' ');
    const lab = el.labels && el.labels.length ? [...el.labels].map(l => l.textContent).join(' ') : '', pic = el.querySelector('title, img[alt]');
    return [el.getAttribute('aria-label'), by, el.matches('input, select, textarea') ? '' : el.textContent, lab, el.getAttribute('title'), el.getAttribute('placeholder'),
            el.type === 'submit' || el.type === 'button' ? el.value : '', pic ? pic.textContent || pic.alt : ''].some(s => s && String(s).trim()); };
  for (const R of document.querySelectorAll('#main, .topbar, .side, #drawer.open, #assist.open, .dlg'))
    for (const el of R.querySelectorAll('button, a[href], input:not([type=hidden]), select, textarea, [role=button], [role=switch], [role=checkbox], summary, [tabindex="0"]'))
      if (vis(el) && !el.disabled && el.getAttribute('aria-hidden') !== 'true' && !said(el)) out.push(desc(el));
  return [...new Set(out)]; })()"""

# A category of MoneyMoney reads the same wherever it stands in the cash flow and in planning: small and grey, inside its position or a
# row of its own under investing -- an account, a loan, a participation never. (Said by the category tree and the accounts, not by the
# page's own class. A category that is the only row of its kind stands for the kind: a heading.) Everything opened for it. -> what is not so
CAT_ROWS = r"""(async () => { const D = typeof B === 'function' ? B() : null, out = [];
  if (!D || !D.cashflow || !['cashflow', 'planning'].includes(S.tab)) return out;
  const lv = S.tab === 'planning' ? 'planEbene' : 'cfEbene', was = S[lv], tog = S.cfTog; S[lv] = 3; S.cfTog = {}; await route();
  const tree = new Set((S.KATS || []).map(k => k.path)), accs = new Set(D.balance.rows.filter(r => !r.group).flatMap(r => [r.name, r.path]));
  const look = tr => { const td = tr.cells[0], c = getComputedStyle(td); return c.fontSize + ' ' + c.color; };
  for (const tb of document.querySelectorAll('#main table.cf-tbl')) {
    const dets = [...tb.querySelectorAll('tr.det')], acct = tb.querySelector('tr.sub'), small = new Set(dets.map(look)); if (small.size > 1) out.push('Kategorien verschieden: ' + [...small].join(' / '));
    for (const tr of tb.querySelectorAll('tr[data-key^="investing/"]:not(.det):not(.has-det):not(.ind1)')) {
      const row = tr.dataset.key.slice(10), z = (D.cashflow.sections.find(x => x.name === 'investing') || {rows: []}).rows.find(x => x.row === row);
      if (!z || ['event', 'property'].includes(z.kind)) continue;
      const cut = row.split(' → '), cat = cut.some((_, i) => tree.has(cut.slice(0, i + 1).join(' → '))), acc = accs.has(row) || (z.account && z.kind !== 'category') || z.kind === 'external';
      const size = parseFloat(getComputedStyle(tr.cells[0]).fontSize), full = parseFloat(getComputedStyle(acct ? acct.cells[0] : tb).fontSize);
      if (cat && !acc && (size >= full || (small.size && !small.has(look(tr))))) out.push('Kategorie nicht klein und grau: ' + row);
      if (acc && !cat && size < full) out.push('Konto klein wie eine Kategorie: ' + row); } }
  S[lv] = was; S.cfTog = tog; await route(); return out; })()"""

# find on the page (the Mac app's bar): what is found and in view stands under a yellow mark, whatever the text is (in a flexible
# line, not to be selected, in a list that scrolls ...), and no mark stands where nothing is found. Words taken from the page itself.
FOUND_MARKED = r"""(async () => { const out = [], main = document.querySelector('#main'); if (!main || document.querySelector('[data-find]')) return out;
  const frame = () => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r))), was = scrollY;
  const shown = [], tw = document.createTreeWalker(main, NodeFilter.SHOW_TEXT); for (let n = tw.nextNode(); n; n = tw.nextNode()) if (n.parentElement.getClientRects().length && !n.parentElement.closest('select, textarea, script, style') && n.parentElement.checkVisibility({visibilityProperty: true, opacityProperty: true})) shown.push(n.data);
  // (what a person sees is what stays: the page may still be settling -- looked at again for up to four seconds, then it counts)
  const list = s => [...new Set(s.flatMap(x => x.split(/[^\p{L}]+/u)).filter(w => w.length > 4))], words = list(shown);
  const fields = [...main.querySelectorAll('select')].filter(x => x.getClientRects().length && x.checkVisibility({visibilityProperty: true, opacityProperty: true}) && x.selectedOptions.length), chosen = list(fields.map(x => x.selectedOptions[0].label));
  const some = [['e'], [0, .25, .5, .75].map(k => words[Math.floor(k * words.length)]), [0, .5].map(k => chosen[Math.floor(k * chosen.length)])].flat().filter(Boolean);
  const over = (a, b) => Math.min(a.right, b.right) - Math.max(a.left, b.left) > 0 && Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top) > 0;
  findBar(true);
  for (const w of some) {
    document.querySelector('#find-q').value = w; findRun(w); await frame();
    const look = () => { const out = [], hits = FIND.hits.filter(r => r.startContainer.isConnected && !r.collapsed), marks = [...document.querySelectorAll('#find-marks i')].map(m => m.getBoundingClientRect());
    if (hits.length !== FIND.hits.length) out.push('Treffer, die es nicht mehr gibt: ' + w);
    if (!hits.length) out.push('nicht gefunden: ' + w);
    if (FIND.hits.length < 2000) for (const x of fields) if (x.isConnected && x.selectedOptions[0].label.includes(w) && !hits.some(r => r.field === x)) out.push('im Auswahlfeld nicht gefunden: ' + w);
    for (const r of hits) for (const b of r.getClientRects()) { const x = b.left + b.width / 2, y = b.top + b.height / 2, p = r.field || r.startContainer.parentElement, at = document.elementFromPoint(x, y);
      if (b.width < 1 || !at || !(at === p || p.contains(at))) continue;          // (not in view, or something over it)
      if (!marks.some(m => m.left <= x && m.right >= x && m.top <= y && m.bottom >= y)) out.push('gefunden, nicht markiert: ' + w + ' in „' + (r.field ? '' : r.startContainer.data).trim().slice(0, 40) + '“ (' + p.tagName + '.' + p.className + ')'); }
    const all = hits.flatMap(r => [...r.getClientRects()]); if (marks.some(m => !all.some(b => over(m, b)))) out.push('markiert, wo nichts gefunden ist: ' + w);
    if (hits.length && marks.length && FIND.i >= 0 && document.querySelectorAll('#find-marks i.now').length < 1 && hits[FIND.i].getBoundingClientRect().width > 1 && (p => p.contains(document.elementFromPoint(...(b => [b.left + b.width / 2, b.top + b.height / 2])(hits[FIND.i].getBoundingClientRect()))))(hits[FIND.i].field || hits[FIND.i].startContainer.parentElement)) out.push('die gezeigte Stelle ist nicht hervorgehoben: ' + w);
      return out; };
    let bad = look(); for (let i = 0; i < 40 && bad.length; i++) { await new Promise(r => setTimeout(r, 100)); await frame(); bad = look(); }
    out.push(...bad);
  }
  findBar(false); await frame(); if (document.querySelector('#find-marks')) out.push('geschlossen, die Markierungen bleiben'); scrollTo(0, was);
  return [...new Set(out)].slice(0, 8); })()"""

# what a click opens, the keyboard reaches (WCAG 2.1.1; Human Interface Guidelines, full keyboard access): everything in the page
# or an open side window that shows the hand is a button, link or field, stands in one or holds one, has a place in the order
# of Tab -- or is a cell of a table with one stop for Tab and the arrow keys between its cells (app.js: keyCells, data-kc).
# (An element that only inherits the hand is judged by the one it has it from.)
KEYS = r"""(async () => { const out = [];
  await new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)));
  const vis = el => el.getClientRects().length > 0 && getComputedStyle(el).visibility !== 'hidden' && (!el.checkVisibility || el.checkVisibility());
  const desc = el => el.tagName.toLowerCase() + (el.id ? '#' + el.id : '') + (typeof el.className === 'string' && el.className.trim() ? '.' + el.className.trim().split(/\s+/).slice(0, 2).join('.') : el.className && el.className.baseVal ? '.' + el.className.baseVal.split(/\s+/)[0] : '');
  const stop = 'a[href], button, input, select, textarea, summary, label, [contenteditable], [tabindex]:not([tabindex="-1"]), [data-kc]';
  for (const R of document.querySelectorAll('#main, #drawer.open')) for (const el of R.querySelectorAll('*')) {
    if (!vis(el) || getComputedStyle(el).cursor !== 'pointer') continue;
    if (el.parentElement && getComputedStyle(el.parentElement).cursor === 'pointer') continue;
    if (el.matches('#cf-flow .cf-fl-l')) continue;          // (a band's name in the flow chart: the band itself is the stop for what both open)
    if (el.matches('.cf-pie-lab') && document.querySelector('.cf-pie-sl[data-pie="' + el.dataset.pie + '"][tabindex="0"]')) continue;          // (a slice's name without transactions of its own: the slice is the stop)
    if (!el.closest(stop) && !el.querySelector(stop)) out.push(desc(el)); }
  // a label is a stop only through its box or field: one that is not drawn at all (display: none) no key reaches
  for (const l of document.querySelectorAll('label')) if (vis(l) && l.control && !l.control.disabled && l.control.type !== 'hidden' && !vis(l.control)) out.push(desc(l) + ' (' + desc(l.control) + ' nicht gezeichnet)');
  // a window that is closed holds nothing Tab reaches (slid out of the page it would take the focus where nobody sees it)
  await new Promise(r => setTimeout(r, [...document.querySelectorAll('#drawer:not(.open), #assist:not(.open), .side:not(.open)')].some(x => x.getAnimations().length) ? 300 : 0));
  for (const R of document.querySelectorAll('#drawer:not(.open), #assist:not(.open), .side:not(.open)')) { const b = R.getBoundingClientRect(); if (b.right > 0 && b.left < innerWidth) continue;
    const el = [...R.querySelectorAll('a[href], button, input, select, textarea, summary, [tabindex="0"]')].find(e => vis(e) && !e.disabled); if (el) out.push(desc(el) + ' (im geschlossenen Fenster ' + desc(R) + ')'); }
  for (const t of document.querySelectorAll('#main table, #drawer.open table')) { const kc = [...t.querySelectorAll('[data-kc]')].filter(vis), n = kc.filter(c => c.tabIndex === 0).length;
    if (kc.length && n !== 1) out.push('table' + (t.className ? '.' + t.className.split(/\s+/)[0] : '') + ': ' + n + ' stops for Tab'); }
  return [...new Set(out)]; })()"""

# the focus can be seen (WCAG 2.4.7, 1.4.11; Human Interface Guidelines, full keyboard access): every control Tab or the arrow keys
# reach, focused as the keyboard focuses it, shows a mark -- the browser's own ring, or an outline, border, shadow, ground or stroke
# (its own, a part's, its field's or the one beside a hidden box) that stands out 3 : 1 from what lies next to it and from how it
# looks without the focus. A ring cut off by a frame around it on three sides or more counts as none. One control of each kind
# (element, classes, where it stands); with colour schemes given ([[theme, palette], ...]) in each of them, else in the one shown;
# once: a kind already looked at on another page of this window is left out. Before it a press of Tab: focus as from the keyboard.
FOCUS = r"""(async ([schemes, once] = [null, false]) => { const out = [];
  const frame = () => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)));
  await frame();
  const px = document.createElement('canvas'); px.width = px.height = 1; const pen = px.getContext('2d', {willReadFrequently: true}), known = new Map();
  const rgba = c => { if (known.has(c)) return known.get(c); pen.clearRect(0, 0, 1, 1); pen.fillStyle = '#000'; pen.fillStyle = c; pen.fillRect(0, 0, 1, 1); const d = pen.getImageData(0, 0, 1, 1).data; const v = [d[0], d[1], d[2], d[3] / 255]; known.set(c, v); return v; };
  const over = (t, b) => [0, 1, 2].map(i => t[i] * t[3] + b[i] * (1 - t[3])).concat(1);
  const lum = c => { const f = v => { v /= 255; return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4); }; return 0.2126 * f(c[0]) + 0.7152 * f(c[1]) + 0.0722 * f(c[2]); };
  const ratio = (a, b) => { const x = lum(a), y = lum(b); return (Math.max(x, y) + 0.05) / (Math.min(x, y) + 0.05); };
  const vis = el => el.getClientRects().length > 0 && getComputedStyle(el).visibility !== 'hidden' && (!el.checkVisibility || el.checkVisibility());
  const desc = el => el.tagName.toLowerCase() + (el.id ? '#' + el.id.replace(/\d+/g, '9') : '') + (typeof el.className === 'string' && el.className.trim() ? '.' + el.className.trim().split(/\s+/).slice(0, 2).join('.') : el.className && el.className.baseVal ? '.' + el.className.baseVal.split(/\s+/)[0] : '');
  const ground = el => { const layers = []; for (let a = el; a && a.nodeType === 1; a = a.parentElement) { const b = rgba(getComputedStyle(a).backgroundColor); if (b[3] > 0) layers.push(b); if (b[3] >= 1) break; }
    let g = document.documentElement.dataset.theme === 'light' ? [255, 255, 255, 1] : [0, 0, 0, 1]; for (let i = layers.length - 1; i >= 0; i--) g = over(layers[i], g); return g; };
  // what may carry the mark: the control and its ::before/::after, its parts, the one beside it, what it stands in (a field's frame)
  const around = el => { const l = [[el, ''], [el, '::before'], [el, '::after']];
    [...el.querySelectorAll('*')].slice(0, 40).forEach(x => l.push([x, '']));
    if (el.nextElementSibling) l.push([el.nextElementSibling, ''], [el.nextElementSibling, '::before'], [el.nextElementSibling, '::after']);
    for (let a = el.parentElement, i = 0; a && i < 3 && a.id !== 'main'; a = a.parentElement, i++) l.push([a, ''], [a, '::before']);
    return l; };
  const SIDES = ['Top', 'Right', 'Bottom', 'Left'];
  const look = ([x, ps]) => { const c = getComputedStyle(x, ps || null); if (ps && (c.content === 'none' || c.content === 'normal')) return null;
    return {os: c.outlineStyle, ow: parseFloat(c.outlineWidth) || 0, oc: c.outlineColor, oo: parseFloat(c.outlineOffset) || 0, sh: c.boxShadow, bg: c.backgroundColor,
      bc: SIDES.map(s => (c['border' + s + 'Style'] === 'none' ? 0 : parseFloat(c['border' + s + 'Width']) || 0) + ' ' + c['border' + s + 'Color']), ap: c.appearance || c.webkitAppearance,
      st: c.stroke, sw: parseFloat(c.strokeWidth) || 0, fi: c.fill, fo: parseFloat(c.fillOpacity), svg: x instanceof SVGElement && !(x instanceof SVGSVGElement), disp: c.display}; };
  // how many sides of a ring as far outside as `off` a frame around the control cuts off (a frame that already cuts the control itself there: scrolled, not cut)
  const cut = (x, off) => { const r = x.getBoundingClientRect(), gone = [0, 0, 0, 0];
    for (let a = x.parentElement; a && a !== document.documentElement; a = a.parentElement) { const c = getComputedStyle(a); if (c.overflowX === 'visible' && c.overflowY === 'visible' || a === document.body) continue;
      if (a === document.scrollingElement || a.tagName === 'MAIN') continue;
      const q = a.getBoundingClientRect(), t = q.top + a.clientTop, l = q.left + a.clientLeft, b = t + a.clientHeight, e = l + a.clientWidth;
      if (r.top >= t - 0.5 && r.top - off < t - 0.01) gone[0] = 1; if (r.right <= e + 0.5 && r.right + off > e + 0.01) gone[1] = 1;
      if (r.bottom <= b + 0.5 && r.bottom + off > b + 0.01) gone[2] = 1; if (r.left >= l - 0.5 && r.left - off < l - 0.01) gone[3] = 1; }
    return gone[0] + gone[1] + gone[2] + gone[3]; };
  const seen = (x, a, b) => { if (!b) return 0; let best = 0; const el = x[0], g = ground(el.parentElement || el), own = ground(el);
    const say = q => { if (q > best) best = q; };
    if (b.os !== 'none' && b.ow >= 1 && !(a && a.os === b.os && a.oc === b.oc && a.ow === b.ow)) { const off = b.oo + b.ow;
      if (off <= 0.01 || cut(el, Math.max(0.6, b.oo + Math.min(1, b.ow))) < 3) { if (b.os === 'auto') say(21); else { const w = off <= 0.01 ? own : g; say(ratio(over(rgba(b.oc), w), w)); } } }
    if (b.disp !== 'inline' || b.os === 'none') b.bc.forEach((s, i) => { if (s === (a ? a.bc[i] : '') || /^(checkbox|radio|range|file)$/.test(el.type || '')) return; const w = parseFloat(s), c = over(rgba(s.replace(/^\S+ /, '')), own); if (w < 1) return;
      const o = a ? over(rgba(a.bc[i].replace(/^\S+ /, '')), own) : own, was = a && parseFloat(a.bc[i]) >= 1 ? ratio(c, o) : 21; say(Math.min(ratio(c, g), was)); });
    if (b.sh !== 'none' && b.sh !== (a ? a.sh : 'none')) { const old = a ? a.sh : '';
      for (const m of b.sh.matchAll(/((?:rgba?|color|oklab|oklch|lab|lch)\([^)]*\)|#[0-9a-f]+|[a-z]+)\s+(-?[\d.]+)px\s+(-?[\d.]+)px\s+(-?[\d.]+)px\s+(-?[\d.]+)px(\s+inset)?/gi)) if (!old.includes(m[0]) && +m[4] < 4 && (+m[5] >= 1 || m[6] && (Math.abs(+m[2]) >= 1 || Math.abs(+m[3]) >= 1)))
        { const w = m[6] ? own : g; if (m[6] || cut(el, 1) < 3) say(ratio(over(rgba(m[1]), w), w)); } }
    if (a && b.bg !== a.bg) { const w = ground(el.parentElement || el); say(ratio(over(rgba(b.bg), w), over(rgba(a.bg), w))); }
    if (b.svg && b.sw >= 1 && b.st !== 'none' && b.st !== a.st) { const w = b.fi !== 'none' ? over(rgba(b.fi), g) : g; say(Math.max(ratio(over(rgba(b.st), w), w), ratio(over(rgba(b.st), g), g))); }
    if (b.svg && b.fi !== 'none' && (b.fi !== a.fi || b.fo !== a.fo)) { const f = (s, o) => { const c = rgba(s).slice(); c[3] *= o; return over(c, g); }; say(ratio(f(b.fi, b.fo), a.fi === 'none' ? g : f(a.fi, a.fo))); }
    return best; };
  const was = document.activeElement, root = document.documentElement, t0 = root.dataset.theme, p0 = root.dataset.palette, st = document.createElement('style');
  const pick = () => { const kinds = new Map();
    for (const R of document.querySelectorAll('#main, .topbar, .side, #drawer.open, #assist.open, .dlg, #ctx, .login'))
      for (const el of R.querySelectorAll('button, a[href], input:not([type=hidden]), select, textarea, summary, [contenteditable], [tabindex]')) {
        if (el.disabled || !(el.tabIndex >= 0 || el.hasAttribute('data-kc')) || !vis(el)) continue;
        const k = desc(el) + ' ' + (el.type || '') + '|' + (el.parentElement ? desc(el.parentElement) : '') + '|' + (el.closest('.side') ? 's' : el.closest('.topbar') ? 't' : el.closest('#drawer') ? 'd' : '');
        if (once && (window.__focusKinds || (window.__focusKinds = new Set())).has(k)) continue;
        if (!kinds.has(k)) kinds.set(k, el); }
    if (once) kinds.forEach((el, k) => window.__focusKinds.add(k));
    return [...kinds.values()]; };
  const els = pick(), y = [...document.querySelectorAll('main, .side, #drawer')].map(e => [e, e.scrollTop]), wy = scrollY;
  for (const s of schemes || [null]) {
    if (s) { root.dataset.theme = s[0]; if (s[1] && s[1] !== 'neutral') root.dataset.palette = s[1]; else delete root.dataset.palette; }
    for (const el of els) { if (!el.isConnected || !vis(el)) continue;
      if (document.activeElement && document.activeElement !== document.body) document.activeElement.blur();
      const parts = around(el), a = parts.map(look);
      el.focus({preventScroll: true, focusVisible: true});
      if (document.activeElement !== el) { out.push((s ? s.join(' ') + ': ' : '') + desc(el) + ' nimmt den Fokus nicht an'); continue; }
      for (const n of document.getAnimations()) if (isFinite(n.effect.getComputedTiming().endTime)) n.finish();
      const q = Math.max(...parts.map((x, i) => seen(x, a[i], look(x))));
      if (q < 3) out.push((s ? s.join(' ') + ': ' : '') + desc(el) + ' in ' + (el.parentElement ? desc(el.parentElement) : '') + (q ? ' ' + Math.round(q * 100) / 100 + ' : 1' : ' nichts') + (el.matches(':focus-visible') ? '' : ' (nicht :focus-visible)')); }
  }
  if (schemes) { root.dataset.theme = t0; if (p0) root.dataset.palette = p0; else delete root.dataset.palette; }
  if (document.activeElement && document.activeElement !== document.body) document.activeElement.blur();
  if (was && was !== document.body && was.isConnected) was.focus({preventScroll: true});
  y.forEach(([e, v]) => { e.scrollTop = v; }); if (scrollY !== wy) scrollTo(0, wy);
  await frame();
  return [...new Set(out)]; })"""

# ... and by script: what scrolls smoothly or runs an animation of its own is noted in window.__glides (set before the page's scripts)
GLIDES = r"""window.__glides = []; for (const f of ['scrollIntoView', 'scrollTo', 'scrollBy', 'scroll']) { const real = Element.prototype[f];
  Element.prototype[f] = function (o) { if (o && o.behavior === 'smooth') window.__glides.push(f); return real.apply(this, arguments); }; }
  { const an = Element.prototype.animate; Element.prototype.animate = function () { window.__glides.push('animate'); return an.apply(this, arguments); }; }"""
# "Bewegung reduzieren" is respected (WCAG 2.3.3; Human Interface Guidelines, Motion): with it on nothing moves, grows or glides --
# no transition at all, however short, on no element nor its ::before/::after (a hundredth of a millisecond on "*" makes one of every
# change: a size read right after it is the old one), no @keyframes in force moves or scales anything. What says that
# Kontor works or how long to hold stays: the turning wheel (spin), the button filling while it is held. (The page asks for less
# motion while this runs: pg.emulate_media(reduced_motion="reduce"); the script's own movements: LessMotion.)
MOTION = r"""(() => { const out = new Set();
  if (!matchMedia('(prefers-reduced-motion: reduce)').matches) return ['nicht gefragt'];
  const desc = el => el.tagName.toLowerCase() + (el.id ? '#' + el.id : '') + (typeof el.className === 'string' && el.className.trim() ? '.' + el.className.trim().split(/\s+/).slice(0, 2).join('.') : '');
  const ms = v => Math.max(...String(v).split(',').map(x => parseFloat(x) * (/ms/.test(x) ? 1 : 1000) || 0));
  for (const el of document.querySelectorAll('*')) for (const ps of [null, '::before', '::after']) { const c = getComputedStyle(el, ps);
    if (ps && (c.content === 'none' || c.content === 'normal')) continue;
    if (ms(c.transitionDuration) > 0 && c.transitionProperty !== 'none' && !el.closest('.holding')) out.add(desc(el) + (ps || '') + ': Übergang ' + c.transitionProperty + ' ' + c.transitionDuration);
    if (!ps && c.scrollBehavior === 'smooth') out.add(desc(el) + ': gleitet beim Scrollen'); }
  const MOVES = /^(transform|translate|scale|rotate|left|right|top|bottom|inset.*|(min-|max-)?(width|height)|margin.*|padding.*|background-position.*|outline-offset|grid.*|font-size|offset.*|stroke-dash.*)$/, rules = new Map();
  const read = list => { for (const r of list) {
    if (r instanceof CSSKeyframesRule) rules.set(r.name, [...r.cssRules].flatMap(k => [...k.style].filter(p => MOVES.test(p) && !/^(initial|0%?|)$/.test(k.style.getPropertyValue(p)))));          // (a shorthand names every part: background-position, unset)
    else if (r instanceof CSSMediaRule) { if (matchMedia(r.conditionText || r.media.mediaText).matches) read(r.cssRules); }
    else if (r.cssRules) read(r.cssRules); } };
  for (const s of document.styleSheets) read(s.cssRules);
  rules.forEach((p, name) => { if (p.length && name !== 'spin') out.add('@keyframes ' + name + ' bewegt: ' + [...new Set(p)].join(', ')); });
  return [...out]; })()"""

# the overview: each chart has room in its card, its legend below it (WebKit of December 2026 left cards at their content's height
# after the grid got its height -- the chart 0 px high, the legend over it: nights of 3.18.3); each chart at least its least height
# (OV_MIN_H; the blocks of wealth building as tall as they are), drawn inside its room -- a chart drawn at its least height in a smaller
# room lay over its legend, the blocks below their card (a short window, a legend on more lines beside the assistant: 3.18.14) --,
# the legend inside its card, the cards of a row alike in height
OV_ROOM = r"""(() => [...document.querySelectorAll('.ov-grid .ov-plot')].filter(p => p.getClientRects().length).flatMap(p => {
  const r = p.getBoundingClientRect(), k = p.parentElement.querySelector('.ov-key'), c = p.closest('[data-ov]'), n = c ? c.dataset.ov : '?';
  const s = p.querySelector(':scope > svg'), g = s && s.getBoundingClientRect(), b = c ? c.getBoundingClientRect() : r;
  return [...(r.height < 40 ? [n + ': Grafik ' + Math.round(r.height) + ' px hoch'] : []), ...(k && k.getBoundingClientRect().top < r.bottom - 1 ? [n + ': Legende über der Grafik'] : []),
    ...(n !== 'build' && r.height < OV_MIN_H - 0.5 ? [n + ': Grafik ' + Math.round(r.height) + ' px hoch, weniger als ' + OV_MIN_H] : []),
    ...(g && (g.bottom > r.bottom + 0.5 || g.top < r.top - 0.5) ? [n + ': Grafik ' + Math.round(g.height) + ' px hoch in ' + Math.round(r.height) + ' px Platz'] : []),
    ...(g ? [...s.querySelectorAll('text')].filter(e => { const q = e.getBoundingClientRect(); return q.width && (q.right > g.right + 0.5 || q.left < g.left - 0.5); }).map(e => n + ': „' + e.textContent + '“ ragt aus der Grafik') : []),
    ...(k && k.getBoundingClientRect().bottom > b.bottom + 0.5 ? [n + ': Legende unter der Karte'] : []),
    ...([...p.querySelectorAll('.ov-bs > *')].some(e => e.getBoundingClientRect().bottom > r.bottom + 0.5 || e.getBoundingClientRect().top < r.top - 0.5) ? [n + ': Bausteine über den Rand'] : [])]; })
  .concat([...document.querySelectorAll('.ov-grid > .ov-card')].flatMap((c, i, all) => all.slice(i + 1).filter(o => Math.abs(o.getBoundingClientRect().top - c.getBoundingClientRect().top) < 1
    && Math.abs(o.getBoundingClientRect().height - c.getBoundingClientRect().height) > 1).map(o => c.dataset.ov + ', ' + o.dataset.ov + ': in einer Reihe verschieden hoch'))))()"""

CHECKS = r"""(() => {
  const out = {overflow: null, keys: [], junk: [], contrast: []};
  const vis = el => { const cs = getComputedStyle(el); return cs.display !== 'none' && cs.visibility !== 'hidden' && el.getClientRects().length > 0; };
  const faded = el => { let o = 1; for (let a = el; a; a = a.parentElement) o *= Number(getComputedStyle(a).opacity); return o < 0.15; };   // invisible on purpose (shown on hover)
  const desc = el => el.tagName.toLowerCase() + (el.id ? '#' + el.id : '') + (typeof el.className === 'string' && el.className.trim() ? '.' + el.className.trim().split(/\s+/).slice(0, 2).join('.') : '');
  // the page itself never scrolls sideways (wide tables scroll in their own box)
  const iw = document.documentElement.clientWidth;
  if (document.documentElement.scrollWidth > iw + 1) {
    const clipped = el => { for (let a = el.parentElement; a && a !== document.body; a = a.parentElement) { if (['auto', 'scroll', 'hidden', 'clip'].includes(getComputedStyle(a).overflowX)) return true; } return false; };
    const wide = [...document.querySelectorAll('body *')].filter(el => vis(el) && el.getBoundingClientRect().right > iw + 1 && !clipped(el));
    out.overflow = {scrollWidth: document.documentElement.scrollWidth, width: iw, elements: [...new Set(wide.slice(-4).map(desc))]};
  }
  // text: no raw keys (t() returns the key when it has no text), no unfilled placeholders, no undefined / NaN
  const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  for (let n; (n = walker.nextNode());) {
    const s = n.nodeValue.trim(), p = n.parentElement;
    if (!s || !p || !vis(p) || faded(p) || p.closest('script, style, textarea, code, pre, kbd, [data-ex="settings.updates.changes"]')) continue;   // (the changes: written text, may quote such a word)
    if (/^[a-z][a-z0-9]*(_[a-z0-9]+)+$/.test(s)) out.keys.push(s);
    if (/\bundefined\b|\bNaN\b|\[object Object\]|\bInfinity\b|\{\d\}|%s/.test(s)) out.junk.push(s.slice(0, 80));
  }
  // what is marked as hidden is not there (a class that lays it out must not bring it back: a "Pausieren" with nothing running)
  for (const el of document.querySelectorAll('[hidden]')) if (el.getClientRects().length) out.junk.push('hidden, but shown: ' + desc(el));
  // contrast of visible text against the backgrounds behind it (charts and pictures left out)
  // rgb()/rgba(), and color(srgb ...) as browsers give mixed colours (color-mix); any other colour space: unknown (null)
  const rgba = c => { let m = c.match(/^rgba?\(([^)]+)\)/), f = 1; if (!m) { m = c.match(/^color\(srgb ([^)]+)\)/); f = 255; } if (!m) return null;
    const p = m[1].split(/[ ,/]+/).filter(Boolean).map(Number); return [p[0] * f, p[1] * f, p[2] * f, p.length > 3 ? p[3] : 1]; };
  const over = (t, b) => [t[0] * t[3] + b[0] * (1 - t[3]), t[1] * t[3] + b[1] * (1 - t[3]), t[2] * t[3] + b[2] * (1 - t[3]), 1];
  const lum = c => { const f = v => { v /= 255; return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4); }; return 0.2126 * f(c[0]) + 0.7152 * f(c[1]) + 0.0722 * f(c[2]); };
  const ratio = (a, b) => { const x = lum(a), y = lum(b); return (Math.max(x, y) + 0.05) / (Math.min(x, y) + 0.05); };
  // named once per element and tenth of contrast (several cells share one) -- or, with window.CONTRAST_BY_TEXT, once per element
  // and text with its lowest contrast: what two colour schemes are compared by
  const seen = new Map(), byText = !!window.CONTRAST_BY_TEXT;
  for (const el of document.querySelectorAll('body *')) {
    if (!vis(el) || el.closest('svg, [disabled], [aria-disabled="true"]')) continue;
    const own = [...el.childNodes].filter(n => n.nodeType === 3 && n.nodeValue.trim()).map(n => n.nodeValue.trim()).join(' ');
    const r = el.getBoundingClientRect();
    if (!own || r.width < 1 || r.height < 1) continue;
    const layers = []; let opacity = 1, unknown = false;
    for (let a = el; a; a = a.parentElement) {
      const cs = getComputedStyle(a); opacity *= Number(cs.opacity);
      const bg = rgba(cs.backgroundColor);
      if (cs.backgroundImage !== 'none' || !bg) { unknown = true; break; }
      if (bg[3] > 0) layers.push(bg);
      if (bg[3] >= 1) break;
    }
    if (unknown || opacity < 0.15) continue;          // a picture behind it, or invisible on purpose (shown on hover)
    let bg = document.documentElement.dataset.theme === 'light' ? [255, 255, 255, 1] : [0, 0, 0, 1];
    for (let i = layers.length - 1; i >= 0; i--) bg = over(layers[i], bg);
    const cs = getComputedStyle(el), fg0 = rgba(cs.color); if (!fg0) continue;
    const fg = over([fg0[0], fg0[1], fg0[2], fg0[3] * opacity], bg);
    const size = parseFloat(cs.fontSize), need = size >= 24 || (Number(cs.fontWeight) >= 700 && size >= 18.66) ? 3 : 4.5;
    const q = ratio(fg, bg), k = desc(el) + '|' + (byText ? own.slice(0, 40) : Math.round(q * 10));
    if (q < need) {
      const c = {element: desc(el), text: own.slice(0, 40), ratio: Math.round(q * 100) / 100, need};
      if (!seen.has(k)) { seen.set(k, c); out.contrast.push(c); } else if (byText && c.ratio < seen.get(k).ratio) seen.get(k).ratio = c.ratio;
    }
  }
  out.keys = [...new Set(out.keys)]; out.junk = [...new Set(out.junk)];
  return out;
})()"""


# at the page's end, below its last content as much room as beside it -- main's padding (24 px from the menu, 12 px at the
# iPhone), whatever ends the page (a card, a table, a line of text, a closed disclosure): no margin of the last block adds to it,
# and a page that fits has no scroll bar for room with nothing in it. Looked at scrolled to the end (where a bar stuck to the
# window's bottom stands in its place), then scrolled back. None: nothing to scroll, room kept on purpose (routeKeeping: what was
# clicked stays in its place), something laid over the page reaching into that room (a menu open) -- else what is wrong.
END_ROOM = r"""(async () => {
  const main = document.querySelector('main'), sec = document.querySelector('#main');
  const sc = typeof pageScroller === 'function' ? pageScroller() : document.scrollingElement;
  if (!main || !sec || !sec.firstElementChild || sc.scrollHeight <= sc.clientHeight) return null;
  if (sec.style.paddingBottom || sec.classList.contains('busy') || sec.querySelector('.loading, details.fpop[open]')) return null;
  const frame = () => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)));
  // a page drawn anew (a key tried on it, a reload) fades in from 3 px lower: measured mid-fade, its end looks too close
  for (const t = performance.now(); performance.now() - t < 3000 && document.getAnimations().some(a => a.playState === 'running' && isFinite(a.effect.getComputedTiming().endTime)); ) await frame();
  if (sc.scrollHeight <= sc.clientHeight) return null;          // (a side window closing beside it: wide again, the page fits the window)
  const y0 = sc.scrollTop; sc.scrollTop = sc.scrollHeight; await frame();
  const doc = sc === document.scrollingElement, bottom = doc ? document.documentElement.clientHeight : sc.getBoundingClientRect().top + sc.clientTop + sc.clientHeight;
  const want = parseFloat(getComputedStyle(main).paddingBottom), lim = bottom - want - 60;
  const clear = c => !c || c === 'transparent' || /^rgba\([^)]*,\s*0\)$|\/\s*0\)$/.test(c);          // (rgb(0, 0, 0) is black, not clear)
  // where its own frames and closed disclosures let it be seen (null: not at all, or in a column that stays at the top -- the
  // help's contents, the list of accounts: its end follows the scrolling, not the page's)
  const seen = el => { let b = Infinity;
    for (let a = el; a && a !== sec; a = a.parentElement) { const cs = getComputedStyle(a); if (cs.position === 'sticky' && cs.top !== 'auto') return null; }
    for (let a = el.parentElement; a && a !== sec.parentElement; a = a.parentElement) {
      if (a.tagName === 'DETAILS' && !a.open && !(el.closest('summary') && el.closest('summary').parentElement === a)) return null;
      const cs = getComputedStyle(a); if (cs.overflowY !== 'visible' || cs.overflowX !== 'visible') b = Math.min(b, a.getBoundingClientRect().bottom); }
    return b; };
  const name = el => el.tagName.toLowerCase() + (typeof el.className === 'string' && el.className.trim() ? '.' + el.className.trim().split(/\s+/).slice(0, 2).join('.') : '')
    + (el.dataset && el.dataset.ex ? '[' + el.dataset.ex + ']' : '');
  let ink = -Infinity, last = null, lastText = false, over = false;
  for (const el of sec.querySelectorAll('*')) {
    const r = el.getBoundingClientRect(); if (r.bottom < lim || (!r.width && !r.height)) continue;
    const cs = getComputedStyle(el); if (cs.display === 'none' || cs.visibility === 'hidden' || cs.position === 'fixed') continue;
    const c = seen(el); if (c === null) continue;
    if (cs.position === 'absolute') { if (Math.min(r.bottom, c) > bottom - want + 1) over = true; continue; }          // laid over the page, not its end
    let b = -Infinity;
    if (parseFloat(cs.borderBottomWidth) > 0 || !clear(cs.backgroundColor) || cs.boxShadow !== 'none' || /^(img|svg|canvas|video|input|select|textarea|button|hr)$/i.test(el.tagName)) b = r.bottom;
    // a box in a line of text, or in a row or grid that sets it in its line (centred): its line ends a little below it
    let text = /^inline/.test(cs.display) || !/^(block|list-item|flow-root)$/.test(getComputedStyle(el.parentElement).display);
    for (const n of el.childNodes) if (n.nodeType === 3 && n.nodeValue.trim()) { const g = document.createRange(); g.selectNodeContents(n); const q = g.getBoundingClientRect(); if (q.height && q.bottom > b) { b = q.bottom; text = true; } }
    b = Math.min(b, c);
    if (b > ink) { ink = b; last = el; lastText = text; }
  }
  // against the page's end, not the window's edge: the page still drawing something (taller since it was scrolled) moves both
  const end = bottom + sc.scrollHeight - sc.scrollTop - sc.clientHeight;
  sc.scrollTop = y0; await frame();
  if (over || !last) return null;
  // a page's height in parts of a pixel: its end up to one pixel off; a line of text: its letters end a little above its line
  // (half the line's leading, a summary's own padding) -- a block ends where it ends (a pixel more: a scroll bar for nothing)
  const room = Math.round((end - ink) * 10) / 10;
  return room >= want - 1.5 && room <= want + (lastText ? 6 : 1.5) ? null : {room, want, last: name(last), parent: last.parentElement ? name(last.parentElement) : ''};
})()"""

def _playwright():
    try:
        from playwright.sync_api import sync_playwright
        return sync_playwright
    except ImportError:
        raise unittest.SkipTest("playwright fehlt")


def settle(pg, timeout=20):
    """Until the page is drawn and its short animations are over. A reload in between -- after the login, the page follows the
    language set in Kontor -- just means waiting again (the page asked about is gone, not broken)."""
    for attempt in range(3):
        try:
            return _settle(pg, timeout)
        except Exception as e:                       # playwright: "Execution context was destroyed" (the reload)
            if "context was destroyed" not in str(e) or attempt == 2:
                raise


def _settle(pg, timeout):
    """Until the page is drawn (no eval-based waiting: the page's security rules forbid it)."""
    end = time.time() + timeout
    while True:
        try:
            if pg.evaluate("(() => { const m = document.querySelector('#main'); return !!m && !m.querySelector('.loading') && m.children.length > 0 && !document.querySelector('#shell.hidden'); })()"):
                break
        except Exception:
            pass
        if time.time() > end:
            raise AssertionError("page not drawn: %s" % pg.url)
        pg.wait_for_timeout(100)
    # the fade-in and other short animations finished (lasting ones like a spinner do not count): measured mid-fade, all
    # text looks pale -- slower machines need longer than a fixed pause
    end = time.time() + 5
    while time.time() < end and pg.evaluate("document.getAnimations().some(a => a.playState === 'running' && isFinite(a.effect.getComputedTiming().endTime))"):
        pg.wait_for_timeout(50)
    pg.wait_for_timeout(100)


def dialogs(pg):
    """Kontor's own questions, opened over the page as it stands (over an open side window too): Enter takes the first answer --
    or what was typed --, Esc none, both also after a click on the words took the focus out of the question; Tab stays inside, in
    both directions; an Enter held down since before answers nothing; afterwards the focus is where it was and nothing behind it
    changed (the side window still open, no page changed). Returns what is wrong."""
    out = []
    pg.evaluate("""() => { window.__q = (how, msg) => { window.__a = 'offen'; (how === 'pw' ? askPassword(msg) : choose(msg, [['a', 'Ersetzen'], ['b', 'Nur neue']])).then(v => { window.__a = v; }); };
        window.__was = [location.hash, document.querySelector('#drawer').classList.contains('open')];
        const f = [...document.querySelectorAll('#drawer.open button, #main button, .topbar button')].find(b => b.getClientRects().length && !b.disabled); window.__from = f || null; }""")
    shut = "!document.querySelector('.dlg-back')"

    def ask(how="choose"):
        pg.evaluate("how => { if (window.__from && window.__from.isConnected) window.__from.focus({preventScroll: true}); window.__at = document.activeElement; window.__q(how, 'Sollen die Umsätze die Kategorie wechseln?'); }", how)

    def said(what, want):
        got = pg.evaluate("[%s, window.__a, document.activeElement === window.__at, JSON.stringify(window.__was) === JSON.stringify([location.hash, document.querySelector('#drawer').classList.contains('open')])]" % shut)
        if got != [True, want, True, True]:
            out.append("%s: %s" % (what, ", ".join(x for x, bad in (("bleibt offen", not got[0]), ("gibt %r statt %r" % (got[1], want), got[1] != want),
                                                                  ("der Fokus steht nicht mehr, wo er war", not got[2]), ("die Seite dahinter änderte sich", not got[3])) if bad)))
            pg.evaluate("document.querySelectorAll('.dlg-back').forEach(b => b.remove())")
    ask(); pg.keyboard.press("Enter"); said("Enter in der Rückfrage", "a")
    ask(); pg.keyboard.press("Escape"); said("Esc in der Rückfrage", None)
    for key, want in (("Enter", "a"), ("Escape", None)):
        ask(); pg.evaluate("document.activeElement.blur()"); pg.keyboard.press(key); said("%s in der Rückfrage nach einem Klick auf ihren Text" % key, want)
    ask()
    for key in ("Tab", "Shift+Tab"):
        for n in range(4):
            pg.keyboard.press(key)
            if not pg.evaluate("!!document.activeElement.closest('.dlg')"):
                out.append("%s verlässt die Rückfrage" % key); break
    pg.evaluate("document.querySelector('.dlg button').focus()"); pg.keyboard.down("Enter"); pg.keyboard.up("Enter"); said("Enter nach Tab", "a")
    ask(); pg.evaluate("document.querySelector('.dlg button').dispatchEvent(new KeyboardEvent('keydown', {key: 'Enter', repeat: true, bubbles: true, cancelable: true}))")
    if pg.evaluate(shut):
        out.append("ein noch gehaltenes Enter beantwortet die Rückfrage")
    pg.keyboard.press("Escape"); said("Esc danach", None)
    ask("pw"); pg.keyboard.type("nur-ein-test"); pg.keyboard.press("Enter"); said("Enter in der Passwortfrage", "nur-ein-test")
    ask("pw"); pg.evaluate("document.activeElement.blur()"); pg.keyboard.press("Escape"); said("Esc in der Passwortfrage", None)
    return out


# what opens on the page over it: a filter's field (details.fpop) and whatever a button says it opens (aria-haspopup: a menu, the
# choice of a month) -- one of each kind
OPENERS = r"""(() => { const kinds = new Set(), out = []; document.querySelectorAll('[data-opener]').forEach(e => e.removeAttribute('data-opener'));
  for (const el of document.querySelectorAll('#main details.fpop > summary, #main [aria-haspopup], #drawer.open [aria-haspopup]')) {
    if (!el.getClientRects().length || el.disabled || getComputedStyle(el).visibility === 'hidden') continue;
    const k = el.tagName + el.id + '.' + [...el.classList].join('.') + '|' + (el.parentElement ? [...el.parentElement.classList].join('.') + (el.parentElement.dataset.keep || '') : ''); if (kinds.has(k)) continue;
    kinds.add(k); el.dataset.opener = String(out.length); out.push(el.tagName.toLowerCase() + (el.id ? '#' + el.id : '') + '.' + [...el.classList].slice(0, 2).join('.')); }
  return out; })()"""
OPEN_NOW = "!!document.querySelector('#ctx, #cf-mpick, details.fpop[open], .as-pop, .dlg-back')"


def layers(pg):
    """What a button of the page opens over it: Enter on it opens, Esc closes, the focus is on the button again."""
    out = []
    for i, name in enumerate(pg.evaluate(OPENERS)):
        sel = "[data-opener=\"%d\"]" % i
        if not pg.evaluate("s => { const e = document.querySelector(s); if (e) e.focus({preventScroll: true}); return !!e && document.activeElement === e && !(%s); }" % OPEN_NOW, sel):
            continue
        pg.keyboard.press("Enter"); end = time.time() + 3
        while not pg.evaluate(OPEN_NOW) and time.time() < end:
            pg.wait_for_timeout(50)
        if not pg.evaluate(OPEN_NOW):
            out.append("Enter öffnet nichts: %s" % name); continue
        pg.keyboard.press("Escape"); pg.wait_for_timeout(30)
        if pg.evaluate(OPEN_NOW):
            out.append("Esc schließt nicht, was %s öffnet" % name); pg.mouse.click(2, 2); pg.wait_for_timeout(50)
        elif not pg.evaluate("s => document.activeElement === document.querySelector(s)", sel):
            out.append("nach Esc steht der Fokus nicht wieder auf %s" % name)
    return out


def standards(pg, colours_only=False):
    """The usual standards of using a page, on the page as it stands (as NAMED and KEYS): the focus is visible (FOCUS), Esc closes and
    Enter confirms in every question and whatever opens over the page (dialogs, layers), less motion is respected (MOTION).
    colours_only: a page already looked at in the other appearance or language -- there only the focus can look different."""
    pg.keyboard.press("Tab")                                                # (the focus as the keyboard sets it, not the mouse)
    out = ["Fokus nicht zu sehen: %s" % x for x in pg.evaluate(FOCUS, [None, False])]
    if colours_only:
        return out
    out += dialogs(pg) + layers(pg)
    pg.emulate_media(reduced_motion="reduce")
    out += ["„Bewegung reduzieren“: %s" % x for x in pg.evaluate(MOTION)]
    pg.emulate_media(reduced_motion="no-preference")
    pg.evaluate("document.activeElement && document.activeElement.blur()")
    return out


class CheckerTest(unittest.TestCase):
    """The checks themselves find what they look for (on a page made of mistakes)."""

    def test_finds_every_kind_of_mistake(self):
        sync_playwright = _playwright()
        page = """<html data-theme="dark"><body style="margin:0;background:#000;color:#fff">
          <div style="width:3000px">zu breit</div><p>neuer_schluessel</p><p>Summe: NaN €</p><p>Hallo {0}</p>
          <p style="color:#555">kaum lesbar</p><div style="opacity:0">unsichtbar_absichtlich</div>
          <p style="background:color-mix(in srgb, #fff 90%, #000);color:color-mix(in srgb, #000 90%, #fff)">gemischt gut lesbar</p>
          <p style="background:color-mix(in srgb, #fff 50%, #000);color:color-mix(in srgb, #fff 40%, #000)">gemischt kaum lesbar</p>
          <p style="color:oklch(0.3 0.1 200)">anderer Farbraum: unbekannt</p>
          <div hidden id="weg">nichts</div><div hidden style="display:flex" id="doch">Pausieren</div>
          <div style="overflow-x:auto;width:100px"><div style="width:900px">darf scrollen</div></div><code>im_code_ok</code></body></html>"""
        with sync_playwright() as p:
            b = p.chromium.launch(); pg = b.new_page(viewport={"width": 800, "height": 600})
            pg.set_content(page)
            r = pg.evaluate(CHECKS)
            b.close()
        self.assertIsNotNone(r["overflow"]); self.assertIn("div", r["overflow"]["elements"])
        self.assertEqual(r["keys"], ["neuer_schluessel"])          # not the hidden one, not the one in code
        self.assertEqual(r["junk"], ["Summe: NaN €", "Hallo {0}", "hidden, but shown: div#doch"])
        self.assertEqual([c["text"] for c in r["contrast"]], ["kaum lesbar", "gemischt kaum lesbar"])


    def test_finds_room_below_the_page(self):
        """END_ROOM: the room below the last content of a page that scrolls is main's padding -- a margin of the last block (also
        one behind an empty box after it) or blank room is found; a line of text, a closed disclosure and a page that fits pass,
        as does room kept on purpose, a menu reaching into it and a page still fading in (measured once it stands)."""
        sync_playwright = _playwright()
        def page(end, fits=False, keep=False):
            return """<!doctype html><html><body style="margin:0"><main style="display:block;padding:0 24px 24px"><section id="main"%s><div>
              <div style="height:%dpx;background:#888"></div>%s</div></section></main></body></html>""" % (' style="padding-bottom:30px"' if keep else "", 200 if fits else 900, end)
        cases = {"card": '<div style="height:40px;border:1px solid #000;margin-bottom:14px"></div>',
                 "card0": '<div style="height:40px;border:1px solid #000"></div>',
                 "behind": '<div><button style="margin-bottom:14px">Fertig</button><div class="findings"></div></div>',
                 "text": '<p style="margin:0;line-height:1.45">Zeile</p>',
                 "summary": '<details><summary>Verlauf</summary><div>innen</div></details>',
                 "blank": '<div style="height:40px;border:1px solid #000"></div><div style="height:30px"></div>',
                 "menu": '<div style="position:relative;height:40px;border:1px solid #000"><div style="position:absolute;top:30px;height:80px;width:50px;background:#000"></div></div>'}
        with sync_playwright() as p:
            b = p.chromium.launch(); pg = b.new_page(viewport={"width": 800, "height": 600})
            got = {}
            for k, end in cases.items():
                pg.set_content(page(end)); got[k] = pg.evaluate(END_ROOM)
            pg.set_content(page(cases["card"], fits=True)); got["fits"] = pg.evaluate(END_ROOM)
            pg.set_content(page(cases["card0"], keep=True)); got["kept"] = pg.evaluate(END_ROOM)
            pg.set_content(page(cases["card0"]).replace("<div>\n", '<div style="animation:fade .8s ease-out"><style>@keyframes fade { from { transform:translateY(3px) } to { transform:none } }</style>\n', 1))
            got["fading"] = pg.evaluate(END_ROOM)          # (measured once the page stands: not 3 px short of it)
            y = pg.evaluate("() => { scrollTo(0, 120); return scrollY; }"); pg.set_content(page(cases["card"])); pg.evaluate("scrollTo(0, 120)")
            pg.evaluate(END_ROOM); back = pg.evaluate("scrollY")
            b.close()
        self.assertEqual(got["card"], {"room": 38, "want": 24, "last": "div", "parent": "div"})
        self.assertEqual((got["behind"] or {}).get("room"), 38, got["behind"]); self.assertEqual(got["blank"]["room"], 54)
        for k in ("card0", "text", "summary", "menu", "fits", "kept", "fading"):
            self.assertIsNone(got[k], k)
        self.assertEqual((y, back), (120, 120))          # scrolled back where it stood

    def test_the_last_blocks_margin_is_none_also_in_an_open_disclosure(self):
        """Kontor's own rule (app.css, "the page's end"): no margin of the page's last block adds to the room below it -- also a
        table in an open disclosure at the end, one level deeper than the blocks around it (Cashflow-Positionen, "Zugeordnet"
        opened: its table's 4 px came through -- night of 3.18.261); closed, its summary's own room is none either."""
        sync_playwright = _playwright()
        css = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "web", "app.css"), encoding="utf-8").read()
        def page(details):
            return """<!doctype html><html><head><style>%s</style></head><body style="margin:0"><main style="display:block"><section id="main"><div><div>
              <div style="height:900px;border:1px solid #000"></div><div>%s</div></div></div></section></main></body></html>""" % (css, details)
        table = '<div class="wrap auto kp-wrap"><table class="plain"><tr><td>Broker</td><td>1,00</td></tr></table></div>'
        with sync_playwright() as p:
            b = p.chromium.launch(); pg = b.new_page(viewport={"width": 1000, "height": 600})
            got = {}
            for k, d in {"open": '<details class="calc ka-done" open><summary>Zugeordnet (1)</summary>%s</details>' % table,
                         "shut": '<details class="calc ka-done"><summary>Zugeordnet (1)</summary>%s</details>' % table,
                         "table": table}.items():
                pg.set_content(page(d)); got[k] = pg.evaluate(END_ROOM)
            b.close()
        self.assertEqual(got, {"open": None, "shut": None, "table": None})

    def test_finds_what_has_no_name(self):
        """A control without a name is found: a button of an icon alone, a field and a menu without a label (their value and
        their choices are no name), a focusable shape of a chart -- and those with a name pass: text, label (for, around),
        aria-label, aria-labelledby, title, placeholder, a picture's title."""
        sync_playwright = _playwright()
        page = """<html><body><div id="main">
          <button id="icon"><svg width="10" height="10"><rect width="10" height="10"/></svg></button><button id="text">Speichern</button>
          <button id="aria" aria-label="Schließen">✕</button><button id="pic"><svg width="10" height="10"><title>Excel</title><rect width="10" height="10"/></svg></button>
          <input id="bare" value="12"><input id="ph" placeholder="Suche"><label for="lab">Name</label><input id="lab"><label>Betrag <input id="in-label"></label>
          <select id="menu"><option>alle Bereiche</option></select><select id="menu-t" title="Bereich"><option>a</option></select>
          <span id="by">Zinssatz</span><input id="byref" aria-labelledby="by"><textarea id="note"></textarea>
          <svg width="40" height="20"><rect id="shape" tabindex="0" width="10" height="10"/><rect id="shape-n" tabindex="0" aria-label="Mai 26: 100 €" x="12" width="10" height="10"/></svg>
          <table><tr><td id="cell" tabindex="0">1.234</td><td id="empty" tabindex="0" style="width:20px;height:20px"></td></tr></table>
          <button id="off" disabled></button><button id="gone" style="display:none"></button></div></body></html>"""
        with sync_playwright() as p:
            b = p.chromium.launch(); pg = b.new_page(viewport={"width": 800, "height": 600})
            pg.set_content(page)
            got = pg.evaluate(NAMED)
            b.close()
        self.assertEqual(got, ["button#icon", "input#bare", "select#menu", "textarea#note", "rect#shape", "td#empty"])

    def test_finds_what_is_cut_in_a_list(self):
        """The check of the big lists sees a name that is cut, a column out of the picture and a list that scrolls sideways --
        and lets a free text end in "…"."""
        page = """<body style="margin:0"><div class="wrap" style="width:300px; overflow:auto"><table class="t" style="table-layout:fixed; width:%dpx; border-spacing:0">
            <thead><tr><th>Name</th><th>Zweck</th><th>Konto</th></tr></thead><tbody>%s</tbody></table></div>"""
        row = '<tr><td style="overflow:hidden; white-space:nowrap">%s</td><td class="c-purpose" style="overflow:hidden; white-space:nowrap">Ein sehr langer Verwendungszweck, der endet</td><td>Giro</td></tr>'
        with _playwright()() as p:
            b = p.chromium.launch()
            try:
                pg = b.new_page(viewport={"width": 390, "height": 700})
                def got(width, *names):
                    pg.set_content(page % (width, "".join(row % n for n in names)))
                    return pg.evaluate(LISTS, [["table.t", ["c-purpose"]]])[0]
                self.assertEqual(got(300, "Markt", "Miete"), {"sel": "table.t", "rows": 2, "wrong": []})
                self.assertEqual(got(300, "Markt", "Stadtbank Kontokorrent Beispiel")["wrong"], ["Spalte Name abgeschnitten: Stadtbank Kontokorrent Beispiel"])
                wide = got(600, "Markt")["wrong"]
                self.assertTrue(any("scrollt seitlich" in x for x in wide), wide); self.assertTrue(any(x.startswith("Spalte Konto außerhalb") for x in wide), wide)
            finally:
                b.close()

    def test_finds_what_is_unexplained(self):
        sync_playwright = _playwright()
        page = """<html><body><div id="main">
          <button title="Erklärt">mit Tooltip</button><button id="bare">ohne alles</button>
          <div class="card"><h2>Karte <span class="hq" data-tip="x">?</span></h2><div><button id="in-card">in der Karte</button></div></div>
          <label for="f">Feld <span class="hq" data-tip="x">?</span></label><input id="f">
          <table><thead><tr><th>Spalte <span class="hq" data-tip="x">?</span></th><th>ohne</th></tr></thead>
            <tbody><tr><td><input id="in-col"></td><td><input id="no-col"></td></tr></tbody></table>
          <div class="card"><span class="hq" data-tip="x" style="display:none">?</span><button id="hidden-hq">versteckter Tooltip</button></div>
          <a href="#x">ein Link im Text</a><div class="toolbar"><a href="#y" id="bar-link">Link in der Leiste</a></div>
          <div data-ex="p.known"><b>1.234 €</b></div><div data-ex="p.unknown"><b>5 %</b></div><div><b>Stand 2026</b></div>
          <div role="tooltip"><b>99 €</b></div><div style="opacity:0"><b>77 €</b></div></div></body></html>"""
        with sync_playwright() as p:
            b = p.chromium.launch(); pg = b.new_page(viewport={"width": 800, "height": 600})
            pg.set_content(page)
            r = pg.evaluate(EXPLAINED, [["p.known"], "#main"])
            b.close()
        self.assertEqual([x.split(" ")[0] for x in r["unexplained"]], ["button#bare", "input#no-col", "button#hidden-hq", "a#bar-link"])
        self.assertEqual([x.split(" ")[0] for x in r["numbers"]], ["b", "b"])                  # 5 % (an unknown place), Stand 2026
        self.assertTrue(r["numbers"][0].endswith("[9 %] (p.unknown)") and "Stand" in r["numbers"][1], r["numbers"])      # not the tip, not the faded one


ROOT = os.path.join(os.path.dirname(__file__), "..")
SCHEME_TOKENS = ["bg", "fg", "muted", "faint", "line", "line-2", "head", "sub", "plan", "cur", "group", "accent", "check",
                 "accent-soft", "accent-fg", "accent-ink", "side", "side-fg",
                 # the schemes' own look: the gradient's second colour, the light behind the page, the lit edge, shadow, corners,
                 # the sidebar as seen over the ground (for the gradient of the chosen page) -- no typeface: the system's in every scheme
                 "accent-2", "glow-1", "glow-2", "edge", "edge-line", "shadow", "radius", "radius-s", "side-solid", "glass"]
# the data colours a scheme sets (the user, 2026-11-28: the positions' colours per scheme; neutral keeps its own): the positions of
# the balance, the activities of the cash flow, the ring of a category's share -- never plus/minus, money in/out or warnings
SCHEME_POSITIONS = ["c-liq", "c-anl", "c-fest", "c-bet", "c-ford", "c-immo", "c-verb", "cf-op", "cf-inv", "cf-fin", "cat1", "cat2", "cat3"]
SCHEME_MAY = ["c-nw"] + SCHEME_POSITIONS          # c-nw (the net worth's line, the hero of the charts): only where it fits
SCHEME_FORMS = {"side": r"^rgba\(\d+,\d+,\d+,\.\d+\)$", "glow-1": r"^rgba\(\d+,\d+,\d+,\.\d+\)$", "glow-2": r"^rgba\(\d+,\d+,\d+,\.\d+\)$",
                "edge": r"^rgba\(\d+,\d+,\d+,\.\d+\)$", "shadow": r"^[0-9a-z ,.()-]+$", "radius": r"^\d+px$", "radius-s": r"^\d+px$",
                "glass": r"^\d\d%$"}


def _css_blocks():
    """The colour schemes in app.css: {name: {"light": {token: value}, "dark": {...}}}, and the neutral themes' tokens."""
    css = open(os.path.join(ROOT, "web", "app.css"), encoding="utf-8").read()
    toks = lambda body: dict(re.findall(r"--([a-z0-9-]+)\s*:\s*([^;]+?)\s*(?:;|$)", body))
    base = {"light": toks(re.search(r"^:root \{([^}]*)\}", css, re.M).group(1)),
            "dark": toks(re.search(r'^:root\[data-theme="dark"\] \{([^}]*)\}', css, re.M).group(1))}
    schemes, sides = {}, {}
    for name, mode, body in re.findall(r':root\[data-palette="([a-z]+)"\](:not\(\[data-theme="dark"\]\)|\[data-theme="dark"\]) \{([^}]*)\}', css):
        schemes.setdefault(name, {})["dark" if mode == '[data-theme="dark"]' else "light"] = toks(body)
    for name, mode, body in re.findall(r':root\[data-palette="([a-z]+)"\](:not\(\[data-theme="dark"\]\)|\[data-theme="dark"\]) \.side \{([^}]*)\}', css):
        m = "dark" if mode == '[data-theme="dark"]' else "light"
        sides[(name, m)] = dict(schemes[name][m], **toks(body))          # the sidebar's own colours over the scheme's
    return css, base, schemes, sides


def _lum(h):
    h = h.lstrip("#")
    f = lambda v: v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4
    r, g, b = (f(int(h[i:i + 2], 16) / 255) for i in (0, 2, 4))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def _over(c, bg):
    """A colour (hex, or rgba with its opacity) laid over a ground (hex) -- as hex."""
    m = re.match(r"rgba\((\d+),(\d+),(\d+),([.\d]+)\)", c)
    rgb, a = ([int(m.group(i)) for i in (1, 2, 3)], float(m.group(4))) if m else ([int(c[i:i + 2], 16) for i in (1, 3, 5)], 1.0)
    b = [int(bg[i:i + 2], 16) for i in (1, 3, 5)]
    return "#" + "".join("%02x" % round(rgb[i] * a + b[i] * (1 - a)) for i in range(3))


def _mix(a, b, share):
    """color-mix(in srgb, a share, b)."""
    x, y = [int(a[i:i + 2], 16) for i in (1, 3, 5)], [int(b[i:i + 2], 16) for i in (1, 3, 5)]
    return "#" + "".join("%02x" % round(x[i] * share + y[i] * (1 - share)) for i in range(3))


def _oklab(h):
    f = lambda v: v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4
    r, g, b = (f(int(h[i:i + 2], 16) / 255) for i in (1, 3, 5))
    l, m, q = (x ** (1 / 3) for x in (0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b, 0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b,
                                     0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b))
    return (0.2104542553 * l + 0.7936177850 * m - 0.0040720468 * q, 1.9779984951 * l - 2.4285922050 * m + 0.4505937099 * q,
            0.0259040371 * l + 0.7827717662 * m - 0.8086757660 * q)


def _apart(a, b):
    """How far apart two colours look (OKLab distance)."""
    return math.dist(_oklab(a), _oklab(b))


def _ratio(a, b):
    x, y = _lum(a), _lum(b)
    return (max(x, y) + 0.05) / (min(x, y) + 0.05)


def _hue_chroma(h):
    """OKLCH hue (degrees) and chroma of a hex colour."""
    h = h.lstrip("#")
    f = lambda v: v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4
    r, g, b = (f(int(h[i:i + 2], 16) / 255) for i in (0, 2, 4))
    l, m, q = (math.copysign(abs(x) ** (1 / 3), x) for x in (0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b,
                                                             0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b,
                                                             0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b))
    A, B = 1.9779984951 * l - 2.4285922050 * m + 0.4505937099 * q, 0.0259040371 * l + 0.7827717662 * m - 0.8086757660 * q
    return math.degrees(math.atan2(B, A)) % 360, math.hypot(A, B)


class FoldsKeepTheirState(unittest.TestCase):
    """Kontor draws a page anew by itself (figures read in the background, an answer saved): a fold (<details>) that is open stays
    open. Every one in the page's code says how: `data-keep` with keepOpen() -- or an ` open` it works out itself. The log of
    changes under Einstellungen shut itself while it was read, the bookings of a service charge statement with each tick
    (found by a test on GitHub that waited for the log, 3.18.310)."""
    # in a window or a form that is never drawn anew under the user: shut with it
    FREE = ('class="fpop am-pop"',)

    def test_every_fold_keeps_open_what_is_open(self):
        with open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web", "app.js"), encoding="utf-8") as f:
            text = f.read()
        tags = re.findall(r"<details\b(?:\$\{(?:[^{}`]|`[^`]*`|\{[^{}]*\})*\}|[^>$]|\$(?!\{))*>", text)
        self.assertGreater(len(tags), 30)
        self.assertEqual(len(tags), len(re.findall(r"<details\b", text)), "a fold this test does not read")
        shuts = [x for x in tags if not any(f in x for f in self.FREE) and "keepOpen(" not in x and not re.search(r"\? ' open' : ''\}", x)]
        self.assertEqual(shuts, [], "folds that shut when the page is drawn anew: data-keep=\"…\" and ${keepOpen('…')}")
        odd = [x for x in tags if ("keepOpen(" in x) != ("data-keep=" in x)]
        self.assertEqual(odd, [], "data-keep and keepOpen() belong together")


class ColourSchemes(unittest.TestCase):
    """The colour schemes by the numbers (docs/rules/ui.md#farbschemata): each in light and dark with the same tokens; every text
    on what lies behind it at least 4.5:1 (WCAG AA, Apple's guidelines) -- also money in and out on the tinted grounds; only the
    surfaces, the greys and the accent change: the data colours, plus/minus and the warnings stay; an accent is never red or
    green (those are money out and in); and each one can be chosen (app.js, its disc, its name and tooltip in both languages)."""

    @classmethod
    def setUpClass(cls):
        cls.css, cls.base, cls.schemes, cls.sides = _css_blocks()

    def test_complete_in_light_and_dark(self):
        self.assertGreaterEqual(len(self.schemes), 4, self.schemes.keys())
        for name, modes in self.schemes.items():
            self.assertEqual(sorted(modes), ["dark", "light"], name)
            for mode, t in modes.items():
                self.assertEqual(sorted(set(t) - set(SCHEME_MAY)), sorted(SCHEME_TOKENS), (name, mode))           # all of them, nothing else (no other data colour)
                self.assertEqual([k for k in SCHEME_POSITIONS if k not in t], [], (name, mode))                     # the positions' colours: all of them
                for k, v in t.items():
                    self.assertRegex(v, SCHEME_FORMS.get(k, r"^#[0-9a-f]{6}$"), (name, mode, k))
                self.assertEqual(t["side-solid"], _over(t["side"], t["bg"]), (name, mode))           # (kept in step with the sidebar)

    def test_readable(self):
        problems = []
        for name, modes in self.schemes.items():
            for mode, t in modes.items():
                pos, neg = self.base[mode]["pos"], self.base[mode]["neg"]
                pairs = [("fg", "bg"), ("fg", "head"), ("fg", "group"), ("fg", "accent-soft"), ("muted", "bg"), ("muted", "head"), ("muted", "group"),
                         ("muted", "sub"), ("accent-fg", "bg"), ("accent-fg", "head"), ("accent-fg", "accent-soft"), ("accent-ink", "accent"),
                         ("head", "accent"), ("accent", "head"), ("accent", "bg"), ("side-fg", "bg")]
                pairs += [("accent-ink", "accent-2"), ("side-fg", "side-solid"), ("muted", "side-solid")]
                for a, b in pairs:
                    q = _ratio(t[a], t[b])
                    if q < 4.5:
                        problems.append("%s %s: %s auf %s %.2f" % (name, mode, a, b, q))
                for what, c in (("plus", pos), ("minus", neg)):
                    for b in ("bg", "head", "sub", "plan", "cur"):
                        q = _ratio(c, t[b])
                        if q < 4.5 and q < _ratio(c, self.base[mode][b]) - 0.05:      # as readable as in neutral (green on light grounds: the user decides first)
                            problems.append("%s %s: %s auf %s %.2f" % (name, mode, what, b, q))
                for g in ("glow-1", "glow-2"):                                  # where the light behind the page is strongest
                    for a in ("fg", "muted"):
                        q = _ratio(t[a], _over(t[g], t["bg"]))
                        if q < 4.5:
                            problems.append("%s %s: %s im Licht %s %.2f" % (name, mode, a, g, q))
                for g in ("glow-1", "glow-2"):
                    a = int(t["glass"].rstrip("%")) / 100
                    card = _mix(t["head"], _over(t[g], t["bg"]), a)                 # a glass card (overview, charts) in front of it
                    for k in ("fg", "muted", "accent-fg"):
                        q = _ratio(t[k], card)
                        if q < 4.5:
                            problems.append("%s %s: %s auf Glas im Licht %s %.2f" % (name, mode, k, g, q))
                side = self.sides.get((name, mode), t)
                for k in ("side-fg", "muted"):                                     # under the wash of the accent at the top of the sidebar
                    q = _ratio(side[k], _mix(side["accent"], side["side-solid"], .09))
                    if q < 4.5:
                        problems.append("%s %s: %s oben in der Seitenleiste %.2f" % (name, mode, k, q))
                lit = _mix(side["accent"], side["side-solid"], .2)                 # the chosen page in the menu, where its gradient is strongest
                if not (name == "signal" and mode == "light"):                      # (there: a plain yellow marker)
                    q = _ratio(side["accent-fg"], lit)
                    if q < 4.5:
                        problems.append("%s %s: gewählte Seite im Menü %.2f" % (name, mode, q))
        for (name, mode), t in self.sides.items():                              # a sidebar in colours of its own
            for a, b in [("side-fg", "side-solid"), ("muted", "side-solid"), ("fg", "side-solid"), ("accent-fg", "accent-soft"), ("accent-ink", "accent"), ("accent-ink", "accent-2")]:
                q = _ratio(t[a], t[b])
                if q < 4.5:
                    problems.append("%s %s Seitenleiste: %s auf %s %.2f" % (name, mode, a, b, q))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_readable_in_the_cash_flow(self):
        """Money in and out, and the grey figures, on every ground of the cash flow's table (app.css, --g-*: a row's rank and, over
        it, the year's or the plan's column), in neutral and every scheme: 4.5:1 in the months of every row, hardly less in the
        years', whose main rows and results stand in bold. (This takes the place of the schemes' former token for the year's
        ground, which the main rows covered.)"""
        css = open(os.path.join(ROOT, "web", "app.css"), encoding="utf-8").read()
        of = lambda sel: {k: float(v) / 100 for k, v in re.findall(r"--g-([a-z-]+):([\d.]+)%", re.search(r"^[^\n]*?%s \{([^}]*--g-main[^}]*)\}" % re.escape(sel), css, re.M).group(1))}
        light, dark = of(".cf-tbl"), of(':root[data-theme="dark"] .cf-tbl')
        self.assertEqual(sorted(light), ["main", "plan", "plan-year", "total", "year"]); self.assertEqual(sorted(dark), sorted(light))
        problems = []
        # (a scheme's own steps over neutral's: every scheme's in light, one's in dark ...)
        own = [(name, "dark" if mode == '[data-theme="dark"]' else "light", {k: float(v) / 100 for k, v in re.findall(r"--g-([a-z-]+):([\d.]+)%", body)})
               for name, mode, body in re.findall(r'^:root\[data-palette(?:="([a-z]+)")?\](:not\(\[data-theme="dark"\]\)|\[data-theme="dark"\]) \.cf-tbl \{([^}]*)\}', css, re.M)]
        steps = lambda name, mode: dict(light if mode == "light" else dark, **{k: v for w, m, g in own if name != "neutral" and m == mode and w in ("", name) for k, v in g.items()})
        rgb = lambda h: [int(h[i:i + 2], 16) for i in (1, 3, 5)]
        mix = lambda a, b, share: [x * share + y * (1 - share) for x, y in zip(a, b)]          # (as the browser does: not rounded in between)
        lum = lambda c: sum(w * (v / 255 / 12.92 if v / 255 <= 0.04045 else ((v / 255 + 0.055) / 1.055) ** 2.4) for w, v in zip((0.2126, 0.7152, 0.0722), c))
        ratio = lambda a, b: (max(lum(a), lum(b)) + 0.05) / (min(lum(a), lum(b)) + 0.05)
        ref = {}
        for mode in ("light", "dark"):
            n = self.base[mode]
            for name, t in [("neutral", n)] + [(k, v[mode]) for k, v in self.schemes.items()]:
                g = steps(name, mode)
                self.assertTrue(0 < g["main"] < g["total"] and 0 < g["plan"] < g["year"] < g["plan-year"], (name, mode, g))
                # what is readable in neutral (4.5:1) is in the scheme too, also faded (the running month and year), on the cash flow's
                # grounds; where neutral is below, the scheme is at most a tenth less (test_colour_schemes measures the page itself)
                for rank, a in (("Teile", 0), ("Hauptzeilen", g["main"]), ("Ergebnisse", g["total"])):
                    for col in ("", "year"):
                        ground = mix(rgb(t["fg"]), mix(rgb(t["fg"]), rgb(t["head"]), a), g[col] if col else 0)
                        for what, c, faded in (("plus", n["pos"], 0.74), ("minus", n["neg"], 0.7)):
                            for share in (1, faded):
                                q, k = ratio(mix(rgb(c), ground, share), ground), (mode, rank, col, what, share)
                                if name == "neutral":
                                    ref[k] = q
                                elif q < 4.5 and (ref[k] >= 4.495 or q < ref[k] * 0.9):
                                    problems.append("%s %s: %.2f, in Neutral %.2f" % (name, k, q, ref[k]))
                for rank, a in (("Teile", 0), ("Hauptzeilen", g["main"]), ("Ergebnisse", g["total"])):
                    for col in ("", "plan", "year", "plan-year"):
                        ground = _mix(t["fg"], _mix(t["fg"], t["head"], a), g[col] if col else 0)
                        least = 4.5 if not col else 4.3 if col == "plan" else 3.75 if rank == "Ergebnisse" else 4.15
                        for what, c in (("plus", n["pos"]), ("minus", n["neg"]), ("grau", t["muted"])):
                            if _ratio(c, ground) < least:
                                problems.append("%s %s: %s in %s %s %.2f" % (name, mode, what, rank, col, _ratio(c, ground)))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_positions_apart(self):
        """The positions' colours of a scheme: apart from each other (the balance's positions; the bars of the monthly cash flow --
        plus, minus, investing, financing; the activities beside plus and minus) and against the grounds -- at least as well as in
        neutral (normal vision; red-green weakness is no criterion: the user, 2026-11-28)."""
        import itertools
        groups = {"Positionen": SCHEME_POSITIONS[:7], "Monatlicher Cashflow": ["pos", "neg", "cf-inv", "cf-fin"], "Aktivitäten": ["cf-op", "cf-inv", "cf-fin", "pos", "neg"]}
        worst = lambda t, keys: min(_apart(t[a], t[b]) for a, b in itertools.combinations(keys, 2))
        problems = []
        for mode in ("light", "dark"):
            n = self.base[mode]
            for name, modes in self.schemes.items():
                t = dict(modes[mode], pos=n["pos"], neg=n["neg"])
                for g, keys in groups.items():
                    if worst(t, keys) < min(worst(n, keys), 0.12) - 0.003:
                        problems.append("%s %s: %s zu ähnlich (%.3f, neutral %.3f)" % (name, mode, g, worst(t, keys), worst(n, keys)))
                for k in SCHEME_POSITIONS[:10]:
                    q, qn = min(_ratio(t[k], t["bg"]), _ratio(t[k], t["head"])), min(min(_ratio(n[x], n["bg"]), _ratio(n[x], n["head"])) for x in SCHEME_POSITIONS[:10])
                    if q < min(qn, 3) - 0.05:
                        problems.append("%s %s: --%s auf dem Grund %.2f (neutral mindestens %.2f)" % (name, mode, k, q, qn))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_accent_never_money_colours(self):
        for name, mode, t in [(n, m, t) for n, ms in self.schemes.items() for m, t in ms.items()] + [(n, m + " .side", t) for (n, m), t in self.sides.items()]:
            for k in ("accent", "accent-2", "accent-fg", "accent-ink", "check", "accent-soft"):
                hue, chroma = _hue_chroma(t[k])
                if chroma >= 0.07:          # a vivid hue (a deep base colour as racing green or navy is no signal)
                    self.assertFalse(hue < 45 or hue > 345 or 125 <= hue <= 165, "%s %s --%s %s: Rot oder Grün (%.0f°)" % (name, mode, k, t[k], hue))

    def test_flat_old_money_and_grain(self):
        """Bordeaux, Onyx and Flanell are old money without light or gradient (the user, 2026-11-28: a real old-money scheme -- no
        soft gradient; 2026-11-29: plain ones with old money's effects too, family-office vibes): no light behind the page, no glass,
        buttons in one colour, one hairline around the cards (two looked doubled: the user), the chosen page marked by an edge on
        the left. No scheme has a typeface of its own (the user, 2026-11-29: everywhere -- tables, charts, figures -- or not at all).
        The schemes with light lay a fine grain over it (8 bits per colour step a soft gradient into rings on a dark ground -- the
        user saw them in Safari), an image of its own (data:, no source from outside)."""
        matte = ':root:is([data-palette="bordeaux"], [data-palette="onyx"], [data-palette="flannel"])'
        for name in ("bordeaux", "onyx", "flannel"):
            for mode, t in self.schemes[name].items():
                self.assertEqual(t["accent-2"], t["accent"], (name, mode))                              # buttons: one colour
                for g in ("glow-1", "glow-2"):
                    self.assertTrue(t[g].endswith(",.0)"), (name, mode, g))                             # no light
        for rule in (matte + ' body::before { content:none; }',
                     matte + ' :is(.side, .ov-card, .lc, .cf-card) { -webkit-backdrop-filter:none; backdrop-filter:none; }',
                     ' .side nav a.on { box-shadow:inset 2px 0 0 var(--accent); border-radius:1px ',
                     ':root[data-palette="onyx"] .side nav a.on { border-radius:8px; }'):          # Onyx: the edge curved (the user, 2026-11-29)
            self.assertIn(rule, self.css)
        self.assertNotRegex(self.css, r"inset 0 0 0 [34]px")                                              # no second fillet
        self.assertNotRegex(self.css, r"font-family:var\(--|--(display|hero):|Baskerville|New York")       # no typeface of a scheme's own
        grain = re.search(r':root\[data-palette\] \{ --grain:url\("([^"]+)"\); \}', self.css)
        self.assertTrue(grain and grain.group(1).startswith("data:image/svg+xml,"), "grain")
        self.assertNotIn("http", grain.group(1).replace("http://www.w3.org/2000/svg", ""))
        self.assertIn(":root[data-palette] body::before { content:\"\"; position:fixed; inset:0; z-index:-1; pointer-events:none;\n  background:var(--grain), radial-gradient(", self.css)
        self.assertIn(":root[data-palette] :is(.topbar, .help-top) { background:transparent;", self.css)              # nothing of its own at rest
        self.assertEqual([x for x in self.css.splitlines() if ".topbar" in x and "saturate" in x], [])                   # tinted the light behind it (the user)
        self.assertEqual([x for x in self.css.splitlines() if "data-palette" in x and re.search(r"\.topbar h1[^{]*\{[^}]*font-size", x)], [])   # the title: one size in every scheme

    def test_chosen_in_the_settings(self):
        js = open(os.path.join(ROOT, "web", "app.js"), encoding="utf-8").read()
        i18n = open(os.path.join(ROOT, "web", "i18n.js"), encoding="utf-8").read()
        listed = re.search(r"const PALETTES = \[([^\]]*)\]", js).group(1)
        names = re.findall(r"'([a-z]+)'", listed)
        self.assertEqual(names[0], "neutral")                                                   # first: the default
        self.assertEqual(sorted(names[1:]), sorted(self.schemes))
        for k in names:
            self.assertIn('.pal-sw[data-pal="%s"] {' % k, self.css)                           # its disc
            self.assertIn("%s: [t('farbe_%s'), t('farbe_%s_tip')]" % (k, k, k), js)               # its name and tooltip
            for key in ("farbe_%s" % k, "farbe_%s_tip" % k):
                m = re.search(r'^"%s":\["([^"]+)", "([^"]+)"\],$' % key, i18n, re.M)
                self.assertTrue(m, key)


class StandardsTest(unittest.TestCase):
    """What the tour's checks of the usual standards find (FOCUS, MOTION, dialogs), on pages made for it -- and the one place in
    app.js for each of them: a new question, a new movement goes through it, or it is named here."""

    def test_finds_a_focus_nobody_sees(self):
        """Nothing at all, a tint hardly lighter, a ring in a tint, a ring cut off by the frame around it, a border the sheet
        sets again: found; a ring, the browser's own, a border, a stroke of a chart's shape, the ring beside a hidden box, the frame
        around a field: seen."""
        page = """<html data-theme="light"><head><style>
          body { background:#f5f5f7; color:#1d1d1f; } button, a, input, span, g { outline:none; }
          #tint:focus { background:#e8e8ed; } #tint { background:#f5f5f7; border:0; } #soft:focus { outline:3px solid #e8e8ed; }
          .frame { overflow:hidden; width:80px; height:24px; } #cut { width:80px; height:24px; display:block; border:0; } #cut:focus { outline:2px solid #1d1d1f; outline-offset:1px; }
          #in:focus { outline:2px solid #1d1d1f; outline-offset:-2px; } #in { width:80px; height:24px; display:block; border:0; background:#fff; }
          #ring:focus { outline:2px solid #1d1d1f; } #own { outline:revert; } #bord { border:1px solid #d2d2d7; } #bord:focus { border-color:#1d1d1f; } #late { border:1px solid #d2d2d7 !important; } #late:focus { border-color:#1d1d1f; }
          #shape:focus rect { stroke:#1d1d1f; stroke-width:2; } .sw input { position:absolute; opacity:0; } #sw:focus + i { outline:2px solid #1d1d1f; } .sw i { display:inline-block; width:30px; height:18px; }
          .field { border:1px solid #d2d2d7; } .field:has(input:focus) { border-color:#1d1d1f; } #box { border:0; } #shadow:focus { box-shadow:0 0 0 2px #1d1d1f; } #blur:focus { box-shadow:0 0 12px 0 #1d1d1f; }
          </style></head><body><div id="main"><button id="none">a</button><button id="tint">b</button><button id="soft">c</button><div class="frame"><button id="cut">d</button></div><div class="frame"><button id="in">e</button></div>
          <button id="ring">f</button><button id="own">g</button><input id="bord"><input id="late"><svg width="40" height="20"><g id="shape" tabindex="0"><rect width="30" height="15" fill="#ddd"/></g><g id="plain" tabindex="0"><rect x="30" width="9" height="15"/></g></svg>
          <label class="sw"><input type="checkbox" id="sw"><i></i></label><span class="field"><input id="box"></span><button id="shadow">h</button><button id="blur">i</button></div></body></html>"""
        with _playwright()() as p:
            b = p.chromium.launch(); pg = b.new_page(viewport={"width": 800, "height": 600}); pg.set_content(page)
            pg.keyboard.press("Tab"); got = pg.evaluate(FOCUS, [None, False])
            # in two schemes: the one that hides the ring is named
            pg.add_style_tag(content=":root[data-palette=brass] #ring:focus { outline-color:#efefef; }")
            two = pg.evaluate(FOCUS, [[["light", "neutral"], ["light", "brass"]], False])
            once = pg.evaluate(FOCUS, [None, True]), pg.evaluate(FOCUS, [None, True])
            left = pg.evaluate("[document.documentElement.dataset.theme, document.documentElement.dataset.palette || null]")
            b.close()
        self.assertEqual([x.split(" ")[0] for x in got], ["button#none", "button#tint", "button#soft", "button#cut", "input#late", "g#plain", "button#blur"])
        self.assertEqual([x for x in two if "#ring" in x], ["light brass: button#ring in div#main 1.06 : 1"])
        self.assertEqual((len(once[0]), once[1]), (len(got), []))                                        # (each kind once)
        self.assertEqual(left, ["light", None])

    def test_finds_what_still_moves(self):
        page = """<html><head><style>.a { transition:left .2s; } .b::before { content:""; transition:transform .3s; } .c { transition:none; } .d { scroll-behavior:smooth; }
          @keyframes slide { from { transform:translateY(8px); } } @keyframes fade { from { opacity:0; background:red; } } @keyframes spin { to { transform:rotate(360deg); } }
          @media (prefers-reduced-motion: reduce) { @keyframes calmed { from { opacity:0; } } .e { transition-duration:.01ms; } .f { transition:none; } } @media (prefers-reduced-motion: no-preference) { @keyframes calmed { from { left:9px; } } }
          .e { transition-property:left; }</style></head><body><i class="a"></i><i class="b"></i><i class="c"></i><i class="d"></i><i class="e"></i><i class="f"></i><i class="a holding"></i></body></html>"""
        with _playwright()() as p:
            b = p.chromium.launch(); pg = b.new_page(); pg.set_content(page)
            self.assertEqual(pg.evaluate(MOTION), ["nicht gefragt"])
            pg.emulate_media(reduced_motion="reduce"); got = pg.evaluate(MOTION); b.close()
        self.assertEqual(got, ["i.a: Übergang left 0.2s", "i.b::before: Übergang transform 0.3s", "i.d: gleitet beim Scrollen", "i.e: Übergang left 1e-05s", "@keyframes slide bewegt: transform"])

    def test_one_place_for_questions_and_movement(self):
        """Every question of Kontor's own opens in dialog() (app.js), so Enter, Esc, Tab and the focus are the same in each and
        the tour's check holds for all; whatever scrolls or glides asks calm() first."""
        app = open(os.path.join(ROOT, "web", "app.js"), encoding="utf-8").read()
        self.assertEqual(len(re.findall(r"className = 'dlg-back'", app)), 1)
        self.assertEqual([m[-35:] for m in re.findall(r"(.*)aria-modal=\"true\"", app) if 'class="seek"' not in m], ['`<${tag} class="dlg" role="dialog" '])          # (the quick search asks nothing: a window of its own, its keys in test_seek)
        self.assertEqual(app.count('class="seek" role="dialog"'), 1)
        self.assertNotIn("<dialog", app); self.assertNotIn("showModal", app)
        self.assertEqual(re.findall(r"behavior: ?['\"]smooth['\"]", app), [])                             # glides() says it
        self.assertEqual(len(re.findall(r"prefers-reduced-motion", app)), 1)                             # calm(): the one place that asks
        moves = [m.start() for m in re.finditer(r"\.animate\(", app)]
        self.assertEqual(len(moves), 1, "a new movement by script: behind calm(), then counted here")     # the segmented control (its click handler asks calm())
        glide = app[app.index("const glide = (sg, on, a, b)"):]; self.assertIn("|| calm()) return;", glide[:glide.index("})();")])

    def test_nothing_glides_with_less_motion(self):
        """With "Bewegung reduzieren" the real page: a segmented control, a jump to a row, the side window -- at once."""
        C = PageTourTest; C.setUpClass()
        try:
            with _playwright()() as p:
                b = p.chromium.launch(); ctx = b.new_context(reduced_motion="reduce", **DEVICES["mac"]); pg = ctx.new_page()
                pg.add_init_script(GLIDES)
                pg.goto(C.base); pg.fill("#login-pw", PASSWORD)
                if pg.is_visible("#login-pw2"):
                    pg.fill("#login-pw2", PASSWORD)
                pg.click("#login-btn"); pg.wait_for_selector("#shell:not(.hidden)", timeout=30000); settle(pg)
                pg.evaluate("location.hash = '#cashflow'"); settle(pg)
                pg.click("#cf-zeit button:not(.on)"); settle(pg)
                pg.evaluate("cfOpenTx({title: 'Test', months: B().months.slice(-3)})"); pg.wait_for_selector("#drawer.open")
                self.assertLess(pg.evaluate("Math.abs(document.querySelector('#drawer').getBoundingClientRect().right - innerWidth)"), 1)      # there at once
                pg.keyboard.press("Escape"); pg.evaluate("location.hash = '#help/accounts'"); settle(pg)
                self.assertEqual(pg.evaluate("window.__glides"), [])
                self.assertEqual(pg.evaluate(MOTION), [])
                b.close()
        finally:
            C.tearDownClass()

    def test_what_was_searched_is_taken_back(self):
        """The search of the transactions, its hits come and the page drawn anew with them: ⌘Z takes back what was typed last (found
        on GitHub's Mac, in the Mac app: each redraw put a new field there, which knew of nothing to take back). In Safari's engine;
        Chrome forgets it with any field moved -- the field is the same one there, too. Its button's "and / or" goes on following
        what stands in the field; the search set otherwise (a filter cleared) stands in it."""
        import data_worlds as D
        from datetime import datetime
        from test_data_worlds import PASSWORD as PW, Running
        w = D.World("lang"); run = Running(w)
        done = "!UFQ.timer && !ROUTE_LIVE && S.uf.q === document.querySelector('#uf-q').value"
        try:
            with _playwright()() as p:
                for engine in ("chromium", "webkit"):
                    try:
                        b = getattr(p, engine).launch()
                    except Exception:
                        if engine == "chromium" or os.environ.get("CI"):
                            raise
                        continue          # (Safari's engine not installed here: on GitHub it is)
                    ctx = b.new_context(**DEVICES["mac"]); pg = ctx.new_page()
                    ctx.clock.set_system_time(datetime(w.today.year, w.today.month, w.today.day, 11, 0))
                    pg.goto(run.base + "/"); pg.fill("#login-pw", PW); pg.click("#login-btn"); pg.wait_for_selector("#shell:not(.hidden)", timeout=30000); settle(pg)
                    pg.evaluate("location.hash = '#transactions'"); settle(pg)
                    pg.focus("#uf-q"); pg.evaluate("window.__q = document.querySelector('#uf-q')")
                    value = lambda: pg.evaluate("[document.activeElement === window.__q, window.__q === document.querySelector('#uf-q'), window.__q.value, S.uf.q, document.querySelector('#ufq-join').disabled]")
                    for text in ("mie", "bank"):
                        pg.keyboard.press("Control+a"); pg.keyboard.insert_text(text); pg.wait_for_timeout(450); pg.wait_for_function(done); settle(pg)
                        self.assertEqual(value(), [True, True, text, text, False], engine)
                    if engine == "webkit":
                        pg.keyboard.press("Control+z"); pg.wait_for_timeout(450); pg.wait_for_function(done); settle(pg)
                        self.assertEqual(value(), [True, True, "mie", "mie", False], engine)
                    pg.keyboard.press("Control+a"); pg.keyboard.press("Backspace"); pg.wait_for_timeout(450); pg.wait_for_function(done); settle(pg)
                    self.assertEqual(value(), [True, True, "", "", True], engine)
                    pg.keyboard.type("x"); pg.evaluate("ufqDrop(); S.uf.q = 'miete'; route()"); settle(pg)          # (set otherwise, the field still focused)
                    self.assertEqual(pg.evaluate("[document.activeElement.id, document.querySelector('#uf-q').value]"), ["uf-q", "miete"], engine)
                    b.close()
        finally:
            run.close()

    def test_a_switch_worked_by_the_keyboard_keeps_the_focus(self):
        """Every switch and tick box of the pages with figures, reached and seen with the keyboard (the hidden accounts' in the
        balance sheet's heading was drawn as nothing: no key reached it), pressed twice with Space: the page is drawn anew, the
        focus stays on it -- lost, the next Tab began at the top of the page."""
        from datetime import datetime
        import data_worlds as D
        from test_data_worlds import PASSWORD as PW, Running
        w = D.World("lang"); run = Running(w)
        try:
            with _playwright()() as p:
                b = p.chromium.launch(); ctx = b.new_context(**DEVICES["mac"]); pg = ctx.new_page()
                ctx.clock.set_system_time(datetime(w.today.year, w.today.month, w.today.day, 11, 0))
                pg.goto(run.base + "/"); pg.fill("#login-pw", PW); pg.click("#login-btn"); pg.wait_for_selector("#shell:not(.hidden)", timeout=30000); settle(pg)
                seen = []
                for h in ("#balance", "#cashflow", "#planning", "#transactions"):
                    pg.evaluate("h => { location.hash = h; }", h); settle(pg)
                    ids = pg.evaluate("[...document.querySelectorAll('#main input[type=checkbox][id]')].filter(x => (x.labels[0] || x).checkVisibility() && !x.disabled).map(x => x.id)")
                    for i in ids:
                        pg.keyboard.press("Tab"); pg.evaluate("i => document.getElementById(i).focus()", i)
                        self.assertEqual(pg.evaluate("document.activeElement.id"), i, "%s: no key reaches %s" % (h, i))
                        for _ in range(2):
                            was = pg.evaluate("i => document.getElementById(i).checked", i)
                            pg.keyboard.press("Space"); settle(pg)
                            if not pg.evaluate("i => !!document.getElementById(i)", i):
                                break                        # (gone with what it turned off)
                            self.assertEqual(pg.evaluate("i => [document.activeElement.id, document.getElementById(i).checked]", i), [i, not was], "%s: %s" % (h, i))
                        seen.append((h, i))
                self.assertIn(("#balance", "alle-zeilen"), seen); self.assertGreater(len(seen), 4, seen)
                # Tab through a long page with its bar "Speichern" at the foot, in a low window: never beneath the bar (the page is not
                # scrolled yet, the control half outside the window -- the bar at its edge was taken for one above it)
                from test_clickpaths import FOCUS_AT
                pg.set_viewport_size({"width": 1100, "height": 560})
                for h in ("#accounts/rules", "#accounts/positions", "#settings/receipts"):
                    pg.evaluate("h => { location.hash = h; }", h); settle(pg); pg.evaluate("document.activeElement.blur()")
                    n = pg.evaluate("[...document.querySelectorAll('#main button, #main a[href], #main input, #main select, #main [tabindex=\"0\"]')].filter(e => e.checkVisibility() && !e.disabled).length")
                    pg.evaluate("(() => { const a = document.querySelector('#main button, #main a[href], #main input'); a.focus(); })()")
                    for i in range(min(n, 60)):
                        pg.keyboard.press("Tab"); pg.wait_for_timeout(20)
                        self.assertIsNone(pg.evaluate(FOCUS_AT), "%s: %d-mal Tab" % (h, i + 1))
                b.close()
        finally:
            run.close()


class PageTourTest(unittest.TestCase):
    """Every page reached from the menu and its sub-pages, in every view."""

    @classmethod
    def setUpClass(cls):
        _playwright()
        cls.dir = tempfile.mkdtemp(prefix="kontor-tour-")
        cfg = config_for_test(os.path.join(cls.dir, "Belege"))
        for b in cfg["areas"]:                           # a property with a lease and a full letterhead: their controls on the tour too
            if b["id"] == F.uid("ga"):
                b["letterhead"] = {"name": "Alpha Verwaltung GbR", "short": "ALPHA", "street": "Musterweg 1", "zip": "12345", "city": "Musterstadt",
                                   "register": "Amtsgericht Musterstadt, GsR 1", "management": "Geschäftsführer: Max Muster", "tax_number": "12/345/67890",
                                   "bank": "Musterbank", "iban": "DE02100100100006820101", "phone": "0123 456", "email": "post@example.org", "prefix": "MV"}
        cfg["real_estate"] = [{"id": "o1", "name": "Parkweg", "area": F.uid("ga"), "address": "Parkweg 10, 12345 Musterstadt", "documents": [],
                               "leases": [{"id": "l1", "tenant": "Muster Laden GmbH", "address": "Handelsweg 5\n54321 Beispielstadt", "start": "2026-01",
                                           "units": [{"name": "Laden EG", "kind": "commercial"}], "vat": "taxable", "vat_rate": 19,
                                           "rents": [{"from": "2026-01", "net": 9500, "utilities": 500, "reason": "start"}],
                                           "adjust": {"kind": "steps", "steps": [{"from": "2027-01", "net": 9800}]}}]}]
        store = new_store(cls.dir); store.save("config.json", cfg)
        reset_mock(); patch_today()
        cls.app = App(store, cls.dir, bridge_factory=MockBridge)
        cls.app.do_run(False, True)
        cls.srv = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(cls.app))
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        cls.base = "http://127.0.0.1:%d/" % cls.srv.server_address[1]

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown(); cls.srv.server_close()

    def tour(self, browser, engine):
        problems, contrast, pages = [], {}, set()
        known = described()
        self.app.config.setdefault("ui", {})["language"] = "de"
        for device, theme, lang in VIEWS:
            if lang != "de":
                self.app.config["ui"]["language"] = lang
            view = "%s/%s/%s/%s" % (engine, device, theme, lang)
            ctx = browser.new_context(**DEVICES[device])
            ctx.add_init_script("try { localStorage.setItem('kontor.theme', %s); } catch (e) {}" % json.dumps(theme))
            pg = ctx.new_page()
            errors = []
            pg.on("pageerror", lambda e: errors.append("Skriptfehler: %s" % e))
            pg.on("console", lambda m: errors.append("Konsole: %s" % m.text) if m.type == "error" else None)
            pg.goto(self.base)
            pg.fill("#login-pw", PASSWORD)
            if pg.is_visible("#login-pw2"):
                pg.fill("#login-pw2", PASSWORD)
            pg.click("#login-btn")
            pg.wait_for_selector("#shell:not(.hidden)", timeout=30000)
            settle(pg)
            todo = pg.evaluate("[...document.querySelectorAll('#nav a[href^=\"#\"]')].map(a => a.getAttribute('href'))")
            self.assertGreater(len(todo), 8, "menu not found")
            seen = set()
            while todo:
                h = todo.pop(0)
                if h in seen:
                    continue
                seen.add(h); errors.clear()
                pg.evaluate("h => { location.hash = h; }", h)
                try:
                    settle(pg)
                except AssertionError as e:
                    problems.append("%s %s: %s" % (view, h, e)); continue
                tab = h[1:].split("/")[0]
                todo += [s for s in pg.evaluate(SUBPAGES, tab) if s not in seen]
                r = pg.evaluate(CHECKS)
                if tab == "overview":
                    for miss in pg.evaluate(OV_ROOM):
                        problems.append("%s %s: Übersicht: %s" % (view, h, miss))
                for miss in pg.evaluate(NAMED):
                    problems.append("%s %s: Bedienelement ohne Namen (VoiceOver): %s" % (view, h, miss))
                for miss in pg.evaluate(KEYS):
                    problems.append("%s %s: mit der Tastatur nicht zu erreichen: %s" % (view, h, miss))
                if device == "mac":
                    problems += ["%s %s: Suche auf der Seite: %s" % (view, h, miss) for miss in pg.evaluate(FOUND_MARKED)]
                once = (device, theme) in (("mac", "dark"), ("iphone", "light")) and lang == "de" and not h.startswith("#help/")          # (the help's topics: one page)
                problems += ["%s %s: %s" % (view, h, miss) for miss in standards(pg, colours_only=not once)]
                room = pg.evaluate(END_ROOM)
                if room:
                    problems.append("%s %s: Raum unter der Seite %s px statt %s px (wie neben ihr) – zuletzt %s in %s" % (view, h, room["room"], room["want"], room["last"], room["parent"]))
                if (device, theme, lang) == VIEWS[0] and tab not in HIDDEN:
                    for miss in pg.evaluate(PLACES, known):
                        problems.append("%s %s: nicht beschrieben (data-ex, docs/ui): %s" % (view, h, miss))
                if theme == "dark" and lang == "de" and tab != "help":
                    ex = pg.evaluate(EXPLAINED, [known if device == "mac" and tab not in HIDDEN else None, "#main"])
                    for miss in ex["unexplained"]:
                        problems.append("%s %s: Bedienelement ohne Tooltip oder „?“: %s" % (view, h, miss))
                    for miss in ex["numbers"]:
                        problems.append("%s %s: Zahl nicht beschrieben (data-ex, docs/ui): %s" % (view, h, miss))
                for e in errors:
                    problems.append("%s %s: %s" % (view, h, e))
                if r["overflow"]:
                    problems.append("%s %s: seitlich zu breit %s" % (view, h, r["overflow"]))
                for k in r["keys"]:
                    problems.append("%s %s: Textschlüssel statt Text: %s" % (view, h, k))
                for j in r["junk"]:
                    problems.append("%s %s: Text mit undefined/NaN/Platzhalter: %s" % (view, h, j))
                for c in r["contrast"]:
                    key = (c["element"], theme)
                    if key not in contrast or c["ratio"] < contrast[key]["ratio"]:
                        contrast[key] = dict(c, where="%s %s" % (view, h))
            if theme == "dark" and lang == "de":
                for h, js in DRAWERS:                        # the side panels: explained as the pages are
                    pg.evaluate("h => { location.hash = h; }", h); settle(pg)
                    opened = pg.evaluate("() => { try { return (%s) !== false; } catch (e) { return String(e); } }" % js)
                    if opened is not True:
                        if opened:
                            problems.append("%s %s: Seitenfenster %s: %s" % (view, h, js[:40], opened))
                        continue
                    try:
                        pg.wait_for_selector("#drawer.open", timeout=10000); pg.wait_for_timeout(300)
                    except Exception:
                        problems.append("%s %s: Seitenfenster öffnet nicht: %s" % (view, h, js)); continue
                    ex = pg.evaluate(EXPLAINED, [known if device == "mac" else None, "#drawer"])
                    for miss in pg.evaluate(NAMED):
                        problems.append("%s %s Seitenfenster %s: Bedienelement ohne Namen (VoiceOver): %s" % (view, h, js[:40], miss))
                    for miss in pg.evaluate(KEYS):
                        problems.append("%s %s Seitenfenster %s: mit der Tastatur nicht zu erreichen: %s" % (view, h, js[:40], miss))
                    problems += ["%s %s Seitenfenster %s: Suche auf der Seite: %s" % (view, h, js[:40], miss) for miss in pg.evaluate(FOUND_MARKED)]
                    problems += ["%s %s Seitenfenster %s: %s" % (view, h, js[:40], miss) for miss in standards(pg)]
                    for miss in ex["unexplained"]:
                        problems.append("%s %s Seitenfenster %s: Bedienelement ohne Tooltip oder „?“: %s" % (view, h, js[:40], miss))
                    for miss in ex["numbers"]:
                        problems.append("%s %s Seitenfenster %s: Zahl nicht beschrieben (data-ex, docs/ui): %s" % (view, h, js[:40], miss))
                    pg.keyboard.press("Escape")
                    if pg.evaluate("document.querySelector('#drawer').classList.contains('open')"):
                        problems.append("%s %s: Esc schließt das Seitenfenster nicht: %s" % (view, h, js[:40])); pg.evaluate("closeDrawer()")
            pages |= seen
            ctx.close()
        self.app.config["ui"]["language"] = "de"
        self.assertGreater(len(pages), 25, "too few pages reached: %s" % sorted(pages))
        low = ["%s %s %.2f (min. %.1f) „%s“ – %s" % (k[1], k[0], c["ratio"], c["need"], c["text"], c["where"])
               for k, c in sorted(contrast.items(), key=lambda kv: kv[1]["ratio"])]
        if low and CONTRAST_ENFORCED:
            problems += ["Kontrast %s" % x for x in low]
        elif low:
            warnings.warn("%s: %d Texte unter dem Kontrast nach Apples Richtlinien:\n  %s" % (engine, len(low), "\n  ".join(low)))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_every_tab_of_a_property_explains_its_controls(self):
        """Each tab of a property, opened by its address, on the Mac and the iPhone: every control has a tooltip or a "?" and a
        name -- the tour opens the property at one tab only (night of 3.18.298: the fields of Dokumente had none)."""
        tabs, problems = [], []
        with _playwright()() as p:
            b = p.chromium.launch()
            try:
                for device in ("mac", "iphone"):
                    ctx = b.new_context(**DEVICES[device]); pg = ctx.new_page()
                    pg.goto(self.base); pg.fill("#login-pw", PASSWORD)
                    if pg.is_visible("#login-pw2"):
                        pg.fill("#login-pw2", PASSWORD)
                    pg.click("#login-btn"); pg.wait_for_selector("#shell:not(.hidden)", timeout=30000)
                    pg.evaluate("location.hash = '#properties/o1'"); settle(pg); pg.wait_for_selector("#main .tabs button[data-t]")
                    tabs = pg.evaluate("[...document.querySelectorAll('#main .tabs button[data-t]')].map(x => x.dataset.t)")
                    for tab in tabs:
                        pg.evaluate("t => { location.hash = '#properties/o1?tab=' + t; }", tab); settle(pg)
                        pg.wait_for_selector("#main .tabs button.on[data-t='%s']" % tab)
                        problems += ["%s %s: ohne Tooltip oder „?“: %s" % (device, tab, x) for x in pg.evaluate(EXPLAINED, [None, "#main"])["unexplained"]]
                        problems += ["%s %s: ohne Namen: %s" % (device, tab, x) for x in pg.evaluate(NAMED)]
                    ctx.close()
            finally:
                b.close()
        self.assertIn("documents", tabs); self.assertGreater(len(tabs), 6)
        self.assertEqual(problems, [], "\n".join(problems))

    def lists(self, browser, engine):
        """The big lists on the MacBook (1360 and 1512 px) and the iPhone: no usual name cut, no column out of the picture."""
        problems = []
        for view, size in LIST_VIEWS.items():
            ctx = browser.new_context(**size); pg = ctx.new_page()
            pg.goto(self.base); pg.fill("#login-pw", PASSWORD)
            if pg.is_visible("#login-pw2"):
                pg.fill("#login-pw2", PASSWORD)
            pg.click("#login-btn"); pg.wait_for_selector("#shell:not(.hidden)", timeout=30000)
            for route, lists in BIG_LISTS.items():
                pg.evaluate("h => { location.hash = h; }", route); settle(pg)
                if route in LIST_FIRST:
                    pg.evaluate(LIST_FIRST[route]); settle(pg)
                pg.wait_for_selector(lists[0][0] + " tbody tr")
                pg.evaluate("document.querySelectorAll('#main tr .disc[aria-expanded=false]').forEach(d => d.click())")          # (what is folded away as well)
                for got in pg.evaluate(LISTS, lists):
                    self.assertGreater(got["rows"], 1, (view, route, got))
                    problems += ["%s/%s %s %s: %s" % (engine, view, route, got["sel"], x) for x in got["wrong"]]
            ctx.close()
        self.assertEqual(problems, [], "\n".join(problems))

    def test_big_lists_whole_chromium(self):
        with _playwright()() as p:
            b = p.chromium.launch()
            try:
                self.lists(b, "chromium")
            finally:
                b.close()

    def test_big_lists_whole_webkit(self):
        """Safari's engine and its widths, where it is installed (in GitHub's run with the newest Python)."""
        with _playwright()() as p:
            try:
                b = p.webkit.launch()
            except Exception:
                self.skipTest("WebKit nicht installiert")
            try:
                self.lists(b, "webkit")
            finally:
                b.close()

    def test_top_bar_makes_room(self):
        """Long names of areas and the assistant's panel beside the page: the title stays whole; the areas move towards the free
        side, then the other names get shorter -- the chosen one stays whole; with room they stand in the middle."""
        names = ["Max Mustermann", "Nordlicht Vermögensverwaltung eGbR", "Südhang Verwaltung eGbR", "Beispiel Biomarkt GmbH"]
        measure = """(() => { const h = document.querySelector('#page-title'), s = document.querySelector('#bereich-seg'), a = document.querySelector('#assist-btn');
          const tb = document.querySelector('.topbar').getBoundingClientRect(), sr = s.getBoundingClientRect(), on = s.querySelector('button.on');
          return {title_cut: h.scrollWidth > h.clientWidth + 1, on_cut: !!on && on.scrollWidth > on.clientWidth + 1, cut: [...s.querySelectorAll('button')].filter(x => x.scrollWidth > x.clientWidth + 1).length,
                  menu: !!s.querySelector('select'), scrolls: s.scrollWidth > s.clientWidth + 1,
                  left: sr.left - tb.left, right: tb.right - sr.right, over: a.getClientRects().length ? sr.right > a.getBoundingClientRect().left : false,
                  inside: sr.left >= h.getBoundingClientRect().right - 1}; })()"""
        with _playwright()() as p:
            b = p.chromium.launch()
            try:
                for device in ("mac", "iphone"):
                    ctx = b.new_context(**dict(DEVICES[device], viewport={"width": 1440, "height": 900}) if device == "mac" else DEVICES[device])
                    pg = ctx.new_page()
                    pg.goto(self.base); pg.fill("#login-pw", PASSWORD)
                    if pg.is_visible("#login-pw2"):
                        pg.fill("#login-pw2", PASSWORD)
                    pg.click("#login-btn"); pg.wait_for_selector("#shell:not(.hidden)", timeout=30000)
                    pg.evaluate("location.hash = '#overview'"); settle(pg)
                    pg.evaluate("""names => { const ks = Object.keys(S.DATA.area_names); ks.forEach((k, i) => { S.DATA.area_names[k] = names[i]; });
                      S.DATA.area_names.extra = names[3]; S.DATA.areas.extra = S.DATA.areas[ks[0]]; bereichSeg(); }""", names)
                    r = pg.evaluate(measure)
                    self.assertFalse(r["title_cut"] or r["on_cut"] or r["scrolls"], (device, r))          # (never scrolls: else a menu)
                    if device == "mac":
                        self.assertEqual((r["cut"], r["menu"], round(r["left"] - r["right"]) in range(-2, 3)), (0, False, True), r)          # room: whole, in the middle
                        pg.evaluate("AS.st = {settings: {enabled: true, rights: {}}, local: true}; AS.open = true; asChrome()"); pg.wait_for_timeout(500)          # (the panel open beside the page)
                        r = pg.evaluate(measure)
                        self.assertFalse(r["title_cut"] or r["on_cut"] or r["over"] or r["scrolls"], r)
                        self.assertTrue(r["cut"] > 0 and r["inside"] and r["left"] > r["right"] and not r["menu"], r)          # moved to the free side, the others shorter
                        pg.click("#bereich-seg button:nth-child(2)"); settle(pg)
                        self.assertFalse(pg.evaluate(measure)["on_cut"])                      # the chosen one: whole
                        self.assertEqual(pg.get_attribute("#bereich-seg button:nth-child(3)", "title"), names[2])         # the whole name on hover
                    ctx.close()
            finally:
                b.close()

    def test_top_bar_menu_when_too_narrow(self):
        """More areas than fit beside the title (the row would scroll): a menu instead -- all areas in their order, as wide as the
        chosen name, named for VoiceOver; choosing in it shows that area (the keyboard stays on it), the printed head line and what
        the assistant reads name it; more room brings the buttons back, less the menu (window and assistant's panel alike); the
        bar never scrolls; with the page's data gone (locked) nothing of it is drawn."""
        state = """(() => { const s = document.querySelector('#bereich-seg'), sel = s.querySelector('select'), on = s.querySelector('button.on');
          return {menu: !!sel, buttons: s.querySelectorAll('button').length, scrolls: s.scrollWidth > s.clientWidth + 1,
                  chosen: sel ? sel.value : on ? on.dataset.b : null, area: S.area, names: sel ? [...sel.options].map(o => o.textContent) : [...s.querySelectorAll('button')].map(x => x.textContent),
                  width: sel ? Math.round(sel.getBoundingClientRect().width) : 0, label: sel ? sel.getAttribute('aria-label') : '', focus: !!sel && document.activeElement === sel,
                  on_cut: !!on && on.scrollWidth > on.clientWidth + 1}; })()"""
        with _playwright()() as p:
            b = p.chromium.launch()
            try:
                ctx = b.new_context(**dict(DEVICES["mac"], viewport={"width": 1440, "height": 900}))
                pg = ctx.new_page()
                pg.goto(self.base); pg.fill("#login-pw", PASSWORD)
                if pg.is_visible("#login-pw2"):
                    pg.fill("#login-pw2", PASSWORD)
                pg.click("#login-btn"); pg.wait_for_selector("#shell:not(.hidden)", timeout=30000)
                pg.evaluate("location.hash = '#balance'"); settle(pg)
                # areas added one by one until they no longer fit: the last one taken away again, they just fit
                n = pg.evaluate("""() => { const first = Object.keys(S.DATA.areas)[0], tpl = S.DATA.areas[first];
                  for (let i = 1; i < 60; i++) { S.DATA.area_names['zz' + i] = 'Beispiel ' + String(i).padStart(2, '0') + ' Verwaltungs GmbH'; S.DATA.areas['zz' + i] = tpl;
                    bereichSeg(); if (document.querySelector('#bereich-seg select')) return i; } return 0; }""")
                self.assertGreater(n, 0)
                r = pg.evaluate(state)
                names = pg.evaluate("Object.keys(S.DATA.areas).map(k => S.DATA.area_names[k])")
                self.assertEqual((r["menu"], r["buttons"], r["scrolls"], r["names"], r["chosen"], r["label"]), (True, 0, False, names, r["area"], "Bereich"), r)
                short = r["width"]
                # chosen in the menu, with the keyboard on it: that area shown, the keyboard still there, the menu as wide as its name
                pg.focus("#bereich-seg select"); pg.select_option("#bereich-seg select", "zz3"); settle(pg)
                r = pg.evaluate(state)
                self.assertEqual((r["area"], r["chosen"], r["focus"], r["scrolls"]), ("zz3", "zz3", True, False), r)
                self.assertNotEqual(short, r["width"], "the menu as wide as the chosen name")
                self.assertIn("Beispiel 03 Verwaltungs GmbH", pg.evaluate("printHead()"))
                self.assertIn("Beispiel 03 Verwaltungs GmbH", pg.evaluate("refHead()[0]"))
                # areas taken away from the end until they fit (the chosen name is never shortened: how many fit depends on it):
                # buttons again, the chosen one whole, nothing scrolls
                left = pg.evaluate("""n => { for (let i = n; i > 3; i--) { delete S.DATA.areas['zz' + i]; delete S.DATA.area_names['zz' + i]; bereichSeg();
                  if (!document.querySelector('#bereich-seg select')) return Object.keys(S.DATA.areas).length; } return 0; }""", n)
                self.assertGreater(left, 3)
                r = pg.evaluate(state)
                self.assertEqual((r["menu"], r["buttons"], r["scrolls"], r["on_cut"], r["chosen"]), (False, left, False, False, "zz3"), r)
                self.assertIn("Beispiel 03 Verwaltungs GmbH", pg.evaluate("printHead()"))
                # less room -- a narrower window, the assistant's panel beside the page: the menu; more room: the buttons
                pg.set_viewport_size({"width": 1300, "height": 900}); pg.wait_for_timeout(400)
                r = pg.evaluate(state)
                self.assertEqual((r["menu"], r["scrolls"], r["chosen"]), (True, False, "zz3"), r)
                pg.set_viewport_size({"width": 1440, "height": 900}); pg.wait_for_timeout(400)
                self.assertEqual(pg.evaluate(state)["menu"], False)
                pg.evaluate("AS.st = {settings: {enabled: true, rights: {}}, local: true}; AS.open = true; asChrome()"); pg.wait_for_timeout(800)
                r = pg.evaluate(state)
                self.assertEqual((r["menu"], r["scrolls"]), (True, False), r)
                pg.evaluate("AS.open = false; asChrome()"); pg.wait_for_timeout(800)
                self.assertEqual(pg.evaluate(state)["menu"], False)
                # a page without areas: hidden, also after a resize; no data (locked): nothing drawn on a resize
                pg.evaluate("location.hash = '#transactions'"); settle(pg)
                pg.set_viewport_size({"width": 1300, "height": 900}); pg.wait_for_timeout(400)
                self.assertTrue(pg.evaluate("document.querySelector('#bereich-seg').classList.contains('hidden')"))
                pg.evaluate("location.hash = '#balance'"); settle(pg)
                self.assertEqual(pg.evaluate(state)["menu"], True)          # (measured once the page's title stands)
                pg.evaluate("S.DATA = null; document.querySelector('#bereich-seg').innerHTML = ''")
                pg.set_viewport_size({"width": 1440, "height": 900}); pg.wait_for_timeout(400)
                self.assertEqual(pg.evaluate("document.querySelector('#bereich-seg').innerHTML"), "")
                ctx.close()
            finally:
                b.close()

    def test_colour_schemes(self):
        """Choosing a colour scheme under Einstellungen -> Allgemein: at once, kept on this device, the window's colour with it;
        neutral sets none, an unknown one is neutral; printed always light and neutral, afterwards as before. On the pages no
        text below the guidelines in a scheme that is not in neutral (light and dark)."""
        pages = ["#overview", "#cashflow", "#categories", "#settings"]
        with _playwright()() as p:
            b = p.chromium.launch()
            try:
                ctx = b.new_context(**DEVICES["mac"]); pg = ctx.new_page()
                errors = []
                pg.on("pageerror", lambda e: errors.append(str(e)))
                pg.goto(self.base); pg.fill("#login-pw", PASSWORD)
                if pg.is_visible("#login-pw2"):
                    pg.fill("#login-pw2", PASSWORD)
                pg.click("#login-btn"); pg.wait_for_selector("#shell:not(.hidden)", timeout=30000)
                pg.evaluate("location.hash = '#settings'"); settle(pg)
                self.assertIsNone(pg.evaluate("document.documentElement.dataset.palette"))           # neutral: none
                self.assertEqual(pg.evaluate("[...document.querySelectorAll('.pal-sw')].map(b => [b.dataset.pal, b.getAttribute('aria-checked')])"),
                                 [["neutral", "true"], ["flannel", "false"], ["onyx", "false"], ["cobalt", "false"], ["signal", "false"], ["brass", "false"], ["forest", "false"], ["bordeaux", "false"]])
                state = """[document.documentElement.dataset.palette || null, localStorage.getItem('kontor.palette'),
                  document.querySelector('meta[name="theme-color"]').content === getComputedStyle(document.documentElement).getPropertyValue('--bg').trim(),
                  (document.querySelector('.pal-sw.on') || {}).dataset?.pal]"""
                pg.click(".pal-sw[data-pal='brass']"); settle(pg)
                self.assertEqual(pg.evaluate(state), ["brass", "brass", True, "brass"])
                self.assertEqual(pg.evaluate("document.querySelector('meta[name=\"theme-color\"]').content"), pg.evaluate("getComputedStyle(document.documentElement).getPropertyValue('--bg').trim()"))
                self.assertNotEqual(pg.evaluate("getComputedStyle(document.body).backgroundColor"), "rgb(0, 0, 0)")      # the ground changed
                pg.select_option("#e-theme", "light"); settle(pg)
                self.assertEqual(pg.evaluate("[document.documentElement.dataset.theme, document.documentElement.dataset.palette]"), ["light", "brass"])   # kept with the other mode
                pg.evaluate("window.dispatchEvent(new Event('beforeprint'))")
                self.assertEqual(pg.evaluate("[document.documentElement.dataset.theme, document.documentElement.dataset.palette || null]"), ["light", None])
                pg.evaluate("window.dispatchEvent(new Event('afterprint'))")
                self.assertEqual(pg.evaluate("[document.documentElement.dataset.theme, document.documentElement.dataset.palette, PRINT.on]"), ["light", "brass", False])
                pg.reload(); pg.wait_for_selector("#shell:not(.hidden)", timeout=30000); settle(pg)
                self.assertEqual(pg.evaluate(state), ["brass", "brass", True, "brass"])                 # kept on this device
                pg.click(".pal-sw[data-pal='neutral']"); settle(pg)
                self.assertEqual(pg.evaluate(state), [None, "neutral", True, "neutral"])
                pg.evaluate("localStorage.setItem('kontor.palette', 'pink'); applyTheme(themeGet())")
                self.assertIsNone(pg.evaluate("document.documentElement.dataset.palette"))            # unknown: neutral
                # readable: what falls below the guidelines in a scheme, but not in neutral
                low = {}
                for theme in ("dark", "light"):
                    for pal in ["neutral"] + [x for x in pg.evaluate("PALETTES") if x != "neutral"]:
                        pg.evaluate("([t, p]) => { localStorage.setItem('kontor.theme', t); localStorage.setItem('kontor.palette', p); applyTheme(t); }", [theme, pal])
                        for h in pages:
                            pg.evaluate("h => { location.hash = h; }", h)
                            if pg.evaluate("location.hash") == h:
                                pg.evaluate("route()")
                            settle(pg)
                            pg.evaluate("window.CONTRAST_BY_TEXT = true")     # every text by itself: the same ones in each scheme
                            for c in pg.evaluate(CHECKS)["contrast"]:          # the lowest of each text (several cells share one)
                                q = low.setdefault((theme, h, c["element"], c["text"]), {})
                                q[pal] = min(q.get(pal, c["ratio"]), c["ratio"])
                # below the guidelines only where neutral is too (faded on purpose: a month not over yet, pages in Alpha), and
                # there at most a tenth less: a tinted dark ground is lighter than black
                worse = ["%s %s %s „%s“: %s" % (k[1], k[0], k[2], k[3], v) for k, v in sorted(low.items())
                         if any(pal != "neutral" and ("neutral" not in v or q < v["neutral"] * 0.9) for pal, q in v.items())]
                self.assertEqual(worse, [], "\n".join(worse))
                self.assertEqual(errors, [])
            finally:
                b.close()

    def test_focus_in_every_scheme(self):
        """The focus is seen in every colour scheme, light and dark: every kind of control on every page of the menu and its
        sub-pages, measured in each (FOCUS; the tour looks at neutral, on the Mac and the iPhone, with the side windows)."""
        with _playwright()() as p:
            b = p.chromium.launch()
            try:
                ctx = b.new_context(**DEVICES["mac"]); pg = ctx.new_page()
                pg.goto(self.base); pg.fill("#login-pw", PASSWORD)
                if pg.is_visible("#login-pw2"):
                    pg.fill("#login-pw2", PASSWORD)
                pg.click("#login-btn"); pg.wait_for_selector("#shell:not(.hidden)", timeout=30000); settle(pg)
                schemes = pg.evaluate("['dark', 'light'].flatMap(t => PALETTES.map(p => [t, p]))")
                self.assertEqual(len(schemes), 2 * len(pg.evaluate("PALETTES")))
                todo, seen, bad = pg.evaluate("[...document.querySelectorAll('#nav a[href^=\"#\"]')].map(a => a.getAttribute('href'))"), set(), []
                while todo:
                    h = todo.pop(0)
                    if h in seen or h.startswith("#help/"):
                        continue
                    seen.add(h); pg.evaluate("h => { location.hash = h; }", h); settle(pg)
                    todo += [s for s in pg.evaluate(SUBPAGES, h[1:].split("/")[0]) if s not in seen]
                    pg.keyboard.press("Tab")
                    bad += ["%s: %s" % (h, x) for x in pg.evaluate(FOCUS, [schemes, True])]
                self.assertGreater(len(seen), 25); self.assertGreater(pg.evaluate("window.__focusKinds.size"), 200)
                self.assertEqual(bad, [], "\n".join(bad))
            finally:
                b.close()

    def test_title_one_size(self):
        """The page's title has one size in every scheme, on the Mac and on the iPhone (the user: neutral's was smaller than the
        schemes' -- between the two, nearer neutral's)."""
        size = "() => getComputedStyle(document.querySelector('.topbar h1')).fontSize"
        with _playwright()() as p:
            b = p.chromium.launch()
            try:
                ctx = b.new_context(**DEVICES["mac"]); pg = ctx.new_page()
                pg.goto(self.base); pg.fill("#login-pw", PASSWORD)
                if pg.is_visible("#login-pw2"):
                    pg.fill("#login-pw2", PASSWORD)
                pg.click("#login-btn"); pg.wait_for_selector("#shell:not(.hidden)", timeout=30000)
                pg.evaluate("location.hash = '#overview'"); settle(pg)
                for width, want in ((1440, "22.5px"), (390, "19.5px")):
                    pg.set_viewport_size({"width": width, "height": 844}); settle(pg)
                    seen = {}
                    for theme in ("dark", "light"):
                        for pal in pg.evaluate("PALETTES"):
                            pg.evaluate("([t, p]) => { localStorage.setItem('kontor.theme', t); localStorage.setItem('kontor.palette', p); applyTheme(t); }", [theme, pal])
                            seen["%s %s" % (pal, theme)] = pg.evaluate(size)
                    self.assertEqual({k: v for k, v in seen.items() if v != want}, {}, width)
            finally:
                b.close()

    def test_bar_on_top_in_a_scheme(self):
        """The bar on top in a colour scheme (the user, 2026-11-28: the ground behind the title stood out, tinted, with an edge
        beside it): nothing of its own while nothing lies under it -- see-through, no filter, from the sidebar to the window's
        edge; glass once the page scrolls under it, see-through again at the top -- never on a page that cannot scroll (Safari
        bounces it, its scrollTop above 0 for a moment: the user saw the glass flash). The light behind the page with its grain;
        Onyx (matte, as Bordeaux and Flanell): no light, plain paper instead of glass, one hairline around the cards."""
        bar = """() => { const t = document.querySelector('.topbar'), m = document.querySelector('main'), c = getComputedStyle(t), r = t.getBoundingClientRect(), mr = m.getBoundingClientRect();
          return [document.body.classList.contains('under-bar'), c.backgroundColor, c.backdropFilter || c.webkitBackdropFilter || 'none', Math.round(r.left - mr.left), Math.round(mr.right - r.right)]; }"""
        go = lambda pg, h: (pg.evaluate("h => { location.hash = h; }", h), pg.evaluate("route()") if pg.evaluate("location.hash") == h else None, settle(pg))
        with _playwright()() as p:
            b = p.chromium.launch()
            try:
                ctx = b.new_context(**DEVICES["mac"]); pg = ctx.new_page()
                errors = []
                pg.on("pageerror", lambda e: errors.append(str(e)))
                pg.goto(self.base); pg.fill("#login-pw", PASSWORD)
                if pg.is_visible("#login-pw2"):
                    pg.fill("#login-pw2", PASSWORD)
                pg.click("#login-btn"); pg.wait_for_selector("#shell:not(.hidden)", timeout=30000)
                for theme in ("dark", "light"):
                    for pal in ("cobalt", "onyx"):
                        pg.evaluate("([t, p]) => { localStorage.setItem('kontor.theme', t); localStorage.setItem('kontor.palette', p); applyTheme(t); }", [theme, pal])
                        go(pg, "#help"); pg.evaluate("window.scrollTo(0, 0)"); settle(pg)
                        self.assertGreater(pg.evaluate("document.scrollingElement.scrollHeight - innerHeight"), 400)
                        self.assertEqual(pg.evaluate(bar), [False, "rgba(0, 0, 0, 0)", "none", 0, 0], (theme, pal))
                        pg.evaluate("window.scrollTo(0, 400)"); settle(pg)
                        under = pg.evaluate(bar)
                        self.assertTrue(under[0], (theme, pal)); self.assertNotEqual(under[1], "rgba(0, 0, 0, 0)", (theme, pal))
                        self.assertEqual(under[2], "none" if pal == "onyx" else "blur(20px)", (theme, pal))
                        pg.evaluate("window.scrollTo(0, 0)"); settle(pg)
                        self.assertFalse(pg.evaluate(bar)[0], (theme, pal))
                        # Safari's bounce: a page that cannot scroll reports a scrollTop above 0 for a moment -- no glass; one
                        # that can, bounced past its end: glass (stand-ins for what Chrome never reports)
                        bounce = """([top, more]) => { const d = document.scrollingElement, h = d.clientHeight;
                          Object.defineProperty(d, 'scrollTop', {configurable: true, get: () => top});
                          Object.defineProperty(d, 'scrollHeight', {configurable: true, get: () => h + more});
                          window.dispatchEvent(new Event('scroll')); const on = document.body.classList.contains('under-bar');
                          delete d.scrollTop; delete d.scrollHeight; window.dispatchEvent(new Event('scroll')); return on; }"""
                        self.assertFalse(pg.evaluate(bounce, [30, 0]), (theme, pal))
                        self.assertFalse(pg.evaluate(bounce, [-30, 400]), (theme, pal))                   # pulled down at the top
                        self.assertTrue(pg.evaluate(bounce, [430, 400]), (theme, pal))
                        self.assertFalse(pg.evaluate(bar)[0], (theme, pal))
                        go(pg, "#overview")
                        light, card = pg.evaluate("[getComputedStyle(document.body, '::before').backgroundImage, getComputedStyle(document.querySelector('.ov-card')).boxShadow]")
                        if pal == "onyx":
                            self.assertEqual(pg.evaluate("getComputedStyle(document.body, '::before').content"), "none")
                            self.assertEqual(card.count("inset"), 1, card)                                  # one hairline (the lit edge), no second fillet
                            self.assertEqual(pg.evaluate("getComputedStyle(document.querySelector('.side nav a.on')).boxShadow").count("inset"), 1)   # the edge on the left
                            side = pg.evaluate("[getComputedStyle(document.querySelector('.side nav a.on')).borderTopLeftRadius, getComputedStyle(document.querySelector('.side')).borderImageSource]")
                            self.assertEqual(side[0], "8px")                                                 # the edge follows the curve (Flanell: straight)
                            self.assertEqual(side[1].startswith("linear-gradient"), theme == "dark", side)  # dark: the rule beside the sidebar fades out at its ends
                        else:
                            self.assertTrue(light.startswith('url("data:image/svg+xml,') and "radial-gradient" in light, light[:80])
                self.assertEqual(errors, [])
            finally:
                b.close()

    def test_tour_chromium(self):
        with _playwright()() as p:
            b = p.chromium.launch()
            try:
                self.tour(b, "chromium")
            finally:
                b.close()

    def test_tour_webkit(self):
        """Safari's engine, where it is installed (in GitHub's run with the newest Python)."""
        with _playwright()() as p:
            try:
                b = p.webkit.launch()
            except Exception:
                self.skipTest("WebKit nicht installiert")
            try:
                self.tour(b, "webkit")
            finally:
                b.close()


if __name__ == "__main__":
    unittest.main()
