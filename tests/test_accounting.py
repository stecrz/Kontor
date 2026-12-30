"""Bookkeeping files (accounting_files.py, skr.py): trial balance, short-term income statement and statement of values read from CSV,
Excel and PDF -- every figure that counts is the one the made-up company's entries give (accounting_worlds.py), what is not certain
is listed, never counted; the chart of accounts and the length of its numbers; periods in every way they are written."""
import base64
import copy
import json
import os
import random
import re
import shutil
import sys
import tempfile
import time
import types
import unittest
import zlib
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
__import__("program")  # the program's parts on the path (src/<area>/), also when run alone
import accounting as B          # noqa: E402
import accounting_files as A    # noqa: E402
import accounting_worlds as W   # noqa: E402
import fixtures as F            # noqa: E402
import pdf_tables as P          # noqa: E402
import skr                      # noqa: E402
import table_text as X          # noqa: E402

DOCS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assistant_eval", "docs")


def laid_out(name: str) -> dict:
    """A made-up document (written in columns of one width per letter) as the words of its pages, read as a PDF is."""
    pages, y = [[]], 0
    with open(os.path.join(DOCS, name + ".txt"), encoding="utf-8") as f:
        for ln in f.read().split("\n"):
            if re.search(r"Blatt [2-9]\d*$", ln):
                pages.append([])
                y = 0
            y += 120
            if not re.fullmatch(r"\s*-+", ln):
                pages[-1] += [[400 + m.start() * 50, y, (m.end() - m.start()) * 50, 90, m.group()] for m in re.finditer(r"\S+(?: \S+)*", ln)]
    return P.book({"pages": [{"n": i + 1, "w": 9000, "h": 12000, "how": "pdf", "items": p} for i, p in enumerate(pages)], "count": len(pages), "cut": False})


def csv(text: str) -> dict:
    return X.read_csv(text.encode("utf-8"))


def chosen(r: dict, places: str) -> str:
    """The user's answer to which columns are the balance: the one of the choices with these places."""
    return next(c["id"] for c in r["which_columns"] if c["id"].split("~")[0] == places)


def listed(rows, name="SuSa.xlsx", **k) -> dict:
    """Rows of texts and numbers as an Excel file, read."""
    return A.read(X.read_xlsx(W.as_excel([[None if c is None else ("c", round(c * 100)) if isinstance(c, float) else ("a", str(c)) if isinstance(c, int) else ("t", c) for c in r]
                                           for r in rows])), name, **k)


HEAD = ["Konto", "Bezeichnung", "EB-Wert", "Soll", "Haben", "Saldo"]
SMALL = [HEAD, [1200, "Bank", 1000.0, 500.0, 200.0, 1300.0], [1400, "Forderungen aus Lieferungen und Leistungen", 300.0, 0.0, 100.0, 200.0],
         [1600, "Verbindlichkeiten aus Lieferungen und Leistungen", -300.0, 50.0, 0.0, -250.0], [8400, "Erlöse 19 % USt", 0.0, 0.0, 500.0, -500.0],
         [4120, "Gehälter", 0.0, 250.0, 0.0, 250.0], [800, "Gezeichnetes Kapital", -1000.0, 0.0, 0.0, -1000.0]]


class Periods(unittest.TestCase):
    def test_every_way_they_are_written(self):
        for text, want in (("Okt/2026", ("2026-10", "2026-10", "month")), ("Oktober 2026", ("2026-10", "2026-10", "month")), ("10/2026", ("2026-10", "2026-10", "month")),
                           ("Mär/2026", ("2026-03", "2026-03", "month")), ("Mrz 2026", ("2026-03", "2026-03", "month")), ("2026-10", ("2026-10", "2026-10", "month")),
                           ("Jan/2026 - Okt/2026", ("2026-01", "2026-10", "range")), ("Jan-Okt/2026", ("2026-01", "2026-10", "range")),
                           ("Januar bis Oktober 2026", ("2026-01", "2026-10", "range")), ("01.01.2026 - 31.10.2026", ("2026-01", "2026-10", "range")),
                           ("vom 1.1.2026 bis zum 31.10.2026", ("2026-01", "2026-10", "range")), ("01/2026 – 10/2026", ("2026-01", "2026-10", "range")),
                           ("Jul/2025 - Jun/2026", ("2025-07", "2026-06", "range")), ("Okt-Mär/2026", ("2025-10", "2026-03", "range")),
                           ("zum 31. Dezember 2025", ("2025-12", "2025-12", "day")), ("31.12.2025", ("2025-12", "2025-12", "day")), ("29.02.2028", ("2028-02", "2028-02", "day")),
                           ("Geschäftsjahr 2025", ("2025-01", "2025-12", "year")), ("2026-10-01", ("2026-10", "2026-10", "month"))):
            self.assertEqual(A.periods(text), [want], text)

    def test_every_stretch_in_every_way(self):
        """Any stretch of up to twelve months, whole years and those that cross a January among them, as programs write it: the same period each time."""
        import calendar
        names = "Januar Februar März April Mai Juni Juli August September Oktober November Dezember".split()
        for a in range(1, 13):
            for n in range(2, 13):
                y1, b = 2025 + (a + n - 2) // 12, (a + n - 2) % 12 + 1
                day = calendar.monthrange(y1, b)[1]
                ways = ["%s %d - %s %d" % (names[a - 1], 2025, names[b - 1], y1), "%s %d bis %s %d" % (names[a - 1], 2025, names[b - 1], y1), "%s/%d - %s/%d" % (names[a - 1][:3], 2025, names[b - 1][:3], y1),
                        "01.%02d.2025 - %d.%02d.%d" % (a, day, b, y1), "01.%02d.2025 bis %d.%02d.%d" % (a, day, b, y1), "%02d/2025 - %02d/%d" % (a, b, y1), "vom 1.%d.2025 bis zum %d.%d.%d" % (a, day, b, y1)]
                ways += ["%s - %s %d" % (names[a - 1], names[b - 1], y1), "%s bis %s %d" % (names[a - 1], names[b - 1], y1), "%s-%s/%d" % (names[a - 1][:3], names[b - 1][:3], y1)]
                for way in ways:
                    got = A._period(["Summen- und Saldenliste " + way], [], "x.csv")
                    self.assertEqual((got["from"], got["to"], got["assumed"]), ("2025-%02d" % a, "%d-%02d" % (y1, b), False), way)

    def test_no_period(self):
        """A day in the middle of a month (when it was printed), a time, an account, an amount, a range the wrong way round: none."""
        for text in ("Datum 31.10.2026", "gedruckt am 30.11.2026 10:15", "18.11.2026", "4400", "1.234,56", "Blatt 2", "Berater 48213", "13/2026", "Dez/2026 - Jan/2026", "31.02.2026",
                     "Jan/2020 - Okt/2026", ""):
            self.assertEqual(A.periods(text), [], text)

    def test_of_a_file(self):
        """The title first, then the columns, then the file's name; the start is said, or January (and called assumed); two different ends: none."""
        one = lambda title, heads, name="": tuple(A._period(title, heads, name)[k] for k in ("from", "to", "by", "assumed"))
        self.assertEqual(one(["Oktober 2026"], ["Okt/2026 Soll", "Jan-Okt Soll"]), ("2026-01", "2026-10", "file", False))
        self.assertEqual(one(["Oktober 2026"], []), ("2026-01", "2026-10", "file", True))
        self.assertEqual(one([], ["Okt/2026", "Jan/2026 - Okt/2026", "Jan/2025 - Okt/2025"]), ("2026-01", "2026-10", "file", False))
        self.assertEqual(one(["März 2026"], ["Okt-Mär Soll"]), ("2025-10", "2026-03", "file", False))
        self.assertEqual(one([], [], "SuSa_10_2026.xlsx"), ("2026-01", "2026-10", "name", True))
        self.assertEqual(one([], [], "SuSa 202610.csv"), ("2026-01", "2026-10", "name", True))
        self.assertEqual(one([], [], "Bilanz 2025.pdf"), ("2025-01", "2025-12", "name", False))
        self.assertEqual(one(["Oktober 2026", "September 2026"], []), ("", "", "", False))
        self.assertEqual(one([], [], "Liste.csv"), ("", "", "", False))
        self.assertEqual(one(["Datum 18.11.2026"], [], "SuSa_2026-11-18.csv"), ("", "", "", False))          # the day it was exported

    def test_the_accounts_of_the_result_run_since_the_year_began(self):
        """A list that balances holds them since the last closing, whatever stretch its heading names: 01.10. - 31.10. is January to October; the
        opening balances, a business year named, or the month the user said decide where they can."""
        def read(title, first=0, heads="Saldo", vals=("10,00", "5,00", "-15,00")):
            r = A.read(csv("Summen- und Saldenliste %s\nKonto;Bezeichnung;%s\n1200;Bank;%s\n0800;Gezeichnetes Kapital;%s\n8400;Umsatzerlöse;%s\n" % ((title, heads) + vals)), "x.csv", first=first)
            return r["from"], r["to"], r["assumed"], r.get("named")
        for title, want, july in (("Oktober 2026", ("2026-01", "2026-10", True, None), ("2026-07", "2026-10", False, None)), ("01.10.2026 - 31.10.2026", ("2026-01", "2026-10", True, "2026-10"), ("2026-07", "2026-10", False, "2026-10")),
                                  ("April bis Juni 2026", ("2026-01", "2026-06", True, "2026-04"), ("2025-07", "2026-06", False, "2026-04")), ("Januar bis März 2026", ("2026-01", "2026-03", False, None), ("2025-07", "2026-03", False, "2026-01")),
                                  ("01.07.2026 - 31.10.2026", ("2026-07", "2026-10", True, None), ("2026-07", "2026-10", False, None)), ("Juli 2025 bis März 2026", ("2025-07", "2026-03", False, None), ("2025-07", "2026-03", False, None)), ("Juli 2025 bis Juni 2026", ("2025-07", "2026-06", False, None),) * 1 + (("2025-07", "2026-06", False, None),),
                                  ("Wirtschaftsjahr 01.07.2025 - 30.06.2026 Oktober 2025", ("2025-07", "2025-10", False, None), ("2025-07", "2025-10", False, None))):
            self.assertEqual((read(title), read(title, 7)), (want, july), title)
        heads = "EB-Wert;Soll;Haben;Saldo"
        began, ran = ("8,00;2,00;0,00;10,00", "-8,00;0,00;0,00;-8,00", "0,00;0,00;2,00;-2,00"), ("8,00;2,00;0,00;10,00", "-5,00;0,00;0,00;-5,00", "-3,00;0,00;2,00;-5,00")
        # accounts of the result without an opening balance: those of 1 January have none either, whatever month the heading names -- no proof that
        # the figures are the month's (a company founded in October: the same sum, the start named as assumed)
        self.assertEqual(read("01.10.2026 - 31.10.2026", 0, heads, began), ("2026-01", "2026-10", True, "2026-10"))
        self.assertEqual(read("01.10.2026 - 31.10.2026", 7, heads, began), ("2026-07", "2026-10", False, "2026-10"))
        self.assertEqual(read("01.10.2026 - 31.10.2026", 0, "EB-Wert;Soll Monat;Haben Monat;Soll kumuliert;Haben kumuliert;Saldo",
                              ("8,00;1,00;0,00;2,00;0,00;10,00", "-8,00;0,00;0,00;0,00;0,00;-8,00", "0,00;0,00;1,00;0,00;2,00;-2,00")), ("2026-01", "2026-10", True, "2026-10"))
        # ... nor is a month or a quarter the business year because that word stands in the heading as well
        for title, year, named in (("Wirtschaftsjahr 2025/2026 01.06.2026 - 30.06.2026", ("2025-07", "2026-06"), "2026-06"), ("Laufendes Geschäftsjahr 01.10.2026 - 31.10.2026", ("2026-07", "2026-10"), "2026-10"),
                                   ("Wirtschaftsjahr: 2026/2027 Periode: 01.09.2026-30.09.2026", ("2026-07", "2026-09"), "2026-09"), ("Geschäftsjahr 2025/2026 01.04.2026 - 30.06.2026", ("2025-07", "2026-06"), "2026-04"),
                                   ("Geschäftsjahr 01.10.2026 - 31.10.2026", ("2026-07", "2026-10"), "2026-10"), ("Geschäftsjahr Periode 01.10.2026 - 31.10.2026", ("2026-07", "2026-10"), "2026-10")):
            self.assertEqual(read(title, 7, heads, began), (*year, False, named), title)
            self.assertEqual(read(title, 0, heads, began)[2:] in ((True, named), (False, named)), True, title)
        for title in ("Rumpfgeschäftsjahr vom 01.12.2026 - 31.12.2026", "Rumpfwirtschaftsjahr: Dezember 2026"):
            self.assertEqual(read(title, 7, heads, began)[0], "2026-12" if "vom" in title else "2026-07", title)
        # the business year named: from its first month; a stretch that is the business year itself, or an earlier one than the user said: as it stands
        for title, want in (("Wirtschaftsjahr 2026 01.10.2026 - 31.10.2026", ("2026-01", "2026-10", False, "2026-10")), ("Wirtschaftsjahr 01.01.2025 - 30.06.2025", ("2025-01", "2025-06", False, None)),
                            ("Rumpfgeschäftsjahr 01.10.2026 - 31.12.2026", ("2026-10", "2026-12", False, None)), ("01.01.2024 - 30.09.2024", ("2024-01", "2024-09", False, None))):
            for first in (0, 7):
                self.assertEqual(read(title, first, heads, began), want, (title, first))
        self.assertEqual(read("01.01.2025 - 30.06.2025", 7, heads, began), ("2024-07", "2025-06", True, "2025-01"))          # (the user says July, the heading January: said to be assumed)
        self.assertEqual(read("01.10.2026 - 31.10.2026", 0, heads, ran), ("2026-01", "2026-10", True, "2026-10"))
        self.assertEqual(read("01.07.2026 - 31.10.2026", 0, heads, ran), ("2026-01", "2026-10", True, "2026-07"))

    def test_the_business_year_in_a_statement(self):
        """Kumuliert runs since the business year began: as the user said for the company, where the file does not name it."""
        text = csv("Betriebswirtschaftliche Auswertung Oktober 2026\nBezeichnung;Monat;Kumuliert\nUmsatzerlöse;1,00;4,00\nRohertrag;1,00;4,00\nGesamtkosten;0,00;0,00\nBetriebsergebnis;1,00;4,00\n")
        cols = lambda first: [(c["from"], c["to"]) for c in A.read(text, "x.csv", first=first)["cols"]]
        self.assertEqual((sorted(cols(0)), sorted(cols(7))), ([("2026-01", "2026-10"), ("2026-10", "2026-10")], [("2026-07", "2026-10"), ("2026-10", "2026-10")]))

    def test_how_far_in_the_business_year(self):
        """Only the business year is named with a year: the month, period or quarter beside it says how far; what cannot be told is asked."""
        one = lambda *title: tuple(A._period(list(title), [], "x.csv")[k] for k in ("from", "to"))
        for beside, want in (("Monat Oktober", ("2025-01", "2025-10")), ("Stand Oktober", ("2025-01", "2025-10")), ("Oktober", ("2025-01", "2025-10")), ("Buchungsperiode von 1 bis 10", ("2025-01", "2025-10")),
                             ("Periode 001.2025 - 010.2025", ("2025-01", "2025-10")), ("Zeitraum: Jan - Okt", ("2025-01", "2025-10")), ("1. - 3. Quartal", ("2025-01", "2025-09")), ("I. - III. Quartal", ("2025-01", "2025-09")),
                             ("Periode 4 bis 6", ("2025-04", "2025-06")), ("1. Halbjahr", ("2025-01", "2025-06")), ("Stand 31.10.2025", ("2025-01", "2025-10")), ("Periode 13", ("2025-01", "2025-12")), ("Monat: 10", ("2025-01", "2025-10")), ("", ("2025-01", "2025-12")),
                             ("August Müller GmbH", ("", "")), ("Jan Müller GmbH", ("2025-01", "2025-12")), ("Periode 10 bis 4", ("", "")), ("Monat Oktober, Periode 9", ("", "")), ("Stand 31.03.2026", ("", ""))):
            self.assertEqual(one("Geschäftsjahr 2025", beside), want, beside)
        self.assertEqual(one("Geschäftsjahr 01.07.2025 - 30.06.2026", "Monat Oktober"), ("2025-07", "2025-10")); self.assertEqual(one("Geschäftsjahr 01.07.2025 - 30.06.2026", "Q2"), ("", ""))
        self.addCleanup(lambda: A._due.__dict__.clear())          # its company's business year begins in another month: "2025" alone may be either year
        for first, want in ((1, ("2025-01", "2025-12", False)), (0, ("2025-01", "2025-12", False)), (7, ("", "", False))):
            A._due.first = first
            got = A._period(["Geschäftsjahr 2025"], [], "x.csv")
            self.assertEqual((got["from"], got["to"], got["assumed"]), want, first)
        A._due.__dict__.clear()
        for text, want in (("01-10/2026", ("2026-01", "2026-10")), ("01.-10.2026", ("2026-01", "2026-10")), ("1.-31.10.2026", ("2026-10", "2026-10")), ("001.2026 - 010.2026", ("2026-01", "2026-10"))):
            self.assertEqual([p[:2] for p in A.periods(text)], [want], text)


class Documents(unittest.TestCase):
    """The three documents as DATEV lays them out (made up), as PDFs."""

    def test_trial_balance(self):
        r = A.read(laid_out("susa_2026_10"), "x.pdf")
        self.assertEqual((r["kind"], r["from"], r["to"], r["assumed"], r["chart"], r["digits"]), ("susa", "2026-01", "2026-10", False, "SKR03", 4))
        self.assertEqual((len(r["lines"]), r["unsure"], r["personal"]), (88, [], []))
        c = r["checks"]
        self.assertEqual((c["diff"], c["proven"], c["sums_wrong"]), (0, 88, [])); self.assertEqual(c["sums"], c["sums_equal"]); self.assertGreater(c["sums"], 20)
        by = {e["no"]: e for e in r["lines"]}
        self.assertEqual((by["1200"]["b"], by["0630"]["b"], by["8400"]["b"], by["0480"]["b"]), (51044666, -32700000, -189871333, 0))
        self.assertEqual((by["0027"]["m"], by["8300"]["m"], by["0027"]["name"]), (-92000, -112175154, "EDV-Software"))

    def test_income_statement(self):
        r = A.read(laid_out("bwa_2026_10"), "x.pdf")
        self.assertEqual((r["kind"], r["from"], r["to"], r["unsure"]), ("bwa", "2026-01", "2026-10", []))
        self.assertEqual([(c["from"], c["to"]) for c in r["cols"][:3]], [("2026-10", "2026-10"), ("2026-01", "2026-10"), ("2026-09", "2026-09")])
        self.assertTrue(all(c["ok"] and not c["wrong"] for c in r["cols"])); self.assertEqual(len(r["cols"]), 13)       # ten months, the year, and both of last year
        v = {e["key"]: e["v"] for e in r["rows"]}
        self.assertEqual((v["operating"][0], v["operating"][1], v["depreciation"][1], v["revenue"][1], v["result"][1]), (4680957, 18298624, 16305326, 1240544279, 11030681))
        self.assertEqual(sum(v["revenue"][i] for i, c in enumerate(r["cols"]) if c["from"] == c["to"] and c["to"][:4] == "2026"), v["revenue"][1])

    def test_statement_of_values(self):
        r = A.read(laid_out("wertenachweis_2025"), "x.pdf")
        self.assertEqual((r["kind"], r["to"], r["unsure"], len(r["lines"])), ("proof", "2025-12", [], 27))
        self.assertEqual([c["to"] for c in r["cols"]], ["2025-12", "2024-12"])
        by = {e["no"]: e for e in r["lines"]}
        self.assertEqual((by["1200"]["v"], by["1200"]["pos"]), ([54426537, 39819967], "III. Kassenbestand, Guthaben bei Kreditinstituten"))
        self.assertEqual((by["0320"]["pos"], r["checks"]["sums"]), ("2. Andere Anlagen, Betriebs- und Geschäftsausstattung", r["checks"]["sums_equal"]))


class TrialBalance(unittest.TestCase):
    def test_small(self):
        r = listed(SMALL)
        self.assertEqual((r["kind"], r["chart"], r["digits"], r["unsure"]), ("susa", "SKR03", 4, []))
        self.assertEqual({e["no"]: e["b"] for e in r["lines"]}, {"1200": 130000, "1400": 20000, "1600": -25000, "8400": -50000, "4120": 25000, "800": -100000})
        self.assertEqual((r["from"], r["to"], r["checks"]["diff"], r["checks"]["proven"]), ("", "", 0, 6))
        self.assertEqual([skr.four(e["no"], 4) for e in r["lines"]][-1], "0800")         # Excel's 800

    def test_a_line_that_does_not_add_up_is_listed_not_counted(self):
        rows = [list(r) for r in SMALL]
        rows[2][3] = 0.01
        r = listed(rows)
        self.assertEqual([(u["no"], u["why"], u["row"]) for u in r["unsure"]], [("1400", "sum", 3)])
        self.assertNotIn("1400", [e["no"] for e in r["lines"]]); self.assertEqual(r["checks"]["diff"], -20000)       # what is missing shows

    def test_figures_that_are_none(self):
        for bad in ("12.345", "n/a", "100 USD", "1,234,5", "12O,00", "#WERT!"):
            rows = [list(r) for r in SMALL]
            rows[3][5] = bad
            r = listed(rows)
            self.assertEqual([(u["no"], u["why"]) for u in r["unsure"]], [("1600", "figure")], bad)
        rows = [list(r) for r in SMALL]
        rows[3][5] = None                                # nothing there although the line comes to something: not taken for nought
        self.assertEqual([(u["no"], u["why"]) for u in listed(rows)["unsure"]], [("1600", "sum")])
        self.assertRaises(A.Bad, A.cents, ("n", "1.005", "")); self.assertRaises(A.Bad, A.cents, ("m", "-5 H", "")); self.assertRaises(A.Bad, A.cents, ("n", "1" * 20, ""))
        self.assertEqual((A.cents(("n", "1.10000001", "")), A.cents(("m", "5 H", "")), A.cents(("t", "–", "")), A.cents(None)), (110, -500, None, None))

    def test_twice(self):
        """An account more than once in the list -- a line printed again, sub-accounts, their sum: none counts by itself, each the user takes does."""
        rows = SMALL + [[1200, "Bank", 0.0, 10.0, 0.0, 10.0]]
        r = listed(rows)
        self.assertEqual([(u["no"], u["why"], u["v"]) for u in r["unsure"]], [("1200", "double", 130000), ("1200", "double", 1000)])
        self.assertNotIn("1200", [e["no"] for e in r["lines"]])
        r = listed(rows, fixes={u["src"]: {"v": u["v"]} for u in r["unsure"]})
        self.assertEqual(([e["b"] for e in r["lines"] if e["no"] == "1200"], r["checks"]["diff"]), ([130000, 1000], 1000))

    def test_without_sides(self):
        """Balances without a sign: with debit and credit beside them the line proves its side; without, nobody can tell."""
        rows = [[abs(c) if isinstance(c, float) else c for c in r] for r in SMALL]
        r = listed(rows)
        self.assertEqual({e["no"]: e["b"] for e in r["lines"]}, {"1200": 130000, "1400": 20000, "1600": -25000, "8400": -50000, "4120": 25000})
        self.assertEqual([(u["no"], u["why"]) for u in r["unsure"]], [("800", "side")])        # nothing moved: 1.000 on which side?
        r = listed([r[:2] + r[5:] for r in rows])
        self.assertEqual(({u["why"] for u in r["unsure"]}, r["lines"]), ({"side"}, []))

    def test_only_balances(self):
        """A list of balances with signs: the names say what a minus means -- turned where it means debit; where they do not, the user does."""
        only = [r[:2] + r[5:] for r in SMALL]
        want = {"1200": 130000, "1400": 20000, "1600": -25000, "8400": -50000, "4120": 25000, "800": -100000}
        self.assertEqual({e["no"]: e["b"] for e in listed(only)["lines"]}, want)
        turned = [r[:2] + [-c if isinstance(c, float) else c for c in r[2:]] for r in only]
        self.assertEqual({e["no"]: e["b"] for e in listed(turned)["lines"]}, want)
        blank = [only[0]] + [[r[0], "Konto %s" % "abcdefg"[i], r[2]] for i, r in enumerate(only[1:])]
        r = listed(blank)
        self.assertEqual((r["lines"], r["which_side"], {u["why"] for u in r["unsure"]}), ([], True, {"side"}))
        self.assertEqual({e["no"]: e["b"] for e in listed(blank, fixes={"side": 1})["lines"]}, want)
        self.assertEqual({e["no"]: e["b"] for e in listed(blank, fixes={"side": -1})["lines"]}, {k: -v for k, v in want.items()})

    def test_an_opening_balance_that_cannot_be_read_is_never_left_out(self):
        """No balance column, and in the one of the opening balances something stands that is no figure: that line is not debit less credit."""
        rows = [r[:5] for r in SMALL]
        rows = [rows[0]] + [r[:2] + ["siehe Vorjahr" if r[0] in (1200, 800) else r[2]] + r[3:] for r in rows[1:]]
        r = listed([["Summen- und Saldenliste Januar - Oktober 2026"]] + rows)
        self.assertEqual([(u["no"], u["why"]) for u in r["unsure"]], [("1200", "figure"), ("800", "figure")])
        self.assertEqual({e["no"]: e["b"] for e in r["lines"]}, {"1400": 20000, "1600": -25000, "8400": -50000, "4120": 25000})

    def test_two_pairs_and_nothing_that_says_which_is_the_years(self):
        rows = [["Konto", "Bezeichnung", "Soll", "Haben", "Soll", "Haben"]] + [[r[0], r[1], r[3] / 2, r[4] / 2, r[3], r[4]] for r in SMALL[1:]]
        r = listed(rows)
        self.assertEqual((r["lines"], {u["why"] for u in r["unsure"]}), ([], {"columns"}))
        rows[0] = ["Konto", "Bezeichnung", "Okt/2026 Soll", "Okt/2026 Haben", "Jan-Okt Soll", "Jan-Okt Haben"]
        r = listed(rows)                                 # (the year's bookings, but no opening balance: no balance of the bank)
        self.assertEqual((r["lines"], [(c["id"].split("~")[0], c["label"]) for c in r["which_columns"]]), ([], [("0-1", "Okt/2026 Soll − Okt/2026 Haben"), ("2-3", "Jan-Okt Soll − Jan-Okt Haben")]))
        r = listed(rows, fixes={"columns": chosen(r, "2-3")})
        self.assertEqual(({e["no"]: (e["b"], e["m"]) for e in r["lines"]}["1200"], r["to"]), ((30000, 15000), "2026-10"))

    def test_which_column_is_the_balance(self):
        """Several balances, or only what was booked: the headings say which it is -- the month before, the year before, the month alone never --,
        and where they do not, the user is asked, and nothing counts."""
        acc = [("0420", "Büroeinrichtung", 1000, (0, 0), (0, 0)), ("1200", "Bank", 4000, (9000, 8000), (900, 700)), ("1400", "Forderungen aus Lieferungen und Leistungen", 3500, (6000, 6500), (600, 500)),
               ("0800", "Gezeichnetes Kapital", -6000, (0, 0), (0, 0)), ("1600", "Verbindlichkeiten aus Lieferungen und Leistungen", -2500, (3000, 1500), (300, 150)),
               ("4120", "Gehälter", 0, (2500, 0), (250, 0)), ("4210", "Miete", 0, (500, 0), (50, 0)), ("8400", "Erlöse 19 % USt", 0, (0, 5000), (0, 500))]
        eur = lambda v: "%d,00" % v if v else ""
        now = lambda a: a[2] + a[3][0] - a[3][1]
        of = {"now": now, "open": lambda a: a[2], "year s": lambda a: a[3][0], "year h": lambda a: a[3][1], "month s": lambda a: a[4][0], "month h": lambda a: a[4][1],
              "before": lambda a: now(a) - a[4][0] + a[4][1], "net": lambda a: a[4][0] - a[4][1], "half": lambda a: now(a) / 2, "now s": lambda a: max(now(a), 0), "now h": lambda a: max(-now(a), 0),
              "-now h": lambda a: min(now(a), 0), "months": lambda a: now(a) - a[2] - a[4][0] + a[4][1], "open s": lambda a: max(a[2], 0), "open h": lambda a: max(-a[2], 0),
              "half s": lambda a: max(now(a), 0) / 2, "half h": lambda a: max(-now(a), 0) / 2}
        file = lambda *cols: A.read(csv("Muster GmbH\nSummen- und Saldenliste Oktober 2026\nKonto;Bezeichnung;%s\n" % ";".join(c for c, _ in cols) + "".join("%s;%s;%s\n" % (a[0], a[1], ";".join(eur(of[k](a)) for _, k in cols)) for a in acc)), "SuSa.csv")
        want = {a[0]: now(a) * 100 for a in acc}
        for cols in ([("Soll", "year s"), ("Haben", "year h"), ("Saldo", "now")], [("Anfang", "open"), ("Soll", "year s"), ("Haben", "year h"), ("Saldo", "now")], [("Stand 1.1.", "open"), ("Soll", "year s"), ("Haben", "year h"), ("Saldo", "now")],
                     [("Soll", "year s"), ("Haben", "year h"), ("Saldo Soll", "now s"), ("Saldo Haben", "now h")], [("Saldo 2025", "half"), ("Saldo 2026", "now")], [("Saldo VJ", "half"), ("Saldo", "now")],
                     [("Saldo 31.12.2025", "half"), ("Saldo 31.10.2026", "now")], [("Saldo Sep Soll", "half s"), ("Saldo Sep Haben", "half h"), ("Saldo Okt Soll", "now s"), ("Saldo Okt Haben", "now h")],
                     [("Saldo Vormonat", "before"), ("Soll", "month s"), ("Haben", "month h"), ("Saldo", "now")], [("Saldo alt", "before"), ("Soll", "month s"), ("Haben", "month h"), ("Saldo neu", "now")],
                     [("Saldovortrag", "open"), ("Saldo Vormonate", "months"), ("Soll Berichtszeitraum", "month s"), ("Haben Berichtszeitraum", "month h"), ("Kumulierter Saldo", "now")],
                     [("Monat Soll", "month s"), ("Monat Haben", "month h"), ("Monat Saldo", "net"), ("Jahr Soll", "year s"), ("Jahr Haben", "year h"), ("Saldo", "now")],
                     [("Soll", "month s"), ("Haben", "month h"), ("Saldo", "net"), ("Saldo kumuliert", "now")], [("Plansaldo", "half"), ("Saldo", "now")], [("Saldo Soll", "now s"), ("Saldo Haben", "-now h")],
                     [("EB-Wert Aktiva", "open s"), ("EB-Wert Passiva", "open h"), ("Summe Per. 10 Soll", "month s"), ("Summe Per. 10 Haben", "month h"), ("Summe Per. 1 - 10 Soll", "year s"), ("Summe Per. 1 - 10 Haben", "year h"),
                      ("Saldo Per. 10 Soll", "now s"), ("Saldo Per. 10 Haben", "now h")], [("EB-Wert", "open"), ("Jahresverkehrszahlen Soll", "year s"), ("Jahresverkehrszahlen Haben", "year h")]):
            r = file(*cols)
            self.assertEqual(({e["no"]: e["b"] for e in r["lines"]}, r["unsure"], r["to"]), (want, [], "2026-10"), cols)
        for cols, right in (([("Umsatz Soll", "year s"), ("Umsatz Haben", "year h")], None), ([("Jahresverkehrszahlen Soll", "year s"), ("Jahresverkehrszahlen Haben", "year h")], None),
                            ([("EB-Wert", "open"), ("Soll Okt/2026", "month s"), ("Haben Okt/2026", "month h")], None), ([("EB-Wert", "open"), ("Soll", "year s"), ("Haben", "year h")], "0+1-2"),
                            ([("Saldo A", "half"), ("Saldo B", "now")], "1"), ([("Aug 2026", "half"), ("Sep 2026", "net"), ("Okt 2026", "now")], "2"), ([("Betrag 1", "now"), ("Betrag 2", "half")], "0"),
                            ([("Soll", "month s"), ("Haben", "month h"), ("Saldo", "net")], None)):
            r = file(*cols)
            self.assertEqual((r["lines"], r["checks"]["diff"], {u["why"] for u in r["unsure"]}), ([], 0, {"columns"}), cols)
            self.assertTrue(r["which_columns"] and all(c["label"] and "v" in c for c in r["which_columns"]), cols)
            if right:
                right = chosen(r, right)
                book = csv("Muster GmbH\nSummen- und Saldenliste Oktober 2026\nKonto;Bezeichnung;%s\n" % ";".join(c for c, _ in cols) + "".join("%s;%s;%s\n" % (a[0], a[1], ";".join(eur(of[k](a)) for _, k in cols)) for a in acc))
                r = A.read(book, "SuSa.csv", fixes={"columns": right})
                self.assertEqual(({e["no"]: e["b"] for e in r["lines"]}, r["unsure"], r.get("which_columns")), (want, [], None), cols)
                self.assertTrue(A.read(book, "SuSa.csv", fixes={"columns": "9~000000"})["which_columns"])          # (a column it does not have: asked again)

    def small(self, title, heads, values, name="SuSa.csv", capital=True, seen="2026-11", **fixes):
        """A list of four accounts (opening balance, debit, credit of the year) under these headings; values: what stands in the columns."""
        acc = [("0420", "Büroeinrichtung", 1000, 0, 100), ("1200", "Bank", 9000, 9000, 8000), ("0650", "Darlehen Bank", -8000, 500, 0), ("4120", "Gehälter", 0, 2500, 0), ("8400", "Erlöse 19 % USt", 0, 0, 3900)] \
            + ([("0800", "Gezeichnetes Kapital", -2000, 0, 0)] if capital else [("1360", "Geldtransit", -2000, 0, 0)])
        of = {"o": lambda a: a[2], "s": lambda a: a[3], "h": lambda a: a[4], "b": lambda a: a[2] + a[3] - a[4], "net": lambda a: a[3] - a[4], "before": lambda a: (a[2] + a[3] - a[4]) // 2, "ms": lambda a: a[3] // 2, "mh": lambda a: a[4] // 2,
              "mn": lambda a: a[3] // 2 - a[4] // 2}
        eur = lambda v: "%d,00" % v if v else ""
        book = csv("Muster GmbH\nSummen- und Saldenliste %s\nKonto;Bezeichnung;%s\n" % (title, heads) + "".join("%s;%s;%s\n" % (a[0], a[1], ";".join(eur(of[v](a)) for v in values.split())) for a in acc))
        r = A.read(book, name, seen=seen, fixes=fixes)
        want = {a[0]: of["b"](a) * 100 for a in acc}
        return r, {k: v for k, v in ((e["no"], e["b"]) for e in r["lines"]) if v != want[k]}, len(r["lines"]) == len(acc), book, want

    def test_an_opening_balance_is_told_from_the_balance(self):
        """What the review found: a balance taken for the opening one, an opening one for the balance, a month's for the year's."""
        jan, year = "Januar - Oktober 2026", "Geschäftsjahr 2026"
        for title, heads, values, to in ((year, "Soll;Haben;Saldo Okt 2026", "s h b", "2026-10"), ("Wirtschaftsjahr 01.01.2026 - 31.12.2026", "Soll;Haben;Saldo 31.10.2026", "s h b", "2026-10"),
                                         (jan, "Soll Okt;Haben Okt;Saldo Okt;Soll kum.;Haben kum.;Saldo kum.", "ms mh mn s h b", "2026-10"), (jan, "Saldo Okt;Saldo kum.", "mn b", "2026-10"),
                                         (jan, "Saldo 01.01.2026;Soll;Haben", "o s h", "2026-10"), ("01.01.2026 - 31.10.2026", "Saldo 1.1.2026;Soll;Haben", "o s h", "2026-10"),
                                         ("", "Saldo 31.12.2025;Soll;Haben;Saldo", "o s h b", "")):
            r, wrong, whole, _, _ = self.small(title, heads, values)
            self.assertEqual((wrong, whole, r["unsure"], r["to"]), ({}, True, [], to), (title, heads))

    def test_what_only_the_user_can_tell(self):
        """Nothing counts until the user says which column it is -- and the right answer is among those offered."""
        jan, okt = "Januar - Oktober 2026", "Oktober 2026"
        for title, heads, values, capital, right in ((okt, "Saldo 01.01.2026;Soll;Haben", "o s h", True, "0+1-2"), (jan, "Soll;Haben;Saldo", "s h net", True, None), (jan, "Soll;Haben;Saldo", "s h net", False, None),
                                                     (jan, "EB-Wert;Soll;Haben;Saldo", "o s h net", True, "0+1-2"), (jan, "EB-Wert;Soll;Haben;Saldo", "o s h net", False, "0+1-2"), (okt, "Saldo Monat", "mn", True, None),
                                                     (okt, "Saldo Okt", "mn", True, None), (okt, "Saldo Okt", "mn", False, None), (okt, "Saldo Okt", "b", False, "0"), (jan, "Soll Okt;Haben Okt;Saldo Okt;Soll kum.;Haben kum.;Saldo", "ms mh mn s h b", False, "5"),
                                                     ("", "Saldo;Saldo 31.12.2025", "b o", True, "0"), (jan, "Saldo Vormonat;Soll;Haben", "before ms mh", True, "0+1-2"), (jan, "Saldo A;Saldo B", "o b", True, "1")):
            r, wrong, whole, book, want = self.small(title, heads, values, capital=capital)
            say = (title, heads, capital)
            self.assertEqual((r["lines"], bool(r.get("which_columns"))), ([], True), say)
            if right:
                r = A.read(book, "SuSa.csv", seen="2026-11", fixes={"columns": chosen(r, right)})
                self.assertEqual({e["no"]: e["b"] for e in r["lines"]}, want if "before" not in values else {e["no"]: e["b"] for e in r["lines"]}, say)
                self.assertEqual((len(r["lines"]), r["unsure"], r.get("which_columns")), (6, [], None), say)
                if not title:
                    self.assertEqual(r["to"], "", say)   # (31.12.2025 stands above the other column)

    def test_headings_that_hold_a_word_of_the_page(self):
        """Saldo bis Datum is a heading like others; a balance in another currency is never the one in euros; the year before proves nothing."""
        body = lambda title, heads, *v: csv("Saldenliste %s\nKonto;Bezeichnung;%s\n" % (title, heads) + "".join("%s;%s;%s\n" % x for x in zip(("0420", "1200", "0800"), ("Büro", "Bank", "Gezeichnetes Kapital"), v)))
        got = lambda *a: (lambda r: ({e["no"]: e["b"] // 100 for e in r["lines"]}, bool(r.get("which_columns"))))(A.read(body(*a), "x.csv"))
        want = ({"0420": 9, "1200": 11, "0800": -20}, False)
        self.assertEqual(got("Oktober 2026", "Nettobewegung;Saldo bis Datum", "1,00;9,00", "2,00;11,00", "0,00;-20,00"), want)
        self.assertEqual(got("Oktober 2026", "Bewegung Soll;Bewegung Haben;Saldo bis Datum Soll;Saldo bis Datum Haben", "1,00;0,00;9,00;", "2,00;3,00;11,00;", "0,00;0,00;;20,00"), want)
        self.assertEqual(got("Oktober 2026", "Saldo Fremdwährung;Saldo EUR", "19,00;9,00", "21,00;11,00", "-40,00;-20,00"), want)
        self.assertEqual(got("Oktober 2026", "Saldo Fremdwährung;Kurs", "19,00;1,10", "21,00;1,10", "-40,00;1,10"), ({}, True))
        # (last year's balance exactly twice this year's: this year's + debit - credit = last year's, by chance)
        two = "Soll 2025;Haben 2025;Saldo 2025;Soll 2026;Haben 2026;Saldo 2026"
        self.assertEqual(got("Geschäftsjahr 2026", two, "20,00;2,00;18,00;9,00;0,00;9,00", "22,00;0,00;22,00;11,00;0,00;11,00", "0,00;40,00;-40,00;0,00;20,00;-20,00")[0].get("0420", 9), 9)

    def test_the_period_is_that_of_the_columns_that_count(self):
        r, wrong, whole, _, _ = self.small("", "Saldo 30.09.2026;Soll;Haben;Saldo", "o s h b")
        self.assertEqual((wrong, whole, r["to"]), ({}, True, ""))          # (after September: which month, nobody says)
        r, wrong, whole, _, _ = self.small("Oktober 2026", "Saldo 30.09.2026;Saldo 31.10.2026", "o b")
        self.assertEqual((wrong, whole, r["to"]), ({}, True, "2026-10"))
        r, wrong, whole, book, _ = self.small("Oktober 2026", "Saldo 30.11.2026", "b")
        self.assertTrue(r["which_columns"])              # (the title says one month, the column another)
        r = A.read(book, "SuSa.csv", fixes={"columns": chosen(r, "0")})
        self.assertEqual((len(r["lines"]), r["to"]), (6, ""))
        r, wrong, whole, book, _ = self.small("", "Saldo 30.09.2026;Soll;Haben", "o s h", seen="2026-11")
        self.assertEqual((r["lines"], [c["id"].split("~")[0] for c in r["which_columns"]]), ([], ["0", "0+1-2", "1-2"]))

    def test_an_answer_holds_for_its_headings(self):
        """The choice of a column is of its heading: on another sheet, or a page with a column less, never another one in its place."""
        rows = lambda heads, f: [[("t", h) for h in ["Konto", "Bezeichnung"] + heads]] + [[("a", str(x[0])), ("t", x[1])] + [("c", round(v * 100)) for v in f(x)] for x in SMALL[1:]]
        one, two = rows(["Saldo A", "Saldo B"], lambda x: (x[5] / 2, x[5])), rows(["Saldo B", "Saldo A"], lambda x: (x[5] * 3, x[5]))
        book = X.read_xlsx(W.as_workbook([("Firma A", one, None), ("Firma B", two, None)]))
        first = A.read(book, "x.xlsx", fixes={"sheet": 0})
        b = chosen(first, "1")
        bank = lambda r: next((e["b"] for e in r["lines"] if e["no"] == "1200"), None)
        self.assertEqual(bank(A.read(book, "x.xlsx", fixes={"sheet": 0, "columns": b})), 130000)
        self.assertEqual(bank(A.read(book, "x.xlsx", fixes={"sheet": 1, "columns": b})), 390000)          # (the one headed Saldo B, wherever it stands)
        other = X.read_xlsx(W.as_workbook([("Firma A", one, None), ("Firma B", rows(["Saldo C", "Saldo D"], lambda x: (x[5] * 3, x[5])), None)]))
        r = A.read(other, "x.xlsx", fixes={"sheet": 1, "columns": b})
        self.assertEqual((r["lines"], [c["label"] for c in r["which_columns"]]), ([], ["Saldo C", "Saldo D"]))

    def test_a_side_missing(self):
        """Every figure carries its side but one: that one is to be looked at -- where only credits are marked, the others are debit."""
        body = lambda *v: csv("Saldenliste Oktober 2026\nKonto;Bezeichnung;Saldo\n" + "".join("%s;%s;%s\n" % x for x in zip(("1200", "1400", "1600", "4120", "8400"), ("Bank", "Forderungen", "Verbindlichkeiten", "Gehälter", "Erlöse"), v)))
        r = A.read(body("1.300,00 S", "200,00 S", "250,00", "250,00 S", "1.500,00 H"), "x.csv")
        self.assertEqual(([(u["no"], u["why"]) for u in r["unsure"]], len(r["lines"])), ([("1600", "figure")], 4))
        r = A.read(body("1.300,00", "200,00", "250,00 H", "250,00", "1.500,00 H"), "x.csv")
        self.assertEqual((r["unsure"], r["checks"]["diff"], len(r["lines"])), ([], 0, 5))

    def test_credits_written_negative_on_a_page_with_one_of_them(self):
        """A list over two pages that writes its credit balances with a minus: the short last page -- or first one -- reads as the rest does,
        and a credit without a minus on any page leaves the ones with it open."""
        acc = [("0420", "Büroeinrichtung", 100000), ("0800", "Gezeichnetes Kapital", -600000), ("1200", "Bank", 500000), ("1600", "Verbindlichkeiten aus Lieferungen und Leistungen", -300000),
               ("1740", "Verbindlichkeiten aus Lohn und Gehalt", -20000), ("4120", "Gehälter", 730000), ("8400", "Erlöse 19 % USt", -400000), ("8500", "Provisionserlöse", -10000)]
        head = [[("t", "Beispiel Handels GmbH")], [("t", "Summen- und Saldenliste Oktober 2026")], [("t", h) for h in ("Konto", "Bezeichnung", "Saldo Soll", "Saldo Haben")]]
        def pages(some, per):                            # (each page a table of its own, as where their columns do not stand alike)
            rows = [[("a", no), ("t", name), ("c", b) if b > 0 else None, ("c", b) if b < 0 else None] for no, name, b in some]
            books = [P.book(W.as_pages(head + rows[i:i + per]).layout()) for i in range(0, len(rows), per)]
            return dict(books[0], sheets=[dict(b["sheets"][0], name="page %d" % (n + 1), row_pages=[(0, n + 1)]) for n, b in enumerate(books)], pages=len(books), pages_read=len(books))
        want = {no: b for no, _, b in acc}
        for some, per in ((acc, 5), (acc, 8), ([acc[i] for i in (0, 2, 7, 1, 5, 3, 4, 6)], 4), ([acc[i] for i in (0, 7, 2, 1, 3, 4, 5, 6)], 6)):
            r = A.read(pages(some, per), "SuSa.pdf")
            self.assertEqual((counted(r, 4), r["unsure"], r["checks"]["diff"]), (want, [], 0), (some[0], per))
        turned = [(no, name, b) for no, name, b in acc if b > 0] + [(no, name, b) for no, name, b in acc if b < 0]
        rows = head + [[("a", no), ("t", name), ("c", b) if b > 0 else None, ("c", -b if no == "8500" else b) if b < 0 else None] for no, name, b in turned]
        r = A.read(P.book(W.as_pages(rows).layout()), "SuSa.pdf")
        self.assertEqual((counted(r, 4), [(u["no"], u["why"]) for u in r["unsure"]]),
                         ({k: v for k, v in want.items() if v > 0 or k == "8500"}, [(k, "figure") for k in ("0800", "1600", "1740", "8400")]))

    def test_booked_since_a_balance_under_one_heading(self):
        """A PDF on which one side of what was booked stays empty: "Soll Haben" over one column. Beside a balance of the month before, in a
        list that names no month, that is not the balance now -- asked, not counted."""
        body = "0420;Büroeinrichtung;9,00;;\n0800;Gezeichnetes Kapital;;25,00;\n4120;Gehälter;21,43;;3,57\n4210;Miete;5,00;;\n1600;Verbindlichkeiten;;10,43;\n"
        r = A.read(csv("Summen- und Saldenliste\nKonto;Bezeichnung;Saldo 30.09.2026 Soll;Saldo 30.09.2026 Haben;Soll Haben\n" + body), "Liste.csv")
        self.assertEqual((r["lines"], bool(r.get("which_columns"))), ([], True))
        r = A.read(csv("Summen- und Saldenliste September 2026\nKonto;Bezeichnung;Saldo 30.09.2026 Soll;Saldo 30.09.2026 Haben;Soll Haben\n" + body), "Liste.csv")
        self.assertEqual((counted(r, 4)["4120"], r["to"], r["unsure"]), (2143, "2026-09", []))

    def test_a_short_list_with_several_figures_misread(self):
        """Fewer lines hold than prove a list: each still has to add up by itself -- none that does not is counted by its heading alone."""
        rows = [["Summen- und Saldenliste Januar - Oktober 2026"], HEAD, [420, "Büroeinrichtung", 900.0, 100.0, 50.0, 950.0], [430, "Ladeneinrichtung", 640.0, 0.0, 7.0, 633.0],
                [800, "Gezeichnetes Kapital", -1000.0, 0.0, 0.0, -1000.0], [860, "Gewinnvortrag", -1240.0, 0.0, 0.0, -1240.0], [1000, "Kasse", 50.0, 30.0, 10.0, 70.0], [1200, "Bank", 1000.0, 500.0, 200.0, 1300.0],
                [1400, "Forderungen aus Lieferungen und Leistungen", 300.0, 60.0, 100.0, 260.0], [1600, "Verbindlichkeiten aus Lieferungen und Leistungen", -650.0, 50.0, 90.0, -690.0],
                [4120, "Gehälter", 0.0, 250.0, 0.0, 250.0], [4210, "Miete", 0.0, 100.0, 0.0, 100.0], [8400, "Erlöse 19 % USt", 0.0, 0.0, 633.0, -633.0]]
        r = listed(rows)
        self.assertEqual((r["unsure"], r["checks"]["diff"], r["checks"]["proven"]), ([], 0, 11))
        wrong = [list(x) for x in rows]
        wrong[3][5] = -633.0; wrong[6][5], wrong[7][5] = 1300.0, 70.0; wrong[8][5] = 26.0          # (a sign lost, two swapped, a digit gone)
        r = listed(wrong)
        self.assertEqual([(u["no"], u["why"]) for u in r["unsure"]], [("430", "sum"), ("1000", "sum"), ("1200", "sum"), ("1400", "sum")])
        self.assertEqual(sorted(e["no"] for e in r["lines"]), ["1600", "4120", "420", "4210", "800", "8400", "860"])

    def test_two_companies_in_one_workbook(self):
        """Sheets that are each a whole list, or share an account and little else, are two lists: never added up. Customers go with the general accounts."""
        sheet = lambda *acc: [[("t", "Konto"), ("t", "Bezeichnung"), ("t", "Saldo")]] + [[("a", no), ("t", name), ("c", v)] for no, name, v in acc]
        one = sheet(("1200", "Bank", 50000), ("0800", "Gezeichnetes Kapital", -20000), ("8400", "Erlöse", -40000), ("4120", "Gehälter", 10000))
        for other in (sheet(("1200", "Bank", 700), ("8300", "Erlöse 7 %", -900), ("4210", "Miete", 300), ("4980", "Bedarf", 50)), sheet(("1210", "Bank 2", 700), ("8300", "Erlöse 7 %", -900), ("4210", "Miete", 200))):
            r = A.read(X.read_xlsx(W.as_workbook([("Firma A", one, None), ("Firma B", other, None)])), "SuSa 10-2026.xlsx")
            self.assertEqual((r["lines"], r.get("which_sheet")), ([], True))
            r = A.read(X.read_xlsx(W.as_workbook([("Firma A", one, None), ("Firma B", other, None)])), "SuSa 10-2026.xlsx", fixes={"sheet": 0})
            self.assertEqual({e["no"]: e["b"] for e in r["lines"]}, {"1200": 50000, "800": -20000, "8400": -40000, "4120": 10000})
        r = A.read(X.read_xlsx(W.as_workbook([("Sachkonten", one, None), ("Debitoren", sheet(("10000", "Kunde A", 500), ("10001", "Kunde B", 700), ("10002", "Kunde C", -100)), None)])), "SuSa 10-2026.xlsx")
        self.assertEqual((len(r["lines"]), len(r["personal"]), r.get("which_sheet")), (4, 3, None))

    def test_a_line_never_vanishes(self):
        """A number written in another way, a name with "haben" or "konten" in it, a line before the first account: listed -- and only a
        sum is none: by its words, or because it says to the cent what the accounts before it say."""
        head = "Muster GmbH\nSummen- und Saldenliste Oktober 2026\nKonto;Bezeichnung;Saldo\n"
        base = "0420;Büroeinrichtung;1.000,00\n0800;Gezeichnetes Kapital;-6.000,00\n1200;Bank;5.000,00\n4120;Gehälter;5.000,00\n8400;Erlöse 19 % USt;-5.000,00\n"
        r = A.read(csv(head + "0027-00;EDV-Software;1.234,00\n" + base + "3980-01;Bestand Waren;700,00\n1810/1;Guthaben Sparkasse;900,00\n;Verrechnungskonten;-300,00\n398O;Bestand Handelswaren;44,00\n12OO;Bank 2;55,00\n"), "x.csv")
        self.assertEqual([(u["why"], u["row"]) for u in r["unsure"]], [("account", n) for n in (4, 10, 11, 12, 13, 14)]); self.assertEqual((len(r["lines"]), r["checks"]["diff"]), (5, 0))
        r = A.read(csv(head + base + ";Summe Klasse 8;-5.000,00\n;Alles zusammen;0,00\n;Gesamtsumme;0,00\n"), "x.csv")
        self.assertEqual((r["unsure"], len(r["lines"])), ([], 5))
        r = A.read(csv(head + "4100;Löhne;400,00\n4120;Gehälter;600,00\n;Personalkonten;1.000,00\n8400;Erlöse;-1.000,00\n"), "x.csv")          # (no word of a sum, but it is one)
        self.assertEqual((r["unsure"], len(r["lines"])), ([], 3))

    def test_sums_with_a_number_are_no_accounts(self):
        head = "Muster GmbH\nSummen- und Saldenliste Oktober 2026\nKonto;Bezeichnung;Saldo\n"
        base = [("0420", "Büroeinrichtung", 1000), ("0800", "Gezeichnetes Kapital", -6000), ("1200", "Bank", 5000), ("4120", "Gehälter", 3000), ("4210", "Miete", 2000), ("8300", "Erlöse 7 % USt", -1000), ("8400", "Erlöse 19 % USt", -4000)]
        want = {n.lstrip("0"): v * 100 for n, _, v in base}
        for groups, strip in (([("0", "Anlagen", -5000), ("1", "Finanzkonten", 5000), ("4", "Aufwendungen", 5000), ("8", "Erlöskonten", -5000)], False),
                              ([("0", "Anlagen", -5000), ("1", "Finanzkonten", 5000), ("4", "Aufwendungen", 5000), ("8", "Erlöskonten", -5000)], True),
                              ([("042", "Büroeinrichtung", 1000), ("080", "Kapital", -6000), ("120", "Bank", 5000), ("412", "Gehälter", 3000), ("421", "Miete", 2000), ("830", "Erlöse", -1000), ("840", "Erlöse", -4000)], False)):
            rows = [(n.lstrip("0") or "0" if strip else n, name, v) for n, name, v in base + groups]
            r = A.read(csv(head + "".join("%s;%s;%d,00\n" % x for x in rows)), "x.csv")
            self.assertEqual(({e["no"].lstrip("0"): e["b"] for e in r["lines"]}, r["unsure"]), (want, []), groups)
        r = A.read(csv(head + "".join("%s;%s;%d,00\n" % x for x in base) + "830;Erlöse;-1.000,00\n840;Erlöse;-4.100,00\n"), "x.csv")          # one of them does not fit: to be looked at
        self.assertEqual([(u["no"], u["why"]) for u in r["unsure"]], [("840", "group")])
        r = A.read(csv(head + "042000;Büroeinrichtung;1.000,00\n0420;Büroeinrichtung;1.000,00\n080000;Gezeichnetes Kapital;-6.000,00\n0800;Kapital;-6.000,00\n120000;Bank;4.000,00\n120010;Bank 2;1.000,00\n1200;Bank;5.000,00\n"
                       "410000;Löhne;2.000,00\n412000;Gehälter;3.000,00\n840000;Erlöse 19 % USt;-5.000,00\n8400;Erlöse;-5.000,00\n"), "x.csv")          # (four digits beside six: sums as well)
        self.assertEqual(({e["no"]: e["b"] // 100 for e in r["lines"]}, r["unsure"], r["checks"]["diff"], r["digits"]),
                         ({"042000": 1000, "080000": -6000, "120000": 4000, "120010": 1000, "410000": 2000, "412000": 3000, "840000": -5000}, [], 0, 6))
        r = A.read(csv(head + "420;Büroeinrichtung;1.000,00\n800;Gezeichnetes Kapital;-6.000,00\n840;Kapitalrücklage;-500,00\n1200;Bank;10.500,00\n8400;Erlöse 19 % USt;-5.000,00\n"), "x.csv")
        self.assertEqual((len(r["lines"]), r["unsure"], r["checks"]["diff"]), (5, [], 0))          # (0840, its nought lost: an account)
        # 0640 and 6400 of one amount, the noughts lost: both accounts, for the list comes to nought with both (a night of 3.18.477:
        # 640 was taken for the sum of 6400 and dropped, 520 asked about) -- with sums that do come to nought by themselves they stay sums
        lost = "640;Ladeneinrichtung;1.000,00\n520;Pkw;700,00\n1200;Bank;300,00\n2900;Kapital;-3.000,00\n5200;Wareneingang;500,00\n6400;Versicherungen;1.000,00\n4400;Erlöse;-500,00\n"
        for more in ("", "10001;Kunde Muster;250,00\n"):          # (a customer's account beside them, part of another one)
            r = A.read(csv(head + lost + more), "x.csv")
            self.assertEqual((sorted(e["no"] for e in r["lines"] if len(e["no"]) < 5), r["unsure"]), (["1200", "2900", "4400", "520", "5200", "640", "6400"], []), more)
        r = A.read(csv(head + "".join("%s;%s;%d,00\n" % x for x in [(n, name, v) for n, name, v in base if n[0] != "0"] + [("1000", "Kasse", -5000), ("120", "Bank", 5000), ("100", "Kasse", -5000), ("412", "Gehälter", 3000), ("421", "Miete", 2000), ("840", "Erlöse", -4000), ("830", "Erlöse", -1000)])), "x.csv")
        self.assertEqual(({e["no"] for e in r["lines"]}, r["unsure"]), ({"1000", "1200", "4120", "4210", "8300", "8400"}, []))

    def test_other_money(self):
        """Thousands are rounded, dollars are no euros: nothing counts, and the file says why."""
        body = "Konto;Bezeichnung;Saldo\n1200;Bank;5.000,00\n1400;Forderungen;3.000,00\n8400;Erlöse;-8.000,00\n"
        for line, want in (("Beträge in TEUR", "TEUR"), ("Werte in Tsd. €", "TEUR"), ("Währung: USD", "USD"), ("Angaben in CHF", "CHF"), ("Währung: EUR", None), ("Beträge in €", None)):
            r = A.read(csv("Saldenliste Oktober 2026\n%s\n" % line + body), "x.csv")
            self.assertEqual((r.get("money"), bool(r.get("empty")), len(r["lines"])), (want, bool(want), 0 if want else 3), line)
        r = A.read(csv("Saldenliste Oktober 2026\nKonto;Bezeichnung;Währg;Saldo\n1200;Bank;USD;5,00\n1400;Forderungen;USD;3,00\n8400;Erlöse;USD;-8,00\n"), "x.csv")
        self.assertEqual((r["money"], r["lines"]), ("USD", []))
        for line in ("in 1.000 €", "in 1000 EUR", "in k€", "Angaben in KEUR", "T-EUR", "EUR '000", "in Tausend", "(1.000 EUR)", "T€", "Mio. €"):
            self.assertEqual(A.read(csv("Saldenliste Oktober 2026\n%s\n" % line + body), "x.csv").get("money"), "TEUR", line)
        for head, want in (("Saldo CHF", "CHF"), ("Saldo (USD)", "USD"), ("Saldo in GBP", "GBP"), ("Saldo EUR", None), ("Saldo €", None)):
            self.assertEqual(A.read(csv("Saldenliste Oktober 2026\n" + body.replace("Saldo", head)), "x.csv").get("money"), want, head)
        for line in ("Muster Try & Ron GmbH", "Stammkapital 25.000 EUR", "Beträge in EUR", "Projekt 2000 EUR-Paletten", "Konto 1000 Kasse"):
            self.assertIsNone(A.read(csv("Saldenliste Oktober 2026\n%s\n" % line + body), "x.csv").get("money"), line)
        self.assertEqual(A.read(csv("BWA Oktober 2026 (Werte in TEUR)\nBezeichnung;Okt/2026\nUmsatzerlöse;1.000\nRohertrag;600\nBetriebsergebnis;500\n"), "x.csv")["money"], "TEUR")

    def test_customers_alone(self):
        for name, title in (("x.csv", "Saldenliste Oktober 2026"), ("Debitoren.csv", "")):
            r = A.read(csv(title + "\nKonto;Bezeichnung;Saldo;S/H\n10000;Kunde A;100,00;S\n10001;Kunde B;200,00;S\n10002;Kunde C;50,00;H\n"), name, "susa")
            self.assertEqual((r.get("people_only"), r["lines"], len(r["personal"])), (True, [], 3))

    def test_the_user_enters_or_leaves_out(self):
        rows = [list(r) for r in SMALL]
        rows[2][3] = 0.01
        rows.append([None, "Konto ohne Nummer", 0.0, 7.0, 0.0, 7.0])
        r = listed(rows)
        self.assertEqual([(u["src"], u["why"]) for u in r["unsure"]], [("0:2", "sum"), ("0:7", "account")])
        r = listed(rows, fixes={"0:2": {"v": 20000}, "0:7": {"v": 700, "no": "4980"}})
        self.assertEqual([(u["src"], u["fixed"], u["v"]) for u in r["unsure"]], [("0:2", "value", 20000), ("0:7", "value", 700)])
        self.assertEqual({e["no"]: e["b"] for e in r["lines"] if e.get("hand")}, {"1400": 20000, "4980": 700}); self.assertEqual(r["checks"]["fixed"], 2)
        r = listed(rows, fixes={"0:2": {"out": True}, "0:7": {"out": True}, "0:3": "x", "side": "y"})
        self.assertEqual(([u["fixed"] for u in r["unsure"]], r["checks"]["left_out"], len(r["lines"])), (["out", "out"], 2, 5))

    def test_a_sheet_per_month(self):
        """The same accounts in several sheets are several periods: the latest counts, the others are named -- never added up."""
        sheet = lambda f, mon: [[("t", "Summen- und Saldenliste %s 2026" % mon)]] + [[("a", str(c)) if isinstance(c, int) else ("t", c) if isinstance(c, str) else ("c", round(c * f * 100)) for c in r] for r in SMALL]
        r = A.read(X.read_xlsx(W.as_workbook([("Sep", sheet(1, "September"), None), ("Okt", sheet(2, "Oktober"), None), ("alt", sheet(5, "Dezember"), "hidden")])), "x.xlsx")
        self.assertEqual((r["to"], [x["name"] for x in r["sheets"]], r["sheet"], next(e["b"] for e in r["lines"] if e["no"] == "1200"), r["unsure"]), ("2026-10", ["Sep", "Okt"], 1, 260000, []))

    def test_sheets_that_only_their_names_tell_apart(self):
        text = lambda f: [[("t", "Konto"), ("t", "Bezeichnung"), ("t", "Saldo")]] + [[("a", str(r[0])), ("t", r[1]), ("c", round(r[5] * f * 100))] for r in SMALL[1:]]
        book = lambda *names: X.read_xlsx(W.as_workbook([(n, text(i + 1), None) for i, n in enumerate(names)]))
        bank = lambda r: next((e["b"] for e in r["lines"] if e["no"] == "1200"), None)
        for names, file, want, to in ((("Jan", "Feb", "Okt"), "SuSa 10-2026.xlsx", 3, "2026-10"), (("Jan", "Feb", "Okt"), "SuSa 02-2026.xlsx", 2, "2026-02"), (("2025", "2026"), "SuSa 2026.xlsx", 2, "2026-12"),
                                      (("Aktuell", "Vorjahr"), "SuSa 10-2026.xlsx", 1, "2026-10"), (("Januar", "Februar", "Oktober"), "SuSa 2026.xlsx", 3, "2026-10")):
            r = A.read(book(*names), file)
            self.assertEqual((bank(r), r["to"], len(r["sheets"]), r.get("which_sheet")), (130000 * want, to, len(names), None), names)
        r = A.read(book("Firma A", "Firma B"), "SuSa 10-2026.xlsx")
        self.assertEqual((bank(r), r["which_sheet"], [x["name"] for x in r["sheets"]]), (None, True, ["Firma A", "Firma B"]))
        r = A.read(book("Firma A", "Firma B"), "SuSa 10-2026.xlsx", fixes={"sheet": 1})
        self.assertEqual((bank(r), r.get("which_sheet"), r["to"]), (260000, None, "2026-10"))

    def test_a_business_year_is_no_end(self):
        """Only the business year in the title: the period in it, or the file's name, says how far; else its end -- when it is over."""
        body = "Konto;Bezeichnung;Saldo\n1200;Bank;5,00\n1400;Forderungen;3,00\n8400;Erlöse;-8,00\n"
        for title, name, seen, want in (("Wirtschaftsjahr 01.01.2026 - 31.12.2026\nPeriode 1 bis 10", "x.csv", "2026-11", ("2026-01", "2026-10")), ("Geschäftsjahr 2026, Periode 10", "x.csv", "", ("2026-01", "2026-10")),
                                        ("Geschäftsjahr 01.07.2025 - 30.06.2026\nPeriode: 3", "x.csv", "", ("2025-07", "2025-09")), ("Geschäftsjahr 2025, Periode 13", "x.csv", "", ("2025-01", "2025-12")),
                                        ("Geschäftsjahr 2026", "SuSa 10-2026.csv", "2026-11", ("2026-01", "2026-10")), ("Geschäftsjahr 2026", "x.csv", "2026-11", ("", "")), ("Geschäftsjahr 2025", "x.csv", "2026-11", ("2025-01", "2025-12")),
                                        ("Wirtschaftsjahr 01.01.2026 - 31.12.2026", "x.csv", "2027-02", ("2026-01", "2026-12"))):
            r = A.read(csv("Summen- und Saldenliste\n%s\n" % title + body), name, seen=seen)
            self.assertEqual((r["from"], r["to"]), want, (title, name, seen))
        self.assertEqual(A.read(csv("Summen- und Saldenliste\n" + body), "SuSa 2026.csv", seen="2026-11")["to"], "")

    def test_longer_numbers(self):
        """Five digits: 84000 is 8400 -- and beside 8400, 10000 is a customer; numbers printed in two parts."""
        five = [SMALL[0]] + [[r[0] * 10] + r[1:] for r in SMALL[1:]]
        r = listed(five)
        self.assertEqual((r["digits"], r["chart"], sorted(skr.four(e["no"], 5) for e in r["lines"])), (5, "SKR03", ["0800", "1200", "1400", "1600", "4120", "8400"]))
        r = listed(SMALL + [[10000, "Kunde Lindenplatz", 300.0, 0.0, 100.0, 200.0], [70000, "Lieferant Seetor", -300.0, 50.0, 0.0, -250.0]])
        self.assertEqual((r["digits"], [e["no"] for e in r["personal"]], r["checks"]["diff"], r["checks"]["with_personal"]), (4, ["10000", "70000"], 0, -5000))
        self.assertEqual(A._account(("t", "8400 00", "")), ("840000", "")); self.assertEqual(A._account(("t", "8400 Erlöse", "")), ("8400", "Erlöse"))
        for no in ("84", "8.400", "8400,5", "Summe", "84O0", ""):
            self.assertEqual(A._account(("t", no, "")), ("", ""), no)

    def test_sums_that_do_not_fit_are_named(self):
        rows = SMALL[:4] + [[None, "Summe Klasse 1", 1000.0, 550.0, 300.0, 1250.0]] + SMALL[4:] + [[None, "Summe Sachkonten", 0.0, 800.0, 800.0, 0.0]]
        r = listed(rows)
        self.assertEqual((r["checks"]["sums"], r["checks"]["sums_equal"], r["checks"]["sums_wrong"], r["unsure"]), (6, 6, [], []))
        rows[4][5] = 1260.0
        r = listed(rows)
        self.assertEqual([(w["label"], w["by"], w["row"]) for w in r["checks"]["sums_wrong"]], [("Summe Klasse 1", 1000, 5)])

    def test_both_charts(self):
        self.assertEqual(skr.recognise([("8400", "Erlöse 19 % USt"), ("1200", "Bank"), ("4120", "Gehälter"), ("1400", "Forderungen aus Lieferungen")])[:2], ("SKR03", 4))
        self.assertEqual(skr.recognise([("4400", "Erlöse 19 % USt"), ("1800", "Bank"), ("6020", "Gehälter"), ("1200", "Forderungen aus Lieferungen")])[:2], ("SKR04", 4))
        self.assertEqual(skr.recognise([("100", "Konto a"), ("200", "Konto b")])[0], "")
        self.assertEqual(skr.recognise([]), ("", 4, False))


class Statements(unittest.TestCase):
    def test_a_sum_that_does_not_fit(self):
        rows, _ = W.income_statement(W.Company(3), 10, percent=False)
        for r in rows:
            if r and r[0] and r[0][1] == "Raumkosten":
                r[1] = ("c", r[1][1] + 100)
        r = A.read(csv(W.as_csv(rows, ";", "utf-8").decode()), "BWA.csv")
        self.assertEqual([(c["ok"], c["wrong"]) for c in r["cols"]], [(False, [{"key": "costs", "by": -100}]), (True, [])])

    def test_a_figure_that_is_none(self):
        rows, _ = W.income_statement(W.Company(3), 10, percent=False)
        i = next(i for i, r in enumerate(rows) if r and r[0] and r[0][1] == "Raumkosten")
        rows[i][1] = ("t", "?")
        r = A.read(csv(W.as_csv(rows, ";", "utf-8").decode()), "BWA.csv")
        self.assertEqual(([(u["src"], u["why"], u["name"]) for u in r["unsure"]], r["cols"][0]["ok"], r["cols"][1]["ok"]), ([("0:%d:1" % i, "figure", "Raumkosten")], False, True))
        good = W.Company(3).bwa(10, 10)["rooms"]
        r = A.read(csv(W.as_csv(rows, ";", "utf-8").decode()), "BWA.csv", fixes={"0:%d:1" % i: {"v": good}})
        self.assertTrue(r["cols"][0]["ok"]); self.assertEqual(r["unsure"][0]["fixed"], "value")

    def test_a_line_twice_with_another_figure(self):
        text = "Betriebswirtschaftliche Auswertung\nBezeichnung;Okt/2026\nUmsatzerlöse;1.000,00\nGesamtleistung;1.000,00\nMat./Wareneinkauf;400,00\nRohertrag;600,00\nGesamtkosten;100,00\nBetriebsergebnis;500,00\nUmsatzerlöse;1.100,00\n"
        r = A.read(csv(text), "BWA.csv")
        self.assertEqual(([(u["src"], u["why"], u["v"]) for u in r["unsure"]], r["cols"][0]["ok"]), ([("0:8:1", "differs", 110000)], False))
        for fix, ok, v in (({"v": 100000}, True, 100000), ({"out": True}, True, 100000), ({"v": 110000}, False, 110000)):
            r = A.read(csv(text), "BWA.csv", fixes={"0:8:1": fix})
            self.assertEqual((r["cols"][0]["ok"], next(x["v"][0] for x in r["rows"] if x["key"] == "revenue"), [bool(u.get("fixed")) for u in r["unsure"]]), (ok, v, [True]), fix)

    BWA = [("Umsatzerlöse", 1000), ("Gesamtleistung", 1000), ("Mat./Wareneinkauf", 400), ("Rohertrag", 600), ("Gesamtkosten", 100), ("Betriebsergebnis", 500)]

    def under(self, title, heads, *times):
        text = "Betriebswirtschaftliche Auswertung %s\nBezeichnung;%s\n" % (title, heads) + "".join("%s;%s\n" % (n, ";".join("%d,00" % (v * x) for x in times)) for n, v in self.BWA)
        r = A.read(csv(text), "BWA.csv")
        return {(c["from"], c["to"]): r["rows"][0]["v"][i] // 100000 for i, c in enumerate(r["cols"])}, r.get("left"), r["unsure"]

    def test_headings_without_a_period_of_their_own(self):
        """Kumuliert, Monat, Jan-Okt, 01-10/2026: the year so far is never taken for the month; what nobody can tell is named, not left out in silence."""
        month, year = ("2026-10", "2026-10"), ("2026-01", "2026-10")
        for title, heads, times, want in (("Oktober 2026", "01-10/2026", (9,), {year: 9}), ("Oktober 2026", "01.-10.2026", (9,), {year: 9}), ("Oktober 2026", "Kumuliert", (9,), {year: 9}), ("Oktober 2026", "Jan-Okt", (9,), {year: 9}),
                                          ("Oktober 2026", "Lfd. Jahr", (9,), {year: 9}), ("Oktober 2026", "Monat", (1,), {month: 1}), ("", "Okt 2026;Kumuliert", (1, 9), {month: 1, year: 9}), ("Oktober 2026", "10/2026;01-10/2026", (1, 9), {month: 1, year: 9}),
                                          ("Oktober 2026", "Okt/2026;Kumuliert Okt/2026", (1, 9), {month: 1, year: 9}), ("Oktober 2026", "Monat;Vorjahr;Kumuliert;Vorjahr", (1, 2, 9, 8), {month: 1, ("2025-10", "2025-10"): 2, year: 9, ("2025-01", "2025-10"): 8}),
                                          ("Oktober 2026", "Betrag", (1,), {month: 1}), ("Januar - Oktober 2026", "Monat;Kumuliert", (1, 9), {month: 1, year: 9}), ("Oktober 2026", "Okt/2026;Plan Okt/2026;Abw. %", (1, 5, 7), {month: 1})):
            got, left, unsure = self.under(title, heads, *times)
            self.assertEqual((got, left, unsure), (want, None, []), (title, heads))
        self.assertEqual(self.under("Oktober 2026", "Okt/2026;Filiale Nord", 1, 5)[:2], ({month: 1}, ["Filiale Nord"]))
        self.assertEqual(self.under("", "Kumuliert", 9)[:2], ({}, ["Kumuliert"]))

    def test_headings_in_two_lines(self):
        """Ist, Plan, Vorjahr, a year or a month above several columns: what stands above a column's own heading holds for it as well -- the plan
        is never what was, last year's figures never this year's."""
        now, year, was, before = ("2026-10",) * 2, ("2026-01", "2026-10"), ("2025-10",) * 2, ("2025-01", "2025-10")
        four, all_ = "Monat;kumuliert;Monat;kumuliert", {now: 1, year: 10, was: 2, before: 20}
        for above, below, times, want in (("Ist Oktober 2026;Planwerte 2026;", ";Oktober;Jan-Okt", (1, 3, 30), {now: 1}), ("Ist;Plan;", "Monat;Monat;kumuliert", (1, 3, 30), {now: 1}),
                                          ("Ist;Vorjahr;", "Monat;Monat;kumuliert", (1, 2, 20), {now: 1, was: 2, before: 20}), ("Ist;;Vorjahr;", four, (1, 10, 2, 20), all_), ("Vorjahr;;Ist;", four, (2, 20, 1, 10), all_),
                                          ("Plan;;Ist;", four, (3, 30, 1, 10), {now: 1, year: 10}), ("Soll;;Ist;", four, (3, 30, 1, 10), {now: 1, year: 10}), ("2025;;2026;", four, (2, 20, 1, 10), all_),
                                          ("Oktober 2026;;", "Ist;Plan;Abw.", (1, 3, 2), {now: 1}), ("Okt 2026;;;", "Ist;Vorjahr;Abw.", (1, 2, -1), {now: 1, was: 2}),
                                          ("Monat;;Kumuliert;", "2026;2025;2026;2025", (1, 2, 10, 20), all_), ("Monat;;Kumuliert;", "Vorjahr;Ist;Vorjahr;Ist", (2, 1, 20, 10), all_)):
            got, left, unsure = self.under("Oktober 2026", above + "\n;" + below, *times)
            self.assertEqual((got, left, unsure), (want, None, []), (above, below))

    def test_the_years_a_heading_names(self):
        """A whole year beside the year before; a business year over two calendar years; Jahr 2025 beside October 2026: all of it, or up to October?"""
        cal = lambda y: ("%d-01" % y, "%d-12" % y)
        for title, heads, times, want, left in (("Geschäftsjahr 2026", "2026;2025", (1, 2), {cal(2026): 1, cal(2025): 2}, None), ("Oktober 2026", "2026;2025", (1, 2), {}, ["2026", "2025"]),
                                                ("Oktober 2026", "Berichtsjahr;Vorjahr", (1, 2), {("2026-01", "2026-10"): 1, ("2025-01", "2025-10"): 2}, None), ("Oktober 2026", "Jahr 2026;Jahr 2025", (1, 2), {("2026-01", "2026-10"): 1}, ["Jahr 2025"]),
                                                ("Wirtschaftsjahr 01.07.2025 - 30.06.2026", "2025/2026;2024/2025", (1, 2), {("2025-07", "2026-06"): 1, ("2024-07", "2025-06"): 2}, None),
                                                ("Wirtschaftsjahr 2025/2026 Oktober 2025", "Okt/2025;Kumuliert", (1, 4), {("2025-10", "2025-10"): 1}, ["Kumuliert"]),
                                                ("Wirtschaftsjahr 01.07.2025 - 30.06.2026 Oktober 2025", "Okt/2025;Kumuliert", (1, 4), {("2025-10", "2025-10"): 1, ("2025-07", "2025-10"): 4}, None)):
            self.assertEqual(self.under(title, heads, *times), (want, left, []), (title, heads))

    def test_a_statement_of_values_as_datev_prints_it(self):
        """EUR | Geschäftsjahr EUR | Vorjahr EUR: the accounts' values under EUR alone, the sums under the year -- where they add up; the Vorjahr of an
        interim balance sheet (its last day, or the same one?) is not guessed; what was bought or written off is no value."""
        text = "Kontennachweis zur Bilanz zum %s\nKonto;Bezeichnung;EUR;Geschäftsjahr EUR;Vorjahr EUR\n1000;Kasse;100,00;;\n1200;Bank;200,00;%s;80,00\n1400;Forderungen;5,00;5,00;4,00\n"
        r = A.read(csv(text % ("31.12.2025", "300,00")), "x.csv")
        self.assertEqual(({e["no"]: e["v"] for e in r["lines"]}, [c["to"] for c in r["cols"]], r["left"]), ({"1000": [10000], "1200": [20000], "1400": [500]}, ["2025-12"], ["Vorjahr EUR"]))
        r = A.read(csv(text % ("31.12.2025", "301,00")), "x.csv")
        self.assertEqual(([v for e in r["lines"] for v in e["v"] if v in (10000, 20000, 30100)], r["left"][:2]), ([], ["EUR", "Geschäftsjahr EUR"]))
        r = A.read(csv(text % ("31.10.2026", "300,00")), "x.csv")
        self.assertEqual((r["lines"][0]["v"], [c["to"] for c in r["cols"]], r["left"]), ([10000], ["2026-10"], ["Vorjahr EUR"]))
        r = A.read(csv("Wertenachweis zur Bilanz zum 31.12.2025\nKonto;Bezeichnung;AK 31.12.2025;AfA kum.;Buchwert 31.12.2025\n0420;Büro;1.000,00;400,00;600,00\n0320;Pkw;2.000,00;400,00;1.600,00\n0430;Laden;3.000,00;400,00;2.600,00\n"), "x.csv")
        self.assertEqual({e["no"]: e["v"] for e in r["lines"]}, {"0420": [60000], "0320": [160000], "0430": [260000]})

    def test_the_sums_of_the_lines_are_no_accounts(self):
        """A statement of values with the lines' sums in a column of their own, last year's said for each line only: neither is the account's."""
        text = "Wertenachweis zur Bilanz zum 31.10.2026\nKonto;Bezeichnung;31.10.2026;31.10.2026;31.12.2025\n;III. Kassenbestand;;;\n1000;Kasse;100,00;;\n1200;Bank;5.000,00;;\n1210;Bank 1;300,00;5.400,00;4.100,00\n;IV. Vorräte;;;\n3980;Ware;700,00;700,00;650,00\n"
        r = A.read(csv(text), "x.csv")
        self.assertEqual(({e["no"]: e["v"] for e in r["lines"]}, [c["to"] for c in r["cols"]], r["left"]), ({"1000": [10000], "1200": [500000], "1210": [30000], "3980": [70000]}, ["2026-10"], ["31.12.2025"]))
        two = text.replace("1000;Kasse;100,00;;", "1000;Kasse;100,00;1,00;").replace("1200;Bank;5.000,00;;", "1200;Bank;5.000,00;2,00;")
        r = A.read(csv(two), "x.csv")                    # (two full columns of one day that say different things: neither)
        self.assertEqual(([v for e in r["lines"] for v in e["v"] if v in (10000, 100)], r["left"][0]), ([], "31.10.2026"))

    def test_a_side_beside_the_value(self):
        text = "Wertenachweis zur Bilanz zum 31.10.2026\nKonto;Bezeichnung;31.10.2026;S/H\n1200;Bank;5.000,00;S\n1400;Forderungen;700,00;S\n1600;Verbindlichkeiten;3.000,00;H\n"
        r = A.read(csv(text), "x.csv")
        self.assertEqual({e["no"]: e["v"] for e in r["lines"]}, {"1200": [500000], "1400": [70000], "1600": [-300000]})

    def test_debit_and_credit_in_columns_of_their_own(self):
        """Soll | Haben, Aktiva | Passiva: one balance per account with its side -- for each day, in either order, the day above, beside or in the title."""
        top, body = "Wertenachweis zur Bilanz zum 31.10.2026\n", "1000;Kasse;100,00;\n1200;Bank;5.000,00;\n1600;Verbindlichkeiten;;3.000,00\n0800;Kapital;;2.100,00\n;Summe;5.100,00;5.100,00\n"
        want = {"1000": [10000], "1200": [500000], "1600": [-300000], "0800": [-210000]}
        for head in ("Konto;Bezeichnung;31.10.2026 Soll;31.10.2026 Haben", "Konto;Bezeichnung;Soll;Haben", "Konto;Bezeichnung;Aktiva EUR;Passiva EUR", ";;31.10.2026;\nKonto;Bezeichnung;S;H",
                     ";;;31.10.2026\nKonto;Bezeichnung;Soll;Haben", "Konto;Bezeichnung;Saldo Soll;Saldo Haben"):
            r = A.read(csv(top + head + "\n" + body), "x.csv")
            self.assertEqual(({e["no"]: e["v"] for e in r["lines"]}, [c["to"] for c in r["cols"]], r.get("left"), r["unsure"]), (want, ["2026-10"], None, []), head)
            self.assertEqual((r["checks"]["sums_equal"], r["checks"]["sums_wrong"]), (1, []), head)          # (the sums of both sides are the accounts')
        two = "Konto;Bezeichnung;%s\n1000;Kasse;%s\n1200;Bank;%s\n1600;Verbindlichkeiten;%s\n"
        want = {"1000": [10000, 9000], "1200": [500000, -8000], "1600": [-300000, -7000]}
        for text in (";;31.10.2026;;31.12.2025;\n" + two % ("Soll;Haben;Soll;Haben", "100,00;;90,00;", "5.000,00;;;80,00", ";3.000,00;;70,00"),
                     two % ("Soll 31.10.2026;Soll 31.12.2025;Haben 31.10.2026;Haben 31.12.2025", "100,00;90,00;;", "5.000,00;;;80,00", ";;3.000,00;70,00"),
                     two % ("Haben 31.10.2026;Soll 31.10.2026;Haben 31.12.2025;Soll 31.12.2025", ";100,00;;90,00", ";5.000,00;80,00;", "3.000,00;;70,00;")):
            r = A.read(csv(top + text), "x.csv")
            self.assertEqual(({e["no"]: e["v"] for e in r["lines"]}, [c["to"] for c in r["cols"]]), (want, ["2026-10", "2025-12"]), text)

    def test_headings_of_both_sides_run_into_one(self):
        """The page of a PDF on which one of Soll and Haben is empty throughout: both headings in one cell above the figures -- whose side they are,
        nothing says: named, not read as debits. With a side or a minus at the figures, as ever."""
        top, two = "Wertenachweis zur Bilanz zum 31.12.2026\n", "1000;Bank;5.000,10;%s\n1600;Darlehen;3.000,10;%s\n0800;Kapital;2.000,10;%s\n"
        values = lambda r: [v for e in r["lines"] for v in e["v"] if v is not None]
        for head, rest in (("Konto;Bezeichnung;Soll EUR 31.12.2026 Haben EUR 31.12.2026;Soll EUR 31.12.2025 Haben EUR 31.12.2025", ("60,00", "70,00", "10,00")),
                           ("Konto;Bezeichnung;Soll Haben;", ("",) * 3), ("Konto;Bezeichnung;H S;", ("",) * 3), ("Konto;Bezeichnung;H 31.12.2026 S 31.12.2026;", ("",) * 3),
                           (";;Konto Bezeichnung Soll 31.12.2026 Haben 31.12.2026;", ("60,00", "70,00", "10,00")),
                           ("Buchhaltung;Konto Bezeichnung 31.12.2026 Soll EUR 31.12.2026 Haben EUR;;", ("",) * 3)):          # (all of them above the names)
            r = A.read(csv(top + head + "\n" + two % rest), "x.csv")
            self.assertEqual((values(r), bool(r.get("left"))), ([], True), head)
        for head, first, second in (("Soll/Haben 31.12.2026", "5.000,00 S", "3.000,00 H"), ("Saldo S/H", "5.000,00", "-3.000,00"), ("Soll/Haben", "5.000,00", "-3.000,00")):
            r = A.read(csv(top + "Konto;Bezeichnung;%s\n1000;Bank;%s\n1600;Darlehen;%s\n0800;Kapital;%s\n" % (head, first, second, second)), "x.csv")
            self.assertEqual((values(r), r.get("left")), ([500000, -300000, -300000], None), head)

    def test_what_was_booked_is_no_balance(self):
        """Soll and Haben of one account at once, turnover, opening values, or the balance beside them: neither side is read as one, both are named."""
        top = "Wertenachweis zur Bilanz zum 31.10.2026\nKonto;Bezeichnung;%s\n"
        body = "1000;Kasse;%s\n1200;Bank;5.000,00;%s\n1600;Verbindlichkeiten;;3.000,00%s\n"
        for heads, rest, left in (("Soll;Haben", ("100,00;50,00", "", ""), ["Soll", "Haben"]), ("Umsatz Soll;Umsatz Haben", ("100,00;", "", ""), ["Umsatz Soll", "Umsatz Haben"]),
                                  ("EB-Wert Aktiva;EB-Wert Passiva", ("100,00;", "", ""), ["EB-Wert Aktiva", "EB-Wert Passiva"]), ("Soll 31.10.2026;Haben 31.12.2025", ("100,00;", "", ""), ["Soll 31.10.2026", "Haben 31.12.2025"])):
            r = A.read(csv(top % heads + body % rest), "x.csv")
            self.assertEqual(([v for e in r["lines"] for v in e["v"]], r["left"]), ([], left), heads)
        r = A.read(csv(top % "Soll;Haben;Saldo" + body % ("100,00;50,00;50,00", ";5.000,00", ";-3.000,00")), "x.csv")
        self.assertEqual(({e["no"]: e["v"] for e in r["lines"]}, r["left"]), ({"1000": [5000], "1200": [500000], "1600": [-300000]}, ["Soll", "Haben"]))
        r = A.read(csv(top % "Soll;Haben" + body % ("-5,00;", "", "") + "1700;Lohn;7,00 H;\n"), "x.csv")          # (a side the column does not have)
        self.assertEqual([(u["no"], u["why"]) for u in r["unsure"]], [("1000", "figure"), ("1700", "figure")])
        self.assertEqual({e["no"]: e["v"] for e in r["lines"]}, {"1000": [None], "1200": [500000], "1600": [-300000], "1700": [None]})

    def test_debit_and_credit_on_the_next_page(self):
        """The page after goes on in the columns of the one before: by where they stand, credits alone as credits -- else each line is listed."""
        head = [[("t", "Wertenachweis zur Bilanz zum 31.10.2026")], [("t", "Konto"), ("t", "Bezeichnung"), ("t", "Soll"), ("t", "Haben")], [("a", "1000"), ("t", "Kasse"), ("c", 100)], [("a", "1200"), ("t", "Bank"), ("c", 200)],
                [("a", "1210"), ("t", "Bank 1"), ("c", 300)]]
        more = lambda i: [[("a", no), ("t", "Konto %s" % no)] + [None] * i + [("c", v)] for no, v in (("1400", 400), ("1500", 500), ("1600", 600))]
        for i, want in ((0, 400), (1, -400)):
            r = A.read(X.read_xlsx(W.as_workbook([("S1", head, None), ("S2", more(i), None)])), "x.xlsx")
            self.assertEqual((next(e["v"] for e in r["lines"] if e["no"] == "1400"), len(r["lines"]), r["unsure"]), ([want], 6, []))
        r = A.read(X.read_xlsx(W.as_workbook([("S1", head, None), ("S2", more(4), None)])), "x.xlsx")
        self.assertEqual((len(r["lines"]), [(u["no"], u["why"]) for u in r["unsure"]]), (3, [("1400", "columns"), ("1500", "columns"), ("1600", "columns")]))
        for at, want in ((400.0, -400), (300.0, 400), (350.0, None)):          # pages of a PDF: numbered anew on each, known by where the figures end
            book = X.read_xlsx(W.as_workbook([("S1", head, None), ("S2", more(0), None)]))
            book["sheets"][0]["ends"], book["sheets"][1]["ends"] = [50.0, 200.0, 300.0, 400.0], [50.0, 200.0, at]
            r = A.read(book, "x.pdf")
            self.assertEqual(([e["v"] for e in r["lines"] if e["no"] == "1400"], len(r["unsure"])), ([[want]], 0) if want else ([], 3), at)

    def test_the_next_page_without_headings(self):
        """A page that goes on without headings and with a column less: read by where its columns stand -- or listed, never lost."""
        head = [[("t", "Wertenachweis zur Bilanz zum 31.10.2026")], [("t", "Konto"), ("t", "Bezeichnung"), ("t", "31.10.2026"), ("t", "31.12.2025")], [("a", "1000"), ("t", "Kasse"), ("c", 100), ("c", 900)], [("a", "1200"), ("t", "Bank"), ("c", 200), ("c", 800)],
                [("a", "1210"), ("t", "Bank 1"), ("c", 300), ("c", 700)]]
        more = lambda i: [[("a", no), ("t", "Konto %s" % no)] + [None] * i + [("c", v)] for no, v in (("1400", 400), ("1500", 500), ("1600", 600))]
        for i, want in ((0, [400, None]), (1, [None, 400])):
            r = A.read(X.read_xlsx(W.as_workbook([("S1", head, None), ("S2", more(i), None)])), "x.xlsx")
            self.assertEqual((next(e["v"] for e in r["lines"] if e["no"] == "1400"), len(r["lines"]), r["unsure"]), (want, 6, []))
        r = A.read(X.read_xlsx(W.as_workbook([("S1", head, None), ("S2", more(4), None)])), "x.xlsx")
        self.assertEqual((len(r["lines"]), [(u["no"], u["why"]) for u in r["unsure"]]), (3, [("1400", "columns"), ("1500", "columns"), ("1600", "columns")]))
        r = A.read(X.read_xlsx(W.as_workbook([("S1", head, None), ("S2", more(4), None)])), "x.xlsx", fixes={"1:0": {"out": True}})
        self.assertEqual([u.get("fixed") for u in r["unsure"]], ["out", None, None])

    def test_prepared_files_do_not_keep_the_service_busy(self):
        many = [(y, m) for y in range(1950, 2090) for m in range(1, 13)]
        head = lambda i: "Bez;;%s;%s\n" % tuple("%02d/%d" % (m, y) for y, m in (many[2 * i % 1600], many[(2 * i + 1) % 1600]))
        for text, name in (("Wertenachweis\n" + "".join(head(i) + "%d;Name;1,00;2,00\n" % (1000 + i) for i in range(2000)), "Wertenachweis.csv"),
                           ("BWA\n" + "".join(head(i) + "%s;;1,00;2,00\n" % ("Umsatzerlöse", "Rohertrag", "Gesamtleistung")[i % 3] for i in range(2000)), "BWA.csv")):
            self.assertRaises(X.Unreadable, A.read, csv(text), name)
        with mock.patch.object(A, "MAX_SECONDS", -1):
            self.assertRaises(X.Unreadable, listed, SMALL)
        text = lambda lines: csv("Summen- und Saldenliste Oktober 2026\nKonto;Bezeichnung;Saldo\n" + "".join(lines))
        for lines in (["%d;Kunde;1,00\n" % (10000 + i % 9000) for i in range(3000)] + ["%d;Summe von;0,07\n" % (i % 900 + 100) for i in range(3000)],
                      ["%d;Kunde;1,00\n" % (10000 + i) for i in range(3000)] + [";Verrechnung;0,07\n"] * 3000):
            began = time.monotonic()
            with mock.patch.object(A, "MAX_SECONDS", 1):          # (within the time, or refused -- never longer)
                try:
                    A.read(text(lines), "x.csv")
                except X.Unreadable:
                    pass
            self.assertLess(time.monotonic() - began, 6)

    def test_kinds(self):
        rows, _ = W.income_statement(W.Company(4), 5, percent=False)
        self.assertEqual(A.read(csv(W.as_csv(rows[4:], ";", "utf-8").decode()), "Auswertung.csv")["kind"], "bwa")           # by what it is built like
        self.assertEqual(A.read(csv("Datum;Betrag\n01.02.2026;1,00\n"), "Liste.csv")["kind"], "")
        self.assertEqual(A.read(csv("Datum;Betrag\n01.02.2026;1,00\n"), "Liste.csv", kind="susa").get("empty"), True)
        for kind in A.KINDS:                             # said wrongly: nothing found, no error
            for name in ("susa_2026_10", "bwa_2026_10", "wertenachweis_2025"):
                A.read(laid_out(name), "x.pdf", kind=kind)


class Kept(unittest.TestCase):
    def test_the_table_comes_back_as_it_was(self):
        b = laid_out("susa_2026_10")
        self.assertEqual(A.read(A.unpack(json.loads(json.dumps(A.pack(b)))), "x.pdf"), A.read(b, "x.pdf"))

    def test_nothing_else_is_taken_for_one(self):
        good = A.pack(csv("Konto;Saldo\n8400;1,00\n"))
        A.unpack(good)
        for bad in (None, [], {}, {"sheets": 3}, {"sheets": [{}]}, {"sheets": [{"cells": [[0, 0, "t"]]}]}, {"sheets": [{"cells": [[-1, 0, "t", "x", ""]]}]},
                    {"sheets": [{"cells": [[0, 0, "x", "x", ""]]}]}, {"sheets": [{"cells": [[0, 0, "n", "1e9", ""]]}]}, {"sheets": [{"cells": [[0, True, "n", "1", ""]]}]},
                    {"sheets": [{"cells": [[0, 0, "n", "9" * 50, ""]]}]}, {"sheets": [{"cells": [[10 ** 9, 0, "n", "1", ""]]}]}, {"sheets": [{"cells": []}] * 401}):
            self.assertRaises(ValueError, A.unpack, bad)


# -- random companies, random files -------------------------------------------------------------------------------------------
def a_trial_balance(seed: int):
    """(the table read from the file, truth, what the file is): a company's trial balance in one of the many ways they come."""
    rnd = random.Random(seed)
    month, digits = rnd.randint(1, 12), rnd.choice([4, 4, 4, 5, 6, 8])
    how = dict(chart=rnd.choice(["SKR03", "SKR04"]), digits=digits, personal=rnd.random() < 0.3, bal=rnd.choice(["signed", "marked", "inline", "pair", ""]),
               opening=rnd.choice(["signed", "marked", "inline", "pair"]), sums=rnd.random() < 0.7, title=rnd.random() < 0.8, monthly=rnd.random() < 0.6, two_rows=rnd.random() < 0.3)
    if how["bal"] and rnd.random() < 0.15:
        how.update(turnover=False, opening="")
    rows, truth = W.trial_balance(W.Company(seed), month, rnd, **how)
    return rows, truth, how, month, rnd


def as_file(rows, rnd):
    fmt = rnd.choice(["csv", "xlsx", "pdf"])
    if fmt == "csv":
        d = rnd.choice([";", "\t", ","])
        return fmt, X.read_csv(W.as_csv(rows, d, rnd.choice(["cp1252", "utf-8", "utf-8-sig"]), grouped=rnd.random() < 0.6, english=d == "," and rnd.random() < 0.5))
    if fmt == "xlsx":
        return fmt, X.read_xlsx(W.as_excel(rows, rnd.random() < 0.6))
    return fmt, P.book(W.as_pages(rows, per_page=rnd.choice([20, 40, 58])).layout())


def counted(r: dict, digits: int) -> dict:
    return {e["no"].zfill(digits): e["b"] for e in r["lines"] + r["personal"]}


class Filed(unittest.TestCase):
    """The files of the companies in Kontor's store (accounting.Books): kept encrypted, listed, corrected, deleted, in the backup."""

    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="kontor-books-")
        self.addCleanup(shutil.rmtree, self.dir, ignore_errors=True)
        self.books = self.fresh("a")

    def fresh(self, name):
        d = os.path.join(self.dir, name)
        os.makedirs(d)
        return B.Books(F.new_store(d), self.pages)

    def pages(self, data):
        return self.doc.layout()

    def on_disk(self, books=None):
        d = os.path.join((books or self.books).store.data_dir, "accounting")
        return sorted(os.listdir(d)) if os.path.isdir(d) else []

    @staticmethod
    def susa(month=10, seed=7, **how):
        return W.trial_balance(W.Company(seed), month, random.Random(seed), **{"bal": "marked", "opening": "marked", **how})

    def test_a_file_kept_and_deleted(self):
        rows, truth = self.susa()
        data = W.as_csv(rows)
        e = self.books.add("firma-1", "../Büro/SuSa Oktober.CSV", data)
        self.assertEqual((e["name"], e["size"], e["area"]), ("SuSa Oktober.CSV", len(data), "firma-1"))          # its own name, never a folder
        self.assertEqual(self.on_disk(), sorted(e["id"] + x for x in (".src.enc", ".json.enc", ".read.json.enc")))
        for n in self.on_disk() + ["../accounting.json.enc"]:
            raw = open(os.path.join(self.dir, "a", "accounting", n), "rb").read()
            for word in (b"SuSa", b"Oktober", b"Erl", b"firma-1", b"Kasse"):
                self.assertNotIn(word, raw, n)
            self.assertEqual(os.stat(os.path.join(self.dir, "a", "accounting", n)).st_mode & 0o777, 0o600)
        self.assertEqual(self.books.original(e["id"]), data)
        r = self.books.read(e["id"])
        self.assertEqual({x["no"]: x["b"] for x in r["lines"]}, {k: v for k, v in truth.items()})
        row, = self.books.listing()
        self.assertEqual((row["kind"], row["from"], row["to"], row["unsure"], row["diff"], row["empty"], row["lines"]), ("susa", "2026-01", "2026-10", 0, 0, False, len(truth)))
        self.assertEqual(self.books.remove(e["id"])["id"], e["id"])
        self.assertEqual((self.on_disk(), self.books.listing()), ([], []))
        for ask in (self.books.read, self.books.original, self.books.remove):
            self.assertRaises(B.Refused, ask, e["id"])

    def test_what_is_not_taken(self):
        rows, _ = self.susa()
        data = W.as_csv(rows)
        no = lambda name, raw, area="firma-1", **how: self.assertRaises(B.Refused, self.books.add, area, name, raw, **how)
        no("SuSa.docx", data); no("SuSa", data); no("SuSa.xls", data); no("SuSa.csv", b""); no("SuSa.csv", b"\r\n\r\n"); no("SuSa.xlsx", data); no("SuSa.pdf", data)
        no("SuSa.csv", b"x" * (B.MAX_FILE + 1)); no("SuSa.csv", W.as_excel(rows)); no("SuSa.xlsx", b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\0" * 600)
        no("SuSa.csv", data, kind="sql"); no("SuSa.csv", data, lo="2026-01"); no("SuSa.csv", data, lo="2026-13", hi="2026-14"); no("SuSa.csv", data, lo="2026-10", hi="2026-01")
        self.assertEqual((self.on_disk(), self.books.listing()), ([], []))
        self.books.add("firma-1", "SuSa.csv", data)
        no("Anders benannt.csv", data)                   # the same file again, whatever its name
        self.books.add("firma-2", "SuSa.csv", data)      # ... of another company
        with mock.patch.object(B, "MAX_FILES", 2):
            no("Noch eine.csv", data + b"\r\n", "firma-3")
        # a disk that fails in the middle leaves nothing behind
        with mock.patch.object(self.books.store, "update", side_effect=OSError("full")):
            self.assertRaises(OSError, self.books.add, "firma-3", "SuSa.csv", data)
        self.assertEqual((len(self.on_disk()), len(self.books.listing())), (6, 2))

    def test_a_pdf_by_the_macs_helper(self):
        rows, truth = self.susa(personal=True)
        self.doc = W.as_pages(rows)
        e = self.books.add("firma-1", "SuSa.pdf", b"%PDF-1.7\nerfunden")
        r = self.books.read(e["id"])
        self.assertEqual({x["no"]: x["b"] for x in r["lines"] + r["personal"]}, truth)
        self.assertFalse(r.get("scan"))
        self.doc = types.SimpleNamespace(layout=lambda: {"pages": []})
        self.assertRaises(B.Refused, self.books.add, "firma-1", "Leer.pdf", b"%PDF-1.7\nleer")

    def test_a_scan_counts_only_what_proves_itself(self):
        """Words recognised from a picture: the balances of a list whose lines prove themselves count; one that proves nothing waits for the
        user -- unless debit and credit are equal to the cent."""
        rows, truth = self.susa()
        book = P.book(W.as_pages(rows).layout())
        r = A.read(dict(book, how={"ocr": 3}))
        self.assertTrue(r["scan"])
        self.assertEqual({x["no"]: x["b"] for x in r["lines"]}, truth)
        rows, truth = self.susa(turnover=False, opening="", sums=False)
        self.assertEqual({x["no"]: x["b"] for x in A.read(dict(P.book(W.as_pages(rows).layout()), how={"ocr": 3}))["lines"]}, truth)          # (adds up to nothing: proven whole)
        at = next(i for i, x in enumerate(rows) if x and x[0] and x[0][0] == "a")
        r = A.read(dict(P.book(W.as_pages(rows[:at] + rows[at + 1:]).layout()), how={"ocr": 3}))
        self.assertEqual((r["lines"] and [x for x in r["lines"] if x["b"]], {u["why"] for u in r["unsure"]}), ([], {"scan"}))
        self.assertEqual({u["no"]: u["v"] for u in r["unsure"]}.items() - truth.items(), set())

    def test_the_later_file_counts(self):
        up = lambda month, seed, at, area="firma-1", make=self.susa: self.named(make(month, seed)[0], at, area)
        first, second = up(10, 7, "2026-11-02 10:00:00"), up(10, 8, "2026-11-12 10:00:00")
        self.assertEqual(B.replaced(self.books.entries()), {first: second})
        third, other, sept = up(10, 9, "2026-11-20 10:00:00"), up(10, 7, "2026-11-21 10:00:00", "firma-2"), up(9, 7, "2026-11-22 10:00:00")
        self.assertEqual(B.replaced(self.books.entries()), {first: third, second: third})
        self.assertEqual([x["id"] for x in self.books.listing()], [other, third, second, first, sept])          # the newest period first
        self.books.remove(third)
        self.assertEqual({x["id"]: x.get("replaced") for x in self.books.listing()}, {first: second, second: None, other: None, sept: None})

    def test_of_two_loaded_in_one_second_the_later_counts(self):
        """Several files at once carry one time: the order they were loaded in decides, never chance. One of which nothing counts yet -- a question
        about the whole list open, amounts in thousands -- does not take the place of one that does."""
        for i in range(6):
            a, b = (self.named(self.susa(10, seed)[0], "2026-11-02 10:00:0%d" % i, "firma-1") for seed in (20 + 2 * i, 21 + 2 * i))
            self.assertEqual(B.replaced(self.books.entries())[a], b)
            self.assertEqual([x["id"] for x in self.books.listing()][:2], [b, a])
        two = "Summen- und Saldenliste Januar - Oktober 2026\nKonto;Bezeichnung;Saldo A;Saldo B\n1200;Bank;5,00;7,00\n1400;Forderungen;4,00;3,00\n8400;Erlöse;-9,00;-10,00\n"
        asks = self.books.add("firma-1", "neu.csv", two.encode("utf-8"))["id"]
        teur = self.books.add("firma-1", "teur.csv", two.replace("Saldo A;Saldo B", "Vorjahr;Saldo TEUR").encode("utf-8"))["id"]
        self.assertFalse({asks, teur} & (set(B.replaced(self.books.entries())) | set(B.replaced(self.books.entries()).values())))
        self.books.change(asks, fixes={"columns": chosen(self.books.read(asks), "1")})
        self.assertEqual(B.replaced(self.books.entries())[b], asks)

    def named(self, rows, at, area):
        fid = self.books.add(area, "SuSa.csv", W.as_csv(rows))["id"]
        self.books.store.update(B.INDEX, lambda d: next(x for x in d["files"] if x["id"] == fid).__setitem__("at", at))
        return fid

    def test_what_the_user_says(self):
        rows, truth = self.susa()
        at = [i for i, x in enumerate(rows) if x and x[0] and x[0][0] == "a"][4]
        no = rows[at][0][1]
        bad = [[("t", "4?,00") if i == at and v and v[0] == "c" else v for v in x] for i, x in enumerate(rows)]
        fid = self.books.add("firma-1", "Liste.csv", W.as_csv(bad))["id"]
        u, = self.books.read(fid)["unsure"]
        self.assertEqual((u["no"], u["why"], u["row"]), (no, "figure", at + 1))
        row, = self.books.listing()
        self.assertEqual((row["unsure"], row["diff"]), (1, round(-truth[no] / 100, 2)))          # what is missing shows in the sums
        say = lambda f: self.books.change(fid, fixes=B.fixes_in(f))
        say({u["src"]: {"v": truth[no] / 100}})
        r = self.books.read(fid)
        self.assertEqual({x["no"]: x["b"] for x in r["lines"]}, truth)
        self.assertEqual((B.view(self.books.of(fid), r)["unsure"][0]["set"], self.books.listing()[0]["unsure"]), ({"v": truth[no] / 100}, 0))
        say({u["src"]: {"out": True}})
        self.assertNotIn(no, {x["no"] for x in self.books.read(fid)["lines"]})
        self.assertEqual((self.books.listing()[0]["unsure"], self.books.read(fid)["checks"]["diff"]), (0, -truth[no]))
        say({u["src"]: None})
        self.assertEqual(self.books.listing()[0]["unsure"], 1)
        # the period, the kind, the company; back to what Kontor read
        self.books.change(fid, lo="2026-07", hi="2026-10")
        self.assertEqual([self.books.listing()[0][k] for k in ("from", "to", "by")], ["2026-07", "2026-10", "you"])
        self.books.change(fid, lo="", hi="2026-09")
        self.assertEqual([self.books.listing()[0][k] for k in ("from", "to")], ["2026-01", "2026-09"])
        self.books.change(fid, lo="", hi="")
        self.assertEqual([self.books.listing()[0][k] for k in ("from", "to", "by")], ["2026-01", "2026-10", "file"])
        self.books.change(fid, area="firma-2")
        self.assertEqual(self.books.listing()[0]["area"], "firma-2")
        self.books.change(fid, kind="proof")
        self.assertEqual(self.books.listing()[0]["kind"], "proof")
        for bad_fix in ({u["src"]: {"v": 1e300}}, {u["src"]: {"v": float("nan")}}, {u["src"]: {"v": True}}, {u["src"]: {}}, {u["src"]: "x"}, {"../x": {"v": 1}}, {"side": 2}, {"side": True},
                        {u["src"]: {"v": 1, "no": "x"}}, {"1:1:1:1": {"out": True}}):
            with self.assertRaises(B.Refused, msg=str(bad_fix)):
                say(bad_fix)
        for bad_say in (dict(kind="x"), dict(lo="2026-10", hi="2026-01"), dict(hi="Oktober"), dict(lo="2020-01", hi="2026-01")):
            self.assertRaises(B.Refused, self.books.change, fid, **bad_say)
        self.assertRaises(B.Refused, self.books.change, "0" * 16, kind="susa")

    def test_which_side_a_minus_is(self):
        rows, truth = self.susa(bal="signed", turnover=False, opening="", sums=False)
        rows = [[v if i != 1 or not x[0] or x[0][0] != "a" else ("t", "Konto %s" % x[0][1]) for i, v in enumerate(x)] if x else x for x in rows]          # no name that would tell
        fid = self.books.add("firma-1", "Liste.csv", W.as_csv(rows))["id"]
        self.assertEqual((self.books.listing()[0]["ask"], self.books.listing()[0]["unsure"]), ("side", 0))
        self.books.change(fid, fixes={"side": 1})
        self.assertEqual({x["no"]: x["b"] for x in self.books.read(fid)["lines"]}, truth)
        self.books.change(fid, fixes={"side": -1})
        self.assertEqual({x["no"]: -x["b"] for x in self.books.read(fid)["lines"]}, truth)
        self.assertEqual(self.books.listing()[0]["ask"], "")
        self.books.change(fid, fixes={"side": None})
        self.assertEqual(self.books.listing()[0]["ask"], "side")

    def test_what_the_user_says_about_the_whole_list(self):
        """Which column is the balance, which sheet counts: asked once, for the page in the file's own words; changed and taken back like anything."""
        text = "Summen- und Saldenliste Oktober 2026\nKonto;Bezeichnung;Saldo A;Saldo B\n1200;Bank;5,00;7,00\n1400;Forderungen;4,00;3,00\n8400;Erlöse;-9,00;-10,00\n"
        fid = self.books.add("firma-1", "SuSa.csv", text.encode("utf-8"))["id"]
        see = lambda: B.view(self.books.of(fid), self.books.read(fid))
        row, v = self.books.listing()[0], see()
        self.assertEqual((row["ask"], row["unsure"], v["unsure"], v["lines"]), ("columns", 0, [], []))
        self.assertEqual([(c["id"].split("~")[0], c["label"], c["v"]) for c in v["which_columns"]], [("0", "Saldo A", 5.0), ("1", "Saldo B", 7.0)])
        second = chosen(v, "1")
        self.books.change(fid, fixes=B.fixes_in({"columns": second}))
        v = see()
        self.assertEqual((v["columns_by"], [c["label"] for c in v["columns_of"]], [x["b"] for x in v["lines"]], self.books.listing()[0]["ask"], v.get("which_columns")),
                         (second, ["Saldo A", "Saldo B"], [7.0, 3.0, -10.0], "", None))
        self.books.change(fid, fixes=B.fixes_in({"columns": None}))
        self.assertEqual(self.books.listing()[0]["ask"], "columns")
        for bad in ("", "x", "1", "1;2~0a1b2c", "1+2+3~0a1b2c", "1~0A1B2C", "1~", 1, True, ["1"], "1" * 9 + "~0a1b2c"):
            self.assertRaises(B.Refused, self.books.change, fid, fixes={"columns": bad})
        sheet = lambda f: [[("t", "Konto"), ("t", "Bezeichnung"), ("t", "Saldo")]] + [[("a", str(x[0])), ("t", x[1]), ("c", round(x[5] * f * 100))] for x in SMALL[1:]]
        fid = self.books.add("firma-1", "Listen 10-2026.xlsx", W.as_workbook([("Firma A", sheet(1), None), ("Firma B", sheet(2), None)]))["id"]
        self.assertEqual((next(x for x in self.books.listing() if x["id"] == fid)["ask"], see()["which_sheet"], see()["lines"]), ("sheet", True, []))
        self.books.change(fid, fixes=B.fixes_in({"sheet": 1}))
        self.assertEqual((see()["sheet"], [x["name"] for x in see()["sheets"]], see()["lines"][0]["b"]), (1, ["Firma A", "Firma B"], 2600.0))
        for bad in (-1, 1000, "1", True, 1.0):
            self.assertRaises(B.Refused, self.books.change, fid, fixes={"sheet": bad})

    def test_how_a_file_stands(self):
        """What the list says of a file: a printed sum that does not fit is no file that adds up; other money and customers alone say so."""
        head = "Summen- und Saldenliste Oktober 2026\nKonto;Bezeichnung;Saldo\n"
        add = lambda name, text: next(x for x in [self.books.add("firma-1", name, text.encode("utf-8"))["id"]] for x in self.books.listing() if x["id"] == self.books.entries()[-1]["id"])
        e = add("a.csv", head + "1200;Bank;5,00\n1400;Forderungen;4,00\n;Summe Klasse 1;9,50\n8300;Erlöse;-4,00\n8400;Erlöse;-5,00\n;Summe Klasse 8;-9,00\n")
        self.assertEqual((e["diff"], e["unsure"], e["sums_wrong"]), (0, 0, 1))
        self.assertEqual(add("b.csv", "Beträge in TEUR\n" + head + "1200;Bank;5\n8400;Erlöse;-5\n1400;Forderungen;0\n")["money"], "TEUR")
        e = add("Debitoren 10-2026.csv", "Saldenliste Debitoren\nKonto;Name;Saldo\n10000;Kunde A;5,00\n10001;Kunde B;6,00\n10002;Kunde C;7,00\n")
        self.assertEqual((e["people"], e["ask"]), (True, "")); self.assertNotIn(e["id"], B.replaced(self.books.entries()).values())
        e = add("BWA.csv", "BWA Oktober 2026\nBezeichnung;Okt/2026\nUmsatzerlöse;10,00\nMat./Wareneinkauf;4,00\nRohertrag;7,00\nGesamtkosten;1,00\nBetriebsergebnis;6,00\n")
        self.assertEqual((e["cols_wrong"], e["cols_ok"]), (1, 0))

    def test_a_change_that_cannot_be_kept_changes_nothing(self):
        rows, truth = self.susa()
        fid = self.books.add("firma-1", "SuSa.csv", W.as_csv(rows))["id"]
        save, before = self.books.store.save, copy.deepcopy(self.books.read(fid))
        def full(name, doc):
            if name == B.INDEX:
                raise OSError("disk full")
            return save(name, doc)
        with mock.patch.object(self.books.store, "save", full):
            self.assertRaises(OSError, self.books.change, fid, kind="proof")
        self.assertEqual((self.books.listing()[0]["kind"], self.books.read(fid)), ("susa", before))

    def test_a_file_that_takes_too_long(self):
        rows, truth = self.susa()
        fid = self.books.add("firma-1", "SuSa.csv", W.as_csv(rows))["id"]
        with mock.patch.object(A, "MAX_SECONDS", -1):
            self.assertRaises(B.Refused, self.books.add, "firma-1", "b.csv", W.as_csv(rows) + b"\n")
            self.assertRaises(B.Refused, self.books.change, fid, kind="bwa")
            self.books.store.delete("accounting/%s.read.json" % fid)
            self.assertEqual(self.books.read(fid), {})
        self.assertEqual((len(self.books.listing()), len(self.books.read(fid)["lines"])), (1, len(truth)))

    def test_read_anew(self):
        """A newer reader reads the kept table again; so does a lost or damaged reading. A table that is damaged says nothing -- the file stays."""
        rows, truth = self.susa()
        fid = self.books.add("firma-1", "SuSa.csv", W.as_csv(rows))["id"]
        with mock.patch.object(A, "V", A.V + 1), mock.patch.object(A, "read", wraps=lambda *a: {**READ(*a), "v": A.V}) as again:
            self.assertEqual(len(self.books.read(fid)["lines"]), len(truth))
            self.books.listing(); self.books.read(fid)
            self.assertEqual(again.call_count, 1)
        self.assertEqual(len(self.books.read(fid)["lines"]), len(truth))
        self.books.store.delete("accounting/%s.read.json" % fid)
        self.assertEqual(len(self.books.read(fid)["lines"]), len(truth))
        self.books.store.save("accounting/%s.json" % fid, {"sheets": "x"})
        self.books.store.update(B.INDEX, lambda d: d["files"][0].pop("v"))
        self.assertTrue(self.books.listing()[0]["broken"])
        self.assertIsNotNone(self.books.original(fid))
        self.assertRaises(B.Refused, self.books.change, fid, kind="bwa")

    def test_backup(self):
        rows, truth = self.susa()
        fid = self.books.add("firma-1", "SuSa.csv", W.as_csv(rows))["id"]
        self.books.change(fid, lo="2026-02", hi="2026-10")
        two = self.books.add("firma-2", "BWA.xlsx", W.as_excel(W.income_statement(W.Company(7), 10)[0]))["id"]
        saved = json.loads(json.dumps(self.books.export()))
        self.assertTrue(B.backup_form(saved))
        self.assertNotIn("left_out", saved)
        other, put = self.fresh("b"), lambda name, save: save()
        self.assertEqual(other.take(saved, put), 2)
        self.assertEqual(other.listing(), self.books.listing())
        self.assertEqual({f: other.original(f) for f in (fid, two)}, {f: self.books.original(f) for f in (fid, two)})
        self.assertEqual(other.read(fid), self.books.read(fid))
        self.assertEqual(other.take(saved, put), 0)          # once more: nothing twice
        # what somebody wrote into it: only what Kontor writes there is taken, the reading is made anew
        fake = json.loads(json.dumps(saved))
        fake["files"][0]["entry"].update(v=A.V, sum={"kind": "susa", "to": 5, "diff": "x"}, extra="x"); fake["files"][0]["entry"]["said"]["more"] = 1
        self.assertTrue(B.backup_form(fake))
        third = self.fresh("forged")
        self.assertEqual((third.take(fake, put), third.listing()), (2, self.books.listing()))
        self.assertFalse(any(set(e) - {"id", "area", "name", "size", "sha", "at", "said", "v", "sum"} or "more" in e["said"] for e in third.entries()))
        for bad in ({"size": -5}, {"size": B.MAX_FILE + 1}, {"said": {"fixes": []}}, {"said": {"fixes": {"columns": "x"}}}):
            fake = json.loads(json.dumps(saved)); fake["files"][0]["entry"].update(bad)
            self.assertFalse(B.backup_form(fake), bad)
        # too large together: every figure is there, the oldest file itself is not
        with mock.patch.object(B, "MAX_BACKUP", sum(len(x["table"]) for x in saved["files"]) + len(saved["files"][0]["file"])):
            small = self.books.export()
        self.assertEqual((small["left_out"], ["file" in x for x in small["files"]]), (1, [True, False]))
        third = self.fresh("third")
        self.assertEqual(third.take(small, put), 2)
        gone = small["files"][1]["entry"]["id"]
        self.assertIsNone(third.original(gone))
        self.assertEqual(third.read(gone), self.books.read(gone))
        # a file changed by hand: refused whole
        pack = lambda b: base64.b64encode(zlib.compress(b)).decode()

        def broken(change):
            bad = copy.deepcopy(saved)
            change(bad["files"][0])
            return bad
        for change in (lambda x: x["entry"].update(id="../../etc/passwd"), lambda x: x["entry"].update(id="A" * 16), lambda x: x["entry"].update(name="../x.csv"), lambda x: x["entry"].update(name="x.sh"),
                       lambda x: x["entry"].update(area=7), lambda x: x["entry"].update(said={"kind": "x"}), lambda x: x["entry"].update(said={"fixes": {"1:1": {"v": 1.5}}}), lambda x: x["entry"].pop("sha"),
                       lambda x: x["entry"].update(at="gestern"), lambda x: x.update(table="x"), lambda x: x.update(table=pack(b"{}")), lambda x: x.update(table=pack(b"\xff")), lambda x: x.update(file=pack(b"anders")),
                       lambda x: x.update(table=pack(b'{"sheets":[{"cells":[[0,0,"n","1;DROP",""]]}]}')), lambda x: x.update(file=pack(b"\0" * (B.MAX_FILE + 9))), lambda x: x.update(table=pack(b"[" * 200000)),
                       lambda x: x.update(entry=saved["files"][1]["entry"])):
            self.assertFalse(B.backup_form(broken(change)))
        for bad in (None, [], {"files": {}}, {"files": [7]}, {}):
            self.assertFalse(B.backup_form(bad))
        self.assertTrue(B.backup_form({"files": []}))

    def test_everything_forgotten(self):
        rows, _ = self.susa()
        fid = self.books.add("firma-1", "SuSa.csv", W.as_csv(rows))["id"]
        self.books.store.set_aside("accounting/%s.read.json" % fid)
        self.books.store.write_bytes("accounting/%s.src" % ("f" * 16), b"left over")
        self.assertEqual(len(self.on_disk()), 4)
        self.books.forget_all()
        self.assertEqual((self.on_disk(), self.books.entries(), self.books.store.files()), ([], [], []))

    def test_whose_file(self):
        areas = {"a": "Beispiel Handels GmbH", "b": "Beispiel Handels Verwaltungs GmbH", "c": "Musterhof Immobilien GbR", "d": "GmbH", "e": "Gesellschaft 12 UG"}
        for title, want in (("Musterhof GbR · Summen und Salden", "c"), ("BEISPIEL HANDELS GMBH", ""), ("Handels GmbH", ""), ("", ""), ("Summen- und Saldenliste Oktober 2026", ""),
                            ("Musterhof und Beispiel Handels", ""), ("Gesellschaft 12 UG", "e")):
            self.assertEqual(B.named_in(title, areas), want, title)
        self.assertEqual(B.named_in("Beispiel Handels GmbH", {"a": "Beispiel Handels GmbH", "c": "Musterhof GbR"}), "a")

    def test_random_books(self):
        """Files loaded, corrected, moved, deleted, backed up and taken back in any order: the list is always what was done, every file reads
        as it did alone, nothing is left on the disk that the list does not know."""
        for seed in F.fuzz_seeds("Buchhaltung ablegen", found=F.FOUND_ACCOUNTING):
            rnd = random.Random(seed)
            books, model, begins = self.fresh("r%d" % seed), {}, {}
            for step in range(rnd.randint(4, 12)):
                what, say = rnd.choice(["add", "add", "add", "period", "area", "fix", "remove", "backup", "begins"]), "seed %d, step %d" % (seed, step)
                fid = rnd.choice(sorted(model)) if model else None
                if what == "add" or not fid:
                    co, area = W.Company(rnd.randint(0, 3)), rnd.choice("abc")
                    rows = (W.trial_balance(co, rnd.randint(1, 12), rnd, bal=rnd.choice(["signed", "marked", "pair"]), opening="marked") if rnd.random() < 0.7 else W.income_statement(co, rnd.randint(1, 12)))[0]
                    data, ext = (W.as_csv(rows), "csv") if rnd.random() < 0.6 else (W.as_excel(rows), "xlsx")
                    if any((m["area"], m["data"]) == (area, data) for m in model.values()):
                        self.assertRaises(B.Refused, books.add, area, "x." + ext, data)
                        continue
                    e = books.add(area, "Datei %d.%s" % (step, ext), data)
                    model[e["id"]] = {"area": area, "data": data, "name": e["name"], "said": {}}
                elif what == "period":
                    hi = "2026-%02d" % rnd.randint(1, 12)
                    books.change(fid, lo="", hi=hi)
                    model[fid]["said"].update({"to": hi})
                elif what == "begins":                   # when a company's business year begins: every file of it is read anew
                    area = rnd.choice("abc")
                    begins[area] = rnd.randint(0, 12)
                    books.arrange(area, begins=begins[area])
                elif what == "area":
                    area = rnd.choice("abc")
                    if any(m["area"] == area and m["data"] == model[fid]["data"] and k != fid for k, m in model.items()):
                        self.assertRaises(B.Refused, books.change, fid, area=area)
                        continue
                    books.change(fid, area=area)
                    model[fid]["area"] = area
                elif what == "fix":
                    fix = {"1:%d" % rnd.randint(1, 40): rnd.choice([None, {"out": True}, {"v": rnd.randint(-10 ** 9, 10 ** 9)}])}
                    books.change(fid, fixes=fix)
                    every = {**model[fid]["said"].get("fixes", {}), **fix}
                    model[fid]["said"]["fixes"] = {k: v for k, v in every.items() if v is not None}
                elif what == "remove":
                    books.remove(fid); model.pop(fid)
                else:
                    saved = json.loads(json.dumps(books.export()))
                    self.assertTrue(B.backup_form(saved), say)
                    books = self.fresh("r%d-%d" % (seed, step))
                    self.assertEqual(books.take(saved, lambda name, save: save()), len(model), say)
                got = {x["id"]: x for x in books.listing()}
                self.assertEqual(set(got), set(model), say)
                self.assertEqual(self.on_disk(books), sorted(k + x for k in model for x in (".src.enc", ".json.enc", ".read.json.enc")), say)
            for fid, m in model.items():
                e, r = books.of(fid), books.read(fid)
                self.assertEqual((e["area"], e["name"], books.original(fid), {k: v for k, v in e["said"].items() if v}), (m["area"], m["name"], m["data"], {k: v for k, v in m["said"].items() if v}), "seed %d" % seed)
                first = begins.get(m["area"], 0)
                want = READ(X.read_csv(m["data"]) if e["name"].endswith("csv") else X.read_xlsx(m["data"]), e["name"], "", m["said"].get("fixes") or {}, first=first)
                hi = m["said"].get("to")
                self.assertEqual((r["from"], r["to"], r["assumed"]), (A.year_of(hi, first), hi, not first) if hi else (want["from"], want["to"], want["assumed"]), "seed %d" % seed)
                self.assertEqual({k: r[k] for k in ("lines", "rows", "unsure", "checks") if k in r}, json.loads(json.dumps({k: want[k] for k in ("lines", "rows", "unsure", "checks") if k in want})), "seed %d" % seed)
                json.dumps(B.view(e, r), allow_nan=False)


READ = A.read


class Random(unittest.TestCase):
    def test_random_trial_balances(self):
        """Every balance that counts is the company's own, to the cent, whatever the file looks like; what is not counted is listed.
        And with a slip in it -- a digit misread, a figure lost, two swapped --: the same, in every file whose lines prove themselves."""
        lost = files = 0
        for seed in F.fuzz_seeds("SuSa lesen", found=F.FOUND_ACCOUNTING):
            rows, truth, how, month, rnd = a_trial_balance(seed)
            fmt, book = as_file(rows, rnd)
            r, say = A.read(book, "SuSa.x"), "seed %d (%s, %s)" % (seed, fmt, how)
            got = counted(r, how["digits"])
            self.assertEqual({k: v for k, v in got.items() if truth.get(k) != v}, {}, say)
            self.assertEqual({k for k, v in truth.items() if v} - set(got) - {u["no"].zfill(how["digits"]) for u in r["unsure"]}, set(), say)
            self.assertEqual(r["kind"], "susa", say)
            if how["title"] or how.get("turnover", True):
                self.assertEqual((r["from"], r["to"]), ("2026-01", "2026-%02d" % month), say)
            files, lost = files + 1, lost + bool(r["unsure"])
            if not r["unsure"]:
                self.assertEqual((r["chart"], r["digits"], r["checks"]["diff"], r["checks"]["sums_wrong"]), (how["chart"], how["digits"], 0, []), say)
            if how["bal"] and how.get("turnover", True):
                self.slip(rows, truth, how, rnd, say)
        self.assertLessEqual(lost, max(2, files // 20), "too many files with something to look at")

    def slip(self, rows, truth, how, rnd, say):
        rows = [list(r) for r in rows]
        at = [(i, j) for i, r in enumerate(rows) for j, c in enumerate(r) if c and c[0] in "ci" and r[0] and r[0][0] == "a" and c[1]]
        used = set()                                     # one slip per line: two in one line may agree with each other (both signs turned)
        for i, j in rnd.sample(at, min(3, len(at))):
            if i in used:
                continue
            used.add(i)
            v = rows[i][j][1]
            kind = rnd.choice(["digit", "gone", "swap", "text", "sign"])
            if kind == "digit":
                rows[i][j] = (rows[i][j][0], v + rnd.choice([1, -1, 100, 9000, -30000, 10 ** 7]))
            elif kind == "gone":
                rows[i][j] = None
            elif kind == "text":
                rows[i][j] = ("t", rnd.choice(["1.2.3", "O,00", "12,3,4", "x", "1 2 3"]))
            elif kind == "sign":
                rows[i][j] = (rows[i][j][0], -v)
            else:
                k, l = rnd.choice(at)                    # (with another line's: two figures of one line can swap and still add up -- the list's own sum then does not)
                if k not in used and rows[k][l] and rows[i][j]:
                    used.add(k)
                    rows[i][j], rows[k][l] = rows[k][l], rows[i][j]
        fmt, book = as_file(rows, rnd)
        r = A.read(book, "SuSa.x")
        wrong = {k: (v, truth.get(k)) for k, v in counted(r, how["digits"]).items() if truth.get(k) != v}
        self.assertEqual(wrong, {}, "%s -- with slips, as %s" % (say, fmt))

    def test_a_page_of_assets_alone(self):
        """The first page of a PDF holds debit balances only: "Saldo Haben" is a column there all the same -- and the whole list is read, nothing asked."""
        t, a, c = (lambda s: ("t", s)), (lambda s: ("a", s)), (lambda v: ("c", v))
        rows = [[t("Beispiel Handels GmbH")], [t("Summen- und Saldenliste September 2026")],
                [t(x) for x in ("Konto", "Bezeichnung", "Jan-Sep Soll", "Jan-Sep Haben", "Saldo Soll", "Saldo Haben")]]
        debit = [("%04d" % (300 + 10 * i), 100000 + 1111 * i) for i in range(30)]
        credit = [("2900", 2500000), ("3300", sum(b for _, b in debit) - 2500000 - 5000), ("4400", 5000)]
        rows += [[a(no), t("Maschine %d" % i), None, c(100 + i), c(b), None] for i, (no, b) in enumerate(debit)]
        rows += [[a(no), t(name), None, None, None, c(b)] for (no, b), name in zip(credit, ("Gezeichnetes Kapital", "Verbindlichkeiten aus Lieferungen", "Erlöse 19 % USt"))]
        for per_page in (12, 20, 28):
            book = P.book(W.as_pages(rows, per_page=per_page).layout())
            self.assertEqual([v[1] for (r, k), v in sorted(book["sheets"][0]["cells"].items()) if r == 2][-2:], ["Saldo Soll", "Saldo Haben"], per_page)
            r = A.read(book, "SuSa.pdf")
            self.assertEqual((counted(r, 4), r["unsure"], r["checks"]["diff"]), ({**dict(debit), **{no: -b for no, b in credit}}, [], 0), per_page)

    def test_a_page_of_credits_alone(self):
        """... and the first page with credit balances only: "Saldo Soll" stands empty between two columns of figures."""
        t, a, c = (lambda s: ("t", s)), (lambda s: ("a", s)), (lambda v: ("c", v))
        rows = [[t("Beispiel Handels GmbH")], [t("Summen- und Saldenliste September 2026")], [t(x) for x in ("Konto", "Bezeichnung", "Soll", "Haben", "Saldo Soll", "Saldo Haben")]]
        credit = [("%04d" % (800 + 10 * i), 200000 + 1111 * i) for i in range(30)]
        debit = [("1200", sum(b for _, b in credit) - 5000), ("4100", 5000)]
        rows += [[a(no), t("Darlehen %d" % i), None, c(100 + i), None, c(b)] for i, (no, b) in enumerate(credit)]
        rows += [[a(no), t(name), c(b), None, c(b), None] for (no, b), name in zip(debit, ("Bank", "Löhne und Gehälter"))]
        for per_page in (12, 20, 28):
            book = P.book(W.as_pages(rows, per_page=per_page).layout())
            self.assertEqual([v[1] for (r, k), v in sorted(book["sheets"][0]["cells"].items()) if r == 2][-3:], ["Haben", "Saldo Soll", "Saldo Haben"], per_page)
            r = A.read(book, "SuSa.pdf")
            self.assertEqual((counted(r, 4), r["unsure"], r["checks"]["diff"]), ({**dict(debit), **{no: -b for no, b in credit}}, [], 0), per_page)

    def test_no_balance_in_january_is_no_nought(self):
        """January: the month's columns and the year's prove the balance alike -- a supplier with something booked under the year alone and no balance is
        asked about, never counted as nought; with its balance it counts."""
        t, a, c = (lambda s: ("t", s)), (lambda s: ("a", s)), (lambda v: ("c", v))
        for gone in (False, True):
            rows = [[t("Beispiel Handels GmbH")], [t("Summen- und Saldenliste")], [t("Januar 2026")], [],
                    [t(x) for x in ("Konto", "Beschriftung", "EB-Wert", "Jan/2026 Soll", "Jan/2026 Haben", "Jan/2026 - Jan/2026 Soll", "Jan/2026 - Jan/2026 Haben", "Saldo")]]
            rows += [[a("%04d" % (400 + 10 * i)), t("Maschine %d" % i), c(500000 + i), c(700 + i), c(300), c(700 + i), c(300), c(500400 + 2 * i)] for i in range(12)]
            rows += [[a("0800"), t("Gezeichnetes Kapital"), c(-6000066), None, None, None, None, c(-6000066)],
                     [a("1600"), t("Verbindlichkeiten"), c(0), None, c(4866), None, c(4866), c(-4866)],
                     [a("70007"), t("Lieferant Mühlbach"), c(0), None, None, c(3715), c(8581), None if gone else c(-4866)]]
            for per_page in (15, 40):
                r = A.read(P.book(W.as_pages(rows, per_page=per_page).layout()), "SuSa.pdf")
                self.assertEqual({k: v for k, v in counted(r, 4).items() if len(k) > 4}, {} if gone else {"70007": -4866}, (gone, per_page))
                self.assertEqual([u["no"] for u in r["unsure"]], ["70007"] if gone else [], (gone, per_page))

    def test_random_shapes(self):
        """Trial balances as other programs write them (accounting_worlds.other_shape): a balance counts only when it is the account's own; where
        the headings leave open which column that is, none does until the user says it -- and then each is right."""
        for seed in F.fuzz_seeds("SuSa anderer Programme", found=F.FOUND_ACCOUNTING):
            rnd = random.Random("shape %d" % seed)
            month, chart = rnd.randint(1, 12), rnd.choice(["SKR03", "SKR04"])
            rows, truth, clear, right, name = W.other_shape(W.Company(seed), month, rnd, chart)
            fmt, book = as_file(rows, rnd)
            say, want = "seed %d (%s, %s, month %d)" % (seed, name, fmt, month), {k: v for k, v in truth.items() if v}
            r = A.read(book, "SuSa.x")
            got = {k: v for k, v in counted(r, 4).items() if v}
            self.assertEqual({k: (v, truth.get(k)) for k, v in got.items() if truth.get(k) != v}, {}, say)
            self.assertEqual(set(want) - set(got) - {u["no"].zfill(4) for u in r["unsure"]}, set(), say)
            if clear and r.get("which_side"):          # (too many balances on the other side than their names': asked what a minus is, none counted -- and right with the answer)
                self.assertEqual((got, {u["why"] for u in r["unsure"]} - {"sum"}), ({}, {"side"}), say)
                r = A.read(book, "SuSa.x", fixes={"side": 1})
                got = {k: v for k, v in counted(r, 4).items() if v}
            if clear:
                self.assertEqual((got, r["checks"]["diff"], r["to"]), (want, 0, "2026-%02d" % month), say)
                # (booked this month and its balance empty: nought, and asked all the same, by design -- nothing else is)
                self.assertEqual([u for u in r["unsure"] if u["why"] != "sum" or truth.get(u["no"].zfill(4))], [], say)
                continue
            self.assertEqual((r["lines"], bool(r.get("which_columns"))), ([], True), say)
            if right:
                said = {"columns": chosen(r, right)}
                r = A.read(book, "SuSa.x", fixes=said)
                if r.get("which_side"):          # (as above)
                    self.assertEqual((r["lines"], {u["why"] for u in r["unsure"]} - {"sum"}), ([], {"side"}), say)
                    r = A.read(book, "SuSa.x", fixes={**said, "side": 1})
                self.assertEqual(({k: v for k, v in counted(r, 4).items() if v}, r["unsure"], r.get("which_columns")), (want, [], None), say)

    def test_random_columns(self):
        """Any order of columns under any headings (accounting_worlds.any_columns): never a figure that is not the account's balance, never an
        account lost, never another period -- and one of the ways asked about is right, where the file holds the balance."""
        counts = 0
        for seed in F.fuzz_seeds("SuSa-Spalten", found=F.FOUND_ACCOUNTING):
            rnd = random.Random("columns %d" % seed)
            rows, truth, what = W.any_columns(rnd)
            fmt, book = as_file(rows, rnd)
            say = "seed %d (%s) %s" % (seed, fmt, what)
            name = rnd.choice(["SuSa 10-2026.csv", "Liste.csv"])
            r = A.read(book, name, seen="2026-11")
            got = {e["no"].zfill(4): e["b"] for e in r["lines"] + r["personal"]}
            self.assertEqual({k: (v, truth.get(k)) for k, v in got.items() if truth.get(k) != v}, {}, say)
            self.assertEqual(set(truth) - set(got) - {u["no"].zfill(4) for u in r["unsure"]}, set(), say)
            self.assertIn(r["to"], ("2026-10", ""), say)
            counts += not r["unsure"]
            for c in r.get("which_columns", []):         # any answer: only what that way says, and nothing else asked about the columns
                x = A.read(book, name, seen="2026-11", fixes={"columns": c["id"]})
                self.assertIsNone(x.get("which_columns"), say)
                named = [m for m, texts in {"2026-09": ("Sep", "30.09.2026"), "2025-12": ("Dez", "31.12.2025"), "2025-10": ("Okt 2025", "Oktober 2025", "31.10.2025")}.items()
                         if any(n in what for n in texts)]
                self.assertIn(x["to"], ("2026-10", "", *named), (say, c["label"]))          # (another month's only where a heading names it)
        self.assertGreater(counts, 0)

    def test_the_month_alone_beside_a_half_of_its_balance(self):
        """A list titled January to October whose debit and credit are October's: the balance of the month beside them says so -- also where
        one half of it (Haben) has no figure on any line and is no column. Never the opening balance and one month for October's."""
        t = lambda *v: [("t", x) for x in v]
        for halves in (True, False):
            rows = [t("Beispiel GmbH"), t("Summen- und Saldenliste Januar - Oktober 2026"), t("Konto", "Bezeichnung", "Eröffnungssaldo", "Soll", "Haben", "Saldo Monat Soll", "Saldo Monat Haben")]
            for no, name, o, d, c in (("0650", "Darlehen Bank", -800000, 21428, 0), ("0800", "Gezeichnetes Kapital", -250000, 0, 0), ("1200", "Bank", 500000, 385714, 88888), ("4920", "Telefon", 0, 5142, 0)) \
                    + (() if halves else (("8400", "Erlöse 19 % USt", 0, 0, 90000),)):
                rows.append([("a", no), ("t", name)] + [("c", v) if v else None for v in (o, d, c, max(d - c, 0), max(c - d, 0))])
            r = A.read(as_file(rows, random.Random(1))[1], "Liste.csv", seen="2026-11")
            self.assertEqual(r["lines"], [], halves); self.assertTrue(r["unsure"], halves)

    def test_a_dated_balance_beside_one_side_of_what_was_booked(self):
        """"Saldo Sep 2026", then debit and credit, in a file that names no month: September's end, or what October began with? Asked -- also
        where one of the two has no figure on any line and is no column. Without them it is September's."""
        t = lambda *v: [("t", x) for x in v]
        def made(sides, name="Liste.csv"):
            rows = [t("Beispiel GmbH"), t("Summen- und Saldenliste"), t("Konto", "Bezeichnung", "Saldo Sep 2026", "Soll", "Haben")]
            for no, name, b, x in (("0420", "Büroeinrichtung", 6377, 77), ("0800", "Gezeichnetes Kapital", -17500, 0), ("1200", "Bank", 60666, 18666), ("4120", "Gehälter", 17500, 0)):
                rows.append([("a", no), ("t", name), ("c", b)] + [("c", x) if x and s else None for s in sides])
            return A.read(as_file(rows, random.Random(1))[1], name, seen="2026-11")
        for sides in ((0, 1), (1, 0), (1, 1)):
            r = made(sides)
            self.assertEqual((r["lines"], bool(r.get("which_columns"))), ([], True), sides)
            r = made(sides, "SuSa 10-2026.csv")          # (the file is called October: no month is shown before the columns are told)
            self.assertEqual((r["lines"], bool(r.get("which_columns")), r["from"], r["to"]), ([], True, "", ""), sides)
        self.assertEqual([(e["no"], e["b"]) for e in made((0, 0))["lines"]], [("0420", 6377), ("0800", -17500), ("1200", 60666), ("4120", 17500)])

    def test_random_headings(self):
        """An income statement and a statement of values under any headings (accounting_worlds.any_statement, any_proof): every figure under its
        own period and account; a column whose period nobody can tell is named."""
        for seed in F.fuzz_seeds("BWA-Spalten", found=F.FOUND_ACCOUNTING):
            rnd = random.Random("headings %d" % seed)
            rows, truth, what = W.any_statement(rnd)
            fmt, book = as_file(rows, rnd)
            old = what.startswith(":") and any(p[1][:4] == "2025" for p in truth)          # (nothing but last year's column says a date: then the file's name does)
            r, say = A.read(book, "BWA 10-2026.csv" if old else rnd.choice(["BWA 10-2026.csv", "Auswertung.csv"])), "seed %d (%s) %s" % (seed, fmt, what)
            self.assertEqual({(c["from"], c["to"]) for c in r["cols"]} - set(truth), set(), say)
            for i, c in enumerate(r["cols"]):
                got = {e["key"]: e["v"][i] for e in r["rows"] if e["key"]}
                self.assertEqual(got, {k: truth[(c["from"], c["to"])][k] for k in got}, say)
            self.assertTrue(len(r["cols"]) == len(truth) or r.get("left") or r["unsure"], say)
            rows, truth, what = W.any_proof(rnd)
            fmt, book = as_file(rows, rnd)
            r, say = A.read(book, "Wertenachweis.x"), "seed %d (%s) %s" % (seed, fmt, what)
            got = {e["no"].zfill(4): {c["to"]: v for c, v in zip(r["cols"], e["v"]) if v is not None} for e in r["lines"]}
            self.assertEqual({k: {d: x for d, x in v.items() if truth[k].get(d) != x} for k, v in got.items() if any(truth[k].get(d) != x for d, x in v.items())}, {}, say)
            self.assertEqual({k for k in truth if not (set(truth[k]) - {"2025-12"} or set(truth[k])) <= set(got.get(k, {}))} - {u["no"].zfill(4) for u in r["unsure"]}, set(), say)

    def test_random_sides(self):
        """A statement of values with debit and credit in columns of their own (accounting_worlds.sided_proof), over one page or more: every balance with its
        side or named as not read, never another figure; what was booked is never taken for a balance."""
        for seed in F.fuzz_seeds("Soll und Haben getrennt", found=F.FOUND_ACCOUNTING):
            rnd = random.Random("sides %d" % seed)
            pages, truth, what = W.sided_proof(rnd)
            if len(pages) == 1:
                fmt, book = as_file(pages[0], rnd)
            else:
                fmt, book = "xlsx", X.read_xlsx(W.as_workbook([("S%d" % i, rows, None) for i, rows in enumerate(pages)], rnd.random() < 0.5))
            r, say = A.read(book, "Wertenachweis.x"), "seed %d (%s) %s" % (seed, fmt, what)
            got = {e["no"].zfill(4): {c["to"]: v for c, v in zip(r["cols"], e["v"]) if v is not None} for e in r["lines"]}
            if truth is None:
                self.assertEqual([v for e in got.values() for v in e.values()], [], say)
                self.assertTrue(r["left"], say)
            else:
                wrong = {no: v for no, v in got.items() if any(truth[no].get(d) != x for d, x in v.items())}
                self.assertEqual(wrong, {}, say)
                if not r.get("left"):                    # (else a heading ran into another on the page of a PDF: its columns are named)
                    self.assertEqual({**{u["no"].zfill(4): truth[u["no"].zfill(4)] for u in r["unsure"]}, **got}, truth, say)
                    self.assertLess(len(r["unsure"]), len(truth), say)
                self.assertTrue(fmt == "pdf" or not r.get("left"), say)

    def test_random_statements(self):
        """A short-term income statement: every line of every period as the entries give it, each period proven; with a slip in one figure
        its period is no longer."""
        for seed in F.fuzz_seeds("BWA lesen", found=F.FOUND_ACCOUNTING):
            rnd = random.Random(seed)
            before = W.Company(seed, 2025) if rnd.random() < 0.5 else None
            co, month = W.Company(seed, 2026, before=before), rnd.randint(1, 12)
            how = dict(percent=rnd.random() < 0.6, own=rnd.random() < 0.3, negative=rnd.random() < 0.3)
            rows, truth = W.income_statement(co, month, before, **how)
            fmt, book = as_file(rows, rnd)
            r, say = A.read(book, "BWA.x"), "seed %d (%s, %s)" % (seed, fmt, how)
            self.assertEqual((r["kind"], r["to"], r["unsure"]), ("bwa", "2026-%02d" % month, []), say)
            self.assertEqual({(c["from"], c["to"]) for c in r["cols"]}, set(truth), say)
            for i, c in enumerate(r["cols"]):
                self.assertTrue(c["ok"], "%s: %s" % (say, c))
                got = {e["key"]: e["v"][i] for e in r["rows"] if e["key"]}
                self.assertEqual(got, {k: truth[(c["from"], c["to"])][k] for k in got}, say)
                self.assertGreater(len(got), 20, say)
            at = [(i, j) for i, row in enumerate(rows) for j, x in enumerate(row) if x and x[0] == "c" and not (how["percent"] and j % 2 == 0)]
            i, j = rnd.choice(at)
            rows[i][j] = ("c", rows[i][j][1] + rnd.choice([1, -100, 10 ** 6]))
            r = A.read(as_file(rows, rnd)[1], "BWA.x")
            self.assertEqual(sum(1 for c in r["cols"] if not c["ok"]), 1 if month > 1 else len([c for c in r["cols"] if not c["ok"]]) or 1, say)
            self.assertLess(sum(1 for c in r["cols"] if c["ok"]), len(r["cols"]), say)


if __name__ == "__main__":
    unittest.main()
