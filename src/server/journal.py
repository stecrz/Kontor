"""What Kontor did, to be read (Protokoll -> Aktionen): each action with its time and what set it off -- categories entered in
MoneyMoney and taken back, bookings made, your category rules switched, electronic invoices linked by their rule. Written the moment it happened; the changes the assistant
carried out keep their own log (assistant.CHANGES_FILE) and are put among them only for the page.

In the data folder (encrypted like everything there), never in a backup or in the plain-text log: it names transactions. Writing
it never stops or fails the action itself; one that does not read is put aside, and the new one begins by saying so."""
from __future__ import annotations

import logging
import threading
from datetime import datetime, timedelta
from typing import Any, Callable, Dict, Iterable, List, Optional, Tuple, Union

from model import TAG_RE
from storage import StoreDamaged

log = logging.getLogger("kontor.journal")

FILE = "actions.json"
KEEP = 500                       # entries kept (the newest), and as many sent to the page
ROWS = 25                        # transactions named in one entry (how many there were: "n")
TEXT = 120                       # length of a text in it
JOINS = timedelta(minutes=10)    # the same thing going on (categories entered part by part) stays one entry that long
BACK = 12                        # ... looked for among the last ones
KINDS = ("category", "category_back", "booking", "by_hand", "rule", "receipt", "receipt_back", "receipt_rule", "anew")
# your click; a category rule you confirmed; booking fully automatically, as you set it; settings from a file that put other
# accounts into a rule's areas; the rule that links electronic invoices; Kontor itself (the journal begun anew)
BY = ("you", "rule", "auto", "moved", "receipt_rule", "kontor")
HERE = ("category", "book")      # what the assistant's log holds of its cards and the journal has itself: what came of the click
LOCK = threading.RLock()          # held while the file is written or put aside -- nothing else is asked for under it but the store


def _short(s: Any) -> str:
    return " ".join(str(s or "").split())[:TEXT]


def _row(day: Any, name: Any, amount: Any, account: Any, text: Any = "") -> dict:
    """One transaction as an entry names it (its account by its id: shown under the name it has when you look)."""
    r = {"d": str(day or "")[:10], "n": _short(name), "s": round(float(amount), 2) if isinstance(amount, (int, float)) and not isinstance(amount, bool) else None,
         "a": str(account or "")}
    return dict(r, t=_short(text)) if text else r


def _list(d: Any) -> list:
    """The entries of the file as read -- another form than Kontor's: as good as damaged."""
    if not isinstance(d, dict) or not isinstance(d.setdefault("entries", []), list):
        raise StoreDamaged("%s holds something else" % FILE, FILE)
    return d["entries"]


def anew(store) -> None:
    """Begun anew: the one before did not read and is put aside (by _mend, or at the sign-in like any other file) -- its first
    entry says so."""
    store.save(FILE, {"entries": [{"kind": "anew", "by": "kontor", "n": 1, "time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"), "rows": []}]})


def _mend(store) -> None:
    with LOCK:                                             # (two at once: put aside once, never the new one, no entry in between lost)
        try:
            _list(store.load(FILE, {}))
        except StoreDamaged:
            store.set_aside(FILE)
            anew(store)


def note(store, entries: Union[Iterable[dict], Callable[[], Iterable[dict]]], now: Optional[datetime] = None) -> None:
    """These happened just now (a function: made in here, so that nothing going wrong in it stops who calls). What is the same as
    one of the last entries (kind, cause, category, rule) and follows it closely is added to it -- never a switched rule or a
    booking by hand: each is a click of its own. One that cannot be written costs only this entry."""
    now = now or datetime.now()
    stamp = now.strftime("%Y-%m-%d %H:%M:%S")
    fresh: List[dict] = []

    def same(a: dict, b: dict) -> bool:
        if a.get("kind") in ("rule", "receipt_rule", "by_hand", "anew") or any(a.get(k) != b.get(k) for k in ("kind", "by", "what", "title", "to", "rule", "c")):
            return False
        try:
            gap = now - datetime.strptime(str(a.get("until") or a.get("time")), "%Y-%m-%d %H:%M:%S")
        except ValueError:
            return False
        return timedelta(0) <= gap <= JOINS

    def go(d: dict) -> None:
        lst = _list(d)
        for e in fresh:
            old = next((x for x in reversed(lst[-BACK:]) if isinstance(x, dict) and same(x, e)), None)
            if old is None:
                lst.append(dict(e, time=stamp, rows=list(e.get("rows") or [])[:ROWS]))
                continue
            old["n"] = int(old.get("n") or 0) + int(e["n"])
            if isinstance(old.get("sum"), (int, float)) and isinstance(e.get("sum"), (int, float)):
                old["sum"] = round(old["sum"] + e["sum"], 2)
            old["rows"] = (list(old.get("rows") or []) + list(e.get("rows") or []))[:ROWS]
            old["until"] = stamp
        del lst[:-KEEP]
    try:
        fresh += [e for e in (entries() if callable(entries) else entries) if e.get("n")]
        if not fresh:
            return
        with LOCK:
            try:
                store.update(FILE, go, {})
            except StoreDamaged:                           # (put aside as it is, like Kontor's other files)
                _mend(store)
                store.update(FILE, go, {})
    except Exception as e:                                 # a full disk: what was done stands, only its entry is missing
        log.warning("Action not noted (%s)", type(e).__name__)


def categories(written: Iterable[dict], back: bool = False, rule_name: Callable[[str], str] = lambda rid: "", none: str = "") -> List[dict]:
    """Categories entered in MoneyMoney (as mm_categories.write tells them: old, new, t = categorize.tx_sig, r = the rule's id).
    One entry per category and cause. back: taken back -- "title" the one taken away, "to" what stands there again ("": none; none:
    what MoneyMoney calls a transaction without one)."""
    out: Dict[tuple, dict] = {}
    for w in written:
        rid = "" if back else str(w.get("r") or "")
        t = w.get("t") if isinstance(w.get("t"), (list, tuple)) and len(w["t"]) >= 4 else None
        new = _short(w.get("new"))
        if back:
            old, to = _short(w.get("old")), "" if new == none else new
            e = out.setdefault((old, to), {"kind": "category_back", "by": "you", "title": old, "to": to, "n": 0, "rows": []})
        else:
            e = out.setdefault((new, rid), dict({"kind": "category", "by": "rule" if rid else "you", "title": new, "n": 0, "rows": []},
                                                **({"rule": _short(rule_name(rid))} if rid else {})))
        e["n"] += 1
        if t is not None and len(e["rows"]) < ROWS:
            e["rows"].append(_row(t[1], t[3], int(t[2]) / 100, t[0]))
    return list(out.values())


def _money(cur: str) -> dict:
    return {"c": cur} if cur and cur != "EUR" else {}


def bookings(rows: Iterable[dict], auto: bool, currency: Callable[[str], str] = lambda account: "EUR") -> List[dict]:
    """Bookings your booking rules made in offline accounts (as the approval list names them): one entry per run and currency."""
    by: Dict[str, List[dict]] = {}
    for r in rows:
        by.setdefault(currency(str(r.get("account_id") or "")) or "EUR", []).append(r)
    return [dict({"kind": "booking", "by": "auto" if auto else "you", "n": len(rs), "sum": round(sum(float(r["amount"]) for r in rs), 2),
                  "rows": [_row(r["date"], r.get("counterparty"), r["amount"], r.get("account_id"), TAG_RE.sub("", str(r.get("text") or "")).strip(" ·"))
                           for r in rs[:ROWS]]}, **_money(cur)) for cur, rs in by.items()]


def by_hand(entry: dict, currency: str = "EUR") -> List[dict]:
    """A booking you typed in yourself, in MoneyMoney by now."""
    return [dict({"kind": "by_hand", "by": "you", "n": 1, "sum": round(float(entry["amount"]), 2),
                  "rows": [_row(entry["date"], entry.get("name"), entry["amount"], entry["account"], entry.get("purpose"))]}, **_money(currency))]


def rule(what: str, name: Any, category: Any, by: str = "you") -> List[dict]:
    """A category rule of yours: new, on, off, goes_on, removed, back (taken back on the assistant's card)."""
    return [{"kind": "rule", "what": what, "by": by, "n": 1, "title": _short(category), "rule": _short(name)}]


def receipts(rows: Iterable[dict], back: bool = False) -> List[dict]:
    """Electronic invoices the rule linked to their transaction (rows: the transaction, "number": the invoice's) -- back: a link of its taken
    away or changed by you (rows: the entries)."""
    rs = list(rows)
    return [{"kind": "receipt_back" if back else "receipt", "by": "you" if back else "receipt_rule", "n": len(rs),
             "rows": [_row(r.get("date"), r.get("name"), r.get("amount"), r.get("account"), r.get("number") or r.get("original")) for r in rs[:ROWS]]}]


def receipt_rule(on: bool) -> List[dict]:
    """The rule that links electronic invoices by itself: switched by you."""
    return [{"kind": "receipt_rule", "what": "on" if on else "off", "by": "you", "n": 1}]


def view(store, accounts: Dict[str, Tuple[str, str]], more: Iterable[dict] = ()) -> List[dict]:
    """The page's list, the newest first: each entry with the names its accounts have now (accounts: {id: (name, currency)}) --
    and, by their time among them, the entries of the assistant's own log (more: as assistant.changes gives them), without those
    whose outcome the journal has itself (HERE): a click on its card is not listed twice."""
    try:
        got = _list(store.load(FILE, {}))
    except StoreDamaged:                                   # said there, first thing in the new one
        _mend(store)
        got = _list(store.load(FILE, {}))

    def shown(r: dict) -> dict:
        name, cur = accounts.get(r.get("a") or "", ("", "EUR"))
        return dict({k: v for k, v in r.items() if k != "a"}, account=name, **_money(cur))
    out = [dict(e, rows=[shown(r) for r in e.get("rows") or [] if isinstance(r, dict)]) for e in got if isinstance(e, dict) and e.get("kind") in KINDS]
    first = next((e.get("time") for e in out if e["kind"] != "anew"), None)
    try:                                                   # (the card is logged a moment before its category is written)
        since = (datetime.strptime(str(first), "%Y-%m-%d %H:%M:%S") - JOINS).strftime("%Y-%m-%d %H:%M:%S") if first else ""
    except ValueError:
        since = ""
    out += [dict(c, kind="assistant", change=c.get("kind")) for c in more
            if isinstance(c, dict) and not (since and c.get("kind") in HERE and str(c.get("time") or "") >= since)]
    out.sort(key=lambda e: str(e.get("until") or e.get("time") or ""))
    return out[::-1][:KEEP]
