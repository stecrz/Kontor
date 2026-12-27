"""Receipts: files (invoices, contracts) that belong to transactions -- on this Mac, in a folder of the user's choice.

They are plain files in the receipts folder (by default ~/Documents/Kontor-Belege), in sub-folders after a pattern (by
default "{year}"), named "YYYY-MM-DD_amount_name_id.ext". The index (which file belongs to which transaction) lies
encrypted in the data folder (receipts.json). Should the index be lost, the files stay -- the id in a file's name tells
which entry it was.

For the tax each receipt has a kind -- an invoice (it proves a payment) or a document (a contract, information) -- and may have
the day the invoice was written: both yours to set (update), both proposed from the receipt's text (read_hints: read once in the
background by the receipt reader on this Mac, only the proposal kept, in receipt-hints.json -- never the text). Without your
choice the proposal's kind counts (a receipt of a transaction without one: an invoice); an invoice date is only ever yours --
left empty, it stays empty, and the tax page says where one is missing.

An electronic invoice (an .xml, or the XML inside a ZUGFeRD or Factur-X PDF) is read exactly instead (einvoice_read): what it
says of itself -- who, which number, when, the amounts, the tax per rate -- is kept beside the proposal ("einvoice"), with what
does not add up in it and what a PDF's visible text says otherwise. The file itself is never changed: the XML is the original.
"""
from __future__ import annotations

import csv
import functools
import io
import os
import sys
import re
import secrets
import threading
import zipfile
from datetime import date, datetime, timedelta
from typing import Callable, Dict, Iterable, List, Optional, Tuple

import einvoice_read
from storage import Store
from i18n import tr

DEFAULT_FOLDER = "~/Documents/Kontor-Belege"
PLACEHOLDERS = ("year", "month", "entity", "account")         # what a sub-folder pattern may hold in braces


def pattern_problem(pattern: str) -> Optional[str]:
    """Why a sub-folder pattern cannot be saved (None: fine): braces only around the placeholders, always inside the folder."""
    rest = re.sub(r"\{(%s)\}" % "|".join(PLACEHOLDERS), "", pattern or "")
    if "{" in rest or "}" in rest:
        return tr("s_muster_nur_platzhalter") % ", ".join("{%s}" % x for x in PLACEHOLDERS)
    parts = re.split(r"[\\/]+", pattern or "")
    if (pattern or "").startswith(("/", "\\", "~")) or ".." in parts:
        return tr("s_muster_im_belegordner")
    return None
ALLOWED_EXT = {".pdf", ".png", ".jpg", ".jpeg", ".heic", ".gif", ".txt", ".csv", ".xlsx", ".docx", ".eml", ".msg", ".zip", ".xml"}
MAX_FILE = 60 * 1024 * 1024


FOLD_CASE = sys.platform == "darwin"      # macOS: names differing only in case are the same file
ID_BYTES = 8                              # a receipt's id: 16 hex signs, checked against the ones there


def _canon(path: str) -> str:
    """A path as the file system sees it, for comparing places: links followed; on macOS case folded and the data volume's
    second name (/System/Volumes/Data/...) taken off."""
    full = os.path.realpath(path)
    if FOLD_CASE:
        if full.startswith("/System/Volumes/Data/"):
            full = full[len("/System/Volumes/Data"):]
        full = full.lower()
    return full


def file_status(full: str) -> str:
    """ok | icloud (a placeholder: not loaded onto this Mac) | lacking"""
    if os.path.isfile(full):
        return "ok"
    d, n = os.path.split(full)
    if os.path.isfile(os.path.join(d, "." + n + ".icloud")):
        return "icloud"
    return "lacking"


def _safe(s: str, n: int = 40) -> str:
    """A text as a piece of a file's or folder's name. With nothing left of it: "Beleg" -- in every language, like the
    folders in subfolder: receipts are filed under the same names whatever language is set (only an export's own names
    follow it, export_zip)."""
    s = re.sub(r"[^\w\-. äöüÄÖÜß]", "", str(s or "")).strip().replace(" ", "-")
    return s[:n] or "Beleg"


def own_ids(entries: List[dict]) -> List[dict]:
    """The entries of an index, each with an id of its own: one whose id an entry before it carries gets a new one. Kontor
    gives no id twice -- an index from outside can hold one (a backup read back, changed by hand), and with one id
    twice neither entry could be changed or removed (_one)."""
    taken = {e.get("id") for e in entries}
    seen: set = set()
    out = []
    for e in entries:
        if e.get("id") in seen:
            new = secrets.token_hex(ID_BYTES)
            while new in taken:
                new = secrets.token_hex(ID_BYTES)
            taken.add(new)
            e = dict(e, id=new)
        seen.add(e.get("id"))
        out.append(e)
    return out


KINDS = ("invoice", "document")          # a receipt's kind: it proves a payment -- or goes with one (a contract, information)
READABLE = {".pdf", ".png", ".jpg", ".jpeg", ".heic", ".gif", ".xml"}      # what is read: a PDF, a picture (receipt_text), an electronic invoice
EINVOICE = {".pdf", ".xml"}              # ... and what can hold an electronic invoice (einvoice_read; .xml needs no receipt reader)
HINTS = "receipt-hints.json"             # what their text proposes, by the entry's id (with its path: another file, read anew)
_READING = threading.Lock()              # one reading at a time; only it writes HINTS
READS_HERE = sys.platform == "darwin"    # the receipt reader is macOS's (elsewhere nothing is read: no proposals, nothing waits)
TRIES = 3                                # a file the reader failed on (too long while the Mac was busy, its error): again on another day


def reads_here() -> bool:
    return READS_HERE


def invoice_day(v) -> str:
    """An invoice date as given ("YYYY-MM-DD"; "" or None: none) -- a real day from 1990 to a year from today, else ValueError."""
    if v in (None, ""):
        return ""
    try:
        d = date.fromisoformat(str(v)) if re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", str(v)) else None
    except ValueError:
        d = None
    if d is None or not date(1990, 1, 1) <= d <= date.today() + timedelta(days=366):
        raise ValueError(tr("s_beleg_rechnungsdatum_ungueltig"))
    return d.isoformat()


def _a_day(v) -> bool:
    """A real day as text ("YYYY-MM-DD")."""
    try:
        return isinstance(v, str) and bool(re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", v)) and bool(date.fromisoformat(v))
    except ValueError:
        return False


def kind_of(e: dict, hint: Optional[dict] = None) -> str:
    """The kind that counts: yours, else the one its text proposes, else -- linked to a transaction -- an invoice."""
    if e.get("kind") in KINDS:
        return e["kind"]
    if (hint or {}).get("kind") in KINDS:
        return hint["kind"]
    return "invoice" if e.get("tx_id") is not None else "document"


def invoice_date_of(e: dict, hint: Optional[dict] = None) -> str:
    """The invoice date that counts: yours, else the one its electronic invoice states of itself -- one whose sums are right
    (einvoice_read.usable), never the proposal from a text. "" -- none: still to be entered."""
    f = (hint or {}).get("einvoice")
    return str(e.get("invoice_date") or "") or (str(f["date"]) if einvoice_read.usable(f) else "")


def _plain(v) -> str:
    """A text for a cell of the CSV list: one that a spreadsheet would read as a formula (a name from the bank or a note
    starting with = + - @) gets an apostrophe in front, so it stays text."""
    v = "" if v is None else str(v)
    return "'" + v if v[:1] in ("=", "+", "-", "@", "\t", "\r", "\n") else v


_PACKAGE = threading.Lock()                            # one package written at a time (two at once would share its unfinished file)


INDEX = _INDEX = threading.RLock()               # held while the index is changed: read, changed and saved in one go
_HOLDS = threading.local()


def _in_one_go(change):
    """A change of the index: made on the index as it is saved now, with no other one in between -- what this Belege read before may be
    old by then (another device, or the rule that links by itself: receipt_rules), and saving that would undo the other's change."""
    @functools.wraps(change)
    def go(self, *a, **k):
        with _INDEX:
            deep = getattr(_HOLDS, "n", 0)
            if not deep:
                self.index = self.store.load("receipts.json", {"entry_list": []}) or {"entry_list": []}
            _HOLDS.n = deep + 1
            try:
                return change(self, *a, **k)
            finally:
                _HOLDS.n = deep
    return go


class Belege:
    def __init__(self, store: Store, config: dict):
        self.store = store
        cfg = config.get("receipts", {}) or {}
        self.folder = os.path.expanduser(cfg.get("folder") or DEFAULT_FOLDER)
        self.pattern = cfg.get("subfolder") or "{year}"
        self.index = store.load("receipts.json", {"entry_list": []}) or {"entry_list": []}

    # -- the folder --------------------------------------------------------
    def ensure_folder(self) -> Optional[str]:
        try:
            os.makedirs(self.folder, exist_ok=True)
            return None
        except OSError as e:
            return tr("s_belegordner_nicht_anlegbar_s_s") % (self.folder, e)

    def subfolder(self, tx: Optional[dict]) -> str:
        d = (tx or {}).get("date") or date.today().isoformat()
        vals = {"year": d[:4], "month": d[5:7], "entity": _safe((tx or {}).get("entity_name") or "Allgemein", 30),
                "account": _safe((tx or {}).get("account_name") or "Konto", 30)}          # (these names in every language: see _safe)
        try:
            sub = os.path.normpath(self.pattern.format(**vals))
        except (KeyError, IndexError, ValueError, AttributeError):
            return vals["year"]
        # always inside the receipts folder: no absolute path, no way up
        if os.path.isabs(sub) or sub == ".." or sub.startswith(".." + os.sep) or "{" in sub or "<" in sub:
            return vals["year"]
        return sub

    # -- the index ---------------------------------------------------------
    def _save(self) -> None:
        self.store.save("receipts.json", self.index)

    def entries(self) -> List[dict]:
        return self.index.setdefault("entry_list", [])

    def _new_id(self, taken=None) -> str:
        """An id no entry has, and that `taken` does not refuse (a file of that name is there)."""
        have = {e.get("id") for e in self.entries()}
        while True:
            new = secrets.token_hex(ID_BYTES)
            if new not in have and not (taken and taken(new)):
                return new

    def _one(self, entry_id: str, like: Optional[dict] = None) -> Optional[dict]:
        """The one entry meant: by its id -- and, given `like`, only if these fields are as there. None: no such entry.
        Several (Kontor gives no id twice, a backup read back gets its own: only an index changed by hand could hold one):
        refused, so that the wrong one is never changed or deleted -- and each of them gets an id of its own (own_ids), so that
        the page, loaded anew, tells them apart: never a receipt that can neither be changed nor removed."""
        hits = [e for e in self.entries() if e.get("id") == entry_id and all(e.get(k) == v for k, v in (like or {}).items())]
        if len(hits) > 1:
            self.index["entry_list"] = own_ids(self.entries())
            self._save()
            raise ValueError(tr("s_beleg_nicht_eindeutig"))
        return hits[0] if hits and entry_id else None

    def counts(self) -> Dict[int, int]:
        out: Dict[int, int] = {}
        for e in self.entries():
            if e.get("tx_id") is not None:
                out[e["tx_id"]] = out.get(e["tx_id"], 0) + 1
        return out

    # -- adding ------------------------------------------------------------
    @_in_one_go
    def add_bytes(self, tx: Optional[dict], filename: str, data: bytes, note: str = "") -> dict:
        err = self.ensure_folder()
        if err:
            raise OSError(err)
        ext = os.path.splitext(filename)[1].lower()
        if ext not in ALLOWED_EXT:
            raise ValueError(tr("s_dateityp_s_nicht_erlaubt_s") % (ext or tr("s_ohne_endung"), ", ".join(sorted(ALLOWED_EXT))))
        if len(data) > MAX_FILE:
            raise ValueError(tr("s_datei_zu_gross_max_d") % (MAX_FILE // (1024 * 1024)))
        if not data:
            raise ValueError(tr("s_leere_datei"))
        had, same = self.same_file(data, ext, tx)
        if had is not None:                                               # linked to this transaction already: nothing new
            return dict(had, same="had")
        if same is not None:               # a receipt of Kontor's with these bytes (one invoice for several transactions): linked, not stored twice
            e = self._link(tx, self._rel(same), len(data), note, filename, os.path.splitext(filename)[0], made=self._maker(same))
            return dict(e, same="linked")
        sub = self.subfolder(tx)
        target_dir = os.path.join(self.folder, sub)
        os.makedirs(target_dir, exist_ok=True)
        if tx:
            stem = "%s_%s_%s_" % (tx.get("date", "0000-00-00"), ("%.2f" % abs(float(tx.get("amount") or 0))).replace(".", ","),
                                  _safe(tx.get("name") or os.path.splitext(filename)[0]))
        else:
            stem = "%s_%s_" % (date.today().isoformat(), _safe(os.path.splitext(filename)[0]))
        # an id of its own: no entry has it, and no file of that name is there (a file is never written over)
        ident = self._new_id(lambda k: os.path.lexists(os.path.join(target_dir, stem + k + ext)))
        name = stem + ident + ext
        with open(os.path.join(target_dir, name), "xb") as f:
            f.write(data)
        os.chmod(os.path.join(target_dir, name), 0o600)
        entry = {"id": ident, "tx_id": (tx or {}).get("id"), "account": (tx or {}).get("account"), "entity": (tx or {}).get("entity"),
                 "date": (tx or {}).get("date") or date.today().isoformat(), "amount": (tx or {}).get("amount"),
                 "name": (tx or {}).get("name") or os.path.splitext(filename)[0], "path": os.path.join(sub, name).replace("\\", "/"),
                 "size_bytes": len(data), "added": datetime.now().strftime("%Y-%m-%d %H:%M"), "note": note, "original": filename}
        self.entries().append(entry)
        self._save()
        return entry

    def inside(self, full: str) -> bool:
        """Is the file really in the receipts folder -- also after following links? The folder itself may be a link (e.g. into
        iCloud Drive); a link in it to a file elsewhere does not count (a file elsewhere: "link" at the Mac, external_ok)."""
        root = os.path.realpath(self.folder)
        return os.path.realpath(full).startswith(root + os.sep)

    def allowed(self, e: dict) -> bool:
        """May Kontor hand out the file of this entry (view, export)? Linked from outside: only what external_ok allows. In the
        folder: really in it -- or, where a subfolder is a link elsewhere (e.g. into iCloud Drive), what external_ok allows
        there. A file that is itself a link to somewhere else never counts."""
        full = self.full_path(e)
        if e.get("external"):
            return self.external_ok(full)
        return full.startswith(os.path.normpath(self.folder) + os.sep) and (
            self.inside(full) or (not os.path.islink(full) and self.external_ok(full)))

    def deletable(self, e: dict) -> bool:
        """May "delete with file" remove the file? Never a linked one from outside. In the folder: a file really in it -- or one
        Kontor put there itself through a subfolder that is a link elsewhere (its name ends with the entry's id -- or, linked to
        a receipt Kontor stored for another entry, with that one's: `made`)."""
        if e.get("external") or not self.allowed(e):
            return False
        full = self.full_path(e)
        stem = os.path.splitext(os.path.basename(full))[0]
        return self.inside(full) or any(k and stem.endswith("_" + str(k)) for k in (e.get("id"), e.get("made")))

    def servable(self, e: dict) -> Optional[str]:
        """Path of the entry's file if it exists and may be handed out, else None."""
        full = self.full_path(e)
        return full if self.allowed(e) and os.path.isfile(full) else None

    def _existing(self, rel_path: str) -> str:
        """The full path of a file the user put into the receipts folder himself -- refused unless it really lies in it."""
        full = os.path.normpath(os.path.join(self.folder, rel_path))
        if not full.startswith(os.path.normpath(self.folder) + os.sep) or not self.inside(full) or not os.path.isfile(full):
            raise ValueError(tr("s_datei_liegt_nicht_im_belegordner"))
        return full

    @_in_one_go
    def link_existing(self, tx: Optional[dict], rel_path: str, note: str = "") -> dict:
        full = self._existing(rel_path)
        return self._link(tx, self._rel(full), os.path.getsize(full), note, os.path.basename(rel_path), os.path.basename(rel_path))

    @_in_one_go
    def link_certain(self, tx: dict, rel_path: str, sha: str, sign: str = "") -> Optional[dict]:
        """A file of the receipts folder linked by the rule for electronic invoices (receipt_rules) -- only if it still is the file the
        rule read (sha), is linked to nothing, the transaction has no receipt and the rule is still on (looked at under the index's lock: the data may be reset or a backup
        restored meanwhile): else None, nothing changed. "auto": by that rule; "auto_of": the file and the invoice (_let_alone)."""
        import receipt_rules
        if not receipt_rules.load(self.store)["on"]:
            return None
        try:
            full = self._existing(rel_path)
        except ValueError:
            return None
        if any(e.get("tx_id") == tx["id"] or self.full_path(e) == full for e in self.entries()) or receipt_rules.sha_of(full) != sha:
            return None
        e = self._link(tx, self._rel(full), os.path.getsize(full), "", os.path.basename(full), os.path.basename(full), save=False)
        e.update(auto=True, auto_of=[x for x in (sha, sign) if x])
        self._save()
        return e

    def _let_alone(self, e: dict) -> None:
        """The link of this file is taken away or changed by you: the rule for electronic invoices never makes one for it again -- nor for the
        same invoice in another file (its PDF beside the .xml), nor when the file is not here right now."""
        import receipt_rules
        full, of = self.full_path(e), e.get("auto_of")
        hint = self.hints().get(e.get("id"))
        receipt_rules.let_alone(self.store, *[str(x)[:80] for x in (of if isinstance(of, list) else [])[:2]],
                                receipt_rules.invoice_sign(hint.get("einvoice") if isinstance(hint, dict) else None))
        if not of and os.path.splitext(full)[1].lower() in EINVOICE and self.inside(full) and os.path.isfile(full):
            receipt_rules.let_alone(self.store, receipt_rules.sha_of(full))

    def _rel(self, full: str) -> str:
        return os.path.relpath(full, os.path.normpath(self.folder)).replace("\\", "/")

    def _link(self, tx: Optional[dict], rel: str, size: int, note: str, original: str, name: str, made: str = "", save: bool = True) -> dict:
        """A new entry for a file in the receipts folder (`rel`, checked by the caller); the file itself is not touched.
        made: the id in the file's name, where Kontor stored it for another entry (see deletable). save: False -- the caller
        saves the index once, after all its entries."""
        entry = {"id": self._new_id(), "tx_id": (tx or {}).get("id"), "account": (tx or {}).get("account"), "entity": (tx or {}).get("entity"),
                 "date": (tx or {}).get("date") or date.today().isoformat(), "amount": (tx or {}).get("amount"),
                 "name": (tx or {}).get("name") or name, "path": rel,
                 "size_bytes": size, "added": datetime.now().strftime("%Y-%m-%d %H:%M"), "note": note, "original": original,
                 **({"made": made} if made else {})}
        self.entries().append(entry)
        if save:
            self._save()
        return entry

    def _maker(self, full: str) -> str:
        """The id of the entry Kontor stored this file for (its name ends with it), if an entry has or had it."""
        stem = os.path.splitext(os.path.basename(full))[0]
        for e in self.entries():
            if not e.get("external") and self.full_path(e) == full:
                for k in (e.get("made"), e.get("id")):
                    if k and stem.endswith("_" + str(k)):
                        return str(k)
        return ""

    def same_file(self, data: bytes, ext: str, tx: Optional[dict]) -> tuple:
        """(entry of this transaction with exactly these bytes, or None; full path of a receipt file with them, or None) -- so
        that a receipt uploaded once more (the same invoice for several transactions) is linked, not stored twice. Only files
        that are linked to an entry already, in the receipts folder (also in a subfolder that is a link, e.g. into iCloud Drive),
        of the same type: never a file outside the folder (linked only at the Mac), nor one the user put there himself and
        never gave Kontor (a "delete with file" of the new link would take it). Only a file of the same size is read."""
        found, seen = None, set()
        for e in self.entries():
            full = None if e.get("external") else self.servable(e)
            if full is None or os.path.splitext(full)[1].lower() != ext:
                continue
            if full not in seen:
                seen.add(full)
                try:
                    if os.path.getsize(full) == len(data):
                        with open(full, "rb") as f:
                            if f.read(len(data) + 1) == data:
                                found = full
                except OSError:
                    pass
            if found == full and e.get("tx_id") == (tx or {}).get("id"):
                return e, full
        return None, found

    def external_ok(self, full: str) -> bool:
        """A file outside the receipts folder that may be linked and handed out: a document type of receipts, not hidden, not
        in Kontor's data folder and not in ~/Library -- except the cloud folders there (iCloud Drive, Dropbox, OneDrive ...)."""
        full = _canon(full)
        if os.path.splitext(full)[1].lower() not in ALLOWED_EXT:
            return False
        if any(p.startswith(".") for p in full.split(os.sep) if p):
            return False
        data = _canon(self.store.data_dir)
        if full == data or full.startswith(data + os.sep):
            return False
        lib = _canon(os.path.expanduser("~/Library"))
        if full.startswith(lib + os.sep):
            return any(full.startswith(_canon(os.path.join(lib, c)) + os.sep) for c in ("Mobile Documents", "CloudStorage"))
        return True

    def _external(self, abs_path: str) -> tuple:
        """(full path, file_status) of a file outside the receipts folder that may be linked -- refused otherwise."""
        full = os.path.normpath(os.path.expanduser(abs_path))
        if not os.path.isabs(full):
            raise ValueError(tr("s_bitte_einen_vollstaendigen_pfad_angebe"))
        if not self.external_ok(full):
            raise ValueError(tr("s_beleg_extern_nicht_erlaubt"))
        st = file_status(full)
        if st == "lacking":
            raise ValueError(tr("s_datei_nicht_gefunden_s") % full)
        return full, st

    def _link_external(self, tx: Optional[dict], full: str, st: str, note: str, save: bool = True) -> dict:
        entry = {"id": self._new_id(), "tx_id": (tx or {}).get("id"), "account": (tx or {}).get("account"), "entity": (tx or {}).get("entity"),
                 "date": (tx or {}).get("date") or date.today().isoformat(), "amount": (tx or {}).get("amount"),
                 "name": (tx or {}).get("name") or os.path.basename(full), "path": full, "external": True,
                 "size_bytes": os.path.getsize(full) if st == "ok" else 0, "added": datetime.now().strftime("%Y-%m-%d %H:%M"),
                 "note": note, "original": os.path.basename(full)}
        self.entries().append(entry)
        if save:
            self._save()
        return entry

    @_in_one_go
    def link_external(self, tx: Optional[dict], abs_path: str, note: str = "") -> dict:
        """A link to a file outside the receipts folder (in iCloud Drive, say). The file stays where it is."""
        full, st = self._external(abs_path)
        return self._link_external(tx, full, st, note)

    # -- one file for several transactions ---------------------------------
    def _had(self, tx: Optional[dict], full: str) -> Optional[dict]:
        """The entry of this transaction that links exactly this file already (None: none) -- also one linked the other way (a
        file of the receipts folder chosen as a file on the Mac)."""
        return next((e for e in self.entries() if e.get("tx_id") == (tx or {}).get("id") and self.full_path(e) == full), None)

    @_in_one_go
    def add_bytes_to(self, txs: List[dict], filename: str, data: bytes, note: str = "") -> List[dict]:
        """One file for several transactions (one invoice for several payments): stored once -- or, with the bytes of a receipt
        Kontor stored already, that one -- and linked to each of them; one linked to it already gets nothing new ("had").
        The file is checked and read once, the index saved once."""
        if not txs:
            raise ValueError(tr("s_keine_umsaetze_angegeben"))
        first = self.add_bytes(txs[0], filename, data, note)
        full = self.full_path(first)
        rel, made, stem = self._rel(full), self._maker(full), os.path.splitext(filename)[0]
        out = [first]
        for tx in txs[1:]:
            had = self._had(tx, full)
            out.append(dict(had, same="had") if had else dict(self._link(tx, rel, len(data), note, filename, stem, made=made, save=False), same="linked"))
        self._save()
        return out

    @_in_one_go
    def link_many(self, txs: List[dict], path: str, external: bool, note: str = "") -> List[dict]:
        """A file linked to several transactions at once: one of the receipts folder (path relative to it) or, external, one
        elsewhere on the Mac (a full path) -- checked once, one entry each; one linked to it already gets nothing new."""
        if not txs:
            raise ValueError(tr("s_keine_umsaetze_angegeben"))
        if external:
            full, st = self._external(path)
        else:
            full = self._existing(path)
        rel, size, name = self._rel(full), os.path.getsize(full) if not external or st == "ok" else 0, os.path.basename(full)
        out = []
        for tx in txs:
            had = self._had(tx, full)
            if had:
                out.append(dict(had, same="had"))
            elif external:
                out.append(self._link_external(tx, full, st, note, save=False))
            else:
                out.append(self._link(tx, rel, size, note, name, name, save=False))
        self._save()
        return out

    def full_path(self, entry: dict) -> str:
        if entry.get("external"):
            return os.path.normpath(entry["path"])
        return os.path.normpath(os.path.join(self.folder, entry["path"]))

    @_in_one_go
    def remove(self, entry_id: str, delete_file: bool = False, like: Optional[dict] = None) -> bool:
        """Removes exactly the entry meant (_one; like: further fields it must have) -- with its file only if no other entry
        points to the same file."""
        e = self._one(entry_id, like)
        if e is None:
            return False
        self._let_alone(e)
        self.index["entry_list"] = [x for x in self.entries() if x is not e]
        shared = any(self.full_path(x) == self.full_path(e) for x in self.entries())    # (also linked the other way: a file of the folder chosen as one on the Mac)
        if delete_file and not shared and self.deletable(e):
            try:
                os.remove(self.full_path(e))
            except OSError:
                pass
        self._save()
        return True

    @staticmethod
    def _checked(fields: dict) -> dict:
        """The fields to set, checked: a kind ("invoice", "document"; "": back to Kontor's proposal), an invoice date ("": none),
        a name and a note (text), a day and an amount -- a wrong one raises ValueError: nothing goes into the index that an export
        or a backup could not read back (service._receipts_form)."""
        out = {k: v for k, v in fields.items() if k in ("note", "tx_id", "account", "entity", "date", "amount", "name")}
        text, day, amount = [out.get(k) for k in ("name", "note")], out.get("date"), out.get("amount")
        if not all(v is None or isinstance(v, str) for v in text) or not (day in (None, "") or _a_day(day)) \
                or not (amount is None or (isinstance(amount, (int, float)) and not isinstance(amount, bool) and abs(amount) < 1e13)):
            raise ValueError(tr("s_beleg_angabe_ungueltig"))      # (NaN and infinity: not below either)
        if "kind" in fields:
            if fields["kind"] not in ("", None) + KINDS:
                raise ValueError(tr("s_beleg_art_ungueltig"))
            out["kind"] = fields["kind"] or ""
        if "invoice_date" in fields:
            out["invoice_date"] = invoice_day(fields["invoice_date"])
        return out

    @staticmethod
    def _set(e: dict, fields: dict) -> None:
        for k, v in fields.items():
            if k in ("kind", "invoice_date") and not v:
                e.pop(k, None)                       # (none: Kontor's proposal counts, no date)
            else:
                e[k] = v

    @_in_one_go
    def update(self, entry_id: str, **fields) -> Optional[dict]:
        """Changes an entry's fields -- all checked first (_checked): a wrong one changes nothing."""
        e = self._one(entry_id)
        if e is None:
            return None
        fields = self._checked(fields)
        if "tx_id" in fields and fields["tx_id"] != e.get("tx_id"):
            if self._had({"id": fields["tx_id"]}, self.full_path(e)):
                raise ValueError(tr("s_beleg_schon_verknuepft"))          # (one file at most once at a transaction, as with every other way to link)
            self._let_alone(e)
            e.pop("auto", None); e.pop("auto_of", None)                      # (where it is now, you said)
        self._set(e, fields)
        self._save()
        return e

    @_in_one_go
    def update_many(self, changes: List[dict]) -> int:
        """The kind and invoice date of several receipts at once (each {"id", "kind"?, "invoice_date"?, "was"?}; "Vorschläge
        übernehmen"): all checked first -- one unknown or wrong, none changed. "was": the invoice date the user saw ("": none) --
        one entered meanwhile (on another device) is kept, that receipt left as it is. Returns how many were changed."""
        if not isinstance(changes, list) or len(changes) > 5000:
            raise ValueError(tr("s_beleg_nicht_im_index"))
        plan = []
        for c in changes:
            e = self._one(str((c or {}).get("id") or "")) if isinstance(c, dict) else None
            if e is None or not isinstance(c.get("was", ""), str):
                raise ValueError(tr("s_beleg_nicht_im_index"))
            fields = self._checked({k: v for k, v in c.items() if k in ("kind", "invoice_date")})
            if "was" not in c or (e.get("invoice_date") or "") == c["was"]:
                plan.append((e, fields))
        for e, fields in plan:
            self._set(e, fields)
        if plan:
            self._save()
        return len(plan)

    # -- what a receipt's text proposes (its kind, its invoice date) ----------------------------------------------------
    def _kept(self) -> Dict[str, dict]:
        """What the reading kept (HINTS), by entry id -- only where it was for the file the entry has now."""
        got = (self.store.load(HINTS, {}) or {}).get("by_id") or {}
        paths = {e.get("id"): e.get("path") for e in self.entries()}
        return {k: v for k, v in got.items() if isinstance(v, dict) and k in paths and v.get("path") == paths[k]}

    def hints(self) -> Dict[str, dict]:
        """{entry id: {"kind", "date"}} -- what the text of each receipt proposes, as read for the file it has now; of an
        electronic invoice also what it says of itself ("einvoice": einvoice_read.facts, or {"error": why it is not readable})."""
        return {k: dict({"kind": v.get("kind") or "", "date": v.get("date") or ""}, **({"einvoice": v["einvoice"]} if v.get("einvoice") else {}))
                for k, v in self._kept().items() if not v.get("failed")}

    @staticmethod
    def _mark(full: str) -> Optional[List[int]]:
        """What tells a file from another at the same place: its size and when it was written last (None: not there)."""
        try:
            st = os.stat(full)
        except OSError:
            return None
        return [st.st_size, st.st_mtime_ns]

    def _due(self, e: dict, v: Optional[dict], day: str, text: bool) -> bool:
        """Is this receipt still to be read (v: what is kept of it)?"""
        ext = os.path.splitext(str(e.get("path") or ""))[1].lower()
        if ext not in READABLE or not (text or ext == ".xml"):
            return False
        if v is None:
            return True
        if v.get("failed"):
            if ext == ".pdf" and READS_HERE and not v.get("asked"):        # (failed on before Kontor knew electronic invoices: asked for one once)
                return True
            return int(v.get("failed") or 0) < TRIES and str(v.get("at") or "") < day
        if ext in EINVOICE and "einvoice" not in v:              # read before Kontor knew electronic invoices -- or the PDF could not be asked
            tried = int(v.get("look") or 0)
            return (ext == ".xml" or READS_HERE) and (not tried or (tried < TRIES and str(v.get("at") or "") < day))
        if (v.get("einvoice") or {}).get("compared") == "no" and int(v.get("look") or 0) < TRIES and str(v.get("at") or "") < day and READS_HERE:
            return True                                          # (its page could not be read: compared on another day)
        now = self._mark(self.full_path(e)) if v.get("einvoice") and v.get("mark") else None
        return now is not None and now != v["mark"]              # (its amounts count: another file at its place is read anew)

    def unread(self, today: Optional[date] = None, text: bool = True) -> List[dict]:
        """The receipts whose text is still to be read: a PDF, a picture or an electronic invoice, not read yet -- or one the
        reader failed on, on fewer than TRIES days and not today. text: False -- only what needs no receipt reader (.xml)."""
        kept, day = self._kept(), (today or date.today()).isoformat()
        return [e for e in self.entries() if self._due(e, kept.get(e.get("id")), day, text)]

    def to_read(self, today: Optional[date] = None, text: bool = True) -> List[dict]:
        """Of those, the ones whose file is here now (servable: not one iCloud has not loaded, not one moved away) -- what a
        reading would read now ("Kontor liest noch ..." counts these alone)."""
        return [e for e in self.unread(today, text) if self.servable(e)]

    @staticmethod
    def reading_now() -> bool:
        return _READING.locked()

    @staticmethod
    def _read(ext: str, data: bytes, before: dict, reader: Callable[[bytes], str], invoices: Optional[Callable[[bytes], dict]]) -> dict:
        """What one file proposes: {"kind", "date", "einvoice" (None: it is none; not there: the PDF could not be asked for one)}. An
        .xml is read as an electronic invoice; a PDF is asked for the one inside it (invoices: receipt_text.invoices_of) and its
        text compared with it. before: what is kept of it already -- a PDF read before Kontor knew electronic invoices, with none
        in it, keeps its proposal: its text is not read again."""
        from receipt_text import MAX_PAGES, MAX_TEXT, TextFailed, TextUnavailable, invoice_hint
        E = einvoice_read
        if ext == ".xml":
            try:
                f = E.facts(E.parse(data))
            except E.Unreadable as x:
                return {"kind": "", "date": "", "einvoice": {"error": x.code}}
            return {"kind": "invoice", "date": f["date"] if E.usable(f) else "", "einvoice": f}
        f: Optional[dict] = None
        pages, asked = 0, True
        if ext == ".pdf" and invoices is not None:
            try:
                found = invoices(data)
                pages = found["pages"]
                if found["files"]:
                    f = E.facts(E.inside(found["files"]))
            except E.Unreadable as x:
                f = {"error": x.code}
            except (TextFailed, TextUnavailable):             # (its text may be readable all the same)
                asked = False
        if f is None and "kind" in before and "einvoice" not in before:
            got = {"kind": before["kind"], "date": before.get("date") or ""}
        else:
            try:
                text = reader(data)
            except TextFailed:
                if f is None:
                    raise
                text = ""                                     # (what its data say counts without its text)
            got = invoice_hint(text)
            if E.usable(f):
                cut = pages > MAX_PAGES or len(text) >= MAX_TEXT
                f["differs"] = E.compare(f, text, cut=cut)
                if cut or not E.comparable(text):             # (said beside it: nobody compared the whole page with the data)
                    f["compared"] = "part" if E.comparable(text) else "no"
                got = {"kind": "invoice", "date": f["date"]}
        return dict({"kind": got["kind"], "date": got["date"]}, **({"einvoice": f} if asked else {}))

    def read_hints(self, reader: Callable[[bytes], str], today: Optional[date] = None, invoices: Optional[Callable[[bytes], dict]] = None,
                   text: bool = True) -> int:
        """Reads each receipt to read (to_read; reader: its bytes -> its text, invoices: a PDF's bytes -> the electronic invoice
        inside it) and keeps what it proposes (_read) -- one after the other, each kept at once. One the reader cannot read (empty,
        too large): kept as proposing nothing. One it failed on (TextFailed: too long, its error): kept as failed, read again on
        another day, at most TRIES times. No reader here (TextUnavailable: not a Mac, no developer tools): only the electronic
        invoices in an .xml are read, the rest the next time. Only one reading at a time; returns how many were read."""
        from receipt_text import TextFailed, TextUnavailable
        if not _READING.acquire(blocking=False):
            return 0
        n, day = 0, (today or date.today()).isoformat()
        try:
            for e in sorted(self.to_read(today, text), key=lambda x: not str(x.get("path") or "").lower().endswith(".xml")):       # (they need no reader)
                full = self.servable(e)
                if not full:
                    continue
                before = self._kept().get(e["id"]) or {}
                mark = self._mark(full)
                try:
                    with open(full, "rb") as f:
                        data = f.read(MAX_FILE + 1)
                    got = {"kind": "", "date": "", "einvoice": None}
                    if 0 < len(data) <= MAX_FILE:
                        got = self._read(os.path.splitext(full)[1].lower(), data, before, reader, invoices)
                except TextFailed:
                    got = {"failed": int(before.get("failed") or 0) + 1, "at": day, "asked": True}
                except TextUnavailable:
                    break
                except (OSError, ValueError):
                    continue
                if got.get("einvoice"):
                    got["mark"] = mark
                    if got["einvoice"].get("compared") == "no":
                        got.update(look=(int(before.get("look") or 0) if mark == before.get("mark") else 0) + 1, at=day)
                elif "kind" in got and "einvoice" not in got:
                    got.update(look=int(before.get("look") or 0) + 1, at=day)
                kept = self.store.load(HINTS, {}) or {}
                live = {x.get("id") for x in (self.store.load("receipts.json", {}) or {}).get("entry_list") or []}
                by_id = {k: v for k, v in (kept.get("by_id") or {}).items() if k in live}         # (a receipt removed meanwhile: its proposal goes)
                if e["id"] in live:
                    by_id[e["id"]] = dict(got, path=e.get("path"))
                self.store.save(HINTS, {"by_id": by_id})
                n += 1
        finally:
            _READING.release()
        return n

    # -- what is in the folder ---------------------------------------------
    def listing(self) -> List[dict]:
        out = []
        linked = {e["path"] for e in self.entries()}
        if not os.path.isdir(self.folder):
            return out
        for root, dirs, files in os.walk(self.folder):
            dirs[:] = [d for d in dirs if not d.startswith(".") and d != "Export"]
            for fn in files:
                if fn.startswith("."):
                    continue
                rel = os.path.relpath(os.path.join(root, fn), self.folder).replace("\\", "/")
                if not self.inside(os.path.join(root, fn)):    # a link to a file elsewhere: not offered
                    continue
                try:
                    size = os.path.getsize(os.path.join(root, fn))
                except OSError:                          # (a link to nothing, or gone this moment)
                    continue
                out.append({"path": rel, "size_bytes": size, "linked": rel in linked})
        out.sort(key=lambda x: x["path"])
        return out

    def check(self) -> List[str]:
        """The entries whose file is lacking or may not be handed out (iCloud's placeholders count as there)."""
        return [e["path"] for e in self.entries() if file_status(self.full_path(e)) == "lacking" or not self.allowed(e)]

    # -- export ------------------------------------------------------------
    def export_zip(self, year: Optional[str], entity: Optional[str], names: Dict[str, str], tx_ids: Optional[List[int]] = None) -> str:
        """The receipts of a year and an area (None: all of them) -- or those of the transactions chosen (tx_ids) -- as one archive
        in the folder "Export": the files and a list of them (CSV). The archive and its list are named in the language set; every
        file is in it once, under a name of its own -- the one its line of the list names."""
        if year and not re.fullmatch(r"[0-9]{4}", year):                  # a year, nothing else in the archive's name
            raise ValueError(tr("s_jahr_ungueltig"))
        err = self.ensure_folder()
        if err:
            raise OSError(err)
        chosen = set(tx_ids) if tx_ids is not None else None
        sel = [e for e in self.entries() if (not year or (e.get("date") or "").startswith(year))
               and (not entity or e.get("entity") == entity) and (chosen is None or e.get("tx_id") in chosen)]
        if chosen is not None and not sel:
            raise ValueError(tr("s_beleg_export_keine"))
        exp_dir = os.path.join(self.folder, "Export")
        os.makedirs(exp_dir, exist_ok=True)
        every, listed = tr("s_beleg_export_alle"), tr("s_beleg_export_liste")
        label = "_".join(x for x in (year or every, _safe(names.get(entity or "", every), 30)) if x) if chosen is None \
            else "%s_%s" % (tr("s_beleg_export_auswahl"), datetime.now().strftime("%Y-%m-%d_%H%M%S"))          # (each export of a selection its own archive)
        target = os.path.join(exp_dir, tr("s_beleg_export_zip") % label)
        stem, ext = os.path.splitext(target)
        for n in range(2, 1000):                       # two of a selection in one second: the second beside the first, not over it
            if chosen is None or not os.path.exists(target):
                break
            target = "%s_%d%s" % (stem, n, ext)
        buf = io.StringIO()
        w = csv.writer(buf, delimiter=";")
        w.writerow([tr("x_datum"), tr("x_betrag"), tr("x_name"), tr("x_konto"), tr("s_entitaet"), tr("x_datei"), tr("x_notiz"), tr("x_umsatz_id")])
        with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as z:
            packed: Dict[str, str] = {listed.casefold(): ""}      # a name in the archive (as a disk without upper and lower case reads it) -> the file under it
            for e in sel:
                full, name = self.servable(e), e["path"]
                if full:
                    name = ("external/" + os.path.basename(full)) if e.get("external") else e["path"]
                    while packed.get(name.casefold(), _canon(full)) != _canon(full):      # another file of that name (two linked from
                        stem, ext = os.path.splitext(name)                                  # outside, both "Rechnung.pdf"): told apart by the
                        name = "%s_%s%s" % (stem, e.get("id") or len(packed), ext)          # entry's id -- unpacked, one replaced the other
                    if name.casefold() not in packed:            # (one file linked to two transactions: in the archive once)
                        packed[name.casefold()] = _canon(full)
                        z.write(full, name)
                w.writerow([e.get("date"), ("%.2f" % e["amount"]).replace(".", ",") if isinstance(e.get("amount"), (int, float)) else "",
                            _plain(e.get("name")), _plain(names.get(e.get("account") or "", e.get("account") or "")),
                            _plain(names.get(e.get("entity") or "", "")), _plain(name), _plain(e.get("note", "")), e.get("tx_id") or ""])
            z.writestr(listed, "\ufeff" + buf.getvalue())
        os.chmod(target, 0o600)
        return target

    def export_package(self, label: str, overview: Callable[[], bytes], files: List[Tuple[dict, str]], documents: Iterable[Tuple[str, bytes]] = ()) -> str:
        """The package for the tax advisor as one archive in the folder "Export" (tr("s_steuerpaket_zip") % label, an older one of
        that name replaced only once the new one is whole -- a file that cannot be read halfway leaves the older as it was): its
        overview (a workbook, asked for last) and the files of the receipts chosen, each under the name given (in the folder of
        receipts, as the overview names it) -- a file not there (iCloud's placeholder, gone) is left out, its name not used --, and
        the documents (name, content; read one after the other) in a folder of their own."""
        err = self.ensure_folder()
        if err:
            raise OSError(err)
        exp_dir = os.path.join(self.folder, "Export")
        os.makedirs(exp_dir, exist_ok=True)
        target = os.path.join(exp_dir, tr("s_steuerpaket_zip") % _safe(label, 80))
        sub, half = tr("s_steuerpaket_belege"), target + ".part"
        with _PACKAGE:
            try:
                with zipfile.ZipFile(half, "w", zipfile.ZIP_DEFLATED) as z:
                    done: set = set()
                    for e, name in files:
                        full = self.servable(e)
                        if full and name.casefold() not in done:
                            done.add(name.casefold())
                            z.write(full, "%s/%s" % (sub, name))
                    for name, data in documents:
                        z.writestr("%s/%s" % (tr("s_steuerpaket_dokumente"), name), data)
                    z.writestr(tr("s_steuerpaket_xlsx") % _safe(label, 80), overview())
                os.chmod(half, 0o600)
                os.replace(half, target)
            finally:
                if os.path.exists(half):
                    os.remove(half)
        return target
