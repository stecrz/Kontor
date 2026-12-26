"""The official form of the VAT return (Vordruckmuster USt 1 A), read from the PDF the finance ministry publishes for each year.

Kontor knows the forms of some years (vat.FORMS). For a later one you load the ministry's PDF in your browser (its site asks for a
person, so Kontor never fetches it) and give it to Kontor: read(layout) finds the line each number (Kennzahl) stands on -- nothing
else is taken from it. It answers only where everything fits: the pages name themselves (2027USt1A561), the line numbers in the
margin run on without a gap, every number Kontor fills stands exactly once, beside a line whose words still say what Kontor puts
there. Anything else is refused with its reason (Unfit) -- never a guess.

layout: receipt_text.layout_of (the words and where they stand, read on this Mac in its sandbox).
"""
from __future__ import annotations

import re
from typing import Any, Dict, List, Tuple

from vat import KZ

_PAGE = re.compile(r"(20[0-9]{2})USt1A56[0-9]")
_INT = re.compile(r"[1-9][0-9]{0,2}")
# what the row of each number must still say (small letters, spaces dropped): a number given to something else is not filled any more
SAYS = {"81": "19%", "86": "7%", "48": "ohnevorsteuerabzug", "73": "grestg", "74": "grestg", "66": "rechnungen", "67": "13b",
        "39": "sondervorauszahlung", "83": "überschuss", "50": "minderungderbemessungsgrundlage", "37": "vorsteuerbeträge"}
ALIGNED = 3.0         # points: how far the line numbers' right edges may lie apart
BESIDE = 9.0          # ... a word nearer than this, as high as it (to a third of its height: a field's number stands half of it above its
#                       row's words), belongs to the same sentence: "Zeile 37 abzüglich" is no number of a field
BELOW = 14.0          # ... how far below the middle of its field a line's number stands at most


class Unfit(ValueError):
    """Why the file is not taken: code "form" (not the form), "lines" (its lines cannot be read), "kz" (a number: which)."""
    def __init__(self, code: str, kz: str = ""):
        super().__init__(code + (" " + kz if kz else ""))
        self.code, self.kz = code, kz


def _margin(words: List[Any]) -> List[Tuple[int, float, float]]:
    """The line numbers of a page: the leftmost column of whole numbers that count up by one -- [(number, y, right edge)]."""
    ints = sorted((w for w in words if _INT.fullmatch(w.text)), key=lambda w: w.x1)
    for a in ints:
        col = sorted((w for w in ints if abs(w.x1 - a.x1) <= ALIGNED), key=lambda w: w.yc)
        n = [int(w.text) for w in col]
        if len(n) >= 5 and n == list(range(n[0], n[0] + len(n))):
            return [(int(w.text), w.yc, w.x1) for w in col]
    raise Unfit("lines")


def read(layout: Any) -> Dict[str, Any]:
    """{"year", "lines": {number: line}} of the form in the document -- Unfit where it is none or anything in it is unclear."""
    from pdf_tables import _words
    pages = []
    for p in (layout.get("pages") if isinstance(layout, dict) else None) or []:
        words = _words(p)
        years = {m.group(1) for m in (_PAGE.fullmatch(w.text) for w in words) if m}
        if years:
            pages.append((years, words))
    if not pages or len(set().union(*(y for y, _ in pages))) != 1:
        raise Unfit("form")
    found: Dict[str, List[int]] = {}
    last = 0
    for _, words in pages:
        rows = _margin(words)
        if rows[0][0] != last + 1:                       # (a page missing, or twice)
            raise Unfit("lines")
        last, edge = rows[-1][0], max(r[2] for r in rows)
        for w in words:
            if w.text not in KZ or w.x0 <= edge:
                continue
            if any(o is not w and abs(o.yc - w.yc) < w.h / 3 and o.x0 < w.x1 + BESIDE and o.x1 > w.x0 - BESIDE and o.x0 > edge for o in words):
                continue
            i = next((i for i, r in enumerate(rows) if r[1] >= w.yc - 2), None)
            if i is None or rows[i][1] - w.yc > BELOW:
                raise Unfit("kz", w.text)
            top = rows[i - 1][1] + 3 if i else 0.0
            band = sorted((o for o in words if top < o.yc <= rows[i][1] + 3 and o.x0 > edge), key=lambda o: (round(o.yc), o.x0))
            said = "".join(o.text for o in band).replace("\u00ad", "").replace(" ", "").lower()
            if w.text == "86" and "17%" in said or SAYS[w.text] not in said:
                raise Unfit("kz", w.text)
            found.setdefault(w.text, []).append(rows[i][0])
    for kz in KZ:
        if len(found.get(kz, ())) != 1:
            raise Unfit("kz", kz)
    lines = {kz: found[kz][0] for kz in KZ}
    if lines["73"] != lines["74"] or len(set(lines.values())) != len(KZ) - 1:
        raise Unfit("lines")
    return {"year": int(next(iter(pages[0][0]))), "lines": lines}
