"""Kontor's own PDFs (letters such as the Dauermietrechnung) -- written here, from nothing but the standard library: A4 pages of
text, lines and figures in Helvetica and Helvetica-Bold, two of the 14 fonts every PDF reader holds (not embedded), in the
WinAnsi encoding (German, the euro sign, typographic quotes and dashes; what it cannot hold stands as "?"). Text flows onto as
many pages as it needs (Flow); the footer of each page can name "page n of m". The same input gives the same bytes (no clock,
no random name): a document can be checked against itself.

The widths of the letters: Adobe's font metrics (AFM) of Helvetica and Helvetica-Bold, as below -- with the notices they ask for."""
from __future__ import annotations

import hashlib
import zlib
from typing import Callable, List, Optional, Sequence, Tuple

# --- widths of the letters 32..255 in WinAnsi (1/1000 of the size) ------------------------------------------------------------
# Taken from Adobe's font metrics Helvetica and Helvetica-Bold (AFM; checked against phvr8a.afm and phvb8a.afm, whose notices
# read: "Copyright (c) 1985, 1987, 1989, 1990 Adobe Systems Incorporated.  All rights reserved.Helvetica is a trademark of
# Linotype AG and/or its subsidiaries." -- the bold one's with "All Rights Reserved."). Modified: arranged by WinAnsi code; the euro sign
# (0x80, not in these files) given the width of a figure (556), the no-break space that of a space, the soft hyphen that of a
# hyphen; codes WinAnsi leaves unused stand at 0.
#
# Adobe Core 35 AFM Files with 314 Glyph Entries - ReadMe
#
# This file and the 35 PostScript(R) AFM files it accompanies may be
# used, copied, and distributed for any purpose and without charge,
# with or without modification, provided that all copyright notices
# are retained; that the AFM files are not distributed without this
# file; that all modifications to this file or any of the AFM files
# are prominently noted in the modified file(s); and that this
# paragraph is not modified. Adobe Systems has no responsibility or
# obligation to support the use of the AFM files.
#
REGULAR = (278, 278, 355, 556, 556, 889, 667, 191, 333, 333, 389, 584, 278, 333, 278, 278, 556, 556, 556, 556, 556, 556, 556, 556,
    556, 556, 278, 278, 584, 584, 584, 556, 1015, 667, 667, 722, 722, 667, 611, 778, 722, 278, 500, 667, 556, 833, 722,
    778, 667, 778, 722, 667, 611, 722, 667, 944, 667, 667, 611, 278, 278, 278, 469, 556, 333, 556, 556, 500, 556, 556,
    278, 556, 556, 222, 222, 500, 222, 833, 556, 556, 556, 556, 333, 500, 278, 556, 500, 722, 500, 500, 500, 334, 260,
    334, 584, 0, 556, 0, 222, 556, 333, 1000, 556, 556, 333, 1000, 667, 333, 1000, 0, 611, 0, 0, 222, 222, 333, 333,
    350, 556, 1000, 333, 1000, 500, 333, 944, 0, 500, 667, 278, 333, 556, 556, 556, 556, 260, 556, 333, 737, 370, 556,
    584, 333, 737, 333, 400, 584, 333, 333, 333, 556, 537, 278, 333, 333, 365, 556, 834, 834, 834, 611, 667, 667, 667,
    667, 667, 667, 1000, 722, 667, 667, 667, 667, 278, 278, 278, 278, 722, 722, 778, 778, 778, 778, 778, 584, 778, 722,
    722, 722, 722, 667, 667, 611, 556, 556, 556, 556, 556, 556, 889, 500, 556, 556, 556, 556, 278, 278, 278, 278, 556,
    556, 556, 556, 556, 556, 556, 584, 611, 556, 556, 556, 556, 500, 556, 500)
BOLD = (278, 333, 474, 556, 556, 889, 722, 238, 333, 333, 389, 584, 278, 333, 278, 278, 556, 556, 556, 556, 556, 556, 556, 556,
    556, 556, 333, 333, 584, 584, 584, 611, 975, 722, 722, 722, 722, 667, 611, 778, 722, 278, 556, 722, 611, 833, 722,
    778, 667, 778, 722, 667, 611, 722, 667, 944, 667, 667, 611, 333, 278, 333, 584, 556, 333, 556, 611, 556, 611, 556,
    333, 611, 611, 278, 278, 556, 278, 889, 611, 611, 611, 611, 389, 556, 333, 611, 556, 778, 556, 556, 500, 389, 280,
    389, 584, 0, 556, 0, 278, 556, 500, 1000, 556, 556, 333, 1000, 667, 333, 1000, 0, 611, 0, 0, 278, 278, 500, 500,
    350, 556, 1000, 333, 1000, 556, 333, 944, 0, 500, 667, 278, 333, 556, 556, 556, 556, 280, 556, 333, 737, 370, 556,
    584, 333, 737, 333, 400, 584, 333, 333, 333, 611, 556, 278, 333, 333, 365, 556, 834, 834, 834, 611, 722, 722, 722,
    722, 722, 722, 1000, 722, 667, 667, 667, 667, 278, 278, 278, 278, 722, 722, 778, 778, 778, 778, 778, 584, 778, 722,
    722, 722, 722, 667, 667, 611, 556, 556, 556, 556, 556, 556, 889, 556, 556, 556, 556, 556, 278, 278, 278, 278, 611,
    611, 611, 611, 611, 611, 611, 584, 611, 611, 611, 611, 611, 556, 611, 556)


PAGE_W, PAGE_H = 595.28, 841.89                 # A4 in points (1/72 inch)
MM = 72 / 25.4
_FONTS = ("F1", "F2")                           # Helvetica, Helvetica-Bold
_SWAP = {"\u2009": " ", "\u202f": " ", "\u00a0": " ", "\u2011": "-", "\u2212": "-", "\u2010": "-", "\t": " ", "\u2002": " ", "\u2003": " "}


def clean(s) -> str:
    """The text as it can stand in the PDF: no control characters (a line break is a space here), the spaces and hyphens of other
    widths as the plain ones, every letter WinAnsi holds -- anything else as "?"."""
    out = []
    for ch in str(s if s is not None else ""):
        ch = _SWAP.get(ch, ch)
        if ch in "\r\n":
            ch = " "
        if ord(ch) < 32 or ord(ch) == 127:
            continue
        try:
            b = ch.encode("cp1252")
        except UnicodeEncodeError:
            ch, b = "?", b"?"
        if b[0] >= 32 and REGULAR[b[0] - 32] == 0:     # (a code WinAnsi leaves unused)
            ch = "?"
        out.append(ch)
    return "".join(out)


def width(s: str, size: float, bold: bool = False) -> float:
    """The width of the text in points (after clean)."""
    w = BOLD if bold else REGULAR
    return sum(w[b - 32] for b in clean(s).encode("cp1252")) * size / 1000.0


def fit(s: str, most: float, size: float, bold: bool = False) -> str:
    """The text on one line of at most `most` points: as it is where it fits, else cut short with "…" (where the room is fixed:
    a footer, the return line)."""
    s = clean(s)
    if width(s, size, bold) <= most + 1e-6:
        return s
    lo, hi = 0, len(s)                                      # the longest start that fits with the ellipsis
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if width(s[:mid].rstrip() + "\u2026", size, bold) <= most + 1e-6:
            lo = mid
        else:
            hi = mid - 1
    return s[:lo].rstrip() + "\u2026" if width("\u2026", size, bold) <= most + 1e-6 else ""


def wrap(s: str, most: float, size: float, bold: bool = False) -> List[str]:
    """The text in lines of at most `most` points: broken between words; a word longer than a line, between its letters.
    Empty text: one empty line."""
    words, lines, cur = clean(s).split(" "), [], ""
    for wd in words:
        trial = (cur + " " + wd) if cur else wd
        if width(trial, size, bold) <= most + 1e-6:
            cur = trial
            continue
        if cur:
            lines.append(cur)
        acc, start = 0.0, 0                                  # (a word longer than a line: as many letters as fit on each, at
        for i, ch in enumerate(wd):                          # least one -- in one pass, so a long one costs no more than its length)
            cw = width(ch, size, bold)
            if i > start and acc + cw > most + 1e-6:
                lines.append(wd[start:i]); start, acc = i, 0.0
            acc += cw
        cur = wd[start:]
    lines.append(cur)
    return lines


def _lit(s: str) -> bytes:
    b = clean(s).encode("cp1252")
    return b"(" + b.replace(b"\\", b"\\\\").replace(b"(", b"\\(").replace(b")", b"\\)") + b")"


def _num(v: float) -> bytes:
    t = ("%.2f" % v).rstrip("0").rstrip(".")
    return (t if t not in ("", "-0") else "0").encode()


class Page:
    """One page: what is drawn on it, in points from its lower left corner."""

    def __init__(self) -> None:
        self.ops: List[bytes] = []
        self.texts: List[Tuple[float, float, str, float, bool]] = []     # (x, y, text, size, bold) -- for the checks

    def text(self, x: float, y: float, s: str, size: float = 10, bold: bool = False, align: str = "left") -> float:
        """A line of text at x (its left edge; with align "right" its right edge, "center" its middle), baseline y. Its width."""
        s = clean(s)
        w = width(s, size, bold)
        x0 = x - w if align == "right" else x - w / 2 if align == "center" else x
        if s:
            self.ops.append(b"BT /%s %s Tf %s %s Td %s Tj ET" % (_FONTS[bold].encode(), _num(size), _num(x0), _num(y), _lit(s)))
            self.texts.append((round(x0, 2), round(y, 2), s, size, bold))
        return w

    def line(self, x1: float, y1: float, x2: float, y2: float, w: float = 0.5, grey: float = 0.0) -> None:
        self.ops.append(b"q %s G %s w %s %s m %s %s l S Q" % (_num(grey), _num(w), _num(x1), _num(y1), _num(x2), _num(y2)))


class Writer:
    """Pages, then the PDF: one document, the fonts once, a page tree, a table of where each object starts."""

    def __init__(self, title: str = "", author: str = "", subject: str = "", created: str = "") -> None:
        self.pages: List[Page] = []
        self.info = {"Title": title, "Author": author, "Subject": subject, "Creator": "Kontor", "Producer": "Kontor"}
        self.created = created                      # "YYYYMMDDHHMMSS" -- given, never the clock: the same input, the same bytes

    def page(self) -> Page:
        p = Page()
        self.pages.append(p)
        return p

    def bytes(self) -> bytes:
        objs: List[bytes] = []

        def add(b: bytes) -> int:
            objs.append(b)
            return len(objs)
        cat, tree = add(b""), add(b"")
        f1 = add(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>")
        f2 = add(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>")
        kids = []
        for p in self.pages or [Page()]:
            raw = b"\n".join(p.ops)
            z = zlib.compress(raw, 9)
            content = add(b"<< /Length %d /Filter /FlateDecode >>\nstream\n" % len(z) + z + b"\nendstream")
            kids.append(add(b"<< /Type /Page /Parent %d 0 R /MediaBox [0 0 %s %s] /Resources << /Font << /F1 %d 0 R /F2 %d 0 R >> >> /Contents %d 0 R >>"
                            % (tree, _num(PAGE_W), _num(PAGE_H), f1, f2, content)))
        objs[cat - 1] = b"<< /Type /Catalog /Pages %d 0 R >>" % tree
        objs[tree - 1] = b"<< /Type /Pages /Kids [%s] /Count %d >>" % (b" ".join(b"%d 0 R" % k for k in kids), len(kids))
        info = {k: v for k, v in self.info.items() if v}
        parts = [b"/%s %s" % (k.encode(), _info_text(v)) for k, v in info.items()]
        if self.created:
            parts.append(b"/CreationDate (D:%s)" % clean(self.created).encode("ascii", "replace")[:14])
        inf = add(b"<< " + b" ".join(parts) + b" >>")
        out = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
        offs = []
        for i, b in enumerate(objs, 1):
            offs.append(len(out))
            out += b"%d 0 obj\n" % i + b + b"\nendobj\n"
        xref = len(out)
        out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objs) + 1)
        out += b"".join(b"%010d 00000 n \n" % o for o in offs)
        ident = hashlib.sha256(bytes(out)).hexdigest()[:32].encode()
        out += b"trailer\n<< /Size %d /Root %d 0 R /Info %d 0 R /ID [<%s> <%s>] >>\nstartxref\n%d\n%%%%EOF\n" % (len(objs) + 1, cat, inf, ident, ident, xref)
        return bytes(out)


def _info_text(s: str) -> bytes:
    """A text of the document's properties (title, author): UTF-16 with its mark, so that any letter stands as it is."""
    raw = b"\xfe\xff" + str(s)[:300].encode("utf-16-be")
    return b"<" + raw.hex().encode() + b">"


class Flow:
    """Text that flows onto as many pages as it needs, between a top and a bottom margin; on each page the header and footer
    drawn by the functions given (the footer knows the page and how many there are)."""

    def __init__(self, w: Writer, left: float = 25 * MM, right: float = 20 * MM, top: float = 25 * MM, bottom: float = 30 * MM,
                 first_top: Optional[float] = None, header: Optional[Callable[[Page, int], None]] = None,
                 footer: Optional[Callable[[Page, int, int], None]] = None) -> None:
        self.w, self.left, self.right, self.top, self.bottom = w, left, PAGE_W - right, top, bottom
        self.header, self.footer = header, footer
        self.pages: List[Page] = []
        self.y = 0.0
        self._new(first_top if first_top is not None else top)

    @property
    def measure(self) -> float:
        return self.right - self.left

    def _new(self, top: Optional[float] = None) -> None:
        p = self.w.page()
        self.pages.append(p)
        if self.header:
            self.header(p, len(self.pages))
        self.y = PAGE_H - (self.top if top is None else top)

    @property
    def page(self) -> Page:
        return self.pages[-1]

    def room(self, need: float) -> None:
        """At least `need` points left on this page -- else on to the next."""
        if self.y - need < self.bottom - 1e-6:
            self._new()

    def space(self, pt: float) -> None:
        self.y -= pt
        if self.y < self.bottom:
            self._new()

    def para(self, s: str, size: float = 10, bold: bool = False, align: str = "left", leading: float = 0.0, after: float = 0.0,
             indent: float = 0.0, keep: bool = False) -> None:
        """A paragraph: lines of at most the measure (less the indent), each on the page it fits on -- with keep, all of them on
        one page where they fit on one."""
        lead = leading or size * 1.3
        lines = wrap(s, self.measure - indent, size, bold)
        if keep:
            self.room(min(len(lines) * lead, PAGE_H - self.top - self.bottom))
        for ln in lines:
            self.room(lead)
            self.y -= lead
            x = self.right if align == "right" else (self.left + self.right) / 2 if align == "center" else self.left + indent
            self.page.text(x, self.y + lead - size, ln, size, bold, align)
        self.y -= after

    def row(self, cells: Sequence[Tuple[str, float, str, bool]], size: float = 10, leading: float = 0.0, rule: float = 0.0,
            after: float = 0.0) -> None:
        """A row of cells (text, width in points, "left"|"right", bold) from the left margin; a cell's text wraps within its
        width. With rule: a line of that thickness above the row."""
        lead = leading or size * 1.3
        wrapped = [wrap(t, max(wd - 4, 1), size, b) for t, wd, _, b in cells]
        need = max(len(x) for x in wrapped) * lead
        self.room(need + (3 if rule else 0))
        if rule:
            self.y -= 2
            self.page.line(self.left, self.y, self.left + sum(c[1] for c in cells), self.y, rule)
            self.y -= 1
        x = self.left
        for (t, wd, al, b), lines in zip(cells, wrapped):
            for i, ln in enumerate(lines):
                yy = self.y - (i + 1) * lead + lead - size
                self.page.text(x + wd if al == "right" else x, yy, ln, size, b, al)
            x += wd
        self.y -= need + after

    def finish(self) -> bytes:
        if self.footer:
            for i, p in enumerate(self.pages, 1):
                self.footer(p, i, len(self.pages))
        return self.w.bytes()
