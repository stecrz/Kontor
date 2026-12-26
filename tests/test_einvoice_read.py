"""Electronic invoices received (EN 16931): what Kontor reads of them -- XRechnung as XML (CII, UBL Invoice and CreditNote) and the
XML in a ZUGFeRD or Factur-X PDF --, to the cent; the sums worked out again; what does not add up shown and used for nothing;
damaged and hostile files refused; the receipts they are (their kind, date, facts; the PDF's text compared with them) and the
page that shows them. All of them are made up (tests/einvoices.py)."""
import base64
import json
import os
import random
import re
import shutil
import sys
import tempfile
import time
import unittest
from datetime import date, timedelta
from decimal import Decimal
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..")); sys.path.insert(0, HERE)
__import__("program")  # the program's parts on the path (src/<area>/), also when run alone
import einvoice_read as E     # noqa: E402
import einvoices as X         # noqa: E402
import fixtures as F          # noqa: E402
import i18n                   # noqa: E402
import receipt_text as R      # noqa: E402

BOTH = (X.cii, X.ubl)
c = lambda v: None if v is None else int(v * 100)          # noqa: E731


def read_back(case, inv, got, how):
    """Everything the file said, read again: the amounts to the cent, the texts as written (blanks aside)."""
    flat = lambda s: "\n".join(" ".join(ln.split()) for ln in s.replace("\u00a0", " ").split("\n")).strip()
    case.assertEqual(got["problems"], [], (how, inv["number"]))
    for k in ("number", "date", "type", "currency"):
        case.assertEqual(got[k], inv[k], (how, k))
    want = {k: v or None for k, v in inv["sums"].items()}
    for k in ("net", "gross", "due", "lines", "tax"):
        want[k] = inv["sums"][k]
    want["third"] = sum(inv["third"]) or None
    case.assertEqual({k: c(v) for k, v in got["sums"].items()}, want, how)
    case.assertEqual([[(k["charge"], c(k["amount"]), k["reason"]) for k in x["charges"]] for x in got["lines"]], [[(k["charge"], k["amount"], k["reason"]) for k in x["charges"]] for x in inv["lines"]], how)
    case.assertEqual([(v["cat"], v["rate"] or Decimal(0), c(v["base"]), c(v["tax"])) for v in got["vat"]], [(v["cat"], v["rate"], v["base"], v["tax"]) for v in inv["vat"]], how)
    case.assertEqual([(x["name"], x["text"], x["qty"], x["unit"], x["price"], c(x["net"]), x["cat"], x["rate"] or Decimal(0), x["from"], x["to"]) for x in got["lines"]],
                     [(flat(x["name"]), flat(x["text"]), Decimal(x["qty"]), x["unit"], Decimal(x["price"]), x["net"], x["cat"], x["rate"], x["from"], x["to"]) for x in inv["lines"]], how)
    case.assertEqual([(x["charge"], c(x["amount"]), x["reason"]) for x in got["charges"]], [(x["charge"], x["amount"], x["reason"]) for x in inv["charges"]], how)
    case.assertEqual((got["seller"]["name"], got["buyer"]["name"], got["iban"], got["notes"]), (inv["seller"]["name"], inv["buyer"]["name"], inv["iban"], [flat(n) for n in inv["notes"]]), how)
    case.assertEqual(got["credit"], inv["type"] in ("381", "261"), how)


class Formats(unittest.TestCase):
    """Each format, each kind of invoice -- read exactly."""

    def both(self, inv):
        out = [E.parse(w(inv)) for w in BOTH]
        for got, w in zip(out, BOTH):
            read_back(self, inv, got, w.__name__)
        a, b = (E.facts(g) for g in out)
        self.assertEqual({k: v for k, v in a.items() if k != "syntax"}, {k: v for k, v in b.items() if k != "syntax"})          # (both formats: the same invoice)
        self.assertTrue(E.usable(a))
        json.dumps([a, E.shown(out[0]), E.told(a)])                                     # (all of it can be kept and sent)
        return a, out[0]

    def test_plain(self):
        f, inv = self.both(X.invoice([X.line(100000)]))
        self.assertEqual((f["net"], f["tax"], f["gross"], f["prepaid"], f["due"]), (100000, 19000, 119000, 0, 119000))
        self.assertEqual((f["number"], f["date"], f["seller"], f["iban"], f["credit"]), ("RE-2026-0001", "2026-03-10", "Musterbau & Söhne GmbH", [X.IBANS[0]], False))
        self.assertEqual((f["from"], f["to"]), ("2026-03-05", "2026-03-05"))             # no period: the day delivered
        self.assertEqual(f["vat"], [{"cat": "S", "rate": "19", "base": 100000, "tax": 19000}])
        self.assertEqual((inv["seller"]["vat_id"], inv["seller"]["tax_no"], inv["seller"]["city"], inv["buyer_ref"]), ("DE123456788", "37/123/45678", "Berlin", "04011000-12345-03"))

    def test_when_the_service_was(self):
        """The period of the invoice, else the day delivered, else from the first to the last day of its lines."""
        lines = [X.line(1000, start="2026-01-01", end="2026-01-31"), X.line(1000, start="2026-02-01", end="2026-02-28")]
        self.assertEqual([self.both(X.invoice(lines, **more))[0][k] for more in ({"from": "2026-01-15", "to": "2026-03-31"}, {}, {"delivered": ""}) for k in ("from", "to")],
                         ["2026-01-15", "2026-03-31", "2026-03-05", "2026-03-05", "2026-01-01", "2026-02-28"])
        self.assertEqual([self.both(X.invoice([X.line(1000)], delivered=""))[0][k] for k in ("from", "to")], ["", ""])

    def test_several_rates(self):
        f, _ = self.both(X.invoice([X.line(10000), X.line(20000, 7, name="Buch"), X.line(3333, 7), X.line(5000, 0, "E")],
                                   charges=[{"charge": False, "amount": 1000, "reason": "Rabatt", "cat": "S", "rate": Decimal(19)}, {"charge": True, "amount": 500, "reason": "Porto", "cat": "S", "rate": Decimal(7)}]))
        self.assertEqual([(v["cat"], v["rate"], v["base"], v["tax"]) for v in f["vat"]], [("S", "19", 9000, 1710), ("S", "7", 23833, 1668), ("E", "0", 5000, 0)])
        self.assertEqual((f["net"], f["tax"], f["gross"]), (37833, 3378, 41211))

    def test_credit_note(self):
        """A credit note: UBL's own root, CII's type 381 -- its amounts positive, marked as one; the invoice it is about named."""
        inv = X.invoice([X.line(50000)], type="381", preceding=["RE-2025-0099"])
        self.assertIn(b"<CreditNote ", X.ubl(inv))
        f, got = self.both(inv)
        self.assertEqual((f["credit"], f["gross"], got["preceding"]), (True, 59500, ["RE-2025-0099"]))
        self.assertFalse(self.both(X.invoice([X.line(50000)], type="389"))[0]["credit"])            # written by the customer (§ 14 Abs. 2 UStG): owed all the same
        self.assertTrue(E.parse(X.cii(X.invoice([X.line(50000)], type="389")))["self_billed"])
        self.assertFalse(self.both(X.invoice([X.line(-50000, qty="-1", price="500.00")], type="384"))[0]["credit"])       # a correction: its amounts carry the sign

    def test_reverse_charge_and_free_of_tax(self):
        for cat in ("AE", "K", "G", "E", "O", "Z"):
            f, got = self.both(X.invoice([X.line(250000, 0, cat)]))
            self.assertEqual((f["tax"], f["gross"], [v["cat"] for v in f["vat"]]), (0, 250000, [cat]), cat)
            if cat != "Z":
                self.assertEqual(got["vat"][0]["reason"], X.REASONS[cat])

    def test_prepaid_and_rounding(self):
        """A final invoice with what was paid before: the tax is that of the whole, to pay is the rest."""
        f, _ = self.both(X.invoice([X.line(1000000)], prepaid=595000))
        self.assertEqual((f["tax"], f["gross"], f["prepaid"], f["due"]), (190000, 1190000, 595000, 595000))
        self.assertEqual(self.both(X.invoice([X.line(1000)], prepaid=1190))[0]["due"], 0)
        self.assertEqual(self.both(X.invoice([X.line(1003)], rounding=1))[0]["due"], 1195)

    def test_terms(self):
        inv = X.invoice([X.line(100000)], terms="#SKONTO#TAGE=14#PROZENT=2.00#\n#SKONTO#TAGE=7#PROZENT=3.00#BASISBETRAG=100.00#\nZahlbar innerhalb von 30 Tagen")
        f, got = self.both(inv)
        self.assertEqual(f["skonto"], ["2.00", "3.00"])
        shown = E.shown(got)
        self.assertEqual((shown["terms"], shown["skonto"]), ("Zahlbar innerhalb von 30 Tagen", [{"days": 14, "percent": "2.00", "base": ""}, {"days": 7, "percent": "3.00", "base": "100.00"}]))

    def test_encodings(self):
        inv = X.invoice([X.line(100000, name="Größe – Übermaß")])
        plain = X.ubl(inv)
        for data in (plain, b"\xef\xbb\xbf" + plain, X.ubl(inv, "utf-16"), plain.split(b"?>", 1)[1].strip(), X.ubl(inv).replace(b"UTF-8", b"utf-8")):
            read_back(self, inv, E.parse(data), data[:40])
        inv = X.invoice([X.line(100000, name="Größe Übermaß")])
        for enc in ("ISO-8859-1", "ISO-8859-15", "windows-1252"):
            read_back(self, inv, E.parse(X.cii(inv, enc)), enc)

    def test_a_lines_own_discounts_and_what_is_collected_for_others(self):
        """A line's own discounts and charges are read and explain its amount; an amount collected for others (XRechnung's extension,
        ZUGFeRD EXTENDED) belongs to what is to pay, not to the tax. A UBL invoice that lists its prepayments the same way: once."""
        inv = X.invoice([X.line(390000, qty="10", price="410.00", charges=[{"charge": False, "amount": 40000, "reason": "Rabatt"}, {"charge": True, "amount": 20000, "reason": "Fracht"}])], third=[1996, 1000])
        f, got = self.both(inv)
        self.assertEqual((f["gross"], f["tax"], f["due"]), (464100, 74100, 467096))
        s = E.shown(got)
        self.assertEqual((s["sums"]["third"], s["lines"][0]["charges"][0], s["lines"][0]["reckoned"]), ("29.96", {"charge": False, "amount": "400.00", "reason": "Rabatt"}, ""))
        listed = X.invoice([X.line(100000)], prepaid=20000); listed["third"] = [15000, 5000]                        # (what was paid before, item by item, beside its sum)
        got = E.parse(X.ubl(listed)); self.assertEqual((got["problems"], got["sums"]["third"], got["sums"]["due"]), ([], None, Decimal("990.00")))

    def test_a_lines_discount_that_is_no_amount(self):
        """A line's discount written "1,00": said as a problem, the invoice shown and read out without it."""
        inv = X.invoice([X.line(390000, qty="10", price="410.00", charges=[{"charge": False, "amount": 20000, "reason": "Rabatt"}])])
        for make in (X.cii, X.ubl):
            data = make(inv); self.assertEqual(data.count(b"200.00<"), 1)
            got = E.parse(data.replace(b"200.00<", b"200,00<"))
            self.assertIn(["amount", "charge"], [list(p)[:2] for p in E.facts(got)["problems"]])
            self.assertEqual(E.shown(got)["lines"][0]["charges"][0]["amount"], ""); self.assertFalse(E.usable(E.facts(got)))

    def test_a_line_that_is_not_its_quantity_at_its_price(self):
        """No problem of the invoice -- the norm has such lines (gross prices) --, but said at the line; what a short price leaves open is not."""
        for x, want in ((X.line(100000, qty="1", price="10.00"), "10.00"), (X.line(8000, qty="1", price="67.2269"), "67.23"), (X.line(100000, qty="3", price="333.33"), ""), (X.line(133333, qty="4000", price="0.33"), ""),
                        (X.line(10002, qty="1", price="100.00"), ""), (X.line(10003, qty="1", price="100.00"), "100.00"), (X.line(-5000, qty="1", price="50"), "50.00")):
            _, got = self.both(X.invoice([x, X.line(500000)]))
            self.assertEqual(E.shown(got)["lines"][0]["reckoned"], want, x)
        per = X.cii(X.invoice([X.line(1250, qty="250", price="5.00")])).replace(b"</ram:ChargeAmount>", b"</ram:ChargeAmount><ram:BasisQuantity unitCode=\"C62\">100</ram:BasisQuantity>", 1)
        self.assertEqual(E.shown(E.parse(per))["lines"][0]["reckoned"], "")                      # (5.00 per 100)
        self.assertEqual(E.shown(E.parse(per.replace(b">100<", b">0<")))["lines"][0]["reckoned"], "")          # (per none: nothing to work out)

    def test_line_of_a_heading_is_not_added(self):
        """EXTENDED: a line that is only a heading or a sum of others counts for nothing."""
        data = X.cii(X.invoice([X.line(1000), X.line(2000)], profile="extended"))
        head = b"<ram:IncludedSupplyChainTradeLineItem><ram:AssociatedDocumentLineDocument><ram:LineID>0</ram:LineID><ram:LineStatusReasonCode>GROUP</ram:LineStatusReasonCode></ram:AssociatedDocumentLineDocument><ram:SpecifiedLineTradeSettlement>" \
               b"<ram:SpecifiedTradeSettlementLineMonetarySummation><ram:LineTotalAmount>30.00</ram:LineTotalAmount></ram:SpecifiedTradeSettlementLineMonetarySummation></ram:SpecifiedLineTradeSettlement></ram:IncludedSupplyChainTradeLineItem>"
        got = E.parse(data.replace(b"<rsm:SupplyChainTradeTransaction>", b"<rsm:SupplyChainTradeTransaction>" + head))
        self.assertEqual((len(got["lines"]), got["problems"]), (2, []))

    def test_no_invoice_but_a_help_for_booking(self):
        for profile in E.PARTIAL:
            got = E.facts(E.parse(X.cii(X.invoice([X.line(1000)], profile=profile))))
            self.assertEqual((got["problems"], E.usable(got)), ([["partial"]], False), profile)


    def test_what_is_no_invoice_for_the_tax(self):
        """A pro forma invoice, one marked as a test, a credit note whose amounts are negative (nobody can tell who pays whom): shown, never used."""
        for inv, said in ((X.invoice([X.line(100000)], type="325"), "Proforma"), (X.invoice([X.line(-100000)], type="381"), "wer wem zahlt")):
            for w in BOTH:
                got = E.parse(w(inv)); self.assertFalse(E.usable(E.facts(got)), said); self.assertIn(said, E.problem_texts(got["problems"])[0])
        got = E.parse(X.cii(X.invoice([X.line(100000)], test=True))); self.assertEqual(got["problems"], [["test"]])
        self.assertEqual(E.parse(X.cii(X.invoice([X.line(-100000)], type="384")))["problems"], [])                  # (a correction may be negative)


class DoesNotAddUp(unittest.TestCase):
    """What is wrong is said, and nothing of such an invoice is used."""

    def problems(self, data):
        got = E.parse(data); f = E.facts(got)
        self.assertEqual(E.usable(f), not got["problems"])
        for lang in ("de", "en"):
            i18n.set_lang(lang)
            for text in E.told(f)["problems"]:
                self.assertNotIn("er_", text); self.assertNotRegex(text, r"\{\d\}|None")
        i18n.set_lang("de")
        E.shown(got)
        return got["problems"]

    def test_each_sum(self):
        base = lambda **sums: X.invoice([X.line(100000), X.line(5000, 7)], prepaid=1000, sums=sums)
        ok = base()["sums"]
        for k, what in (("lines", "lines"), ("net", "net"), ("tax", "tax"), ("gross", "gross"), ("due", "due"), ("prepaid", "due"), ("allowances", "allowances"), ("charges", "charges")):
            for off in (1, -1, 100000):
                if ok[k] + off < 0 and k in ("allowances", "charges"):
                    continue
                for w in BOTH:
                    got = self.problems(w(base(**{k: ok[k] + off})))
                    self.assertIn(what, [p[1] for p in got if p[0] == "sum"], (k, off, w.__name__, got))
        said = E.told(E.facts(E.parse(X.cii(base(gross=ok["gross"] + 1)))))["problems"]
        self.assertIn("Brutto: nachgerechnet 1.243,50, angegeben 1.243,51.", said)

    def test_tax_of_a_rate(self):
        def tax(v):
            inv = X.invoice([X.line(100000)], vat=[{"cat": "S", "rate": Decimal(19), "base": 100000, "tax": v}])
            return [self.problems(w(inv)) for w in BOTH]
        self.assertEqual(tax(19000), [[], []]); self.assertEqual(tax(19001), [[], []])          # (rounded per line: a cent)
        self.assertEqual(tax(19100), [[["vat_rate", "19", "190.00", "191.00"]]] * 2)
        # rounded per piece (20 at 28.11, 5.34 of each): what that makes is right, a cent more than it can make is not -- and never more than a euro
        pieces = lambda n, price, cents: [self.problems(w(X.invoice([X.line(n * price, qty=str(n), price="%.2f" % (price / 100))], vat=[{"cat": "S", "rate": Decimal(19), "base": n * price, "tax": cents}]))) for w in BOTH]
        self.assertEqual(pieces(20, 2811, 10680), [[], []]); self.assertEqual(pieces(20, 2811, 10692), [[], []])
        self.assertEqual(pieces(20, 2811, 10693), [[["vat_rate", "19", "106.82", "106.93"]]] * 2)
        self.assertEqual(pieces(100000, 100, 1900100), [[], []]); self.assertEqual(pieces(100000, 100, 1900101), [[["vat_rate", "19", "19000.00", "19001.01"]]] * 2)
        inv = X.invoice([X.line(100000), X.line(100000, 7)], vat=[{"cat": "S", "rate": Decimal(19), "base": 200000, "tax": 38000}, {"cat": "S", "rate": Decimal(7), "base": 0, "tax": 0}])
        self.assertEqual({p[0] for w in BOTH for p in self.problems(w(inv))}, {"vat_lines"})      # the right total, at the wrong rate
        inv = X.invoice([X.line(100000, 0, "AE")], vat=[{"cat": "AE", "rate": Decimal(0), "base": 100000, "tax": 19000}])
        self.assertTrue(all(["tax_free"] in self.problems(w(inv)) for w in BOTH))                 # tax shown where the customer owes it
        inv = X.invoice([X.line(1000)] * 2, vat=[{"cat": "S", "rate": Decimal(19), "base": 1000, "tax": 190}] * 2)
        self.assertTrue(all(["twice"] in self.problems(w(inv)) for w in BOTH))

    def test_missing_and_no_value(self):
        inv = X.invoice([X.line(100000)])
        for cut, want in (((b"<ram:ID>RE-2026-0001</ram:ID>", b""), ["missing", "number"]), ((b"<ram:InvoiceCurrencyCode>EUR", b"<ram:InvoiceCurrencyCode>Euro"), ["missing", "currency"]),
                          ((b">20260310<", b">20260231<"), ["day", "date"]), ((b">20260310<", b">99990101<"), ["day", "date"]), ((b"<ram:GrandTotalAmount>1190.00", b"<ram:GrandTotalAmount>1.190,00"), ["amount", "gross"]),
                          ((b"<ram:GrandTotalAmount>1190.00", b"<ram:GrandTotalAmount>1.19e3"), ["amount", "gross"]), ((b"<ram:GrandTotalAmount>1190.00", b"<ram:GrandTotalAmount>NaN"), ["amount", "gross"]),
                          ((b"<ram:GrandTotalAmount>1190.00", b"<ram:GrandTotalAmount>1190.001"), ["amount", "gross"]), ((b"<ram:GrandTotalAmount>1190.00</ram:GrandTotalAmount>", b""), ["missing", "gross"]),
                          ((b"<ram:RateApplicablePercent>19</ram:RateApplicablePercent>", b"<ram:RateApplicablePercent>-19</ram:RateApplicablePercent>"), ["amount", "rate"])):
            data = X.cii(inv); self.assertIn(cut[0], data)
            self.assertIn(want, self.problems(data.replace(*cut)), want)

    def test_a_lines_discount_that_is_no_amount(self):
        """Said as a problem, and the line shown without a reckoning -- not a crash."""
        inv = X.invoice([X.line(390000, qty="10", price="410.00", charges=[{"charge": False, "amount": 40000, "reason": "Rabatt"}, {"charge": True, "amount": 20000, "reason": "Fracht"}])])
        for w in BOTH:
            for amount in (b">400.00<", b">200.00<"):
                data = w(inv); self.assertEqual(data.count(amount), 1, (w.__name__, amount))
                data = data.replace(amount, b">viel<")
                self.assertIn(["amount", "charge"], self.problems(data), w.__name__)
                line = E.shown(E.parse(data))["lines"][0]
                self.assertEqual((line["reckoned"], sorted(c["amount"] for c in line["charges"])[0]), ("", ""))

    def test_an_amount_in_another_currency(self):
        """An invoice in euros with one sum marked as dollars: whose figure is right nobody can tell -- said, no proposal."""
        for w, one in ((X.ubl, b'<cbc:PayableAmount currencyID="EUR">'), (X.ubl, b'<cbc:TaxInclusiveAmount currencyID="EUR">')):
            data = w(X.invoice([X.line(100000)])); self.assertEqual(data.count(one), 1, one)
            got = [p for p in self.problems(data.replace(one, one.replace(b"EUR", b"USD"))) if p[0] == "currencies"]
            self.assertEqual(len(got), 1, one); self.assertNotIn("er_", E.problem_text(got[0]))
        for w in BOTH:
            self.assertEqual(self.problems(w(X.invoice([X.line(100000)]))), [])

    def test_two_of_one(self):
        """Two totals, two numbers: no other reader may see another amount in the same file -- refused."""
        inv = X.invoice([X.line(100000)])
        for w, one in ((X.cii, b"<ram:GrandTotalAmount>1190.00</ram:GrandTotalAmount>"), (X.cii, b"<ram:ID>RE-2026-0001</ram:ID>"), (X.cii, b'<ram:TaxTotalAmount currencyID="EUR">190.00</ram:TaxTotalAmount>'),
                       (X.ubl, b'<cbc:PayableAmount currencyID="EUR">1190.00</cbc:PayableAmount>'), (X.ubl, b"<cbc:IssueDate>2026-03-10</cbc:IssueDate>")):
            data = w(inv); self.assertEqual(data.count(one), 1, one)
            with self.assertRaises(E.Unreadable) as got:
                E.parse(data.replace(one, one + one.replace(b"1190", b"1")))
            self.assertEqual(got.exception.code, "twice")

    def test_iban(self):
        inv = X.invoice([X.line(1000)], iban=[X.IBANS[0][:-1] + "2", " ".join(re.findall(".{1,4}", X.IBANS[0].lower()))])          # (a wrong last digit; written with blanks)
        got = E.parse(X.cii(inv))
        self.assertEqual((got["iban"], got["bad_iban"]), ([X.IBANS[0]], [X.IBANS[0][:-1] + "2"]))


class Hostile(unittest.TestCase):
    """The file is foreign: whatever is in it, it is refused quickly, and nothing is loaded, followed or shown as markup."""

    def refused(self, data, *codes):
        t = time.monotonic()
        with self.assertRaises(E.Unreadable) as got:
            E.parse(data)
        self.assertLess(time.monotonic() - t, 8)
        self.assertIn(got.exception.code, codes)
        self.assertNotIn("er_x_", str(got.exception))

    def test_entities_and_document_types(self):
        good = X.ubl(X.invoice([X.line(1000)]))
        head, body = good.split(b"\n", 1)
        bomb = b"<!DOCTYPE x [<!ENTITY a \"" + b"x" * 1000 + b"\">" + b"".join(b"<!ENTITY %c \"%s\">" % (98 + i, b"&%c;" % (97 + i) * 50) for i in range(8)) + b"]>"
        files = b"<!DOCTYPE x [<!ENTITY f SYSTEM \"file:///etc/passwd\">]>"
        for doc in (bomb, files, b"<!DOCTYPE Invoice>", b"<!DOCTYPE Invoice SYSTEM \"http://127.0.0.1:9/x.dtd\">", b"<!DOCTYPE x [<!ENTITY % p SYSTEM \"http://127.0.0.1:9/\"> %p;]>"):
            for use in (b"&i;", b"&f;", b"RE"):
                self.refused(head + doc + body.replace(b"RE-2026-0001", use), "doctype")
            for enc in ("utf-16", "utf-16-le"):
                self.refused((head.replace(b"UTF-8", b"UTF-16") + doc + body).decode().encode(enc), "doctype", "encoding")
        self.refused(head + body.replace(b"RE-2026-0001", b"&nbsp;"), "broken")                 # (an entity nobody declared)
        # an instruction for a style sheet is ignored: nothing asks for it
        self.assertEqual(E.parse(head + b"<?xml-stylesheet href=\"http://127.0.0.1:9/a.xsl\"?>" + body)["problems"], [])

    def test_too_large_too_deep_too_many(self):
        good = X.cii(X.invoice([X.line(1000)]))
        self.refused(b"<" + b"x" * (E.MAX_XML + 1), "big")
        deep = b"<ram:Name>" * 5000 + b"</ram:Name>" * 5000
        self.refused(good.replace(b"<rsm:SupplyChainTradeTransaction>", b"<rsm:SupplyChainTradeTransaction>" + deep), "deep")
        self.refused(good.replace(b"<rsm:SupplyChainTradeTransaction>", b"<rsm:SupplyChainTradeTransaction>" + b"<ram:X/>" * (E.MAX_ELEMENTS + 1)), "big")
        line = re.search(rb"<ram:IncludedSupplyChainTradeLineItem>.*</ram:IncludedSupplyChainTradeLineItem>", good).group(0)
        self.refused(good.replace(line, line * (E.MAX_LINES + 1)), "big")
        with mock.patch.object(E, "MAX_SECONDS", -1):
            self.refused(good, "slow")

    def test_a_text_too_long_is_not_cut(self):
        good = X.cii(X.invoice([X.line(1000)]))
        self.refused(good.replace(b"RE-2026-0001", b"RE-2026-0001" + b"7" * E.MAX_TEXT), "big")

    def test_wrong_encoding(self):
        text = X.cii(X.invoice([X.line(1000, name="Größe")])).decode()
        self.refused(text.encode("latin-1"), "encoding")                                       # it says UTF-8 and is not
        self.refused(text.replace("UTF-8", "UTF-7").encode(), "encoding")
        self.refused(text.replace("UTF-8", "rot13").encode(), "encoding")
        self.refused(text.encode("utf-16-le"), "encoding")                                     # UTF-16 without its mark
        self.refused(b"\xff\xfe" + text.encode("utf-16-le")[:-1], "encoding")
        self.refused(text.replace("Größe", "Gr\ufffeöße").encode("utf-8"), "broken")            # (a sign XML does not allow)

    def test_no_invoice(self):
        for data, code in ((b"", "empty"), (b"  \n", "empty"), (b"hello", "broken"), (b"<html><body/></html>", "other"), (b"\x00\x01\x02", "encoding"), (b"%PDF-1.7", "broken"),
                           (b'<CrossIndustryDocument xmlns="urn:ferd:CrossIndustryDocument:invoice:1p0"/>', "old"), (b'<Invoice xmlns="urn:example:other"/>', "other"), (b"<Invoice/>", "other")):
            self.refused(data, code)
        good = X.ubl(X.invoice([X.line(1000)]))
        for cut in (len(good) // 2, len(good) - 5, 200):
            self.refused(good[:cut], "broken")
        self.refused(good + b"<x/>", "broken")

    def test_foreign_words_count_for_nothing(self):
        """An element with the right name in a foreign namespace is none of the invoice's."""
        good = X.ubl(X.invoice([X.line(1000)]))
        got = E.parse(good.replace(b"<cbc:IssueDate>", b"<x:PayableAmount xmlns:x=\"urn:x\">9.99</x:PayableAmount><cbc:IssueDate>"))
        self.assertEqual((got["problems"], c(got["sums"]["due"])), ([], 1190))

    def test_texts_are_only_texts(self):
        """Control and direction marks go (one could make a number read as another), the rest stays as written."""
        inv = X.invoice([X.line(1000, name="<img src=x onerror=alert(1)>", text="a\u202e00,1\u200b b\u0085c\u2028d")], number="RE\u202e1002")
        got = E.shown(E.parse(X.cii(inv)))
        self.assertEqual((got["number"], got["lines"][0]["name"], got["lines"][0]["text"]), ("RE1002", "<img src=x onerror=alert(1)>", "a00,1 bc d"))
        self.assertEqual(len(E.shown(E.parse(X.cii(X.invoice([X.line(1000, name="x" * 5000)]))))["lines"][0]["name"]), 302)

    def test_what_is_kept_is_little(self):
        """The facts: amounts, number, dates, who, accounts -- none of its lines, notes or addresses."""
        inv = X.invoice([X.line(1000, name="Geheime Leistung")], notes=["Vertrauliche Notiz"], number="N" * 5000)
        inv["seller"]["name"] = "S" * 5000
        kept = json.dumps(E.facts(E.parse(X.cii(inv))))
        self.assertLess(len(kept), 1500)
        for word in ("Geheime", "Vertrauliche", "Beispielweg", "Erika", "Testverwaltung"):
            self.assertNotIn(word, kept)


class InPDF(unittest.TestCase):
    """The XML in a ZUGFeRD or Factur-X PDF, taken out by the receipt reader (here its stand-in) -- and its text compared with it."""

    def setUp(self):
        p = mock.patch.object(R, "_ask", X.helper); p.start(); self.addCleanup(p.stop)

    def test_out_of_the_pdf(self):
        inv = X.invoice([X.line(100000), X.line(2000, 7)], prepaid=5000)
        for name in E.EMBEDDED:
            got = R.invoices_of(X.zugferd(inv, name), "")
            self.assertEqual((got["pages"], [f["name"] for f in got["files"]]), (1, [name]))
            read_back(self, inv, E.inside(got["files"]), name)
        self.assertEqual(R.invoices_of(X.pdf([("rechnung.xml", X.cii(inv))]), "")["files"], [])         # another name: no invoice of the standards
        self.assertEqual(R.invoices_of(X.pdf([]), "")["files"], [])
        two = R.invoices_of(X.pdf([("factur-x.xml", X.cii(inv)), ("xrechnung.xml", X.ubl(inv))]), "")["files"]
        with self.assertRaises(E.Unreadable) as e:
            E.inside(two)
        self.assertEqual(e.exception.code, "twice")

    def test_the_helpers_answer_is_checked(self):
        """What the reader says is not taken on trust: another name, too many, too large, no JSON."""
        f = lambda name="factur-x.xml", data="PHg+": {"name": name, "data": data}
        for answer in (None, b"", b"no json", b"[]", b"{}", b'{"files": 1, "pages": 1}', json.dumps({"files": [f("../../x.xml")], "pages": 1}).encode(), json.dumps({"files": [f()] * 5, "pages": 1}).encode(),
                       json.dumps({"files": [f(data="***")], "pages": 1}).encode(), json.dumps({"files": [f(data=5)], "pages": 1}).encode(), json.dumps({"files": [f()], "pages": "1"}).encode()):
            with mock.patch.object(R, "_ask", lambda *a, answer=answer, **k: answer), self.assertRaises(R.TextFailed, msg=answer):
                R.invoices_of(b"%PDF", "")
        with mock.patch.object(R, "_ask", lambda *a, **k: b'{"files": [], "pages": 1, "big": true}'), self.assertRaises(E.Unreadable) as x:       # (one is in it, too large: said)
            R.invoices_of(b"%PDF", "")
        self.assertEqual(x.exception.code, "big")
        with mock.patch.object(R, "_ask", lambda *a, **k: json.dumps({"files": [f(data=base64.b64encode(b"x" * 11).decode())], "pages": 1}).encode()), mock.patch.object(R, "MAX_EMBEDDED", 10), self.assertRaises(R.TextFailed):
            R.invoices_of(b"%PDF", "")

    def test_text_against_data(self):
        inv = X.invoice([X.line(100000)], prepaid=10000)
        f, text = E.facts(E.parse(X.cii(inv))), "\n".join(X.visible(inv))
        self.assertEqual(E.compare(f, text), [])
        for was, now, what in (("RE-2026-0001", "RE-2026-0007", "number"), ("10.03.2026", "11.03.2026", "date"), ("1.190,00", "1.109,00", "gross"), ("1.090,00", "1.091,00", "due"), ("DE02", "DE03", "iban")):
            self.assertIn(was, text)
            self.assertEqual(E.compare(f, text.replace(was, now)), [what], was)
        # the number whole (RE-1 is not in RE-15), whatever dashes and blanks the PDF makes of it; a day however it is written
        n = lambda number, said: E._number_there(number, said)
        self.assertTrue(n("RE-2026-0001", "Rechnung RE‑2026–0001 vom")); self.assertTrue(n("RE-2026-0001", "Nr.RE - 2026 - 0001Datum")); self.assertTrue(n("R7A", "r7a."))
        self.assertFalse(n("RE-2026-0001", "RE-2026-00015")); self.assertFalse(n("R7A", "R7AB")); self.assertFalse(n("17", "Rechnung 117")); self.assertFalse(n("17", "Rechnung 170"))
        for day in ("10-03-2026", "10. 03. 2026", "10 mars 2026", "10 marzo 2026", "10/03/2026", "2026-03-10", "10. März 2026"):
            self.assertEqual(E.compare(f, text.replace("10.03.2026", day)), [], day)
        for day in ("10-04-2026", "11 mars 2026", "10. April 2026", "10 mars 2025", "10 Dezember 2026", "110-03-2026"):
            self.assertEqual(E.compare(f, text.replace("10.03.2026", day)), ["date"], day)
        self.assertEqual(E.compare(f, ""), []); self.assertEqual(E.compare(f, "Scan"), [])          # no text to compare: nothing said
        self.assertEqual(E.compare(f, "Rechnung RE-2026-0001 vom 10. März 2026, Seite 1 von 40", cut=True), [])      # not all of it read: only what stands on the first page
        self.assertEqual(E.told(dict(f, differs=["number", "date", "gross", "iban"]))["differs"], ["Rechnungsnummer RE-2026-0001", "Rechnungsdatum 10.03.2026", "Brutto 1.190,00", "IBAN " + X.IBANS[0]])

    def test_an_account_in_the_data_that_no_page_shows(self):
        """A second IBAN only the data holds: money could go to an account nobody saw."""
        inv = X.invoice([X.line(100000)], iban=[X.IBANS[0]])
        text = "\n".join(X.visible(inv))
        f = E.facts(E.parse(X.cii(X.invoice([X.line(100000)], iban=[X.IBANS[0], X.IBANS[1]]))))
        self.assertEqual(E.compare(f, text), ["iban"])
        self.assertEqual(E.compare(f, text + "\noder " + X.IBANS[1]), [])

    def test_amounts_as_people_write_them(self):
        inv = X.invoice([X.line(100000)]); f = E.facts(E.parse(X.cii(inv)))
        rest = "Rechnung RE-2026-0001 vom 10.03.2026 IBAN " + X.IBANS[0] + " Summe "
        for amount in ("1.190,00 €", "1190,00", "1 190,00", "1\u00a0190,00", "1'190.00", "1,190.00", "1.190,- €", "EUR 1190,00.", "1190.00"):
            self.assertEqual(E.compare(f, rest + amount), [], amount)
        for amount in ("11.190,00 €", "1.190,01", "2.1190,00", "1.190,005", "190,00", "1.1900"):
            self.assertEqual(E.compare(f, rest + amount), ["gross"], amount)


class _Store:
    def __init__(self, d):
        self.data_dir, self._d = d, {}
        os.makedirs(d, exist_ok=True)

    def load(self, name, default=None):
        return json.loads(self._d[name]) if name in self._d else default

    def save(self, name, obj):
        self._d[name] = json.dumps(obj)


class AsReceipts(unittest.TestCase):
    """An electronic invoice as a receipt: stored as it is, read once in the background, its facts kept beside the proposal."""

    def setUp(self):
        import receipts
        self.receipts = receipts
        for what in (mock.patch.object(R, "_ask", X.helper), mock.patch.object(receipts, "READS_HERE", True)):
            what.start(); self.addCleanup(what.stop)
        self.base = tempfile.mkdtemp(prefix="kontor-er-"); self.addCleanup(shutil.rmtree, self.base, True)
        self.store = _Store(os.path.join(self.base, "data"))
        self.text = lambda data: R.text_of(data, "")["text"]
        self.invoices = lambda data: R.invoices_of(data, "")

    def bl(self):
        return self.receipts.Belege(self.store, {"receipts": {"folder": os.path.join(self.base, "Belege")}})

    def add(self, name, data, i=1):
        return self.bl().add_bytes({"id": i, "date": "2026-03-20", "amount": -1190.0, "name": "Musterbau", "account": "a", "entity": "e"}, name, data)

    def test_xml_is_a_receipt(self):
        inv = X.invoice([X.line(100000)]); data = X.ubl(inv)
        e = self.add("rechnung.xml", data)
        with open(self.bl().full_path(e), "rb") as f:
            self.assertEqual(f.read(), data)                                               # the original, byte for byte
        self.assertEqual(len(self.bl().to_read(text=False)), 1)                            # (read without a receipt reader, too)
        self.assertEqual(self.bl().read_hints(None, text=False), 1)
        h = self.bl().hints()[e["id"]]
        self.assertEqual((h["kind"], h["date"], h["einvoice"]["gross"], h["einvoice"]["number"]), ("invoice", "2026-03-10", 119000, "RE-2026-0001"))
        self.assertEqual(self.bl().to_read(), []); self.assertEqual(self.bl().read_hints(self.text, invoices=self.invoices), 0)
        with open(self.bl().full_path(e), "wb") as f:                                      # another invoice at its place: read anew
            f.write(X.ubl(X.invoice([X.line(200000)])))
        self.assertEqual(self.bl().read_hints(None, text=False), 1)
        self.assertEqual(self.bl().hints()[e["id"]]["einvoice"]["gross"], 238000)

    def test_xml_that_is_none(self):
        """Any other .xml, a damaged one: stored all the same, with why it is not read -- no kind, no date from it."""
        for i, (data, code) in enumerate(((b"<a>b</a>", "other"), (X.cii(X.invoice([X.line(1000)]))[:-30], "broken"), (b"<!DOCTYPE a><a/>", "doctype")), 1):
            e = self.add("x%d.xml" % i, data, i)
            self.bl().read_hints(None, text=False)
            h = self.bl().hints()[e["id"]]
            self.assertEqual((h["einvoice"], h["date"]), ({"error": code}, ""), code)
        self.assertEqual(self.bl().to_read(), [])

    def test_wrong_sums_propose_nothing(self):
        e = self.add("x.xml", X.cii(X.invoice([X.line(1000)], sums={"gross": 9999})))
        self.bl().read_hints(None, text=False)
        h = self.bl().hints()[e["id"]]
        self.assertEqual((h["date"], bool(h["einvoice"]["problems"])), ("", True))

    def test_pdf(self):
        inv = X.invoice([X.line(100000)])
        a = self.add("a.pdf", X.zugferd(inv), 1)
        b = self.add("b.pdf", X.zugferd(inv, text=[t.replace("1.190,00", "1.910,00") for t in X.visible(inv)]), 2)          # the page says something else
        n = self.add("c.pdf", X.pdf([], X.visible(inv)), 3)                                       # a plain PDF: read as ever
        self.assertEqual(self.bl().read_hints(self.text, invoices=self.invoices), 3)
        h = self.bl().hints()
        self.assertEqual((h[a["id"]]["einvoice"]["differs"], h[b["id"]]["einvoice"]["differs"]), ([], ["gross"]))
        self.assertEqual((h[a["id"]]["date"], h[n["id"]]["date"], h[n["id"]].get("einvoice")), ("2026-03-10", "2026-03-10", None))
        self.assertEqual(self.bl().to_read(), [])

    def test_pdf_read_before_is_asked_once_more(self):
        """A PDF read before Kontor knew electronic invoices is asked for one -- its text is not read again where it holds none."""
        plain, with_xml = self.add("a.pdf", X.pdf([], ["Vertrag"]), 1), self.add("b.pdf", X.zugferd(X.invoice([X.line(100000)])), 2)
        self.bl().read_hints(self.text)                                                        # (as before: no question for an invoice)
        kept = self.store.load(self.receipts.HINTS)["by_id"]
        old = {k: {x: y for x, y in v.items() if x in ("path", "kind", "date")} for k, v in kept.items()}
        old[plain["id"]].update(kind="document", date=""); self.store.save(self.receipts.HINTS, {"by_id": old})
        asked = []
        self.bl().read_hints(lambda d: asked.append(1) or self.text(d), invoices=self.invoices)
        h = self.bl().hints()
        self.assertEqual((h[plain["id"]], h[with_xml["id"]]["einvoice"]["gross"], len(asked)), ({"kind": "document", "date": ""}, 119000, 1))
        self.assertEqual(self.bl().to_read(), [])

    def test_a_pdf_the_reader_cannot_be_asked(self):
        """No answer to the question for the XML: its text proposes as ever, and it is asked again on another day -- three times."""
        def none(data):
            raise R.TextFailed("x")
        e = self.add("a.pdf", X.zugferd(X.invoice([X.line(100000)])))
        for d in range(1, 6):
            self.bl().read_hints(self.text, today=date(2026, 3, d), invoices=none)
            self.assertEqual(self.bl().hints()[e["id"]], {"kind": "invoice", "date": "2026-03-10"})
            self.assertEqual(self.bl().to_read(date(2026, 3, d)), [])
        self.assertEqual(self.store.load(self.receipts.HINTS)["by_id"][e["id"]]["look"], 3)

    def test_a_pdf_without_readable_text(self):
        """Its text cannot be read (it took too long): what its data say counts all the same -- said that nobody compared them, and
        tried again on two more days; a long one: compared in part, said so."""
        def none(data):
            raise R.TextFailed("x")
        a, b = self.add("a.pdf", X.zugferd(X.invoice([X.line(100000)])), 1), self.add("b.pdf", X.pdf([], ["Rechnung"]), 2)
        self.bl().read_hints(none, invoices=self.invoices)
        h = self.bl().hints()
        self.assertEqual((h[a["id"]]["date"], h[a["id"]]["einvoice"]["differs"], b["id"] in h), ("2026-03-10", [], False))
        self.assertIn("nicht mit den Daten verglichen", E.told(h[a["id"]]["einvoice"])["compared"])
        self.bl().remove(b["id"], True); day = date.today()
        self.assertEqual(self.bl().to_read(), [])
        self.assertEqual(len(self.bl().to_read(day + timedelta(days=1))), 1)
        self.bl().read_hints(none, today=day + timedelta(days=1), invoices=self.invoices)
        self.bl().read_hints(self.text, today=day + timedelta(days=2), invoices=self.invoices)                       # (now it can be read)
        self.assertEqual(self.bl().hints()[a["id"]]["einvoice"].get("compared"), None); self.assertEqual(self.bl().to_read(day + timedelta(days=9)), [])
        c = self.add("c.pdf", X.zugferd(X.invoice([X.line(200000)])), 3)
        for k in range(5):
            self.bl().read_hints(none, today=day + timedelta(days=10 + k), invoices=self.invoices)
        self.assertEqual((self.store.load(self.receipts.HINTS)["by_id"][c["id"]]["look"], self.bl().to_read(day + timedelta(days=30))), (3, []))
        long = self.add("d.pdf", X.zugferd(X.invoice([X.line(300000)])), 4)
        self.bl().read_hints(self.text, invoices=lambda d: dict(self.invoices(d), pages=40))
        self.assertIn("Nur Nummer und Datum", E.told(self.bl().hints()[long["id"]]["einvoice"])["compared"])

    def test_a_pdf_given_up_before(self):
        """A PDF the reader failed on three times before Kontor knew electronic invoices: asked for one once -- found, it counts."""
        a, b = self.add("a.pdf", X.zugferd(X.invoice([X.line(100000)])), 1), self.add("b.pdf", X.pdf([], ["Rechnung"]), 2)
        self.store.save(self.receipts.HINTS, {"by_id": {e["id"]: {"failed": 3, "at": "2026-01-01", "path": e["path"]} for e in (a, b)}})

        def none(data):
            raise R.TextFailed("x")
        self.assertEqual(self.bl().read_hints(none, invoices=self.invoices), 2)
        self.assertEqual((self.bl().hints()[a["id"]]["einvoice"]["gross"], b["id"] in self.bl().hints()), (119000, False))
        self.assertEqual([e["id"] for e in self.bl().unread(date.today() + timedelta(days=1))], [a["id"]])           # (only its page, to compare)


class Randomly(unittest.TestCase):
    """Invoices by chance (tests/einvoices.py) -- some by hand, the night many (nightly.yml)."""

    def test_random_invoices_read_back(self):
        """Written as CII and as UBL, read back: every amount, rate, date and text as it was, to the cent; its sums add up, its
        facts agree with them, and a page that says the same differs in nothing."""
        for seed in F.fuzz_seeds("E-Rechnungen gelesen"):
            inv = X.some(seed)
            for w in BOTH:
                with self.subTest(seed=seed, format=w.__name__), F.case(seed):
                    got = E.parse(w(inv))
                    read_back(self, inv, got, w.__name__)
                    f = E.facts(got)
                    self.assertEqual((f["net"] + f["tax"], sum(v["tax"] for v in f["vat"]), f["gross"] - f["prepaid"] + inv["sums"]["rounding"] + sum(inv["third"])), (f["gross"], f["tax"], f["due"]))
                    self.assertEqual(E.compare(f, "\n".join(X.visible(inv))), [])
                    json.dumps([E.shown(got), E.told(f)])

    def test_random_invoices_find_their_transaction(self):
        """Among random transactions the one that paid it stands first: with its number in the purpose as a bank writes it, with the
        issuer's IBAN, or by the amount alone -- to pay, or less its discount --, never one of another invoice of the same issuer."""
        for seed in F.fuzz_seeds("E-Rechnung findet ihren Umsatz"):
            r = random.Random("Umsatz %s" % seed); inv = X.some(seed); inv["number"] = "%s%d-%04d" % (r.choice(("RE", "", "R-", "INV/")), r.randrange(2020, 2030), r.randrange(10000))
            with self.subTest(seed=seed), F.case(seed):
                f = E.facts(E.parse(r.choice(BOTH)(inv)))
                if not f["due"] and not f["gross"]:
                    continue
                want = E.fields(f); json.dumps(want)
                self.assertEqual(want["totals"][0], abs(f["due"] or f["gross"]) / 100)
                sign = 1 if want["credit"] else -1
                day = lambda a, b: (date.fromisoformat(f["date"]) + timedelta(days=r.randint(a, b))).isoformat()
                spelled = lambda n: r.choice((n, n.lower(), re.sub(r"[^0-9A-Za-z]", " ", n), re.sub(r"[^0-9A-Za-z]", "", n)))
                pay = r.choice([want["totals"][0]] + [float(x) for x in want["discounts"]])
                by = r.choice(("number", "iban", "amount") if f["iban"] else ("number", "amount"))
                known = bool(R._words(f["seller"])) and r.random() < 0.7                        # (the payment names the issuer)
                if by == "number" and r.random() < 0.4 and (known or not R._dated(f["number"])):
                    pay = round(pay * r.uniform(0.1, 0.9), 2) or 0.01                              # (in part)
                mine = {"id": 1, "date": day(0, 45), "amount": sign * pay, "name": f["seller"] if known else "Zahlung", "purpose": "Rechnung %s Danke" % spelled(inv["number"]) if by == "number" else "Danke",
                        "counter_iban": r.choice(f["iban"]) if by == "iban" else ""}
                near = [abs(x) for x in want["totals"]] + [float(x) for x in want["discounts"]]
                txs = [mine]
                for i in range(2, r.randrange(3, 40)):
                    amount = round(r.uniform(1, 5000), 2)
                    if any(abs(amount - x) <= max(0.03 * x, 0.1) for x in near):
                        continue
                    txs.append({"id": i, "date": day(-50, 50), "amount": r.choice((-1, 1)) * amount, "name": r.choice(("Zahlung", f["seller"][:20])),
                                "purpose": "Rechnung %s" % r.choice((re.sub(r"[0-9]$", lambda m: str((int(m.group()) + 1) % 10), inv["number"]), inv["number"] + "7", "")), "counter_iban": ""})
                txs = [dict(t, currency=f["currency"]) for t in txs]; r.shuffle(txs)
                got = R.candidates(want, txs)
                self.assertEqual(got[0]["tx"]["id"], 1, (by, mine, got[0]))
                self.assertIn(by if by != "amount" else "discount" if "discount" in got[0]["fits"] else "amount", got[0]["fits"])

    def test_random_wrong_amounts(self):
        """One total changed by chance: never usable. One digit of an amount changed anywhere in the file: never read as another
        amount to pay without a word."""
        for seed in F.fuzz_seeds("E-Rechnungen mit falschem Betrag"):
            r = random.Random(seed); inv = X.some(seed); w = r.choice(BOTH); data = w(inv).decode()
            with self.subTest(seed=seed, format=w.__name__), F.case(seed):
                field, off = r.choice(("lines", "net", "tax", "gross", "due")), r.choice((-1, 1, r.randint(2, 10 ** 6)))
                wrong = dict(inv, sums=dict(inv["sums"], **{field: inv["sums"][field] + off}))
                self.assertFalse(E.usable(E.facts(E.parse(w(wrong)))), (field, off))
                good = E.facts(E.parse(data.encode()))
                spots = [m.start() for m in re.finditer(r"(?<=[>0-9.])[0-9](?=[0-9.]*</(?:ram|cbc):\w*Amount>)", data)]
                at = r.choice(spots); digit = str((int(data[at]) + r.randint(1, 9)) % 10)
                f = E.facts(E.parse((data[:at] + digit + data[at + 1:]).encode()))
                if E.usable(f):                                                      # (a unit price: not one of the invoice's sums)
                    self.assertEqual({k: f[k] for k in ("net", "tax", "gross", "due", "vat")}, {k: good[k] for k in ("net", "tax", "gross", "due", "vat")}, (at, digit))


if __name__ == "__main__":
    unittest.main()
