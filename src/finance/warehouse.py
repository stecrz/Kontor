"""The companies' trial balances out of the user's own data warehouse (Google BigQuery), where DATEV's figures are loaded into --
instead of the accountant's file each month. Off until the user sets it up at the Mac (Einstellungen -> Data-Warehouse).

A contract instead of free queries: the user makes one view in his dataset, kontor_salden, with the columns of COLUMNS (the help
shows an example). Kontor asks two fixed queries of it (QUERIES) and never another -- but for the bookings of one account, when the user opens
them, from a second view, kontor_buchungen, which he may make too: shown, never kept (bookings); project, dataset and region stand in fields
of their own beside the text (defaultDataset, location), what is looked for goes as parameters -- nothing the user or the warehouse
says ever becomes part of a query. First "state": which company has which month, how many lines, a fingerprint of them; then
"lines", only for months that are new or read differently from the ones here.

What comes back becomes a trial balance like any file (as_file, accounting.Books.fetched): one way for all figures. A month counts
whole or not at all -- a line missing, twice, without an amount or one that does not add up refuses its company, by name, and what
was there stays.

Its access: a service account's key (warehouse-key.json, encrypted like all data, readable only after the sign-in; in no backup, no
log). Kontor signs with it itself (RS256, _sign): so the key never leaves this process -- no other program, no file in the open; the
sealed reader that goes out (web_reader.ask_google) gets a statement signed for ten minutes, and Google's pass for an hour.
The pass is the read-only one, the only such one BigQuery takes for a query. This part opens no connection itself."""
from __future__ import annotations

import base64
import binascii
import csv
import hashlib
import io
import json
import re
import time
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation
from typing import Any, Dict, List, Optional, Tuple

import accounting_files

FILE, KEY_FILE = "warehouse.json", "warehouse-key.json"
TOKEN_URL = "https://oauth2.googleapis.com/token"
API = "https://bigquery.googleapis.com/bigquery/v2/"
SCOPE = "https://www.googleapis.com/auth/cloud-platform.read-only"          # (bigquery.readonly is not taken for a query; what may be read is what the account was given)
VIEW = "kontor_salden"
TEXT, DAY, MONEY = ("STRING", "INTEGER"), ("DATE",), ("NUMERIC", "BIGNUMERIC", "INTEGER")
COLUMNS = (("gesellschaft", TEXT), ("jahr_beginn", DAY), ("monat", DAY), ("konto", TEXT), ("name", ("STRING",)),
           ("eroeffnung", MONEY), ("soll", MONEY), ("haben", MONEY), ("saldo", MONEY))
_LINE = ("CAST(gesellschaft AS STRING) AS g, FORMAT_DATE('%Y-%m', monat) AS m, FORMAT_DATE('%Y-%m-%d', jahr_beginn) AS j, CAST(konto AS STRING) AS k, name AS n, "
         "CAST(eroeffnung AS STRING) AS e, CAST(soll AS STRING) AS s, CAST(haben AS STRING) AS h, CAST(saldo AS STRING) AS b")
QUERIES = {
    "state": "SELECT CAST(gesellschaft AS STRING) AS g, FORMAT_DATE('%Y-%m', monat) AS m, CAST(COUNT(*) AS STRING) AS lines_, "
             "CAST(BIT_XOR(FARM_FINGERPRINT(TO_JSON_STRING(STRUCT(" + _LINE + ")))) AS STRING) AS mark "
             "FROM kontor_salden WHERE monat BETWEEN @von AND @bis GROUP BY 1, 2",
    "lines": "SELECT " + _LINE + " FROM kontor_salden WHERE monat BETWEEN @von AND @bis "
             "AND CONCAT(FORMAT_DATE('%Y-%m', monat), CAST(gesellschaft AS STRING)) IN UNNEST(@welche)",
    # (the count and the sums are of all of them, however few are shown: worked out before LIMIT)
    "bookings": "SELECT FORMAT_DATE('%Y-%m-%d', datum) AS d, CAST(gegenkonto AS STRING) AS o, CAST(beleg AS STRING) AS r, CAST(text AS STRING) AS t, "
                "CAST(CAST(COALESCE(soll, 0) AS NUMERIC) AS STRING) AS s, CAST(CAST(COALESCE(haben, 0) AS NUMERIC) AS STRING) AS h, CAST(COUNT(*) OVER () AS STRING) AS n, "
                "CAST(SUM(CAST(COALESCE(soll, 0) AS NUMERIC)) OVER () AS STRING) AS ss, CAST(SUM(CAST(COALESCE(haben, 0) AS NUMERIC)) OVER () AS STRING) AS hh "
                "FROM kontor_buchungen WHERE datum BETWEEN @von AND @bis AND CAST(gesellschaft AS STRING) IN UNNEST(@firma) "
                "AND LTRIM(CAST(konto AS STRING), '0') IN UNNEST(@konto) ORDER BY datum DESC, beleg LIMIT 1000"}
WIDTH = {"state": 4, "lines": len(COLUMNS), "bookings": 9}          # values of a row
SHOWN = 1000                                             # bookings of an account shown, the newest (QUERIES: LIMIT)
PAGE_ROWS = 10000                                        # lines of one page
MAX_MONTHS = 5000                                        # companies times months the view may name
MAX_LINES = 200000                                       # lines read in one go (the newest months first; the rest in the next)
MAX_ACCOUNTS = 33000                                     # accounts of one company and month (six cells each: table_text.MAX_CELLS)
QUERY_SECONDS = 300                                      # a query takes at most
TIMEOUT = 35                                             # one request
MAX_BYTES = 8 << 20
LIMITS = (1, 10, 100)                                    # GB one query may read at most (Google charges by them)
WAITS = (0, 10, 20, 40)                                  # days after a month's end from which it is fetched
EVERY = {"daily": 86400, "weekly": 7 * 86400, "never": 0}
RETRY = 6 * 3600                                         # after a failure
DEFAULTS = {"on": False, "project": "", "dataset": "", "region": "EU", "every": "daily", "limit": 10, "wait": 40, "since": 0, "areas": {}}
SAID = ["invalid_grant", "accessdenied", "notfound", "bytesbilledlimitexceeded", "invalidquery", "quotaexceeded", "ratelimitexceeded", "billingnotenabled"]
PROJECT_RE = re.compile(r"[a-z][a-z0-9-]{4,28}[a-z0-9]")
DATASET_RE = re.compile(r"[A-Za-z0-9_]{1,200}")
REGION_RE = re.compile(r"EU|US|[a-z]{2,20}-[a-z]{2,20}[0-9]{1,2}")
EMAIL_RE = re.compile(r"[a-z0-9][a-z0-9.-]{0,100}@[a-z0-9][a-z0-9.-]{0,120}\.gserviceaccount\.com")
MONTH_RE = re.compile(r"(?:19|20)\d\d-(?:0[1-9]|1[0-2])")


class Failed(Exception):
    """A fetch that brought nothing, or a setting refused: its code (the text: service.warehouse_text) and what belongs to it."""

    def __init__(self, code: str, *args: Any):
        super().__init__(code)
        self.code, self.about = code, [str(a)[:200] for a in args]


# -- the settings and the key ---------------------------------------------------------------------------------------------------
def settings(store: Any) -> dict:
    """The settings, each in its form (else as it comes from the factory)."""
    d = store.load_shared(FILE, {}) or {}
    d = d if isinstance(d, dict) else {}
    out = {k: d.get(k, v) for k, v in DEFAULTS.items()}
    for k, v in DEFAULTS.items():
        if not _ok(k, out[k]):
            out[k] = v
    out["areas"] = dict(out["areas"])
    return out


def _ok(k: str, v: Any) -> bool:
    if k == "on":
        return isinstance(v, bool)
    if k in ("project", "dataset", "region"):
        return isinstance(v, str) and (v == "" and k != "region" or {"project": PROJECT_RE, "dataset": DATASET_RE, "region": REGION_RE}[k].fullmatch(v) is not None)
    if k == "every":
        return isinstance(v, str) and v in EVERY
    if k in ("limit", "wait"):
        return type(v) is int and v in (LIMITS if k == "limit" else WAITS)
    if k == "since":
        return type(v) is int and (v == 0 or 1990 <= v <= 2100)
    return isinstance(v, dict) and len(v) <= 500 and all(isinstance(a, str) and 0 < len(a) <= 200 and company_ok(g) for a, g in v.items()) and len(set(v.values())) == len(v)


def company_ok(g: Any) -> bool:
    """A company's own mark in the warehouse, as the view gives it."""
    return isinstance(g, str) and 0 < len(g) <= 200 and g.isprintable()


def change(store: Any, given: dict) -> None:
    """Settings the user changed; one in no valid form: none of them is taken."""
    for k, v in given.items():
        if k not in DEFAULTS or not _ok(k, v):
            raise Failed("setting", k)
    now = dict(settings(store), **given)
    if now["on"] and not (now["project"] and now["dataset"] and access(store)):
        raise Failed("incomplete")
    store.update(FILE, lambda d: d.update(given), {})


def access(store: Any) -> Optional[dict]:
    """{"email", "id", "pem", "project"} -- or None."""
    d = store.load(KEY_FILE, None)
    return d if isinstance(d, dict) and isinstance(d.get("pem"), str) and EMAIL_RE.fullmatch(str(d.get("email") or "")) else None


def take_key(store: Any, text: str) -> None:
    """The key file of a service account, as Google makes it (JSON): only what signing takes of it is kept. One for another address than Google's
    own is refused, and one that does not sign."""
    try:
        d = json.loads(text) if len(text) <= 20000 else None
    except (ValueError, RecursionError):
        d = None
    if not isinstance(d, dict) or d.get("type") != "service_account" or d.get("token_uri") != TOKEN_URL or not all(isinstance(d.get(k), str) for k in ("client_email", "private_key", "private_key_id")) \
            or not EMAIL_RE.fullmatch(d["client_email"]) or not re.fullmatch(r"[0-9a-zA-Z_-]{1,100}", d["private_key_id"]):
        raise Failed("key")
    key = {"email": d["client_email"], "id": d["private_key_id"], "pem": d["private_key"], "project": d["project_id"] if _ok("project", d.get("project_id")) else ""}
    assertion(key, 0)
    store.save(KEY_FILE, key)
    if key["project"] and not settings(store)["project"]:
        store.update(FILE, lambda s: s.update(project=key["project"]), {})


def forget(store: Any) -> None:
    """The access gone: key and settings (what was fetched stays with the files)."""
    store.delete(KEY_FILE)
    store.delete(FILE)


# -- signing --------------------------------------------------------------------------------------------------------------------
def _numbers(der: bytes) -> List[int]:
    """The numbers of an RSA key (PKCS #8, or PKCS #1 inside): version, n, e, d, p, q, dp, dq, qinv."""
    def part(b: bytes, at: int) -> Tuple[int, bytes, int]:
        tag, n, at = b[at], b[at + 1], at + 2
        if n & 0x80:
            k = n & 0x7F
            if not 1 <= k <= 4:
                raise ValueError("length")
            n, at = int.from_bytes(b[at:at + k], "big"), at + k
        if at + n > len(b):
            raise ValueError("cut")
        return tag, b[at:at + n], at + n

    def parts(b: bytes) -> List[Tuple[int, bytes]]:
        out, at = [], 0
        while at < len(b):
            tag, v, at = part(b, at)
            out.append((tag, v))
        return out
    tag, body, _ = part(der, 0)
    got = parts(body)
    if tag != 0x30:
        raise ValueError("no sequence")
    if len(got) >= 3 and got[1][0] == 0x30 and got[2][0] == 0x04:            # (PKCS #8: its kind -- rsaEncryption --, then the key)
        if parts(got[1][1])[0] != (0x06, bytes.fromhex("2a864886f70d010101")):
            raise ValueError("no RSA key")
        return _numbers(got[2][1])
    if len(got) < 9 or any(t != 0x02 for t, _ in got[:9]):
        raise ValueError("no RSA key")
    return [int.from_bytes(v, "big") for _, v in got[:9]]


def _sign(pem: str, data: bytes) -> bytes:
    """RSASSA-PKCS1-v1_5 with SHA-256 (RFC 8017, 8.2.1): deterministic, nothing random in it. Checked against its own public half before
    it is handed on (a slip in the arithmetic by the remainders would give the key away)."""
    m = re.fullmatch(r"\s*-----BEGIN (RSA )?PRIVATE KEY-----([A-Za-z0-9+/=\s]+)-----END (?:RSA )?PRIVATE KEY-----\s*", pem)
    if not m:
        raise ValueError("no key")
    _, n, e, _, p, q, dp, dq, qinv = _numbers(base64.b64decode("".join(m.group(2).split()), validate=True))[:9]
    size = (n.bit_length() + 7) // 8
    if not 2048 <= n.bit_length() <= 8192 or p * q != n or not 3 <= e < 1 << 32 or dp >= p or dq >= q or qinv >= p:      # (no larger: a made-up file would keep Kontor busy)
        raise ValueError("no usable key")
    digest = bytes.fromhex("3031300d060960864801650304020105000420") + hashlib.sha256(data).digest()
    block = int.from_bytes(b"\x00\x01" + b"\xff" * (size - len(digest) - 3) + b"\x00" + digest, "big")
    a, b = pow(block, dp, p), pow(block, dq, q)
    s = b + q * ((qinv * (a - b)) % p)
    if pow(s, e, n) != block:
        raise ValueError("does not sign")
    return s.to_bytes(size, "big")


def assertion(key: dict, now: float) -> str:
    """What Kontor says to Google to get its pass: who asks, for what (reading only), for ten minutes -- signed."""
    b64 = lambda b: base64.urlsafe_b64encode(b).rstrip(b"=").decode("ascii")
    head = {"alg": "RS256", "typ": "JWT", "kid": key["id"]}
    says = {"iss": key["email"], "scope": SCOPE, "aud": TOKEN_URL, "iat": int(now), "exp": int(now) + 600}
    text = ".".join(b64(json.dumps(x, separators=(",", ":")).encode("ascii")) for x in (head, says))
    try:
        return text + "." + b64(_sign(key["pem"], text.encode("ascii")))
    except (ValueError, IndexError, binascii.Error, ZeroDivisionError, RecursionError, OverflowError):
        raise Failed("key") from None                    # (never what the key holds)


# -- what goes out: these four requests, and nothing else ------------------------------------------------------------------------
def _request(google: str, url: str, more: dict) -> dict:
    return {"google": google, "url": url, "timeout": TIMEOUT, "max_bytes": MAX_BYTES, "error_words": SAID, **more}


def token_request(key: dict, now: float) -> dict:
    """Google's pass for an hour, against a signed statement."""
    return _request("token", TOKEN_URL, {"method": "POST", "assertion": assertion(key, now)})


def table_request(conf: dict, token: str) -> dict:
    """The columns of the one view."""
    return _request("table", API, {"token": token, "project": conf["project"], "dataset": conf["dataset"], "table": VIEW})


def query_request(conf: dict, token: str, name: str, says: Dict[str, Any]) -> dict:
    """One of the fixed queries; dates and marks as parameters, the most it may cost in a field of its own."""
    one = lambda k, v: {"name": k, "parameterType": {"type": "ARRAY", "arrayType": {"type": "STRING"}}, "parameterValue": {"arrayValues": [{"value": x} for x in v]}} if isinstance(v, list) \
        else {"name": k, "parameterType": {"type": "DATE"}, "parameterValue": {"value": v}}
    if not all(p.fullmatch(conf[k]) for k, p in (("project", PROJECT_RE), ("dataset", DATASET_RE), ("region", REGION_RE))):
        raise Failed("setting", "project")
    body = {"query": QUERIES[name], "useLegacySql": False, "parameterMode": "NAMED", "queryParameters": [one(k, v) for k, v in says.items()],
            "defaultDataset": {"projectId": conf["project"], "datasetId": conf["dataset"]}, "location": conf["region"],
            "maximumBytesBilled": str(conf["limit"] << 30), "maxResults": PAGE_ROWS, "timeoutMs": 20000, "jobTimeoutMs": str(QUERY_SECONDS * 1000)}
    return _request("query", API, {"method": "POST", "token": token, "project": conf["project"], "body": json.dumps(body)})


def page_request(conf: dict, token: str, job: str, page: str) -> dict:
    """The next page of an answer (page "": is it there yet?)."""
    return _request("page", API, {"token": token, "project": conf["project"], "region": conf["region"], "job": job, "page": page, "rows": PAGE_ROWS})


# -- fetching -------------------------------------------------------------------------------------------------------------------
def _good(res: Any) -> dict:
    """An answer's data -- or why there is none."""
    res = res if isinstance(res, dict) else {}
    if res.get("ok") and isinstance(res.get("data"), dict):
        return res["data"]
    said, status = set(res.get("said") or ()), res.get("status")
    for word, code in (("invalid_grant", "grant"), ("bytesbilledlimitexceeded", "cost"), ("quotaexceeded", "busy"), ("ratelimitexceeded", "busy"), ("billingnotenabled", "denied"), ("accessdenied", "denied"),
                       ("notfound", "missing"), ("invalidquery", "columns")):
        if word in said:
            raise Failed(code)
    raise Failed({400: "refused", 401: "grant", 403: "denied", 404: "missing", 429: "busy"}.get(status if isinstance(status, int) else 0) or ("busy" if isinstance(status, int) and status >= 500 else
                 "large" if res.get("error") == "size" else "network"))


def _pass(fetch: Any, key: dict, clock: Any) -> str:
    """Google's pass for the queries that follow."""
    token = _good(fetch(token_request(key, clock.time()))).get("token")
    if not isinstance(token, str) or not token:
        raise Failed("broken")
    return token


def _rows(fetch: Any, conf: dict, token: str, name: str, says: dict, most: int, clock: Any = time) -> List[list]:
    """Every row a query gives, page by page: as many as Google says there are, or none (Failed). A page that did not arrive is asked for
    again, twice."""
    end, width = clock.monotonic() + QUERY_SECONDS, WIDTH[name]
    got = _good(fetch(query_request(conf, token, name, says)))
    job, rows, total, seen = str(got.get("job") or ""), [], None, set()
    while True:
        if got.get("done"):
            total = got.get("total") if total is None else total
            if type(total) is not int or total != got.get("total", total) or total > most:
                raise Failed("large" if type(total) is int and total > most else "broken")
            rows += got.get("rows") or []
            page = str(got.get("page") or "")
            if not page or len(rows) > total:
                break
            if page in seen:                             # (the same page again and again)
                raise Failed("broken")
            seen.add(page)
        else:
            page = ""
            clock.sleep(1)
        if clock.monotonic() > end:
            raise Failed("slow")
        for again in (2, 1, 0):
            try:
                got = _good(fetch(page_request(conf, token, job, page)))
                break
            except Failed as e:
                if e.code not in ("network", "busy") or not again:
                    raise
                clock.sleep(3 - again)
    if len(rows) != total or any(not isinstance(r, list) or len(r) != width for r in rows):
        raise Failed("broken")
    return rows


def columns_wrong(fields: Any) -> List[str]:
    """What of the view is not as agreed: "saldo fehlt" -> "saldo", another type -> "saldo FLOAT"."""
    there = {str(f[0]).lower(): (str(f[1]).upper(), str(f[2]).upper()) for f in fields or [] if isinstance(f, list) and len(f) == 3}
    plain = {"INT64": "INTEGER", "FLOAT64": "FLOAT"}
    out = []
    for name, types in COLUMNS:
        if name not in there:
            out.append(name)
        elif plain.get(there[name][0], there[name][0]) not in types or there[name][1] == "REPEATED":
            out.append("%s %s" % (name, there[name][0]))
    return out


def span(conf: dict, today: date) -> Tuple[str, str]:
    """The first and the last day asked for: from January of the year set (else two years back) to the end of the last month that is old enough."""
    last = today - timedelta(days=max(1, conf["wait"]))  # (a month that ended on this day or before)
    end = (last + timedelta(days=1)).replace(day=1) - timedelta(days=1)
    return "%04d-01-01" % (conf["since"] or today.year - 2), end.isoformat()


def origins(conf: dict) -> Dict[str, str]:
    """{area: a sign of where its lists come from -- project, dataset, company}: one from elsewhere is of another company, perhaps."""
    return {a: hashlib.sha256(json.dumps([conf["project"], conf["dataset"], g]).encode("utf-8")).hexdigest()[:16] for a, g in conf["areas"].items()}


def run(fetch: Any, key: dict, conf: dict, have: Dict[Tuple[str, str], str], today: date, clock: Any = time) -> dict:
    """One fetch: {"files": [{"area", "to", "from", "mark", "name", "data"}] to take over together, "companies": [every mark the view names],
    "problems": [[code, company, ...]], "same": months unchanged, "left": more to fetch, "sound": the areas whose company is there and adds up, "bad": those
    of which nothing was taken}. have: {(area, month): the mark it was fetched with} (of the same origin: origins).
    Raises Failed: nothing is taken."""
    token = _pass(fetch, key, clock)
    wrong = columns_wrong(_good(fetch(table_request(conf, token))).get("fields"))
    if wrong:
        raise Failed("columns", ", ".join(wrong))
    lo, hi = span(conf, today)
    state: Dict[Tuple[str, str], Tuple[int, str]] = {}
    for g, m, n, mark in _rows(fetch, conf, token, "state", {"von": lo, "bis": hi}, MAX_MONTHS, clock):
        if g is None or not company_ok(g):
            continue                                     # (a line without a company belongs to none)
        if not (isinstance(m, str) and MONTH_RE.fullmatch(m) and isinstance(n, str) and re.fullmatch(r"\d{1,9}", n)) or (g, m) in state:
            raise Failed("broken")
        state[(g, m)] = (int(n), "%s:%s" % (n, mark))
    if not state:
        raise Failed("empty")
    out: Dict[str, Any] = {"files": [], "companies": sorted({g for g, _ in state}), "problems": [], "same": 0, "left": False, "sound": [], "bad": []}
    want, lines = [], 0
    for area, g in sorted(conf["areas"].items()):
        there = {m for x, m in state if x == g}
        gone = [m for a, m in have if a == area and m not in there and lo[:7] <= m <= hi[:7]]
        if not there or gone:
            out["problems"].append(["gone", g] if not there else ["fewer", g, ", ".join(sorted(gone)[-12:])])
        if there:
            out["sound"].append(area)
        for m in there:
            if have.get((area, m)) == state[(g, m)][1]:
                out["same"] += 1
            elif state[(g, m)][0] > MAX_ACCOUNTS:
                out["problems"].append(["many", g, m])
            else:
                want.append((m, g, area))
    want.sort(reverse=True)
    take = []
    for x in want:
        n = state[(x[1], x[0])][0]
        if take and lines + n > MAX_LINES:
            out["left"] = True
            break
        take.append(x)
        lines += n
    if not take:
        return out
    per: Dict[Tuple[str, str], List[list]] = {(g, m): [] for m, g, _ in take}
    for r in _rows(fetch, conf, token, "lines", {"von": lo, "bis": hi, "welche": [m + g for m, g, _ in take]}, MAX_LINES + MAX_ACCOUNTS, clock):
        if (r[0], r[1]) not in per:
            raise Failed("broken")
        per[(r[0], r[1])].append(r)
    bad = set()
    for m, g, area in take:
        if g in bad:
            continue
        rows, (n, mark) = per[(g, m)], state[(g, m)]
        try:
            if len(rows) != n:                           # (loaded anew while Kontor read: the next fetch reads it whole)
                raise Failed("changed", m)
            f = dict(as_file(rows, m), area=area, to=m, mark=mark)
            off = sum(_cents(r[8]) for r in rows)
            if off:                                      # (half loaded there, or customers beside their collective account)
                raise Failed("total", m, _money(off))
            out["files"].append(f)
        except Failed as e:                              # nothing of this company
            bad.add(g)
            out["problems"].append([e.code, g] + e.about)
    out["bad"] = [a for a, g in conf["areas"].items() if g in bad]
    out["sound"] = [a for a in out["sound"] if a not in out["bad"]]
    out["files"] = [f for f in out["files"] if f["area"] not in out["bad"]]
    return out


def bookings(fetch: Any, key: dict, conf: dict, company: str, no: str, lo: str, hi: str, clock: Any = time) -> dict:
    """The bookings of one account from day lo to day hi, as the warehouse has them now: {"rows": [{"at", "other", "ref", "text", "s", "h"}] (the
    newest first, at most SHOWN), "n": how many there are, "s", "h": the sums of all, in cents}. Nothing of it is kept."""
    token = _pass(fetch, key, clock)
    try:
        got = _rows(fetch, conf, token, "bookings", {"von": lo, "bis": hi, "firma": [company], "konto": [no.lstrip("0")]}, SHOWN, clock)
    except Failed as e:                                  # (this view is the one the user may do without)
        raise Failed("bookings") if e.code in ("missing", "columns") else e
    short = lambda v, n: " ".join("".join(c if c.isprintable() else " " for c in str(v or "")).split())[:n]
    try:
        rows = [{"at": str(date.fromisoformat(r[0])), "other": short(r[1], 40), "ref": short(r[2], 60), "text": short(r[3], 200), "s": _cents(r[4]), "h": _cents(r[5])} for r in got]
        if len({tuple(r[6:]) for r in got}) > 1:
            raise ValueError("sums")
        n, s, h = (int(got[0][6]), _cents(got[0][7]), _cents(got[0][8])) if got else (0, 0, 0)
    except (ValueError, TypeError):
        many = any(re.fullmatch(r"-?\d*\.\d{3,}", str(x)) for r in got for x in r[4:6] + r[7:])          # (a view that does not round: said, the user can mend it)
        raise Failed("rounded" if many else "broken") from None
    if n < len(rows) or (n > len(rows) and len(rows) < SHOWN) or (n == len(rows) and (s, h) != (sum(r["s"] for r in rows), sum(r["h"] for r in rows))):
        raise Failed("broken")
    return {"rows": rows, "n": n, "s": s, "h": h}


def _cents(v: Any) -> int:
    try:
        d = Decimal(v) * 100
        if d != d.to_integral_value() or abs(d) > 10 ** 15:
            raise ValueError
    except (InvalidOperation, ValueError, TypeError):
        raise ValueError("no amount") from None
    return int(d)


def _money(c: int) -> str:
    return "%s%d,%02d" % ("-" if c < 0 else "", abs(c) // 100, abs(c) % 100)


def as_file(rows: List[list], month: str) -> dict:
    """A month's lines as a trial balance in a file -- {"name", "from", "data"} --, every one proven first: a number for an account, once, whole
    cents, opening + debit - credit = balance, one start of the business year for all. Failed("line", month, account, why) at the first that is not."""
    begins, seen, table = {r[2] for r in rows}, set(), []
    first = next(iter(begins)) if len(begins) == 1 else None
    if not isinstance(first, str) or not re.fullmatch(r"\d{4}-\d\d-01", first) or not 0 <= _no(month) - _no(first[:7]) <= 11:
        raise Failed("begin", month)
    for _, _, _, no, name, *amounts in rows:
        no = str(no if no is not None else "").strip()
        if not re.fullmatch(r"\d{1,9}", no):
            raise Failed("line", month, no or "?", "number")
        if no.lstrip("0") in seen:
            raise Failed("line", month, no, "twice")
        seen.add(no.lstrip("0"))
        try:
            a, s, h, b = (_cents(v) for v in amounts)
        except ValueError:
            raise Failed("line", month, no, "amount") from None
        if a + s - h != b:
            raise Failed("line", month, no, "sum")
        # (a name is only shown -- and is no formula where someone opens the file in Excel)
        label = re.sub(r"\s+", " ", "".join(c if c.isprintable() else " " for c in str(name or ""))).lstrip("=+-@ ").strip()[:120]
        table.append((no, label or no, _money(a), _money(s), _money(h), _money(b)))
    out = io.StringIO()
    w = csv.writer(out, delimiter=";", lineterminator="\r\n")
    w.writerow(accounting_files.OWN)
    w.writerows(sorted(table, key=lambda t: (len(t[0]), t[0])))
    return {"name": "Data-Warehouse SuSa %s.csv" % month, "from": first[:7], "data": out.getvalue().encode("utf-8-sig")}


def _no(m: str) -> int:
    return int(m[:4]) * 12 + int(m[5:7])


def due(conf: dict, last: Optional[dict], now: float) -> bool:
    """Is it time for the schedule to fetch: switched on, and as long ago as set (after a failure: RETRY)."""
    every = EVERY[conf["every"]]
    if not conf["on"] or not every or not conf["areas"]:
        return False
    at = (last or {}).get("tried")
    if not isinstance(at, (int, float)) or isinstance(at, bool) or at > now:
        return True
    return now - at >= (every if not (last or {}).get("code") else min(every, RETRY))
