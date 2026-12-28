"""The page Buchhaltung and its requests: a file of a company loaded, checked, corrected, deleted -- through the service, in the demo, in a
backup, after a reset -- and by hand in the browser (tests/test_accounting.py holds what is read)."""
import base64
import json
import os
import random
import re
import sys
import time
import unittest
import urllib.parse
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
__import__("program")  # the program's parts on the path (src/<area>/), also when run alone
import accounting_worlds as W   # noqa: E402
import open_items               # noqa: E402
import pdf_tables as P          # noqa: E402
import service                  # noqa: E402
import test_warehouse as D       # noqa: E402
import test_e2e as T            # noqa: E402


def susa(month=10, seed=7, **how):
    """(rows, truth) of a made-up trial balance."""
    return W.trial_balance(W.Company(seed), month, random.Random(seed), **{"bal": "marked", "opening": "marked", **how})


def spoiled(rows, nth=4):
    """One balance of it not readable: (rows, its account)."""
    at = [i for i, x in enumerate(rows) if x and x[0] and x[0][0] == "a"][nth]
    return [[("t", "4?,00") if i == at and v and v[0] == "c" else v for v in x] for i, x in enumerate(rows)], rows[at][0][1]


def b64(data):
    return base64.b64encode(data).decode()


class ServiceTests(T._AppBase):
    PW = "sehr-geheimes-passwort"

    def setUp(self):
        super().setUp()
        self.login()
        self.run_and_wait()
        self.area = self.call("/api/accounting")[1]["areas"][0]["id"]

    def up(self, name, data, area=None, **more):
        return self.call("/api/accounting/upload", {"area": area or self.area, "name": name, "file": b64(data), **more})

    def test_loaded_checked_and_deleted(self):
        rows, truth = susa()
        bad, no = spoiled(rows)
        got = self.call("/api/accounting")[1]
        self.assertEqual((got["files"], got["local"], got["pdf"]), ([], True, service.reads_here()))
        names = {b["name"] for b in self.app.config["areas"] if b.get("kind") != "private"}
        self.assertEqual({a["name"] for a in got["areas"]}, names)                              # the companies, never the private area
        code, r = self.up("SuSa Oktober.csv", W.as_csv(bad))
        self.assertEqual((code, r["file"]["kind"], r["file"]["to"], len(r["file"]["unsure"])), (200, "susa", "2026-10", 1), r)
        fid, u = r["id"], r["file"]["unsure"][0]
        self.assertEqual((u["no"], u["v"], r["files"][0]["unsure"], r["files"][0]["diff"]), (no, None, 1, round(-truth[no] / 100, 2)))
        code, r = self.call("/api/accounting/update", {"id": fid, "fixes": {u["src"]: {"v": truth[no] / 100}}})
        self.assertEqual((code, r["files"][0]["unsure"], r["files"][0]["diff"], r["file"]["checks"]["diff"]), (200, 0, 0, 0))
        self.assertEqual({x["no"]: round(x["b"] * 100) for x in self.call("/api/accounting/file?id=" + fid)[1]["lines"]}, truth)
        code, data, head = self.call("/api/accounting/original?id=" + fid, raw=True)
        self.assertEqual((code, data, head["Content-Type"]), (200, W.as_csv(bad), "application/octet-stream"))
        self.assertIn("attachment", head["Content-Disposition"])
        self.assertEqual(self.up("Nochmal.csv", W.as_csv(bad))[0], 400)
        code, r = self.call("/api/accounting/delete", {"id": fid})
        self.assertEqual((code, r["files"]), (200, []))
        for path in ("/api/accounting/file?id=", "/api/accounting/original?id="):
            self.assertEqual(self.call(path + fid)[0], 404)
            self.assertEqual(self.call(path + "../config")[0], 404)
        self.assertEqual(self.call("/api/accounting/delete", {"id": fid})[0], 400)

    # -- the data warehouse (warehouse.py; what it reads and refuses: tests/test_warehouse.py) --------------------------------
    def warehouse_on(self, google):
        """Set up as at the Mac, with a stand-in for Google behind the reader."""
        self.app.warehouse_reader = google
        self.assertEqual(self.call("/api/warehouse", {"action": "key", "file": D.key_file()})[0], 200)
        code, r = self.call("/api/warehouse", {"action": "set", "settings": {"dataset": "kontor", "wait": 0, "on": True}})
        self.assertEqual((code, r["settings"]["on"], r["key"]), (200, True, D.SERVICE), r)

    def warehouse_fetch(self):
        code, r = self.call("/api/warehouse", {"action": "fetch"})
        self.assertEqual(code, 200, r)
        for _ in range(400):
            r = self.call("/api/warehouse")[1]
            if not r["busy"]:
                return r
            time.sleep(0.05)
        self.fail("the fetch does not end")

    def test_the_data_warehouse(self):
        """Off at first; the key goes in and never comes out; companies assigned, fetched, shown beside a file; a failure said; taken away again."""
        r = self.call("/api/warehouse")[1]
        self.assertEqual((r["settings"]["on"], r["key"], "last" in r), (False, "", False))
        self.assertEqual(self.call("/api/warehouse", {"action": "fetch"})[0], 400)
        self.assertFalse(self.app.warehouse_soon())
        for body in ({}, {"action": "drop"}, {"action": "key"}, {"action": "key", "file": "x"}, {"action": "set", "settings": []}, {"action": "set", "settings": {"dataset": "a.b"}}, {"action": "set", "settings": {"areas": {"nobody": "100"}}}, {"action": "set", "settings": {"on": True}}):
            self.assertEqual(self.call("/api/warehouse", body)[0], 400, body)
        y = service.date.today().year - 1
        data = D.world(months=["%d-%02d" % (y, m) for m in (10, 11, 12)])
        google = D.Google(data)
        with self.assertLogs("kontor", "INFO") as cm:
            self.warehouse_on(google)
            r = self.warehouse_fetch()
            self.assertEqual((r["companies"], r["last"]["error"], r["last"]["new"]), (["100", "Zweite GmbH", "fremd"], "", 0))
            self.assertEqual(self.call("/api/accounting")[1]["files"], [])          # (nothing assigned: nothing read)
            self.assertEqual(self.call("/api/warehouse", {"action": "set", "settings": {"areas": {self.area: "Zweite GmbH"}}})[0], 200)
            r = self.warehouse_fetch()
        self.assertEqual((r["last"]["new"], r["last"]["problems"]), (3, []))
        said = "\n".join(cm.output) + json.dumps(r) + json.dumps(self.call("/api/config")[1]) + json.dumps(self.call("/api/status")[1])
        for secret in ("PRIVATE KEY", "ya29", D._KEY["pem"].split("\n")[1]):
            self.assertNotIn(secret, said)
        for name in ("Zweite GmbH", "muster-dwh", "gserviceaccount"):
            self.assertNotIn(name, "\n".join(x for x in cm.output if "arehouse" in x))
        files = self.call("/api/accounting")[1]["files"]
        self.assertEqual([(f["to"], f["src"], f["diff"]) for f in files], [("%d-%02d" % (y, m), "dwh", 0) for m in (12, 11, 10)])
        self.assertEqual(self.call("/api/accounting/update", {"id": files[0]["id"], "kind": "bwa"})[0], 400)
        # a file for the same month counts, the difference is named, the user may choose otherwise
        rows = [list(x) for x in data[("Zweite GmbH", "%d-12" % y)]]
        rows[1][5], rows[1][8] = D.cents(round(float(rows[1][5]) * 100) + 123), D.cents(round(float(rows[1][8]) * 100) + 123)
        mine = self.up("SuSa Dezember.csv", D.W.as_file(rows, "%d-12" % y)["data"], kind="susa", **{"from": "%d-01" % y, "to": "%d-12" % y})[1]["id"]
        show = lambda: self.call("/api/accounting/statement?area=%s&to=%d-12" % (self.area, y))[1]["now"]
        now = show()
        self.assertEqual((now["id"], now["src"], now["apart"]["counts"], now["apart"]["n"], now["apart"]["lines"][0]["by"]), (mine, "", "file", 1, -1.23))
        self.assertEqual(self.call("/api/accounting/arrange", {"area": self.area, "first": "x"})[0], 400)
        self.assertEqual(self.call("/api/accounting/arrange", {"area": self.area, "first": "dwh"})[0], 200)
        now = show()
        self.assertEqual((now["src"], now["apart"]["counts"]), ("dwh", "warehouse"))
        # the bookings behind an account: held against the warehouse's own list, whichever counts; nothing of them kept or in the log
        ask = lambda **more: self.call("/api/warehouse", dict({"action": "bookings", "area": self.area, "no": "1200", "to": "%d-12" % y}, **more))
        for first in ("dwh", ""):
            self.assertEqual(self.call("/api/accounting/arrange", {"area": self.area, "first": first})[0], 200)
            show()
            with self.assertLogs("kontor", "INFO") as cm, mock.patch.object(type(self.app.store), "update", side_effect=AssertionError("kept")), mock.patch.object(type(self.app.store), "save_shared", side_effect=AssertionError("kept"), create=True):
                code, got = ask()
            self.assertEqual((code, got["bookings"]["off"], got["bookings"]["n"]), (200, 0, 4))
            self.assertNotIn("Miete", "\n".join(cm.output)); self.assertNotIn("1200", "\n".join(cm.output))
        google.extra = 3
        self.assertEqual(ask()[1]["bookings"]["off"], 0.03); google.extra = 0
        self.assertEqual((show()["bookings"], ask(no="9999")[1]["bookings"]["off"]), (True, 0))
        google.extra = 2                                 # an account the balances do not know, with bookings: named
        self.assertEqual((ask(no="9999")[1]["bookings"]["n"], ask(no="9999")[1]["bookings"]["off"]), (2, 0.02)); google.extra = 0
        with mock.patch.object(type(self.app.books), "entries", lambda s, f=type(self.app.books).entries: [x for x in f(s) if not x.get("src")]):
            self.assertEqual((ask()[1]["bookings"]["off"], ask()[1]["bookings"]["at"]), (None, ""))          # (no list to hold them against: said, not guessed)
        for wrong in ({"no": "12a"}, {"no": "0"}, {"no": 1200}, {"to": "%d-13" % y}, {"to": "%d-01" % y}, {"area": "x"}, {"area": None}):
            self.assertEqual(ask(**wrong)[0], 400, wrong)
        google.fail = {"query": {"ok": False, "error": "http", "status": 404, "said": ["notfound"]}}
        self.assertIn("kontor_buchungen", ask()[1]["error"]); google.fail = {}
        self.assertEqual(self.call("/api/accounting/arrange", {"area": self.area, "first": "dwh"})[0], 200)
        # the access taken back at Google: said, and everything stays
        google.fail = {"token": {"ok": False, "error": "http", "status": 400, "said": ["invalid_grant"]}}
        r = self.warehouse_fetch()
        self.assertEqual((r["last"]["error"], bool(r["last"]["done"]), len(self.call("/api/accounting")[1]["files"])), (service.tr("s_dwh_grant"), True, 4))
        # the backup knows neither key nor settings; taken away while a fetch runs: nothing more is written
        google.fail = {}
        data[("Zweite GmbH", "%d-11" % y)] = D.month_rows("Zweite GmbH", "%d-11" % y, random.Random(8))
        google.during = lambda: self.call("/api/warehouse", {"action": "forget"})
        before = self.call("/api/accounting")[1]["files"]
        self.call("/api/warehouse", {"action": "fetch"})
        for _ in range(200):
            if not self.app._warehouse_busy:
                break
            time.sleep(0.05)
        r = self.call("/api/warehouse")[1]
        self.assertEqual((r["key"], r["settings"]["on"], "last" in r, self.call("/api/accounting")[1]["files"]), ("", False, False, before))
        self.assertIsNone(self.app.store.load(D.W.KEY_FILE, None))

    def test_the_data_warehouse_when_something_is_off(self):
        """A disk that takes nothing: not asked again and again; an area no longer there: nothing read for it, and the others can still be assigned; one
        company Kontor's books refuse: the other is taken; another company assigned: the lists of the one before go at once."""
        y = service.date.today().year - 1
        data = D.world(months=["%d-%02d" % (y, m) for m in (10, 11, 12)])
        google = D.Google(data)
        self.warehouse_on(google)
        two = list(service.accounting_areas(self.app))[:2]
        self.assertEqual(len(two), 2)
        put = lambda areas: self.call("/api/warehouse", {"action": "set", "settings": {"areas": areas}})
        self.assertEqual(put({two[0]: "100", two[1]: "Zweite GmbH"})[0], 200)
        with mock.patch.object(self.app.store, "update", side_effect=OSError(28, "full")):
            self.assertTrue(self.app.warehouse_soon())
            for _ in range(200):
                if not self.app._warehouse_busy:
                    break
                time.sleep(0.02)
            self.assertFalse(self.app.warehouse_soon())
        self.assertEqual(google.asked, [])
        self.app._warehouse_rest = 0.0
        fetched = service.accounting.Books.fetched

        def refuses(books, files, of=None):
            if any(f["area"] == two[0] for f in files):
                raise service.accounting.Refused("Zu viel")
            return fetched(books, files, of)
        with mock.patch.object(service.accounting.Books, "fetched", refuses):
            r = self.warehouse_fetch()
        self.assertEqual((r["last"]["new"], r["last"]["error"], r["last"]["problems"]), (3, "", [{"company": "100", "text": "Zu viel"}]))
        # a company valued by its EBITDA: its value follows what was fetched, and only when something was
        with mock.patch.object(service.valuation, "chosen", lambda cfg: [{}]), mock.patch.object(service.valuation, "method", lambda c: "ebitda"), mock.patch.object(type(self.app), "request_rebuild") as again:
            r = self.warehouse_fetch()
            self.assertEqual(again.call_count, 1)
            self.warehouse_fetch()
            self.assertEqual(again.call_count, 1)
        self.assertEqual((r["last"]["new"], r["last"]["same"], r["last"]["problems"]), (3, 3, []))
        with mock.patch.object(service.mm_history, "AKTIV", mock.Mock(is_set=mock.Mock(side_effect=[False, False, True, True, True]))):
            r = self.warehouse_fetch()
        self.assertEqual(r["last"]["error"], service.tr("s_dwh_paused"))
        n = len(google.asked)
        some = dict(service.accounting_areas(self.app)); some.pop(two[1])
        with mock.patch.object(service, "accounting_areas", lambda app: some):
            data[("Zweite GmbH", "%d-12" % y)] = D.month_rows("Zweite GmbH", "%d-12" % y, random.Random(4))
            r = self.warehouse_fetch()
            self.assertEqual(r["last"]["new"], 0)
            self.assertFalse(any(q["google"] == "query" and "konto" in q["body"] and "@welche" in q["body"] for q in google.asked[n:]))
            self.assertEqual(put({two[0]: "fremd", two[1]: "Zweite GmbH"})[0], 200)
        self.assertEqual(self.call("/api/warehouse")[1]["settings"]["areas"], {two[0]: "fremd"})
        self.assertEqual({e["area"] for e in self.app.books.entries()}, {two[1]})
        self.assertEqual(self.warehouse_fetch()["last"]["new"], 3)

    def test_the_data_warehouse_only_at_the_mac_and_not_in_the_demo(self):
        self.assertIn("/api/warehouse", service.MAC_ONLY)
        self.assertIn("/api/warehouse", service.DEMO_NEVER)
        google = D.Google(D.world())
        self.warehouse_on(google)
        n = len(google.asked)
        with mock.patch.object(type(self.app), "DEMO", True):
            self.assertFalse(self.app.warehouse_soon(by_hand=True))
        with mock.patch.object(service.mm_history, "AKTIV", mock.Mock(is_set=lambda: True)):
            self.assertFalse(self.app.warehouse_soon(by_hand=True))
        self.assertFalse(self.app.warehouse_soon())      # (nothing assigned: the schedule does not ask)
        self.assertEqual(len(google.asked), n)

    def test_refused(self):
        data = W.as_csv(susa()[0])
        private = next(b["id"] for b in self.app.config["areas"] if b.get("kind") == "private")
        for body in ({"area": private}, {"area": "gibt-es-nicht"}, {"area": None}, {"area": 7}, {"file": "%%%"}, {"file": ""}, {"name": "x.exe"}, {"name": "x.pdf"}, {"kind": "sql"},
                     {"from": "2026-10", "to": "2026-01"}, {"to": 7}):
            code, r = self.call("/api/accounting/upload", {"area": self.area, "name": "SuSa.csv", "file": b64(data), **body})
            self.assertEqual((code, bool(r.get("error"))), (400, True), body)
        self.assertEqual(self.call("/api/accounting")[1]["files"], [])
        fid = self.up("SuSa.csv", data)[1]["id"]
        for body in ({"fixes": []}, {"fixes": "x"}, {"fixes": {"x": {"v": 1}}}, {"area": private}, {"kind": "x"}, {"kind": 1}, {"from": 1}):
            self.assertEqual(self.call("/api/accounting/update", {"id": fid, **body})[0], 400, body)
        self.assertEqual(self.call("/api/accounting/anders", {"id": fid})[0], 404)
        self.call("/api/lock", {}); self.csrf = None
        self.assertEqual((self.call("/api/accounting")[0], self.call("/api/accounting/original?id=" + fid)[0], self.up("SuSa.csv", data)[0]), (401, 401, 401))

    def test_the_statement_and_what_the_user_says(self):
        """The balance sheet out of the trial balance: of the month asked for, else the newest; the chart and an account's item as the user says,
        for this company alone, in the backup too; nonsense refused."""
        get = lambda area=None, to="": self.call("/api/accounting/statement?area=%s&to=%s" % (area or self.area, to))
        self.assertEqual((get()[0], "now" in get()[1], get()[1]["months"]), (200, False, []))
        co = W.Company(7)
        for m in (9, 10):
            self.up("SuSa %d.csv" % m, W.as_csv(susa(m)[0]))
        code, r = get()
        self.assertEqual((code, r["now"]["to"], [m["to"] for m in r["months"]], r["now"]["diff"], r["now"]["chart"], r["chart_set"]), (200, "2026-10", ["2026-10", "2026-09"], 0, "SKR03", ""))
        self.assertEqual(r["now"]["result"], round(-sum(v for k, v in co.balances(10).items() if k in W.RESULT) / 100, 2))
        self.assertEqual((get(to="2026-09")[1]["now"]["to"], get(to="1999-01")[1]["now"]["to"]), ("2026-09", "2026-10"))
        rent = next(a["v"] for a in r["now"]["accounts"]["other_expense"] if a["no"] == "4210")
        code, r2 = self.call("/api/accounting/arrange", {"area": self.area, "own": {"4210": "personnel"}, "to": "2026-10"})
        self.assertEqual((code, round(r2["now"]["posts"]["personnel"] - r["now"]["posts"]["personnel"], 2), r2["now"]["result"]), (200, rent, r["now"]["result"]))
        other = self.call("/api/accounting")[1]["areas"][1]["id"]
        self.up("SuSa 10.csv", W.as_csv(susa(10)[0]), other)
        self.assertEqual(get(other)[1]["now"]["posts"], r["now"]["posts"])
        code, enc = self.call("/api/backup", {"password": "sicherung-123"})
        self.call("/api/accounting/arrange", {"area": self.area, "own": {"4210": None}})
        self.assertEqual(get()[1]["now"], r["now"])
        self.assertEqual(self.call("/api/backup/restore", {"backup": enc, "password": "sicherung-123"})[0], 200)
        self.assertEqual(get()[1]["now"], r2["now"])
        private = next(b["id"] for b in self.app.config["areas"] if b.get("kind") == "private")
        for body in ({"area": private}, {"area": "x"}, {"chart": "SKR99"}, {"chart": 3}, {"own": []}, {"own": {"4210": "x"}}, {"own": {"../": "stock"}}, {"own": {"4210": 5}}, {"begins": 13}, {"begins": -1}, {"begins": "7"}, {"begins": True}, {"begins": 7.5}):
            self.assertEqual(self.call("/api/accounting/arrange", {"area": self.area, **body})[0], 400, body)
        self.assertEqual((get(private)[0], get("x")[0], get()[1]["now"]), (404, 404, r2["now"]))
        self.call("/api/lock", {}); self.csrf = None
        self.assertEqual((get()[0], self.call("/api/accounting/arrange", {"area": self.area, "chart": "SKR04"})[0]), (401, 401))

    def test_the_value_follows_the_files(self):
        """A company valued by its EBITDA: loaded, the files are its source at once -- in the page's figures and in the preview of the rule --, deleted
        the cash flow is again; a value the rule would book by another source than before waits with a note."""
        import copy
        cfg = copy.deepcopy(self.app.config)
        co = next(c for c in cfg["companies"] if c.get("participation"))
        self.area = str(co["area"])
        co["valuation"] = {"method": "ebitda", "multiples": [{"from_date": "", "factor": 5}]}
        self.app.save_config(cfg)
        ask = lambda: (self.app.rebuild_report(wait=True), self.call("/api/dataset")[1]["valuations"][self.area])[1]
        self.assertEqual(ask()["source"], "cashflow")
        old = W.Company(8, 2025)
        new, ids = W.Company(7, before=old), []
        for c, m in ((old, 10), (old, 12), (new, 10)):
            ids.append(self.up("SuSa %d-%d.csv" % (c.year, m), W.as_csv(W.trial_balance(c, m, random.Random(1), bal="signed", opening="signed")[0]))[1]["id"])
        d, year = ask(), self.call("/api/accounting/figures?area=" + self.area)[1]["now"]["year"]
        self.assertEqual((d["source"], d["period"]), ("books", [year["from"], year["to"]] if "from" in year else ["2025-11", "2026-10"]))
        self.assertEqual(next(x["amount"] for x in d["lines"] if x.get("lbl") == ["fw_l_ebitda"]), year["v"])
        pre = self.call("/api/rules/preview", {"config": cfg})[1]["values"][self.area]
        self.assertEqual((pre["source"], pre["value"], pre["lines"]), ("books", d["value"], d["lines"]))
        self.call("/api/accounting/delete", {"id": ids[0]})
        self.assertEqual((ask()["source"], ask()["period"]), ("books", ["2025-01", "2025-12"]))
        self.call("/api/accounting/delete", {"id": ids[1]})
        self.assertEqual(ask()["source"], "cashflow")

    def test_key_figures(self):
        """What the page gets: the newest month for the business year so far, else as asked; nonsense asked is the newest month, no other company's."""
        get = lambda area=None, **q: self.call("/api/accounting/figures?" + urllib.parse.urlencode({"area": area or self.area, **q}))
        self.assertEqual((get()[0], "now" in get()[1]), (200, False))
        old = W.Company(8, 2025)
        co = W.Company(7, before=old)
        how = dict(bal="signed", opening="signed")
        for c, m in ((old, 10), (old, 12), (co, 9), (co, 10)):
            self.up("SuSa %d-%d.csv" % (c.year, m), W.as_csv(W.trial_balance(c, m, random.Random(1), **how)[0]))
        now = get()[1]["now"]
        v = lambda c, a, b: (lambda x: round((x["operating"] + x["depreciation"]) / 100, 2))(c.bwa(a, b))
        self.assertEqual((now["to"], now["from"], now["span"], now["last"], now["months"]), ("2026-10", "2026-01", "year", "2025-10", ["2026-10", "2026-09", "2025-12", "2025-10"]))
        self.assertEqual((now["flows"]["ebitda"]["v"], now["flows"]["ebitda"]["prev"]["v"], now["year"]["v"]), (v(co, 1, 10), v(old, 1, 10), round(v(co, 1, 10) + v(old, 11, 12), 2)))
        month = get(span="month")[1]["now"]
        self.assertEqual((month["from"], month["flows"]["ebitda"]["v"], month["flows"]["ebitda"]["prev"], len(month["flows"]["ebitda"]["of"])), ("2026-10", v(co, 10, 10), None, 2))
        for q in (dict(to="1999-01"), dict(span="x"), dict(to="../x", span="[]")):
            self.assertEqual(get(**q)[1]["now"], now, q)
        self.assertEqual([get(a)[0] for a in ("x", next(b["id"] for b in self.app.config["areas"] if b.get("kind") == "private"))], [404, 404])
        source = self.app.books.ebitda(self.area)
        self.assertEqual((source["v"], source["from"], source["to"], source["ready"], source["assumed"], sorted(x["sign"] for x in source["files"])),
                         (round(100 * now["year"]["v"]), "2025-11", "2026-10", True, any(x["assumed"] for x in now["files"].values()), [-1, 1, 1]))
        self.assertIsNone(self.app.books.ebitda("x"))
        self.call("/api/lock", {}); self.csrf = None
        self.assertEqual(get()[0], 401)

    def test_open_items(self):
        """What the pages get of the lists of open items: the newest up to the month shown, held against the trial balance of the same day only, loaded,
        put right and deleted as every file."""
        get = lambda what, **q: self.call("/api/accounting/%s?" % what + urllib.parse.urlencode({"area": self.area, **q}))[1]
        month = "2026-10"
        opos = lambda day, v: ("OPOS-Liste Stand %s\nKonto;Name;Rechnung;Datum;Fällig;Betrag\n10000;Meier;RE-1;01.08.2026;01.09.2026;%s\n70000;Kohl;K-7;01.09.2026;30.11.2026;-20,00\n" % (day, v)).encode("utf-8")
        old = self.up("OPOS 09.csv", opos("30.09.2026", "90,00")); new = self.up("OPOS 10.csv", opos("31.10.2026", "200,00"))
        self.assertEqual((old[0], new[0]), (200, 200))
        self.up("SuSa.csv", "Summen- und Saldenliste 10.2026\nKonto;Bezeichnung;Saldo\n0800;Gezeichnetes Kapital;-330,00\n1200;Bank;150,00\n1400;Forderungen;205,00\n1600;Verbindlichkeiten;-25,00\n".encode("utf-8"))
        self.assertIsNone(get("statement", to=month)["items"]["customers"]["against"])          # (four accounts do not say which chart: no collective account to compare with)
        self.assertEqual(self.call("/api/accounting/arrange", {"area": self.area, "chart": "SKR03"})[0], 200)
        for what in ("statement", "beside"):
            got = get(what, to=month)["items"]
            self.assertEqual({w: (x["asof"], x["sum"], x["overdue"], x["against"]) for w, x in got.items()},
                             {"customers": ("2026-10-31", 200.0, 200.0, {**got["customers"]["against"], "of": "account", "items": 200.0, "books": 205.0, "by": -5.0}),
                              "suppliers": ("2026-10-31", 20.0, 0.0, {**got["suppliers"]["against"], "of": "account", "items": 20.0, "books": 25.0, "by": -5.0})}, what)
            self.assertEqual((got["customers"]["buckets"]["o60"], got["suppliers"]["buckets"]["soon"]), (200.0, 20.0))
        fid = next(e["id"] for e in self.app.books.listing() if e.get("asof") == "2026-10-31")
        self.assertEqual(self.call("/api/accounting/delete", {"id": fid})[0], 200)
        got = get("statement", to=month)["items"]
        self.assertEqual({w: (x["asof"], x["sum"], x["against"]) for w, x in got.items()}, {"customers": ("2026-09-30", 90.0, None), "suppliers": ("2026-09-30", 20.0, None)})          # (of another day: never compared)

    def test_beside_the_accounts(self):
        """What the pages Bilanz and Übersicht get: the newest trial balance beside the accounts of the area at the end of the same month, as the balance
        sheet has them there; a month still running, one before the figures and another company: unknown, never today's balance."""
        get = lambda area=None, **q: self.call("/api/accounting/beside?" + urllib.parse.urlencode({"area": area or self.area, **q}))
        self.assertEqual((get()[0], get()[1]), (200, {"area": self.area, "months": []}))
        ds = self.store.load("dataset.json")["areas"][self.area]
        month, running = ds["months"][-2], ds["months"][-1]
        co = W.Company(7, int(month[:4]))
        put = lambda m, c=co: self.up("SuSa %s.csv" % m, W.as_csv(W.trial_balance(c, int(m[5:]), random.Random(1), bal="signed", opening="signed")[0]))
        put(month)
        now = get()[1]["now"]
        self.assertEqual((now["to"], now["running"], now["accounts"], now["foreign"]), (month, False, ds["balance"]["net_worth"][month], 0))
        self.assertEqual(now["books"], round(-sum(v for k, v in co.balances(int(month[5:])).items() if k in ("capital", "carried", *W.RESULT)) / 100, 2))
        for k in ("books", "accounts", "apart"):
            self.assertEqual(round(sum(r[k] for r in now["rows"]), 2), now[k], k)
        self.assertEqual(round(now["books"] - now["accounts"], 2), now["apart"])
        self.assertEqual(sum(r["n"] for r in now["rows"]), len([r for r in ds["balance"]["rows"] if not r["group"]]))
        self.assertEqual(round(sum(now["equity"].values()), 2), now["books"])
        partners = [r for r in ds["balance"]["rows"] if r.get("owed_as") == "partner"]
        self.assertEqual(next((r["n"] for r in now["rows"] if r["key"] == "partners"), 0), len(partners))
        self.assertTrue(partners)
        put(running)
        got = get()[1]
        self.assertEqual((got["months"], got["now"]["to"], got["now"]["running"], got["now"]["accounts"], got["now"]["apart"]), ([running, month], running, True, None, None))
        self.assertEqual((get(to=month)[1]["now"], get(to="x")[1]["now"]), (now, got["now"]))
        early = "%d-01" % (int(ds["months"][0][:4]) - 1)
        put(early, W.Company(9, int(early[:4])))
        self.assertEqual([get(to=early)[1]["now"][k] for k in ("to", "running", "accounts")], [early, False, None])
        # a list of customers alone, loaded after it, hides nothing of the one that says something
        c, r = self.up("Kunden.csv", ("Summen- und Saldenliste Debitoren %s\nKonto;Bezeichnung;Saldo\n" % running + "".join("%d;Kunde %d;%d,00\n" % (10000 + i, i, 100 + i) for i in range(1, 9))).encode())
        self.assertEqual((c, get(to=month)[1]["now"]["accounts"]), (200, now["accounts"]), r)
        # a depot nobody knows a balance of that month: unknown, like everything without figures
        data = self.store.load("dataset.json")
        row = next(r for r in data["areas"][self.area]["balance"]["rows"] if not r["group"])
        row["kept_months"] = [month]
        self.store.save("dataset.json", data)
        got = get(to=month)[1]["now"]
        self.assertEqual((got["accounts"], got["running"], got["books"]), (None, False, now["books"]))
        self.store.save("dataset.json", {})
        got = get(to=month)[1]["now"]
        self.assertEqual((got["accounts"], got["running"], {r["accounts"] for r in got["rows"]}, got["books"]), (None, False, {None}, now["books"]))
        self.assertEqual([get(a)[0] for a in ("x", next(b["id"] for b in self.app.config["areas"] if b.get("kind") == "private"))], [404, 404])
        self.call("/api/lock", {}); self.csrf = None
        self.assertEqual(get()[0], 401)

    def test_pdf_and_the_wrong_company(self):
        rows, truth = susa()
        areas = self.call("/api/accounting")[1]["areas"]
        rows[0] = [("t", areas[1]["name"])]
        self.app.page_layout = lambda data: W.as_pages(rows).layout()
        code, r = self.up("SuSa.pdf", b"%PDF-1.7\nerfunden")
        self.assertEqual((code, r["files"][0]["other"], r["files"][0]["diff"]), (200, areas[1]["id"], 0), r)
        code, r = self.call("/api/accounting/update", {"id": r["id"], "area": areas[1]["id"]})
        self.assertNotIn("other", r["files"][0])
        del self.app.page_layout
        if not service.reads_here():                     # no helper here: said, nothing kept
            code, r = self.up("Zwei.pdf", b"%PDF-1.7\nzwei")
            self.assertEqual((code, len(self.call("/api/accounting")[1]["files"])), (400, 1), r)

    def test_nothing_in_the_log(self):
        rows, _ = susa()
        fid = self.up("Geheimer Name.csv", W.as_csv(rows))[1]["id"]
        self.call("/api/accounting/update", {"id": fid, "to": "2026-09"})
        self.up("Geheimer Name.csv", W.as_csv(rows))
        self.call("/api/accounting/delete", {"id": fid})
        with open(os.path.join(self.dir, "kontor.log"), encoding="utf-8") if os.path.exists(os.path.join(self.dir, "kontor.log")) else mock.mock_open(read_data="")() as f:
            said = f.read()
        self.assertNotIn("Geheimer", said)

    def test_backup_restore_reset(self):
        rows, truth = susa()
        fid = self.up("SuSa.csv", W.as_csv(rows))[1]["id"]
        before = self.call("/api/accounting")[1]["files"]
        code, enc = self.call("/api/backup", {"password": "sicherung-123"})
        self.assertEqual(code, 200)
        self.assertNotIn("files_left_out", enc)
        self.call("/api/accounting/delete", {"id": fid})
        code, r = self.call("/api/backup/restore", {"backup": enc, "password": "sicherung-123"})
        self.assertEqual((code, "Buchhaltung" in r["parts"]), (200, True), r)
        self.assertEqual(self.call("/api/accounting")[1]["files"], before)
        # a part of it that Kontor did not write: nothing of the backup is taken
        plain = service.backup_decrypt(enc, "sicherung-123")
        plain["accounting"]["files"][0]["entry"]["id"] = "../../../x"
        self.call("/api/accounting/delete", {"id": fid})
        self.assertEqual(self.call("/api/backup/restore", {"backup": plain})[0], 400)
        self.assertEqual(self.call("/api/accounting")[1]["files"], [])
        # a write that fails puts everything back
        parts = service.backup_parts(service.backup_decrypt(enc, "sicherung-123"))
        with mock.patch.object(self.app, "save_config", side_effect=[OSError("full"), None]):
            self.assertRaises(OSError, service.restore_backup, self.app, dict(service.backup_decrypt(enc, "sicherung-123")))
        self.assertEqual((len(parts["accounting"]["files"]), parts["accounting"]["areas"], self.app.books.entries(), [n for n in self.store.files() if n.startswith("accounting/")]), (1, {}, [], []))
        self.up("SuSa.csv", W.as_csv(rows))
        self.assertEqual(self.call("/api/reset", {"password": self.PW})[0], 200)
        self.assertEqual([n for n in self.store.files() if n.startswith("accounting")], [])

    def test_a_new_key_takes_them_along(self):
        rows, truth = susa()
        fid = self.up("SuSa.csv", W.as_csv(rows))[1]["id"]
        self.assertEqual(self.call("/api/key/renew", {"password": self.PW})[0], 200)
        self.assertEqual(len(self.call("/api/accounting/file?id=" + fid)[1]["lines"]), len(truth))
        self.assertEqual(self.call("/api/accounting/original?id=" + fid, raw=True)[1], W.as_csv(rows))

    def test_a_damaged_reading_is_made_anew(self):
        rows, truth = susa()
        fid = self.up("SuSa.csv", W.as_csv(rows))[1]["id"]
        p = os.path.join(self.dir, "accounting", fid + ".read.json.enc")
        with open(p, "r+b") as f:
            f.seek(40); f.write(b"\0" * 20)
        self.store._cache.clear()
        self.assertEqual(len(self.call("/api/accounting/file?id=" + fid)[1]["lines"]), len(truth))
        self.assertIsNotNone(service.REBUILT.fullmatch("accounting/%s.read.json" % fid))
        self.assertIsNone(service.REBUILT.fullmatch("accounting/%s.json" % fid))

    def test_in_the_demo(self):
        """Its own files, never the real ones; a PDF is not read there (no helper started)."""
        rows, _ = susa()
        fid = self.up("Echt.csv", W.as_csv(rows))[1]["id"]
        self.call("/api/lock", {}); self.csrf = None
        code, r = self.call("/api/login", {"password": self.PW, "demo": True})
        self.csrf = r["csrf"]
        got = self.call("/api/accounting")[1]
        self.assertNotIn(fid, {x["id"] for x in got["files"]})
        self.assertFalse(got["pdf"])
        self.assertEqual(self.call("/api/accounting/original?id=" + fid)[0], 404)
        area = got["areas"][0]["id"]
        self.assertEqual(self.up("SuSa.csv", W.as_csv(susa(9, 5)[0]), area)[0], 200)
        self.assertEqual(self.up("SuSa.pdf", b"%PDF-1.7\nx", area)[0], 400)
        self.assertEqual([x["id"] for x in self.app.books.entries()], [fid])
        self.app.demo_box.end()


class PageTests(unittest.TestCase):
    _page = T.PageFlowsBrowserTest._page

    @staticmethod
    def go(pg, where):
        pg.evaluate("location.hash = '%s'" % where)
        T.until(pg, "S.tab === 'accounting' && !document.querySelector('#main .loading') && SCROLL.key === '%s'" % (where[1:] if "/" in where else where[1:] + "/"))

    def test_a_trial_balance_by_hand(self):
        """Dropped on the page: Kontor goes to the line it could not read; the amount entered, debit and credit are equal; taken back and left out;
        the file listed, its period changed, deleted."""
        rows, truth = susa()
        bad, no = spoiled(rows)

        def check(pg, app, store, dialogs):
            text = lambda sel: pg.inner_text(sel)
            self.go(pg, "#accounting")
            with pg.expect_file_chooser() as fc:
                pg.click("#bu-pick")
            fc.value.set_files({"name": "SuSa Oktober.csv", "mimeType": "text/csv", "buffer": W.as_csv(bad)})
            pg.wait_for_selector(".bu-open tbody tr")
            self.assertRegex(pg.evaluate("location.hash"), r"^#accounting/[0-9a-f]{16}$")
            row = ".bu-open tbody tr"
            self.assertIn(no, text(row)); self.assertIn("4?,00", text(row))
            pg.click(row + " .bu-take")                    # nothing entered: said, nothing sent
            T.until(pg, "document.querySelector('#toast').textContent.includes('Betrag')")
            v = truth[no]
            pg.fill(row + " .bu-v", ("%.2f" % (abs(v) / 100)).replace(".", ","))
            pg.click(row + " .bu-take")                    # debit or credit is asked too, never assumed
            T.until(pg, "document.querySelector('#toast').textContent.includes('Soll')")
            pg.select_option(row + " .bu-sh", "-1" if v < 0 else "1")
            pg.click(row + " .bu-take")
            pg.wait_for_selector(row + " .bu-undo")
            fid = app.books.entries()[0]["id"]
            self.assertEqual({x["no"]: x["b"] for x in app.books.read(fid)["lines"]}, truth)
            self.assertEqual(pg.evaluate("document.querySelectorAll('[data-ex=\"accounting.checks\"] .neg').length"), 0)
            pg.click(row + " .bu-undo"); pg.wait_for_selector(row + " .bu-out")
            pg.click(row + " .bu-out"); pg.wait_for_selector(row + " .bu-undo")
            self.assertIn("weggelassen", text(row))
            pg.click("#main details summary")
            self.assertEqual(pg.evaluate("document.querySelectorAll('#main details tbody tr').length"), len(truth) - 1)
            pg.fill("#bu-to", "2026-09"); pg.dispatch_event("#bu-to", "change")
            T.until(pg, "document.querySelector('#bu-to').value === '2026-09' && document.querySelector('.bu-per').textContent.includes('von dir')")
            self.assertTrue(pg.evaluate("document.querySelector('#main details').open"))          # what is unfolded stays so
            with pg.expect_download() as dl:
                pg.click("#bu-orig")
            with open(dl.value.path(), "rb") as f:
                self.assertEqual((dl.value.suggested_filename, f.read()), ("SuSa Oktober.csv", W.as_csv(bad)))
            self.go(pg, "#accounting")
            self.assertIn("September 2026", text(".bu-t tbody"))
            pg.click(".bu-t a"); pg.wait_for_selector("#bu-del")
            pg.click("#bu-del")                             # the question declined: it stays
            T.quiet(pg)
            self.assertEqual((len(dialogs), len(app.books.entries())), (1, 1))
            pg.evaluate("window.confirm = () => true"); pg.click("#bu-del")
            T.until(pg, "location.hash === '#accounting' && !document.querySelector('.bu-t')")
            self.assertEqual(app.books.entries(), [])
        self._page(check)

    def test_sides_kinds_and_companies(self):
        """A list whose signs nobody explains: chosen once, all lines count. A scan's balances confirmed at once with the button held. A file no
        kind is recognised in: said, chosen. Another company's file: named, moved."""
        rows, truth = susa(bal="signed", turnover=False, opening="", sums=False)
        plain = [[v if i != 1 or not x[0] or x[0][0] != "a" else ("t", "Konto %s" % x[0][1]) for i, v in enumerate(x)] if x else x for x in rows]
        at = next(i for i, x in enumerate(rows) if x and x[0] and x[0][0] == "a")

        def check(pg, app, store, dialogs):
            areas = list(service.accounting_areas(app).items())
            say = lambda sel: re.sub(r"\s+", " ", pg.inner_text(sel))
            fid = app.books.add(areas[0][0], "Liste.csv", W.as_csv(plain))["id"]
            self.go(pg, "#accounting"); self.assertIn("Soll/Haben wählen", say(".bu-t"))
            self.go(pg, "#accounting/" + fid)
            self.assertEqual(pg.evaluate("document.querySelectorAll('.bu-open').length"), 0)          # not every line: the one question
            pg.select_option("#bu-side", "1")
            T.until(pg, "BU.file.lines.length === %d" % len(truth))
            self.assertEqual({x["no"]: x["b"] for x in app.books.read(fid)["lines"]}, truth)
            # recognised from a picture, one line lost: each balance to be confirmed -- all of them at once, held
            app.page_layout = lambda data: {**W.as_pages(rows[:at] + rows[at + 1:]).layout()}
            with mock.patch.object(P, "book", wraps=P.book) as book:
                book.side_effect = lambda layout, real=book._mock_wraps: dict(real(layout), how={"ocr": 1})
                scan = app.books.add(areas[0][0], "Scan.pdf", b"%PDF-1.7\nscan")["id"]
            self.go(pg, "#accounting/" + scan)
            n = pg.evaluate("document.querySelectorAll('.bu-take').length")
            self.assertGreater(n, 5)
            pg.click("#bu-all"); T.quiet(pg)               # a click alone does nothing
            self.assertEqual(app.books.of(scan)["said"].get("fixes") or {}, {})
            pg.hover("#bu-all"); pg.mouse.down(); T.until(pg, "document.querySelectorAll('.bu-undo').length === %d" % n); pg.mouse.up()
            self.assertEqual({k: v for k, v in truth.items() if v and k != rows[at][0][1]}, {x["no"]: x["b"] for x in app.books.read(scan)["lines"] if x["b"]})
            # neither kind nor figures recognised
            what = app.books.add(areas[0][0], "Notiz.csv", "Bitte beachten;am Montag;12\r\n".encode())["id"]
            self.go(pg, "#accounting"); self.assertIn("Art wählen", say(".bu-t"))
            self.go(pg, "#accounting/" + what)
            pg.select_option("#bu-kind", "bwa")
            T.until(pg, "document.querySelector('#main .note').textContent.includes('keine Zahlen')")
            # its period: an end before the start is said and not sent -- Kontor and the page keep what they had
            pg.fill("#bu-to", "2026-03"); pg.dispatch_event("#bu-to", "change"); T.until(pg, "BU.file.to === '2026-03'")
            pg.fill("#bu-from", "2026-02"); pg.dispatch_event("#bu-from", "change"); T.until(pg, "BU.file.from === '2026-02'")
            pg.fill("#bu-to", "2026-01"); pg.dispatch_event("#bu-to", "change")
            T.until(pg, "document.querySelector('#toast').textContent.includes('vor dem Beginn') && document.querySelector('#bu-to').value === '2026-03'")
            self.assertEqual([app.books.of(what)["said"].get(k) for k in ("from", "to")], ["2026-02", "2026-03"])
            # another company in the heading
            other = [[("t", areas[1][1])]] + susa(8, 3)[0][1:]
            wrong = app.books.add(areas[0][0], "SuSa August.csv", W.as_csv(other))["id"]
            self.go(pg, "#accounting"); self.assertIn("nennt " + areas[1][1], say(".bu-t"))
            self.go(pg, "#accounting/" + wrong)
            pg.select_option("#bu-area", areas[1][0])
            T.until(pg, "!document.querySelector('#bu-form .pill')")
            self.go(pg, "#accounting")                      # the list now shows the company it went to
            self.assertEqual((pg.evaluate("document.querySelector('#bu-ent').value"), pg.evaluate("document.querySelectorAll('.bu-t tbody tr').length")), (areas[1][0], 1))
        self._page(check)

    def test_an_income_statement_on_the_phone(self):
        """All its columns with their check; nothing wider than the page but the table itself."""
        rows, truth = W.income_statement(W.Company(7), 10, W.Company(8, 2025))
        wrong = [[("c", v[1] + 100) if x and x[0] and x[0][1] == "Personalkosten" and i == 1 else v for i, v in enumerate(x)] for x in rows]

        def check(pg, app, store, dialogs):
            area = next(iter(service.accounting_areas(app)))
            fid = app.books.add(area, "BWA.xlsx", W.as_excel(wrong))["id"]
            self.go(pg, "#accounting/" + fid)
            self.assertEqual(pg.evaluate("[...document.querySelectorAll('tr.total .pill')].map(p => p.classList[1]).join()"), "err,ok,ok,ok")
            self.assertLessEqual(pg.evaluate("document.documentElement.scrollWidth"), 390)
            self.go(pg, "#accounting")
            self.assertLessEqual(pg.evaluate("document.documentElement.scrollWidth"), 390)
            self.assertIn("1 Summe weicht ab", pg.inner_text(".bu-t"))          # (one of the periods does not add up: the file does not)
        self._page(check, phone=True)

    def test_which_column_and_which_sheet(self):
        """Two balances side by side, two sheets with the same accounts: one question, no figure until it is answered; what is entered for one
        line and not taken over yet stays there when another one is; a minus beside S and H is refused."""
        two = "Summen- und Saldenliste Oktober 2026\nKonto;Bezeichnung;Saldo A;Saldo B\n1200;Bank;5,00;7,00\n1400;Forderungen;4?,00;3?,00\n1600;Verbindlichkeiten;-1,0,0;2,0,0\n8400;Erlöse;-9,00;-10,00\n"
        sheet = lambda f: [[("t", "Konto"), ("t", "Bezeichnung"), ("t", "Saldo")], [("a", "1200"), ("t", "Bank"), ("c", 500 * f)], [("a", "1400"), ("t", "Forderungen"), ("c", 400 * f)], [("a", "8400"), ("t", "Erlöse"), ("c", -900 * f)]]

        def check(pg, app, store, dialogs):
            area = next(iter(service.accounting_areas(app)))
            fid = app.books.add(area, "SuSa.csv", two.encode("utf-8"))["id"]
            self.go(pg, "#accounting"); self.assertIn("Spalte wählen", pg.inner_text(".bu-t"))
            self.go(pg, "#accounting/" + fid)
            self.assertEqual(pg.evaluate("document.querySelectorAll('.bu-open, .bu-sums, #main details').length"), 0)
            self.assertIn("Saldo B · Bank 7,00 S", pg.inner_text("#bu-col"))
            col = next(c["id"] for c in app.books.read(fid)["which_columns"] if c["id"].startswith("1~"))
            pg.select_option("#bu-col", col)
            T.until(pg, "BU.file.columns_by === '" + col + "' && document.querySelectorAll('.bu-open tbody tr').length === 2")
            self.assertEqual(pg.evaluate("document.querySelector('#bu-col').value"), col)
            one, other = ".bu-open tbody tr:nth-child(1)", ".bu-open tbody tr:nth-child(2)"
            pg.fill(one + " .bu-v", "-3,00"); pg.select_option(one + " .bu-sh", "1"); pg.click(one + " .bu-take")
            T.until(pg, "document.querySelector('#toast').textContent.includes('ohne Minus')")
            self.assertEqual(app.books.of(fid)["said"]["fixes"], {"columns": col})
            pg.click(other + " .bu-out"); pg.wait_for_selector(other + " .bu-undo")
            self.assertEqual((pg.input_value(one + " .bu-v"), pg.input_value(one + " .bu-sh")), ("-3,00", "1"))          # (drawn anew: still there)
            pg.fill(one + " .bu-v", "3,00"); pg.click(one + " .bu-take"); pg.wait_for_selector(one + " .bu-undo")
            self.assertEqual({x["no"]: x["b"] for x in app.books.read(fid)["lines"]}, {"1200": 700, "1400": 300, "8400": -1000})
            book = app.books.add(area, "Listen 10-2026.xlsx", W.as_workbook([("Firma A", sheet(1), None), ("Firma B", sheet(2), None)]))["id"]
            self.go(pg, "#accounting"); self.assertIn("Blatt wählen", pg.inner_text(".bu-t"))
            self.go(pg, "#accounting/" + book)
            pg.select_option("#bu-sheet", "1")
            T.until(pg, "BU.file.lines.length === 3 && BU.file.lines[0].b === 10")
            teur = app.books.add(area, "SuSa TEUR.csv", ("Beträge in TEUR\n" + two).encode("utf-8"))["id"]
            self.go(pg, "#accounting/" + teur)
            self.assertIn("in TEUR", pg.inner_text("#main .note")); self.assertEqual(pg.evaluate("document.querySelectorAll('#bu-col').length"), 0)
        self._page(check)

    LIST = ("Summen- und Saldenliste Juli 2026\nKonto;Bezeichnung;Saldo;S/H\n0800;Gezeichnetes Kapital;25.000,00;H\n1200;Bank;18.500,00;S\n1400;Forderungen;7.900,00;S\n1576;Abziehbare Vorsteuer 19 %;300,00;S\n"
            "5900;Projekt Lager mit einem recht langen Namen;24.700,00;S\n8400;Erlöse 19 % USt;26.400,00;H\n")
    VALUES = "Wertenachweis\nKonto;Bezeichnung;31.07.2026\n1200;Bank;18.500,00\n1400;Forderungen;7.950,00\n8400;Erlöse;26.400,00\n"

    def test_the_balance_sheet_by_hand(self):
        """An account the chart leaves free: the difference is it, to the cent; its item chosen, both sides are equal. Another account moved and
        moved back; the chart chosen; another month; the statement of values beside it."""
        def check(pg, app, store, dialogs):
            area = next(iter(service.accounting_areas(app)))
            self.go(pg, "#accounting/statement"); self.assertIn("Noch keine SuSa", pg.inner_text("#main"))
            app.books.add(area, "SuSa Juni 2026.csv", self.LIST.replace("Juli", "Juni").encode("utf-8"))
            fid = app.books.add(area, "SuSa Juli 2026.csv", self.LIST.encode("utf-8"))["id"]
            app.books.add(area, "Wertenachweis.csv", self.VALUES.encode("utf-8"))
            self.go(pg, "#accounting"); pg.click(".tabs button[data-next='#accounting/statement']")
            pg.wait_for_selector(".bu-st")
            said = lambda: pg.evaluate("[...document.querySelectorAll('.bu-sums .v')].map(x => x.textContent.trim()).join('|')")
            self.assertEqual(said(), "26.700,00 €|51.400,00 €|−24.700,00 €|26.400,00 €")
            self.assertIn("1 Konto ohne Posten: −24.700,00 €", pg.inner_text(".bu-why"))
            self.assertIn("1 Konto anders als im Wertenachweis Wertenachweis.csv", pg.inner_text("[data-ex='accounting.proof'] summary"))
            self.assertIn("Projekt Lager", pg.inner_text(".bu-loose"))
            pg.select_option(".bu-loose select", "stock")
            T.until(pg, "!document.querySelector('.bu-loose') && !document.querySelector('.bu-why')")
            self.assertEqual(said(), "51.400,00 €|51.400,00 €|0,00 €|26.400,00 €")
            pg.click("[data-bo='stock']"); T.until(pg, "document.querySelectorAll('.bu-st tr.det').length === 1")
            self.assertIn("von dir", pg.inner_text(".bu-st tr.det"))
            self.assertEqual(pg.evaluate("document.activeElement.dataset.bo"), "stock")          # (the keyboard stays where it was)
            pg.click(".bu-move"); pg.wait_for_selector(".bu-st select.bu-item")
            self.assertEqual(pg.input_value(".bu-st select.bu-item"), "stock")
            pg.press(".bu-st select.bu-item", "Escape"); pg.wait_for_selector(".bu-move")
            pg.click(".bu-move"); pg.wait_for_selector(".bu-st select.bu-item"); pg.select_option(".bu-st select.bu-item", "")
            pg.wait_for_selector(".bu-loose")
            self.assertEqual(app.books.areas(), {})
            pg.select_option("#bu-to", "2026-06"); T.until(pg, "BU.st.now.to === '2026-06' && document.querySelector('#bu-to').value === '2026-06'")
            self.assertEqual(pg.evaluate("document.querySelectorAll('[data-ex=\"accounting.proof\"]').length"), 0)
            pg.select_option("#bu-to", "2026-07"); T.until(pg, "BU.st.now.to === '2026-07'")
            pg.select_option("#bu-chart", "SKR04"); T.until(pg, "BU.st.chart_set === 'SKR04' && document.querySelector('#bu-chart').value === 'SKR04'")
            self.assertEqual(app.books.areas(), {area: {"chart": "SKR04", "own": {}}})
            pg.select_option("#bu-chart", ""); T.until(pg, "BU.st.chart_set === '' && document.querySelectorAll('.bu-loose tr').length === 1")
            app.books.add(area, "SuSa August.csv", self.LIST.replace("Juli 2026", "01.08.2026 - 31.08.2026").encode("utf-8"))
            self.go(pg, "#accounting"); self.go(pg, "#accounting/statement")
            heads = "[...document.querySelectorAll('#main h2')].map(h => h.textContent.trim()).pop()"
            pg.select_option("#bu-to", "2026-08"); T.until(pg, "BU.st.now.to === '2026-08'")
            self.assertEqual(pg.evaluate(heads), "Gewinn- und Verlustrechnung Januar – August 2026")
            self.assertIn("Die Datei nennt August 2026.", pg.inner_text(".bu-why"))
            pg.select_option("#bu-begins", "7"); T.until(pg, "BU.st.begins === 7 && document.querySelector('#bu-begins').value === '7'")
            self.assertEqual((pg.evaluate(heads), app.books.areas()), ("Gewinn- und Verlustrechnung Juli – August 2026", {area: {"chart": "", "own": {}, "begins": 7}}))
            pg.select_option("#bu-begins", "0"); T.until(pg, "BU.st.begins === 0"); self.assertEqual(app.books.areas(), {})
            pg.select_option("#bu-to", "2026-07"); T.until(pg, "BU.st.now.to === '2026-07'")
            pg.click("[data-ex='accounting.source'] a"); T.until(pg, "S.sub === '%s'" % fid)
        self._page(check)

    def test_the_data_warehouse_by_hand(self):
        """Settings: key, project, switched on, fetched, a company assigned, fetched again; beside a file under Bilanz und GuV; a failure said; removed."""
        def check(pg, app, store, dialogs):
            area = next(iter(service.accounting_areas(app)))
            y = service.date.today().year - 1
            data = D.world(months=["%d-%02d" % (y, m) for m in (10, 11, 12)])
            google = app.warehouse_reader = D.Google(data)
            shot = lambda name: os.environ.get("KONTOR_SHOTS") and pg.screenshot(path=os.path.join(os.environ["KONTOR_SHOTS"], name + ".png"), full_page=True)
            pg.evaluate("location.hash = '#settings/warehouse'"); T.until(pg, "!!document.querySelector('#dwh-key')")
            self.assertTrue(pg.evaluate("document.querySelector('#dwh-on').disabled && !document.querySelector('#dwh-fetch')")); shot("1-empty")
            for name, text in (("falsch.json", "{}"), ("schluessel.json", D.key_file())):
                with pg.expect_file_chooser() as fc:
                    pg.click("#dwh-key")
                fc.value.set_files({"name": name, "mimeType": "application/json", "buffer": text.encode()})
                T.until(pg, "!!document.querySelector('%s')" % ("#dwh-err .banner" if text == "{}" else "#dwh-forget"))
            self.assertEqual((pg.inner_text(".dwh-mail"), pg.input_value("#dwh-project")), (D.SERVICE, "muster-dwh"))
            pg.fill("#dwh-dataset", "a.b"); pg.press("#dwh-dataset", "Tab"); T.until(pg, "document.querySelector('#dwh-err').textContent.includes('ungültig')")
            pg.fill("#dwh-dataset", "kontor"); pg.press("#dwh-dataset", "Tab"); T.until(pg, "document.querySelector('#dwh-on') && !document.querySelector('#dwh-on').disabled && !document.querySelector('#dwh-err .banner')")
            pg.check("#dwh-on"); T.until(pg, "!!document.querySelector('#dwh-wait')")
            pg.select_option("#dwh-wait", "0"); T.until(pg, "DWH.r.settings.wait === 0")
            pg.click("#dwh-fetch"); T.until(pg, "document.querySelectorAll('.dwh-area').length > 0 && !document.querySelector('#dwh-busy')")
            pg.select_option(".dwh-area[data-area='%s']" % area, "Zweite GmbH"); T.until(pg, "Object.keys(DWH.r.settings.areas).length === 1")
            pg.click("#dwh-fetch"); T.until(pg, "DWH.r.last && DWH.r.last.new === 3 && !document.querySelector('#dwh-busy')"); shot("2-fetched")
            rows = [list(x) for x in data[("Zweite GmbH", "%d-12" % y)]]
            rows[1][5], rows[1][8] = D.cents(round(float(rows[1][5]) * 100) + 123), D.cents(round(float(rows[1][8]) * 100) + 123)
            app.books.add(area, "SuSa Dezember.csv", D.W.as_file(rows, "%d-12" % y)["data"], kind="susa", lo="%d-01" % y, hi="%d-12" % y)
            self.go(pg, "#accounting"); self.assertEqual(pg.inner_text(".bu-t").count("abgerufen am"), 3); self.assertIn("ersetzt", pg.inner_text(".bu-t")); shot("3-files")
            self.go(pg, "#accounting/statement"); T.until(pg, "!!document.querySelector('#bu-first')")
            self.assertIn("1 Konto weicht", pg.inner_text(".bu-gap")); pg.click(".bu-gap summary"); self.assertIn("1,23", pg.inner_text(".bu-gap tbody")); shot("4-statement")
            pg.select_option("#bu-first", "dwh"); T.until(pg, "BU.st.now.src === 'dwh' && document.querySelector('#bu-first').value === 'dwh'")
            pg.evaluate("BU.open = new Set(Object.keys(BU.st.now.accounts)); route()"); pg.wait_for_selector(".bu-look[data-no='1200']")
            pg.click(".bu-look[data-no='1200']"); T.until(pg, "document.querySelectorAll('.bu-looked tbody tr').length === 4"); shot("4-bookings")
            self.assertIn("Januar – Dezember %d: 4 Buchungen" % y, pg.inner_text(".bu-looked")); self.assertIn("genau die Veränderung", pg.inner_text(".bu-looked")); self.assertIn("Müller <b> Miete", pg.inner_text(".bu-looked"))
            self.assertEqual(pg.evaluate("document.activeElement.dataset.no + document.activeElement.getAttribute('aria-expanded')"), "1200true")
            # never the assistant's: not its page, not a right click, not a column; gone with the lock although the page stays, and with the page
            self.assertEqual(pg.evaluate("""() => { const c = document.querySelector('.bu-looked tbody td:nth-child(4)'), had = AS.st; AS.st = {settings: {rights: {page: true}}}; const p = asPage().text; AS.st = had;
                return [p.includes('Bilanzsumme'), p.includes('Miete'), !!refFind({target: c, clientX: 0, clientY: 0}), JSON.stringify(refCell(document.querySelector('.bu-st thead th'))).includes('Miete'), c.getClientRects().length] }"""), [True, False, False, False, 1])
            pg.click(".bu-look[data-no='1200']"); T.until(pg, "!document.querySelector('.bu-looked')")
            pg.click(".bu-look[data-no='1200']"); T.until(pg, "document.querySelectorAll('.bu-looked tbody tr').length === 4")
            self.go(pg, "#accounting"); self.go(pg, "#accounting/statement"); T.until(pg, "!!document.querySelector('.bu-look')"); self.assertEqual(pg.evaluate("[BU.look, document.querySelectorAll('.bu-looked').length]"), [None, 0])
            google.fail = {"query": {"ok": False, "error": "http", "status": 404, "said": ["notfound"]}}
            pg.click(".bu-look[data-no='1200']"); T.until(pg, "!!document.querySelector('.bu-looked .neg')"); self.assertIn("kontor_buchungen", pg.inner_text(".bu-looked"))
            google.fail = {"token": {"ok": False, "error": "http", "status": 400, "said": ["invalid_grant"]}}
            pg.evaluate("location.hash = '#settings/warehouse'"); T.until(pg, "!!document.querySelector('#dwh-fetch')"); pg.click("#dwh-fetch")
            T.until(pg, "document.querySelector('[data-ex=\\'settings.warehouse.last\\']').textContent.includes('lehnt den Schlüssel ab')"); shot("5-failed")
            self.assertIn("Zuletzt gelungen", pg.inner_text("[data-ex='settings.warehouse.last']"))
            pg.click("#dwh-forget"); self.assertIn("Schlüssel", dialogs[-1]); self.assertEqual(pg.inner_text(".dwh-mail"), D.SERVICE)          # (answered "no")
            # locked while something typed keeps the page: the bookings go all the same
            google.fail = {}; self.go(pg, "#accounting/statement"); pg.wait_for_selector(".bu-look[data-no='1200']"); pg.click(".bu-look[data-no='1200']"); T.until(pg, "document.querySelectorAll('.bu-looked tbody tr').length === 4")
            self.assertEqual(pg.evaluate("() => { const was = AS.memNew; AS.memNew = 'x'; const keeps = lockKeeps(); lockWipe(); AS.memNew = was; return [keeps, BU.look, document.querySelectorAll('.bu-looked').length, !!document.querySelector('.bu-st')]; }"), [True, None, 0, True])
            pg.evaluate("WIPE.kept = null; location.hash = '#settings/warehouse'"); T.until(pg, "!!document.querySelector('#dwh-forget')")
            pg.evaluate("window.confirm = () => true"); pg.click("#dwh-forget"); T.until(pg, "!!document.querySelector('#dwh-key')"); self.assertEqual(pg.input_value("#dwh-dataset"), "")
        self._page(check)

    def test_file_or_warehouse_on_the_phone(self):
        def check(pg, app, store, dialogs):
            area = next(iter(service.accounting_areas(app)))
            data = D.world(months=["2026-05"])
            one = D.W.as_file(data[("100", "2026-05")], "2026-05")
            app.books.fetched([dict(one, area=area, to="2026-05", mark="1:1")])
            app.books.add(area, "SuSa Mai.csv", D.W.as_file(data[("Zweite GmbH", "2026-05")], "2026-05")["data"], kind="susa", lo="2026-01", hi="2026-05")
            self.go(pg, "#accounting/statement"); T.until(pg, "!!document.querySelector('#bu-first')")
            self.assertLessEqual(pg.evaluate("document.documentElement.scrollWidth"), 390)
            if os.environ.get("KONTOR_SHOTS"):
                pg.emulate_media(color_scheme="dark"); pg.screenshot(path=os.path.join(os.environ["KONTOR_SHOTS"], "6-phone.png"), full_page=True)
        self._page(check, phone=True)

    def test_the_balance_sheet_on_the_phone(self):
        """Every item open, an account being moved: nothing wider than the page; locked, nothing of it stays."""
        def check(pg, app, store, dialogs):
            area = next(iter(service.accounting_areas(app)))
            app.books.add(area, "SuSa Juli 2026.csv", self.LIST.encode("utf-8")); app.books.add(area, "Wertenachweis.csv", self.VALUES.encode("utf-8"))
            self.go(pg, "#accounting/statement")
            pg.evaluate("document.querySelectorAll('#main details').forEach(d => d.open = true); BU.open = new Set(Object.keys(BU.st.now.accounts)); BU.move = '1400'; route()")
            pg.wait_for_selector(".bu-st select.bu-item")
            self.assertGreater(pg.evaluate("document.querySelectorAll('.bu-st tr.det').length"), 4)
            self.assertLessEqual(pg.evaluate("document.documentElement.scrollWidth"), 390)
            self.assertEqual(pg.evaluate("[...document.querySelectorAll('#main .wrap')].filter(w => w.scrollWidth > w.clientWidth + 1).map(w => w.dataset.ex || w.parentElement.dataset.ex).join()"), "")
            pg.evaluate("lockNow()"); pg.wait_for_selector("#login-pw", state="visible")
            self.assertEqual(pg.evaluate("[BU.st, BU.r, BU.open.size, BU.move, BU.to]"), [None, None, 0, "", ""])
        self._page(check, phone=True)

    def test_key_figures_on_the_page(self):
        """The figures of a company: none without files; what stands there is what the files say, unfolded its parts and files; the month alone; a gap
        is "–", and what is still open is named. On the phone nothing is wider than the page; locked, nothing of it stays."""
        def check(pg, app, store, dialogs):
            area = next(iter(service.accounting_areas(app)))
            self.go(pg, "#accounting/figures"); self.assertIn("Noch keine SuSa oder BWA", pg.inner_text("#main"))
            text = "Summen- und Saldenliste %s\nKonto;Bezeichnung;Saldo\n0800;Gezeichnetes Kapital;-100,00\n1200;Bank;%s\n4120;Gehälter;%s\n8400;Erlöse 19 %% USt;%s\n"
            ids = [app.books.add(area, "SuSa %s.csv" % a, (text % (a, *v)).encode("utf-8"))["id"] for a, v in (("September 2026", ("400,00", "200,00", "-500,00")), ("Oktober 2026", ("480,00", "220,00", "-600,00")))]
            self.go(pg, "#accounting"); pg.click(".tabs button[data-next='#accounting/figures']"); pg.wait_for_selector(".bu-fig")
            row = lambda k: pg.evaluate("k => [...document.querySelector(`[data-bo='f:${k}']`).closest('tr').cells].slice(1).map(c => c.textContent.trim()).join('|')", k)
            self.assertEqual([row(k) for k in ("revenue", "ebitda", "liquidity")], ["600,00|–|–", "380,00|–|–", "480,00|–|–"])
            self.assertIn("Beginn des Geschäftsjahres angenommen: Januar 2026", pg.inner_text(".bu-why"))
            pg.click("[data-bo='f:ebitda']"); T.until(pg, "document.querySelectorAll('.bu-fig tr.det').length === 3")
            self.assertEqual(pg.evaluate("[...document.querySelectorAll('.bu-fig tr.det')].map(r => r.textContent.trim()).join('|')"), "Rohertrag600,00|Personalaufwand\u2212220,00|Quelle: SuSa Januar – Oktober 2026")
            pg.select_option("#bu-span", "month"); T.until(pg, "document.querySelector('.bu-fig th.num').textContent === 'Oktober 2026'")
            self.assertEqual([row(k) for k in ("revenue", "ebitda", "liquidity")], ["100,00|–|–", "80,00|–|–", "480,00|–|–"])
            self.assertIn("SuSa Januar – Oktober 2026 − SuSa Januar – September 2026", pg.inner_text(".bu-fig"))
            pg.select_option("#bu-span", "12"); T.until(pg, "document.querySelector('.bu-fig th.num').textContent === 'November 2025 – Oktober 2026'")
            self.assertEqual((row("revenue"), pg.is_disabled("[data-bo='f:revenue']")), ("–|–|–", True))
            # when the business year begins, said here as well: no longer assumed, and it is this company's
            self.assertEqual(pg.inner_text("#bu-begins option:checked"), "Automatisch: Januar")
            pg.select_option("#bu-begins", "1"); T.until(pg, "BU.st.begins === 1 && document.querySelector('#bu-begins').value === '1'")
            self.assertEqual((app.books.areas()[area]["begins"], "angenommen" in pg.inner_text("#main")), (1, False))
            pg.select_option("#bu-span", "month"); T.until(pg, "document.querySelectorAll('.bu-fig tr.det').length === 3")
            self.assertLessEqual(pg.evaluate("document.documentElement.scrollWidth"), 390)
            self.assertEqual(pg.evaluate("[...document.querySelectorAll('#main .wrap')].filter(w => w.scrollWidth > w.clientWidth + 1).length"), 0)
            pg.click(".bu-fig tr.det a"); T.until(pg, "S.sub === '%s'" % ids[1])
            pg.evaluate("lockNow()"); pg.wait_for_selector("#login-pw", state="visible")
            self.assertEqual(pg.evaluate("[BU.r, BU.open.size, BU.span]"), [None, 0, "year"])
        self._page(check, phone=True)

    def test_open_items_on_the_pages(self):
        """A list of open items: its own page (every item, its sums), then Übersicht and Bilanz of the company with what is overdue on the day of the list, held
        against the trial balance of that day. Names from the file stay text. On the phone nothing is wider than the page; gone with the file, and when locked."""
        def check(pg, app, store, dialogs):
            areas = service.accounting_areas(app)
            area, other = list(areas)[:2]
            m = store.load("dataset.json")["areas"][area]["months"][-2]
            last = open_items.last_day(m)
            day = "%s.%s.%s" % (last[8:], last[5:7], last[:4])
            text = ("OPOS-Liste Stand %s\nKonto;Name;Rechnung;Datum;Fällig;Betrag\n10000;<b>Meier</b>;RE-1;01.%s.%s;05.%s.%s;150,00\n10001;Huber;RE-2;01.%s.%s;;50,00\n70000;Kohl;K-7;01.%s.%s;%s;-20,00\n"
                    % ((day,) + (m[5:], m[:4]) * 4 + (day,)))
            fid = app.books.add(area, "OPOS.csv", text.encode("utf-8"))["id"]
            app.books.add(area, "SuSa.csv", ("Summen- und Saldenliste %s.%s\nKonto;Bezeichnung;Saldo\n0800;Gezeichnetes Kapital;-325,00\n1200;Bank;150,00\n1400;Forderungen;200,00\n1600;Verbindlichkeiten;-25,00\n" % (m[5:], m[:4])).encode("utf-8"))

            def show(a, page):
                for hash_ in ("#tax", page):             # (away and there again: drawn anew for this area)
                    pg.evaluate("([a, h]) => { S.area = a; BU.ent = a; location.hash = h; }", [a, hash_])
                    T.until(pg, "S.tab === '%s' && !document.querySelector('#main .loading') && SCROLL.key.startsWith('%s/')" % ((hash_[1:].split("/")[0],) * 2))
            show(area, "#accounting/" + fid); pg.wait_for_selector("[data-ex='accounting.lines']"); pg.evaluate("document.querySelectorAll('#main details').forEach(d => { d.open = true; })")
            said = pg.inner_text("#main")
            self.assertTrue(all(x in said for x in ("<b>Meier</b>", "RE-2", "K-7", "150,00")), said); self.assertLessEqual(pg.evaluate("document.documentElement.scrollWidth"), 390)
            for page in ("#balance", "#overview"):
                show(area, page); pg.wait_for_selector("[data-ex='%s.items']" % page[1:])
                said = pg.inner_text("[data-ex='%s.items']" % page[1:])
                self.assertIn("200", said); self.assertIn("150", said); self.assertIn("20", said)
                self.assertLessEqual(pg.evaluate("document.documentElement.scrollWidth"), 390)
            for a in (other, next(b["id"] for b in app.config["areas"] if b.get("kind") == "private")):
                show(a, "#overview"); self.assertEqual(pg.query_selector_all("[data-ex='overview.items']"), [], a)
            app.books.remove(fid); show(area, "#balance"); self.assertEqual(pg.query_selector_all("[data-ex='balance.items']"), [])
            self.assertEqual(dialogs, [])
        self._page(check, phone=True)

    def test_beside_the_accounts_on_the_pages(self):
        """Bilanz and Übersicht of a company: nothing without a trial balance; with one, what the service says, and gone again with the file. The other
        company's and the private pages say nothing of it. On the phone nothing is wider than the page; locked, nothing of it stays."""
        def check(pg, app, store, dialogs):
            areas = service.accounting_areas(app)
            area, other = list(areas)[:2]
            ds = store.load("dataset.json")["areas"][area]

            def show(a, page):
                for hash_ in ("#tax", page):             # (away and there again: drawn anew for this area)
                    pg.evaluate("([a, h]) => { S.area = a; location.hash = h; }", [a, hash_])
                    T.until(pg, "S.tab === '%s' && !document.querySelector('#main .loading') && SCROLL.key.startsWith('%s/')" % (hash_[1:], hash_[1:]))
            show(area, "#balance"); self.assertEqual(pg.query_selector_all("#bu-beside"), [])
            m = ds["months"][-2]
            text = "Summen- und Saldenliste %s.%s\nKonto;Bezeichnung;Saldo\n0800;Gezeichnetes Kapital;-100,00\n0860;Gewinnvortrag;-250,00\n0970;Sonstige Rückstellungen;-50,00\n1200;Bank;150,00\n1400;Forderungen;200,00\n3980;Bestand Waren;75,00\n1600;Verbindlichkeiten;-25,00\n"
            fid = app.books.add(area, "SuSa.csv", (text % (m[5:], m[:4])).encode("utf-8"))["id"]
            self.go(pg, "#accounting"); show(area, "#balance"); pg.wait_for_selector("#bu-beside")
            got = service.accounting_beside(app, area)["now"]
            said = pg.evaluate("[...document.querySelectorAll('.bu-bes tbody tr')].map(r => [...r.cells].map(c => c.textContent.trim()).join('|'))")
            self.assertIn("Vorräte (Ware)|75,00||75,00", said); self.assertIn("Verbindlichkeiten|−25,00||−25,00", said); self.assertIn("Gewinn- oder Verlustvortrag|250,00||", said)
            self.assertEqual(next(x for x in said if x.startswith("Eigenkapital, ")), "Eigenkapital, Nettovermögen|" + pg.evaluate("v => v.map(x => F(x)).join('|')", [got["books"], got["accounts"], got["apart"]]))
            self.assertEqual((got["books"], got["accounts"]), (350, ds["balance"]["net_worth"][m]))
            self.assertLessEqual(pg.evaluate("document.documentElement.scrollWidth"), 390)
            show(area, "#overview"); pg.wait_for_selector(".ov-books")
            self.assertEqual(pg.evaluate("[...document.querySelectorAll('.ov-books-l > div')].map(d => d.innerText.split('\\n').map(x => x.trim()).join(' ')).join('|')"),
                             "Vorräte (Ware) 75 €|Forderungen 200 €|Rückstellungen −50 €|Verbindlichkeiten −25 €|Gewinn- oder Verlustvortrag 250 €|Eigenkapital laut Buchhaltung 350 €")
            for a in (other, next(b["id"] for b in app.config["areas"] if b.get("kind") == "private")):
                show(a, "#overview"); self.assertEqual(pg.query_selector_all(".ov-books"), [], a)
            show(area, "#overview"); pg.click(".ov-books a"); T.until(pg, "S.sub === '%s'" % fid)
            app.books.remove(fid); show(area, "#balance"); self.assertEqual(pg.query_selector_all("#bu-beside"), [])
            pg.evaluate("lockNow()"); pg.wait_for_selector("#login-pw", state="visible")
            self.assertEqual(pg.evaluate("BU.beside"), None)
        self._page(check, phone=True)

    def test_everything_there_is_explained(self):
        """What the tour of all pages asks (tests/test_tour.py, only on GitHub, and without a file of a company): every control has a tooltip or a "?",
        every figure and table lies in a place docs/ui describes, all has a name and is reached by the keyboard -- on the pages of the
        books and where they stand beside the accounts, before a file is there and with some, everything unfolded."""
        import test_tour as TT
        known = TT.described()

        def check(pg, app, store, dialogs):
            area = next(iter(service.accounting_areas(app)))
            wrong = []

            def look(hash_, when):
                pg.evaluate("([a, h]) => { S.area = a; BU.ent = a; location.hash = h; }", [area, "#log"])
                T.until(pg, "S.tab === 'log' && !document.querySelector('#main .loading')")
                pg.evaluate("h => { location.hash = h; }", hash_)
                T.until(pg, "S.tab === '%s' && !document.querySelector('#main .loading') && SCROLL.key.startsWith('%s/')" % ((hash_[1:].split("/")[0],) * 2))
                pg.evaluate("document.querySelectorAll('#main details').forEach(d => { d.open = true; })")
                ex = pg.evaluate(TT.EXPLAINED, [known, "#main"])
                got = {"ohne Tooltip oder „?“": ex["unexplained"], "Zahl nicht beschrieben": ex["numbers"], "Stelle nicht beschrieben": pg.evaluate(TT.PLACES, known),
                       "ohne Namen": pg.evaluate(TT.NAMED), "nicht mit der Tastatur": pg.evaluate(TT.KEYS)}
                wrong.extend("%s, %s: %s: %s" % (hash_, when, k, x) for k, v in got.items() for x in v)
            pages = ["#accounting", "#accounting/statement", "#accounting/figures", "#balance", "#overview"]
            for h in pages:
                look(h, "keine Datei")
            bad, _ = spoiled(susa(10)[0])
            # one with a line nobody could read, the same month a year before, an income statement
            ids = [app.books.add(area, n, d)["id"] for n, d in (("SuSa.csv", W.as_csv(bad)), ("Davor.csv", W.as_csv(susa(9)[0])), ("BWA.csv", W.as_csv(W.income_statement(W.Company(7), 10)[0])),
                                                                    ("OPOS.csv", "OPOS-Liste Stand 31.10.2026\nKonto;Name;Rechnung;Datum;Fällig;Betrag\n10000;Meier;1;01.10.2026;05.10.2026;150,00\n70000;Kohl;2;01.10.2026;;-20,00\n70001;Beck;3;01.10.2026;32.10.2026;-2?,00\n".encode("utf-8")))]
            for h in pages + ["#accounting/" + i for i in ids]:
                look(h, "mit Dateien")
            # ... and a list that does not balance, with an account of no item
            app.books.add(area, "Offen.csv", "Summen- und Saldenliste Dezember 2026\nKonto;Bezeichnung;Saldo\n0800;Gezeichnetes Kapital;-100,00\n1200;Bank;60,00\n6789;Eigenes Konto;30,00\n".encode("utf-8"))
            look("#accounting/statement", "mit Abweichung"); self.assertEqual(len(pg.query_selector_all(".bu-loose")), 1)
            pg.evaluate("BU.open = new Set(['revenue', 'gross', 'ebitda', 'liquidity', 'working_capital', 'net_debt'].map(k => 'f:' + k))"); look("#accounting/figures", "aufgeklappt")
            self.assertGreater(len(pg.query_selector_all(".bu-fig tr.det")), 6)
            self.assertEqual(wrong, [], "\n".join(wrong))
        self._page(check)

    def test_a_file_on_its_way_when_it_locks(self):
        """Locked while a file is being loaded: no name of it stands over the sign-in, the ones after it are not sent."""
        rows, _ = susa()

        def check(pg, app, store, dialogs):
            self.go(pg, "#accounting")
            pg.evaluate("""() => { const real = window.fetch; window.SENT = 0;
              window.fetch = (u, o) => String(u).includes('/api/accounting/upload') ? new Promise(res => { window.SENT++; window.LATE = () => res(new Response('{"error":"Geheim.csv"}', {status: 400, headers: {'Content-Type': 'application/json'}})); }) : real(u, o); }""")
            with pg.expect_file_chooser() as fc:
                pg.click("#bu-pick")
            fc.value.set_files([{"name": "Geheim %d.csv" % i, "mimeType": "text/csv", "buffer": W.as_csv(rows)} for i in range(3)])
            T.until(pg, "window.SENT === 1")
            pg.evaluate("lockNow()")
            pg.wait_for_selector("#login-pw", state="visible")
            pg.evaluate("window.LATE(); new Promise(r => setTimeout(r, 500))")          # (the answer that comes too late, and time to say something)
            self.assertEqual((pg.evaluate("window.SENT"), pg.evaluate("!document.querySelector('#toast').classList.contains('hidden') && document.querySelector('#toast').textContent.includes('Geheim')")), (1, False))
        self._page(check)

    def test_whose_books_the_assistant_is_asked_about(self):
        """Another company picked on the page than the area chosen above: a question without a name is about the one on screen."""
        def check(pg, app, store, dialogs):
            one, two = list(service.accounting_areas(app))[:2]
            pg.evaluate("a => { S.area = a; }", one)
            self.go(pg, "#accounting/figures"); pg.select_option("#bu-ent", two); T.until(pg, "BU.st && BU.st.area === '%s'" % two)
            self.assertEqual(pg.evaluate("[asPage().area, S.area]"), [two, one])
            fid = app.books.add(one, "SuSa.csv", "Summen- und Saldenliste Oktober 2026\nKonto;Bezeichnung;Saldo\n1200;Bank;1,00\n0800;Gezeichnetes Kapital;-1,00\n".encode())["id"]
            self.go(pg, "#accounting/" + fid)          # (a file of the first one, with the second still picked)
            self.assertEqual(pg.evaluate("[asPage().area, BU.ent]"), [one, two])
            self.go(pg, "#accounting/figures")
            self.assertEqual(pg.evaluate("asPage().area"), two)
            pg.evaluate("location.hash = '#overview'"); T.until(pg, "S.tab === 'overview' && !document.querySelector('#main .loading')")
            self.assertEqual(pg.evaluate("asPage().area"), one)
        self._page(check)

    def test_no_company(self):
        def change(cfg):
            for b in cfg["areas"]:
                b.update(kind="private", form="private")

        def check(pg, app, store, dialogs):
            self.go(pg, "#accounting")
            self.assertEqual(pg.evaluate("document.querySelectorAll('#bu-drop, #bu-ent').length"), 0)
            self.assertIn("Noch keine Gesellschaft", pg.inner_text("#main"))
            self.assertEqual(len(pg.query_selector_all("#main .tabs button")), 8)          # (the way back to the tax tabs)
        self._page(check, change)

    ROW = ["#tax", "#tax/form", "#tax/vat", "#tax/distribution", "#tax/advisor", "#accounting/statement", "#accounting/figures", "#accounting"]

    @staticmethod
    def key(h):
        """SCROLL.key once a page of the row is drawn (the address alone changes before)."""
        return h[1:] if "/" in h else h[1:] + "/"

    def test_one_page_with_the_tax(self):
        """Steuer: one entry in the menu, one row of tabs on both parts, the open one marked; a company chosen on one side is the
        one of the other, a private area leaves the books at theirs; found by both words; without any figures of MoneyMoney the files are
        still a click away."""
        def check(pg, app, store, dialogs):
            companies = list(service.accounting_areas(app))
            private = next(b["id"] for b in app.config["areas"] if b.get("kind") == "private")
            at = lambda h: T.until(pg, "SCROLL.key === '%s' && !document.querySelector('#main .loading')" % self.key(h))
            self.assertEqual((pg.query_selector("#nav a[href='#accounting']"), pg.inner_text("#nav a[href='#tax'] span")), (None, "Steuer"))
            box = pg.evaluate("(() => { const a = document.querySelector('#nav a[href=\"#tax\"]'), b = document.querySelector('#nav a[href=\"#balance\"]'); return [a.offsetHeight, b.offsetHeight, a.scrollWidth <= a.clientWidth + 1]; })()")
            self.assertEqual(box, [box[1], box[1], True])          # (on one line, its mark whole)
            self.assertEqual(pg.evaluate("[...document.querySelectorAll('#nav a.alpha .alpha-tag')].map(e => [e.textContent, e.className])"), [["Alpha", "alpha-tag"]] * 2)
            pg.click("#nav a[href='#tax']"); at("#tax")
            for to in self.ROW:
                pg.click("#main .tabs button[data-next='%s']" % to); at(to)
                self.assertEqual(pg.evaluate("[...document.querySelectorAll('#main .tabs button')].map(b => b.dataset.next)"), self.ROW)
                self.assertEqual(pg.evaluate("[...document.querySelectorAll('#main .tabs button.on, #nav a.on')].map(b => b.dataset.next || b.getAttribute('href'))"), ["#tax", to])
                self.assertEqual(pg.inner_text("#page-title .pt"), "Steuer")
            # the company: chosen under the files, then under the tax, then a private area
            pg.select_option("#bu-ent", companies[1]); T.until(pg, "BU.ent === '%s'" % companies[1])
            pg.click("#main .tabs button[data-next='#tax']"); at("#tax"); self.assertEqual(pg.input_value("#st-ent"), companies[1])
            pg.select_option("#st-ent", companies[0]); T.until(pg, "S.steuerEnt === '%s'" % companies[0])
            pg.click("#main .tabs button[data-next='#accounting']"); at("#accounting"); self.assertEqual(pg.input_value("#bu-ent"), companies[0])
            pg.click("#main .tabs button[data-next='#tax']"); at("#tax"); pg.select_option("#st-ent", private); T.until(pg, "S.steuerEnt === '%s'" % private)
            pg.click("#main .tabs button[data-next='#accounting']"); at("#accounting"); self.assertEqual(pg.input_value("#bu-ent"), companies[0])
            pg.click("#main .tabs button[data-next='#tax']"); at("#tax"); self.assertEqual(pg.input_value("#st-ent"), private)
            # the quick search: the page once, under both its names; the files' own words lead to their tab; every hit with the page's symbol
            hits = lambda q: pg.evaluate("q => seekItems().filter(x => x.g === 'page' && (x.ft + ' ' + x.fs + ' ' + x.fw).includes(seekFold(q))).map(x => x.to)", q)
            self.assertEqual(hits("Steuer").count("#tax"), 2)          # (the page and its first tab, as everywhere)
            self.assertNotIn("p:accounting", pg.evaluate("seekItems().map(x => x.id)"))
            self.assertIn("#accounting", hits("Buchhaltung"))          # (its name until 3.18.426, and what many call it)
            self.assertEqual(hits("SuSa"), ["#accounting"])
            self.assertEqual(pg.evaluate("seekIcon('accounting')"), pg.evaluate("document.querySelector('#nav a[href=\"#tax\"] svg').outerHTML"))
            # the help: its names of the tabs lead there
            to = pg.evaluate("(() => { const d = document.createElement('div'); d.innerHTML = '<p>Unter Steuer → Kennzahlen, Steuer → Umsatzsteuer, unter Steuer.</p>'; helpAppLinks(d); return [...d.querySelectorAll('a')].map(a => a.getAttribute('href')); })()")
            self.assertEqual(to, ["#accounting/figures", "#tax/vat", "#tax"])
            # nothing of MoneyMoney yet: the row stands all the same
            pg.evaluate("window.HAD = S.DATA; S.DATA = null; route()"); T.until(pg, "document.querySelector('#main').textContent.includes(t('noch_keine_daten'))")
            pg.click("#main .tabs button[data-next='#accounting']"); at("#accounting"); self.assertTrue(pg.query_selector("#bu-ent"))
            pg.evaluate("S.DATA = window.HAD")
        self._page(check)

    def test_one_page_with_the_tax_on_the_phone(self):
        """The title whole beside its mark, the open tab in view, nothing wider than the page."""
        def check(pg, app, store, dialogs):
            for to in self.ROW:
                pg.evaluate("location.hash = '%s'" % to); T.until(pg, "SCROLL.key === '%s' && !document.querySelector('#main .loading')" % self.key(to)); T.quiet(pg)
                got = pg.evaluate("""(() => { const p = document.querySelector('#page-title .pt'), r = document.querySelector('#main .tabs').getBoundingClientRect(), b = document.querySelector('#main .tabs button.on').getBoundingClientRect();
                    return [p.scrollWidth <= p.clientWidth + 1, b.left >= r.left - 1 && b.right <= r.right + 1, document.documentElement.scrollWidth]; })()""")
                self.assertEqual(got[:2], [True, True], to); self.assertLessEqual(got[2], 390, to)
        self._page(check, phone=True)


if __name__ == "__main__":
    unittest.main()
