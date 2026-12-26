"""The demo's prepared questions, answered without a model (examples.py): every figure in an answer is the one its page shows (worked out
here from the demo's own report), in both languages, on any day -- only in the demo, there with nothing of this Mac; in the browser asked by a
click, said to be examples, everything else refused kindly. In made-up worlds: test_data_worlds, check_examples."""
import json
import os
import random
import re
import sys
import tempfile
import shutil
import unittest
from datetime import date, timedelta
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))
__import__("program")  # the program's parts on the path (src/<area>/), also when run alone
import demo                                                  # noqa: E402
import examples                                              # noqa: E402
import fixtures as F                                         # noqa: E402
import i18n                                                  # noqa: E402
import service                                               # noqa: E402
import test_e2e as T                                         # noqa: E402


def text(r):
    return "\n".join(p["text"] for p in r["parts"] if p["k"] == "text")


def euros(s):
    """The amounts of a text, as whole numbers."""
    return [int(re.sub(r"[.,]", "", x).replace("−", "-").replace("+", "")) for x in re.findall(r"[−+]?\d[\d.,]*(?= €)", s)]


def world_app(t, day):
    """The demo's world on a day, in a Kontor of its own (as service.DemoApp makes it)."""
    d = tempfile.mkdtemp(prefix="kontor-ex-"); t.addCleanup(shutil.rmtree, d, True)
    store, w = F.new_store(d), demo.World(day)
    store.save("config.json", demo.config(w, {}, os.path.join(d, "Belege"))); store.save("state.json", w.state())
    app = service.App(store, d, bridge_factory=w.bridge)
    app.do_run(False, True); app.rebuild_report(wait=True)
    return app


class Answers(unittest.TestCase):
    def setUp(self):
        self.addCleanup(i18n.set_lang, i18n.lang()); i18n.set_lang("de")

    def check(self, app):
        """Every answer against the report's own figures."""
        ds = app.dataset(); names = {v: k for k, v in ds["area_names"].items()}
        b, a = ds["areas"][names["Privat"]], app.assistant
        cur = b["actual_until"]; closed = [m for m in b["months"] if m < cur][-12:]
        whole = lambda v: int(round(abs(v))) * (1 if v >= 0 else -1)
        for lang in ("de", "en"):
            i18n.set_lang(lang)
            got = {k: a.example(k) for k in examples.IDS}
            for k, r in got.items():
                self.assertTrue(text(r).strip(), k); self.assertNotRegex(text(r), r"\{\d|None|nan|s_ki_", k)
                json.dumps(r, allow_nan=False)
            sums = [b["cashflow"]["sums"].get(m) or {} for m in closed]
            change, now = sum(x.get("net_worth_delta") or 0 for x in sums), b["balance"]["net_worth"][cur]
            e = euros(text(got["wealth"]))
            self.assertEqual(e[:2], [whole(change), whole(now)])
            self.assertAlmostEqual(sum(e[2:]), change, delta=3)                             # what moved it adds up to it
            chart = next(p for p in got["wealth"]["parts"] if p["k"] == "chart")
            self.assertEqual(chart["series"][0]["values"], [round(b["balance"]["net_worth"][m], 2) for m in closed])
            year = [m for m in b["months"] if m[:4] == str(int(cur[:4]) - (cur[5:7] == "01"))]
            spent = -sum((b["cashflow"]["sums"].get(m) or {}).get("expenses") or 0 for m in year)
            if spent:
                e = euros(text(got["spent"]))
                self.assertEqual(e[0], whole(spent)); self.assertLessEqual(e[1], e[0] + 1)
            low = [(v["plan_figures"].get("lowest_cash") or {}).get("amount") for v in ds["areas"].values()]
            self.assertEqual(sorted(euros(x)[0] for x in text(got["low"]).split("\n")[4:]), sorted(whole(x) for x in low))
            self.assertEqual(euros(text(got["low"]))[0], min(whole(x) for x in low))
            due = a.t_get_deadlines({}, {})["deadlines"]
            self.assertEqual(text(got["due"]).count("\n- "), sum(1 for d in due if d.get("overdue")) + min(5, sum(1 for d in due if not d.get("overdue"))))
            y = next(x for x in ds["real_estate"][0]["years"] if x["year"] == int(cur[:4]))
            e = euros(text(got["property"]))
            self.assertAlmostEqual(sum(e[2:-1]), e[-1], delta=4); self.assertEqual(e[0], e[-1])          # rent, costs, reserve, interest, repayment: what is left
            self.assertEqual(e[:2], [whole(y["cashflow_pre_tax"]), whole(abs(y["remaining_debt"]))])
        self.assertIsNone(a.example("anything")); self.assertIsNone(a.example(["wealth"])); self.assertIsNone(a.example(None))

    def test_today(self):
        app = world_app(self, date.today()); self.addCleanup(app.assistant_stop)
        self.check(app)

    def test_random_days_of_the_demo(self):
        """The demo is made for the day it is opened: any day of the year, with other figures each time."""
        for seed in F.fuzz_seeds("test_random_days_of_the_demo", fixed_env="KONTOR_DEMO_SEEDS", fixed_default=3, found=[]):
            with self.subTest(seed=seed):
                rnd = random.Random(seed); day = date(2026, 1, 1) + timedelta(days=rnd.randrange(1500))

                class Day(date):
                    @classmethod
                    def today(cls):
                        return cls(day.year, day.month, day.day)
                with mock.patch.multiple("examples", date=Day), T_today(Day):
                    app = world_app(self, Day.today())
                    try:
                        self.check(app)
                    finally:
                        app.assistant_stop()


def T_today(day):
    """Every part's "today" set to a day."""
    class All:
        def __enter__(self):
            self.on = [mock.patch.object(m, "date", day) for n, m in list(sys.modules.items())
                       if getattr(m, "__file__", None) and os.sep + "src" + os.sep in m.__file__ and isinstance(getattr(m, "date", None), type) and issubclass(m.date, date)]
            [p.start() for p in self.on]

        def __exit__(self, *a):
            [p.stop() for p in self.on]
    return All()


class InTheDemo(T._AppBase):
    PW = T.DemoTests.PW
    _demo = T.DemoTests._demo

    def test_only_there_and_without_a_model(self):
        self.login(); self.assertEqual(self.call("/api/assistant/example?id=wealth")[0], 403)
        self.assertNotIn("examples", self.call("/api/assistant/status")[1])
        self.call("/api/lock", {}); self.csrf = None; self._demo(); self.addCleanup(self.app.demo_box.end)
        st = self.call("/api/assistant/status")[1]
        self.assertEqual((st["examples"], st["ready"], st["settings"]["enabled"], st["dictation"]), (list(examples.IDS), False, True, False))
        for k in examples.IDS:
            code, r = self.call("/api/assistant/example?id=" + k); self.assertEqual(code, 200, r); self.assertTrue(r["parts"])
        self.assertEqual(self.call("/api/assistant/example?id=x")[0], 404); self.assertEqual(self.call("/api/assistant/example")[0], 404)
        self.assertEqual(self.call("/api/assistant/ask", {"question": "Hallo"})[0], 400)          # no model is started for the demo
        self.assertEqual(self.call("/api/assistant/chats")[1]["chats"], [])


class Page(T._AppBase):
    PW = T.DemoTests.PW

    def test_on_the_page(self):
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            self.skipTest("playwright fehlt")
        self.login(); self.addCleanup(lambda: self.app.demo_box.end())
        with sync_playwright() as p:
            b = p.chromium.launch()
            for size, dark in (((1400, 900), "light"), ((390, 844), "dark")):
                pg = b.new_page(viewport={"width": size[0], "height": size[1]}, color_scheme=dark, device_scale_factor=2)
                errors = []; pg.on("pageerror", lambda e: errors.append(str(e)))
                pg.goto("http://127.0.0.1:%d/" % self.port); pg.wait_for_selector("#demo-btn", state="visible"); pg.click("#demo-btn")
                pg.fill("#login-pw", self.PW); pg.click("#login-btn"); T.wait_shell(pg); T.until(pg, "DEMO_PAGE && !!S.KONTEN.length && asOn()")
                pg.evaluate("asShow(true)"); pg.wait_for_selector("#as-body .as-sug")
                self.assertEqual(pg.locator("#as-body .as-sug").count(), len(examples.IDS))
                self.shot(pg, "ex-empty-%s.png" % dark)
                pg.locator("#as-body .as-sug").first.click(); pg.wait_for_selector("#as-body .as-t table")
                self.assertIn("Beispiel", pg.inner_text("#as-body .banner.info"))
                self.assertEqual(pg.locator("#as-body .as-sug").count(), len(examples.IDS) - 1)          # the others stay offered
                self.assertEqual(pg.locator("#as-body .as-chart, #as-body .as-ch").count() > 0, True)
                self.shot(pg, "ex-wealth-%s.png" % dark)
                pg.locator("#as-body .as-sug").nth(1).click(); T.until(pg, "document.querySelectorAll('#as-body .as-t table').length === 2")
                pg.fill("#as-in", "Was ist mit meinem Urlaub?"); pg.press("#as-in", "Enter")
                T.until(pg, "document.querySelector('#as-body').textContent.includes(t('ki_ex_nur'))")
                pg.fill("#as-in", pg.evaluate("t('ki_ask_due')")); pg.press("#as-in", "Enter")          # typed as offered: answered
                T.until(pg, "AS.msgs.some(m => m.ex === 'due' && m.parts.length)")
                self.shot(pg, "ex-more-%s.png" % dark)
                self.assertLessEqual(pg.evaluate("document.documentElement.scrollWidth - innerWidth"), 0)
                self.assertEqual(errors, []); pg.close()
            b.close()

    def shot(self, pg, name):
        if os.environ.get("KONTOR_SHOTS"):
            pg.wait_for_timeout(300); pg.screenshot(path=os.path.join(os.environ["KONTOR_SHOTS"], name))


if __name__ == "__main__":
    unittest.main()
