"""The fonts of Kontor's own PDFs (pdf_write.py): a TrueType font of this Mac read from its file (a .ttf, or one face of a .ttc
collection) and embedded in the PDF -- only where the font allows it (OS/2 fsType: not "restricted", not "bitmaps only") and
only the letters used (a subset: the other glyphs left empty, their numbers kept; the whole font where it forbids subsets).
Read only from the Mac's own font folders (FONT_DIRS), never written, never sent anywhere. A font that cannot be read, has
PostScript outlines (CFF) or forbids embedding is passed over: then the next family, and without any pdf_write writes
Helvetica, one of the 14 fonts every PDF reader holds, unembedded. Pure Python; a damaged file is a FontError, never a crash."""
from __future__ import annotations

import os
import struct
import threading
from typing import Dict, Iterable, List, Optional, Sequence, Set, Tuple

# the Mac's own fonts (macOS 10.15 on: Supplemental; before: /Library/Fonts) -- nothing the user installed, nothing elsewhere
FONT_DIRS: Tuple[str, ...] = ("/System/Library/Fonts/Supplemental", "/System/Library/Fonts", "/Library/Fonts")
# the letters' font: the first family found whose two faces may be embedded -- (its files, (regular, bold) by PostScript name)
FAMILIES: Tuple[Tuple[str, Tuple[str, ...], Tuple[str, str]], ...] = (
    ("Futura", ("Futura.ttc",), ("Futura-Medium", "Futura-Bold")),
    ("Helvetica", ("Helvetica.ttc",), ("Helvetica", "Helvetica-Bold")),
)
MAX_BYTES = 64 * 1024 * 1024            # a font file larger than this is not read
MAX_MAP = 300000                         # letters a font's map may name (a damaged one: not endless)
_KEEP = ("head", "hhea", "hmtx", "maxp", "loca", "glyf", "cvt ", "fpgm", "prep", "OS/2")   # what a PDF reader needs of an embedded font


class FontError(ValueError):
    """A font file that cannot be read as a TrueType font (or face of a collection)."""


def _u16(b: bytes, o: int) -> int:
    return struct.unpack_from(">H", b, o)[0]


def _s16(b: bytes, o: int) -> int:
    return struct.unpack_from(">h", b, o)[0]


def _u32(b: bytes, o: int) -> int:
    return struct.unpack_from(">I", b, o)[0]


class TrueType:
    """One face of a TrueType font: its metrics, which glyph stands for which letter, and what it allows."""

    def __init__(self, data: bytes, offset: int = 0, glyphs_only: bool = False) -> None:
        """glyphs_only: a font as embedded (no map from letters to glyphs: the PDF names glyphs by their numbers)."""
        try:
            self._read(data, offset, glyphs_only)
        except (struct.error, IndexError, KeyError, ZeroDivisionError, UnicodeDecodeError) as e:
            raise FontError("damaged: %s" % type(e).__name__)

    def _read(self, data: bytes, offset: int, glyphs_only: bool) -> None:
        self.data = data
        if data[offset:offset + 4] not in (b"\x00\x01\x00\x00", b"true"):
            raise FontError("outlines")                                  # ("OTTO": PostScript outlines -- not embedded here)
        self.tables: Dict[str, Tuple[int, int]] = {}
        for i in range(_u16(data, offset + 4)):
            tag, _sum, off, length = struct.unpack_from(">4sIII", data, offset + 12 + 16 * i)
            if off + length > len(data):
                raise FontError("table")
            self.tables[tag.decode("latin-1")] = (off, length)
        for need in ("head", "hhea", "hmtx", "maxp", "loca", "glyf", "cmap"):
            if need not in self.tables and not (glyphs_only and need == "cmap"):
                raise FontError("lacks " + need)
        head = self.table("head")
        self.upem = _u16(head, 18) or 1000
        if not 16 <= self.upem <= 16384:
            raise FontError("units")
        self.bbox = tuple(_s16(head, 36 + 2 * i) for i in range(4))
        self.long_loca = _s16(head, 50) == 1
        self.glyphs = _u16(self.table("maxp"), 4)
        hhea = self.table("hhea")
        self.ascent, self.descent = _s16(hhea, 4), _s16(hhea, 6)
        n = _u16(hhea, 34)
        hmtx = self.table("hmtx")
        if not 1 <= n <= self.glyphs or len(hmtx) < 4 * n:
            raise FontError("metrics")
        self.advances = [_u16(hmtx, 4 * i) for i in range(n)]
        loca = self.table("loca")
        if self.long_loca:
            self.loca = [_u32(loca, 4 * i) for i in range(self.glyphs + 1)]
        else:
            self.loca = [2 * _u16(loca, 2 * i) for i in range(self.glyphs + 1)]
        glyf_len = self.tables["glyf"][1]
        if any(b < a for a, b in zip(self.loca, self.loca[1:])) or self.loca[-1] > glyf_len:
            raise FontError("loca")
        os2 = self.table("OS/2") if "OS/2" in self.tables else b""
        self.fs_type = _u16(os2, 8) if len(os2) >= 10 else 0
        self.weight = _u16(os2, 4) if len(os2) >= 6 else 400
        self.cap_height = _s16(os2, 88) if len(os2) >= 90 and _u16(os2, 0) >= 2 else int(self.ascent * 0.7)
        post = self.table("post") if "post" in self.tables else b""
        self.italic = struct.unpack_from(">i", post, 4)[0] / 65536.0 if len(post) >= 8 else 0.0
        self.name = self._ps_name()
        self.cmap = self._cmap() if "cmap" in self.tables else {}

    def table(self, tag: str) -> bytes:
        off, length = self.tables[tag]
        return self.data[off:off + length]

    def _ps_name(self) -> str:
        """Its PostScript name (name table, ID 6) -- only letters, digits and "-" (as a PDF name may hold it)."""
        if "name" not in self.tables:
            return ""
        t = self.table("name")
        count, start = _u16(t, 2), _u16(t, 4)
        for i in range(count):
            plat, enc, _lang, nid, length, off = struct.unpack_from(">6H", t, 6 + 12 * i)
            if nid != 6:
                continue
            raw = t[start + off:start + off + length]
            s = raw.decode("utf-16-be", "replace") if plat in (0, 3) else raw.decode("latin-1")
            s = "".join(ch for ch in s if ch.isascii() and (ch.isalnum() or ch == "-"))[:63]
            if s:
                return s
        return ""

    def _cmap(self) -> Dict[int, int]:
        """Which glyph stands for which letter (Unicode): the full map (format 12) where there is one, else the basic one (4)."""
        t = self.table("cmap")
        subs = {}
        for i in range(_u16(t, 2)):
            plat, enc, off = struct.unpack_from(">HHI", t, 4 + 8 * i)
            subs[(plat, enc)] = off
        for key, fmt in (((3, 10), 12), ((0, 6), 12), ((0, 4), 12), ((3, 1), 4), ((0, 3), 4), ((0, 4), 4)):
            if key in subs and _u16(t, subs[key]) == fmt:
                return (self._cmap12 if fmt == 12 else self._cmap4)(t, subs[key])
        raise FontError("cmap")

    def _cmap4(self, t: bytes, o: int) -> Dict[int, int]:
        seg = _u16(t, o + 6) // 2
        ends, starts, deltas, ranges = o + 14, o + 16 + 2 * seg, o + 16 + 4 * seg, o + 16 + 6 * seg
        out: Dict[int, int] = {}
        seen = 0                                 # letters gone through, named or not (segments over one another: not endless)
        for i in range(seg):
            end, start, delta, ro = _u16(t, ends + 2 * i), _u16(t, starts + 2 * i), _s16(t, deltas + 2 * i), _u16(t, ranges + 2 * i)
            seen += max(0, min(end, 0xFFFE) + 1 - start)
            if seen > MAX_MAP:
                raise FontError("cmap")
            for c in range(start, min(end, 0xFFFE) + 1):
                if ro:
                    g = _u16(t, ranges + 2 * i + ro + 2 * (c - start))
                    g = (g + delta) & 0xFFFF if g else 0
                else:
                    g = (c + delta) & 0xFFFF
                if 0 < g < self.glyphs:
                    out[c] = g
            if len(out) > MAX_MAP:
                raise FontError("cmap")
        return out

    def _cmap12(self, t: bytes, o: int) -> Dict[int, int]:
        out: Dict[int, int] = {}
        seen, n = 0, _u32(t, o + 12)             # letters gone through, named or not (groups of glyphs it lacks: not endless)
        if n > (len(t) - o - 16) // 12:
            raise FontError("cmap")
        for i in range(n):
            start, end, g0 = struct.unpack_from(">III", t, o + 16 + 12 * i)
            seen += max(0, min(end, 0x10FFFF) + 1 - start)
            if end < start or seen > MAX_MAP:
                raise FontError("cmap")
            for c in range(start, min(end, 0x10FFFF) + 1):
                g = g0 + c - start
                if 0 < g < self.glyphs:
                    out[c] = g
        return out

    # -- what it allows ------------------------------------------------------------------------------------------------------
    @property
    def embeddable(self) -> bool:
        """OS/2 fsType: not "bitmaps only" (0x0200), not "restricted" (0x0002) unless print or edit is allowed as well (older
        fonts set several bits: the least restrictive counts)."""
        fs = self.fs_type
        return not fs & 0x0200 and not (fs & 0x0002 and not fs & 0x000C)

    @property
    def subsettable(self) -> bool:
        return not self.fs_type & 0x0100

    # -- metrics -------------------------------------------------------------------------------------------------------------
    def glyph(self, ch: str) -> int:
        """The glyph of a letter (0: the font has none)."""
        return self.cmap.get(ord(ch), 0)

    def advance(self, gid: int) -> float:
        """The width of a glyph in 1/1000 of the size."""
        a = self.advances[gid] if gid < len(self.advances) else self.advances[-1]
        return a * 1000.0 / self.upem

    def scaled(self, v: float) -> int:
        return int(round(v * 1000.0 / self.upem))

    # -- the font as embedded ------------------------------------------------------------------------------------------------
    def _parts(self, gid: int) -> List[int]:
        """The glyphs a composite glyph is made of (none for a simple one)."""
        a, b = self.loca[gid], self.loca[gid + 1]
        if b - a < 10:
            return []
        off = self.tables["glyf"][0] + a
        d = self.data
        if _s16(d, off) >= 0:
            return []
        out, p = [], off + 10
        while p + 4 <= off + (b - a):
            flags, g = _u16(d, p), _u16(d, p + 2)
            out.append(g)
            p += 4 + (4 if flags & 0x0001 else 2)
            p += 2 if flags & 0x0008 else 4 if flags & 0x0040 else 8 if flags & 0x0080 else 0
            if not flags & 0x0020:
                break
        return [g for g in out if g < self.glyphs]

    def subset(self, used: Iterable[int]) -> bytes:
        """A TrueType font of its own (sfnt) with the glyphs used and those they are made of (and glyph 0) -- every other glyph
        empty, the numbers kept (CIDToGIDMap Identity). The whole font where it forbids subsets."""
        if not self.subsettable:
            keep: Set[int] = set(range(self.glyphs))
        else:
            keep, todo = {0}, [g for g in used if 0 <= g < self.glyphs]
            while todo:
                g = todo.pop()
                if g in keep and g != 0:
                    continue
                keep.add(g)
                todo.extend(x for x in self._parts(g) if x not in keep)
        glyf_off = self.tables["glyf"][0]
        glyf, loca = bytearray(), [0]
        for g in range(self.glyphs):
            if g in keep:
                glyf += self.data[glyf_off + self.loca[g]:glyf_off + self.loca[g + 1]]
                glyf += b"\0" * (-len(glyf) % 4)
            loca.append(len(glyf))
        tables = {t: self.table(t) for t in _KEEP if t in self.tables}
        head = bytearray(tables["head"])
        struct.pack_into(">I", head, 8, 0)                                   # (checkSumAdjustment: set below)
        struct.pack_into(">h", head, 50, 1)                                  # (indexToLocFormat: long)
        tables["head"] = bytes(head)
        tables["glyf"] = bytes(glyf)
        tables["loca"] = struct.pack(">%dI" % len(loca), *loca)
        out = _sfnt(tables)
        adj = (0xB1B0AFBA - _checksum(out)) & 0xFFFFFFFF
        start = 0                                                            # (the head table's place: from the directory)
        for i in range(len(tables)):
            tag, _s, off, _l = struct.unpack_from(">4sIII", out, 12 + 16 * i)
            if tag == b"head":
                start = off
        out = bytearray(out)
        struct.pack_into(">I", out, start + 8, adj)
        return bytes(out)


def _checksum(b: bytes) -> int:
    b = b + b"\0" * (-len(b) % 4)
    return sum(struct.unpack(">%dI" % (len(b) // 4), b)) & 0xFFFFFFFF


def _sfnt(tables: Dict[str, bytes]) -> bytes:
    """Tables into one TrueType file: the directory (sorted by tag), then each table on four bytes."""
    tags = sorted(tables)
    n = len(tags)
    es = max(i for i in range(16) if 2 ** i <= n)
    head = struct.pack(">IHHHH", 0x00010000, n, 16 * 2 ** es, es, 16 * n - 16 * 2 ** es)
    off = 12 + 16 * n
    dirs, body = b"", b""
    for t in tags:
        data = tables[t]
        dirs += struct.pack(">4sIII", t.encode("latin-1"), _checksum(data), off + len(body), len(data))
        body += data + b"\0" * (-len(data) % 4)
    return head + dirs + body


def faces(data: bytes) -> List[TrueType]:
    """The faces of a font file: one of a .ttf, each of a .ttc (one that cannot be read is left out)."""
    if data[:4] != b"ttcf":
        return [TrueType(data, 0)]
    try:
        n = min(_u32(data, 8), 64)
        offs = [_u32(data, 12 + 4 * i) for i in range(n)]
    except struct.error:
        raise FontError("collection")
    out = []
    for o in offs:
        try:
            out.append(TrueType(data, o))
        except FontError:
            continue
    return out


_CACHE: Dict[tuple, Optional[Tuple[TrueType, TrueType]]] = {}
_LOCK = threading.Lock()


def _files(dirs: Sequence[str], names: Sequence[str]) -> List[str]:
    return [os.path.join(d, n) for d in dirs for n in names if os.path.isfile(os.path.join(d, n))]


def system_pair(dirs: Optional[Sequence[str]] = None) -> Optional[Tuple[TrueType, TrueType]]:
    """(regular, bold) of the first family in FAMILIES found in the font folders whose two faces may be embedded -- None when
    there is none (the PDF then holds Helvetica unembedded). Read once while the files stay as they are."""
    dirs = tuple(dirs if dirs is not None else FONT_DIRS)
    for family, names, (reg, bold) in FAMILIES:
        files = _files(dirs, names)
        sig = (dirs, family) + tuple((p, os.stat(p).st_mtime_ns, os.stat(p).st_size) for p in files)
        with _LOCK:
            if sig in _CACHE:
                hit = _CACHE[sig]
                if hit:
                    return hit
                continue
        found: Dict[str, TrueType] = {}
        for p in files:
            try:
                if os.path.getsize(p) > MAX_BYTES:
                    continue
                with open(p, "rb") as f:
                    data = f.read(MAX_BYTES + 1)
                for face in faces(data):
                    found.setdefault(face.name, face)
            except (OSError, FontError):
                continue
        pair = (found[reg], found[bold]) if reg in found and bold in found and found[reg].embeddable and found[bold].embeddable else None
        with _LOCK:
            _CACHE[sig] = pair
        if pair:
            return pair
    return None
