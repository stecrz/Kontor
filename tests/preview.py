"""Look at Kontor's interface with the made-up test data: pages as images, light and dark, MacBook and iPhone.

Usage: python3 tests/preview.py OUT_DIR ['#route' ...] [--lang de|en] [--nur hell|dunkel] [--nur mac|iphone] [--palette NAME] [--js CODE]
--palette: a colour scheme (app.css, data-palette: onyx, flannel, cobalt, signal, brass, forest, bordeaux; default neutral) -- in the file names.
--js: JavaScript run on each page before the picture (e.g. whole tables: "document.querySelectorAll('.wrap').forEach(w => w.style.maxHeight = 'none')").
Without routes: all main pages. Booked as on a first sync with everything new (nothing older waits). The assistant is
switched on with the tests' stand-in for llama.cpp (no model, nothing downloaded).
All names, accounts and amounts come from tests/fixtures.py and are made up."""
import argparse
import json
import random
import os
import sys
import tempfile
import threading

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..")); sys.path.insert(0, HERE)
__import__("program")  # the program's parts on the path (src/<area>/), also when run alone

import test_e2e as T          # noqa: E402
import test_assistant as TA   # noqa: E402
from fixtures import new_store   # noqa: E402
from service import App, make_handler                  # noqa: E402
from http.server import ThreadingHTTPServer            # noqa: E402
from playwright.sync_api import sync_playwright        # noqa: E402

PAGES = ["#overview", "#balance", "#cashflow", "#planning", "#properties", "#tax", "#accounting", "#transactions", "#bookings", "#categories",
         "#setup", "#accounts", "#accounts/positions", "#accounts/rules", "#settings", "#settings/moneymoney", "#settings/assistant", "#settings/updates", "#assistant",
         "#log", "#help"]
SIZES = {"mac": dict(viewport={"width": 1360, "height": 820}), "iphone": dict(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True)}


def device_storage(ctx, items: dict) -> None:
    """What the page reads from the device (language, theme, colour scheme: {"kontor.lang": "en", ...}) set in every page of
    the context before its first script runs -- no reload: the page loads anew by itself when the language it finds is not
    Kontor's, and a script still at work on it then ends with "Execution context was destroyed"."""
    ctx.add_init_script("(items => { try { for (const [k, v] of Object.entries(items)) localStorage.setItem(k, v); } catch (e) {} })(%s)"
                        % json.dumps(items))


def accounting_files(app: App) -> list:
    """Made-up bookkeeping files of two companies (Buchhaltung): their ids -- a trial balance with lines that did not read, an
    income statement, a trial balance with two balances (routes "#accounting/0" to "#accounting/2")."""
    import accounting_worlds as W
    from service import accounting_areas
    areas = list(accounting_areas(app))
    if not areas:
        return ["0"] * 3
    old, out, how = W.Company(8, 2025), [], dict(bal="marked", opening="marked")
    c = W.Company(7, before=old)
    rows, _ = W.trial_balance(c, 10, random.Random(3), **how)
    at = [i for i, r in enumerate(rows) if r and r[0] and r[0][0] == "a"][3:12:4]           # two figures not readable (on a crumpled print)
    rows = [[("t", "1.2?4,56") if i in at and v and v[0] == "c" else v for v in r] for i, r in enumerate(rows)]
    out.append(app.books.add(areas[0], "SuSa Oktober 2026.csv", W.as_csv(rows))["id"])
    rows, _ = W.trial_balance(c, 9, random.Random(3), personal=True, **how)
    app.books.add(areas[0], "SuSa September 2026.xlsx", W.as_excel(rows))
    for m in (10, 12):
        app.books.add(areas[0], "SuSa 2025-%d.csv" % m, W.as_csv(W.trial_balance(old, m, random.Random(3), **how)[0]))
    rows, _ = W.income_statement(c, 10, old)
    out.append(app.books.add(areas[0], "BWA 2026-10.xlsx", W.as_excel(rows))["id"])
    text = "Summen- und Saldenliste August 2026\nKonto;Bezeichnung;Saldo A;Saldo B\n1200;Bank;18.500,00;21.250,00\n1400;Forderungen;7.900,00;6.400,00\n8400;Erlöse 19 % USt;-26.400,00;-27.650,00\n"
    out.append(app.books.add(areas[-1], "SuSa August 2026.csv", text.encode("utf-8"))["id"])
    text = "Summen- und Saldenliste Juli 2026\nKonto;Bezeichnung;Saldo;S/H\n0800;Gezeichnetes Kapital;25.000,00;H\n1200;Bank;18.500,00;S\n1400;Forderungen;7.900,00;S\n1576;Abziehbare Vorsteuer 19 %;300,00;S\n5900;Projekt Lager;24.700,00;S\n8400;Erlöse 19 % USt;26.400,00;H\n"
    app.books.add(areas[-1], "SuSa Juli 2026.csv", text.encode("utf-8"))
    app.books.add(areas[-1], "Wertenachweis Juli 2026.csv", "Wertenachweis\nKonto;Bezeichnung;31.07.2026\n1200;Bank;18.500,00\n1400;Forderungen;7.950,00\n8400;Erlöse;26.400,00\n".encode("utf-8"))
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("routes", nargs="*")
    ap.add_argument("--lang", default="de")
    ap.add_argument("--nur", action="append", default=[])
    ap.add_argument("--js", default="")
    ap.add_argument("--palette", default="neutral")
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    themes = [t for t in ("dunkel", "hell") if not set(a.nur) & {"dunkel", "hell"} or t in a.nur]
    sizes = [s for s in SIZES if not set(a.nur) & set(SIZES) or s in a.nur]
    d = tempfile.mkdtemp(prefix="kontor-preview-")
    store = new_store(d)
    cfg = T.config_for_test(os.path.join(d, "Belege")); cfg.setdefault("ui", {})["language"] = a.lang
    store.save("config.json", cfg); store.save("state.json", dict(T.ALL_NEW))
    T.reset_mock(); T.patch_today()
    app = App(store, d, bridge_factory=T.MockBridge); app.do_run(False, True)
    TA.install(app, speech=True)
    books = accounting_files(app)
    TA.L.physical_ram = lambda: 32 * 2 ** 30          # the model list as on a MacBook with 32 GB
    srv = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(app))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    url = "http://127.0.0.1:%d/" % srv.server_address[1]
    try:
        with sync_playwright() as p:
            # date, month and number fields are the browser's own: in the pictures' language (they follow the browser's language --
            # LANGUAGE on Linux, --lang elsewhere --, what the page formats itself follows the context's locale)
            locale = "en-GB" if a.lang == "en" else "de-DE"
            b = p.chromium.launch(args=["--lang=" + locale], env=dict(os.environ, LANGUAGE=locale.replace("-", "_")))
            fctx = b.new_context(locale=locale, **SIZES["mac"])
            device_storage(fctx, {"kontor.lang": a.lang})
            first = fctx.new_page()
            first.goto(url)
            first.wait_for_selector("#login-pw")
            first.fill("#login-pw", "sehr-geheimes-passwort"); first.fill("#login-pw2", "sehr-geheimes-passwort"); first.click("#login-btn")
            first.wait_for_selector("#shell:not(.hidden)")
            cookies = fctx.cookies()
            for size in sizes:
                for theme in themes:
                    ctx = b.new_context(color_scheme="dark" if theme == "dunkel" else "light", locale=locale, **SIZES[size])
                    ctx.add_cookies(cookies)
                    device_storage(ctx, {"kontor.lang": a.lang, "kontor.theme": "light" if theme == "hell" else "dark",   # dark is the default
                                         "kontor.palette": a.palette})
                    pg = ctx.new_page()
                    for route in [{"#accounting/%d" % i: "#accounting/" + b for i, b in enumerate(books)}.get(r, r) for r in a.routes or PAGES]:
                        pg.goto(url + route); pg.wait_for_timeout(1500)
                        if a.js:
                            pg.evaluate("() => { %s }" % a.js); pg.wait_for_timeout(300)
                        name = "%s_%s_%s%s.png" % (route.strip("#").replace("/", "-") or "start", size, theme, "" if a.palette == "neutral" else "_" + a.palette)
                        pg.screenshot(path=os.path.join(a.out, name), full_page=not route.startswith("#help"))      # the help is too long for one image: its section in view
                        print(os.path.join(a.out, name))
                    ctx.close()
            b.close()
    finally:
        app.assistant_stop()
        srv.shutdown()


if __name__ == "__main__":
    main()
