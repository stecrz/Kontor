"""Balances read from a table (Konten -> Kontostände -> Datei: CSV, Excel): each value under its account and its month exactly as it
stands there, or the file is refused with a reason -- never a wrong figure, never one under another name or month. Beside fixed
cases random tables: one account or many, months down or across, dates and amounts the way banks, Excel and people write them,
columns with notes, several days in a month, a title above (KONTOR_FUZZ_SEEDS; a job of its own at night)."""

import calendar
import csv
import io
import os
import random
import sys
import unittest
from datetime import date, timedelta

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fixtures as F  # noqa: E402  (first: Kontor's folders on the search path)
import history_import as H  # noqa: E402

NAMES = ["Giro", "Girokonto", "Tagesgeld", "Depot", "Wertpapierdepot", "Depotwert", "Bausparer Bestand", "Darlehen Haus", "Bargeld", "Konto Kinder", "Müller & Söhne", "Sparbuch, alt",
         "Kreditkarte \"Gold\"", "Beteiligung Alpha GbR", "2. Giro", "Mai Ferienkasse", "Depot 2025", "Rücklage (WEG)", "USD-Konto"]
NOTES = {"Notiz": ["", "geprüft", "laut Auszug", "siehe Ordner 3"], "Bemerkung": ["", "Auszug fehlt", "ok"], "Kommentar": ["Schätzung der Bank", ""], "Währung": ["EUR"], "Verwendungszweck": ["Monatsabschluss"],
         "Status": ["fertig", "offen"], "Quelle": ["Kontoauszug", "Jahresdepotauszug"]}


def read(text):
    return H.balances_from_rows(H.read_csv_rows(text))


class Fixed(unittest.TestCase):
    def test_a_day_that_does_not_exist_is_named(self):
        """31.02.25 was read as February, 31.04. as April: a slip -- of which month nobody can tell."""
        for text, cell in (("Datum;Saldo\n31.02.25;950,00\n", "31.02.25"), ("Datum;Saldo\n31.01.2025;1\n30.02.2025;950,00\n", "30.02.2025"), ("Datum;Konto;Saldo\n31.04.2025;Giro;5\n", "31.04.2025"),
                           ("Datum;Giro\n2025-02-29;5\n2025-03-31;6\n", "2025-02-29"), ("Konto;31.01.2025;31.02.2025\nGiro;1;2\n", "31.02.2025"), ("Datum;Saldo\n31.01.2025;1\n13.13.2025;2\n", "13.13.2025"),
                           ("Datum;Saldo\n31.01.2025;1\n31.03.225;2\n", "31.03.225")):
            with self.subTest(text=text), self.assertRaises(ValueError) as e:
                read(text)
            self.assertIn(cell, str(e.exception)); self.assertIn("gibt es nicht", str(e.exception))
        self.assertEqual(read("Datum;Saldo\n29.02.2024;1\n28.02.2025;2\n"), {"": {"2024-02": 1.0, "2025-02": 2.0}})
        # where no figure stands beside it, it does not matter
        self.assertEqual(read("Datum;Saldo\n31.01.2025;1\n31.02.2025;\n"), {"": {"2025-01": 1.0}})

    def test_a_note_is_no_account(self):
        for head, note in (("Notiz", "geprüft"), ("Bemerkung", "Auszug 3"), ("Währung", "EUR"), ("Verwendungszweck", "Abschluss"), ("Note", "checked"), ("Comment", "from the bank")):
            with self.subTest(head=head):
                self.assertEqual(read("Datum;Saldo;%s\n31.01.2025;950,00;%s\n28.02.2025;960,00;%s\n" % (head, note, note)), {"": {"2025-01": 950.0, "2025-02": 960.0}})
                self.assertEqual(read("Datum;Konto;Saldo;%s\n31.01.2025;Giro;950,00;%s\n" % (head, note)), {"Giro": {"2025-01": 950.0}})
        # a column of names with no head, or one that says something else, still names the accounts
        self.assertEqual(read("31.01.2025;Giro;950,00\n31.01.2025;Depot;5,00\n"), {"Giro": {"2025-01": 950.0}, "Depot": {"2025-01": 5.0}})
        self.assertEqual(read("Datum;Anlage;Saldo\n31.01.2025;Giro;950,00\n31.01.2025;Depot;5,00\n"), {"Giro": {"2025-01": 950.0}, "Depot": {"2025-01": 5.0}})


    def test_a_thousand_or_one(self):
        """1,234 € of an English table was read as 1.23 €; what the other amounts say decides, where they contradict each other it is refused."""
        one = lambda *cells: read("Datum;Saldo\n" + "".join("28.%02d.2025;%s\n" % (i + 1, c) for i, c in enumerate(cells)))[""]
        for cells, want in ((("1,234", "950"), [1234, 950]), (("1.234", "950"), [1234, 950]), (("1,234", "5.50"), [1234, 5.5]), (("1.234", "5,50"), [1234, 5.5]), (("1,234", "5,50"), [1.234, 5.5]),
                            (("1.234", "5.50"), [1.234, 5.5]), (("950.125", "12.5", "1234.56"), [950.125, 12.5, 1234.56]), (("1,234,567", "12"), [1234567, 12]), (("1.234.567", "12"), [1234567, 12]),
                            (("0,125", "7"), [0.125, 7]), (("0.125", "7"), [0.125, 7]), (("1.234,56-", "\u22125 €"), [-1234.56, -5]), (("(1.234,56)",), [-1234.56]), (("12,345.67", "12,345"), [12345.67, 12345])):
            with self.subTest(cells=cells):
                self.assertEqual(list(one(*cells).values()), want)
        with self.assertRaises(ValueError) as e:
            one("1,234", "5,50", "7.25")
        self.assertIn("1,234", str(e.exception))

    def test_one_day_over_the_balances(self):
        self.assertEqual(read("Konto;31.12.2025\nGiro;950,00\nDepot;1.200\nDarlehen Haus;-5\n"), {"Giro": {"2025-12": 950.0}, "Depot": {"2025-12": 1200.0}, "Darlehen Haus": {"2025-12": -5.0}})
        self.assertEqual(read("Stand 2025\nKonto;Bank;Dez 2025\nGiro;Stadtbank;950,00\nDepot;Stadtbank;1.200\n")["Giro"], {"2025-12": 950.0})
        self.assertEqual(read("Konto;31.12.2025\n"), {})
        self.assertEqual(read("Rechnung vom;31.12.2025\nNummer 5;abc\n"), {})

    def test_an_account_named_konto_something(self):
        self.assertEqual(read("Datum;Depot;Bestand Bausparer;Konto Kinder\n31.03.2017;757.153;0;7\n"), {"Depot": {"2017-03": 757153.0}, "Bestand Bausparer": {"2017-03": 0.0}, "Konto Kinder": {"2017-03": 7.0}})


    def test_a_banks_plus_is_no_part_of_the_number(self):
        self.assertEqual(read("Datum;Saldo\n31.01.2025;+1.234\n28.02.2025;+1.234,56\n31.03.2025;-5,00\n"), {"": {"2025-01": 1234.0, "2025-02": 1234.56, "2025-03": -5.0}})

    def test_the_last_balance_of_a_day_counts_whichever_way_the_list_runs(self):
        up = ["30.01.2025;1,00", "31.01.2025;2,00", "31.01.2025;3,00", "28.02.2025;4,00", "28.02.2025;5,00"]
        want = {"": {"2025-01": 3.0, "2025-02": 5.0}}
        self.assertEqual(read("\n".join(["Datum;Saldo"] + up) + "\n"), want)
        self.assertEqual(read("\n".join(["Datum;Saldo"] + up[::-1]) + "\n"), want)
        # which of two came last nobody can tell: refused, not guessed -- the same value twice is no question
        with self.assertRaises(ValueError) as e:
            read("Datum;Saldo\n31.01.2025;2,00\n31.01.2025;3,00\n")
        self.assertIn("31.01.2025", str(e.exception))
        self.assertEqual(read("Datum;Saldo\n31.01.2025;2,00\n31.01.2025;2,00\n"), {"": {"2025-01": 2.0}})
        # each account in its own order
        rows = ["31.01.2025;Giro;1,00", "31.01.2025;Giro;2,00", "28.02.2025;Giro;3,00", "28.02.2025;Depot;9,00", "31.01.2025;Depot;8,00", "31.01.2025;Depot;7,00"]
        self.assertEqual(read("\n".join(["Datum;Konto;Saldo"] + rows) + "\n"), {"Giro": {"2025-01": 2.0, "2025-02": 3.0}, "Depot": {"2025-01": 8.0, "2025-02": 9.0}})


class Tables(unittest.TestCase):
    def test_random_tables_are_read_as_they_stand_or_refused(self):
        read_, n = 0, 0
        for seed in F.fuzz_seeds("Kontostände aus Tabellen", fixed_default=300):
            text, want = table(random.Random(seed))
            n += 1
            try:
                got = read(text)
            except ValueError:
                continue
            self.assertEqual({k: v for k, v in got.items() if v}, want, "seed %d\n%s" % (seed, text))
            read_ += 1
        self.assertGreater(read_, n * 0.6, "%d of %d read" % (read_, n))

    def test_random_accounts_by_the_day(self):
        """A statement booking by booking, oldest or newest first: the month's balance is the one after its last booking."""
        for seed in F.fuzz_seeds("Kontoauszüge, mehrere Stände je Tag", fixed_default=60):
            rnd = random.Random("Tag %s" % seed)
            day, bal, rows, want = date(2024, 1, 5), rnd.randint(-900000, 900000), [], {}
            for _ in range(rnd.randint(3, 40)):
                day += timedelta(days=rnd.choice((0, 0, 0, 1, 3, 12))); bal += rnd.randint(-90000, 90000)
                rows.append("%s;%s" % (day.strftime("%d.%m.%Y"), ("%.2f" % (bal / 100)).replace(".", ",")))
                want["%04d-%02d" % (day.year, day.month)] = bal / 100
            if len({r.split(";")[0] for r in rows}) < 2:
                continue
            for order in (rows, rows[::-1]):
                self.assertEqual(read("\n".join(["Datum;Saldo"] + order) + "\n"), {"": want}, "seed %d" % seed)


def table(rnd):
    """One table as text and what it says: {account ("" for one without a name): {month: the balance at its last day given}}."""
    first, count = rnd.randint(2015 * 12, 2026 * 12), rnd.randint(1, 14)
    names = rnd.sample(NAMES, rnd.randint(1, 5))
    form = rnd.choice(("one", "long", "down", "across"))
    names = [""] if form == "one" else names
    days = []
    for m in range(first, first + count):
        y, mo = m // 12, m % 12 + 1
        last = calendar.monthrange(y, mo)[1]
        some = {rnd.randint(1, last) for _ in range(rnd.choice((0, 0, 0, 2)))} | {last if rnd.random() < 0.8 else rnd.randint(1, last)}
        days += [date(y, mo, d) for d in sorted(some)]
    when = rnd.choice((lambda d: d.strftime("%d.%m.%Y"), lambda d: d.strftime("%d.%m.%y"), lambda d: d.isoformat(), lambda d: "%d.%d.%d" % (d.day, d.month, d.year)))
    german, cents, thousands, money = rnd.random() < 0.7, rnd.random() < 0.8, rnd.random() < 0.6, rnd.choice(("", "", "", " €", " EUR", "\u00a0€"))
    minus = rnd.choice(("-", "-", "-", "\u2212", "behind"))
    raw = cents and rnd.random() < 0.15                      # (every decimal there is, as a program writes them: 950.125)

    def amount(v):
        s = str(abs(v)) if raw else ("{:,.2f}" if cents else "{:,.0f}").format(abs(v))
        s = s if thousands else s.replace(",", "")
        s = s.translate(str.maketrans(",.", ".,")) if german else s
        return (s if v >= 0 else s + "-" if minus == "behind" else minus + s) + money
    want, cells = {n: {} for n in names}, {}
    for n in names:
        for d in days:
            if rnd.random() < 0.9:
                v = rnd.choice((0.0, round(rnd.uniform(-900, 900), 2), round(rnd.uniform(-900000, 900000), 2), float(rnd.randint(-5000, 5000))))
                v = (round(v + rnd.choice((0, 0.125)), 3) if raw else v) if cents else float(round(v))
                cells[n, d] = amount(v)
                want[n]["%04d-%02d" % (d.year, d.month)] = v + 0.0
    if raw and not any(len(c.replace(",", ".").replace("-", "").split(money or "\0")[0].strip().split(".")[-1]) != 3 for c in cells.values()):
        return table(rnd)                                    # (nothing in it says that 950.125 is no 950125)
    notes = [(h, NOTES[h]) for h in rnd.sample(sorted(NOTES), rnd.choice((0, 0, 1, 2)))] if form in ("one", "long") else []
    said = lambda: [rnd.choice(x) for _, x in notes]
    if form == "one":
        rows = [["Datum", rnd.choice(("Saldo", "Kontostand", "Saldo EUR", "Betrag"))] + [h for h, _ in notes]] + [[when(d), cells["", d]] + said() for d in days if ("", d) in cells]
    elif form == "long":
        rows = [["Datum", "Konto", "Saldo"] + [h for h, _ in notes]] + [[when(d), n, cells[n, d]] + said() for d in days for n in names if (n, d) in cells]
    elif form == "down":
        rows = [["Datum"] + names] + [[when(d)] + [cells.get((n, d), "") for n in names] for d in days]
    else:
        bank = [["Bank", "Stadtbank"]] if rnd.random() < 0.2 else []
        rows = [["Konto"] + [b[0] for b in bank] + [when(d) for d in days]] + [[n] + [b[1] for b in bank] + [cells.get((n, d), "") for d in days] for n in names]
    if form in ("one", "long") and rnd.random() < 0.4:       # (the newest first, or in no order)
        body = rows[1:]
        body.reverse() if rnd.random() < 0.5 else rnd.shuffle(body)
        rows[1:] = body
    out = io.StringIO()
    if rnd.random() < 0.15:
        out.write("Kontostände Export\n")
    csv.writer(out, delimiter=rnd.choice((";", ";", ";", ",", "\t")), lineterminator="\n").writerows(rows)
    return out.getvalue(), {k: v for k, v in want.items() if v}


if __name__ == "__main__":
    unittest.main()
