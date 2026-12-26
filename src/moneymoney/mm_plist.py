"""MoneyMoney's answers (property lists as XML text) read fast: a hundred thousand transactions are a hundred megabytes, and
Python's plistlib takes some 60 microseconds for each of them. Here only what surrounds the transactions goes through plistlib;
a transaction -- a <dict> with nothing but plain values in it -- is read by itself, and one whose text is the same as at the
last read not at all (known). The result is always plistlib's: anything out of the ordinary (a comment, an attribute, a value
that is none) sends the whole answer through plistlib (test_mm_plist compares both).

known: what the last read made of each transaction, by the digest of its text (as_digest) -- in memory only, with the data it
belongs to (Ledger.known). The full read starts with none, so whatever a digest stands for is worked out anew then."""

from __future__ import annotations

import hashlib
import plistlib
import re
import secrets
from datetime import datetime
from typing import Any, Dict, List, Optional

# the inside of a <dict> with plain values only; its pairs (key, kind as its tag says it, text) once it is known to be that
_FLAT = re.compile(r"\s*(?:<key>[^<]*</key>\s*(?:<string>[^<]*</string>|<integer>[^<]*</integer>|<real>[^<]*</real>|<date>[^<]*</date>"
                   r"|<string/>|<true/>|<false/>)\s*)*")
_PAIR = re.compile(r"<key>([^<]*)</key>\s*<([^>]*)>([^<]*)")
_DATE = re.compile(r"(\d{4})-(\d\d)-(\d\d)T(\d\d):(\d\d):(\d\d)Z", re.ASCII)
_HEAD = re.compile(r"""\s*<\?xml version=["']1\.0["'](?: encoding=["'](?:UTF|utf)-8["'])?\?>""")
_ODD = ("<!--", "<![CDATA[", "]]>", "\r")          # (with these the text may mean something else than it seems to)
_BAD = re.compile("[^\t\n\x20-\ud7ff\ue000-\ufffd\U00010000-\U0010ffff]")          # (no characters of XML: plistlib says so)
_REF = re.compile(r"&([^;&]*);?")
_NAMED = {"amp": "&", "lt": "<", "gt": ">", "quot": '"', "apos": "'"}
_NUMBER = re.compile(r"#(?:([0-9]+)|x([0-9A-Fa-f]+))", re.ASCII)


class Row(dict):
    """A transaction as MoneyMoney exports it; mark: the digest of its text, where the caller wants to know it again."""
    __slots__ = ("mark",)


class _Odd(ValueError):
    """Not for here: plistlib reads the whole answer."""


def _ref(m) -> str:
    name = m.group(1)
    if not m.group(0).endswith(";"):
        raise _Odd
    if name in _NAMED:
        return _NAMED[name]
    n = _NUMBER.fullmatch(name)
    c = chr(int(n.group(1)) if n.group(1) else int(n.group(2), 16)) if n else ""
    if not c or (_BAD.match(c) and c != "\r"):
        raise _Odd
    return c


def _text(s: str) -> str:
    return _REF.sub(_ref, s) if "&" in s else s


_DAYS: Dict[str, datetime] = {}          # (a few thousand days for all transactions)


def _day(s: str) -> datetime:
    d = _DAYS.get(s)
    if d is None:
        m = _DATE.fullmatch(s)
        if not m:
            raise _Odd
        if len(_DAYS) > 20000:
            _DAYS.clear()
        d = _DAYS[s] = datetime(*map(int, m.groups()))
    return d


_MADE = {"string": _text, "integer": int, "real": float, "date": _day,
         "string/": lambda s: "", "true/": lambda s: True, "false/": lambda s: False}


def _row(inside: str) -> Row:
    if not _FLAT.fullmatch(inside) or _BAD.search(inside):
        raise _Odd
    row = Row()
    for k, kind, v in _PAIR.findall(inside):
        row[_text(k) if "&" in k else k] = v if kind == "string" and "&" not in v else _MADE[kind](v)
    return row


def as_digest(text: str) -> bytes:
    return hashlib.blake2b(text.encode("utf-8"), digest_size=16).digest()


def loads(text: str, known: Optional[Dict[bytes, Any]] = None) -> Any:
    """The property list in this text. known given: in place of each transaction it knows what it holds for it, any other a
    Row that carries its mark (whoever makes something of it keeps that there)."""
    try:
        return _fast(text, known)
    except Exception:          # (odd, or none at all: plistlib says which)
        return plistlib.loads(text.encode("utf-8"))


def _fast(text: str, known: Optional[Dict[bytes, Any]]) -> Any:
    if not _HEAD.match(text) or any(x in text for x in _ODD):
        raise _Odd
    # The rest (what stands around the transactions) with a place for each run of them, read by plistlib. The place is a
    # string nobody can have written into a purpose: its name is drawn anew each time
    name = "rows-%s-" % secrets.token_hex(16)
    runs: List[List[Any]] = []
    rest: List[str] = []
    parts = text.split("</dict>")
    run: Optional[List[Any]] = None
    for part in parts[:-1]:
        at = part.rfind("<dict>")
        if at < 0:                                       # (the end of one that holds others)
            rest.append(part + "</dict>")
            run = None
            continue
        inside = part[at + 6:]
        if run is None or part[:at].strip(" \t\n"):
            run = []
            rest += (part[:at], "<string>", name, str(len(runs)), "</string>")
            runs.append(run)
        if known is None:
            run.append(_row(inside))
            continue
        mark = as_digest(inside)
        item = known.get(mark)
        if item is None:
            item = _row(inside)
            item.mark = mark
        run.append(item)
    rest.append(parts[-1])
    return _placed(plistlib.loads("".join(rest).encode("utf-8")), name, runs)


def _placed(value: Any, name: str, runs: List[List[Any]]) -> Any:
    if isinstance(value, str):
        if not value.startswith(name):
            return value
        run = runs[int(value[len(name):])]
        if len(run) != 1:
            raise _Odd
        return run[0]
    if isinstance(value, list):
        out: List[Any] = []
        for v in value:
            if isinstance(v, str) and v.startswith(name):
                out += runs[int(v[len(name):])]
            else:
                out.append(_placed(v, name, runs))
        return out
    if isinstance(value, dict):
        return {k: _placed(v, name, runs) for k, v in value.items()}
    return value
