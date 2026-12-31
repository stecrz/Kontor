"""The list of open items (open_items.py): read from CSV, Excel and the pages of a PDF, sorted by when it is due, held against the trial
balance of the same day -- and what Books makes of several lists. Fixed cases by hand, random ones from accounting_worlds.open_list."""
import os
import random
import re
import shutil
import sys
import tempfile
import time
import unittest
from datetime import date, timedelta
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
__import__("program")  # the program's parts on the path (src/<area>/), also when run alone
import accounting               # noqa: E402
import accounting_files as A    # noqa: E402
import accounting_worlds as W   # noqa: E402
import fixtures as F            # noqa: E402
import open_items as O          # noqa: E402
import table_text as X          # noqa: E402
from test_accounting import as_file, csv   # noqa: E402

TOP = "Offene Posten Debitoren Stand 31.10.2026\n"


def rows_of(r):
    return [(x["who"], x["no"], x["ref"], x["date"], x["due"], x["v"]) for x in r["lines"]]


class Reading(unittest.TestCase):
    def test_by_hand(self):
        r = A.read(csv(TOP + "Konto;Name;Rechnung;Datum;Fällig;Betrag;S/H\n10000;Meier;RE-17;01.10.2026;31.10.26;1.000,00;S\n10001;Huber;4711;1.10.2026;;5,00;H\n;Summe;;;;995,00;S\n"), "x.csv")
        self.assertEqual((r["kind"], r["from"], r["to"], r["asof"], r["who"], r["unsure"], r["checks"]), ("items", "2026-10", "2026-10", "2026-10-31", ["customers"], [], {"sums": 1, "sums_equal": 1, "sums_wrong": []}))
        self.assertEqual(rows_of(r), [("customers", "10000", "RE-17", "2026-10-01", "2026-10-31", 100000), ("customers", "10001", "4711", "2026-10-01", "", -500)])

    def test_the_account_above_and_a_day_within_the_month(self):
        text = ("Offene Posten Kreditoren per 15.11.2026\nKonto;Bezeichnung;Rechnungs-Nr.;Rechnungsdatum;Fälligkeit;Fällig seit Tagen;Betrag Soll;Betrag Haben;Saldo\n70000 Müller KG\n;;A1;01.10.2026;01.11.2026;14;;500,00;-500,00\n"
                ";;A2;02.10.2026;05.12.2026;;100,00;;-400,00\n;Summe 70000;;;;;100,00;500,00;\n70001 Huber\n;;B1;01.10.2026;32.11.2026;;;50,00;\n;Gesamt;;;;;100,00;551,00;\n")
        r = A.read(csv(text), "x.csv")
        self.assertEqual((r["asof"], rows_of(r)), ("2026-11-15", [("suppliers", "70000", "A1", "2026-10-01", "2026-11-01", -50000), ("suppliers", "70000", "A2", "2026-10-02", "2026-12-05", 10000), ("suppliers", "70001", "B1", "2026-10-01", "", -5000)]))
        self.assertTrue(r["lines"][2]["unread"])         # (32.11. is no day: none is made of it)
        self.assertEqual((r["checks"]["sums"], r["checks"]["sums_equal"], [x["label"] for x in r["checks"]["sums_wrong"]]), (2, 1, ["Gesamt"]))

    def test_a_term_of_payment_is_no_day(self):
        r = A.read(csv(TOP + "Konto;Rechnungsnummer;Datum;Zahlungsziel;Offener Betrag\n10000;1;01.10.2026;30;100,00\n10001;2;02.10.2026;14;50,00\n"), "x.csv")
        self.assertEqual([(x["due"], x["v"]) for x in r["lines"]], [("", 10000), ("", 5000)])

    def test_due_before_the_invoice_is_no_day(self):
        r = A.read(csv(TOP + "Konto;Rechnungsnummer;Datum;Fällig;Betrag\n10000;1;01.10.2026;01.09.2026;100,00\n"), "x.csv")
        self.assertEqual([(x["due"], x.get("unread")) for x in r["lines"]], [("", True)])

    def test_the_open_amount_not_the_invoice(self):
        text = "Kreditoren offene Posten 31.10.2026\nLieferant;Rechnungsnummer;Datum;Fällig am;Rechnungsbetrag;Offener Betrag\nMüller;1;1.10.2026;1.11.2026;100,00;50,00\nHuber;2;1.10.2026;1.11.2026;70,00;70,00\n;;;;;120,00\n"
        r = A.read(csv(text), "x.csv")
        self.assertEqual(([(x["name"], x["no"], x["who"], x["v"]) for x in r["lines"]], r["checks"]["sums_equal"]), ([("Müller", "", "suppliers", -5000), ("Huber", "", "suppliers", -7000)], 1))

    def test_what_a_minus_means_is_asked_where_the_list_does_not_say(self):
        """Suppliers with a sign: mostly plain -- owed; mostly negative -- credit, as in a ledger; neither: asked once, and nothing counts until then."""
        text = "Offene Posten Kreditoren 31.10.2026\nKonto;Rechnungsnummer;Datum;Fällig am;Betrag\n70000;1;1.10.2026;1.11.2026;%s\n70001;2;1.10.2026;1.11.2026;%s\n70002;3;1.10.2026;1.11.2026;%s\n"
        for given, want in (("10,00", "20,00", "-5,00"), [-1000, -2000, 500]), (("-10,00", "-20,00", "5,00"), [-1000, -2000, 500]):
            self.assertEqual([x["v"] for x in A.read(csv(text % given), "x.csv")["lines"]], want)
        r = A.read(csv(text % ("10,00", "20,00", "-500,00")), "x.csv")
        self.assertEqual((r["lines"], r["which_side"], {u["why"] for u in r["unsure"]}), ([], True, {"side"}))
        for side, want in ((1, [1000, 2000, -50000]), (-1, [-1000, -2000, 50000])):
            r = A.read(csv(text % ("10,00", "20,00", "-500,00")), "x.csv", fixes={"side": side})
            self.assertEqual(([x["v"] for x in r["lines"]], r.get("which_side"), r["unsure"]), (want, None, []))

    def test_what_nobody_can_read_waits(self):
        text = TOP + "Konto;Rechnungsnummer;Datum;Fällig;Betrag\n10000;1;01.10.2026;05.11.2026;1?0,00\n10001;2;01.10.2026;05.11.2026;50,00\n"
        r = A.read(csv(text), "x.csv")
        self.assertEqual(([u["why"] for u in r["unsure"]], len(r["lines"])), (["figure"], 1))
        src = r["unsure"][0]["src"]
        r = A.read(csv(text), "x.csv", fixes={src: {"v": 10000}})
        self.assertEqual((rows_of(r)[0], r["unsure"][0]["fixed"]), (("customers", "10000", "1", "2026-10-01", "2026-11-05", 10000), "value"))
        r = A.read(csv(text), "x.csv", fixes={src: {"out": True}})
        self.assertEqual((len(r["lines"]), r["unsure"][0]["fixed"]), (1, "out"))
        unsaid = "Offene Posten 31.10.2026\nKonto;Rechnungsnummer;Datum;Fällig;Betrag\n120;1;01.10.2026;05.11.2026;10,00\n"          # (whose is account 120?)
        r = A.read(csv(unsaid), "x.csv")
        self.assertEqual(([u["why"] for u in r["unsure"]], r["lines"]), (["account"], []))
        r = A.read(csv(unsaid), "x.csv", fixes={r["unsure"][0]["src"]: {"v": -1000, "no": "70120"}})
        self.assertEqual([(x["who"], x["no"], x["v"]) for x in r["lines"]], [("suppliers", "70120", -1000)])

    def test_a_scan_counts_only_where_its_sums_prove_it(self):
        text = TOP + "Konto;Rechnungsnummer;Datum;Fällig;Betrag\n10000;1;01.10.2026;05.11.2026;10,00\n10001;2;01.10.2026;05.11.2026;50,00\n%s"
        for last, lines, open_ in ((";Summe;;;60,00\n", 2, 0), (";Summe per;31.10.2026;;60,00\n", 2, 0), (";Zwischensumme zum;31.10.2026;;60,00\n", 2, 0), (";Gesamt per 31.10.2026;;31.10.2026;60,00\n", 2, 0),
                                   *((";%s;31.10.2026;;60,00\n" % t, 2, 0) for t in ("Summe", "Summen per", "Summe Debitoren per", "Gesamtsaldo per", "Offene Posten per", "Summe offen per")), ("", 0, 2)):          # (a total's day makes no item of it)
            r = A.read(dict(csv(text % last), scan=True), "x.pdf")
            self.assertEqual((len(r["lines"]), [u["why"] for u in r["unsure"]]), (lines, ["scan"] * open_))

    def test_what_he_owed_before_is_an_item_of_his(self):
        # "Saldo vom 31.12." below a customer's name: carried on, open; the same words below his items, coming to them: their sum
        head = TOP + "Konto;Rechnungsnummer;Datum;Fällig;Betrag\n10000 Muster AG;;;;\n"
        for lines, want, sums in ((";Saldo vom 31.12.2025;01.01.2026;05.11.2026;500,00\n;R-2;01.10.2026;05.11.2026;50,00\n10001 Huber;;;;\n;R-3;01.10.2026;05.11.2026;70,00\n", [50000, 5000, 7000], 0),
                                  (";R-1;01.10.2026;05.11.2026;500,00\n;R-2;01.10.2026;05.11.2026;50,00\n;Saldo per 31.10.2026;31.10.2026;;550,00\n", [50000, 5000], 1)):
            r = A.read(csv(head + lines), "x.csv")
            self.assertEqual(([x["v"] for x in r["lines"]], r["checks"]["sums_equal"], r["checks"]["sums_wrong"]), (want, sums, []))

    def test_two_sheets_and_a_page_without_headings(self):
        head = [[("t", h) for h in ("Konto", "Name", "Rechnung", "Datum", "Fällig", "Betrag")]]
        line = lambda no, v: [("a", no), ("t", "Konto"), ("t", "R-%s" % no), ("t", "01.10.2026"), ("t", "31.10.2026"), ("c", v)]
        book = X.read_xlsx(W.as_workbook([("Debitoren", [[("t", "OPOS-Liste Stand 31.10.2026")]] + head + [line("10000", 500)], None), ("Kreditoren", head + [line("70000", 700)], None)]))
        self.assertEqual([(x["who"], x["v"]) for x in A.read(book, "x.xlsx")["lines"]], [("customers", 500), ("suppliers", -700)])
        book = X.read_xlsx(W.as_workbook([("S1", [[("t", "OPOS-Liste Debitoren Stand 31.10.2026")]] + head + [line("10000", 500)], None), ("S2", [line("10001", 700)], None), ("S3", [line("10002", 900)[2:]], None)]))
        r = A.read(book, "x.xlsx")
        self.assertEqual(([x["v"] for x in r["lines"]], [u["why"] for u in r["unsure"]]), ([500, 700], ["columns"]))
        # as many columns, but others (the account in two, no invoice's day): where the first page has the day stands none -- asked, never read a column off
        own = [("a", "10000"), ("t", "Konto"), ("t", "01.10.2026"), ("t", "31.10.2026"), ("c", 500)]
        for page, lines, why in (([("a", "10003"), ("t", "Konto"), ("t", "R-10003"), ("t", "01.10.2026"), ("c", 900)], [(500, "2026-10-31")], ["columns"]),
                                 ([("a", "10003"), ("t", "Konto"), ("t", "02.10.2026"), ("t", "30.10.2026"), ("c", 900)], [(500, "2026-10-31"), (900, "2026-10-30")], []),
                                 # (debits and credits of the last page apart, no day due: a figure stands where the first page has that day)
                                 ([("a", "10003"), ("t", "Konto"), ("t", "02.10.2026"), ("c", 700), ("c", 900)], [(500, "2026-10-31")], ["columns"])):
            book = X.read_xlsx(W.as_workbook([("S1", [[("t", "OPOS-Liste Debitoren Stand 31.10.2026")], [("t", h) for h in ("Konto", "Name", "Datum", "Fällig", "Betrag")], own], None), ("S2", [page], None)]))
            r = A.read(book, "x.xlsx")
            self.assertEqual(([(x["v"], x["due"]) for x in r["lines"]], [u["why"] for u in r["unsure"]]), (lines, why))

    def test_a_balance_so_far_with_an_amount_not_read(self):
        """The first amount and the day run into one: the balance beside it is still the sum so far -- the line waits, the next counts its own."""
        text = TOP + "Konto;Rechnungsnummer;Datum;Betrag;Saldo\n10000;1;01.10.2026;%s;300,00\n10000;2;02.10.2026;50,00;350,00\n"
        for first, lines, why in (("300,00", [30000, 5000], []), ("20.12.2026 300,00", [5000], ["figure"])):
            r = A.read(csv(text % first), "x.csv")
            self.assertEqual(([x["v"] for x in r["lines"]], [u["why"] for u in r["unsure"]]), (lines, why))

    def test_a_balance_so_far_on_a_page_of_one_line(self):
        """What the first page shows of the balance holds for a second one of a single line, with its heading again or without."""
        head = [("t", h) for h in ("Konto", "Name", "Rechnung", "Datum", "Betrag", "Saldo")]
        line = lambda ref, v, so_far: [("a", "10000"), ("t", "Meier"), ("t", ref), ("t", "01.10.2026"), ("c", v), ("c", so_far)]
        for again in ([], [head]):
            book = X.read_xlsx(W.as_workbook([("S1", [[("t", "OPOS-Liste Debitoren Stand 31.10.2026")], head, line("R-1", 500, 500), line("R-2", 300, 800)], None), ("S2", again + [line("R-3", 100, 900)], None)]))
            self.assertEqual([x["v"] for x in A.read(book, "x.xlsx")["lines"]], [500, 300, 100])
        # two headings run into one: the amounts under it are found by the balance beside them, on the page of one line too -- no balance counts as an item
        head[4] = ("t", "Fälligkeit Betrag")
        for again in ([], [head]):
            book = X.read_xlsx(W.as_workbook([("S1", [[("t", "OPOS-Liste Debitoren Stand 31.10.2026")], head, line("R-1", 500, 500), line("R-2", 300, 800)], None), ("S2", again + [line("R-3", 100, 900)], None)]))
            self.assertEqual([x["v"] for x in A.read(book, "x.xlsx")["lines"]], [500, 300, 100])

    def test_the_day(self):
        for title, name, want in (("OPOS-Liste Stand 15.11.2026", "x.csv", "2026-11-15"), ("OPOS-Liste Oktober 2026", "x.csv", "2026-10-31"), ("OPOS-Liste", "OPOS 02-2028.csv", "2028-02-29"), ("OPOS-Liste", "x.csv", ""),
                                  ("OPOS-Liste gedruckt am 03.11.2026", "x.csv", "")):
            r = A.read(csv(title + "\nKonto;Rechnungsnummer;Datum;Fällig;Betrag\n10000;1;01.10.2026;05.11.2026;10,00\n"), name)
            self.assertEqual((r["asof"], r["to"]), (want, want[:7]), title)

    def test_what_was_paid_of_it_is_not_guessed(self):
        """An invoice's amount beside a column "Bezahlt": what of it is open nobody says -- that line waits; without a payment it counts.
        With a column of what is open the one paid does not matter."""
        head = "Konto;Rechnungsnummer;Datum;Fällig;Rechnungsbetrag;Bezahlt\n"
        line = "10000;1;01.10.2026;05.11.2026;100,00;%s\n10001;2;01.10.2026;05.11.2026;50,00;\n"
        for paid in ("40,00", "ja", "12.10.2026"):
            r = A.read(csv(TOP + head + line % paid), "x.csv")
            self.assertEqual(([x["no"] for x in r["lines"]], [(u["why"], u["no"]) for u in r["unsure"]]), (["10001"], [("paid", "10000")]), paid)
        for paid in ("", "0,00", "nein", "-", "offen"):
            r = A.read(csv(TOP + head + line % paid), "x.csv")
            self.assertEqual(([x["v"] for x in r["lines"]], r["unsure"]), ([10000, 5000], []), paid)
        r = A.read(csv(TOP + "Konto;Rechnungsnummer;Datum;Fällig;Rechnungsbetrag;Bezahlt;Offen\n10000;1;01.10.2026;05.11.2026;100,00;40,00;60,00\n"), "x.csv")
        self.assertEqual(([x["v"] for x in r["lines"]], r["unsure"]), ([6000], []))
        # English: "Payment due" is the day it is due, "Payment method" says nothing of it; "Payment date" and "Payment" do
        for word, cell, want in (("Payment due date", "31.10.2026", ([100000, 50000], 0)), ("Payment due", "31.10.2026", ([100000, 50000], 0)), ("Payment method", "SEPA", ([100000, 50000], 0)),
                                 ("Payment terms", "30 days", ([100000, 50000], 0)), ("Payment date", "31.10.2026", ([], 2)), ("Payments", "400.00", ([], 2))):
            r = A.read(csv(TOP + "Account;Name;Invoice no.;Invoice date;%s;Amount\n10000;Muster KG;1;01.10.2026;%s;1.000,00\n10001;Beispiel KG;2;01.10.2026;%s;500,00\n" % (word, cell, cell)), "x.csv")
            self.assertEqual(([x["v"] for x in r["lines"]], len([u for u in r["unsure"] if u["why"] == "paid"])), want, word)
            if "due" in word:
                self.assertEqual({x["due"] for x in r["lines"]}, {"2026-10-31"}, word)

    def test_a_list_too_long_is_refused_whole(self):
        rows = "".join("10000;%d;01.10.2026;05.11.2026;1,00\n" % i for i in range(1, 41))
        text = TOP + "Konto;Rechnungsnummer;Datum;Fällig;Betrag\n" + rows
        with mock.patch.object(A, "MAX_LINES", 40):
            self.assertEqual(len(A.read(csv(text), "x.csv")["lines"]), 40)
            with self.assertRaises(X.Unreadable):
                A.read(csv(text + "10000;41;01.10.2026;05.11.2026;1,00\n"), "x.csv")

    def test_a_long_text_costs_no_time(self):
        """Thousands of lines of text without a figure above the list: each looked at once, not all of them again with every line."""
        t = time.monotonic()
        r = A.read(csv(TOP + "".join("Hinweis %s\n" % ("Text ohne Zahl " * 40) for _ in range(3000)) + "Konto;Rechnungsnummer;Datum;Fällig;Betrag\n10000;1;01.10.2026;05.11.2026;1,00\n"), "x.csv")
        self.assertEqual([x["v"] for x in r["lines"]], [100]); self.assertLess(time.monotonic() - t, 15)

    def test_random_lists(self):
        """However it is written: every item as it is, or named as not read -- never another amount, day or side; the list's own sums are its items'."""
        for seed in F.fuzz_seeds("Offene Posten lesen", found=F.FOUND_ACCOUNTING):
            rnd = random.Random("open %d" % seed)
            rows, truth, what = W.open_list(rnd)
            fmt, book = as_file(rows, rnd)
            r, say = A.read(book, "OPOS.x"), "seed %d (%s) %s" % (seed, fmt, what)
            if fmt == "pdf" and r["empty"]:                  # (no heading left to tell the columns by: the whole file is said to be not read, nothing of it counts -- its day neither)
                self.assertEqual((r["kind"], r["lines"], r["unsure"]), ("items", [], []), say)
                continue
            self.assertEqual((r["kind"], r["asof"]), ("items", "2026-10-31"), say)
            plain = ", plain" in what and what.startswith("suppliers")
            if ", signed" in what or ", plain" in what:          # (a column with a sign alone: asked where its figures do not tell, never guessed)
                shown = {w: [-t[5] if plain else t[5] for t in truth if t[0] == w] for w in O.WHO}
                way = {w: (sum(1 if v > 0 else -1 for v in vs), sum(vs)) for w, vs in shown.items() if vs}
                tells = {w: not (n < 0 and total < 0) if w == "customers" else n < 0 and total < 0 or n > 0 and total > 0 and not what.startswith("both") for w, (n, total) in way.items()}
                if fmt != "pdf" and not (", running" in what and self.could_be_left(truth)):          # (there some are asked for themselves: the others alone may tell)
                    self.assertEqual(bool(r.get("which_side")), not all(tells.values()), say)
                if r.get("which_side"):
                    r = A.read(book, "OPOS.x", fixes={"side": -1 if plain else 1})
                    self.assertFalse(r.get("which_side"), say)
                elif what.startswith("suppliers") and all((v < 0) == plain for v in way["suppliers"]):          # (mostly credits: a plain one looks like a ledger's, whose minus is what is owed, and the other way round)
                    truth = [t[:5] + (-t[5],) for t in truth]
            for x in r["lines"]:                         # (the page of a PDF may run two headings into one: a day, a number is then missing, never wrong)
                same = [t for t in truth if (t[0], t[5]) == (x["who"], x["v"]) and x["no"] in (t[1], "") and (x["ref"] == t[2] or fmt == "pdf") and x["date"] in (t[3], "") and x["due"] in (t[4], "")]
                self.assertTrue(same, "%s: %s" % (say, x))
            if ", running" in what and self.could_be_left(truth) and r["unsure"]:          # (each sum so far might as well be what is left of its line, and no total of the balance says: asked, where the two differ)
                self.assertEqual({u["why"] for u in r["unsure"]} - {"side"}, {"figure"}, say)
                self.assertEqual(len(r["lines"]) + len(r["unsure"]), len(truth), say)
                self.assertEqual({abs(x["v"]) for x in r["lines"]} - {abs(x[5]) for x in truth}, set(), say)
            elif fmt != "pdf":
                self.assertEqual((sorted(rows_of(r)), r["unsure"], r["checks"]["sums_wrong"]), (sorted(truth), [], []), say)
            elif r["lines"]:
                self.assertGreaterEqual(len(r["lines"]) + len(r["unsure"]), len(truth), say)
            self.paid(random.Random("paid %d" % seed), say)
            self.run_together(random.Random("run together %d" % seed), say)
            self.so_far(random.Random("so far %d" % seed), say)
            self.beside_a_balance(random.Random("beside %d" % seed), say)
            self.what_is_left(random.Random("left %d" % seed), say)
            self.pages_of_what_is_left(random.Random("pages %d" % seed), say)

    def run_together(self, rnd, say, words=None, cut=None):
        """A page that writes the amount into one column with what stands beside it (the heading and the figures of a line: "Fälligkeitsdatum
        Betrag", "08.07.2026 30.904,21"), a balance beside them that is the sum so far: a line counts with its own amount or waits -- never
        with the balance."""
        heads = words or [rnd.choice(x) for x in (["Konto", "Kreditor"], ["Bezeichnung", "Name"], ["Rechnung", "Rechnungsnummer", "Beleg-Nr."], ["Rechnungsdatum", "Belegdatum", "Datum"],
                                                  ["Fällig", "Fälligkeitsdatum", "Zahlbar bis"], ["Betrag", "Betrag EUR", "Rechnungsbetrag"], ["Saldo"])]
        lo, hi = cut or rnd.choice([(a, b) for a in range(1, 6) for b in range(5, 6) if a < b])          # (the columns run into one, the amount among them)
        lines, want, de = [heads], {}, lambda c: ("-" if c < 0 else "") + "%d,%02d" % divmod(abs(c), 100)
        for k in range(rnd.randint(1, 4)):
            so_far, no = 0, "%d" % (70000 + k)
            for i in range(rnd.randint(1, 4)):
                v = rnd.choice([1, -1]) * rnd.randint(1000, 9000000)
                so_far, ref = so_far + v, "R-%s-%d" % (no, i + 1)
                want[ref] = v
                lines.append([no, "Muster %d KG" % k, ref, "01.07.2026", rnd.choice(["05.08.2026", ""]), de(v), de(so_far)])
        text = "\n".join(";".join(x[:lo] + [" ".join(t for t in x[lo:hi + 1] if t)] + x[hi + 1:]) for x in lines) + "\n"
        book = csv("Beispiel GmbH\nOffene Posten Kreditoren Stand 31.10.2026\n" + text)
        r = A.read(book, "x.csv")
        if r["kind"] != "items" or r["empty"]:
            return
        unread, read = [u for u in r["unsure"] if u["why"] == "figure"], [want[x["ref"]] for x in r["lines"] if x["ref"] in want]
        if unread and len(unread) >= abs(sum(1 if v > 0 else -1 for v in read)):
            self.assertEqual(r["lines"], [], (say, text))          # (which way a minus is meant, the few that could be read do not tell: asked)
        r = A.read(book, "x.csv", fixes={"side": 1})
        left = dict(want)
        for x in r["lines"]:
            ref = next((k for k, v in left.items() if (k == x["ref"] or k in x["ref"] or not x["ref"] or lo <= 2) and k[2:7] == x["no"] and v == x["v"]), None)
            self.assertIsNotNone(ref, (say, x, text))
            del left[ref]
        self.assertGreaterEqual(len(r["unsure"]), len(left), (say, text))

    def so_far(self, rnd, say):
        """A balance that is the sum so far of each customer, oldest or newest first, whatever it is called: every item with its own amount."""
        de = lambda c: "%d,%02d" % divmod(c, 100)
        newest, by_account, off, named = rnd.random() < 0.5, [], rnd.random() < 0.3, rnd.choice(["Muster", "Gesamtschule Musterstadt", "Total Bau GmbH", "Zwischenraum GmbH", "Summerer KG"])
        for k in range(rnd.randint(1, 4)):
            total, mine = 0, []
            for i in range(rnd.randint(2, 6)):
                v = rnd.randint(100, 900000)
                part = rnd.randint(1, v - 1) if off and rnd.random() < 0.4 else 0          # (paid, in a column of its own: no part of the sum any more)
                total += v - part
                mine.append(("%d" % (10000 + k), "%s%d-%d" % (rnd.choice(["R", "Gesamtrechnung "]), k, i), v, total, part))
            by_account.append(mine[::-1] if newest else mine)
        rows = [x for mine in by_account for x in mine]
        head = "Konto;Name;Rechnung;Datum;Fällig;%s;%s%s\n" % (rnd.choice(["Betrag", "Rechnungsbetrag"]), "Gezahlt;" if off else "", rnd.choice(["Saldo", "Offener Saldo", "Saldo EUR"]))
        lines = ["%s;%s;%s;01.10.2026;05.11.2026;%s;%s%s\n" % (no, named, ref, de(v), "%s;" % (de(part) if part else "") if off else "", de(s)) for no, ref, v, s, part in rows]
        r = A.read(csv(TOP + head + "".join(lines)), "x.csv")
        self.assertEqual([(x["no"], x["ref"], x["v"]) for x in r["lines"]], [x[:3] for x in rows if not x[4]], (say, head, lines))
        self.assertEqual(len(r["unsure"]), sum(1 for x in rows if x[4]), (say, head, lines))

    def pages_of_what_is_left(self, rnd, say):
        """What is left of each invoice, the heading once more on every page: one page alone may look like a sum so far -- no other page is
        read by it, and nothing wrongly without asking."""
        de, head = lambda c: ("-" if c < 0 else "") + "%d,%02d" % divmod(abs(c), 100), "Konto;Rechnung;Datum;Fällig;Betrag;Saldo\n"
        text, left, sheets = "", {}, []
        for page in range(rnd.randint(2, 3)):
            mine = []
            for i in range(rnd.randint(1, 3)):
                v = rnd.randint(1, 20) * 1000
                credit = rnd.random() < 0.25
                rest = -v if credit else rnd.choice([v, rnd.randint(1, v // 1000) * 1000])
                left["%d-%d" % (page, i)] = rest
                mine.append(["%d" % (10000 + 10 * page + i), "%d-%d" % (page, i), "01.10.2026", "05.11.2026", -v if credit else v, rest])
            sheets.append(mine)
        # a list that adds up wherever it is read is not told from a sum so far by anybody
        rows = [x for mine in sheets for x in mine]
        if any(all(a[5] + b[4] == b[5] for a, b in zip(way, way[1:])) and len(way) > 1 and not all(abs(x[5]) <= abs(x[4]) and (x[4] > 0) == (x[5] > 0) for x in way) for mine in sheets for way in (mine, mine[::-1])):
            return
        text = "".join(head + "".join(";".join((*x[:4], de(x[4]), de(x[5]))) + "\n" for x in mine) for mine in sheets)
        r = A.read(csv(TOP + text), "x.csv")
        for x in r["lines"]:
            self.assertEqual(x["v"], left[x["ref"]], (say, text))
        self.assertEqual(len(r["lines"]) + len(r["unsure"]), len(rows), (say, text))

    @staticmethod
    def could_be_left(truth):
        """Whether every sum so far of these items is no more than its item, with its sign -- and one of them less."""
        so_far, less = {}, False
        for who, no, _, _, _, v in truth:
            s = so_far[(who, no)] = so_far.get((who, no), 0) + v
            if not s or (s > 0) != (v > 0) or abs(s) > abs(v):
                return False
            less = less or s != v
        return less

    def what_is_left(self, rnd, say):
        """Round invoices and credits, each with what is left of it: by chance the balances add up from one line to the next -- never read
        as the sum so far without asking."""
        de = lambda c: ("-" if c < 0 else "") + "%d,%02d" % divmod(abs(c), 100)
        rows, one = [], rnd.random() < 0.4
        for i in range(rnd.randint(2, 9)):
            v = rnd.randint(1, 20) * 5000
            rows.append(("%d" % (10000 if one else 10000 + i), "R%d" % i, -v, -v) if rnd.random() < 0.25 else ("%d" % (10000 if one else 10000 + i), "R%d" % i, v, rnd.choice([v, rnd.randint(1, v // 5000) * 5000])))
        text = "Konto;Rechnung;Datum;Fällig;Betrag;%s\n" % rnd.choice(["Saldo", "Offener Saldo"]) + "".join("%s;%s;01.10.2026;05.11.2026;%s;%s\n" % (no, ref, de(v), de(left)) for no, ref, v, left in rows)
        r = A.read(csv(TOP + text), "x.csv")
        want = [(no, ref, left) for no, ref, _, left in rows]
        got = [(x["no"], x["ref"], x["v"]) for x in r["lines"]]
        sure = [(no, ref, left) for no, ref, v, left in rows if v == left]          # (either way the same: not asked)
        self.assertTrue(got == want and not r["unsure"] or not got and len(r["unsure"]) == len(rows) or got == sure and len(r["unsure"]) == len(rows) - len(sure), (say, text, got))

    def test_a_fee_that_adds_up_by_chance_is_no_amount(self):
        """A reminder's fee, a discount, a number of days, just what the next balance is more: the balance is still each item's own. A
        column of amounts under a name that says nothing, in every line and adding up, is still the amount."""
        for said, cells in (("Mahnbetrag", ("", "keine", "5,00", "keine")), ("Mahnbetrag", ("5,00",) * 4), ("Skontobetrag", ("2,00", "", "5,00", "3,50")), ("Mahngebühr", ("", "", "5,00", "")),
                            ("Tage überfällig", ("", "3", "5", "")), ("Betrag Belegwährung", ("80,00 CHF", "", "5,00", ""))):
            for turned in (False, True):
                rows = [(10000, "8637,35"), (10001, "6580,02"), (10002, "6585,02"), (10003, "4747,48")]
                lines = ["%d;R%d;01.10.2026;05.11.2026;%s;%s\n" % (no, no, x, v) for (no, v), x in zip(rows, cells)]
                r = A.read(csv(TOP + "Konto;Rechnung;Datum;Fällig;%s;Saldo\n" % said + "".join(lines[::-1] if turned else lines)), "x.csv")
                self.assertEqual((sorted((int(x["no"]), x["v"]) for x in r["lines"]), r["unsure"]), ([(no, int(v.replace(",", ""))) for no, v in rows], []), (said, cells, turned))
        r = A.read(csv(TOP + "Konto;Rechnung;Datum;Fällig;Summe EUR;Saldo\n10001;R1;01.10.2026;05.11.2026;80,00;80,00\n10001;R2;01.10.2026;05.11.2026;5,00;85,00\n10001;R3;02.10.2026;05.11.2026;20,00;105,00\n"), "x.csv")
        self.assertEqual(([x["v"] for x in r["lines"]], r["unsure"]), ([8000, 500, 2000], []))

    def test_left_or_so_far(self):
        """The third invoice says each balance is the line's own; where both could be, it is asked."""
        head = TOP + "Konto;Rechnung;Datum;Fällig;Betrag;Offener Saldo\n"
        g, r1, r2 = "10000;G1;01.10.2026;05.11.2026;-20,00;-20,00\n", "10001;R1;01.10.2026;05.11.2026;100,00;80,00\n", "10002;R2;01.10.2026;05.11.2026;70,00;30,00\n"
        r = A.read(csv(head + g + r1 + r2), "x.csv")
        self.assertEqual(([x["v"] for x in r["lines"]], r["unsure"]), ([-2000, 8000, 3000], []))
        r = A.read(csv(head + g + r1), "x.csv")
        self.assertEqual(([x["v"] for x in r["lines"]], [u["why"] for u in r["unsure"]]), ([-2000], ["figure"]))
        for total, lines in ((";Gesamt;;;80,00;\n", [-2000]), (";Gesamt;;;80,00;60,00\n", [-2000, 8000]), (";Gesamt;;;80,00;80,00\n", [-2000, 10000])):          # (only a total of the balance says it)
            self.assertEqual([x["v"] for x in A.read(csv(head + g + r1 + total), "x.csv")["lines"]], lines, total)

    def test_a_page_that_could_be_either_says_nothing_of_another(self):
        head = "Konto;Rechnung;Datum;Fällig;Betrag;Saldo\n"
        page = lambda *rows: head + "".join("%d;%s;01.10.2026;05.11.2026;%d,00;%d,00\n" % x for x in rows)
        r = A.read(csv(TOP + page((10001, "A1", 50, 50), (10002, "G1", -20, -20), (10003, "A2", 100, 80)) + page((10004, "B1", 70, 30), (10005, "B2", 60, 20), (10006, "B3", 90, 90))), "x.csv")
        self.assertEqual(([(x["ref"], x["v"]) for x in r["lines"]], [u["no"] for u in r["unsure"]]), ([("A1", 5000), ("G1", -2000), ("B1", 3000), ("B2", 2000), ("B3", 9000)], ["10003"]))

    def beside_a_balance(self, rnd, say):
        """Each item's own balance beside a figure that is not its amount (a discount, a reminder's fee, another currency): the balance is
        what is open, whatever stands there. Beside its amount: what is left of it -- more than that cannot be its own, and waits."""
        de = lambda c: "%d,%02d" % divmod(c, 100)
        said, cells = rnd.choice([("Skontobetrag", ["2 %", "", "2,00", "3,50"]), ("Skontobetrag / bis", ["2,00 bis 10.11.2026", ""]), ("Mahnbetrag", ["keine", "5,00", ""]),
                                  ("Betrag Belegwährung", ["100,00 USD", "80,00 CHF"])])
        rows = [("%d" % (10000 + i), rnd.randint(20000, 900000)) for i in range(rnd.randint(1, 6))]
        stands = [rnd.choice(cells) for _ in rows]
        chance = random.Random(repr(("chance", rows)))          # (a stream of its own: the other cases stay as they were)
        if len(rows) > 1 and chance.random() < 0.5:          # (by chance one balance is just that figure more than its neighbour's: a night of 3.18.481)
            i, j = chance.choice([(k, k + 1) for k in range(len(rows) - 1)] + [(k + 1, k) for k in range(len(rows) - 1)])
            m = re.match(r"(\d+),(\d\d)", stands[j])
            if m:
                rows[j] = (rows[j][0], rows[i][1] + int(m.group(1) + m.group(2)))
        text = "Konto;Rechnung;Datum;Fällig;%s;Saldo\n" % said + "".join("%s;R%s;01.10.2026;05.11.2026;%s;%s\n" % (no, no, x, de(v)) for (no, v), x in zip(rows, stands))
        r = A.read(csv(TOP + text), "x.csv")
        self.assertEqual(([(x["no"], x["v"]) for x in r["lines"]], r["unsure"]), (rows, []), (say, text))
        text, want, wait = "Konto;Rechnung;Datum;Fällig;Rechnungsbetrag;Saldo\n", [], []
        for no, v in rows:
            left = rnd.choice([v, rnd.randint(1, v), v + rnd.randint(1, 90000)])
            text += "%s;R%s;01.10.2026;05.11.2026;%s;%s\n" % (no, no, de(v), de(left))
            (want if left <= v else wait).append((no, left))
        r = A.read(csv(TOP + text), "x.csv")
        if [x["v"] for x in r["lines"]] != [v for _, v in rows]:          # (by chance each the sum so far)
            self.assertEqual(([(x["no"], x["v"]) for x in r["lines"]], [u["no"] for u in r["unsure"]]), (want, [no for no, _ in wait]), (say, text))

    def test_the_amount_run_into_the_column_beside_it(self):
        """Every way the amount can share a column with what stands before it, however the headings are called."""
        for lo in range(1, 5):
            for due in ("Fällig", "Fälligkeitsdatum", "Zahlbar bis"):
                for day_, ref in (("Rechnungsdatum", "Rechnung"), ("Datum", "Beleg-Nr.")):
                    for amount in ("Betrag", "Betrag EUR"):
                        for n in range(12):
                            self.run_together(random.Random("%d %s %s %d" % (lo, due, day_, n)), n, ["Konto", "Bezeichnung", ref, day_, due, amount, "Saldo"], (lo, 5))

    def paid(self, rnd, say):
        """The invoices with what was paid of them beside: who paid something waits, all others count whole -- with what is open named, that."""
        said, text, want, wait = rnd.choice(["Bezahlt", "bezahlter Betrag", "Teilzahlung", "Gezahlt am", "Zahlungseingang"]), "", [], []
        opened = rnd.random() < 0.3
        for i in range(rnd.randint(1, 8)):
            v, off = rnd.randint(1000, 900000), rnd.random() < 0.4
            part = rnd.randint(1, v - 1) if off else 0
            de = lambda c: ("%d,%02d" % divmod(c, 100))
            text += "%d;%d;01.10.2026;05.11.2026;%s;%s%s\n" % (10000 + i, i + 1, de(v), (rnd.choice([de(part), de(part), "12.10.2026", "ja"]) if off else rnd.choice(["", "0,00", "-", "nein"])), ";" + de(v - part) if opened else "")
            (wait if off and not opened else want).append(("%d" % (10000 + i), v - part if opened else v))
        r = A.read(csv(TOP + "Konto;Rechnungsnummer;Datum;Fällig;Rechnungsbetrag;%s%s\n" % (said, ";Offen" if opened else "") + text), "x.csv")
        self.assertEqual(([(x["no"], x["v"]) for x in r["lines"]], [(u["no"], u["why"]) for u in r["unsure"]]), (want, [(no, "paid") for no, _ in wait]), (say, text))


class Due(unittest.TestCase):
    def test_when(self):
        got = {d: O.bucket(d, "2026-10-31") for d in ("2026-12-01", "2026-11-30", "2026-10-31", "2026-10-30", "2026-10-01", "2026-09-30", "2026-09-01", "2026-08-31", "2026-08-02", "2026-08-01", "")}
        self.assertEqual(list(got.values()), ["later", "soon", "soon", "o30", "o30", "o60", "o60", "o90", "o90", "older", "none"])

    def test_random_ages(self):
        """The parts add up to the sum, the customers to all of them, and each item is where its day says."""
        for seed in F.fuzz_seeds("Fälligkeiten", found=F.FOUND_ACCOUNTING):
            rnd = random.Random("due %d" % seed)
            lines = [{"who": w, "no": rnd.choice(["10000", "10007", ""]) if w == "customers" else "70000", "name": rnd.choice("AB"), "ref": str(i), "date": "", "v": (1 if w == "customers" else -1) * rnd.randint(-10 ** 6, 10 ** 7),
                      "due": rnd.choice(["", (date(2026, 10, 31) - timedelta(days=rnd.randint(-90, 200))).isoformat()])} for i in range(rnd.randint(0, 30)) for w in [rnd.choice(O.WHO)]]
            for w, sign in zip(O.WHO, (1, -1)):
                a = O.aged(lines, w, "2026-10-31")
                want = sum(sign * x["v"] for x in lines if x["who"] == w)
                self.assertEqual((a["sum"], sum(a["buckets"].values()), sum(p["sum"] for p in a["people"])), (want,) * 3, seed)
                late = sum(sign * x["v"] for x in lines if x["who"] == w and x["due"] and x["due"] < "2026-10-31")
                self.assertEqual((a["overdue"], sum(p["overdue"] for p in a["people"])), (late, late), seed)
                self.assertEqual(sum(len(p["items"]) for p in a["people"]), sum(1 for x in lines if x["who"] == w), seed)

    def test_against_the_trial_balance(self):
        line = lambda no, v, w="customers", name="Meier": {"who": w, "no": no, "name": name, "v": v}
        susa = {"personal": [{"no": "10000", "name": "Meier", "b": 500}, {"no": "10001", "name": "Huber", "b": 200}, {"no": "70000", "name": "Kohl", "b": -300}]}
        got = O.against([line("10000", 500), line("10002", 50)], "customers", susa, 700)
        self.assertEqual((got["of"], got["items"], got["books"], got["by"], [(d["no"], d["items"], d["books"]) for d in got["diffs"]]), ("people", 550, 700, -150, [("10001", 0, 200), ("10002", 50, 0)]))
        got = O.against([line("70000", -300, "suppliers")], "suppliers", susa, None)
        self.assertEqual((got["items"], got["books"], got["by"], got["diffs"]), (300, 300, 0, []))
        self.assertEqual(O.against([line("", 650)], "customers", susa, 700)["diffs"], [])          # (names alone: only the sum)
        self.assertEqual(O.against([line("10000", 600)], "customers", {}, 700), {"of": "account", "items": 600, "books": 700, "by": -100, "diffs": []})
        self.assertIsNone(O.against([line("10000", 600)], "customers", {}, None))


class InBooks(unittest.TestCase):
    def setUp(self):
        d = tempfile.mkdtemp(prefix="kontor-open-")
        self.addCleanup(shutil.rmtree, d, ignore_errors=True)
        self.books = accounting.Books(F.new_store(d), lambda data: {})

    HEAD = "%s\nKonto;Name;Rechnung;Datum;Fällig;Betrag\n"

    def put(self, title, *lines, name="OPOS.csv"):
        data = (self.HEAD % title + "".join("%s;Konto;%s;01.10.2026;%s;%s\n" % x for x in lines)).encode()
        return self.books.add("a", name, data)["id"]

    def test_which_list_counts(self):
        """Customers and suppliers in one list or in two; of one day the last loaded, else the newest; a list of a later month is not shown for an earlier one."""
        both = self.put("OPOS-Liste Stand 31.10.2026", ("10000", "1", "05.11.2026", "10,00"), ("70000", "2", "05.10.2026", "-7,00"))
        self.assertEqual({w: x["id"] for w, x in self.books.items("a").items()}, {"customers": both, "suppliers": both})
        more = self.put("Offene Posten Debitoren Stand 31.10.2026", ("10000", "1", "05.11.2026", "12,00"))
        got = self.books.items("a")
        self.assertEqual(({w: (x["id"], x["sum"]) for w, x in got.items()}), {"customers": (more, 1200), "suppliers": (both, 700)})
        self.assertEqual((got["suppliers"]["overdue"], got["customers"]["buckets"]["soon"], got["customers"]["against"]), (700, 1200, None))
        self.assertFalse(any("replaced" in e for e in self.books.listing()))
        last = self.put("Offene Posten Kreditoren Stand 31.10.2026", ("70000", "2", "05.10.2026", "8,00"))
        self.assertEqual({e["id"]: e["replaced"] for e in self.books.listing() if "replaced" in e}, {both: more})
        self.put("Offene Posten Debitoren Stand 30.11.2026", ("10000", "1", "05.11.2026", "99,00"))
        self.assertEqual([self.books.items("a", to)["customers"]["sum"] for to in ("", "2026-11", "2026-10")], [9900, 9900, 1200])
        self.assertEqual((self.books.items("a", "2026-09"), self.books.items("b")), ({}, {}))
        self.books.change(last, hi="2026-08")            # (the user says it is of another month: its last day)
        self.assertEqual((self.books.items("a", "2026-08")["suppliers"]["asof"], self.books.items("a")["suppliers"]["id"]), ("2026-08-31", both))

    def test_random_books_held_against_the_trial_balance(self):
        """Random companies with customers and suppliers: the items made from their balances agree to the cent, and one cent more is found at its account."""
        for seed in F.fuzz_seeds("Offene Posten gegen SuSa", found=F.FOUND_ACCOUNTING):
            with tempfile.TemporaryDirectory(prefix="kontor-open-") as d:          # (a store of its own: Kontor keeps 2000 files at most)
                self.held(seed, accounting.Books(F.new_store(d), lambda data: {}))

    def held(self, seed, books):
        rnd = random.Random("held %d" % seed)
        rows, truth = W.trial_balance(W.Company(seed), 10, rnd, personal=True, bal="marked", opening="marked")
        people = {no: v for no, v in truth.items() if len(no) == 5 and v}
        if not people:
            return
        slip = rnd.choice(sorted(people)) if rnd.random() < 0.5 else ""
        mine = {no: v + (1 if no == slip else 0) for no, v in people.items()}
        mine = {no: v for no, v in mine.items() if v}
        items, truth, what = W.open_list(rnd, "both", mine)
        area = "s%d" % seed
        books.add(area, "SuSa 10-2026.csv", W.as_csv(rows))
        said = books.add(area, "OPOS.csv", W.as_csv(items))
        asked = said["sum"]["ask"]
        if asked:                                    # (signs that say nothing: asked, and nothing counts)
            self.assertEqual((asked, "signed" in what, books.items(area)), ("side", True, {}), "seed %d %s" % (seed, what))
            return
        got = books.items(area)
        if said["sum"]["unsure"]:                    # (each sum so far might as well be what is left of its line, as in Reading: asked where the two differ -- the lines that count are items, each account not whole is named)
            self.assertTrue(", running" in what and Reading.could_be_left(truth), "seed %d %s" % (seed, what))
            self.assertEqual(said["sum"]["lines"] + said["sum"]["unsure"], len(truth), "seed %d %s" % (seed, what))
            so_far, parted = {}, set()
            for _, no, _, _, _, v in truth:
                so_far[no] = so_far.get(no, 0) + v
                parted |= {no} if so_far[no] != v else set()
            self.assertEqual({d["no"] for w in got.values() for d in w["against"]["diffs"]} - ({slip} - {""}), parted - ({slip} - {""}), "seed %d %s" % (seed, what))
            return
        for w, sign in zip(O.WHO, (1, -1)):
            want = sum(sign * v for no, v in mine.items() if O.who_of(no) == w)
            if w not in got:
                self.assertFalse([1 for no in mine if O.who_of(no) == w], "seed %d %s" % (seed, what))
                continue
            a = got[w]["against"]
            self.assertEqual((got[w]["sum"], a["of"], [d["no"] for d in a["diffs"]]), (want, "people", [slip] if slip and O.who_of(slip) == w else []), "seed %d %s" % (seed, what))
            self.assertEqual(a["by"], sign * (1 if slip and O.who_of(slip) == w else 0), "seed %d" % seed)

    def test_the_views(self):
        self.put("OPOS-Liste Stand 31.10.2026", ("10000", "1", "05.11.2026", "10,00"), ("70000", "2", "05.10.2026", "-7,50"))
        got = accounting.items_view(self.books.items("a"))
        self.assertEqual((got["suppliers"]["sum"], got["suppliers"]["people"][0]["items"][0]["v"], got["customers"]["n"]), (7.5, 7.5, 1))
        e = self.books.listing()[0]
        self.assertEqual((e["kind"], e["asof"], e["who"], e["lines"], e["sums_wrong"]), ("items", "2026-10-31", ["customers", "suppliers"], 2, 0))
        v = accounting.view(self.books.of(e["id"]), self.books.read(e["id"]))
        self.assertEqual((v["count"], [x["v"] for x in v["lines"]]), (2, [10.0, -7.5]))


if __name__ == "__main__":
    unittest.main()
