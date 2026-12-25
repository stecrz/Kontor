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
from typing import Any, Callable, Dict, List, Optional

import accounting_files as files
import pdf_tables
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
        and isinstance(e.get("at"), str) and re.fullmatch(r"\d{4}-\d\d-\d\d \d\d:\d\d(?::\d\d)?", e["at"]) is not None and isinstance(said, dict) and _said_ok(said)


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


def summary(r: dict) -> dict:
    """What the list shows of a file, from what it says."""
    ask = "sheet" if r.get("which_sheet") else "columns" if r.get("which_columns") else "side" if r.get("which_side") else ""
    open_ = [u for u in r.get("unsure") or [] if not u.get("fixed") and u["why"] != ask]          # (one question about them all)
    out = {"kind": r["kind"], "from": r["from"], "to": r["to"], "by": r["by"], "assumed": r["assumed"], "empty": bool(r.get("empty")) or not r["kind"],
           "unsure": len(open_) + r.get("more_unsure", 0), "scan": bool(r.get("scan")), "title": str(r.get("title") or "")[:200], "ask": ask, **({"money": r["money"]} if r.get("money") else {})}
    if r["kind"] == "susa":
        c = r["checks"] if not r.get("empty") else {}
        out.update(lines=len(r["lines"]) + len(r["personal"]), chart=r["chart"], diff=c.get("diff", 0), sums=c.get("sums", 0), sums_wrong=len(c.get("sums_wrong") or []),
                   people=bool(r.get("people_only")))
    elif r["kind"] == "bwa":
        out.update(lines=len(r["rows"]), cols=len(r["cols"]), cols_ok=sum(1 for c in r["cols"] if c["ok"]), cols_wrong=sum(1 for c in r["cols"] if c["wrong"]))
    elif r["kind"] == "proof":
        out.update(lines=len(r["lines"]), sums=r["checks"]["sums"], sums_wrong=r["checks"]["sums"] - r["checks"]["sums_equal"])
    return out


def replaced(entries: List[dict]) -> Dict[str, str]:
    """{file: the newer one that counts in its place}: of two trial balances (or income statements) of one company up to the same
    month the one loaded last counts -- a corrected one replaces the first (of one second: the later in the list). Statements of values stand
    side by side; a list of customers or suppliers alone, or one of which nothing counts yet (nothing in it, a question about the whole list
    open, amounts in thousands), replaces none."""
    out: Dict[str, str] = {}
    last: Dict[tuple, dict] = {}
    for e in sorted(entries, key=lambda e: e.get("at") or ""):
        s = e.get("sum") or {}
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
               side=(e["said"].get("fixes") or {}).get("side"))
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
    elif r.get("kind") == "proof":
        out["cols"] = r["cols"]
        out["lines"] = [{"no": x["no"], "name": x["name"], "pos": x["pos"], "v": [_eur(v) for v in x["v"]]} for x in r["lines"]][:MAX_FIXES]
        out["checks"] = {k: r["checks"][k] for k in ("sums", "sums_equal")}
    return out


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
        gone = replaced(entries)
        out = [{**{k: e[k] for k in ("id", "area", "name", "size", "at")}, "said": {k: v for k, v in e["said"].items() if k != "fixes"}, "fixes": len(e["said"].get("fixes") or {}),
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
            r = files.read(book, e["name"], said.get("kind") or "", said.get("fixes"), e["at"][:7])
        except table_text.Unreadable as ex:
            raise _refused(ex)
        for k in ("from", "to"):
            if said.get(k):
                r[k] = said[k]
        if said.get("to"):
            r["by"], r["assumed"] = "you", False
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
                    e["v"], e["sum"] = files.V, {"kind": "", "from": "", "to": "", "by": "", "assumed": False, "empty": True, "unsure": 0, "broken": True}
        self.store.save(INDEX, doc)

    def read(self, fid: str) -> dict:
        """What a file says (accounting_files.read, shared: not to be changed); {} when it does not read any more."""
        with LOCK:
            self._read_again()
            e = self.of(fid)
            try:
                r = self.store.load_shared(_part(fid, "read.json"), None)
            except StoreDamaged:
                r = None
            if not isinstance(r, dict) or r.get("v") != files.V or r.get("of") != _mark(e):             # (gone, damaged, or not what the list says of it: read anew)
                e = dict(e)
                try:
                    r = self._say(e, files.unpack(self.store.load(_part(fid, "json"))))
                except (ValueError, StoreDamaged):
                    return {}
                self.store.update(INDEX, lambda doc: [x.update(v=e["v"], sum=e["sum"]) for x in doc.get("files") or [] if isinstance(x, dict) and x.get("id") == fid and _mark(x) == _mark(e)], {})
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
            self.of(fid)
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

    # -- the backup ----------------------------------------------------------------------------------------------------------
    def export(self) -> dict:
        """For the backup, in the order they were loaded: the list, every table, then the files themselves, as many as fit (MAX_BACKUP; the
        newest go first) -- left_out: how many came without the file itself (what it says is there all the same), or not at all (damaged)."""
        with LOCK:
            out: List[dict] = []
            room, left = MAX_BACKUP, 0
            entries = sorted(self.entries()[::-1], key=lambda e: e["at"], reverse=True)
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
            return {"files": out[::-1], **({"left_out": left} if left else {})}

    def take(self, parts: List[dict], put: Callable[[str, Callable[[], Any]], None]) -> int:
        """The files of a backup (each checked before: backup_form), added to those here -- one that is here already (the same file of the
        same company) stays as it is. put(name, save): writes a file so that it can be put back. How many were added."""
        with LOCK:
            doc = self.store.load(INDEX, {}) or {}
            here = [x for x in doc.get("files") or [] if isinstance(x, dict)]
            ids, had = {x.get("id") for x in here}, {(x.get("area"), x.get("sha")) for x in here}
            added = []
            for p in parts:
                e = {k: p["entry"][k] for k in ("id", "area", "name", "size", "sha", "at")}          # (only what Kontor writes there; what it says is read anew)
                e["said"] = {k: v for k, v in p["entry"]["said"].items() if k in ("kind", "from", "to", "fixes")}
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
            if added:
                put(INDEX, lambda: self.store.save(INDEX, {**doc, "files": here + added}))
            return len(added)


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
    if hi and not lo:
        lo = hi[:5] + "01"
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
    if not isinstance(v, dict) or not isinstance(v.get("files"), list) or len(v["files"]) > MAX_FILES:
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
