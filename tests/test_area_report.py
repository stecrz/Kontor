"""The monthly and yearly report of an area as a PDF (area_report.py: its figures; area_report_pdf.py: the paper): every figure on
it is the one the balance sheet and the cash flow show, to the cent; every table adds up, whatever is summed up as "Übrige";
unknown balances stand as "unbekannt", never as the balance carried back; the sentences say only what the figures hold; one or
two A4 pages, nothing over anything, nothing outside the margins -- in worlds of bookings and in made-up areas of every size. The
service (only closed periods, the preview keeps nothing, made after the click, never over a file, never in the demo). All names
and amounts are made up."""
import itertools
import json
import os
import random
import re
import shutil
import sys
import tempfile
import unittest
from datetime import date, timedelta
from unittest import mock
from urllib.parse import urlencode

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
__import__("program")  # the program's parts on the path (src/<area>/), also when run alone
import area_report as A            # noqa: E402
import area_report_pdf as R        # noqa: E402
import core                        # noqa: E402
import data_worlds                 # noqa: E402
import deadlines as D              # noqa: E402
import fixtures as F               # noqa: E402
import investments                 # noqa: E402
import pdf_fonts as PF             # noqa: E402
import pdf_write as P              # noqa: E402
import report                      # noqa: E402
import service                     # noqa: E402
import test_cashflow as C          # noqa: E402  (areas from bookings)
import test_data_worlds as DW      # noqa: E402  (a whole Kontor on a made-up world)
import test_letters as L           # noqa: E402  (reading a PDF back)
import test_worlds as W            # noqa: E402
from i18n import tr                # noqa: E402
from receipts import Belege        # noqa: E402
T = L.T                            # (the test service: test_letters)

MADE = date(2026, 12, 25)
ALL = list(A.SECTIONS)
ROLES = {k: v[2] for k, v in C.ACCOUNTS.items()}
CONFIG = core.merged_config({"balance": {"roles": ROLES}})
AMOUNT = re.compile(r"[+-]?\d{1,3}(?:\.\d{3})*,\d\d")


def value(s):
    """A cell read back: cents, None for "unbekannt", "" for what is no amount ("–")."""
    if s == R.UNKNOWN:
        return None
    m = AMOUNT.fullmatch(s)
    return int(s.replace(".", "").replace(",", "").replace("+", "")) if m else ""


def pages_of(pdf):
    """The text runs of each page, whatever its fonts."""
    return [runs for runs, _ in L.any_pages(pdf)] if b"/Type0" in pdf else L.pages(pdf)


def read(pdf):
    """Each report of the PDF: {"pages": n, "head": [texts], section title: [(set in?, bold?, name, [cells])]} -- the scale of the
    charts left out."""
    out, title = [], None
    for runs in pages_of(pdf):
        foot = [r[2] for r in runs if re.fullmatch(r"Seite \d+ von \d+", r[2])]
        n, of = map(int, re.findall(r"\d+", foot[0]))
        if n == 1:
            out.append({"pages": of, "head": []})
            title = "head"
        rep, rows = out[-1], {}
        for x, y, t, size, bold in runs:
            if t in foot or size == 6.8 or y < R.FOOT - 13:
                continue
            if bold and size == 10.5:
                title, rows = t, {}
                rep.setdefault(title, [])
                continue
            if title == "head":
                rep["head"].append(t)
                continue
            if y not in rows:
                rows[y] = [x > R.LEFT + 4, bold, t, [], y, size] if x < R.LEFT + 12 else [False, bold, "", [t], y, size]
                rep[title].append(rows[y])
            else:
                rows[y][3].append(t)
    for rep in out:                                          # a name's second line belongs to its row (its amounts stand beside the first)
        for title in [k for k in rep if k not in ("pages", "head")]:
            got = []
            for r in rep[title]:
                last = got[-1] if got else None
                if last and last[3] and not r[3] and r[:2] == last[:2] and r[5] == last[5] and 0 < last[4] - r[4] < r[5] * 1.55:
                    last[2] += " " + r[2]
                    last[4] = r[4]
                else:
                    got.append(r)
            rep[title] = [tuple(r[:4]) for r in got]
    return out


def rows_of(rep, start):
    """The rows with amounts of the section whose title starts so: [(set in?, bold?, name, [cents or None])]."""
    got = next((v for k, v in rep.items() if k.startswith(start)), None)
    return None if got is None else [(a, b, n, [value(c) for c in cs]) for a, b, n, cs in got if cs and any(value(c) != "" for c in cs)]


def col(rows, i, pick):
    """The sum of a column over the rows picked -- None: one of them is unknown."""
    vals = [r[3][i] for r in rows if pick(r) and r[3][i] != ""]
    return None if None in vals else sum(vals)


def check_paper(case, pdf, n, at, fonts=None):
    """Any report: at most two pages each, page n of m, every line within the page's margins, nothing over anything (fonts: the
    ones embedded, else Helvetica)."""
    ps, w = pages_of(pdf), fonts or P.HELVETICA
    reps = read(pdf)
    case.assertEqual(len(reps), n, at)
    case.assertEqual(sum(r["pages"] for r in reps), len(ps), at)
    for r in reps:
        case.assertLessEqual(r["pages"], R.MAX_PAGES, at)
    for runs in ps:
        for x, y, t, size, bold in runs:
            case.assertGreaterEqual(x, R.LEFT - 0.02, (at, t))
            case.assertLessEqual(x + P.width(t, size, bold, w[1 if bold else 0]), P.PAGE_W - R.RIGHT + 0.1, (at, t))
            case.assertTrue(R.FOOT - 23 <= y <= P.PAGE_H - R.TOP, (at, t, y))
    case.assertEqual(L.overlaps(ps, w), [], at)
    return reps


def check_wealth(case, ds, f, rep, at):
    """The balance sheet of the dataset stands on the paper: each position and total to the cent, unknown where a balance is."""
    rows = rows_of(rep, "Vermögen und Schulden")
    bal, months = ds["balance"], [m for m in ds["months"] if m < ds["actual_until"]]
    ends = f["wealth"]["cols"]
    lost = lambda mk, pick=lambda r: True: any(mk < unknown_until(ds, r) for r in bal["rows"] if not r["group"] and pick(r))
    c = lambda v: int(round((v or 0) * 100))

    def want(series, pick):
        vals = [None if mk not in months or lost(mk, pick) else c(series.get(mk)) for mk in ends]
        there = [mk >= months[0] for mk in ends]
        diff = lambda a, b: None if a is None or b is None else a - b
        if f["kind"] == "month":
            return [vals[0]] + [diff(vals[0], v) for v, ok in zip(vals[1:], there[1:]) if ok]
        return [vals[0]] + ([vals[1], diff(vals[0], vals[1])] if there[1] else [])
    got = {n: v for a, b, n, v in rows if not a}
    case.assertEqual(got["Nettovermögen"], want(bal["net_worth"], lambda r: True), at)
    if "Summe Vermögen" in got:
        case.assertEqual(got["Summe Vermögen"], want(bal["assets"], lambda r: r["role"] != "liabilities"), at)
        case.assertEqual(got["Verbindlichkeiten"], want(bal["liabilities_side"], lambda r: r["role"] == "liabilities"), at)
    for g in bal["rows"]:
        if g["group"] and R.ROLES_DE[g["role"]] in got:
            case.assertEqual(got[R.ROLES_DE[g["role"]]], want(g["amounts"], lambda r, role=g["role"]: r["role"] == role), (at, g["role"]))
        elif g["group"]:                                       # (left out only where there is nothing at any of the dates)
            case.assertFalse([mk for mk in ends if mk in months and (c(g["amounts"].get(mk)) or lost(mk, lambda r: r["role"] == g["role"]))], (at, g["role"]))
    # adding up on the paper: the positions to the sum, the accounts of a position to it, assets and debts to the net worth
    main = [r for r in rows if not r[0]]
    k = next((i for i, r in enumerate(main) if r[2] == "Summe Vermögen"), None)
    top = next(i for i, r in enumerate(main) if r[2] == "Nettovermögen")
    for i in range(len(main[0][3])):
        known = got["Nettovermögen"][i] is not None
        if known:
            case.assertEqual(col(main[:top], i, lambda r: not r[1]), got["Nettovermögen"][i], at)
            if k is not None:
                case.assertEqual(col(main[:k], i, lambda r: True), got["Summe Vermögen"][i], at)
        else:
            case.assertTrue(any(r[3][i] is None for r in main[:top]), at)
        j = 0
        while j < len(rows):
            subs = []
            while j + 1 + len(subs) < len(rows) and rows[j + 1 + len(subs)][0]:
                subs.append(rows[j + 1 + len(subs)])
            if subs:
                case.assertEqual(sum(r[3][i] for r in subs) if all(r[3][i] is not None for r in subs) else None, rows[j][3][i], (at, rows[j][2]))
            j += 1 + len(subs)


def check_cash(case, ds, f, rep, at):
    """The cash flow of the dataset stands on the paper: each section's sum over the period, the average of the months before it to
    the cent, and the rows add up in every column -- to the change of cash the balance sheet shows."""
    rows = rows_of(rep, "Geldfluss")
    got = {n: v for a, b, n, v in rows if not a}
    c = lambda v: int(round((v or 0) * 100))
    secs = {s["name"]: s["rows"] for s in ds["cashflow"]["sections"]}
    over = lambda sec, ms: sum(c(z["amounts"].get(m)) for z in secs.get(sec, []) for m in ms)
    have = [m for m in ds["months"] if m < ds["actual_until"]]
    mine = [m for m in have if m.startswith(f["period"])]
    names = {"Einnahmen": "income", "Ausgaben": "expenses", "Investitionen": "investing", "Finanzierung": "financing"}
    for n, sec in names.items():
        case.assertEqual(got[n][0], over(sec, mine), (at, n))
    # every line that has something in it stands there, and says what the rows of its kind come to
    inside = {n: v for a, b, n, v in rows if a}
    cols = [c["months"] for c in f["cash"]["cols"] if c["n"]]
    for n, sec, kind in (("davon Kapitalerträge", "investing", "capital_income"), ("davon neue Darlehen", "financing", "drawdown"), ("davon Tilgung", "financing", "repayment"),
                         ("davon Zinsen", "financing", "interest"), ("Ungeklärte Umbuchungen", "unclear", None)):
        sums = [sum(c(z["amounts"].get(m)) for z in secs.get(sec, []) if kind in (None, z["kind"]) for m in ms) for ms in cols]
        line = (inside if kind else got).get(n)
        case.assertEqual(line[0] if line else 0, sums[0], (at, n))
        case.assertTrue(line or all(abs(x) <= len(ms) for x, ms in zip(sums, cols)), (at, n))          # (an average below half a cent is none)
    rec = ds["cashflow"]["reconciliation"]
    if all(m in rec for m in mine):
        case.assertEqual(got["Zahlungsfluss gesamt"][0], sum(c(rec[m]["cash_flow_sum"]) for m in mine), at)
    # the change of cash: as the balance sheet has it -- unknown in every column where a balance of cash is unknown at an end of it
    since = [unknown_until(ds, r) for r in ds["balance"]["rows"] if not r["group"] and r["role"] == "cash"]
    known = [all(m in rec and all(A.before(m) >= x for x in since) for m in ms) for ms in cols]
    if "Veränderung der Zahlungsmittel" in got:
        for i, ok in enumerate(known):
            case.assertEqual((got["Abgleich mit der Bilanz"][i] is not None, got["Veränderung der Zahlungsmittel"][i] is not None), (ok, ok), (at, i))
    if known[0]:
        change = got.get("Veränderung der Zahlungsmittel", got["Zahlungsfluss gesamt"])[0]
        case.assertEqual(change, sum(c(rec[m]["delta_cash"]) for m in mine), at)
    for i in range(len(rows[0][3])):
        v = {n: x[i] for n, x in got.items()}
        case.assertEqual(v["Überschuss"], v["Einnahmen"] + v["Ausgaben"], at)
        case.assertEqual(v["Zahlungsfluss gesamt"], v["Überschuss"] + v["Investitionen"] + v["Finanzierung"] + v.get("Ungeklärte Umbuchungen", 0), at)
        if v.get("Abgleich mit der Bilanz") is not None:
            case.assertEqual(v["Veränderung der Zahlungsmittel"], v["Zahlungsfluss gesamt"] + v["Abgleich mit der Bilanz"], at)
    if f["kind"] == "month":
        n0 = A.month_no(f["period"])
        past = [m for m in have if n0 - 12 <= A.month_no(m) < n0]
        case.assertEqual(f["cash"]["cols"][1]["months"], past, at)
        if past:
            for n, sec in names.items():
                case.assertLess(abs(got[n][1] - over(sec, past) / len(past)), 1.0, (at, n))
        old = A.month_of(n0 - 12)
        case.assertEqual(len(rows[0][3]), 1 + bool(past) + (old in have), at)
        if old in have:
            case.assertEqual(got["Überschuss"][-1], over("income", [old]) + over("expenses", [old]), at)
    else:
        y = str(int(f["period"]) - 1)
        was = [m for m in have if m[:4] == y]
        case.assertEqual(len(rows[0][3]), 3 if len(was) == 12 else 1, at)
        if len(was) == 12:
            for n, sec in names.items():
                case.assertEqual(got[n][1:], [over(sec, was), over(sec, mine) - over(sec, was)], (at, n))
    # what differs most: every column adds up to the surplus above, the largest first
    dv = rows_of(rep, "Größte Abweichungen")
    if f["deviations"] and dv:
        case.assertEqual((dv[-1][1], dv[-1][2]), (True, "Überschuss"), at)
        for i in range(3):
            case.assertEqual(col(dv[:-1], i, lambda r: True), dv[-1][3][i], at)
        case.assertEqual(dv[-1][3], got["Überschuss"][:2] + [got["Überschuss"][0] - got["Überschuss"][1]], at)
        named = [abs(r[3][2]) for r in dv[:-1] if not r[2].startswith("Übrige (")]
        case.assertEqual(named, sorted(named, reverse=True), at)
        for r in dv[:-1]:
            case.assertEqual(r[3][2], r[3][0] - r[3][1], (at, r))


def check_properties(case, f, rep, leases, rent_from, at):
    """Rent due and paid, late, interest and debt per property and together, as its leases and its account have them."""
    rows = rows_of(rep, "Immobilien")
    if not f["properties"]:
        case.assertIsNone(rows, at)
        return
    if len(f["properties"]) > 1:
        case.assertEqual(rows[-1][2], "Summe", at)
        for i in range(len(rows[0][3])):
            case.assertEqual(col(rows[:-1], i, lambda r: True), rows[-1][3][i] or 0 if rows[-1][3][i] is not None else None, (at, i))
    ms, end = f["months"], f["months"][-1]
    for r in f["properties"]:
        ls = leases.get(r["id"]) or []
        if ls and not any("error" in x for x in ls) and ms[0] >= rent_from:
            mine = [m for x in ls for m in x["months"]]
            case.assertEqual(r["due"], sum(A.cents(m["gross"]) for m in mine if m["month"] in ms), at)
            dark = [m["month"] for m in mine if m.get("unknown") and m["month"] <= end]          # (before the bookings known: neither paid nor late)
            case.assertEqual(r["paid"], None if set(dark) & set(ms) else sum(A.cents(m["paid"]) for m in mine if m["month"] in ms), at)
            case.assertEqual(r["late"], None if set(dark) & set(ms) else sum(A.cents(m["gross"]) - A.cents(m["paid"]) for m in mine if m["month"] <= end and m["late"]), at)
            case.assertEqual(r["unseen"], bool(dark), at)
        elif ls:
            case.assertEqual([r["due"], r["paid"], r["late"]], [None] * 3, at)


# what the first sentence says moved the net worth, after "durch" and by itself: (the rows it tells of, the sign of their sum)
MOVED = {"den Überschuss aus Einnahmen und Ausgaben": ("operating", 1), "Überschuss aus Einnahmen und Ausgaben": ("operating", 1), "den Fehlbetrag aus Einnahmen und Ausgaben": ("operating", -1),
         "Fehlbetrag aus Einnahmen und Ausgaben": ("operating", -1), "Kapitalerträge": ("capital_income", 1), "Kosten der Geldanlagen": ("capital_income", -1), "erhaltene Zinsen": ("interest", 1),
         "gezahlte Zinsen": ("interest", -1), "Einlagen und Entnahmen": ("external", 0), "Überträge von Konten in fremder Währung": ("foreign", 1), "Überträge auf Konten in fremder Währung": ("foreign", -1),
         "aufgenommene Darlehen ohne zugeordnetes Konto": ("loans", 1), "die Tilgung von Darlehen ohne zugeordnetes Konto": ("loans", -1), "Tilgung von Darlehen ohne zugeordnetes Konto": ("loans", -1),
         "Aufnahme und Tilgung von Darlehen ohne zugeordnetes Konto": ("loans", 0), "Investitionen ohne zugeordnetes Konto und Rückflüsse daraus": ("saved", 0),
         "Rückflüsse aus Investitionen ohne zugeordnetes Konto": ("saved", 1), "Investitionen ohne zugeordnetes Konto": ("saved", -1), "Wertzuwächse": ("value", 1), "Wertverluste": ("value", -1),
         "Anfangssalden neu erfasster Konten": ("opening", 0), "Korrekturen von Kontoständen": ("correction", 0), "ungeklärte Umbuchungen": ("unclear", 0),
         "Unterschiede zwischen Bilanz und Geldfluss": ("rest", 0)}


def moved(ds, months, out):
    """The change of the net worth over these months by its causes, worked out here from the dataset's rows (without the accounts
    in out)."""
    c, got = lambda v: int(round((v or 0) * 100)), {}
    abroad = [a["id"] for a in ds["balance"]["outside"] if a["role"] == "foreign_currency"]
    for sec in ds["cashflow"]["sections"]:
        for z in sec["rows"]:
            if not z["nw"] or (sec["name"] == "valuation" and z.get("account") in out):
                continue
            k = {"income": "operating", "expenses": "operating", "unclear": "unclear"}.get(sec["name"]) or \
                ({"opening": "opening", "correction": "correction", "no_account": "loans", "no_target": "saved"}.get(z["kind"], "value") if sec["name"] == "valuation" else
                 z["kind"] if z["kind"] in ("interest", "capital_income") else "foreign" if z.get("account") in abroad else "saved" if (sec["name"], z["kind"]) == ("investing", "category") else "external")
            got[k] = got.get(k, 0) + sum(c(z["amounts"].get(m)) for m in months)
    return got


def unknown_until(ds, r):
    """The month an account's balance is known from ("": always, or not there before): the first one carried back, or its opening balance."""
    opened = [min(m for m, v in z["amounts"].items() if abs(v) >= 0.005) for s in ds["cashflow"]["sections"] if s["name"] == "valuation" for z in s["rows"]
              if z["kind"] == "opening" and z.get("account") == r["id"] and any(abs(v) >= 0.005 for v in z["amounts"].values())]
    return max([r.get("projected_before") or ""] + opened)


def check_sentences(case, ds, f, at, on=ALL):
    """One to five sentences, each read back and held against the dataset: which way it went, by how much, through what, compared
    with what -- the words by the signs, not only the amounts."""
    said, bal = R.sentences(f, on), ds["balance"]
    case.assertTrue(1 <= len(said) <= 5 if set(on) - {"summary", "due", "properties", "deviations"} else len(said) <= 5, (at, said))
    c = lambda v: int(round((v or 0) * 100))
    have = [m for m in ds["months"] if m < ds["actual_until"]]
    mine = [m for m in have if m.startswith(f["period"])]
    start, end, month = A.before(mine[0]), mine[-1], f["kind"] == "month"
    leaves = [r for r in bal["rows"] if not r["group"]]
    lost = lambda *ms: {r["id"] for r in leaves if any(m < unknown_until(ds, r) for m in ms)}
    shown = [m for m in (A.before(end, i) for i in range(13)) if m in have]
    eur = r"([+-]?\d{1,3}(?:\.\d{3})*,\d\d) €"
    left = list(said)

    def take(pattern):
        got = [(s, m) for s in left for m in [re.fullmatch(pattern, s, re.S)] if m]
        case.assertLessEqual(len(got), 1, (at, said))
        if got:
            left.remove(got[0][0])
        return got[0][1] if got else None
    # the net worth: up or down, by what
    if "wealth" in on:
        s = left.pop(0)
        out = lost(*shown) if lost(end, *([start] if start in have else [])) else set()
        at_end = {mk: c(bal["net_worth"].get(mk)) - sum(c(r["amounts"].get(mk)) for r in leaves if r["id"] in out) for mk in have}
        case.assertEqual("nbekannt" in s, bool(out), (at, s))
        when = "im %s" % R.month_de(f["period"]) if month else "im Jahr %s" % f["period"]
        if start not in have:
            case.assertEqual(value(re.search(eur, s).group(1)), at_end[end], (at, s))
            case.assertNotRegex(s, "stieg|sank|durch")
            case.assertTrue(out or s.endswith("für die Zeit vor %s liegen keine Stände vor." % R.month_de(have[0])), (at, s))
        else:
            d = at_end[end] - at_end[start]
            # all of it said where it is known, as the table has it -- unknown only what is
            total = None if lost(end) else c(bal["net_worth"].get(end))
            case.assertEqual(f["wealth"]["net_worth"][0], total, at)
            case.assertEqual(s.startswith("Das gesamte Nettovermögen ist unbekannt; ohne "), total is None, (at, s))
            case.assertEqual(s.startswith("Das Nettovermögen beträgt am %s %s €; ohne " % (R.last_day(end), "?" if total is None else P.clean(R.number(total)))), bool(out) and total is not None, (at, s))
            case.assertEqual("(frühere Stände unbekannt)" in s, bool(out) and total is not None, (at, s))
            if not d:
                case.assertIn("%s unverändert bei %s €" % (when, P.clean(R.number(at_end[end]))), s, at)
            else:
                m = re.search(r"(stieg|sank) (?:es )?(.*?) um %s auf %s" % (eur, eur), s)
                case.assertEqual((m.group(1), m.group(2), value(m.group(3)), value(m.group(4))), ("stieg" if d > 0 else "sank", when, abs(d), at_end[end]), (at, s))
                parts = moved(ds, mine, out)
                parts["rest"] = d - sum(parts.values())
                if not out:                                         # (what the page itself cannot explain, nothing else)
                    case.assertEqual(parts["rest"], sum(c(ds["cashflow"]["reconciliation"][m]["unexplained"]) for m in mine), at)
                told = s[m.end():]
                case.assertEqual(bool(told.strip(".")), "cash" in on and not out, (at, s))          # (causes: only of all of it)
                pro, _, contra = told.partition("; gegenläufig: ")
                for text, sign in ((pro, d), (contra, -d)):
                    named = [(k, v) for k, v in re.findall(r"(%s) \((?:saldiert )?%s" % ("|".join(sorted(map(re.escape, MOVED), key=len, reverse=True)), eur), text)]
                    case.assertEqual(bool(named), bool(text.strip(".")), (at, s))
                    for k, v in named:
                        case.assertEqual(value(v), parts[MOVED[k][0]], (at, s))
                        case.assertGreater(value(v) * sign, 0, (at, s))
                        case.assertTrue(MOVED[k][1] * value(v) >= 0, (at, s))
                if "cash" in on and not out:                        # (named first: what counted most that way)
                    first = re.search(eur, pro).group(1)
                    case.assertEqual(value(first), max((v for v in parts.values() if v * d > 0), key=abs), (at, s))
        # cash and debts, none said where the balance sheet has none (one may be there it does not show)
        t = take(r"Die Zahlungsmittel betrugen am (\S+) %s(?: \((?:%s|(unverändert)) zum (Vormonat|Vorjahr)\))?(?:, die Verbindlichkeiten %s(?: \((?:%s (mehr|weniger) als im|(unverändert) zum) (Vormonat|Vorjahr)\))?)?\." % (eur, eur, eur, eur))
        then = A.before(end, 1 if month else 12)
        pos = lambda role, mk: sum(c(r["amounts"].get(mk)) for r in bal["rows"] if r["group"] and r["role"] == role)
        dark = lambda role, mk: mk not in have or bool(lost(mk) & {r["id"] for r in leaves if r["role"] == role})
        if t is None:
            case.assertTrue(len(said) == 5 or dark("cash", end) or dark("liabilities", end), (at, said))
        else:
            case.assertFalse(dark("cash", end) or dark("liabilities", end), (at, said))
            case.assertEqual((t.group(1), value(t.group(2))), (R.last_day(end), pos("cash", end)), (at, said))
            if dark("cash", then):
                case.assertIsNone(t.group(5), (at, said))
            else:
                case.assertEqual((value(t.group(3)) if t.group(3) else 0, t.group(5)), (pos("cash", end) - pos("cash", then), "Vormonat" if month else "Vorjahr"), (at, said))
            now, was = pos("liabilities", end), None if dark("liabilities", then) else pos("liabilities", then)
            if t.group(6):
                case.assertEqual(value(t.group(6)), -now, (at, said))
                case.assertEqual({"mehr": 1, "weniger": -1}.get(t.group(8), 0) * (value(t.group(7)) if t.group(7) else 0), 0 if was is None else was - now, (at, said))
                case.assertEqual(t.group(10), None if was is None else "Vormonat" if month else "Vorjahr", (at, said))
            else:
                case.assertTrue(now > 0 or (was or 0) > 0 or not (now or was), (at, said))
    # income and expenses, against the months before
    if "cash" in on:
        secs = {x["name"]: x["rows"] for x in ds["cashflow"]["sections"]}
        over = lambda sec, ms: sum(c(z["amounts"].get(m)) for z in secs.get(sec, []) for m in ms)
        base = f["cash"]["cols"][1]
        n0 = A.month_no(f["period"]) if month else 0
        past = [m for m in have if n0 - 12 <= A.month_no(m) < n0] if month else [m for m in have if m[:4] == str(int(f["period"]) - 1)]
        past = past if month or len(past) == 12 else []
        m = take(r"Einnahmen von %s standen Ausgaben von %s gegenüber: (.*?)(?:[,;] (.*))?\." % (eur, eur))
        v = over("income", mine) + over("expenses", mine)
        result = lambda x: (("ein Überschuss von %s €" if x > 0 else "ein Fehlbetrag von %s €") % R.number(abs(x))) if x else "weder Überschuss noch Fehlbetrag"
        case.assertEqual((value(m.group(1)), value(m.group(2)), m.group(3)), (over("income", mine), -over("expenses", mine), result(v)), (at, said))
        case.assertEqual(bool(m.group(4)), bool(past), (at, said))
        if past:
            was = base["income"] + base["expenses"]
            case.assertLess(abs(was - (over("income", past) + over("expenses", past)) / (len(past) if month else 1)), 2, at)          # (two averages, each to the cent)
            of = "im Vorjahr" if not month else "im Monat davor" if len(past) == 1 else "im Durchschnitt der %s Monate davor" % (len(past) if len(past) < 12 else "zwölf")
            same = v * was > 0
            case.assertEqual(m.group(4), "wie " + of if v == was else "%s € %s als %s (%s €)" % (R.number(abs(abs(v) - abs(was))), "mehr" if abs(v) > abs(was) else "weniger", of, R.number(abs(was)))
                             if same else "%s %s" % (of, result(was)), (at, said))
    if "deviations" in on:
        m = take(r"Die größte Abweichung liegt bei „(.*)“: %s statt %s (im Durchschnitt|im Monat davor|im Vorjahr)\." % (eur, eur))
        if m:
            top = f["deviations"]["rows"][0]
            case.assertEqual((value(m.group(2)), value(m.group(3)), top["diff"]), (top["now"], top["base"], top["now"] - top["base"]), (at, said))
            case.assertEqual(m.group(4), "im Vorjahr" if not month else "im Monat davor" if f["cash"]["cols"][1]["n"] == 1 else "im Durchschnitt", (at, said))
    if "properties" in on:
        m = take(r"Von der laut Mietverträgen fälligen Miete \(%s\) sind %s eingegangen; (?:(Rückstände aus diesen Verträgen bestehen nicht|in den bekannten Monaten bestehen keine Rückstände)|aus diesen Verträgen sind (?:bis Ende des Zeitraums|in den bekannten Monaten) insgesamt %s rückständig)\." % (eur, eur, eur))
        if m:
            rent = [r for r in f["properties"] if "due" in r]
            case.assertEqual([value(m.group(1)), value(m.group(2)), value(m.group(4)) if m.group(4) else 0], [sum(r[k] for r in rent) for k in ("due", "paid", "late")], (at, said))
            case.assertEqual("in den bekannten Monaten" in m.group(0), any(r["unseen"] for r in rent), (at, said))
    if "due" in on:
        m = take(r"Zu tun.*")
        todo = [x for x in R.due_in(f, on) if x["kind"] != "unread"]
        case.assertEqual(bool(m), bool(todo) and (len(said) < 5 or bool(m)), (at, said))
        case.assertTrue(not m or R.due_text(todo[0]) in m.group(0), (at, said))
    case.assertEqual(left, [], (at, "a sentence nothing here reads"))


def check_report(case, ds, period, invs=(), leases=None, rent_from="", todo=(), fetched=None, at="", sections=None):
    f = A.figures(ds, period, invs, leases, rent_from, todo, fetched)
    pdf = R.build([(f, "", None)], ALL, MADE)
    [rep] = check_paper(case, pdf, 1, at)
    check_wealth(case, ds, f, rep, at)
    check_cash(case, ds, f, rep, at)
    check_properties(case, f, rep, leases or {}, rent_from, at)
    check_sentences(case, ds, f, at)
    for some in ([x for x in ALL if x != "cash"], ["summary", "wealth"], ["summary", "cash", "due"], ["summary", "properties", "due"]) + ((sections,) if sections else ()):
        check_sentences(case, ds, f, at, some)
    case.assertEqual(rep["head"][0].split()[0], P.clean(f["area"]["name"]).split()[0][:len(rep["head"][0].split()[0])], at)
    case.assertEqual(pdf, R.build([(f, "", None)], ALL, MADE), at)                       # the same figures, the same bytes
    if sections:                                                                        # only what was chosen, nothing told of the rest
        [part] = check_paper(case, R.build([(f, "#336699", None)], R.chosen(sections), MADE), 1, at)
        titles = {"summary": "Das Wichtigste", "wealth": "Vermögen und Schulden", "cash": "Geldfluss", "deviations": "Größte Abweichungen", "properties": "Immobilien", "due": "Was ansteht"}
        for s, t in titles.items():
            has = any(k.startswith(t) for k in part)
            case.assertFalse(has and s not in sections, (at, s))
            if s in sections and s not in ("summary", "deviations", "properties"):
                case.assertTrue(has, (at, s))
        rules = [fn for sec, fns in (("wealth", (R._s_wealth, R._s_cash_debts)), ("cash", (R._s_cash,)), ("deviations", (R._s_deviation,)), ("properties", (R._s_rent,)),
                                     ("due", (R._s_due,))) if sec not in sections for fn in fns]
        hidden = {fn(f, set(ALL)) for fn in rules} - {""}
        case.assertFalse(hidden & set(R.sentences(f, sections)), at)
        if "wealth" not in sections:                                                     # (an account by its name: only where the report names accounts)
            notes = " ".join(r[2] for r in part.get("Hinweise zu den Daten", []))
            case.assertNotRegex(notes, r"\(\d\d\.\d\d\.\d{4}\)", at)
        if not {"cash", "deviations"} & set(sections):
            case.assertNotIn("Umsätze ohne Kategorie", " ".join(r[2] for r in part.get("Hinweise zu den Daten", [])), at)
        if "properties" not in sections:
            todo = " ".join(r[2] for k, rows in part.items() if k.startswith("Was ansteht") for r in rows)
            case.assertNotRegex(todo, "Miete|Mietstufe|Indexmiete|Nebenkosten|Zinsbindung", at)
    return f, rep


# -- a made-up area of any size: a dataset as report.build_dataset hands it out, its parts drawn at random and made to agree -------
WORDS = ["Muster", "Beispiel", "Haus", "Parkweg", "Straße", "GbR", "&", "Söhne", "Lager", "Depot", "Verwaltung", "12a", "(alt)", "„Eck“", "Ökostrom"]


def made_up(rnd, big=False):
    """(dataset, investments, leases, todo, fetched)"""
    say = lambda n: " ".join(rnd.choice(WORDS) for _ in range(rnd.randint(1, n))) if rnd.random() < 0.96 else rnd.choice(("X" * 70, "Ä" * 200, "?", "a"))
    today = date(rnd.randint(2024, 2028), rnd.randint(1, 12), rnd.randint(1, 28))
    now = today.year * 12 + today.month - 1
    months = [A.month_of(now - i) for i in range(rnd.choice((1, 2, 7, 13, 14, 30, 40)), -1, -1)]
    most = rnd.choice((10 ** 4, 10 ** 7, 10 ** 9, 10 ** 12))
    cash = lambda: rnd.choice((0, 1, rnd.randint(-most, most), rnd.randint(-most, most))) / 100
    roles = [r for r in report.ROLES if r not in report.OFF_BALANCE]
    accs = []
    for i in range(rnd.choice((1, 3, 12, 60)) if not big else 80):
        role = rnd.choice(roles)
        amounts = {m: None if j < 2 and rnd.random() < 0.1 else (-abs(cash()) if role == "liabilities" and rnd.random() < 0.95 else abs(cash())) for j, m in enumerate(months)}
        a = {"id": "a%d" % i, "name": say(5), "group": False, "role": role, "liabilities_side": role == "liabilities", "amounts": amounts, "projected_before": None,
             "history_source": "balances" if i % 9 == 8 else "transactions"}
        if role == "securities" and rnd.random() < 0.4:
            a["projected_before"] = rnd.choice(months)
        accs.append(a)
    rows, r2 = [], lambda v: round(v, 2)
    total = lambda pick: {m: r2(sum((a["amounts"][m] or 0) for a in accs if pick(a))) for m in months}
    for role in roles:
        mine = [a for a in accs if a["role"] == role]
        if mine:
            rows += [{"id": "pos:" + role, "name": role, "group": True, "role": role, "amounts": total(lambda a: a["role"] == role)}] + mine
    nw = total(lambda a: True)
    liquid = total(lambda a: a["role"] == "cash")
    sections = []
    cats = ["%s / %s" % (say(2), say(3)) for _ in range(rnd.choice((1, 5, 40)))] + [""]
    for sec in report.SECTIONS:
        zs = []
        for i in range(rnd.randint(0, 6)):
            det = [{"category": c, "amounts": {m: cash() for m in months}} for c in rnd.sample(cats, rnd.randint(0, len(cats)))] if sec in ("income", "expenses", "investing", "financing") else []
            kind = {"valuation": rnd.choice(("account", "depot", "account", "depot", "opening", "correction", "no_account", "no_target")), "financing": rnd.choice(("interest", "repayment", "drawdown", "external")),
                    "investing": rnd.choice(("account", "capital_income", "external", "category", "foreign"))}.get(sec, "category")
            zs.append({"row": rnd.choice((say(3), "Ohne Kategorie")) + str(i) * (rnd.random() < 0.9), "group": say(2), "kind": kind, "account": rnd.choice([a["id"] for a in accs]) if sec == "valuation" else None,
                       "nw": sec not in ("investing", "financing") or kind in ("interest", "capital_income", "external", "category", "foreign"), "details": det,
                       "amounts": {m: r2(sum(d["amounts"][m] for d in det) + rnd.choice((0, 0, cash()))) if det else cash() for m in months}})
            z = zs[-1]
            if kind == "opening":
                one = rnd.choice(months)
                z["amounts"] = {m: v if m == one else 0.0 for m, v in z["amounts"].items()}
            elif kind in ("no_account", "no_target"):
                z["account"] = None
            elif kind == "foreign":
                z.update(kind="external", account="x1")
        sections.append({"name": sec, "rows": zs})
    rec = {}
    for p, m in zip(months, months[1:]):
        explained = r2(sum(z["amounts"][m] for s in sections for z in s["rows"] if z["nw"]))
        flow = r2(sum(z["amounts"][m] for s in sections if s["name"] in report.CASH_SECTIONS for z in s["rows"]))
        gap = r2(r2(liquid[m] - liquid[p]) - flow)
        rec[m] = {"delta_nw": r2(nw[m] - nw[p]), "explained": explained, "unexplained": r2(r2(nw[m] - nw[p]) - explained), "delta_cash": r2(liquid[m] - liquid[p]),
                  "cash_flow_sum": flow, "diff_cash": gap, "reasons_cash": [[rnd.choice(list(R.GAPS_DE)), gap, ""]] if gap else []}
    out = [{"id": "x1", "name": say(3), "role": "foreign_currency", "currency": "USD", "amounts": {m: 5.0 for m in months}}] * (rnd.random() < 0.3)
    out += [{"id": "x2", "name": say(3), "role": "contingent", "currency": "EUR", "amounts": {m: abs(cash()) for m in months}}] * (rnd.random() < 0.3)
    ds = {"months": months, "actual_until": months[-1], "today": today.isoformat(), "area": {"id": "b1", "name": say(6), "kind": "company"},
          "balance": {"rows": rows, "net_worth": nw, "assets": total(lambda a: a["role"] != "liabilities"), "liabilities_side": total(lambda a: a["role"] == "liabilities"), "outside": out},
          "cashflow": {"sections": sections, "reconciliation": rec},
          "plan_figures": {"below_zero": {"month": A.month_of(now + 3), "amount": -abs(cash()) - 0.01} if rnd.random() < 0.3 else None}}
    invs, leases, charges = [], {}, {}
    debts = [a["id"] for a in accs if a["role"] == "liabilities"]
    for i in range(rnd.choice((0, 1, 4, 30))):
        pid = "im%d" % i
        invs.append({"id": "property:" + pid, "kind": "property", "property": pid, "name": say(4), "area": "b1", "accounts": [], "loans": debts[i:i + 1], "categories": [cats[i % len(cats)]] if rnd.random() < 0.5 and cats[i % len(cats)] else []})
        if rnd.random() < 0.8:
            leases[pid] = []
            for _ in range(rnd.randint(1, 4)):
                if rnd.random() < 0.03:
                    leases[pid].append({"id": "l", "tenant": "Mieter", "error": "net"})
                    continue
                ms, dark = [], rnd.choice((0, 0, 0, rnd.randint(1, len(months))))          # (the first months before the bookings known)
                for m in months:
                    g = abs(cash())
                    p = rnd.choice((g, g, g, 0, r2(g / 2)))
                    late, unknown = g - p > 0.005 and m < months[-1], g - p > 0.005 and m in months[:dark]
                    ms.append({"month": m, "due": m + "-03", "gross": g, "paid": p, "open": r2(g - p), "late": late and not unknown, "unknown": unknown})
                leases[pid].append({"id": "l", "tenant": "Mieterin Geheim", "months": ms, "late": [x["month"] for x in ms if x["late"]],
                                    "index": {"reached": True, "earliest": A.month_of(now + 2)} if rnd.random() < 0.2 else None, "percent": None,
                                    "notice": {"month": A.month_of(now + 1), "by": today.isoformat(), "late": rnd.random() < 0.5} if rnd.random() < 0.2 else None,
                                    "steps": [{"from": A.month_of(now), "net": 5.0, "begun": True}] if rnd.random() < 0.2 else []})
        if rnd.random() < 0.3:
            charges[pid] = [{"lease": "l", "tenant": "Mieterin Geheim", "period": "2025-01", "to": "2025-12", "deadline": "2026-12-31", "overdue": rnd.random() < 0.5}] * rnd.randint(1, 3)
    rem = {"vat": [{"area": "b1", "name": "x", "overdue": [{"key": "2026-09", "due": "2026-11-10"}], "open": [{"key": "2026-Q4", "due": "2027-01-10"}], "changed": [{"key": "2026-08", "due": "2026-10-10"}]}] * (rnd.random() < 0.5)
           + [{"area": "b2", "name": "y", "overdue": [{"key": "2020-01", "due": "2020-02-10"}]}],
           "fixed_rate": [{"property": "im0", "name": "x", "loan": say(4), "until": A.month_of(now + 5)}]}
    props = {v["property"]: v["name"] for v in invs}
    dates = [D.item(k, "%s:%d:%d" % (say(8), i, today.year), today + timedelta(days=rnd.randint(-40, 200)), say(20), "Mieterin Geheim", rnd.choice((None, -r2(rnd.uniform(0, 9e5)))),
                    area=rnd.choice(("b1", "b1", "b2")), property=rnd.choice(("", "im0", "im1")), overdue=rnd.random() < 0.3, month_only=rnd.random() < 0.4) for i in range(rnd.choice((0, 3, 12))) for k in [rnd.choice(D.KINDS)]]
    todo = A.due("b1", ds, today, rem, charges, leases, props, dates=dates, unread=rnd.random() < 0.1)
    fetched = {"accounts": [{"uuid": a["id"], "name": a["name"], "kind": rnd.choice(("online", "offline")), "time": rnd.choice((None, "2020-01-01 08:00", today.isoformat() + " 07:30"))} for a in accs]}
    return ds, invs, leases, todo, fetched


def any_period(rnd, ds):
    got = A.periods([ds])
    kind = rnd.choice(["month", "month", "year"]) if got["year"] else "month"
    return rnd.choice(got[kind][:3] + got[kind])


class Sample(unittest.TestCase):
    """The figures of a small area, each worked out by hand."""

    def ds(self, **more):
        months = [A.month_of(A.month_no("2025-09") + i) for i in range(15)]                # 2025-09 .. 2026-11 (running)
        n = len(months)
        run = lambda a, step: {m: round(a + step * i, 2) for i, m in enumerate(months)}
        giro, depot, loan = run(10000, 100), run(50000, 0), run(-200000, 500)
        depot["2026-10"] = depot["2026-11"] = 51000.55
        flat = lambda v, **at: dict({m: v for m in months}, **{k.replace("_", "-")[1:]: x for k, x in at.items()})
        rows = [{"id": "pos:cash", "group": True, "role": "cash", "amounts": giro}, {"id": "g", "name": "Giro", "group": False, "role": "cash", "amounts": giro},
                {"id": "pos:securities", "group": True, "role": "securities", "amounts": depot}, {"id": "d", "name": "Depot", "group": False, "role": "securities", "amounts": depot, "projected_before": more.get("since")},
                {"id": "pos:liabilities", "group": True, "role": "liabilities", "amounts": loan}, {"id": "l", "name": "Hausdarlehen", "group": False, "role": "liabilities", "amounts": loan}]
        nw = {m: round(giro[m] + depot[m] + loan[m], 2) for m in months}
        cat = lambda c, a: {"category": c, "amounts": a}
        rent, costs = flat(2000.0), flat(-900.0, _2026_10=-1200.0)
        inc = {"row": "Vermietung", "kind": "category", "nw": True, "amounts": rent, "details": [cat("Miete / Weg", rent)]}
        exp = {"row": "Objektkosten", "kind": "category", "nw": True, "amounts": costs, "details": [cat("Kosten / Weg", {m: v + 100 for m, v in costs.items()})]}
        fin = [{"row": "Zinsen", "kind": "interest", "nw": True, "account": "l", "amounts": flat(-500.0), "details": []},
               {"row": "Tilgung", "kind": "repayment", "nw": False, "account": "l", "amounts": flat(-500.0), "details": []}]
        # (cash rises by 100 a month: 2000 - 900 - 1000 -- in October the costs are 300 higher, and 300 came in by a correction)
        val = [{"row": "Depot", "group": "Depot", "kind": "depot", "account": "d", "nw": True, "amounts": flat(0.0, _2026_10=1000.55)},
               {"row": "Giro / Korrektur", "group": "Giro", "kind": "correction", "account": "g", "nw": True, "amounts": flat(0.0, _2026_10=300.0)}]
        rec = {}
        for p, m in zip(months, months[1:]):
            flow = 2000 + costs[m] - 1000
            rec[m] = {"delta_nw": round(nw[m] - nw[p], 2), "unexplained": 0.0, "delta_cash": round(giro[m] - giro[p], 2), "cash_flow_sum": flow, "diff_cash": round(giro[m] - giro[p] - flow, 2),
                      "reasons_cash": [["ue_korrektur", 300.0, "Giro"]] if m == "2026-10" else []}
        self.assertEqual(n, 15)
        return {"months": months, "actual_until": "2026-11", "today": "2026-11-20", "area": {"id": "b", "name": "Muster GbR", "kind": "company"},
                "balance": {"rows": rows, "net_worth": nw, "assets": {m: round(giro[m] + depot[m], 2) for m in months}, "liabilities_side": loan, "outside": []},
                "cashflow": {"sections": [{"name": "income", "rows": [inc]}, {"name": "expenses", "rows": [exp]}, {"name": "investing", "rows": []}, {"name": "financing", "rows": fin},
                                          {"name": "valuation", "rows": val}, {"name": "unclear", "rows": []}], "reconciliation": rec}}

    def test_a_month_by_hand(self):
        f, rep = check_report(self, self.ds(), "2026-10")
        w = {n: v for _, _, n, v in rows_of(rep, "Vermögen")}
        self.assertEqual(w["Zahlungsmittel"], [1130000, 10000, 120000])
        self.assertEqual(w["Wertpapiere"], [5100055, 100055, 100055])
        self.assertEqual(w["Verbindlichkeiten"], [-19350000, 50000, 600000])
        self.assertEqual(w["Nettovermögen"], [-13119945, 160055, 820055])
        c = {n: v for _, _, n, v in rows_of(rep, "Geldfluss")}
        self.assertEqual(c["Einnahmen"], [200000] * 3)
        self.assertEqual(c["Ausgaben"], [-120000, -90000, -90000])
        self.assertEqual(c["Überschuss"], [80000, 110000, 110000])
        self.assertEqual((c["davon Tilgung"], c["davon Zinsen"]), ([-50000] * 3, [-50000] * 3))
        self.assertEqual(c["Zahlungsfluss gesamt"], [-20000, 10000, 10000])
        self.assertEqual(c["Abgleich mit der Bilanz"], [30000, 0, 0])
        self.assertEqual(c["Veränderung der Zahlungsmittel"], [10000, 10000, 10000])
        self.assertEqual([(n, v) for _, _, n, v in rows_of(rep, "Größte")],
                         [("Kosten › Weg", [-110000, -80000, -30000]), ("Übrige (2)", [190000, 190000, 0]), ("Überschuss", [80000, 110000, -30000])])
        self.assertEqual(R.sentences(f, ALL), [
            "Das Nettovermögen stieg im Oktober 2026 um 1.600,55 € auf -131.199,45 €, vor allem durch Wertzuwächse (1.000,55 €, bei Depot) und den Überschuss aus Einnahmen und Ausgaben (800,00 €); gegenläufig: gezahlte Zinsen (-500,00 €).",
            "Einnahmen von 2.000,00 € standen Ausgaben von 1.200,00 € gegenüber: ein Überschuss von 800,00 €, 300,00 € weniger als im Durchschnitt der zwölf Monate davor (1.100,00 €).",
            "Die größte Abweichung liegt bei „Kosten › Weg“: -1.100,00 € statt -800,00 € im Durchschnitt.",
            "Die Zahlungsmittel betrugen am 31.10.2026 11.300,00 € (+100,00 € zum Vormonat), die Verbindlichkeiten 193.500,00 € (500,00 € weniger als im Vormonat)."])
        self.assertEqual(rep["head"], ["Muster GbR", "Monatsbericht Oktober 2026", "Stand der Daten: 20.11.2026 (Konten ohne Bankabruf) · erstellt am 25.12.2026 · alle Beträge in Euro"])

    def test_an_unknown_balance_is_said_never_the_one_carried_back(self):
        f, rep = check_report(self, self.ds(since="2026-10"), "2026-10")
        w = {n: v for _, _, n, v in rows_of(rep, "Vermögen")}
        self.assertEqual(w["Wertpapiere"], [5100055, None, None])
        self.assertEqual(w["Nettovermögen"], [-13119945, None, None])
        self.assertEqual(w["Nettovermögen ohne Depot"], [-18220000, 60000, 720000])
        self.assertIn("Depot: vor Oktober 2026 ist kein Stand bekannt.", [r[2] for r in rep["Vermögen und Schulden"]])
        said = R.sentences(f, ALL)
        self.assertEqual(said[0], "Das Nettovermögen beträgt am 31.10.2026 -131.199,45 €; ohne Depot (frühere Stände unbekannt) stieg es im Oktober 2026 um 600,00 € auf -182.200,00 €.")
        f, rep = check_report(self, self.ds(since="2026-11"), "2026-10")
        self.assertEqual({n: v for _, _, n, v in rows_of(rep, "Vermögen")}["Summe Vermögen"], [None] * 3)
        self.assertNotIn("51.000,55", L.text(R.build([(f, "", None)], ALL, MADE)))
        self.assertEqual(R.sentences(f, ALL)[0], "Das gesamte Nettovermögen ist unbekannt; ohne Depot stieg es im Oktober 2026 um 600,00 € auf -182.200,00 €.")
        # known in the period, unknown only a year ago: the whole net worth is what is told
        f, _ = check_report(self, self.ds(since="2026-01"), "2026-10")
        self.assertTrue(R.sentences(f, ALL)[0].startswith("Das Nettovermögen stieg"))

    def test_the_first_month_a_running_and_a_foreign_period(self):
        ds = self.ds()
        f, rep = check_report(self, ds, "2025-09")
        self.assertEqual([len(r[3]) for r in rows_of(rep, "Vermögen")], [1] * 5)
        self.assertEqual(R.sentences(f, ALL)[0], "Das Nettovermögen beträgt am 30.09.2025 -140.000,00 €; für die Zeit vor September 2025 liegen keine Stände vor.")
        self.assertIn("Daten ab September 2025, frühere Stände sind unbekannt.", [r[2] for r in rep["Vermögen und Schulden"]])
        self.assertIsNone(rows_of(rep, "Größte"))
        f, rep = check_report(self, ds, "2025")                              # (a year the data begin in)
        self.assertEqual(f["months"], ["2025-09", "2025-10", "2025-11", "2025-12"])
        self.assertIn("2025 umfasst die Monate ab September 2025.", [r[2] for r in rep["Geldfluss"]])
        for bad in ("2026-11", "2026", "2026-12", "2025-08", "2024", "", "2026-13", "x", "20261", "2026-1", "²026", None):
            with self.assertRaises(ValueError, msg=bad):
                A.figures(ds, bad)
        with self.assertRaises(ValueError):
            A.figures({"error": "x"}, "2026-10")
        self.assertEqual(A.periods([ds, {"error": "x"}]), {"month": sorted(ds["months"][:-1], reverse=True), "year": ["2025"]})

    def test_rent_interest_and_debt_of_the_properties(self):
        ds = self.ds()
        inv = {"id": "property:p", "kind": "property", "property": "p", "name": "Weg 1", "area": "b", "accounts": [], "loans": ["l"], "categories": ["Miete / Weg"]}
        bare = dict(inv, id="property:q", property="q", name="Weg 2", loans=[], categories=[])
        month = lambda m, g, p: {"month": m, "gross": g, "paid": p, "open": round(g - p, 2), "late": g > p}
        ls = {"p": [{"tenant": "Mieterin Geheim", "late": ["2026-08", "2026-10"], "months": [month("2026-08", 1000, 0), month("2026-09", 1000, 1000), month("2026-10", 1000.5, 400), month("2026-11", 1000.5, 0)]}]}
        f, rep = check_report(self, ds, "2026-10", [inv, bare], ls, "2025-01")
        self.assertEqual(rows_of(rep, "Immobilien"), [(False, False, "Weg 1", [100050, 40000, 160050, 50000, 19350000])])
        self.assertIn("Von der laut Mietverträgen fälligen Miete (1.000,50 €) sind 400,00 € eingegangen; aus diesen Verträgen sind bis Ende des Zeitraums insgesamt 1.600,50 € rückständig.", R.sentences(f, ALL))
        self.assertNotIn("Geheim", L.text(R.build([(f, "", None)], ALL, MADE)))
        # no lease: what was booked, no target; leases reckoned only later: unknown, never nothing
        f, rep = check_report(self, ds, "2026-10", [inv], {}, "2025-01")
        self.assertEqual([(n, v) for _, _, n, v in rows_of(rep, "Immobilien")], [("Weg 1 *", [200000, 50000, 19350000])])
        f, rep = check_report(self, ds, "2025-10", [inv], {"p": [{"months": [], "tenant": "x"}]}, "2026-01")
        self.assertEqual(rows_of(rep, "Immobilien")[0][3][:3], [None] * 3)
        f, rep = check_report(self, ds, "2026-10", [inv], {"p": [{"tenant": "x", "error": "net"}]}, "2025-01")
        self.assertEqual(rows_of(rep, "Immobilien")[0][3][:3], [None] * 3)

    def test_rent_of_months_before_the_bookings_known(self):
        """What the bookings known do not reach back to (leases.known_days) is unknown: the rent due stands, nothing says it was
        paid or is late -- in a later period only the months known count, and the report says so."""
        ds, inv = self.ds(), dict(id="property:p", kind="property", property="p", name="Weg 1", area="b", accounts=[], loans=[], categories=[])
        month = lambda m, paid, **more: dict({"month": m, "due": m + "-03", "gross": 700.0, "paid": paid, "open": 700.0 - paid, "late": paid < 700, "unknown": False}, **more)
        ls = {"p": [{"tenant": "x", "months": [month("2026-08", 0.0, late=False, unknown=True), month("2026-09", 700.0), month("2026-10", 700.0)]}]}
        f, rep = check_report(self, ds, "2026-08", [inv], ls, "2025-01")
        self.assertEqual(rows_of(rep, "Immobilien")[0][3][:3], [70000, None, None])
        self.assertFalse([s for s in R.sentences(f, ALL) if "Miet" in s])
        note = "Rückstand: bis Ende des Zeitraums fällig und heute noch offen, ohne Monate vor den ersten bekannten Buchungen."
        f, rep = check_report(self, ds, "2026-10", [inv], ls, "2025-01")
        self.assertEqual(rows_of(rep, "Immobilien")[0][3][:3], [70000, 70000, 0])
        self.assertIn("Von der laut Mietverträgen fälligen Miete (700,00 €) sind 700,00 € eingegangen; in den bekannten Monaten bestehen keine Rückstände.", R.sentences(f, ALL))
        self.assertIn(note, " ".join(L.text(R.build([(f, "", None)], ALL, MADE)).split()))
        ls["p"][0]["months"][1].update(paid=200.0, open=500.0, late=True)
        f, rep = check_report(self, ds, "2026-10", [inv], ls, "2025-01")
        self.assertIn("aus diesen Verträgen sind in den bekannten Monaten insgesamt 500,00 € rückständig.", " ".join(R.sentences(f, ALL)))

    def test_what_is_due_the_late_first_no_tenant_named(self):
        ls = {"p": [{"tenant": "Mieterin Geheim", "late": ["2026-09"], "months": [{"month": "2026-09", "open": 12.5}], "index": {"reached": True, "earliest": "2027-02"}},
                    {"tenant": "y", "late": [], "months": [], "notice": {"month": "2027-01", "by": "2026-12-15", "late": False}, "percent": {"from": "2027-01", "begun": False}}, {"error": "x"}],
              "q": [{"tenant": "z", "late": ["2026-09"], "months": [{"month": "2026-09", "open": 99}]}]}
        rem = {"vat": [{"area": "b", "overdue": [{"key": "2026-09", "due": "2026-11-10"}], "open": [{"key": "2026-Q4", "due": "2027-01-11"}], "changed": [{"key": "2026-07", "due": "2026-09-10"}]},
                       {"area": "other", "overdue": [{"key": "2020-01", "due": "2020-02-10"}]}],
               "fixed_rate": [{"property": "p", "loan": "Hausdarlehen", "until": "2027-06"}, {"property": "q", "loan": "fremd", "until": "2027-06"}]}
        charges = {"p": [{"deadline": "2026-12-31", "to": "2025-12", "overdue": False, "tenant": "Mieterin Geheim"}] * 2}
        ds = dict(self.ds(), plan_figures={"below_zero": {"month": "2027-03", "amount": -50.0}})
        todo = A.due("b", ds, date(2026, 11, 20), rem, charges, ls, {"p": "Weg 1"})
        self.assertEqual([(R.due_date(x), R.due_text(x)) for x in todo], [
            ("überfällig seit 10.11.2026", "Umsatzsteuer-Voranmeldung September 2026"),
            ("überfällig", "Rückständige Miete Weg 1: 12,50 €"),
            ("offen", "Umsatzsteuer-Voranmeldung Juli 2026: Zahlen seit der Abgabe geändert"),
            ("15.12.2026", "Neue Indexmiete ab Januar 2027 mitteilen: Weg 1"),
            ("31.12.2026", "Nebenkostenabrechnung Weg 1, Zeitraum bis Dezember 2025 (2 Mietverhältnisse)"),
            ("ab Januar 2027", "Nächste vereinbarte Mietstufe: Weg 1"),
            ("11.01.2027", "Umsatzsteuer-Voranmeldung 4. Quartal 2026"),
            ("frühestens Februar 2027", "Miete kann an den Index angepasst werden: Weg 1"),
            ("März 2027", "Zahlungsmittel laut Planung unter null (-50,00 €)"),
            ("Juni 2027", "Zinsbindung endet: Hausdarlehen · Weg 1")])
        f, rep = check_report(self, ds, "2026-10", [], {}, "", todo)
        self.assertIn("Zu tun sind 10 Punkte, zuerst: Umsatzsteuer-Voranmeldung September 2026 (überfällig seit 10.11.2026).", R.sentences(f, ALL))
        self.assertFalse(A.due("b", ds, date(2026, 11, 20), plan=False))

    def test_what_is_due_of_the_deadlines(self):
        """Of Fristen & Termine: what the report does not reckon itself, late or within three months -- nothing ticked off, of
        another area, further ahead, said already or in your own words; no tenant named, the figure of several of a day summed."""
        today, one = date(2026, 11, 20), dict(area="b", property="p", where="Weg 1")
        x = lambda kind, key, day, amount=None, **more: D.item(kind, key, date.fromisoformat(day), "Titel", "Mieterin Geheim", amount, **dict(one, **more))
        tax = dict(property="", where="Haupt")
        items = [x("returns", "b:2025", "2026-11-02", overdue=True, **tax), x("returns", "b:2026", "2027-08-02", **tax), x("svz", "b:2027", "2027-02-10", -1234.5, **tax),
                 x("loan_end", "p:Haus:2027-02", "2027-02-20", -90000.0, month_only=True), x("loan_end", "p:Zwei:2027-02", "2027-02-20", -10000.004, month_only=True),
                 x("extra", "p:Haus:2026-12", "2026-12-31", -5000.0, month_only=True), x("limit", "p:Haus:2026", "2026-12-31", -2500.0), x("limit", "p:Zwei:2026", "2026-12-31", -1.0),
                 x("lease_end", "p:l:2027-02", "2027-02-20"), x("lease_end", "p:m:2027-02", "2027-02-20"), x("lease_end", "p:n:2027-02", "2027-02-21"),
                 x("invoice", "p:l:2026-10", "2026-10-01", overdue=True), x("own", "o:2026-12-01", "2026-12-01"), x("event", "b:e:2026-12", "2026-12-31", 9.0), x("rent", "p:l:2027-01", "2027-01-01", 5.0),
                 x("vat", "b:2026-10", "2026-12-10"), x("rate", "p:Haus:2026-12", "2026-12-31"), x("lease_end", "q:l:2026-12", "2026-12-31", area="other", property="q")]
        said = lambda ticks, **more: [(R.due_date(v), R.due_text(v)) for v in A.due("b", self.ds(), today, {}, properties={"p": "Weg 1"}, dates=D.gather(items, ticks, today), **more)]
        want = [("überfällig seit 01.10.2026", "Dauerrechnung erneuern: Weg 1"), ("überfällig seit 02.11.2026", "Steuererklärungen 2025"),
                ("Dezember 2026", "Sondertilgung geplant: Weg 1 (5.000,00 €)"), ("bis 31.12.2026", "Sondertilgungsrecht 2026 verfällt: Weg 1 (2 Darlehen) (noch frei 2.501,00 €)"),
                ("Februar 2027", "Darlehen fällig: Weg 1 (2 Darlehen) (Restschuld 100.000,00 €)"), ("10.02.2027", "Umsatzsteuer-Sondervorauszahlung 2027 (1.234,50 €)"),
                ("20.02.2027", "Mietvertrag endet: Weg 1 (2 Mietverhältnisse)")]
        self.assertEqual(said({}), want)          # (20 February: the last day named)
        self.assertEqual(said({"returns:b:2025": "2026-11-19", "extra:p:Haus:2026-12": "2026-11-19"}), [w for w in want if "2025" not in w[1] and "Sondertilgung geplant" not in w[1]])
        # a source that failed: said, last -- and never as what is to do first, nor as "nothing is due"
        hint = ("", "Nicht alle Fristen konnten berechnet werden.")
        self.assertEqual(said({}, unread=True), want + [hint])
        f, rep = check_report(self, self.ds(), "2026-10", todo=A.due("b", self.ds(), today, unread=True))
        self.assertEqual([r[3] for r in rep["Was ansteht (Stand 20.11.2026)"]], [[hint[1]]])
        self.assertFalse([s for s in R.sentences(f, ALL) if s.startswith("Zu tun")])
        # without the properties: only what is of the area itself
        f, _ = check_report(self, self.ds(), "2026-10", todo=A.due("b", self.ds(), today, properties={"p": "Weg 1"}, dates=D.gather(items, {}, today)))
        self.assertEqual([v["kind"] for v in R.due_in(f, ["cash", "due"])], ["date_returns", "date_svz"])

    def test_what_a_reader_must_know_about_the_data(self):
        ds = self.ds()
        ds["balance"]["outside"] = [{"id": "x", "name": "Dollar", "role": "foreign_currency", "currency": "USD", "amounts": {}},
                                    {"id": "y", "name": "Aval", "role": "contingent", "amounts": {"2026-10": -5000.0}}]
        ds["cashflow"]["sections"][1]["rows"][0]["details"].append({"category": "", "amounts": {"2026-10": -40.0}})
        fetched = {"accounts": [{"uuid": "g", "kind": "online", "time": "2026-10-12 08:00"}, {"uuid": "d", "kind": "online", "time": "2026-11-20 09:15"},
                                {"uuid": "l", "kind": "offline", "time": None}, {"uuid": "zz", "kind": "online", "time": "2026-12-20 09:15"}]}
        f, rep = check_report(self, ds, "2026-10", fetched=fetched)
        self.assertEqual([r[2] for r in rep["Hinweise zu den Daten"]], [
            "Nicht enthalten, da in fremder Währung geführt: Dollar (USD).", "Außerhalb des Nettovermögens: Avale und Bürgschaften über 5.000,00 €.",
            "Umsätze ohne Kategorie, je Monat und Position saldiert: 40,00 € im Zeitraum. Wo sie im Geldfluss stehen, ist geschätzt.",
            "Vor dem Ende des Zeitraums zuletzt abgerufen, spätere Umsätze fehlen: Giro (12.10.2026)."])
        self.assertIn("Stand der Daten: 20.11.2026, 09:15 Uhr (letzter Bankabruf)", rep["head"][2])
        # a note stands only with its section: nothing told about what was left out
        [part] = read(R.build([(f, "", None)], ["cash"], MADE))
        self.assertEqual([r[2] for r in part["Hinweise zu den Daten"]][1:], ["Vor dem Ende des Zeitraums zuletzt abgerufen, spätere Umsätze fehlen: ein Konto."])
        # only in the months it is compared with: said too
        ds["cashflow"]["sections"][1]["rows"][0]["details"][-1]["amounts"] = {"2026-08": -40.0, "2025-10": 5.0}
        _, rep = check_report(self, ds, "2026-10")
        self.assertIn("Umsätze ohne Kategorie, je Monat und Position saldiert: 45,00 € in den Vergleichsmonaten. Wo sie im Geldfluss stehen, ist geschätzt.", [r[2] for r in rep["Hinweise zu den Daten"]])
        [part] = read(R.build([(f, "", None)], ["due"], MADE))
        self.assertNotIn("Hinweise zu den Daten", part)

    def test_the_sections_chosen_and_the_names_of_the_positions(self):
        self.assertEqual(R.chosen(["due", "wealth"]), ["wealth", "due"])
        for bad in ([], ["x"], "wealth", None, ["wealth", "x"], ["summary"]):
            with self.assertRaises(ValueError, msg=bad):
                R.chosen(bad)
        for role, name in R.ROLES_DE.items():                       # (as the pages name them)
            self.assertEqual(name, tr(report.ROLE_KEYS[role]))
        self.assertEqual(set(R.ROLES_DE), set(report.ROLES) - set(report.OFF_BALANCE))
        self.assertEqual(set(R.NOTE), {"foreign", "contingent", "loan_unseen", "no_category", "behind"})
        self.assertEqual(set(R._BY), set(A.PARTS))
        self.assertEqual({k for k, _ in MOVED.values()}, set(A.PARTS))
        for k, (up, down) in R._BY.items():                          # (each word for a gain or a loss under its own sign)
            for sign, words in ((1, up), (-1, down)):
                for word in words:
                    self.assertEqual(MOVED[word][0], k); self.assertGreaterEqual(MOVED[word][1] * sign, 0, word)
        self.assertEqual(A.TRANSIT, tr("s_geld_unterwegs"))

    def test_a_month_that_went_down_and_a_year_beside_the_one_before(self):
        """From bookings, by hand: 2025 earned 12 × 1.000 and spent 12 × 700; 2026 the same income, 1.200 spent a month, a depot
        that lost 500 in December."""
        txs, n = [], 0
        for y in (2025, 2026):
            for m in range(1, 13):
                txs += [(n + 1, "giro", date(y, m, 3), 1000.0, {"cat": "Gehalt"}), (n + 2, "giro", date(y, m, 9), -700.0 if y == 2025 else -1200.0, {"cat": "Leben"})]
                n += 2
        led = C.make_ledger(txs + [(99, "giro", date(2024, 12, 5), 5000.0, {"cat": "Gehalt"})])
        led.accounts["depot"].balance = 9500.0
        b = next(x for x in core.bereiche_for(led, CONFIG) if x["name"] == "Privat")
        ds = report.build_dataset(led, CONFIG, {"snapshots": {A.month_of(A.month_no("2024-12") + i): {"depot": 10000.0} for i in range(24)}}, date(2027, 1, 10), b, ROLES)
        f, rep = check_report(self, ds, "2026-12")
        self.assertEqual(R.sentences(f, ALL), [
            "Das Nettovermögen sank im Dezember 2026 um 200,00 € auf 16.200,00 €, vor allem durch den Fehlbetrag aus Einnahmen und Ausgaben (-200,00 €).",
            "Einnahmen von 1.000,00 € standen Ausgaben von 1.200,00 € gegenüber: ein Fehlbetrag von 200,00 €, 41,67 € mehr als im Durchschnitt der zwölf Monate davor (158,33 €).",
            "Die größte Abweichung liegt bei „Leben“: -1.200,00 € statt -1.158,33 € im Durchschnitt.",
            "Die Zahlungsmittel betrugen am 31.12.2026 6.200,00 € (-200,00 € zum Vormonat)."])
        f, rep = check_report(self, ds, "2026")
        self.assertEqual(R.sentences(f, ALL), [
            "Das Nettovermögen sank im Jahr 2026 um 2.400,00 € auf 16.200,00 €, vor allem durch den Fehlbetrag aus Einnahmen und Ausgaben (-2.400,00 €).",
            "Einnahmen von 12.000,00 € standen Ausgaben von 14.400,00 € gegenüber: ein Fehlbetrag von 2.400,00 €; im Vorjahr ein Überschuss von 3.600,00 €.",
            "Die größte Abweichung liegt bei „Leben“: -14.400,00 € statt -8.400,00 € im Vorjahr.",
            "Die Zahlungsmittel betrugen am 31.12.2026 6.200,00 € (-2.400,00 € zum Vorjahr)."])
        self.assertEqual({n: v for _, _, n, v in rows_of(rep, "Geldfluss")}["Überschuss"], [-240000, 360000, -600000])
        f, _ = check_report(self, ds, "2025")
        self.assertEqual(R.sentences(f, ALL)[0], "Das Nettovermögen stieg im Jahr 2025 um 3.600,00 € auf 18.600,00 €, vor allem durch den Überschuss aus Einnahmen und Ausgaben (3.600,00 €).")
        # a deficit beside a deficit: the smaller one is less, the larger one more
        f = {"kind": "month", "cash": {"cols": [{"n": 1, "income": 100000, "expenses": -150000}, {"n": 12, "income": 0, "expenses": -80000}]}}
        self.assertTrue(R._s_cash(f, set()).endswith("ein Fehlbetrag von 500,00 €, 300,00 € weniger als im Durchschnitt der zwölf Monate davor (800,00 €)."))
        f["cash"]["cols"][0]["income"] = 0
        self.assertTrue(R._s_cash(f, set()).endswith("ein Fehlbetrag von 1.500,00 €, 700,00 € mehr als im Durchschnitt der zwölf Monate davor (800,00 €)."))

    def of(self, txs, balance=None, cfg=None, state=None):
        """The area "Privat" from bookings (test_cashflow's accounts), as of 2026-06-20."""
        led = C.make_ledger([(1, "giro", date(2025, 3, 5), 3000.0, {"cat": "Gehalt"})] + txs)
        for k, v in (balance or {}).items():
            led.accounts[k].balance = v
        config = core.merged_config(dict({"balance": {"roles": ROLES}}, **(cfg or {})))
        b = next(x for x in core.bereiche_for(led, config) if x["name"] == "Privat")
        return report.build_dataset(led, config, state or {}, C.TODAY, b, ROLES)

    def test_a_loan_without_an_account_is_no_gain_and_its_debt_is_said_unknown(self):
        cfg = {"cashflow": {"positions": {"Darlehen / Tilgung": "repayment", "Darlehen / Zinsen": "loan_interest"}}}
        loan = [(2, "giro", date(2026, 3, 2), 200000.0, {"cat": "Darlehen\\Tilgung"}), (3, "giro", date(2026, 4, 1), -1400.0, {"cat": "Darlehen\\Tilgung"}), (4, "giro", date(2026, 4, 30), -60.0, {"cat": "Darlehen\\Zinsen"})]
        ds = self.of(loan, cfg=cfg)
        note = "Darlehen ohne zugeordnetes Konto sind nur als Zahlungen erfasst; ihre Restschuld ist im Nettovermögen nicht abgezogen."
        for mk, says in (("2026-03", "stieg im März 2026 um 200.000,00 € auf 203.000,00 €, vor allem durch aufgenommene Darlehen ohne zugeordnetes Konto (200.000,00 €)."),
                         ("2026-04", "sank im April 2026 um 1.460,00 € auf 201.540,00 €, vor allem durch die Tilgung von Darlehen ohne zugeordnetes Konto (-1.400,00 €).")):
            f, rep = check_report(self, ds, mk)
            self.assertEqual(R.sentences(f, ALL)[0], "Das Nettovermögen " + says)
            self.assertNotIn("Verbindlichkeiten", " ".join(R.sentences(f, ALL)))
            self.assertIn(note, [r[2] for r in rep["Hinweise zu den Daten"]])
        f, _ = check_report(self, ds, "2026-02")                                    # (before it: nothing owed)
        self.assertNotIn("loan_unseen", [n["kind"] for n in f["notes"]])
        # taken up before the data begin, only repaid in them: owed all the same -- a year after the last rate not said any more
        old = self.of([(2, "giro", date(2025, 4, 1), -1400.0, {"cat": "Darlehen\\Tilgung"})], cfg=cfg)
        for mk, said in (("2025-04", True), ("2026-03", True), ("2026-04", False)):
            f, _ = check_report(self, old, mk)
            self.assertEqual("loan_unseen" in [n["kind"] for n in f["notes"]], said, mk)
        # saving whose account is not known, and money moved to your own account in another currency: no loss, no withdrawal
        ds = self.of([(2, "giro", date(2026, 3, 2), -1000.0, {"cat": "Sparen\\Bausparvertrag"}), (3, "giro", date(2026, 4, 2), -500.0, {"iban": "DE14"}), (4, "usd", date(2026, 4, 2), 540.0, {"iban": "DE11"})],
                     cfg={"cashflow": {"category_to_account": {"Sparen": "Tagesgeld"}}})
        f, _ = check_report(self, ds, "2026-03")
        self.assertTrue(R.sentences(f, ALL)[0].endswith("vor allem durch Investitionen ohne zugeordnetes Konto (-1.000,00 €)."), R.sentences(f, ALL))
        f, _ = check_report(self, ds, "2026-04")
        self.assertTrue(R.sentences(f, ALL)[0].endswith("vor allem durch Überträge auf Konten in fremder Währung (-500,00 €)."), R.sentences(f, ALL))

    def test_both_ways_at_once_are_named_as_what_they_come_to(self):
        cfg = {"cashflow": {"positions": {"Darlehen / Tilgung": "repayment"}}}
        ds = self.of([(2, "giro", date(2025, 4, 2), 200000.0, {"cat": "Darlehen\\Tilgung"}), (3, "giro", date(2025, 9, 1), -150000.0, {"cat": "Darlehen\\Tilgung"}), (4, "giro", date(2024, 12, 5), 1.0, {"cat": "Gehalt"})], cfg=cfg)
        f, rep = check_report(self, ds, "2025")
        self.assertEqual({n: v for _, _, n, v in rows_of(rep, "Geldfluss")}["davon neue Darlehen"][0], 20000000)
        self.assertTrue(R.sentences(f, ALL)[0].endswith("vor allem durch Aufnahme und Tilgung von Darlehen ohne zugeordnetes Konto (saldiert 50.000,00 €)."), R.sentences(f, ALL))
        # ... within one month as well
        ds = self.of([(2, "giro", date(2026, 3, 2), 200000.0, {"cat": "Darlehen\\Tilgung"}), (3, "giro", date(2026, 3, 30), -5000.0, {"cat": "Darlehen\\Tilgung"})], cfg=cfg)
        f, _ = check_report(self, ds, "2026-03")
        self.assertTrue(R.sentences(f, ALL)[0].endswith("vor allem durch Aufnahme und Tilgung von Darlehen ohne zugeordnetes Konto (saldiert 195.000,00 €)."), R.sentences(f, ALL))
        # the costs of buying a house are spent, not saved
        ds = self.of([(2, "giro", date(2026, 3, 2), -30000.0, {"cat": "Immobilie\\Grunderwerbsteuer"})])
        f, _ = check_report(self, ds, "2026-03")
        self.assertTrue(R.sentences(f, ALL)[0].endswith("vor allem durch Investitionen ohne zugeordnetes Konto (-30.000,00 €)."), R.sentences(f, ALL))

    def test_nothing_said_of_debts_the_balance_sheet_does_not_have(self):
        """An overdraft, a loan in another currency: "no debts" would be wrong."""
        ds = self.of([(2, "giro", date(2026, 4, 2), -6000.0, {"cat": "Leben"})])
        f, _ = check_report(self, ds, "2026-04")
        self.assertIn("Die Zahlungsmittel betrugen am 30.04.2026 -3.000,00 € (-6.000,00 € zum Vormonat).", R.sentences(f, ALL))
        # paid off within the month: said as the balance sheet has it
        ds = self.of([(2, "darl", date(2026, 1, 2), -5000.0, {}), (3, "darl", date(2026, 4, 2), 5000.0, {})])
        f, _ = check_report(self, ds, "2026-04")
        self.assertTrue([s for s in R.sentences(f, ALL) if s.endswith("die Verbindlichkeiten 0,00 € (5.000,00 € weniger als im Vormonat).")], R.sentences(f, ALL))

    def test_an_account_whose_bookings_begin_with_a_balance_is_unknown_before(self):
        """The bank delivered the last months only: before the first booking nobody knows what was on it -- never 0, no gain."""
        ds = self.of([(2, "tg", date(2026, 3, 2), 10.0, {"cat": "Zinsen"})], {"tg": 50010.0})
        self.assertIsNone(next(r for r in ds["balance"]["rows"] if r["id"] == "tg")["amounts"]["2026-02"])
        f, rep = check_report(self, ds, "2026-04")
        w = {n: v for _, _, n, v in rows_of(rep, "Vermögen")}
        self.assertEqual((w["Tagesgeld"], w["Nettovermögen"], w["Nettovermögen ohne Tagesgeld"]), ([5001000, 0, None], [5301000, 0, None], [300000, 0, 0]))
        self.assertIn("Tagesgeld: vor März 2026 ist kein Stand bekannt.", [r[2] for r in rep["Vermögen und Schulden"]])
        f, rep = check_report(self, ds, "2026-03")
        self.assertEqual({n: v for _, _, n, v in rows_of(rep, "Vermögen")}["Nettovermögen"], [5301000, None, None])
        self.assertEqual(R.sentences(f, ALL)[0], "Das Nettovermögen beträgt am 31.03.2026 53.010,00 €; ohne Tagesgeld (frühere Stände unbekannt) blieb es im März 2026 unverändert bei 3.000,00 €.")
        # ... nor a change of cash by the balance it began with, there or in the average of the months after
        self.assertNotIn("Veränderung der Zahlungsmittel", [r[2] for r in rep["Geldfluss"]])
        self.assertIsNone(f["cash"]["cols"][0]["gap"])
        f, rep = check_report(self, ds, "2026-05")
        self.assertIsNone(f["cash"]["cols"][1]["gap"])
        f, rep = check_report(self, ds, "2026-02")
        self.assertEqual({n: v for _, _, n, v in rows_of(rep, "Vermögen")}["Nettovermögen"][0], None)
        # opened with nothing on it: nothing before, and that is known
        ds = self.of([(2, "tg", date(2026, 3, 2), 10.0, {"cat": "Zinsen"})])
        f, rep = check_report(self, ds, "2026-03")
        self.assertEqual({n: v for _, _, n, v in rows_of(rep, "Vermögen")}["Tagesgeld"], [1000, 1000, 1000])
        # a loan of a property: not taken up yet is no debt, one that begins with a balance is unknown before
        inv = {"id": "property:p", "kind": "property", "property": "p", "name": "Weg 1", "area": "privat", "accounts": [], "loans": ["darl"], "categories": ["Miete"]}
        rent = [(5, "giro", date(2026, 2, 3), 900.0, {"cat": "Miete"}), (6, "darl", date(2026, 3, 2), -5000.0, {})]
        for balance, before in ((-5000.0, 0), (-95000.0, None)):
            ds = self.of(rent, {"darl": balance})
            inv["area"] = str(ds["area"]["id"])
            f, _ = check_report(self, ds, "2026-02", [inv])
            self.assertEqual(f["properties"][0]["debt"], before)
            f, _ = check_report(self, ds, "2026-03", [inv])
            self.assertEqual(f["properties"][0]["debt"], -A.cents(balance))

    def test_a_depot_emptied_since_is_unknown_before_its_first_balance(self):
        for now in (0.0, 1.0):
            ds = self.of([], {"depot": now}, state={"snapshots": {"2026-03": {"depot": 50000.0}, "2026-04": {"depot": 0.0}, "2026-05": {"depot": 0.0}}})
            self.assertEqual(next(r for r in ds["balance"]["rows"] if r["id"] == "depot")["projected_before"], "2026-03", now)
            f, rep = check_report(self, ds, "2026-02")
            self.assertEqual({n: v for _, _, n, v in rows_of(rep, "Vermögen")}["Nettovermögen"][0], None, now)
            f, rep = check_report(self, ds, "2026-04")
            self.assertTrue(R.sentences(f, ALL)[0].startswith("Das Nettovermögen sank im April 2026 um 50.000,00 € auf 3.000,00 €, vor allem durch Wertverluste (-50.000,00 €, bei Depot)"), R.sentences(f, ALL))

    def test_what_is_left_out_is_told_nowhere(self):
        """Without the cash flow no causes of the change, without the properties none of their points due, without the balances no
        account by name."""
        todo = [{"kind": "rent_late", "date": "", "name": "Weg 1", "n": 1, "amount": 5000, "late": True}, {"kind": "vat_open", "date": "2026-12-10", "period": "2026-10", "late": False},
                {"kind": "cash_low", "date": "2027-03", "amount": -5000}]
        fetched = {"accounts": [{"uuid": "g", "kind": "online", "time": "2026-10-12 08:00"}, {"uuid": "d", "kind": "online", "time": "2026-10-13 08:00"}]}
        f, _ = check_report(self, self.ds(), "2026-10", todo=todo, fetched=fetched)
        self.assertEqual(R.sentences(f, ["summary", "wealth"])[0], "Das Nettovermögen stieg im Oktober 2026 um 1.600,55 € auf -131.199,45 €.")
        self.assertEqual([[x["kind"] for x in R.due_in(f, on)] for on in (["due"], ["due", "cash"], ["due", "properties"])], [["vat_open"], ["vat_open", "cash_low"], ["rent_late", "vat_open"]])
        text = L.text(R.build([(f, "", None)], ["properties", "due"], MADE))
        self.assertIn("spätere Umsätze fehlen: 2 Konten.", text)
        self.assertNotIn("Giro", text)
        f["due"] = todo[:1]
        self.assertIn("Zum Inhalt dieses Berichts sind keine offenen Punkte und Fristen erfasst.", L.text(R.build([(f, "", None)], ["cash", "due"], MADE)))

    def test_amounts_shared_out_to_the_cent(self):
        self.assertEqual(A.shares([100, 100, 50], 3), [33, 33, 17])            # (83 in all: the cent left over where most was cut)
        for sums, n in (([100, 100, 100], 3), ([-100, 50, 1], 12), ([0, 0], 5), ([7], 2), ([-7, -7, -7], 4), ([], 3)):
            got = A.shares(sums, n)
            self.assertEqual(sum(got), A._half(sum(sums), n), (sums, n))
            for s, g in zip(sums, got):
                self.assertLess(abs(g - s / n), 1.0, (sums, n))

    def test_the_scale_of_a_chart(self):
        for lo, hi in ((0, 0), (0, 1), (-5, 5), (100, 101), (-10 ** 13, 10 ** 12), (61000000, 61500000)):
            t = R.nice(lo, hi)
            self.assertTrue(2 <= len(t) <= 7 and t[0] <= lo and t[-1] >= hi, (lo, hi, t))
            says = [R.tick(x, R.scale([lo, hi])[1], t) for x in t]
            self.assertEqual(len(set(says)), len(says), (lo, hi, says))
        self.assertEqual([R.tick(x, 10 ** 5, [0, 50000]) for x in (0, 50000, -150000, 123450000)], ["0,0", "0,5", "-1,5", "1.234,5"])


class Large(unittest.TestCase):
    def test_eighty_accounts_thirty_properties_two_pages_and_every_sum(self):
        rnd = random.Random(5)
        for i in range(6):
            ds, invs, leases, todo, fetched = made_up(rnd, big=True)
            f, rep = check_report(self, ds, any_period(rnd, ds), invs, leases, "", todo, fetched, at=i)

    def test_charts_below_their_tables_give_way_before_a_third_page(self):
        """Amounts so wide that both charts stand below their tables, and every section there: the charts get lower, then go -- their scale
        always readable, two pages always."""
        used, real = [], R._blocks
        for seed in (376667193, 404902157, 426745887, 463274582, 468842665):
            rnd = random.Random("area report %d" % seed)
            ds, invs, leases, todo, fetched = made_up(rnd)
            period = any_period(rnd, ds)
            with mock.patch.object(R, "_blocks", side_effect=lambda sh, f, s, limits, made: (used.append(limits[4]), real(sh, f, s, limits, made))[1]):
                check_report(self, ds, period, invs, leases, "", todo, fetched, at=seed)
        self.assertLess(min(used), 84)
        for lo, hi in ((0, 400), (-300, 500), (12345678, 99999999), (-10 ** 11, 10 ** 12), (0, 6 * 10 ** 7)):
            for bars in (False, True):
                for h in sorted({x[4] for x in R.LIMITS} - {0}):
                    w = P.Writer()
                    R.Sheet(w.fonts).chart("Verlauf", [("2026-%02d" % m, v) for m, v in ((1, lo), (2, hi), (3, (lo + hi) // 2))], bars, R.LEFT, R.WIDTH, h).draw(w.page(), 700)
                    [runs] = pages_of(w.bytes())
                    self.assertEqual(L.overlaps([runs], P.HELVETICA), [], (lo, hi, bars, h))
                    self.assertGreaterEqual(sum(r[3] == 6.8 for r in runs), 4, (lo, hi, bars, h))          # (two values of the scale at least, the first and the last month)

    def test_several_areas_in_one_file_each_with_pages_of_its_own(self):
        rnd, reps = random.Random(9), []
        while len(reps) < 4:
            ds, invs, leases, todo, fetched = made_up(rnd)
            if "2024-01" in A.periods([ds])["month"]:
                reps.append((A.figures(ds, "2024-01", invs, leases, "", todo, fetched), "", None))
        got = check_paper(self, R.build(reps, ALL, MADE), 4, "")
        for r, (f, _, _) in zip(got, reps):
            self.assertIn("Monatsbericht Januar 2024", r["head"])

    def test_in_an_embedded_font_laid_out_with_its_widths(self):
        """A TrueType font of this machine (on the Mac its own, as the service takes it): read back by its map, every sum as in
        Helvetica, nothing over anything."""
        found = [os.path.join(d, n) for top in PF.FONT_DIRS + ("/usr/share/fonts",) for d, _, ns in os.walk(top) for n in sorted(ns) if n.lower().endswith((".ttf", ".ttc"))][:60]
        faces = []
        for p in found:
            try:
                with open(p, "rb") as f:
                    faces += [x for x in PF.faces(f.read()) if x.embeddable and all(x.glyph(c) for c in "äß€–„“·±›Ø")]
            except (OSError, PF.FontError):
                pass
            if faces:
                break
        if not faces:
            self.skipTest("no TrueType font here")
        rnd = random.Random(11)
        for i in range(4):
            ds, invs, leases, todo, fetched = made_up(rnd, big=i % 2 == 0)
            f = A.figures(ds, any_period(rnd, ds), invs, leases, "", todo, fetched)
            pair = P.embedded((faces[0], faces[0]))
            [rep] = check_paper(self, R.build([(f, "", None)], ALL, MADE, pair), 1, i, pair)
            check_wealth(self, ds, f, rep, i)
            check_cash(self, ds, f, rep, i)

    def test_a_logo_beside_a_long_name(self):
        ds, invs, leases, todo, fetched = made_up(random.Random(3))
        f = A.figures(ds, A.periods([ds])["month"][0], invs, leases, "", todo, fetched)
        f["area"]["name"] = "Muster Verwaltung und Beteiligung mit langem Namen GmbH & Co. KG"
        logo = P.Image(300, 100, b"/DeviceGray", 8, b"", b"/FlateDecode")
        w = P.Writer()
        R.add(w, f, ALL, MADE, "#aa0000", logo)
        [(x, y, lw, lh)] = w.pages[0].pictures
        self.assertLessEqual(x + lw, P.PAGE_W - R.RIGHT + 0.02)
        for tx, ty, s, size, bold in w.pages[0].texts:
            self.assertFalse(tx + P.width(s, size, bold) > x and ty > y - 2, s)


def check_data_world(t, run, ds):
    """The report of an area as a PDF (area_report.py), a closed month and a closed year of every world at random, several areas in
    one: one or two pages each, every figure the balance sheet's and the cash flow's, every sentence out of them -- nothing kept."""
    code, got = run.call("/api/area_reports")
    t.assertEqual((code, got["made"]), (200, []))
    t.assertEqual({k for k, v in got["periods"].items() if v["month"]},
                  {k for k, v in (ds.get("areas") or {}).items() if "error" not in v and [m for m in v.get("months") or [] if m < v["actual_until"]]})
    rnd = random.Random("area reports %s" % json.dumps(got["periods"], sort_keys=True))
    with mock.patch.object(service.pdf_fonts, "system_pair", return_value=None):          # (Helvetica on the Mac too: read back by its widths)
        for kind in ("month", "year"):
            some = sorted({p for v in got["periods"].values() for p in v[kind]})
            if not some:
                continue
            period = rnd.choice(some)
            ids = [k for k, v in got["periods"].items() if period in v[kind]]
            ids = rnd.sample(ids, min(len(ids), rnd.randint(1, 4)))
            q = urlencode({"areas": ",".join(ids), "period": period, "sections": ",".join(ALL)})
            code, pdf = run.call("/api/area_report.pdf?" + q, raw=True)
            t.assertEqual(code, 200, pdf[:300])
            for k, rep, (f, _, _, _) in zip(ids, check_paper(t, pdf, len(ids), period), run.app.area_report_figures(ids, period, ALL)):
                at = "report %s %s" % (ds["areas"][k]["area"]["name"], period)
                check_wealth(t, ds["areas"][k], f, rep, at)
                check_cash(t, ds["areas"][k], f, rep, at)
                check_sentences(t, ds["areas"][k], f, at)
                # what Fristen & Termine has of this area within three months: in the report, too, as often and as much
                due, want, said = run.call("/api/deadlines")[1], {}, {}
                last = (date.fromisoformat(due["today"]) + timedelta(days=A.AHEAD)).isoformat()
                for x in due["items"]:
                    if x["area"] == k and x["kind"] in A.DATED and not x["done"] and (x["overdue"] or x["date"] <= last):
                        n, amount = want.get(x["kind"], (0, 0))
                        want[x["kind"]] = (n + 1, amount + abs(A.cents(x["amount"] or 0)))
                for x in f["due"]:
                    if x["kind"].startswith("date_"):
                        n, amount = said.get(x["kind"][5:], (0, 0))
                        said[x["kind"][5:]] = (n + x["n"], amount + x["amount"])
                    t.assertNotEqual(x["kind"], "unread", at)
                t.assertEqual(said, want, at)


def few(name):
    """Random data worlds: each is a whole Kontor -- four by hand and on a push, at night as many as fit."""
    got = F.fuzz_seeds(name)
    return got if DW.at_night() else itertools.islice(got, 4)


class InDataWorlds(unittest.TestCase):
    """The reports a whole Kontor gives out, on the data worlds (data_worlds.py) -- synced, asked over http."""

    def world(self, w):
        run = DW.Running(w)
        try:
            check_data_world(self, run, run.app.dataset())
        finally:
            run.close()

    def test_fixed_data_worlds(self):
        for name in F.share(data_worlds.FIXED):
            with self.subTest(world=name):
                self.world(data_worlds.World(name))

    def test_random_data_worlds(self):
        for seed in few("Berichte in Datenwelten"):
            with self.subTest(seed=seed), F.case(seed):
                self.world(data_worlds.World(seed=seed))


class Random(unittest.TestCase):
    def test_random_reports(self):
        """Random worlds of bookings (test_worlds) and made-up areas of every size: every check of a report holds for a random
        period of each area, with a random choice of sections."""
        for seed in F.fuzz_seeds("Berichte je Bereich"):
            with self.subTest(seed=seed), F.case(seed):
                self.random_case(seed)

    def random_case(self, seed):
        rnd = random.Random("area report %d" % seed)
        some = lambda: rnd.sample(ALL, rnd.randint(2, len(ALL)))
        if seed % 4:
            ds, invs, leases, todo, fetched = made_up(rnd)
            check_report(self, ds, any_period(rnd, ds), invs, leases, "", todo, fetched, at="seed %d" % seed, sections=some())
            return
        w = W.World(seed)
        W.bank_loan(w, seed)
        data, invs = w.datasets(True)
        for name, ds in data.items():
            if not A.closed(ds):
                with self.assertRaises(ValueError):
                    A.figures(ds, ds["actual_until"])
                continue
            report.apply_plan(ds, {}, core.merged_config({}))                 # (as the service hands it out: with its plan)
            check_report(self, ds, any_period(rnd, ds), invs, at="seed %d %s" % (seed, name), sections=some())
            # what a property's or a participation's account says of a year's end is what the report takes for it (investments.py)
            for inv in invs:
                if inv["area"] == str(ds["area"]["id"]):
                    for y, at in inv["years"].items():
                        last = max(m for m in ds["months"] if m[:4] == y)
                        got = investments.at_month(ds, inv, invs, [m for m in ds["months"] if m[:4] == y])
                        self.assertEqual(got["debt"], at["debt"], (seed, name, last))
                        self.assertAlmostEqual(got["interest"], inv["lines"]["interest"]["years"].get(y, 0.0), 2)
                        self.assertAlmostEqual(got["income"], inv["lines"]["income"]["years"].get(y, 0.0), 2)


class Service(T._AppBase):
    """The service: the preview keeps nothing; made after the click -- one PDF per area under Export/Dokumente, in the register,
    never over a file; all of them or none; only closed periods, only areas there are; handed out only what it made."""

    def setUp(self):
        super().setUp()
        self.login(); self.run_and_wait()
        home = tempfile.mkdtemp(prefix="kontor-home-"); self.addCleanup(shutil.rmtree, home, True)
        env = mock.patch.dict(os.environ, {"HOME": home}); env.start(); self.addCleanup(env.stop)
        plain = mock.patch.object(PF, "system_pair", return_value=None); plain.start(); self.addCleanup(plain.stop)      # (Helvetica on the Mac too: read back by its widths)
        self.folder = os.path.join(home, "Documents", "Kontor-Belege")
        cfg = json.loads(json.dumps(self.app.config))
        cfg["receipts"] = dict(cfg.get("receipts") or {}, folder=self.folder)
        self.app.save_config(cfg)
        self.data = self.call("/api/dataset")[1]
        self.ids = [k for k, v in self.data["areas"].items() if "error" not in v]
        self.area = self.data["main_area"]
        self.month = self.call("/api/area_reports")[1]["periods"][self.area]["month"][0]

    def files(self):
        return sorted(os.path.join(d, f) for d, _, fs in os.walk(self.folder) for f in fs)

    def url(self, areas, period, sections=ALL):
        return "/api/area_report.pdf?" + urlencode({"areas": ",".join(areas), "period": period, "sections": ",".join(sections)})

    def test_deadlines_that_could_not_be_reckoned_are_said(self):
        text = lambda: " ".join(L.text(self.call(self.url([self.area], self.month), raw=True)[1]).split())
        self.assertNotIn("Nicht alle Fristen", text())
        with mock.patch.object(D, "charges", side_effect=ValueError("x")), mock.patch.object(D, "tax_returns", side_effect=ValueError("x")):
            self.assertIn("Nicht alle Fristen konnten berechnet werden.", text())

    def test_preview_make_and_look_at(self):
        got = self.call("/api/area_reports")[1]
        self.assertEqual(got["made"], [])
        self.assertEqual(set(got["periods"]), set(self.data["areas"]))
        ds = self.data["areas"][self.area]
        self.assertEqual(self.month, max(m for m in ds["months"] if m < ds["actual_until"]))        # (the last closed month first)
        code, pdf, hdr = self.call(self.url([self.area], self.month), raw=True)
        self.assertEqual((code, hdr["Content-Type"]), (200, "application/pdf"))
        self.assertIn("inline", hdr["Content-Disposition"])
        [rep] = check_paper(self, pdf, 1, "")
        self.assertIn("Monatsbericht " + R.month_de(self.month), rep["head"])
        [(f, _, _, _)] = self.app.area_report_figures([self.area], self.month, ALL)
        check_wealth(self, ds, f, rep, ""); check_cash(self, ds, f, rep, "")                         # as the pages show it
        self.assertIn([None, None], [v[:2] for _, _, n, v in rows_of(rep, "Vermögen") if n == "Nettovermögen"])      # (the world's depot: known since this month)
        self.assertEqual((self.app.letters_issued(), self.files()), ([], []))                        # a look: nothing written or kept
        code, r = self.call("/api/area_report", {"areas": [self.area], "period": self.month, "sections": ["wealth", "cash"]})
        self.assertEqual(code, 200, r)
        [e] = self.app.letters_issued()
        name = ds["area"]["name"]
        self.assertEqual(self.files(), [e["file"]])
        self.assertEqual(e["file"], os.path.join(self.folder, "Export", "Dokumente", name, str(T.TODAY.year), "Monatsbericht %s %s.pdf" % (self.month, name)))
        self.assertEqual(oct(os.stat(e["file"]).st_mode & 0o777), "0o600")
        self.assertEqual((e["number"], e["kind"], e["area"], e["period"], e["sections"]), ("", "area_report", self.area, self.month, ["wealth", "cash"]))
        [m] = r["made"]
        self.assertEqual((m["area"], m["period"], m["there"], m["sha"], m["name"]), (self.area, self.month, True, e["sha"], os.path.basename(e["file"])))
        self.assertNotIn(self.folder, json.dumps(r))                                                 # (never a path to the page)
        code, data, hdr = self.call("/api/area_report/file?sha=" + e["sha"], raw=True)
        with open(e["file"], "rb") as f:
            self.assertEqual((code, data), (200, f.read()))
        self.assertNotIn(e["file"], [os.path.join(self.folder, x["path"]) for x in Belege(self.app.store, self.app.config).listing()])      # no receipt
        # once more: a file of its own, the newest first; the numbers of the invoices go on untouched
        self.call("/api/area_report", {"areas": [self.area], "period": self.month, "sections": ALL})
        self.assertEqual(len(self.files()), 2)
        self.assertTrue(any(f.endswith(" (2).pdf") for f in self.files()))
        got = self.call("/api/area_reports")[1]["made"]
        self.assertEqual([x["sections"] for x in got], [ALL, ["wealth", "cash"]])
        # gone from the folder: said, nothing handed out in its place
        os.remove(e["file"])
        self.assertEqual([x["there"] for x in self.call("/api/area_reports")[1]["made"]], [True, False])
        self.assertEqual(self.call("/api/area_report/file?sha=" + e["sha"], raw=True)[0], 404)

    def test_several_areas_each_its_file_the_preview_in_one(self):
        cfg = json.loads(json.dumps(self.app.config))
        ids = self.ids[:3]
        code, pdf, _ = self.call(self.url(ids + ids, self.month), raw=True)                          # (named twice: once)
        reps = check_paper(self, pdf, len(ids), "")
        self.assertEqual([r["head"][0] for r in reps], [P.clean(self.data["areas"][i]["area"]["name"]) for i in ids])
        self.assertEqual(self.call("/api/area_report", {"areas": ids, "period": self.month, "sections": ALL})[0], 200)
        self.assertEqual(len(self.files()), len(ids))
        self.assertEqual([x["area"] for x in self.app.letters_issued()], ids)
        self.assertEqual(self.app.config, dict(cfg, **{k: v for k, v in self.app.config.items() if k not in cfg}))        # (no setting touched)

    def test_what_cannot_be_made_makes_nothing(self):
        run = self.data["areas"][self.area]["actual_until"]
        good = {"areas": [self.area], "period": self.month, "sections": ALL}
        cases = [({"areas": ["zz"]}, 404), ({"areas": [self.area, "zz"]}, 404), ({"areas": []}, 400), ({"areas": self.area}, 400), ({"areas": [1]}, 400), ({"areas": None}, 400),
                 ({"period": run}, 400), ({"period": run[:4]}, 400), ({"period": "1999-01"}, 400), ({"period": "../../x"}, 400), ({"period": int(run[:4]) - 1}, 400), ({"period": None}, 400),
                 ({"period": ["2026-01"]}, 400), ({"sections": []}, 400), ({"sections": ["x"]}, 400), ({"sections": "wealth"}, 400), ({"sections": [["wealth"]]}, 400), ({"sections": ["summary"]}, 400)]
        for more, want in cases:
            with self.subTest(more=more):
                code, r = self.call("/api/area_report", dict(good, **more))
                self.assertEqual(code, want, r)
                self.assertTrue(r["error"] and "Traceback" not in r["error"])
        for q in ("", "?areas=zz&period=" + self.month + "&sections=wealth", "?areas=%s&period=x&sections=wealth" % self.area, "?areas=%s&period=%s" % (self.area, self.month)):
            self.assertIn(self.call("/api/area_report.pdf" + q, raw=True)[0], (400, 404), q)
        for q in ("", "?sha=", "?sha=x", "?sha=" + "0" * 64):
            self.assertEqual(self.call("/api/area_report/file" + q, raw=True)[0], 404, q)
        self.assertEqual((self.app.letters_issued(), self.files()), ([], []))
        self.assertIn(self.data["areas"][self.area]["area"]["name"], self.call("/api/area_report", dict(good, period="1999-01"))[1]["error"])      # (names the area)

    def test_all_of_them_or_none(self):
        """The register not writable, or the second file: nothing is left behind."""
        body = {"areas": self.ids[:2], "period": self.month, "sections": ALL}
        with mock.patch.object(self.app.store, "update", side_effect=OSError("full")):
            self.assertEqual(self.call("/api/area_report", body)[0], 500)
        self.assertEqual((self.app.letters_issued(), self.files()), ([], []))
        real, n = service.new_document, []

        def second_fails(*a):
            n.append(1)
            if len(n) == 2:
                raise OSError("full")
            return real(*a)
        with mock.patch.object(service, "new_document", second_fails):
            self.assertEqual(self.call("/api/area_report", body)[0], 500)
        self.assertEqual((len(n), self.app.letters_issued(), self.files()), (2, [], []))

    def test_only_a_file_it_made_is_handed_out(self):
        """A register entry pointing elsewhere (a damaged or foreign backup) hands out nothing: Kontor's own data, a hidden file."""
        hidden = os.path.join(os.environ["HOME"], ".ssh", "id.pdf")
        os.makedirs(os.path.dirname(hidden)); shutil.copyfile("/etc/passwd", hidden)
        inside = os.path.join(self.app.store.data_dir, "inside.pdf")
        shutil.copyfile("/etc/passwd", inside)
        with open("/etc/passwd", "rb") as f:
            sha = service.doc_links.digest(f.read())                              # (the checksum fits: it is the place that refuses)
        for path in (inside, "/etc/passwd", hidden):
            self.app.store.save("letters.json", {"issued": [{"number": "", "kind": "area_report", "area": "x", "period": "2026-01", "sections": [], "file": path, "sha": sha}]})
            self.assertEqual(self.call("/api/area_report/file?sha=" + sha, raw=True)[0], 404, path)
            self.assertEqual([x["there"] for x in self.call("/api/area_reports")[1]["made"]], [False], path)

    def test_an_entry_never_opens_another_report_of_its_name(self):
        """Made with everything, its file taken away, made anew with less: the file has the first one's name -- the first entry
        opens nothing any more, the second its own."""
        body = {"areas": [self.area], "period": self.month, "sections": ALL}
        first = (self.call("/api/area_report", body), self.app.letters_issued()[0])[1]
        os.remove(first["file"])
        self.call("/api/area_report", dict(body, sections=["cash"]))
        second = self.app.letters_issued()[1]
        self.assertEqual(second["file"], first["file"])
        self.assertEqual(self.call("/api/area_report/file?sha=" + first["sha"], raw=True)[0], 404)
        code, pdf = self.call("/api/area_report/file?sha=" + second["sha"], raw=True)[:2]
        self.assertEqual((code, service.doc_links.digest(pdf)), (200, second["sha"]))
        self.assertEqual([x["there"] for x in self.call("/api/area_reports")[1]["made"]], [True, False])

    def test_no_path_in_what_the_page_is_told(self):
        """A file where the area's folder should be: the system's words, not where."""
        folder = os.path.join(self.folder, "Export", "Dokumente")
        os.makedirs(folder)
        with open(os.path.join(folder, service.clean_name(self.data["areas"][self.area]["area"]["name"], 60)), "wb"):
            pass
        body = {"areas": [self.area], "period": self.month, "sections": ALL}
        code, r = self.call("/api/area_report", body)
        self.assertEqual((code, self.app.letters_issued()), (500, []))
        self.assertNotIn(os.sep + "Dokumente", r["error"]); self.assertNotIn(self.folder, r["error"])
        # ... the receipt folder itself
        shutil.rmtree(self.folder)
        with open(self.folder, "wb"):
            pass
        code, r = self.call("/api/area_report", body)
        self.assertEqual((code, r["error"]), (500, tr("br_nicht_geschrieben_s") % tr("s_belegordner_nicht_anlegbar")))

    def test_listed_without_loading_it_from_icloud(self):
        """A report iCloud Drive has taken off this Mac: listed as there, not read for it -- compared when it is looked at."""
        self.call("/api/area_report", {"areas": [self.area], "period": self.month, "sections": ALL})
        read = []
        with mock.patch.object(service.doc_links, "dataless", return_value=True), mock.patch.object(service.doc_links, "read", side_effect=lambda p: read.append(p)):
            self.assertEqual([x["there"] for x in self.call("/api/area_reports")[1]["made"]], [True])
        self.assertEqual(read, [])

    def test_kept_in_a_backup_and_merged_once(self):
        self.call("/api/area_report", {"areas": [self.area], "period": self.month, "sections": ALL})
        self.call("/api/area_report", {"areas": [self.area], "period": self.month, "sections": ["cash"]})
        reg = self.app.store.load("letters.json", {})
        self.assertTrue(service._letters_form(reg))
        for bad in ({"sections": "x"}, {"sections": [1]}, {"period": 5}):
            self.assertFalse(service._letters_form({"issued": [dict(reg["issued"][0], **bad)]}), bad)
        code, back = self.call("/api/backup", {"password": "sicher-genug-123"})
        self.assertEqual(code, 200)
        self.app.store.save("letters.json", {"issued": reg["issued"][1:]})
        code, r = self.call("/api/backup/restore", {"backup": back, "password": "sicher-genug-123", "parts": ["letters"]})
        self.assertEqual(code, 200, r)
        self.assertEqual(sorted(x["sha"] for x in self.app.letters_issued()), sorted(x["sha"] for x in reg["issued"]))

    def test_the_rent_of_an_earlier_period_is_reckoned(self):
        """Before January of last year, where the pages reckon no rent: reckoned from there -- never "unknown", never nothing."""
        cfg = json.loads(json.dumps(self.app.config))
        cfg["real_estate"] = [{"id": "o1", "name": "Parkweg", "area": self.area, "leases": [
            {"id": "l1", "tenant": "Mieterin Geheim", "start": "2024-11", "rents": [{"from": "2024-11", "net": 500, "reason": "start"}, {"from": "2025-02", "net": 600, "reason": "agreement"}],
             "payers": [{"iban": "DE00123", "name": ""}]}]}]
        self.app.save_config(cfg)
        self.assertEqual(self.call("/api/report/rebuild", {"wait": True})[0], 200)
        for period, due, late in (("2024-12", 50000, 100000), ("2024", 100000, 100000), ("2025-02", 60000, 110000), ("2025", 710000, 710000)):
            code, pdf, _ = self.call(self.url([self.area], period), raw=True)
            self.assertEqual(code, 200)
            [rep] = check_paper(self, pdf, 1, period)
            self.assertEqual(rows_of(rep, "Immobilien"), [(False, False, "Parkweg", [due, 0, late])], period)
            self.assertNotIn("Geheim", L.text(pdf))


if __name__ == "__main__":
    unittest.main()
