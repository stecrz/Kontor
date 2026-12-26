"""mm_plist: MoneyMoney's answers read fast -- always what plistlib reads from the same text, whatever stands in it; and what a
quick read takes from the reads before it (Ledger.known) is what a full read works out."""
import os
import plistlib
import random
import sys
import time
import unittest
from datetime import date, datetime, timedelta
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
__import__("program")  # the program's parts on the path
import core  # noqa: E402
import data_worlds as D  # noqa: E402
import fixtures as F  # noqa: E402
import mm_plist  # noqa: E402
from mm_bridge import MoneyMoneyEmpty  # noqa: E402
from model import Tx, tx_from_export  # noqa: E402

HEAD = '<?xml version="1.0" encoding="UTF-8"?>\n<plist version="1.0">'


def either(text, read):
    """What a reader makes of a text -- or that it refuses it."""
    try:
        return read(text)
    except Exception as e:
        return type(e).__name__


def plist(text):
    return plistlib.loads(text.encode("utf-8"))


class AsPlistlib(unittest.TestCase):
    def same(self, text, what=None):
        want, got = either(text, plist), either(text, mm_plist.loads)
        self.assertEqual(repr(got), repr(want), what or text[:400])          # (repr: the kind of each value and their order too)
        known = {}
        rows = either(text, lambda t: mm_plist.loads(t, known))
        self.assertEqual(repr(rows), repr(want), what)
        return want

    def test_the_odd(self):
        """Everything a property list may hold where a transaction could stand, and what is none."""
        d = lambda inside: HEAD + "<array><dict><key>id</key><integer>1</integer></dict><dict>%s</dict></array></plist>" % inside
        for inside in ("", " \n", "<key>a</key><string>x &amp;amp; &lt;y&gt; &#228;&#xE4; &quot;&apos;</string>", "<key>a&amp;b</key><true/>", "<key>a</key><string/>",
                       "<key>a</key><string></string>", "<key>a</key><false/>", "<key>a</key><true></true>", "<key>a</key><integer>-5</integer>", "<key>a</key><integer>0x1F</integer>",
                       "<key>a</key><integer></integer>", "<key>a</key><integer> 7 </integer>", "<key>a</key><real>1e3</real>", "<key>a</key><real>nan</real>", "<key>a</key><real>x</real>",
                       "<key>a</key><date>2026-01-31T23:00:00Z</date>", "<key>a</key><date>2026-01-31</date>", "<key>a</key><date>2026-02-31T00:00:00Z</date>", "<key>a</key><date>x</date>",
                       "<key>a</key><data>eHk=</data>", "<key>a</key><array><integer>1</integer></array>", "<key>a</key><dict><key>b</key><integer>1</integer></dict>",
                       "<key>a</key><array><dict><key>b</key><integer>1</integer></dict><dict/></array>", "<key>a</key>", "<string>a</string>", "<key>a</key><key>b</key><true/>",
                       "<key>a</key><string>1</string><key>a</key><string>2</string>", "<key>a</key><!-- c --><string>x</string>", "<key>a</key><string><![CDATA[<dict></dict>]]></string>",
                       "<key>a</key><string>x\r\ny</string>", "<key>a</key><string>x\ry</string>", "<key>a</key><string>x&#13;y</string>", "<key>a</key><string>a\tb\nc</string>",
                       "<key>a</key><string>a & b</string>", "<key>a</key><string>&nbsp;</string>", "<key>a</key><string>&#0;</string>", "<key>a</key><string>&#x110000;</string>",
                       "<key>a</key><string>\x01</string>", "<key>a</key><string>\uffff</string>", "<key>a</key><string>x</integer>", "<key>a</key><string x='1'>y</string>", "stray <key>a</key><true/>",
                       "<key>a</key><string>rows-0</string>", "<key>a</key><string>\u00a0\U0001f600\u2028</string>", "<key> a </key><string> x </string>", "<key></key><string>x</string>"):
            self.same(d(inside), inside)
        for text in ("", "x", HEAD, HEAD + "</plist>", HEAD + "<array/></plist>", HEAD + "<dict/></plist>", HEAD + "<dict></dict></plist>", HEAD + "<dict></dict><dict></dict></plist>",
                     HEAD + "<dict><key>transactions</key><array><dict><key>a</key><true/></dict></array><key>z</key><dict><key>b</key><real>1.5</real></dict></dict></plist>",
                     HEAD + "<array><dict><key>a</key><true/></dict><string>s</string><dict/></array></plist>", HEAD + "<array></dict></array></plist>",
                     HEAD + "<array><dict><key>a</key><true/></array></plist>",
                     HEAD + "<array><dict><key>a</key><true/></dict>\x0b<dict><key>a</key><true/></dict></array></plist>", HEAD + "<array>\x1f<dict><key>a</key><true/></dict></array></plist>", HEAD + "<array><!-- </dict> --><dict><key>a</key><true/></dict></array></plist>",
                     '<?xml version="1.0"?><!DOCTYPE plist [<!ENTITY e "x">]><plist version="1.0"><array><dict><key>a</key><string>&e;</string></dict></array></plist>'):
            self.same(text)
        self.assertEqual(self.same(d("<key>a</key><string>x &amp;amp; &lt;y&gt;</string>"))[1], {"a": "x &amp; <y>"})

    def test_random_answers(self):
        """Random transactions with any text in any field, the fields in any order or missing; now and then a value of another
        kind, lists and dicts within, a text broken somewhere: what plistlib reads (or that it refuses it)."""
        bits = ["Miete", " ", "&", "<", ">", "\"", "'", "ä", "\u20ac", "\U0001f3e0", "\n", "\t", "]]>", "</dict>", "<dict>", "&amp;", "&#x41;", "/", "0", "rows-", "\u2028", "\x85"]
        for seed in F.fuzz_seeds("MoneyMoneys Antwort", fixed_default=60, found=[]):
            with self.subTest(seed=seed), F.case(seed):
                rnd = random.Random(seed)
                text = lambda: "".join(rnd.choice(bits) for _ in range(rnd.choice([0, 1, 3, 9])))
                value = lambda k: rnd.choice([text, text, lambda: rnd.randrange(-10 ** 9, 10 ** 9), lambda: round(rnd.uniform(-1e6, 1e6), 2), lambda: rnd.random() < 0.5,
                                              lambda: datetime(2016, 1, 1) + timedelta(seconds=rnd.randrange(4 * 10 ** 8))])()
                odd = rnd.random() < 0.3
                rows = []
                for _ in range(rnd.choice([0, 1, 2, 7, 40])):
                    row = {k: value(k) for k in rnd.sample(["id", "name", "purpose", "amount", "bookingDate", "booked", "category", "comment", "e&2<e"], rnd.randrange(10))}
                    if odd and rnd.random() < 0.2:
                        row["odd"] = rnd.choice([b"xy", [], {}, [1, "a"], {"a": 1}, [{"a": text()}, {"b": 2}], {"a": {"b": text()}}])
                    rows.append(row)
                whole = rnd.choice([rows, {"creator": text(), "transactions": rows}, {"transactions": rows, "more": [dict(r) for r in rows[:2]]}])
                out = plistlib.dumps(whole, sort_keys=rnd.random() < 0.5).decode()
                self.assertEqual(self.same(out), whole)
                if not odd:
                    self.assertEqual(plist(D.as_answer(rows))["transactions"], rows)          # (the worlds' own writer)
                for _ in range(3):                       # broken: a piece cut out, doubled, or a sign put in
                    a = rnd.randrange(len(out)); b = min(len(out), a + rnd.choice([1, 3, 30]))
                    self.same(rnd.choice([out[:a] + out[b:], out[:b] + out[a:], out[:a] + rnd.choice("<>&/\x02\r") + out[a:]]))


class Known(unittest.TestCase):
    ROWS = [{"id": 1, "accountUuid": "a", "bookingDate": datetime(2026, 1, 31, 23), "amount": -5.0, "currency": "EUR", "name": "Laden", "category": "Essen", "categoryPath": "Leben\\Essen"},
            {"id": 2, "accountUuid": "b", "bookingDate": datetime(2026, 2, 2, 23), "amount": 7.5, "currency": "EUR", "name": "Steuern / Abgaben", "category": "A / B", "categoryPath": "A / B"},
            {"id": 3, "accountUuid": "b", "amount": 7.5, "name": "ohne Tag"}]

    def read(self, rows, known):
        return tx_from_export(D.through_kontor(D.as_answer(rows), known), known)

    def test_only_what_changed_is_read(self):
        """A transaction MoneyMoney gives in the same text is not taken apart again, and comes to the same; a changed one is, and a
        value changed in Kontor since (a category) never comes back from there."""
        known, plain = {}, tx_from_export(D.through_kontor(D.as_answer(self.ROWS)))
        first = self.read(self.ROWS, known)
        self.assertEqual((first, len(known)), (plain, 2))          # (one without a day is no transaction)
        with mock.patch.object(mm_plist, "_row", side_effect=mm_plist._row) as row:
            again = self.read(self.ROWS, known)
            self.assertEqual((again, row.call_count), (first, 1))
            self.assertTrue(all(isinstance(t, Tx) and t is not u for t, u in zip(again, first)))
            again[0].category = again[0].category_path = "Anderes"
            self.assertEqual(self.read(self.ROWS, known), plain)
            row.reset_mock()
            rows = [dict(self.ROWS[0], amount=-6.0), self.ROWS[1], dict(self.ROWS[1], id=4)]
            self.assertEqual(self.read(rows, known), tx_from_export(D.through_kontor(D.as_answer(rows))))
            self.assertEqual(row.call_count, 2 + 3)          # (the two that changed, then all three for the comparison)
        self.assertEqual(self.read([], known), [])

    def test_the_day_goes_by_the_time_zone_now(self):
        """MoneyMoney gives points in time; which day that is depends on where the Mac is. What was read abroad is never kept."""
        zone = os.environ.get("TZ")

        def at(name):
            os.environ.pop("TZ", None) if name is None else os.environ.update(TZ=name)
            time.tzset()
        try:
            known, days = {}, lambda known: [(t.booking_date, t.value_date) for t in self.read([dict(self.ROWS[0], valueDate=datetime(2026, 2, 1, 23)), self.ROWS[1]], known)]
            home, away = [(date(2026, 2, 1), date(2026, 2, 2)), (date(2026, 2, 3), None)], [(date(2026, 1, 31), date(2026, 2, 1)), (date(2026, 2, 2), None)]
            for name, want in (("Europe/London", away), ("Europe/Berlin", home), ("America/New_York", away), ("Europe/Berlin", home)):
                at(name)
                self.assertEqual((days(known), days(None)), (want, want), name)
        finally:
            at(zone)

    def test_read_in_pieces(self):
        """MoneyMoney answers nothing for too much at once: read in pieces, what is known and what is not side by side -- each
        transaction once, those without a number as often as MoneyMoney has them."""
        rows = [dict(self.ROWS[0], id=n + 1, bookingDate=datetime(2025, 1, 1, 12) + timedelta(days=9 * n), name="Nr. %d" % n) for n in range(40)]
        rows += [{k: v for k, v in rows[7].items() if k != "id"}] * 2

        class Few:
            by_text, asked = True, 0

            def export_transactions(self, since, until=None, account=None, known=None):
                Few.asked += 1
                got = [r for r in rows if since <= r["bookingDate"].date() <= (until or date(2030, 1, 1))]
                if len(got) > 9:
                    raise MoneyMoneyEmpty("leer")
                return D.through_kontor(D.as_answer(got), known)
        order = lambda txs: sorted(txs, key=lambda t: (t.booking_date, t.id))
        plain, known = tx_from_export(D.through_kontor(D.as_answer(rows))), {}
        core._SPAN.clear()
        try:
            read = lambda: order(tx_from_export(core.read_transactions(Few(), date(2025, 1, 1), date(2025, 12, 31), known=known), known))
            self.assertEqual(read(), order(plain)); self.assertGreater(Few.asked, 4)
            rows[3], rows[30] = dict(rows[3], amount=-99.0), dict(rows[30], id=77)
            self.assertEqual(read(), order(tx_from_export(D.through_kontor(D.as_answer(rows)))))
        finally:
            core._SPAN.clear()

    def test_known_holds_no_text(self):
        """What is kept is the digest of a transaction's text and its values, never a transaction Kontor works with."""
        known = {}
        self.read(self.ROWS, known)
        self.assertEqual({(type(k), len(k), type(v)) for k, v in known.items()}, {(bytes, 16, tuple)})


if __name__ == "__main__":
    unittest.main()
