"""The data warehouse (warehouse.py): the companies' trial balances from the user's own BigQuery -- against a stand-in for Google that
answers as BigQuery does (its own check of what is asked), with made-up companies: signing, the four requests and nothing else, the sealed
reader's own way, only what changed, never half a month, every failure said, file and warehouse side by side; random worlds in the night."""
import base64
import csv
import hashlib
import io
import json
import os
import random
import re
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.error
from datetime import date
from unittest import mock
from urllib.parse import parse_qs, urlparse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
__import__("program")          # the program's parts on the path, also when run alone
import accounting               # noqa: E402
import fixtures as F            # noqa: E402
import service
import warehouse as W
import web_reader
from storage import Store   # noqa: E402

TODAY = date(2026, 12, 26)
SERVICE = "kontor" + chr(64) + "muster-dwh.iam.gserviceaccount.com"      # (made up; put together: test_privacy)
CONF = dict(W.DEFAULTS, on=True, project="muster-dwh", dataset="kontor", region="europe-west3", areas={"a1": "100", "a2": "Zweite GmbH"})
FIELDS = [[n, t[0], "NULLABLE"] for n, t in W.COLUMNS]
_KEY = {}


def key_text():
    return json.loads(key_file())["private_key"]


def key_file(**more) -> str:
    """A service account's key file as Google makes it, with a key made for this run."""
    if not _KEY:
        pem = subprocess.run(["openssl", "genpkey", "-algorithm", "RSA", "-pkeyopt", "rsa_keygen_bits:2048"], capture_output=True, check=True).stdout.decode()
        _KEY["pem"] = pem
    return json.dumps({"type": "service_account", "project_id": "muster-dwh", "private_key_id": "ab12cd34", "private_key": _KEY["pem"], "client_email": SERVICE,
                       "token_uri": W.TOKEN_URL, **more})


def cents(c: int) -> str:                            # as BigQuery writes a NUMERIC: no noughts at the end
    s = "%s%d.%02d" % ("-" if c < 0 else "", abs(c) // 100, abs(c) % 100)
    return s.rstrip("0").rstrip(".")


def month_rows(g: str, m: str, rnd: random.Random, n: int = 6, begin: str = "") -> list:
    """A company's month that proves itself: opening + debit - credit = balance, all balances together nought."""
    names = {"1200": "Bank", "1400": "Forderungen aus Lieferungen und Leistungen", "0800": "Gezeichnetes Kapital", "8400": "Erlöse 19% USt", "4120": "Gehälter", "0027": "EDV-Software"}
    nos = (list(names) + [str(4200 + i) for i in range(n)])[:n]
    out, rest = [], 0
    for i, no in enumerate(nos):
        a, s, h = (rnd.randint(-10 ** 7, 10 ** 7), rnd.randint(0, 10 ** 7), rnd.randint(0, 10 ** 7))
        if i == n - 1:
            a = -rest - s + h
        rest += a + s - h
        out.append([g, m, begin or m[:4] + "-01-01", no, names.get(no, "Aufwand " + no), cents(a), cents(s), cents(h), cents(a + s - h)])
    return out


class Google:
    """Stands in for the sealed reader with Google behind it: data {(company, month): rows}; answers in pages; fail: {kind: answer}."""

    def __init__(self, data, page=4, **fail):
        self.data, self.page, self.fail, self.asked, self.jobs, self.fields, self.wait = data, page, fail, [], {}, [list(f) for f in FIELDS], 0
        self.extra = 0                                   # bookings of a cent too many on every account
        self.during = None                               # called once the state was told: the warehouse changes meanwhile

    def __call__(self, req):
        kind = req["google"]
        self.asked.append(req)
        json.dumps(req)
        if kind in self.fail:
            f = self.fail[kind]
            f = f(req) if callable(f) else f
            if f is not None:
                return f
        if kind == "token":
            return self.ok({"token": "ya29." + "x" * 40})
        if kind == "table":
            return self.ok({"fields": self.fields})
        if kind == "query":
            body = json.loads(req["body"])
            says = {p["name"]: p["parameterValue"].get("value") or [x["value"] for x in p["parameterValue"].get("arrayValues", [])] for p in body["queryParameters"]}
            name = next(k for k, q in W.QUERIES.items() if q == body["query"])          # (only the fixed ones)
            hit = {k: v for k, v in self.data.items() if says["von"] <= k[1] + "-28" and k[1] + "-01" <= says["bis"] and v}
            if name == "state":
                rows = [[g, m, str(len(v)), hashlib.sha256(json.dumps(sorted(v, key=str)).encode()).hexdigest()[:16]] for (g, m), v in hit.items()]
                if self.during:
                    self.during()
            elif name == "bookings":
                rows = self.booked(says)
            else:
                rows = [r for (g, m), v in hit.items() if m + g in says["welche"] for r in v]
            self.jobs["job_%d" % len(self.jobs)] = rows
            return self.answer("job_%d" % (len(self.jobs) - 1), 0)
        return self.answer(req["job"], int(req["page"] or 0))

    def booked(self, says):
        """The view of the bookings: what the last month of the time says was booked on the account since the year began, in pieces."""
        out = []
        for g, m, begin, no, _name, _a, s, h, _b in self.data.get((says["firma"][0], says["bis"][:7]), []):
            if no.lstrip("0") in says["konto"]:
                for side, c in ((0, round(float(s) * 100)), (1, round(float(h) * 100))):
                    parts = [c // 3, c - c // 3] if c > 2 else [c] if c else []
                    out += [[says["von"] if i else says["bis"], "1200", "RE %d" % i, "Müller <b>\nMiete", cents(0 if side else x), cents(x if side else 0)] for i, x in enumerate(parts)]
        out += [[says["bis"], None, None, None, cents(1), cents(0)]] * self.extra
        total = [str(len(out))] + [cents(sum(round(float(r[k]) * 100) for r in out)) for k in (4, 5)]
        return [r + total for r in sorted(out, key=lambda r: r[0], reverse=True)[:W.SHOWN]]

    def answer(self, job, at):
        if self.wait:
            self.wait -= 1
            return self.ok({"done": False, "job": job, "page": ""})
        rows = self.jobs[job]
        return self.ok({"done": True, "job": job, "total": len(rows), "rows": rows[at:at + self.page], "page": str(at + self.page) if at + self.page < len(rows) else ""})

    @staticmethod
    def ok(data):
        return {"ok": True, "status": 200, "url": W.API, "data": data}


class Still:
    """A clock that passes only when it is waited on."""

    def __init__(self):
        self.now = 1.8e9

    def time(self):
        return self.now

    monotonic = time

    def sleep(self, s):
        self.now += s


def world(rnd=None, months=("2026-08", "2026-09", "2026-10")):
    rnd = rnd or random.Random(7)
    return {(g, m): month_rows(g, m, rnd) for g in ("100", "Zweite GmbH", "fremd") for m in months}


class Case(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.store = Store(d.name, b"k" * 32)
        self.books = accounting.Books(self.store, lambda b: {})
        W.take_key(self.store, key_file())
        self.key = W.access(self.store)

    def fetch(self, google, conf=None, today=TODAY):
        of = W.origins(conf or CONF)
        got = W.run(google, self.key, conf or CONF, self.books.marks(of), today, Still())
        self.books.fetched(got["files"], {a: of[a] for a in got["sound"]})
        return got

    def failed(self, google, code, conf=None):
        was = self.books.entries()
        with self.assertRaises(W.Failed) as cm:
            self.fetch(google, conf)
        self.assertEqual(cm.exception.code, code)
        self.assertEqual(self.books.entries(), was)
        return cm.exception


class Key(Case):
    def test_the_signature_is_one_openssl_accepts(self):
        text = W.assertion(self.key, 1.8e9)
        head, says, sig = text.split(".")
        b = lambda s: base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))
        with tempfile.TemporaryDirectory() as d:
            pub = subprocess.run(["openssl", "pkey", "-pubout"], input=self.key["pem"].encode(), capture_output=True, check=True).stdout
            for name, data in (("pub", pub), ("sig", b(sig)), ("text", (head + "." + says).encode())):
                with open(os.path.join(d, name), "wb") as f:
                    f.write(data)
            r = subprocess.run(["openssl", "dgst", "-sha256", "-verify", d + "/pub", "-signature", d + "/sig", d + "/text"], capture_output=True, text=True)
        self.assertIn("Verified OK", r.stdout)
        self.assertEqual(json.loads(b(head)), {"alg": "RS256", "typ": "JWT", "kid": "ab12cd34"})
        got = json.loads(b(says))
        self.assertEqual((got["iss"], got["aud"], got["scope"], got["exp"] - got["iat"]), (SERVICE, W.TOKEN_URL, W.SCOPE, 600))
        self.assertTrue(got["scope"].endswith(".read-only"))

    def test_only_a_key_of_googles_own_is_taken_and_only_what_signing_needs_is_kept(self):
        self.assertEqual(set(self.key), {"email", "id", "pem", "project"})
        self.assertEqual(W.settings(self.store)["project"], "muster-dwh")
        pem = _KEY["pem"]
        for bad in ("", "{}", "[" * 30000, "[" * 5000, key_file(token_uri="https://example.com/token"), key_file(type="authorized_user"), key_file(client_email="a@example.com"), key_file(private_key="x"),
                    key_file(private_key=pem.replace("MII", "MIJ", 1)), key_file(private_key=pem[:200] + pem[260:]), key_file(private_key=5), key_file(private_key_id="a\nb"), "x" * 30000):
            with self.assertRaises(W.Failed) as cm:
                W.take_key(self.store, bad)
            self.assertEqual((cm.exception.code, cm.exception.about), ("key", []))
            self.assertEqual(W.access(self.store), self.key)

    def test_a_damaged_number_never_gives_a_wrong_signature(self):
        """A slip in one remainder would let anyone work out the key from the signature: it is checked first."""
        nums = W._numbers(base64.b64decode("".join(self.key["pem"].split("-----")[2].split())))
        for i in (6, 7, 8):
            bad = list(nums)
            bad[i] += 2
            with mock.patch.object(W, "_numbers", return_value=bad), self.assertRaises(W.Failed):
                W.assertion(self.key, 0)

    def test_the_key_is_encrypted_and_in_no_backup_and_goes(self):
        raw = b"".join(open(os.path.join(p, f), "rb").read() for p, _, fs in os.walk(self.store.data_dir) for f in fs)
        self.assertNotIn(b"PRIVATE KEY", raw)
        self.assertNotIn(b"gserviceaccount", raw)
        self.fetch(Google(world()))
        self.assertNotIn("gserviceaccount", json.dumps(self.books.export()))
        W.forget(self.store)
        self.assertIsNone(W.access(self.store))
        self.assertFalse(W.settings(self.store)["on"])
        self.assertTrue(self.books.entries())            # (what was fetched stays)


class Settings(Case):
    def test_nothing_gets_out_of_its_form(self):
        bad = {"project": ["a", "Muster-DWH", "x/../y-abc", "muster dwh", "muster-dwh\n", "a" * 40, 5, None, "muster`dwh"], "dataset": ["a-b", "a.b", "a`; DROP", "a/b", "ä", "x\n", 1],
               "region": ["", "eu", "europe-west3/x", "EU\n", "europe-west3?x=1", None], "every": ["hourly", 1, None, []], "limit": [0, 2, True, 1000, "10", 10.0], "wait": [1, -1, "0", False], "since": [5, 3000, "2024", True, -1],
               "on": [1, "yes", None], "areas": [[], {"a": ""}, {"a": "1", "b": "1"}, {"a": "x\ny"}, {"": "1"}, {"a": 1}], "query": ["SELECT 1"], "last": [{}]}
        was = W.settings(self.store)
        for k, vs in bad.items():
            for v in vs:
                with self.assertRaises(W.Failed, msg="%s %r" % (k, v)):
                    W.change(self.store, {"dataset": "gut", k: v} if k != "dataset" else {k: v})
                self.assertEqual(W.settings(self.store), was)
        with self.assertRaises(W.Failed) as cm:
            W.change(self.store, {"on": True})           # (no dataset yet)
        self.assertEqual(cm.exception.code, "incomplete")
        W.change(self.store, {"on": True, "dataset": "kontor"})
        self.store.update(W.FILE, lambda d: d.update(region="x/y", limit=7), {})          # (a file written otherwise: as from the factory)
        self.assertEqual((W.settings(self.store)["region"], W.settings(self.store)["limit"]), ("EU", 10))

    def test_when_it_is_time(self):
        now = 1.8e9
        for conf, last, want in ((CONF, None, True), (dict(CONF, on=False), None, False), (dict(CONF, areas={}), None, False), (dict(CONF, every="never"), None, False),
                                 (CONF, {"tried": now - 80000}, False), (CONF, {"tried": now - 90000}, True), (CONF, {"tried": now - 80000, "code": "network"}, True), (CONF, {"tried": now - 3600, "code": "grant"}, False),
                                 (dict(CONF, every="weekly"), {"tried": now - 90000}, False), (CONF, {"tried": now + 999}, True), (CONF, {"tried": "x"}, True)):
            self.assertEqual(W.due(conf, last, now), want, (conf["every"], last))

    def test_only_months_that_are_over_long_enough(self):
        for today, wait, want in ((date(2026, 12, 26), 40, "2026-10-31"), (date(2026, 12, 9), 40, "2026-09-30"), (date(2026, 12, 10), 40, "2026-10-31"), (date(2026, 12, 1), 0, "2026-11-30"), (date(2026, 11, 30), 0, "2026-10-31"),
                                  (date(2027, 1, 9), 10, "2026-11-30"), (date(2027, 1, 10), 10, "2026-12-31")):
            self.assertEqual(W.span(dict(CONF, wait=wait), today)[1], want, (today, wait))
        self.assertEqual(W.span(CONF, TODAY)[0], "2024-01-01")
        self.assertEqual(W.span(dict(CONF, since=2020), TODAY)[0], "2020-01-01")


class Asked(Case):
    def test_what_goes_out(self):
        g = Google(world())
        self.fetch(g)
        self.assertEqual({r["google"] for r in g.asked}, {"token", "table", "query", "page"})
        self.assertEqual({r["url"] for r in g.asked}, {W.TOKEN_URL, W.API})
        self.assertTrue(all("PRIVATE" not in json.dumps(r) for r in g.asked))
        self.assertEqual([r["google"] for r in g.asked if "assertion" in r], ["token"])
        for r in [json.loads(r["body"]) for r in g.asked if r["google"] == "query"]:
            self.assertIn(r["query"], W.QUERIES.values())
            self.assertEqual((r["maximumBytesBilled"], r["useLegacySql"], r["defaultDataset"], r["location"]), (str(10 << 30), False, {"projectId": "muster-dwh", "datasetId": "kontor"}, "europe-west3"))
        self.assertTrue(all(re.match(r"SELECT ", q) and ";" not in q and "muster" not in q for q in W.QUERIES.values()))
        asked = json.loads([r for r in g.asked if r["google"] == "query"][-1]["body"])
        self.assertNotIn("fremd", json.dumps(asked))     # (a company nobody assigned is not read)

    def test_a_mark_is_a_value_and_never_a_part_of_the_query(self):
        evil = "x') OR 1=1 -- `"
        g = Google({(evil, "2026-10"): month_rows(evil, "2026-10", random.Random(1))})
        got = self.fetch(g, dict(CONF, areas={"a1": evil}))
        self.assertEqual(len(got["files"]), 1)
        self.assertTrue(all(json.loads(r["body"])["query"] in W.QUERIES.values() for r in g.asked if r["google"] == "query"))


class Net:
    """An opener as web_reader hands it a request: keeps it, answers as Google would."""

    def __init__(self, body, code=200):
        self.body, self.code, self.seen = body, code, []

    def __call__(self, r, timeout=None):
        self.seen.append(r)
        if self.code != 200:
            raise urllib.error.HTTPError(r.full_url, self.code, "x", {}, io.BytesIO(json.dumps(self.body).encode()))
        out = io.BytesIO(json.dumps(self.body).encode())
        out.status, out.headers, out.url = 200, {"Content-Type": "application/json; charset=UTF-8"}, r.full_url
        return out


class Sealed(Case):
    """The reader's own way to Google (web_reader.ask_google)."""

    def ask(self, req, body, code=200):
        net = Net(body, code)
        return web_reader.handle(dict(req, _check=lambda h: "192.0.2.1"), net), net.seen

    def test_the_four_requests(self):
        pass_ = "ya29." + "x" * 40
        res, seen = self.ask(W.token_request(self.key, 1.8e9), {"access_token": pass_, "expires_in": 3599, "token_type": "Bearer"})
        self.assertEqual((res["data"], seen[0].full_url, seen[0].get_method(), seen[0].get_header("Authorization")), ({"token": pass_}, W.TOKEN_URL, "POST", None))
        self.assertEqual(parse_qs(seen[0].data.decode())["grant_type"], ["urn:ietf:params:oauth:grant-type:jwt-bearer"])
        res, seen = self.ask(W.table_request(CONF, pass_), {"schema": {"fields": [{"name": "konto", "type": "STRING"}]}, "etag": "x"})
        self.assertEqual((res["data"], seen[0].full_url.split("?")[0]), ({"fields": [["konto", "STRING", ""]]}, W.API + "projects/muster-dwh/datasets/kontor/tables/kontor_salden"))
        answer = {"jobComplete": True, "jobReference": {"jobId": "job_x-1", "projectId": "muster-dwh"}, "totalRows": "2", "pageToken": "BE+/=", "rows": [{"f": [{"v": "a"}, {"v": None}]}]}
        res, seen = self.ask(W.query_request(CONF, pass_, "state", {"von": "2026-01-01", "bis": "2026-10-31"}), answer)
        self.assertEqual(res["data"], {"done": True, "job": "job_x-1", "page": "BE+/=", "total": 2, "rows": [["a", None]]})
        self.assertEqual((seen[0].get_method(), seen[0].get_header("Authorization"), res["url"]), ("POST", "Bearer " + pass_, W.API))
        res, seen = self.ask(W.page_request(CONF, pass_, "job_x-1", "BE+/=&x"[:5]), answer)
        self.assertEqual((parse_qs(urlparse(seen[0].full_url).query)["pageToken"], parse_qs(urlparse(seen[0].full_url).query)["location"]), (["BE+/="], ["europe-west3"]))
        self.assertTrue(res["ok"])

    def test_nothing_else_gets_to_google_and_the_pass_nowhere_else(self):
        pass_ = "ya29." + "x" * 40
        good = {"table": W.table_request(CONF, pass_), "query": W.query_request(CONF, pass_, "state", {}), "page": W.page_request(CONF, pass_, "job_1", ""), "token": W.token_request(self.key, 0)}
        bad = [("table", "url", "https://example.com/"), ("query", "url", W.TOKEN_URL), ("token", "url", W.API), ("table", "project", "../x-abcd"), ("table", "dataset", "a/b"), ("table", "table", "users"), ("query", "project", "a?b-cdef"),
               ("page", "job", "a/../b"), ("page", "page", "a&b=c"), ("page", "region", "EU&x=1"), ("page", "rows", "5"), ("table", "token", "a b" * 20), ("table", "token", "x" * 30 + "\r\nHost: y"), ("query", "body", {"a": 1}),
               ("token", "assertion", "a.b"), ("table", "google", "drop"), ("table", "google", ["token"]), ("table", "google", None)]
        for kind, k, v in bad:
            res, seen = self.ask(dict(good[kind], **{k: v}), {})
            self.assertEqual((res, seen), ({"ok": False, "error": "request"}, []), (kind, k, v))
        for url in (W.TOKEN_URL, W.API + "projects/p/queries"):          # the common way does not lead there
            res, seen = self.ask({"url": url, "hosts": ["oauth2.googleapis.com", "bigquery.googleapis.com"], "method": "GET"}, {})
            self.assertEqual((res["ok"], seen), (False, []))
        # a redirect is not followed, not even on the same host
        r = web_reader.Redirect(["bigquery.googleapis.com"], lambda h: None)
        with self.assertRaises(web_reader.Refused):
            r.redirect_request(web_reader.urllib.request.Request(W.API), None, 302, "x", {}, W.API + "y")

    def test_an_answer_in_another_form_is_refused(self):
        q = W.query_request(CONF, "ya29." + "x" * 40, "state", {})
        ref = {"jobId": "j"}
        for body in ([], {}, {"jobReference": ref, "jobComplete": True}, {"jobReference": ref, "jobComplete": True, "totalRows": "1", "rows": [{"f": [{"v": {"f": []}}]}]}, {"jobReference": {"jobId": "a/b"}},
                     {"jobReference": ref, "jobComplete": True, "totalRows": "1", "rows": [1]}, {"jobReference": ref, "pageToken": 5}, {"jobReference": ref, "pageToken": "a b"}):
            self.assertEqual(self.ask(q, body)[0], {"ok": False, "error": "parse"}, body)
        self.assertEqual(self.ask(q, {"jobReference": ref, "jobComplete": False})[0]["data"], {"done": False, "job": "j", "page": ""})

    def test_why_google_said_no(self):
        q = W.query_request(CONF, "ya29." + "x" * 40, "state", {})
        no = lambda reason: {"error": {"code": 400, "message": "secret text", "errors": [{"reason": reason}]}}
        for code, body, want in ((400, no("bytesBilledLimitExceeded"), "cost"), (403, no("accessDenied"), "denied"), (404, no("notFound"), "missing"), (400, no("invalidQuery"), "columns"), (403, no("quotaExceeded"), "busy"),
                                 (503, {}, "busy"), (401, {}, "grant"), (400, {"error": "invalid_grant"}, "grant"), (400, {}, "refused"), (429, {}, "busy")):
            res, _ = self.ask(q, body, code)
            self.assertNotIn("secret", json.dumps(res))
            with self.assertRaises(W.Failed) as cm:
                W._good(res)
            self.assertEqual(cm.exception.code, want, (code, body))


class Fetched(Case):
    def test_a_month_becomes_a_trial_balance_like_any_file(self):
        data = world()
        got = self.fetch(Google(data))
        self.assertEqual((len(got["files"]), got["problems"], got["companies"]), (6, [], ["100", "Zweite GmbH", "fremd"]))
        for e in self.books.entries():
            want = data[(CONF["areas"][e["area"]], e["sum"]["to"])]
            r = self.books.read(e["id"])
            self.assertEqual({str(x["no"]).lstrip("0"): x["b"] for x in r["lines"]}, {x[3].lstrip("0"): int(round(float(x[8]) * 100)) for x in want})
            self.assertEqual((e["sum"]["from"], e["sum"]["unsure"], e["sum"]["diff"], e["src"]), (e["sum"]["to"][:4] + "-01", 0, 0, "dwh"))
        self.assertEqual(self.books.figures("a1")["to"], "2026-10")
        self.assertTrue(all(accounting.entry_form(e) for e in self.books.entries()))

    def test_only_what_changed_is_read_again(self):
        data = world()
        self.fetch(Google(data))
        ids = {(e["area"], e["sum"]["to"]): e["id"] for e in self.books.entries()}
        g = Google(data)
        got = self.fetch(g)
        self.assertEqual((got["files"], got["same"], sum(r["google"] == "query" for r in g.asked)), ([], 6, 1))
        data[("100", "2026-09")] = month_rows("100", "2026-09", random.Random(99))
        got = self.fetch(Google(data))
        self.assertEqual([(f["area"], f["to"]) for f in got["files"]], [("a1", "2026-09")])
        now = {(e["area"], e["sum"]["to"]): e["id"] for e in self.books.entries()}
        self.assertEqual({k for k in ids if ids[k] != now[k]}, {("a1", "2026-09")})
        self.assertIsNone(self.store.load("accounting/%s.json" % ids[("a1", "2026-09")], None))

    def test_never_half(self):
        data = world()
        self.fetch(Google(data))
        data[("100", "2026-10")] = month_rows("100", "2026-10", random.Random(3), 30)
        cut = {"ok": False, "error": "network"}
        n = [0]

        def later(req):                                  # the second page of the lines never comes
            if req["page"] and int(req["page"]) >= 8:
                n[0] += 1
                return cut
            return None
        self.failed(self.broken(data, later), "network")
        self.assertEqual(n[0], 3)                        # (asked for three times)
        short = Google(data, page=8)
        inner = short.answer
        short.answer = lambda job, at: (lambda r: (r["data"]["rows"].pop() if at else None, r)[1])(inner(job, at))
        self.failed(short, "broken")
        loop = Google(data, page=8)
        loop.answer = lambda job, at, a=loop.answer: Google.ok(dict(a(job, 0)["data"], page="8", rows=[]))
        self.failed(loop, "broken")

    def broken(self, data, how):
        g = Google(data, page=8)
        g.fail = {"page": how}
        return g

    def test_a_page_that_comes_the_second_time(self):
        data, n = world(), [0]

        def once(req):
            n[0] += 1
            return {"ok": False, "error": "http", "status": 503} if n[0] % 2 else None
        g = Google(data)
        g.fail, g.wait = {"page": once}, 2
        self.assertEqual(len(self.fetch(g)["files"]), 6)

    def test_every_failure_is_said_and_takes_nothing(self):
        data = world()
        self.fetch(Google(data))
        data[("100", "2026-10")][0][4] = "Bank neu"
        http = lambda s, *said: {"ok": False, "error": "http", "status": s, "said": list(said)}
        self.failed(Google(data, token=http(400, "invalid_grant")), "grant")
        self.failed(Google(data, table=http(404, "notfound")), "missing")
        self.failed(Google(data, table=http(403, "accessdenied")), "denied")
        self.failed(Google(data, query=http(400, "bytesbilledlimitexceeded")), "cost")
        self.failed(Google(data, token={"ok": False, "error": "network"}), "network")
        self.failed(Google(data, query={"ok": True, "data": None}), "network")
        self.failed(Google({}), "empty")
        g = Google(data)
        g.fields = [f for f in g.fields if f[0] != "saldo"]
        g.fields[5][1] = "FLOAT"
        self.assertEqual(self.failed(g, "columns").about, ["eroeffnung FLOAT, saldo"])
        slow = Google(data)
        slow.wait = 10 ** 6
        self.failed(slow, "slow")

    def test_a_company_that_does_not_add_up_stays_as_it_was_the_others_go_on(self):
        for i, change, want in ((0, lambda r: r.__setitem__(8, "1.23"), "sum"), (0, lambda r: r.__setitem__(5, None), "amount"), (0, lambda r: r.__setitem__(6, "1.005"), "amount"), (0, lambda r: r.__setitem__(6, "NaN"), "amount"),
                                (0, lambda r: r.__setitem__(3, "12A"), "number"), (1, lambda r: r.__setitem__(3, "01200"), "twice")):
            with self.subTest(want):
                data = world()
                change(data[("100", "2026-09")][i])
                got = W.run(Google(data), self.key, CONF, {}, TODAY, Still())
                self.assertEqual({f["area"] for f in got["files"]}, {"a2"})
                self.assertEqual((got["problems"][0][:3], got["problems"][0][-1]), (["line", "100", "2026-09"], want))
                self.assertNotIn("%s", service.warehouse_text(got["problems"][0][0], got["problems"][0][2:]))
        data = world()
        data[("100", "2026-09")][2][2] = "2026-02-01"
        self.assertEqual(W.run(Google(data), self.key, CONF, {}, TODAY, Still())["problems"], [["begin", "100", "2026-09"]])

    def test_a_month_half_loaded_there_is_not_taken(self):
        """Fewer accounts, each line in itself right: the balances together are not zero -- what is here stays."""
        data = world()
        self.fetch(Google(data))
        was = self.books.entries()
        data[("100", "2026-10")] = data[("100", "2026-10")][:2]
        got = self.fetch(Google(data))
        self.assertEqual((got["problems"][0][:3], got["bad"], got["sound"], self.books.entries()), (["total", "100", "2026-10"], ["a1"], ["a2"], was))
        self.assertIn(got["problems"][0][3], service.warehouse_text("total", got["problems"][0][2:]))

    def test_another_company_assigned_leaves_nothing_of_the_one_before(self):
        data = world()
        del data[("fremd", "2026-10")]
        self.fetch(Google(data))
        for conf in (dict(CONF, areas={"a1": "fremd", "a2": "Zweite GmbH"}), dict(CONF, areas={"a1": "fremd", "a2": "Zweite GmbH"}, dataset="neu")):
            got = self.fetch(Google(data), conf)
            self.assertEqual(got["problems"], [])
            mine = {e["said"]["to"]: self.books.read(e["id"]) for e in self.books.entries() if e["area"] == "a1"}
            self.assertEqual({m: {x["b"] for x in r["lines"]} for m, r in mine.items()}, {m: {int(round(float(x[8]) * 100)) for x in data[("fremd", m)]} for m in ("2026-08", "2026-09")})
        self.assertEqual(self.fetch(Google(data), conf)["same"], 5)
        self.assertEqual(len([e for e in self.books.entries() if e["area"] == "a2"]), 3)

    def test_a_list_that_does_not_read_any_more_is_fetched_again(self):
        data = world()
        self.fetch(Google(data))
        e = self.books.entries()[0]
        self.store.update(accounting.INDEX, lambda d: d["files"][0].__setitem__("sum", dict(accounting._BROKEN)), {})
        self.assertEqual(self.books.marks()[(e["area"], e["said"]["to"])], "")
        self.assertEqual(len(self.fetch(Google(data))["files"]), 1)

    def test_a_company_with_too_many_accounts(self):
        self.assertLess((W.MAX_ACCOUNTS + 1) * 6, accounting.table_text.MAX_CELLS)
        data = world()
        with mock.patch.object(W, "MAX_ACCOUNTS", len(data[("100", "2026-10")]) - 1):
            data[("Zweite GmbH", "2026-10")] = month_rows("Zweite GmbH", "2026-10", random.Random(1), 3)
            self.assertIn(["many", "100", "2026-10"], self.fetch(Google(data))["problems"])

    def test_a_key_file_made_to_keep_kontor_busy(self):
        numbers = W._numbers(base64.b64decode("".join(key_text().split("-----")[2].split())))
        for i, v in ((2, (1 << 2000) + 1), (6, numbers[6] + (1 << 60000)), (7, numbers[7] + (1 << 60000)), (8, numbers[8] + (1 << 60000))):
            with mock.patch.object(W, "_numbers", lambda der, i=i, v=v: numbers[:i] + [v] + numbers[i + 1:]), self.assertRaises(ValueError):
                W._sign(key_text(), b"x")

    def test_loaded_anew_while_it_was_read(self):
        data = world()
        g = Google(data)
        g.during = lambda: data[("100", "2026-10")].pop()
        self.assertEqual(self.fetch(g)["problems"], [["changed", "100", "2026-10"]])
        self.assertEqual({e["area"] for e in self.books.entries()}, {"a2"})

    def test_what_is_gone_there_stays_here_and_is_said(self):
        data = world()
        self.fetch(Google(data))
        for m in ("2026-08", "2026-09", "2026-10"):
            del data[("Zweite GmbH", m)]
        del data[("100", "2026-08")]
        got = self.fetch(Google(data))
        self.assertEqual(got["problems"], [["fewer", "100", "2026-08"], ["gone", "Zweite GmbH"]])
        self.assertEqual(len(self.books.entries()), 6)

    def test_many_years_come_in_parts_the_newest_first(self):
        data = world(months=["2026-%02d" % m for m in range(1, 11)])
        with mock.patch.object(W, "MAX_LINES", 20):
            got = self.fetch(Google(data))
            self.assertEqual(({f["to"] for f in got["files"]}, got["left"]), ({"2026-09", "2026-10"}, True))
            for _ in range(20):
                if not got["left"]:
                    break
                got = self.fetch(Google(data))
        self.assertEqual(len(self.books.entries()), 20)

    def test_a_name_means_nothing(self):
        """Names that would mean something in a file somebody else made: a sum, another money, a heading."""
        rows = month_rows("100", "2026-10", random.Random(2), 12)
        for r, name in zip(rows, ("in TEUR", "Summe Klasse 1", "Saldo", "31.12.2025", "1.234,56", "Betrag in USD", "Konto", "Debitoren", "12", "\"a;b\"", "Übertrag", "")):
            r[4] = name
        self.fetch(Google({("100", "2026-10"): rows}), dict(CONF, areas={"a1": "100"}))
        r = self.books.read(self.books.entries()[0]["id"])
        self.assertEqual({x["no"]: x["b"] for x in r["lines"]}, {x[3]: int(round(float(x[8]) * 100)) for x in rows})

    def test_a_name_is_no_formula(self):
        rows = month_rows("100", "2026-10", random.Random(2))
        rows[0][4], rows[1][4], rows[2][4] = "=HYPERLINK(\"x\")", "  +1;2\r\n3", None
        f = W.as_file(rows, "2026-10")
        for line in csv.reader(io.StringIO(f["data"].decode("utf-8-sig")), delimiter=";"):
            self.assertEqual(len(line), 6)
            self.assertNotIn(line[1][0], "=+-@")

    def test_a_disk_that_fails_leaves_everything(self):
        data = world()
        self.fetch(Google(data))
        was, folder = self.books.entries(), sorted(os.listdir(os.path.join(self.store.data_dir, "accounting")))
        data[("100", "2026-10")] = month_rows("100", "2026-10", random.Random(5))
        data[("100", "2026-09")] = month_rows("100", "2026-09", random.Random(6))
        got, n, save = W.run(Google(data), self.key, CONF, self.books.marks(), TODAY, Still()), [0], self.store.save

        def full(*a, **k):
            n[0] += 1
            if n[0] == 3:
                raise OSError(28, "full")
            return save(*a, **k)
        with mock.patch.object(self.store, "save", full), self.assertRaises(OSError):
            self.books.fetched(got["files"])
        self.assertEqual((self.books.entries(), sorted(os.listdir(os.path.join(self.store.data_dir, "accounting")))), (was, folder))


class Bookings(Case):
    """The bookings behind one account, when asked for."""

    def ask(self, google, no="1200", company="100", hi="2026-10-31"):
        return W.bookings(google, self.key, CONF, company, no, "2026-01-01", hi, Still())

    def test_all_of_an_account_and_nothing_else(self):
        data = world()
        for row in data[("100", "2026-10")]:
            got = self.ask(Google(data, page=2), row[3])
            s, h = (round(float(x) * 100) for x in row[6:8])
            self.assertEqual((got["s"], got["h"], sum(r["s"] for r in got["rows"]), sum(r["h"] for r in got["rows"])), (s, h, s, h))
            self.assertEqual(got["n"], len(got["rows"]))
        self.assertEqual(got["rows"][0]["text"], "Müller <b> Miete")
        g = Google(data)
        self.assertEqual(self.ask(g, "0027"), self.ask(g, "27"))          # (as BigQuery may hold the number: without its noughts)
        self.assertEqual(self.ask(g, "9999"), {"rows": [], "n": 0, "s": 0, "h": 0})
        body = json.loads(g.asked[1]["body"])
        self.assertEqual((body["query"], body["maximumBytesBilled"]), (W.QUERIES["bookings"], str(CONF["limit"] << 30)))
        self.assertEqual({p["name"] for p in body["queryParameters"]}, {"von", "bis", "firma", "konto"})

    def test_more_than_are_shown(self):
        g = Google(world(), page=300)
        g.extra = 2500
        got = self.ask(g)
        self.assertEqual((len(got["rows"]), got["n"] > 2500), (W.SHOWN, True))
        self.assertGreater(got["s"], sum(r["s"] for r in got["rows"]))

    def test_never_half_and_every_failure_said(self):
        http = lambda s, *said: {"ok": False, "error": "http", "status": s, "said": list(said)}
        for fail, code in (({"query": http(404, "notfound")}, "bookings"), ({"query": http(400, "invalidquery")}, "bookings"), ({"query": http(400, "bytesbilledlimitexceeded")}, "cost"),
                           ({"token": http(400, "invalid_grant")}, "grant"), ({"page": {"ok": False, "error": "network"}}, "network")):
            with self.assertRaises(W.Failed) as cm:
                g = Google(world(), page=2)
                g.fail = fail
                self.ask(g)
            self.assertEqual(cm.exception.code, code)
        good = Google(world()).booked({"von": "2026-01-01", "bis": "2026-10-31", "firma": ["100"], "konto": ["1200"]})
        for k, v in ((0, "31.10.2026"), (4, "viel"), (4, "0.01"), (6, "1"), (6, "99"), (6, "x"), (7, "0.02")):
            for rows in ([r[:k] + [v] + r[k + 1:] for r in good], [good[0][:k] + [v] + good[0][k + 1:]] + good[1:]):
                g = Google(world())
                g.booked = lambda says, rows=rows: rows
                with self.assertRaises(W.Failed, msg=(k, v)) as cm:
                    self.ask(g)
                self.assertEqual(cm.exception.code, "broken")
        g.booked = lambda says: [r[:4] + ["0.125"] + r[5:] for r in good]          # (a view that does not round)
        with self.assertRaises(W.Failed) as cm:
            self.ask(g)
        self.assertEqual(cm.exception.code, "rounded")


class Beside(Case):
    """A file the user loaded and the data warehouse for one month."""

    def both(self):
        data = world()
        self.fetch(Google(data))
        rows = [list(r) for r in data[("100", "2026-10")]]
        rows[0][5], rows[0][8] = cents(int(round(float(rows[0][5]) * 100)) + 5000), cents(int(round(float(rows[0][8]) * 100)) + 5000)
        f = W.as_file(rows, "2026-10")
        return self.books.add("a1", "SuSa Oktober.csv", f["data"], "susa", "2026-01", "2026-10"), data

    def test_the_file_counts_unless_the_user_says_so_and_the_difference_is_named(self):
        mine, data = self.both()
        counts = lambda: {e["sum"]["to"]: e.get("src", "") for e in self.books.counting("a1")}
        self.assertEqual(counts(), {"2026-10": "", "2026-09": "dwh", "2026-08": "dwh"})
        data[("100", "2026-10")][5][4] = "anders"          # fetched later: the file still counts
        self.fetch(Google(data))
        self.assertEqual(counts()["2026-10"], "")
        a = self.books.apart("a1", "2026-10")
        self.assertEqual([(x["no"], x["by"]) for x in a["lines"]], [("1200", -5000)])
        self.books.arrange("a1", first="dwh")
        self.assertEqual(counts()["2026-10"], "dwh")
        self.assertEqual({e["id"] for e in self.books.listing() if e.get("replaced")}, {mine["id"]})
        self.books.arrange("a1", chart="SKR03")          # (another setting leaves it)
        self.assertEqual(counts()["2026-10"], "dwh")
        self.books.arrange("a1", first="")
        self.assertEqual(counts()["2026-10"], "")
        self.assertIsNone(self.books.apart("a1", "2026-09"))
        self.books.remove(mine["id"])
        self.assertEqual(counts()["2026-10"], "dwh")

    def test_the_ebitda_for_the_companys_value(self):
        """A year out of the data warehouse alone is the books a company's value rests on (valuation.py), with nothing left to check: its EBITDA to the cent
        and the same as from the file loaded by hand; eleven months are none."""
        rows = month_rows("100", "2025-12", random.Random(3))
        self.fetch(Google({("100", "2025-12"): rows}), dict(CONF, areas={"a1": "100"}))
        self.assertEqual({e.get("src") for e in self.books.entries()}, {"dwh"})
        got = self.books.worth("a1")
        said = {r[3]: round(float(r[8]) * 100) for r in rows}
        self.assertEqual([(w["from"], w["to"], w["v"], w["why"]) for w in got["windows"]], [("2025-01", "2025-12", -said["8400"] - said["4120"], [])])
        with tempfile.TemporaryDirectory() as d:
            mine = accounting.Books(Store(d, b"k" * 32), lambda b: {})
            mine.add("a1", "SuSa Dezember.csv", W.as_file(rows, "2025-12")["data"], "susa", "2025-01", "2025-12")
            same = mine.worth("a1")
            self.assertEqual([[w[k] for k in ("from", "to", "v", "parts")] for w in same["windows"]], [[w[k] for k in ("from", "to", "v", "parts")] for w in got["windows"]])
            self.assertEqual(same["balances"], got["balances"])
        self.fetch(Google({("Zweite GmbH", "2025-11"): month_rows("Zweite GmbH", "2025-11", random.Random(3))}), dict(CONF, areas={"a2": "Zweite GmbH"}))
        self.assertEqual((len(self.books.worth("a2")["balances"]), self.books.worth("a2")["windows"]), (1, []))

    def test_a_list_from_there_is_not_changed_here(self):
        self.fetch(Google(world()))
        e = self.books.entries()[0]
        for k in ({"kind": "bwa"}, {"lo": "2026-01", "hi": "2026-02"}, {"area": "a2"}, {"fixes": {"side": 1}}):
            with self.assertRaises(accounting.Refused):
                self.books.change(e["id"], **k)
        self.books.remove(e["id"])                       # deleted: fetched again the next time
        self.assertEqual(len(self.fetch(Google(world()))["files"]), 1)

    def test_customers_and_suppliers_are_compared_only_where_both_list_them(self):
        self.both()
        read = self.books.read
        more = lambda fid: (lambda r: dict(r, personal=[{"no": "10001", "name": "Kunde", "b": 700}]) if not self.books.of(fid).get("src") else r)(read(fid))
        with mock.patch.object(self.books, "read", more):
            self.assertEqual([x["no"] for x in self.books.apart("a1", "2026-10")["lines"]], ["1200"])

    def test_in_a_backup_the_users_own_files_come_first(self):
        mine, _ = self.both()
        with mock.patch.object(accounting, "MAX_BACKUP", 2500):
            out = self.books.export()
        self.assertIn(mine["id"], [x["entry"]["id"] for x in out["files"]])
        out = self.books.export()
        self.assertEqual([x["entry"]["id"] for x in out["files"] if "file" in x], [mine["id"]])
        self.assertEqual((len(out["files"]), "left_out" in out), (7, False))

    def test_a_backup_keeps_where_a_list_came_from(self):
        self.both()
        self.books.arrange("a1", first="dwh")
        out = json.loads(json.dumps(self.books.export()))
        self.assertTrue(accounting.backup_form(out))
        with tempfile.TemporaryDirectory() as d:
            other = accounting.Books(Store(d, b"z" * 32), lambda b: {})
            other.take(out, lambda name, save: save())
            self.assertEqual({(e["area"], e["said"]["to"], e.get("src", "")) for e in other.entries()}, {(e["area"], e["said"]["to"], e.get("src", "")) for e in self.books.entries()})
            self.assertEqual((set(other.marks().values()), other.warehouse_first()), ({""}, frozenset({"a1"})))


def check_world(seed: int) -> None:
    """The data warehouse and what Kontor makes of it, through random changes and failures: afterwards every month taken over is one the warehouse
    had at some point, whole; without a failure it is the one it has now."""
    rnd = random.Random(seed)
    with tempfile.TemporaryDirectory() as d:
        store = Store(d, b"k" * 32)
        books = accounting.Books(store, lambda b: {})
        key = json.loads(key_file())
        key = {"email": key["client_email"], "id": key["private_key_id"], "pem": key["private_key"], "project": ""}
        begin = rnd.choice((1, 1, 1, 4, 7, 10))
        first = lambda m: "%d-%02d-01" % (int(m[:4]) - (int(m[5:]) < begin), begin)
        months = ["2025-%02d" % m for m in range(rnd.randint(1, 12), 13)] + ["2026-%02d" % m for m in range(1, 13)]
        conf = dict(CONF, wait=rnd.choice(W.WAITS), limit=rnd.choice(W.LIMITS))
        balance = lambda rows: {r[3].lstrip("0"): int(round(float(r[8]) * 100)) for r in rows}
        data, ever = {}, {}
        for step in range(5):
            for g in ("100", "Zweite GmbH", "dritte"):
                for m in rnd.sample(months, rnd.randint(1, 5)):
                    data[(g, m)] = month_rows(g, m, rnd, rnd.randint(2, 25), first(m))
                    ever.setdefault((g, m), []).append(balance(data[(g, m)]))
            if step and rnd.random() < .3:
                data.pop(rnd.choice(sorted(data)))
            google, fails = Google(data, page=rnd.randint(1, 40)), rnd.random() < .4
            google.wait = rnd.randint(0, 3)
            if fails:
                left = [rnd.randint(1, 12)]

                def cut(req, left=left):
                    left[0] -= 1
                    return rnd.choice(({"ok": False, "error": "network"}, {"ok": False, "error": "http", "status": 500}, {})) if left[0] < 0 else None
                google.fail = {k: cut for k in ("token", "table", "query", "page")}
            was, was_conf = books.entries(), conf
            try:
                if rnd.random() < .3:                    # another company assigned: nothing of the one before may stay
                    conf = dict(conf, areas=dict(zip(("a1", "a2"), rnd.sample(("100", "Zweite GmbH", "dritte"), 2))))
                of = W.origins(conf)
                if not {g for g, m in data} >= set(conf["areas"].values()):
                    conf, of = was_conf, W.origins(was_conf)
                other = {a: of[a] for a, g in conf["areas"].items() if was_conf["areas"].get(a) != g}
                if other:                                # (what the service does as the assignment is saved: gone at once, whatever the next fetch brings)
                    books.fetched([], other)
                    was = books.entries()
                    assert not any(e["area"] in other and e["of"] != other[e["area"]] for e in was), seed
                got = W.run(google, key, conf, books.marks(of), TODAY, Still())
            except W.Failed as e:
                assert fails or e.code == "empty", (seed, e.code)
                assert books.entries() == was, seed
                continue
            books.fetched(got["files"], {a: of[a] for a in got["sound"]})
            hi, now = W.span(conf, TODAY)[1][:7], {}
            for e in books.entries():
                g, to = conf["areas"][e["area"]], e["sum"]["to"]
                r = books.read(e["id"])
                b = {str(x["no"]).lstrip("0"): x["b"] for x in r["lines"] + r["personal"]}
                assert b in ever[(g, to)] and to <= hi and e["sum"]["from"] == first(to)[:7], (seed, g, to)
                assert (e["area"], to) not in now, (seed, "twice")
                now[(e["area"], to)] = b
            # what is booked on an account makes the change of its balance, however it is paged and however many there are
            (g, m), rows = rnd.choice(sorted(data.items()))
            row, still = rnd.choice(rows), Google(data, page=rnd.randint(1, 400))
            still.extra = rnd.choice((0, 0, 1, 1500))
            got = W.bookings(still, key, conf, g, row[3], row[2], m + "-28", Still())
            twins = [r for r in rows if r[3].lstrip("0") == row[3].lstrip("0")]
            assert got["s"] - got["h"] == sum(round(float(r[8]) * 100) - round(float(r[5]) * 100) for r in twins) + still.extra, (seed, g, m, row[3])
            assert len(got["rows"]) == min(got["n"], W.SHOWN), seed
            for (g, m), rows in data.items():
                area = next((a for a, x in conf["areas"].items() if x == g), None)
                if area and m <= hi and m >= "2024-01":
                    assert now.get((area, m)) == balance(rows), (seed, g, m)
            for area in conf["areas"]:                       # what the company's value takes from it (valuation.py): a whole business year is its list's own
                for w in books.worth(area)["windows"]:
                    if (area, w["to"]) in now and w["from"] == first(w["to"])[:7]:
                        assert w["v"] == -sum(v for no, v in now[(area, w["to"])].items() if len(no) == 4 and no[0] in "48"), (seed, area, w["to"], "ebitda")


class Random(unittest.TestCase):
    def test_random_worlds(self):
        for seed in F.fuzz_seeds("Data-Warehouse", found=[915041313, 240351915]):
            check_world(seed)

    def test_fast_with_many(self):
        """Three years of five companies with a thousand accounts each month a tenth of it: read, proven and laid out in seconds."""
        rnd = random.Random(1)
        rows = month_rows("100", "2026-10", rnd, 3000)
        t0 = time.monotonic()
        for _ in range(10):
            W.as_file(rows, "2026-10")
        self.assertLess(time.monotonic() - t0, 6)


if __name__ == "__main__":
    sys.exit(unittest.main())
