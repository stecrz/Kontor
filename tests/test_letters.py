"""The letters Kontor writes for a company: the PDF itself (pdf_write.py -- a document any reader opens: every object where the
table says, every stream as long as it says, the text as given in WinAnsi, lines within the margins, page n of m) and the
Dauermietrechnung of a lease (letters.py -- what § 14 (4) UStG asks of an invoice, the amounts of the lease to the cent, a number
given once and never again, the one it replaces named); the service (made only after the click: numbered, written into the
receipt folder without overwriting anything, kept in the register, linked to the property; a preview gives no number and keeps
nothing; never in the demo). All names, addresses, numbers and amounts are made up."""
import json
import os
import random
import re
import shutil
import sys
import tempfile
import time
import unittest
import zlib
from datetime import date
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
__import__("program")  # the program's parts on the path (src/<area>/), also when run alone
import fixtures as F            # noqa: E402
import leases                   # noqa: E402
import letters as LT            # noqa: E402
import pdf_write as P           # noqa: E402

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


def overlaps(ps) -> list:
    """Text runs of a page that lie over each other (each run's box: its width, from a quarter of its size below the line to
    four fifths above) -- none on an invoice."""
    out = []
    for n, runs in enumerate(ps, 1):
        box = [(x, x + P.width(t, size, bold), y - size * 0.25, y + size * 0.8, t) for x, y, t, size, bold in runs if t.strip()]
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
        self.assertTrue(e["file"].startswith(os.path.join(self.folder, "Rechnungen")))
        with open(e["file"], "rb") as f:
            self.assertIn("Dauerrechnung Nr. " + e["number"], text(f.read()))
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
        where = os.path.join(self.folder, "Rechnungen", re.sub(r"[^\w .,()-]+", "_", name).strip(" ._"), str(y))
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

    def test_never_in_the_demo(self):
        import service as MS
        self.assertIn("/api/properties/invoice", MS.DEMO_NEVER)
        self.assertTrue({"/api/properties/invoices", "/api/properties/invoice.pdf"} <= MS.DEMO_GET)
        self.assertFalse(MS.demo_allowed("POST", "/api/properties/invoice", {}))


if __name__ == "__main__":
    unittest.main()
