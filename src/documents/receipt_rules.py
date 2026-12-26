"""Electronic invoices linked by themselves: a rule you switch on once (Einstellungen -> Belege). A file you put into the receipts
folder that is linked to nothing, holds an electronic invoice and belongs to exactly one booked transaction is linked to it -- in
Kontor only, nothing of it goes into MoneyMoney, the file is not touched.

Certain (certain) is only what several things say independently: the invoice was read whole and every sum in it is right, a PDF's page
says what its data say, its number is in the transaction's purpose, the amount is right to the cent (or less a discount it
grants), the other side is its issuer by IBAN or name (never one with another IBAN than the invoice names), the money goes the right way. A second transaction of that issuer or that
amount with the same number: none is certain, nothing is linked.

What is kept (FILE): whether the rule is on, what each file's invoice says of itself (einvoice_read.facts, for the file as it was),
and which files and invoices are never linked by it again -- you took their link away or changed it. It is in no backup and no settings file: nothing
read from a file can switch the rule on; lost or damaged, it is off."""
from __future__ import annotations

import hashlib
import json
import os
import re
import threading
import unicodedata
from datetime import date
from typing import Any, Callable, Dict, Iterable, List, Optional, Tuple

import einvoice_read
import receipt_text

FILE = "receipt-auto.json"
TRIES = 3                          # a PDF the reader failed on: again on another day, that often
KEPT_EACH = 20                     # what was read is kept after so many files (Kontor may end in between)
LET_MOST = 5000                    # files let alone that are remembered (the newest)
SAME = ("number", "date", "seller", "gross", "due", "currency")          # what makes two files the same invoice
DATALESS = 0x40000000              # macOS: the file is in iCloud only -- opened, it would be loaded
_ENDED = [0]                       # how often the data were reset: a reading begun before keeps nothing
_WRITING = threading.RLock()       # held while the rule's file is changed
_LOOKING = threading.Lock()        # one reading of the folder at a time


def load(store) -> dict:
    """The rule's file, whole whatever is in it: anything but a plain "on" is off."""
    d = store.load(FILE, {})
    d = d if isinstance(d, dict) else {}
    files = d.get("files") if isinstance(d.get("files"), dict) else {}
    let = d.get("let") if isinstance(d.get("let"), list) else []
    return {"on": d.get("on") is True, "files": {k: v for k, v in files.items() if isinstance(v, dict)}, "let": [x for x in let if isinstance(x, str)]}


def _change(store, fn: Callable[[dict], None]) -> None:
    """The file changed in one step (only here is it written: no other change in between is lost)."""
    with _WRITING:
        d = load(store)
        fn(d)
        store.save(FILE, d)


def switch(store, on: bool) -> None:
    _change(store, lambda d: d.update(on=bool(on)))


def let_alone(store, *signs: str) -> None:
    """What one of these signs is of -- a file by its bytes, an invoice (invoice_sign) in whatever file -- is never linked by the rule again."""
    new = [x for x in dict.fromkeys(signs) if x]

    def go(d: dict) -> None:
        d["let"] = ([x for x in d["let"] if x not in new] + new)[-LET_MOST:]
    if new:
        _change(store, go)


def invoice_sign(f: Any) -> str:
    """An invoice by what it says (einvoice_read.facts), the same in a PDF, an .xml and a copy of either ("": none)."""
    if not isinstance(f, dict) or not f.get("number"):
        return ""
    return "i:" + hashlib.sha256(json.dumps([f.get(k) for k in SAME], default=str).encode()).hexdigest()


def forget(store) -> None:
    """The data are reset: the rule is off, nothing read is known -- and a reading going on keeps nothing any more."""
    with _WRITING:
        _ENDED[0] += 1
        store.delete(FILE)


def sha_of(full: str) -> str:
    """The file by its bytes ("": not to be read, or only in iCloud -- it is not loaded for this)."""
    h = hashlib.sha256()
    if not _here(full):
        return ""
    try:
        with open(full, "rb") as f:
            for part in iter(lambda: f.read(1 << 20), b""):
                h.update(part)
    except OSError:
        return ""
    return h.hexdigest()


# -- reading what lies in the folder --------------------------------------------------------------------------------------------

def _here(full: str) -> bool:
    """Are the file's bytes on this Mac (not only in iCloud)?"""
    try:
        return not getattr(os.stat(full), "st_flags", 0) & DATALESS
    except OSError:
        return False


def waiting(bl, pdf: bool) -> List[str]:
    """The files of the receipts folder that could hold an electronic invoice and are linked to nothing (their path in the folder). An entry
    without a transaction counts as linked: you filed it that way. pdf: with PDFs (they need the receipt reader)."""
    ends = (".xml", ".pdf") if pdf else (".xml",)
    files = [x["path"] for x in bl.listing() if not x["linked"] and x["path"].lower().endswith(ends) and 0 < x["size_bytes"]]
    if not files:
        return []
    taken = {bl.full_path(e) for e in bl.entries()}                  # (also linked the other way: as a file elsewhere on the Mac)
    return [p for p in files if os.path.normpath(os.path.join(bl.folder, p)) not in taken]


def _due(kept: Optional[dict], mark: Optional[list], day: str) -> bool:
    """Is a file still to be read (kept: what is known of it, mark: the file as it is now)?"""
    if mark is None:
        return False
    if kept is None or kept.get("mark") != mark:
        return True
    return 0 < int(kept.get("failed") or 0) < TRIES and str(kept.get("at") or "") < day


def unread(bl, store, pdf: bool, today: Optional[date] = None) -> List[str]:
    kept, day = load(store)["files"], (today or date.today()).isoformat()
    out = []
    for p in waiting(bl, pdf):
        full = os.path.join(bl.folder, p)
        if _due(kept.get(p), bl._mark(full), day) and _here(full):
            out.append(p)
    return out


def look(bl, store, reader: Callable[[bytes], str], invoices: Optional[Callable[[bytes], dict]], pdf: bool, limit: int,
         today: Optional[date] = None) -> int:
    """Reads the files not read yet and keeps what the invoice in each says (None: there is none). The reader failed, or could not
    read the page to compare it: again on another day, TRIES times; the file itself is not to be opened: every day. No reader here right now: its
    PDFs wait, that is nothing about them. Returns how many were read; one reading at a time."""
    if not _LOOKING.acquire(blocking=False):
        return 0
    n, day, ended, gone = 0, (today or date.today()).isoformat(), _ENDED[0], []

    def embedded(data: bytes) -> dict:
        try:
            return invoices(data)
        except receipt_text.TextFailed:                            # (this one file: it holds no other one up)
            raise
        except receipt_text.TextUnavailable:
            gone.append(True)
            raise
    try:
        fresh: Dict[str, dict] = {}
        known = load(store)["files"]

        def keep() -> None:
            there = set(waiting(bl, True))                         # (linked, moved or gone meanwhile: what was known of it goes)
            with _WRITING:
                if _ENDED[0] == ended:
                    _change(store, lambda d: d.update(files={k: v for k, v in dict(d["files"], **fresh).items() if k in there}))
            fresh.clear()
        for p in unread(bl, store, pdf, today):
            if gone and not p.lower().endswith(".xml"):
                continue
            full = os.path.join(bl.folder, p)
            mark, before = bl._mark(full), known.get(p) or {}
            try:
                with open(full, "rb") as f:
                    data = f.read(limit + 1)
                got = bl._read(os.path.splitext(p)[1].lower(), data, {"kind": ""}, reader, embedded if invoices else None) if 0 < len(data) <= limit else {"einvoice": None}
            except receipt_text.TextFailed:
                got = {}
            except receipt_text.TextUnavailable:
                gone.append(True)
                continue
            except (OSError, ValueError):
                fresh[p] = {"mark": mark, "f": None, "failed": 1, "at": day}
                continue
            if gone and not p.lower().endswith(".xml"):
                continue
            f = got.get("einvoice")
            row: Dict[str, Any] = {"mark": mark, "sha": hashlib.sha256(data).hexdigest(), "f": f}
            if "einvoice" not in got or (f or {}).get("compared") == "no":
                row.update(failed=(int(before.get("failed") or 0) if before.get("mark") == mark else 0) + 1, at=day)
            fresh[p] = row
            n += 1
            if len(fresh) >= KEPT_EACH:
                keep()
        if fresh or set(known) - set(waiting(bl, True)):
            keep()
    finally:
        _LOOKING.release()
    return n


# -- which transaction it belongs to --------------------------------------------------------------------------------------------

def _cents(v: Any) -> Optional[int]:
    return round(abs(float(v)) * 100) if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def _said(t: dict) -> str:
    return " ".join(str(t.get(k) or "") for k in ("purpose", "name", "e2e")).upper()


def _bare(s: str) -> str:
    return re.sub(r"[^0-9A-Z]", "", s)


def _bare_number(number: str) -> str:
    """... of an invoice's number: the letters and digits receipt_text._number_in looks for, no more."""
    return _bare(unicodedata.normalize("NFKC", number).upper())[:40]


NUMBER_WORDS = frozenset(("RE", "RG", "RN", "R", "NR", "NO", "RNR", "RENR", "RGNR", "RECHNUNG", "RECHNUNGSNR", "RECHNUNGNR", "RECHNUNGSNUMMER", "INV", "INVOICE"))


_YEAR = r"(?:19|20)\d\d"
_WRITTEN_DAY = re.compile(r"\d{1,2}[-/. ]\d{1,2}[-/. ](?:\d\d)?\d\d|\d{4}[-/. ]\d{1,2}[-/. ]\d{1,2}|\d{1,2}[/.]%s" % _YEAR)          # (as a purpose writes one)
_MONTH_LAST = re.compile(_YEAR + r"\D{0,3}(?:0[1-9]|1[0-2])$")


def _a_day_like(number: str) -> bool:
    """A number of digits alone that is also a month or a day (2026-12, 20261205, 05.12.26, 3/2026): a purpose names those anyway. A single
    digit is a day or a month only where the number is parted there (5.12.26, not 51226 or 2026-011)."""
    s = re.sub(r"[^0-9A-Za-z]", "", number)
    if not s.isdigit():
        return False

    def days(y: str, m: str, d: str, by: str) -> Tuple[str, ...]:
        return (y, y + by + m, m + by + y, y + by + m + by + d, d + by + m + by + y, r"\d\d" + by + m + by + d, d + by + m + by + r"\d\d")
    parted = "-".join(re.findall(r"[0-9]+", number))
    return any(re.fullmatch(x, s) for x in days(_YEAR, r"(?:0[1-9]|1[0-2])", r"(?:0[1-9]|[12]\d|3[01])", "")) \
        or any(re.fullmatch(x, parted) for x in days(_YEAR, r"(?:0?[1-9]|1[0-2])", r"(?:0?[1-9]|[12]\d|3[01])", "-"))


def _named(number: "re.Pattern", said: str) -> bool:
    """Is the number there by itself -- not a piece of a day or of another number (RE-2026-12 in "RE 2026-12-05", 12345 in "K12345")?"""
    for m in number.finditer(said):
        before, after = said[:m.start()], said[m.end():]
        word = re.search(r"[A-ZÄÖÜ]*$", before).group()
        if _WRITTEN_DAY.fullmatch(m.group()) or _MONTH_LAST.search(m.group()) and re.match(r"\s\d\d(?!\d)", after):          # (51226 in "5.12.26", RE-2026-12 in "RE 2026 12 05")
            continue
        if (not word or word in NUMBER_WORDS) and not re.search(r"\d[-/.]$", before) and not re.match(r"[-/.]\d", after):
            return True
    return False


class Payments:
    """The transactions to look among (rows: with counter_iban, whole purpose, e2e), by amount. beside: those of accounts outside
    every area -- never linked, but one with the same number is a second one."""

    def __init__(self, rows: Iterable[dict], beside: Iterable[dict] = ()):
        self.rows = list(rows)
        self.said = [(t, _said(t)) for t in self.rows + list(beside)]
        self.said = [(t, s, _bare(s)) for t, s in self.said]
        self.by: Dict[int, List[dict]] = {}
        for t in self.rows:
            c = _cents(t.get("amount"))
            if c:
                self.by.setdefault(c, []).append(t)

    def naming(self, number: "re.Pattern", bare: str) -> List[dict]:
        """Those with this number in them, however the bank broke it (bare: its letters and digits, looked for first -- quick)."""
        return [t for t, s, b in self.said if bare in b and number.search(s)]

    def of(self, amounts: Iterable[float]) -> List[dict]:
        return [t for c in {_cents(a) for a in amounts} if c for t in self.by.get(c, [])]


_ANYBODY = frozenset(("rechnung rechnungen invoice zahlung ueberweisung sepa lastschrift gutschrift nummer kunde kunden kundennummer vom und fuer mit der die das von "
                      "service services handel handels vertrieb vertriebs verwaltung verwaltungs gruppe group holding deutschland germany europe international "
                      "gesellschaft bau haus immobilien dienstleistungen dienstleistung technik systeme systems solutions bank sparkasse stadt gemeinde verein "
                      "gmbh mbh ggmbh ohg gbr kgaa kontor buero praxis shop online store media consulting beratung partner partg partgmbb ltd inc sarl spa haftungsbeschraenkt "
                      "herr frau dank danke info strasse nord sued west ost neu alt").split())


def _folded(s: str) -> str:
    return s.casefold().translate({ord("ä"): "ae", ord("ö"): "oe", ord("ü"): "ue"})


def _telling_words(s: str) -> set:
    """The words of a name that tell it apart: no digits (a year, a number), nothing many names have."""
    return {w for w in re.findall(r"(?<!\w)[^\W\d_]{3,}(?!\w)", _folded(s)) if w not in _ANYBODY}


def _issued_by(issuer: str, t: dict, number: "re.Pattern") -> bool:
    """Whether the transaction names the issuer: one of the words that tell it apart, outside the invoice's number (RE-MUSTER-12 names nobody)
    -- a name without any (Bau Service GmbH) as a whole."""
    said = " ".join(str(t.get(k) or "") for k in ("name", "purpose"))
    words = _telling_words(issuer)
    if words:
        return bool(words & _telling_words(number.sub(" ", said.upper())))
    whole = " ".join(re.findall(r"\w+", _folded(issuer)))
    return len(whole) >= 5 and whole in " ".join(re.findall(r"\w+", _folded(said)))


def certain(f: Optional[dict], pay: Payments, mine: Any = ()) -> Optional[dict]:
    """The one transaction this invoice (einvoice_read.facts) certainly belongs to, else None (see above). mine: your own IBANs."""
    if not einvoice_read.usable(f) or f.get("differs") or f.get("compared") or not receipt_text._telling(f.get("number") or ""):
        return None
    fields = receipt_text.of_mine(einvoice_read.fields(f), mine)
    number = receipt_text._number_in(fields["number"])
    if number is None or not fields["totals"] or _a_day_like(fields["number"]):
        return None
    found = []
    for c in receipt_text.candidates(fields, pay.of(fields["totals"] + [float(x) for x in fields["discounts"]]), limit=10 ** 6):
        t, fits, off = c["tx"], set(c["fits"]), {d["what"]: d for d in c["differences"]}
        if "number" not in fits or not fits & {"amount", "discount"} or not fits & {"iban", "name"}:
            continue
        if "iban" not in fits and not _issued_by(fields["issuer"], t, number):
            continue
        if set(off) - {"date", "amount"} or ("amount" in off and "discount" not in fits) or (off.get("date") or {}).get("before"):
            continue
        if receipt_text._way_in(fields, t.get("counter_iban") or "") is None:       # (which way its money goes is not told: not certain)
            continue
        if fields.get("ibans") and t.get("counter_iban") and "iban" not in fits and not fields.get("own"):          # (paid to another account than it names)
            continue
        found.append(t)
    if len(found) != 1 or not _named(number, _said(found[0])):
        return None
    one, words = found[0], receipt_text._words(fields["issuer"])
    if not one.get("booked_count") or not isinstance(one.get("id"), int) or one["id"] <= 0 or one.get("transfer"):
        return None
    fit = {_cents(x) for x in fields["totals"]}
    for t in pay.naming(number, _bare_number(fields["number"])):          # the same number once more, by the same issuer or over the same amount
        if t is one:
            continue
        if _cents(t.get("amount")) in fit or receipt_text._paid_into(fields, t.get("counter_iban") or "") \
                or words & receipt_text._words(" ".join(str(t.get(k) or "") for k in ("name", "purpose"))):
            return None
    return one


def _same_invoice(a: dict, b: dict) -> bool:
    return all(a.get(k) == b.get(k) for k in SAME)


def plan(bl, store, rows: Iterable[dict], mine: Any = (), pdf: bool = True, beside: Iterable[dict] = ()) -> List[dict]:
    """What the rule would link now: [{"path", "sha", "f", "tx"}] -- of the files read as they are now, not let alone, a transaction
    without a receipt. Two files for the same transaction: the same invoice twice -- the PDF, which shows a page; else neither."""
    d, had = load(store), set(bl.counts())
    let, got = set(d["let"]), []
    pay: Optional[Payments] = None
    for p in waiting(bl, pdf):
        k = d["files"].get(p)
        if not k or not k.get("f") or k.get("sha") in let or invoice_sign(k["f"]) in let or k.get("mark") != bl._mark(os.path.join(bl.folder, p)):
            continue
        pay = pay or Payments(rows, beside)
        t = certain(k["f"], pay, mine)
        if t is not None and t["id"] not in had:
            got.append({"path": p, "sha": k["sha"], "f": k["f"], "tx": t})
    by: Dict[int, List[dict]] = {}
    for x in got:
        by.setdefault(x["tx"]["id"], []).append(x)
    out = []
    for xs in by.values():
        if all(_same_invoice(xs[0]["f"], x["f"]) for x in xs):
            out.append(min(xs, key=lambda x: (not x["path"].lower().endswith(".pdf"), x["path"])))
    return sorted(out, key=lambda x: (str(x["tx"].get("date") or ""), x["path"]), reverse=True)


def sig(items: List[dict]) -> str:
    """What was shown before the click: these files at these transactions."""
    return hashlib.sha256(json.dumps(sorted([x["sha"], x["tx"]["id"]] for x in items)).encode()).hexdigest()[:16]


def carry_out(bl, store, items: List[dict]) -> List[dict]:
    """Links what the plan says -- each only if the rule is still on, the file is still the one read, linked to nothing, and its transaction has no receipt
    (Belege.link_certain looks again under the index's lock). Returns those linked."""
    done = []
    for x in items:
        if not load(store)["on"]:
            break
        e = bl.link_certain(x["tx"], x["path"], x["sha"], invoice_sign(x["f"]))
        if e is not None:
            done.append(x)
    return done

