"""An investment's documents on this Mac: single files the user linked at the Mac to a property or another investment
(/api/properties, /api/investments: "doc_add"; the files stay where they are, no folder of them is linked -- the folders on the
Mac may change, Kontor does not depend on them). Kontor hands out a linked file to look at, nothing more: no file is written,
moved or removed.

What is handed out (file_ok): a file where it really is (links followed: the link and where it leads) below the home folder or
on a drive under /Volumes, nothing hidden on the way, not Kontor's data folder or anything in it, not ~/Library -- but the
cloud folders there (iCloud Drive, Dropbox, OneDrive ...) --, no Library of another Mac's copy nor a backup (SHUT); a document
type of FILE_EXT, at most MAX_FILE; read as the file checked (read). Every request checks all of it anew: a
file set at the Mac by other means (the settings sent whole) gets no more than one linked here."""
from __future__ import annotations

import os
import stat
import sys
from typing import Optional, Tuple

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
    p = os.path.expanduser(path)
    real = os.path.realpath(p)
    if os.path.splitext(p)[1].lower() not in FILE_EXT or os.path.splitext(real)[1].lower() not in FILE_EXT or not os.path.isfile(real) \
            or not _place_ok(_folded(real), data_dir):
        return None
    return real if os.path.getsize(real) <= MAX_FILE else None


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
