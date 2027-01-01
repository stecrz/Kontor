#!/usr/bin/env python3
"""How fast Kontor is with many bookings -- measured the same way every time, on a made-up world (tests/large_world.py: ten
years, 100 accounts, 10 areas, 300 categories, 20 properties with leases; by default with 10,000, 100,000 and 300,000 bookings).

    ~/kontor-venv/bin/python .claude/tools/tempo.py                       all three sizes, with the pages in Chromium
    … tempo.py 100000 --no-pages                                          one size, the service only
    … tempo.py 100000 --json /tmp/before.json                             the figures kept (all three sizes or one)
    … tempo.py --compare /tmp/before.json /tmp/after.json                 two of them side by side
    … tempo.py 100000 --profile rebuild                                   where the time goes (cProfile, by own time) -- the steps
                                                                          of the service below by name, or a request by its path

Measured, each in a service of its own process (a stand-in for MoneyMoney; the time of its answers is taken off):
  service   the first sync (everything read, the rules, booking), the report after it, a sync without anything new, the report
            again with nothing changed, a sync that brings three bookings and the report after it, one category assigned and the
            report after it, a setting changed, the start with the data of the last time, the memory the service holds
  requests  every request the pages read with: its time the first time after a change and the next time, the size of its answer
  pages     in Chromium (1440 x 900): from the click until the page stands there and until its last request is back; the other
            area chosen; a letter typed in each search field until it is drawn, a search until its result stands there; scrolling
            through the transactions: the longest pause between two pictures

The figures depend on the machine: compare only what was measured on the same one, best twice. The aims (100,000 bookings): every
page under 1 s, another area and a search under 200 ms, a sync without anything new under 2 s; three times the bookings at most
three times the time. What must not get worse is held by tests/test_growth.py (steps counted, no clock).
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import statistics
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "tests"))
SIZES = (10_000, 100_000, 300_000)
PASSWORD = "nur-fuer-die-messung"
AIMS = {"page": 1000, "switch": 200, "search": 200, "sync": 2000}


def mb(field: str = "VmRSS") -> int:
    """This process's memory now (VmRSS) or at most so far (VmHWM), MB; 0 where the system does not say (no Linux)."""
    try:
        with open("/proc/self/status", encoding="ascii") as f:
            return next(int(x.split()[1]) // 1024 for x in f if x.startswith(field + ":"))
    except (OSError, StopIteration):
        return 0


# -- the service (a process of its own) --------------------------------------------------------------------------------------
class Service:
    """Kontor on the large world, on a free port; each step measured without what the stand-in for MoneyMoney takes."""

    def __init__(self, bookings: int, profile: str = ""):
        import threading
        from http.server import ThreadingHTTPServer

        import fixtures as F
        import large_world as L
        import test_data_worlds as T
        import service
        from datetime import date
        self.L, self.T, self.service, self.profile = L, T, service, profile
        self.w = L.LargeWorld(bookings)
        self.n = len(self.w.txs)
        day = self.w.today

        class Today(date):
            @classmethod
            def today(cls):
                return day
        for m in T.DATED:
            m.date = Today
        service.is_running = lambda: True
        self.w.pack()
        self.dir = tempfile.mkdtemp(prefix="kontor-tempo-")
        self.store = F.new_store(self.dir)
        self.store.save("config.json", self.w.config(os.path.join(self.dir, "Belege")))
        self.store.save("state.json", self.w.state())
        self.base = mb()
        self.app = service.App(self.store, self.dir, bridge_factory=self.w.bridge)
        self.app.price_refresh_soon = lambda: None                   # (nothing goes out)
        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), service.make_handler(self.app))
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def quiet(self) -> None:
        """Until nothing is worked out in the background any more (the report, Kategorisieren, the cache on the disk)."""
        import threading
        a = self.app
        with a.rebuild_cv:
            a.rebuild_cv.wait_for(lambda: not a.rebuild_running and not a.rebuild_pending, timeout=1800)
        while a._warm_on or any(t.name in ("kontor-cache-save", "kontor-cache") for t in threading.enumerate()):
            time.sleep(0.005)

    def timed(self, name: str, fn) -> dict:
        import cProfile
        import pstats
        pr = cProfile.Profile() if self.profile == name else None
        a0, t0 = getattr(self.w, "answering", 0.0), time.perf_counter()
        got = pr.runcall(fn) if pr else fn()
        ms = (time.perf_counter() - t0 - (getattr(self.w, "answering", 0.0) - a0)) * 1000
        if pr:
            for by in ("tottime", "cumulative"):
                pstats.Stats(pr, stream=sys.stderr).sort_stats(by).print_stats(45)
        return {"step": name, "ms": round(ms, 1), "got": got if isinstance(got, str) else None}

    def report(self) -> None:
        """The report built from the state held -- here, not in the background, so that it can be profiled."""
        ok, err = self.app._rebuild_now()
        assert ok, err

    def held(self):
        """The background waits: what follows a step (the report) is measured as a step of its own."""
        a = self.app
        a.request_rebuild = lambda grund="", rules=False: None
        a.warm_categories = lambda: None

    def free(self):
        for k in ("request_rebuild", "warm_categories"):
            self.app.__dict__.pop(k, None)

    def categorise(self) -> None:
        a = self.app
        self.service.open_category_items(a, None, None, None, 300, None, None, "")
        a.rule_proposals(self.service.categorize.load(a.store))
        self.service.category_doubts(a)

    def steps(self):
        a, w = self.app, self.w
        self.held()
        a.first_password(PASSWORD)
        yield self.timed("first sync", lambda: a.do_run(False, True)["status"])
        yield self.timed("first report", self.report)
        yield self.timed("first categorise", self.categorise)
        a.do_run(False, False)                                      # (the bookings made just now: read back)
        self.report()
        self.categorise()
        yield self.timed("sync nothing new", lambda: a.do_run(False, False, full=False)["status"])
        yield self.timed("sync all read again", lambda: a.do_run(False, False, full=True)["status"])
        yield self.timed("report nothing new", self.report)
        for i in range(3):
            w.add("h0.kk1", w.today, -100.0 - i, "Neuer Händler", "Rechnung %d" % i)
        yield self.timed("sync three new", lambda: a.do_run(False, False, full=False)["status"])
        yield self.timed("report three new", self.report)
        yield self.timed("categorise three new", self.categorise)
        t = next(x for x in w.rows(self.L.D.stamp(w.today) - self.L.timedelta(60)) if x["categoryPath"].startswith("Betrieb"))
        yield self.timed("assign one", lambda: str(self.service.assign_categories(a, [t["id"]], "Betrieb / Energie", "auto")["ok"]))
        yield self.timed("report one assigned", self.report)
        yield self.timed("categorise one assigned", self.categorise)
        a.config["balance"]["inactive_months"] = 13
        yield self.timed("report setting changed", self.report)
        self.quiet()
        yield {"step": "memory", "mb": mb() - self.base, "peak_mb": mb("VmHWM") - self.base}
        self.free()
        b = self.service.App.__new__(self.service.App)              # the start with the data of the last time: only what reads them
        b.__dict__.update({k: v for k, v in a.__dict__.items()}, ledger=None, ledger_cache_fp=None)
        b.request_rebuild = lambda grund="": None
        yield self.timed("start from cache", b._load_ledger_cache)

    def command(self, line: str) -> dict:
        """What the pages' side asks for between its steps: "change" -- three more bookings, synced, the report built."""
        if line == "change":
            for i in range(3):
                self.w.add("h0.kk1", self.w.today, -200.0 - i, "Neuer Händler", "Rechnung %d" % i)
            self.app.do_run(False, False, full=False)
            self.app.rebuild_report(wait=True, timeout=1800)
            self.quiet()
        elif line == "memory":
            return {"mb": mb() - self.base, "peak_mb": mb("VmHWM") - self.base}
        elif line.startswith("profile "):
            self.profile_request(line[8:])
        return {}

    def profile_request(self, path: str) -> None:
        """One request, answered under the profiler (in this thread: its handler asked for the answer only)."""
        import cProfile
        import pstats
        from unittest import mock
        pr, seen = cProfile.Profile(), []

        def run(h):
            pr.enable()
            try:
                return go(h)
            finally:
                pr.disable()
                seen.append(1)
        cls = self.srv.RequestHandlerClass
        go = cls.do_GET
        with mock.patch.object(cls, "do_GET", run):
            self.fetch(path)
        if seen:
            for by in ("tottime", "cumulative"):
                pstats.Stats(pr, stream=sys.stderr).sort_stats(by).print_stats(45)

    def fetch(self, path: str) -> None:
        import urllib.request
        from http.cookiejar import CookieJar
        op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(CookieJar()))
        base = "http://127.0.0.1:%d" % self.srv.server_address[1]
        req = urllib.request.Request(base + "/api/login", data=json.dumps({"password": PASSWORD}).encode(), headers={"Content-Type": "application/json"})
        op.open(req).read()
        op.open(base + path, timeout=1800).read()

    def close(self) -> None:
        self.srv.shutdown()
        shutil.rmtree(self.dir, ignore_errors=True)


def serve(args) -> None:
    """The child: JSON lines out -- each step, then the address; then a command per line in, an answer per line out."""
    out = os.fdopen(os.dup(1), "w", encoding="utf-8")
    os.dup2(2, 1)                                                   # (anything else printed: to the errors)
    say = lambda d: (out.write(json.dumps(d) + "\n"), out.flush())
    s = Service(args.serve, args.profile or "")
    try:
        for r in s.steps():
            say(r)
            if r["step"] == s.profile:                              # (asked for this step only)
                return say({"ready": 0})
        s.quiet()
        ds = s.app.dataset()
        say({"ready": s.srv.server_address[1], "bookings": s.n, "today": s.w.today.isoformat(), "areas": list(ds["areas"]),
             "accounts": [a["uuid"] for a in s.w.accounts if not a["group"]], "account": s.L.D.uid("h0.kk1"),
             "properties": [p["id"] for p in s.app.config["real_estate"]]})
        for line in sys.stdin:
            if line.strip() == "quit":
                break
            say(s.command(line.strip()))
    finally:
        s.close()


# -- asking it ---------------------------------------------------------------------------------------------------------------
class Client:
    def __init__(self, port: int):
        import urllib.request
        from http.cookiejar import CookieJar
        self.base = "http://127.0.0.1:%d" % port
        self.op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(CookieJar()))
        r = urllib.request.Request(self.base + "/api/login", data=json.dumps({"password": PASSWORD}).encode(), headers={"Content-Type": "application/json"})
        self.op.open(r).read()

    def get(self, path: str):
        import urllib.error
        t0 = time.perf_counter()
        try:
            with self.op.open(self.base + path, timeout=1800) as r:
                body, code = r.read(), r.status
        except urllib.error.HTTPError as e:
            body, code = e.read(), e.code
        return (time.perf_counter() - t0) * 1000, len(body), code


# in the page before anything of it: the requests on their way, when the last one came back, the longest work without a picture
WATCH = r"""(() => { const T = window.__tempo = {open: 0, last: 0, long: [], net: []}, f = window.fetch;
  window.fetch = async (...a) => { T.open++; const t0 = performance.now(), p = String((a[0] && a[0].url) || a[0]);
    try { const r = await f(...a); const c = r.clone(); c.arrayBuffer().then(b => T.net.push([p, performance.now() - t0, b.byteLength])).catch(() => {}); return r; }
    finally { T.open--; T.last = performance.now(); } };
  try { new PerformanceObserver(l => l.getEntries().forEach(e => T.long.push([e.startTime, e.duration]))).observe({entryTypes: ['longtask']}); } catch (e) {} })()"""
# a click (go) until the page stands there: its content drawn (nothing "being loaded" in it), the picture made after it -- and
# until its last request is back and it is drawn with it
GO = r"""async ([what, arg]) => { const T = window.__tempo, frame = () => new Promise(r => requestAnimationFrame(() => setTimeout(r, 0)));
  const main = document.querySelector('#main'), t0 = performance.now(); T.net.length = 0; T.long.length = 0;
  const drawn = () => main.children.length && !main.querySelector('.loading') && !document.querySelector('#shell.hidden');
  if (what === 'hash') location.hash = arg;
  else { const seg = document.querySelector('#bereich-seg'), sel = seg.querySelector('select');
    if (sel) { sel.value = arg; sel.dispatchEvent(new Event('change', {bubbles: true})); }
    else [...seg.querySelectorAll('button')].find(b => (b.dataset.b || b.dataset.id || b.dataset.area) === arg || b.textContent === arg).click(); }
  await Promise.resolve(); let first = 0, calm = 0;
  for (;;) { await frame(); const now = performance.now();
    if (!first && drawn() && now - t0 > 1) first = now - t0;
    if (first && !T.open && drawn()) { if (++calm >= 3) break; } else calm = 0;
    if (now - t0 > 120000) break; }
  const work = T.long.reduce((s, x) => s + x[1], 0), max = T.long.reduce((s, x) => Math.max(s, x[1]), 0);
  return {first, all: Math.max(first, Math.min(performance.now() - t0, T.last > t0 ? T.last - t0 + 20 : first)), work, longest: max,
          net: T.net.map(x => [x[0], Math.round(x[1]), x[2]]), nodes: document.querySelectorAll('*').length}; }"""
# a letter typed: until the picture with it; then until the search it starts has drawn its result
TYPE = r"""async ([sel, text]) => { const T = window.__tempo, frame = () => new Promise(r => requestAnimationFrame(() => setTimeout(r, 0)));
  const main = document.querySelector('#main'), keys = [];
  let q = document.querySelector(sel); if (!q) return null; q.focus(); T.net.length = 0;
  let edits = 0; const seen = new MutationObserver(l => { edits += l.length; T.edit = performance.now(); }); seen.observe(main, {childList: true, subtree: true, characterData: true, attributes: true});
  for (const c of text) { q = document.querySelector(sel); const t0 = performance.now(); q.setRangeText(c, q.value.length, q.value.length, 'end');
    q.dispatchEvent(new InputEvent('input', {bubbles: true, data: c, inputType: 'insertText'})); await frame(); keys.push(performance.now() - t0); await new Promise(r => setTimeout(r, 60)); }
  const t1 = performance.now(); T.edit = 0; let calm = 0;
  for (;;) { await frame(); const now = performance.now(); if (!T.open && now - Math.max(T.edit, T.last) > 700 && now - t1 > 900) break; if (now - t1 > 60000) break; }
  seen.disconnect();
  return {key: Math.max(...keys), result: Math.max(0, (T.edit || t1) - t1 + 60), net: T.net.map(x => [x[0], Math.round(x[1]), x[2]])}; }"""
# the list scrolled as with the wheel (its own frame scrolls, not the window), then to its end at once -- until its rows stand there
SCROLL = r"""async () => { const frame = () => new Promise(r => requestAnimationFrame(r)), gaps = [], T = window.__tempo;
  let el = document.querySelector('#ums-table'); while (el && !(el.scrollHeight > el.clientHeight + 50 && /auto|scroll/.test(getComputedStyle(el).overflowY))) el = el.parentElement;
  el = el || document.scrollingElement; el.scrollTop = 0; let last = await frame(); const h0 = el.scrollHeight;
  for (let i = 0; i < 120; i++) { el.scrollTop += 900; const now = await frame(); gaps.push(now - last); last = now; }
  const moved = el.scrollTop, there = () => { const b = el.getBoundingClientRect(), r = [...document.querySelectorAll('#ums-rows tr[data-id]')].filter(x => { const y = x.getBoundingClientRect(); return y.bottom > b.top + 60 && y.top < b.bottom; });
    return r.length > 3 && !T.open; };
  const jump0 = performance.now(); el.scrollTop = el.scrollHeight; await frame(); while (!there() && performance.now() - jump0 < 20000) await frame(); const jump = performance.now() - jump0;
  gaps.sort((a, b) => a - b); return {longest: gaps[gaps.length - 1], usual: gaps[gaps.length >> 1], jump, moved, height: h0, nodes: document.querySelectorAll('*').length}; }"""
PAGES = ("#overview", "#balance", "#cashflow", "#planning", "#properties", "#tax", "#transactions", "#categories", "#categories/doubts", "#bookings",
         "#accounts", "#settings", "#overview")
SEARCHES = (("#transactions", "#uf-q", "Fibaba"), ("#transactions", "#uf-q", "Rechnung"), ("#help", "#help-q", "Kategorie"))


def pages(info: dict, child, say) -> dict:
    """Every page in Chromium, opened as with a click in the menu -- first after a change, then once more."""
    from datetime import datetime
    from playwright.sync_api import sync_playwright
    out: dict = {"pages": [], "switch": [], "search": [], "scroll": []}
    d = datetime.fromisoformat(info["today"])
    with sync_playwright() as p:
        b = p.chromium.launch()
        ctx = b.new_context(viewport={"width": 1440, "height": 900}, locale="de-DE")
        ctx.add_init_script(WATCH)
        pg = ctx.new_page()
        pg.clock.set_system_time(datetime(d.year, d.month, d.day, 11, 0))
        errors: list = []
        pg.on("pageerror", lambda e: errors.append(str(e)))
        pg.goto("http://127.0.0.1:%d/" % info["ready"])
        pg.fill("#login-pw", PASSWORD)
        t0 = time.perf_counter()
        pg.click("#login-btn")
        pg.wait_for_selector("#shell:not(.hidden)", timeout=120000)
        pg.evaluate(GO, ["hash", "#overview"])
        out["pages"].append({"page": "sign-in", "first": (time.perf_counter() - t0) * 1000, "all": (time.perf_counter() - t0) * 1000, "longest": 0, "net": [], "nodes": 0})
        subs = list(PAGES)
        for h in ("#tax", "#properties", "#accounts", "#settings"):         # their tabs, as links
            pg.evaluate(GO, ["hash", h])
            subs += [x for x in pg.evaluate("t => [...new Set([...document.querySelectorAll('#main a[href^=\"' + t + '/\"]')].map(a => a.getAttribute('href').split('?')[0]))]", h) if x not in subs][:12]
        for h in subs:
            pg.evaluate(GO, ["hash", "#help" if h != "#help" else "#settings"])
            r = pg.evaluate(GO, ["hash", h])
            out["pages"].append(dict(r, page=h))
            say("  %-28s %7.0f ms  (all %7.0f, longest work %6.0f)  %s" % (h, r["first"], r["all"], r["longest"], worst(r["net"])))
        names = pg.evaluate("Object.keys(S.DATA.areas)")
        for h in ("#overview", "#balance", "#cashflow", "#planning", "#tax", "#transactions"):
            pg.evaluate(GO, ["hash", h])
            for a in (names[1], names[-1], names[0]):
                r = pg.evaluate(GO, ["area", a])
                out["switch"].append(dict(r, page=h, area=names.index(a)))
                say("  %-28s %7.0f ms  (all %7.0f, longest work %6.0f)  %s" % ("area %d on %s" % (names.index(a), h), r["first"], r["all"], r["longest"], worst(r["net"])))
        for h, sel, text in SEARCHES:
            pg.evaluate(GO, ["hash", "#help"])
            pg.evaluate(GO, ["hash", h])
            r = pg.evaluate(TYPE, [sel, text])
            if r is None:
                continue
            out["search"].append(dict(r, page=h, text=text))
            say("  %-28s key %5.0f ms, result %6.0f ms  %s" % ("search %s „%s“" % (h, text), r["key"], r["result"], worst(r["net"])))
            pg.evaluate("s => { const q = document.querySelector(s); q.value = ''; q.dispatchEvent(new Event('input', {bubbles: true})); }", sel)
            pg.wait_for_timeout(1500)
        pg.evaluate(GO, ["hash", "#help"])
        pg.evaluate(GO, ["hash", "#transactions"])
        r = pg.evaluate(SCROLL)
        out["scroll"].append(r)
        if not r["moved"]:
            raise SystemExit("the list of bookings did not scroll: nothing measured")
        say("  scrolling: longest pause %.0f ms, usual %.0f ms, to the end %.0f ms (%d elements)" % (r["longest"], r["usual"], r["jump"], r["nodes"]))
        out["errors"] = errors
        if errors:
            say("  script errors: %s" % errors[:3])
        b.close()
    return out


def worst(net: list) -> str:
    net = sorted(net, key=lambda x: -x[1])[:2]
    return ", ".join("%s %d ms %s" % (p.split("&")[0][:44], ms, size(n)) for p, ms, n in net)


def size(n: int) -> str:
    return "%d B" % n if n < 2000 else "%.0f KB" % (n / 1e3) if n < 2e6 else "%.1f MB" % (n / 1e6)


def measure(bookings: int, with_pages: bool, profile: str, say) -> dict:
    out: dict = {"bookings": bookings, "service": {}, "requests": {}}
    say("== %s bookings" % format(bookings, ","))
    child = subprocess.Popen([sys.executable, os.path.abspath(__file__), "--serve", str(bookings), "--profile", profile], stdin=subprocess.PIPE,
                             stdout=subprocess.PIPE, text=True, encoding="utf-8", env=dict(os.environ, TZ="Europe/Berlin"))
    try:
        info = None
        for line in child.stdout:
            r = json.loads(line)
            if "ready" in r:
                info = r
                break
            if r["step"] == "memory":
                out["memory"] = {"mb": r["mb"], "peak_mb": r["peak_mb"]}
                say("  %-28s %7d MB (at most %d MB)" % ("memory", r["mb"], r["peak_mb"]))
            else:
                out["service"][r["step"]] = r["ms"]
                say("  %-28s %7.0f ms  %s" % (r["step"], r["ms"], r["got"] or ""))
        if info is None:
            raise SystemExit("the service did not start")
        if not info["ready"]:
            return out

        def ask(line: str) -> dict:
            child.stdin.write(line + "\n")
            child.stdin.flush()
            return json.loads(child.stdout.readline())
        if profile.startswith("/api/"):
            ask("profile " + profile)
            return out
        from large_world import requests
        c = Client(info["ready"])
        for path in requests(info):
            ask("change") if path in ("/api/transactions?limit=300",) else None
            first, n, code = c.get(path)
            again = statistics.median(c.get(path)[0] for _ in range(3))
            short = path
            for i, a in enumerate(info["areas"]):
                short = short.replace(a, "<area %d>" % i)
            short = short if len(short) < 200 else short.split("=")[0] + "=<all>"
            for a in info["accounts"]:
                short = short.replace(a, "<account>")
            out["requests"][short] = {"first": round(first, 1), "again": round(again, 1), "bytes": n, "code": code}
            say("  %-66s %7.0f ms, again %6.0f ms  %8s%s" % (short[:66], first, again, size(n), "" if code == 200 else "  -> %d" % code))
        if with_pages:
            out.update(pages(info, child, say))
        out["memory_after"] = ask("memory")
        say("  %-28s %7d MB (at most %d MB)" % ("memory after the pages", out["memory_after"]["mb"], out["memory_after"]["peak_mb"]))
        return out
    finally:
        try:
            child.stdin.write("quit\n")
            child.stdin.close()
            child.wait(timeout=20)
        except (OSError, subprocess.TimeoutExpired):
            child.kill()


def figures(r: dict) -> dict:
    """One run as name -> milliseconds (MB for the memory)."""
    out = {"service: " + k: v for k, v in r["service"].items()}
    out.update({"memory (MB)": r["memory"]["mb"], "memory at most (MB)": r["memory"]["peak_mb"]} if r.get("memory") else {})
    out.update({"request: %s" % k: v["first"] for k, v in r["requests"].items()})
    out.update({"request again: %s" % k: v["again"] for k, v in r["requests"].items()})
    for x in r.get("pages") or []:
        out["page: " + x["page"]] = x["first"]
        out["page, all of it: " + x["page"]] = x["all"]
    for x in r.get("switch") or []:
        out["area %d on %s" % (x["area"], x["page"])] = x["first"]
    for x in r.get("search") or []:
        out["search %s „%s“" % (x["page"], x["text"])] = x["result"]
        out["key %s „%s“" % (x["page"], x["text"])] = x["key"]
    for x in r.get("scroll") or []:
        out["scrolling: longest pause"] = x["longest"]
    return out


def compare(a: str, b: str) -> None:
    A, B = ({x["bookings"]: figures(x) for x in json.load(open(p, encoding="utf-8"))} for p in (a, b))
    for n in sorted(set(A) & set(B)):
        print("== %s bookings: before -> after" % format(n, ","))
        for k in A[n]:
            if k in B[n] and max(A[n][k], B[n][k]) >= 20 and abs(A[n][k] - B[n][k]) >= 0.1 * max(A[n][k], B[n][k]):
                print("  %-78s %8.0f -> %8.0f  (%s)" % (k[:78], A[n][k], B[n][k], "%.1f times as fast" % (A[n][k] / max(B[n][k], 0.1)) if B[n][k] < A[n][k] else "slower"))


def growth(runs: list) -> None:
    """Per figure: how it grows from the second size to the last (1.0: as the bookings do)."""
    if len(runs) < 2:
        return
    a, b = runs[-2], runs[-1]
    f, g, k = figures(a), figures(b), b["bookings"] / a["bookings"]
    print("== growth from %s to %s bookings (%.1f times as many): what takes longer than that" % (format(a["bookings"], ","), format(b["bookings"], ","), k))
    for n in f:
        if n in g and f[n] >= 20 and g[n] / f[n] > 1.15 * k:
            print("  %-78s %.1f times" % (n[:78], g[n] / f[n]))


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("sizes", nargs="*", type=int, help="numbers of bookings (default: %s)" % ", ".join(map(str, SIZES)))
    ap.add_argument("--no-pages", action="store_true", help="the service only, no browser")
    ap.add_argument("--json", help="write the figures here")
    ap.add_argument("--profile", default="", help="a step of the service or a request: where its time goes")
    ap.add_argument("--compare", nargs=2, metavar=("BEFORE", "AFTER"))
    ap.add_argument("--serve", type=int, help=argparse.SUPPRESS)
    args = ap.parse_args()
    if args.compare:
        compare(*args.compare)
        return 0
    if args.serve:
        serve(args)
        return 0
    runs = []
    for n in args.sizes or SIZES:
        runs.append(measure(n, not args.no_pages and not args.profile, args.profile, lambda s: print(s, flush=True)))
        if args.json:
            with open(args.json, "w", encoding="utf-8") as f:
                json.dump(runs, f, ensure_ascii=False, indent=1)
    growth(runs)
    return 0


if __name__ == "__main__":
    sys.exit(main())
