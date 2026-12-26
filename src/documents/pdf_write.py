"""Kontor's own PDFs (letters such as the Dauermietrechnung) -- written here, from nothing but the standard library: A4 pages of
text, lines, rules in colour and a picture (a logo: PNG or JPEG). The font: a TrueType font of this Mac, embedded with the
letters used (pdf_fonts.py: only where the font allows it), every letter it holds as it is and readable again (ToUnicode) --
else Helvetica and Helvetica-Bold, two of the 14 fonts every PDF reader holds (not embedded), in the WinAnsi encoding (German,
the euro sign, typographic quotes and dashes; what it cannot hold stands as "?"). Text flows onto as many pages as it needs
(Flow); the footer of each page can name "page n of m". The same input gives the same bytes (no clock, no random name): a
document can be checked against itself. A file can go along inside (Writer.attach: the invoice as XML) -- the PDF is then PDF/A-3
(ISO 19005-3, level b: everything to show it is in it), with its colours named by a profile written here (_srgb).

The widths of the letters in Helvetica: Adobe's font metrics (AFM) of Helvetica and Helvetica-Bold, as below -- with the notices
they ask for."""
from __future__ import annotations

import hashlib
import re
import struct
import unicodedata
import zlib
from typing import Callable, Dict, List, Optional, Sequence, Tuple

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
_FONTS = ("F1", "F2")                           # the regular face, the bold one
_SWAP = {"\u2009": " ", "\u202f": " ", "\u00a0": " ", "\u2011": "-", "\u2212": "-", "\u2010": "-", "\t": " ", "\u2002": " ", "\u2003": " "}


def _plain(s) -> str:
    """The text without control characters (a line break is a space here), the spaces and hyphens of other widths as the
    plain ones, a letter with its accent as one sign (a file's name from the Mac holds two: ü as u and its dots) -- for any font."""
    out = []
    for ch in unicodedata.normalize("NFC", str(s if s is not None else "")):
        ch = _SWAP.get(ch, ch)
        if ch in "\r\n":
            ch = " "
        if ord(ch) < 32 or ord(ch) == 127 or 0xD800 <= ord(ch) <= 0xDFFF:
            continue
        out.append(ch)
    return "".join(out)


def clean(s) -> str:
    """The text as it can stand in Helvetica (WinAnsi): every letter WinAnsi holds -- anything else as "?"."""
    out = []
    for ch in _plain(s):
        try:
            b = ch.encode("cp1252")
        except UnicodeEncodeError:
            ch, b = "?", b"?"
        if b[0] >= 32 and REGULAR[b[0] - 32] == 0:     # (a code WinAnsi leaves unused)
            ch = "?"
        out.append(ch)
    return "".join(out)


def _lit(s: str) -> bytes:
    b = clean(s).encode("cp1252")
    return b"(" + b.replace(b"\\", b"\\\\").replace(b"(", b"\\(").replace(b")", b"\\)") + b")"


class Base14:
    """Helvetica or Helvetica-Bold: in every PDF reader, not embedded; WinAnsi."""
    embedded = False

    def __init__(self, name: str, widths: Tuple[int, ...]) -> None:
        self.name, self.widths = name, widths

    def clean(self, s) -> str:
        return clean(s)

    def width(self, s: str, size: float) -> float:
        return sum(self.widths[b - 32] for b in clean(s).encode("cp1252")) * size / 1000.0

    def show(self, s: str) -> bytes:
        return _lit(s)


class Embedded:
    """A TrueType face of this Mac (pdf_fonts.TrueType), embedded with the letters used: each letter by its glyph (Identity-H),
    readable again by the map from glyphs to letters (ToUnicode). A letter the font lacks stands as "?" (or not at all)."""
    embedded = True

    def __init__(self, face) -> None:
        self.face, self.name = face, face.name or "Font"
        self.used: Dict[int, str] = {}                  # glyph -> the letter it was used for (the first)
        self._w: Dict[str, float] = {}

    def clean(self, s) -> str:
        q = "?" if self.face.glyph("?") else ""
        return "".join(ch if self.face.glyph(ch) or ch == " " and self.face.glyph(" ") else q for ch in _plain(s))

    def _adv(self, ch: str) -> float:
        w = self._w.get(ch)
        if w is None:
            w = self._w[ch] = self.face.advance(self.face.glyph(ch))
        return w

    def width(self, s: str, size: float) -> float:
        return sum(self._adv(ch) for ch in self.clean(s)) * size / 1000.0

    def show(self, s: str) -> bytes:
        gids = []
        for ch in self.clean(s):
            g = self.face.glyph(ch)
            self.used.setdefault(g, ch)
            gids.append(g)
        return b"<" + "".join("%04X" % g for g in gids).encode() + b">"


HELVETICA = (Base14("Helvetica", REGULAR), Base14("Helvetica-Bold", BOLD))


def embedded(pair) -> Tuple[Embedded, Embedded]:
    """(regular, bold) of a pair of TrueType faces (pdf_fonts.system_pair) -- for one document (each keeps the letters it used)."""
    return Embedded(pair[0]), Embedded(pair[1])


def _font(bold: bool, font) -> object:
    return font if font is not None else HELVETICA[1 if bold else 0]


def width(s: str, size: float, bold: bool = False, font=None) -> float:
    """The width of the text in points (after the font's clean) -- in Helvetica where no font is given."""
    return _font(bold, font).width(s, size)


def fit(s: str, most: float, size: float, bold: bool = False, font=None) -> str:
    """The text on one line of at most `most` points: as it is where it fits, else cut short with "…" (where the room is fixed:
    a footer, the return line)."""
    f = _font(bold, font)
    s = f.clean(s)
    if f.width(s, size) <= most + 1e-6:
        return s
    lo, hi = 0, len(s)                                      # the longest start that fits with the ellipsis
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if f.width(s[:mid].rstrip() + "\u2026", size) <= most + 1e-6:
            lo = mid
        else:
            hi = mid - 1
    return f.clean(s[:lo].rstrip() + "\u2026") if f.width("\u2026", size) <= most + 1e-6 else ""


def wrap(s: str, most: float, size: float, bold: bool = False, font=None) -> List[str]:
    """The text in lines of at most `most` points: broken between words; a word longer than a line, between its letters.
    Empty text: one empty line."""
    f = _font(bold, font)
    words, lines, cur = f.clean(s).split(" "), [], ""
    for wd in words:
        trial = (cur + " " + wd) if cur else wd
        if f.width(trial, size) <= most + 1e-6:
            cur = trial
            continue
        if cur:
            lines.append(cur)
        acc, start = 0.0, 0                                  # (a word longer than a line: as many letters as fit on each, at
        for i, ch in enumerate(wd):                          # least one -- in one pass, so a long one costs no more than its length)
            cw = f.width(ch, size)
            if i > start and acc + cw > most + 1e-6:
                lines.append(wd[start:i]); start, acc = i, 0.0
            acc += cw
        cur = wd[start:]
    lines.append(cur)
    return lines


def _num(v: float) -> bytes:
    t = ("%.2f" % v).rstrip("0").rstrip(".")
    return (t if t not in ("", "-0") else "0").encode()


def _rgb(color) -> bytes:
    """A colour "#rrggbb" (or (r, g, b) of 0..1) as three numbers."""
    if isinstance(color, str):
        h = color.lstrip("#")
        color = tuple(int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4))
    return b" ".join(_num(min(1.0, max(0.0, float(c)))) for c in color)


# -- pictures (a logo): JPEG as it is, PNG read here ------------------------------------------------------------------------
MAX_IMAGE_BYTES = 8 * 1024 * 1024               # a larger file is not read
MAX_SIDE = 6000                                 # pixels on a side


class Image:
    """A picture as the PDF holds it: its size in pixels, colours, the stream and its filter (and the transparency of a PNG as a
    second picture, its soft mask). ValueError: not a PNG or JPEG this can hold (named in the message: "kind", "size",
    "interlaced", "damaged")."""

    def __init__(self, w: int, h: int, space: bytes, bpc: int, data: bytes, filt: bytes, parms: bytes = b"", smask: Optional[bytes] = None,
                 extra: bytes = b"", smask_parms: bytes = b"") -> None:
        self.w, self.h, self.space, self.bpc, self.data, self.filt, self.parms, self.smask, self.extra = w, h, space, bpc, data, filt, parms, smask, extra
        self.smask_parms = smask_parms

    @classmethod
    def read(cls, data: bytes) -> "Image":
        if not isinstance(data, (bytes, bytearray)) or len(data) > MAX_IMAGE_BYTES:
            raise ValueError("size")
        try:
            if data[:8] == b"\x89PNG\r\n\x1a\n":
                return cls._png(bytes(data))
            if data[:3] == b"\xff\xd8\xff":
                return cls._jpeg(bytes(data))
        except (struct.error, IndexError, zlib.error, KeyError):
            raise ValueError("damaged")
        raise ValueError("kind")

    @classmethod
    def _jpeg(cls, d: bytes) -> "Image":
        p, adobe = 2, False
        while p + 4 <= len(d):
            if d[p] != 0xFF:
                raise ValueError("damaged")
            marker = d[p + 1]
            if marker == 0xFF:
                p += 1
                continue
            if marker in (0xD8, 0x01) or 0xD0 <= marker <= 0xD7:
                p += 2
                continue
            length = struct.unpack_from(">H", d, p + 2)[0]
            if marker == 0xEE and d[p + 4:p + 9] == b"Adobe":
                adobe = True
            if marker in (0xC0, 0xC1, 0xC2):
                bits, h, w, n = struct.unpack_from(">BHHB", d, p + 4)
                if bits != 8 or n not in (1, 3, 4):
                    raise ValueError("kind")
                if not (0 < w <= MAX_SIDE and 0 < h <= MAX_SIDE):
                    raise ValueError("size")
                space = {1: b"/DeviceGray", 3: b"/DeviceRGB", 4: b"/DeviceCMYK"}[n]
                return cls(w, h, space, 8, _jpeg_bare(d), b"/DCTDecode", extra=b" /Decode [1 0 1 0 1 0 1 0]" if n == 4 and adobe else b"")
            if 0xC3 <= marker <= 0xCF and marker not in (0xC4, 0xC8, 0xCC):
                raise ValueError("kind")                 # (lossless or arithmetic: not every reader shows it)
            p += 2 + length
        raise ValueError("damaged")

    @classmethod
    def _png(cls, d: bytes) -> "Image":
        p, ihdr, plte, trns, idat = 8, None, b"", None, []
        while p + 8 <= len(d):
            n, kind = struct.unpack_from(">I4s", d, p)
            body = d[p + 8:p + 8 + n]
            if len(body) != n:
                raise ValueError("damaged")
            if kind == b"IHDR":
                ihdr = struct.unpack(">IIBBBBB", body[:13])
            elif kind == b"PLTE":
                plte = body
            elif kind == b"tRNS":
                trns = body
            elif kind == b"IDAT":
                idat.append(body)
            elif kind == b"IEND":
                break
            p += 12 + n
        if not ihdr or not idat:
            raise ValueError("damaged")
        w, h, bits, ctype, _comp, _filt, inter = ihdr
        if not (0 < w <= MAX_SIDE and 0 < h <= MAX_SIDE):
            raise ValueError("size")
        if inter:
            raise ValueError("interlaced")
        chans = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}.get(ctype)
        if chans is None or bits not in ((1, 2, 4, 8, 16) if ctype == 0 else (1, 2, 4, 8) if ctype == 3 else (8, 16)):
            raise ValueError("kind")
        raw = b"".join(idat)
        if ctype in (0, 2, 3) and bits <= 8:
            # as it is: the lines as filtered, undone by the reader (Predictor 15); a palette's transparency over white paper
            parms = b" /DecodeParms << /Predictor 15 /Colors %d /BitsPerComponent %d /Columns %d >>" % (chans, bits, w)
            if ctype == 3:
                if not plte or len(plte) % 3:
                    raise ValueError("damaged")
                pal = bytearray(plte)
                for i, a in enumerate((trns or b"")[:len(pal) // 3]):
                    for k in range(3):
                        pal[3 * i + k] = (pal[3 * i + k] * a + 255 * (255 - a)) // 255
                space = b"[/Indexed /DeviceRGB %d <%s>]" % (len(pal) // 3 - 1, pal.hex().encode())
                return cls(w, h, space, bits, raw, b"/FlateDecode", parms)
            space = b"/DeviceGray" if ctype == 0 else b"/DeviceRGB"
            key = b""
            if trns and len(trns) == 2 * chans:                # (one colour stands for "transparent": masked by its value)
                vals = struct.unpack(">%dH" % chans, trns)
                key = b" /Mask [%s]" % b" ".join(b"%d %d" % (v, v) for v in vals)
            return cls(w, h, space, bits, raw, b"/FlateDecode", parms, extra=key)
        # transparency of its own (or 16 bits): colour and transparency apart, 8 bits each -- still filtered, undone by the
        # reader (Predictor 15): a PNG filter predicts each byte from the same byte of the pixel before and of the one above, so
        # the bytes of each channel (of 16 bits the high one) are lines filtered alike. Line by line, unpacked and packed again
        # as it goes: never more than a few lines in memory, whatever the picture unpacks to (6000 x 6000 in a few seconds)
        bpp = chans * bits // 8
        stride = w * bpp
        n_col = chans - (1 if ctype in (4, 6) else 0)
        z, zc, za = zlib.decompressobj(), zlib.compressobj(6), zlib.compressobj(6)
        colour, alpha, tail, buf, at = [], [], raw, b"", 0
        for _y in range(h):
            if len(buf) - at < stride + 1:
                more = z.decompress(tail, max(stride + 1, 1 << 20))
                tail = z.unconsumed_tail
                buf, at = buf[at:] + more, 0
                if len(buf) < stride + 1:
                    raise ValueError("damaged")
            kind, line = buf[at:at + 1], buf[at + 1:at + 1 + stride]
            at += stride + 1
            if kind[0] > 4:
                raise ValueError("damaged")
            if bits == 16:
                line = line[0::2]                                # (the high byte)
            if ctype in (4, 6):
                px = bytearray(w * n_col)
                for k in range(n_col):
                    px[k::n_col] = line[k::chans]
                colour.append(zc.compress(kind + px))
                alpha.append(za.compress(kind + line[chans - 1::chans]))     # (always a mask: whether it hides anything,
                #                                                 only the filters undone would tell)
            else:
                colour.append(zc.compress(kind + line))
        space = b"/DeviceGray" if n_col == 1 else b"/DeviceRGB"
        parms = b" /DecodeParms << /Predictor 15 /Colors %d /BitsPerComponent 8 /Columns %d >>"
        return cls(w, h, space, 8, b"".join(colour) + zc.flush(), b"/FlateDecode", parms % (n_col, w),
                   smask=b"".join(alpha) + za.flush() if ctype in (4, 6) else None, smask_parms=parms % (1, w))


def _jpeg_bare(d: bytes) -> bytes:
    """The JPEG as it shows, without what it tells about itself: EXIF, XMP, IPTC and comments (where and when it was taken, by
    whom, with what, its thumbnail) and whatever follows its end (a second picture) left out -- JFIF, Adobe's mark (how its
    colours are stored) and the colour profile kept; the rest byte for byte."""
    out, p = bytearray(d[:2]), 2
    while p + 2 <= len(d):
        if d[p] != 0xFF:
            raise ValueError("damaged")
        marker = d[p + 1]
        if marker == 0xFF:
            p += 1
            continue
        if marker == 0xD9:                                   # its end
            return bytes(out + d[p:p + 2])
        if marker in (0xD8, 0x01) or 0xD0 <= marker <= 0xD7:
            out += d[p:p + 2]; p += 2
            continue
        if p + 4 > len(d):
            raise ValueError("damaged")
        end = p + 2 + struct.unpack_from(">H", d, p + 2)[0]
        seg = d[p:end]
        if not ((0xE1 <= marker <= 0xEF and marker != 0xEE and not (marker == 0xE2 and seg[4:16] == b"ICC_PROFILE\0")) or marker == 0xFE):
            out += seg
        p = end
        if marker == 0xDA:                                   # a scan: its data up to the next marker (0xFF 0x00 and the restarts
            q = p                                            # 0xFF 0xD0-0xD7 belong to it)
            while True:
                q = d.find(b"\xff", q)
                if q < 0 or q + 1 >= len(d):
                    return bytes(out + d[p:])                # (no end: as far as it goes)
                if d[q + 1] == 0x00 or 0xD0 <= d[q + 1] <= 0xD7 or d[q + 1] == 0xFF:
                    q += 1 if d[q + 1] == 0xFF else 2
                    continue
                break
            out += d[p:q]; p = q
    raise ValueError("damaged")


class Page:
    """One page: what is drawn on it, in points from its lower left corner."""

    def __init__(self, fonts=None, images: Optional[List[Image]] = None) -> None:
        self.fonts = fonts or HELVETICA
        self.images = images if images is not None else []          # (the document's: each drawn once in the file)
        self.ops: List[bytes] = []
        self.texts: List[Tuple[float, float, str, float, bool]] = []     # (x, y, text, size, bold) -- for the checks
        self.pictures: List[Tuple[float, float, float, float]] = []      # (x, y, w, h) -- for the checks
        self.used: List[int] = []                                      # the pictures on it (their numbers)

    def text(self, x: float, y: float, s: str, size: float = 10, bold: bool = False, align: str = "left") -> float:
        """A line of text at x (its left edge; with align "right" its right edge, "center" its middle), baseline y. Its width."""
        f = self.fonts[1 if bold else 0]
        s = f.clean(s)
        w = f.width(s, size)
        x0 = x - w if align == "right" else x - w / 2 if align == "center" else x
        if s:
            self.ops.append(b"BT /%s %s Tf %s %s Td %s Tj ET" % (_FONTS[1 if bold else 0].encode(), _num(size), _num(x0), _num(y), f.show(s)))
            self.texts.append((round(x0, 2), round(y, 2), s, size, bold))
        return w

    def line(self, x1: float, y1: float, x2: float, y2: float, w: float = 0.5, grey: float = 0.0, color=None) -> None:
        """A line of width w: grey (0 black .. 1 white), or in colour ("#rrggbb")."""
        paint = (_rgb(color) + b" RG") if color else (_num(grey) + b" G")
        self.ops.append(b"q %s %s w %s %s m %s %s l S Q" % (paint, _num(w), _num(x1), _num(y1), _num(x2), _num(y2)))

    def shape(self, points: Sequence[Tuple[float, float]], fill: Optional[float] = None, stroke: Optional[float] = None, w: float = 0.5,
              close: bool = True) -> None:
        """A drawn shape through these points (a chart's line, a bar): filled and / or drawn round in grey (0 black .. 1 white);
        close False: an open line."""
        if len(points) < 2 or (fill is None and stroke is None):
            return
        path = b" ".join(b"%s %s %s" % (_num(x), _num(y), b"l" if i else b"m") for i, (x, y) in enumerate(points)) + (b" h" if close else b"")
        paint = (_num(fill) + b" g " if fill is not None else b"") + (b"%s G %s w 1 j 1 J " % (_num(stroke), _num(w)) if stroke is not None else b"")
        self.ops.append(b"q " + paint + path + (b" B" if fill is not None and stroke is not None else b" f" if fill is not None else b" S") + b" Q")

    def image(self, img: Image, x: float, y: float, w: float, h: float) -> None:
        """A picture with its lower left corner at (x, y), w by h points."""
        if img not in self.images:
            self.images.append(img)
        n = self.images.index(img)
        if n not in self.used:
            self.used.append(n)
        self.ops.append(b"q %s 0 0 %s %s %s cm /Im%d Do Q" % (_num(w), _num(h), _num(x), _num(y), n))
        self.pictures.append((round(x, 2), round(y, 2), round(w, 2), round(h, 2)))


def _stream(head: bytes, raw: bytes, compress: bool = True) -> bytes:
    z = zlib.compress(raw, 9) if compress else raw
    return b"<< /Length %d%s%s >>\nstream\n" % (len(z), b" /Filter /FlateDecode" if compress else b"", head) + z + b"\nendstream"


def _tag(face, used) -> str:
    """The six capitals before the name of an embedded subset -- from what it holds (the same letters, the same tag)."""
    h = hashlib.sha256(("%s:%s" % (face.name, sorted(used))).encode()).digest()
    return "".join(chr(65 + x % 26) for x in h[:6])


def _font_objects(add: Callable[[bytes], int], f) -> int:
    """The objects of one font in the file; the number of the font itself."""
    if not f.embedded:
        return add(b"<< /Type /Font /Subtype /Type1 /BaseFont /%s /Encoding /WinAnsiEncoding >>" % f.name.encode())
    face, used = f.face, dict(f.used)
    used.setdefault(0, "")
    name = ("%s+%s" % (_tag(face, used), face.name)).encode()
    raw = face.subset(used)
    ff = add(_stream(b" /Length1 %d" % len(raw), raw))
    fl = 32 | (64 if face.italic else 0)                     # (nonsymbolic; italic where it leans)
    stemv = int(50 + (face.weight / 65.0) ** 2)
    desc = add(b"<< /Type /FontDescriptor /FontName /%s /Flags %d /FontBBox [%s] /ItalicAngle %s /Ascent %d /Descent %d /CapHeight %d /StemV %d /FontFile2 %d 0 R >>"
               % (name, fl, b" ".join(b"%d" % face.scaled(v) for v in face.bbox), _num(face.italic), face.scaled(face.ascent),
                  face.scaled(face.descent), face.scaled(face.cap_height), stemv, ff))
    gids = sorted(used)
    widths = b" ".join(b"%d [%d]" % (g, int(round(face.advance(g)))) for g in gids)
    cid = add(b"<< /Type /Font /Subtype /CIDFontType2 /BaseFont /%s /CIDSystemInfo << /Registry (Adobe) /Ordering (Identity) /Supplement 0 >> "
              b"/FontDescriptor %d 0 R /DW %d /W [%s] /CIDToGIDMap /Identity >>" % (name, desc, int(round(face.advance(0))), widths))
    pairs = [(g, ch) for g, ch in sorted(used.items()) if ch]
    cmap = [b"/CIDInit /ProcSet findresource begin", b"12 dict begin", b"begincmap",
            b"/CIDSystemInfo << /Registry (Adobe) /Ordering (UCS) /Supplement 0 >> def", b"/CMapName /Adobe-Identity-UCS def",
            b"/CMapType 2 def", b"1 begincodespacerange", b"<0000> <FFFF>", b"endcodespacerange"]
    for i in range(0, len(pairs), 100):
        part = pairs[i:i + 100]
        cmap.append(b"%d beginbfchar" % len(part))
        cmap.extend(b"<%04X> <%s>" % (g, ch.encode("utf-16-be").hex().upper().encode()) for g, ch in part)
        cmap.append(b"endbfchar")
    cmap += [b"endcmap", b"CMapName currentdict /CMap defineresource pop", b"end", b"end"]
    tou = add(_stream(b"", b"\n".join(cmap)))
    return add(b"<< /Type /Font /Subtype /Type0 /BaseFont /%s /Encoding /Identity-H /DescendantFonts [%d 0 R] /ToUnicode %d 0 R >>" % (name, cid, tou))


def _srgb() -> bytes:
    """The colours of the screen (sRGB, IEC 61966-2-1) as an ICC profile (version 2, ICC.1:2001-04): white and the three primaries as
    the profile's white point (D50) wants them, one curve for all three -- so a reader knows which red a red is."""
    s15 = lambda *v: b"".join(struct.pack(">i", round(x * 65536)) for x in v)
    xyz = lambda *v: b"XYZ \0\0\0\0" + s15(*v)
    text = b"sRGB"
    curve = [v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4 for v in (i / 1023 for i in range(1024))]
    trc = b"curv\0\0\0\0" + struct.pack(">I1024H", 1024, *(round(v * 65535) for v in curve))
    white = (0.9642, 1.0, 0.8249)
    tags = [(b"desc", b"desc\0\0\0\0" + struct.pack(">I", len(text) + 1) + text + b"\0" + bytes(4 + 4 + 2 + 1 + 67)),
            (b"cprt", b"text\0\0\0\0" + b"No copyright, use freely\0"), (b"wtpt", xyz(*white)),
            (b"rXYZ", xyz(0.43607, 0.22249, 0.01392)), (b"gXYZ", xyz(0.38515, 0.71687, 0.09708)), (b"bXYZ", xyz(0.14307, 0.06061, 0.7141)),
            (b"rTRC", trc), (b"gTRC", trc), (b"bTRC", trc)]
    at, table, data, seen = 128 + 4 + 12 * len(tags), b"", b"", {}
    for name, body in tags:
        if body not in seen:                        # (the curve once, named three times)
            seen[body] = at + len(data)
            data += body + bytes(-len(body) % 4)
        table += name + struct.pack(">II", seen[body], len(body))
    head = struct.pack(">I4sI4s4s4s6H4s4sI4s4sQI", at + len(data), b"\0" * 4, 0x02100000, b"mntr", b"RGB ", b"XYZ ", 2000, 1, 1, 0, 0, 0,
                       b"acsp", b"\0" * 4, 0, b"\0" * 4, b"\0" * 4, 0, 0) + s15(*white) + bytes(48)
    return head + struct.pack(">I", len(tags)) + table + data


class Writer:
    """Pages, then the PDF: one document, the fonts once, a page tree, a table of where each object starts. fonts: (regular,
    bold) -- Helvetica where none are given (embedded(pdf_fonts.system_pair()) for the Mac's own)."""

    def __init__(self, title: str = "", author: str = "", subject: str = "", created: str = "", fonts=None) -> None:
        self.pages: List[Page] = []
        self.fonts = tuple(fonts) if fonts else HELVETICA
        self.images: List[Image] = []
        self.info = {"Title": title, "Author": author, "Subject": subject, "Creator": "Kontor", "Producer": "Kontor"}
        self.created = created                      # "YYYYMMDDHHMMSS" -- given, never the clock: the same input, the same bytes
        self.files: List[Tuple[str, bytes, str, str]] = []
        self.xmp = ""

    def attach(self, name: str, data: bytes, kind: str, about: str, xmp: str = "") -> None:
        """A file that goes along in the PDF: the same content in another form (name, bytes, media type, what it is); xmp: what its
        format wants said in the document's metadata (rdf:Description elements)."""
        self.files.append((name, data, kind, about))
        self.xmp += xmp

    @property
    def archival(self) -> bool:
        """Can the PDF say of itself that it is PDF/A-3? Every font in it, no picture in printing colours (no profile for them)."""
        return all(f.embedded for f in self.fonts) and not any(i.space == b"/DeviceCMYK" for i in self.images)

    def _attached(self, add: Callable[[bytes], int]) -> bytes:
        """The objects of the files that go along; what the catalog says of them (and of the document: metadata, colours)."""
        when = b"D:%s" % clean(self.created).encode("ascii", "replace")[:14] if self.created else b""
        specs = []
        for name, data, kind, about in self.files:
            params = b"<< /Size %d /CheckSum <%s>%s >>" % (len(data), hashlib.md5(data, usedforsecurity=False).hexdigest().encode(),
                                                            b" /ModDate (%s)" % when if when else b"")
            f = add(_stream(b" /Type /EmbeddedFile /Subtype /%s /Params %s" % (kind.replace("/", "#2F").encode("ascii"), params), data))
            specs.append((name, add(b"<< /Type /Filespec /F %s /UF %s /Desc %s /AFRelationship /Alternative /EF << /F %d 0 R /UF %d 0 R >> >>"
                                    % (_lit(name), _info_text(name), _info_text(about), f, f))))
        names = b" ".join(b"%s %d 0 R" % (_lit(n), k) for n, k in sorted(specs))
        out = b" /AF [%s] /Names << /EmbeddedFiles << /Names [%s] >> >>" % (b" ".join(b"%d 0 R" % k for _, k in specs), names)
        if self.archival:                           # (said only where it is true)
            icc = add(_stream(b" /N 3", _srgb()))
            meta = add(_stream(b" /Type /Metadata /Subtype /XML", self._metadata(), compress=False))
            out += b" /Metadata %d 0 R /OutputIntents [<< /Type /OutputIntent /S /GTS_PDFA1 /OutputConditionIdentifier (sRGB) /Info (sRGB) /DestOutputProfile %d 0 R >>]" % (meta, icc)
        return out

    def _metadata(self) -> bytes:
        """What the document is, as XMP: PDF/A-3 b, title, author, date -- and what the files in it want said."""
        x = lambda s: _plain(s)[:300].replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
        c = self.created
        when = "%s-%s-%sT%s:%s:%sZ" % (c[:4], c[4:6], c[6:8], c[8:10], c[10:12], c[12:14]) if re.fullmatch(r"\d{14}", c) else ""
        i = self.info
        body = ['<rdf:Description rdf:about="" xmlns:pdfaid="http://www.aiim.org/pdfa/ns/id/"><pdfaid:part>3</pdfaid:part>'
                '<pdfaid:conformance>B</pdfaid:conformance></rdf:Description>',
                '<rdf:Description rdf:about="" xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:format>application/pdf</dc:format>'
                '<dc:title><rdf:Alt><rdf:li xml:lang="x-default">%s</rdf:li></rdf:Alt></dc:title>'
                '<dc:creator><rdf:Seq><rdf:li>%s</rdf:li></rdf:Seq></dc:creator>'
                '<dc:description><rdf:Alt><rdf:li xml:lang="x-default">%s</rdf:li></rdf:Alt></dc:description></rdf:Description>'
                % (x(i["Title"]), x(i["Author"]), x(i["Subject"])),
                '<rdf:Description rdf:about="" xmlns:xmp="http://ns.adobe.com/xap/1.0/" xmlns:pdf="http://ns.adobe.com/pdf/1.3/">'
                '<xmp:CreatorTool>%s</xmp:CreatorTool>%s<pdf:Producer>%s</pdf:Producer></rdf:Description>'
                % (x(i["Creator"]), "<xmp:CreateDate>%s</xmp:CreateDate>" % when if when else "", x(i["Producer"])), self.xmp]
        return ('<?xpacket begin="\ufeff" id="W5M0MpCehiHzreSzNTczkc9d"?>\n<x:xmpmeta xmlns:x="adobe:ns:meta/">'
                '<rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#">\n%s\n</rdf:RDF></x:xmpmeta>\n<?xpacket end="w"?>'
                % "\n".join(b for b in body if b)).encode("utf-8")

    def page(self) -> Page:
        p = Page(self.fonts, self.images)
        self.pages.append(p)
        return p

    def bytes(self) -> bytes:
        objs: List[bytes] = []

        def add(b: bytes) -> int:
            objs.append(b)
            return len(objs)
        cat, tree = add(b""), add(b"")
        pages = self.pages or [Page(self.fonts, self.images)]
        f1, f2 = (_font_objects(add, f) for f in self.fonts)
        ims = []
        for img in self.images:
            sm = b""
            if img.smask is not None:
                sm = b" /SMask %d 0 R" % add(b"<< /Type /XObject /Subtype /Image /Width %d /Height %d /ColorSpace /DeviceGray /BitsPerComponent 8 /Length %d /Filter /FlateDecode%s >>\nstream\n"
                                               % (img.w, img.h, len(img.smask), img.smask_parms) + img.smask + b"\nendstream")
            ims.append(add(b"<< /Type /XObject /Subtype /Image /Width %d /Height %d /ColorSpace %s /BitsPerComponent %d /Length %d /Filter %s%s%s%s >>\nstream\n"
                           % (img.w, img.h, img.space, img.bpc, len(img.data), img.filt, img.parms, img.extra, sm) + img.data + b"\nendstream"))
        kids = []
        for p in pages:
            raw = b"\n".join(p.ops)
            z = zlib.compress(raw, 9)
            content = add(b"<< /Length %d /Filter /FlateDecode >>\nstream\n" % len(z) + z + b"\nendstream")
            xo = b" /XObject << %s >>" % b" ".join(b"/Im%d %d 0 R" % (n, ims[n]) for n in p.used) if p.used else b""
            kids.append(add(b"<< /Type /Page /Parent %d 0 R /MediaBox [0 0 %s %s] /Resources << /Font << /F1 %d 0 R /F2 %d 0 R >>%s >> /Contents %d 0 R >>"
                            % (tree, _num(PAGE_W), _num(PAGE_H), f1, f2, xo, content)))
        objs[cat - 1] = b"<< /Type /Catalog /Pages %d 0 R%s >>" % (tree, self._attached(add) if self.files else b"")
        objs[tree - 1] = b"<< /Type /Pages /Kids [%s] /Count %d >>" % (b" ".join(b"%d 0 R" % k for k in kids), len(kids))
        info = {k: v for k, v in self.info.items() if v}
        parts = [b"/%s %s" % (k.encode(), _info_text(v)) for k, v in info.items()]
        if self.created:
            parts.append(b"/CreationDate (D:%s)" % clean(self.created).encode("ascii", "replace")[:14])
        inf = add(b"<< " + b" ".join(parts) + b" >>")
        out = bytearray(b"%PDF-1." + (b"7" if self.files else b"4") + b"\n%\xe2\xe3\xcf\xd3\n")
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

    def font(self, bold: bool = False):
        return self.w.fonts[1 if bold else 0]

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
        lines = wrap(s, self.measure - indent, size, bold, self.font(bold))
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
        wrapped = [wrap(t, max(wd - 4, 1), size, b, self.font(b)) for t, wd, _, b in cells]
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
