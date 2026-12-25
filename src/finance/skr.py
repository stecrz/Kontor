"""DATEV's standard charts of accounts SKR03 and SKR04: which of the two a list of accounts uses, how long its account
numbers are, and which item of the balance sheet or income statement each account belongs to.

Facts only (which range of numbers stands for what), written for Kontor -- no account list of anybody else's is part of it.
Everything here works on the four-digit number: a company may keep longer ones (84000, 840000 for 8400), and customers' and
suppliers' accounts have one digit more than the general ones (10000 beside 8400)."""
from __future__ import annotations

import bisect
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


# -- what an account belongs to ----------------------------------------------------------------------------------------------
# The items of the balance sheet (HGB § 266) and of the income statement (total cost method, § 275 Abs. 2), in their order; the side an
# item stands on: "a" assets, "e" equity, "l" liabilities, "p" profit and loss.
POSTS: Dict[str, str] = {
    "intangible": "a", "tangible": "a", "financial": "a",
    "stock": "a", "receivables": "a", "receivables_group": "a", "receivables_other": "a", "securities": "a", "cash": "a",
    "prepaid": "a", "tax_asset": "a",
    "capital": "e", "reserves": "e", "retained": "e", "partners": "e",
    "special": "l", "provisions": "l",
    "bonds": "l", "loans_bank": "l", "advances": "l", "payables": "l", "payables_group": "l", "payables_partners": "l", "loans_other": "l", "payables_other": "l",
    "deferred": "l", "tax_liability": "l",
    "revenue": "p", "stock_change": "p", "own_work": "p", "other_income": "p", "material": "p", "personnel": "p",
    "depreciation": "p", "write_current": "p", "other_expense": "p",
    "invest_income": "p", "interest_income": "p", "write_financial": "p", "interest_expense": "p", "transfer": "p",
    "income_tax": "p", "other_tax": "p",
}
# Accounts that stand on the side their balance says: a bank account overdrawn is a debt to the bank; clearing accounts, and input
# and output tax together (one claim on the tax office, or one debt to it).
SIDED: Dict[str, Tuple[str, str]] = {"bank": ("cash", "loans_bank"), "clearing": ("receivables_other", "payables_other"), "vat": ("receivables_other", "payables_other")}

# first number of a stretch -> the item of all accounts from there on ("" none: the user says it)
_SKR03 = """
0001 intangible 0050 tangible 0500 financial 0600 bonds 0630 loans_bank 0700 payables_group 0730 payables_partners 0764 loans_other
0800 capital 0830 receivables_other 0840 reserves 0860 retained 0870 partners 0890 payables_partners 0900 partners 0920 payables_partners 0930 special
0950 provisions 0968 tax_liability 0969 provisions 0980 prepaid 0983 tax_asset 0984 prepaid 0987 deferred 0992 tangible 0993 deferred 0996 receivables
1000 cash 1100 bank 1300 receivables 1310 receivables_group 1327 securities 1330 cash 1340 securities 1350 receivables_other 1360 cash 1370 clearing
1400 receivables 1470 receivables_group 1490 receivables 1500 receivables_other 1510 stock 1519 receivables_other 1528 vat 1530 receivables_other
1545 vat 1547 receivables_other 1548 vat 1549 receivables_other 1556 vat 1590 clearing 1594 receivables_group
1600 payables 1630 payables_group 1650 payables 1665 payables_partners 1691 payables_other 1705 loans_other 1709 payables_other 1710 advances 1723 payables_other
1755 clearing 1759 payables_other 1760 vat 1792 clearing 1794 payables_other 1800 partners
2000 other_expense 2100 interest_expense 2150 other_expense 2200 income_tax 2285 other_tax 2290 other_expense 2315 other_income 2320 other_expense
2375 other_tax 2380 other_expense 2430 write_current 2450 other_expense 2490 transfer 2495 retained
2500 other_income 2600 invest_income 2650 interest_income 2660 other_income 2670 interest_income 2700 other_income 2790 transfer 2795 retained
2890 other_expense
3000 material 3970 stock 3990 material
4000 material 4100 personnel 4139 other_expense 4140 personnel 4200 other_expense 4320 income_tax 4330 other_expense 4340 other_tax 4360 other_expense 4510 other_tax
4511 other_expense 4815 depreciation 4866 write_financial 4880 write_current 4885 other_expense 4890 write_current 4891 other_expense
5000 - 7000 stock
8000 revenue 8590 other_income 8650 interest_income 8661 other_income 8700 revenue 8800 other_expense 8820 other_income 8900 revenue 8906 other_income 8910 revenue
8918 other_income 8919 revenue 8920 other_income 8940 revenue 8960 stock_change 8990 own_work
9000 -"""
_SKR04 = """
0001 - 0050 capital 0095 intangible 0200 tangible 0800 financial
1000 stock 1200 receivables 1260 receivables_group 1298 receivables_other 1370 clearing 1376 vat 1378 receivables_other 1396 vat 1398 receivables_other
1400 vat 1435 receivables_other 1460 cash 1470 clearing 1480 vat 1490 clearing 1500 securities 1550 cash 1700 bank 1900 prepaid 1950 tax_asset
2000 partners 2020 payables_partners 2030 partners 2070 payables_partners 2080 partners 2900 capital 2920 reserves 2970 retained 2980 special
3000 provisions 3065 tax_liability 3070 provisions 3100 bonds 3150 loans_bank 3250 advances 3300 payables 3400 payables_group
3500 payables_other 3510 payables_partners 3520 loans_other 3550 payables_other 3560 loans_other 3570 payables_other 3630 clearing 3635 payables_other
3640 payables_partners 3656 payables_other 3695 clearing 3700 payables_other 3790 clearing 3796 payables_other 3800 vat
3900 deferred 3950 tangible 3951 deferred
4000 revenue 4630 other_income 4670 revenue 4680 other_income 4690 revenue 4800 stock_change 4820 own_work 4830 other_income
5000 material 6000 personnel 6200 depreciation 6270 write_current 6300 other_expense
7000 invest_income 7100 interest_income 7190 transfer 7200 write_financial 7300 interest_expense 7390 transfer
7400 other_income 7500 other_expense 7600 income_tax 7650 other_tax 7700 retained 7800 -
9000 -"""


def _stretches(text: str) -> Tuple[List[int], List[str]]:
    words = text.split()
    return [int(w) for w in words[::2]], ["" if w == "-" else w for w in words[1::2]]


_ITEMS = {"SKR03": _stretches(_SKR03), "SKR04": _stretches(_SKR04)}


def post_of(chart: str, four_: str) -> str:
    """What an account belongs to in its chart: an item of POSTS or one of SIDED; "" when the chart leaves it free (cost centres, statistics,
    accounts carried forward) or is not known."""
    if chart not in _ITEMS or not four_.isdigit():
        return ""
    starts, items = _ITEMS[chart]
    i = bisect.bisect_right(starts, int(four_)) - 1
    return items[i] if i >= 0 else ""
