"""Electronic invoices linked by themselves (receipt_rules, Einstellungen -> Belege): which transaction is certain and what never is, the
folder with its files (read once, let alone, twice the same invoice), the way through the service (shown, switched on once, linked,
taken away, off), two changes of the receipts' index at once -- and random folders held against a plain reckoning of their own."""
import os
import random
import shutil
import sys
import tempfile
import threading
import unittest
from datetime import date, timedelta
from http.server import ThreadingHTTPServer
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))
__import__("program")  # the program's parts on the path (src/<area>/), also when run alone
import einvoice_read as E                                    # noqa: E402
import einvoices as X                                        # noqa: E402
import fixtures as F                                         # noqa: E402
import journal                                               # noqa: E402
import receipt_rules as R                                    # noqa: E402
import receipt_text                                          # noqa: E402
import receipts                                              # noqa: E402
import service                                               # noqa: E402
import test_e2e as T                                         # noqa: E402

OTHER = X.IBANS[1]


def bill(gross=119000, number="RE-48213-07", **more):
    return X.of(gross, number=number, **more)


def facts(*a, **more):
    return E.facts(E.parse(X.cii(bill(*a, **more))))


def pay(i=1, amount=-1190.0, name="Musterbau Söhne", purpose="Rechnung RE-48213-07", iban=X.IBANS[0], day="2026-03-20", **more):
    return dict({"id": i, "amount": amount, "name": name, "purpose": purpose, "counter_iban": iban, "date": day, "booked_count": True, "e2e": "", "currency": "EUR",
                 "account": "giro", "entity": "privat"}, **more)


def which(f, *rows, mine=()):
    t = R.certain(f, R.Payments(rows), mine)
    return t["id"] if t else None


class Certain(unittest.TestCase):
    """The one transaction an invoice certainly belongs to -- or none."""

    def test_number_amount_and_issuer(self):
        self.assertEqual(which(facts(), pay()), 1)
        self.assertEqual(which(facts(), pay(name="Bank", purpose="RE 48213 07 v. 10.3.", iban=X.IBANS[0])), 1)             # by the IBAN alone, the number as a bank breaks it
        self.assertEqual(which(facts(), pay(iban="")), 1)                                                                  # by the name alone
        self.assertEqual(which(facts(), pay(purpose="Danke", e2e="RE4821307")), 1)
        self.assertEqual(which(facts(), pay(), pay(2, purpose="Rechnung RE-99999-01")), 1)                                 # the same amount, another number

    def test_one_thing_missing_and_it_is_not_certain(self):
        for why, row in {"no number": pay(purpose="Rechnung März"), "a cent less": pay(amount=-1189.99), "someone else": pay(name="Bäckerei Blum", iban=OTHER),
                         "money in": pay(amount=1190.0), "pending": pay(booked_count=False), "not of MoneyMoney": pay(-4), "a transfer": pay(transfer=True),
                         "another currency": pay(currency="USD"), "paid before it was written": pay(day="2026-03-01"), "years later": pay(day="2028-01-01"),
                         "a longer number": pay(purpose="Rechnung RE-48213-071")}.items():
            self.assertIsNone(which(facts(), row), why)
        for why, f in {"nothing": None, "a sum that is wrong": E.facts(E.parse(X.cii(X.invoice([X.line(100000)], number="RE-48213-07", sums={"gross": 119001})))), "not readable": {"error": "xml"},
                       "the page says otherwise": dict(facts(), differs=["iban"]), "the page was not read": dict(facts(), compared="no"), "only its first pages": dict(facts(), compared="part")}.items():
            self.assertIsNone(which(f, pay()), why)
        self.assertIsNone(which(facts(number="17"), pay(purpose="Rechnung 17")))                                           # a number many invoices have
        self.assertIsNone(which(facts(), pay(purpose="RE-48213-07", name="", iban="")))

    def test_the_issuer_by_a_word_that_tells_it_apart(self):
        """Without the IBAN the payment must name the issuer -- by its own word, not by one half the world has, nor by the invoice's number."""
        name = lambda n: facts(seller=dict(X.SELLER, name=n))
        for issuer, said in (("Muster Bau GmbH", "Huber Bau GmbH"), ("Service Verwaltung Nordstern GmbH", "Verwaltung Meier"), ("Reinigung 2026 GmbH", "Malerei 2026")):
            self.assertIsNone(which(name(issuer), pay(name=said, iban="")), (issuer, said))
        self.assertIsNone(which(facts(number="RE-NORDSTERN-4821", seller=dict(X.SELLER, name="Nordstern GmbH")), pay(name="Huber", purpose="Rechnung RE-NORDSTERN-4821", iban="")))
        for issuer, said in (("Muster Bau GmbH", "MUSTER BAU"), ("Bäckerei Blüm e.K.", "BÄCKEREI BLÜM"), ("Bau Service GmbH", "Bau Service GmbH")):
            self.assertEqual(which(name(issuer), pay(name=said, iban="")), 1, (issuer, said))
        self.assertIsNone(which(name("Bau Service GmbH"), pay(name="Bau Huber Service", iban="")))

    def test_never_with_a_second_one(self):
        for why, row in {"the same twice": pay(2), "a part of it": pay(2, amount=-500.0), "its money back": pay(2, amount=1190.0), "a transfer over it": pay(2, transfer=True, iban="", name="Umbuchung"),
                         "still pending": pay(2, booked_count=False), "years ago": pay(2, day="2022-01-01")}.items():
            self.assertIsNone(which(facts(), pay(), row), why)
            self.assertIsNone(which(facts(), row, pay()), why)
        self.assertEqual(which(facts(), pay(), pay(2, amount=-80.0, name="Bäckerei Blum", iban=OTHER)), 1)                 # another issuer's invoice of that number, over another amount

    def test_discount_part_paid_and_credit(self):
        f = facts(terms="#SKONTO#TAGE=10#PROZENT=2.00#\n")
        self.assertEqual(which(f, pay(amount=-1166.2)), 1)
        self.assertIsNone(which(f, pay(amount=-1166.21)))
        self.assertIsNone(which(f, pay(amount=-1166.2), pay(2, amount=-1190.0)))
        f = facts(prepaid=19000)
        self.assertEqual(which(f, pay(amount=-1000.0)), 1); self.assertEqual(which(f, pay()), 1)
        credit = facts(type="381")
        self.assertEqual(which(credit, pay(amount=1190.0)), 1); self.assertIsNone(which(credit, pay()))

    def test_a_number_that_is_a_day_or_a_piece_of_another(self):
        """A purpose names months and days anyway: "2026-12" in the payment of November's invoice made it December's."""
        f = facts(number="2026-12")
        for said in ("Rechnung 2026-11 vom 2026-12-05", "Unterhaltsreinigung 11/2026 Buchung 2026-12-05", "Rechnung 2026-12"):
            self.assertIsNone(which(f, pay(purpose=said)), said)
        for number in ("20260310", "10.03.2026", "10.03.26", "260310", "3/2026", "2026"):
            self.assertIsNone(which(facts(number=number), pay(purpose="Rechnung " + number)), number)
        self.assertIsNone(which(facts(number="RE-2026-12"), pay(purpose="RE 2026-12-05")))
        self.assertIsNone(which(facts(number="123456"), pay(purpose="Kd-Nr. K123456")))
        self.assertIsNone(which(facts(number="123456"), pay(purpose="Vertrag 77/123456")))
        for number, said in (("123456", "Rechnung 123456"), ("123456", "RNR123456"), ("2026-0432", "Re.Nr. 2026-0432 Danke"), ("RE-2026-12", "RE-2026-12 vom 10.03.2026")):
            self.assertEqual(which(facts(number=number), pay(purpose=said)), 1, said)

    def test_usual_numbers_are_no_days(self):
        for number in ("48213", "12331", "2026-011", "2026-111", "2026-112", "51226", "2026-0432"):
            self.assertFalse(R._a_day_like(number), number)
            self.assertIsNotNone(R.certain(facts(number=number), R.Payments([pay(purpose="Rechnung " + number)])), number)
        for number in ("2026", "2026-12", "2026-1", "202612", "20261205", "05.12.26", "5.12.26", "5.12.2026", "3/2026", "12/2026", "051226", "261205"):
            self.assertTrue(R._a_day_like(number), number)
        few = sum(R._a_day_like(str(n)) for n in range(10000, 100000))
        self.assertEqual(few, 0)                                              # (five digits in one piece are no day)
        for number, said in (("51226", "Rechnung vom 5.12.26"), ("RE-2026-12", "RE 2026 12 05"), ("2026111", "Miete 2026-11-1")):
            self.assertIsNone(R.certain(facts(number=number), R.Payments([pay(purpose=said)])), (number, said))

    def test_the_second_one_is_seen_however_the_number_is_written(self):
        long = "RE-" + "4821307" * 6
        for number, said in ((long, long[:41]), ("RE-4²821-77", "RE-42821-77"), ("RE-48213-07", "RE 48213/07")):
            one, two = pay(purpose=said), pay(2, amount=-500.0, purpose=said)
            self.assertIsNone(R.certain(facts(number=number), R.Payments([one, two])), number)

    def test_paid_to_another_account_than_it_names(self):
        self.assertIsNone(which(facts(), pay(iban=OTHER)))

    def test_a_second_one_on_an_account_outside_every_area(self):
        f = facts()
        self.assertIsNone(R.certain(f, R.Payments([pay()], [pay(2)])))
        self.assertIsNone(R.certain(f, R.Payments([], [pay(2)])))                          # ... which itself is never linked
        self.assertEqual(R.certain(f, R.Payments([pay()], [pay(2, purpose="Miete")]))["id"], 1)

    def test_your_own_invoice(self):
        """Paid into an account of yours: money in, known by the customer's -- its issuer is you, so only the name tells."""
        f, mine = facts(), {X.IBANS[0]: "giro"}
        self.assertIsNone(which(f, pay(amount=-1190.0, iban=OTHER), mine=mine))
        self.assertIsNone(which(f, pay(amount=1190.0, iban=OTHER, name="Testverwaltung GbR", purpose="RE-48213-07"), mine=mine))   # nothing but number and amount
        self.assertIsNone(which(facts(type="381"), pay(amount=1190.0), mine=mine))                                         # a credit note naming your account: whose it is, is not told


class _Folder(unittest.TestCase):
    def setUp(self):
        for what in (mock.patch.object(receipt_text, "_ask", X.helper), mock.patch.object(receipts, "READS_HERE", True)):
            what.start(); self.addCleanup(what.stop)
        self.base = tempfile.mkdtemp(prefix="kontor-ra-"); self.addCleanup(shutil.rmtree, self.base, True)
        self.store, self.asked = F.new_store(os.path.join(self.base, "data")), []

    def bl(self):
        return receipts.Belege(self.store, {"receipts": {"folder": os.path.join(self.base, "Belege")}})

    def put(self, name, data):
        full = os.path.join(self.base, "Belege", name)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "wb") as f:
            f.write(data)
        return full

    def look(self, today=None, reader=None, pdf=True):
        def text(data):
            self.asked.append(len(data))
            return receipt_text.text_of(data, "")["text"]
        return R.look(self.bl(), self.store, reader or text, lambda data: receipt_text.invoices_of(data, ""), pdf, 10 ** 6, today)

    def plan(self, *rows):
        return [(x["path"], x["tx"]["id"]) for x in R.plan(self.bl(), self.store, rows)]

    def run_rule(self, *rows):
        return [(x["path"], x["tx"]["id"]) for x in R.carry_out(self.bl(), self.store, R.plan(self.bl(), self.store, rows))]


class Folder(_Folder):
    def test_read_once_and_only_what_is_linked_to_nothing(self):
        self.put("2026/a.xml", X.cii(bill())); self.put("vertrag.pdf", X.pdf([], ["Vertrag"])); self.put("bild.png", b"x"); self.put("kaputt.xml", b"<a>"); self.put("leer.xml", b"")
        self.put("Export/2026/b.xml", X.cii(bill()))
        self.bl().link_existing(None, "vertrag.pdf")                                       # (filed without a transaction: you meant it so)
        self.put("zug.pdf", X.zugferd(bill(number="RE-55555-01")))
        self.assertEqual(sorted(R.waiting(self.bl(), True)), ["2026/a.xml", "kaputt.xml", "zug.pdf"])
        self.assertEqual(sorted(R.waiting(self.bl(), False)), ["2026/a.xml", "kaputt.xml"])          # (off a Mac: no PDF)
        self.assertEqual((self.look(), self.look()), (3, 0))
        self.assertEqual(self.plan(pay()), [("2026/a.xml", 1)])
        self.put("2026/a.xml", X.cii(bill(number="RE-1-2-3-4-5")) + b" ")                   # another file at its place: read anew, before that nothing
        self.assertEqual(self.plan(pay()), [])
        self.assertEqual(self.look(), 1); self.assertEqual(self.plan(pay()), [])
        os.remove(os.path.join(self.base, "Belege", "kaputt.xml")); self.put("c.xml", b"<b/>"); self.look()
        self.assertEqual(sorted(R.load(self.store)["files"]), ["2026/a.xml", "c.xml", "zug.pdf"])          # (gone: forgotten)

    def test_a_pdf_without_an_invoice_is_not_read_as_text(self):
        self.put("a.pdf", X.pdf([], ["Rechnung RE-48213-07 vom 10.03.2026 1.190,00"])); self.assertEqual(self.look(), 1); self.assertEqual(self.asked, [])
        self.assertEqual(self.plan(pay()), [])
        self.put("b.pdf", X.zugferd(bill())); self.look(); self.assertEqual(len(self.asked), 1)

    def test_a_reader_that_fails_is_asked_again_on_another_day(self):
        def fails(data):
            raise receipt_text.TextFailed("x")
        self.put("b.pdf", X.zugferd(bill()))
        d = date(2026, 4, 1)
        self.assertEqual([self.look(d + timedelta(days=i), fails) for i in (0, 0, 1, 2, 3, 9)], [1, 0, 1, 1, 0, 0])
        self.assertEqual(self.plan(pay()), [])                                              # its page was never compared: not certain

        def gone(data):
            raise receipt_text.TextUnavailable("x")
        self.put("c.pdf", X.zugferd(bill()))
        self.assertEqual(self.look(d, gone), 0); self.assertNotIn("c.pdf", R.load(self.store)["files"])

    def test_linked_once_and_never_again_after_you_took_it_away(self):
        self.put("a.xml", X.cii(bill())); self.look()
        self.assertEqual(self.run_rule(pay()), [])                                          # off: nothing, whatever fits
        R.switch(self.store, True)
        self.assertEqual(self.run_rule(pay()), [("a.xml", 1)])
        e = self.bl().entries()[0]
        self.assertEqual((e["tx_id"], e["amount"], e["path"], e["auto"], e["account"]), (1, -1190.0, "a.xml", True, "giro"))
        self.assertTrue(service._receipts_form(self.store.load("receipts.json")))
        self.assertEqual(self.run_rule(pay()), [])
        self.bl().remove(e["id"]); self.look()
        self.assertEqual(self.run_rule(pay()), [])
        os.rename(os.path.join(self.base, "Belege", "a.xml"), os.path.join(self.base, "Belege", "b.xml")); self.look()
        self.assertEqual(self.run_rule(pay()), [])                                          # known by its bytes, wherever it lies
        self.bl().link_existing(pay(), "b.xml")                                             # you, of course, may
        self.assertNotIn("auto", self.bl().entries()[0])

    def test_the_same_invoice_in_another_file_stays_away_too(self):
        self.put("a.xml", X.cii(bill())); self.put("a.pdf", X.zugferd(bill())); self.look(); R.switch(self.store, True)
        self.assertEqual(self.run_rule(pay()), [("a.pdf", 1)])
        self.bl().remove(self.bl().entries()[0]["id"]); self.put("kopie.xml", X.cii(bill()) + b"\n"); self.look()
        self.assertEqual(self.run_rule(pay()), [])

    def test_taken_away_while_the_file_is_not_here(self):
        full = self.put("a.xml", X.cii(bill())); self.look(); R.switch(self.store, True); self.run_rule(pay())
        os.rename(full, full + ".weg"); self.bl().remove(self.bl().entries()[0]["id"])
        os.rename(full + ".weg", full); self.look(); self.assertEqual(self.run_rule(pay()), [])
        with mock.patch.object(R, "_here", lambda f: False):                                # (in iCloud only: not loaded for its bytes)
            self.assertEqual(R.sha_of(full), "")

    def test_a_file_that_cannot_be_opened_holds_nothing_up(self):
        full = self.put("a.xml", X.cii(bill())); d, real = date(2026, 4, 1), open

        def no(path, *a, **k):
            if path == full:
                raise PermissionError(13, "x")
            return real(path, *a, **k)
        for i in range(6):
            with mock.patch("builtins.open", no):
                self.look(d + timedelta(days=i))
            self.assertEqual(R.unread(self.bl(), self.store, True, d + timedelta(days=i)), [])
        self.look(d + timedelta(days=6)); self.assertEqual(self.plan(pay()), [("a.xml", 1)])          # (every day again)

    def test_no_reader_here_is_nothing_about_the_file(self):
        self.put("a.pdf", X.zugferd(bill())); self.put("b.xml", X.cii(bill(number="RE-55555-01"))); d = date(2026, 4, 1)

        def none(data):
            raise receipt_text.TextUnavailable("x")
        for i in range(5):
            R.look(self.bl(), self.store, none, none, True, 10 ** 6, d + timedelta(days=i))
        self.assertEqual(sorted(R.load(self.store)["files"]), ["b.xml"])                    # (an .xml needs none)
        self.look(d + timedelta(days=9)); self.assertEqual(self.plan(pay()), [("a.pdf", 1)])

    def test_a_broken_pdf_holds_no_other_one_up(self):
        for name in ("a.pdf", "b.pdf", "c.pdf"):
            self.put(name, X.zugferd(bill(number="RE-5555%s-01" % name[0].upper())) if name != "a.pdf" else X.zugferd(bill()) + b" broken")
        real = receipt_text.invoices_of
        d = date(2026, 4, 1)
        for i in range(5):
            def invoices(data):
                if data.endswith(b" broken"):
                    raise receipt_text.TextFailed("x")
                return real(data, "")
            R.look(self.bl(), self.store, lambda data: receipt_text.text_of(data, "")["text"], invoices, True, 10 ** 6, d + timedelta(days=i))
        files = R.load(self.store)["files"]
        self.assertEqual(sorted(files), ["a.pdf", "b.pdf", "c.pdf"]); self.assertEqual(R.unread(self.bl(), self.store, True, d + timedelta(days=9)), [])
        self.assertEqual((files["a.pdf"]["f"], files["a.pdf"]["failed"]), (None, R.TRIES))
        self.assertTrue(files["b.pdf"]["f"] and files["c.pdf"]["f"])

    def test_reset_while_it_reads(self):
        self.put("a.pdf", X.zugferd(bill()))

        def text(data):
            R.forget(self.store)
            return receipt_text.text_of(data, "")["text"]
        self.look(reader=text); self.assertEqual(self.store.load(R.FILE, None), None)

    def test_switched_off_or_reset_before_it_links(self):
        self.put("a.xml", X.cii(bill())); self.look(); R.switch(self.store, True)
        x, = R.plan(self.bl(), self.store, [pay()]); R.forget(self.store)
        self.assertIsNone(self.bl().link_certain(x["tx"], x["path"], x["sha"])); self.assertEqual(self.bl().entries(), [])

    def test_a_backup_restored_while_it_links(self):
        """The index put in place waits for the link being made, and stays."""
        self.put("a.xml", X.cii(bill())); self.look(); R.switch(self.store, True)
        items, real, ts = R.plan(self.bl(), self.store, [pay()]), R.sha_of, []
        three = {"entry_list": [{"id": "x%d" % i, "tx_id": 90 + i, "path": "alt%d.txt" % i} for i in range(3)]}

        def restore():
            with receipts.INDEX:
                self.store.save("receipts.json", three)

        def slow(full):
            ts.append(threading.Thread(target=restore)); ts[0].start(); ts[0].join(0.2)
            return real(full)
        with mock.patch.object(R, "sha_of", slow):
            R.carry_out(self.bl(), self.store, items)
        ts[0].join(); self.assertEqual([e["id"] for e in self.bl().entries()], ["x0", "x1", "x2"])

    def test_moved_to_another_transaction_by_you(self):
        self.put("a.xml", X.cii(bill())); self.look(); R.switch(self.store, True); self.run_rule(pay())
        e = self.bl().update(self.bl().entries()[0]["id"], tx_id=7)
        self.assertNotIn("auto", e)
        self.bl().remove(e["id"]); self.look(); self.assertEqual(self.run_rule(pay()), [])
        self.put("b.xml", X.cii(bill(number="RE-55555-01"))); self.look(); self.run_rule(pay(3, purpose="RE-55555-01"))
        e = self.bl().update(self.bl().entries()[0]["id"], note="x"); self.assertTrue(e["auto"])          # (a note changes no link)

    def test_a_transaction_with_a_receipt_is_left(self):
        self.put("a.xml", X.cii(bill())); self.put("scan.pdf", b"%PDF"); self.look(); R.switch(self.store, True)
        items = R.plan(self.bl(), self.store, [pay()])
        self.bl().link_existing(pay(), "scan.pdf")                                          # (meanwhile, before the rule links)
        self.assertEqual(R.carry_out(self.bl(), self.store, items), []); self.assertEqual(self.plan(pay()), [])

    def test_changed_or_gone_between_reading_and_linking(self):
        full = self.put("a.xml", X.cii(bill())); self.look(); R.switch(self.store, True)
        items = R.plan(self.bl(), self.store, [pay()])
        self.put("a.xml", X.cii(bill(number="RE-77777-77"))); self.assertEqual(R.carry_out(self.bl(), self.store, items), [])
        os.remove(full); self.assertEqual(R.carry_out(self.bl(), self.store, items), [])
        self.assertEqual(self.bl().entries(), [])

    def test_two_files_for_one_transaction(self):
        self.put("a.xml", X.cii(bill())); self.put("b.pdf", X.zugferd(bill())); self.look()
        self.assertEqual(self.plan(pay()), [("b.pdf", 1)])                                  # the same invoice twice: the one with a page
        self.put("c.xml", X.cii(bill(date="2026-03-11"))); self.look()
        self.assertEqual(self.plan(pay()), [])                                              # two invoices for one payment: neither

    def test_whatever_is_in_its_file_it_is_off(self):
        for bad in ([], {"on": 1}, {"on": "true"}, {"on": None, "files": 3, "let": {}}, {"files": {"a": 1}, "let": [1, None]}, "x"):
            self.store.save(R.FILE, bad)
            self.assertEqual(R.load(self.store), {"on": False, "files": {}, "let": []}, bad)
            R.let_alone(self.store, "ab"); self.assertEqual(R.load(self.store)["let"], ["ab"])

    def test_a_file_only_in_icloud_is_not_loaded(self):
        self.put("a.xml", X.cii(bill()))
        with mock.patch.object(R, "_here", lambda full: False):
            self.assertEqual(self.look(), 0)

    def test_two_changes_of_the_index_at_once(self):
        """Each change is made on the index as it is saved then: one made with an index read before undid the other's."""
        for i in range(30):
            self.put("%02d.txt" % i, b"x")
        old = [self.bl() for _ in range(30)]                                                # (all read before any wrote)
        ts = [threading.Thread(target=old[i].link_existing, args=(pay(i + 1), "%02d.txt" % i)) for i in range(30)]
        [t.start() for t in ts]; [t.join() for t in ts]
        self.assertEqual(sorted(e["tx_id"] for e in self.bl().entries()), list(range(1, 31)))


class Random(_Folder):
    """Random folders and bookings: what the rule links is what a plain look at the made-up truth says -- never a wrong one."""
    def test_random_folders(self):
        for seed in F.fuzz_seeds("test_random_folders"):
            with self.subTest(seed=seed):
                self.one(random.Random(seed))

    def one(self, rnd):
        shutil.rmtree(os.path.join(self.base, "Belege"), ignore_errors=True); self.store.save("receipts.json", {"entry_list": []}); self.store.save(R.FILE, {})
        rows, want, names, i = [], {}, ["Musterbau Söhne", "Bäckerei Blum", "Hof Sonnental", "Glaserei Nord"], 0
        for n in range(rnd.randint(1, 9)):
            who, number, gross = rnd.randrange(4), "RE-%05d-%02d" % (10000 + 37 * n + rnd.randrange(30), n), rnd.randint(500, 900000)
            inv = bill(gross, number, seller=dict(X.SELLER, name=names[who] + " GmbH"), iban=[X.IBANS[who]])
            wrong = rnd.choice(["", "", "", "sums", "twice", "none", "cent", "way", "number", "pending", "receipt"])
            if wrong == "sums":
                inv["sums"]["net"] += 1
            path = "%d.%s" % (n, rnd.choice(["xml", "pdf"]))
            self.put(path, X.zugferd(inv) if path.endswith("pdf") else rnd.choice([X.cii, X.ubl])(inv))
            for k in range({"none": 0, "twice": 2}.get(wrong, 1)):
                i += 1
                rows.append(pay(i, (1 if wrong == "way" else -1) * (gross + (wrong == "cent")) / 100.0, names[who] if rnd.random() < 0.8 else "Zahlung",
                                "Miete" if wrong == "number" else rnd.choice(["Rg. %s", "Kd 4711 Rg %s v. 2026-03-10", "%s", "RNR %s DANKE"]) % rnd.choice([number, number.replace("-", ""), number.replace("-", " ")]),
                                X.IBANS[who], (date(2026, 3, 10) + timedelta(days=rnd.randint(0, 50))).isoformat(), booked_count=wrong != "pending"))
            if wrong == "receipt":
                self.put("alt%d.txt" % n, b"x"); self.bl().link_existing(rows[-1], "alt%d.txt" % n)
            if not wrong:
                want[path] = i
            if wrong == "none" and rnd.random() < 0.5:                                  # (its number and amount, paid to somebody else, no account named: not certain)
                i += 1
                rows.append(pay(i, -gross / 100.0, rnd.choice(["Zahlung GmbH", "Huber Handel", "Verwaltung Nord GmbH", ""]) if who != 3 else "Huber Handel", "Rg. " + number, "", "2026-04-02"))
        for _ in range(rnd.randint(0, 20)):
            i += 1
            rows.append(pay(i, -rnd.randint(1, 900000) / 100.0, rnd.choice(names), rnd.choice(["Einkauf", "RE-90000-99", ""]), rnd.choice(X.IBANS + ("",)), "2026-04-01"))
        rnd.shuffle(rows)
        self.look(); R.switch(self.store, True)
        self.assertEqual(dict(self.run_rule(*rows)), want)
        for p in [p for p in want if rnd.random() < 0.3]:                                   # (a copy of the same invoice beside it: links nothing more, now or later)
            with open(os.path.join(self.base, "Belege", p), "rb") as f:
                self.put("kopie-" + p, f.read() + b"\n")
        self.look(); self.assertEqual(self.run_rule(*rows), [])
        away = [e for e in self.bl().entries() if e.get("auto") and rnd.random() < 0.4]
        for e in away:
            self.bl().remove(e["id"])
        self.look(); self.assertEqual(self.run_rule(*rows), [])
        self.assertEqual({e["path"]: e["tx_id"] for e in self.bl().entries() if e.get("auto")}, {p: t for p, t in want.items() if p not in {e["path"] for e in away}})


class Service(T._AppBase):
    """The way through the service: shown, confirmed once, linked by itself, taken away, off -- and nothing of it in MoneyMoney."""

    def ready(self):
        self.t = self.booking(-1190.0, "Rechnung RE-48213-07")
        self.login(); self.run_and_wait()
        os.makedirs(self.belege, exist_ok=True)
        self.put("a.xml", bill())

    def booking(self, amount, purpose, name="Musterbau"):
        t = F.tx("priv.giro", T.TODAY, amount, name, purpose, "", X.IBANS[0])
        T.MockBridge.state["txs"].append(t)
        return t["id"]

    def put(self, name, inv):
        inv = dict(inv, date=(T.TODAY - timedelta(days=5)).isoformat(), due_date="", delivered="")
        with open(os.path.join(self.belege, name), "wb") as f:
            f.write(X.cii(inv))

    def view(self):
        for _ in range(100):
            r = self.call("/api/receipts/auto")[1]
            if not r["reading"]:
                return r
            threading.Event().wait(0.05)
        self.fail("never read")

    def rule(self, body, code=200):
        got, r = self.call("/api/receipts/auto", body)
        self.assertEqual(got, code, r)
        return r

    def linked(self):
        return {e["path"]: e["tx_id"] for e in self.call("/api/receipts")[1]["entry_list"]}

    def kinds(self):
        return [(e["kind"], e.get("what"), e["by"], e["n"]) for e in (self.store.load(journal.FILE, {}) or {}).get("entries") or [] if e["kind"].startswith("receipt")]

    def test_confirmed_once_it_links_by_itself(self):
        self.ready(); v = self.view()
        self.assertEqual((v["on"], v["open"], v["linked"], v["report"], v["local"]), (False, 1, 0, True, True))
        self.assertEqual({k: v["items"][0][k] for k in ("file", "tx", "amount", "number")}, {"file": "a.xml", "tx": self.t, "amount": -1190.0, "number": "RE-48213-07"})
        self.app.receipts_auto_run(); self.assertEqual(self.linked(), {})                    # off: only looked
        r = self.rule({"on": True, "sig": v["sig"]})
        self.assertEqual((r["on"], r["open"], r["linked"], self.linked()), (True, 0, 1, {"a.xml": self.t}))
        # a new file: linked after the next report, nobody clicks
        two = self.booking(-59.5, "RE-55555-01"); self.put("b.xml", bill(5950, "RE-55555-01"))
        self.run_and_wait(); self.app.receipts_auto_run()
        for _ in range(100):
            if len(self.linked()) == 2:
                break
            threading.Event().wait(0.05)
        self.assertEqual(self.linked(), {"a.xml": self.t, "b.xml": two})
        self.assertEqual((self.view()["done"][0]["amount"], self.view()["done"][0]["currency"]), (-59.5, ""))
        # taken away: the file stays, and it is not linked again
        e = next(x for x in self.view()["done"] if x["file"] == "a.xml")
        self.assertEqual(self.rule({"undo": e["id"]})["linked"], 1)
        self.rule({"undo": e["id"]}, 400)
        self.app.receipts_auto_run(); self.assertEqual(self.linked(), {"b.xml": two}); self.assertTrue(os.path.isfile(os.path.join(self.belege, "a.xml")))
        # ... likewise in the side panel of the transaction
        b = next(x for x in self.view()["done"])
        self.assertEqual(self.call("/api/receipts/remove", {"id": b["id"]})[0], 200)
        self.app.receipts_auto_run(); self.assertEqual(self.linked(), {})
        # off: nothing more
        self.assertFalse(self.rule({"on": False})["on"])
        self.booking(-70.0, "RE-66666-01"); self.put("c.xml", bill(7000, "RE-66666-01")); self.run_and_wait()
        self.app.receipts_auto_run(); self.assertEqual((self.linked(), self.view()["open"]), ({}, 1))
        self.assertEqual(self.kinds(), [("receipt_rule", "on", "you", 1), ("receipt", None, "receipt_rule", 2), ("receipt_back", None, "you", 2), ("receipt_rule", "off", "you", 1)])
        self.assertEqual([x["kind"] for x in self.call("/api/actions")[1]["entries"] if x["kind"].startswith("receipt")], ["receipt_rule", "receipt_back", "receipt", "receipt_rule"])
        self.assertEqual([x for b in T.MockBridge.instances for x in b.written if x[0] == "set" or "RE-" in str(x)], [])             # nothing goes into MoneyMoney

    def test_after_a_start_with_nothing_new(self):
        """Kontor started anew, MoneyMoney unchanged: the report shown is the saved one. The rule asks for one of its own, instead of linking
        nothing until the next booking; off, none is built."""
        self.ready(); self.rule({"on": True, "sig": self.view()["sig"]}); self.app.rebuild_report(wait=True)
        for on in (True, False):
            if not on:
                self.rule({"on": False}); self.app.rebuild_report(wait=True)
            self.app.do_run(True, False); self.app.rebuild_report(wait=True)
            self.app._rules_ready = None                                         # (as after a start: the ledger is the saved one)
            with mock.patch.object(self.app, "request_rebuild") as asked:
                self.app.do_run(True, False)
            self.assertEqual((self.app.last_result["status"], [c.args[0] for c in asked.call_args_list]), ("unchanged", ["rule for electronic invoices"] if on else []))

    def test_only_as_the_page_showed_it(self):
        self.ready(); v = self.view()
        for body in ({"on": True}, {"on": True, "sig": "x"}, {"on": 1, "sig": v["sig"]}, {}, {"undo": "x"}, {"undo": {"a": 1}}):
            self.rule(body, 400)
        self.booking(-59.5, "RE-55555-01"); self.put("b.xml", bill(5950, "RE-55555-01")); self.run_and_wait(); self.view()
        self.rule({"on": True, "sig": v["sig"]}, 400)                                         # one more fits by now: to be looked at again
        self.assertFalse(R.load(self.store)["on"]); self.assertEqual((self.linked(), self.kinds()), ({}, []))

    def test_no_file_from_outside_turns_it_on(self):
        """In no backup, no settings package; gone with a reset."""
        self.ready(); self.rule({"on": True, "sig": self.view()["sig"]})
        made = self.call("/api/backup")[1]
        self.assertNotIn("receipt-auto", str(sorted(made))); self.assertNotIn("receipt_auto", str(made))
        self.assertEqual(self.call("/api/reset", {"password": "sehr-geheimes-passwort"})[0], 200)
        self.assertIsNone(self.store.load(R.FILE, None))

    def test_without_a_whole_report_nothing(self):
        self.ready(); v = self.view(); ready, self.app._rules_ready = self.app._rules_ready, None
        self.assertEqual((self.view()["report"], self.view()["open"]), (False, 0)); self.rule({"on": True, "sig": v["sig"]}, 400)
        self.app._rules_ready = ready; self.rule({"on": True, "sig": v["sig"]}); self.assertEqual(self.linked(), {"a.xml": self.t})


class Page(unittest.TestCase):
    def test_on_the_page(self):
        """Einstellungen -> Belege: what fits shown, the button held, what was linked with its way back; the invoice's own words stay text."""
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            self.skipTest("playwright fehlt")
        d = tempfile.mkdtemp(prefix="kontor-ra-"); self.addCleanup(shutil.rmtree, d, ignore_errors=True)
        store = F.new_store(d); store.save("config.json", T.config_for_test(os.path.join(d, "Belege"))); store.save("state.json", dict(T.ALL_NEW))
        T.reset_mock(); T.patch_today()
        long = "Hausverwaltungsgesellschaft Musterbau <b>und</b> Söhne mit sehr langem Namen"
        for amount, who, number in ((-1190.0, "Musterbau", "RE-48213-07"), (-12345678.9, long, "RE-55555-01")):
            T.MockBridge.state["txs"].append(F.tx("priv.giro", T.TODAY, amount, who, "Rechnung " + number, "", X.IBANS[0]))
        app = T.App(store, d, bridge_factory=T.MockBridge); app.do_run(False, True); app.rebuild_report(wait=True)
        os.makedirs(os.path.join(d, "Belege"))
        for name, gross, number in (("a.xml", 119000, "RE-48213-07"), ("2026-12-rechnung-mit-einem-sehr-langen-dateinamen-<i>x.xml", 1234567890, "RE-55555-01")):
            with open(os.path.join(d, "Belege", name), "wb") as f:
                f.write(X.cii(bill(gross, number, date=(T.TODAY - timedelta(days=3)).isoformat(), due_date="", delivered="")))
        srv = ThreadingHTTPServer(("127.0.0.1", 0), T.make_handler(app)); threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.shutdown)
        with sync_playwright() as p:
            b = p.chromium.launch()
            pg = b.new_page(viewport={"width": 1400, "height": 900}); errors = []
            pg.on("pageerror", lambda e: errors.append(str(e)))
            pg.goto("http://127.0.0.1:%d/#settings/receipts" % srv.server_address[1])
            pg.fill("#login-pw", "sehr-geheimes-passwort"); pg.fill("#login-pw2", "sehr-geheimes-passwort"); pg.click("#login-btn"); T.wait_shell(pg)
            pg.wait_for_selector("#ra-on:not([disabled])"); pg.wait_for_selector("#ra .ra-t tbody tr")
            self.assertEqual(pg.locator("#ra .ra-t tbody tr").count(), 2); self.assertIn("<b>und</b>", pg.inner_text("#ra")); self.assertIn("-<i>x.xml", pg.inner_text("#ra"))
            self.assertIn("2 E-Rechnungen passen", pg.inner_text("#ra"))
            self.shot(pg, "off-light"); pg.emulate_media(color_scheme="dark")
            pg.click("#ra-on"); pg.wait_for_timeout(300)                                             # only held it is a click
            self.assertFalse(R.load(store)["on"])
            pg.click("#ra-on", delay=T.HELD if hasattr(T, "HELD") else 1300); pg.wait_for_selector("#ra-off"); self.assertTrue(R.load(store)["on"])
            self.assertEqual(pg.locator("#ra .ra-undo").count(), 2); self.assertIn("2 E-Rechnungen selbst verknüpft", pg.inner_text("#ra"))
            pg.locator("#ra .ra-undo").first.click(); T.until(pg, "document.querySelectorAll('#ra .ra-undo').length === 1")
            self.assertEqual(len(receipts.Belege(store, app.config).entries()), 1)
            pg.set_viewport_size({"width": 390, "height": 844}); pg.wait_for_timeout(300); self.shot(pg, "on-phone")
            self.assertLessEqual(pg.evaluate("document.documentElement.scrollWidth"), 390)
            pg.set_viewport_size({"width": 1400, "height": 900})
            pg.locator("#ra .ra-t tbody tr").first.click(); pg.wait_for_selector("#drawer.open .beleg"); self.assertIn("von selbst", pg.inner_text("#drawer .beleg").lower())
            pg.keyboard.press("Escape"); pg.click("#ra-off"); pg.wait_for_selector("#ra-on"); self.assertFalse(R.load(store)["on"])
            pg.evaluate("location.hash = '#log'"); pg.wait_for_selector("table.act")
            text = pg.inner_text("table.act")
            for want in ("E-Rechnung verknüpft", "Deine Regel für E-Rechnungen", "Verknüpfung einer E-Rechnung gelöst", "Selbst verknüpfen von E-Rechnungen eingeschaltet", "Selbst verknüpfen von E-Rechnungen ausgeschaltet"):
                self.assertIn(want, text)
            self.assertEqual(errors, []); b.close()

    def shot(self, pg, name):
        if os.environ.get("KONTOR_SHOTS"):
            pg.screenshot(path=os.path.join(os.environ["KONTOR_SHOTS"], name + ".png"))


if __name__ == "__main__":
    unittest.main()
