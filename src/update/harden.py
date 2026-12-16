"""Apple's Hardened Runtime for Kontor's programs on the Mac: no other program of yours may attach to them, read their memory
(the data key, your data) or slip code into them -- not even while Kontor is locked and the assistant finishes an answer.

What it guards: the running programs. The encryption guards the files, the sign-in the way in through the service; the memory
of the running Kontor only this. What it does not guard: a program that changes Kontor's files before it starts, or one with
an administrator's rights.

How: every program Kontor runs of its own -- its own Python, the model server llama-server, the Touch ID helper, the password
window for balances, the receipt reader, Kontor's app -- is signed on this Mac ("ad hoc", as before) with the option `runtime`
and only the exceptions it really needs: tried in a fixed order, fewest first (STEPS), and kept only once the program passes
its own check signed that way (climb). Never one that lets another program in (NEVER) -- com.apple.security.get-task-allow
above all. A program that passes no step keeps the signature it had and Kontor says why: a program from the internet (Python,
llama.cpp) is never changed itself, its hardened twin lies beside it (TWIN) and is the one run once it passed; a helper Kontor
builds itself goes back to the plain signature it always had (plain).

This part starts nothing but Apple's codesign (a fixed path), reads nothing of your data and connects nowhere.
"""
from __future__ import annotations

import fcntl
import hashlib
import json
import logging
import os
import plistlib
import re
import shutil
import subprocess
import sys
import tempfile
import threading
from datetime import datetime
from typing import Callable, Dict, List, Optional, Sequence, Tuple

log = logging.getLogger("kontor.harden")

CODESIGN = "/usr/bin/codesign"
SECONDS = 120
RUNTIME = 0x10000                      # the flag of the Hardened Runtime in a signature (codesign -d: "flags=0x10002(adhoc,runtime)")
# the exceptions Kontor may ask for, by its own short names -- nothing else ever goes into a signature
ENTITLEMENTS = {"library": "com.apple.security.cs.disable-library-validation",       # libraries not signed by Apple (llama.cpp's, Python's own)
                "jit": "com.apple.security.cs.allow-jit",                            # code made while it runs, in Apple's guarded way
                "memory": "com.apple.security.cs.allow-unsigned-executable-memory",  # ... in the older way (libffi)
                "microphone": "com.apple.security.device.audio-input"}               # the app's dictation (not an exception: what it may use)
# ... and what Kontor never asks for: each would let another program attach, change it or steer what it loads
NEVER = frozenset(("com.apple.security.get-task-allow", "com.apple.security.cs.debugger", "com.apple.security.cs.allow-dyld-environment-variables",
                   "com.apple.security.cs.disable-executable-page-protection"))
PARTS = ("python", "llama", "app", "touchid", "history", "receipts")
NEEDS: Dict[str, Tuple[str, ...]] = {"app": ("microphone",)}      # what a part needs to do its work at all, at every step
# the steps tried, in this order: the first that passes the part's check is kept (none: the signature it had)
STEPS: Dict[str, Tuple[Tuple[str, ...], ...]] = {
    "python": ((), ("library",), ("library", "jit"), ("library", "memory")),
    "llama": ((), ("library",), ("library", "jit"), ("library", "memory")),
    "app": ((),), "touchid": ((),), "history": ((),), "receipts": ((),)}
TWIN = "-hardened"                     # a downloaded program's hardened twin: beside it, under its name and this (pyboot.HARD the same)
NEW = ".new"                           # ... while it is made and tried
PROGRAM = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))      # the program folder (this file: src/update/)
NOTE = ".hardened.json"                # in the program folder: what came of it for the helpers Kontor builds (app, touchid, history, receipts)
WHYS = ("check", "sign", "start", "restart", "pending", "mac", "none", "apple")
_lock = threading.Lock()
_seen: Dict[Tuple, dict] = {}          # info() by (path, inode, size, time): a signature read once until the file changes


def mac() -> bool:
    """At the Mac: only there is anything hardened (what decides whether to try it -- codesign itself is never run elsewhere)."""
    return sys.platform == "darwin"


def keys_for(part: str, step: Sequence[str]) -> Tuple[str, ...]:
    """The exceptions of one step of a part: what it always needs, then the step's."""
    out: List[str] = []
    for k in tuple(NEEDS.get(part, ())) + tuple(step):
        if k not in ENTITLEMENTS:
            raise ValueError("not an exception Kontor asks for: %s" % str(k)[:40])
        if k not in out:
            out.append(k)
    return tuple(out)


def recipe(part: str) -> str:
    """What this version of Kontor wants of a part's signature, in a few letters: another one is signed anew."""
    raw = json.dumps([part, [keys_for(part, s) for s in STEPS[part]], sorted(ENTITLEMENTS.items()), sorted(NEVER)])
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:12]


def entitlements(keys: Sequence[str]) -> bytes:
    """The entitlements of a signature with these exceptions -- only from ENTITLEMENTS, never one of NEVER."""
    names = {ENTITLEMENTS[k]: True for k in keys}          # (KeyError: not one Kontor asks for)
    if set(names) & NEVER:
        raise ValueError("never")
    return plistlib.dumps(names, fmt=plistlib.FMT_XML)


def _inside(path: str, folder: str) -> bool:
    return path.startswith(folder.rstrip(os.sep) + os.sep)


def _program(path: str) -> bool:
    """A program file or an app's folder of Kontor's own -- never a link, never another's: in the program folder (PROGRAM),
    in a folder of Kontor's in the system's temporary folder (kontor-..., the helper just built), or a twin being made (a copy
    Kontor just made, <program>-hardened.new: llama-server's in the data folder)."""
    if not isinstance(path, str) or not os.path.isabs(path) or os.path.islink(path) or not (os.path.isfile(path) or os.path.isdir(path)):
        return False
    real, tmp = os.path.realpath(path), os.path.realpath(tempfile.gettempdir())
    if real.endswith(TWIN + NEW) and os.path.isfile(real):
        return True
    return _inside(real, os.path.realpath(PROGRAM)) or (_inside(real, tmp) and os.path.relpath(real, tmp).startswith("kontor-"))


def _readable(path: str) -> bool:
    """A program whose signature info() may read: one of Kontor's own (_program), or a finished twin (<program>-hardened)
    wherever Kontor keeps it -- llama-server's lies in the data folder. Only read (codesign -d), never signed: sign() and
    plain() take only _program."""
    if _program(path):
        return True
    return (isinstance(path, str) and os.path.isabs(path) and not os.path.islink(path) and os.path.isfile(path)
            and os.path.realpath(path).endswith(TWIN))


def sign(path: str, keys: Sequence[str]) -> str:
    """Signs a program (a file, or an app as a whole) on this Mac with the Hardened Runtime and these exceptions -- "" when it
    is signed, else why not."""
    if sys.platform != "darwin":
        return "not macOS"
    if not _program(path):
        return "no program"
    try:
        data = entitlements(keys)
    except (KeyError, ValueError) as e:
        return "not allowed: %s" % str(e)[:60]
    folder = tempfile.mkdtemp(prefix="kontor-sign-")              # (only this user's: 0700)
    ent = os.path.join(folder, "entitlements.plist")
    try:
        with open(ent, "wb") as f:
            f.write(data)
        r = subprocess.run([CODESIGN, "--force", "--options", "runtime", "--entitlements", ent, "--sign", "-", path],
                           capture_output=True, text=True, timeout=SECONDS)
        return "" if r.returncode == 0 else ((r.stderr or r.stdout or "").strip() or "exit %d" % r.returncode)[-300:]
    except (OSError, subprocess.TimeoutExpired) as e:
        return (str(e) or type(e).__name__)[:300]
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def plain(path: str) -> str:
    """The signature Kontor gave its own helpers before: ad hoc, nothing more -- "" when done, else why not."""
    if sys.platform != "darwin":
        return "not macOS"
    if not _program(path):
        return "no program"
    try:
        r = subprocess.run([CODESIGN, "--force", "--sign", "-", path], capture_output=True, text=True, timeout=SECONDS)
        return "" if r.returncode == 0 else ((r.stderr or r.stdout or "").strip() or "exit %d" % r.returncode)[-300:]
    except (OSError, subprocess.TimeoutExpired) as e:
        return (str(e) or type(e).__name__)[:300]


def climb(part: str, sign_with: Callable[[Tuple[str, ...]], str], check: Callable[[], str]) -> dict:
    """Tries the steps of a part in order, fewest exceptions first: signs with them (sign_with: "" = signed) and checks
    (check: "" = it works signed so) -- the first that works is kept. {"ok": True, "keys"} or {"ok": False, "why": "sign" |
    "check", "detail"}; both with "recipe" and "at"."""
    why, detail = "check", ""
    for step in STEPS[part]:
        keys = keys_for(part, step)
        err = sign_with(keys)
        if err:
            why, detail = "sign", err
            continue
        try:
            err = check()
        except Exception as e:          # whatever it is: this step does not work
            err = "%s: %s" % (type(e).__name__, e)
        if not err:
            return {"ok": True, "keys": list(keys), "recipe": recipe(part), "at": _now()}
        why, detail = "check", err
        log.info("Hardened Runtime: %s does not work with %s (%s)", part, ", ".join(keys) or "no exception", str(err)[:200])
    return {"ok": False, "why": why, "detail": str(detail)[:300], "recipe": recipe(part), "at": _now()}


def _now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M")


def info(path: str) -> dict:
    """What the signature of a program says (codesign -d): {"signed", "runtime", "never", "keys"} -- {} when there is no
    such program (_readable) or it cannot be read here. Read once until the file changes."""
    if sys.platform != "darwin" or not _readable(path):
        return {}
    try:
        st = os.stat(path if os.path.isfile(path) else _main(path))
    except OSError:
        return {}
    key = (path, st.st_ino, st.st_size, st.st_mtime_ns)
    with _lock:
        if key in _seen:
            return dict(_seen[key])
    try:
        r = subprocess.run([CODESIGN, "-d", "--verbose=2", "--entitlements", "-", path], capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired):
        return {}
    said = (r.stderr or "") + "\n" + (r.stdout or "")
    m = re.search(r"flags=0x([0-9a-fA-F]+)", said)
    names = set(re.findall(r"com\.apple\.security\.[A-Za-z0-9.\-]+", r.stdout or ""))
    out = {"signed": r.returncode == 0 and "not signed" not in said, "runtime": bool(m and int(m.group(1), 16) & RUNTIME),
           "never": sorted(names & NEVER), "keys": sorted(k for k, v in ENTITLEMENTS.items() if v in names)}
    with _lock:
        if len(_seen) > 64:
            _seen.clear()
        _seen[key] = out
    return dict(out)


def _main(app: str) -> str:
    """The program inside an app's folder (Contents/MacOS/<name>): its time says when the app was signed last."""
    d = os.path.join(app, "Contents", "MacOS")
    try:
        names = sorted(os.listdir(d))
    except OSError:
        return app
    return os.path.join(d, names[0]) if names else app


def hardened(path: str) -> bool:
    """Is this program signed with the Hardened Runtime -- and with nothing that lets another program in?"""
    i = info(path)
    return bool(i.get("signed") and i.get("runtime") and not i.get("never"))


def file_sha(path: str) -> str:
    """The SHA-256 of a program (an app: of its program inside) -- "" when it cannot be read."""
    p = path if os.path.isfile(path) else _main(path)
    h = hashlib.sha256()
    try:
        with open(p, "rb") as f:
            for chunk in iter(lambda: f.read(1 << 20), b""):
                h.update(chunk)
    except OSError:
        return ""
    return h.hexdigest()


# -- what came of it, for the helpers Kontor builds itself (in the program folder) -------------------------------------------
def notes(program_dir: str) -> Dict[str, dict]:
    try:
        with open(os.path.join(program_dir, NOTE), encoding="utf-8") as f:
            d = json.load(f)
        return {k: v for k, v in d.items() if k in PARTS and isinstance(v, dict)} if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def note(program_dir: str, part: str, result: dict) -> None:
    """Keeps what came of a part (in one piece: written beside it, then put in its place)."""
    with _lock:
        try:
            with open(os.path.join(program_dir, NOTE + ".lock"), "a") as held:
                fcntl.flock(held, fcntl.LOCK_EX)         # another of Kontor's processes at the same time (installer, service): one after the other
                d = notes(program_dir)
                d[part] = {k: result[k] for k in ("ok", "keys", "why", "detail", "recipe", "at", "sha") if k in result}
                tmp = os.path.join(program_dir, "%s.%d.tmp" % (NOTE, os.getpid()))
                with open(tmp, "w", encoding="utf-8") as f:
                    json.dump(d, f, ensure_ascii=False, indent=1)
                os.replace(tmp, os.path.join(program_dir, NOTE))
        except OSError as e:
            log.warning("Hardened Runtime: %s not noted (%s)", part, e)


def due(program_dir: str, part: str, path: str) -> bool:
    """A helper Kontor built is to be signed (anew): never done, done for another version of what Kontor wants, or the
    program has changed since (built anew) -- or it is not hardened while it was."""
    n = notes(program_dir).get(part) or {}
    if n.get("recipe") != recipe(part) or n.get("sha") != file_sha(path):
        return True
    return bool(n.get("ok")) and not hardened(path)


def in_place(program_dir: str, part: str, path: str, check: Callable[[], str]) -> dict:
    """A helper Kontor built itself (path: its program or its app), hardened where it lies: the steps of its part tried
    with its check -- none works: back to the plain signature it always had. Noted with the program's SHA-256."""
    out = climb(part, lambda keys: sign(path, keys), check)
    if not out["ok"]:
        back = plain(path)
        log.warning("Hardened Runtime: %s keeps its plain signature (%s: %s)%s", part, out["why"], out.get("detail", "")[:200],
                    " -- and that failed too: %s" % back if back else "")
    else:
        log.info("Hardened Runtime: %s hardened (%s)", part, ", ".join(out["keys"]) or "no exception")
    out["sha"] = file_sha(path)
    note(program_dir, part, out)
    return out


def row(part: str, path: str, result: Optional[dict], present: bool = True, why: str = "", detail: str = "") -> dict:
    """One line for Einstellungen -> Updates: is this part hardened (what its signature says, not what was noted), with
    which exceptions, and if not, why."""
    r = result if isinstance(result, dict) else {}
    if not present:
        return {"part": part, "present": False, "hardened": False, "keys": [], "why": "none", "detail": ""}
    if not mac():
        return {"part": part, "present": True, "hardened": False, "keys": [], "why": "mac", "detail": ""}
    i = info(path) if path else {}
    if i:
        ok = bool(i.get("signed") and i.get("runtime") and not i.get("never"))
        keys = list(i.get("keys") or [])
    else:                                # (no file to read: what was noted)
        ok, keys = bool(r.get("ok")), [k for k in r.get("keys") or [] if k in ENTITLEMENTS]
    w = "" if ok else (why or str(r.get("why") or "pending"))
    return {"part": part, "present": True, "hardened": ok, "keys": keys, "why": w if w in WHYS or not w else "check",
            "detail": "" if ok else str(detail or r.get("detail") or "")[:200]}
