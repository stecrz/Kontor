"""The letters Kontor writes for a company: the PDF itself (pdf_write.py -- a document any reader opens: every object where the
table says, every stream as long as it says, the text as given in WinAnsi, lines within the margins, page n of m) and the
Dauermietrechnung of a lease (letters.py -- what § 14 (4) UStG asks of an invoice, the amounts of the lease to the cent, a number
given once and never again, the one it replaces named); the service (made only after the click: numbered, written into the
receipt folder without overwriting anything, kept in the register, linked to the property; a preview gives no number and keeps
nothing; never in the demo). All names, addresses, numbers and amounts are made up."""
import hashlib
import json
import os
import random
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import time
import unittest
import zlib
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
__import__("program")  # the program's parts on the path (src/<area>/), also when run alone
import einvoice as E            # noqa: E402
import einvoice_read            # noqa: E402
import fixtures as F            # noqa: E402
import leases                   # noqa: E402
import letters as LT            # noqa: E402
import pdf_fonts as PF         # noqa: E402
import pdf_write as P           # noqa: E402
from i18n import tr             # noqa: E402
from receipts import Belege     # noqa: E402

COMPANY = {"name": "Muster Verwaltung GbR", "short": "MUSTER", "street": "Musterweg 1", "zip": "12345", "city": "Musterstadt",
           "register": "Amtsgericht Musterstadt, GsR 123", "tax_number": "123/456/78901", "bank": "Musterbank",
           "iban": "DE02100100100006820101", "bic": "MUSTDEXX", "email": "post@example.org", "prefix": "mv"}


def lease(**more):
    base = {"id": "l1", "tenant": "Muster Handel GmbH", "address": "Handelsweg 5\n54321 Beispielstadt", "contract": "vom 01.03.2024",
            "start": "2024-03", "units": [{"name": "Laden EG", "kind": "commercial"}, {"name": "Lager", "kind": "storage"}],
            "rents": [{"from": "2024-03", "net": 9500, "utilities": 1200, "heating": 300, "reason": "start"}], "vat": "taxable", "vat_rate": 19}
    base.update(more)
    return leases.normalized(base)


# -- reading a PDF back: only what pdf_write writes (enough to check it; any reader opens more) ---------------------------------
def objects(pdf: bytes):
    """Each object by its number, after the table of where they start has been checked against the bytes."""
    m = re.search(rb"startxref\n(\d+)\n%%EOF\n$", pdf)
    assert m, "no startxref at the end"
    xref = int(m.group(1))
    assert pdf[xref:xref + 5] == b"xref\n", "startxref points elsewhere"
    head = re.match(rb"xref\n0 (\d+)\n", pdf[xref:])
    n = int(head.group(1))
    rows = pdf[xref + head.end():xref + head.end() + 20 * n]
    out = {}
    for i in range(1, n):
        off = int(rows[20 * i:20 * i + 10])
        assert rows[20 * i + 10:20 * i + 20] == b" 00000 n \n", rows[20 * i:20 * i + 20]
        mm = re.match(rb"(\d+) 0 obj\n(.*?)\nendobj\n", pdf[off:], re.S)
        assert mm and int(mm.group(1)) == i, "object %d is not where the table says" % i
        out[i] = mm.group(2)
    assert re.search(rb"trailer\n<< /Size %d /Root \d+ 0 R /Info \d+ 0 R /ID \[<[0-9a-f]{32}> <[0-9a-f]{32}>\] >>" % n, pdf)
    return out


def pages(pdf: bytes):
    """Per page its text runs [(x, y, text, size, bold)] from its content stream, in the order drawn."""
    objs = objects(pdf)
    root = int(re.search(rb"/Root (\d+) 0 R", pdf).group(1))
    tree = int(re.search(rb"/Pages (\d+) 0 R", objs[root]).group(1))
    kids = [int(k) for k in re.findall(rb"(\d+) 0 R", re.search(rb"/Kids \[(.*?)\]", objs[tree]).group(1))]
    assert int(re.search(rb"/Count (\d+)", objs[tree]).group(1)) == len(kids)
    out = []
    for k in kids:
        c = int(re.search(rb"/Contents (\d+) 0 R", objs[k]).group(1))
        mm = re.match(rb"<< /Length (\d+) /Filter /FlateDecode >>\nstream\n(.*)\nendstream$", objs[c], re.S)
        assert mm and int(mm.group(1)) == len(mm.group(2)), "stream length"
        raw = zlib.decompress(mm.group(2))
        runs = []
        for t in re.finditer(rb"BT /F([12]) ([\d.]+) Tf (-?[\d.]+) (-?[\d.]+) Td \(((?:\\.|[^\\)])*)\) Tj ET", raw):
            s = re.sub(rb"\\(.)", rb"\1", t.group(5)).decode("cp1252")
            runs.append((float(t.group(3)), float(t.group(4)), s, float(t.group(2)), t.group(1) == b"2"))
        assert len(runs) == raw.count(b" Tj"), "a text run not read"
        out.append(runs)
    return out


def overlaps(ps, fonts=None) -> list:
    """Text runs of a page that lie over each other (each run's box: its width in the letter's fonts, from a quarter of its size
    below the line to four fifths above) -- none on an invoice."""
    fonts = fonts or P.HELVETICA
    out = []
    for n, runs in enumerate(ps, 1):
        box = [(x, x + P.width(t, size, bold, fonts[1 if bold else 0]), y - size * 0.25, y + size * 0.8, t) for x, y, t, size, bold in runs if t.strip()]
        for i, a in enumerate(box):
            for b in box[i + 1:]:
                if a[0] < b[1] - 0.01 and b[0] < a[1] - 0.01 and a[2] < b[3] - 0.01 and b[2] < a[3] - 0.01:
                    out.append((n, a[4][:30], b[4][:30]))
    return out


def text(pdf: bytes) -> str:
    return "\n".join(r[2] for p in pages(pdf) for r in p)


class Pdf(unittest.TestCase):
    def test_a_page_of_text_reads_back_as_written(self):
        w = P.Writer("Titel – ä", "Muster", created="20261221120000")
        p = w.page()
        p.text(70, 700, "Grüße (auch) \\ „Zitat“ – 1.234,56 € · ok", 11)
        p.text(500, 680, "rechts", 10, bold=True, align="right")
        p.line(70, 600, 500, 600, 0.5)
        pdf = w.bytes()
        self.assertTrue(pdf.startswith(b"%PDF-1.4\n"))
        [runs] = pages(pdf)
        self.assertEqual([r[2] for r in runs], ["Grüße (auch) \\ „Zitat“ – 1.234,56 € · ok", "rechts"])
        self.assertAlmostEqual(runs[1][0] + P.width("rechts", 10, True), 500, places=1)        # its right edge where asked
        self.assertTrue(runs[1][4])
        self.assertEqual(pdf, w.bytes())                                                     # the same input, the same bytes
        info = objects(pdf)[max(objects(pdf))]
        self.assertIn(("/Title <" + (b"\xfe\xff" + "Titel – ä".encode("utf-16-be")).hex() + ">").encode(), info)
        self.assertIn(b"/CreationDate (D:20261221120000)", info)

    def test_what_winansi_cannot_hold_and_controls(self):
        self.assertEqual(P.clean("a\tb\nc\r\x00d\x7f€\u2009x\u00a0y\u2212z😀Ω"), "a b c d€ x y-z??")
        self.assertEqual(P.clean(None), "")
        self.assertEqual((P.clean("Gru\u0308\u00dfe"), P.clean("Re\u0301sume\u0301")), ("Grüße", "Résumé"))          # (as the Mac writes a file's name)
        self.assertEqual(P.width("", 10), 0)
        self.assertAlmostEqual(P.width("Hallo", 10), (722 + 556 + 222 + 222 + 556) / 100)
        self.assertAlmostEqual(P.width("€", 10, True), 5.56)
        # one line of fixed room: as it is where it fits, else cut short with "…" and within the room
        self.assertEqual(P.fit("Kurz", 100, 10), "Kurz")
        for s, most in (("Ein recht langer Name einer Gesellschaft", 80), ("Ä" * 500, 50), ("x" * 3, 6), ("abc", 1), ("", 0)):
            got = P.fit(s, most, 10)
            self.assertLessEqual(P.width(got, 10), most + 1e-6, got)
            self.assertTrue(got == "" or got.endswith("…") and s.startswith(got[:-1]), got)

    def test_lines_wrap_within_the_measure_and_pages_follow(self):
        long = " ".join(["Wort"] * 2000) + " " + "X" * 300
        w = P.Writer()
        f = P.Flow(w, footer=lambda pg, n, m: pg.text(P.PAGE_W - 60, 30, "Seite %d von %d" % (n, m), 8, align="right"))
        f.para(long, 10)
        f.row([("links " * 40, 200, "left", False), ("1.000,00 EUR", 100, "right", True)])
        pdf = f.finish()
        ps = pages(pdf)
        self.assertGreater(len(ps), 1)
        for i, runs in enumerate(ps, 1):
            self.assertEqual(runs[-1][2], "Seite %d von %d" % (i, len(ps)))
            for x, y, s, size, bold in runs[:-1]:
                self.assertGreaterEqual(x, f.left - 0.01)
                self.assertLessEqual(x + P.width(s, size, bold), f.right + 0.01, s)
                self.assertGreaterEqual(y, f.bottom - size)
        words = text(pdf).replace("\n", " ").split()
        self.assertEqual(words.count("Wort"), 2000)
        self.assertEqual("".join(x for x in words if set(x) == {"X"}), "X" * 300)        # the long word broken between letters, whole

    def test_a_long_word_takes_no_long(self):
        """A word without spaces of 20,000 letters (an address pasted whole): wrapped in well under a second, every letter kept."""
        t0 = time.monotonic()
        lines = P.wrap("Ä" * 20000, 100, 10)
        self.assertLess(time.monotonic() - t0, 2.0)
        self.assertEqual("".join(lines), "Ä" * 20000)
        self.assertTrue(all(P.width(x, 10) <= 100 + 1e-6 for x in lines))


class Invoice(unittest.TestCase):
    def test_company_details_and_what_an_invoice_lacks(self):
        c = LT.company(dict(COMPANY, phone=None, prefix=" m v-1 ", junk="x", signature=["x"]))
        self.assertEqual((c["prefix"], c["phone"], c["signature"]), ("MV-1", "", ""))
        for raw, want in (("ΩA", "A"), ("ΣA", "A"), ("Ж1-ä", "1-"), ("mv", "MV"), ("ß", "SS")):       # only what the PDF prints
            self.assertEqual(LT.company(dict(COMPANY, prefix=raw))["prefix"], want)
        self.assertNotIn("junk", c)
        self.assertEqual(LT.missing(c), [])
        self.assertEqual(LT.missing(LT.company({})), ["name", "street", "zip", "city", "tax_number"])
        self.assertEqual(LT.missing(LT.company(dict(COMPANY, tax_number="", vat_id="DE123456789"))), [])
        for junk in (None, "x", 5, [], {"name": {"a": 1}}):
            self.assertIn("name", LT.missing(LT.company(junk)))

    def test_numbers_once_each_by_series_and_year(self):
        self.assertEqual(LT.next_number("MV", 2027, []), "MV-2027-01")
        self.assertEqual(LT.next_number("MV", 2027, ["MV-2027-01", "MV-2027-07", "MV-2026-12", "XY-2027-30", "2027-40", None, 5]), "MV-2027-08")
        self.assertEqual(LT.next_number("", 2027, ["MV-2027-09", "2027-03"]), "2027-04")
        self.assertEqual(LT.next_number("MV", 2027, ["MV-2027-99"]), "MV-2027-100")
        self.assertEqual(LT.number("A-B", 2026, 3), "A-B-2026-03")
        self.assertEqual(LT.next_number("A-B", 2026, ["A-B-2026-03", "A-2026-05"]), "A-B-2026-04")

    def test_what_section_14_asks_stands_in_it(self):
        lz = lease()
        pdf = LT.rent_invoice(LT.company(COMPANY), lz, {"name": "Parkweg", "address": "Parkweg 10, 12345 Musterstadt"}, "2027-01", "MV-2027-02",
                              date(2026, 12, 21), {"number": "MV-2026-03", "date": "2026-02-01", "reason": "Anpassung an den Verbraucherpreisindex"})
        s = text(pdf)
        for want in ("Muster Verwaltung GbR · Musterweg 1 · 12345 Musterstadt", "Muster Handel GmbH", "Handelsweg 5", "54321 Beispielstadt",
                     "Musterstadt, 21. Dezember 2026", "Dauerrechnung Nr. MV-2027-02", "Objekt: Parkweg 10, 12345 Musterstadt",
                     "Mieteinheiten: Laden EG, Lager", "ab Januar 2027", "Miete (netto)", "9.500,00 EUR", "1.200,00 EUR", "300,00 EUR",
                     "Zwischensumme (netto)", "11.000,00 EUR", "zuzüglich Umsatzsteuer 19 %", "2.090,00 EUR", "13.090,00 EUR",
                     "§ 9 UStG", "Steuernummer: 123/456/78901", "IBAN: DE02 1001 0010 0006 8201 01", "Seite 1 von 1",
                     "Sie ersetzt die Dauerrechnung Nr. MV-2026-03 vom 01.02.2026 (Anpassung an den Verbraucherpreisindex)."):
            self.assertIn(want, s.replace("\n", " "), want)
        # without the option: free of tax, no VAT, the total as it is
        free = LT.rent_invoice(LT.company(dict(COMPANY, iban="")), lease(vat="exempt", units=[{"name": "Wohnung 1", "kind": "housing"}]),
                               {"name": "Parkweg"}, "2027-01", "MV-2027-03", date(2026, 12, 21))
        s = text(free)
        self.assertIn("§ 4 Nr. 12 Buchstabe a UStG", s); self.assertNotIn("Umsatzsteuer 19", s); self.assertIn("11.000,00 EUR", s)
        self.assertNotIn("Bankverbindung", s); self.assertNotIn("Sie ersetzt", s); self.assertNotIn("unten genannte Konto", s)
        self.assertNotIn("Musterbank", s); self.assertNotIn("BIC", s)                       # (no account: no bank either)
        self.assertIn("Objekt: Parkweg", s)
        # what cannot be: said, nothing made
        for c, m, err in ((LT.company({}), "2027-01", "company"), (LT.company(COMPANY), "2024-01", "month"), (LT.company(COMPANY), "2027-13", "month"),
                          (LT.company(COMPANY), "", "month"), (LT.company(COMPANY), None, "month")):
            with self.assertRaises(ValueError) as cm:
                LT.rent_invoice(c, lease(), {}, m, "X", date(2026, 12, 21))
            self.assertEqual(str(cm.exception), err)

    def test_when_a_new_one_is_due(self):
        lz = lease(rents=[{"from": "2024-03", "net": 9500, "reason": "start"}, {"from": "2027-02", "net": 9800, "reason": "index"}])
        self.assertEqual(LT.proposal(lz, date(2026, 12, 21), None), "2026-12")             # none yet: from this month
        self.assertEqual(LT.proposal(lease(start="2027-03", rents=[{"from": "2027-03", "net": 1}]), date(2026, 12, 21), None), "2027-03")
        self.assertEqual(LT.proposal(lz, date(2026, 12, 21), "2026-12"), "2027-02")         # the next stage, within three months
        self.assertEqual(LT.reason(lz, "2027-02"), "Anpassung an den Verbraucherpreisindex")
        self.assertIsNone(LT.proposal(lz, date(2026, 10, 1), "2026-12"))                    # (four months ahead: not yet)
        self.assertIsNone(LT.proposal(lz, date(2027, 5, 1), "2027-02"))                     # the last one holds
        self.assertIsNone(LT.proposal(lease(end="2026-06"), date(2026, 12, 21), None))      # ended

    def test_a_changed_amount_or_tax_wants_a_new_one(self):
        """The last one states amounts: corrected in the stage it names (rent, advance, the tax rate, the option given up), a
        new one is due -- from this month, or the last one's own where it lies ahead; the same amounts: none."""
        lz = lease()
        r = leases.rent_in(lz, "2026-12")
        last = {"month": "2026-12", "net": r["total_net"], "vat": r["vat"], "gross": r["gross"]}
        self.assertIsNone(LT.proposal(lz, date(2027, 3, 5), last))
        self.assertIsNone(LT.proposal(lz, date(2027, 3, 5), dict(last, net=r["total_net"] + 0.004)))      # (to the cent)
        for changed in (lease(rents=[{"from": "2024-03", "net": 9900, "utilities": 1200, "heating": 300, "reason": "start"}]),
                        lease(rents=[{"from": "2024-03", "net": 9500, "utilities": 1250, "heating": 300, "reason": "start"}]),
                        lease(vat_rate=7), lease(vat="exempt")):
            with self.subTest(changed=changed["rents"][0], vat=(changed["vat"], changed["vat_rate"])):
                self.assertEqual(LT.proposal(changed, date(2027, 3, 5), last), "2027-03")
                self.assertEqual(LT.proposal(changed, date(2026, 11, 5), last), "2026-12")             # (made ahead: its own month)
                self.assertEqual(LT.reason(changed, "2027-03"), "geänderte Beträge")
        staged = lease(rents=[{"from": "2024-03", "net": 9500, "reason": "start"}, {"from": "2027-04", "net": 9900, "reason": "step"}])
        self.assertEqual(LT.proposal(staged, date(2027, 3, 5), dict(last, net=1)), "2027-04")            # (a stage within three months first)
        self.assertEqual(LT.reason_key(staged, "2027-04"), "step")
        self.assertEqual(LT.reason_key(lease(rents=[{"from": "2024-03", "net": 1}, {"from": "2027-04", "net": 2}]), "2027-04"), "agreement")  # (a stage without one: as read)
        self.assertEqual(LT.reason_key(lz, "2027-04"), "change")                                       # (no stage begins: the amounts changed)
        self.assertIsNone(LT.proposal(lz, date(2027, 3, 5), {"month": "2026-12", "net": "x", "vat": None, "gross": True}))    # (a record without amounts)

    def test_the_recipient_whole_and_within_the_window(self):
        """§ 14 (4) Nr. 1 UStG: the tenant's name and address -- without either, or more than the window holds, no invoice."""
        c = LT.company(COMPANY)
        for bad in (lease(tenant=""), lease(address=""), lease(address="\n".join("Zeile %d" % i for i in range(7))),
                    lease(tenant="Ä" * 190)):
            with self.subTest(tenant=bad["tenant"][:10], address=bad["address"][:20]):
                with self.assertRaises(ValueError) as cm:
                    LT.rent_invoice(c, bad, {"name": "Parkweg"}, "2027-01", "X", date(2026, 12, 21))
                self.assertEqual(str(cm.exception), "recipient")
        self.assertEqual(LT.recipient(lease(address="Handelsweg 5, 54321 Beispielstadt")), ["Muster Handel GmbH", "Handelsweg 5", "54321 Beispielstadt"])
        # what § 14 asks of the company stands whole, however long: wrapped, never cut; the header (a short name) on one line
        long = dict(COMPANY, name="Muster Verwaltungs- und Beteiligungsgesellschaft mbH & Co. KG", city="Musterstadt-Beispielhausen",
                    register="Amtsgericht Musterstadt-Beispielhausen, HRA 12345 B, Komplementärin: Muster Verwaltungs GmbH, Amtsgericht Musterstadt, HRB 6789",
                    management="Geschäftsführer: Erika Beispiel, Max Muster", short="M" * 200)
        pdf = LT.rent_invoice(LT.company(long), lease(), {"name": "Parkweg"}, "2027-01", "MV-2027-01", date(2026, 12, 21))
        flat = "".join(text(pdf).split())
        for v in (long["name"], long["street"], "12345 " + long["city"], long["register"], long["management"], "Steuernummer: " + long["tax_number"]):
            self.assertIn("".join(P.clean(v).split()), flat, v)
        self.assertEqual(len([r for r in pages(pdf)[0] if set(r[2]) <= {"M", "…"} and r[3] == 20]), 1)
        self.assertFalse(overlaps(pages(pdf)))

    def test_random_invoices(self):
        """Random companies, leases and months: the PDF reads back; every amount of the month as the lease asks it (to the cent:
        the parts, their sum, the tax, the total); each line within the margins; the next number is new and one more."""
        for seed in F.fuzz_seeds("Dauerrechnungen"):
            with self.subTest(seed=seed), F.case(seed):
                self.random_case(random.Random(seed))

    def random_case(self, rnd):
        words = ["Muster", "Beispiel", "Österreicher", "Weg", "&", "(GbR)", "„Haus“", "–", "Straße", "123", "Ä" * rnd.randint(1, 80), "x" * 40]
        say = lambda n: " ".join(rnd.choice(words) for _ in range(rnd.randint(1, n)))
        c = LT.company({f: say(6) for f in LT.FIELDS if rnd.random() < 0.9})
        if LT.missing(c):
            with self.assertRaises(ValueError):
                LT.rent_invoice(c, lease(), {}, "2027-01", "X", date(2026, 12, 21))
            c = LT.company(dict(COMPANY, **{k: v for k, v in c.items() if v}))
        k0 = leases.month_key("2023-01") + rnd.randint(0, 40)
        stages = sorted(rnd.sample(range(k0, k0 + 50), rnd.randint(1, 4)))
        units = [{"name": say(4), "kind": rnd.choice(leases.KINDS)} for _ in range(rnd.randint(1, 30))]
        if all(u["kind"] == "housing" for u in units):       # (a home alone is never let with VAT: see below for the option)
            units[0]["kind"] = "commercial"
        lz = leases.normalized({"tenant": say(8), "address": "\n".join(say(5) for _ in range(rnd.randint(0, 4))), "start": leases.month_of(stages[0]),
                                "units": units,
                                "rents": [{"from": leases.month_of(k), "net": rnd.randint(0, 10 ** 7) / 100, "utilities": rnd.choice((0, rnd.randint(0, 10 ** 6) / 100)),
                                           "heating": rnd.choice((0, rnd.randint(0, 10 ** 5) / 100)), "other": rnd.choice((0, 0, rnd.randint(0, 10 ** 5) / 100))} for k in stages],
                                "vat": "exempt" if rnd.random() < 0.4 else "taxable", "vat_rate": rnd.choice((19, 7, 16, 19)),
                                "due_day": rnd.randint(1, 28), "due_workday": rnd.random() < 0.5, "in_advance": rnd.random() < 0.7})
        if any(u["kind"] == "housing" for u in lz["units"]) and lz["vat"] == "taxable":
            lz = leases.normalized(dict(lz, units=[dict(u, kind="commercial") for u in lz["units"]]))
        m = leases.month_of(rnd.randint(stages[0], stages[-1] + 12))
        issued = ["%s-%d-%02d" % (rnd.choice(("MV", "XY", c["prefix"])), rnd.choice((2026, 2027)), rnd.randint(1, 60)) for _ in range(rnd.randint(0, 30))]
        no = LT.next_number(c["prefix"], 2027, issued)
        self.assertNotIn(no, issued)
        head = no.rsplit("-", 1)[0] + "-"
        self.assertEqual(int(no.rsplit("-", 1)[1]), max([int(x[len(head):]) for x in issued if x.startswith(head) and x[len(head):].isdigit()] or [0]) + 1)
        prop = {"name": say(3), "address": say(10) if rnd.random() < 0.7 else ""}
        made = date(2027, rnd.randint(1, 12), rnd.randint(1, 28))
        replaces = {"number": issued[0], "date": "2027-01-15", "reason": say(10)} if issued and rnd.random() < 0.5 else None
        try:
            to = LT.recipient(lz)
        except ValueError:                                   # no tenant or address, or more than the window holds: none made
            with self.assertRaises(ValueError):
                LT.rent_invoice(c, lz, prop, m, no, made, replaces)
            lz = leases.normalized(dict(lz, tenant=say(2)[:40] or "Mieter", address="Weg 1\n12345 Ort"))
            to = LT.recipient(lz)
        pdf = LT.rent_invoice(c, lz, prop, m, no, made, replaces)
        ps = pages(pdf)
        r = leases.rent_in(lz, m)
        s = text(pdf)
        for p in leases.PARTS:
            if r[p]:
                self.assertIn(LT.euro(r[p]), s)
        self.assertIn(LT.euro(r["gross"]), s)
        self.assertEqual(r["gross"], round(r["total_net"] + r["vat"], 2))
        if lz["vat"] == "taxable":
            self.assertIn(LT.euro(r["total_net"]), s); self.assertIn(LT.euro(r["vat"]), s)
        self.assertIn("Dauerrechnung Nr. " + no, s)
        for i, runs in enumerate(ps, 1):
            self.assertIn("Seite %d von %d" % (i, len(ps)), [x[2] for x in runs])
            for x, y, t, size, bold in runs:
                self.assertGreaterEqual(x, 0); self.assertLessEqual(x + P.width(t, size, bold), P.PAGE_W + 0.01, t)
                self.assertTrue(0 <= y <= P.PAGE_H, t)
        self.assertEqual(overlaps(ps), [])                                       # nothing written over anything
        flat = "".join(s.split())
        for v in [c["name"], c["street"], c["zip"] + " " + c["city"], c["register"], c["management"]] + to:   # (§ 14 (4) Nr. 1: whole)
            self.assertIn("".join(P.clean(v).split()), flat, v)


# -- the Dauermietrechnung as an e-invoice: its figures as XML in the PDF (einvoice.py, pdf_write.Writer.attach) ----------------
RAM = "{urn:un:unece:uncefact:data:standard:ReusableAggregateBusinessInformationEntity:100}"
# the order the format's schema asks for (UN/CEFACT D16B as ZUGFeRD 2.x prints it), of what Kontor writes
CII = {
    "CrossIndustryInvoice": "ExchangedDocumentContext ExchangedDocument SupplyChainTradeTransaction",
    "ExchangedDocumentContext": "GuidelineSpecifiedDocumentContextParameter", "GuidelineSpecifiedDocumentContextParameter": "ID",
    "ExchangedDocument": "ID TypeCode IssueDateTime IncludedNote", "IncludedNote": "Content",
    "SupplyChainTradeTransaction": "IncludedSupplyChainTradeLineItem ApplicableHeaderTradeAgreement ApplicableHeaderTradeDelivery ApplicableHeaderTradeSettlement",
    "IncludedSupplyChainTradeLineItem": "AssociatedDocumentLineDocument SpecifiedTradeProduct SpecifiedLineTradeAgreement SpecifiedLineTradeDelivery SpecifiedLineTradeSettlement",
    "AssociatedDocumentLineDocument": "LineID", "SpecifiedTradeProduct": "Name Description", "SpecifiedLineTradeAgreement": "NetPriceProductTradePrice",
    "NetPriceProductTradePrice": "ChargeAmount", "SpecifiedLineTradeDelivery": "BilledQuantity",
    "SpecifiedLineTradeSettlement": "ApplicableTradeTax BillingSpecifiedPeriod SpecifiedTradeSettlementLineMonetarySummation",
    "ApplicableTradeTax": "CalculatedAmount TypeCode BasisAmount CategoryCode RateApplicablePercent", "BillingSpecifiedPeriod": "StartDateTime EndDateTime",
    "SpecifiedTradeSettlementLineMonetarySummation": "LineTotalAmount",
    "ApplicableHeaderTradeAgreement": "SellerTradeParty BuyerTradeParty ContractReferencedDocument", "ContractReferencedDocument": "IssuerAssignedID",
    "SellerTradeParty": "ID Name Description DefinedTradeContact PostalTradeAddress URIUniversalCommunication SpecifiedTaxRegistration",
    "BuyerTradeParty": "Name PostalTradeAddress", "PostalTradeAddress": "PostcodeCode LineOne LineTwo LineThree CityName CountryID",
    "DefinedTradeContact": "PersonName TelephoneUniversalCommunication EmailURIUniversalCommunication", "TelephoneUniversalCommunication": "CompleteNumber",
    "EmailURIUniversalCommunication": "URIID", "URIUniversalCommunication": "URIID", "SpecifiedTaxRegistration": "ID",
    "ApplicableHeaderTradeDelivery": "ActualDeliverySupplyChainEvent", "ActualDeliverySupplyChainEvent": "OccurrenceDateTime",
    "ApplicableHeaderTradeSettlement": "PaymentReference InvoiceCurrencyCode SpecifiedTradeSettlementPaymentMeans ApplicableTradeTax BillingSpecifiedPeriod "
                                       "SpecifiedTradePaymentTerms SpecifiedTradeSettlementHeaderMonetarySummation",
    "SpecifiedTradeSettlementPaymentMeans": "TypeCode PayeePartyCreditorFinancialAccount PayeeSpecifiedCreditorFinancialInstitution",
    "PayeePartyCreditorFinancialAccount": "IBANID AccountName", "PayeeSpecifiedCreditorFinancialInstitution": "BICID",
    "SpecifiedTradePaymentTerms": "Description DueDateDateTime",
    "SpecifiedTradeSettlementHeaderMonetarySummation": "LineTotalAmount TaxBasisTotalAmount TaxTotalAmount GrandTotalAmount TotalPrepaidAmount DuePayableAmount",
    "IssueDateTime": "DateTimeString", "StartDateTime": "DateTimeString", "EndDateTime": "DateTimeString", "OccurrenceDateTime": "DateTimeString",
    "DueDateDateTime": "DateTimeString"}
SEVERAL = {"IncludedNote", "IncludedSupplyChainTradeLineItem", "SpecifiedTaxRegistration"}


def attached(pdf: bytes):
    """The files that go along in a PDF: {name: (bytes, media type)} -- each reached from the catalog (/Names and /AF), its size and
    check sum as it says."""
    objs = objects(pdf)
    cat = objs[int(re.search(rb"/Root (\d+) 0 R", pdf).group(1))]
    out = {}
    named = re.search(rb"/Names << /EmbeddedFiles << /Names \[(.*?)\] >> >>", cat)
    if not named:
        assert b"/AF" not in cat and b"/EmbeddedFile" not in pdf
        return out
    for name, k in re.findall(rb"\(([^)]*)\) (\d+) 0 R", named.group(1)):
        assert b"%s 0 R" % k in re.search(rb"/AF \[(.*?)\]", cat).group(1)
        spec = objs[int(k)]
        assert b"/AFRelationship /Alternative" in spec and b"/F (%s)" % name in spec, spec
        o = objs[int(re.search(rb"/EF << /F (\d+) 0 R", spec).group(1))]
        m = re.match(rb"<< /Length (\d+) /Filter /FlateDecode /Type /EmbeddedFile /Subtype /(\S+) /Params << /Size (\d+) /CheckSum <([0-9a-f]+)>.*?>> >>\nstream\n(.*)\nendstream$", o, re.S)
        data = zlib.decompress(m.group(5))
        assert len(data) == int(m.group(3)) and hashlib.md5(data).hexdigest().encode() == m.group(4) and len(m.group(5)) == int(m.group(1))
        out[name.decode()] = (data, m.group(2).decode().replace("#2F", "/"))
    return out


class EInvoice(unittest.TestCase):
    """The e-invoice in the PDF of a Dauermietrechnung with VAT: what stands in the letter, as the European standard wants it -- its
    elements in the order of the schema, none empty, its sums as the standard's rules reckon them. (The published schema and
    rules themselves, and PDF/A: .claude/tools/einvoice_check.py, run by hand after a change here.)"""
    PROP = {"name": "Parkweg", "address": "Parkweg 10, 12345 Musterstadt"}

    def made(self, c=None, more=None, month="2027-01", no="MV-2027-01", replaces=None, prop=None, **kw):
        lz = lease(**(more or {}))
        return lz, LT.rent_invoice(LT.company(c or COMPANY), lz, prop or self.PROP, month, no, date(2026, 12, 21), replaces, **kw)

    def tree(self, pdf):
        """The XML in the PDF, its form checked: the order of the schema, nothing empty, nothing Kontor does not name."""
        from xml.etree import ElementTree as ET
        files = attached(pdf)
        self.assertEqual([(k, v[1]) for k, v in files.items()], [("factur-x.xml", "text/xml")])
        root = ET.fromstring(files["factur-x.xml"][0])

        def walk(e):
            name, kids = e.tag.rsplit("}", 1)[1], [k.tag.rsplit("}", 1)[1] for k in e]
            if not kids:
                self.assertTrue((e.text or "").strip(), "leer: " + name)
                return
            order = CII[name].split()
            self.assertEqual(kids, sorted(kids, key=order.index), name)
            self.assertEqual([k for k in set(kids) if kids.count(k) > 1 and k not in SEVERAL], [], name)
            for k in e:
                walk(k)
        walk(root)
        return root

    @staticmethod
    def at(e, path):
        f = e.findall("/".join(p if p == "." else "{*}" + p for p in path.split("/")))
        return [x.text for x in f]

    def test_what_the_letter_says_stands_in_it(self):
        lz, pdf = self.made(dict(COMPANY, vat_id="DE 123 456 789", phone="+49 30 1234", management="Geschäftsführung: A. Muster & Söhne <x>"),
                            {"address": "z. Hd. Frau Beispiel\nHandelsweg 5\nD-54321 Beispielstadt"},
                            replaces={"number": "MV-2025-07", "date": "2025-12-01", "reason": "Staffelmiete"})
        r = self.tree(pdf); s = text(pdf)
        self.assertIn("E-Rechnung: ZUGFeRD nach EN 16931, in dieser Datei als factur-x.xml", s)
        head = "SupplyChainTradeTransaction/ApplicableHeaderTrade"
        for path, want in (
                ("ExchangedDocumentContext/GuidelineSpecifiedDocumentContextParameter/ID", ["urn:cen.eu:en16931:2017"]),
                ("ExchangedDocument/ID", ["MV-2027-01"]), ("ExchangedDocument/TypeCode", ["380"]), ("ExchangedDocument/IssueDateTime/DateTimeString", ["20261221"]),
                ("SupplyChainTradeTransaction/IncludedSupplyChainTradeLineItem/SpecifiedTradeProduct/Name", ["Miete", "Betriebskostenvorauszahlung", "Heizkostenvorauszahlung"]),
                ("SupplyChainTradeTransaction/IncludedSupplyChainTradeLineItem/SpecifiedLineTradeSettlement/SpecifiedTradeSettlementLineMonetarySummation/LineTotalAmount", ["9500.00", "1200.00", "300.00"]),
                (head + "Agreement/SellerTradeParty/Name", [COMPANY["name"]]), (head + "Agreement/SellerTradeParty/ID", []),
                (head + "Agreement/SellerTradeParty/Description", ["Amtsgericht Musterstadt, GsR 123 · Geschäftsführung: A. Muster & Söhne <x>"]),
                (head + "Agreement/SellerTradeParty/SpecifiedTaxRegistration/ID", ["123/456/78901", "DE123456789"]),
                (head + "Agreement/BuyerTradeParty/Name", ["Muster Handel GmbH"]),
                (head + "Agreement/ContractReferencedDocument/IssuerAssignedID", ["Mietvertrag vom 01.03.2024"]),
                (head + "Settlement/BillingSpecifiedPeriod/StartDateTime/DateTimeString", ["20270101"]), (head + "Settlement/BillingSpecifiedPeriod/EndDateTime/DateTimeString", ["20270131"]),
                (head + "Delivery/ActualDeliverySupplyChainEvent/OccurrenceDateTime/DateTimeString", ["20270131"]),
                (head + "Settlement/SpecifiedTradePaymentTerms/DueDateDateTime/DateTimeString", ["20270106"]),          # (the third working day: 1 January a holiday)
                (head + "Settlement/SpecifiedTradePaymentTerms/Description", ["Die Miete ist bis zum 3. Werktag eines Monats im Voraus auf das unten genannte Konto zu zahlen."]),
                (head + "Settlement/SpecifiedTradeSettlementPaymentMeans/TypeCode", ["58"]),
                (head + "Settlement/SpecifiedTradeSettlementPaymentMeans/PayeePartyCreditorFinancialAccount/IBANID", [COMPANY["iban"]]),
                (head + "Settlement/ApplicableTradeTax/RateApplicablePercent", ["19.00"]), (head + "Settlement/ApplicableTradeTax/CategoryCode", ["S"])):
            self.assertEqual(self.at(r, path), want, path)
        place = r.find("{*}" + (head + "Agreement/BuyerTradeParty/PostalTradeAddress").replace("/", "/{*}"))
        self.assertEqual([(k.tag.rsplit("}", 1)[1], k.text) for k in place], [("PostcodeCode", "54321"), ("LineOne", "Handelsweg 5"), ("LineTwo", "z. Hd. Frau Beispiel"),
                                                                           ("CityName", "Beispielstadt"), ("CountryID", "DE")])
        tot = r.find("{*}" + (head + "Settlement/SpecifiedTradeSettlementHeaderMonetarySummation").replace("/", "/{*}"))
        self.assertEqual([k.text for k in tot], ["11000.00", "11000.00", "2090.00", "13090.00", "13090.00"]); self.assertEqual(tot[2].attrib, {"currencyID": "EUR"})
        notes = self.at(r, "ExchangedDocument/IncludedNote/Content")
        self.assertEqual(notes[0], "Dauerrechnung über die monatliche Miete ab Januar 2027")                   # (that it holds on: its own content says so)
        self.assertTrue(any("bis eine geänderte Dauerrechnung sie ersetzt" in x for x in notes)); self.assertTrue(any("§ 9 UStG" in x for x in notes))
        self.assertIn("Diese Dauerrechnung ersetzt die Dauerrechnung Nr. MV-2025-07 vom 01.12.2025 (Staffelmiete).", notes)
        # without a VAT ID the seller is told apart by the tax number (the standard wants one of them), without a bank no way to pay
        _, pdf = self.made(dict(COMPANY, iban="", bic="", email="", register=""))
        r = self.tree(pdf)
        self.assertEqual(self.at(r, head + "Agreement/SellerTradeParty/ID"), ["123/456/78901"]); self.assertEqual(self.at(r, head + "Settlement/SpecifiedTradeSettlementPaymentMeans/TypeCode"), [])
        self.assertNotIn("DefinedTradeContact", [x.tag.rsplit("}", 1)[1] for x in r.iter()])

    def test_when_there_is_none(self):
        """Free of tax: none needed, nothing said; something missing: named, the PDF alone as ever; a preview is no invoice."""
        lz, pdf = self.made(more={"vat": "exempt"})
        self.assertIsNone(LT.e_invoice(LT.company(COMPANY), lz)); self.assertEqual(attached(pdf), {}); self.assertTrue(pdf.startswith(b"%PDF-1.4\n"))
        self.assertNotIn("E-Rechnung", text(pdf))
        _, pdf = self.made(no=LT.PREVIEW)
        self.assertEqual(attached(pdf), {}); self.assertIn("E-Rechnung: ZUGFeRD", text(pdf))
        for c, more, want in ((COMPANY, {"address": "Handelsweg 5\nBeispielstadt"}, ["address"]), (dict(COMPANY, zip="1234"), {}, ["zip"]),
                              (dict(COMPANY, vat_id="DE12"), {}, ["vat_id"]), (dict(COMPANY, iban="DE02100100100006820102"), {}, ["iban"]),
                              (COMPANY, {"vat_rate": 0}, ["rate"]), (dict(COMPANY, zip="x", iban="x"), {"address": "x"}, ["address", "zip", "iban"])):
            with self.subTest(want=want):
                c = LT.company(c); lz = lease(**more)
                self.assertEqual(LT.e_invoice(c, lz), want)
                if want != ["address", "zip", "iban"]:
                    _, pdf = self.made(c, more)
                    self.assertEqual(attached(pdf), {}); self.assertNotIn("E-Rechnung", text(pdf))
                with self.assertRaises(ValueError):
                    E.rent_invoice(c, lz, LT.invoice_lines(lz, "2027-01"), "2027-01", "X", date(2026, 12, 21), date(2027, 1, 5), [], LT.LABELS, "", "")
                for k in want:                                                 # (each has its words on the page)
                    self.assertNotEqual(tr("ls_dr_erechnung_" + k), "ls_dr_erechnung_" + k)

    def test_the_parts_of_an_address(self):
        for text_, want in (("Weg 5\n54321 Ort", ("54321", "Ort", "DE", "Weg 5", [])), ("Weg 5, D-54321 Ort am See", ("54321", "Ort am See", "DE", "Weg 5", [])),
                            ("c/o Beispiel\n2. OG\nWeg 5\nDE 54321 Ort", ("54321", "Ort", "DE", "Weg 5", ["c/o Beispiel", "2. OG"])),
                            ("Ring 1\n1010 Wien\nÖsterreich", ("1010", "Wien", "AT", "Ring 1", [])), ("Ring 1\nA-1010 Wien", ("1010", "Wien", "AT", "Ring 1", [])),
                            ("Gasse 2\nCH-8000 Zürich\nSchweiz", ("8000", "Zürich", "CH", "Gasse 2", [])),
                            ("Ring 1\n1010 Wien", None), ("54321 Ort", None), ("Weg 5\nOrt", None), ("", None), (None, None), ("Weg 5\n54321", None),
                            ("Weg 5\nD-1010 Wien", None), ("Weg 5\nD-54321 Ort\nÖsterreich", None), ("Weg 5\nX-54321 Ort", None), ("Weg 5\n54321 Ort\nAtlantis", None)):
            with self.subTest(text=text_):
                a = E.address(text_)
                self.assertEqual(a and (a["zip"], a["city"], a["country"], a["street"], a["more"]), want)
        for v, want in (("DE123456789", "DE123456789"), ("de 123.456-789", "DE123456789"), ("DE12345678", ""), ("ATU12345678", "ATU12345678"), ("123456789", ""), ("", ""), (None, "")):
            self.assertEqual(E.vat_id(v), want, v)
        for v, want in ((COMPANY["iban"], COMPANY["iban"]), ("de02 1001 0010 0006 8201 01", COMPANY["iban"]), (COMPANY["iban"][:-1] + "2", ""), ("DE", ""), (None, "")):
            self.assertEqual(E.iban(v), want, v)

    def test_the_pdf_says_what_it_is_only_where_it_is(self):
        """PDF/A-3 b with the fonts in the file: metadata, colours, the file named; without them (Helvetica of the reader) the
        invoice goes along all the same, and the PDF claims nothing. The same input, the same bytes."""
        face = PF.TrueType(sfnt(font_tables()[0]))
        with mock.patch.object(P.Embedded, "clean", lambda self, s: "".join(ch for ch in str(s) if self.face.glyph(ch))):      # (a font of few letters)
            fonts = lambda: P.embedded((face, face))
            _, pdf = self.made(fonts=fonts()); _, again = self.made(fonts=fonts()); _, plain = self.made()
            _, cmyk = self.made(fonts=fonts(), logo=P.Image(1, 1, b"/DeviceCMYK", 8, b"x", b"/DCTDecode"))
        self.assertEqual(pdf, again)
        self.assertTrue(pdf.startswith(b"%PDF-1.7\n"))
        self.assertEqual(attached(pdf)["factur-x.xml"], attached(plain)["factur-x.xml"])
        for other in (plain, cmyk):
            self.assertEqual(len(attached(other)), 1); self.assertNotIn(b"pdfaid", other); self.assertNotIn(b"/OutputIntents", other)
        objs = objects(pdf); cat = objs[int(re.search(rb"/Root (\d+) 0 R", pdf).group(1))]
        meta = objs[int(re.search(rb"/Metadata (\d+) 0 R", cat).group(1))]
        from xml.etree import ElementTree as ET
        x = ET.fromstring(re.search(rb"stream\n<\?xpacket[^>]*\?>\n(.*)\n<\?xpacket end", meta, re.S).group(1))
        said = {e.tag.rsplit("}", 1)[1]: e.text for e in x.iter()}
        self.assertEqual([said[k] for k in ("part", "conformance", "DocumentFileName", "DocumentType", "ConformanceLevel")], ["3", "B", "factur-x.xml", "INVOICE", "EN 16931"])
        self.assertIn("Dauerrechnung MV-2027-01", [e.text for e in x.iter()]); self.assertEqual(said["CreateDate"], "2026-12-21T00:00:00Z")
        icc = objs[int(re.search(rb"/DestOutputProfile (\d+) 0 R", cat).group(1))]
        data = zlib.decompress(re.search(rb"stream\n(.*)\nendstream$", icc, re.S).group(1))
        self.assertEqual((struct.unpack(">I", data[:4])[0], data[12:24], data[36:40]), (len(data), b"mntrRGB XYZ ", b"acsp"))
        n = struct.unpack(">I", data[128:132])[0]; tags = {}
        for i in range(n):
            name, off, size = struct.unpack(">4sII", data[132 + 12 * i:144 + 12 * i])
            self.assertEqual(off % 4, 0); self.assertLessEqual(off + size, len(data)); tags[name] = data[off:off + size]
        xyz = lambda k: [v / 65536 for v in struct.unpack(">3i", tags[k][8:20])]
        for i in range(3):                                                     # red, green and blue together are the white they are named for
            self.assertAlmostEqual(xyz(b"rXYZ")[i] + xyz(b"gXYZ")[i] + xyz(b"bXYZ")[i], xyz(b"wtpt")[i], places=3)

    SUMS = "SupplyChainTradeTransaction/ApplicableHeaderTradeSettlement/SpecifiedTradeSettlementHeaderMonetarySummation"

    def sums(self, r):
        return {k.tag.rsplit("}", 1)[1]: k.text for k in r.find("{*}" + self.SUMS.replace("/", "/{*}"))}

    def test_a_service_charge_statement_deducts_what_was_paid(self):
        """The costs of the period in full with their VAT, the advances paid deducted: the whole in the standard's field for it, the
        net and the VAT in them as words (§ 14 (5) s. 2 UStG) -- a refund, something to pay, nothing left; a credit among the costs."""
        import service_charges as SC
        lz = lease(start="2025-01", rents=[{"from": "2025-01", "net": 900, "utilities": 42.5, "reason": "start"}])
        def made(paid, *costs, months=12, comp=COMPANY, no="MV-2027-01", **more):
            z = dict(lz, **more)
            rows = [{"id": i, "date": "2026-03-01", "amount": -v, "path": "V / Haus / " + n, "rel": n.lower(), "rate": 0} for i, (n, v) in enumerate(costs, 1)]
            cfg = SC.settings({"area": 100, "cats": {r["path"]: {"kind": "17", "key": "units"} for r in rows}})
            st = SC.statement(cfg, "2026-01", [z], rows, {"l1": {"2026-%02d" % m: paid for m in range(1, months + 1)}}, {}, date(2027, 2, 1))
            row = st["leases"][0]
            return row, LT.charges_statement(LT.company(comp), z, self.PROP, st, row, no, date(2027, 2, 1))
        end = "SupplyChainTradeTransaction/ApplicableHeaderTradeSettlement/"; line = "SupplyChainTradeTransaction/IncludedSupplyChainTradeLineItem/"
        row, pdf = made(1121.58, ("Rauchmelder", 176.5), ("Winterdienst", 80.0), ("Erstattung Versicherung", -30.25)); r = self.tree(pdf)
        self.assertIn("E-Rechnung: ZUGFeRD nach EN 16931, in dieser Datei als factur-x.xml", text(pdf))
        self.assertEqual(self.sums(r), {"LineTotalAmount": "226.25", "TaxBasisTotalAmount": "226.25", "TaxTotalAmount": "42.99", "GrandTotalAmount": "269.24",
                                        "TotalPrepaidAmount": "606.96", "DuePayableAmount": "-337.72"})
        self.assertEqual(sorted(zip(self.at(r, line + "SpecifiedTradeProduct/Name"), self.at(r, line + "SpecifiedLineTradeDelivery/BilledQuantity"),
                                    self.at(r, line + "SpecifiedLineTradeAgreement/NetPriceProductTradePrice/ChargeAmount"),
                                    self.at(r, line + "SpecifiedLineTradeSettlement/SpecifiedTradeSettlementLineMonetarySummation/LineTotalAmount"))),
                         [("Erstattung Versicherung", "-1", "30.25", "-30.25"), ("Rauchmelder", "1", "176.50", "176.50"), ("Winterdienst", "1", "80.00", "80.00")])
        self.assertIn("Gesamtkosten 176,50 EUR, Einheiten: Ihr Anteil 1 von 1", self.at(r, line + "SpecifiedTradeProduct/Description"))
        self.assertEqual(self.at(r, "ExchangedDocument/IncludedNote/Content"), [
            "Betriebskostenabrechnung für den Abrechnungszeitraum 01.01.2026 – 31.12.2026",
            "Abzüglich Ihrer Vorauszahlungen: 510,00 EUR netto zuzüglich 96,96 EUR darauf entfallender Umsatzsteuer (19 %), zusammen 606,96 EUR.",
            "Das Guthaben enthält 53,97 EUR Umsatzsteuer (19 %) auf 283,75 EUR netto.",
            "Der Vermieter hat nach § 9 UStG auf die Steuerbefreiung der Vermietung verzichtet."])
        # a refund: no account to pay into, no day it is due
        self.assertEqual((self.at(r, end + "SpecifiedTradeSettlementPaymentMeans/TypeCode"), self.at(r, end + "SpecifiedTradePaymentTerms/DueDateDateTime/DateTimeString")), ([], []))
        self.assertEqual(self.at(r, end + "SpecifiedTradePaymentTerms/Description"), ["Das Guthaben von 337,72 EUR überweisen wir Ihnen in den nächsten Tagen."])
        self.assertEqual((self.at(r, end + "BillingSpecifiedPeriod/StartDateTime/DateTimeString"), self.at(r, end + "BillingSpecifiedPeriod/EndDateTime/DateTimeString")), (["20260101"], ["20261231"]))
        # something to pay: when and where to
        row, pdf = made(1121.58, ("Rauchmelder", 1176.5)); r = self.tree(pdf)
        self.assertEqual((row["balance"], self.sums(r)["DuePayableAmount"]), (793.08, "793.08"))
        self.assertEqual((self.at(r, end + "SpecifiedTradeSettlementPaymentMeans/PayeePartyCreditorFinancialAccount/IBANID"), self.at(r, end + "SpecifiedTradePaymentTerms/DueDateDateTime/DateTimeString")),
                         ([COMPANY["iban"]], ["20270303"]))
        # nothing paid: nothing deducted; costs and advances the same: nothing left
        row, pdf = made(0, ("Rauchmelder", 100.0)); r = self.tree(pdf)
        self.assertEqual((self.sums(r).get("TotalPrepaidAmount"), self.sums(r)["DuePayableAmount"]), (None, "119.00")); self.assertNotIn("Vorauszahlungen:", " ".join(self.at(r, "ExchangedDocument/IncludedNote/Content")))
        row, pdf = made(1121.58, ("Rauchmelder", 510.05)); r = self.tree(pdf)
        self.assertEqual((row["balance"], self.sums(r)["DuePayableAmount"]), (0.0, "0.00"))
        # none: free of tax, something missing, a preview
        for more in ({"vat": "exempt"}, {"address": "Handelsweg 5\nBeispielstadt"}, {"comp": dict(COMPANY, zip="1234")}):
            row, pdf = made(100, ("Rauchmelder", 100.0), **more)
            self.assertEqual(attached(pdf), {}, more); self.assertNotIn("E-Rechnung", text(pdf))
        self.assertEqual(attached(made(100, ("Rauchmelder", 100.0), no=LT.PREVIEW_SC)[1]), {})

    def test_random_e_invoices(self):
        """Random companies, leases and months: the XML is well formed and in order, every text as given, its sums as the standard
        reckons them (lines = net, net x rate = tax, net + tax = to pay) and to the cent what the lease asks that month; the same
        for random service charge statements."""
        for seed in F.fuzz_seeds("E-Rechnungen"):
            with self.subTest(seed=seed), F.case(seed):
                self.random_case(random.Random("e-invoice %d" % seed)); self.random_statement(random.Random("statement %d" % seed))

    def random_statement(self, rnd):
        import service_charges as SC
        cent = lambda x: Decimal(x).quantize(Decimal("0.01"), ROUND_HALF_UP)
        lzs = []
        for i in range(rnd.randint(1, 3)):
            a = rnd.choice((0, 0, rnd.randint(1, 9)))
            lzs.append(lease(id="l%d" % i, tenant="Mieter & Co. %d" % i, start="2026-%02d" % (a + 1) if a else "2024-05", end=rnd.choice(("", "", "2026-%02d" % rnd.randint(a + 1, 12))),
                             address="Weg %d\n%05d Ort" % (i + 1, rnd.randint(1, 99999)), units=[{"name": "Laden %d" % i, "area": rnd.randint(20, 900) / 4, "kind": "commercial"}],
                             vat="taxable" if rnd.random() < 0.8 else "exempt", vat_rate=rnd.choice((19, 19, 7, 10.5)),
                             rents=[{"from": "2024-05", "net": 100, "utilities": rnd.randint(0, 50000) / 100, "heating": rnd.choice((0, rnd.randint(0, 9000) / 100)), "reason": "start"}]))
        rows, cats = [], {}
        for i in range(rnd.randint(1, 7)):
            path = "V / Haus / Posten <%d>" % rnd.randint(0, 5)
            cats[path] = {"kind": rnd.choice(("1", "8", "13", "17", "17")), "key": rnd.choice(("units", "area"))}
            rows.append({"id": i + 1, "date": "2026-%02d-05" % rnd.randint(1, 12), "amount": -rnd.randint(-20000, 900000) / 100, "path": path, "rel": path.lower(), "rate": rnd.choice((0, 0, 19, 7))})
        paid = {lz["id"]: {"2026-%02d" % m: rnd.choice((0, 5000, 5000, rnd.randint(0, 70000) / 100)) for m in range(1, 13)} for lz in lzs}
        st = SC.statement(SC.settings({"area": rnd.choice((None, 5000)), "cats": cats}), "2026-01", lzs, rows, paid, {}, date(2027, 2, 1))
        for row in st["leases"]:
            lz = next(x for x in lzs if x["id"] == row["id"])
            pdf = LT.charges_statement(LT.company(COMPANY), lz, self.PROP, st, row, "MV-2027-01", date(2027, 2, 1))
            if lz["vat"] != "taxable":
                self.assertEqual(attached(pdf), {}); continue
            r = self.tree(pdf); got = {k: Decimal(v) for k, v in self.sums(r).items()}
            line = "SupplyChainTradeTransaction/IncludedSupplyChainTradeLineItem/"
            num = lambda path: [Decimal(x) for x in self.at(r, line + path)]
            lines = num("SpecifiedLineTradeSettlement/SpecifiedTradeSettlementLineMonetarySummation/LineTotalAmount")
            prices, quantities = num("SpecifiedLineTradeAgreement/NetPriceProductTradePrice/ChargeAmount"), num("SpecifiedLineTradeDelivery/BilledQuantity")
            self.assertEqual(([p * q for p, q in zip(prices, quantities)], min(prices, default=Decimal(0)) >= 0), (lines, True))
            net, paid_ = sum(lines, Decimal(0)), got.get("TotalPrepaidAmount", Decimal(0))
            self.assertEqual((got["LineTotalAmount"], got["TaxBasisTotalAmount"], got["TaxTotalAmount"]), (net, net, cent(net * Decimal(str(lz["vat_rate"])) / 100)))
            self.assertEqual((got["GrandTotalAmount"], got["DuePayableAmount"]), (net + got["TaxTotalAmount"], got["GrandTotalAmount"] - paid_))
            self.assertEqual((float(got["DuePayableAmount"]), float(paid_)), (row["balance"], row["prepaid"]))

    def random_case(self, rnd):
        words = ["Müller", "O'Neil", "A & B", "<Test>", "„Haus“", "Straße", "Łódź", "Co. KG", "]]>", "7a", "&amp;", "\u00a0", "x" * 30, "\u0007"]
        say = lambda n: " ".join(rnd.choice(words) for _ in range(rnd.randint(1, n)))
        maybe = lambda v: v if rnd.random() < 0.6 else ""
        c = LT.company(dict(COMPANY, name="Firma " + say(4), street=say(2) + " 1", city="Ort " + say(2), register=maybe(say(5)), management=maybe(say(4)), phone=maybe("030 1"), email=maybe("a@example.org"),
                            vat_id=maybe(rnd.choice(("DE123456789", "de 987 654 321"))), iban=maybe(COMPANY["iban"]), bic=maybe(rnd.choice(("MUSTDEXX", "falsch"))), prefix=maybe("ab")))
        k0 = leases.month_key("2025-01") + rnd.randint(0, 30)
        stages = sorted(rnd.sample(range(k0, k0 + 40), rnd.randint(1, 3)))
        amount = lambda most: rnd.randint(0, most) / 100
        street, city = say(1) + " %d" % rnd.randint(1, 99), "Stadt " + say(1)
        lz = lease(tenant="Mieter " + say(2), contract=maybe(say(3)), start=leases.month_of(stages[0]), vat_rate=rnd.choice((19, 19, 7, 16, 10.5)), due_day=rnd.randint(1, 28),
                   due_workday=rnd.random() < 0.5, in_advance=rnd.random() < 0.7, address="\n".join([say(1)] * rnd.randint(0, 2) + [street, "%05d %s" % (rnd.randint(1, 99999), city)]),
                   rents=[{"from": leases.month_of(k), "net": amount(10 ** 7), "utilities": rnd.choice((0, amount(10 ** 6))), "heating": rnd.choice((0, amount(10 ** 5))), "other": rnd.choice((0, amount(10 ** 4)))}
                          for k in stages])
        m = leases.month_of(rnd.randint(stages[0], stages[-1] + 12))
        self.assertEqual(LT.e_invoice(c, lz), [])
        try:
            pdf = LT.rent_invoice(c, lz, {"name": say(2), "address": maybe(say(4))}, m, LT.number(c["prefix"], 2027, 3), date(2027, 3, 1),
                                  {"number": "X-1", "date": "2026-01-01", "reason": say(3)} if rnd.random() < 0.4 else None)
        except ValueError as e:                                                # (more lines of an address than the window holds)
            return self.assertEqual(str(e), "recipient")
        r = self.tree(pdf); asked = leases.rent_in(lz, m)
        end = "SupplyChainTradeTransaction/ApplicableHeaderTradeSettlement/"
        cent = lambda x: Decimal(x).quantize(Decimal("0.01"), ROUND_HALF_UP)
        lines = [Decimal(x) for x in self.at(r, "SupplyChainTradeTransaction/IncludedSupplyChainTradeLineItem/SpecifiedLineTradeSettlement/SpecifiedTradeSettlementLineMonetarySummation/LineTotalAmount")]
        price = [Decimal(x) for x in self.at(r, "SupplyChainTradeTransaction/IncludedSupplyChainTradeLineItem/SpecifiedLineTradeAgreement/NetPriceProductTradePrice/ChargeAmount")]
        net, base, tax, gross, due = [Decimal(x.text) for x in r.find("{*}" + (end + "SpecifiedTradeSettlementHeaderMonetarySummation").replace("/", "/{*}"))]
        self.assertEqual((lines, sum(lines), base, gross, due), (price, net, net, net + tax, gross))
        self.assertEqual(tax, cent(net * Decimal(str(lz["vat_rate"])) / 100)); self.assertEqual(self.at(r, end + "ApplicableTradeTax/CalculatedAmount"), ["%.2f" % tax])
        self.assertEqual((float(net), float(tax), float(gross)), (asked["total_net"], asked["vat"], asked["gross"]))
        due_day = date.fromisoformat("-".join(re.match(r"(\d{4})(\d\d)(\d\d)", self.at(r, end + "SpecifiedTradePaymentTerms/DueDateDateTime/DateTimeString")[0]).groups()))
        k = leases.month_key(m) + (0 if lz["in_advance"] else 1)
        self.assertEqual((due_day.year * 12 + due_day.month - 1 >= k, (due_day - date(k // 12, k % 12 + 1, 1)).days >= lz["due_day"] - 1), (True, True))
        clean = lambda v: " ".join(v.replace("\u0007", "").split())
        self.assertEqual([clean(x) for x in self.at(r, "SupplyChainTradeTransaction/ApplicableHeaderTradeAgreement/BuyerTradeParty/Name")], [clean(lz["tenant"])])
        self.assertEqual([clean(x) for x in self.at(r, "SupplyChainTradeTransaction/ApplicableHeaderTradeAgreement/SellerTradeParty/Name")], [clean(c["name"])])
        self.assertEqual([clean(x) for x in self.at(r, "SupplyChainTradeTransaction/ApplicableHeaderTradeAgreement/BuyerTradeParty/PostalTradeAddress/LineOne")], [clean(street)])
        inv = einvoice_read.parse(attached(pdf)[E.NAME][0])                    # ... and taken in by Kontor as someone else's: nothing wrong with it, to the cent
        f, cents = einvoice_read.facts(inv), lambda x: round(x * 100)
        self.assertEqual((f["problems"], f["net"], f["tax"], f["gross"], f["due"]), ([], cents(asked["total_net"]), cents(asked["vat"]), cents(asked["gross"]), cents(asked["gross"])))
        self.assertEqual((f["number"], f["date"], f["from"], f["to"][:7], f["credit"]), (LT.number(c["prefix"], 2027, 3), "2027-03-01", m + "-01", m, False))
        self.assertEqual((f["iban"], clean(inv["seller"]["name"])), ([E.iban(c["iban"])] if c.get("iban") else [], clean(c["name"])))
        self.assertEqual([(v["cat"], float(v["rate"]), v["base"], v["tax"]) for v in f["vat"]], [("S", float(lz["vat_rate"]), f["net"], f["tax"])])


# -- the declaration of a rent set by the index (letters.index_letter, leases.notice) ------------------------------------------
HOME = {"id": "w1", "tenant": "Erika Beispiel", "address": "Parkweg 10\n12345 Musterstadt", "start": "2023-01",
        "units": [{"name": "Wohnung 2. OG links", "kind": "housing"}], "vat": "exempt",
        "rents": [{"from": "2023-01", "net": 850, "utilities": 180, "heating": 70, "reason": "start"}],
        "adjust": {"kind": "index", "index": {"base_month": "2022-10", "threshold_percent": 0, "min_months": 12, "effective": "notice_second"}}}
SERIES = {"2022-10": 112.0, "2025-10": 120.6, "2026-10": 124.3, "2026-11": 124.1}


def by_hand(net, base, now, factor=100):
    """The index rent as a tenant works it out: net x (base + (now - base) x factor %) / base, to the cent, half up."""
    b, n, f = Decimal(str(base)), Decimal(str(now)), Decimal(str(factor))
    return float((Decimal(str(net)) * (b + (n - b) * f / 100) / b).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


class IndexLetter(unittest.TestCase):
    def home(self, **more):
        return leases.normalized(dict(json.loads(json.dumps(HOME)), **more))

    def test_a_home_the_figures_to_the_cent_and_what_the_law_asks(self):
        lz = leases.apply(self.home(), "index", date(2026, 12, 22), SERIES)
        r = lz["rents"][-1]
        self.assertEqual((r["from"], r["index_month"], r["index_value"]), ("2027-02", "2026-11", 124.1))
        self.assertEqual(r["net"], by_hand(850, 112.0, 124.1))                         # 850 x 124.1 / 112 = 941.83
        self.assertEqual(r["net"], 941.83)
        fig = LT.index_figures(lz, "2027-02", SERIES, date(2026, 12, 22))
        self.assertEqual((fig["base_month"], fig["base_value"], fig["index_value"], fig["change"]), ("2022-10", 112.0, 124.1, 91.83))
        self.assertEqual((fig["before"]["gross"], fig["after"]["gross"], fig["difference"]), (1100.0, 1191.83, 91.83))
        pdf = LT.index_letter(LT.company(COMPANY), lz, {"address": "Parkweg 10, 12345 Musterstadt"}, "2027-02", date(2026, 12, 22), SERIES)
        self.assertEqual(len(pages(pdf)), 1)
        s = " ".join(text(pdf).split())
        for want in ("Mieterhöhung nach § 557b BGB (Indexmiete)", "Verbraucherpreisindex für Deutschland (VPI, 2020 = 100, Statistisches Bundesamt)",
                     "von 112,0 Punkten (Oktober 2022) auf 124,1 Punkte (November 2026, zuletzt veröffentlicht) gestiegen, um 12,1 Punkte oder 10,80 %",
                     "850,00 EUR × 124,1 ÷ 112,0 = 941,83 EUR", "Nettomiete bisher 850,00 EUR", "Erhöhung 91,83 EUR", "Nettomiete ab Februar 2027 941,83 EUR",
                     "Betriebskostenvorauszahlung (unverändert) 180,00 EUR", "Heizkostenvorauszahlung (unverändert) 70,00 EUR",
                     "Gesamtbetrag monatlich 1.191,83 EUR", "ab dem 01.02.2027 zu zahlen (§ 557b Abs. 3 BGB", "Erika Beispiel", "Wohnung 2. OG links"):
            self.assertIn(want, s)
        for never in ("Umsatzsteuer", "Dauerrechnung", LT.INDEX_PREVIEW):              # (exempt, no invoice made: none follows)
            self.assertNotIn(never, s)
        self.assertIn(LT.INDEX_PREVIEW, text(LT.index_letter(LT.company(COMPANY), lz, {}, "2027-02", date(2026, 12, 22), SERIES, preview=True)))
        self.assertEqual(overlaps(pages(pdf)), [])
        # what a letter needs of the company: its name and address -- no tax number (it is no invoice)
        LT.index_letter(LT.company(dict(COMPANY, tax_number="")), lz, {}, "2027-02", date(2026, 12, 22), SERIES)
        with self.assertRaisesRegex(ValueError, "company"):
            LT.index_letter(LT.company(dict(COMPANY, street="")), lz, {}, "2027-02", date(2026, 12, 22), SERIES)

    def test_with_vat_a_part_passed_on_and_a_part_claimed(self):
        lz = lease(adjust={"kind": "index", "index": {"base_month": "2023-10", "threshold_points": 5, "factor_percent": 80, "effective": "notice_next"}})
        series = {"2023-10": 117.8, "2026-10": 124.5}
        lz = leases.apply(lz, "index", date(2026, 11, 20), series)
        r = lz["rents"][-1]
        self.assertEqual((r["from"], r["net"]), ("2026-12", by_hand(9500, 117.8, 124.5, 80)))      # 9500 x (117.8 + 6.7 x 0.8) / 117.8
        self.assertEqual(r["net"], 9932.26)
        s = " ".join(text(LT.index_letter(LT.company(COMPANY), lz, {}, "2026-12", date(2026, 11, 20), series, invoice=True)).split())
        for want in ("Mieterhöhung nach der Wertsicherungsklausel", "Die vereinbarte Schwelle von 5 Punkten ist erreicht",
                     "9.500,00 EUR × (117,8 + (124,5 – 117,8) × 80 %) ÷ 117,8 = 9.932,26 EUR", "Zwischensumme (netto) 11.432,26 EUR",
                     "zuzüglich Umsatzsteuer 19 % 2.172,13 EUR", "Gesamtbetrag (brutto) monatlich 13.604,39 EUR",
                     "nach dem Mietvertrag ab dem 01.12.2026 zu zahlen", "Eine geänderte Dauerrechnung erhalten Sie gesondert"):
            self.assertIn(want, s)
        self.assertNotIn("§ 557b", s)
        # less than the index allows: said so -- more is never written
        less = leases.normalized(dict(lz, rents=lz["rents"][:-1] + [dict(r, net=9900)]))
        s = " ".join(text(LT.index_letter(LT.company(COMPANY), less, {}, "2026-12", date(2026, 11, 20), series)).split())
        self.assertIn("Davon machen wir nur einen Teil geltend: Die Nettomiete beträgt künftig 9.900,00 EUR", s)
        self.assertIn("Erhöhung 400,00 EUR", s)
        more = leases.normalized(dict(lz, rents=lz["rents"][:-1] + [dict(r, net=9932.27)]))
        with self.assertRaisesRegex(ValueError, "index_letter.more"):
            LT.index_letter(LT.company(COMPANY), more, {}, "2026-12", date(2026, 11, 20), series)

    def test_a_fall_is_a_reduction_and_an_automatic_clause_only_tells(self):
        auto = self.home(units=[{"name": "Büro", "kind": "commercial"}],
                         adjust={"kind": "index", "index": {"base_month": "2022-10", "threshold_percent": 3, "effective": "auto"}})
        series = {"2022-10": 112.0, "2026-09": 108.2}
        lz = leases.apply(auto, "index", date(2026, 12, 22), series)
        r = lz["rents"][-1]
        self.assertEqual((r["from"], r["net"]), ("2026-10", by_hand(850, 112.0, 108.2)))         # the month after the index month
        s = " ".join(text(LT.index_letter(LT.company(COMPANY), lz, {}, "2026-10", date(2026, 12, 22), series)).split())
        for want in ("Mietsenkung nach der Wertsicherungsklausel", "gesunken, um 3,8 Punkte oder 3,39 %", "Senkung 28,84 EUR",
                     "gilt die geänderte Miete ab dem 01.10.2026", "verrechnen wir den Unterschied von 28,84 EUR je Monat"):
            self.assertIn(want, s)
        # an automatic clause: no day it must reach the tenant, never late
        self.assertIsNone(leases.told_by(lz, "2026-10"))
        n = leases.notice(lz, date(2026, 12, 22))
        self.assertEqual((n["month"], n["by"], n["late"]), ("2026-10", "", False))
        self.assertIsNone(leases.notice(lz, date(2027, 1, 2)))             # (begun more than two months ago: told on paper, before)

    def test_what_the_clause_and_the_law_do_not_allow(self):
        c, made = LT.company(COMPANY), date(2026, 12, 22)
        lz = leases.apply(self.home(), "index", made, SERIES)
        cases = [
            ("index_letter.clause", leases.normalized(dict(lz, adjust={"kind": "none"})), "2027-02"),
            ("index_letter.none", lz, "2027-03"),                                           # no stage by index from that month
            ("index_letter.none", self.home(), "2023-01"),                                  # the first rent is never one
            ("index_letter.base", lz, "2027-02", {m: v for m, v in SERIES.items() if m != "2022-10"}),   # (its base month unknown, no value)
            ("index_letter.threshold", leases.normalized(dict(lz, adjust={"kind": "index", "index": dict(HOME["adjust"]["index"], threshold_percent=11)})), "2027-02"),
            ("index_letter.more", leases.normalized(dict(lz, rents=lz["rents"][:-1] + [dict(lz["rents"][-1], net=941.84)])), "2027-02"),
            # a year unchanged first (§ 557b Abs. 2 BGB): the rent set in 2026-07 (the base moved with it), the index stage from 2027-02 --
            # seven months
            ("index_letter.wait", leases.normalized(dict(lz, adjust={"kind": "index", "index": dict(HOME["adjust"]["index"], base_month="2026-07")},
                                                         rents=[lz["rents"][0], {"from": "2026-06", "net": 850, "utilities": 180, "reason": "utilities"},
                                                                {"from": "2026-07", "net": 860, "reason": "agreement"}, dict(lz["rents"][-1], net=by_hand(860, 120.6, 124.1))])),
             "2027-02", dict(SERIES, **{"2026-07": 120.6})),
            # agreed anew after the base, the base not moved: never measured from the old one
            ("index_letter.rebase 2026-07", leases.normalized(dict(lz, rents=[lz["rents"][0], {"from": "2026-07", "net": 860, "reason": "agreement"},
                                                                             dict(lz["rents"][-1], net=941.83)])), "2027-02"),
        ]
        for key, lzz, month, *series in cases:
            with self.subTest(key=key, month=month):
                with self.assertRaisesRegex(ValueError, "^" + re.escape(key)):
                    LT.index_letter(c, lzz, {}, month, made, series[0] if series else SERIES)
        # a changed advance alone is no change of the rent: the year runs from its last net rent
        ok = leases.normalized(dict(lz, rents=[lz["rents"][0], {"from": "2026-06", "net": 850, "utilities": 195, "reason": "utilities"}, lz["rents"][-1]]))
        LT.index_letter(c, ok, {}, "2027-02", made, SERIES)
        # made too late for its month: the first month it can hold from is named
        with self.assertRaisesRegex(ValueError, "^index_letter.late 2027-03$"):
            LT.index_letter(c, lz, {}, "2027-02", date(2027, 1, 1), SERIES)
        nxt = leases.normalized(dict(lz, units=[{"name": "Büro", "kind": "commercial"}],
                                     adjust={"kind": "index", "index": dict(HOME["adjust"]["index"], effective="notice_next")}))
        LT.index_letter(c, nxt, {}, "2027-02", date(2027, 1, 31), SERIES)
        with self.assertRaisesRegex(ValueError, "^index_letter.late 2027-03$"):
            LT.index_letter(c, nxt, {}, "2027-02", date(2027, 2, 1), SERIES)

    def test_when_it_must_reach_the_tenant_and_once_told(self):
        lz = leases.apply(self.home(), "index", date(2026, 12, 22), SERIES)
        self.assertEqual(leases.told_by(lz, "2027-02"), date(2026, 12, 31))              # notice_second: by the end of December
        self.assertEqual(leases.told_by(lz, "2027-01"), date(2026, 11, 30))
        nxt = leases.normalized(dict(lz, units=[{"name": "Büro", "kind": "commercial"}],
                                     adjust={"kind": "index", "index": dict(HOME["adjust"]["index"], effective="notice_next")}))
        self.assertEqual(leases.told_by(nxt, "2027-02"), date(2027, 1, 31))
        self.assertEqual((leases.told_from(lz, date(2026, 12, 31)), leases.told_from(nxt, date(2026, 12, 31))), ("2027-02", "2027-01"))
        n = leases.notice(lz, date(2026, 12, 22))
        self.assertEqual(n, {"month": "2027-02", "net": 941.83, "before": 850.0, "by": "2026-12-31", "late": False, "earliest": "2027-02"})
        late = leases.notice(lz, date(2027, 1, 4))
        self.assertEqual((late["late"], late["earliest"]), (True, "2027-03"))
        late = leases.notice(lz, date(2027, 3, 31))                                    # its month begun, never told: still said,
        self.assertEqual((late["late"], late["earliest"]), (True, "2027-05"))           # as late (the rent is not owed so)
        self.assertIsNone(leases.notice(lz, date(2027, 5, 1)))                          # begun more than two months ago: told on paper
        self.assertIsNone(leases.notice(lz, date(2026, 12, 22), [("2027-02", 941.83)]))   # told
        self.assertIsNotNone(leases.notice(lz, date(2026, 12, 22), [("2027-02", 900.0)]))  # told of another amount: not this one
        self.assertIsNone(leases.notice(leases.normalized(dict(lz, end="2026-11")), date(2026, 12, 22)))
        self.assertIsNone(leases.notice(self.home(), date(2026, 12, 22)))               # no stage by index
        # a changed advance after it: still the stage by index that is to be told
        more = leases.normalized(dict(lz, rents=lz["rents"] + [{"from": "2027-03", "net": 941.83, "utilities": 200, "reason": "utilities"}]))
        self.assertEqual(leases.notice(more, date(2026, 12, 22))["month"], "2027-02")
        self.assertEqual(leases.told_of([{"kind": "index_letter", "property": "o1", "lease": "w1", "month": "2027-02", "net": 941.83},
                                         {"kind": "rent_invoice", "property": "o1", "lease": "w1", "month": "2027-02", "net": 1},
                                         {"kind": "index_letter", "property": "o1", "lease": "w1", "month": "2027-02", "net": True}, "x", None]),
                         {("o1", "w1"): [("2027-02", 941.83)]})
        self.assertEqual(leases.told_of({"issued": 5}), {})
        # the report: the hint while untold, gone once told
        st = leases.status(None, {"real_estate": [{"id": "o1", "name": "Parkweg", "leases": [lz]}]}, [], date(2026, 12, 22), SERIES)
        self.assertEqual(st["o1"][0]["notice"]["month"], "2027-02")
        st = leases.status(None, {"real_estate": [{"id": "o1", "name": "Parkweg", "leases": [lz]}]}, [], date(2026, 12, 22), SERIES,
                           told={("o1", "w1"): [("2027-02", 941.83)]})
        self.assertIsNone(st["o1"][0]["notice"])

    def test_a_home_is_under_557b_whatever_the_lease_says(self):
        made = date(2026, 12, 22)
        for eff in ("notice_next", "auto"):
            with self.subTest(effective=eff):
                lz = self.home(adjust={"kind": "index", "index": dict(HOME["adjust"]["index"], effective=eff, min_months=0)})
                self.assertEqual((leases.clause(lz)["effective"], leases.clause(lz)["min_months"]), ("notice_second", 12))
                done = leases.apply(lz, "index", made, SERIES)
                self.assertEqual(done["rents"][-1]["from"], "2027-02")                   # the month after next, as § 557b Abs. 3 asks
                self.assertEqual(leases.told_by(done, "2027-02"), date(2026, 12, 31))
                s = " ".join(text(LT.index_letter(LT.company(COMPANY), done, {}, "2027-02", made, SERIES)).split())
                self.assertIn("(§ 557b Abs. 3 BGB: mit Beginn des übernächsten Monats", s)
                for never in ("Wertsicherungsklausel", "nachzuzahlen", "verrechnen"):
                    self.assertNotIn(never, s)
                # a stage set sooner by hand: too late, never a letter that says otherwise
                soon = leases.normalized(dict(done, rents=done["rents"][:-1] + [dict(done["rents"][-1], **{"from": "2027-01"})]))
                with self.assertRaisesRegex(ValueError, "^index_letter.late 2027-02$"):
                    LT.index_letter(LT.company(COMPANY), soon, {}, "2027-01", made, SERIES)
        # a year unchanged, whatever the lease says: agreed 860 from 2026-07, the index from 2027-02 -- seven months
        lz = self.home(adjust={"kind": "index", "index": dict(HOME["adjust"]["index"], min_months=0, base_month="2026-07")},
                       rents=[HOME["rents"][0], {"from": "2026-07", "net": 860, "utilities": 180, "heating": 70, "reason": "agreement"},
                              {"from": "2027-02", "net": by_hand(860, 120.6, 124.1), "utilities": 180, "heating": 70, "reason": "index",
                               "index_month": "2026-11", "index_value": 124.1}])
        with self.assertRaisesRegex(ValueError, "^index_letter.wait"):
            LT.index_letter(LT.company(COMPANY), lz, {}, "2027-02", made, dict(SERIES, **{"2026-07": 120.6}))
        # a lease with a shop and nothing to live in: as agreed
        shop = self.home(units=[{"name": "Laden", "kind": "commercial"}], adjust={"kind": "index", "index": dict(HOME["adjust"]["index"], effective="notice_next", min_months=0)})
        self.assertEqual((leases.clause(shop)["effective"], leases.clause(shop)["min_months"]), ("notice_next", 0))

    def test_two_stages_by_index_and_a_rent_agreed_between(self):
        made = date(2026, 12, 22)
        series = {"2022-10": 112.0, "2024-04": 118.0, "2026-11": 124.1}
        first = leases.apply(self.home(), "index", date(2024, 5, 10), {m: v for m, v in series.items() if m <= "2024-04"})
        self.assertEqual(first["rents"][-1]["net"], by_hand(850, 112.0, 118.0))           # 895.54 from 2024-07
        both = leases.apply(first, "index", made, series)
        r = both["rents"][-1]
        self.assertEqual((r["from"], r["net"]), ("2027-02", by_hand(by_hand(850, 112.0, 118.0), 118.0, 124.1)))   # measured from the first
        s = " ".join(text(LT.index_letter(LT.company(COMPANY), both, {}, "2027-02", made, series)).split())
        self.assertIn("von 118,0 Punkten (April 2024) auf 124,1 Punkte (November 2026, zuletzt veröffentlicht) gestiegen", s)
        # the first stage's value as the tenant was told it, also where the index holds another now
        self.assertIn("von 118,0 Punkten", " ".join(text(LT.index_letter(LT.company(COMPANY), both, {}, "2027-02", made, dict(series, **{"2024-04": 118.1}))).split()))
        # a newer month known by the day it is made: not "zuletzt veröffentlicht"
        later = " ".join(text(LT.index_letter(LT.company(COMPANY), both, {}, "2027-02", made, dict(series, **{"2026-12": 124.4}))).split())
        self.assertIn("auf 124,1 Punkte (November 2026) gestiegen", later)
        # agreed anew after the base: neither a hint to raise nor a letter measured from the old base -- the base moved: both again
        agreed = leases.normalized(dict(self.home(), rents=[HOME["rents"][0], {"from": "2025-06", "net": 900, "utilities": 180, "heating": 70, "reason": "agreement"}]))
        self.assertEqual(leases.index_check(agreed, SERIES, made), {"rebase": "2025-06", "reached": False})
        with self.assertRaisesRegex(ValueError, "adjust.index.none"):
            leases.apply(agreed, "index", made, SERIES)
        stale = leases.normalized(dict(agreed, rents=agreed["rents"] + [{"from": "2027-02", "net": by_hand(900, 112.0, 124.1), "utilities": 180, "heating": 70,
                                                                          "reason": "index", "index_month": "2026-11", "index_value": 124.1}]))
        with self.assertRaisesRegex(ValueError, "^index_letter.rebase 2025-06$"):
            LT.index_letter(LT.company(COMPANY), stale, {}, "2027-02", made, SERIES)
        moved = leases.normalized(dict(agreed, adjust={"kind": "index", "index": dict(HOME["adjust"]["index"], base_month="2025-06")}))
        series2 = dict(SERIES, **{"2025-06": 119.8})
        chk = leases.index_check(moved, series2, made)
        self.assertEqual((chk["base_month"], chk["base_value"], chk["reached"]), ("2025-06", 119.8, True))
        done = leases.apply(moved, "index", made, series2)
        self.assertEqual(done["rents"][-1]["net"], by_hand(900, 119.8, 124.1))
        s = " ".join(text(LT.index_letter(LT.company(COMPANY), done, {}, "2027-02", made, series2)).split())
        self.assertIn("von 119,8 Punkten (Juni 2025)", s)
        # a changed advance alone moves no base
        adv = leases.normalized(dict(self.home(), rents=[HOME["rents"][0], {"from": "2025-06", "net": 850, "utilities": 200, "reason": "utilities"}]))
        self.assertTrue(leases.index_check(adv, SERIES, made)["reached"])

    def test_a_first_rent_before_the_start_and_a_deeper_cut(self):
        made = date(2026, 12, 22)
        lz = leases.apply(self.home(start="2023-03"), "index", made, SERIES)               # (its first rent from 2023-01)
        fig = LT.index_figures(lz, "2027-02", SERIES, made)
        self.assertEqual((fig["before"]["gross"], fig["after"]["gross"]), (1100.0, 1191.83))
        # the index fell, the rent cut deeper than it asks: said as such
        down = {"2022-10": 112.0, "2026-11": 104.0}
        lz = leases.apply(self.home(), "index", made, down)
        r = lz["rents"][-1]
        self.assertEqual(r["net"], by_hand(850, 112.0, 104.0))
        deeper = leases.normalized(dict(lz, rents=lz["rents"][:-1] + [dict(r, net=750)]))
        s = " ".join(text(LT.index_letter(LT.company(COMPANY), deeper, {}, "2027-02", made, down)).split())
        self.assertIn("Mietsenkung nach § 557b BGB", s); self.assertIn("Darüber hinaus senken wir die Nettomiete auf 750,00 EUR", s)
        self.assertNotIn("nur einen Teil", s)
        # an index value chained onto 2020 = 100 from a newer base year: shown as reckoned with
        self.assertEqual((LT._points(124.1), LT._points(124.0), LT._points(117.8235)), ("124,1", "124,0", "117,8235"))

    def test_random_index_letters(self):
        """Random leases with an index clause (home or not, with VAT or without, threshold in % or points, any share passed on,
        each way it takes effect), random index series and days: the stage Eintragen enters is what the index allows to the cent
        (as the tenant works it out); the letter states it -- the index values, the change, the amounts before and after, their
        sum, the tax --, reads back, fits within its margins; what the clause or the law does not allow is never written; told,
        the hint goes."""
        for seed in F.fuzz_seeds("Mieterhöhung nach Index"):
            with self.subTest(seed=seed), F.case(seed):
                self.random_index_case(random.Random(seed))

    def random_index_case(self, rnd):
        made = date(2026, 1, 1).fromordinal(date(2025, 6, 1).toordinal() + rnd.randint(0, 900))
        k_made = leases.month_key("%04d-%02d" % (made.year, made.month))
        k0 = k_made - rnd.randint(14, 60)
        home = rnd.random() < 0.5
        units = [{"name": rnd.choice(("Wohnung 1", "Laden EG", "Büro 3. OG", "Lager", "Stellplatz 4")), "kind": "housing" if home else rnd.choice(("commercial", "storage", "parking"))}
                 for _ in range(rnd.randint(1, 4))]
        taxable = not home and rnd.random() < 0.6
        base = round(rnd.uniform(95, 125), 1)
        series = {leases.month_of(k0 - 3): base}
        v = base
        for k in range(k0 - 2, k_made):                  # an index that rises mostly, falls at times; published a month or two late
            v = round(max(50.0, v + rnd.choice((0, 0.1, 0.2, 0.3, 0.4, 0.6, -0.1, -0.3, -0.8, 1.2))), 1)
            series[leases.month_of(k)] = v
        for k in range(k_made - rnd.randint(1, 2), k_made):
            series.pop(leases.month_of(k), None)
        ix = {"base_month": leases.month_of(k0 - 3), "factor_percent": rnd.choice((100, 100, 80, 75, 60, 50.5)),
              "min_months": rnd.choice((12, 12, 0, 24, 3)),
              "effective": rnd.choice(("notice_second", "notice_next", "auto"))}                # (a home: § 557b BGB whatever it says)
        if rnd.random() < 0.5:
            ix["threshold_percent"] = rnd.choice((0, 3, 5, 10))
        else:
            ix["threshold_points"] = rnd.choice((2, 5, 7.5))
        if rnd.random() < 0.2:                           # a base given as a value alone
            ix = dict(ix, base_month="", base_value=base)
        lz = leases.normalized({"id": "l1", "tenant": "Muster Mieter", "address": "Beispielweg %d\n12345 Musterstadt" % rnd.randint(1, 99),
                                "start": leases.month_of(k0), "units": units, "vat": "taxable" if taxable else "exempt", "vat_rate": rnd.choice((19, 7)),
                                "rents": [{"from": leases.month_of(k0), "net": rnd.randint(100, 10 ** 6) / 100, "utilities": rnd.choice((0, rnd.randint(0, 10 ** 5) / 100)),
                                           "heating": rnd.choice((0, rnd.randint(0, 10 ** 4) / 100)), "other": rnd.choice((0, 0, rnd.randint(0, 10 ** 4) / 100)),
                                           "reason": "start"}],
                                "adjust": {"kind": "index", "index": ix}})
        c = LT.company(COMPANY)
        chk = leases.index_check(lz, series, made)
        if not chk or not chk["reached"]:
            with self.assertRaises(ValueError):
                leases.apply(lz, "index", made, series)
            return
        done = leases.apply(lz, "index", made, series)
        r, prev = done["rents"][-1], done["rents"][-2]
        newest = max(series, key=leases.month_key)
        if ix["effective"] == "auto" and not home:      # (by itself: the first month the index reached it, not the newest -- never before the rent stood min_months)
            for m in sorted(series, key=leases.month_key):
                moved = series[m] - base
                far = abs(moved) >= ix["threshold_points"] - 1e-9 if "threshold_points" in ix else abs(moved / base * 100) >= ix["threshold_percent"] - 1e-9 and abs(moved) > 1e-9
                if far and leases.month_key(m) > k0 - 3 and leases.month_key(m) + 1 >= k0 + max(ix["min_months"], 1):
                    newest = m
                    break
        self.assertEqual((r["index_month"], r["index_value"]), (newest, series[newest]))
        self.assertEqual(r["net"], by_hand(prev["net"], chk["base_value"], series[newest], ix["factor_percent"]))
        self.assertEqual({p: r[p] for p in leases.PARTS[1:]}, {p: prev[p] for p in leases.PARTS[1:]})
        n = leases.notice(done, made)
        if n is None:                                   # (an automatic clause from a month begun long ago: nothing to tell)
            self.assertEqual(ix["effective"], "auto")
            return
        self.assertEqual((n["month"], n["net"], n["before"]), (r["from"], r["net"], prev["net"]))
        self.assertFalse(n["late"])                     # (entered today: never late)
        pdf = LT.index_letter(c, done, {"address": "Parkweg 10, 12345 Musterstadt"}, r["from"], made, series, invoice=taxable)
        fig = LT.index_figures(done, r["from"], series, made)
        self.assertEqual(fig["allowed"], r["net"])
        self.assertEqual(cents_(fig["net_before"] + fig["change"]), fig["net"])
        a, b = fig["after"], fig["before"]
        self.assertEqual(a["total_net"], cents_(a["net"] + a["utilities"] + a["heating"] + a["other"]))
        self.assertEqual(a["gross"], cents_(a["total_net"] + a["vat"]))
        self.assertEqual(fig["difference"], cents_(a["gross"] - b["gross"]))
        s = " ".join(text(pdf).split())
        for want in (LT.euro(prev["net"]), LT.euro(r["net"]), LT.euro(abs(fig["change"])), LT.euro(a["gross"]), LT._points(series[newest]),
                     LT._points(chk["base_value"]), LT.month_de(r["from"]), "Mieterhöhung" if r["net"] >= prev["net"] else "Mietsenkung"):
            self.assertIn(want, s)
        if taxable:
            self.assertIn(LT.euro(a["vat"]), s); self.assertIn(LT.euro(a["total_net"]), s)
        else:
            self.assertNotIn("Umsatzsteuer", s)
        self.assertEqual(("§ 557b Abs. 3 BGB" in s), home)
        if home:                                        # never sooner than the month after next, never by itself, a year unchanged
            self.assertGreaterEqual(leases.month_key(r["from"]), k_made + 2)
            self.assertGreaterEqual(leases.month_key(r["from"]) - leases.month_key(prev["from"]), 12)
            self.assertNotIn("Wertsicherungsklausel", s); self.assertNotIn("nachzuzahlen", s)
        ps = pages(pdf)
        self.assertEqual(overlaps(ps), [])
        for runs in ps:
            for x, y, t, size, bold in runs:
                self.assertGreaterEqual(x, 0); self.assertLessEqual(x + P.width(t, size, bold), P.PAGE_W + 0.01, t)
        self.assertIsNone(leases.notice(done, made, [(r["from"], r["net"])]))
        # too late, more than allowed: never written
        if ix["effective"] != "auto":
            later = date.fromordinal(leases.told_by(done, r["from"]).toordinal() + 1)
            with self.assertRaisesRegex(ValueError, "^index_letter.late "):
                LT.index_letter(c, done, {}, r["from"], later, series)
            nl = leases.notice(done, later)                                       # late -- until its month began two months ago
            self.assertEqual(nl is None, leases.month_key(r["from"]) < leases.month_key("%04d-%02d" % (later.year, later.month)) - 2)
            self.assertTrue(nl is None or nl["late"])
        greedy = leases.normalized(dict(done, rents=done["rents"][:-1] + [dict(r, net=cents_(r["net"] + 0.01))]))
        with self.assertRaisesRegex(ValueError, "^index_letter.more"):
            LT.index_letter(c, greedy, {}, r["from"], made, series)


def cents_(x):
    return float(Decimal(repr(x)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


class LogoInPackages(unittest.TestCase):
    """The logo is a path on this Mac: never in a settings package, never set by one (nor by a save from elsewhere) -- kept as
    stored; the rest of the letterhead travels."""

    def test_the_logo_stays_on_this_mac(self):
        import core
        lh = dict(COMPANY, logo="/Library/Muster/Logo.png", account="u-1 | Giro", color="#7a1f3d")
        cfg = core.merged_config({"areas": [{"id": "a1", "name": "Muster", "kind": "company", "letterhead": lh}]})
        pkg = core.export_package(cfg)
        sent = pkg["config"]["areas"][0]["letterhead"]
        self.assertNotIn("logo", sent)
        self.assertEqual((sent["name"], sent["color"]), ("Muster Verwaltung GbR", "#7a1f3d"))
        # read in here: the logo as stored; one sent along is passed over; an area without one stored gets none
        evil = json.loads(json.dumps(pkg)); evil["config"]["areas"][0]["letterhead"]["logo"] = "/etc/passwd"
        got, _u, _r = core.import_package(cfg, evil, None, "replace")
        self.assertEqual(next(b for b in got["areas"] if b["id"] == "a1")["letterhead"]["logo"], "/Library/Muster/Logo.png")
        bare = core.merged_config({"areas": [{"id": "a1", "name": "Muster", "kind": "company", "letterhead": dict(COMPANY)}]})
        got, _u, _r = core.import_package(bare, evil, None, "replace")
        self.assertFalse(next(b for b in got["areas"] if b["id"] == "a1")["letterhead"].get("logo"))
        # a save from elsewhere (keep_documents): the same
        sent_cfg = json.loads(json.dumps(cfg)); sent_cfg["areas"][0]["letterhead"]["logo"] = "/tmp/x.png"
        self.assertEqual(core.keep_documents(sent_cfg, cfg)["areas"][0]["letterhead"]["logo"], "/Library/Muster/Logo.png")
        sent_cfg["areas"][0]["letterhead"].pop("logo")
        self.assertEqual(core.keep_documents(sent_cfg, cfg)["areas"][0]["letterhead"]["logo"], "/Library/Muster/Logo.png")
        self.assertFalse(core.keep_documents(json.loads(json.dumps(sent_cfg)), bare)["areas"][0]["letterhead"].get("logo"))
        # a backup read back (at the Mac): the logo as set here, never one the file names
        import service as MS
        back = json.loads(json.dumps(cfg)); back["areas"][0]["letterhead"]["logo"] = "/Library/Muster/Scan.jpg"
        self.assertEqual(MS.restored_config(cfg, back)["areas"][0]["letterhead"]["logo"], "/Library/Muster/Logo.png")
        self.assertFalse(MS.restored_config(bare, back)["areas"][0]["letterhead"].get("logo"))
        self.assertEqual(MS.restored_config(cfg, back)["areas"][0]["letterhead"]["name"], "Muster Verwaltung GbR")

    def test_the_account_of_the_bank_travels_like_every_other(self):
        """letterhead.account is a reference to an account like the others: in a package without UUIDs by its path, read in
        by it (here: the same account again), one not found named as unresolved."""
        import core
        from model import Ledger, accounts_from_export, tx_from_export
        from test_e2e import MockBridge, reset_mock
        reset_mock()
        led = Ledger(accounts_from_export(MockBridge.state["accounts"]), tx_from_export(MockBridge.state["txs"]))
        a = led.accounts[F.uid("ga.kk")]
        cfg = core.merged_config({"areas": [{"id": "a1", "name": "Muster", "kind": "company", "accounts": [],
                                             "letterhead": dict(COMPANY, account="%s | %s" % (a.uuid, a.name))}]})
        pkg = core.export_package(cfg, "Test", strip_uuids=True, ledger=led)
        self.assertEqual(pkg["config"]["areas"][0]["letterhead"]["account"], a.path)
        self.assertNotIn(a.uuid, json.dumps(pkg))
        got, unresolved, _r = core.import_package(core.merged_config({}), pkg, led, "replace")
        self.assertEqual(unresolved, [])
        self.assertEqual(next(b for b in got["areas"] if b["id"] == "a1")["letterhead"]["account"], "%s | %s" % (a.uuid, a.name))
        gone = json.loads(json.dumps(pkg)); gone["config"]["areas"][0]["letterhead"]["account"] = "Nirgendbank Giro"
        got, unresolved, _r = core.import_package(core.merged_config({}), gone, led, "replace")
        self.assertEqual([(u["field"], u["label"]) for u in unresolved], [("areas.letterhead", "Nirgendbank Giro")])


# -- the service ----------------------------------------------------------------------------------------------------------------
import test_e2e as T            # noqa: E402


class Service(T._AppBase):
    def setUp(self):
        super().setUp()
        self.login(); self.run_and_wait()
        self.area = self.call("/api/dataset")[1]["main_area"]
        cfg = json.loads(json.dumps(self.app.config))
        cfg["areas"] = [dict(b, letterhead=COMPANY) if b.get("id") == self.area else b for b in cfg.get("areas") or []] or \
            [{"id": self.area, "name": "Muster", "kind": "company", "letterhead": COMPANY}]
        cfg["real_estate"] = [{"id": "o1", "name": "Parkweg", "area": self.area, "address": "Parkweg 10, 12345 Musterstadt",
                               "leases": [dict(lease(), id="l1")]}]
        home = tempfile.mkdtemp(prefix="kontor-home-"); self.addCleanup(shutil.rmtree, home, True)
        env = mock.patch.dict(os.environ, {"HOME": home}); env.start(); self.addCleanup(env.stop)
        self.folder = os.path.join(home, "Documents", "Kontor-Belege")              # (a linked file is handed out from the home folder only)
        cfg["receipts"] = dict(cfg.get("receipts") or {}, folder=self.folder)
        self.app.save_config(cfg)

    def files(self):
        return sorted(os.path.join(d, f) for d, _, fs in os.walk(self.folder) for f in fs)

    def test_made_after_the_click_numbered_written_kept_linked(self):
        code, r = self.call("/api/properties/invoices?id=o1")
        self.assertEqual(code, 200, r)
        st = r["leases"]["l1"]
        self.assertEqual((st["issued"], st["needed"]), ([], True))
        month = st["due"]
        # a preview: marked, no number given, nothing written or kept
        code, data, hdr = self.call("/api/properties/invoice.pdf?id=o1&lease=l1&month=" + month, raw=True)
        self.assertEqual(code, 200)
        self.assertIn(LT.PREVIEW, text(data))
        self.assertEqual((self.app.letters_issued(), self.files()), ([], []))
        # made: the first number of the series, the file in the receipt folder, the register, the link
        code, r = self.call("/api/properties/invoice", {"id": "o1", "lease_id": "l1", "month": month, "reason": ""})
        self.assertEqual(code, 200, r)
        e = r["letter"]
        self.assertEqual((e["number"], e["month"], e["gross"], e["replaces"]), ("MV-%d-01" % T.TODAY.year, month, 13090.0, ""))
        self.assertTrue(e["file"].startswith(os.path.join(self.folder, "Export", "Dokumente") + os.sep))   # (where the tax package goes: not
        os.symlink("gone.pdf", os.path.join(self.folder, "nowhere.pdf"))                                   # (a link to nothing: left out, no error)
        self.assertNotIn(e["file"], [os.path.join(self.folder, x["path"]) for x in Belege(self.app.store, self.app.config).listing()])  # a receipt)
        with open(e["file"], "rb") as f:
            made = f.read()
        self.assertIn("Dauerrechnung Nr. " + e["number"], text(made))
        self.assertEqual((st["e_invoice"], e["e_invoice"]), ([], True)); self.assertIn(b"<ram:ID>" + e["number"].encode() + b"</ram:ID>", attached(made)["factur-x.xml"][0])
        self.assertEqual(attached(data), {})                       # (the preview: no invoice in it)
        self.assertEqual(oct(os.stat(e["file"]).st_mode & 0o777), "0o600")
        doc = next(d for d in r["property"]["documents"] if d["path"] == e["file"])
        self.assertEqual(doc["title"], "Dauerrechnung " + e["number"])
        self.assertEqual(self.call("/api/properties/file?id=o1&doc=" + doc["id"], raw=True)[0], 200)
        self.assertFalse(r["leases"]["l1"]["needed"])
        # the rent changes (an index raise entered): a new one due, made with the next number, naming the one it replaces
        cfg = json.loads(json.dumps(self.app.config))
        lz = cfg["real_estate"][0]["leases"][0]
        nxt = leases.add_months(month, 1)
        lz["rents"].append({"from": nxt, "net": 9800, "utilities": 1200, "heating": 300, "other": 0, "reason": "index", "note": ""})
        self.app.save_config(cfg)
        st = self.call("/api/properties/invoices?id=o1")[1]["leases"]["l1"]
        self.assertEqual((st["due"], st["needed"], st["reason"]), (nxt, True, "Anpassung an den Verbraucherpreisindex"))
        code, r2 = self.call("/api/properties/invoice", {"id": "o1", "lease_id": "l1", "month": nxt, "reason": st["reason"]})
        self.assertEqual(code, 200, r2)
        e2 = r2["letter"]
        self.assertEqual((e2["number"], e2["replaces"], e2["gross"]), ("MV-%d-02" % T.TODAY.year, e["number"], round(11300 * 1.19, 2)))
        with open(e2["file"], "rb") as f:
            self.assertIn("Sie ersetzt die Dauerrechnung Nr. %s" % e["number"], text(f.read()))
        self.assertEqual([x["number"] for x in self.app.letters_issued()], [e["number"], e2["number"]])
        self.assertEqual([x["number"] for x in self.call("/api/properties/invoices?id=o1")[1]["leases"]["l1"]["issued"]], [e2["number"], e["number"]])

    def test_without_what_the_e_invoice_needs_the_pdf_alone(self):
        """The tenant's address without a postcode: said before the click, made as a PDF, the register says it carries none."""
        cfg = json.loads(json.dumps(self.app.config))
        cfg["real_estate"][0]["leases"][0]["address"] = "Handelsweg 5\nBeispielstadt"
        self.app.save_config(cfg)
        st = self.call("/api/properties/invoices?id=o1")[1]["leases"]["l1"]
        self.assertEqual(st["e_invoice"], ["address"])
        code, r = self.call("/api/properties/invoice", {"id": "o1", "lease_id": "l1", "month": st["due"], "reason": ""})
        self.assertEqual((code, r["letter"]["e_invoice"]), (200, False))
        with open(r["letter"]["file"], "rb") as f:
            self.assertEqual(attached(f.read()), {})

    def test_what_cannot_be_made_makes_nothing(self):
        cases = [({"id": "o9", "lease_id": "l1", "month": "2027-01"}, 404), ({"id": "o1", "lease_id": "l9", "month": "2027-01"}, 404),
                 ({"id": "o1", "lease_id": "l1", "month": "2027-13"}, 400), ({"id": "o1", "lease_id": "l1", "month": "2020-01"}, 400),
                 ({"id": "o1", "lease_id": "l1"}, 400), ({"id": ["o1"], "lease_id": {"a": 1}, "month": 5}, 404)]
        for body, want in cases:
            with self.subTest(body=body):
                self.assertEqual(self.call("/api/properties/invoice", body)[0], want)
        # a letterhead that lacks what an invoice needs
        cfg = json.loads(json.dumps(self.app.config))
        for b in cfg["areas"]:
            b["letterhead"] = dict(COMPANY, tax_number="")
        self.app.save_config(cfg)
        code, r = self.call("/api/properties/invoice", {"id": "o1", "lease_id": "l1", "month": "2027-01"})
        self.assertEqual(code, 400); self.assertIn("Steuernummer", r["error"])
        self.assertEqual(self.call("/api/properties/invoice.pdf?id=o1&lease=l1&month=2027-01", raw=True)[0], 400)
        self.assertEqual((self.app.letters_issued(), self.files()), ([], []))

    def test_never_over_a_file_and_never_a_number_twice(self):
        m = self.call("/api/properties/invoices?id=o1")[1]["leases"]["l1"]["due"]
        y = T.TODAY.year                                                         # (Kontor's today in these tests -- not the clock's)
        name = next(b.get("name") for b in self.app.config["areas"] if b.get("id") == self.area)
        where = os.path.join(self.folder, "Export", "Dokumente", re.sub(r"[^\w .,()-]+", "_", name).strip(" ._"), str(y))
        os.makedirs(where)
        squat = os.path.join(where, "MV-%d-01 Dauerrechnung Muster Handel GmbH.pdf" % y)
        with open(squat, "wb") as f:
            f.write(b"mine")
        import service as MS
        with mock.patch.object(MS.App, "letter_numbers", lambda me, folder: []):          # (the file came after the look at the folder)
            code, r = self.call("/api/properties/invoice", {"id": "o1", "lease_id": "l1", "month": m})
        self.assertEqual(code, 500, r)
        with open(squat, "rb") as f:
            self.assertEqual(f.read(), b"mine")                                  # never written over
        self.assertEqual(self.app.letters_issued(), [])                           # ... and no number given for it
        code, r = self.call("/api/properties/invoice", {"id": "o1", "lease_id": "l1", "month": m})
        self.assertEqual((code, r["letter"]["number"]), (200, "MV-%d-02" % y))   # (a file in the folder: its number is taken)
        os.remove(squat)
        nums = []
        for _ in range(3):
            code, r = self.call("/api/properties/invoice", {"id": "o1", "lease_id": "l1", "month": m})
            self.assertEqual(code, 200, r); nums.append(r["letter"]["number"])
        self.assertEqual(nums, ["MV-%d-%02d" % (y, i) for i in (3, 4, 5)])          # (01 lay there by hand, 02 is given: one more each)

    def test_a_number_never_again_whatever_was_lost(self):
        """The register (letters.json) lost or damaged, a backup loaded on another Mac: the numbers given stand in the files of
        the receipt folder (an iCloud file not on this Mac too) and on the property's documents -- none is given again."""
        y = T.TODAY.year
        m = self.call("/api/properties/invoices?id=o1")[1]["leases"]["l1"]["due"]
        e = self.call("/api/properties/invoice", {"id": "o1", "lease_id": "l1", "month": m})[1]["letter"]
        self.app.store.delete("letters.json")
        e2 = self.call("/api/properties/invoice", {"id": "o1", "lease_id": "l1", "month": m})[1]["letter"]
        self.assertEqual((e["number"], e2["number"]), ("MV-%d-01" % y, "MV-%d-02" % y))
        os.remove(e2["file"]); self.app.store.delete("letters.json")                       # (the document's number still tells)
        self.assertEqual(self.call("/api/properties/invoice", {"id": "o1", "lease_id": "l1", "month": m})[1]["letter"]["number"], "MV-%d-03" % y)
        with open(os.path.join(os.path.dirname(e["file"]), ".MV-%d-07 Dauerrechnung Muster Handel GmbH.pdf.icloud" % y), "wb") as f:
            f.write(b"stand-in")
        self.assertEqual(self.call("/api/properties/invoice", {"id": "o1", "lease_id": "l1", "month": m})[1]["letter"]["number"], "MV-%d-08" % y)

    def test_a_backup_carries_the_register_and_a_reset_clears_it(self):
        import service as MS
        m = self.call("/api/properties/invoices?id=o1")[1]["leases"]["l1"]["due"]
        e = self.call("/api/properties/invoice", {"id": "o1", "lease_id": "l1", "month": m})[1]["letter"]
        parts = MS.backup_parts({"letters": self.app.store.load("letters.json", {})})
        self.assertEqual([x["number"] for x in parts["letters"]["issued"]], [e["number"]])
        for bad in ({"issued": [{"number": 5}]}, {"issued": "x"}, {"issued": [{"number": "A", "net": "x"}]}, [1]):
            with self.assertRaises(ValueError):
                MS.backup_parts({"letters": bad})
        self.assertEqual(MS.backup_parts({"letters": {"issued": []}}), {})
        # an index letter (no number) and one noted as told: carried, never twice, never in the way of the invoices
        ix = [dict(e, number="", kind="index_letter", month="2027-01", sha="a" * 64, file=e["file"] + "x", net_before=9500, index_month="2026-10", index_value=124.5),
              dict(e, number="", kind="index_letter", by_hand=True, month="2026-01", sha="", file="", net_before=9000, index_month="2025-10", index_value=120.0)]
        parts = MS.backup_parts({"letters": {"issued": [e] + ix}})
        self.assertEqual(len(parts["letters"]["issued"]), 3)
        for bad in ({"issued": [dict(ix[0], kind="rent_invoice")]}, {"issued": [dict(ix[0], by_hand="ja")]}, {"issued": [dict(ix[0], index_value="x")]}):
            with self.assertRaises(ValueError):
                MS.backup_parts({"letters": bad})
        self.app.store.save("letters.json", {"issued": [e, ix[0]]})
        MS.restore_backup(self.app, {"config": json.loads(json.dumps(self.app.config)), "letters": {"issued": [e] + ix}})
        self.assertEqual([(x["number"], x["month"]) for x in self.app.letters_issued()], [("", "2026-01"), (e["number"], e["month"]), ("", "2027-01")])
        self.app.store.save("letters.json", {"issued": [e]})
        # read back (another Mac, a new start): those of the backup added to those made here -- none twice, none lost
        saved = self.app.store.load("letters.json", {})
        self.app.store.save("letters.json", {"issued": [dict(e, number="MV-2099-01")]})
        names = MS.restore_backup(self.app, {"config": json.loads(json.dumps(self.app.config)), "letters": saved})
        self.assertIn("erstellte Rechnungen", names)
        self.assertEqual([x["number"] for x in self.app.letters_issued()], [e["number"], "MV-2099-01"])
        MS.restore_backup(self.app, {"config": json.loads(json.dumps(self.app.config)), "letters": saved})
        self.assertEqual([x["number"] for x in self.app.letters_issued()], [e["number"], "MV-2099-01"])
        self.assertTrue(MS._KONTOR_FILE.search("letters.json.enc"))                          # (uninstalling takes it along)
        self.assertTrue(MS._KONTOR_FILE.search("letters.json.enc.damaged-2026-12-21-10-00-00"))

    def test_a_new_lease_never_inherits_a_deleted_ones_invoices(self):
        m = self.call("/api/properties/invoices?id=o1")[1]["leases"]["l1"]["due"]
        self.assertEqual(self.call("/api/properties/invoice", {"id": "o1", "lease_id": "l1", "month": m})[0], 200)
        self.assertEqual(self.call("/api/properties", {"id": "o1", "action": "lease_delete", "lease_id": "l1"})[0], 200)
        code, r = self.call("/api/properties", {"id": "o1", "action": "lease_save", "lease": dict(lease(tenant="Neu Mieter GmbH"), id="")})
        self.assertEqual(code, 200, r)
        lid = r["property"]["leases"][-1]["id"] if "property" in r else self.app.config["real_estate"][0]["leases"][-1]["id"]
        self.assertNotEqual(lid, "l1")
        st = self.call("/api/properties/invoices?id=o1")[1]["leases"][lid]
        self.assertEqual((st["issued"], st["needed"]), ([], True))

    def test_a_failure_halfway_leaves_nothing_half(self):
        """The register cannot be written: the file goes again, no number given, the next try works; the link cannot be
        saved: the invoice stands (given, kept, said), and the next one replaces it."""
        m = self.call("/api/properties/invoices?id=o1")[1]["leases"]["l1"]["due"]
        real = self.app.store.update
        def full(name, *a, **k):
            if name == "letters.json":
                raise OSError(28, "No space left on device")
            return real(name, *a, **k)
        with mock.patch.object(self.app.store, "update", full):
            self.assertEqual(self.call("/api/properties/invoice", {"id": "o1", "lease_id": "l1", "month": m})[0], 500)
        self.assertEqual((self.app.letters_issued(), self.files()), ([], []))
        with mock.patch.object(self.app, "save_config", side_effect=OSError(28, "No space left on device")):
            code, r = self.call("/api/properties/invoice", {"id": "o1", "lease_id": "l1", "month": m})
        self.assertEqual(code, 200, r)
        self.assertIs(r["letter"]["linked"], False)
        self.assertEqual(([x["number"] for x in self.app.letters_issued()], len(self.files())), (["MV-%d-01" % T.TODAY.year], 1))
        code, r = self.call("/api/properties/invoice", {"id": "o1", "lease_id": "l1", "month": m})
        self.assertEqual((code, r["letter"]["number"], r["letter"]["replaces"]), (200, "MV-%d-02" % T.TODAY.year, "MV-%d-01" % T.TODAY.year))
        self.assertNotIn("linked", r["letter"])

    def test_an_invoice_needs_its_recipient(self):
        cfg = json.loads(json.dumps(self.app.config))
        cfg["real_estate"][0]["leases"][0]["address"] = ""
        self.app.save_config(cfg)
        m = self.call("/api/properties/invoices?id=o1")[1]["leases"]["l1"]["due"]
        code, r = self.call("/api/properties/invoice", {"id": "o1", "lease_id": "l1", "month": m})
        self.assertEqual(code, 400); self.assertIn("Anschrift", r["error"])
        self.assertEqual(self.call("/api/properties/invoice.pdf?id=o1&lease=l1&month=" + m, raw=True)[0], 400)
        self.assertEqual((self.app.letters_issued(), self.files()), ([], []))

    def test_a_changed_amount_is_named_due(self):
        m = self.call("/api/properties/invoices?id=o1")[1]["leases"]["l1"]["due"]
        self.call("/api/properties/invoice", {"id": "o1", "lease_id": "l1", "month": m})
        cfg = json.loads(json.dumps(self.app.config))
        cfg["real_estate"][0]["leases"][0]["vat_rate"] = 7
        self.app.save_config(cfg)
        st = self.call("/api/properties/invoices?id=o1")[1]["leases"]["l1"]
        self.assertEqual((st["due"], st["needed"], st["reason_key"], st["reason"]), (m, True, "change", "geänderte Beträge"))
        code, r = self.call("/api/properties/invoice", {"id": "o1", "lease_id": "l1", "month": m})       # (none typed: Kontor's reason)
        self.assertEqual(r["letter"]["reason"], "geänderte Beträge")
        with open(r["letter"]["file"], "rb") as f:
            self.assertIn("(geänderte Beträge)", " ".join(text(f.read()).split()))
        self.assertFalse(r["leases"]["l1"]["needed"])


    # -- the declaration of a rent set by the index: seen, made after the click, written, kept, linked; the hint goes --------
    def test_the_index_letter_after_the_click_written_kept_linked(self):
        import price_index
        series = {"2022-10": 112.0, "2026-09": 123.7}
        cfg = json.loads(json.dumps(self.app.config))
        done = leases.apply(leases.normalized(dict(json.loads(json.dumps(HOME)), id="l1")), "index", T.TODAY, series)
        self.assertEqual((done["rents"][-1]["from"], done["rents"][-1]["net"]), ("2027-01", by_hand(850, 112.0, 123.7)))
        cfg["real_estate"][0]["leases"] = [done]
        self.app.save_config(cfg)
        with mock.patch.object(price_index, "known", lambda state: dict(series)):
            st = self.call("/api/properties/invoices?id=o1")[1]["leases"]["l1"]["index"]
            self.assertEqual((st["month"], st["by"], st["late"], st["needed"], st["made"], st["invoice"]), ("2027-01", "2026-11-30", False, True, [], False))
            # seen: marked, nothing written or kept
            code, data, hdr = self.call("/api/properties/index_letter.pdf?id=o1&lease=l1&month=2027-01", raw=True)
            self.assertEqual(code, 200, data[:200])
            self.assertIn(LT.INDEX_PREVIEW, text(data))
            self.assertEqual((self.app.letters_issued(), self.files()), ([], []))
            self.assertEqual(self.call("/api/properties/index_letter.pdf?id=o1&lease=l1&month=2027-02", raw=True)[0], 400)
            # made
            code, r = self.call("/api/properties/index_letter", {"id": "o1", "lease_id": "l1", "month": "2027-01"})
            self.assertEqual(code, 200, r)
            e = r["letter"]
            self.assertEqual((e["kind"], e["number"], e["month"], e["net_before"], e["net"], e["index_value"]), ("index_letter", "", "2027-01", 850.0, done["rents"][-1]["net"], 123.7))
            self.assertTrue(e["file"].startswith(os.path.join(self.folder, "Export", "Dokumente") + os.sep))
            self.assertTrue(os.path.basename(e["file"]).startswith("Mieterhöhung 2027-01 "))
            self.assertEqual(oct(os.stat(e["file"]).st_mode & 0o777), "0o600")
            with open(e["file"], "rb") as f:
                pdf = f.read()
            self.assertNotIn(LT.INDEX_PREVIEW, text(pdf)); self.assertIn("Mieterhöhung nach § 557b BGB", text(pdf))
            doc = next(d for d in r["property"]["documents"] if d["path"] == e["file"])
            self.assertEqual(doc["title"], tr("ix_doc_titel_s") % "01/2027")
            self.assertEqual(self.call("/api/properties/file?id=o1&doc=" + doc["id"], raw=True)[0], 200)
            ix = r["leases"]["l1"]["index"]
            self.assertEqual((ix["needed"], [x["file"] for x in ix["made"]]), (False, [e["file"]]))
            # made again (a lost paper): a second file beside it, never over it -- no number taken from the invoices' series
            code, r2 = self.call("/api/properties/index_letter", {"id": "o1", "lease_id": "l1", "month": "2027-01"})
            self.assertEqual(code, 200, r2)
            self.assertNotEqual(r2["letter"]["file"], e["file"])
            self.assertEqual(LT.next_number(LT.company(COMPANY)["prefix"], T.TODAY.year, self.app.letter_numbers(self.folder)), "MV-%d-01" % T.TODAY.year)
            # the report: told -- no hint under Offen
            import core
            rep = core.build_report(self.app.store, self.app.ledger, self.app.config, {}, T.TODAY, [])
            self.assertIsNone(rep["leases"]["o1"][0]["notice"])

    def test_told_on_paper_noted_without_a_letter_and_what_stops_one_said_before(self):
        import price_index
        series = {"2022-10": 112.0, "2026-09": 123.7}
        cfg = json.loads(json.dumps(self.app.config))
        done = leases.apply(leases.normalized(dict(json.loads(json.dumps(HOME)), id="l1")), "index", T.TODAY, series)
        greedy = json.loads(json.dumps(done)); greedy["rents"][-1]["net"] += 0.01
        cfg["real_estate"][0]["leases"] = [greedy]
        self.app.save_config(cfg)
        with mock.patch.object(price_index, "known", lambda state: dict(series)):
            st = self.call("/api/properties/invoices?id=o1")[1]["leases"]["l1"]["index"]
            self.assertEqual((st["needed"], st["error"]), (True, tr("ix_err_more")))          # (said on the card before any click)
            code, r = self.call("/api/properties/index_letter", {"id": "o1", "lease_id": "l1", "month": "2027-01", "by_hand": True})
            self.assertEqual(code, 200, r)
            e = r["letter"]
            self.assertEqual((e["kind"], e["by_hand"], e["file"], e["number"], e["month"]), ("index_letter", True, "", "", "2027-01"))
            self.assertEqual(self.files(), [])                                            # (nothing written, nothing linked)
            self.assertFalse(r["leases"]["l1"]["index"]["needed"])
            self.assertEqual([x.get("path") for x in r["property"].get("documents") or []], [])
            for body in ({"id": "o1", "lease_id": "l1", "month": "2026-12", "by_hand": True}, {"id": "o1", "lease_id": "l1", "month": "x", "by_hand": True}):
                self.assertEqual(self.call("/api/properties/index_letter", body)[0], 400)
            self.assertEqual(self.call("/api/properties/index_letter", {"id": "o9", "lease_id": "l1", "month": "2027-01", "by_hand": True})[0], 404)
            self.assertEqual(len(self.app.letters_issued()), 1)

    def test_a_damaged_register_leaves_the_leases_standing(self):
        import core
        import price_index
        series = {"2022-10": 112.0, "2026-09": 123.7}
        cfg = json.loads(json.dumps(self.app.config))
        cfg["real_estate"][0]["leases"] = [leases.apply(leases.normalized(dict(json.loads(json.dumps(HOME)), id="l1")), "index", T.TODAY, series)]
        self.app.save_config(cfg)
        with open(self.app.store.path("letters.json"), "wb") as f:
            f.write(b"kein Register")
        with mock.patch.object(price_index, "known", lambda state: dict(series)):
            rep = core.build_report(self.app.store, self.app.ledger, self.app.config, {}, T.TODAY, [])
        self.assertEqual(len(rep["leases"]["o1"]), 1)
        self.assertEqual(rep["leases"]["o1"][0]["notice"]["month"], "2027-01")             # (nothing told: the hint stands)

    def test_an_index_letter_that_cannot_be_made_makes_nothing(self):
        import price_index
        series = {"2022-10": 112.0, "2026-09": 123.7}
        cfg = json.loads(json.dumps(self.app.config))
        done = leases.apply(leases.normalized(dict(json.loads(json.dumps(HOME)), id="l1")), "index", T.TODAY, series)
        cfg["real_estate"][0]["leases"] = [done]
        self.app.save_config(cfg)
        with mock.patch.object(price_index, "known", lambda state: dict(series)):
            for body, want, words in [({"id": "o9", "lease_id": "l1", "month": "2027-01"}, 404, ""), ({"id": "o1", "lease_id": "l9", "month": "2027-01"}, 404, ""),
                                      ({"id": "o1", "lease_id": "l1", "month": "2027-13"}, 400, ""), ({"id": "o1", "lease_id": "l1", "month": "2026-12"}, 400, "keine Miete nach Index"),
                                      ({"id": ["o1"], "lease_id": {"a": 1}, "month": 5}, 404, "")]:
                with self.subTest(body=body):
                    code, r = self.call("/api/properties/index_letter", body)
                    self.assertEqual(code, want, r); self.assertIn(words, r.get("error", ""))
            # too late: the first month it can hold from, in words
            with mock.patch.object(T, "TODAY", date(2026, 12, 2)):
                code, r = self.call("/api/properties/index_letter", {"id": "o1", "lease_id": "l1", "month": "2027-01"})
            self.assertEqual(code, 400, r); self.assertIn("02/2027", r["error"])
            # more than the index allows
            cfg = json.loads(json.dumps(self.app.config))
            cfg["real_estate"][0]["leases"][0]["rents"][-1]["net"] += 0.01
            self.app.save_config(cfg)
            code, r = self.call("/api/properties/index_letter", {"id": "o1", "lease_id": "l1", "month": "2027-01"})
            self.assertEqual(code, 400); self.assertEqual(r["error"], tr("ix_err_more"))
        self.assertEqual((self.app.letters_issued(), self.files()), ([], []))

    def test_never_in_the_demo(self):
        import service as MS
        self.assertIn("/api/properties/invoice", MS.DEMO_NEVER)
        self.assertIn("/api/properties/index_letter", MS.DEMO_NEVER)
        self.assertIn("/api/properties/index_letter.pdf", MS.DEMO_GET)
        self.assertFalse(MS.demo_allowed("POST", "/api/properties/index_letter", {}))
        self.assertTrue({"/api/properties/invoices", "/api/properties/invoice.pdf", "/api/letterhead/sample.pdf"} <= MS.DEMO_GET)
        self.assertFalse(MS.demo_allowed("POST", "/api/properties/invoice", {}))

    # -- the letterhead: its sample, the bank from MoneyMoney, the logo (a picture on this Mac), where documents go ------------
    def sample(self, area=None):
        code, data, _h = self.call("/api/letterhead/sample.pdf?area=" + (area or self.area), raw=True)
        return code, data

    def put(self, lh, at_mac=True):
        cfg = json.loads(json.dumps(self.app.config))
        for b in cfg["areas"]:
            if b.get("id") == self.area:
                b["letterhead"] = lh
        if at_mac:
            return self.call("/api/config", {"config": cfg, "anyway": True}, method="PUT")
        with mock.patch.object(self.srv.RequestHandlerClass, "_at_mac", lambda h, s: False):        # (an added iPhone)
            return self.call("/api/config", {"config": cfg, "anyway": True}, method="PUT")

    def lh(self):
        return next(b for b in self.app.config["areas"] if b.get("id") == self.area)["letterhead"]

    def test_the_sample_shows_the_letterhead_and_keeps_nothing(self):
        code, data = self.sample()
        self.assertEqual(code, 200)
        s = text(data)
        for want in ("Muster Verwaltung GbR", "Muster – Rechnung Nr. MV-%d-00" % T.TODAY.year, "Seite 1 von 1", "Steuernummer: 123/456/78901",
                     LT.euro(LT.sample_figures()["gross"] / 100.0), "IBAN: DE02 1001 0010 0006 8201 01", "Mit freundlichen Grüßen"):
            self.assertIn(want, s)
        self.assertEqual((self.app.letters_issued(), self.files()), ([], []))           # (a look: no number, no file)
        self.assertEqual(self.sample("nirgends")[0], 404)
        self.put({})                                                                      # (nothing entered yet: still a look, the area's name)
        code, data = self.sample()
        name = next(b.get("name") for b in self.app.config["areas"] if b.get("id") == self.area)
        self.assertEqual(code, 200); self.assertIn(name, text(data))

    def test_the_bank_from_the_account_in_moneymoney(self):
        """An account chosen: its IBAN as MoneyMoney holds it now (and its BIC where it holds one) -- what was typed only where
        none is chosen or it is gone."""
        ref = F.uid("ga.kk") + " | Stadtbank Kontokorrent"
        self.assertEqual(self.put(dict(COMPANY, account=ref))[0], 200)
        s = text(self.sample()[1])
        self.assertIn("IBAN: DE02 7015 0000 0000 5949 37", s)
        self.assertIn("BIC: MUSTDEXX", s)                                                 # (a bank code there, no BIC: as typed)
        acc = self.app.ledger.resolve(ref)
        with mock.patch.object(acc, "bank_code", "STADDEMMXXX"):
            self.assertIn("BIC: STADDEMMXXX", text(self.sample()[1]))
            comp = self.app.letter_company(next(b for b in self.app.config["areas"] if b.get("id") == self.area))
            self.assertEqual((comp["iban"], comp["bic"]), ("DE02701500000000594937", "STADDEMMXXX"))
        self.put(dict(COMPANY, account="00000000-0000-0000-0000-000000000000 | Weg"))      # (the account gone: as typed)
        self.assertIn("IBAN: DE02 1001 0010 0006 8201 01", text(self.sample()[1]))
        # gone, and another account bears its name: never that one's IBAN (the tenant would pay into it) -- as typed
        self.put(dict(COMPANY, account="00000000-0000-0000-0000-000000000000 | Hausbank Giro"))
        s = text(self.sample()[1])
        self.assertIn("IBAN: DE02 1001 0010 0006 8201 01", s); self.assertNotIn("DE02 1203", s)
        self.put(dict(COMPANY, account=F.uid("ga.kk").upper()))                            # (its UUID alone, in capitals: found)
        self.assertIn("IBAN: DE02 7015 0000 0000 5949 37", text(self.sample()[1]))

    def test_the_logo_set_at_the_mac_checked_and_drawn(self):
        home = os.environ["HOME"]
        logo, bad = os.path.join(home, "Logo.png"), os.path.join(home, "Logo.txt")
        with open(logo, "wb") as f:
            f.write(png(40, 10, 6, rgba(40, 10)))
        with open(bad, "w") as f:
            f.write("kein Bild")
        self.assertNotIn(b"/Subtype /Image", self.sample()[1])                              # (none set: the short name)
        code, r = self.put(dict(COMPANY, logo=bad))
        self.assertEqual(code, 400); self.assertEqual(r["error"], tr("s_logo_falsch"))
        code, r = self.put(dict(COMPANY, logo=os.path.join(home, "fehlt.png")))
        self.assertEqual(code, 400); self.assertEqual(r["error"], tr("s_datei_nicht_gefunden"))
        self.assertEqual(self.put(dict(COMPANY, logo=logo))[0], 200)
        self.assertEqual(self.lh()["logo"], logo)
        data = self.sample()[1]
        self.assertIn(b"/Subtype /Image", data); self.assertIn(b"/SMask", data)
        self.assertNotIn("MUSTER", [r[2] for p in pages(data) for r in p])
        # gone or damaged later: the letter without it (never an error), the path not in the log
        os.remove(logo)
        with self.assertLogs(level="WARNING") as cm:
            code, data = self.sample()
        self.assertEqual(code, 200); self.assertNotIn(b"/Subtype /Image", data)
        self.assertFalse(any(home in m for m in cm.output))
        # from an added iPhone: the logo stays as the Mac set it, whatever comes (a path is chosen at the Mac only)
        with open(logo, "wb") as f:
            f.write(png(40, 10, 6, rgba(40, 10)))
        self.assertEqual(self.put(dict(COMPANY, logo=bad), at_mac=False)[0], 200)
        self.assertEqual(self.lh()["logo"], logo)
        self.assertEqual(self.put(dict(COMPANY, name="Muster Neu GbR"), at_mac=False)[0], 200)
        self.assertEqual((self.lh()["logo"], self.lh()["name"]), (logo, "Muster Neu GbR"))
        self.assertEqual(self.put(dict(COMPANY, logo=""))[0], 200)                         # (at the Mac: taken away)
        self.assertNotIn("logo", {k for k, v in self.lh().items() if v})

    def test_numbers_in_the_folder_used_before_still_count(self):
        """Invoices went to Rechnungen/ in the receipt folder at first: their numbers are taken; a new one goes to Export/Dokumente."""
        y = T.TODAY.year
        name = next(b.get("name") for b in self.app.config["areas"] if b.get("id") == self.area)
        old = os.path.join(self.folder, "Rechnungen", re.sub(r"[^\w .,()-]+", "_", name).strip(" ._"), str(y))
        os.makedirs(old)
        with open(os.path.join(old, "MV-%d-04 Dauerrechnung Muster Handel GmbH.pdf" % y), "wb") as f:
            f.write(b"%PDF")
        m = self.call("/api/properties/invoices?id=o1")[1]["leases"]["l1"]["due"]
        code, r = self.call("/api/properties/invoice", {"id": "o1", "lease_id": "l1", "month": m})
        self.assertEqual((code, r["letter"]["number"]), (200, "MV-%d-05" % y))
        self.assertEqual(os.path.dirname(r["letter"]["file"]), os.path.join(self.folder, "Export", "Dokumente", os.path.basename(os.path.dirname(old)), str(y)))
        self.assertEqual(r["letter"]["company"], "Muster Verwaltung GbR")                 # (the name of the day it was made)


# -- a TrueType font made here (no font file in the repo): a few glyphs (boxes), a composite one, the tables a reader needs ---
class Charges(T._AppBase):
    """The service charge statement of a lease through the service: the costs of the property's categories (Kontor's proposal
    until confirmed) and entered by hand, the advances its tenant paid (Soll/Ist), a preview without a number, the statement
    made after the click (numbered, written, kept, linked, no longer due), the new advance entered into the lease."""
    def setUp(self):
        super().setUp()
        self.login(); self.run_and_wait()
        self.ga = T.F.uid("ga")
        cfg = json.loads(json.dumps(self.app.config))
        cfg["areas"] = [dict(b, letterhead=COMPANY) if b.get("id") == self.ga else b for b in cfg.get("areas") or []]
        if not any(b.get("id") == self.ga for b in cfg["areas"]):
            cfg["areas"].append({"id": self.ga, "name": "Alpha GbR", "kind": "company", "letterhead": COMPANY})
        lz = {"id": "l1", "tenant": "Muster Mieter", "address": "Parkweg 10\n12345 Musterstadt", "start": "2026-01",
              "units": [{"name": "Wohnung 1", "kind": "housing", "area_sqm": 80}], "payers": [{"name": "Mieter"}],
              "rents": [{"from": "2026-01", "net": 9300, "utilities": 200, "reason": "start"}]}
        cfg["real_estate"] = [{"id": "o1", "name": "Parkweg", "area": self.ga, "category": "Vermietung\\Parkweg",
                               "address": "Parkweg 10, 12345 Musterstadt", "leases": [lz], "charges": {"start": 11}}]
        home = tempfile.mkdtemp(prefix="kontor-home-"); self.addCleanup(shutil.rmtree, home, True)
        env = mock.patch.dict(os.environ, {"HOME": home}); env.start(); self.addCleanup(env.stop)
        self.folder = os.path.join(home, "Documents", "Kontor-Belege")
        cfg["receipts"] = dict(cfg.get("receipts") or {}, folder=self.folder)
        self.app.save_config(cfg)

    def act(self, **body):
        return self.call("/api/properties", dict(body, id="o1", period="2025-11"))

    def test_statement_from_proposal_to_letter_and_advance(self):
        code, r = self.call("/api/properties/charges?id=o1")
        self.assertEqual(code, 200, r)
        st = r["charges"]
        self.assertEqual((st["period"], st["periods"], st["from"], st["to"], st["days"]), ("2025-11", ["2026-11", "2025-11"], "2025-11", "2026-10", 365))
        hg = next(it for it in st["items"] if it["name"] == "Hausgeld")
        self.assertEqual((hg["kind"], hg["proposed"], hg["gross"], hg["count"]), ("", True, 9600.0, 12))     # (Nov..Oct, 800 each)
        self.assertNotIn("Mieteinnahmen", [it["name"] for it in st["items"]])                                 # (money in alone: its rent)
        self.assertTrue(st["blocked"])
        row = st["leases"][0]
        self.assertEqual((row["days"], row["advances_due"], row["advances_paid"], row["status"]), (304, 2000.0, 2000.0, "due"))
        self.assertEqual(self.call("/api/dataset")[1]["charges_due"]["o1"][0]["period"], "2025-11")
        # a preview while a category is only proposed: refused, and nothing made
        code, r = self.call("/api/properties/charges.pdf?id=o1&lease=l1&period=2025-11", raw=True)[:2]
        self.assertEqual(code, 400)
        # confirmed (not passed on), the building's area, two costs by hand
        self.assertEqual(self.act(action="charges_cat", path=hg["path"], setting={"kind": ""})[0], 200)
        self.assertEqual(self.act(action="charges_settings", start=11, area=100)[0], 200)
        self.assertEqual(self.act(action="charges_item", item={"name": "", "kind": "1", "amount": 600, "rate": 0, "key": "area"})[0], 200)
        code, r = self.act(action="charges_item", item={"name": "Wasser laut WEG-Abrechnung", "kind": "2", "amount": 1070, "rate": 7, "key": "area"})
        self.assertEqual(code, 200, r)
        st = r["charges"]
        row = st["leases"][0]
        # 80 of 100 m² for 304 of 365 days: 600 x 24,320 / 36,500 = 399.78; 1,070 x the same = 712.94
        self.assertEqual([ln["amount"] for ln in row["lines"]], [399.78, 712.94])
        self.assertEqual((row["costs"], row["total"], row["prepaid"], row["balance"], st["blocked"]), (1112.72, 1112.72, 2000.0, -887.28, False))
        self.assertEqual(row["proposal"], {"from": "2026-12", "utilities": 112.0, "heating": 0.0, "now_utilities": 200.0, "now_heating": 0.0, "changes": True})
        # wrong values: refused, nothing saved
        for body in ({"action": "charges_cat", "path": hg["path"], "setting": {"kind": "99"}}, {"action": "charges_period", "persons": {"l9": 2}},
                     {"action": "charges_settings", "start": 13}, {"action": "charges_item", "item": {"kind": "2", "amount": "x"}},
                     {"action": "charges_period", "values": {"h1": {"l1": -5}}}, {"action": "charges_advance", "lease_id": "l1", "month": "2026-12"}):
            before = json.dumps(self.app.config.get("real_estate"), sort_keys=True)
            code, r = self.act(**body)
            self.assertEqual(code, 400, (body, r))
            self.assertEqual(json.dumps(self.app.config.get("real_estate"), sort_keys=True), before)
        # the preview: marked, no number given, nothing written or kept
        code, data, hdr = self.call("/api/properties/charges.pdf?id=o1&lease=l1&period=2025-11", raw=True)
        self.assertEqual(code, 200)
        txt = text(data)
        for want in (LT.PREVIEW_SC, "Abrechnungszeitraum", "Gesamtkosten\n", "Grundsteuer", "WEG-Abrechnung", "399,78", "712,94", "1.112,72",
                     "2.000,00", "Guthaben", "887,28", "304 von 365 Tagen", "§ 4 Nr. 12"):
            self.assertIn(want, txt)
        self.assertEqual((self.app.letters_issued(), self.files()), ([], []))
        # made: numbered, written, kept, linked; no longer due
        code, r = self.call("/api/properties/charges/letter", {"id": "o1", "lease_id": "l1", "period": "2025-11"})
        self.assertEqual(code, 200, r)
        e = r["letter"]
        self.assertEqual((e["number"], e["kind"], e["period"], e["balance"], e["lease"]), ("MV-%d-01" % T.TODAY.year, "statement", "2025-11", -887.28, "l1"))
        self.assertEqual(self.files(), [e["file"]])
        with open(e["file"], "rb") as f:
            made = f.read()
        self.assertIn("Betriebskostenabrechnung Nr. " + e["number"], text(made))
        row = r["charges"]["leases"][0]                          # (free of tax: no e-invoice)
        self.assertEqual((row["e_invoice"], row["made"][0]["e_invoice"], e["e_invoice"], attached(made)), (None, False, False, {}))
        self.assertEqual(row["status"], "made")
        self.assertTrue(any(d.get("number") == e["number"] for d in r["property"]["documents"]))
        self.assertNotIn("o1", self.call("/api/dataset")[1]["charges_due"])
        # the new advance into the lease, from the month after this one
        p = r["charges"]["leases"][0]["proposal"]
        code, r = self.act(action="charges_advance", lease_id="l1", month=p["from"], utilities=p["utilities"], heating=p["heating"])
        self.assertEqual(code, 200, r)
        stage = r["property"]["leases"][0]["rents"][-1]
        self.assertEqual((stage["from"], stage["utilities"], stage["net"], stage["reason"]), ("2026-12", 112.0, 9300.0, "utilities"))
        self.assertEqual(self.act(action="charges_advance", lease_id="l1", month=p["from"], utilities=100, heating=0)[0], 400)   # (that month has one)
        # a statement made now names it
        code, data, hdr = self.call("/api/properties/charges.pdf?id=o1&lease=l1&period=2025-11", raw=True)
        self.assertEqual(code, 200)
        self.assertIn("112,00 EUR für Betriebskosten", text(data))
        self.assertIn("Dezember 2026", text(data))

    def confirmed(self, **lease_more):
        cfg = json.loads(json.dumps(self.app.config)); cfg["real_estate"][0]["leases"][0].update(lease_more); self.app.save_config(cfg)
        for c in self.call("/api/properties/charges?id=o1")[1]["charges"]["items"]:
            self.assertEqual(self.act(action="charges_cat", path=c["path"], setting={"kind": ""})[0], 200)
        self.assertEqual(self.act(action="charges_settings", start=11, area=100)[0], 200)

    def test_a_second_statement_names_the_one_it_replaces(self):
        """A corrected statement of the same period says which one it replaces (number and day, § 31 Abs. 5 UStDV) -- the letter, its
        data and the preview; one of another period or another lease does not."""
        self.confirmed(vat="taxable", vat_rate=19, units=[{"name": "Laden", "kind": "commercial", "area_sqm": 80}])
        make = lambda: self.call("/api/properties/charges/letter", {"id": "o1", "lease_id": "l1", "period": "2025-11"})
        self.assertEqual(self.act(action="charges_item", item={"name": "", "kind": "1", "amount": 600, "rate": 0, "key": "area"})[0], 200)
        self.assertEqual(self.act(action="charges_period", prepaid={"l1": 238})[0], 200)
        code, r = make(); self.assertEqual(code, 200, r)
        first = r["letter"]; self.assertNotIn("replaces", first)
        with open(first["file"], "rb") as f:
            self.assertNotIn("ersetzt", text(f.read()))
        self.assertIsNone(self.app.statement_before("o1", "l1", "2024-11")); self.assertIsNone(self.app.statement_before("o1", "l2", "2025-11"))
        says = "ersetzt die Betriebskostenabrechnung Nr. %s vom %s." % (first["number"], T.TODAY.strftime("%d.%m.%Y"))
        self.assertIn(says, " ".join(text(self.call("/api/properties/charges.pdf?id=o1&lease=l1&period=2025-11", raw=True)[1]).split()))
        code, r = make(); self.assertEqual((code, r["letter"]["replaces"]), (200, first["number"]))
        with open(r["letter"]["file"], "rb") as f:
            made = f.read()
        self.assertIn(says, " ".join(text(made).split()))
        self.assertIn("Diese Betriebskostenabrechnung ersetzt die Nr. %s vom" % first["number"], attached(made)["factur-x.xml"][0].decode())

    def test_a_statement_with_no_cost_is_no_e_invoice(self):
        """Nothing passed on, only advances to give back: an invoice needs a line -- the PDF alone, not an error."""
        self.confirmed(vat="taxable", vat_rate=19, units=[{"name": "Laden", "kind": "commercial", "area_sqm": 80}])
        code, r = self.act(action="charges_period", prepaid={"l1": 238}); self.assertEqual(code, 200, r)
        self.assertIsNone(r["charges"]["leases"][0]["e_invoice"]); self.assertEqual(r["charges"]["leases"][0]["lines"], [])
        code, r = self.call("/api/properties/charges/letter", {"id": "o1", "lease_id": "l1", "period": "2025-11"})
        self.assertEqual((code, r.get("letter", {}).get("e_invoice")), (200, False), r)
        with open(r["letter"]["file"], "rb") as f:
            self.assertEqual(attached(f.read()), {})

    def test_advances_before_the_transactions_kontor_knows(self):
        """Kontor knows the account only from the middle of the period: what was paid before is unknown -- not nothing. No statement
        until you enter it; without an advance in those months nothing is missing."""
        self.confirmed(start="2025-11", rents=[{"from": "2025-11", "net": 9300, "utilities": 200, "reason": "start"}])
        self.assertEqual(self.act(action="charges_item", item={"name": "", "kind": "1", "amount": 600, "rate": 0, "key": "area"})[0], 200)
        row = lambda: self.call("/api/properties/charges?id=o1&period=2025-11")[1]["charges"]["leases"][0]
        led = self.app.ledger; known = {u: [t for t in txs if t.booking_date >= date(2026, 3, 1)] for u, txs in led._by_account.items()}
        with mock.patch.object(leases, "known_days", return_value=[date(2026, 3, 1)]), mock.patch.object(led, "_by_account", known):          # (known from March 2026 on)
            self.assertIsNone(row()["prepaid"])
            code, r = self.call("/api/properties/charges/letter", {"id": "o1", "lease_id": "l1", "period": "2025-11"})
            self.assertEqual((code, r["error"]), (400, tr("sc_err_prepaid")))
            self.assertEqual(self.act(action="charges_period", prepaid={"l1": 2400})[0], 200)
            self.assertEqual(row()["prepaid"], 2400.0)

    def test_a_letter_that_cannot_be_written_names_no_path(self):
        """The page may stand on an iPhone: why, without where on the Mac."""
        self.confirmed()
        def full(*a, **k):
            raise OSError(28, "No space left on device", os.path.join(self.folder, "x.pdf"))
        for path, what in (("/api/properties/charges/letter", "statement_make"), ("/api/properties/invoice", "letter_make"), ("/api/properties/index_letter", "letter_index_make"),
                           ("/api/properties/reminder", "letter_reminder_make")):
            with mock.patch.object(self.app, what, side_effect=full):
                code, r = self.call(path, {"id": "o1", "lease_id": "l1", "period": "2025-11", "month": "2026-01"})
            self.assertEqual(code, 500, (path, r)); self.assertIn("No space left", r["error"]); self.assertNotIn(self.folder, r["error"], path)

    def test_a_statement_with_vat_is_an_e_invoice_too(self):
        """Through the service: a lease with VAT -- said on the tab before, in the file made, kept with it; the tenant's address without
        a postcode: named there, and the PDF alone."""
        def lease_is(**more):
            cfg = json.loads(json.dumps(self.app.config)); cfg["real_estate"][0]["leases"][0].update(vat="taxable", vat_rate=19, units=[{"name": "Laden", "kind": "commercial", "area_sqm": 80}], **more); self.app.save_config(cfg)
        lease_is()
        for c in self.call("/api/properties/charges?id=o1")[1]["charges"]["items"]:
            self.assertEqual(self.act(action="charges_cat", path=c["path"], setting={"kind": ""})[0], 200)
        self.assertEqual(self.act(action="charges_settings", start=11, area=100)[0], 200)
        self.assertEqual(self.act(action="charges_item", item={"name": "", "kind": "1", "amount": 600, "rate": 0, "key": "area"})[0], 200)
        code, r = self.act(action="charges_period", prepaid={"l1": 238})
        self.assertEqual(code, 200, r)
        row = r["charges"]["leases"][0]; self.assertEqual((row["e_invoice"], row["costs"], row["vat"], row["balance"]), ([], 399.78, 75.96, 237.74))
        make = lambda: self.call("/api/properties/charges/letter", {"id": "o1", "lease_id": "l1", "period": "2025-11"})
        code, r = make(); self.assertEqual(code, 200, r)
        with open(r["letter"]["file"], "rb") as f:
            xml = attached(f.read())["factur-x.xml"][0].decode()
        for want in ("<ram:ID>%s</ram:ID>" % r["letter"]["number"], "<ram:GrandTotalAmount>475.74<", "<ram:TotalPrepaidAmount>238.00<", "<ram:DuePayableAmount>237.74<",
                     "200,00 EUR netto zuzüglich 38,00 EUR darauf entfallender Umsatzsteuer"):
            self.assertIn(want, xml)
        self.assertEqual((r["letter"]["e_invoice"], r["charges"]["leases"][0]["made"][-1]["e_invoice"]), (True, True))
        lease_is(address="Handelsweg 5\nBeispielstadt")
        self.assertEqual(self.call("/api/properties/charges?id=o1&period=2025-11")[1]["charges"]["leases"][0]["e_invoice"], ["address"])
        code, r = make(); self.assertEqual((code, r["letter"]["e_invoice"]), (200, False))
        with open(r["letter"]["file"], "rb") as f:
            self.assertEqual(attached(f.read()), {})

    def test_statement_with_vat_deducts_the_advances_and_their_vat(self):
        """A shop with VAT: the costs net, their VAT, gross; the advances paid deducted net and with the VAT the standing invoice
        named on them (§ 14 Abs. 5 S. 2 UStG), the VAT in the balance named; "other operating costs" by the category's own name."""
        import service_charges as SC
        lz = lease(start="2025-01", rents=[{"from": "2025-01", "net": 900, "utilities": 42.5, "reason": "start"}])
        rows = [{"id": 1, "date": "2026-03-01", "amount": -176.5, "path": "V / Haus / Wartung Rauchmelder", "rel": "wartung rauchmelder", "rate": 0}]
        cfg = SC.settings({"area": 100, "cats": {"V / Haus / Wartung Rauchmelder": {"kind": "17", "key": "units"}}})
        st = SC.statement(cfg, "2026-01", [lz], rows, {"l1": {"2026-%02d" % m: 1121.58 for m in range(1, 13)}}, {}, date(2027, 2, 1))
        row = st["leases"][0]
        txt = text(LT.charges_statement(LT.company(COMPANY), lz, {"name": "Parkweg", "address": "Parkweg 10, 12345 Musterstadt"}, st, row, "MV-2027-01", date(2027, 2, 1)))
        for want in ("Wartung Rauchmelder", "176,50", "33,54", "210,04", "abzüglich Ihrer Vorauszahlungen (netto)", "-510,00",
                     "abzüglich der darauf entfallenden Umsatzsteuer", "-96,96", "Guthaben", "396,92", "63,42 EUR Umsatzsteuer", "§ 9 UStG"):
            self.assertIn(want, txt)
        # net and VAT of opposite signs: 510.01 net against 510.00 net paid, VAT 96.90 against 96.96 -- each as it goes in
        rows = [dict(rows[0], amount=-510.01)]
        st = SC.statement(cfg, "2026-01", [lz], rows, {"l1": {"2026-%02d" % m: 1121.58 for m in range(1, 13)}}, {}, date(2027, 2, 1))
        row = st["leases"][0]
        self.assertEqual((row["balance"], row["balance_vat"]), (-0.05, -0.06))
        txt = text(LT.charges_statement(LT.company(COMPANY), lz, {"name": "Parkweg", "address": "Parkweg 10, 12345 Musterstadt"}, st, row, "MV-2027-02", date(2027, 2, 1)))
        self.assertIn("Das Guthaben setzt sich zusammen aus -0,01 EUR netto und 0,06 EUR Umsatzsteuer (19 %).", " ".join(txt.split()))

    def test_only_leases_to_come_and_wrong_requests(self):
        """Every lease still to come: the period running now, no error; requests of the wrong shape refused, nothing saved."""
        cfg = json.loads(json.dumps(self.app.config))
        cfg["real_estate"][0]["leases"][0].update(start="2027-12", rents=[{"from": "2027-12", "net": 9300, "utilities": 200, "reason": "start"}])
        self.app.save_config(cfg)
        code, r = self.call("/api/properties/charges?id=o1")
        self.assertEqual((code, r["charges"]["period"], r["charges"]["leases"]), (200, "2026-11", []))
        before = json.dumps(self.app.config.get("real_estate"), sort_keys=True)
        for body in ({"action": "charges_item", "item": [1, 2]}, {"action": "charges_period", "values": {"x" * 5: {"l1": 1}}},
                     {"action": "charges_period", "values": {"c:" + "x" * 700: {"l1": 1}}}):
            self.assertEqual(self.act(**body)[0], 400, body)
        self.assertEqual(json.dumps(self.app.config.get("real_estate"), sort_keys=True), before)

    def files(self):
        return sorted(os.path.join(d, f) for d, _, fs in os.walk(self.folder) for f in fs)


def _box(x0, y0, x1, y1) -> bytes:
    """A simple glyph: one contour of four points (all on the curve, coordinates as 16-bit deltas)."""
    pts = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
    xs, ys, px, py = b"", b"", 0, 0
    for x, y in pts:
        xs += struct.pack(">h", x - px); ys += struct.pack(">h", y - py); px, py = x, y
    return struct.pack(">hhhhh", 1, x0, y0, x1, y1) + struct.pack(">H", 3) + struct.pack(">H", 0) + bytes([1] * 4) + xs + ys


def font_tables(name="Muster-Regular", fs_type=0, chars="", upem=1000, fmt12=False, version=4):
    """The tables of a font: glyph 0 (.notdef), one box per letter of chars (width 400 + 7 per glyph number), "¨" and "Ä" as a
    composite of "A" and "¨" where both are there. (code point -> glyph) by cmap 4, and 12 where asked (also beyond the BMP)."""
    chars = "".join(dict.fromkeys(chars or " ?AÄÖÜäöüßHalo€.,-–„“0123456789MusterGbRlEUnchtSiekrw:()/€"))
    order = [c for c in chars if c != "Ä"]
    if "A" in order and "Ä" in chars:
        order.append("\u00a8")
    glyphs, cmap = [_box(50, 0, 350, 700)], {}
    for c in order:
        cmap[c] = len(glyphs)
        glyphs.append(b"" if c == " " else _box(60, 0, 300 + (len(glyphs) % 50), 600))
    if "A" in order and "Ä" in chars:                      # composite: A and the dieresis above it
        cmap["Ä"] = len(glyphs)
        comp = struct.pack(">hhhhh", -1, 0, 0, 400, 800)
        comp += struct.pack(">HHhh", 0x0001 | 0x0002 | 0x0020, cmap["A"], 0, 0)
        comp += struct.pack(">HHhh", 0x0001 | 0x0002, cmap["\u00a8"], 0, 150)
        glyphs.append(comp)
    n = len(glyphs)
    glyf, loca = b"", [0]
    for g in glyphs:
        glyf += g + b"\0" * (-len(g) % 4)
        loca.append(len(glyf))
    adv = [400 + 7 * i for i in range(n)]
    head = struct.pack(">IIIIHHqqhhhhHHhhh", 0x00010000, 0x00010000, 0, 0x5F0F3CF5, 0, upem, 0, 0, 0, -200, 900, 900, 0, 3, 2, 1, 0)
    hhea = struct.pack(">Ihhh", 0x00010000, 800, -200, 0) + struct.pack(">Hhhhhhh", max(adv), 0, 0, 900, 1, 0, 0) + b"\0" * 8 + struct.pack(">hH", 0, n)
    maxp = struct.pack(">IH", 0x00010000, n) + struct.pack(">13H", 64, 4, 64, 4, 2, 0, 0, 0, 0, 0, 0, 2, 1)
    os2 = struct.pack(">HhHHH", version, 500, 400, 5, fs_type) + b"\0" * (96 - 10)
    if version >= 2:
        os2 = os2[:88] + struct.pack(">h", 700) + os2[90:]
    hmtx = b"".join(struct.pack(">Hh", a, 0) for a in adv)
    bmp = sorted((ord(c), g) for c, g in cmap.items() if ord(c) <= 0xFFFF)
    segs = [(cp, cp, (g - cp) & 0xFFFF) for cp, g in bmp] + [(0xFFFF, 0xFFFF, 1)]
    sc = len(segs)
    f4 = struct.pack(">HHH", 4, 0, 0) + struct.pack(">HHHH", 2 * sc, 0, 0, 0)
    f4 += b"".join(struct.pack(">H", e) for _, e, _ in segs) + b"\0\0" + b"".join(struct.pack(">H", s) for s, _, _ in segs)
    f4 += b"".join(struct.pack(">H", d) for _, _, d in segs) + b"\0\0" * sc
    f4 = f4[:2] + struct.pack(">H", len(f4)) + f4[4:]
    subs = [(3, 1, f4)]
    if fmt12:
        groups = sorted((ord(c), g) for c, g in cmap.items())
        subs.append((3, 10, struct.pack(">HHIII", 12, 0, 16 + 12 * len(groups), 0, len(groups)) + b"".join(struct.pack(">III", cp, cp, g) for cp, g in groups)))
    cm = struct.pack(">HH", 0, len(subs))
    off = 4 + 8 * len(subs)
    body = b""
    for p, e, t in subs:
        cm += struct.pack(">HHI", p, e, off + len(body)); body += t
    cm += body
    ps = name.encode("utf-16-be")
    nm = struct.pack(">HHH", 0, 1, 18) + struct.pack(">6H", 3, 1, 0x409, 6, len(ps), 0) + ps
    post = struct.pack(">IiHhI", 0x00030000, 0, 0, 0, 0) + b"\0" * 16
    tables = {"head": head, "hhea": hhea, "maxp": maxp, "OS/2": os2, "hmtx": hmtx, "cmap": cm, "loca": struct.pack(">%dI" % len(loca), *loca),
              "glyf": glyf, "name": nm, "post": post, "prep": b"\xb0\x01", "cvt ": b"\0\x10"}
    return tables, cmap, adv


def sfnt(tables, magic=b"\x00\x01\x00\x00") -> bytes:
    return _layout([tables], magic)[0]


def _layout(fonts, magic=b"\x00\x01\x00\x00", collection=False):
    """One font (or a collection of them): directories first, then every table on four bytes, offsets from the file's start."""
    dir_len = [12 + 16 * len(t) for t in fonts]
    head = 12 + 4 * len(fonts) if collection else 0
    data_at = head + sum(dir_len)
    dirs, body = [], b""
    for t in fonts:
        d = magic + struct.pack(">HHHH", len(t), 0, 0, 0)
        for tag in sorted(t):
            d += struct.pack(">4sIII", tag.encode("latin-1"), 0, data_at + len(body), len(t[tag]))
            body += t[tag] + b"\0" * (-len(t[tag]) % 4)
        dirs.append(d)
    if not collection:
        return [dirs[0] + body]
    offs, at = [], head
    for d in dirs:
        offs.append(at); at += len(d)
    return [b"ttcf" + struct.pack(">HHI", 1, 0, len(fonts)) + b"".join(struct.pack(">I", o) for o in offs) + b"".join(dirs) + body]


def ttc(fonts) -> bytes:
    return _layout(fonts, collection=True)[0]


EVERY = "".join(chr(i) for i in range(32, 127)) + "ÄÖÜäöüß€„“–·§…"      # (a font with every letter a letter here uses)


def face(**k):
    t, cmap, adv = font_tables(**k)
    return PF.TrueType(sfnt(t)), cmap, adv


# -- reading a PDF back whatever its fonts (Helvetica's WinAnsi, an embedded font's glyphs by its ToUnicode) ------------------
def _stream_of(objs, n):
    m = re.match(rb"<< /Length (\d+)(.*?) >>\nstream\n(.*)\nendstream$", objs[n], re.S)
    assert m and int(m.group(1)) == len(m.group(3)), "stream length of %d" % n
    return zlib.decompress(m.group(3)) if b"/FlateDecode" in m.group(2) else m.group(3), m.group(2)


def any_pages(pdf: bytes):
    """Per page its text runs [(x, y, text, size, bold)] -- the letters of an embedded font read by its map to Unicode."""
    objs = objects(pdf)
    root = int(re.search(rb"/Root (\d+) 0 R", pdf).group(1))
    tree = int(re.search(rb"/Pages (\d+) 0 R", objs[root]).group(1))
    kids = [int(k) for k in re.findall(rb"(\d+) 0 R", re.search(rb"/Kids \[(.*?)\]", objs[tree]).group(1))]
    out = []
    for k in kids:
        fonts = {}
        for fname, fobj in re.findall(rb"/(F[12]) (\d+) 0 R", re.search(rb"/Font << (.*?) >>", objs[k]).group(1)):
            fo = objs[int(fobj)]
            if b"/Type0" in fo:
                tu = int(re.search(rb"/ToUnicode (\d+) 0 R", fo).group(1))
                cm = _stream_of(objs, tu)[0]
                fonts[fname] = {int(g, 16): bytes.fromhex(u.decode()).decode("utf-16-be") for g, u in re.findall(rb"<([0-9A-F]{4})> <([0-9A-F]+)>", cm)}
            else:
                assert b"/BaseFont /Helvetica" in fo, fo
                fonts[fname] = None
        raw = _stream_of(objs, int(re.search(rb"/Contents (\d+) 0 R", objs[k]).group(1)))[0]
        runs = []
        for t in re.finditer(rb"BT /(F[12]) ([\d.]+) Tf (-?[\d.]+) (-?[\d.]+) Td (?:\(((?:\\.|[^\\)])*)\)|<([0-9A-F]*)>) Tj ET", raw):
            f = fonts[t.group(1)]
            if t.group(6) is not None:
                h = t.group(6).decode()
                s = "".join(f[int(h[i:i + 4], 16)] for i in range(0, len(h), 4))
            else:
                s = re.sub(rb"\\(.)", rb"\1", t.group(5)).decode("cp1252")
            runs.append((float(t.group(3)), float(t.group(4)), s, float(t.group(2)), t.group(1) == b"F2"))
        assert len(runs) == raw.count(b" Tj"), "a text run not read"
        out.append((runs, raw))
    return out


def any_text(pdf: bytes) -> str:
    return "\n".join(r[2] for runs, _ in any_pages(pdf) for r in runs)


def embedded_fonts(pdf: bytes):
    """Each embedded font: (its name, the font file as a TrueType face, its widths [gid -> w], its descriptor)."""
    objs = objects(pdf)
    out = []
    for n, o in objs.items():
        if b"/Subtype /CIDFontType2" in o:
            desc = objs[int(re.search(rb"/FontDescriptor (\d+) 0 R", o).group(1))]
            raw, head = _stream_of(objs, int(re.search(rb"/FontFile2 (\d+) 0 R", desc).group(1)))
            assert int(re.search(rb"/Length1 (\d+)", head).group(1)) == len(raw)
            w = {int(g): int(v) for g, v in re.findall(rb"(\d+) \[(\d+)\]", re.search(rb"/W \[(.*)\] /CIDToGIDMap /Identity", o).group(1))}
            out.append((re.search(rb"/BaseFont /([A-Z]{6}\+[\w-]+)", o).group(1).decode(), PF.TrueType(raw, glyphs_only=True), w, desc))
    return out


# -- pictures made here: PNG of every colour type (the lines filtered each way), a JPEG's head ---------------------------------
def _paeth(a, b, c):
    p = a + b - c
    pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
    return a if pa <= pb and pa <= pc else b if pb <= pc else c


def png(w, h, ctype, pixels, bits=8, filters=(0, 1, 2, 3, 4), plte=b"", trns=None, interlace=0):
    """A PNG: pixels as bytes per line (already in the colour type's layout); each line filtered in turn by the filters given."""
    bpp = max(1, {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}.get(ctype, 1) * bits // 8)                  # (a type PNG lacks: as one byte)
    out, prev = b"", bytes(len(pixels[0]))
    for y, line in enumerate(pixels):
        f = filters[y % len(filters)]
        enc = bytearray()
        for i, x in enumerate(line):
            a = line[i - bpp] if i >= bpp else 0
            b, c = prev[i], (prev[i - bpp] if i >= bpp else 0)
            enc.append((x - ((0, a, b, (a + b) // 2, _paeth(a, b, c))[f] if f <= 4 else 0)) & 255)   # (a filter PNG lacks: as is)
        out += bytes([f]) + bytes(enc)
        prev = line

    def chunk(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d))
    body = chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, bits, ctype, 0, 0, interlace))
    if plte:
        body += chunk(b"PLTE", plte)
    if trns is not None:
        body += chunk(b"tRNS", trns)
    z = zlib.compress(out)
    return b"\x89PNG\r\n\x1a\n" + body + chunk(b"IDAT", z[:len(z) // 2]) + chunk(b"IDAT", z[len(z) // 2:]) + chunk(b"IEND", b"")


def jpeg(w, h, n=3, adobe=False, sof=0xC0) -> bytes:
    """The head of a JPEG (what Kontor reads of it: its frame); the rest passes into the PDF as it is."""
    app = b"\xff\xe0" + struct.pack(">H", 16) + b"JFIF\0\x01\x01\0\0\x01\0\x01\0\0"
    if adobe:
        app += b"\xff\xee" + struct.pack(">H", 14) + b"Adobe\0\x64\0\0\0\0\x02"
    frame = bytes([0xFF, sof]) + struct.pack(">HBHHB", 8 + 3 * n, 8, h, w, n) + b"".join(bytes([i + 1, 0x11, 0]) for i in range(n))
    return b"\xff\xd8" + app + frame + b"\xff\xda\0\x08\x01\x01\0\0\x3f\0" + b"\x12\x34" * 20 + b"\xff\xd9"


def unpredict(flat: bytes, colors: int, columns: int) -> bytes:
    """A stream with PNG predictors (Predictor 15, 8 bits) as a PDF reader undoes them: the pixels' bytes, line after line."""
    stride, out, prev = colors * columns, bytearray(), bytearray(colors * columns)
    for y in range(len(flat) // (stride + 1)):
        f, cur = flat[y * (stride + 1)], bytearray(flat[y * (stride + 1) + 1:(y + 1) * (stride + 1)])
        for i in range(stride):
            a = cur[i - colors] if i >= colors else 0
            b, c = prev[i], (prev[i - colors] if i >= colors else 0)
            cur[i] = (cur[i] + (0, a, b, (a + b) // 2, _paeth(a, b, c))[f]) & 255
        out += cur
        prev = cur
    return bytes(out)


def rgba(w, h, seed=1):
    rnd = random.Random(seed)
    return [bytes(rnd.randrange(256) for _ in range(4 * w)) for _ in range(h)]


class Fonts(unittest.TestCase):
    """A TrueType font of the Mac embedded: only where it allows it (fsType), only the letters used (and what they are made of),
    every letter readable again; the families in their order, a damaged file never more than passed over."""

    def test_an_embedded_font_holds_the_letters_used_and_reads_back(self):
        reg, cmap, adv = face(name="Muster-Regular")
        bold = face(name="Muster-Bold")[0]
        w = P.Writer("Brief", "Muster", fonts=P.embedded((reg, bold)), created="20261221000000")
        p = w.page()
        said = "Grüße „Muster“ – 1.234,56 € Ä"
        p.text(70, 700, said, 11)
        p.text(500, 680, "Halo", 10, bold=True, align="right")
        p.text(70, 660, "Ω and ﬁ: none", 10)                                  # letters the font lacks: "?"
        pdf = w.bytes()
        self.assertEqual(pdf, w.bytes())                                        # the same input, the same bytes
        [(runs, raw)] = any_pages(pdf)
        lacks = "Ω and ﬁ: none"
        self.assertEqual([r[2] for r in runs], [said, "Halo", "".join(ch if reg.glyph(ch) else "?" for ch in lacks)])
        self.assertIn("?", runs[2][2])
        # where a run stands: its width from the font's own metrics (hmtx), right-aligned to the point asked
        width = sum(adv[cmap[c]] for c in "Halo") * 10 / 1000
        self.assertAlmostEqual(runs[1][0] + width, 500, places=1)
        self.assertAlmostEqual(P.width("Halo", 10, True, w.fonts[1]), width)
        fonts = embedded_fonts(pdf)
        self.assertEqual(sorted(f[0].split("+")[1] for f in fonts), ["Muster-Bold", "Muster-Regular"])
        for name, sub, widths, desc in fonts:
            used = {g for g in widths}
            self.assertIn(0, used)
            self.assertIn(b"/FontName /" + name.encode(), desc)
            for g in range(sub.glyphs):                                         # only the glyphs used (and what they are made of)
                full = sub.loca[g + 1] - sub.loca[g] > 0
                need = g in used or g in (cmap["\u00a8"], cmap["A"]) and cmap["Ä"] in used     # (Ä: A and ¨)
                self.assertEqual(full, need and g != cmap[" "], (name, g))
            for g, v in widths.items():
                self.assertEqual(v, round(adv[g] * 1000 / 1000))
            self.assertTrue(re.match(r"[A-Z]{6}\+", name))
        self.assertEqual(fonts[0][1].glyphs, reg.glyphs)                         # (numbers kept: glyph n is glyph n)

    def test_letters_beyond_the_basic_map(self):
        """A font with the full map (format 12) and a letter beyond the BMP: in the PDF and read back as written."""
        reg = face(name="Weit-Regular", chars=" ?AHalo😀", fmt12=True)[0]
        self.assertTrue(reg.glyph("😀"))
        w = P.Writer(fonts=P.embedded((reg, reg)))
        w.page().text(70, 700, "Halo 😀 A", 12)
        self.assertEqual(any_text(w.bytes()), "Halo 😀 A")

    def test_what_the_font_allows(self):
        """OS/2 fsType: installable (0), print (4), edit (8) -- embedded; restricted (2), bitmaps only (0x200) -- not; restricted
        but print or edit also set (older fonts): the least restrictive counts; no subsetting (0x100): the whole font."""
        for fs, ok, sub in ((0, True, True), (4, True, True), (8, True, True), (2, False, True), (0x200, False, True), (6, True, True),
                            (0x10A, True, False), (0x102, False, False), (0x100, True, False)):
            f = face(fs_type=fs)[0]
            self.assertEqual((f.embeddable, f.subsettable), (ok, sub), hex(fs))
        whole = face(fs_type=0x100)[0]
        w = P.Writer(fonts=P.embedded((whole, whole)))
        w.page().text(70, 700, "A", 10)
        sub = embedded_fonts(w.bytes())[0][1]
        self.assertTrue(all(sub.loca[g + 1] > sub.loca[g] for g in range(sub.glyphs) if g != whole.glyph(" ")))

    def test_the_macs_families_in_their_order(self):
        """Futura (Medium and Bold) where it may be embedded, else Helvetica, else none (the PDF then in Helvetica, unembedded);
        a file damaged, with PostScript outlines or forbidding embedding: passed over, never an error."""
        def lay(d, fam, names, **k):
            with open(os.path.join(d, fam), "wb") as f:
                f.write(ttc([font_tables(name=n, **k)[0] for n in names]))
        d = tempfile.mkdtemp(); self.addCleanup(shutil.rmtree, d, True)
        sup = os.path.join(d, "Supplemental"); os.makedirs(sup)
        self.assertIsNone(PF.system_pair([d, sup]))
        lay(d, "Helvetica.ttc", ["Helvetica", "Helvetica-Bold", "Helvetica-Light"])
        self.assertEqual([f.name for f in PF.system_pair([d, sup])], ["Helvetica", "Helvetica-Bold"])
        lay(sup, "Futura.ttc", ["Futura-Medium", "Futura-MediumItalic", "Futura-Bold"])
        self.assertEqual([f.name for f in PF.system_pair([d, sup])], ["Futura-Medium", "Futura-Bold"])
        lay(sup, "Futura.ttc", ["Futura-Medium", "Futura-Bold"], fs_type=2)                    # restricted: the next family
        self.assertEqual([f.name for f in PF.system_pair([d, sup])], ["Helvetica", "Helvetica-Bold"])
        lay(sup, "Futura.ttc", ["Futura-Medium"])                                                # (no bold face: the next)
        self.assertEqual(PF.system_pair([d, sup])[0].name, "Helvetica")
        with open(os.path.join(d, "Helvetica.ttc"), "wb") as f:                                 # damaged
            f.write(b"ttcf\0\1\0\0\0\0\0\2\0\0\0\x14\0\0\xff\xff" + b"\0" * 40)
        self.assertIsNone(PF.system_pair([d, sup]))
        with open(os.path.join(d, "Helvetica.ttc"), "wb") as f:                                 # PostScript outlines (OTTO)
            f.write(_layout([font_tables(name="Helvetica")[0], font_tables(name="Helvetica-Bold")[0]], b"OTTO", collection=True)[0])
        self.assertIsNone(PF.system_pair([d, sup]))
        with self.assertRaises(PF.FontError):
            PF.TrueType(sfnt(font_tables()[0], b"OTTO"))
        # a letter in the font the Mac gives: the font found, the PDF with it
        lay(sup, "Futura.ttc", ["Futura-Medium", "Futura-Bold"])
        c = LT.company(COMPANY)
        pdf = LT.sample(c, date(2026, 12, 21), P.embedded(PF.system_pair([d, sup])))
        self.assertEqual(sorted(f[0].split("+")[1] for f in embedded_fonts(pdf)), ["Futura-Bold", "Futura-Medium"])

    def test_a_map_that_names_no_letter_is_not_endless(self):
        """A damaged map: thousands of ranges over one another, or groups of glyphs the font lacks, that name no letter -- read
        no further than a font has letters (a FontError at once), never for minutes."""
        tables, _cmap, _adv = font_tables(chars="Ab")
        many = 30000                                                           # (format 4: all over the whole plane)
        f4 = struct.pack(">HHH", 4, 0, 0) + struct.pack(">HHHH", 2 * many, 0, 0, 0) + struct.pack(">H", 0xFFFE) * many + b"\0\0"
        f4 += b"\0\0" * many + struct.pack(">H", 0x8000) * many + b"\0\0" * many         # (delta: past every glyph)
        f4 = f4[:2] + struct.pack(">H", len(f4) & 0xFFFF) + f4[4:]
        groups = 20000                                                         # (format 12: glyphs it lacks)
        f12 = struct.pack(">HHIII", 12, 0, 16 + 12 * groups, 0, groups) + struct.pack(">III", 0, 0x10FFFF, 60000) * groups
        too_many = struct.pack(">HHIII", 12, 0, 28, 0, 0xFFFFFFF0) + struct.pack(">III", 65, 66, 1)   # (more groups than it holds)
        for key, sub in (((3, 1), f4), ((3, 10), f12), ((3, 10), too_many)):
            t = dict(tables, cmap=struct.pack(">HHHHI", 0, 1, key[0], key[1], 12) + sub)
            at = time.monotonic()
            with self.assertRaises(PF.FontError):
                PF.TrueType(sfnt(t))
            self.assertLess(time.monotonic() - at, 5, key)

    def test_a_damaged_font_is_passed_over(self):
        """Bytes cut short or changed anywhere: a FontError (or a face that reads) -- never another error; what reads embeds."""
        good = sfnt(font_tables()[0])
        rnd = random.Random(7)
        for i in range(300):
            bad = bytearray(good)
            if i % 3 == 0:
                bad = bad[:rnd.randrange(len(bad))]
            else:
                for _ in range(rnd.randint(1, 8)):
                    bad[rnd.randrange(len(bad))] = rnd.randrange(256)
            try:
                f = PF.TrueType(bytes(bad))
            except PF.FontError:
                continue
            w = P.Writer(fonts=P.embedded((f, f)))
            w.page().text(70, 700, "Halo Äß", 10)
            try:
                w.bytes()
            except PF.FontError:
                pass

    def test_a_real_font_of_this_machine(self):
        """A TrueType font found on this machine (macOS: the Mac's own): embedded and read back by Poppler where it is installed."""
        import glob
        found = [p for d in PF.FONT_DIRS + ("/usr/share/fonts",) for p in glob.glob(os.path.join(d, "**", "*.tt[fc]"), recursive=True)][:40]
        faces = []
        for p in found:
            try:
                with open(p, "rb") as f:
                    faces += [x for x in PF.faces(f.read()) if x.embeddable and x.glyph("ä") and x.glyph("€")]
            except (OSError, PF.FontError):
                pass
            if faces:
                break
        if not faces:
            self.skipTest("no TrueType font here")
        c = LT.company(COMPANY)
        pdf = LT.sample(c, date(2026, 12, 21), P.embedded((faces[0], faces[0])))
        s = any_text(pdf)
        for want in ("Muster Verwaltung GbR", "Gesamtbetrag", LT.euro(LT.sample_figures()["gross"] / 100.0), "Grüßen"):
            self.assertIn(want, s)
        if shutil.which("pdftotext"):
            d = tempfile.mkdtemp(); self.addCleanup(shutil.rmtree, d, True)
            with open(os.path.join(d, "a.pdf"), "wb") as f:
                f.write(pdf)
            out = subprocess.run(["pdftotext", "-layout", os.path.join(d, "a.pdf"), "-"], capture_output=True, text=True, timeout=60).stdout
            self.assertIn("Muster Verwaltung GbR", out)
            self.assertIn("Mit freundlichen Grüßen", out)
            self.assertIn(LT.euro(LT.sample_figures()["gross"] / 100.0), out)


class Pictures(unittest.TestCase):
    """A logo: PNG of every colour type and filter (its transparency as a soft mask, undone here line by line to the byte), or
    a JPEG as it is; what cannot be shown is said (kind, size, interlaced, damaged), never drawn wrong."""

    def test_png_with_transparency_to_the_byte(self):
        for bits, ctype in ((8, 6), (8, 4), (16, 6), (16, 2), (16, 0)):
            chans = {0: 1, 2: 3, 4: 2, 6: 4}[ctype]
            w, h = 7, 11
            rnd = random.Random(bits * 10 + ctype)
            lines = [bytes(rnd.randrange(256) for _ in range(w * chans * bits // 8)) for _ in range(h)]
            img = P.Image.read(png(w, h, ctype, lines, bits=bits))
            self.assertEqual((img.w, img.h, img.bpc, img.filt), (w, h, 8, b"/FlateDecode"))
            n_col = chans - (1 if ctype in (4, 6) else 0)
            self.assertEqual(img.parms, b" /DecodeParms << /Predictor 15 /Colors %d /BitsPerComponent 8 /Columns %d >>" % (n_col, w))
            colour = unpredict(zlib.decompress(img.data), n_col, w)                 # (as a reader undoes the filters)
            alpha = unpredict(zlib.decompress(img.smask), 1, w) if img.smask else b""
            step = bits // 8
            hi = [ln[0::step] for ln in lines]                                      # (16 bits: the high byte)
            want_c = b"".join(bytes(b for i, b in enumerate(ln) if i % chans < n_col) for ln in hi)
            self.assertEqual(colour, want_c, (bits, ctype))
            if ctype in (4, 6):
                self.assertEqual(alpha, b"".join(ln[chans - 1::chans] for ln in hi))
            self.assertEqual(img.space, b"/DeviceGray" if n_col == 1 else b"/DeviceRGB")
            if ctype in (4, 6):
                self.assertEqual(img.smask_parms, b" /DecodeParms << /Predictor 15 /Colors 1 /BitsPerComponent 8 /Columns %d >>" % w)
        # quite opaque: a mask that hides nothing (whether it would, only the filters undone tell -- left to the reader)
        opaque = [bytes([9, 9, 9, 255] * 3)] * 2
        self.assertEqual(unpredict(zlib.decompress(P.Image.read(png(3, 2, 6, opaque)).smask), 1, 3), b"\xff" * 6)
        self.assertIsNone(P.Image.read(png(3, 2, 2, [bytes(18)] * 2, bits=16)).smask)        # (16 bits, no transparency: none)
        # a line of an unknown filter: damaged, said
        with self.assertRaises(ValueError) as cm:
            P.Image.read(png(2, 2, 6, rgba(2, 2), filters=(7,)))
        self.assertEqual(str(cm.exception), "damaged")

    def test_png_as_it_is_and_its_palette_over_white(self):
        """No transparency of its own: the lines as they are (the reader undoes the filters); a palette's transparent colours
        mixed with white; one colour standing for "transparent" masked by its value."""
        lines = [bytes([0, 1, 2, 1]), bytes([2, 2, 0, 1])]
        raw_png = png(4, 2, 3, lines, plte=bytes([255, 0, 0, 0, 0, 255, 10, 20, 30]), trns=bytes([255, 0, 128]))
        img = P.Image.read(raw_png)
        half = bytes((c * 128 + 255 * 127) // 255 for c in (10, 20, 30))         # opaque red; blue quite transparent: white; half
        self.assertEqual(img.space, b"[/Indexed /DeviceRGB 2 <ff0000ffffff%s>]" % half.hex().encode())
        self.assertEqual(half, bytes([132, 137, 142]))
        self.assertIn(b"/Predictor 15 /Colors 1 /BitsPerComponent 8 /Columns 4", img.parms)
        self.assertEqual(zlib.decompress(img.data)[0], 0)                       # (the filtered lines, as the PNG holds them)
        grey = P.Image.read(png(3, 1, 0, [bytes([0x80])], bits=1, filters=(0,)))
        self.assertEqual((grey.space, grey.bpc), (b"/DeviceGray", 1))
        key = P.Image.read(png(2, 1, 2, [bytes([1, 2, 3, 4, 5, 6])], trns=struct.pack(">3H", 1, 2, 3)))
        self.assertEqual(key.extra, b" /Mask [1 1 2 2 3 3]")

    def test_jpeg_as_it_is(self):
        for n, space in ((1, b"/DeviceGray"), (3, b"/DeviceRGB"), (4, b"/DeviceCMYK")):
            img = P.Image.read(jpeg(640, 200, n))
            self.assertEqual((img.w, img.h, img.space, img.filt, img.extra), (640, 200, space, b"/DCTDecode", b""))
            self.assertEqual(img.data, jpeg(640, 200, n))
        self.assertEqual(P.Image.read(jpeg(10, 10, 4, adobe=True)).extra, b" /Decode [1 0 1 0 1 0 1 0]")
        self.assertEqual(P.Image.read(jpeg(10, 10, 3, sof=0xC2)).w, 10)                # (progressive)

    def test_what_a_jpeg_tells_of_itself_stays_out(self):
        """EXIF (where and when it was taken: GPS), XMP, comments, a second picture after its end -- never in a letter; JFIF,
        Adobe's mark and the colour profile kept, the picture itself byte for byte (restarts and stuffed bytes in its scan)."""
        seg = lambda m, b: bytes([0xFF, m]) + struct.pack(">H", 2 + len(b)) + b
        j = jpeg(10, 10, 4, adobe=True)
        scan = j.index(b"\xff\xda")
        body = b"\x12\xff\x00\x34\xff\xd0\x56\xff\xff\xd1\x78"                     # (0xFF 0x00, restarts, a fill byte)
        clean = j[:scan] + seg(0xE2, b"ICC_PROFILE\0\x01\x01ab") + j[scan:scan + 10] + body + b"\xff\xd9"
        dirty = (j[:2] + seg(0xE1, b"Exif\0\0GPS 48.1N 11.5E\0") + clean[2:scan] + seg(0xFE, b"Kommentar") + seg(0xE1, b"http://ns.adobe.com/xap/1.0/\0x")
                 + seg(0xED, b"Photoshop 3.0\0IPTC") + seg(0xE2, b"MPF\0\0\0") + clean[scan:] + b"\xff\xd8zweites Bild\xff\xd9")
        img = P.Image.read(dirty)
        self.assertEqual(img.data, clean)
        self.assertEqual((img.space, img.extra), (b"/DeviceCMYK", b" /Decode [1 0 1 0 1 0 1 0]"))
        for gone in (b"GPS", b"Kommentar", b"xap", b"IPTC", b"MPF", b"zweites"):
            self.assertNotIn(gone, img.data)
        w = P.Writer(); w.page().image(img, 10, 10, 10, 10)
        self.assertNotIn(b"GPS", w.bytes())
        self.assertEqual(P.Image.read(clean[:-2]).data, clean[:-2])                     # (no end: as far as it goes)

    def test_a_large_logo_with_transparency(self):
        """What s_logo_falsch says holds for a PNG with transparency too: 6000 pixels a side read (line by line, in a few
        seconds), every pixel in its place; one more, said and unread."""
        w, h = 6000, 6000
        line = bytes(range(256)) * (w * 4 // 256) + bytes(w * 4 % 256)
        small = png(w, 2, 6, [line] * 2, filters=(0, 2))                       # (the same line again: "Up" gives zeros)
        flat = b"\0" + line + (b"\2" + bytes(w * 4)) * (h - 1)
        head = small[:small.index(b"IDAT") - 4].replace(struct.pack(">II", w, 2), struct.pack(">II", w, h), 1)
        head = head[:29] + struct.pack(">I", zlib.crc32(head[12:29])) + head[33:]      # (IHDR: its checksum anew)
        z = zlib.compress(flat, 1)
        big = head + struct.pack(">I", len(z)) + b"IDAT" + z + struct.pack(">I", zlib.crc32(b"IDAT" + z)) + small[-12:]
        t = time.monotonic()
        img = P.Image.read(big)
        self.assertLess(time.monotonic() - t, 60)
        self.assertEqual((img.w, img.h), (w, h))
        col = bytes(b for i, b in enumerate(line) if i % 4 < 3)                    # (each line still filtered as it was)
        self.assertTrue(zlib.decompress(img.data) == b"\0" + col + (b"\2" + bytes(w * 3)) * (h - 1))
        self.assertTrue(zlib.decompress(img.smask) == b"\0" + line[3::4] + (b"\2" + bytes(w)) * (h - 1))
        self.assertEqual(unpredict(zlib.decompress(img.data)[:3 * (3 * w + 1)], 3, w)[-3 * w:], col)     # (as a reader shows it)
        with self.assertRaises(ValueError) as cm:
            P.Image.read(png(6001, 2, 6, [bytes(6001 * 4)] * 2))
        self.assertEqual(str(cm.exception), "size")

    def test_what_cannot_be_shown_is_said(self):
        cases = [(b"GIF89a....", "kind"), (b"%PDF-1.4", "kind"), (b"", "kind"), (None, "size"),
                 (png(3, 2, 6, rgba(3, 2), interlace=1), "interlaced"), (png(1, 1, 6, [b"\0\0\0\0"], bits=4), "kind"),
                 (png(1, 1, 5, [b"\0"]), "kind"), (jpeg(10, 10, 3, sof=0xC3), "kind"), (jpeg(0, 10), "size"), (jpeg(7000, 10), "size"),
                 (b"\x89PNG\r\n\x1a\n" + b"\0\0\0\x0dIHDR" + b"\0" * 5, "damaged"), (png(3, 2, 6, rgba(3, 2))[:60], "damaged"),
                 (b"\xff\xd8\xff" + b"\0" * 10, "damaged"), (png(7000, 1, 2, [b"\0" * 21000]), "size"),
                 (b"\x89PNG\r\n\x1a\n" + b"x" * (P.MAX_IMAGE_BYTES), "size")]
        for data, why in cases:
            with self.assertRaises(ValueError) as cm:
                P.Image.read(data)
            self.assertEqual(str(cm.exception), why, (data or b"")[:20])
        broken = bytearray(png(5, 5, 6, rgba(5, 5)))
        broken[-30] ^= 0xFF                                                    # (inside the compressed lines)
        try:
            P.Image.read(bytes(broken))
        except ValueError as e:
            self.assertIn(str(e), ("damaged",))

    def test_a_picture_on_the_page(self):
        img = P.Image.read(png(4, 3, 6, rgba(4, 3)))
        w = P.Writer()
        p = w.page()
        p.image(img, 100, 700, 80, 60); p.image(img, 300, 700, 40, 30)            # (twice: in the file once)
        w.page().image(img, 50, 50, 10, 10)
        pdf = w.bytes()
        objs = objects(pdf)
        ims = [n for n, o in objs.items() if b"/Subtype /Image" in o and b"/SMask" in o]
        self.assertEqual(len(ims), 1)
        self.assertEqual(sum(1 for o in objs.values() if b"/Subtype /Image" in o), 2)            # the picture and its mask
        self.assertEqual(len(re.findall(rb"/XObject << /Im0 %d 0 R >>" % ims[0], pdf)), 2)
        [(runs, raw), (runs2, raw2)] = any_pages(pdf)
        self.assertEqual(raw.count(b"/Im0 Do"), 2)
        self.assertIn(b"q 80 0 0 60 100 700 cm /Im0 Do Q", raw)
        self.assertEqual(p.pictures, [(100, 700, 80, 60), (300, 700, 40, 30)])


class Template(unittest.TestCase):
    """The letter's template (DIN 5008 B): the logo between its rules, the return line and the address in the window, place and
    date on the right, subject, references, text, the table with its rules, greeting; the footer in three columns over the rule
    in the company's colour, page x of y on every page -- nothing over anything, the amounts to the cent."""

    def at(self, mm):
        return P.PAGE_H - mm * P.MM

    def test_the_sample_in_the_letterhead(self):
        c = LT.company(dict(COMPANY, color="#7A1F3D", place="Beispielstadt", closing="Beste Grüße", signature="Erika Beispiel",
                            phone="0123 456", vat_id="DE123456789"))
        logo = P.Image.read(png(30, 10, 6, rgba(30, 10)))
        pdf = LT.sample(c, date(2026, 12, 21), logo=logo)
        [(runs, raw)] = any_pages(pdf)
        s = "\n".join(r[2] for r in runs)
        fig = LT.sample_figures()
        self.assertEqual(fig["net"], sum(fig["rows"]))
        self.assertEqual(fig["rows"], [150000, 16000, 24550])
        self.assertEqual((fig["net"], fig["vat"], fig["gross"]), (190550, 36205, 226755))      # 19 % of 1.905,50 = 362,045: half up
        for want in ("Muster Verwaltung GbR · Musterweg 1 · 12345 Musterstadt", "Muster Mieter GmbH", "Beispielstadt, 21. Dezember 2026",
                     "Muster – Rechnung Nr. MV-2026-00", "1.905,50 EUR", "362,05 EUR", "2.267,55 EUR", "160,00 EUR", "Beste Grüße",
                     "Erika Beispiel", "USt-IdNr.: DE123456789", "IBAN: DE02 1001 0010 0006 8201 01", "BIC: MUSTDEXX", "Seite 1 von 1",
                     "0123 456", "Leistung", "Einzelpreis"):
            self.assertIn(want, s)
        self.assertNotIn("MUSTER", [r[2] for r in runs])                         # (a logo: no short name in its place)
        by = {r[2]: r for r in runs}
        # the logo centred between the two rules (12 and 38 mm from the top), within 80 x 22 mm
        self.assertIn(b"q 0.48 0.12 0.24 RG 0.4 w", raw)                        # the rules in the company's colour
        self.assertEqual(raw.count(b"0.48 0.12 0.24 RG"), 3)                      # (two at the top, one over the footer)
        m = re.search(rb"q ([\d.]+) 0 0 ([\d.]+) ([\d.]+) ([\d.]+) cm /Im0 Do Q", raw)
        w, h, x, y = (float(v) for v in m.groups())
        self.assertLessEqual(w, 80 * P.MM + 0.01); self.assertLessEqual(h, 22 * P.MM + 0.01)
        self.assertAlmostEqual(x + w / 2, (LT.LEFT + P.PAGE_W - LT.RIGHT) / 2, places=1)
        self.assertGreater(y, self.at(38)); self.assertLess(y + h, self.at(12))
        # DIN 5008 B: the return line and the address in the window (45-90 mm from the top, from 25 mm), the date on 98.5 mm
        ret = by["Muster Verwaltung GbR · Musterweg 1 · 12345 Musterstadt"]
        self.assertAlmostEqual(ret[1], self.at(61), places=1); self.assertEqual(ret[3], 7)
        for line in LT.SAMPLE_TO:
            self.assertTrue(self.at(90) < by[line][1] < self.at(62.7), line)
            self.assertAlmostEqual(by[line][0], LT.LEFT, places=1)
            self.assertLessEqual(P.width(line, 10), LT.WINDOW)
        d = by["Beispielstadt, 21. Dezember 2026"]
        self.assertAlmostEqual(d[1], self.at(98.5), places=1)
        self.assertAlmostEqual(d[0] + P.width(d[2], 10), P.PAGE_W - LT.RIGHT, places=1)
        # the subject bold and below the date; the amounts right-aligned on the margin; the total bold
        self.assertTrue(by["Muster – Rechnung Nr. MV-2026-00"][4]); self.assertLess(by["Muster – Rechnung Nr. MV-2026-00"][1], d[1])
        for v in ("1.905,50 EUR", "2.267,55 EUR", "245,50 EUR"):
            self.assertAlmostEqual(by[v][0] + P.width(v, 10, by[v][4]), P.PAGE_W - LT.RIGHT, places=1, msg=v)
        self.assertTrue(by["2.267,55 EUR"][4] and by["Gesamtbetrag"][4])
        # the rule over the subtotal, the two beneath the total (across the table); fold and punch marks
        lines = [tuple(float(v) for v in m.groups()) for m in re.finditer(rb"G ([\d.]+) w ([\d.]+) ([\d.]+) m ([\d.]+) ([\d.]+) l S", raw)]
        full = [ln for ln in lines if abs(ln[1] - LT.LEFT) < 0.01 and abs(ln[3] - (P.PAGE_W - LT.RIGHT)) < 0.01]
        sub_y, tot_y = by["1.905,50 EUR"][1], by["2.267,55 EUR"][1]
        self.assertTrue(any(sub_y < ln[2] < sub_y + 13 for ln in full))
        under = [ln for ln in full if tot_y - 10 < ln[2] < tot_y]
        self.assertEqual(len(under), 2, under)
        self.assertAlmostEqual(abs(under[0][2] - under[1][2]), 1.8, places=1)
        marks = [ln for ln in lines if ln[1] < 5 * P.MM]
        self.assertEqual(sorted(round(P.PAGE_H - ln[2], 1) for ln in marks), sorted(round(mm * P.MM, 1) for mm in (105, 148.5, 210)))
        self.assertEqual(overlaps([runs]), [])
        # without a logo: the short name between the rules, in one line
        plain = any_pages(LT.sample(c, date(2026, 12, 21)))[0][0]
        short = [r for r in plain if r[2] == "MUSTER"]
        self.assertEqual(len(short), 1); self.assertTrue(self.at(38) < short[0][1] < self.at(12))
        # what is not set: the city in the date line, the usual greeting, the company signs; the default colour
        bare = LT.company(dict(COMPANY))
        s2 = any_text(LT.sample(bare, date(2026, 12, 21)))
        self.assertIn("Musterstadt, 21. Dezember 2026", s2); self.assertIn("Mit freundlichen Grüßen", s2)
        self.assertIn(b"0.12 0.31 0.47 RG", any_pages(LT.sample(bare, date(2026, 12, 21)))[0][1])     # (#1f4e79)
        # an empty letterhead: still a sample (what it holds so far), never an error
        self.assertIn("Firma", any_text(LT.sample(LT.company({}), date(2026, 12, 21))))

    def test_a_long_letter_flows_onto_pages(self):
        c = LT.company(COMPANY)
        let = LT.Letter(c, date(2026, 12, 21), "Lang")
        let.address(["Muster GmbH", "Weg 1", "12345 Ort"])
        let.date_line()
        let.title("Betreff")
        rows = [(["Posten %d" % i, LT.euro(i * 1.01)], "row") for i in range(1, 120)] + [(["Summe", LT.euro(sum(i * 1.01 for i in range(1, 120)))], "total")]
        let.table([("Was", 0.6, "left"), ("Betrag", 0.4, "right")], rows)
        let.closing()
        ps = any_pages(let.finish())
        self.assertGreater(len(ps), 2)
        for i, (runs, raw) in enumerate(ps, 1):
            self.assertIn("Seite %d von %d" % (i, len(ps)), [r[2] for r in runs])
            self.assertEqual(overlaps([runs]), [])
            self.assertEqual(b"/Im0" in raw, False)
            for x, y, t, size, bold in runs:
                self.assertGreaterEqual(x, LT.LEFT - 0.01)
                self.assertLessEqual(x + P.width(t, size, bold), P.PAGE_W - LT.RIGHT + 0.01, t)
        texts = [r[2] for runs, _ in ps for r in runs]
        self.assertEqual(sum(1 for t in texts if t.startswith("Posten ")), 119)
        self.assertEqual(texts.count("Mit freundlichen Grüßen"), 1)
        last = ps[-1][0]
        self.assertIn("Muster Verwaltung GbR", [r[2] for r in last])

    def test_the_rent_invoice_on_the_template_with_font_and_logo(self):
        """The Dauermietrechnung in an embedded font with the logo: what § 14 asks reads back, the amounts to the cent."""
        reg, bold = face(name="Muster-Regular", chars=EVERY), face(name="Muster-Bold", chars=EVERY)[0]
        fonts = P.embedded((reg[0], bold))
        logo = P.Image.read(jpeg(600, 200))
        pdf = LT.rent_invoice(LT.company(COMPANY), lease(), {"name": "Parkweg", "address": "Parkweg 10, 12345 Musterstadt"}, "2027-01",
                              "MV-2027-02", date(2026, 12, 21), {"number": "MV-2026-03", "date": "2026-02-01", "reason": "Index"}, fonts, logo)
        s = " ".join(any_text(pdf).split("\n"))
        r = leases.rent_in(lease(), "2027-01")
        for want in ("Dauerrechnung Nr. MV-2027-02", "Muster Handel GmbH", "Steuernummer: 123/456/78901", LT.euro(r["total_net"]),
                     LT.euro(r["vat"]), LT.euro(r["gross"]), "§ 9 UStG", "Sie ersetzt die Dauerrechnung Nr. MV-2026-03 vom 01.02.2026", "(Index)."):
            self.assertIn(want, s)
        self.assertEqual(r["gross"], round(r["total_net"] + r["vat"], 2))
        self.assertEqual(len(embedded_fonts(pdf)), 2)
        self.assertIn(b"/Filter /DCTDecode", pdf)
        self.assertEqual(overlaps([runs for runs, _ in any_pages(pdf)], fonts), [])

    def test_company_details_of_the_template(self):
        c = LT.company(dict(COMPANY, color="#ABCDEF", logo="  /Library/Muster/Logo.png ", place=" Beispiel stadt ", closing="Herzlich"))
        self.assertEqual((c["color"], c["logo"], c["place"], c["closing"]), ("#abcdef", "/Library/Muster/Logo.png", "Beispiel stadt", "Herzlich"))
        for bad in ("blau", "#12345", "#1234567", "#GGGGGG", 5, None, ["#000000"]):
            self.assertEqual(LT.company(dict(COMPANY, color=bad))["color"], "")
        for bad in ("/a\nb.png", "/a\x00b.png", "/" + "x" * 1100, 7, ["/a.png"]):
            self.assertEqual(LT.company(dict(COMPANY, logo=bad))["logo"], "")
        self.assertEqual(LT.missing(LT.company(dict(COMPANY, logo="", color=""))), [])


class RandomLetters(unittest.TestCase):
    def test_random_letters(self):
        """Random letterheads (colour, place, greeting, with or without a logo of any kind -- a PNG with transparency to the
        byte, a JPEG never with what it tells of itself), fonts (Helvetica or one embedded,
        whatever it allows) and tables: the PDF reads back whole; every amount to the cent (rows, sum, tax, total); each line
        within the margins, nothing over anything, page x of y on every page; the same input the same bytes."""
        for seed in F.fuzz_seeds("Briefvorlage"):
            with self.subTest(seed=seed), F.case(seed):
                self.random_letter(random.Random(seed))

    def random_letter(self, rnd):
        words = ["Muster", "Beispiel", "Österreicher", "Weg", "&", "(GbR)", "„Haus“", "–", "Straße", "123", "Ä" * rnd.randint(1, 60), "x" * 30, "€", "Ω"]
        say = lambda n: " ".join(rnd.choice(words) for _ in range(rnd.randint(1, n)))
        raw = {f: say(5) for f in LT.FIELDS if rnd.random() < 0.85}
        raw["color"] = rnd.choice(["#%06x" % rnd.randrange(1 << 24), "", "rot"])
        c = LT.company(dict(COMPANY, **raw))
        fonts = None
        if rnd.random() < 0.6:
            f = face(name="Zufall-%d" % rnd.randrange(99), fs_type=rnd.choice((0, 4, 8, 0x100)), fmt12=rnd.random() < 0.5,
                     upem=rnd.choice((1600, 2048, 4096)), chars=EVERY)[0]     # (letters 0.1 to 0.73 em wide)
            fonts = P.embedded((f, f))
        logo, secret = None, b"GEHEIM-%d" % rnd.randrange(10 ** 6)
        kind = rnd.randrange(5)
        if kind == 1:                       # transparency of its own (or 16 bits): split line by line, each byte in its place
            bits, ctype = rnd.choice(((8, 6), (8, 4), (16, 6), (16, 4), (16, 2), (16, 0)))
            chans = {0: 1, 2: 3, 4: 2, 6: 4}[ctype]
            w, h = rnd.randint(1, 40), rnd.randint(1, 30)
            lines = [bytes(rnd.randrange(256) for _ in range(w * chans * bits // 8)) for _ in range(h)]
            logo = P.Image.read(png(w, h, ctype, lines, bits=bits, filters=tuple(rnd.randrange(5) for _ in range(3))))
            hi = [ln[0::bits // 8] for ln in lines]
            n_col = chans - (1 if ctype in (4, 6) else 0)
            self.assertEqual(unpredict(zlib.decompress(logo.data), n_col, w), b"".join(bytes(b for i, b in enumerate(ln) if i % chans < n_col) for ln in hi))
            if ctype in (4, 6):
                self.assertEqual(unpredict(zlib.decompress(logo.smask), 1, w), b"".join(ln[chans - 1::chans] for ln in hi))
        elif kind == 2:                     # what a JPEG tells of itself (EXIF, XMP, IPTC, comments, a second picture): never in it
            w, h = rnd.randint(1, 900), rnd.randint(1, 900)
            j = jpeg(w, h, rnd.choice((1, 3, 4)), adobe=rnd.random() < 0.5)
            seg = lambda m, b: bytes([0xFF, m]) + struct.pack(">H", 2 + len(b)) + b
            extra = [seg(rnd.choice((0xE1, 0xE2, 0xED, 0xFE, 0xEF)), b"Exif\0\0" + secret) for _ in range(rnd.randint(0, 3))]
            at = j.index(b"\xff\xda") if rnd.random() < 0.5 else 2
            logo = P.Image.read(j[:at] + b"".join(extra) + j[at:] + (b"\xff\xd8" + secret if rnd.random() < 0.5 else b""))
            self.assertEqual(logo.data, j)
        elif kind == 3:
            logo = P.Image.read(png(2, 2, 3, [bytes([0, 1]), bytes([1, 0])], plte=bytes(6), trns=bytes([rnd.randrange(256)])))
        made = date(2027, rnd.randint(1, 12), rnd.randint(1, 28))
        let = LT.Letter(c, made, say(3), fonts=fonts, logo=logo)
        try:
            to = LT.window([say(4) for _ in range(rnd.randint(1, 5))], fonts[0] if fonts else None)
        except ValueError:
            to = ["Muster GmbH", "Weg 1"]
        let.address(to)
        let.date_line()
        let.title(say(6))
        let.refs([(say(1), say(8)) for _ in range(rnd.randint(0, 3))])
        let.para(say(40))
        cents = [rnd.randint(-10 ** 7, 10 ** 8) for _ in range(rnd.randint(1, 60))]
        net = sum(cents)
        rate = rnd.choice((19, 7, 0))
        vat = (abs(net) * rate + 50) // 100 * (1 if net >= 0 else -1)
        rows = [([say(6), LT.euro(x / 100.0)], "row") for x in cents]
        rows += [(["Zwischensumme", LT.euro(net / 100.0)], "subtotal"), (["USt", LT.euro(vat / 100.0)], "row"), (["Gesamt", LT.euro((net + vat) / 100.0)], "total")]
        let.table([("", 0.6, "left"), ("", 0.4, "right")], rows)
        let.closing()
        pdf = let.finish()
        ps = any_pages(pdf)
        texts = [r[2] for runs, _ in ps for r in runs]
        flat = "".join("".join(texts).split())
        for x in cents + [net, vat, net + vat]:
            self.assertIn(LT.euro(x / 100.0).replace(" ", ""), flat)
        for i, (runs, raw) in enumerate(ps, 1):
            self.assertIn("Seite %d von %d" % (i, len(ps)), [r[2] for r in runs])
            self.assertEqual(overlaps([runs], fonts), [])
            for x, y, t, size, bold in runs:
                self.assertGreaterEqual(x, 0, t); self.assertLessEqual(x + P.width(t, size, bold, (fonts or P.HELVETICA)[1 if bold else 0]), P.PAGE_W + 0.01, t)
                self.assertTrue(0 <= y <= P.PAGE_H, t)
        if logo is not None:
            self.assertEqual(sum(raw.count(b"/Im0 Do") for _, raw in ps), 1)
        self.assertNotIn(secret, pdf)
        if fonts:
            names = [f[0] for f in embedded_fonts(pdf)]
            self.assertEqual(len(set(names)), 2 if len(names) == 2 else 1)


if __name__ == "__main__":
    unittest.main()
