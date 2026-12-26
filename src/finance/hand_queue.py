"""Bookings by hand ("Buchung von Hand") that wait for MoneyMoney: typed in and confirmed while it was closed or locked, kept here
(encrypted in the data folder) and booked once as soon as it runs unlocked (App.flush_by_hand). One booked at once passes through
here too, for the moment it is sent (App.book_by_hand).

* Each books at most once: marked "tried" in the file before it is sent, taken out after. Whatever ended in between (no clear answer,
  Kontor stopped) is never sent again by itself -- it stands there as "unclear" until MoneyMoney shows it (settle) or you drop it.
  Typed in again after that (as you may, once you looked): not booked beside it when MoneyMoney has it after all.
* Not where MoneyMoney has the same booking by now: one in this account, on this day, over this amount that Kontor did not know when
  you confirmed (seen: those it did know, two alike may be meant). Its name may differ, typed there by hand: Kontor books nothing then
  and says so.
* Never in a backup: put back, it would book again what was booked since. A data folder brought back otherwise (Time Machine, copied
  by hand, another Mac): the file is no longer the one Kontor wrote (its number on the disk, FILE_ID) -- nothing of it is booked by
  itself then, each is yours to look at (check). The keys of the forms done stay for a while (done), so a
  form sent again after a restart books nothing either.

Nothing here counts in a balance or a report: it is not in MoneyMoney yet."""
from __future__ import annotations

import os
import threading
from datetime import date, datetime
from typing import Any, Callable, Dict, Iterable, List, Optional, Tuple

from i18n import tr
from model import Tx
from storage import StoreDamaged

FILE = "by-hand.json"
FILE_ID = "by-hand-id.json"    # the number on the disk of FILE as Kontor wrote it last
MOST = 200                     # as many wait at most
KEPT = 400                     # the keys of so many forms done are kept
WAITS, TRIED = "waits", "tried"                                     # to be booked; being sent right now
UNCLEAR, THERE, REFUSED = "unclear", "there", "refused"             # not booked (as far as known): yours to look at
LOOK = (UNCLEAR, THERE, REFUSED)
FIELDS = ("account", "date", "name", "purpose", "amount", "category")


def cents(v: float) -> int:
    return int(round(float(v) * 100))


def same_slot(e: dict, uuid: str, day: date, amount: float) -> bool:
    """The same account, day and amount (name and purpose aside)."""
    return e["account"] == uuid and e["date"] == day.isoformat() and cents(e["amount"]) == cents(amount)


def alike(e: dict, txs: Iterable[Tx]) -> List[Tx]:
    """The transactions in the entry's account, on its day, over its amount that Kontor did not know when you confirmed it."""
    seen = set(e.get("seen") or ())
    return [t for t in txs if t.id > 0 and t.id not in seen and same_slot(e, t.account_uuid, t.booking_date, t.amount)]


def typed(e: dict, t: Tx) -> bool:
    """Is this transaction the entry word for word -- the one Kontor sent?"""
    flat = lambda s: " ".join(str(s or "").split())
    return flat(t.name) == flat(e["name"]) and flat(t.purpose) == flat(e["purpose"])


class HandQueue:
    def __init__(self, store, on_booked: Optional[Callable[[dict], None]] = None):
        """on_booked(entry): told of each one that is in MoneyMoney now -- also one found there only after an unclear answer."""
        self.store = store
        self.on_booked = on_booked
        self.writing: Optional[str] = None         # the key of the one being sent right now (this process)
        self._guard = threading.RLock()            # what is read and then changed

    def _doc(self) -> dict:
        d = self.store.load_shared(FILE, None)
        return d if isinstance(d, dict) else {}

    def _change(self, fn) -> None:
        """Every change: only after the look whether the file is Kontor's own (check) -- the change makes it that."""
        with self._guard:
            self.check()
            self._put(fn)

    def _put(self, fn) -> None:
        def go(d: dict) -> None:
            d.setdefault("items", []); d.setdefault("done", [])
            fn(d)
            d["done"] = d["done"][-KEPT:]
        self.store.update(FILE, go, {})
        self._note_file()

    def _number(self) -> int:
        try:
            return os.stat(self.store.path(FILE)).st_ino
        except OSError:
            return 0

    def _note_file(self) -> None:
        """The file as it is now is Kontor's own (written just now, or with a new data key)."""
        self.store.save(FILE_ID, {"number": self._number()})

    def anew(self, fn):
        """fn writes every file anew (a new data key): this one stays Kontor's own. Nobody looks at it in between."""
        with self._guard:
            try:
                self.check()
            except StoreDamaged:                           # (set aside once it is read for the page: it holds up no new key)
                pass
            res = fn()
            self._note_file()
            return res

    def check(self) -> None:
        """Is the file still the one Kontor wrote? Else it came from somewhere else (looked at before a round, before they are shown and
        before every change): what waits there may have been booked long since -- none of it is booked by itself."""
        with self._guard:
            waits = self.items(WAITS)
            if waits and (self.store.load_shared(FILE_ID, None) or {}).get("number") != self._number():
                keys = {e["key"] for e in waits}

                def go(d: dict) -> None:
                    for e in d["items"]:
                        if e["key"] in keys:
                            e.update(state=UNCLEAR, why=tr("s_hand_zurueckgeholt"))
                self._put(go)

    def items(self, *states: str) -> List[dict]:
        """What is kept, oldest first (only these states; read only)."""
        return [e for e in self._doc().get("items") or [] if not states or e["state"] in states]

    def state(self, e: dict) -> str:
        """How it stands, for the page: "tried" only while it is being sent -- left so by a Kontor that ended, it is unclear."""
        return UNCLEAR if e["state"] == TRIED and e["key"] != self.writing else e["state"]

    def find(self, key: str) -> Optional[Tuple[str, str, str]]:
        """This form, if it was queued: (hash of its figures, state -- also "booked", "dropped" --, why)."""
        e = next((e for e in self.items() if e["key"] == key), None)
        if e is not None:
            return e["sig"], self.state(e), e.get("why") or ""
        d = next((d for d in self._doc().get("done") or [] if d[0] == key), None)
        return (d[1], d[2], "") if d is not None else None

    def add(self, key: str, sig: str, entry: dict, category_id: str, txs: Iterable[Tx], now: bool = False) -> bool:
        """Kept, as confirmed now; seen: the bookings alike among txs, those Kontor knows already. False: too many wait. now: it is
        sent right after this (MoneyMoney runs) -- noted before, as start does; txs then with its day as MoneyMoney shows it now."""
        e: Dict[str, Any] = {k: entry[k] for k in FIELDS}
        e.update(date=entry["date"].isoformat(), key=key, sig=sig, state=WAITS, time=datetime.now().isoformat(timespec="seconds"), seen=[])
        if category_id:
            e["category_id"] = category_id
        e["seen"] = sorted({t.id for t in alike(e, txs)})
        with self._guard:
            if not now and len(self.items()) >= MOST:
                return False
            if now:
                e.update(state=TRIED, beside=self._beside(e)); self.writing = key
            self._change(lambda d: d["items"].append(e))
        return True

    def forget(self, key: str) -> None:
        """Not sent after all, nothing waits: the same form may be sent again."""
        with self._guard:
            self._change(lambda d: d.__setitem__("items", [e for e in d["items"] if e["key"] != key]))
            if self.writing == key:
                self.writing = None

    def _beside(self, e: dict) -> List[str]:
        """The others alike there are as this one is sent: confirmed besides it, so both are meant (settle)."""
        return [x["key"] for x in self.items(WAITS, TRIED, UNCLEAR) if x["key"] != e["key"] and same_slot(x, e["account"], date.fromisoformat(e["date"]), e["amount"])]

    def start(self, key: str) -> bool:
        """About to be sent: noted before (a stop from here on leaves it unclear, never sent twice). False: withdrawn meanwhile."""
        with self._guard:
            self.check()
            e = next((e for e in self.items(WAITS) if e["key"] == key), None)
            if e is None:
                return False
            beside = self._beside(e)

            def go(d: dict) -> None:
                for x in d["items"]:
                    if x["key"] == key:
                        x.update(state=TRIED, beside=beside)
            self._change(go)
            self.writing = key
            return True

    def mark(self, key: str, state: str, why: str = "", sent: bool = False) -> None:
        """sent: MoneyMoney was asked to book it and said it is closed or locked -- waiting again, looked at more closely then."""
        def go(d: dict) -> None:
            for e in d["items"]:
                if e["key"] == key:
                    e["state"] = state
                    if sent:
                        e["sent"] = True
                    e.pop("why", None)
                    if why:
                        e["why"] = why
        with self._guard:
            self._change(go)
            if self.writing == key:
                self.writing = None

    def _done(self, keys: Iterable[str], how: str, late: bool = False) -> None:
        """late: MoneyMoney showed it only after an unclear answer -- what it was is kept with it (found)."""
        keys = set(keys)
        told = [{k: e[k] for k in FIELDS} for e in self.items() if e["key"] in keys] if how == "booked" and self.on_booked is not None else []

        def go(d: dict) -> None:
            d["done"] += [[e["key"], e["sig"], how] + ([{k: e[k] for k in FIELDS}] if late else []) for e in d["items"] if e["key"] in keys]
            d["items"] = [e for e in d["items"] if e["key"] not in keys]
        self._change(go)
        for e in told:
            self.on_booked(e)

    def booked(self, key: str) -> None:
        """In MoneyMoney: it waits no more."""
        with self._guard:
            self._done([key], "booked")
            if self.writing == key:
                self.writing = None

    def drop(self, keys: Iterable[str]) -> Tuple[int, int, int]:
        """Verwerfen: (dropped, being sent right now -- those stay, not there any more)."""
        with self._guard:
            keys = list(dict.fromkeys(keys))
            there = {e["key"] for e in self.items()}
            go = [k for k in keys if k in there and k != self.writing]
            if go:
                self._done(go, "dropped")
            return len(go), sum(1 for k in keys if k == self.writing), sum(1 for k in keys if k not in there)

    def others(self, key: str, uuid: str, day: date, amount: float) -> bool:
        """Does another one like this wait (the same account, day and amount)?"""
        return any(e["key"] != key and same_slot(e, uuid, day, amount) for e in self.items(WAITS, TRIED, UNCLEAR))

    def know(self, uuid: str, day: date, amount: float, ids: Iterable[int], keys: Optional[Iterable[str]] = None) -> None:
        """Kontor itself made these (another booking by hand like one that waits): not taken for the one that waits (keys: of those that
        wait only these)."""
        ids, only = set(ids), None if keys is None else set(keys)

        def go(d: dict) -> None:
            for e in d["items"]:
                if same_slot(e, uuid, day, amount) and (only is None or e["state"] != WAITS or e["key"] in only):
                    e["seen"] = sorted(set(e.get("seen") or ()) | ids)
        if ids:
            with self._guard:
                self._change(go)

    def stopped(self) -> set:
        """Before a round (one at a time, so nothing is being sent now): left "tried" by a Kontor that ended while it was sent --
        whether MoneyMoney booked it is open. Their accounts."""
        with self._guard:
            self.writing, left = None, self.items(TRIED)
            for e in left:
                self.mark(e["key"], UNCLEAR)
        return {e["account"] for e in left}

    def found(self, uuid: str, day: date, amount: float) -> str:
        """Was one like this unclear and is in MoneyMoney after all? Its name, once: typed in again it may be the same once more, sent
        again after that it is a second one. "" else."""
        with self._guard:
            like = [d for d in self._doc().get("done") or [] if len(d) > 3 and same_slot(d[3], uuid, day, amount)]
            keys = {d[0] for d in like}

            def go(d: dict) -> None:
                d["done"] = [x[:3] if x[0] in keys else x for x in d["done"]]
            if like:
                self._change(go)
            return (like[-1][3]["name"] or like[-1][3]["purpose"] or "–") if like else ""

    def settle(self, txs: Iterable[Tx]) -> None:
        """The unclear ones MoneyMoney shows by now (txs: as read), word for word: booked after all. Those that waited beside one as it
        was sent are meant as well; one typed in after it may be the same once more: that one is not booked beside it (found)."""
        taken, txs = set(), list(txs)
        with self._guard:
            for e in self.items(UNCLEAR):
                t = next((t for t in alike(e, txs) if typed(e, t) and t.id not in taken), None)
                if t is not None:
                    taken.add(t.id)
                    self._done([e["key"]], "booked", late=True)
                    self.know(e["account"], t.booking_date, t.amount, [t.id], e.get("beside") or ())
