"""Random click paths (user 2026-11-24, ROADMAP "Testwelt ausbauen"): what the user checks by hand, walked at random -- pages,
dialogs, side windows and references (a right click on a figure, "Im Chat fragen", back to it by a click on the reference) in a
changing order, light and dark, MacBook and iPhone, Chromium and WebKit (Safari's engine, where it is installed), German and
now and then English, on changing worlds: the tests' made-up world, the demo, a random world of test_worlds (one to three
private areas, up to four companies, ten days to four years ending between 2023 and 2027, the browser's clock on its day) and
an empty Kontor (MoneyMoney without any account).

After every step: no script error, the page never scrolls sideways, nothing lies on a control or a text (but what opens above
the page on purpose: the side window, a menu, a dialog, the bar at the top, a column that stays), no text cut off (unless an
ellipsis says so) and no words beyond their button, what opens above the page lies inside the window, and every button and link
shows the hand. Now and then on the Mac inside Kontor's own Mac app (a stand-in for it: the strip at the top of its window moves
the window): every control there stays a click, and wherever a click moves the window the pointer is the arrow. Keys: Esc closes what
is open (side window, menu, dialog, the menu of a right click), Enter takes the focused choice (a dialog, the menu of a right
click, a focused card or field), ⌘S saves the booking rules (and saves nothing while nothing changed). States stay when a page
or a side window is opened again: the same view of the same data shows what was opened, chosen and scrolled before.

A failure names its case, its view and every step: KONTOR_FUZZ_SEED=<number> walks it again
(python3 -m pytest -q tests/test_clickpaths.py). By hand 3 fixed cases (KONTOR_CLICK_SEEDS); on GitHub only at night, as many as fit
(nightly.yml); a case a night found goes into FOUND_CLICKS once fixed. All names and amounts are made up."""
import datetime
import json
import os
import random
import re
import shutil
import sys
import tempfile
import threading
import time
import traceback
import unittest
from http.server import ThreadingHTTPServer

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))
__import__("program")  # the program's parts on the path (src/<area>/), also when run alone
import fixtures as F            # noqa: E402
import test_e2e as T            # noqa: E402
import test_tour as TT          # noqa: E402
import test_worlds as TW        # noqa: E402
import core                     # noqa: E402
import service                  # noqa: E402
from service import App, make_handler    # noqa: E402
from fixtures import new_store  # noqa: E402

PASSWORD = TT.PASSWORD
FOUND_CLICKS = [24, 25, 29, 132684508, 520936342, 879068245, 447175332]     # cases a night found -- once fixed, their number goes here (each push walks them again); 3.17.71 (a night
                                # run by hand): the overview's figures wider than their cards beside the assistant, the balance's first
                                # head on the iPhone wider than its column, a net worth of one figure throughout drawn as NaN
                                # 3.17.80 (a night): the side window closed beside it stayed shut when its figure was pressed again
                                # at once (click, Enter); links and cells in a folded <details> taken for visible (covered)
                                # 3.17.84 (that night's other cases; the rest of them: FoundAtNightTest): the balance sheet on the iPhone
                                # opened again stood 28 px from where it was left
FOUND_CLICKS += [220413250]
FOUND_CLICKS += [823391447, 390228516, 777941550, 990740303, 363416167, 843979443]     # a night of 3.18.441: the Mac app's strip kept a button's old place once the bar grew wider; the others the walk's own
# (two lists held to one line, a place left beside the side window, a letter deleted and typed again taken back first, "ü" in a selector)
FOUND_CLICKS += [882424172, 557437501]     # 3.17.95 (a night, iPhone, WebKit): the heat map's last month name in the average's heading; a cell
                                            # scrolled beyond its table's edge taken for free (the tap scrolled it under the names)
FOUND_CLICKS += [874536567]     # 3.17.96 (by hand, iPhone, WebKit): a point half a pixel inside a hairline band of the flow chart, tapped on
                                # the band beside it (WebKit taps on whole pixels)
FOUND_CLICKS += [552234862]     # 3.17.96 (by hand, iPhone, WebKit, under load -- not again alone): "ResizeObserver loop completed with
                                # undelivered notifications" on a page change -- the title bar's height was set inside its observer
FOUND_CLICKS += [594715502, 740557602, 843199979]     # 3.17.105 (a night, WebKit; under load only): the same on a page change from the
                                # balance or the cash flow -- the new page drawn inside an observer's callback (WebKit runs a finished
                                # request's answer there) took away what the old page's charts observed (PageSwapObserversTest)
FOUND_CLICKS += [258267497, 693681922, 219021313, 424767687]     # the night of 3.18.443: a field half under the sidebar's place moved the page, not the table (test_focus_stays_in_sight);
# a short name in capitals wider than six longer ones, cut by 2 px; an end typed before the start of a file's period: refused, and said why; an answer over before Verläufe came
FOUND_CLICKS += [201832749, 391975244, 745662284, 795166845]     # the night of 3.18.453: the assistant's panel over the next page once its own page was left (iPhone);
#                                                   the last row of the list out of sight as ↓ stayed on it; a month's field under the title bar (⇧Tab, Chrome)
FOUND_CLICKS += [226847061]     # the night of 3.19.1: a tab opened by its name in the quick search, held against the tab the property was left on
FOUND_CLICKS += [54642123]      # 3.18.310 (a night, iPhone, WebKit; not again in twenty walks, some under load): back on the overview, it stood
                                # at the top instead of where it was left -- the cause not found, so every night walks it again
                                # (found since: the walk's own -- the place Safari scrolled to on a step forward taken for the one of the page left, PLACES)
FOUND_CLICKS += [2, 642074976, 555689388]     # 3.18.429 (by hand): the walk read amounts without the minus the page writes since 3.18.409 and knew
                                # no demo questions (3.18.421); an area without a row to rule; under load: a button to hold drawn
                                # anew as it was held -- nothing happened, and nothing said so
FOUND_CLICKS += [634088305, 802455792, 109535701, 651842922, 484710834, 935984628, 273101563, 750672975]     # (by hand, before 3.18.434) a section of the help read, the page drawn anew in
                                # the background: back at the section's beginning; another part of the property in view opened by the
                                # quick search in a browser: a step back did nothing; the walk's own: a heading's stretch before the year;
                                # "Bericht" with no month closed yet asked for an area where none can be chosen; a preview of the booking rules
                                # come the moment before the page was drawn anew: 41 px off; the walk's own: read while the page before it stood;
                                # a pop-up button left with Tab stayed open over the button the focus was on
FOUND_CLICKS += [697408897]     # (by hand, WebKit, iPhone) pointing at a band of the cash flow's total: the tap got lost, the band moved in the picture
FOUND_CLICKS += [501439335, 747421523, 774257627, 806714115, 13562393]     # (by hand, before 3.18.432) with less motion the second tap of a double
                                # tap on "Zuordnen" took the transaction left out; a tap on a disabled button while pointing said
                                # nothing; the help's words taken out, its text 17 px off (WebKit); a property's first years in
                                # 180 px beside the chat; the walk's own: a file's first month as the user entered it
FOUND_CLICKS += [198859429]     # (by hand, iPhone, before its release): a tap in the middle of a transaction's date took the "add a
                                # receipt" below it instead of opening the row
FOUND_CLICKS += [665057054]     # 3.18.9 (nights of 3.18.3): the overview's legends over their charts in WebKit of December 2026 (cards
                                # left at their content's height after the grid got its height)
FOUND_CLICKS += [1000006, 1000044]     # 3.18.14 (nights of 3.18.3, WebKit): the same on the monthly cash flow; and a chart was drawn at
                                       # least 130 px high in a smaller room (short window, legend on more lines): OverviewRoomTest
FOUND_CLICKS += [370254355]     # 3.18.30 (the nights' cases of 3.18.3 run again by hand, under load): a box of the areas ticked, the
                                # button still named the area before until the service answered and the page was drawn anew
FOUND_CLICKS += [587775456]     # 3.17.137 (a run by hand, the walk's own mistake of 3.17.131): a cell armed on the cash flow page, a row
                                # tapped on another page later -- taken for a first tap that shows no numbers
FOUND_CLICKS += [103983820, 308844772]     # 3.17.131 (a night): on the iPhone the first tap on a cell of the heat map showed no numbers
                                            # right after its side window was closed (the walk: "opens no second time"; it taps twice
                                            # now, as a user does); a reference to a booking that other rules had taken away -- Kontor
                                            # says so, the walk expected a mark (FoundAtNightTest)
FOUND_CLICKS += [222003566, 296692425, 676662231, 395758246]     # 3.17.156 (a night, iPhone; 3.17.148): the ✕ of a side window over the end
                                # of the link under its title (a tap there closed it); the walk's own: a checkbox's area to tap over its
                                # own label's text, a cell its click's retries scrolled under the names that stay, a cell drawn anew read on null
FOUND_CLICKS += [172601686]     # 3.17.157 (a night): a reference clicked twice, then the page left -- the first click's wait for the page
                                # ended on the next page and looked for the row there ("no longer found"); a newer wish now ends it
FOUND_CLICKS += [606138831]     # 3.17.164 (a night, WebKit): a reference clicked twice in a row -- the walk's own: its wait ended on the
                                # first click's mark, and its look fell into the moment the page was drawn anew, before the new mark
                                # (the night before, still on 3.17.163, met the same with 172601686: steps 15 and 16)
FOUND_CLICKS += [238293706, 595238799]     # 3.18.1 (a night, iPhone, WebKit and Chromium; eight more alike): the last level under
                                           # Kategorisieren ("Unsicher (1)") reached under its "?" -- since 3.17.187 no level broke its line
FOUND_CLICKS += [307863949]     # 3.18.1 (a night, Mac): back to a column's reference, then a right click before it was marked -- the
                                # mark's scroll a moment later closed the menu (a click of yours meanwhile now leaves the page as it is)
FOUND_CLICKS += [3529668, 542798390, 143682062, 463835532]     # 3.18.44 (a night, the transactions of 3.18.36-39): a filter's button said
                                # the choice only once the list came (categories, period); the columns' panel beyond the iPhone's edge,
                                # "Spalten" without a value; a filter's panel longer than a low window -- closed by a click elsewhere,
                                # the page jumped back under it and the click missed
FOUND_CLICKS += [698758319, 181361988, 301284737, 264111750, 950949023]     # 3.18.44 (that night, the walk's own): a menu entry 0.05 px
                                # past the edge of the sidebar's scrolling list taken for covered; a column's edge held to the dragged one
                                # alone; widths measured while a side window slid; the table fitting its room a frame later; a row
                                # referred to, then another account chosen in the list beside it
FOUND_CLICKS += [58409816, 960437793, 522754222, 335551980, 33017921, 231945825]     # 3.18.84 (the night of 3.18.48): "Empfohlene
                                # Kategorien" beside the assistant wider than its card; a name its own box cuts with "…" taken as under
                                # its cell (WebKit, fixed in 3.18.80); a filter's panel pushed out of the window as the page moved (3.18.74)
FOUND_CLICKS += [574487222, 232733757, 413543412, 992134968]     # 3.18.157 (the night of 3.18.146): a filter's panel left its
                                # button as the page grew while it opened (iPhone); back and forward in Safari -- each page at its place, the
                                # overview without an address added a step; "Empfohlene Kategorien" wider than its card; a key figure of the
                                # balance referred to while the key figures were folded
FOUND_CLICKS += [604827961, 256648944, 507108332, 243884473, 796777518]     # the same night, those fixed by the same (Safari's back
                                # and forward, the overview without an address, the card, the key figures)
FOUND_CLICKS += [198859429, 284836918, 106905644, 303962223, 642074976, 813407660]     # (that night, the walk's own): a side window's
                                # row found by its place in a list drawn as it scrolls; a box's edge rounded up; a rounded corner of a filter's
                                # panel taken for covered; the first receipt's question for its folder (409) taken for a fault; the stop pressed
                                # where the assistant's button stood while its panel slid in (as 335551980 since 3.18.156)
FOUND_CLICKS += [718022418, 816984016, 590389522]     # the night of 3.18.178: "All" still on after the matches changed (no filter);
                                # the reading line in English checked in German; a row redrawn (scrolled) while clicked taken for covered
FOUND_CLICKS += [770299835, 680780824, 143158499, 429045100, 555689388, 822872924, 738769079]     # the night of 3.18.278 (fixed in
                                # 3.18.279): a reference made on an investment's page (a colon in its address) led nowhere; one to a row
                                # far down Umsätze & Belege marked nothing; Kategorisieren's filters changed since; a step's place taken
                                # after Kontor drew the next address; the iPhone's areas panel left open over a group's toggle
FOUND_CLICKS += [530915050, 258368548, 168426436, 137276480]     # the night of 3.18.298: a property's tab Dokumente -- its fields and
                                # "Datei wählen …" without tooltip or "?" (its explanation stood outside the card)
FOUND_CLICKS += [816183013]     # (that night, under load only): the answer's end arrived just as the page left its conversation -- the
                                # mark kept the conversation on screen then (none) instead of the answer's, and led nowhere
FOUND_CLICKS += [206592213, 194420796, 654109755]     # the night of 3.18.299: the search's options pressed under a filter's open panel
                                # (the walk's own); a button held long enough did nothing (the page busy as it was let go); the running
                                # line fed without what Kontor sends first (the walk's own; nine more alike)
FOUND_CLICKS += [307]           # 3.18.323 (no night: run by hand; iPhone, before MoneyMoney is connected): the quick search led to a setting
                                # whose place is not there yet (an area's e-mail) and marked nothing
FOUND_CLICKS += [256648944, 604827961]     # 3.18.359 (run again by hand; iPhone): with one account chosen the heading "Name" has nothing
                                # below it and stood between the lines of its neighbours
# (54642123: the one way found to it since -- a page drawn anew while still too short for its place stayed at its top; BackForwardBrowserTest, 4)
# (520936342 again, the night of 3.18.465, the walk's own: it waited for ever for a request with the list's order in it -- both parts stopped after five hours)
FOUND_CLICKS += [2221738, 653542592]       # the night of 3.18.445, the walk's own: a loan's interest typed into the plan without its minus counts as paid all the same;
                                # what it was about to press drawn anew meanwhile, read on null
# Auto-Buchungen drawn once more, its answer (/api/runs) read now and handed over only by __late() -- after a newer draw
LATE_RUNS = """async () => {
  const real = api; let go, got; const gate = new Promise(r => go = r), read = new Promise(r => got = r);
  api = async (p, ...a) => { if (p.split('?')[0] !== '/api/runs') return real(p, ...a); api = real; const x = await real(p, ...a); got(); await gate; return x; };          // (sorted: "?sort=")
  const drawn = route(); await Promise.race([read, drawn]); api = real;          // (never waiting for what the page does not ask)
  window.__late = async () => { go(); await drawn; };
}"""
FOUND_CLICKS += [844981384, 82232440, 931891659, 490468386, 53666636, 144452837, 959129032, 634259504]     # the night of 3.18.446: a filter chosen (framed in the accent) hardly showed the focus
FOUND_CLICKS += [188353724]     # the night of 3.18.446 (the Mac app): beside the assistant a hidden file field made the window itself longer; a jump into the settings pushed its title bar out
FOUND_CLICKS += [930296334, 473405181]     # (473405181 the walk's own: the quick search leads to a lease's tab, not the one left open)
#                                  (by hand) the Mac app, a low window: the "?" of a window over the page lay in the strip that moves the window -- a click moved it
FOUND_CLICKS += [368673769, 79781449, 600970731]     # the night of 3.18.475: a right click on a field's label (WebKit) -- the field took the focus from the menu; the chat moved up and to its
#                                  end again within half a second: a word drawn meanwhile, and it followed the answer no more (under load: test_assistant)
FOUND_CLICKS += [6583851, 464927068, 788014451, 428438233, 964772604, 12350643, 229543736, 600970731, 257058409, 355530845]          # a slice thinner than a pixel; Tab on the link of a download; a table drawn anew; a tap lost; thoughts at the edge of the chat
FOUND_CLICKS += [854767259]     # the night of 3.18.477, the walk's own: the rows drawn about the view taken for the length of the list (SNAP)
FOUND_CLICKS += [232706847]     # the night of 3.18.481: an answer still running did not come back on the assistant's own page on the iPhone when its panel was asked for (asShow)
PLACED = {931939368}     # found since by the page's place about the panel (do_panel): in FOUND_CLICKS too, walked with it
FOUND_CLICKS += [931939368]     # a night of 3.18.483: the search options closed by the press on the assistant, the cursor still in their field: Chrome on the iPhone brought it back into view (details.fpop)
FOUND_CLICKS += [255776078, 862408612, 957738840, 513886491, 454876774, 874376806]     # the same night, the walk's own: at the axis of a chart while the page was still gliding wider beside a side window just closed (amount_axis); an answer over the moment before its panel was closed (mark_case)
KINDS =["test", "random", "demo", "empty"]
LOCKED_401 = "the server responded with a status of 401"      # a request of a session that was just locked (demo_in)
WORLD_NAMES = {"test": "Testwelt", "random": "Zufallswelt", "demo": "Demo", "empty": "leeres Kontor"}
MAC_SIZES = [(1440, 900), (1512, 945), (1280, 800)]          # a 14-inch MacBook, the window nearly full screen (and a bit smaller)
LOW_HEIGHTS = (560, 620, 680)          # now and then at night a window lower than the screen (Case: drawn from the number alone)
# pages that only show (a click there opens, folds or picks a view -- never changes data); the others hold forms
SHOWING = ("overview", "balance", "cashflow", "planning", "properties", "tax", "accounting", "transactions", "categories", "bookings")
# switches of a view, safe to click anywhere (the choice of an area, months or years, levels, periods, ranges ...)
# the mark beside "KI-Assistent" (asBadge): what is drawn, and whether it is what the assistant is at now
MARKS = "[...document.querySelectorAll('.asb')].map(d => d.parentElement.id + ':' + d.className).join(', ')"
# (working: the dots beside "KI-Assistent" only -- ✦ pulses instead, and only while its panel is closed)
MARK_OFF = """(() => { if (typeof asbNow !== 'function') return null; const k = asbNow(), d = [...document.querySelectorAll('.asb')];
    const b = document.querySelector('#assist-btn'), pulse = !!b && b.classList.contains('pulse'), want = k === 'working' && !AS.open && S.tab !== 'assistant';
    const ok = (k === 'working' ? d.length === 1 && d[0].classList.contains(k) && !!document.querySelector('#nav-assist .asb')
      : k ? d.length === 2 && d.every(x => x.classList.contains(k)) && !!document.querySelector('#nav-assist .asb') && !!document.querySelector('#assist-btn .asb') : !d.length) && pulse === want;
    return ok ? null : (k || 'keins') + (pulse ? ' (✦ pulsiert)' : '') + ' / ' + d.map(x => x.parentElement.id + ':' + x.className).join(', '); })()"""
# the questions an empty chat offers: those of the page on screen, up to three, none twice, no text missing
ASKS_OFF = """(() => { const e = document.querySelector('#as-body .as-asks'); if (!e || !(AS.open || S.tab === 'assistant')) return null;
    const have = [...e.querySelectorAll('.as-sug')].map(x => x.textContent), d = document.createElement('div'); d.innerHTML = asAsk();
    const want = [...d.querySelectorAll('.as-sug')].map(x => x.textContent);
    return have.join('|') === want.join('|') && have.length <= (asEx() ? asEx().length : 3) && new Set(have).size === have.length && !have.some(x => !x.trim() || x.startsWith('ki_')) ? null : have.join(' | ') + ' / ' + want.join(' | '); })()"""
# notices of macOS (asbTell): a browser's web notices, allowed, kept like the Mac app's (SHELL) -- each with Kontor's own words
# only (never the question, the answer or a conversation's name), none on the iPhone or in the demo
NOTICES = """window.Notification = class { constructor(t, o) { (window.__told = window.__told || []).push({id: 'assistant', title: t, text: (o || {}).body, tag: (o || {}).tag}); }
    close() {} static requestPermission() { return Promise.resolve('granted'); } };
  window.Notification.permission = 'granted';"""
NOTICE_OFF = """(() => { if (typeof ASB_NOTICE === 'undefined') return null; const all = window.__told || [], got = all.filter(x => typeof x === 'object');
    if ((IS_IOS || DEMO_PAGE) && all.length) return 'auf dem iPhone oder in der Demo: ' + JSON.stringify(all);
    const words = new Set(Object.values(ASB_NOTICE).map(k => t(k)));
    const bad = got.filter(x => x.id !== 'assistant' || x.title !== t('ki_assistent') || !words.has(x.text));
    return bad.length ? JSON.stringify(bad) : null; })()"""
# the buttons to hold (what writes to MoneyMoney) that can be pressed now
HOLDABLE = "[...document.querySelectorAll('button.hold')].filter(el => el.getClientRects().length && !el.disabled && (!el.checkVisibility || el.checkVisibility()) && getComputedStyle(el).visibility !== 'hidden')"
# nothing of a gesture left half done once the page rests: no button half filled, no stand-in of a segmented control still there
HALF_DONE = "[...document.querySelectorAll('button.hold.holding, .seg.gliding, .seg-glide')].map(e => (e.id ? '#' + e.id : e.className) + ' „' + (e.textContent || '').trim().slice(0, 30) + '“')"
TOGGLES = ("#bereich-seg button, #bereich-seg select, #modus-seg button, #cf-ebene button, #cf-zeit button, #cf-heat-mode button, #cf-pie-art button, "
           "#bch-rb button, #log-min button, #von-jahr button, .cf-shift, #pos-all, #bch-plan, #bch-link, .lc .lc-big, "
           "#diag2, #diag3, "          # Protokoll: the diagnostics file saved (fetched, the button turns; in the Mac app a note where it is)
           "#main .tabs button, #main label:has(#alle-zeilen), #main label:has(#planan), #main label:has(#realan), #main label:has(#kaufkraft-an), "
           "#main tr.pos td:first-child, #main tr.mrgr td:first-child, #main table.cf-names tr[data-tog] td:first-child, #main details > summary, "
           "#ums-table .th-sort, .ums-accounts .ua-row, "          # Umsätze & Belege: a column's order, either way; an account of the list (its rows as scrolled: do_scroll)
           ".bk-made .th-sort, "          # Auto-Buchungen: what Kontor made, by its day or by when it was made, either way
           "#uc-toggle, .ua-split, #ua-show, #ua-sums, #uf-ob, #uf-chip-x, "          # ... the chart folded or shown; the list's edge (dragged: do_toggle), its button when hidden, its eye (the balances); without receipt; "Filter aufheben"
           "#ums-table .col-rs, "          # ... a column's edge (dragged: do_toggle)
           "#sel-all, #ums-table tbody tr:nth-child(-n+4) input.sel, #ums-rows tr:nth-child(-n+6) td.c-sel, #bulk-clear, "          # ... every match chosen (also those not on the page), a row (its box, or its column beside it), none
           ".kd-toggle, .kd-other, "          # Kategorisieren → Auffällig: a group's transactions; the line for another category
           ".ust-p, .ust-lose, .ust-keep, .ust-17, "          # Steuer → Umsatzsteuer: a period; rent given up as uncollectible, or not after all; money back counted when it was paid
           "#im-worth-skip, #im-worth-again, "          # a property's worth by its rent: left as it is for the year, proposed again
           ".anv-o, "          # Steuer → Anlage V: the property whose lines are shown
           ".kz-toggle, "          # Kategorisieren → Offen: a group's transactions (each a row that shows it in the side panel: do_open)
           "#main .kz-lvs button, #main .fpop-p #kz-seg button, #main .kz-areas label.chk, #kz-areas-all, "          # Kategorisieren: a level; in an open filter a year, an area, all areas
           "#main .dl-tick, #main [data-dl='new'], #main [data-dl='cancel'], #main .dl-go[data-own], "          # Fristen & Termine: ticked off, a date of your own begun, opened, left as it was
           "#main .fpop-p .amt-dir button")          # both: in the open amount filter all, expenses or income

# Kontor's own Mac app around the page (mac_app.swift; as in test_e2e): the menu's words and entries go to it, it says where its
# window buttons are and how high the strip that moves the window is -- and its menu answers the keys with ⌘, as the app's menu
# does (kontorCmd: the page leaves them to it)
# Back and forward: where each step stood when its address changed -- noted before Kontor's own listener runs (registered first),
# read as the walk sees the page, not from Kontor's record of it (do_back checks against this). And on every scroll while the step
# is shown at its own address: Kontor may draw the new address before its hashchange comes (go() and route() at once -- the
# receipts' folder declined: Einstellungen → Belege), the step left already then (a night of 3.18.278: its place before that taken)
# A step in the history: at its popstate -- by the hashchange WebKit has scrolled the page to where the entry gone to stood, and
# with a busy page that came after the walk had set the place itself (_back; a night of 3.18.310)
PLACES = """window.__places = {}; (() => { let popped = null; const note = changed => { try { const c = NAV.list[NAV.i];
    if (c && NAV.shown === c && (changed || (location.hash || '#overview') === c.h)) window.__places[c.id] = Math.round(pageY()); } catch (e) { /* (before Kontor is loaded) */ } };
  addEventListener('popstate', () => { popped = location.href; note(true); });
  addEventListener('hashchange', e => { if (popped !== e.newURL) note(true); popped = null; }); addEventListener('scroll', () => note(false), {capture: true, passive: true}); })();"""
# __lag: the next hashchange comes that many ms later (_back), as on a busy Mac -- registered before the others
PLACES = """addEventListener('hashchange', e => { const ms = window.__lag; window.__lag = 0; if (!ms) return; e.stopImmediatePropagation();
  setTimeout(() => dispatchEvent(new HashChangeEvent('hashchange', {oldURL: e.oldURL, newURL: e.newURL})), ms); });""" + PLACES
SHELL = """window.webkit = {messageHandlers: {kontor: {postMessage: m => { if (m.commands) window.__menu = m.commands;
    if (m.notify) (window.__told = window.__told || []).push(m.notify);
    return Promise.resolve(m.notify ? 'on' : m.mic ? 'prompt' : m.chrome ? {tb: 46, tl: 66, ly: 14, lb: 21} : true); }}}};
  window.kontorMenus = Object.freeze(['file', 'find', 'view', 'go']);          // (the menus it takes the page's commands into)
  document.addEventListener('keydown', e => { if (!e.metaKey || e.altKey || e.ctrlKey) return;
    const k = (e.key || '').toLowerCase(), c = (window.__menu || []).find(x => x.key === k && !!x.shift === e.shiftKey);
    if (c) { e.preventDefault(); if (c.on) kontorCmd(c.id); } }, true);"""

# in that app: the controls at the top of the window, each a spot of its own in the strip (its click stays a click, the app does
# not move the window) -- the topmost thing at a point of it, in the strip; two frames after the last change (the page tells the
# app in the next frame)
BAND = r"""(async () => {
  await new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)));
  if (!document.body.classList.contains('mac-chrome')) return [];
  const out = [], tb = CHROME.tb;
  const shown = el => el.getClientRects().length > 0 && getComputedStyle(el).visibility !== 'hidden' && (!el.checkVisibility || el.checkVisibility());
  const desc = el => el.tagName.toLowerCase() + (el.id ? '#' + el.id : '') + (typeof el.className === 'string' && el.className.trim() ? '.' + el.className.trim().split(/\s+/).filter(c => c !== 'on').slice(0, 2).join('.') : '');
  for (const el of document.querySelectorAll('button, a[href], input:not([type="hidden"]), select, textarea, summary, [role="button"], [tabindex="0"], .hq, .brand')) {
    if (!shown(el) || el.disabled || getComputedStyle(el).pointerEvents === 'none') continue;
    const r = el.getBoundingClientRect();
    if (r.width < 4 || r.height < 4 || r.top >= tb - 2 || r.bottom <= 2 || r.right <= 0 || r.left >= innerWidth) continue;
    const x = r.left + r.width / 2, y = Math.max(r.top, 0) + (Math.min(r.bottom, tb) - Math.max(r.top, 0)) / 2, top = document.elementFromPoint(x, y);
    if (!top || !(top === el || el.contains(top))) continue;          // under something else here (a dialog's shade, a side window)
    if (chromeIn(x, y)) out.push(desc(el) + ' „' + (el.textContent || el.getAttribute('aria-label') || '').trim().replace(/\s+/g, ' ').slice(0, 30) + '“');
  }
  return [...new Set(out)]; })()"""

# what the page holds as its view (compared when the same view of the same data is opened again)
VIEW_KEY = r"""(() => {
  const skip = new Set(['DATA', 'CFG', 'KONTEN', 'KATS', 'STATUS', 'csrf', 'tab', 'sub', 'sel']), o = {};
  for (const [k, v] of Object.entries(S)) if (!skip.has(k) && typeof v !== 'function') o[k] = v instanceof Set ? [...v] : v;
  return [location.hash, JSON.stringify(o), (S.DATA || {}).as_of || '', document.body.classList.contains('as-open'), innerWidth].join('|');
})()"""
RESTING = r"""(() => document.getAnimations().some(a => a.playState === 'running' && isFinite(a.effect.getComputedTiming().endTime)) ? Math.random() :
  ['.side', '#drawer', '#assist', '.dlg', '#ctx'].map(q => { const el = document.querySelector(q); if (!el) return ''; const r = el.getBoundingClientRect(); return [r.left, r.top, r.width].map(Math.round).join(','); }).join('|'))()"""
# the marked element in view and free to click: "ok"; "layer" (a column or heading that stays, a bar, a panel lies above it on
# purpose: a user clicks elsewhere), "away" (not to be brought into view), "covered <what>" (something of its own layer on it),
# "gone" (the page was drawn anew since it was marked)
FREE = r"""(() => {
  const el = document.querySelector('[data-cp]'); if (!el) return 'gone'; if (!el.closest('#main, #drawer')) return 'ok';
  if (el.checkVisibility && !el.checkVisibility()) return 'away';                 // (in a folded <details>: not to be seen)
  const bar = document.querySelector('.topbar'), top = bar && !bar.closest('#drawer') ? bar.getBoundingClientRect().bottom : 0;
  const hit = () => { const r = el.getBoundingClientRect(), x = r.left + r.width / 2, y = r.top + r.height / 2;
    if (y < top + 4 || y > innerHeight - 4 || x < 0 || x > innerWidth) return null;
    // (wholly in the window, if it fits: Playwright scrolls a part beyond the window's edge into view itself -- after the state
    // was noted, the page then left a few pixels elsewhere: a night's click path in the Mac app, a link 3px below the edge, 3.18.12)
    if (r.height < innerHeight - top - 8 && (r.top < 0 || r.bottom > innerHeight)) return null;
    // (its middle outside a box that clips it -- a table's cell scrolled sideways beyond its edge: not to be seen there, though
    // the point lies on the card around it; a tap would scroll it under the names that stay -- a night's click path, 3.17.95)
    for (let a = el.parentElement; a && a !== document.body; a = a.parentElement) { const s = getComputedStyle(a);
      if (s.overflowX !== 'visible' || s.overflowY !== 'visible') { const q = a.getBoundingClientRect(); if (x < q.left || x > q.right || y < q.top || y > q.bottom) return null; } }
    const e = document.elementFromPoint(x, y); return !e || e === el || el.contains(e) || e.contains(el) ? 'ok' : e; };
  let h = hit(); if (h === 'ok') return 'ok';
  el.scrollIntoView({block: 'center', inline: 'center'}); h = hit(); if (h === 'ok') return 'ok';
  if (!h) return 'away';
  for (let a = h; a && a !== document.body; a = a.parentElement) { const p = getComputedStyle(a).position; if (p === 'sticky' || p === 'fixed' || a.matches('.fpop-p')) return 'layer'; }          // (an open filter's panel: above the page on purpose)
  return 'covered ' + h.tagName.toLowerCase() + (h.id ? '#' + h.id : '') + (typeof h.className === 'string' && h.className ? '.' + h.className.trim().split(/\s+/)[0] : '') + ' „' + (h.textContent || '').trim().slice(0, 30) + '“';
})()"""
# the marked element lies under something that stays (a sticky column or bar): a click that found it free and was caught by such
# a thing -- Playwright retries a caught click scrolled to the edges (start, end), a cell of the cash flow then lies under its
# names; a user does not tap there (a night, iPhone, 3.17.148). Caught by anything else: a problem, as before.
STAYING = r"""(() => {
  const el = document.querySelector('[data-cp]'); if (!el || !el.isConnected) return 'gone';          // (drawn anew meanwhile: not to be judged)
  const r = el.getBoundingClientRect(), e = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
  if (!e || e === el || el.contains(e) || e.contains(el)) return false;
  for (let a = e; a && a !== document.body; a = a.parentElement) { const p = getComputedStyle(a).position; if (p === 'sticky' || p === 'fixed') return true; }
  return false;
})()"""
# "Plan" (the cash flow's switch, the balance sheet chart's button): each shows what holds; the chart's is always what the device
# keeps (nothing shows it for a moment only) -- the cash flow's may differ for a page opened at a plan month (PLAN_PRESS checks a click)
PLAN_KEPT = r"""(() => { const out = [], kept = k => LS.get(PLAN_KEYS[k]) === '1', on = x => x ? 'an' : 'aus';
  if (!!S.bchPlan !== kept('bchPlan')) out.push('Bilanz-Grafik ' + on(S.bchPlan) + ', gemerkt ' + on(kept('bchPlan')));
  const sw = document.querySelector('#planan'); if (sw && sw.checked !== !!S.plan) out.push('Schalter im Cashflow ' + on(sw.checked) + ', es gilt ' + on(S.plan));
  const bp = document.querySelector('#bch-plan');
  if (bp && (bp.classList.contains('on') !== !!S.bchPlan || bp.getAttribute('aria-pressed') !== String(!!S.bchPlan))) out.push('Knopf der Bilanz-Grafik ' + on(bp.classList.contains('on')) + ', es gilt ' + on(S.bchPlan));
  return out; })()"""
# the planning's outlook: as wide and tall as drawn for its room, its lowest cash the one the service names (in today's money too: a
# smaller figure of the same month, or an earlier low), every event that counts marked, and the plan's end the end of its rows
PLAN_OUTLOOK = r"""(() => { const box = document.querySelector('#plo-plot'), svg = document.querySelector('#plo-svg'), D = S.DATA && S.tab === 'planning' ? B() : null;
  if (!box || !D || !D.plan_figures || document.querySelector('#main .loading')) return D && (D.plan_months || []).length && document.querySelector('#main .ptable') && !box ? ['Planung ohne Vorschau'] : [];
  const out = [], vb = (svg.getAttribute('viewBox') || '').split(' ').map(Number), r = svg.getBoundingClientRect(), d = PLO.d, low = D.plan_figures.lowest_cash, z = d.months.length - 1;
  if (!vb[3] || Math.abs(r.width - vb[2]) > 1 || Math.abs(r.height - vb[3]) > 1) out.push('Vorschau ' + Math.round(r.width) + ' × ' + Math.round(r.height) + ' px, gezeichnet ' + vb.slice(2).join(' × '));
  if (Math.abs(vb[2] - Math.max(260, box.clientWidth)) > 1) out.push('Vorschau für ' + vb[2] + ' px gezeichnet, Platz ' + box.clientWidth);
  if (d.months[z] !== D.plan_months[D.plan_months.length - 1]) out.push('Vorschau endet ' + d.months[z] + ', der Plan ' + D.plan_months[D.plan_months.length - 1]);
  if (!S.real && (d.months[d.low] !== low.month || Math.abs(d.cash[d.low] - low.amount) > 0.005)) out.push('tiefster Geldstand ' + d.months[d.low] + ', der Dienst nennt ' + low.month);
  if (d.cash.slice(d.ist).some(v => v < d.cash[d.low])) out.push('tiefster Geldstand ist nicht der tiefste');
  if (d.events.length !== D.plan_events.length) out.push(d.events.length + ' Ereignisse markiert, ' + D.plan_events.length + ' zählen');
  if (svg.querySelectorAll('.pl-low').length !== 1) out.push('tiefster Geldstand nicht markiert');
  if (/NaN|undefined|Infinity/.test(svg.innerHTML + document.querySelector('#plo-stats').textContent)) out.push('Vorschau mit ungültigen Zahlen');
  svg.querySelectorAll('text').forEach(x => { const q = x.getBoundingClientRect(); if (q.width && (q.left < r.left - 1 || q.right > r.right + 1)) out.push('Vorschau: „' + x.textContent + '“ ragt hinaus'); });
  return out.slice(0, 4); })()"""
# the marked element is one of the two: which state it switches
PLAN_PRESS = r"""(() => { const e = document.querySelector('[data-cp]'); return !e ? null : e.id === 'bch-plan' ? 'bchPlan' : e.querySelector && e.querySelector('#planan') ? 'plan' : null; })()"""
# Umsätze & Belege, the account list beside the transactions: hidden as the device keeps it; hidden, no edge before the list (it starts
# where the page's title starts), the button left of the area menu instead -- only then and only where the list can be shown (a wide
# window); "Filter aufheben" exactly while a filter is set, the account chosen too (3.18.58); the balances as its eye keeps them
UMS_SIDE = r"""(() => { const lay = document.querySelector('.ums-layout'); if (!lay || lay.classList.contains('ua-anim') || document.querySelector('.ua-split.drag') || document.querySelector('#main .loading')) return [];
  const out = [], vis = el => !!el && el.getClientRects().length > 0 && getComputedStyle(el).visibility !== 'hidden', hid = lay.classList.contains('ua-hidden');
  const wide = getComputedStyle(lay).display === 'grid', btn = document.querySelector('#ua-show'), sp = document.querySelector('.ua-split');
  let s = null; try { s = JSON.parse(LS.get('kontor.umsSide') || 'null'); } catch (e) {}
  if (s && !!s.hidden !== hid) out.push('gemerkt ' + (s.hidden ? 'ausgeblendet' : 'eingeblendet') + ', gezeigt ' + (hid ? 'ausgeblendet' : 'eingeblendet'));
  if (vis(btn) !== (wide && hid)) out.push('Knopf „Kontenliste einblenden“ ' + (vis(btn) ? 'sichtbar' : 'fehlt') + (wide ? '' : ' (schmales Fenster)') + ' bei ' + (hid ? 'ausgeblendeter' : 'eingeblendeter') + ' Liste');
  if (wide && hid) { const dx = document.querySelector('.ums-body').getBoundingClientRect().left - lay.getBoundingClientRect().left;
    if (Math.abs(dx) > 1) out.push('ausgeblendet: Liste ' + Math.round(dx) + ' px neben dem Seitenrand'); if (vis(sp)) out.push('ausgeblendet: Rand noch sichtbar'); }
  if (wide && !hid && !vis(document.querySelector('.ums-accounts'))) out.push('eingeblendet, aber ohne Kontenliste');
  // its eye: the balances shown exactly while the device keeps them so (a click: hidden or shown again), the eye's name says what a click does
  const eye = document.querySelector('#ua-sums'), on = LS.get('kontor.umsSums') !== 'off';
  if (wide && !hid && eye) { const n = [...document.querySelectorAll('.ums-accounts .ua-sum')].filter(vis).length, rows = document.querySelectorAll('.ums-accounts .ua-row').length;
    if (on ? n !== rows : n) out.push('Kontostände ' + (on ? 'gemerkt eingeblendet, ' + n + ' von ' + rows + ' gezeigt' : 'gemerkt ausgeblendet, ' + n + ' gezeigt'));
    if (eye.getAttribute('aria-label') !== t(on ? 'ua_summen_aus' : 'ua_summen_ein')) out.push('Auge sagt „' + eye.getAttribute('aria-label') + '“ bei ' + (on ? 'gezeigten' : 'ausgeblendeten') + ' Kontoständen'); }
  const ent = document.querySelector('#uf-ent');          // the area menu says the area that holds -- one there, or all
  if (S.DATA && ent && ent.value !== (S.uf.entity || '')) out.push('Bereich im Menü ' + (ent.value || 'alle') + ', es gilt ' + (S.uf.entity || 'alle'));
  if (S.DATA && S.uf.entity && !(S.DATA.areas || {})[S.uf.entity]) out.push('Bereich ' + S.uf.entity + ' gibt es nicht');
  // every account of the area in the list, as in MoneyMoney -- also those the balance sheet hides
  if (S.DATA && wide && !hid) { const shown = new Set([...document.querySelectorAll('.ums-accounts .ua-row[data-acc]:not(.grp):not(.all)')].map(r => r.dataset.acc));
    const miss = (S.DATA.accounts || []).filter(k => !k.group && k.area && (!S.uf.entity || k.path.startsWith(BN(S.uf.entity))) && !shown.has(k.uuid));
    if (miss.length) out.push('Konten fehlen in der Liste: ' + miss.slice(0, 3).map(k => k.name + (k.inactive ? ' (in der Bilanz ausgeblendet)' : '')).join(', ')); }
  const obb = document.querySelector('#uf-ob');          // the receipt button: without -> with -> all, never both at once -- its word and state say which
  if (S.DATA && S.uf.ohne_beleg && S.uf.mit_beleg) out.push('ohne und mit Beleg zugleich');
  if (obb && (obb.getAttribute('aria-pressed') === 'true') !== !!(S.uf.ohne_beleg || S.uf.mit_beleg)) out.push('Beleg-Knopf ' + (S.uf.ohne_beleg || S.uf.mit_beleg ? 'nicht gedrückt' : 'gedrückt ohne Filter'));
  if (obb && (obb.textContent.trim() === t('mit_beleg_2')) !== !!S.uf.mit_beleg) out.push('Beleg-Knopf sagt „' + obb.textContent.trim() + '“');
  if (S.DATA && typeof ufSet === 'function' && ufSet(S.uf) !== !!document.querySelector('#uf-chip-x')) out.push('„Filter aufheben“ ' + (ufSet(S.uf) ? 'fehlt' : 'ohne Filter') + (S.uf.account ? ' (Konto gewählt)' : ''));
  return out; })()"""
# what an open filter's button says, against its panel: all areas, the one, both names, or how many of how many; the year, all
# years or the days; all amounts or the minimum -- '' when it fits, else what it shows (a filter drawn anew with stale words)
# Umsätze & Belege, the list's columns: those chosen and of use here (Datum, Name, Betrag always), each at least its least width, the
# table as wide as its room and nothing to scroll sideways when the least widths fit -- unless dragged wider than its room (then as
# much wider in proportion: umsColState().over); amounts and the checkboxes never cut; the heading's
# checkbox on when all rows are chosen, "–" when some; the headings' words on one line (also a number's, its arrow before it)
UMS_TABLE = r"""(() => { const t = document.querySelector('#ums-table'); if (!t || !UMSC.geo || document.querySelector('#main .loading') || !t.isConnected) return [];
  const out = [], w = t.closest('.wrap'), g = UMSC.geo, hs = [...t.querySelectorAll('thead th[class*="c-"]:not(.c-sel)')], th = hs.map(x => x.className.match(/c-(\w+)/)[1]);
  const want = umsColsShown().map(c => c.k), hl = document.querySelector('.ums-hits');
  // the chart above it as tall as drawn, whatever its width (with height:auto one width more made it taller: a scroll bar of the
  // page came and stayed, the chart and the list narrower by it with nothing to scroll)
  const us = document.querySelector('#uc-svg'), ub = us && us.getAttribute('viewBox');
  if (ub && us.getClientRects().length && Math.abs(us.getBoundingClientRect().height - +ub.split(' ')[3]) > 0.6) out.push('Diagramm ' + Math.round(us.getBoundingClientRect().height) + ' px hoch, gezeichnet ' + ub.split(' ')[3]);
  if (hl && /€|\bEUR\b/.test(hl.textContent)) out.push('Trefferzeile mit Summe: ' + hl.textContent.trim().slice(0, 80));          // no sum of the matches there (3.18.50)
  if (hl) { const k = hl.querySelector('.uh-k'), x = hl.querySelector('#uf-chip-x'), noun = s => s.replace(/[\d.,\s]/g, '');          // "N Umsätze", with a filter "N Suchergebnisse" -- no "?"; "Filter aufheben" right beside the count
    const want = ufSet(S.uf) ? tn('n_suchergebnisse', UMS.hits, F0(UMS.hits)) : tn('n_umsaetze_f', UMS.hits, F0(UMS.hits));
    if (k && noun(k.textContent) !== noun(want)) out.push('Trefferzeile „' + k.textContent.trim() + '“ statt „' + want + '“');
    if (hl.querySelector('.hq')) out.push('„?“ in der Trefferzeile');
    if (k && x && x.getClientRects().length) { const a = k.getBoundingClientRect(), b = x.getBoundingClientRect(); if (Math.abs(a.top + a.height / 2 - b.top - b.height / 2) < 6 && b.left - a.right > 24) out.push('„Filter aufheben“ ' + Math.round(b.left - a.right) + ' px neben der Zahl'); } }
  if (hl) hl.querySelectorAll('.uh-k').forEach(k => { if (new Set([...k.getClientRects()].map(r => Math.round(r.top))).size > 1) out.push('Trefferzahl umbrochen: ' + k.textContent.trim().slice(0, 60)); });          // never broken inside (3.18.55)
  if (th.join() !== want.join()) out.push('Spalten ' + th.join(', ') + ' statt ' + want.join(', '));
  if (!['date', 'name', 'amount'].every(k => th.includes(k))) out.push('ohne Datum, Name oder Betrag: ' + th.join(', '));
  if (g.keys.join() !== th.join()) return out.concat('Breiten für ' + g.keys.join(', ') + ', gezeigt ' + th.join(', '));
  hs.forEach((x, i) => { const v = x.getBoundingClientRect().width; if (v < g.mins[i] - 1.5) out.push(th[i] + ' ' + Math.round(v) + ' px breit, weniger als ' + g.mins[i]); });
  // Beleg, never dragged wider: at its least width whatever the room -- its heading whole, no wider
  const kw = umsColState().w; g.keys.forEach((k, i) => { if (UMS_COL[k].fix && !(+kw[k] > 0) && Math.abs(g.px[i] - g.mins[i]) > 0.5) out.push(k + ' ' + g.px[i] + ' px breit statt ' + g.mins[i] + ' (nie breiter gezogen)'); });
  t.querySelectorAll('thead th.c-receipts .th-l, thead th.c-receipts').forEach(x => { if (x.scrollWidth > x.clientWidth + 1) out.push('Spaltenname Beleg abgeschnitten'); });
  const room = w.clientWidth, least = g.mins.reduce((a, b) => a + b, 0) + UMS_SEL_W, over = umsColState().over || 1;
  const wide = Math.max(least, UMS_SEL_W + Math.round((room - UMS_SEL_W) * over));          // as wide as kept (over: dragged wider than its room)
  if (least <= room && w.scrollWidth > Math.max(room, wide) + 1) out.push('scrollt seitlich: ' + w.scrollWidth + ' px bei ' + room + ' px Platz, mindestens ' + least + (over > 1 ? ', gezogen auf ' + wide : ''));
  if (least <= room && Math.abs(t.offsetWidth - wide) > 2) out.push('Tabelle ' + t.offsetWidth + ' px breit bei ' + room + ' px Platz' + (over > 1 ? ', gezogen auf ' + wide : ''));
  t.querySelectorAll('tbody tr:nth-child(-n+30) td.c-amount, tbody tr:nth-child(-n+30) td.c-balance').forEach(td => { if (td.scrollWidth > td.clientWidth + 1) out.push('Betrag abgeschnitten: ' + td.textContent.trim()); });
  // a category's path as much as its room holds: the parents left out from the front, its last name whole unless it alone is too
  // long ('end'); nothing dragged and room for it: no usual account or name cut (longer than a column gets for its own sake: may be)
  t.querySelectorAll('.cp').forEach(e => { const box = e.closest('div, td'), cs = getComputedStyle(box), room = box.clientWidth - parseFloat(cs.paddingLeft) - parseFloat(cs.paddingRight);
    if (e.dataset.cut !== 'end' && e.children.length && e.getBoundingClientRect().width > room + 1.5) out.push('Kategorie abgeschnitten: ' + e.dataset.path.slice(0, 60) + ' (' + e.dataset.cut + ')');
    if (e.textContent !== CP(e.dataset.path)) out.push('Kategorie nicht ganz: ' + e.textContent.slice(0, 60)); });
  if (!Object.keys(kw).length && UMS.usual) { const lv = umsLevels(g.keys.map(k => UMS_COL[k]), t, g.mins), need = lv[1].reduce((a, b) => a + b, 0) + UMS_SEL_W;
    if (need <= room) t.querySelectorAll('tbody tr:nth-child(-n+30) td.c-account').forEach(td => { if (td.scrollWidth > td.clientWidth + 1 && textW(td.textContent, 13) <= UMS_CAP.account) out.push('Konto abgeschnitten: ' + td.textContent.slice(0, 60)); }); }
  // on a narrow screen what is chosen stands in the second line, no column out of the picture for it
  if (umsNarrow()) { const b = umsBelow(), r0 = t.querySelector('#ums-rows tr[data-id]');
    if (r0) for (const k of [...b.date, ...b.name, ...b.amount]) if (!r0.querySelector('.ums-' + k + '-m')) out.push('zweite Zeile ohne ' + k);
    if (['account', 'category', 'receipts', 'balance'].some(k => th.includes(k))) out.push('eigene Spalte am iPhone: ' + th.join(', ')); }
  t.querySelectorAll('tbody tr:nth-child(-n+30) td.c-date, tbody tr:nth-child(-n+30) td.c-value_date').forEach(td => { if (td.scrollWidth > td.clientWidth + 1) out.push('Datum abgeschnitten: ' + td.innerText.trim()); });          // (the short form where the long one does not fit)
  const tops = hs.map(x => { const r = document.createRange(); r.selectNodeContents(x.querySelector('.th-l') || x); const q = r.getClientRects()[0]; return q ? q.top : null; }), tv = tops.filter(v => v !== null);
  if (tv.length && Math.max(...tv) - Math.min(...tv) > 0.6) out.push('Spaltennamen nicht auf einer Linie: ' + th.map((k, i) => k + ' ' + Math.round(tops[i] * 10) / 10).join(', '));
  // the heading's checkbox says the selection of all matches (also those not on the page): on -- every match chosen (then every
  // row on the page is), "–" -- some bookings, off -- none; each row's box says whether it is chosen
  const sa = t.querySelector('#sel-all'), rs = [...t.querySelectorAll('tbody input.sel')], on = rs.filter(x => x.checked).length;
  if (sa && rs.length && (sa.checked && (on !== rs.length || S.sel.size < UMS.hits) || sa.indeterminate !== (!sa.checked && S.sel.size > 0) || !sa.checked && !sa.indeterminate && on))
    out.push('Alle-Feld ' + (sa.indeterminate ? '–' : sa.checked ? 'an' : 'aus') + ' bei ' + on + ' von ' + rs.length + ' Zeilen, ' + S.sel.size + ' von ' + UMS.hits + ' Treffern gewählt');
  rs.forEach(x => { const id = +x.closest('tr').dataset.id; if (x.checked !== S.sel.has(id)) out.push('Haken der Zeile ' + id + ' ' + (x.checked ? 'an' : 'aus') + ', gewählt: ' + S.sel.has(id)); });
  t.querySelectorAll('thead th.c-sel, tbody tr:nth-child(-n+30) td.c-sel').forEach((c, i) => { if (c.scrollWidth > c.clientWidth) out.push('Haken abgeschnitten (Zeile ' + i + '): ' + c.scrollWidth + ' px in ' + c.clientWidth + ' px'); });
  // the rows drawn (umsVirt): one after another in the list, each the row loaded at its place (none waiting whose part has come),
  // all as tall as one another; those in view drawn -- the list's frame and the window -- unless still waiting for their part
  // (VoiceOver: each row's place of all rows, the heading the first); another list on its way: checked once it is drawn
  if (t.dataset.list !== UV.list) return out.slice(0, 4);
  if (+t.getAttribute('aria-rowcount') !== UMS.hits + 1) out.push('aria-rowcount ' + t.getAttribute('aria-rowcount') + ' bei ' + UMS.hits + ' Treffern');
  const drawn = [...t.querySelectorAll('#ums-rows > tr')], at = drawn.map(r => +r.dataset.i), wr = w.getBoundingClientRect();
  if (at.some((v, k) => k && v !== at[k - 1] + 1)) out.push('Zeilen nicht lückenlos: ' + at.slice(0, 8).join(','));
  drawn.forEach(r => { const i = +r.dataset.i, u = UV.rows.get(i), h = r.getBoundingClientRect().height;
    if (r.dataset.id && +r.getAttribute('aria-rowindex') !== i + 2) out.push('Zeile ' + i + ' mit aria-rowindex ' + r.getAttribute('aria-rowindex'));
    if (r.dataset.id && (!u || +r.dataset.id !== u.id)) out.push('Zeile ' + i + ' zeigt ' + r.dataset.id + ' statt ' + (u ? u.id : '–'));
    else if (!r.dataset.id && u) out.push('Zeile ' + i + ' wartet, obwohl geladen');
    else if (r.dataset.id && UV.h && Math.abs(h - UV.h) > 0.6) out.push('Zeile ' + i + ' ' + Math.round(h * 10) / 10 + ' px hoch statt ' + Math.round(UV.h * 10) / 10); });
  const lo = Math.max(wr.top + t.tHead.offsetHeight, 0), hi = Math.min(wr.bottom, innerHeight), a = drawn[0], z = drawn[drawn.length - 1];
  if (UMS.hits && hi - lo > 40 && (!a || (+a.dataset.i > 0 && a.getBoundingClientRect().top > lo + 1) || (+z.dataset.i < UMS.hits - 1 && z.getBoundingClientRect().bottom < hi - 1)))
    out.push('Zeilen im Blick nicht gezeichnet: ' + (a ? a.dataset.i + '–' + z.dataset.i : 'keine') + ' bei ' + Math.round(lo) + '–' + Math.round(hi) + ' px');
  // every cell in the text's own colour, the purpose too (it was grey) -- grey only a pending row
  const hue = (r, k) => { const c = r && r.querySelector('td.c-' + k); return c ? getComputedStyle(c).color : null; };
  const plain = drawn.find(r => r.dataset.id && !r.classList.contains('pending')), pend = drawn.find(r => r.dataset.id && r.classList.contains('pending')), base = hue(plain, 'date');
  if (base) ['entity', 'account', 'name', 'purpose', 'booking_text', 'e2e', 'comment', 'category'].forEach(k => { const v = hue(plain, k); if (v && v !== base) out.push('Spalte ' + k + ' in ' + v + ' statt ' + base); });
  if (base && pend && hue(pend, 'purpose') === base) out.push('vorgemerkte Zeile ' + pend.dataset.id + ' nicht grau');
  return out.slice(0, 4); })()"""

# Konten & Regeln → "Empfohlene Kategorien", open: as wide as its rows need, up to the whole card -- all of your categories, one
# below the other (no "und 2 weitere"; a folder for what is in it), a name onto a second line only once it fills the card (it
# stopped at 780 px, they ran over three lines), never beside the card; a section's words a readable line (100 characters; the
# short card has no sections any more)
KB_TABLE = r"""(() => { const t = document.querySelector('details.kb[open] .kb-table'); if (!t || !t.getClientRects().length) return [];
  const card = t.closest('details.kb'), cs = getComputedStyle(card), room = card.clientWidth - parseFloat(cs.paddingLeft) - parseFloat(cs.paddingRight), w = t.getBoundingClientRect().width, out = [];
  if (w > room + 0.5 || card.scrollWidth > card.clientWidth + 1) out.push('breiter als die Karte: ' + Math.round(w) + ' px bei ' + Math.round(room) + ' px');
  const lines = el => { const r = document.createRange(); r.selectNodeContents(el); return new Set([...r.getClientRects()].filter(x => x.width > 0).map(x => Math.round(x.top))).size; };
  const ok = [...t.querySelectorAll('tbody tr.kb-ok')], names = ok.flatMap(r => [...r.cells[3].children]), two = names.filter(e => lines(e) > 1);          // (Bei dir: after Bedarf)
  if (two.length && w < room - 1) out.push('umbrochen bei freiem Platz (' + Math.round(w) + ' von ' + Math.round(room) + ' px): ' + two[0].textContent.trim().slice(0, 60));
  ok.forEach(r => { const ns = [...r.cells[3].children], tx = ns.map(e => e.textContent);
    if (!ns.length || r.cells[3].textContent !== tx.join('') || new Set(tx).size < tx.length || /weitere|more/.test(r.cells[3].textContent)) out.push('nicht jede Kategorie einzeln: ' + r.cells[3].textContent.slice(0, 60));
    else if (ns.some((e, i) => i && e.getBoundingClientRect().top < ns[i - 1].getBoundingClientRect().bottom - 0.5)) out.push('Kategorien nebeneinander: ' + tx.slice(0, 2).join(', ').slice(0, 60)); });
  const h = t.querySelector('tr.kb-sec .kb-h');
  if (h) { const s = document.createElement('span'); s.style.cssText = 'position:absolute; white-space:nowrap; visibility:hidden'; s.textContent = '0'.repeat(100); h.appendChild(s);
    const ch100 = s.getBoundingClientRect().width; s.remove();
    t.querySelectorAll('tr.kb-sec .kb-h').forEach(e => { if (e.getBoundingClientRect().width > ch100 + 1) out.push('Abschnittstext breiter als 100 Zeichen: ' + Math.round(e.getBoundingClientRect().width) + ' px'); }); }
  return out.slice(0, 3); })()"""

FILTER_SAYS = r"""(k => {
  const d = document.getElementById(k), v = (d.querySelector('.fpop-v') || d.querySelector('summary')).textContent.trim();          // ("Spalten" names itself, no value)
  if (k === 'kz-f-areas') {
    const bs = [...d.querySelectorAll('input[data-area]')], on = bs.filter(b => b.checked), nm = b => b.closest('label').textContent.trim();
    const ok = on.length === bs.length ? v === t('kz_f_bereiche_alle') : on.length === 1 ? v === nm(on[0]) : on.length === 2 ? on.every(b => v.includes(nm(b)))
      : v.includes(String(on.length)) && v.includes(String(bs.length));
    return ok ? '' : '„' + v + '“ bei ' + on.length + ' von ' + bs.length;
  }
  if (k === 'kz-f-period') {
    const f = d.querySelector('#kz-von').value, e = d.querySelector('#kz-bis').value, y = f.slice(0, 4);
    const ok = !f && !e ? v === t('kz_f_alle_jahre') : /-01-01$/.test(f) && e === y + '-12-31' ? v === y : [f, e].filter(Boolean).every(x => v.includes(FD(x)));
    return ok ? '' : '„' + v + '“ bei ' + f + ' – ' + e;
  }
  if (k === 'uf-f-cols') {          // Umsätze & Belege: the columns -- Datum, Name, Betrag ticked and fixed; those ticked kept on this device
    const bs = [...d.querySelectorAll('input[data-col]')], on = bs.filter(b => b.checked).map(b => b.dataset.col), fixed = bs.filter(b => b.disabled).map(b => b.dataset.col);
    if (fixed.join() !== 'date,name,amount' || !fixed.every(c => on.includes(c))) return 'fest: ' + fixed.join(', ') + ', angehakt: ' + on.join(', ');
    const kept = UMS_COLS.filter(c => umsColChosen(c, umsColState())).map(c => c.k);
    return kept.join() === on.join() ? '' : 'angehakt ' + on.join(', ') + ', gemerkt ' + kept.join(', ');
  }
  if (k === 'uf-f-qopt') {          // Umsätze & Belege: the search's options -- "Alle Felder" alone or the fields ticked (never all of them), as chosen;
    // the switches as chosen; the button tinted with an option set, its name what holds
    const bs = [...d.querySelectorAll('input[data-qin]')], all = bs.find(b => !b.dataset.qin), on = bs.filter(b => b.dataset.qin && b.checked).map(b => b.dataset.qin);
    const sw = ['any', 'whole', 'not'].filter(i => d.querySelector('#ufq-' + i).checked), qin = S.uf.qin || [], nm = d.querySelector('summary').getAttribute('aria-label') || '';
    const label = x => d.querySelector('input[data-qin="' + x + '"]').closest('label').textContent.trim(), bad = [];
    if (all.checked === !!on.length) bad.push((all.checked ? 'Alle Felder und ' : 'weder Alle Felder noch ') + 'Felder angehakt: ' + on.join(', '));
    if (on.length === bs.length - 1) bad.push('alle Felder einzeln angehakt');
    if (on.join() !== qin.join()) bad.push('angehakt ' + on.join(', ') + ', gewählt ' + qin.join(', '));
    if (sw.join() !== ['any', 'whole', 'not'].filter(i => S.uf['q' + i]).join()) bad.push('Schalter ' + sw.join(', '));
    if (d.classList.contains('set') !== !!(on.length || sw.length)) bad.push(d.classList.contains('set') ? 'getönt ohne Option' : 'nicht getönt bei ' + [...on, ...sw].join(', '));
    if (!nm.startsWith(t('uf_q_optionen') + ': ') || !(on.length ? on.every(x => nm.includes(label(x))) : nm.includes(t('uf_q_alle_felder'))) || sw.some(i => !nm.includes(t('uf_q_' + i)))) bad.push('Name „' + nm + '“');
    return bad.join('; ');
  }
  if (k === 'uf-f-period') {          // Umsätze & Belege: the same period, from its own fields
    const f = d.querySelector('#uf-von').value, e = d.querySelector('#uf-bis').value, y = f.slice(0, 4);
    const ago = new Date(); ago.setFullYear(ago.getFullYear() - 1); ago.setDate(ago.getDate() + 1);          // (12M: from the day after today a year ago, open)
    const twelve = !e && f === [ago.getFullYear(), ago.getMonth() + 1, ago.getDate()].map(n => String(n).padStart(2, '0')).join('-');
    const ok = !f && !e ? v === t('kz_f_alle_jahre') : twelve ? v === t('letzte_12_monate') : /-01-01$/.test(f) && e === y + '-12-31' ? v === y : [f, e].filter(Boolean).every(x => v.includes(FD(x)));
    const marked = [...d.querySelectorAll('.uf-years button.on')].map(b => b.dataset.y), want = twelve ? ['12m'] : !f && !e ? [''] : /-01-01$/.test(f) && e === y + '-12-31' && d.querySelector('.uf-years button[data-y="' + y + '"]') ? [y] : [];
    if (marked.join() !== want.join()) return 'markiert ' + (marked.join() || 'nichts') + ' statt ' + (want.join() || 'nichts') + ' bei ' + f + ' – ' + e;
    const ys = [...d.querySelectorAll('.uf-years button')].map(b => b.dataset.y), now = String(new Date().getFullYear());
    if (ys.slice(0, 2).join() !== ',12m' || ys.length > 8 || ys.slice(2).some((x, i) => x > now || (i && x >= ys[i + 1]))) return 'Vorauswahl ' + ys.join(' ');
    return ok ? '' : '„' + v + '“ bei ' + f + ' – ' + e;
  }
  if (k === 'uf-f-kats') {          // ... the categories: all, the one, how many -- "ohne Kategorie" named when only those count
    const only = d.querySelector('#uf-ok').checked, ks = S.uf.kats || [], n = ks.length, lc = s => s.toLowerCase();
    // (one: its path, or shorter -- its name with those of its parents that tell it from every other category, in their order)
    const w = v.split(' · ')[0], ps = w.split(' › ').filter(x => x !== '…');
    const reads = p => { const q = String(p).split(' / '); let i = 0; for (const x of q.slice(0, -1)) if (i < ps.length - 1 && x === ps[i]) i++; return i === ps.length - 1 && q[q.length - 1] === ps[i]; };
    const one = n === 1 && reads(ks[0]) && (w === CP(ks[0]) || !S.KATS.some(k => !k.group && k.path !== ks[0] && reads(k.path)));
    const ok = (!only || lc(v).includes(lc(t('ohne_kategorie_2')))) && (!n ? only || v === t('uf_alle_kats_k') : n === 1 && !S.uf.katsLabel ? one : v.includes(String(n)));
    return ok ? '' : '„' + v + '“ bei ' + (only ? 'nur ohne, ' : '') + n + ' Kategorien';
  }
  // the amount (both pages): from .. to with the sign, on its button -- all on one side of 0: expenses or income and the amounts
  // without their sign (the limit at 0 not named), else the limits as they are; nothing: all amounts. The side marked is the one
  // the limits keep to ("Alle": both)
  const p = k.slice(0, 2), lo = parseFloat(d.querySelector('#' + p + '-min').value), hi = parseFloat(d.querySelector('#' + p + '-max').value);
  const on = d.querySelector('.amt-dir button.on'), dir = on ? on.dataset.dir : null, fmt = x => x % 1 ? F(x) : F0(x);
  if (isFinite(lo) && isFinite(hi) && lo > hi) return 'Felder nicht getauscht: ' + lo + ' > ' + hi;
  const aus = isFinite(hi) && hi <= 0, ein = isFinite(lo) && lo >= 0, side = aus && !ein ? 'aus' : ein && !aus ? 'ein' : '';
  if (dir !== side) return 'markiert ' + dir + ' statt ' + side + ' bei ' + lo + ' – ' + hi;
  const want = side === 'aus' ? [t('ausgaben'), hi < 0 ? fmt(-hi) : '', isFinite(lo) ? fmt(-lo) + ' €' : '']
    : side === 'ein' ? [t('einnahmen'), lo > 0 ? fmt(lo) : '', isFinite(hi) ? fmt(hi) + ' €' : '']
    : [isFinite(lo) ? fmt(lo) : '', isFinite(hi) ? fmt(hi) + ' €' : ''];
  const no = side ? [t(side === 'aus' ? 'einnahmen' : 'ausgaben'), '-'] : [t('ausgaben'), t('einnahmen')];
  const lc = x => x.toLowerCase(), w = want.filter(Boolean);
  const ok = w.length ? w.every(x => lc(v).includes(lc(x))) && !no.some(x => lc(v).includes(lc(x))) : v === t('kz_f_alle_betraege');
  return ok ? '' : '„' + v + '“ bei ' + [side || 'beide', lo, hi].join(' ');
})"""
# a point on the marked shape of a chart, from its box's top left (the middle of a ring's part lies in the ring's hole, that of
# a bar under its label): where a user clicks it; null: none found. A whole pixel whose neighbours one pixel away hit the shape
# too -- WebKit taps on whole pixels, so a point half a pixel inside a hairline band (a small amount beside a big one in the flow
# chart) was tapped on the band next to it; a user taps such an item's name (a night's click path, iPhone, WebKit: 3.17.96)
POINT = r"""(() => {
  const el = document.querySelector('[data-cp]'); if (!el) return null;
  const r = el.getBoundingClientRect(), f = [0.5, 0.25, 0.75, 0.12, 0.88];
  const on = (x, y) => { const e = document.elementFromPoint(x, y); return !!e && (e === el || el.contains(e)); };
  for (const b of f) for (const a of f) { const x = Math.round(r.left + r.width * a), y = Math.round(r.top + r.height * b);
    if (on(x, y) && on(x - 1, y) && on(x + 1, y) && on(x, y - 1) && on(x, y + 1)) return {x: x - r.left, y: y - r.top}; }
  return null;
})()"""
# by touch: the first tap on a month or a cell of the cash flow's charts has shown its numbers, the next one acts (app.js: CF.armed)
# the last question of the chat with the time it was sent (on hovering), its answer with when it ran under it
WHEN = ("(q => !!q && /^\\d{4}-\\d\\d-\\d\\d \\d\\d:\\d\\d:\\d\\d$/.test(AS.msgs[AS.msgs.length - 2].at || '') && !!q.title"
        " && /\\d\\d:\\d\\d/.test((document.querySelector('#as-body .as-msg:last-child .as-meta') || {}).innerText || ''))"
        "(document.querySelector('#as-body .as-msg.me:nth-last-child(2)'))")
ARMED = "typeof CF !== 'undefined' && !!CF.armed && !document.querySelector('#drawer').classList.contains('open')"
TIP_SHOWN = "(() => { const b = document.querySelector('#cf-tip'); return !!b && !b.classList.contains('hidden') && b.textContent.trim() !== ''; })()"
# a reference clicked: what it points to is marked, in view -- or Kontor says that the place is no longer on the page
# Bilanz, Cashflow, Planung: the running month's head shows the day its figures stand at (never after the figures' own day), its
# tooltip "Ist bis …"; no other column shows a day; a plan column's tooltip says "Plan"
# the chart above the transactions where accounts begin: each dashed line on a day the service names, its name in the picture, no name
# over another
UC_BEGINS = r"""(() => { const g = document.querySelector('#main #uc-svg'); if (!g || !UC.geo || !UC.data || !g.getClientRects().length) return [];
  const out = [], s = g.getBoundingClientRect(), days = UC.geo.begins.map(b => UC.geo.x(b.d)), r = [...g.querySelectorAll('.uc-beg-t')].map(x => [x.textContent, x.getBoundingClientRect()]);
  if (Math.abs(UC.geo.W - s.width) > 2) return [];          // (its width changing just now: drawn anew in the next frame)
  for (const l of g.querySelectorAll('.uc-beg')) if (!days.some(d => Math.abs(d - l.getAttribute('x1')) < 0.2)) out.push('Linie ohne beginnendes Konto');
  r.forEach(([n, a], i) => { if (a.left < s.left - 1 || a.right > s.right + 1) out.push('„' + n + '“ außerhalb des Diagramms');
    r.forEach(([m, b], k) => { if (k > i && a.left < b.right && b.left < a.right && a.top < b.bottom - 1 && b.top < a.bottom - 1) out.push('„' + n + '“ über „' + m + '“'); }); });
  return out; })()"""
# the first years of a property: every column in the picture (on two or three lines where the card is narrow), each figure under its
# heading; only figures wider than a quarter of the iPhone may still scroll
IM_YEARS = r"""(() => { const t = document.querySelector('#main .im-years'), w = t && t.closest('.wrap'); if (!w || !w.clientWidth) return [];
  const out = [], long = [...t.querySelectorAll('tbody td.num')].some(c => c.textContent.trim().length > 10), at = c => c.getBoundingClientRect().right;
  if (w.scrollWidth > w.clientWidth + 1 && !long) out.push('scrollt seitlich: ' + w.scrollWidth + ' statt ' + w.clientWidth + ' px (' + t.className + ')');
  [...t.tBodies[0].rows].forEach(r => { const i = [...r.cells].findIndex((c, k) => Math.abs(at(c) - at(t.tHead.rows[0].cells[k])) > 1.5); if (i >= 0) out.push('Spalte ' + i + ' nicht unter ihrem Kopf'); });
  return out; })()"""
# a property's page: what it brings stands above its tabs wherever its account has a column -- none without --, the tiles of
# Vermögensaufbau and Cashflow the very cells of tab Rechnung where that table is in view, nothing beyond the page's edge
IM_SUM = r"""(() => { const out = [], m = document.querySelector('#main'); if (S.tab !== 'properties' || !S.sub || /^(account|investment):/.test(S.sub) || !m.querySelector('.im-set')) return out;
  const box = m.querySelector('.im-sum'), d = immoData(S.sub), A = d && d.account, C = (A && A.columns) || [];
  if (!!box !== !!C.length) out.push(box ? 'Kennzahlen ohne Spalte der Rechnung' : 'Rechnung mit Spalten, aber keine Kennzahlen');
  if (!box) return out;
  const c = C.find(x => x.kind === 'total') || C.find(x => x.kind === 'todate') || C.find(x => x.kind === 'plan') || C[C.length - 1];
  const tile = k => { const e = box.querySelector('.k[data-k="' + k + '"] .v'); return e ? e.textContent : null; };
  const tb = m.querySelector('[data-ex="properties.account"] table.iy');
  if (tb && tb.tHead.rows[0].cells.length === C.length + 1) for (const k of ['wealth_build', 'cashflow']) {
    const r = [...tb.tBodies[0].rows].find(r => !r.classList.contains('sec') && r.cells[0].textContent.trim() === t('iy_' + k));
    const cell = r ? r.cells[C.indexOf(c) + 1].textContent : null, want = cell === null ? null : /\d/.test(cell) ? cell + ' €' : cell;
    if (want !== null && tile(k) !== want) out.push(k + ': ' + tile(k) + ' statt ' + want); }
  if (box.getBoundingClientRect().right > innerWidth + 1) out.push('breiter als die Seite');
  return out; })()"""
# Auto bookings: a loan's or participation's many bookings in one row that unfolds -- its sum that of the ticked ones (none ticked: of
# all), its box what theirs say, folded as its triangle tells; a mirrored or counter booking never folded away
# where a category lies: one drawn with its place (.cp, web/app.js katHTML) shows parents as katLevels allows -- the fewest that tell
# it from the others, or more of them --, and one below another category never its name alone
CAT_AT = r"""(() => { const out = [];
  for (const e of document.querySelectorAll('.cp')) {
    if (!e.getClientRects().length) continue;
    const is = [...e.querySelectorAll('.cp-at i')], end = e.querySelector('.cp-n'); if (!end) { out.push('ohne Namen: ' + e.textContent); continue; }
    const path = [...is.map(i => i.firstChild ? i.firstChild.nodeValue : ''), end.textContent].join(' / '), kept = is.map((i, k) => i.classList.contains('x') ? -1 : k).filter(k => k >= 0);
    if (!(S.KATS || []).some(k => k.path === path)) continue;          // (one MoneyMoney has no longer: as it was written)
    const levels = katLevels(path);
    if (!levels.some(l => l.length === kept.length && l.every((x, j) => x === kept[j]))) out.push(path + ' zeigt ' + JSON.stringify(kept) + ', möglich ' + JSON.stringify(levels));
    if (is.length && !kept.length) out.push(path + ' ohne Ort');
  }
  return out; })()"""
BK_GROUPS = r"""(() => { const out = [], num = s => +(LANG === 'en' ? s.replace(/,/g, '') : s.replace(/\./g, '').replace(',', '.')).replace('\u2212', '-').replace(/[^\d.-]/g, '');
  for (const t of document.querySelectorAll('#main .bk-table')) for (const g of t.querySelectorAll('tr.bk-g')) {
    const rows = [...t.querySelectorAll('tr[data-in]')].filter(r => r.dataset.in === g.dataset.group), d = g.querySelector('.disc'), open = d.getAttribute('aria-expanded') === 'true', name = d.getAttribute('aria-label');
    if (rows.length < BK_GROUP) out.push(name + ': nur ' + rows.length + ' Buchungen');
    if (rows.some(r => r.hidden === open)) out.push(name + ': Dreieck und Zeilen passen nicht');
    if (!/\|(loan|value)\|/.test(g.dataset.group)) out.push(name + ': falsche Art zusammengefasst');
    const on = rows.filter(r => !r.classList.contains('off')), of = on.length ? on : rows, sum = of.reduce((a, r) => a + num((r.querySelector('.num .v') || r.querySelector('.num')).textContent), 0), said = num(g.querySelector('.num').textContent);
    if (Math.abs(sum - said) > 0.005) out.push(name + ': Summe ' + said + ' statt ' + sum.toFixed(2));
    const c = g.querySelector('.bk-gon'), xs = rows.map(r => r.querySelector('.bk-on')).filter(x => x && !x.disabled), n = xs.filter(x => x.checked).length;
    if (c && (c.checked !== (n > 0 && n === xs.length) || c.indeterminate !== (n > 0 && n < xs.length))) out.push(name + ': Häkchen passt nicht (' + n + ' von ' + xs.length + ')');
  }
  return out; })()"""
# Cashflow, Planung: a year's sum is told from a month in every row -- main rows and results too, not only in their parts (whose ground
# was the only one that let the year's through): each of its cells a step stronger than the month's of the same row and kind, its
# figure as heavy as the month's; and a row grey in its months (categories, free cash flow, balances) grey in every column
YEAR_GROUND = r"""(() => { const tb = document.querySelector('#main table.cf-tbl:not(.cf-names)'); if (!tb || document.querySelector('#main .loading')) return [];
  const heads = [...tb.querySelectorAll('thead th[data-key]')], out = [], dark = document.documentElement.dataset.theme !== 'light';
  const lum = e => { const c = getComputedStyle(e).backgroundColor, n = (c.match(/[\d.]+/g) || []).map(Number), k = /^color/.test(c) ? 255 : 1; return n.length === 4 && n[3] < 1 ? null : (n[0] * .299 + n[1] * .587 + n[2] * .114) * k; };
  const grey = e => { const c = getComputedStyle(e).color, n = (c.match(/[\d.]+/g) || []).map(Number), k = /^color/.test(c) ? 255 : 1; return Math.max(n[0], n[1], n[2]) * k - Math.min(n[0], n[1], n[2]) * k < 60; };
  const rows = [...tb.tBodies[0].rows].filter(r => r.cells.length > heads.length && r.offsetParent), cols = heads.map((h, i) => h.classList.contains('year') ? i : -1).filter(i => i >= 0).slice(-3);
  for (const r of rows.slice(0, 80)) {
    const name = r.cells[0].textContent.trim().slice(0, 30), td = i => r.cells[i + 1], plan = i => td(i).classList.contains('plan');
    for (const y of cols) {
      let m = y - 1; while (m >= 0 && (heads[m].classList.contains('year') || plan(m) !== plan(y))) m--;
      if (m < 0 || td(y).classList.contains('warn') || td(m).classList.contains('warn')) continue;
      const a = lum(td(y)), b = lum(td(m));
      if (a == null || b == null || (dark ? a - b : b - a) < 5) out.push(name + ', ' + heads[y].dataset.key + ': Grund ' + a + ' neben ' + b);
      if (getComputedStyle(td(y)).fontWeight !== getComputedStyle(td(m)).fontWeight) out.push(name + ', ' + heads[y].dataset.key + ': Schrift ' + getComputedStyle(td(y)).fontWeight + ' neben ' + getComputedStyle(td(m)).fontWeight);
    }
    if (r.matches('.det, .cf-cat, .fcf, .bal')) for (const c of [...r.cells].slice(1, heads.length + 1)) if (!grey(c)) { out.push(name + ': farbig in ' + heads[c.cellIndex - 1].dataset.key); break; }
  }
  return out; })()"""
DAY_HEAD = r"""(() => { const D = typeof B === 'function' ? B() : null, ths = [...document.querySelectorAll('#main .bil-tbl thead th[data-key], #main table.cf-tbl thead th[data-key]')];
  if (!D || !D.actual_until || !ths.length || document.querySelector('#main .loading')) return [];
  const out = [], day = standDay(D), today = String(D.today || '').slice(0, 10);
  if (day && today && day > today) out.push('Stand ' + day + ' nach dem Tag der Zahlen ' + today);
  for (const th of ths) {
    const k = th.dataset.key, txt = th.textContent.trim();
    if (k === D.actual_until) {
      const own = day && day.slice(0, 7) === k;          // nothing read in this month yet: its name, never the day of a month before
      if (txt !== (own ? FDS(day) : ML(k)) || (day && !th.title.startsWith(t(own ? 'ist_bis' : 'ist_noch', FDS(day))))) out.push(k + ': „' + txt + '“ · ' + th.title.slice(0, 80));
    } else if (/^\d\d[./]\d\d[./]\d\d$/.test(txt)) out.push(k + ' zeigt einen Tag: ' + txt);
    else if (th.classList.contains('plan') && !th.title.startsWith(t('plan'))) out.push(k + ' (Plan): ' + th.title.slice(0, 80));
    else if (day && k === D.actual_until.slice(0, 4) && !th.title.includes(FDS(day))) out.push(k + ' ohne Stand: ' + th.title.slice(0, 80));
  }
  // a year's sum only where it adds something up: a year of one month has none, every other year has its one, after its last month
  if (S.mode !== 'years' && document.querySelector('#main table.cf-tbl')) {
    const ks = ths.map(th => th.dataset.key), ys = [...new Set(ks.map(k => k.slice(0, 4)))];
    for (const y of ys) {
      const ms = new Set(ks.filter(k => k.length > 4 && k.startsWith(y)).map(k => k.slice(0, 7))).size, at = ks.indexOf(y), n = ks.filter(k => k === y).length;
      if (n !== (ms > 1 ? 1 : 0) || (n && !(ks[at - 1] || '').startsWith(y + '-')) || (n && (ks[at + 1] || '').startsWith(y))) out.push('Summe ' + y + ': ' + n + '-mal bei ' + ms + ' Monaten');
    }
  }
  // whatever day the banks were last fetched -- in this month, on the last day of the one before, long ago --, a month's head is never
  // a day of another month, and the plan's line of today stands between the month before and the end of this one
  const keep = S.STATUS, now = D.actual_until, back = n => { const x = new Date(Date.UTC(+now.slice(0, 4), +now.slice(5) - 1, 1 - n)); return x.toISOString().slice(0, 10); };
  try {
    for (const on of [now + '-01', back(1), back(2), back(40), back(400)]) {
      S.STATUS = {...keep, moneymoney: {...((keep || {}).moneymoney || {}), as_of: on + ' 09:00', bank_fetch: {newest: on + ' 08:00'}}};
      for (const stocks of [true, false]) {
        const box = document.createElement('table'); box.innerHTML = thead('', cols(D, stocks));
        const th = box.querySelector('th[data-key="' + now + '"]'); if (!th) continue;          // (years only: no month)
        const want = on.slice(0, 7) === now ? [FDS(on), t('ist_bis', FDS(on))] : [ML(now), t('ist_noch', FDS(on))];
        if (th.textContent !== want[0] || th.title !== want[1]) out.push(now + ', Abruf ' + on + ': „' + th.textContent + '“ · ' + th.title.slice(0, 80));
      }
      const p = ploData(D), last = p && p.ist - 2, at = p && p.now.at - last;
      if (p && last >= 0 && !(at > 0 && at < 1 && (on < now ? at < 0.1 : true))) out.push('Ausblick, Abruf ' + on + ': heute bei ' + at.toFixed(2) + ' des Monats');
    }
  } finally { S.STATUS = keep; }
  const at = ths.findIndex(th => th.dataset.key === D.plan_running);          // the running month as planned: right beside what is booked of it
  if (at >= 0 && (at === 0 || ths[at - 1].dataset.key !== D.actual_until || !ths[at].classList.contains('plan'))) out.push(D.plan_running + ' nicht neben ' + D.actual_until);
  return out; })()"""
# Cashflow, Planung: the ✱ at the change in cash and in net worth stands exactly where the column's differences to the balance sheet
# do not add up to nothing (money on its way within a year, +100 then −100: none) -- as the cells' columns are drawn (cols())
# Kategorisieren (Offen, Auffällig): the head line of a group of one transaction opens that one in the side panel -- its name the stop for
# the keyboard, the hand on the line, no look of a link; a group of more opens nothing from its head (its rows do)
KZ_ONE = r"""[...document.querySelectorAll('#main .kz-head')].map(h => { const box = h.closest('.kz-group, .kd-group, .kp-group'); if (!box || typeof KZ !== 'object') return null;
    const all = box.classList.contains('kd-group') ? (KZ.d || {}).groups : box.classList.contains('kp-group') ? ((KZ.d || {}).payments || []).map(f => ({...f, ids: f.ids.concat(0)})) : (KZ.open || {}).groups, g = (all || []).find(x => x.key === box.dataset.key); if (!g) return null;
    const one = g.ids.length === 1, b = h.querySelector('.kz-hname'), cs = getComputedStyle(h);
    const bad = one !== h.hasAttribute('data-id') || one && (h.dataset.id !== String(g.ids[0]) || !b || b.tabIndex !== 0 || b.getAttribute('role') !== 'button' || cs.cursor !== 'pointer'
      || getComputedStyle(b).textDecorationLine !== 'none' || cs.textDecorationLine !== 'none');
    return bad ? (g.name || '?').slice(0, 30) + ': ' + g.ids.length + ' Umsätze, Kopfzeile ' + (h.dataset.id ? 'öffnet ' + h.dataset.id : 'öffnet nichts') : null; }).filter(Boolean)"""
CF_MARKS = r"""(() => { const D = typeof B === 'function' ? B() : null, tb = document.querySelector('#main table.cf-tbl:not(.cf-names)');
  if (!D || !tb || !D.cashflow || typeof cols !== 'function' || document.querySelector('#main .loading')) return [];
  const u = D.cashflow.reconciliation || {}, C = cols(), out = [];
  for (const [tog, val] of [['t:bank', 'diff_cash'], ['t:nv', 'unexplained']]) {
    const tr = tb.querySelector('tr[data-tog="' + tog + '"]'); if (!tr || tr.cells.length <= C.length) continue;          // (a column of room may stand at the end: snap-pad)
    C.forEach((c, i) => {
      const ms = c.plan || c.mixed ? [] : c.months.filter(m => m <= D.actual_until), whole = ms.length && ms.every(m => u[m]);
      const s = whole ? ms.reduce((a, m) => a + u[m][val], 0) : 0, mark = !!tr.cells[i + 1].querySelector('.off-mark');
      if (mark !== (!!whole && Math.abs(s) >= 0.005)) out.push(tog + ' ' + c.key + ': ✱ ' + (mark ? 'bei' : 'fehlt bei') + ' Summe ' + s.toFixed(2));
    });
  }
  return out; })()"""
MARKED = "[...document.querySelectorAll('.as-mark')].some(e => { const r = e.getBoundingClientRect(); return r.height > 0 && r.bottom > 0 && r.top < innerHeight; })"
# an element standing still in the window: the same place two frames apart, inside it (a press at a point measured before)
STILL = """sel => new Promise(ok => { const at = () => { const e = document.querySelector(sel); return e ? e.getBoundingClientRect() : null; }, a = at();
    requestAnimationFrame(() => requestAnimationFrame(() => { const b = at();
        ok(!!a && !!b && a.left === b.left && a.top === b.top && b.left >= 0 && b.right <= innerWidth && b.top >= 0 && b.bottom <= innerHeight); })); })"""
# Kategorisieren's filters (area, amount from .. to, how likely): a row of a group they no longer show is not on the page
KZ_FILTERS = "JSON.stringify([KZ.area, KZ.min, KZ.max, KZ.level])"
NOT_FOUND = "(() => { const b = document.querySelector('#toast'); return !!b && !b.classList.contains('hidden') && b.textContent === t('ki_ref_nicht_gefunden'); })()"
DRAWER_READY = "document.querySelector('#drawer').classList.contains('open') && !document.querySelector('#drawer .spin') && !document.querySelector('#drawer').textContent.includes(t('wird_geladen'))"
# an element a click reaches: what lies at its left middle belongs to it (not under the side window, a bar or another layer)
REACHED = """p => { const el = document.querySelector(p); if (!el) return false;
    const r = el.getBoundingClientRect(), h = document.elementFromPoint(r.left + Math.min(8, r.width / 2), r.top + r.height / 2); return !!h && el.contains(h); }"""
# links into the help on the page that lead where the "?" beside its title leads (a warning may link on to its explanation)
SAME_HELP = r"""(() => {
  const q = document.querySelector('#page-title .page-hq[data-help]'); if (!q) return [];
  return [...document.querySelectorAll('#main a[href^="#help/"]')].filter(a => a.getAttribute('href') === '#help/' + q.dataset.help && !a.closest('.warn'))
    .map(a => location.hash + ' ' + ((a.closest('[data-ex]') || {}).dataset || {}).ex);
})()"""
SNAP = r"""(root => {
  const box = document.querySelector(root); if (!box) return null;
  // (seen: also not in a folded <details> -- Chromium keeps its contents' boxes, only checkVisibility() knows: 3.17.80)
  const vis = el => el.getClientRects().length > 0 && getComputedStyle(el).visibility !== 'hidden' && (!el.checkVisibility || el.checkVisibility());
  const who = el => el.id ? '#' + el.id : el.tagName.toLowerCase() + Object.entries(el.dataset).filter(([k]) => k !== 'cp' && k !== 'cftip').map(([k, v]) => `[${k}=${v}]`).join('') + (el instanceof SVGElement ? '' : ' „' + (el.textContent || '').trim().slice(0, 24) + '“');          // (a chart's part: its label is drawn by the chart, now or a moment later)
  // the page's own state: what stands in a folded section (<details>) is none of it -- Kontor folds them again when another page
  // was open in between (KEEP_OPEN: "folded sections open only while the same page is drawn again"); the side window's are compared (open)
  const page = el => root !== '#main' || !el.closest('details');
  // (a count in brackets is the data's, not the view's: it moves with what was entered meanwhile -- "Offen (1)" once a hold or
  // MoneyMoney's answer took it: night of 3.18.261)
  const on = [...box.querySelectorAll('button.on, [aria-pressed="true"], [aria-selected="true"], input[type="checkbox"]:checked, input[type="radio"]:checked')].filter(vis).filter(page).map(el => who(el).replace(/\s*\(\d+\)/g, ''));
  // (Umsätze & Belege draws only the rows about the view, more or fewer as it was scrolled before -- umsVirt; the list is as long as
  // all it holds: 854767259 found 55 drawn where 35 had been, the same list at the same place)
  const list = box.querySelector('#ums-table');
  const rows = [...box.querySelectorAll('tr')].filter(r => !r.closest('#ums-rows')).filter(vis).filter(page).length + (list ? +list.getAttribute('aria-rowcount') || 0 : 0);
  const open = root === '#drawer' ? [...box.querySelectorAll('details[open]')].map(who) : [];
  // what stands in the middle of the window (the same view, also when pictures above it got their height a moment later)
  const m = box.getBoundingClientRect(), mid = document.elementFromPoint(m.left + m.width / 2, innerHeight / 2);
  return {on, rows, open, y: Math.round(root === '#main' ? pageY() : box.scrollTop), mid: mid && box.contains(mid) ? who(mid) : '', title: (document.querySelector(root === '#drawer' ? '#drawer h2' : '#page-title') || {}).textContent || ''};
})"""

# layout of what is on screen now: sideways, outside the window, cut off, spilling, covered
LAYOUT = r"""(() => {
  const out = {wide: null, outside: [], cut: [], over: [], narrow: [], hand: [], ragged: [], offcenter: [], offpx: []};
  const de = document.documentElement, vw = de.clientWidth, vh = de.clientHeight;
  const CS = new Map(), cs = el => { let s = CS.get(el); if (!s) { s = getComputedStyle(el); CS.set(el, s); } return s; };
  const shown = el => el.checkVisibility ? el.checkVisibility({opacityProperty: true, visibilityProperty: true}) && el.getClientRects().length > 0 : el.getClientRects().length > 0;
  const name = el => el.tagName.toLowerCase() + (el.id ? '#' + el.id : '') + (typeof el.className === 'string' && el.className.trim() ? '.' + el.className.trim().split(/\s+/).filter(c => c !== 'on').slice(0, 2).join('.') : '');
  const desc = el => { const p = []; for (let a = el, i = 0; a && a !== document.body && i < 3; a = a.parentElement, i++) p.unshift(name(a)); return p.join(' › '); };
  const words = el => ((el.innerText || el.textContent || '') + '').trim().replace(/\s+/g, ' ').slice(0, 30);
  const clips = v => v === 'hidden' || v === 'clip', scrolls = v => v === 'auto' || v === 'scroll';
  const clear = c => !c || c === 'transparent' || /,\s*0\)$|\/\s*0\)$/.test(c);
  // 1. the page itself never scrolls sideways (wide tables scroll in their own box)
  if (de.scrollWidth > vw + 1) {
    const clipped = el => { for (let a = el.parentElement; a && a !== document.body; a = a.parentElement) { if (['auto', 'scroll', 'hidden', 'clip'].includes(cs(a).overflowX)) return true; } return false; };
    const wide = [...document.querySelectorAll('body *')].filter(el => shown(el) && el.getBoundingClientRect().right > vw + 1 && !clipped(el));
    out.wide = {scrollWidth: de.scrollWidth, width: vw, elements: [...new Set(wide.slice(-4).map(desc))]};
  }
  // 2. what opens above the page lies inside the window
  for (const el of document.querySelectorAll('#drawer.open, #ctx, .dlg, #assist.open, .as-pop, #cf-mpick, .side.open, #toast:not(.hidden)')) {
    if (!shown(el)) continue;
    const r = el.getBoundingClientRect();
    if (r.left < -1 || r.top < -1 || r.right > vw + 1 || r.bottom > vh + 1) out.outside.push(desc(el) + ' [' + [r.left, r.top, r.right, r.bottom].map(Math.round).join(', ') + ']');
  }
  // 3. a text cut off: it reaches beyond the box that clips it (no "…" drawn there) -- or beyond its button, chip or pill
  const range = document.createRange(), leaves = new Map(), done = new Set();
  const tw = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  for (let n; (n = tw.nextNode());) {
    const s0 = n.nodeValue; if (!s0 || !s0.trim()) continue;
    const p = n.parentElement;
    if (!p || p.closest('svg, script, style, textarea, select, noscript, template, [aria-hidden="true"], .sr-only') || !shown(p)) continue;
    range.selectNodeContents(n); const r = range.getBoundingClientRect();
    if (r.width < 2 || r.height < 2 || r.bottom < 0 || r.top > vh || r.right < 0 || r.left > vw) continue;          // out of view: not looked at
    if (!leaves.has(p)) leaves.set(p, r);
    if (done.has(p)) continue;
    const fs = parseFloat(cs(p).fontSize) || 13;
    const face = p.closest('button, .pill, .chip');          // (a face that clips its words: below, "…" allowed)
    // (so is a label inside the face that clips its own words -- the reference before the question: page, then "long label…")
    const inner = el => { for (let a = el; a && a !== face; a = a.parentElement) if (clips(cs(a).overflowX)) return true; return false; };
    if (face && !face.closest('svg') && face.clientWidth > 4 && !clips(cs(face).overflowX) && !inner(p)) {
      const b = face.getBoundingClientRect();
      if (r.left < b.left - 1 || r.right > b.right + 1) { done.add(p); out.cut.push('über den Rand: ' + desc(p) + ' „' + s0.trim().slice(0, 30) + '“'); continue; }
    }
    for (let a = p; a && a !== document.body && a !== de; a = a.parentElement) {
      const s = cs(a);
      if (scrolls(s.overflowX) || scrolls(s.overflowY)) break;                       // a box that scrolls: the rest can be reached
      const cx = clips(s.overflowX), cy = clips(s.overflowY);
      if (!cx && !cy) continue;
      if (a.clientWidth < 2 || a.clientHeight < 2) break;                          // folded away: hidden, not cut
      const b = a.getBoundingClientRect(), l = b.left + a.clientLeft, t = b.top + a.clientTop, rr = l + a.clientWidth, bb = t + a.clientHeight;
      if (!(r.right > l && r.left < rr && r.bottom > t && r.top < bb)) break;      // wholly outside its box: hidden on purpose
      const ell = s.textOverflow === 'ellipsis' || (s.webkitLineClamp && s.webkitLineClamp !== 'none');
      const outX = cx && (r.left < l - 1 || r.right > rr + 1), outY = cy && (r.top < t - fs * 0.3 || r.bottom > bb + fs * 0.3);
      if ((outX || outY) && !ell) { done.add(p); out.cut.push(desc(p) + ' „' + s0.trim().slice(0, 30) + '“'); }
      break;
    }
  }
  // 4. covered: something of the same layer lies on a control or a text (what opens above the page, the bar at the top, a column
  // or heading that stays and a tooltip lie above it on purpose)
  const LAYER = '#drawer, #ctx, #seek, .dlg-back, #assist, #toast, .side, .topbar, #find-bar, .as-pop, #cf-mpick, .fpop-p, [id$="-tip"], [role="tooltip"]';
  const LY = new Map(), layer = el => {
    if (LY.has(el)) return LY.get(el);
    let r = document.body;
    for (let a = el; a && a.nodeType === 1 && a !== document.body; a = a.parentElement) { const p = cs(a).position; if (p === 'fixed' || p === 'sticky' || a.matches(LAYER)) { r = a; break; } }
    LY.set(el, r); return r;
  };
  const paints = el => {
    if (el instanceof SVGElement || el.matches('img, canvas, video, input, select, textarea, button')) return true;
    const s = cs(el);
    if (s.backgroundImage !== 'none' || !clear(s.backgroundColor)) return true;
    if (['Top', 'Right', 'Bottom', 'Left'].some(k => parseFloat(s['border' + k + 'Width']) > 0 && s['border' + k + 'Style'] !== 'none' && !clear(s['border' + k + 'Color']))) return true;
    return [...el.childNodes].some(n => n.nodeType === 3 && n.nodeValue.trim());
  };
  // (a checkbox's or radio button's area to tap reaching into the text of its own label covers nothing: one control, a tap on
  // either sets it; a night, 3.17.148, when the iPhone gave it 44 x 44)
  const one = (box, e) => box.matches('input[type="checkbox"], input[type="radio"]') && [...(box.labels || [])].some(l => l.contains(e))
    && !e.matches('a, button, input, select, textarea, summary, [role="button"], [tabindex="0"]');
  const own = (el, top) => one(top, el) || one(el, top);
  // the box a control scrolls or is cut in (its nearest such ancestor): a point at its edge, within a pixel, is clipped away --
  // the browser rounds the edge it clips at to whole pixels, the edge it lays out at not (a night, 3.18.40: in the Mac app at a
  // height of 620 px the sidebar's menu scrolls, an entry's middle lay 0.05 px past its edge -- "under" the foot below it)
  // (a text: also the element it stands in -- a cell that cuts its text with "…" draws nothing of it past its own edge; the
  // text's range reaches on, under the next cell -- a night, 3.18.78: a bold name on the iPhone)
  // (such a box stands in another one, whose edge clips as well: thoughts in their own box, at the lower edge of the chat -- a night, 3.18.476)
  const rims = el => { const out = []; for (let a = el.parentElement; a && a !== document.body && a !== de; a = a.parentElement) {
    const s = cs(a); if (s.overflowY !== 'visible') { const b = a.getBoundingClientRect(), t = b.top + a.clientTop; out.push(t, Math.min(t + a.clientHeight, b.bottom - parseFloat(s.borderBottomWidth))); } } return out; };
  const box = (el, own) => { for (let a = own ? el : el.parentElement; a && a !== document.body && a !== de; a = a.parentElement) {
    const s = cs(a); if (s.overflowX === 'visible' && s.overflowY === 'visible') continue;
    const b = a.getBoundingClientRect(), l = b.left + a.clientLeft, t = b.top + a.clientTop;          // (clientWidth/-Height are whole pixels: the edge where it really ends -- a night of 3.18.146: 432 for 431.67)
    return [l, t, Math.min(l + a.clientWidth, b.right - parseFloat(s.borderRightWidth)), Math.min(t + a.clientHeight, b.bottom - parseFloat(s.borderBottomWidth))]; } return null; };
  const cand = new Map(leaves);
  for (const el of document.querySelectorAll('button, a[href], input:not([type="hidden"]), select, textarea, summary, [role="button"], [tabindex="0"]')) if (!cand.has(el)) cand.set(el, null);
  const seen = new Set();
  for (const [el, tr] of cand) {
    if (el.closest('svg') || !shown(el) || cs(el).pointerEvents === 'none') continue;
    const r = tr || el.getBoundingClientRect();
    if (r.width < 4 || r.height < 4) continue;
    const y = r.top + r.height / 2, pts = [[r.left + r.width / 2, y]];
    if (r.width > 24) pts.push([r.left + 3, y], [r.right - 3, y]);
    const L = layer(el), bx = box(el, !!tr);
    for (const [x, yy] of pts) {
      if (x < 0 || yy < 0 || x >= vw || yy >= vh) continue;
      if (bx && (x < bx[0] + 1 || x > bx[2] - 1 || yy < bx[1] + 1 || yy > bx[3] - 1)) continue;          // at or past its box's edge: clipped away here
      const st = document.elementsFromPoint(x, yy), i = st.findIndex(e => e === el || el.contains(e));
      if (i <= 0) continue;                                                        // on top, or clipped away here
      const top = st.slice(0, i).find(e => !el.contains(e) && layer(e) === L && paints(e) && !own(el, e));
      if (!top || rims(el).some(e => Math.abs(yy - e) < 1)) continue;
      const k = desc(el) + '|' + desc(top);
      if (!seen.has(k)) { seen.add(k); out.over.push(desc(el) + ' „' + words(el) + '“ unter ' + desc(top) + (words(top) ? ' „' + words(top) + '“' : '')); }
      break;
    }
  }
  // 5. a category field (Kategorisieren, open) shows the whole path: at least 450 px where its row has room, else the whole
  // row -- never wider than it (300 px cut the names off)
  for (const f of document.querySelectorAll('.kz-kat')) {
    if (!shown(f)) continue;
    const w = f.getBoundingClientRect().width, room = f.parentElement.clientWidth;
    if (w < Math.min(450, room) - 1 || w > room + 1) out.narrow.push(desc(f) + ' ' + Math.round(w) + ' px, Zeile ' + Math.round(room) + ' px');
  }
  // 6. a button or a link shows the hand: the pointer says a click acts (a disabled one the arrow; a menu's entries the arrow, as
  // in macOS's menus; a link's "auto" is the hand -- Safari's engine gives links no cursor of their own)
  for (const el of document.querySelectorAll('button, a[href], summary, [role="button"]')) {
    if (el.disabled || el.closest('[aria-disabled="true"], #ctx, .ctx') || el.matches('.as-mic.start') || !shown(el) || cs(el).pointerEvents === 'none') continue;
    if (cs(el).cursor !== 'pointer' && !(cs(el).cursor === 'auto' && el.matches('a[href]'))) out.hand.push(desc(el) + ' „' + words(el) + '“ (' + cs(el).cursor + ')');
  }
  out.hand = [...new Set(out.hand)];
  // 7. Kategorisieren → Auffällig: the choices one under the other down the page (one left edge), the percentages in one column
  // (one right edge), then the categories (one left edge)
  // -- each list for itself: the payments that stand out and the categories below them are two, each with its own heading and columns
  const edge = (q, side) => { const by = new Map();
    for (const el of document.querySelectorAll(q)) if (shown(el)) { const l = el.closest('.list'); by.set(l, [...(by.get(l) || []), Math.round(el.getBoundingClientRect()[side])]); }
    for (const xs of by.values()) if (xs.length > 1 && Math.max(...xs) - Math.min(...xs) > 1) out.ragged.push(q + ': ' + [...new Set(xs)].join(', ') + ' px'); };
  edge('.kd-list .kd-row > button:not(.kd-other)', 'left');
  edge('.kd-list .kd-p', 'right');
  edge('.kd-list .kd-row:not(.kd-other-row) > .kd-c', 'left');          // ... the categories after their choices and percentages in one column
  // 8. Kategorisieren (Offen, Auffällig): each group's head line -- count, sum and "Umsätze" each in one column down the page
  for (const q of ['.kz-head .kz-count', '.kz-head .kz-sum', '.kz-head > button']) edge(q, 'right');
  // 9. a centred text in the middle: a block in a centred block, narrower than it (a .note's max-width), stands in its middle too --
  // not at its left edge with the text centred only in itself (the note under "... wird geladen" stood left of its line)
  for (const el of document.querySelectorAll('body *')) {
    const p = el.parentElement, s = cs(el);
    if (!p || s.display !== 'block' || s.textAlign !== 'center' || s.float !== 'none' || !['static', 'relative'].includes(s.position)) continue;
    const ps = cs(p); if (!['block', 'flow-root'].includes(ps.display) || ps.textAlign !== 'center' || !(el.innerText || '').trim() || !shown(el)) continue;
    const b = p.getBoundingClientRect(), r = el.getBoundingClientRect(), bl = parseFloat(ps.borderLeftWidth), br = parseFloat(ps.borderRightWidth);
    const l = b.left + bl + parseFloat(ps.paddingLeft), rt = b.right - br - parseFloat(ps.paddingRight) - (p.offsetWidth - p.clientWidth - bl - br);          // (less its scroll bar)
    if (r.width < rt - l - 2 && Math.abs((r.left - l) - (rt - r.right)) > 2) out.offcenter.push(desc(el) + ' „' + words(el) + '“: ' + Math.round(r.left - l) + ' | ' + Math.round(rt - r.right) + ' px');
  }
  // 10. a table with its names pinned (Cashflow, Planung) stands on whole screen pixels: on a fraction Safari rounds the names'
  // layer apart from the figures by one, and a name's background covers part of the row line beside it (snapPair)
  for (const p of document.querySelectorAll('.cf-pair')) {
    if (!shown(p)) continue;
    let y = p.getBoundingClientRect().top;
    for (let e = p.parentElement; e; e = e.parentElement) { y += e.scrollTop; const m = cs(e).transform; if (m && m !== 'none') y -= new DOMMatrixReadOnly(m).m42; }
    const v = y * devicePixelRatio; if (Math.abs(v - Math.round(v)) >= 0.05) out.offpx.push(desc(p) + ' bei ' + v.toFixed(3) + ' Bildschirmpixeln');
  }
  return out;
})()"""


def _date_class(day):
    return type("FixedDate", (datetime.date,), {"today": classmethod(lambda cls: day)})


def categories_of(rows):
    """The categories a world's bookings use, as MoneyMoney lists them (a group, then its categories, indented)."""
    have = {n for n, i, g, x in T.MockBridge.CATS if i == 0}
    tree = {}
    for r in rows:
        p = (r.get("categoryPath") or "").split("\\")
        if p[0] and p[0] not in have:
            tree.setdefault(p[0], [])
            if len(p) > 1 and p[1] not in tree[p[0]]:
                tree[p[0]].append(p[1])
    out = []
    for top, subs in tree.items():
        out.append((top, 0, bool(subs), {}))
        out += [(s, 1, False, {}) for s in subs]
    return out


# where the focus is (do_tab): null -- nowhere, or seen; else what is wrong: outside the window, or something else at every point of it
FOCUS_AT = r"""(async () => { await new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r))); const el = document.activeElement; if (!el || el === document.body || el === document.documentElement) return null;
  const name = el.tagName.toLowerCase() + (el.id ? '#' + el.id : '') + (typeof el.className === 'string' && el.className.trim() ? '.' + el.className.trim().split(/\s+/).slice(0, 2).join('.') : '');
  const l = el.labels && el.labels[0], r = (el.type === 'file' && l || el).getBoundingClientRect(); if (!r.width && !r.height) return name + ' hat den Fokus, ist aber nicht da';
  const x0 = Math.max(0, r.left), x1 = Math.min(innerWidth, r.right), y0 = Math.max(0, r.top), y1 = Math.min(innerHeight, r.bottom);
  // (inside though thinner than a pixel: the slice of a small amount in the ring -- where it stands counts, that its focus shows TT.FOCUS sees)
  const thin = r.top >= 0 && r.left >= 0 && r.bottom <= innerHeight && r.right <= innerWidth;
  if (!thin && (x1 - x0 < 1 || y1 - y0 < 1)) return name + ' hat den Fokus außerhalb des Fensters (' + [r.left, r.top, r.right, r.bottom].map(Math.round) + ')';
  for (const [a, b] of [[.5, .5], [.1, .1], [.9, .1], [.1, .9], [.9, .9], [.5, .1], [.5, .9]]) { const e = document.elementFromPoint(x0 + (x1 - x0) * a, y0 + (y1 - y0) * b);
    if (e && (el === e || el.contains(e) || e.contains(el) || (l && l.contains(e)) || e.closest('.tip, #toast, [role=tooltip]'))) return null; }
  const e = document.elementFromPoint((x0 + x1) / 2, (y0 + y1) / 2), over = e && e.closest('[id], [class]');
  return name + (el.closest('[id]') ? ' in #' + el.closest('[id]').id : '') + ' hat den Fokus, liegt aber ganz verdeckt von ' + (over ? over.tagName.toLowerCase() + (over.id ? '#' + over.id : '') + '.' + over.getAttribute('class') : e) + ' bei ' + [x0, y0, x1, y1].map(Math.round); })()"""


class Case:
    """One case: its world, its view and its steps -- all drawn from its number."""

    def __init__(self, seed, webkit):
        rnd = self.rnd = random.Random(seed)
        self.seed = seed
        fixed = seed < 10 ** 6
        if fixed:          # the fixed ones go round every world and view (per push: the test world on the Mac, a random world on the iPhone, the demo in WebKit)
            self.kind = KINDS[seed % 4]
            self.device = ("mac", "iphone")[(seed + seed // 4) % 2]
            self.theme = ("dark", "light")[(seed // 2 + seed // 8) % 2]
            self.engine = "webkit" if webkit and seed % 3 == 2 else "chromium"
            self.lang = "en" if seed % 7 == 6 else "de"
            self.steps = 14
        else:
            self.kind = rnd.choices(KINDS, weights=[3, 4, 2, 1])[0]
            self.device = rnd.choice(("mac", "iphone"))
            self.theme = rnd.choice(("dark", "light"))
            self.engine = "webkit" if webkit and rnd.random() < 0.35 else "chromium"
            self.lang = "en" if rnd.random() < 0.2 else "de"
            self.steps = rnd.randint(10, 24)
        self.size = rnd.choice(MAC_SIZES)
        self.world_seed = rnd.randrange(10 ** 9)
        self.assistant = self.kind in ("test", "random") and (seed % 2 == 0 if fixed else rnd.random() < 0.6)
        self.all_new = rnd.random() < 0.5
        # inside Kontor's own Mac app: now and then on the Mac at night, drawn from the number alone (every other case, its
        # steps too, stays as it was; a case a night found walks as it did)
        self.shell = not fixed and self.device == "mac" and seed not in FOUND_CLICKS and random.Random("shell %d" % seed).random() < 0.3
        # a window not at full height: now and then on the Mac at night, drawn from the number alone as above (the overview's rows
        # grow when a chart lacks room, the page scrolls: 3.18.14)
        low = random.Random("height %d" % seed)
        if not fixed and self.device == "mac" and seed not in FOUND_CLICKS and low.random() < 0.25:
            self.size = (self.size[0], low.choice(LOW_HEIGHTS))
        # Umsätze & Belege: now and then at night a few rows chosen and the side window of the selection ("Beleg hinzufügen …"),
        # drawn from the number alone as above
        self.selects = not fixed and seed not in FOUND_CLICKS and random.Random("selection %d" % seed).random() < 0.5
        # back and forward (NAV: the Mac app's arrows and keys, a browser's own history): now and then at night a step of its own
        # between the others, drawn from the number and the step alone as above (Walk.walk, do_back)
        self.backs = not fixed and seed not in FOUND_CLICKS and random.Random("back %d" % seed).random() < 0.5
        # Kategorisieren → Zuordnen: now and then at night a step of its own after the others, drawn from the number and the step
        # alone as above (Walk.walk, do_assign)
        self.assigns = not fixed and seed not in FOUND_CLICKS and self.kind in ("test", "random") and random.Random("assign %d" % seed).random() < 0.4
        # the crosshair in the chat on the iPhone (a reference without a right click): now and then a step of its own after the others
        # (Walk.walk, do_point)
        self.points = self.device == "iphone" and seed not in FOUND_CLICKS
        # "Sync" at the Mac: now and then at night a step of its own after the others, drawn from the number and the step alone as
        # above (Walk.walk, do_sync)
        self.syncs = not fixed and seed not in FOUND_CLICKS and self.device == "mac" and random.Random("sync %d" % seed).random() < 0.3
        # "Neue Investition": now and then at night a step of its own after the others, drawn from the number and the step alone as
        # above (Walk.walk, do_new_investment)
        self.news = not fixed and seed not in FOUND_CLICKS and self.kind in ("test", "random") and random.Random("new investment %d" % seed).random() < 0.3
        # bookings by hand that were not made or are unclear, above the transactions and Eingetragen (dropped with a button held:
        # do_hold): now and then at night, drawn from the number alone as above
        self.hands = not fixed and seed not in FOUND_CLICKS and self.kind == "test" and random.Random("by hand %d" % seed).random() < 0.4
        # Buchhaltung: files of the companies there, some with lines nobody could read; now and then at night a step of its own on such a
        # file (corrected, taken back, its period, its kind), drawn from the number and the step alone as above (Walk.walk, do_books)
        self.books = not fixed and seed not in FOUND_CLICKS and self.kind in ("test", "random") and random.Random("books %d" % seed).random() < 0.35
        # the window narrower and wide again at the Mac, the list of Umsätze & Belege scrolled down: now and then at night a step of
        # its own after the others, drawn from the number and the step alone as above (Walk.walk, do_width)
        self.widths = not fixed and seed not in FOUND_CLICKS and self.device == "mac" and random.Random("width %d" % seed).random() < 0.3
        # "Bewegung reduzieren" on (TT.MOTION after every step, nothing glides by script): now and then at night, drawn from the
        # number alone as above; and Tab through the page: a step of its own after the others (Walk.walk, do_tab)
        self.calm = not fixed and seed not in FOUND_CLICKS and random.Random("calm %d" % seed).random() < 0.2
        self.tabs = not fixed and seed not in FOUND_CLICKS and self.device == "mac" and random.Random("tab %d" % seed).random() < 0.4
        # "Plan" (the cash flow's switch, the balance sheet chart's button) as the device keeps it when the case starts: the fixed
        # cases and those a night found as before its default turned off (both on -- they walk as they did); at night drawn from
        # the number alone as above: kept on, kept off, or nothing kept (off)
        if fixed or seed in FOUND_CLICKS:
            self.plans = {"kontor.plan": "1", "kontor.bchPlan": "1"}
        else:
            pr = random.Random("plan %d" % seed)
            self.plans = {k: v for k in ("kontor.plan", "kontor.bchPlan") for v in [pr.choice((None, "0", "1"))] if v is not None}

    def describe(self):
        world = WORLD_NAMES[self.kind] + (" %d" % self.world_seed if self.kind == "random" else "")
        view = "%s %s%s, %s, %s" % ("Mac" if self.device == "mac" else "iPhone", "dunkel" if self.theme == "dark" else "hell",
                                    " %d×%d" % self.size if self.device == "mac" else "", "WebKit" if self.engine == "webkit" else "Chromium",
                                    "englisch" if self.lang == "en" else "deutsch")
        return "Fall %d (%s; %s%s%s%s)" % (self.seed, world, view, "; Mac-App" if self.shell else "", "; Assistent an" if self.assistant else "",
                                           ("; zurück/vor" if self.backs else "") + ("; Buchungen von Hand offen" if self.hands else ""))


NEW_VERSION = 0.12          # how often a step is followed by a new version found (do_new_version)


def booking_text(pg, rnd):
    """Auto-Buchungen: an amount or a share in a booking's text never parts from its sign at a line's end; nothing else changes.
    What is wrong, or ""."""
    parts = ("%s €" % f"{rnd.randint(0, 9999999) / 100:.2f}".replace(".", ","), "%d %%" % rnd.randint(1, 100), "Wert <GbR> & Co", "=", "×", "€ 5", "Haus 7")
    text = " ".join(rnd.choice(parts) for _ in range(rnd.randint(1, 9)))
    shown = pg.evaluate("s => { const d = document.createElement('div'); d.innerHTML = bkWhat(s); return d.textContent; }", text)
    return "" if shown.replace("\u00a0", " ") == text and not re.search(r"\d [€%]", shown) else "booking text %r shown as %r" % (text, shown)


def broke(e):
    """What broke off a step, and where: the line here that asked for it, the page's own functions on the way (app.js) -- a case that
    fails by chance only names its step, and passes when walked again."""
    lines = str(e).split("\n")
    here = [f.lineno for f in traceback.extract_tb(e.__traceback__) if f.filename == __file__]
    page = [x.strip()[:120] for x in lines[1:] if ".js" in x or " at " in x][:3]
    return "%s: %s (Zeile %s%s)" % (type(e).__name__, lines[0][:300], ", ".join(map(str, here[-3:])), "; " + " · ".join(page) if page else "")


class Walk:
    """A browser page walked at random through Kontor; problems are collected with the step they appeared in."""

    def __init__(self, test, case, pg, store, app=None):
        self.app = app
        self.t, self.c, self.pg, self.rnd, self.store = test, case, pg, case.rnd, store
        self.log, self.problems, self.errors = [], [], []
        self.snaps, self.last_hash, self.n, self.plain = {}, None, 0, False
        self.made = {}                      # view -> which figures it was drawn from (figures)
        self.latest = {}                    # page -> the view of it noted last (Kontor remembers one place per page)
        self.count = {"Zustände verglichen": 0, "Buchungen aufgeklappt": 0, "Seitenfenster": 0, "wieder geöffnet": 0, "Rechtsklicks": 0, "Bezüge": 0, "Kurzerklärungen": 0, "Dialoge": 0, "⌘S": 0, "Tab": 0, "IBAN aus Konto": 0, "Konten einer Gegenbuchungsregel": 0, "Kontenspiegel auf-/zugeklappt": 0, "gebucht → Umsätze & Belege": 0, "Gedanken auf-/zugeklappt": 0,
                      "laufende Antwort zurückgeholt": 0, "Zeichen am KI-Assistenten": 0, "Mitteilung, Kontor im Hintergrund": 0, "Verläufe während der Antwort": 0, "Unterhaltung benannt": 0, "Umfang unter Verläufe": 0, "lange Frage, nicht benannt (Zügig)": 0, "gestoppt, mit Zeit und Grund": 0, "zurück/vor": 0,
                      "Seitenfenster gewechselt": 0, "Seitenfenster mit Pfeiltaste": 0,
                      "Zeile beim Einlesen geprüft": 0, "✕ ohne Rückfrage": 0, "Beteiligung aufgeklappt": 0,
                      "Chat beim Antworten hochgeschoben, bleibt; am Ende folgt er": 0}
        self.count["✕ auf neuer Zeile"] = 0
        self.count["Schnellsuche: gesprungen"] = self.count["Schnellsuche: geschlossen"] = self.count["Schnellsuche: während die Seite aufgeht"] = 0
        self.count["Assistent auf/zu, die Seite bleibt an ihrer Stelle"] = 0
        self.count["IBAN mit Leerzeichen eingegeben"] = 0
        self.count["Stelle gezeigt"] = 0
        self.count["✦ pulsiert nur bei geschlossenem Fenster"] = 0
        self.count["Berichte"] = 0
        self.count["Firmenwert"] = 0
        self.count["Hilfe durchsucht"] = 0
        self.stepped = False                # the last step went back or forward: the page stands as that step was left, not as its view was noted last
        self.mobile = case.device == "iphone"
        self.ref = None                     # a reference waiting in the assistant's panel: where it points to
        pg.on("pageerror", lambda e: self.errors.append("Skriptfehler: %s" % e))
        pg.on("console", self._console)
        pg.on("dialog", self._dialog)

    def _console(self, m):
        """An error in the console is one -- not the service's question whether to make the receipts folder that is not there
        yet (409 with confirm_folder, asked in a dialog then; the browser names every such answer: a night of 3.18.146)."""
        if m.type != "error":
            return
        url = (m.location or {}).get("url", "") if "Failed to load" in m.text else ""
        if "status of 409" in m.text and re.search(r"/api/receipts/(upload|open|export)$", url):
            return
        self.errors.append("Konsole: %s%s" % (m.text, " – " + url if url else ""))

    # -- helpers ----------------------------------------------------------------------------------------------------------
    def _dialog(self, d):
        """A question of the browser (unsaved changes ...): answered at random, as a user would."""
        yes = self.rnd.random() < 0.5 if d.type == "confirm" else False
        self.log.append("   Rückfrage „%s“ → %s" % (d.message[:60], "ja" if yes else "nein"))
        try:
            d.accept() if yes else d.dismiss()
        except Exception:
            pass

    def problem(self, what):
        line = "Schritt %d: %s" % (self.n, what)
        if line not in self.problems:
            self.problems.append(line)

    def js(self, code, arg=None):
        return self.pg.evaluate(code, arg) if arg is not None else self.pg.evaluate(code)

    def until(self, code, seconds=8.0, arg=None):
        end = time.time() + seconds
        while True:
            try:
                if self.js(code, arg):
                    return True
            except Exception as e:
                if "context was destroyed" not in str(e) and "navigat" not in str(e):
                    raise
            if time.time() > end:
                return False
            self.pg.wait_for_timeout(80)

    def settle(self):
        try:
            TT.settle(self.pg)
        except AssertionError as e:
            self.problem(str(e))
            return False
        # a side window, the panel or the menu still sliding in or out: until they have come to rest (not every engine lists a
        # transition that has just begun among the animations)
        end, last = time.time() + 4, None
        while time.time() < end:
            now = self.js(RESTING)
            if now == last:
                break
            last = now
            self.pg.wait_for_timeout(60)
        return True

    def rest_pointer(self):
        """The mouse away from what was clicked (its hover look and tooltips are not the page's layout)."""
        if not self.mobile:
            self.pg.mouse.move(2, int(self.js("innerHeight") * 0.62))

    def pick(self, code, arg=None):
        """Marks one of the elements code lists (at random) to act on it; returns its description or None."""
        n = self.js("(() => { document.querySelectorAll('[data-cp]').forEach(e => delete e.dataset.cp); return (%s).length; })()" % code)
        if not n:
            return None
        i = self.rnd.randrange(n)
        return self.js("i => { const el = (%s)[i]; el.dataset.cp = '1'; return (el.id ? '#' + el.id : el.tagName.toLowerCase()) + ' „' + (el.textContent || el.getAttribute('aria-label') || '').trim().replace(/\\s+/g, ' ').slice(0, 30) + '“'; }" % code, i)

    def press(self, how="click", button="left", mods=None):
        """Acts on the marked element: a click (a tap on the iPhone), a right click, or the focus and Enter; mods: keys held
        with the click (["Meta"], ["Shift"])."""
        loc = self.pg.locator("[data-cp='1']").first
        # in view first, as a user scrolls to it (else the click scrolls the page itself -- the page is then left elsewhere than
        # the state noted last); what the page shows now is its state when it is left
        free = self.js(FREE)
        if free == "gone":
            self.note("nicht mehr da (die Seite wurde neu gezeichnet), übersprungen")
            return False
        at = {}
        if self.js("document.querySelector('[data-cp]') instanceof SVGElement"):
            # a shape of a chart: clicked where it is drawn; with keys nothing needs to be free
            pos = self.js(POINT) if how != "enter" else None
            if how != "enter" and not pos:
                self.note("kein freier Punkt der Form, übersprungen")
                return False
            at = {"position": pos} if pos else {}
            free = "ok" if free.startswith("covered") else free
        if free != "ok":
            if free.startswith("covered"):
                self.problem("überlappt: zum Klicken liegt darauf %s" % free[8:])
            else:
                self.note("verdeckt (%s), übersprungen" % {"layer": "eine stehenbleibende Spalte oder Leiste liegt darüber", "away": "nicht im Blick"}.get(free, free))
                self.note_state()          # (looked at where it stands: the page scrolled there)
            return False
        self.note_state()
        # where the page stands as the click lands: a side window still closing moves the element, the click scrolls to it once more
        self.js("() => { window.cpAt = null; addEventListener('click', () => { window.cpAt = pageY(); }, {capture: true, once: true}); }")
        left = self.latest.get(self.js("location.hash"))
        try:
            if how == "enter":
                loc.focus(timeout=4000); self.pg.keyboard.press("Enter")
            elif button == "right":
                loc.click(button="right", timeout=4000, **at)
            elif self.mobile:
                loc.tap(timeout=4000, **at)
            else:
                loc.click(timeout=4000, modifiers=mods or [], **at)
            y = self.js("window.cpAt")
            if y is not None and self.snaps.get(left):
                self.snaps[left]["y"] = y
            return True
        except Exception as e:
            msg = str(e).split("\n")
            hit = [m for m in msg if "intercepts pointer events" in m]
            staying = self.js(STAYING) if hit else False
            if staying == "gone":            # Playwright's retries scrolled it, the list drew its rows anew meanwhile (umsVirt)
                self.note("beim Klicken neu gezeichnet (gescrollt), übersprungen")
                self.note_state()
            elif staying:                    # free when looked at; Playwright's retries scroll it to an edge -- under what stays
                self.note("verdeckt (beim Klicken unter eine stehenbleibende Spalte oder Leiste gescrollt), übersprungen")
                self.note_state()
            elif hit:
                self.problem("nicht anklickbar, etwas liegt darauf: %s" % hit[0].strip()[:200])
            return False

    def tab(self):
        return self.js("S.tab")

    def view(self):
        return self.js(VIEW_KEY)

    def figures(self):
        """Which figures the page is drawn from: those it loaded last (the service's may be newer for a moment, until the page asks), and
        whether it still has to be drawn anew with them."""
        return self.js("(() => { const f = window.__figs || (window.__figs = {ids: new WeakMap(), n: 0}), d = S.DATA; if (d && !f.ids.has(d)) f.ids.set(d, ++f.n); return (d ? f.ids.get(d) : 0) + (BER.redraw ? ' old' : ''); })()")

    def stable(self):
        return self.js("document.querySelector('#main .loading') === null && !document.querySelector('#drawer.open') && !document.querySelector('.dlg-back, #ctx')")

    def note_state(self):
        """The page's state as it is now (before a click leaves it)."""
        if self.stable() and not self.learned():
            key = self.view()
            self.snaps[key], self.made[key] = self.js(SNAP, "#main"), self.figures()
            self.latest[self.js("location.hash")] = key

    def learned(self):
        """Kategorisieren right after Zuordnen: drawn from what the page holds, its suggestions and how sure they are as before
        it; the service has learned from it, so the page asked anew shows others (one unsure no more) -- not what to compare it
        with. Once asked anew (a list of its own), it is (night of 3.18.261)."""
        return self.js("location.hash.startsWith('#categories') && typeof KZ === 'object' && !!KZ.open && !!KZ.open.__learned")

    # -- checks after every step -----------------------------------------------------------------------------------------
    def check(self):
        self.rest_pointer()
        self.js("document.querySelectorAll('[data-cp]').forEach(e => delete e.dataset.cp)")
        for e in self.errors:
            self.problem(e)
        self.errors.clear()
        if self.c.calm:
            for x in self.js(TT.MOTION)[:3]:
                self.problem("„Bewegung reduzieren“: %s" % x)
            for x in self.js("window.__glides.splice(0)")[:3]:
                self.problem("„Bewegung reduzieren“: gleitet trotzdem (%s)" % x)
        # (under load the animation may read "finished" a frame before its event takes the mark away: what stays is the fault)
        self.until("!(%s).length" % HALF_DONE, 2)
        for x in self.js(HALF_DONE)[:3]:
            self.problem("halb fertig geblieben: %s" % x)
        if self.js("S.tab") == "overview":          # with and without something open, with and without dates to come: every card described
            for x in self.js(TT.PLACES, TT.described())[:3]:
                self.problem("nicht beschrieben (data-ex, docs/ui): %s" % x)
        if self.js("[...document.querySelectorAll('#main > div')].some(d => d.classList.contains('fade') || d.getAnimations().some(a => a.animationName === 'fade'))"):
            self.problem("die Seite blendet ein (was so oft geschieht, kommt sofort)")
        r = self.js(LAYOUT)
        if r["outside"] or r["offpx"]:          # still sliding in (a busy machine draws no frame between two looks, so it seemed at rest) -- a table snapped anew in the next frame: looked at once more
            self.pg.wait_for_timeout(400)
            r = self.js(LAYOUT)
        if r["wide"]:
            self.problem("waagrechte Scrollleiste: %s" % r["wide"])
        for x in r["outside"]:
            self.problem("ragt aus dem Fenster: %s" % x)
        for x in r["cut"][:6]:
            self.problem("abgeschnitten: %s" % x)
        for x in r["over"][:6]:
            self.problem("überlappt: %s" % x)
        for x in r["narrow"][:3]:
            self.problem("Kategoriefeld zu schmal oder zu breit: %s" % x)
        for x in r["hand"][:6]:
            self.problem("ohne Hand: %s" % x)
        for x in r["ragged"][:3]:
            self.problem("Auffällig nicht in einer Linie: %s" % x)
        for x in r["offcenter"][:3]:
            self.problem("nicht mittig: %s" % x)
        for x in r["offpx"][:2]:
            self.problem("Tabelle nicht auf ganzen Bildschirmpixeln (Zeilenlinien neben den Namen in Safari halb verdeckt): %s" % x)
        got = self.js(UMS_TABLE)
        if got:          # its room changing just now (a side window sliding in or out): the table follows in the next frame -- looked at once more (a night, 3.18.40)
            self.pg.wait_for_timeout(400)
            got = self.js(UMS_TABLE)
        for x in got:
            self.problem("Umsätze: %s" % x)
        got = self.js(UMS_SIDE)
        if got:          # sliding in or out just now: looked at once more
            self.pg.wait_for_timeout(400)
            got = self.js(UMS_SIDE)
        for x in got:
            self.problem("Kontenliste: %s" % x)
        for x in self.js(KB_TABLE):
            self.problem("Empfohlene Kategorien: %s" % x)
        for x in self.js(PLAN_KEPT):
            self.problem("Plan: %s" % x)
        # (drawn at once at the page's width; a width that changed: with the next frame)
        got = self.js(PLAN_OUTLOOK)
        if got:
            self.pg.wait_for_timeout(300)
            got = self.js(PLAN_OUTLOOK)
        for x in got:
            self.problem("Vorschau der Planung: %s" % x)
        # Investitionen in whatever state the path left them (an account of no investment, one not set up, a tab of a property):
        # every control explained by a tooltip or a "?" -- as the tour asks of its one state (3.18.284: the buttons beside an
        # account of no investment had none)
        # -- and Buchhaltung (3.18.374: the company to choose had none, red in every tour since)
        if self.js("/^#(properties|accounting)/.test(location.hash) && !document.querySelector('#main .loading')"):
            for x in self.js(TT.EXPLAINED, [None, "#main"])["unexplained"][:4]:
                self.problem("%s: Bedienelement ohne Tooltip oder „?“: %s" % ("Investitionen" if self.js("location.hash.startsWith('#properties')") else "Buchhaltung", x))
        # drawn: nothing left dimmed from a slow redraw of the same page, nor its note over it (route: unbusy)
        dim = self.js("[document.querySelector('#main').classList.contains('busy'), document.querySelectorAll('#main .loading.over').length]")
        if dim != [False, 0]:
            self.problem("Seite gedimmt geblieben: %s" % (dim,))
        if self.c.shell:
            self.band()
        # a link into the help that leads where the "?" beside the page's title leads says nothing more (a warning may link on)
        for x in self.js(SAME_HELP):
            self.problem("Link in die Hilfe wie das „?“ am Seitentitel: %s" % x)
        # the mark beside "KI-Assistent" and on ✦: as the assistant is now (asbNow) -- in both places, none while it is off
        if self.js(MARK_OFF):          # (an answer's state changing just now: drawn with the next word or look -- looked at once more)
            self.pg.wait_for_timeout(400)
            if self.js(MARK_OFF):
                self.problem("Zeichen am KI-Assistenten passt nicht: %s" % self.js(MARK_OFF))
        bad = self.js(ASKS_OFF)
        if bad:
            self.problem("Fragen im leeren Chat passen nicht zur Seite: %s" % bad[:300])
        bad = self.js(NOTICE_OFF)          # the notices: Kontor's own words only, none on the iPhone or in the demo
        if bad:
            self.problem("Mitteilung mit anderem Text oder am falschen Ort: %s" % bad[:200])
        # the mode under Auto bookings: its tooltip names the setting it tells ("Aus" alone read as approval being off)
        chip = self.js("""(() => { const c = document.querySelector('#main .mode-chip'); if (!c) return null;
            const want = t('auto_buchen') + ': ' + t(c.classList.contains('auto') ? 'auto_buchen_an' : 'auto_buchen_aus');
            return c.title === want ? null : c.title; })()""")
        if chip is not None:
            self.problem("Tooltip des Modus unter Auto-Buchungen ohne „Vollautomatisch buchen“: %s" % chip[:120])
        # beside "Zuletzt geprüft": what that check booked, only above 0 ("0 gebucht" read as if nothing had been booked at all)
        head = self.js("""(() => { const h = document.querySelector('#main h2[data-ex="bookings.list"]'), l = ((typeof BOOK === 'object' && BOOK.runs) || {}).last_run;
            return h && l && !h.textContent.startsWith(t('wartet_freigabe')) ? [h.textContent, l.written ?? null] : null; })()""")
        if head:
            n = re.findall(r"(\d+) (?:gebucht|booked)", head[0])
            if n != ([str(head[1])] if (head[1] or 0) > 0 else []):
                self.problem("Zuletzt geprüft: %s (gebucht: %s)" % (head[0][:120], head[1]))
        # Auto bookings in this order: what waits or was booked last (with its notes), what Kontor made, then folded what you chose
        # not to book -- no calculations, no history of the checks
        order = self.js("""(() => { const seen = [...document.querySelectorAll('#main [data-ex^="bookings."]')].map(e => e.dataset.ex.split('.')[1]);
            const u = seen.filter((x, i) => seen.indexOf(x) === i), want = ['list', 'notes', 'created', 'rejected'];
            const bad = u.some(x => !want.includes(x)) || u.some((x, i) => i && want.indexOf(x) < want.indexOf(u[i - 1]))
              || !!document.querySelector('#main [data-keep="bk-calc"], #main [data-keep="bk-hist"]')
              || [...document.querySelectorAll('#main [data-ex="bookings.rejected"]')].some(e => e.tagName !== 'DETAILS');
            return bad ? u.join(' → ') : null; })()""")
        if order:
            self.problem("Auto-Buchungen in anderer Reihenfolge: %s" % order)
        if self.js(IM_YEARS):          # (the card changing its width just now: laid out in the next frame)
            self.pg.wait_for_timeout(300)
            for x in self.js(IM_YEARS)[:2]:
                self.problem("Erste Jahre: %s" % x)
        for x in self.js(IM_SUM)[:3]:
            self.problem("Immobilie, was sie bringt: %s" % x)
        for x in self.js(CAT_AT)[:3]:
            self.problem("Kategorie ohne ihren Ort: %s" % x)
        for x in self.js(UC_BEGINS)[:3]:
            self.problem("Diagramm über den Umsätzen: %s" % x)
        for x in self.js(BK_GROUPS)[:3]:
            self.problem("Auto-Buchungen, zusammengefasst: %s" % x)
        for x in self.js(DAY_HEAD)[:3]:
            self.problem("Kopf des laufenden Monats: %s" % x)
        for x in self.js(YEAR_GROUND)[:3]:
            self.problem("Jahresspalte nicht vom Monat zu unterscheiden: %s" % x)
        for x in self.js(CF_MARKS)[:3]:
            self.problem("✱ am Abgleich mit der Bilanz: %s" % x)
        for x in self.js(KZ_ONE)[:3]:
            self.problem("Kopfzeile einer Gruppe unter Kategorisieren: %s" % x)
        # the strip at the top for iOS: over whatever a step opened, in the colours it chose (test_e2e.test_top_edge_for_ios)
        for x in self.js(T.EDGE_TOP):
            self.problem("Streifen oben für iOS: %s" % x)
        # the assistant beside the page: the page scrolls in its own part, the window never (its title bar would be gone for good)
        out = self.js("(() => { const h = document.documentElement; return getComputedStyle(document.querySelector('main')).overflowY === 'auto' && document.body.classList.contains('as-open') ? [Math.round(scrollY), h.scrollHeight - innerHeight] : [0, 0]; })()")
        if out[0] > 0 or out[1] > 1:
            self.problem("neben dem Assistenten scrollt das Fenster selbst: um %d, %d px länger" % tuple(out))
        # the balance table's counts: in brackets only the number shown; "shown of all" only in the tooltip, the same number
        for x in self.js("""[...document.querySelectorAll('#main .bil-tbl .cnt')].map(c => { const m = c.textContent.match(/^\\((\\d+)\\)$/);
            const n = (c.title.match(/\\d+/g) || []).map(Number);
            return !m || (n.length && !(n[0] === +m[1] && n[0] < n[1])) ? c.textContent + ' ' + c.title : null; }).filter(Boolean).slice(0, 3)"""):
            self.problem("Anzahl in der Bilanztabelle: %s" % x[:120])
        # the same view of the same data opened again: it shows what it showed (opened, chosen, scrolled)
        h, plain, self.plain = self.js("location.hash"), self.plain, False
        if not self.stable():
            self.last_hash = h
            return
        if self.learned():          # (see there)
            self.last_hash = h
            return
        key, snap = self.view(), self.js(SNAP, "#main")
        stepped, self.stepped = self.stepped, False
        if h != self.last_hash and key in self.snaps and snap is not None and not stepped:
            self.count["Zustände verglichen"] += 1
            was = self.snaps[key]
            # where it stands: only when it was opened from the menu or a tab (a figure or a card leads to its place on purpose),
            # and only against the view it was left in (one place per page: scrolled later beside the assistant's panel, the
            # page is not where its view without the panel was)
            # ... and not where the page is shorter now than its place (a folded section was open when it was left): it stands at its end
            ended = self.js("(() => { const sc = pageScroller(); return pageY() >= sc.scrollHeight - sc.clientHeight - 2; })()") and snap["y"] < was["y"]
            placed = plain and self.latest.get(h) == key and not ended
            diff = {k: (was[k], snap[k]) for k in snap if was.get(k) != snap[k] and k != "mid"
                    and not (k == "y" and (not placed or abs(was[k] - snap[k]) <= 2 or was["mid"] == snap["mid"]))}
            if "rows" in diff and self.figures() != self.made.get(key):
                # the figures reckoned anew since (what was assigned, its report following in the background): more rows or fewer are the
                # data's, and where the page stands with them -- what is chosen and opened is compared all the same (a way of 31 Dec: the
                # tax page opened the moment before its property was in the figures)
                diff = {k: v for k, v in diff.items() if k not in ("rows", "y")}
            if diff:
                room = self.js("(() => { const sc = pageScroller(); return 'Seite ' + sc.scrollHeight + ' hoch, ' + sc.clientHeight + ' sichtbar, gemerkt ' + JSON.stringify(SCROLL.pos); })()") if "y" in diff else ""
                self.problem("Zustand beim erneuten Öffnen von %s nicht wie zuvor: %s%s" % (h, json.dumps(diff, ensure_ascii=False)[:600], " (%s)" % room if room else ""))
        self.snaps[key], self.made[key] = snap, self.figures()
        self.latest[h] = key
        # what is chosen on a page is the page's, with the assistant's panel open or shut (the key's last parts: narrower beside
        # it) -- chosen otherwise now (a level with the panel shut), what that view was left with is no longer what it shows:
        # forgotten (night of 3.18.261)
        if snap is not None:
            base = key.rsplit("|", 2)[0]
            for k in [k for k, v in self.snaps.items() if k != key and v is not None and k.rsplit("|", 2)[0] == base and v["on"] != snap["on"]]:
                del self.snaps[k]
        self.last_hash = h

    def band(self):
        """Inside the Mac app: every control at the top of the window is a click of its own in the strip that moves the window,
        and the pointer at a few points of the strip is the arrow exactly where a click there moves the window (its own
        numbers: the case's steps stay as they were)."""
        for x in self.js(BAND)[:6]:
            self.problem("im Streifen der Mac-App verschiebt ein Klick das Fenster: %s" % x)
        rnd = random.Random(self.c.seed * 1000 + self.n)
        w, tb = self.js("innerWidth"), self.js("CHROME.tb")
        if not tb:
            return
        for _ in range(4):
            x, y = rnd.randrange(4, w - 4), rnd.randrange(1, int(tb) - 1)
            self.pg.mouse.move(x, y)
            self.js("new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))")          # (Chromium hands a move to the page with the next frame)
            got = self.js("""([x, y]) => { const el = document.elementFromPoint(x, y), moves = chromeIn(x, y);
                return {moves, arrow: document.documentElement.classList.contains('in-band'), cursor: el ? getComputedStyle(el).cursor : 'default',
                        el: el ? el.tagName.toLowerCase() + (el.className && typeof el.className === 'string' ? '.' + el.className.trim().split(/\\s+/)[0] : '') : ''}; }""", [x, y])
            if got["moves"] != got["arrow"] or (got["moves"] and got["cursor"] != "default"):
                self.problem("Mauszeiger im Streifen der Mac-App bei %d, %d (%s): %s, %s" % (x, y, got["el"], got["cursor"],
                             "ein Klick verschiebt das Fenster" if got["moves"] else "ein Klick bleibt ein Klick"))
        self.rest_pointer()

    # -- the steps ---------------------------------------------------------------------------------------------------------
    def walk(self, n):
        acts = [("page", 6), ("toggle", 5), ("open", 5), ("ref", 3), ("dialog", 2), ("scroll", 2), ("save", 1), ("panel", 1), ("filter", 1), ("think", 1)]
        for _ in range(n):
            self.moved_aside()
            name = self.rnd.choices([a for a, w in acts], weights=[w for a, w in acts])[0]
            self.n += 1
            self.log.append("%d." % self.n); self.cur = len(self.log) - 1
            try:
                self.tidy()
                getattr(self, "do_" + name)()
            except Exception as e:
                if "Target page, context or browser has been closed" in str(e):
                    raise
                self.problem(broke(e))
            if len(self.problems) >= 8:
                break
            if self.c.assigns and len(self.problems) < 8 and random.Random("assign %d %d" % (self.c.seed, self.n)).random() < 0.2:
                try:                                     # (in the step's line: the numbers of the steps stay as they were)
                    self.tidy()
                    self.do_assign(random.Random("assign way %d %d" % (self.c.seed, self.n)))
                except Exception as e:
                    if "Target page, context or browser has been closed" in str(e):
                        raise
                    self.problem(broke(e))
            if self.c.assigns and len(self.problems) < 8 and random.Random("side %d %d" % (self.c.seed, self.n)).random() < 0.15:
                try:                                     # (in the step's line, as above)
                    self.tidy()
                    self.do_side(random.Random("side way %d %d" % (self.c.seed, self.n)))
                except Exception as e:
                    if "Target page, context or browser has been closed" in str(e):
                        raise
                    self.problem(broke(e))
            if self.c.syncs and len(self.problems) < 8 and random.Random("sync %d %d" % (self.c.seed, self.n)).random() < 0.15:
                try:                                     # (in the step's line, as above)
                    self.tidy()
                    self.do_sync()
                except Exception as e:
                    if "Target page, context or browser has been closed" in str(e):
                        raise
                    self.problem(broke(e))
            if self.c.news and len(self.problems) < 8 and random.Random("new investment %d %d" % (self.c.seed, self.n)).random() < 0.15:
                try:                                     # (in the step's line, as above)
                    self.tidy()
                    self.do_new_investment(random.Random("new investment way %d %d" % (self.c.seed, self.n)))
                except Exception as e:
                    if "Target page, context or browser has been closed" in str(e):
                        raise
                    self.problem(broke(e))
            if self.c.books and len(self.problems) < 8 and random.Random("books %d %d" % (self.c.seed, self.n)).random() < 0.2:
                try:                                     # (in the step's line, as above)
                    self.tidy()
                    self.do_books(random.Random("books way %d %d" % (self.c.seed, self.n)))
                except Exception as e:
                    if "Target page, context or browser has been closed" in str(e):
                        raise
                    self.problem(broke(e))
            if self.c.books and len(self.problems) < 8 and random.Random("statement %d %d" % (self.c.seed, self.n)).random() < 0.15:
                try:                                     # (in the step's line, as above)
                    self.tidy()
                    self.do_statement(random.Random("statement way %d %d" % (self.c.seed, self.n)))
                except Exception as e:
                    if "Target page, context or browser has been closed" in str(e):
                        raise
                    self.problem(broke(e))
            if self.c.books and len(self.problems) < 8 and random.Random("beside %d %d" % (self.c.seed, self.n)).random() < 0.1:
                try:                                     # (in the step's line, as above)
                    self.tidy()
                    self.do_beside(random.Random("beside way %d %d" % (self.c.seed, self.n)))
                except Exception as e:
                    if "Target page, context or browser has been closed" in str(e):
                        raise
                    self.problem(broke(e))
            if self.c.books and len(self.problems) < 8 and random.Random("figures %d %d" % (self.c.seed, self.n)).random() < 0.15:
                try:                                     # (in the step's line, as above)
                    self.tidy()
                    self.do_figures(random.Random("figures way %d %d" % (self.c.seed, self.n)))
                except Exception as e:
                    if "Target page, context or browser has been closed" in str(e):
                        raise
                    self.problem(broke(e))
            if self.c.books and len(self.problems) < 8 and random.Random("tax row %d %d" % (self.c.seed, self.n)).random() < 0.15:
                try:                                     # (in the step's line, as above)
                    self.tidy()
                    self.do_tax_row(random.Random("tax row way %d %d" % (self.c.seed, self.n)))
                except Exception as e:
                    if "Target page, context or browser has been closed" in str(e):
                        raise
                    self.problem(broke(e))
            if self.c.kind not in ("empty", "demo") and len(self.problems) < 8 and random.Random("setting %d %d" % (self.c.seed, self.n)).random() < 0.06:
                try:                                     # (in the step's line, as above)
                    self.tidy()
                    self.do_setting(random.Random("setting way %d %d" % (self.c.seed, self.n)))
                except Exception as e:
                    if "Target page, context or browser has been closed" in str(e):
                        raise
                    self.problem(broke(e))
            if self.c.widths and len(self.problems) < 8 and random.Random("width %d %d" % (self.c.seed, self.n)).random() < 0.2 and self.tab() == "transactions":
                try:                                     # (in the step's line, as above)
                    self.tidy()
                    self.do_width(random.Random("width way %d %d" % (self.c.seed, self.n)))
                except Exception as e:
                    if "Target page, context or browser has been closed" in str(e):
                        raise
                    self.problem(broke(e))
            if len(self.problems) < 8 and random.Random("hold %d %d" % (self.c.seed, self.n)).random() < 0.25 and self.js(HOLDABLE + ".length"):
                try:                                     # a button to hold on the page (what writes to MoneyMoney): its own stream, in the step's line
                    self.tidy()
                    self.do_hold(random.Random("hold way %d %d" % (self.c.seed, self.n)))
                except Exception as e:
                    if "Target page, context or browser has been closed" in str(e):
                        raise
                    self.problem(broke(e))
            if len(self.problems) < 8 and random.Random("report %d %d" % (self.c.seed, self.n)).random() < 0.2 and self.tab() in ("balance", "cashflow"):
                try:                                     # the report of an area chosen and looked at: its own stream, in the step's line
                    self.tidy()
                    self.do_report(random.Random("report way %d %d" % (self.c.seed, self.n)))
                except Exception as e:
                    if "Target page, context or browser has been closed" in str(e):
                        raise
                    self.problem(broke(e))
            if len(self.problems) < 8 and random.Random("help search %d %d" % (self.c.seed, self.n)).random() < 0.4 and self.tab() == "help":
                try:                                     # the search of the help typed letter by letter: its own stream, in the step's line
                    self.tidy()
                    self.do_help_search(random.Random("help search way %d %d" % (self.c.seed, self.n)))
                except Exception as e:
                    if "Target page, context or browser has been closed" in str(e):
                        raise
                    self.problem(broke(e))
            if len(self.problems) < 8 and random.Random("search %d %d" % (self.c.seed, self.n)).random() < 0.2 and self.tab() == "transactions":
                try:                                     # the search typed on Umsätze & Belege: its own stream, in the step's line
                    self.tidy()
                    self.do_search(random.Random("search way %d %d" % (self.c.seed, self.n)))
                except Exception as e:
                    if "Target page, context or browser has been closed" in str(e):
                        raise
                    self.problem(broke(e))
            if len(self.problems) < 8 and random.Random("redraw %d %d" % (self.c.seed, self.n)).random() < 0.1:
                try:                                     # new figures while the page is looked at: its own stream, in the step's line
                    self.tidy()
                    self.do_redraw(random.Random("redraw way %d %d" % (self.c.seed, self.n)))
                except Exception as e:
                    if "Target page, context or browser has been closed" in str(e):
                        raise
                    self.problem(broke(e))
            if len(self.problems) < 8 and random.Random("new version %d %d" % (self.c.seed, self.n)).random() < NEW_VERSION:
                bad = booking_text(self.pg, random.Random("booking text %d %d" % (self.c.seed, self.n)))
                if bad:
                    self.problem(bad)
                try:                                     # a new version found while a page is open: its own stream, in the step's line
                    self.tidy()
                    self.do_new_version()
                except Exception as e:
                    if "Target page, context or browser has been closed" in str(e):
                        raise
                    self.problem(broke(e))
            if len(self.problems) < 8 and random.Random("booked %d %d" % (self.c.seed, self.n)).random() < 0.5 and self.js("location.hash") == "#bookings":
                try:                                     # a sync of its own while Auto-Buchungen is open: its own stream, in the step's line
                    self.tidy()
                    self.do_booked(random.Random("booked way %d %d" % (self.c.seed, self.n)))
                except Exception as e:
                    if "Target page, context or browser has been closed" in str(e):
                        raise
                    self.problem(broke(e))
            if self.c.points and len(self.problems) < 8 and random.Random("point %d %d" % (self.c.seed, self.n)).random() < 0.2 and self.js("typeof asOn === 'function' && asOn()"):
                try:                                     # a reference on the iPhone (no right click): its own stream, in the step's line
                    self.tidy()
                    self.do_point(random.Random("point way %d %d" % (self.c.seed, self.n)))
                except Exception as e:
                    if "Target page, context or browser has been closed" in str(e):
                        raise
                    self.problem(broke(e))
            if self.c.tabs and len(self.problems) < 8 and random.Random("tab %d %d" % (self.c.seed, self.n)).random() < 0.2:
                try:                                     # Tab through what the step left on the page: its own stream, in the step's line
                    self.do_tab(random.Random("tab way %d %d" % (self.c.seed, self.n)))
                except Exception as e:
                    if "Target page, context or browser has been closed" in str(e):
                        raise
                    self.problem(broke(e))
            if len(self.problems) < 8 and random.Random("seek %d %d" % (self.c.seed, self.n)).random() < 0.2:
                try:                                     # the quick search over whatever page is open: its own stream, in the step's line
                    self.tidy()
                    self.do_seek(random.Random("seek way %d %d" % (self.c.seed, self.n)))
                except Exception as e:
                    if "Target page, context or browser has been closed" in str(e):
                        raise
                    self.problem(broke(e))
            if len(self.problems) < 8 and random.Random("plan %d %d" % (self.c.seed, self.n)).random() < 0.6 and self.js("location.hash") == "#planning":
                try:                                     # the planning changed as a hand does: its own stream, in the step's line
                    self.tidy()
                    self.do_plan(random.Random("plan way %d %d" % (self.c.seed, self.n)))
                except Exception as e:
                    if "Target page, context or browser has been closed" in str(e):
                        raise
                    self.problem(broke(e))
            if len(self.problems) < 8 and random.Random("paid %d %d" % (self.c.seed, self.n)).random() < 0.5 and self.js("location.hash") == "#categories/doubts":
                try:                                     # a payment that stands out while Auffällig is open: its own stream, in the step's line
                    self.tidy()
                    self.do_paid(random.Random("paid way %d %d" % (self.c.seed, self.n)))
                except Exception as e:
                    if "Target page, context or browser has been closed" in str(e):
                        raise
                    self.problem(broke(e))
            if self.c.backs and random.Random("back %d %d" % (self.c.seed, self.n)).random() < 0.2:          # (drawn from a stream of its own: do_back takes nothing from the case's)
                self.moved_aside()
                self.n += 1
                self.log.append("%d." % self.n); self.cur = len(self.log) - 1
                try:
                    self.tidy()
                    self.do_back(random.Random("way %d %d" % (self.c.seed, self.n)))
                except Exception as e:
                    if "Target page, context or browser has been closed" in str(e):
                        raise
                    self.problem(broke(e))

    def moved_aside(self):
        """A step at the side that left the page without a check of its own (Zuordnen opens Offen, finds no group and goes back to
        the walk): the page it opened checked now, in that step's line -- else the next step's own change there (a level chosen)
        was taken for a page that did not open as it was left. (Nothing from the case's stream: the walk stays the same.)"""
        if self.last_hash is not None and self.js("location.hash") != self.last_hash:
            self.settle(); self.check()

    def tidy(self):
        """What a user closes before going on: on the iPhone the menu and the assistant over the page; a side window left open
        (a step that ended inside it) with Esc."""
        if self.mobile and self.js("document.querySelector('.side').classList.contains('open')"):          # a tap beside it (the page behind it is shut)
            self.pg.locator("#side-scrim").tap(position={"x": self.js("innerWidth") - 12, "y": self.js("innerHeight") // 2}, timeout=4000)
        if self.mobile and self.js("document.querySelector('#assist').classList.contains('open') && S.tab !== 'assistant'"):
            self.pg.locator("#assist .as-close").first.tap(timeout=4000)
        if self.js("document.querySelector('#drawer').classList.contains('open')"):
            self.pg.keyboard.press("Escape")
        if self.js("document.querySelector('.side').classList.contains('open') || document.querySelector('#drawer').classList.contains('open') || (document.querySelector('#assist').classList.contains('open') && innerWidth <= 900 && S.tab !== 'assistant')"):
            self.settle()

    def note(self, what):
        i = getattr(self, "cur", len(self.log) - 1)          # (the step's line, also after a question of the browser below it)
        self.log[i] += (" " if self.log[i].endswith(".") else " · ") + what

    def do_page(self):
        """Another page: from the menu (on the iPhone it opens first), or a page's own link to one of its parts."""
        subs = "[...document.querySelectorAll('#main a[href^=\"#\"], #main .tabs button[data-next]')].filter(a => a.getClientRects().length && (!a.checkVisibility || a.checkVisibility()) && /^#([a-z]+\\/[a-z-]+|deadlines)$/.test(a.getAttribute('href') || a.dataset.next || ''))"
        if self.rnd.random() < 0.3 and self.pick(subs):
            what = self.js("(e => e && (e.getAttribute('href') || e.dataset.next))(document.querySelector('[data-cp]'))")
            if not what:          # (the page drawn anew meanwhile -- a booking written in the background: the link marked is gone)
                return
            self.note("Teil der Seite " + what)
            if not self.press():
                return
        else:
            if self.mobile:
                self.pg.locator("#menu-btn").tap(timeout=4000)
                if not self.until("document.querySelector('.side').classList.contains('open') && document.querySelector('.side').getBoundingClientRect().left >= 0", 3):
                    self.problem("das Menü öffnet nicht")
                    return
                self.settle(); self.check()
                if self.rnd.random() < 0.25:          # Esc closes it (a narrow window on the Mac, an iPad with keys)
                    self.pg.keyboard.press("Escape")
                    if not self.until("!document.querySelector('.side').classList.contains('open')", 2):
                        self.problem("Esc schließt das Menü nicht")
                    self.note("Menü, Esc")
                    return
                if self.rnd.random() < 0.3:          # beside it: the page behind it is shut
                    self.beside_menu()
                    return
            got = self.pick("[...document.querySelectorAll('#nav a[href^=\"#\"]')].filter(a => a.getClientRects().length && (!a.checkVisibility || a.checkVisibility()) && !a.closest('.hidden'))")
            if not got:
                return
            what = self.js("(e => e && e.getAttribute('href'))(document.querySelector('[data-cp]'))")
            if not what:          # (as above)
                return
            self.note("Menü " + what)
            if not self.press():
                return
        self.plain = not what.startswith("#help/")          # (a section of the help: the link leads to it, wherever the help was left)
        if self.c.kind == "demo" and self.js("w => DEMO_OFF.has(w.slice(1).split('/')[0])", what):
            # the demo has no settings, no setup and no log (about this Mac and the real Kontor): a link there leads to the overview
            if not self.until("S.tab === 'overview' && location.hash === '#overview'", 6):
                self.problem("Demo: %s führt nicht zur Übersicht (steht auf %s)" % (what, self.js("location.hash")))
        elif not self.until("location.hash.split('?')[0] === %s || S.tab === %s.slice(1).split('/')[0]" % (json.dumps(what), json.dumps(what)), 6):
            self.problem("Seite %s nicht erreicht (steht auf %s)" % (what, self.js("location.hash")))
        if self.settle():
            self.check()
            # now and then, under Auto-Buchungen: ✕ on a booking that waits -- drawn apart from the walk (every other case walks as it did)
            if (self.c.seed not in FOUND_CLICKS and self.c.kind in ("test", "random") and self.tab() == "bookings"
                    and random.Random("rej %d %d" % (self.c.seed, self.n)).random() < 0.5):
                self.reject_case()

    def reject_case(self):
        """✕ on a booking waiting for approval: done at the click, no question -- the note says it is under "Nicht gebucht" (a pair:
        both sides), it is no longer proposed and is listed there; now and then proposed again from there: gone from "Nicht
        gebucht" (3.18.184: the question before it gone). Listed there as shown -- day, account, kind, amount -- also a row the
        list showed only after a booking left out (recalculated, "new": the last check's list does not hold it -- an empty row
        there before): such a row chosen first, now and then one left out first to bring one."""
        pick = """() => { const rs = bkRows((BOOK.runs || {}).last_run || {}), neu = new Set(rs.filter(x => x.new && !x.gone).map(x => x.k));
            const bs = [...document.querySelectorAll('#main tr[data-key] .bk-rej')].filter(x => x.getClientRects().length);
            const b = bs.find(x => neu.has(x.closest('tr').dataset.key)) || bs[0]; if (!b) return null;
            const k = b.closest('tr').dataset.key, r = rs.find(x => x.k === k) || {v: {}};
            return [k, r.v.account_name || r.v.account || '', r.v.kind || '', !!r.new, rs.filter(x => x.k && !x.off && !x.gone && x.k !== k).map(x => x.k)]; }"""
        # (a loan's many stand folded in one row: now and then unfolded first, else only those alone are in reach)
        if random.Random("fold %d %d" % (self.c.seed, self.n)).random() < 0.7 and self.js("""(() => { const d = [...document.querySelectorAll('#main .bk-g .disc[aria-expanded=false]')].filter(x => x.getClientRects().length)[0]; if (!d) return false; d.click(); return true; })()"""):
            self.note("Zeile mit mehreren Buchungen aufgeklappt")
            self.count["Buchungen aufgeklappt"] += 1
        got = self.js("(%s)()" % pick)
        if not got:
            return
        if not got[3] and got[4] and random.Random("rej off %d %d" % (self.c.seed, self.n)).random() < 0.5:
            off = got[4][random.Random("rej which %d %d" % (self.c.seed, self.n)).randrange(len(got[4]))]
            box = self.pg.locator("#main tr[data-key=%s] .bk-on" % json.dumps(off)).first
            try:
                if box.is_visible():
                    self.note("abgewählt, dann ✕")
                    box.tap(timeout=4000) if self.mobile else box.click(timeout=4000)
                    self.settle()
                    got = self.js("(%s)()" % pick) or got
            except Exception:
                pass
        key, acct, kind, new = got[:4]
        asked = sum("Rückfrage" in x for x in self.log)
        self.note("✕ auf einer wartenden Buchung")
        self.count["✕ ohne Rückfrage"] += 1
        btn = self.pg.locator("#main tr[data-key=%s] .bk-rej" % json.dumps(key, ensure_ascii=False)).first
        try:
            btn.tap(timeout=4000) if self.mobile else btn.click(timeout=4000)
        except Exception as e:
            self.problem("✕ nicht anklickbar: %s" % str(e).splitlines()[0][:120])
            return
        if not self.until("[t('verworfen_ok'), t('verworfen_paar_ok')].includes(document.querySelector('#toast').textContent)", 8):
            self.problem("✕: kein Hinweis auf „Nicht gebucht“ (%s)" % self.js("document.querySelector('#toast').textContent")[:80])
            return
        if sum("Rückfrage" in x for x in self.log) > asked:
            self.problem("✕ fragt nach")
        if not self.until("k => !((BOOK.runs || {}).last_run || {}).proposals.some(p => p.key === k) && (BOOK.runs.not_book || []).some(x => x.key === k)", 10, key):
            self.problem("✕: %s noch vorgeschlagen oder nicht unter „Nicht gebucht“" % key[-30:])
            return
        if new:
            self.count["✕ auf neuer Zeile"] += 1
        e = self.js("k => (BOOK.runs.not_book || []).find(x => x.key === k) || {}", key)
        miss = [n for n, ok in (("Tag", e.get("date")), ("Konto", e.get("account") and (not acct or e.get("account") == acct)),
                                ("Art", e.get("kind") == kind), ("Betrag", e.get("amount") is not None)) if not ok]
        if miss:
            self.problem("✕: unter „Nicht gebucht“ ohne %s (%s%s)" % (", ".join(miss), "neue Zeile, " if new else "", key[-30:]))
        self.settle()
        if not self.js("k => !!document.querySelector('#nb-list .re-book[data-key=' + JSON.stringify(k) + ']')", key):
            self.problem("✕: unter „Nicht gebucht“ fehlt %s" % key[-30:])
        if random.Random("rej again %d %d" % (self.c.seed, self.n)).random() < 0.5:
            self.note("wieder vorschlagen")
            self.js("k => { const d = document.querySelector('#nb-list'); if (d) d.open = true; document.querySelector('#nb-list .re-book[data-key=' + JSON.stringify(k) + ']').click(); }", key)
            if not self.until("k => !(BOOK.runs.not_book || []).some(x => x.key === k)", 20, key):
                self.problem("wieder vorschlagen: %s bleibt unter „Nicht gebucht“" % key[-30:])
        if self.settle():
            self.check()

    def beside_menu(self):
        """The menu open on the iPhone: the page beside it dimmed and shut -- scrolling there moves the menu, never the page; a tap
        there only closes the menu, nothing on the page changes (also where a control lies under it)."""
        self.note("Menü, daneben")
        sig = "JSON.stringify([location.hash, S.tab, Math.round(scrollY), !!document.querySelector('#drawer.open, .dlg-back, #ctx, #assist.open'), document.querySelectorAll('#main .on, #main [open], #main :checked, #main [aria-pressed=\"true\"]').length])"
        before = self.js(sig)
        p = self.js("""f => { const x0 = Math.ceil(document.querySelector('.side').getBoundingClientRect().right) + 6;
            for (let i = 0; i + 1 < f.length; i += 2) { const x = x0 + f[i] * Math.max(1, innerWidth - x0 - 6), y = 6 + f[i + 1] * (innerHeight - 12), e = document.elementFromPoint(x, y);
              if (e && e.id === 'side-scrim') return [x, y]; } return null; }""", [self.rnd.random() for _ in range(40)])
        if not p:
            self.problem("neben dem Menü ist die Seite nicht abgedeckt")
            return
        menu = "(() => { const t = [document.querySelector('#nav'), document.querySelector('.side')]; return t.map(e => Math.round(e.scrollTop)).concat([t.some(e => e.scrollTop + e.clientHeight < e.scrollHeight - 1), t.some(e => e.scrollTop > 0)]); })()"
        if self.c.engine == "webkit":          # (Playwright has no wheel for WebKit as an iPhone: the page at least shut)
            if self.js("getComputedStyle(document.documentElement).overflowY") != "hidden":
                self.problem("die Seite hinter dem Menü ist nicht gesperrt")
        else:
            m0 = self.js(menu)
            dy = 160 if m0[2] or not m0[3] else -160
            self.pg.mouse.move(p[0], p[1]); self.pg.mouse.wheel(0, dy); self.pg.wait_for_timeout(150)
            m1 = self.js(menu)
            if json.loads(self.js(sig))[2] != json.loads(before)[2]:
                self.problem("die Seite hinter dem Menü scrollt")
            if (m0[2] or m0[3]) and m1[:2] == m0[:2]:
                self.problem("Scrollen neben dem Menü bewegt das Menü nicht")
        self.pg.touchscreen.tap(p[0], p[1])
        if not self.until("!document.querySelector('.side').classList.contains('open')", 2):
            self.problem("ein Tap neben das Menü schließt es nicht")
            return
        if self.settle():
            after = self.js(sig)
            if after != before:
                self.problem("ein Tap neben das Menü ändert die Seite: %s → %s" % (before, after))
            self.check()

    def amount_axis(self):
        """The amount axis of one of the balance sheet's charts, by the wheel and by dragging: the wheel makes the value range wider
        (down) or closer (up) and leaves the value under the pointer where it is, dragging moves the range along with the pointer and
        keeps its width; a click makes it automatic again."""
        self.settle()          # (a side window just closed: the page still gliding to its full width moves the chart under the pointer)
        ids = self.js("[...document.querySelectorAll('.bch-yax')].map(e => e.closest('svg').id).filter(i => i === 'bch-svg' || /^lc-.*-svg$/.test(i))")
        if not ids:
            return
        svg = self.rnd.choice(ids); self.note("Betragsachse von %s" % svg)
        geo = "i => { const G = i === 'bch-svg' ? BCH.geo : LC[i.slice(3, -4)].geo; return [G.min, G.max, G.P.t, G.H - G.P.b]; }"
        box = "i => { const e = document.querySelector('#' + i + ' .bch-yax'); e.scrollIntoView({block: 'center'}); const r = e.getBoundingClientRect(), s = e.closest('svg'); return [r.x, r.y, r.width, r.height, s.viewBox.baseVal.height / s.getBoundingClientRect().height]; }"
        first = self.js(geo, svg)
        for _ in range(self.rnd.randint(1, 5)):
            x, y, w, h, k = self.js(box, svg); a = self.js(geo, svg)
            py = y + a[2] / k + self.rnd.uniform(0.1, 0.9) * (a[3] - a[2]) / k; at = lambda g, p: g[1] - ((p - y) * k - g[2]) * (g[1] - g[0]) / (g[3] - g[2])
            self.pg.mouse.move(x + w / 2, py)
            if self.rnd.random() < 0.6:
                dy = self.rnd.choice((-240, -100, -30, 30, 100, 240)); self.pg.mouse.wheel(0, dy); self.note("Rad %d" % dy)
                moved, fine = 0, lambda b: (b[1] - b[0] > a[1] - a[0]) == (dy > 0) and b[:2] != a[:2]
            else:
                moved = self.rnd.choice((-60, -25, 25, 60)); self.note("ziehen %d" % moved)
                self.pg.mouse.down(); self.pg.mouse.move(x + w / 2, py + moved, steps=3); self.pg.mouse.up()
                fine = lambda b: abs((b[1] - b[0]) / (a[1] - a[0]) - 1) < 1e-6 and (b[1] > a[1]) == (moved > 0)
            self.pg.wait_for_timeout(120)
            self.until("([i, a]) => { const G = i === 'bch-svg' ? BCH.geo : LC[i.slice(3, -4)].geo; return G.min !== a[0] || G.max !== a[1]; }", 2, [svg, a])          # (under load the chart is drawn later)
            b = self.js(geo, svg)
            if not fine(b) or abs(at(b, py + moved) - at(a, py)) > (a[1] - a[0]) * 0.02:
                self.problem("Betragsachse von %s: %s → %s" % (svg, [round(v, 2) for v in a], [round(v, 2) for v in b]))
        x, y, w, h, k = self.js(box, svg); self.pg.mouse.click(x + w / 2, y + h / 2); self.pg.wait_for_timeout(120)
        if self.js(geo, svg)[:2] != first[:2]:
            self.problem("Betragsachse von %s: ein Klick macht den Wertebereich nicht wieder automatisch" % svg)
        if self.settle():
            self.check()

    def do_help_search(self, rnd):
        """The help's search: a word of the help typed letter by letter, then taken out again. No letter lets the page stand still
        (Safari's engine did for over a minute: 3.18.358); every place marked holds the word, the first is in view, its number
        is told; without the words the help is whole again, its text the same, and what was being read stays in its place."""
        words = self.js("[...new Set(document.querySelector('#help-body').textContent.toLowerCase().match(/[a-zäöüß]{4,14}/g))]")
        if not words or self.js("document.querySelector('#help-q').value") != "":
            return
        w = rnd.choice(words); self.note("Hilfe durchsucht: „%s“" % w)
        text, worst = self.js("document.querySelector('#help-body').textContent"), 0
        self.pg.locator("#help-q").focus(); self.pg.keyboard.press("Shift")          # (a key, as when typing: the page no longer held where it was left)
        put = "q => { const i = document.querySelector('#help-q'); i.focus(); i.value = q; const s = performance.now(); i.dispatchEvent(new Event('input', {bubbles: true})); document.body.offsetHeight; return performance.now() - s; }"
        for n in range(max(1, len(w) - 3), len(w) + 1):
            worst = max(worst, self.js(put, w[:n]))
        got = self.js("""() => { const m = [...document.querySelectorAll('#help-body mark.hm')], on = document.querySelector('#help-body mark.on'), r = on && on.getBoundingClientRect();
            return {n: m.length, note: document.querySelector('#help-n').textContent, seen: !on || (r.top >= 0 && r.bottom <= innerHeight + 1), lone: m.filter(x => x.closest('.hidden')).length}; }""")
        if got["n"] and (str(got["n"]) not in re.sub(r"[.,\u202f\u00a0]", "", got["note"]) or not got["seen"] or got["lone"]):
            self.problem("Hilfe durchsucht („%s“): %s" % (w, got))
        self.js("f => pageTo(Math.round((pageScroller().scrollHeight - pageScroller().clientHeight) * f))", rnd.random())
        top = "() => { const u = document.querySelector('.help-top').getBoundingClientRect().bottom, e = [...document.querySelectorAll('#help-body > *')].find(x => x.getBoundingClientRect().bottom > u); return e && pageY() > 0 ? [[...e.parentNode.children].indexOf(e), Math.round(e.getBoundingClientRect().top)] : null; }"
        at = self.js(top); worst = max(worst, self.js(put, ""))
        if self.js("document.querySelector('#help-body').textContent") != text or self.js("document.querySelectorAll('#help-body mark.hm, #help-body > .hidden').length"):
            self.problem("Hilfe nach der Suche („%s“) nicht wie zuvor" % w)
        now = at and self.js("n => Math.round(document.querySelector('#help-body').children[n].getBoundingClientRect().top)", at[0])
        end = self.js("Math.round(pageScroller().scrollHeight - pageScroller().clientHeight - pageY())")
        if at and abs(now - at[1]) > 2 and end > 1 and self.js("pageY()") > 0:
            self.problem("Hilfe: die Suche geleert, die gelesene Stelle steht auf %s statt %s" % (now, at[1]))
        if worst > 8000:
            self.problem("Hilfe durchsucht („%s“): die Seite steht %.1f s still" % (w, worst / 1000))
        self.js("pageTo(0)")
        self.count["Hilfe durchsucht"] += 1
        self.settle(); self.check()

    def do_report(self, rnd):
        """"Bericht" over balance sheet and cash flow: its window inside the screen, a period, areas and content chosen at random --
        "Vorschau" and "Erstellen" only while there is something to make, the period one every area chosen has, the preview a PDF --,
        closed by Esc, its button or a click beside it. Nothing is made (test_e2e, test_area_report)."""
        if not self.js("!!document.querySelector('#main .ar-open')"):
            return
        self.note("Bericht")
        self.js("document.querySelector('#main .ar-open').click()")
        if not self.until("!!document.querySelector('.dlg.ar .ar-period')", 10):
            return self.problem("das Fenster „Bericht“ geht nicht auf")
        self.settle(); self.check()
        now = "(() => { const d = document.querySelector('.dlg.ar'), on = c => [...d.querySelectorAll(c)].filter(x => x.checked).map(x => x.value); " \
              "return {areas: d.querySelector('.ar-area') ? on('.ar-area') : null, parts: on('.ar-part'), period: d.querySelector('.ar-period').value, " \
              "off: [...d.querySelectorAll('.ar-preview, .ar-make')].map(b => b.disabled), err: d.querySelector('.err').textContent}; })()"
        periods = self.js("api('/api/area_reports').then(r => r.periods)")
        for _ in range(rnd.randint(1, 5)):
            sel = rnd.choice([".dlg.ar [data-k]", ".dlg.ar input", ".dlg.ar input", ".dlg.ar .ar-period"])
            n = self.js("s => document.querySelectorAll(s).length", sel)
            if not n:
                continue
            if sel.endswith("period"):
                self.js("i => { const s = document.querySelector('.ar-period'); s.selectedIndex = i % s.options.length; s.dispatchEvent(new Event('change', {bubbles: true})); }", rnd.randrange(400))
            else:
                self.js("([s, i]) => document.querySelectorAll(s)[i].click()", [sel, rnd.randrange(n)])
            st = self.js(now)
            some = [p for p in st["parts"] if p != "summary"] and (st["areas"] is None or st["areas"])
            if st["off"] != [not (some and st["period"])] * 2:
                self.problem("Bericht: Vorschau und Erstellen passen nicht zur Auswahl (%s)" % st)
            if bool(st["err"]) != (not some):
                self.problem("Bericht: der Hinweis passt nicht zur Auswahl (%s)" % st)
            if st["period"] and any(st["period"] not in periods[a]["month"] + periods[a]["year"] for a in st["areas"] or []):
                self.problem("Bericht: ein Zeitraum, den ein Bereich nicht hat (%s)" % st)
        self.settle(); self.check()
        if not self.js(now)["off"][0]:
            self.js("() => { window.__was = window.open; window.open = u => { window.__pdf = u; return null; }; document.querySelector('.ar-preview').click(); window.open = window.__was; }")
            got = self.js("fetch(window.__pdf).then(async r => [r.status, r.headers.get('content-type'), (await r.arrayBuffer()).byteLength])")
            if got[:2] != [200, "application/pdf"] or got[2] < 1000:
                self.problem("die Vorschau des Berichts ist kein PDF (%s)" % got)
        how = rnd.choice(["Esc", "Schließen", "daneben"])
        self.note(how)
        if how == "Esc":
            self.pg.keyboard.press("Escape")
        elif how == "Schließen":
            self.js("document.querySelector('.dlg.ar [data-v=\"\"]').click()")
        else:
            self.pg.mouse.click(3, 3) if not self.mobile else self.pg.touchscreen.tap(3, 3)
        if not self.until("!document.querySelector('.dlg-back')", 3):
            self.problem("%s schließt das Fenster „Bericht“ nicht" % how)
            self.js("document.querySelectorAll('.dlg-back').forEach(b => b.remove())")
        self.count["Berichte"] += 1
        self.check()

    def do_toggle(self):
        """A switch of the view: an area, months or years, a level, a period, a row or section opened or closed."""
        if self.rnd.random() < 0.15 and self.js("S.tab === 'transactions' && !!document.querySelector('#uf-ent')"):
            return self.pick_area()
        if not self.mobile and self.rnd.random() < 0.1 and self.js("S.tab === 'balance' && !!document.querySelector('.bch-yax')"):
            return self.amount_axis()
        got = self.pick("[...document.querySelectorAll(%s)].filter(el => el.getClientRects().length && (!el.checkVisibility || el.checkVisibility()) && !el.disabled && getComputedStyle(el).visibility !== 'hidden')" % json.dumps(TOGGLES))
        if not got:
            return self.do_page()
        self.note("Umschalter " + got)
        if self.js("!!document.querySelector('#bereich-seg select[data-cp]')"):
            return self.choose_area()
        if self.js("!!document.querySelector('.ua-split[data-cp]')") and self.rnd.random() < 0.7:
            return self.drag_side()
        if self.js("!!document.querySelector('#ums-table .col-rs[data-cp]')"):
            return self.drag_column()
        if not self.mobile and self.js("!!document.querySelector('#ums-rows [data-cp]')") and self.rnd.random() < 0.6:
            return self.pick_rows()
        plan = self.js(PLAN_PRESS)          # "Plan": switched, and kept so at once (a reload, the Mac app quit: it opens so again)
        was = self.js("k => !!S[k]", plan) if plan else None
        if self.press() and self.settle():
            if plan:
                got = self.js("k => [!!S[k], LS.get(PLAN_KEYS[k])]", plan)
                if got != [not was, "1" if not was else "0"]:
                    self.problem("Plan (%s) von %s geschaltet: gilt %s, gemerkt %r" % (plan, "an" if was else "aus", "an" if got[0] else "aus", got[1]))
            self.check()

    def pick_rows(self):
        """Umsätze & Belege: a row clicked with ⌘ or ⇧ (as in Finder) -- it chosen when it was not, else taken out; ⇧: every row
        loaded from the one clicked or ticked last (or the one in the side panel) to it the same; the side panel open: it shows
        the selection (its count in the heading), none chosen: closed."""
        mod = self.rnd.choice(["Meta", "Shift"])
        before = self.js("""(() => { const id = +document.querySelector('#ums-rows [data-cp]').closest('tr').dataset.id, dr = document.querySelector('#drawer');
            const inPanel = dr.classList.contains('open') && /^tx:/.test(DRW.key || '') ? +DRW.key.slice(3) : null, from = SELA.id !== null ? SELA.id : inPanel;
            return {id, on: !S.sel.has(id), at: umsAt(id), from: from === null ? null : umsAt(from), open: dr.classList.contains('open'), n: S.sel.size, inPanel}; })()""")
        self.note("Zeile mit %s: %s" % ({"Meta": "⌘", "Shift": "⇧"}[mod], before["id"]))
        if not self.press(mods=[mod]):
            return
        end = time.time() + 6          # (the selection comes after the click -- the rows not loaded asked for first)
        while time.time() < end and self.js("([id, on]) => S.sel.has(id) !== on", [before["id"], before["on"]]):
            self.pg.wait_for_timeout(100)
        if not self.settle():
            return
        boxes = self.js("[...document.querySelectorAll('#ums-rows tr[data-id]')].filter(r => { const b = r.querySelector('input.sel'); return b && b.checked !== S.sel.has(+r.dataset.id); }).map(r => +r.dataset.id)")
        if boxes:
            self.problem("Umsätze mit %s: Haken anders als die Auswahl: %s" % (mod, boxes[:5]))
        span = [before["id"]]
        if mod == "Shift" and before["from"] is not None and before["at"] is not None:
            a, b = sorted([before["from"], before["at"]])
            span = self.js("([a, b]) => { const out = []; for (let i = a; i <= b; i++) { const u = UV.rows.get(i); if (u) out.push(u.id); } return out; }", [a, b])
        wrong = self.js("([ids, on]) => ids.filter(i => S.sel.has(i) !== on)", [span, before["on"]])
        if wrong:
            self.problem("Umsätze mit %s: %d Zeilen nicht %s: %s" % (mod, len(wrong), "gewählt" if before["on"] else "herausgenommen", wrong[:5]))
        if mod == "Meta" and before["n"] == 0 and before["inPanel"] not in (None, before["id"]) and not self.js("id => S.sel.has(id)", before["inPanel"]):
            self.problem("Umsätze mit ⌘: der Umsatz im Seitenfenster nicht mitgewählt")
        if before["open"]:
            got = self.js("[document.querySelector('#drawer').classList.contains('open'), DRW.key, S.sel.size]")
            if got[2] and got[:2] != [True, "sel"]:
                self.problem("Umsätze mit %s: Seitenfenster zeigt nicht die Auswahl: %s" % (mod, got))
        self.check()

    def pick_area(self):
        """Umsätze & Belege: an area chosen in the menu above the list, or all: the device keeps it (a reload, an update -- the page
        opens with it again); all areas: nothing kept. The menu says what holds (UMS_SIDE)."""
        opts = self.js("[...document.querySelector('#uf-ent').options].map(o => o.value)") or []
        if not opts:
            return
        v = self.rnd.choice(opts)
        self.note("Bereich " + (v or "alle"))
        self.js("v => { const s = document.querySelector('#uf-ent'); s.value = v; s.dispatchEvent(new Event('change', {bubbles: true})); }", v)
        if not self.settle():
            return
        kept = self.js("LS.get('kontor.umsArea') || ''")
        if kept != v:
            self.problem("Bereich %r gewählt, gemerkt %r" % (v, kept))
        self.check()

    def choose_area(self):
        """The areas as a menu (more than fit beside the title as buttons): another area chosen in it -- that area shown at once,
        the bar (menu, or buttons if they fit now) on it, never scrolling (test_data_worlds.AREA_BAR)."""
        from test_data_worlds import AREA_BAR
        now, keys = self.js("[S.area, Object.keys(S.DATA.areas)]")
        other = [k for k in keys if k != now]
        if not other:
            return self.do_page()
        k = self.rnd.choice(other)
        self.note("im Menü gewählt: Bereich %d von %d" % (keys.index(k) + 1, len(keys)))
        self.note_state()
        try:
            self.pg.select_option("#bereich-seg select", k, timeout=4000)
        except Exception as e:
            self.problem("Bereich im Menü nicht wählbar: %s" % str(e).splitlines()[0])
            return self.check()
        if not self.settle():
            return
        got = self.js("(() => { const s = document.querySelector('#bereich-seg select'), b = document.querySelector('#bereich-seg button.on'); return [S.area, s ? s.value : b ? b.dataset.b : null]; })()")
        if got != [k, k]:
            self.problem("Bereich %s gewählt, gilt %s, die Leiste zeigt %s" % (k, got[0], got[1]))
        bar = self.js(AREA_BAR)
        if bar:
            self.problem("Bereichsleiste: " + bar)
        self.check()

    def drag_side(self):
        """Umsätze & Belege: the edge of the account list dragged -- wider, narrower, or to the left (hidden; shown again by its
        button, #ua-show, and then without an edge: UMS_SIDE): it is hidden exactly when dragged past its narrowest, else as wide
        as dragged within its bounds (never dragged: the default), and the device keeps it so."""
        p = self.js("(() => { const r = document.querySelector('.ua-split').getBoundingClientRect(), a = Math.max(r.top, 64), b = Math.min(r.bottom, innerHeight - 8); return b > a ? [r.left + r.width / 2, (a + b) / 2] : null; })()")
        if not p:
            self.note("Rand nicht im Blick, übersprungen")
            return
        dx = self.rnd.choice([-500, -150, -60, 60, 150, 400])
        self.note("gezogen um %d" % dx)
        self.note_state()
        self.pg.mouse.move(p[0], p[1]); self.pg.mouse.down()
        self.pg.mouse.move(p[0] + dx / 2, p[1], steps=3); self.pg.mouse.move(p[0] + dx, p[1], steps=3); self.pg.mouse.up()
        self.rest_pointer()
        if not self.settle():
            return
        bad = self.js("""(() => { const lay = document.querySelector('.ums-layout'), nav = document.querySelector('.ums-accounts'); if (!lay) return '';
          let s = null; try { s = JSON.parse(LS.get('kontor.umsSide') || 'null'); } catch (e) {}
          const hid = lay.classList.contains('ua-hidden'), w = nav.getBoundingClientRect().width;
          if (!s || !!s.hidden !== hid) return 'gemerkt ' + JSON.stringify(s) + ', gezeigt ' + (hid ? 'ausgeblendet' : 'eingeblendet');
          const want = s.w == null ? UA.def : s.w;          // (a width only once dragged: else the default)
          if (!hid && (w < UA.min - 1 || w > UA.max + 1 || Math.abs(w - Math.min(want, lay.clientWidth * 0.5)) > 2)) return 'Breite ' + Math.round(w) + ' bei ' + want;
          return ''; })()""")
        if bad:
            self.problem("Kontenliste nach dem Ziehen: " + bad)
        self.check()

    def drag_column(self):
        """Umsätze & Belege: a column's edge dragged -- wider: as far as dragged, the columns to its right giving what they can
        (none below its least width) while the table is as wide as its room, the rest makes the table wider; narrower: as far as
        it and those before it can give, first the table narrower down to its room, then the next column takes the rest (the
        last column: only down to the room); the rest by check: UMS_TABLE. The widths kept on this device as dragged, and how
        much wider than its room the table is."""
        k = self.js("document.querySelector('#ums-table .col-rs[data-cp]').dataset.rs")
        p = self.js("(() => { const r = document.querySelector('#ums-table .col-rs[data-cp]').getBoundingClientRect(); return r.top > 60 && r.bottom < innerHeight - 4 ? [r.left + r.width / 2, r.top + r.height / 2] : null; })()")
        if not p:
            self.note("Spaltenrand nicht im Blick, übersprungen")
            return
        # the table's room at rest first: a side window closed by the step before slides out for a fifth of a second, the page widens
        # with it -- begun just now, not every engine lists it among the animations (a night, 3.18.40: measured mid-way, WebKit)
        # (and a side window the step before opened: it comes once its details are read)
        room, same, end = None, 0, time.time() + 4
        while same < 4 and time.time() < end:
            now = self.js("(() => { const t = document.querySelector('#ums-table'), d = document.querySelector('#drawer'); return t ? [t.closest('.wrap').clientWidth, t.offsetWidth, d.className, Math.round(d.getBoundingClientRect().left)] : null; })()")
            same, room = (same + 1 if now == room else 0), now
            self.pg.wait_for_timeout(80)
        if not room:
            return
        if not self.js("!!document.querySelector('#ums-table .col-rs[data-cp]')"):          # (the table drawn anew meanwhile: the edge chosen is gone)
            self.note("nicht mehr da (die Seite wurde neu gezeichnet), übersprungen")
            return
        p = self.js("(() => { const r = document.querySelector('#ums-table .col-rs[data-cp]').getBoundingClientRect(); return r.top > 60 && r.bottom < innerHeight - 4 ? [r.left + r.width / 2, r.top + r.height / 2] : null; })()")
        if not p:
            self.note("Spaltenrand nicht im Blick, übersprungen")
            return
        # ... and the edge free where it is grabbed: a window too narrow for page and side window -- it lies over the page
        if not self.js("([x, y]) => { const e = document.elementFromPoint(x, y), h = document.querySelector('#ums-table .col-rs[data-cp]'); return !!e && !!h && (e === h || h.contains(e)); }", p):
            self.note("Spaltenrand verdeckt, übersprungen")
            return
        before = self.js("({px: UMSC.geo.px.slice(), mins: UMSC.geo.mins.slice(), keys: UMSC.geo.keys.slice(), table: document.querySelector('#ums-table').offsetWidth, room: document.querySelector('#ums-table').closest('.wrap').clientWidth - UMS_SEL_W, vw: innerWidth})")
        dx = self.rnd.choice([-400, -120, -30, -5, 5, 30, 120, 400])
        dx = int(max(4 - p[0], min(dx, before["vw"] - 4 - p[0])))          # (the pointer inside the window: the edge follows it)
        if not dx:
            self.note("Spaltenrand am Fensterrand, übersprungen")
            return
        self.note("Spalte %s gezogen um %d" % (k, dx))
        self.note_state()
        self.pg.mouse.move(p[0], p[1]); self.pg.mouse.down()
        self.pg.mouse.move(p[0] + dx / 2, p[1], steps=3)
        if random.Random("drawn while dragged %d %d" % (self.c.seed, self.n)).random() < 0.3:          # (in the background, as after a sync: the edge itself is another one then)
            self.note("dabei neu gezeichnet"); self.js("route()"); self.until("!ROUTE_LIVE", 6)
        self.pg.mouse.move(p[0] + dx, p[1], steps=3); self.pg.mouse.up()
        self.rest_pointer()
        if self.js("document.documentElement.classList.contains('col-dragging')"):
            self.problem("Spalte %s losgelassen, das Ziehen hört nicht auf" % k)
        if not self.settle():
            return
        after = self.js("({px: UMSC.geo.px.slice(), keys: UMSC.geo.keys.slice(), table: document.querySelector('#ums-table').offsetWidth, kept: (() => { try { return JSON.parse(LS.get('kontor.umsCols') || 'null'); } catch (e) { return 'kaputt'; } })()})")
        if after["keys"] != before["keys"]:
            self.problem("Spalten nach dem Ziehen anders: %s statt %s" % (after["keys"], before["keys"]))
            return self.check()
        i, b0, a0, mins, inner = before["keys"].index(k), before["px"], after["px"], before["mins"], before["room"]
        fixed = set(self.js("UMS_COLS.filter(c => c.fix).map(c => c.k)") or [])
        over0, last = max(0, sum(b0) - inner), i == len(b0) - 1
        if dx > 0:          # the edge as far as dragged; the columns after it give while the table is as wide as its room
            want, grow = dx, dx - (0 if over0 > 1 else min(dx, sum(x - m for x, m in zip(b0[i + 1:], mins[i + 1:]))))
        else:               # as far as it and those before it can give (the last: down to the room); first the table narrower
            got = min(-dx if not last else min(-dx, over0), sum(x - m for x, m in zip(b0[:i + 1], mins[:i + 1])))
            want, grow = -got, -min(got, over0)
        # the edge moves as dragged, as far as the least widths let it: the columns up to it together (narrower: the dragged one, at
        # its least width those before it -- umsDrag; a night, 3.18.40, held the dragged one alone to it)
        if abs((sum(a0[:i + 1]) - sum(b0[:i + 1])) - want) > 1 or abs(sum(a0) - sum(b0) - grow) > 1 or abs(after["table"] - before["table"] - grow) > 1:
            self.problem("Spalte %s um %d gezogen: %s → %s (erwartet %+d, Tabelle %d → %d, erwartet %+d)" % (k, dx, b0, a0, want, before["table"], after["table"], grow))
        elif a0 != b0 and (not isinstance(after["kept"], dict) or [after["kept"].get("w", {}).get(c) for c in after["keys"]] != [
                None if c in fixed and a <= m else a for c, a, m in zip(after["keys"], a0, mins)]):          # (Beleg at its least width: not kept -- as at first)
            self.problem("Spaltenbreiten nicht gemerkt: %s bei %s" % (after["kept"], a0))
        elif a0 != b0 and (sum(a0) > inner + 1 and sum(a0) > sum(mins) + 1) != ("over" in after["kept"]) or "over" in (after["kept"] or {}) and abs(after["kept"]["over"] - sum(a0) / inner) > 0.001:
            self.problem("Tabelle breiter als ihr Platz nicht (richtig) gemerkt: %s bei %d px von %d" % ((after["kept"] or {}).get("over"), sum(a0), inner))
        self.check()

    def do_filter(self):
        """A filter as a pop-up button (Kategorisieren: areas, period, minimum amount): opened -- it alone, its panel inside the
        window --; now and then a choice in it (an area, a year, an amount): the panel stays open, its button says what holds now;
        closed with Esc (the focus back on its button) or a click beside it -- or left open for the next step."""
        if not self.js("!!document.querySelector('#main details.fpop')"):
            if self.rnd.random() < 0.5:
                return self.do_toggle()
            self.note("Kategorisieren")
            self.js("location.hash = '#categories'")
            if not self.until("!!document.querySelector('#main details.fpop > summary')", 10) or not self.settle():
                return
            self.check()
        if not self.js("!!document.querySelector('#main details.fpop[open]')"):
            got = self.pick("[...document.querySelectorAll('#main details.fpop > summary')].filter(el => el.getClientRects().length && (!el.checkVisibility || el.checkVisibility()))")
            if not got:
                return
            self.note("Filter " + got)
            if not self.press() or not self.settle():
                return
        k = self.js("(document.querySelector('#main details.fpop[open]') || {}).id || ''")
        if not k or self.js("document.querySelectorAll('details.fpop[open]').length") != 1:
            self.problem("Filter: nicht genau einer offen (%s)" % (k or "keiner"))
            return
        self.check()
        # now and then the page moves under the open panel -- something above its button drawn late (the chart over the
        # transactions on a slow machine, CI 3.18.44): a box of some height comes in above its row; the checks below must hold
        # then as well (it is put at its button again), and after the box is gone
        # (where its button stood: the page scrolls along, the button stays there -- or the page is at its end; a night, 3.18.48)
        shift = self.rnd.random() < 0.25 and self.js("""([k, h]) => { const d = document.getElementById(k), row = d.parentElement; if (!row || !row.parentElement) return false;
            const y = d.querySelector('summary').getBoundingClientRect().top;
            const x = document.createElement('div'); x.id = 'cp-shift'; x.style.height = h + 'px'; row.parentElement.insertBefore(x, row); return {y}; }""",
                                                       [k, self.rnd.choice([30, 120, 260, 520])])
        if shift:                            # (waited for: at its button again -- the checks below say what does not hold)
            self.note("Seite verschiebt sich unter dem Feld")
            held = """([k, y]) => { const d = document.getElementById(k); if (!d || !d.open) return null; const s = d.querySelector('summary').getBoundingClientRect(), sc = scrollParentY(d);
                return Math.abs(s.top - y) <= 1.5 || sc.scrollTop >= sc.scrollHeight - sc.clientHeight - 1 ? null : Math.round(s.top - y); }"""
            self.until("""([k, y]) => { const d = document.getElementById(k), p = d && d.querySelector('.fpop-p'); if (!p) return true; const r = p.getBoundingClientRect(), s = d.querySelector('summary').getBoundingClientRect();
                return Math.abs((r.top >= s.bottom - 0.5 ? r.top - s.bottom : s.top - r.bottom) - 6) <= 1.5 && (r.bottom <= innerHeight + 0.5 || p.scrollHeight > p.clientHeight + 1)
                    && (%s)([k, y]) === null; }""" % held, 3, [k, shift["y"]])
            moved = self.js(held, [k, shift["y"]])
            if moved:
                self.problem("Filter %s: die Seite hat sich verschoben, sein Knopf mit ihr um %d px" % (k, moved))
        out = self.js("k => { const r = document.querySelector('#' + k + ' .fpop-p').getBoundingClientRect(); return r.left < -0.5 || r.right > innerWidth + 0.5 ? [r.left, r.right, innerWidth].map(Math.round) : null; }", k)
        if out:
            self.problem("Filter %s: das Feld reicht über das Fenster %s" % (k, out))
        # ... and up and down: under the bar on top, above the window's lower edge (taller: it scrolls inside), at its button, nothing
        # over it (the sticky first header cell of a table stood above the columns' panel at the iPhone; "above" against the whole
        # toolbar went under the bar on top, 3.18.44)
        out = self.js("""k => { const d = document.getElementById(k), p = d.querySelector('.fpop-p'), r = p.getBoundingClientRect(), s = d.querySelector('summary').getBoundingClientRect(),
            bar = document.querySelector('.topbar'), top = bar && !d.closest('#drawer') ? Math.max(0, bar.getBoundingClientRect().bottom) : 0, bad = [];
            if (r.top < top - 0.5) bad.push('oben unter der Leiste ' + Math.round(r.top) + ' < ' + Math.round(top));
            if (r.bottom > innerHeight + 0.5) bad.push('unten aus dem Fenster ' + Math.round(r.bottom) + ' > ' + innerHeight);
            const gap = r.top >= s.bottom - 0.5 ? r.top - s.bottom : s.top - r.bottom; if (Math.abs(gap - 6) > 1.5) bad.push('nicht an seinem Knopf (Abstand ' + Math.round(gap) + ')');
            const rad = parseFloat(getComputedStyle(p).borderTopLeftRadius) || 0, corner = (x, y) => (x < r.left + rad || x > r.right - rad) && (y < r.top + rad || y > r.bottom - rad);          // (its rounded corners: the page behind -- a night of 3.18.146)
            for (let y = Math.max(r.top, top) + 3; y < Math.min(r.bottom, innerHeight) - 3; y += 18) for (let x = Math.max(r.left, 0) + 3; x < Math.min(r.right, innerWidth) - 3; x += 26) {
                const e = corner(x, y) ? null : document.elementFromPoint(x, y); if (e && !p.contains(e) && !e.closest('#toast, #drawer, #assist, .side, #find-bar, .as-pop, #ctx, .dlg-back, #cf-mpick, [id$="-tip"], [role="tooltip"]')) { bad.push('verdeckt bei ' + Math.round(x) + ',' + Math.round(y) + ' von ' + (e.id || e.className || e.tagName)); return bad; } }
            return bad; }""", k)
        for x in out or []:
            self.problem("Filter %s: %s" % (k, x))
        if shift:                            # the box gone again: the page as it was (the panel follows back, checked by the next step)
            self.js("() => { const x = document.getElementById('cp-shift'); if (x) x.remove(); }")
        # now and then shut and opened again: inside the window the moment it opens, before the toggle event (a task later; a look
        # in between found it below the window unplaced, a test at the iPhone, 3.18.44)
        if self.rnd.random() < 0.3:
            out = self.js("""async k => { const d = document.getElementById(k), p = d.querySelector('.fpop-p'), bar = document.querySelector('.topbar'), bad = [];
                d.open = false; p.style.cssText = ''; d.classList.remove('up'); d.querySelector('summary').click(); await null;
                const r = p.getBoundingClientRect(), top = bar && !d.closest('#drawer') ? Math.max(0, bar.getBoundingClientRect().bottom) : 0;
                if (!d.open) bad.push('nicht offen'); if (r.top < top - 0.5) bad.push('oben unter der Leiste ' + Math.round(r.top) + ' < ' + Math.round(top));
                if (r.bottom > innerHeight + 0.5 && p.scrollHeight <= p.clientHeight + 1) bad.push('unten aus dem Fenster ' + Math.round(r.bottom) + ' > ' + innerHeight);
                return bad; }""", k)
            for x in out or []:
                self.problem("Filter %s gleich beim Öffnen: %s" % (k, x))
            self.check()
        if self.rnd.random() < 0.6:          # a choice in it: the page is drawn anew, the filter stays open and says what holds
            if k in ("kz-f-amount", "uf-f-amount") and self.rnd.random() < 0.65:          # the amount: from or to typed (else expenses, income or all)
                v, end = self.rnd.choice(["", "0", "50", "1500", "99.5", "250000", "-20", "12.34", "-1500", "-0.5", "-0"]), self.rnd.choice(["min", "max"])
                self.note("%s %s €" % ("von" if end == "min" else "bis", v or "leer"))
                self.pg.locator("#%s-%s" % (k[:2], end)).fill(v, timeout=4000); self.pg.keyboard.press("Enter")
            elif k == "uf-f-kats" and self.rnd.random() < 0.4 and self.js("document.querySelectorAll('#uf-kat-list .uf-kopt').length"):          # a category ticked or taken off in the list below the field
                v = self.rnd.choice(self.js("[...document.querySelectorAll('#uf-kat-list .uf-kopt')].map(o => o.dataset.kat)"))          # (the path's own chance: a seed repeats it)
                w = self.rnd.choice(re.split(r"[\s/›]+", v.strip()) or [""]) if self.rnd.random() < 0.5 else None          # ... or found by a word of it, taken with ↓ and Enter
                self.note("Kategorie " + v + (" über „%s“, ↓ und Enter" % w if w else ""))
                if w:
                    self.pg.locator("#uf-kat-add").fill(w, timeout=4000)
                    i = self.js("v => [...document.querySelectorAll('#uf-kat-list .uf-kopt')].findIndex(o => o.dataset.kat === v)", v)
                    if i < 0:
                        self.problem("Kategorie %s nicht in der Liste zu „%s“" % (v, w))
                        return
                    for _ in range(i + 1):
                        self.pg.keyboard.press("ArrowDown")
                    self.pg.keyboard.press("Enter")
                else:
                    self.pg.locator("#uf-kat-list .uf-kopt[data-kat=%s]" % json.dumps(v, ensure_ascii=False)).click(timeout=4000)
                self.kat_typed = w
            else:
                got = self.pick("[...document.querySelectorAll('#%s .fpop-p label.chk, #%s .fpop-p #kz-seg button, #%s #kz-areas-all, #%s .fpop-p .uf-years button, #%s .fpop-p label.switch, #%s #uf-cols-std, #%s #ufq-std:not(:disabled), #%s .fpop-p .amt-dir button, #%s .fpop-p .uf-kchips button')].filter(el => el.getClientRects().length && (!el.checkVisibility || el.checkVisibility()))" % (k, k, k, k, k, k, k, k, k))
                if not got:
                    return
                self.note(got)
                if not self.press():
                    return
                # at once, before the service answers and the page is drawn anew: the button already says the choice (a click
                # path under load, WebKit: the box ticked, the button still naming the area before)
                said = self.js("k => document.getElementById(k) ? (%s)(k) : ''" % FILTER_SAYS, k)
                if said:
                    self.problem("Filter %s: der Knopf zeigt gleich nach der Wahl %s" % (k, said))
            if not self.settle():
                return
            if not self.until("k => !!document.getElementById(k) && document.getElementById(k).open && !document.querySelector('#main .loading')", 15, k):
                self.problem("Filter %s nach der Wahl nicht mehr offen" % k)
                return
            said = self.js(FILTER_SAYS, k)
            if said:
                self.problem("Filter %s: der Knopf zeigt %s" % (k, said))
            if k == "uf-f-kats":          # the categories chosen stand as chips in it, one each (all of a total: one), none below the bar
                # each category of the list whole (none cut off at the edge); found by a word and taken with the keys: the word
                # still in the field, the field still focused, the row marked -- typing goes on
                cut = self.js("[...document.querySelectorAll('#uf-kat-list .uf-kopt')].filter(o => o.scrollWidth > o.clientWidth + 1).map(o => o.dataset.kat)")
                if cut:
                    self.problem("Kategorien abgeschnitten: %s" % ", ".join(cut[:3]))
                w, self.kat_typed = getattr(self, "kat_typed", None), None
                if w and self.js("w => { const a = document.activeElement, m = document.querySelector('#uf-kat-list .uf-kopt.act'); return !(a && a.id === 'uf-kat-add' && a.value === w && m && a.getAttribute('aria-activedescendant') === m.id); }", w):
                    self.problem("Kategorien: nach ↓ und Enter nicht mehr „%s“ im Feld, mit Fokus und markierter Zeile" % w)
                chips = self.js("[document.querySelectorAll('#uf-f-kats .uf-kchips .chip').length, S.uf.kats ? (S.uf.katsLabel ? 1 : S.uf.kats.length) : 0, document.querySelectorAll('.uf-ext [data-kat-x], .uf-ext [data-kat-all]').length]")
                if chips[0] != chips[1] or chips[2]:
                    self.problem("Kategorien: %d Chips im Filter für %d gewählte, %d unter der Leiste" % tuple(chips))
            self.check()
            if self.rnd.random() < 0.4:
                return                       # left open: the next step finds it so
        if self.rnd.random() < 0.5:
            self.note("Esc")
            self.pg.keyboard.press("Escape")
            if not self.until("k => !document.getElementById(k).open && document.activeElement === document.querySelector('#' + k + ' > summary')", 3, k):
                self.problem("Esc schließt den Filter %s nicht (oder nicht zurück auf seinen Knopf)" % k)
        else:
            self.note("daneben")
            p = self.js("(() => { const r = document.querySelector('#page-title .pt').getBoundingClientRect(); return [r.left + Math.min(20, r.width / 2), r.top + r.height / 2]; })()")
            if self.mobile:
                self.pg.touchscreen.tap(p[0], p[1])
            else:
                self.pg.mouse.click(p[0], p[1])
            if not self.until("k => !document.getElementById(k).open", 3, k):
                self.problem("ein Klick daneben schließt den Filter %s nicht" % k)
        if self.settle():
            self.check()

    def do_back(self, rnd):
        """Back (now and then forward): in the Mac app its arrow before the title or its key (the menu's), in a browser its own
        history -- the step before stands where it was left: its address, scrolled as far as the walk saw it last (unless the
        page is shorter now than that place), its folded sections open as they were; the Mac app adds nothing to the browser's
        history. Where it was left: PLACES noted it when its address changed, the walk itself before its own step back or forward
        (a browser tab may have scrolled already when its address changes) -- not Kontor's own record, which would check itself.
        Every draw from rnd, the step's own (a question asked on the way too): the case's stay as they were."""
        rnd0, self.rnd = self.rnd, rnd
        try:
            self._back(rnd)
        finally:
            self.rnd = rnd0

    def _back(self, rnd):
        d = 1 if rnd.random() < 0.3 and self.js("navCan(1)") else -1
        to = self.js("d => { const s = NAV.list[NAV.i + d]; return s ? {id: s.id, h: s.h, y: s.y, open: s.open || []} : null; }", d)
        if not to:
            self.note("zurück/vor: kein Schritt")
            return
        self.note_state()
        n0, asked = self.js("history.length"), len(self.log)
        want = self.js("id => (window.__places || {})[id]", to["id"])
        here = self.js("() => { const c = NAV.list[NAV.i]; return c && NAV.shown === c ? {id: c.id, y: Math.round(pageY())} : null; }")
        if self.c.shell and rnd.random() < 0.5:
            self.note(("vor" if d > 0 else "zurück") + " (Pfeil)")
            if not self.js("""sel => { document.querySelectorAll('[data-cp]').forEach(e => delete e.dataset.cp); const b = document.querySelector(sel);
                if (!b || !b.getClientRects().length || b.disabled) return false; b.dataset.cp = '1'; return true; }""", "#hist-fwd" if d > 0 else "#hist-back"):
                self.problem("Mac-App: der Pfeil %s fehlt oder ist aus" % ("vor" if d > 0 else "zurück"))
                return
            # never before the title (it starts where the page's text does): in the sidebar, or after the title in its row
            if self.js("""() => { const h = document.querySelector('#hist'), p = document.querySelector('#page-title .pt');
                return !!p && h.closest('.topbar') !== null && (h.nextElementSibling === document.querySelector('#page-title') || h.getBoundingClientRect().left < p.getBoundingClientRect().right); }"""):
                self.problem("Mac-App: die Pfeile stehen vor dem Seitentitel")
            # in the sidebar: in its top right corner, inside it, the arrow › as far from the right edge as from the top (a low row of
            # window buttons, --ly 14: the button at the edge, the arrow then a little further from it)
            if self.js("""() => { const h = document.querySelector('#hist'), side = document.querySelector('.side'); if (h.parentElement !== side) return false;
                const s = side.getBoundingClientRect(), b = h.getBoundingClientRect(), a = document.querySelector('#hist-fwd path').getBoundingClientRect(),
                  edge = s.right - parseFloat(getComputedStyle(side).borderRightWidth), gr = edge - a.right, gt = a.top - s.top;
                return b.right > edge + .5 || b.top < s.top || !(Math.abs(gr - gt) < 1 || (edge - b.right < .5 && gr > gt && gr - gt < 3)); }"""):
                self.problem("Mac-App: die Pfeile stehen nicht gleich weit vom oberen und rechten Rand der Seitenleiste")
            if not self.press():
                return
        elif self.c.shell:
            self.note(("vor" if d > 0 else "zurück") + " (⌘%s)" % ("]" if d > 0 else "["))
            self.pg.keyboard.press("Meta+BracketRight" if d > 0 else "Meta+BracketLeft")
        else:
            # now and then the browser says so late (a busy Mac: many tasks before the hashchange), as in the night of 3.18.310 -- drawn
            # apart: the walks stay as they were
            lr = random.Random("late %d %d" % (self.c.seed, self.count["zurück/vor"]))
            lag = lr.randrange(20, 400) if lr.random() < 0.3 else 0
            self.note(("vor" if d > 0 else "zurück") + " (Browser%s)" % (", sagt es %d ms später" % lag if lag else ""))
            self.js("([d, ms]) => { window.__lag = ms; history.go(d); }", [d, lag])
        self.count["zurück/vor"] += 1
        if not self.until("location.hash.split('?')[0] === %s || (%s === '#overview' && !location.hash)" % (json.dumps(to["h"]), json.dumps(to["h"])), 6):
            if not any("Rückfrage" in line and "nein" in line for line in self.log[asked - 1:]):          # (a question answered no: it stays)
                self.problem("zurück/vor: %s nicht erreicht (steht auf %s)" % (to["h"], self.js("location.hash")))
            return
        # (the address changes first, then Safari's engine moves the page to where the other step stood, then comes the hashchange,
        # which PLACES notes: only once Kontor has taken the step is that behind us -- written before it, the place noted there
        # stood, and the step gone back to later was said to be at the wrong one: a night of 3.18.310)
        there = self.until("(NAV.list[NAV.i] || {}).id === %s" % json.dumps(to["id"]), 6)
        self.js("window.__lag = 0")          # (two steps of one address: no hashchange came)
        if not there and any("Rückfrage" in line and "nein" in line for line in self.log[asked - 1:]):
            return          # (a question answered no: it stays)
        if self.count["zurück/vor"] % 3 == 0:          # (a report just rebuilt: the page drawn anew before it stands -- still at its place)
            self.note("dabei still neu gezeichnet"); self.js("() => { quietRoute(); }")
        if here:          # (left by this step: where it stood before it)
            self.js("([id, y]) => { (window.__places = window.__places || {})[id] = y; }", [here["id"], here["y"]])
        if not self.settle():
            return
        self.stepped = True
        if self.c.shell and self.js("history.length") != n0:
            self.problem("Mac-App: zurück/vor legt Einträge im Verlauf des Browsers an")
        if self.stable():
            if want is not None:          # (a page whose parts come late goes to its place in the next frame: under load most of a second)
                self.until("y => { const sc = pageScroller(); return Math.abs(pageY() - Math.min(y, Math.max(0, sc.scrollHeight - sc.clientHeight))) <= 2; }", 3, want)
            got = self.js("""to => { const sc = pageScroller(), end = Math.max(0, sc.scrollHeight - sc.clientHeight);
                const shut = to.open.filter(k => { const d = document.querySelector('#main details[data-keep="' + CSS.escape(k) + '"]'); return d && !d.open; });
                return {y: Math.round(pageY()), end: Math.round(end), shut}; }""", to)
            if want is not None and abs(got["y"] - min(want, got["end"])) > 2:
                self.problem("zurück/vor: %s steht auf %d statt %d (Seite bis %d; gemerkt %r)" % (to["h"], got["y"], want, got["end"], to.get("y")))
            if got["shut"]:
                self.problem("zurück/vor: %s – zugeklappt, was offen war: %s" % (to["h"], ", ".join(got["shut"][:4])))
        self.check()

    def do_scroll(self):
        """Scrolled down the page (and a wide table sideways, a list in its own frame -- Umsätze & Belege: its rows drawn as they
        come into view, UMS_TABLE): what comes into view is checked too. First to its end and back: below its last content as
        much room as beside it, whatever the state (TT.END_ROOM -- it scrolls back, nothing drawn from the case's stream).
        freePlace: a hand's scroll (a wheel, a finger) lets go of a page still coming to its place; a script's does not."""
        end = self.js(TT.END_ROOM)
        if end:
            self.problem("Raum unter der Seite %s px statt %s px (wie neben ihr) – zuletzt %s in %s" % (end["room"], end["want"], end["last"], end["parent"]))
        y = self.js("f => { const sc = pageScroller(); freePlace(); pageTo(Math.round((sc.scrollHeight - sc.clientHeight) * f)); return Math.round(pageY()); }", self.rnd.random())
        v = self.js("f => { const w = [...document.querySelectorAll('#main .wrap')].find(w => w.scrollHeight > w.clientHeight + 4 && /auto|scroll/.test(getComputedStyle(w).overflowY)); if (!w) return null; w.scrollTop = Math.round((w.scrollHeight - w.clientHeight) * f); return Math.round(w.scrollTop); }",
                    self.rnd.choice([0, 1, self.rnd.random(), self.rnd.random()]))
        if v is not None:
            self.note("Liste auf %d gescrollt" % v)
            self.js("() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))")          # (drawn in the frame after the scroll: only then are its place-holders there)
            self.until("!document.querySelector('#ums-rows .vs-wait')", 3)          # (its rows loaded, if it is that list)
        x = self.js("f => { const w = [...document.querySelectorAll('#main .wrap')].find(w => w.scrollWidth > w.clientWidth + 4); if (!w) return null; w.scrollLeft = Math.round((w.scrollWidth - w.clientWidth) * f); return w.scrollLeft; }", self.rnd.random())
        self.note("gescrollt auf %d%s" % (y, "" if x is None else ", Tabelle auf %d" % x))
        self.pg.wait_for_timeout(150)
        self.check()

    def do_open(self):
        """Something that opens: a figure, a row, a card, a field, an investment in the list of all (its account: a page of its
        own) -- clicked, or focused and Enter. A side window that opens is looked at, closed (Esc, its ✕ or a click beside it)
        and, now and then, opened again: it shows what it showed."""
        if self.tab() not in SHOWING:
            return self.do_page()
        if self.c.selects and self.tab() == "transactions" and self.rnd.random() < 0.35 and self.select():
            return
        got = self.pick("""[...document.querySelectorAll('#main td, #main th, #main .nm, #main .ov-card, #main .kpi, #main .cf-heat-c, #main .cf-heat-n, #main .cf-br-row, #main a.ka-tx, #main .inv-list a, #main [tabindex="0"], #main .card[data-im]')]
            .filter(el => el.getClientRects().length && (!el.checkVisibility || el.checkVisibility()) && getComputedStyle(el).cursor === 'pointer' && !el.querySelector('input, select, textarea, button') && !el.closest('input, select, textarea, button, label, .bk-rej, [data-cmd-s]'))""")
        if not got:
            return self.do_toggle()
        # (drawn anew since it was picked: press() says so -- a night, 3.17.148: read on null)
        keys = self.rnd.random() < 0.35 and self.js("(() => { const el = document.querySelector('[data-cp]'); return !!el && el.tabIndex >= 0 && (el.matches('[tabindex=\"0\"], a, button')); })()")
        self.note(("Enter auf " if keys else "Klick auf ") + got)
        path = self.js("""(() => { const el = document.querySelector('[data-cp]'), p = [];
            for (let a = el; a && a.id !== 'main'; a = a.parentElement) p.unshift(a.tagName.toLowerCase() + ':nth-child(' + ([...a.parentElement.children].indexOf(a) + 1) + ')');
            return '#main > ' + p.join(' > '); })()""")
        # the booking of a row that stands for one (its number): Umsätze & Belege draws its rows as they come into view -- the
        # page made narrower for the panel can draw others in that place
        booking = self.js("(() => { const el = document.querySelector('[data-cp]'), r = el && el.closest('tr[data-dr-row]'); return r ? r.dataset.id || null : null; })()")
        h0 = self.js("location.hash")
        # an investment in the list of all: its page opens on its account (Ergebnis) on purpose, whatever tab it was left on
        # (a night of 3.18.278: the tab Vergleich it was left with was taken for a view it should show again)
        account = self.js("(() => { const el = document.querySelector('[data-cp]'); return !!el && !!el.closest('.inv-list a'); })()")
        if not self.press("enter" if keys else "click"):
            return
        if account:
            self.stepped = True
        if self.until(DRAWER_READY, 3):
            self.settle()
            self.drawer(path, "enter" if keys else "click", booking)
            return
        if self.js("location.hash") != h0:
            self.note("→ " + self.js("location.hash"))
        if self.settle():
            self.check()

    def select(self):
        """Umsätze & Belege: a few rows chosen by their checkboxes, then "Beleg hinzufügen …" above them -- the side window of
        the selection lists each of them (up to 100) and is looked at, closed and opened again as any other. False: no rows. A
        filter's panel left open over the rows is shut first (a night of 3.18.261, the iPhone: the search options lay on them)."""
        n = min(12, self.js("document.querySelectorAll('#ums-table tbody input.sel').length") or 0)
        if not n:
            return False
        rows = self.rnd.sample(range(n), self.rnd.randint(1, min(3, n)))
        if self.js("!!document.querySelector('#main details.fpop[open]')"):          # an open filter's panel over the rows (the iPhone): shut first, as a hand does
            self.pg.keyboard.press("Escape")
            self.until("!document.querySelector('#main details.fpop[open]')", 2)
        for i in rows:
            loc = self.pg.locator("#ums-table tbody input.sel").nth(i)
            if loc.is_checked():          # (chosen some steps before, still: a tap would take it out)
                continue
            loc.tap(timeout=4000) if self.mobile else loc.click(timeout=4000)
            self.settle()
        self.note("%d Zeile(n) gewählt" % len(rows))
        if not self.js("!!document.querySelector('#bulk-beleg') && S.sel.size > 0"):
            self.problem("über der Auswahl fehlt „Beleg hinzufügen …“")
            return True
        self.js("() => { document.querySelectorAll('[data-cp]').forEach(e => delete e.dataset.cp); document.querySelector('#bulk-beleg').dataset.cp = '1'; }")
        self.note("Beleg hinzufügen …")
        if not self.press("click"):
            return True
        if not self.until(DRAWER_READY + " && !!document.querySelector('#drawer [data-ex=\"transactions.selection\"]')", 4):
            self.problem("das Seitenfenster der Auswahl öffnet nicht")
            return True
        self.settle()
        got = self.js("[document.querySelectorAll('#drawer .dr-tx tbody tr').length, UMS.transactions.filter(u => S.sel.has(u.id)).length]")
        if got[0] != min(got[1], 100):
            self.problem("das Seitenfenster der Auswahl zeigt %d von %d gewählten Umsätzen" % tuple(got))
        # the ways to add the receipt above the list (a long one must not push them out of sight); "Foto aufnehmen" only where the
        # browser opens the camera for it -- never at the Mac, where it showed the same file window as "Datei wählen"
        if not self.js("(() => { const z = document.querySelector('#drawer #dr-drop'), l = document.querySelector('#drawer .dr-tx'); return !!(z && l && (z.compareDocumentPosition(l) & Node.DOCUMENT_POSITION_FOLLOWING)); })()"):
            self.problem("im Seitenfenster der Auswahl stehen die Wege für den Beleg nicht über der Liste")
        cam, coarse = self.js("[!!document.querySelector('#drawer #dr-cam'), matchMedia('(pointer: coarse)').matches]")
        if cam and not self.mobile:
            self.problem("„Foto aufnehmen“ am Mac (öffnet dort nur die Dateiauswahl)")
        elif self.mobile and coarse and not cam:
            self.problem("„Foto aufnehmen“ fehlt am iPhone")
        if not self.mobile and self.rnd.random() < 0.3:          # a screenshot pasted (⌘V): a receipt for each chosen row
            before = self.js("[...document.querySelectorAll('#drawer .dr-tx .pill.ok')].reduce((s, p) => s + +p.textContent, 0)")
            self.note("Bildschirmfoto eingefügt (⌘V)")
            self.js("""(() => { const dt = new DataTransfer(), px = new Uint8Array(64); crypto.getRandomValues(px);
                dt.items.add(new File([new Uint8Array([137, 80, 78, 71, 13, 10, 26, 10]), px], 'image.png', {type: 'image/png'}));
                if (document.activeElement && document.activeElement !== document.body) document.activeElement.blur();
                document.body.dispatchEvent(new ClipboardEvent('paste', {clipboardData: dt, bubbles: true, cancelable: true})); })()""")
            done = "(x => x.startsWith(t('beleg_bildschirmfoto') + ' ') || x.startsWith(t('fehler_3')))(document.querySelector('#toast').textContent)"
            if not self.until(done, 20):          # (said either way: linked, or why not -- the demo keeps nothing)
                self.problem("ein eingefügtes Bildschirmfoto wird im Seitenfenster der Auswahl nicht abgelegt")
            elif self.js("document.querySelector('#toast').textContent.startsWith(t('beleg_bildschirmfoto'))"):
                self.settle()
                after = self.js("[...document.querySelectorAll('#drawer .dr-tx .pill.ok')].reduce((s, p) => s + +p.textContent, 0)")
                if after < before:
                    self.problem("nach dem Einfügen zeigt die Liste weniger Belege (%d statt %d)" % (after, before))
        self.drawer("#bulk-beleg")
        return True

    def drawer(self, path, how_opened="click", booking=None):
        """The side window: inside the window, readable; a folded part opened; closed by Esc, its ✕ or a click beside it -- then
        opened again: it shows what it showed when it was closed."""
        self.count["Seitenfenster"] += 1
        self.check()
        self.drawer_mark(path, booking)
        if self.rnd.random() < 0.4 and self.pick("[...document.querySelectorAll('#drawer details > summary')].filter(el => el.getClientRects().length && (!el.checkVisibility || el.checkVisibility()))"):
            self.note("aufgeklappt")
            if self.press():
                self.pg.wait_for_timeout(150); self.check()
        before = self.js(SNAP, "#drawer")
        # money in transit: also by the figure that opened it -- closed, and it stays closed (before, it opened again at once)
        same = self.js("/^transit/.test(DRW.key || '')") and self.js(REACHED, path)
        # a booking: its row too closes it; another booking's row shows that one in its place -- the panel never closed meanwhile
        # (a press that closed it first widened the page, the rows moved under the pointer, the click opened nothing). Under
        # Umsätze & Belege the list's rows, under Kategorisieren (Offen, Auffällig) the transactions of the groups shown
        rows = "#ums-rows" if self.js("!!document.querySelector('#ums-rows')") else "#main .kz-tx tbody"
        cell = lambda b: "%s tr[data-dr-row][data-id='%s'] %s" % (rows, b, "td.c-name" if rows == "#ums-rows" else "td.kz-zweck")
        mine = booking is not None and self.js("b => DRW.key === 'tx:' + b", booking)
        if mine and self.js(REACHED, cell(booking)):
            same, path = True, cell(booking)
        others = [b for b in (self.js("q => [...document.querySelectorAll(q + ' tr[data-dr-row]')].map(r => r.dataset.id)", rows) if mine and not self.mobile else [])
                  if b != booking and self.js(REACHED, cell(b))]
        # ... or ↓ / ↑ (at the Mac): the booking below / above it in its place -- only in the list of Umsätze & Belege (its rows
        # loaded there before stay known on Kategorisieren: not a list the keys go through)
        arrows = mine and not self.mobile and rows == "#ums-rows" and self.js("b => umsIndex(+b) >= 0", booking)
        how = self.rnd.choice(["Esc", "Esc", "✕", "daneben"] + (["dieselbe Stelle"] * 2 if same else []) + (["andere Zeile"] * 2 if others else [])
                              + (["Pfeiltaste"] * 2 if arrows else []))
        if how == "andere Zeile":
            return self.drawer_other(self.rnd.choice(others), cell)
        if how == "Pfeiltaste":
            return self.drawer_arrow(booking, cell)
        if how == "Esc":
            self.pg.keyboard.press("Escape")
        elif how == "dieselbe Stelle":
            loc = self.pg.locator(path).first
            loc.tap(timeout=4000) if self.mobile else loc.click(timeout=4000)
        elif how == "✕":
            loc = self.pg.locator("#drawer .close").first
            loc.tap(timeout=4000) if self.mobile else loc.click(timeout=4000)
        else:          # beside it: on the page's title (nothing there opens or leads away)
            if self.js("document.querySelector('#drawer').getBoundingClientRect().left < document.querySelector('#page-title').getBoundingClientRect().left + 20"):
                how = "Esc"; self.pg.keyboard.press("Escape")          # (the side window fills the screen: nothing beside it)
            else:
                t = self.pg.locator("#page-title")
                t.tap(position={"x": 4, "y": 4}, timeout=4000) if self.mobile else t.click(position={"x": 4, "y": 4}, timeout=4000)
        self.note("zu mit " + how)
        if not self.until("!document.querySelector('#drawer').classList.contains('open')", 3):
            if not self.js("typeof drawerDirty === 'function' && drawerDirty()"):
                self.problem("das Seitenfenster schließt nicht (%s)" % how)
            return
        if how == "dieselbe Stelle":
            self.pg.wait_for_timeout(400)
            if self.js("document.querySelector('#drawer').classList.contains('open')"):
                self.problem("das Seitenfenster öffnet beim Klick auf dieselbe Stelle gleich wieder")
                return
        if self.settle():
            self.check()
        if self.rnd.random() < 0.5 or not before:
            return
        # (the row of its booking, wherever it stands now -- the list draws its rows as they come into view: in its old place
        # another one, a night of 3.18.146)
        again = """([p, b]) => { const r = b != null ? [...document.querySelectorAll('#main tr[data-dr-row]')].find(x => x.dataset.id === b) : null;
            return b != null ? (r ? r.querySelector('td:nth-child(2)') || r : null) : document.querySelector(p); }"""
        if not self.js("a => !!(%s)(a)" % again, [path, booking]):
            return
        self.js("a => { document.querySelectorAll('[data-cp]').forEach(e => delete e.dataset.cp); (%s)(a).dataset.cp = '1'; }" % again, [path, booking])
        self.note("wieder geöffnet")
        was = self.js("typeof CF !== 'undefined' && CF.armed || ''")
        if not self.press(how_opened):
            return
        # by touch the first tap on a month or a cell of the cash flow's charts shows its numbers, the second acts -- each time
        # anew, also after its side window was closed (armed by this very tap: a cell tapped once on the cash flow page and
        # left there stays armed, whatever is tapped on another page later -- the night after 3.17.131 took a row of the
        # transactions for it)
        armed = "w => (%s) && CF.armed !== w" % ARMED
        if self.mobile and how_opened == "click" and self.until("w => (%s) && CF.armed !== w || document.querySelector('#drawer').classList.contains('open')" % ARMED, 2, was or "-") and self.js(armed, was or "-"):
            if not self.js(TIP_SHOWN):
                self.problem("das erste Tippen zeigt die Zahlen der Stelle nicht")
            self.note("zweites Tippen")
            if not self.press(how_opened):
                return
        if not self.until(DRAWER_READY, 4):
            self.problem("das Seitenfenster öffnet beim zweiten Mal nicht")
            return
        self.settle()
        self.count["wieder geöffnet"] += 1
        again = self.js(SNAP, "#drawer")
        diff = {k: (before[k], again[k]) for k in again if before.get(k) != again[k] and k not in ("y", "mid")}
        if diff:
            self.problem("Seitenfenster beim erneuten Öffnen nicht wie zuvor: %s" % json.dumps(diff, ensure_ascii=False)[:600])
        self.check()
        self.pg.keyboard.press("Escape")
        self.until("!document.querySelector('#drawer').classList.contains('open')", 3)
        self.settle()          # (the page beside it wide again: a button pressed meanwhile moved from under the pointer, a night of 3.18.261)

    def drawer_other(self, other, cell):
        """Umsätze & Belege or Kategorisieren, a booking in the side window: another booking's row pressed as a hand does (the
        button held a moment, where the row stood when pressed) -- the side window shows that one, never closed meanwhile, its
        row marked; then closed with Esc."""
        self.note("andere Zeile: %s" % other)
        self.js("""() => { window.__shut = 0; window.__shutMo = new MutationObserver(() => { if (!document.querySelector('#drawer').classList.contains('open')) __shut++; });
            __shutMo.observe(document.querySelector('#drawer'), {attributes: true, attributeFilter: ['class']}); }""")
        self.note_state()
        bb = self.pg.locator(cell(other)).first.bounding_box()
        if not bb:
            self.js("() => __shutMo.disconnect()")
            return
        self.pg.mouse.move(bb["x"] + min(8, bb["width"] / 2), bb["y"] + bb["height"] / 2); self.pg.mouse.down(); self.pg.wait_for_timeout(120); self.pg.mouse.up()
        ok = self.until("b => DRW.key === 'tx:' + b && (%s)" % DRAWER_READY, 4, other)
        shut = self.js("() => { __shutMo.disconnect(); return __shut; }")
        if not ok:
            self.problem("eine andere Umsatzzeile bei offenem Seitenfenster: zeigt sie nicht (%s)" % json.dumps(self.js("[document.querySelector('#drawer').classList.contains('open'), DRW.key]")))
            return
        if shut:
            self.problem("eine andere Umsatzzeile bei offenem Seitenfenster: es schloss sich dazwischen")
        self.count["Seitenfenster gewechselt"] += 1
        self.settle()
        self.drawer_mark(cell(other), other)
        self.check()
        self.pg.keyboard.press("Escape")
        self.until("!document.querySelector('#drawer').classList.contains('open')", 3)

    def drawer_arrow(self, booking, cell):
        """Umsätze & Belege, a booking in the side window: ↓ or ↑, now and then several at once (as held) -- the side window
        shows the booking that far below or above it in the list (the list's first or last: it stays there), never closed
        meanwhile, its row marked and in view below the list's heading; then closed with Esc."""
        k, down = self.rnd.choice([1, 1, 1, 2, 5, 12]), self.rnd.random() < 0.6
        i0, n = self.js("b => [umsIndex(+b), UMS.hits]", booking)
        j = max(0, min(n - 1, i0 + (k if down else -k)))
        self.note("Pfeiltaste %s × %d (Zeile %d → %d)" % ("↓" if down else "↑", k, i0, j))
        self.js("""() => { window.__shut = 0; window.__shutMo = new MutationObserver(() => { if (!document.querySelector('#drawer').classList.contains('open')) __shut++; });
            __shutMo.observe(document.querySelector('#drawer'), {attributes: true, attributeFilter: ['class']}); }""")
        self.note_state()
        self.js("() => { const a = document.activeElement; if (a && a.closest && a.closest('#drawer, #assist, input, textarea, select')) a.blur(); }")          # (the keys of a field or of the panel stay theirs)
        for _ in range(k):
            self.pg.keyboard.press("ArrowDown" if down else "ArrowUp")
        ok = self.until("j => !UMS_STEP.busy && UV.rows.has(j) && DRW.key === 'tx:' + UV.rows.get(j).id && (%s)" % DRAWER_READY, 6, j)
        shut = self.js("() => { __shutMo.disconnect(); return __shut; }")
        if not ok:
            self.problem("Pfeiltaste bei offenem Seitenfenster: zeigt nicht den Umsatz %d Zeilen %s (%s)" % (
                abs(j - i0), "darunter" if down else "darüber", json.dumps(self.js("[document.querySelector('#drawer').classList.contains('open'), DRW.key, UMS_STEP]"))))
            return
        if shut:
            self.problem("Pfeiltaste bei offenem Seitenfenster: es schloss sich dazwischen")
        self.count["Seitenfenster mit Pfeiltaste"] += 1
        self.settle(); self.pg.wait_for_timeout(400)          # (the panel's own reveal, 320 ms after it)
        other = str(self.js("j => UV.rows.get(j).id", j))
        self.drawer_mark(cell(other), other)
        seen = self.js("""j => { const tr = document.querySelector("#ums-rows tr[data-i='" + j + "']"); if (!tr) return 'nicht gezeichnet';
            const w = tr.closest('.wrap'), r = tr.getBoundingClientRect(), own = w.scrollHeight > w.clientHeight + 1;
            const top = own ? w.getBoundingClientRect().top + w.clientTop + document.querySelector('#ums-table thead').getBoundingClientRect().height : Math.max(0, document.querySelector('.topbar').getBoundingClientRect().bottom);
            const bottom = own ? w.getBoundingClientRect().top + w.clientTop + w.clientHeight : (pageScroller() === document.scrollingElement ? innerHeight : pageScroller().getBoundingClientRect().bottom);
            return r.top >= top - 1 && r.bottom <= bottom + 1 ? '' : [Math.round(r.top), Math.round(r.bottom), Math.round(top), Math.round(bottom)].join(' '); }""", j)
        if seen:
            self.problem("Pfeiltaste bei offenem Seitenfenster: die Zeile des Umsatzes nicht im Bild (%s)" % seen)
        self.check()
        self.pg.keyboard.press("Escape")
        self.until("!document.querySelector('#drawer').classList.contains('open')", 3)

    def drawer_mark(self, path, booking=None):
        """What the side window shows is marked on the page, and only that: opened from a row that stands for one thing (a
        booking, data-dr-row), the whole row with a frame of all its cells -- never the cell clicked; the row of that booking,
        wherever it stands now. A figure (a cell, a heat-map cell) with a frame that is seen -- also with the focus on it."""
        bad = self.js("""([p, b]) => { const el = document.querySelector(p), m = [...document.querySelectorAll('.dr-src')],
                row = b != null ? [...document.querySelectorAll('#main tr[data-dr-row]')].find(r => r.dataset.id === b) || null : el && el.closest('tr[data-dr-row]');
            if (m.length > 1) return 'mehrere: ' + m.map(e => e.tagName + '.' + e.className).join(', ');
            if (!row) return m.length && getComputedStyle(m[0]).outlineStyle === 'none' ? 'Zahl: ' + m[0].tagName + '.' + m[0].className : '';
            if (m[0] !== row) return m.length ? 'markiert ist ' + m[0].tagName + '.' + m[0].className + ', nicht die Zeile' : 'nichts markiert';
            const td = row.querySelector('td.c-name, td:nth-child(2)');
            return td && !getComputedStyle(td).boxShadow.includes('inset') ? 'ohne Rahmen' : ''; }""", [path, booking])
        if bad.startswith("Zahl: "):
            self.problem("was das Seitenfenster zeigt, ist markiert, aber ohne sichtbaren Rahmen (%s)" % bad[6:])
        elif bad:
            self.problem("die Zeile des Seitenfensters ist nicht markiert (%s)" % bad)

    def do_dialog(self):
        """A question of Kontor's own (a short or a long one, two or three answers; or the password asked again): inside the
        window, readable, the first answer focused -- Enter takes it, Esc or a click beside it takes none."""
        long = self.rnd.random() < 0.4
        msg = ("Sollen die %d Umsätze von „Beispiel Vermögensverwaltung GmbH & Co. KG – Objekt Südhang, Bauabschnitt II“ in MoneyMoney die Kategorie wechseln?" % self.rnd.randint(2, 999)) if long else "Wirklich?"
        if self.rnd.random() < 0.3:
            self.note("Passwort-Dialog")
            self.js("m => { window.__dlg = undefined; askPassword(m).then(v => { window.__dlg = v; }); }", msg)
            if not self.until("!!document.querySelector('.dlg .dlg-pw') && document.activeElement === document.querySelector('.dlg .dlg-pw')", 3):
                self.problem("der Passwort-Dialog hat nicht den Fokus im Feld")
            self.settle(); self.check()
            if self.rnd.random() < 0.5:
                self.pg.keyboard.type("nur-ein-test"); self.pg.keyboard.press("Enter"); want, how = "nur-ein-test", "Enter"
            else:
                self.pg.keyboard.press("Escape"); want, how = None, "Esc"
        else:
            opts = [["a", "Überschreiben"], ["b", "Nur neue Umsätze"]][: self.rnd.choice([1, 2])]
            self.note("Dialog mit %d Antworten%s" % (len(opts) + 1, ", lang" if long else ""))
            self.js("([m, o]) => { window.__dlg = undefined; choose(m, o).then(v => { window.__dlg = v; }); }", [msg, opts])
            if not self.until("!!document.querySelector('.dlg') && document.activeElement === document.querySelector('.dlg button')", 3):
                self.problem("der Dialog hat nicht den Fokus auf der ersten Antwort")
            self.settle(); self.check()
            how = self.rnd.choice(["Enter", "Esc", "daneben"])
            if how != "daneben" and random.Random("dialog words %d %d" % (self.c.seed, self.n)).random() < 0.5:          # (a stream of its own) a click on its words first: they take no focus, and the keys still answer
                self.js("document.activeElement.blur()"); self.note("Klick auf den Text")
            if how == "Enter":
                self.pg.keyboard.press("Enter"); want = opts[0][0]
            elif how == "Esc":
                self.pg.keyboard.press("Escape"); want = None
            else:
                self.pg.mouse.click(3, 3) if not self.mobile else self.pg.touchscreen.tap(3, 3); want = None
        self.note(how)
        if not self.until("window.__dlg !== undefined && !document.querySelector('.dlg-back')", 3):
            self.problem("%s schließt den Dialog nicht" % how)
            self.js("document.querySelectorAll('.dlg-back').forEach(b => b.remove())")
            return
        self.count["Dialoge"] += 1
        got = self.js("window.__dlg")
        if got != want:
            self.problem("%s im Dialog gab %r statt %r" % (how, got, want))
        self.check()

    def do_tab(self, rnd):
        """Tab (now and then ⇧Tab) a few stops on, over the page as the last step left it: what has the focus is in the window and
        not wholly behind a bar that stays there (WCAG 2.4.11), and every kind of control shows it (TT.FOCUS, each kind once a case)."""
        self.settle()
        key = "Shift+Tab" if rnd.random() < 0.25 else "Tab"
        n = rnd.randint(4, 14)
        self.note("%d-mal %s" % (n, key)); self.count["Tab"] += n
        if rnd.random() < 0.5:          # from somewhere in the page, not from its start
            self.js("k => { const l = [...document.querySelectorAll('#main button, #main a[href], #main input, #main select, #main summary, #main [tabindex=\"0\"]')].filter(e => e.getClientRects().length && !e.disabled); if (l.length) l[Math.floor(k * l.length)].focus(); }", rnd.random())
        for _ in range(n):
            self.pg.keyboard.press(key); self.pg.wait_for_timeout(20)
            got = self.js(FOCUS_AT)
            if got and "außerhalb" in got:          # (Safari's engine brings the field into view a few frames after it has the focus: looked at once more)
                self.pg.wait_for_timeout(400); got = self.js(FOCUS_AT)
            if got:
                self.problem("%s: %s" % (key, got)); break
        for x in self.js(TT.FOCUS, [None, True])[:4]:
            self.problem("Fokus nicht zu sehen: %s" % x)
        # a switch of the pages with figures worked with Space: the page is drawn anew, the focus stays on it (keyHeld, app.js)
        ids = self.js("['balance', 'cashflow', 'planning', 'transactions'].includes(S.tab) ? [...document.querySelectorAll('#main input[type=checkbox][id]')]"
                      ".filter(x => (x.labels[0] || x).checkVisibility() && !x.disabled).map(x => x.id) : []")
        if ids and rnd.random() < 0.4:
            i = rnd.choice(ids)
            self.pg.keyboard.press("Tab"); self.js("i => { document.getElementById(i).focus(); return 0; }", i)
            self.note("Leertaste auf #%s" % i)
            self.pg.keyboard.press("Space"); self.settle()
            now = self.js("i => { const x = document.getElementById(i), a = document.activeElement; return x && x.checkVisibility() && a !== x ? a.tagName + '#' + a.id : null; }", i)
            if now:
                self.problem("nach der Leertaste auf #%s steht der Fokus auf %s" % (i, now))

    def do_point(self, rnd):
        """A reference on the iPhone: the crosshair in the chat steps it aside, a tap on the page takes what is tapped as the
        reference -- it opens and changes nothing there -- and the chat is back with it; or it is ended by its button. No crosshair on
        a page the assistant never reads."""
        self.js("asShow(true)")
        blind = self.js("AS_HIDDEN.includes(S.tab)")
        if not self.until("!!document.querySelector('#as-point')", 4) or (self.js("getComputedStyle(document.querySelector('#as-point')).display") == "none") != blind:
            self.problem("das Fadenkreuz im Assistenten %s" % ("steht auf einer Seite, die er nicht liest" if blind else "fehlt"))
        if blind:
            return self.tidy()
        self.settle()
        refs, was = self.js("AS.refs.length"), self.js("location.hash")
        self.js("(() => { if (window.__taps === undefined) window.addEventListener('click', () => { window.__taps++; }, true); window.__taps = 0; })()")          # (before Kontor's own, which lets nothing past it)
        self.pg.locator("#as-point").tap(timeout=4000)
        if not self.until("!!document.querySelector('#as-pointing') && !document.querySelector('#assist').classList.contains('open')", 3):
            return self.problem("das Fadenkreuz beginnt nichts")
        self.settle()
        spots = self.js("""() => [...document.querySelectorAll('#main [data-ex] td, #main [data-ex] th, #main [data-ex] .kpi, #main .ov-card, #main .lc, #main .cf-card, #main button')]
            .map(el => { const r = el.getBoundingClientRect(), x = r.left + r.width / 2, y = r.top + r.height / 2; return [Math.round(x), Math.round(y), r]; })
            .filter(([x, y, r]) => r.width > 4 && r.height > 4 && x > 4 && x < innerWidth - 4 && y > 70 && y < innerHeight - 90 && !!(document.elementFromPoint(x, y) || document.body).closest('#main')).map(([x, y]) => [x, y])""")
        if not spots or rnd.random() < 0.2:
            self.note("Stelle zeigen abgebrochen")
            self.pg.locator("#as-pointing button").tap(timeout=4000)
        else:
            x, y = rnd.choice(spots)
            self.note("Stelle zeigen bei %d/%d" % (x, y))
            self.js("window.__taps = 0")
            self.pg.touchscreen.tap(x, y)
            if not self.until("window.__taps > 0", 4):          # (a busy machine: what was touched drawn anew before the finger was up -- no click comes of it, one taps again)
                self.pg.touchscreen.tap(x, y)
                if not self.until("window.__taps > 0", 4):
                    self.problem("ein Tipp auf die Seite kommt beim Zeigen nicht an")
            if not self.until("!document.querySelector('#as-pointing')", 1.5):          # (nothing there a question could refer to: said so)
                if not self.js("!document.querySelector('#toast').classList.contains('hidden')"):
                    self.problem("eine Stelle ohne Bezug sagt nichts")
                self.pg.locator("#as-pointing button").tap(timeout=4000)
            elif self.js("AS.refs.length") != min(refs + 1, self.js("REF_MAX")) and self.js("AS.refs.length") != refs:
                self.problem("die gezeigte Stelle steht nicht im Chat")
        if not self.until("!document.querySelector('#as-pointing') && document.querySelector('#assist').classList.contains('open')", 3):
            self.problem("nach dem Zeigen kommt der Chat nicht zurück")
        if self.js("location.hash") != was or self.js("document.querySelector('#drawer').classList.contains('open')"):
            self.problem("das Zeigen hat auf der Seite etwas geöffnet")
        self.js("n => { AS.refs = AS.refs.slice(0, n); asRefsDraw(); }", refs)          # (the case's own reference stays the one it knows)
        self.count["Stelle gezeigt"] += 1
        self.tidy(); self.settle(); self.check()

    def do_ref(self):
        """A reference: a right click on a figure, a row, a heading or a chart -- its menu inside the window; Esc closes it, Enter
        takes its first entry (copy); with the assistant: "Im Chat fragen" puts it before the question, and a click on it later
        goes back there. (On the iPhone, without a right click: do_point.)"""
        if self.ref and self.rnd.random() < 0.5:
            return self.back_to_ref()
        if self.mobile:
            return self.do_open()
        got = self.pick("""[...document.querySelectorAll('#main [data-ex] td, #main [data-ex] th, #main [data-ex] .kpi, #main [data-ex] .ov-card, #main [data-ex] .lc, #main [data-ex] .cf-card, #drawer.open [data-ex] td')]
            .filter(el => { const r = el.getBoundingClientRect(); return r.width > 4 && r.height > 4 && r.top > 60 && r.bottom < innerHeight - 4 && (!el.checkVisibility || el.checkVisibility()) && (el.textContent || '').trim(); })""")
        if not got:
            return self.do_open()
        self.note("Rechtsklick auf " + got)
        if not self.press(button="right"):
            return
        if not self.until("!!document.querySelector('#ctx button')", 2):
            self.note("kein Menü")
            return self.check()
        self.settle(); self.check()
        self.count["Rechtsklicks"] += 1
        if self.js("getComputedStyle(document.querySelector('#ctx')).animationName") != "none":          # (here with a mouse: at once, as macOS's menus)
            self.problem("das Menü des Rechtsklicks erscheint mit der Maus nicht sofort")
        items = self.js("[...document.querySelectorAll('#ctx button')].map(b => b.textContent.trim())")
        if self.js("document.activeElement && document.activeElement.closest('#ctx') === null"):
            self.problem("das Menü des Rechtsklicks hat nicht den Fokus")
        chat = [i for i in items if i in ("Im Chat fragen", "Ask in the chat")]
        quick = [i for i in items if i in ("Kurz erklären", "Explain briefly")]
        copy = items and ("kopieren" in items[0] or items[0].lower().startswith("copy"))
        row = [i for i in items if i in ("Details", "Auswählen", "Select", "Nicht mehr auswählen", "Deselect")]          # (a row of Umsätze & Belege)
        rid = self.js("(() => { const r = (document.querySelector('[data-cp]') || document.body).closest('#ums-table tbody tr[data-id]'); return r ? +r.dataset.id : null; })()")
        how = self.rnd.choice((["chat", "chat"] if chat else []) + (["quick"] if quick else []) + ["Esc"] + (["Enter"] if copy else []) + (["row"] if row and rid is not None else []))
        self.note(how)
        if how == "row":
            pick, was = self.rnd.choice(row), self.js("i => S.sel.has(i)", rid)
            self.note(pick)
            self.pg.locator("#ctx button:text-is(%s)" % json.dumps(pick)).click(timeout=4000)
            if pick == "Details" and not self.until("document.querySelector('#drawer').classList.contains('open')", 3):
                self.problem("„Details“ im Menü der Zeile öffnet nichts")
            elif pick != "Details" and not self.until("([i, w]) => S.sel.has(i) !== w", 3, [rid, was]):
                self.problem("„%s“ im Menü der Zeile ändert die Auswahl nicht" % pick)
            self.settle()
        elif how == "quick":
            # "Kurz erklären": a small box at the pointer -- "Liest ein … %" or "Denkt nach …" while it runs, then the answer;
            # inside the window, over nothing it hides by mistake (check), and Esc closes it and ends the answer
            self.pg.locator("#ctx button", has_text=quick[0]).click(timeout=4000)
            if not self.until("!!document.querySelector('.as-pop')", 3):
                self.problem("„Kurz erklären“ öffnet keinen Kasten")
                return self.check()
            if not self.until("!!document.querySelector('.as-pop .as-pop-b .as-t, .as-pop .as-pop-b .banner, .as-pop .as-pop-b .muted') && !QK.job", 30):
                self.problem("„Kurz erklären“ antwortet nicht: %s" % self.js("(document.querySelector('.as-pop .as-pop-b') || {}).textContent || ''")[:80])
            elif self.js("!!document.querySelector('.as-pop .as-pop-b .banner')"):
                self.problem("„Kurz erklären“ meldet einen Fehler: %s" % self.js("document.querySelector('.as-pop .as-pop-b').textContent")[:120])
            self.count["Kurzerklärungen"] += 1
            self.check()
            # an answer: under it only the way on into the chat -- no second, slower answer in the box (it never thinks)
            if self.js("!!document.querySelector('.as-pop .as-pop-b .as-t')"):
                shown = self.js("[...document.querySelectorAll('.as-pop button')].filter(b => b.offsetWidth).map(b => b.className)")
                if shown != ["icon as-pop-x", "ghost small as-pop-chat"]:
                    self.problem("der Kasten der Kurzerklärung zeigt andere Knöpfe als ✕ und „Im Chat weiterfragen“: %s" % shown)
            self.pg.keyboard.press("Escape")
            if not self.until("!document.querySelector('.as-pop') && !QK.job", 3):
                self.problem("Esc schließt den Kasten der Kurzerklärung nicht")
        elif how == "Esc":
            self.pg.keyboard.press("Escape")
            if not self.until("!document.querySelector('#ctx')", 2):
                self.problem("Esc schließt das Menü des Rechtsklicks nicht")
        elif how == "Enter":
            self.pg.keyboard.press("Enter")
            if not self.until("!document.querySelector('#ctx')", 2):
                self.problem("Enter wählt im Menü des Rechtsklicks nichts")
        else:
            self.pg.locator("#ctx button", has_text=chat[0]).click(timeout=4000)
            if not self.until("!!document.querySelector('#assist.open #as-refs .as-ref')", 4):
                self.problem("der Bezug steht nicht vor der Frage")
                return
            self.count["Bezüge"] += 1
            self.ref = self.js("(() => { const r = AS.refs[AS.refs.length - 1]; return {i: AS.refs.length - 1, route: (r.go || {}).route || '', label: r.label, mark: !!((r.go || {}).mark || {}).text, uf: JSON.stringify(S.uf || null), kz: KZ_FILTERS}; })()".replace("KZ_FILTERS", KZ_FILTERS))
            if re.search(r"\d\d\.\d\d\.\d{4}\d\d\.\d\d\.\d\d", self.ref["label"]):          # a transaction's date: once, in full (the cell holds both forms)
                self.problem("der Bezug nennt das Datum doppelt: " + self.ref["label"][:60])
            self.settle()
        self.check()

    def back_to_ref(self):
        """A click on the reference before the question: back to its page, the figure or row marked."""
        if not self.js("AS.open"):
            self.js("asShow(true)"); self.pg.wait_for_timeout(200)
        if not self.js("i => !!document.querySelector('#as-refs .as-ref-go[data-r=\"' + i + '\"]')", self.ref["i"]):
            self.ref = None
            return
        self.js("i => { document.querySelectorAll('[data-cp]').forEach(e => delete e.dataset.cp); document.querySelector('#as-refs .as-ref-go[data-r=\"' + i + '\"]').dataset.cp = '1'; }", self.ref["i"])
        self.note("zurück zum Bezug „%s“" % self.ref["label"][:40])
        # the mark of a click before still there (it fades after 12 s) and its "no longer found": taken away first, as if faded -- else
        # the wait below ends on them at once, and the look after falls into the moment the same page is drawn anew, before Kontor
        # marks it again (a night, WebKit: clicked twice in a row, "marks nothing"; 3.17.164)
        self.js("""(() => { document.querySelectorAll('.as-mark, .as-mark-svg').forEach(e => e.classList.remove('as-mark', 'as-mark-svg'));
            const b = document.querySelector('#toast'); if (b && b.textContent === t('ki_ref_nicht_gefunden')) b.classList.add('hidden'); })()""")
        if not self.press():
            return
        if self.ref["route"].startswith("#transactions"):
            self.stepped = True          # (its list placed where the reference was made: its rows drawn there, not where it was left)
        if self.ref["route"] and not self.until("r => location.hash.split('?')[0] === r.split('?')[0]", 6, self.ref["route"]):
            self.problem("der Bezug führt nicht zurück nach %s (steht auf %s)" % (self.ref["route"], self.js("location.hash")))
        elif self.ref["mark"]:
            self.until("(%s) || (%s)" % (MARKED, NOT_FOUND), 4)
            if self.js(MARKED):
                pass
            elif self.ref.get("stale") and self.js(NOT_FOUND):
                # the rules were saved since: other bookings, the row or figure may be gone -- then Kontor says so, and marks nothing
                self.note("die Stelle gibt es nach den geänderten Regeln nicht mehr – gemeldet")
            elif self.ref["route"].startswith("#transactions") and self.js("JSON.stringify(S.uf || null)") != self.ref.get("uf") and self.js(NOT_FOUND):
                # the list's filters changed since (another account in the list beside it, say): the row is not in it -- said so, as
                # for a row gone (a reference keeps where it points, not the filters; a night, 3.18.40)
                self.note("die Zeile steht nach den geänderten Filtern nicht in der Liste – gemeldet")
            elif self.ref["route"].startswith("#categories") and self.js(KZ_FILTERS) != self.ref.get("kz") and self.js(NOT_FOUND):
                # Kategorisieren's filters changed since (area, amount, how likely: "Wahrscheinlich"): its group not among those
                # shown -- said so, as above (a night of 3.18.278)
                self.note("die Zeile steht nach den geänderten Filtern nicht unter Kategorisieren – gemeldet")
            else:
                self.problem("der Bezug „%s“ markiert dort nichts im Blick" % self.ref["label"][:40])
        if self.settle():
            self.check()

    def do_panel(self):
        """The assistant's panel opened or closed beside the page (the page gets narrower)."""
        if not self.js("typeof asOn === 'function' && asOn() && S.tab !== 'assistant'"):
            return self.do_scroll()
        # now and then "Empfohlene Kategorien" (Konten & Regeln → Cashflow-Positionen) opened first: its card narrower or wider with
        # the panel -- the recommendations wrap only where they do not fit on one line (a night, 3.18.48: the table beside the card);
        # drawn apart from the walk (every other case walks as it did)
        if (self.c.seed not in FOUND_CLICKS and self.js("(() => { const k = document.querySelector('details.kb'); return !!k && !k.open && !!k.getClientRects().length; })()")
                and random.Random("kb %d %d" % (self.c.seed, self.n)).random() < 0.5):
            self.note("Empfohlene Kategorien auf")
            self.js("document.querySelector('details.kb > summary').click()"); self.pg.wait_for_timeout(150)
        # ... the page scrolled down some way first (its own stream): it stands there still, the panel beside it or gone, its charts
        # drawn anew at the new width -- once it slid up while they were lower for a moment (a run on GitHub, 3.18.321)
        far = random.Random("panel place %d %d" % (self.c.seed, self.n)).random() if self.c.seed not in FOUND_CLICKS or self.c.seed in PLACED else 1          # (those walk as they did)
        if far < 0.5:
            self.js("f => { freePlace(); pageTo(f * (pageScroller().scrollHeight - pageScroller().clientHeight)); }", 0.3 + 1.4 * far); self.settle()
        self.note("Assistent " + ("zu" if self.js("AS.open") else "auf") + (", die Seite bei %d %%" % (30 + 140 * far) if far < 0.5 else ""))
        y0 = self.js("[pageY(), S.tab, location.hash]")
        loc = self.pg.locator("#assist-btn")
        if self.js("!!document.querySelector('#assist-btn').getClientRects().length"):
            loc.tap(timeout=4000) if self.mobile else loc.click(timeout=4000)
        else:
            self.js("asShow(!AS.open)")
        self.pg.wait_for_timeout(250)
        if self.settle():
            self.check()
            if far < 0.5:
                held = "y => Math.abs(pageY() - Math.min(y, pageScroller().scrollHeight - pageScroller().clientHeight)) <= 2"
                if self.js("[S.tab, location.hash]") == y0[1:] and not self.until(held, 5, y0[0]):
                    self.problem("Assistent auf/zu: die Seite steht bei %s statt %s" % (self.js("pageY()"), y0[0]))
                self.count["Assistent auf/zu, die Seite bleibt an ihrer Stelle"] += 1

    def read_line_case(self):
        """The running line of an answer, fed a random run of its events (as the page gets them): "Liest ein … N %" stands in
        it exactly while the newest of them is how far the model has read (below 100) -- after a step (a lookup) behind its name,
        never a figure left over from the step before, once the model writes or the next step begins. First of them, as Kontor
        sends them, what the answer is at (Job.status, always before the first of the others): now and then the model starting
        first -- the line says that and nothing else --, then "thinking". (A night of 3.18.299: fed without it, the page went by
        how it last knew the model -- not running yet: "Modell wird gestartet …", as it should.)"""
        labels = ["Schlägt in der Hilfe nach · Umsätze & Belege", "Liest diese Seite", "Sucht Umsätze · <Miete> \"2026\"", "Rechnet · 1+1"]
        seq, pct = [], None
        for _ in range(self.rnd.randint(4, 24)):
            k = self.rnd.choice(("reading", "reading", "think", "tool", "delta"))
            if k == "reading":
                pct = min(100, pct + self.rnd.choice((0, 7, 25, 50, 100))) if pct is not None else self.rnd.choice((0, 3, 40, 100))
                seq.append({"type": "reading", "pct": pct})
            else:
                pct = None
                seq.append({"type": "think", "text": "x "} if k == "think" else {"type": "delta", "text": "Wort "} if k == "delta"
                           else {"type": "tool", "label": self.rnd.choice(labels), "kind": "read"})
        seq.insert(0, {"type": "status", "state": "thinking"})
        if random.Random("model starting %d %d" % (self.c.seed, self.n)).random() < 0.4:          # (drawn apart: the walk stays as it was)
            seq.insert(0, {"type": "status", "state": "loading"})
        # per event: the line, and the step it names (thoughts before it in the same run, a step last), else ""
        got = self.js("""seq => { const m = {role: 'assistant', parts: [], state: 'run', status: '', t0: Date.now(), tok: 0}, out = [];
            for (const ev of seq) {
              asEvent(m, ev, null, true);
              let b = m.parts.length; while (b && (m.parts[b - 1].k === 'think' || m.parts[b - 1].k === 'tool')) b--;
              const run = m.parts.slice(b), last = run[run.length - 1], d = document.createElement('div');
              if (run.some(p => p.k === 'think')) { d.innerHTML = asSteps(run, 0, b, true, m); out.push([d.querySelector('summary').textContent, last.k === 'tool' ? last.label : '']); }
              else out.push([asBusy(m), '']);
            }
            return out; }""", seq)
        head, tail = self.js("t('ki_liest', '@@')").split("@@")          # in the page's language ("Reading… N%" in English)
        at = {"loading": self.js("t('ki_laedt_modell')"), "thinking": self.js("t('ki_denkt')")}
        for ev, (line, step) in zip(seq, got):
            if ev["type"] == "status" or line.endswith(at["loading"]):
                if ev["type"] != "status" or line != at[ev["state"]]:
                    return self.problem("die Zeile der Antwort stimmt nicht: „%s“ nach %s" % (line[-70:], json.dumps(ev, ensure_ascii=False)))
                continue
            reading = ev["pct"] if ev["type"] == "reading" and ev["pct"] < 100 else None
            liest = head + str(reading) + tail if reading is not None else ""
            want = step + (" · " + liest if liest else "") if step else liest
            if (reading is None and head in line) or (want and not line.endswith(want)):
                self.problem("die Zeile beim Einlesen stimmt nicht: „%s“ nach %s (erwartet am Ende „%s“)" % (
                    line[-70:], json.dumps(ev, ensure_ascii=False), want or "keine Prozent"))
                return
        self.count["Zeile beim Einlesen geprüft"] += 1

    def do_think(self):
        """A question whose thoughts stream in for a few seconds (the panel drawn anew many times a second): its box of thoughts
        unfolds and folds with every click meanwhile -- a press held a moment too, released after the next words came. (A reference
        waiting before the question: none asked, it stays for later.)"""
        if self.ref or not self.js("typeof asOn === 'function' && asOn() && !!(AS.st || {}).ready && !AS.busy"):
            return self.do_panel()
        if not self.js("AS.open"):
            self.js("asShow(true)"); self.pg.wait_for_timeout(250)
        secs = self.rnd.choice((2, 3, 4))
        eff = self.rnd.choice(("light", "balanced", "thorough"))                  # (each effort that thinks: its thoughts the same way)
        if self.js("!!document.querySelector('#as-eff')"):
            self.pg.select_option("#as-eff", eff)
            if self.js("asEffort()") != eff:
                self.problem("der Denkaufwand %s lässt sich nicht wählen" % eff)
        # now and then a first question longer than its line in Verläufe: named by the model after the answer -- with Ausgewogen and
        # Gründlich only (a stream of its own: the rest walks as it did)
        long_q = random.Random("title %d %d" % (self.c.seed, self.n)).random() < 0.3
        if long_q and self.js("AS.msgs.length"):                               # (named by its first question: a new conversation)
            self.pg.click(".as-new"); self.until("AS.msgs.length === 0 && !AS.busy", 4)
        self.asked = "muse %d" % secs + (" und dann noch eine etwas längere Frage zu meinen Versicherungen" if long_q else "")
        self.note("Frage mit %d s Gedanken (%s)%s, dabei auf- und zuklappen" % (secs, eff, ", lang" if long_q else ""))
        self.pg.fill("#as-in", self.asked); self.pg.keyboard.press("Enter")
        self.ends = time.time() + secs                                         # (its thoughts end no sooner: ■ only while some are left)
        box = "document.querySelector('#as-body .as-msg:last-child .as-think')"
        if not self.until("!!document.querySelector('#as-body .as-msg:last-child .as-think.now summary')", 8):
            self.problem("keine Gedanken, während der Assistent nachdenkt")
            self.until("!AS.busy", secs + 10)
            return
        for _ in range(self.rnd.choice((2, 3, 4))):
            if not self.js("!!document.querySelector('#as-body .as-think.now')"):
                break                                                          # thought to its end meanwhile
            was = self.js(box + ".open")
            x, y = self.js("(s => { s.scrollIntoView({block: 'nearest'}); const r = s.getBoundingClientRect(); return [r.left + Math.min(40, r.width / 2), r.top + r.height / 2]; })(%s.querySelector('summary'))" % box)
            hold = self.rnd.choice((30, 120, 220))
            if self.mobile:
                self.pg.touchscreen.tap(x, y)
            else:
                self.pg.mouse.move(x, y); self.pg.mouse.down(); self.pg.wait_for_timeout(hold); self.pg.mouse.up()
            if self.js(box + ".open") == was:
                moved = self.js("y => Math.round(%s.querySelector('summary').getBoundingClientRect().top + 9 - y)" % box, y)
                self.problem("die Gedanken klappen beim Klick nicht %s, während sie einströmen%s (die Zeile steht danach %d px %s)" % (
                    "zu" if was else "auf", "" if self.mobile else ", %d ms gedrückt" % hold, abs(moved), "tiefer" if moved >= 0 else "höher"))
                break
            self.count["Gedanken auf-/zugeklappt"] += 1
        self.follow_case()
        line = self.js("(s => s ? s.textContent.trim() : '')(document.querySelector('#as-body .as-think.now summary'))")          # as Claude: time · tokens · what it does
        if line and not re.match(r"^\d+:\d\d(:\d\d)? · (\d[\d.,]* (Token|tokens?) · )?\S", line):
            self.problem("die Zeile, während er nachdenkt, nennt nicht Zeit · Token · was er tut: " + line[:80])
        self.read_line_case()
        # nobody touched anything for long: what the page asks counts as nothing -- the answer at work neither (Kontor locks after its
        # minutes; the answer goes on locked)
        if self.js("""async () => { const keep = [USER_ACT, window.fetch]; let h = null;
              window.fetch = (u, o) => { if (String(u).includes('/api/status')) h = Object.assign({}, (o || {}).headers); return keep[1](u, o); };
              USER_ACT = Date.now() - 120000;
              try { await api('/api/status'); } catch (e) {} finally { window.fetch = keep[1]; USER_ACT = Math.max(USER_ACT, keep[0]); }
              return !!h && h['X-Kontor-Background'] !== '1'; }"""):
            self.problem("der Assistent arbeitet, und Kontor zählt das als Arbeiten – die Sperre nach der eingestellten Zeit bliebe aus")
        self.leave_running(secs)
        if self.stop_it():
            if self.settle():
                self.check()
            return
        closed = self.mark_case()
        came = self.until("!AS.busy", secs + 15)
        if closed:
            self.mark_after(came)
        if not came:
            self.problem("die Antwort kommt nicht"); self.js("asStop()")
        elif self.js("asText(AS.msgs[AS.msgs.length - 1])") != "Fertig.":
            self.problem("die Antwort nach den Gedanken fehlt: %s" % self.js("asText(AS.msgs[AS.msgs.length - 1])")[:80])
        elif not self.js(WHEN):
            self.problem("Frage oder Antwort ohne Zeit: %s" % self.js("(document.querySelector('#as-body .as-msg:last-child .as-meta') || {}).innerText || ''")[:80])
        elif self.js("(d => !d || d.textContent.includes('**') || !d.querySelector('b'))(%s && %s.querySelector(':scope > div'))" % (box, box)):
            self.problem("die Gedanken zeigen ** statt fett")                 # every fifth word the model marked bold
        else:
            done = self.js("(s => s ? s.textContent.trim() : '')(document.querySelector('#as-body .as-msg:last-child .as-think summary'))")
            if not re.match(r"^\S+ · \d[\d.,]* (Token|tokens?)$", done):          # the tokens of its thoughts, not a count of steps
                self.problem("die fertigen Gedanken nennen nicht ihre Token: " + done[:80])
            c = self.settled()
            if long_q:
                self.title_case(eff, c)
            self.size_case(c)
        if self.settle():
            self.check()

    def follow_case(self):
        """Now and then, while the answer streams in (a stream of its own: the rest walks as it did): the chat scrolled up to read
        -- a little, or more; by the wheel or the bar -- it stays there while the words come; scrolled to the end again, it follows
        them. (A margin of 80 px pulled it back down with every word.)"""
        r = random.Random("follow %d %d" % (self.c.seed, self.n))
        if r.random() >= 0.4 or not self.js("AS.busy && AS.open && !AS.list"):
            return
        up = r.choice((1, 2, 5, 30, 120))
        wheel = not self.mobile and up >= 30 and r.random() < 0.5
        self.note("Chat %d px nach oben%s, während er antwortet; dann wieder ans Ende" % (up, " (Mausrad)" if wheel else ""))
        gap = "(b => b.scrollHeight - b.scrollTop - b.clientHeight)(document.querySelector('#as-body'))"
        # room to scroll: a long answer before (the question asked stays the last)
        self.js("""() => { const b = document.querySelector('#as-body'); if (b.scrollHeight - b.clientHeight < 300) {
            AS.msgs.splice(AS.msgs.length - 2, 0, {role: 'user', text: 'vorher'}, {role: 'assistant', state: 'done', parts: [{k: 'text', text: Array.from({length: 30}, (_, k) => 'Absatz ' + k).join('\\n\\n')}]});
            asMsgs(true); } }""")
        if not self.mobile:
            self.pg.mouse.move(*self.js("(r => [r.left + 4, r.top + 8])(document.querySelector('#as-body').getBoundingClientRect())"))          # (on no line of thoughts: one under the pointer stays where it is)
        self.js("(b => { b.scrollTop = b.scrollHeight; })(document.querySelector('#as-body'))"); self.pg.wait_for_timeout(60)
        if wheel:
            self.pg.mouse.wheel(0, -up); self.until(gap + " >= %d" % (up // 2), 3); self.pg.wait_for_timeout(250)
        else:
            self.js("d => { const b = document.querySelector('#as-body'); b.scrollTop -= d; }", up)
        y0, busy = self.js("[document.querySelector('#as-body').scrollTop, AS.busy]")
        if not busy:
            return
        self.pg.wait_for_timeout(r.choice((300, 600)))
        y1, held = self.js("[document.querySelector('#as-body').scrollTop, !!asHeld(document.querySelector('#as-body'))]")
        if abs(y1 - y0) >= 1 and not held:
            return self.problem("der Chat springt beim Antworten wieder nach unten, %d px nach oben geschoben (steht bei %d statt %d)" % (up, y1, y0))
        # (the wheel over the chat itself: a box of thoughts that scrolls on its own, moved under the pointer by the words come
        # meanwhile, would take the turn -- night of 3.18.261)
        spot = self.js("""(() => { const b = document.querySelector('#as-body'), r = b.getBoundingClientRect();
            const free = (x, y) => { const el = document.elementFromPoint(x, y); if (!el || !b.contains(el) || el.closest('.as-think > summary')) return false;
              for (let e = el; e && e !== b; e = e.parentElement) if (e.scrollHeight > e.clientHeight + 1 && getComputedStyle(e).overflowY !== 'visible') return false;
              return true; };
            for (let y = r.top + 8; y < r.bottom - 4; y += 12) if (free(r.left + 4, y)) return [r.left + 4, y];
            return null; })()""") if wheel else None
        if spot:          # (turned on until the end: Safari's engine moves a turn of the wheel by a part of the window only -- the answer grown
            self.pg.mouse.move(*spot)          # meanwhile by more than that, one turn left it short of its end)
            for _ in range(12):
                self.pg.mouse.wheel(0, 5000); self.pg.wait_for_timeout(80)
                if self.js(gap + " < 1"):
                    break
        else:
            if not self.mobile:          # (scrolled up, the line of the thoughts may have come to lie under the resting pointer: Kontor keeps it there on purpose, and follows no more)
                self.pg.mouse.move(*self.js("(r => [r.left + 4, r.top + 4])(document.querySelector('#assist').getBoundingClientRect())"))
            self.until("!asHeld(document.querySelector('#as-body')) || !AS.busy", 8)          # (nor one tapped a moment ago)
            self.js("(b => { b.scrollTop = b.scrollHeight; })(document.querySelector('#as-body'))")
        if not self.until(gap + " < 1 && AS.follow", 3):
            return self.problem("wieder ans Ende geschoben, folgt der Chat der Antwort nicht")
        self.pg.wait_for_timeout(300)
        if self.js("AS.busy && !asHeld(document.querySelector('#as-body')) && %s >= 1" % gap):
            return self.problem("am Ende folgt der Chat den neuen Worten nicht (%d px darunter)" % self.js(gap))
        self.count["Chat beim Antworten hochgeschoben, bleibt; am Ende folgt er"] += 1

    def stop_it(self):
        """Now and then the answer stopped with ■ while it is written (a stream of its own): under it "Gestoppt", when it ran and
        why ("von dir"), the question with the time it was sent."""
        if random.Random("stop %d %d" % (self.c.seed, self.n)).random() >= 0.2 or not self.js("AS.busy && !!AS.job"):
            return False
        if time.time() > getattr(self, "ends", 0) - 1.5:
            return False          # (its last second: over before the press is -- Verläufe opened before it and the chat moved take their time)
        hold = random.Random("stop hold %d %d" % (self.c.seed, self.n)).choice((30, 120, 220))          # (a stream of its own: the rest walks as it did)
        self.note("■ während er antwortet" + ("" if self.mobile else ", %d ms gedrückt" % hold))
        if self.mobile:
            self.pg.click("#as-go")                                         # (as before)
        else:          # pressed a moment, as a person does -- the next words come meanwhile (the Safari engine dropped the click when the
            # button's text was written anew with each of them)
            # where it stands once it stands still, in the window (as a click waits for it): the panel opened again just before
            # slides in -- measured on its way, the press went beside the window (a fixed case, 335551980, after 3.18.156)
            self.until(STILL, 3, "#as-go")
            x, y = self.js("(r => [r.left + r.width / 2, r.top + r.height / 2])(document.querySelector('#as-go').getBoundingClientRect())")
            self.pg.mouse.move(x, y); self.pg.mouse.down(); self.pg.wait_for_timeout(hold); self.pg.mouse.up()
        if not self.until("!AS.busy && AS.msgs[AS.msgs.length - 1].state === 'stopped'", 8):
            self.problem("■ stoppt die Antwort nicht")
            return True
        if not self.until("(m => m && m.querySelector('.as-meta') && m.querySelector('.as-meta').innerText.split(' · ').length >= 3 && AS.msgs[AS.msgs.length - 1].meta.why === 'user')(document.querySelector('#as-body .as-msg:last-child'))", 6) or not self.js(WHEN):
            return self.problem("gestoppt ohne Zeit oder Grund: %s" % self.js("(document.querySelector('#as-body .as-msg:last-child .as-meta') || {}).innerText || ''")[:80]) or True
        self.count["gestoppt, mit Zeit und Grund"] += 1
        return True

    def mark_case(self):
        """Now and then (a stream of its own) the panel closed while the answer is written: beside "KI-Assistent" three dots while it
        works, ✦ pulses -- opened again meanwhile (a stream of its own): still, the dots stay (mark_after: a dot once it is there,
        gone when the panel shows it again)."""
        if random.Random("mark %d %d" % (self.c.seed, self.n)).random() >= 0.3 or not self.js("AS.busy && !!AS.job && AS.open && S.tab !== 'assistant'"):
            return False
        self.away = random.Random("away %d %d" % (self.c.seed, self.n)).random() < 0.5          # (a stream of its own)
        self.note("Fenster zu, während er antwortet: Zeichen am KI-Assistenten" + (", Kontor im Hintergrund" if self.away else ""))
        self.told = self.js("(window.__told || []).filter(x => typeof x === 'object').length")          # (another app in front: a notice once it is there, as macOS shows it: mark_after)
        # ... all in one go: an answer over before that was seen in its open panel -- no dot, no notice to expect (mark_after left out)
        if not self.js("away => { if (!AS.busy) return false; if (away) document.hasFocus = () => false; asShow(false); return true; }", self.away):
            self.away = False
            return False
        working = "(!!document.querySelector('#nav-assist .asb.working') && !document.querySelector('#assist-btn .asb') && document.querySelector('#assist-btn').classList.contains('pulse'))"
        if not self.until("%s || !AS.busy" % working, 4):
            self.problem("keine Punkte am KI-Assistenten bzw. ✦ pulsiert nicht, während er bei geschlossenem Fenster arbeitet: %s" % self.js(MARKS))
        elif random.Random("mark open %d %d" % (self.c.seed, self.n)).random() < 0.4 and self.js("AS.busy"):          # opened again a moment
            self.js("asShow(true)")
            if not self.until("(!!document.querySelector('#nav-assist .asb.working') && !document.querySelector('#assist-btn').classList.contains('pulse')) || !AS.busy", 4):
                self.problem("✦ pulsiert, obwohl das Fenster des KI-Assistenten offen ist: %s" % self.js(MARKS))
            self.js("asShow(false)")
            if not self.js("AS.busy"):          # (it ended while its panel was open: seen there -- no dot to expect, mark_after left out)
                if self.away:
                    self.away = False; self.js("delete document.hasFocus")
                self.js("asShow(true)")
                return False
            if not self.until("%s || !AS.busy" % working, 4):
                self.problem("✦ pulsiert nicht wieder, als das Fenster während der Antwort zuging: %s" % self.js(MARKS))
            else:
                self.count["✦ pulsiert nur bei geschlossenem Fenster"] += 1
        return True

    def mark_after(self, came):
        if getattr(self, "away", False):
            self.away = False
            want = self.js("(w => w && asbCanTell() ? t(ASB_NOTICE[w]) : '')(asbTold(''))") if came else ""
            if want and not self.until("(window.__told || []).filter(x => typeof x === 'object').slice(%d).some(x => x.text === %s)" % (self.told, json.dumps(want)), 4):
                self.problem("keine Mitteilung „%s“, als die Antwort kam, während Kontor im Hintergrund war: %s" % (want, self.js("JSON.stringify(window.__told || [])")[:200]))
            elif want:
                self.count["Mitteilung, Kontor im Hintergrund"] += 1
            self.js("delete document.hasFocus")
        if came and not self.until("document.querySelectorAll('#nav-assist .asb.new, #assist-btn .asb.new').length === 2", 4):
            self.problem("kein Punkt am KI-Assistenten, als die Antwort bei geschlossenem Fenster kam: %s" % self.js(MARKS))
        self.js("asShow(true)")
        if not self.until("!document.querySelector('.asb.new')", 4):
            self.problem("der Punkt am KI-Assistenten bleibt, obwohl die Antwort zu sehen ist")
        elif came:
            self.count["Zeichen am KI-Assistenten"] += 1

    def leave_running(self, secs):
        """Now and then, while the answer is still written (drawn from a stream of its own: every other case walks as it did): a new
        conversation -- the running one stays, at the top of Verläufe as "arbeitet", and opened there it goes on with what it had
        (over by the time Verläufe opened: there as saved, opened from there); or the panel closed while the page lost it (as after
        a lock or loading anew) -- opened again, it is there by itself."""
        how = random.Random("leave %d %d" % (self.c.seed, self.n)).choice(("", "", "neu", "verloren"))
        if not how and random.Random("list %d %d" % (self.c.seed, self.n)).random() < 0.4:          # (a stream of its own: the rest walks as it did)
            how = "liste"
        if not how or not self.js("AS.busy && !!AS.job"):
            return
        job = self.js("AS.job")
        if how == "liste":
            if not self.list_while_running():
                return
        elif how == "neu":
            self.note("Neue Unterhaltung, während er antwortet; zurück über Verläufe")
            conv = self.js("AS.conv")
            self.pg.click(".as-new")
            if not self.until("AS.msgs.length === 0 && !AS.busy", 4):
                return self.problem("„Neu“ leert die Unterhaltung nicht")
            self.pg.click(".as-hist-btn")
            over = "async j => (await api('/api/assistant/poll?job=' + encodeURIComponent(j) + '&after=999999999')).done"
            if not self.until("AS.list && Array.isArray(AS.chats) && !!document.querySelector('.as-hist')", 4):
                return self.problem("„Verläufe“ öffnen sich nicht")
            done = self.js(over, job)          # (over when the list came: it is there as saved -- the Safari engine, a night of 3.18.231)
            if not self.until("!!document.querySelector('.as-hi.run .as-hi-open')", 6):
                at = ".as-hi-open[data-id=%s]" % json.dumps(conv)
                if not (done and conv and self.js("s => !!document.querySelector(s)", at)):
                    return self.problem("die laufende Antwort fehlt unter Verläufe")
                self.pg.click(at)          # (opened as saved: what follows takes it as over before the click came)
            else:
                self.pg.click(".as-hi.run .as-hi-open")
        else:
            self.note("Fenster zu, Seite verliert die Antwort, wieder auf")
            conv = self.js("AS.conv")
            self.js("asShow(false)"); self.pg.wait_for_timeout(150)
            self.js("Object.assign(AS, {gen: AS.gen + 1, msgs: [], job: null, busy: false, conv: '', list: false})")
            # asked right after the panel asked what runs: still at work then, it ran when the panel opened and has to come back
            if self.js("async j => { asShow(true); return (await api('/api/assistant/poll?job=' + encodeURIComponent(j) + '&after=999999999')).done; }", job) and conv:
                if not self.until("AS.msgs.length >= 2", 2):          # (over the moment it was lost: nothing runs any more -- it is there as saved)
                    self.note("fertig, bevor das Fenster aufging")
                    self.js("async c => { await asOpenChat(c); }", conv)
                    if not self.until("!AS.busy && AS.msgs.length >= 2 && AS.msgs[AS.msgs.length - 2].text === %s && AS.msgs[AS.msgs.length - 1].state === 'done'" % json.dumps(self.asked), 8):
                        self.problem("die Antwort, fertig bevor das Fenster aufging, ist nicht gespeichert")
                    return
        if not self.until("AS.job === %s && AS.busy && AS.msgs.length >= 2 && AS.msgs[AS.msgs.length - 2].text === %s" % (json.dumps(job), json.dumps(self.asked)), 8):
            # over before the click came (its last moment: the Safari engine, a press held 220 ms): the conversation opens as saved,
            # the answer whole in it -- what follows looks at that (a night, 3.18.225: its thoughts' line had lost their tokens)
            if self.js("!AS.busy && AS.msgs.length >= 2 && AS.msgs[AS.msgs.length - 2].text === %s && AS.msgs[AS.msgs.length - 1].state === 'done'" % json.dumps(self.asked)) \
                    and self.js("async j => (await api('/api/assistant/poll?job=' + encodeURIComponent(j) + '&after=999999999')).done", job):
                self.note("fertig, bevor der Klick ankam")
                return
            return self.problem("die laufende Antwort kommt nicht zurück (%s)" % how)
        if self.js("!AS.list && !!document.querySelector('#as-body .as-run .spin, #as-body .as-think summary .spin')"):
            self.problem("ein Spinner im Chat, während er antwortet (die Uhr zeigt, dass er läuft)")
        self.count["laufende Antwort zurückgeholt"] += 1

    def list_while_running(self):
        """Verläufe opened while the answer is written in this conversation (the panel drawn with every word): the conversation at
        work is there with its spinner, which stays the same element while the words come (drawn anew it started over and looked
        stuck), and a click on it -- a press held a moment, the next words coming meanwhile -- opens it again."""
        self.note("Verläufe, während er antwortet; dort wieder geöffnet")
        job = self.js("AS.job")
        self.pg.click(".as-hist-btn")
        if not self.until("AS.list && !!document.querySelector('.as-hi.run .as-hi-open .spin')", 6):
            if self.js("AS.list && !AS.busy") and self.js("async j => (await api('/api/assistant/poll?job=' + encodeURIComponent(j) + '&after=999999999')).done", job):          # (over by the time the list
                self.js("asHist(false)")                                                                                                                             # came: nothing runs any more)
                self.until("!AS.list", 4); self.note("fertig, bevor die Liste kam")
                return False
            self.problem("die laufende Antwort fehlt unter Verläufe (mit Spinner)")
            self.js("AS.list && asHist(false)")
            return False
        self.js("window.__hi = [document.querySelector('.as-hi.run .as-hi-open'), document.querySelector('.as-hi.run .spin')]")
        if self.js("(e => !!e && !(+e.textContent.replace(/\\D/g, '') > 0 && e.title))(document.querySelector('.as-hi.run .as-hi-tok'))"):
            self.problem("der Umfang der laufenden Unterhaltung unter Verläufe ist leer oder ohne Tooltip")
        tok = "(AS.msgs.length ? AS.msgs[AS.msgs.length - 1].tok || 0 : 0)"
        n0 = self.js(tok)
        self.until("%s > %d + 10 || !AS.busy" % (tok, n0), 4)
        if self.js("AS.busy && AS.list && !(window.__hi[0] === document.querySelector('.as-hi.run .as-hi-open') && window.__hi[1] === document.querySelector('.as-hi.run .spin'))"):
            self.problem("Verläufe werden bei jedem Wort neu gezeichnet (der Spinner beginnt von vorn, ein Klick geht verloren)")
        if not self.js("AS.list && !!document.querySelector('.as-hi.run .as-hi-open')"):
            self.js("AS.list && asHist(false)")
            return False                                                       # (over meanwhile: back to the conversation)
        hold = random.Random("list hold %d %d" % (self.c.seed, self.n)).choice((30, 120, 220))
        if self.mobile:
            self.pg.click(".as-hi.run .as-hi-open")
        else:
            x, y = self.js("(r => [r.left + Math.min(40, r.width / 2), r.top + r.height / 2])(document.querySelector('.as-hi.run .as-hi-open').getBoundingClientRect())")
            self.pg.mouse.move(x, y); self.pg.mouse.down(); self.pg.wait_for_timeout(hold); self.pg.mouse.up()
        if not self.until("!AS.list", 6):
            self.problem("ein Klick auf die laufende Unterhaltung unter Verläufe öffnet sie nicht%s" % ("" if self.mobile else " (%d ms gedrückt)" % hold))
            self.js("AS.list && asHist(false)")
            return False
        self.count["Verläufe während der Antwort"] += 1
        return True

    def settled(self):
        """This panel's conversation as Verläufe lists it once its answer is saved -- False: Verläufe are not saved in this world,
        None: not there."""
        return self.js("""async id => { for (let i = 0; i < 60; i++) {
              const r = await api('/api/assistant/chats'), c = (r.chats || []).find(x => x.id === id);
              if (r.save === false) return false;
              if (c && !c.running) return c;
              await new Promise(x => setTimeout(x, 150)); } return null; }""", self.js("AS.conv"))

    def size_case(self, c):
        """Verläufe names each conversation's size: the tokens its answers wrote (the stand-in writes some with every answer)."""
        if c is False:
            return
        if not isinstance(c, dict) or not isinstance(c.get("tokens"), int) or c["tokens"] <= 0:
            self.problem("Verläufe nennen den Umfang der Unterhaltung nicht (Token): %s" % (str((c or {}).get("tokens")) if isinstance(c, dict) else "fehlt"))
        else:
            self.count["Umfang unter Verläufe"] += 1

    def title_case(self, eff, c):
        """A first question longer than its line: once the answer is there, Verläufe names it in the model's words with Ausgewogen and
        Gründlich -- with Zügig its start stays (naming would cost time there)."""
        if c is False:
            return                                                             # (Verläufe are not saved in this world)
        got = c.get("title") if isinstance(c, dict) else None
        want = "Kurz: muse" if eff in ("balanced", "thorough") else self.asked
        if got is None or not got.startswith(want):
            self.problem("der Name der Unterhaltung (%s) ist „%s“, erwartet „%s…“" % (eff, (got or "")[:60], want[:40]))
        else:
            self.count["Unterhaltung benannt" if eff != "light" else "lange Frage, nicht benannt (Zügig)"] += 1

    def do_sync(self):
        """"Sync" in the sidebar: an automatic sync running does not turn it (that one shows above it) and leaves it to be
        clicked; a click reads everything (full_read), the button turns while it does and is free again after it."""
        if self.mobile or self.js("SYNC.busy || OFFLINE.mode || !document.querySelector('#sync-btn')"):
            return
        self.note("Sync")
        self.count["Sync"] = self.count.get("Sync", 0) + 1
        idle = self.js("""(() => { const st = S.STATUS, was = st.service.running, b = document.querySelector('#sync-btn');
            st.service.running = true; statusMini(); const r = [b.classList.contains('busy'), b.disabled];
            st.service.running = was; statusMini(); return r; })()""")
        if idle != [False, False]:
            self.problem("Sync dreht sich oder ist gesperrt, während ein automatischer Abgleich läuft: %s" % idle)
        self.js("""(() => { window.__sync = {turned: false, full: null}; const b = document.querySelector('#sync-btn');
            const o = new MutationObserver(() => { if (b.classList.contains('busy')) window.__sync.turned = true; }); o.observe(b, {attributes: true});
            window.__sync.stop = () => o.disconnect();
            if (!window.__apiKept) { window.__apiKept = api; }
            window.api = (path, body, ...rest) => { if (path === '/api/run' && window.__sync) window.__sync.full = !!(body && body.full_read); return window.__apiKept(path, body, ...rest); };
            })()""")
        try:
            self.pg.click("#sync-btn", timeout=4000)
            if not self.until("!SYNC.busy && !document.querySelector('#sync-btn').classList.contains('busy')", 40):
                return self.problem("Sync: nach 40 s noch nicht fertig")
            got = self.js("({turned: window.__sync.turned, full: window.__sync.full, disabled: document.querySelector('#sync-btn').disabled})")
            if got != {"turned": True, "full": True, "disabled": False}:
                self.problem("Sync: %s (erwartet: dreht sich, liest alles, danach wieder frei)" % got)
        finally:
            self.js("(() => { if (window.__sync) window.__sync.stop(); window.__sync = null; if (window.__apiKept) window.api = window.__apiKept; })()")
        # everything read anew: what the pages show may change with it -- a booking released on Auto-Buchungen is in MoneyMoney now,
        # its proposals are drawn anew (a night of 3.18.278: Auto-Buchungen with 5 rows, left with 7, was taken for the same view)
        self.snaps.clear(); self.latest.clear()
        if self.ref:
            self.ref["stale"] = True
        self.settle()

    def do_seek(self, rnd):
        """The quick search (⌥Leertaste, or its field in the menu): something of this very world typed in -- whole, its beginning,
        with a letter wrong --, found; then away with Esc or beside it (the page below as it was), or opened with Enter or a click:
        its page stands there and its place is marked and in view. The assistant is not asked (do_think)."""
        before = self.js("[location.hash, S.area]")
        if self.mobile:
            self.pg.locator("#menu-btn").tap(timeout=4000)
            if not self.until("document.querySelector('.side').classList.contains('open')", 3):
                return self.problem("das Menü öffnet nicht (Schnellsuche)")
            self.settle(); self.pg.locator("#seek-btn").tap(timeout=4000)
        elif rnd.random() < 0.5:
            self.pg.locator("#seek-btn").click(timeout=4000)
        else:
            # its key -- also from within the page's own search field, which keeps what it holds
            field = self.js("(f => { if (!f || !f.getClientRects().length) return null; f.focus(); return f.value; })(document.querySelector('#main [data-find]'))")
            self.pg.keyboard.press("Alt+Space")
            if field is not None and self.js("(document.querySelector('#main [data-find]') || {}).value") != field:
                return self.problem("⌥Leertaste schreibt in das Suchfeld der Seite")
        if not self.until("document.activeElement && document.activeElement.id === 'seek-q' && !!SEEK.help", 6):
            return self.problem("die Schnellsuche öffnet nicht mit dem Fokus im Feld")
        ids = self.js("seekItems().map(x => [x.id, x.g, x.t])")
        # a transaction, too: looked up by the service (its amount as written, its day, its name)
        some = rnd.random()
        tx = self.js("async n => { const l = (await api('/api/transactions?limit=300')).transactions; if (!l.length) return null; const u = l[Math.floor(n * l.length)]; return {id: u.id, name: u.name || '', amount: F(u.amount), day: FD(u.date)}; }", some) if rnd.random() < 0.35 else None
        kinds = sorted({g for _, g, _ in ids})
        kind = rnd.choice(kinds)
        iid, _, title = rnd.choice([x for x in ids if x[1] == kind])
        words = [w for w in re.split(r"[^\w]+", title) if len(w) > 2]
        way = rnd.choice(["ganz", "ganz", "Anfang", "Tippfehler"]) if words else "ganz"
        text = title
        if way == "Anfang":
            w = max(words, key=len); text = w[:max(3, rnd.randint(3, len(w)))]
        elif way == "Tippfehler" and max(map(len, words)) >= 6 and not re.search(r"\d", max(words, key=len)):
            w = max(words, key=len); i = rnd.randint(2, len(w) - 2); text = w[:i] + w[i + 1] + w[i] + w[i + 2:] if w[i].lower() != w[i + 1].lower() else w[:i] + w[i + 1:]
        if tx:
            named = [w for w in tx["name"].split() if len(w) > 2 and w.isalnum()]
            way = rnd.choice(["Betrag", "Tag", "Name"] if named else ["Betrag", "Tag"])
            iid, kind, text = "t:%d" % tx["id"], "tx", {"Betrag": tx["amount"], "Tag": tx["day"], "Name": named and rnd.choice(named)}[way]
        self.note("Schnellsuche „%s“ (%s, %s)" % (text[:40], kind, way))
        self.pg.locator("#seek-q").fill(text)
        if not self.until("!SEEK.due && !seekWaits()", 8):
            return self.problem("die Schnellsuche bekommt keine Antwort auf „%s“" % text[:40])
        rows = self.js("SEEK.rows.length"); self.check()
        if tx and not self.js("i => SEEK.rows.some(r => r.id === i || r.id === 'all:tx')", iid):
            self.problem("die Schnellsuche findet den Umsatz %s nicht unter „%s“ (%s)" % (iid, text[:40], way))
        # its own name typed whole finds it (a name of a sign alone, "–", holds no word to look for)
        if way == "ganz" and self.js("t => seekWords(t).length > 0", title) and not self.js("([i, q]) => seekFind(q).some(g => g.items.some(x => x.id === i))", [iid, title]):
            self.problem("die Schnellsuche findet „%s“ (%s) nicht unter seinem Namen" % (title[:60], iid))
        for _ in range(rnd.randint(0, 4) if rows else 0):
            self.pg.keyboard.press(rnd.choice(["ArrowDown", "ArrowDown", "ArrowUp"]))
        if rows and not self.js("(([l, o]) => !!o && o.top >= l.top - 1 && o.bottom <= l.bottom + 1)([document.querySelector('#seek-list'), document.querySelector('.seek-i[aria-selected=\"true\"]')].map(e => e && e.getBoundingClientRect()))"):
            self.problem("der gewählte Treffer der Schnellsuche ist nicht zu sehen")
        pick = self.js("(r => r && !r.more && r.g !== 'ask' && r.g !== 'rec' ? {id: r.id, to: r.to || '', mark: !!r.mark, area: r.area || '', t: r.t} : null)(SEEK.rows.find(r => r.id === SEEK.sel))")
        if not pick or rnd.random() < 0.3:
            how = rnd.choice(["Esc", "daneben"]) if not self.mobile else rnd.choice(["Esc", "Abbrechen"])
            self.note("zu mit " + how)
            if how == "Esc":
                self.pg.keyboard.press("Escape")
            elif how == "Abbrechen":
                self.pg.locator("#seek-x").tap(timeout=4000)
            else:
                self.pg.mouse.click(4, self.js("innerHeight") - 6)
            if not self.until("!document.querySelector('#seek') && !SEEK.open", 3):
                return self.problem("%s schließt die Schnellsuche nicht" % how)
            if self.js("[location.hash, S.area]") != before:
                self.problem("die Schnellsuche geschlossen: die Seite ist eine andere")
            self.tidy(); self.settle(); self.count["Schnellsuche: geschlossen"] += 1
            return self.check()
        how = "Enter" if self.mobile or rnd.random() < 0.6 else "Klick"
        self.note("%s auf „%s“" % (how, pick["t"][:40]))
        if how == "Enter":
            self.pg.keyboard.press("Enter")
        else:
            self.pg.locator('.seek-i[aria-selected="true"]').click(timeout=4000)
        panel = pick["id"].startswith("t:")          # (a transaction: its panel over the page one is on)
        to = before[0] if panel else (pick["to"] or "#transactions").split("?")[0]
        if not self.until("t => !SEEK.open && (location.hash === t || (t.startsWith('#help/') && S.tab === 'help')) && !ROUTE_LIVE && asDrawn()", 12, to):
            self.problem("Schnellsuche: „%s“ führt nicht zu %s (steht auf %s)" % (pick["t"][:40], to, self.js("location.hash")))
        # (a planned one booked by a sync meanwhile: under its new number, the same booking -- a night of 3.19.1: nothing opened, nothing was said)
        elif panel and not self.until("([i, n]) => document.querySelector('#drawer').classList.contains('open') && (DRW.key === 'tx:' + i || (+i < 0 && /^tx:\\d+$/.test(DRW.key) && document.querySelector('#drawer h2').textContent === n))",
                                      8, [pick["id"][2:], pick["t"]]):
            self.problem("Schnellsuche: der Umsatz „%s“ (%s) öffnet sich nicht" % (pick["t"][:40], pick["id"]))
        elif pick["mark"] and not self.until("[...document.querySelectorAll('.seek-hit')].some(e => { const r = e.getBoundingClientRect(); return r.height > 0 && r.bottom > 0 && r.top < innerHeight; })", 8):
            self.problem("Schnellsuche: die Stelle von „%s“ (%s) ist nicht markiert oder nicht zu sehen" % (pick["t"][:40], pick["id"]))
        if pick["area"] and self.js("S.area") != pick["area"]:
            self.problem("Schnellsuche: „%s“ steht im falschen Bereich" % pick["t"][:40])
        tab = (re.search(r"[?&]tab=(\w+)", pick["to"]) or [None, None])[1]          # (any of them -- a night of 3.19.1: "Dokumente", opened by its name, was none of four named here)
        if to.startswith("#properties/") and tab:
            if self.js("IM.tab") != tab:
                self.problem("Schnellsuche: „%s“ führt nicht zum Reiter %s (offen: %s)" % (pick["t"][:40], tab, self.js("IM.tab")))
            self.stepped = True          # (its address says which tab: not as it was left)
        self.count["Schnellsuche: gesprungen"] += 1
        self.until("!document.querySelector('.seek-hit')", 6)          # (the mark gone by itself: the page then stands as it was led to)
        if self.settle():
            self.check()
        soon = random.Random("seek soon %d %d" % (self.c.seed, self.n))
        if len(self.problems) < 8 and soon.random() < 0.4:          # opened again while the next page is only on its way (also one that shortens its own address): it stays open
            to = soon.choice(self.js("(a => a.filter(x => x.includes('?')).concat(a.slice(0, 3)))([...new Set(seekItems().map(x => x.to || '').filter(x => x.startsWith('#') && !x.startsWith('#help')))])"))
            self.note("Schnellsuche, während %s aufgeht" % to)
            if self.js("document.body.classList.contains('dock')"):          # (left with the side window beside it: narrower, its lines wrap elsewhere -- its place is that one's)
                self.latest.pop(self.js("location.hash"), None)
            self.js("t => { go(t); seekShow(); }", to)
            if not self.until("t => location.hash.split('?')[0] === t && !ROUTE_LIVE && asDrawn()", 12, to.split("?")[0]) or not self.settle():
                self.problem("%s geht unter der Schnellsuche nicht auf (steht auf %s)" % (to, self.js("location.hash")))
            elif not self.js("SEEK.open && document.activeElement.id === 'seek-q'"):
                self.problem("die Schnellsuche schließt sich, während %s aufgeht" % to)
            if self.js("SEEK.open"):
                self.pg.keyboard.press("Escape")
            self.tidy(); self.settle(); self.count["Schnellsuche: während die Seite aufgeht"] += 1
            self.stepped = True          # (its address says which tab: not as it was left)
            self.check()

    def do_width(self, rnd):
        """Umsätze & Belege at the Mac, its list scrolled down in its frame (its own stream): the window narrower, once or twice, then
        as wide as the case's again (as a side panel or the window's own width does it) -- at each width the page checked, the
        rows in view drawn and the first of them where it stood (the rows' height measured anew at another width: taken as 34 px
        meanwhile, the rows drawn were those of another place, none in view -- a night of 3.18.261). Unless the frame stood at
        its end (a taller frame is scrolled back by the browser) -- or within the height of two lines of filters of it: beside the
        assistant, which follows the window's width a moment later, the frame is that much taller on the way (a night of 3.18.475)."""
        if self.mobile:
            return
        v = self.js("""f => { const t = document.querySelector('#ums-table'), w = t && t.closest('.wrap');
            if (!w || w.scrollHeight <= w.clientHeight + 4 || !/auto|scroll/.test(getComputedStyle(w).overflowY)) return null;
            w.scrollTop = Math.round((w.scrollHeight - w.clientHeight) * f); return Math.round(w.scrollTop); }""", rnd.choice([1, rnd.random(), rnd.random(), rnd.random()]))
        if v is None:
            return
        first = """(() => { const t = document.querySelector('#ums-table'), w = t && t.closest('.wrap'); if (!w) return null;
            const top = w.getBoundingClientRect().top + w.clientTop + t.tHead.offsetHeight, f = [...document.querySelectorAll('#ums-rows tr[data-i]')].find(x => x.getBoundingClientRect().bottom > top + 1);
            return f ? [+f.dataset.i, Math.round(f.getBoundingClientRect().top - top), w.scrollTop + w.clientHeight < w.scrollHeight - 80] : null; })()"""
        drawn = lambda: (self.js("() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))"),
                         self.until("!UV.raf && !document.querySelector('#ums-rows .vs-wait')", 3))
        self.note("Liste auf %d gescrollt" % v); drawn()
        was = self.js(first)
        for width in sorted(rnd.sample([960, 1040, 1120, 1200], rnd.choice([1, 2])), reverse=True) + [self.c.size[0]]:
            self.pg.set_viewport_size({"width": min(width, self.c.size[0]), "height": self.c.size[1]})
            self.note("Fenster %d px breit" % min(width, self.c.size[0])); drawn()
            now = self.js(first)
            if was and now and was[2] and now[2] and now[:2] != was[:2]:
                self.problem("erste Zeile im Blick bei %d px Breite: %d (%d px) statt %d (%d px)" % (min(width, self.c.size[0]), now[0], now[1], was[0], was[1]))
            self.check()
            was = now

    def do_redraw(self, rnd):
        """Kontor draws the page anew by itself (figures read in the background) while it is looked at: what is unfolded stays
        unfolded -- the log of changes under Einstellungen shut itself while it was read (GitHub, 3.18.310). Nothing unfolded:
        one of its folds first, and folded again at the end -- the page as it was."""
        folds = "[...document.querySelectorAll('#main details[data-keep]:not(.fpop)')].filter(d => d.checkVisibility ? d.checkVisibility() : d.getClientRects().length)"
        keys = lambda which: self.js(folds + ".filter(d => d.open === %s).map(d => d.dataset.keep)" % which)
        was, own = keys("true"), None
        if not was:
            shut = keys("false")
            if not shut:
                return
            own = rnd.choice(shut)
            self.js("k => { document.querySelector('#main details[data-keep=\"' + CSS.escape(k) + '\"]').open = true; }", own)
            if not self.until("k => KEEP_OPEN.has(k)", 3, own):
                return self.problem("Aufgeklappt, aber nicht gemerkt: %s" % own)
            was = [own]
        self.note("Neu gezeichnet im Hintergrund, aufgeklappt: %s" % ", ".join(was[:4]))
        if self.js("(async () => await redrawQuiet())()"):
            for k in was:          # (parts that arrive after the page is drawn: a moment)
                if not self.until("k => { const d = document.querySelector('#main details[data-keep=\"' + CSS.escape(k) + '\"]'); return !!d && d.open; }", 8, k):
                    self.problem("Neu gezeichnet im Hintergrund: zugeklappt, was offen war: %s" % k)
            self.count["neu gezeichnet"] = self.count.get("neu gezeichnet", 0) + 1
        if own:
            self.js("k => { const d = document.querySelector('#main details[data-keep=\"' + CSS.escape(k) + '\"]'); if (d) d.open = false; }", own)
            self.until("k => !KEEP_OPEN.has(k)", 3, own)
        self.settle()

    # the planning's settings of the area shown, as the service holds them now (a request of its own, not what the page holds)
    PLAN_NOW = """async () => { const d = await api('/api/dataset'), p = ((d.areas || {})[planArea()] || {}).plan || {}; const {models, ...rest} = p; return JSON.stringify(rest); }"""

    def plan_saved(self, before, what):
        """Waits until the planning's saves are through (a question about own rules and values beneath: answered)."""
        if not self.until("!PLU.run && !PLU.wait.length || !!document.querySelector('.dlg')", 20):
            self.problem("Planung: %s wird nicht fertig gespeichert" % what)
            return False
        if self.js("!!document.querySelector('.dlg')"):
            return "asked"
        self.settle()
        return self.js(self.PLAN_NOW) != before

    def do_plan(self, rnd):
        """The planning saves itself: a figure typed and left (Tab, Enter, a click beside it, the page left), a choice, a planning
        model -- the service holds it at once, no button; what is no number stays in its field, marked and explained, and nothing
        is saved; Esc puts the old figure back; "Rückgängig" puts back exactly what was, "Plan zurücksetzen" untouched."""
        if self.js("!B() || !document.querySelector('#p_model')"):
            return
        before, way = self.js(self.PLAN_NOW), rnd.choice(["tab", "enter", "beside", "leave", "nonsense", "esc", "choice", "model", "empty", "range", "rule", "rule", "figure", "event", "event"])
        ids = {"p_horizont": ("horizon_months", 1, 60), "p_infl": ("inflation_percent_pa", 0, 8), "p_se": ("income_increase_percent_pa", -3, 6), "p_sa": ("expense_increase_percent_pa", -3, 6), "p_rendite": ("return_percent_pa", -4, 9)}
        fid = rnd.choice(sorted(ids))
        key, lo, hi = ids[fid]
        n = rnd.randint(lo, hi) if key == "horizon_months" else rnd.randint(lo * 10, hi * 10) / 10
        typed, box = ("%g" % n).replace(".", self.js("DEC")), self.pg.locator("#" + fid)
        self.note("Planung %s: %s %s" % (fid, way, typed))
        self.count["Planung geändert"] = self.count.get("Planung geändert", 0) + 1
        if way in ("tab", "enter", "beside", "leave", "empty"):
            box.fill("" if way == "empty" else typed)
            if way == "enter":
                box.press("Enter")
            elif way == "leave":
                self.js("() => { location.hash = '#cashflow'; }")
                self.until("S.tab === 'cashflow' && !!document.querySelector('#main .cf-tbl')", 15)
            else:
                box.press("Tab") if way != "beside" else box.evaluate("e => e.blur()")
            changed = self.plan_saved(before, fid)
            now = json.loads(self.js(self.PLAN_NOW))
            if way == "empty" and key in now["set"] or way != "empty" and abs(now[key] - n) > 1e-9:
                self.problem("Planung: %s „%s“ (%s), gespeichert ist %s" % (fid, typed, way, now[key]))
            if way == "leave":
                self.js("() => { location.hash = '#planning'; }")
                self.until("S.tab === 'planning' && !!document.querySelector('#p_model')", 15)
                self.settle()
            shown = self.js("id => document.getElementById(id).value", fid)
            if shown.replace("\u2212", "-") != ("" if way == "empty" else typed):          # (a number stands there with a real minus)
                self.problem("Planung: %s zeigt „%s“ statt „%s“" % (fid, shown, typed))
        elif way in ("nonsense", "range", "esc"):
            was = box.input_value()
            box.fill({"nonsense": "viel", "range": "99999", "esc": typed}[way])
            box.press("Escape" if way == "esc" else "Tab")
            changed = self.plan_saved(before, fid)
            if way == "range":          # (refused by the service: the browser's own line about it is no problem)
                self.errors[:] = [e for e in self.errors if not ("400" in e and "/api/plan" in e)]
            if changed:
                self.problem("Planung: %s mit „%s“ hat etwas gespeichert" % (fid, way))
            said = self.js("id => { const e = document.getElementById(id); return [e.value, e.classList.contains('invalid'), document.querySelector('.pl-params .findings').textContent.trim()]; }", fid)
            if way == "esc" and (said[0] != was or said[1]) or way != "esc" and (not said[1] or not said[2]):
                self.problem("Planung: %s nach „%s“: %s" % (fid, way, said))
            if way != "esc":          # put right again: the note goes
                box.fill(was); box.press("Tab"); self.plan_saved(before, fid)
                if self.js("!!document.querySelector('.pl-params .invalid') || !!document.querySelector('.pl-params .findings').textContent.trim()"):
                    self.problem("Planung: %s berichtigt, der Hinweis bleibt" % fid)
        else:
            if way == "model":
                self.pg.locator("#p_model button").nth(rnd.randrange(4)).click()
            elif way == "event":          # a new event as a sentence, or one that stands there: its month, its amount, out
                lines = self.pg.locator(".ev-line")
                if lines.count() and rnd.random() < 0.6:
                    line = lines.nth(rnd.randrange(lines.count()))
                    rid = line.get_attribute("data-rule")
                    if line.get_attribute("aria-expanded") != "true":
                        line.click()
                    row = self.pg.locator(".ev-row:has(.ev-line[data-rule=%s])" % json.dumps(rid, ensure_ascii=False))
                    how = rnd.choice(["amount", "month", "active", "del"])
                    self.note("Ereignis %s: %s" % (rid, how))
                    if how == "amount":
                        row.locator(".ev-betrag").fill(typed); row.locator(".ev-betrag").press("Enter")
                    elif how == "month":
                        row.locator(".ev-monat").select_option(index=rnd.randrange(row.locator(".ev-monat option").count()))
                    elif how == "active":
                        row.locator(".ev-aktiv").click()
                    else:
                        row.locator(".ev-del").click()
                else:
                    row = self.pg.locator(".ev-new")
                    row.locator(".ev-art").select_option(rnd.choice(["expense", "income"]))
                    row.locator(".ev-betrag").fill(typed); row.locator(".ev-text").fill("Ereignis %d" % rnd.randrange(3))
                    row.locator(".ev-wdh").select_option(rnd.choice(["once", "monthly", "yearly"]))
                    row.locator(".ev-save").click()
            elif way == "figure":          # a loan's or an account's figure: typed, or emptied (what stands in grey then applies)
                boxes = self.pg.locator(".pl-form input[data-pk]:visible")
                if not boxes.count():
                    return
                one = boxes.nth(rnd.randrange(boxes.count()))
                pk, value = one.get_attribute("data-pk"), rnd.choice([typed, "", "0"])
                self.note("%s: %s" % (pk, value or "leer"))
                one.fill(value); one.press("Tab")
                changed = self.plan_saved(before, pk)
                shown = self.js("pk => ($$('#main [data-pk]').find(e => e.dataset.pk === pk) || {}).value", pk)
                same = self.js("([a, b]) => numIn(a) === numIn(b)", [shown, value])          # (an amount is shown with its cents: 5,1 as 5,10)
                if shown is None or not same:
                    self.problem("Planung: %s zeigt „%s“ statt „%s“" % (pk, shown, value))
            elif way == "rule":          # a row's own rule, behind its tag: a method (with its amount) or an increase
                tags = self.pg.locator(".ptable .tag[data-rule]")
                if not tags.count():          # (an area without income and expenses has no row to rule)
                    return
                tag = tags.nth(rnd.randrange(tags.count()))
                rid = tag.get_attribute("data-rule")
                if tag.get_attribute("aria-expanded") != "true":
                    tag.click()
                box = self.pg.locator(".tag[data-rule=%s] + .edit" % json.dumps(rid, ensure_ascii=False))
                method = rnd.choice(["fix", "yearly_amount", "rolling6", "prev_year", "none", ""])
                self.note("Regel %s: %s" % (rid.replace("\x01", " › "), method or "Standard"))
                if rnd.random() < 0.7:
                    box.locator(".meth").select_option(method)
                    if method in ("fix", "yearly_amount") and self.js("sel => { const e = document.activeElement; return e.matches('.edit .amount') && !e.value; }", ""):
                        self.pg.keyboard.type(typed); self.pg.keyboard.press("Tab")
                else:
                    box.locator(".steig-art").select_option(rnd.choice(["", "0"]))
            else:
                if self.js("!document.querySelector('.pl-more').open"):
                    self.pg.locator(".pl-params .pl-more summary").click(position={"x": 4, "y": 6}); self.settle()
                sel = self.pg.locator("#" + rnd.choice(["p_m_in", "p_g_in", "p_m_out", "p_g_out"]))
                sel.select_option(index=rnd.randrange(sel.locator("option").count()))
            changed = self.plan_saved(before, way)
            if changed == "asked":
                how = rnd.choice(["keep", "replace", ""])
                self.pg.locator(".dlg button[data-v='%s']" % how).click()
                self.until("!document.querySelector('.dlg')", 5)
                changed = self.plan_saved(before, way)
                if not how and changed:
                    self.problem("Planung: Rückfrage abgebrochen, trotzdem gespeichert")
        self.check()
        if changed and rnd.random() < 0.6:
            self.note("Planung: Rückgängig")
            if self.js("document.querySelector('#plan-undo').disabled"):
                self.problem("Planung: geändert, aber „Rückgängig“ ist aus")
            else:
                self.pg.locator("#plan-undo").click()
                self.plan_saved(before, "Rückgängig")
                if self.js(self.PLAN_NOW) != before:
                    self.problem("Planung: Rückgängig stellt nicht her, was vorher galt")
                changed = False
        own = random.Random("plan cell %d %d" % (self.c.seed, self.n))          # (a stream of its own: the case's steps stay as they were)
        if own.random() < 0.4 and self.plan_cell(own):
            changed = True
        if changed:
            self.snaps.clear(); self.latest.clear()          # (what the pages show has changed, as after "Sync")
            if self.ref:
                self.ref["stale"] = True
        self.settle()

    def plan_cell(self, rnd):
        """A value of its own in a cell of the table (double click), often in the running month as planned: the service holds it under its
        month, the cell shows it -- in the running month what is booked where that is more -- and the actual column stays. -> changed"""
        run = self.js("B() && B().plan_running")
        cells = self.js("""run => $$('#main .ptable td.plan.editable[data-month]').filter(e => e.getClientRects().length).map(e => { const r = e.closest('tr');
            return {key: r.dataset.key, cat: r.dataset.cat ?? null, m: e.dataset.month, run: e.dataset.month === run}; })""", run)
        if not run or not cells:
            return False
        c = rnd.choice([x for x in cells if x["run"]] or cells) if rnd.random() < 0.6 else rnd.choice(cells)
        v, before = rnd.choice([-1, 1]) * rnd.randint(1, 4000), self.js(self.PLAN_NOW)
        self.note("Planwert %s%s, %s: %s" % (c["key"], " › " + c["cat"] if c["cat"] is not None else "", c["m"], v))
        self.count["Planwert in der Zelle"] = self.count.get("Planwert in der Zelle", 0) + 1
        at = "([k, cat, m]) => $$('#main .ptable td.plan.editable[data-month]').find(e => { const r = e.closest('tr'); return r.dataset.key === k && (r.dataset.cat ?? null) === cat && e.dataset.month === m; })"
        cell, actual = [c["key"], c["cat"], c["m"]], "m => B().cashflow.sums[m].bank"
        was = self.js(actual, run[:-1])
        td = self.pg.evaluate_handle(at, cell).as_element()
        td.scroll_into_view_if_needed(); td.evaluate("e => e.dispatchEvent(new MouseEvent('dblclick', {bubbles: true}))")
        self.pg.keyboard.type(str(v)); self.pg.keyboard.press("Enter")
        if self.plan_saved(before, "Planwert") == "asked":
            self.pg.locator(".dlg button[data-v='replace']").click(); self.plan_saved(before, "Planwert")
        got = self.js("([k, cat, m]) => { const r = ((B().plan || {}).rows || {})[k] || {}, x = cat === null ? r : (r.categories || {})[cat] || {}; return (x.amounts || {})[m]; }", [c["key"], c["cat"], c["m"][:7]])
        if got is None or abs(abs(got) - abs(v)) > 0.005:
            self.problem("Planung: Planwert %s nicht gespeichert, sondern %s" % (v, got))
        elif c["run"]:
            shown = self.js("a => { const e = (%s)(a); return e ? numIn(e.dataset.plan) : null; }" % at, cell)
            # (a row of the loan schedule: the value typed is how much is paid, whatever its sign -- the loan says which way, in the running
            # month as in every later one; never more repaid than is owed)
            loan = c["cat"] is None and self.js("([k, m]) => { for (const s of B().cashflow.sections) for (const z of s.rows) if (s.name + '/' + z.row === k && ((z.plan || {}).rule || {}).method === 'loans') return [z.kind, z.plan.proposal[m] || 0]; return null; }", [c["key"], c["m"]])
            if loan and shown is not None:
                got = -abs(got) if (loan[1] or shown) < 0 else abs(got)
                if loan[0] == "repayment" and abs(shown) < abs(got) and shown * got >= 0:
                    got = shown
            if shown is not None and abs(shown - got) > 0.005:
                self.problem("Planung: der laufende Monat plant %s statt %s" % (shown, got))
        if self.js(actual, run[:-1]) != was:
            self.problem("Planung: ein Planwert ändert den gebuchten Stand")
        self.settle()
        return self.js(self.PLAN_NOW) != before

    def do_new_version(self):
        """Now and then a new version is found while a page is open: its line waits for the next page opened, the page stays
        where it is -- whatever page that is, also as it is loaded anew; gone again, nothing of it is left."""
        if self.app is None or self.c.kind == "demo" or not self.js("!!S.STATUS && $('#banner').classList.contains('hidden') && !!$('#main').firstElementChild"):
            return
        was, self.app.update_info = self.app.update_info, {"available": "99.0.0", "newer": True}
        self.note("neue Version gefunden, Seite offen")
        try:
            got = self.js("async () => { const top = () => $('#main').getBoundingClientRect().top + scrollY, a = top(), x = await loadAll(); return [!!S.STATUS.update.newer, $('#banner').classList.contains('hidden'), Math.abs(top() - a) < 1]; }")
            if got != [True, True, True]:
                self.problem("eine neue Version schiebt die offene Seite: %s" % got)
        finally:
            self.app.update_info = was
            self.count["neue Version bei offener Seite"] = self.count.get("neue Version bei offener Seite", 0) + 1
            self.js("async () => { const st = await api('/api/status'); S.STATUS = st; UPD_LATER = null; }")

    def do_booked(self, rnd):
        """Auto-Buchungen open while a sync of its own books or finds something (a loan payment came in): the page shows that
        check by itself, whatever the report is at. In the demo, which reads no MoneyMoney of this world: nothing."""
        if self.app is None or self.c.kind == "demo" or self.js("location.hash") != "#bookings":
            return
        if self.c.kind == "test":
            for _ in range(rnd.choice([0, 1, 1, 2])):
                T.MockBridge.state["txs"].append(F.tx("ga.kk", T.TODAY - datetime.timedelta(days=rnd.randint(1, 20)), -round(rnd.uniform(500, 7000), 2), "Verkäufer",
                                                      F.ANNUITY_TEXT, "Umbuchung", F.SELLER_IBAN))
        late = rnd.random() < 0.5          # the page being drawn just then, its answer from before the check arriving last of all
        self.note("Abgleich von selbst, Auto-Buchungen offen%s" % (", die Antwort von davor kommt zuletzt" if late else ""))
        if late:
            self.js(LATE_RUNS)
        self.app.do_run(None, True)
        self.count["von selbst abgeglichen"] = self.count.get("von selbst abgeglichen", 0) + 1
        last = self.store.load("state.json").get("last_run") or {}
        want = [last.get("time"), last.get("written"), len(last.get("proposals") or [])]
        seen = "(() => { const l = (BOOK.runs || {}).last_run || {}; return [l.time, l.written, (l.proposals || []).length]; })()"
        if late:
            kept = self.js("async () => { await pollStatus().catch(() => {}); const was = runSig((BOOK.runs || {}).last_run); await window.__late(); return runSig((BOOK.runs || {}).last_run) === was; }")
            if not kept:          # (the report done would have it drawn anew -- under load only after most of a minute)
                self.problem("Auto-Buchungen: die ältere Antwort liegt über der neuen")
        else:
            self.js("pollStatus().catch(() => {})")
        if not self.until("w => JSON.stringify(%s) === JSON.stringify(w)" % seen, 20, want):
            self.problem("Auto-Buchungen zeigt den Abgleich von eben nicht: %s statt %s" % (self.js(seen), want))
        self.snaps.clear(); self.latest.clear()          # (booked: what the other pages show has changed, as after "Sync")
        if self.ref:
            self.ref["stale"] = True
        self.settle()

    def do_paid(self, rnd):
        """Auffällig open and a bill paid twice comes in: drawn anew, the page names it with both payments behind "Umsätze ▾"; "In
        Ordnung" takes that one alone away, the tab counts one less, and it stays away when the page is drawn anew. Without a new one
        (the demo, another world): one that is shown."""
        shown = "[...document.querySelectorAll('#main .kp-group')].map(b => b.dataset.key)"
        if self.app is not None and self.c.kind == "test" and "payments" in (self.js("Object.keys(S.CFG.reminders || {}).filter(k => S.CFG.reminders[k])") or []):
            who = "Dachdecker %s" % rnd.choice(["Nord", "Süd", "West"])
            for n in range(2):
                T.MockBridge.state["txs"].append(F.tx("priv.giro", T.TODAY - datetime.timedelta(days=rnd.randint(1, 6) + 7 * n), -(300.0 + self.n), who, "Rechnung %d" % (70000 + self.n)))
            self.note("Rechnung doppelt bezahlt, Auffällig offen")
            self.app.do_run(None, True)
            self.js("pollStatus().catch(() => {})")
            if str(F.uid("priv")) not in {str(x) for x in service.assign_skipped(self.app.config, service.bereiche_for(self.app.ledger, self.app.config))}:
                self.js("(() => { KZ.doubts = null; route(); })()")
                if not self.until("([n, a]) => ((KZ.d || {}).payments || []).some(f => f.kind === 'twice' && f.name === n && f.amount === a && f.transactions.length === 2)", 20, [who, 300.0 + self.n]):
                    self.problem("Auffällig nennt die doppelte Zahlung nicht")
            self.snaps.clear(); self.latest.clear()      # (booked: what the other pages show has changed, as after "Sync")
            if self.ref:
                self.ref["stale"] = True
            if not self.settle():
                return
        keys = self.js(shown)
        if not keys or self.js("S.STATUS.local === false"):
            return
        key, before = rnd.choice(keys), self.js("kzDoubtN(KZ.d)")
        self.note("In Ordnung: Zahlung %s" % key[:6])
        tap = self.pg.locator(".kp-group[data-key='%s'] .kp-ok" % key).first
        tap.tap(timeout=5000) if self.mobile else tap.click(timeout=5000)
        if not self.until("([k, n]) => !document.querySelector(`.kp-group[data-key='${k}']`) && kzDoubtN(KZ.d) === n", 12, [key, before - 1]):
            self.problem("In Ordnung: die Zahlung steht noch da oder die Zahl stimmt nicht")
        self.settle()
        self.js("route()")
        if not self.until("n => !!KZ.d && kzDoubtN(KZ.d) === n && !document.querySelector('#main .loading')", 12, before - 1) or key in self.js(shown):
            self.problem("In Ordnung: nach dem Neuzeichnen wieder da")
        self.count["Zahlungen in Ordnung"] = self.count.get("Zahlungen in Ordnung", 0) + 1
        self.snaps.clear(); self.latest.clear()
        self.settle()

    def do_new_investment(self, rnd):
        """"Neue Investition" (Investitionen, above the list): a kind chosen in its menu makes one at once -- no question in a
        window --, its page opens with the name selected in its field. Typed over -- a redraw in the background meanwhile (the report
        anew) keeps what is typed and the cursor in it -- and saved with Enter or by leaving the field: the page is headed by it."""
        if self.js("location.hash !== '#properties'"):
            self.js("location.hash = '#properties'")
        if not self.until("!!document.querySelector('#im-new') && !document.querySelector('#main .loading')", 8):
            return self.problem("Neue Investition: kein Knopf auf Investitionen")
        asked = len([x for x in self.log if "Rückfrage „" in x])
        self.pg.click("#im-new", timeout=4000)
        if not self.until("document.querySelectorAll('#ctx button').length > 1", 3):
            return self.problem("Neue Investition: kein Menü der Arten")
        kinds = self.js("[...document.querySelectorAll('#ctx button')].map(b => b.innerText.trim())")
        i = rnd.randrange(len(kinds)); name = "Probe %d" % rnd.randrange(1000, 10000)
        self.note("Neue Investition: %s, „%s“" % (kinds[i], name))
        self.pg.locator("#ctx button").nth(i).click(timeout=4000)
        self.snaps.clear(); self.latest.clear()          # one more in the list (and in the figures): no page shows what it showed (night of 3.18.261)
        if self.ref:
            self.ref["stale"] = True
        field = "(() => { const n = document.activeElement; return !!n && /^(iv|im)-name$/.test(n.id) ? [n.value, n.selectionStart, n.selectionEnd] : null; })()"
        if not self.until("(f => !!f && f[0].length > 0 && f[1] === 0 && f[2] === f[0].length)(%s)" % field, 8):
            return self.problem("Neue Investition: die Seite öffnet nicht mit dem Namen markiert (%s: %s)" % (self.js("location.hash"), self.js(field)))
        if len([x for x in self.log if "Rückfrage „" in x]) != asked:
            self.problem("Neue Investition: fragt in einem Fenster")
        self.pg.keyboard.type(name[:4])
        self.js("(async () => { BER.as_of = 'x'; await pollStatus(); })()")          # the report anew meanwhile
        got = self.js(field)
        if not got or got[0] != name[:4]:
            self.problem("Neue Investition: Neuzeichnen im Hintergrund nahm, was getippt war (%s)" % got)
            return
        self.pg.keyboard.type(name[4:]); self.pg.keyboard.press(rnd.choice(("Enter", "Tab")))
        if not self.until("n => [...document.querySelectorAll('#main h2')].some(h => h.textContent.trim() === n)", 10, name):
            return self.problem("Neue Investition: „%s“ steht nach dem Speichern nicht über der Seite" % name)
        # the setup's step to this page is named like it and counts any kind as set up, not only a property
        if self.js("n => [...(S.CFG.real_estate || []), ...(S.CFG.investments || [])].some(x => x.name === n)", name) \
                and not self.js("(async () => { await stepsLoad(); const m = MODULES.find(m => m.id === 'properties'); return !!m && stepDone(m) && m.t === t('investitionen'); })()"):
            self.problem("Einrichtung: Schritt Investitionen nach „Neue Investition“ (%s) nicht erledigt oder anders benannt als die Seite" % kinds[i])
        self.count["Neue Investition"] = self.count.get("Neue Investition", 0) + 1
        self.settle()

    def do_statement(self, rnd):
        """Buchhaltung, Bilanz und GuV: a company, a month, items unfolded, accounts moved to other items and back, another chart. After each the
        page shows what the service gives for the same company and month, and the difference is what stands below it."""
        books = self.app.books
        have = sorted({e["area"] for e in books.entries() if books.counting(e["area"])})
        if not have:
            return
        self.js("location.hash = '#accounting/statement'")
        ready = "S.tab === 'accounting' && S.sub === 'statement' && !document.querySelector('#main .loading') && !!document.querySelector('#bu-ent')"
        if not self.until(ready, 8):
            return self.problem("Bilanz und GuV öffnet nicht")
        area = rnd.choice(have)
        self.pg.select_option("#bu-ent", area, timeout=4000)
        if not self.until("a => !!BU.st && BU.st.area === a && !!BU.st.now && document.querySelector('#bu-ent').value === a && !document.querySelector('#main .loading')", 8, area):
            return self.problem("Bilanz und GuV: %s wird nicht gezeigt" % area)
        for _ in range(rnd.randint(1, 5)):
            self.snaps.clear(); self.latest.clear()      # (another company, month, item: not what stood there before)
            self.settle(); self.check()
            n = lambda sel: self.js("s => document.querySelectorAll(s).length", sel)
            discs, moves, loose = n(".bu-st [data-bo]"), n(".bu-st .bu-move"), n(".bu-loose select")
            what = rnd.choice(["chart", "month", "begins"] + ["open"] * 2 * bool(discs) + ["move"] * 3 * bool(moves) + ["loose"] * 2 * bool(loose))
            self.note(what)
            if what == "open":
                self.pg.locator(".bu-st [data-bo]").nth(rnd.randrange(discs)).click(timeout=4000)
            elif what in ("move", "loose"):
                if what == "move":
                    self.pg.locator(".bu-st .bu-move").nth(rnd.randrange(moves)).click(timeout=4000)
                    if not self.until("!!document.querySelector('.bu-st select.bu-item')", 8):
                        return self.problem("Bilanz: Stift öffnet keine Auswahl")
                box = self.pg.locator(".bu-st select.bu-item" if what == "move" else ".bu-loose select").first
                no, all_ = box.get_attribute("data-no"), self.js("[...document.querySelector('select.bu-item').options].map(o => o.value)")
                to = rnd.choice(all_[1:] if what == "loose" else all_)
                if box.input_value() == to:
                    box.press("Escape") if what == "move" else None
                    continue
                box.select_option(to)
                if not self.until("a => (BU.st.now.accounts[a[1]] || []).some(x => x.no === a[0]) || !BU.st.layout.assets.concat(BU.st.layout.claims, BU.st.layout.income).some(g => g[1].includes(a[1]))", 8, [no, to]):
                    return self.problem("Bilanz: Konto %s steht nach der Wahl nicht unter %s" % (no, to))
            elif what == "chart":
                self.pg.select_option("#bu-chart", rnd.choice(["", "SKR03", "SKR04"]))
            elif what == "begins":
                month = rnd.randrange(13)
                self.pg.select_option("#bu-begins", str(month))
                # (what the user said of a file itself stands: its first month as entered there, whatever month the year begins with -- seed 13562393;
                # and a stretch its heading names from before that year on, January to February with a year from February -- _since, seed 651842922)
                said = lambda: next((e["said"].get("from") for e in self.app.books.entries() if e["id"] == self.js("((BU.st || {}).now || {}).id")), None)
                if not self.until("m => BU.st.begins === m && (!m || !BU.st.now.from || +BU.st.now.from.slice(5) === m || BU.st.now.from >= BU.st.now.to || BU.st.now.from < BU.st.now.to.slice(0, 5) + String(m).padStart(2, '0') && +BU.st.now.to.slice(5) >= m)", 8, month) and not (self.js("BU.st.begins") == month and said() and said() == self.js("BU.st.now.from")):
                    return self.problem("Bilanz und GuV: das Geschäftsjahr beginnt nach der Wahl nicht im Monat %d" % month)
            else:
                self.pg.select_option("#bu-to", index=rnd.randrange(n("#bu-to option")))
            end = time.time() + 8
            while True:
                to = self.js("(document.querySelector('#bu-to') || {}).value")
                want = service.accounting_statement(self.app, area, to or "")["now"]
                got = self.js("""() => BU.st && BU.st.now ? [BU.st.now.id, BU.st.now.diff, BU.st.now.assets, BU.st.now.result, BU.st.now.loose.length, document.querySelectorAll('.bu-loose tr').length] : null""")
                if got == [want["id"], want["diff"], want["assets"], want["result"], len(want["loose"]), len(want["loose"])] or (want["nothing"] and got and got[0] == want["id"]):
                    break
                if time.time() > end:
                    return self.problem("Bilanz und GuV (%s): die Seite zeigt %s, Kontor hat %s" % (what, got, [want[k] for k in ("id", "diff", "assets", "result")]))
                self.pg.wait_for_timeout(100)
            if abs(want["diff"] - sum(want["off"].values())) > 0.02:
                return self.problem("Bilanz: Abweichung %s nicht erklärt: %s" % (want["diff"], want["off"]))
        self.snaps.clear(); self.latest.clear()
        if self.ref:
            self.ref["stale"] = True
        self.count["Bilanz und GuV"] = self.count.get("Bilanz und GuV", 0) + 1
        self.settle()

    def do_figures(self, rnd):
        """Buchhaltung, Kennzahlen: a company, a month, a stretch, figures unfolded. After each the page shows what the service gives, and every
        figure's parts add up to it."""
        books = self.app.books
        have = sorted(a for a in service.accounting_areas(self.app) if books.figures(a))
        if not have:
            return
        self.js("location.hash = '#accounting/figures'")
        ready = "S.tab === 'accounting' && S.sub === 'figures' && !document.querySelector('#main .loading') && !!document.querySelector('#bu-ent')"
        if not self.until(ready, 8):
            return self.problem("Kennzahlen öffnen nicht")
        area = rnd.choice(have)
        self.pg.select_option("#bu-ent", area, timeout=4000)
        if not self.until("a => document.querySelector('#bu-ent').value === a && !document.querySelector('#main .loading') && !!document.querySelector('.bu-fig')", 8, area):
            return self.problem("Kennzahlen: %s werden nicht gezeigt" % area)
        for _ in range(rnd.randint(1, 5)):
            self.snaps.clear(); self.latest.clear()      # (another company, month, stretch: not what stood there before)
            self.settle(); self.check()
            discs = self.js("document.querySelectorAll('.bu-fig [data-bo]:not([disabled])').length")
            what = rnd.choice(["month", "span"] + ["open"] * 2 * bool(discs))
            self.note(what)
            if what == "open":
                self.pg.locator(".bu-fig [data-bo]:not([disabled])").nth(rnd.randrange(discs)).click(timeout=4000)
            else:
                box = "#bu-to" if what == "month" else "#bu-span"
                self.pg.select_option(box, index=rnd.randrange(self.js("s => document.querySelectorAll(s + ' option').length", box)))
            end = time.time() + 8
            while True:
                to, span = self.js("[(document.querySelector('#bu-to') || {}).value, (document.querySelector('#bu-span') || {}).value]")
                want = service.accounting_figures(self.app, area, to or "", span or "")["now"]
                rows = {**want["flows"], **want["stocks"]}
                got = self.js("Object.fromEntries([...document.querySelectorAll('.bu-fig tr')].filter(r => r.querySelector('.disc')).map(r => [r.querySelector('.disc').dataset.bo.slice(2), r.cells[1].textContent.trim()]))")
                if got == self.js("rows => Object.fromEntries(Object.entries(rows).map(([k, v]) => [k, v == null ? '–' : F(v)]))", {k: x["v"] if x else None for k, x in rows.items()}):
                    break
                if time.time() > end:
                    return self.problem("Kennzahlen (%s): die Seite zeigt %s, Kontor hat %s" % (what, got, {k: x and x["v"] for k, x in rows.items()}))
                self.pg.wait_for_timeout(100)
            wrong = {k: x for k, x in rows.items() if x and abs(x["v"] - sum(x["parts"].values())) > 0.02}
            if wrong:
                return self.problem("Kennzahlen: Teile ergeben die Zahl nicht: %s" % wrong)
        self.snaps.clear(); self.latest.clear()
        if self.ref:
            self.ref["stale"] = True
        self.count["Kennzahlen"] = self.count.get("Kennzahlen", 0) + 1
        self.settle()

    def do_beside(self, rnd):
        """Bilanz or Übersicht of a company with a trial balance: its items on no account are there as the service gives them, and nowhere else."""
        have = [a for a in service.accounting_areas(self.app) if (service.accounting_beside(self.app, a) or {}).get("now")]
        if not have:
            return
        area, page = rnd.choice(have), rnd.choice(["balance", "overview"])
        self.note("%s of %s" % (page, area))
        self.js("location.hash = '#log'")
        self.until("S.tab === 'log' && !ROUTE_LIVE && asDrawn()", 8)          # (drawn -- the page before it, another company's, stood there still: seed 273101563)
        self.js("([a, p]) => { S.area = a; location.hash = '#' + p; }", [area, page])
        self.snaps.clear(); self.latest.clear()
        if not self.until("p => S.tab === p && !ROUTE_LIVE && asDrawn() && !!document.querySelector(p === 'balance' ? '.bu-bes' : '.ov-books')", 10, page):
            return self.problem("Laut Buchhaltung: %s zeigt für %s nichts" % (page, area))
        now = service.accounting_beside(self.app, area)["now"]
        if page == "balance":
            got = self.js("[...document.querySelectorAll('.bu-bes tbody tr')].map(r => [...r.cells].slice(1).map(c => c.textContent.trim()))")
            want = [[r["books"], r["accounts"] if r["n"] or r["accounts"] is None else "", r["apart"]] for r in now["rows"]] + [[now["books"], now["accounts"], now["apart"]]] + [[v, "", ""] for v in now["equity"].values()]
            want = self.js("rows => rows.map(r => r.map(v => v === '' ? '' : v == null ? t('unbekannt') : F(v)))", want)
        else:
            got, want = self.js("[...document.querySelectorAll('.ov-books-l .v')].pop().textContent.trim()"), self.js("v => F0(v) + ' €'", now["books"])
        if got != want:
            return self.problem("Laut Buchhaltung (%s): die Seite zeigt %s, Kontor hat %s" % (page, got, want))
        if self.ref:
            self.ref["stale"] = True
        self.count["Laut Buchhaltung"] = self.count.get("Laut Buchhaltung", 0) + 1
        self.settle()

    def do_tax_row(self, rnd):
        """Steuer: tab after tab of its one row, now and then another area or company. The same row on every tab, the one gone to
        marked, the menu's entry and the title the same; the company chosen last is the one of the other part, too."""
        self.js("location.hash = '#tax'")
        drawn = """h => location.hash === h && SCROLL.key === S.tab + '/' + S.sub && !document.querySelector('#main .loading')
            && [...document.querySelectorAll('#main .tabs button.on')].map(b => b.dataset.next).join() === h"""
        if not self.until(drawn, 8, "#tax"):
            return self.problem("Steuer öffnet nicht")
        row = "[...document.querySelectorAll('#main .tabs button')].map(b => b.dataset.next)"
        tabs, last, moved = self.js(row), None, False          # (moved: a tab that shows only some areas may have gone on to one of its own)
        if len([x for x in tabs if x.startswith("#tax")]) < 5 or len([x for x in tabs if x.startswith("#accounting")]) < 3:
            return self.problem("Steuer: Reiter fehlen: %s" % tabs)
        for _ in range(rnd.randint(2, 6)):
            self.snaps.clear(); self.latest.clear()      # (another tab, another company: not what stood there before)
            to = rnd.choice(tabs)
            self.note(to)
            self.pg.locator("#main .tabs button[data-next='%s']" % to).click(timeout=4000)
            if not self.until(drawn, 8, to):
                return self.problem("Steuer: %s öffnet nicht" % to)
            self.settle(); self.check()
            got = self.js("[%s.join(), [...document.querySelectorAll('#nav a.on')].map(a => a.getAttribute('href')).join(), document.querySelector('#page-title .pt').textContent === t('steuer')]" % row)
            if got != [",".join(tabs), "#tax", True]:
                return self.problem("Steuer, %s: Reiter, Menü oder Titel anders: %s" % (to, got))
            books = to.startswith("#accounting")
            moved = moved or to in ("#tax/form", "#tax/vat", "#tax/distribution")
            box = "#bu-ent" if books else "#st-ent"
            if not self.js("s => !!document.querySelector(s)", box):
                continue
            if last and (books or (to == "#tax" and not moved)) and self.js("s => document.querySelector(s).value", box) != last:
                return self.problem("Steuer, %s: nicht die zuletzt gewählte Gesellschaft" % to)
            if rnd.random() < 0.5:
                area = rnd.choice(self.js("s => [...document.querySelector(s).options].map(o => o.value)", box))
                self.pg.select_option(box, area, timeout=4000)
                if not self.until("a => (document.querySelector(a[0]) || {}).value === a[1] && !document.querySelector('#main .loading')", 8, [box, area]):
                    return self.problem("Steuer, %s: %s wird nicht gezeigt" % (to, area))
                last, moved = (area, False) if area in service.accounting_areas(self.app) else (last, True)          # (a private area: the books stay at the company)
        self.snaps.clear(); self.latest.clear()
        if self.ref:
            self.ref["stale"] = True
        self.count["Steuer"] = self.count.get("Steuer", 0) + 1
        self.settle()

    def do_books(self, rnd):
        """Buchhaltung: a file opened from the list of its company, then one thing after the other said about it -- a line that did not read
        corrected, left out, taken back; its period, its kind. After each the page shows what Kontor holds: as many open lines, the same
        deviation, the file still there."""
        books = self.app.books
        self.js("location.hash = '#accounting'")
        if not self.until("S.tab === 'accounting' && !document.querySelector('#main .loading') && (!!document.querySelector('#bu-ent') || !!document.querySelector('#main .card'))", 8):
            return self.problem("Buchhaltung öffnet nicht")
        if not books.entries():
            return self.settle()
        e = rnd.choice(books.entries())
        self.pg.select_option("#bu-ent", e["area"], timeout=4000)
        link = "#main .bu-t a[href='#accounting/%s']" % e["id"]
        if not self.until("s => !!document.querySelector(s)", 8, link):
            return self.problem("Buchhaltung: %s fehlt in der Liste ihrer Gesellschaft" % e["name"])
        self.note("Buchhaltung: %s" % e["name"])
        self.pg.click(link, timeout=4000)
        shown = "id => S.sub === id && !!BU.file && BU.file.id === id && !!document.querySelector('#bu-kind') && !document.querySelector('#main .loading')"
        if not self.until(shown, 8, e["id"]):
            return self.problem("Buchhaltung: %s öffnet nicht" % e["name"])
        for _ in range(rnd.randint(1, 4)):
            self.settle(); self.check()
            left, back = self.js("document.querySelectorAll('.bu-take').length"), self.js("document.querySelectorAll('.bu-undo').length")
            what = rnd.choice(["take", "take", "out"] * bool(left) + ["undo"] * bool(back) + ["to", "kind"])
            self.note(what)
            if what == "take":
                row = self.pg.locator(".bu-open tbody tr:has(.bu-take)").nth(rnd.randrange(left))
                row.locator(".bu-v").fill(rnd.choice(["0", "12,34", "1.234,56", "987654"]))
                if row.locator(".bu-no").count():
                    row.locator(".bu-no").fill("4999")
                if row.locator(".bu-sh").count():
                    row.locator(".bu-sh").select_option(rnd.choice(["1", "-1"]))
                row.locator(".bu-take").click(timeout=4000)
            elif what in ("out", "undo"):
                self.pg.locator(".bu-" + what).nth(rnd.randrange(left if what == "out" else back)).click(timeout=4000)
            elif what == "to":
                self.pg.fill("#bu-to", "2026-%02d" % rnd.randint(1, 12)); self.pg.dispatch_event("#bu-to", "change")
            else:
                self.pg.select_option("#bu-kind", rnd.choice(["susa", "bwa", "proof"]))
            now = lambda: books.of(e["id"])
            same = """x => S.sub === x.id && !!BU.file && BU.file.kind === x.kind && (BU.file.to || '') === x.to && BU.file.unsure.filter(u => !u.fixed).length === x.open
                && document.querySelector('#bu-kind').value === x.kind && document.querySelectorAll('.bu-open tbody tr').length === BU.file.unsure.filter(u => !(BU.file.which_side && u.why === 'side')).length"""
            end = time.time() + 8
            while True:                                  # (the click's request under way: what Kontor holds changes meanwhile)
                r, x = books.read(e["id"]), now()
                want = {"id": e["id"], "kind": r["kind"], "to": r.get("to") or "", "open": len([u for u in r["unsure"] if not u.get("fixed")])}
                if self.js(same, want):
                    break
                if time.time() > end:
                    return self.problem("Buchhaltung, %s (%s): die Seite zeigt nicht, was Kontor hat: %s, %s" % (e["name"], what, want, x.get("said")))
                self.pg.wait_for_timeout(100)
        self.snaps.clear(); self.latest.clear()          # (what the list shows has changed)
        if self.ref:
            self.ref["stale"] = True
        self.count["Buchhaltung"] = self.count.get("Buchhaltung", 0) + 1
        self.settle()

    def do_hold(self, rnd):
        """A button to hold (what writes to MoneyMoney: Freigeben, Kategorie zuweisen, Meine eintragen, Rückgängig, In MoneyMoney
        buchen, the assistant's card): a plain click or a press let go early does nothing -- the click says how it goes --, held long
        enough with the mouse, a finger (Chromium: a touch as on the iPhone) or with Space or Enter it acts exactly once, the click of
        the release not again -- nor on whatever was drawn under it meanwhile; nothing of it stays half filled. Pressed once it
        stands still (a night of 3.18.261: pressed while the page beside a side window just closed widened again, the button
        wrapped away from under the pointer)."""
        got = self.pick(HOLDABLE)
        if not got:
            return
        way = rnd.choice(("click", "early", "mouse", "space", "enter") + (("touch",) if self.c.engine == "chromium" else ()))
        self.note("Halten (%s) %s" % ({"click": "nur geklickt", "early": "zu früh losgelassen", "mouse": "gehalten", "touch": "mit dem Finger gehalten", "space": "Leertaste gehalten", "enter": "Enter gehalten"}[way], got))
        if self.js(FREE) != "ok":
            self.note("verdeckt oder nicht im Blick, übersprungen")
            self.note_state()
            return
        ms = self.js("HOLD_MS")
        # pressed where it stands once it stands still (a page still widening or wrapping anew moves it from under the pointer)
        still, end, last = "(() => { const e = document.querySelector('[data-cp]'), r = e && e.getBoundingClientRect(); return r && [r.x, r.y, r.width].map(Math.round).join(','); })()", time.time() + 3, None
        while time.time() < end:
            now = self.js(still)
            if now is None:                               # (figures on their way came in, the page drawn anew: another button by now -- seed 555689388)
                return self.note("neu gezeichnet, übersprungen")
            if now == last:
                break
            last = now
            self.pg.wait_for_timeout(80)
        # now and then the page is busy while it is let go: held long enough or too early by the press's own times, not by when the
        # page comes to it (a night of 3.18.299; drawn apart: the way stays as it was)
        busy = way in ("early", "mouse", "touch", "space", "enter") and random.Random("hold busy %d %d" % (self.c.seed, self.n)).random() < 0.4
        if busy:
            self.note("Seite beim Loslassen beschäftigt")
        there = self.js("""(() => { const b = document.querySelector('[data-cp]'); if (!b) return false; window.__holdHits = 0; window.__holdElse = []; window.__holdFor = 0;
            let from = 0; addEventListener('pointerdown', e => { from = e.timeStamp; }, {capture: true, once: true});
            addEventListener('pointerup', e => { window.__holdFor = from ? e.timeStamp - from : 0; }, {capture: true, once: true});
            if (%s) b.addEventListener(%s, () => setTimeout(() => { const end = performance.now() + 700; while (performance.now() < end); }, %d), {once: true});
            if (!b.__holdOn) { b.__holdOn = true; b.addEventListener('click', () => { window.__holdHits++; }); }          // (once: a button that stays is held again later)
            if (!window.__holdElseOn) { window.__holdElseOn = true; addEventListener('click', e => { if (e.isTrusted && window.__holdElse && !(e.target.closest && e.target.closest('[data-cp]'))) window.__holdElse.push((e.target.id ? '#' + e.target.id : e.target.tagName) + ' „' + (e.target.textContent || '').trim().slice(0, 30) + '“'); }); }
            document.querySelector('#toast').classList.add('hidden'); return true; })()""" % ("true" if busy else "false", "'keydown'" if way in ("space", "enter") else "'pointerdown'",
                                                                                  ms // 4 if way == "early" else ms - 150))
        loc = self.pg.locator("[data-cp='1']").first
        box = there and self.js("(e => { const r = e && e.getBoundingClientRect(); return r && {x: r.x, y: r.y, width: r.width, height: r.height}; })(document.querySelector('[data-cp]'))")
        if not box:
            return self.note("neu gezeichnet, übersprungen")
        if way in ("space", "enter"):
            key = " " if way == "space" else "Enter"
            if not self.js("(e => !!e && (e.focus(), true))(document.querySelector('[data-cp]'))"):
                return self.note("neu gezeichnet, übersprungen")
            self.pg.keyboard.down(key); self.pg.wait_for_timeout(ms + 250); self.pg.keyboard.up(key)
        elif way == "click" and self.mobile:
            loc.tap(timeout=4000)
        elif way == "touch":
            cdp = self.pg.context.new_cdp_session(self.pg)
            try:
                cdp.send("Input.dispatchTouchEvent", {"type": "touchStart", "touchPoints": [{"x": box["x"] + box["width"] / 2, "y": box["y"] + box["height"] / 2}]})
                self.pg.wait_for_timeout(ms + 250); cdp.send("Input.dispatchTouchEvent", {"type": "touchEnd", "touchPoints": []})
            finally:
                cdp.detach()
        else:
            self.pg.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
            self.pg.mouse.down(); self.pg.wait_for_timeout({"click": 40, "early": ms // 2}.get(way, ms + 250)); self.pg.mouse.up()
        self.pg.wait_for_timeout((150 if way != "touch" else 500) + (700 if busy else 0))
        # (let go early by this walk's clock -- on a computer under load the browser got it later: held long enough then, by its own times)
        hits, held = self.js("window.__holdHits"), way in ("mouse", "touch", "space", "enter") or (way == "early" and self.js("window.__holdFor") >= ms)
        if hits:                                          # (it wrote or took back: what the pages show changes with it, as for Zuordnen)
            self.snaps.clear(); self.latest.clear()
            if self.ref:
                self.ref["stale"] = True
        # drawn anew while it was held, by figures already on their way: nothing happens, and Kontor says so
        if held and not hits and self.js("!document.querySelector('[data-cp]') && document.querySelector('#toast').textContent === t('halten_neu')"):
            self.note("beim Halten neu gezeichnet"); self.count["Halten: neu gezeichnet"] = self.count.get("Halten: neu gezeichnet", 0) + 1
        elif hits != (1 if held else 0):
            self.problem("Halten: %s – der Knopf handelte %d-mal (erwartet %d)" % (way, hits, 1 if held else 0))
        other = self.js("(() => { const x = window.__holdElse || []; window.__holdElse = null; return x; })()")
        if other:
            self.problem("Halten: %s – derselbe Druck klickte danach noch auf %s" % (way, ", ".join(other[:3])))
        if way == "click" and not self.until("!document.querySelector('#toast').classList.contains('hidden') && document.querySelector('#toast').textContent === t('halten_tip')", 3):
            self.problem("Halten: ein bloßer Klick sagt nicht, dass zu halten ist")
        if self.settle():
            self.check()

    def do_search(self, rnd):
        """Umsätze & Belege, the search typed letter by letter -- now and then with the list slow to come (a slow Mac: a list on its
        way while the next letters come), now and then a letter put in further left or taken out: no letter is lost, the field
        says at once what was typed and searched in the end is exactly that (3.18.240: letters typed while a list was on its way
        went). Afterwards the search as it was before (the walk goes on as it would have)."""
        if not self.js("(() => { const f = document.querySelector('#uf-q'); return !!f && f.getClientRects().length > 0; })()") or not self.stable():
            return
        was = self.js("S.uf.q")
        slow = rnd.choice([0, 0, 250, 600, 1100])
        words = self.js("[...new Set(UMS.transactions.slice(0, 40).flatMap(u => (u.name || '').toLowerCase().split(/\\s+/)).filter(w => /^[a-zäöüß]{3,}$/.test(w)))]") or ["miete"]
        text = " ".join(rnd.choice(words)[:rnd.randint(2, 9)] for _ in range(rnd.randint(1, 3)))
        if rnd.random() < 0.3:
            text += rnd.choice([" -x", " | ab", ' "' + rnd.choice(words)[:4] + '"', " 12", " >5", " ^ ab", " (ab | cd)", " -(ab ^ cd)", " (ab", ' "ab', "|ab) x"])
        ops = []
        for ch in text:
            ops.append(("type", ch))
            if rnd.random() < 0.12:
                ops.append(("back", None)); ops.append(("type", ch))
            if rnd.random() < 0.08:
                n = rnd.randint(1, 3); ops += [("left", n), ("type", rnd.choice("xyz")), ("end", None)]
        self.note("Suche getippt %r%s" % (text, ", Liste %d ms langsam" % slow if slow else ""))
        self.js("""ms => { if (!window.__cpSlow) { window.__cpSlow = true; const o = api;
            api = async (...a) => { if (window.__cpSlowMs && String(a[0]).startsWith('/api/transactions?')) await new Promise(r => setTimeout(r, window.__cpSlowMs)); return o(...a); }; }
            window.__cpSlowMs = ms; const f = window.__cpField = document.querySelector('#uf-q'); f.focus(); f.select(); }""", slow)
        want, at = "", 0
        try:
            for i, (op, x) in enumerate(ops):
                if op == "type":
                    self.pg.keyboard.type(x); want, at = want[:at] + x + want[at:], at + 1
                elif op == "back":
                    self.pg.keyboard.press("Backspace"); want, at = want[:max(0, at - 1)] + want[at:], max(0, at - 1)
                elif op == "left":
                    for _ in range(x):
                        self.pg.keyboard.press("ArrowLeft")
                    at = max(0, at - x)
                else:
                    self.pg.keyboard.press("End"); at = len(want)
                self.pg.wait_for_timeout(rnd.choice([5, 40, 120, 300, 420]))
                got = self.js("document.querySelector('#uf-q') ? document.querySelector('#uf-q').value : null")
                if got != want:
                    return self.problem("Suche getippt: im Feld steht %r statt %r (nach %d von %d Schritten)" % (got, want, i + 1, len(ops)))
            if not self.until("!UFQ.timer && !ROUTE_LIVE", 15) or not self.settle():
                return
            got = self.js("[S.uf.q, document.querySelector('#uf-q').value, umsQuery().get('q') || '']")
            if got != [want, want, want]:
                self.problem("Suche getippt %r: gesucht %r, im Feld %r, gefragt %r" % (want, got[0], got[1], got[2]))
            if not self.js("document.querySelector('#uf-q') === window.__cpField"):          # (made anew it knows of nothing typed: ⌘Z took nothing back)
                self.problem("Suche getippt %r: danach steht dort ein anderes Feld" % want)
            corrected = self.js("[...document.querySelectorAll('input[type=search]')].filter(f => f.spellcheck || f.getAttribute('autocorrect') !== 'off' || f.getAttribute('autocapitalize') !== 'off').map(f => f.id)")
            if corrected:          # (the Mac app: "xyz" became "Xyz" as the field was put back)
                self.problem("Suchfeld, in dem macOS Getipptes berichtigt: %s" % corrected)
            self.check()
            if self.c.engine == "webkit" and not self.mobile and want != was and rnd.random() < 0.5:
                self.note("Suche: Widerrufen")
                self.pg.keyboard.press("Control+z")
                if self.js("document.querySelector('#uf-q').value") == want:          # (a letter deleted and typed again is one step: taken back, the same stands there -- the next one shows)
                    self.pg.keyboard.press("Control+z")
                if self.js("document.querySelector('#uf-q').value") == want:
                    self.problem("Suche getippt %r: Widerrufen nimmt nichts zurück" % want)
                if not self.until("!UFQ.timer && !ROUTE_LIVE", 15) or not self.settle():
                    return
                want = self.js("document.querySelector('#uf-q').value")
                if self.js("S.uf.q") != want:
                    self.problem("Suche nach Widerrufen: gesucht %r, im Feld %r" % (self.js("S.uf.q"), want))
            if rnd.random() < 0.35:
                self.search_condition(rnd, want, words)
        finally:
            self.js("q => { window.__cpSlowMs = 0; ufqDrop(); if (S.uf.q !== q) { S.uf.q = q; route(); } }", was)
            self.settle()

    @staticmethod
    def joined(was, j, w):
        """A condition joined to the search as typed (the page's ufqJoin, the test's own): a quote not closed left out, a bracket
        never opened too, brackets not closed closed; in brackets where the search binds looser than the join (side by side, then
        ^, then |) -- ^ to ^ not."""
        q = was
        if q.count('"') % 2:
            i = q.rfind('"'); q = q[:i] + " " + q[i + 1:]
        depth, inq, top, out = 0, False, set(), ""
        for c in q:
            if c == '"':
                inq = not inq
            elif not inq and c == "(":
                depth += 1
            elif not inq and c == ")":
                if not depth:
                    out += " "
                    continue
                depth -= 1
            elif not inq and not depth and c in "|^":
                top.add(c)
            out += c
        q = (out.strip() + ")" * depth).strip()
        if not q:
            return w
        wrap = bool(top) if j == "" else (j == "^" and "|" in top)
        return ("(" + q + ")" if wrap else q) + (" %s " % j if j else " ") + w

    def search_condition(self, rnd, want, words):
        """Umsätze & Belege, the search's options: a condition added -- "und", "oder" or "entweder oder", a field, "enthält" or
        "enthält nicht", a text, an amount or a day --, by Enter or its button: the search is the words before (in brackets where
        they bind looser than the join; a bracket not closed closed, a quote not closed left out) and the condition as a word with
        its field ("betrag:>100", '-name:"zum loewen"'), in the field and asked for; the panel stays open, the text gone, the
        field, how and the join as chosen."""
        if not self.js("!!document.querySelector('#uf-f-qopt > summary')"):
            return
        k = rnd.choice(["name", "purpose", "type", "comment", "category", "account", "refs", "amount", "date"]); neg = rnd.random() < 0.35
        v = (rnd.choice(["12,50", " >100", "<=20", "-75", ">= 1.000", "0", "(>100)"]) if k == "amount" else rnd.choice(["2026", "03.2026", ">=01.01.2025", "15.3.", "2025-12", "(2026)"]) if k == "date"
             else rnd.choice([rnd.choice(words), " ".join(rnd.sample(words, min(2, len(words)))), rnd.choice(words)[:3] + ":x", "-" + rnd.choice(words), '"' + rnd.choice(words) + '" x',
                              rnd.choice(words) + " (x)", "a^" + rnd.choice(words), "(" + rnd.choice(words)]))
        en = self.js("LANG") == "en"
        pre = ("-" if neg else "") + dict(zip(["name", "purpose", "type", "comment", "category", "account", "refs", "amount", "date"],
                                              "name purpose type comment category account ref amount date".split() if en
                                              else "name zweck art kommentar kategorie konto iban betrag datum".split()))[k] + ":"
        if k in ("amount", "date"):
            word = pre + "".join(c for c in v if not c.isspace() and c not in '"|^()')
        else:
            word = " ".join(pre + ('"%s"' % x if any(c.isspace() or c in "|:^()" for c in x) or x.startswith("-") else x) for x in (" ".join(p.split()) for p in v.split('"')) if x)
        self.note("Suchoption: %s %s %r" % (k, "enthält nicht" if neg else "enthält", v))          # (und/oder: noted once chosen below)
        if self.js("!!document.querySelector('#main details.fpop[open]:not(#uf-f-qopt)')"):          # another filter's panel still open lies over
            self.note("anderer Filter zu")                                  # it (a night of 3.18.299): closed by a press on the search, as a user goes on
            (self.pg.locator("#uf-q").tap if self.mobile else self.pg.locator("#uf-q").click)(position={"x": 24, "y": 8}, timeout=5000)
            if not self.until("!document.querySelector('#main details.fpop[open]:not(#uf-f-qopt)')", 3):
                return self.problem("ein offener Filter bleibt offen, wenn daneben in die Suche gedrückt wird")
        if not self.js("document.querySelector('#uf-f-qopt').open"):
            (self.pg.locator("#uf-f-qopt > summary").tap if self.mobile else self.pg.locator("#uf-f-qopt > summary").click)(timeout=5000)
            if not self.until("document.querySelector('#uf-f-qopt').open", 5):
                return self.problem("Suchoptionen: öffnen sich nicht")
        j = rnd.choice(["", "", "|", "^"]) if want.strip() else ""          # (a join only with words to join to -- else it stands disabled)
        if want.strip():
            self.pg.select_option("#ufq-join", j, timeout=4000)
            self.note("Suchoption verknüpft mit %s" % {"": "und", "|": "oder", "^": "entweder oder"}[j])
        elif not self.js("document.querySelector('#ufq-join').disabled"):
            self.problem("Suchoption: „und/oder“ wählbar, obwohl nichts gesucht wird")
        self.pg.select_option("#ufq-field", k, timeout=4000); self.pg.select_option("#ufq-neg", "1" if neg else "", timeout=4000)
        self.pg.locator("#ufq-text").fill(v, timeout=4000)
        if rnd.random() < 0.5:
            self.pg.locator("#ufq-text").press("Enter")
        else:
            (self.pg.locator("#ufq-add").tap if self.mobile else self.pg.locator("#ufq-add").click)(timeout=5000)
        if not self.until("!UFQ.timer && !ROUTE_LIVE", 15) or not self.settle():
            return
        then = self.joined(want.strip(), j, word)
        got = self.js("[S.uf.q, document.querySelector('#uf-q').value, umsQuery().get('q') || '']")
        if got != [then, then, then]:
            self.problem("Suchoption %s %r: gesucht %r statt %r, im Feld %r, gefragt %r" % (k, v, got[0], then, got[1], got[2]))
        got = self.js("(() => { const d = document.querySelector('#uf-f-qopt'); return d ? [d.open, document.querySelector('#ufq-text').value, document.querySelector('#ufq-field').value, document.querySelector('#ufq-neg').value, document.querySelector('#ufq-join').disabled] : null; })()")
        if want.strip() and got and self.js("document.querySelector('#ufq-join').value") != j:
            self.problem("Suchoption: danach %r statt %r" % (self.js("document.querySelector('#ufq-join').value"), j))
        if got != [True, "", k, "1" if neg else "", False]:
            self.problem("Suchoption %s: danach offen, Text, Feld, wie: %r" % (k, got))
        self.check()

    def do_side(self, rnd):
        """A booking's side window -> "In MoneyMoney eintragen" (the button, or Enter in the field): the line under the field says at once
        that it is on its way, then what came of it; the panel stays open, it and the row in the list behind it show the category the
        service has for that booking by then -- and the button is free again."""
        self.js("location.hash = '#transactions'")
        if not self.until("S.tab === 'transactions' && !!document.querySelector('#ums-rows tr[data-id]')", 12) or not self.settle():
            return
        rows = self.js("""[...document.querySelectorAll('#ums-rows tr[data-id]')].filter(r => +r.dataset.id > 0 && (b => b.top > 120 && b.bottom < innerHeight - 90)(r.getBoundingClientRect())).map(r => +r.dataset.id)""")
        if not rows:
            return
        i, tap = rnd.choice(rows), (lambda sel: self.pg.locator(sel).first.tap(timeout=5000)) if self.mobile else (lambda sel: self.pg.locator(sel).first.click(timeout=5000))
        tap("#ums-rows tr[data-id='%d'] td.c-name" % i)
        if not self.until(DRAWER_READY + " && !!document.querySelector('#drawer #dr-kat')", 8):
            self.problem("Seitenfenster: öffnet nicht für Umsatz %d" % i)
            return
        cats = self.js("[...document.querySelectorAll('#drawer #dr-kats option')].map(o => o.value)")
        if not cats:
            return self.tidy()
        cat, enter = rnd.choice(cats), rnd.random() < 0.4
        self.note("Seitenfenster: Umsatz %d → %s%s" % (i, cat, " (Enter)" if enter else ""))
        self.pg.locator("#drawer #dr-kat").fill(cat)
        self.js("""() => { const el = document.querySelector('#dr-cat-say'), asked = () => performance.getEntriesByType('resource').filter(e => e.name.includes('/api/categories/assign')).length, n = asked();
            window.__said = null; performance.setResourceTimingBufferSize(100000);
            new MutationObserver(() => { if (window.__said == null && el.textContent) window.__said = asked() - n; }).observe(el, {childList: true, subtree: true, characterData: true}); }""")
        if enter:
            self.pg.locator("#drawer #dr-kat").press("Enter")
        else:
            tap("#drawer #dr-cat-btn")
        self.snaps.clear(); self.latest.clear()          # what the pages show changes with it
        if self.ref:
            self.ref["stale"] = True
        if not self.until("window.__said != null", 3):
            self.problem("Seitenfenster: „In MoneyMoney eintragen“ sagt nichts")
        elif self.js("window.__said"):
            self.problem("Seitenfenster: „In MoneyMoney eintragen“ meldet sich erst mit der Antwort des Dienstes")
        # (another category there, or one of yours waits: asked -- answered either way)
        done = "!CW.on && !document.querySelector('#dr-cat-btn.busy') && !document.querySelector('.dlg-back')"
        for _ in range(3):
            self.until("document.querySelector('.dlg-back') || (%s)" % done, 20)
            if not self.js("!!document.querySelector('.dlg-back')"):
                break
            tap(rnd.choice([".dlg-back [data-v='']", ".dlg-back [data-v]:not([data-v=''])"]))
            self.pg.wait_for_timeout(100)
        if not self.until(done, 20):
            self.problem("Seitenfenster: kein Ergebnis nach „In MoneyMoney eintragen“")
            return
        look = lambda: self.js("""async i => { const u = (await api('/api/transactions?limit=1&ids=' + i)).transactions[0], p = document.querySelector('#dr-cat-now'), r = document.querySelector(`#ums-rows tr[data-id="${i}"]`),
            say = document.querySelector('#dr-cat-say'), c = CP(u.category);
            return {open: document.querySelector('#drawer').classList.contains('open') && !!p, want: c, panel: p ? p.textContent : null, row: r ? r.textContent : null, say: say ? say.textContent : null, busy: !!say && say.classList.contains('busy')}; }""", i)
        end, got = time.time() + 8, look()
        fits = lambda g: g["open"] and not g["busy"] and g["say"] and g["want"] in g["panel"]
        while not fits(got) and time.time() < end:
            self.pg.wait_for_timeout(200)
            got = look()
        if not fits(got):
            self.problem("Seitenfenster nach dem Eintragen: %s" % got)
        self.pg.keyboard.press("Escape") if not self.mobile else tap("#drawer .close")
        self.until("!document.querySelector('#drawer').classList.contains('open')", 3)
        self.settle()
        self.check()

    def do_assign(self, rnd):
        """Kategorisieren → Zuordnen: a group -- now and then only some of its transactions, now and then clicked twice at once --
        leaves at once, before the service answers, and no "wird geladen" comes; once the service has it, what the page holds is
        what the service says (the counts and sums above, each group's transactions and sum; a transaction taken out stays open,
        a second click takes nothing more). Not what the page shows: its suggestions and how sure they are (they learn from it)."""
        if self.js("location.hash") != "#categories":
            self.js("location.hash = '#categories'")
        if not self.until("S.tab === 'categories' && !S.sub && !!KZ.open && !!document.querySelector('#kz-f-amount > summary')", 12) or not self.settle():
            return
        if self.js("!!document.querySelector('#main details.fpop[open]')"):          # a filter's panel left open over the groups (the iPhone: the areas'
            self.pg.keyboard.press("Escape")                                         # lay on the next "Umsätze ▾", a night of 3.18.278): shut first, as a hand does
            self.until("!document.querySelector('#main details.fpop[open]')", 2)
        keys = self.js("[...document.querySelectorAll('#main .kz-group')].filter(b => b.querySelector('.kz-save') && b.getClientRects().length).map(b => b.dataset.key)")
        cats = self.js("[...document.querySelectorAll('#kz-kats option')].map(o => o.value)")
        if not keys or not cats:
            return
        key, cat = rnd.choice(keys), rnd.choice(cats)
        box = ".kz-group[data-key=%s]" % json.dumps(key, ensure_ascii=False)          # ("dachdecker süd": \u00fc is no letter in a selector)
        tap = (lambda sel: self.pg.locator(sel).first.tap(timeout=5000)) if self.mobile else (lambda sel: self.pg.locator(sel).first.click(timeout=5000))
        out = None
        if self.js("k => KZ.open.groups.find(g => g.key === k).ids.length", key) >= 2 and rnd.random() < 0.4:
            if not self.js("b => !!document.querySelector(b + ' .kz-sel')", box):
                tap(box + " .kz-toggle")
                if not self.until("b => !!document.querySelector(b + ' .kz-sel')", 10, box) or not self.settle():
                    return
            rows = self.js("b => [...document.querySelectorAll(b + ' .kz-sel')].map(c => +c.dataset.id)", box)
            out = rnd.choice(rows)
            tap(box + " .kz-sel[data-id='%d']" % out)
            if not self.until("([k, i]) => (KZ.aus[k] || new Set()).has(i)", 3, [key, out]):
                self.problem("Zuordnen: Umsatz lässt sich nicht abwählen")
                return
        chosen = self.js("([k, o]) => KZ.open.groups.find(g => g.key === k).ids.filter(i => i !== o)", [key, out])
        twice = rnd.random() < 0.3
        self.note("Zuordnen %s%s%s → %s" % (key[:24], " ohne 1" if out else "", " (doppelt)" if twice else "", cat))
        self.js("""() => { const m = document.querySelector('#main'), slow = t('der_dienst_antwortet_noch_nicht'); window.__slow = false;
            if (window.__slowWatch) window.__slowWatch.disconnect();
            window.__slowWatch = new MutationObserver(() => { if (m.innerText.includes(slow)) window.__slow = true; });
            window.__slowWatch.observe(m, {childList: true, subtree: true}); }""")
        self.pg.locator(box + " .kz-kat").first.fill(cat)
        if twice and not self.mobile:
            self.pg.locator(box + " .kz-save").first.dblclick(timeout=5000)
        else:
            tap(box + " .kz-save")
            if twice:
                try:
                    self.pg.locator(box + " .kz-save").first.tap(timeout=300, force=True)
                except Exception:
                    pass                                 # (gone or inert already: as it should be)
        self.snaps.clear(); self.latest.clear()          # what the pages show changes with it
        if self.ref:
            self.ref["stale"] = True
        if not self.until("c => !KZ.open.groups.some(g => g.ids.some(i => c.includes(i)))", 3, chosen):
            self.problem("Zuordnen: die Gruppe bleibt stehen, bis der Dienst antwortet")
        if not self.until("KZ.fly.size === 0 && S.tab === 'categories' && !S.sub", 30):
            self.problem("Zuordnen: keine Antwort des Dienstes")
            return
        self.pg.wait_for_timeout(300)                    # (a list asked for again after an error or a question: drawn by now)
        self.settle()
        if self.js("(() => { window.__slowWatch.disconnect(); return window.__slow; })()"):
            self.problem("Zuordnen: „wird geladen“ erschien")
        # its note at the foot of the window ("… werden in MoneyMoney eingetragen", 7 s) takes no tap meant for what lies under it
        # (on the iPhone it stood over the next group's "Zuordnen", a night of 3.18.231)
        if self.js("(n => !n.classList.contains('hidden') && (r => r.width > 0 && n.contains(document.elementFromPoint(r.x + r.width / 2, r.y + r.height / 2)))(n.getBoundingClientRect()))(document.querySelector('#toast'))"):
            self.problem("Zuordnen: die Meldung unten fängt Klicks und Tipps ab, die dem darunter gelten")
        # (the service's list for every level: what is sure changes as it learns -- a group may leave the level filter's list)
        # ... and the report follows the assignment in the background: what it pairs as transfers may move with it (a payment
        # assigned no longer the other side of one, that one counted again) -- once it has, the page asks and follows (kzFollow):
        # looked at until both agree, at most 20 s (night of 3.18.261)
        look = lambda: self.js("""async () => { const here = KZ.open, q = `/api/categories/unassigned?min=${encodeURIComponent(KZ.min)}&max=${encodeURIComponent(KZ.max)}&level=`;
            const there = await api(q), g = o => Object.fromEntries(o.groups.map(x => [x.key, [x.count, Math.round(x.sum * 100), [...x.ids].sort((a, b) => a - b)]]));
            const top = o => [o.open, o.assigned, Math.round((o.open_sum || 0) * 100), Math.round((o.assigned_sum || 0) * 100), o.groups_total];
            return {here: top(here), there: top(there), gh: g(here), gt: g(there), cut: there.groups_shown > there.groups.length}; }""")
        agree = lambda got: got["here"] == got["there"] and all(got["gt"].get(k, v) == v and (k in got["gt"] or got["cut"]) for k, v in got["gh"].items())
        end, got = time.time() + 20, look()
        while not agree(got) and time.time() < end:
            self.pg.wait_for_timeout(500)
            got = look()
        if got["here"] != got["there"]:
            self.problem("Zuordnen: Zähler/Summen der Seite %s, des Dienstes %s (offen, zugeordnet, offen €, zugeordnet € in Cent, Gruppen)" % (got["here"], got["there"]))
        for k, v in got["gh"].items():
            if k not in got["gt"] and not got["cut"]:
                self.problem("Zuordnen: Gruppe %s nur auf der Seite" % k[:30])
            elif k in got["gt"] and got["gt"][k] != v:
                self.problem("Zuordnen: Gruppe %s auf der Seite %s, beim Dienst %s (Anzahl, Summe in Cent)" % (k[:30], v[:2], got["gt"][k][:2]))
        still = {i for v in got["gt"].values() for i in v[2]}
        if still & set(chosen):
            self.problem("Zuordnen: zugeordnete Umsätze noch offen: %s" % sorted(still & set(chosen))[:5])
        if out and out not in still and (not got["cut"] or key in got["gt"]):
            self.problem("Zuordnen: der abgewählte Umsatz wurde mit zugeordnet")
        self.js("KZ.open && (KZ.open.__learned = true)")          # (what the page holds now: its suggestions from before -- see learned)
        self.check()

    def do_save(self):
        """⌘S on the booking rules: nothing changed -- nothing saved (and not the browser's "save page"); a change -- saved."""
        if self.c.kind == "empty" or self.mobile:
            return self.do_toggle()
        if self.js("location.hash") != "#accounts/rules":
            self.js("location.hash = '#accounts/rules'")
            if not self.until("!!document.querySelector('#save-rules')", 8):
                return
            self.settle()
        self.note("Buchungsregeln, ⌘S")
        self.count["⌘S"] += 1
        self.js("""(() => { window.__saves = 0; window.__kept = null; const b = document.querySelector('#save-rules'); b.addEventListener('click', () => { window.__saves++; });
            if (!window.__keyWatch) { window.__keyWatch = true; window.addEventListener('keydown', e => { if (e.metaKey && e.key === 's') window.__kept = e.defaultPrevented; }); } })()""")
        if self.js("document.querySelector('#save-rules').disabled"):
            self.pg.keyboard.press("Meta+s"); self.pg.wait_for_timeout(150)
            if self.js("window.__saves") or self.js("window.__kept") is not True:
                self.problem("⌘S ohne Änderung: %s" % ("gespeichert" if self.js("window.__saves") else "nicht abgefangen (Browser würde die Seite sichern)"))
        self.iban_typed()
        if random.Random("iban %d %d" % (self.c.seed, self.n)).random() < 0.5:          # (a stream of its own: the case's steps stay as they were)
            self.iban_pick(random.Random("iban way %d %d" % (self.c.seed, self.n)))
        if random.Random("counter accounts %d %d" % (self.c.seed, self.n)).random() < 0.5:
            self.counter_accounts(random.Random("counter accounts way %d %d" % (self.c.seed, self.n)))
        if random.Random("mirror fold %d %d" % (self.c.seed, self.n)).random() < 0.5:
            self.mirror_fold(random.Random("mirror fold way %d %d" % (self.c.seed, self.n)))
        if random.Random("company value %d %d" % (self.c.seed, self.n)).random() < 0.5:
            self.company_value(random.Random("company value way %d %d" % (self.c.seed, self.n)))
        if random.Random("booked page %d %d" % (self.c.seed, self.n)).random() < 0.5 and not self.booked_page(random.Random("booked page way %d %d" % (self.c.seed, self.n))):
            return
        # a company's card is folded as a loan's row: its head unfolds it (and it stays so when the page is drawn anew)
        if self.js("(() => { const d = document.querySelector('.co-card'); return !!d && !d.open; })()"):
            self.pg.locator(".co-card summary h3").first.click()
            if not self.until("document.querySelector('.co-card').open && document.querySelector('.co-card .c-sw').getClientRects().length > 0", 3):
                return self.problem("ein Klick auf den Kopf einer Beteiligung klappt sie nicht auf")
            self.count["Beteiligung aufgeklappt"] += 1
        sw = self.js("(() => { const f = document.querySelector('.co-card .c-sw'); return f && f.getClientRects().length ? f.value : null; })()")
        if sw is None:
            self.check()
            return
        v = str(self.rnd.randint(1, 9))
        if v == sw:
            v = str(int(v) % 9 + 1)
        self.pg.locator(".co-card .c-sw").first.fill(v)
        if not self.until("!document.querySelector('#save-rules').disabled", 3):
            self.problem("eine Änderung macht die Regeln nicht speicherbar")
            return
        self.note("Schwelle %s" % v)
        if self.c.shell:          # the Mac app: its menu learns from the page that "Sichern" is on now (in the next frame -- before a person's ⌘S)
            self.until("(window.__menu || []).some(c => c.id === 'save' && c.on)", 3)
        self.pg.keyboard.press("Meta+s")
        if not self.until("document.querySelector('#save-rules').disabled && !DIRTY.on", 20):
            self.problem("⌘S speichert die geänderten Regeln nicht")
            return
        if not self.until("v => (S.CFG.companies || [])[0] && String((S.CFG.companies || [])[0].threshold) === v", 10, v):
            self.problem("⌘S: die Schwelle ist nicht gespeichert")
        self.snaps.clear(); self.latest.clear()          # other rules: other bookings and proposals -- no page shows what it showed
        if self.ref:
            self.ref["stale"] = True                     # ... and what a reference points to may be gone
        if self.settle():
            self.check()

    def do_setting(self, rnd):
        """A setting typed and its page left -- the field still in use, left just before, or confirmed: saved before the next page
        stands, once; the page that is gone saves nothing more."""
        self.js("location.hash = '#settings/moneymoney'")
        if not self.until("S.tab === 'settings' && !!document.querySelector('#e-voll') && !document.querySelector('#main .loading')", 8):
            return self.problem("Einstellungen, MoneyMoney-Abgleich öffnet nicht")
        self.settle()
        stands = lambda: (self.app.config.get("schedule") or {}).get("full_read_days")
        was, v, key, to = stands(), rnd.randint(2, 60), rnd.choice(["", "Tab", "Enter"]), rnd.choice(["#overview", "#balance", "#settings", "#accounts/rules"])
        v = v + 1 if v == was else v
        self.note("Einstellung %s, %s, weiter zu %s" % (v, key or "im Feld", to))
        self.js("""(() => { const a0 = window.__api1 = api; window.__set = 0; api = (p, b, m, ...r) => { if (p === '/api/config' && m === 'PUT') window.__set++; return a0(p, b, m, ...r); }; })()""")
        try:
            box = self.pg.locator("#e-voll"); box.fill(str(v))
            if key:
                box.press(key)
            self.js("h => go(h)", to)
            if not self.until("h => location.hash === h && !document.querySelector('#e-voll') && !document.querySelector('#main .loading')", 20, to):
                return self.problem("Einstellung geändert, die nächste Seite öffnet nicht")
            if stands() != v:
                self.problem("Einstellung beim Verlassen nicht gespeichert: %s statt %s" % (stands(), v))
            self.pg.wait_for_timeout(400)
            if self.js("window.__set") != 1:
                self.problem("Einstellung beim Verlassen %s-mal gespeichert" % self.js("window.__set"))
        finally:
            self.js("void (api = window.__api1)")
        self.count["Einstellung geändert"] = self.count.get("Einstellung geändert", 0) + 1
        self.snaps.clear(); self.latest.clear()
        if self.ref:
            self.ref["stale"] = True
        self.settle()

    def iban_typed(self):
        """A loan's or a counter booking's IBAN typed anew -- in pieces with spaces, in small letters, now and then pasted whole; then a
        space put somewhere in it: the field shows it at once without spaces, in capitals, the caret where it was; the rules stay as
        they were (the same IBAN again, or one typed into an empty field and taken out)."""
        rules = [s for s in ("#loans .item", "#counters .item") if self.js("s => !!document.querySelector(s)", s)]
        if not rules:
            return
        rule = self.rnd.choice(rules)
        if not self.js("s => document.querySelector(s).open", rule):
            self.pg.locator(rule + " summary .r-name").first.click()
            if not self.until("s => document.querySelector(s).open", 3, rule):
                return self.problem("ein Klick auf den Kopf einer Regel klappt sie nicht auf")
        field = rule + (" .f-iban" if rule.startswith("#loans") else " .b-ibans")
        if not self.js("s => { const f = document.querySelector(s); return !!f && f.getClientRects().length > 0; }", field):
            return
        clean = self.js("document.querySelector('#save-rules').disabled")
        was = self.pg.locator(field).first.input_value()
        rnd = self.rnd
        want = was or (rnd.choice(["DE", "AT", "NL", "GB", "FR"]) + "%02d" % rnd.randint(2, 98)
                       + "".join(rnd.choice("0123456789ABCDEFGHJKLMNPQRSTUVWXYZ" if i % 7 == 3 else "0123456789") for i in range(rnd.randint(10, 26))))
        typed, i = " " * rnd.randint(0, 2), 0
        while i < len(want):
            n = rnd.randint(1, 5)
            typed += "".join(ch.lower() if rnd.random() < 0.4 else ch for ch in want[i:i + n]) + " " * rnd.randint(0, 2)
            i += n
        pasted = rnd.random() < 0.4
        self.js("s => { const f = document.querySelector(s); f.focus(); f.select(); }", field)
        if pasted:
            self.pg.keyboard.insert_text(typed)
        else:
            self.pg.keyboard.type(typed)
        self.note("IBAN %s mit Leerzeichen%s" % ("eingefügt" if pasted else "getippt", " (Darlehen)" if rule.startswith("#loans") else ""))
        self.count["IBAN mit Leerzeichen eingegeben"] += 1
        got = self.js("s => document.querySelector(s).value", field)
        if got != want:
            return self.problem("IBAN %r %s: im Feld steht %r statt %r" % (typed, "eingefügt" if pasted else "getippt", got, want))
        at = rnd.randint(0, len(want))
        self.js("([s, k]) => document.querySelector(s).setSelectionRange(k, k)", [field, at])
        self.pg.keyboard.type(" ")
        got = self.js("s => { const f = document.querySelector(s); return [f.value, f.selectionStart]; }", field)
        if got != [want, at]:
            return self.problem("ein Leerzeichen an Stelle %d der IBAN: %r statt %r" % (at, got, [want, at]))
        if not was:
            self.js("s => { const f = document.querySelector(s); f.select(); }", field); self.pg.keyboard.press("Backspace")
        self.pg.keyboard.press("Tab")
        if clean and not self.until("document.querySelector('#save-rules').disabled", 3):
            self.problem("eine IBAN mit Leerzeichen eingegeben, wie sie war: die Regeln gelten als geändert")
    def iban_pick(self, rnd):
        """Booking rules, a new counter booking rule (now and then with one of the accounts as its own, and another of its area
        too): the arrow of its IBAN field is there exactly when an account has an IBAN; it lists them under their area's name --
        each area once, none without an account, none of the rule's own accounts -- within the window, an entry in focus; the one chosen puts its IBAN
        into the field and the next field appears; ↓ in that one lists the others (or says there are none), Esc back to its
        arrow. The rule removed again: as much to save as before."""
        before = self.js("document.querySelector('#save-rules').disabled")
        self.pg.locator("#add-counter").click()
        it = "#counters .item:last-child"
        if not self.until("!!document.querySelector('%s .b-ibans')" % it, 3):
            return self.problem("„Regel hinzufügen“ bringt keine Gegenbuchungsregel mit IBAN-Feld")
        self.count["IBAN aus Konto"] += 1
        n, arrows = self.js("[ibanAccounts().length, document.querySelectorAll('%s .gb-pick').length]" % it)
        if bool(n) != bool(arrows):
            self.problem("IBAN-Feld: %s, aber %d Konten mit IBAN" % ("ein Pfeil" if arrows else "kein Pfeil", n))
        own = []
        if n and rnd.random() < 0.5:                 # the rule's own accounts: one of those with an IBAN, now and then another of its area
            own = self.js("""([i, j, more]) => { const ks = ibanAccounts(), k = ks[i %% ks.length], box = document.querySelector('%s .acct-multi'), area = box.querySelector('.ap-area');
                if (area) { area.value = apAreaOf(k); area.dispatchEvent(new Event('change', {bubbles: true})); }
                const ts = [...box.querySelectorAll('.b-konto')], hit = ts.find(x => x.value.split(' | ')[0] === k.uuid); if (!hit) return [];
                hit.click(); if (more && ts.length > 1) ts.filter(x => x !== hit)[j %% (ts.length - 1)].click();
                return gbAccts(box.closest('.rule')).map(v => v.split(' | ')[0]); }""" % it, [rnd.randrange(1000), rnd.randrange(1000), rnd.random() < 0.5])
        look = """own => { const m = document.querySelector('#ctx'); if (!m) return ['keine Liste']; const r = m.getBoundingClientRect(), els = [...m.children], bad = [];
            const heads = els.filter(e => e.matches('.ctx-h')).map(e => e.textContent), want = ibanAccounts().filter(k => !own.includes(k.uuid) && !__held.includes(ibanOf(k)));
            if (r.top < 0 || r.bottom > innerHeight + 1 || r.left < 0 || r.right > innerWidth + 1) bad.push('reicht über das Fenster');
            if (!els.length || !els[0].matches('.ctx-h')) bad.push('beginnt nicht mit einem Bereich');
            els.forEach((e, i) => { if (e.matches('.ctx-h') && (!els[i + 1] || els[i + 1].matches('.ctx-h'))) bad.push('Bereich ohne Konto: ' + e.textContent); });
            if (new Set(heads).size !== heads.length) bad.push('ein Bereich zweimal');
            if (heads.length !== new Set(want.map(apAreaOf)).size) bad.push(heads.length + ' Bereiche statt ' + new Set(want.map(apAreaOf)).size);
            const n = m.querySelectorAll('button').length; if (n !== want.length) bad.push(n + ' Konten statt ' + want.length);
            if (!document.activeElement || !document.activeElement.closest('#ctx')) bad.push('kein Eintrag im Fokus');
            return bad; }"""
        if arrows:
            self.js("window.__held = []")
            self.pg.locator(it + " .gb-pick").last.click()
            if not self.until("!!document.querySelector('#ctx')", 3):
                self.problem("der Pfeil im IBAN-Feld öffnet keine Liste")
            else:
                for b in self.js(look, own):
                    self.problem("Liste der Konten mit IBAN: " + b)
                k = self.js("document.querySelectorAll('#ctx button').length")
                pick = rnd.randrange(k) if k else None
                if pick is not None:
                    self.pg.locator("#ctx button").nth(pick).click()
                    got = self.js("""own => { const fs = [...document.querySelectorAll('%s .b-ibans')].map(x => x.value), v = fs[fs.length - 2];
                        const k = ibanAccounts().find(k => ibanOf(k) === v && !own.includes(k.uuid)), a = [...document.querySelectorAll('%s .gb-acct')].map(x => x.textContent);
                        return {fs, ok: !!k, menu: !!document.querySelector('#ctx'), named: !!k && a[a.length - 2] !== '' && a[a.length - 2].startsWith(k.name) && a[a.length - 1] === ''}; }""" % (it, it), own)
                    self.note("IBAN aus Konto: Eintrag %d von %d" % (pick + 1, k))
                    if got["menu"] or not got["ok"] or len(got["fs"]) != 2 or got["fs"][-1]:
                        self.problem("IBAN aus Konto: Felder danach %s" % got["fs"])
                    elif not got["named"]:
                        self.problem("IBAN aus Konto: der Name des Kontos steht nicht grau neben der IBAN")
                    elif self.until("!document.querySelector('#save-rules').disabled", 3) is not True:
                        self.problem("IBAN aus Konto: nichts zu speichern")
                    else:
                        self.js("window.__held = [...document.querySelectorAll('%s .b-ibans')].map(x => x.value).filter(Boolean)" % it)
                        self.pg.locator(it + " .b-ibans").last.focus(); self.pg.keyboard.press("ArrowDown")
                        if self.js("ibanAccounts().some(k => !%s.includes(k.uuid) && !__held.includes(ibanOf(k)))" % json.dumps(own)):
                            if not self.until("!!document.querySelector('#ctx')", 3):
                                self.problem("↓ im leeren IBAN-Feld öffnet keine Liste")
                            else:
                                for b in self.js(look, own):
                                    self.problem("Liste der Konten mit IBAN (↓): " + b)
                                self.pg.keyboard.press("Escape")
                                if not self.until("!document.querySelector('#ctx') && document.activeElement === [...document.querySelectorAll('%s .gb-pick')].pop()" % it, 2):
                                    self.problem("Esc schließt die Liste nicht oder führt nicht zurück auf den Pfeil")
                        elif self.js("!!document.querySelector('#ctx')") or not self.until("document.querySelector('#toast').textContent.includes(t('gb_keine_konten_iban'))", 2):
                            self.problem("kein weiteres Konto mit IBAN: nicht gesagt")
                self.js("() => { if (CTX.close) CTX.close(); }")
        self.pg.locator(it + " .del").click()
        if not self.until("document.querySelector('#save-rules').disabled === %s" % json.dumps(before), 3):
            self.problem("Gegenbuchungsregel wieder entfernt: %s zu speichern" % ("etwas" if before else "nichts mehr"))
        self.settle()

    def booked_page(self, rnd):
        """Booking rules, nothing changed: a rule's "… gebucht" opens its side panel; "In Umsätze & Belege öffnen" at its top
        exactly when one of them is in MoneyMoney; a click: Umsätze & Belege with those bookings only (every other filter off,
        none shown that is not one of them, no more found than there are -- fewer where Kontor has just booked: the list takes
        those with the next evaluation), the filter named by the rule and its count; ✕ takes it away. Back to the rules: False
        where they are not there again."""
        if not self.js("document.querySelector('#save-rules').disabled"):
            return True
        n = self.js("document.querySelectorAll('.pv-booked').length")
        if not n:
            return True
        k = rnd.randrange(n)
        self.js("(() => { if (window.__taps === undefined) window.addEventListener('click', () => { window.__taps++; }, true); window.__taps = 0; })()")
        self.js("() => { if (window.__pv === undefined) window.addEventListener('click', e => { const b = e.target.closest && e.target.closest('.pv-booked'), p = b && RPV.list[+b.dataset.pv];"
                " if (p) window.__pv = {ids: p.booked_ids || [], label: p.label || ''}; }, true); window.__pv = null; }")
        self.pg.locator(".pv-booked").nth(k).click()
        opened = "!!document.querySelector('#drawer.open [data-ex=\"drawer.booked\"]')"
        if not self.until(opened, 3) and not self.js("window.__taps"):          # (a busy machine: the preview drawn anew before the button was up -- no click comes of it, one clicks again)
            self.settle()
            self.pg.locator(".pv-booked").nth(k).click()
        if not self.until(opened, 3):
            self.problem("ein Klick auf „… gebucht“ öffnet keine Seitenansicht (Klicks angekommen: %s, Fenster: %s)" % (self.js("window.__taps"), self.js("document.querySelector('#drawer').className + ' ' + (DRW.key || '')")))
            return True
        # (as it was when clicked: drawn anew since -- a sync, the report --, another rule may stand at that place: 229543736
        # held the six bookings of one rule against the two of another)
        pv = self.js("window.__pv")
        ids, link = pv["ids"], self.js("!!document.querySelector('#drawer #pvb-page')")
        if bool(ids) != link:
            self.problem("Seitenansicht „gebucht“: %s, aber %d Buchungen in MoneyMoney" % ("Weg zu Umsätze & Belege" if link else "kein Weg", len(ids)))
        if not link or not ids:
            self.pg.keyboard.press("Escape")
            return True
        self.count["gebucht → Umsätze & Belege"] += 1
        title = self.js("document.querySelector('#drawer h2').textContent")
        self.pg.locator("#drawer #pvb-page").click()
        if not self.until("location.hash === '#transactions' && !!document.querySelector('#ums-table') && !document.querySelector('#drawer').classList.contains('open')", 8):
            self.problem("„In Umsätze & Belege öffnen“ führt nicht dorthin")
        else:
            self.settle()
            got = self.js("""ids => { const tb = document.querySelector('#ums-table'), f = S.uf, has = new Set(ids);
                return {hits: +tb.getAttribute('aria-rowcount') - 1, same: JSON.stringify(f.ids) === JSON.stringify(ids), title: f.title,
                        other: !!(f.q || f.year || f.account || f.kats || f.date_from || f.date_to || f.min || f.max || f.ohne_beleg || f.mit_beleg || f.uncategorized_flag || f.cfRows),
                        stray: [...tb.querySelectorAll('tbody tr[data-id]')].filter(r => !has.has(+r.dataset.id)).length, chip: !!document.querySelector('[data-ids-x]')}; }""", ids)
            self.note("gebucht → Umsätze & Belege: %d von %d" % (got["hits"], len(ids)))
            if not got["same"] or got["other"] or got["title"] != title + (" · " + pv["label"] if pv["label"] else ""):
                self.problem("Umsätze & Belege aus „gebucht“: Filter %s" % {k: got[k] for k in ("same", "other", "title")})
            elif got["stray"] or got["hits"] > len(ids) or not got["chip"]:
                self.problem("Umsätze & Belege aus „gebucht“: %d Treffer bei %d Buchungen, %d fremde Zeilen, Filter %s" % (got["hits"], len(ids), got["stray"], "da" if got["chip"] else "nicht zu sehen"))
            else:
                self.pg.locator("[data-ids-x]").first.click()
                if not self.until("!(S.uf.ids || []).length && !document.querySelector('[data-ids-x]')", 5):
                    self.problem("✕ am Filter aus „gebucht“ nimmt ihn nicht weg")
        self.js("location.hash = '#accounts/rules'")
        if not self.until("!!document.querySelector('#save-rules')", 8):
            return False
        self.settle()
        return True

    def counter_accounts(self, rnd):
        """Booking rules, a new counter booking rule, its accounts: an area (where there are several), the pop-up beside it opened
        with a click -- within the window, a tick per account of that area, in its order --, some ticked with a click: its value
        the ticked ones' names (as its name for VoiceOver), the rule named by them (head and the name's placeholder), something
        to save; Esc closes it; another area: none ticked, nor back in the first (Safari's engine drew a box ticked as one of a
        rule removed before had been). The rule removed again: as much to save as before."""
        before = self.js("document.querySelector('#save-rules').disabled")
        self.pg.locator("#add-counter").click()
        it = "#counters .item:last-child"
        if not self.until("!!document.querySelector('%s .am-pop summary')" % it, 3):
            return self.problem("„Regel hinzufügen“ bringt keine Auswahl der Konten")
        self.count["Konten einer Gegenbuchungsregel"] += 1
        areas = self.js("s => [...document.querySelectorAll(s + ' .acct-multi .ap-area option')].map(o => o.value)", it)
        if areas:
            self.pg.locator(it + " .acct-multi .ap-area").select_option(rnd.choice(areas))
        area = self.js("s => { const a = document.querySelector(s + ' .acct-multi .ap-area'); return a ? a.value : null; }", it)
        self.pg.locator(it + " .am-pop summary").click()
        if not self.until("document.querySelector('%s .am-pop').open" % it, 3):
            return self.problem("Konten der Gegenbuchungsregel: ein Klick öffnet die Auswahl nicht")
        bad = self.js("""([s, area]) => { const p = document.querySelector(s + ' .am-list'), r = p.getBoundingClientRect(), bad = [];
            if (r.left < 0 || r.right > innerWidth + 1) bad.push('reicht über das Fenster');
            const want = S.KONTEN.filter(onlyLeaves).filter(k => area === null || apAreaOf(k) === area).map(k => k.uuid),
                  got = [...p.querySelectorAll('.b-konto')].map(x => x.value.split(' | ')[0]);
            if (JSON.stringify(got) !== JSON.stringify(want)) bad.push(got.length + ' Konten statt ' + want.length + ' (oder andere, andere Reihenfolge)');
            if (p.querySelector('.b-konto:checked')) bad.push('ein Konto schon angehakt');
            return bad; }""", [it, area])
        for b in bad:
            self.problem("Konten der Gegenbuchungsregel: " + b)
        k = self.js("s => document.querySelectorAll(s + ' .am-list .b-konto').length", it)
        picks = sorted(rnd.sample(range(k), min(k, rnd.randint(1, 3)))) if k else []
        for i in picks:
            self.pg.locator(it + " .am-list label").nth(i).click()
        got = self.js("""s => { const r = document.querySelector(s), on = [...r.querySelectorAll('.b-konto:checked')], sm = r.querySelector('.am-pop summary');
            return {n: on.length, value: sm.textContent.trim(), want: on.map(x => x.nextElementSibling.textContent).join(', '), label: sm.getAttribute('aria-label'),
                    names: on.map(x => refName(x.value)).join(', '), head: r.querySelector('summary .r-name').textContent, ph: r.querySelector('.b-name').placeholder}; }""", it)
        self.note("Gegenbuchungsregel: %d von %d Konten angehakt" % (got["n"], k))
        if got["n"] != len(picks):
            self.problem("Konten der Gegenbuchungsregel: %d angeklickt, %d angehakt" % (len(picks), got["n"]))
        elif picks and (got["value"] != got["want"] or got["label"] != self.js("t('gb_konto')") + ": " + got["want"]):
            self.problem("Konten der Gegenbuchungsregel: zeigt %r (VoiceOver %r) statt %r" % (got["value"], got["label"], got["want"]))
        elif picks and (got["head"] != got["names"] or got["ph"] != got["names"]):
            self.problem("Konten der Gegenbuchungsregel: Kopf %r, Name grau %r statt %r" % (got["head"], got["ph"], got["names"]))
        elif picks and self.until("!document.querySelector('#save-rules').disabled", 3) is not True:
            self.problem("Konten der Gegenbuchungsregel angehakt: nichts zu speichern")
        self.pg.keyboard.press("Escape")
        if not self.until("!document.querySelector('%s .am-pop').open" % it, 2):
            self.problem("Esc schließt die Auswahl der Konten nicht")
        others = [a for a in areas if a != area]
        if picks and others:
            self.pg.locator(it + " .acct-multi .ap-area").select_option(rnd.choice(others))
            if self.js("s => document.querySelectorAll(s + ' .b-konto:checked').length", it) or \
                    self.js("s => document.querySelector(s + ' .am-pop summary').textContent.trim()", it) != self.js("t('waehlen')"):
                self.problem("Konten der Gegenbuchungsregel: ein anderer Bereich lässt Konten angehakt")
            self.pg.locator(it + " .acct-multi .ap-area").select_option(area)          # back to the first: what was ticked there is not again
            if self.js("s => document.querySelectorAll(s + ' .b-konto:checked').length", it) or \
                    self.js("s => document.querySelector(s + ' .am-pop summary').textContent.trim()", it) != self.js("t('waehlen')"):
                self.problem("Konten der Gegenbuchungsregel: zurück im ersten Bereich wieder angehakt")
        self.pg.locator(it + " .del").click()
        if not self.until("document.querySelector('#save-rules').disabled === %s" % json.dumps(before), 3):
            self.problem("Gegenbuchungsregel wieder entfernt: %s zu speichern" % ("etwas" if before else "nichts mehr"))
        self.settle()

    def company_value(self, rnd):
        """Booking rules, a company's card: another method chosen shows only its own fields, a line added and removed again leaves
        nothing, back to the method before: nothing to save. "Herleitung" opens the calculation beside the page -- its last line
        is the value the rule keeps, or it says why there is none -- and closes again."""
        n = self.js("document.querySelectorAll('.co-card').length")
        if not n:
            return
        i, clean = rnd.randrange(n), self.js("document.querySelector('#save-rules').disabled")
        card, was = self.pg.locator(".co-card").nth(i), self.js("i => document.querySelectorAll('.co-card')[i].open", i)
        if not was:
            card.locator("summary h3").click()
        before = card.locator(".c-fw").input_value()
        for how in rnd.sample(["area", "substance", "ebitda"], 3) + [before]:
            card.locator(".c-fw").select_option(how)
            seen = self.js("i => [...new Set([...document.querySelectorAll('.co-card')[i].querySelectorAll('[data-fwm]')].filter(x => x.getClientRects().length).map(x => x.dataset.fwm))]", i)
            if seen != ([] if how == "area" else [how]):
                self.problem("Firmenwert nach %s: zu sehen sind die Felder von %s" % (how, seen))
            if how == "ebitda":                      # its source, one after the other: the company's calculation names it (or why it is unknown), and back
                src = card.locator(".fw-source"); kept = src.input_value()
                for s in rnd.sample(["", "books", "cashflow"], 2) + [kept]:
                    src.select_option(s)
                    if self.js("i => (collectRules(false).companies.find(c => String(c.area) === document.querySelectorAll('.co-card')[i].dataset.b) || {valuation: {}}).valuation.source || ''", i) != s:
                        self.problem("Firmenwert: Quelle %r nicht übernommen" % s)
            if how != "area":
                add = card.locator(".fw-add:visible").first
                rows = lambda: card.locator(".fw-list > .row").count()
                had = rows(); add.click()
                if rows() != had + 1:
                    self.problem("Firmenwert: der Knopf fügt keine Zeile hinzu")
                card.locator(".fw-list:visible .fw-del").last.click()
                if rows() != had:
                    self.problem("Firmenwert: ✕ entfernt die Zeile nicht")
        if self.js("document.querySelector('#save-rules').disabled") != clean:
            self.problem("Firmenwert wie zuvor: Speichern %s" % ("möglich" if clean else "nicht möglich"))
        if self.until("i => !!document.querySelectorAll('.co-card')[i].querySelector('.fw-open')", 5, i):
            link = card.locator(".fw-open").first
            area = link.get_attribute("data-fw"); link.click(trial=True)
            # (what the drawer is drawn from kept in the same moment: the page reckons the card just changed anew a little later)
            self.js("i => { const a = document.querySelectorAll('.co-card')[i].querySelector('.fw-open'); window.__fw = RPV.values[a.dataset.fw]; a.click(); }", i)
            if not self.until("document.querySelector('#drawer').classList.contains('open') && !!document.querySelector('#drawer [data-ex=\"drawer.value\"]')", 5):
                self.problem("„Herleitung“ öffnet nichts")
            else:
                got = self.js("() => { const d = window.__fw, r = [...document.querySelectorAll('#drawer .fw-end td.num')].map(x => x.textContent); return [d.target == null ? null : F(d.target), r[0] || null, d.unknown.length > 0 === !!document.querySelector('#drawer .banner')]; }", area)
                if got[0] != got[1] or not got[2]:
                    self.problem("Herleitung: %r statt %r" % (got[1], got[0]))
                self.pg.keyboard.press("Escape")
                if not self.until("!document.querySelector('#drawer').classList.contains('open')", 3):
                    self.problem("Herleitung schließt nicht mit Esc")
        if not was:
            card.locator("summary h3").click()
        self.count["Firmenwert"] += 1

    def mirror_fold(self, rnd):
        """Booking rules, the account mirrors: each a rule folded as a loan's -- drawn folded, its head naming its two accounts
        (one of two of a name with its area), a click on the head unfolds it (its fields in sight) and folds it again. A new one
        open, "Neuer Kontenspiegel" in its head, its first account's area (or the account) focused; two accounts chosen at random
        (each: an area, then one of its accounts): its head names them, something to save; folded with a click, its head stays.
        Removed again: as much to save as before."""
        before = self.js("document.querySelector('#save-rules').disabled")
        head = """r => { const a = r.querySelector('.g-a').value, b = r.querySelector('.g-b').value, name = v => { const k = S.KONTEN.find(k => k.uuid === v.split(' | ')[0]); return k ? k.name : ''; };
            return {head: r.querySelector('summary .r-name').textContent, want: gkTitle(a, b), names: [a, b].filter(Boolean).map(name), open: r.open,
                    shown: !!r.querySelector('.g-a').getClientRects().length}; }"""
        rows = self.js("document.querySelectorAll('#mirrors .gk-row').length")
        if self.js("[...document.querySelectorAll('#mirrors .gk-row')].some(r => r.open)"):
            self.problem("Kontenspiegel: beim Öffnen der Seite schon aufgeklappt")
        if rows:
            i = rnd.randrange(rows)
            row = self.pg.locator("#mirrors .gk-row").nth(i)
            got = row.evaluate(head)
            if got["head"] != got["want"] or any(n not in got["head"] for n in got["names"]):
                self.problem("Kontenspiegel: Kopf %r statt %r" % (got["head"], got["want"]))
            row.locator("summary .r-name").click()
            if not (row.evaluate(head)["open"] and row.evaluate(head)["shown"]):
                return self.problem("Kontenspiegel: ein Klick auf den Kopf klappt ihn nicht auf")
            row.locator("summary .r-name").click()
            if row.evaluate(head)["open"]:
                return self.problem("Kontenspiegel: ein zweiter Klick auf den Kopf klappt ihn nicht zu")
            self.count["Kontenspiegel auf-/zugeklappt"] += 1
        self.pg.locator("#add-mirror").click()
        it = self.pg.locator("#mirrors .gk-row").last
        if not self.until("(() => { const r = [...document.querySelectorAll('#mirrors .gk-row')].pop(); return !!r && r.open; })()", 3):
            return self.problem("„Kontenspiegel hinzufügen“: kein offener neuer Spiegel")
        got = it.evaluate(head)
        if got["head"] != self.js("t('neuer_spiegel')"):
            self.problem("neuer Kontenspiegel: Kopf %r" % got["head"])
        if not it.evaluate("r => r.contains(document.activeElement) && document.activeElement.matches('.ap-area, .g-a')"):
            self.problem("neuer Kontenspiegel: nicht das erste Konto im Fokus")
        for side in ("g-a", "g-b"):
            area = it.locator(".acct-pick:has(.%s) .ap-area" % side)
            if area.count():
                area.select_option(rnd.choice(area.evaluate("e => [...e.options].map(o => o.value)")))
            accs = it.locator("select." + side).evaluate("e => [...e.options].map(o => o.value).filter(Boolean)")
            if accs:
                it.locator("select." + side).select_option(rnd.choice(accs))
        got = it.evaluate(head)
        self.note("Kontenspiegel: %s" % got["head"])
        if got["head"] != got["want"] or any(n not in got["head"] for n in got["names"]):
            self.problem("Kontenspiegel, Konten gewählt: Kopf %r statt %r" % (got["head"], got["want"]))
        elif got["names"] and self.until("!document.querySelector('#save-rules').disabled", 3) is not True:
            self.problem("Kontenspiegel, Konten gewählt: nichts zu speichern")
        it.locator("summary .r-name").click()
        if it.evaluate(head)["open"] or it.evaluate(head)["head"] != got["head"]:
            self.problem("Kontenspiegel: zugeklappt nicht zu oder ein anderer Kopf")
        it.locator("summary .r-name").click()
        it.locator(".del").click()
        if not self.until("document.querySelector('#save-rules').disabled === %s" % json.dumps(before), 3):
            self.problem("Kontenspiegel wieder entfernt: %s zu speichern" % ("etwas" if before else "nichts mehr"))
        self.settle()


class _Kontor:
    """A Kontor of its own for a case's world, and the sign-in to it."""

    @classmethod
    def setUpClass(cls):
        TT._playwright()
        cls._today = (core.date, service.date, service.is_running)

    @classmethod
    def tearDownClass(cls):
        core.date, service.date, service.is_running = cls._today

    def world(self, c, d):
        """The case's world in a Kontor of its own: the store, the simulated MoneyMoney, its day."""
        T.MockBridge.instances, T.MockBridge.reads, T.MockBridge.extra_cats = [], [], []
        day = T.TODAY
        cfg = {"dry_run": True, "notifications": False, "schedule": {"interval_minutes": 30, "automatic": False},
               "updates": {"check_mode": "aus"}, "ui": {"lock_minutes": 15, "port": 0}}
        if c.kind in ("test", "demo"):
            T.reset_mock()
            cfg = T.config_for_test(os.path.join(d, "Belege"))
        elif c.kind == "random":
            w = TW.World(c.world_seed)
            raw, rows = w.export()
            T.MockBridge.state = {"accounts": raw, "txs": rows}
            T.MockBridge.extra_cats = categories_of(rows)
            cfg.update(w.settings())
            day = w.today
        else:
            T.MockBridge.state = {"accounts": [], "txs": []}
        cfg.setdefault("ui", {})["language"] = c.lang
        core.date = service.date = _date_class(day)
        service.is_running = lambda: True
        store = new_store(d)
        store.save("config.json", cfg)
        if c.all_new:
            store.save("state.json", dict(T.ALL_NEW))
        app = App(store, d, bridge_factory=T.MockBridge)
        app.price_reader = lambda req: {"ok": False, "error": "network"}         # "Kaufkraft": the price index is never fetched in a test
        app.do_run(False, True)
        if c.hands and app.ledger is not None:
            self.by_hand_open(app, day)
        if c.books:
            self.books_of(app, random.Random("books of %d" % c.seed))
        if c.assistant:
            import test_assistant as TA
            TA.install(app)
        return app, store, day

    def books_of(self, app, rnd):
        """Bookkeeping files of the world's companies, made up: some with figures nobody can read, a list whose signs nobody explains."""
        import accounting_worlds as AW
        for area in list(service.accounting_areas(app))[:3]:
            co = AW.Company(rnd.randrange(10 ** 6))
            for n in range(rnd.randint(0, 3)):
                if rnd.random() < 0.3:
                    rows, name = AW.income_statement(co, n + 1, None)[0], "BWA %d.xlsx" % n
                else:
                    how = rnd.choice([dict(bal="marked", opening="marked"), dict(bal="signed", opening="", turnover=False, sums=False)])
                    rows, name = AW.trial_balance(co, n + 1, rnd, **how)[0], "SuSa mit einem recht langen Dateinamen %d.xlsx" % n
                    at = {i for i, r in enumerate(rows) if r and r[0] and r[0][0] == "a" and rnd.random() < 0.1}
                    rows = [[("t", "1.2?4,56") if i in at and v and v[0] == "c" else v for v in r] for i, r in enumerate(rows)]
                app.books.add(area, name, AW.as_excel(rows))

    def by_hand_open(self, app, day):
        import hand_queue
        off = next(u for u, a in app.ledger.accounts.items() if not a.group and app.ledger.writable(u, app.config))
        for i, (state, why) in enumerate(((hand_queue.THERE, "In MoneyMoney steht an diesem Tag schon eine Buchung über diesen Betrag."), (hand_queue.UNCLEAR, ""),
                                          (hand_queue.REFUSED, "Dieses Konto gibt es in MoneyMoney nicht (mehr)."))):
            key = "offen%015d" % i
            app.hand.add(key, "x", {"account": off, "date": day, "name": "Handwerker mit einem langen Namen %d" % i, "purpose": "Reparatur Dach", "amount": -250.5 * 10 ** i,
                                    "category": "" if i else "Wohnen / Miete"}, "", app.ledger.txs)
            app.hand.mark(key, state, why)

    def sign_in(self, pg, base, c, errors=None):
        pg.goto(base)
        pg.wait_for_selector("#login-pw")
        pg.fill("#login-pw", PASSWORD)
        if pg.is_visible("#login-pw2"):
            pg.fill("#login-pw2", PASSWORD)
        pg.click("#login-btn")
        T.wait_shell(pg)
        if c.kind == "demo":
            self.demo_in(pg, errors)
        TT.settle(pg)

    def demo_in(self, pg, errors=None):
        """The demo: locked, the sign-in switched to it (the small link below), the same password. A request of the real
        Kontor still under way when it locks (the overview's open items, the status) comes back 401 -- its session ended on
        purpose: the browser's "Failed to load resource ... 401" in errors from the lock until the demo's page stands is no
        fault (night of 3.17.98: 11 demo cases on a slow runner). The demo's page standing proves its own session works."""
        n = len(errors) if errors is not None else 0
        pg.evaluate("lockNow()")
        pg.wait_for_selector("#demo-btn", state="visible")
        left = pg.evaluate("WIPE.done ? [UV.key, UV.rows.size, UV.byId.size, UV.list] : null")      # emptied: the transactions' last query (a search) and its rows too
        if left is not None and left != ["", 0, 0, ""]:
            raise AssertionError("left in the page after the lock: the transactions' query %r" % (left,))
        pg.click("#demo-btn"); pg.fill("#login-pw", PASSWORD); pg.click("#login-btn")
        T.wait_shell(pg)
        T.until(pg, "typeof demoOn === 'function' && demoOn() && DEMO_PAGE && !!S.KONTEN.length", 30)
        if errors is not None:
            errors[n:] = [e for e in errors[n:] if LOCKED_401 not in e]


class ClickPathTest(_Kontor, unittest.TestCase):
    """Random click paths: a few fixed ones per push, at night as many as fit (see the module's text)."""

    def run_case(self, browsers, seed):
        c = Case(seed, "webkit" in browsers)
        d = tempfile.mkdtemp(prefix="kontor-clicks-")
        app = srv = None
        walk = None
        try:
            app, store, day = self.world(c, d)
            srv = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(app))
            threading.Thread(target=srv.serve_forever, daemon=True).start()
            base = "http://127.0.0.1:%d/" % srv.server_address[1]
            dev = dict(TT.DEVICES[c.device])
            if c.device == "mac":
                dev["viewport"] = {"width": c.size[0], "height": c.size[1]}
            ctx = browsers[c.engine].new_context(color_scheme=c.theme, timezone_id="Europe/Berlin", reduced_motion="reduce" if c.calm else "no-preference", **dev)
            if c.calm:
                ctx.add_init_script(TT.GLIDES)
            ctx.add_init_script("try { localStorage.setItem('kontor.theme', %s); localStorage.setItem('kontor.lang', %s); } catch (e) {}" % (json.dumps(c.theme), json.dumps(c.lang)))
            # (only while nothing is kept: a "Plan" switched on the walk stays as switched)
            ctx.add_init_script("try { for (const [k, v] of Object.entries(%s)) if (localStorage.getItem(k) === null) localStorage.setItem(k, v); } catch (e) {}" % json.dumps(c.plans))
            if c.shell:
                ctx.add_init_script(SHELL)
            ctx.add_init_script(NOTICES)
            if c.backs:
                ctx.add_init_script(PLACES)
            try:
                if c.kind != "demo":          # the browser's clock on the world's day (the demo lives today)
                    ctx.clock.install(time=datetime.datetime(day.year, day.month, day.day, 10, 0))
                pg = ctx.new_page()
                pg.set_default_timeout(15000)
                walk = self.walk = Walk(self, c, pg, store, app)
                self.sign_in(pg, base, c, walk.errors)
                walk.log.append("0. angemeldet")
                walk.check()
                walk.walk(c.steps)
            finally:
                ctx.close()
        finally:
            if srv:
                srv.shutdown(); srv.server_close()
            if app:
                try:
                    app.assistant_stop()
                except Exception:
                    pass
                app.stop.set()
            shutil.rmtree(d, ignore_errors=True)
        return c, walk

    def test_click_paths(self):
        from playwright.sync_api import sync_playwright
        total, cases, steps = {}, 0, 0
        with sync_playwright() as p:
            browsers = {"chromium": p.chromium.launch()}
            try:
                browsers["webkit"] = p.webkit.launch()
            except Exception:
                if F.browser_wanted("webkit"):
                    raise                  # GitHub's run installs it: there it has to start
                # (Safari's engine not installed here: Chromium only)
            try:
                for seed in F.fuzz_seeds("Klickpfade", "KONTOR_CLICK_SEEDS", 3, FOUND_CLICKS):
                    for name in [x for x, b in browsers.items() if not b.is_connected()]:
                        browsers[name] = getattr(p, name).launch()          # (ended for a way that hung: F.watched)
                    self.walk = None
                    with self.subTest(seed=seed), F.case(seed), F.watched(lambda: self.walk.log[-1][:300] if self.walk and self.walk.log else "Anmeldung"):
                        c, walk = self.run_case(browsers, seed)
                        cases += 1; steps += walk.n
                        for k, v in walk.count.items():
                            total[k] = total.get(k, 0) + v
                        if os.environ.get("KONTOR_CLICK_LOG"):          # the way of a case that passed, too
                            print("\n%s\n  %s" % (c.describe(), "\n  ".join(walk.log)))
                        if walk.problems:
                            self.fail("seed %d – %s, nachzugehen mit KONTOR_FUZZ_SEED=%d python3 -m pytest -q tests/test_clickpaths.py\n  %s\nWeg:\n  %s"
                                      % (seed, c.describe(), seed, "\n  ".join(walk.problems), "\n  ".join(walk.log)))
            finally:
                for b in browsers.values():
                    b.close()
                summary = os.environ.get("GITHUB_STEP_SUMMARY")
                if summary and cases:          # what the walks did: a night that compares nothing would check little
                    with open(summary, "a", encoding="utf-8") as f:
                        f.write("- Klickpfade: %d Fälle, %d Schritte; %s\n" % (cases, steps, ", ".join("%s %d" % kv for kv in total.items())))


class FoundTest(_Kontor, unittest.TestCase):
    """What the click paths found, held fast: on the iPhone (and in a narrow window) Esc closes the menu, so does a tap on the
    page already open (no new page drawn); the menu lies above the assistant as a page (from there it could not be left); the
    demo never asks for the names of securities (it knows no lookup: its page asked anyway and was refused); a figure the same
    throughout has a scale, the overview's figures stay in their cards beside the assistant, the balance's first head fits its
    column on the iPhone."""

    def test_menu_and_demo(self):
        from playwright.sync_api import sync_playwright
        c = Case(0, False)
        c.kind, c.device, c.assistant, c.lang = "test", "iphone", True, "de"
        d = tempfile.mkdtemp(prefix="kontor-found-")
        app, store, day = self.world(c, d)
        srv = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(app))
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        base = "http://127.0.0.1:%d/" % srv.server_address[1]
        side = "document.querySelector('.side').classList.contains('open')"
        slid = side + " && document.querySelector('.side').getBoundingClientRect().left >= 0"
        try:
            with sync_playwright() as p:
                b = p.chromium.launch()
                pg = b.new_context(**TT.DEVICES["iphone"]).new_page()
                errors, asked = [], []
                pg.on("pageerror", lambda e: errors.append(str(e)))
                pg.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
                pg.on("request", lambda r: asked.append(r.url))
                self.sign_in(pg, base, c)
                pg.tap("#menu-btn"); T.until(pg, slid)
                pg.keyboard.press("Escape"); T.until(pg, "!" + side)                          # Esc closes the menu
                # the menu open: the page beside it dimmed and shut -- a tap there only closes the menu (a control under it does nothing),
                # scrolling there moves the menu, never the page
                self.assertEqual(pg.evaluate("[getComputedStyle(document.querySelector('#side-scrim')).pointerEvents, document.documentElement.classList.contains('side-open')]"), ["none", False])
                TT.settle(pg); pg.evaluate("scrollTo(0, 200)"); y0 = pg.evaluate("scrollY"); self.assertGreater(y0, 0)
                pg.tap("#menu-btn"); T.until(pg, slid)
                self.assertEqual(pg.evaluate("scrollY"), y0)                                  # opened: the page keeps its place
                self.assertEqual(pg.evaluate("document.querySelector('#menu-btn').getAttribute('aria-expanded')"), "true")
                bx = pg.evaluate("(() => { const r = document.querySelector('#assist-btn').getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2, document.querySelector('.side').getBoundingClientRect().right]; })()")
                self.assertGreater(bx[0], bx[2])                                               # the assistant's button lies beside the menu ...
                self.assertEqual(pg.evaluate("(p => document.elementFromPoint(p[0], p[1]).id)(%s)" % json.dumps(bx[:2])), "side-scrim")          # ... under the dimmed page
                pg.mouse.move(330, 600); pg.mouse.wheel(0, 400); pg.wait_for_timeout(200)
                self.assertEqual(pg.evaluate("scrollY"), y0)                                  # the page stays where it was
                cdp = pg.context.new_cdp_session(pg)
                for kind, y in (("touchStart", 600), ("touchMove", 560), ("touchMove", 480), ("touchEnd", None)):
                    cdp.send("Input.dispatchTouchEvent", {"type": kind, "touchPoints": [] if y is None else [{"x": 330, "y": y}]})
                pg.wait_for_timeout(200)
                self.assertEqual(pg.evaluate("scrollY"), y0)
                T.until(pg, slid)                                                              # a swipe is no tap: still open
                pg.touchscreen.tap(bx[0], bx[1]); T.until(pg, "!" + side)                     # a tap on the button: only the menu closes
                pg.wait_for_timeout(300)
                self.assertEqual(pg.evaluate("[!!document.querySelector('#assist.open') || document.body.classList.contains('as-page'), scrollY, document.documentElement.classList.contains('side-open'), document.querySelector('#menu-btn').getAttribute('aria-expanded')]"), [False, y0, False, "false"])
                self.assertEqual(pg.evaluate("(p => document.elementFromPoint(p[0], p[1]).closest('#assist-btn') ? 1 : 0)(%s)" % json.dumps(bx[:2])), 1)          # closed: the page takes taps again
                pg.set_viewport_size({"width": 390, "height": 300})                           # the menu taller than the window: it scrolls, the page not
                pg.tap("#menu-btn"); T.until(pg, slid)
                roll = "(() => { const n = document.querySelector('#nav'), s = document.querySelector('.side'); return [n.scrollHeight > n.clientHeight + 1 || s.scrollHeight > s.clientHeight + 1, n.scrollTop + s.scrollTop, scrollY]; })()"
                r0 = pg.evaluate(roll); self.assertTrue(r0[0], r0)
                pg.mouse.move(360, 150); pg.mouse.wheel(0, 120); pg.wait_for_timeout(200)
                r1 = pg.evaluate(roll); self.assertGreater(r1[1], r0[1]); self.assertEqual(r1[2], r0[2])          # the wheel beside it: the menu
                for kind, y in (("touchStart", 200), ("touchMove", 170), ("touchMove", 120), ("touchEnd", None)):
                    cdp.send("Input.dispatchTouchEvent", {"type": kind, "touchPoints": [] if y is None else [{"x": 360, "y": y}]})
                pg.wait_for_timeout(200)
                r2 = pg.evaluate(roll); self.assertGreater(r2[1], r1[1]); self.assertEqual(r2[2], r0[2])          # a swipe beside it: the menu
                pg.keyboard.press("Escape"); T.until(pg, "!" + side)
                pg.set_viewport_size(TT.DEVICES["iphone"]["viewport"]); pg.evaluate("scrollTo(0, 0)")
                pg.tap("#menu-btn"); T.until(pg, slid)
                pg.tap("#nav a[href='%s']" % pg.evaluate("location.hash || '#overview'")); T.until(pg, "!" + side)          # the page already open
                pg.tap("#menu-btn"); T.until(pg, slid); pg.tap("#nav a[href='#assistant']")
                T.until(pg, "document.body.classList.contains('as-page') && !(%s)" % side); TT.settle(pg)
                pg.tap("#menu-btn"); T.until(pg, slid)
                on_top = pg.evaluate("(() => { const r = document.querySelector('#nav a[href=\"#categories\"]').getBoundingClientRect(), e = document.elementFromPoint(r.left + 20, r.top + r.height / 2); return e.closest('.side') ? true : e.outerHTML.slice(0, 120); })()")
                self.assertIs(on_top, True)                                                    # the menu above the assistant
                pg.tap("#nav a[href='#categories']", timeout=5000)                            # above the assistant: reachable
                T.until(pg, "location.hash === '#categories' && !document.body.classList.contains('as-page')")
                self.demo_in(pg, errors)
                pg.evaluate("location.hash = '#accounts/history'"); pg.wait_for_selector("#mmh-names", state="attached"); T.quiet(pg)
                self.assertFalse([u for u in asked if "/api/securities/lookup" in u])
                self.assertEqual(errors, [])
                b.close()
        finally:
            srv.shutdown(); srv.server_close()
            app.assistant_stop(); app.stop.set()
            shutil.rmtree(d, ignore_errors=True)

    def test_narrow_heads_and_flat_figures(self):
        # what the night run by hand of 3.17.71 found: a figure the same throughout and not round (three months of 1.234,56 €) gave
        # no scale -- the overview drew its net worth as NaN; beside the assistant (1280 px) the overview's cards are 200 px and their
        # figures did not wrap; on the iPhone the balance's first head (▸, label, ?, ↑↓, the eye) was wider than its column
        from playwright.sync_api import sync_playwright
        c = Case(0, False)
        c.kind, c.world_seed, c.assistant, c.lang = "random", 825156183, True, "de"          # a world with hidden accounts: the eye shows
        d = tempfile.mkdtemp(prefix="kontor-found-")
        app, store, day = self.world(c, d)
        srv = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(app))
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        base = "http://127.0.0.1:%d/" % srv.server_address[1]
        try:
            with sync_playwright() as p:
                b = p.chromium.launch()
                ctx = b.new_context(**TT.DEVICES["iphone"]); ctx.clock.install(time=datetime.datetime(day.year, day.month, day.day, 10, 0))
                pg = ctx.new_page()
                self.sign_in(pg, base, c)
                for seed in range(300):                                # Auto-Buchungen (more of them on every click path, at night)
                    self.assertEqual(booking_text(pg, random.Random("booking text %d" % seed)), "", seed)
                for lo, hi in ((1234.56, 1234.56), (0.2, 0.2), (-98765.43, -98765.43), (0, 0), (5, 5)):
                    ticks = pg.evaluate("([a, b]) => niceTicks(a, b, 3, 3)", [lo, hi])
                    self.assertTrue(ticks and ticks[0] <= lo and ticks[-1] >= hi, (lo, ticks))
                pg.evaluate("location.hash = '#balance'"); pg.wait_for_selector(".bil-tbl .th-first #alle-zeilen", state="attached"); TT.settle(pg)
                head = pg.evaluate("""(() => { const f = document.querySelector('.bil-tbl .th-first'), g = f.parentElement.querySelector('.col-grip').getBoundingClientRect();
                  const over = [...f.querySelectorAll('button, label')].filter(e => { const r = e.getBoundingClientRect(); return r.width && r.right > g.left && r.left < g.right; });
                  return [f.scrollWidth - f.clientWidth, over.map(e => e.textContent)]; })()""")
                self.assertEqual(head, [0, []])
                # the eye by the keyboard (GitHub's run of 3.18.314: its box was not drawn at all, no key reached it): Tab stops there and
                # shows it, Space shows the hidden rows and takes them away again, the focus stays on it
                self.assertEqual(pg.evaluate(TT.KEYS), [])
                eye = "[document.activeElement.id, S.alleB, getComputedStyle(document.querySelector('.th-hid')).outlineStyle, document.querySelectorAll('.bil-tbl tbody tr').length]"
                pg.evaluate("document.querySelector('.bil-tbl .th-first button').focus()")
                for _ in range(8):
                    pg.keyboard.press("Tab")
                    if pg.evaluate("document.activeElement.id") == "alle-zeilen":
                        break
                off = pg.evaluate(eye); self.assertEqual(off[:3], ["alle-zeilen", False, "solid"])
                pg.keyboard.press("Space"); T.until(pg, "S.alleB && document.querySelector('.th-hid.on')"); TT.settle(pg)
                on = pg.evaluate(eye); self.assertEqual(on[:3], ["alle-zeilen", True, "solid"]); self.assertGreater(on[3], off[3])
                pg.keyboard.press("Space"); T.until(pg, "!S.alleB && !document.querySelector('.th-hid.on')"); TT.settle(pg)
                self.assertEqual(pg.evaluate(eye), off)
                ctx.close()
                ctx = b.new_context(viewport={"width": 1280, "height": 800}); ctx.clock.install(time=datetime.datetime(day.year, day.month, day.day, 10, 0))
                pg = ctx.new_page()
                self.sign_in(pg, base, c)
                pg.click("#assist-btn"); T.until(pg, "AS.open")
                pg.evaluate("location.hash = '#overview'"); pg.wait_for_selector("#ov-fig-months .ov-s", state="attached"); TT.settle(pg)
                wide = pg.evaluate("""[...document.querySelectorAll('.ov-card')].filter(c => { const r = c.getBoundingClientRect();
                  return [...c.querySelectorAll('.ov-fig *')].some(e => e.getBoundingClientRect().right > r.right + 0.5); }).map(c => c.dataset.ov)""")
                self.assertEqual(wide, [])
                b.close()
        finally:
            srv.shutdown(); srv.server_close()
            app.assistant_stop(); app.stop.set()
            shutil.rmtree(d, ignore_errors=True)

    def wait_asked(self, pg, asked, seconds=20):
        end = time.time() + seconds
        while not asked.is_set() and time.time() < end:
            pg.wait_for_timeout(20)
        self.assertTrue(asked.is_set(), "the page never asked")

    def test_demo_after_requests_of_the_locked_session(self):
        # the night of 3.17.98 (11 demo cases, step 0): the way into the demo locks the real Kontor first; what the overview had
        # asked just before (open items, the assistant's status, the offline copy) came back 401 on a slow runner -- the session
        # ended on purpose, no fault. Held here until the lock, those requests always come back 401: demo_in drops just those;
        # the demo's page stands, nothing else is dropped (a script error stays a fault)
        from urllib.parse import urlsplit
        from playwright.sync_api import sync_playwright
        c = Case(0, False)
        c.kind, c.device, c.assistant, c.lang = "demo", "mac", False, "de"
        d = tempfile.mkdtemp(prefix="kontor-found-")
        app, store, day = self.world(c, d)
        locked, asked, refused = threading.Event(), threading.Event(), []
        base_handler = make_handler(app)

        class Held(base_handler):
            def do_GET(self):
                if urlsplit(self.path).path in ("/api/transactions", "/api/assistant/status", "/api/offline/verifier") and not locked.is_set():
                    asked.set()
                    if locked.wait(10) and self._session() is None:
                        refused.append(urlsplit(self.path).path)
                return super().do_GET()

            def do_POST(self):
                r = super().do_POST()
                if urlsplit(self.path).path == "/api/lock":
                    locked.set()
                return r

        srv = ThreadingHTTPServer(("127.0.0.1", 0), Held)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        base = "http://127.0.0.1:%d/" % srv.server_address[1]
        try:
            with sync_playwright() as p:
                b = p.chromium.launch()
                pg = b.new_context(viewport={"width": 1440, "height": 900}).new_page()
                errors = []
                pg.on("pageerror", lambda e: errors.append("Skriptfehler: %s" % e))
                pg.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
                enter = self.demo_in                                          # locked only once one of them is on its way (a night of 3.18.299: on a
                self.demo_in = lambda pg, errors: (self.wait_asked(pg, asked), enter(pg, errors))          # slow runner the page had asked none yet -- no race)
                try:
                    self.sign_in(pg, base, c, errors)
                finally:
                    del self.demo_in
                self.assertTrue(refused)                                      # the race happened ...
                self.assertTrue(pg.evaluate("demoOn() && DEMO_PAGE"))         # ... the demo stands ...
                self.assertEqual(errors, [])                                  # ... and its 401s are no fault
                pg.evaluate("setTimeout(() => { throw new Error('nach der Demo') }, 0)"); T.until(pg, "true")
                pg.wait_for_timeout(200)
                self.assertEqual(errors, ["Skriptfehler: nach der Demo"])      # what comes after still counts
                b.close()
        finally:
            srv.shutdown(); srv.server_close()
            app.stop.set()
            shutil.rmtree(d, ignore_errors=True)


class FoundAtNightTest(_Kontor, unittest.TestCase):
    """What the first whole night of click paths found (3.17.71, fixed 3.17.84; the side window: 3.17.82), held fast on the world that showed it: a page
    opened again stands where it was left -- also when its charts get their height only after the place is set, and when parts
    arrive later (the previews of the booking rules); a card of the overview still leads to its chart. A chart's range buttons
    say which range it shows, also when the range holds no value. A side window closed by a click beside it opens again at
    the next click on its figure, however soon (the click that closes it on its own figure still does not reopen it). A long
    title of the side window stands beside its ✕."""

    def test_the_place_read_stays_while_drawn_anew(self):
        """The page read is drawn anew in the background (a report just rebuilt): the line read stays where it is -- also when parts above it come
        again only after that (the previews of the booking rules: 41 px off, seed 935984628), when one of them came the moment before, and when you
        scroll while the figures are fetched: where you are now, not where you were when it began. Afterwards the page is yours to scroll."""
        from playwright.sync_api import sync_playwright
        c = Case(0, False)
        c.kind, c.assistant, c.lang = "demo", False, "de"
        d = tempfile.mkdtemp(prefix="kontor-found-")
        app, store, day = self.world(c, d)
        srv = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(app))
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        base = "http://127.0.0.1:%d/" % srv.server_address[1]
        came = "[...document.querySelectorAll('.rules-page .pv, .rules-page .r-pv')].filter(x => x.textContent.trim()).length"
        try:
            with sync_playwright() as p:
                for engine in ("chromium", "webkit"):
                    try:
                        b = getattr(p, engine).launch()
                    except Exception:
                        if engine == "chromium" or os.environ.get("CI"):
                            raise
                        continue          # (Safari's engine not installed here: on GitHub it is)
                    errors = []
                    ctx = b.new_context(viewport={"width": 1440, "height": 700}); ctx.clock.install(time=datetime.datetime(day.year, day.month, day.day, 10, 0))
                    pg = ctx.new_page(); pg.on("pageerror", lambda e: errors.append(str(e)))
                    self.sign_in(pg, base, c)
                    y = lambda: round(pg.evaluate("pageY()"))
                    def drawn(h):
                        T.until(pg, "location.hash === %s && !ROUTE_LIVE && asDrawn()" % json.dumps(h)); pg.wait_for_timeout(300)
                    # 1. the booking rules, read near their end: the previews above come again after each drawing
                    pg.evaluate("location.hash = '#accounts/rules'"); drawn("#accounts/rules"); T.until(pg, came + " > 0"); n = pg.evaluate(came)
                    pg.evaluate("document.querySelectorAll('.rules-page details[data-keep]').forEach(x => { x.open = true; })"); pg.wait_for_timeout(300)
                    pg.mouse.move(700, 400); pg.mouse.wheel(0, 20); pg.wait_for_timeout(200)
                    pg.evaluate("pageTo(pageScroller().scrollHeight - pageScroller().clientHeight - 60)"); pg.wait_for_timeout(200); at = y(); self.assertGreater(at, 300, engine)
                    for k in range(3):
                        pg.evaluate("quietRoute()"); drawn("#accounts/rules"); T.until(pg, "%s === %d" % (came, n)); pg.wait_for_timeout(200)
                        self.assertLessEqual(abs(y() - at), 1, (engine, "drawn anew", k))
                    # 2. a part above grown the very moment before the page is drawn anew: that is made up for, not taken as where you read
                    pg.evaluate("() => { const x = document.createElement('div'); x.style.height = '80px'; document.querySelector('#main > div').prepend(x); x.getBoundingClientRect(); pageBy(80); quietRoute(); }")
                    drawn("#accounts/rules"); T.until(pg, "%s === %d" % (came, n)); pg.wait_for_timeout(200); self.assertLessEqual(abs(y() - at), 1, (engine, "grown just before"))
                    # 3. scrolled while the figures are fetched, and afterwards
                    pg.set_viewport_size({"width": 1440, "height": 420}); pg.evaluate("location.hash = '#bookings'"); drawn("#bookings"); pg.mouse.move(700, 400); pg.mouse.wheel(0, 60); pg.wait_for_timeout(300); at = y(); self.assertGreater(at, 0, engine)
                    pg.evaluate("""() => { const f = window.fetch; window.fetch = async (...a) => { await new Promise(r => setTimeout(r, 900)); return f(...a); }; window.__fetch = f; }""")
                    pg.evaluate("() => { quietRoute(); }"); pg.wait_for_timeout(150); pg.mouse.wheel(0, 200); pg.wait_for_timeout(300); to = y(); self.assertGreater(to, at, engine)
                    self.assertTrue(pg.evaluate("!!ROUTE_LIVE"), engine); drawn("#bookings"); self.assertLessEqual(abs(y() - to), 1, (engine, "scrolled meanwhile"))
                    pg.evaluate("window.fetch = window.__fetch")
                    pg.evaluate("quietRoute()"); drawn("#bookings"); pg.mouse.wheel(0, -100); pg.wait_for_timeout(300); self.assertLess(y(), to, (engine, "yours to scroll"))
                    self.assertEqual(errors, [], engine); b.close()
        finally:
            srv.shutdown(); srv.server_close()
            app.stop.set()
            shutil.rmtree(d, ignore_errors=True)

    def test_places_ranges_and_the_side_window(self):
        from playwright.sync_api import sync_playwright
        c = Case(0, False)
        c.kind, c.world_seed, c.assistant, c.lang = "random", 269211242, False, "de"
        d = tempfile.mkdtemp(prefix="kontor-found-")
        app, store, day = self.world(c, d)
        srv = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(app))
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        base = "http://127.0.0.1:%d/" % srv.server_address[1]
        try:
            with sync_playwright() as p:
                b = p.chromium.launch()
                errors = []

                def go(h):
                    pg.evaluate("h => { location.hash = h; }", h)
                    T.until(pg, "location.hash === %s && SCROLL.key === S.tab + '/' + S.sub && !document.querySelector('#main .loading')" % json.dumps(h))
                    TT.settle(pg)
                # 1. the balance sheet on the iPhone, left further down: there again (its charts are drawn after the place is set
                #    and moved it by 29 px; on the Mac this world's charts did not)
                ctx = b.new_context(**TT.DEVICES["iphone"]); ctx.clock.install(time=datetime.datetime(day.year, day.month, day.day, 10, 0))
                pg = ctx.new_page()
                pg.on("pageerror", lambda e: errors.append(str(e)))
                self.sign_in(pg, base, c)
                for y in (300, 500):
                    go("#balance"); pg.evaluate("y => pageTo(y)", y)
                    self.assertEqual(pg.evaluate("pageY()"), y)
                    go("#transactions"); go("#balance")
                    self.assertAlmostEqual(pg.evaluate("pageY()"), y, delta=1)
                ctx.close()
                ctx = b.new_context(viewport={"width": 1440, "height": 900}); ctx.clock.install(time=datetime.datetime(day.year, day.month, day.day, 10, 0))
                pg = ctx.new_page()
                pg.on("pageerror", lambda e: errors.append(str(e)))
                self.sign_in(pg, base, c)
                go("#balance")
                pg.evaluate("pageTo(Math.min(60, pageScroller().scrollHeight - pageScroller().clientHeight))"); y = pg.evaluate("pageY()")
                self.assertGreater(y, 40)
                go("#transactions"); go("#balance")
                self.assertAlmostEqual(pg.evaluate("pageY()"), y, delta=1)
                # ... held there until the user scrolls himself; then it is his
                self.assertTrue(pg.evaluate("!!STAY.off"))
                pg.mouse.move(700, 500); pg.mouse.wheel(0, 120); T.until(pg, "!STAY.off")
                # 2. a month clicked: the three charts show it -- none of their range buttons stays marked, also not the
                #    position's, which has no value in that month (it drew nothing and left its button as it was)
                pg.evaluate("pageTo(0)")
                pg.locator("#main th", has_text="Jul 24").first.click(); TT.settle(pg)
                self.assertEqual(pg.evaluate("LC.pos.d.vals.slice(LC.pos.i0, LC.pos.i1 + 1).filter(v => v != null).length"), 0)          # (the case)
                self.assertEqual(pg.evaluate("['nw', 'sel', 'pos'].map(id => [S.lcRange[id].slice(0, 2).join('..'), document.querySelectorAll('.lc-rb[data-lc=\"' + id + '\"] button.on').length])"),
                                 [["2024-06..2024-07", 0]] * 3)
                self.assertEqual(pg.evaluate("document.querySelector('#lc-pos-span').textContent"), pg.evaluate("document.querySelector('#lc-nw-span').textContent"))
                # 3. the booking rules: their previews arrive after the page is drawn and make it longer -- left at its end, it
                #    stands there again
                #    (a low window: the rules folded, as they are since account mirrors fold too, the page is short)
                pg.set_viewport_size({"width": 1440, "height": 420})
                go("#accounts/rules"); T.quiet(pg)
                pg.evaluate("pageTo(pageScroller().scrollHeight)"); y = pg.evaluate("pageY()")
                self.assertGreater(y, 100)
                go("#overview"); go("#accounts/rules"); T.quiet(pg); TT.settle(pg)
                self.assertAlmostEqual(pg.evaluate("pageY()"), y, delta=1)
                pg.set_viewport_size({"width": 1440, "height": 900})
                # 4. a card of the overview leads to its place (the balance sheet's table), wherever that page was left
                go("#balance"); pg.evaluate("pageTo(60)")
                go("#overview"); pg.evaluate("ovGo('table')")
                T.until(pg, "location.hash === '#balance' && SCROLL.key === 'balance/' && !!document.querySelector('.wrap.bil-tbl')"); pg.wait_for_timeout(400); TT.settle(pg)
                top, at, end = pg.evaluate("[document.querySelector('.wrap.bil-tbl').getBoundingClientRect().top, pageY(), pageScroller().scrollHeight - pageScroller().clientHeight]")
                self.assertTrue(at > 61 and (0 <= top < 200 or at >= end - 1), (top, at, end))          # at the table, or as near as the page goes
                self.assertFalse(pg.evaluate("!!STAY.off"))
                # ... so does the help while words are still searched: their first hit again; without: where it was left
                go("#help"); pg.fill("#help-q", "Tilgung"); T.until(pg, "!!document.querySelector('mark.hm.on')")
                pg.evaluate("pageTo(pageScroller().scrollHeight)")
                go("#overview"); go("#help"); T.until(pg, "!!document.querySelector('mark.hm.on')"); TT.settle(pg)
                self.assertTrue(pg.evaluate("(() => { const r = document.querySelector('mark.hm.on').getBoundingClientRect(); return r.top > 0 && r.bottom < innerHeight; })()"))
                pg.fill("#help-q", ""); T.until(pg, "!document.querySelector('mark.hm')")
                pg.evaluate("pageTo(2400)"); y = pg.evaluate("pageY()")
                self.assertGreater(y, 1000)
                go("#overview"); go("#help"); TT.settle(pg)
                self.assertAlmostEqual(pg.evaluate("pageY()"), y, delta=1)
                # 5. the side window: opened by a figure, closed by a click beside it, opened again by the next click on the figure
                #    at once (within 0.8 s nothing opened); a click on its own figure closes it and does not open it again
                go("#cashflow"); pg.evaluate("pageTo(0)")
                pg.evaluate("""() => { const c = [...document.querySelectorAll('#main table.cf-tbl td.tx')].find(el => el.getClientRects().length && getComputedStyle(el).cursor === 'pointer' && /\\d/.test(el.textContent)
                    && el.getBoundingClientRect().top > 120 && el.getBoundingClientRect().bottom < innerHeight - 20 && el.getBoundingClientRect().right < innerWidth - 440 && document.elementFromPoint(el.getBoundingClientRect().left + 8, el.getBoundingClientRect().top + 8) === el); c.dataset.fig = '1'; }""")
                fig, ready, shut = pg.locator("[data-fig='1']"), DRAWER_READY, "!document.querySelector('#drawer').classList.contains('open')"
                fig.click(); T.until(pg, ready)
                pg.locator("#page-title").click(position={"x": 4, "y": 4}); T.until(pg, shut)
                fig.click(); T.until(pg, ready, 4)
                fig.click(); T.until(pg, shut); pg.wait_for_timeout(400)
                self.assertTrue(pg.evaluate(shut))
                fig.click(); T.until(pg, ready, 4)                                                    # and again by the next click
                pg.locator("#page-title").click(position={"x": 4, "y": 4}); T.until(pg, shut)
                fig.focus() if pg.evaluate("document.querySelector('[data-fig]').tabIndex >= 0") else None
                # 6. its title, long: beside the ✕
                fig.click(); T.until(pg, ready, 4); TT.settle(pg)
                pg.evaluate("document.querySelector('#drawer h2').textContent = 'Einlagen & Entnahmen der Gesellschafter · Beispiel Vermögensverwaltung · Jan 25'")
                over = pg.evaluate("""(() => { const h = document.querySelector('#drawer h2'), x = document.querySelector('#drawer .close').getBoundingClientRect(), r = document.createRange(); r.selectNodeContents(h);
                    return [...r.getClientRects()].filter(q => q.right > x.left && q.left < x.right && q.bottom > x.top && q.top < x.bottom).length; })()""")
                self.assertEqual(over, 0)
                self.assertEqual(errors, [])
                b.close()
        finally:
            srv.shutdown(); srv.server_close()
            app.assistant_stop(); app.stop.set()
            shutil.rmtree(d, ignore_errors=True)

    def test_a_menu_closed_by_a_press_elsewhere_leaves_the_page_where_it_is(self):
        """The search options (and the other pop-up menus with a field) open, the cursor still in their field, the page scrolled on: a tap or a
        click elsewhere closes them, the page stays. Closed with the cursor in it by a finger, Chrome brings the field's place back into view (a
        night of 3.18.483); what was typed stands there when opened again."""
        from playwright.sync_api import sync_playwright
        c = Case(0, False)
        c.kind, c.assistant, c.lang = "demo", True, "de"
        d = tempfile.mkdtemp(prefix="kontor-found-")
        app, store, day = self.world(c, d)
        srv = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(app))
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        base = "http://127.0.0.1:%d/" % srv.server_address[1]
        try:
            with sync_playwright() as p:
                for engine in ("chromium", "webkit"):
                    try:
                        b = getattr(p, engine).launch()
                    except Exception:
                        if engine == "chromium" or os.environ.get("CI"):
                            raise
                        continue          # (Safari's engine not installed here: on GitHub it is)
                    for phone in (True, False):
                        errors = []
                        ctx = b.new_context(**({"viewport": {"width": 390, "height": 844}, "is_mobile": True, "has_touch": True} if phone else {"viewport": {"width": 1440, "height": 700}}))
                        ctx.clock.install(time=datetime.datetime(day.year, day.month, day.day, 10, 0))
                        pg = ctx.new_page(); pg.on("pageerror", lambda e: errors.append(str(e)))
                        self.sign_in(pg, base, c)
                        press = pg.tap if phone else pg.click; pg.set_default_timeout(8000)
                        pg.evaluate("location.hash = '#transactions'"); T.until(pg, "location.hash === '#transactions' && !ROUTE_LIVE && asDrawn()"); pg.wait_for_timeout(300)
                        pg.add_style_tag(content="#main { min-height: 4000px; }")          # (long enough to scroll, whatever the list holds)
                        for menu, field in (("#uf-f-qopt", "#ufq-text"), ("#uf-f-amount", "#uf-min")):
                            for at in ("#assist-btn", ".topbar .tb-title"):
                                with self.subTest(engine=engine, phone=phone, menu=menu, at=at):
                                    pg.evaluate("freePlace(); pageTo(0)"); press(menu + " > summary"); pg.wait_for_timeout(200)
                                    box = pg.locator(menu + " .fpop-p").locator(field).first
                                    (box.tap if phone else box.click)(); pg.keyboard.type("12"); pg.wait_for_timeout(400)          # (Chrome shows the cursor once more after the typing)
                                    self.assertTrue(pg.evaluate("m => document.querySelector(m).contains(document.activeElement)", menu))
                                    pg.evaluate("pageTo(900)"); pg.wait_for_timeout(300); y = pg.evaluate("pageY()"); self.assertGreater(y, 500)
                                    press(at); pg.wait_for_timeout(500)
                                    self.assertEqual((pg.evaluate("m => document.querySelector(m).open", menu), pg.evaluate("Math.round(pageY())")), (False, round(y)))
                                    if at == "#assist-btn":
                                        self.assertTrue(pg.evaluate("AS.open")); pg.evaluate("asShow(false)"); pg.wait_for_timeout(300)
                                    if menu == "#uf-f-qopt":
                                        self.assertTrue(pg.evaluate("document.querySelector('#ufq-text').value").startswith("12"))
                        self.assertEqual(errors, [], engine); ctx.close()
                    b.close()
        finally:
            app.assistant_stop(); srv.shutdown(); srv.server_close(); shutil.rmtree(d, ignore_errors=True)

    def test_a_tap_shows_the_numbers_first_and_a_reference_to_a_row_that_is_gone_says_so(self):
        """Two things a night found (3.17.131). On the iPhone the first tap on a cell of the heat map shows its numbers, the second
        opens its side window -- each time anew, also right after that window was closed: the cell still had the focus then,
        so the first tap showed nothing (the walk took it for a side window that does not open again). And a reference of the
        assistant to a row the page no longer has (the booking rules were changed since): nothing is marked, Kontor says so --
        a row that is there is marked, without that note."""
        from playwright.sync_api import sync_playwright
        c = Case(0, False)
        c.kind, c.world_seed, c.assistant, c.lang = "random", 832507012, False, "de"
        d = tempfile.mkdtemp(prefix="kontor-found-")
        app, store, day = self.world(c, d)
        srv = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(app))
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        base = "http://127.0.0.1:%d/" % srv.server_address[1]
        shut = "!document.querySelector('#drawer').classList.contains('open')"
        try:
            with sync_playwright() as p:
                engines = [p.chromium.launch()]
                try:
                    engines.append(p.webkit.launch())
                except Exception:
                    if F.browser_wanted("webkit"):
                        raise                  # GitHub's run installs it: there it has to start
                    # (Safari's engine not installed here: Chromium only)
                for b in engines:
                    errors = []
                    ctx = b.new_context(**TT.DEVICES["iphone"]); ctx.clock.install(time=datetime.datetime(day.year, day.month, day.day, 10, 0))
                    pg = ctx.new_page()
                    pg.on("pageerror", lambda e: errors.append(str(e)))
                    self.sign_in(pg, base, c)
                    pg.evaluate("location.hash = '#cashflow'")
                    T.until(pg, "!!document.querySelector('#cf-heat .cf-heat-c.open')"); TT.settle(pg)
                    cell = pg.locator("#cf-heat .cf-heat-c.open").first
                    cell.scroll_into_view_if_needed(); TT.settle(pg)
                    for again in (False, True, True):
                        cell.tap(); T.until(pg, ARMED, 4)
                        pg.wait_for_timeout(300)          # (the finger's pointerout and the focus have come by now)
                        self.assertTrue(pg.evaluate(TIP_SHOWN), "%s: the first tap%s shows no numbers" % (b.browser_type.name, " after the side window was closed" if again else ""))
                        self.assertTrue(pg.evaluate(shut))
                        cell.tap(); T.until(pg, DRAWER_READY, 4)
                        self.assertFalse(pg.evaluate(TIP_SHOWN))
                        pg.keyboard.press("Escape"); T.until(pg, shut, 4); TT.settle(pg)
                    self.assertEqual(errors, [])
                    ctx.close()
                # the reference: a row of the bookings that is there, and one that is not (any more)
                ctx = engines[0].new_context(viewport={"width": 1440, "height": 900}); ctx.clock.install(time=datetime.datetime(day.year, day.month, day.day, 10, 0))
                pg = ctx.new_page(); errors = []
                pg.on("pageerror", lambda e: errors.append(str(e)))
                self.sign_in(pg, base, c)
                pg.evaluate("location.hash = '#bookings'")
                T.until(pg, "location.hash === '#bookings' && !document.querySelector('#main .loading') && !!document.querySelector('#main tbody td')"); TT.settle(pg)
                there = pg.evaluate("[...document.querySelectorAll('#main tbody tr td:first-child')].map(td => td.textContent.trim()).find(x => /^\\d\\d\\.\\d\\d\\.\\d{4}$/.test(x))")
                self.assertTrue(there)
                pg.evaluate("location.hash = '#overview'"); T.until(pg, "S.tab === 'overview' && !document.querySelector('#main .loading')")
                pg.evaluate("d => { asRefOpen({label: d, go: {route: '#bookings', mark: {text: d, column: 'Konto'}}}); }", there)
                T.until(pg, MARKED, 6)
                self.assertFalse(pg.evaluate(NOT_FOUND))
                # clicked again on that page (3.17.164, a night): drawn anew, then marked again -- not left without a mark
                pg.evaluate("document.querySelectorAll('.as-mark').forEach(e => e.dataset.old = '1')")
                pg.evaluate("d => { asRefOpen({label: d, go: {route: '#bookings', mark: {text: d, column: 'Konto'}}}); }", there)
                T.until(pg, "!document.querySelector('[data-old]') && (%s)" % MARKED, 6)          # (the page drawn anew: the old mark gone)
                self.assertFalse(pg.evaluate(NOT_FOUND))
                pg.evaluate("location.hash = '#overview'"); T.until(pg, "S.tab === 'overview' && !document.querySelector('#main .loading')")
                pg.evaluate("asRefOpen({label: '31.12.1987', go: {route: '#bookings', mark: {text: '31.12.1987', column: 'Konto'}}})")
                T.until(pg, NOT_FOUND, 6)
                self.assertEqual(pg.evaluate("location.hash"), "#bookings")
                self.assertEqual(pg.evaluate("document.querySelectorAll('.as-mark').length"), 0)
                # opened, and another page clicked before it was drawn (3.17.157, a night): the newer wish counts -- nothing looked for
                # on that page, nothing said (it was: the row looked for on the next page, "no longer found")
                T.until(pg, "!(%s)" % NOT_FOUND, 6)
                pg.evaluate("d => { asRefOpen({label: d, go: {route: '#bookings', mark: {text: d, column: ''}}}); setTimeout(() => { location.hash = '#tax'; }, 60); }", there)
                T.until(pg, "S.tab === 'tax' && SCROLL.key === 'tax/' && !document.querySelector('#main .loading')", 6)
                pg.wait_for_timeout(1500)
                self.assertFalse(pg.evaluate(NOT_FOUND), "a reference left before its page was drawn still said 'no longer found'")
                self.assertEqual(pg.evaluate("document.querySelectorAll('.as-mark').length"), 0)
                self.assertEqual(errors, [])
                ctx.close()
                for b in engines:
                    b.close()
        finally:
            srv.shutdown(); srv.server_close()
            app.assistant_stop(); app.stop.set()
            shutil.rmtree(d, ignore_errors=True)

    def test_a_reference_to_a_row_of_the_list_scrolled_away_marks_it(self):
        """A reference made on a row at the top of Umsätze & Belege, the list scrolled far down meanwhile, another page: back by the
        reference, the list stands where it stood when the reference was made, the row marked in view -- only the rows in view are
        drawn (a night of 3.18.278: kept far down, "marks nothing"). The same from the list itself, and with other filters since:
        from the list's start (the reference keeps where it points, not the filters)."""
        from playwright.sync_api import sync_playwright
        c = Case(0, False)
        c.kind, c.assistant, c.lang = "test", False, "de"
        d = tempfile.mkdtemp(prefix="kontor-found-")
        app, store, day = self.world(c, d)
        srv = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(app))
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        base = "http://127.0.0.1:%d/" % srv.server_address[1]
        frame = "(() => { const t = document.querySelector('#ums-table'); return t && t.closest('.wrap'); })()"
        ready = "location.hash === '#transactions' && !document.querySelector('#main .loading') && !!document.querySelector('#ums-table tbody tr[data-id]') && !document.querySelector('#ums-rows .vs-wait')"
        try:
            with sync_playwright() as p:
                b = p.chromium.launch()
                ctx = b.new_context(viewport={"width": 1280, "height": 800}); ctx.clock.install(time=datetime.datetime(day.year, day.month, day.day, 10, 0))
                pg = ctx.new_page(); errors = []
                pg.on("pageerror", lambda e: errors.append(str(e)))
                self.sign_in(pg, base, c)
                for again in (False, True):
                    pg.evaluate("location.hash = '#transactions'"); T.until(pg, ready); TT.settle(pg)
                    pg.evaluate("f => { f.scrollTop = 0; }", pg.evaluate_handle(frame)); T.until(pg, ready); TT.settle(pg)
                    pg.evaluate("""() => { const tr = document.querySelector('#ums-table tbody tr[data-id]'), cells = [...tr.cells].filter(td => refLabel(td));
                        window.__ref = refCell(cells[cells.length - 1]); }""")
                    self.assertEqual(pg.evaluate("window.__ref.go.route"), "#transactions")
                    hits = pg.evaluate("UMS.hits")
                    self.assertGreater(pg.evaluate("f => f.scrollHeight", pg.evaluate_handle(frame)), 8 * 800, "the list is too short to test this (%d rows)" % hits)
                    pg.evaluate("f => { f.scrollTop = f.scrollHeight; }", pg.evaluate_handle(frame)); TT.settle(pg); T.until(pg, ready); TT.settle(pg)
                    self.assertFalse(pg.evaluate("t => [...document.querySelectorAll('#ums-table tbody tr[data-id]')].some(r => asLabel(r.cells[[...r.cells].findIndex(c => asLabel(c))]) === asNorm(t))", pg.evaluate("window.__ref.go.mark.text"))
                                     and pg.evaluate("UV.first") < 5, "the row is still drawn far down")
                    if not again:
                        pg.evaluate("location.hash = '#overview'"); T.until(pg, "S.tab === 'overview' && !document.querySelector('#main .loading')"); TT.settle(pg)
                    pg.evaluate("document.querySelectorAll('.as-mark').forEach(e => e.classList.remove('as-mark'))")
                    pg.evaluate("asRefOpen(window.__ref)")
                    T.until(pg, "(%s) || (%s)" % (MARKED, NOT_FOUND), 8)
                    self.assertTrue(pg.evaluate(MARKED), "the row of the reference is not marked in view (%s)" % ("on the list" if again else "from another page"))
                    self.assertFalse(pg.evaluate(NOT_FOUND))
                    self.assertLess(pg.evaluate("UV.first"), 40)
                # other filters since: the list from its start -- not where the reference was made in another list
                pg.evaluate("f => { f.scrollTop = f.scrollHeight; }", pg.evaluate_handle(frame)); TT.settle(pg); T.until(pg, ready)
                pg.evaluate("window.__ref.go.ums.key = 'q=zzz'; window.__ref.go.ums.first = 300; window.__ref.go.ums.last = 330; window.__ref.go.ums.y = 99999")
                pg.evaluate("location.hash = '#overview'"); T.until(pg, "S.tab === 'overview' && !document.querySelector('#main .loading')"); TT.settle(pg)
                pg.evaluate("asRefOpen(window.__ref)"); T.until(pg, ready); TT.settle(pg)
                self.assertNotEqual(pg.evaluate("UV.first"), 300)
                self.assertEqual(errors, [])
                ctx.close(); b.close()
        finally:
            srv.shutdown(); srv.server_close()
            app.assistant_stop(); app.stop.set()
            shutil.rmtree(d, ignore_errors=True)

    def test_the_row_shown_in_the_side_window_stays_in_view(self):
        """The last row in view clicked: the side window makes the page narrower, the filters above the list take more lines -- the list
        ends at the window's edge all the same, at once, and the row stands in it (a night of 3.18.453, WebKit: the row was brought into
        view first, then the list grew shorter, the row below its end). ↓ on the last row changes nothing. Every width of a Mac."""
        from playwright.sync_api import sync_playwright
        c = Case(0, False)
        c.kind, c.assistant, c.lang = "test", False, "de"
        d = tempfile.mkdtemp(prefix="kontor-row-")
        app, store, day = self.world(c, d)
        srv = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(app))
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        base = "http://127.0.0.1:%d/" % srv.server_address[1]
        ready = "location.hash === '#transactions' && !document.querySelector('#main .loading') && !!document.querySelector('#ums-table tbody tr[data-id]') && !document.querySelector('#ums-rows .vs-wait')"
        sees = """() => { const w = document.querySelector('#ums-table').closest('.wrap'), b = w.getBoundingClientRect(), r = document.querySelector('.dr-src').closest('tr').getBoundingClientRect(), h = document.querySelector('#ums-table thead').getBoundingClientRect().bottom;
            return [b.bottom <= innerHeight + 1 ? '' : 'the list ends at ' + b.bottom + ' of ' + innerHeight, r.top >= h - 1 && r.bottom <= Math.min(b.bottom, innerHeight) + 1 ? '' : 'the row ' + [r.top, r.bottom] + ' not in ' + [h, b.bottom]].join(''); }"""
        try:
            with sync_playwright() as p:
                engines = [p.chromium.launch()]
                try:
                    engines.append(p.webkit.launch())
                except Exception:
                    if F.browser_wanted("webkit"):
                        raise                  # GitHub's run installs it: there it has to start
                for b in engines:
                    for width, height in ((1180, 800), (1280, 800), (1440, 900), (1512, 860), (1728, 1000)):
                        say = "%s %d" % (b.browser_type.name, width)
                        ctx = b.new_context(viewport={"width": width, "height": height}); ctx.clock.install(time=datetime.datetime(day.year, day.month, day.day, 10, 0))
                        pg = ctx.new_page(); errors = []
                        pg.on("pageerror", lambda e: errors.append(str(e)))
                        # (the row glides into view: read once the list stands still -- on a busy machine half a second was the middle of it)
                        still = lambda: pg.evaluate("async () => { const w = document.querySelector('#ums-table').closest('.wrap'), t0 = performance.now(); let y = null, same = 0;"
                                                    " while (same < 10 && performance.now() - t0 < 5000) { await new Promise(r => requestAnimationFrame(r)); same = w.scrollTop === y ? same + 1 : 0; y = w.scrollTop; } }")
                        self.sign_in(pg, base, c)
                        pg.evaluate("location.hash = '#transactions'"); T.until(pg, ready); TT.settle(pg)
                        pg.evaluate("(w => { w.scrollTop = w.scrollHeight; })(document.querySelector('#ums-table').closest('.wrap'))"); TT.settle(pg); T.until(pg, ready); TT.settle(pg)
                        T.until(pg, "(t => !!t && +t.dataset.i === UMS.hits - 1)([...document.querySelectorAll('#ums-rows tr[data-id]')].pop())", 15); still()          # (its end drawn: on a busy machine a moment after the scrolling)
                        last = pg.locator("#ums-rows tr[data-id]").last
                        self.assertEqual(int(last.get_attribute("data-i")), pg.evaluate("UMS.hits") - 1, say)
                        last.locator("td").nth(1).click(); T.until(pg, DRAWER_READY, 6); pg.wait_for_timeout(500); still()
                        self.assertEqual(pg.evaluate(sees), "", say)
                        pg.keyboard.press("ArrowDown"); pg.wait_for_timeout(100)
                        self.assertEqual(pg.evaluate(sees), "", say + ", ↓")
                        # what stands above the list grows once the row is in view (the filters wrapped late, a busy machine): it stays in it
                        pg.evaluate("() => { document.querySelector('#ums-table').closest('.wrap').insertAdjacentHTML('beforebegin', '<div style=\"height:70px\"></div>'); umsVirt(); }"); still()
                        self.assertEqual(pg.evaluate(sees), "", say + ", the list shorter")
                        self.assertEqual(errors, [], say)
                        ctx.close()
                    b.close()
        finally:
            srv.shutdown(); srv.server_close()
            app.assistant_stop(); app.stop.set()
            shutil.rmtree(d, ignore_errors=True)


class OverviewRoomTest(_Kontor, unittest.TestCase):
    """The overview's charts in their room, their legend below them, in both engines. Nights of 3.18.3 (cases 1000006, 1000044,
    WebKit): the legend of the monthly cash flow under its chart -- WebKit gave the cards their content's height when the charts
    were measured (3.18.9: the cards their row's height outright), and a chart was drawn at least 130 px high, also in a smaller
    room. That room is smaller still in a short window or with a legend on more lines (beside the assistant, a long language):
    3.18.14 lets the row grow by what its tightest chart lacks -- three columns: the grid, every row alike; narrower: the cards of
    that row -- and the page scrolls. Drawn anew (a resize), the same; the room back (the legend short again), the heights too."""

    GREW = """(() => { const g = document.querySelector('.ov-grid'); return innerWidth > 1100
      ? parseFloat(g.style.height) > Math.min(660, Math.max(460, innerHeight - g.getBoundingClientRect().top - pageY() - 24)) + 0.5
      : [...g.children].some(c => c.style.height || c.style.maxHeight); })()"""
    ROWS = "JSON.stringify([document.querySelector('.ov-grid').style.height, ...[...document.querySelectorAll('.ov-grid > .card')].map(c => c.dataset.ov + ':' + c.style.height + c.style.maxHeight)])"

    def test_charts_never_over_their_legend(self):
        from playwright.sync_api import sync_playwright
        c = Case(0, False)
        c.kind, c.lang = "test", "de"
        d = tempfile.mkdtemp(prefix="kontor-found-")
        app, store, day = self.world(c, d)
        srv = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(app))
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        base = "http://127.0.0.1:%d/" % srv.server_address[1]
        # (width, height, what narrows the room): a short window; a narrow one (the legend on three lines); beside the assistant
        # (legend and figure on more lines); a legend made taller in three columns, two and one
        views = ((1280, 520, ""), (1110, 560, ""), (1280, 680, "assistant"), (1280, 800, "legend"), (900, 700, "legend"), (700, 800, "legend"))
        try:
            with sync_playwright() as p:
                engines = [p.chromium.launch()]
                try:
                    engines.append(p.webkit.launch())
                except Exception:
                    if F.browser_wanted("webkit"):
                        raise                  # GitHub's run installs it: there it has to start
                for b in engines:
                    errors = []
                    ctx = b.new_context(viewport={"width": 1440, "height": 900}); ctx.clock.install(time=datetime.datetime(day.year, day.month, day.day, 10, 0))
                    pg = ctx.new_page()
                    pg.on("pageerror", lambda e: errors.append(str(e)))
                    self.sign_in(pg, base, c)
                    pg.evaluate("location.hash = '#overview'"); T.until(pg, "!!document.querySelector('#ov-months svg')"); TT.settle(pg)
                    # room enough (a MacBook's window): one screen, nothing grown
                    self.assertEqual(json.loads(pg.evaluate(self.ROWS))[0], "660px", b.browser_type.name)
                    self.assertEqual(pg.evaluate(TT.OV_ROOM), [], b.browser_type.name)
                    # each month's name within the picture, in whichever words ("Oct ’26" was cut at the edge)
                    for lang in ("en", "de"):
                        for w in (1440, 1360, 1120):
                            pg.set_viewport_size({"width": w, "height": 900}); pg.evaluate("l => { LANG = l; ovDraw(); }", lang); pg.wait_for_timeout(150)
                            self.assertEqual(pg.evaluate(TT.OV_ROOM), [], (b.browser_type.name, lang, w))
                    pg.set_viewport_size({"width": 1440, "height": 900}); pg.wait_for_timeout(250); pg.evaluate("ovDraw()")
                    for w, h, how in views:
                        at = "%s %d×%d %s" % (b.browser_type.name, w, h, how)
                        pg.set_viewport_size({"width": w, "height": h}); pg.wait_for_timeout(250)
                        if how == "assistant":          # the panel slides in: the page narrower, the window as it was -- drawn anew by itself
                            pg.evaluate("document.body.classList.add('as-open')"); pg.wait_for_timeout(600)
                        else:
                            pg.evaluate("document.querySelector('.ov-key').style.paddingTop = %s; ovDraw()" % json.dumps("90px" if how == "legend" else ""))
                        self.assertEqual(pg.evaluate(TT.OV_ROOM), [], at)
                        self.assertTrue(pg.evaluate(self.GREW), at + ": nothing grew -- the case does not narrow the room")
                        rows = pg.evaluate(self.ROWS)
                        self.assertEqual(pg.evaluate("(() => { ovDraw(); return %s; })()" % self.ROWS), rows, at + ": drawn anew")
                        pg.evaluate("document.querySelector('.ov-key').style.paddingTop = ''; document.body.classList.remove('as-open')"); pg.wait_for_timeout(400)
                    # the room back: the grid and the cards as before
                    pg.set_viewport_size({"width": 1440, "height": 900}); pg.wait_for_timeout(250); pg.evaluate("ovDraw()")
                    rows = json.loads(pg.evaluate(self.ROWS))
                    self.assertEqual(rows[0], "660px", b.browser_type.name); self.assertTrue(all(x.endswith(":") for x in rows[1:]), rows)
                    self.assertFalse(pg.evaluate("document.documentElement.scrollHeight > innerHeight + 2"), b.browser_type.name)
                    self.assertEqual(errors, [])
                    ctx.close()
                for b in engines:
                    b.close()
        finally:
            srv.shutdown(); srv.server_close()
            app.assistant_stop(); app.stop.set()
            shutil.rmtree(d, ignore_errors=True)


class KeyboardTest(_Kontor, unittest.TestCase):
    """What a click on a table opens, the keyboard opens (3.17.140; the user, 2026-11-28: operated as Apple's guidelines and the
    usual standards say): a table is one stop for Tab, the arrow keys move between its cells that take a click, Home and End to
    the ends of the row, Enter and Space act as the click -- the side window opens, Esc closes it and the cell has the focus
    again; the cell the keyboard stands on shows a ring. In Chromium and in Safari's engine. (That every page's clickable
    parts are reached at all: test_tour, KEYS.)"""

    def test_cells_by_keyboard(self):
        from playwright.sync_api import sync_playwright
        c = Case(0, False)
        c.kind, c.world_seed, c.assistant, c.lang = "random", 832507012, False, "de"
        d = tempfile.mkdtemp(prefix="kontor-keys-")
        app, store, day = self.world(c, d)
        srv = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(app))
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        base = "http://127.0.0.1:%d/" % srv.server_address[1]
        shut = "!document.querySelector('#drawer').classList.contains('open')"
        at = "(() => { const a = document.activeElement; return a && a.hasAttribute('data-kc') ? [a.closest('table').rows.length ? [...a.closest('table').rows].indexOf(a.parentElement) : -1, a.cellIndex] : null; })()"
        try:
            with sync_playwright() as p:
                engines = [p.chromium.launch()]
                try:
                    engines.append(p.webkit.launch())
                except Exception:
                    if F.browser_wanted("webkit"):
                        raise                  # GitHub's run installs it: there it has to start
                    # (Safari's engine not installed here: Chromium only)
                for b in engines:
                    name, errors = b.browser_type.name, []
                    ctx = b.new_context(viewport={"width": 1440, "height": 900}); ctx.clock.install(time=datetime.datetime(day.year, day.month, day.day, 10, 0))
                    pg = ctx.new_page()
                    pg.on("pageerror", lambda e: errors.append(str(e)))
                    self.sign_in(pg, base, c)
                    pg.evaluate("location.hash = '#cashflow'")
                    T.until(pg, "!!document.querySelector('#main table.cf-tbl td.tx[data-kc]')"); TT.settle(pg)
                    # one stop for Tab in every table that has such cells
                    self.assertEqual(pg.evaluate("[...document.querySelectorAll('#main table')].map(t => t.querySelectorAll('[data-kc]').length ? t.querySelectorAll('[data-kc][tabindex=\"0\"]').length : 1).filter(n => n !== 1)"), [], name)
                    # a cell with a figure, with neighbours right and below: the keyboard put on it
                    pg.evaluate("""() => { const vis = el => el.getClientRects().length > 0;
                        const c = [...document.querySelectorAll('#main table.cf-tbl:not(.cf-names) td.tx[data-kc]')].find(el => vis(el) && /\\d/.test(el.textContent) && el.nextElementSibling && el.nextElementSibling.hasAttribute('data-kc')
                            && [...el.closest('table').rows].slice([...el.closest('table').rows].indexOf(el.parentElement) + 1).some(r => [...r.querySelectorAll('[data-kc]')].some(vis)));
                        c.dataset.fig = '1'; c.focus(); }""")
                    start = pg.evaluate(at)
                    self.assertTrue(start, name)
                    self.assertEqual(pg.evaluate("[document.querySelector('[data-fig]').tabIndex, document.querySelector('[data-fig]').closest('table').querySelectorAll('[data-kc][tabindex=\"0\"]').length]"), [0, 1], name)
                    pg.keyboard.press("ArrowRight")
                    right = pg.evaluate(at)
                    self.assertEqual((right[0], right[1] > start[1]), (start[0], True), "%s: → %s %s" % (name, start, right))
                    self.assertEqual(pg.evaluate("getComputedStyle(document.activeElement).outlineStyle"), "solid", "%s: no ring on the cell" % name)
                    pg.keyboard.press("ArrowLeft")
                    self.assertEqual(pg.evaluate(at), start, name)
                    pg.keyboard.press("ArrowDown")
                    down = pg.evaluate(at)
                    self.assertGreater(down[0], start[0], "%s: ↓ %s %s" % (name, start, down))
                    pg.keyboard.press("ArrowUp")
                    self.assertEqual(pg.evaluate(at)[0], start[0], name)
                    pg.keyboard.press("End"); end = pg.evaluate(at)
                    pg.keyboard.press("Home"); home = pg.evaluate(at)
                    self.assertTrue(home[0] == end[0] == start[0] and home[1] <= start[1] <= end[1] and home[1] < end[1], "%s: Home/End %s %s %s" % (name, home, start, end))
                    self.assertEqual(pg.evaluate("document.activeElement.closest('table').querySelectorAll('[data-kc][tabindex=\"0\"]').length"), 1, name)
                    # Enter acts as the click: the side window; Esc closes it, the cell has the focus again; Space the same
                    pg.evaluate("document.querySelector('[data-fig]').focus()")
                    for key in ("Enter", "Space"):
                        pg.keyboard.press(key); T.until(pg, DRAWER_READY, 6)
                        pg.keyboard.press("Escape"); T.until(pg, shut, 4); TT.settle(pg)
                        self.assertTrue(pg.evaluate("document.activeElement === document.querySelector('[data-fig]')"), "%s: after Esc the focus is not on the cell again (%s)" % (name, key))
                    # the list of transactions: a row opens by the keyboard as well
                    pg.evaluate("location.hash = '#transactions'")
                    T.until(pg, "location.hash === '#transactions' && !!document.querySelector('#ums-rows td[data-kc]')"); TT.settle(pg)          # (its own rows: the page before has such cells, too)
                    pg.evaluate("document.querySelector('#ums-rows td[data-kc]').focus()")
                    pg.keyboard.press("Enter"); T.until(pg, "document.querySelector('#drawer').classList.contains('open')", 6)
                    pg.keyboard.press("Escape"); T.until(pg, shut, 4)
                    self.assertEqual(errors, [], name)
                    ctx.close()
                for b in engines:
                    b.close()
        finally:
            srv.shutdown(); srv.server_close()
            app.assistant_stop(); app.stop.set()
            shutil.rmtree(d, ignore_errors=True)

    def test_the_eye_of_hidden_rows(self):
        """The balance's eye (hidden accounts shown or not) is a stop for Tab, shows its focus, and Space switches it; without any
        account the chart's title explains nothing -- no stop where nothing is (found on GitHub with the data worlds, 3.18.314)."""
        from playwright.sync_api import sync_playwright
        for kind in ("random", "empty"):
            c = Case(0, False)
            c.kind, c.world_seed, c.assistant, c.lang = kind, 825156183, False, "de"          # (a world with hidden accounts, as below)
            d = tempfile.mkdtemp(prefix="kontor-eye-")
            app, store, day = self.world(c, d)
            srv = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(app))
            threading.Thread(target=srv.serve_forever, daemon=True).start()
            base = "http://127.0.0.1:%d/" % srv.server_address[1]
            try:
                with sync_playwright() as p:
                    b = p.chromium.launch()
                    for dev in (dict(viewport={"width": 1360, "height": 850}), TT.DEVICES["iphone"]):
                        ctx = b.new_context(**dev); ctx.clock.install(time=datetime.datetime(day.year, day.month, day.day, 10, 0))
                        pg = ctx.new_page()
                        self.sign_in(pg, base, c)
                        pg.evaluate("location.hash = '#balance'"); pg.wait_for_selector("#main .card, #main table", state="attached"); TT.settle(pg)
                        self.assertEqual(pg.evaluate(TT.KEYS), [], kind)
                        self.assertEqual(TT.standards(pg, colours_only=True), [], kind)
                        self.assertEqual(pg.evaluate("[...document.querySelectorAll('#lc-sel-title, .bch-title')].filter(e => (e.tabIndex >= 0) !== !!e.dataset.tip).length"), 0, kind)
                        if kind == "random":
                            pg.wait_for_selector(".th-hid #alle-zeilen", state="attached")
                            on = "document.querySelector('#alle-zeilen').checked"
                            for want in (True, False):
                                pg.focus("#alle-zeilen"); pg.keyboard.press("Space"); T.until(pg, "%s === %s" % (on, json.dumps(want))); TT.settle(pg)
                            pg.click(".th-hid"); T.until(pg, on)                                    # (a click on it as before)
                        ctx.close()
                    b.close()
            finally:
                srv.shutdown(); srv.server_close()
                app.assistant_stop(); app.stop.set()
                shutil.rmtree(d, ignore_errors=True)

    def test_a_setting_is_found_with_dozens_of_areas(self):
        """The quick search leads to "Firma", a field of every area's letterhead, folded away in each of the 35: the part it belongs to is
        marked, soon (before 3.18.478 each look at the page took two seconds, twelve of them, the page stood still meanwhile). A name on
        the page reads as it did: all of its text but what only stands beside it."""
        from playwright.sync_api import sync_playwright
        c = Case(0, False)
        c.kind, c.world_seed, c.assistant, c.lang = "random", 99365664, False, "de"
        d = tempfile.mkdtemp(prefix="kontor-areas-")
        app, store, day = self.world(c, d)
        srv = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(app))
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        base = "http://127.0.0.1:%d/" % srv.server_address[1]
        try:
            with sync_playwright() as p:
                b = p.chromium.launch()
                ctx = b.new_context(viewport={"width": 1440, "height": 900}); ctx.clock.install(time=datetime.datetime(day.year, day.month, day.day, 10, 0))
                pg = ctx.new_page(); errors = []
                pg.on("pageerror", lambda e: errors.append(str(e)))
                self.sign_in(pg, base, c)
                pg.evaluate("location.hash = '#accounts/areas'"); T.until(pg, "location.hash === '#accounts/areas' && document.querySelectorAll('#main label').length > 300"); TT.settle(pg)
                wrong, n, copied = pg.evaluate("""() => { const all = [...document.querySelectorAll('#main :is(label, h2, h3, h4, legend, summary, th, b, td, button)')];
                    const old = el => { const c = el.cloneNode(true); c.querySelectorAll('.hq, .cnt, .cf-abbr, .tag, .pill, .caret, .disc, svg, small, select, input, textarea, .d-s').forEach(x => x.remove()); return asNorm(c.textContent); };
                    window.__copied = 0; const o = Node.prototype.cloneNode; Node.prototype.cloneNode = function (...a) { window.__copied++; return o.apply(this, a); };
                    seekPlace('lh_name', 'briefkopf_0', false); Node.prototype.cloneNode = o;
                    return [all.filter(el => old(el) !== asLabel(el)).length, all.length, window.__copied]; }""")
                self.assertGreater(n, 300); self.assertEqual((wrong, copied), (0, 0))
                pg.evaluate("location.hash = '#cashflow'"); T.until(pg, "S.tab === 'cashflow' && !!document.querySelector('#main .cf-pair')"); TT.settle(pg)
                pg.evaluate("() => { seekGo(seekItems().find(x => x.id === 's:accounts/areas:lh_name')); return 0; }")
                T.until(pg, "location.hash === '#accounts/areas' && [...document.querySelectorAll('.seek-hit')].some(e => { const r = e.getBoundingClientRect(); return r.height > 0 && r.bottom > 0 && r.top < innerHeight; })", 20)
                self.assertEqual(errors, [])
                b.close()
        finally:
            srv.shutdown(); srv.server_close()
            app.assistant_stop(); app.stop.set()
            shutil.rmtree(d, ignore_errors=True)

    def test_focus_stays_in_sight(self):
        """Tab never leads to where nobody looks (what the first walks with Tab found): a long table's stop is no empty cell beneath
        its names, a cell the arrow keys reach comes out from under the names and the heading, a control beneath the page's title
        bar as well; the closed side window and, on the iPhone, the closed menu hold no stop; an open filter still shows that it has
        the focus, and so does a slice of the pie that is chosen. Closed with its ✕, the side window gives the focus back."""
        from playwright.sync_api import sync_playwright
        c = Case(0, False)
        c.kind, c.world_seed, c.assistant, c.lang = "random", 832507012, False, "de"
        d = tempfile.mkdtemp(prefix="kontor-sight-")
        app, store, day = self.world(c, d)
        srv = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(app))
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        base = "http://127.0.0.1:%d/" % srv.server_address[1]
        shut = "!document.querySelector('#drawer').classList.contains('open')"
        clear = """(async () => { await new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r))); const c = document.activeElement, r = c.getBoundingClientRect();
            return [[r.left + 2, r.top + r.height / 2], [r.left + r.width / 2, r.top + 2], [r.left + r.width / 2, r.bottom - 2]].map(p => { const e = document.elementFromPoint(...p); return !!e && (c.contains(e) || e.contains(c)); }); })()"""
        try:
            with sync_playwright() as p:
                engines = [p.chromium.launch()]
                try:
                    engines.append(p.webkit.launch())
                except Exception:
                    if F.browser_wanted("webkit"):
                        raise                  # GitHub's run installs it: there it has to start
                for b in engines:
                    name, errors = b.browser_type.name, []

                    def go(h, ready):
                        pg.evaluate("h => { location.hash = h; }", h)
                        T.until(pg, "location.hash === %s && !!(%s)" % (json.dumps(h), ready)); TT.settle(pg)
                    ctx = b.new_context(viewport={"width": 920, "height": 620}); ctx.clock.install(time=datetime.datetime(day.year, day.month, day.day, 10, 0))
                    pg = ctx.new_page()
                    pg.on("pageerror", lambda e: errors.append(str(e)))
                    self.sign_in(pg, base, c)
                    go("#cashflow", "document.querySelector('#main .cf-pair td.tx[data-kc]')")
                    self.assertEqual(pg.evaluate("document.querySelectorAll('.cf-ph[data-kc]').length"), 0, name)
                    # ← far to the left in a row: every cell on the way stands beside the names, not under them
                    # (the columns wider than the window in any font: GitHub's is narrower, there the table fitted and nothing scrolled)
                    pg.add_style_tag(content=".cf-pair table:not(.cf-names) :is(th, td) { min-width: 130px; }"); TT.settle(pg)
                    pg.keyboard.press("Tab")
                    try:
                        T.until(pg, "(w => { w.scrollLeft = w.scrollWidth; return w.scrollLeft > 0; })(document.querySelector('#main .cf-pair').closest('.wrap'))")          # (drawn anew just then on a slow machine: at its left edge again)
                    except AssertionError as e:          # (what stands there instead: how wide, which columns, on which day)
                        raise AssertionError("%s: %s -- %s" % (name, pg.evaluate("""() => { const w = document.querySelector('#main .cf-pair').closest('.wrap'), t = w.querySelector('table:not(.cf-names)');
                            return [w.clientWidth, w.scrollWidth, t.offsetWidth, w.querySelector('.cf-names').offsetWidth, innerWidth, document.body.className, [...t.rows[0].cells].map(x => x.innerText).join('|'), S.DATA && S.DATA.date, String(new Date())]; }"""), e)) from None
                    pg.evaluate("""() => { const w = document.querySelector('#main .cf-pair').closest('.wrap'); w.scrollLeft = w.scrollWidth;
                        const rows = [...w.querySelectorAll('table:not(.cf-names) tr')].map(r => [...r.querySelectorAll('[data-kc]')].filter(x => x.getClientRects().length)).sort((x, y) => y.length - x.length); window.__row = rows[0].length; rows[0][rows[0].length - 1].focus({focusVisible: true}); }""")
                    row, left = pg.evaluate("[window.__row, document.querySelector('#main .cf-pair').closest('.wrap').scrollLeft]")
                    self.assertGreater(row, 3, name); self.assertGreater(left, 0, name)          # (it scrolls: else the names cover nothing)
                    for i in range(row - 1):
                        pg.keyboard.press("ArrowLeft")
                        self.assertEqual(pg.evaluate(clear), [True] * 3, "%s: ← %d" % (name, i))
                    self.assertLess(pg.evaluate("document.querySelector('#main .cf-pair').closest('.wrap').scrollLeft"), left, name)
                    # the button that folds a group, among the names that stay at the left, beneath the table's heading: it comes out
                    # downwards, the table scrolled sideways or not (a night of 3.18.477: the heading's first cell was taken for the names,
                    # and the table moved sideways, which moves no name)
                    n = pg.evaluate("document.querySelectorAll('#main .cf-names button.disc').length"); self.assertGreater(n, 2, name)
                    hid = 0
                    for far in (0, 10 ** 6):
                        for i in range(n):
                            covered = pg.evaluate("""async ([i, far]) => { const w = document.querySelector('#main .cf-pair').closest('.wrap'), e = document.querySelectorAll('#main .cf-names button.disc')[i];
                                document.activeElement.blur(); w.style.maxHeight = '190px'; w.scrollIntoView({block: 'center', behavior: 'instant'}); w.scrollLeft = far; w.scrollTop += e.getBoundingClientRect().top - w.getBoundingClientRect().top - 8; await new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)));
                                const r = e.getBoundingClientRect(), o = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2); e.focus({preventScroll: true, focusVisible: true}); return !!o && !!o.closest('thead'); }""", [i, far])
                            hid += covered
                            self.assertEqual(pg.evaluate(clear), [True] * 3, "%s: group %d, scrolled %d" % (name, i, far))
                    self.assertGreater(hid, 0, name)          # (the heading did lie over one of them)
                    pg.evaluate("(w => { w.style.maxHeight = ''; w.scrollTop = w.scrollLeft = 0; })(document.querySelector('#main .cf-pair').closest('.wrap'))"); TT.settle(pg)
                    # up the page: beneath the title bar no control has the focus
                    pg.evaluate("scrollTo(0, document.documentElement.scrollHeight)"); TT.settle(pg)
                    for i in range(12):
                        pg.keyboard.press("Shift+Tab")
                        got = pg.evaluate(FOCUS_AT)
                        self.assertIsNone(got, "%s: ⇧Tab %d" % (name, i))
                    # a control moved beneath the title bar and focused: it comes out from under it
                    pg.evaluate("""() => { const e = [...document.querySelectorAll('#main button, #main summary')].find(e => { const r = e.getBoundingClientRect(); return r.width && r.top + scrollY > 400 && r.top + scrollY < document.documentElement.scrollHeight - innerHeight; });
                        scrollTo(0, e.getBoundingClientRect().top + scrollY - 20); e.focus({preventScroll: true, focusVisible: true}); }""")
                    self.assertEqual(pg.evaluate(clear), [True] * 3, "%s: under the title bar" % name)
                    # a month's field beneath the title bar, reached with ⇧Tab: the focus is on its calendar's sign, which no browser
                    # calls :focus-visible of the field -- it stayed there (a night of 3.18.453); a day's and a time's alike
                    for kind in ("month", "date", "time", "text"):
                        pg.evaluate("""kind => { const e = [...document.querySelectorAll('#main button, #main summary')].find(e => { const r = e.getBoundingClientRect(); return r.width && r.top + scrollY > 400 && r.top + scrollY < document.documentElement.scrollHeight - innerHeight; });
                            const d = document.createElement('div'); d.id = 'probe-box'; d.style.cssText = 'height:90px;min-width:100%'; d.innerHTML = `<input type="${kind}" id="probe">`; const h = e.closest('#main > *'); h.before(d);
                            const b = document.createElement('button'); b.id = 'probe-next'; b.textContent = 'x'; h.before(b);
                            scrollTo(0, b.getBoundingClientRect().top + scrollY - document.querySelector('.topbar').getBoundingClientRect().height - 8); b.focus({preventScroll: true}); }""", kind)
                        TT.settle(pg)
                        self.assertLess(pg.evaluate("document.querySelector('#probe').getBoundingClientRect().bottom - document.querySelector('.topbar').getBoundingClientRect().bottom"), 0, "%s: %s: not beneath the title bar" % (name, kind))
                        pg.keyboard.press("Shift+Tab")
                        self.assertEqual(pg.evaluate("document.activeElement.id"), "probe", "%s: %s" % (name, kind)); self.assertIsNone(pg.evaluate(FOCUS_AT), "%s: %s" % (name, kind))
                        pg.evaluate("document.querySelector('#probe-box').remove(); document.querySelector('#probe-next').remove()")
                    # a slice of the pie, chosen: the focus on it shows (its stroke is there either way)
                    pg.evaluate("document.querySelector('.cf-pie-sl').dispatchEvent(new MouseEvent('click', {bubbles: true}))"); TT.settle(pg)
                    pg.keyboard.press("Tab")
                    self.assertEqual([x for x in pg.evaluate(TT.FOCUS, [None, False]) if "cf-pie" in x], [], name)
                    self.assertTrue(pg.evaluate("!!document.querySelector('.cf-pie-sl.on')"), name)
                    # the side window: opened by Enter, closed by its ✕ -- the focus is on the cell again, and no Tab leads into it
                    pg.evaluate("document.querySelector('#main .cf-pair td.tx[data-kc][tabindex=\"0\"], #main table td.tx[data-kc]').focus({focusVisible: true})"); pg.evaluate("document.activeElement.dataset.fig = '1'")
                    pg.keyboard.press("Enter"); T.until(pg, DRAWER_READY, 6)
                    pg.evaluate("document.querySelector('#drawer .close').focus()"); pg.keyboard.press("Enter"); T.until(pg, shut, 4); TT.settle(pg)
                    self.assertTrue(pg.evaluate("document.activeElement === document.querySelector('[data-fig]')"), "%s: after ✕ the focus is not on the cell again" % name)
                    self.assertEqual(pg.evaluate(TT.KEYS), [], name)
                    self.assertEqual(pg.evaluate("getComputedStyle(document.querySelector('#drawer')).visibility"), "hidden", name)
                    # a field half out of its table's box, over the sidebar's place: the table goes sideways, the page stays where it is
                    go("#accounts", "document.querySelector('#main .acct-table .k-rolle')")
                    was = pg.evaluate("""async () => { const e = [...document.querySelectorAll('#main .acct-table select')].filter(x => x.getClientRects().length && (w => x.getBoundingClientRect().left - w.getBoundingClientRect().left + w.scrollLeft + x.offsetWidth * .85 < w.scrollWidth - w.clientWidth)(x.closest('.wrap'))).pop(), w = e.closest('.wrap'), m = pageScroller();
                        e.scrollIntoView({block: 'center'}); w.scrollLeft = 0; w.scrollLeft = e.getBoundingClientRect().left - w.getBoundingClientRect().left + e.offsetWidth * .85;
                        await new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r))); const out = w.getBoundingClientRect().left - e.getBoundingClientRect().left, y = m.scrollTop;
                        e.focus({preventScroll: true, focusVisible: true}); await new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r))); return [out / e.offsetWidth, Math.abs(m.scrollTop - y)]; }""")
                    self.assertGreater(was[0], 0.5, "%s: the field did not stand half out of the table" % name)
                    self.assertLess(was[1], 2, "%s: the page moved instead of the table" % name); self.assertIsNone(pg.evaluate(FOCUS_AT), name)
                    # a filter, open: the focus on its button shows
                    go("#transactions", "document.querySelector('#main tbody td')")
                    self.assertGreater(pg.evaluate("(() => { const l = [...document.querySelectorAll('#main details.fpop')].filter(x => x.getClientRects().length); l.forEach(x => { x.open = true; }); return l.length; })()"), 0, name)
                    pg.keyboard.press("Tab")
                    self.assertEqual([x for x in pg.evaluate(TT.FOCUS, [None, False]) if x.startswith("summary")], [], name)
                    ctx.close()
                    # the iPhone: the menu closed holds no stop, open it does; Esc closes it
                    ctx = b.new_context(**TT.DEVICES["iphone"]); ctx.clock.install(time=datetime.datetime(day.year, day.month, day.day, 10, 0))
                    pg = ctx.new_page(); pg.on("pageerror", lambda e: errors.append(str(e)))
                    self.sign_in(pg, base, c)
                    go("#cashflow", "document.querySelector('#main table')")
                    self.assertEqual(pg.evaluate(TT.KEYS), [], name + " iPhone")
                    pg.click("#menu-btn"); T.until(pg, "getComputedStyle(document.querySelector('.side')).visibility === 'visible' && document.querySelector('.side').getBoundingClientRect().left > -1", 4)
                    pg.keyboard.press("Escape"); T.until(pg, "getComputedStyle(document.querySelector('.side')).visibility === 'hidden'", 4)
                    self.assertEqual(errors, [], name)
                    ctx.close()
                for b in engines:
                    b.close()
        finally:
            srv.shutdown(); srv.server_close()
            app.assistant_stop(); app.stop.set()
            shutil.rmtree(d, ignore_errors=True)


class LeaseOrderTest(_Kontor, unittest.TestCase):
    """A lease edited in any order, its saves slow and the requests' ways of any length: fields typed, the editor closed and opened,
    the rent change Kontor proposes entered ("Eintragen") in between. In the end Kontor has what was typed last in every field and
    the new rent stage, once, with the index month it rests on. (Entered while an earlier save still waited its turn, the stage was
    gone again -- that save brought the lease back as it was before; closed and opened at once, the editor began with the old values
    and the next field saved them.) At night as many fixed orders as the click paths, up to 60, and 20 new ones."""

    def seeds(self):
        if os.environ.get("KONTOR_FUZZ_SEED"):
            return [int(x) for x in os.environ["KONTOR_FUZZ_SEED"].replace(",", " ").split()]
        n = int(os.environ.get("KONTOR_CLICK_SEEDS") or 4)
        return list(range(min(n, 60))) + [312392587] + [random.SystemRandom().randrange(10 ** 6, 10 ** 9) for _ in range(20 if n > 10 else 0)]

    def test_what_was_typed_and_entered_stays(self):
        from playwright.sync_api import sync_playwright
        import leases
        d = tempfile.mkdtemp(prefix="kontor-lease-")
        cfg = T.config_for_test(os.path.join(d, "Belege"))
        first = leases.normalized({"id": "w1", "tenant": "Erika Beispiel", "start": "2021-01", "units": [{"name": "Wohnung 1", "kind": "housing"}], "vat": "exempt",
                                   "rents": [{"from": "2021-01", "net": 800, "utilities": 150, "reason": "start"}],
                                   "adjust": {"kind": "index", "index": {"base_month": "2021-01", "threshold_percent": 5, "effective": "notice_second"}}})
        cfg["real_estate"] = [{"id": "o1", "name": "Parkweg", "area": F.uid("ga"), "leases": [first]}]
        store = new_store(d); store.save("config.json", cfg); store.save("state.json", dict(T.ALL_NEW))
        T.reset_mock(); T.patch_today()
        app = App(store, d, bridge_factory=T.MockBridge); app.do_run(False, True)
        srv = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(app)); threading.Thread(target=srv.serve_forever, daemon=True).start()
        base = "http://127.0.0.1:%d/" % srv.server_address[1]
        kept = lambda: app.config["real_estate"][0]["leases"][0]
        try:
            with sync_playwright() as p:
                b = p.chromium.launch()
                try:
                    pg = b.new_page(viewport={"width": 1400, "height": 900}); errors = []
                    pg.on("pageerror", lambda e: errors.append(str(e)))
                    pg.goto(base); pg.fill("#login-pw", PASSWORD); pg.fill("#login-pw2", PASSWORD); pg.click("#login-btn"); T.wait_shell(pg)
                    # each request to the properties on a way of its own length, as over a slow line (the next of __ways)
                    pg.evaluate("window.__ways = []; window.__out = 0; const real = api; window.api = async (u, b) => { if (u !== '/api/properties' || !b) return real(u, b);"
                                " window.__out++; try { await new Promise(r => setTimeout(r, window.__ways.shift() || 0)); return await real(u, b); } finally { window.__out--; } }; 0")
                    for seed in self.seeds():
                        with self.subTest(seed=seed), F.case(seed):
                            self.one(random.Random(seed), pg, first, kept)
                            self.assertEqual(errors, [])
                finally:
                    b.close()
        finally:
            srv.shutdown(); srv.server_close(); app.stop.set(); shutil.rmtree(d, ignore_errors=True)

    def one(self, rnd, pg, first, kept):
        pg.evaluate("async l => { window.__ways = []; await LZ.saving; await api('/api/properties', {action: 'lease_save', id: 'o1', lease: l, wait: true}); await loadAll();"
                    " LZ.open = LZ.edit = null; LZ.err = ''; location.hash = '#properties/o1?tab=leases'; await route(); }", json.loads(json.dumps(first)))
        self.assertEqual(kept()["rents"], first["rents"])
        pg.wait_for_selector(".ls-apply[data-what='index']")
        pg.evaluate("w => { window.__ways = w; }", [rnd.choice([0, 0, 40, 150, 400]) for _ in range(12)])
        want = {"tenant": first["tenant"], "utilities": 150}
        steps = ["type"] * rnd.randint(2, 5) + ["fold"] * rnd.randint(0, 3)
        rnd.shuffle(steps)
        steps.insert(rnd.randint(1, len(steps)), "enter")
        way = []
        for i, s in enumerate(steps):
            if s == "type":
                if not pg.evaluate("!!LZ.open"):
                    pg.click(".ls-edit"); way.append("open")
                k = rnd.choice(["tenant", "utilities"])
                want[k] = "Mieter %d" % i if k == "tenant" else 100 + 10 * i
                at = "#ls-w1-tenant" if k == "tenant" else "#ls-w1-rents-0-utilities"
                pg.fill(at, str(want[k])); pg.dispatch_event(at, "change"); way.append("%s=%s" % (k, want[k]))
            elif s == "fold":
                pg.click(".ls-edit"); way.append("fold")
            else:
                pg.evaluate("document.querySelector(\".ls-apply[data-what='index']\").click()"); way.append("enter")
            pg.wait_for_timeout(rnd.choice([0, 0, 30, 200, 700]))
        pg.evaluate("async () => { do { await LZ.saving; await new Promise(r => setTimeout(r, 50)); } while (window.__out); await loadAll(); }")
        for who, now in (("Kontor", kept()), ("page", pg.evaluate("S.CFG.real_estate[0].leases[0]")), ("editor", pg.evaluate("LZ.edit"))):
            if now is None:
                continue                                    # (closed at the end)
            got = {"tenant": now["tenant"], "utilities": now["rents"][0].get("utilities")}
            self.assertEqual(got, want, (who, way))
            self.assertEqual([(r["from"], r["reason"], bool(r.get("index_month"))) for r in now["rents"]], [("2021-01", "start", False), ("2027-01", "index", True)], (who, way))


class SettingsOrderTest(LeaseOrderTest):
    """The settings, which save themselves, in any order: a field typed in and left or not, the page fetched anew in the background,
    left for another page and back, every request but the saves on a way of its own length. In the end Kontor has what was typed
    last in every field -- also what was typed while the page was on its way to being drawn anew --, nothing counts as unsaved, and
    a page that is gone saves nothing. As many orders as a lease's."""

    PAGE, MARK = "#settings/moneymoney", "#e-monate"
    FIELDS = {"#e-intervall": (5, 900), "#e-voll": (1, 90), "#e-monate": (0, 60)}
    AWAY = ("#cashflow", "#overview", "#bookings", "#settings/receipts", "#tax")

    def config(self, cfg):
        return cfg

    def value(self, rnd, k):
        return str(rnd.randint(*self.FIELDS[k]))

    def saved(self, cfg):
        return {"#e-intervall": str(cfg["schedule"]["interval_minutes"]), "#e-voll": str(cfg["schedule"]["full_read_days"]), "#e-monate": str(cfg["balance"]["months_back"])}

    def test_what_was_typed_and_entered_stays(self):
        from playwright.sync_api import sync_playwright
        d = tempfile.mkdtemp(prefix="kontor-order-")
        store = new_store(d); store.save("config.json", self.config(T.config_for_test(os.path.join(d, "Belege")))); store.save("state.json", dict(T.ALL_NEW))
        T.reset_mock(); T.patch_today()
        app = App(store, d, bridge_factory=T.MockBridge); app.do_run(False, True)
        srv = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(app)); threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            with sync_playwright() as p:
                b = p.chromium.launch()
                try:
                    pg = b.new_page(viewport={"width": 1400, "height": 900}); errors = []
                    pg.on("pageerror", lambda e: errors.append(str(e))); pg.on("dialog", lambda x: (errors.append(x.message), x.dismiss()))
                    pg.goto("http://127.0.0.1:%d/" % srv.server_address[1]); pg.fill("#login-pw", PASSWORD); pg.fill("#login-pw2", PASSWORD); pg.click("#login-btn"); T.wait_shell(pg)
                    pg.evaluate("""() => { window.__ways = []; window.__back = []; window.__out = 0; window.__gone = 0; const real = api;
                        api = async (p, b, m, ...r) => { window.__out++; try { if (m === 'PUT') { if (!document.querySelector(MARK)) window.__gone++; } else await new Promise(go => setTimeout(go, window.__ways.shift() || 0));
                          const said = await real(p, b, m, ...r); if (m !== 'PUT') await new Promise(go => setTimeout(go, window.__back.shift() || 0));          // (an answer too can be long on its way: what was saved meanwhile is newer than it)
                          return said; } finally { window.__out--; } }; }""".replace("MARK", json.dumps(self.MARK)))
                    for seed in self.seeds():
                        with self.subTest(seed=seed), F.case(seed):
                            self.settings(random.Random(seed), pg, store)
                            self.assertEqual(errors, [])
                finally:
                    b.close()
        finally:
            srv.shutdown(); srv.server_close(); app.stop.set(); shutil.rmtree(d, ignore_errors=True)

    def settings(self, rnd, pg, store):
        rest = "async () => { for (let i = 0, n = 0; n < 4 && i < 200; i++) { n = window.__out || DIRTY.on ? 0 : n + 1; await new Promise(r => setTimeout(r, 100)); } }"
        there = lambda: (pg.evaluate("h => { location.hash = h; }", self.PAGE), pg.wait_for_selector(self.MARK))
        pg.evaluate("window.__ways = []; window.__back = []"); there(); pg.evaluate(rest); pg.evaluate("w => { window.__gone = 0; window.__ways = w; }", [rnd.choice([0, 0, 30, 120, 350, 600]) for _ in range(40)])
        late = random.Random(rnd.random()); pg.evaluate("w => { window.__back = w; }", [late.choice([0, 0, 0, 60, 400, 900]) for _ in range(40)])
        want, way, marked = {k: pg.input_value(k) for k in self.FIELDS}, [], random.Random("marked %s" % late.random())
        for _ in range(rnd.randint(4, 9)):
            s = rnd.choice(["type", "type", "type", "again", "again", "away"])
            if s == "type":
                k = rnd.choice(sorted(self.FIELDS)); want[k] = self.value(rnd, k); leave = rnd.random() < 0.6
                pg.focus(k); pg.keyboard.press("ControlOrMeta+a")
                anew = marked.random() < 0.3 and pg.evaluate("typeof DIRTY === 'object' && !DIRTY.on")          # (drawn anew between marking it and typing: a stream of its own)
                if anew:
                    pg.evaluate("async () => { await softRoute(); }")
                pg.keyboard.type(want[k], delay=rnd.choice([0, 0, 40]))
                if leave:
                    pg.keyboard.press("Tab")
                way.append("%s%s=%s%s" % ("neu gezeichnet, " if anew else "", k, want[k], " Tab" if leave else ""))
            elif s == "again":
                how = rnd.choice(["softRoute", "redrawQuiet"]); way.append(how)
                pg.evaluate("how => { (how === 'softRoute' ? softRoute : redrawQuiet)(); }", how)          # (in the background: not waited for)
            else:
                to = rnd.choice(self.AWAY); way.append(to)
                pg.evaluate("to => { location.hash = to; }", to); pg.wait_for_timeout(rnd.choice([0, 100, 500])); there()
            pg.wait_for_timeout(rnd.choice([0, 0, 30, 200, 400]))
        if pg.evaluate("document.activeElement && document.activeElement.__typed"):
            pg.keyboard.press("Tab")
        pg.evaluate(rest); there()
        self.assertEqual(self.saved(store.load("config.json")), want, way)
        self.assertEqual({k: pg.input_value(k) for k in self.FIELDS}, want, way)
        self.assertEqual(pg.evaluate("[DIRTY.on, window.__gone]"), [False, 0], way)


class PropertyOrderTest(SettingsOrderTest):
    """The same with a property's page: its name, address and note, each saved on its own as its field is left, the page drawn anew
    with every save -- typed on in the next field meanwhile, that one stays as it is, the cursor in it."""
    PAGE, MARK = "#properties/o1?tab=leases", "#im-notiz"
    FIELDS = {"#im-name": 12, "#im-adresse": 25, "#im-notiz": 40}
    AWAY = ("#cashflow", "#overview", "#bookings", "#properties", "#tax")

    def config(self, cfg):
        cfg["real_estate"] = [{"id": "o1", "name": "Parkweg", "area": F.uid("ga"), "address": "Parkweg 1", "notes": "Notiz"}]
        return cfg

    def value(self, rnd, k):
        return " ".join("".join(rnd.choice("abcdeimnorstuäöü") for _ in range(rnd.randint(2, 7))) for _ in range(max(1, rnd.randint(1, self.FIELDS[k]) // 6)))

    def saved(self, cfg):
        im = cfg["real_estate"][0]
        return {"#im-name": im["name"], "#im-adresse": im.get("address") or "", "#im-notiz": im.get("notes") or ""}


class CalculationOrderTest(SettingsOrderTest):
    """The same with a property's calculation: its scenario's name, price, rent and a loan's amount, saved by itself as a field is left."""
    PAGE, MARK = "#properties/o1?tab=calc", "#im-kalk-name"
    PRICE, RENT, LOAN = ("#main [data-p='%s']" % x for x in ("purchase_price", "rent.net_rent_month", "loans.0.amount"))
    FIELDS = {"#im-kalk-name": None, PRICE: (100000, 900000), RENT: (500, 9000), LOAN: (1000, 90000)}
    AWAY = ("#cashflow", "#overview", "#bookings", "#properties", "#properties/o1?tab=leases")

    def config(self, cfg):
        cfg["real_estate"] = [{"id": "o1", "name": "Parkweg", "area": F.uid("ga"), "calcs": [{"id": "k1", "name": "Basis", "active": True, "inputs": {
            "purchase_price": 500000, "rent": {"net_rent_month": 2500}, "loans": [{"name": "Bank", "amount": 50000, "interest_percent": 3, "annuity_month": 300}],
            "partners": [{"name": "Ich", "share_percent": 100, "tax_rate_percent": 42}]}}]}]
        return cfg

    def value(self, rnd, k):
        return "Fall %d" % rnd.randint(1, 999) if k == self.MARK else super().value(rnd, k)

    def saved(self, cfg):
        k = cfg["real_estate"][0]["calcs"][0]; e = k["inputs"]
        return {self.MARK: k["name"], self.PRICE: str(e["purchase_price"]), self.RENT: str(e["rent"]["net_rent_month"]), self.LOAN: str(e["loans"][0]["amount"])}


class CheckerTest(unittest.TestCase):
    """The layout check finds what it looks for, on a page made of mistakes -- and lets pass what is meant so."""

    def test_search_joined(self):
        """The click paths' own join of a condition to the search (Walk.joined) -- as the page's ufqJoin (test_e2e's browser test
        holds that to the same cases), and as the service reads it: the whole search joined."""
        for was, j, then, meant in T.SEARCH_JOINS:
            self.assertEqual(Walk.joined(was, j, "W"), then, (was, j))
            self.assertEqual(service.search_parse(then), service.search_parse(meant), (was, j))

    def test_finds_cut_covered_and_outside(self):
        sync_playwright = TT._playwright()
        page = """<html><body style="margin:0;font:14px sans-serif">
          <div style="width:80px;overflow:hidden;white-space:nowrap" id="cut">ein viel zu langer Text ohne Ende</div>
          <div style="width:80px;overflow:hidden;white-space:nowrap;text-overflow:ellipsis">ein langer Text mit Auslassung</div>
          <div style="width:80px;overflow:auto;white-space:nowrap">ein langer Text, der scrollt</div>
          <button style="width:40px;white-space:nowrap" id="spill">Speichern und prüfen</button>
          <button style="width:40px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis">Speichern und prüfen</button>
          <button style="width:90px;display:inline-flex;white-space:nowrap"><b>Seite</b><span style="min-width:0;overflow:hidden;text-overflow:ellipsis">ein langer Bezug mit Auslassung</span></button>
          <button style="width:90px;display:inline-flex;white-space:nowrap"><b>Seite</b><span id="label" style="min-width:0;overflow:hidden">ein langer Bezug ohne Auslassung</span></button>
          <div style="position:relative;height:40px"><span style="position:absolute;left:0;top:0">Erster</span>
            <span id="cover" style="position:absolute;left:0;top:0;background:#fff">Zweiter</span></div>
          <div style="position:relative;height:40px"><span>Unter dem Durchsichtigen</span><div style="position:absolute;inset:0"></div></div>
          <div style="position:sticky;top:0;background:#eee">bleibt oben</div>
          <div id="ctx" style="position:fixed;left:-30px;top:10px;width:100px;height:20px;background:#ddd">Menü</div>
          <div style="max-height:0;overflow:hidden">eingeklappt</div>
          <div style="display:flex;width:400px"><div id="t1" style="flex:none;padding:0 6px;overflow:hidden;white-space:nowrap;text-overflow:ellipsis;font-weight:600">Kino und Konzert</div>
            <div style="flex:1;margin-left:-1px;background:#fff">-94,00</div></div>
          <script>(() => { const a = document.getElementById('t1'), r = document.createRange(); r.selectNodeContents(a.firstChild);
            a.style.width = (r.getBoundingClientRect().right - 2.5 - a.getBoundingClientRect().left - 12) + 'px'; })();          // (its text past its edge, cut with "…"; the next box a pixel over that edge)
          </script></body></html>"""
        with sync_playwright() as p:
            b = p.chromium.launch(); pg = b.new_page(viewport={"width": 800, "height": 600})
            pg.set_content(page)
            r = pg.evaluate(LAYOUT)
            b.close()
        # (a label inside a button that ends in "…" is meant so -- 3.17.84: the reference before the question was taken as cut)
        self.assertEqual(len(r["cut"]), 3, r["cut"])
        self.assertIn("div#cut", r["cut"][0]); self.assertIn("über den Rand: button#spill", r["cut"][1]); self.assertIn("span#label", r["cut"][2])
        # (a text its box cuts with "…" is not under the box beside, also where that lies a pixel over the edge -- table cells
        # meet at fractions of a pixel; 3.18.78)
        self.assertEqual(len(r["over"]), 1, r["over"]); self.assertIn("span „Erster“ unter div › span#cover", r["over"][0])
        self.assertEqual(len(r["outside"]), 1, r["outside"]); self.assertIn("div#ctx", r["outside"][0])
        self.assertIsNone(r["wide"])
        self.assertEqual(r["narrow"], [])

    def test_finds_a_narrow_category_field(self):
        sync_playwright = TT._playwright()
        fit = "flex:0 1 480px;min-width:min(300px, 100%);box-sizing:border-box"
        page = f"""<html><body style="margin:0;font:14px sans-serif">
          <div style="display:flex;flex-wrap:wrap;width:1000px"><input class="kz-kat" id="old" style="min-width:300px;width:300px"><button>Zuordnen</button></div>
          <div style="display:flex;flex-wrap:wrap;width:1000px"><input class="kz-kat" style="{fit}"><button>Zuordnen</button></div>
          <div style="display:flex;flex-wrap:wrap;width:340px"><input class="kz-kat" style="{fit}"><button>Zuordnen</button></div>
          <div style="display:flex;flex-wrap:wrap;width:340px"><input class="kz-kat" id="spill" style="width:480px;flex:none"><button>Zuordnen</button></div>
          <div style="width:1000px" hidden><input class="kz-kat" style="width:100px"></div></body></html>"""
        with sync_playwright() as p:
            b = p.chromium.launch(); pg = b.new_page(viewport={"width": 1100, "height": 600})
            pg.set_content(page)
            r = pg.evaluate(LAYOUT)
            b.close()
        self.assertEqual(len(r["narrow"]), 2, r["narrow"])
        self.assertIn("input#old", r["narrow"][0]); self.assertIn("input#spill", r["narrow"][1])

    def test_finds_choices_out_of_line(self):
        """Kategorisieren → Auffällig: buttons of two groups at different places (a group's own grid, its column as wide as its
        category) are found; one grid for the list is not."""
        sync_playwright = TT._playwright()
        row = '<div class="kd-row" style="display:flex;gap:8px"><span class="kd-c" style="display:contents"><b>{0}</b><span class="kd-p">5 %</span></span><button>Behalten</button></div>'
        page = ('<html><body style="margin:0;font:14px sans-serif"><div class="kd-list" id="own">' + row.format("Lebensmittel") + row.format("Freizeit › Restaurants und Cafés") + '</div>'
                '<div class="kd-list" id="one" style="display:grid;grid-template-columns:max-content max-content max-content">' + row.format("Miete").replace('display:flex;gap:8px', 'display:contents')
                + row.format("Freizeit › Restaurants und Cafés").replace('display:flex;gap:8px', 'display:contents') + '</div></body></html>')
        with sync_playwright() as p:
            b = p.chromium.launch(); pg = b.new_page(viewport={"width": 1100, "height": 600})
            pg.set_content(page)
            ragged = pg.evaluate(LAYOUT)["ragged"]
            pg.evaluate("document.getElementById('own').remove()")
            lined = pg.evaluate(LAYOUT)["ragged"]
            b.close()
        self.assertEqual(len(ragged), 2, ragged)
        self.assertIn("button", ragged[0]); self.assertIn(".kd-p", ragged[1])
        self.assertEqual(lined, [])

    def test_finds_head_columns_out_of_line(self):
        """Kategorisieren: the head lines of two groups each in a line of its own (count and sum right after names of different
        lengths) are found; heads in one grid for the list are not."""
        sync_playwright = TT._playwright()
        head = '<div class="kz-head" style="display:{1};gap:12px"><b class="kz-hname">{0}</b><span class="kz-count">3×</span><span class="kz-sum">-4,20 €</span><button>Umsätze</button></div>'
        page = ('<html><body style="margin:0;font:14px sans-serif"><div id="own">' + head.format("Kiosk", "flex") + head.format("Stadtwerke Musterstadt", "flex") + '</div>'
                '<div id="one" style="display:grid;grid-template-columns:minmax(0, 1fr) max-content max-content max-content">'
                + head.format("Kiosk", "contents") + head.format("Stadtwerke Musterstadt", "contents") + '</div></body></html>')
        with sync_playwright() as p:
            b = p.chromium.launch(); pg = b.new_page(viewport={"width": 1100, "height": 600})
            pg.set_content(page)
            ragged = pg.evaluate(LAYOUT)["ragged"]
            pg.evaluate("document.getElementById('own').remove()")
            lined = pg.evaluate(LAYOUT)["ragged"]
            b.close()
        self.assertEqual(len(ragged), 3, ragged)          # (in one list; two of them each have their own columns)
        self.assertIn(".kz-count", ragged[0]); self.assertIn(".kz-sum", ragged[1]); self.assertIn("button", ragged[2])
        self.assertEqual(lined, [])

    def test_finds_a_centred_text_off_centre(self):
        """A text centred in a block narrower than its centred box (a .note's max-width) at that box's left edge is found --
        the note under "... wird geladen" stood left of its line; in the middle (margin auto), as wide as the box, left-aligned,
        flex or beside a scroll bar it is not."""
        sync_playwright = TT._playwright()
        box = '<div style="text-align:center;padding:20px;width:1000px{1}">{0}</div>'
        page = ('<html><body style="margin:0;font:14px sans-serif">'
                + box.format('<span>Seite wird geladen …</span><div id="off" style="max-width:600px">Der Dienst antwortet noch nicht.</div>', "")
                + box.format('<div style="max-width:600px;margin:0 auto">in der Mitte</div><div>so breit wie der Kasten</div>', "")
                + box.format('<div style="max-width:600px;text-align:left">links, wie gewollt</div>', "")
                + box.format('<div style="max-width:600px;margin:0 auto">neben der Leiste</div><div style="height:400px"></div>', ";height:100px;overflow-y:scroll")
                + '<div style="display:flex;justify-content:center;text-align:center;width:1000px"><div style="max-width:600px">im Flex</div></div>'
                + '</body></html>')
        with sync_playwright() as p:
            b = p.chromium.launch(); pg = b.new_page(viewport={"width": 1100, "height": 900})
            pg.set_content(page)
            off = pg.evaluate(LAYOUT)["offcenter"]
            pg.evaluate("document.getElementById('off').style.margin = '0 auto'")
            mid = pg.evaluate(LAYOUT)["offcenter"]
            b.close()
        self.assertEqual(len(off), 1, off); self.assertIn("div#off „Der Dienst antwortet noch nich“: 0 | 400 px", off[0])
        self.assertEqual(mid, [])

    def test_a_cell_beyond_its_scrolled_edge_is_not_free(self):
        """A table's cell scrolled sideways beyond its box's edge, its middle on the card around it: not free to click -- in view
        it lies under the names that stay (a night's click path took it for free, the tap was caught by the names: 3.17.95)."""
        sync_playwright = TT._playwright()
        page = """<html><body style="margin:0;font:14px sans-serif"><div id="main" style="padding:60px">
          <div id="w" style="width:300px;overflow-x:auto"><div style="display:flex;width:max-content">
            <span style="order:-1;flex:0 0 100px;position:sticky;left:0;z-index:3;background:#fff;margin-right:-100px;height:20px">Namen</span>
            <span id="ph" data-cp="1" style="flex:0 0 100px;height:20px"></span><span style="flex:0 0 900px;height:20px">Zahlen</span>
          </div></div></div></body></html>"""
        with sync_playwright() as p:
            b = p.chromium.launch(); pg = b.new_page(viewport={"width": 800, "height": 600})
            pg.set_content(page)
            pg.evaluate("document.querySelector('#w').scrollLeft = 60")
            self.assertEqual(pg.evaluate("Math.round(document.querySelector('#ph').getBoundingClientRect().left)"), 0)
            free = pg.evaluate(FREE)
            b.close()
        self.assertEqual(free, "layer")

    def test_the_side_windows_close_covers_nothing_on_the_iphone(self):
        """On the iPhone the ✕ of a side window stands beside its title, a long one too, and above the first line under it -- when it
        had an area of 44 x 44 (3.17.143 to 3.17.169), at 12/14 px it reached into that line: a tap on the end of the link there closed
        the window (a night, 3.17.148)."""
        sync_playwright = TT._playwright()
        css = open(os.path.join(os.path.dirname(__file__), "..", "web", "app.css"), encoding="utf-8").read()
        with sync_playwright() as p:
            b = p.chromium.launch(); pg = b.new_page(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True)
            got = []
            for title in ("W", "Versicherungen", "Sonstige betriebliche Aufwendungen und Erträge aus gewöhnlicher Geschäftstätigkeit · Jun 26"):
                pg.set_content("<html><head><style>%s</style></head><body><div id=\"drawer\" class=\"drawer open\"><button class=\"close icon\">✕</button>"
                               "<h2>%s</h2><div><div class=\"note\">3 Umsätze · <a href=\"#\" id=\"cftx-page\">In Umsätze &amp; Belege öffnen und noch weiter</a></div></div></div></body></html>" % (css, title))
                got.append(pg.evaluate("""(() => { const x = document.querySelector('#drawer .close').getBoundingClientRect(), h = document.querySelector('#drawer h2'), r = document.createRange();
                    r.selectNodeContents(h); const hit = q => q.right > x.left && q.left < x.right && q.bottom > x.top && q.top < x.bottom;
                    return [Math.round(x.width), Math.round(x.height), [...r.getClientRects()].filter(hit).length, [...document.querySelector('#cftx-page').getClientRects()].filter(hit).length,
                            document.querySelector('#drawer .note').getBoundingClientRect().top >= x.bottom - 0.5]; })()"""))
            b.close()
        self.assertEqual([g[2:] for g in got], [[0, 0, True]] * 3, got)

    def test_a_checkboxs_area_over_its_own_label_covers_nothing(self):
        """A checkbox's area to tap (larger than its square, its margins take it back out of the layout) reaching into the text of its
        own label: one control, nothing covered -- over another label's text it is (a night's click path, 3.17.148)."""
        sync_playwright = TT._playwright()
        box = "position:relative;width:44px;height:44px;margin:-12px;flex:none;appearance:none;-webkit-appearance:none;background:none;border:0"
        page = """<html><body style="margin:0;font:14px sans-serif"><div style="padding:40px">
          <label style="display:flex;gap:8px"><input type="checkbox" style="%s"><span id="mine">Deine Zahlen und Umsätze lesen</span></label>
          <div style="display:flex;gap:2px;margin-top:30px"><label><input type="checkbox" id="other" style="%s"></label><label><span id="theirs">Fremde Beschriftung daneben</span></label></div>
          </div></body></html>""" % (box, box)
        with sync_playwright() as p:
            b = p.chromium.launch(); pg = b.new_page(viewport={"width": 800, "height": 600})
            pg.set_content(page)
            r = pg.evaluate(LAYOUT)
            b.close()
        self.assertEqual(len(r["over"]), 1, r["over"]); self.assertIn("span#theirs", r["over"][0]); self.assertIn("input#other", r["over"][0])

    def test_a_click_caught_by_what_stays(self):
        """A click caught by something sticky or fixed over the marked element (Playwright's retries scroll it to an edge, under the
        names that stay): skipped -- caught by anything else: a problem (a night, iPhone, 3.17.148). Drawn anew meanwhile (the
        list's rows as the retries scroll it): not to be judged, skipped too (the night of 3.18.178)."""
        sync_playwright = TT._playwright()
        page = """<html><body style="margin:0;font:14px sans-serif"><div style="padding:40px">
          <div style="position:relative;height:30px"><span id="a" style="position:absolute;left:0;width:80px">unter fest</span>
            <span style="position:sticky;left:0;display:inline-block;width:120px;background:#fff">Namen</span></div>
          <div style="position:relative;height:30px"><span id="b" style="position:absolute;left:0;width:80px">unter lose</span>
            <span style="position:relative;display:inline-block;width:120px;background:#fff">Deckel</span></div>
          <div style="height:30px"><span id="c">frei</span></div></div></body></html>"""
        with sync_playwright() as p:
            b = p.chromium.launch(); pg = b.new_page(viewport={"width": 800, "height": 600})
            pg.set_content(page)
            got = [pg.evaluate("id => { document.querySelectorAll('[data-cp]').forEach(e => delete e.dataset.cp); document.getElementById(id).dataset.cp = '1'; return %s; }" % STAYING, i)
                   for i in ("a", "b", "c")]
            got.append(pg.evaluate("() => { document.getElementById('c').remove(); return %s; }" % STAYING))
            b.close()
        self.assertEqual(got, [True, False, False, "gone"])

    def test_a_hairline_shape_has_no_point_to_tap(self):
        """A band thinner than a pixel beside a thick one (a small amount in the flow chart): no point to tap -- WebKit taps on
        whole pixels and hit the band beside it (a night's click path, 3.17.96); a thick band: a whole pixel inside it."""
        sync_playwright = TT._playwright()
        page = """<html><body style="margin:0"><svg width="300" height="200" style="margin:7.3px">
          <path id="big" d="M10,10L200,10L200,60.4L10,60.4Z" fill="#888"/>
          <g id="thin"><path d="M10,59.7L200,59.7L200,60.7L10,60.7Z" fill="#444"/></g>
          <g id="thick"><path d="M10,80.2L200,80.2L200,84.6L10,84.6Z" fill="#444"/></g></svg></body></html>"""
        with sync_playwright() as p:
            b = p.chromium.launch(); pg = b.new_page(viewport={"width": 400, "height": 300})
            pg.set_content(page)
            pg.evaluate("document.querySelector('#thin').dataset.cp = '1'")
            thin = pg.evaluate(POINT)
            pg.evaluate("document.querySelector('#thin').removeAttribute('data-cp'); document.querySelector('#thick').dataset.cp = '1'")
            thick = pg.evaluate(POINT)
            at = pg.evaluate("p => { const r = document.querySelector('#thick').getBoundingClientRect(); return [r.left + p.x, r.top + p.y]; }", thick)
            b.close()
        self.assertIsNone(thin)
        self.assertIsNotNone(thick)
        self.assertTrue(all(abs(v - round(v)) < 1e-6 for v in at), at)

    def test_resize_observers_act_in_the_next_frame(self):
        """Every ResizeObserver of the page acts in the next frame (onResizeFrame, requestAnimationFrame): a size or style changed
        inside it while the browser still delivers sizes makes it report "ResizeObserver loop completed with undelivered
        notifications" as an error (the title bar's height set inside one -- a click path on the iPhone, 3.17.96)."""
        import re
        src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "web", "app.js"), encoding="utf-8").read()
        found = [m.end() for m in re.finditer(r"new ResizeObserver\(", src)]
        self.assertGreaterEqual(len(found), 6)
        for at in found:
            head = src[at:at + 120]
            self.assertRegex(head, r"^(onResizeFrame\(|\(\) => (requestAnimationFrame\(|\{ if \(!raf\) raf = requestAnimationFrame\())",
                             "line %d: %s" % (src.count("\n", 0, at) + 1, head[:80]))

    def test_cases_go_round(self):
        """The fixed cases of a push see the test world on the Mac, a random world on the iPhone, the demo in WebKit; every
        number gives the same case again."""
        cs = [Case(s, True) for s in range(3)]
        self.assertEqual([(c.kind, c.device, c.engine) for c in cs], [("test", "mac", "chromium"), ("random", "iphone", "chromium"), ("demo", "mac", "webkit")])
        self.assertEqual(Case(123456789, True).describe(), Case(123456789, True).describe())
        self.assertIn("Fall 123456789", Case(123456789, True).describe())
        self.assertEqual(Case(5, False).engine, "chromium")          # without WebKit: Chromium

    def test_cases_start_with_a_plan_kept(self):
        """"Plan" when a case starts: the fixed cases and those a night found both on (as they walked before its default turned
        off); at night from the number alone -- the same for the same number, and on, off and nothing kept all drawn."""
        on = {"kontor.plan": "1", "kontor.bchPlan": "1"}
        self.assertEqual([Case(s, True).plans for s in range(4)] + [Case(FOUND_CLICKS[-1], True).plans], [on] * 5)
        night = [Case(10 ** 6 + s, True) for s in range(60)]
        self.assertEqual([c.plans for c in night], [Case(c.seed, True).plans for c in night])
        for k in on:
            self.assertEqual({c.plans.get(k) for c in night}, {None, "0", "1"}, k)


if __name__ == "__main__":
    unittest.main()
