"""The state of safety Kontor points out by itself under "Offen" (reminders "safety"): fixed rules, nothing estimated -- what a
question to the Mac left open is not said.

* tries       wrong sign-ins one after another (as many as lock the sign-in, LEAST), until you say on Einstellungen → Zugang
              that it was you
* filevault   the Mac's disk is not encrypted (FileVault off): Kontor's files are, everything beside them is not
* backup      nothing backs up what stands only in Kontor: Time Machine has no destination or leaves Kontor's folder out, and no
              backup of Kontor's own was made in the last BACKUP_DAYS
* device      an added iPhone that may change things, not used for DEVICE_DAYS: the tick "Ändern" costs nothing to take away

What is kept (safety.json, encrypted like every file of the data folder): the wrong sign-ins (number, last one, from where) and
the day of the last backup. The Mac is asked at most every six hours, beside the page (service: App.mac_safety)."""
from __future__ import annotations

import subprocess
from datetime import date, datetime, timedelta
from typing import Any, Dict, List, Optional, Tuple

FILE = "safety.json"
LEAST = 5                                     # wrong sign-ins (auth.Sessions locks an address after as many)
DAY = 86400                                   # ... with less than a day between two of them: more apart they are slips
BACKUP_DAYS, DEVICE_DAYS = 183, 90


def count_wrong(kept: Any, wrong: List[Tuple[float, bool]]) -> Optional[dict]:
    """The wrong sign-ins kept so far and those since (when, from another device?): {"count", "last", "away"} -- a slip long ago
    starts no row, and a row long enough to be told goes on until it is confirmed."""
    k = dict(kept) if isinstance(kept, dict) and isinstance(kept.get("count"), int) and isinstance(kept.get("last"), (int, float)) else None
    for at, away in sorted(wrong):
        if k is None or (k["count"] < LEAST and at - k["last"] >= DAY):
            k = {"count": 0, "last": at, "away": False}
        k = {"count": k["count"] + 1, "last": max(k["last"], at), "away": bool(k.get("away")) or away}
    return k


def told(k: Optional[dict]) -> Optional[dict]:
    """The wrong sign-ins as the page shows them -- None: too few to tell."""
    if not k or k["count"] < LEAST:
        return None
    return {"kind": "tries", "count": k["count"], "last": datetime.fromtimestamp(k["last"]).strftime("%Y-%m-%d %H:%M"), "away": bool(k.get("away"))}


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
