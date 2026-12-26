"""Every connection to the internet in the log (netlog.py; the user, 2026-12-01: always, set apart): one line under kontor.net
for each way out -- update check and download, Kontor's own Python and the assistant's downloads, OpenFIGI, the sealed reader
(the assistant's lookups, a question to Claude, the price index) -- also when it fails, and never what was asked or sent (search
words, ISINs, a key). That no call out stands anywhere else: test_security.NothingGoesOut."""
import email.message
import io
import json
import os
import shutil
import subprocess
import sys
import time
import unittest
import urllib.error
import urllib.request
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))
__import__("program")  # the program's parts on the path (src/<area>/)

import llm_local as L           # noqa: E402
import netlog                   # noqa: E402
import security_names as SN     # noqa: E402
import updates as U             # noqa: E402
import web_search as W          # noqa: E402

OPEN = L._open          # the real one: other tests put their stand-in in its place (test_assistant.install)


class Answer:
    """A stand-in for an HTTP answer (urlopen / an opener's open)."""

    def __init__(self, url, body=b"", status=200, headers=None):
        self.url, self.body, self.status, self.headers = url, body, status, headers or {}

    def geturl(self):
        return self.url

    def read(self, n=-1):
        n = len(self.body) if n is None or n < 0 else n
        out, self.body = self.body[:n], self.body[n:]
        return out

    def close(self):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class Lines(unittest.TestCase):

    def test_one_line_host_path_what_for_how_it_ended(self):
        with self.assertLogs("kontor.net", "INFO") as cm:
            netlog.note("update check", "get", "https://api.github.com/repos/o/r/tags?per_page=100#x", ok=True, outcome="200", nbytes=1300,
                        since=time.monotonic(), path=True)
        self.assertEqual(len(cm.records), 1); self.assertEqual(cm.records[0].levelname, "INFO")
        self.assertRegex(cm.records[0].getMessage(), r"^GET api\.github\.com/repos/o/r/tags \(update check\): 200, 1\.3 KB, \d+\.\d s$")
        self.assertNotIn("per_page", cm.output[0])

    def test_without_path_only_the_host(self):
        self.assertEqual(netlog.where("https://de.wikipedia.org/w/index.php?search=Erika+Musterfrau"), "de.wikipedia.org")
        self.assertEqual(netlog.where("https://huggingface.co/a/b/resolve/main/m.gguf?download=1", path=True), "huggingface.co/a/b/resolve/main/m.gguf")
        self.assertEqual(netlog.where(""), "?")
        self.assertEqual(netlog.where("Let's Encrypt"), "Let's Encrypt")              # what another program reaches for Kontor: named

    def test_a_redirect_names_where_it_ended(self):
        with self.assertLogs("kontor.net", "INFO") as cm:
            netlog.note("update download", "GET", "https://github.com/o/r/archive/refs/tags/1.zip", ok=True, outcome="200",
                        via="https://codeload.github.com/o/r/zip/refs/tags/1")
            netlog.note("update check", "GET", "https://github.com/o/r", ok=True, via="https://github.com/o/r/")
        self.assertIn("(update download) via codeload.github.com: 200", cm.output[0])
        self.assertNotIn(" via ", cm.output[1])                                  # the same host: nothing to say

    def test_a_failure_is_a_warning_and_goes_on(self):
        with self.assertLogs("kontor.net", "INFO") as cm, self.assertRaises(urllib.error.HTTPError):
            with netlog.connection("names of securities, 1 ISINs", "POST", "https://api.openfigi.com/v3/mapping"):
                raise urllib.error.HTTPError("https://api.openfigi.com/v3/mapping", 429, "Too Many Requests", {}, None)
        self.assertEqual(cm.records[0].levelname, "WARNING")
        self.assertIn("POST api.openfigi.com (names of securities, 1 ISINs): failed: HTTPError 429", cm.output[0])
        with self.assertLogs("kontor.net", "INFO") as cm:
            with netlog.connection("update check", "git fetch", "https://github.com/o/r.git", path=True) as rec:
                rec["status"], rec["ok"] = "exit 128", False
        self.assertEqual(cm.records[0].levelname, "WARNING"); self.assertIn("GIT FETCH github.com/o/r.git (update check): exit 128", cm.output[0])

    def test_the_lines_of_connections_with_their_traceback(self):
        rows = ["2026-12-01 09:14:02 INFO kontor.app: started\n",
                "2026-12-01 09:14:03 WARNING kontor.net: GET api.github.com (update check): failed: URLError, 0.1 s\n",
                "Traceback (most recent call last):\n",
                "2026-12-01 09:15:00 INFO kontor.network: not this one\n",
                "2026-12-01 09:16:00 INFO kontor.net: GET www.wikidata.org (assistant lookup): 200, 0.4 s\n"]
        self.assertEqual(netlog.lines(rows), [rows[1], rows[2], rows[4]])

    def test_sizes(self):
        self.assertEqual([netlog.size(n) for n in (None, 0, 900, 2048, 5 << 20, 22 << 30)], ["", "0 bytes", "900 bytes", "2.0 KB", "5.0 MB", "22.0 GB"])


class EveryWayOut(unittest.TestCase):
    """Each way out writes its line where the connection is made -- through the stand-ins of the network, so nothing goes out."""

    def test_update_check_and_download(self):
        url = "https://api.github.com/repos/o/r/releases/latest"
        with mock.patch.object(U.urllib.request, "urlopen", lambda req, timeout=None: Answer(url, b'{"tag_name": "1.0"}')), \
                self.assertLogs("kontor.net", "INFO") as cm:
            self.assertEqual(U._get(url), b'{"tag_name": "1.0"}')
            U._get(url, "*/*", "update download")
        self.assertIn("GET api.github.com/repos/o/r/releases/latest (update check): 200, 19 bytes", cm.output[0])
        self.assertIn("(update download)", cm.output[1])

    def test_update_from_a_foreign_host_after_a_redirect(self):
        url = "https://github.com/o/r/archive/refs/tags/1.zip"
        with mock.patch.object(U.urllib.request, "urlopen", lambda req, timeout=None: Answer("https://elsewhere.example/x.zip", b"PK")), \
                self.assertLogs("kontor.net", "INFO") as cm, self.assertRaises(ValueError):
            U._get(url, "*/*", "update download")
        self.assertEqual(cm.records[0].levelname, "WARNING")
        self.assertIn("(update download) via elsewhere.example: failed: ValueError", cm.output[0])

    def test_downloads_of_the_assistant_and_of_kontors_python(self):
        """The line when the answer is closed: how much came, the whole time; Kontor's own Python by its source."""
        url = "https://huggingface.co/org/model-GGUF/resolve/main/model-Q4.gguf"
        body = b"x" * (3 << 20)
        opener = mock.Mock()
        opener.open.side_effect = lambda req, timeout=None: Answer(url, body, headers={"Content-Length": str(len(body))})
        with mock.patch.object(L.urllib.request, "build_opener", lambda *a: opener), self.assertLogs("kontor.net", "INFO") as cm:
            with OPEN(url, L.HF) as r:
                self.assertEqual(r.status, 200); self.assertEqual(r.headers["Content-Length"], str(3 << 20))       # the answer's own
                while r.read(1 << 20):
                    pass
            with OPEN("https://github.com/astral-sh/python-build-standalone/releases/download/1/cpython.tar.gz", L.GITHUB) as r:
                r.read()
        self.assertEqual([x.levelname for x in cm.records], ["INFO", "INFO"])
        self.assertRegex(cm.output[0], r"GET huggingface\.co/org/model-GGUF/resolve/main/model-Q4\.gguf \(assistant: program and models\): 200, 3\.0 MB, \d+\.\d s$")
        self.assertIn("(Kontor's own Python)", cm.output[1])

    def test_a_download_that_breaks_or_stops_is_a_failure(self):
        url = "https://huggingface.co/org/model-GGUF/resolve/main/model-Q4.gguf"

        class Breaks(Answer):
            def read(self, n=-1):
                if self.body:
                    self.body = b""
                    return b"x" * 1024
                raise ConnectionResetError("gone")
        opener = mock.Mock()
        opener.open.side_effect = lambda req, timeout=None: Breaks(url, b"x", headers={"Content-Length": str(5 << 30)})
        with mock.patch.object(L.urllib.request, "build_opener", lambda *a: opener), self.assertLogs("kontor.net", "INFO") as cm:
            with self.assertRaises(ConnectionResetError), OPEN(url, L.HF) as r:
                while r.read(1 << 20):
                    pass
            with self.assertRaises(KeyboardInterrupt), OPEN(url, L.HF) as r:          # stopped from outside (the user's stop)
                r.read(1 << 20)
                raise KeyboardInterrupt()
            with OPEN(url, L.HF) as r:                                                  # closed early, nothing broke
                r.read(1 << 20)
        self.assertEqual([x.levelname for x in cm.records], ["WARNING"] * 3)
        self.assertIn("200, 1.0 KB of 5.0 GB, failed: ConnectionResetError", cm.output[0])
        self.assertIn("200, 1.0 KB of 5.0 GB, failed: KeyboardInterrupt", cm.output[1])
        self.assertTrue(cm.output[2].endswith("s") and "1.0 KB of 5.0 GB" in cm.output[2] and "failed" not in cm.output[2])
        opener.open.side_effect = urllib.error.HTTPError(url, 404, "Not Found", {}, None)
        with mock.patch.object(L.urllib.request, "build_opener", lambda *a: opener), self.assertLogs("kontor.net", "INFO") as cm, \
                self.assertRaises(urllib.error.HTTPError):
            OPEN(url, L.HF)
        self.assertIn("failed: HTTPError 404", cm.output[0])

    def test_openfigi_says_how_many_never_which(self):
        isins = ["DE000TEST0001", "US00TEST0002"]
        jobs = [{"idType": "ID_ISIN", "idValue": i} for i in isins]
        seen, opener = [], mock.Mock()
        opener.open.side_effect = lambda req, timeout=None: seen.append(req) or Answer(SN.URL, b"[]")
        with mock.patch.object(SN.urllib.request, "build_opener", lambda *a: opener), self.assertLogs("kontor.net", "INFO") as cm:
            self.assertEqual(SN._post(jobs), [])
        self.assertIn("POST api.openfigi.com/v3/mapping (names of securities, 2 ISINs): 200, 2 bytes", cm.output[0])
        for i in isins:
            self.assertNotIn(i, cm.output[0])
        # under the plain name the internet search sends -- nothing about Kontor (the review before 3.18.0)
        self.assertEqual((seen[0].get_header("User-agent"), SN.AGENT, seen[0].full_url, seen[0].get_method()), (W.NEUTRAL_AGENT, W.NEUTRAL_AGENT, SN.URL, "POST"))
        self.assertNotIn("kontor", json.dumps(seen[0].header_items()).lower())

    def test_openfigi_follows_no_redirect(self):
        """A redirect is followed nowhere -- before, urlopen went there first and the host was looked at afterwards: it ends the
        lookup as an error, in the log. (Python's own opener would go: a GET to the other host.)"""
        req = urllib.request.Request(SN.URL, data=b"[]", method="POST")
        hdrs = email.message.Message()
        hdrs["Location"] = "https://elsewhere.example/v3/mapping"
        opener = urllib.request.build_opener(SN._NoRedirect)
        for code in (301, 302, 303, 307, 308):
            with self.assertRaises(urllib.error.HTTPError) as cm:
                opener.error("http", req, io.BytesIO(b""), code, "Moved", hdrs)
            self.assertEqual(cm.exception.code, code)
        self.assertIsNotNone(urllib.request.HTTPRedirectHandler().redirect_request(req, io.BytesIO(b""), 302, "Found", hdrs, hdrs["Location"]))
        gone = mock.Mock()
        gone.open.side_effect = urllib.error.HTTPError(SN.URL, 302, "Found", hdrs, None)
        with mock.patch.object(SN.urllib.request, "build_opener", lambda *a: self.assertEqual(a, (SN._NoRedirect,)) or gone), \
                self.assertLogs("kontor.net", "INFO") as cm, self.assertRaises(urllib.error.HTTPError):
            SN.lookup(["DE0007164600"], sleep=lambda s: None)
        self.assertEqual(cm.records[0].levelname, "WARNING")
        self.assertIn("POST api.openfigi.com/v3/mapping (names of securities, 1 ISINs): failed: HTTPError 302", cm.output[0])
        self.assertNotIn("elsewhere", cm.output[0])


class Sealed(W.Reader):
    """The sealed reader with a stand-in for web_reader.py: a Python that hands back the answer given."""

    def __init__(self, answer, fail=None, sleep=0):
        super().__init__("", lambda: "off")
        self.answer, self.fail, self.sleep = answer, fail, sleep

    def command(self):
        if self.fail:
            raise self.fail
        return [sys.executable, "-I", "-c", "import sys, time; sys.stdin.read(); time.sleep(%s); sys.stdout.write(%r)" % (self.sleep, json.dumps(self.answer))]


class TheSealedReader(unittest.TestCase):

    def test_a_lookup_only_the_host(self):
        req = {"url": "https://de.wikipedia.org/w/index.php?search=Erika+Musterfrau+Darlehen", "hosts": ["de.wikipedia.org"], "timeout": 5}
        with self.assertLogs("kontor.net", "INFO") as cm:
            res = Sealed({"ok": True, "status": 200, "url": req["url"], "data": "…"}).run(req, None)
        self.assertTrue(res["ok"])
        self.assertRegex(cm.output[0], r"INFO:kontor\.net:GET de\.wikipedia\.org \(assistant lookup\): 200, \d+\.\d s$")
        for word in ("Musterfrau", "Darlehen", "index.php", "search"):
            self.assertNotIn(word, cm.output[0])

    def test_a_question_to_claude_never_the_key_or_the_question(self):
        key = "sk-ant-api03-" + "x" * 40
        req = {"url": "https://api.anthropic.com/v1/messages", "key": key, "body": json.dumps({"messages": [{"role": "user", "content": "Zinsen 2027?"}]})}
        with self.assertLogs("kontor.net", "INFO") as cm:
            Sealed({"ok": True, "status": 200, "data": {}}).run(req, None)
        self.assertIn("POST api.anthropic.com (question to Claude): 200", cm.output[0])
        self.assertNotIn(key, cm.output[0]); self.assertNotIn("Zinsen", cm.output[0]); self.assertNotIn("/v1/messages", cm.output[0])

    def test_the_price_index_and_a_refusal(self):
        req = {"url": "https://api.statistiken.bundesbank.de/rest/data/BBDP1/M.DE.N.VPI.C.A00000.I20.A", "timeout": 5}
        with self.assertLogs("kontor.net", "INFO") as cm:
            res = Sealed({"ok": False, "error": "http", "status": 503})(req)                 # the price index: a call, no stop
        self.assertFalse(res["ok"]); self.assertEqual(cm.records[0].levelname, "WARNING")
        self.assertIn("GET api.statistiken.bundesbank.de (price index): failed: http 503", cm.output[0])

    def test_the_data_warehouse_only_the_host(self):
        import test_warehouse as D
        import warehouse
        key = {"email": D.SERVICE, "id": "ab12cd34", "pem": D.key_text(), "project": ""}
        token = "ya29." + "x" * 40
        for req, line in ((warehouse.token_request(key, 1.8e9), "POST oauth2.googleapis.com (data warehouse): 200"),
                          (warehouse.query_request(D.CONF, token, "state", {"von": "2026-01-01", "bis": "2026-10-31"}), "POST bigquery.googleapis.com (data warehouse): 200"),
                          (warehouse.table_request(D.CONF, token), "GET bigquery.googleapis.com (data warehouse): 200")):
            reader = Sealed({"ok": True, "status": 200, "data": {}}); reader.why = "data warehouse"
            with self.assertLogs("kontor.net", "INFO") as cm:
                reader(req)
            self.assertIn(line, cm.output[0])
            for word in (token, "assertion", "muster-dwh", "kontor_salden", "2026-01-01", "SELECT", D.SERVICE):
                self.assertNotIn(word, cm.output[0])

    def test_ended_without_an_answer_is_not_never_started(self):
        """The reader ran and handed nothing back: said as that -- "failed: start" was said before, as if nothing had gone out."""
        req = {"url": "https://api.anthropic.com/v1/messages", "key": "sk-ant-api03-" + "x" * 40, "body": "{}", "timeout": 5}
        with self.assertLogs("kontor.net", "INFO") as cm, self.assertLogs("kontor.assistant", "WARNING"):
            res = Sealed(None).run(req, None)
        self.assertEqual(res, {"ok": False, "error": "ended"})
        self.assertEqual(cm.records[0].levelname, "WARNING")
        self.assertIn("POST api.anthropic.com (question to Claude): failed: ended", cm.output[0])

    def test_not_even_started_still_in_the_log(self):
        req = {"url": "https://www.wikidata.org/w/api.php?search=x"}
        with self.assertLogs("kontor.net", "INFO") as cm, self.assertRaises(W.WebError):
            Sealed({}, fail=W.WebError("no sandbox", "start")).run(req, None)
        self.assertIn("GET www.wikidata.org (assistant lookup): failed: start", cm.output[0])
        with self.assertLogs("kontor.net", "INFO") as cm:
            res = Sealed({"ok": True}, sleep=10).run({"url": "https://www.wikidata.org/", "timeout": 20}, threading_event_set())
        self.assertEqual(res, {"ok": False, "error": "stopped"}); self.assertIn("failed: stopped", cm.output[0])


class ThePage(unittest.TestCase):
    """The log page (logLines in web/app.js, run in node): every line of kontor.net set apart in every view, "Internet" shows
    only those -- a traceback under one of them stays with it."""

    def test_set_apart_and_alone(self):
        node = shutil.which("node")
        if not node:
            self.skipTest("node not installed")
        src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "web", "app.js"), encoding="utf-8").read()
        a, b = src.index("const LOG_RANK = "), src.index("async function vProtokoll()")
        lines = ["2026-12-01 09:14:02 INFO kontor.app: started",
                 "2026-12-01 09:14:03 INFO kontor.net: GET api.github.com/repos/o/r/tags (update check): 200, 1.2 KB, 0.3 s",
                 "2026-12-01 09:15:00 DEBUG kontor.core: detail",
                 "2026-12-01 09:22:05 WARNING kontor.net: POST api.tavily.com (assistant lookup): failed: URLError, 0.4 s",
                 "Traceback (most recent call last):",
                 "2026-12-01 09:23:00 ERROR kontor.app: <b>broken</b>"]
        js = (src[a:b] + "\nconst esc = s => String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');"
              "\nconst L = JSON.parse(require('fs').readFileSync(0, 'utf8'));"
              "\nconsole.log(JSON.stringify([0, 1, 2, 'net'].map(m => logLines(L, m).split('\\n'))));")
        got = subprocess.run([node, "-e", js], input=json.dumps(lines), capture_output=True, text=True, timeout=60)
        self.assertEqual(got.returncode, 0, got.stderr[-600:])
        every, notes, problems, net = json.loads(got.stdout)
        self.assertEqual(len(every), 6); self.assertEqual(len(notes), 5)
        self.assertEqual([x.split('">')[0] for x in every], ['<span class="lg-info', '<span class="lg-info lg-net', '<span class="lg-debug',
                                                            '<span class="lg-warning lg-net', '<span class="lg-warning lg-net', '<span class="lg-error'])
        self.assertEqual(len(problems), 3); self.assertIn("lg-net", problems[0]); self.assertIn("&lt;b&gt;broken", problems[2])
        self.assertEqual(len(net), 3); self.assertTrue(all("lg-net" in x for x in net)); self.assertIn("Traceback", net[2])


def threading_event_set():
    import threading
    e = threading.Event()
    e.set()
    return e


if __name__ == "__main__":
    unittest.main()
