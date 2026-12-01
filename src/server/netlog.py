"""Every connection Kontor opens to the internet, one line in its log (kontor.log) under one name of its own, kontor.net -- the
log page sets these lines apart and shows them alone on request (Protokoll -> "Internet"). The user, 2026-12-01: every internet
connection always in the log, highlighted.

The ways out (CLAUDE.md, Sicherheit: Netzverbindungen) each write here where the connection is made: updates._get (update check
and download), updates._clone (git fetch of a clone), llm_local._open (llama.cpp, models, Kontor's own Python -- its line when the
answer is closed, Answer: how much came of how much, the whole time, a break as a failure), security_names._post (OpenFIGI) and
web_search.Reader.run (the sealed reader: the assistant's lookups, a question to Claude, the price index); tls_cert.issue names
the certificate Tailscale fetches for Kontor. A test (test_security.NothingGoesOut) holds that no call out stands anywhere else.

A line: method, host, what for, how it ended, size (where known) and time -- success as INFO, failure as WARNING. Never what was asked or sent
(search words, ISINs, a question to Claude, a key): the log is plain text; what went out stays in the assistant's encrypted log of
changes and lookups. A path only where the caller passes a fixed, public one (GitHub, Hugging Face); never a query string.
"""
import logging
import re
import time
from contextlib import contextmanager
from typing import Iterator, Optional
from urllib.parse import urlparse

log = logging.getLogger("kontor.net")


def where(url: str, path: bool = False) -> str:
    """host (with its path, without query or fragment, when path) -- nothing else of the address; a name without "://" (a
    connection another program makes for Kontor: "Let's Encrypt") as it is."""
    if "://" not in str(url or ""):
        return str(url or "") or "?"
    u = urlparse(str(url or ""))
    host = (u.hostname or "").lower() or "?"
    return host + (u.path if path and u.path not in ("", "/") else "")


def size(n: Optional[int]) -> str:
    if n is None or n < 0:
        return ""
    for unit, f in (("GB", 1 << 30), ("MB", 1 << 20), ("KB", 1 << 10)):
        if n >= f:
            return "%.1f %s" % (n / f, unit)
    return "%d bytes" % n


def note(why: str, method: str, url: str, *, ok: bool, outcome: str = "", nbytes: Optional[int] = None, since: Optional[float] = None,
         via: str = "", path: bool = False) -> None:
    """One connection, written: 'GET api.github.com/repos/o/r/tags (update check): 200, 1.2 KB, 0.3 s'."""
    parts = [p for p in (outcome, size(nbytes), ("%.1f s" % (time.monotonic() - since)) if since is not None else "") if p]
    hop = where(via) if via else ""
    line = "%s %s (%s)%s: %s" % (method.upper(), where(url, path), why, (" via " + hop) if hop and hop != where(url) else "",
                                 ", ".join(parts) or ("ok" if ok else "failed"))
    try:
        (log.info if ok else log.warning)(line)
    except Exception:                       # the log never stops a connection
        pass


def failure(e: BaseException) -> str:
    """How a connection failed, in the log's words: 'failed: HTTPError 429'."""
    code = getattr(e, "code", None)
    return "failed: %s%s" % (type(e).__name__, (" %s" % code) if isinstance(code, int) else "")


class Answer:
    """A download's answer (llm_local._open), in the log when it is closed: how much came of how much was announced, the whole
    time, and a break -- the network, the user's stop, a check that failed -- as a failure. Its status, headers, address and
    content as the answer's own."""

    def __init__(self, r, why: str, url: str, t0: float):
        self._r, self.status, self.headers = r, r.status, r.headers
        self._why, self._url, self._t0, self._got, self._err, self._live = why, url, t0, 0, "", True
        n = str(r.headers.get("Content-Length") or "")
        self._total = int(n) if n.isdigit() else None

    def geturl(self) -> str:
        return self._r.geturl()

    def read(self, *a) -> bytes:
        try:
            b = self._r.read(*a)
        except BaseException as e:
            self._err = self._err or failure(e)
            raise
        self._got += len(b)
        return b

    def __enter__(self):
        return self

    def __exit__(self, kind, e, tb):
        self.close(failure(e) if e is not None else "")
        return False

    def close(self, err: str = "") -> None:
        if self._live:
            self._live = False
            err, short = self._err or err, self._total is not None and self._got < self._total
            got = size(self._got) + ((" of %s" % size(self._total)) if short else "")
            note(self._why, "GET", self._url, ok=not err and not short, since=self._t0, via=self._r.geturl(), path=True,
                 outcome=", ".join(x for x in (str(self.status), got, err) if x))
        self._r.close()


HEAD = re.compile(r"^\S+ \S+ [A-Z]+ (\S+): ")


def lines(rows: list) -> list:
    """The log's lines of connections to the internet (with what follows one without a head of its own: a traceback)."""
    out, mine = [], False
    for row in rows:
        m = HEAD.match(row)
        if m:
            mine = m.group(1) == log.name
        if mine:
            out.append(row)
    return out


@contextmanager
def connection(why: str, method: str, url: str, path: bool = False) -> Iterator[dict]:
    """Around one connection: the caller fills in what it learns ({"status", "bytes", "via"}, "ok": False for a failure it
    handles itself); ended without an error -> INFO, with one -> WARNING naming it (an HTTP error with its code), and the error
    goes on unchanged."""
    rec: dict = {"status": None, "bytes": None, "via": "", "ok": True}
    t0 = time.monotonic()
    try:
        yield rec
    except BaseException as e:
        note(why, method, url, ok=False, outcome=failure(e), since=t0, via=rec.get("via") or "", path=path)
        raise
    note(why, method, url, ok=rec.get("ok") is not False, outcome=str(rec["status"]) if rec.get("status") is not None else "", nbytes=rec.get("bytes"),
         since=t0, via=rec.get("via") or "", path=path)


__all__ = ["log", "where", "size", "note", "failure", "lines", "connection", "Answer"]
