"""The bookkeeping of the companies behind the user's wealth: the files their accountant hands out (trial balance, short-term
income statement, statement of values), kept per company and period, encrypted like everything else -- and what they say.

A file is kept as it came (accounting/<id>.src), as the table read from it (<id>.json: read anew from there whenever Kontor
reads better) and as what that table says (<id>.read.json, accounting_files.read); accounting.json lists them. Nothing here goes
out, runs anything of a file or writes elsewhere: CSV and Excel are read in Kontor itself (table_text), a PDF by the Mac's own
helper in its sandbox (receipt_text.layout_of, handed in as `layout`)."""
from __future__ import annotations

import base64
import binascii
import hashlib
import json
import os
import re
import secrets
import threading
import zlib
from datetime import datetime
from typing import Any, Callable, Dict, Iterable, List, Optional, Tuple

import accounting_files as files
import figures
import open_items
import pdf_tables
import skr
import statement
import table_text
from i18n import tr
from storage import Store, StoreDamaged, _names, _remove

INDEX = "accounting.json"
FOLDER = "accounting"
TYPES = table_text.TYPES + table_text.TEXT_TYPES + (".pdf",)
MAX_FILE = 15 << 20                                      # bytes of one file at most
MAX_FILES = 2000                                         # files in all at most
MAX_FIXES = 3000                                         # lines of one file the user said something about
MAX_BACKUP = 28 << 20                                    # characters of all of it in a backup, packed: what the files say first, then the files themselves, the newest first
ID = re.compile(r"^[0-9a-f]{16}$")
WAREHOUSE = "dwh"                                        # where a trial balance came from, when from the data warehouse (warehouse.py) and not as a file the user loaded
ITEMS = tuple(skr.POSTS) + tuple(skr.SIDED)              # what an account can belong to, as the user may set it
SPANS = ("year", "month", "12")                          # what the key figures are of: the business year so far, the month, the last twelve months
LOCK = threading.RLock()                                 # the list and its files: one change at a time


class Refused(ValueError):
    """A file not taken, or a change not made: why, in the user's words."""


def _part(fid: str, what: str) -> str:
    return "%s/%s.%s" % (FOLDER, fid, what)


def file_name(name: Any) -> str:
    """A file's own name, for showing and saving: no folder, no control characters, not too long."""
    name = re.sub(r"[\x00-\x1f\x7f\u200b-\u200f\u202a-\u202e\u2066-\u2069]", "", str(name or "")).replace("\\", "/").rsplit("/", 1)[-1].strip()
    stem, ext = os.path.splitext(name)
    return (stem[:120].strip() or "Datei") + ext[:10]


# -- the list -----------------------------------------------------------------------------------------------------------------
def entry_form(e: Any) -> bool:
    """An entry of the list as Kontor writes it (also one from a backup)."""
    said = e.get("said") if isinstance(e, dict) else None
    return isinstance(e, dict) and isinstance(e.get("id"), str) and ID.match(e["id"]) is not None and isinstance(e.get("area"), str) and 0 < len(e["area"]) <= 200 \
        and isinstance(e.get("name"), str) and e["name"] == file_name(e["name"]) and os.path.splitext(e["name"])[1].lower() in TYPES \
        and type(e.get("size")) is int and 0 <= e["size"] <= MAX_FILE and isinstance(e.get("sha"), str) and re.fullmatch(r"[0-9a-f]{64}", e["sha"]) is not None \
        and e.get("src", "") in ("", WAREHOUSE) and isinstance(e.get("of", ""), str) and re.fullmatch(r"(?:[0-9a-f]{16})?", e.get("of", "")) is not None and isinstance(e.get("at"), str) and re.fullmatch(r"\d{4}-\d\d-\d\d \d\d:\d\d(?::\d\d)?", e["at"]) is not None and isinstance(said, dict) and _said_ok(said)


def _said_ok(said: dict) -> bool:
    fixes = said.get("fixes", {})
    return said.get("kind", "") in ("",) + files.KINDS and all(said.get(k, "") == "" or files.is_month(said[k]) for k in ("from", "to")) \
        and isinstance(fixes, dict) and len(fixes) <= MAX_FIXES + 3 and all(_fix_ok(k, v) for k, v in fixes.items())


def _fix_ok(src: Any, v: Any) -> bool:
    if src == "side":
        return v in (1, -1) and type(v) is int
    if src == "sheet":
        return type(v) is int and 0 <= v < 1000
    if src == "columns":
        return isinstance(v, str) and re.fullmatch(r"\d{1,5}(?:-\d{1,5})?(?:\+\d{1,5}(?:-\d{1,5})?)?~[0-9a-f]{6}", v) is not None
    return isinstance(src, str) and re.fullmatch(r"\d{1,3}:\d{1,7}(?::\d{1,5})?", src) is not None and isinstance(v, dict) and set(v) <= {"v", "no", "out"} \
        and (v.get("out") is True or (type(v.get("v")) is int and abs(v["v"]) <= files.MAX_CENTS)) and ("no" not in v or re.fullmatch(r"\d{3,9}", str(v["no"])) is not None)


def area_form(area: Any, v: Any) -> bool:
    """What the user said about a company's accounts, as Kontor writes it (also from a backup)."""
    return isinstance(area, str) and 0 < len(area) <= 200 and isinstance(v, dict) and set(v) <= {"chart", "own", "begins", "first"} and v.get("first", "") in ("", WAREHOUSE) and v.get("chart", "") in ("",) + skr.CHARTS \
        and v.get("begins", 0) in range(13) and not isinstance(v.get("begins", 0), bool) and isinstance(v.get("own", {}), dict) and len(v.get("own", {})) <= MAX_FIXES \
        and all(isinstance(n, str) and re.fullmatch(r"[1-9]\d{0,8}", n) is not None and p in ITEMS for n, p in v.get("own", {}).items())


def summary(r: dict) -> dict:
    """What the list shows of a file, from what it says."""
    ask = "sheet" if r.get("which_sheet") else "columns" if r.get("which_columns") else "side" if r.get("which_side") else ""
    open_ = [u for u in r.get("unsure") or [] if not u.get("fixed") and u["why"] != ask]          # (one question about them all)
    out = {"kind": r["kind"], "from": r["from"], "to": r["to"], "by": r["by"], "assumed": r["assumed"], "empty": bool(r.get("empty")) or not r["kind"],
           "unsure": len(open_) + r.get("more_unsure", 0), "scan": bool(r.get("scan")), "title": str(r.get("title") or "")[:200], "ask": ask, **({"money": r["money"]} if r.get("money") else {})}
    if r["kind"] == "susa":
        c = r["checks"] if not r.get("empty") else {}
        out.update(lines=len(r["lines"]) + len(r["personal"]), chart=r["chart"], **({"named": r["named"]} if r.get("named") else {}), diff=c.get("diff", 0), sums=c.get("sums", 0), sums_wrong=len(c.get("sums_wrong") or []),
                   people=bool(r.get("people_only")))
    elif r["kind"] == "bwa":
        out.update(lines=len(r["rows"]), cols=len(r["cols"]), cols_ok=sum(1 for c in r["cols"] if c["ok"]), cols_wrong=sum(1 for c in r["cols"] if c["wrong"]))
    elif r["kind"] == "items":
        c = r["checks"] if not r.get("empty") else {}
        out.update(lines=len(r["lines"]), asof=r.get("asof") or "", who=r.get("who") or [], sums=c.get("sums", 0), sums_wrong=len(c.get("sums_wrong") or []))
    elif r["kind"] == "proof":
        out.update(lines=len(r["lines"]), sums=r["checks"]["sums"], sums_wrong=r["checks"]["sums"] - r["checks"]["sums_equal"])
    return out


def replaced(entries: List[dict], first: Iterable[str] = ()) -> Dict[str, str]:
    """{file: the newer one that counts in its place}: of two trial balances (or income statements) of one company up to the same
    month the one loaded last counts -- a corrected one replaces the first (of one second: the later in the list). Statements of values stand
    side by side; of two lists of open items of one day the last for the customers and the last for the suppliers count; a list of customers or suppliers alone, or one of which nothing counts yet (nothing in it, a question about the whole list
    open, amounts in thousands), replaces none. A file the user loaded goes before what the data warehouse says of the same month,
    whichever came later -- he chose it, the other comes by itself --, but for the companies in first: there the warehouse does."""
    out: Dict[str, str] = {}
    last: Dict[tuple, dict] = {}
    lists: Dict[tuple, dict] = {}
    for e in sorted(entries, key=lambda e: ((e.get("src") == WAREHOUSE) == (e.get("area") in first), e.get("at") or "")):
        s = e.get("sum") or {}
        if s.get("kind") == "items" and s.get("asof") and not any(s.get(k) for k in ("empty", "ask", "money")):
            lists.update({(e["area"], s["asof"], w): e for w in s.get("who") or []})
        if s.get("kind") not in ("susa", "bwa") or not s.get("to") or any(s.get(k) for k in ("empty", "people", "ask", "money")):
            continue
        key = (e["area"], s["kind"], s["to"])
        if key in last:
            out[last[key]["id"]] = e["id"]
        last[key] = e
    for a, b in list(out.items()):                       # (three of one month: the last one, for each)
        while b in out:
            b = out[b]
        out[a] = b
    for e in entries:                                    # (open items: customers and suppliers may come in one list or in two)
        s = e.get("sum") or {}
        now = [lists.get((e["area"], s.get("asof"), w)) for w in s.get("who") or []] if s.get("kind") == "items" and not any(s.get(k) for k in ("empty", "ask", "money")) else []
        if now and all(x is not None and x["id"] != e["id"] for x in now):
            out[e["id"]] = now[0]["id"]
    return out


_COMMON = frozenset("gmbh ug kg ohg gbr ag mbh und co haftungsbeschränkt haftungsbeschraenkt verwaltung verwaltungs beteiligung beteiligungs beteiligungen gesellschaft immobilien holding "
                    "der die das am im von".split())


def _own_words(name: str) -> frozenset:
    return frozenset(w for w in re.findall(r"[^\W_]+", name.lower()) if w not in _COMMON and (len(w) > 2 or w.isdigit()))


def named_in(title: str, areas: Dict[str, str]) -> str:
    """The one company (id) a file's own heading names, by the words of its name that no legal form or common word is; "" when none or
    several do."""
    said = _own_words(title)
    hits = {a: w for a, w in ((a, _own_words(n)) for a, n in areas.items()) if w and w <= said}
    best = [a for a, w in hits.items() if not any(w < v for v in hits.values())]
    return best[0] if len(best) == 1 else ""


def _eur(c: Optional[int]) -> Optional[float]:
    return None if c is None else round(c / 100, 2)


SHOWN = 400                                              # lines of a kind the page gets at once


def view(e: dict, r: dict) -> dict:
    """What a file says, for the page: amounts in euros, what is still open first."""
    out: Dict[str, Any] = {k: r.get(k) for k in ("kind", "from", "to", "by", "assumed", "chart", "which_side", "scan", "title", "money", "people_only", "sheets", "sheet", "which_sheet", "columns_by", "left") if k in r}
    ask = "columns" if r.get("which_columns") else ""
    for k in ("which_columns", "columns_of"):
        if k in r:
            out[k] = [{**{x: c[x] for x in ("id", "label", "name") if x in c}, "v": _eur(c.get("v"))} for c in r[k]]
    out.update(id=e["id"], area=e["area"], name=e["name"], at=e["at"], size=e["size"], empty=bool(r.get("empty")) or not r.get("kind"), said={k: v for k, v in e["said"].items() if k != "fixes"},
               side=(e["said"].get("fixes") or {}).get("side"), src=e.get("src") or "")
    unsure = [u for u in r.get("unsure") or [] if u["why"] != ask or u.get("fixed")]          # (asked once, not line by line)
    out["unsure"] = [{**{k: u[k] for k in ("src", "sheet", "row", "no", "name", "why", "text", "fixed") if k in u}, "v": _eur(u.get("v")),
                      **({"set": _fix_eur((e["said"].get("fixes") or {}).get(u["src"]))} if u.get("fixed") else {})} for u in unsure[:SHOWN]]
    out["unsure_more"] = max(0, len(unsure) - SHOWN) + r.get("more_unsure", 0)
    if r.get("kind") == "susa" and not r.get("empty"):
        c = r["checks"]
        out["checks"] = {**{k: _eur(c[k]) for k in ("debit", "credit", "diff")}, "with_personal": c["with_personal"], "sums": c["sums"], "sums_equal": c["sums_equal"],
                         "sums_wrong": [dict(x, by=_eur(x["by"])) for x in c["sums_wrong"]]}
        out["lines"] = [{"no": x["no"], "name": x["name"], "b": _eur(x["b"]), "hand": bool(x.get("hand"))} for x in r["lines"]][:MAX_FIXES]
        out["personal"] = len(r["personal"])
    elif r.get("kind") == "bwa":
        out["cols"] = [{"from": c["from"], "to": c["to"], "ok": c["ok"], "wrong": [dict(x, by=_eur(x["by"])) for x in c["wrong"]]} for c in r["cols"]]
        out["rows"] = [{"key": x["key"], "label": x["label"], "v": [_eur(v) for v in x["v"]]} for x in r["rows"]]
    elif r.get("kind") == "items" and not r.get("empty"):
        c = r["checks"]
        out.update(asof=r.get("asof") or "", who=r["who"], checks={"sums": c["sums"], "sums_equal": c["sums_equal"], "sums_wrong": [dict(x, by=_eur(x["by"])) for x in c["sums_wrong"]]})
        out["lines"] = [{**{k: x[k] for k in ("no", "name", "who", "ref", "date", "due")}, "v": _eur(x["v"]), **({"unread": True} if x.get("unread") else {})} for x in r["lines"]][:MAX_FIXES]
        out["count"] = len(r["lines"])
    elif r.get("kind") == "proof":
        out["cols"] = r["cols"]
        out["lines"] = [{"no": x["no"], "name": x["name"], "pos": x["pos"], "v": [_eur(v) for v in x["v"]]} for x in r["lines"]][:MAX_FIXES]
        out["checks"] = {k: r["checks"][k] for k in ("sums", "sums_equal")}
    return out


def statement_view(e: dict, st: dict, proofs: List[Tuple[dict, dict]] = ()) -> dict:
    """A statement for the page: euros, every amount in its item's own direction (a cost, a loss or a deduction negative); the accounts of
    each item, customers and suppliers in one line. proofs: the company's statements of values (entry, reading), held against it."""
    rows: Dict[str, List[dict]] = {}
    many: Dict[tuple, List[int]] = {}
    for a in st["accounts"]:
        v = a["b"] * (statement.SIDES[skr.POSTS[a["post"]]] if a["post"] else 1)
        if not a["post"] or not a["b"]:
            continue
        if a.get("person"):
            many.setdefault((a["post"], "customers" if a["no"][0] in "123456" else "suppliers"), []).append(v)
        else:
            rows.setdefault(a["post"], []).append({"no": a["no"], "name": a["name"], "v": _eur(v), **({"own": True} if a["own"] else {}), **({"by_side": a["by_side"]} if a.get("by_side") else {})})
    for (post, who), vs in many.items():
        rows.setdefault(post, []).append({"people": who, "n": len(vs), "v": _eur(sum(vs))})
    posts = {**st["posts"], "result": st["result"]}
    sums = {k: sum(posts.get(i, 0) for i in items) for k, items in statement.ASSETS + statement.CLAIMS}
    out = {"id": e["id"], "area": e["area"], "name": e["name"], "at": e["at"], "from": e["sum"]["from"], "to": e["sum"]["to"], "assumed": bool(e["sum"].get("assumed")), "named": e["sum"].get("named") or "",
           "chart": st["chart"], "chart_by": st["chart_by"], "posts": {k: _eur(v) for k, v in posts.items()}, "sums": {k: _eur(v) for k, v in sums.items()},
           "steps": {k: _eur(v) for k, v in statement.subtotals(st).items()}, "accounts": rows,
           "loose": [{"no": a["no"], "name": a["name"], "v": _eur(a["b"])} for a in st["loose"] if a["b"]], "open": st["open"],
           "off": {k: _eur(v) for k, v in st["off"].items()}, "nothing": not st["accounts"], "people": {**st["people"], "off": {k: _eur(v) for k, v in st["people"]["off"].items()}},
           "claims": _eur(st["equity"] + st["liabilities"]), **{k: _eur(st[k]) for k in ("result", "assets", "equity", "liabilities", "diff")}, "proofs": []}
    for pe, pr in proofs:
        diff = statement.against(pr, e["sum"]["to"], st)
        if diff is not None:
            out["proofs"].append({"id": pe["id"], "name": pe["name"], "n": len(diff), "lines": [{"no": x["no"], "name": x["name"], "proof": _eur(x["proof"]), "susa": _eur(x["susa"]), "by": _eur(x["by"])} for x in diff[:SHOWN]]})
    return out


def apart_view(a: dict, counts: str) -> dict:
    """Where the user's file and the data warehouse say something else of the same month (Books.apart), in euros; counts: the entry shown."""
    return {"counts": "warehouse" if counts == a["warehouse"]["id"] else "file", **{k: {x: a[k][x] for x in ("id", "name", "at")} for k in ("file", "warehouse")}, "n": len(a["lines"]),
            "lines": [{**x, **{k: _eur(x[k]) for k in ("file", "warehouse", "by")}} for x in a["lines"][:SHOWN]]}


def items_view(got: Dict[str, dict]) -> Dict[str, dict]:
    """The open items for the pages (Books.items), in euros."""
    line = lambda x: {**x, "v": _eur(x["v"])}
    held = lambda c: c and {**c, **{k: _eur(c[k]) for k in ("items", "books", "by")}, "n": len(c["diffs"]), "diffs": [{**d, **{k: _eur(d[k]) for k in ("items", "books", "by")}} for d in c["diffs"][:SHOWN]]}
    return {who: {**x, "sum": _eur(x["sum"]), "overdue": _eur(x["overdue"]), "buckets": {k: _eur(v) for k, v in x["buckets"].items()}, "against": held(x["against"]), "n": len(x["people"]),
                  "people": [{**p, "sum": _eur(p["sum"]), "overdue": _eur(p["overdue"]), "n": len(p["items"]), "items": [line(i) for i in p["items"][:SHOWN]]} for p in x["people"][:SHOWN]]} for who, x in got.items()}


EQUITY = ("capital", "reserves", "retained", "partners", "result")


def beside_view(e: dict, st: dict, got: dict) -> dict:
    """The balance sheet beside the accounts (statement.beside) for the pages Bilanz and Übersicht: euros, the file it is from, what is open."""
    posts = {**st["posts"], "result": st["result"]}
    return {"id": e["id"], "name": e["name"], "at": e["at"], "from": e["sum"]["from"], "to": e["sum"]["to"], "chart": st["chart"], "open": st["open"],
            "loose": len([a for a in st["loose"] if a["b"]]), "rows": [{**r, **{k: _eur(r[k]) for k in ("books", "accounts", "apart")}} for r in got["rows"]],
            **{k: _eur(got[k]) for k in ("books", "accounts", "apart")}, "equity": {k: _eur(posts[k]) for k in EQUITY if posts.get(k)}}


def figures_view(f: dict) -> dict:
    """The key figures for the page (Books.figures), in euros, with the shares and multiples they make."""
    flow = lambda x: x and {"v": _eur(x["v"]), "parts": {k: _eur(v) for k, v in x["parts"].items()}, "of": x["of"], "mixed": x["mixed"], "kind": x["kind"]}
    v = lambda x: x["v"] if x else None
    now, was = {k: v(x) for k, x in f["flows"].items()}, {k: v(x and x["prev"]) for k, x in f["flows"].items()}
    st, year = f["stocks"], v(f["year"])
    some = lambda k, of: st[k][of] if st else None
    share = {"gross_margin": [figures.margin(x["gross"], x["revenue"]) for x in (now, was)], "ebitda_margin": [figures.margin(x["ebitda"], x["revenue"]) for x in (now, was)],
             "equity_ratio": [figures.margin(some("equity", of), some("total", of)) for of in ("v", "prev")]}
    return {**{k: f[k] for k in ("to", "from", "begin", "assumed", "span", "months", "last")}, "files": {k: {**x, "off": _eur(x["off"])} for k, x in f["files"].items()}, "flows": {k: x and {**flow(x), "prev": flow(x["prev"])} for k, x in f["flows"].items()},
            "stocks": {k: {"v": _eur(x["v"]), "prev": _eur(x["prev"]), "parts": {p: _eur(c) for p, c in x["parts"].items()}} for k, x in st.items() if k != "total"},
            "beside": {k: _eur(x) for k, x in f["beside"].items()}, "of": f.get("of") or "", "of_last": f.get("of_last") or "", "shares": share, "year": flow(f["year"]),
            "times": figures.times(some("net_debt", "v"), year), "bwa": {k: _eur(x) for k, x in f["bwa"].items()}}


def _fix_eur(f: Optional[dict]) -> Optional[dict]:
    return None if not f else {"out": True} if f.get("out") else {"v": _eur(f.get("v")), **({"no": f["no"]} if f.get("no") else {})}


def fixes_in(given: Any) -> dict:
    """What the page sends about single lines -- {src: {"v": euros, "no"} | {"out": true} | null}, "side": 1 | -1 | null -- in cents. Refused
    when it is anything else."""
    out: Dict[str, Any] = {}
    for src, f in (given or {}).items():
        if isinstance(f, dict) and not f.get("out"):
            v = f.get("v")
            if isinstance(v, bool) or not isinstance(v, (int, float)) or not abs(v) <= files.MAX_CENTS / 100:         # (also: no NaN)
                raise Refused(tr("s_bu_angabe"))
            f = {"v": int(round(v * 100)), **({"no": str(f["no"])} if f.get("no") else {})}
        out[src] = f
    return out


class Books:
    """The files of all companies in Kontor's store."""

    def __init__(self, store: Store, layout: Callable[[bytes], dict]) -> None:
        self.store, self._layout = store, layout

    def entries(self) -> List[dict]:
        """The list (shared: not to be changed)."""
        doc = self.store.load_shared(INDEX, {}) or {}
        return [e for e in (doc.get("files") if isinstance(doc, dict) else None) or [] if entry_form(e)]

    def of(self, fid: str) -> dict:
        e = next((x for x in self.entries() if x["id"] == fid), None)
        if e is None:
            raise Refused(tr("s_bu_weg"))
        return e

    def listing(self) -> List[dict]:
        """What the page shows of every file, the newest period first."""
        with LOCK:
            self._read_again()
            entries = self.entries()
        gone = replaced(entries, self.warehouse_first())
        out = [{**{k: e[k] for k in ("id", "area", "name", "size", "at")}, **({"src": e["src"]} if e.get("src") else {}), "said": {k: v for k, v in e["said"].items() if k != "fixes"}, "fixes": len(e["said"].get("fixes") or {}),
                **(e.get("sum") or {}), **({"diff": _eur(e["sum"]["diff"])} if "diff" in (e.get("sum") or {}) else {}), **({"replaced": gone[e["id"]]} if e["id"] in gone else {})} for e in entries]
        return sorted(out[::-1], key=lambda e: (e.get("to") or "9999", e["at"]), reverse=True)

    # -- reading --------------------------------------------------------------------------------------------------------------
    def _table(self, data: bytes, ext: str) -> dict:
        try:
            if ext == ".pdf":
                if data[:5] != b"%PDF-" and b"%PDF-" not in data[:1024]:
                    raise Refused(tr("s_bu_kein_pdf"))
                book = pdf_tables.book(self._layout(data))
            else:
                book = table_text.read_csv(data) if ext in table_text.TEXT_TYPES else table_text.read_xlsx(data)
        except table_text.Unreadable as e:
            raise _refused(e)
        if not any(sh["cells"] for sh in book["sheets"]):
            raise Refused(tr("s_bu_leer"))
        return book

    def _say(self, e: dict, book: dict) -> dict:
        """What a file says, with what the user said about it: kept, and in short for the list."""
        said = e["said"]
        try:
            r = files.read_own(book) if e.get("src") == WAREHOUSE else files.read(book, e["name"], said.get("kind") or "", said.get("fixes"), e["at"][:7], self._begins(e["area"]))
        except table_text.Unreadable as ex:
            raise _refused(ex)
        for k in ("from", "to"):
            if said.get(k):
                r[k] = said[k]
        if said.get("to"):
            r["by"], r["assumed"] = "you", False
        if said.get("from"):
            r.pop("named", None)
        if r["kind"] == "items":                         # (a list of a day)
            r["from"] = r["to"]
            if r["to"] and (r.get("asof") or "")[:7] != r["to"]:
                r["asof"] = open_items.last_day(r["to"])
        elif said.get("from"):
            pass
        elif said.get("to"):                             # (the end alone: since the business year began)
            begins = self._begins(e["area"])
            r["from"], r["assumed"] = files.year_of(said["to"], begins), not begins
        r["of"] = _mark(e)
        self.store.save(_part(e["id"], "read.json"), r)
        e["v"], e["sum"] = files.V, summary(r)
        return r

    def _read_again(self) -> None:
        """Files read by an older version of the rules (after an update, a backup from before): read anew from their tables."""
        old = [e["id"] for e in self.entries() if e.get("v") != files.V or not isinstance(e.get("sum"), dict)]
        if not old:
            return
        doc = self.store.load(INDEX, {}) or {}
        for e in doc.get("files") or []:
            if isinstance(e, dict) and e.get("id") in old:
                try:
                    self._say(e, files.unpack(self.store.load(_part(e["id"], "json"))))
                except (ValueError, KeyError, TypeError, StoreDamaged):      # its table does not read (or not in time): the file stays, and says nothing -- until it is opened again (read)
                    e.update(v=files.V, sum=dict(_BROKEN))
        self.store.save(INDEX, doc)

    def read(self, fid: str) -> dict:
        """What a file says (accounting_files.read, shared: not to be changed); {} when it does not read any more."""
        with LOCK:
            self._read_again()
            e = self.of(fid)
            keep = lambda **kv: self.store.update(INDEX, lambda doc: [x.update(kv) for x in doc.get("files") or [] if isinstance(x, dict) and x.get("id") == fid and _mark(x) == _mark(e)], {})
            try:
                r = self.store.load_shared(_part(fid, "read.json"), None)
            except StoreDamaged:
                r = None
            if not isinstance(r, dict) or r.get("v") != files.V or r.get("of") != _mark(e):             # (gone, damaged, or not what the list says of it: read anew)
                e = dict(e)
                try:
                    r = self._say(e, files.unpack(self.store.load(_part(fid, "json"))))
                except (ValueError, KeyError, TypeError, StoreDamaged):
                    if e.get("sum") != _BROKEN:          # (it counts nowhere any more, and the list says so)
                        keep(v=files.V, sum=dict(_BROKEN))
                    return {}
                keep(v=e["v"], sum=e["sum"])
            return r

    # -- changes --------------------------------------------------------------------------------------------------------------
    def add(self, area: str, name: str, data: bytes, kind: str = "", lo: str = "", hi: str = "") -> dict:
        """A file of a company, taken: read first (what cannot be read is refused, never kept unread), then written -- the file, its table,
        what it says, the list last. Returns its entry."""
        name = file_name(name)
        ext = os.path.splitext(name)[1].lower()
        if ext not in TYPES:
            raise Refused(tr("s_bu_typ"))
        if not data:
            raise Refused(tr("s_bu_leer"))
        if len(data) > MAX_FILE:
            raise Refused(tr("s_datei_zu_gross_max_d") % (MAX_FILE >> 20))
        sha = hashlib.sha256(data).hexdigest()
        self._new(area, sha)
        book = self._table(data, ext)                    # (a PDF takes the helper seconds: outside the lock)
        with LOCK:
            self._new(area, sha)
            e = {"id": secrets.token_hex(8), "area": area, "name": name, "size": len(data), "sha": sha, "at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                 "said": _said(kind, lo, hi)}
            try:
                self.store.write_bytes(_part(e["id"], "src"), data)
                self.store.save(_part(e["id"], "json"), files.pack(book))
                self._say(e, files.unpack(files.pack(book)))
                self.store.update(INDEX, lambda doc: doc.__setitem__("files", [x for x in doc.get("files") or [] if isinstance(x, dict)] + [e]), {})
            except Exception:
                self._drop(e["id"])
                raise
        return e

    def fetched(self, files_: List[dict], of: Optional[Dict[str, str]] = None) -> int:
        """Trial balances out of the data warehouse (warehouse.run), taken over together: every one read and written first, then the list
        once -- before that nothing counts, and a failure leaves everything as it was. One of the same company and month from there is
        replaced. of: {area: where its lists come from now (warehouse.origins)} -- one of theirs from elsewhere (another company assigned
        before, another project) goes: it says nothing of this company. How many were taken."""
        of = of or {}
        with LOCK:
            entries, added = self.entries(), []
            old = [x for x in entries if x.get("src") == WAREHOUSE and (of.get(x["area"], x.get("of", "")) != x.get("of", "") or any((f["area"], f["to"]) == (x["area"], x["said"].get("to")) for f in files_))]
            if not files_ and not old:
                return 0
            if len(entries) - len(old) + len(files_) > MAX_FILES:
                raise Refused(tr("s_bu_zu_viele") % MAX_FILES)
            try:
                for f in files_:
                    e = {"id": secrets.token_hex(8), "area": f["area"], "name": file_name(f["name"]), "size": len(f["data"]), "sha": hashlib.sha256(f["data"]).hexdigest(),
                         "at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"), "src": WAREHOUSE, "mark": f["mark"], "of": of.get(f["area"], ""), "said": _said("susa", f["from"], f["to"])}
                    added.append(e)
                    table = files.pack(self._table(f["data"], ".csv"))
                    self.store.write_bytes(_part(e["id"], "src"), f["data"])
                    self.store.save(_part(e["id"], "json"), table)
                    r = self._say(e, files.unpack(table))
                    if len(r["lines"]) + len(r["personal"]) != f["data"].count(b"\n") - 1:
                        raise Refused(tr("s_bu_unlesbar"))
                drop = {x["id"] for x in old}
                self.store.update(INDEX, lambda doc: doc.__setitem__("files", [x for x in doc.get("files") or [] if isinstance(x, dict) and x.get("id") not in drop] + added), {})
            except Exception:
                for e in added:
                    self._drop(e["id"])
                raise
            for x in old:
                self._drop(x["id"])
            return len(added)

    def marks(self, of: Optional[Dict[str, str]] = None) -> Dict[Tuple[str, str], str]:
        """{(company, month): the mark it was fetched from the data warehouse with} -- of: only what comes from there now (fetched). One
        that does not read any more has none: it is fetched again."""
        return {(e["area"], e["said"].get("to", "")): "" if (e.get("sum") or {}).get("broken") else str(e.get("mark") or "") for e in self.entries()
                if e.get("src") == WAREHOUSE and (of is None or of.get(e["area"]) == e.get("of", ""))}

    def warehouse_first(self) -> frozenset:
        return frozenset(k for k, v in self.areas().items() if v.get("first") == WAREHOUSE)

    def apart(self, area: str, to: str) -> Optional[dict]:
        """A month both the user's file and the data warehouse say something of: {"file", "warehouse": their entries, "lines": [{"no", "name", "file",
        "warehouse", "by"}] -- the accounts whose balances differ, in cents}. None: only one of them does."""
        got = [e for e in sorted(self.entries(), key=lambda e: e["at"]) if e["area"] == area and (e.get("sum") or {}).get("kind") == "susa" and e["sum"].get("to") == to and not e["sum"].get("empty") and not _idle(e)]
        two = [next((e for e in reversed(got) if (e.get("src") == WAREHOUSE) == dwh), None) for dwh in (False, True)]
        if None in two:
            return None
        said: List[Dict[str, List[Any]]] = []
        both = [self.read(e["id"]) for e in two]
        people = all(r.get("personal") for r in both)    # (customers and suppliers: their sum stands on the collective account anyway)
        for r in both:
            have: Dict[str, List[Any]] = {}
            for x in (r.get("lines") or []) + ((r.get("personal") or []) if people else []):
                k = str(x["no"]).lstrip("0")
                have[k] = [str(x["no"]), x["name"], have.get(k, [0, 0, 0])[2] + x["b"]]
            said.append(have)
        mine, theirs = said
        lines = []
        for k in sorted(set(mine) | set(theirs), key=lambda k: (len(k), k)):
            a, b = mine.get(k), theirs.get(k)
            if (a[2] if a else 0) != (b[2] if b else 0):
                lines.append({"no": (a or b)[0], "name": (a or b)[1], "file": a[2] if a else None, "warehouse": b[2] if b else None, "by": (b[2] if b else 0) - (a[2] if a else 0)})
        return {"file": two[0], "warehouse": two[1], "lines": lines}

    def _new(self, area: str, sha: str) -> None:
        entries = self.entries()
        if len(entries) >= MAX_FILES:
            raise Refused(tr("s_bu_zu_viele") % MAX_FILES)
        same = next((x for x in entries if x["area"] == area and x["sha"] == sha), None)
        if same:
            raise Refused(tr("s_bu_schon_da") % same["name"])

    def change(self, fid: str, kind: Optional[str] = None, lo: Optional[str] = None, hi: Optional[str] = None, area: Optional[str] = None, fixes: Optional[dict] = None) -> dict:
        """What the user says about a file: its kind, its period ("": as Kontor read it), its company, single lines (fixes: {src: {"v",
        "no"} | {"out"} | None to take it back; "side", "sheet", "columns": about the whole list, accounting_files.read})."""
        with LOCK:
            doc = self.store.load(INDEX, {}) or {}
            if self.of(fid).get("src"):
                raise Refused(tr("s_bu_dwh_fest"))       # (it says what the warehouse says; fetched anew, a change would be gone)
            e = next(x for x in doc["files"] if isinstance(x, dict) and x.get("id") == fid)
            said = dict(e["said"])
            if area is not None:
                if any(x["area"] == area and x["sha"] == e["sha"] and x["id"] != fid for x in self.entries()):
                    raise Refused(tr("s_bu_schon_da") % e["name"])
                e["area"] = area
            if kind is not None and kind != (said.get("kind") or ""):
                said["fixes"] = {}                       # (another kind: other lines -- what was said of the first ones means nothing there)
            new = _said(said.get("kind", "") if kind is None else kind, said.get("from", "") if lo is None else lo, said.get("to", "") if hi is None else hi)
            every = dict(said.get("fixes") or {})
            if "sheet" in (fixes or {}) and (fixes or {})["sheet"] != every.get("sheet"):
                every = {k: v for k, v in every.items() if k not in ("columns", "side")}          # (another sheet: what was said of the first one's columns holds there)
            for src, v in (fixes or {}).items():
                if v is None:
                    every.pop(src, None)
                elif _fix_ok(src, v):
                    every[src] = v
                else:
                    raise Refused(tr("s_bu_angabe"))
            if len(every) > MAX_FIXES:
                raise Refused(tr("s_bu_angabe"))
            new["fixes"] = every
            e["said"] = new
            try:
                book = files.unpack(self.store.load(_part(fid, "json")))
            except (ValueError, StoreDamaged):
                raise Refused(tr("s_bu_unlesbar"))
            self._say(e, book)
            self.store.save(INDEX, doc)
            return e

    def remove(self, fid: str) -> dict:
        """A file gone, with everything read from it."""
        with LOCK:
            e = self.of(fid)
            self.store.update(INDEX, lambda doc: doc.__setitem__("files", [x for x in doc.get("files") or [] if not (isinstance(x, dict) and x.get("id") == fid)]), {})
            self._drop(fid)
            return e

    def forget_all(self) -> None:
        """Everything gone (the program reset): the list and every file of the folder, also one the list does not know."""
        with LOCK:
            self.store.delete(INDEX)
            for name in _names(self.store.data_dir):
                if name.startswith(FOLDER + os.sep):
                    self.store.delete(name[:-len(".enc")] if name.endswith(".enc") else name)
                    _remove(os.path.join(self.store.data_dir, name))         # (one set aside as damaged, left from an interrupted writing)

    def _drop(self, fid: str) -> None:
        for what in ("src", "json", "read.json"):
            self.store.delete(_part(fid, what))

    def original(self, fid: str) -> Optional[bytes]:
        """The file as it came, to look at again."""
        self.of(fid)
        try:
            return self.store.read_bytes(_part(fid, "src"))
        except StoreDamaged:
            return None

    # -- the statement --------------------------------------------------------------------------------------------------------
    def areas(self) -> Dict[str, dict]:
        """{company: {"chart": the chart of accounts the user chose, "own": {account: item}}} (shared: not to be changed)."""
        doc = self.store.load_shared(INDEX, {}) or {}
        got = doc.get("areas") if isinstance(doc, dict) else None
        return {k: v for k, v in (got if isinstance(got, dict) else {}).items() if area_form(k, v)}

    def _begins(self, area: str) -> int:
        """The month a company's business year begins with, as the user said (0: nothing said)."""
        return (self.areas().get(area) or {}).get("begins") or 0

    def arrange(self, area: str, chart: Optional[str] = None, own: Optional[dict] = None, begins: Optional[int] = None, first: Optional[str] = None) -> None:
        """What the user says about a company's accounts: its chart ("": as Kontor recognises it), the item of single accounts (None: as the
        chart has it), the month its business year begins with (0: January, as assumed) -- its files are read anew then. An account by its number without the noughts before it: an Excel file loses them, a CSV keeps them."""
        with LOCK:
            doc = self.store.load(INDEX, {}) or {}
            here = dict(self.areas())
            was = here.get(area, {})
            now = {"chart": was.get("chart", ""), "own": dict(was.get("own") or {}), "begins": was.get("begins") or 0, "first": was.get("first") or ""}
            if first is not None:
                now["first"] = first
            if begins is not None:
                now["begins"] = begins
            if chart is not None:
                now["chart"] = chart
            for no, post in ((str(k).lstrip("0"), v) for k, v in (own or {}).items()):
                if post is None:
                    now["own"].pop(no, None)
                else:
                    now["own"][no] = post
            if not area_form(area, now):
                raise Refused(tr("s_bu_angabe"))
            here[area] = {k: v for k, v in now.items() if v or k not in ("begins", "first")}
            doc["areas"] = {k: v for k, v in here.items() if any(v.values())}
            if now["begins"] != (was.get("begins") or 0):
                for e in doc.get("files") or []:
                    if isinstance(e, dict) and e.get("area") == area:
                        e["v"] = 0                       # (read anew: _read_again)
            self.store.save(INDEX, doc)

    def counting(self, area: str, kind: str = "susa") -> List[dict]:
        """The files of a company that count: one per month up to which they go (the last loaded), the newest first. One with a question open
        (or in thousands) only where no other says anything of the month: nothing of it counts yet, and that is what is shown. Statements of
        values and open items: every one."""
        with LOCK:
            self._read_again()
            entries = [e for e in self.entries() if e["area"] == area]
        gone = replaced(entries, self.warehouse_first())
        got = [e for e in entries if e["id"] not in gone and (e.get("sum") or {}).get("kind") == kind and e["sum"].get("to") and not e["sum"].get("empty")]
        if kind in ("proof", "items"):
            return sorted(got, key=lambda e: e["sum"]["to"], reverse=True)
        best = {e["sum"]["to"]: e for e in sorted(got, key=lambda e: (not _idle(e), e["at"]))}
        return [best[to] for to in sorted(best, reverse=True)]

    def shown(self, area: str, to: str = "") -> Tuple[List[dict], Optional[dict]]:
        """The trial balances of a company that count, and the one to show: of the month asked for, else the newest that says something (one with
        a question open, or of customers alone, only where there is no other). One that turns out damaged counts no more (read)."""
        got = self.counting(area)
        while got:
            e = next((x for x in got if x["sum"]["to"] == to), None) or next((x for x in got if not _idle(x)), got[0])
            if self.read(e["id"]):
                return got, e
            left = [x for x in self.counting(area) if x["id"] != e["id"]]
            got = left if len(left) < len(got) else []
        return got, None

    def statement(self, e: dict) -> dict:
        """Balance sheet and income statement of one trial balance (statement.build), with the chart they go by and who says so."""
        r, mine = self.read(e["id"]) or {"lines": [], "personal": []}, self.areas().get(e["area"]) or {}
        chart, by = mine.get("chart") or "", "you"
        if not chart:
            chart, by = r.get("chart") or "", "names"
        if not chart:                                    # (a short list names too little: as the company's other lists)
            chart = next((x["sum"]["chart"] for x in self.counting(e["area"]) if x["sum"].get("chart")), "")
        return dict(statement.build(r, chart, r.get("digits") or 4, mine.get("own")), chart=chart, chart_by=by if chart else "", digits=r.get("digits") or 4)

    def items(self, area: str, to: str = "") -> Dict[str, dict]:
        """The open items of a company's customers and suppliers (open_items.aged), each from the newest list that has them -- up to the month asked
        for --, seen from that list's day: {"customers" | "suppliers": {"id", "name", "at", "asof", "sum", "overdue", "buckets", "people", "open":
        lines still to look at, "sums_wrong", "against": held against the trial balance of the same day (open_items.against), None: there is none}}."""
        got = [e for e in self._sound(area, "items") if e["sum"].get("asof") and not any(e["sum"].get(k) for k in ("ask", "money")) and (not to or e["sum"]["to"] <= to)]
        out: Dict[str, dict] = {}
        for i, who in enumerate(open_items.WHO):
            e = next(iter(sorted((x for x in got[::-1] if who in x["sum"]["who"]), key=lambda x: (x["sum"]["asof"], x["at"]), reverse=True)), None)
            if e is None:
                continue
            r, asof = self.read(e["id"]), e["sum"]["asof"]
            books = next((x for x in self._sound(area) if x["sum"]["to"] == asof[:7] and not _idle(x) or x["sum"]["to"] == asof[:7] and x["sum"].get("people")), None) if asof == open_items.last_day(asof[:7]) else None
            held = None
            if books:
                st = self.statement(books)
                have = _collective(st, i)
                held = open_items.against(r["lines"], who, self.read(books["id"]), have)
            out[who] = {**{k: e[k] for k in ("id", "name", "at")}, "asof": asof, **open_items.aged(r["lines"], who, asof), "open": e["sum"]["unsure"], "sums_wrong": e["sum"]["sums_wrong"],
                        "against": held and dict(held, id=books["id"])}
        return out

    # -- key figures ---------------------------------------------------------------------------------------------------------
    def figures(self, area: str, to: str = "", span: str = "year") -> Optional[dict]:
        """A company's key figures (figures.py) up to a month (else the newest there is), in cents: {"to", "from", "begin": when its business year begins ("assumed": nobody says so), "span", "months": every month to
        choose, "flows": {figure: {"v", "parts", "of", "kind", "mixed", "prev"}}, "stocks": {figure: {"v", "parts", "prev"}}, "last": the balance
        sheet they are compared with, "year": the EBITDA of the last twelve months, "beside", "bwa": {figure: what the statement says of the same
        stretch, where it is another amount than the trial balances'}, "files": {id: what to know of a file used}}.
        span: "year" since the business year began, "month" the month alone, "12" the last twelve months. prev: the same stretch a year
        before. What the files do not say is None. None: they say nothing at all."""
        steps, built, about = self._months(area)
        months = sorted({m for m in built} | {figures.month_of(x["b"] - 1) for x in steps.steps}, reverse=True)
        if not months:
            return None
        to = to if to in months else months[0]
        begin, guess = (built[to][0]["sum"]["from"], False) if to in built else self._year_so_far(area, to, steps, built)
        lo = {"month": to, "12": files.shift(to, -11)}.get(span, begin)
        back = lambda m: files.shift(m, -12)
        flows = {k: steps.between(lo, to, k) for k in figures.FLOWS}
        said = {k: steps.between(lo, to, k, (("bwa",),)) for k, x in flows.items() if x and x["kind"] == "susa" and not x["mixed"]}
        out = {"to": to, "from": lo, "begin": begin, "assumed": guess, "span": span, "months": months, "stocks": {}, "beside": {}, "last": "", "year": steps.between(files.shift(to, -11), to, "ebitda"),
               "flows": {k: x and dict(x, prev=steps.between(back(lo), back(to), k)) for k, x in flows.items()}, "bwa": {k: x["v"] for k, x in said.items() if x and x["v"] != flows[k]["v"]}}
        if to in built:
            last = next((m for m in (back(to), files.shift(built[to][0]["sum"]["from"], -1)) if m in built), "")
            now, was = figures.of_balance(built[to][1]), figures.of_balance(built[last][1]) if last else {}
            out.update(last=last, beside=now.pop("beside"), of=built[to][0]["id"], of_last=built[last][0]["id"] if last else "",
                       stocks={k: {"v": sum(v.values()), "parts": v, "prev": sum(was[k].values()) if last else None} for k, v in now.items()})
        used = {i for x in [*out["flows"].values(), *[(x or {}).get("prev") for x in out["flows"].values()], out["year"]] if x for i, _ in x["of"]} | {out.get("of"), out.get("of_last")}
        out["files"] = {k: v for k, v in about.items() if k in used}
        return out

    def _year_so_far(self, area: str, to: str, steps: "figures.Months", built: Dict[str, Tuple[dict, dict]]) -> Tuple[str, bool]:
        """The first month of the business year a month without a trial balance is in, and whether that is assumed: as the user said; as the newest trial
        balance before it, where an income statement up to this month (Kumuliert) begins with the same one, or that one ended in the same calendar
        year. Else assumed: of what the statements begin with January, or the longest that is no quarter; after a whole year the month that one began
        with; a year not over yet as it stands; January."""
        begins, end = self._begins(area), figures.month_no(to) + 1
        if begins:
            return files.year_of(to, begins), False
        month, no = figures.month_of, figures.month_no
        far = sorted((n for n in {end - x["a"] for x in steps.steps if x["b"] == end} if 1 < n <= 12), key=lambda n: (month(end - n)[5:] == "01", n not in (3, 12), n != 3, n))
        last = next((x["sum"] for m, (x, _) in sorted(built.items(), reverse=True) if m < to), None)
        if last:
            near, whole = end - no(last["from"]) <= 12, no(last["to"]) + 1 - no(last["from"]) == 12
            if near and (end - no(last["from"]) in far or last["to"][:4] == to[:4]) and not whole:
                return last["from"], bool(last.get("assumed"))
            if whole:
                return files.year_of(to, int(last["from"][5:])), bool(last.get("assumed"))
            if near and last["to"][5:] != "12" and not far:
                return last["from"], True
        return (month(end - far[-1]) if far else files.year_of(to, 0)), True

    def _sound(self, area: str, kind: str = "susa") -> List[dict]:
        """The files that count (counting), read: one that turns out damaged counts no more, and the one before it of the same stretch does."""
        got = self.counting(area, kind)
        for _ in range(len(got)):
            if all(self.read(e["id"]) for e in got):
                break
            got = self.counting(area, kind)
        return [e for e in got if self.read(e["id"])]

    def ebitda(self, area: str) -> Optional[dict]:
        """The EBITDA of the last twelve months the files say, as a source for the company's value: {"v" (cents), "from", "to", "parts", "files":
        [{"id", "name", "sign", ...}], "ready": whether nothing of it is still open, "assumed": a start of the business year nobody said, "mixed": partly
        out of income statements, which leave out what is neutral} -- ready only without either. The newest month there is one for; None: no
        twelve months."""
        steps, _, about = self._months(area)
        for m in sorted({x["b"] for x in steps.steps}, reverse=True):
            lo, to = figures.month_of(m - 12), figures.month_of(m - 1)
            got = steps.between(lo, to, "ebitda")
            if got:
                used = [dict(about[i], sign=sign) for i, sign in got["of"]]
                return {"v": got["v"], "from": lo, "to": to, "parts": got["parts"], "mixed": got["mixed"], "files": used, "assumed": any(x["assumed"] for x in used),
                        "ready": not got["mixed"] and not any(x["open"] or x["loose"] or x["off"] or x["assumed"] for x in used)}
        return None

    def profit(self, area: str, year: int) -> Optional[dict]:
        """The profit of the business year that ends in a calendar year (§ 4a Abs. 2 Nr. 2 EStG), before the taxes on income, as far as the files
        go: {"v" (cents; None where an income statement does not say what of it is such tax), "result": after them, "tax": those taxes (a cost
        negative), "from", "to", "end": the year's last month, "files": as in ebitda, "assumed", "mixed", "ready"}. None: they say nothing of it."""
        steps, built, about = self._months(area)
        for to in sorted({m for m in built} | {figures.month_of(x["b"] - 1) for x in steps.steps}, reverse=True):
            if not year - 1 <= int(to[:4]) <= year:
                continue
            begin, guess = (built[to][0]["sum"]["from"], False) if to in built else self._year_so_far(area, to, steps, built)
            says = self._begins(area)                    # (a first year may be short: then only what the user said tells when it ends)
            end, guess = files.shift(files.year_of(to, says) if says else begin, 11), guess or (not says and begin[5:] != "01")
            got = steps.between(begin, to, "result") if int(end[:4]) == year and begin <= to <= end else None
            if got:
                parts = got["parts"]
                # (what is neutral in an income statement may hold the tax where it prints none of its own)
                known = "income_tax" in parts or ("ebitda" in parts and not parts.get("neutral"))
                used = [dict(about[i], sign=sign) for i, sign in got["of"]]
                assumed = guess or any(x["assumed"] for x in used)
                return {"v": got["v"] - parts.get("income_tax", 0) if known else None, "result": got["v"], "tax": parts.get("income_tax", 0) if known else None, "from": begin, "to": to, "end": end,
                        "files": used, "assumed": assumed, "mixed": got["mixed"], "ready": not got["mixed"] and not assumed and not any(x["open"] or x["loose"] or x["off"] for x in used)}
        return None

    def worth(self, area: str) -> dict:
        """What the company's value rests on (valuation.py), all in cents: {"windows": [{"to", "from", "v", "parts", "names": the files it is from,
        "why": what keeps it from counting (a reason of valuation.text each; none: it counts)}] -- the EBITDA of every twelve months the files
        prove, by their end --, "balances": [{"to", "posts": the financial items and what stands beside them, "why"}] of every trial balance}."""
        steps, built, about = self._months(area)

        def why(x: dict, whole: bool = True) -> List[list]:
            return [r for r, on in ((["fw_f_offen", x["open"], x["name"]], x["open"]), (["fw_f_ohne_posten", x["loose"], x["name"]], x["loose"]),
                                    (["fw_f_soll_haben", x["name"]], x["off"]), (["fw_f_beginn", x["name"]], whole and x["assumed"])) if on]
        out: dict = {"windows": [], "balances": [{"to": to, "why": why(about[e["id"]], False), "posts": {k: st["posts"].get(k, 0) for k in WORTH if st["posts"].get(k)}}
                                                 for to, (e, st) in sorted(built.items())]}
        for end in sorted({x["b"] for x in steps.steps}):
            lo, to = figures.month_of(end - 12), figures.month_of(end - 1)
            got = steps.between(lo, to, "ebitda")
            if got:
                used = [about[i] for i in dict.fromkeys(i for i, _ in got["of"])]
                out["windows"].append({"from": lo, "to": to, "v": got["v"], "parts": got["parts"], "names": [x["name"] for x in used],
                                       "why": [r for x in used for r in why(x)] + ([["fw_f_gemischt"]] if got["mixed"] else [])})
        return out

    def _state(self, area: str) -> str:
        """What the files of a company and what was said about them are, in short: the same as long as they say the same."""
        with LOCK:
            self._read_again()
            return hashlib.sha256(json.dumps([[(e["id"], _mark(e), e.get("sum")) for e in self.entries() if e["area"] == area], self.areas().get(area)], sort_keys=True).encode("utf-8")).hexdigest()[:16]

    def _months(self, area: str) -> Tuple["figures.Months", Dict[str, Tuple[dict, dict]], Dict[str, dict]]:
        """What a company's files say of its months: (the steps, {month: (file, its statement)}, {file: what to know of it})."""
        steps, built, about = figures.Months(), {}, {}
        know = lambda e, **more: about.__setitem__(e["id"], {"id": e["id"], **{k: e[k] for k in ("name", "at")}, **{k: e["sum"].get(k) or "" for k in ("kind", "from", "to")}, "assumed": bool(e["sum"].get("assumed")), **more})
        for e in self._sound(area):
            st = self.statement(e) if e["sum"].get("from") else {"accounts": []}
            if st["accounts"] and (st["chart"] or not st["loose"]):
                built[e["sum"]["to"]] = (e, st)
                loose = [a for a in st["loose"] if a["b"]]
                know(e, open=st["open"], loose=len(loose), off=st["off"]["debit_credit"])
                steps.add(e["sum"]["from"], e["sum"]["to"], "susa", e["id"], figures.of_statement(st))
        # The newest first: what a later one says of a stretch goes before. A figure it cannot say is taken from an earlier one only where the two agree on
        # everything else they both say of it -- never the revenue of one and the profit of the other.
        said: Dict[Tuple[str, str], Dict[str, int]] = {}
        for e in self._sound(area, "bwa"):
            r = self.read(e["id"])
            for i, c in enumerate(r.get("cols") or []):
                got, there = figures.of_income(r, i), said.setdefault((c["from"], c["to"]), {})
                if any(there.get(k, v) != v for k, v in ((k, sum(x.values())) for k, x in got.items())):
                    continue
                got = {k: x for k, x in got.items() if k not in there}
                if got:
                    there.update({k: sum(x.values()) for k, x in got.items()})
                    know(e, open=e["sum"]["unsure"], loose=0, off=0)
                    steps.add(c["from"], c["to"], "bwa", e["id"], got)
        return steps, built, about

    # -- the backup ----------------------------------------------------------------------------------------------------------
    def export(self) -> dict:
        """For the backup, in the order they were loaded: the list, every table, then the files themselves, as many as fit (MAX_BACKUP; the
        newest go first; lists out of the data warehouse after the user's own, without their file: Kontor wrote it, and fetches them again) -- left_out: how many came without the file itself (what it says is there all the same), or not at all (damaged)."""
        with LOCK:
            out: List[dict] = []
            room, left = MAX_BACKUP, 0
            entries = sorted(self.entries()[::-1], key=lambda e: e["at"], reverse=True)
            order = {e["id"]: i for i, e in enumerate(entries)}
            entries.sort(key=lambda e: bool(e.get("src")))
            for e in entries:
                try:
                    table = self.store.read_bytes(_part(e["id"], "json"))
                except StoreDamaged:
                    table = None
                packed = _squeezed(table) if table is not None else ""
                if not packed or len(packed) > room:
                    left += 1
                    continue
                room -= len(packed)
                out.append({"entry": {k: v for k, v in e.items() if k not in ("v", "sum")}, "table": packed})
            for item in out:
                if item["entry"].get("src"):
                    continue
                try:
                    data = self.store.read_bytes(_part(item["entry"]["id"], "src")) if item["entry"]["size"] <= room * 20 else None
                except StoreDamaged:
                    data = None
                packed = _squeezed(data) if data is not None else ""
                if packed and len(packed) <= room:
                    room -= len(packed)
                    item["file"] = packed
                else:
                    left += 1
            out.sort(key=lambda x: order[x["entry"]["id"]], reverse=True)
            return {"files": out, "areas": self.areas(), **({"left_out": left} if left else {})}

    def take(self, given: dict, put: Callable[[str, Callable[[], Any]], None]) -> int:
        """The files of a backup (each checked before: backup_form), added to those here -- one that is here already (the same file of the
        same company) stays as it is. put(name, save): writes a file so that it can be put back. How many were added."""
        with LOCK:
            doc = self.store.load(INDEX, {}) or {}
            here = [x for x in doc.get("files") or [] if isinstance(x, dict)]
            ids, had = {x.get("id") for x in here}, {(x.get("area"), x.get("sha")) for x in here}
            added = []
            for p in given["files"]:
                e = {k: p["entry"][k] for k in ("id", "area", "name", "size", "sha", "at")}          # (only what Kontor writes there; what it says is read anew)
                e["said"] = {k: v for k, v in p["entry"]["said"].items() if k in ("kind", "from", "to", "fixes")}
                if p["entry"].get("src"):
                    e["src"], e["of"] = p["entry"]["src"], p["entry"].get("of", "")         # (without its mark: the next fetch reads that month anew)
                if (e["area"], e["sha"]) in had or len(here) + len(added) >= MAX_FILES:
                    continue
                if e["id"] in ids:
                    e["id"] = secrets.token_hex(8)
                ids.add(e["id"]); had.add((e["area"], e["sha"]))
                table, data = _loose(p["table"]), _loose(p.get("file"))
                e["size"] = len(data) if data is not None else e["size"]
                put(_part(e["id"], "json"), lambda e=e, table=table: self.store.write_bytes(_part(e["id"], "json"), table))
                if data is not None:
                    put(_part(e["id"], "src"), lambda e=e, data=data: self.store.write_bytes(_part(e["id"], "src"), data))
                added.append(e)
            was = self.areas()
            areas = {**(given.get("areas") or {}), **was}          # (what is set here stays)
            for x in here:
                if ((areas.get(x.get("area")) or {}).get("begins") or 0) != ((was.get(x.get("area")) or {}).get("begins") or 0):
                    x["v"] = 0                           # (its business year is known now: read anew -- _read_again)
            if added or areas != was:
                put(INDEX, lambda: self.store.save(INDEX, {**doc, "files": here + added, "areas": areas}))
            return len(added)


WORTH = ("bonds", "loans_bank", "loans_other", "payables_group", "payables_partners", "cash", "securities", "financial", "provisions")          # what a company's value looks at of its balance sheet


def _collective(st: dict, i: int) -> Optional[int]:
    """What the collective account of the customers (0) or suppliers (1) says; None: the list has none."""
    there = statement.collective(st["chart"], st["digits"], st["accounts"], i)
    return sum(there) if there else None


def for_values(store: Store) -> Callable[[str], dict]:
    """What valuation.py asks the books (Ledger.books): area -> Books.worth with "mark" (another one: something changed), worked out once per state
    of the files. No file read before somebody asks."""
    books, had = Books(store, lambda _data: {}), {}

    def ask(area: str) -> dict:
        mark = books._state(area)
        if (had.get(area) or {}).get("mark") != mark:
            had[area] = dict(books.worth(area), mark=mark)
        return had[area]
    return ask


_BROKEN = {"kind": "", "from": "", "to": "", "by": "", "assumed": False, "empty": True, "unsure": 0, "broken": True}          # what the list says of a file that does not read any more


def _idle(e: dict) -> bool:
    """Whether nothing of a trial balance counts yet: a question is open, it is in thousands, or of customers and suppliers alone."""
    return any(e["sum"].get(k) for k in ("ask", "money", "people"))


def _refused(e: table_text.Unreadable) -> Refused:
    why = str(e)
    return Refused(tr("s_excel_zu_gross" if re.search(r"more than|too large|too long|too many", why) else "s_bu_passwort" if "password" in why else "s_bu_unlesbar"))


def _mark(e: dict) -> str:
    """What a file was read with: its name and what the user said about it -- so that what it says never belongs to another state."""
    return hashlib.sha256(json.dumps([e["name"], e["at"][:7], e["said"]], sort_keys=True).encode("utf-8")).hexdigest()[:16]


def _said(kind: Any, lo: Any, hi: Any) -> dict:
    kind, lo, hi = str(kind or ""), str(lo or ""), str(hi or "")
    if kind not in ("",) + files.KINDS or any(v and not files.is_month(v) for v in (lo, hi)) or (lo and not hi) or (lo and hi and not 0 <= files.month_no(hi) - files.month_no(lo) <= 23):
        raise Refused(tr("s_bu_angabe"))
    return {k: v for k, v in (("kind", kind), ("from", lo), ("to", hi)) if v}


def _squeezed(data: bytes) -> str:
    return base64.b64encode(zlib.compress(data, 6)).decode("ascii")


def _loose(text: Optional[str], limit: int = 64 << 20) -> Optional[bytes]:
    """Back from _squeezed, never more than limit bytes (a small text can stand for gigabytes). ValueError: not made by Kontor."""
    if text is None:
        return None
    try:
        d = zlib.decompressobj()
        out = d.decompress(base64.b64decode(text, validate=True), limit)
        if d.unconsumed_tail or not d.eof:
            raise ValueError("too large or cut")
        return out
    except (zlib.error, binascii.Error, TypeError) as e:
        raise ValueError("not readable") from e


def backup_form(v: Any) -> bool:
    """The part of a backup as export() writes it: every entry in its form, every table one that reads, every file the one its entry names."""
    if not isinstance(v, dict) or not isinstance(v.get("files"), list) or len(v["files"]) > MAX_FILES \
            or not isinstance(v.get("areas", {}), dict) or not all(area_form(k, a) for k, a in v.get("areas", {}).items()):
        return False
    ids = set()
    room = 256 << 20                                     # all of them unpacked: bounded
    for p in v["files"]:
        if not isinstance(p, dict) or not entry_form(p.get("entry")) or not isinstance(p.get("table"), str) or not isinstance(p.get("file", ""), str) or p["entry"]["id"] in ids:
            return False
        ids.add(p["entry"]["id"])
        try:
            table = _loose(p["table"])
            files.unpack(json.loads(table.decode("utf-8")))
            data = _loose(p.get("file"), MAX_FILE + 1) if "file" in p else None
        except (ValueError, RecursionError):
            return False
        room -= len(table) + len(data or b"")
        if room < 0 or (data is not None and hashlib.sha256(data).hexdigest() != p["entry"]["sha"]):
            return False
    return True
