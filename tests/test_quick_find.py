"""The quick search's transactions and receipts (service.quick_find, quick_find.Rows): exactly those the transactions page finds, the
likeliest first; amounts, days and mistyped words as one writes them; receipts; nothing without them; fast among 100,000. The page's
side of it: test_seek. Made-up data."""
import os
import random
import re
import sys
import time
import types
import unittest
from datetime import date, timedelta
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__))))
__import__("program")  # the program's parts on the path (src/<area>/), also when run alone
import quick_find  # noqa: E402
import service  # noqa: E402
from fixtures import fuzz_seeds  # noqa: E402

ALL = service.SEARCH_ALL
SYL = "ba be bi bo da de di do ka ke ki ko la le li lo ma me mi mo na ne ni no ra re ri ro sa se si so ta te ti to".split()


def words(rnd, n, k):
    return ["".join(rnd.choice(SYL) for _ in range(rnd.randint(*k))) for _ in range(n)]


def make(rnd, n, days=900, end=date(2026, 9, 30)):
    """n transactions, newest first, as the page's list has them."""
    shops = [w.title() + rnd.choice([" GmbH", "", " Markt", " & Söhne"]) for w in words(rnd, 30, (2, 3))] + ["Bäckerei Müller", "REWE Markt", "Stadtwerke Nordheim"]
    cats, accs, say = ["Leben / " + w.title() for w in words(rnd, 12, (2, 3))] + [""], [w.title() + "konto" for w in words(rnd, 4, (2, 2))], words(rnd, 40, (2, 4))
    out = []
    for i in range(n):
        day = (end - timedelta(days=int(days * i / max(1, n)))).isoformat()
        a = rnd.choice([rnd.randint(-200000, 200000) / 100, rnd.choice([-1200.0, 1200.0, -12.03, 75.0, -1200.5])])
        out.append({"id": n - i, "date": day, "name": rnd.choice(shops), "purpose": "%s %s %s %s" % (rnd.choice(say), rnd.choice(["Rechnung 2026-%d" % rnd.randint(1, 99), "Kd %d" % rnd.randint(10, 99999), "vom " + day, "1.200"]), rnd.choice(say), rnd.choice(["", "Größe", "é"])),
                    "category": rnd.choice(cats), "account_name": rnd.choice(accs), "account": "a", "entity": "privat", "amount": a, "currency": ""})
    return out


class Shelf:
    """The store with only the receipts."""

    def __init__(self, entries=()):
        self.doc = {"entry_list": list(entries)}

    def load_shared(self, name, default=None):
        return self.doc if name == "receipts.json" else default


def app_of(txs, entries=()):
    return types.SimpleNamespace(ledger=None, umsatzliste=lambda: txs, store=Shelf(entries), config={})


def receipt(n, title, tx=None, note="", day="2026-05-04", **more):
    return dict({"id": "%012x" % n, "tx_id": (tx or {}).get("id"), "date": (tx or {}).get("date") or day, "amount": (tx or {}).get("amount"),
                 "name": (tx or {}).get("name") or title, "path": "2026/%s_%d.pdf" % (day, n), "original": title, "note": note}, **more)


def page_finds(txs, q):
    """The ids the transactions page finds for q, row by row."""
    terms, fold = service.search_compile(service.search_parse(q)), service.search_fold
    return [t["id"] for t in txs if service.search_match(terms, service._search_rec(t, {}, fold))]


class Finds(unittest.TestCase):
    def setUp(self):
        self.txs = [
            {"id": 9, "date": "2026-09-12", "name": "Bäckerei Müller", "purpose": "Rechnung REWE 17", "category": "Leben / Essen", "account_name": "Girokonto", "account": "a", "entity": "privat", "amount": -12.03, "currency": ""},
            {"id": 8, "date": "2026-03-12", "name": "REWE Markt", "purpose": "Einkauf", "category": "Leben / Essen", "account_name": "Girokonto", "account": "a", "entity": "privat", "amount": -1200.5, "currency": ""},
            {"id": 7, "date": "2025-03-12", "name": "Stadtwerke Nordheim", "purpose": "Abschlag 1.200", "category": "", "account_name": "Girokonto", "account": "a", "entity": "privat", "amount": -80.0, "currency": ""},
            {"id": 6, "date": "2024-11-02", "name": "Gehalt", "purpose": "Lohn Oktober", "category": "Arbeit", "account_name": "Girokonto", "account": "a", "entity": "privat", "amount": 1200.0, "currency": "CHF"},
            {"id": 5, "date": "2024-10-02", "name": "", "purpose": "Kartenzahlung REWE", "category": "", "account_name": "Kreditkarte", "account": "b", "entity": "privat", "amount": -5.0, "currency": ""}]
        self.app = app_of(self.txs, [receipt(1, "Rechnung_4711.pdf", self.txs[1]), receipt(2, "Garantie Waschmaschine.pdf", None, "bis 2029")])

    def ids(self, q):
        return [t["id"] for t in service.quick_find(self.app, q)["transactions"]]

    def test_name_purpose_category(self):
        self.assertEqual(self.ids("rewe"), [8, 9, 5])          # (its own name first, then the purpose -- the newest first)
        self.assertEqual(self.ids("essen"), [9, 8])
        self.assertEqual(self.ids("einkauf rewe"), [8])
        self.assertEqual(self.ids("nirgends"), [])

    def test_amounts_as_written(self):
        for q in ("1200,50", "1.200,50", "1200,50 €", "1200,50 Euro", "1.200,50€", "-1200,50", "\u22121200,50", "\u22121.200,50 €"):
            self.assertEqual(self.ids(q), [8], q)
        self.assertEqual(self.ids("1.200"), [6, 7])          # (the amount first, then the text)
        self.assertEqual(self.ids("1200"), [6])
        self.assertEqual(self.ids("+1200"), [6])
        self.assertEqual(self.ids(">1000"), [8, 6])
        self.assertEqual(self.ids("rewe 1200,50"), [8])

    def test_days(self):
        self.assertEqual(self.ids("12.03.2026"), [8])
        self.assertEqual(self.ids("2026-03-12"), [8])
        self.assertEqual(self.ids("03.2025"), [7])
        self.assertEqual(self.ids("12.03."), [8, 7])          # (a day of any year -- not the amount 12,03)
        self.assertEqual(self.ids("12.03"), [9])          # (without the last dot an amount)
        self.assertEqual(self.ids("rewe 2026"), [8, 9])
        self.assertEqual(self.ids("rewe 2024"), [5])
        for q in ("März 2026", "maerz 26", "Mär. 2026", "march 2026", "12. März 2026", "12 mar 26", "rewe märz 2026"):
            self.assertEqual(self.ids(q), [8], q)
        self.assertEqual(self.ids("Oktober 2024"), [5])
        self.assertEqual(self.ids("lohn oktober"), [6])          # (without a year: only text)
        self.assertEqual(self.ids("stadtwreke 2025"), [7])
        self.app = app_of(self.txs + [{"id": 4, "date": "2024-01-02", "name": "Jan Beispiel", "purpose": "Kaffee", "category": "", "account_name": "Girokonto", "account": "a", "entity": "privat", "amount": -20.0, "currency": ""}])
        self.assertEqual(self.ids("Jan 20"), [4])          # (a name and an amount, too)
        self.assertEqual(self.ids("Jan 2024"), [4])
        self.assertEqual(self.ids("jan 20 euro"), [4])
        self.assertEqual(self.ids("2026"), [])          # (a year alone would be a whole year's bookings: the page's search reads it as text, too)

    def test_what_the_page_is_opened_with_finds_the_same(self):
        for q in ("rewe 2026", "12.03.", "1.200,50 €", "rewe", "stadtwreke", "name:rewe", "rewe|gehalt", '"rewe markt"', "-rewe essen", "märz 2026", "stadtwreke 2025"):
            got = service.quick_find(self.app, q)
            self.assertEqual(sorted(t["id"] for t in got["transactions"]), sorted(page_finds(self.txs, got["q"])), q)
        self.assertEqual(service.quick_find(self.app, "Rewe")["q"], "Rewe")          # (as typed, where nothing had to be read otherwise)

    def test_umlauts_and_typing_errors(self):
        for q in ("müller", "Mueller", "muller", "MÜLLER", "bäckerei", "backerei", "bäckrei", "bäkcerei"):
            self.assertEqual(self.ids(q)[:1], [9], q)
        self.assertEqual(self.ids("stadtwreke"), [7])
        self.assertEqual(self.ids("stadwreke"), [7])          # (two errors in a long word)
        self.assertEqual(self.ids("stadtwreke abschlag"), [7])
        self.assertEqual(self.ids("xqzw"), [])
        self.assertEqual(self.ids("rewx"), [8, 9, 5])
        self.assertEqual(self.ids("1201"), [])          # (never another amount than the one typed)

    def test_a_receipt_whose_transaction_is_gone(self):
        """It opens as a file of its own, not as a transaction that is no longer there; without an amount no amount finds it."""
        gone = dict(receipt(3, "Alt.pdf", self.txs[0]), tx_id=99)
        app = app_of(self.txs, [gone, receipt(4, "Quittung.pdf", None)])
        self.assertEqual([(e["title"], e["tx_id"]) for e in service.quick_find(app, "alt.pdf")["receipts"]], [("Alt.pdf", None)])
        self.assertEqual(service.quick_again(app, "", gone["id"])["receipts"][0]["tx_id"], None)
        for q in ("0,00", "0", "<5"):
            self.assertNotIn("Quittung.pdf", [e["title"] for e in service.quick_find(app, q)["receipts"]], q)

    def test_receipts(self):
        got = service.quick_find(self.app, "4711")
        self.assertEqual([(e["title"], e["tx_id"]) for e in got["receipts"]], [("Rechnung_4711.pdf", 8)])
        self.assertEqual([e["title"] for e in service.quick_find(self.app, "waschmaschine")["receipts"]], ["Garantie Waschmaschine.pdf"])
        self.assertEqual([e["title"] for e in service.quick_find(self.app, "bis 2029")["receipts"]], ["Garantie Waschmaschine.pdf"])
        self.assertEqual([e["title"] for e in service.quick_find(self.app, "waschmaschien")["receipts"]], ["Garantie Waschmaschine.pdf"])
        self.assertNotIn("path", got["receipts"][0])          # (where a file lies on the Mac: not told here)
        self.app.store.doc = {"entry_list": [receipt(3, "Neu.pdf", self.txs[0])]}          # changed: found at once
        self.assertEqual([e["title"] for e in service.quick_find(self.app, "neu.pdf")["receipts"]], ["Neu.pdf"])
        self.assertEqual(service.quick_find(self.app, "4711")["receipts"], [])

    def test_other_bookings_at_once(self):
        self.assertEqual(self.ids("gehalt"), [6])
        new = [dict(self.txs[0], id=99, name="Gehalt neu")]
        self.app.umsatzliste = lambda: new
        self.assertEqual(self.ids("gehalt"), [99])

    def test_opened_last(self):
        got = service.quick_again(self.app, "8,6,x,,777", "%012x,../../x" % 1)
        self.assertEqual([t["id"] for t in got["transactions"]], [8, 6])
        self.assertEqual([e["title"] for e in got["receipts"]], ["Rechnung_4711.pdf"])
        self.assertEqual(service.quick_again(self.app, "", ""), {"transactions": [], "receipts": []})

    def test_nothing_there_and_nonsense(self):
        for app in (self.app, app_of([])):
            for q in ("", " ", "a", "|", "(((", ")", '"', '""', "-", "- -", "€", "^", "name:", "(" * 200, "9" * 200, ">" + "9" * 200, "1e999", "\x1f", "\x00", "a|" * 90, "ß" * 200, "🙂🙂", "%_%", "datum:", "31.02.", "0", "00", "-0", "<", "x" * 5000):
                got = service.quick_find(app, q)
                self.assertLessEqual(len(got["transactions"]), service.QUICK_N, q)
        self.assertEqual(service.quick_find(app_of([]), "rewe")["transactions"], [])


DAY_ALONE = re.compile(r"(?<!\S)\d\d\.\d\d\.(?!\S)")
MONTHS = "Januar Feb März Mär. April Mai Jun Juli August Sept Oktober Nov Dezember Dec".split()


class RandomQueries(unittest.TestCase):
    """Random transactions, random searches -- plain words, parts of them, amounts, days, the page's signs: the rows found are the
    first the page's own test finds, looked through one by one; the quick search shows some of them, and none where there is none."""

    def query(self, rnd, txs):
        t = rnd.choice(txs)
        w = rnd.choice((t["name"] + " " + t["purpose"] + " " + t["category"] + " " + t["account_name"]).split())

        def one():
            k = rnd.random()
            if k < .4:
                return w
            if k < .55:
                i = rnd.randrange(len(w))
                return w[i:i + rnd.randint(1, 5)] or w
            if k < .7:
                a = abs(t["amount"])
                return rnd.choice(["%.2f" % a, ("%.2f" % a).replace(".", ","), "%d" % a, ">%d" % a, "<=%.2f" % a, "-%.2f" % a, "+%d" % a])
            if k < .8:
                y, m, d = t["date"].split("-")
                return rnd.choice([t["date"], "%s.%s.%s" % (d, m, y), "%s.%s" % (m, y), y, "%s.%s." % (d, m), ">=" + y, "datum:" + y, "%s %s" % (rnd.choice(MONTHS), rnd.choice([y, y[2:], "%d" % abs(t["amount"])]))])
            return rnd.choice(words(rnd, 1, (1, 3)) + ["zweck:" + w, "name:" + w, "-" + w, '"%s"' % w, "iban:" + w, "konto:" + w])
        parts = [one() for _ in range(rnd.choice([1, 1, 1, 2, 2, 3]))]
        return rnd.choice([" ", " ", " ", " ", "|", "^"]).join(parts)

    def test_random_queries(self):
        for seed in fuzz_seeds("Schnellsuche"):
            rnd = random.Random(seed)
            txs = make(rnd, rnd.choice([1, 3, 60, 400]), rnd.choice([1, 40, 900]))
            app, fold = app_of(txs), service.search_fold
            rows, ums = service.quick_rows(app)[:2]
            for _ in range(40):
                q = self.query(rnd, txs)
                terms, limit = service.search_compile(service.search_parse(q)), rnd.choice([1, 7, 1000])
                want = [i for i, t in enumerate(ums) if service.search_match(terms, service._search_rec(t, {}, fold))]
                self.assertEqual(rows.find(terms, lambda r: service.search_match(terms, r), ALL, ALL, limit) if terms else want[:limit], want[:limit], (seed, q))
                got = service.quick_find(app, q)
                ids, page = [t["id"] for t in got["transactions"]], page_finds(txs, got["q"])
                if len(got["q"]) > 1 and terms:
                    self.assertEqual(len(ids), min(len(page), service.QUICK_N), (seed, q, got["q"]))
                    self.assertEqual(got["more"], len(page) > service.QUICK_N, (seed, q))
                self.assertLessEqual(set(ids), set(page), (seed, q, got["q"]))
                if not DAY_ALONE.search(q):          # (read as a day only: "12.03.") -- else nothing the page finds for what is typed is lost
                    self.assertLessEqual(set(page_finds(txs, q)), set(page), (seed, q, got["q"]))
                self.assertEqual(len(set(ids)), len(ids), (seed, q))

            self.typing_errors(seed, rnd, rows)

    def typing_errors(self, seed, rnd, rows):
        """A word of the rows mistyped: taken for one of theirs (or the start of one)."""
        if rows.n:
            count, meant = rows.words()[0], lambda w: "" if rows.has(w) else rows.near(w)
            for w in rnd.sample(sorted(count), min(20, len(count))):
                if len(w) < 5 or not w.isascii():
                    continue
                i = rnd.randrange(1, len(w) - 1)
                wrong = rnd.choice([w[:i] + w[i + 1:], w[:i] + w[i + 1] + w[i] + w[i + 2:], w[:i] + "x" + w[i + 1:], w[:i] + "x" + w[i:]])
                got = meant(wrong)
                if got:
                    self.assertTrue(any(x.startswith(got) for x in count), (seed, w, wrong, got))
                else:
                    self.assertTrue(any(wrong in t for t in (rows.names.all, rows.rest.all)), (seed, w, wrong))          # (only where it stands as typed)


class Fast(unittest.TestCase):
    def test_a_line_of_signs_ends_in_time(self):
        """What nearly every row could fit, each looked at by many signs: ended after QUICK_TIME, the page's list offered instead."""
        app = app_of(make(random.Random(3), 30000, 900))
        service.quick_again(app, "", "")
        with mock.patch.object(service, "QUICK_TIME", 0.02):
            for q in ("^".join("abcdefghijklmnop"), " ".join([">1", "<1"] * 30), "-a zzzq|-e"):
                t0 = time.perf_counter()
                got = service.quick_find(app, q)
                self.assertLess(time.perf_counter() - t0, 1.5, q)
                self.assertTrue(got["more"], q)

    def test_a_hundred_thousand(self):
        """100,000 transactions of ten years: each letter typed is answered in under 50 ms (the median of the searches -- a busy
        machine now and then takes longer for one)."""
        rnd = random.Random(7)
        txs = make(rnd, 100000, 3650)
        app = app_of(txs, [receipt(i, "Rechnung_%d.pdf" % i, txs[i * 20]) for i in range(5000)])
        service.quick_again(app, "", "")          # (what the window asks for as it opens)
        took = {}
        for q in ("re", "rew", "rewe", "rewe markt", "stadtwerke nordheim", "1.200", "1200,50", "17,31", "12.03.2024", "rewe 2025", "12.03.", ">1999", "nirgends da", "stadtwreke", "rechnung_4711", "leben", "kd 4711"):
            best = []
            for _ in range(3):
                t0 = time.perf_counter()
                service.quick_find(app, q)
                best.append(time.perf_counter() - t0)
            took[q] = min(best) * 1000
        line = sorted(took.values())
        self.assertLess(line[len(line) // 2], 50, took)
        self.assertLess(line[-1], 250, took)


class Program(unittest.TestCase):
    def test_a_word_never_reaches_into_the_next_row(self):
        R = service.SearchRec
        rows = quick_find.Rows([R(name="ab", purpose="cd"), R(name="ef", purpose="gh")])
        for w in ("bc", "de", "be", "dg"):
            self.assertEqual(rows.find(service.search_compile([("word", (w, True))]), lambda r: True, ALL, ALL, 9), [], w)


if __name__ == "__main__":
    unittest.main()
