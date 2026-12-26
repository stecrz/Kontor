"""Minimaler Excel-Schreiber (.xlsx) ohne Abhaengigkeiten.

Unterstuetzt: mehrere Blaetter, Text/Zahlen, fette Kopfzeile, Zahlenformat mit
zwei Nachkommastellen, Spaltenbreiten, fixierte Kopfzeile und erste Spalte. Je
Spalte waehlbar (formats): Datum (als Excel-Datum), ganze Zahl, Betrag in seiner
Waehrung -- eine Zelle auch einzeln (Fmt). Mehr braucht ein Export aus Kontor nicht.
"""
from __future__ import annotations

import io
import re
import zipfile
from datetime import date
from functools import lru_cache
from typing import Any, Dict, List, Optional, Sequence
from xml.sax.saxutils import escape

_INVALID_SHEET = re.compile(r"[\[\]\*\?/\\:]")
_CONTROL = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f]")          # characters XML does not allow: a file with one of them would not open
DATE = "date"          # a column of dates (ISO text, "2026-12-15"): Excel's own date, shown as the computer's short date
INT = "int"            # whole numbers -- a count, an id: no decimals, no thousands mark
_BUILTIN = {DATE: 14, INT: 1}
_EPOCH = date(1899, 12, 30)          # Excel's day 0 (with its 29.02.1900, every date since March 1900 comes out right)
_ISO_DAY = re.compile(r"(\d{4})-(\d\d)-(\d\d)")


@lru_cache(maxsize=256)
def money(currency: Optional[str]) -> Optional[str]:
    """The format of an amount in its currency: euros with "€", another currency with its code ("USD") -- no currency
    known (or no code): None, the plain number format of the workbook with two decimals."""
    cur = str(currency or "").strip().upper()
    sym = "€" if cur in ("EUR", "€") else cur if re.fullmatch(r"[A-Z]{3}", cur) else ""
    return '#,##0.00\\ "%s";[Red]\\-#,##0.00\\ "%s"' % (sym, sym) if sym else None


class Fmt(float):
    """A number with a format of its own (an amount in its currency; fmt as in Sheet's formats) -- for whoever reads the rows
    still the number itself (compared, added up, checked)."""
    fmt: Optional[str]

    def __new__(cls, value: float, fmt: Optional[str]) -> "Fmt":
        x = float.__new__(cls, value)
        x.fmt = fmt
        return x


class _Styles:
    """The cell styles of a workbook: the four it always had (text, number, each bold) and one per format used beside them."""
    def __init__(self) -> None:
        self.custom: List[str] = []          # format codes of their own: numFmtId 164 is the number format, these from 165
        self.xfs: List[tuple] = [(0, 0), (164, 0), (0, 1), (164, 1)]          # (numFmtId, font)
        self.known: Dict[tuple, int] = {}          # (format, bold) -> its place in xfs

    def of(self, fmt: Optional[str], number: bool, bold: bool) -> int:
        if fmt is None or not number:
            return (1 if number else 0) + (2 if bold else 0)
        n = self.known.get((fmt, bold))
        if n is None:
            n = self.known[(fmt, bold)] = self._new(fmt, bold)
        return n

    def _new(self, fmt: str, bold: bool) -> int:
        nid = _BUILTIN.get(fmt)
        if nid is None:
            if fmt not in self.custom:
                self.custom.append(fmt)
            nid = 165 + self.custom.index(fmt)
        key = (nid, 1 if bold else 0)
        if key not in self.xfs:
            self.xfs.append(key)
        return self.xfs.index(key)

    def xml(self) -> str:
        codes = [(164, "#,##0.00;[Red]-#,##0.00")] + [(165 + i, c) for i, c in enumerate(self.custom)]
        return ('<numFmts count="%d">' % len(codes) + "".join('<numFmt numFmtId="%d" formatCode="%s"/>' % (i, escape(c, {'"': "&quot;"})) for i, c in codes)
                + '</numFmts>'
                '<fonts count="2"><font><sz val="11"/><name val="Calibri"/></font><font><b/><sz val="11"/><name val="Calibri"/></font></fonts>'
                '<fills count="2"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill></fills>'
                '<borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders>'
                '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>'
                '<cellXfs count="%d">' % len(self.xfs)
                + "".join('<xf numFmtId="%d" fontId="%d" fillId="0" borderId="0" xfId="0"%s/>'
                          % (n, f, (' applyNumberFormat="1"' if n else "") + (' applyFont="1"' if f else "")) for n, f in self.xfs)
                + '</cellXfs><cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles>')


@lru_cache(maxsize=8192, typed=True)            # (hundreds of thousands of rows are of a few thousand days)
def _day(v: Any) -> Any:
    """A date as Excel counts it (days since its day 0) -- not a date (or none): as it was."""
    m = _ISO_DAY.fullmatch(str(v)) if isinstance(v, str) else None
    if not m:
        return v
    try:
        return (date(int(m.group(1)), int(m.group(2)), int(m.group(3))) - _EPOCH).days
    except ValueError:
        return v


@lru_cache(maxsize=None)            # (at most Excel's 16,384 columns)
def _col(n: int) -> str:
    s = ""
    n += 1
    while n:
        n, r = divmod(n - 1, 26)
        s = chr(65 + r) + s
    return s


def _text(s: str) -> str:
    """A text as XML has it (looked at first: hardly one has something to write otherwise)."""
    if _CONTROL.search(s):
        s = _CONTROL.sub("", s)
    return escape(s) if "&" in s or "<" in s or ">" in s else s


class Sheet:
    def __init__(self, name: str, header: Sequence[Any], rows: Sequence[Sequence[Any]],
                 widths: Optional[Sequence[float]] = None, freeze: str = "B2", bold_rows: Optional[Sequence[int]] = None,
                 levels: Optional[Sequence[int]] = None, hidden_rows: Optional[Sequence[int]] = None,
                 formats: Optional[Sequence[Optional[str]]] = None):
        # levels: outline level per row (0 = top; groups can be expanded/collapsed in Excel, the summary row above its details);
        # hidden_rows: rows collapsed at the start; formats: per column DATE, INT, a format code (money()) or None (as before)
        self.name = _INVALID_SHEET.sub("-", str(name))[:31] or "Blatt"
        self.header = list(header)
        self.rows = [list(r) for r in rows]
        self.widths = list(widths) if widths else None
        self.freeze = freeze
        self.bold_rows = set(bold_rows or [])
        self.levels = list(levels or [])
        self.hidden_rows = set(hidden_rows or [])
        self.formats = list(formats or [])

    def xml(self, styles: Optional[_Styles] = None) -> str:
        styles = styles or _Styles()
        out = ['<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
               '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">']
        if self.levels:
            out.append('<sheetPr><outlinePr summaryBelow="0"/></sheetPr>')
        if self.freeze:
            col = re.match(r"([A-Z]+)(\d+)", self.freeze)
            xs = ord(col.group(1)) - 65 if col else 1
            ys = int(col.group(2)) - 1 if col else 1
            out.append('<sheetViews><sheetView workbookViewId="0"><pane xSplit="%d" ySplit="%d" topLeftCell="%s" activePane="bottomRight" state="frozen"/></sheetView></sheetViews>'
                       % (xs, ys, self.freeze))
        if self.levels:
            out.append('<sheetFormatPr defaultRowHeight="15" outlineLevelRow="%d"/>' % max(self.levels))
        ncols = max([len(self.header)] + [len(r) for r in self.rows]) if (self.header or self.rows) else 1
        widths = self.widths or ([34] + [14] * (ncols - 1))
        out.append("<cols>" + "".join('<col min="%d" max="%d" width="%.1f" customWidth="1"/>' % (i + 1, i + 1, w)
                                      for i, w in enumerate(widths[:ncols])) + "</cols>")
        out.append("<sheetData>")
        out.append(self._row(1, self.header, bold=True, styles=styles))
        for i, r in enumerate(self.rows, start=2):
            k = i - 2
            lvl = self.levels[k] if k < len(self.levels) else 0
            nxt = self.levels[k + 1] if k + 1 < len(self.levels) else 0
            attrs = (' outlineLevel="%d"' % lvl if lvl else "") + (' hidden="1"' if k in self.hidden_rows else "") \
                + (' collapsed="1"' if nxt > lvl and (k + 1) in self.hidden_rows else "")
            out.append(self._row(i, r, bold=k in self.bold_rows, attrs=attrs, styles=styles, formats=self.formats))
        out.append("</sheetData></worksheet>")
        return "".join(out)

    @staticmethod
    def _row(idx: int, values: Sequence[Any], bold: bool, attrs: str = "", styles: Optional[_Styles] = None,
             formats: Sequence[Optional[str]] = ()) -> str:
        styles = styles or _Styles()
        cells = []
        own = len(formats)
        for j, v in enumerate(values):
            if v is None or v == "":
                continue
            kind = type(v)
            fmt = v.fmt if kind is Fmt else formats[j] if j < own else None
            if fmt == DATE:
                v = _day(v)
                kind = type(v)
            if kind is bool:
                v, kind = "ja" if v else "nein", str
            if kind is str or not isinstance(v, (int, float)):
                cells.append('<c r="%s%d" s="%d" t="inlineStr"><is><t xml:space="preserve">%s</t></is></c>' % (_col(j), idx, 2 if bold else 0, _text(str(v))))
                continue
            if isinstance(v, float):
                if v != v or v in (float("inf"), float("-inf")):
                    continue                                    # not a number: the cell stays empty
                if fmt == INT and v.is_integer():
                    v = int(v)          # a whole number as one ("1", not "1.0")
                elif fmt == INT:
                    fmt = None          # one that is not: as any number (never shown rounded)
            cells.append('<c r="%s%d" s="%d"><v>%s</v></c>' % (_col(j), idx, styles.of(fmt, True, bold), repr(float(v)) if isinstance(v, float) else v))
        return '<row r="%d"%s>%s</row>' % (idx, attrs, "".join(cells))


def workbook(sheets: List[Sheet]) -> bytes:
    names: List[str] = []                             # (a workbook with two sheets of one name -- Excel compares without case -- does not open)
    for s in sheets:
        name, n = s.name, 1
        while name.lower() in {x.lower() for x in names}:
            n += 1
            name = s.name[:31 - len(" (%d)" % n)] + " (%d)" % n
        names.append(name)
    styles = _Styles()
    pages = [s.xml(styles) for s in sheets]          # (first: the styles they use)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED, compresslevel=4) as z:          # (half the time of the usual 6, a tenth larger)
        z.writestr("[Content_Types].xml",
                   '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                   '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                   '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
                   '<Default Extension="xml" ContentType="application/xml"/>'
                   '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
                   '<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>'
                   + "".join('<Override PartName="/xl/worksheets/sheet%d.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>' % (i + 1)
                             for i in range(len(sheets))) + "</Types>")
        z.writestr("_rels/.rels",
                   '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                   '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                   '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/></Relationships>')
        z.writestr("xl/workbook.xml",
                   '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                   '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
                   '<sheets>' + "".join('<sheet name="%s" sheetId="%d" r:id="rId%d"/>' % (escape(name, {'"': "&quot;"}), i + 1, i + 1)
                                        for i, name in enumerate(names)) + '</sheets></workbook>')
        z.writestr("xl/_rels/workbook.xml.rels",
                   '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                   '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                   + "".join('<Relationship Id="rId%d" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet%d.xml"/>' % (i + 1, i + 1)
                             for i in range(len(sheets)))
                   + '<Relationship Id="rId%d" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/></Relationships>' % (len(sheets) + 1))
        z.writestr("xl/styles.xml",
                   '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                   '<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">' + styles.xml() + '</styleSheet>')
        for i, page in enumerate(pages):
            z.writestr("xl/worksheets/sheet%d.xml" % (i + 1), page)
    return buf.getvalue()
