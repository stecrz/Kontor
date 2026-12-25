"""The calendar file (.ics, RFC 5545) of Fristen & Termine: made here as text, from the list's items (deadlines.py) -- no file, no
connection, no clock (the caller says the time). A calendar in iCloud sends what is in it to Apple: so by default an event says
only what kind of date it is; names, your own texts and amounts only when asked for.

Read in again, nothing doubles: an event keeps its UID as long as it is the same matter, whatever day it moves to; SEQUENCE and
DTSTAMP say which file is the newer one. Every date is an event of its own (all day, not "busy")."""
import hashlib
import re
from collections import Counter
from datetime import date, datetime, timedelta
from typing import Callable, Iterable, List

from i18n import tr

LINE = 75                                       # octets of a line at most, without its end (RFC 5545, 3.1)
OWN_WORDS = {"own": "ics_eigener", "event": "dl_event"}          # kinds whose title is the user's own text -> what stands instead
LEFT_OUT = ("cash",)                            # a forecast, no date to keep
_CONTROL = re.compile("[\x00-\x08\x0b-\x1f\x7f-\x9f\u2028\u2029\ufeff]|[\ud800-\udfff]")
_START = datetime(2020, 1, 1)                   # SEQUENCE counts the minutes from here
ONE = ("rate", "loan_end", "index", "lease_end", "invoice")      # one a loan or lease: another month in its key is the same matter, moved


def text(v: str) -> str:
    """A text value: backslash, semicolon, comma and line break escaped, control characters out (3.3.11)."""
    v = _CONTROL.sub("", str(v).replace("\r\n", "\n").replace("\r", "\n"))
    return v.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")


def fold(line: str) -> str:
    """A line in pieces of at most 75 octets, each further one begun with a space -- never within a character."""
    out, part, size = [], "", 0
    for c in line:
        n = len(c.encode("utf-8"))
        if size + n > LINE:
            out.append(part)
            part, size = " ", 1
        part, size = part + c, size + n
    return "\r\n".join(out + [part])


def uid(x: dict, own: str, whole: bool = False) -> str:
    """What makes an event the same one in the next file: its key -- without the day or month where that can move (whole: with it).
    own: this Kontor's own random mark (config "deadlines"), so that no two Kontors in one calendar name an event alike, and
    nobody finds a name by trying ones out."""
    key, year = x["key"], ":" + x["date"][:4]
    if not whole and x["kind"] == "own":                 # (made yearly later: its first day stays the event it was)
        key = "own:%s" % x["own"] + (year if x.get("yearly") and not x.get("first") else "")
    elif not whole and x["kind"] == "event":
        key = key.rpartition(":")[0] + (year if x.get("yearly") else "")
    elif not whole and x["kind"] in ONE:
        tell = ":tell" if key.endswith(":tell") else ""          # (a rent still to be told: another matter than the next raise)
        key = key[:len(key) - len(tell)].rpartition(":")[0] + tell
    return hashlib.sha256(("kontor %s %s" % (own, key)).encode("utf-8")).hexdigest()[:32] + "@kontor"


def wanted(items: Iterable[dict], today: date) -> List[dict]:
    """What goes into the file: still to come, not done."""
    return [x for x in items if not x["done"] and x["kind"] not in LEFT_OUT and date.fromisoformat(x["date"]) >= today]


def calendar(items: List[dict], names: bool, now: datetime, amount: Callable[[float], str], own: str) -> bytes:
    """The file with these items (wanted). names: with the names, your own texts and the sums; now: UTC; amount: how a sum is
    written; own: see uid. A date of which only the month is known stands at the month's end and says that its day is open."""
    stamp = now.strftime("%Y%m%dT%H%M%SZ")
    same = Counter(uid(x, own) for x in items)
    lines: List[str] = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Kontor//Fristen und Termine//DE", "CALSCALE:GREGORIAN"]
    for x in items:
        d = date.fromisoformat(x["date"])
        title = tr(OWN_WORDS[x["kind"]]) if x["kind"] in OWN_WORDS and not names else x["title"]
        title += " " + tr("ics_tag_offen") if x["month_only"] else ""
        more = [x["detail"], "" if x["amount"] is None else amount(x["amount"]) + (" " + tr("dl_je_monat") if x["per_month"] else "")] if names else []
        lines += ["BEGIN:VEVENT", "UID:" + uid(x, own, same[uid(x, own)] > 1),          # (two loans of one name: told apart by their months)
                  "DTSTAMP:" + stamp, "SEQUENCE:%d" % ((now - _START).total_seconds() // 60),
                  "DTSTART;VALUE=DATE:" + d.strftime("%Y%m%d"), "DTEND;VALUE=DATE:" + (d + timedelta(days=1)).strftime("%Y%m%d"),
                  "SUMMARY:" + text(" · ".join(p for p in (title, x["where"] if names else "") if p))]
        if any(more):
            lines.append("DESCRIPTION:" + text("\n".join(p for p in more if p)))
        lines += ["TRANSP:TRANSPARENT", "END:VEVENT"]
    return ("\r\n".join(fold(ln) for ln in lines + ["END:VCALENDAR"]) + "\r\n").encode("utf-8")
