"""Reading a receipt (receipt_text.py): what its text says, by fixed rules, and which transaction it belongs to -- on made-up
receipts; the text recognition itself runs only on a Mac (its sandbox and limits are checked here as far as Linux allows)."""
import os
import re
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
__import__("program")  # the program's parts on the path (src/<area>/), also when run alone

import receipt_text as R          # noqa: E402

RECEIPT = """Baumarkt Beispiel GmbH
Musterweg 1, 12345 Beispielstadt
Rechnung Nr. 4711 vom 03.10.2026
Schrauben              12,99 €
Werkzeugkoffer        102,00 €
Zwischensumme         114,99
MwSt 19 %              18,36
Gesamtbetrag          114,99 EUR
Bitte überweisen an DE02 1203 0000 0000 2020 51
"""

# The receipts a third review read, each with what it asks to pay -- None: it does not say so for sure, and a wrong total is
# worse than none. Three are not read as that review hoped: "Total 1 150,00 EUR" and "Summe 100,00 150,00" give no total (a
# blank parts thousands only right behind the money; of two amounts that are not net and gross nobody can tell which is
# meant), and "Gesamtbetrag: 250 EUR" is read (250,00)
TOTALS = [
    ("Summe 100,00 19,00 119,00", 119.0), ("Zwischensumme 100,00\nMwSt 19% 19,00\nGesamt 119,00", 119.0),
    ("Gesamtbetrag 119,00 EUR\nGegeben 200,00\nRückgeld 81,00", 119.0), ("Summe 119,00\nGegeben Bar 150,00\nZurück 31,00", 119.0),
    ("Nettobetrag 1.000,00\nUSt 19 % 190,00\nRechnungsbetrag 1.190,00\nBereits gezahlt 500,00\nZu zahlen 690,00", 690.0),
    ("Gesamt 1.190,00\nabzgl. Anzahlung 500,00\nZu zahlen 690,00", 690.0),
    ("Rechnungsbetrag 250,00 EUR\nBei Zahlung bis 14.11. abzüglich 2 % Skonto = 245,00 EUR", 250.0), ("Summe netto 100,00\nSumme brutto 119,00", 119.0),
    ("Gesamt netto 100,00\nzzgl. 19 % MwSt 19,00\nGesamt brutto 119,00", 119.0), ("Betrag 5,00\nBetrag 7,00\nSumme 12,00", 12.0),
    ("Pos Menge Einzelpreis Betrag\n1 2 50,00 100,00\n2 1 19,00 19,00\nSumme 119,00", 119.0), ("Betrag Kundennummer 123456,78\nSumme 50,00", 50.0),
    ("Total 1,234.56 USD", 1234.56), ("Subtotal 100.00\nTax 8.25% 8.25\nTotal 108.25", 108.25), ("Total 108.25\nCash 120.00\nChange 11.75", 108.25),
    ("Subtotal 1,000.00\nVAT 20% 200.00\nTotal due 1,200.00\nAmount paid 1,200.00\nBalance 0.00", 1200.0), ("Total: 12.05\nDate 12.05.2026", 12.05),
    ("Total 14.30", 14.3), ("Total 10.05\nShipping 4.99\nItem 5,06", 10.05), ("Summe 10.05\nArtikel 4.99\nArtikel 5.06", 10.05),
    ("Gesamtbetrag 12.10 EUR\nMwSt 7% 0,79", 12.1), ("SUMME EUR 23.45\nBAR 50.00\nRUECKGELD 26.55", 23.45), ("Summe 9,90\nZu zahlen bis 14.11: 9,90", 9.9),
    ("Gesamt 3 x 4,00 12,00", 12.0), ("Gesamtgewicht 12,50 kg\nSumme 8,40", 8.4), ("Gesamtmenge 250,00 Stück\nRechnungsbetrag 99,00", 99.0),
    ("Summe 20,00\nGesamtersparnis 35,00", 20.0), ("Total 20.00\nTotal savings 35.00", 20.0), ("Betrag 100,00\nSumme 119,00\nBetrag dankend erhalten 200,00", 119.0),
    ("Rechnungsbetrag: 119,00 €\nKontostand nach Abbuchung 2.500,00 €", 119.0), ("Gutschrift\nGesamt -119,00", -119.0), ("Summe 119,00-", -119.0),
    ("Gesamt: EUR 1 190,00", 1190.0), ("Total 1 150,00 EUR", None), ("Gesamt 1.190,-", 1190.0), ("Gesamtsumme 1190 EUR", 1190.0), ("Summe 45,-\nMwSt 7,18", 45.0),
    ("Total 1'190.00 CHF", 1190.0), ("Gesamt 119,00 €\nIhr Vorteil 30,00 €\nPunkte gesamt 1.250,00", 119.0), ("Summe 12,00\nTotal 2 Artikel", 12.0),
    ("Zu zahlen 119,00\nZahlbetrag bis 30.11.2026", 119.0), ("Netto 100,00  MwSt 19,00  Brutto 119,00\nSumme 119,00", 119.0),
    ("Summe 100,00\nMwSt 19,00\nBrutto 119,00", 119.0), ("Zwischensumme 119,00\nRabatt -19,00\nEndbetrag 100,00", 100.0),
    ("Gesamt 119,00\nRabatt -19,00\nZu zahlen 100,00", 100.0), ("Amount due 0.00\nTotal 119.00\nPaid 119.00", 119.0),
    ("Rechnungsbetrag 119,00\nBetrag in Worten: einhundertneunzehn\nSteuernummer 12/345/67890", 119.0), ("Summe 7,50\n19.11 Uhrzeit 14.30", 7.5),
    ("Total 7.50\n19.11 14.30", 7.5), ("Total 5.00\nTime 18.45\nTable 12", 5.0), ("Total 5.00\nVisit 23.12", 5.0), ("Betrag 12.11\n", 12.11),
    ("Gesamt 3,5 kg 14,00", 14.0), ("Gesamt 14,00 (inkl. 7 % MwSt 0,92)", 14.0), ("Gesamtbetrag inkl. 19,00% MwSt. 119,00", 119.0), ("Gesamt 19 % 19,00 119,00", 119.0),
    ("Summe 2 Positionen 119,00", 119.0), ("Gesamt 119,00 EUR davon MwSt 1.900,00 Cent", 119.0), ("Summe 50,00 Trinkgeld 5,00 Gesamt 55,00", 55.0),
    ("Total 50.00 Tip 5.00 Total 55.00", 55.0), ("Gesamt 55,00 Gegeben 100,00 Zurück 45,00", 55.0), ("Total 55.00 Cash 100.00 Change 45.00", 55.0),
    ("Summe 55,00 EUR   Kartenzahlung 55,00   Saldo alt 1.234,00", 55.0), ("Rechnungsbetrag 1.190,00 EUR zahlbar bis 14.12.2026 auf Konto 1234567,00", 1190.0),
    ("Summe EUR 23,45 Bar 50,00", 23.45), ("SUMME 23,45   GEGEBEN 50,00", 23.45), ("Total 23.45 Tendered 50.00", 23.45),
    ("Gesamtbetrag 119,00 EUR, darin 19,00 USt", 119.0), ("Gesamt 119,00 EUR Kundennr. 4711,00", 119.0), ("Zu zahlen 49,90 EUR Zählerstand 12.345,00 kWh", 49.9),
    ("Total 49.90 Meter reading 12,345.00", 49.9), ("Summe 49,90 Guthaben neu 250,00", 49.9),
    ("SUMME EUR 12.10\nBAR 20.00\nRUECKGELD 7.90\nMwSt A 19,00% Netto 10,17 MwSt 1,93", 12.1), ("Summe 18.30\nenthaltene MwSt 2,92", 18.3),
    ("Total 9.12\nVAT 20,00 %  1,52", 9.12), ("Summe 21.45\n7,00% MwSt 1,40", 21.45), ("Total: 11.11 EUR\nTax 1,77", 11.11), ("Gesamt 1.190,-\nMwSt 190,00", 1190.0),
    ("Gesamtsumme 1190 EUR\nMwSt 190,00", 1190.0), ("Total 1190 USD\nTax 90.50", 1190.0), ("Gesamt 19,00 119,00", 119.0), ("Summe 3,00 Stk 12,00", 12.0),
    ("Zu zahlen bis 14.11: 250,00 EUR", 250.0), ("Total due: 10.05.\nShipping 4.99", 10.05), ("Gesamt 7,00 % 14,02 214,30", 214.3),
    ("Gesamtbetrag netto 100,00 EUR + 19,00 EUR USt = 119,00 EUR", 119.0), ("Summe 250,00 Skonto 2,00 % bei Zahlung bis 14.11. 245,00", 250.0),
    ("Rechnungsbetrag 250,00 abzgl. 2 % Skonto 5,00 Zahlbetrag 245,00", 245.0), ("Zahlbetrag 245,00 statt Rechnungsbetrag 250,00", 245.0),
    ("Total 100.00 of which VAT 20.00", 100.0), ("Total 100.00 Previous balance 350.00", 100.0), ("Gesamt 100,00 Vorjahr 350,00", 100.0), ("Summe 100,00 150,00", None),
    ("Rechnung\nGesamtbetrag: 250 EUR\nBitte überweisen Sie den Gesamtbetrag bis 14.12. auf unser Konto", 250.0),
    ("Rechnung Nr. 17\nRechnungsbetrag 1.250 €\nZahlbar: Betrag bis zum 01.12. ohne Abzug", None),
    ("Invoice\nPlease pay the total by 10.05.\nInvoice amount 230.00", 230.0), ("Honorar pauschal 500 Euro\nBetrag fällig am 15.01.", None),
    ("Summe 12.10\nMwSt 19% 1,93\nBar 20,00\nZurück 7,90", 12.1), ("Kaffee 3,20\nKuchen 4,50\nSUMME 7.70\nBAR 10,00\nRÜCKGELD 2,30", 7.7),
    ("Brot 2,49\nMilch 1,19\nSumme 3.68\nKarte 3,68", 3.68), ("Tanken 45,00 Liter\nGesamt 80.10 EUR\nMwSt 12,79", 80.1), ("Artikel 19,99\nSumme 19.99", 19.99),
    ("Summe 23.59\nMwSt 3,77", 23.59), ("Summe 24.60\nMwSt 3,93", 24.6), ("Total 18.50\nRow 5, Seats 12,14", 18.5), ("Gesamt 8.05 €\ninkl. MwSt 1,29 €", 8.05),
    ("Endbetrag 31.12 EUR\ndarin MwSt 4,97", 31.12),
    # a fourth review: of two sums of one weight the larger counted, also where something was taken off between them
    ("Shop\nArtikel 1 19,99\nVersand 4,99\nSumme 24,98\nGutschein -10,00\nGesamt 14,98", 14.98),
    ("Hotel Muster\nÜbernachtung 300,00\nGesamtbetrag 300,00 EUR\nAnzahlung -100,00 EUR\nOffener Betrag 200,00 EUR", 200.0),
    ("Werkstatt\nRechnungsbetrag 1.190,00 €\nAnzahlung 500,00 €\nRestbetrag 690,00 €", 690.0),
]


class Fields(unittest.TestCase):
    def test_total_dates_iban_issuer(self):
        f = R.read_fields(RECEIPT)
        self.assertEqual(f["total"], 114.99)
        self.assertEqual(f["dates"], ["2026-10-03"])
        self.assertEqual(f["ibans"], ["DE02120300000000202051"])
        self.assertEqual(f["issuer"], "Baumarkt Beispiel GmbH")
        self.assertIn(102.0, f["amounts"])

    def test_formats_and_nothing_made_up(self):
        self.assertEqual(R.read_fields("Total 1,234.50\n2026-09-30")["total"], 1234.5)
        self.assertEqual(R.read_fields("Summe 1.234,50 €")["total"], 1234.5)
        self.assertEqual(R.read_fields("Betrag: 7,00\nam 1.2.26")["dates"], ["2026-02-01"])
        self.assertEqual(R.read_fields(""), {})
        self.assertNotIn("ibans", R.read_fields("DE02 1001 0010 0006 8201 02"))      # wrong check digits: no IBAN
        self.assertNotIn("dates", R.read_fields("31.02.2026"))                      # no such day
        self.assertEqual(R.read_fields("Artikel 3,00\nArtikel 9,50")["total"], 9.5)  # no line names it: the largest

    def test_a_date_or_a_rate_is_never_the_amount(self):
        """What a review found: the day of payment behind the amount was read as the amount (14.12.2026 -> 14,12) and so was
        the tax rate (19,00 %); on the line naming the total the last figure won, whatever it was."""
        f = R.read_fields("Beispiel Handels GmbH\nRechnungsbetrag: 1.190,00 EUR, zahlbar bis 14.12.2026 ohne Abzug")
        self.assertEqual((f["total"], f["amounts"], f["dates"]), (1190.0, [1190.0], ["2026-12-14"]))
        txs = [{"id": 1, "date": "2026-12-10", "amount": -14.12, "name": "Kiosk", "purpose": ""}, {"id": 2, "date": "2026-12-11", "amount": -1190.00, "name": "Beispiel Handels", "purpose": ""}]
        self.assertEqual([c["tx"]["id"] for c in R.candidates(f, txs)], [2])           # the transaction over 1.190,00 -- not the one over 14,12
        f = R.read_fields("Gesamtbetrag 119,00 EUR inkl. 19,00 % MwSt.")
        self.assertEqual((f["total"], f["amounts"]), (119.0, [119.0]))
        # the largest amount behind the word that names the total -- of several such words the last with amounts behind it
        for text, total, amounts in (("Gesamtbetrag 119,00 EUR, darin 19,00 EUR Umsatzsteuer", 119.0, [119.0, 19.0]),
                                     ("Gesamtbetrag 119,00 EUR (netto 100,00 EUR zzgl. 19,00 EUR)", 119.0, [119.0, 100.0, 19.0]),
                                     ("Netto 100,00 Steuer 19,00 Summe 119,00", 119.0, [119.0, 100.0, 19.0]),
                                     ("Betrag 100,00 Rabatt 10,00 Zahlbetrag 90,00", 90.0, [100.0, 90.0, 10.0]),
                                     ("119,00 EUR Gesamtbetrag", 119.0, [119.0]),                    # none behind it: the one before
                                     ("Zu zahlen bis 14.11.2026: 250,00 EUR", 250.0, [250.0]),
                                     ("Summe netto 100,00 zzgl. 19,00 % USt\nGesamt 119,00", 119.0, [119.0, 100.0]),
                                     ("Total 1,190.00 USD, due 12/14/2026", 1190.0, [1190.0]),
                                     ("The total is 119.00.", 119.0, [119.0]),                       # (the end of a sentence, no day)
                                     ("Summe 12,50, zahlbar sofort", 12.5, [12.5]),
                                     ("Zinsen 3,50 % auf 1.000,00", 1000.0, [1000.0]),
                                     ("Rechnung vom 03.10.2026\nSumme 100,00", 100.0, [100.0]),
                                     ("Gutschrift -45,00 EUR", -45.0, [-45.0]),
                                     ("Total CHF 1'190.00", 1190.0, [1190.0]), ("Summe 1’190,50", 1190.5, [1190.5]),          # (never 190.00: thousands parted by an apostrophe)
                                     ("Betrag '12,50'", 12.5, [12.5]),
                                     # net, tax and what is to pay on the line of the total: the first figure behind the word was taken (the net amount)
                                     ("Summe 100,00 19,00 119,00", 119.0, [119.0, 100.0, 19.0]), ("Gesamt 1.000,00 190,00 1.190,00", 1190.0, [1190.0, 1000.0, 190.0]),
                                     ("Gesamtbetrag netto 100,00 EUR + 19,00 EUR USt = 119,00 EUR", 119.0, [119.0, 100.0, 19.0]),
                                     ("Total EUR 100,00 19,00 119,00", 119.0, [119.0, 100.0, 19.0]), ("Gesamt 7,00 % 14,02 214,30", 214.3, [214.3, 14.02]),
                                     # a day without its year between the word and the amount: no amount where amounts are written with a comma
                                     ("Zu zahlen bis 14.11: 250,00 EUR", 250.0, [250.0]), ("Zahlbetrag (fällig 14.11): 250,00", 250.0, [250.0]),
                                     ("Zu zahlen bis 14.11: 9,90 EUR", 9.9, [9.9]),                    # ... also not as the larger figure
                                     ("Summe 9,90 EUR\nBitte überweisen Sie den Betrag bis zum 14.12. auf unser Konto", 9.9, [9.9]),
                                     ("Betrag 12,50 EUR 03.10 14.30", 12.5, [12.5]), ("Pos. 1.10 Montage 500,00\nSumme 500,00", 500.0, [500.0]),
                                     ("Kaffee 3,50\nSumme 23.80", 23.8, [23.8, 3.5]),                 # (no day, no time of day: an amount with a point)
                                     # where amounts are written with a point: behind a word naming the total it is the amount, also at the end of a sentence
                                     ("Total due: 10.05.\nShipping 4.99", 10.05, [10.05, 4.99]), ("Total 14.12.", 14.12, [14.12]),
                                     ("Payable by 10.05.\nShipping 4.99", 4.99, [4.99])):
            f = R.read_fields(text)
            self.assertEqual((f.get("total"), f.get("amounts")), (total, amounts), text)
        f = R.read_fields("Beispiel Markt\nSumme 100,00 19,00 119,00")
        txs = [{"id": 1, "date": "2026-12-10", "amount": -100.00, "name": "Anderer Laden", "purpose": ""}, {"id": 2, "date": "2026-12-11", "amount": -119.00, "name": "Beispiel Markt", "purpose": ""}]
        self.assertEqual([c["tx"]["id"] for c in R.candidates(f, txs)], [2])           # the transaction over 119,00 -- not another shop's over 100,00
        # no amount at all: a day without its year, a day or a time written with a point, a rate, a code with a nought in front
        for text in ("zahlbar bis 14.12.", "fällig am 03.10 oder später", "Kasse 3, 03.10.2026 14.30 Uhr", "Skonto 2,00% bei Zahlung bis 01.11.", "Satz 19,00 %",
                     "Wert 1.234,567", "vom 1.2.26 bis 28.2.26", "Nr. 1'19.00"):
            f = R.read_fields(text)
            self.assertEqual((f.get("total"), f.get("amounts")), (None, None), text)

    def test_the_total_is_what_its_word_names_or_none(self):
        """What a third review found. "Summe 12.10" on a receipt whose other amounts have a comma lost its amount as a day -- and
        the largest of the rest became the total (the tax, what was handed over). Everything behind the word on its line
        counted ("Summe EUR 23,45 Bar 50,00": 50,00; a customer's number). "... den Gesamtbetrag bis 14.12." was 14,12. And
        long before: Gesamtgewicht, Gesamtersparnis and "Punkte gesamt" named a total, "Brutto" none; "Zu zahlen" lost against
        the larger "Gesamt" before the discount; a line that could not be read (1.190,- / 1190 EUR / EUR 1 190,00) left the tax
        as the total; 119,00- was positive. A wrong total is worse than none."""
        for text, total in TOTALS:
            f = R.read_fields(text)
            self.assertEqual(f.get("total"), total, text)
            self.assertTrue(total is None or total in f["amounts"], text)
        for text, total, amounts in (
                # right at the word (a colon or the money between at most) a figure with a point is the amount, whatever the rest writes
                ("Summe 12.10\nMwSt 19% 1,93\nBar 20,00\nZurück 7,90", 12.1, [20.0, 12.1, 7.9, 1.93]), ("Gesamt 8.05 €\ninkl. MwSt 1,29 €", 8.05, [8.05, 1.29]),
                ("Endbetrag 31.12 EUR\ndarin MwSt 4,97", 31.12, [31.12, 4.97]), ("Total: 11.11 EUR\nTax 1,77", 11.11, [11.11, 1.77]),
                ("SUMME EUR 12.10\nenthaltene MwSt 1,93", 12.1, [12.1, 1.93]),
                # ... a day or a time only with what says so: its point behind, Uhr, a word before it -- then the total stays out,
                # it is never the largest of the rest
                ("Summe 14.12.\nMwSt 1,93", None, [1.93]), ("Summe 14.30 Uhr\nMwSt 1,93", None, [1.93]), ("Gesamtbetrag (brutto) 12.10\nMwSt 1,93", None, [1.93]),
                ("Summe 14.12. 250,00", 250.0, [250.0]), ("Total 14.12.\nTax 1.93", 14.12, [14.12, 1.93]),
                ("Rechnung\nGesamtbetrag: 250 EUR\nBitte überweisen Sie den Gesamtbetrag bis 14.12. auf unser Konto", 250.0, [250.0]),
                ("Invoice\nPlease pay the total by 10.05.\nInvoice amount 230.00", 230.0, [230.0]), ("Honorar pauschal 500 Euro\nBetrag fällig am 15.01.", None, None),
                ("Total 5.00\nTime 18.45\nDate 12.10", 5.0, [5.0]),
                # behind the word only up to the next word that is not the money or a word of the tax
                ("Summe EUR 23,45 Bar 50,00", 23.45, [50.0, 23.45]), ("Gesamt 55,00 Gegeben 100,00 Zurück 45,00", 55.0, [100.0, 55.0, 45.0]),
                ("Gesamt 119,00 EUR Kundennr. 4711,00", 119.0, [4711.0, 119.0]), ("Betrag Kundennummer 123456,78\nSumme 50,00", 50.0, [123456.78, 50.0]),
                ("Betrag Kundennummer 123456,78", None, [123456.78]), ("Betrag dankend erhalten 200,00\nKaffee 3,00", None, [200.0, 3.0]),
                ("Rechnungsbetrag zahlbar bis 14.12.2026: 119,00", 119.0, [119.0]), ("Der Gesamtbetrag der Rechnung beträgt 1.190,00 €.", 1190.0, [1190.0]),
                ("Summe ........ 119,00", 119.0, [119.0]), ("SUMME EUR *23,45", 23.45, [23.45]), ("Zahlbetrag bis 3. Oktober 2026: 250,00", 250.0, [250.0]),
                # net, tax and what is to pay behind one word: the largest, where the others may be its parts -- else nobody can tell
                ("Summe 107,00 100,00 7,00", 107.0, [107.0, 100.0, 7.0]), ("Total 55.00 55.00", 55.0, [55.0]), ("Summe 100,00 150,00", None, [150.0, 100.0]),
                # a part is no total, and none is guessed from the rest
                ("Summe netto 100,00\nMwSt 19,00", None, [100.0, 19.0]), ("Net total 100.00\nVAT 20.00", None, [100.0, 20.0]), ("USt-Betrag 190,00\nNetto 1.000,00", None, [1000.0, 190.0]),
                ("Total VAT 20.00\nTotal 120.00", 120.0, [120.0, 20.0]), ("Total 0.00\nItem 5.00", None, [5.0, 0.0]),
                # what is to pay before the invoice's amount before a sum
                ("Gesamt 119,00\nRabatt -19,00\nZu zahlen 100,00", 100.0, [119.0, 100.0, -19.0]), ("Endbetrag 119,00\nGutschein -19,00\nZahlbetrag 100,00", 100.0, [119.0, 100.0, -19.0]),
                ("Brutto 1.190,00\nabzgl. Abschlag 500,00\nRechnungsbetrag 690,00", 690.0, [1190.0, 690.0, 500.0]), ("Grand Total 119.00\nTotal 100.00", 119.0, [119.0, 100.0]),
                ("Summe 100,00\nMwSt 19,00\nBrutto 119,00", 119.0, [119.0, 100.0, 19.0]), ("Amount due 0.00\nTotal 119.00\nPaid 119.00", 119.0, [119.0, 0.0]),
                # no word names an amount: the largest of the other lines stands in -- never the tax or the net amount
                ("Summe\n119,00\nMwSt 19,00", 119.0, [119.0, 19.0]), ("Kaffee 3,00\nenthaltene MwSt 0,48", 3.0, [3.0, 0.48]), ("Taxi 23,50\nInternet 5,00", 23.5, [23.5, 5.0]),
                ("Gesamtbetrag fällig am 14.12.\nMwSt 1,93", None, [1.93]), ("Netto 100,00\nMwSt 19,00", None, [100.0, 19.0]), ("Nettobetrag 100,00\nUSt 19,00", None, [100.0, 19.0]),
                ("Gesamtbetrag bis spätestens 14.12 überweisen", None, [14.12]), ("Total due on 10.05.", None, None), ("Zu zahlen 14.12\nMwSt 2,25", 14.12, [14.12, 2.25]),
                ("Summe 23,45 50,00 26,55", None, [50.0, 26.55, 23.45]), ("Total CHF 45.-", 45.0, [45.0]), ("Total SEK 119.00", 119.0, [119.0]), ("Summe 250,- €", 250.0, [250.0]),
                # a year between the word and its amount -- alone it may have been the amount; a total without the tax is a part
                ("Gesamtkosten 2025 1.234,56 EUR\nMwSt 197,11", 1234.56, [1234.56, 197.11]), ("Summe 2025\nPosten 19,00", None, [19.0]), ("Gesamt 2025 EUR", 2025.0, [2025.0]),
                ("Total excl. VAT 100.00\nVAT 20.00", None, [100.0, 20.0]), ("Total excl. VAT 100.00\nVAT 20.00\nTotal incl. VAT 120.00", 120.0, [120.0, 100.0, 20.0]),
                # no weight, quantity, saving or points
                ("Gesamtgewicht 12,50 kg\nSumme 8,40", 8.4, [8.4]), ("Tanken 45,00 Liter\nGesamt 80,10 EUR", 80.1, [80.1]), ("Summe 12,50 kg", None, None),
                ("Summe 20,00\nGesamtersparnis 35,00", 20.0, [35.0, 20.0]), ("Rabatt gesamt 5,00\nKaffee 20,00", 20.0, [20.0, 5.0]),
                ("Gesamt 2,00 x 3,50 7,00", 7.0, [7.0, 3.5]), ("Gesamt 2 Stk 7,00", 7.0, [7.0]),
                # written round, whole with its money, with a blank for the thousands right behind the money, with its minus behind or typeset
                ("Gesamt 1.190,-\nMwSt 190,00", 1190.0, [1190.0, 190.0]), ("Summe 45,-\nMwSt 7,18", 45.0, [45.0, 7.18]), ("Summe 1.190,-- EUR", 1190.0, [1190.0]),
                ("Gesamtsumme 1190 EUR\nMwSt 190,00", 1190.0, [1190.0, 190.0]), ("Total: USD 250", 250.0, [250.0]), ("Gesamt: EUR 1 190,00\nMwSt 190,00", 1190.0, [1190.0, 190.0]),
                ("Summe EUR 1 234 567,00", 1234567.0, [1234567.0]), ("Summe 119,00-", -119.0, [-119.0]), ("Rabatt 19,00-\nSumme 100,00", 100.0, [100.0, -19.0]),
                ("Gesamt −119,00", -119.0, [-119.0]), ("Summe 12,50-15,00", 12.5, [15.0, 12.5]),
                # ... and what cannot be read as the amount leaves the total out -- the tax below it is never the total
                ("Gesamtsumme 1190\nMwSt 190,00", None, [190.0]), ("Total USD 1 190.00\nTax 90.00", None, [190.0, 90.0]), ("Total 1 150,00 EUR", None, [150.0]),
                ("Rechnungsbetrag 1.250 €\nMwSt 199,58", None, [199.58]), ("Summe€12IBAN", None, None), ("Total 12", None, None),
                ("Gesamt 1 150,00 EUR\nZu zahlen 1.150,00 EUR", 1150.0, [1150.0, 150.0])):                # (a word of more weight says it)
            f = R.read_fields(text)
            self.assertEqual((f.get("total"), f.get("amounts")), (total, amounts), text)

    def test_after_something_taken_off_the_later_sum_counts(self):
        """Of two sums of one weight (Summe, Gesamt, Betrag) the larger counted -- also where a voucher, a discount or a down
        payment stood between them: 24,98 for "Summe 24,98 / Gutschein -10,00 / Gesamt 14,98". There the later one is what is
        left; what is still open (Restbetrag, offener Betrag) is what is to pay. Where the later one is smaller than the earlier
        less all that was taken off, nobody can tell: none. Without anything taken off between them, the larger as before."""
        for text, total in (
                ("Summe 24,98\nGutschein 10,00\nGesamt 14,98", 14.98), ("Summe 24,98 Gutschein -10,00 Gesamt 14,98", 14.98),
                ("Summe 50,00\nRabatt -5,00\nVersand 4,99\nGesamt 49,99", 49.99), ("Summe 12,00\nLeergut -0,50\nPfand 3,00\nSumme 14,50", 14.5),
                ("Gesamtbetrag 300,00\nBereits bezahlt 100,00\nBetrag 200,00", 200.0), ("Total 30.00\nCoupon -5.00\nTotal 25.00", 25.0),
                ("Summe 100,00\nMwSt 19,00\nBrutto 119,00\nGutschein -19,00\nGesamt 100,00", 100.0), ("Summe 10,00\nStorno -2,00\nSumme 8,00", 8.0),
                ("Summe 24,98\nGutschein -10,00\nGesamt 14,98\n19% Netto 20,99 MwSt 3,99 Brutto 24,98", 14.98),      # (the tax table repeats the gross)
                ("Outstanding balance 200.00\nTotal 300.00", 200.0), ("Rechnungsbetrag 119,00\nRestbetrag 0,00", 119.0),
                ("Gesamtbetrag 119,00\nBereits bezahlt 119,00\nOffener Betrag 0,00", 119.0), ("Summe 10,00\nStorno -2,00\nSumme 12,00", 12.0),
                ("Summe 20,00\nSie sparen Rabatt 2,50\nBetrag EUR 20,00", 20.0), ("Summe 7,00\nGegeben 10,00\nRückgeld -3,00\nBetrag EUR 7,00", 7.0),
                # nobody can tell
                ("Summe 24,98\nGutschein -10,00\nMwSt 19% Netto 12,59 Betrag 2,39", None), ("Summe 24,98\nGutschein eingelöst\nGesamt 14,98", None),
                ("Restbetrag 1 150,00\nSumme 50,00", None),
                # nothing taken off between them: the larger; "offen" alone names nothing (opening hours)
                ("Summe 100,00\nMwSt 19%\nVersand 4,99\nGesamt 104,99", 104.99), ("Mo-Sa offen 8.00 - 20.00 Uhr\nSumme 12,50", 12.5)):
            self.assertEqual(R.read_fields(text).get("total"), total, text)

    def test_ibans_over_line_ends_blanks_and_words_behind(self):
        """What a review found: an IBAN at the end of its line, or written with non-breaking blanks, made reading the receipt
        fail altogether (and with it every later proposal with figures in that conversation); a word right behind an IBAN
        that ends on a full group (BIC, Bank) was taken for its next group, so that none was found. An IBAN is what has its
        country's length and ends there: a customer number is none because a piece of it happens to fit."""
        at, be, de = iban("AT", "1234500000012345"), iban("BE", "123456789012"), iban("DE", "123456780012345678")
        flat = lambda s: s.replace(" ", "")
        self.assertEqual([len(flat(x)) for x in (at, be, de)], [20, 16, 22])
        for text, want in (("IBAN %s\nBIC TESTATWW" % at, [flat(at)]),                              # the line ends behind it
                           ("IBAN: %s" % de.replace(" ", "\u00a0"), [flat(de)]),                    # non-breaking blanks
                           ("IBAN: %s" % de.replace(" ", "\u202f"), [flat(de)]), ("IBAN: %s" % de.replace(" ", "\u2009"), [flat(de)]),
                           ("IBAN: %s BIC TESTATWW" % at, [flat(at)]),                              # words behind it
                           ("IBAN %s Bank" % be, [flat(be)]), ("%s Bank Beispiel Nord Filiale Süd" % be, [flat(be)]),
                           ("IBAN: %s BIC TESTDEFFXXX" % de, [flat(de)]), ("IBAN %s BIC TESTDEFFXXX" % flat(de), [flat(de)]),
                           ("Kd-Nr. %s IBAN %s" % (" ".join(["AB12", "3456", "7890", "1234"]), de), [flat(de)]),      # a code before it does not hide it
                           ("%s\n%s Bank" % (de, be), sorted([flat(de), flat(be)])), ("Zwei: %s und %s fertig" % (de, at), sorted([flat(de), flat(at)])),
                           ("IBAN %s, 0502" % be, [flat(be)]), ("IBAN %s\n0502 Musterstadt" % be, [flat(be)]), ("IBAN %s." % be, [flat(be)]),
                           ("iban %s bic testatww" % at.lower(), [flat(at)])):
            self.assertEqual(R.read_fields(text).get("ibans"), want, text)
        for text in ("Kd-Nr. %s\nBANK" % " ".join(["AB12", "3456", "7890", "1234"]),               # a code that only looks like one (it broke the reading)
                     "Kd-Nr. %s BANK" % "\u00a0".join(["AB12", "3456", "7890", "1234"]),
                     "IBAN %s Bank" % (be[:-1] + str((int(be[-1]) + 1) % 10)),                      # wrong check digits, also without the word behind
                     "IBAN %s" % at.replace(" ", "\n"), "IBAN %s\n%s" % (de[:14], de[15:]),         # a line's end is no blank within one
                     "IBAN %s" % at.replace(" ", "\t"),
                     "Kundennummer %s" % " ".join(["MU17", "0423", "1087", "1795", "3173"]),        # (its first sixteen signs passed for an IBAN)
                     "Kundennummer %s 0502" % be, "Vertrag %s 4711 0815" % de,                       # the number goes on behind what has an IBAN's length
                     "IBAN %sBIC" % flat(de), "IBAN %s7" % flat(de),                                # ... or is joined on
                     "IBAN %s" % iban("XX", "123456789012"), "IBAN %s" % iban("DE", "1234567800123456"),      # no country of the registry; not its country's length
                     "IBAN %s" % be[:-5], "IBAN %s" % de[:-3]):                                     # shorter than its country's
            self.assertNotIn("ibans", R.read_fields(text), text)
        import random, web_search
        self.assertEqual(R.IBAN_LENGTH, web_search.IBAN_LENGTH)                                     # one table, kept twice (see receipt_text)
        self.assertEqual((R.IBAN_LENGTH["DE"], R.IBAN_LENGTH["AT"], R.IBAN_LENGTH["BE"], min(R.IBAN_LENGTH.values()), max(R.IBAN_LENGTH.values())), (22, 20, 16, 15, 33))
        rnd, found = random.Random(7), []
        for n in range(6000):                                                                       # made-up numbers in groups of four: none is an IBAN
            groups = ["%s%s%02d" % (rnd.choice("ABCDEFGHIJKLMNOPQRSTUVWXYZ"), rnd.choice("ABCDEFGHIJKLMNOPQRSTUVWXYZ"), rnd.randrange(100))]
            groups += ["%04d" % rnd.randrange(10000) for _ in range(rnd.choice([4, 4, 7]))]
            got = R.read_fields("Kundennummer %s BANK" % " ".join(groups)).get("ibans") or []
            found += [(g, "".join(groups)) for g in got]
        self.assertTrue(all(g == whole and len(g) == R.IBAN_LENGTH[g[:2]] and R._iban_ok(g) for g, whole in found), found)      # ... unless the whole of it is one
        self.assertLessEqual(len(found), 3)
        self.assertEqual([R._iban_ok(x) for x in (at, at.replace(" ", "\n"), "\u00a0" + de, "", "AT\n", "ÄB12" + "0" * 16, at[:8])], [True, True, True, False, False, False, False])

    def test_whatever_the_text_says_reading_it_does_not_break(self):
        """Pieces of what receipts hold, thrown together 4.000 times: the fixed rules find something or nothing, never an error
        -- and what they call an amount stands in the text with its two decimals (the total also round or whole: 5,- / 1234 EUR)."""
        import random, unicodedata
        rnd = random.Random(11)
        ascii_digits = lambda t: "".join(str(unicodedata.decimal(c, c)) for c in t)        # (１２ and ٣ are digits too: read as written)
        pieces = ["IBAN", "DE", "AT61", "AB12", "1234", "0000", "5", "\n", " ", "\u00a0", "\u202f", "\t", "12,50", "1.190,00", "1,190.00", "14.12.2026", "03.10.", "19,00 %",
                  "Summe", "Betrag", "Total", "EUR", "€", "(", ")", "-", ".", ",", "'", "ß", "ǆ", "٣", "１２", "Uhr", "2026-02-30", "3. Oktober 2026", "BIC", "x" * 40,
                  "Zu zahlen", "Brutto", "netto", "MwSt", "bis", "kg", "x", "12.10", "14.30", "19 %"]
        for n in range(4000):
            text = "".join(rnd.choice(pieces) for _ in range(rnd.randint(1, 30)))
            f = R.read_fields(text)
            self.assertEqual(R.candidates(f, [{"id": 1, "date": "2026-10-03", "amount": -12.5, "name": "Laden"}], day=rnd.choice([None, "2026-02-30", "2026-10-01"]))[1:], [], (n, text))
            for v in f.get("amounts") or []:
                whole = v == f.get("total") and v == int(v) and re.search(r"(?<!\d)0*%d(?!\d)" % abs(v), ascii_digits(text))
                self.assertTrue(whole or re.search(r"\d[.,]%02d(?!\d)" % (round(abs(v) * 100) % 100), ascii_digits(text)), (n, text, v))
            self.assertTrue(f.get("total") is None or f["total"] in f["amounts"], (n, text))


def iban(country: str, account: str) -> str:
    """A made-up IBAN with the check digits that fit, in groups of four as a receipt prints it -- nobody's account."""
    s = "%s%02d%s" % (country, 98 - int("".join(str(int(c, 36)) for c in account + country + "00")) % 97, account)
    return " ".join(s[i:i + 4] for i in range(0, len(s), 4))


class Candidates(unittest.TestCase):
    TXS = [{"id": 1, "date": "2026-10-04", "amount": -114.99, "name": "BAUMARKT BEISPIEL", "purpose": "Karte"},
           {"id": 2, "date": "2026-10-04", "amount": -114.99, "name": "Tankstelle", "purpose": ""},
           {"id": 3, "date": "2026-07-01", "amount": -114.99, "name": "Baumarkt Beispiel", "purpose": ""},
           {"id": 4, "date": "2026-10-20", "amount": -116.00, "name": "Baumarkt Beispiel", "purpose": ""},
           {"id": 5, "date": "2026-10-03", "amount": -50.00, "name": "Andere", "purpose": "", "counter_iban": "DE02120300000000202051"}]

    def test_ranked_with_differences(self):
        got = R.candidates(R.read_fields(RECEIPT), self.TXS)
        self.assertEqual([c["tx"]["id"] for c in got], [1, 2, 5, 4])                # amount, date and name; IBAN alone; close amount
        self.assertEqual(got[0]["differences"], [])
        self.assertEqual(next(c for c in got if c["tx"]["id"] == 4)["differences"], [{"what": "amount", "by": 1.01}, {"what": "date", "days": 17}])
        self.assertNotIn(3, [c["tx"]["id"] for c in got])                           # three months off: not offered
        # as the user says it (another amount, a day): those count
        self.assertEqual([c["tx"]["id"] for c in R.candidates({}, self.TXS, amount=50, day="2026-10-03")], [5])
        self.assertEqual(R.candidates({}, self.TXS), [])                            # nothing to go by: nothing offered

    def test_a_day_the_calendar_does_not_have_counts_as_not_given(self):
        """2026-02-30 has the form of a day: it broke the search (and the model was only told "did not work")."""
        f = R.read_fields(RECEIPT)
        want = [c["tx"]["id"] for c in R.candidates(f, self.TXS)]
        for day in ("2026-02-30", "2026-13-01", "0000-00-00", "2026-00-10"):
            self.assertEqual([c["tx"]["id"] for c in R.candidates(f, self.TXS, day=day)], want, day)        # the receipt's own date counts
            self.assertEqual([c["tx"]["id"] for c in R.candidates({}, self.TXS, amount=50, day=day)], [5], day)
        self.assertEqual([c["tx"]["id"] for c in R.candidates(dict(f, dates=["2026-02-30", "2026-10-03"]), self.TXS)], want)
        self.assertEqual([c["tx"]["id"] for c in R.candidates(f, self.TXS, day="2026-07-02")], [3])       # a real day given: that one counts

    def test_the_transaction_of_the_total_not_of_what_was_handed_over(self):
        """A receipt paid in cash was offered the transaction over what was handed over (20,00; 50,00) -- its own was not offered
        at all: "Summe 12.10" among comma amounts counted as a day, behind "Summe EUR 23,45" the larger "Bar 50,00" won."""
        txs = [{"id": 1, "amount": -12.10, "date": "2026-10-03", "name": "Baeckerei Erfunden", "purpose": ""}, {"id": 2, "amount": -20.00, "date": "2026-10-03", "name": "Tankstelle Erfunden", "purpose": ""},
               {"id": 3, "amount": -50.00, "date": "2026-10-03", "name": "Markt Erfunden", "purpose": ""}, {"id": 4, "amount": -23.45, "date": "2026-10-03", "name": "Markt Erfunden", "purpose": ""}]
        for text, want in (("Baeckerei Erfunden\nSumme 12.10\nMwSt 19% 1,93\nBar 20,00\nZurück 7,90", [1]), ("Markt Erfunden\nSumme EUR 23,45 Bar 50,00", [4]),
                           ("Markt Erfunden\nSumme 14.12.\nBar 50,00", [])):                         # (no total read: nothing offered -- not the 50,00)
            self.assertEqual([c["tx"]["id"] for c in R.candidates(R.read_fields(text), txs)], want, text)


class Recognition(unittest.TestCase):
    def test_only_on_a_mac_and_sealed(self):
        with mock.patch.object(R.sys, "platform", "linux"):
            with self.assertRaises(R.TextUnavailable):
                R.text_of(b"%PDF-1.4", "/tmp/data")
        with self.assertRaises(ValueError):
            R.text_of(b"", "/tmp/data")
        p = R._profile("/Users/x", "/Users/x/Library/Application Support/Kontor", "/private/var/folders/ab/cd/T/rcpt-1")
        for rule in ("(deny network*)", "(deny process-exec*)", "(deny appleevent-send)", "(deny file-write*)", "(deny lsopen)"):
            self.assertIn(rule, p)
        self.assertIn('(deny file-read* (subpath "/Users/x")', p)
        # writes: its own folder of the run only (and the system caches) -- the rule against Kontor's folders comes last, so it wins
        self.assertIn('(allow file-write* (subpath "/private/var/folders/ab/cd/T/rcpt-1")', p)
        self.assertNotIn('(subpath "/private/tmp")', p); self.assertNotIn('(allow file-write* (subpath "/private/var/folders")', p)
        self.assertGreater(p.index('(deny file-write* (regex #"/kontor-'), p.index("(allow file-write*"))
        self.assertGreater(p.index('C/(clang|org'), p.index("(allow file-write*"))                # nor into the compilers' modules among the caches

    def test_dates_in_words_amounts_and_the_newest_first(self):
        f = R.read_fields("Händler\n1 150,00 150,00\nRechnung vom 3. Oktober 2026\nGesamt 150,00 €")
        self.assertEqual((f["total"], f["amounts"], f["dates"]), (150.0, [150.0], ["2026-10-03"]))       # a quantity before a price is no thousand
        self.assertEqual(R.read_fields("Invoice October 3, 2026")["dates"], ["2026-10-03"])
        self.assertEqual(R.read_fields("Datum 03/10/2026")["dates"], ["2026-10-03"])
        self.assertEqual(R.read_fields("Summe 1\u202f150,00")["total"], 1150.0)
        subs = [{"id": i, "date": "%d-%02d-15" % (y, m), "amount": -12.99, "name": "Abo", "purpose": ""} for i, (y, m) in enumerate((y, m) for y in (2024, 2025, 2026) for m in range(1, 13))]
        got = R.candidates({"total": 12.99}, subs)
        self.assertEqual([c["tx"]["date"] for c in got][:2], ["2026-12-15", "2026-11-15"])        # alike: the newest first
        got = R.candidates(R.read_fields("Abo\n3. Oktober 2026\nSumme 12,99"), subs)
        self.assertEqual(got[0]["tx"]["date"], "2026-10-15")

    def test_what_the_helper_returns_is_checked(self):
        with mock.patch.object(R.sys, "platform", "darwin"), mock.patch.object(R, "_helper", return_value="/x/receipt_ocr"):
            for out, ok in ((b'{"text": "Summe 5,00", "how": "pdf"}', True), (b'{"text": 5, "how": "pdf"}', False), (b"not json", False),
                            (b'{"text": "x", "how": "magic"}', False)):
                with mock.patch.object(R.subprocess, "run", return_value=mock.Mock(returncode=0, stdout=out)) as run:
                    if ok:
                        self.assertEqual(R.text_of(b"%PDF", "/d"), {"text": "Summe 5,00", "how": "pdf"})
                        cmd = run.call_args[0][0]
                        self.assertEqual(cmd[:2], [R.SANDBOX, "-p"]); self.assertEqual(run.call_args[1]["env"]["PATH"], "/usr/bin:/bin")
                        work = run.call_args[1]["cwd"]          # its own folder of the run, gone afterwards
                        self.assertEqual(run.call_args[1]["env"]["TMPDIR"], work); self.assertIn("/rcpt-", work); self.assertFalse(R.os.path.exists(work))
                    else:
                        with self.assertRaises(R.TextUnavailable):
                            R.text_of(b"%PDF", "/d")
            with mock.patch.object(R.subprocess, "run", side_effect=R.subprocess.TimeoutExpired("x", 1)):
                with self.assertRaises(R.TextUnavailable):
                    R.text_of(b"%PDF", "/d")

    def test_page_pictures_are_checked(self):
        """A PDF's pages as pictures: the helper's word "pictures", every picture a JPEG within its size, pages in order --
        anything else is left out, a broken answer is no answer."""
        import base64, json
        jpeg = lambda t: base64.b64encode(b"\xff\xd8\xff" + t).decode()
        out = json.dumps({"pages": [{"n": 1, "jpeg": jpeg(b"eins")}, {"n": 1, "jpeg": jpeg(b"noch einmal 1")}, {"n": 2, "jpeg": base64.b64encode(b"GIF89a").decode()},
                                    {"n": 3, "jpeg": "kein base64!"}, {"n": 4, "jpeg": jpeg(b"vier")}, {"n": 9, "jpeg": jpeg(b"zu weit")}], "count": 4, "cut": False}).encode()
        with mock.patch.object(R.sys, "platform", "darwin"), mock.patch.object(R, "_helper", return_value="/x/receipt_ocr"):
            with mock.patch.object(R.subprocess, "run", return_value=mock.Mock(returncode=0, stdout=out)) as run:
                got = R.pictures_of(b"%PDF", "/d")
                self.assertEqual(run.call_args[0][0][-1], "pictures")
            self.assertEqual([(p["n"], p["jpeg"]) for p in got["pages"]], [(1, b"\xff\xd8\xffeins"), (4, b"\xff\xd8\xffvier")])
            self.assertEqual((got["count"], got["cut"]), (4, False))
            for bad in (b"not json", b'{"pages": 5, "count": 1}', b'{"pages": []}'):
                with mock.patch.object(R.subprocess, "run", return_value=mock.Mock(returncode=0, stdout=bad)):
                    with self.assertRaises(R.TextUnavailable):
                        R.pictures_of(b"%PDF", "/d")
            with mock.patch.object(R.subprocess, "run", return_value=mock.Mock(returncode=0, stdout=b"{}")) as run:
                with self.assertRaises(R.TextUnavailable):
                    R.pictures_of(b"%PDF", "/d")
                self.assertEqual(run.call_args[0][0][-1], "pictures")


if __name__ == "__main__":
    unittest.main()
