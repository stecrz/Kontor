"""Kontor quit (Einstellungen -> Allgemein -> Kontor beenden): nothing of Kontor works any more -- no sync, no booking rule, no
assistant, no receipt read, no data key in memory. Only this waits at Kontor's address on this Mac (127.0.0.1 -- never the
address for other devices), answers with one small page and starts Kontor again as soon as it is opened there: the Mac app,
the browser, `kontor.py open`. It loads nothing of the service and reads no data.

* The mark: MARK in the data folder (no data: the time of the quit). The service writes it when it is asked to quit
  (App.quit_soon) and then starts anew -- `kontor.py start` finds the mark and runs this in its place; a restart of the Mac
  keeps to it. Removed here when Kontor is opened (or by `kontor.py install`).
* What starts Kontor (verdict): a page you open -- the browser's navigation (Sec-Fetch-Mode "navigate"; a browser without
  these lines: a GET that asks for a page) that no other website made (Sec-Fetch-Site "none" or "same-origin") and that is no
  prefetch or preview; or the button on the page (START: a POST from the page's own origin). What a page that stayed open
  asks (/api/...) gets 503 with "standby" and starts nothing: an open tab never undoes the quit by itself.
* Refused as by the service, and nothing starts: a Host that is no name of this Mac (DNS rebinding), header lines passed on
  by a proxy ("tailscale serve", Funnel) or that read two ways.
* One request at a time, each with a time limit for the whole of it (TIMEOUT): a connection that says nothing, or a line
  now and then, holds nothing up for long.
"""
from __future__ import annotations

import base64
import hashlib
import html
import json
import logging
import os
import re
import socket
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import Optional

import i18n
from i18n import tr

log = logging.getLogger("kontor")
MARK = "service.quit"                  # in the data folder: Kontor was quit and waits until it is opened
START = "/start"                       # the page's button (a POST from its own origin)
TIMEOUT = 5                            # seconds a request may take
BODY_MAX = 4096                        # a POST's body: read and dropped up to this, a longer one ends the connection
# the same as the service's PROXIED (a test keeps them equal): header lines a proxy adds
PROXIED = re.compile(r"(?i)forwarded|x-forwarded-.*|x-real-ip|x-original-forwarded-for|true-client-ip|x-client-ip|x-cluster-client-ip|cf-connecting-ip|tailscale-.*")
ONCE = ("Host", "Content-Length", "Origin", "Cookie", "Sec-Fetch-Site", "Sec-Fetch-Mode", "Sec-Fetch-Dest")
PREFETCH = ("Purpose", "Sec-Purpose", "X-Purpose", "X-Moz")       # a prefetch or a preview of the browser (Safari's Top Sites)


# ---------------------------------------------------------------------------
# the mark
# ---------------------------------------------------------------------------

def marked(data_dir: str) -> bool:
    return os.path.isfile(os.path.join(data_dir, MARK))


def mark(data_dir: str) -> None:
    """Kontor is quit: the next start of the service waits here. OSError when it cannot be written (then nothing is quit)."""
    path = os.path.join(data_dir, MARK)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(time.strftime("%Y-%m-%d %H:%M:%S") + "\n")
    os.replace(tmp, path)


def unmark(data_dir: str) -> Optional[str]:
    """Kontor is opened: the mark goes. None when it is gone (or was not there), else why it stays."""
    try:
        os.remove(os.path.join(data_dir, MARK))
    except FileNotFoundError:
        pass
    except OSError as e:
        return str(e)
    return None


# ---------------------------------------------------------------------------
# what a request does
# ---------------------------------------------------------------------------

def host_ok(host: str) -> bool:
    """Only names of this Mac (as the service's _host_ok): a foreign page whose name points to 127.0.0.1 gets nothing."""
    m = re.fullmatch(r"\[([0-9a-f:.]+)\]|([a-z0-9.-]+)", re.sub(r":[0-9]{1,5}$", "", (host or "").strip().lower()))
    name = (m.group(1) or m.group(2)) if m else ""
    return name in ("127.0.0.1", "localhost", "::1") or name.endswith(".localhost")


def verdict(method: str, path: str, headers) -> str:
    """What a request gets: "refuse" (nothing, 400), "start" (Kontor starts, the page says so), "page" (the page with its
    button: opened from another website), "api" (503 with standby -- a page that stayed open), "other" (503, nothing)."""
    get_all = getattr(headers, "get_all", None)
    if headers.get("Transfer-Encoding") is not None or (get_all and any(len(get_all(k) or []) > 1 for k in ONCE)):
        return "refuse"
    if getattr(headers, "defects", None) or any(PROXIED.fullmatch(k.strip()) for k in headers.keys()):
        return "refuse"
    if not host_ok(headers.get("Host") or ""):
        return "refuse"
    p = (path or "").split("?", 1)[0].split("#", 1)[0]
    site = (headers.get("Sec-Fetch-Site") or "").strip().lower()
    if method == "POST":
        origin = (headers.get("Origin") or "").strip()
        own = origin == "http://" + (headers.get("Host") or "").strip()
        return "start" if p == START and own and site in ("", "same-origin") else "other"
    if p.startswith("/api/"):
        return "api"
    if method != "GET":
        return "other"
    mode, dest = (headers.get("Sec-Fetch-Mode") or "").strip().lower(), (headers.get("Sec-Fetch-Dest") or "").strip().lower()
    page = mode == "navigate" if mode else "text/html" in (headers.get("Accept") or "").lower()
    if not page or dest not in ("", "document"):
        return "other"
    marks = [x for k in PREFETCH for x in ((get_all(k) or []) if get_all else [headers.get(k)]) if x]     # (each line: also one given twice)
    if any(re.search(r"prefetch|preview|prerender", x, re.I) for x in marks):
        return "page"
    return "start" if site in ("", "none", "same-origin") else "page"


# ---------------------------------------------------------------------------
# the page
# ---------------------------------------------------------------------------

STYLE = """:root{color-scheme:light dark;--bg:#f5f5f7;--fg:#1d1d1f;--muted:#6e6e73;--faint:#aeaeb2;--accent:#1d1d1f;--ink:#fff}
@media (prefers-color-scheme:dark){:root{--bg:#000;--fg:#f5f5f7;--muted:#98989d;--faint:#636366;--accent:#f5f5f7;--ink:#000}}
html,body{margin:0;height:100%;background:var(--bg);color:var(--fg);font:14px/1.45 -apple-system,BlinkMacSystemFont,"Helvetica Neue",sans-serif}
main{min-height:100%;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:12px;padding:24px;box-sizing:border-box;text-align:center}
h1{font-size:17px;font-weight:600;margin:0}p{margin:0;color:var(--muted);max-width:420px}
.spin{width:22px;height:22px;border:2px solid var(--faint);border-top-color:var(--accent);border-radius:50%;animation:spin .8s linear infinite;display:none}
main.on .spin{display:block}@keyframes spin{to{transform:rotate(360deg)}}
button{font:inherit;font-weight:500;padding:5px 14px;border-radius:7px;border:0;background:var(--accent);color:var(--ink);cursor:pointer}
button:focus-visible{outline:3px solid color-mix(in srgb,var(--accent) 45%,transparent);outline-offset:2px}"""
SCRIPT = """(() => {
const m = document.querySelector('main'), h = document.getElementById('t'), d = document.getElementById('d'), b = document.getElementById('go');
let since = 0;
async function poll() {
  try { const r = await fetch('/api/session', {cache: 'no-store', credentials: 'same-origin'}); if (!r.headers.get('X-Kontor-Standby')) { location.reload(); return; } } catch (e) {}
  if (Date.now() - since > 90000) d.textContent = m.dataset.slow;
  setTimeout(poll, 700);
}
function starting() { m.classList.add('on'); h.textContent = m.dataset.starting; d.textContent = ''; b.hidden = true; since = Date.now(); setTimeout(poll, 700); }
b.addEventListener('click', async () => { b.disabled = true; try { await fetch('/start', {method: 'POST', credentials: 'same-origin'}); } catch (e) {} starting(); });
if (m.dataset.state === 'start') starting(); else { b.hidden = false; b.focus(); }
})();"""


def _sha(text: str) -> str:
    return "'sha256-%s'" % base64.b64encode(hashlib.sha256(text.encode("utf-8")).digest()).decode("ascii")


# the page runs only its own script and style (by their hash), reaches only its own address, is shown in no frame
CSP = ("default-src 'none'; script-src %s; style-src %s; connect-src 'self'; img-src 'none'; form-action 'none'; base-uri 'none'; "
       "frame-ancestors 'none'") % (_sha(SCRIPT), _sha(STYLE))


def page(state: str, error: str = "") -> bytes:
    """The one page: state "start" (Kontor starts -- it asks until Kontor answers, then shows it) or "quit" (Kontor is quit,
    the button starts it); error: Kontor could not be started (the mark stays) -- said, no button."""
    e = html.escape
    lang = i18n.lang()
    head = tr("s_standby_fehler") % error if error else tr("s_standby_beendet")
    return ("<!doctype html><html lang=\"%s\"><head><meta charset=\"utf-8\"><meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">"
            "<meta name=\"color-scheme\" content=\"light dark\"><title>Kontor</title><style>%s</style></head><body>"
            "<main role=\"status\" aria-live=\"polite\" data-state=\"%s\" data-starting=\"%s\" data-slow=\"%s\"><div class=\"spin\" aria-hidden=\"true\"></div>"
            "<h1 id=\"t\">%s</h1><p id=\"d\"></p><button id=\"go\" type=\"button\" hidden%s>%s</button></main><script>%s</script></body></html>"
            % (lang, STYLE, "error" if error else e(state), e(tr("s_standby_startet")), e(tr("s_standby_langsam")), e(head),
               " disabled" if error else "", e(tr("s_standby_starten")), SCRIPT)).encode("utf-8")


# ---------------------------------------------------------------------------
# the listener
# ---------------------------------------------------------------------------

class Server(HTTPServer):
    """One request after the other on 127.0.0.1; `opened` once a request has started Kontor (the mark is gone)."""
    allow_reuse_address = True
    opened = False
    data_dir = ""

    def handle_error(self, request, client_address):
        log.debug("Standby: a request ended with an error", exc_info=True)


class Handler(BaseHTTPRequestHandler):
    timeout = TIMEOUT                       # each read -- and the whole request (handle)

    def handle(self) -> None:
        # the time limit of a socket counts per read: a client that sends a line now and then would hold the one thread
        # for as long as it likes -- cut off once the whole request has taken longer
        cut = threading.Timer(self.timeout, self._cut)
        cut.daemon = True
        cut.start()
        try:
            BaseHTTPRequestHandler.handle(self)
        finally:
            cut.cancel()

    def _cut(self) -> None:
        try:
            self.connection.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass

    def log_message(self, fmt, *args):      # (no line per request)
        pass

    def version_string(self) -> str:
        return "Kontor"

    def end_headers(self) -> None:
        # every answer with these lines -- also those http.server writes itself (a request it cannot read)
        for k, v in (("X-Kontor-Standby", "1"), ("Cache-Control", "no-store"), ("X-Content-Type-Options", "nosniff"),
                     ("X-Frame-Options", "DENY"), ("Referrer-Policy", "no-referrer"), ("Content-Security-Policy", CSP)):
            self.send_header(k, v)
        BaseHTTPRequestHandler.end_headers(self)

    def _send(self, code: int, body: bytes, kind: str) -> None:
        self.send_response(code)
        self.send_header("Connection", "close")
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _answer(self) -> None:
        self.close_connection = True
        what = verdict(self.command, self.path, self.headers)
        if self.command == "POST":
            try:
                n = int(self.headers.get("Content-Length") or 0)
            except ValueError:
                n = -1
            if 0 < n <= BODY_MAX:
                self.rfile.read(n)
            elif n:                         # (unreadable or too long: not read, nothing starts)
                what = "refuse"
        if what == "refuse":
            return self._send(400, b"", "text/plain; charset=utf-8")
        if what == "api":
            body = json.dumps({"error": tr("s_standby_beendet"), "standby": True}, ensure_ascii=False).encode("utf-8")
            return self._send(503, body, "application/json; charset=utf-8")
        if what == "other":
            return self._send(503, b"", "text/plain; charset=utf-8")
        if what == "start":
            why = unmark(self.server.data_dir)
            if why:
                log.error("Kontor not started: the mark %s stays (%s)", MARK, why)
                return self._send(500, page("quit", why), "text/html; charset=utf-8")
            self.server.opened = True
            if self.command == "POST":
                return self._send(200, b"{\"ok\": true}", "application/json; charset=utf-8")
            return self._send(200, page("start"), "text/html; charset=utf-8")
        return self._send(200, page("quit"), "text/html; charset=utf-8")

    def do_GET(self):
        self._answer()

    def do_HEAD(self):
        self._answer()

    def do_POST(self):
        self._answer()


def listen(data_dir: str, port: int) -> Server:
    """The page at 127.0.0.1:port (0: a free port -- the tests). OSError when the port cannot be had. Only a number is taken:
    the address is always 127.0.0.1 (update_guard.CHECKED)."""
    port = int(port)
    if not 0 <= port <= 65535:
        raise OSError("no port: %d" % port)
    srv = Server(("127.0.0.1", port), Handler)
    srv.data_dir = data_dir
    return srv


def wait(srv: Server) -> bool:
    """Answers one request after the other until one has started Kontor: True (the mark is gone); False when it ended
    otherwise (ctrl-C). The port is let go either way."""
    try:
        while not srv.opened:
            srv.handle_request()
    except KeyboardInterrupt:
        return False
    finally:
        srv.server_close()
    return True


def serve(data_dir: str, port: int) -> bool:
    """`kontor.py start` with the mark: waits at 127.0.0.1:port until Kontor is opened there -- True: the caller starts the
    service. Port taken: SystemExit(2), as the service."""
    import pyboot
    try:
        srv = listen(data_dir, port)
    except OSError as e:
        log.error("Port %d on 127.0.0.1 not usable (%s) -- is Kontor already running?", port, e)
        raise SystemExit(2)
    for line in pyboot.serves():            # (said to the starter: Kontor serves -- this page)
        log.error(line)
    log.info("Kontor quit: waiting at http://127.0.0.1:%d/ until it is opened", port)
    if not wait(srv):
        return False
    log.info("Kontor opened -- starting")
    return True
