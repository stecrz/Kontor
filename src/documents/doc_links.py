"""An investment's documents on this Mac: single files the user linked to a property or another investment -- at the Mac by
its path, from an added iPhone a file it has itself, the same one found here (find_same) -- (/api/properties,
/api/investments: "doc_add"; the files stay where they are, no folder of them is linked -- the folders on the
Mac may change, Kontor does not depend on them). Kontor hands out a linked file to look at, nothing more: no file is written,
moved or removed.

What is handed out (file_ok): a file where it really is (links followed: the link and where it leads) below the home folder or
on a drive under /Volumes, nothing hidden on the way, not Kontor's data folder or anything in it, not ~/Library -- but the
cloud folders there (iCloud Drive, Dropbox, OneDrive ...) --, no Library of another Mac's copy nor a backup (SHUT); a document
type of FILE_EXT, at most MAX_FILE; read as the file checked (read). Every request checks all of it anew: a
file set at the Mac by other means (the settings sent whole) gets no more than one linked here.

A file moved or renamed on the Mac (in Finder, or on the iPhone in iCloud Drive) is found again when Kontor looks for it
(locate: when the documents are shown, when one is opened) -- nothing runs in the background. As an alias in Finder does: by
its file ID on its volume (the file itself, wherever it lies now: with the same creation date, an ID used anew is no other
file), else at its path (an app that saves a new file in its place), else Spotlight's index of the home folder (iCloud Drive
in it) by the same content (SHA-256) or the same name and creation date (a copy put elsewhere, the old one gone). A file put on
another drive is not found again. What is found is handed out only as file_ok says."""
from __future__ import annotations

import fcntl
import hashlib
import os
import re
import stat
import subprocess
import sys
import unicodedata
from typing import Dict, List, Optional, Tuple

FOLD_CASE = sys.platform == "darwin"      # macOS: names differing only in case are the same file
# the document types handed out: shown in the page where the browser shows them itself (VIEW), else saved; every other file
# is only opened at the Mac (in its app)
FILE_EXT = {".pdf", ".png", ".jpg", ".jpeg", ".gif", ".webp", ".heic", ".tif", ".tiff", ".txt", ".csv", ".rtf", ".xlsx", ".xls",
            ".docx", ".doc", ".pptx", ".odt", ".ods", ".eml", ".msg", ".zip"}
VIEW = {".pdf": "application/pdf", ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".gif": "image/gif",
        ".webp": "image/webp", ".heic": "image/heic"}
MAX_FILE = 60 * 1024 * 1024
CLOUD = ("Mobile Documents", "CloudStorage")
# folders never handed out of (case ignored): a Library -- its mail, messages, the data of its apps -- also in a copy of a Mac
# (a backup drive, a clone), and the backups themselves
SHUT_NAMES = {"library", "backups.backupdb"}
SHUT_ENDS = (".backup", ".previous", ".backupbundle", ".sparsebundle")
DATALESS = 0x40000000                     # macOS: a file whose content is still in iCloud (SF_DATALESS) -- read, it is loaded
FOUND_MAX = 40                            # files Spotlight names that are looked at, at most (each perhaps read: the same content?)
SAME_READ = 5                             # ... of them read for a file an iPhone brings (find_same), at most
SHA = re.compile(r"[0-9a-f]{64}")
SAME = ("vol", "ino", "birth", "size")    # what a document keeps of its file to find it again (identity), with "sha" its content


def _folded(full: str) -> str:
    """A path already followed, as the file system compares it: on macOS case folded and the data volume's second name
    (/System/Volumes/Data/...) taken off."""
    if FOLD_CASE:
        if full.startswith("/System/Volumes/Data/"):
            full = full[len("/System/Volumes/Data"):]
        full = full.lower()
    return full


def canon(path: str) -> str:
    """A path as the file system sees it, for comparing places: links followed, then _folded."""
    return _folded(os.path.realpath(path))


def _below(full: str, root: str) -> bool:
    return full.startswith(root.rstrip(os.sep) + os.sep)


def _hidden(full: str) -> bool:
    return any(p.startswith(".") for p in full.split(os.sep) if p)


def _shut(full: str) -> bool:
    """A Library or a backup on the way (see SHUT_NAMES)?"""
    return any(p.casefold() in SHUT_NAMES or p.casefold().endswith(SHUT_ENDS) for p in full.split(os.sep) if p)


def _place_ok(full: str, data_dir: str) -> bool:
    """A place (as canon gives it) a linked file may be handed out of: see above."""
    full = full.rstrip(os.sep) or os.sep
    if _hidden(full):
        return False
    data = canon(data_dir)
    if full == data or _below(full, data):
        return False
    home, lib = canon(os.path.expanduser("~")), canon(os.path.expanduser("~/Library"))
    if full == lib or _below(full, lib):
        return any(_below(full, canon(os.path.join(lib, c))) for c in CLOUD)
    if _shut(full):
        return False
    vol = "/volumes" if FOLD_CASE else "/Volumes"
    return _below(full, home) or (_below(full, vol) and bool(full[len(vol) + 1:].strip(os.sep)))


def file_ok(path: str, data_dir: str) -> Optional[str]:
    """A linked file: its full path -- where it really is (links followed) -- if it may be handed out (see above: the place, a
    document type of FILE_EXT -- the link's and its file's --, at most MAX_FILE), else None."""
    if not isinstance(path, str) or not path or "\x00" in path or not os.path.isabs(os.path.expanduser(path)):
        return None
    try:
        p = os.path.expanduser(path)
        real = os.path.realpath(p)
        if os.path.splitext(p)[1].lower() not in FILE_EXT or os.path.splitext(real)[1].lower() not in FILE_EXT or not os.path.isfile(real) \
                or not _place_ok(_folded(real), data_dir):
            return None
        return real if os.path.getsize(real) <= MAX_FILE else None
    except (OSError, ValueError):                         # (gone meanwhile: none -- never an error that names it)
        return None


def read(full: str) -> Optional[bytes]:
    """A file file_ok gave, read as the file checked: a regular file, not a link or a pipe -- and still that file when opened
    (another one put there meanwhile, a link: none) --, at most MAX_FILE; else None (also when it cannot be read: gone
    meanwhile, no right to it; nothing logged)."""
    try:
        before = os.lstat(full)
        if not stat.S_ISREG(before.st_mode) or before.st_size > MAX_FILE:
            return None
        with open(full, "rb") as f:
            st = os.fstat(f.fileno())
            if (st.st_dev, st.st_ino) != (before.st_dev, before.st_ino) or not stat.S_ISREG(st.st_mode):
                return None
            data = f.read(MAX_FILE + 1)
        return data if len(data) <= MAX_FILE else None
    except OSError:
        return None


def content_type(full: str) -> Tuple[str, str]:
    """(type, "inline" | "attachment") of a file handed out: shown in the page only what the browser shows itself (PDF, pictures
    but SVG); every other file to save."""
    ext = os.path.splitext(full)[1].lower()
    if ext in VIEW:
        return VIEW[ext], "inline"
    return "application/octet-stream", "attachment"


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _volume(full: str) -> str:
    """The topmost folder of a path on the same volume (/Users for the home folder, /Volumes/<drive> for a drive): where its
    volume is found again after a restart, whatever number the system gives it then."""
    dev, top = os.stat(full).st_dev, os.path.dirname(full)
    while True:
        up = os.path.dirname(top)
        if up == top or os.stat(up).st_dev != dev:
            return top
        top = up


def identity(full: str) -> Dict[str, object]:
    """What a document keeps of its file (SAME) to find it again when it was moved or renamed: its volume, file ID, creation
    date, size."""
    st = os.stat(full)
    return {"vol": _volume(full), "ino": st.st_ino, "birth": getattr(st, "st_birthtime", None), "size": st.st_size}


def dataless(full: str) -> bool:
    """A file of iCloud Drive not loaded onto this Mac (read, it would be loaded first)."""
    try:
        return bool(getattr(os.stat(full), "st_flags", 0) & DATALESS)
    except OSError:
        return False


def _by_id(vol: str, ino: int) -> Optional[str]:
    """Where a file is now, by its file ID on its volume (macOS: /.vol/<volume>/<ID> -- what an alias in Finder goes by); None
    elsewhere, or when there is no such file any more."""
    if sys.platform != "darwin" or not isinstance(ino, int) or isinstance(ino, bool) or ino <= 0 or not isinstance(vol, str) or not vol:
        return None
    try:
        at = "/.vol/%d/%d" % (os.stat(vol).st_dev, ino)
        if not stat.S_ISREG(os.stat(at).st_mode):                 # (an ID keeps its kind: no pipe opened, nothing waited for)
            return None
        with open(at, "rb") as f:
            got = fcntl.fcntl(f.fileno(), fcntl.F_GETPATH, bytes(1024))
    except (OSError, ValueError, AttributeError, OverflowError):
        return None
    p = os.fsdecode(got.split(b"\0", 1)[0])
    return p if os.path.isabs(p) and not p.startswith("/.vol/") else None


def spotlight(name: Optional[str], size: Optional[int]) -> List[str]:
    """Files in the home folder that Spotlight's index (macOS keeps it anyway) knows by this name or this size -- at most
    FOUND_MAX; [] elsewhere, or without an answer within seconds. Only mdfind, only these two values: the name a file's name
    (no folder, nothing that could end or leave the query), the size a number."""
    terms = []
    if isinstance(size, int) and not isinstance(size, bool) and 0 < size <= MAX_FILE:
        terms.append("kMDItemFSSize == %d" % size)
    if isinstance(name, str) and name and len(name) <= 255 and "/" not in name and not any(ord(c) < 32 for c in name):
        terms.append('kMDItemFSName == "%s"cd' % name.replace("\\", "\\\\").replace('"', '\\"').replace("*", "\\*"))
    if sys.platform != "darwin" or not terms:
        return []
    try:
        r = subprocess.run(["/usr/bin/mdfind", "-0", "-onlyin", os.path.expanduser("~"), " || ".join(terms)], capture_output=True, timeout=15)
    except (OSError, subprocess.TimeoutExpired):
        return []
    return [os.fsdecode(x) for x in r.stdout.split(b"\0") if x.startswith(b"/")][:FOUND_MAX]


def _name(name: str) -> str:
    """A file's name as two systems may write it: case and the way letters with marks are stored (é in one sign or two) aside."""
    return unicodedata.normalize("NFC", name).casefold()


def name_ok(name) -> bool:
    """A file's name as an iPhone gives it: no folder, nothing hidden, a document type of FILE_EXT."""
    return isinstance(name, str) and 0 < len(name) <= 255 and "/" not in name and not name.startswith(".") \
        and not any(ord(c) < 32 for c in name) and os.path.splitext(name)[1].lower() in FILE_EXT


def find_same(name, size, sha, data_dir: str) -> Optional[str]:
    """A file of this Mac with exactly the content an iPhone has -- it shows its name, size and SHA-256 (in iCloud Drive both
    hold the same file): where it lies, if it may be handed out (file_ok); else None. Spotlight is asked for this name only;
    of the files of this name and size at most SAME_READ are read -- those on this Mac first, of those still in iCloud one
    at most (loaded for it). Only a file of this very content is linked: the iPhone learns nothing of the Mac's files but
    where this one lies."""
    if not name_ok(name) or not isinstance(size, int) or isinstance(size, bool) or not 0 < size <= MAX_FILE \
            or not isinstance(sha, str) or not SHA.fullmatch(sha):
        return None
    here, cloud = [], []
    for cand in spotlight(name, None):
        if _name(os.path.basename(cand)) != _name(name):
            continue
        full = file_ok(cand, data_dir)
        try:
            if not full or full in here or full in cloud or os.path.getsize(full) != size:
                continue
            (cloud if dataless(full) else here).append(full)
        except OSError:
            continue
    for full in (here + cloud[:1])[:SAME_READ]:
        data = read(full)
        if data is not None and digest(data) == sha:
            return full
    return None


def _same_file(full: str, doc: dict) -> bool:
    """The file a document was linked to, found by its ID: the same creation date (an ID given anew is another file) -- where
    none is known (another system, a drive without it), the same content; with neither kept, never."""
    try:
        st = os.stat(full)
    except OSError:
        return False
    birth, now = doc.get("birth"), getattr(st, "st_birthtime", None)
    if isinstance(birth, (int, float)) and now is not None:
        return float(birth) == float(now)
    if isinstance(doc.get("sha"), str):
        data = None if dataless(full) else read(full)
        return data is not None and digest(data) == doc["sha"]
    return False                                           # (nothing to tell it from another file: never by its ID)


def _same_content(full: str, doc: dict) -> bool:
    """A file Spotlight named for a document: the same content (SHA-256), or the same name and creation date."""
    try:
        st = os.stat(full)
    except OSError:
        return False
    birth, now = doc.get("birth"), getattr(st, "st_birthtime", None)
    if isinstance(birth, (int, float)) and now is not None and float(birth) == float(now) \
            and _name(os.path.basename(full)) == _name(os.path.basename(str(doc.get("path") or ""))):
        return True
    sha = doc.get("sha")
    if not isinstance(sha, str) or st.st_size != doc.get("size") or dataless(full):
        return False
    data = read(full)
    return data is not None and digest(data) == sha


def locate(doc: dict, data_dir: str, search: bool = True) -> Tuple[Optional[str], Dict[str, object]]:
    """Where a linked document's file is now, if it may be handed out (file_ok), and what of the document to change: its new
    path and identity (SAME) when it was moved, renamed or saved anew. By its file ID first (the file itself, wherever it
    lies now), then at its path, then -- search -- by Spotlight (see above). (None, {}) when it is nowhere."""
    path = os.path.expanduser(str(doc.get("path") or ""))
    at_path = file_ok(path, data_dir)
    try:
        st = os.stat(at_path) if at_path else None
        same_here = st is not None and st.st_ino == doc.get("ino") and st.st_dev == os.stat(str(doc.get("vol") or "/")).st_dev
    except OSError:
        same_here = False
    found = at_path if same_here or (at_path and os.path.islink(path)) else None          # (a link linked: where it points now)
    if found is None and doc.get("ino"):
        moved = _by_id(str(doc.get("vol") or ""), doc.get("ino"))
        moved = file_ok(moved, data_dir) if moved else None
        found = moved if moved and _same_file(moved, doc) else None
    if found is None:
        found = at_path
    if found is None and search and (isinstance(doc.get("sha"), str) or isinstance(doc.get("birth"), (int, float))):
        name = os.path.basename(path)
        for cand in spotlight(name, doc.get("size") if isinstance(doc.get("sha"), str) else None):
            full = file_ok(cand, data_dir)
            if full and _same_content(full, doc):
                found = full
                break
    if found is None:
        return None, {}
    try:
        change = {k: v for k, v in identity(found).items() if doc.get(k) != v}
    except OSError:                                        # (gone meanwhile)
        return None, {}
    if os.path.realpath(path) != found:
        change["path"] = found
    if (not isinstance(doc.get("sha"), str) or {"ino", "size", "birth"} & set(change)) and not dataless(found):
        data = read(found)                                  # (another file, another size: its content as it is now)
        if data is not None and digest(data) != doc.get("sha"):
            change["sha"] = digest(data)
    return found, change
