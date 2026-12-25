"""DATEV's standard charts of accounts SKR03 and SKR04: which of the two a list of accounts uses, and how long its account
numbers are.

Facts only (which range of numbers stands for what), written for Kontor -- no account list of anybody else's is part of it.
Everything here works on the four-digit number: a company may keep longer ones (84000, 840000 for 8400), and customers' and
suppliers' accounts have one digit more than the general ones (10000 beside 8400)."""
from __future__ import annotations

import re
from typing import Dict, Iterable, List, Tuple

CHARTS = ("SKR03", "SKR04")
DIGITS = range(4, 9)                                     # how long a general account's number may be (DATEV: 4 to 8)

# What an account is called says where it stands in each chart: (words of its name, how its number begins in SKR03, in SKR04).
# Only names whose places in the two charts do not overlap.
_VOTES = [(re.compile(p), a, b) for p, a, b in (
    (r"^erloese\b|umsatzerloese|^erloes ", ("8",), ("4",)),
    (r"wareneingang|wareneinkauf|einkauf (von )?waren|fremdleistung", ("3", "31"), ("5",)),
    (r"gehaelter|^loehne|loehne und gehaelter|aushilfsloehne|gesetzliche sozial|soziale aufwendungen", ("41",), ("60", "61")),
    (r"abschreibungen? auf|sofortabschreib", ("48",), ("62",)),
    (r"^miete\b|miete.*unbeweglich|^strom|^reinigung|gas, strom|raumkosten", ("42",), ("63",)),
    (r"^porto|^telefon|buerobedarf|buchfuehrungskosten|rechts- und beratung|nebenkosten des geldverkehr|abschluss- und pruef", ("49",), ("68",)),
    (r"bewirtung|reisekosten|^werbekosten|geschenke", ("46",), ("66",)),
    (r"^versicherungen|^beitraege", ("43",), ("64",)),
    (r"kfz-|fahrzeugkosten|laufende kfz", ("45",), ("65",)),
    (r"zinsaufwendungen|zinsen fuer|zinsertraege|zinsen und aehnl", ("21", "26"), ("71", "73")),
    (r"^(abziehbare )?vorsteuer|^aufzuteilende vorsteuer", ("15",), ("14",)),
    (r"^umsatzsteuer", ("17",), ("38",)),
    (r"^kasse\b", ("10",), ("16",)),
    (r"^bank\b|sparkasse|volksbank|postbank", ("11", "12"), ("17", "18")),
    (r"geldtransit", ("13",), ("14",)),
    (r"forderungen aus l", ("14",), ("12",)),
    (r"verbindlichkeiten aus l", ("16",), ("33",)),
    (r"verbindlichkeiten aus lohn|verbindlichkeiten aus steuer|verbindlichkeiten.*sozial", ("17",), ("37",)),
    (r"gezeichnetes kapital|stammkapital|kapitalruecklage|gewinnvortrag|verlustvortrag", ("08",), ("29",)),
    (r"rueckstellung", ("09",), ("30",)),
    (r"^(edv-)?software|^pkw|^lkw|bueroeinrichtung|ladeneinrichtung|geschaeftsausstattung", ("00", "03", "04"), ("01", "05", "06")),
    (r"rechnungsabgrenzung", ("09",), ("19", "39")),
    (r"bestand waren|^waren\b.*bestand|bestand.*handelswaren", ("39",), ("11",)),
    (r"privatentnahme|privateinlage", ("18", "19"), ("21", "22", "25", "26")),
)]


def fold(s: str) -> str:
    return re.sub(r"\s+", " ", s.casefold().replace("ä", "ae").replace("ö", "oe").replace("ü", "ue").replace("ß", "ss")).strip()


def four(no: str, digits: int) -> str:
    """The number of the standard chart behind a company's own: 84000 with five digits -> 8400; noughts lost in front (Excel's
    27 for 0027) are put back. "" for an account longer than general ones are: a customer or a supplier."""
    return "" if len(no) > digits else no.zfill(digits)[:4]


def votes(accounts: Iterable[Tuple[str, str]], digits: int) -> Dict[str, int]:
    """How many accounts (number, name) stand where SKR03 has them, how many where SKR04 does."""
    out = dict.fromkeys(CHARTS, 0)
    for no, name in accounts:
        n = four(no, digits)
        if not n:
            continue
        f = fold(name)
        for word, a, b in _VOTES:
            if word.search(f):
                out["SKR03"] += n.startswith(a)
                out["SKR04"] += n.startswith(b)
                break
    return out


def recognise(accounts: List[Tuple[str, str]], zero: Iterable[int] = ()) -> Tuple[str, int, bool]:
    """(chart, digits of a general account, whether the digits are certain) for a list of (number, name). The chart is "" when
    the names do not tell: then the user says it. The digits: the length under which most names stand where one of the charts
    has them; where no name tells, one of the lengths under which the accounts balance (zero, found by the caller), a
    nought in front, or the length most accounts have."""
    lengths = sorted({len(no) for no, _ in accounts})
    if not lengths:
        return "", 4, False
    tries = []
    for d in DIGITS:
        v = votes(accounts, d)
        best = max(v.values())
        tries.append((best, d in tuple(zero), -d, v))
    best, _, d, v = max(tries, key=lambda t: t[:3])
    if best >= 3:
        other = min(v.values())
        chart = max(CHARTS, key=lambda c: v[c]) if best >= 2 * other + 1 else ""
        return chart, -d, True
    nought = [len(no) for no, _ in accounts if no[0] == "0" and len(no) in DIGITS]
    if nought and len(set(nought)) == 1:
        return "", nought[0], True
    known = [z for z in zero if z in DIGITS]
    if known:
        return "", min(known), True
    counts = {n: sum(1 for no, _ in accounts if len(no) == n) for n in lengths if n in DIGITS}
    return "", max(counts, key=lambda n: (counts[n], -n)) if counts else 4, lengths[-1] <= 4
