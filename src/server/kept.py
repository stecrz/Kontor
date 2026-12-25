"""What the service worked out from its data, kept in its memory while nothing it rests on has changed: a page opened again,
another area, a file made of the page does not work out the same thing anew (service.App.keep).

What it rests on is asked at each use, never told by whoever changes something -- so nothing can be forgotten: the state read
from MoneyMoney (its number, its bookings, the categories put on them, which of them the report paired as transfers), the
settings (which ones, and their whole text), the day, the language,
and for each result the files of the store it reads (Store.stamp: another one with every write). One of them another: the result
is worked out anew; the state, the settings, the day or the language: every result kept goes at once. Asked for before the work
starts, so a change during the work makes the result out of date, never one that stays.

Only in memory, never on the disk, gone with the service and when the program is reset (clear). What get returns is
the one kept: to be read, never changed."""
from __future__ import annotations

import hashlib
import itertools
import json
import threading
from typing import Any, Callable, Dict, Tuple

from storage import plain_copy

MOST = 128                     # results kept at most (an area and a year each: the ones used last)
_numbers = itertools.count(1)
_numbering = threading.Lock()


def number_of(obj: Any) -> int:
    """A number of its own for a state read from MoneyMoney -- never given again, as id() is once the object is gone."""
    if obj is None:
        return 0
    with _numbering:
        return obj.__dict__.setdefault("_number", next(_numbers))


class Same:
    """Equal only to the very same object -- held, so that no other one takes its place in memory: a setting changed and changed
    back while something was worked out reads the same, but it is another one (what was worked out may rest on the one between)."""
    __slots__ = ("obj",)
    __hash__ = None                      # type: ignore[assignment]

    def __init__(self, obj: Any) -> None:
        self.obj = obj

    def __eq__(self, other: Any) -> bool:
        return isinstance(other, Same) and self.obj is other.obj


class Kept:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._base: Any = None                                     # what all of them rest on
        self._got: Dict[Any, Tuple[Any, Any]] = {}                 # name -> (its files' stamps, the result); the one used last at the end
        self._making: Dict[Any, threading.Lock] = {}

    def get(self, name: Any, base: Any, files: Any, make: Callable[[], Any]) -> Any:
        """The result called name (hashable), made anew unless base and files are what it was made from. Asked by several at
        once: made once, the others wait for it."""
        with self._lock:
            making = self._making.setdefault(name, threading.Lock())
        with making:
            with self._lock:
                if base != self._base:
                    self._got.clear()
                self._base = base                                  # (equal ones too: the parts compared next time are these very ones)
                hit = self._got.pop(name, None)
                if hit is not None and hit[0] == files:
                    self._got[name] = hit                          # (to the end: used last)
                    return hit[1]
            val = make()
            with self._lock:
                if base == self._base:                             # (changed meanwhile: this answer still, nothing kept)
                    self._got[name] = (files, val)
                    while len(self._got) > MOST:
                        del self._got[next(iter(self._got))]
            return val

    def clear(self) -> None:
        with self._lock:
            self._got.clear()
            self._base = None


class Results:
    """Results of something that depends on nothing but what it is given (a property's calculation, its register of assets): worked
    out once for the same -- known by its whole content, so a state read anew or a report built anew asks again and gets it, and
    only what changed is worked out. The ones used last, each answer a copy, the reader's own."""

    def __init__(self, most: int) -> None:
        self.most = most
        self._lock = threading.Lock()
        self._got: Dict[bytes, Any] = {}

    def get(self, given: Any, make: Callable[[], Any]) -> Any:
        """What make works out from given (all it reads, as JSON would hold it -- something else in it: not kept)."""
        try:
            key = hashlib.sha256(json.dumps(given).encode()).digest()
        except (TypeError, ValueError):
            return make()
        with self._lock:
            got = self._got.pop(key, None)
            if got is not None:
                self._got[key] = got                               # (to the end: used last)
        if got is None:
            got = make()
            with self._lock:
                self._got[key] = got
                while len(self._got) > self.most:
                    del self._got[next(iter(self._got))]
        return plain_copy(got)

    def clear(self) -> None:
        with self._lock:
            self._got.clear()
