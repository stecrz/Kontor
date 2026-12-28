"""When Kontor made each of its bookings in MoneyMoney, and which of them you deleted there since.

What is booked is read from MoneyMoney at every sync (rules.py) -- that stays the only truth. MoneyMoney says neither when a
booking was made nor that one was deleted, so Kontor keeps beside it, per booking (account|mark): when it made it, and how it
looked when last read. One that was there and is gone now was deleted by you: it goes to "Nicht gebucht" (settings: not_book)
like one turned down with ✕ and is not proposed again until you say so. A time not known (made before Kontor kept it) stays
unknown, never guessed.

In the data folder (encrypted like everything there) and in a backup. Lost, only the times are: what stands in MoneyMoney is
noted anew, and nothing counts as deleted that Kontor had not seen there."""
from __future__ import annotations

import re
from datetime import date
from typing import Any, Dict, Iterable, List, Optional, Tuple

import rules
from model import TAG_RE, Ledger, Tx, kontor_made, marks_in, own_marks

FILE = "made.json"
HOW = rules.DELETED              # an entry of not_book Kontor put there itself: deleted in MoneyMoney
NEWEST = 5                       # payments kept of each bank account, to tell an older database of MoneyMoney (_set_back)
TEXT = 200                       # length of a text kept
KINDS = {"tx": "repayment", "zins": "interest", "wert": "value", "gk": "mirror", "gb": "counter"}         # a mark's kind, as its rule names it
_TIME = re.compile(r"\d{4}-\d{2}-\d{2}(?: \d{2}:\d{2}(?::\d{2})?)?")          # the day alone: at what time is not known


def kind_of(mark: str) -> str:
    k = mark.split("-")[1] if mark.count("-") >= 2 else ""
    return KINDS.get(k, k)


def text_of(purpose: Any) -> str:
    """A booking's purpose without Kontor's mark."""
    return TAG_RE.sub("", str(purpose or "")).strip(" ·")


def _seen(t: Tx, when: str) -> dict:
    """What is kept of a booking: when it was made (""= not known), its day, amount, text and MoneyMoney's id."""
    return {"t": when, "d": t.booking_date.isoformat(), "a": round(t.amount, 2), "p": text_of(t.purpose)[:TEXT], "i": max(t.id, 0)}


def items(doc: Any) -> Dict[str, dict]:
    got = doc.get("items") if isinstance(doc, dict) else None
    return got if isinstance(got, dict) else {}


def when(doc: Any, key: str) -> str:
    """When Kontor made the booking (account|mark): "YYYY-MM-DD HH:MM:SS", the day alone where only that is known, "" unknown."""
    e = items(doc).get(key)
    return str(e.get("t") or "") if isinstance(e, dict) else ""


def in_moneymoney(ledger: Ledger) -> Dict[str, Tx]:
    """account|mark -> Kontor's booking as MoneyMoney holds it (not those planned in a run)."""
    out: Dict[str, Tx] = {}
    for t in ledger.txs:
        if not getattr(t, "planned", False):
            for m in own_marks(t):
                out.setdefault(rules.bkey(t.account_uuid, m), t)
    return out


def _newest(ledger: Ledger) -> List[list]:
    """The newest booked transactions of each bank account, as [id, account, day, amount] -- MoneyMoney numbers them as they come."""
    own = {u for u in ledger.accounts if ledger.writable(u)}
    per: Dict[str, List[Tx]] = {}
    for t in ledger.txs:
        if t.id > 0 and t.booked and t.account_uuid not in own:
            per.setdefault(t.account_uuid, []).append(t)
    top = [t for ts in per.values() for t in sorted(ts, key=lambda t: t.id)[-NEWEST:]]
    return [[t.id, t.account_uuid, t.booking_date.isoformat(), round(t.amount, 2)] for t in sorted(top, key=lambda t: t.id)]


def _set_back(doc: dict, ledger: Ledger, by_id: Dict[int, Tx], since: Optional[date]):
    """Was a booking of this id (0: not known) lost because MoneyMoney's database is an older one than at the last look (restored
    from a backup), not deleted by you? So it is when no payment that came after it is there any more as it was: a database
    restored numbers what it fetches anew, so another one may stand under its id. None came after it: the newest there was tells."""
    top = [x for x in doc.get("top") or [] if isinstance(x, list) and len(x) == 4 and isinstance(x[0], int) and x[1] in ledger.accounts
           and (since is None or str(x[2]) >= since.isoformat())] if isinstance(doc.get("top"), list) else []

    def there(x: list) -> bool:
        t = by_id.get(x[0])
        return t is not None and [t.id, t.account_uuid, t.booking_date.isoformat(), round(t.amount, 2)] == x
    stands = {x[0]: there(x) for x in top}

    def lost(i: int) -> bool:
        after = [n for n in stands if n > i] if i else []
        return bool(stands) and not any(stands[n] for n in after or [max(stands)])
    return lost


def _same(t: Optional[Tx], e: dict, mark: str) -> bool:
    """MoneyMoney's transaction of that id is still this booking -- moved to another account, or its mark taken out (then it is
    yours: Kontor's rules look at it as at any other). An id may be given anew after a deletion: then it is another one."""
    if t is None or not kontor_made(t):
        return False
    ms = marks_in(t.purpose)
    return mark in ms or (not ms and (t.booking_date.isoformat() == e.get("d") or abs(t.amount - float(e.get("a") or 0)) < 0.005))


def _alike(ledger: Ledger, e: dict, mark: str) -> bool:
    """A booking never read back since Kontor made it (its id not known): it still stands there, moved or without its mark --
    by its day, amount and text."""
    return any(kontor_made(t) and t.booking_date.isoformat() == e.get("d") and round(t.amount, 2) == e.get("a")
               and text_of(t.purpose)[:TEXT] == e.get("p") and marks_in(t.purpose) in ([], [mark]) for t in ledger.txs if t.id > 0)


def look(doc: Optional[dict], ledger: Ledger, known: Optional[Dict[str, str]] = None) -> Tuple[dict, List[dict]]:
    """What MoneyMoney holds now against what was kept: (what to keep from now on, the bookings you deleted there -- each with its
    "key"). Not deleted: what this read did not cover (its account not there, before the period read), what still stands there
    otherwise (_same, _alike), and what an older database of MoneyMoney does not hold yet (_set_back). known: times found elsewhere (from_journal), used
    where none was kept."""
    doc = doc if isinstance(doc, dict) else {}
    was, there = items(doc), in_moneymoney(ledger)
    marked, by_id = rules.present_marks(ledger), {t.id: t for t in ledger.txs if t.id > 0}
    since, newest = getattr(ledger, "since", None), _newest(ledger)
    back = _set_back(doc, ledger, by_id, since)
    ids = {e["i"]: e for e in was.values() if isinstance(e, dict) and e.get("i")}
    times = doc.get("times")                              # from a backup (restored)
    known = dict(times if isinstance(times, dict) else {}, **(known or {}))
    out: Dict[str, dict] = {}
    gone: List[dict] = []
    for key, e in was.items():
        acc, _, mark = key.partition("|")
        if key in there or not isinstance(e, dict):
            continue
        if acc not in ledger.accounts or (acc, mark) in marked or (since is not None and str(e.get("d") or "") < since.isoformat()):
            out[key] = e
        elif not (_same(by_id.get(e["i"]), e, mark) if e.get("i") else _alike(ledger, e, mark)) and not back(e.get("i") or 0):
            gone.append(dict(e, key=key))
    for key, t in there.items():
        e = was.get(key) or (ids.get(t.id) if t.id > 0 else None)
        out[key] = _seen(t, str((e if isinstance(e, dict) else {}).get("t") or known.get(key) or ""))
    new: Dict[str, Any] = {"items": out}
    if newest:
        new["top"] = newest
    left = {k: t for k, t in known.items() if k.partition("|")[0] not in ledger.accounts}          # (their account not there yet)
    if left:
        new["times"] = left
    return new, gone


def book(doc: dict, rows: Iterable[dict]) -> None:
    """Bookings Kontor made just now (as the approval list names them, "time": when each was written)."""
    d = doc.setdefault("items", {})
    for r in rows:
        key = rules.bkey(str(r["account_id"]), str(r["tag"]))
        d[key] = dict({"d": r["date"], "a": round(float(r["amount"]), 2), "p": text_of(r.get("text"))[:TEXT], "i": 0}, **(d.get(key) or {}))
        d[key]["t"] = str(r.get("time") or d[key].get("t") or "")


def from_journal(entries: Iterable[Any], ledger: Ledger) -> Dict[str, str]:
    """The times the journal (Protokoll -> Aktionen) still knows, for bookings made before Kontor kept them here: by account, day,
    amount and text, only where exactly one entry names exactly one booking. An entry that went on for a while (several approvals
    within minutes): the day alone."""
    told: Dict[tuple, List[str]] = {}
    for e in entries:
        if not isinstance(e, dict) or e.get("kind") != "booking" or not _TIME.fullmatch(str(e.get("time") or "")):
            continue
        a, b = str(e["time"]), str(e.get("until") or e["time"])
        t = a if a[:16] == b[:16] else a[:10] if a[:10] == b[:10] else ""
        for r in e.get("rows") or []:
            if isinstance(r, dict):
                told.setdefault((r.get("a"), r.get("d"), r.get("s"), str(r.get("t") or "")), []).append(t)
    have: Dict[tuple, List[str]] = {}
    for key, t in in_moneymoney(ledger).items():
        have.setdefault((t.account_uuid, t.booking_date.isoformat(), round(t.amount, 2), " ".join(text_of(t.purpose).split())[:120]), []).append(key)
    return {keys[0]: told[k][0] for k, keys in have.items() if len(keys) == 1 and len(told.get(k, ())) == 1 and told[k][0]}


def row_of(e: dict, ledger: Ledger) -> dict:
    """A deleted booking as the list "Nicht gebucht" names it (core.not_booked_entry)."""
    acc, _, mark = e["key"].partition("|")
    return {"date": e.get("d"), "amount": e.get("a"), "account_name": ledger.accounts[acc].name if acc in ledger.accounts else "",
            "kind": kind_of(mark), "text": e.get("p")}


def bookings(ledger: Optional[Ledger], doc: Any = None, by: str = "date", up: bool = False) -> List[dict]:
    """The bookings Kontor has made in MoneyMoney: those carrying its mark (#kontor-...) in the purpose -- bookings as Kontor
    makes them (model.own_marks: never a bank's payment whose sender wrote such a mark into its text). Newest first (up: oldest
    first) -- by their day, or by when Kontor made them (by "created": those of unknown time are the oldest, among
    themselves and within one second in the order MoneyMoney got them)."""
    out: List[tuple] = []
    if ledger is None:
        return []
    for t in ledger.txs:                                 # the ledger holds no planned bookings (Ledger.without_planned)
        ms = own_marks(t)
        if not ms or getattr(t, "planned", False):
            continue
        acc = ledger.accounts.get(t.account_uuid)
        made = when(doc, rules.bkey(t.account_uuid, ms[0]))
        row = {"date": t.booking_date.isoformat(), "account": acc.name if acc else "", "account_id": t.account_uuid, "kind": kind_of(ms[0]), "amount": round(t.amount, 2),
               "counterparty": t.name, "purpose": text_of(t.purpose), "mark": ms[0], "created": made[:16]}
        # (just written, not read back yet: an id of Kontor's own, counted downwards -- newer than all MoneyMoney numbered)
        out.append(((made, 0, t.id) if t.id > 0 else (made, 1, -t.id), row) if by == "created" else ((row["date"], row["mark"]), row))
    out.sort(key=lambda x: x[0], reverse=not up)
    return [r for _, r in out]


def backup_form(v: Any) -> bool:
    """Is this part of a backup in the form the program reads it in?"""
    def fits(key: Any, e: Any) -> bool:
        acc, _, mark = str(key).partition("|")
        if not acc or not TAG_RE.fullmatch(mark) or not isinstance(e, dict):
            return False
        try:
            date.fromisoformat(e["d"])
        except (KeyError, TypeError, ValueError):
            return False
        return (e.get("t") == "" or (isinstance(e.get("t"), str) and _TIME.fullmatch(e["t"]) is not None)) and isinstance(e.get("p"), str) \
            and isinstance(e.get("a"), (int, float)) and not isinstance(e["a"], bool) and abs(e["a"]) < 1e12 and isinstance(e.get("i"), int) and not isinstance(e["i"], bool)
    return isinstance(v, dict) and isinstance(v.get("items"), dict) and all(fits(k, e) for k, e in v["items"].items())


def restored(here: Optional[dict], there: dict) -> dict:
    """A backup's times beside those kept here: what is known here stays, the backup fills in only when a booking was made --
    never a booking that Kontor has not seen in MoneyMoney itself (it would count as deleted by you)."""
    d = {k: dict(e) for k, e in items(here).items()}
    old = items(there)
    for k, e in d.items():
        if not e.get("t") and k in old:
            e["t"] = old[k].get("t") or ""
    return dict(here or {}, items=d, times={k: e["t"] for k, e in old.items() if e.get("t") and k not in d})
