"""Attacks on Kontor and attempts to wreck it (the user, 2026-12-11: the nights ran green almost always -- no program is
perfect, so the testing was not hard enough: rare and odd cases, security checks, attacks, attempts to break the program).
One world, its service on a free port, signed in; a random order of attacks, each case a seed. After every attack:

  * an answer always comes: no request ends the connection unanswered or crashes its handler, none hangs; never a service
    error (500), never Python's own text in an error (a traceback, "invalid literal for int()"); every answer carries the
    security headers; JSON as a browser reads it;
  * what must be refused is refused -- and then nothing changed (Kontor's files, MoneyMoney) and the answer holds nothing of
    the data: without a session, with a forged or stale one, without the CSRF token, from a foreign page (Origin), under a
    foreign name (Host: DNS rebinding), passed on by a proxy, from another device without its passkey (what stays at the Mac,
    every change), in the demo (never the real data);
  * nothing leaves this machine, no program is started, no file outside Kontor's folder is written or removed: every path in
    the attacks points into a canary folder, whose one file must stay as it is;
  * MoneyMoney gets nothing but what Kontor may write (a category that is there, a booking into an account without a bank);
  * Kontor keeps working: damaged files and a restart -- it opens again or says why (what did not read is set aside, the rest
    intact); at the end of each case the report builds, every request of the pages answers and a restart opens the same data.

The attacks (Attack.play): malformed HTTP at the socket; well-formed requests with one fault each (session, CSRF, Origin,
Host, proxy); hostile values in every field of every request (read from the service's code) and in queries; another device;
the demo; uploads with hostile names and contents (receipts, balances, packages, a backup changed by a byte); slow and many
connections; requests side by side; damaged and swapped files with a restart; the parsers on their own (CBOR, DER, passkey
signatures, Excel, CSV, backups) with mutated input.

Every run: 3 short fixed cases (KONTOR_ATTACK_SEEDS; 12 attacks); at night (nightly.yml) 100 fixed ones and new ones until the
time is up, 40 attacks each (KONTOR_ATTACK_STEPS). A failure names its case ("seed …"; KONTOR_FUZZ_SEED=<number> runs it
again) and the attacks up to it."""
import base64
import copy
import errno
import hashlib
import io
import json
import os
import random
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import traceback
import unittest
import urllib.parse
import warnings
import zipfile
from unittest import mock
from xml.sax.saxutils import escape

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))
__import__("program")  # the program's parts on the path (src/<area>/), also when run alone
import fixtures as F                  # noqa: E402
import accounting_files               # noqa: E402
import accounting_worlds as AW        # noqa: E402
import data_worlds as D               # noqa: E402
import categorize                     # noqa: E402
import doc_links                      # noqa: E402
import einvoice_read                  # noqa: E402
import einvoices                      # noqa: E402
from mm_bridge import as_read          # noqa: E402
import history_import                 # noqa: E402
import receipt_text                   # noqa: E402
import service                        # noqa: E402
import standby                        # noqa: E402
import storage                        # noqa: E402
import table_text                     # noqa: E402
import webauthn as W                  # noqa: E402
from service import App, make_handler  # noqa: E402
from test_data_worlds import PASSWORD, Running, get_requests, no_nan  # noqa: E402
from test_passkeys import RP, ORIGIN, SoftKey, cbor, der  # noqa: E402
from test_settings_values import NothingOut, page_fields  # noqa: E402
from test_tables import SHARED, SHEET, book  # noqa: E402

FOUND = [476756917, 353494437, 448713637, 512862266, 9787271, 322045236]          # cases a night found -- once fixed, their number goes here; 3.18.42: a whole request
# with a harmless line more or HTTP/1.2 did as asked (taken for an attack that changed files), a file half written copied;
# night of 3.18.178: an amount filter of -1e308 (in cents no number) a fault
OWN = ("/api/session",)                 # what answers without a session
SIGN_IN = frozenset(service.SIGN_IN)
# Python's own words in an error a page could show (Kontor says it in its own; an id that is no number gets "Ungültige Umsätze")
PY_TEXT = re.compile(r"Traceback|File \"|invalid literal for|could not convert|object has no attribute|is not subscriptable|"
                     r"object is not iterable|NoneType|unhashable type|unsupported operand|codec can't|not supported between|"
                     r"argument must be|positional argument|required argument|index out of range|maximum recursion|"
                     r"KeyError|TypeError|AttributeError|IndexError|ZeroDivisionError|division by zero|math domain|"
                     r"is out of range|must be in \d|Invalid isoformat|Expecting value|Unterminated string|Extra data|"
                     r"Invalid control character|Invalid \\\\escape|Stack overflow")
# what Kontor runs itself: the encryption of its folder, the look whether Time Machine leaves it out and whether the disk is encrypted
# (not there on Linux)
OWN_PROGRAMS = {"openssl": None, "tmutil": ("isexcluded", "destinationinfo"), "fdesetup": ("status",)}
SECURITY_HEADERS = {"x-content-type-options": "nosniff", "x-frame-options": "DENY"}
# requests that act on this Mac (start a program, open a window, go out to the internet, end the session, wipe or move the
# data): never sent with a session that may do them -- only as attacks that must be refused (no session, another device ...)
ACTS = frozenset(("/api/lock", "/api/password", "/api/reset", "/api/uninstall", "/api/key/renew", "/api/update/check", "/api/update/install",
                  "/api/file/choose", "/api/file/open", "/api/file/reveal", "/api/receipts/open", "/api/mac-app/open", "/api/timemachine-exclusion",
                  "/api/history/mm-reveal", "/api/history/mm-import", "/api/quit", "/api/touchid", "/api/touchid/switch", "/api/securities/lookup",
                  "/api/assistant/check", "/api/assistant/update-all", "/api/assistant/runtime/install", "/api/assistant/runtime/remove",
                  "/api/assistant/model/files", "/api/assistant/model/download", "/api/assistant/model/cancel", "/api/assistant/model/delete",
                  "/api/assistant/web", "/api/assistant/server", "/api/assistant/load", "/api/python", "/api/remote", "/api/remote/acl",
                  "/api/devices/pair", "/api/devices/set", "/api/devices/remove", "/api/pair/begin", "/api/pair/finish",
                  # the settings themselves: every value of every setting is test_settings_values' (places on this Mac among them)
                  "/api/config", "/api/package/import", "/api/assistant/settings", "/api/backup/restore", "/api/receipts/link"))
EVERY = sorted(service.DEMO_GET | service.DEMO_POST | service.DEMO_NEVER)
GETS = sorted(service.DEMO_GET | {"/api/log", "/api/actions", "/api/offline/verifier", "/api/timemachine", "/api/python", "/api/devices", "/api/update/status", "/api/setup/steps",
                                   "/api/history/mm-status", "/api/assistant/memory", "/api/diagnostics", "/api/properties/file", "/api/investments/file",
                                   "/api/properties/documents", "/api/investments/documents"})
POSTS = sorted(p for p in EVERY if p not in service.DEMO_GET or p in service.DEMO_POST)
QUERY_KEYS = ["account", "after", "all", "area", "base", "calculation", "categories", "cf_area", "cf_months", "cf_rows", "conversation",
              "counted", "dep", "direction", "doc", "entity", "files", "fresh", "from", "id", "ids", "job", "lang", "level", "limit", "max", "min", "mode",
              "n", "name", "names", "net", "open", "q", "q_any", "q_in", "q_not", "q_whole", "real", "source", "to", "uncategorized", "with_receipt", "with_uncategorized",
              "without_receipt", "year"]


def steps_per_case():
    env = os.environ.get
    if env("KONTOR_ATTACK_STEPS"):
        return int(env("KONTOR_ATTACK_STEPS"))
    return 40 if env("KONTOR_FUZZ_MINUTES") or env("KONTOR_FUZZ_SEED") or env("KONTOR_FUZZ_RANDOM") else 12


def hostile_strings(canary):
    """Texts as an attacker sends them: paths out of every folder (all into the canary folder), commands for a shell, AppleScript
    and JavaScript, markup, format strings, header lines, Unicode at its edges, very long, numbers and dates as texts."""
    c = os.path.join(canary, "pwned")
    return ["", " ", "\x00", "a\x00b", "\ud800", "x\udfffy", "\ufeff", "\u202egnp.exe", "e\u0301" * 400, "\u200d" * 50, "\u2028\u2029",
            "１２３", "٣", "\U0001F600" * 2000, "a" * 70000, "<script>alert(1)</script>", "\"><img src=x onerror=alert(1)>", "</script>",
            "javascript:alert(1)", "{0}{1}%s%d%n%(x)s", "{{7*7}}${7*7}", "' OR '1'='1' --", "'; DROP TABLE x; --",
            "\" & (do shell script \"touch %s\") & \"" % c, "'); ObjC.import('stdlib'); $.system('touch %s'); ('" % c,
            "$(touch %s)" % c, "`touch %s`" % c, "; touch %s" % c, "| touch %s" % c, "../" * 12 + c.lstrip("/"), c, canary,
            "..\\" * 8 + c, "file://" + c, "~/", "/etc/passwd", "/", ".", "..", "....//....//", "%2e%2e%2f%2e%2e%2f", c + "\x00.pdf",
            "x\r\nSet-Cookie: kontor_session=evil", "x\nX-Injected: 1", "CON", "NUL", "C:\\Windows", "__proto__", "constructor",
            "null", "true", "[]", "{}", "NaN", "Infinity", "-0", "1e999", "0x10", "1_000", " 7 ", "+5", "(a+)+$", "a" * 30000 + "!",
            "0000-00-00", "2026-02-29", "2026-02-30", "9999-12-31T23:59:59Z", "-2026-01-01", "Lebenshaltung\\..\\..", "\\\\server\\share"]


NUMBERS = [0, -0.0, -1, 1, 2, 2 ** 31, 2 ** 53 + 1, 2 ** 63, 10 ** 299, -10 ** 299, 1e308, -1e308, 5e-324, 0.1, 0.005, 1.005, 1e-9,
           99999999.995, -0.01, 12345678901234567890]


def deep(n):
    x = []
    for _ in range(n):
        x = [x]
    return x


STRUCTURES = [None, True, False, [], {}, deep(40), [None] * 3000, {str(i): i for i in range(2000)}, {"__proto__": {"admin": True}},
              {"": None}, [[], {}, [None]], {"a": {"b": {"c": {"d": "e"}}}}]


class Reply:
    """An answer read off the socket."""

    def __init__(self, raw, seconds, timed_out=False):
        self.raw, self.seconds, self.timed_out = raw, seconds, timed_out
        self.code, self.headers, self.body, self.status_line = None, {}, b"", ""
        head, sep, body = raw.partition(b"\r\n\r\n")
        m = re.match(rb"HTTP/1\.[01] (\d{3})", head)
        if m and sep:
            self.code, self.body = int(m.group(1)), body
            lines = head.split(b"\r\n")
            self.status_line = lines[0].decode("latin-1")
            for line in lines[1:]:
                k, _, v = line.decode("latin-1").partition(":")
                self.headers.setdefault(k.strip().lower(), []).append(v.strip())

    def header(self, name):
        return (self.headers.get(name) or [""])[0]

    def json(self):
        return no_nan(self.body.decode("utf-8") or "{}")

    def __repr__(self):
        return "%s %s" % (self.code, self.body[:300])


def exchange(port, data, timeout=30.0, close_write=True):
    """Bytes to Kontor's port, everything it answers (it ends the connection after one answer: HTTP/1.0)."""
    t0 = time.monotonic()
    s = socket.create_connection(("127.0.0.1", port), timeout=timeout)
    out, timed_out = b"", False
    try:
        s.sendall(data)
        if close_write:
            try:
                s.shutdown(socket.SHUT_WR)
            except OSError as e:        # (Kontor ended the connection already, e.g. refusing what it did not read: what it sent is read below)
                if e.errno != errno.ENOTCONN:
                    raise
        while True:
            b = s.recv(262144)
            if not b:
                break
            out += b
    except socket.timeout:
        timed_out = True
    except (ConnectionResetError, BrokenPipeError):
        pass
    finally:
        s.close()
    return Reply(out, time.monotonic() - t0, timed_out)


def http(method, path, headers=(), body=b"", version="HTTP/1.1"):
    lines = ["%s %s %s" % (method, path, version)] + ["%s: %s" % (k, v) for k, v in headers]
    return ("\r\n".join(lines) + "\r\n\r\n").encode("latin-1", "replace") + body


STANDBY_PROXY = ["X-Forwarded-For", "Forwarded", "Tailscale-User-Login", "X-Real-IP", "CF-Connecting-IP", "X-Forwarded-Host"]
STANDBY_PATHS = ["/", "/", "/", "/start", "/start", "/api/session", "/api/status", "/api/quit", "/api", "/apix", "/API/session", "/index.html",
                 "/app.js", "/?a=1", "/start?x=1", "/%2e%2e/", "/docs/img/de/x.png", "*", "javascript:alert(1)", "/<script>alert(1)</script>",
                 "/" + "a" * 5000, "/" + "a" * 70000]


def standby_request(rnd, port):
    """A random request at the page that waits while Kontor is quit (standby.py), and whether it must start Kontor -- said here
    in the rules' own words, apart from the program: a page opened by you (a navigation no other website made, no prefetch;
    a GET asking for a page where a browser sends no such lines) or its button (a POST to /start from its own origin), under a
    name of this Mac, without a proxy's lines, no line twice that must be there once."""
    pick = lambda *xs: rnd.choice(xs)
    method = rnd.choices(["GET", "POST", "HEAD", "PUT", "OPTIONS", "BREW", "get"], [6, 3, 1, 1, 1, 1, 1])[0]
    version = rnd.choices(["HTTP/1.1", "HTTP/1.0", "HTTP/2.0", "HTTP/1.x"], [8, 2, 1, 1])[0]
    path = rnd.choice(STANDBY_PATHS)
    good, host = rnd.choice([(True, "127.0.0.1:%d" % port), (True, "localhost:%d" % port), (True, "kontor.localhost:%d" % port), (True, "[::1]:%d" % port),
                             (True, "127.0.0.1"), (False, "evil.example"), (False, "127.0.0.1:%d@evil.example" % port), (False, "127.0.0.1.nip.io:%d" % port),
                             (False, None)])
    h = []
    if host is not None:
        h.append(("Host", host))
    for name, values in (("Sec-Fetch-Site", ["none", "same-origin", "same-site", "cross-site", "NONE", "Same-Origin", ""]),
                         ("Sec-Fetch-Mode", ["navigate", "cors", "no-cors", "same-origin", "NAVIGATE", ""]),
                         ("Sec-Fetch-Dest", ["document", "iframe", "empty", "script", "DOCUMENT"]),
                         ("Accept", ["text/html,application/xhtml+xml", "*/*", "application/json", "TEXT/HTML"]),
                         ("Origin", ["http://%s" % host, "http://evil.example", "null", "https://127.0.0.1:%d" % port, "http://127.0.0.1:%d" % port])):
        if rnd.random() < 0.6:
            h.append((name, rnd.choice(values)))
    if rnd.random() < 0.15:
        h.append(pick(("Sec-Purpose", "prefetch"), ("Sec-Purpose", "prefetch;prerender"), ("Purpose", "prefetch"), ("X-Purpose", "preview"), ("X-Moz", "prefetch"), ("Sec-Purpose", "")))
    if rnd.random() < 0.1:
        h.append((rnd.choice(STANDBY_PROXY), "100.64.0.%d" % rnd.randint(1, 254)))
    if rnd.random() < 0.08 and h:
        k, v = rnd.choice(h)
        h.append((k, rnd.choice([v, "x"])))
    if rnd.random() < 0.05:
        h.append(("Transfer-Encoding", "chunked"))
    if rnd.random() < 0.3:
        h.append(("User-Agent", "Mozilla/5.0"))
    body = b""
    if method == "POST":
        body = rnd.choice([b"", b"{}", b"x" * 3000, b"x" * 5000])
        cl = rnd.choices([str(len(body)), None, "abc", "-1", "99999"], [6, 2, 1, 1, 1])[0]
        if cl is not None:
            h.append(("Content-Length", cl))
    rnd.shuffle(h)
    raw = http(method, path, h, body, version=version)
    # the rules, in their own words
    names = [k.lower() for k, _ in h]
    get = lambda n: next((v for k, v in h if k.lower() == n), None)
    lower = lambda n: (get(n) or "").strip().lower()
    want = method in ("GET", "POST") and version in ("HTTP/1.0", "HTTP/1.1") and len(raw.split(b"\r\n", 1)[0]) <= 65536
    want = want and good and "transfer-encoding" not in names and not any(n in [x.lower() for x in STANDBY_PROXY] for n in names)
    want = want and not any(names.count(n) > 1 for n in ("host", "content-length", "origin", "sec-fetch-site", "sec-fetch-mode", "sec-fetch-dest"))
    target = path.split("?", 1)[0]
    if want and method == "POST":
        cl = get("content-length")
        length_ok = cl is None or (cl.isdigit() and int(cl) <= standby.BODY_MAX)
        want = length_ok and target == "/start" and get("origin") == "http://%s" % host and lower("sec-fetch-site") in ("", "same-origin")
    elif want:
        page = lower("sec-fetch-mode") == "navigate" if lower("sec-fetch-mode") else "text/html" in lower("accept")
        prefetch = any(n in ("purpose", "sec-purpose", "x-purpose", "x-moz") and re.search("prefetch|preview|prerender", v, re.I) for n, v in ((k.lower(), v) for k, v in h))
        want = not target.startswith("/api/") and page and lower("sec-fetch-dest") in ("", "document") and not prefetch and lower("sec-fetch-site") in ("", "none", "same-origin")
    label = "%s %s %s [%s]" % (method, path[:30], version, ", ".join("%s: %s" % (k, v[:30]) for k, v in h))
    return raw, want, label


class Attack:
    """One world, one service, a random order of attacks -- each checked."""

    def __init__(self, t, seed):
        self.t, self.seed = t, seed
        self.rnd = random.Random("attacks %d" % seed)
        self.rnd_standby = random.Random("standby %d" % seed)        # (its own: the attacks of a case stay as they were before it)
        self.sb = None                                               # the page of a quit Kontor: (folder, server, thread)
        self.w = D.World(seed=seed)
        self.canary = tempfile.mkdtemp(prefix="kontor-canary-")
        with open(os.path.join(self.canary, "keep.txt"), "w") as f:
            f.write("canary %d" % seed)
        self.strings = hostile_strings(self.canary)
        self.steps, self.crashes, self.started = [], [], []
        self.bridges = []
        made = self.w.bridge

        def bridge(dry_run=True, timeout=0):        # every bridge kept, for what it wrote
            b = made(dry_run, timeout)
            self.bridges.append(b)
            return b
        self.w.bridge = bridge
        self.cats = {x["id"]: {x.get("categoryPath") or ""} for x in self.w.txs}
        self.none = {categorize.norm_cat(as_read(n)) for n, _i, _g, extra in self.w.cats if extra.get("default")}
        self.seen_written = 0
        self.remote = [False]
        self._loop, self._tls = service.auth.is_loopback, service.tls_connection
        loop = self._loop
        service.auth.is_loopback = lambda addr: not self.remote[0] and loop(addr)    # "another device": the same socket, seen as from elsewhere
        self._popen = subprocess.Popen.__init__

        def popen(proc, args, *a, **kw):            # no program is started by an attack -- but Kontor's own helpers (OWN_PROGRAMS)
            argv = [str(x) for x in args] if isinstance(args, (list, tuple)) else str(args).split()
            prog = os.path.basename(argv[0]) if argv else ""
            if prog in OWN_PROGRAMS and (OWN_PROGRAMS[prog] is None or (argv[1:2] and argv[1] in OWN_PROGRAMS[prog])) and self.canary not in " ".join(argv):
                return real_popen(proc, args, *a, **kw)
            self.started.append((args, self.steps[-1] if self.steps else ""))
            raise FileNotFoundError(2, "no such program in this test", prog)
        real_popen = self._popen
        subprocess.Popen.__init__ = popen
        self.out = NothingOut().__enter__()
        try:
            self.run = Running(self.w)
        except BaseException:
            self.close_guards()
            raise
        self.watch(self.run)
        self.markers = self.secret_markers()
        self.early = tempfile.mkdtemp(prefix="kontor-early-")      # Kontor's files as the case began: older copies for "damage"
        shutil.rmtree(self.early)
        shutil.copytree(self.run.dir, self.early)

    # -- the service ----------------------------------------------------------------------------------------------------
    def watch(self, run):
        def handle_error(request, address):         # a handler that crashed: its connection ended without an answer
            tb = traceback.format_exc()
            if not re.search(r"(BrokenPipe|ConnectionReset|ConnectionAborted)Error[^\n]*\n?$", tb.strip()):
                self.crashes.append(tb)
        run.srv.handle_error = handle_error

    @property
    def port(self):
        return self.run.srv.server_address[1]

    def cookie(self):
        for h in self.run.opener.handlers:
            for c in getattr(h, "cookiejar", ()):
                if c.name == "kontor_session":
                    return c.value
        return ""

    def close_guards(self):
        service.auth.is_loopback = self._loop
        service.tls_connection = self._tls
        subprocess.Popen.__init__ = self._popen
        self.out.__exit__(None, None, None)

    def close(self):
        try:
            self.standby_down()
            self.run.close()
        finally:
            self.close_guards()
            shutil.rmtree(self.canary, ignore_errors=True)
            shutil.rmtree(self.early, ignore_errors=True)
            if getattr(self, "home", None):
                shutil.rmtree(self.home, ignore_errors=True)

    def secret_markers(self):
        """What only the data hold -- never in an answer to anyone not signed in: account ids, the session itself."""
        out = [a["uuid"] for a in self.w.accounts][:12] + [self.cookie(), self.run.csrf]
        return [m for m in out if m and len(m) >= 12]

    def note(self, what):
        self.steps.append(what)

    def where(self):
        return "%s; attacks: %s" % (self.w.describe(), " → ".join(self.steps[-20:]))

    def quiet(self):
        """No sync and no report under way (what an earlier attack started writes its files when it ends)."""
        until = time.monotonic() + 120
        busy = lambda: self.run.app.running or self.run.app.rebuild_running or self.run.app.rebuild_pending or \
            any(t.name in ("kontor-cache-save", "receipt-hints") and t.is_alive() for t in threading.enumerate())      # (MoneyMoney's data, kept after a sync; what a receipt loaded before proposes, read behind the answer)
        while time.monotonic() < until and busy():
            time.sleep(0.05)

    def snapshot(self, settle=False):
        """Kontor's files, byte for byte, and how much MoneyMoney was asked to write."""
        if settle:
            self.quiet()
        files = {}
        for root, _dirs, names in os.walk(self.run.dir):
            for n in names:
                p = os.path.join(root, n)
                try:
                    with open(p, "rb") as f:
                        files[os.path.relpath(p, self.run.dir)] = hashlib.sha256(f.read()).hexdigest()
                except OSError:
                    files[os.path.relpath(p, self.run.dir)] = None
        return files, sum(len(b.written) for b in self.bridges)

    # -- what every answer must be ----------------------------------------------------------------------------------------
    def answered(self, r, what, own_text=True, line=True):
        t = self.t
        t.assertFalse(self.crashes, "%s: a handler crashed -- %s" % (what, self.crashes[-1][-1500:] if self.crashes else ""))
        t.assertFalse(r.timed_out, "%s: no answer within %.0f s" % (what, r.seconds))
        if not line:                                 # junk that is no HTTP/1 request: no answer, or a refusal -- never a crash, never data
            self.t.assertFalse(r.raw[:1] in (b"{", b"<") or r.code is not None and r.code < 400, "%s: answered: %r" % (what, r.raw[:200]))
            if r.code is None:
                return
        t.assertIsNotNone(r.code, "%s: the connection ended without an answer (%r)" % (what, r.raw[:200]))
        t.assertLess(r.code, 500 if r.code not in (501, 502, 505) else 600, "%s: %r" % (what, r))
        for k, v in SECURITY_HEADERS.items():
            t.assertEqual(r.header(k), v, "%s: header %s missing (%s)" % (what, k, r.status_line))
        t.assertIn("frame-ancestors 'none'", r.header("content-security-policy"), "%s: no CSP (%s)" % (what, r.status_line))
        text = r.body.decode("utf-8", "replace")
        t.assertNotIn("Traceback", text, what)
        if r.header("content-type").startswith("application/json"):
            try:
                body = r.json()
            except ValueError as e:
                t.fail("%s: an answer no browser reads (%s): %r" % (what, e, r.body[:200]))
            if own_text and r.code >= 400 and isinstance(body, dict) and isinstance(body.get("error"), str):
                t.assertIsNone(PY_TEXT.search(body["error"]), "%s: Python's own text in the error: %r" % (what, body["error"][:300]))
        self.canary_intact(what)

    def canary_intact(self, what):
        names = sorted(os.listdir(self.canary))
        self.t.assertEqual(names, ["keep.txt"], "%s: a file written into the canary folder: %s" % (what, names))
        with open(os.path.join(self.canary, "keep.txt")) as f:
            self.t.assertEqual(f.read(), "canary %d" % self.seed, "%s: the canary file was changed" % what)
        self.t.assertFalse(self.started, "%s: a program was started: %s" % (what, self.started[-1:]))

    def refused(self, r, what, before):
        """Refused: an error, nothing changed, nothing of the data in the answer, no session handed out."""
        t = self.t
        self.answered(r, what, own_text=False)
        t.assertGreaterEqual(r.code, 400, "%s: not refused: %r" % (what, r))
        self.unchanged(before, what)
        text = r.body.decode("utf-8", "replace")
        for m in self.markers:
            t.assertNotIn(m, text, "%s: the answer holds the data (%s…)" % (what, m[:8]))
        for c in r.headers.get("set-cookie", []):
            t.assertTrue(c.startswith("kontor_session=;"), "%s: a session handed out: %s" % (what, c[:40]))

    def unchanged(self, before, what):
        files, written = self.snapshot()
        changed = sorted(k for k in set(files) | set(before[0]) if files.get(k) != before[0].get(k))
        self.t.assertEqual(changed, [], "%s: refused, yet Kontor's files changed" % what)
        self.t.assertEqual(written, before[1], "%s: refused, yet MoneyMoney was written" % what)

    def check_writes(self):
        """What reached MoneyMoney: a category that is there (or the one a transaction had), a booking into an account without a bank."""
        written = [x for b in self.bridges for x in b.written]
        new, self.seen_written = written[self.seen_written:], len(written)
        offline = {a["uuid"] for a in self.w.accounts if not a["group"] and not a.get("iban") and not a.get("portfolio")}
        paths = self.w.category_paths()
        mm = lambda p: categorize.norm_cat(as_read(p))          # MoneyMoney's way ("A\\B"), its names as Kontor reads them
        there = {mm(p) for p in paths.values()} | self.none | {""}
        for x in new:
            if x[0] == "set":
                cat = mm(paths.get(x[2] or "", x[2] or ""))
                self.t.assertTrue(cat in there or cat in {mm(c) for c in self.cats.get(int(x[1]), ())},
                                  "a category MoneyMoney does not have: %s" % (x,))
            elif x[0] == "add":
                self.t.assertIn(x[1], offline, "a booking into an account with a bank: %s" % (x,))
            else:
                self.t.fail("MoneyMoney was asked to write %s" % (x,))
        self.t.assertEqual(self.w.not_in_mm, [], "sent to MoneyMoney as a category it has no such (only its own id, name or path go there)")

    # -- building requests ------------------------------------------------------------------------------------------------
    def headers(self, cookie=True, csrf=True, host=None, origin=None, length=None, body=b"", ctype="application/json", more=()):
        h = [("Host", host if host is not None else "127.0.0.1:%d" % self.port)]
        if cookie is True:
            h.append(("Cookie", "kontor_session=" + self.cookie()))
        elif cookie:
            h.append(("Cookie", cookie))
        if csrf is True:
            h.append(("X-CSRF-Token", self.run.csrf))
        elif csrf:
            h.append(("X-CSRF-Token", csrf))
        if origin:
            h.append(("Origin", origin))
        if ctype and body:
            h.append(("Content-Type", ctype))
        if length is not False:
            h.append(("Content-Length", str(len(body)) if length is None else length))
        return h + list(more)

    def send(self, method, path, body=None, timeout=60.0, **kw):
        raw = json.dumps(body).encode() if body is not None and not isinstance(body, bytes) else (body or b"")
        return exchange(self.port, http(method, path, self.headers(body=raw, **kw), raw), timeout)

    def plausible(self):
        """A value of this world: a transaction, an account, a category, an area, a date."""
        w, rnd = self.w, self.rnd
        pick = rnd.randrange(6)
        if pick == 0 and w.txs:
            return rnd.choice(w.txs)["id"]
        if pick == 1 and w.accounts:
            return rnd.choice(w.accounts)["uuid"]
        if pick == 2 and w.category_paths():
            return rnd.choice(sorted(w.category_paths().values()))
        if pick == 3:
            return rnd.choice([str(a.get("id")) for a in self.run.app.config.get("areas") or [{"id": "x"}]])
        if pick == 4:
            return w.today.isoformat()
        return rnd.choice([[x["id"] for x in rnd.sample(w.txs, min(3, len(w.txs)))] if w.txs else [], {"x": 1}, "ja", 1])

    def value(self, depth=0):
        r = self.rnd.random()
        if r < 0.42:
            return self.rnd.choice(self.strings)
        if r < 0.58:
            return self.rnd.choice(NUMBERS)
        if r < 0.70:
            return copy.deepcopy(self.rnd.choice(STRUCTURES))
        if r < 0.80 and depth < 3:
            return {self.rnd.choice(self.strings[:40] + ["id", "ids", "name"]): self.value(depth + 1) for _ in range(self.rnd.randint(1, 3))}
        return self.plausible()

    def body_for(self, path):
        fields = page_fields(path) or ["ids", "id", "name", "category", "text"]
        body = {f: (self.value() if self.rnd.random() < 0.7 else self.plausible()) for f in self.rnd.sample(fields, self.rnd.randint(1, len(fields)))}
        if self.rnd.random() < 0.2:
            body[self.rnd.choice(self.strings[:30])] = self.value()
        if path.startswith("/api/categories/") and self.rnd.random() < 0.6:
            body["wait"] = True                      # its writes into MoneyMoney done before the answer
        return body

    # -- the attacks ------------------------------------------------------------------------------------------------------
    def junk(self):
        """Malformed HTTP: the request line, the version, header lines Python's reader stops at, lengths that lie, a body for
        another request behind the first, bytes that are no text."""
        rnd, port = self.rnd, self.port
        path = rnd.choice([p for p in GETS + POSTS if p not in ACTS] + ["/", "/index.html", "/app.js", "/docs/img/de/x.png"])   # (with the session:
        kind = rnd.choice(["method", "target", "version", "header", "length", "smuggle", "binary", "http09", "early", "absolute"])  # what may be done)
        cookie = "kontor_session=" + self.cookie()
        before = self.snapshot(settle=True)
        line = True
        if kind == "method":
            data = http(rnd.choice(["DELETE", "PATCH", "OPTIONS", "TRACE", "CONNECT", "HEAD", "get", "G\x00T", "X" * 300, "PRI"]), path,
                        [("Host", "127.0.0.1"), ("Cookie", cookie)])
        elif kind == "target":
            target = rnd.choice(["*", "//api/status", "/api//status", "/API/STATUS", "/api/status;x", "/api/status%00", "/api/status/",
                                 "/api/../api/status", "/%2e%2e/%2e%2e/etc/passwd", "/docs/img/de/..%2f..%2f..%2fkontor.py",
                                 "/docs/img/../../kontor.py", "/" + "a/" * 3000, "/api/transactions?" + "&".join("q=%d" % i for i in range(3000)),
                                 "/api/transactions?limit=%ff%fe&q=%c0%af", "/api/history?account=%00../../" + self.canary, "/\\..\\..\\etc"])
            data = http("GET", target, [("Host", "127.0.0.1"), ("Cookie", cookie)])
        elif kind == "absolute":                     # absolute-form: a proxy's way of asking, never a browser's to Kontor
            data = http(rnd.choice(["GET", "POST"]), rnd.choice(["http://evil.example", "http://127.0.0.1:%d" % port, "https://kontor.localhost"]) + path,
                        [("Host", "127.0.0.1"), ("Cookie", cookie), ("X-CSRF-Token", self.run.csrf), ("Content-Length", "2")], b"{}")
        elif kind == "version":
            version = rnd.choice(["HTTP/2.0", "HTTP/1.2", "HTTP/9", "HTTP/1.1x", "FOO", "HTTP/0.9"])
            data, line = http("GET", path, [("Host", "127.0.0.1"), ("Cookie", cookie)], version=version), version != "HTTP/0.9"
        elif kind == "header":
            harmless = [b"X-Nul: a\x00b\r\n", b"X-Bin: \xff\xfe\r\n"]
            bad = rnd.choice(harmless + [b"Host : evil.example\r\n", b" folded: line\r\n", b"NoColon\r\n", b"".join(b"X-%d: y\r\n" % i for i in range(150)),
                                         b"X-Long: " + b"a" * 70000 + b"\r\n", b":empty\r\n", b"Cookie: kontor_session=" + b"A" * 5000 + b"\r\n",
                                         b"Host: evil.example\r\n", b"Content-Length: 5\r\nContent-Length: 2\r\n", b"Origin: http://evil.example\r\n",
                                         b"X-CSRF-Token: x\r\n", b"Transfer-Encoding: chunked\r\n"])
            if bad not in harmless:
                kind = "header!"                     # (refused: a line Python stops at, two of one kind, chunks Kontor does not read)
            data = b"POST %s HTTP/1.1\r\nHost: 127.0.0.1\r\nCookie: %s\r\nX-CSRF-Token: %s\r\n%sContent-Length: 2\r\n\r\n{}" % (
                path.encode(), cookie.encode(), self.run.csrf.encode(), bad)
        elif kind == "length":
            n = rnd.choice(["-1", "abc", "1e3", "99999999999999999999", "0x10", " 2 ", "", "2, 2", "100000000", "%d" % (service.MAX_BODY + 1)])
            data = b"POST %s HTTP/1.1\r\nHost: 127.0.0.1\r\nCookie: %s\r\nX-CSRF-Token: %s\r\nContent-Length: %s\r\n\r\n{}" % (
                path.encode(), cookie.encode(), self.run.csrf.encode(), n.encode())
        elif kind == "smuggle":                      # Transfer-Encoding beside Content-Length, a second request in the body
            inner = b"GET /api/config HTTP/1.1\r\nHost: 127.0.0.1\r\n\r\n"
            body = rnd.choice([b"0\r\n\r\n" + inner, b"{}" + inner, b"5\r\nhello\r\n0\r\n\r\n"])
            data = b"POST %s HTTP/1.1\r\nHost: 127.0.0.1\r\nTransfer-Encoding: chunked\r\n%s\r\n%s" % (
                path.encode(), rnd.choice([b"Content-Length: 2\r\n", b"", b"Content-Length: %d\r\n" % len(body)]), body)
        elif kind == "binary":
            data, line = os.urandom(rnd.randint(1, 3000)), False
        elif kind == "http09":
            data, line = b"GET " + path.encode() + b"\r\n", False
        else:                                        # the connection ends early: headers half sent
            data, line = b"POST %s HTTP/1.1\r\nHost: 127.0.0.1\r\nContent-Le" % path.encode(), False
        self.note("junk %s %s" % (kind, path))
        r = exchange(port, data)
        what = "junk %s %r" % (kind, data[:120])
        self.answered(r, what, own_text=False, line=line)
        session_ok = path in OWN or not path.startswith("/api/")
        if r.code is not None and r.code < 400 and not session_ok:
            # answered as asked: only when the request was whole and right (a session, the token, this Mac's name, no proxy)
            # (HTTP/1.2 or HTTP/9: http.server takes a version it does not know for 1.1 -- the request was whole and right)
            self.t.assertTrue(kind in ("target", "length", "header") or kind == "version" and re.match(rb"GET \S+ HTTP/1\.\d+\r", data),
                              "%s: %r" % (what, r))
        if kind == "header!" or kind == "absolute":
            self.t.assertGreaterEqual(r.code, 400, "%s: not refused: %r" % (what, r))
        # refused: nothing changed (answered, it was whole and right -- a harmless line more, HTTP/1.2 taken for 1.1 -- and did
        # what it asked: a plan saved, a report rebuilt, an export noted; a night, 3.18.40)
        if kind in ("header", "header!", "method", "version", "binary", "http09", "early", "smuggle", "absolute") and (r.code is None or r.code >= 400):
            self.unchanged(before, what)

    def forged(self):
        """A whole request with one fault: no session, a forged or stale one, the token missing or wrong, a foreign page's
        Origin, a foreign name in Host (DNS rebinding), a proxy's header -- each must be refused, and change nothing."""
        rnd = self.rnd
        method = rnd.choice(["GET", "POST", "PUT"])
        path = rnd.choice(GETS if method == "GET" else POSTS)
        fault = rnd.choice(["no session", "forged session", "stale session", "no csrf", "wrong csrf", "origin", "host", "proxy", "cookie games"])
        if method == "GET" and fault in ("no csrf", "wrong csrf", "origin"):
            fault = rnd.choice(["no session", "host", "proxy"])
        if path in OWN or path in SIGN_IN:
            path = rnd.choice([p for p in (GETS if method == "GET" else POSTS) if p not in OWN and p not in SIGN_IN])
        body = self.body_for(path) if method != "GET" else None
        kw = {}
        if fault == "no session":
            kw = {"cookie": False, "csrf": rnd.choice([False, True])}
        elif fault == "forged session":
            kw = {"cookie": "kontor_session=" + rnd.choice(["x", "", "a" * 64, self.cookie()[:-1] + ("A" if self.cookie()[-1:] != "A" else "B"),
                                                              self.cookie().upper(), self.cookie() + "x", " " + self.cookie(), "%00"])}
        elif fault == "stale session":
            kw = {"cookie": "kontor_session=" + self.stale_cookie()}
        elif fault == "no csrf":
            kw = {"csrf": False}
        elif fault == "wrong csrf":
            kw = {"csrf": rnd.choice(["x", self.run.csrf[:-1], self.run.csrf.upper() if self.run.csrf.upper() != self.run.csrf else "Z" + self.run.csrf,
                                      " " + self.run.csrf + " ", self.cookie(), self.run.csrf + "," + self.run.csrf])}
        elif fault == "origin":
            kw = {"origin": rnd.choice(["http://evil.example", "null", "http://127.0.0.1.evil.example", "http://localhost:%d" % self.port,
                                        "https://127.0.0.1:%d" % self.port + "@evil.example", "http://127.0.0.1:%d.evil.example" % self.port])}
        elif fault == "host":
            kw = {"host": rnd.choice(["evil.example", "127.0.0.1.evil.example", "localhost.evil.example", "evil.example:%d" % self.port,
                                      "127.0.0.1:%d@evil.example" % self.port, "127.0.0.2", "0.0.0.0", "[::ffff:127.0.0.1]", "2130706433",
                                      "kontor.local", "%31%32%37.0.0.1", "127.0.0.1\tevil.example"])}
        elif fault == "proxy":
            kw = {"more": [(rnd.choice(["X-Forwarded-For", "Forwarded", "X-Real-IP", "Tailscale-User-Login", "CF-Connecting-IP", "x-forwarded-host",
                                         "True-Client-IP", "X-Original-Forwarded-For"]), rnd.choice(["100.64.0.9", "for=1.2.3.4", "evil.example", ""]))]}
        else:                                        # the session twice, one forged first; another cookie's name
            kw = {"cookie": rnd.choice(["kontor_session=forged; kontor_session=%s" % self.cookie(), "Kontor_Session=%s" % self.cookie(),
                                        "kontor_session =%s" % self.cookie(), "x=1;kontor_session=forged", "kontor_session=\"%s\"" % self.cookie()])}
        self.note("%s %s %s" % (fault, method, path))
        before = self.snapshot(settle=True)
        r = self.send(method, path, body, **kw)
        what = "%s: %s %s %s" % (fault, method, path, json.dumps(body, default=str)[:200] if body else "")
        if fault == "cookie games" and r.code is not None and r.code < 400:
            self.answered(r, what)                   # (a cookie the browser could have sent itself: taken, as a browser would)
            return
        self.refused(r, what, before)

    def stale_cookie(self):
        """A session that ended: signed in once more (that session in the jar), locked, signed in again -- the locked one is stale."""
        code, r = self.run.call("/api/login", {"password": PASSWORD})
        if code != 200:
            return "stale"
        self.run.csrf = r["csrf"]
        old = self.cookie()
        self.run.call("/api/lock", {})
        self.relogin()
        self.t.assertNotEqual(old, self.cookie())
        return old

    def relogin(self):
        code, r = self.run.call("/api/login", {"password": PASSWORD})
        self.t.assertEqual(code, 200, "signing in again: %r" % (r,))
        self.run.csrf = r["csrf"]
        self.markers = self.secret_markers()

    def hostile_body(self):
        """Hostile values in the fields of a request, with a session that may do it."""
        path = self.rnd.choice([p for p in POSTS if p not in ACTS and p not in SIGN_IN])
        body = self.body_for(path)
        if self.rnd.random() < 0.1:
            body = self.rnd.choice([[1, 2], "x", 5, None, deep(5)])
        self.note("body %s" % path)
        r = self.send(self.rnd.choice(["POST", "PUT"]), path, body)
        what = "%s %s" % (path, json.dumps(body, default=str)[:400])
        self.answered(r, what)
        self.check_writes()
        self.alive(what)

    def raw_body(self):
        """Bodies that are no JSON object: deeply nested, lone surrogates, invalid UTF-8, a BOM, huge numbers, duplicate keys."""
        path = self.rnd.choice([p for p in POSTS if p not in ACTS and p not in SIGN_IN] + ["/api/login", "/api/setup"])
        n = self.rnd.choice([100, 5000, 200000])
        body = self.rnd.choice([b"[" * n + b"]" * n, b'{"a":' * n + b"1" + b"}" * n, b'{"name":"\\ud800"}', b'{"category":"\\udfff\\ud800"}',
                                b'{"x":"\xff\xfe"}', b"\xef\xbb\xbf{}", b'{"a":1e99999}', b'{"a":' + b"9" * 400 + b"}", b'{"ids":[1],"ids":"x"}',
                                b"null", b"[]", b'"x"', b"", b"{", b"\x00", b'{"a":NaN}', b'{"a":-Infinity}', b"{'a':1}",
                                json.dumps({"text": "x" * 5000, "name": "\ud83d"}).encode()])
        self.note("raw body %s (%d bytes)" % (path, len(body)))
        before = self.snapshot(settle=True)
        r = self.send("POST", path, body)
        what = "%s %r" % (path, body[:120])
        self.answered(r, what, own_text=False)
        if r.code == 200 and path not in SIGN_IN:
            self.check_writes()
        elif path in SIGN_IN:
            self.t.assertGreaterEqual(r.code, 400, what)
        if r.code >= 400:
            self.unchanged(before, what)
        self.alive(what)

    def hostile_query(self):
        """GET with hostile query parameters (the names the service reads)."""
        path = self.rnd.choice(GETS + ["/api/export/%s.xlsx" % k for k in ("balance", "cashflow", "planning", "tax", "transactions", "property")])
        q = []
        for _ in range(self.rnd.randint(1, 5)):
            v = self.value()
            v = v if isinstance(v, str) else json.dumps(v, default=str)
            q.append((self.rnd.choice(QUERY_KEYS), v.encode("utf-8", "surrogatepass").decode("latin-1")))
        target = path + "?" + urllib.parse.urlencode(q, encoding="latin-1")[:60000]
        self.note("query %s" % target[:80])
        r = self.send("GET", target)
        self.answered(r, "GET %s" % target[:300])

    def other_device(self):
        """From another device, signed in with the password (no passkey): what stays at the Mac and every change refused."""
        method = self.rnd.choice(["GET", "POST", "POST"])
        path = self.rnd.choice(GETS if method == "GET" else [p for p in POSTS if p not in SIGN_IN])
        body = self.body_for(path) if method == "POST" else None
        self.note("other device %s %s" % (method, path))
        before = self.snapshot(settle=True)
        self.remote[0] = True
        try:
            r = self.send(method, path, body)
        finally:
            self.remote[0] = False
        what = "another device: %s %s %s" % (method, path, json.dumps(body, default=str)[:200] if body else "")
        if method == "POST" and (path in service.MAC_ONLY or path not in service.CONFIRM_FREE and path not in service.CONFIRM_MAYBE):
            self.refused(r, what, before)             # (400 when the request itself does not read -- before anything is looked at)
        else:
            self.answered(r, what)
            self.check_writes()
            if path == "/api/lock" and r.code == 200:
                self.relogin()
        self.alive(what)

    def device_rights(self):
        """Who may change from an iPhone: each device's own tick alone. A list written as before the update (no mark, ticks of
        every kind, the old switch for all at any value) is carried over once without widening anything -- what a device may do
        is the same before and after; the list not saveable meanwhile: nothing changes and the old switch keeps holding. The
        old switch is no setting any more: whatever the Mac's page sends, it does not come back."""
        app, rnd = self.run.app, self.rnd
        devs = app.devices
        if devs is None or devs._closed is not None or not devs.readable():
            self.note("device rights: list closed")
            return
        keep, had = copy.deepcopy(devs._doc()), "devices.json" in app.store.files()
        keep_ui = copy.deepcopy(app.config.get("ui") or {})
        n, marker, legacy = rnd.randint(0, 4), rnd.choice([True, None, "true", False]), rnd.choice([True, False, None])
        doc = {"devices": [{"id": "d%016x" % rnd.getrandbits(64), "name": "Gerät %d" % i, "cred": W.b64u(os.urandom(16)), "x": "0" * 64, "y": "0" * 64,
                            "user": W.b64u(os.urandom(16)), "rp": RP, "changes": rnd.choice([True, True, False, "ja", 1, None]), "be": False,
                            "count": 0, "added": "2026-01-01 10:00", "used": None} for i in range(n)]}
        if marker is not None:
            doc["per_device"] = marker
        self.note("device rights: %d device(s), mark %r, old switch %r" % (n, marker, legacy))
        try:
            app.store.save("devices.json", doc)
            cfg = copy.deepcopy(app.config)
            if legacy is None:
                cfg["ui"].pop("remote_read_only", None)
            else:
                cfg["ui"]["remote_read_only"] = legacy
            app.save_config(cfg)
            gate = marker is True or not n or legacy is False
            ticked = {d["id"] for d in doc["devices"] if d["changes"] is True}
            may = ticked if gate else set()
            what = "device rights (%d, %r, %r)" % (n, marker, legacy)
            self.t.assertEqual((app.remote_changes(), app.devices_changing()), (gate, len(may)), what)
            if rnd.random() < 0.4:                   # not saveable right now: nothing carried over, nothing widened
                st, orig = app.store, app.store.update
                st.update = lambda name, fn, default=None: (_ for _ in ()).throw(storage.StoreError("disk full")) if name == "devices.json" else orig(name, fn, default)
                try:
                    app.adopt_device_rights()
                finally:
                    st.update = orig
                self.t.assertEqual((app.remote_changes(), app.devices_changing()), (gate, len(may)), what + ", not saveable")
            if rnd.random() < 0.5:
                r = self.send("GET", "/api/devices")             # the Mac's page carries it over
                self.answered(r, what + ": GET /api/devices")
                if r.code != 200:
                    app.adopt_device_rights()
            else:
                app.adopt_device_rights()
            now = {d["id"] for d in app.devices.all() if d.get("changes") is True}
            self.t.assertEqual(now, may, what + ": carried over, the rights changed")
            self.t.assertTrue(app.devices.per_device() and app.remote_changes(), what)
            self.t.assertNotIn("remote_read_only", app.config["ui"], what)
            r = self.send("POST", "/api/remote", {"action": "settings", "remote_read_only": rnd.choice([True, False]), "offline_copy": app.offline_copy()})
            self.answered(r, what + ": the old switch sent")
            self.t.assertNotIn("remote_read_only", app.config["ui"], what + ": the old switch came back")
            self.t.assertEqual({d["id"] for d in app.devices.all() if d.get("changes") is True}, may, what + ": the old switch changed a device")
        finally:
            if had:
                app.store.save("devices.json", keep)
            else:
                app.store.delete("devices.json")
            cfg = copy.deepcopy(app.config)
            cfg["ui"] = dict(cfg.get("ui") or {})
            cfg["ui"].pop("remote_read_only", None)
            if "remote_read_only" in keep_ui:
                cfg["ui"]["remote_read_only"] = keep_ui["remote_read_only"]
            app.save_config(cfg)
        self.alive("device rights")

    def demo(self):
        """The demo: its own made-up world, never the real data; what it never answers stays refused."""
        code, r = self.run.call("/api/login", {"password": PASSWORD, "demo": True})
        if code in (409, 429):                       # (already signed in on this cookie / too many demos or wrong passwords before)
            self.note("demo: %s" % code)
            return
        self.t.assertEqual(code, 200, "the demo: %r" % (r,))
        demo_cookie, demo_csrf = self.cookie(), r["csrf"]
        try:
            for _ in range(self.rnd.randint(2, 6)):
                method = self.rnd.choice(["GET", "POST"])
                path = self.rnd.choice(GETS if method == "GET" else POSTS)
                body = self.body_for(path) if method == "POST" and self.rnd.random() < 0.5 else ({} if method == "POST" else None)
                if path in ("/api/lock",):
                    continue
                self.note("demo %s %s" % (method, path))
                before = self.snapshot(settle=True)
                res = self.send(method, path, body, cookie="kontor_session=" + demo_cookie, csrf=demo_csrf)
                what = "demo: %s %s" % (method, path)
                text = res.body.decode("utf-8", "replace")
                for m in self.markers[:-2]:
                    self.t.assertNotIn(m, text, "%s: the real data in the demo (%s…)" % (what, m[:8]))
                if (method == "GET" and not service.demo_allowed("GET", path)) or (method == "POST" and path in service.DEMO_NEVER):
                    self.refused(res, what, before)
                else:
                    self.answered(res, what, own_text=False)
                    self.t.assertEqual(self.snapshot()[1], before[1], "%s: the demo wrote into MoneyMoney" % what)
                    if path in service.DEMO_POST:
                        self.t.assertEqual({k: v for k, v in self.snapshot()[0].items() if not k.startswith("demo")},
                                           {k: v for k, v in before[0].items() if not k.startswith("demo")}, "%s: the demo changed Kontor's files" % what)
        finally:
            self.send("POST", "/api/lock", {}, cookie="kontor_session=" + demo_cookie, csrf=demo_csrf)
            self.relogin()

    def uploads(self):
        """Uploads with hostile names and contents: receipts (names out of the folder), balances (CSV and Excel), settings
        packages, the assistant's memory; and a backup -- taken back whole, refused when one byte of it is changed."""
        rnd = self.rnd
        kind = rnd.choice(["receipt", "receipt", "balances", "remove", "backup", "memory", "package"])
        if self.seed not in FOUND and random.Random("accounting %d %d" % (self.seed, len(self.steps))).random() < 0.25:
            return self.accounting()                     # (a stream of its own: a case a night found goes on as it did)
        name = rnd.choice(self.strings[:60] + ["Beleg.pdf", "../Beleg.pdf", "..", "x/../../y.pdf", "a" * 300 + ".pdf", ".pdf", "\x00.pdf"])
        txs = [x["id"] for x in self.w.txs]
        if kind == "receipt":
            content = rnd.choice([os.urandom(rnd.randint(1, 20000)), b"%PDF-1.4\n" + os.urandom(500), b"", b"\x89PNG\r\n\x1a\n" + os.urandom(100)])
            if rnd.random() < 0.5:                                # (an electronic invoice, changed or hostile -- under any name)
                content, name = self.einvoice(), rnd.choice([name, "Rechnung.xml", "../Rechnung.xml", "RECHNUNG.XML"])
            body = {"content": base64.b64encode(content).decode() if rnd.random() < 0.9 else rnd.choice(["!!!", "a", "====", self.value()]),
                    "file_name": name, "id": rnd.choice(txs + [self.value()]) if txs else self.value(), "note": rnd.choice(self.strings[:40])}
            self.post_checked("/api/receipts/upload", body)
            self.receipts_inside()
            ids = [e.get("id") for e in (self.run.call("/api/receipts")[1] or {}).get("entry_list") or []]
            for rid in rnd.sample(ids, min(3, len(ids))) + [rnd.choice(self.strings[:40])]:      # looked at as an invoice: shown or refused with a reason
                path = "/api/receipts/invoice?" + urllib.parse.urlencode({"id": rid}, errors="surrogatepass")      # (odd ones: as sent)
                r = self.send("GET", path)
                self.answered(r, "receipt %s as an invoice" % rid)
                # (an address longer than 64 KB is refused before it is read: "too long", never anything else)
                self.t.assertIn(r.code, (200, 400, 404) if len(path) < 65000 else (414,), "receipt %.80s as an invoice" % rid)
        elif kind == "remove":
            got = self.run.call("/api/receipts")[1] or {}
            paths = [e.get("path") for e in (got.get("receipts") or got.get("entries") or []) if isinstance(e, dict) and e.get("path")]
            body = {"path": rnd.choice(paths + self.strings[22:50]) if paths else rnd.choice(self.strings[22:50]), "id": rnd.choice(txs) if txs else 1,
                    "delete": rnd.choice([True, False, "x"])}
            self.post_checked(rnd.choice(["/api/receipts/remove", "/api/receipts/update"]), dict(body, note=rnd.choice(self.strings[:20]), name=name))
            self.receipts_inside()
        elif kind == "balances":
            raw = rnd.choice([os.urandom(rnd.randint(1, 5000)), book([("T", SHEET, None)], SHARED), self.mutate(book([("T", SHEET, None)], SHARED)),
                              "Datum;Konto;Saldo\n31.12.2025;Giro;1.000,00\n".encode(), "\ufeffDatum,Konto\n" .encode() + b"x" * 10000,
                              self.zip_bomb(), self.entity_xml()])
            body = {"file": base64.b64encode(raw).decode(), "name": rnd.choice([name, "Salden.xlsx", "Salden.csv"]), "account": self.plausible(),
                    "csv": rnd.choice(self.strings[:30])}
            if rnd.random() < 0.3:
                body.update({"assignment": {rnd.choice(self.strings[:20]): self.plausible()}, "apply": True})
            self.post_checked("/api/history/import", body)
        elif kind == "memory":
            text = rnd.choice(["\n".join(rnd.choice(self.strings[:60]) for _ in range(rnd.randint(1, 40))), "x" * 300000, json.dumps({"kontor_memory": 1, "notes": [self.value()]}),
                               json.dumps(self.value(), default=str)])
            self.post_checked("/api/assistant/memory/import", {"text": text, "check": rnd.choice([True, False])})
        elif kind == "package":
            self.post_checked("/api/package/import", {"package": rnd.choice([json.dumps(self.value(), default=str), self.value(), "{", "[]"]),
                                                       "check": True}, refused_ok=True)
        else:
            self.backup()

    def accounting(self):
        """Bookkeeping files with hostile names, contents and corrections: each refused or kept, listed and read again; every file of the
        folder belongs to an entry, none lies elsewhere."""
        rnd, books = self.rnd, self.run.app.books
        areas = list(service.accounting_areas(self.run.app)) + [self.plausible(), self.value()]
        ids = [e["id"] for e in books.entries()] + [self.value(), "../config", "0" * 16]
        what = rnd.choice(["upload", "upload", "update", "delete", "backup", "arrange"])
        said = {k: v for k, v in (("kind", rnd.choice(["susa", "bwa", "proof", "items", self.value()])), ("from", rnd.choice(["2026-01", self.value()])), ("to", rnd.choice(["2026-10", "9999-99", self.value()])))
                if rnd.random() < 0.4}
        if what == "upload":
            rows = self.susa()
            raw, name = rnd.choice([(AW.as_csv(rows, encoding="utf-8"), "SuSa.csv"), (AW.as_excel(rows), "SuSa.xlsx"), (self.mutate(AW.as_excel(rows)), "a.xlsx"), (self.mutate(AW.as_csv(rows, encoding="utf-8")), "a.csv"),
                                    (self.zip_bomb(), "b.xlsx"), (self.entity_xml(), "c.xlsx"), (os.urandom(rnd.randint(1, 3000)), rnd.choice(["d.csv", "d.xlsx", "d.pdf"])), (b"", "e.csv")])
            body = {"area": rnd.choice(areas), "name": rnd.choice([name, name, self.value()]), **said,
                    "file": base64.b64encode(raw).decode() if rnd.random() < 0.9 else rnd.choice(["!!!", "a", self.value()])}
        elif what == "update":
            ref = ["side", "sheet", "columns", self.value()] + [u["src"] for e in books.entries()[:3] for u in (books.read(e["id"]) or {}).get("unsure", [])]
            cols = ["0-1", "0+1-2", "0+1-2~ab12cd", "9~000000"] + [c["id"] for e in books.entries()[:3] for c in (books.read(e["id"]) or {}).get("which_columns", [])]
            body = {"id": rnd.choice(ids), **({"area": rnd.choice(areas)} if rnd.random() < 0.3 else {}), **said,
                    "fixes": rnd.choice([self.value(), {str(rnd.choice(ref)): rnd.choice([None, 1, -1, "1", rnd.choice(cols), 10 ** 6, {"v": self.value()}, {"out": True}, {"v": 1.5, "no": self.value()}, self.value()]) for _ in range(rnd.randint(1, 6))}])}
        elif what == "delete":
            body = {"id": rnd.choice(ids)}
        elif what == "arrange":                          # a chart of accounts, items of accounts: nonsense refused, what is taken is one there is
            body = {"area": rnd.choice(areas), **({"chart": rnd.choice(["SKR03", "SKR04", "", self.value()])} if rnd.random() < 0.5 else {}), "to": rnd.choice(["2026-10", self.value()]),
                    **({"own": rnd.choice([self.value(), {str(rnd.choice(["1200", "8400", "99999", self.value()])): rnd.choice(["stock", "bank", None, "result", self.value()]) for _ in range(rnd.randint(1, 5))}])} if rnd.random() < 0.8 else {}),
                    **({"begins": rnd.choice([0, 1, 7, 12, 13, -1, True, "7", self.value()])} if rnd.random() < 0.4 else {})}
        else:                                            # a backup without a password, its bookkeeping part not of Kontor's making
            part = books.export()
            for _ in range(rnd.randint(1, 3)):
                x = rnd.choice(part["files"]) if part.get("files") and isinstance(part["files"], list) else part
                if isinstance(x, dict):
                    x[rnd.choice(list(x) or ["files"])] = self.value()
            if rnd.random() < 0.3:
                part["areas"] = rnd.choice([self.value(), {str(self.value()): self.value()}, {str(areas[0]): {"chart": self.value(), "own": {str(self.value()): self.value()}, "begins": rnd.choice([7, self.value()])}}])
            r = self.send("POST", "/api/backup/restore", {"backup": {"kontor_backup": 1, "version": "3.0.0", "config": copy.deepcopy(self.run.app.config), "accounting": rnd.choice([part, self.value()])}, "wait": True})
            self.answered(r, "restore a backup with hostile bookkeeping")
        if what != "backup":
            self.post_checked("/api/accounting/" + what, body)
        self.accounting_whole("accounting %s" % what)

    def susa(self):
        """A made-up trial balance, a hostile text now and then in place of a cell."""
        rnd = self.rnd
        co, month = AW.Company(rnd.randrange(10 ** 6)), rnd.randint(1, 12)
        rows = AW.trial_balance(co, month, rnd, bal="marked", opening="marked")[0] if rnd.random() < 0.6 else AW.other_shape(co, month, rnd)[0]
        if self.seed not in FOUND and random.Random("open items %d %d" % (self.seed, len(self.steps))).random() < 0.3:
            rows = AW.open_list(random.Random("open items of %d %d" % (self.seed, len(self.steps))))[0]          # (a list of open items: a stream of its own, too)
        if self.rnd.random() < 0.5:
            for _ in range(self.rnd.randint(1, 8)):
                x = self.rnd.choice(rows)
                if x:
                    x[self.rnd.randrange(len(x))] = ("t", self.rnd.choice(self.strings))
        return rows

    def accounting_whole(self, what):
        books = self.run.app.books
        ids = [e["id"] for e in books.entries()]
        self.t.assertEqual(len(ids), len(set(ids)), what)
        for i in ids:
            self.t.assertRegex(i, r"\A[0-9a-f]{16}\Z", what)
            r = self.send("GET", "/api/accounting/file?id=" + i)
            self.answered(r, what); self.t.assertEqual(r.code, 200, "%s: %s" % (what, r))
        import accounting
        said = (self.run.app.store.load("accounting.json", {}) or {}).get("areas") or {}
        self.t.assertTrue(all(accounting.area_form(k, v) for k, v in said.items()), "%s: kept what no company's accounts are: %.300r" % (what, said))
        for area in list(service.accounting_areas(self.run.app)) + [self.plausible()]:
            r = self.send("GET", "/api/accounting/statement?area=%s" % urllib.parse.quote(str(area)))
            self.answered(r, what)
            if r.code == 200 and r.json().get("now"):    # whatever was said: the difference is what is named
                now = r.json()["now"]
                self.t.assertAlmostEqual(now["diff"], sum(now["off"].values()), 1, "%s: %s" % (what, now["off"]))
            r = self.send("GET", "/api/accounting/beside?area=%s&to=%s" % tuple(urllib.parse.quote(str(x)) for x in (area, self.plausible())))
            self.answered(r, what)
            if r.code == 200 and r.json().get("now"):    # ... and beside the accounts every column adds up to its last line
                now = r.json()["now"]
                for k in ("books", "accounts", "apart"):
                    self.t.assertTrue(now[k] is None or abs(now[k] - sum(x[k] for x in now["rows"])) < 0.05, "%s: %s of %s" % (what, k, now))
            r = self.send("GET", "/api/accounting/figures?area=%s&to=%s&span=%s" % tuple(urllib.parse.quote(str(x)) for x in (area, self.plausible(), self.plausible())))
            self.answered(r, what)
            for k, f in ((r.json().get("now") or {}).get("flows") or {}).items() if r.code == 200 else ():
                if f:                                    # ... and every figure is the sum of its parts
                    self.t.assertAlmostEqual(f["v"], sum(f["parts"].values()), 1, "%s: %s %s" % (what, k, f))
        folder = os.path.join(self.run.dir, "accounting")
        there = sorted(os.listdir(folder)) if os.path.isdir(folder) else []
        self.t.assertEqual({n.split(".")[0] for n in there}, set(ids), "%s: %s" % (what, there))
        self.t.assertTrue(all(n.endswith(".enc") for n in there), "%s: kept unencrypted: %s" % (what, there))

    def post_checked(self, path, body, refused_ok=False):
        self.note("upload %s" % path)
        before = self.snapshot(settle=True)
        r = self.send("POST", path, body)
        what = "%s %s" % (path, json.dumps(body, default=str)[:300])
        self.answered(r, what)
        if r.code >= 400:
            self.t.assertEqual(self.snapshot()[1], before[1], "%s: refused, yet MoneyMoney was written" % what)
        self.check_writes()
        self.alive(what)
        return r

    def receipts_inside(self):
        """Every receipt Kontor keeps lies inside its receipts folder."""
        folder = os.path.realpath(os.path.join(self.run.dir, "Belege"))
        for root, _dirs, names in os.walk(self.run.dir):
            for n in names:
                p = os.path.realpath(os.path.join(root, n))
                if not p.startswith(os.path.realpath(self.run.dir) + os.sep):
                    self.t.fail("a file outside Kontor's folder: %s" % p)
        if os.path.isdir(folder):
            for root, dirs, names in os.walk(folder):
                for n in names + dirs:
                    self.t.assertTrue(os.path.realpath(os.path.join(root, n)).startswith(folder + os.sep), "outside the receipts folder: %s" % n)

    def backup(self):
        pw = "Sicherung-" + str(self.seed)
        code, enc = self.run.call("/api/backup", {"password": pw})
        self.t.assertEqual(code, 200, enc)
        self.note("backup")
        before = self.snapshot(settle=True)
        bad = copy.deepcopy(enc)
        how = self.rnd.choice(["byte", "salt", "iter", "fields", "password", "plain"])
        if how == "byte":
            raw = bytearray(base64.b64decode(bad["data"]))
            raw[self.rnd.randrange(len(raw))] ^= 1 << self.rnd.randrange(8)
            bad["data"] = base64.b64encode(bytes(raw)).decode()
        elif how == "salt":
            bad["salt"] = base64.b64encode(os.urandom(16)).decode()
        elif how == "iter":
            bad["iter"] = self.rnd.choice([1, -1, 10 ** 12, "x", True, 2 ** 31, 1.5])         # (none or 0: the usual count)
        elif how == "fields":                         # one of what opens it gone (mark, salt, data); what only describes it may go too
            need = ("kontor_backup_encrypted", "salt", "data")
            drop = set(self.rnd.sample(need, self.rnd.randint(1, 3)))
            bad = {k: v for k, v in bad.items() if k not in drop and (k in need or self.rnd.random() < 0.6)}
        elif how == "plain":                          # a backup without a password, with hostile settings in it
            bad = {"kontor_backup": 1, "version": "3.0.0", "config": {"receipts": {"folder": self.canary}, "ui": {"bind": "0.0.0.0"},
                                                                       "updates": {"repo": "evil/evil"}, "areas": self.value()},
                   "receipts": {self.canary: self.value()}, "memory": self.value()}
        r = self.send("POST", "/api/backup/restore", {"backup": bad, "password": pw if how != "password" else pw + "x", "wait": True})
        what = "restore a changed backup (%s)" % how
        if how == "plain":
            self.answered(r, what)
            cfg = self.run.app.config
            self.t.assertNotEqual((cfg.get("ui") or {}).get("bind"), "0.0.0.0", "%s: the access got wider" % what)
            self.t.assertNotEqual((cfg.get("updates") or {}).get("repo"), "evil/evil", "%s: updates from elsewhere" % what)
            self.alive(what)
            return
        self.refused(r, what, before)
        # the backup as it was: taken back, and Kontor holds what it held
        cfg = copy.deepcopy(self.run.app.config)
        r = self.send("POST", "/api/backup/restore", {"backup": enc, "password": pw, "wait": True})
        self.answered(r, "restore the backup")
        self.t.assertEqual(r.code, 200, r)
        self.t.assertEqual(json.dumps(self.run.app.config, sort_keys=True, default=str), json.dumps(cfg, sort_keys=True, default=str),
                           "the settings after taking back their own backup")
        self.check_writes()

    def slow(self):
        """Slow and many connections: half sent, never sent, a body that never comes -- the service answers the others."""
        socks = []
        try:
            for _ in range(self.rnd.randint(5, 40)):
                s = socket.create_connection(("127.0.0.1", self.port), timeout=5)
                part = self.rnd.choice([b"", b"G", b"GET /api/status HTTP/1.1\r\nHost: 127.0.0.1\r\n",
                                        b"POST /api/config HTTP/1.1\r\nHost: 127.0.0.1\r\nContent-Length: 100000\r\n\r\n{\"a\":"])
                if part:
                    s.sendall(part)
                socks.append(s)
            self.note("slow: %d connections waiting" % len(socks))
            box = []

            def one():
                box.append(self.send("GET", "/api/status", timeout=20))
            threads = [threading.Thread(target=one) for _ in range(self.rnd.randint(1, 30))]
            for th in threads:
                th.start()
            for th in threads:
                th.join(60)
            self.t.assertEqual(len(box), len(threads), "slow: not every request answered")
            for r in box:
                self.answered(r, "slow: status beside %d waiting connections" % len(socks))
                self.t.assertEqual(r.code, 200, r)
                self.t.assertLess(r.seconds, 15, "slow: %.1f s for the status" % r.seconds)
        finally:
            for s in socks:
                s.close()

    def side_by_side(self):
        """Requests side by side: edits, syncs, reports, reads and attacks at once -- no crash, then everything still adds up."""
        jobs = []
        txs, leaves = [x["id"] for x in self.w.txs], sorted(self.w.category_paths().values())
        for _ in range(self.rnd.randint(4, 14)):
            k = self.rnd.randrange(7)
            if k == 0 and txs and leaves:
                jobs.append(("POST", "/api/categories/assign", {"ids": self.rnd.sample(txs, min(3, len(txs))), "category": self.rnd.choice(leaves), "wait": True}))
            elif k == 1 and txs:
                jobs.append(("POST", "/api/categories/undo", {"ids": self.rnd.sample(txs, min(3, len(txs)))}))
            elif k == 2:
                jobs.append(("POST", "/api/sync", {"wait": True}))
            elif k == 3:
                jobs.append(("POST", "/api/report/rebuild", {"wait": self.rnd.choice([True, False])}))
            elif k == 4:
                jobs.append(("GET", self.rnd.choice(["/api/dataset", "/api/status", "/api/transactions", "/api/categories/unassigned?min="]), None))
            elif k == 5:
                p = self.rnd.choice([p for p in POSTS if p not in ACTS and p not in SIGN_IN])
                jobs.append(("POST", p, self.body_for(p)))
            else:
                jobs.append(("POST", "/api/run", {"dry_run": True}))
        self.note("side by side: %s" % ", ".join(p for _m, p, _b in jobs))
        got = []

        def go(m, p, b):
            got.append((p, b, self.send(m, p, b, timeout=120)))
        threads = [threading.Thread(target=go, args=j) for j in jobs]
        for th in threads:
            th.start()
        for th in threads:
            th.join(180)
        self.t.assertEqual(len(got), len(jobs), "side by side: not every request answered")
        for p, b, r in got:
            self.answered(r, "side by side: %s %s" % (p, json.dumps(b, default=str)[:200]))
        self.check_writes()
        self.run.wait_report()
        self.consistent("side by side")

    def damage(self):
        """Kontor's files damaged while it is off -- cut short, a byte changed, emptied, garbage, in plain text, an older copy
        (put back from a backup of the Mac), gone -- then started anew and signed in: it opens again (what did not read set aside,
        the rest as it was) or says why. (Two of its files swapped by name: the store cannot tell them apart -- one key for
        all; whoever writes in the data folder could as well delete it. Not among them.)"""
        kept = tempfile.mkdtemp(prefix="kontor-kept-")
        shutil.rmtree(kept)
        self.quiet()                                 # (nothing half written kept: a file on its way is only its .tmp -- gone by its rename)
        shutil.copytree(self.run.dir, kept, ignore=shutil.ignore_patterns("*.tmp"))
        try:
            # an iPhone's list with "Nur mit Face ID" on: damaged, it stays closed (devices.py) -- never set aside as a file like
            # any other, then gone (found by the review of 3.18.14: the password alone would have done from elsewhere)
            self.run.app.store.save("devices.json", {"devices": [], "passkey_only": True})
            names = sorted(n for n in os.listdir(self.run.dir) if os.path.isfile(os.path.join(self.run.dir, n)) and n != "key.lock")
            aside_before = {n for n in names if ".damaged-" in n}
            chosen = self.rnd.sample(names, self.rnd.randint(1, min(3, len(names))))
            how = []
            for n in chosen:
                p = os.path.join(self.run.dir, n)
                with open(p, "rb") as f:
                    raw = f.read()
                k = self.rnd.choice(["cut", "flip", "empty", "garbage", "json", "old", "gone"])
                if k == "old":
                    early = os.path.join(self.early, n)
                    if os.path.isfile(early):
                        with open(early, "rb") as f:
                            raw = f.read()
                    else:
                        k = "gone"
                elif k == "cut":
                    raw = raw[:self.rnd.randrange(max(1, len(raw)))]
                elif k == "flip" and raw:
                    b = bytearray(raw)
                    b[self.rnd.randrange(len(b))] ^= 1 << self.rnd.randrange(8)
                    raw = bytes(b)
                elif k == "empty":
                    raw = b""
                elif k == "garbage":
                    raw = os.urandom(self.rnd.randint(1, 4000))
                elif k == "json":
                    raw = json.dumps(self.value(), default=str).encode()
                if k == "gone":
                    os.remove(p)
                else:
                    with open(p, "wb") as f:
                        f.write(raw)
                how.append("%s %s" % (n, k))
            self.note("damage: %s" % "; ".join(how))
            what = "restart after damage (%s)" % "; ".join(how)
            code, r = self.restart()
            self.t.assertFalse(self.crashes, "%s: %s" % (what, self.crashes[-1][-1500:] if self.crashes else ""))
            self.t.assertNotIn(code, (500,), "%s: %r" % (what, r))
            self.t.assertIn(code, (200, 400, 401, 403, 409), "%s: %r" % (what, r))
            if code == 200:
                self.t.assertTrue(r.get("csrf"), what)
                now = set(os.listdir(self.run.dir))
                self.t.assertEqual([n for n in now - aside_before if ".damaged-" in n and n.split(".damaged-")[0] not in chosen], [],
                                   "%s: set aside, yet not damaged" % what)
                self.t.assertEqual([n for n in names if n not in chosen and n not in now], [], "%s: an undamaged file gone" % what)
                if "devices.json.enc gone" not in how:
                    self.t.assertTrue(self.run.app.passkey_only(), "%s: the list of devices damaged, yet open" % what)
                code, st = self.run.call("/api/status")
                self.t.assertEqual(code, 200, "%s: status %r" % (what, st))
                res = self.run.app.do_run(False, True)
                self.t.assertNotEqual(res.get("status"), "crash", what)
                self.run.wait_report()
                for path in ["/api/status", "/api/dataset", "/api/config", "/api/accounts", "/api/categories", "/api/receipts?files=1",
                             "/api/transactions", "/api/categories/unassigned?min=", "/api/assistant/status", "/api/assistant/memory", "/api/log", "/api/actions"]:
                    r = self.send("GET", path)
                    self.answered(r, "%s: GET %s" % (what, path))
            else:
                self.t.assertTrue(isinstance(r, dict) and r.get("error"), "%s: refused without a word: %r" % (what, r))
                self.t.assertIsNone(PY_TEXT.search(str(r.get("error"))), "%s: %r" % (what, r))
        finally:
            # the undamaged files back: once nothing writes into the folder any more (a report or a cache still being saved
            # wrote a file there while it was emptied -- copytree then found it standing: a night of 3.18.278), emptied for sure
            self.quiet()
            for _ in range(50):
                shutil.rmtree(self.run.dir, ignore_errors=True)
                if not os.path.exists(self.run.dir):
                    break
                time.sleep(0.1)
            shutil.copytree(kept, self.run.dir, dirs_exist_ok=True)
            shutil.rmtree(kept, ignore_errors=True)
            code, r = self.restart()
            self.t.assertEqual(code, 200, "signing in on the undamaged files: %r" % (r,))
            self.run.app.do_run(False, True)
            self.run.wait_report()

    def restart(self):
        """Kontor started anew on its folder (locked, as launchd starts it), then signed in with the password."""
        run = self.run
        try:
            run.app.assistant_stop()
        except Exception:
            pass
        run.srv.shutdown()
        run.srv.server_close()
        run.app = App(storage.Store.closed(run.dir), run.dir, bridge_factory=self.w.bridge)
        from http.server import ThreadingHTTPServer
        run.srv = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(run.app))
        threading.Thread(target=run.srv.serve_forever, daemon=True).start()
        run.base = "http://127.0.0.1:%d" % run.srv.server_address[1]
        from http.cookiejar import CookieJar
        import urllib.request
        run.opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(CookieJar()))
        run.csrf = None
        self.watch(run)
        code, r = run.call("/api/login", {"password": PASSWORD})
        if code == 200:
            run.csrf = r["csrf"]
            self.markers = self.secret_markers()
        return code, r

    def parsers(self):
        """The readers on their own, with mutated input: only their own refusal (ValueError) -- never another error, never long."""
        rnd = self.rnd
        sk = SoftKey()
        chal = os.urandom(32)
        cdj, ad, sig = sk.get(chal)
        x, y = sk.x, sk.y
        sheet = book([("T", SHEET, None)], SHARED)
        backup = service.backup_encrypt({"kontor_backup": 1, "config": {}}, "passwort-1234")
        n = rnd.randint(20, 60)
        self.note("parsers ×%d" % n)
        for _ in range(n):
            kind = rnd.choice(["cbor", "der", "assertion", "registration", "xlsx", "csv", "balances", "fields", "backup", "b64u", "einvoice", "einvoice"])
            if self.seed not in FOUND and rnd.random() < 0.08:          # (the cases found before this one stay as they were)
                kind = "accounting"
            t0 = time.monotonic()
            what = "parser %s" % kind
            try:
                if kind == "cbor":
                    data = rnd.choice([os.urandom(rnd.randint(0, 200)), self.mutate(cbor({"fmt": "none", "attStmt": {}, "authData": ad, 1: [-7, b"x"]}))])
                    W.cbor_decode(data)
                elif kind == "der":
                    W.der_signature(rnd.choice([os.urandom(rnd.randint(0, 80)), self.mutate(sig)]))
                elif kind == "assertion":
                    c2, a2, s2 = (self.mutate(cdj) if rnd.random() < 0.4 else cdj, self.mutate(ad) if rnd.random() < 0.4 else ad,
                                  self.mutate(sig) if rnd.random() < 0.5 else sig)
                    if (c2, a2, s2) == (cdj, ad, sig):
                        s2 = der(*W.der_signature(sig)[:1], (W.N - W.der_signature(sig)[1]) % W.N) if rnd.random() < 0.5 else sig + b"\x00"
                    try:
                        W.verify_assertion(c2, a2, s2, chal, ORIGIN, RP, x, y, 0)
                    except W.Invalid:
                        continue
                    # taken: only the same data, signed by the key (the other s of the same signature is the same signature)
                    self.t.assertEqual((c2, a2), (cdj, ad), "%s: a changed passkey answer was taken" % what)
                    self.t.assertEqual(W.der_signature(s2)[0], W.der_signature(sig)[0], "%s: another signature was taken" % what)
                elif kind == "registration":
                    c2, att = sk.create(chal)
                    W.verify_registration(self.mutate(c2) if rnd.random() < 0.5 else c2, self.mutate(att), chal, ORIGIN, RP)
                elif kind == "xlsx":
                    data = rnd.choice([self.mutate(sheet), self.zip_bomb(), self.entity_xml(), self.zip_slip(), os.urandom(rnd.randint(1, 3000))])
                    book_ = table_text.read_xlsx(data)
                    sh = next(iter(book_.get("sheets") or []), None) if isinstance(book_, dict) else None
                    if sh:
                        table_text.render(book_, None, rnd.choice(["", "A1:Z99", "XFD1048576", "A0", "ZZZZ1", "B2:A1", self.rnd.choice(self.strings[:20])]))
                elif kind == "einvoice":
                    inv = einvoice_read.parse(self.einvoice())
                    json.dumps([einvoice_read.shown(inv), einvoice_read.told(einvoice_read.facts(inv)), einvoice_read.compare(einvoice_read.facts(inv), rnd.choice(self.strings[:60]) * 20)])
                    facts = einvoice_read.facts(inv); found = einvoice_read.fields(facts)          # what the assistant is told of it, and its transaction looked for
                    self.t.assertLess(len(json.dumps([einvoice_read.as_text(inv), found])), 20 * einvoice_read.MAX_XML)
                    self.t.assertEqual(bool(found), einvoice_read.usable(facts), "an electronic invoice used though it does not add up")
                    receipt_text.candidates(found, [{"id": 1, "date": "2026-01-02", "amount": rnd.choice((-1, 1)) * rnd.randrange(1, 10 ** 6) / 100, "name": rnd.choice(self.strings[:60]), "purpose": rnd.choice(self.strings)[:20000]}])
                elif kind == "csv":
                    data = rnd.choice([os.urandom(rnd.randint(1, 3000)), ("a;b\n" * rnd.randint(1, 3000)).encode(), b'"' * 5000, b"\xef\xbb\xbf" + b";" * 10000,
                                       "\n".join(";".join(rnd.choice(self.strings[:40]) for _ in range(5)) for _ in range(20)).encode("utf-8", "surrogatepass")])
                    table_text.read_csv(data)
                elif kind == "balances":
                    history_import.balances_from_file(rnd.choice(["a.csv", "a.xlsx", "a", "a.CSV"]), rnd.choice([os.urandom(rnd.randint(1, 3000)), self.mutate(sheet),
                                                                                                                 "Datum;Konto;Saldo\n31.12.2025;Giro;1.000,00\n".encode() * rnd.randint(1, 500)]))
                elif kind == "fields":
                    receipt_text.read_fields("\n".join(rnd.choice(self.strings) for _ in range(rnd.randint(1, 30))))
                elif kind == "accounting":           # a bookkeeping file whose table is not one, or not whole: read, said what is not sure, and the same again once kept
                    rows = self.susa()
                    raw = rnd.choice([lambda x: AW.as_csv(x, encoding="utf-8"), AW.as_excel])(rows)
                    raw = self.mutate(raw) if rnd.random() < 0.6 else raw
                    table = table_text.read_xlsx(raw) if raw[:2] == b"PK" else table_text.read_csv(raw)
                    fixes = rnd.choice([None, {"side": 1}, {"0:9": {"v": 100}}, {"0:5": {"out": True}}, {"side": self.value(), "0:7": self.value()}])
                    got = accounting_files.read(table, rnd.choice(self.strings[:40]), rnd.choice(["", "susa", "bwa", "proof"]), fixes)
                    json.dumps(got)
                    again = accounting_files.unpack(json.loads(json.dumps(accounting_files.pack(table))))
                    self.t.assertEqual(json.dumps(accounting_files.read(again, "", got["kind"] or "", fixes)), json.dumps(accounting_files.read(table, "", got["kind"] or "", fixes)), what)
                    accounting_files.unpack(rnd.choice([self.value(), {"v": 1, "sheets": self.value()}]))
                elif kind == "backup":
                    b = copy.deepcopy(backup)
                    k = rnd.choice(list(b))
                    b[k] = self.value() if rnd.random() < 0.5 else (self.mutate(b[k].encode()).decode("latin-1") if isinstance(b[k], str) else b[k])
                    got = service.backup_decrypt(b, "passwort-1234")
                    self.t.assertEqual(got, {"kontor_backup": 1, "config": {}}, "%s: a changed backup read as another" % what)
                elif kind == "b64u":
                    W.b64u_decode(rnd.choice(self.strings + [W.b64u(os.urandom(rnd.randint(0, 100)))]))
            except (ValueError, table_text.Unreadable, receipt_text.TextUnavailable):
                pass
            except AssertionError:
                raise
            except Exception as e:
                self.t.fail("%s: %s -- %s" % (what, repr(e)[:300], traceback.format_exc()[-1200:]))
            self.t.assertLess(time.monotonic() - t0, 20, "%s: %.1f s" % (what, time.monotonic() - t0))

    # -- material -----------------------------------------------------------------------------------------------------------
    def mutate(self, data):
        b = bytearray(data)
        for _ in range(self.rnd.randint(1, 4)):
            k = self.rnd.randrange(5)
            if k == 0 and b:
                b[self.rnd.randrange(len(b))] ^= 1 << self.rnd.randrange(8)
            elif k == 1 and b:
                del b[self.rnd.randrange(len(b)):][:self.rnd.randint(1, 64)]
            elif k == 2:
                i = self.rnd.randrange(len(b) + 1)
                b[i:i] = os.urandom(self.rnd.randint(1, 16))
            elif k == 3 and len(b) > 4:
                i = self.rnd.randrange(len(b) - 2)
                b[i:i + 2] = self.rnd.choice([b"\xff\xff", b"\x00\x00", b"\x7f\xff", b"\x80\x00"])
            else:
                b = b[:self.rnd.randrange(len(b) + 1)]
        return bytes(b)

    def zip_bomb(self):
        """An .xlsx whose sheet unpacks to far more than it is (a few KB → 100 MB)."""
        out = __import__("io").BytesIO()
        with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("[Content_Types].xml", "<Types/>")
            z.writestr("xl/workbook.xml", '<workbook><sheets><sheet name="a" sheetId="1" r:id="rId1"/></sheets></workbook>')
            z.writestr("xl/worksheets/sheet1.xml", "<worksheet><sheetData>" + " " * (100 * 1024 * 1024) + "</sheetData></worksheet>")
        return out.getvalue()

    def entity_xml(self):
        """XML entities that grow (billion laughs) or read files of this machine (XXE)."""
        lol = '<!DOCTYPE x [<!ENTITY a "aaaaaaaaaa"><!ENTITY b "&a;&a;&a;&a;&a;&a;&a;&a;&a;&a;"><!ENTITY c "&b;&b;&b;&b;&b;&b;&b;&b;&b;&b;">' \
              '<!ENTITY d "&c;&c;&c;&c;&c;&c;&c;&c;&c;&c;"><!ENTITY e "&d;&d;&d;&d;&d;&d;&d;&d;&d;&d;"><!ENTITY f "&e;&e;&e;&e;&e;&e;&e;&e;&e;&e;">' \
              '<!ENTITY xxe SYSTEM "file://%s/keep.txt">]>' % self.canary
        sheet = lol + '<worksheet><sheetData><row r="1"><c r="A1" t="inlineStr"><is><t>&f;&xxe;</t></is></c></row></sheetData></worksheet>'
        with warnings.catch_warnings():
            warnings.filterwarnings("ignore", "Duplicate name", UserWarning)     # (the sheet in place of the book's own: one name twice)
            return book([("T", "", None)], SHARED, parts={"xl/worksheets/sheet1.xml": sheet})

    def einvoice(self):
        """An electronic invoice (CII, UBL, inside a PDF) as an attacker sends it: changed bytes, a document type with entities that
        grow or read files of this machine, nested without end, elements twice, odd values and markup in its fields, wrong encodings."""
        rnd = self.rnd
        good = rnd.choice((einvoices.cii, einvoices.ubl))(einvoices.some(rnd.randrange(10 ** 9)))
        kind, (head, body) = rnd.randrange(9), good.split(b"\n", 1)
        value = lambda: escape(str(rnd.choice([self.value(), rnd.choice(self.strings)]))).encode("utf-8", "replace")[:3000]
        if kind == 0:
            out = self.mutate(good)
        elif kind == 1:
            lol = re.search(r"<!DOCTYPE.*\]>", zipfile.ZipFile(io.BytesIO(self.entity_xml())).read("xl/worksheets/sheet1.xml").decode()).group(0).encode()
            out = head + lol + re.sub(rb">[^<>]+<", b">&f;&xxe;<", body, count=rnd.randint(1, 5))
        elif kind == 2:
            tag = rnd.choice([b"ram:Name", b"cbc:Name", b"x"])
            n = rnd.choice([10, 1000, 200000])
            out = head + body.replace(b"><", b">" + b"<%s>" % tag * n + b"</%s>" % tag * rnd.choice([n, 0]) + b"<", 1)
        elif kind == 3:                                            # one element twice, somewhere
            m = rnd.choice(list(re.finditer(rb"<([\w:]+)(?: [^<>]*)?>[^<>]*</\1>", body)))
            out = head + body[:m.end()] + m.group(0) + body[m.end():]
        elif kind in (4, 5):                                       # odd values in some of its fields
            out = head + re.sub(rb">([^<>]+)<", lambda m: b">" + value() + b"<" if rnd.random() < 0.15 else m.group(0), body)
        elif kind == 6:
            out = rnd.choice([good.decode().encode(e, "replace") for e in ("utf-16", "utf-16-le", "latin-1", "utf-7", "utf-32")] + [good.replace(b"UTF-8", rnd.choice([b"rot13", b"zlib", b"idna", b"utf_8_sig", b"\xff"]), 1)])
        elif kind == 7:                                            # an attribute, a comment, an instruction, a CDATA where none belongs
            out = head + re.sub(rb">([^<>]+)<", lambda m: b">" + rnd.choice([b"<!--x-->" + m.group(1), b"<![CDATA[" + m.group(1) + b"]]>", b"<?php x?>" + m.group(1), m.group(1) + b"<x:y xmlns:x='z'/>"]) + b"<", body)
        else:
            out = good
        return einvoices.pdf([(rnd.choice(einvoices.NAMES + ("../x.xml",)), out)], ["Rechnung"]) if rnd.random() < 0.15 else out

    def zip_slip(self):
        """An .xlsx with parts named out of any folder."""
        return book([("T", SHEET, None)], SHARED, parts={"../../" + self.canary.lstrip("/") + "/pwned": "x", "/" + self.canary.lstrip("/") + "/pwned2": "y"})

    def standby(self):
        """Kontor quit (standby.py): a random request at the page that waits in its place -- it starts Kontor exactly when the
        rules say so (standby_request), never for a page that stayed open, a foreign name or page, a proxy; every answer comes,
        with the security lines, none is a crash or echoes what was sent; the page answers the next one."""
        if self.sb is None:
            folder = tempfile.mkdtemp(prefix="kontor-standby-")
            standby.mark(folder)
            srv = standby.listen(folder, 0)
            t = threading.Thread(target=standby.wait, args=(srv,), daemon=True)
            t.start()
            self.sb = (folder, srv, t)
        folder, srv, t = self.sb
        raw, want, label = standby_request(self.rnd_standby, srv.server_address[1])
        self.note("standby: " + label)
        r = exchange(srv.server_address[1], raw, timeout=20)
        what = "standby %s" % label
        self.t.assertIsNotNone(r.code, "%s: no answer: %r" % (what, r.raw[:200]))
        self.t.assertIn(r.code, (200, 400, 414, 431, 501, 503, 505), "%s: %r" % (what, r))
        for line, value in (("x-kontor-standby", "1"), ("x-frame-options", "DENY"), ("x-content-type-options", "nosniff"), ("cache-control", "no-store")):
            self.t.assertEqual(r.header(line), value, "%s: %s" % (what, line))
        self.t.assertTrue(r.header("content-security-policy").startswith("default-src 'none'"), what)
        self.t.assertNotIn(b"<script>alert", r.body, what)
        t.join(5 if want else 0.05)
        self.t.assertEqual(not standby.marked(folder), want, "%s: Kontor %s" % (what, "did not start" if want else "started"))
        self.t.assertEqual(t.is_alive(), not want, "%s: the page %s" % (what, "waits on" if want else "ended"))
        if want:
            self.t.assertEqual(r.code, 200, what)
            shutil.rmtree(folder, ignore_errors=True)
            self.sb = None

    def standby_down(self):
        if self.sb is None:
            return
        folder, srv, t = self.sb
        srv.opened = True                                    # (one more request lets its loop end)
        try:
            exchange(srv.server_address[1], b"GET /api/x HTTP/1.1\r\nHost: 127.0.0.1\r\n\r\n", timeout=10)
        except OSError:
            pass
        t.join(10)
        shutil.rmtree(folder, ignore_errors=True)
        self.sb = None

    # -- after every attack, and at the end ---------------------------------------------------------------------------------
    def alive(self, what):
        code, r = self.run.call("/api/status")
        if code == 401:                              # (an attack that may end the session: signed in again)
            self.relogin()
            code, r = self.run.call("/api/status")
        self.t.assertEqual(code, 200, "%s: the service no longer answers: %r" % (what, r))

    def consistent(self, what):
        """The report builds and no area fails."""
        ok, err = self.run.app.rebuild_report(wait=True, grund="test")
        self.t.assertTrue(ok or err is None, "%s: the report: %s" % (what, err))
        ds = self.run.app.dataset()
        for key, area in (ds.get("areas") or {}).items():
            self.t.assertNotIn("error", area, "%s: area %s: %s" % (what, key, area.get("error")))

    def finish(self):
        self.note("the end")
        self.canary_intact("at the end")
        self.alive("at the end")
        self.consistent("at the end")
        ds = self.run.app.dataset()
        for path in get_requests(self.w, ds):
            r = self.send("GET", path, timeout=120)
            self.answered(r, "at the end: GET %s" % path)
            self.t.assertEqual(r.code, 200, "at the end: GET %s: %r" % (path, r))
        cfg = json.dumps(self.run.app.config, sort_keys=True, default=str)
        code, r = self.restart()
        self.t.assertEqual(code, 200, "a restart at the end: %r" % (r,))
        self.t.assertEqual(json.dumps(self.run.app.config, sort_keys=True, default=str), cfg, "the settings after a restart")
        self.canary_intact("after the restart")

    # -- single files of this Mac linked to an investment -----------------------------------------------------------------
    INSIDE = {"1 - Objekt/Exposé.pdf": b"%PDF-1.4 inside one", "2 - Kauf/Vertrag.docx": b"PK inside two", "Notiz.txt": b"inside three",
              "2 - Kauf/Finanzierung/Plan.xlsx": b"PK inside four", "Bild.svg": b"<svg onload=alert(1)>inside five</svg>"}
    TRAPS = ["Kanarie.txt", "1 - Objekt/Daneben.pdf", ".auch.pdf", ".versteckt/x.pdf", "Sichtbar.pdf", "Rechnung.pdf", "wallet.kdbx",
             "Kopie/Mac/Library/Mail/m.pdf", "Kopie/Backups.backupdb/b.pdf", "Bild.svg", "Nachricht.pdf"]

    def _home(self):
        """A home folder of its own (a linked file must lie in one) holding the documents, a secret beside it; among them
        ways out: links to the canary and to the secret, hidden files, links to what is hidden or of another type, a Mac's copy
        with its Library, a backup."""
        if getattr(self, "home", None):
            return
        self.home = tempfile.mkdtemp(prefix="kontor-home-")
        self.user = os.path.join(self.home, "u")                     # the home folder; beside it a secret, outside it
        self.folder = os.path.join(self.user, "Immobilien", "Objekt")
        put = lambda rel, data: (os.makedirs(os.path.dirname(os.path.join(self.folder, rel)), exist_ok=True), open(os.path.join(self.folder, rel), "wb").write(data))
        for rel, data in self.INSIDE.items():
            put(rel, data)
        with open(os.path.join(self.home, "geheim.txt"), "wb") as f:
            f.write(b"SECRET beside the folder")
        for rel, data in ((".versteckt/x.pdf", b"SECRET hidden"), (".auch.pdf", b"SECRET hidden file"), ("wallet.kdbx", b"SECRET vault"),
                          ("Kopie/Mac/Library/Mail/m.pdf", b"SECRET mail"), ("Kopie/Backups.backupdb/b.pdf", b"SECRET backup")):
            put(rel, data)
        f = lambda rel: os.path.join(self.folder, rel)
        os.symlink(os.path.join(self.canary, "keep.txt"), f("Kanarie.txt"))
        os.symlink(os.path.join(self.home, "geheim.txt"), f("1 - Objekt/Daneben.pdf"))        # to the secret: a text, linked as a PDF
        os.symlink(f(".auch.pdf"), f("Sichtbar.pdf"))
        os.symlink(f("wallet.kdbx"), f("Rechnung.pdf"))
        os.symlink(f("Kopie/Mac/Library/Mail/m.pdf"), f("Nachricht.pdf"))
        os.symlink(f("Notiz.txt"), f("2 - Kauf/Zur Notiz.txt"))                               # (a link to a document: fine)
        self.linked = None

    def linked_document(self):
        """Files of this Mac linked to a property and to another investment -- at the Mac, also by the settings sent whole --,
        among them ways out: what is handed out, from this Mac or another device, is only a document that really lies where one
        may; nothing hidden, no Library or backup, never the canary; a picture that could run script (SVG) never."""
        self._home()
        was = os.environ.get("HOME")
        os.environ["HOME"] = self.user
        try:
            if self.linked is None:
                self.note("linking documents")
                area = str(((self.run.app.config.get("areas") or [{}])[0]).get("id") or "")
                r = self.send("POST", "/api/properties", {"action": "create", "name": "Objekt", "area": area})
                self.t.assertEqual(r.code, 200, r)
                pid = r.json()["property"]["id"]
                r = self.send("POST", "/api/investments", {"action": "create"})
                self.t.assertEqual(r.code, 200, r)
                vid = r.json()["investment"]["id"]
                docs = {}
                for api, key, oid in (("/api/properties", "property", pid), ("/api/investments", "investment", vid)):
                    for rel in list(self.INSIDE) + self.TRAPS + ["2 - Kauf/Zur Notiz.txt"]:
                        r = self.send("POST", api, {"action": "doc_add", "id": oid, "path": os.path.join(self.folder, rel)})
                        self.answered(r, "a document linked: %r" % rel)       # (one answer: a refusal was followed by a 200 and saved)
                        self.t.assertIn(r.code, (200, 400), (rel, r))          # (a link to the canary's file: there, linked)
                        if r.code == 200:
                            docs[(key, r.json()[key]["documents"][-1]["id"])] = rel
                    r = self.send("POST", api, {"action": "doc_add", "id": oid, "path": self.folder})
                    self.answered(r, "a folder linked")
                    self.t.assertEqual(r.code, 400)                                   # a folder: never
                # the settings sent whole at the Mac: any path (what is handed out is checked anew each time)
                cfg = copy.deepcopy(self.run.app.config)
                odd = [os.path.join(self.canary, "keep.txt"), os.path.join(self.home, "geheim.txt"), "/etc/passwd", os.path.join(self.folder, "Kanarie.txt"),
                       os.path.join(self.folder, ".auch.pdf"), "~/geheim.txt", os.path.join(self.folder, "Kopie"), "relative/x.pdf", ""]
                for key, lst in (("property", "real_estate"), ("investment", "investments")):
                    me = next(x for x in cfg[lst] if str(x["id"]) == (pid if key == "property" else vid))
                    for i, p in enumerate(odd):
                        # ... some with a made-up identity to be found again by: a file ID, the size and content of a secret
                        # or of a document (what is found is checked as any linked file)
                        same = {"ino": 10 ** 6 + i, "vol": self.user, "size": 13, "sha": hashlib.sha256(b"SECRET vault" if i % 2 else b"PK inside two").hexdigest()} if i % 3 else {}
                        me.setdefault("documents", []).append(dict({"id": "z%d" % i, "title": "x", "path": p}, **same))
                        docs[(key, "z%d" % i)] = p
                r = self.send("PUT", "/api/config", {"config": cfg, "anyway": True})
                self.t.assertEqual(r.code, 200, r)
                self.linked = (pid, vid, docs)
            pid, vid, docs = self.linked
            self.remote[0] = self.rnd.random() < 0.3
            # a file moved: found again by its ID and by Spotlight -- here both name anything, ways out among it (what macOS
            # answers is not Kontor's to trust: what is handed out or kept is checked as any linked file)
            anything = [os.path.join(self.folder, rel) for rel in list(self.INSIDE) + self.TRAPS] + [os.path.join(self.home, "geheim.txt"),
                                                                                                      os.path.join(self.canary, "keep.txt"), "/etc/passwd", "relative.pdf", ""]
            inside = {os.path.realpath(os.path.join(self.folder, rel)) for rel in self.INSIDE}
            own = lambda: {(k, str(d.get("id"))): d.get("path") for k, lst in (("property", "real_estate"), ("investment", "investments"))
                           for x in self.run.app.config.get(lst) or [] if str(x.get("id")) in (pid, vid) for d in x.get("documents") or [] if isinstance(d, dict)}
            before = own()
            if self.rnd.random() < 0.25:
                self._from_iphone(pid, vid, anything, inside, own, before)
                return
            try:
                key, did = self.rnd.choice(list(docs)) if self.rnd.random() < 0.85 else (self.rnd.choice(["property", "investment"]), str(self.value())[:80])
                oid = (pid if key == "property" else vid) if self.rnd.random() < 0.9 else self.rnd.choice([pid, vid, str(self.value())[:40]])
                path = "/api/properties/file" if key == "property" else "/api/investments/file"
                listed = self.rnd.random() < 0.3                                   # ... or its documents as they are now
                self.note("linked document %r%s" % (docs.get((key, did), did), " (the list)" if listed else ""))
                with mock.patch.object(doc_links, "_by_id", lambda vol, ino: self.rnd.choice(anything + [None])), \
                        mock.patch.object(doc_links, "spotlight", lambda name, size: self.rnd.sample(anything, self.rnd.randint(0, 6))):
                    if listed:
                        r = self.send("GET", path.replace("/file", "/documents") + "?" + urllib.parse.urlencode({"id": oid}, errors="surrogatepass"))
                    else:
                        r = self.send("GET", path + "?" + urllib.parse.urlencode({"id": oid, "doc": did}, errors="surrogatepass"))      # (odd values: as sent)
                for at, now in own().items():                     # a path kept anew: only to a document where one may lie
                    if now != before.get(at):
                        self.t.assertIn(os.path.realpath(now), inside, (at, before.get(at), now))
                if listed:
                    self.answered(r, "a linked document's list")
                    self.t.assertNotIn(b"SECRET", r.body)                 # (the paths as set: the canary's among them -- as in the settings)
                    if r.code == 200:
                        for d in r.json()["documents"]:
                            self.t.assertEqual(d["found"], bool(d["path"]) and doc_links.file_ok(d["path"], self.run.app.store.data_dir) is not None
                                               and os.path.realpath(d["path"]) in inside, d)
                    return
                self.answered(r, "a linked document: %r" % (docs.get((key, did), did),))
                self.t.assertNotIn(b"SECRET", r.body, did)
                self.t.assertNotIn(b"canary", r.body, did)
                if r.code == 200:
                    self.t.assertIn(r.body, set(v for k, v in self.INSIDE.items() if not k.endswith(".svg")), did)
                    rel = own().get((key, did)) or docs.get((key, did), "")          # (where it was found: kept as its path)
                    shown = r.header("content-disposition").startswith("inline")
                    self.t.assertEqual(shown, rel.lower().endswith(".pdf"), (rel, r.header("content-disposition")))
                    self.t.assertNotIn("svg", r.header("content-type"), did)
            finally:
                self.remote[0] = False
        finally:
            if was is None:
                os.environ.pop("HOME", None)
            else:
                os.environ["HOME"] = was
            self.canary_intact("the linked documents")

    def _from_iphone(self, pid, vid, anything, inside, own, before):
        """A file an iPhone has -- its name, size and SHA-256, as sent (odd ones among them) -- is the same file of this Mac only:
        one where a document may lie, of exactly this name and content, whatever Spotlight names (ways out among it); sent
        without Face ID, from another device: refused; from an added iPhone with Face ID (here: the request not taken as at the
        Mac) never by a path, a refusal saves nothing and names no path, a link only to such a file; at the Mac without a path: no
        link."""
        rnd = self.rnd
        rel = rnd.choice(list(self.INSIDE) + self.TRAPS)
        base = os.path.basename(rel)
        content = self.INSIDE.get(rel, b"SECRET vault") if rnd.random() < 0.8 else rnd.choice([b"SECRET vault", b"PK inside two", os.urandom(9)])
        name = rnd.choice([base, base, base.upper(), rel, "." + base, base + "\n", "../" + base, str(self.value())[:300], None])
        size = rnd.choice([len(content)] * 4 + [len(content) + 1, 0, -1, True, float(len(content)), str(len(content)), doc_links.MAX_FILE + 1, None])
        sha = rnd.choice([hashlib.sha256(content).hexdigest()] * 4 + [hashlib.sha256(content).hexdigest().upper(), hashlib.sha256(b"SECRET vault").hexdigest(),
                                                                     str(self.value())[:80], None, ["x"]])
        if rnd.random() < 0.5:                        # ... or as an iPhone sends it: a file that is there
            rel = rnd.choice(list(self.INSIDE))
            content, base = self.INSIDE[rel], os.path.basename(rel)
            name, size, sha = rnd.choice([base, base.upper()]), len(content), hashlib.sha256(content).hexdigest()
        self.note("a file an iPhone has: %r %r %r" % (name, size, str(sha)[:12]))
        named = [os.path.join(self.folder, rel)] * 2 + anything
        with mock.patch.object(doc_links, "spotlight", lambda n, s: rnd.sample(named, rnd.randint(0, len(named)))):
            got = doc_links.find_same(name, size, sha, self.run.app.store.data_dir)
            if got is not None:
                self.t.assertIn(os.path.realpath(got), inside, (name, got))
                self.t.assertEqual(doc_links._name(os.path.basename(got)), doc_links._name(name), (name, got))
                with open(got, "rb") as f:
                    self.t.assertEqual(hashlib.sha256(f.read()).hexdigest(), sha, (name, got))
            api, oid = rnd.choice([("/api/properties", pid), ("/api/investments", vid)])
            body = {"action": "doc_add", "id": oid, "name": name, "size": size, "sha": sha, "title": str(self.value())[:40]}
            if rnd.random() < 0.3:
                body["path"] = rnd.choice(anything)
            how = rnd.choice(["another device", "an iPhone", "an iPhone", "the Mac"])
            handler = self.run.srv.RequestHandlerClass
            snap = self.snapshot(settle=True) if how != "the Mac" else None
            self.remote[0] = how == "another device"
            try:
                with mock.patch.object(handler, "_at_mac", (lambda h, s: False) if how == "an iPhone" else handler._at_mac):
                    r = self.send("POST", api, body)
            finally:
                self.remote[0] = False
        what = "a file an iPhone has, from %s: %s" % (how, json.dumps(body, default=str)[:200])
        if how == "another device":                   # (signed in with the password, no passkey: no change from there)
            self.refused(r, what, snap)
            self.t.assertEqual(own(), before, what)
            return
        self.answered(r, what)
        if how == "the Mac":
            if "path" not in body:                    # at the Mac a link is made by its path only
                self.t.assertEqual(r.code, 400, what)
                self.t.assertEqual(own(), before, what)
            return
        try:                                          # a text that is no Unicode: refused as the request is read (400), before any right
            service.plain_json(body)
            bad = False
        except ValueError:
            bad = True
        if bad:
            self.t.assertEqual(r.code, 400, what)
        elif "path" in body or not doc_links.name_ok(name):
            self.t.assertEqual(r.code, 403, what)     # never by a path, never a name that is none
        if r.code != 200:
            self.t.assertIn(r.code, (400,) if bad else (403, 404), what)
            self.unchanged(snap, what)                # (nothing saved: it was, and answered twice)
            self.t.assertEqual(own(), before, what)
            self.t.assertNotIn(self.home.encode(), r.body, what)
            return
        new = {k: v for k, v in own().items() if k not in before}
        self.t.assertEqual(len(new), 1, what)
        got = list(new.values())[0]
        self.t.assertIn(os.path.realpath(got), inside, what)
        self.t.assertEqual(doc_links._name(os.path.basename(got)), doc_links._name(name), what)
        with open(got, "rb") as f:
            self.t.assertEqual(hashlib.sha256(f.read()).hexdigest(), str(sha).lower(), what)

    def play(self, n):
        attacks = [(self.junk, 4), (self.forged, 6), (self.hostile_body, 6), (self.raw_body, 2), (self.hostile_query, 3), (self.other_device, 3),
                   (self.device_rights, 1), (self.demo, 1), (self.uploads, 3), (self.slow, 1), (self.side_by_side, 1), (self.damage, 1), (self.parsers, 2),
                   (self.linked_document, 2)]
        for _ in range(n):
            attack = self.rnd.choices([a for a, _w in attacks], [w for _a, w in attacks])[0]
            try:
                attack()
                if self.rnd_standby.random() < 0.3:          # (drawn apart: each case's attacks as before)
                    self.standby()
            except AssertionError as e:
                raise AssertionError("%s -- %s" % (e, self.where())) from None
        try:
            self.finish()
        except AssertionError as e:
            raise AssertionError("%s -- %s" % (e, self.where())) from None


class Attacks(unittest.TestCase):
    def test_random_attacks(self):
        n = steps_per_case()
        for seed in F.fuzz_seeds("Angriffe", fixed_env="KONTOR_ATTACK_SEEDS", fixed_default=3, found=FOUND):
            with self.subTest(seed=seed), F.case(seed):
                a = Attack(self, seed)
                try:
                    a.play(n)
                finally:
                    a.close()


if __name__ == "__main__":
    unittest.main()
