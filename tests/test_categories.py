"""Categories: MoneyMoney is the only truth; Kontor's assignments only wait to be written there, learned patterns are only
suggestions, and rules are proposed in MoneyMoney's syntax. All names and amounts are made up."""
import html
import json
import os
import random
import re
import shutil
import subprocess
import sys
import unittest
from collections import Counter
from datetime import date, timedelta
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))
import program  # noqa: E402

import categorize as C            # noqa: E402
import fixtures as F              # noqa: E402
from model import Account, Ledger, Tx   # noqa: E402
from suggestion_worlds import SHARES, World   # noqa: E402


def ledger(rows):
    """rows: (id, name, purpose, amount, category, counter iban)"""
    acc = {"giro": Account(uuid="giro", name="Giro", type="Giro", group=False, indentation=0, balance=0.0, currency="EUR", iban="DE11")}
    d0 = date(2026, 1, 1)
    return Ledger(acc, [Tx(id=i, account_uuid="giro", booking_date=d0 + timedelta(days=i), value_date=None, amount=a, currency="EUR",
                           name=n, purpose=p, category_path=c.replace(" / ", "\\"), counter_iban=ib)
                        for i, n, p, a, c, ib in rows])


class Truth(unittest.TestCase):
    def test_moneymoney_counts_then_what_waits(self):
        L = ledger([(1, "Shop", "", -5.0, "Haushalt", ""), (2, "Shop", "", -6.0, "", ""), (3, "Shop", "", -7.0, "Unkategorisiert", ""),
                    (4, "Shop", "", -9.0, "Haushalt", "")])
        C.set_standard([{"name": "Unkategorisiert", "path": "Unkategorisiert", "default": True}, {"name": "Haushalt", "path": "Haushalt"}])
        try:
            d = C.empty()
            C.set_waiting(d, [2, 4], "Garten")
            got = {t.id: C.effective(d, t) for t in L.txs}
            self.assertEqual(got[1], ("Haushalt", "moneymoney"))
            self.assertEqual(got[2], ("Garten", "waiting"))
            self.assertEqual(got[3], ("", ""))                          # MoneyMoney's default category counts as none
            self.assertEqual(got[4], ("Haushalt", "moneymoney"))        # what waits never beats MoneyMoney
            self.assertEqual([g["ids"] for g in C.open_items(d, L, {})["groups"]], [[3]])
            C.set_waiting(d, [2], "")
            self.assertEqual(list(d["assignment"]), ["4"])
        finally:
            C.STANDARD = set()

    def test_what_waits_knows_its_transaction(self):
        """An assignment waits for the transaction you saw -- account, day, amount to the cent, name: MoneyMoney's number alone is
        not the transaction -- and for its category by MoneyMoney's id. Only transactions Kontor holds are set waiting."""
        L = ledger([(1, "Shop", "", -5.0, "", ""), (2, "Laden", "", -6.05, "", "")])
        by_id = {t.id: t for t in L.txs}
        d = C.empty()
        self.assertEqual(sorted(d), ["assignment", "conflicts", "learned_at", "rules", "version"])
        self.assertEqual(C.set_waiting(d, [1, 2, 99], "Garten", by_id=by_id, cat_id="u-g"), 2)           # 99: no such transaction
        self.assertTrue(all(z.pop("time") for z in d["assignment"].values()))         # when you assigned (shown under Eingetragen)
        self.assertEqual(d["assignment"], {"1": {"k": "Garten", "p": 1, "t": ["giro", "2026-01-02", -500, "Shop"], "u": "u-g"},
                                           "2": {"k": "Garten", "p": 1, "t": ["giro", "2026-01-03", -605, "Laden"], "u": "u-g"}})
        self.assertEqual(C.set_waiting(d, [2], "Haushalt", only_empty=True, by_id=by_id), 1)
        self.assertTrue(d["assignment"]["2"].pop("time"))
        self.assertEqual(d["assignment"]["2"], {"k": "Haushalt", "p": 1, "e": 1, "t": ["giro", "2026-01-03", -605, "Laden"]})
        t = by_id[1]
        same = C.tx_sig(t)
        for field, value in (("amount", -5.01), ("name", "Shop GmbH"), ("booking_date", date(2026, 1, 3)), ("account_uuid", "depot")):
            other = Tx(**dict(t.__dict__, **{field: value}))
            self.assertNotEqual(C.tx_sig(other), same, field)
        self.assertEqual(C.tx_sig(Tx(**dict(t.__dict__, purpose="anderer Text", category_path="Garten"))), same)       # (what MoneyMoney or you may change)
        self.assertEqual(C.set_waiting(d, [1, 99], ""), 2)                # taking back what waits needs no transaction
        self.assertEqual(list(d["assignment"]), ["2"])

    def test_what_waits_counts_only_over_what_moneymoney_showed(self):
        """A change that waits for MoneyMoney counts in Kontor at once -- as long as MoneyMoney (as last read) still shows what it
        showed when you decided, or already shows yours. Shows it another category by then (set by hand there), MoneyMoney's
        counts (the conflict is the writer's to note). Taken back to none: counts as none; the category you replaced, followed
        by its id like yours."""
        L = ledger([(1, "Shop", "", -5.0, "Lebensmittel", ""), (2, "Laden", "", -6.05, "", ""), (3, "Kiosk", "", -2.0, "", "")])
        by_id = {t.id: t for t in L.txs}
        d = C.empty()
        C.set_waiting(d, [1], "Restaurant", by_id=by_id, cat_id="u-r", expect={1: "Lebensmittel"}, expect_ids={"Lebensmittel": "u-l"})
        C.set_waiting(d, [2], "Garten", by_id=by_id, expect={2: ""})
        z1, z2 = d["assignment"]["1"], d["assignment"]["2"]
        self.assertEqual((C.expected(z1), z1["ou"], C.target(z1), C.expected(z2), C.target(z2)), ("Lebensmittel", "u-l", "Restaurant", "", "Garten"))
        self.assertEqual((C.effective(d, by_id[1]), C.effective(d, by_id[2])), (("Restaurant", "waiting"), ("Garten", "waiting")))
        self.assertTrue(C.pending(z1, by_id[1]) and C.pending(z2, by_id[2]))
        self.assertFalse(C.pending(None, by_id[3]) or C.pending({"k": "X", "p": 1}, None))            # (nothing waits / no transaction)
        # MoneyMoney shows another one by now: MoneyMoney's counts, nothing of yours
        other = Tx(**dict(by_id[1].__dict__, category_path="Haushalt"))
        self.assertFalse(C.pending(z1, other)); self.assertEqual(C.effective(d, other)[0], "Haushalt")
        # ... or yours already (set there by hand, or written): nothing waits to be written
        mine = Tx(**dict(by_id[2].__dict__, category_path="Garten"))
        self.assertFalse(C.pending(z2, mine)); self.assertEqual(C.effective(d, mine)[0], "Garten")
        # taken back to none (MoneyMoney's default): counts as none while it waits
        C.STANDARD = {"Unkategorisiert"}
        try:
            C.set_waiting(d, [1], "Unkategorisiert", by_id=by_id, expect={1: "Lebensmittel"}, undo=True)
            z1 = d["assignment"]["1"]
            self.assertEqual((C.target(z1), z1["undo"], C.effective(d, by_id[1])), ("", 1, ("", "")))
        finally:
            C.STANDARD = set()
        # renamed in MoneyMoney while it waits: both followed by their ids
        C.set_waiting(d, [1], "Restaurant", by_id=by_id, cat_id="u-r", expect={1: "Lebensmittel"}, expect_ids={"Lebensmittel": "u-l"})
        self.assertTrue(C.follow_renamed(d, {"u-r": "Essen / Restaurant", "u-l": "Essen / Lebensmittel"}))
        z1 = d["assignment"]["1"]
        self.assertEqual((z1["k"], C.expected(z1)), ("Essen / Restaurant", "Essen / Lebensmittel"))

    def test_only_bank_accounts_and_never_kontors_own_bookings(self):
        L = ledger([(1, "Bank", "Zinsen · #kontor-zins-2026-01", -50.0, "", ""), (2, "Shop", "", -6.0, "", "")])
        self.assertEqual([g["ids"] for g in C.open_items(C.empty(), L, {})["groups"]], [[2]])
        self.assertEqual(C.open_items(C.empty(), L, {}, banks={"elsewhere"})["open"], 0)
        self.assertEqual(C.stats(C.empty(), L, banks={"giro"})["total"], {"without": 1})

    def test_old_file_starts_empty(self):
        class Store:
            def load(self, name, default):
                return {"baum": [{"path": "X"}], "assignment": {"1": {"k": "X", "q": "manual"}}, "rules": [{"source": "manual"}],
                        "verwendung": {"Wohnen / Miete": "zusammen"}}
        self.assertEqual(C.load(Store()), C.empty())

    def test_mixed_group_suggests_per_transaction(self):
        iban = "DE02100100100006820101"
        L = ledger([(1, "Verwaltung", "Miete Wohnung", -900.0, "Wohnen / Miete", iban), (2, "Verwaltung", "Miete Wohnung", -900.0, "Wohnen / Miete", iban),
                    (3, "Verwaltung", "Nebenkosten Abrechnung", -100.0, "Wohnen / Nebenkosten", iban),
                    (4, "Verwaltung", "Nebenkosten Abrechnung", -120.0, "Wohnen / Nebenkosten", iban),
                    (5, "Verwaltung", "Miete Wohnung", -900.0, "", iban), (6, "Verwaltung", "Nebenkosten Abrechnung", -90.0, "", iban)])
        d = C.empty(); C.learn(d, L)
        g = C.open_items(d, L, {})["groups"][0]
        self.assertIsNone(g["proposal"])                                   # they differ: no suggestion for the whole group
        self.assertEqual(g["proposals"], {"5": "Wohnen / Miete", "6": "Wohnen / Nebenkosten"})
        self.assertEqual({u["id"]: u["proposal"] for u in g["transactions"]}, {5: "Wohnen / Miete", 6: "Wohnen / Nebenkosten"})

    def test_group_lists_its_transactions(self):
        L = ledger([(1, "Versand", "Buch", -20.0, "", ""), (2, "Versand", "Kabel", -9.0, "", "")])
        g = C.open_items(C.empty(), L, {})["groups"][0]
        self.assertEqual([u["id"] for u in g["transactions"]], [2, 1]); self.assertEqual(g["accounts"], ["Giro"])

    def test_learned_patterns_only_suggest(self):
        L = ledger([(1, "Baumarkt", "", -5.0, "Haushalt", ""), (2, "Baumarkt", "", -6.0, "Haushalt", ""), (3, "Baumarkt", "", -7.0, "", "")])
        d = C.empty()
        C.learn(d, L)
        C.apply_to_ledger(d, L)
        self.assertEqual(L.txs[2].category_path, "")                          # not assigned by itself
        off = C.open_items(d, L, {})
        self.assertEqual([(g["name"], g["proposal"], g["ids"]) for g in off["groups"]], [("Baumarkt", "Haushalt", [3])])


class Conflicts(unittest.TestCase):
    """Yours waited, MoneyMoney got another by hand meanwhile: kept until you choose -- open only while MoneyMoney does not show
    yours and the transaction is read; a new assignment of yours ends it; the newest CONFLICTS_MAX."""

    def test_open_and_ended(self):
        L = ledger([(1, "Shop", "", -5.0, "Garten", ""), (2, "Shop", "", -6.0, "Haushalt", ""), (3, "Shop", "", -7.0, "", "")])
        C.set_standard([{"name": "Unkategorisiert", "path": "Unkategorisiert", "default": True}])
        try:
            d = C.empty()
            by_id = {t.id: t for t in L.txs}
            for i in (1, 2, 3, 4):
                C.note_conflict(d, i, "Haushalt", "Garten", by_id.get(i), "u-h")
            self.assertEqual({k: d["conflicts"]["1"][k] for k in ("k", "mm", "t", "u")}, {"k": "Haushalt", "mm": "Garten", "t": ["giro", "2026-01-02", -500, "Shop"], "u": "u-h"})
            # 2: MoneyMoney shows yours now (solved there); 4: not read (gone); 3: none there now -- still yours to choose
            self.assertEqual(sorted(C.open_conflicts(d, L)), ["1", "3"])
            self.assertEqual(C.open_conflicts(d, None), {})
            # another transaction under the number by now (MoneyMoney's database restored): no conflict of yours -- your category
            # must never go there; one kept without its transaction (before this was kept) is none either
            other = ledger([(1, "Finanzamt", "", -4321.0, "Garten", ""), (3, "Shop", "", -7.01, "", "")])
            self.assertEqual(C.open_conflicts(d, other), {})
            bare = C.empty(); C.note_conflict(bare, 1, "Haushalt", "Garten")
            self.assertEqual((C.open_conflicts(bare, L), "t" in bare["conflicts"]["1"]), ({}, False))
            # your category renamed in MoneyMoney: the conflict and what waits follow it by its id -- also when another took its name
            C.set_waiting(d, [3], "Haushalt", by_id=by_id, cat_id="u-h")
            self.assertTrue(C.follow_renamed(d, {"u-h": "Haus / Halt", "u-new": "Haushalt"}))
            self.assertEqual((d["conflicts"]["1"]["k"], d["assignment"]["3"]["k"]), ("Haus / Halt", "Haus / Halt"))
            self.assertFalse(C.follow_renamed(d, {"u-h": "Haus / Halt"}))
            self.assertFalse(C.follow_renamed(d, {"u-other": "Woanders"}))             # the category gone: the path stays as it is
            d["assignment"].pop("3")
            self.assertTrue(C.follow_renamed(d, {"u-h": "Haushalt"}))
            C.set_waiting(d, [1], "Werkzeug", only_empty=True)          # not one from the assistant's card
            self.assertIn("1", d["conflicts"])
            C.set_waiting(d, [1], "Haushalt")                          # a new assignment of yours ends it
            self.assertNotIn("1", d["conflicts"])
            C.set_waiting(d, [3], "")
            self.assertNotIn("3", d["conflicts"])
        finally:
            C.set_standard([])

    def test_bounded_and_loaded(self):
        d = C.empty()
        orig = C.CONFLICTS_MAX
        C.CONFLICTS_MAX = 3
        try:
            for i in range(5):
                C.note_conflict(d, i, "A", "B")
                d["conflicts"][str(i)]["time"] = "2026-11-%02d 10:00" % (i + 1)
            C.note_conflict(d, 9, "A", "B")
            self.assertEqual(len(d["conflicts"]), 3); self.assertIn("9", d["conflicts"]); self.assertNotIn("0", d["conflicts"])
        finally:
            C.CONFLICTS_MAX = orig

        class Store:
            def load(self, name, default):
                return {"version": 3, "assignment": {}}
        self.assertEqual(C.load(Store())["conflicts"], {})                  # an older state: none


class Progress(unittest.TestCase):
    """How much is surely placed and how much the cash flow estimates -- under the page's filters, on the cent."""

    def test_counts_and_sums_on_the_cent(self):
        L = ledger([(1, "Shop", "", -100.10, "Haushalt", ""), (2, "Shop", "", -50.05, "", ""), (3, "Kiosk", "", -30.10, "", ""),
                    (4, "Kunde", "", 20.20, "", ""), (5, "Bank", "Zinsen · #kontor-zins-2026-01", -9.99, "", ""),
                    (6, "Ich", "", -500.0, "", "DE22")])         # to another account of the area: a transfer, no category needed
        L.accounts["tag"] = Account(uuid="tag", name="Tagesgeld", type="Giro", group=False, indentation=0, balance=0.0, currency="EUR", iban="DE22")
        d = C.empty(); C.set_waiting(d, [2], "Haushalt")
        off = C.open_items(d, L, {"giro": "a", "tag": "a"})
        self.assertEqual((off["assigned"], off["open"]), (2, 2))
        self.assertEqual((off["assigned_sum"], off["open_sum"]), (150.15, 50.30))
        groups = sum(g["count"] for g in off["groups"])
        self.assertEqual(groups, off["open"])                             # the list and the progress count the same

    def test_filters_apply_to_both_sides(self):
        L = ledger([(1, "Shop", "", -100.0, "Haushalt", ""), (2, "Shop", "", -5.0, "", ""), (3, "Shop", "", -40.0, "", "")])
        off = C.open_items(C.empty(), L, {}, max_betrag=-10)                    # expenses of 10 and more (the amount with its sign)
        self.assertEqual((off["assigned"], off["open"], off["assigned_sum"], off["open_sum"]), (1, 1, 100.0, 40.0))
        self.assertEqual(C.open_items(C.empty(), L, {}, min_betrag=10)["open"], 0)   # from 10: income only -- none here
        off = C.open_items(C.empty(), L, {}, period=(date(2026, 1, 3), None))   # booked on the 2nd, 3rd, 4th: the first left out
        self.assertEqual((off["assigned"], off["open"]), (0, 2))
        off = C.open_items(C.empty(), L, {}, period=(None, date(2026, 1, 3)))   # up to the 3rd, the day included: the last left out
        self.assertEqual((off["assigned"], off["open"], off["assigned_sum"], off["open_sum"]), (1, 1, 100.0, 5.0))
        off = C.open_items(C.empty(), L, {}, period=(date(2026, 1, 3), date(2026, 1, 3)))      # one day: from and to included
        self.assertEqual((off["assigned"], off["open"], [g["ids"] for g in off["groups"]]), (0, 1, [[2]]))
        self.assertEqual(C.open_items(C.empty(), L, {}, period=(None, None))["open"], 2)       # open on both sides: all
        st = C.stats(C.empty(), L, period=(date(2026, 1, 3), None))["total"]
        self.assertEqual((st.get("moneymoney", 0), st.get("without", 0)), (0, 2))               # the count follows the same period
        self.assertEqual(C.stats(C.empty(), L, period=(None, date(2026, 1, 2)))["total"], {"moneymoney": 1})
        off = C.open_items(C.empty(), L, {}, jahr=2025)
        self.assertEqual((off["assigned"], off["open"], off["assigned_sum"], off["open_sum"]), (0, 0, 0, 0))

    def test_amount_filter(self):
        """The amount with its sign from .. to (expenses below 0): both limits included to the cent, empty or not a number -- no
        limit, the wrong way round swapped; expenses: up to 0, income: from 0; the direction (the assistant, the overview) strict
        below 0 / 0 and more; the list and the progress follow alike."""
        b = C.amount_bound
        self.assertEqual([b(""), b(None), b("abc"), b("nan"), b("inf"), b("-inf"), b("  ")], [None] * 7)
        self.assertEqual([b("0"), b("-0"), b("50"), b("-50"), b("99,5"), b("-99,5"), b(12.25), b(-12.25)], [0.0, 0.0, 50.0, -50.0, 99.5, -99.5, 12.25, -12.25])
        self.assertEqual(str(b("-0")), "0.0")
        self.assertEqual([b("-1e308"), b("1e308"), b("-1e+300"), b(1e13)], [-C.AMOUNT_BOUND, C.AMOUNT_BOUND, -C.AMOUNT_BOUND, C.AMOUNT_BOUND])
        f = C.amount_fits
        self.assertEqual([f(a, None, b("-1e308")) for a in (-1e9, 0.0)], [False, False])          # beyond every amount: none
        self.assertEqual([f(a, b("-1e308"), b("1e308")) for a in (-1e9, 0.0, 99999999.99)], [True, True, True])   # every one
        self.assertTrue(f(-50.0) and f(0.0) and f(12.0))                                        # nothing set: all
        self.assertEqual([f(a, direction="out") for a in (-0.01, 0.0, 5.0)], [True, False, False])   # expenses: below 0
        self.assertEqual([f(a, direction="in") for a in (-0.01, 0.0, 5.0)], [False, True, True])     # income: 0 and more
        self.assertEqual([f(a, None, 0.0) for a in (-500.0, -0.01, 0.0, 0.01)], [True, True, True, False])   # up to 0: expenses (and 0)
        self.assertEqual([f(a, 0.0) for a in (-0.01, 0.0, 0.01, 9e9)], [False, True, True, True])            # from 0: income
        self.assertEqual([f(a, 10.0, 20.0) for a in (-15.0, 9.99, 10.0, 15.0, 20.0, 20.01)], [False, False, True, True, True, False])
        self.assertEqual([f(a, -20.0, -10.0) for a in (-20.01, -20.0, -15.0, -10.0, -9.99, 15.0)], [False, True, True, True, False, False])
        self.assertEqual([f(a, -10.0, -20.0) for a in (-20.01, -20.0, -10.0, -9.99)], [False, True, True, False])   # swapped
        self.assertEqual([f(a, -100.0, 50.0) for a in (-100.01, -100.0, 0.0, 50.0, 50.01)], [False, True, True, True, False])   # across 0
        self.assertEqual([f(a, -100.0) for a in (-100.01, -100.0, 0.0, 1e9)], [False, True, True, True])     # from -100: income too
        self.assertEqual([f(a, None, 200.0) for a in (-1e9, 200.0, 200.01)], [True, True, False])            # up to 200: expenses too
        self.assertEqual([f(a, 0.0, 0.0) for a in (-0.01, 0.0, 0.01)], [False, True, False])                 # 0 .. 0: only zero
        self.assertTrue(f(0.1 + 0.2, 0.3, 0.3) and f(-(0.1 + 0.2), -0.3, -0.3))                  # to the cent, not to the last bit
        self.assertFalse(f(-15.0, -20.0, -10.0, "in"))
        self.assertFalse(f(0.0, None, 0.0, "out"))                                               # the direction stays strict
        L = ledger([(1, "Shop", "", -100.0, "Haushalt", ""), (2, "Shop", "", -5.0, "", ""), (3, "Shop", "", -40.0, "", ""),
                    (4, "Kunde", "", 300.0, "", ""), (5, "Kunde", "", 40.0, "Umsatz", "")])
        off = C.open_items(C.empty(), L, {}, max_betrag=50)
        self.assertEqual((off["assigned"], off["open"], off["assigned_sum"], off["open_sum"]), (2, 2, 140.0, 45.0))
        off = C.open_items(C.empty(), L, {}, min_betrag=0)                                       # income
        self.assertEqual((off["assigned"], off["open"], [g["ids"] for g in off["groups"]]), (1, 1, [[4]]))
        off = C.open_items(C.empty(), L, {}, direction="in")
        self.assertEqual((off["assigned"], off["open"], [g["ids"] for g in off["groups"]]), (1, 1, [[4]]))
        off = C.open_items(C.empty(), L, {}, max_betrag=0)                                       # expenses
        self.assertEqual((off["assigned"], off["open"], off["assigned_sum"], off["open_sum"]), (1, 2, 100.0, 45.0))
        off = C.open_items(C.empty(), L, {}, min_betrag=-100, max_betrag=-40)
        self.assertEqual((off["assigned"], off["open"], off["assigned_sum"], off["open_sum"]), (1, 1, 100.0, 40.0))
        off = C.open_items(C.empty(), L, {}, min_betrag=-5, max_betrag=-300)                    # the wrong way round: -300 .. -5
        self.assertEqual((off["assigned"], off["open"]), (1, 2))
        off = C.open_items(C.empty(), L, {}, min_betrag=-40, max_betrag=300)                    # across 0
        self.assertEqual((off["assigned"], off["open"]), (1, 3))
        self.assertEqual(C.open_items(C.empty(), L, {}, min_betrag=0, max_betrag=0)["open"], 0)
        self.assertEqual(C.open_items(C.empty(), L, {})["open"], 3)                             # nothing set: all

    def test_another_currency_counts_but_adds_no_amount(self):
        L = ledger([(1, "Shop", "", -100.0, "", "")])
        L.accounts["usd"] = Account(uuid="usd", name="USD", type="Giro", group=False, indentation=0, balance=0.0, currency="USD", iban="US11")
        L.txs.append(Tx(id=2, account_uuid="usd", booking_date=date(2026, 2, 1), value_date=None, amount=-70.0, currency="USD", name="Shop",
                        purpose="", category_path="Haushalt", counter_iban=""))
        off = C.open_items(C.empty(), L, {})
        self.assertEqual((off["assigned"], off["open"], off["assigned_sum"], off["open_sum"]), (1, 1, 0, 100.0))


def world(rows, accounts=("giro",)):
    """rows: (id, account, day, name, purpose, amount, category, counter iban) -- accounts made up, all in euros."""
    acc = {u: Account(uuid=u, name=u.capitalize(), type="Giro", group=False, indentation=0, balance=0.0, currency="EUR", iban="DE%02d" % i)
           for i, u in enumerate(accounts)}
    d0 = date(2026, 1, 1)
    return Ledger(acc, [Tx(id=i, account_uuid=a, booking_date=d0 + timedelta(days=day), value_date=None, amount=am, currency="EUR", name=n, purpose=p,
                           category_path=c.replace(" / ", "\\"), counter_iban=ib) for i, a, day, n, p, am, c, ib in rows])


def suggestions(L, area_of=None, **kw):
    """id -> (category, level, kinds of reasons) of every open transaction."""
    area_of = area_of if area_of is not None else {u: "1" for u in L.accounts}
    h = C.Hints(C.empty(), L, area_of, kw.pop("counter", None), kw.pop("assignable", None), kw.pop("transfer", None), kw.pop("is_transfer", None))
    off = C.open_items(C.empty(), L, area_of, hints=h, meaning=kw.pop("meaning", None))
    return {u["id"]: (u["proposal"], u["level"], [w["k"] for w in u["why"]]) for g in off["groups"] for u in g["transactions"]}, off


class Suggestions(unittest.TestCase):
    """Every open transaction gets Kontor's likeliest category and how sure it is: (k + 1) / (n + 2) for k of n comparable
    earlier cases -- from 80 % sure, from 60 % probable, below unsure (made-up names and amounts)."""

    def test_words_kept_follow_a_changed_text(self):
        """A transaction's words are kept from one state read to the next (the hints are made anew after each assignment and each
        read): the same id with another text has the other text's words -- the same suggestions as with nothing kept; what is
        kept grows no larger than the transactions read."""
        rows = [(1, "giro", 1, "Bäckerei Korn", "Brot", -4.5, "Lebensmittel", ""), (2, "giro", 2, "Bäckerei Korn", "Brot", -3.2, "Lebensmittel", ""),
                (3, "giro", 3, "Tankstelle Ost", "Benzin", -50.0, "Auto", ""), (4, "giro", 4, "Tankstelle Ost", "Diesel", -60.0, "Auto", ""),
                (5, "giro", 9, "Markt", "Brot Benzin", -12.0, "", "")]
        got, _ = suggestions(world(rows))
        self.assertEqual(C._all_words(world(rows).txs[4]), C.text_words("Markt") | C.text_words("Brot Benzin"))
        # the same ids, the texts swapped: the open one's words now say "Diesel"
        swapped = [(1, "giro", 1, "Tankstelle Ost", "Benzin", -4.5, "Auto", ""), (2, "giro", 2, "Tankstelle Ost", "Diesel", -3.2, "Auto", ""),
                   (3, "giro", 3, "Bäckerei Korn", "Brot", -50.0, "Lebensmittel", ""), (4, "giro", 4, "Bäckerei Korn", "Brot", -60.0, "Lebensmittel", ""),
                   (5, "giro", 9, "Markt", "Diesel", -12.0, "", "")]
        warm, _ = suggestions(world(swapped))
        self.assertEqual(C._all_words(world(swapped).txs[4]), C.text_words("Markt") | C.text_words("Diesel"))
        C._TX_WORDS.clear()
        cold, _ = suggestions(world(swapped))
        self.assertEqual(warm, cold)
        self.assertEqual(warm[5][0], "Auto")
        C._TX_WORDS.update({i: ("x", "y", "z", frozenset()) for i in range(100, 2200)})
        suggestions(world(swapped))
        self.assertLessEqual(set(C._TX_WORDS), {1, 2, 3, 4, 5})

    def test_chance_and_levels(self):
        self.assertEqual((C.chance(1, 1), C.chance(3, 3), C.chance(9, 10), C.chance(0, 0)), (2 / 3, 0.8, 10 / 12, 0.5))
        self.assertEqual([C.level_of(p) for p in (0.8, 0.7999, 0.6, 0.5999)], ["high", "medium", "medium", "low"])

    def test_the_counterpartys_past_decides_how_sure(self):
        rows = [(1, "giro", 1, "Bäckerei Korn", "Brot", -4.5, "Lebensmittel", ""), (2, "giro", 2, "Bäckerei Korn", "Brot", -3.2, "Lebensmittel", ""),
                (3, "giro", 3, "Bäckerei Korn", "Brot", -5.1, "Lebensmittel", ""), (4, "giro", 9, "Bäckerei Korn", "Kuchen", -12.0, "", ""),
                (5, "giro", 1, "Kiosk Eck", "Zeitung", -2.0, "Freizeit", ""), (6, "giro", 9, "Kiosk Eck", "Zeitung", -2.5, "", ""),
                (7, "giro", 1, "Laden Mitte", "Einkauf", -9.0, "Haushalt", ""), (8, "giro", 2, "Laden Mitte", "Einkauf", -8.0, "Freizeit", ""),
                (9, "giro", 9, "Laden Mitte", "Einkauf", -7.0, "", "")]
        got, off = suggestions(world(rows))
        self.assertEqual(got[4], ("Lebensmittel", "high", ["party", "known"]))      # 3 of 3: 80 % (and a bakery sells food)
        self.assertEqual(got[6], ("Freizeit", "medium", ["party"]))             # 1 of 1: 67 %
        self.assertEqual(got[9][1], "low")                                      # 1 of 2: 50 %
        self.assertEqual(sum(off["levels"].values()), off["groups_total"])

    def test_by_amount_or_by_a_word_where_its_categories_part(self):
        iban = "DE02100100100006820101"
        rows = [(1, "giro", 1, "Verwaltung", "Miete Wohnung", -900.0, "Wohnen / Miete", iban), (2, "giro", 2, "Verwaltung", "Miete Wohnung", -900.0, "Wohnen / Miete", iban),
                (3, "giro", 3, "Verwaltung", "Nebenkosten Abrechnung", -100.0, "Wohnen / Nebenkosten", iban),
                (4, "giro", 4, "Verwaltung", "Nebenkosten Abrechnung", -120.0, "Wohnen / Nebenkosten", iban),
                (5, "giro", 9, "Verwaltung", "Zahlung", -900.0, "", iban), (6, "giro", 9, "Verwaltung", "Zahlung", -95.0, "", iban),
                (7, "giro", 9, "Verwaltung", "Nebenkosten 2025", -700.0, "", iban), (8, "giro", 9, "Verwaltung", "Zahlung", -500.0, "", iban)]
        got, off = suggestions(world(rows))
        chance = {u["id"]: u["chance"] for u in off["groups"][0]["transactions"]}
        self.assertEqual(got[5], ("Wohnen / Miete", "high", ["party_amount"]))            # exactly this amount: 2 of 2, its past half rent
        self.assertEqual(chance[5], round((2 + 0.5) / 3, 3))
        self.assertEqual(got[6], ("Wohnen / Nebenkosten", "high", ["party_below"]))       # below the split
        self.assertEqual(got[7][:2], ("Wohnen / Nebenkosten", "high")); self.assertIn("party_word", got[7][2])     # a word; 700 € lies between the sides
        self.assertEqual(got[8], ("Wohnen / Miete", "low", ["party"]))                    # like none of them: all of its past, 2 of 4
        g = off["groups"][0]
        self.assertIsNone(g["proposal"]); self.assertEqual(g["level"], "low")                   # they differ: per transaction

    def test_what_is_like_this_one_beats_the_counterpartys_share(self):
        """Twenty rents do not make a service charge statement rent: what is like this transaction counts first, the
        counterparty's whole past only as the prior (the reviewer's cases)."""
        iban = "DE02100100100006820101"
        rent = [(i, "giro", i, "Verwaltung", "Miete", -900.0, "Wohnen / Miete", iban) for i in range(1, 21)]
        rows = rent + [(30, "giro", 30, "Verwaltung", "Nebenkostenabrechnung", -150.0, "Wohnen / Nebenkosten", iban),
                       (31, "giro", 31, "Verwaltung", "Nebenkostenabrechnung", -300.0, "Wohnen / Nebenkosten", iban),
                       (40, "giro", 40, "Verwaltung", "Nebenkostenabrechnung", -220.0, "", iban)]
        got, _ = suggestions(world(rows))
        self.assertEqual(got[40][:2], ("Wohnen / Nebenkosten", "medium"))
        rows = rent[:9] + [(30, "giro", 30, "Verwaltung", "Nebenkosten", -100.0, "Wohnen / Nebenkosten", iban), (40, "giro", 40, "Verwaltung", "Zahlung", -100.0, "", iban)]
        got, _ = suggestions(world(rows))
        self.assertEqual(got[40], ("Wohnen / Nebenkosten", "low", ["party_amount"]))        # one like it: no more than a guess
        many = [(i, "giro", i % 900, "Verwaltung", "Miete", -900.0, "Wohnen / Miete", iban) for i in range(1, 451)]
        many += [(1000 + i, "giro", 500 + i, "Verwaltung", "NK", -100.0 - i, "Wohnen / Nebenkosten", iban) for i in range(50)]
        got, _ = suggestions(world(many + [(2000, "giro", 950, "Verwaltung", "Zahlung", -95.0, "", iban)]))
        self.assertEqual(got[2000][:2], ("Wohnen / Nebenkosten", "high"))                   # however many rents there are

    def test_amounts_compared_only_in_one_currency(self):
        iban = "DE02100100100006820101"
        rows = [(1, "usd", 1, "Shop", "Kauf", -50.0, "Reisen", iban), (2, "usd", 2, "Shop", "Kauf", -60.0, "Reisen", iban),
                (3, "giro", 3, "Shop", "Kauf", -500.0, "Technik", iban), (4, "giro", 4, "Shop", "Kauf", -600.0, "Technik", iban),
                (5, "giro", 9, "Shop", "Kauf", -55.0, "", iban)]
        L = world(rows, ("giro", "usd"))
        L.accounts["usd"].currency = "USD"
        got, _ = suggestions(L)
        self.assertNotIn("party_below", got[5][2])              # dollars below, euros above: no split in euros

    def test_a_split_by_amount_only_where_the_sides_lie_apart(self):
        """A shop for everything (Amazon, amounts of every size): three of six above 88 € in one category by chance is no
        split by amount -- its purchases above stay a guess (night of 3.18.163); a split counts from 1.5 times apart."""
        iban = "DE02100100100006820101"
        past = [(30.47, "Kleidung"), (74.2, "Medien"), (84.82, "Medien"), (91.98, "Haushalt"), (99.33, "Haushalt"), (121.23, "Haushalt")]
        rows = [(i + 1, "giro", i + 1, "AMAZON PAYMENTS", "Amazon.de", -a, c, iban) for i, (a, c) in enumerate(past)]
        got, _ = suggestions(world(rows + [(20, "giro", 20, "AMAZON PAYMENTS", "Amazon.de", -134.72, "", iban)]))
        self.assertEqual(got[20], ("Haushalt", "low", ["party"]))                 # its whole past: 3 of 6
        for top, split in ((90.0, True), (89.99, False)):                       # the smallest above 1.5 times the largest below, or not
            rows = [(1, "giro", 1, "Verwaltung", "Zahlung", -40.0, "Wohnen / Nebenkosten", iban), (2, "giro", 2, "Verwaltung", "Zahlung", -60.0, "Wohnen / Nebenkosten", iban),
                    (3, "giro", 3, "Verwaltung", "Zahlung", -top, "Wohnen / Miete", iban), (4, "giro", 4, "Verwaltung", "Zahlung", -95.0, "Wohnen / Miete", iban),
                    (5, "giro", 9, "Verwaltung", "Zahlung", -100.0, "", iban), (6, "giro", 9, "Verwaltung", "Zahlung", -45.0, "", iban)]
            got, _ = suggestions(world(rows))
            if split:
                self.assertEqual(got[5], ("Wohnen / Miete", "high", ["party_above"]), top)
                self.assertEqual(got[6], ("Wohnen / Nebenkosten", "high", ["party_below"]), top)
            else:
                self.assertEqual(got[5][1:], ("low", ["party"]), top)
                self.assertEqual(got[6][1:], ("low", ["party"]), top)

    def test_words_other_counterparties_had_count_once_each(self):
        rows = [(1, "giro", 1, "Huk Versicherung", "Beitrag", -50.0, "Versicherungen", "DE02100100100006820101"),
                (2, "giro", 2, "Allianz Versicherung", "Beitrag", -10.0, "Versicherungen", "DE02100100100006820102"),
                (3, "giro", 3, "Ergo Versicherung AG", "Beitrag", -22.0, "", "DE02100500000054540402")]
        rows += [(10 + i, "giro", 1 + i, "Markt Süd", "Danke für Ihren Einkauf", -20.0, "Lebensmittel", "") for i in range(30)]
        rows += [(50, "giro", 40, "Verein", "Danke für Ihre Spende", -20.0, "", "")]
        got, _ = suggestions(world(rows))
        self.assertEqual(got[3], ("Versicherungen", "high", ["word", "word", "known", "catname"]))      # two words of 2 of 2 counterparties, Ergo, the name
        self.assertNotIn("word", got[50][2])                     # one shop thirty times is one counterparty: not enough
        self.assertEqual(got[50][1], "low")

    def test_a_counter_booking_suggests_the_transfer_category(self):
        rows = [(1, "giro", 5, "", "Übertrag", -500.0, "", ""), (2, "tages", 6, "", "Übertrag", 500.0, "", ""),
                (3, "giro", 5, "", "Sparen", -300.0, "", ""), (4, "tages", 6, "", "Sparen", 300.0, "Umbuchung", ""),
                (5, "giro", 5, "Shop", "Kauf", -77.0, "", ""), (6, "tages", 20, "", "Gutschrift", 77.0, "", ""),       # 15 days apart: no
                (7, "giro", 5, "Shop", "Kauf", -66.0, "", ""), (8, "tages", 6, "Shop", "Erstattung", 66.0, "Haushalt", "")]      # its category says otherwise
        is_t = lambda p: p == "Umbuchung"
        got, _ = suggestions(world(rows, ("giro", "tages")), transfer="Umbuchung", is_transfer=is_t, counter={"giro", "tages"})
        self.assertEqual(got[1], ("Umbuchung", "medium", ["counter"]))                 # the only one, a day apart: 70 %
        self.assertEqual(got[3], ("Umbuchung", "high", ["counter_cat"]))               # the other side is a transfer: 85 %
        self.assertNotEqual(got[5][0], "Umbuchung"); self.assertNotEqual(got[7][0], "Umbuchung")
        got, _ = suggestions(world(rows, ("giro", "tages")), transfer=None, is_transfer=is_t)
        self.assertNotIn("counter", got[1][2])                                          # without a transfer category: none

    def test_no_counter_booking_where_the_money_went_to_someone_else(self):
        """Only the opposite amount is not enough (the reviewer's cases): paid to someone else's IBAN, two names that differ, no
        amount, another currency, or a booking the cash flow paired already -- no transfer."""
        is_t = lambda p: p == "Umbuchung"
        rows = [(1, "giro", 5, "Möbelhaus", "Sofa", -300.0, "", "DE02100100100006820101"), (2, "tages", 7, "", "Übertrag", 300.0, "Umbuchung", ""),
                (3, "giro", 5, "Max", "Rückzahlung", -50.0, "", ""), (4, "tages", 6, "Erika", "Geld", 50.0, "", ""),
                (5, "giro", 5, "", "Null", 0.0, "", ""), (6, "tages", 5, "", "Null", 0.0, "", ""),
                (7, "giro", 5, "", "Übertrag", -120.0, "", ""), (8, "usd", 5, "", "Übertrag", 120.0, "", ""),
                (9, "giro", 5, "", "Übertrag", -77.0, "", ""), (10, "tages", 5, "", "Übertrag", 77.0, "", "")]
        L = world(rows, ("giro", "tages", "usd"))
        L.accounts["usd"].currency = "USD"
        L._paired = {"1": {10}}
        got, _ = suggestions(L, transfer="Umbuchung", is_transfer=is_t, counter={"giro", "tages", "usd"})
        for i in (1, 3, 5, 7, 9):
            self.assertNotIn("counter", got[i][2], i)
            self.assertNotIn("counter_cat", got[i][2], i)

    def test_money_to_or_from_paypal_finds_its_other_side_on_your_paypal_account(self):
        """Your PayPal account has no IBAN; your bank names PayPal's own (or its bank code, or its name), and PayPal names the bank
        ("Bank Account") -- the opposite amount on your PayPal account is the other side all the same (made-up IBANs and amounts)."""
        is_t = lambda p: p == "Umbuchung"
        pp_iban = "LU12751"                                     # (short, as the made-up IBANs here: PayPal's bank 751)
        rows = [(1, "pp", 5, "Bank Account", "4711 / Transfer", -321.47, "Umbuchung", ""),           # withdrawal, a transfer already
                (2, "giro", 5, "PayPal", "Instant Transfer", 321.47, "", pp_iban),                   # ... at the bank: names PayPal's IBAN
                (3, "giro", 8, "PayPal Europe", "Aufladung", -40.0, "", ""),                         # top-up: neither has a category
                (4, "pp", 8, "Bank Account", "Transfer", 40.0, "", ""),
                (5, "karte", 12, "PAYPAL *Musik", "", -9.99, "", ""),                                # a card pays PayPal
                (6, "pp", 12, "Credit Card", "", 9.99, "", "")]
        L = world(rows, ("giro", "karte", "pp"))
        L.accounts["pp"].iban, L.accounts["pp"].name = None, "PayPal"
        L.accounts["karte"].iban = None
        L.txs[1].counter_bic = "PPLXLUL2"
        got, _ = suggestions(L, transfer="Umbuchung", is_transfer=is_t, counter={"giro", "karte", "pp"})
        self.assertEqual(got[2], ("Umbuchung", "high", ["counter_cat"]))                   # the case that had none: 85 %
        for i in (3, 4, 5, 6):                                                              # the other ways round, neither categorised
            self.assertEqual((got[i][0], got[i][2][0]), ("Umbuchung", "counter"), i)
        # PayPal's IBAN alone (no name, no bank code) is enough as well; without a PayPal account of yours it stays someone else's
        L.txs[1].name, L.txs[1].counter_bic = "", ""
        got, _ = suggestions(L, transfer="Umbuchung", is_transfer=is_t, counter={"giro", "karte", "pp"})
        self.assertEqual(got[2], ("Umbuchung", "high", ["counter_cat"]))
        L.accounts["pp"].name = "Wallet"
        got, _ = suggestions(L, transfer="Umbuchung", is_transfer=is_t, counter={"giro", "karte", "pp"})
        self.assertNotIn("counter_cat", got[2][2]); self.assertNotIn("counter", got[2][2])
        L.accounts["pp"].bank_code = "PPLXLULL"                                               # ... its bank code says PayPal
        got, _ = suggestions(L, transfer="Umbuchung", is_transfer=is_t, counter={"giro", "karte", "pp"})
        self.assertEqual(got[2], ("Umbuchung", "high", ["counter_cat"]))

    def test_no_paypal_transfer_where_paypal_is_not_the_other_side(self):
        """Only the bank's booking that names PayPal pairs with your PayPal account: someone else's IBAN on either side, another
        account than PayPal, an expense on PayPal, too far apart, another currency -- no transfer; a purchase on PayPal of the same
        amount next to the withdrawal: the closer one (as close: both possible, only 60 %)."""
        is_t = lambda p: p == "Umbuchung"
        pp_iban = "LU12751"                                     # (short, as the made-up IBANs here: PayPal's bank 751)
        rows = [(1, "giro", 5, "Möbelhaus", "Sofa", 250.0, "", "DE02100100100006820101"), (2, "pp", 5, "Bank Account", "", -250.0, "", ""),
                (3, "giro", 5, "PayPal", "", 60.0, "", pp_iban), (4, "tages", 5, "", "Übertrag", -60.0, "", ""),       # not PayPal: no
                (5, "giro", 5, "PayPal", "", 70.0, "", pp_iban), (6, "pp", 5, "Shop", "Kauf", -70.0, "Haushalt", ""),
                (7, "giro", 5, "PayPal", "", 80.0, "", pp_iban), (8, "pp", 12, "Bank Account", "", -80.0, "", ""),
                (9, "giro", 5, "PayPal", "", 90.0, "", pp_iban), (10, "pp", 5, "Erika", "Geld", -90.0, "", "DE02100100100006820102"),
                (11, "giro", 5, "PayPal", "", 55.0, "", pp_iban), (12, "pp", 5, "Bank Account", "", -55.0, "", ""),
                (13, "pp", 7, "Shop", "Kauf", -55.0, "", ""),                                    # two days further: not the other side
                (14, "giro", 9, "PayPal", "", 45.0, "", pp_iban), (15, "pp", 9, "Bank Account", "", -45.0, "", ""),
                (16, "pp", 9, "Kiosk", "Kauf", -45.0, "", ""),                                    # as close: both possible
                (17, "giro", 15, "PayPal", "", 35.0, "", pp_iban), (18, "pp", 15, "Bank Account", "", -35.0, "Umbuchung", ""),
                (19, "pp", 15, "Shop", "Kauf", -35.0, "", "")]                                   # as close, the other one a transfer
        L = world(rows, ("giro", "tages", "pp", "usd"))
        L.accounts["pp"].iban, L.accounts["pp"].name = None, "PayPal"
        got, _ = suggestions(L, transfer="Umbuchung", is_transfer=is_t, counter={"giro", "tages", "pp"})
        for i in (1, 2, 3, 4, 5, 7, 8, 9, 10, 13, 19):
            self.assertNotIn("counter", got[i][2], i); self.assertNotIn("counter_cat", got[i][2], i)
        self.assertEqual((got[12][0], got[12][2][0]), ("Umbuchung", "counter"))
        self.assertEqual((got[15][0], got[16][0]), ("Umbuchung", "Umbuchung"))
        self.assertEqual(got[17], ("Umbuchung", "high", ["counter_cat"]))
        _, off = suggestions(L, transfer="Umbuchung", is_transfer=is_t, counter={"giro", "tages", "pp"})
        chance = {u["id"]: u["chance"] for g in off["groups"] for u in g["transactions"]}
        self.assertEqual(chance[16], 0.6)                                                     # the only one, on the day -- else 70 %
        L.accounts["pp"].currency = "USD"                                                     # PayPal in dollars: not the euros at the bank
        got, _ = suggestions(L, transfer="Umbuchung", is_transfer=is_t, counter={"giro", "tages", "pp"})
        self.assertNotIn("counter", got[12][2]); self.assertNotIn("counter_cat", got[17][2])

    def test_the_other_side_an_account_of_yours(self):
        acc = world([], ("giro", "firma"))
        acc.accounts["firma"].iban = "DE02500105170137075030"
        L = Ledger(acc.accounts, [Tx(id=1, account_uuid="giro", booking_date=date(2026, 3, 1), value_date=None, amount=-1000.0, currency="EUR",
                                     name="Firma", purpose="Einlage", category_path="", counter_iban="DE02500105170137075030")])
        got, _ = suggestions(L, {"giro": "1", "firma": "2"}, transfer="Umbuchung", is_transfer=lambda p: p == "Umbuchung")
        self.assertEqual(got[1], ("Umbuchung", "medium", ["own_account"]))

    def test_a_word_of_a_categorys_name_and_else_the_most_common(self):
        rows = [(1, "giro", 1, "Markt", "Einkauf", -20.0, "Lebensmittel", ""), (2, "giro", 2, "Markt", "Einkauf", -25.0, "Lebensmittel", ""),
                (3, "giro", 3, "Arbeitgeber", "Lohn", 2000.0, "Einkommen / Gehalt", ""),
                (4, "giro", 9, "Stadtwerke Nord", "Abschlag Strom", -80.0, "", ""), (5, "giro", 9, "Max Muster", "Danke", -30.0, "", ""),
                (6, "giro", 9, "Erika Muster", "Danke", 30.0, "", ""), (7, "giro", 9, "Versorger Nord", "Abschlag Strom", -70.0, "", "")]
        cats = {"Lebensmittel", "Einkommen / Gehalt", "Wohnen / Strom und Gas"}
        got, _ = suggestions(world(rows), assignable=cats)
        self.assertEqual(got[4], ("Wohnen / Strom und Gas", "medium", ["known", "catname"]))      # Stadtwerke and the name: two words
        self.assertEqual(got[7], ("Wohnen / Strom und Gas", "low", ["catname"]))                  # only the name
        self.assertEqual(got[5], ("Lebensmittel", "low", ["common_out"]))              # a guess, and says so
        self.assertEqual(got[6], ("Einkommen / Gehalt", "low", ["common_in"]))          # by direction
        got, off = suggestions(world([(1, "giro", 1, "Max Muster", "Danke", -30.0, "", "")]))
        self.assertEqual(got[1], (None, None, [])); self.assertEqual(off["groups"][0]["level"], "low")      # nothing known at all

    def test_only_categories_that_exist_in_moneymoney(self):
        rows = [(1, "giro", 1, "Laden", "Kauf", -5.0, "Alt / Weg", ""), (2, "giro", 2, "Laden", "Kauf", -6.0, "Alt / Weg", ""),
                (3, "giro", 3, "Laden", "Kauf", -7.0, "", "")]
        got, _ = suggestions(world(rows), assignable={"Haushalt"})
        self.assertNotEqual(got[3][0], "Alt / Weg")

    def test_a_reason_for_another_category_makes_it_less_sure(self):
        rows = [(i, "giro", i, "Laden", "Kauf", -40.0 - i, "Haushalt", "") for i in range(1, 4)]
        rows += [(9, "giro", 20, "Laden", "Kauf", -55.0, "", ""), (10, "tages", 21, "", "Eingang", 55.0, "", "")]
        got, _ = suggestions(world(rows, ("giro", "tages")), transfer="Umbuchung", is_transfer=lambda p: p == "Umbuchung", counter={"giro", "tages"})
        self.assertEqual(got[9], ("Haushalt", "medium", ["party", "also"]))             # 80 % less half of 70 − 40

    def test_two_kinds_of_reasons_add_up(self):
        h = [("party", "A", 0.75, {"k": "party"}), ("word", "A", 0.675, {"k": "word"}), ("common", "A", 0.3, {"k": "common_out"})]
        got = C.combine(h)                                       # 2 of 2 and a word 2 of 2 counterparties: sure together
        self.assertAlmostEqual(got["chance"], round(0.75 + 0.5 * 0.25 * 0.675, 3))
        self.assertEqual((got["level"], [w["k"] for w in got["why"]]), ("high", ["party", "word"]))       # the most common one is no evidence
        self.assertEqual(C.combine([("common", "B", 0.9, {"k": "common_out"})])["chance"], C.GUESS)      # alone: a guess, whatever its share
        self.assertIsNone(C.combine([]))

    def test_this_area_first(self):
        rows = [(1, "privat", 1, "Tankstelle", "Benzin", -60.0, "Mobilität", ""), (2, "privat", 2, "Tankstelle", "Benzin", -50.0, "Mobilität", ""),
                (3, "firma", 3, "Tankstelle", "Benzin", -70.0, "Firma / Fahrzeuge", ""), (4, "firma", 9, "Tankstelle", "Benzin", -65.0, "", ""),
                (5, "privat", 9, "Tankstelle", "Benzin", -55.0, "", "")]
        got, _ = suggestions(world(rows, ("privat", "firma")), {"privat": "1", "firma": "2"})
        self.assertEqual((got[4][0], got[5][0]), ("Firma / Fahrzeuge", "Mobilität"))

    def test_every_reason_and_level_has_its_text(self):
        """The page shows each reason as kzw_<kind> and each level as kz_lv_<level> (with their tooltip and filter): German and English."""
        import json
        import re
        here = os.path.join(os.path.dirname(__file__), "..")
        txt = open(os.path.join(here, "web", "i18n.js"), encoding="utf-8").read()
        cat = json.loads(txt[txt.index("{"):txt.rindex("}") + 1])
        src = open(program.path("categorize.py"), encoding="utf-8").read()
        kinds = {"party", "party_amount", "party_below", "party_above", "party_word", "party_reverse", "word", "meaning", "counter",
                 "counter_cat", "own_account", "catname", "known", "common_out", "common_in", "also"}
        self.assertLessEqual(set(re.findall(r'"k": "(\w+)"', src)) | set(re.findall(r'\(\d, "(party_\w+)"', src)), kinds)
        keys = ["kzw_" + k for k in kinds] + [p + lv for lv in C.LEVELS for p in ("kz_lv_", "kz_lv_tip_", "kz_f_", "kz_stufe_leer_")]
        for k in keys + ["kzk_" + c for c in C.KNOWN]:      # (what a known word stands for: its name in the reason)
            self.assertEqual(len(cat.get(k) or []), 2, k)

    def test_never_assigned_by_itself(self):
        rows = [(i, "giro", i, "Bäcker", "Brot", -3.0, "Lebensmittel", "") for i in range(1, 6)] + [(9, "giro", 9, "Bäcker", "Brot", -3.0, "", "")]
        L = world(rows)
        d = C.empty()
        got, _ = suggestions(L)
        self.assertEqual(got[9][:2], ("Lebensmittel", "high"))
        C.apply_to_ledger(d, L)
        self.assertEqual((L.txs[-1].category_path, d["assignment"]), ("", {}))


class Doubts(unittest.TestCase):
    """Categories that make no sense to Kontor: leaving the transaction out, Kontor would suggest another at least 60 % likely
    and everything comparable gives the one it has under 10 % -- what Kontor gives some chance is never doubted (made up)."""

    def doubted(self, rows, d=None, accounts=("giro",), **kw):
        L = world(rows, accounts)
        if "paired" in kw:
            L._paired = kw.pop("paired")
        d = d or C.empty()
        area_of = {u: "1" for u in L.accounts}
        h = C.Hints(d, L, area_of, None, None, kw.pop("transfer", None), kw.pop("is_transfer", None))
        got = C.doubts(d, L, area_of, h)
        return {u["id"]: (g["category"], u["proposal"], u["support"]) for g in got["groups"] for u in g["transactions"]}, got

    def test_the_users_example(self):
        """Kontor would say A (about 60 %) and knows it may be B (about 30 %): B is fine, C makes no sense."""
        a = [(i, "giro", i, "Laden", "Einkauf", -11.0 * i, "Lebensmittel", "") for i in range(1, 7)]
        b = [(10 + i, "giro", 10 + i, "Laden", "Einkauf", -5.0 - 12.0 * i, "Haushalt", "") for i in range(1, 4)]
        got, _ = self.doubted(a + b[:2] + [(20, "giro", 30, "Laden", "Einkauf", -47.0, "Haushalt", "")])
        self.assertNotIn(20, got)
        got, _ = self.doubted(a + b + [(20, "giro", 30, "Laden", "Einkauf", -47.0, "Kleidung", "")])
        self.assertEqual(got[20][:2], ("Kleidung", "Lebensmittel")); self.assertLess(got[20][2], C.DOUBT_LOW)
        self.assertEqual(set(got), {20})                       # the others fit

    def test_one_odd_one_among_twenty(self):
        rows = [(i, "giro", i, "Markt Süd", "Einkauf", -20.0 - i, "Lebensmittel", "") for i in range(1, 21)]
        got, res = self.doubted(rows + [(30, "giro", 30, "Markt Süd", "Einkauf", -33.0, "Restaurant", "")])
        self.assertEqual(got, {30: ("Restaurant", "Lebensmittel", round(0.5 / 21, 3))})
        g = res["groups"][0]
        self.assertEqual((g["proposal"], g["level"], res["count"], res["groups_total"]), ("Lebensmittel", "high", 1, 1))
        self.assertEqual(g["why"][0]["a"][:2], [20, 20])        # counted without it

    def test_the_same_amount_once_says_nothing(self):
        rows = [(i, "giro", i, "Markt Süd", "Einkauf", -20.0 - i, "Lebensmittel", "") for i in range(1, 21)]
        got, _ = self.doubted(rows + [(30, "giro", 30, "Markt Süd", "Einkauf", -33.0, "Restaurant", "")])        # 33 € was Lebensmittel once
        self.assertIn(30, got)

    def test_too_little_to_say(self):
        rows = [(i, "giro", i, "Kiosk", "Zeitung", -2.0 - i, "Freizeit", "") for i in range(1, 4)]
        got, _ = self.doubted(rows + [(9, "giro", 9, "Kiosk", "Zeitung", -3.5, "Bildung", "")])
        self.assertEqual(got, {})                               # none of 3: about 12 %, not under 10 %

    def test_two_of_twentyfive_are_no_outliers(self):
        rows = [(i, "giro", i, "Markt", "Einkauf", -20.0 - i, "Lebensmittel", "") for i in range(1, 21)]
        rows += [(30 + i, "giro", 30 + i, "Markt", "Einkauf", -40.0 - i, "Restaurant", "") for i in range(3)]
        got, _ = self.doubted(rows)
        self.assertEqual(got, {})                               # two others of 22: about 11 %

    def test_by_the_words_of_other_counterparties(self):
        rows = [(i, "giro", i, "Versicherung %s" % n, "Beitrag", -10.0 * i, "Versicherungen", "")
                for i, n in enumerate(("Nord", "Süd", "West", "Ost", "Mitte", "Rhein"), start=1)]
        rows += [(20 + i, "giro", 20 + i, "Markt", "Einkauf", -5.0 - i, "Lebensmittel", "") for i in range(5)]
        got, _ = self.doubted(rows + [(40, "giro", 40, "Ergo Versicherung", "Beitrag Monat", -30.0, "Lebensmittel", "")])
        self.assertEqual(got[40][:2], ("Lebensmittel", "Versicherungen"))
        got, _ = self.doubted(rows + [(40, "giro", 40, "Ergo Versicherung", "Monat", -30.0, "Lebensmittel", "")])
        self.assertEqual(got, {})                               # one word alone: never sure, so never a doubt (since 3.18.91)

    def test_the_name_of_the_category_or_a_counter_booking_speaks_for_it(self):
        rows = [(i, "giro", i, "Tankhof", "Einkauf", -50.0 - i, "Lebensmittel", "") for i in range(1, 11)]
        got, _ = self.doubted(rows + [(20, "giro", 20, "Tankhof", "Benzin", -61.0, "Mobilität / Benzin", "")])
        self.assertEqual(got, {})                               # "Benzin" is in the category's name
        rows2 = rows + [(20, "giro", 20, "Tankhof", "Übertrag", -61.0, "Umbuchung", ""), (21, "tages", 21, "", "Übertrag", 61.0, "", "")]
        got, _ = self.doubted(rows2, accounts=("giro", "tages"), transfer="Umbuchung", is_transfer=lambda p: p == "Umbuchung")
        self.assertNotIn(20, got)                               # a transfer with its counter-booking

    def test_fine_as_is_until_the_category_changes(self):
        rows = [(i, "giro", i, "Markt Süd", "Einkauf", -20.0 - i, "Lebensmittel", "") for i in range(1, 21)]
        rows.append((30, "giro", 30, "Markt Süd", "Einkauf", -33.0, "Restaurant", ""))
        d = C.empty(); d["doubt_ok"] = {"30": "Restaurant"}
        self.assertEqual(self.doubted(rows, d)[0], {})
        d["doubt_ok"] = {"30": "Freizeit"}                       # said for another category than it has now
        self.assertIn(30, self.doubted(rows, d)[0])

    def test_never_a_transfer_the_cash_flow_paired(self):
        rows = [(i, "giro", i, "Bank", "Einkauf", -20.0 - i, "Lebensmittel", "") for i in range(1, 21)]
        rows.append((30, "giro", 30, "Bank", "Einkauf", -33.0, "Umbuchung", ""))
        got, _ = self.doubted(rows, paired={"1": {30}}, is_transfer=lambda p: p == "Umbuchung")
        self.assertEqual(got, {})
        got, _ = self.doubted(rows, is_transfer=lambda p: p == "Umbuchung")
        self.assertIn(30, got)                                  # unpaired: as odd as any other

    def test_which_are_transfers_in_a_few_letters(self):
        """transfers_sig: the same bookings -- in any order -- the same letters; one more or another one, others (the report and
        the list under Kategorisieren name them so: the page asks for the list anew only once they differ)."""
        a = C.transfers_sig({3, 10, 200})
        self.assertEqual(a, C.transfers_sig({200, 3, 10})); self.assertEqual(len(a), 12)
        self.assertNotEqual(a, C.transfers_sig({3, 10, 200, 7})); self.assertNotEqual(a, C.transfers_sig({3, 10, 201}))
        self.assertNotEqual(C.transfers_sig({12}), C.transfers_sig({1, 2}))          # (the numbers stay apart)
        self.assertEqual(C.transfers_sig(set()), C.transfers_sig(set()))

    def test_as_if_it_had_no_category(self):
        """What Kontor would suggest for it without its category decides (the reviewer's cases): the only one in its area or its
        direction falls back to the rest, any word others had speaks for its category, a word of others alone needs a sure one."""
        rows = [(i, "eins", i, "Stadtwerke", "Abschlag", -50.0 - i, "Nebenkosten", "") for i in range(1, 11)]
        rows += [(20 + i, "eins", 20 + i, "Versorger %s" % n, "Abschlag Strom", -40.0 - i, "Strom", "") for i, n in enumerate("ABCDEF")]
        rows.append((40, "zwei", 40, "Stadtwerke", "Abschlag Strom", -55.0, "Nebenkosten", ""))
        L = world(rows, ("eins", "zwei"))
        h = C.Hints(C.empty(), L, {"eins": "1", "zwei": "2"})
        self.assertIsNone(C.doubt_of(h, L.txs[-1], "Nebenkosten"))            # its counterparty's past in the other area: Nebenkosten
        shop = [(i, "giro", i, "Laden Nord", "Einkauf", -20.0 - i, "Lebensmittel", "") for i in range(1, 21)]
        got, _ = self.doubted(shop + [(50, "giro", 50, "Laden Nord", "Gutschrift", 7.5, "Lebensmittel", "")])
        self.assertNotIn(50, got)                                               # the first refund: its purchases in the other direction
        market = [(i, "giro", i, "Markt %s" % n, "Einkauf", -5.0 - i, "Lebensmittel", "") for i, n in enumerate("ABCDEF", start=1)]
        market += [(10, "giro", 10, "Apotheke Süd", "Rezept", -9.0, "Gesundheit", ""), (11, "giro", 11, "Apotheke West", "Rezept", -8.0, "Gesundheit", "")]
        got, _ = self.doubted(market + [(20, "giro", 20, "Apotheke am Markt", "Rezept", -12.0, "Gesundheit", "")])
        self.assertNotIn(20, got)                                               # "Apotheke" speaks for it, whatever "Markt" says
        refunds = [(30 + i, "giro", 30 + i, nm, "Gutschrift", 100.0 + i, "Erstattungen", "") for i, nm in enumerate(("Kasse Eins", "Kasse Zwei", "Amt Drei", "Firma Vier"))]
        got, _ = self.doubted(refunds + [(40, "giro", 40, "Arbeit Fünf", "Gutschrift", 2000.0, "Gehalt", "")])
        self.assertNotIn(40, got)                                               # only a common word of others, Kontor not sure: no doubt

    def test_words_of_others_do_not_excuse_a_counterpartys_outlier(self):
        rows = []
        for n, shop in enumerate(("Bäckerei Sonnenkorn", "Metzgerei Eiche")):
            rows += [(100 * n + i, "giro", i, shop, "Einkauf", -4.0 - i, "Lebensmittel", "") for i in range(1, 9)]
            rows.append((100 * n + 50, "giro", 50, shop, "Einkauf", -6.5, "Wohnen / Miete", ""))
        got, _ = self.doubted(rows)
        self.assertEqual(sorted(got), [50, 150])                # the other's stray "Einkauf" says nothing for this one

    def test_one_suggestion_per_group(self):
        rows = [(i, "giro", i, "Hausverwaltung", "Miete", -900.0 - i, "Wohnen / Miete", "") for i in range(1, 11)]
        rows += [(20 + i, "giro", 20 + i, "Hausverwaltung", "Abrechnung", -40.0 - i, "Wohnen / Nebenkosten", "") for i in range(1, 11)]
        rows += [(40, "giro", 40, "Hausverwaltung", "Miete", -905.5, "Lebensmittel", ""), (41, "giro", 41, "Hausverwaltung", "Abrechnung", -44.5, "Lebensmittel", "")]
        _, res = self.doubted(rows)
        self.assertEqual(sorted((g["ids"], g["proposal"]) for g in res["groups"]), [([40], "Wohnen / Miete"), ([41], "Wohnen / Nebenkosten")])

    def test_grouped_only_where_iban_and_name_are_alike(self):
        """A payment service books for many under one IBAN (a cinema and a bistro through the same card terminal): never one
        group by the IBAN alone -- the name tells them apart; the same name with the same IBAN is one."""
        pay = "DE02500105170137075030"
        rows = [(i, "giro", i, "Pizzeria %s" % n, "Kartenzahlung", -20.0 - i, "Restaurant", pay) for i, n in enumerate("ABCDEFGHIJKLMNOPQRST", start=1)]
        rows += [(40, "giro", 40, "Kino Lux", "Kartenzahlung", -25.5, "Freizeit", pay), (41, "giro", 41, "Bistro Nord", "Kartenzahlung", -31.5, "Freizeit", pay)]
        got, res = self.doubted(rows)
        self.assertEqual(sorted(got), [40, 41])
        self.assertEqual(sorted((g["ids"], g["name"]) for g in res["groups"]), [([40], "Kino Lux"), ([41], "Bistro Nord")])
        shop = [(i, "giro", i, "Markt Süd", "Einkauf", -20.0 - i, "Lebensmittel", "DE02500105170137075031") for i in range(1, 31)]
        odd = [(50, "giro", 50, "Markt Süd", "Einkauf", -33.0, "Restaurant", "DE02500105170137075031"),
               (51, "giro", 51, "MARKT SÜD", "Einkauf", -34.0, "Restaurant", "DE02500105170137075031")]
        got, res = self.doubted(shop + odd)
        self.assertEqual(sorted(got), [50, 51])
        self.assertEqual([g["ids"] for g in res["groups"]], [[50, 51]])        # the same IBAN and name (as Kontor reads names): one
        other = [(52, "giro", 52, "Markt Süd", "Einkauf", -35.0, "Restaurant", "")]
        got, res = self.doubted(shop + odd + other)
        self.assertEqual(sorted(g["ids"] for g in res["groups"]), [[50, 51], [52]])     # without the IBAN: not the same

    def test_changes_nothing(self):
        rows = [(i, "giro", i, "Markt", "Einkauf", -20.0 - i, "Lebensmittel", "") for i in range(1, 21)] + [(30, "giro", 30, "Markt", "Einkauf", -33.0, "Restaurant", "")]
        L = world(rows)
        d = C.empty()
        before = [(t.id, t.category_path) for t in L.txs]
        C.doubts(d, L, {"giro": "1"})
        self.assertEqual(([(t.id, t.category_path) for t in L.txs], d), (before, C.empty()))


class WordsOfOthers(unittest.TestCase):
    """The words other counterparties had, all of them together: a word speaks for a category where most of its counterparties
    have it, the more the rarer it is outside it among all counterparties (with a category or without) -- the town you live in
    and the bank's words never; counterparties without a category that had it make it say less; one word alone is never sure,
    whichever kinds of reasons name it; before anything is assigned, what a word is known for finds your category by its name
    (made-up names and amounts)."""

    def test_the_town_you_live_in_tells_nothing(self):
        """Three restaurants assigned, every card payment naming the town -- forty shops of it without a category: the town is
        no reason, and not once all forty have their categories either."""
        rest = [(i, "giro", i, "", "VISA Debit TRATTORIA %s MUSTERSTADT DE" % n, -30.0 - i, "Restaurants", "")
                for i, n in enumerate(("ROMA", "NAPOLI", "VENEZIA"), start=1)]
        shops = [(10 + i, "giro", 10 + i, "", "VISA Debit LADEN %s MUSTERSTADT DE" % "".join(chr(65 + (i * 7 + j) % 26) for j in range(5)), -9.0 - i,
                  ("Haushalt", "Kleidung", "Lebensmittel", "Freizeit", "Sport", "Bücher", "Technik", "Garten")[i % 8], "") for i in range(40)]
        asked = (90, "giro", 90, "", "VISA Debit KIOSK ZENTRAL MUSTERSTADT DE", -4.0, "", "")
        for done in (False, True):
            got, _ = suggestions(world(rest + [r if done else r[:6] + ("",) + r[7:] for r in shops] + [asked]))
            self.assertNotIn("word", got[90][2], done)
            self.assertEqual(got[90][1], "low", done)

    def test_a_slip_of_a_counterparty_gives_no_vote(self):
        """Two restaurants, each four visits as dining and one as groceries (a slip), two grocers named Haas: a restaurant Haas
        is never sure groceries -- a counterparty's word votes only for its categories with at least half as many of its texts
        as its main one; a counterparty really split (three and two) still votes for both (night of 3.18.261)."""
        rows, i = [], 0
        for shop, cats in (("GRAF RISTORANTE", ["Essen gehen"] * 4 + ["Lebensmittel"]), ("RISTORANTE REITER", ["Essen gehen"] * 4 + ["Lebensmittel"]),
                           ("BIOLADEN HAAS", ["Lebensmittel"] * 3), ("OBST GEMUESE HAAS", ["Lebensmittel"] * 2),
                           ("KAUFHAUS ZENTRUM", ["Kleidung"] * 3 + ["Haushalt"] * 2), ("KAUFHAUS NORD", ["Haushalt"] * 2), ("SCHUHE SUED", ["Kleidung"] * 2)):
            for c in cats:
                i += 1
                rows.append((i, "giro", i, "", "VISA Debit %s MUSTERSTADT DE Kartennr. %d" % (shop, 1000 + 37 * i), -20.0 - i, c, ""))
        rows += [(40 + j, "giro", 40 + j, "Lieferant %s" % chr(65 + j), "Rechnung", -100.0, ("Versicherung", "Wohnen", "Freizeit", "Spenden")[j % 4], "")
                 for j in range(12)]
        asked = [(90, "giro", 90, "", "VISA Debit RISTORANTE HAAS MUSTERSTADT DE Kartennr. 9001", -35.0, "", ""),
                 (91, "giro", 91, "", "VISA Debit KAUFHAUS WEST MUSTERSTADT DE Kartennr. 9002", -45.0, "", "")]
        got, _ = suggestions(world(rows + asked))
        self.assertNotEqual(got[90][:2], ("Lebensmittel", "high"), got[90])
        self.assertNotEqual(got[90][0], "Lebensmittel", got[90])          # (Ristorante: two restaurants of dining, Haas: two grocers)
        self.assertEqual(got[91][0], "Haushalt", got[91])                 # (Kaufhaus: two counterparties of it in Haushalt, one in Kleidung)

    def test_the_town_most_shops_of_one_kind_name_is_no_reason(self):
        """Eight bakeries and three other shops name the town, twenty transfers do not: most counterparties with the town are
        bakeries -- still no reason, a word in many counterparties of all needs nearly all of them in one category."""
        rows = [(i, "giro", i, "", "BAECKEREI %s MUSTERSTADT" % "".join(chr(65 + (i * 5 + j) % 26) for j in range(4)), -4.0, "Lebensmittel", "")
                for i in range(8)]
        rows += [(20 + i, "giro", 20 + i, "", "%s MUSTERSTADT" % n, -30.0, c, "")
                 for i, (n, c) in enumerate((("SCHUHHAUS EINS", "Kleidung"), ("APOTHEKE ZWEI", "Gesundheit"), ("FRISEUR DREI", "Freizeit")))]
        rows += [(40 + i, "giro", 40 + i, "Firma %d" % i, "Rechnung %d" % i, -100.0, ("Versicherung", "Haushalt", "Freizeit", "Spenden")[i % 4], "")
                 for i in range(20)]
        got, off = suggestions(world(rows + [(90, "giro", 90, "", "KIOSK ZENTRAL MUSTERSTADT", -4.0, "", "")]))
        why = [w for g in off["groups"] for u in g["transactions"] if u["id"] == 90 for w in u["why"]]
        self.assertFalse([w for w in why if w["k"] == "word" and "MUSTERSTADT" in str(w["a"][2])], why)
        self.assertEqual(got[90][1], "low")

    def test_the_town_of_a_small_world_is_no_reason(self):
        """Fifty counterparties, the town in ten of them, half of those in one category: many all the same (a word counts as
        rare not as if among more counterparties than there are) -- no reason without nearly all in one (night of 3.18.97)."""
        home = ("RAUMAUSSTATTER POHL", "EISENWAREN KLEIN", "FARBEN MEYER", "TEPPICH HOFMANN", "LAMPEN WOLF", "BETTEN SCHUBERT")
        rows = [(i, "giro", i, "", "%s MUSTERSTADT" % n, -20.0 - i, "Haushalt", "") for i, n in enumerate(home)]
        rows += [(10 + i, "giro", 10 + i, "", "%s MUSTERSTADT" % n, -30.0, c, "")
                 for i, (n, c) in enumerate((("SCHUHHAUS EINS", "Kleidung"), ("APOTHEKE ZWEI", "Gesundheit"), ("FRISEUR DREI", "Freizeit"), ("KINO VIER", "Freizeit")))]
        rows += [(40 + i, "giro", 40 + i, "Lieferant %s%s" % (chr(65 + i // 6), chr(65 + i % 6)), "Rechnung", -100.0,
                  ("Versicherung", "Wohnen", "Freizeit", "Spenden")[i % 4], "") for i in range(40)]
        got, off = suggestions(world(rows + [(90, "giro", 90, "", "KIOSK ZENTRAL MUSTERSTADT", -4.0, "", "")]))
        why = [w for g in off["groups"] for u in g["transactions"] if u["id"] == 90 for w in u["why"]]
        self.assertFalse([w for w in why if w["k"] == "word" and "MUSTERSTADT" in str(w["a"][2])], why)
        self.assertEqual(got[90][1], "low")
        # ... and a word of only a few of them still tells: two shops of one kind, both in it
        rows += [(95, "giro", 95, "", "GARTENCENTER NORD MUSTERSTADT", -50.0, "Garten", ""), (96, "giro", 96, "", "GARTENCENTER SUED", -60.0, "Garten", "")]
        got, _ = suggestions(world(rows + [(97, "giro", 97, "", "GARTENCENTER WEST MUSTERSTADT", -40.0, "", "")]))
        self.assertEqual(got[97][:2], ("Garten", "low"))          # (one word: at most unsure)
        # ... in a world of ten to sixty counterparties too: a word of two to eight others, (nearly) all of them in one
        # category, is its reason -- "many" is never a handful
        for others in range(5, 54, 6):
            for shape in (("Hobby",) * 2, ("Hobby",) * 4 + ("Freizeit",), ("Hobby",) * 7 + ("Freizeit",)):
                rows = [(40 + i, "giro", 40 + i, "Lieferant %s%s" % (chr(65 + i // 6), chr(65 + i % 6)), "Rechnung", -100.0,
                         ("Versicherung", "Wohnen", "Freizeit", "Spenden", "Lebensmittel")[i % 5], "") for i in range(others)]
                rows += [(200 + j, "giro", 200 + j, "", "QUENTEL %s" % "NORD SUED OST MITTE HAFEN BERG TAL PARK".split()[j], -50.0, c, "") for j, c in enumerate(shape)]
                got, _ = suggestions(world(rows + [(97, "giro", 97, "", "QUENTEL WEST", -40.0, "", "")]))
                self.assertEqual(got[97][0], "Hobby", (others + len(shape) + 1, shape))

    def test_a_month_is_no_word_of_a_category(self):
        """Four rents paid in May by others -- a refund in May is no rent: the month counts as nothing."""
        rows = [(i, "giro", i, "Hausverwaltung %s" % n, "Miete Mai", -800.0, "Wohnen / Miete", "") for i, n in enumerate("ABCD", start=1)]
        rows += [(10 + i, "giro", 10 + i, "Laden %d" % i, "Kauf", -20.0, "Haushalt", "") for i in range(3)]
        got, _ = suggestions(world(rows + [(40, "giro", 40, "Versand Nord", "Erstattung Mai", -12.0, "", "")]))
        self.assertNotIn("word", got[40][2])
        self.assertEqual(got[40][1:], ("low", ["common_out"]))           # (only the most common: a guess)

    def test_a_word_that_tells_and_one_alone_is_never_sure(self):
        """Three climbing halls of your sport, two shops of all kinds: "Kletterhalle" speaks for Sport -- alone unsure; with
        a second word they all had, sure."""
        rows = [(i, "giro", i, "Kletterhalle %s" % n, "Eintritt", -12.0 - i, "Sport", "") for i, n in enumerate(("Nord", "Süd", "West"), start=1)]
        rows += [(10 + i, "giro", 10 + i, "Laden %s" % n, "Kauf", -20.0, c, "") for i, (n, c) in enumerate((("Eins", "Haushalt"), ("Zwei", "Kleidung")))]
        got, off = suggestions(world(rows + [(40, "giro", 40, "Kletterhalle Ost", "Tageskarte", -14.0, "", "")]), assignable={"Sport", "Haushalt", "Kleidung"})
        self.assertEqual(got[40][:2], ("Sport", "low"))
        self.assertIn("word", got[40][2])
        got, _ = suggestions(world(rows + [(40, "giro", 40, "Kletterhalle Ost", "Eintritt", -14.0, "", "")]), assignable={"Sport", "Haushalt", "Kleidung"})
        self.assertEqual(got[40][:2], ("Sport", "high"))        # Kletterhalle and Eintritt: two words, all three of Sport
        self.assertEqual(got[40][2][:2], ["word", "word"])

    def test_counterparties_without_a_category_make_a_word_say_less(self):
        rows = [(i, "giro", i, "Kiosk %s" % n, "Zeitung", -3.0, "Freizeit", "") for i, n in enumerate(("Eck", "Bahnhof", "Markt"), start=1)]
        rows += [(10 + i, "giro", 10 + i, "Laden %d" % i, "Kauf", -20.0, "Haushalt", "") for i in range(3)]
        asked = [(40, "giro", 40, "Kiosk Zentral", "Zeitung", -3.5, "", "")]
        open_ = [(50 + i, "giro", 50 + i, "Kiosk %s" % n, "Zeitung", -2.0, "", "") for i, n in enumerate("ABCDEFGHIJKLMNOPQRST")]
        _, alone = suggestions(world(rows + asked))
        _, among = suggestions(world(rows + asked + open_))
        chance = lambda off: next(u["chance"] for g in off["groups"] for u in g["transactions"] if u["id"] == 40)
        self.assertGreater(chance(alone), chance(among))         # 3 of 3 assigned, twenty more not: less sure
        self.assertGreaterEqual(C.level_of(chance(alone)), "high")

    def test_a_big_town_and_a_card_payments_words_are_no_reason(self):
        """Six shops of one kind in Stuttgart, each card payment "Kauf ... vielen Dank fuer Ihren Einkauf": where the card was
        used and how a terminal words it tell nothing of what was bought -- a kiosk there gets no reason from them (night of
        3.18.146: STUTTGART, then "Kauf", taken as one). A word of the shops' own still tells."""
        shops = ("MODE ANNA", "MODE BERT", "MODE CARL", "HUTE DORA", "MANTEL EMIL", "STRICK FRIDA")
        rows = [(i, "giro", i, "", "Kauf %s STUTTGART vielen Dank fuer Ihren Einkauf" % n, -40.0 - i, "Kleidung", "") for i, n in enumerate(shops)]
        rows += [(40 + i, "giro", 40 + i, "Lieferant %s%s" % (chr(65 + i // 6), chr(65 + i % 6)), "Rechnung", -100.0,
                  ("Versicherung", "Wohnen", "Freizeit", "Spenden")[i % 4], "") for i in range(20)]
        asked = (90, "giro", 90, "", "Kauf KIOSK ZENTRAL STUTTGART vielen Dank fuer Ihren Einkauf", -4.0, "", "")
        got, off = suggestions(world(rows + [asked]))
        why = [w for g in off["groups"] for u in g["transactions"] if u["id"] == 90 for w in u["why"]]
        self.assertFalse([w for w in why if w["k"] == "word"], why)
        self.assertNotEqual(got[90][:2], ("Kleidung", "sure"))
        # ... the shops' own word: "MODE" in three of them and the one asked -- a reason
        got, off = suggestions(world(rows + [(91, "giro", 91, "", "Kauf MODE ZENTRAL STUTTGART vielen Dank fuer Ihren Einkauf", -30.0, "", "")]))
        why = [w for g in off["groups"] for u in g["transactions"] if u["id"] == 91 for w in u["why"]]
        self.assertTrue([w for w in why if w["k"] == "word" and "MODE" in str(w["a"][2]).upper()], why)

    def test_one_word_named_by_several_kinds_is_one_reason(self):
        """Pharmacies of health: "Apotheke" is a word of others and known for health -- still one word, unsure; with the
        prescription the others had too, two."""
        rows = [(i, "giro", i, "Apotheke %s" % n, "Rezept", -10.0 - i, "Gesundheit", "") for i, n in enumerate(("am Dom", "Süd", "West", "Ost"), start=1)]
        rows += [(10 + i, "giro", 10 + i, "Laden %d" % i, "Kauf", -20.0, "Haushalt", "") for i in range(3)]
        got, _ = suggestions(world(rows + [(40, "giro", 40, "Apotheke Nord", "Kartenzahlung", -9.0, "", "")]))
        self.assertEqual(got[40][:2], ("Gesundheit", "low"))
        self.assertEqual(set(got[40][2]), {"word", "known"})
        got, _ = suggestions(world(rows + [(40, "giro", 40, "Apotheke Nord", "Rezept", -9.0, "", "")]))
        self.assertIn(got[40][1], ("medium", "high"))

    def test_known_before_anything_is_assigned(self):
        cats = {"Lebensmittel", "Mobilität / Tanken", "Gesundheit", "Einkommen / Gehalt", "Spenden", "Freizeit"}
        rows = [(1, "giro", 1, "REWE Markt GmbH", "Kartenzahlung", -23.0, "", ""), (2, "giro", 2, "ARAL Station 1234", "Kartenzahlung", -61.0, "", ""),
                (3, "giro", 3, "Stadtapotheke Mitte", "Kartenzahlung", -8.0, "", ""), (4, "giro", 4, "Firma Nord GmbH", "Lohn Mai", 2400.0, "", ""),
                (5, "giro", 5, "REWE Markt GmbH", "Erstattung Pfand", 3.0, "", ""), (6, "giro", 6, "Kasse Nord", "Lohn zurück", -50.0, "", ""),
                (7, "giro", 7, "UNICEF", "Spende", -20.0, "", "")]
        got, _ = suggestions(world(rows), assignable=cats)
        self.assertEqual(got[1], ("Lebensmittel", "low", ["known"]))
        self.assertEqual(got[2], ("Mobilität / Tanken", "low", ["known"]))
        self.assertEqual(got[3], ("Gesundheit", "low", ["known"]))          # (a pharmacy within a longer word)
        self.assertEqual(got[4][:2], ("Einkommen / Gehalt", "low"))
        self.assertEqual(got[5][0], "Lebensmittel")                         # money back from a shop: its category, unsure
        self.assertNotEqual(got[6][0], "Einkommen / Gehalt")                # a salary word in a payment out: no salary
        self.assertEqual(got[7][:2], ("Spenden", "medium"))                 # UNICEF (known) and "Spende" (in the name): two words
        self.assertEqual(sorted(got[7][2]), ["catname", "known"])
        rows2 = [(1, "giro", 1, "Laden", "Kauf", 20.0, "Lebensmittel", ""), (2, "giro", 2, "Laden", "Kauf", 25.0, "Lebensmittel", ""),
                 (3, "giro", 3, "REWE Markt GmbH", "Kartenzahlung", -23.0, "", "")]
        got, _ = suggestions(world(rows2), assignable=cats)
        self.assertNotIn("known", got[3][2])                                # yours only ever money coming in: not for a payment

    def test_suggestions_in_many_worlds(self):
        """Hundreds of bookings as banks write them, each with the category it truly has (tests/suggestion_worlds.py), with
        nothing, a few, half or nearly all categorised: how often Kontor's suggestion is right, by its level -- and never
        the town or the bank's words as a reason."""
        tot = {sh: {} for sh in SHARES}
        for seed in range(12):
            for share in SHARES:
                w = World(seed, share)
                c = tot[share]
                for u in check_world(self, w, "seed %d %s" % (seed, share)):
                    lv = u["level"] or "none"
                    c[lv] = c.get(lv, 0) + 1
                    c[lv + "_ok"] = c.get(lv + "_ok", 0) + (u["proposal"] == w.truth[u["id"]])
        least = {"none": 0.7, "few": 0.75, "half": 0.75, "most": 0.85}
        for share, c in tot.items():
            n = sum(c.get(lv, 0) for lv in ("high", "medium", "low", "none"))
            right = sum(c.get(lv + "_ok", 0) for lv in ("high", "medium", "low"))
            self.assertGreaterEqual(right / n, least[share], (share, c))
        for lv, at in (("high", 0.93), ("medium", 0.8)):
            n = sum(c.get(lv, 0) for c in tot.values())
            self.assertGreaterEqual(sum(c.get(lv + "_ok", 0) for c in tot.values()) / max(1, n), at, (lv, tot))

    def test_a_past_without_one_is_the_past_read_anew(self):
        """What a counterparty's past says as if one of its bookings had no category is taken off what was counted once -- the
        same as counted anew without it, for every booking (check_pasts)."""
        for seed in range(30):
            check_pasts(self, seed)

    def test_random_suggestion_worlds(self):
        for seed in F.fuzz_seeds("Kategorisieren · Vorschläge"):
            with self.subTest(seed=seed), F.case(seed):
                w = World(seed)
                check_world(self, w, "seed %d (%s)" % (seed, w.describe()))
                check_pasts(self, seed)


def plain_past(hist, area, sign, cur):
    """What a counterparty's past says, counted from its bookings one by one (categorize.Hints._past, as it is defined)."""
    here = [s for s in hist if s[0] == area]
    hist = here or hist
    same = [s for s in hist if s[1] == sign]
    if not same:
        return {"reverse": C._top(s[3] for s in hist), "reverse_prior": Counter(s[3] for s in hist)} if hist else None
    prior = Counter(s[3] for s in same)
    out = {"n": len(same), "prior": prior, "mixed": len(prior) > 1, "amounts": {}, "words": {}, "stump": None}
    if out["mixed"]:
        mine = [s for s in same if s[5] == cur]
        for s in mine:
            out["amounts"].setdefault(s[2], Counter())[s[3]] += 1
        out["stump"] = plain_split(mine)
        words = {}
        for s in same:
            for w in (C.text_words(s[4].purpose) | C.text_words(s[4].booking_text)) - C.STOP:
                words.setdefault(w, Counter())[s[3]] += 1
        out["words"] = {w: c for w, c in words.items() if 2 <= sum(c.values()) < len(same)}
    return out


def plain_split(same):
    """Where its categories part by the size of the amount, every split tried (categorize._stump, as it is defined)."""
    xs = sorted(sorted(same, key=lambda s: (s[4].booking_date, s[4].id))[-C.STUMP_TEXTS:], key=lambda s: s[2])
    best = None
    for i in range(2, len(xs) - 1):
        if xs[i - 1][2] == xs[i][2]:
            continue
        (cl, kl), (cr, kr) = (min(Counter(s[3] for s in part).items(), key=lambda ck: (-ck[1], ck[0])) for part in (xs[:i], xs[i:]))
        if cl != cr and (best is None or kl + kr > best[0]):
            best = (kl + kr, i)
    if best is None or xs[best[1]][2] < C.STUMP_APART * xs[best[1] - 1][2]:
        return None
    i = best[1]
    return (xs[i - 1][2] + xs[i][2]) / 2, Counter(s[3] for s in xs[:i]), Counter(s[3] for s in xs[i:]), xs[i - 1][2], xs[i][2]


def check_pasts(test, seed):
    """A few counterparties with many categories, amounts of two sizes, two areas, two currencies, money both ways: for every
    booking, its counterparty's past with it and without it is the one counted anew (plain_past)."""
    rnd = random.Random("pasts %d" % seed)
    cats = ["Wohnen / Miete", "Wohnen / Nebenkosten", "Freizeit", "Haushalt"][:rnd.randrange(2, 5)]
    n = rnd.choice((3, 12, 40, 90))
    texts = ["Miete Mai", "Nebenkosten Abschlag", "Miete Garage", "Rechnung", "Nachzahlung Strom", ""]
    rows = []
    for i in range(1, n + 1):
        k = rnd.randrange(len(cats))
        amount = rnd.choice((900.0, 905.5, 950.0) if k == 0 and rnd.random() < 0.8 else (50.0, 60.0, 75.25, 900.0))
        rows.append((i, rnd.choice(("giro", "giro", "firma", "dollar")), rnd.randrange(40), rnd.choice(("Nordhaus", "Nordhaus", "Ostwerk", "")), rnd.choice(texts),
                     -amount if rnd.random() < 0.8 else amount, cats[k] if rnd.random() < 0.9 else "", rnd.choice(("", "DE02120300000000202051", "DE02100500000054540402"))))
    L = world(rows, ("giro", "firma", "dollar"))
    L.accounts["dollar"].currency = "USD"
    area_of = {"giro": "1", "firma": "2", "dollar": "1"}
    with mock.patch.object(C, "STUMP_TEXTS", rnd.choice((4, 9, 2000))):
        h = C.Hints(C.empty(), L, area_of)
        for t in L.txs:
            area, sign, cur = area_of[t.account_uuid], -1 if t.amount < 0 else 1, h.currency(t)
            words = {w for x in L.txs for w in C.text_words(x.purpose)}
            for without in (False, True):
                got = h._pasts(t, area, sign, without=without)
                keys = h._keys(t)
                test.assertEqual(len(got), len(keys))
                for (kind, key), p in zip(keys, got):
                    hist = (h.by_iban if kind == "iban" else h.by_name).get(key) or []
                    want = plain_past([s for s in hist if not (without and s[4].id == t.id)], area, sign, cur)
                    at = "seed %d, booking %d, %s, without it: %s" % (seed, t.id, kind, without)
                    if want is None or "reverse" in want:
                        test.assertEqual(p, want, at)
                        continue
                    test.assertEqual({k: p[k] for k in ("n", "prior", "mixed", "stump")}, {k: want[k] for k in ("n", "prior", "mixed", "stump")}, at)
                    for w in words:
                        test.assertEqual(p["words"].get(w), want["words"].get(w), "%s: %s" % (at, w))
                    for c in {abs(int(round(x.amount * 100))) for x in L.txs}:
                        test.assertEqual(p["amounts"].get(c), want["amounts"].get(c), "%s: %d" % (at, c))


def only_aside(w, u):
    """Is the suggestion the category of this counterparty's bookings that have one -- and did the world put aside every one of them?
    (Never of PayPal or Amazon: another shop each time.)"""
    taught = {t.id for t in w.ledger.txs if t.category_path and w.shop[t.id] == w.shop[u["id"]]}
    return bool(w.shop[u["id"]] and taught) and taught <= w.aside and u["proposal"] in {w.truth[i] for i in taught}


def one_past(w, u):
    """Does the suggestion follow all you ever categorised of an Amazon or PayPal, four bookings or more, all of one category, and nothing
    else? The world draws another purchase each time: that the next ones were none of it, no booking tells."""
    if w.shop[u["id"]] or not u["why"] or any(x["k"] != "party" for x in u["why"]):
        return False
    name = next(t.name for t in w.ledger.txs if t.id == u["id"])
    had = [t.category_path for t in w.ledger.txs if t.name == name and t.category_path]
    return len(had) >= 4 and set(had) == {u["proposal"]}


def check_world(test, w, at):
    """What holds in every world: a suggestion is one of your categories, its level fits its chance; never the town or the
    bank's words as a reason, nor a word most counterparties outside its category had; words only, and one word: unsure;
    nothing assigned: never sure; of the sure ones at most a few wrong, not counting the world's chance ones (a drugstore's
    food); the doubts work on it. The suggestions (each transaction's)."""
    area = {"giro": "1"}
    h = C.Hints(C.empty(), w.ledger, area, None, set(w.assignable))
    off = C.open_items(C.empty(), w.ledger, area, hints=h, limit=100000)
    out, wrong, sure = [], 0, 0
    for g in off["groups"]:
        for u in g["transactions"]:
            out.append(u)
            if u["proposal"] is None:
                continue
            test.assertIn(u["proposal"], w.assignable, at)
            test.assertTrue(0 <= u["chance"] <= 1, at)
            test.assertEqual(u["level"], C.level_of(u["chance"]), at)
            words = set()
            for why in u["why"]:
                if why["k"] in ("word", "party_word", "catname", "known"):
                    shown = why["a"][2] if why["k"] in ("word", "party_word") else why["a"][0]
                    folded = C.text_words(str(shown))
                    test.assertFalse(folded & w.noise, "%s: %s as a reason (%s)" % (at, shown, u["purpose"]))
                    words |= folded
                if why["k"] == "word":
                    for x in folded:
                        test.assertGreaterEqual(h.telling(x, why["a"][0]), C.WORDS_TELLS, "%s: %s" % (at, shown))
            if all(x["k"] in ("word", "catname", "known") for x in u["why"]) and len(words) < 2:
                test.assertEqual(u["level"], "low", "%s: one word, %s" % (at, u))
            if w.share == "none":
                test.assertNotEqual(u["level"], "high", at)
            if u["level"] == "high":
                sure += 1
                wrong += u["proposal"] != w.truth[u["id"]] and u["id"] not in w.aside and not only_aside(w, u) and not one_past(w, u)
    # (a booking the world put aside by chance -- a drugstore's food, World.aside -- no word can tell: wrong there is no fault
    # of the suggestion, and four of them among eight sure ones happen in a night's thousands of worlds; test_suggestions_in_
    # many_worlds holds how often the sure ones are right, those too; night of 3.18.97. Nor is one that follows all you ever
    # categorised of that counterparty, where the world put aside just those: both dentist's visits of nine that had a category
    # -- night of 3.18.298; nor one that follows four Amazon purchases, all "Shopping", where the world drew others for the rest -- 3.18.476)
    test.assertLessEqual(wrong, max(3, 0.3 * sure), at)
    d = C.doubts(C.empty(), w.ledger, area, h)
    for g in d["groups"]:
        for u in g["transactions"]:
            test.assertNotEqual(g["category"], u["proposal"], at)
    # the words kept per transaction from one state read to the next (categorize._TX_WORDS, _TXT) follow a text changed under
    # the same id: with every name and purpose moved on by one, the suggestions and the rules proposed are those made with nothing kept
    import dataclasses
    txs = w.ledger.txs
    moved = Ledger(w.ledger.accounts, [dataclasses.replace(t, name=txs[i - 1].name, purpose=txs[i - 1].purpose) for i, t in enumerate(txs)])
    written = {str(t.id): {"new": t.category_path} for t in txs if t.category_path}

    def made():
        hm = C.Hints(C.empty(), moved, area, None, set(w.assignable))
        return ([(u["id"], u["proposal"], u["level"], u["chance"]) for g in C.open_items(C.empty(), moved, area, hints=hm, limit=100000)["groups"]
                 for u in g["transactions"]], C.rule_proposals(C.empty(), moved, written))
    C.rule_proposals(C.empty(), w.ledger, written)          # (the words of the texts before kept)
    warm = made()
    C._TX_WORDS.clear(); C._TXT.clear()
    test.assertEqual(warm, made(), at)
    return out


class SuggestionsByMeaning(unittest.TestCase):
    """With the assistant's embeddings (made up here): the most alike other counterparties vote -- at most probable alone,
    never this counterparty itself, and nothing breaks without them."""

    def rows(self):
        return [(1, "giro", 1, "Streamo", "Abo", -9.99, "Freizeit / Abos", "DE02100100100006820101"),
                (2, "giro", 2, "Flimmer", "Abo", -12.99, "Freizeit / Abos", "DE02100100100006820102"),
                (3, "giro", 3, "Kinokette", "Monat", -7.99, "Freizeit / Abos", "DE02100500000054540402"),
                (4, "giro", 4, "Markt", "Einkauf", -40.0, "Lebensmittel", "DE02120300000000202051"),
                (5, "giro", 9, "Neuflix", "Monatlich", -8.99, "", "DE02300209000106531065")]

    def meaning(self, broken=False):
        vec = {1: [100, 0, 5], 2: [90, 10, 0], 3: [95, 5, 5], 4: [0, 100, 0], 5: [99, 3, 2]}

        def vectors(txs):
            if broken:
                raise OSError("unreadable")
            return {t.id: vec[t.id] for t in txs if t.id in vec}
        return C.Meaning(("model", len(vec)), vectors)

    def test_alike_counterparties_vote(self):
        got, _ = suggestions(world(self.rows()), meaning=self.meaning())
        self.assertEqual(got[5][0], "Freizeit / Abos")
        self.assertIn("meaning", got[5][2]); self.assertEqual(got[5][1], "medium")       # 3 of 3 alike × 0.8: 64 %
        got, _ = suggestions(world(self.rows()))
        self.assertNotIn("meaning", got[5][2])                                              # without them: the other hints only

    def test_counterparties_made_once_across_assignments(self):
        """A new state of your assignments makes the hints anew -- the counterparties' embeddings come from the cache."""
        vec = {1: [100, 0, 5], 2: [90, 10, 0], 3: [95, 5, 5], 4: [0, 100, 0], 5: [99, 3, 2]}
        calls, cache = [], {}
        m = C.Meaning(("model", 5), lambda txs: calls.append(sorted(t.id for t in txs)) or {t.id: vec[t.id] for t in txs if t.id in vec}, cache)
        L = world(self.rows())
        C.Hints(C.empty(), L, {"giro": "1"})._means(m)
        self.assertEqual(calls, [[1, 2, 3, 4]])
        d = C.empty(); C.set_waiting(d, [5], "Freizeit / Abos")                       # assigned: the hints anew
        C.Hints(d, L, {"giro": "1"})._means(m)
        self.assertEqual(calls[1:], [[5]])                                              # only the new one

    def test_unreadable_embeddings_leave_the_other_hints(self):
        got, _ = suggestions(world(self.rows()), meaning=self.meaning(broken=True))
        self.assertNotIn("meaning", got[5][2]); self.assertIsNotNone(got[5][0])

    def test_never_itself(self):
        rows = self.rows() + [(6, "giro", 5, "Neuflix", "Monatlich", -8.99, "Bildung", "DE02300209000106531065")]
        vec = {1: [100, 0, 5], 2: [90, 10, 0], 3: [95, 5, 5], 4: [0, 100, 0], 5: [99, 3, 2], 6: [99, 3, 2]}
        m = C.Meaning(("model", 6), lambda txs: {t.id: vec[t.id] for t in txs if t.id in vec})
        L = world(rows)
        h = C.Hints(C.empty(), L, {"giro": "1"})
        means = h._means(m)
        hint = h._meaning_hint(L.txs[4], vec[5], "1", -1, C._own(L.txs[4]), means)
        self.assertEqual((hint[1], hint[3]["a"][:2]), ("Freizeit / Abos", [3, 3]))         # its own past ("Bildung") is not alike-voted


class Proposals(unittest.TestCase):
    def setUp(self):
        C._TXT.clear()

    def test_texts_kept_follow_a_changed_text(self):
        """The words of each transaction are kept from one proposal to the next (a state read makes every transaction anew,
        mostly with the same texts) -- a text changed under the same id is taken apart anew: the same proposals as with nothing
        kept. And what is kept grows no larger than the transactions read."""
        rows = [(1, "Baumarkt Nord 4711", "Kauf", -5.0, "Haushalt", ""), (2, "Baumarkt Nord 0815", "Kauf", -6.0, "Haushalt", ""),
                (3, "Baumarkt Nord 1234", "Kauf", -7.0, "", "")]
        written = {"1": {"new": "Haushalt"}, "2": {"new": "Haushalt"}}
        first = C.rule_proposals(C.empty(), ledger(rows), written)
        self.assertEqual([x["phrase"] for x in first], ['name:"Baumarkt Nord*"'])
        self.assertEqual(len(C._TXT), 3)
        # the same ids, other texts: a florist now -- nothing of the hardware store may stay
        other = [(i, n.replace("Baumarkt Nord", "Blumen Sued"), "Strauss", a, c, ib) for i, n, _, a, c, ib in rows]
        again = C.rule_proposals(C.empty(), ledger(other), written)
        C._TXT.clear()
        self.assertEqual(again, C.rule_proposals(C.empty(), ledger(other), written))
        self.assertEqual([x["phrase"] for x in again], ['name:"Blumen Sued*"'])
        # a state with far fewer transactions: the others are let go
        C._TXT.update({i: ("x", "y", "x", set()) for i in range(100, 2200)})
        C.rule_proposals(C.empty(), ledger(other), written)
        self.assertLessEqual(set(C._TXT), {1, 2, 3})

    def test_counterparty_assigned_twice(self):
        L = ledger([(1, "Baumarkt Nord 4711", "Kauf", -5.0, "Haushalt", ""), (2, "Baumarkt Nord 0815", "Kauf", -6.0, "Haushalt", ""),
                    (3, "Baumarkt Nord 1234", "Kauf", -7.0, "", "")])
        written = {"1": {"new": "Haushalt"}, "2": {"new": "Haushalt"}}
        p = C.rule_proposals(C.empty(), L, written)
        self.assertEqual([(x["category"], x["phrase"], x["yours"], x["hits"], x["open"]) for x in p],
                         [("Haushalt", 'name:"Baumarkt Nord*"', 2, 3, 1)])

    def test_iban_and_purpose_words_tell_categories_apart(self):
        # the landlord: rent and service charges from the same IBAN -- the purpose tells them apart
        iban = "DE02100100100006820101"
        L = ledger([(1, "Hausverwaltung", "Miete Januar", -900.0, "Wohnen / Miete", iban),
                    (2, "Hausverwaltung", "Miete Februar", -900.0, "Wohnen / Miete", iban),
                    (3, "Hausverwaltung", "Nebenkosten Abrechnung", -120.0, "Wohnen / Nebenkosten", iban)])
        written = {"1": {"new": "Wohnen / Miete"}, "2": {"new": "Wohnen / Miete"}}
        p = C.rule_proposals(C.empty(), L, written)
        self.assertEqual([x["phrase"] for x in p], ['remote_account:"%s" AND purpose:"miete"' % iban])

    def test_direction_when_words_do_not_help(self):
        L = ledger([(1, "Freund", "Danke", -50.0, "Geschenke", ""), (2, "Freund", "Danke", -60.0, "Geschenke", ""),
                    (3, "Freund", "Danke", 40.0, "Erstattung", "")])
        p = C.rule_proposals(C.empty(), L, {"1": {"new": "Geschenke"}, "2": {"new": "Geschenke"}})
        self.assertEqual([x["phrase"] for x in p], ['name:"Freund" AND amount<0'])

    def test_whole_words_like_moneymoney(self):
        # name:"Bar" does not catch "Sportbar" in MoneyMoney (only "Bar*" would) -- so it is no clash
        L = ledger([(1, "Bar", "", -5.0, "Essen", ""), (2, "Bar", "", -6.0, "Essen", ""), (3, "Sportbar", "", -7.0, "Freizeit", ""), (4, "Bar", "", -4.0, "", "")])
        p = C.rule_proposals(C.empty(), L, {"1": {"new": "Essen"}, "2": {"new": "Essen"}})
        self.assertEqual([(x["phrase"], x["hits"]) for x in p], [('name:"Bar"', 3)])

    def test_nothing_that_would_hit_another_category(self):
        L = ledger([(1, "Freund", "Danke", -50.0, "Geschenke", ""), (2, "Freund", "Danke", -60.0, "Geschenke", ""),
                    (3, "Freund", "Danke", -40.0, "Essen", "")])
        self.assertEqual(C.rule_proposals(C.empty(), L, {"1": {"new": "Geschenke"}, "2": {"new": "Geschenke"}}), [])

    def test_once_is_not_enough_and_done_or_existing_rules_hide_it(self):
        L = ledger([(1, "Kiosk", "", -2.0, "Essen", ""), (2, "Kiosk", "", -3.0, "Essen", ""), (3, "Kiosk", "", -4.0, "Essen", "")])
        self.assertEqual(C.rule_proposals(C.empty(), L, {"1": {"new": "Essen"}}), [])
        # assigned twice in Kontor, but the newest one MoneyMoney categorized by itself: the rule exists there already
        self.assertEqual(C.rule_proposals(C.empty(), L, {"1": {"new": "Essen"}, "2": {"new": "Essen"}}), [])
        L2 = ledger([(1, "Kiosk", "", -2.0, "Essen", ""), (2, "Kiosk", "", -3.0, "Essen", ""), (3, "Kiosk", "", -4.0, "", "")])
        p = C.rule_proposals(C.empty(), L2, {"1": {"new": "Essen"}, "2": {"new": "Essen"}})
        self.assertEqual(len(p), 1)
        d = C.empty(); d["rule_done"] = [p[0]["key"]]
        self.assertEqual(C.rule_proposals(d, L2, {"1": {"new": "Essen"}, "2": {"new": "Essen"}}), [])
        self.assertEqual(C.rule_proposals(C.empty(), L2, {"1": {"new": "Essen"}, "2": {"new": "Essen"}}, assignable={"Wohnen"}), [])


if __name__ == "__main__":
    unittest.main()


class SlashInNames(unittest.TestCase):
    """A slash within a category's name ('Strom/Gas') is part of the name, not another level; what was stored under its old
    key follows once (made-up categories)."""

    def test_keys(self):
        from model import norm_cat, legacy_cat
        self.assertEqual(norm_cat("Wohnen\\Strom/Gas"), "Wohnen / Strom/Gas")
        self.assertEqual(norm_cat("Wohnen › Strom/Gas"), "Wohnen / Strom/Gas")         # as the page shows it
        self.assertEqual(norm_cat("Wohnen / Miete"), "Wohnen / Miete")
        self.assertEqual(legacy_cat("Wohnen / Strom/Gas"), "Wohnen / Strom / Gas")

    def test_names_still_recognised(self):
        """Recognising a category by its words reads a slash as before too: transfer and position proposals stay the same."""
        import report
        check = report.transfer_check({"cashflow": {"transfer_categories": ["Umbuchung"]}})
        for p in ("Eigene Konten/Umbuchung", "Umbuchung/Sparen", "Finanzen\\Umbuchung"):
            self.assertTrue(check(p), p)
        self.assertFalse(check("Wohnen\\Strom/Gas"))
        self.assertEqual(report.recognised_position("Steuern / Erstattung/Nachzahlung", False), report.recognised_position("Steuern / Erstattung / Nachzahlung", False))

    def test_tax_setting_as_shown(self):
        import tax
        m = {"Versicherung › Haftpflicht": "Sonderausgaben"}
        self.assertEqual(tax._position_for("Versicherung / Haftpflicht", m), "Sonderausgaben")


class SeparatorsInNames(unittest.TestCase):
    """Kontor's own marks between levels -- " / " and "›" -- within a category's name in MoneyMoney, whatever the names: one
    category at its level under its name, as there (mm_bridge.as_read); what goes back to MoneyMoney carries the names as they
    are there; settings, rules and Kontor's entries made before follow (made-up categories)."""

    RAW = [{"uuid": "u1", "name": "Ausgaben", "indentation": 0, "group": True},
           {"uuid": "u2", "name": "Steuern / Abgaben / Bußgelder", "indentation": 1, "group": True},
           {"uuid": "u3", "name": "Grundsteuer", "indentation": 2},
           {"uuid": "u4", "name": "Zinsen / Gebühren", "indentation": 2},
           {"uuid": "u5", "name": "Haus › Garten", "indentation": 0, "group": True},
           {"uuid": "u6", "name": "Strom/Gas", "indentation": 1},
           {"uuid": "u7", "name": "Mobilität", "indentation": 0}]
    GRUND = "Ausgaben\\Steuern / Abgaben / Bußgelder\\Grundsteuer"                       # as MoneyMoney writes it
    KEY = "Ausgaben / Steuern ∕ Abgaben ∕ Bußgelder / Grundsteuer"                # as Kontor holds it

    def bridge(self, raw=None):
        import copy
        import plistlib
        from datetime import datetime
        import mm_bridge
        b = mm_bridge.Bridge(True)
        txs = [{"id": 1, "accountUuid": "giro", "bookingDate": datetime(2026, 3, 2, 12), "amount": -120.0, "currency": "EUR", "name": "Stadt",
                "category": "Grundsteuer", "categoryPath": self.GRUND},
               {"id": 2, "accountUuid": "giro", "bookingDate": datetime(2026, 3, 3, 12), "amount": -4.5, "currency": "EUR", "name": "Bank",
                "category": "Zinsen / Gebühren", "categoryPath": "Ausgaben\\Steuern / Abgaben / Bußgelder\\Zinsen / Gebühren"},
               {"id": 3, "accountUuid": "giro", "bookingDate": datetime(2026, 3, 4, 12), "amount": -60.0, "currency": "EUR", "name": "Werke",
                "category": "Strom/Gas", "categoryPath": "Haus › Garten\\Strom/Gas"}]
        answers = {"exportCategories": copy.deepcopy(raw or self.RAW), "exportTransactions": {"transactions": txs}}
        b._call = lambda method, args: plistlib.dumps(answers[method]).decode()
        return b

    def test_read_as_one_category_at_its_level(self):
        import mm_bridge
        import mm_categories
        from model import norm_cat, tx_from_export
        cats = mm_categories.with_paths(self.bridge().export_categories())
        for c, raw in zip(cats, self.RAW):
            parts = norm_cat(c["path"]).split(" / ")
            self.assertEqual((len(parts), parts[-1]), (raw["indentation"] + 1, c["name"]), c)
            self.assertEqual(mm_categories.mm_text(c, "name"), raw["name"])                  # MoneyMoney's own text stays with it
            self.assertEqual(mm_bridge.as_read(raw["name"]), c["name"])
        idx = mm_categories.index(cats)
        self.assertEqual(norm_cat(cats[2]["path"]), self.KEY)
        self.assertEqual((idx[self.KEY]["mm_path"], idx["Mobilität"]["mm_path"]), (self.GRUND, "Mobilität"))
        self.assertNotIn("Ausgaben / Steuern", idx)                                          # no level that is not there
        txs = tx_from_export(self.bridge().export_transactions(date(2026, 1, 1)))
        self.assertEqual([norm_cat(t.category_path) for t in txs],
                         [self.KEY, "Ausgaben / Steuern ∕ Abgaben ∕ Bußgelder / Zinsen ∕ Gebühren", "Haus ˃ Garten / Strom/Gas"])
        self.assertTrue(all(mm_categories.assignable(idx, norm_cat(t.category_path)) is None for t in txs))
        self.assertEqual(mm_categories.assignable(idx, "Ausgaben / Steuern ∕ Abgaben ∕ Bußgelder"), "folder")

    def test_sent_back_as_in_moneymoney(self):
        """What goes to MoneyMoney is always its own text -- a rule's booking, a booking by hand, an assignment --, never one
        turned back from how Kontor reads it: also a name that holds a look-alike itself goes exactly as it is there."""
        import core
        import mm_bridge
        import mm_categories
        from model import tx_from_export
        raw = self.RAW + [{"uuid": "", "name": "Teilen \u2215 Herrschen", "indentation": 0}, {"uuid": "", "name": "/ Rand /", "indentation": 0}]
        b = self.bridge(raw)
        cats = mm_categories.with_paths(b.export_categories())
        for setting in (self.KEY, self.GRUND, "Ausgaben \u203a Steuern / Abgaben / Bußgelder \u203a Grundsteuer", "Grundsteuer"):
            b.add_transaction("acc", date(2026, 3, 1), "Stadt", -120.0, category=mm_categories.booking_category(cats, setting))
        for setting in ("Teilen \u2215 Herrschen", "/ Rand /", "\u2215 Rand \u2215", "Zinsen / Gebühren", "Zinsen \u2215 Gebühren", "u6"):
            b.add_transaction("acc", date(2026, 3, 1), "Bank", -4.5, category=mm_categories.booking_category(cats, setting))
        self.assertEqual([w["args"]["category"] for w in b.written],
                         [self.GRUND, self.GRUND, self.GRUND, "Grundsteuer", "Teilen \u2215 Herrschen", "/ Rand /", "/ Rand /",
                          "Zinsen / Gebühren", "Zinsen / Gebühren", "u6"])
        # a booking by hand (typed as the page shows the path, or as MoneyMoney writes it): its path as MoneyMoney writes it
        acc = {"bar": Account(uuid="bar", name="Bargeld", type="Bargeld", group=False, indentation=0, balance=0.0, currency="EUR", iban="")}
        led = Ledger(acc, [])
        for typed in (self.KEY.replace(" / ", " \u203a "), self.GRUND, "Ausgaben \u203a Steuern / Abgaben / Bußgelder \u203a Grundsteuer"):
            got = core.by_hand_booking(led, {"account": "bar", "date": "2026-03-01", "amount": -1, "name": "x", "category": typed}, cats)
            self.assertEqual(got[-1], self.GRUND, typed)
        # an assignment (Kategorisieren): by the category's id -- without one, its path as MoneyMoney writes it
        idx = mm_categories.index(cats)
        for c in cats:
            idx[__import__("model").norm_cat(c["path"])]["uuid"] = ""
        txs = tx_from_export(self.bridge(raw).export_transactions(date(2026, 1, 1)))
        b2 = self.bridge(raw)
        res = mm_categories.write(b2, Ledger({"giro": Account(uuid="giro", name="Giro", type="Giro", group=False, indentation=0, balance=0.0,
                                                               currency="EUR", iban="DE11")}, txs),
                                  [{"id": 3, "new": "Ausgaben / Steuern \u2215 Abgaben \u2215 Bußgelder / Zinsen \u2215 Gebühren", "old": "Haus \u02c3 Garten / Strom/Gas",
                                    "overwrite": True}], idx, {})
        self.assertEqual(([w["id"] for w in res["written"]], [w["args"]["categoryTo"] for w in b2.written]),
                         ([3], ["Ausgaben\\Steuern / Abgaben / Bußgelder\\Zinsen / Gebühren"]))
        for s in ("A / B", "A  /  B", "Strom/Gas", "/ x", "x /", "/", "/x", "x/", "A › B", "A›B", "A / / B", "", "Ausgaben\\Miete", "a\u00a0/\tb"):
            self.assertEqual(mm_bridge.as_read(mm_bridge.as_read(s)), mm_bridge.as_read(s), s)       # read twice: the same
        self.assertEqual([mm_bridge.as_read(s) for s in ("Strom/Gas", "/x", "x/", "A\\/B")], ["Strom/Gas", "/x", "x/", "A\\/B"])   # no level: as ever

    def test_a_slash_at_a_names_edge(self):
        """A slash at a name's start or end (with a space to the other side) would make a level of its own between Kontor's
        marks: read as its look-alike, too -- one category at its level."""
        import mm_categories
        from model import norm_cat
        raw = [{"uuid": "a", "name": "Haus /", "indentation": 0, "group": True}, {"uuid": "b", "name": "/ Strom", "indentation": 1},
               {"uuid": "c", "name": "/", "indentation": 1}, {"uuid": "d", "name": "Gas/", "indentation": 1}]
        cats = mm_categories.with_paths(self.bridge(raw).export_categories())
        for c, r in zip(cats, raw):
            parts = norm_cat(c["path"]).split(" / ")
            self.assertEqual((len(parts), parts[-1]), (r["indentation"] + 1, c["name"]), c)
            self.assertEqual(norm_cat(norm_cat(c["path"])), norm_cat(c["path"]))
        self.assertEqual([c.get("mm_path", c["path"]) for c in cats], ["Haus /", "Haus /\\/ Strom", "Haus /\\/", "Haus /\\Gas/"])

    def test_typed_as_moneymoney_writes_it(self):
        """A category typed (or written by the assistant) in MoneyMoney's writing -- " / " within a name as it is there -- is the one
        category Kontor holds; never one of two that would both fit, never a path that is not there."""
        import mm_categories
        idx = mm_categories.index(mm_categories.with_paths(self.bridge().export_categories()))
        for typed in (self.KEY, self.GRUND, "Ausgaben \u203a Steuern / Abgaben / Bußgelder \u203a Grundsteuer",
                      "Ausgaben / Steuern / Abgaben / Bußgelder / Grundsteuer"):
            self.assertEqual(mm_categories.assignable(idx, mm_categories.resolve(idx, typed)), None, typed)
            self.assertEqual(__import__("model").norm_cat(mm_categories.resolve(idx, typed)), self.KEY, typed)
        for typed in ("Ausgaben / Steuern / Abgaben", "Steuern / Grundsteuer", "Gebühren", ""):
            self.assertEqual(mm_categories.resolve(idx, typed), typed)
        two = [{"uuid": "a", "name": "A", "indentation": 0, "group": True}, {"uuid": "b", "name": "B / C", "indentation": 1, "group": True},
               {"uuid": "c", "name": "D", "indentation": 2}, {"uuid": "d", "name": "B › C", "indentation": 1, "group": True},
               {"uuid": "e", "name": "D", "indentation": 2}]
        idx2 = mm_categories.index(mm_categories.with_paths(self.bridge(two).export_categories()))
        self.assertEqual(mm_categories.assignable(idx2, mm_categories.resolve(idx2, "A / B / C / D")), "lacking")     # two fit: neither
        self.assertEqual(mm_categories.resolve(idx2, "A\\B / C\\D"), "A / B \u2215 C / D")                    # MoneyMoney's own: that one

    def test_two_with_one_path_before_are_not_guessed(self):
        """A version before read "B / C" (one name) and "B\\C" (two levels) as one path: what was set for it follows neither."""
        import copy
        import core
        import mm_categories
        raw = [{"uuid": "a", "name": "A", "indentation": 0, "group": True}, {"uuid": "b", "name": "B / C", "indentation": 1},
               {"uuid": "c", "name": "B", "indentation": 1, "group": True}, {"uuid": "d", "name": "C", "indentation": 2},
               {"uuid": "e", "name": "E / F", "indentation": 1}]
        old = mm_categories.with_paths(copy.deepcopy(raw))
        new = mm_categories.with_paths(self.bridge(raw).export_categories())
        self.assertEqual(core.category_moves(old, new), {"A / E / F": "A / E \u2215 F"})
        got = core.follow_categories({"cashflow": {"positions": {"A / B / C": "X", "A / E / F": "Y"}}}, old, new)
        self.assertEqual(got["cashflow"]["positions"], {"A / B / C": "X", "A / E \u2215 F": "Y"})

    def test_tree_on_the_positions_page(self):
        import core
        import mm_categories
        from model import tx_from_export
        cats = mm_categories.with_paths(self.bridge().export_categories())
        acc = {"giro": Account(uuid="giro", name="Giro", type="Giro", group=False, indentation=0, balance=0.0, currency="EUR", iban="DE11")}
        config = core.merged_config({"areas": [{"id": "p", "name": "Privat", "kind": "private", "accounts": ["Giro"]}]})
        rows = {r["path"]: r for r in core.positions_overview(Ledger(acc, tx_from_export(self.bridge().export_transactions(date(2026, 1, 1)))),
                                                              config, cats, date(2026, 6, 30))["categories"]}
        self.assertEqual({p: (r["depth"], r["name"]) for p, r in rows.items()},
                         {"Ausgaben": (0, "Ausgaben"), "Ausgaben / Steuern ∕ Abgaben ∕ Bußgelder": (1, "Steuern ∕ Abgaben ∕ Bußgelder"),
                          self.KEY: (2, "Grundsteuer"), "Ausgaben / Steuern ∕ Abgaben ∕ Bußgelder / Zinsen ∕ Gebühren": (2, "Zinsen ∕ Gebühren"),
                          "Haus ˃ Garten": (0, "Haus ˃ Garten"), "Haus ˃ Garten / Strom/Gas": (1, "Strom/Gas"),
                          "Mobilität": (0, "Mobilität")})                  # without bookings yet: listed too (its position chosen before)
        self.assertEqual(list(rows)[:4], ["Ausgaben", "Ausgaben / Steuern ∕ Abgaben ∕ Bußgelder", self.KEY,
                                          "Ausgaben / Steuern ∕ Abgaben ∕ Bußgelder / Zinsen ∕ Gebühren"])     # MoneyMoney's order
        self.assertEqual(list(rows)[-1], "Mobilität")
        self.assertEqual((rows["Mobilität"]["count_all"], rows["Mobilität"]["sum_12m"], rows["Mobilität"]["proposal"]), (0, 0.0, "mobility"))
        self.assertEqual((rows["Ausgaben"]["group"], rows["Mobilität"]["group"]), (True, False))

    def test_what_was_set_before_follows(self):
        """Kept by a version before: the categories as it read them (every " / " a level). The first read after the update
        differs from them -- all transactions are read again -- and what you set follows, by the category's id."""
        import copy
        import core
        import mm_categories
        from model import norm_cat
        old = mm_categories.with_paths(copy.deepcopy(self.RAW))                              # (names as MoneyMoney has them)
        new = mm_categories.with_paths(self.bridge().export_categories())
        self.assertNotEqual(core.category_tree(old), core.category_tree(new))
        was = "Ausgaben / Steuern / Abgaben / Bußgelder / Grundsteuer"
        self.assertEqual(norm_cat(old[2]["path"]), was)
        cfg = {"cashflow": {"positions": {was: "Steuern", "Haus / Garten / Strom/Gas": "Wohnen", "Mobilität": "Mobilität"},
                            "category_to_account": {"Ausgaben / Steuern / Abgaben / Bußgelder": "acc-1"}},
               "real_estate": [{"name": "Haus", "category": "Ausgaben\\Steuern / Abgaben / Bußgelder"}]}
        got = core.follow_categories(cfg, old, new)
        self.assertEqual(got["cashflow"]["positions"], {self.KEY: "Steuern", "Haus ˃ Garten / Strom/Gas": "Wohnen", "Mobilität": "Mobilität"})
        self.assertEqual(got["cashflow"]["category_to_account"], {"Ausgaben / Steuern ∕ Abgaben ∕ Bußgelder": "acc-1"})
        self.assertEqual(norm_cat(got["real_estate"][0]["category"]), "Ausgaben / Steuern ∕ Abgaben ∕ Bußgelder")
        # what Kontor entered in MoneyMoney (to take back) and sent without an answer: still its own, under the name read now
        st = {mm_categories.LOG_KEY: {"1": {"new": was, "old": "", "t": ["giro"]}, "9": {"new": "Mobilität", "old": was}},
              mm_categories.TRIED_KEY: {"2": {"new": "Haus / Garten / Strom/Gas", "old": "", "t": None}}}
        self.assertTrue(mm_categories.follow_log(st, core.category_moves(old, new)))
        self.assertEqual(st[mm_categories.LOG_KEY], {"1": {"new": self.KEY, "old": "", "t": ["giro"]}, "9": {"new": "Mobilität", "old": self.KEY}})
        self.assertEqual(st[mm_categories.TRIED_KEY]["2"]["new"], "Haus ˃ Garten / Strom/Gas")
        self.assertFalse(mm_categories.follow_log(st, core.category_moves(new, copy.deepcopy(new))))     # nothing moved: nothing changes
        # your tax positions (a category or a whole folder; your order kept) and your planning per category follow as well
        tax = {"tax": {"positions": {"_note": 1, "Ausgaben\\Steuern / Abgaben / Bußgelder": "Werbungskosten", "Mobilität": "Fahrten",
                                     was: "Grundsteuer"}}}
        got = core.follow_categories(tax, old, new)
        self.assertEqual(list(got["tax"]["positions"].items()), [("_note", 1), ("Ausgaben / Steuern ∕ Abgaben ∕ Bußgelder", "Werbungskosten"),
                                                                 ("Mobilität", "Fahrten"), (self.KEY, "Grundsteuer")])
        # ... and your VAT rates (a category each)
        got = core.follow_categories({"tax": {"vat_rates": {"Ausgaben\\Steuern / Abgaben / Bußgelder": "none", "Mobilität": "out:19", was: "in:7"}}}, old, new)
        self.assertEqual(got["tax"]["vat_rates"], {"Ausgaben / Steuern ∕ Abgaben ∕ Bußgelder": "none", "Mobilität": "out:19", self.KEY: "in:7"})
        plan = {"areas": {"p": {"rows": {"Steuern": {"categories": {was: {"amounts": {"2026-07": 120}}, "Mobilität": {"method": "flat"}}},
                                         "Wohnen": {"categories": {"Haus / Garten / Strom/Gas": {"amounts": {"2026-07": 1}},
                                                                   "Haus ˃ Garten / Strom/Gas": {"amounts": {"2026-07": 2}}}},
                                         "Fest": {"amounts": {"2026-07": 5}}}}, "q": "x"}}
        self.assertTrue(core.follow_plan(plan, core.category_moves(old, new)))
        rows = plan["areas"]["p"]["rows"]
        self.assertEqual(rows["Steuern"]["categories"], {self.KEY: {"amounts": {"2026-07": 120}}, "Mobilität": {"method": "flat"}})
        self.assertEqual(rows["Wohnen"]["categories"], {"Haus ˃ Garten / Strom/Gas": {"amounts": {"2026-07": 1}}})   # the category's own wins
        # two names swapped in MoneyMoney: each setting goes with its category (by its id), as the cash flow's positions do
        a = [{"uuid": "m", "name": "Miete", "indentation": 0}, {"uuid": "n", "name": "Nebenkosten", "indentation": 0}, {"uuid": "o", "name": "Strom", "indentation": 0}]
        b = [dict(a[0], name="Nebenkosten"), dict(a[1], name="Miete"), a[2]]
        a, b = mm_categories.with_paths(a), mm_categories.with_paths(b)
        cfg = {"cashflow": {"positions": {"Miete": "Wohnen", "Nebenkosten": "Nebenkosten"}},
               "tax": {"positions": {"Miete": "Werbungskosten", "_x": 1, "Nebenkosten": "Umlagen", "Strom": "Strom"}}}
        got = core.follow_categories(cfg, a, b)
        self.assertEqual(got["cashflow"]["positions"], {"Nebenkosten": "Wohnen", "Miete": "Nebenkosten"})
        self.assertEqual(list(got["tax"]["positions"].items()), [("Nebenkosten", "Werbungskosten"), ("_x", 1), ("Miete", "Umlagen"), ("Strom", "Strom")])
        plan2 = {"areas": {"p": {"rows": {"Wohnen": {"categories": {"Miete": {"amounts": {"2026-07": 900}}, "Nebenkosten": {"amounts": {"2026-07": 200}}}}}}}}
        self.assertTrue(core.follow_plan(plan2, core.category_moves(a, b)))
        self.assertEqual(plan2["areas"]["p"]["rows"]["Wohnen"]["categories"], {"Nebenkosten": {"amounts": {"2026-07": 900}}, "Miete": {"amounts": {"2026-07": 200}}})
        for bad in (None, [], {"areas": []}, {"areas": {"p": []}}, {"areas": {"p": {"rows": []}}}, {"areas": {"p": {"rows": {"r": {"categories": []}}}}}):
            self.assertFalse(core.follow_plan(bad, {"Miete": "Nebenkosten"}), bad)
        for bad in ({mm_categories.LOG_KEY: []}, {mm_categories.LOG_KEY: {"1": None, "2": [], "3": {"new": 5}}}, []):
            self.assertFalse(mm_categories.follow_log(bad, {"Miete": "Nebenkosten"}), bad)
        self.assertFalse(core.follow_plan(plan, core.category_moves(new, copy.deepcopy(new))))
        self.assertFalse(core.follow_plan({"areas": {"p": None, "q": {"rows": {"r": None}}}}, {"a": "b"}))

    def test_rules_set_before(self):
        """A rule's category set before (its name or path as MoneyMoney writes it) still books into that category -- and goes
        to MoneyMoney as it is there; never a category that is not there."""
        import mm_bridge
        import mm_categories
        cats = mm_categories.with_paths(self.bridge().export_categories())
        old = mm_categories.with_paths(__import__("copy").deepcopy(self.RAW))                # (as a version before kept them)
        for setting, want in (("Zinsen / Gebühren", "Zinsen / Gebühren"), ("Zinsen ∕ Gebühren", "Zinsen / Gebühren"),
                              ("Grundsteuer", "Grundsteuer"), ("u3", "u3"), (self.GRUND, self.GRUND), (self.KEY, self.GRUND),
                              ("Ausgaben › Steuern / Abgaben / Bußgelder › Grundsteuer", self.GRUND),
                              ("Ausgaben / Steuern / Abgaben", None), ("Steuern / Grundsteuer", None), ("Gebühren", None), ("", None)):
            self.assertEqual(mm_categories.booking_category(cats, setting), want, setting)
            self.assertEqual(mm_categories.booking_category(old, setting), want, setting)
        self.assertEqual(mm_bridge.as_read(mm_categories.booking_category(cats, "Zinsen / Gebühren")), "Zinsen ∕ Gebühren")

    def test_names_recognised_as_before(self):
        """Proposals by the words of a category, and transfer categories by their names, read as before."""
        import report
        from model import legacy_cat
        self.assertEqual(legacy_cat(self.KEY), legacy_cat("Ausgaben / Steuern / Abgaben / Bußgelder / Grundsteuer"))
        self.assertEqual(report.recognised_position(self.KEY, False), report.recognised_position("Ausgaben / Steuern / Abgaben / Bußgelder / Grundsteuer", False))
        for setting in ("Konten / Intern", "Konten ∕ Intern"):
            check = report.transfer_check({"cashflow": {"transfer_categories": [setting]}})
            self.assertTrue(check("Finanzen\\Konten ∕ Intern"), setting)
            self.assertFalse(check("Finanzen\\Konten"), setting)

    def test_the_page_reads_names_the_same(self):
        """web/app.js reads a rule's category set before as mm_bridge.as_read does (mmRead): the same for any name."""
        import json
        import shutil
        import subprocess
        import mm_bridge
        node = shutil.which("node")
        if not node:
            self.skipTest("node not installed")
        src = open(program.path("app.js") if os.path.exists(program.path("app.js")) else os.path.join(program.ROOT, "web", "app.js"), encoding="utf-8").read()
        line = "\n".join(ln for ln in src.splitlines() if ln.startswith(("const mmRead = ", "const mmEdge = ")))
        names = ["A / B", "A  /  B", "Strom/Gas", "/ x", "x /", "/", "/x", "x/", "//", "/ /", "A › B", "A›B", "A / / B", "", "a\t/\tb",
                 "a\u00a0/\u00a0b", "Ausgaben\\Steuern / Abgaben\\Grundsteuer", "Haus /\\/ Strom", "A\\/B", "Teilen \u2215 Herrschen"]
        got = subprocess.run([node, "-e", line + "\nconsole.log(JSON.stringify(JSON.parse(require('fs').readFileSync(0, 'utf8')).map(mmRead)))"],
                             input=json.dumps(names), capture_output=True, text=True, timeout=60)
        self.assertEqual(got.returncode, 0, got.stderr[-400:])
        self.assertEqual(json.loads(got.stdout), [mm_bridge.as_read(n) for n in names])


class WhereItLies(unittest.TestCase):
    """Many categories have the same name ("Miete" of every property), so on the page a name never stands alone: before it, small,
    the parents that tell it from the others (web/app.js: katLevels, katShort, katHTML -- run in node). Whatever the tree: what is
    shown reads like no other category than with all its parents (one that reads like another even then shows them all), a category
    below another one shows at least one of them, none could go without that, and the whole path stays in the document."""
    SEP = "\x1f"

    def run_js(self, trees):
        node = shutil.which("node")
        if not node:
            self.skipTest("node not installed")
        src = open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web", "app.js"), encoding="utf-8").read()
        a, b = src.index("const CP = p => String(p || '').split(' / ').join(' › ');"), src.index("const DEC = (fmt.formatToParts(1.5)")
        js = ("const esc = s => String(s == null ? '' : s).replace(/[&<>\"]/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '\"': '&quot;'}[c]));\nconst S = {KATS: []};\n"
              + src[a:b] + "\nconsole.log(JSON.stringify(JSON.parse(require('fs').readFileSync(0, 'utf8')).map(tree => { S.KATS = tree.map(path => ({path}));"
              "\n  return tree.map(p => ({levels: katLevels(p), short: katShort(p), place: katPlace(p), html: katHTML(p)})); })));")
        got = subprocess.run([node, "-e", js], input=json.dumps(trees), capture_output=True, text=True, timeout=300)
        self.assertEqual(got.returncode, 0, got.stderr[-800:])
        return json.loads(got.stdout)

    def reads_like(self, ps, keep, tree):
        """The categories of the tree that what is shown of ps (its parents `keep`, its name) could be: "…" stands for one name or
        more, nothing stands for what is left out in front."""
        at, e = list(keep) + [len(ps) - 1], re.escape
        pat = "(?:.*%s)?" % self.SEP + "".join(e(ps[i]) + ("" if j == len(at) - 1 else self.SEP if at[j + 1] == i + 1 else "%s(?:[^%s]+%s)+" % (self.SEP, self.SEP, self.SEP))
                                              for j, i in enumerate(at))
        return {o for o in tree if re.fullmatch(pat, self.SEP.join(o.split(" / ")), re.S)}

    def check(self, tree, got):
        for path, g in zip(tree, got):
            ps, levels = path.split(" / "), g["levels"]
            every = list(range(len(ps) - 1))
            self.assertEqual(levels[0], every, path)
            with_all = self.reads_like(ps, every, tree)
            self.assertIn(path, with_all)
            for before, keep in zip(levels, levels[1:]):
                self.assertTrue(set(keep) < set(before) and len(keep) == len(before) - 1 and keep == sorted(keep), (path, levels))
            for keep in levels:
                self.assertEqual(self.reads_like(ps, keep, tree), with_all, "%s shown with %s reads like another one" % (path, keep))
            least = levels[-1]
            self.assertEqual(len(least) >= 1, len(ps) > 1, "below another one: never its name alone -- %s" % path)
            if with_all != {path}:                    # (below another one of the same names: nothing tells them apart but what stands in front)
                self.assertEqual(levels, [every], "%s reads like another one whatever is shown: all of it is" % path)
            for i in least if len(least) > 1 and with_all == {path} else []:
                self.assertNotEqual(self.reads_like(ps, [x for x in least if x != i], tree), with_all, "%s: %s could go" % (path, ps[i]))
            shown = [ps[i] for i in least] + [ps[-1]]
            self.assertEqual([x for x in g["short"].split(" › ") if x != "…"], shown, path)
            self.assertEqual(g["short"].count("…"), sum(1 for a, b in zip(least + [len(ps) - 1], (least + [len(ps) - 1])[1:]) if b > a + 1), path)
            self.assertEqual(g["place"] + (" › " if g["place"] else "") + ps[-1], g["short"])
            self.assertEqual(html.unescape(re.sub(r"<[^>]+>", "", g["html"])), " › ".join(ps), "the whole path stays in the document")

    @staticmethod
    def rule_values(tree):
        """What a booking rule could hold for this tree, each as [its text, what is kept beside it]: every category by its whole
        path (as stored -- at the top with the sign before it --, and as typed), every name alone, what is not there; and with an
        id kept for that text (mm_categories.keep): its own, another one's (the id says which), one that is gone (then only its
        whole path counts) -- or an id kept for another text, or without one (neither counts: read by the text)."""
        deep = [p for p in tree if " / " in p][:6]
        texts = ([p.replace(" / ", "\\") for p in tree] + ["\\" + p for p in tree if " / " not in p] + sorted({p.split(" / ")[-1] for p in tree}) + deep
                 + [p.replace(" / ", " › ") for p in deep] + ["Gibt es nicht", "Muster GbR\\Gibt es nicht", ""])
        keep = lambda uid, text: "%s|%s" % (uid, text)
        with_id = ([[texts[i % len(texts)], keep("u-%d" % i, texts[i % len(texts)])] for i in range(len(tree))] + [[t, keep("u-gone", t)] for t in texts[:len(tree) + 3] if t]
                   + [["Gibt es nicht", keep("u-0", "Gibt es nicht")], ["", "u-0|"]])
        stale = [[texts[(i + 1) % len(texts)], keep("u-%d" % i, texts[i % len(texts)])] for i in range(min(len(tree), 8))] + [[texts[i % len(texts)], "u-%d" % i] for i in range(min(len(tree), 8))]
        return [[t, ""] for t in texts] + with_id + stale

    @staticmethod
    def cats_of(tree):
        """A list of paths ("A / B") as the categories Kontor holds once read from MoneyMoney (what has others below it is a folder)."""
        return [{"name": p.split(" / ")[-1], "path": p.replace(" / ", "\\"), "group": any(o.startswith(p + " / ") for o in tree), "uuid": "u-%d" % i} for i, p in enumerate(tree)]

    @staticmethod
    def as_served(cats):
        """The categories as the service gives them to the page (App.categories: /api/categories)."""
        import types
        import service
        return service.App.categories(types.SimpleNamespace(categories_raw=cats))

    def run_rule_js(self, trees, shown=True):
        """catFind, catSet and catOptions (web/app.js) in node, on the categories as the service serves them: per [categories,
        values ([text, id] each)] which category each value is found as (its place in the list; many: how many it could be) and
        -- shown -- the field and the choice it makes."""
        node = shutil.which("node")
        if not node:
            self.skipTest("node not installed")
        src = open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web", "app.js"), encoding="utf-8").read()
        a, b = src.index("const CP = p => String(p || '').split(' / ').join(' › ');"), src.index("const DEC = (fmt.formatToParts(1.5)")
        c, d = src.index("const mmEdge = c =>"), src.index("// one interest rate as typed")
        js = ("const esc = s => String(s == null ? '' : s).replace(/[&<>\"]/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '\"': '&quot;'}[c]));\nconst S = {KATS: []};\n"
              "const t = (k, ...a) => k + '(' + a.join('|') + ')';\n" + src[a:b] + "\n" + src[c:d]
              + "\nconst SHOWN = %s;" % json.dumps(bool(shown))
              + "\nconsole.log(JSON.stringify(JSON.parse(require('fs').readFileSync(0, 'utf8')).map(([kats, values]) => {"
              "\n  S.KATS = kats.map((k, i) => Object.assign({}, k, {path: String(i)}));"          # (which one: its place in the list)
              "\n  const found = values.map(([v, u]) => { const f = catFind(v, u); return {path: f.path, many: f.many}; });"
              "\n  S.KATS = kats;"
              "\n  return {short: SHOWN ? kats.map(k => katShort(k.path)) : [], loan: LOAN_CATS,"
              "\n    rules: values.map(([v, u], i) => Object.assign({find: found[i]}, SHOWN ? {set: catSet(v), options: catOptions(v, u)} : {}))}; })));")
        got = subprocess.run([node, "-e", js], input=json.dumps([[self.as_served(cats), values] for cats, values in trees]), capture_output=True, text=True, timeout=300)
        self.assertEqual(got.returncode, 0, got.stderr[-800:])
        return json.loads(got.stdout)

    def check_found(self, cats, values, got):
        """The page reads a rule's category exactly as the service does (catFind <-> mm_categories.meant): the same one category
        of the tree, or none with the same count of those it could be -- so the field never shows another one than is booked into."""
        import mm_categories as M
        self.assertEqual(got["loan"], M.LOAN_CATEGORIES)          # (what a loan books into while nothing is set: the page shows the same)
        for (v, u), g in zip(values, got["rules"]):
            c, n = M.meant(cats, v, M.kept(v, u))
            self.assertEqual((g["find"]["path"], g["find"]["many"]), ("" if c is None else str(next(i for i, x in enumerate(cats) if x is c)), n), (v, u, [x["path"] for x in cats]))

    def check_rule(self, tree, values, got):
        """The category a booking rule holds, as its field shows it: the one the service reads from it (check_found) -- never one
        of several of the name, never a folder --, each entry of the choice reads like no other and stores that one
        category's whole path, with its id; what is stored stays as it is until another one is chosen (what cannot be told: an entry of
        its own)."""
        import mm_categories as M
        cats = self.cats_of(tree)
        self.check_found(cats, values, got)
        leaves = [p for p in tree if not any(o.startswith(p + " / ") for o in tree)]
        short, raw = dict(zip(tree, got["short"])), lambda p: p.replace(" / ", "\\")
        held = lambda p: raw(p) if " / " in p else "\\" + p                                   # (what the choice stores for an entry)
        uid = {p: "u-%d" % i for i, p in enumerate(tree)}
        self.assertEqual(len({short[p] for p in leaves}), len(leaves), "two entries of the choice read the same")
        def said(v, u):
            """What a rule's setting means in this tree, by the rules themselves: (its path, how many it could be)."""
            hid, _, for_text = u.partition("|")
            here = [p for p in leaves if "\\" in v and raw(p) == "\\".join(x for x in v.split("\\") if x)]      # (at the very place a whole path names)
            if v and hid and for_text == v:              # the id kept for this very text: that category -- gone, only one at that place
                hits = [p for p in leaves if uid[p] == hid] or here
            else:                                        # the text alone: an id, a whole path, a name (all that have it), Kontor's writings
                hits = ([p for p in leaves if uid[p] == v] or here or [p for p in leaves if p.split(" / ")[-1] == v]
                        or [p for p in leaves if v in (p, p.replace(" / ", " › "))])
            return (hits[0] if len(hits) == 1 else ""), len(hits)
        for (v, u), g in zip(values, got["rules"]):
            c, many = M.meant(cats, v, M.kept(v, u))
            want = c["path"].replace("\\", " / ") if c is not None else ""
            self.assertTrue(not want or want in leaves, v)
            self.assertEqual((want, many), said(v, u), (v, u, tree))
            first, rest = g["options"].split("</option>", 1)
            self.assertEqual(first, '<option value="">keine_2()')
            opts = [(html.unescape(x), html.unescape(i), bool(sel), html.unescape(label)) for x, i, _t, sel, label in
                    re.findall(r'<option value="([^"]*)" data-id="([^"]*)"( title="[^"]*")?( selected)?>([^<]*)</option>', rest)]
            self.assertEqual(len(opts), rest.count("<option"))
            # (the one it holds keeps what is stored -- its text and its id: saved untouched, the rule stays as it was)
            self.assertEqual([(x, i, label) for x, i, _, label in opts[:len(leaves)]], [((v, u) if p == want else (held(p), M.keep(uid[p], held(p)))) + (short[p],) for p in leaves], v)       # (cats_of: each has an id of its own)
            chosen = [(x, i, label) for x, i, sel, label in opts if sel]
            levels = [x.strip() for x in v.split("\\") if x.strip()]
            plain = " › ".join(levels).replace(" / ", " › ")                                 # (catPlain: as text, Kontor's way)
            brief = ("… › " if len(levels) > 1 else "") + (levels[-1] if levels else "")       # (catBrief: the notice stays readable in a narrow field)
            if not v:
                self.assertEqual((chosen, len(opts)), ([], len(leaves)))
            elif want:
                self.assertEqual((chosen, len(opts)), ([(v, u, short[want])], len(leaves)), v)
            else:
                self.assertEqual((chosen, len(opts)), ([(v, u, "%s(%s)" % ("0_mehrfach" if many > 1 else "0_nicht_in_moneymoney", brief))], 1 + len(leaves)), v)
                self.assertEqual(html.unescape(re.findall(r' title="([^"]*)" selected>', rest)[0]), plain, v)      # (the whole of it: its title)
            self.assertEqual("0_mehrfach(" in g["set"], M.meant(cats, v)[1] > 1, v)
            for p in leaves:                                  # whatever the choice stores for an entry is read back as that entry -- with its id and without
                self.assertEqual((M.meant(cats, held(p), uid[p])[0]["path"], M.meant(cats, held(p))[0]["path"], M.rule_text(M.meant(cats, held(p))[0], cats)), (raw(p), raw(p), held(p)), p)

    def test_a_name_never_stands_alone(self):
        tree = ["Muster GbR", "Muster GbR / Einnahmen", "Muster GbR / Ausgaben", "Muster GbR / Ausgaben / Zinsen",
                "Muster GbR / Objekt A", "Muster GbR / Objekt A / Einnahmen", "Muster GbR / Objekt A / Einnahmen / Miete", "Muster GbR / Objekt A / Ausgaben",
                "Muster GbR / Objekt A / Ausgaben / Zinsen", "Muster GbR / Objekt B", "Muster GbR / Objekt B / Einnahmen", "Muster GbR / Objekt B / Einnahmen / Miete",
                "Privat", "Privat / Einnahmen", "Privat / Einnahmen / Gehalt", "Privat / Objekt C", "Privat / Objekt C / Einnahmen", "Privat / Objekt C / Einnahmen / Miete",
                "Privat / Objekt C / Ausgaben / Zinsen", "Umbuchung"]
        got, = self.run_js([tree])
        self.check(tree, got)
        short = dict(zip(tree, (g["short"] for g in got)))
        # the property says it, not "Einnahmen" (which every branch has); what is unique needs one parent only
        self.assertEqual(short["Muster GbR / Objekt A / Einnahmen / Miete"], "Objekt A › … › Miete")
        self.assertEqual(short["Privat / Objekt C / Einnahmen / Miete"], "Objekt C › … › Miete")
        self.assertEqual(short["Muster GbR / Ausgaben / Zinsen"], "Muster GbR › Ausgaben › Zinsen")       # (else it read like Objekt A's)
        self.assertEqual(short["Muster GbR / Objekt A / Ausgaben / Zinsen"], "Objekt A › … › Zinsen")
        self.assertEqual(short["Privat / Einnahmen / Gehalt"], "Privat › … › Gehalt")
        self.assertEqual((short["Umbuchung"], short["Privat"]), ("Umbuchung", "Privat"))
        self.assertEqual(len(set(short.values())), len(tree), "no two read the same")
        # what a booking rule holds: "Zinsen" alone is none of the three -- the whole path is the one, a name only one has too
        values = self.rule_values(tree)
        rules, = self.run_rule_js([[self.cats_of(tree), values]])
        self.check_rule(tree, values, rules)
        found = {v: tree[int(g["find"]["path"])] if g["find"]["path"] else "" for (v, u), g in zip(values, rules["rules"]) if not u}        # (found: its place in the list)
        self.assertEqual((found["Zinsen"], found["Miete"], found["Gehalt"], found["Muster GbR\\Objekt A\\Ausgaben\\Zinsen"], found["Umbuchung"], found["\\Umbuchung"], found["Objekt A"], found["Gibt es nicht"]),
                         ("", "", "Privat / Einnahmen / Gehalt", "Muster GbR / Objekt A / Ausgaben / Zinsen", "Umbuchung", "Umbuchung", "", ""))
        # one at the top whose name others have too: its name alone means them all -- the choice stores it with the sign before it
        more = tree + ["Zinsen"]
        top, = self.run_rule_js([[self.cats_of(more), self.rule_values(more)]])
        self.check_rule(more, self.rule_values(more), top)
        at = {v: g["find"] for (v, u), g in zip(self.rule_values(more), top["rules"]) if not u}
        self.assertEqual((at["Zinsen"], at["\\Zinsen"]), ({"path": "", "many": 4}, {"path": str(len(tree)), "many": 1}))
        said = {v: g["set"] for (v, u), g in zip(values, rules["rules"]) if not u}
        self.assertEqual((said["Zinsen"], said["Gibt es nicht"]), ("0_mehrfach(Zinsen)", "Gibt es nicht"))
        self.assertIn('<span class="cp-n">Gehalt</span>', said["Gehalt"])

    def test_the_page_reads_a_rules_category_as_the_service_does(self):
        """Any tree MoneyMoney could hold (the same names below every folder, twice in one folder, a folder named like a category,
        Kontor's marks within names, rows without an id) and every way a rule could name a category in it: the page finds exactly
        the category the service books into -- or none, with the same count. Before, each read it its own way."""
        fixed = [[("Muster GbR", 0, True, "u-g"), ("Objekt A", 1, True, "u-a"), ("Zinsen", 2, False, "u-az"), ("Objekt B", 1, True, "u-b"), ("Zinsen", 2, False, "u-bz"),
                  ("Zinsen", 0, False, "u-z"), ("Steuern / Abgaben", 0, False, "u-s"), ("Steuern", 0, True, "u-f"), ("Abgaben", 1, False, "u-fa"), ("Haus › Hof", 0, True, "u-h"),
                  ("Zins / Gebühr", 1, False, "u-zg"), ("Zins / Gebühr", 1, False, "u-zh"), ("Tilgung", 0, True, "u-t"), ("Tilgung", 1, False, "")]]
        # (two that share an id -- MoneyMoney has no such, a list from elsewhere might: neither is kept by it)
        fixed.append([("Haus", 0, True, "u-h"), ("Zinsen", 1, False, "u-same"), ("Miete", 1, False, "u-same"), ("Zinsen", 0, False, "u-z"), ("Hof", 0, True, "u-z")])
        # (a name that reads like another one's path)
        fixed.insert(1, [("Haus", 0, True, "u-h"), ("Zinsen", 1, False, "u-hz"), ("Haus / Zinsen", 0, False, "u-x"), ("Haus › Miete", 0, False, "u-y"), ("Miete", 1, False, "u-hm")])
        worlds = [(0, F.category_tree(rows)) for rows in fixed]
        self.assertEqual([k["keep"] for k in self.as_served(worlds[-1][1])], ["", "", "", "", ""])          # ("Zinsen" at the top shares its id with a folder)
        # names nobody would choose but MoneyMoney would take: blanks of every kind at their ends (the page cuts them as the
        # service does), nothing but Kontor's marks, what looks like an id or like nothing; ids shared or missing
        odd = ["Zinsen", "zinsen", " Zinsen", "Zinsen ", "Miete", "A", "B", "A|B", "u-3", "u-1|Zinsen", "/", " / ", "A / B", "A/B", "/A", "A/", "\u203a", "A \u203a B",
               "A\u203aB", "\u2215", "A \u2215 B", "\u02c3", " ", "\u00a0Zinsen", "Zinsen\ufeff", "Zinsen\x1f", "Zinsen\u0085", "A  /  B", "A /B", "A\tB", "A / B / C",
               "Umbuchung", "0", "null", "undefined"]
        import mm_categories as M
        def pairs(seed, cats):                       # each writing alone, with the id of some category (its own or not), with one that is gone
            rnd, ids = random.Random(seed), [c["uuid"] for c in cats if c["uuid"]] or [""]
            texts = F.category_writings(cats)
            if seed < 0:                             # (an odd world: every odd name as a text too, alone and as a path)
                texts = list(dict.fromkeys(texts + odd + ["\\" + n for n in odd] + [n + "\\" + m for n in odd[:8] for m in odd[:8]]))
            return ([[t, ""] for t in texts] + [[t, M.keep(rnd.choice(ids), t)] for t in texts] + [[t, M.keep("u-gone", t)] for t in texts[::3]]
                    + [[M.rule_texts(cats)[i], M.keep(c["uuid"], M.rule_texts(cats)[i])] for i, c in enumerate(cats)]
                    + [[t, M.keep(rnd.choice(ids), rnd.choice(texts))] for t in texts[::2]] + [[t, rnd.choice(ids)] for t in texts[::4]])      # (kept for another text, or without one: neither counts)
        for seeds in F.in_batches(F.fuzz_seeds("Regelkategorie: Seite wie Dienst")):
            for seed in seeds:
                worlds.append((seed, F.category_tree(F.category_rows(random.Random(seed)))))
                if seed % 3 == 0:
                    rnd = random.Random(seed)
                    rows = [(n, d, g, rnd.choice(["u-1", "u-3", "", u])) if rnd.random() < 0.1 else (n, d, g, u) for n, d, g, u in F.category_rows(rnd, odd, most=14)]
                    worlds.append((-seed - 1, F.category_tree(rows)))
            got = self.run_rule_js([[cats, pairs(seed, cats)] for seed, cats in worlds], shown=False)
            for (seed, cats), g in zip(worlds, got):
                with self.subTest(seed=seed), F.case(seed):
                    self.check_found(cats, pairs(seed, cats), g)
                    # (what the service hands the page to store for a choice: rule_text, for each that takes a booking)
                    self.assertEqual([k["rule"] for k in self.as_served(cats)], M.rule_texts(cats))
                    # (... and its id only where no other row has it: the page keeps a category by nothing else)
                    self.assertEqual([k["keep"] for k in self.as_served(cats)], [M.keep(c["uuid"], r) if r and c["uuid"] and sum(1 for x in cats if x["uuid"] == c["uuid"]) == 1 else ""
                                                                                  for c, r in zip(cats, M.rule_texts(cats))])
            worlds = []

    def test_names_with_signs_and_the_same_tree_in_any_order(self):
        tree = ["A & B", "A & B / <i>", "A & B / <i> / \"x\"", "C / <i> / \"x\"", "C / <i>", "C", "Ä/Ö", "Ä/Ö / Kauf/Verkauf", "C / Kauf/Verkauf"]
        got, back = self.run_js([tree, tree[::-1]])
        self.check(tree, got)
        self.assertEqual({p: g["short"] for p, g in zip(tree, got)}, {p: g["short"] for p, g in zip(tree[::-1], back)}, "the order of the tree says nothing")

    def test_random_trees_say_where(self):
        for seeds in F.in_batches(F.fuzz_seeds("Wo eine Kategorie liegt")):
            trees = []
            for seed in seeds:
                rnd = random.Random(seed)
                names = rnd.sample(["Einnahmen", "Ausgaben", "Miete", "Zinsen", "Kauf/Verkauf", "Objekt A", "Objekt B", "Muster GbR", "Privat", "Tilgung", "Steuer", "A & B", "x"], rnd.randint(2, 9))
                tree = set()
                for _ in range(rnd.randint(1, 40)):
                    path = [rnd.choice(names) for _ in range(rnd.randint(1, rnd.choice((2, 3, 4, 6))))]
                    tree.update(" / ".join(path[:i]) for i in range(1, len(path) + 1))      # (every parent is a category too)
                tree = sorted(tree)
                rnd.shuffle(tree)
                trees.append((seed, tree))
            ruled = self.run_rule_js([[self.cats_of(t), self.rule_values(t)] for _, t in trees])
            for (seed, tree), got, rules in zip(trees, self.run_js([t for _, t in trees]), ruled):
                with self.subTest(seed=seed), F.case(seed):
                    self.check(tree, got)
                    self.check_rule(tree, self.rule_values(tree), rules)
