"""The state of safety Kontor points out by itself under "Offen" (reminders "safety"): fixed rules, nothing estimated -- what a
question to the Mac left open is not said.

* tries       wrong sign-ins one after another (as many as lock the sign-in, LEAST), counted apart for this Mac and for other
              devices, until you say on Einstellungen → Zugang that it was you
* filevault   the Mac's disk is not protected with your password (FileVault off; a Mac with Apple's own chip encrypts it all the
              same, but opens it to whoever starts it): Kontor's files are, everything beside them is not
* backup      nothing backs up what stands only in Kontor: Time Machine has no destination or leaves Kontor's folder out, and no
              backup of Kontor's own was made in the last BACKUP_DAYS
* device      an added iPhone that may change things, not used for DEVICE_DAYS: the tick "Ändern" costs nothing to take away

What is kept (safety.json, encrypted like every file of the data folder): the wrong sign-ins (number, last one, from where) and
the day of the last backup. The Mac is asked beside the page (service: App.mac_safety)."""
from __future__ import annotations

import logging
import subprocess
import threading
import time
from datetime import date, datetime, timedelta
from typing import Any, Dict, List, Optional

from storage import StoreError

log = logging.getLogger("kontor")

FILE = "safety.json"
LEAST = 5                                     # wrong sign-ins (auth.Sessions locks an address after as many)
DAY = 86400                                   # ... with less than a day between two of them: more apart they are slips
BACKUP_DAYS, DEVICE_DAYS = 183, 90


class Tries:
    """The wrong sign-ins, a row for this Mac ("mac") and one for other devices ("away"): counted as they come and, from LEAST on,
    kept at once while the data are open. Before the first sign-in nothing can be written: until then they count in memory only."""

    def __init__(self, store: Any) -> None:
        self._store, self._lock = store, threading.RLock()
        self._rows: Dict[str, dict] = {}                 # {"count", "first", "last"}
        self._from: Dict[str, set] = {}                  # where the row's came from, while they are too few to tell
        self._early = {"mac": 0, "away": 0}              # all since the start, until the kept ones are read
        self._kept: Optional[dict] = None                # as they stand in the file (None: not read yet)

    def _read(self) -> None:
        """Once the data are open: the rows kept before go on with what came since the start."""
        if self._kept is not None or not self._store.is_open:
            return
        try:
            kept = (self._store.load(FILE, {}) or {}).get("tries")
        except (OSError, StoreError, AttributeError) as e:
            return log.warning("Wrong sign-ins not read: %s", type(e).__name__)
        self._kept = {}
        for o in self._early:
            k = kept.get(o) if isinstance(kept, dict) else None
            if not isinstance(k, dict) or any(type(k.get(x)) not in (int, float) for x in ("count", "first", "last")) or k["count"] < LEAST:
                continue
            self._kept[o] = dict(k)
            self._rows[o] = {"count": int(k["count"]) + self._early[o], "first": k["first"], "last": max(k["last"], self._rows[o]["last"]) if self._early[o] else k["last"]}

    def _keep(self) -> None:
        """The rows long enough to be told, written where they changed -- a write that fails is made up for with the next one."""
        want = {o: r for o, r in self._rows.items() if r["count"] >= LEAST}
        if self._kept is None or want == self._kept:
            return
        try:
            self._store.update(FILE, lambda d: d.update(tries=want), {})
            self._kept = {o: dict(r) for o, r in want.items()}
        except (OSError, StoreError) as e:                # (never in the way of a sign-in)
            log.warning("Wrong sign-ins not kept: %s", type(e).__name__)

    def wrong(self, remote: str, away: bool, at: Optional[float] = None) -> None:
        """One more. A slip long ago starts no row; a row long enough to be told goes on until it is confirmed."""
        with self._lock:
            self._read()
            o, at = "away" if away else "mac", time.time() if at is None else at
            r = self._rows.get(o)
            if r is None or (r["count"] < LEAST and at - r["last"] >= DAY):
                r, self._from[o] = {"count": 0, "first": at, "last": at}, set()
            self._rows[o] = {"count": r["count"] + 1, "first": r["first"], "last": max(r["last"], at)}
            if self._kept is None:
                self._early[o] += 1
            if self._rows[o]["count"] < LEAST:
                self._from[o].add(remote if away else o)
            self._keep()

    def right(self, remote: str, away: bool) -> None:
        """A right sign-in: a few slips from there before it are forgotten -- those from elsewhere are not its own."""
        with self._lock:
            self._read()
            o = "away" if away else "mac"
            if o in self._rows and self._rows[o]["count"] < LEAST and self._from.get(o, set()) <= {remote if away else o}:
                del self._rows[o]
            self._keep()

    def told(self) -> List[dict]:
        """As the page shows them -- too few are not told."""
        with self._lock:
            self._read()
            return [{"kind": "tries", "away": o == "away", "count": r["count"], "at": r["last"], "last": datetime.fromtimestamp(r["last"]).strftime("%Y-%m-%d %H:%M")}
                    for o, r in sorted(self._rows.items(), reverse=True) if r["count"] >= LEAST]

    def mine(self, away: Any, count: Any, at: Any) -> int:
        """"That was me": those the page showed (so many, the last one then) are told no more -- what came since stays."""
        if type(away) is not bool or type(count) is not int or type(at) not in (int, float) or count < 1:
            raise ValueError("away, count, at")
        with self._lock:
            self._read()
            o = "away" if away else "mac"
            r = self._rows.get(o)
            if r is None or r["count"] < LEAST or at < r["first"]:       # (confirmed elsewhere already: what stands there now is new)
                return 0
            n = min(count, r["count"])
            self._from[o] = {"since"} if away else {o}
            if r["count"] > n:
                self._rows[o] = {"count": r["count"] - n, "first": at + 0.001, "last": r["last"]}
            else:
                del self._rows[o]
            self._keep()
            return n

    def forget(self) -> None:
        """Kontor is set back: nothing counted, nothing kept (the file is gone already)."""
        with self._lock:
            self._rows, self._from, self._early, self._kept = {}, {}, {"mac": 0, "away": 0}, None


def _day(v: Any) -> Optional[date]:
    try:
        return date.fromisoformat(str(v)[:10])
    except ValueError:
        return None


def later(a: Any, b: Any, today: date) -> Optional[str]:
    """The later of two days a backup was made -- never one that is still to come."""
    days = [d for d in (_day(a), _day(b)) if d is not None and d <= today]
    return max(days).isoformat() if days else None


def of_mac(mac: Dict[str, Any], backup: Any, devices: List[dict], today: date) -> List[dict]:
    """What is to tell of this Mac and the iPhones added. mac: filevault ("on", "off", else unknown), time_machine ("excluded",
    "backed_up", "unknown"), destination (True, False, None: unknown); backup: the day of the last one ("2026-12-25", None)."""
    out: List[dict] = []
    if mac.get("filevault") == "off":
        out.append({"kind": "filevault"})
    last, left_out, nowhere = _day(backup), mac.get("time_machine") == "excluded", mac.get("destination") is False
    if (left_out or nowhere) and (last is None or today - last > timedelta(days=BACKUP_DAYS)):
        out.append({"kind": "backup", "last": last.isoformat() if last else None, "why": "nowhere" if nowhere else "left_out"})
    for d in devices:
        seen = _day(d.get("used") or d.get("added"))
        if d.get("changes") and seen is not None and today - seen > timedelta(days=DEVICE_DAYS):
            out.append({"kind": "device", "name": str(d.get("name") or ""), "since": seen.isoformat()})
    return out


def filevault() -> str:
    """Is this Mac's disk encrypted? "on", "off" or "unknown" (fdesetup status: read only, no administrator needed)."""
    try:
        r = subprocess.run(["/usr/bin/fdesetup", "status"], capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.TimeoutExpired):
        return "unknown"
    said = (r.stdout or "").strip()
    return "on" if said.startswith("FileVault is On") else "off" if said.startswith("FileVault is Off.") else "unknown"


def destination() -> Optional[bool]:
    """Does Time Machine know a disk to back up to? None: not known (tmutil destinationinfo: read only)."""
    try:
        r = subprocess.run(["tmutil", "destinationinfo"], capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.TimeoutExpired):
        return None
    said = (r.stdout or "") + (r.stderr or "")
    return False if "No destinations configured" in said else True if r.returncode == 0 and "ID " in said else None
