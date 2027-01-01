"""Cash flow: every booking counts once, transfers within an area leave the net worth unchanged, and every month adds up --
the rows that change the net worth to its change in the balance sheet, the cash rows to the change of the liquid accounts.
All accounts, names and amounts are made up."""
import itertools
import copy
import json
import os
import random
import re
import sys
import unittest
from unittest import mock
from collections import Counter, defaultdict
from datetime import date, timedelta
from types import SimpleNamespace
from fractions import Fraction

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))
__import__("program")  # the program's parts on the path (src/<area>/), also when run alone

from model import Ledger, accounts_from_export, norm_cat, part, tx_from_export   # noqa: E402
from tax import period_refs                                         # noqa: E402
from vat import holidays                                            # noqa: E402
import core                                                         # noqa: E402
import plan_names                                                   # noqa: E402
import vat as vat_mod                                               # noqa: E402
import report                                                       # noqa: E402
import investments                                                  # noqa: E402
import leases                                                       # noqa: E402
import fixtures as F                                                # noqa: E402
import test_worlds as W                                             # noqa: E402  (the module: pytest would run its cases here again)

TODAY = date(2026, 6, 20)
MONATE_DE = ("Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September", "Oktober", "November", "Dezember")

# key: (name, area, role, iban, kind) -- kind: "bank" (online), "offline", "portfolio"
ACCOUNTS = {
    "giro": ("Giro", "Privat", "cash", "DE11", "bank"),
    "tg": ("Tagesgeld", "Privat", "cash", "DE12", "bank"),
    "darl": ("Darlehen Hausbau", "Privat", "liabilities", "DE13", "bank"),
    "kredit": ("Privatkredit", "Privat", "liabilities", None, "offline"),
    "ford": ("Darlehen an Freund", "Privat", "receivables", None, "offline"),
    "auto": ("Auto", "Privat", "tangibles", None, "offline"),
    "stake": ("Beteiligung an Muster GbR", "Privat", "participations", None, "offline"),
    "usd": ("Dollarkonto", "Privat", "cash", "DE14", "bank"),
    "depot": ("Depot", "Privat", "securities", "DE15", "portfolio"),
    "kk": ("Kontokorrent", "Muster GbR", "cash", "DE21", "bank"),
    "vd": ("Verkäuferdarlehen", "Muster GbR", "liabilities", None, "offline"),
    "kap": ("Kapitalkonto", "Muster GbR", "liabilities", None, "offline"),
    "kind": ("Kinderkonto", "Kinder", "cash", "DE31", "bank"),
}


def build(txs, cfg=None, currency=None, today=TODAY):
    """A ledger with three areas (groups) and the bookings [(id, key, day, amount, dict(extra))]; balance = sum of the booked."""
    return datasets(make_ledger(txs, currency), cfg, today)


def make_ledger(txs, currency=None):
    currency = currency or {"usd": "USD"}
    raw = []
    for area in ("Privat", "Muster GbR", "Kinder"):
        raw.append({"uuid": "g-" + area, "name": area, "indentation": 0, "type": "Kontengruppe", "group": True, "balance": [[0, "EUR"]],
                    "currency": "EUR"})
        for k, (name, a, role, iban, kind) in ACCOUNTS.items():
            if a != area:
                continue
            bal = round(sum(e[3] for e in txs if e[1] == k and (e[4] or {}).get("booked", True)), 2)
            raw.append({"uuid": k, "name": name, "indentation": 1, "type": "Offline-Konto" if kind == "offline" else "Girokonto",
                        "group": False, "balance": [[bal, currency.get(k, "EUR")]], "currency": currency.get(k, "EUR"),
                        "iban": iban, "accountNumber": iban or "", "bankCode": "" if kind == "offline" else "10000000",
                        "portfolio": kind == "portfolio",
                        "refreshTimestamp": None if kind == "offline" else __import__("datetime").datetime(2026, 6, 1)})
    rows = []
    for i, k, day, amount, extra in txs:
        extra = dict(extra or {})
        rows.append({"id": i, "accountUuid": k, "bookingDate": __import__("datetime").datetime(day.year, day.month, day.day, 12),
                     "amount": amount, "currency": currency.get(k, "EUR"), "name": extra.pop("name", "x"), "purpose": extra.pop("purpose", ""),
                     "categoryPath": extra.pop("cat", ""), "accountNumber": extra.pop("iban", ""), "booked": extra.pop("booked", True),
                     "comment": extra.pop("comment", "")})
    return Ledger(accounts_from_export(raw), tx_from_export(rows))


def datasets(ledger, cfg=None, today=TODAY):
    config = core.merged_config(dict({"balance": {"roles": {k: v[2] for k, v in ACCOUNTS.items()}}}, **(cfg or {})))
    roles = {k: v[2] for k, v in ACCOUNTS.items()}
    out = {}
    for b in core.bereiche_for(ledger, config):
        out[b["name"]] = report.build_dataset(ledger, config, {}, today, b, roles)
    return out


def rows(ds, section=None):
    return {z["row"]: z for s in ds["cashflow"]["sections"] if section in (None, s["name"]) for z in s["rows"]}


class Reconciles(unittest.TestCase):
    """Helpers: both checks add up, month by month."""

    def assertAddsUp(self, data, allow=()):
        for name, ds in data.items():
            for mk, u in ds["cashflow"]["reconciliation"].items():
                for check, why in (("unexplained", "reasons"), ("diff_cash", "reasons_cash")):
                    reasons = {g[0] for g in u[why]}
                    self.assertTrue(abs(u[check]) < 0.005 or (reasons and reasons <= set(allow)),
                                    "%s %s %s=%s %s" % (name, mk, check, u[check], u[why]))
                    self.assertAlmostEqual(sum(g[1] for g in u[why]), u[check] if u[why] else 0.0, 2)


class CashflowCases(Reconciles):
    def test_month_end_transfer_between_bank_accounts(self):
        data = build([(1, "giro", date(2026, 1, 5), 3000.0, {"cat": "Gehalt"}),
                      (2, "giro", date(2026, 1, 31), -500.0, {"iban": "DE12", "cat": "Umbuchung"}),
                      (3, "tg", date(2026, 2, 2), 500.0, {"iban": "DE11"}),
                      (4, "giro", date(2026, 3, 1), -50.0, {"cat": "Lebensmittel"})])
        p = data["Privat"]
        self.assertAddsUp(data)
        self.assertNotIn("Umbuchung ohne erkannten Partner", rows(p))
        transit = next(r for r in p["balance"]["rows"] if r["id"] == "transit")
        self.assertEqual(transit["amounts"]["2026-01"], 500.0)
        self.assertEqual(transit["amounts"]["2026-02"], 0.0)

    def test_loan_payment_over_month_end_names_the_reason(self):
        data = build([(1, "giro", date(2025, 12, 5), 3000.0, {"cat": "Gehalt"}),
                      (2, "giro", date(2026, 1, 31), -1500.0, {"iban": "DE13", "cat": "Umbuchung"}),
                      (3, "darl", date(2026, 2, 1), 1500.0, {"iban": "DE11", "cat": "Umbuchung"}),
                      (4, "darl", date(2026, 2, 1), -400.0, {"purpose": "Zinsen"}),
                      (5, "giro", date(2026, 3, 1), -50.0, {"cat": "Lebensmittel"})])
        p = data["Privat"]
        self.assertAddsUp(data, allow=("ue_unterwegs",))
        r = rows(p, "financing")
        self.assertEqual(r["Darlehen Hausbau / Tilgung"]["amounts"]["2026-01"], -1500.0)
        self.assertFalse(r["Darlehen Hausbau / Tilgung"]["nw"])
        self.assertEqual(r["Darlehen Hausbau / Zinsen"]["amounts"]["2026-02"], -400.0)
        ue = p["cashflow"]["reconciliation"]
        self.assertEqual(ue["2026-01"]["reasons_cash"], [["ue_unterwegs", 1500.0, ""]])
        self.assertEqual(ue["2026-02"]["reasons_cash"], [["ue_unterwegs", -1500.0, ""]])
        # a click on the difference: the side of the transfer booked in that month
        self.assertEqual(p["cashflow"]["cf_ids"]["\u001fcheck_cash"], {"2026-01": [2], "2026-02": [3]})
        self.assertEqual([ue[m]["n_liq"] for m in ("2026-01", "2026-02", "2026-03")], [1, 1, 0])

    def test_loan_credited_before_its_debit_interest_charged_to_it(self):
        # the bank credits the rate to the loan and charges its interest there on the 30th, debits the account on the 1st: in the
        # first month the interest is charged without money moving -- its counter-figure under Tilgung holds the interest booking
        # (a click shows what it stands against); from then on each month the debit less that month's interest
        data = build([(1, "giro", date(2025, 8, 5), 9000.0, {"cat": "Gehalt"}),
                      (2, "darl", date(2025, 9, 30), 1510.0, {"iban": "DE11", "purpose": "Darlehen Tilgung"}),
                      (3, "darl", date(2025, 9, 30), -747.08, {"purpose": "Sollzinsen"}),
                      (4, "giro", date(2025, 10, 1), -1510.0, {"iban": "DE13", "purpose": "Darlehen Tilgung"}),
                      (5, "darl", date(2025, 10, 31), 1510.0, {"iban": "DE11", "purpose": "Darlehen Tilgung"}),
                      (6, "darl", date(2025, 10, 31), -744.79, {"purpose": "Sollzinsen"}),
                      (7, "giro", date(2025, 11, 3), -1510.0, {"iban": "DE13", "purpose": "Darlehen Tilgung"}),
                      (8, "giro", date(2025, 12, 1), -50.0, {"cat": "Lebensmittel"})])
        p = data["Privat"]
        self.assertAddsUp(data, allow=("ue_unterwegs",))
        r = rows(p, "financing")
        til, zins = r["Darlehen Hausbau / Tilgung"]["amounts"], r["Darlehen Hausbau / Zinsen"]["amounts"]
        self.assertEqual((zins["2025-09"], til["2025-09"]), (-747.08, 747.08))
        self.assertEqual((zins["2025-10"], til["2025-10"]), (-744.79, -765.21))
        self.assertEqual((zins["2025-11"], til["2025-11"]), (0.0, -1510.0))
        self.assertNotIn("Darlehen Hausbau / Aufnahme", r)          # the rate was credited in that month: no loan taken up
        ids = p["cashflow"]["cf_ids"]
        self.assertEqual(ids["financing\u001fDarlehen Hausbau / Tilgung"], {"2025-09": [3], "2025-10": [4, 6], "2025-11": [7]})
        self.assertEqual(ids["financing\u001fDarlehen Hausbau / Zinsen"], {"2025-09": [3], "2025-10": [6]})
        self.assertEqual(r["Darlehen Hausbau / Tilgung"]["n"], {"2025-09": 1, "2025-10": 2, "2025-11": 1})
        ue = p["cashflow"]["reconciliation"]
        self.assertEqual(ue["2025-09"]["reasons_cash"], [["ue_unterwegs", -1510.0, ""]])
        self.assertEqual([ue[m]["reasons_cash"] for m in ("2025-10", "2025-11", "2025-12")], [[], [["ue_unterwegs", 1510.0, ""]], []])          # (no rate credited in November: back to nothing)

    def test_kontor_repayment_is_matched_to_the_payment(self):
        # the payment goes to the seller (no own IBAN); Kontor books the repayment and the interest in the offline loan
        data = build([(1, "kk", date(2026, 1, 3), 9500.0, {"cat": "Miete"}),
                      (2, "kk", date(2026, 2, 1), -6000.0, {"iban": "DE99", "cat": "Umbuchung"}),
                      (3, "vd", date(2026, 2, 1), 6000.0, {"purpose": "Annuität · #kontor-tx-2", "cat": "Umbuchung"}),
                      (4, "vd", date(2026, 2, 28), -3000.0, {"purpose": "Zinsen 02/2026 · #kontor-zins-2026-02", "cat": "Zinsen"})])
        g = data["Muster GbR"]
        self.assertAddsUp(data)
        r = rows(g)
        self.assertNotIn("unclear", [s["name"] for s in g["cashflow"]["sections"] if s["rows"]])
        self.assertEqual(r["Verkäuferdarlehen / Tilgung"]["amounts"]["2026-02"], -3000.0)
        self.assertEqual(r["Verkäuferdarlehen / Zinsen"]["amounts"]["2026-02"], -3000.0)

    def test_a_mark_in_a_payments_text_is_its_senders(self):
        """Kontor's mark counts in Kontor's own bookings (a name and a purpose, nothing a bank adds) -- never in the purpose of a
        payment, which its sender wrote (model.kontor_made, the one test for it). A tenant's "Miete #kontor-tx-2" was a transfer
        to the account of booking 2 -- with the same amount there, a loan taken up -- and no rent; a bank's booking in a loan
        account with a mark in its text lost its category. To the cent, and every month adds up."""
        from model import Tx, kontor_made, own_booking, own_marks
        for other in (-5000.0, -1200.34):                    # booking 2: any amount, or by chance the payment's
            data = build([(1, "kk", date(2026, 1, 3), 1200.34, {"cat": "Miete", "iban": "DE99", "purpose": "Miete Januar #kontor-tx-2"}),
                          (2, "vd", date(2026, 1, 10), other, {"purpose": "Auszahlung"})])
            g = data["Muster GbR"]
            self.assertAddsUp(data)
            self.assertEqual({(s["name"], z["row"]): z["amounts"]["2026-01"] for s in g["cashflow"]["sections"] for z in s["rows"]},
                             {("income", "Vermietung"): 1200.34, ("valuation", "Verkäuferdarlehen"): other}, other)
        # a category on a bank's booking in a loan account (a fee), with a mark in its text or without: the same rows
        fee = lambda purpose: build([(1, "giro", date(2026, 1, 3), 3000.0, {"cat": "Gehalt"}),
                                     (2, "darl", date(2026, 1, 15), -80.55, {"cat": "Gebühren", "iban": "DE98", "purpose": purpose})])
        with_mark, without = fee("Kontoführung #kontor-x-1"), fee("Kontoführung")
        self.assertAddsUp(with_mark)
        got = lambda data: {(s["name"], z["row"]): z["amounts"]["2026-01"] for s in data["Privat"]["cashflow"]["sections"] for z in s["rows"]}
        self.assertEqual(got(with_mark), got(without))
        self.assertEqual(got(with_mark), {("income", "Arbeitseinkommen"): 3000.0, ("expenses", "Beratung & Gebühren"): -80.55, ("financing", "Darlehen Hausbau / Aufnahme"): 80.55})
        # the test itself: Kontor's own booking, a payment (the other side's account, or a booking text), a value adjustment
        mk = lambda **k: Tx(**dict(dict(id=1, account_uuid="a", booking_date=date(2026, 1, 1), value_date=None, amount=1.0, currency="EUR", name="n"), **k))
        own, sent, text = mk(purpose="Wert · #kontor-wert-20260101-1"), mk(purpose="x #kontor-wert-20260101-1", counter_iban="DE99"), mk(purpose="#kontor-tx-5", booking_text="Gutschrift")
        self.assertEqual([(kontor_made(t), own_booking(t), own_marks(t)) for t in (own, sent, text, mk(purpose="ohne"))],
                         [(True, True, ["#kontor-wert-20260101-1"]), (False, False, []), (False, False, []), (True, False, [])])
        self.assertEqual([report._value_adjustment(t) for t in (own, sent, text)], [True, False, False])

    def test_contribution_into_a_company_and_its_participation(self):
        cfg = {"companies": [{"area": "Muster GbR", "participation": "Beteiligung an Muster GbR"}]}
        data = build([(1, "giro", date(2026, 1, 5), 30000.0, {"cat": "Gehalt"}),
                      (2, "giro", date(2026, 2, 10), -10000.0, {"iban": "DE21", "cat": "Umbuchung"}),
                      (3, "kk", date(2026, 2, 10), 10000.0, {"iban": "DE11"}),
                      (4, "stake", date(2026, 2, 28), 4900.0, {"purpose": "Wertanpassung · #kontor-wert-20260228-1"})], cfg)
        self.assertAddsUp(data)
        p, g = rows(data["Privat"]), rows(data["Muster GbR"])
        self.assertEqual(p["Einlage/Entnahme Muster GbR"]["amounts"]["2026-02"], -10000.0)
        self.assertFalse(p["Einlage/Entnahme Muster GbR"]["nw"])
        self.assertEqual(p["Beteiligung an Muster GbR"]["amounts"]["2026-02"], -5100.0)        # 4,900 worth for 10,000 paid in
        self.assertEqual(g["Einlagen/Entnahmen Gesellschafter"]["amounts"]["2026-02"], 10000.0)
        self.assertTrue(g["Einlagen/Entnahmen Gesellschafter"]["nw"])
        self.assertEqual(g["Einlagen/Entnahmen Gesellschafter"]["lbl"], ["cf_einlagen_gesellschafter"])

    def test_contribution_booked_against_your_capital_accounts(self):
        """Paid into a company of yours and booked against a manual account on both sides (your capital account at home, the
        partner's capital account in the company): the money went into that account -- no change in net worth, no change in
        value, whatever the category. Only the one booking of the opposite amount in that month; otherwise as before."""
        base = [(1, "giro", date(2026, 1, 5), 30000.0, {"cat": "Gehalt"})]
        four = lambda i, d, amt, cat: [(i, "giro", d, -amt, {"iban": "DE21", "cat": cat}), (i + 1, "stake", d, amt, {"cat": cat, "purpose": "Einlage"}),
                                      (i + 2, "kk", d, amt, {"iban": "DE11", "cat": cat}), (i + 3, "kap", d, -amt, {"cat": cat, "purpose": "Einlage"})]
        for cat in ("Umbuchung", "GbR A", ""):
            data = build(base + four(2, date(2026, 2, 10), 10000.0, cat) + four(10, date(2026, 4, 20), -2500.0, cat))      # in, then out
            self.assertAddsUp(data)
            p, g = rows(data["Privat"]), rows(data["Muster GbR"])
            z = p["Einlage/Entnahme Muster GbR / Beteiligung an Muster GbR"]
            self.assertEqual((z["amounts"]["2026-02"], z["amounts"]["2026-04"], z["nw"], z["lbl"], z["account"]),
                             (-10000.0, 2500.0, False, ["cf_einlage_auf", "Muster GbR", "Beteiligung an Muster GbR"], "stake"), cat)
            k = g["Einlage/Entnahme Privat / Kapitalkonto"]
            self.assertEqual((k["amounts"]["2026-02"], k["amounts"]["2026-04"], k["nw"]), (10000.0, -2500.0, False), cat)
            self.assertNotIn("Beteiligung an Muster GbR", p); self.assertNotIn("Kapitalkonto", g)         # no change in value
        # over a month end (paid on the 30th, booked or arrived on the 1st): the same, with the money in transit at the month end
        for amt in (4000.0, -4000.0):                                                     # paid in, taken out
            txs = base + [(60, "giro", date(2026, 1, 30), -amt, {"iban": "DE21"}), (61, "stake", date(2026, 1, 30), amt, {}),
                          (62, "kk", date(2026, 2, 2), amt, {"iban": "DE11"}), (63, "kap", date(2026, 1, 30), -amt, {"purpose": "gespiegelt"})]
            data = build(txs)
            self.assertAddsUp(data, allow=("ue_unterwegs",))
            g = data["Muster GbR"]
            k = rows(g)["Einlage/Entnahme Privat / Kapitalkonto"]
            self.assertEqual((k["amounts"]["2026-01"], k["amounts"]["2026-02"], k["nw"]), (0.0, amt, False), amt)
            self.assertNotIn("Kapitalkonto", rows(g))                                     # no change in value
            tr_row = next(r for r in g["balance"]["rows"] if r["id"] == "transit")
            self.assertEqual((tr_row["amounts"]["2026-01"], tr_row["amounts"]["2026-02"]), (amt, 0.0), amt)
            self.assertEqual(round(g["balance"]["net_worth"]["2026-01"] - g["balance"]["net_worth"]["2025-12"] if "2025-12" in g["balance"]["net_worth"] else 0.0, 2), 0.0)
        # without the counter-booking near it: as before (leaves the net worth, its own change in value) -- of two at different
        # distances the nearer one counts; two alike on the same day (same account and amount): it goes into one of them, which
        # one makes no difference (3.16.58; before, neither took it)
        txs = base + four(2, date(2026, 2, 10), 10000.0, "Umbuchung")
        later = [x if x[0] != 3 else (3, "stake", date(2026, 3, 2), 10000.0, x[4]) for x in txs]
        twice = txs + [(9, "stake", date(2026, 2, 10), 10000.0, {"purpose": "Einlage"}), (8, "stake", date(2026, 2, 25), -10000.0, {})]
        nearer = txs + [(9, "stake", date(2026, 2, 12), 10000.0, {"purpose": "Einlage"}), (8, "stake", date(2026, 2, 25), -10000.0, {})]
        self.assertFalse(rows(build(nearer)["Privat"])["Einlage/Entnahme Muster GbR / Beteiligung an Muster GbR"]["nw"])
        data = build(later)
        self.assertAddsUp(data)
        p = rows(data["Privat"])
        self.assertTrue(p["Einlage/Entnahme Muster GbR"]["nw"]); self.assertIn("Beteiligung an Muster GbR", p)
        data = build(twice)
        self.assertAddsUp(data)
        p = rows(data["Privat"])
        self.assertEqual(p["Einlage/Entnahme Muster GbR / Beteiligung an Muster GbR"]["amounts"]["2026-02"], -10000.0)
        self.assertNotIn("Einlage/Entnahme Muster GbR", p)
        # two payments of that amount (to the children, to the company) and one booking: the one tied to it by name takes it
        data = build(base + four(2, date(2026, 2, 10), 1000.0, "Umbuchung") + [(30, "giro", date(2026, 2, 9), -1000.0, {"iban": "DE31"}),
                                                                                  (31, "kind", date(2026, 2, 9), 1000.0, {"iban": "DE11"})])
        self.assertAddsUp(data)
        p = rows(data["Privat"])
        self.assertEqual(p["Einlage/Entnahme Muster GbR / Beteiligung an Muster GbR"]["amounts"]["2026-02"], -1000.0)
        self.assertTrue(p["Einlage/Entnahme Kinder"]["nw"]); self.assertNotIn("Einlage/Entnahme Kinder / Beteiligung an Muster GbR", p)
        # mirrored: your capital account keeps the day you paid (Thursday before Easter), the company's money came on Tuesday
        # -- up to a week apart it is the same contribution; more than that, not
        for gap, linked in ((5, True), (7, True), (8, False)):
            d0 = date(2026, 4, 2)
            txs = base + [(70, "giro", d0, -3000.0, {"iban": "DE21"}), (71, "stake", d0, 3000.0, {}),
                          (72, "kk", d0 + timedelta(days=gap), 3000.0, {"iban": "DE11"}), (73, "kap", d0, -3000.0, {"purpose": "gespiegelt"})]
            data = build(txs)
            self.assertAddsUp(data)
            self.assertEqual("Einlage/Entnahme Privat / Kapitalkonto" in rows(data["Muster GbR"]), linked, gap)
        # the same amount every week, each booked on its day: all linked
        weekly = [x for i, d in enumerate((date(2026, 3, 2), date(2026, 3, 9), date(2026, 3, 16), date(2026, 3, 23))) for x in four(80 + 4 * i, d, 500.0, "Umbuchung")]
        data = build(base + weekly)
        self.assertAddsUp(data)
        self.assertEqual(rows(data["Privat"])["Einlage/Entnahme Muster GbR / Beteiligung an Muster GbR"]["amounts"]["2026-03"], -2000.0)
        self.assertEqual(rows(data["Muster GbR"])["Einlage/Entnahme Privat / Kapitalkonto"]["amounts"]["2026-03"], 2000.0)
        self.assertNotIn("Beteiligung an Muster GbR", rows(data["Privat"]))
        # rent of the same amount to the company (paid for something) claims nothing
        data = build(base + four(2, date(2026, 2, 10), 1000.0, "Umbuchung") + [(60, "giro", date(2026, 2, 8), -1000.0, {"iban": "DE21", "cat": "Wohnen\\Miete"}),
                                                                                  (61, "kk", date(2026, 2, 8), 1000.0, {"iban": "DE11", "purpose": "Miete"})])
        self.assertAddsUp(data)
        p = rows(data["Privat"])
        self.assertEqual((p["Einlage/Entnahme Muster GbR / Beteiligung an Muster GbR"]["amounts"]["2026-02"], p["Wohnen"]["amounts"]["2026-02"]), (-1000.0, -1000.0))
        # a bank account is never the other side (a loan the company paid into directly), nor a car
        data = build(base + [(40, "giro", date(2026, 2, 9), -800.0, {"iban": "DE31"}), (41, "kind", date(2026, 2, 9), 800.0, {"iban": "DE11"}),
                             (42, "darl", date(2026, 2, 10), 800.0, {"purpose": "Sondertilgung"}), (43, "auto", date(2026, 2, 10), 800.0, {})])
        self.assertAddsUp(data)
        self.assertTrue(rows(data["Privat"])["Einlage/Entnahme Kinder"]["nw"])
        # with a participation set up (Kontor keeps its value) and your capital account kept beside it: the money went into that
        cfg = {"companies": [{"area": "Muster GbR", "participation": "Beteiligung an Muster GbR"}]}
        data = build(base + [(50, "giro", date(2026, 2, 10), -10000.0, {"iban": "DE21"}), (51, "ford", date(2026, 2, 10), 10000.0, {"purpose": "Einlage Muster GbR"}),
                             (52, "kk", date(2026, 2, 10), 10000.0, {"iban": "DE11"}), (53, "kap", date(2026, 2, 10), -10000.0, {})], cfg)
        self.assertAddsUp(data)
        p = rows(data["Privat"])
        self.assertFalse(p["Einlage/Entnahme Muster GbR / Darlehen an Freund"]["nw"])
        self.assertNotIn("Darlehen an Freund", p); self.assertNotIn("Beteiligung an Muster GbR", p)
        # planning: a contribution planned on such a row moves the account, no change in value is made up
        ds = build(base + four(2, date(2026, 2, 10), 10000.0, "Umbuchung"))
        for name, row, sec in (("Privat", "Einlage/Entnahme Muster GbR / Beteiligung an Muster GbR", "investing"),
                               ("Muster GbR", "Einlage/Entnahme Privat / Kapitalkonto", "financing")):
            d = ds[name]
            report.apply_plan(d, {"rows": {sec + "/" + row: {"method": "none", "amounts": {"2026-08": -5000.0 if sec == "investing" else 5000.0}}}}, core.merged_config({}))
            self.assertAlmostEqual(d["cashflow"]["sums"]["2026-08"]["valuation"], 0.0, 2, name)

        # one with, one without in the same month: two rows, each right
        data = build(base + four(2, date(2026, 2, 10), 10000.0, "Umbuchung") + [(20, "giro", date(2026, 2, 20), -700.0, {"iban": "DE21"}),
                                                                                   (21, "kk", date(2026, 2, 20), 700.0, {"iban": "DE11"})])
        self.assertAddsUp(data)
        p, g = rows(data["Privat"]), rows(data["Muster GbR"])
        self.assertEqual((p["Einlage/Entnahme Muster GbR"]["amounts"]["2026-02"], p["Einlage/Entnahme Muster GbR"]["nw"]), (-700.0, True))
        self.assertEqual(g["Einlagen/Entnahmen Gesellschafter"]["amounts"]["2026-02"], 700.0)

    def test_contribution_over_a_month_end_each_side_on_its_bank_day(self):
        """As the account mirror books a payment: each capital account on the day its own bank account moved -- paid in, your
        capital account on 30.01. (your Giro), the company's on 02.02. (its account); taken out, the other way round. Every
        month end of both areas adds up without money in transit (what is on its way is in neither company), the payment is a
        contribution or withdrawal against the capital account in its month, and no net worth changes."""
        base = [(1, "giro", date(2026, 1, 5), 30000.0, {"cat": "Gehalt"})]
        for amt in (4000.0, -4000.0):
            first, then = (date(2026, 1, 30), date(2026, 2, 2)) if amt > 0 else (date(2026, 2, 2), date(2026, 1, 30))
            txs = base + [(60, "giro", first, -amt, {"iban": "DE21"}), (61, "stake", first, amt, {"purpose": "Einlage"}),
                          (62, "kk", then, amt, {"iban": "DE11"}), (63, "kap", then, -amt, {"purpose": "gespiegelt"})]
            data = build(txs)
            self.assertAddsUp(data)
            p, g = rows(data["Privat"]), rows(data["Muster GbR"])
            mk = lambda d: "%04d-%02d" % (d.year, d.month)
            z, k = p["Einlage/Entnahme Muster GbR / Beteiligung an Muster GbR"], g["Einlage/Entnahme Privat / Kapitalkonto"]
            self.assertEqual((z["amounts"][mk(first)], z["nw"], k["amounts"][mk(then)], k["nw"]), (-amt, False, amt, False), amt)
            self.assertNotIn("Kapitalkonto", g); self.assertNotIn("Beteiligung an Muster GbR", p)        # no change in value
            for ds in data.values():
                self.assertFalse([r for r in ds["balance"]["rows"] if r["id"] == "transit"], (amt, ds["area"]["name"]))
            nw = data["Muster GbR"]["balance"]["net_worth"]                 # its money and the debt to you, on one day
            self.assertTrue(nw and all(abs(v or 0.0) < 0.005 for v in nw.values()), (amt, nw))

    def test_without_participation_a_contribution_leaves_the_net_worth(self):
        data = build([(1, "giro", date(2026, 1, 5), 30000.0, {"cat": "Gehalt"}),
                      (2, "giro", date(2026, 2, 10), -10000.0, {"iban": "DE21"}),
                      (3, "kk", date(2026, 2, 10), 10000.0, {"iban": "DE11"})],
                     {"companies": [{"area": "Muster GbR"}], "account_mirrors": [{"a": "Darlehen an Freund", "b": "Verkäuferdarlehen", "from_date": "all"}]})
        self.assertAddsUp(data)
        self.assertTrue(rows(data["Privat"])["Einlage/Entnahme Muster GbR"]["nw"])

    def test_transfer_to_another_area(self):
        data = build([(1, "giro", date(2026, 1, 5), 3000.0, {"cat": "Gehalt"}),
                      (2, "giro", date(2026, 2, 3), -200.0, {"iban": "DE31", "cat": "Umbuchung"}),
                      (3, "kind", date(2026, 2, 3), 200.0, {"iban": "DE11", "cat": "Umbuchung"})])
        self.assertAddsUp(data)
        self.assertEqual(rows(data["Privat"])["Einlage/Entnahme Kinder"]["amounts"]["2026-02"], -200.0)
        self.assertEqual(rows(data["Kinder"])["Einlage/Entnahme Privat"]["amounts"]["2026-02"], 200.0)
        for ds in data.values():
            self.assertNotIn("expenses", [s["name"] for s in ds["cashflow"]["sections"] if s["rows"] and s["name"] != "income"])

    def test_between_areas_paid_for_something_counts_by_category(self):
        # a salary from your own company, rent to your own partnership: income and expense, not a contribution or withdrawal
        data = build([(1, "kk", date(2026, 2, 3), -4000.0, {"iban": "DE11", "name": "Inhaber", "purpose": "Gehalt Februar"}),
                      (2, "giro", date(2026, 2, 3), 4000.0, {"iban": "DE21", "cat": "Gehalt"}),
                      (3, "giro", date(2026, 2, 5), -900.0, {"iban": "DE21", "cat": "Wohnen\\Miete"}),
                      (4, "kk", date(2026, 2, 5), 900.0, {"iban": "DE11", "purpose": "Miete Februar"}),
                      (5, "giro", date(2026, 2, 7), -500.0, {"iban": "DE21", "purpose": "Einlage"}),
                      (6, "kk", date(2026, 2, 7), 500.0, {"iban": "DE11", "purpose": "Einlage"}),
                      (7, "giro", date(2026, 2, 9), -50.0, {"iban": "DE21", "cat": "Umbuchung"}),
                      (8, "kk", date(2026, 2, 9), 50.0, {"iban": "DE11", "cat": "Umbuchung"})])
        self.assertAddsUp(data)
        p, g = rows(data["Privat"]), rows(data["Muster GbR"])
        self.assertEqual((p["Arbeitseinkommen"]["amounts"]["2026-02"], p["Wohnen"]["amounts"]["2026-02"]), (4000.0, -900.0))
        self.assertEqual(p["Einlage/Entnahme Muster GbR"]["amounts"]["2026-02"], -550.0)          # only what was paid for nothing
        self.assertEqual((g["Personal"]["amounts"]["2026-02"], g["Vermietung"]["amounts"]["2026-02"]), (-4000.0, 900.0))   # by its words (estimated)
        self.assertEqual(g["Personal"]["details"][0]["category"], "")
        self.assertEqual(g["Einlagen/Entnahmen Gesellschafter"]["amounts"]["2026-02"], 550.0)
        # a category that does not clearly name income or an expense ("Einlage", anything unknown), and the name of your own
        # company ("Zahnarztpraxis", "Hotel"), change nothing: a contribution or withdrawal -- unless you chose a position
        txs = [(1, "giro", date(2026, 2, 3), -10000.0, {"iban": "DE21", "cat": "Einlage", "name": "Hotel Muster GbR"}),
               (2, "kk", date(2026, 2, 3), 10000.0, {"iban": "DE11", "cat": "Privat\\Entnahmen und Einlagen", "name": "Zahnarzt"}),
               (3, "kk", date(2026, 2, 5), -5000.0, {"iban": "DE11", "name": "Zahnarztpraxis Inhaber"}),
               (4, "giro", date(2026, 2, 5), 5000.0, {"iban": "DE21", "name": "Hotel Muster GbR"})]
        data = build(txs)
        self.assertAddsUp(data)
        p, g = rows(data["Privat"]), rows(data["Muster GbR"])
        self.assertEqual(p["Einlage/Entnahme Muster GbR"]["amounts"]["2026-02"], -5000.0)
        self.assertEqual(g["Einlagen/Entnahmen Gesellschafter"]["amounts"]["2026-02"], 5000.0)
        self.assertFalse({"Sonstige Ausgaben", "Sonstige Einnahmen", "Erstattungen", "Freizeit & Reisen"} & (set(p) | set(g)))
        # named for the positions page: categories Kontor does not know and you did not place (between areas they stay contributions)
        # ("Einlage", "Entnahmen und Einlagen": Kontor knows them now -- contributions and withdrawals, so nothing unsure)
        self.assertEqual((data["Privat"]["cashflow"]["uncertain"], data["Muster GbR"]["cashflow"]["uncertain"]), ({}, {}))
        data = build(txs, {"cashflow": {"positions": {"Einlage": "other_expenses"}}})
        self.assertNotIn("Einlage", data["Privat"]["cashflow"]["uncertain"])         # your choice: no longer unsure
        self.assertEqual(rows(data["Privat"])["Sonstige Ausgaben"]["amounts"]["2026-02"], -10000.0)
        # the same category on both sides: income for one area, an expense for the other (the direction within the area)
        data = build([(1, "kk", date(2026, 2, 3), -4000.0, {"iban": "DE11", "cat": "Gehalt"}), (2, "giro", date(2026, 2, 3), 4000.0, {"iban": "DE21", "cat": "Gehalt"}),
                      (3, "kk", date(2026, 2, 4), -9000.0, {"cat": "Gehalt", "name": "Mitarbeiter"}),
                      (4, "giro", date(2026, 2, 5), -300.0, {"iban": "DE21", "purpose": "Zinsen Darlehen"}), (5, "kk", date(2026, 2, 5), 300.0, {"iban": "DE11", "purpose": "Zinsen Darlehen"})])
        self.assertAddsUp(data)
        p, g = rows(data["Privat"]), rows(data["Muster GbR"])
        self.assertEqual((p["Arbeitseinkommen"]["amounts"]["2026-02"], g["Personal"]["amounts"]["2026-02"]), (4000.0, -13000.0))
        self.assertEqual((p["Zinsen"]["amounts"]["2026-02"], g["Kapitalerträge"]["amounts"]["2026-02"]), (-300.0, 300.0))

    def test_transfers_need_no_category(self):
        import categorize as C
        txs = [(1, "giro", date(2026, 2, 3), -200.0, {"iban": "DE12"}), (2, "tg", date(2026, 2, 3), 200.0, {"iban": "DE11"}),
               (3, "giro", date(2026, 2, 5), -700.0, {"name": "Freund"}), (4, "ford", date(2026, 2, 6), 700.0, {"name": "Freund"}),
               (5, "giro", date(2026, 2, 8), -30.0, {"name": "Laden"})]
        txs += [(6, "giro", date(2026, 2, 9), -400.0, {"iban": "DE21"}), (7, "kk", date(2026, 2, 9), 400.0, {"iban": "DE11"})]   # to another area
        led = make_ledger(txs)
        datasets(led)                                                        # the report finds the counter-booking in the manual account
        banks = {k for k, v in ACCOUNTS.items() if v[2] == "cash"}
        area_of = {k: v[1] for k, v in ACCOUNTS.items()}
        off = C.open_items(C.empty(), led, area_of, banks=banks)
        # between two areas a category matters (salary or contribution?): those stay in the list
        self.assertEqual(sorted(i for g in off["groups"] for i in g["ids"]), [5, 6, 7])
        self.assertEqual(C.stats(C.empty(), led, banks, area_of)["total"], {"without": 3})
        self.assertEqual({u["account"] for g in off["groups"] for u in g["transactions"]}, {"Giro", "Kontokorrent"})

    def test_offline_booking_paired_by_amount(self):
        # a loan to a friend: paid from the bank account, booked by hand in the offline receivable two days later
        data = build([(1, "giro", date(2026, 1, 5), 3000.0, {"cat": "Gehalt"}),
                      (2, "giro", date(2026, 2, 3), -700.0, {"name": "Freund"}),
                      (3, "ford", date(2026, 2, 5), 700.0, {"name": "Freund"}),
                      (4, "giro", date(2026, 2, 6), -700.0, {"cat": "Lebensmittel"}),           # an expense never pairs
                      (5, "auto", date(2026, 2, 7), 700.0, {"purpose": "Zuschreibung"})])
        self.assertAddsUp(data)
        r = rows(data["Privat"])
        self.assertEqual(r["Darlehen an Freund / Rückzahlung"]["amounts"]["2026-02"], -700.0)
        self.assertEqual(r["Lebenshaltung"]["amounts"]["2026-02"], -700.0)
        self.assertEqual(r["Auto"]["amounts"]["2026-02"], 700.0)

    def test_purchase_costs_are_saving_and_go_into_no_depot(self):
        """The costs of buying a property (land transfer tax, notary) belong to the purchase: saving, not housing -- and without
        a target account of your choosing they leave the net worth Kontor sees ("no account in MoneyMoney") instead of being
        paid into the area's only depot (3.17.85: "Sparen & Anlegen / Kaufnebenkosten" counted under Wohnen; then as the
        depot's money). Booked by hand into the property's account, they are part of its value."""
        for cat in ("Sparen & Anlegen / Kaufnebenkosten", "Grunderwerbsteuer"):
            data = build([(1, "giro", date(2026, 1, 5), 30000.0, {"cat": "Gehalt"}),
                          (2, "giro", date(2026, 3, 5), -20000.0, {"cat": cat, "name": "Finanzamt"})])
            self.assertAddsUp(data)
            r = {k: sum(v["amounts"].values()) for k, v in rows(data["Privat"]).items()}
            self.assertEqual(r, {"Arbeitseinkommen": 30000.0, cat.replace("\\", " / ") + " → extern": -20000.0}, cat)
            sv = data["Privat"]["cashflow"]["saving_recipients"]            # the table of recipients: "automatic: no account"
            self.assertEqual([(a["auto_how"], a["auto_target"]) for a in sv], [("external", None)], cat)
        # ... your choice of an account still counts (a category's target account): no longer "external"
        data = build([(1, "giro", date(2026, 1, 5), 30000.0, {"cat": "Gehalt"}),
                      (2, "giro", date(2026, 3, 5), -20000.0, {"cat": "Sparen & Anlegen / Kaufnebenkosten", "name": "Finanzamt"})],
                     {"cashflow": {"category_to_account": {"Sparen & Anlegen\\Kaufnebenkosten": "Depot"}}})
        self.assertNotIn("Sparen & Anlegen / Kaufnebenkosten → extern", rows(data["Privat"]))

    def test_deposit_kept_counts_in_its_category(self):
        # a rent deposit as a manual receivable: paid, then paid back less what the landlord kept for service charges -- booked
        # out of the receivable by hand under the category it paid for. The same for a tenant's deposit held (a debt).
        data = build([(1, "giro", date(2025, 12, 5), 3000.0, {"cat": "Gehalt"}),
                      (2, "giro", date(2026, 1, 10), -1500.0, {"cat": "Umbuchung"}),
                      (3, "ford", date(2026, 1, 10), 1500.0, {"purpose": "Mietkaution"}),
                      (4, "giro", date(2026, 4, 2), 1300.0, {"cat": "Umbuchung"}),
                      (5, "ford", date(2026, 4, 2), -1300.0, {"purpose": "Rückzahlung Mietkaution"}),
                      (6, "ford", date(2026, 4, 2), -200.0, {"purpose": "Einbehalt Nebenkosten", "cat": "Wohnen / Nebenkosten"}),
                      (7, "ford", date(2026, 4, 3), -50.0, {"purpose": "Einbehalt"}),                          # no category: a change of value
                      (8, "ford", date(2026, 4, 4), -30.0, {"purpose": "Wert · #kontor-wert-20260404-1", "cat": "Wohnen"}),   # Kontor's own
                      (9, "ford", date(2026, 4, 5), -20.0, {"cat": "Umbuchung"}),                             # a transfer keeps its way
                      (10, "giro", date(2026, 1, 15), 1000.0, {"cat": "Umbuchung"}),
                      (11, "kredit", date(2026, 1, 15), -1000.0, {"purpose": "Kaution Mieter"}),
                      (12, "kredit", date(2026, 5, 6), 150.0, {"purpose": "Einbehalt Schaden", "cat": "Sonstige Einnahmen"}),
                      (13, "kredit", date(2026, 5, 30), -40.0, {"purpose": "Q2", "cat": "Darlehen / Zinsen"}),         # interest by its category
                      (14, "auto", date(2026, 3, 1), 9000.0, {"purpose": "Kaufpreis"}),
                      (15, "auto", date(2026, 6, 2), -300.0, {"purpose": "Hagelschaden", "cat": "Mobilität"})])      # any account
        self.assertAddsUp(data)
        p = data["Privat"]
        r = rows(p)
        self.assertEqual(r["Wohnen"]["amounts"]["2026-04"], -200.0)
        self.assertEqual({m: v for m, v in r["Darlehen an Freund / Rückzahlung"]["amounts"].items() if v}, {"2026-01": -1500.0, "2026-04": 1500.0})
        self.assertEqual(rows(p, "valuation")["Darlehen an Freund"]["amounts"]["2026-04"], -100.0)
        self.assertEqual(r["Sonstige Einnahmen"]["amounts"]["2026-05"], 150.0)
        self.assertFalse(r["Privatkredit / Tilgung"]["nw"])
        self.assertEqual(r["Privatkredit / Zinsen"]["amounts"]["2026-05"], -40.0)
        self.assertEqual(r["Privatkredit / Tilgung"]["amounts"]["2026-05"], -110.0)
        self.assertNotIn("Privatkredit", rows(p, "valuation"))
        self.assertEqual((r["Mobilität"]["amounts"]["2026-06"], rows(p, "investing")["Auto"]["amounts"]["2026-06"]), (-300.0, 300.0))
        self.assertEqual(rows(p, "valuation")["Auto"]["amounts"]["2026-06"], 0.0)
        # a click on the expense shows the booking; the receivable's side does not list it a second time
        self.assertEqual(p["cashflow"]["cf_ids"]["expenses\u001fWohnen"]["2026-04"], [6])

    def test_pending_refund_and_missing_counterpart(self):
        data = build([(1, "giro", date(2026, 1, 5), 3000.0, {"cat": "Gehalt"}),
                      (2, "giro", date(2026, 2, 3), -100.0, {"cat": "Lebensmittel"}),
                      (3, "giro", date(2026, 2, 9), 30.0, {"cat": "Lebensmittel", "name": "Erstattung"}),
                      (4, "giro", date(2026, 6, 19), -999.0, {"cat": "Lebensmittel", "booked": False}),     # pending: not yet
                      (5, "giro", date(2026, 3, 2), -250.0, {"iban": "DE12"}),                              # Tagesgeld: missing
                      (6, "giro", date(2026, 3, 4), -80.0, {"cat": "Umbuchung"})])                          # no counterpart
        self.assertAddsUp(data)
        r = rows(data["Privat"])
        self.assertEqual(r["Lebenshaltung"]["amounts"]["2026-02"], -70.0)
        self.assertEqual(r["Lebenshaltung"]["amounts"]["2026-06"], 0.0)
        self.assertEqual(r["Umbuchung nach Tagesgeld ohne Gegenbuchung"]["amounts"]["2026-03"], -250.0)
        self.assertEqual(r["Umbuchung ohne erkannten Partner"]["amounts"]["2026-03"], -80.0)
        self.assertTrue(any("Umbuchung" in w for w in data["Privat"]["warnings"]))

    def test_transfers_by_category_days_apart_and_undone_on_one_account(self):
        # PayPal books on the day, the bank days later: both marked as transfers -> a pair up to a week apart
        data = build([(1, "giro", date(2026, 1, 5), 3000.0, {"cat": "Gehalt"}),
                      (2, "tg", date(2026, 3, 13), 4.2, {"cat": "Umbuchung", "name": "Bank Account (direct debit)"}),
                      (3, "giro", date(2026, 3, 17), -4.2, {"cat": "Umbuchung", "name": "Zahldienst"}),       # 4 days
                      (4, "tg", date(2026, 2, 27), 624.0, {"cat": "Umbuchung"}),
                      (5, "giro", date(2026, 3, 3), -624.0, {"cat": "Umbuchung"}),                         # over the month end
                      (6, "tg", date(2026, 4, 1), 9.0, {"cat": "Umbuchung"}),
                      (7, "giro", date(2026, 4, 10), -9.0, {"cat": "Umbuchung"}),                          # 9 days: too far apart
                      (12, "tg", date(2026, 4, 14), 7.0, {"cat": "Umbuchung"}),
                      (13, "giro", date(2026, 4, 18), -7.0, {"cat": "Lebensmittel"}),                      # one side only: 3 days at most
                      # a top-up booked back on the same account in the same month: together nothing
                      (8, "giro", date(2026, 5, 16), -3000.0, {"cat": "Umbuchung"}),
                      (9, "giro", date(2026, 5, 16), 3000.0, {"cat": "Umbuchung"}),
                      # a deposit paid back the next month: away over the month end -- stays unclear
                      (10, "giro", date(2026, 5, 24), -1000.0, {"cat": "Umbuchung"}),
                      (11, "giro", date(2026, 6, 5), 1000.0, {"cat": "Umbuchung"})])
        self.assertAddsUp(data)
        p = data["Privat"]
        ids = {mk: sorted(v) for mk, v in p["cashflow"]["cf_ids"]["unclear\u001fUmbuchung ohne erkannten Partner"].items()}
        self.assertEqual(ids, {"2026-04": [6, 7, 12], "2026-05": [10], "2026-06": [11]})
        transit = next(r for r in p["balance"]["rows"] if r["id"] == "transit")
        self.assertEqual(transit["amounts"]["2026-02"], -624.0)                    # booked on PayPal, not yet at the bank

    def test_transfer_pairs_closest_first(self):
        unclear = lambda data: {mk: sorted(v) for mk, v in data["Privat"]["cashflow"]["cf_ids"].get("unclear\u001fUmbuchung ohne erkannten Partner", {}).items()}
        transit = lambda data, mk: next((r["amounts"][mk] for r in data["Privat"]["balance"]["rows"] if r["id"] == "transit"), 0.0)      # no row: nothing in transit
        base = [(1, "giro", date(2026, 1, 5), 3000.0, {"cat": "Gehalt"})]
        # a closer booking keeps its counterpart: the one a week before stays unclear (nothing in transit at the month end)
        d = build(base + [(2, "tg", date(2026, 2, 28), 9.0, {"cat": "Umbuchung"}), (3, "tg", date(2026, 3, 6), 9.0, {"cat": "Umbuchung"}),
                          (4, "giro", date(2026, 3, 7), -9.0, {"cat": "Umbuchung"})])
        self.assertAddsUp(d); self.assertEqual(unclear(d), {"2026-02": [2]}); self.assertEqual(transit(d, "2026-02"), 0.0)
        # booked back the same day on the same account: that pair first, the other account's booking stays unclear
        d = build(base + [(2, "giro", date(2026, 5, 16), -3000.0, {"cat": "Umbuchung"}), (3, "giro", date(2026, 5, 16), 3000.0, {"cat": "Umbuchung"}),
                          (4, "tg", date(2026, 5, 20), 3000.0, {"cat": "Umbuchung"})])
        self.assertAddsUp(d); self.assertEqual(unclear(d), {"2026-05": [4]})
        # a week apart still pairs, eight days do not; two out against one in: the closer one
        d = build(base + [(2, "tg", date(2026, 3, 2), 5.0, {"cat": "Umbuchung"}), (3, "giro", date(2026, 3, 9), -5.0, {"cat": "Umbuchung"}),
                          (4, "tg", date(2026, 4, 1), 6.0, {"cat": "Umbuchung"}), (5, "giro", date(2026, 4, 9), -6.0, {"cat": "Umbuchung"}),
                          (6, "giro", date(2026, 4, 20), -8.0, {"cat": "Umbuchung"}), (7, "giro", date(2026, 4, 27), -8.0, {"cat": "Umbuchung"}),
                          (8, "tg", date(2026, 4, 25), 8.0, {"cat": "Umbuchung"})])
        self.assertAddsUp(d); self.assertEqual(unclear(d), {"2026-04": [4, 5, 6]})
        # undone on an account that is no bank account (a loan, an asset): together nothing as well
        d = build(base + [(2, "kredit", date(2026, 6, 3), -400.0, {"cat": "Umbuchung"}), (3, "kredit", date(2026, 6, 9), 400.0, {"cat": "Umbuchung"})])
        self.assertAddsUp(d); self.assertEqual(unclear(d), {}); self.assertNotIn("Privatkredit", rows(d["Privat"]))
        # in from one counterparty, out to another: no booking back -- both stay unclear
        d = build(base + [(2, "giro", date(2026, 6, 1), 500.0, {"cat": "Umbuchung", "iban": "DE90"}), (3, "giro", date(2026, 6, 20), -500.0, {"cat": "Umbuchung", "iban": "DE91"})])
        self.assertAddsUp(d); self.assertEqual(unclear(d), {"2026-06": [2, 3]})

    def test_two_equal_payments_each_find_their_booking(self):
        # two repayments of the same amount to a friend, three days apart, each booked by hand on the loan a day or two later:
        # both pair -- the second payment (equally close to both bookings) does not take the first one's only counterpart
        # (found by new random cases, seeds 377654401 and 357881360: one payment stayed "without category", and a transfer to the
        # children's area claimed the booking left over)
        base = [(1, "giro", date(2026, 6, 2), -12.5, {"name": "Freund"}), (2, "kredit", date(2026, 6, 4), 12.5, {"name": "Freund"}),
                (3, "giro", date(2026, 6, 5), -12.5, {"name": "Freund"}), (4, "kredit", date(2026, 6, 6), 12.5, {"name": "Freund"})]
        for extra in ([], [(5, "giro", date(2026, 6, 6), -12.5, {"iban": "DE31", "cat": "Umbuchung"}),
                           (6, "kind", date(2026, 6, 9), 12.5, {"iban": "DE11", "cat": "Umbuchung"})]):
            d = build(base + extra); p = rows(d["Privat"])
            self.assertAddsUp(d, allow=("ue_unterwegs",))
            self.assertAlmostEqual(p["Privatkredit / Tilgung"]["amounts"]["2026-06"], -25.0, 2, extra)
            self.assertNotIn("Ohne Kategorie", p, extra)
            if extra:          # the children's area: what one pays, the other receives -- the transfer between the two bank accounts
                self.assertEqual(p["Einlage/Entnahme Kinder"]["amounts"]["2026-06"], -12.5)
                self.assertNotIn("Einlage/Entnahme Kinder / Privatkredit / Tilgung", p)
                self.assertEqual(rows(d["Kinder"])["Einlage/Entnahme Privat"]["amounts"]["2026-06"], 12.5)
        # the same with two loans: paid on the 18th and the 21st, each booked two days later -- not the second payment with the
        # booking of the 20th (one day apart, but before it was paid) and the other two alone
        d = build([(1, "giro", date(2026, 5, 18), -250.0, {"name": "Freund"}), (2, "kredit", date(2026, 5, 20), 250.0, {"name": "Freund"}),
                   (3, "giro", date(2026, 5, 21), -250.0, {"name": "Freund"}), (4, "ford", date(2026, 5, 23), 250.0, {"name": "Freund"})])
        p = rows(d["Privat"]); self.assertAddsUp(d); self.assertNotIn("Ohne Kategorie", p)
        self.assertEqual((p["Privatkredit / Tilgung"]["amounts"]["2026-05"], p["Darlehen an Freund / Rückzahlung"]["amounts"]["2026-05"]), (-250.0, -250.0))

    def test_best_pairs_are_worth_most(self):
        # the choice among possible pairs, against trying every choice: each pair worth PAIR_WORTH days less its gap
        # in all -- on random groups of bookings (money out and in
        # of one amount, a few days apart, on two accounts or booked back on one, numbered at random, several groups at once)
        from itertools import combinations
        from model import Tx
        rnd = random.Random(7)
        for _ in range(600):
            ids = rnd.sample(range(1, 400), 12)
            mk_tx = lambda acc, amt: Tx(id=ids.pop(), account_uuid=acc, booking_date=date(2026, 6, 1) + timedelta(rnd.randrange(14)), value_date=None,
                                       amount=amt, currency="EUR")
            txs = [mk_tx("a", -5.0) for _ in range(rnd.randint(1, 4))] + [mk_tx(rnd.choice("abb"), 5.0) for _ in range(rnd.randint(1, 4))] \
                + [mk_tx("c", -7.0), mk_tx("d", 7.0)][:rnd.choice([0, 2])]
            cands = []
            for t in txs:
                for o in txs:
                    gap = abs((o.booking_date - t.booking_date).days)
                    if t.amount < 0 and o.amount == -t.amount and gap <= (13 if o.account_uuid == t.account_uuid else 3):
                        cands.append((gap, min(t.id, o.id), max(t.id, o.id), t, o))
                        cands.append((gap, min(t.id, o.id), max(t.id, o.id), o, t))          # found from both sides, as in pair_transfers
            got = report.best_pairs(cands)
            used = [i for p in got for i in (p[0].id, p[1].id)]
            self.assertEqual(len(used), len(set(used)))                                        # each booking at most once
            self.assertTrue(all(p[0].amount == -p[1].amount for p in got))
            edges = {(c[1], c[2]): c[0] - report.PAIR_WORTH for c in cands}
            best = 0
            for n in range(1, 6):
                for pick in combinations(edges, n):
                    if len({i for e in pick for i in e}) == 2 * n:
                        best = min(best, sum(edges[e] for e in pick))
            self.assertEqual(sum(edges[(min(p[0].id, p[1].id), max(p[0].id, p[1].id))] for p in got), best)
        # as before, the closest first: a group of more than PAIR_EXACT bookings, and one with a booking of 0.00
        chain = [Tx(id=i, account_uuid="a" if i % 2 else "b", booking_date=date(2026, 1, 1) + timedelta(i), value_date=None, amount=-5.0 if i % 2 else 5.0,
                    currency="EUR") for i in range(1, report.PAIR_EXACT + 3)]
        cands = [(1, t.id, t.id + 1, t, chain[t.id]) for t in chain[:-1]]
        self.assertEqual([(a.id, b.id) for a, b in report.best_pairs(cands)], [(i, i + 1) for i in range(1, report.PAIR_EXACT + 2, 2)])
        z = [Tx(id=i, account_uuid="ab"[i % 2], booking_date=date(2026, 1, d), value_date=None, amount=0.0, currency="EUR") for i, d in ((1, 1), (2, 2), (3, 5), (4, 6))]
        cands = [(1, 1, 2, z[0], z[1]), (3, 2, 3, z[1], z[2]), (1, 3, 4, z[2], z[3])]
        self.assertEqual([(a.id, b.id) for a, b in report.best_pairs(cands)], [(1, 2), (3, 4)])

    def test_a_pair_on_one_day_is_not_split_up(self):
        # out on the 27th and the 3rd, in on the 3rd and the 9th: the two of the 3rd are a pair; the other two stay unclear --
        # not two pairs six days apart each, which would put money in transit at the end of April that went elsewhere
        unclear = lambda data: {mk: sorted(v) for mk, v in data["Privat"]["cashflow"]["cf_ids"].get("unclear\u001fUmbuchung ohne erkannten Partner", {}).items()}
        base = [(1, "giro", date(2026, 4, 1), 3000.0, {"cat": "Gehalt"})]
        for days in ((date(2026, 4, 27), date(2026, 5, 3), date(2026, 5, 3), date(2026, 5, 9)), (date(2026, 5, 4), date(2026, 5, 10), date(2026, 5, 10), date(2026, 5, 16))):
            d = build(base + [(2, "giro", days[0], -1000.0, {"cat": "Umbuchung"}), (3, "giro", days[1], -1000.0, {"cat": "Umbuchung"}),
                              (4, "tg", days[2], 1000.0, {"cat": "Umbuchung"}), (5, "tg", days[3], 1000.0, {"cat": "Umbuchung"})])
            self.assertEqual(unclear(d), {"2026-04": [2], "2026-05": [5]} if days[0].month == 4 else {"2026-05": [2, 5]}, days)
            self.assertFalse(any(r["id"] == "transit" and any(r["amounts"].values()) for r in d["Privat"]["balance"]["rows"]), days)

    def test_booked_back_on_one_account_only_among_what_is_left(self):
        # a booking back on one account never wins over a pair between two accounts: a top-up to the savings account and back
        # three weeks later, each arriving three days later -- two pairs, 50 in transit at the end of January (not two unclear)
        U = {"cat": "Umbuchung"}
        d = build([(1, "giro", date(2026, 1, 5), 3000.0, {"cat": "Gehalt"}), (2, "giro", date(2026, 1, 30), -50.0, dict(U)), (3, "tg", date(2026, 2, 2), 50.0, dict(U)),
                   (4, "tg", date(2026, 2, 20), -50.0, dict(U)), (5, "giro", date(2026, 2, 23), 50.0, dict(U))])
        self.assertAddsUp(d, allow=("ue_unterwegs",)); self.assertNotIn("Umbuchung ohne erkannten Partner", {k for k, z in rows(d["Privat"]).items() if any(z["amounts"].values())})
        self.assertEqual(next(r for r in d["Privat"]["balance"]["rows"] if r["id"] == "transit")["amounts"]["2026-01"], 50.0)
        # a repayment booked by hand the next day stays a repayment; money in two weeks later stays unclear (not "booked back")
        d = build([(1, "giro", date(2026, 3, 2), 3000.0, {"cat": "Gehalt"}), (2, "giro", date(2026, 3, 3), -500.0, dict(U)),
                   (3, "kredit", date(2026, 3, 4), 500.0, {"name": "Freund"}), (4, "giro", date(2026, 3, 17), 500.0, dict(U))])
        p = rows(d["Privat"])
        self.assertEqual(p["Privatkredit / Tilgung"]["amounts"]["2026-03"], -500.0); self.assertNotIn("Privatkredit", p)
        self.assertEqual(d["Privat"]["cashflow"]["cf_ids"]["unclear\u001fUmbuchung ohne erkannten Partner"], {"2026-03": [4]})

    def test_found_by_the_third_review(self):
        U = {"cat": "Umbuchung"}
        base = [(1, "giro", date(2026, 1, 5), 30000.0, {"cat": "Gehalt"})]
        # the booking in the account tied to the company beats one a day nearer in an account that is not (within PAIR_DAYS)
        d = build(base + [(2, "giro", date(2026, 2, 10), -10000.0, {"iban": "DE21"}), (3, "stake", date(2026, 2, 12), 10000.0, {"purpose": "Einlage"}),
                          (4, "ford", date(2026, 2, 11), 10000.0, {"name": "Freund"}), (5, "kk", date(2026, 2, 10), 10000.0, {"iban": "DE11"})])
        p = rows(d["Privat"])
        self.assertEqual(p["Einlage/Entnahme Muster GbR / Beteiligung an Muster GbR"]["amounts"]["2026-02"], -10000.0)
        self.assertFalse(any(v for v in p.get("Beteiligung an Muster GbR", {"amounts": {}})["amounts"].values()))
        # booked back the next day on one account: still no match for a pair between two accounts (no "transfer" bonus there)
        d = build([(1, "giro", date(2026, 3, 2), 3000.0, {"cat": "Gehalt"}), (2, "giro", date(2026, 3, 3), -500.0, dict(U)),
                   (3, "kredit", date(2026, 3, 4), 500.0, {"name": "Freund"}), (4, "giro", date(2026, 3, 4), 500.0, dict(U))])
        p = rows(d["Privat"]); self.assertEqual(p["Privatkredit / Tilgung"]["amounts"]["2026-03"], -500.0); self.assertNotIn("Privatkredit", p)
        # a booking kept for the payment to the company is no rival's other side itself: the savings transfer of the same day
        # (both "transfer") pairs with it, nothing unclear
        d = build(base + [(2, "tg", date(2026, 2, 10), -10000.0, dict(U)), (3, "stake", date(2026, 2, 10), 10000.0, dict(U, purpose="Einlage")),
                          (4, "giro", date(2026, 2, 13), -10000.0, {"iban": "DE21"}), (5, "kk", date(2026, 2, 13), 10000.0, {"iban": "DE11"})])
        self.assertAddsUp(d); self.assertNotIn("unclear\u001fUmbuchung ohne erkannten Partner", d["Privat"]["cashflow"]["cf_ids"])

    def test_two_bookings_by_hand_beside_one_payment_from_the_area(self):
        # paid into the company by transfer (IBAN) and the same amount in cash (no IBAN) on one day, both booked by hand on the
        # capital account: one booking belongs to the transfer, the other pairs with the cash by amount -- no revenue, no
        # change in value (3.16.58 to 3.16.99 kept both bookings for the one transfer: the cash was taken for income, the second
        # booking for a change in value of the capital account)
        for cat in ("", "Umbuchung"):
            d = build([(1, "giro", date(2026, 2, 10), -250.0, {"iban": "DE21"}), (2, "kk", date(2026, 2, 10), 250.0, {"iban": "DE11", "cat": cat}),
                       (3, "kk", date(2026, 2, 10), 250.0, {"name": "Bareinzahlung", "cat": cat}),
                       (4, "kap", date(2026, 2, 10), -250.0, {"purpose": "Einlage Privat"}), (5, "kap", date(2026, 2, 10), -250.0, {"purpose": "Einlage Privat bar"})])
            self.assertAddsUp(d)
            g = {k: z["amounts"]["2026-02"] for k, z in rows(d["Muster GbR"]).items() if any(z["amounts"].values())}
            self.assertEqual(g, {"Kapitalkonto / Aufnahme": 250.0, "Einlage/Entnahme Privat / Kapitalkonto": 250.0}, cat)
        # two transfers from the area beside two bookings: both kept for them, as before
        d = build([(1, "kk", date(2026, 2, 10), 250.0, {"iban": "DE11"}), (2, "kk", date(2026, 2, 10), 250.0, {"iban": "DE11"}),
                   (3, "giro", date(2026, 2, 10), -250.0, {"iban": "DE21"}), (4, "giro", date(2026, 2, 10), -250.0, {"iban": "DE21"}),
                   (5, "kap", date(2026, 2, 10), -250.0, {"purpose": "Einlage Privat"}), (6, "kap", date(2026, 2, 10), -250.0, {"purpose": "Einlage Privat"})])
        self.assertAddsUp(d)
        g = {k: z["amounts"]["2026-02"] for k, z in rows(d["Muster GbR"]).items() if any(z["amounts"].values())}
        self.assertEqual(g, {"Einlage/Entnahme Privat / Kapitalkonto": 500.0})
        # the transfer a day before the bookings, the cash on their day: the cash is nearer to both -- nothing is kept for the
        # transfer (it is a plain payment from the other area, the bookings pair by amount: one with the cash)
        d = build([(1, "giro", date(2026, 2, 9), -250.0, {"iban": "DE21"}), (2, "kk", date(2026, 2, 9), 250.0, {"iban": "DE11"}),
                   (3, "kk", date(2026, 2, 10), 250.0, {"name": "Bareinzahlung"}),
                   (4, "kap", date(2026, 2, 10), -250.0, {"purpose": "Einlage Privat"}), (5, "kap", date(2026, 2, 10), -250.0, {"purpose": "Einlage Privat bar"})])
        self.assertAddsUp(d)
        g = {k: z["amounts"]["2026-02"] for k, z in rows(d["Muster GbR"]).items() if any(z["amounts"].values())}
        self.assertEqual(g, {"Kapitalkonto / Aufnahme": 250.0, "Einlage/Entnahme Privat / Kapitalkonto": 250.0})

    def test_transfer_to_a_card_moved_to_another_bank(self):
        # the debit names the old card's IBAN, the payment arrives on the new card: paired all the same (same IBAN on both, or
        # an outdated IBAN with the transfer category on both sides) -- no "without counterpart"
        from unittest import mock
        for new_iban, first in (("DE12", False), ("DE12", True), (None, False), ("DE21", False), ("DE21", True)):      # DE21: also an account of another area
            neu = {"new": ("Karte neu", "Privat", "cash", new_iban, "bank")}
            with mock.patch.dict(ACCOUNTS, dict(neu, **ACCOUNTS) if first else dict(ACCOUNTS, **neu), clear=True):          # before or after the old one
                d = datasets(make_ledger([(1, "giro", date(2026, 1, 5), 3000.0, {"cat": "Gehalt"}),
                                          (2, "giro", date(2026, 3, 22), -398.85, {"iban": "DE12", "cat": "Umbuchung"}),
                                          (3, "new", date(2026, 3, 22), 398.85, {"cat": "Umbuchung"})]),
                             {"balance": {"roles": {k: v[2] for k, v in ACCOUNTS.items()}}})
                self.assertAddsUp(d)
                self.assertFalse([z for z in rows(d["Privat"], "unclear")], new_iban)
                self.assertFalse([k for k in rows(d["Privat"]) if k.startswith("Einlage")], new_iban)
        # the IBAN's account really lacks it and nothing else fits: still named as missing there -- not booked back against a payment
        # on the same account, not taken by an offline account
        base = [(1, "giro", date(2026, 1, 5), 3000.0, {"cat": "Gehalt"}), (2, "giro", date(2026, 3, 2), -250.0, {"iban": "DE12", "cat": "Umbuchung"})]
        for extra in ([], [(3, "giro", date(2026, 3, 20), 250.0, {"cat": "Umbuchung"})], [(3, "kredit", date(2026, 3, 3), 250.0, {})]):
            d = build(base + extra)
            self.assertAddsUp(d); r = rows(d["Privat"])
            self.assertIn("Umbuchung nach Tagesgeld ohne Gegenbuchung", r, extra); self.assertNotIn("Privatkredit / Tilgung", r)

    def test_foreign_currency_is_kept_apart(self):
        data = build([(1, "giro", date(2026, 1, 5), 3000.0, {"cat": "Gehalt"}),
                      (2, "giro", date(2026, 2, 3), -1000.0, {"iban": "DE14", "cat": "Umbuchung"}),
                      (3, "usd", date(2026, 2, 4), 1080.0, {"iban": "DE11", "cat": "Umbuchung"}),
                      (4, "usd", date(2026, 3, 4), -40.0, {"cat": "Reisen"})])
        p = data["Privat"]
        self.assertAddsUp(data)
        self.assertEqual(rows(p)["Fremdwährung Dollarkonto"]["amounts"]["2026-02"], -1000.0)
        self.assertNotIn("Reisen", rows(p))
        self.assertEqual(p["balance"]["net_worth"]["2026-03"], 2000.0)
        out = [r for r in p["balance"]["outside"] if r["role"] == "foreign_currency"]
        self.assertEqual([(r["name"], r["currency"], r["amounts"]["2026-03"]) for r in out], [("Dollarkonto", "USD", 1040.0)])
        self.assertTrue(any("Dollarkonto (USD)" in w for w in p["warnings"]))

    def test_ignored_category_is_a_named_reason(self):
        cfg = {"cashflow": {"positions": {"Privatentnahme": "ignore"}}}
        data = build([(1, "giro", date(2026, 1, 5), 3000.0, {"cat": "Gehalt"}),
                      (2, "giro", date(2026, 2, 3), -300.0, {"cat": "Privatentnahme"})], cfg)
        self.assertAddsUp(data, allow=("ue_ignoriert",))
        u = data["Privat"]["cashflow"]["reconciliation"]["2026-02"]
        self.assertEqual(u["reasons"], [["ue_ignoriert", -300.0, ""]])
        self.assertEqual(u["reasons_cash"], [["ue_ignoriert", -300.0, ""]])
        ids = data["Privat"]["cashflow"]["cf_ids"]                 # the booking behind it, for a click on either check
        self.assertEqual((ids["\u001fcheck_cash"], ids["\u001fcheck_nw"]), ({"2026-02": [2]}, {"2026-02": [2]}))
        self.assertEqual((u["n_liq"], u["n_nw"]), (1, 1))

    def test_labels_are_translated(self):
        import i18n
        data = build([(1, "kk", date(2026, 1, 3), 9500.0, {"cat": "Miete"}),
                      (2, "vd", date(2026, 2, 28), -3000.0, {"purpose": "Zinsen · #kontor-zins-2026-02"})])
        z = rows(data["Muster GbR"])["Verkäuferdarlehen / Zinsen"]
        self.assertEqual((z["lbl"], z["glbl"], z["group"]), (["cf_name", "Verkäuferdarlehen"], ["cf_g_zinsen"], "Zinsen"))     # the loan, in the group "Zinsen"
        try:
            i18n.set_lang("en")
            self.assertEqual((i18n.tr(*z["lbl"]), i18n.tr(*z["glbl"])), ("Verkäuferdarlehen", "Interest"))
        finally:
            i18n.set_lang("de")

    def test_an_area_whose_only_booking_lies_ahead_has_the_running_month(self):
        """An area with nothing but a booking dated after today (a standing order next month, booked or still pending): its
        months began after the running one -- none at all, and the area stopped with "list index out of range". It has the
        running month; a pending booking counts for no month's start."""
        today = date(2026, 12, 1)
        for extra in ({}, {"booked": False}):
            data = build([(1, "giro", date(2026, 11, 5), 3000.0, {"cat": "Gehalt"}), (2, "kind", date(2027, 1, 2), 50.0, dict({"name": "Oma"}, **extra))], today=today)
            self.assertAddsUp(data)
            self.assertEqual((data["Kinder"]["months"], data["Kinder"]["actual_until"], data["Privat"]["months"]), (["2026-12"], "2026-12", ["2026-11", "2026-12"]), extra)
            report.apply_plan(data["Kinder"], {}, core.merged_config({}))        # and its plan is calculated
            self.assertEqual(data["Kinder"]["plan_months"][0], "2027-01")
        # an old pending booking is no first month either (nothing of it is booked)
        data = build([(1, "giro", date(2026, 11, 5), 3000.0, {"cat": "Gehalt"}), (2, "giro", date(2026, 8, 2), -50.0, {"cat": "Lebensmittel", "booked": False})], today=today)
        self.assertEqual(data["Privat"]["months"], ["2026-11", "2026-12"])
        # the months of an account's history view: a balance kept under a key that is no month never counts (from "2019-13" the
        # months were counted on without end -- the view never answered), nor does it start an area's months
        led = make_ledger([(1, "giro", date(2026, 11, 5), 3000.0, {})])
        ms = report.account_months(led, led.accounts["giro"], today, ["2019-13", "2019-00", "03/2027", 7, "2025-06"])
        self.assertEqual((ms[0], ms[-1], len(ms)), ((2025, 6), (2026, 12), 19))
        for source in ("transactions", "balances"):
            config = core.merged_config({"balance": {"roles": {k: v[2] for k, v in ACCOUNTS.items()}, "history_source": {"Giro": source}}})
            ds = report.build_dataset(led, config, {"history": {"giro": {"2019-13": 5.0, "2019-00": 5.0}}}, today,
                                      next(b for b in core.bereiche_for(led, config) if b["name"] == "Privat"), {k: v[2] for k, v in ACCOUNTS.items()})
            self.assertEqual((ds["months"], ds["balance"]["net_worth"]["2026-12"]), (["2026-11", "2026-12"], 3000.0), source)


class ReviewCases(Reconciles):
    """Cases found in the independent review of 3.13.4."""

    def test_a_payment_to_another_area_never_pairs_by_amount(self):
        data = build([(1, "giro", date(2026, 1, 5), 3000.0, {"cat": "Gehalt"}),
                      (2, "giro", date(2026, 2, 3), -200.0, {"iban": "DE31", "cat": "Übertrag Kind"}),
                      (3, "kind", date(2026, 2, 3), 200.0, {"iban": "DE11"}),
                      (4, "auto", date(2026, 2, 4), 200.0, {"purpose": "Zuschreibung"})])
        self.assertAddsUp(data)
        r = rows(data["Privat"])
        self.assertEqual(r["Einlage/Entnahme Kinder"]["amounts"]["2026-02"], -200.0)
        self.assertEqual(r["Auto"]["amounts"]["2026-02"], 200.0)
        self.assertNotIn("investing", [s["name"] for s in data["Privat"]["cashflow"]["sections"]
                                           if any(z["account"] == "auto" for z in s["rows"])])

    def test_payment_into_a_depot_valued_by_its_balances(self):
        data = build([(1, "giro", date(2026, 1, 5), 3000.0, {"cat": "Gehalt"}),
                      (2, "giro", date(2026, 2, 3), -1000.0, {"iban": "DE15"})])
        self.assertAddsUp(data)
        r = rows(data["Privat"], "investing")
        self.assertEqual(r["Depot"]["amounts"]["2026-02"], -1000.0)
        self.assertFalse(r["Depot"]["nw"])
        self.assertFalse(rows(data["Privat"], "unclear"))

    def test_no_money_in_transit_without_a_bank_account(self):
        data = build([(1, "giro", date(2025, 12, 5), 3000.0, {"cat": "Gehalt"}),
                      (2, "kredit", date(2026, 1, 31), -10000.0, {"cat": "Umbuchung"}),
                      (3, "auto", date(2026, 2, 2), 10000.0, {"cat": "Umbuchung"})])
        p = data["Privat"]
        self.assertAddsUp(data)
        self.assertFalse([r for r in p["balance"]["rows"] if r["id"] == "transit"])
        liq = next(r for r in p["balance"]["rows"] if r["id"] == "pos:cash")
        self.assertEqual(liq["amounts"]["2026-01"], 3000.0)

    def test_account_moved_into_the_company(self):
        cfg = {"companies": [{"area": "Muster GbR", "participation": "Beteiligung an Muster GbR"}],
               "balance": {"roles": {k: v[2] for k, v in ACCOUNTS.items()}, "accounts_mapping": {"Kinderkonto": {"area": "g-Muster GbR"}}}}
        txs = [(1, "giro", date(2026, 1, 5), 30000.0, {"cat": "Gehalt"}),
               (2, "giro", date(2026, 2, 10), -10000.0, {"iban": "DE21"}),
               (3, "kk", date(2026, 2, 10), 10000.0, {"iban": "DE11"}),
               (4, "giro", date(2026, 2, 12), -500.0, {"iban": "DE31"}),
               (5, "kind", date(2026, 2, 12), 500.0, {"iban": "DE11"})]
        ledger = make_ledger(txs)
        before = datasets(ledger)                       # first without the move (same ledger: the cache must not keep it)
        self.assertIn("Einlage/Entnahme Kinder", rows(before["Privat"]))
        data = datasets(ledger, cfg)
        self.assertAddsUp(data)
        r = rows(data["Privat"])
        self.assertNotIn("Einlage/Entnahme Kinder", r)
        self.assertEqual(r["Einlage/Entnahme Muster GbR"]["amounts"]["2026-02"], -10500.0)
        self.assertFalse(r["Einlage/Entnahme Muster GbR"]["nw"])

    def test_both_sides_naming_each_other_may_be_a_week_apart(self):
        data = build([(1, "giro", date(2025, 11, 5), 3000.0, {"cat": "Gehalt"}),
                      (2, "giro", date(2025, 12, 22), -500.0, {"iban": "DE12"}),
                      (3, "tg", date(2025, 12, 28), 500.0, {"iban": "DE11"})])
        self.assertAddsUp(data)
        self.assertFalse(rows(data["Privat"], "unclear"))
        self.assertFalse([w for w in data["Privat"]["warnings"] if "Umbuchung" in w])


    def test_a_missing_booking_does_not_shift_a_recurring_transfer(self):
        txs, n, d = [(1, "giro", date(2025, 12, 1), 5000.0, {"cat": "Gehalt"})], 10, date(2026, 1, 6)
        while d < date(2026, 3, 10):                    # every week to the savings account; one booking there is missing
            n += 1; txs.append((n, "giro", d, -100.0, {"iban": "DE12"}))
            if d != date(2026, 1, 13):
                n += 1; txs.append((n, "tg", d, 100.0, {"iban": "DE11"}))
            d += timedelta(days=7)
        data = build(txs)
        self.assertAddsUp(data)
        r = rows(data["Privat"], "unclear")
        self.assertEqual({k: {m: v for m, v in z["amounts"].items() if v} for k, z in r.items()},
                         {"Umbuchung nach Tagesgeld ohne Gegenbuchung": {"2026-01": -100.0}})
        self.assertFalse([x for x in data["Privat"]["balance"]["rows"] if x["id"] == "transit"])


class MixedCategories(unittest.TestCase):
    """A category that mixes payments of another kind with its usual ones (a property's purchase beside its rent): a hint on
    the payments that stand out -- at least 5,000 euros and ten times the median of the rest; never a figure."""

    def mixed(self, txs, cfg=None, hidden=None):
        L = make_ledger(txs)
        config = core.merged_config(dict({"balance": {"roles": {k: v[2] for k, v in ACCOUNTS.items()}}}, **(cfg or {})))
        bereiche = core.bereiche_for(L, config)
        hid = {str(b["id"]) for b in bereiche if b["name"] in (hidden or ())}
        return report.mixed_categories(L, config, bereiche, None, set(), hid)

    def test_standing_out(self):
        so = report.standing_out
        self.assertEqual(so({1: -300000.0, 2: 250000.0, 3: 1000.0, 4: 1000.0}), [1, 2])      # a purchase and a payout beside two rents
        self.assertEqual(so({1: 9000.0, 2: 1000.0, 3: 1000.0}), [])                          # nine times: not yet
        self.assertEqual(so({1: 10000.0, 2: 1000.0, 3: 1000.0}), [1])                        # ten times and 5,000 euros: stands out
        self.assertEqual(so({1: 4999.99, 2: 10.0, 3: 10.0}), [])                             # small amounts never
        self.assertEqual(so({1: 50000.0, 2: 1000.0}), [])                                    # one to compare with is not enough
        self.assertEqual(so({1: 50000.0, 2: 40000.0, 3: 30000.0}), [])                       # all large alike: nothing mixed
        self.assertEqual(so({i: -1000.0 for i in range(24)} | {99: -40000.0}), [99])

    def test_a_property_category_with_purchase_and_payout(self):
        cat = {"cat": "Vermietung / Parkweg"}
        txs = [(1, "kk", date(2025, 3, 1), -300000.0, dict(cat, name="Notar Anderkonto", purpose="Kaufpreis")),
               (2, "kk", date(2025, 3, 1), 250000.0, dict(cat, name="Hausbank", purpose="Auszahlung Darlehen")),
               (3, "kk", date(2025, 4, 1), 1000.0, dict(cat, name="Mieter")), (4, "kk", date(2025, 5, 1), 1000.0, dict(cat, name="Mieter")),
               (5, "kk", date(2025, 5, 3), -250.0, dict(cat, name="Hausverwaltung")),
               (6, "giro", date(2025, 3, 1), -50.0, {"cat": "Lebensmittel"})]
        cfg = {"real_estate": [{"id": "p1", "name": "Parkweg", "category": "Vermietung\\Parkweg"}]}
        got = self.mixed(txs, cfg)
        self.assertEqual([(m["path"], m["ids"], m["sum"], m["count"]) for m in got], [("Vermietung / Parkweg", [1, 2], -50000.0, 5)])
        # the areas you do not categorise: a property's category is checked all the same
        self.assertEqual([m["ids"] for m in self.mixed(txs, cfg, hidden=["Muster GbR"])], [[1, 2]])
        # confirmed as belonging there: no more hint for them
        cfg["cashflow"] = {"mixed_ok": [1, 2]}
        self.assertEqual(self.mixed(txs, cfg), [])

    def test_only_where_it_counts_as_income_or_expense(self):
        big = [(1, "giro", date(2025, 1, 2), -40000.0, {}), (2, "giro", date(2025, 2, 2), -100.0, {}), (3, "giro", date(2025, 3, 2), -110.0, {}),
               (4, "giro", date(2025, 4, 2), -90.0, {})]
        def with_cat(c, **x):
            return [(i, k, d, a, dict(e, cat=c, **x)) for i, k, d, a, e in big]
        self.assertEqual([m["ids"] for m in self.mixed(with_cat("Auto"))], [[1]])          # an expense: the car beside the fuel
        self.assertEqual(self.mixed(with_cat("Sparen / ETF")), [])                         # saving: large and small alike
        self.assertEqual(self.mixed(with_cat("Darlehen / Tilgung")), [])                   # financing
        self.assertEqual(self.mixed(with_cat("Umbuchung")), [])                            # a transfer category
        self.assertEqual(self.mixed(with_cat("Immobilienkauf / Kaufpreis")), [])          # a purchase by its name
        self.assertEqual(self.mixed(with_cat("Auto"), {"cashflow": {"positions": {"Auto": "saving"}}}), [])     # you count it as saving
        self.assertEqual(self.mixed(with_cat("Auto"), hidden=["Privat"]), [])              # not categorised, no property: not checked
        # Kontor's own bookings and accounts in another currency are left out
        self.assertEqual(self.mixed(with_cat("Auto", purpose="#kontor-zins-2025-01")), [])
        usd = [(i, "usd", d, a, dict(e, cat="Auto")) for i, k, d, a, e in big]
        self.assertEqual(self.mixed(usd), [])

    def test_transfers_between_your_accounts_are_left_out(self):
        txs = [(1, "giro", date(2025, 1, 2), -40000.0, {"cat": "Auto"}), (2, "giro", date(2025, 2, 2), -100.0, {"cat": "Auto"}),
               (3, "giro", date(2025, 3, 2), -110.0, {"cat": "Auto"}), (4, "giro", date(2025, 4, 2), -90.0, {"cat": "Auto"})]
        L = make_ledger(txs)
        config = core.merged_config({"balance": {"roles": {k: v[2] for k, v in ACCOUNTS.items()}}})
        bereiche = core.bereiche_for(L, config)
        self.assertEqual(report.mixed_categories(L, config, bereiche, None, {1}), [])
        self.assertEqual(report.mixed_categories(L, config, bereiche, None, set(), None, (date(2025, 2, 1), None)), [])   # outside the period chosen
        self.assertEqual(report.mixed_categories(L, config, bereiche, None, set(), None, (None, date(2025, 3, 1))), [])   # the last two after it: too few left
        self.assertEqual([m["path"] for m in report.mixed_categories(L, config, bereiche, None, set(), None, (date(2025, 1, 2), date(2025, 4, 2)))], ["Auto"])   # both days included

    def test_save_confirms_and_keeps_what_was_there(self):
        cfg = core.save_positions({"cashflow": {"mixed_ok": [7]}}, {"mixed_ok": [7, 8, 9]}, None)
        self.assertEqual(cfg["cashflow"]["mixed_ok"], [7, 8, 9])
        for bad in ("8", [True], ["8"], [1.5]):
            with self.assertRaises(ValueError):
                core.save_positions({}, {"mixed_ok": bad}, None)


class Positions(Reconciles):
    """Income and expenses by Kontor's fixed outline; MoneyMoney's categories inside, assigned once (proposed by name)."""

    def test_categories_without_bookings_yet(self):
        """Every category of MoneyMoney is on the page Cashflow-Positionen, also one without bookings yet: its position can be
        chosen before the first. Its proposal by name -- in or out as the nearest category above it with bookings (a company's
        when that is mostly a company's), else in when it or one above it is named for income, else out; a folder without any
        has none (each subcategory on its own)."""
        import mm_categories
        tree = [("Abgaben", 0, True), ("Gebühren", 1, False), ("Steuern", 1, False), ("Strafen", 1, False),
                ("Einnahmen", 0, True), ("Gehalt", 1, False), ("Firma", 0, True), ("Material", 1, False), ("Gehalt", 1, False),
                ("Kapital", 0, True), ("Dividende", 1, False), ("Zinsen", 1, False), ("Zinsen", 0, False), ("Umbuchung", 0, False),
                ("Urlaub", 0, True), ("Reisen", 0, True), ("Flüge", 1, False), ("Unkategorisiert", 0, False)]
        cats = mm_categories.with_paths([{"uuid": "c%d" % i, "name": n, "indentation": d, "group": g, "default": n == "Unkategorisiert"}
                                         for i, (n, d, g) in enumerate(tree)])
        led = make_ledger([(1, "giro", date(2026, 3, 2), -30.0, {"cat": "Abgaben\\Gebühren"}),
                           (2, "kk", date(2026, 3, 2), -100.0, {"cat": "Firma\\Material"}),
                           (3, "giro", date(2026, 3, 2), 50.0, {"cat": "Kapital\\Dividende"}),
                           (4, "giro", date(2026, 3, 3), -9.0, {"cat": "Alt\\Weg"})])            # no longer in MoneyMoney: after its tree
        config = core.merged_config({"balance": {"roles": {k: v[2] for k, v in ACCOUNTS.items()}}})
        got = core.positions_overview(led, config, cats, TODAY)["categories"]
        self.assertEqual([r["path"] for r in got], ["Abgaben", "Abgaben / Gebühren", "Abgaben / Steuern", "Abgaben / Strafen",
                                                    "Einnahmen", "Einnahmen / Gehalt", "Firma", "Firma / Material", "Firma / Gehalt",
                                                    "Kapital", "Kapital / Dividende", "Kapital / Zinsen", "Zinsen", "Umbuchung", "Urlaub",
                                                    "Reisen", "Reisen / Flüge", "Alt", "Alt / Weg"])
        row = {r["path"]: r for r in got}
        want = {"Abgaben / Steuern": ("taxes", False), "Einnahmen / Gehalt": ("work_income", False),    # named for income: not staff
                "Firma / Gehalt": ("staff", True),                     # out, as the company's bookings above it
                "Kapital / Zinsen": ("capital_income", False),         # in, as the dividend above it
                "Zinsen": ("loan_interest", False), "Umbuchung": ("transfer", False), "Reisen": ("", False), "Reisen / Flüge": ("leisure", False)}
        self.assertEqual({p: (row[p]["proposal"], row[p]["company"]) for p in want}, want)
        for p in ("Abgaben / Steuern", "Einnahmen", "Einnahmen / Gehalt", "Urlaub", "Reisen", "Reisen / Flüge"):
            self.assertEqual((row[p]["count"], row[p]["count_all"], row[p]["sum_12m"], row[p]["proposal_also"], row[p]["own"]),
                             (0, 0, 0.0, [], None), p)
        self.assertEqual([p for p, r in row.items() if r["group"]], ["Abgaben", "Einnahmen", "Firma", "Kapital", "Urlaub", "Reisen"])
        self.assertEqual(row["Abgaben / Strafen"]["proposal"], "other_expenses")       # Kontor knows no such word: other expenses
        self.assertEqual({p: row[p]["side"] for p in ("Einnahmen / Gehalt", "Kapital / Zinsen", "Abgaben / Steuern", "Firma / Gehalt")},
                         {"Einnahmen / Gehalt": "in", "Kapital / Zinsen": "in", "Abgaben / Steuern": "out", "Firma / Gehalt": "out"})
        self.assertEqual((row["Abgaben / Gebühren"]["count"], row["Abgaben"]["count_all"]), (1, 1))
        # chosen before the first booking: kept as yours, and it counts there once one comes
        cfg = core.save_positions(config, {"positions": {"Abgaben / Strafen": "taxes"}, "confirmed": True}, led)
        self.assertEqual({r["path"]: r["own"] for r in core.positions_overview(led, cfg, cats, TODAY)["categories"] if r["own"]},
                         {"Abgaben / Strafen": "taxes"})
        later = make_ledger([(1, "giro", date(2026, 3, 2), -30.0, {"cat": "Abgaben\\Gebühren"}),
                             (5, "giro", date(2026, 4, 2), -25.0, {"cat": "Abgaben\\Strafen"})])
        z = {k: v for k, v in rows(datasets(later, cfg)["Privat"]).items() if v.get("amounts", {}).get("2026-04")}
        self.assertEqual({k: v["amounts"]["2026-04"] for k, v in z.items()}, {"Steuern": -25.0})    # not under Sonstige Ausgaben

    def test_proposals_by_name_and_direction(self):
        import report as R
        cases = {("Einkommen / Gehälter", True): "work_income", ("Einkommen / Tantieme", True): "work_income",
                 ("Einkommen / Rückzahlung Finanzamt", True): "refunds", ("Einkommen / Zinsen", True): "capital_income",
                 ("Sparen / Firmenanteile", False): "saving", ("Wohnen / Miete", False): "housing", ("Mieteinnahmen", True): "rental",
                 ("Vermietung / Parkweg / Hausgeld", False): "property_costs", ("Steuern / Einkommensteuer", False): "taxes",
                 ("Versicherungen / Kfz-Versicherung", False): "insurance", ("Steuerberater", False): "administration",
                 ("Kredit / Zinsen", False): "loan_interest", ("Lebensmittel", False): "living", ("Irgendwas", True): "other_income",
                 ("Irgendwas", False): "other_expenses", ("Immobilienkauf", False): "saving", ("Beteiligung", False): "saving",
                 ("Finanzierung", False): "repayment", ("Vermietung / Parkweg / Zinsen", False): "loan_interest", ("Geldautomat", False): "other_expenses",
                 ("Krankenkasse", True): "refunds", ("Sparkasse", False): "other_expenses", ("Laborkosten", False): "other_expenses",
                 ("Gehälter", False): "staff", ("Abos", False): "leisure", ("Wareneinkauf", False): "goods",
                 ("Einkommen", True): "work_income", ("Privat / Einkommen", True): "work_income", ("Mieteinkommen", True): "rental",
                 ("Kapitaleinkommen", True): "capital_income", ("Einkommensteuer", False): "taxes",
                 ("Einkommen / Kindergeld", True): "benefits", ("Hereinkommende Zahlungen", True): "other_income",
                 ("Gesellschafter / Einlage", True): "partners", ("Ausschüttung", False): "partners", ("Ausschüttung", True): "capital_income",
                 ("Privatentnahme", False): "partners", ("Gewinnausschüttung", False): "partners",
                 ("Personal / Gesellschafter-Geschäftsführer", False): "staff",
                 ("Sparen / Spareinlage", False): "saving"}
        for (path, inc), want in cases.items():
            self.assertEqual(R.propose_position(path, inc), want, path)

    def test_a_usual_private_tree_has_one_place_each(self):
        # a typical private category tree: every category lands in the position of its purpose, none in "other" by mistake
        import report as R
        cases = {("Wohnen / Miete & NK", False): "housing", ("Wohnen / Rundfunkbeitrag", False): "housing",
                 ("Versicherungen / Krankenversicherung", False): "insurance", ("Versicherungen / Haftpflichtversicherung", False): "insurance",
                 ("Versicherungen / Rentenversicherung", False): "saving", ("Riester-Rente", False): "saving",      # builds capital
                 ("Risikolebensversicherung", False): "insurance", ("Kontoführungsgebühren", False): "administration",
                 ("Sonstiges / Wohnung (Einrichtung, Ausstattung)", False): "living", ("Sonstiges / Sauna", False): "leisure",
                 ("Sonstiges / Mobilität & Fahrzeuge", False): "mobility", ("Sonstiges / Gesundheit, Brille, Hygiene", False): "health",
                 ("Sonstiges / Friseur, Kosmetik, Körperpflege", False): "living", ("Sonstiges / Gastro & Lebensmittel", False): "living",
                 ("Restaurant", False): "living", ("Sonstiges / Events & Freizeit(-ausrüstung)", False): "leisure",
                 ("Sonstiges / Geschenke", False): "donations", ("Sonstiges / Abos, Bücher & Bildung", False): "leisure",
                 ("Sonstiges / Anderes", False): "other_expenses", ("Haustiere / Tierarzt", False): "living",
                 ("Kinder / Kita", False): "education", ("Weiterbildung", False): "education", ("Unterhalt", False): "donations",
                 ("Unterhaltung", False): "leisure", ("Auto / Unterhalt", False): "mobility", ("Buchhaltung", False): "administration",
                 ("Erbschaftsteuer", False): "taxes",
                 # the costs of a purchase belong to it (3.17.85): saving -- fees of a depot stay costs
                 ("Sparen & Anlegen / Kaufnebenkosten", False): "saving", ("Immobilie / Kaufnebenkosten", False): "saving",
                 ("Kaufnebenkosten / Notar", False): "saving", ("Grunderwerbsteuer", False): "saving",
                 ("Sparen & Anlegen / Depotgebühren", False): "administration",
                 ("Gehalt", True): "work_income", ("Minijob", True): "work_income", ("Kapitalerträge", True): "capital_income",
                 ("Erstattungen", True): "refunds", ("Sonstiges", True): "other_income", ("Taschengeld", True): "gifts_in",
                 ("Unterhalt", True): "gifts_in", ("Erbschaft", True): "gifts_in", ("Rente", True): "benefits",
                 ("Pension", True): "benefits", ("Elterngeld", True): "benefits", ("Arbeitslosengeld", True): "benefits",
                 ("Fördermittel", True): "benefits"}
        for (path, inc), want in cases.items():
            self.assertEqual(R.propose_position(path, inc), want, path)
        # a company's name for the same position
        self.assertEqual(R.position_row("benefits", True), ("Zuschüsse & Förderungen", "pos_benefits_g"))
        self.assertEqual(R.position_row("education", False), ("Bildung & Betreuung", "pos_education"))

    def test_the_users_examples_have_one_place_each(self):
        # (2026-11-24) profit-related pay, a GmbH's distribution, money from a GbR, advances paid back by the company, selling
        # used things and earning on the side: each lands in the position of its purpose -- "Verkauf" is revenue in a company only
        import report as R
        cases = {("Einkommen / Tantieme", True, False): "work_income", ("Tantieme", False, True): "staff",
                 ("Gewinnausschüttung", True, False): "capital_income", ("Gewinnausschüttung", True, True): "capital_income",     # a holding
                 ("Gewinnausschüttung", False, True): "partners", ("Entnahme GbR", True, False): "partners",
                 ("Beteiligungserträge", True, True): "capital_income", ("Erträge / Beteiligungserträge", True, False): "capital_income",     # not saving's "Beteiligung"
                 ("Erträge aus Beteiligungen", True, True): "capital_income", ("Erträge / Beteiligungen", True, True): "capital_income",     # HGB, DATEV
                 ("Ertrag aus Beteiligung", True, False): "capital_income",
                 ("Beteiligungen", False, False): "saving", ("Beteiligung Muster GmbH", False, True): "saving",
                 ("Beteiligungsvertrag", False, True): "saving",                                  # "Ertrag" only at a word start
                 ("Auslagen", False, False): "advances", ("Auslagen", True, False): "advances", ("Auslagenerstattung", True, False): "advances",
                 ("Firma / Auslagen", False, True): "advances", ("Durchlaufende Posten", False, True): "advances",
                 ("Kleinanzeigen", True, False): "other_income", ("Einnahmen / Verkäufe", True, False): "other_income",
                 ("eBay", True, False): "other_income", ("Autoverkauf", True, False): "other_income", ("eBay", False, False): "other_expenses",
                 ("Verkäufe", True, True): "revenue", ("eBay", True, True): "revenue", ("Verkaufserlöse", True, True): "revenue",
                 ("Umsatzerlöse", True, False): "revenue", ("Nebeneinkünfte", True, False): "work_income",
                 ("Nebenverdienst", True, False): "work_income", ("Mieterlöse", True, False): "rental", ("Mieterlöse", True, True): "rental",
                 # furnishings are household goods, no housing costs (rent, utilities); a company's: an investment
                 ("Wohnung (Einrichtung/Ausstattung)", False, False): "living", ("Möbel", False, False): "living",
                 ("Haushaltsgeräte", False, False): "living", ("Büroausstattung", False, True): "saving", ("Wohnung", False, False): "housing",
                 ("Wohnen / Miete", False, False): "housing", ("Einrichtungsgebühr", False, False): "administration"}
        for (path, inc, firm), want in cases.items():
            self.assertEqual(R.propose_position(path, inc, firm), want, (path, inc, firm))

    def test_what_an_investment_pays_out_stands_below_it(self):
        """A category below an investment's own, named as what it pays out ("Beteiligungen / Muster GmbH / Ausschüttung", "Depot
        / Dividenden"): investment income. Until 3.18.47 the path's "Beteiligung" or "Depot" made it saving -- a distribution
        counted as money taken out of the investment. Only as the end of a word, and where the name says nothing else first."""
        import report as R
        cases = {("Beteiligungen / Muster GmbH / Ausschüttung", True, False): "capital_income",
                 ("Beteiligungen / Muster GmbH / Ausschüttungen 2026", True, False): "capital_income",
                 ("Beteiligungen / Muster GmbH / Dividende", True, True): "capital_income",
                 ("Beteiligung Muster / Gewinnanteil", True, False): "capital_income",
                 ("Beteiligungen / Muster GmbH / Sonderausschüttung", True, False): "capital_income",
                 ("Depot / Dividenden", True, False): "capital_income", ("Sparen / Gewinnauszahlung", True, False): "capital_income",
                 ("Beteiligungen / Muster GmbH / Ausschüttung", False, True): "partners",            # paid out by a company: equity
                 # the purchase and the investment itself stay saving; a name that says something else first, too
                 ("Beteiligungen / Muster GmbH / Kaufpreis", False, False): "saving", ("Beteiligungen / Muster GmbH", False, False): "saving",
                 ("Beteiligungen / Muster GmbH / Kaufnebenkosten", False, False): "saving",
                 ("Sparen / Dividendenaktien", False, False): "saving", ("Depot / Dividenden-ETF", False, False): "saving",
                 ("Depot / Ausschüttungsgebühr", False, False): "administration",
                 ("Beteiligungen / Muster GmbH / Zinsen", False, False): "loan_interest", ("Beteiligungen / Muster GmbH / Tilgung", False, False): "repayment"}
        for (path, inc, firm), want in cases.items():
            self.assertEqual(R.propose_position(path, inc, firm), want, (path, inc, firm))

    def test_a_distribution_is_investment_income_from_any_company(self):
        # (user, 2026-11-24) the same booking whether the company is yours or not: investment income -- by category or purpose.
        # Your own company's value falls by it at the same time: the rule for your participation books that against it, a change
        # in value, as a share's price falls by its dividend; your net worth stays. Paid out, it is equity for the company.
        cfg = {"companies": [{"area": "Muster GbR", "participation": "Beteiligung an Muster GbR"}]}
        txs = [(1, "kk", date(2026, 2, 3), -5000.0, {"iban": "DE11", "cat": "Gewinnausschüttung"}),
               (2, "giro", date(2026, 2, 3), 5000.0, {"iban": "DE21", "cat": "Gewinnausschüttung"}),
               (3, "stake", date(2026, 2, 28), -5000.0, {"purpose": "Wertanpassung · #kontor-wert-20260228-1"}),
               (4, "kk", date(2026, 3, 3), -1000.0, {"iban": "DE11", "purpose": "Gewinnanteil 2025"}),
               (5, "giro", date(2026, 3, 3), 1000.0, {"iban": "DE21", "purpose": "Gewinnanteil 2025"}),
               (6, "kk", date(2026, 4, 3), -300.0, {"iban": "DE11", "purpose": "Zinsen Gesellschafterdarlehen"}),
               (7, "giro", date(2026, 4, 3), 300.0, {"iban": "DE21", "purpose": "Zinsen Gesellschafterdarlehen"}),
               (8, "giro", date(2026, 4, 9), 2000.0, {"iban": "DE77", "cat": "Gewinnausschüttung", "name": "Andere GmbH"})]
        data = build(txs, cfg)
        self.assertAddsUp(data)
        p, g = rows(data["Privat"]), rows(data["Muster GbR"])
        nz = lambda z: {m: v for m, v in z["amounts"].items() if v}                          # the months with money
        self.assertEqual(nz(p["Kapitalerträge"]), {"2026-02": 5000.0, "2026-03": 1000.0, "2026-04": 2300.0})
        self.assertEqual(nz(p["Beteiligung an Muster GbR"]), {"2026-02": -5000.0})            # its value fell: a change in value
        self.assertNotIn("Einlage/Entnahme Muster GbR", p)
        self.assertEqual(nz(g["Einlagen/Entnahmen Gesellschafter"]), {"2026-02": -5000.0, "2026-03": -1000.0})
        self.assertEqual(nz(g["Zinsen"]), {"2026-04": -300.0})
        nw = {m: u["unexplained"] for m, u in data["Privat"]["cashflow"]["reconciliation"].items()}
        self.assertTrue(all(abs(v) < 0.005 for v in nw.values()), nw)
        self.assertNotIn("distributions", data["Privat"]["cashflow"])
        # an "Entnahme" between your areas stays a withdrawal (capital taken out, no profit)
        data = build([(1, "kk", date(2026, 2, 3), -800.0, {"iban": "DE11", "cat": "Entnahme"}),
                      (2, "giro", date(2026, 2, 3), 800.0, {"iban": "DE21", "cat": "Entnahme"})], cfg)
        self.assertAddsUp(data)
        self.assertEqual(nz(rows(data["Privat"])["Einlage/Entnahme Muster GbR"]), {"2026-02": 800.0})

    def test_advances_paid_back_by_your_company_cancel_out(self):
        # fuel paid privately for the partnership, paid back by it a month later: both in "Auslagen" -- the private cash flow shows
        # the open amount in that row and nothing among income, mobility or contributions; the partnership books its own cost
        data = build([(1, "giro", date(2026, 1, 20), -80.0, {"cat": "Auslagen", "name": "Tankstelle"}),
                      (2, "kk", date(2026, 2, 3), -80.0, {"iban": "DE11", "cat": "Mobilität", "purpose": "Auslagen Januar"}),
                      (3, "giro", date(2026, 2, 3), 80.0, {"iban": "DE21", "cat": "Auslagen"}),
                      (4, "giro", date(2026, 2, 10), -45.5, {"cat": "Auslagen", "name": "Bahn"}),
                      (5, "giro", date(2026, 3, 2), 45.5, {"cat": "Auslagen", "name": "Arbeitgeber", "iban": "DE99"})])
        self.assertAddsUp(data)
        p, g = rows(data["Privat"], "expenses"), rows(data["Muster GbR"])
        a = p["Auslagen"]["amounts"]
        self.assertEqual((a["2026-01"], a.get("2026-02"), a["2026-03"]), (-80.0, 34.5, 45.5))
        self.assertAlmostEqual(sum(a.values()), 0.0, 2)                                        # cancels out, to the cent
        self.assertFalse({"Einlage/Entnahme Muster GbR", "Mobilität", "Erstattungen", "Sonstige Einnahmen"} & set(rows(data["Privat"])))
        self.assertEqual(g["Mobilität"]["amounts"]["2026-02"], -80.0)
        self.assertNotIn("Einlagen/Entnahmen Gesellschafter", g)

    def test_every_position_has_its_text(self):
        import json
        import report as R
        txt = open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web", "i18n.js"), encoding="utf-8").read()
        cat = json.loads(txt[txt.index("{"):txt.rindex("}") + 1])
        self.assertFalse([k for k, _s, _r in R.POSITIONS + [("transfer", "", "")] if "pos_" + k not in cat])
        # (the sections have their own texts -- "einnahmen", "ausgaben": no position is called income or expenses, and no text is kept for one)
        self.assertFalse({"income", "expenses"} & set(R.POS)); self.assertTrue({"einnahmen", "ausgaben"} <= set(cat)); self.assertFalse({"pos_income", "pos_expenses"} & set(cat))

    def test_your_choice_counts_for_the_category_and_below(self):
        cfg = {"cashflow": {"positions": {"Einkommen / Gehälter": "work_income", "Einkommen / Tantieme": "work_income", "Einkommen / Zinsen": "capital_income", "Sparen": "saving"}}}
        data = build([(1, "giro", date(2026, 1, 5), 3000.0, {"cat": "Einkommen\\Gehälter"}),
                      (2, "giro", date(2026, 2, 5), 500.0, {"cat": "Einkommen\\Tantieme"}),
                      (3, "giro", date(2026, 2, 6), 12.0, {"cat": "Einkommen\\Zinsen"}),
                      (4, "giro", date(2026, 2, 7), -800.0, {"cat": "Sparen\\Firmenanteile"}),
                      (5, "giro", date(2026, 2, 8), -40.0, {"cat": "Haushalt\\Drogerie"})], cfg)
        self.assertAddsUp(data)
        r = rows(data["Privat"])
        self.assertEqual(r["Arbeitseinkommen"]["amounts"]["2026-02"], 500.0)
        self.assertEqual({d["category"] for d in r["Arbeitseinkommen"]["details"]}, {"Einkommen / Gehälter", "Einkommen / Tantieme"})
        self.assertEqual(r["Kapitalerträge"]["amounts"]["2026-02"], 12.0)
        self.assertEqual(r["Sparen / Firmenanteile"]["group"], "Wertpapiere & Geldanlagen")  # saving: no expense, an investment
        self.assertEqual(r["Lebenshaltung"]["amounts"]["2026-02"], -40.0)                         # proposed by name
        order = [z["row"] for z in data["Privat"]["cashflow"]["sections"][0]["rows"]]
        self.assertEqual(order, ["Arbeitseinkommen"])                                    # the fixed outline: interest received is investing (DRS 21)
        inv = [z["row"] for z in rows(data["Privat"], "investing").values()]
        self.assertEqual(inv, ["Sparen / Firmenanteile", "Kapitalerträge"])              # after the investments, as DRS 21 lists them

    def test_a_groups_choice_rules_the_categories_in_it(self):
        """A group in MoneyMoney has no transactions of its own: a position chosen for it is chosen for each category in it, over
        what is chosen for that one -- which counts again once the group is back to each on its own. The topmost group rules."""
        txs = [(1, "giro", date(2026, 2, 6), -40.0, {"cat": "Wohnen\\Miete"}), (2, "giro", date(2026, 2, 7), -50.0, {"cat": "Wohnen\\Strom"}),
               (3, "giro", date(2026, 2, 8), -7.0, {"cat": "Wohnen\\Garten\\Pflanzen"}), (4, "giro", date(2026, 2, 9), -1.0, {"cat": "Urlaub"})]
        own = {"Wohnen / Strom": "other_expenses", "Wohnen / Garten": "leisure"}

        def where(positions):
            data = build(txs, {"cashflow": {"positions": positions}})
            self.assertAddsUp(data)
            return {k: z["amounts"]["2026-02"] for k, z in rows(data["Privat"]).items() if z["amounts"].get("2026-02")}
        before = where(own)
        self.assertEqual(before, {"Wohnen": -40.0, "Sonstige Ausgaben": -50.0, "Freizeit & Reisen": -8.0})
        self.assertEqual(where(dict(own, Wohnen="living")), {"Lebenshaltung": -97.0, "Freizeit & Reisen": -1.0})
        self.assertEqual(where({"Wohnen / Garten": "living", "Wohnen / Garten / Pflanzen": "taxes"})["Lebenshaltung"], -7.0)      # a group within a group
        self.assertEqual(where(dict(own, Wohnen="")), before)
        # ... also in the account of something you own, where a name that says nothing is only its value: paid out of it either way
        txs = [(1, "auto", date(2026, 2, 6), -40.0, {"cat": "Kostenstelle 3\\Kostenart 1"}), (2, "auto", date(2026, 2, 7), -50.0, {"cat": "Kostenstelle 3\\Kostenart 2"})]
        each = where({"Kostenstelle 3 / Kostenart 1": "living", "Kostenstelle 3 / Kostenart 2": "living"})
        self.assertEqual(each["Lebenshaltung"], -90.0)
        self.assertEqual((where({"Kostenstelle 3": "living"}), where({"Kostenstelle 3": "living", "Kostenstelle 3 / Kostenart 1": "value"})), (each, each))
        self.assertEqual(where({"Kostenstelle 3": "value"}), where({}))
        cfg = core.merged_config({"cashflow": {"positions": dict(own, Wohnen="transfer")}})
        self.assertTrue(all(report.transfer_check(cfg)(c) for c in ("Wohnen / Miete", "Wohnen / Strom", "Wohnen / Garten / Pflanzen")))
        cfg = core.merged_config({"cashflow": {"positions": dict(own, Wohnen="ignore")}})
        self.assertEqual({report.position_of(c, cfg, {}, False, "private") for c in ("Wohnen", "Wohnen / Strom", "Wohnen / Garten / Pflanzen")}, {("ignore", True)})
        self.assertEqual(report.position_of("Wohnenswert", cfg, {}, False, "private")[1], False)                                 # another category, not one in it

    def test_without_category_estimated_alike_in_every_area(self):
        # the company has no categories at all: Kontor estimates by the words; the rest stays without a category
        data = build([(1, "kk", date(2026, 1, 3), 9500.0, {"name": "Nexi Germany", "purpose": "Kartenumsaetze 02.01."}),
                      (2, "kk", date(2026, 2, 3), 9500.0, {"name": "Nexi Germany", "purpose": "Kartenumsaetze 02.02."}),
                      (3, "kk", date(2026, 2, 4), -800.0, {"name": "AOK Bayern", "purpose": "Beitrag 02/2026"}),
                      (4, "kk", date(2026, 2, 5), -3100.0, {"name": "Finanzamt", "purpose": "UStVA 01/2026"}),
                      (5, "kk", date(2026, 2, 6), -50.0, {"name": "Grosshandel Nord", "purpose": "RE 4711"}),
                      (6, "giro", date(2026, 2, 7), -60.0, {"name": "AOK Bayern", "purpose": "Beitrag"}),
                      (7, "giro", date(2026, 2, 8), 4000.0, {"name": "Arbeitgeber", "purpose": "Gehalt Februar"})])
        self.assertAddsUp(data)
        g = rows(data["Muster GbR"])
        self.assertEqual(g["Umsatzerlöse"]["amounts"]["2026-02"], 9500.0)
        self.assertEqual(g["Umsatzerlöse"]["details"][0]["category"], "")                    # estimated
        self.assertEqual((g["Personal"]["amounts"]["2026-02"], g["Umsatzsteuer"]["amounts"]["2026-02"]), (-800.0, -3100.0))
        self.assertEqual(g["Ohne Kategorie"]["amounts"]["2026-02"], -50.0)
        p = rows(data["Privat"])
        self.assertEqual((p["Versicherungen"]["amounts"]["2026-02"], p["Arbeitseinkommen"]["amounts"]["2026-02"]), (-60.0, 4000.0))

    def test_words_of_a_booking(self):
        import report as R
        from model import Tx
        def g(name, purpose, amount, company):
            return R.guess_position(Tx(id=1, account_uuid="x", booking_date=date(2026, 1, 1), value_date=date(2026, 1, 1), amount=amount, currency="EUR", name=name, purpose=purpose), company)
        self.assertIsNone(g("Muster GmbH Gesellschafter", "Gewinnausschüttung 2025", -50000.0, True))       # equity, no expense
        self.assertEqual(g("Finanzamt Mitte", "KapESt Gewinnausschüttung", -9000.0, True), "taxes")
        self.assertEqual(g("Finanzamt Mitte", "LSt 10/2026", -41000.0, True), "staff")                  # wage tax: staff costs
        self.assertEqual(g("Finanzamt Mitte", "USt-VA 10/2026", -23000.0, True), "vat")
        self.assertEqual(g("Finanzamt Mitte", "Erstattung USt 09/2026", 1200.0, True), "vat")
        self.assertEqual(g("Finanzamt Mitte", "ESt-Vorauszahlung", -3000.0, False), "taxes")
        self.assertEqual(g("Stadtwerke", "Strom Filiale 4", -900.0, True), "housing")                       # shown as "Raumkosten"
        self.assertEqual(g("Telekom", "Rechnung", -60.0, True), "operations")
        self.assertIsNone(g("Grosshandel Nord", "RE 4711 Umsatzsteuer 19 % Steuernummer 123", -500.0, True))
        self.assertEqual(g("Max Muster", "Lohn 02/2026", -2100.0, True), "staff")
        self.assertIsNone(g("Bank", "Darlehen Zins und Tilgung", -1500.0, False))                       # mixed: no estimate
        self.assertEqual(g("Bank", "Sollzinsen 4. Quartal", -80.0, False), "loan_interest")
        self.assertEqual(g("Nexi Germany", "Kartenumsätze", 900.0, True), "revenue")
        self.assertEqual(g("Deutsche Rentenversicherung Bund", "Rente 11/2026", 1400.0, False), "benefits")
        self.assertEqual(g("Familienkasse Bayern", "Kindergeld", 255.0, False), "benefits")
        self.assertEqual(g("Lieferando", "Bestellung", -32.0, False), "living")                         # eating out: living
        self.assertIsNone(g("Nexi Germany", "Kartenumsätze", 900.0, False))

    def test_an_estimate_is_never_saving_or_repayment(self):
        import categorize as C
        txs = [(1, "giro", date(2026, 1, 5), -100.0, {"name": "Broker AG", "cat": "Sparen\\ETF"}),
               (2, "giro", date(2026, 1, 9), -100.0, {"name": "Broker AG", "cat": "Sparen\\ETF"}),
               (3, "giro", date(2026, 2, 9), -5000.0, {"name": "Broker AG", "purpose": "Rechnung"})]
        led = make_ledger(txs)
        d = C.empty(); C.learn(d, led)
        config = core.merged_config({"balance": {"roles": {k: v[2] for k, v in ACCOUNTS.items()}}})
        b = next(x for x in core.bereiche_for(led, config) if x["name"] == "Privat")
        r = rows(report.build_dataset(led, config, {}, TODAY, b, {k: v[2] for k, v in ACCOUNTS.items()}, learned=d))
        self.assertEqual(r["Ohne Kategorie"]["amounts"]["2026-02"], -5000.0)
        self.assertEqual(r["Sparen / ETF"]["amounts"].get("2026-02", 0.0), 0.0)

    def test_target_account_counts_below_too(self):
        """The account set for a saving category counts for the categories below it -- an asset: one kept by its balances,
        and (since 3.18.53) one kept by its bookings too: the payment is what was paid for it, its bookings say its worth, the
        difference is its change in value (before, it stood "without target account"). A bank account takes nothing without
        a booking of its own: "without target account" -- its row said a transfer that arrived nowhere."""
        roles = {k: v[2] for k, v in ACCOUNTS.items()}
        txs = [(1, "giro", date(2026, 1, 5), 3000.0, {"cat": "Gehalt"}), (2, "giro", date(2026, 2, 5), -400.0, {"cat": "Sparen\\Bausparvertrag"})]
        cfg = {"cashflow": {"category_to_account": {"Sparen": "Auto"}}}
        data = build(txs, dict(cfg, balance={"roles": roles, "history_source": {"Auto": "balances"}}))
        self.assertAddsUp(data)
        z = rows(data["Privat"])["Sparen / Bausparvertrag"]
        self.assertEqual((z["account"], z["nw"]), ("auto", False))
        data = build(txs, cfg)                                                  # "Auto" kept by its bookings: paid for it, nothing booked there
        self.assertAddsUp(data)
        r = rows(data["Privat"])
        self.assertEqual((r["Sparen / Bausparvertrag"]["account"], r["Sparen / Bausparvertrag"]["nw"]), ("auto", False))
        self.assertNotIn("Anlage ohne Zielkonto", r)
        val = rows(data["Privat"], "valuation")["Auto"]                         # ... so its value fell by what was paid: out of its change in value
        self.assertEqual((val["amounts"]["2026-02"], val["account"], val["nw"]), (-400.0, "auto", True))
        self.assertEqual(data["Privat"]["cashflow"]["saving_recipients"][0]["how"], "category")
        data = build(txs + [(3, "auto", date(2026, 2, 20), 450.0, {"purpose": "Wert"})], cfg)      # its worth booked there: only the difference is a change in value
        self.assertAddsUp(data)
        self.assertEqual(rows(data["Privat"], "valuation")["Auto"]["amounts"]["2026-02"], 50.0)
        # ... chosen for the recipient: the asset as well; a bank account takes nothing -- open, not the area's only depot in
        # its place (you said where it went)
        who = report.party_key(next(t for t in make_ledger(txs).txs if t.id == 2))
        data = build(txs, {"cashflow": {"recipient_to_account": {"g-Privat": {who: "Auto"}}}})
        self.assertAddsUp(data)
        r = rows(data["Privat"])
        self.assertEqual((r["Sparen / Bausparvertrag → Auto"]["account"], rows(data["Privat"], "valuation")["Auto"]["amounts"]["2026-02"]), ("auto", -400.0))
        self.assertEqual(data["Privat"]["cashflow"]["saving_recipients"][0]["how"], "recipient")
        for name in ("Tagesgeld",):
            data = build(txs, {"cashflow": {"recipient_to_account": {"g-Privat": {who: name}}}})
            self.assertAddsUp(data)
            r = rows(data["Privat"])
            self.assertEqual((r["Sparen / Bausparvertrag"]["account"], r["Anlage ohne Zielkonto"]["amounts"]["2026-02"]), (None, -400.0), name)
            self.assertEqual((data["Privat"]["cashflow"]["saving_recipients"][0]["how"], "Depot" in rows(data["Privat"], "valuation")), ("", False), name)
        # what the list below the categories says of it: with its account nothing is open; a bank account chosen for the
        # category leaves the payment open -- "please choose" --, as one chosen for the recipient does
        data = build(txs, cfg)
        self.assertEqual([(a["how"], a["target"], a["open"]) for a in data["Privat"]["cashflow"]["saving_recipients"]], [("category", "auto", 0)])
        data = build(txs, {"cashflow": {"category_to_account": {"Sparen": "Tagesgeld"}}})      # a bank account: nothing arrives there
        self.assertAddsUp(data)
        r = rows(data["Privat"])
        self.assertEqual((r["Sparen / Bausparvertrag"]["account"], r["Sparen / Bausparvertrag"]["nw"]), (None, False))
        self.assertEqual(r["Anlage ohne Zielkonto"]["amounts"]["2026-02"], -400.0)
        self.assertEqual([(a["how"], a["open"], a["open_categories"]) for a in data["Privat"]["cashflow"]["saving_recipients"]],
                         [("", 1, ["Sparen / Bausparvertrag"])])
        data = build(txs, {"cashflow": {"recipient_to_account": {"g-Privat": {who: "Auto"}}}})
        r = rows(data["Privat"])
        self.assertEqual((r["Sparen / Bausparvertrag → Auto"]["nw"], "Anlage ohne Zielkonto" in r, "Depot" in rows(data["Privat"], "valuation")), (False, False, False))
        self.assertEqual((data["Privat"]["cashflow"]["saving_recipients"][0]["how"], data["Privat"]["cashflow"]["saving_recipients"][0]["open"]), ("recipient", 0))

    def test_saving_its_iban_names_goes_into_an_asset_kept_by_its_bookings(self):
        """Saving whose IBAN names an asset of the area kept by its bookings -- an old depot whose bookings only keep its
        balance, so the payment has no counterpart there: paid into that account, as into a depot by its balances or a
        category's account -- its bookings say its worth, the rest is its change in value. Not "Umbuchung nach … ohne
        Gegenbuchung" under Unklar, and the IBAN goes before the category's account and your choice for the recipient. Without a
        saving category (none, a transfer's, an expense's) the missing counter-booking stays unclear; a bank account takes nothing."""
        nz = lambda z: {m: v for m, v in z["amounts"].items() if v}
        cat = "Sparen & Anlegen\\Depot"
        with mock.patch.dict(ACCOUNTS, {"dalt": ("Depot alt", "Privat", "securities", "DE16", "offline")}):
            base = [(1, "giro", date(2026, 1, 2), 9000.0, {"cat": "Gehalt"}),
                    (100, "dalt", date(2026, 1, 31), 1020.0, {"name": "Bestand"}), (101, "dalt", date(2026, 2, 28), 470.0, {"name": "Bestand"})]
            pays = [(11, "giro", date(2026, 1, 10), -1000.0, {"cat": cat, "name": "Broker", "iban": "DE16"}),
                    (12, "giro", date(2026, 2, 10), -500.0, {"cat": cat, "name": "Broker", "iban": "DE16"}),
                    (13, "giro", date(2026, 4, 10), -800.0, {"cat": cat, "name": "Broker", "iban": "DE15"}),
                    (14, "giro", date(2026, 5, 10), -300.0, {"cat": cat, "name": "Broker"})]
            who = report.party_key(next(t for t in make_ledger(base + pays).txs if t.id == 14))
            for cf in ({"category_to_account": {cat: "Depot"}}, {"recipient_to_account": {"g-Privat": {who: "Depot"}}}, {}):
                data = build(base + pays, {"cashflow": cf})
                self.assertAddsUp(data)
                inv, val = rows(data["Privat"], "investing"), rows(data["Privat"], "valuation")
                self.assertEqual((nz(inv["Depot alt"]), inv["Depot alt"]["account"], inv["Depot alt"]["nw"], inv["Depot alt"]["group"]),
                                 ({"2026-01": -1000.0, "2026-02": -500.0}, "dalt", False, "Wertpapiere & Geldanlagen"), cf)
                self.assertEqual(nz(val["Depot alt"]), {"2026-01": 20.0, "2026-02": -30.0}, cf)       # only what its worth did beside the payments
                self.assertEqual(nz(inv["Depot"]), {"2026-04": -800.0}, cf)                           # its IBAN: the depot by its balances, as before
                self.assertEqual(sum(sum(z["amounts"].values()) for z in inv.values() if z["row"].startswith("Sparen & Anlegen / Depot")), -300.0, cf)
                self.assertFalse(rows(data["Privat"], "unclear"), cf)
                self.assertNotIn(11, {i for a in data["Privat"]["cashflow"]["saving_recipients"] for i in a["ids"]}, cf)
            # no saving category: the counter-booking in that account is missing -- unclear as before; a bank account takes nothing
            for i, x in enumerate(({"name": "Broker", "iban": "DE16"}, {"name": "Broker", "iban": "DE16", "cat": "Umbuchung"},
                                   {"name": "Broker", "iban": "DE16", "cat": "Lebensmittel"}, {"name": "Bank", "iban": "DE12", "cat": cat})):
                data = build(base + [(20, "giro", date(2026, 3, 10), -700.0, x)], {"cashflow": {"category_to_account": {cat: "Depot"}}})
                self.assertAddsUp(data)
                u = rows(data["Privat"], "unclear")
                name = "Depot alt" if x["iban"] == "DE16" else "Tagesgeld"
                self.assertEqual(nz(u["Umbuchung nach %s ohne Gegenbuchung" % name]), {"2026-03": -700.0}, x)
                self.assertNotIn("Depot alt", rows(data["Privat"], "investing"), x)

    def test_learned_from_transfers_is_no_estimate(self):
        import categorize as C
        txs = [(1, "giro", date(2026, 1, 5), -100.0, {"name": "Ich", "cat": "Umbuchung"}), (2, "giro", date(2026, 1, 9), -100.0, {"name": "Ich", "cat": "Umbuchung"}),
               (3, "giro", date(2026, 2, 9), -700.0, {"name": "Ich"})]
        led = make_ledger(txs)
        d = C.empty(); C.learn(d, led)
        config = core.merged_config({"balance": {"roles": {k: v[2] for k, v in ACCOUNTS.items()}}})
        b = next(x for x in core.bereiche_for(led, config) if x["name"] == "Privat")
        r = rows(report.build_dataset(led, config, {}, TODAY, b, {k: v[2] for k, v in ACCOUNTS.items()}, learned=d))
        self.assertEqual(r["Ohne Kategorie"]["amounts"]["2026-02"], -700.0)

    def test_property_keeps_its_reserve_unless_you_choose(self):
        im = [{"id": "i1", "name": "Parkweg", "area": "g-Muster GbR", "category": "Vermietung\\Parkweg"}]
        txs = [(1, "kk", date(2026, 2, 3), 1000.0, {"cat": "Vermietung\\Parkweg\\Miete"}),
               (2, "kk", date(2026, 2, 4), -100.0, {"cat": "Vermietung\\Parkweg\\Rücklage"})]
        g = rows(build(txs, {"real_estate": im})["Muster GbR"])
        self.assertEqual(g["Parkweg · Kosten"]["amounts"]["2026-02"], -100.0)                           # proposal "saving" does not count here
        data = build(txs, {"real_estate": im, "cashflow": {"positions": {"Vermietung / Parkweg / Rücklage": "saving"}}})
        self.assertAddsUp(data)
        self.assertIn("Vermietung / Parkweg / Rücklage", rows(data["Muster GbR"]))

    def test_usual_transfer_names(self):
        import report as R
        chk = R.transfer_check(core.merged_config({}))
        for path in ("Umbuchungen", "Übertrag", "Finanzen / Eigene Konten", "Umbuchung / Sparplan"):
            self.assertTrue(chk(path), path)
        self.assertFalse(chk("Lebensmittel"))
        for path in ("Reisen / Transfer", "Übertrag / Familie Ausland", "Transfer"):          # only the category's own usual name
            self.assertFalse(chk(path), path)
        self.assertFalse(R.transfer_check(core.merged_config({"cashflow": {"positions": {"Übertrag": "other_expenses"}}}))("Übertrag"))

    def test_transfer_names_with_a_note(self):
        """A usual transfer name with a note in brackets after it -- "Umbuchung (zwischen eigenen Konten)", "Umbuchung (Parkweg)"
        below a property -- is a transfer as well (3.17.90; before, one without its counterpart counted as other expenses, below
        a property as its costs, and the property's actual figures and the tax overview took it for rent or costs)."""
        import report as R
        import tax
        chk = R.transfer_check(core.merged_config({}))
        for path in ("Umbuchungen / Umbuchung (zwischen eigenen Konten)", "Vermietung / Parkweg / Umbuchung (Parkweg)", "Übertrag (Tagesgeld)",
                     "Eigene Konten (Bank)"):
            self.assertTrue(chk(path), path)
        for path in ("Gebühren (Umbuchung)", "Reisen (Transfer)", "Umbuchungen / Sparen & Anlegen / Rentenversicherung", "Umbuchung Sparen"):
            self.assertFalse(chk(path), path)
        for cat in ("Umbuchungen\\Umbuchung (zwischen eigenen Konten)", "Vermietung\\Parkweg\\Umbuchung (Parkweg)"):
            data = build([(1, "kk", date(2026, 3, 1), 900.0, {"cat": "Vermietung\\Parkweg\\Miete"}),
                          (2, "kk", date(2026, 3, 10), -50.0, {"cat": cat})],                    # its counterpart is missing
                         {"real_estate": [{"id": "i1", "name": "Parkweg", "area": "g-Muster GbR", "category": "Vermietung\\Parkweg"}]})
            self.assertAddsUp(data)
            g = rows(data["Muster GbR"])
            spent = {r: z["amounts"].get("2026-03") for sec in ("income", "expenses") for r, z in rows(data["Muster GbR"], sec).items() if z["amounts"].get("2026-03")}
            self.assertEqual(spent, {"Parkweg · Miete": 900.0}, cat)
            self.assertEqual(g["Umbuchung ohne erkannten Partner"]["amounts"]["2026-03"], -50.0, cat)
        # the property's actual figures of the year (Immobilien -> Soll/Ist) and the tax overview leave it out
        txs = [(1, "kk", date(2026, 2, 5), 1500.0, {"cat": "Vermietung\\Parkweg\\Miete"}), (2, "kk", date(2026, 2, 3), -800.0, {"cat": "Vermietung\\Parkweg\\Hausgeld"}),
               (3, "kk", date(2026, 2, 10), -5000.0, {"cat": "Vermietung\\Parkweg\\Umbuchung (Parkweg)"})]
        led = make_ledger(txs)
        roles = {k: v[2] for k, v in ACCOUNTS.items()}
        im = {"id": "i1", "name": "Parkweg", "area": "g-Muster GbR", "category": "Vermietung\\Parkweg",
              "calcs": [{"id": "k", "active": True, "inputs": {"name": "Parkweg", "purchase_price": 100000, "transfer_date": "2026-01-01", "rent": {"net_rent_month": 1500}}}]}
        config = core.merged_config({"balance": {"roles": roles}, "real_estate": [im], "companies": [{"area": "Muster GbR"}]})
        year = core.immo_soll_ist(led, config, im, core.immo_results(config, TODAY)["i1"], roles, TODAY)[0]
        self.assertEqual((year["year"], year["rent_actual"], year["costs_actual"]), (2026, 1500.0, -800.0))
        kinds = [dict(e["years"]["2026"]["properties_list"]["Parkweg"]["kinds"]) for e in tax.build_tax(led, config, TODAY)["entities"]
                 if "Parkweg" in e["years"].get("2026", {}).get("properties_list", {})]
        self.assertEqual(kinds, [{"Hausgeld": -800.0, "Miete": 1500.0}])
        # your share of a property's result: to the cent as every share (half a cent up -- round() made 500.02 of 1000.05 x 0.5)
        led = make_ledger([(1, "kk", date(2026, 2, 5), 1800.05, {"cat": "Vermietung\\Parkweg\\Miete"}), (2, "kk", date(2026, 2, 3), -800.0, {"cat": "Vermietung\\Parkweg\\Hausgeld"})])
        areas = [dict(b, share=0.5) if b["name"] == "Muster GbR" else b for b in core.bereiche_for(led, config)]
        # (its AfA from its register: the purchase is not booked, so the calculation's -- 70 % of 100,000 plus 3.5 % land transfer
        # tax, 2 %: 1,449.00; -448.95 x 0.5 = -224.475, half a cent away from zero)
        o = next(e for e in tax.build_tax(led, config, TODAY, areas)["entities"] if e["name"] == "Muster GbR")["years"]["2026"]["properties_list"]["Parkweg"]
        self.assertEqual((o["depreciation"], o["depreciation_source"]), (1449.0, "register"))
        self.assertEqual((o["result"], o["share_result"]), (-448.95, -224.48))

    def test_transfer_follows_your_choice(self):
        cfg = {"cashflow": {"positions": {"Haushalt": "living", "Umbuchung / Sparplan": "other_expenses"}}}
        data = build([(1, "giro", date(2026, 2, 5), -30.0, {"cat": "Haushalt\\Umbuchung"}),
                      (2, "giro", date(2026, 2, 6), -40.0, {"cat": "Umbuchung\\Sparplan"}),
                      (3, "giro", date(2026, 2, 7), -50.0, {"cat": "Umbuchung\\Sonstiges"})], cfg)
        self.assertAddsUp(data)
        r = rows(data["Privat"])
        self.assertEqual(r["Lebenshaltung"]["amounts"]["2026-02"], -30.0)
        self.assertEqual(r["Sonstige Ausgaben"]["amounts"]["2026-02"], -40.0)
        self.assertEqual(r["Umbuchung ohne erkannten Partner"]["amounts"]["2026-02"], -50.0)            # still a transfer by its parent

    def test_same_position_named_for_a_company(self):
        data = build([(1, "kk", date(2026, 2, 3), -4000.0, {"name": "Vermieter", "purpose": "Miete Laden Februar"}),
                      (2, "giro", date(2026, 2, 3), -1200.0, {"name": "Vermieter", "purpose": "Miete Februar"})])
        self.assertEqual(rows(data["Muster GbR"])["Raumkosten"]["lbl"], ["pos_housing_g"])
        self.assertEqual(rows(data["Privat"])["Wohnen"]["amounts"]["2026-02"], -1200.0)

    def test_totals_for_planning_and_reading(self):
        # gross profit only where there is revenue; after interest and repayment (a new loan is no income); bank balance
        txs = [(1, "kk", date(2026, 1, 3), 10000.0, {"name": "Nexi", "purpose": "Kartenumsaetze"}),
               (2, "kk", date(2026, 1, 4), -6000.0, {"cat": "Wareneinkauf"}),
               (3, "kk", date(2026, 1, 5), -500.0, {"name": "Bank", "purpose": "Sollzinsen"}),
               (4, "vd", date(2026, 1, 6), 300.0, {"name": "Kontokorrent"}), (5, "kk", date(2026, 1, 6), -300.0, {"name": "Verkäuferdarlehen"}),
               (6, "vd", date(2026, 2, 1), -20000.0, {"name": "Kontokorrent"}), (7, "kk", date(2026, 2, 1), 20000.0, {"name": "Verkäuferdarlehen"})]
        led = make_ledger(txs)
        config = core.merged_config({"balance": {"roles": {k: v[2] for k, v in ACCOUNTS.items()}}})
        roles = {k: v[2] for k, v in ACCOUNTS.items()}
        b = next(x for x in core.bereiche_for(led, config) if x["name"] == "Muster GbR")
        ds = report.build_dataset(led, config, {}, TODAY, b, roles)
        report.apply_plan(ds, {}, config)
        su = ds["cashflow"]["sums"]
        self.assertEqual((su["2026-01"]["Rohertrag"], su["2026-01"]["operating"]), (4000.0, 4000.0))
        self.assertEqual(su["2026-01"]["Nach_Kapitaldienst"], 3200.0)                                  # minus interest and repayment
        self.assertEqual(su["2026-02"]["Nach_Kapitaldienst"], 0.0)                                     # the new loan does not count
        self.assertEqual((su["2026-01"]["bank"], su["2026-02"]["bank"]), (3200.0, 23200.0))
        # start + change = end, also with money in transit over a month end and with an account that comes later
        txs2 = [(1, "giro", date(2026, 1, 3), 5000.0, {"cat": "Gehalt"}), (2, "giro", date(2026, 2, 27), -1000.0, {"name": "Tagesgeld", "iban": "DE12"}),
                (3, "tg", date(2026, 3, 2), 1000.0, {"name": "Giro", "iban": "DE11"}), (4, "giro", date(2026, 4, 3), -50.0, {"cat": "Lebensmittel"})]
        led2 = make_ledger(txs2)
        ds2 = report.build_dataset(led2, config, {}, TODAY, next(x for x in core.bereiche_for(led2, config) if x["name"] == "Privat"), roles)
        report.apply_plan(ds2, {}, config)
        s2, ue = ds2["cashflow"]["sums"], ds2["cashflow"]["reconciliation"]
        ms = sorted(m for m in s2 if m >= "2026-01")
        for prev, m in zip(ms, ms[1:]):
            if m in ue:
                self.assertAlmostEqual(s2[m]["bank"] - s2[prev]["bank"], s2[m]["cash_change"], 2, m)
        self.assertEqual(s2["2026-01"]["bank"], 5000.0)
        p = rows(build([(1, "giro", date(2026, 1, 3), 100.0, {"cat": "Gehalt"})])["Privat"])
        self.assertIn("Arbeitseinkommen", p)
        # Cashflow-Positionen proposes what each area counts: income for you, staff costs of the company (the area with more bookings first)
        both = make_ledger([(1, "giro", date(2026, 1, 3), 100.0, {"cat": "Gehalt"}), (2, "kk", date(2026, 1, 3), -100.0, {"cat": "Gehalt"}),
                            (3, "kk", date(2026, 2, 3), -100.0, {"cat": "Gehalt"})])
        row = next(r for r in core.positions_overview(both, config, [], TODAY)["categories"] if r["path"] == "Gehalt")
        self.assertEqual((row["proposal"], row["proposal_also"]), ("staff", ["work_income"]))
        dsp = report.build_dataset(make_ledger([(1, "giro", date(2026, 1, 3), 100.0, {"cat": "Gehalt"})]), config, {}, TODAY,
                                   next(x for x in core.bereiche_for(led, config) if x["name"] == "Privat"), roles)
        report.apply_plan(dsp, {}, config)
        self.assertNotIn("Rohertrag", dsp["cashflow"]["sums"]["2026-01"])

    def test_learned_patterns_come_before_words(self):
        import categorize as C
        txs = [(1, "giro", date(2026, 1, 5), -40.0, {"name": "Supermarkt", "cat": "Lebensmittel"}),
               (2, "giro", date(2026, 1, 9), -45.0, {"name": "Supermarkt", "cat": "Lebensmittel"}),
               (3, "giro", date(2026, 2, 9), -50.0, {"name": "Supermarkt", "purpose": "Versicherung"})]
        led = make_ledger(txs)
        d = C.empty(); C.learn(d, led)
        config = core.merged_config({"balance": {"roles": {k: v[2] for k, v in ACCOUNTS.items()}}})
        b = next(x for x in core.bereiche_for(led, config) if x["name"] == "Privat")
        ds = report.build_dataset(led, config, {}, TODAY, b, {k: v[2] for k, v in ACCOUNTS.items()}, learned=d)
        r = rows(ds)
        self.assertEqual(r["Lebenshaltung"]["amounts"]["2026-02"], -50.0)                         # not "Versicherungen"
        self.assertEqual({x["category"] for x in r["Lebenshaltung"]["details"]}, {"Lebensmittel", ""})

    def test_a_property_has_its_own_rows(self):
        cfg = {"real_estate": [{"id": "i1", "name": "Parkweg", "area": "g-Muster GbR", "category": "Vermietung\\Parkweg"}]}
        data = build([(1, "kk", date(2026, 1, 3), 9500.0, {"cat": "Vermietung\\Parkweg\\Mieteinnahmen"}),
                      (2, "kk", date(2026, 2, 3), 9500.0, {"cat": "Vermietung\\Parkweg\\Mieteinnahmen"}),
                      (3, "kk", date(2026, 2, 4), -800.0, {"cat": "Vermietung\\Parkweg\\Hausgeld"})], cfg)
        self.assertAddsUp(data)
        g = rows(data["Muster GbR"])
        self.assertEqual((g["Parkweg · Miete"]["amounts"]["2026-02"], g["Parkweg · Miete"]["property_name"]), (9500.0, "Parkweg"))
        self.assertEqual(g["Parkweg · Kosten"]["amounts"]["2026-02"], -800.0)

    def test_proposals_for_purchases_loans_and_companies(self):
        """The user's check of the positions (2026-11-24, 3.17.87) against names people really use: buying a property is saving
        (it counted as the property's costs, "Wohnungskauf" as housing), a mortgage a repayment, early repayment charges
        interest; what a home of your own costs below "Wohnen" is housing; a company's travel, office and telephone run the
        business (travel stood under leisure), its fixed assets are an investment. And what must stay as it was, though a new
        word is part of it (the independent check of this change): the loan for the price is financing, "Kauf" below
        securities goes into the depot, "Gewerbesteuer" is a tax, "Kindergarten" education."""
        for path, inc, firm, want in (
                ("Vermietung / Parkweg / Kaufpreis", False, False, "saving"), ("Wohnungskauf", False, False, "saving"), ("Immobilie / Kauf", False, False, "saving"),
                ("Vermietung / Parkweg / Grunderwerbsteuer", False, False, "saving"), ("Vermietung / Parkweg / Zinsen Kaufpreisdarlehen", False, False, "loan_interest"),
                ("Hypothek", False, False, "repayment"), ("Vorfälligkeitsentschädigung", False, False, "loan_interest"),
                ("Tagesgeld", False, False, "saving"), ("Edelmetalle", False, False, "saving"), ("Zinsen Tagesgeld", True, False, "capital_income"),
                ("Wohnen / Hausgeld", False, False, "housing"), ("Wohnen / Grundsteuer", False, False, "housing"), ("Hausgeld", False, False, "property_costs"),
                ("Vermietung / Parkweg / Hausgeld", False, False, "property_costs"), ("Wohnen / Einrichtung", False, False, "living"),
                ("Handy", False, False, "housing"), ("Telefon & Internet", False, True, "operations"), ("Telefon & Internet", False, False, "housing"),
                ("Reisekosten", False, True, "operations"), ("Reisekosten", False, False, "leisure"), ("Bürobedarf", False, True, "operations"),
                ("Gewerbesteuer", False, True, "taxes"), ("Werbekosten", False, True, "operations"), ("Fremdleistungen", False, True, "goods"),
                ("Anlagevermögen", False, True, "saving"), ("Nebenkosten des Geldverkehrs", False, True, "administration"),
                ("Büromaterial", False, True, "operations"), ("Fahrzeugkosten", False, True, "mobility"),
                ("Berufsunfähigkeit", False, False, "insurance"), ("Autokauf", False, False, "mobility"), ("Kauf", False, False, "other_expenses"),
                # as before
                ("Kaufpreisdarlehen / Tilgung", False, False, "repayment"), ("Vermietung / Parkweg / Tilgung Kaufpreisdarlehen", False, False, "repayment"),
                ("Darlehen / Kaufpreisdarlehen", True, False, "repayment"), ("Wertpapiere / Kauf", False, False, "saving"),
                ("Waren / Ankauf", False, True, "goods"), ("Umsatzsteuer / Erwerb", False, True, "vat"), ("Kleidung / Kauf", False, False, "living"),
                ("Einkommen / Erwerb", True, False, "other_income"), ("Kinder / Kindergarten", False, False, "education"),
                ("Wartung Maschinen", False, True, "other_expenses"), ("Personal / Vermögenswirksame Leistungen", False, True, "staff"),
                ("Raumkosten / Reinigung", False, True, "housing"), ("Versicherungen / Mitgliedsbeitrag", False, False, "insurance"),
                ("Haushalt / Hausrat", False, False, "living"), ("IT-Leasing", False, True, "other_expenses"), ("Hypothekenzinsen", False, False, "loan_interest")):
            self.assertEqual(report.propose_position(path, inc, firm), want, (path, inc, firm))
        self.assertEqual([report.purchase_kind(c) for c in ("Sparen & Anlegen / Kaufnebenkosten", "Parkweg / Kaufpreis", "Immobilie / Kauf", "Kaufpreisdarlehen / Zinsen",
                                                            "Kaufpreisdarlehen", "Einkauf", "Wertpapiere / Kauf", "Beteiligungen / Erwerb")],
                         ["costs", "price", "price", "", "", "", "", "price"])

    def test_a_purchase_belongs_to_what_was_bought(self):
        """Price and purchase costs paid for an asset kept by its bookings count as an investment in it (3.18.53; before: "without
        target account"): a property's -- from a category below its own, by itself, once its account is named -- and a
        participation's by the account chosen for its category. What its account says stays its worth: the costs never raised
        it, so they stand against its change in value; the same whether the price has its counter-booking there or not."""
        from unittest import mock
        more = {"haus": ("Haus Parkweg", "Privat", "real_estate", None, "offline"), "bet": ("Beteiligung Extern AG", "Privat", "participations", None, "offline")}
        im = {"id": "p1", "name": "Parkweg", "area": "g-Privat", "category": "Vermietung\\Parkweg", "property_account": "Haus Parkweg"}
        txs = [(1, "giro", date(2025, 1, 10), 500000.0, {"cat": "Gehalt"}),
               (2, "giro", date(2025, 2, 1), -100000.0, {"cat": "Vermietung\\Parkweg\\Kaufpreis"}), (3, "haus", date(2025, 2, 1), 100000.0, {}),
               (4, "giro", date(2025, 2, 3), -14000.0, {"cat": "Vermietung\\Parkweg\\Kaufnebenkosten"}),
               (5, "giro", date(2025, 3, 5), -300.0, {"cat": "Vermietung\\Parkweg\\Kosten"}),
               (6, "giro", date(2025, 4, 1), -200000.0, {"cat": "Beteiligungen\\Extern AG\\Kaufpreis"}),
               (7, "giro", date(2025, 4, 2), -3000.0, {"cat": "Beteiligungen\\Extern AG\\Kaufnebenkosten"}),
               (8, "bet", date(2025, 4, 20), 210000.0, {"purpose": "Wert"})]
        cfg = {"real_estate": [im], "cashflow": {"category_to_account": {"Beteiligungen\\Extern AG": "Beteiligung Extern AG"}}}
        with mock.patch.dict(ACCOUNTS, more):
            data = build(txs, cfg)
            self.assertAddsUp(data)
            p, val = rows(data["Privat"], "investing"), rows(data["Privat"], "valuation")
            costs = p["Vermietung / Parkweg / Kaufnebenkosten"]
            self.assertEqual((costs["amounts"]["2025-02"], costs["account"], costs["group"], costs["nw"]), (-14000.0, "haus", "Immobilien", False))
            self.assertEqual(sum(z["amounts"]["2025-02"] for z in p.values() if z.get("account") == "haus"), -114000.0)
            self.assertEqual(val["Haus Parkweg"]["amounts"]["2025-02"], -14000.0)          # its account says 100.000: 14.000 paid beyond its worth
            for cat, amount in (("Kaufpreis", -200000.0), ("Kaufnebenkosten", -3000.0)):
                z = p["Beteiligungen / Extern AG / " + cat]
                self.assertEqual((z["amounts"]["2025-04"], z["account"], z["group"], z["nw"]), (amount, "bet", "Beteiligungen", False), cat)
            self.assertEqual(val["Beteiligung Extern AG"]["amounts"]["2025-04"], 7000.0)   # worth 210.000, paid 203.000
            self.assertFalse([z for z in list(p) + list(val) if "ohne Zielkonto" in z or "extern" in z])
            self.assertEqual(rows(data["Privat"])["Parkweg · Kosten"]["amounts"]["2025-03"], -300.0)      # what it costs to run: as before
            # the price without a counter-booking of its own: the same rows, the same change in value (its worth booked later)
            late = [e for e in txs if e[0] != 3] + [(3, "haus", date(2025, 2, 20), 100000.0, {"purpose": "Wert"})]
            data = build(late, cfg)
            self.assertAddsUp(data)
            p = rows(data["Privat"], "investing")
            self.assertEqual(sum(z["amounts"]["2025-02"] for z in p.values() if z.get("account") == "haus"), -114000.0)
            self.assertEqual(rows(data["Privat"], "valuation")["Haus Parkweg"]["amounts"]["2025-02"], -14000.0)
            # the property's account not named, or the property another area's: as before -- its costs leave the net worth
            for other in (dict(im, property_account=None), dict(im, area="g-Kinder")):
                data = build(txs, dict(cfg, real_estate=[other]))
                self.assertAddsUp(data)
                z = rows(data["Privat"], "investing")["Vermietung / Parkweg / Kaufnebenkosten → extern"]
                self.assertEqual((z["amounts"]["2025-02"], z["account"], z["nw"]), (-14000.0, None, True))
            # a category that is no purchase never goes into the property's account by itself
            data = build(txs + [(9, "giro", date(2025, 5, 2), -500.0, {"cat": "Vermietung\\Parkweg\\Rücklage"})],
                         dict(cfg, cashflow=dict(cfg["cashflow"], positions={"Vermietung / Parkweg / Rücklage": "saving"})))
            self.assertAddsUp(data)
            self.assertNotEqual(rows(data["Privat"], "investing")["Vermietung / Parkweg / Rücklage"]["account"], "haus")

    def test_saving_below_an_investments_branch_finds_its_account(self):
        """What goes under the branch of an investment you set up is paid into its account by itself -- price, costs and savings
        alike; not where two of its accounts could take it, none does, or it is another area's; your own choice for the
        category or the recipient stays before it, and a property's category inside the branch follows the property."""
        from unittest import mock
        more = {"bet": ("Beteiligung Extern AG", "Privat", "participations", None, "offline"), "rente": ("Rentenplan", "Privat", "other", None, "offline"),
                "haus": ("Haus Parkweg", "Privat", "real_estate", None, "offline")}
        iv = {"id": "iv1", "name": "Extern AG", "kind": "participation", "area": "g-Privat", "accounts": ["Beteiligung Extern AG"], "loans": [], "categories": ["Beteiligungen\\Extern AG"]}
        txs = [(1, "giro", date(2025, 1, 10), 500000.0, {"cat": "Gehalt"}),
               (2, "giro", date(2025, 4, 1), -200000.0, {"cat": "Beteiligungen\\Extern AG\\Kaufpreis", "name": "Notar Beispiel"}),
               (3, "giro", date(2025, 4, 2), -3000.0, {"cat": "Beteiligungen\\Extern AG\\Kaufnebenkosten"}),
               (4, "giro", date(2025, 5, 2), -700.0, {"cat": "Beteiligungen\\Extern AG\\Aufstockung"}),
               (5, "bet", date(2025, 4, 20), 210000.0, {"purpose": "Wert"})]
        pos = {"Beteiligungen / Extern AG / Aufstockung": "saving"}
        into = lambda data: {z["row"].split(" / ")[-1]: z.get("account") for z in rows(data["Privat"], "investing").values()
                             if z["row"].startswith("Beteiligungen / Extern AG / ")}
        with mock.patch.dict(ACCOUNTS, more):
            def run(inv, cf=None, extra=(), **cfg):
                data = build(txs + list(extra), dict({"investments": inv, "cashflow": dict({"positions": pos}, **(cf or {}))}, **cfg))
                self.assertAddsUp(data)
                return data
            data = run([iv])
            self.assertEqual(into(data), {"Kaufpreis": "bet", "Kaufnebenkosten": "bet", "Aufstockung": "bet"})
            self.assertEqual(rows(data["Privat"], "valuation")["Beteiligung Extern AG"]["amounts"]["2025-04"], 7000.0)
            self.assertFalse([a for a in data["Privat"]["cashflow"]["saving_recipients"] if a["open"]])
            self.assertEqual(into(run([dict(iv, area="")])), into(data))
            self.assertEqual(into(run([dict(iv, accounts=["Beteiligung Extern AG", "Gibt es nicht"])])), into(data))
            for other in (dict(iv, accounts=["Beteiligung Extern AG", "Rentenplan"]), dict(iv, accounts=[]), dict(iv, area="g-Kinder")):
                got = into(run([other]))
                self.assertNotIn("bet", got.values(), other)
            self.assertEqual(set(into(run([iv], {"category_to_account": {"Beteiligungen\\Extern AG": "Rentenplan"}})).values()), {"rente"})
            im = {"id": "p1", "name": "Parkweg", "area": "g-Privat", "category": "Beteiligungen\\Extern AG\\Parkweg", "property_account": "Haus Parkweg"}
            p = rows(run([iv], extra=[(6, "giro", date(2025, 6, 2), -90.0, {"cat": "Beteiligungen\\Extern AG\\Parkweg\\Kaufpreis"})], real_estate=[im])["Privat"], "investing")
            self.assertEqual(p["Beteiligungen / Extern AG / Parkweg / Kaufpreis"]["account"], "haus")
            self.assertEqual(p["Beteiligungen / Extern AG / Kaufpreis"]["account"], "bet")

    def test_random_investment_branches(self):
        """Random branches with an account or none, one below the other, and payments under them: each saving payment is in the
        account of the nearest branch that has one, and the cash flow adds up."""
        from unittest import mock
        for seed in F.fuzz_seeds("Anlage aus dem Ast"):
            rnd = random.Random(seed)
            more = {"a%d" % i: ("Anlage %d" % i, "Privat", rnd.choice(["participations", "other", "tangibles"]), None, "offline") for i in range(3)}
            paths = ["Fonds", "Fonds\\Nord", "Fonds\\Nord\\Tranche", "Fonds\\Sued"]
            invs = [{"id": "iv%d" % i, "name": p, "area": "g-Privat", "accounts": ["Anlage %d" % i], "loans": [], "categories": [p]}
                    for i, p in enumerate(rnd.sample(paths, rnd.randint(1, 3)))]
            txs = [(1, "giro", date(2025, 1, 10), 50000.0, {"cat": "Gehalt"})]
            for n in range(2, rnd.randint(4, 12)):
                txs.append((n, "giro", date(2025, rnd.randint(2, 11), rnd.randint(1, 28)), -round(rnd.uniform(1, 900), 2), {"cat": rnd.choice(paths), "name": "P%d" % n}))
            with self.subTest(seed=seed), mock.patch.dict(ACCOUNTS, more):
                data = build(txs, {"investments": invs, "cashflow": {"positions": {"Fonds": "saving"}}})
                self.assertAddsUp(data)
                got = rows(data["Privat"], "investing")
                for path in {t[4]["cat"] for t in txs[1:]}:
                    up = [i for i, iv in enumerate(invs) if path == iv["categories"][0] or path.startswith(iv["categories"][0] + "\\")]
                    want = "a%d" % max(up, key=lambda i: len(invs[i]["categories"][0])) if up else None
                    row = [z for z in got.values() if z["row"] == path.replace("\\", " / ")]
                    if want:
                        self.assertEqual([z["account"] for z in row], [want], path)

    def test_buying_a_property_is_no_cost_of_it(self):
        """Price and purchase costs booked below the property's own category: an investment, not its costs -- the price finds
        its counter-booking in the property's account (it counted as costs, the counter-booking as a change in value), the
        costs leave the net worth Kontor sees. A price without a counter-booking goes into no depot."""
        from unittest import mock
        cfg = {"real_estate": [{"id": "i1", "name": "Parkweg", "area": "g-Muster GbR", "category": "Vermietung\\Parkweg"}]}
        with mock.patch.dict(ACCOUNTS, {"haus": ("Haus Parkweg", "Muster GbR", "real_estate", None, "offline")}):
            data = build([(1, "kk", date(2025, 12, 2), 150000.0, {"cat": "Mieteinnahmen"}),
                          (2, "kk", date(2026, 1, 3), -100000.0, {"cat": "Vermietung\\Parkweg\\Kaufpreis"}), (3, "haus", date(2026, 1, 3), 100000.0, {}),
                          (4, "kk", date(2026, 1, 10), -12000.0, {"cat": "Vermietung\\Parkweg\\Kaufnebenkosten"}),
                          (5, "kk", date(2026, 2, 3), -800.0, {"cat": "Vermietung\\Parkweg\\Hausgeld"})], cfg)
            self.assertAddsUp(data)
            g = rows(data["Muster GbR"])
            self.assertEqual((g["Haus Parkweg"]["amounts"]["2026-01"], g["Haus Parkweg"]["group"], g["Haus Parkweg"]["nw"]), (-100000.0, "Immobilien", False))
            self.assertEqual((g["Parkweg · Kosten"]["amounts"]["2026-01"], g["Parkweg · Kosten"]["amounts"]["2026-02"]), (0.0, -800.0))
            extern = g["Vermietung / Parkweg / Kaufnebenkosten → extern"]
            self.assertEqual((extern["amounts"]["2026-01"], extern["nw"]), (-12000.0, True))
            self.assertFalse([z for z in rows(data["Muster GbR"], "valuation").values() if any(z["amounts"].values())])
        data = build([(1, "giro", date(2025, 12, 5), 90000.0, {"cat": "Gehalt"}), (2, "giro", date(2026, 1, 3), -50000.0, {"cat": "Immobilienkauf"}),
                      (3, "giro", date(2026, 2, 3), -500.0, {"cat": "Sparen"})])
        self.assertAddsUp(data)
        p = rows(data["Privat"])
        self.assertEqual((p["Immobilienkauf"]["account"], p["Sparen"]["account"]), (None, "depot"))          # the price: not into the only depot
        self.assertEqual(p["Anlage ohne Zielkonto"]["amounts"]["2026-01"], -50000.0)
        data = build([(1, "giro", date(2025, 12, 5), 9000.0, {"cat": "Gehalt"}), (2, "giro", date(2026, 1, 3), -5000.0, {"cat": "Wertpapiere\\Kauf"})])
        self.assertEqual(rows(data["Privat"])["Wertpapiere / Kauf"]["account"], "depot")                    # securities bought: into the depot, as before
        # the property's actual costs of the year (Immobilien -> Soll/Ist) and the tax overview leave the purchase out as well
        txs = [(1, "kk", date(2026, 1, 3), -100000.0, {"cat": "Vermietung\\Parkweg\\Kaufpreis"}), (2, "kk", date(2026, 1, 10), -12000.0, {"cat": "Vermietung\\Parkweg\\Kaufnebenkosten"}),
               (3, "kk", date(2026, 2, 3), -800.0, {"cat": "Vermietung\\Parkweg\\Hausgeld"}), (4, "kk", date(2026, 2, 5), 1500.0, {"cat": "Vermietung\\Parkweg\\Miete"})]
        led = make_ledger(txs)
        roles = {k: v[2] for k, v in ACCOUNTS.items()}
        im = dict(cfg["real_estate"][0], calcs=[{"id": "k", "active": True, "inputs": {"name": "Parkweg", "purchase_price": 100000, "transfer_date": "2026-01-01",
                                                                                         "rent": {"net_rent_month": 1500}}}])
        config = core.merged_config({"balance": {"roles": roles}, "real_estate": [im], "companies": [{"area": "Muster GbR"}]})
        year = core.immo_soll_ist(led, config, im, core.immo_results(config, TODAY)["i1"], roles, TODAY)[0]
        self.assertEqual((year["year"], year["rent_actual"], year["costs_actual"]), (2026, 1500.0, -800.0))
        import tax
        kinds = [dict(e["years"]["2026"]["properties_list"]["Parkweg"]["kinds"]) for e in tax.build_tax(led, config, TODAY)["entities"]
                 if "Parkweg" in e["years"].get("2026", {}).get("properties_list", {})]
        self.assertEqual(kinds, [{"Hausgeld": -800.0, "Miete": 1500.0}])

    def test_interest_received_is_income_and_interest_not_paid_a_debt_taken_up(self):
        """The user, 2026-11-25: interest received is investment income, also on a loan you granted and keep in an account
        (it stood under investing); interest you pay stays with financing. Interest charged to a loan in a month in which
        less was credited to it raises the debt -- taken up, never a repayment above zero; by the loan account's own bookings,
        so a rate that left the bank in January and was credited in February still nets with February's interest."""
        nz = lambda z: {m: v for m, v in z["amounts"].items() if v}
        data = build([(1, "giro", date(2025, 12, 5), 50000.0, {"cat": "Gehalt"}),
                      (2, "giro", date(2026, 1, 15), -10000.0, {"name": "Freund"}), (3, "ford", date(2026, 1, 15), 10000.0, {"name": "Freund"}),
                      (4, "ford", date(2026, 2, 28), 50.0, {"purpose": "Zinsen"}),
                      (5, "giro", date(2026, 3, 1), 550.0, {"name": "Freund"}), (6, "ford", date(2026, 3, 1), -550.0, {"name": "Freund"})])
        self.assertAddsUp(data)
        p = data["Privat"]
        # received: investment income under investing (DRS 21, user 2026-11-26), beside the loan -- it raises net worth
        z = rows(p, "investing")["Kapitalerträge"]
        self.assertEqual((nz(z), [d["category"] for d in z["details"]], z["group"], z["kind"], z["nw"]), ({"2026-02": 50.0}, [""], "Kapitalerträge", "capital_income", True))
        self.assertNotIn("Kapitalerträge", rows(p, "income"))
        self.assertEqual(nz(rows(p, "investing")["Darlehen an Freund / Rückzahlung"]), {"2026-01": -10000.0, "2026-02": -50.0, "2026-03": 550.0})
        self.assertNotIn("Darlehen an Freund / Zinsen", rows(p))
        loan = [(1, "giro", date(2025, 12, 5), 5000.0, {"cat": "Gehalt"}),
                (2, "kredit", date(2026, 1, 2), -20000.0, {"cat": "Umbuchung"}), (3, "giro", date(2026, 1, 2), 20000.0, {"cat": "Umbuchung"}),
                (4, "kredit", date(2026, 2, 28), -100.0, {"purpose": "Zinsen 02/2026"}), (5, "kredit", date(2026, 3, 31), -100.0, {"purpose": "Zinsen 03/2026"}),
                (6, "kredit", date(2026, 4, 30), -100.0, {"purpose": "Zinsen 04/2026"}),
                (7, "giro", date(2026, 4, 15), -600.0, {"name": "Onkel"}), (8, "kredit", date(2026, 4, 15), 600.0, {"name": "Onkel"}),
                (9, "giro", date(2026, 5, 15), -60.0, {"name": "Onkel"}), (10, "kredit", date(2026, 5, 15), 60.0, {"name": "Onkel"}),
                (11, "kredit", date(2026, 5, 31), -100.0, {"purpose": "Zinsen 05/2026"})]
        data = build(loan)
        self.assertAddsUp(data)
        f = rows(data["Privat"], "financing")
        self.assertEqual(nz(f["Privatkredit / Aufnahme"]), {"2026-01": 20000.0, "2026-02": 100.0, "2026-03": 100.0, "2026-05": 40.0})          # May: a rate below its interest
        self.assertEqual((nz(f["Privatkredit / Tilgung"]), f["Privatkredit / Aufnahme"]["nw"]), ({"2026-04": -500.0}, False))
        self.assertEqual(nz(f["Privatkredit / Zinsen"]), {"2026-02": -100.0, "2026-03": -100.0, "2026-04": -100.0, "2026-05": -100.0})
        self.assertEqual({m: v for m, v in f["Privatkredit / Tilgung"]["plan_hist"].items() if v}, {"2026-02": 100.0, "2026-03": 100.0, "2026-04": -500.0, "2026-05": 40.0})
        # a rate that left the bank on 29 January, credited to the loan on 1 February, its interest booked on the 28th: as before
        f = rows(build([(1, "giro", date(2025, 12, 5), 5000.0, {"cat": "Gehalt"}), (2, "kredit", date(2025, 12, 6), -9000.0, {}),
                        (3, "giro", date(2026, 1, 29), -1000.0, {"name": "Onkel"}), (4, "kredit", date(2026, 2, 1), 1000.0, {"name": "Onkel"}),
                        (5, "kredit", date(2026, 2, 28), -250.0, {"purpose": "Zinsen"})])["Privat"], "financing")
        self.assertEqual((nz(f["Privatkredit / Tilgung"]), "Privatkredit / Aufnahme" in f), ({"2026-01": -1000.0, "2026-02": 250.0}, False))
        # the plan: a debt that only grows by its interest keeps growing -- nothing leaves the bank for it
        grows = [(1, "giro", date(2025, 3, 5), 5000.0, {"cat": "Gehalt"}), (2, "kredit", date(2025, 3, 6), -20000.0, {"cat": "Umbuchung"}),
                 (3, "giro", date(2025, 3, 6), 20000.0, {"cat": "Umbuchung"})]
        d = date(2025, 4, 28)
        while d < TODAY:
            grows.append((len(grows) + 10, "kredit", d, -100.0, {"purpose": "Zinsen"}))
            d = date(d.year + d.month // 12, d.month % 12 + 1, 28)
        ds = build(grows)["Privat"]
        report.apply_plan(ds, {}, core.merged_config({}))
        first, last = ds["plan_months"][0], ds["months"][-1]
        f = rows(ds, "financing")
        self.assertEqual((f["Privatkredit / Tilgung"]["plan"]["amounts"][first], f["Privatkredit / Zinsen"]["plan"]["amounts"][first]), (100.0, -100.0))
        proj = {r["id"]: r["amounts"][first] for r in ds["balance"]["projection"]["rows"]}
        owed = next(r for r in ds["balance"]["rows"] if r["id"] == "kredit")["amounts"][last]
        june = next(r for r in ds["balance"]["projection"]["rows"] if r["id"] == "kredit")["amounts"][ds["plan_running"]]          # its interest is still to come too
        self.assertEqual((round(june - owed, 2), round(proj["kredit"] - june, 2), round(ds["balance"]["projection"]["cash"][first] - 25000.0, 2)), (-100.0, -100.0, 0.0))

    def test_a_rate_credited_in_parts(self):
        """The bank credits the whole rate on the loan in parts -- repayment and interest as credits of their own -- and
        charges the interest apart: one transfer, the parts its other side (the rate stood under "unclear", the parts as a
        change in value of the loan). The interest charged makes the interest row, the rest of the rate is the repayment; over
        the month end the parts are in transit. Parts that do not add up to the rate are none."""
        nz = lambda z: {m: v for m, v in z["amounts"].items() if v}
        base = [(1, "giro", date(2025, 12, 5), 50000.0, {"cat": "Gehalt"}), (2, "darl", date(2025, 12, 6), -90000.0, {})]
        rate = (3, "giro", date(2026, 2, 1), -1000.0, {"iban": "DE13", "purpose": "Rate"})
        for what, extra, want in (
                ("repayment and interest credited, the interest charged", [(4, "darl", date(2026, 2, 1), 700.0, {"purpose": "Tilgung"}),
                 (5, "darl", date(2026, 2, 1), 300.0, {"purpose": "Zinsen"}), (6, "darl", date(2026, 2, 1), -300.0, {"purpose": "Zinsen"})],
                 ({"2026-02": -700.0}, {"2026-02": -300.0})),
                ("... the interest charged at the month end", [(4, "darl", date(2026, 2, 3), 640.0, {"purpose": "Tilgung"}),
                 (5, "darl", date(2026, 2, 3), 360.0, {"purpose": "Zinsen"}), (6, "darl", date(2026, 2, 28), -360.0, {"purpose": "Sollzinsen"})],
                 ({"2026-02": -640.0}, {"2026-02": -360.0})),
                ("three parts, nothing charged", [(4, "darl", date(2026, 2, 2), 500.0, {}), (5, "darl", date(2026, 2, 2), 300.0, {}),
                 (6, "darl", date(2026, 2, 2), 200.0, {})], ({"2026-02": -1000.0}, {}))):
            data = build(base + [rate] + extra)
            self.assertAddsUp(data)
            p = data["Privat"]
            f = rows(p, "financing")
            self.assertEqual((nz(f["Darlehen Hausbau / Tilgung"]), nz(f.get("Darlehen Hausbau / Zinsen", {"amounts": {}}))), want, what)
            self.assertFalse(rows(p, "unclear"), what)
            self.assertFalse([z["row"] for z in rows(p, "valuation").values() if any(v for m, v in z["amounts"].items() if m >= "2026-01")], what)
        # over the month end: credited in March, the rate in transit
        data = build(base + [(3, "giro", date(2026, 2, 27), -1000.0, {"iban": "DE13"}), (4, "darl", date(2026, 3, 2), 750.0, {}),
                             (5, "darl", date(2026, 3, 2), 250.0, {"purpose": "Zinsen"}), (6, "darl", date(2026, 3, 2), -250.0, {"purpose": "Zinsen"})])
        self.assertAddsUp(data, allow=("ue_unterwegs",))
        f = rows(data["Privat"], "financing")
        self.assertEqual((nz(f["Darlehen Hausbau / Tilgung"]), nz(f["Darlehen Hausbau / Zinsen"])), ({"2026-02": -1000.0, "2026-03": 250.0}, {"2026-03": -250.0}))
        self.assertFalse(rows(data["Privat"], "unclear"))
        # parts that do not add up to the rate, or a credit that is the whole rate beside them: no parts of it
        for extra in ([(4, "darl", date(2026, 2, 1), 700.0, {}), (5, "darl", date(2026, 2, 1), 250.0, {})],
                      [(4, "darl", date(2026, 2, 1), 1000.0, {}), (5, "darl", date(2026, 2, 1), 600.0, {}), (6, "darl", date(2026, 2, 1), 400.0, {})]):
            data = build(base + [rate] + extra)
            self.assertAddsUp(data)
            f = rows(data["Privat"], "financing")
            self.assertNotEqual(nz(f.get("Darlehen Hausbau / Tilgung", {"amounts": {}})).get("2026-02"), -1000.0 if len(extra) == 2 else None, extra)

    def test_a_loan_that_credits_only_the_repayment(self):
        """The user, 2026-11-25: the loan accounts he knows credit the whole rate and book the interest apart; others should
        work as well. A lender's account that credits only the repayment part: the rate that left the bank names the loan
        (its IBAN), the credit there is smaller -- the credit is the repayment, the rest the interest (the rate stood under
        "unclear", the credit as a change in value). Not where the loan books its interest itself, the credit is no part of
        the rate, or the rate does not name the loan."""
        from unittest import mock
        from model import MARK
        nz = lambda z: {m: v for m, v in z["amounts"].items() if v}
        base = [(1, "giro", date(2025, 12, 5), 50000.0, {"cat": "Gehalt"}), (2, "darl", date(2025, 12, 6), -90000.0, {})]
        data = build(base + [(3, "giro", date(2026, 2, 1), -1000.0, {"iban": "DE13"}), (4, "darl", date(2026, 2, 1), 800.0, {"iban": "DE11"}),
                             (5, "giro", date(2026, 3, 30), -1000.0, {"iban": "DE13"}), (6, "darl", date(2026, 4, 1), 803.0, {"iban": "DE11"}),
                             (7, "giro", date(2026, 5, 2), -1000.0, {"iban": "DE13", "cat": "Wohnen"}), (8, "darl", date(2026, 5, 4), 806.0, {})])
        self.assertAddsUp(data, allow=("ue_unterwegs",))
        p = data["Privat"]
        f = rows(p, "financing")
        self.assertEqual(nz(f["Darlehen Hausbau / Tilgung"]), {"2026-02": -800.0, "2026-03": -803.0, "2026-05": -806.0})
        self.assertEqual((nz(f["Darlehen Hausbau / Zinsen"]), f["Darlehen Hausbau / Zinsen"]["nw"]), ({"2026-02": -200.0, "2026-03": -197.0, "2026-05": -194.0}, True))
        self.assertFalse(rows(p, "unclear"))
        self.assertFalse([z for z in rows(p, "valuation").values() if any(v for m, v in z["amounts"].items() if m >= "2026-01")])   # the credits: no change in value
        self.assertNotIn("Wohnen", rows(p, "expenses"))                                              # the rate: no expense, whatever its category
        owed = next(r for r in p["balance"]["rows"] if r["id"] == "darl")["amounts"]
        self.assertEqual((owed["2026-03"], owed["2026-04"]), (-89200.0, -88397.0))                   # over the month end: credited in April
        # the loan books its interest itself (and the credit is the whole rate): as before, by the transfer
        f = rows(build(base + [(3, "giro", date(2026, 2, 1), -1000.0, {"iban": "DE13"}), (4, "darl", date(2026, 2, 1), 1000.0, {"iban": "DE11"}),
                               (5, "darl", date(2026, 2, 1), -200.0, {"purpose": "Zinsen"})])["Privat"], "financing")
        self.assertEqual((nz(f["Darlehen Hausbau / Tilgung"]), nz(f["Darlehen Hausbau / Zinsen"])), ({"2026-02": -800.0}, {"2026-02": -200.0}))
        # which loan, and which credit (found by the independent review: every one of them went wrong at first). d(n): February n
        d = lambda n: date(2026, 2, n)
        rate, part = (3, "giro", d(1), -1000.0, {"iban": "DE13"}), (4, "darl", d(2), 800.0, {})
        for what, extra, want in (
                ("its text says a loan and names it", [(3, "giro", d(1), -1000.0, {"name": "Bausparkasse", "purpose": "Darlehensrate Hausbau 02/2026"}), part], (-800.0, -200.0)),
                ("... but you gave it a category", [(3, "giro", d(1), -1000.0, {"purpose": "Darlehensrate Hausbau", "cat": "Wohnen"}), part], None),
                ("... the name alone is no rate of a loan (the house's other costs, a tax in rates)",
                 [(5, "giro", d(1), -1000.0, {"purpose": "Leistung 4711"}), (3, "giro", d(3), -900.0, {"name": "Stadtkasse", "purpose": "Abgaben Hausbau 5 Rate 1"}), part], None),
                ("a loan's rate, but which of two loans?", [(3, "giro", d(1), -1000.0, {"name": "Bank", "purpose": "Annuität Darlehensvertrag"}), part], None),
                ("another payment names the loan less surely: the IBAN has the credit",
                 [(5, "giro", date(2026, 1, 30), -900.0, {"purpose": "Darlehen Hausbau Sonderzahlung"}), rate, part], (-800.0, -200.0)),
                ("two payments name it alike: neither", [(5, "giro", d(1), -900.0, {"purpose": "Darlehensrate Hausbau"}), (3, "giro", d(1), -1000.0, {"purpose": "Darlehensrate Hausbau"}), part], None),
                ("money in of the rate's amount is no rate come back (a standing order, a rent)",
                 [(5, "tg", d(1), -1000.0, {"iban": "DE11"}), (6, "giro", d(1), 1000.0, {"iban": "DE12"}), (7, "giro", d(3), 1000.0, {"purpose": "Miete Februar", "cat": "Miete"}), rate, part], (-800.0, -200.0)),
                ("an invoice of the credit's amount is not its counterpart", [rate, part, (5, "giro", d(3), -800.0, {"purpose": "Rechnung 17", "cat": "Wohnen"})], (-800.0, -200.0)),
                ("... a payment without a category could be", [rate, part, (5, "giro", d(3), -800.0, {"purpose": "Leistung 17"})], None),
                ("a rate made up for: two rates, two credits, in the order of their days",
                 [(5, "giro", date(2026, 1, 30), -1000.0, {"iban": "DE13"}), (6, "darl", date(2026, 1, 30), 797.0, {}), rate, part], (-800.0, -200.0)),
                ("two credits, one names the bank account", [rate, (5, "darl", d(1), 600.0, {"purpose": "Zuschuss"}), (4, "darl", d(2), 800.0, {"iban": "DE11"})], (-800.0, -200.0)),
                ("two credits, none says more", [rate, (5, "darl", d(1), 600.0, {}), part], None),
                ("the rate credited in two parts", [rate, (5, "darl", d(1), 600.0, {}), (4, "darl", d(2), 400.0, {})], None),
                ("an extra repayment beside the rate: each has its credit",
                 [(5, "giro", d(1), -20000.0, {"purpose": "Sondertilgung Darlehen Hausbau"}), (3, "giro", d(1), -1000.0, {"purpose": "Rate Darlehen Hausbau"}),
                  (4, "darl", d(1), 800.0, {}), (6, "darl", d(1), 20000.0, {})], (-800.0, -200.0)),
                ("a credit far below the payment is no part of it", [(3, "giro", d(1), -20000.0, {"purpose": "Sondertilgung Darlehen Hausbau"}), part], None),
                ("interest and repayment as two payments", [(3, "giro", d(1), -600.0, {"purpose": "Darlehenszinsen Hausbau", "cat": "Zinsen"}),
                                                             (5, "giro", d(1), -250.0, {"purpose": "Tilgung Darlehen Hausbau", "cat": "Tilgung"}), (4, "darl", d(1), 250.0, {})], None),
                ("the rate came back", [rate, part, (5, "giro", d(3), 1000.0, {"purpose": "Rücklastschrift"}), (6, "darl", d(3), -800.0, {"purpose": "Storno"})], None),
                ("a booking of Kontor's own", [rate, (4, "darl", d(2), 800.0, {"purpose": "Wertanpassung " + MARK + "wert-2026-02"})], None)):
            data = build(base + extra)
            self.assertAddsUp(data)
            f = rows(data["Privat"], "financing")
            got = tuple(f.get("Darlehen Hausbau / " + k, {"amounts": {}})["amounts"].get("2026-02") or None for k in ("Tilgung", "Zinsen"))
            if want:
                self.assertEqual(got, want, what)
            else:
                self.assertIsNone(got[1], what)
        # its number in the text
        with mock.patch.dict(ACCOUNTS, {"darl": ("Darlehen Hausbau", "Privat", "liabilities", "6001234567", "bank")}):
            data = build(base + [(3, "giro", d(1), -1000.0, {"name": "Bank", "purpose": "Vertrag 600 123 4567 Februar"}), part])
        self.assertAddsUp(data)
        f = rows(data["Privat"], "financing")
        self.assertEqual((nz(f["Darlehen Hausbau / Tilgung"]), nz(f["Darlehen Hausbau / Zinsen"])), ({"2026-02": -800.0}, {"2026-02": -200.0}))
        # a company with one loan: a word for a loan is enough -- and its partners' capital account is no loan
        gbr = [(1, "kk", date(2025, 12, 5), 50000.0, {"cat": "Miete"}), (2, "vd", date(2025, 12, 6), -30000.0, {})]
        data = build(gbr + [(3, "kk", d(1), -1000.0, {"name": "Bank", "purpose": "Annuität Darlehen"}), (4, "vd", d(2), 800.0, {}),
                            (5, "kk", d(10), -2000.0, {"purpose": "Entnahme Kapitalkonto"}), (6, "kap", d(10), 1500.0, {}), (7, "kap", d(10), 300.0, {})])
        self.assertAddsUp(data)
        f = rows(data["Muster GbR"], "financing")
        self.assertEqual((nz(f["Verkäuferdarlehen / Tilgung"]), nz(f["Verkäuferdarlehen / Zinsen"])), ({"2026-02": -800.0}, {"2026-02": -200.0}))
        self.assertFalse([k for k in f if k.startswith("Kapitalkonto / ")])
        # no split: a credit beside a booking of interest, a credit above the rate, one with a category of its own (somebody
        # else's money), a rate that says nothing of a loan, a credit too far away, a rate that names another account of yours
        for extra in ([(3, "giro", date(2026, 2, 1), -1000.0, {"iban": "DE13"}), (4, "darl", date(2026, 2, 2), 800.0, {}), (5, "darl", date(2026, 2, 3), -90.0, {"purpose": "Zinsen"})],
                      [(3, "giro", date(2026, 2, 1), -1000.0, {"iban": "DE13"}), (4, "darl", date(2026, 2, 2), 1500.0, {})],
                      [(3, "giro", date(2026, 2, 1), -1000.0, {"iban": "DE13"}), (4, "darl", date(2026, 2, 2), 800.0, {"cat": "Gehalt"})],
                      [(3, "giro", date(2026, 2, 1), -1000.0, {"name": "Bank"}), (4, "darl", date(2026, 2, 2), 800.0, {})],
                      [(3, "giro", date(2026, 2, 1), -1000.0, {"iban": "DE13"}), (4, "darl", date(2026, 2, 12), 800.0, {})],
                      [(3, "giro", date(2026, 2, 1), -1000.0, {"iban": "DE12", "purpose": "Tilgung Darlehen"}), (4, "darl", date(2026, 2, 2), 800.0, {})]):
            data = build(base + extra)
            self.assertAddsUp(data)
            f = rows(data["Privat"], "financing")
            self.assertFalse(nz(f.get("Darlehen Hausbau / Zinsen", {"amounts": {}})).get("2026-02", 0) == -200.0, extra)
            rest = sum(z["amounts"].get("2026-02", 0) for sec in ("unclear", "expenses") for z in rows(data["Privat"], sec).values())
            self.assertEqual(round(rest, 2), -1000.0, extra)                                         # the rate: where it stood

    def test_a_rate_in_a_category_below_another_you_count_as_repayment(self):
        """A rate whose category you count as repayment is split the same way whether the category has one level or lies below
        another (MoneyMoney's path "Haus\\Rate"; your choice for it or for the one above): the credit is the repayment, the rest
        the interest (the path was looked up as MoneyMoney writes it -- the rate stood whole under "Tilgung", the interest
        was missing and the credit a change in value)."""
        nz = lambda z: {m: v for m, v in z["amounts"].items() if v}
        for cat, key in (("Hausrate", "Hausrate"), ("Haus\\Rate", "Haus / Rate"), ("Haus\\Rate", "Haus")):
            data = build([(1, "giro", date(2026, 1, 5), 3000.0, {"cat": "Gehalt"}), (2, "darl", date(2026, 1, 6), -100000.0, {"purpose": "Auszahlung"}),
                          (3, "giro", date(2026, 1, 6), 100000.0, {"iban": "DE13"}),
                          (10, "giro", date(2026, 2, 1), -500.0, {"name": "Hausbank", "purpose": "Darlehen Hausbau Rate 02/2026", "cat": cat}),
                          (11, "darl", date(2026, 2, 2), 450.0, {"name": "Hausbank", "purpose": "Gutschrift"})], {"cashflow": {"positions": {key: "repayment"}}})
            self.assertAddsUp(data)
            f = rows(data["Privat"], "financing")
            self.assertEqual((nz(f["Darlehen Hausbau / Tilgung"]), nz(f["Darlehen Hausbau / Zinsen"])), ({"2026-02": -450.0}, {"2026-02": -50.0}), (cat, key))
            self.assertFalse([z["row"] for z in rows(data["Privat"], "valuation").values() if z["amounts"].get("2026-02")], (cat, key))

    def test_a_rent_deposit_is_owed_back(self):
        """The user, 2026-11-25: a deposit received from a tenant is a liability -- best an account of its own with the
        counter-booking; by a category it is debt taken up and paid back, never rent (it counted as the property's rent, in
        the cash flow, its target/actual and the tax overview). Paid as a tenant: money you get back, no housing cost."""
        for path, inc, firm, want in (("Vermietung / Parkweg / Kaution", True, False, "repayment"), ("Vermietung / Parkweg / Kaution", False, False, "repayment"),
                                      ("Mietkaution", False, False, "saving"), ("Mietkaution", True, False, "repayment"),
                                      ("Kautionsversicherung", False, False, "insurance"), ("Vermietung / Parkweg / Kautionszinsen", True, False, "capital_income")):
            self.assertEqual(report.propose_position(path, inc, firm), want, (path, inc, firm))
        nz = lambda z: {m: v for m, v in z["amounts"].items() if v}
        cfg = {"real_estate": [{"id": "i1", "name": "Parkweg", "area": "g-Muster GbR", "category": "Vermietung\\Parkweg"}]}
        txs = [(1, "kk", date(2025, 12, 3), 1500.0, {"cat": "Vermietung\\Parkweg\\Miete"}),
               (2, "kk", date(2026, 1, 3), 3000.0, {"cat": "Vermietung\\Parkweg\\Kaution"}), (3, "kk", date(2026, 2, 3), 1500.0, {"cat": "Vermietung\\Parkweg\\Miete"}),
               (4, "kk", date(2026, 4, 3), -3000.0, {"cat": "Vermietung\\Parkweg\\Kaution"})]
        data = build(txs, cfg)
        self.assertAddsUp(data)
        g = rows(data["Muster GbR"])
        self.assertEqual(nz(g["Parkweg · Miete"]), {"2025-12": 1500.0, "2026-02": 1500.0})
        self.assertEqual((nz(g["Darlehensaufnahme"]), nz(g["Tilgung"])), ({"2026-01": 3000.0}, {"2026-04": -3000.0}))
        led = make_ledger(txs)
        roles = {k: v[2] for k, v in ACCOUNTS.items()}
        im = dict(cfg["real_estate"][0], calcs=[{"id": "k", "active": True, "inputs": {"name": "Parkweg", "purchase_price": 100000, "transfer_date": "2025-12-01",
                                                                                         "rent": {"net_rent_month": 1500}}}])
        config = core.merged_config({"balance": {"roles": roles}, "real_estate": [im], "companies": [{"area": "Muster GbR"}]})
        years = {y["year"]: y for y in core.immo_soll_ist(led, config, im, core.immo_results(config, TODAY)["i1"], roles, TODAY)}
        self.assertEqual((years[2026]["rent_actual"], years[2026]["costs_actual"]), (1500.0, 0.0))
        import tax
        kinds = [dict(e["years"]["2026"]["properties_list"]["Parkweg"]["kinds"]) for e in tax.build_tax(led, config, TODAY)["entities"]
                 if "Parkweg" in e["years"].get("2026", {}).get("properties_list", {})]
        self.assertEqual(kinds, [{"Miete": 1500.0}])
        # the user's way: an account for the deposit (a liability), the counter-booking in it -- taken up and paid back by the account
        from unittest import mock
        with mock.patch.dict(ACCOUNTS, {"kaut": ("Kaution Mieter", "Muster GbR", "liabilities", None, "offline")}):
            data = build([(1, "kk", date(2025, 12, 3), 1500.0, {"cat": "Vermietung\\Parkweg\\Miete"}),
                          (2, "kk", date(2026, 1, 3), 3000.0, {}), (3, "kaut", date(2026, 1, 3), -3000.0, {}),
                          (4, "kk", date(2026, 4, 3), -3000.0, {}), (5, "kaut", date(2026, 4, 3), 3000.0, {})], cfg)
            self.assertAddsUp(data)
            f = rows(data["Muster GbR"], "financing")
            self.assertEqual((nz(f["Kaution Mieter / Aufnahme"]), nz(f["Kaution Mieter / Tilgung"])), ({"2026-01": 3000.0}, {"2026-04": -3000.0}))

    def test_a_propertys_plan_goes_on_from_its_accounts(self):
        """A property calculation knows its own course only. Where the loan account owes less (an extra repayment it does not
        hold) or the property's account shows another value, the plan goes on from the accounts with the calculation's terms
        -- the planned debt and value jumped to the calculation's in the first plan month."""
        fut = ["2026-07", "2026-08", "2026-09"]
        s = {"interest": {"2026-07": -500.0, "2026-08": -498.75}, "repayment": {"2026-07": -500.0, "2026-08": -501.25},
             "balance_amount": {"2026-06": -200000.0, "2026-07": -199500.0, "2026-08": -198998.75}}
        for same in (-200000.0, -200000.6, 0.0, 150.0):                # as calculated (to the euro); nothing owed; no debt
            self.assertIs(report._from_actual_debt(s, same, "2026-06", fut), s)
        self.assertIs(report._from_actual_debt(s, -180000.0, "2026-05", fut), s)          # a month the calculation does not know
        got = report._from_actual_debt(s, -170000.0, "2026-06", fut)
        self.assertEqual([(got[k]["2026-07"], got[k]["2026-08"]) for k in ("interest", "repayment", "balance_amount")],
                         [(-425.0, -423.56), (-575.0, -576.44), (-169425.0, -168848.56)])          # the same 1,000 a month, less of it interest
        self.assertNotIn("2026-09", got["balance_amount"])                                         # beyond the calculation: nothing
        # settled once a year (interest on the balance of 1 January): the extra repayment of March lowers the interest from
        # next January on -- this year's stays the calculation's (the account owed as much as calculated at the year's end)
        y = {"yearly": True, "interest": {"2026-12": -500.0, "2027-01": -480.0}, "repayment": {"2026-12": -500.0, "2027-01": -520.0},
             "balance_amount": {"2025-12": -200000.0, "2026-11": -194500.0, "2026-12": -194000.0, "2027-01": -193480.0}}
        got = report._from_actual_debt(y, -174500.0, "2026-11", ["2026-12", "2027-01"], {"2025-12": -200000.0, "2026-11": -174500.0})
        self.assertEqual((got["interest"]["2026-12"], got["repayment"]["2026-12"], got["balance_amount"]["2026-12"]), (-500.0, -500.0, -174000.0))
        self.assertEqual((got["interest"]["2027-01"], got["repayment"]["2027-01"]), (round(-480.0 * 174000 / 194000, 2), round(-1000.0 + 480.0 * 174000 / 194000, 2)))
        more = report._from_actual_debt(s, -230000.0, "2026-06", fut)                             # owing more than calculated: more interest, less repaid
        self.assertEqual((more["interest"]["2026-07"], more["repayment"]["2026-07"], more["balance_amount"]["2026-07"]), (-575.0, -425.0, -229575.0))
        last = report._from_actual_debt(s, -300.0, "2026-06", fut)                                # nearly paid off: no more than is owed, then nothing
        self.assertEqual([(last[k]["2026-07"], last[k]["2026-08"]) for k in ("interest", "repayment", "balance_amount")], [(-0.75, 0.0), (-300.0, 0.0), (0.0, 0.0)])
        v = {"2026-06": 300000.0, "2026-07": 300250.0}
        self.assertEqual(report._from_actual_value(v, 330000.0, "2026-06", fut), {"2026-06": 300000.0, "2026-07": 330275.0})
        for same in (300000.0, 300000.5, 0.0):
            self.assertIs(report._from_actual_value(v, same, "2026-06", fut), v)
        self.assertIs(report._from_actual_value(v, 330000.0, "2026-05", fut), v)
        # ... through the whole plan: bought 2025 with a seller's loan of 200,000 at 3 %, 20,000 repaid on top in March, the
        # value raised by hand -- the plan's first month goes on from 171,160 owed and 330,000
        from unittest import mock
        with mock.patch.dict(ACCOUNTS, {"haus": ("Haus Parkweg", "Muster GbR", "real_estate", None, "offline")}):
            txs = [(1, "kk", date(2024, 12, 2), 120000.0, {"cat": "Mieteinnahmen"}),
                   (2, "kk", date(2025, 1, 3), -100000.0, {}), (3, "haus", date(2025, 1, 3), 100000.0, {}),
                   (4, "vd", date(2025, 1, 3), -200000.0, {"cat": "Umbuchung"}), (5, "haus", date(2025, 1, 3), 200000.0, {"cat": "Umbuchung"}),
                   (7, "kk", date(2026, 3, 1), -20000.0, {"purpose": "Sondertilgung"}), (8, "vd", date(2026, 3, 1), 20000.0, {"purpose": "Sondertilgung"}),
                   (9, "haus", date(2026, 1, 1), 30000.0, {"purpose": "Wertanpassung"})]
            n, d = 100, date(2025, 2, 1)
            while d <= date(2026, 6, 1):
                txs += [(n, "kk", d, -1000.0, {"purpose": "Rate"}), (n + 1, "vd", d, 1000.0, {"purpose": "Rate"}), (n + 2, "vd", d, -480.0, {"purpose": "Zinsen"})]
                n, d = n + 10, date(d.year + d.month // 12, d.month % 12 + 1, 1)
            im = {"id": "im1", "name": "Parkweg", "area": "g-Muster GbR", "property_account": "Haus Parkweg", "loan_accounts": {"Kaufpreisdarlehen": "Verkäuferdarlehen"},
                  "in_planning": True, "calcs": [{"id": "k1", "name": "Basis", "active": True, "inputs": {
                      "name": "Parkweg", "purchase_price": 300000, "transfer_date": "2025-01-01", "horizon_years": 20, "building_share_percent": 70,
                      "depreciation_percent": 2, "value_growth_percent": 1.0, "rent": {"net_rent_month": 1400}, "costs": {"non_recoverable_pa": 1200},
                      "loans": [{"name": "Kaufpreisdarlehen", "amount": 200000, "interest_percent": 3.0, "kind": "annuity", "annuity_month": 1000, "settlement": "monthly"}],
                      "partners": [{"name": "A", "share_percent": 100, "tax_rate_percent": 42}], "distribution_percent": 0}}]}
            led = make_ledger(txs)
            roles = {k: v[2] for k, v in ACCOUNTS.items()}
            config = core.merged_config({"balance": {"roles": roles}, "real_estate": [im]})
            b = next(x for x in core.bereiche_for(led, config) if x["name"] == "Muster GbR")
            ds = report.build_dataset(led, config, {}, TODAY, b, roles)
            res = core.immo_results(config, TODAY)
            self.assertLess(res["im1"]["series_data"]["loans"]["Kaufpreisdarlehen"]["balance_amount"]["2026-06"], -190000.0)          # the calculation: without the 20,000
            report.apply_plan(ds, {"horizon_months": 6}, config, immo=core.immo_for_plan(config, b["id"], res), ledger_resolve=lambda r: led.resolve(r).uuid)
            first = ds["plan_months"][0]
            f = rows(ds, "financing")
            owed = -ds["balance"]["rows"][[r["id"] for r in ds["balance"]["rows"]].index("vd")]["amounts"]["2026-06"]
            self.assertEqual(owed, 171160.0)
            zins, tilg = f["Verkäuferdarlehen / Zinsen"]["plan"]["amounts"][first], f["Verkäuferdarlehen / Tilgung"]["plan"]["amounts"][first]
            self.assertEqual((zins, round(zins + tilg, 2)), (-427.9, -1000.0))                     # 3 % of 171,160 a month; the same rate
            proj = {r["id"]: r["amounts"][first] for r in ds["balance"]["projection"]["rows"]}
            self.assertEqual(proj["vd"], round(-owed - tilg, 2))
            self.assertTrue(330000.0 < proj["haus"] < 330000.0 * 1.002, proj["haus"])              # from 330,000 on, a month of 1 % a year
            self.assertAlmostEqual(ds["balance"]["projection"]["net_worth"][first] - ds["balance"]["net_worth"]["2026-06"],
                                   zins + (proj["haus"] - 330000.0), 1)          # no jump: the interest and the value's month (no rent category here)

    def test_property_rows_by_sign_and_the_most_specific_property(self):
        cfg = {"real_estate": [{"id": "i1", "name": "Altbau", "area": "g-Muster GbR", "category": "Vermietung"},
                              {"id": "i2", "name": "Neubau", "area": "g-Muster GbR", "category": "Vermietung\\Neubau"}]}
        data = build([(1, "kk", date(2026, 1, 3), 1500.0, {"cat": "Vermietung"}), (2, "kk", date(2026, 2, 3), 1500.0, {"cat": "Vermietung"}),
                      (3, "kk", date(2026, 2, 4), -4000.0, {"cat": "Vermietung"}), (4, "kk", date(2026, 2, 5), 900.0, {"cat": "Vermietung\\Neubau"}),
                      (5, "kk", date(2026, 2, 6), -300.0, {"cat": "Vermietung\\Neubau\\Zinsen"})], cfg)
        self.assertAddsUp(data)
        g = rows(data["Muster GbR"])
        self.assertEqual((g["Altbau · Miete"]["amounts"]["2026-02"], g["Altbau · Kosten"]["amounts"]["2026-02"]), (1500.0, -4000.0))
        self.assertEqual(g["Neubau · Miete"]["amounts"]["2026-02"], 900.0)
        self.assertEqual(g["Zinsen"]["amounts"]["2026-02"], -300.0)                                      # financing stays financing

    def test_a_property_without_its_category_is_linked_by_its_name(self):
        """A property set up in Kontor without a category: the one MoneyMoney category named by a word of its name is proposed --
        shown to take over, never counted until you do (a name says too little); two that both fit, or none: no proposal."""
        txs = [(1, "kk", date(2026, 1, 3), 9500.0, {"cat": "Vermietung\\Parkweg\\Mieteinnahmen"}),
               (2, "kk", date(2026, 2, 3), 9500.0, {"cat": "Vermietung\\Parkweg\\Mieteinnahmen"}),
               (3, "kk", date(2026, 2, 4), -800.0, {"cat": "Vermietung\\Parkweg\\Hausgeld"}),
               (4, "giro", date(2026, 2, 5), -40.0, {"cat": "Wohnen\\Wohnung"})]
        led = make_ledger(txs)
        cfg = {"real_estate": [{"id": "i1", "name": "Wohnung Parkweg 12", "area": "g-Muster GbR"}]}
        self.assertEqual(core.auto_property_categories(cfg, led), {"i1": "Vermietung / Parkweg"})
        proposed = core.with_property_categories(cfg, led)
        self.assertEqual(proposed["real_estate"][0]["category_suggested"], "Vermietung\\Parkweg")
        self.assertNotIn("category", proposed["real_estate"][0])                           # a proposal, not your choice
        g = rows(datasets(led, proposed)["Muster GbR"])
        self.assertFalse([r for r in g if r.startswith("Wohnung Parkweg 12")])               # ... so not counted as the property's
        self.assertEqual(round(sum(g[r]["amounts"].get("2026-02", 0.0) for r in g), 2), 9500.0 - 800.0)   # everything still counts once
        taken = {"real_estate": [dict(cfg["real_estate"][0], category=proposed["real_estate"][0]["category_suggested"])]}
        g = rows(datasets(led, taken)["Muster GbR"])                                        # taken over: its rows
        self.assertEqual((g["Wohnung Parkweg 12 · Miete"]["amounts"]["2026-02"], g["Wohnung Parkweg 12 · Kosten"]["amounts"]["2026-02"]), (9500.0, -800.0))
        own = {"real_estate": [dict(cfg["real_estate"][0], category="Vermietung")]}
        self.assertEqual(core.auto_property_categories(own, led), {})                         # yours counts
        two = make_ledger(txs + [(5, "kk", date(2026, 2, 6), 100.0, {"cat": "Parkweg Garage"})])
        self.assertEqual(core.auto_property_categories(cfg, two), {"i1": "Vermietung / Parkweg"})   # under a rental context first
        two = make_ledger([(1, "kk", date(2026, 2, 3), 1.0, {"cat": "Parkweg"}), (2, "kk", date(2026, 2, 3), 1.0, {"cat": "Garten\\Parkweg"})])
        self.assertEqual(core.auto_property_categories(cfg, two), {})                                   # two apart: nothing guessed
        self.assertEqual(core.auto_property_categories({"real_estate": [{"id": "i1", "name": "Wohnung"}]}, led), {})   # no word of its own
        # only under a rental context (not your own home, car or holidays); house numbers must agree; one category, two properties: none
        home = make_ledger([(1, "giro", date(2026, 2, 3), -900.0, {"cat": "Wohnen\\Lindenweg"}), (2, "giro", date(2026, 2, 4), -50.0, {"cat": "Auto\\Garage Feldstraße"})])
        self.assertEqual(core.auto_property_categories({"real_estate": [{"id": "i1", "name": "Wohnung Lindenweg 3"}, {"id": "i2", "name": "Garage Feldstraße"}]}, home), {})
        nr = make_ledger([(1, "kk", date(2026, 2, 3), 900.0, {"cat": "Vermietung\\Parkweg 12\\Miete"})])
        both = {"real_estate": [{"id": "i1", "name": "Parkweg 14"}, {"id": "i2", "name": "Parkweg 12"}]}
        self.assertEqual(core.auto_property_categories(both, nr), {"i2": "Vermietung / Parkweg 12"})
        self.assertEqual(core.auto_property_categories(both, make_ledger([(1, "kk", date(2026, 2, 3), 900.0, {"cat": "Vermietung\\Parkweg"})])), {})

    def test_the_positions_page_names_the_investment_of_a_branch(self):
        """Konten & Regeln → Cashflow-Positionen (and the card of recommended categories): a category is the branch of an
        investment only if you linked it -- a property's category and its further ones, an investment's own categories, a category
        whose target account is a stake --, each named by the investment that counts it (the first that names it: properties
        before yours); below a branch every row names it, its side by its bookings, a purchase by its name. A name alone links
        nothing. All names and amounts made up."""
        txs = [(1, "kk", date(2026, 1, 3), 900.0, {"cat": "Vermietung\\Parkweg\\Miete"}),
               (2, "kk", date(2026, 1, 4), -120.0, {"cat": "Vermietung\\Parkweg\\Hausgeld"}),
               (3, "giro", date(2026, 1, 5), -5000.0, {"cat": "Beteiligungen\\Solarpark\\Kaufpreis"}),
               (4, "giro", date(2026, 1, 6), -250.0, {"cat": "Beteiligungen\\Solarpark\\Kaufnebenkosten"}),
               (5, "giro", date(2026, 1, 7), 80.0, {"cat": "Beteiligungen\\Solarpark\\Ausschüttung"}),
               (6, "giro", date(2026, 1, 8), -60.0, {"cat": "Garage Parkweg"}),
               (7, "giro", date(2026, 1, 9), -40.0, {"cat": "Wohnen"})]
        led = make_ledger(txs)
        pos = lambda cfg: {r["path"]: r for r in core.positions_overview(led, core.merged_config(cfg), [], TODAY)["categories"]}
        r = pos({"real_estate": [{"id": "i1", "name": "Parkweg", "area": "g-Muster GbR"}]})
        self.assertFalse([p for p, x in r.items() if x["investment"] or x["investment_root"]])        # nothing linked: no branch
        cfg = {"real_estate": [{"id": "i1", "name": "Parkweg", "area": "g-Muster GbR", "category": "Vermietung\\Parkweg",
                                "categories": ["Garage Parkweg"]}],
               "investments": [{"id": "iv1", "name": "Solarpark", "kind": "energy", "categories": ["Beteiligungen\\Solarpark", "Garage Parkweg"]}]}
        r = pos(cfg)
        self.assertEqual({p: (x["investment"], x["investment_root"]) for p, x in r.items() if x["investment"]},
                         {"Vermietung / Parkweg": ("Parkweg", True), "Vermietung / Parkweg / Miete": ("Parkweg", False),
                          "Vermietung / Parkweg / Hausgeld": ("Parkweg", False), "Garage Parkweg": ("Parkweg", True),
                          "Beteiligungen / Solarpark": ("Solarpark", True), "Beteiligungen / Solarpark / Kaufpreis": ("Solarpark", False),
                          "Beteiligungen / Solarpark / Kaufnebenkosten": ("Solarpark", False), "Beteiligungen / Solarpark / Ausschüttung": ("Solarpark", False)})
        self.assertEqual({p: (r[p]["side"], r[p]["buy"]) for p in r if p.startswith("Beteiligungen / Solarpark /")},
                         {"Beteiligungen / Solarpark / Kaufpreis": ("out", "price"), "Beteiligungen / Solarpark / Kaufnebenkosten": ("out", "costs"),
                          "Beteiligungen / Solarpark / Ausschüttung": ("in", "")})
        self.assertEqual((r["Vermietung / Parkweg"]["side"], r["Wohnen"]["investment"]), ("in", None))   # a folder: by what is below it

    def test_rent_without_a_category_counts_for_the_only_property(self):
        cfg = {"real_estate": [{"id": "i1", "name": "Altbau", "area": "g-Muster GbR"}]}
        data = build([(1, "kk", date(2026, 1, 3), 1200.0, {"name": "Mieter Meier", "purpose": "Miete Januar"}),
                      (2, "kk", date(2026, 2, 3), 1200.0, {"name": "Mieter Meier", "purpose": "Miete Februar"}),
                      (3, "kk", date(2026, 2, 9), -300.0, {"name": "Hausverwaltung Nord", "purpose": "Hausgeld Februar"})], cfg)
        self.assertAddsUp(data)
        g = rows(data["Muster GbR"])
        self.assertEqual((g["Altbau · Miete"]["amounts"]["2026-02"], g["Altbau · Miete"]["details"][0]["category"]), (1200.0, ""))   # estimated
        self.assertEqual(g["Altbau · Kosten"]["amounts"]["2026-02"], -300.0)
        two = {"real_estate": cfg["real_estate"] + [{"id": "i2", "name": "Neubau", "area": "g-Muster GbR"}]}
        g = rows(build([(1, "kk", date(2026, 2, 3), 1200.0, {"name": "Mieter Meier", "purpose": "Miete Februar"})], two)["Muster GbR"])
        self.assertEqual(g["Vermietung"]["amounts"]["2026-02"], 1200.0)                        # two properties: which one is unknown
        g = rows(build([(1, "kk", date(2026, 2, 3), 1200.0, {"name": "Mieter Meier", "purpose": "Miete Neubau Whg 3"})], two)["Muster GbR"])
        self.assertEqual(g["Neubau · Miete"]["amounts"]["2026-02"], 1200.0)                    # the one its purpose names
        # rent booked under a category of its own beside it: estimates stay beside it (the calculation would plan them twice)
        g = rows(build([(1, "kk", date(2026, 1, 3), 1200.0, {"cat": "Mieteinnahmen"}), (2, "kk", date(2026, 2, 3), 1200.0, {"name": "Mieter Meier", "purpose": "Miete Februar"})], cfg)["Muster GbR"])
        self.assertEqual(g["Vermietung"]["amounts"]["2026-02"], 1200.0)
        self.assertNotIn("Altbau · Miete", g)

    def test_budget_per_position(self):
        led = make_ledger([(1, "giro", date(2026, 1, 3), -100.0, {"cat": "Wohnen\\Strom/Gas"}), (2, "giro", date(2026, 1, 4), -900.0, {"cat": "Wohnen\\Miete"}),
                           (3, "giro", date(2026, 1, 5), -50.0, {"cat": "Lebensmittel\\Supermarkt"})])
        config = core.merged_config({"balance": {"roles": {k: v[2] for k, v in ACCOUNTS.items()}}})
        roles = {k: v[2] for k, v in ACCOUNTS.items()}
        b = next(x for x in core.bereiche_for(led, config) if x["name"] == "Privat")
        ds = report.build_dataset(led, config, {}, TODAY, b, roles)
        ds["budgets"] = core.budgets_from_categories([{"path": "Wohnen\\Strom/Gas", "budget": {"amount": 100, "period": "monthly"}},
                                                      {"path": "Wohnen\\Miete", "budget": {"amount": 900, "period": "monthly"}},
                                                      {"path": "Lebensmittel", "budget": {"amount": 400, "period": "monthly"}}])
        report.apply_plan(ds, {}, config)
        r = rows(ds)
        self.assertEqual((r["Wohnen"]["plan"]["budget"], r["Lebenshaltung"]["plan"]["budget"]), (-1000.0, -400.0))


def plan_txs():
    """18 months of a household (made up): salary, groceries at two shops, rent and power -- some of them changing month by month."""
    out, n = [], 0
    for k in range(18):
        y, m = 2025 + (k // 12), 1 + k % 12
        for key, day, amount, cat in (("giro", 1, 3000.0 + 10 * k, "Gehalt"), ("giro", 5, -300.0 - 5 * k, "Lebensmittel\\Supermarkt"),
                                      ("giro", 6, -100.0, "Lebensmittel\\Markt"), ("giro", 3, -900.0, "Wohnen\\Miete"), ("giro", 8, -60.0 - k, "Wohnen\\Strom")):
            n += 1
            out.append((n, key, date(y, m, day), amount, {"cat": cat}))
    return out


def plan_ds(plan=None, budgets=None, txs=None, cfg=None, today=TODAY, immo=None):
    led = make_ledger(txs or plan_txs())
    config = core.merged_config(dict({"balance": {"roles": {k: v[2] for k, v in ACCOUNTS.items()}}}, **(cfg or {})))
    ds = report.build_dataset(led, config, {}, today, next(x for x in core.bereiche_for(led, config) if x["name"] == "Privat"), {k: v[2] for k, v in ACCOUNTS.items()})
    if budgets:
        ds["budgets"] = core.budgets_from_categories(budgets)
    report.apply_plan(ds, plan or {}, config, immo=immo)
    return ds


def cats_of(z):
    return {d["category"]: d for d in z.get("details") or []}


class PlanAddsUp(unittest.TestCase):
    def assertPlanAddsUp(self, ds):
        """Every plan month, the running one before them (its key: plan_running): a position is the sum of its categories
        (suggestion and value, to the cent), each section the sum of its rows, the bank balance the month before plus the change,
        the net worth the month before plus its change -- in the running month: today's plus what is still to come of it."""
        sums, run, cur = ds["cashflow"]["sums"], ds["plan_running"], ds["actual_until"]
        self.assertEqual(run, cur + ".")
        pm, named = [run] + ds["plan_months"], lambda mk: mk[:7]
        self.assertNotIn(cur, ds["plan_months"])
        # what the overview points out: the first of the running and the next 12 months whose bank balance is below zero, unless it is so already
        cash, now = ds["balance"]["projection"]["cash"], sums[cur]["bank"]
        self.assertEqual((ds["plan_figures"]["cash"], ds["plan_figures"]["cash_month"]), (cash[run], cur))
        low = [mk for mk in pm[:13] if cash[mk] < 0] if now > 0 else []
        self.assertEqual(ds["plan_figures"]["below_zero"], {"month": named(low[0]), "amount": cash[low[0]]} if low else None)
        # what the outlook marks: the lowest planned bank balance of the whole plan (the first month of several alike), and the
        # events that count, each in plan months only
        least = min(cash[mk] for mk in pm)
        self.assertEqual(ds["plan_figures"]["lowest_cash"], {"month": named(next(mk for mk in pm if cash[mk] == least)), "amount": least})
        for ev in ds["plan_events"]:
            self.assertTrue(ev["months"] and set(ev["months"]) <= set(pm) and ev["months"] == sorted(set(ev["months"])), ev)
            self.assertTrue(abs(ev["amount"]) > 0 and ev["kind"] in ("reallocation", "income", "expense"), ev)
        for sek in ds["cashflow"]["sections"]:
            for z in sek["rows"]:
                ds_ = [d for d in z.get("details") or [] if d.get("plan")]
                for mk in pm:
                    if ds_:
                        for f in ("amounts", "proposal"):
                            self.assertAlmostEqual(z["plan"][f][mk], round(sum(d["plan"][f][mk] for d in ds_), 2), 2, (z["row"], f, mk))
                self.assertRunning(z, run, cur)
                for d in ds_:
                    self.assertRunning(d, run, cur)
            for mk in pm if sek["name"] != "valuation" else ():      # (changes in value: with the rest the projection finds, by design)
                self.assertAlmostEqual(sums[mk][sek["name"]], round(sum(z["plan"]["amounts"].get(mk, 0.0) for z in sek["rows"]), 2), 2, (sek["name"], mk))
        fin = [z for sek in ds["cashflow"]["sections"] if sek["name"] == "financing" for z in sek["rows"] if (z.get("lbl") or [""])[0] != "cf_einlage_auf"]
        owes = {r["id"]: r["amounts"].get(cur) or 0.0 for r in ds["balance"]["rows"] if not r.get("group")}
        for u in {z["account"] for z in fin if z.get("account")}:
            of = {z["kind"]: z for z in fin if z.get("account") == u}
            if of.get("repayment") or of.get("interest"):
                self.assertRate(of.get("interest"), of.get("repayment"), run, cur, owes.get(u, 0.0))
        nw = lambda mk: ds["balance"]["net_worth"].get(mk, ds["balance"]["projection"]["net_worth"].get(mk))
        prev = cur
        for mk in pm:
            before = sums[cur] if mk == run else {"cash_change": 0.0, "net_worth_delta": 0.0}          # (booked: in today's figures already)
            self.assertAlmostEqual(sums[mk]["bank"] - sums[prev]["bank"], sums[mk]["cash_change"] - before["cash_change"], 2, mk)
            self.assertAlmostEqual(nw(mk) - nw(prev), sums[mk]["net_worth_delta"] - before["net_worth_delta"], 2, mk)
            prev = mk

    def assertRate(self, zins, tilg, run, cur, owes):
        """The running month of a loan's rows: together no more leaves the bank than the planned rate or what is paid; the
        interest is the planned one or what is charged, the rest of the rate the repayment -- never more than is owed (owes: its
        balance today): where the rate would repay more, exactly that much is still to come, and the loan is paid off."""
        got = lambda z, k: z["plan"]["running"][k] if z else 0.0
        plan, paid = got(zins, "plan") + got(tilg, "plan"), got(zins, "booked") + got(tilg, "booked")
        ends = sum(z["plan"]["amounts"][run] for z in (zins, tilg) if z)
        if not tilg:
            self.assertIn(round(ends, 2), (round(plan, 2), round(paid, 2)))
        else:
            left = tilg["plan"]["amounts"][run] - got(tilg, "booked")
            self.assertGreaterEqual(owes * (owes - left), -0.005 * abs(owes) - 1e-6, (tilg["row"], "repaid beyond what is owed", owes, left))
            to_come = plan - paid if (plan - paid) * plan > 0 else 0.0          # (of the whole rate)
            would = to_come - (zins["plan"]["amounts"][run] - got(zins, "booked") if zins else 0.0)
            if owes * (owes - would) < -0.005 * abs(owes):          # (a repayment the other way round than its interest: what is owed ends it, not the rate)
                self.assertAlmostEqual(left, owes, 2, (tilg["row"], plan, paid, ends))
            else:
                self.assertAlmostEqual(left, would, delta=0.011, msg=(tilg["row"], plan, paid, ends))
                self.assertTrue(min(plan, paid, 0.0) - 0.011 <= ends <= max(plan, paid, 0.0) + 0.011, (tilg["row"], plan, paid, ends))
            if zins and zins["plan"]["amounts"][run] == got(zins, "booked") and abs(paid) >= abs(plan) and plan * paid > 0:
                self.assertAlmostEqual(left, 0.0, 2, tilg["row"])          # (the rate is paid, its interest charged: nothing to come)

    def assertRunning(self, z, run, cur):
        """The running month of a row or a category: what is booked as in the actual figures; what is still to come goes the
        plan's way, is never more than the plan and what went against it, and nothing where nothing is planned."""
        p, r = z["plan"], z["plan"]["running"]
        name = z.get("row") or z.get("category")
        if z.get("kind") != "event":          # (an event is booked under a category, "as": its own row holds nothing)
            self.assertEqual(r["booked"], round(z["amounts"].get(cur, 0.0), 2), name)
            left = round(p["amounts"][run] - r["booked"], 2)
        else:
            left = p["amounts"][run]
            self.assertAlmostEqual(left, r["plan"] - r["booked"], 2, name)
        if z.get("account") and z.get("kind") in ("interest", "repayment"):          # (a loan's rate is one payment: assertRate)
            return
        self.assertGreaterEqual(left * r["plan"], 0.0, (name, r))
        against = abs(r["booked"]) if r["booked"] * r["plan"] < 0 else 0.0
        self.assertLessEqual(abs(left), abs(r["plan"]) + against + 0.005, (name, r))
        if not r["plan"]:
            self.assertEqual(left, 0.0, (name, r))


class PlanRules(PlanAddsUp):
    """Planning rules on three levels -- the area's default, a position, a category: the deepest level that sets a field counts,
    each field on its own; a position is the sum of its categories; each plan figure keeps what it rests on (for its tooltip)."""

    def test_position_is_the_sum_of_its_categories(self):
        ds = plan_ds()
        self.assertPlanAddsUp(ds)
        pm = ds["plan_months"]
        self.assertEqual((pm[0], pm[-1]), ("2026-07", "2028-12"))
        z = rows(ds)["Lebenshaltung"]
        self.assertEqual((z["plan"]["cats"], z["plan"]["own_cats"]), (2, 0))
        self.assertEqual(z["plan"]["rule"], {"method": "rolling12", "from": "area", "increase": 2.0, "inc_from": "standard"})
        sm = cats_of(z)["Lebensmittel / Supermarkt"]["plan"]
        avg = round(sum(-300.0 - 5 * k for k in range(5, 17)) / 12, 2)            # June 2025 .. May 2026: the last 12 closed months
        self.assertEqual(sm["base"], {"n": 12, "months": ["2025-06", "2026-05"], "value": avg})
        self.assertEqual(sm["proposal"]["2026-07"], round(avg * 1.02 ** (1 / 12), 2))
        self.assertEqual(sm["rule"], {"method": "rolling12", "from": "area", "increase": 2.0, "inc_from": "standard"})
        inc = rows(ds)["Arbeitseinkommen"]["plan"]
        self.assertEqual((inc["rule"]["increase"], inc["rule"]["inc_from"]), (0.0, "standard"))
        self.assertEqual(ds["plan"]["model"], "even")

    def test_the_deepest_rule_counts_field_by_field(self):
        plan = {"defaults": {"expenses": {"method": "rolling6"}},
                "rows": {"expenses/Lebenshaltung": {"increase_percent_pa": 5, "categories": {"Lebensmittel / Markt": {"method": "fix", "amount": -120},
                                                                                              "Lebensmittel / Supermarkt": {"increase_percent_pa": 0}}}}}
        ds = plan_ds(plan)
        self.assertPlanAddsUp(ds)
        z = rows(ds)["Lebenshaltung"]
        c = {k: d["plan"] for k, d in cats_of(z).items()}
        self.assertEqual(z["plan"]["rule"], {"method": "rolling6", "from": "area", "increase": 5.0, "inc_from": "position"})
        self.assertEqual(c["Lebensmittel / Supermarkt"]["rule"], {"method": "rolling6", "from": "area", "increase": 0.0, "inc_from": "category"})
        self.assertEqual(c["Lebensmittel / Markt"]["rule"], {"method": "fix", "from": "category", "amount": -120.0, "increase": 5.0, "inc_from": "position"})
        self.assertEqual(c["Lebensmittel / Markt"]["proposal"]["2026-08"], round(-120 * 1.05 ** (2 / 12), 2))
        avg6 = round(sum(-300.0 - 5 * k for k in range(11, 17)) / 6, 2)
        self.assertEqual([c["Lebensmittel / Supermarkt"]["proposal"][m] for m in ("2026-07", "2027-07")], [avg6, avg6])        # no increase
        self.assertEqual(z["plan"]["own_cats"], 2)
        w = rows(ds)["Wohnen"]["plan"]["rule"]                                  # nothing of its own: the area's
        self.assertEqual(w, {"method": "rolling6", "from": "area", "increase": 2.0, "inc_from": "standard"})

    def test_increase_standard_none_and_own(self):
        ds = plan_ds({"income_increase_percent_pa": 3, "expense_increase_percent_pa": 1.5, "inflation_percent_pa": 4,
                      "rows": {"expenses/Wohnen": {"increase_percent_pa": 0}, "income/Arbeitseinkommen": {"increase_percent_pa": 6}}})
        r = rows(ds)
        self.assertEqual((r["Arbeitseinkommen"]["plan"]["rule"]["increase"], r["Wohnen"]["plan"]["rule"]["increase"]), (6.0, 0.0))
        self.assertEqual((r["Lebenshaltung"]["plan"]["rule"]["increase"], r["Lebenshaltung"]["plan"]["rule"]["inc_from"]), (1.5, "standard"))   # the expense rate, not the inflation
        self.assertEqual(ds["plan"]["expense_rate_own"], True)
        miete = cats_of(r["Wohnen"])["Wohnen / Miete"]["plan"]["proposal"]
        self.assertEqual((miete["2026-07"], miete["2028-12"]), (-900.0, -900.0))
        # the careful model: income as last year, without increase -- whatever the income rate
        ds = plan_ds({"income_increase_percent_pa": 3, "defaults": report.PLAN_MODELS["careful"]})
        a = rows(ds)["Arbeitseinkommen"]
        self.assertEqual(a["plan"]["rule"], {"method": "prev_year", "from": "area", "increase": 0.0, "inc_from": "area"})
        g = cats_of(a)["Gehalt"]["plan"]["proposal"]
        self.assertEqual((g["2026-07"], g["2027-02"]), (3060.0, 3130.0))       # July 2025 (k=6); February 2026 (k=13)
        self.assertEqual(g["2027-07"], g["2026-07"])                            # a year on: the plan of the year before
        self.assertEqual(ds["plan"]["model"], "careful")

    def test_an_amount_of_the_position_is_shared_by_its_categories(self):
        ds = plan_ds({"rows": {"expenses/Lebenshaltung": {"method": "fix", "amount": -500}}})
        self.assertPlanAddsUp(ds)
        z = rows(ds)["Lebenshaltung"]
        for i, mk in enumerate(ds["plan_months"]):
            self.assertEqual(z["plan"]["proposal"][mk], round(-500 * 1.02 ** ((i + 1) / 12), 2), mk)       # the amount, to the cent
        c = cats_of(z)
        w_sm, w_mk = abs(sum(-300.0 - 5 * k for k in range(5, 17))), 1200.0
        self.assertAlmostEqual(c["Lebensmittel / Supermarkt"]["plan"]["base"]["share"], round(w_sm / (w_sm + w_mk), 4), 4)
        self.assertEqual(c["Lebensmittel / Markt"]["plan"]["base"]["of"], -500.0)
        # an annual amount: a twelfth a month; a category with its own amount takes its part out
        ds = plan_ds({"rows": {"expenses/Lebenshaltung": {"method": "yearly_amount", "amount": -6000, "increase_percent_pa": 0,
                                                            "categories": {"Lebensmittel / Markt": {"method": "fix", "amount": -50}}}}})
        z = rows(ds)["Lebenshaltung"]; c = cats_of(z)
        self.assertEqual((z["plan"]["proposal"]["2026-07"], c["Lebensmittel / Supermarkt"]["plan"]["proposal"]["2026-07"]), (-550.0, -500.0))
        self.assertEqual(c["Lebensmittel / Supermarkt"]["plan"]["base"]["share"], 1.0)

    def test_budgets_per_category(self):
        budgets = [{"path": "Wohnen\\Miete", "budget": {"amount": 950, "period": "monthly"}}, {"path": "Lebensmittel", "budget": {"amount": 5400, "period": "yearly"}}]
        ds = plan_ds({"defaults": report.PLAN_MODELS["budget"], "expense_increase_percent_pa": 0}, budgets)
        self.assertPlanAddsUp(ds)
        r = rows(ds)
        w = cats_of(r["Wohnen"])
        self.assertEqual(w["Wohnen / Miete"]["plan"]["base"]["budget"], -950.0)
        self.assertTrue(w["Wohnen / Strom"]["plan"]["base"]["fallback"])          # no budget: the average of 12 months
        self.assertEqual(w["Wohnen / Strom"]["plan"]["proposal"]["2026-07"], round(sum(-60.0 - k for k in range(5, 17)) / 12, 2))
        self.assertEqual(r["Lebenshaltung"]["plan"]["proposal"]["2026-07"], -450.0)          # a budget above both categories: shared by them
        self.assertEqual({d["plan"]["base"]["budget_of"] for d in cats_of(r["Lebenshaltung"]).values()}, {"Lebensmittel"})
        self.assertEqual((r["Wohnen"]["plan"]["budget"], r["Lebenshaltung"]["plan"]["budget"]), (-950.0, -450.0))
        # one of them by another method: the budget above them no longer counts (it covers both) -- the other: Ø 12
        ds = plan_ds({"defaults": report.PLAN_MODELS["budget"], "rows": {"expenses/Lebenshaltung": {"categories": {"Lebensmittel / Markt": {"method": "rolling12"}}}}}, budgets)
        sm = cats_of(rows(ds)["Lebenshaltung"])["Lebensmittel / Supermarkt"]["plan"]["base"]
        self.assertTrue(sm["fallback"]); self.assertNotIn("budget_of", sm)

    def test_values_of_your_own(self):
        pm0, pm1 = "2026-07", "2026-08"
        plan = {"rows": {"expenses/Lebenshaltung": {"amounts": {pm0: -1000.0, pm1: -800.0},
                                                    "categories": {"Lebensmittel / Markt": {"amounts": {pm0: -200.0}}, "Lebensmittel / Supermarkt": {"amounts": {pm1: -300.0}}}}}}
        ds = plan_ds(plan)
        self.assertPlanAddsUp(ds)
        z = rows(ds)["Lebenshaltung"]; c = {k: d["plan"] for k, d in cats_of(z).items()}
        self.assertEqual(z["plan"]["amounts"][pm0], -1000.0)                    # your value of the position ...
        self.assertEqual((c["Lebensmittel / Markt"]["amounts"][pm0], c["Lebensmittel / Supermarkt"]["amounts"][pm0]), (-200.0, -800.0))   # ... the rest to the one without its own
        self.assertEqual((c["Lebensmittel / Supermarkt"]["from_position"], c["Lebensmittel / Markt"]["from_position"]), ([pm0], [pm1]))
        self.assertEqual(c["Lebensmittel / Markt"]["amounts"][pm1], -500.0)
        self.assertEqual((z["plan"]["overwritten"], c["Lebensmittel / Markt"]["overwritten"]), ([pm0, pm1], [pm0]))
        self.assertEqual(z["plan"]["ignored"], [])
        # every category with a value of its own in a month: theirs count, the position's does not
        plan["rows"]["expenses/Lebenshaltung"]["categories"]["Lebensmittel / Markt"]["amounts"][pm1] = -100.0
        z = rows(plan_ds(plan))["Lebenshaltung"]
        self.assertEqual((z["plan"]["amounts"][pm1], z["plan"]["ignored"]), (-400.0, [pm1]))
        # a row without categories keeps its own value as before
        ds = plan_ds({"rows": {"income/Arbeitseinkommen": {"amounts": {pm0: 9999.0}}}})
        a = rows(ds)["Arbeitseinkommen"]
        self.assertEqual((a["plan"]["amounts"][pm0], cats_of(a)["Gehalt"]["plan"]["amounts"][pm0]), (9999.0, 9999.0))

    def test_refunds_get_no_part_of_the_positions_amount(self):
        """A category against the position's direction (refunds in an expense position) gets no part of what the position shares --
        its fixed amount, its budget, your own value; the rest of the position takes it all, the sums still add up."""
        txs, n = [], 0
        for k in range(18):
            y, m = 2025 + (k // 12), 1 + k % 12
            for amount, cat in ((-100.0, "Lebensmittel\\Supermarkt"), (20.0, "Lebensmittel\\Markt")):
                n += 1
                txs.append((n, "giro", date(y, m, 5), amount, {"cat": cat}))
        pm0 = "2026-07"
        here = {"cashflow": {"positions": {"Lebensmittel / Markt": "living"}}}           # refunds kept in the expense position
        ds = plan_ds({"inflation_percent_pa": 0, "rows": {"expenses/Lebenshaltung": {"method": "fix", "amount": -1000, "amounts": {"2026-08": -600.0}}}}, txs=txs, cfg=here)
        self.assertPlanAddsUp(ds)
        c = {k: d["plan"] for k, d in cats_of(rows(ds)["Lebenshaltung"]).items()}
        self.assertEqual((c["Lebensmittel / Markt"]["proposal"][pm0], c["Lebensmittel / Supermarkt"]["proposal"][pm0]), (0.0, -1000.0))
        self.assertEqual(c["Lebensmittel / Markt"]["base"]["share"], 0.0)
        self.assertEqual((c["Lebensmittel / Markt"]["amounts"]["2026-08"], c["Lebensmittel / Supermarkt"]["amounts"]["2026-08"]), (0.0, -600.0))
        ds = plan_ds({"defaults": report.PLAN_MODELS["budget"], "expense_increase_percent_pa": 0}, [{"path": "Lebensmittel", "budget": {"amount": 300, "period": "monthly"}}], txs=txs, cfg=here)
        c = {k: d["plan"] for k, d in cats_of(rows(ds)["Lebenshaltung"]).items()}
        self.assertEqual((c["Lebensmittel / Markt"]["proposal"][pm0], c["Lebensmittel / Supermarkt"]["proposal"][pm0]), (0.0, -300.0))
        self.assertEqual(report._shares([-5.0, 2.0, 0.0], -1), [1.0, 0.0, 0.0])
        self.assertEqual(report._shares([2.0, 3.0], -1), [0.5, 0.5])               # none in the direction: equal parts

    def test_the_areas_default_per_side_with_rules_and_values_per_position(self):
        """The area's default per side with a rule and values of your own per position ("section/row")."""
        own = {"defaults": {"income": {"method": "prev_year"}, "expenses": {"method": "prev_year"}}, "inflation_percent_pa": 0,
               "rows": {"expenses/Wohnen": {"method": "fix", "amount": -1000, "amounts": {"2026-09": -1100.0}}, "income/Arbeitseinkommen": {"increase_percent_pa": 2}}}
        ds = plan_ds(own)
        self.assertPlanAddsUp(ds)
        self.assertEqual(report.plan_defaults(own), {"income": {"method": "prev_year"}, "expenses": {"method": "prev_year"}})
        self.assertEqual(report.plan_defaults({}), {"income": {"method": "rolling12"}, "expenses": {"method": "rolling12"}})
        self.assertIsNone(ds["plan"]["model"])
        r = rows(ds)
        self.assertEqual((r["Wohnen"]["plan"]["proposal"]["2026-07"], r["Wohnen"]["plan"]["amounts"]["2026-09"]), (-1000.0, -1100.0))
        self.assertEqual(r["Lebenshaltung"]["plan"]["rule"]["method"], "prev_year")
        self.assertEqual(cats_of(r["Arbeitseinkommen"])["Gehalt"]["plan"]["proposal"]["2026-07"], round(3060 * 1.02, 2))

    def test_models(self):
        self.assertEqual(report.plan_model({}), "even")
        for k, m in report.PLAN_MODELS.items():
            self.assertEqual(report.plan_model({"defaults": m}), k)
        self.assertIsNone(report.plan_model({"defaults": {"income": {"method": "rolling6"}}}))
        self.assertEqual(report.plan_rule({"method": "nonsense", "increase_percent_pa": "x"}), {})
        self.assertEqual(report.plan_rule({"method": "fix"}), {"method": "fix", "amount": 0.0})

    def test_key_figures(self):
        ds = plan_ds({"inflation_percent_pa": 0})
        f, s = ds["plan_figures"], ds["cashflow"]["sums"]
        nxt = ds["plan_months"][:12]
        self.assertEqual((f["months"], f["n"], f["cash_month"]), (["2026-07", "2027-06"], 12, "2026-06"))
        inc = round(sum(s[m]["income"] for m in nxt), 2)
        self.assertEqual((f["income"], f["saving_rate"]), (inc, round(round(sum(s[m]["operating"] for m in nxt), 2) / inc, 4)))
        self.assertIsNone(f["runway_months"])                                    # the bank balance grows: no runway
        self.assertEqual((f["interest"], f["interest_rate"]), (0.0, 0.0))
        poor = plan_ds({"rows": {"income/Arbeitseinkommen": {"method": "none"}}})["plan_figures"]
        self.assertIsNone(poor["saving_rate"])
        self.assertEqual(poor["runway_months"], round(poor["cash"] / -poor["cash_change_month"], 1))

    def test_the_first_month_below_zero(self):
        """"Offen" points it out: the first plan month whose bank balance falls below zero -- within twelve months, and not
        where the balance is below zero already."""
        self.assertIsNone(plan_ds({"inflation_percent_pa": 0})["plan_figures"]["below_zero"])
        big = lambda amount, month: {"inflation_percent_pa": 0, "events": [{"text": "Dach", "kind": "expense", "amount": amount, "month": month}]}
        base = plan_ds({"inflation_percent_pa": 0, "horizon_months": 36})
        for month, seen in (("2026-09", True), ("2027-06", True), ("2027-07", False)):
            ds = plan_ds(dict(big(10 ** 6, month), horizon_months=36))
            left = round(base["balance"]["projection"]["cash"][month] - 10 ** 6, 2)
            self.assertEqual(ds["balance"]["projection"]["cash"][month], left)
            self.assertEqual(ds["plan_figures"]["below_zero"], {"month": month, "amount": left} if seen else None, month)

    def test_the_lowest_bank_balance_and_the_events_marked(self):
        """The outlook on top of the planning: the lowest planned bank balance of the whole plan (also beyond the twelve months
        of the other figures) with its month, and the planned events that count, each with its plan months -- one switched
        off, without an amount or outside the plan is not marked."""
        ev = lambda text, month, amount=1000, **kw: dict({"text": text, "kind": "expense", "amount": amount, "month": month}, **kw)
        ds = plan_ds({"inflation_percent_pa": 0, "horizon_months": 36, "events": [
            ev("Dach", "2028-03", 10 ** 6), ev("Erbe", "2028-05", 2 * 10 ** 6, kind="income"), ev("Miete", "2028-10", 5, recurrence="monthly"),
            ev("Wartung", "2027-02", 100, recurrence="yearly"), ev("aus", "2027-02", active=False), ev("ohne Betrag", "2027-02", 0),
            ev("vorbei", "2020-01"), ev("zu spät", "2040-01")]})
        cash, pm = ds["balance"]["projection"]["cash"], ds["plan_months"]
        self.assertEqual(ds["plan_figures"]["lowest_cash"]["amount"], min(cash.values()))
        self.assertIn(ds["plan_figures"]["lowest_cash"]["month"], ("2028-03", "2028-04"))
        self.assertLess(ds["plan_figures"]["lowest_cash"]["amount"], 0)
        self.assertIsNone(ds["plan_figures"]["below_zero"])                          # (more than twelve months away)
        self.assertEqual([(e["text"], e["kind"], e["amount"], e["recurrence"], e["months"]) for e in ds["plan_events"]], [
            ("Dach", "expense", 10 ** 6, "once", ["2028-03"]), ("Erbe", "income", 2 * 10 ** 6, "once", ["2028-05"]),
            ("Miete", "expense", 5, "monthly", [m for m in pm if m >= "2028-10"]), ("Wartung", "expense", 100, "yearly", [m for m in pm if m >= "2027-02" and m.endswith("-02")])])
        # several months alike: the first of them; no month: nothing
        self.assertEqual(report.plan_lowest({"a": 5.0, "b": 3.0, "c": 3.0}, ["a", "b", "c"]), {"month": "b", "amount": 3.0})
        self.assertIsNone(report.plan_lowest({}, []))

    def test_the_running_month_is_never_the_month_a_year_before(self):
        """"As last year" on the second day of a month: nothing of the running month is booked yet, and the plan month a year on
        took it for its month a year before -- 0 for that month's expenses, in the plan and in its key figures. The running
        month never counts: the closed month a year further back does, with the increase of two years. A month before the first
        one of the data: the average of the closed months, as "Ø 12 months" plans it (it was 0 as well)."""
        early, late = date(2026, 6, 2), date(2026, 6, 20)
        for today in (early, late):
            txs = [t for t in plan_txs() if t[2] <= today]            # what MoneyMoney holds on that day (June: the salary only, then all)
            ds = plan_ds({"defaults": report.PLAN_MODELS["prev_year"]}, txs=txs, today=today)
            self.assertPlanAddsUp(ds)
            r = rows(ds)
            w, c = r["Wohnen"]["plan"], cats_of(r["Wohnen"])
            self.assertEqual((w["amounts"]["2027-05"], w["amounts"]["2027-06"], w["amounts"]["2027-07"]), (-976.0, -965.0, -966.0), today)      # May 2026, June 2025, July 2025
            self.assertEqual(w["amounts"]["2028-06"], -965.0, today)                                 # a year on: the plan of the year before
            self.assertEqual(c["Wohnen / Strom"]["plan"]["prev"], {"2027-06": {"month": "2025-06", "value": -65.0, "years": 2}}, today)
            self.assertEqual(r["Arbeitseinkommen"]["plan"]["amounts"]["2027-06"], 3050.0, today)   # not the running month's salary
            self.assertEqual(ds["cashflow"]["sums"]["2027-06"]["expenses"], -1390.0, today)
            self.assertLess(ds["plan_figures"]["surplus"], ds["plan_figures"]["income"] - 12 * 1300, today)      # every month has its expenses
        # with an increase: two years of it on the month two years back, one on every other
        ds = plan_ds({"defaults": {"expenses": {"method": "prev_year", "increase_percent_pa": 10}}}, txs=[t for t in plan_txs() if t[2] <= early], today=early)
        self.assertPlanAddsUp(ds)
        miete = cats_of(rows(ds)["Wohnen"])["Wohnen / Miete"]["plan"]["proposal"]
        self.assertEqual((miete["2027-05"], miete["2027-06"], miete["2028-06"]), (-990.0, -1089.0, round(-1089.0 * 1.1, 2)))
        # a year of data is not there yet: the months without a month a year before take the average of the closed ones
        short = [t for t in plan_txs() if t[2] >= date(2026, 3, 1)]
        ds = plan_ds({"defaults": report.PLAN_MODELS["prev_year"]}, txs=short)
        self.assertPlanAddsUp(ds)
        m = cats_of(rows(ds)["Wohnen"])["Wohnen / Miete"]["plan"]
        self.assertEqual([m["proposal"][mk] for mk in ("2026-07", "2027-03", "2027-06", "2027-07")], [-900.0] * 4)
        self.assertEqual((m["prev"]["2026-07"], m["prev"]["2027-06"], "2027-03" in m["prev"], "2027-07" in m["prev"]), ({"average": True}, {"average": True}, False, False))
        s = cats_of(rows(ds)["Wohnen"])["Wohnen / Strom"]["plan"]
        self.assertEqual((s["base"]["n"], s["proposal"]["2026-07"], s["proposal"]["2027-04"]), (3, -75.0, -75.0))       # Ø of March to May 2026; April 2026

    def test_a_rate_or_figure_out_of_range_never_stops_the_plan(self):
        """What plan.json may hold from a request of its own or a damaged file: an increase below -100 % (a month's part of it is
        no real number: the area stopped with a TypeError), figures that are no numbers, a month that is none, an account that
        is a number. Each is read as not set or as the nearest end of the range -- the plan is calculated, and adds up."""
        ev = lambda **kw: {"events": [dict({"text": "Dach", "kind": "expense", "amount": 500, "month": "2026-09"}, **kw)]}
        for plan in ({"rows": {"expenses/Wohnen": {"increase_percent_pa": -150}}}, {"inflation_percent_pa": -120}, {"expense_increase_percent_pa": -200},
                     {"income_increase_percent_pa": float("nan")}, {"inflation_percent_pa": "abc"}, {"return_percent_pa": [3]}, {"horizon_months": "+-5"},
                     {"horizon_months": None}, {"fi_real_return_percent": "x"}, {"rows": {"expenses/Wohnen": {"amounts": [1], "categories": 7}}}, {"rows": [1]},
                     ev(month="2027-Q1", recurrence="quarterly"), ev(month="03/2027"), ev(month="2026-13"), ev(amount="1.000,50"), ev(date_to="2027-Q4", recurrence="monthly"),
                     ev(kind="reallocation", date_from=7, after=8), {"events": "x"}, {"loans": {"Darlehen Hausbau": {"interest_percent_pa": "x", "payment": "y"}}},
                     {"loans": [1]}, {"appreciation": {"Depot": {"area": "g-Kinder", "share": "abc"}, "Auto": {"percent_pa": "x", "base": "y"}}}):
            ds = plan_ds(plan)
            self.assertPlanAddsUp(ds)
            self.assertEqual(len(ds["plan_months"]) % 12, 6, plan)                     # to the end of a year, whatever the horizon says
        z = rows(plan_ds({"rows": {"expenses/Wohnen": {"increase_percent_pa": -150}}}))["Wohnen"]["plan"]
        self.assertEqual((z["rule"]["increase"], z["amounts"]["2026-07"], str(z["amounts"]["2026-07"])), (-100.0, 0.0, "0.0"))      # nothing left -- and never "-0.0"
        self.assertEqual(plan_ds({"inflation_percent_pa": 5000})["plan"]["inflation_percent_pa"], 1000.0)
        self.assertEqual([report.plan_rate(v, 2.0) for v in (None, "", "x", float("inf"), -100.5, 1000.5, "3,5", 0)], [2.0, 2.0, 2.0, 2.0, -100.0, 1000.0, 3.5, 0.0])
        # an event whose month is none is never planned; one whose end is none runs as without an end
        self.assertNotIn("Ereignis: Dach", rows(plan_ds(ev(month="2027-Q1", recurrence="quarterly"))))
        z = rows(plan_ds(ev(date_to="2027-Q4", recurrence="monthly")))["Ereignis: Dach"]["plan"]["amounts"]
        self.assertEqual((z["2026-08"], z["2026-09"], z["2028-12"]), (0.0, -500.0, -500.0))

    def test_a_fixed_amount_of_an_expense_is_money_out(self):
        """A fixed or annual amount of an expense position or of a category in it counts as money out however it is written, as a
        budget does (1000 was planned as +1000: the month's expenses rose by it, and its share went to the refunds). Investing
        and financing go both ways: there the sign given counts."""
        for amount in (1000, -1000):
            ds = plan_ds({"inflation_percent_pa": 0, "rows": {"expenses/Wohnen": {"method": "fix", "amount": amount},
                                                              "expenses/Lebenshaltung": {"categories": {"Lebensmittel / Markt": {"method": "yearly_amount", "amount": abs(amount) * 1.2}}}}})
            self.assertPlanAddsUp(ds)
            r = rows(ds)
            self.assertEqual((r["Wohnen"]["plan"]["amounts"]["2026-07"], r["Wohnen"]["plan"]["rule"]["amount"]), (-1000.0, -1000.0), amount)
            self.assertEqual(cats_of(r["Lebenshaltung"])["Lebensmittel / Markt"]["plan"]["amounts"]["2026-07"], -100.0, amount)
            self.assertEqual(sum(d["plan"]["amounts"]["2026-07"] for d in cats_of(r["Wohnen"]).values()), -1000.0, amount)
        ds = plan_ds({"rows": {"income/Arbeitseinkommen": {"method": "fix", "amount": -50, "increase_percent_pa": 0}}})       # income: as written
        self.assertEqual(rows(ds)["Arbeitseinkommen"]["plan"]["amounts"]["2026-07"], -50.0)

    def test_a_payment_to_another_area_lowers_the_planned_net_worth(self):
        """Money that leaves the net worth in the actual months (to another area of yours that is no participation here) leaves it
        in the plan too: a planned 1000 a month stood among the participations ("contributions") instead, the net worth stayed,
        and a change in value of +1000 a month made up for it."""
        txs = [(1, "giro", date(2026, 1, 5), 30000.0, {"cat": "Gehalt"})]
        for m in range(1, 7):
            txs += [(10 + 2 * m, "giro", date(2026, m, 10), -1000.0, {"iban": "DE31"}), (11 + 2 * m, "kind", date(2026, m, 10), 1000.0, {"iban": "DE11"})]
        ds = plan_ds({"horizon_months": 6, "defaults": {"income": {"method": "none"}},          # (nothing else planned: the salary came once)
                      "rows": {"investing/Einlage/Entnahme Kinder": {"method": "fix", "amount": -1000, "increase_percent_pa": 0}}}, txs=txs)
        self.assertPlanAddsUp(ds)
        z = rows(ds, "investing")["Einlage/Entnahme Kinder"]
        self.assertEqual((z["nw"], z["kind"], z["amounts"]["2026-06"], z["plan"]["amounts"]["2026-07"]), (True, "external", -1000.0, -1000.0))
        nw, proj, sums = ds["balance"]["net_worth"], ds["balance"]["projection"], ds["cashflow"]["sums"]
        self.assertEqual(round(nw["2026-06"] - nw["2026-05"], 2), -1000.0)
        self.assertEqual([round(proj["net_worth"][mk] - nw["2026-06"], 2) for mk in ("2026-07", "2026-08", "2026-12")], [-1000.0, -2000.0, -6000.0])
        self.assertEqual([sums[mk]["valuation"] for mk in ds["plan_months"]], [0.0] * 6)
        self.assertFalse([r for r in proj["rows"] if r["id"] == "contributions"])

    def test_a_calculations_loan_without_rates_yet_is_planned_with_its_rates(self):
        """A property calculation's loan that was paid out but has no rate booked yet: the plan had no row for interest and
        repayment (they were written into existing rows only), while the planned debt followed the calculation -- the rates were
        missing in the bank balance and the net worth rose by them as a change in value. They get rows of their own, named as
        the first booked rate names them."""
        fut = ["2026-%02d" % m for m in range(6, 13)]
        series = {"rent": {}, "costs": {}, "reserve": {}, "distribution": {}, "value": {},
                  "loans": {"L": {"interest": {m: -300.0 for m in fut}, "repayment": {m: -200.0 for m in fut},
                                  "balance_amount": {m: -100000.0 + 200.0 * (i + 1) for i, m in enumerate(fut)}}}}
        immo = [{"name": "Haus", "category": "", "property_account": None, "loan_accounts": {"L": "Darlehen Hausbau"}, "series_data": series}]
        txs = [(1, "giro", date(2026, 1, 5), 3000.0, {"cat": "Gehalt"}), (2, "darl", date(2026, 5, 20), -100000.0, {"name": "Bank", "purpose": "Auszahlung"}),
               (3, "giro", date(2026, 5, 20), 100000.0, {"iban": "DE13"})]
        ds = plan_ds({"horizon_months": 6, "defaults": {"income": {"method": "none"}}}, txs=txs, immo=immo)
        self.assertPlanAddsUp(ds)
        f = rows(ds, "financing")
        self.assertEqual({k: (f[k]["kind"], f[k]["nw"], f[k]["account"], f[k]["plan"]["amounts"]["2026-07"], f[k]["plan"]["method"]) for k in f if k != "Darlehen Hausbau / Aufnahme"},
                         {"Darlehen Hausbau / Tilgung": ("repayment", False, "darl", -200.0, "property"), "Darlehen Hausbau / Zinsen": ("interest", True, "darl", -300.0, "property")})
        self.assertEqual((f["Darlehen Hausbau / Zinsen"]["lbl"], f["Darlehen Hausbau / Zinsen"]["glbl"]), (["cf_name", "Darlehen Hausbau"], ["cf_g_zinsen"]))
        proj, sums = ds["balance"]["projection"], ds["cashflow"]["sums"]
        debt = next(r for r in proj["rows"] if r["id"] == "darl")["amounts"]
        run = ds["plan_running"]          # June's rate is still to come: the bank and the debt at its end hold it
        self.assertEqual((debt[run], debt["2026-07"], debt["2026-12"]), (-99800.0, -99600.0, -98600.0))
        self.assertEqual((round(sums[run]["bank"] - sums["2026-06"]["bank"], 2), sums[run]["valuation"]), (-500.0, 0.0))
        self.assertEqual((round(sums["2026-07"]["bank"] - sums[run]["bank"], 2), sums["2026-07"]["valuation"], sums["2026-07"]["net_worth_delta"]), (-500.0, 0.0, -300.0))
        # with the first rate booked the rows are the same ones (no second pair beside them)
        ds = plan_ds({"horizon_months": 6}, txs=txs + [(5, "giro", date(2026, 6, 1), -500.0, {"iban": "DE13"}), (6, "darl", date(2026, 6, 1), 500.0, {"iban": "DE11"}),
                                                       (7, "darl", date(2026, 6, 1), -300.0, {"purpose": "Zinsen"})], immo=immo)
        self.assertEqual(sorted(rows(ds, "financing")), ["Darlehen Hausbau / Aufnahme", "Darlehen Hausbau / Tilgung", "Darlehen Hausbau / Zinsen"])

    def test_a_calculations_loan_paid_by_category_is_not_planned_twice(self):
        """The rows a calculation's loan gets from the calculation stand only where its rate is planned nowhere else. A rate booked
        by a category (its interest, or the whole rate) or against the loan from another area of yours has rows that name no
        loan's schedule and are planned by their own method -- a row from the calculation beside them planned interest and
        repayment twice (found by the second review of 3.18.0: 575 instead of 275 a month, 958.33 instead of 458.33, the bank
        balance falling by 500 too much). Where only a part of the rate stands in the loan's own rows, the other part still
        comes from the calculation."""
        fut = ["2026-%02d" % m for m in range(6, 13)]

        def calc(interest, repay, account="Darlehen Hausbau"):
            return [{"name": "Haus", "category": "", "property_account": None, "loan_accounts": {"L": account},
                     "series_data": {"rent": {}, "costs": {}, "reserve": {}, "distribution": {}, "value": {},
                                     "loans": {"L": {"interest": {m: interest for m in fut}, "repayment": {m: repay for m in fut},
                                                     "balance_amount": {m: -100000.0 - repay * (i + 1) for i, m in enumerate(fut)}}}}}]
        months = [(2025, 7 + k) if 7 + k <= 12 else (2026, k - 5) for k in range(11)]          # July 2025 .. May 2026
        base = [(1, "giro", date(2025, 6, 5), 300000.0, {"cat": "Gehalt"}), (2, "darl", date(2025, 6, 20), -100000.0, {"name": "Bank", "purpose": "Auszahlung"}),
                (3, "giro", date(2025, 6, 20), 100000.0, {"iban": "DE13"})]
        interest = lambda cat: [(100 + n, "giro", date(y, m, 1), -300.0, {"cat": cat, "name": "Bank", "purpose": "Zinsen Darlehen"}) for n, (y, m) in enumerate(months)]
        repaid = [x for n, (y, m) in enumerate(months) for x in ((200 + 2 * n, "giro", date(y, m, 1), -200.0, {"iban": "DE13"}),
                                                                 (201 + 2 * n, "darl", date(y, m, 1), 200.0, {"iban": "DE11"}))]
        whole = [(100 + n, "giro", date(y, m, 1), -500.0, {"cat": "Finanzierung\\Darlehen", "name": "Bank", "purpose": "Rate"}) for n, (y, m) in enumerate(months)]
        only = {"horizon_months": 6, "defaults": {"income": {"method": "none"}}}                 # (the salary came once: not planned)
        for what, txs, immo, want, bank in (
                ("interest by a category, nothing repaid", base + interest("Finanzierung\\Zinsen"), calc(-300.0, 0.0), {"Zinsen": -275.0}, -275.0),
                ("... whatever the category is called", base + interest("Darlehenszinsen"), calc(-300.0, 0.0), {"Zinsen": -275.0}, -275.0),
                ("the repayment a transfer into the loan, its interest by a category", base + interest("Finanzierung\\Zinsen") + repaid, calc(-300.0, -200.0),
                 {"Darlehen Hausbau / Tilgung": -206.61, "Zinsen": -275.0}, -481.61),
                ("the whole rate by a category", base + whole, calc(-300.0, -200.0), {"Tilgung": -458.33}, -458.33)):
            ds = plan_ds(only, txs=txs, immo=immo)
            self.assertPlanAddsUp(ds)
            f = rows(ds, "financing")
            self.assertEqual({k: z["plan"]["amounts"]["2026-07"] for k, z in f.items() if z["plan"]["amounts"]["2026-07"]}, want, what)
            self.assertFalse([k for k, z in f.items() if z.get("synthetic")], what)
            self.assertEqual((ds["cashflow"]["sums"]["2026-07"]["financing"], ds["cashflow"]["sums"]["2026-07"]["cash_change"]), (bank, bank), what)
        # only the repayment stands in the loan's rows and no rate is booked elsewhere: the interest is the calculation's (the
        # whole rate leaves the bank, nothing is left over as a change in value)
        ds = plan_ds(only, txs=base + repaid, immo=calc(-300.0, -200.0))
        self.assertPlanAddsUp(ds)
        f = rows(ds, "financing")
        self.assertEqual({k: (z["plan"]["amounts"]["2026-07"], bool(z.get("synthetic"))) for k, z in f.items() if z["kind"] != "drawdown"},
                         {"Darlehen Hausbau / Tilgung": (-206.61, False), "Darlehen Hausbau / Zinsen": (-293.39, True)})
        self.assertEqual((ds["cashflow"]["sums"]["2026-07"]["cash_change"], ds["cashflow"]["sums"]["2026-07"]["valuation"]), (-500.0, 0.0))
        # a loan from another area of yours, its rate booked against the loan account here: that row holds the rate
        txs = [(1, "giro", date(2025, 6, 5), 300000.0, {"cat": "Gehalt"}), (2, "kredit", date(2025, 6, 20), -100000.0, {"purpose": "Darlehen Muster GbR"}),
               (3, "giro", date(2025, 6, 20), 100000.0, {"iban": "DE21"}), (4, "kk", date(2025, 6, 20), -100000.0, {"iban": "DE11"})]
        for n, (y, m) in enumerate(months):
            txs += [(100 + 3 * n, "giro", date(y, m, 1), -500.0, {"iban": "DE21"}), (101 + 3 * n, "kk", date(y, m, 1), 500.0, {"iban": "DE11"}),
                    (102 + 3 * n, "kredit", date(y, m, 1), 500.0, {"purpose": "Rate"})]
        ds = plan_ds(only, txs=txs, immo=calc(-300.0, -200.0, "Privatkredit"))
        self.assertPlanAddsUp(ds)
        f = rows(ds, "financing")
        self.assertEqual({k: z["plan"]["amounts"]["2026-07"] for k, z in f.items() if z["plan"]["amounts"]["2026-07"]}, {"Einlage/Entnahme Muster GbR / Privatkredit / Tilgung": -458.33})
        self.assertFalse([k for k, z in f.items() if z.get("synthetic")])

    def test_only_its_own_rate_by_category_stands_for_a_calculations_loan(self):
        """Whether a calculation's loan is paid by a category is asked of that loan, kind by kind -- not of the area. Any interest
        or repayment by category in the area counted (found by the third review of 3.18.0): a second loan's interest or one
        overdraft interest took the whole rate of a loan just paid out out of the plan (110 instead of 610 a month, 0.38 instead
        of 500.38, the bank balance 500 a month too high), and interest by category during a grace period took the repayment
        with it. Only what the rows by category show more a month since the loan owes than before stands for its rate; in doubt
        the row from the calculation is planned -- and never twice."""
        fut = ["2026-%02d" % m for m in range(6, 13)]
        series = lambda interest, repay: {"interest": {m: interest for m in fut}, "repayment": {m: repay for m in fut},
                                          "balance_amount": {m: -100000.0 - repay * (i + 1) for i, m in enumerate(fut)}}
        calc = lambda **loans: [{"name": "Haus", "category": "", "property_account": None, "loan_accounts": {k: k for k in loans},
                                 "series_data": {"rent": {}, "costs": {}, "reserve": {}, "distribution": {}, "value": {}, "loans": loans}}]
        house = {"Darlehen Hausbau": series(-300.0, -200.0)}
        year = [(2025, 6 + k) if 6 + k <= 12 else (2026, k - 6) for k in range(12)]              # June 2025 .. May 2026
        salary = [(1, "giro", date(2025, 6, 5), 300000.0, {"cat": "Gehalt"})]
        old = [(2, "kredit", date(2025, 6, 2), -50000.0, {"purpose": "Auszahlung"}), (3, "giro", date(2025, 6, 2), 50000.0, {"cat": "Finanzierung\\Darlehen"})]
        new = [(4, "darl", date(2026, 5, 20), -100000.0, {"name": "Bank", "purpose": "Auszahlung"}), (5, "giro", date(2026, 5, 20), 100000.0, {"iban": "DE13"})]
        long = [(4, "darl", date(2025, 6, 2), -100000.0, {"name": "Bank", "purpose": "Auszahlung"}), (5, "giro", date(2025, 6, 2), 100000.0, {"iban": "DE13"})]
        by_cat = lambda amount, cat, months=year, purpose="Zinsen": [(100 + n, "giro", date(y, m, 25), amount, {"cat": cat, "name": "Bank", "purpose": purpose})
                                                                     for n, (y, m) in enumerate(months)]
        repaid = [x for n, (y, m) in enumerate(year[1:]) for x in ((200 + 2 * n, "giro", date(y, m, 1), -200.0, {"iban": "DE13"}),
                                                                   (201 + 2 * n, "darl", date(y, m, 1), 200.0, {"iban": "DE11"}))]
        only = {"horizon_months": 6, "defaults": {"income": {"method": "none"}}}                 # (the salary came once: not planned)
        tilgung, zinsen = "Darlehen Hausbau / Tilgung", "Darlehen Hausbau / Zinsen"
        for what, txs, immo, want, from_calc in (
                ("a second loan's interest by category, the calculation's loan just paid out", salary + old + new + by_cat(-120.0, "Finanzierung\\Zinsen"), calc(**house),
                 {"Zinsen": -120.0, tilgung: -200.0, zinsen: -300.0}, [tilgung, zinsen]),
                ("... higher than the new loan's own interest", salary + old + new + by_cat(-320.0, "Finanzierung\\Zinsen"), calc(**house),
                 {"Zinsen": -320.0, tilgung: -200.0, zinsen: -300.0}, [tilgung, zinsen]),
                ("one overdraft interest eleven months ago", salary + long + by_cat(-4.5, "Finanzierung\\Zinsen", year[1:2], "Dispozinsen"), calc(**house),
                 {"Zinsen": -0.38, tilgung: -200.0, zinsen: -300.0}, [tilgung, zinsen]),
                ("a grace period: the interest by category, the calculation repays from now on", salary + long + by_cat(-300.0, "Finanzierung\\Zinsen", year[1:]), calc(**house),
                 {"Zinsen": -275.0, tilgung: -200.0}, [tilgung]),
                ("only the repayment by category, the interest nowhere", salary + long + by_cat(-200.0, "Finanzierung\\Darlehen", year[1:], "Tilgung"), calc(**house),
                 {"Tilgung": -183.33, zinsen: -300.6}, [zinsen]),          # (repaid by category: the account still owes all of it)
                ("its repayment in its own rows, its interest nowhere -- and another loan's repayment by category", salary + long + repaid
                 + by_cat(-300.0, "Finanzierung\\Darlehen", year[1:], "Tilgung"), calc(**house), {"Tilgung": -275.0, tilgung: -206.61, zinsen: -293.39}, [zinsen]),
                ("the repayment begins in a year: its row stands, empty until then", salary + long + by_cat(-300.0, "Finanzierung\\Zinsen", year[1:]),
                 calc(**{"Darlehen Hausbau": dict(series(-300.0, 0.0), repayment={m: (-200.0 if m >= "2026-10" else 0.0) for m in fut})}),
                 {"Zinsen": -275.0}, [tilgung]),
                ("two loans of calculations since the same month, the interest of one by category", salary + long + by_cat(-300.0, "Finanzierung\\Zinsen", year[1:])
                 + [(6, "kredit", date(2025, 6, 2), -100000.0, {"purpose": "Auszahlung"}), (7, "giro", date(2025, 6, 2), 100000.0, {"cat": "Finanzierung\\Darlehen"})],
                 calc(**{"Darlehen Hausbau": series(-300.0, 0.0), "Privatkredit": series(-150.0, -100.0)}),
                 {"Zinsen": -275.0, "Privatkredit / Tilgung": -100.0, "Privatkredit / Zinsen": -150.0}, ["Privatkredit / Tilgung", "Privatkredit / Zinsen"])):
            ds = plan_ds(only, txs=txs, immo=immo)
            self.assertPlanAddsUp(ds)
            f = rows(ds, "financing")
            self.assertEqual({k: z["plan"]["amounts"]["2026-07"] for k, z in f.items() if z["plan"]["amounts"]["2026-07"]}, want, what)
            self.assertEqual(sorted(k for k, z in f.items() if z.get("synthetic")), from_calc, what)
            s = ds["cashflow"]["sums"]["2026-07"]
            self.assertEqual((s["financing"], s["cash_change"]), (round(sum(want.values()), 2),) * 2, what)
            if "Tilgung" not in want and "Privatkredit" not in immo[0]["loan_accounts"] and "begins" not in what:
                self.assertEqual(s["valuation"], 0.0, what)                    # (the whole rate leaves the bank: nothing is left over as a change in value)
        ds = plan_ds(only, txs=salary + long + by_cat(-300.0, "Finanzierung\\Zinsen", year[1:]),
                     immo=calc(**{"Darlehen Hausbau": dict(series(-300.0, 0.0), repayment={m: (-200.0 if m >= "2026-10" else 0.0) for m in fut})}))
        self.assertEqual([rows(ds, "financing")[tilgung]["plan"]["amounts"][mk] for mk in ("2026-09", "2026-10")], [0.0, -200.0])

    def test_a_rate_that_moved_from_a_category_into_the_loans_rows_is_planned_once(self):
        """The rate of a calculation's loan booked by a category until April and against the loan account from May on: the
        loan's rows are planned by the calculation, and the category's row went on with its average for a year more -- 916.67
        a month instead of 500 (third review of 3.18.0). A row by category that was paid every month and shows nothing since the
        loan's own row of its kind was first booked is planned no further. A rule of your own for it stays; a row that goes on
        (another loan's rate), one paid every quarter and one of another size are planned as ever."""
        fut = ["2026-%02d" % m for m in range(6, 13)]
        immo = [{"name": "Haus", "category": "", "property_account": None, "loan_accounts": {"L": "Darlehen Hausbau"},
                 "series_data": {"rent": {}, "costs": {}, "reserve": {}, "distribution": {}, "value": {},
                                 "loans": {"L": {"interest": {m: -300.0 for m in fut}, "repayment": {m: -200.0 for m in fut},
                                                 "balance_amount": {m: -100000.0 + 200.0 * i for i, m in enumerate(fut)}}}}}]
        months = [(2025, 7 + k) if 7 + k <= 12 else (2026, k - 5) for k in range(11)]          # July 2025 .. May 2026
        base = [(1, "giro", date(2025, 6, 5), 300000.0, {"cat": "Gehalt"}), (2, "darl", date(2025, 6, 20), -100000.0, {"name": "Bank", "purpose": "Auszahlung"}),
                (3, "giro", date(2025, 6, 20), 100000.0, {"iban": "DE13"})]
        whole = lambda ms, amount=-500.0: [(100 + n, "giro", date(y, m, 1), amount, {"cat": "Finanzierung\\Darlehen", "name": "Bank", "purpose": "Rate"}) for n, (y, m) in enumerate(ms)]
        paired = lambda ms: [x for n, (y, m) in enumerate(ms) for x in ((300 + 3 * n, "giro", date(y, m, 1), -500.0, {"iban": "DE13"}),
                                                                        (301 + 3 * n, "darl", date(y, m, 1), 500.0, {"iban": "DE11"}),
                                                                        (302 + 3 * n, "darl", date(y, m, 1), -300.0, {"purpose": "Zinsen"}))]
        only = {"horizon_months": 6, "defaults": {"income": {"method": "none"}}}
        for what, txs, plan, by_category, rule, total in (
                ("the rate against the loan account since May", base + whole(months[:-1]) + paired(months[-1:]), only, 0.0, {"method": "none", "from": "loan"}, -500.0),
                ("... since March", base + whole(months[:-3]) + paired(months[-3:]), only, 0.0, {"method": "none", "from": "loan"}, -500.0),
                ("a rule of your own for the category's row", base + whole(months[:-1]) + paired(months[-1:]),
                 dict(only, rows={"financing/Tilgung": {"method": "fix", "amount": -50}}), -50.0, {"method": "fix", "from": "position"}, -550.0),
                ("the category's row goes on (another loan's rate)", base + whole(months) + paired(months[-1:]), only, -458.33, {"method": "rolling12", "from": "area"}, -958.33),
                ("paid every quarter by the category", base + whole(months[0:-1:3]) + paired(months[-1:]), only, -166.67, {"method": "rolling12", "from": "area"}, -666.67),
                ("of another size than the loan's rate", base + whole(months[:-1], -120.0) + paired(months[-1:]), only, -100.0, {"method": "rolling12", "from": "area"}, -600.0),
                ("beside the loan's own rows all along (another loan's rate, ended in April)", base + whole(months[:-1], -450.0) + paired(months), only, -375.0,
                 {"method": "rolling12", "from": "area"}, -875.0)):
            ds = plan_ds(plan, txs=txs, immo=immo)
            self.assertPlanAddsUp(ds)
            f = rows(ds, "financing")
            got = f["Tilgung"]["plan"]
            self.assertEqual((got["amounts"]["2026-07"], {k: got["rule"][k] for k in ("method", "from")}), (by_category, rule), what)
            self.assertEqual((ds["cashflow"]["sums"]["2026-07"]["financing"], ds["cashflow"]["sums"]["2026-07"]["cash_change"]), (total, total), what)
            self.assertEqual(round(f["Darlehen Hausbau / Tilgung"]["plan"]["amounts"]["2026-07"] + f["Darlehen Hausbau / Zinsen"]["plan"]["amounts"]["2026-07"], 2), -500.0, what)
            self.assertEqual(ds["plan_notes"], [], what)
        # the first month of the loan's own rows still runs: whether the category pays once more is not known -- planned in both,
        # and said; not with nothing of the loan booked yet, nor with the category's row booked beside it, nor for another size
        from i18n import tr
        june = lambda n, sides=paired: [(n + i,) + t[1:] for i, t in enumerate(sides([(2026, 6)]))]
        for what, txs, note in (
                ("moving this month", base + whole(months) + june(900), True),
                ("nothing of it booked this month", base + whole(months), False),
                ("the category's row beside it this month", base + whole(months + [(2026, 6)]) + june(900), False),
                ("of another size", base + whole(months, -120.0) + june(900), False)):
            ds = plan_ds(only, txs=txs, immo=immo)
            self.assertPlanAddsUp(ds)
            self.assertEqual(tr("plan_rate_wechsel", "Darlehen Hausbau", tr("cf_g_tilgung")) in ds["plan_notes"], note, (what, ds["plan_notes"]))

    def test_random_calculations_whose_rate_moves(self):
        """A loan's rate moves from a category to the loan account in any month up to the running one: planned once, or in both
        with the line under the loan plan that says so -- never twice in silence, never not at all."""
        from i18n import tr
        fut = ["2026-%02d" % m for m in range(6, 13)]
        months = [(2025, 7 + k) if 7 + k <= 12 else (2026, k - 5) for k in range(12)]          # July 2025 .. June 2026 (running)
        for seed in F.fuzz_seeds("Rate wechselt aufs Darlehenskonto", fixed_default=12, found=[]):
            with self.subTest(seed=seed), F.case(seed):
                rnd = random.Random(seed)
                i, t, at = rnd.randrange(10, 61) * 10.0, rnd.randrange(5, 41) * 10.0, rnd.choice([11, 11, 10, rnd.randrange(3, 11), 12])
                immo = [{"name": "Haus", "category": "", "property_account": None, "loan_accounts": {"L": "Darlehen Hausbau"},
                         "series_data": {"rent": {}, "costs": {}, "reserve": {}, "distribution": {}, "value": {},
                                         "loans": {"L": {"interest": {m: -i for m in fut}, "repayment": {m: -t for m in fut},
                                                         "balance_amount": {m: -100000.0 + t * k for k, m in enumerate(fut)}}}}}]
                txs = [(1, "giro", date(2025, 6, 5), 300000.0, {"cat": "Gehalt"}), (2, "darl", date(2025, 6, 20), -100000.0, {"name": "Bank", "purpose": "Auszahlung"}),
                       (3, "giro", date(2025, 6, 20), 100000.0, {"iban": "DE13"})]
                for n, (y, m) in enumerate(months):
                    if n < at and n < 11:                # by the category (at 12: nothing of June is booked yet)
                        txs.append((100 + n, "giro", date(y, m, 1), -(i + t), {"cat": "Finanzierung\\Darlehen", "name": "Bank", "purpose": "Rate"}))
                    elif n >= at:                        # against the loan account
                        txs += [(300 + 3 * n, "giro", date(y, m, 1), -(i + t), {"iban": "DE13"}), (301 + 3 * n, "darl", date(y, m, 1), i + t, {"iban": "DE11"}),
                                (302 + 3 * n, "darl", date(y, m, 1), -i, {"purpose": "Zinsen"})]
                ds = plan_ds({"horizon_months": 6, "defaults": {"income": {"method": "none"}, "expenses": {"method": "rolling6"}}}, txs=txs, immo=immo)
                self.assertPlanAddsUp(ds)
                got = -ds["cashflow"]["sums"]["2026-07"]["financing"]
                self.assertGreaterEqual(got, (i + t) * 0.99, "the rate is missing")
                if got > (i + t) * 1.02:
                    self.assertTrue([n for n in ds["plan_notes"] if n.startswith("Darlehen Hausbau")], (at, got, i + t))
                if at == 11:
                    self.assertIn(tr("plan_rate_wechsel", "Darlehen Hausbau", tr("cf_g_tilgung")), ds["plan_notes"])

    def test_the_loans_whose_rates_rows_by_category_hold_are_found_together(self):
        """Rows by category name no loan. Which calculation's loan's rate they hold was decided loan by loan, one after the other,
        any interest of 80 % of the rate counted as the whole rate, and what they paid before the payout was taken off (fourth
        review of 3.18.0): a repayment after a grace period was never planned (320.83 instead of 403.83 a month), two loans'
        interest by one category planned one interest twice and the other repayment never, the same data in another order
        another rate twice, and commitment interest before the payout or the interest of a loan this one paid off planned the
        rate twice (575 instead of 275). The loans owing since one month are matched together, the way closest to what those
        rows pay; what they paid before goes on, unless the rates explain them closer with it ended. Where the other reading
        comes close, the planning says so: the loan, the kind, where it is planned."""
        from i18n import tr
        fut = ["2026-%02d" % m for m in range(6, 13)]

        def series(interest, repay, start="2026-07"):
            rep = {m: (repay if m >= start else 0.0) for m in fut}
            return {"interest": {m: interest for m in fut}, "repayment": rep,
                    "balance_amount": {m: round(-100000.0 - sum(rep[x] for x in fut if x <= m), 2) for m in fut}}
        calc = lambda *loans: [{"name": "Haus", "category": "", "property_account": None, "loan_accounts": {k: k for k, _ in loans},
                                "series_data": {"rent": {}, "costs": {}, "reserve": {}, "distribution": {}, "value": {}, "loans": dict(loans)}}]
        year = [(2025, 6 + k) if 6 + k <= 12 else (2026, k - 6) for k in range(12)]              # June 2025 .. May 2026
        ids = iter(range(100, 10000))
        by_cat = lambda amount, cat, months, purpose="Zinsen": [(next(ids), "giro", date(y, m, 25), amount, {"cat": cat, "name": "Bank", "purpose": purpose})
                                                                for y, m in months]
        salary = [(1, "giro", date(2025, 6, 5), 300000.0, {"cat": "Gehalt"})]
        house = lambda day=date(2025, 6, 2): [(4, "darl", day, -100000.0, {"name": "Bank", "purpose": "Auszahlung"}), (5, "giro", day, 100000.0, {"iban": "DE13"})]
        private = [(6, "kredit", date(2025, 6, 2), -100000.0, {"purpose": "Auszahlung"}), (7, "giro", date(2025, 6, 2), 100000.0, {"cat": "Finanzierung\\Darlehen"})]
        Z, D, H, P, paid_out = "Finanzierung\\Zinsen", "Finanzierung\\Darlehen", "Darlehen Hausbau", "Privatkredit", date(2025, 12, 2)
        ht, hz, pt, pz = H + " / Tilgung", H + " / Zinsen", P + " / Tilgung", P + " / Zinsen"
        both = lambda *order: calc(*[{"H": (H, series(-300.0, -200.0)), "P": (P, series(-150.0, -100.0))}[x] for x in order])
        calc_there, calc_here = "plan_rate_unsicher_kat", "plan_rate_unsicher_kalk"
        only = {"horizon_months": 6, "defaults": {"income": {"method": "none"}}}                 # (the salary came once: not planned)
        for what, txs, immo, want, notes in (
                ("4 % interest by category in a grace period, 1 % repayment from September", salary + house() + by_cat(-350.0, Z, year[1:]),
                 calc((H, series(-350.0, -83.0, "2026-09"))), {"Zinsen": -320.83, ht: -83.0}, []),
                ("... repaying from now on", salary + house() + by_cat(-350.0, Z, year[1:]), calc((H, series(-350.0, -83.0))), {"Zinsen": -320.83, ht: -83.0}, []),
                ("two loans in a grace period, both interests by one category", salary + house() + private + by_cat(-450.0, Z, year[1:]), both("H", "P"),
                 {"Zinsen": -412.5, ht: -200.0, pt: -100.0}, []),
                ("... the loans in the other order", salary + house() + private + by_cat(-450.0, Z, year[1:]), both("P", "H"), {"Zinsen": -412.5, ht: -200.0, pt: -100.0}, []),
                ("one loan's interest by category, the other's nowhere, that one first", salary + house() + private + by_cat(-300.0, Z, year[1:]),
                 calc((P, series(-150.0, -100.0)), (H, series(-300.0, 0.0))), {"Zinsen": -275.0, pt: -100.0, pz: -150.0}, []),
                ("commitment interest before the payout, the interest by the same category since", salary + house(paid_out)
                 + by_cat(-250.0, Z, year[:6], "Bereitstellungszinsen") + by_cat(-300.0, Z, year[6:]), both("H"), {"Zinsen": -275.0, ht: -200.0}, [(calc_there, H, "Zinsen")]),
                ("... and a grace period", salary + house(paid_out) + by_cat(-250.0, Z, year[:6], "Bereitstellungszinsen") + by_cat(-300.0, Z, year[6:]),
                 calc((H, series(-300.0, 0.0))), {"Zinsen": -275.0}, [(calc_there, H, "Zinsen")]),
                ("a loan this one paid off: its interest before, this one's since", salary + house(paid_out) + by_cat(-400.0, Z, year[:6], "Zinsen Altdarlehen")
                 + by_cat(-300.0, Z, year[6:]), calc((H, series(-300.0, 0.0))), {"Zinsen": -350.0}, []),
                ("... the whole rates under one category", salary + house(paid_out) + by_cat(-600.0, D, year[:6], "Rate") + by_cat(-500.0, D, year[6:], "Rate"),
                 both("H"), {"Tilgung": -550.0}, []),
                ("... at the same amount as before -- or another loan's interest going on: not clear, planned from the calculation, and said",
                 salary + house(paid_out) + by_cat(-300.0, Z, year), calc((H, series(-300.0, 0.0))), {"Zinsen": -300.0, hz: -300.0}, [(calc_here, H, "Zinsen")]),
                ("another loan's interest goes on, the calculation's loan just paid out: planned, and said", salary + private + house(date(2026, 5, 20))
                 + by_cat(-320.0, Z, year), both("H"), {"Zinsen": -320.0, ht: -200.0, hz: -300.0}, [(calc_here, H, "Zinsen")]),
                ("another loan's whole rate goes on at the calculation's, the loan paid out last month: not clear, planned, and said",
                 salary + private + house(date(2026, 5, 20)) + by_cat(-500.0, D, year, "Rate"), both("H"), {"Tilgung": -500.0, ht: -200.0, hz: -300.0},
                 [(calc_here, H, "Zinsen / Tilgung")]),
                ("another loan's interest goes on beside the calculation's", salary + house(paid_out) + by_cat(-120.0, Z, year) + by_cat(-300.0, Z, year[6:]),
                 both("H"), {"Zinsen": -270.0, ht: -200.0}, [])):
            ds = plan_ds(only, txs=txs, immo=immo)
            self.assertPlanAddsUp(ds)
            f = rows(ds, "financing")
            self.assertEqual({k: z["plan"]["amounts"]["2026-11"] for k, z in f.items() if z["plan"]["amounts"]["2026-11"]}, want, what)
            self.assertEqual(sorted(k for k, z in f.items() if z.get("synthetic")), sorted(k for k in want if " / " in k), what)
            s = ds["cashflow"]["sums"]["2026-11"]
            self.assertEqual((s["financing"], s["cash_change"]), (round(sum(want.values()), 2),) * 2, what)
            if "Tilgung" not in want:
                self.assertEqual(s["valuation"], 0.0, what)                    # (the whole rate leaves the bank: nothing is left over as a change in value)
            self.assertEqual(ds["plan_notes"], [tr(key, loan, kind) for key, loan, kind in notes], what)
        self.assertEqual(tr(calc_here, H, "Zinsen"), "Darlehen Hausbau – Zinsen: Ob die Zeile „Nach Kategorie“ das schon enthält, lässt sich nicht sicher "
                                                     "sagen. Geplant ist es aus der Kalkulation, vielleicht doppelt – enthält die Zeile es, stelle ihre Regel um "
                                                     "(etwa auf „keine“).")

    def test_rows_by_category_hold_a_rate_only_where_it_is_clear_whose(self):
        """Rows by category name no loan, and the fifth review of 3.18.0 found the matching wrong in about half the cases with
        several loans paid out in different months -- mostly without a word: a later loan's rate taken for an earlier one's, a
        rate twice or not at all. Now nothing is guessed: where it is not clear whose rate those rows hold (loans owing since
        different months that could share them, two ways as close, rows that began to pay months after the loan owed while the
        calculation does not say why), the calculation plans the kinds and the planning says so, the row and the way out --
        twice only with that line, never a rate lost. A kind the calculation shows as not due in its closed months is no rate
        by category; the regular figure counts, not an extra repayment; a loan paid off gets no rates any more."""
        from i18n import tr
        fut = ["2026-%02d" % m for m in range(6, 13)]
        year = [(2025, 6 + k) if 6 + k <= 12 else (2026, k - 6) for k in range(12)]              # June 2025 .. May 2026, closed

        def series(interest, repay, start="2026-07", extra=None, past=False):
            rep = {m: (repay if m >= start else 0.0) for m in fut}
            if extra:
                rep[extra[0]] += extra[1]                # an extra repayment the calculation holds
            s = {"interest": {m: interest for m in fut}, "repayment": rep,
                 "balance_amount": {m: round(-100000.0 - sum(rep[x] for x in fut if "2026-07" <= x <= m), 2) for m in fut}}
            if past:                                     # the calculation's closed months too, as a real one has them
                for y, m in year:
                    s["interest"]["%d-%02d" % (y, m)], s["repayment"]["%d-%02d" % (y, m)] = (interest if (y, m) > (2025, 6) else 0.0), 0.0
            return s
        calc = lambda *loans: [{"name": "Haus", "category": "", "property_account": None, "loan_accounts": {k: k for k, _ in loans},
                                "series_data": {"rent": {}, "costs": {}, "reserve": {}, "distribution": {}, "value": {}, "loans": dict(loans)}}]
        ids = iter(range(100, 10000))
        by_cat = lambda amount, cat, months, purpose="Zinsen": [(next(ids), "giro", date(y, m, 25), amount, {"cat": cat, "name": "Bank", "purpose": purpose})
                                                                for y, m in months]
        salary = [(1, "giro", date(2025, 6, 5), 300000.0, {"cat": "Gehalt"})]
        house = lambda day=date(2025, 6, 2): [(4, "darl", day, -100000.0, {"name": "Bank", "purpose": "Auszahlung"}), (5, "giro", day, 100000.0, {"iban": "DE13"})]
        private = lambda day=date(2025, 6, 2): [(6, "kredit", day, -100000.0, {"purpose": "Auszahlung"}), (7, "giro", day, 100000.0, {"cat": "Finanzierung\\Darlehen"})]
        Z, D, H, P = "Finanzierung\\Zinsen", "Finanzierung\\Darlehen", "Darlehen Hausbau", "Privatkredit"
        ht, hz, pt, pz = H + " / Tilgung", H + " / Zinsen", P + " / Tilgung", P + " / Zinsen"
        here = "plan_rate_unsicher_kalk"
        paid_off = [(900, "giro", date(2026, 2, 3), -100000.0, {"iban": "DE13"}), (901, "darl", date(2026, 2, 3), 100000.0, {"iban": "DE11"})]
        only = {"horizon_months": 6, "defaults": {"income": {"method": "none"}}}
        for what, txs, immo, want, notes in (
                # (loans paid out in different months are told apart in the months in which all their rates run; before, none of
                # them was matched: planned from the calculation beside the same rate by category, and said)
                ("two loans in a grace period, the second paid out a month later: the interest of both by category",
                 salary + house() + private(date(2025, 7, 2)) + by_cat(-300.0, Z, year[1:]) + by_cat(-150.0, Z, year[2:]),
                 calc((H, series(-300.0, -200.0)), (P, series(-150.0, -100.0))), {"Zinsen": -400.0, ht: -200.0, pt: -100.0}, []),
                ("one loan's whole rate under one category, a later one's interest under another",
                 salary + private() + house(date(2025, 8, 2)) + by_cat(-250.0, D, year[1:], "Rate") + by_cat(-300.0, Z, year[3:]),
                 calc((P, series(-150.0, -100.0)), (H, series(-300.0, -200.0))), {"Tilgung": -229.17, "Zinsen": -225.0, ht: -200.0}, []),
                ("... one loan's interest booked, the later one's as high and not: whose it is, is not clear -- both from the calculation, said",
                 salary + house() + private(date(2025, 8, 2)) + by_cat(-300.0, Z, year[1:]),
                 calc((H, series(-300.0, -200.0)), (P, series(-300.0, -100.0))), {"Zinsen": -275.0, ht: -200.0, hz: -300.0, pt: -100.0, pz: -300.0},
                 [(H, "Zinsen"), (P, "Zinsen")]),
                ("... an old loan's interest in the same category since before both: goes on beside them",
                 salary + house(date(2025, 9, 2)) + private(date(2025, 11, 2)) + by_cat(-80.0, Z, year) + by_cat(-300.0, Z, year[4:]) + by_cat(-150.0, Z, year[6:]),
                 calc((H, series(-300.0, -200.0)), (P, series(-150.0, -100.0))), {"Zinsen": -355.0, ht: -200.0, pt: -100.0}, []),
                ("a grace period the calculation shows in its closed months, a car loan's rate under the repayment's category since January",
                 salary + private(date(2026, 1, 2)) + house() + by_cat(-300.0, Z, year[1:]) + by_cat(-250.0, D, year[7:], "Rate Autokredit"),
                 calc((H, series(-300.0, -200.0, "2026-09", past=True))), {"Zinsen": -275.0, "Tilgung": -104.17, ht: -200.0}, []),
                ("... the calculation without its closed months: the repayment's rows began months after it owed -- not clear, said",
                 salary + private(date(2026, 1, 2)) + house() + by_cat(-300.0, Z, year[1:]) + by_cat(-250.0, D, year[7:], "Rate Autokredit"),
                 calc((H, series(-300.0, -200.0, "2026-09"))), {"Zinsen": -275.0, "Tilgung": -104.17, ht: -200.0}, [(H, "Tilgung")]),
                ("a car loan's interest in the same category: more interest than the calculation's is no repayment",
                 salary + house() + by_cat(-350.0, Z, year[1:]) + by_cat(-60.0, Z, year[1:], "Zinsen Autokredit"),
                 calc((H, series(-350.0, -83.0, "2026-09"))), {"Zinsen": -375.83, ht: -83.0}, []),
                ("the whole rate under one category, an extra repayment in the calculation", salary + house() + by_cat(-500.0, D, year[1:], "Rate"),
                 calc((H, series(-300.0, -200.0, extra=("2026-09", -5000.0)))), {"Tilgung": -458.33}, []),
                ("... interest and repayment each by a category", salary + house() + by_cat(-300.0, Z, year[1:]) + by_cat(-200.0, D, year[1:], "Tilgung"),
                 calc((H, series(-300.0, -200.0, extra=("2026-09", -5000.0)))), {"Zinsen": -275.0, "Tilgung": -183.33}, []),
                ("a loan paid off: no rates from its calculation any more", salary + house() + by_cat(-300.0, Z, year[1:8]) + paid_off,
                 calc((H, series(-300.0, -200.0))), {"Zinsen": -175.0}, [])):
            ds = plan_ds(only, txs=txs, immo=immo)
            self.assertPlanAddsUp(ds)
            f = rows(ds, "financing")
            self.assertEqual({k: z["plan"]["amounts"]["2026-11"] for k, z in f.items() if z["plan"]["amounts"]["2026-11"]}, want, what)
            self.assertEqual(sorted(k for k, z in f.items() if z.get("synthetic")), sorted(k for k in want if " / " in k), what)
            s = ds["cashflow"]["sums"]["2026-11"]
            self.assertEqual((s["financing"], s["cash_change"]), (round(sum(want.values()), 2),) * 2, what)
            self.assertEqual(ds["plan_notes"], [tr(here, loan, kinds) for loan, kinds in notes], what)
            if "paid off" in what:
                self.assertEqual((s["valuation"], next(r for r in ds["balance"]["projection"]["rows"] if r["id"] == "darl")["amounts"]["2026-11"]), (0.0, 0.0))
        # many loans owing since one month: matched where every way could be tried, else nothing -- and one line a loan, not two
        rnd = random.Random(3)
        for n, clear in ((8, True), (25, False)):
            loans = {"u%02d" % i: {"interest": dict.fromkeys(fut, -round(rnd.uniform(80, 900), 2)), "repayment": dict.fromkeys(fut, -round(rnd.uniform(50, 600), 2)),
                                   "balance_amount": dict.fromkeys(fut, -100000.0)} for i in range(n)}
            months = ["%d-%02d" % ym for ym in year]
            paid = lambda kind: {mk: round(sum(s[kind]["2026-06"] for s in loans.values()), 2) for mk in months[1:]}
            fin = [{"row": "Zinsen", "kind": "interest", "account": None, "amounts": paid("interest")},
                   {"row": "Tilgung", "kind": "repayment", "account": None, "amounts": paid("repayment")}]
            lacking, moved, said = report._calc_loan_rows(fin, loans, {u: {mk: -100000.0 for mk in months} for u in loans}, months + ["2026-06"], months, fut)
            self.assertEqual((lacking, moved, said) if clear else (len(lacking), len(said), {len(ks) for _, ks, _ in said}),
                             ({}, [], []) if clear else (n, n, {2}), n)

    def test_random_calculations_loans_beside_rows_by_category(self):
        """One to three loans of property calculations, paid out in one month or in different ones, their rates booked in the
        four ways the fifth review of 3.18.0 drew -- the interest by category in a grace period, interest and repayment each by
        a category, the whole rate under one category, nothing yet -- with the calculation's closed months or without, half of
        them beside an old loan's rate in the same categories: every
        plan month's financing is what the rows plan by their method and the calculation's rates no row by category holds, to
        the cent -- or the planning says it is not clear, and then no rate is missing."""
        from i18n import tr
        fut, year = ["2026-%02d" % m for m in range(6, 13)], [(2025, 6 + k) if 6 + k <= 12 else (2026, k - 6) for k in range(12)]
        Z, D = "Finanzierung\\Zinsen", "Finanzierung\\Darlehen"
        accounts = {"darl": ("Darlehen Hausbau", {"iban": "DE13"}), "kredit": ("Privatkredit", {"cat": D}), "bspar": ("Bauspardarlehen", {"cat": D})}
        only = {"horizon_months": 6, "defaults": {"income": {"method": "none"}}}
        ACCOUNTS["bspar"] = ("Bauspardarlehen", "Privat", "liabilities", None, "offline")
        try:
            for seed in F.fuzz_seeds("Kalkulationsdarlehen", fixed_default=12, found=[]):
                with self.subTest(seed=seed), F.case(seed):
                    rnd, ids = random.Random(seed), iter(range(100, 100000))
                    by_cat = lambda amount, cat, months, purpose: [(next(ids), "giro", date(y, m, 25), amount, {"cat": cat, "name": "Bank", "purpose": purpose})
                                                                   for y, m in months]
                    txs, loans, want, said = [(1, "giro", date(2025, 6, 5), 300000.0, {"cat": "Gehalt"})], [], set(), []
                    same, known, k0, ks = rnd.random() < 0.4, rnd.random() < 0.5, rnd.randrange(12), []
                    for acct in rnd.sample(sorted(accounts), 1 + seed % 3):
                        name, side = accounts[acct]
                        k = k0 if same else rnd.randrange(12)
                        y, m = year[k]
                        txs += [(next(ids), acct, date(y, m, 2), -100000.0, {"name": "Bank", "purpose": "Auszahlung"}), (next(ids), "giro", date(y, m, 2), 100000.0, side)]
                        way, first = rnd.choice(("grace", "both", "whole", "nothing")), k + rnd.choice((0, 1))
                        way = "nothing" if first >= 12 else "grace" if way == "nothing" and k < 10 else way
                        i, t = rnd.randrange(10, 61) * 10.0, rnd.randrange(5, 41) * 10.0
                        if way == "grace":
                            txs += by_cat(-i, Z, year[first:], "Zinsen")
                        elif way == "both":
                            txs += by_cat(-i, Z, year[first:], "Zinsen") + by_cat(-t, D, year[first:], "Tilgung")
                        elif way == "whole":
                            txs += by_cat(-(i + t), D, year[first:], "Rate")
                        want |= {(name, "repayment")} if way == "grace" else {(name, "repayment"), (name, "interest")} if way == "nothing" else set()
                        rep = {mk: (0.0 if way == "grace" and mk < "2026-07" else -t) for mk in fut}
                        s = {"interest": {mk: -i for mk in fut}, "repayment": rep,
                             "balance_amount": {mk: round(-100000.0 + t * len([x for x in fut if "2026-07" <= x <= mk and rep[x]]), 2) for mk in fut}}
                        if known:                        # the calculation's closed months since the payout
                            for j in range(k, 12):
                                mk = "%d-%02d" % year[j]
                                s["interest"][mk], s["repayment"][mk] = (-i if j >= first else 0.0), (-t if j >= first and way != "grace" else 0.0)
                        loans.append((name, s))
                        ks.append(k)
                        said += [tr("plan_rate_unsicher_kat", name, kinds) for kinds in ("Zinsen", "Tilgung", "Zinsen / Tilgung")]
                    old = random.Random("old loan %d" % seed)          # (apart: the cases stay the ones they were)
                    if min(ks) >= 2 and old.random() < 0.5:          # another loan's interest or rate, paid under a category since before all of them
                        txs += by_cat(-old.randrange(5, 41) * 10.0, *old.choice(((Z, year, "Zinsen Altkredit"), (D, year, "Rate Altkredit"))))
                    ds = plan_ds(only, txs=txs, immo=[{"name": "Haus", "category": "", "property_account": None, "loan_accounts": {n: n for n, _ in loans},
                                                       "series_data": {"rent": {}, "costs": {}, "reserve": {}, "distribution": {}, "value": {}, "loans": dict(loans)}}])
                    self.assertPlanAddsUp(ds)
                    f, series_of = rows(ds, "financing"), dict(loans)
                    planned = {(z["account"] and next(n for a, (n, _) in accounts.items() if a == z["account"]), z["kind"]) for z in f.values() if z.get("synthetic")}
                    if ds["plan_notes"]:                 # not clear: said -- and then no rate is missing (unless it says one is planned in a row by category)
                        if not set(ds["plan_notes"]) & set(said):
                            self.assertLessEqual(want, planned, ds["plan_notes"])
                        continue
                    for mk in ds["plan_months"]:
                        expected = sum(z["plan"]["amounts"][mk] for z in f.values() if not z.get("synthetic")) + sum(series_of[n][kind][mk] for n, kind in want)
                        self.assertEqual(ds["cashflow"]["sums"][mk]["financing"], round(expected, 2), (mk, sorted(want), sorted(planned)))
        finally:
            del ACCOUNTS["bspar"]

    def test_planned_figures_beyond_every_range_are_no_plan(self):
        """Settings whose plan leaves what a number holds (an amount of 1e308 kept from before the limit, summed month by month):
        no plan -- apply_plan says so, and the service plans the area by Kontor's standard. The dataset carried Infinity and NaN,
        which no page reads. The settings themselves can still be read for the page (plan_settings), without any NaN."""
        import json
        bad = {"rows": {"expenses/Wohnen": {"method": "fix", "amount": 1e308, "amounts": {"2026-09": float("nan")}}}, "inflation_percent_pa": 3,
               "events": [{"id": "e1", "text": "Dach", "kind": "expense", "amount": float("inf"), "month": "2026-09"}], "loans": [1], "horizon_months": 12}
        for plan in (bad, {"events": [{"text": "Dach", "kind": "income", "amount": 1e308, "month": "2026-08", "recurrence": "monthly"}]}):
            with self.assertRaises(Exception, msg=plan) as stopped:
                plan_ds(plan)
            # (said in Kontor's words: where not even the standard can be planned, the area shows this text)
            self.assertEqual(str(stopped.exception), "Die geplanten Zahlen werden viel zu groß – ein Betrag, Satz oder Kontostand ist zu hoch.", plan)
        shown = report.plan_settings(bad)
        json.dumps(shown, allow_nan=False)                                       # nothing in it that JSON cannot say
        self.assertEqual((shown["horizon_months"], shown["inflation_percent_pa"], shown["loans"], shown["events"][0]["amount"]), (12, 3.0, {}, None))
        self.assertEqual(shown["rows"], {"expenses/Wohnen": {"method": "fix", "amount": 1e308, "amounts": {"2026-09": None}}})
        ok = {"rows": {"expenses/Wohnen": {"method": "fix", "amount": 1e13}}, "defaults": report.PLAN_MODELS["careful"], "expense_increase_percent_pa": 1000, "horizon_months": 240}
        ds = plan_ds(ok)                                                          # the largest amount and rate the service takes, for 20 years: still numbers
        json.dumps(ds, allow_nan=False)
        self.assertEqual((ds["plan"], report.plan_settings({})["model"]), (report.plan_settings(ok), "even"))
        self.assertEqual(report.no_nan({"a": [1, float("nan"), {"b": -float("inf"), "c": "x", "d": 2.5}]}), {"a": [1, None, {"b": None, "c": "x", "d": 2.5}]})

    def test_events_are_named_in_your_language(self):
        """The rows of planned events keep their names (the keys of your own values) and say how they are shown: "Ereignis: …"
        and the group "Geplante Ereignisse" stood in the dataset as fixed German text, in the English pages too."""
        from i18n import tr, set_lang
        ds = plan_ds({"events": [{"text": "Dach", "kind": "expense", "amount": 500, "month": "2026-09"}, {"kind": "income", "amount": 70, "month": "2026-10"}],
                      "rows": {"expenses/Ereignis: Dach": {"amounts": {"2026-09": -650.0}}}})
        self.assertPlanAddsUp(ds)
        r = rows(ds)
        self.assertEqual((r["Ereignis: Dach"]["lbl"], r["Ereignis: Dach"]["glbl"], r["Ereignis: Dach"]["plan"]["amounts"]["2026-09"]), (["cf_ereignis", "Dach"], ["cf_g_ereignisse"], -650.0))
        self.assertEqual((r["Ereignis"]["lbl"], r["Ereignis"]["plan"]["amounts"]["2026-10"]), (["cf_ereignis_ohne"], 70.0))
        nameless = [{"name": "", "category": "Vermietung", "series_data": {"rent": {"2026-09": 700.0}, "costs": {}, "reserve": {}}}]     # a calculation without a name
        try:
            set_lang("en")
            self.assertEqual([tr(*r[k]["lbl"]) for k in ("Ereignis: Dach", "Ereignis")] + [tr(*r["Ereignis"]["glbl"])], ["Event: Dach", "Event", "Planned events"])
            z = rows(plan_ds(immo=nameless))["Immobilie · Miete"]                 # (the row's name: the key of your values, the same in every language)
            self.assertEqual((tr(*z["lbl"]), z["plan"]["amounts"]["2026-09"]), ("Property · rent", 700.0))
        finally:
            set_lang("de")
        self.assertEqual(tr(*r["Ereignis: Dach"]["lbl"]), "Ereignis: Dach")
        self.assertEqual(tr(*rows(plan_ds(immo=nameless))["Immobilie · Miete"]["lbl"]), "Immobilie · Miete")


class PlanSavingTargets(PlanAddsUp):
    """The plan of a saving category by where its money goes (any asset as target, "no account" for a category)."""
    PLAN = {"inflation_percent_pa": 0}

    def txs(self):
        t = [(1, "giro", date(2025, 1, 5), 200000.0, {"cat": "Gehalt"}), (2, "stake", date(2025, 1, 6), 10000.0, {"purpose": "Stand"})]
        months = [(2025, k) for k in range(2, 13)] + [(2026, k) for k in range(1, 7)]
        return t + [(10 + i, "giro", date(y, m, 3), -500.0, {"cat": "Vorsorge\\Rente", "name": "Muster Leben AG"}) for i, (y, m) in enumerate(months)]

    WAYS = (("depot", {}), ("stake", {"category_to_account": {"Vorsorge": "Beteiligung an Muster GbR"}}), ("external", {"category_to_account": {"Vorsorge": "external"}}))

    def test_the_category_keeps_its_plan_rule_and_budget_wherever_its_money_goes(self):
        """The row of a saving category is the key of its plan rule and of its MoneyMoney budget: it keeps its name whether
        the money goes into the area's depot, into the account chosen for the category or -- chosen for the category -- into
        no account in MoneyMoney (named "… → extern" at first, the rule and the budget no longer found it)."""
        rule = dict(self.PLAN, rows={"investing/Vorsorge / Rente": {"method": "fix", "amount": -800, "increase_percent_pa": 0}})
        budgets = [{"path": "Vorsorge\\Rente", "budget": {"amount": 650, "period": "monthly"}}]
        for name, cf in self.WAYS:
            cfg = {"cashflow": dict({"positions": {"Vorsorge": "saving"}}, **cf)}
            ds = plan_ds(rule, txs=self.txs(), cfg=cfg)
            self.assertPlanAddsUp(ds)
            inv, pm = rows(ds, "investing"), ds["plan_months"]
            self.assertEqual({n: (z["plan"]["amounts"][pm[0]], z["plan"]["rule"].get("method"), z["nw"]) for n, z in inv.items()},
                             {"Vorsorge / Rente": (-800.0, "fix", name == "external")}, name)
            ds = plan_ds(dict(self.PLAN, expense_increase_percent_pa=0, defaults=report.PLAN_MODELS["budget"]), budgets, txs=self.txs(), cfg=cfg)
            self.assertPlanAddsUp(ds)
            z = rows(ds, "investing")["Vorsorge / Rente"]
            self.assertEqual((z["plan"]["amounts"][pm[0]], z["plan"].get("budget"), z["plan"]["rule"].get("method")), (-650.0, -650.0, "budget"), name)

    def test_what_is_planned_into_an_account_raises_it_and_what_leaves_lowers_the_net_worth(self):
        """Planned saving is a reallocation where its account is known: the plan carries the target on by what is paid in
        (at cost -- an asset kept by its bookings as one kept by its balances; in the months booked its value is what its
        account shows), the net worth stays. With no account in MoneyMoney the money leaves: the net worth falls by it."""
        for name, cf in self.WAYS:
            ds = plan_ds(self.PLAN, txs=self.txs(), cfg={"cashflow": dict({"positions": {"Vorsorge": "saving"}}, **cf)})
            self.assertPlanAddsUp(ds)
            pm, last, proj = ds["plan_months"], ds["actual_until"], ds["balance"]["projection"]
            self.assertEqual([rows(ds, "investing")["Vorsorge / Rente"]["plan"]["amounts"][m] for m in pm[:3]], [-500.0] * 3, name)
            stake = next(x for x in proj["rows"] if x.get("id") == "stake")["amounts"]
            self.assertEqual(next(x for x in ds["balance"]["rows"] if x.get("id") == "stake")["amounts"][last], 10000.0, name)      # booked: what its account shows
            self.assertEqual([stake[m] for m in pm[:3]], [10500.0, 11000.0, 11500.0] if name == "stake" else [10000.0] * 3, name)
            nw = ds["balance"]["net_worth"][last]
            self.assertEqual([round(proj["net_worth"][m] - nw, 2) for m in pm[:3]], [-500.0, -1000.0, -1500.0] if name == "external" else [0.0] * 3, name)

    def test_a_rate_a_year_is_that_rate_after_a_year(self):
        """Wertentwicklung and Rendite in % p.a.: after twelve plan months an account without payments has changed by exactly the
        rate (a twelfth of it each month on the balance made 6.17 % of 6 %), after twenty-four by it twice, compounded; with a
        fixed "Basis" by the rate of that amount, the same sum every month; a loss as a gain; -100 % leaves nothing, never less."""
        txs = [(1, "giro", date(2025, 1, 5), 200000.0, {"cat": "Gehalt"}), (2, "auto", date(2025, 1, 6), 18000.0, {"purpose": "Stand"}),
               (3, "depot", date(2025, 1, 7), 12345.67, {"purpose": "Stand"})]

        def run(plan):
            ds = plan_ds(dict({"horizon_months": 24, "defaults": {"income": {"method": "none"}, "expenses": {"method": "none"}}}, **plan), txs=txs)
            self.assertPlanAddsUp(ds)
            pm, proj = ds["plan_months"], ds["balance"]["projection"]
            at = lambda i, id_: next(x for x in proj["rows"] if x.get("id") == id_)["amounts"][pm[i]]
            now = lambda id_: next(x for x in ds["balance"]["rows"] if x.get("id") == id_)["amounts"][ds["actual_until"]]
            return at, now
        for pct in (6, -6, 0.5, 100):
            at, now = run({"appreciation": {"Auto": {"percent_pa": pct}}})
            self.assertNotEqual(now("auto"), 0.0)
            for i, years in ((11, 1), (23, 2)):
                self.assertAlmostEqual(at(i, "auto"), now("auto") * (1 + pct / 100.0) ** years, delta=0.12, msg=(pct, years))
        at, now = run({"appreciation": {"Auto": {"percent_pa": 6, "base": 10000}}})
        self.assertEqual([round(at(i, "auto") - now("auto"), 2) for i in (0, 11, 23)], [50.0, 600.0, 1200.0])
        at, now = run({"return_percent_pa": 6})                                        # every portfolio without an entry of its own
        self.assertNotEqual(now("depot"), 0.0)
        self.assertAlmostEqual(at(11, "depot"), now("depot") * 1.06, delta=0.12); self.assertEqual(at(11, "auto"), now("auto"))
        at, now = run({"appreciation": {"Auto": {"percent_pa": -100}}})
        self.assertEqual((at(0, "auto"), at(23, "auto")), (0.0, 0.0))


class RunningMonthPlanned(PlanAddsUp):
    """The running month as planned stands beside what is booked of it (report.RUN): the plan, followed by every booking by
    itself -- what is booked counts, only the rest of the plan is still to come, until the month is closed."""

    RUN = "2026-06."

    def june(self, keep=lambda t: False, plus=()):
        """The household of plan_txs() up to May 2026; of June what keep takes, and bookings of its own (key, day, amount, category)."""
        return ([t for t in plan_txs() if t[2] < date(2026, 6, 1) or keep(t)]
                + [(900 + i, key, date(2026, 6, day), amount, {"cat": cat}) for i, (key, day, amount, cat) in enumerate(plus)])

    def run_of(self, ds, row, cat=None):
        """(expected, planned, booked) of a row or its category in the running month."""
        z = rows(ds)[row]
        p = (cats_of(z)[cat] if cat else z)["plan"]
        return p["amounts"][self.RUN], p["running"]["plan"], p["running"]["booked"]

    def ends(self, ds):
        """The bank balance today and as expected at the end of the month."""
        self.assertPlanAddsUp(ds)
        return ds["cashflow"]["sums"]["2026-06"]["bank"], ds["balance"]["projection"]["cash"][self.RUN]

    def test_payments_as_planned_change_nothing_but_the_rest(self):
        """The heart of it: payment by payment comes in as planned -- today's balance moves, the month's end and all months after it stay."""
        first = plan_ds(txs=self.june())
        plan = {c: d["plan"]["amounts"][self.RUN] for z in rows(first).values() for c, d in cats_of(z).items()}
        self.assertEqual((sorted(plan), plan["Gehalt"], plan["Wohnen / Miete"], plan["Wohnen / Strom"]),
                         (["Gehalt", "Lebensmittel / Markt", "Lebensmittel / Supermarkt", "Wohnen / Miete", "Wohnen / Strom"], 3105.0, -900.0, -70.5))
        self.assertEqual(first["plan_running"], self.RUN); self.assertNotIn(self.RUN, first["plan_months"] + first["months"])
        now, end = self.ends(first)
        self.assertEqual(end, round(now + sum(plan.values()), 2))          # nothing booked yet: the whole plan is still to come
        paid = []
        for i, (cat, day) in enumerate([("Gehalt", 1), ("Wohnen / Miete", 3), ("Lebensmittel / Supermarkt", 5), ("Lebensmittel / Markt", 6), ("Wohnen / Strom", 8)]):
            # the groceries in two halves: a part of a category's plan
            for half in ([0.5, 0.5] if i == 2 else [1.0]):
                paid.append(("giro", day, round(plan[cat] * half, 2), cat.replace(" / ", "\\")))
                ds = plan_ds(txs=self.june(plus=paid), today=date(2026, 6, day))
                today, at = self.ends(ds)
                self.assertEqual((today, at), (round(now + sum(x[2] for x in paid), 2), end), paid[-1])
                self.assertEqual(ds["balance"]["projection"]["cash"], first["balance"]["projection"]["cash"])
                self.assertEqual({c: d["plan"]["amounts"][self.RUN] for z in rows(ds).values() for c, d in cats_of(z).items()}, plan)
        self.assertEqual(today, end)          # all is booked: today is the end of the month

    def test_more_booked_than_planned_counts_as_it_is(self):
        ds = plan_ds(txs=self.june(plus=[("giro", 3, -1000.0, "Wohnen\\Miete"), ("giro", 1, 3500.0, "Gehalt"), ("giro", 5, -10.0, "Lebensmittel\\Markt")]))
        now, end = self.ends(ds)
        self.assertEqual(self.run_of(ds, "Wohnen", "Wohnen / Miete"), (-1000.0, -900.0, -1000.0))
        self.assertEqual(self.run_of(ds, "Wohnen", "Wohnen / Strom"), (-70.5, -70.5, 0.0))
        self.assertEqual(self.run_of(ds, "Wohnen"), (-1070.5, -970.5, -1000.0))          # the power is still to come: the rent being dearer does not pay it
        self.assertEqual(self.run_of(ds, "Arbeitseinkommen", "Gehalt"), (3500.0, 3105.0, 3500.0))
        self.assertEqual(self.run_of(ds, "Lebenshaltung", "Lebensmittel / Markt"), (-100.0, -100.0, -10.0))
        self.assertEqual(round(end - now, 2), round(-70.5 - 352.5 - 90.0, 2))

    def test_a_refund_is_no_part_of_the_plan(self):
        ds = plan_ds(txs=self.june(plus=[("giro", 2, 40.0, "Wohnen\\Strom")]))
        now, end = self.ends(ds)
        self.assertEqual(self.run_of(ds, "Wohnen", "Wohnen / Strom"), (-70.5, -70.5, 40.0))          # expected as planned: 110.50 are still to come
        # and an unplanned category (nothing in the last 12 months): what is booked, no more
        ds = plan_ds(txs=self.june(plus=[("giro", 2, -250.0, "Freizeit\\Reisen")]))
        self.ends(ds)
        z = next(z for z in rows(ds).values() if "Freizeit / Reisen" in cats_of(z))
        self.assertEqual(self.run_of(ds, z["row"], "Freizeit / Reisen"), (-250.0, 0.0, -250.0))

    def test_an_amount_for_the_whole_position(self):
        """A value of your own, a fixed amount or a budget planned for several categories together: the whole counts, not its parts."""
        own = {"rows": {"expenses/Lebenshaltung": {"amounts": {"2026-06": -1000}}}}
        fix = {"rows": {"expenses/Lebenshaltung": {"method": "fix", "amount": -1000}}}
        for plan in (own, fix):
            ds = plan_ds(plan, txs=self.june(plus=[("giro", 6, -900.0, "Lebensmittel\\Markt")]))
            now, end = self.ends(ds)
            self.assertEqual(self.run_of(ds, "Lebenshaltung"), (-1000.0, -1000.0, -900.0))
            self.assertEqual(self.run_of(ds, "Lebenshaltung", "Lebensmittel / Supermarkt")[0], -100.0)          # one shop took most: 100 are left for the other
            self.assertEqual(round(end - now, 2), round(3105.0 - 970.5 - 100.0, 2))
            ds = plan_ds(plan, txs=self.june(plus=[("giro", 6, -1200.0, "Lebensmittel\\Markt")]))
            self.ends(ds)
            self.assertEqual(self.run_of(ds, "Lebenshaltung"), (-1200.0, -1000.0, -1200.0))

    def test_your_own_value_is_the_plan_until_the_month_is_closed(self):
        """Entered when June was still ahead (kept under its month), changed while it runs, history once it is closed."""
        cat = {"rows": {"expenses/Wohnen": {"categories": {"Wohnen / Strom": {"amounts": {"2026-06": -200, "2026-05": -999}}}}}}
        ds = plan_ds(cat, txs=self.june(plus=[("giro", 8, -77.0, "Wohnen\\Strom")]))
        now, end = self.ends(ds)
        self.assertEqual(self.run_of(ds, "Wohnen", "Wohnen / Strom"), (-200.0, -200.0, -77.0))
        p = cats_of(rows(ds)["Wohnen"])["Wohnen / Strom"]["plan"]
        self.assertEqual((p["overwritten"], p["proposal"][self.RUN]), ([self.RUN], -70.5))          # (May is closed: its value no longer counts)
        self.assertEqual(rows(ds)["Wohnen"]["plan"]["amounts"]["2026-07"], round(p["amounts"]["2026-07"] + cats_of(rows(ds)["Wohnen"])["Wohnen / Miete"]["plan"]["amounts"]["2026-07"], 2))
        # nothing expected any more: 0 -- what is booked stays
        zero = {"rows": {"expenses/Wohnen": {"categories": {"Wohnen / Strom": {"amounts": {"2026-06": 0}}}}}}
        ds = plan_ds(zero, txs=self.june(plus=[("giro", 8, -77.0, "Wohnen\\Strom")]))
        self.ends(ds); self.assertEqual(self.run_of(ds, "Wohnen", "Wohnen / Strom"), (-77.0, 0.0, -77.0))
        # July has begun: June is what was booked, its value has no effect any more, July runs
        ds = plan_ds(cat, txs=self.june(plus=[("giro", 8, -77.0, "Wohnen\\Strom")]) + [(990, "giro", date(2026, 7, 1), 3105.0, {"cat": "Gehalt"})], today=date(2026, 7, 2))
        self.assertPlanAddsUp(ds)
        p = cats_of(rows(ds)["Wohnen"])["Wohnen / Strom"]
        self.assertEqual((ds["plan_running"], ds["plan_months"][0], p["amounts"]["2026-06"], p["plan"].get("overwritten") or []), ("2026-07.", "2026-08", -77.0, []))
        self.assertEqual(p["plan"]["base"]["months"], ["2025-07", "2026-06"])          # (now one of the closed months the plan rests on)

    def test_as_the_year_before_takes_the_value_of_the_running_month(self):
        """Planned like the year before: June 2027 follows June 2026 -- your own value for it, not the days booked of it so far."""
        plan = {"rows": {"expenses/Wohnen": {"method": "prev_year", "increase_percent_pa": 10, "categories": {"Wohnen / Strom": {"amounts": {"2026-06": -200}}}}}}
        ds = plan_ds(plan, txs=self.june(plus=[("giro", 8, -7.0, "Wohnen\\Strom")]))
        self.assertPlanAddsUp(ds)
        c = {k: d["plan"] for k, d in cats_of(rows(ds)["Wohnen"]).items()}
        self.assertEqual((c["Wohnen / Strom"]["amounts"]["2027-06"], c["Wohnen / Strom"]["prev"]["2027-06"]), (-220.0, {"month": "2026-06", "value": -200.0, "years": 1}))
        self.assertEqual((c["Wohnen / Miete"]["amounts"][self.RUN], c["Wohnen / Miete"]["amounts"]["2027-06"]), (-990.0, -1089.0))          # June 2025 with one and with two years' increase

    def event(self, amount, booked=(), **more):
        ev = dict({"id": "e1", "text": "Dach", "kind": "expense", "amount": amount, "month": "2026-06", "recurrence": "once", "active": True}, **more)
        ds = plan_ds({"events": [ev]}, txs=self.june(plus=booked))
        now, end = self.ends(ds)
        z = next(z for z in rows(ds).values() if z["kind"] == "event")
        return z["plan"]["amounts"][self.RUN], z["plan"]["running"], round(end - now, 2)

    def test_an_event_of_the_running_month(self):
        rest = 1682.0          # what the household still expects of June, nothing booked yet
        self.assertEqual(self.event(6000), (-6000.0, {"plan": -6000.0, "booked": 0.0}, rest - 6000))
        # paid, under a category: what that holds beyond its own plan is the event -- not once more on top of it
        self.assertEqual(self.event(6000, [("giro", 5, -6000.0, "Wohnen\\Handwerker")]), (0.0, {"plan": -6000.0, "booked": -6000.0, "as": "Wohnen / Handwerker"}, rest))
        self.assertEqual(self.event(6000, [("giro", 5, -6900.0, "Wohnen\\Miete")]), (0.0, {"plan": -6000.0, "booked": -6000.0, "as": "Wohnen / Miete"}, rest + 900))
        # a first instalment; more than planned; a category only a little dearer than usual is none of it
        self.assertEqual(self.event(6000, [("giro", 5, -2000.0, "Wohnen\\Handwerker")]), (-4000.0, {"plan": -6000.0, "booked": -2000.0, "as": "Wohnen / Handwerker"}, rest - 4000))
        self.assertEqual(self.event(6000, [("giro", 5, -6500.0, "Wohnen\\Handwerker")]), (0.0, {"plan": -6000.0, "booked": -6000.0, "as": "Wohnen / Handwerker"}, rest))
        self.assertEqual(self.event(6000, [("giro", 5, -1499.0, "Wohnen\\Miete")]), (-6000.0, {"plan": -6000.0, "booked": 0.0}, rest + 900 - 6000))          # 599 of 6000
        self.assertEqual(self.event(6000, [("giro", 5, -1500.0, "Wohnen\\Miete")])[0], -5400.0)
        # money coming in is no expense paid; an income planned and received
        self.assertEqual(self.event(6000, [("giro", 5, 6000.0, "Wohnen\\Handwerker")])[0], -6000.0)
        self.assertEqual(self.event(800, [("giro", 5, 800.0, "Steuererstattung")], kind="income")[0], 0.0)

    def test_two_events_and_one_payment(self):
        """One payment settles one event: the largest it can be, never both."""
        evs = [{"id": "e%d" % i, "text": n, "kind": "expense", "amount": a, "month": "2026-06", "recurrence": "once", "active": True} for i, (n, a) in enumerate([("Dach", 6000), ("Bad", 5000)])]
        ds = plan_ds({"events": evs}, txs=self.june(plus=[("giro", 5, -6000.0, "Wohnen\\Handwerker")]))
        now, end = self.ends(ds)
        left = {z["row"]: z["plan"]["amounts"][self.RUN] for z in rows(ds).values() if z["kind"] == "event"}
        self.assertEqual((sorted(left.values()), round(end - now, 2)), ([-5000.0, 0.0], 1682.0 - 5000))

    def loan(self, booked=(), plan=None, debt=-100000.0):
        """A loan of 100,000 at 3 % (remaining debt, monthly) and 600 a month; its rates up to May paid, of June what is given."""
        txs = [(1, "darl", date(2025, 12, 30), debt, {"iban": "DE11"}), (2, "giro", date(2025, 12, 30), 100000.0, {"iban": "DE13"})]
        for i, m in enumerate(range(1, 6)):
            txs += [(10 + i, "giro", date(2026, m, 1), -600.0, {"iban": "DE13"}), (20 + i, "darl", date(2026, m, 1), 600.0, {"iban": "DE11"}),
                    (30 + i, "darl", date(2026, m, 28), -250.0, {"purpose": "Zinsen"})]
        txs += [(50 + i, k, date(2026, 6, d), a, x) for i, (k, d, a, x) in enumerate(booked)]
        ds = build(txs)["Privat"]
        report.apply_plan(ds, plan or {"loans": {"Darlehen Hausbau": {"interest_percent_pa": 3.0, "model": "remaining_debt_monthly", "payment": 600.0}}},
                          core.merged_config({"balance": {"roles": {k: v[2] for k, v in ACCOUNTS.items()}}}))
        now, end = self.ends(ds)
        debt = next(r for r in ds["balance"]["projection"]["rows"] if r["id"] == "darl")["amounts"]
        return ds, round(end - now, 2), debt

    def test_a_loans_rate_is_one_payment(self):
        """Paid on the 1st, its interest charged only at the end of the month: nothing more leaves the bank, the debt ends the same."""
        paid = [("giro", 1, -600.0, {"iban": "DE13"}), ("darl", 1, 600.0, {"iban": "DE11"})]
        ds0, left0, debt0 = self.loan()
        ds1, left1, debt1 = self.loan(paid)
        interest = rows(ds0, "financing")["Darlehen Hausbau / Zinsen"]["plan"]["amounts"][self.RUN]
        self.assertEqual((left0, left1), (-600.0, 0.0))
        self.assertEqual(debt0, debt1)          # this month and every one after it
        z = rows(ds1, "financing")
        self.assertEqual(round(z["Darlehen Hausbau / Zinsen"]["plan"]["amounts"][self.RUN] + z["Darlehen Hausbau / Tilgung"]["plan"]["amounts"][self.RUN], 2), -600.0)
        self.assertEqual(z["Darlehen Hausbau / Zinsen"]["plan"]["amounts"][self.RUN], interest)
        # the interest charged as well: the month is through
        ds2, left2, debt2 = self.loan(paid + [("darl", 18, interest, {"purpose": "Zinsen"})])
        owed = next(r for r in ds2["balance"]["rows"] if r["id"] == "darl")["amounts"]["2026-06"]
        self.assertEqual((left2, debt2[self.RUN]), (0.0, owed)); self.assertEqual(debt2, debt0)
        # an extra repayment on top: it stays, nothing more is due
        ds3, left3, debt3 = self.loan([("giro", 1, -5600.0, {"iban": "DE13"}), ("darl", 1, 5600.0, {"iban": "DE11"})])
        self.assertEqual(left3, 0.0); self.assertAlmostEqual(debt3[self.RUN] - debt0[self.RUN], 5000.0, 2)

    def test_an_own_value_of_a_loan_is_how_much_is_paid(self):
        """Interest or repayment typed into the plan with or without its minus: paid all the same, in the running month as in a later one --
        the loan says which way."""
        got = []
        for sign in (1, -1):
            terms = {"loans": {"Darlehen Hausbau": {"interest_percent_pa": 3.0, "model": "remaining_debt_monthly", "payment": 600.0}}}
            terms["rows"] = {"financing/Darlehen Hausbau / Zinsen": {"amounts": {"2026-06": sign * 300.0, "2026-08": sign * 310.0}}, "financing/Darlehen Hausbau / Tilgung": {"amounts": {"2026-07": sign * 900.0}}}
            ds, left, debt = self.loan(plan=terms)
            z = rows(ds, "financing"); zins, tilg = z["Darlehen Hausbau / Zinsen"]["plan"]["amounts"], z["Darlehen Hausbau / Tilgung"]["plan"]["amounts"]
            self.assertEqual((zins[self.RUN], zins["2026-08"], tilg["2026-07"]), (-300.0, -310.0, -900.0), sign)
            got.append((left, debt))
        self.assertEqual(got[0], got[1])

    def test_a_loan_paid_off_this_month_stays_paid(self):
        owed = 100000.0 - 5 * 600 + 5 * 250
        ds, left, debt = self.loan([("giro", 1, -owed, {"iban": "DE13"}), ("darl", 1, owed, {"iban": "DE11"})])
        self.assertLessEqual(abs(left), 0.005); self.assertTrue(all(-251.0 <= v <= 0.005 for v in debt.values()), debt)          # (never repaid beyond zero; at most this month's interest)

    def test_december_and_the_first_of_a_month(self):
        """The running month at the end of a year: December as planned belongs to its year, January follows it."""
        txs = [(i, "giro", date(2025, 12, 2) if i == 12 else date(2026, i + 1, 2), -100.0 if i < 11 or i == 12 else -30.0, {"cat": "Wohnen\\Strom"}) for i in range(13)]
        ds = plan_ds({"inflation_percent_pa": 0}, txs=txs + [(50, "giro", date(2025, 12, 1), 5000.0, {"cat": "Gehalt"})], today=date(2026, 12, 15))
        self.assertPlanAddsUp(ds)
        self.assertEqual((ds["plan_running"], ds["plan_months"][0]), ("2026-12.", "2027-01"))
        p = rows(ds)["Wohnen"]["plan"]
        self.assertEqual((p["amounts"]["2026-12."], p["running"], p["amounts"]["2027-01"]), (-100.0, {"plan": -100.0, "booked": -30.0}, -100.0))
        cash = ds["balance"]["projection"]["cash"]
        self.assertEqual(round(cash["2027-01"] - cash["2026-12."], 2), round(ds["cashflow"]["sums"]["2027-01"]["cash_change"], 2))
        # the first day of a month, nothing booked: the whole month is still to come
        ds = plan_ds({"inflation_percent_pa": 0}, txs=[t for t in txs if t[0] != 11] + [(50, "giro", date(2025, 12, 1), 5000.0, {"cat": "Gehalt"})], today=date(2026, 12, 1))
        self.assertPlanAddsUp(ds)
        self.assertEqual(rows(ds)["Wohnen"]["plan"]["running"], {"plan": -100.0, "booked": 0.0})

    def test_a_first_month_has_nothing_to_plan_from(self):
        """Only the running month in the data: no closed month to plan from -- what is booked, nothing made up; your own value counts."""
        txs = [(1, "giro", date(2026, 6, 2), 1000.0, {"cat": "Gehalt"}), (2, "giro", date(2026, 6, 3), -200.0, {"cat": "Wohnen\\Miete"})]
        ds = plan_ds(txs=txs)
        self.assertEqual(self.ends(ds), (800.0, 800.0))
        ds = plan_ds({"rows": {"expenses/Wohnen": {"amounts": {"2026-06": -500}}}}, txs=txs)
        self.assertEqual(self.ends(ds), (800.0, 500.0))

    def test_a_portfolio_grows_only_from_the_next_month_on(self):
        """The value today holds what this month has brought: a return is reckoned from the month after it."""
        txs = [(1, "depot", date(2026, 1, 5), 10000.0, {}), (2, "giro", date(2026, 1, 5), 500.0, {"cat": "Gehalt"})]
        ds = plan_ds({"return_percent_pa": 12}, txs=txs)
        self.assertPlanAddsUp(ds)
        a = next(r for r in ds["balance"]["projection"]["rows"] if r["id"] == "depot")["amounts"]
        self.assertEqual(a[self.RUN], 10000.0); self.assertGreater(a["2026-07"], 10000.0)


class StatementGroups(Reconciles):
    def test_loan_taken_up_repaid_and_interest(self):
        """Financing by kind: a loan paid out is "taken up" (its own row, never a negative repayment), repayment and interest
        in their groups with the loan as the row; investing by the kind of account. The amounts and checks stay as before."""
        txs = [(1, "darl", date(2026, 2, 2), -400000.0, {"iban": "DE11"}), (2, "giro", date(2026, 2, 2), 400000.0, {"iban": "DE13"}),
               (3, "giro", date(2026, 3, 1), -1500.0, {"iban": "DE13"}), (4, "darl", date(2026, 3, 1), 1500.0, {"iban": "DE11"}),
               (5, "darl", date(2026, 3, 31), -600.0, {"purpose": "Zinsen · #kontor-zins-2026-03"}),
               (6, "giro", date(2026, 3, 5), -2000.0, {"iban": "DE15"})]
        data = build(txs)
        self.assertAddsUp(data)
        r = rows(data["Privat"], "financing")
        self.assertEqual((r["Darlehen Hausbau / Aufnahme"]["group"], r["Darlehen Hausbau / Aufnahme"]["amounts"]["2026-02"]), ("Darlehensaufnahme", 400000.0))
        self.assertEqual(r["Darlehen Hausbau / Tilgung"]["amounts"]["2026-02"], 0.0)
        self.assertEqual((r["Darlehen Hausbau / Tilgung"]["amounts"]["2026-03"], r["Darlehen Hausbau / Zinsen"]["amounts"]["2026-03"]), (-900.0, -600.0))
        self.assertEqual([z["group"] for z in data["Privat"]["cashflow"]["sections"][3]["rows"]], ["Darlehensaufnahme", "Tilgung", "Zinsen"])
        self.assertEqual(rows(data["Privat"], "investing")["Depot"]["group"], "Wertpapiere & Geldanlagen")
        config = core.merged_config({"balance": {"roles": {k: v[2] for k, v in ACCOUNTS.items()}}})
        ds = data["Privat"]
        report.apply_plan(ds, {}, config)
        z = rows(ds, "financing")["Darlehen Hausbau / Aufnahme"]
        self.assertEqual(z["plan"]["method"], "none"); self.assertFalse(any(abs(v) > 0.005 for v in z["plan"]["amounts"].values()))
        # a loan taken up in the plan raises the debt as much as the cash: net worth stays
        fut = sorted(ds["plan_months"])[2]
        planned = build(txs)["Privat"]
        report.apply_plan(planned, {"rows": {"financing/Darlehen Hausbau / Aufnahme": {"amounts": {fut: 100000.0}}}}, config)
        pp, p0 = planned["balance"]["projection"], ds["balance"]["projection"]
        self.assertAlmostEqual(pp["cash"][fut] - p0["cash"][fut], 100000.0, 2)
        self.assertAlmostEqual(pp["net_worth"][fut], p0["net_worth"][fut], 2)

    def test_saving_without_an_account_and_by_category(self):
        """Saving by a category without a known account is "saving" (not securities); a category row beside the loans of its
        group is "by category", an account named like its group keeps its name."""
        data = build([(1, "giro", date(2026, 3, 3), -500.0, {"cat": "Sparen"}), (2, "giro", date(2026, 3, 1), -300.0, {"cat": "Tilgung"}),
                      (3, "giro", date(2026, 3, 1), -1500.0, {"iban": "DE13"}), (4, "darl", date(2026, 3, 1), 1500.0, {"iban": "DE11"})],
                     {"cashflow": {"positions": {"Sparen": "saving", "Tilgung": "repayment"}}})
        inv, fin = rows(data["Privat"], "investing"), rows(data["Privat"], "financing")
        self.assertEqual(inv["Sparen"]["group"], "Wertpapiere & Geldanlagen" if any(v[4] == "portfolio" for v in ACCOUNTS.values() if v[1] == "Privat") else "Sparen & Anlegen")
        self.assertEqual((fin["Tilgung"]["group"], fin["Tilgung"]["lbl"]), ("Tilgung", ["cf_per_kategorie"]))
        self.assertEqual(fin["Darlehen Hausbau / Tilgung"]["lbl"], ["cf_name", "Darlehen Hausbau"])
        gbr = build([(1, "kk", date(2026, 3, 3), -500.0, {"cat": "Sparen"})], {"cashflow": {"positions": {"Sparen": "saving"}}})["Muster GbR"]
        self.assertEqual(rows(gbr, "investing")["Sparen"]["group"], "Sparen & Anlegen")       # no depot there: no account known
        self.assertEqual(rows(gbr, "investing")["Sparen"]["glbl"], ["pos_saving_g"])           # a company's name for it

    def test_loan_paid_out_by_category_is_taken_up(self):
        """Money in under a repayment category is a loan taken up (its own row), never a negative repayment; a returned debit
        stays with its payment. Without a loan account the debt is in no account: the net worth Kontor sees moves by it."""
        cfg = {"cashflow": {"positions": {"Darlehen / Tilgung": "repayment", "Darlehen / Zinsen": "loan_interest"}}}
        data = build([(1, "giro", date(2026, 1, 5), 3000.0, {"cat": "Einkommen\\Gehalt"}),
                      (2, "giro", date(2026, 3, 2), 20000.0, {"cat": "Darlehen\\Tilgung"}),
                      (3, "giro", date(2026, 4, 1), -400.0, {"cat": "Darlehen\\Tilgung"}),
                      (4, "giro", date(2026, 4, 6), 400.0, {"cat": "Darlehen\\Tilgung"}),
                      (5, "giro", date(2026, 4, 30), -400.0, {"cat": "Darlehen\\Tilgung"}),
                      (6, "giro", date(2026, 4, 30), -60.0, {"cat": "Darlehen\\Zinsen"})], cfg)
        self.assertAddsUp(data)
        fin = rows(data["Privat"], "financing")
        self.assertEqual((fin["Darlehensaufnahme"]["amounts"]["2026-03"], fin["Darlehensaufnahme"]["kind"], fin["Darlehensaufnahme"]["group"]),
                         (20000.0, "drawdown", "Darlehensaufnahme"))
        self.assertEqual(fin["Darlehensaufnahme"]["amounts"].get("2026-04", 0.0), 0.0)            # the returned debit: no loan taken up
        self.assertEqual((fin["Tilgung"]["amounts"]["2026-04"], fin["Zinsen"]["amounts"]["2026-04"]), (-400.0, -60.0))
        self.assertEqual(fin["Darlehensaufnahme"]["details"][0]["category"], "Darlehen / Tilgung")
        val = rows(data["Privat"], "valuation")["Darlehen ohne Konto"]["amounts"]
        self.assertEqual((val["2026-03"], val["2026-04"]), (20000.0, -400.0))

    def test_what_an_account_is_counts_not_its_name(self):
        """A bank account called "Kapitalkonto", the capital account "Kontokorrent", each assigned as what it is: every figure as
        under their own names -- a rate to the loan stays one beside a rent of the same amount."""
        txs = [(1, "kk", date(2025, 12, 28), 250.0, {"cat": "Miete"}), (2, "kk", date(2026, 1, 2), -250.0, {"cat": "Umbuchung"}),
               (3, "vd", date(2026, 1, 2), 250.0, {"purpose": "Annuität · #kontor-tx-2", "cat": "Umbuchung"}), (4, "kap", date(2026, 1, 9), -80.0, {"cat": "Kosten\\Strom"})]
        seen = []
        for names in ({}, {"kk": "Kapitalkonto", "kap": "Kontokorrent"}, {"kk": "Gesellschafterkonto"}):
            led = make_ledger(txs)
            for k, n in names.items():
                led.accounts[k].name, led.accounts[k].path = n, "%s / %s" % (ACCOUNTS[k][1], n)
            roles = {k: v[2] for k, v in ACCOUNTS.items()}
            self.assertEqual(report.shareholder_ids(led, roles) & {"kk", "tg"}, set(), names)
            cf = datasets(led, {}, date(2026, 3, 5))["Muster GbR"]["cashflow"]
            seen.append(sorted((s["name"], z.get("account") or "", mk, round(x, 2)) for s in cf["sections"] for z in s["rows"] for mk, x in (z.get("amounts") or {}).items() if x))
        self.assertEqual(seen[0], seen[1]); self.assertEqual(seen[0], seen[2]); self.assertTrue(seen[0])

    def test_partners_outside_the_areas(self):
        """Payments from and to partners outside your areas: a company's equity under financing, yours a participation under
        investing -- neither income nor expense."""
        cfg = {"cashflow": {"positions": {"Gesellschafter": "partners"}}}
        data = build([(1, "kk", date(2026, 1, 5), 9000.0, {"cat": "Erlöse", "name": "Kunde"}),
                      (2, "giro", date(2026, 1, 5), 3000.0, {"cat": "Einkommen\\Gehalt"}),
                      (3, "kk", date(2026, 3, 2), -9000.0, {"cat": "Gesellschafter\\Ausschüttung", "name": "Mitgesellschafter"}),
                      (4, "kk", date(2026, 3, 5), 5000.0, {"cat": "Gesellschafter\\Einlage", "name": "Mitgesellschafter"}),
                      (5, "giro", date(2026, 3, 9), -2500.0, {"cat": "Gesellschafter", "name": "Fremde GmbH"})], cfg)
        self.assertAddsUp(data)
        g = rows(data["Muster GbR"], "financing")["Einlagen/Entnahmen Gesellschafter"]
        self.assertEqual((g["amounts"]["2026-03"], g["group"]), (-4000.0, "Einlagen/Entnahmen Gesellschafter"))
        p = rows(data["Privat"], "investing")["Einlagen & Entnahmen"]
        self.assertEqual((p["amounts"]["2026-03"], p["group"]), (-2500.0, "Beteiligungen"))
        self.assertNotIn("Sonstige Ausgaben", rows(data["Muster GbR"]))

    def test_two_accounts_of_one_name_keep_rows_of_their_own(self):
        """Two loans of one name in an area: their rows ran into one ("… / Tilgung" with both rates), the first account stood for
        both, and the plan repaid only that one -- the other's debt stayed for good. Each has its rows, told apart here by the
        start of its id (they lie in the same group, so their path is the same too). An account whose name is its own keeps
        the names of its rows."""
        from unittest import mock
        with mock.patch.dict(ACCOUNTS, {"kredit": ("Darlehen Hausbau", "Privat", "liabilities", "DE19", "bank")}):
            txs = [(1, "giro", date(2025, 1, 5), 300000.0, {"cat": "Gehalt"}),
                   (2, "darl", date(2025, 1, 6), -100000.0, {"purpose": "Auszahlung"}), (3, "giro", date(2025, 1, 6), 100000.0, {"iban": "DE13"}),
                   (4, "kredit", date(2025, 1, 6), -50000.0, {"purpose": "Auszahlung"}), (5, "giro", date(2025, 1, 7), 50000.0, {"iban": "DE19"}),
                   (6, "giro", date(2025, 2, 3), -900.0, {"iban": "DE15"})]
            for k in range(1, 18):
                y, m = 2025 + k // 12, 1 + k % 12
                txs += [(100 + 4 * k, "giro", date(y, m, 1), -1000.0, {"iban": "DE13"}), (101 + 4 * k, "darl", date(y, m, 1), 1000.0, {"iban": "DE11"}),
                        (102 + 4 * k, "giro", date(y, m, 2), -300.0, {"iban": "DE19"}), (103 + 4 * k, "kredit", date(y, m, 2), 300.0, {"iban": "DE11"})]
            ds = plan_ds({"horizon_months": 6, "loans": {"Darlehen Hausbau": {"interest_percent_pa": 0.0}}}, txs=txs)
        self.assertAddsUp({"Privat": ds})
        one, two = "Privat / Darlehen Hausbau (darl)", "Privat / Darlehen Hausbau (kredit)"
        f = rows(ds, "financing")
        self.assertEqual({k: (z["account"], z["amounts"]["2026-05"], z["lbl"][1]) for k, z in f.items() if z["kind"] == "repayment"},
                         {one + " / Tilgung": ("darl", -1000.0, one), two + " / Tilgung": ("kredit", -300.0, two)})
        self.assertEqual({r["id"]: r.get("row_name") for r in ds["balance"]["rows"] if r["id"] in ("darl", "kredit", "depot")}, {"darl": one, "kredit": two, "depot": None})
        self.assertIn("Depot", rows(ds, "investing"))                           # a name of its own: as ever
        owed = {r["id"]: r["amounts"]["2026-06"] for r in ds["balance"]["rows"]}
        plan = {r["id"]: r["amounts"]["2026-12"] for r in ds["balance"]["projection"]["rows"]}
        self.assertEqual((owed["darl"], owed["kredit"], plan["darl"], plan["kredit"]), (-83000.0, -44900.0, -77000.0, -43100.0))      # both repaid on
        # the names: its own; shared -- the path; the same path -- with the start of its id (whatever its number ends on);
        # never one name for two
        from model import Account
        acc = lambda u, name, path, iban=None: Account(uuid=u, name=name, type="Giro", group=False, indentation=1, balance=0.0, currency="EUR", iban=iban, path=path)
        one_id, other_id = "1a2b3c4d-0000-4000-8000-000000000001", "9f8e7d6c-0000-4000-8000-000000000002"
        for accs, want in (([acc("a", "Depot", "Privat / Depot"), acc("b", "Auto", "Privat / Auto")], {"a": "Depot", "b": "Auto"}),
                           ([acc("a", "Depot", "Bank A / Depot"), acc("b", "Depot", "Bank B / Depot"), acc("c", "Auto", "Auto")], {"a": "Bank A / Depot", "b": "Bank B / Depot", "c": "Auto"}),
                           ([acc(other_id, "Darlehen", "Haus / Darlehen"), acc(one_id, "Darlehen", "Haus / Darlehen")],
                            {one_id: "Haus / Darlehen (1a2b3c4d)", other_id: "Haus / Darlehen (9f8e7d6c)"}),
                           ([acc("a", "Darlehen", "Haus / Darlehen", "DE00 1111"), acc("b", "Darlehen", "Haus / Darlehen", "DE00 2222")],
                            {"a": "Haus / Darlehen (a)", "b": "Haus / Darlehen (b)"}),
                           ([acc("a", "Darlehen", "Haus / Darlehen", "DE00 1111"), acc("b", "Darlehen", "Haus / Darlehen", "DE99 1111"), acc("c", "Darlehen", "Haus / Darlehen", "DE00 3333")],
                            {"a": "Haus / Darlehen (a)", "b": "Haus / Darlehen (b)", "c": "Haus / Darlehen (c)"}),
                           ([acc("x1", "Depot", "A / Depot"), acc("x2", "Depot", "B / Depot"), acc("x3", "A / Depot", "A / Depot")],
                            {"x1": "A / Depot [x1]", "x2": "B / Depot", "x3": "A / Depot"}),
                           ([acc("ab", "Depot", ""), acc("ac", "Depot", "")], {"ab": "Depot (ab)", "ac": "Depot (ac)"})):
            self.assertEqual(report.row_names(accs), want)
        # what tells an account apart is its own alone: another one of that name coming in changes no name that was there (numbered
        # in the order of their ids, "(1)" became "(2)" -- and the rules and values of your planning went to the wrong account;
        # told apart by the end of its number, a third one ending alike renamed the first -- they were no account's any more)
        two = [acc("b2", "Darlehen", "Haus / Darlehen"), acc("c3", "Darlehen", "Haus / Darlehen")]
        numbered = [acc("d4", "Depot", "Haus / Depot", "DE00 1111 01"), acc("e5", "Depot", "Haus / Depot", "DE00 1111 02")]
        ends = [acc(one_id, "Darlehen", "Haus / Darlehen", "DE00 1111"), acc(other_id, "Darlehen", "Haus / Darlehen", "DE00 2222")]
        for before, more in ((two, [acc("a1", "Darlehen", "Haus / Darlehen")]), (two, [acc("a1", "Darlehen", "Haus / Darlehen", "DE00 7777")]),
                             (numbered, [acc("a1", "Depot", "Haus / Depot")]), (numbered, [acc("a1", "Depot", "Haus / Depot", "DE00 9999 03")]),
                             (ends, [acc("5e5e5e5e-0000-4000-8000-000000000003", "Darlehen", "Haus / Darlehen", "DE99 1111")]),
                             (ends, [acc("5e5e5e5e-0000-4000-8000-000000000003", "Darlehen", "Bank / Darlehen", "DE99 2222")])):
            was, now = report.row_names(before), report.row_names(more + before)
            self.assertEqual({u: now[u] for u in was}, was)
            self.assertEqual(len(set(now.values())), len(now))

    def test_kontors_repayment_changed_in_moneymoney_is_no_longer_the_payments_other_side(self):
        """Kontor's repayment booking names its payment (#kontor-tx-…). Its amount changed in MoneyMoney (450 of a rate of 500): the
        two were still paired, the whole rate counted as repayment and the check kept a rest of 50. Only with the payment's own
        amount it is its other side; else each counts by itself and every month adds up."""
        base = [(1, "giro", date(2026, 1, 5), 3000.0, {"cat": "Gehalt"}), (2, "kredit", date(2026, 1, 6), -10000.0, {"purpose": "Auszahlung"}),
                (3, "giro", date(2026, 1, 6), 10000.0, {"name": "Bank"}), (10, "giro", date(2026, 2, 1), -500.0, {"name": "Bank", "purpose": "Rate"})]
        data = build(base + [(11, "kredit", date(2026, 2, 1), 500.0, {"purpose": "Tilgung #kontor-tx-10"})])
        self.assertAddsUp(data)
        self.assertEqual(rows(data["Privat"], "financing")["Privatkredit / Tilgung"]["amounts"]["2026-02"], -500.0)
        data = build(base + [(11, "kredit", date(2026, 2, 1), 450.0, {"purpose": "Tilgung #kontor-tx-10"})])
        self.assertAddsUp(data)
        p = data["Privat"]
        self.assertFalse(rows(p, "financing").get("Privatkredit / Tilgung", {"amounts": {}})["amounts"].get("2026-02"))
        self.assertEqual(rows(p, "valuation")["Privatkredit"]["amounts"]["2026-02"], 450.0)
        self.assertEqual(round(sum(z["amounts"]["2026-02"] for s in ("expenses", "unclear") for z in rows(p, s).values()), 2), -500.0)       # the rate: counted once, by itself


class OpeningBalance(Reconciles):
    """An account that starts later with an opening balance of its own in MoneyMoney (its first booking leaves a rest): a
    transfer where a bank account shows the opposite amount that month (a balance moved over from an old card), else a row
    of its own among the changes in value -- never "balance unknown"."""

    def setUp(self):
        self._acc = dict(ACCOUNTS)
        ACCOUNTS["karte"] = ("Alte Karte", "Privat", "cash", None, "bank")

    def tearDown(self):
        ACCOUNTS.clear(); ACCOUNTS.update(self._acc)

    def data(self, txs):
        led = make_ledger(txs)
        led.accounts["tg"].balance = 0.0                 # the new account: opening balance -115.20, paid off in March
        return datasets(led)

    BASE = [(1, "giro", date(2026, 1, 5), 3000.0, {"cat": "Gehalt"}),
            (2, "karte", date(2026, 1, 9), -115.20, {"cat": "Lebensmittel"}),
            (3, "giro", date(2026, 3, 12), -115.20, {"iban": "DE12"}), (4, "tg", date(2026, 3, 12), 115.20, {"iban": "DE11"})]

    def test_a_balance_moved_over_is_a_transfer(self):
        data = self.data(self.BASE + [(5, "karte", date(2026, 3, 2), 115.20, {"name": "Saldoübertrag"})])
        self.assertAddsUp(data)                                                  # no reason needed at all
        ds = data["Privat"]
        self.assertFalse([u for u in ds["cashflow"]["reconciliation"].values() if u["reasons"] or u["reasons_cash"]])
        self.assertNotIn("Ohne Kategorie", rows(ds, "income")); self.assertNotIn("Tagesgeld / Anfangssaldo", rows(ds))
        tg = next(r for r in ds["balance"]["rows"] if r["id"] == "tg")
        self.assertEqual((tg["amounts"]["2026-02"], tg["amounts"]["2026-03"]), (None, 0.0))

    def test_otherwise_its_own_row(self):
        data = self.data(self.BASE)
        self.assertAddsUp(data, allow=("ue_anfangssaldo",))
        ds = data["Privat"]
        z = rows(ds, "valuation")["Tagesgeld / Anfangssaldo"]
        self.assertEqual((z["amounts"]["2026-03"], z["nw"], z["lbl"]), (-115.2, True, ["cf_anfangssaldo", "Tagesgeld"]))
        self.assertEqual(ds["cashflow"]["reconciliation"]["2026-03"]["reasons_cash"], [["ue_anfangssaldo", -115.2, "Tagesgeld"]])
        self.assertFalse(any(g[0] == "ue_unbekannt" for u in ds["cashflow"]["reconciliation"].values() for g in u["reasons"] + u["reasons_cash"]))
        # a booking of that amount with a category of income, or from another area: it is that, not the balance moved over
        for extra in ({"cat": "Erstattungen"}, {"iban": "DE21"}):
            data = self.data(self.BASE + [(5, "karte", date(2026, 3, 2), 115.20, extra)])
            self.assertIn("Tagesgeld / Anfangssaldo", rows(data["Privat"], "valuation"), extra)
        # two bookings of that amount that month: no guess, its own row
        data = self.data(self.BASE + [(5, "karte", date(2026, 3, 2), 115.20, {}), (6, "giro", date(2026, 3, 20), 115.20, {})])
        self.assertIn("Tagesgeld / Anfangssaldo", rows(data["Privat"], "valuation"))

    def test_opened_before_its_first_booking(self):
        """Kept by its bookings: before the first booking no balance -- unless MoneyMoney recorded the account earlier at 0
        (opened then, nothing on it): from there on 0. No estimate: an opening balance of its own, or a known balance other
        than 0 before the first booking, keeps it unknown there (and the row "Anfangssaldo" where it was)."""
        roles = {k: v[2] for k, v in ACCOUNTS.items()}
        config = core.merged_config({"balance": {"roles": roles}})

        def run(txs, mm, tg_balance=None):
            led = make_ledger(txs)
            if tg_balance is not None:
                led.accounts["tg"].balance = tg_balance
            b = next(x for x in core.bereiche_for(led, config) if x["name"] == "Privat")
            ds = report.build_dataset(led, config, {"history_mm": {"tg": mm}} if mm else {}, TODAY, b, roles)
            return ds, next(r for r in ds["balance"]["rows"] if r["id"] == "tg")["amounts"]
        txs = [(1, "giro", date(2026, 1, 5), 3000.0, {"cat": "Gehalt"}), (2, "tg", date(2026, 4, 2), 500.0, {"iban": "DE99"})]
        ds, plain = run(txs, None)
        self.assertEqual((plain["2026-02"], plain["2026-03"], plain["2026-04"]), (None, None, 500.0))
        ds, rec = run(txs, {"2026-02": 0.0, "2026-03": 0.0})
        self.assertEqual((rec["2026-01"], rec["2026-02"], rec["2026-03"], rec["2026-04"]), (None, 0.0, 0.0, 500.0))
        self.assertAddsUp({"Privat": ds}, allow=("ue_unbekannt",))
        self.assertFalse(any(g[0] == "ue_unbekannt" and g[2] == "Tagesgeld" for mk in ("2026-03", "2026-04")
                             for g in ds["cashflow"]["reconciliation"][mk]["reasons"] + ds["cashflow"]["reconciliation"][mk]["reasons_cash"]))
        # MoneyMoney knew another balance before the first booking: Kontor does not assume nothing happened
        ds, other = run(txs, {"2026-02": 0.0, "2026-03": 100.0})
        self.assertEqual((other["2026-02"], other["2026-03"], other["2026-04"]), (None, None, 500.0))
        # an opening balance of its own (-115.20): unknown before the first booking, the row "Anfangssaldo" in its month, as before
        ds, op = run(txs, {"2026-02": -115.2, "2026-03": -115.2}, tg_balance=500.0 - 115.2)
        self.assertEqual((op["2026-03"], op["2026-04"]), (None, 384.8))
        self.assertAddsUp({"Privat": ds}, allow=("ue_anfangssaldo",))
        self.assertEqual(rows(ds, "valuation")["Tagesgeld / Anfangssaldo"]["amounts"]["2026-04"], -115.2)


class MovesAreRecognised(unittest.TestCase):
    """What a booking says about money moved into an account without bookings (report.said_move), against texts as banks and
    brokers write them (made up, after their patterns) -- and against what must never count: what a depot pays or costs, a
    contract of its own, a loan, a shop. From the independent check of 3.17.88."""
    SURE = ["Trade Republic Savings plan execution IE00B4L5Y983 Welt-ETF, quantity: 0.5", "Buy trade DE000BASF111 Muster SE, quantity: 5",
            "Sell trade IE00B4L5Y983 Welt-ETF, quantity: 6", "Wertpapierkauf", "Wertpapierverkauf IE00B4L5Y983 abzgl. Kapitalertragsteuer",
            "Wertpapierkauf Bundesanleihe inkl. Stückzinsen", "Wertpapierabrechnung Kauf 10 Stk", "WP-Kauf 5 Stk", "WP Kauf 5 Stk",
            "Sparplan Welt-Fonds High Dividend Yield IE00B8GKDB10", "Sparplan Ausführung", "Fondskauf Weltfonds", "Depotübertrag",
            "Übertrag Verrechnungskonto Depot", "Kauf 12 Aktien Muster AG", "Kauf 3 Stk Welt-ETF"]
    WEAK = ["Zeichnung Anleihe DE000A1234X5", "Kauf IE00B4L5Y983"]
    TERM = ["Zinsportal Einzahlung Festgeld", "Festgeld Rückzahlung inkl. Zinsen", "Anlage Festgeld 12 Monate", "Sparbrief Anlage"]
    NEVER = ["Depotführungsentgelt Wertpapierdepot 2026", "Wertpapierertrag Welt-ETF", "Vorabpauschale 2026 ISIN IE00B4L5Y983", "Wertpapierhandelsbank AG Rechnung 4711",
             "Bausparkasse Sparplan Bausparvertrag", "Freund P2P Zahlung Essen", "Bürgerenergie eG Kauf 6 Anteile Mitglied 4711", "Ertr.Gutschr. WKN 123456",
             "Fondsertrag WKN 123456", "Coupon ISIN DE0001102580", "Transaktionsentgelt Wertpapierorder", "Depotpreis Wertpapiere", "KESt Erstattung Wertpapiere",
             "VL Sparplan", "Riester Fondssparplan", "Sparplan Tagesgeld Dauerauftrag", "Umbuchung Geldanlage Sparkonto", "Leasing Anlagebetrag",
             "Auszahlung Geldautomat Depot Strasse 5", "Getränke Depot Auszahlung Pfand", "Lombardkredit Wertpapierkredit Auszahlung", "Storno Wertpapierkauf",
             "Dividende IE00B4L5Y983", "Depotgebühr", "Versandhaus Bestellung DE1234567890", "Gehalt 11/2026", "Miete Wohnung", "Bezahldienst Order Ihr Einkauf",
             "Baumarkt Depot Kauf Werkzeug", "Muster Investment GmbH Rechnung", "Zinsen Festgeld 2026", "Fondsgebundene Rentenversicherung Beitrag",
             "Kreditkartenabrechnung", "Finanzamt Einkommensteuer", "Kauf 2 Stück Brot Bäckerei", "Kauf 3 Stk Weltindex"]

    def test_what_a_booking_says(self):
        for texts, want in ((self.SURE, ("securities", False)), (self.WEAK, ("securities", True)), (self.TERM, ("term", False)), (self.NEVER, ("", False))):
            for text in texts:
                self.assertEqual(report.said_move(report.fold_text(text)), want, text)


def invest(txs, cfg=None, today=TODAY):
    """The investment accounts of a world (investments.build) by name, and the datasets by area id they were taken from."""
    led = make_ledger(txs)
    roles = {k: v[2] for k, v in ACCOUNTS.items()}
    config = core.merged_config(dict({"balance": {"roles": roles}}, **(cfg or {})))
    areas = core.bereiche_for(led, config)
    dss = {str(b["id"]): report.build_dataset(led, config, {}, today, b, roles) for b in areas}
    return {i["name"]: i for i in investments.build(led, config, dss, areas, roles)}, dss


def years_of(txs, cfg, today=TODAY):
    """Each property's account by year (core.property_accounts) as the report builds it, with what it must agree with: its
    investment account, its line of the tax overview by year, its calculation, the rate it is taxed at (None: not known)."""
    led = make_ledger(txs)
    roles = {k: v[2] for k, v in ACCOUNTS.items()}
    config = core.merged_config(dict({"balance": {"roles": roles}}, **cfg))
    areas = core.bereiche_for(led, config)
    dss = {str(b["id"]): report.build_dataset(led, config, {}, today, b, roles) for b in areas}
    res = core.immo_results(config, today)
    tax, parts = core.tax_with_parts(led, config, today, areas, roles, res)
    rates = {p: r["figures"]["tax_rate"] for p, r in res.items() if "error" not in r}
    invs = investments.build(led, config, dss, areas, roles, tax, rates, today, own_lists={str(im["id"]) for im in config["real_estate"] if core.own_partners(im)})
    entries = [{} for _ in config["real_estate"]]
    core.property_accounts(led, config, dss, areas, tax, parts, res, invs, entries, today)
    out = []
    for im, e in zip(config["real_estate"], entries):
        inv = next(x for x in invs if x["id"] == "property:%s" % im["id"])
        ent = next((x for x in tax["entities"] if x["uuid"] == inv["area"]), {"years": {}})
        obj = {y: d["properties_list"][norm_cat(im.get("category") or im["name"]).split(" / ")[-1]] for y, d in ent["years"].items()
               if norm_cat(im.get("category") or im["name"]).split(" / ")[-1] in d["properties_list"]}
        calc = res.get(str(im["id"]))
        if core.own_partners(im):                                          # (its own list of partners: every year is taxed by it)
            obj = {y: {k: v for k, v in o.items() if k != "among"} for y, o in obj.items()}
        out.append(SimpleNamespace(acc=e["account"], inv=inv, obj=obj, calc=calc if calc and "error" not in calc else None, tax=tax,
                                   rate=rates.get(str(im["id"]))))
    return out


class Investments(Reconciles):
    """The account of each investment (investments.py; the page Investitionen): what was paid for it, what it cost and brought,
    its worth and debt, the result -- the same for a property and a participation, every payment from the rows of the cash
    flow. All names and amounts are made up."""
    MORE = {"haus": ("Haus Parkweg", "Privat", "real_estate", None, "offline"), "hdarl": ("Darlehen Parkweg", "Privat", "liabilities", "DE16", "bank"),
            "bet": ("Beteiligung Extern AG", "Privat", "participations", None, "offline")}
    CFG = {"real_estate": [{"id": "p1", "name": "Parkweg", "area": "g-Privat", "category": "Vermietung\\Parkweg", "property_account": "Haus Parkweg",
                            "loan_accounts": {"Bank": "Darlehen Parkweg"}}],
           "cashflow": {"category_to_account": {"Beteiligungen\\Extern AG": "Beteiligung Extern AG"}}}
    TXS = [(1, "giro", date(2025, 1, 10), 500000.0, {"cat": "Gehalt"}),
           # the property: 100.000 of your own, 300.000 paid by the bank to the seller (booked on loan and property), purchase costs
           (2, "giro", date(2025, 2, 1), -100000.0, {"cat": "Vermietung\\Parkweg\\Kaufpreis"}), (6, "haus", date(2025, 2, 1), 100000.0, {}),
           (3, "giro", date(2025, 2, 3), -14000.0, {"cat": "Vermietung\\Parkweg\\Kaufnebenkosten"}),
           (4, "hdarl", date(2025, 2, 1), -300000.0, {"cat": "Umbuchung"}), (5, "haus", date(2025, 2, 1), 300000.0, {"cat": "Umbuchung"}),
           (7, "giro", date(2025, 3, 1), 1500.0, {"cat": "Vermietung\\Parkweg\\Miete"}), (8, "giro", date(2025, 3, 5), -300.0, {"cat": "Vermietung\\Parkweg\\Kosten"}),
           (9, "giro", date(2025, 3, 30), -1200.0, {"iban": "DE16", "cat": "Umbuchung"}), (10, "hdarl", date(2025, 3, 30), 1200.0, {"iban": "DE11"}),
           (11, "hdarl", date(2025, 3, 30), -800.0, {"purpose": "Zinsen"}), (16, "haus", date(2026, 1, 1), 20000.0, {"purpose": "Wertanpassung"}),
           # the participation: price and costs by category, a loan kept by categories alone, a distribution, what it costs
           (12, "giro", date(2025, 4, 1), -200000.0, {"cat": "Beteiligungen\\Extern AG\\Kaufpreis"}),
           (13, "giro", date(2025, 4, 2), -3000.0, {"cat": "Beteiligungen\\Extern AG\\Kaufnebenkosten"}), (14, "bet", date(2025, 4, 1), 210000.0, {"purpose": "Wert"}),
           (20, "giro", date(2025, 4, 1), 50000.0, {"cat": "Beteiligungen\\Extern AG\\Darlehensauszahlung"}),
           (15, "giro", date(2026, 5, 2), 12000.0, {"cat": "Beteiligungen\\Extern AG\\Ausschüttung"}),
           (17, "giro", date(2026, 2, 2), -450.0, {"cat": "Beteiligungen\\Extern AG\\Kosten"}),
           (18, "giro", date(2026, 3, 2), -900.0, {"cat": "Beteiligungen\\Extern AG\\Zinsen"}), (19, "giro", date(2026, 3, 2), -2000.0, {"cat": "Beteiligungen\\Extern AG\\Tilgung"})]

    def assertAccount(self, inv, msg=""):
        W.check_account(self, inv, msg)          # (what holds for every account: lines, years, own money, result)

    def test_a_property_after_tax(self):
        """The property's account after tax: each year its result in the tax overview (rent 1.500, costs 300, debt interest 800,
        AfA 5.000 = a loss of 4.600) at the rate of its calculation (42 %) -- 1.932 tax saved; the result and the return after it.
        No rate (no calculation) or a category not below the rental one: no account after tax."""
        import tax as taxmod
        from unittest import mock
        cfg = dict(self.CFG, tax={"depreciation": {"Parkweg": {"2025": 5000}}})
        with mock.patch.dict(ACCOUNTS, self.MORE):
            led = make_ledger(self.TXS)
            roles = {k: v[2] for k, v in ACCOUNTS.items()}
            config = core.merged_config(dict({"balance": {"roles": roles}}, **cfg))
            areas = core.bereiche_for(led, config)
            dss = {str(b["id"]): report.build_dataset(led, config, {}, TODAY, b, roles) for b in areas}
            overview = taxmod.build_tax(led, config, TODAY, areas, roles)
            got = lambda rates, conf=config: {i["name"]: i for i in investments.build(led, conf, dss, areas, roles, overview, rates)}
            p = got({"p1": 0.42})["Parkweg"]
            self.assertAccount(p)
            self.assertEqual(p["tax"], {"total": 1932.0, "years": {"2025": 1932.0}})
            self.assertEqual((p["result"], p["result_after_tax"]), (6400.0, 8332.0))
            self.assertEqual(p["results_after_tax"], {"2025": -11668.0, "2026": 20000.0})
            self.assertGreater(p["irr_after_tax"], p["irr"])
            self.assertEqual(got({"p1": 0.0})["Parkweg"]["tax"], {"total": 0.0, "years": {}})
            self.assertEqual(got({"p1": 0.0})["Parkweg"]["irr_after_tax"], p["irr"])
            for rates in ({}, None):
                q = got(rates)["Parkweg"]
                self.assertNotIn("tax", q); self.assertNotIn("irr_after_tax", q)
            # its branch anywhere, not below the rental category (a group above it: the partnership's name): the same account
            # after tax -- the overview reads the linked branch and names the object by its last level (the framework)
            moved = [(i, k, d, a, dict(x, cat=x["cat"].replace("Vermietung\\", "Muster GbR\\Immobilien\\")) if "cat" in x else x)
                     for i, k, d, a, x in self.TXS]
            led3 = make_ledger(moved)
            config3 = core.merged_config(dict({"balance": {"roles": roles}}, **dict(cfg, real_estate=[dict(cfg["real_estate"][0], category="Muster GbR\\Immobilien\\Parkweg")])))
            dss3 = {str(b["id"]): report.build_dataset(led3, config3, {}, TODAY, b, roles) for b in areas}
            q = {i["name"]: i for i in investments.build(led3, config3, dss3, areas, roles, taxmod.build_tax(led3, config3, TODAY, areas, roles), {"p1": 0.42})}["Parkweg"]
            self.assertAccount(q)
            self.assertEqual((q["tax"], q["result"], q["result_after_tax"]), (p["tax"], p["result"], p["result_after_tax"]))
            # ... and its payments count for the tax as below the rental category -- in a private area too (the receipts of the tax
            # page, the package for the tax advisor: before, they were left out there)
            ids = lambda ov: {e["name"]: {y: J["tx_ids"] for y, J in e["years"].items()} for e in ov["entities"]}
            self.assertEqual(ids(taxmod.build_tax(led3, config3, TODAY, areas, roles)), ids(overview))
            self.assertTrue(any(J["tx_ids"] for e in overview["entities"] if e["kind"] == "private" for J in e["years"].values()))
            # a gain is taxed: the tax line below zero
            gain = dict(cfg, tax={"depreciation": {"Parkweg": {"2025": 0}}})
            config2 = core.merged_config(dict({"balance": {"roles": roles}}, **gain))
            q = {i["name"]: i for i in investments.build(led, config2, dss, areas, roles, taxmod.build_tax(led, config2, TODAY, areas, roles), {"p1": 0.42})}["Parkweg"]
            self.assertEqual(q["tax"], {"total": -168.0, "years": {"2025": -168.0}})          # (1.500 - 300 - 800) x 42 %
            self.assertLess(q["irr_after_tax"], q["irr"])

    def test_a_property_and_a_participation_have_the_same_account(self):
        from unittest import mock
        with mock.patch.dict(ACCOUNTS, self.MORE):
            self.assertAddsUp(build(self.TXS, self.CFG))
            inv, dss = invest(self.TXS, self.CFG)
        self.assertEqual(list(inv), ["Parkweg", "Beteiligung Extern AG"])
        p, b = inv["Parkweg"], inv["Beteiligung Extern AG"]
        self.assertAccount(p); self.assertAccount(b)
        total = lambda i: {k: i["lines"][k]["total"] for k in investments.CASH if i["lines"][k]["parts"]}
        # the loan the bank paid to the seller: the price paid with it and the loan paid out -- your own money is what you paid
        self.assertEqual(total(p), {"price": -400000.0, "purchase_costs": -14000.0, "drawdown": 300000.0, "income": 1500.0, "costs": -300.0,
                                    "interest": -800.0, "repayment": -400.0})
        self.assertEqual([(x["name"], x["total"], x.get("direct", False)) for x in p["lines"]["price"]["parts"]],
                         [("Darlehen Parkweg", -300000.0, True), ("Haus Parkweg", -100000.0, False)])
        self.assertEqual((p["kind"], p["account"], p["property"], p["loans"], p["categories"]), ("property", "haus", "p1", ["hdarl"], ["Vermietung / Parkweg"]))
        self.assertEqual((p["own"]["total"], p["paid_in"], p["returned"], p["paid_for"], p["by_loan"]), (-114000.0, 114000.0, 0.0, 400000.0, 300000.0))
        self.assertEqual((p["value"], p["debt"], p["equity"], p["unknown"]), (420000.0, 299600.0, 120400.0, []))
        # the result: 20.000 more worth, less 14.000 purchase costs, plus 1.500 rent, less 300 costs and 800 interest
        self.assertEqual((p["result"], p["multiple"], p["first"]), (6400.0, 1.06, "2025-02"))
        self.assertEqual(p["results"], {"2025": -13600.0, "2026": 20000.0})
        self.assertEqual(p["years"]["2025"], {"value": 400000.0, "debt": 299600.0, "equity": 100400.0})
        self.assertGreater(p["irr"], 0)
        self.assertEqual(total(b), {"price": -200000.0, "purchase_costs": -3000.0, "drawdown": 50000.0, "income": 12000.0, "costs": -450.0,
                                    "interest": -900.0, "repayment": -2000.0})
        self.assertEqual((b["kind"], b["account"], b["categories"], b["debt_by_category"]), ("participation", "bet", ["Beteiligungen / Extern AG"], True))
        # its loan stands in no account: taken up less repaid, by its categories
        self.assertEqual((b["value"], b["debt"], b["equity"], b["result"], b["multiple"]), (210000.0, 48000.0, 162000.0, 17650.0, 1.11))
        self.assertEqual((b["paid_in"], b["returned"], b["years"]["2025"]["debt"]), (156350.0, 12000.0, 50000.0))
        # every payment is a row of the cash flow: the same amounts, to the cent
        ds = dss["g-Privat"]
        r = rows(ds)
        for i, key, names in ((p, "income", ["Parkweg · Miete"]), (p, "costs", ["Parkweg · Kosten"]), (p, "interest", ["Darlehen Parkweg / Zinsen"]),
                              (p, "repayment", ["Darlehen Parkweg / Tilgung"]), (p, "purchase_costs", ["Vermietung / Parkweg / Kaufnebenkosten"]),
                              (b, "price", ["Beteiligungen / Extern AG / Kaufpreis"]), (b, "income", ["Kapitalerträge"]), (b, "costs", ["Sonstige Ausgaben"]),
                              (b, "drawdown", ["Darlehensaufnahme"]), (b, "repayment", ["Tilgung"]), (b, "interest", ["Zinsen"])):
            self.assertAlmostEqual(i["lines"][key]["total"], sum(sum(r[n]["amounts"].values()) for n in names), 2, key)
        self.assertEqual(ds["cashflow"]["noncash"], [{"month": "2025-02", "from": "hdarl", "to": "haus", "amount": 300000.0}])

    # a capital account in the partnership beside the share: money paid into it and taken back from it (all made up)
    KAP = {"bkap": ("Kapitalkonto Extern AG", "Privat", "receivables", None, "offline")}
    KAP_TXS = [(30, "giro", date(2025, 4, 3), -40000.0, {"cat": "Umbuchung"}), (31, "bkap", date(2025, 4, 3), 40000.0, {"cat": "Umbuchung"}),
               (32, "bkap", date(2026, 6, 1), -5000.0, {"cat": "Umbuchung"}), (33, "giro", date(2026, 6, 1), 5000.0, {"cat": "Umbuchung"})]

    def test_your_own_investment_of_several_accounts(self):
        """An investment you set up yourself (config "investments"): the share and the capital account there together -- their
        worth added up, whatever went into either paid in, its loan's debt -- exactly what the two accounts give each by itself,
        to the cent. Each account counts in one investment only: the participation is no longer listed alone."""
        from unittest import mock
        with mock.patch.dict(ACCOUNTS, dict(self.MORE, **self.KAP)):
            txs = self.TXS + self.KAP_TXS
            both = dict(self.CFG, investments=[{"id": "iv1", "name": "Extern AG", "kind": "re_company", "area": "g-Privat",
                                                "accounts": ["Beteiligung Extern AG", "Kapitalkonto Extern AG"], "loans": ["Privatkredit"], "categories": []}])
            inv, dss = invest(txs, both)
            self.assertEqual(list(inv), ["Parkweg", "Extern AG"])               # (the participation alone: gone, it counts in yours)
            e = inv["Extern AG"]
            self.assertAccount(e)
            self.assertEqual((e["id"], e["kind"], e["investment"], e["accounts"], e["loans"], e["skipped"]),
                             ("investment:iv1", "re_company", "iv1", ["bet", "bkap"], ["kredit"], []))
            self.assertEqual(e["categories"], ["Beteiligungen / Extern AG"])     # (its share's target category: counts for it too)
            apart = dict(self.CFG, investments=[{"id": "a", "name": "A", "accounts": ["Beteiligung Extern AG"]},
                                                {"id": "b", "name": "B", "accounts": ["Kapitalkonto Extern AG"], "loans": ["Privatkredit"]}])
            one, _ = invest(txs, apart)
            a, b = one["A"], one["B"]
            self.assertAccount(a); self.assertAccount(b)
            self.assertEqual((a["kind"], b["kind"]), ("other", "other"))       # (no kind named: other)
            for key in investments.CASH:
                self.assertAlmostEqual(e["lines"][key]["total"], a["lines"][key]["total"] + b["lines"][key]["total"], 2, key)
            self.assertEqual((b["lines"]["price"]["total"], b["lines"]["proceeds"]["total"], b["value"]), (-40000.0, 5000.0, 35000.0))
            self.assertEqual((e["value"], e["own"]["total"]), (a["value"] + b["value"], round(a["own"]["total"] + b["own"]["total"], 2)))
            for y in e["years"]:
                self.assertAlmostEqual(e["years"][y]["value"], a["years"][y]["value"] + b["years"][y]["value"], 2, y)
            self.assertEqual(e["debt"], a["debt"])                              # (the loan kept by categories, the account empty)
            # what was paid into the capital account is paid in: the cash flow's row of that account, to the cent
            row = sum(sum(z["amounts"].values()) for sec in dss["g-Privat"]["cashflow"]["sections"] if sec["name"] == "investing"
                      for z in sec["rows"] if z.get("account") == "bkap")
            self.assertAlmostEqual(row, -35000.0, 2)
            # one account named for its worth and as its loan: counted once, for its worth; an account twice: once
            odd = dict(self.CFG, investments=[{"id": "x", "name": "X", "accounts": ["Kapitalkonto Extern AG", "Kapitalkonto Extern AG"], "loans": ["Kapitalkonto Extern AG"]}])
            x = invest(txs, odd)[0]["X"]
            self.assertEqual((x["accounts"], x["loans"], x["skipped"], x["value"]), (["bkap"], [], [], 35000.0))

    def test_a_category_counts_in_one_investment(self):
        """A category counts in one investment only (else its payments -- and a loan kept by categories, its debt -- counted twice
        in the area's sum): named again by another, not counted there (said); a category above another investment's counts what
        is not below that one, the other keeps what it had alone -- to the cent."""
        from unittest import mock
        with mock.patch.dict(ACCOUNTS, self.MORE):
            twice = dict(self.CFG, investments=[{"id": "s", "name": "Sammel", "area": "g-Privat", "categories": ["Vermietung\\Parkweg"]}])
            inv = invest(self.TXS, twice)[0]
            s, p = inv["Sammel"], inv["Parkweg"]
            self.assertEqual((s["categories"], s["skipped"]), ([], [{"name": "Vermietung / Parkweg", "why": "taken", "by": "Parkweg"}]))
            self.assertEqual(sum(s["lines"][k]["total"] for k in investments.CASH), 0.0)
            self.assertEqual((p["lines"]["income"]["total"], p["lines"]["costs"]["total"]), (1500.0, -300.0))
            # a category above the participation's: below the participation's it stays there, the rest counts here
            alone = invest(self.TXS, self.CFG)[0]["Beteiligung Extern AG"]
            txs = self.TXS + [(50, "giro", date(2026, 4, 1), 700.0, {"cat": "Beteiligungen\\Andere AG\\Ausschüttung"}),
                              (51, "giro", date(2026, 4, 2), -80.0, {"cat": "Beteiligungen\\Andere AG\\Kosten"})]
            above = dict(self.CFG, investments=[{"id": "s", "name": "Alle Beteiligungen", "area": "g-Privat", "categories": ["Beteiligungen"]}])
            inv = invest(txs, above)[0]
            b, s = inv["Beteiligung Extern AG"], inv["Alle Beteiligungen"]
            self.assertAccount(b); self.assertAccount(s)
            for key in investments.CASH:
                self.assertEqual(b["lines"][key]["total"], alone["lines"][key]["total"], key)
            self.assertEqual((b["debt"], b["skipped"]), (alone["debt"], []))
            self.assertEqual({k: s["lines"][k]["total"] for k in investments.CASH if s["lines"][k]["total"]}, {"income": 700.0, "costs": -80.0})
            self.assertEqual((s["categories"], s["skipped"], s["debt"]), (["Beteiligungen"], [], 0.0))
            # the participation's own category named by yours first: yours counts it, the participation says it is taken
            same = dict(self.CFG, investments=[{"id": "s", "name": "Extern direkt", "area": "g-Privat", "categories": ["Beteiligungen\\Extern AG"]}])
            inv = invest(self.TXS, same)[0]
            x, b = inv["Extern direkt"], inv["Beteiligung Extern AG"]
            self.assertEqual(b["skipped"], [{"name": "Beteiligungen / Extern AG", "why": "taken", "by": "Extern direkt"}])
            for key in investments.CASH:                                    # (what was paid into its account stays its own)
                self.assertEqual(round(x["lines"][key]["total"] + b["lines"][key]["total"], 2), alone["lines"][key]["total"], key)
            self.assertEqual((x["lines"]["price"]["total"], b["lines"]["price"]["total"], x["lines"]["income"]["total"], b["lines"]["income"]["total"]),
                             (0, -200000.0, 12000.0, 0))

    def test_what_an_investment_cannot_count_is_said(self):
        """An account it names that is gone, of another area or already counted in another investment (a property's, the first
        that names it) is not counted -- each named with why; a participation you hid is not listed by itself; a property
        counts more accounts, loans and categories you named for it."""
        from unittest import mock
        with mock.patch.dict(ACCOUNTS, dict(self.MORE, **self.KAP)):
            txs = self.TXS + self.KAP_TXS + [(40, "giro", date(2026, 2, 5), -100.0, {"cat": "Instandhaltung\\Parkweg"})]
            cfg = dict(self.CFG, investments=[{"id": "iv1", "name": "Alles", "kind": "nonsense", "area": "g-Privat",
                                               "accounts": ["Haus Parkweg", "Kontokorrent", "abc12345-0000-0000-0000-000000000000 | Gibt es nicht", "Kapitalkonto Extern AG"]}],
                       investments_hidden=["Beteiligung Extern AG"])
            inv = invest(txs, cfg)[0]
            self.assertEqual(list(inv), ["Parkweg", "Alles"])                    # (the hidden participation: not listed)
            x = inv["Alles"]
            self.assertAccount(x)
            self.assertEqual((x["kind"], x["accounts"], x["value"]), ("other", ["bkap"], 35000.0))
            self.assertEqual(x["skipped"], [{"name": "Haus Parkweg", "why": "taken", "by": "Parkweg"}, {"name": "Kontokorrent", "why": "area"},
                                            {"name": "Gibt es nicht", "why": "missing"}])
            # the property: its own, and what more you named for it (an account, a category)
            more = dict(cfg, investments=[], real_estate=[dict(self.CFG["real_estate"][0], accounts=["Kapitalkonto Extern AG"],
                                                               categories=["Instandhaltung\\Parkweg"], loans=["Privatkredit"])])
            p = invest(txs, more)[0]["Parkweg"]
            self.assertAccount(p)
            self.assertEqual((p["accounts"], p["loans"], p["value"]), (["haus", "bkap"], ["hdarl", "kredit"], 455000.0))
            self.assertEqual(p["categories"], ["Vermietung / Parkweg", "Instandhaltung / Parkweg"])
            self.assertEqual(p["lines"]["costs"]["total"], -400.0)
            self.assertEqual(p["lines"]["price"]["total"], -440000.0)
            # with nothing hidden and nothing of yours, the participation is there by itself, as before
            self.assertIn("Beteiligung Extern AG", invest(txs, self.CFG)[0])
            # an area that is gone: the investment stays listed, nothing known (never left out without a word)
            gone = dict(self.CFG, investments=[{"id": "g", "name": "Weg", "area": "nirgends", "accounts": []}])
            w = invest(txs, gone)[0]["Weg"]
            self.assertEqual((w["area"], w["value"], w["unknown"]), ("nirgends", None, ["value", "debt"]))

    def test_what_the_bookings_do_not_say_is_unknown(self):
        from unittest import mock
        with mock.patch.dict(ACCOUNTS, self.MORE):
            # no account named for the property: its worth is unknown -- what its category says is still its own, the price too
            # that went into an account by a counter-booking (that account's row in the cash flow; nobody chose the account for
            # anything, so the category beside the transfer says whose it is -- it was left out here before, while the same
            # payment without the counter-booking counted: one payment, one truth; test_notations.WorthOfAnySize)
            cfg = dict(self.CFG, real_estate=[dict(self.CFG["real_estate"][0], property_account=None)])
            p = invest(self.TXS, cfg)[0]["Parkweg"]
            self.assertAccount(p)
            self.assertEqual((p["value"], p["equity"], p["result"], p["unknown"]), (None, None, None, ["value"]))
            self.assertEqual((p["lines"]["purchase_costs"]["total"], p["lines"]["price"]["total"], p["lines"]["income"]["total"]), (-14000.0, -100000.0, 1500.0))
            self.assertEqual(p["paid_for"], 100000.0)          # (what the loan paid into that account says no category: not known as its own)
            p = invest([e for e in self.TXS if e[0] != 6], cfg)[0]["Parkweg"]          # ... without a counter-booking: by its category
            self.assertAccount(p)
            self.assertEqual((p["lines"]["price"]["total"], p["paid_for"], p["unknown"]), (-100000.0, 100000.0, ["value"]))
            # worth, but nothing paid for it in the data (bought before they begin): no result, no return
            old = [e for e in self.TXS if e[0] not in (12, 13, 20)]
            b = invest(old, self.CFG)[0]["Beteiligung Extern AG"]
            self.assertAccount(b)
            self.assertEqual((b["value"], b["paid_for"], b["result"], b["irr"]), (210000.0, 0.0, None, None))
            self.assertIn("purchase", b["unknown"])
            self.assertEqual(b["lines"]["income"]["total"], 12000.0)                  # (what it brought since is still there)
            # repaid by a category, the loan itself nowhere (no account, no drawdown booked): its debt is unknown
            b = invest([e for e in self.TXS if e[0] != 20], self.CFG)[0]["Beteiligung Extern AG"]
            self.assertAccount(b)
            self.assertEqual((b["debt"], b["equity"], b["result"], b["unknown"]), (None, None, None, ["debt"]))
            # an account that holds nothing and was never paid for is no investment; one of another area is not this property's
            inv = invest(self.TXS, self.CFG)[0]
            self.assertNotIn("Beteiligung an Muster GbR", inv)
            far = dict(self.CFG, real_estate=[dict(self.CFG["real_estate"][0], area="g-Kinder")])
            p = invest(self.TXS, far)[0]["Parkweg"]
            self.assertEqual((p["account"], p["area"], p["value"], p["own"]["total"]), (None, "g-Kinder", None, 0.0))

    def test_worth_before_its_first_payment_leaves_the_purchase_unknown(self):
        """Held before and topped up later: the worth it already had was paid for with money the data do not show -- no result
        is drawn from the later payment alone (it would count that worth as a gain). Worth booked in the month of the payment
        or after it: the purchase is in the data."""
        from unittest import mock

        def worth_on(day):
            return [(14, "bet", day, e[3], e[4]) if e[0] == 14 else e for e in self.TXS]
        with mock.patch.dict(ACCOUNTS, self.MORE):
            b = invest(worth_on(date(2025, 2, 1)), self.CFG)[0]["Beteiligung Extern AG"]      # two months before the payment
            self.assertAccount(b)
            self.assertEqual((b["paid_for"], b["value"], b["equity"]), (200000.0, 210000.0, 162000.0))
            self.assertEqual((b["result"], b["multiple"], b["irr"], b["unknown"]), (None, None, None, ["purchase"]))
            self.assertTrue(all(v is None for v in b["results"].values()))
            for day in (date(2025, 4, 1), date(2025, 4, 30), date(2025, 6, 1)):
                b = invest(worth_on(day), self.CFG)[0]["Beteiligung Extern AG"]
                self.assertAccount(b)
                self.assertEqual((b["unknown"], b["result"]), ([], 162000.0 - 200000.0 - 3000.0 + 50000.0 + 12000.0 - 450.0 - 900.0 - 2000.0), day)
            # the same for a property: its account held a worth before the price was paid
            p = invest([(21, "haus", date(2025, 1, 15), 5000.0, {"purpose": "Wert"})] + self.TXS, self.CFG)[0]["Parkweg"]
            self.assertAccount(p)
            self.assertEqual((p["paid_for"], p["result"], p["unknown"]), (400000.0, None, ["purchase"]))
            # money back from it before anything was paid for it: it was there before
            sooner = [(22, "giro", date(2025, 2, 10), 700.0, {"cat": "Beteiligungen\\Extern AG\\Ausschüttung"})] + self.TXS
            b = invest(sooner, self.CFG)[0]["Beteiligung Extern AG"]
            self.assertAccount(b)
            self.assertEqual((b["lines"]["income"]["total"], b["result"], b["unknown"]), (12700.0, None, ["purchase"]))
            # ... what the purchase cost before its price was paid (the notary, say) is no sign of that
            costs = [(23, "giro", date(2025, 2, 10), -900.0, {"cat": "Beteiligungen\\Extern AG\\Kaufnebenkosten"})] + self.TXS
            b = invest(costs, self.CFG)[0]["Beteiligung Extern AG"]
            self.assertAccount(b)
            self.assertEqual((b["lines"]["purchase_costs"]["total"], b["unknown"]), (-3900.0, []))
            # payments, but none for the purchase and no worth: what it brought is no result either
            only = [e for e in self.TXS if e[0] not in (12, 13, 14, 19, 20)]
            b = invest(only, self.CFG)[0]["Beteiligung Extern AG"]
            self.assertAccount(b)
            self.assertEqual((b["lines"]["income"]["total"], b["paid_for"], b["result"]), (12000.0, 0.0, None))
            self.assertIn("purchase", b["unknown"])

    def test_a_company_of_your_own(self):
        """A share in a company Kontor keeps (its area): what you paid in is the price, what you took out came back -- the rows
        "Einlage/Entnahme" of the cash flow; its worth is what the participation's account says."""
        cfg = {"companies": [{"area": "Muster GbR", "participation": "Beteiligung an Muster GbR"}]}
        txs = [(1, "giro", date(2025, 1, 5), 90000.0, {"cat": "Gehalt"}),
               (2, "giro", date(2025, 2, 3), -50000.0, {"iban": "DE21"}), (3, "kk", date(2025, 2, 3), 50000.0, {"iban": "DE11"}),
               (4, "stake", date(2025, 2, 3), 50000.0, {"purpose": "Einlage"}),
               (5, "kk", date(2026, 3, 2), -8000.0, {"iban": "DE11"}), (6, "giro", date(2026, 3, 2), 8000.0, {"iban": "DE21"}),
               (7, "stake", date(2026, 3, 2), -8000.0, {"purpose": "Entnahme"}), (8, "stake", date(2026, 4, 1), 10000.0, {"purpose": "Wert"})]
        data = build(txs, cfg)
        self.assertAddsUp(data)
        inv, dss = invest(txs, cfg)
        s = inv["Beteiligung an Muster GbR"]
        self.assertAccount(s)
        self.assertEqual((s["lines"]["price"]["total"], s["lines"]["proceeds"]["total"], s["own"]["total"]), (-50000.0, 8000.0, -42000.0))
        self.assertEqual((s["value"], s["debt"], s["result"], s["multiple"]), (52000.0, 0.0, 10000.0, 1.2))
        self.assertTrue(s["company"])
        r = rows(dss["g-Privat"], "investing")
        self.assertAlmostEqual(sum(sum(z["amounts"].values()) for z in r.values() if z.get("account") == "stake"), -42000.0, 2)

    def test_the_return_per_year(self):
        self.assertEqual(investments.irr([-1000.0] + [0.0] * 11 + [1100.0]), 10.0)
        self.assertEqual(investments.irr([0.0, 0.0, -1000.0] + [0.0] * 23 + [1210.0]), 10.0)          # (from the first payment on)
        self.assertEqual(investments.irr([-1000.0] + [10.0] * 11 + [1010.0]), 12.68)                 # 1 % a month
        self.assertEqual(investments.irr([-1000.0] + [0.0] * 11 + [900.0]), -10.0)
        self.assertIsNone(investments.irr([-1000.0] + [0.0] * 10 + [1100.0]))                        # under a full year: not put on a year
        self.assertIsNone(investments.irr([-1000.0] + [0.0] * 11 + [-5.0]))                          # nothing came back
        self.assertIsNone(investments.irr([1000.0] + [0.0] * 12))                                    # nothing went in
        self.assertIsNone(investments.irr([]))


class Depreciation(unittest.TestCase):
    """A property's asset register (depreciation.py) against cases reckoned by hand, to the cent: the building's share of price and
    closing costs from the transfer, land never; the rate by the year of completion, a remaining life by appraisal; declining
    balance for new homes with its switch; closing costs paid later and production costs from their month; up to the month of
    the sale; inventory over ten years, low-value assets (800 € net) at once; maintenance spread (§ 82b) only for homes; the 15 %
    line within three years named, moved only when set; a booking split into kinds, VAT on assets aside when it comes back; the
    calculation's purchase where none is booked. All amounts made up."""
    DEP = __import__("depreciation")
    BRANCH = "Vermietung / Parkweg"

    def row(self, i, day, amount, below, text="", rate=0, deduct=False):
        from report import fold_text, purchase_kind
        path = self.BRANCH + " / " + below
        return {"id": i, "date": day, "amount": amount, "path": path, "rel": fold_text(below), "purchase": purchase_kind(path, self.BRANCH),
                "text": fold_text(text), "text_shown": text, "name": text.split(" · ")[0], "rate": rate, "deduct": deduct}

    def build(self, raw, rows, years=range(2020, 2031), calc=None, business=False):
        reg = self.DEP.build(self.DEP.settings(raw, strict=True), calc, rows, years, business)
        for b in reg["bookings"]:                                           # every booking's parts in the tax add up to it, to the cent
            self.assertEqual(round(sum(p[1] for p in reg["tax_parts"][b["id"]]) * 100), round(b["amount"] * 100), b)
        json.dumps(reg)
        return reg

    def afa(self, reg, part="building"):
        return {y: v[part] for y, v in reg["years"].items() if v[part]}

    def test_rate_by_completion(self):
        r = self.DEP.rate_for
        self.assertEqual([r(1900), r(1924), r(1925), r(1990), r(2022), r(2023), r(2026)],
                         [Fraction(5, 200), Fraction(5, 200), Fraction(2, 100), Fraction(2, 100), Fraction(2, 100), Fraction(3, 100), Fraction(3, 100)])

    def test_a_building_of_a_business_not_let_as_homes(self):
        """§ 7 Abs. 4 S. 1 Nr. 1 EStG: 3 % for a building of a business that serves no homes, its permit asked for after 31.03.1985."""
        r = self.DEP.rate_for
        self.assertEqual([r(y, True) for y in (1900, 1984, 1986, 2010, 2024)], [Fraction(5, 200), Fraction(2, 100), Fraction(3, 100), Fraction(3, 100), Fraction(3, 100)])
        rows = [self.row(1, "2024-01-03", -250000.0, "Kaufpreis")]
        for business, housing, want in ((True, False, 6000.0), (True, True, 4000.0), (False, False, 4000.0)):
            reg = self.build({"share": 80, "completed": 1990, "housing": housing}, rows, business=business)
            self.assertEqual(reg["years"]["2024"]["building"], want, (business, housing))

    def test_the_rest_of_the_price_paid_within_a_year(self):
        """Bought in November 2024 for 400,000, 75 % building: 300,000 paid then, 100,000 in February 2025 -- all of it from the
        transfer: 6,000 a year, two months of it in 2024. Paid only in December 2025 (over a year after): subsequent, from the start
        of 2025. The 15 % line is of all that was paid either way: 45,000."""
        rows = [self.row(1, "2024-11-04", -300000.0, "Kaufpreis"), self.row(2, "2025-02-10", -100000.0, "Kaufpreis"),
                self.row(3, "2025-05-10", -100.0, "Instandhaltung", "Maler")]
        raw = {"share": 75, "rate": 2}
        reg = self.build(raw, rows)
        self.assertEqual((reg["years"]["2024"]["building"], reg["years"]["2025"]["building"], reg["near"]["limit"]), (1000.0, 6000.0, 45000.0))
        rows[1] = self.row(2, "2025-12-10", -100000.0, "Kaufpreis")
        reg = self.build(raw, rows)
        self.assertEqual((reg["years"]["2024"]["building"], reg["years"]["2025"]["building"], reg["near"]["limit"]), (750.0, 6000.0, 45000.0))

    def test_purchase_split_and_notary(self):
        """400,000 price, 26,000 land transfer tax, a notary of 6,000 split 4,000 purchase / 2,000 land charge, land register 1,500,
        agent 14,280; 75 % building, completed 1990 (2 %), price paid in April 2024: building 445,780 x 75 % = 334,335.00, land
        111,445.00; 2024 nine months 5,015.03 (5,015.025), 2025 6,686.70. The land register is of no clear kind until confirmed."""
        rows = [self.row(1, "2024-04-02", -400000.0, "Kauf / Kaufpreis", "Verkäufer · Kaufpreis"),
                self.row(2, "2024-05-10", -26000.0, "Kauf / Grunderwerbsteuer", "Finanzamt · Grunderwerbsteuer"),
                self.row(3, "2024-04-20", -6000.0, "Kauf / Notar", "Notarin · Kaufvertrag und Grundschuld"),
                self.row(4, "2024-06-01", -1500.0, "Kauf / Grundbuch", "Amtsgericht · Eintragung"),
                self.row(5, "2024-04-15", -14280.0, "Kauf / Makler", "Makler · Provision")]
        raw = {"share": 75, "completed": 1990, "tx": {"3": {"parts": [{"kind": "acq", "amount": -4000}, {"kind": "expense", "amount": -2000}]}}}
        reg = self.build(raw, rows)
        self.assertEqual((reg["building"]["cost"], reg["land"], reg["building"]["rate"], reg["building"]["method"]), (334335.0, 111445.0, 2.0, "linear"))
        self.assertEqual((reg["settings"]["from"], reg["settings"]["from_by"], reg["settings"]["rate_by"]), ("2024-04", "paid", "completed"))
        self.assertEqual(self.afa(reg), {"2024": 5015.03, "2025": 6686.7, "2026": 6686.7, "2027": 6686.7, "2028": 6686.7, "2029": 6686.7, "2030": 6686.7})
        self.assertEqual(reg["years"]["2025"]["building_book"], 322633.27)
        self.assertEqual(reg["tax_parts"][3], [["acq", -4000.0, False], ["expense", -2000.0, False]])
        self.assertEqual({p["kind"] for b in reg["bookings"] if b["id"] != 3 for p in b["parts"]}, {"price", "acq"})
        self.assertEqual([(h["kind"], h["ids"]) for h in reg["hints"]], [("unclear", [4])])
        self.assertEqual(reg["open"], 1)
        raw["tx"]["4"] = {"ok": True}
        reg = self.build(raw, rows)
        self.assertEqual((reg["hints"], reg["open"], reg["building"]["cost"]), ([], 0, 334335.0))
        # split as 3,000 / 3,000: 1,000 less to the cost, 750 less building -- and a split that no longer adds up is named, not used
        raw["tx"]["3"]["parts"] = [{"kind": "acq", "amount": -3000}, {"kind": "expense", "amount": -3000}]
        self.assertEqual(self.build(raw, rows)["building"]["cost"], 333585.0)
        rows[2]["amount"] = -6500.0
        reg = self.build(raw, rows)
        self.assertEqual(([h["kind"] for h in reg["hints"]], reg["building"]["cost"]), (["mismatch"], 336210.0))     # (448,280 x 75 %: the notary all to the cost)

    def test_refund_beyond_what_is_left(self):
        """A refund larger than what is left of the building: no AfA below 0, a book value of 0 -- never less --, and the rest of
        it off what is paid later: in all, what was paid is written off. 100,000 in January 2020, half building, 2 %: 1,000 a year;
        48,000 back in 2023 (3,000 written off, 2,000 paid by then): nothing; 11,000 paid in 2025: 13,000 x 2 % = 260 a year, 9,740
        left at its end. A refund before its costs: 1,000 back in 2023, 11,000 paid in January 2024 -- 10,000 x 2 % = 200. Declining
        balance: 100,000 in January 2025 -- 5,000, 4,750; 95,000 back in 2027 (9,750 written off, 5,000 paid by then): nothing;
        14,750 paid in 2028: 10,000 left x 5 % = 500, then 475 -- or straight-line from 2028: 10,000 left x 3 % = 300."""
        rows = [self.row(1, "2020-01-10", -100000.0, "Kaufpreis"), self.row(2, "2023-05-02", 48000.0, "Modernisierung", "Baufirma · Gutschrift"),
                self.row(3, "2025-03-04", -11000.0, "Modernisierung", "Baufirma")]
        raw = {"share": 50, "rate": 2}
        reg = self.build(raw, rows, years=range(2020, 2075))
        got = self.afa(reg)
        self.assertEqual([got.get(str(y), 0.0) for y in range(2020, 2027)], [1000.0, 1000.0, 1000.0, 0.0, 0.0, 260.0, 260.0])
        self.assertEqual([reg["years"][str(y)]["building_book"] for y in range(2022, 2027)], [47000.0, 0.0, 0.0, 9740.0, 9480.0])
        self.assertEqual((reg["building"]["cost"], round(sum(got.values()), 2)), (13000.0, 13000.0))
        reg = self.build(raw, rows[:2])                                     # (nothing paid later: what is written off stays)
        self.assertEqual((sum(self.afa(reg).values()), reg["building"]["cost"], reg["years"]["2030"]["building_book"]), (3000.0, 2000.0, 0.0))
        reg = self.build(raw, [self.row(1, "2023-01-03", 1000.0, "Modernisierung", "Gutschrift"), self.row(2, "2024-01-05", -11000.0, "Modernisierung")])
        self.assertEqual((self.afa(reg)["2024"], reg["years"]["2023"]["building_book"], reg["years"]["2024"]["building_book"]), (200.0, 0.0, 9800.0))
        raw = {"share": 100, "housing": True, "degressive": True, "construction_start": "2024-03"}
        rows = [self.row(1, "2025-01-10", -100000.0, "Kaufpreis"), self.row(2, "2027-05-02", 95000.0, "Modernisierung", "Baufirma · Gutschrift"),
                self.row(3, "2028-03-04", -14750.0, "Modernisierung", "Baufirma")]
        reg = self.build(raw, rows)
        self.assertEqual(reg["building"]["method"], "degressive")
        self.assertEqual(self.afa(reg), {"2025": 5000.0, "2026": 4750.0, "2028": 500.0, "2029": 475.0, "2030": 451.25})
        self.assertEqual([reg["years"][str(y)]["building_book"] for y in range(2026, 2030)], [90250.0, 0.0, 9500.0, 9025.0])
        reg = self.build(dict(raw, linear_from=2028), rows)
        self.assertEqual([self.afa(reg).get(str(y), 0.0) for y in range(2025, 2030)], [5000.0, 4750.0, 0.0, 300.0, 300.0])

    def test_rate_life_and_rounding(self):
        """A building of 120,000 by hand (share 100 %), completed 2023 (3 %): 3,600.00 a year; with a remaining life of 33 years
        (appraisal) 1/33: 3,636.36, then 3,636.37 (7,272.727 rounded as a whole) -- and the sum is the cost, to the cent."""
        raw = {"share": 100, "completed": 2023, "from": "2023-01", "items": [{"kind": "price", "month": "2023-01", "amount": 120000}]}
        self.assertEqual(self.afa(self.build(raw, []))["2024"], 3600.0)
        raw["life"] = 33
        reg = self.build(raw, [], years=range(2023, 2060))
        got = self.afa(reg)
        self.assertEqual((got["2023"], got["2024"], reg["settings"]["rate_by"]), (3636.36, 3636.37, "life"))
        self.assertEqual(round(sum(got.values()), 2), 120000.0)
        self.assertEqual(max(int(y) for y in got), 2055)
        self.assertEqual(reg["years"]["2059"]["building_book"], 0.0)

    def test_declining_balance(self):
        """§ 7 Abs. 5a: a new home (construction begun 2024-03) of 500,000, 80 % building, from July 2025: 2025 400,000 x 5 % x 6/12
        = 10,000.00; 2026 390,000 x 5 % = 19,500.00; 2027 18,525.00; straight-line from 2028: 351,975 x 3 % = 10,559.25 a year.
        Not for others: begun 2023-09, or not a home -- refused when saved, named and straight-line when read."""
        raw = {"share": 80, "completed": 2025, "from": "2025-07", "housing": True, "degressive": True, "construction_start": "2024-03",
               "items": [{"kind": "price", "month": "2025-06", "amount": 500000}]}
        got = self.afa(self.build(raw, []))
        self.assertEqual([got[y] for y in ("2025", "2026", "2027")], [10000.0, 19500.0, 18525.0])
        raw["linear_from"] = 2028
        reg = self.build(raw, [])
        got = self.afa(reg)
        self.assertEqual([got[y] for y in ("2025", "2026", "2027", "2028", "2029")], [10000.0, 19500.0, 18525.0, 10559.25, 10559.25])
        self.assertEqual(reg["building"]["method"], "degressive")
        for bad in (dict(raw, construction_start="2023-09"), dict(raw, housing=False), dict(raw, construction_start="2029-10")):
            with self.assertRaises(ValueError) as e:
                self.DEP.settings(bad, strict=True)
            self.assertEqual(str(e.exception), "dep_err_degressive")
        reg = self.DEP.build(self.DEP.settings(dict(raw, housing=False)), None, [], range(2025, 2027))
        self.assertEqual((reg["building"]["method"], reg["years"]["2026"]["building"]), ("linear", 12000.0))

    def test_later_costs_and_sale(self):
        """300,000 paid January 2020, 70 % building (210,000, 2 %: 4,200 a year); a notary paid in March 2021: its 2,100 counts in
        2021 as if paid at its start (R 7.4 Abs. 9 S. 3 EStR: 2021 and 2022 4,242.00 each); sold June 2023 (the first incoming sale
        booking): six months, 2,121.00 -- then nothing."""
        rows = [self.row(1, "2020-01-15", -300000.0, "Kaufpreis"), self.row(2, "2021-03-02", -3000.0, "Kaufnebenkosten", "Notar"),
                self.row(3, "2023-06-30", 500000.0, "Verkauf", "Käufer · Kaufpreis")]
        reg = self.build({"share": 70, "rate": 2}, rows)
        self.assertEqual(self.afa(reg), {"2020": 4200.0, "2021": 4242.0, "2022": 4242.0, "2023": 2121.0})
        self.assertEqual([a["start"] for a in reg["building"]["additions"]], ["2020-01", "2021-01"])
        self.assertEqual((reg["settings"]["sold"], reg["settings"]["sold_by"], reg["land"]), ("2023-06", "booked", 90900.0))
        self.assertEqual([a["what"] for a in reg["building"]["additions"]], ["purchase", "later"])
        self.assertEqual(reg["tax_parts"][3], [["sale", 500000.0, False]])
        self.assertEqual(self.build({"share": 70, "rate": 2, "sold": "2022-12"}, rows)["years"]["2023"]["building"], 0.0)

    def test_inventory_low_value_and_spread(self):
        """A fitted kitchen of 11,900 (19 % VAT in it) in March 2024: ten years, 1,190.00 a year, 2024 ten months 991.67; 952 (800.00
        net) at once; 953 (800.84 net) over ten years: nine months 71.48 (71.475), then 95.30. Maintenance of 10,000 in May 2024 spread over three years (a home):
        3,333.33, 3,333.33, 3,333.34 -- sold in August 2025: the rest, 6,666.67, in 2025. Not a home: not spread."""
        rows = [self.row(1, "2024-01-10", -200000.0, "Kaufpreis"),
                self.row(2, "2024-03-05", -11900.0, "Einbauküche", "Küchenstudio", rate=19),
                self.row(3, "2024-04-05", -952.0, "Inventar", "Möbelhaus · Leuchten", rate=19),
                self.row(4, "2024-04-06", -953.0, "Inventar", "Möbelhaus · Regale", rate=19),
                self.row(5, "2024-05-20", -10000.0, "Instandhaltung", "Dachdecker")]
        raw = {"share": 80, "rate": 2, "housing": True, "tx": {"5": {"years": 3}}}
        reg = self.build(raw, rows)
        kinds = {a["id"]: (a["kind"], a["cost"], a["afa"].get("2024"), a["afa"].get("2025")) for a in reg["assets"]}
        self.assertEqual(kinds, {2: ("inventory", 11900.0, 991.67, 1190.0), 3: ("gwg", 952.0, 952.0, None), 4: ("inventory", 953.0, 71.48, 95.3)})
        self.assertEqual((reg["years"]["2024"]["gwg"], reg["years"]["2024"]["inventory"]), (952.0, 1063.15))
        self.assertEqual(reg["spread"][0]["parts"], {"2024": 3333.33, "2025": 3333.33, "2026": 3333.34})
        self.assertEqual(reg["tax_parts"][5], [["repair", -10000.0, True]])
        sold = self.build(dict(raw, sold="2025-08"), rows)
        self.assertEqual(sold["spread"][0]["parts"], {"2024": 3333.33, "2025": 6666.67})
        flat = self.build(dict(raw, housing=False), rows)
        self.assertEqual((flat["spread"], flat["tax_parts"][5]), ([], [["repair", -10000.0, False]]))

    def test_acquisition_related_repairs(self):
        """Price 250,000, 80 % building from January 2024: 200,000, 15 % = 30,000.00. Repairs net 15,000 (17,850 with 19 %) in June
        2024 and December 2026 are exactly the line -- nothing named; 100 more net in 2025 passes it: the three named (not the one of
        January 2027, after 36 months). Moved (near): production costs of the building, each counted from the start of its year
        (R 7.4 Abs. 9 S. 3 EStR), the hint gone."""
        rows = [self.row(1, "2024-01-03", -250000.0, "Kaufpreis"),
                self.row(2, "2024-06-10", -17850.0, "Instandhaltung", "Maler", rate=19),
                self.row(3, "2026-12-10", -17850.0, "Instandhaltung", "Fenster", rate=19),
                self.row(4, "2027-01-05", -17850.0, "Instandhaltung", "Dach", rate=19)]
        raw = {"share": 80, "rate": 2}
        reg = self.build(raw, rows)
        self.assertEqual((reg["near"]["limit"], reg["near"]["sum"], reg["near"]["until"], reg["near"]["exceeded"]), (30000.0, 30000.0, "2026-12", False))
        self.assertEqual(reg["hints"], [])
        rows.append(self.row(5, "2025-02-01", -119.0, "Instandhaltung", "Glaser", rate=19))
        reg = self.build(raw, rows)
        self.assertEqual((reg["near"]["sum"], reg["near"]["exceeded"], reg["near"]["ids"]), (30100.0, True, [2, 3, 5]))
        self.assertEqual([(h["kind"], h["ids"], h["sum"], h["limit"]) for h in reg["hints"]], [("near", [2, 3, 5], 30100.0, 30000.0)])
        raw["tx"] = {str(i): {"parts": [{"kind": "building", "amount": rows[k]["amount"]}], "near": True} for i, k in ((2, 1), (3, 2), (5, 4))}
        reg = self.build(raw, rows)
        self.assertEqual(reg["hints"], [])
        self.assertEqual([(a["start"], a["cost"], a["what"]) for a in reg["building"]["additions"]],
                         [("2024-01", 200000.0, "purchase"), ("2024-01", 17850.0, "near"), ("2025-01", 119.0, "near"), ("2026-01", 17850.0, "near")])
        # 2024: 4,000 + 17,850 x 2 % = 357.00 -> 4,357.00; 2025: + 119 x 2 % = 2.38 -> 4,359.38
        self.assertEqual((reg["years"]["2024"]["building"], reg["years"]["2025"]["building"]), (4357.0, 4359.38))

    def test_price_received_amounts_changed_and_choices(self):
        """A price received in the price's own category is the sale (as the investment reads it): 300,000 paid January 2020, 400,000
        received June 2023 -- six months of 2023 (2,100.00), then nothing, never a negative AfA; a refund alone never makes the
        building less than nothing. A split set for another amount (net 1,000 of 1,190) and the booking now 595: Kontor's reading
        (500 net, 95 VAT back), not the stale net. A small asset with its life set is written off over it (immediate write-off of
        an asset up to 800 € net is a choice): 952 over five years, nine months 142.80. Upkeep spread (§ 82b) but paid after the
        sale: all in its year; held by a business: never spread. Declining balance for a building bought after the year it was
        finished: straight-line, said. A number too large for a float: refused, not an error of the service."""
        D = self.DEP
        rows = [self.row(1, "2020-01-15", -300000.0, "Kauf / Kaufpreis", "Verkäufer"), self.row(2, "2023-06-30", 400000.0, "Kauf / Kaufpreis", "Käufer")]
        reg = self.build({"share": 70, "rate": 2}, rows)
        self.assertEqual(self.afa(reg), {"2020": 4200.0, "2021": 4200.0, "2022": 4200.0, "2023": 2100.0})
        self.assertEqual((reg["settings"]["sold"], reg["settings"]["sold_by"], reg["building"]["cost"], reg["land"]), ("2023-06", "booked", 210000.0, 90000.0))
        self.assertEqual((reg["tax_parts"][2], [b["default"] for b in reg["bookings"]]), ([["sale", 400000.0, False]], ["price", "sale"]))
        alone = self.build({"share": 80, "rate": 2}, [self.row(1, "2024-03-01", 5000.0, "Modernisierung", "Baufirma · Gutschrift")])
        self.assertTrue(all(v["building"] >= 0 and v["building_book"] >= 0 for v in alone["years"].values()))
        self.assertEqual((alone["building"]["cost"], self.afa(alone), self.afa(alone, "building_book")), (0.0, {}, {}))
        # a split set for 1,190 (net 1,000), the booking now 595
        rows = [self.row(1, "2024-01-03", -100000.0, "Kaufpreis"), self.row(2, "2024-03-01", -1190.0, "Modernisierung", "Baufirma", rate=19, deduct=True)]
        raw = {"share": 80, "rate": 2, "tx": {"2": {"parts": [{"kind": "building", "amount": -1190.0}], "net": 1000.0}}}
        self.assertEqual(self.build(raw, rows)["tax_parts"][2], [["building", -1000.0, False], ["vat", -190.0, False]])
        rows[1]["amount"] = -595.0
        reg = self.build(raw, rows)
        b = [x for x in reg["bookings"] if x["id"] == 2][0]
        self.assertEqual((b["mismatch"], b["net"], b["net_given"], reg["tax_parts"][2]), (True, 500.0, False, [["building", -500.0, False], ["vat", -95.0, False]]))
        # a small asset: at once, or over the life you set
        rows = [self.row(1, "2024-01-10", -200000.0, "Kaufpreis"), self.row(3, "2024-04-05", -952.0, "Inventar", "Möbelhaus", rate=19)]
        self.assertEqual([(a["kind"], a["afa"]) for a in self.build({"share": 80, "rate": 2}, rows)["assets"]], [("gwg", {"2024": 952.0})])
        a = self.build({"share": 80, "rate": 2, "tx": {"3": {"life": 5}}}, rows)["assets"][0]
        self.assertEqual((a["kind"], a["life"], a["afa"]["2024"], a["afa"]["2025"]), ("inventory", 5.0, 142.8, 190.4))
        # upkeep spread: paid after the sale -- all in its year; a business -- not spread
        rows = [self.row(1, "2020-01-10", -200000.0, "Kaufpreis"), self.row(5, "2024-03-20", -9000.0, "Instandhaltung", "Dachdecker")]
        raw = {"share": 80, "rate": 2, "housing": True, "tx": {"5": {"years": 3}}}
        self.assertEqual(self.build(dict(raw, sold="2022-06"), rows)["spread"][0]["parts"], {"2024": 9000.0})
        firm = self.build(raw, rows, business=True)
        self.assertEqual((firm["spread"], firm["tax_parts"][5], firm["settings"]["business"]), ([], [["repair", -9000.0, False]], True))
        # declining balance (§ 7 Abs. 5a): bought by the end of the year it was finished -- else straight-line, said
        dg = {"share": 80, "completed": 2024, "housing": True, "degressive": True, "construction_start": "2023-11"}
        self.assertEqual(self.build(dg, [self.row(1, "2024-12-02", -500000.0, "Kaufpreis")])["building"]["method"], "degressive")
        late = self.build(dg, [self.row(1, "2025-01-10", -500000.0, "Kaufpreis")])
        self.assertEqual((late["building"]["method"], [h["kind"] for h in late["hints"]]), ("linear", ["degressive_off"]))
        # a number too large for a float
        for bad in ({"share": 10 ** 400}, {"completed": 10 ** 400}):
            with self.assertRaises(ValueError):
                D.settings(bad, strict=True)
        with self.assertRaises(ValueError):
            D.override({"parts": [{"kind": "acq", "amount": 10 ** 400}]}, None)
        self.assertEqual(D.settings({"share": 10 ** 400, "rate": 2}), {"rate": 2.0, "items": [], "tx": {}})

    def test_the_tax_counts_each_register_once(self):
        """The tax and its registers (tax._registers): a property only planned (an active calculation, nothing booked) is shown on its
        page, never counted; one with no area and bookings in two areas: one register over both, its AfA counted once -- in the area
        that paid its price --, named; two properties whose categories end alike ("Wohnung 1"): each its own bookings by its whole
        branch, never the other's price twice; a refund of a fitted kitchen off its cost (11,900 - 1,190 = 10,710: eleven months of
        ten years, 981.75); a notary split -- its payment in the package's group where it counts (Anlage V), a price wholly aside
        in the purchase's. All made up."""
        import tax
        from i18n import tr
        V = "Vermietung\\"
        roles = {k: v[2] for k, v in ACCOUNTS.items()}
        calc = lambda price: [{"id": "k", "active": True, "inputs": {"name": "x", "purchase_price": price, "transfer_date": "2026-01-01", "rent": {"net_rent_month": 1000}}}]

        def run(txs, props):
            led = make_ledger(txs)
            config = core.merged_config({"balance": {"roles": roles}, "real_estate": props, "areas": LegalForms.areas("asset_partnership")})
            regs, got = {}, {}
            out = tax.build_tax(led, config, TODAY, core.bereiche_for(led, config), roles, registers=regs, collect=got)
            ents = {e["name"]: e["years"].get("2026", {}).get("properties_list", {}) for e in out["entities"]}
            return ents, regs, got
        # only planned
        ents, regs, _ = run([(1, "kk", date(2026, 2, 1), 900.0, {"cat": V + "Parkweg\\Miete"})],
                            [{"id": "i1", "name": "Kandidat", "area": "m", "category": V + "Kandidat", "calcs": calc(500000)}])
        self.assertNotIn("Kandidat", ents["Muster GbR"])
        self.assertEqual((regs["i1"]["counted"], [h["kind"] for h in regs["i1"]["hints"]]), (False, ["from_calc", "plan_only"]))
        # no area, bookings in two
        ents, regs, _ = run([(1, "kk", date(2026, 1, 10), -300000.0, {"cat": V + "Parkweg\\Kauf\\Kaufpreis"}),
                             (2, "giro", date(2026, 5, 1), -500.0, {"cat": V + "Parkweg\\Instandhaltung"}),
                             (3, "kk", date(2026, 2, 1), 1000.0, {"cat": V + "Parkweg\\Miete"})],
                            [{"id": "i1", "name": "Parkweg", "area": "", "category": V + "Parkweg", "depreciation": {"share": 70, "rate": 2}, "calcs": calc(300000)}])
        r = regs["i1"]
        self.assertEqual((sorted(b["id"] for b in r["bookings"]), r["owner"], r["building"]["cost"]), ([1, 2], "m", 210000.0))
        self.assertIn("areas", [h["kind"] for h in r["hints"]])
        self.assertEqual((ents["Muster GbR"]["Parkweg"]["depreciation"], ents["Muster GbR"]["Parkweg"]["depreciation_source"]), (4200.0, "register"))
        self.assertEqual((ents["Privat"]["Parkweg"]["depreciation"], ents["Privat"]["Parkweg"]["kinds"]), (0.0, {"Instandhaltung": -500.0}))
        # two categories ending alike
        ents, regs, _ = run([(1, "kk", date(2026, 1, 5), -400000.0, {"cat": V + "Berlin\\Wohnung 1\\Kaufpreis"}),
                             (2, "kk", date(2026, 1, 6), -200000.0, {"cat": V + "Hamburg\\Wohnung 1\\Kaufpreis"})],
                            [{"id": "a", "name": "Berlin", "area": "m", "category": V + "Berlin\\Wohnung 1", "depreciation": {"share": 50, "rate": 2}},
                             {"id": "b", "name": "Hamburg", "area": "m", "category": V + "Hamburg\\Wohnung 1", "depreciation": {"share": 50, "rate": 2}, "calcs": calc(250000)}])
        self.assertEqual({k: ([b["id"] for b in r["bookings"]], r["building"]["cost"]) for k, r in regs.items()}, {"a": ([1], 200000.0), "b": ([2], 100000.0)})
        self.assertEqual(ents["Muster GbR"]["Wohnung 1"]["depreciation"], 6000.0)
        # a refund of the kitchen; a notary split -- the package's groups
        ents, regs, got = run([(1, "kk", date(2026, 1, 5), -100000.0, {"cat": V + "Parkweg\\Kauf\\Kaufpreis"}),
                               (2, "kk", date(2026, 2, 1), -11900.0, {"cat": V + "Parkweg\\Einbauküche"}),
                               (3, "kk", date(2026, 3, 1), 1190.0, {"cat": V + "Parkweg\\Einbauküche"}),
                               (4, "kk", date(2026, 1, 12), -1000.0, {"cat": V + "Parkweg\\Kauf\\Notar"})],
                              [{"id": "i1", "name": "Parkweg", "area": "m", "category": V + "Parkweg",
                                "depreciation": {"share": 80, "rate": 2, "tx": {"4": {"parts": [{"kind": "acq", "amount": -600}, {"kind": "expense", "amount": -400}]}}}}])
        kitchen = regs["i1"]["assets"][0]
        self.assertEqual((kitchen["cost"], kitchen["afa"]["2026"], regs["i1"]["tax_parts"][3]), (10710.0, 981.75, [["inventory", 1190.0, False]]))
        o = ents["Muster GbR"]["Parkweg"]
        self.assertEqual((o["depreciation"], o["kinds"]), (round(80480 * 0.02 + 981.75, 2), {tr("dep_tax_sofort") % "Notar": -400.0}))
        groups = {t.id: pos for t, what, path, pos, counts in got[("m", 2026)]}
        self.assertEqual((groups[1], groups[2], groups[3], groups[4]), (tr("tax_pos_anschaffung"),) * 3 + ("Anlage V (Vermietung)",))

    def test_the_register_takes_a_payments_own_vat(self):
        """Where the area files a VAT return, the register takes the VAT of a payment as the return counts it: its own (chosen in
        its side panel) before its category's -- a fitted kitchen of 11,900 with 19 % proposed: 10,000 (the input tax comes back);
        the same payment "ohne Umsatzsteuer" (a small business's invoice): 11,900, nothing comes back; a plot bought with the
        option (§ 13b): what was paid, the tax owed on it is deducted again. Without a return: always as paid. All made up."""
        import tax
        V = "Vermietung\\"
        roles = {k: v[2] for k, v in ACCOUNTS.items()}

        def cost(own, files=True):
            led = make_ledger([(1, "kk", date(2026, 1, 5), -100000.0, {"cat": V + "Parkweg\\Kauf\\Kaufpreis"}),
                               (2, "kk", date(2026, 2, 1), -11900.0, {"cat": V + "Parkweg\\Einbauküche"})])
            config = core.merged_config({"balance": {"roles": roles}, "areas": LegalForms.areas("asset_partnership"),
                                         "tax": dict({"vat": {"m": {"mode": "monthly"}}} if files else {}, vat_of=own),
                                         "real_estate": [{"id": "i1", "name": "Parkweg", "area": "m", "category": V + "Parkweg",
                                                          "depreciation": {"share": 80, "rate": 2}}]})
            regs = {}
            tax.build_tax(led, config, TODAY, core.bereiche_for(led, config), roles, registers=regs)
            return [a["cost"] for a in regs["i1"]["assets"]]
        self.assertEqual(cost({}), [10000.0])
        self.assertEqual(cost({"2": "none"}), [11900.0])
        self.assertEqual(cost({"2": "in:7"}), [11121.5])
        self.assertEqual(cost({"2": "in:13b"}), [11900.0])
        self.assertEqual(cost({"2": "17"}), [10000.0])          # (a correction: its category's rate)
        self.assertEqual(cost({}, files=False), [11900.0])
        self.assertEqual(cost({"2": "in:19"}, files=False), [11900.0])

    def test_input_tax_back(self):
        """Where the input tax comes back (the area files VAT, 19 % chosen): building work of 119,000 is 100,000 of cost counted from
        the start of its year (2024: 4,000 + 2,000), 19,000 deductible at once; without: 119,000."""
        rows = [self.row(1, "2024-01-03", -250000.0, "Kaufpreis"), self.row(2, "2024-07-01", -119000.0, "Modernisierung", "Baufirma", rate=19, deduct=True)]
        reg = self.build({"share": 80, "rate": 2}, rows)
        self.assertEqual(reg["tax_parts"][2], [["building", -100000.0, False], ["vat", -19000.0, False]])
        self.assertEqual((reg["building"]["cost"], reg["years"]["2024"]["building"]), (300000.0, 4000.0 + 2000.0))
        rows[1]["deduct"] = False
        self.assertEqual(self.build({"share": 80, "rate": 2}, rows)["building"]["cost"], 319000.0)

    def test_from_the_calculation(self):
        """Nothing of the purchase booked: price and closing costs of the active calculation from its transfer (300,000 + 30,000, 70 %:
        231,000 at 2 %, 4,620.00 a year), said; a price booked that is not the calculation's: both named."""
        calc = {"price": 300000.0, "acq": 30000.0, "share": 70.0, "percent": 2.0, "life": None, "from": "2024-01", "housing": False, "basis": 231000.0}
        reg = self.build({}, [], calc=calc)
        self.assertEqual((reg["building"]["cost"], reg["years"]["2025"]["building"], [h["kind"] for h in reg["hints"]], reg["open"]),
                         (231000.0, 4620.0, ["from_calc"], 0))
        self.assertEqual((reg["settings"]["share_by"], reg["settings"]["rate_by"], reg["settings"]["from_by"]), ("calc", "calc", "calc"))
        reg = self.build({}, [self.row(1, "2024-01-03", -100000.0, "Kaufpreis")], calc=calc)
        self.assertEqual([(h["kind"], h["register"], h["calc"]) for h in reg["hints"]], [("calc_diff", 70000.0, 231000.0)])

    def test_wrong_values_are_refused(self):
        S, O, I = self.DEP.settings, self.DEP.override, self.DEP.item
        for raw, code in (({"share": 101}, "dep_err_share"), ({"completed": "neunzehn"}, "dep_err_completed"), ({"rate": 0}, "dep_err_rate"),
                          ({"life": 0.5}, "dep_err_life"), ({"from": "2024-13"}, "dep_err_month"), ({"from": "2024-05", "sold": "2024-04"}, "dep_err_sold"),
                          ({"items": [{"kind": "repair", "month": "2024-01", "amount": 5}]}, "dep_err_item"), ({"tx": {"7": {"parts": []}}}, "dep_err_parts")):
            with self.subTest(raw=raw), self.assertRaises(ValueError) as e:
                S(raw, strict=True)
            self.assertEqual(str(e.exception), code)
            self.assertIsInstance(S(raw), dict)                               # read: left out, never an error
        for raw, amount, code in (({"parts": [{"kind": "acq", "amount": -50}, {"kind": "expense", "amount": -40}]}, -100.0, "dep_err_sum"),
                                  ({"parts": [{"kind": "acq", "amount": -150}, {"kind": "expense", "amount": 50}]}, -100.0, "dep_err_sum"),
                                  ({"parts": [{"kind": "acq", "amount": -100}] * 7}, None, "dep_err_parts"),
                                  ({"parts": [{"kind": "kitchen", "amount": -100}]}, -100.0, "dep_err_parts"),
                                  ({"net": 101}, -100.0, "dep_err_net"), ({"years": 6}, -100.0, "dep_err_years"), ({"years": 2.5}, -100.0, "dep_err_years"),
                                  ("60 %", -100.0, "dep_err_parts")):
            with self.subTest(raw=raw), self.assertRaises(ValueError) as e:
                O(raw, amount)
            self.assertEqual(str(e.exception), code)
        self.assertEqual(O({"parts": [{"kind": "acq", "amount": -60.004}, {"kind": "expense", "amount": -39.996}], "net": 84.03, "ok": "ja"}, -100.0),
                         {"parts": [{"kind": "acq", "amount": -60.0}, {"kind": "expense", "amount": -40.0}], "net": 84.03})
        with self.assertRaises(ValueError):
            I({"kind": "price", "month": "2024-01", "amount": 0})

    def test_random_depreciation(self):
        """Random registers (purchase booked or by hand or from a calculation, closing costs, production costs, repairs, kitchens,
        small items, sales; random splits, rates, lives, transfers, homes, declining balance, spreads, the 15 % line moved or not):
        every booking's parts in the tax add up to it; the building is the sum of its additions, land and building the share of
        price and closing costs to the cent; no AfA below zero, none before the transfer or after the sale; written off in full
        when nothing is sold and the years reach far enough -- building, inventory and spread upkeep each to the cent (a refund
        beyond what is left takes nothing back); built twice the same; an override sent at random either refused with its code or
        one that adds up. And registers of building work and refunds of any size in any order (random_refunds)."""
        for seed in F.fuzz_seeds("Abschreibung"):
            with self.subTest(seed=seed), F.case(seed):
                self.random_register(random.Random(seed))
                self.random_refunds(random.Random(seed * 31 + 5))

    def random_refunds(self, rnd):
        """Building work paid and refunded at random -- refunds before their costs, larger than what is left --, linear, declining,
        with a switch: each year's book value is what was paid by then less what is written off, never below 0; nothing is
        written off in a year in which no more is paid by its end than was written off before it; in all, what was paid -- or what
        was written off before the last refund, where that is more."""
        y0, rows, paid = rnd.randint(2015, 2026), [], defaultdict(int)
        for i in range(rnd.randint(1, 8)):
            c = round(rnd.choice([rnd.uniform(1, 500), rnd.uniform(500, 200000)]), 2) * rnd.choice([-1, -1, 1])
            y = y0 + rnd.choice([0, rnd.randint(0, 12), rnd.randint(0, 40)])
            rows.append(self.row(i + 1, "%04d-%02d-%02d" % (y, rnd.randint(1, 12), rnd.randint(1, 28)), c, "Modernisierung", "Baufirma"))
            paid[y] -= round(c * 100)
        raw = rnd.choice([{"rate": round(rnd.uniform(1, 10), 2)}, {"life": rnd.randint(10, 60)}, {"housing": True, "degressive": True, "construction_start": "2024-06"}])
        if raw.get("degressive") and rnd.random() < 0.6:
            raw["linear_from"] = y0 + rnd.randint(1, 30)
        if rnd.random() < 0.5:                           # (from the transfer: work paid before it counts from then on)
            raw["from"] = "%04d-%02d" % (y0, rnd.randint(1, 12))
        reg = self.DEP.build(self.DEP.settings(raw), None, rows, range(y0, y0 + 200))
        so_far = written = 0
        for y in range(y0, y0 + 200):
            v = reg["years"].get(str(y))
            so_far += paid[y]
            if v is None:                                # (before the first asset)
                self.assertEqual((so_far, written), (0, 0), y)
                continue
            a = round(v["building"] * 100)
            self.assertGreaterEqual(a, 0, (y, v))
            if so_far <= written:
                self.assertEqual(a, 0, (y, v))
            written += a
            self.assertEqual(round(v["building_book"] * 100), max(so_far - written, 0), (y, v))
        self.assertEqual(round(reg["building"]["cost"] * 100), max(so_far, 0))
        if "linear_from" in raw or not raw.get("degressive"):
            self.written_off(reg["building"], {int(y): v for y, v in reg["years"].items()})

    def written_off(self, bld, afa):
        """In all what was paid is written off -- where a refund went beyond what was left, what was written off by then (it takes
        nothing back): more than was paid only then, and nothing after it."""
        total, cost = round(sum(v["building"] for v in afa.values()) * 100), round(bld["cost"] * 100)
        if total != cost:
            back = [int(a["start"][:4]) for a in bld["additions"] if a["cost"] < 0]
            self.assertTrue(back and total > cost, (total, cost, back))
            self.assertEqual(total, round(sum(v["building"] for y, v in afa.items() if y <= max(back)) * 100))
        self.assertEqual(afa[max(afa)]["building_book"], 0.0)

    def random_register(self, rnd):
        D = self.DEP
        y0 = rnd.randint(2015, 2026)
        mon = lambda y, m: "%04d-%02d" % (y, m)
        start_m = rnd.randint(1, 12)
        rows, i = [], 0

        def add(below, amount, y, m, text="", rate=0, deduct=False):
            nonlocal i
            i += 1
            rows.append(self.row(i, "%s-%02d" % (mon(y, m), rnd.randint(1, 28)), amount, below, text, rate, deduct))
            return rows[-1]
        vat = rnd.random() < 0.3
        price = round(rnd.uniform(50000, 2000000), rnd.choice([0, 2]))
        how = rnd.choice(["booked", "booked", "hand", "calc"])
        if how == "booked":
            for _ in range(rnd.randint(1, 3)):
                add(rnd.choice(["Kaufpreis", "Kauf / Kaufpreis"]), -round(price / rnd.randint(1, 3), 2), y0, start_m)
        for _ in range(rnd.randint(0, 4)):
            add(rnd.choice(["Kaufnebenkosten", "Kauf / Grunderwerbsteuer", "Kauf / Notar", "Kauf / Grundbuch", "Kauf / Makler"]),
                -round(rnd.uniform(100, 60000), 2), y0 + rnd.choice([0, 0, 0, 1]), rnd.randint(1, 12))
        for _ in range(rnd.randint(0, 6)):
            below, rate = rnd.choice([("Instandhaltung", 19), ("Sanierung", 19), ("Modernisierung", 19), ("Einbauküche", 19), ("Inventar", 19),
                                      ("Hausgeld", 0), ("", 0), ("Reparatur", 7)])
            add(below, -round(rnd.choice([rnd.uniform(10, 1200), rnd.uniform(1000, 150000)]), 2), y0 + rnd.randint(0, 6), rnd.randint(1, 12),
                "Firma " + below, rate, vat and rate > 0)
        sold = rnd.random() < 0.25
        if sold:                                         # (in a sale's category, or a price received in the price's own)
            add(rnd.choice(["Verkauf", "Verkauf", "Kaufpreis", "Kauf / Kaufpreis"]), round(price * rnd.uniform(0.8, 1.6), 2), y0 + rnd.randint(1, 12), rnd.randint(1, 12), "Käufer")
        for c in [r for r in rows if r["amount"] < 0 and r["rel"] in ("instandhaltung", "einbaukueche", "modernisierung", "inventar")]:
            if rnd.random() < 0.25:                      # a refund of part of it (upkeep, an asset, building work), in the same or a later month
                y, m = int(c["date"][:4]), int(c["date"][5:7]) + rnd.randint(0, 24)
                add(c["path"].split(" / ")[-1], round(-c["amount"] * rnd.uniform(0.01, 0.1), 2), y + (m - 1) // 12, (m - 1) % 12 + 1, "Gutschrift", c["rate"], c["deduct"])
        raw = {}
        if rnd.random() < 0.85:
            raw["share"] = rnd.choice([rnd.randint(1, 100), round(rnd.uniform(10, 95), 2)])
        r = rnd.random()
        if r < 0.3:
            raw["completed"] = rnd.randint(1880, 2026)
        elif r < 0.45:
            raw["rate"] = round(rnd.uniform(1, 10), 2)
        elif r < 0.55:
            raw["life"] = rnd.randint(10, 60)
        if rnd.random() < 0.5:
            raw["from"] = mon(y0, start_m)
        if rnd.random() < 0.4:
            raw["housing"] = rnd.random() < 0.7
        if raw.get("housing") and rnd.random() < 0.4:
            raw.update(degressive=True, construction_start=mon(rnd.randint(2023, 2029), rnd.randint(1, 12)))
            if not "2023-10" <= raw["construction_start"] <= "2029-09":
                raw["construction_start"] = "2024-06"
            if rnd.random() < 0.5:
                raw["linear_from"] = y0 + rnd.randint(1, 15)
        if how == "hand":
            raw["items"] = [{"kind": "price", "month": mon(y0, start_m), "amount": price}]
        if rnd.random() < 0.3:
            raw.setdefault("items", []).append({"kind": rnd.choice(["inventory", "building", "acq", "land"]), "month": mon(y0 + rnd.randint(0, 3), rnd.randint(1, 12)),
                                                "amount": round(rnd.uniform(100, 40000), 2)})
        raw["tx"] = {}
        for b in rows:
            if rnd.random() < 0.3 and b["amount"] < 0:
                total = abs(round(b["amount"] * 100))
                n = rnd.randint(1, 3) if total > 3 else 1
                cuts = sorted(rnd.sample(range(1, total), n - 1))
                pieces = [hi - lo for lo, hi in zip([0] + cuts, cuts + [total])]
                ov = {"parts": [{"kind": rnd.choice(D.KINDS[:-1]), "amount": -c / 100} for c in pieces]}
                if rnd.random() < 0.3:
                    ov["net"] = round(abs(b["amount"]) * rnd.uniform(0.5, 1), 2)
                if rnd.random() < 0.3 and raw.get("housing") and any(p["kind"] == "repair" for p in ov["parts"]):
                    ov["years"] = rnd.randint(2, 5)
                raw["tx"][str(b["id"])] = D.override(ov, b["amount"])
            elif rnd.random() < 0.1:
                raw["tx"][str(b["id"])] = {"ok": True}
            elif rnd.random() < 0.3 and b["amount"] < 0 and "instand" in b["rel"]:      # moved past the 15 % line
                raw["tx"][str(b["id"])] = {"parts": [{"kind": "building", "amount": b["amount"]}], "near": True}
            elif rnd.random() < 0.08 and b["amount"] < 0:                             # set for another amount: named, not used
                raw["tx"][str(b["id"])] = D.override({"parts": [{"kind": "acq", "amount": round(b["amount"] * 1.1 - 1, 2)}]}, None)
            # anything sent: refused with its code, or one that adds up
            junk = rnd.choice([{"parts": [{"kind": "acq", "amount": b["amount"] * rnd.uniform(0, 2)}]}, {"net": rnd.uniform(-10, abs(b["amount"]) * 2)},
                               {"years": rnd.randint(0, 8)}, {"parts": "x"}, {"life": rnd.uniform(0, 120)}])
            try:
                got = D.override(junk, b["amount"])
                if "parts" in got:
                    self.assertEqual(sum(round(p["amount"] * 100) for p in got["parts"]), round(b["amount"] * 100))
            except ValueError as e:
                self.assertTrue(str(e).startswith("dep_err_"), e)
        calc = None
        if how == "calc" or rnd.random() < 0.3:
            calc = {"price": price, "acq": round(price * rnd.uniform(0, 0.12), 2), "share": float(rnd.randint(10, 95)), "percent": rnd.choice([2.0, 2.5, 3.0]),
                    "life": None, "from": mon(y0, start_m), "housing": rnd.random() < 0.5, "basis": 0.0}
        try:
            s = D.settings(raw, strict=True)
        except ValueError as e:
            self.assertTrue(str(e).startswith("dep_err_"), e)
            s = D.settings(raw)
        far = range(y0, y0 + 150)                        # (until all is written off: up to 15 years declining, then 100 at 1 %, later costs from their own year)
        business = rnd.random() < 0.2                    # (held by a company: no upkeep spread, § 82b EStDV)
        reg = D.build(s, calc, rows, far, business)
        self.assertEqual(reg, D.build(D.settings(raw), calc, copy.deepcopy(rows), far, business))
        if business:
            self.assertEqual((reg["spread"], [p for ps in reg["tax_parts"].values() for p in ps if p[2]]), ([], []))
        rel = {r["id"]: r["rel"] for r in rows}
        for b in reg["bookings"]:                        # a price received is the sale
            if b["amount"] > 0 and "kaufpreis" in rel[b["id"]]:
                self.assertEqual(b["default"], "sale")
        json.dumps(reg)
        for b in reg["bookings"]:
            self.assertEqual(sum(round(p[1] * 100) for p in reg["tax_parts"][b["id"]]), round(b["amount"] * 100), b)
            if b["mismatch"]:
                self.assertEqual(b["parts"], [{"kind": b["default"], "amount": b["amount"]}])
        self.assertEqual(sorted(i for h in reg["hints"] if h["kind"] == "mismatch" for i in h["ids"]), sorted(b["id"] for b in reg["bookings"] if b["mismatch"]))
        near = reg["near"]
        self.assertEqual(any(h["kind"] == "near" for h in reg["hints"]), bool(near and near["exceeded"] and near["ids"]))
        if near:
            self.assertEqual(near["limit"], round(near["limit"], 2))
            self.assertTrue(all(any(p["kind"] == "repair" for p in b["parts"]) for b in reg["bookings"] if b["id"] in near["ids"]))
        self.assertEqual(reg["open"], sum(1 for h in reg["hints"] if h["level"] == "warn"))
        bld = reg["building"]
        self.assertEqual(max(round(sum(a["cost"] for a in bld["additions"]) * 100), 0), round(bld["cost"] * 100))
        afa = {int(y): v for y, v in reg["years"].items()}
        for y, v in afa.items():
            for k in ("building", "inventory", "gwg", "afa", "spread", "building_book", "inventory_book"):
                self.assertGreaterEqual(v[k], 0, (y, k, v))
            self.assertEqual(round(v["afa"] * 100), round((v["building"] + v["inventory"] + v["gwg"]) * 100))
        st = reg["settings"]
        first = min([D.month(a["start"]) for a in bld["additions"]] or [None]) if bld["additions"] else None
        if first is not None:
            self.assertEqual(sum(v["building"] for y, v in afa.items() if y < first // 12), 0)
        lasting = bld["method"] == "linear" or "linear_from" in s       # (declining without a switch never reaches zero)
        if st["sold"]:
            last = int(st["sold"][:4])
            self.assertEqual(sum(v["afa"] for y, v in afa.items() if y > last), 0, st["sold"])
            for sp in reg["spread"]:                     # (upkeep spread: up to the sale; paid after it, all in its year)
                ys = sorted(int(y) for y in sp["parts"])
                self.assertTrue(ys[-1] <= last or (len(ys) == 1 and ys[0] > last), sp)
        else:
            if bld["additions"] and lasting:
                self.written_off(bld, afa)
            for a in reg["assets"]:
                self.assertEqual(round(sum(a["afa"].values()) * 100), round(a["cost"] * 100), a)
        for sp in reg["spread"]:
            self.assertEqual(round(sum(sp["parts"].values()) * 100), round(sp["cost"] * 100), sp)
        # land and building: the share of price and closing costs (by booking, by hand or from the calculation) to the cent
        share = st["share"]
        pool = sum(p[1] for b in reg["bookings"] for p in ([(q["kind"], q["amount"]) for q in b["parts"]]) if p[0] in ("price", "acq"))
        if share is not None and not any(r["deduct"] for r in rows):
            hand = sum(it["amount"] for it in s["items"] if it["kind"] in ("price", "acq"))
            calc_part = 0.0
            if any(h["kind"] == "from_calc" for h in reg["hints"]):
                calc_part = calc["price"] + (calc["acq"] if not any(p["kind"] == "acq" for b in reg["bookings"] for p in b["parts"]) and not any(it["kind"] == "acq" for it in s["items"]) else 0)
            land_hand = sum(it["amount"] for it in s["items"] if it["kind"] == "land") + sum(-p["amount"] for b in reg["bookings"] for p in b["parts"] if p["kind"] == "land")
            shared = [a["cost"] for a in bld["additions"] if a["what"] in ("purchase", "later")]
            if not st["sold"]:
                self.assertEqual(round((reg["land"] - land_hand + sum(shared)) * 100), round((-pool + hand + calc_part) * 100))


class ServiceCharges(unittest.TestCase):
    """A property's service charge statement (service_charges.py) against cases reckoned by hand, to the cent: costs of the
    categories by the day paid and by hand, kinds of § 2 BetrKV (management and upkeep only for business tenants), keys by area,
    units and persons for the days a lease ran (empty space stays with the owner), by consumption with a fixed share by area,
    direct amounts; net for a tenant with VAT plus its VAT; advances due and paid (a part payment pays the advance first), the
    balance; § 35a for homes; the new advance (a month's share up to the whole euro); the deadline. All amounts made up."""
    SC = __import__("service_charges")
    LZ = __import__("leases")

    def lease(self, lid, start, area, kind="housing", rents=None, **more):
        raw = {"id": lid, "tenant": "Mieter " + lid.upper(), "start": start, "units": [{"name": "Einheit " + lid, "kind": kind, "area_sqm": area}],
               "rents": rents or [{"from": start, "net": 700, "utilities": 150}]}
        raw.update(more)
        return self.LZ.normalized(raw)

    def statement(self, raw, key, lzs, rows=(), paid=None, made=None, today=date(2027, 2, 1), vat_on=True):
        st = self.SC.statement(self.SC.settings(raw), key, lzs, list(rows), paid or {}, made or {}, today, vat_on)
        json.dumps(st)
        self.assertEqual(st, self.SC.statement(self.SC.settings(raw), key, lzs, list(rows), paid or {}, made or {}, today, vat_on))
        self.reconciles(st)
        return st

    def reconciles(self, st):
        """Every cost is borne in full: the owner's part and the tenants' gross shares add up to it, to the cent; each lease's
        costs are its lines, its total the costs and their VAT, its balance the total less what it paid."""
        for it in st["items"]:
            if not it["kind"]:
                continue
            got = [ln for lz in st["leases"] for ln in lz["lines"] if ln["item"] == it["id"]]
            self.assertEqual(round((it["owner"] + sum(ln["gross"] for ln in got)) * 100), round(it["gross"] * 100), it)
        for lz in st["leases"]:
            self.assertEqual(round(sum(ln["amount"] for ln in lz["lines"]) * 100), round(lz["costs"] * 100))
            self.assertEqual(round(lz["total"] * 100), round((lz["costs"] + lz["vat"]) * 100))
            if lz["housing"]:
                self.assertFalse([ln for ln in lz["lines"] if ln["kind"] in self.SC.COMMERCIAL_ONLY])
            if lz["prepaid"] is not None:
                self.assertEqual(round(lz["balance"] * 100), round((lz["total"] - lz["prepaid"]) * 100))
                self.assertEqual(round(lz["balance_vat"] * 100), round((lz["vat"] - lz["prepaid_vat"]) * 100))
            if lz["taxable"]:                                 # (the VAT exact: half a cent up, never a float's error)
                q = Fraction(str(lz["costs"])) * Fraction(str(lz["rate"])) / 100
                self.assertEqual(Fraction(str(lz["vat"])), Fraction(int(abs(q) * 100 + Fraction(1, 2)), 100) * (1 if q >= 0 else -1))
        for it in st["items"]:                                # tenants together never bear more than a cost, unless said
            if it["kind"] and it["gross"] >= 0 and it["id"] not in st["over"]:
                self.assertGreaterEqual(it["owner"], -0.01, it)
            elif it["kind"] and it["id"] not in st["over"]:   # (nor get more back than a refund)
                self.assertLessEqual(it["owner"], 0.01, it)

    def test_two_leases_empty_space_vat_direct_and_management(self):
        """A home (80 m², all year, advances 150 + 80) and a shop (120 m² from April: 275 of 365 days, with VAT, advance 200) in a
        building of 200 m² -- 40 m² empty all year, the shop's space until April. Grundsteuer 1,200 and insurance 900 from the
        bookings, water 730 with 7 % VAT; heating 2,400 (19 %) from the meter reading, 1,300 and 800 directly; management 600 (19 %)
        only for the shop. Home: 480.00 + 360.00 + 292.00 + 1,300.00 = 2,432.00 against 12 x 230 = 2,760.00: refund 328.00. Shop
        (net: input tax deducted): 542.47 + 406.85 + 308.41 + 672.27 + 227.93 = 2,157.93, VAT 410.01, 2,567.94 against
        9 x 238 = 2,142.00: owed 425.94. The owner bears 1,047.45."""
        a = self.lease("a", "2025-01", 80, rents=[{"from": "2025-01", "net": 700, "utilities": 150, "heating": 80}])
        b = self.lease("b", "2026-04", 120, "commercial", rents=[{"from": "2026-04", "net": 1500, "utilities": 200}], vat="taxable", vat_rate=19)
        rows = [{"id": 1, "date": "2026-02-15", "amount": -1200, "path": "V / Haus / Grundsteuer", "rel": "grundsteuer", "rate": 0},
                {"id": 2, "date": "2026-05-15", "amount": -730, "path": "V / Haus / Wasser", "rel": "wasser", "rate": 7},
                {"id": 3, "date": "2026-06-15", "amount": -900, "path": "V / Haus / Versicherung", "rel": "versicherung", "rate": 0},
                {"id": 4, "date": "2026-06-15", "amount": 5000, "path": "V / Haus / Miete", "rel": "miete", "rate": 0},
                {"id": 5, "date": "2025-12-30", "amount": -999, "path": "V / Haus / Grundsteuer", "rel": "grundsteuer", "rate": 0},   # (paid before)
                {"id": 6, "date": "2027-01-02", "amount": -999, "path": "V / Haus / Versicherung", "rel": "versicherung", "rate": 0}]  # (and after)
        raw = {"area": 200, "cats": {p: {"kind": k, "key": "area"} for p, k in [("V / Haus / Grundsteuer", "1"), ("V / Haus / Wasser", "2"),
                                                                                 ("V / Haus / Versicherung", "13")]},
               "periods": {"2026-01": {"items": [{"id": "h1", "name": "Heizung", "kind": "4", "amount": 2400, "rate": 19, "key": "direct"},
                                                  {"id": "h2", "name": "Verwaltung", "kind": "admin", "amount": 600, "rate": 19, "key": "area"}],
                                       "values": {"h1": {"a": 1300, "b": 800}}}}}
        paid = {"a": {"2026-%02d" % m: 930 for m in range(1, 13)}, "b": {"2026-%02d" % m: 2023 for m in range(4, 13)}}
        st = self.statement(raw, "2026-01", [a, b], rows, paid)
        self.assertEqual(([it["id"] for it in st["items"]], st["costs"], st["owner"], st["blocked"]),
                         (["c:V / Haus / Grundsteuer", "c:V / Haus / Versicherung", "c:V / Haus / Wasser", "h1", "h2"], 5830.0, 1047.45, False))
        self.assertEqual([it["owner"] for it in st["items"]], [177.53, 133.15, 108.0, 300.0, 328.77])
        la, lb = st["leases"]
        self.assertEqual([ln["amount"] for ln in la["lines"]], [480.0, 360.0, 292.0, 1300.0])
        self.assertEqual((la["costs"], la["vat"], la["advances_due"], la["advances_paid"], la["balance"], la["days"]), (2432.0, 0.0, 2760.0, 2760.0, -328.0, 365))
        self.assertEqual([(ln["total"], ln["amount"]) for ln in lb["lines"]],
                         [(1200.0, 542.47), (900.0, 406.85), (682.24, 308.41), (2016.81, 672.27), (504.2, 227.93)])
        self.assertEqual((lb["costs"], lb["vat"], lb["total"], lb["advances_due"], lb["balance"], lb["days"], lb["from"]),
                         (2157.93, 410.01, 2567.94, 2142.0, 425.94, 275, "2026-04"))
        # the new advance from the month after this one: the home's 1,132 / 12 = 94.33 -> 95 and heating 1,300 / 12 = 108.33 -> 109;
        # the shop (no heating advance of its own: all in one) 2,157.93 / 9 = 239.77 -> 240 net
        self.assertEqual(la["proposal"], {"from": "2027-03", "utilities": 95.0, "heating": 109.0, "now_utilities": 150.0, "now_heating": 80.0, "changes": True})
        self.assertEqual((lb["proposal"]["utilities"], lb["proposal"]["heating"]), (240.0, 0.0))
        self.assertEqual([h["kind"] for h in st["hints"]], ["commercial_only", "due"])
        self.assertEqual((st["deadline"], la["status"], st["open"]), ("2027-12-31", "due", 1))
        # without a VAT return in the area: said; a statement made for the home, the other done by hand
        st = self.statement(raw, "2026-01", [a, b], rows, paid, made={"a": [{"number": "MV-2027-01"}]}, vat_on=False)
        self.assertIn("vat_without_return", [h["kind"] for h in st["hints"]])
        self.assertEqual(st["leases"][0]["status"], "made")

    def test_persons_consumption_with_a_fixed_share_and_part_payments(self):
        """Two homes of 100 m² in 300 m², 3 units: X all year with 2 persons, Y from July (184 days) with 3. Refuse 1,460 by persons
        (person-days 2 x 365 + 3 x 184 = 1,282): 831.36 and 628.64. Heating 3,000 by consumption with 30 % fixed by area: 900 ->
        300.00 and 151.23; 2,100 by 6,000 and 2,000 of 10,000 kWh -> 1,260.00 and 420.00 (the empty flat's 2,000 kWh: the owner's).
        Grundsteuer 900 by units: 300.00 and 151.23. Garden 1,200 by area, § 35a service at 80 % labour: 400.00 (320.00) and
        201.64 (161.31). X: 3,091.36 against 3,600 due, but March 1,100 and April only 200 of 1,300 paid: 3,500 -> refund 408.64.
        Y: its payers unknown, 1,380.00 typed: owed 172.74. New advances: X 1,531.36 / 12 -> 128, heating 1,560 / 12 = 130;
        Y 981.51 / 6 -> 164, heating 571.23 / 6 -> 96."""
        x = self.lease("x", "2024-01", 100, rents=[{"from": "2024-01", "net": 1000, "utilities": 200, "heating": 100}])
        y = self.lease("y", "2026-07", 100, rents=[{"from": "2026-07", "net": 900, "utilities": 150, "heating": 80}])
        raw = {"start": 1, "area": 300, "units": 3, "periods": {"2026-01": {"items": [
            {"id": "h1", "name": "Müllabfuhr", "kind": "8", "amount": 1460, "rate": 0, "key": "persons"},
            {"id": "h2", "name": "Heizung", "kind": "4", "amount": 3000, "rate": 0, "key": "consumption", "fixed": 30, "unit": "kWh"},
            {"id": "h3", "name": "", "kind": "1", "amount": 900, "rate": 0, "key": "units"},
            {"id": "h4", "name": "Gartenpflege", "kind": "10", "amount": 1200, "rate": 0, "key": "area", "s35a": "service", "labour": 80}],
            "persons": {"x": 2, "y": 3}, "values": {"h2": {"x": 6000, "y": 2000, "total": 10000}}, "prepaid": {"y": 1380}}}}
        paid = {"x": {"2026-%02d" % m: 1300 for m in range(1, 13)}, "y": None}
        paid["x"]["2026-03"], paid["x"]["2026-04"] = 1100, 200
        st = self.statement(raw, "2026-01", [x, y], [], paid, today=date(2027, 1, 15))
        lx, ly = st["leases"]
        self.assertEqual([(ln["key"], ln["part"], ln["amount"]) for ln in lx["lines"]],
                         [("persons", "", 831.36), ("area", "fixed", 300.0), ("consumption", "used", 1260.0), ("units", "", 300.0), ("area", "", 400.0)])
        self.assertEqual([ln["amount"] for ln in ly["lines"]], [628.64, 151.23, 420.0, 151.23, 201.64])
        self.assertEqual((lx["costs"], lx["advances_due"], lx["advances_paid"], lx["balance"], lx["s35a"]), (3091.36, 3600.0, 3500.0, -408.64, {"service": 320.0}))
        self.assertEqual((ly["costs"], ly["advances_paid"], ly["prepaid"], ly["prepaid_typed"], ly["balance"], ly["s35a"]), (1552.74, None, 1380.0, True, 172.74, {"service": 161.31}))
        self.assertEqual([it["owner"] for it in st["items"]], [0.0, 868.77, 448.77, 598.36])
        self.assertEqual((lx["proposal"]["from"], lx["proposal"]["utilities"], lx["proposal"]["heating"]), ("2027-02", 128.0, 130.0))
        self.assertEqual((ly["proposal"]["utilities"], ly["proposal"]["heating"]), (164.0, 96.0))
        self.assertEqual([h["kind"] for h in st["hints"]], ["prepaid_short", "persons_from_leases", "due"])
        # the persons of the whole building entered (2 empty-flat persons among them): each lease's share of 4 x 365
        raw["periods"]["2026-01"]["persons_total"] = 4
        st = self.statement(raw, "2026-01", [x, y], [], paid, today=date(2027, 1, 15))
        self.assertEqual([lz["lines"][0]["amount"] for lz in st["leases"]], [730.0, 552.0])      # 1,460 x 730 / 1,460 and x 552 / 1,460
        self.assertEqual(st["items"][0]["owner"], 178.0)

    def test_costs_from_the_categories(self):
        """The categories with a cost in the period: their bookings by the day paid, a refund deducted, a booking left out not counted;
        a category with money in alone left out; a kind proposed from the name until set (the statement waits); net of the booking's
        VAT rate for a tenant with VAT."""
        a = self.lease("a", "2025-01", 100, "commercial", vat="taxable", vat_rate=19)
        p = "V / Haus / "
        rows = [{"id": 1, "date": "2026-03-01", "amount": -1190, "path": p + "Müllabfuhr", "rel": "muellabfuhr", "rate": 19},
                {"id": 2, "date": "2026-09-01", "amount": 119, "path": p + "Müllabfuhr", "rel": "muellabfuhr", "rate": 19},
                {"id": 3, "date": "2026-04-01", "amount": -500, "path": p + "Müllabfuhr", "rel": "muellabfuhr", "rate": 19},
                {"id": 4, "date": "2026-04-01", "amount": -800, "path": p + "Hausgeld", "rel": "hausgeld", "rate": 0},
                {"id": 5, "date": "2026-04-01", "amount": 900, "path": p + "Mieteinnahmen", "rel": "mieteinnahmen", "rate": 0}]
        raw = {"area": 100, "periods": {"2026-01": {"skip": [3]}}}
        st = self.statement(raw, "2026-01", [a], rows)
        self.assertEqual([(it["name"], it["kind"], it["proposed"], it["gross"], it["net"], it["count"]) for it in st["items"]],
                         [("Hausgeld", "", True, 800.0, 800.0, 1), ("Müllabfuhr", "8", True, 1071.0, 900.0, 2)])
        self.assertTrue(st["blocked"])
        self.assertEqual(st["hints"][0], {"kind": "proposed", "level": "warn", "count": 2})
        self.assertEqual(st["leases"][0]["lines"][0]["amount"], 900.0)                # (proposed: counted, the letter waits)
        self.assertEqual([(b["id"], b["skipped"]) for b in st["bookings"]], [(1, False), (3, True), (2, False)])
        raw["cats"] = {p + "Müllabfuhr": {"kind": "8", "key": "area"}, p + "Hausgeld": {"kind": ""}}
        st = self.statement(raw, "2026-01", [a], rows)
        self.assertEqual((st["blocked"], st["leases"][0]["costs"], st["leases"][0]["vat"], st["owner"]), (False, 900.0, 171.0, 0.0))

    def test_what_needs_a_look_and_the_deadline(self):
        """Heating by area (HeizkostenV asks for consumption), a fixed share outside 30–50 %, a key whose total is 0, a direct amount
        missing, units more than the total; a period still running (provisional, not due); the deadline: the end of the twelfth month
        after the period (a period from July 2025: 30 June 2027) -- past it overdue; due_list: the last two periods ended, without a
        statement made or one marked done, leases without advances left out."""
        a = self.lease("a", "2024-01", 50)
        b = self.lease("b", "2024-01", 50, rents=[{"from": "2024-01", "net": 500}])                      # (no advances)
        raw = {"start": 7, "periods": {"2025-07": {"items": [
            {"id": "h1", "name": "Heizung", "kind": "4", "amount": 1000, "rate": 0, "key": "area"},
            {"id": "h2", "name": "Warmwasser", "kind": "5", "amount": 500, "rate": 0, "key": "consumption", "fixed": 60},
            {"id": "h3", "name": "Aufzug", "kind": "7", "amount": 300, "rate": 0, "key": "persons"},
            {"id": "h4", "name": "Wartung", "kind": "17", "amount": 200, "rate": 0, "key": "direct"}],
            "values": {"h2": {"a": 10, "b": 10}}}}}
        st = self.statement(raw, "2025-07", [a, b], today=date(2027, 7, 1))
        kinds = [h["kind"] for h in st["hints"]]
        for k in ("heating_area", "heating_fixed", "zero_total", "missing", "area_from_leases", "overdue"):
            self.assertIn(k, kinds)
        self.assertEqual((st["from"], st["to"], st["deadline"], st["leases"][0]["status"], st["leases"][1]["status"]), ("2025-07", "2026-06", "2027-06-30", "overdue", "none"))
        self.assertEqual(st["leases"][0]["missing"], [{"item": "Aufzug", "key": "persons"}, {"item": "Wartung", "key": "direct"}])
        self.assertEqual(st["items"][2]["owner"], 300.0)                              # (nobody counted: the owner's)
        raw["units"] = 1
        raw["periods"]["2025-07"]["items"][2]["key"] = "units"
        self.assertIn("over", [h["kind"] for h in self.statement(raw, "2025-07", [a, b], today=date(2027, 7, 1))["hints"]])
        st = self.statement(raw, "2026-07", [a, b], today=date(2027, 2, 1))
        self.assertEqual((st["ended"], st["leases"][0]["status"], [h["kind"] for h in st["hints"]][-1:]), (False, "running", ["running"]))
        self.assertEqual(self.SC.periods(self.SC.settings(raw), [a, b], date(2027, 2, 1))[:3], ["2026-07", "2025-07", "2024-07"])
        im = {"charges": raw, "leases": [dict(a), dict(b)]}
        self.assertEqual([(x["lease"], x["period"], x["deadline"], x["overdue"]) for x in self.SC.due_list(im, [], date(2027, 7, 1))],
                         [("a", "2026-07", "2028-06-30", False), ("a", "2025-07", "2027-06-30", True)])
        made = [{"lease": "a", "period": "2025-07"}]
        raw["periods"]["2026-07"] = {"done": {"a": "2027-05-01"}}
        self.assertEqual(self.SC.due_list({"charges": raw, "leases": [dict(a)]}, made, date(2027, 7, 1)), [])
        self.assertEqual(self.SC.deadline(2026 * 12 + 11), date(2027, 12, 31))

    def test_a_value_missing_holds_every_lease_back(self):
        """A key whose total is the tenants' own sum (persons without the building's, consumption without a total): a value missing
        for one would leave the others bearing its share -- missing for every lease, no statement; with the totals entered only for
        the one without its value. A unit to measure without its m²: missing, said."""
        a, b = self.lease("a", "2025-01", 80), self.lease("b", "2025-01", 80)
        raw = {"area": 160, "periods": {"2026-01": {"items": [{"id": "h1", "name": "Müll", "kind": "8", "amount": 1000, "rate": 0, "key": "persons"},
                                                             {"id": "h2", "name": "Wasser", "kind": "2", "amount": 1000, "rate": 0, "key": "consumption"}],
                                                   "persons": {"a": 2}, "values": {"h2": {"a": 40}}}}}
        st = self.statement(raw, "2026-01", [a, b])
        self.assertEqual(st["leases"][0]["missing"], [{"item": "Müll", "key": "persons", "others": True}, {"item": "Wasser", "key": "consumption", "others": True}])
        self.assertEqual(st["leases"][1]["missing"], [{"item": "Müll", "key": "persons"}, {"item": "Wasser", "key": "consumption"}])
        raw["periods"]["2026-01"].update(persons_total=4, values={"h2": {"a": 40, "total": 100}})
        st = self.statement(raw, "2026-01", [a, b])
        self.assertEqual((st["leases"][0]["missing"], [ln["amount"] for ln in st["leases"][0]["lines"]]), ([], [500.0, 400.0]))
        c = self.LZ.normalized({"id": "c", "tenant": "Mieter C", "start": "2025-01", "units": [{"name": "Wohnung C", "kind": "housing"}],
                                "rents": [{"from": "2025-01", "net": 500, "utilities": 100}]})
        st = self.statement({"area": 160, "periods": {"2026-01": {"items": [{"id": "h1", "kind": "1", "amount": 1000, "rate": 0, "key": "area"}]}}}, "2026-01", [a, c])
        self.assertEqual(st["leases"][1]["missing"], [{"item": "", "key": "area"}])
        self.assertIn({"kind": "no_area", "level": "warn", "lease": "Mieter C"}, st["hints"])
        # the building's area from the leases: C's m² missing would leave A bearing it all (80 of 80) -- missing for both
        st = self.statement({"periods": {"2026-01": {"items": [{"id": "h1", "kind": "1", "amount": 1000, "rate": 0, "key": "area"}]}}}, "2026-01", [a, c])
        self.assertEqual([lz["missing"] for lz in st["leases"]], [[{"item": "", "key": "area", "others": True}], [{"item": "", "key": "area"}]])

    def test_a_refund_by_direct_amounts_goes_back_to_the_tenants(self):
        """A refund (a cost below 0) by direct amounts: each tenant's amount goes back to the tenant, never billed; more than the
        refund: said, no statement."""
        a, b = self.lease("a", "2025-01", 80), self.lease("b", "2025-01", 80)
        raw = {"area": 160, "periods": {"2026-01": {"items": [{"id": "h1", "name": "Erstattung Heizung", "kind": "4", "amount": -100, "rate": 0, "key": "direct"}],
                                                   "values": {"h1": {"a": 50, "b": 30}}}}}
        st = self.statement(raw, "2026-01", [a, b])
        self.assertEqual(([lz["costs"] for lz in st["leases"]], st["items"][0]["owner"], st["over"]), ([-50.0, -30.0], -20.0, []))
        raw["periods"]["2026-01"]["values"]["h1"]["b"] = 60
        st = self.statement(raw, "2026-01", [a, b])
        self.assertEqual((st["over"], [h["kind"] for h in st["hints"] if h["kind"] == "over"]), (["h1"], ["over"]))

    def test_tenants_never_bear_more_than_the_cost(self):
        """More persons, consumption or direct amounts than the total: said, and no statement until put right. Shares to the cent
        add up to no more than the cost: 100.01 between two equal homes is 50.01 and 50.00, not 50.01 twice."""
        a, b = self.lease("a", "2025-01", 80), self.lease("b", "2025-01", 80)
        for item, per in (({"key": "persons"}, {"persons": {"a": 2, "b": 2}, "persons_total": 2}),
                          ({"key": "consumption"}, {"values": {"h1": {"a": 40, "b": 40, "total": 50}}}),
                          ({"key": "direct"}, {"values": {"h1": {"a": 600, "b": 500}}})):
            raw = {"area": 160, "periods": {"2026-01": dict(per, items=[dict(item, id="h1", name="Posten", kind="17", amount=1000, rate=0)])}}
            st = self.statement(raw, "2026-01", [a, b])
            self.assertEqual((st["over"], st["hints"][0]["kind"]), (["h1"], "over"), item)
        st = self.statement({"area": 160, "periods": {"2026-01": {"items": [{"id": "h1", "kind": "1", "amount": 100.01, "rate": 0, "key": "area"}]}}}, "2026-01", [a, b])
        self.assertEqual(([lz["costs"] for lz in st["leases"]], st["owner"]), ([50.01, 50.0], 0.0))

    def test_vat_to_the_cent_and_the_advances_with_it(self):
        """A shop with VAT: 176.50 net costs -> 33.54 VAT (33.535 up, not a float's 33.53); advances of 42.50 net invoiced with
        8.08 VAT a month (8.075 up): 12 x 50.58 = 606.96 paid, 96.96 of it VAT -- refund 396.92, of it 63.42 VAT."""
        a = self.lease("a", "2025-01", 100, "commercial", rents=[{"from": "2025-01", "net": 900, "utilities": 42.5}], vat="taxable", vat_rate=19)
        raw = {"area": 100, "periods": {"2026-01": {"items": [{"id": "h1", "kind": "1", "amount": 176.5, "rate": 0, "key": "area"}]}}}
        st = self.statement(raw, "2026-01", [a], paid={"a": {"2026-%02d" % m: 1121.58 for m in range(1, 13)}})
        lz = st["leases"][0]
        self.assertEqual((lz["costs"], lz["vat"], lz["total"], lz["advances_due"], lz["prepaid"], lz["prepaid_vat"], lz["balance"], lz["balance_vat"]),
                         (176.5, 33.54, 210.04, 606.96, 606.96, 96.96, -396.92, -63.42))

    def test_periods_newest_first(self):
        """A lease from long ago: the newest 60 periods (the one running first); none yet when every lease is to come."""
        old = self.lease("a", "1962-04", 80)
        got = self.SC.periods(self.SC.settings({}), [old], date(2027, 2, 1))
        self.assertEqual((len(got), got[0], got[-1]), (60, "2027-01", "1968-01"))
        self.assertEqual(self.SC.periods(self.SC.settings({}), [self.lease("b", "2028-03", 80)], date(2027, 2, 1)), [])

    def test_settings_refused_and_the_new_advance(self):
        """Settings checked when saved (strict: the reason as a key), broken ones left out when read; the new advance entered as a
        rent stage of its own (the rest of the rent as it is then), never in a month with a stage already."""
        S = self.SC
        for raw, key in (({"kind": "99"}, "sc_err_kind"), ({"kind": "1", "key": "floor"}, "sc_err_key"), ({"kind": "4", "key": "consumption", "fixed": 120}, "sc_err_fixed"),
                         ({"kind": "1", "s35a": "garden"}, "sc_err_s35a"), ({"kind": "1", "s35a": "service", "labour": -1}, "sc_err_labour"), ("x", "sc_err_setting")):
            with self.assertRaises(ValueError) as e:
                S.cat_setting(raw, strict=True)
            self.assertEqual(str(e.exception), key)
        for raw, key in (({"kind": "2", "amount": "x", "rate": 0}, "sc_err_amount"), ({"kind": "2", "amount": 10, "rate": 5}, "sc_err_rate"), ({"kind": "x", "amount": 1}, "sc_err_kind")):
            with self.assertRaises(ValueError) as e:
                S.hand_item(raw, strict=True)
            self.assertEqual(str(e.exception), key)
        got = S.settings({"start": 13, "area": -5, "cats": {"a": {"kind": "99"}, "b": {"kind": "2"}}, "periods": {"x": {}, "2026-01": {"items": [{"kind": "x"}, {"id": "h1", "kind": "1", "amount": 5, "rate": 0}]}}})
        self.assertEqual((got["start"], got["area"], list(got["cats"]), list(got["periods"]), [h["id"] for h in got["periods"]["2026-01"]["items"]]), (1, None, ["b"], ["2026-01"], ["h1"]))
        lz = {"id": "a", "tenant": "Mieter A", "start": "2025-01", "units": [], "rents": [{"from": "2025-01", "net": 700, "utilities": 150, "heating": 80, "other": 20}]}
        out = S.apply_advance(lz, "2027-03", 95, 109)
        self.assertEqual({k: out["rents"][-1][k] for k in ("from", "net", "utilities", "heating", "other", "reason")},
                         {"from": "2027-03", "net": 700.0, "utilities": 95.0, "heating": 109.0, "other": 20.0, "reason": "utilities"})
        self.assertEqual(self.LZ.rent_in(out, "2027-02")["utilities"], 150.0)
        for month in ("2027-03", "2025-01"):
            with self.assertRaises(ValueError):
                S.apply_advance(out if month == "2027-03" else lz, month, 1, 0)
        # a lease ending: no new advance
        st = self.statement({"area": 50, "periods": {"2026-01": {"items": [{"id": "h1", "kind": "1", "amount": 600, "rate": 0, "key": "area"}]}}},
                            "2026-01", [self.lease("a", "2025-01", 50, end="2027-01")])
        self.assertIsNone(st["leases"][0]["proposal"])

    def test_random_service_charges(self):
        """Random buildings (area and units set or from the leases, empty space), random leases (homes and businesses, with VAT or
        without, starting and ending anywhere, advances with heating or without, payments short or late), random costs from
        categories and by hand (every kind, key, fixed share, § 35a, VAT rate, refunds, bookings left out): every cost borne in full
        -- the owner's part and the tenants' gross shares add up to it, to the cent; each lease's costs, VAT, balance from its lines;
        no home bears management or upkeep; the advances paid never more than due; the share of a timed key never more than the
        lease holds for its days; a new advance never below the month's share nor a euro above; built twice the same."""
        for seed in F.fuzz_seeds("Nebenkosten"):
            with self.subTest(seed=seed), F.case(seed):
                self.random_statement(random.Random(seed))

    def random_statement(self, rnd):
        S = self.SC
        y = rnd.randint(2022, 2027)
        start = rnd.choice([1, 1, 1, 7, rnd.randint(1, 12)])
        key = "%04d-%02d" % (y, start)
        a = y * 12 + start - 1
        lzs = []
        for n in range(rnd.randint(0, 5)):
            s0 = a + rnd.randint(-30, 11)
            kind = rnd.choice(["housing", "housing", "commercial", "other", "parking"])
            heat = rnd.choice([0, 0, round(rnd.uniform(20, 200), 2)])
            raw = {"id": "l%d" % n, "tenant": "Mieter %d" % n, "start": S.key_of(s0),
                   "units": [{"name": rnd.choice(["Einheit %d" % n, "Einheit 0"]), "kind": kind, "area_sqm": round(rnd.uniform(10, 300), rnd.choice([0, 1, 2]))}],
                   "rents": [{"from": S.key_of(s0), "net": round(rnd.uniform(300, 3000), 2), "utilities": rnd.choice([0, round(rnd.uniform(20, 400), 2)]), "heating": heat}]}
            if rnd.random() < 0.3:
                raw["rents"].append({"from": S.key_of(s0 + rnd.randint(1, 20)), "net": round(rnd.uniform(300, 3000), 2), "utilities": round(rnd.uniform(0, 400), 2), "heating": heat})
            if rnd.random() < 0.3:
                raw["end"] = S.key_of(s0 + rnd.randint(1, 30))
            if kind != "housing" and rnd.random() < 0.6:
                raw.update(vat="taxable", vat_rate=rnd.choice([19, 19, 7]))
            try:
                lzs.append(self.LZ.normalized(raw))
            except ValueError:
                continue
        paths = ["V / Haus / " + n for n in ("Grundsteuer", "Wasser", "Heizkosten", "Müllabfuhr", "Hausgeld", "Versicherung", "Verwaltung", "Aufzug")]
        rows = []
        for i in range(rnd.randint(0, 25)):
            p = rnd.choice(paths)
            amt = -round(rnd.uniform(1, 5000), 2) if rnd.random() < 0.85 else round(rnd.uniform(1, 500), 2)
            d = date(y, start, 1) + timedelta(days=rnd.randint(-40, 400))
            rows.append({"id": i + 1, "date": d.isoformat(), "amount": amt, "path": p, "rel": S.fold(p.split(" / ")[-1]), "rate": rnd.choice([0, 7, 19])})
        kinds = list(S.KINDS) + [""]
        cats = {}
        for p in paths:
            if rnd.random() < 0.7:
                k = rnd.choice(kinds)
                cats[p] = {"kind": k, "key": rnd.choice(S.KEYS), "fixed": rnd.choice([None, 0, 30, 50, 70]), "unit": "", "s35a": rnd.choice(["", "service", "craft"]), "labour": rnd.choice([None, 50, 100])}
        items, values, persons = [], {}, {}
        for j in range(rnd.randint(0, 6)):
            items.append({"id": "h%d" % (j + 1), "name": rnd.choice(["", "Posten %d" % j]), "kind": rnd.choice(S.KINDS), "amount": round(rnd.uniform(-50, 6000), 2),
                          "rate": rnd.choice([0, 7, 19]), "key": rnd.choice(S.KEYS), "fixed": rnd.choice([None, 30, 40]), "s35a": rnd.choice(["", "craft"]), "labour": rnd.choice([None, 60])})
        for it in [{"id": "c:" + p} for p in cats] + items:
            values[it["id"]] = {lz["id"]: round(rnd.uniform(0, 3000), rnd.choice([0, 2])) for lz in lzs if rnd.random() < 0.8}
            if rnd.random() < 0.4:
                values[it["id"]]["total"] = round(rnd.uniform(0, 20000), 2)
        for lz in lzs:
            if rnd.random() < 0.7:
                persons[lz["id"]] = rnd.choice([1, 2, 3, 4, 1.5])
        per = {"items": items, "values": values, "persons": persons, "skip": rnd.sample([r["id"] for r in rows], k=min(len(rows), rnd.randint(0, 2))),
               "prepaid": {lz["id"]: round(rnd.uniform(0, 5000), 2) for lz in lzs if rnd.random() < 0.2}}
        if rnd.random() < 0.4:
            per["persons_total"] = rnd.choice([1, 5, 12.5])
        raw = {"start": start, "area": rnd.choice([None, round(rnd.uniform(50, 1500), 2)]), "units": rnd.choice([None, rnd.randint(1, 12)]), "cats": cats, "periods": {key: per}}
        paid = {}
        for lz in lzs:
            if rnd.random() < 0.15:
                paid[lz["id"]] = None
                continue
            paid[lz["id"]] = {S.key_of(k): round(rnd.choice([0, rnd.uniform(0, 5000), 99999]), 2) for k in range(a - 2, a + 14) if rnd.random() < 0.85}
        today = date(y, start, 1) + timedelta(days=rnd.randint(-30, 1200))
        st = self.statement(raw, key, lzs, rows, paid, today=today, vat_on=rnd.random() < 0.8)
        pdays = st["days"]
        for lz in st["leases"]:
            if lz["advances_paid"] is not None:
                self.assertLessEqual(lz["advances_paid"], lz["advances_due"] + 0.005)
            for ln in lz["lines"]:
                if ln["key"] in S.TIMED and ln["base_total"] and ln["measure"] is not None and ln["total"] > 0:
                    f = ln["measure"] * lz["days"] / (ln["base_total"] * pdays) if ln["key"] != "persons" or st["persons_total"] is not None else None
                    if f is not None:                    # (the total shown is rounded to the cent: as much more as the share makes of it)
                        self.assertLessEqual(abs(ln["amount"]), abs(ln["total"] * f) + 0.0101 + 0.0051 * f, ln)   # (a share to the cent: at most a cent from its exact value)
            p = lz["proposal"]
            if p:
                n = len([k for k in range(a, a + 12) if S.key_of(k) >= lz["from"] and S.key_of(k) <= lz["to"]])
                heat = sum(ln["amount"] for ln in lz["lines"] if ln["kind"] in S.HEATING) if p["now_heating"] else 0.0
                rest = round(lz["costs"] - heat, 2)
                for got, q in ((p["utilities"], rest), (p["heating"], heat)):
                    self.assertEqual(got, float(-(-round(q * 100) // (n * 100)) if q > 0 else 0), (got, q, n))   # (up to the whole euro)


class PropertyLikeADepot(Reconciles):
    """A property -- private or in a partnership -- reckoned like a depot (the framework): the area comes from the account, the
    investment from its linked branch, what a payment was only from the levels below that branch (the ones above are free).
    Its account holds its worth (value changes booked there), at the sale the price before tax; purchase and sale with their
    costs are investing whatever their sign, rent and running costs the property's, interest with the early repayment charge its
    loan's, VAT a line of its own. All names and amounts are made up."""
    MORE = {"haus": ("Haus Parkweg", "Privat", "real_estate", None, "offline"), "hdarl": ("Darlehen Parkweg", "Privat", "liabilities", "DE16", "bank")}
    GBR = {"hpk": ("Haus Parkweg", "Muster GbR", "real_estate", None, "offline"), "hlh": ("Haus Lindenhof", "Muster GbR", "real_estate", None, "offline"),
           "gd": ("Darlehen GbR", "Muster GbR", "liabilities", "DE22", "bank")}
    # what the private property's account must show, to the cent: bought for 300.000 (25.000 costs), 200.000 of it borrowed,
    # 50.000 and 70.000 written up, sold for 420.000 (15.000 costs), the loan paid off with a charge of 4.000
    LIFE = {"price": -300000.0, "purchase_costs": -25000.0, "proceeds": 420000.0, "sale_costs": -15000.0, "income": 600.0, "costs": -250.0,
            "vat": 0, "interest": -4500.0, "repayment": -200000.0, "drawdown": 200000.0}

    @staticmethod
    def life(root, sale="Verkauf", costs="Verkaufskosten", buy="Kaufpreis", buy_costs="Kaufnebenkosten"):
        v = root + "\\Parkweg\\"
        cfg = {"real_estate": [{"id": "p1", "name": "Parkweg", "area": "g-Privat", "category": root + "\\Parkweg", "property_account": "Haus Parkweg",
                                "loan_accounts": {"Bank": "Darlehen Parkweg"}}]}
        txs = [(1, "giro", date(2024, 1, 10), 500000.0, {"cat": "Gehalt"}),
               (2, "giro", date(2024, 2, 1), -300000.0, {"cat": v + buy}), (3, "haus", date(2024, 2, 1), 300000.0, {}),
               (4, "giro", date(2024, 2, 3), -25000.0, {"cat": v + buy_costs}),
               (5, "hdarl", date(2024, 1, 25), -200000.0, {}), (6, "giro", date(2024, 1, 25), 200000.0, {"iban": "DE16"}),
               (7, "giro", date(2024, 3, 1), 600.0, {"cat": v + "Miete"}), (8, "giro", date(2024, 3, 5), -250.0, {"cat": v + "Hausgeld"}),
               (9, "giro", date(2024, 3, 30), -1000.0, {"iban": "DE16", "cat": "Umbuchung"}), (10, "hdarl", date(2024, 3, 30), 1000.0, {"iban": "DE11"}),
               (11, "hdarl", date(2024, 3, 30), -500.0, {"purpose": "Zinsen"}),
               (12, "haus", date(2024, 12, 31), 50000.0, {"purpose": "Wertanpassung"}), (13, "haus", date(2026, 3, 31), 70000.0, {"purpose": "Wertanpassung"}),
               (14, "giro", date(2026, 4, 1), 420000.0, {"cat": v + sale, "name": "Käufer"}), (15, "haus", date(2026, 4, 1), -420000.0, {"purpose": "Verkauf"}),
               (16, "giro", date(2026, 4, 3), -15000.0, {"cat": v + costs, "name": "Makler"}),
               (17, "giro", date(2026, 4, 5), -199500.0, {"iban": "DE16", "cat": "Umbuchung"}), (18, "hdarl", date(2026, 4, 5), 199500.0, {"iban": "DE11"}),
               (19, "hdarl", date(2026, 4, 5), -4000.0, {"purpose": "Vorfälligkeitsentschädigung"}),
               (20, "giro", date(2026, 4, 6), -4000.0, {"iban": "DE16", "cat": "Umbuchung"}), (21, "hdarl", date(2026, 4, 6), 4000.0, {"iban": "DE11"})]
        return cfg, txs

    def assertLife(self, root, **names):
        cfg, txs = self.life(root, **names)
        with mock.patch.dict(ACCOUNTS, self.MORE):
            data = build(txs, cfg)
            inv, _ = invest(txs, cfg)
        self.assertAddsUp(data)
        p = inv["Parkweg"]
        W.check_account(self, p, root)
        self.assertEqual({k: p["lines"][k]["total"] for k in investments.CASH}, self.LIFE, (root, names))
        # its worth at the end is nothing (sold), the debt paid off: the result is all it brought -- 120.000 written up, less
        # 40.000 costs of buying and selling, 600 rent, 250 costs, 4.500 interest -- the same as the money that came back
        self.assertEqual((p["value"], p["debt"], p["result"], p["own"]["total"]), (0.0, 0.0, 75850.0, 75850.0), (root, names))
        r = rows(data["Privat"])
        earned = {k: round(sum(z["amounts"].values()), 2) for k, z in r.items() if z.get("section") in ("income", "expenses") or k.startswith("Parkweg · ")}
        self.assertEqual({k: v for k, v in earned.items() if k.startswith("Parkweg")}, {"Parkweg · Miete": 600.0, "Parkweg · Kosten": -250.0}, (root, names))
        fin = rows(data["Privat"], "financing")
        self.assertEqual(round(sum(fin["Darlehen Parkweg / Zinsen"]["amounts"].values()), 2), -4500.0)       # the charge is interest
        inv_rows = rows(data["Privat"], "investing")
        self.assertEqual(round(sum(inv_rows["Haus Parkweg"]["amounts"].values()), 2), 120000.0)               # bought and sold
        self.assertEqual(round(sum(sum(z["amounts"].values()) for z in inv_rows.values()), 2), 80000.0)        # less 40.000 costs
        return p

    def test_a_private_property_from_purchase_to_sale(self):
        """Bought, let, written up twice, sold with a gain, the loan paid off: the sale is never rent (it stood under "… ›
        Kaufpreis" as rent above zero), its costs never running costs, the charge for paying the loan off early interest --
        whatever the names below the branch and whatever stands above it."""
        for root, names in (("Vermietung", dict(sale="Kaufpreis")), ("Vermietung", dict(costs="Verkauf\\Makler")),
                            ("Muster GbR\\Immobilien", dict(sale="Verkaufserlös", costs="Verkauf\\Notar")),
                            ("Immobilien & Beteiligungen", dict(costs="Verkaufsnebenkosten", buy_costs="Kauf\\Notar")),
                            ("Objekte\\Zum Verkauf", dict(sale="Veräußerung")), ("Vermietung", dict(costs="Hausverkauf\\Makler"))):
            with self.subTest(root=root, **names):
                self.assertLife(root, **names)

    def test_what_the_sale_cost_is_never_paid_into_its_account(self):
        """The notary of the sale cost to the cent what the property's worth was adjusted by the day before (a booking of yours in
        its account): the price it was sold for stays whole, the notary what selling it cost -- in a category of its own, below
        the sale or the sale's itself --, never paid into the property (night of 3.18.298: 224,590.68 instead of 229,950.69)."""
        v = "Vermietung\\Parkweg\\"
        cfg = {"real_estate": [{"id": "p1", "name": "Parkweg", "area": "g-Privat", "category": "Vermietung\\Parkweg", "property_account": "Haus Parkweg"}]}
        for costs in ("Hausverkauf\\Notar", "Verkauf\\Notar", "Verkaufskosten", "Verkauf"):
            txs = [(1, "giro", date(2024, 1, 10), 300000.0, {"cat": "Gehalt"}), (2, "giro", date(2024, 2, 1), -224590.68, {"cat": v + "Kaufpreis"}),
                   (3, "haus", date(2024, 2, 1), 224590.68, {}), (4, "haus", date(2025, 12, 29), 5360.01, {"purpose": "Wertanpassung"}),
                   (5, "giro", date(2025, 12, 30), 229950.69, {"cat": v + "Verkauf\\Kaufpreis", "name": "Käufer"}),
                   (6, "haus", date(2025, 12, 30), -229950.69, {"purpose": "Verkauf"}), (7, "giro", date(2025, 12, 31), -5360.01, {"cat": v + costs})]
            with self.subTest(costs=costs), mock.patch.dict(ACCOUNTS, self.MORE):
                self.assertAddsUp(build(txs, cfg))
                p = invest(txs, cfg)[0]["Parkweg"]
                self.assertEqual({k: p["lines"][k]["total"] for k in ("price", "proceeds", "sale_costs")},
                                 {"price": -224590.68, "proceeds": 229950.69, "sale_costs": -5360.01})
                self.assertEqual((p["value"], p["result"]), (0.0, 0.0))

    def test_the_levels_above_the_branch_are_free(self):
        """A group above the branch named like a kind of payment ("Verkauf", "Kauf", "Beteiligungen", "Zinsen") says nothing:
        what a payment was comes from the levels below the branch alone; the branch itself is rent or costs by the sign."""
        def where(path, amount, branch):
            return report._words_position(path, amount > 0, False, "", branch)
        for branch in ("Verkauf\\Parkweg", "Kauf 2024\\Parkweg", "Immobilien & Beteiligungen\\Parkweg", "Zinshaus\\Parkweg"):
            b = norm_cat(branch)
            self.assertEqual(where(b + " / Miete", 900.0, b), "rental", branch)
            self.assertEqual(where(b + " / Hausgeld", -300.0, b), "property_costs", branch)
            self.assertEqual(where(b, 900.0, b), "rental", branch)
            self.assertEqual(where(b, -90.0, b), "property_costs", branch)
            self.assertEqual(where(b + " / Kaufpreis", 1000.0, b), "saving", branch)              # a refund of the price: still investing
            self.assertEqual(where(b + " / Verkauf", 420000.0, b), "saving", branch)
            self.assertEqual(where(b + " / Verkauf / Makler", -15000.0, b), "saving", branch)
            self.assertEqual(where(b + " / Umsatzsteuer", -171.0, b), "vat", branch)
            self.assertEqual(where(b + " / Makler", -900.0, b), "property_costs", branch)         # letting it: no purchase
            self.assertEqual((report.purchase_kind(b + " / Kauf / Makler", b), report.purchase_kind(b + " / Verkauf / Makler", b),
                              report.purchase_kind(b + " / Verkauf", b), report.purchase_kind(b + " / Kaufpreis", b),
                              report.purchase_kind(b + " / Miete", b), report.purchase_kind(b, b)),
                             ("costs", "sale_costs", "sale", "price", "", ""), branch)
        self.assertEqual((report.below("A / B / C", "A / B"), report.below("A / B", "A / B"), report.below("A / BC", "A / B")), ("C", "", None))
        self.assertEqual(report.property_branch("A / B / C", ["A", "A / B", "X"]), "A / B")
        self.assertEqual(report.property_branch("X / B", ["A / B"]), "")

    def test_a_position_chosen_for_the_branch_leaves_the_kinds_below(self):
        """Rent chosen for the property's branch (a choice for its income and costs): its price, sale, repayment and VAT below
        it still count where they belong -- a choice at or above the branch never makes the purchase rent."""
        cfg, txs = self.life("Vermietung", costs="Verkauf\\Makler")
        cfg["cashflow"] = {"positions": {"Vermietung\\Parkweg": "rental", "Vermietung": "rental"}}
        with mock.patch.dict(ACCOUNTS, self.MORE):
            data = build(txs, cfg)
            inv, _ = invest(txs, cfg)
        self.assertAddsUp(data)
        self.assertEqual({k: inv["Parkweg"]["lines"][k]["total"] for k in investments.CASH}, self.LIFE)

    def gbr(self, linked):
        """A partnership with two properties: Parkweg let with VAT (1.000 net + 190 VAT each month, 100 + 19 costs), Lindenhof
        without (800 rent, 150 Hausgeld); one VAT return for both (171 a month); a loan for Parkweg."""
        g = "Muster GbR\\"
        cfg = {"areas": LegalForms.areas("asset_partnership"), "real_estate": [
            dict({"id": "p1", "name": "Parkweg", "area": "m", "category": g + "Parkweg", "property_account": "Haus Parkweg",
                  "loan_accounts": {"Bank": "Darlehen GbR"}}, **({"categories": ["Umsatzsteuer"]} if linked else {})),
            {"id": "p2", "name": "Lindenhof", "area": "m", "category": g + "Lindenhof", "property_account": "Haus Lindenhof"}]}
        txs = [(1, "kk", date(2025, 1, 2), 400000.0, {"name": "Gesellschafter", "cat": "Gesellschafter\\Einlagen"}),
               (2, "kk", date(2025, 1, 10), -250000.0, {"cat": g + "Parkweg\\Kaufpreis"}), (3, "hpk", date(2025, 1, 10), 250000.0, {}),
               (4, "kk", date(2025, 1, 12), -20000.0, {"cat": g + "Parkweg\\Kaufnebenkosten"}),
               (5, "kk", date(2025, 1, 15), -100000.0, {"cat": g + "Lindenhof\\Kaufpreis"}), (6, "hlh", date(2025, 1, 15), 100000.0, {}),
               (7, "gd", date(2025, 1, 9), -150000.0, {}), (8, "kk", date(2025, 1, 9), 150000.0, {"iban": "DE22"})]
        i = 100
        for m in range(2, 13):
            txs += [(i, "kk", date(2025, m, 3), 1190.0, {"cat": g + "Parkweg\\Miete", "name": "Mieter Gewerbe"}),
                    (i + 1, "kk", date(2025, m, 4), 800.0, {"cat": g + "Lindenhof\\Miete", "name": "Mieter Wohnung"}),
                    (i + 2, "kk", date(2025, m, 5), -119.0, {"cat": g + "Parkweg\\Kosten\\Verwaltung"}),
                    (i + 3, "kk", date(2025, m, 6), -150.0, {"cat": g + "Lindenhof\\Hausgeld"}),
                    (i + 4, "kk", date(2025, m, 10), -171.0, {"cat": "Umsatzsteuer", "name": "Finanzamt", "purpose": "USt-Voranmeldung"}),
                    (i + 5, "kk", date(2025, m, 28), -600.0, {"iban": "DE22", "cat": "Umbuchung"}), (i + 6, "gd", date(2025, m, 28), 600.0, {"iban": "DE21"}),
                    (i + 7, "gd", date(2025, m, 28), -400.0, {"purpose": "Zinsen"})]
            i += 10
        return cfg, txs

    def test_a_partnership_with_two_properties_and_one_vat_return(self):
        """The VAT of the whole partnership is no property's: Kontor does not share it out (an estimate), it names it below every
        property with income -- the income there still holds the VAT received. Added to the property it belongs to, it is a
        line of that one's account, and the note is gone; every month adds up either way."""
        day = date(2025, 12, 31)
        for linked in (False, True):
            cfg, txs = self.gbr(linked)
            with mock.patch.dict(ACCOUNTS, self.GBR):
                data = build(txs, cfg, today=day)
                inv, _ = invest(txs, cfg, today=day)
            self.assertAddsUp(data)
            p, q = inv["Parkweg"], inv["Lindenhof"]
            W.check_account(self, p); W.check_account(self, q)
            lines = lambda x: {k: x["lines"][k]["total"] for k in investments.CASH if x["lines"][k]["total"]}
            self.assertEqual(lines(q), {"price": -100000.0, "income": 8800.0, "costs": -1650.0})
            want = {"price": -250000.0, "purchase_costs": -20000.0, "income": 13090.0, "costs": -1309.0, "interest": -4400.0,
                    "repayment": -2200.0, "drawdown": 150000.0}
            if linked:
                self.assertEqual(lines(p), dict(want, vat=-1881.0))
                self.assertEqual(p["result"], -14500.0)       # 11 x (1.000 - 100) net, less 20.000 costs and 4.400 interest: -14.500
                self.assertNotIn("vat_open", p); self.assertNotIn("vat_open", q)
            else:
                self.assertEqual(lines(p), want)
                self.assertEqual(p["result"], -12619.0)       # too high by the VAT not deducted
                self.assertEqual((p["vat_open"], q["vat_open"]), (-1881.0, -1881.0))

    def test_tax_reads_the_linked_branch(self):
        """Steuer: a property is its linked branch wherever that stands, named by its last level; purchase, repayment and the
        sale stand aside (no income, no expense), VAT received and paid is income and expense of letting (the partnership's
        whole return: "(allgemein)", or the property's where added to it), the loans linked at the property are its debt
        interest by themselves -- the charge for paying one off early is not (a cost of the sale)."""
        import tax as taxmod
        from i18n import tr
        day = date(2025, 12, 31)
        for linked in (False, True):
            cfg, txs = self.gbr(linked)
            with mock.patch.dict(ACCOUNTS, self.GBR):
                led = make_ledger(txs)
                roles = {k: v[2] for k, v in ACCOUNTS.items()}
                config = core.merged_config(dict({"balance": {"roles": roles}}, **cfg))
                e = next(x for x in taxmod.build_tax(led, config, day, core.bereiche_for(led, config), roles)["entities"] if x["name"] == "Muster GbR")
            y = e["years"]["2025"]
            objs = {k: (o["income_sum"], o["deductible_costs"], o["loan_interest"], o["result"]) for k, o in y["properties_list"].items()}
            self.assertEqual(objs["Lindenhof"], (8800.0, -1650.0, 0, 7150.0))
            if linked:
                self.assertEqual(objs["Parkweg"], (13090.0, -3190.0, -4400.0, 5500.0))     # net: 11 x 900 - 4.400
                self.assertNotIn("(allgemein)", objs)
            else:
                self.assertEqual((objs["Parkweg"], objs["(allgemein)"]), ((13090.0, -1309.0, -4400.0, 7381.0), (0, -1881.0, 0, -1881.0)))
            pos = {k: v["amount"] for k, v in y["positions"].items()}
            self.assertEqual((pos["Anlage V (Vermietung)"], pos[tr("tax_pos_anschaffung")]), (17050.0, -370000.0))
        # the private property sold: the sale and its costs aside, the charge no debt interest, the repayment no expense
        cfg, txs = self.life("Muster\\Immobilien", costs="Verkauf\\Makler")
        with mock.patch.dict(ACCOUNTS, self.MORE):
            led = make_ledger(txs)
            roles = {k: v[2] for k, v in ACCOUNTS.items()}
            config = core.merged_config(dict({"balance": {"roles": roles}}, **cfg))
            e = next(x for x in taxmod.build_tax(led, config, TODAY, core.bereiche_for(led, config), roles)["entities"] if x["name"] == "Privat")
        o24, y26 = e["years"]["2024"]["properties_list"]["Parkweg"], e["years"]["2026"]
        self.assertEqual((o24["income_sum"], o24["deductible_costs"], o24["loan_interest"]), (600.0, -250.0, -500.0))
        self.assertEqual(e["years"]["2024"]["positions"][tr("tax_pos_anschaffung")]["amount"], -325000.0)       # price and its costs
        self.assertNotIn("Parkweg", y26.get("properties_list") or {})                   # the year of the sale: nothing to tax here
        self.assertEqual(({k: v["amount"] for k, v in y26["positions"].items()}, y26["sum_income"], y26["sum_expenses"]),
                         ({tr("tax_pos_anschaffung"): 405000.0}, 0, 0))                # the price less its costs, aside

    def test_a_partnership_s_own_costs_are_costs_of_letting(self):
        """A partnership that only manages its assets earns from letting alone: what it books for itself as a whole (tax
        advice, bank fees, its founding, the VAT of its one return) counts as letting "(allgemein)" in the tax overview -- not
        the interest it earns (capital income), its partners' money, nor the costs of the loan below a property's branch
        ("… › Finanzierungskosten": like interest, an expense of that property). A partnership that trades keeps them apart."""
        import tax as taxmod
        from i18n import tr
        day = date(2025, 12, 31)
        for form, letting in (("asset_partnership", True), ("trading_partnership", False)):
            cfg, txs = self.gbr(False)
            cfg["areas"] = LegalForms.areas(form)
            txs += [(900, "kk", date(2025, 6, 15), -1200.0, {"cat": "Gründungskosten", "name": "Notar"}),
                    (901, "kk", date(2025, 6, 16), -800.0, {"cat": "Steuerberatung"}), (902, "kk", date(2025, 6, 30), -10.0, {"cat": "Kontoführung"}),
                    (903, "kk", date(2025, 6, 30), 3.0, {"cat": "Zinsen"}), (904, "kk", date(2025, 7, 1), -700.0, {"cat": "Muster GbR\\Parkweg\\Finanzierungskosten"})]
            with mock.patch.dict(ACCOUNTS, self.GBR):
                self.assertAddsUp(build(txs, cfg, today=day))
                led = make_ledger(txs)
                roles = {k: v[2] for k, v in ACCOUNTS.items()}
                config = core.merged_config(dict({"balance": {"roles": roles}}, **cfg))
                e = next(x for x in taxmod.build_tax(led, config, day, core.bereiche_for(led, config), roles)["entities"] if x["name"] == "Muster GbR")
                inv, _ = invest(txs, cfg, today=day)
            y = e["years"]["2025"]
            objs, pos = y["properties_list"], {k: v["amount"] for k, v in y["positions"].items()}
            self.assertEqual(objs["Parkweg"]["kinds"]["Finanzierungskosten"], -700.0, form)
            self.assertEqual(inv["Parkweg"]["lines"]["interest"]["total"], -5100.0, form)          # 4.400 interest + 700
            self.assertEqual(pos["Zinsen"], 3.0, form)                                              # capital income: apart
            if letting:
                self.assertEqual(objs["(allgemein)"]["kinds"], {"Gründungskosten": -1200.0, "Kontoführung": -10.0, "Steuerberatung": -800.0, "Umsatzsteuer": -1881.0})
                self.assertEqual(pos["Anlage V (Vermietung)"], round(13090 - 1309 - 700 + 8800 - 1650 - 1200 - 800 - 10 - 1881, 2))
                self.assertNotIn("Steuerberatung", pos)
            else:
                self.assertNotIn("(allgemein)", objs, form)
                self.assertEqual((pos["Steuerberatung"], pos["Gründungskosten"], pos["Kontoführung"]), (-800.0, -1200.0, -10.0))
            self.assertEqual(pos[tr("tax_pos_anschaffung")], -370000.0, form)

    def test_actuals_of_the_calculation_read_the_branch(self):
        """Investitionen -> Soll/Ist of a property whose branch stands below the partnership's name: rent and costs from the
        levels below it, the purchase, the sale and their costs left out, interest categorised below the branch is interest."""
        g = "Muster GbR\\Immobilien\\Parkweg\\"
        txs = [(1, "kk", date(2026, 1, 3), -100000.0, {"cat": g + "Kaufpreis"}), (2, "kk", date(2026, 1, 10), -12000.0, {"cat": g + "Kauf\\Notar"}),
               (3, "kk", date(2026, 2, 3), -800.0, {"cat": g + "Hausgeld"}), (4, "kk", date(2026, 2, 5), 1500.0, {"cat": g + "Miete"}),
               (5, "kk", date(2026, 3, 1), -300.0, {"cat": g + "Zinsen"}), (6, "kk", date(2026, 3, 1), -700.0, {"cat": g + "Tilgung"}),
               (7, "kk", date(2026, 5, 1), 150000.0, {"cat": g + "Verkauf"}), (8, "kk", date(2026, 5, 2), -6000.0, {"cat": g + "Verkauf\\Makler"})]
        led = make_ledger(txs)
        roles = {k: v[2] for k, v in ACCOUNTS.items()}
        im = {"id": "i1", "name": "Parkweg", "area": "g-Muster GbR", "category": g.rstrip("\\"),
              "calcs": [{"id": "k", "active": True, "inputs": {"name": "Parkweg", "purchase_price": 100000, "transfer_date": "2026-01-01",
                                                                "rent": {"net_rent_month": 1500}}}]}
        config = core.merged_config({"balance": {"roles": roles}, "real_estate": [im], "companies": [{"area": "Muster GbR"}]})
        year = core.immo_soll_ist(led, config, im, core.immo_results(config, TODAY)["i1"], roles, TODAY)[0]
        self.assertEqual((year["year"], year["rent_actual"], year["costs_actual"], year["interest_actual"]), (2026, 1500.0, -800.0, -300.0))

    def years_agree(self, seed, txs, cfg, gbr, start, borrowed, vat_cat, sold, note):
        """The account by year of such a life (property_years.py): to the cent the tax overview's, its account's and its
        calculation's -- with none, or a random one that may begin before, with or after the purchase; now and then the VAT
        return set up, the partners' money booked, the taxes shared by random partners, costs passed on, a year chosen."""
        from i18n import tr
        r = random.Random(seed * 41 + 3)                      # (its own draws: the fixed seeds stay as they were)
        cfg, txs = copy.deepcopy(cfg), list(txs)
        im = cfg["real_estate"][0]
        if r.random() < 0.75:
            o = random_property(r)
            o["transfer_date"] = (start + timedelta(days=r.choice((0, 0, 0, -400, 200, 900)))).isoformat()
            if borrowed and o["loans"] and r.random() < 0.8:
                o["loans"][0]["name"] = "Bank"                 # (the one linked to the account)
            im["calcs"] = [{"id": "k", "name": "A", "active": True, "inputs": o}]
        if gbr:
            if r.random() < 0.6:
                cfg["areas"][1]["partners"] = random_area_partners(r)["area"]["partners"]
                if im.get("calcs") and r.random() < 0.2:
                    im["calcs"][0]["inputs"]["partners_from_area"] = False
                if r.random() < 0.5:                           # (... who were others before a day, or held other shares)
                    days = sorted({start + timedelta(days=r.randrange((TODAY - start).days)) for _ in range(r.choice((1, 1, 2)))})
                    cfg["areas"][1]["partners_before"] = [{"until": d.isoformat(), "partners": random_area_partners(r)["area"]["partners"]} for d in days]
            if r.random() < 0.6:
                cfg["tax"] = dict(cfg.get("tax") or {}, vat={"m": {"mode": "quarterly"}})
            for k in range(r.choice((0, 0, 2, 9))):
                txs.append((90000 + k, "kk", start + timedelta(days=r.randrange((TODAY - start).days)), round(r.choice((-1, -1, -1, 1)) * r.uniform(1, 9000), 2),
                            {"cat": r.choice(["Gesellschafter\\Entnahmen", im["category"] + "\\Entnahmen"])}))
        if r.random() < 0.5:
            cats = {norm_cat(x[4]["cat"]) for x in txs if str((x[4] or {}).get("cat") or "").startswith(im["category"] + "\\") and x[3] < 0}
            im["charges"] = {"cats": {c: {"kind": r.choice(("", "1", "2", "17"))} for c in sorted(cats) if r.random() < 0.95}}
        got, = years_of(txs, cfg)
        W.check_years(self, got.acc, got.inv, got.obj, got.calc, note, got.rate)
        W.check_years_excel(self, got.acc, note)
        T, kinds = W.year_table(got.acc), {h["kind"] for h in got.acc["hints"]}
        # rent and costs net wherever a VAT return is filed (wherever the payments to the tax office are booked): the VAT in each
        # payment, reckoned here one by one, stands in the row of the VAT with those payments -- else as paid
        booked = [c for y, c in T.items() if y[1] in ("actual", "todate")]
        mine = [x for x in txs if norm_cat(str((x[4] or {}).get("cat") or "")).startswith(norm_cat(im["category"]) + " / ")]
        paid_on = [x[3] for x in mine if report.property_part(norm_cat(x[4]["cat"]), norm_cat(im["category"]), x[3] > 0) == "vat"]
        # (the rate by the levels below its category alone: a group called "Zinsen" above it makes no rent free of VAT)
        rate_of = lambda c: vat_mod.proposed_rate(c[len(norm_cat(im["category"])) + 3:], True)
        held = [round(x[3] - x[3] / (1 + (vat_mod.PERCENT.get(rate_of(norm_cat(x[4]["cat"]))) or 0) / 100.0), 2) for x in mine
                if not report.property_part(norm_cat(x[4]["cat"]), norm_cat(im["category"]), x[3] > 0)] if (cfg.get("tax") or {}).get("vat") else []
        # (the VAT in what its register holds is in no rent and no cost: alone, it makes nothing net)
        by_year = Counter()
        for x in mine:
            if report.property_part(norm_cat(x[4]["cat"]), norm_cat(im["category"]), x[3] > 0) == "vat":
                by_year[x[2].year] += x[3]
        self.assertEqual(got.acc["net"], bool((cfg.get("tax") or {}).get("vat")) and (any(round(v, 2) for v in by_year.values()) or any(held)), note)
        bought = sum((o.get("kinds") or {}).get(tr("dep_tax_vorsteuer"), 0.0) for o in got.obj.values())          # (the VAT in what its register holds)
        self.assertAlmostEqual(sum(c.get("vat") or 0.0 for c in booked), sum(paid_on) + sum(held) + bought, delta=0.02 + 0.011 * len(held), msg=note)
        whole = Counter()                                      # (what comes in: a category that brings money in over all its payments)
        for x in mine:
            whole[norm_cat(x[4]["cat"])] += x[3] if not report.property_part(norm_cat(x[4]["cat"]), norm_cat(im["category"]), x[3] > 0) else 0
        self.assertEqual("vat_general" in kinds, got.acc["net"] and not any(paid_on) and any(a > 0 and rate_of(c) != "none" for c, a in whole.items()), note)
        self.assertEqual("sold" in kinds, sold, note)
        self.assertEqual("no_calc" in kinds, got.calc is None, note)
        if sold:                                              # nothing planned after the sale, nothing owned at its year's end
            self.assertFalse([c for c in got.acc["columns"] if c["kind"] == "total" or c["kind"] == "plan" and c["year"] > got.acc["columns"][0]["year"] and
                              c["year"] >= int(got.inv["first"][:4])], note)
        if gbr and got.acc["both_years"] is not None:             # the partners' money: its own below the branch, all of it as the only property
            mine = [x for x in txs if "Entnahmen" in str((x[4] or {}).get("cat"))]
            for sign, row in ((-1, "distribution"), (1, "contributions")):
                want = sum(x[3] for x in mine if x[3] * sign > 0)
                have = sum(c.get(row, 0.0) or 0.0 for y, c in T.items() if y[1] in ("actual", "todate"))
                if row == "distribution":
                    self.assertAlmostEqual(have, want, 2, note)
                else:                                          # (with what they put in to buy it)
                    self.assertAlmostEqual(have, want + sum(x[3] for x in txs if "Einlagen" in str((x[4] or {}).get("cat"))), 2, note)

    def test_random_property_lives(self):
        """Random lives of a property, private or in a partnership: bought (with costs, maybe a refund of them), let, written up
        and down, maybe sold (with costs) and the loan paid off with a charge, random names below the branch and random groups
        above it, VAT below the branch or for the whole partnership; now and then all put into it in one category ("Kaufpreis &
        Investitionen": a modernisation, the purchase costs) or "Investitionen" apart. Every month adds up, the account holds what
        was paid -- each line to the cent, whatever stands above the branch --, and the tax overview leaves purchase and sale aside."""
        import tax as taxmod
        from i18n import tr
        tops = ("Vermietung", "Immobilien", "Muster GbR\\Immobilien", "Immobilien & Beteiligungen", "Verkauf", "Kauf 2023", "Objekte\\Zinshaus",
                "Beteiligungen\\Wohnen", "Zinsen")
        buys = ("Kaufpreis", "Kauf", "Erwerb", "Hauskauf", "Kauf\\Kaufpreis")
        buy_costs = ("Kaufnebenkosten", "Kauf\\Notar", "Grunderwerbsteuer", "Kauf\\Makler", "Erwerbsnebenkosten", "Kaufnebenkosten\\Grundbuch")
        sales = ("Verkauf", "Verkaufserlös", "Veräußerung", "Verkauf\\Kaufpreis", "Hausverkauf")
        sale_costs = ("Verkaufskosten", "Verkauf\\Makler", "Verkaufsnebenkosten", "Veräußerungskosten", "Hausverkauf\\Notar", "Verkauf\\Gutachten")
        rents = ("Miete", "Mieteinnahmen", "Erträge", "Kaltmiete")
        costs = ("Hausgeld", "Kosten\\Verwaltung", "Grundsteuer", "Instandhaltung", "Makler", "Versicherung")
        for seed in F.fuzz_seeds("Immobilie wie ein Depot"):
            rnd = random.Random(seed)
            gbr = rnd.random() < 0.5
            bank, house, loan, iban, loan_iban = ("kk", "hpk", "gd", "DE21", "DE22") if gbr else ("giro", "haus", "hdarl", "DE11", "DE16")
            area = "Muster GbR" if gbr else "Privat"
            top = rnd.choice(tops)
            v = top + "\\Parkweg\\"
            names = dict(buy=rnd.choice(buys), buy_costs=rnd.choice(buy_costs), sale=rnd.choice(sales), sale_costs=rnd.choice(sale_costs))
            if rnd.random() < 0.15:
                names["sale"] = names["buy"]                          # the price back under the category it was paid from
            vat_cat = rnd.choice([None, v + "Umsatzsteuer", "Umsatzsteuer"]) if gbr else None
            txs, n, want = [], [0], defaultdict(float)

            def add(key, day, amount, **extra):
                n[0] += 1
                txs.append((n[0], key, day, round(amount, 2), extra))
            start = date(2023, 1, 1) + timedelta(days=rnd.randrange(540))
            price, loan_amt = round(rnd.uniform(5e4, 9e5), 2), round(rnd.choice([0, rnd.uniform(1e4, 5e5)]), 2)
            add(bank, start - timedelta(days=20), price * 1.2, cat="Gesellschafter\\Einlagen" if gbr else "Gehalt")
            add(bank, start, -price, cat=v + names["buy"]); add(house, start, price)
            want["price"] -= price
            for _ in range(rnd.randint(1, 3)):
                c = round(rnd.choice([-1, -1, -1, 1]) * rnd.uniform(10, 30000), 2)        # (now and then a refund)
                add(bank, start + timedelta(days=rnd.randrange(1, 60)), c, cat=v + names["buy_costs"])
                want["purchase_costs"] += c
            debt = 0.0
            if loan_amt:
                add(loan, start - timedelta(days=3), -loan_amt); add(bank, start - timedelta(days=3), loan_amt, iban=loan_iban)
                want["drawdown"] += loan_amt
                debt = loan_amt
            sold = rnd.random() < 0.6
            end = TODAY - timedelta(days=rnd.randrange(5, 200)) if sold else TODAY
            m, day, value = 0, start, price
            while True:
                m += 1
                day = date(start.year + (start.month - 1 + m) // 12, (start.month - 1 + m) % 12 + 1, rnd.randint(1, 27))
                if day >= end:
                    break
                r = round(rnd.uniform(300, 3000), 2)
                add(bank, day, r, cat=v + rnd.choice(rents)); want["earned"] += r
                if rnd.random() < 0.6:
                    c = round(rnd.choice([-1, -1, -1, -1, 1]) * rnd.uniform(5, 900), 2)
                    add(bank, day + timedelta(days=1), c, cat=v + rnd.choice(costs)); want["earned"] += c
                if vat_cat and rnd.random() < 0.8:
                    t = round(rnd.choice([-1, -1, -1, 1]) * rnd.uniform(1, 600), 2)
                    add(bank, day + timedelta(days=2), t, cat=vat_cat, name="Finanzamt"); want["vat"] += t
                if debt > 0.005:
                    i = round(debt * rnd.uniform(0.001, 0.004), 2)
                    rate = round(min(debt + i, rnd.uniform(i + 1, i + 3000)), 2)
                    add(loan, day, -i, purpose="Zinsen"); want["interest"] -= i
                    add(bank, day, -rate, iban=loan_iban, cat="Umbuchung"); add(loan, day, rate, iban=iban)
                    want["paid"] -= rate
                    debt = round(debt + i - rate, 2)
                if rnd.random() < 0.08:
                    w = round(rnd.uniform(-0.1, 0.15) * value, 2)
                    add(house, day, w, purpose="Wertanpassung"); value = round(value + w, 2)
            if sold:
                s = round(rnd.uniform(0.5, 1.6) * price, 2)
                add(house, end - timedelta(days=1), round(s - value, 2), purpose="Wertanpassung")
                add(bank, end, s, cat=v + names["sale"], name="Käufer"); add(house, end, -s, purpose="Verkauf")
                want["proceeds"] += s
                for _ in range(rnd.randint(1, 2)):
                    c = round(-rnd.uniform(100, 25000), 2)
                    add(bank, end + timedelta(days=rnd.randrange(0, 4)), c, cat=v + names["sale_costs"]); want["sale_costs"] += c
                if debt > 0.005:
                    vfe = round(rnd.choice([0, rnd.uniform(100, 9000)]), 2)
                    if vfe:
                        add(loan, end, -vfe, purpose="Vorfälligkeitsentschädigung"); want["interest"] -= vfe; want["charge"] -= vfe
                    pay = round(debt + vfe, 2)
                    add(bank, end + timedelta(days=1), -pay, iban=loan_iban, cat="Umbuchung"); add(loan, end + timedelta(days=1), pay, iban=iban)
                    want["paid"] -= pay
                    debt = 0.0
            rinv = random.Random(seed * 31 + 7)                       # (its own draws: the fixed seeds stay as they were)
            if rinv.random() < 0.35:                                  # all put into it as its price, in one category
                one = rinv.choice(["Kaufpreis & Investitionen", "Kaufpreis & Investitionen\\Kaufpreis"])
                for k, x in enumerate(txs):
                    if x[4].get("cat") == v + names["buy"] or (x[4].get("cat") == v + names["buy_costs"] and x[3] < 0 and rinv.random() < 0.5):
                        if x[4]["cat"] != v + names["buy"]:
                            want["purchase_costs"] -= x[3]; want["price"] += x[3]
                        txs[k] = x[:4] + (dict(x[4], cat=v + one),)
                if names["sale"] == names["buy"]:
                    names["sale"] = one
                names["buy"] = one
            if (end - start).days > 60:
                for _ in range(rinv.choice([0, 0, 1, 2])):            # a modernisation -- below that one, or apart
                    where = rinv.choice([names["buy"] if names["buy"].startswith("Kaufpreis & ") else "Modernisierung", "Investitionen",
                                         "Investitionen\\Bad", "Modernisierung"])
                    c, d = round(-rinv.uniform(500, 60000), 2), start + timedelta(days=rinv.randrange(20, (end - start).days - 5))
                    add(bank, d, c, cat=v + where); want["price"] += c
                    if not sold and rinv.random() < 0.5:              # its account shows what it added
                        add(house, d, -c, purpose="Modernisierung"); value = round(value - c, 2)
            rsame = random.Random(seed * 37 + 11)
            if sold and s - value >= 1 and rsame.random() < 0.2:      # selling it cost just what its value was adjusted by before
                add(bank, end + timedelta(days=rsame.randrange(0, 3)), -round(s - value, 2), cat=v + names["sale_costs"])
                want["sale_costs"] -= round(s - value, 2)
            if gbr:                                                   # the partnership's own costs, its interest: not the property's
                for k, cat in enumerate(rnd.sample(["Steuerberatung", "Kontoführung", "Gründungskosten", "Verwaltung\\Notar", "Zinsen"], rnd.randint(0, 3))):
                    c = round(rnd.uniform(1, 2000) * (1 if cat == "Zinsen" else -1), 2)
                    add(bank, start + timedelta(days=rnd.randrange(1, 300)), c, cat=cat)
                    want["area" if cat != "Zinsen" else "capital"] += c
            rtax = random.Random(seed * 43 + 13)                      # (its own draws)
            kap = 0.0                                                 # what the association's reserve earned: no rent for the tax
            for _ in range(rtax.choice((0, 0, 1, 3)) if (end - start).days > 60 else 0):
                c = round(rtax.uniform(0.01, 300), 2)
                add(bank, start + timedelta(days=rtax.randrange(5, (end - start).days)), c, cat=v + "Zinsen Instandhaltungsrücklage")
                want["earned"] += c; kap = round(kap + c, 2)
            of_charge = rtax.choice(("", "", "sold", "let"))          # your choice for the early repayment charge
            cfg = {"real_estate": [dict({"id": "p1", "name": "Parkweg", "area": "m" if gbr else "g-Privat", "category": top + "\\Parkweg",
                                         "property_account": "Haus Parkweg"},
                                        **({"loan_accounts": {"Bank": "Darlehen GbR" if gbr else "Darlehen Parkweg"}} if loan_amt else {}))]}
            if gbr:
                cfg["areas"] = LegalForms.areas("asset_partnership")
            charges = [x[0] for x in txs if x[4].get("purpose") == "Vorfälligkeitsentschädigung"]
            if of_charge and charges:
                cfg["tax"] = {"penalty_of": {str(i): of_charge for i in charges}}
            more = dict(self.GBR if gbr else self.MORE)
            with self.subTest(seed=seed), F.case(seed), mock.patch.dict(ACCOUNTS, more):
                note = "seed %d: %s %s %s vat=%s sold=%s" % (seed, area, top, names, vat_cat, sold)
                data = build(txs, cfg)
                self.assertAddsUp({area: data[area]})
                inv, _ = invest(txs, cfg)
                p = inv["Parkweg"]
                W.check_account(self, p, note)
                got = {k: p["lines"][k]["total"] for k in investments.CASH}
                for k in ("price", "purchase_costs", "proceeds", "sale_costs"):
                    self.assertAlmostEqual(got[k], round(want[k], 2), 2, "%s %s" % (note, k))
                self.assertAlmostEqual(got["income"] + got["costs"], round(want["earned"], 2), 2, note)     # the property's, never the sale
                self.assertAlmostEqual(got["interest"], round(want["interest"], 2), 2, note)                # the charge with it
                # the loan: what came from it less what went to it -- interest charged in a month before it is paid (the charge
                # at a month's end, the loan paid off the next day) is a debt taken up then, repaid the month after
                self.assertAlmostEqual(got["drawdown"] + got["repayment"] + got["interest"], round(want["drawdown"] + want["paid"], 2), 2, note)
                self.assertGreaterEqual(round(got["drawdown"] - want["drawdown"], 2), 0, note)
                if vat_cat and vat_cat.startswith(v):
                    self.assertAlmostEqual(got["vat"], round(want["vat"], 2), 2, note)
                    self.assertNotIn("vat_open", p, note)
                else:
                    self.assertEqual(got["vat"], 0, note)
                    if round(want["vat"], 2) and (got["income"] or got["vat"]):
                        self.assertAlmostEqual(p["vat_open"], round(want["vat"], 2), 2, note)
                if sold:
                    self.assertEqual((p["value"], p["debt"]), (0.0, 0.0), note)
                    self.assertAlmostEqual(p["result"], p["own"]["total"], 2, note)                       # all it brought came back
                else:
                    self.assertAlmostEqual(p["value"], value, 2, note)
                # the tax overview: purchase and sale with their costs aside, rent and costs the property's, the charge no interest
                led = make_ledger(txs)
                roles = {k: r[2] for k, r in ACCOUNTS.items()}
                config = core.merged_config(dict({"balance": {"roles": roles}}, **cfg))
                e = next(x for x in taxmod.build_tax(led, config, TODAY, core.bereiche_for(led, config), roles)["entities"] if x["name"] == area)
                ys = e["years"].values()
                aside = sum(((y.get("positions") or {}).get(tr("tax_pos_anschaffung")) or {}).get("amount", 0.0) for y in ys)
                self.assertAlmostEqual(aside, round(want["price"] + want["purchase_costs"] + want["proceeds"] + want["sale_costs"], 2), 2, note)
                objs = [(y.get("properties_list") or {}).get("Parkweg") or {} for y in ys]
                earned = sum(o.get("income_sum", 0) + o.get("deductible_costs", 0) for o in objs)
                self.assertAlmostEqual(earned, round(want["earned"] - kap + (want["vat"] if vat_cat and vat_cat.startswith(v) else 0), 2), 2, note)
                if loan_amt:                  # (the charge: interest only where you chose that the property stays let)
                    self.assertAlmostEqual(sum(o.get("loan_interest", 0) for o in objs), round(want["interest"] - (0 if of_charge == "let" else want["charge"]), 2), 2, note)
                self.assertEqual([(x["id"], x["choice"]) for x in e.get("penalties", [])], [(i, of_charge) for i in charges], note)
                self.assertAlmostEqual(sum(((y.get("positions") or {}).get("Anlage FE-KAP" if gbr else "Anlage KAP") or {}).get("amount", 0.0) for y in ys), kap, 2, note)
                # an asset-holding partnership: its own costs and the VAT outside the branch are letting "(allgemein)", never its interest
                general = [(y.get("properties_list") or {}).get("(allgemein)") or {} for y in ys]
                self.assertAlmostEqual(sum(o.get("income_sum", 0) + o.get("deductible_costs", 0) for o in general),
                                       round(want["area"] + (want["vat"] if vat_cat == "Umsatzsteuer" else 0), 2), 2, note)
                self.assertAlmostEqual(sum(((y.get("positions") or {}).get("Zinsen") or {}).get("amount", 0.0) for y in ys), round(want["capital"], 2), 2, note)
                self.years_agree(seed, txs, cfg, gbr, start, bool(loan_amt), vat_cat, sold, note)


class EarlyRepayment(unittest.TestCase):
    """The early repayment charge (Vorfälligkeitsentschädigung) for the tax: interest only where you chose that the property stays
    let after refinancing, nothing on a sale or until you choose; the interest of the association's reserve: income from capital.
    All names and amounts are made up."""
    V = "Vermietung\\Parkweg\\"

    def tax(self, txs, form="asset_partnership", st=None, forms=None, collect=None):
        import tax
        areas = [{"id": "p", "name": "Privat", "kind": "private", "form": "private", "main_area": True, "accounts": ["Privat"]},
                 {"id": "m", "name": "Muster GbR", "kind": "company", "form": form, "accounts": ["Muster GbR"]}]
        cfg = core.merged_config({"balance": {"roles": {k: v[2] for k, v in ACCOUNTS.items()}}, "areas": areas})
        cfg["tax"].update(st or {})
        got = {e["name"]: e for e in tax.build_tax(make_ledger(txs), core._shape(cfg), date(2027, 3, 20), forms=forms, collect=collect)["entities"]}
        return got["Muster GbR"]

    def life(self):
        """2026: 12.000 rent, 800 interest, a charge of 4.000 in the loan's account on 28.12. and one of 1.500,55 by category."""
        return [(1, "kk", date(2026, 2, 2), 12000.0, {"cat": self.V + "Miete", "name": "Mieter"}),
                (2, "vd", date(2026, 3, 31), -400.0, {"purpose": "Zinsen"}), (3, "vd", date(2026, 9, 30), -400.0, {"purpose": "Zinsen"}),
                (4, "vd", date(2026, 12, 28), -4000.0, {"purpose": "Vorfälligkeitsentschädigung inkl. Zinsen"}),
                (5, "kk", date(2026, 6, 1), -1500.55, {"cat": self.V + "Finanzierung\\Vorfälligkeitsentschädigung", "name": "Bank"})]

    def result(self, e):
        o = e["years"]["2026"]["properties_list"]["Parkweg"]
        return o["result"], o["loan_interest"], o["deductible_costs"]

    def test_counts_only_as_you_choose(self):
        for st, want in ((None, (11200.0, -800.0, 0.0)), ({"4": "sold", "5": "sold"}, (11200.0, -800.0, 0.0)), ({"4": "let"}, (7200.0, -4800.0, 0.0)),
                         ({"5": "let"}, (9699.45, -800.0, -1500.55)), ({"4": "let", "5": "let"}, (5699.45, -4800.0, -1500.55)),
                         ({"4": "nein", "5": True}, (11200.0, -800.0, 0.0)), ("kaputt", (11200.0, -800.0, 0.0))):
            collect = {}
            e = self.tax(self.life(), st={"penalty_of": st} if st else None, collect=collect)
            self.assertEqual(self.result(e), want, st)
            mine = st if isinstance(st, dict) else {}
            self.assertEqual([(x["id"], x["amount"], bool(x["loan"]), x["choice"]) for x in e["penalties"]],
                             [(5, -1500.55, False, mine.get("5") if mine.get("5") in ("let", "sold") else ""), (4, -4000.0, True, mine.get("4") if mine.get("4") in ("let", "sold") else "")])
            self.assertEqual(e["turn"], [])                           # (paid once: no case for the turn of the year)
            from i18n import tr
            where = {t.id: pos for t, _, _, pos, _ in collect[("m", 2026)]}
            self.assertEqual(where[5] == tr("tax_pos_anschaffung"), mine.get("5") != "let", st)

    def test_a_business_deducts_it_always(self):
        for form in ("trading_partnership", "corporation"):
            e = self.tax(self.life(), form=form)
            self.assertNotIn("penalties", e)
            self.assertEqual(self.result(e), (5699.45, -4800.0, -1500.55), form)

    def test_its_line_of_the_form(self):
        """Anlage FE-V-Objekt: the charge stands with the interest on the debt, and the form adds up to the overview's result."""
        import rental_form as rf
        got = {}
        self.tax(self.life(), st={"penalty_of": {"4": "let", "5": "let"}}, forms=got)
        x = rf.lines([got[("m", 2026)]["Parkweg"]], 2026, {"mine": {}, "cats": {}, "home": True, "leases": [], "vat": lambda *a: None, "refs": lambda t: []})
        self.assertEqual((x["rows"]["interest"], x["result"]), (6300.55, 5699.45))
        self.assertEqual(rf.complete(x["rows"])["surplus"], 5699.45)

    def test_what_the_reserve_earns_is_no_rent(self):
        """12.000 rent; the reserve's interest of 12,34 is income from capital (R 21.2 EStR), the building society's 50 stay with the
        letting (§ 20 Abs. 8 EStG); in a business all of it is its profit."""
        txs = [self.life()[0], (7, "kk", date(2026, 12, 30), 12.34, {"cat": self.V + "Zinsen Instandhaltungsrücklage", "name": "Verwalter"}),
               (8, "kk", date(2026, 5, 4), 50.0, {"cat": self.V + "Guthabenzinsen", "name": "Bausparkasse"})]
        for form, result, kap in (("asset_partnership", 12050.0, 12.34), ("trading_partnership", 12062.34, None)):
            y = self.tax(txs, form=form)["years"]["2026"]
            self.assertEqual(y["properties_list"]["Parkweg"]["result"], result, form)
            self.assertEqual((y["positions"].get("Anlage FE-KAP") or {}).get("amount"), kap, form)
            self.assertEqual(y["sum_income"], 12062.34, form)

    def test_kept_clean(self):
        got = core._shape(core.merged_config({"tax": {"penalty_of": {"4": "let", "5": "x", "6": 1, "7": ["let"]}}}))["tax"]["penalty_of"]
        self.assertEqual(got, {"4": "let"})
        for junk in ("x", 5, None, []):
            self.assertEqual(core._shape(core.merged_config({"tax": {"penalty_of": junk}}))["tax"]["penalty_of"], {}, junk)
        self.assertNotIn("penalty_of", core.export_package(core.merged_config({"tax": {"penalty_of": {"4": "let"}}}))["config"]["tax"])


class InvestmentSetup(unittest.TestCase):
    """Investitionen einrichten (references by name: the made-up accounts have no UUIDs): what MoneyMoney has that no investment names but one should -- an account holding a property's
    worth, a loan of an area with an investment -- listed with the investment it fits (its bookings' categories, its name, the
    area's only one), never counted before you take it; each investment's setup: what it lacks, what it names that MoneyMoney no
    longer has, the optional rest. All names and amounts are made up."""
    GBR = {"hpk": ("Haus Parkweg", "Muster GbR", "real_estate", None, "offline"), "hlh": ("Haus Lindenhof", "Muster GbR", "real_estate", None, "offline"),
           "gd": ("Darlehen GbR", "Muster GbR", "liabilities", "DE22", "bank")}
    G = "g-Muster GbR"

    @staticmethod
    def run_setup(txs, cfg, more, categories=None):
        with mock.patch.dict(ACCOUNTS, more):
            led = make_ledger(txs)
            roles = {k: v[2] for k, v in ACCOUNTS.items()}
            config = core.merged_config(dict({"balance": {"roles": roles}}, **cfg))
            areas = core.bereiche_for(led, config)
            dss = {str(b["id"]): report.build_dataset(led, config, {}, TODAY, b, roles) for b in areas}
            invs = investments.build(led, config, dss, areas, roles)
            lo = investments.loose(led, config, areas, roles)
            investments.setup(invs, config, lo, categories)
        return {x["name"]: x for x in invs}, {x["name"]: (x["kind"], x["to"], x["how"]) for x in lo}, lo

    def two(self, **more):
        g = "Muster GbR\\"
        cfg = {"real_estate": [dict({"id": "p1", "name": "Parkweg", "area": self.G, "category": g + "Parkweg", "property_account": "Haus Parkweg"}, **more),
                               {"id": "p2", "name": "Lindenhof", "area": self.G, "category": g + "Lindenhof"}]}
        txs = [(1, "kk", date(2025, 1, 10), -250000.0, {"cat": g + "Parkweg\\Kaufpreis"}), (2, "hpk", date(2025, 1, 10), 250000.0, {}),
               (3, "gd", date(2025, 1, 9), -150000.0, {}), (4, "kk", date(2025, 1, 9), 150000.0, {"iban": "DE22"}),
               (5, "gd", date(2025, 2, 28), -400.0, {"cat": g + "Parkweg\\Zinsen", "purpose": "Zinsen"}),
               (6, "kk", date(2025, 1, 15), -100000.0, {"cat": g + "Lindenhof\\Kaufpreis"}), (7, "hlh", date(2025, 1, 15), 100000.0, {})]
        return cfg, txs

    def test_what_moneymoney_has_is_proposed_where_it_fits(self):
        """A partnership with two properties: the loan whose interest is booked below Parkweg's branch goes to Parkweg, the account
        named Lindenhof to Lindenhof (which has none yet); the seller's loan fits neither -- listed without a proposal; a partner's
        capital account and the current account never. Taken over, none is listed and each counts where it went; hidden, the
        seller's loan is listed no more."""
        cfg, txs = self.two()
        invs, lo, _ = self.run_setup(txs, cfg, self.GBR)
        self.assertEqual(lo, {"Haus Lindenhof": ("value", "property:p2", "name"), "Darlehen GbR": ("loan", "property:p1", "category"),
                              "Verkäuferdarlehen": ("loan", "", "")})
        self.assertEqual((invs["Lindenhof"]["open"], invs["Parkweg"]["open"]), (1, 0))
        steps = {s["step"]: s for s in invs["Lindenhof"]["setup"]}
        self.assertEqual((steps["worth"]["state"], steps["worth"]["proposals"]), ("missing", ["hlh | Haus Lindenhof"]))
        self.assertEqual({s["step"]: s.get("proposals") for s in invs["Parkweg"]["setup"] if s.get("proposals")}, {"loans": ["gd | Darlehen GbR"]})
        self.assertIsNone(invs["Lindenhof"]["value"])                    # nothing counts before the click: its worth is not known
        cfg, txs = self.two(loans=["Darlehen GbR"])
        cfg["real_estate"][1]["property_account"] = "Haus Lindenhof"
        invs, lo, _ = self.run_setup(txs, cfg, self.GBR)
        self.assertEqual(lo, {"Verkäuferdarlehen": ("loan", "", "")})
        self.assertEqual((invs["Lindenhof"]["open"], invs["Lindenhof"]["value"], invs["Parkweg"]["debt"]), (0, 100000.0, 150400.0))
        self.assertEqual(invs["Parkweg"]["loans"], ["gd"])
        cfg["investments_hidden"] = ["Verkäuferdarlehen"]
        self.assertEqual(self.run_setup(txs, cfg, self.GBR)[1], {})

    def test_the_only_investment_of_an_area(self):
        """An area's only investment takes what fits nothing else -- a loan only in a company's area (a private one may be the
        car's), an account of worth only while it has none (else it is another property: listed to be made one). An area without
        any investment lists what holds a property's worth, never its loans. Deposits, credit lines and capital accounts are no loans."""
        more = {"hpk": ("Haus Parkweg", "Muster GbR", "real_estate", None, "offline"), "gd": ("Darlehen GbR", "Muster GbR", "liabilities", "DE22", "bank"),
                "neu": ("Neubau Ost", "Muster GbR", "real_estate", None, "offline"), "kt": ("Kaution Mieter", "Muster GbR", "liabilities", None, "offline"),
                "kkk": ("Kontokorrentkredit", "Muster GbR", "liabilities", None, "offline"), "gsd": ("Gesellschafterdarlehen A", "Muster GbR", "liabilities", None, "offline"),
                "haus": ("Wohnung Seeblick", "Privat", "real_estate", None, "offline"),
                "kw": ("Wohnung Kinder", "Kinder", "real_estate", None, "offline"), "kd": ("Darlehen Kinder", "Kinder", "liabilities", None, "offline")}
        cfg = {"real_estate": [{"id": "p1", "name": "Parkweg", "area": self.G, "category": "Muster GbR\\Parkweg", "property_account": "Haus Parkweg"},
                               {"id": "p9", "name": "Seeblick", "area": "g-Privat", "category": "Vermietung\\Seeblick"}]}
        txs = [(1, "gd", date(2025, 1, 9), -150000.0, {}), (2, "kk", date(2025, 1, 9), 150000.0, {"iban": "DE22"}),
               (3, "kt", date(2025, 2, 1), -1500.0, {}), (4, "kkk", date(2025, 3, 1), -500.0, {}), (5, "gsd", date(2025, 3, 1), -20000.0, {}),
               (6, "kd", date(2025, 3, 1), -100.0, {}), (7, "darl", date(2025, 3, 1), -100.0, {}), (8, "kredit", date(2025, 3, 1), -100.0, {})]
        invs, lo, _ = self.run_setup(txs, cfg, more)
        self.assertEqual(lo, {"Darlehen GbR": ("loan", "property:p1", "only"), "Verkäuferdarlehen": ("loan", "property:p1", "only"),
                              "Neubau Ost": ("value", "", ""), "Wohnung Seeblick": ("value", "property:p9", "name"),
                              "Darlehen Hausbau": ("loan", "", ""), "Privatkredit": ("loan", "", ""), "Wohnung Kinder": ("value", "", "")})
        self.assertEqual(invs["Seeblick"]["open"], 1)                    # its account of worth missing -- proposed
        self.assertEqual(invs["Parkweg"]["open"], 0)

    def test_what_moneymoney_no_longer_has(self):
        """An account or a category an investment names that MoneyMoney no longer has (deleted, renamed) is a step "gone" -- the
        account counts for nothing (its worth not known); without MoneyMoney's categories at hand none is called gone. A
        participation's company is optional, done once the rule under Beteiligungen names its account; one of your own without an
        account misses its worth."""
        more = {"hpk": ("Haus Parkweg", "Muster GbR", "real_estate", None, "offline")}
        cfg = {"real_estate": [{"id": "p1", "name": "Parkweg", "area": self.G, "category": "Muster GbR\\Parkweg", "property_account": "Haus Weg"},
                               {"id": "p2", "name": "Hof", "area": self.G, "category": "Muster GbR\\Hof", "property_account": "Haus Parkweg"}],
               "investments": [{"id": "iv1", "name": "Fonds Nord", "kind": "fund", "area": "g-Privat", "accounts": [], "loans": [], "categories": ["Fonds\\Nord"]}]}
        txs = [(1, "stake", date(2025, 1, 2), 5000.0, {}), (2, "kk", date(2025, 1, 3), -10.0, {"cat": "Muster GbR\\Hof\\Kosten"})]
        cats = [{"path": "Muster GbR"}, {"path": "Muster GbR\\Hof"}, {"path": "Muster GbR\\Hof\\Kosten"}, {"path": "Fonds\\Nord"}]
        invs, _, _ = self.run_setup(txs, cfg, more, cats)
        st = lambda n: {s["step"]: (s["state"], s.get("names")) for s in invs[n]["setup"]}
        self.assertEqual(st("Parkweg"), {"worth": ("missing", None), "branch": ("done", None), "loans": ("optional", None), "calc": ("optional", None),
                                         "gone": ("gone", ["Haus Weg", "Muster GbR / Parkweg"])})
        self.assertEqual((invs["Parkweg"]["open"], invs["Hof"]["open"]), (2, 0))
        self.assertEqual(st("Fonds Nord"), {"worth": ("missing", None), "loans": ("optional", None), "payments": ("done", None)})
        self.assertEqual(st("Beteiligung an Muster GbR")["company"], ("optional", None))
        self.assertEqual([s["names"] for s in self.run_setup(txs, cfg, more)[0]["Parkweg"]["setup"] if s["step"] == "gone"], [["Haus Weg"]])
        cfg["companies"] = [{"area": self.G, "participation": "Beteiligung an Muster GbR"}]
        invs, _, _ = self.run_setup(txs, cfg, more, cats)
        self.assertEqual(st("Beteiligung an Muster GbR")["company"], ("done", None))

    def test_random_setups(self):
        """Random areas, properties and investments, linked or not, with accounts of worth and loans named by them or not, hidden or
        not: whatever is listed is named by no investment, not hidden, of its area's position and proposed only to an investment
        of its own area; taken over (every proposal, the rest hidden), nothing is listed and each counts where it went; an
        investment's open steps are its missing and gone ones."""
        for seed in F.fuzz_seeds("Investitionen einrichten"):
            rnd = random.Random(seed)
            more, cfg, txs, n = {}, {"real_estate": [], "investments": []}, [], 1
            areas = [("Privat", "g-Privat"), ("Muster GbR", self.G), ("Kinder", "g-Kinder")]
            words = ["Parkweg", "Lindenhof", "Seeblick", "Feldrain", "Hafen", "Ostend"]
            rnd.shuffle(words)
            for i, w in enumerate(words[:rnd.randint(0, 5)]):
                area, bid = rnd.choice(areas)
                im = {"id": "p%d" % i, "name": w, "area": bid}
                if rnd.random() < 0.7:
                    im["category"] = "%s\\%s" % (rnd.choice(["Vermietung", "Immobilien", area]), w)
                if rnd.random() < 0.6:
                    more["w%d" % i] = (rnd.choice(["Haus ", "Objekt ", "Wohnung "]) + w, area, "real_estate", None, "offline")
                    if rnd.random() < 0.5:
                        im["property_account"] = more["w%d" % i][0]
                if rnd.random() < 0.6:
                    more["l%d" % i] = (rnd.choice(["Darlehen ", "Kredit ", "Finanzierung "]) + (w if rnd.random() < 0.5 else str(i)), area, "liabilities", None, "bank")
                    txs.append((n, "l%d" % i, date(2025, 2, 1), -1000.0, {"cat": im.get("category", "") + "\\Zinsen" if im.get("category") and rnd.random() < 0.5 else ""})); n += 1
                    if rnd.random() < 0.4:
                        im["loans"] = [more["l%d" % i][0]]
                cfg["real_estate"].append(im)
            if rnd.random() < 0.5:
                cfg["investments"].append({"id": "iv1", "name": "Fonds", "kind": "fund", "area": rnd.choice(areas)[1], "accounts": [], "loans": [], "categories": []})
            for j in range(rnd.randint(0, 3)):
                more["x%d" % j] = (rnd.choice(["Kaution", "Kapitalkonto B", "Gesellschafterdarlehen", "Kontokorrentkredit", "Darlehen frei", "Grundstück"]) + " %d" % j,
                                   rnd.choice(areas)[0], rnd.choice(["liabilities", "real_estate"]), None, "offline")
            if more and rnd.random() < 0.3:
                cfg["investments_hidden"] = [more[rnd.choice(sorted(more))][0]]
            note = (seed, cfg, sorted(more))
            invs, _, lo = self.run_setup(txs, cfg, more)
            named = {r for im in cfg["real_estate"] for r in [im.get("property_account")] + list(im.get("loans") or []) if r}
            area_of = {k: dict(areas)[v[1]] for k, v in dict(ACCOUNTS, **more).items()}
            keys = {"property:" + im["id"]: im for im in cfg["real_estate"]}
            keys.update({"investment:" + iv["id"]: iv for iv in cfg["investments"]})
            for x in lo:
                u = x["account"].split(" | ")[0]
                self.assertNotIn(x["name"], named, note); self.assertNotIn(x["name"], cfg.get("investments_hidden") or [], note)
                self.assertEqual(x["area"], area_of[u], note)
                self.assertEqual(dict(ACCOUNTS, **more)[u][2], "real_estate" if x["kind"] == "value" else "liabilities", note)
                if x["kind"] == "loan":                     # (a deposit, a credit line, a partner's capital: never a loan)
                    self.assertNotRegex(x["name"], "Kaution|Kapitalkonto|Gesellschafterdarlehen|Kontokorrent", note)
                if x["to"]:
                    self.assertEqual(str(keys[x["to"]]["area"]), x["area"], note)
            for v in invs.values():
                self.assertEqual(v["open"], sum(1 for s in v["setup"] if s["state"] in ("missing", "gone")), note)
            # every proposal taken over (as the page does), the rest hidden: nothing is listed, each counts where it went
            for x in lo:
                tgt = keys.get(x["to"])
                if tgt is None:
                    cfg.setdefault("investments_hidden", []).append(x["name"])
                elif x["to"].startswith("property:") and x["kind"] == "value" and not tgt.get("property_account"):
                    tgt["property_account"] = x["name"]
                else:
                    tgt.setdefault("loans" if x["kind"] == "loan" else "accounts", []).append(x["name"])
            invs, lo2, _ = self.run_setup(txs, cfg, more)
            self.assertEqual(lo2, {}, note)
            for x in lo:
                if x["to"]:
                    got = next(v for v in invs.values() if v["id"] == x["to"])
                    self.assertIn(x["account"].split(" | ")[0], got["loans"] if x["kind"] == "loan" else got["accounts"], note)


class Leases(unittest.TestCase):
    """Mietverträge (leases.py): the rent of each month from its stages, with VAT where the landlord opted; the day it is due
    (n-th working day without nationwide holidays, or n-th day, in advance or at the end); Soll and Ist -- each payment of the
    tenant to the month its text names, else the oldest open one, the rest credit, a payer of two leases counted once; what an
    index clause, a graduated rent or a fixed raise lets change now, entered only by apply. All names and amounts are made up."""
    G = "g-Muster GbR"

    @staticmethod
    def lease(**more):
        base = {"tenant": "Muster Handel GmbH", "start": "2025-05", "units": [{"name": "Laden", "kind": "commercial", "area_sqm": 120}],
                "rents": [{"from": "2025-05", "net": 1000, "utilities": 200, "reason": "start"}], "vat": "taxable",
                "payers": [{"iban": "DE00 1234 5678", "name": "Muster Handel"}]}
        base.update(more)
        return leases.normalized(base)

    @staticmethod
    def tx(i, day, amount, iban="", name="x", purpose=""):
        return SimpleNamespace(id=i, booking_date=day, amount=amount, counter_iban=iban, name=name, purpose=purpose, booking_text="")

    @staticmethod
    def refs(t):
        return period_refs("%s %s" % (t.purpose, t.booking_text), t.booking_date)

    def test_rent_of_each_month_from_its_stage_with_vat(self):
        lz = self.lease(end="2027-04", rents=[{"from": "2025-05", "net": 1000, "utilities": 200, "reason": "start"},
                                              {"from": "2026-01", "net": 1050.5, "utilities": 200, "heating": 49.5, "reason": "agreement"}])
        self.assertIsNone(leases.rent_in(lz, "2025-04"))
        self.assertEqual(leases.rent_in(lz, "2025-06"), {"from": "2025-05", "net": 1000.0, "utilities": 200.0, "heating": 0.0, "other": 0.0,
                                                         "total_net": 1200.0, "vat": 228.0, "gross": 1428.0})
        r = leases.rent_in(lz, "2026-02")
        self.assertEqual((r["total_net"], r["vat"], r["gross"]), (1300.0, 247.0, 1547.0))
        self.assertIsNone(leases.rent_in(lz, "2027-05"))                    # after its end
        ex = self.lease(vat="exempt", units=[{"name": "Wohnung 2", "kind": "housing"}])
        self.assertEqual(leases.rent_in(ex, "2025-06")["gross"], 1200.0)
        r7 = self.lease(vat_rate=7, rents=[{"from": "2025-05", "net": 333.33, "reason": "start"}])
        self.assertEqual(leases.rent_in(r7, "2025-05")["vat"], 23.33)       # 7 % of 333.33 = 23.3331 -> 23.33

    def test_due_on_the_nth_working_day_without_nationwide_holidays(self):
        lz = self.lease()                                                   # 3rd working day, in advance
        self.assertEqual(leases.due_date(lz, "2026-06", holidays), date(2026, 6, 3))
        self.assertEqual(leases.due_date(lz, "2026-01", holidays), date(2026, 1, 6))      # 1 Jan a holiday, then Fri 2, Mon 5, Tue 6
        self.assertEqual(leases.due_date(lz, "2026-04", holidays), date(2026, 4, 7))      # Good Friday 3, Easter Monday 6: Wed 1, Thu 2, Tue 7
        self.assertEqual(leases.due_date(self.lease(due_workday=False), "2026-01", holidays), date(2026, 1, 3))
        self.assertEqual(leases.due_date(self.lease(in_advance=False, due_day=1, due_workday=False), "2026-06", holidays), date(2026, 7, 1))
        self.assertEqual(leases.due_date(self.lease(in_advance=False), "2026-12", holidays), date(2027, 1, 6))   # the next year's

    def test_payments_to_the_month_named_else_the_oldest_open_the_rest_credit(self):
        lz = self.lease(start="2026-01", rents=[{"from": "2026-01", "net": 1000, "utilities": 200, "reason": "start"}])   # 1428 a month
        txs = [self.tx(1, date(2026, 1, 5), 1428.0, iban="DE0012345678"),
               self.tx(2, date(2026, 3, 4), 1428.0, name="MUSTER HANDEL GMBH", purpose="Miete 03/2026"),      # names March: Feb stays open
               self.tx(3, date(2026, 4, 2), 2000.0, iban="DE00 1234 5678"),                                  # Feb in full, 572 of April
               self.tx(4, date(2026, 4, 9), -1428.0, iban="DE0012345678"),                                   # out: never rent
               self.tx(5, date(2026, 4, 9), 1428.0, iban="DE9999", name="Jemand anderes"),                   # someone else's
               self.tx(6, date(2025, 12, 1), 5000.0, iban="DE0012345678"),                                   # before the window: older rent
               self.tx(7, date(2026, 5, 20), 3000.0, iban="DE0012345678")]                                   # April's rest, May, 1428 + 572 ... credit
        acc = leases.account(lz, txs, "2026-01", "2026-05", date(2026, 5, 25), holidays, self.refs)
        got = {m["month"]: (m["gross"], m["paid"], m["open"], m["late"]) for m in acc["months"]}
        self.assertEqual(got, {"2026-01": (1428.0, 1428.0, 0.0, False), "2026-02": (1428.0, 1428.0, 0.0, False),
                               "2026-03": (1428.0, 1428.0, 0.0, False), "2026-04": (1428.0, 1428.0, 0.0, False),
                               "2026-05": (1428.0, 1428.0, 0.0, False)})
        self.assertEqual((acc["due"], acc["paid"], acc["open"], acc["credit"], acc["late"]), (7140.0, 7140.0, 0.0, 716.0, []))
        # every euro in from the tenant within the window is paid rent or credit (to the cent)
        self.assertEqual(acc["paid"] + acc["credit"], 1428.0 + 1428.0 + 2000.0 + 3000.0)
        early = leases.account(lz, txs[:2], "2026-01", "2026-05", date(2026, 5, 25), holidays, self.refs)
        self.assertEqual(early["late"], ["2026-02", "2026-04", "2026-05"])
        self.assertEqual(early["open"], 4284.0)
        # due today is not late yet; the day after it is
        one = leases.account(lz, [], "2026-06", "2026-06", date(2026, 6, 3), holidays, self.refs)
        self.assertEqual(one["late"], [])
        self.assertEqual(leases.account(lz, [], "2026-06", "2026-06", date(2026, 6, 4), holidays, self.refs)["late"], ["2026-06"])

    def test_rent_paid_ahead_is_the_month_it_names_never_an_older_ones(self):
        """December is missing, January is paid on 28 December and says so: December stays open, the payment is credit until
        January begins -- it used to settle December and to jump to January four days later."""
        lz = self.lease(start="2026-10", rents=[{"from": "2026-10", "net": 1000, "reason": "start"}], vat="exempt")
        paid = [self.tx(1, date(2026, 10, 1), 1000.0, iban="DE0012345678"), self.tx(2, date(2026, 11, 2), 1000.0, iban="DE0012345678")]
        at = lambda txs, day: leases.account(lz, txs, "2026-01", "%04d-%02d" % (day.year, day.month), day, holidays, self.refs)
        opened = lambda acc: {m["month"]: m["open"] for m in acc["months"] if m["open"]}
        for text in ("Miete Januar 2027", "Miete 01/2027", "Miete Januar"):
            with self.subTest(text=text):
                txs = paid + [self.tx(3, date(2026, 12, 28), 1000.0, iban="DE0012345678", purpose=text)]
                a = at(txs, date(2026, 12, 30))
                self.assertEqual((opened(a), a["credit"], a["late"]), ({"2026-12": 1000.0}, 1000.0, ["2026-12"]))
                b = at(txs, date(2027, 1, 2))                                    # January begun: its own payment, December still missing
                self.assertEqual((opened(b), b["credit"]), ({"2026-12": 1000.0}, 0.0))
        # more than the month to come asks for: the rest is for the oldest open; names this month and the next: both, in order
        a = at(paid + [self.tx(3, date(2026, 12, 28), 1300.0, iban="DE0012345678", purpose="Miete 01/2027")], date(2026, 12, 30))
        self.assertEqual((opened(a), a["credit"]), ({"2026-12": 700.0}, 1000.0))
        a = at(paid + [self.tx(3, date(2026, 12, 28), 1600.0, iban="DE0012345678", purpose="Miete 12/2026 und 01/2027")], date(2026, 12, 30))
        self.assertEqual((opened(a), a["credit"]), ({}, 600.0))
        # a month past the lease's end is none to keep it for
        ends = self.lease(start="2026-10", end="2026-12", rents=[{"from": "2026-10", "net": 1000, "reason": "start"}], vat="exempt")
        a = leases.account(ends, paid + [self.tx(3, date(2026, 12, 28), 1000.0, iban="DE0012345678", purpose="Miete 01/2027")], "2026-01", "2026-12",
                           date(2026, 12, 30), holidays, self.refs)
        self.assertEqual((opened(a), a["credit"]), ({}, 0.0))

    def test_a_standing_order_that_always_names_the_same_month_pays_each_month(self):
        """"Miete Januar" (no year) in every payment since January: each month's rent, not January's a year on."""
        lz = self.lease(start="2026-01", rents=[{"from": "2026-01", "net": 1000, "reason": "start"}], vat="exempt")
        txs = [self.tx(m, date(2026, m, 2), 1000.0, iban="DE0012345678", purpose="Miete Januar") for m in range(1, 13)]
        for day in (date(2026, 9, 20), date(2026, 12, 20), date(2027, 1, 2)):
            a = leases.account(lz, [t for t in txs if t.booking_date <= day], "2026-01", "%04d-%02d" % (day.year, day.month), day, holidays, self.refs)
            self.assertEqual(([m["month"] for m in a["months"] if m["open"]], a["credit"]), (["2027-01"] if day.year == 2027 else [], 0.0), day)

    def test_a_payer_of_two_leases_is_counted_once(self):
        a = self.lease(start="2026-01", rents=[{"from": "2026-01", "net": 500, "reason": "start"}], vat="exempt")
        b = self.lease(start="2026-01", tenant="Muster Handel GmbH (Lager)", units=[{"name": "Lager", "kind": "storage"}],
                       rents=[{"from": "2026-01", "net": 100, "reason": "start"}], vat="exempt")
        txs = [self.tx(i, date(2026, m, 2), 600.0, iban="DE0012345678") for i, m in enumerate((1, 2, 3), 1)]
        ra, rb = leases.account_many([a, b], txs, "2026-01", "2026-03", date(2026, 3, 20), holidays, self.refs)
        self.assertEqual((ra["paid"], rb["paid"], ra["credit"] + rb["credit"]), (1500.0, 300.0, 0.0))
        self.assertEqual((ra["late"], rb["late"]), ([], []))
        # alone, each would take all of it
        self.assertEqual(leases.account(a, txs, "2026-01", "2026-03", date(2026, 3, 20), holidays)["credit"], 300.0)

    def test_index_clause_threshold_factor_and_when(self):
        ix = {"kind": "index", "index": {"base_month": "2025-04", "threshold_percent": 5, "factor_percent": 75, "min_months": 12, "effective": "notice_second"}}
        lz = self.lease(adjust=ix)
        series = {"2025-04": 120.0, "2026-03": 125.0, "2026-04": 126.1}
        got = leases.index_check(lz, series, date(2026, 5, 15))
        self.assertEqual((got["index_month"], got["base_value"], got["change_percent"], got["reached"]), ("2026-04", 120.0, 5.08, True))
        self.assertEqual(got["new_net"], 1038.13)                           # 1000 x (100 + 5.0833 x 0.75) / 100
        self.assertEqual((got["raise_net"], got["earliest"]), (38.13, "2026-07"))      # declared in May: from the second month after
        self.assertFalse(leases.index_check(lz, {"2025-04": 120.0, "2026-04": 125.9}, date(2026, 5, 15))["reached"])   # +4.92 %
        # in points instead of percent
        pts = self.lease(adjust={"kind": "index", "index": {"base_month": "2025-04", "threshold_points": 6}})
        self.assertTrue(leases.index_check(pts, series, date(2026, 5, 15))["reached"])
        self.assertFalse(leases.index_check(pts, {"2025-04": 120.0, "2026-04": 125.99}, date(2026, 5, 15))["reached"])
        # a year unchanged first: the rent set in 2026-01, the index known for May -> not before 2027-01 (the rent agreed anew after
        # the base: measured from there -- the base moved to it; not moved, nothing is reckoned from the old one)
        rows = [{"from": "2025-05", "net": 1000, "reason": "start"}, {"from": "2026-01", "net": 1010, "reason": "agreement"}]
        self.assertEqual(leases.index_check(self.lease(adjust=ix, rents=rows), series, date(2026, 5, 15)), {"rebase": "2026-01", "reached": False})
        later = self.lease(adjust={"kind": "index", "index": dict(ix["index"], base_month="2026-01")}, rents=rows)
        w = leases.index_check(later, dict(series, **{"2026-01": 120.0}), date(2026, 5, 15))
        self.assertEqual((w["earliest"], w["waiting_months"]), ("2027-01", 8))
        # entered: the new stage carries the index it rests on -- the next check counts from there, nothing more to enter
        done = leases.apply(lz, "index", date(2026, 5, 15), series)
        self.assertEqual(done["rents"][-1], {"from": "2026-07", "reason": "index", "note": "", "net": 1038.13, "utilities": 200.0,
                                             "heating": 0.0, "other": 0.0, "index_month": "2026-04", "index_value": 126.1})
        self.assertIsNone(leases.index_check(done, series, date(2026, 5, 15)))
        with self.assertRaisesRegex(ValueError, "adjust.index.none"):
            leases.apply(done, "index", date(2026, 5, 15), series)
        nxt = dict(series, **{"2027-08": 133.0})
        self.assertEqual(leases.index_check(done, nxt, date(2027, 9, 1))["base_month"], "2026-04")
        # fallen: the same threshold the other way
        down = leases.index_check(lz, {"2025-04": 120.0, "2026-04": 113.0}, date(2026, 5, 15))
        self.assertEqual((down["reached"], down["raise_net"]), (True, -43.75))
        # no index known for its months: nothing to say
        self.assertIsNone(leases.index_check(lz, {}, date(2026, 5, 15)))
        self.assertIsNone(leases.index_check(lz, {"2025-01": 119.0}, date(2026, 5, 15)))

    def test_graduated_and_fixed_raises_due_and_entered(self):
        st = self.lease(adjust={"kind": "steps", "steps": [{"from": "2026-05", "net": 1050}, {"from": "2027-05", "net": 1100}]})
        self.assertEqual(leases.steps_check(st, date(2026, 2, 1)), [])                        # more than two months ahead
        self.assertEqual(leases.steps_check(st, date(2026, 3, 15)), [{"from": "2026-05", "net": 1050.0, "begun": False}])
        st2 = leases.apply(st, "step", date(2026, 5, 2), {})
        self.assertEqual([(r["from"], r["net"], r["utilities"], r["reason"]) for r in st2["rents"]], [("2025-05", 1000.0, 200.0, "start"), ("2026-05", 1050.0, 200.0, "step")])
        self.assertEqual(leases.steps_check(st2, date(2026, 5, 2)), [])
        with self.assertRaisesRegex(ValueError, "adjust.steps.none"):
            leases.apply(st2, "step", date(2026, 5, 2), {})
        pc = self.lease(adjust={"kind": "percent", "percent": 2.5, "every_months": 12})
        self.assertEqual(leases.percent_check(pc, date(2026, 3, 31)), {"from": "2026-05", "net": 1025.0, "begun": False})
        self.assertIsNone(leases.percent_check(pc, date(2026, 2, 27)))
        pc2 = leases.apply(pc, "percent", date(2026, 5, 3), {})
        self.assertEqual(leases.percent_check(pc2, date(2026, 5, 3)), None)
        self.assertEqual(leases.percent_check(pc2, date(2027, 4, 1))["net"], 1050.63)          # 1025 x 1.025 = 1050.625

    def test_a_changed_advance_neither_starts_the_year_anew_nor_swallows_a_step(self):
        """A new advance for the costs is no change of the net rent: the year unchanged, the fixed raise and the graduated step
        run from the net rent's last change -- and a step due in the month of the new advance is still to come, entered beside it."""
        rents = [{"from": "2025-05", "net": 1000, "utilities": 200, "reason": "start"}, {"from": "2026-05", "net": 1000, "utilities": 250, "reason": "utilities"}]
        lz = self.lease(rents=rents, adjust={"kind": "steps", "steps": [{"from": "2026-05", "net": 1050}, {"from": "2027-05", "net": 1100}]})
        self.assertEqual(leases.net_since(lz), "2025-05")
        self.assertEqual(leases.steps_check(lz, date(2026, 5, 2)), [{"from": "2026-05", "net": 1050.0, "begun": True}])
        done = leases.apply(lz, "step", date(2026, 5, 2), {})
        self.assertEqual([(r["from"], r["net"], r["utilities"]) for r in done["rents"]], [("2025-05", 1000.0, 200.0), ("2026-05", 1050.0, 250.0)])
        self.assertEqual(leases.steps_check(done, date(2026, 5, 2)), [])
        # an advance changed after the step was due: the step before it, the later entry takes the new net
        late = self.lease(rents=[rents[0], dict(rents[1], **{"from": "2026-07"})], adjust=lz["adjust"])
        done = leases.apply(late, "step", date(2026, 8, 2), {})
        self.assertEqual([(r["from"], r["net"], r["utilities"]) for r in done["rents"]], [("2025-05", 1000.0, 200.0), ("2026-05", 1050.0, 200.0), ("2026-07", 1050.0, 250.0)])
        # the fixed raise a year after the net rent, not after the advance
        pc = self.lease(rents=[rents[0], dict(rents[1], **{"from": "2026-01"})], adjust={"kind": "percent", "percent": 2.5, "every_months": 12})
        self.assertEqual(leases.percent_check(pc, date(2026, 4, 1)), {"from": "2026-05", "net": 1025.0, "begun": False})
        # the index of a home: a year after the net rent, not after the advance
        ix = self.lease(rents=[rents[0], dict(rents[1], **{"from": "2026-03"})], adjust={"kind": "index", "index": {"base_month": "2025-05", "min_months": 12, "effective": "notice_second"}})
        self.assertEqual(leases.index_check(ix, {"2025-05": 100.0, "2026-03": 103.0}, date(2026, 4, 10))["earliest"], "2026-06")
        # ... one entered for a month still to come holds up nothing; by itself: the month the index reached it, not the one after the advance
        ix = self.lease(rents=[rents[0], dict(rents[1], **{"from": "2027-01"})], adjust=ix["adjust"])
        self.assertEqual(leases.index_check(ix, {"2025-05": 100.0, "2026-10": 105.0}, date(2026, 11, 10))["earliest"], "2027-01")
        ix = self.lease(rents=[rents[0], dict(rents[1], **{"from": "2026-03"})], adjust={"kind": "index", "index": {"base_month": "2025-05", "threshold_percent": 5, "min_months": 0, "effective": "auto"}})
        got = leases.index_check(ix, {"2025-05": 100.0, "2025-12": 105.0, "2026-03": 106.5}, date(2026, 4, 20))
        self.assertEqual((got["index_month"], got["new_net"], got["earliest"]), ("2025-12", 1050.0, "2026-01"))

    def test_an_automatic_index_clause_counts_from_the_first_month_that_reached_it(self):
        lz = self.lease(adjust={"kind": "index", "index": {"base_month": "2025-05", "threshold_percent": 5, "min_months": 0, "effective": "auto"}})
        series = {"2025-05": 100.0, "2025-11": 104.9, "2025-12": 105.0, "2026-01": 105.4, "2026-02": 106.0}
        got = leases.index_check(lz, series, date(2026, 3, 20))
        self.assertEqual((got["index_month"], got["reached"], got["new_net"], got["earliest"]), ("2025-12", True, 1050.0, "2026-01"))

    def test_a_rent_paid_twice_and_sent_back_is_no_rent(self):
        """The landlord sends the second payment back: neither a credit nor a month paid -- a deposit or a credit of the costs is."""
        lz = self.lease(start="2026-01", rents=[{"from": "2026-01", "net": 1000, "reason": "start"}], vat="exempt")
        pays = [self.tx(i, d, 1000.0, iban="DE0012345678", purpose="Miete") for i, d in enumerate((date(2026, 1, 2), date(2026, 1, 5), date(2026, 2, 2)), 1)]
        for purpose, credit in (("Rückzahlung doppelte Miete Januar", 0.0), ("Erstattung überzahlte Miete", 0.0), ("Rückzahlung Mietkaution", 1000.0),
                                ("Guthaben Nebenkostenabrechnung Miete", 1000.0)):
            back = self.tx(9, date(2026, 1, 9), -1000.0, iban="DE0012345678", purpose=purpose)
            a = leases.account(lz, pays + [back], "2026-01", "2026-02", date(2026, 2, 20), holidays, self.refs)
            self.assertEqual((a["credit"], [m["month"] for m in a["months"] if m["open"]]), (credit, []), purpose)

    def test_the_index_is_wanted_while_a_lease_that_runs_follows_it(self):
        ix = {"kind": "index", "index": {"base_month": "2025-05", "threshold_percent": 5}}
        day = date(2026, 11, 4)
        cfg = lambda *ls: {"real_estate": [{"id": "a", "leases": [self.lease()]}, {"id": "b", "leases": list(ls)}]}
        self.assertTrue(leases.wants_index(cfg(self.lease(adjust=ix)), day))
        self.assertTrue(leases.wants_index(cfg(self.lease(adjust=ix, end="2026-11")), day))            # ends this month: still runs
        self.assertTrue(leases.wants_index(cfg({"x": 1}, self.lease(adjust=ix)), day))                 # (beside one that cannot be read)
        for no in (cfg(), cfg(self.lease(adjust=ix, end="2026-10")),                                        # ended
                   cfg(self.lease(adjust={"kind": "steps", "steps": [{"from": "2027-01", "net": 1100}]})),
                   cfg(dict(self.lease(adjust=ix), start="2026-13")),                                       # cannot be read
                   {"real_estate": [{"id": "a", "leases": 5}, "x", None]}, {"real_estate": "x"}, {}, None, [], "x"):
            with self.subTest(config=no):
                self.assertFalse(leases.wants_index(no, day))
        # ... and the report's view of the leases stands such settings too: none of them, the readable one beside them as ever
        led = make_ledger([])
        for junk in ({"real_estate": [{"id": "a", "leases": 5}, "x", None, {"id": "b", "leases": "x"}, {"id": "c", "leases": []}]},
                     {"real_estate": "x"}, {}, None, [], "x"):
            with self.subTest(status=junk):
                self.assertEqual(leases.status(led, junk, [], day, {}), {})
        mixed = {"real_estate": [{"id": "a", "leases": 5}, {"id": "b", "leases": [7, self.lease(adjust=ix)]}]}
        got = leases.status(led, mixed, [], day, {})
        self.assertEqual(list(got), ["b"]); self.assertEqual(len(got["b"]), 2)

    def test_what_cannot_be_a_lease_names_its_field(self):
        ok = {"start": "2026-01", "rents": [{"from": "2026-01", "net": 1}]}
        for bad, key in (([], "lease"), (dict(ok, start="2026-13"), "month"), (dict(ok, rents=[]), "rents"),
                         (dict(ok, rents=[{"from": "2026-02", "net": 1}]), "rents.first"),
                         (dict(ok, rents=[{"from": "2026-01", "net": 1}, {"from": "2026-01", "net": 2}]), "rents.from"),
                         (dict(ok, rents=[{"from": "2026-01", "net": -1}]), "number"),
                         (dict(ok, end="2025-12"), "end"), (dict(ok, vat="maybe"), "vat"),
                         (dict(ok, vat="taxable", units=[{"kind": "housing"}]), "vat.housing"),
                         (dict(ok, units=[{"kind": "castle"}]), "units.kind"), (dict(ok, adjust={"kind": "moon"}), "adjust.kind"),
                         (dict(ok, adjust={"kind": "index", "index": {}}), "adjust.index.base"),
                         (dict(ok, adjust={"kind": "steps", "steps": []}), "adjust.steps"),
                         (dict(ok, rents=[{"from": "2026-01", "net": True}]), "number")):
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, "^" + re.escape(key)):
                leases.normalized(bad)
        # what a page sends beyond a lease's fields is not kept; every field there, the same again when read again
        lz = leases.normalized(dict(ok, secret="x", payers=[{"iban": "de00 1234", "name": " A "}, {"iban": "", "name": ""}]))
        self.assertNotIn("secret", lz)
        self.assertEqual(lz["payers"], [{"iban": "DE001234", "name": "A"}])
        self.assertEqual(leases.normalized(lz), lz)

    def test_status_of_each_property_from_the_payments_of_its_area(self):
        cfg = {"real_estate": [{"id": "p1", "name": "Parkweg", "area": self.G, "leases": [
            dict(self.lease(start="2026-01", rents=[{"from": "2026-01", "net": 1000, "reason": "start"}], vat="exempt"), id="l1"),
            {"id": "l2", "tenant": "Kaputt", "start": "2026-1"}]}]}
        txs = [(1, "kk", date(2026, 1, 5), 1000.0, {"iban": "DE0012345678"}), (2, "kk", date(2026, 2, 4), 1000.0, {"name": "Muster Handel GmbH"}),
               (3, "giro", date(2026, 3, 4), 1000.0, {"iban": "DE0012345678"})]          # (into another area's account: not this rent)
        led = make_ledger(txs)
        config = core.merged_config(dict(cfg, balance={"roles": {k: v[2] for k, v in ACCOUNTS.items()}}))
        got = leases.status(led, config, core.bereiche_for(led, config), date(2026, 3, 20), {}, holidays, self.refs)["p1"]
        self.assertEqual([x["id"] for x in got], ["l1", "l2"])
        self.assertEqual((got[0]["year"], got[0]["late"], got[0]["rent"]["gross"]), ({"due": 3000.0, "paid": 2000.0, "open": 1000.0}, ["2026-03"], 1000.0))
        self.assertEqual(got[1], {"id": "l2", "tenant": "Kaputt", "error": "month '2026-1'"})
        # reckoned from another month (the report of an earlier period, area_report.py): its months from there on, each as before
        cfg["real_estate"][0]["leases"][0].update(start="2023-05", rents=[{"from": "2023-05", "net": 1000, "reason": "start"}])
        config = core.merged_config(dict(cfg, balance={"roles": {k: v[2] for k, v in ACCOUNTS.items()}}))
        run = lambda **more: leases.status(led, config, core.bereiche_for(led, config), date(2026, 3, 20), {}, holidays, self.refs, **more)["p1"][0]["months"]
        self.assertEqual((run()[0]["month"], run(since="2022-01")[0]["month"], run(since="2026-02")[0]["month"]), ("2025-01", "2023-05", "2026-02"))
        self.assertEqual(len(run(since="2022-01")), 35)

    # -- what the bank's bookings leave open: never a month missing that was paid
    def test_a_debit_that_went_back_paid_nothing(self):
        """The bank returns a debit: the month is open again, with or without its fee on top; debited anew it is paid. Any other
        money sent to the tenant (a deposit, a balance) takes no payment back."""
        lz = self.lease(start="2026-01", rents=[{"from": "2026-01", "net": 1000, "reason": "start"}], vat="exempt")
        pay = lambda i, d, a, **m: self.tx(i, d, a, iban="DE0012345678", **m)
        acc = lambda *txs: leases.account(lz, txs, "2026-01", "2026-02", date(2026, 2, 27), holidays, self.refs)
        jan, feb = pay(1, date(2026, 1, 5), 1000.0), pay(2, date(2026, 2, 4), 1000.0, purpose="Miete 02/2026")
        for text, amount in (("Rücklastschrift Miete 02/2026", 1000.0), ("RETOURE SEPA-LASTSCHRIFT", 1003.5), ("Rueckgabe Lastschrift", 1015.0)):
            a = acc(jan, feb, pay(3, date(2026, 2, 9), -amount, purpose=text))
            self.assertEqual([(m["paid"], m["late"]) for m in a["months"]], [(1000.0, False), (0.0, True)], text)
            self.assertEqual((a["credit"], a["returned"]), (0.0, [{"date": "2026-02-04", "amount": 1000.0, "back": "2026-02-09"}]))
        gone = pay(3, date(2026, 2, 9), -1000.0, purpose="Rücklastschrift")
        a = acc(jan, feb, gone, pay(4, date(2026, 2, 16), 1000.0))                                        # debited anew
        self.assertEqual((a["open"], a["late"], len(a["returned"])), (0.0, [], 1))
        a = acc(jan, feb, gone, pay(4, date(2026, 2, 10), -1000.0, purpose="Rücklastschrift"))             # both went back
        self.assertEqual((a["paid"], len(a["returned"])), (0.0, 2))
        for other in (pay(3, date(2026, 2, 9), -1000.0, purpose="Kaution"), pay(3, date(2026, 2, 9), -1015.01, purpose="Rücklastschrift"),
                      pay(3, date(2026, 2, 9), -999.99, purpose="Rücklastschrift"), pay(3, date(2026, 1, 4), -1000.0, purpose="Rücklastschrift"),
                      self.tx(3, date(2026, 2, 9), -1000.0, iban="DE99", purpose="Rücklastschrift")):
            a = acc(jan, feb, other)
            self.assertEqual((a["paid"], a["returned"]), (2000.0, []), other)
        late = leases.account(lz, [jan, pay(3, date(2026, 3, 17), -1000.0, purpose="Rücklastschrift")], "2026-01", "2026-03", date(2026, 3, 27), holidays, self.refs)
        self.assertEqual(late["paid"], 1000.0)                                                              # 71 days on: none of it

    def test_two_tenants_of_one_name_with_ibans_of_their_own_stay_apart(self):
        """The same name and rent, each paying from an IBAN of its own: the debit that went back is the one of the IBAN it went to,
        the accounts each rent goes to are known apart; an unknown IBAN is told by the name alone, the older due first."""
        two = [self.lease(tenant="Erika Muster %d" % k, vat="exempt", start="2026-01", rents=[{"from": "2026-01", "net": 1000, "reason": "start"}],
                          payers=[{"iban": "DE0%d" % k, "name": "Muster"}]) for k in (1, 2)]
        pay = lambda i, d, a, k, **m: self.tx(i, d, a, iban="DE0%d" % k, name="Muster", **m)
        txs = [pay(1, date(2026, 1, 5), 1000.0, 1), pay(2, date(2026, 1, 6), 1000.0, 2), pay(3, date(2026, 1, 9), -1000.0, 1, purpose="Rücklastschrift")]
        a, b = leases.account_many(two, txs, "2026-01", "2026-01", date(2026, 1, 27), holidays, self.refs)
        self.assertEqual([(x["paid"], len(x["returned"])) for x in (a, b)], [(0.0, 1), (1000.0, 0)])
        a, b = leases.account_many(two, txs + [pay(4, date(2026, 1, 20), 1000.0, 9)], "2026-01", "2026-01", date(2026, 1, 27), holidays, self.refs)
        self.assertEqual([x["paid"] for x in (a, b)], [1000.0, 1000.0])
        led = make_ledger([(1, "tg", date(2026, 1, 5), 1000.0, {"iban": "DE01", "name": "Muster"}), (2, "vd", date(2026, 3, 6), 1000.0, {"iban": "DE02", "name": "Muster"})])
        self.assertEqual(leases.known_days(led, {}, two, [led.accounts[k] for k in ("tg", "vd")], [date(2025, 1, 1)] * 2), [date(2026, 1, 5), date(2026, 3, 6)])

    def monthly(self, first, n, day, text, amount=1000.0, i0=1, **more):
        """A payment a month from the month first on: day days after its first (before it: negative), its text by the month."""
        out = []
        for k in range(n):
            m = leases.add_months(first, k)
            out.append(self.tx(i0 + k, leases.first_day(m) + timedelta(days=day), amount, iban="DE0012345678", purpose=text(m) if callable(text) else text, **more))
        return out

    def test_months_before_the_first_booking_known_are_unknown_and_take_no_payment(self):
        """The account's bookings begin on 28 September: October to December, paid on time as "Miete", are paid -- they used to
        fill January to March, and three months seemed missing."""
        lz = self.lease(start="2026-01", rents=[{"from": "2026-01", "net": 1000, "reason": "start"}], vat="exempt")
        day = date(2026, 12, 23)
        at = lambda txs, known: leases.account_many([lz], txs, "2025-01", "2026-12", day, holidays, self.refs, [known])[0]
        paid = self.monthly("2026-10", 3, 0, "Miete")
        a = at(paid, date(2026, 9, 28))
        self.assertEqual([m["month"] for m in a["months"] if m["unknown"]], ["2026-%02d" % m for m in range(1, 10)])
        self.assertEqual((a["late"], a["due"], a["open"]), ([], 3000.0, 0.0))
        self.assertEqual([m["late"] for m in at(paid[:2], date(2026, 9, 28))["months"]][-3:], [False, False, True])                # December missing: seen
        self.assertEqual(at(paid[:1] + paid[2:], date(2026, 9, 12))["late"], ["2026-12"])                        # (one of three: the last)
        # known from 2 November on, November's rent paid on 30 October (not seen): unknown, never missing
        a = at([self.tx(2, date(2026, 11, 30), 1000.0, iban="DE0012345678", purpose="Miete Dezember")], date(2026, 11, 2))
        self.assertEqual((a["late"], [m["month"] for m in a["months"] if m["unknown"]][-1]), ([], "2026-11"))
        # a month before that is known to be paid is; one its payment names as well; nothing known at all: nothing missing
        a = at([self.tx(1, date(2026, 9, 2), 1000.0, iban="DE0012345678")] + paid, date(2026, 9, 2))
        self.assertEqual(([m["paid"] for m in a["months"]][-4:], a["credit"]), ([1000.0] * 4, 0.0))
        for on, want in ((date(2026, 10, 1), "2026-03"), (date(2026, 12, 1), "2026-11")):                       # (later on nothing tells: the first one known)
            a = at([self.tx(1, on, 1000.0, iban="DE0012345678", purpose="Miete 03/2026")], date(2026, 9, 28))
            self.assertEqual(([(m["month"], m["paid"]) for m in a["months"] if m["paid"]], a["aside"]), ([(want, 1000.0)], []))
        self.assertEqual((at([], None)["late"], at([], None)["open"]), ([], 0.0))

    def test_a_text_that_never_changes_names_no_older_month(self):
        """A standing order that says "Miete ab 06/2024" or "Miete Juni 2025" every month pays each month -- once those months
        are before the January the account begins with, it used to count for nothing."""
        for start, text, days in (("2024-06", "Miete ab 06/2024", (date(2026, 12, 23), date(2027, 1, 15))), ("2025-06", "Miete Juni 2025", (date(2026, 12, 23), date(2027, 1, 15))),
                                  ("2026-01", "Miete bis 12/2026", (date(2026, 3, 20), date(2026, 11, 20)))):
            lz = self.lease(start=start, rents=[{"from": start, "net": 1000, "reason": "start"}], vat="exempt")
            for day in days:
                to = "%04d-%02d" % (day.year, day.month)
                txs = [t for t in self.monthly(start, 40, 1, text) if t.booking_date <= day]
                a = leases.account(lz, txs, "%d-01" % (day.year - 1), to, day, holidays, self.refs)
                self.assertEqual((a["late"], a["open"], a["credit"]), ([], 0.0, 0.0), (text, day))
                a = leases.account(lz, txs[:-1], "%d-01" % (day.year - 1), to, day, holidays, self.refs)
                self.assertEqual(a["late"], [to], (text, day))
        # a single payment that names an older month is that month's, and said so
        lz = self.lease(start="2024-06", rents=[{"from": "2024-06", "net": 1000, "reason": "start"}], vat="exempt")
        txs = self.monthly("2026-01", 11, 1, "Miete") + [self.tx(99, date(2026, 12, 2), 1000.0, iban="DE0012345678", purpose="Nachzahlung Miete 11/2025")]
        a = leases.account(lz, txs, "2026-01", "2026-12", date(2026, 12, 23), holidays, self.refs)
        self.assertEqual((a["late"], a["aside"]), (["2026-12"], [{"id": 99, "why": "older", "amount": 1000.0}]))

    def test_rent_paid_ahead_at_the_turn_of_the_window(self):
        """The rent comes on the 20th of the month before, as "Miete": nothing is missing, whatever January the account begins
        with -- it used to leave December's payment for January out. Paid late, December's stays December's."""
        for start in ("2024-06", "2025-06", "2026-01"):
            lz = self.lease(start=start, rents=[{"from": start, "net": 1000, "reason": "start"}], vat="exempt")
            for day in (date(2026, 12, 23), date(2027, 1, 15), date(2027, 1, 22)):
                txs = [t for t in self.monthly(start, 40, -12, "Miete") if t.booking_date <= day]
                a = leases.account(lz, txs, "%d-01" % (day.year - 1), "%04d-%02d" % (day.year, day.month), day, holidays, self.refs)
                self.assertEqual((a["late"], a["open"], a["credit"]), ([], 0.0, 1000.0 if day.day > 20 else 0.0), (start, day))
        lz = self.lease(start="2024-06", rents=[{"from": "2024-06", "net": 1000, "reason": "start"}], vat="exempt")
        txs = self.monthly("2025-09", 3, 1, "Miete") + [self.tx(50, date(2025, 12, 19), 1000.0, iban="DE0012345678", purpose="Miete")] + self.monthly("2026-01", 12, 1, "Miete", i0=60)
        a = leases.account(lz, txs, "2026-01", "2027-01", date(2027, 1, 15), holidays, self.refs)
        self.assertEqual((a["late"], a["credit"]), (["2027-01"], 0.0))

    def test_what_a_payment_calls_a_deposit_or_a_balance_is_no_rent(self):
        lz = self.lease(start="2026-10", rents=[{"from": "2026-10", "net": 800, "utilities": 200, "reason": "start"}], vat="exempt")
        at = lambda *txs: leases.account(lz, list(txs), "2025-01", "2026-12", date(2026, 12, 23), holidays, self.refs)
        rent = self.monthly("2026-10", 2, 1, "Miete")
        for text, why in (("Kaution Wohnung 2", "deposit"), ("Mietkaution 1. Rate", "deposit"), ("Nebenkosten Nachzahlung 2025", "charges"), ("NK-Abrechnung 2025", "charges")):
            a = at(*rent, self.tx(9, date(2026, 12, 2), 1000.0, iban="DE0012345678", purpose=text))
            self.assertEqual((a["late"], a["credit"], a["aside"]), (["2026-12"], 0.0, [{"id": 9, "why": why, "amount": 1000.0}]), text)
        for text in ("Miete und Kaution", "Miete incl. NK", "Nebenkostenvorauszahlung laut Abrechnung", "Nachzahlung Miete Dezember", "NK 12/2026", "Abschlag Nebenkosten Abrechnung"):
            a = at(*rent, self.tx(9, date(2026, 12, 2), 1000.0, iban="DE0012345678", purpose=text))
            self.assertEqual((a["late"], a["aside"]), ([], []), text)

    def test_a_payment_goes_to_the_lease_it_is_meant_for(self):
        """A shop and a parking space of one payer, both open: 119 € is the parking space's rent, whether the payment names the
        month, the space or nothing; what tells neither goes to the first due, as ever."""
        shop = self.lease(start="2026-09", rents=[{"from": "2026-09", "net": 1428, "reason": "start"}], vat="exempt")
        park = self.lease(start="2026-09", tenant="Muster Handel GmbH (Stellplätze)", units=[{"name": "Nr. 7", "kind": "parking"}],
                          rents=[{"from": "2026-09", "net": 119, "reason": "start"}], vat="exempt")
        both = self.monthly("2026-09", 3, 1, "Miete", 1547.0)
        opened = lambda *txs: [sum(m["open"] for m in a["months"]) for a in leases.account_many([shop, park], both + list(txs), "2025-01", "2026-12", date(2026, 12, 23), holidays, self.refs)]
        pay = lambda amount, text="": self.tx(50, date(2026, 12, 2), amount, iban="DE0012345678", purpose=text)
        self.assertEqual(opened(), [1428.0, 119.0])
        for amount, text, want in ((119.0, "Miete 12/2026", [1428.0, 0.0]), (119.0, "", [1428.0, 0.0]), (119.0, "Stellplätze 12/2026", [1428.0, 0.0]),
                                   (60.0, "Stellplatz", [1428.0, 59.0]), (1428.0, "", [0.0, 119.0]), (1428.0, "Miete 12/2026", [0.0, 119.0]),
                                   (1547.0, "", [0.0, 0.0]), (1547.0, "Miete 12/2026", [0.0, 0.0]), (100.0, "Miete 12/2026", [1328.0, 119.0]),
                                   (200.0, "Stellplatz", [1347.0, 0.0]), (200.0, "Laden und Stellplatz", [1228.0, 119.0])):
            self.assertEqual(opened(pay(amount, text)), want, (amount, text))
        # two flats alike but for their number; two months of one paid at once
        one, two = (self.lease(start="2026-10", units=[{"name": "Wohnung %d" % n, "kind": "housing"}], rents=[{"from": "2026-10", "net": 500 + n, "reason": "start"}], vat="exempt") for n in (1, 2))
        got = lambda amount, text="": [sum(m["open"] for m in a["months"]) for a in leases.account_many([one, two], [pay(amount, text)], "2025-01", "2026-11", date(2026, 12, 2), holidays, self.refs)]
        self.assertEqual(got(502.0, "Miete Wohnung 2"), [1002.0, 502.0])
        self.assertEqual(got(1004.0), [1002.0, 0.0])
        # the month its text names is paid already: the flat whose rent it is to the cent
        paid = lambda *txs: [sum(m["open"] for m in a["months"]) for a in leases.account_many([one, two], list(txs), "2025-01", "2026-11", date(2026, 12, 2), holidays, self.refs)]
        first = [self.tx(80 + i, date(2026, 10, 3 + i), 501.0 + i, iban="DE0012345678", purpose="Miete Wohnung %d 10/2026" % (i + 1)) for i in (0, 1)]
        self.assertEqual(paid(*first, pay(502.0, "Miete 10/2026")), [501.0, 0.0])

    def test_one_rent_as_high_as_two_others_together(self):
        """Three leases of one payer, 500, 500 and 1,000 €: whichever of a day's payments the bank lists first, each pays its own -- the 1,000
        took the two others' month, their 500 the next one, and the third was called late. What one payment is for several still is."""
        group = [self.lease(start="2026-06", tenant="Mieter %d" % k, units=[{"name": "Einheit %d" % k, "kind": "commercial"}],
                            rents=[{"from": "2026-06", "net": net, "reason": "start"}], vat="exempt") for k, net in enumerate((500, 500, 1000))]
        late = lambda txs: [a["late"] for a in leases.account_many(group, txs, "2026-01", "2026-08", date(2026, 8, 17), holidays, self.refs)]
        for order in ((500, 500, 1000), (1000, 500, 500), (500, 1000, 500), (1000, 1000), (2000,)):
            txs = [self.tx(10 * k + i, date(2026, k, 2), float(v), iban="DE0012345678", purpose="Miete") for k in (6, 7, 8) for i, v in enumerate(order)]
            self.assertEqual(late(txs), [[], [], []], order)
        self.assertEqual(sum(len(x) for x in late(txs[:2])), 3)          # (August not paid: seen for each)

    def test_the_same_month_named_twice_in_one_month(self):
        """"Miete April" on 1 and on 29 March -- a standing order that says so all year: the second is March's rent, not April's, and March not late."""
        lz = self.lease(start="2024-04", in_advance=False, rents=[{"from": "2024-04", "net": 1000, "reason": "start"}], vat="exempt")
        txs = [self.tx(i, day, 1000.0, iban="DE0012345678", purpose="Miete April") for i, day in enumerate((date(2027, 3, 1), date(2027, 3, 29)))]
        a = leases.account_many([lz], txs, "2026-01", "2027-04", date(2027, 4, 22), holidays, self.refs, [date(2027, 2, 24)])[0]
        self.assertEqual((a["late"], {m["month"]: m["paid"] for m in a["months"][-3:]}), ([], {"2027-02": 1000.0, "2027-03": 1000.0, "2027-04": 0.0}))

    def test_an_older_month_named_across_months_without_rent(self):
        """A payment naming June, from before the accounts' window, and December, with free months between them: June's rent is June's --
        not March's, which is open."""
        lz = leases.normalized({"tenant": "Mieter", "start": "2024-11", "units": [{"name": "E", "kind": "parking"}], "vat": "exempt", "due_day": 3, "payers": [{"name": "Mieter"}],
                                "rents": [{"from": "2024-11", "net": 100, "reason": "start"}, {"from": "2025-07", "net": 0, "reason": "step"}, {"from": "2025-12", "net": 900, "reason": "step"}]})
        pay = lambda n, d, amount, text: self.tx(n, d, amount, name="Mieter", purpose=text)
        txs = [pay(1, date(2025, 12, 26), 1000, "Miete 06/2025, 12/2025"), pay(2, date(2026, 1, 4), 900, "Miete 01/2026"), pay(3, date(2026, 2, 4), 900, "Miete 02/2026")]
        acc = leases.account_many([lz], txs, "2025-12", "2026-03", date(2026, 3, 20), None, self.refs)[0]
        self.assertEqual([(m["month"], m["paid"]) for m in acc["months"]], [("2025-12", 900.0), ("2026-01", 900.0), ("2026-02", 900.0), ("2026-03", 0.0)])
        self.assertEqual([(x["id"], x["why"], x["amount"]) for x in acc["aside"]], [(1, "older", 100.0)])
        # rent in a month between that it does not name: what is over is that of the oldest open month, as before
        due = leases.normalized(dict(lz, rents=[{"from": "2024-11", "net": 100, "reason": "start"}, {"from": "2025-12", "net": 900, "reason": "step"}]))
        acc = leases.account_many([due], txs, "2025-12", "2026-03", date(2026, 3, 20), None, self.refs)[0]
        self.assertEqual([m["paid"] for m in acc["months"]], [900.0, 900.0, 900.0, 100.0])

    def test_of_one_days_payments_the_one_naming_its_month_goes_first(self):
        """One payer, two leases, two payments on one day: "Miete Juli" is July's, the other the oldest open rent -- whichever the bank
        lists first, as in the tax return (vat_rent)."""
        lz = lambda name, net: leases.normalized({"tenant": name, "start": "2026-05", "units": [{"name": name, "kind": "parking"}], "vat": "exempt", "due_day": 3,
                                                  "payers": [{"name": "Zahler"}], "rents": [{"from": "2026-05", "net": net, "reason": "start"}]})
        pay = lambda n, d, amount, text: self.tx(n, d, amount, name="Zahler", purpose=text)
        first = [pay(1, date(2026, 5, 4), 700, "Miete 05/2026"), pay(4, date(2026, 6, 3), 600, "Miete 06/2026")]          # (100 of June open)
        got = []
        for a, b in ((2, 3), (3, 2)):
            txs = first + [pay(a, date(2026, 7, 3), 300, "Miete"), pay(b, date(2026, 7, 3), 200, "Miete Juli")]
            acc = leases.account_many([lz("Garage", 300), lz("Halle", 400)], txs, "2026-05", "2026-07", date(2026, 7, 20), None, self.refs)
            got.append([[m["paid"] for m in x["months"]] for x in acc])
        self.assertEqual(got[0], got[1])
        self.assertEqual(got[0], [[300.0, 300.0, 300.0], [400.0, 400.0, 100.0]])

    def test_a_tenant_called_like_a_month(self):
        """"Miete Jan Muster-Ott" is no rent of January: one payer for two tenants, the other's January missing -- February's payment for Jan
        stays Jan's. The same for Mai Müller, written by a bank; "Miete Jan" and "Miete Mai Otto" name the month."""
        lz = lambda name: leases.normalized({"tenant": name, "start": "2026-01", "units": [{"name": name, "kind": "housing"}], "vat": "exempt", "due_day": 3,
                                             "payers": [{"name": "Amt"}], "rents": [{"from": "2026-01", "net": 500, "reason": "start"}]})
        pay = lambda n, d, text: self.tx(n, d, 500, name="Amt", purpose=text)
        txs = [pay(1, date(2026, 1, 2), "Miete Jan Muster-Ott"), pay(2, date(2026, 2, 2), "Miete Jan Muster-Ott"), pay(3, date(2026, 2, 2), "Miete")]
        acc = leases.account_many([lz("Erika Beispiel"), lz("Jan Muster-Ott")], txs, "2026-01", "2026-02", date(2026, 2, 20), None, self.refs)
        self.assertEqual([[m["paid"] for m in x["months"]] for x in acc], [[500.0, 0.0], [500.0, 500.0]])
        said = lambda name, text: leases.months_named(pay(9, date(2026, 2, 2), text), leases.nameless([lz(name)], self.refs))
        self.assertEqual([said("Jan Muster-Ott", x) for x in ("Miete Jan Muster-Ott", "Miete Jan", "Miete Jan 2026 Jan Muster-Ott", "MIETE JAN MUSTER")], [[], ["2026-01"], ["2026-01"], []])
        self.assertEqual([said("Mai Müller", x) for x in ("Miete MAI MUELLER", "Miete Mai Müller 02/2026")], [[], ["2026-02"]])
        self.assertEqual([said(n, "Miete Jan Otto") for n in ("Erika Otto", "Jan Beispiel")], [["2026-01"], ["2026-01"]])

    def test_december_before_the_accounts_window_is_no_first_rent_of_a_later_lease(self):
        """One payer, a lease since November and one from March on; the accounts known since 19 December: his 1,428 € of 29 December are the
        first one's December (whether it was paid before, nothing tells) -- not the second one's first rent, 62 days ahead."""
        one = self.lease(start="2025-11", in_advance=False, rents=[{"from": "2025-11", "net": 1428, "reason": "start"}], vat="exempt")
        two = self.lease(start="2026-03", in_advance=False, tenant="Mieter 2", rents=[{"from": "2026-03", "net": 502, "reason": "start"}], vat="exempt")
        pays = [(date(2025, 12, 29), 1428.0), (date(2026, 1, 29), 1428.0), (date(2026, 2, 27), 1428.0), (date(2026, 3, 30), 1428.0), (date(2026, 3, 30), 502.0)]
        txs = [self.tx(i, day, v, iban="DE0012345678", purpose="Miete") for i, (day, v) in enumerate(pays)]
        a = leases.account_many([one, two], txs, "2026-01", "2026-04", date(2026, 4, 20), holidays, self.refs, [date(2025, 12, 19)] * 2)
        self.assertEqual([x["late"] for x in a], [[], []])
        self.assertEqual([[m["paid"] for m in x["months"]] for x in a], [[1428.0, 1428.0, 1428.0, 0.0], [502.0, 0.0]])

    def test_a_raise_of_less_than_a_cent_is_none(self):
        """A yearly raise of 2.5 % on five cents of rent comes to the same: nothing to enter -- else it is proposed for ever."""
        lz = self.lease(start="2024-01", rents=[{"from": "2024-01", "net": 0.05, "reason": "start"}], vat="exempt", adjust={"kind": "percent", "percent": 2.5, "every_months": 12})
        self.assertIsNone(leases.percent_check(lz, date(2026, 10, 11)))
        self.assertEqual(leases.percent_check(dict(lz, rents=[dict(lz["rents"][0], net=1)]), date(2026, 10, 11))["net"], 1.03)

    def test_the_first_rent_of_a_lease_that_begins_the_window(self):
        """A lease from January of last year on -- the first month looked at --, its rent paid at the end of the month: that is January's,
        no older month's (there was none)."""
        lz = self.lease(start="2025-01", in_advance=False, due_day=3, rents=[{"from": "2025-01", "net": 1000, "reason": "start"}], vat="exempt")
        txs = [self.tx(1, date(2025, 1, 10), 1000.0, iban="DE0012345678", purpose="Miete"), self.tx(2, date(2025, 3, 3), 1000.0, iban="DE0012345678", purpose="Miete")]
        a = leases.account(lz, txs, "2025-01", "2025-03", date(2025, 3, 20), holidays, self.refs)
        self.assertEqual(([m["paid"] for m in a["months"]], a["aside"]), ([1000.0, 1000.0, 0.0], []))

    def test_the_same_month_of_two_years(self):
        """"April" paid late in June, "April" paid at the end of the next March: each its own year's -- the text comes no more often."""
        lz = self.lease(start="2025-01", due_day=3, rents=[{"from": "2025-01", "net": 1000, "reason": "start"}], vat="exempt")
        txs = [self.tx(m, date(2025, m, 3), 1000.0, iban="DE0012345678", purpose="") for m in (1, 2, 3, 5, 6, 7, 8, 9, 10, 11)]
        txs += [self.tx(20, date(2025, 6, 20), 1000.0, iban="DE0012345678", purpose="April"), self.tx(21, date(2026, 3, 29), 1000.0, iban="DE0012345678", purpose="April")]
        a = leases.account(lz, txs, "2025-01", "2026-03", date(2026, 3, 31), holidays, self.refs)
        self.assertEqual((a["late"], a["credit"]), (["2025-12", "2026-01", "2026-02", "2026-03"], 1000.0))

    def test_a_text_that_came_too_early_for_its_month_names_none(self):
        """"Miete August" on 12 June and again on 12 July, the first two payments known: it came too early to mean August, so it is
        a text that never changes -- June and July paid, not June and August. One of them missing: that one is late."""
        lz = self.lease(start="2023-08", due_day=15, due_workday=False, rents=[{"from": "2023-08", "net": 500, "reason": "start"}], vat="exempt")
        june, july = (self.tx(m, date(2026, m, 12), 500.0, iban="DE0012345678", purpose="Miete August") for m in (6, 7))
        at = lambda *txs, day=date(2026, 8, 3): leases.account_many([lz], list(txs), "2025-01", "2026-08", day, holidays, self.refs, [date(2026, 5, 23)])[0]
        a = at(june, july)
        self.assertEqual((a["late"], a["open"], a["credit"], a["aside"]), ([], 500.0, 0.0, []))                    # (August, due on the 15th)
        self.assertEqual(at(june)["late"], ["2026-07"])
        self.assertEqual(at(june, july, day=date(2026, 8, 20))["late"], ["2026-08"])
        # the next year's August is another one: taken at its word again
        a = at(june, self.tx(9, date(2027, 7, 28), 500.0, iban="DE0012345678", purpose="Miete August"), day=date(2027, 7, 30))
        self.assertEqual(a["aside"], [{"id": 9, "why": "ahead", "amount": 500.0}])

    def test_what_was_paid_before_the_accounts_were_known_is_unknown_not_late(self):
        """The first payment known, on 15 January, is for February: January's came a month before it, the day before the accounts were
        known -- unknown, not late. Known for longer, it would show: late. Paid after all, it is paid."""
        lz = self.lease(start="2025-02", due_day=15, due_workday=False, rents=[{"from": "2025-02", "net": 1000, "reason": "start"}], vat="exempt")
        first = self.tx(1, date(2027, 1, 15), 1000.0, iban="DE0012345678", purpose="Miete Februar")
        at = lambda known, *txs, day=date(2027, 1, 24): leases.account_many([lz], [first, *txs], "2026-01", day.isoformat()[:7], day, holidays, self.refs, [known])[0]
        a = at(date(2026, 12, 16))
        self.assertEqual((a["late"], a["months"][-1]["month"], a["months"][-1]["unknown"], a["credit"], a["open"]), ([], "2027-01", True, 1000.0, 0.0))
        self.assertEqual(at(date(2026, 12, 1))["late"], ["2027-01"])
        self.assertEqual(at(date.min)["late"][-1], "2027-01")
        after = self.tx(2, date(2027, 1, 20), 1000.0, iban="DE0012345678", purpose="Nachzahlung Miete 01/2027")
        a = at(date(2026, 12, 16), after)
        self.assertEqual((a["months"][-1]["paid"], a["late"]), (1000.0, []))
        a = at(date(2026, 12, 16), day=date(2027, 3, 20))                       # (from then on what is missing is seen as ever)
        self.assertEqual(a["late"], ["2027-03"])

    def test_last_years_rent_is_not_the_next_leases_first(self):
        """One payer of two flats alike, the second from February on, each rent paid on the 25th without a text: the one of 25 December
        is December's of the first flat -- it used to be taken for the second one's February, and a month seemed missing a year on."""
        one, two = (self.lease(start=s, in_advance=False, due_day=3, rents=[{"from": s, "net": 500, "reason": "start"}], vat="exempt") for s in ("2025-08", "2026-02"))
        txs = [self.tx(10 * k + i, date(2025 + (7 + k) // 12, (7 + k) % 12 + 1, 25), 500.0, iban="DE0012345678") for k in range(18) for i in ((0, 1) if k >= 6 else (0,))]
        for known in (date.min, date(2025, 7, 6)):
            at = lambda txs: leases.account_many([one, two], txs, "2026-01", "2027-02", date(2027, 2, 23), holidays, self.refs, [known] * 2)
            self.assertEqual([(a["late"], a["credit"]) for a in at(txs)], [([], 0.0)] * 2, known)
            self.assertEqual(sum(x["amount"] for a in at(txs) for x in a["aside"]), 2500.0, known)                   # August to December 2025
            self.assertEqual(sum(len(a["late"]) for a in at(txs[:-1])), 1, known)
            self.assertEqual(sum(len(a["late"]) for a in at(txs[:9] + txs[10:])), 1, known)

    def test_the_days_each_leases_accounts_are_known_from(self):
        """Known from the day the last of the accounts its tenant paid into begins; before the first payment: of all with an IBAN; one kept
        by hand only where there is no other."""
        a, b = self.lease(payers=[{"iban": "DE01"}]), self.lease(payers=[{"iban": "DE02"}])
        txs = [(1, "kk", date(2024, 1, 5), 50.0, {"iban": "DE77"}), (2, "tg", date(2026, 10, 1), 1000.0, {"iban": "DE01"}), (3, "kk", date(2026, 9, 1), 1000.0, {"iban": "DE01"}),
               (4, "vd", date(2026, 11, 1), 1000.0, {"iban": "DE02"}), (5, "kk", date(2024, 5, 1), 9.0, {"iban": "DE02"})]
        led = make_ledger(txs)
        leaves = [led.accounts[k] for k in ("kk", "tg", "vd", "depot")]
        self.assertEqual(leases.known_days(led, {}, [a, b], leaves, [date(2025, 1, 1)] * 2), [date(2026, 10, 1), date(2026, 11, 1)])
        self.assertEqual(leases.known_days(led, {}, [a, b], leaves, [date(2024, 1, 1)] * 2), [date(2026, 10, 1), date(2024, 5, 1)])
        # (which account it was before the first payment seen, on 1 May, nothing tells: "tg", too, only from October 2026 on; known
        # for years, it would show a payment -- so then from the day the one paid into begins)
        more = make_ledger(txs + [(6, "tg", date(2023, 1, 1), 1.0, {"iban": "DE77"})])
        self.assertEqual(leases.known_days(more, {}, [b], [more.accounts[k] for k in ("kk", "tg")], [date(2024, 1, 1)] * 2), [date(2024, 1, 5)])
        self.assertEqual(leases.known_days(led, {}, [self.lease(payers=[])], leaves, [date(2025, 1, 1)] * 2), [date(2026, 10, 1)])
        self.assertEqual(leases.known_days(led, {}, [a], [], [date(2025, 1, 1)] * 2), [None])

    def test_random_paid_on_time_is_never_late(self):
        """Whoever paid every month's rent in full and in time is never late -- whatever the text says or does not, the day it comes
        (up to twelve days before the month), since when the lease runs and the accounts are known, one payment for all of a
        payer's leases or one each, the turn of the year between. And where a month was left out, it is seen: never less than
        nothing, never more than what is missing -- exactly that where the history reaches back and the rent comes in its month."""
        for seed in F.fuzz_seeds("Mietverträge: pünktlich gezahlt"):
            with self.subTest(seed=seed), F.case(seed):
                self.paid_on_time(random.Random(seed))

    def paid_on_time(self, rnd):
        today = date(2026, 1, 1) + timedelta(days=rnd.randrange(500))
        now, frm = "%04d-%02d" % (today.year, today.month), "%04d-01" % (today.year - 1)
        n, group = rnd.choice((1, 1, 1, 2, 3)), []
        # due on the third working day, the first, the 15th or at the month's end -- paid up to twelve days before the month, or by then
        when, day = rnd.choice((({}, rnd.choice((0, 0, 1, 1, 2, -1, -3, rnd.randint(-12, 2)))), ({}, rnd.randint(-12, 2)), ({"due_day": 1}, rnd.randint(-12, 0)),
                                ({"due_day": 15, "due_workday": False}, rnd.randint(-2, 14)), ({"in_advance": False}, rnd.randint(18, 28))))
        for k in range(n):
            first = leases.month_key(now) - rnd.choice((rnd.randint(0, 5), rnd.randint(3, 40)))
            net = rnd.choice((500, 1000, 1428, 119, 83.33)) + rnd.choice((0, k))
            rents = [{"from": leases.month_of(first), "net": net, "reason": "start"}]
            if rnd.random() < 0.3:
                rents.append({"from": leases.month_of(first + rnd.randint(1, 20)), "net": round(net * 1.05, 2), "reason": "step"})
            kind = rnd.choice(("commercial", "housing", "parking"))
            group.append(self.lease(start=leases.month_of(first), rents=rents, vat="exempt", **when, tenant="Mieter %d" % k, units=[{"name": "Einheit %d" % k, "kind": kind}]))
        style, whole = rnd.choice(("", "Miete", "month", "name", "fixed", "fixed name", "until", "unit")), rnd.random() < 0.5
        begin = min(leases.month_key(lz["start"]) for lz in group)
        texts = {"month": lambda m: "Miete %s/%s" % (m[5:], m[:4]), "name": lambda m: "Miete " + MONATE_DE[int(m[5:]) - 1],
                 "fixed": lambda m: "Miete ab %02d/%d" % (begin % 12 + 1, begin // 12), "fixed name": lambda m: "Miete " + MONATE_DE[begin % 12],
                 "until": lambda m: "Miete bis 12/%d" % today.year}
        rows, i = [], 0                                           # (lease or all, month, payment)
        for k in range(begin, leases.month_key(now) + 2):
            m = leases.month_of(k)
            got = [(j, leases.rent_in(lz, m)["gross"]) for j, lz in enumerate(group) if leases.rent_in(lz, m)]
            for part_ in ([got] if whole else [[x] for x in got]):
                i += 1
                text = "Einheit %d" % part_[0][0] if style == "unit" and not whole else texts.get(style, lambda m: style if style != "unit" else "")(m)
                rows.append(([j for j, _ in part_], m, self.tx(i, leases.first_day(m) + timedelta(days=day), round(sum(g for _, g in part_), 2), iban="DE0012345678", purpose=text)))
        known = None
        if rnd.random() < 0.5:                                    # the accounts known from some day on: what came before is not seen
            known = today - timedelta(days=rnd.randrange(700))
        seen = [r for r in rows if r[2].booking_date <= today and (known is None or r[2].booking_date >= known)]
        since = [known] * n if known else None
        accs = leases.account_many(group, [t for _, _, t in seen], frm, now, today, holidays, self.refs, since)
        for lz, a in zip(group, accs):
            self.assertEqual(a["late"], [], (style, day, known, today, lz["start"], a["months"]))
        # one month left out
        if n > 1 or not seen:
            return
        js, m, t = rnd.choice(seen[-6:])
        a = leases.account_many(group, [x for _, _, x in seen if x is not t], frm, now, today, holidays, self.refs, since)[0]
        late = round(sum(x["open"] for x in a["months"] if x["late"]), 2)
        same = len(group[0]["rents"]) == 1
        if same:
            self.assertLessEqual(late, t.amount + 0.005, (style, day, known, today, m))
        if same and known is None and leases.month_key(m) >= leases.month_key(frm):
            asked = sum(leases.due_date(group[0], leases.month_of(k), holidays) < today for k in range(begin, leases.month_key(now) + 1))
            want = leases.due_date(group[0], m, holidays) < today if style in ("month", "name") else asked > len(seen) - 1
            also = [t.amount] if style == "fixed name" else []           # (once a year it names the month it pays)
            self.assertIn(late, [t.amount if want else 0] + also, (style, day, known, today, m, a["months"]))
    def world(self, txs, **config):
        """The ledger, settings and areas leases.unclaimed reads: txs (their category as MoneyMoney's path) on one account of the area "g"."""
        ledger = SimpleNamespace(transactions=lambda uuid: txs if uuid == "u" else [])
        return ledger, config, [{"id": "g", "leaves": [SimpleNamespace(uuid="u", group=False)]}, {"id": "h", "leaves": []}]

    def test_rent_no_lease_claims(self):
        """By payer, the latest first: only rent of a property that has leases -- not a deposit, a grant, a cost paid back, VAT, another
        property's or a tenant's of any lease of the area; a category you gave a line of its own on the form counts by it."""
        def t(i, day, amount, path, iban="", name="x"):
            return SimpleNamespace(id=i, booking_date=day, amount=amount, counter_iban=iban, name=name, purpose="", booking_text="", category_path=path)
        d = lambda m, day=3: date(2026, m, day)
        rent = "Vermietung\\Parkweg\\Mieteinnahmen"
        txs = [t(1, d(1), 900.0, rent, "DE11", "Alt"), t(2, d(3), 950.0, rent, "DE 11", "Neu"), t(3, d(2), 60.0, "Vermietung\\Parkweg\\Stellplätze", "", "Gerda  Beispiel"),
               t(4, d(2), 1428.0, rent, "DE0012345678"), t(5, d(2), 3000.0, "Vermietung\\Parkweg\\Kaution", "DE12"), t(6, d(2), 80.0, "Vermietung\\Parkweg\\Umsatzsteuer", "DE13"),
               t(7, d(2), 70.0, "Vermietung\\Parkweg\\Zuschuss", "DE14"), t(8, d(2), 700.0, "Vermietung\\Bahnweg\\Miete", "DE15"), t(9, d(2), -900.0, rent, "DE16"),
               t(10, date(2024, 12, 31), 900.0, rent, "DE17"), t(11, d(9), 900.0, rent, "DE18"), t(12, d(2), 40.0, "Vermietung\\Parkweg\\Nebenkosten", "DE19", "Laden"),
               t(13, d(2), 40.0, "", "DE20"), t(14, d(2), 15.0, "Sonstiges\\Miete", "DE21")]
        im = {"id": "o1", "area": "g", "category": "Vermietung\\Parkweg", "leases": [self.lease()]}
        other = {"id": "o2", "area": "g", "category": "Vermietung / Bahnweg"}
        got = leases.unclaimed(*self.world(txs, real_estate=[im, other]), date(2026, 6, 30))
        self.assertEqual(got, {"o1": [
            {"name": "Neu", "iban": "DE11", "count": 2, "sum": 1850.0, "amount": 950.0, "first": "2026-01-03", "last": "2026-03-03", "ids": [1, 2]},
            {"name": "Gerda  Beispiel", "iban": "", "count": 1, "sum": 60.0, "amount": 60.0, "first": "2026-02-03", "last": "2026-02-03", "ids": [3]},
            {"name": "Laden", "iban": "DE19", "count": 1, "sum": 40.0, "amount": 40.0, "first": "2026-02-03", "last": "2026-02-03", "ids": [12]}]})
        mine = {"tax": {"rental_rows": {"Vermietung / Parkweg / Zuschuss": "rent_other", "Vermietung / Parkweg / Stellplätze": "other_income"}}}
        got = leases.unclaimed(*self.world(txs, real_estate=[im, other], **mine), date(2026, 6, 30))
        self.assertEqual([r["ids"] for r in got["o1"]], [[1, 2], [7], [12]])
        # a lease of another property of the area claims its payer everywhere there; no lease that can be read: nothing said
        other["leases"] = [self.lease(payers=[{"iban": "DE11"}, {"name": "Beispiel"}, {"name": "Laden"}])]
        self.assertEqual(leases.unclaimed(*self.world(txs, real_estate=[im, other]), date(2026, 6, 30)),
                         {"o2": [{"name": "x", "iban": "DE15", "count": 1, "sum": 700.0, "amount": 700.0, "first": "2026-02-03", "last": "2026-02-03", "ids": [8]}]})
        for bad in ({}, {"real_estate": None}, {"real_estate": [dict(im, leases=[{"start": "x"}])]}, {"real_estate": [dict(im, category="")]}, {"real_estate": [dict(im, leases=None)]}):
            self.assertEqual(leases.unclaimed(*self.world(txs, **bad), date(2026, 6, 30)), {}, bad)
        self.assertEqual(leases.unclaimed(None, {"real_estate": [im]}, [], date(2026, 6, 30)), {})

    def test_random_leases(self):
        """Random leases (stages, VAT or none, due day, payers shared between leases) and random payments (in full, in part, twice,
        not at all, naming a month or not, from strangers, going out): every month's due is its stage's rent; nothing paid beyond
        it; every euro in from a payer within the window is paid rent or credit, to the cent; late is exactly what is open after
        its day; without months named, nothing later is paid while something earlier of the same payer is open; an index, step
        or raise entered leaves nothing more to enter; a lease read again is the same, and anything sent as a lease is either
        one or a ValueError naming its field."""
        for seed in F.fuzz_seeds("Mietverträge"):
            with self.subTest(seed=seed), F.case(seed):
                self.random_case(random.Random(seed))

    def answered(self, rnd, lz, frm, today):
        """A letter's sum with interest and costs paid: every month, whatever the first one looked at, stands as if the rent alone had
        been paid -- the interest is no rent, and what paid older months pays no newer one."""
        now = "%04d-%02d" % (today.year, today.month)
        ms = [m for m in (leases.add_months(frm, k) for k in range(24)) if m <= now and leases.rent_in(lz, m) and leases.rent_in(lz, m)["gross"] > 0]
        if len(ms) < 3:
            return
        p = lz["payers"][0]
        at = lambda n, m, amount, text="": self.tx(n, leases.first_day(m) + timedelta(days=3), amount, iban=p.get("iban") or "", name=p.get("name") or "Bank", purpose=text)
        k = rnd.randrange(len(ms) - 1)
        asked = ms[k:k + rnd.randint(1, 3)]
        day = leases.first_day(asked[-1]) + timedelta(days=25)
        if day > today:
            return
        txs = [at(n, m, leases.rent_in(lz, m)["gross"], "Miete %s/%s" % (m[5:], m[:4])) for n, m in enumerate(ms) if m not in asked and (m < asked[0] or rnd.random() < 0.6)]
        rest = {m: leases.rent_in(lz, m)["gross"] for m in asked}
        extra, total = rnd.randint(1, 4000) / 100, round(sum(rest.values()), 2)
        text = rnd.choice(("Miete " + ", ".join("%s/%s" % (m[5:], m[:4]) for m in asked),) * 3 + ("Miete %s/%s" % (asked[0][5:], asked[0][:4]),))
        letter = {"date": day, "total": round(total + extra, 2), "extra": extra, "months": rest}
        pay = lambda amount: self.tx(999, day, amount, iban=p.get("iban") or "", name=p.get("name") or "Bank", purpose=text)
        whole = "Miete " + ", ".join("%s/%s" % (m[5:], m[:4]) for m in asked)
        for start in {frm, rnd.choice(ms), asked[-1], leases.add_months(asked[-1], 1)}:
            if start > now:
                continue
            got = leases.account_many([lz], txs + [pay(letter["total"])], start, now, today, holidays, self.refs, None, [[letter]])[0]
            want = leases.account_many([lz], txs + [self.tx(999, day, total, iban=p.get("iban") or "", name=p.get("name") or "Bank", purpose=whole)],
                                       start, now, today, holidays, self.refs)[0]
            self.assertEqual([(m["month"], m["paid"]) for m in got["months"]], [(m["month"], m["paid"]) for m in want["months"]], (start, asked, text))
            self.assertEqual(got["credit"], want["credit"])

    def advances(self, rnd, lz, today):
        """A new advance alone, in any month: no change of the net rent -- the same steps, raises and index rent are due, in the same months and
        amounts; entered, they leave every advance as it was."""
        month = lambda lo, hi: leases.month_of(leases.month_key(lz["start"]) + rnd.randint(lo, hi))
        steps = sorted({month(3, 40) for _ in range(rnd.randint(1, 4))})
        net = 500 + rnd.randint(0, 90000) / 100
        for adjust in ({"kind": "steps", "steps": [{"from": m, "net": round(net + 10 * (k + 1), 2)} for k, m in enumerate(steps)]},
                       {"kind": "percent", "percent": rnd.choice((1.5, 2, 3)), "every_months": rnd.choice((12, 24))}):
            plain = leases.normalized(dict(lz, end="", rents=[{"from": lz["start"], "net": net, "utilities": 100, "reason": "start"}], adjust=adjust))
            rows = list(plain["rents"])
            for m in sorted({month(1, 40) for _ in range(rnd.randint(1, 3))}):
                rows.append(dict(rows[-1], **{"from": m, "utilities": 100 + rnd.randint(1, 5000) / 100, "reason": "utilities"}))
            more = leases.normalized(dict(plain, rents=rows))
            self.assertEqual(leases.net_since(more), plain["start"])
            due = lambda x: (leases.steps_check(x, today, 90), leases.percent_steps(x, today, 90))
            self.assertEqual(due(more), due(plain), (rows, adjust, today))
            what = "step" if adjust["kind"] == "steps" else "percent"
            for _ in range(60):
                try:
                    a, b = (leases.apply(x, what, today, {}) for x in (plain, more))
                except ValueError:
                    break
                grid = [leases.month_of(leases.month_key(lz["start"]) + k) for k in range(90)]
                self.assertEqual([leases.rent_in(a, m)["net"] for m in grid], [leases.rent_in(b, m)["net"] for m in grid], (rows, adjust, today))
                self.assertEqual([leases.rent_in(more, m)["utilities"] for m in grid], [leases.rent_in(b, m)["utilities"] for m in grid])
                plain, more = a, b
            self.assertEqual(due(more), due(plain))
        # the index: the same month of it, the same rent, as early -- by itself or by letter, also with an advance already entered for later
        level, series = 100.0, {}
        for k in range(rnd.randint(2, 30)):
            series[leases.add_months(lz["start"], k)] = round(level, 1); level *= 1 + rnd.uniform(-0.005, 0.02)
        ix = {"base_month": lz["start"], "threshold_percent": rnd.choice((0, 2, 5)), "min_months": rnd.choice((0, 1, 12)), "effective": rnd.choice(leases.EFFECTIVE)}
        first = {"from": lz["start"], "net": net, "utilities": 100, "reason": "start"}
        rows = [first] + [dict(first, **{"from": m, "utilities": 100 + rnd.randint(1, 5000) / 100, "reason": "utilities"}) for m in sorted({month(1, 40) for _ in range(rnd.randint(1, 3))})]
        plain, more = (leases.normalized(dict(lz, end="", rents=r, adjust={"kind": "index", "index": ix})) for r in ([first], rows))
        self.assertEqual(leases.index_check(more, series, today), leases.index_check(plain, series, today), (rows, ix, today))

    def random_case(self, rnd):
        mk = leases.month_of
        today = date(2026, rnd.randint(1, 12), rnd.randint(1, 28))
        frm = "%04d-01" % (today.year - 1)
        now = "%04d-%02d" % (today.year, today.month)
        ibans = ["DE%02d%010d" % (i, rnd.randrange(10 ** 10)) for i in range(3)]
        group = []
        for n in range(rnd.randint(1, 3)):
            k0 = leases.month_key(frm) + rnd.randint(-14, 20)
            stages = sorted(rnd.sample(range(k0, k0 + 30), rnd.randint(1, 4)))
            taxable = rnd.random() < 0.5
            raw = {"tenant": "Mieter %d" % n, "start": mk(stages[0] - rnd.choice((0, 0, 0))),
                   "end": mk(stages[0] + rnd.randint(1, 40)) if rnd.random() < 0.3 else "",
                   "units": [{"name": "E%d" % n, "kind": "commercial" if taxable else rnd.choice(leases.KINDS)}],
                   "rents": [{"from": mk(k), "net": rnd.randint(0, 300000) / 100, "utilities": rnd.choice((0, rnd.randint(0, 50000) / 100)),
                              "heating": rnd.choice((0, 0, rnd.randint(0, 20000) / 100)), "reason": rnd.choice(leases.REASONS)} for k in stages],
                   "vat": "taxable" if taxable else "exempt", "vat_rate": rnd.choice((19, 19, 7, 16)),
                   "due_day": rnd.randint(1, 28), "due_workday": rnd.random() < 0.7, "in_advance": rnd.random() < 0.8,
                   "payers": [{"iban": rnd.choice(ibans)}] if rnd.random() < 0.8 else [{"name": "Zahler %d" % n}]}
            if raw["end"] and leases.month_key(raw["end"]) < stages[-1]:
                raw["end"] = mk(stages[-1])
            lz = leases.normalized(raw)
            self.assertEqual(leases.normalized(lz), lz)
            group.append(lz)
        named_any = rnd.random() < 0.4
        txs, i = [], 0
        for k in range(leases.month_key(frm), leases.month_key(now) + 1):
            for lz in group:
                r = leases.rent_in(lz, mk(k))
                if not r:
                    continue
                for _ in range(rnd.choice((0, 1, 1, 1, 2))):
                    i += 1
                    amt = rnd.choice((r["gross"], r["gross"], round(r["gross"] * rnd.random(), 2), r["gross"] + rnd.randint(1, 9999) / 100))
                    p = lz["payers"][0]
                    d = leases.first_day(mk(k)) + timedelta(days=rnd.randint(0, 27))
                    if d > today or amt <= 0:
                        continue
                    txs.append(self.tx(i, d, amt, iban=p.get("iban") or "", name=p.get("name") or "Bank",
                                       purpose="Miete %02d/%04d" % (k % 12 + 1, k // 12) if named_any and rnd.random() < 0.5 else ""))
            for _ in range(rnd.choice((0, 0, 1))):          # someone else, or money going out
                i += 1
                d = leases.first_day(mk(k)) + timedelta(days=rnd.randint(0, 27))
                if d <= today:
                    txs.append(self.tx(i, d, rnd.choice((-1, 1)) * rnd.randint(100, 99999) / 100, iban=rnd.choice(ibans + ["DE99"]) if rnd.random() < 0.3 else "DE99", name="Fremd"))
        # rent paid ahead, the month to come named (drawn apart: the cases found before stay what they were)
        rnd2, nxt, ahead, kept = random.Random(repr((group, now))), leases.add_months(now, 1), [], {}
        for lz in group:
            r = leases.rent_in(lz, nxt)
            if r and r["gross"] and rnd2.random() < 0.4:
                i += 1
                p = lz["payers"][0]
                ahead.append(self.tx(i, today, rnd2.choice((r["gross"], r["gross"], round(r["gross"] / 2, 2) or 0.01, r["gross"] + 1)), iban=p.get("iban") or "",
                                     name=p.get("name") or "Bank", purpose="Miete %s/%s" % (nxt[5:], nxt[:4])))
        txs += ahead
        accs = leases.account_many(group, txs, frm, now, today, holidays, self.refs)
        whose = leases.payers_of(group)                            # (whose a payment is, looked up at once: as lease by lease)
        self.assertEqual([whose(t) for t in txs], [[k for k, lz in enumerate(group) if leases.pays(lz, t)] for t in txs])
        # some payments went back: the account is the one without them, to the cent
        bad = [t for t in txs if t.amount > 0 and any(leases.pays(lz, t) for lz in group) and rnd2.random() < 0.15]
        went = [self.tx(10 ** 6 + n, min(today, t.booking_date + timedelta(days=rnd2.randint(0, 9))), -t.amount, iban=t.counter_iban, name=t.name,
                        purpose=rnd2.choice(("Rücklastschrift", "SEPA Retoure", "Rückgabe"))) for n, t in enumerate(bad)]
        self.assertAlmostEqual(sum(x for a in accs for x in a["spare"].values()) + sum(x["amount"] for a in accs for x in a["aside"] if x["why"] == "ahead"),
                               sum(a["credit"] for a in accs), places=2)          # (what no month was open for: the credit, payment by payment)
        for a in accs:
            self.assertTrue(all(x[1] > 0 for x in a["shared"].values()))
        returned = leases.account_many(group, txs + went, frm, now, today, holidays, self.refs)
        gone = {id(t) for t, _ in leases.gone_back(whose, txs + went)}
        self.assertEqual(len(gone), len(bad))
        self.assertAlmostEqual(sum(t.amount for t in txs if id(t) in gone), sum(t.amount for t in bad), places=2)
        plain = leases.account_many(group, [t for t in txs if id(t) not in gone], frm, now, today, holidays, self.refs)
        self.assertEqual([dict(a, returned=None) for a in returned], [dict(a, returned=None) for a in plain])
        self.answered(random.Random(repr((group, now, 2))), group[0], frm, today)
        self.advances(random.Random(repr((group, now, 3))), group[0], today)
        for p in {(lz["payers"][0].get("iban") or lz["payers"][0].get("name")) for lz in group}:          # (kept for that month, up to its rent)
            his = [k for k, lz in enumerate(group) if (lz["payers"][0].get("iban") or lz["payers"][0].get("name")) == p]
            came = sum(t.amount for t in ahead if leases.pays(group[his[0]], t))
            asks = sum((leases.rent_in(group[k], nxt) or {"gross": 0})["gross"] for k in his)
            self.assertGreaterEqual(sum(accs[k]["credit"] for k in his) + 0.005, min(came, asks), p)
            kept[p] = min(came, asks)
        mine = [t for t in txs if any(leases.pays(lz, t) for lz in group) and t.booking_date >= leases.first_day(frm) - timedelta(days=7)]
        older = sum(x["amount"] for a in accs for x in a["aside"] if x["why"] == "older")          # (paid the month before the first: named so)
        self.assertAlmostEqual(sum(a["paid"] + a["credit"] for a in accs) + older, sum(t.amount for t in mine), places=2)
        self.assertEqual({x["why"] for a in accs for x in a["aside"]} - {"older", "ahead"}, set())
        # rent no lease claims: every euro of rent since then is a tenant's or one of its payers', to the cent -- none twice
        where = {"Miete": True, "Stellplatz": True, "Nebenkosten": True, "Kaution": False, "": False, "Zuschuss": False}
        for t in txs:
            t.category_path = "Haus\\%s" % rnd2.choice(sorted(where)) if rnd2.random() < 0.9 else ""
        rent = [t for t in txs if t.amount > 0 and t.category_path and where[t.category_path.split("\\")[1]] and t.booking_date >= leases.first_day(frm)]
        got = leases.unclaimed(*self.world(txs, real_estate=[{"id": "o1", "area": "g", "category": "Haus", "leases": group}]), today).get("o1", [])
        ids = [i for r in got for i in r["ids"]]
        self.assertEqual(sorted(ids), sorted(t.id for t in rent if not any(leases.pays(lz, t) for lz in group)))
        self.assertAlmostEqual(sum(r["sum"] for r in got) + sum(t.amount for t in rent if any(leases.pays(lz, t) for lz in group)), sum(t.amount for t in rent), places=2)
        self.assertEqual([r["last"] for r in got], sorted((r["last"] for r in got), reverse=True))
        for lz, a in zip(group, accs):
            for m in a["months"]:
                r = leases.rent_in(lz, m["month"])
                self.assertEqual(m["gross"], r["gross"])
                self.assertTrue(0 <= m["paid"] <= m["gross"] + 1e-9, m)
                self.assertAlmostEqual(m["open"], m["gross"] - m["paid"], places=2)
                self.assertEqual(m["late"], m["open"] > 0.005 and date.fromisoformat(m["due"]) < today)
                self.assertLessEqual(leases.first_day(m["month"]), today)
            self.assertEqual(a["late"], [m["month"] for m in a["months"] if m["late"]])
            self.assertAlmostEqual(a["open"], a["due"] - a["paid"], places=2)
            self.assertGreaterEqual(a["credit"], 0)
        if not named_any:          # first in, first paid: nothing of a lease open before a month of it paid
            for lz, a in zip(group, accs):
                last_paid = max((n for n, m in enumerate(a["months"]) if m["paid"] > 0), default=-1)
                for m in a["months"][:max(last_paid, 0)]:
                    self.assertEqual(m["open"], 0.0, (lz["tenant"], m))
        meant = any(a is not b and a["payers"] == b["payers"] for a in group for b in group)          # (a payer of several: also by the amount)
        if not named_any and not meant:          # ... over everything a payer pays, where nothing tells his leases apart
            for p in {(lz["payers"][0].get("iban") or lz["payers"][0].get("name")) for lz in group}:
                rows = sorted((m["due"], j, m) for j, (lz, a) in enumerate(zip(group, accs)) if (lz["payers"][0].get("iban") or lz["payers"][0].get("name")) == p for m in a["months"])
                last_paid = max((n for n, (_, _, m) in enumerate(rows) if m["paid"] > 0), default=-1)
                for n, (_, _, m) in enumerate(rows[:max(last_paid, 0)]):
                    self.assertEqual(m["open"], 0.0, (p, m, rows[last_paid][2]))
                if sum(a["credit"] for lz, a in zip(group, accs) if (lz["payers"][0].get("iban") or lz["payers"][0].get("name")) == p) > kept[p] + 0.005:          # (what is not kept for the month to come)
                    self.assertTrue(all(m["open"] == 0 for _, _, m in rows), p)
        # what its clause lets change: entered, nothing more to enter now
        lz = group[0]
        kind = rnd.choice(("index", "steps", "percent"))
        last = leases.last_change(lz)
        if kind == "index":
            base = leases.add_months(last["from"], -rnd.randint(1, 20))
            series = {base: 100 + rnd.randint(0, 300) / 10}
            series[leases.add_months(base, rnd.randint(1, 30))] = series[base] * (1 + rnd.randint(-120, 200) / 1000)
            lz2 = leases.normalized(dict(lz, adjust={"kind": "index", "index": {"base_month": base, "threshold_percent": rnd.choice((0, 3, 5, 10)),
                                                                                "factor_percent": rnd.choice((100, 80, 60)), "min_months": rnd.choice((0, 12))}}))
            got = leases.index_check(lz2, series, today)
            if got and got["reached"] and leases.month_key(got["earliest"]) > leases.month_key(last["from"]):
                newest = max(series, key=leases.month_key)
                from decimal import Decimal as Dc                  # (exactly, as the tenant works it out: net x (b + (n - b) x f) / b --
                b, n, f = (Dc(repr(x)) for x in (series[base], series[newest], lz2["adjust"]["index"]["factor_percent"]))   # never through a
                self.assertEqual(got["new_net"], part(last["net"], b + (n - b) * f / 100, b))                              # percentage in floats)
                done = leases.apply(lz2, "index", today, series)
                self.assertEqual(done["rents"][-1]["net"], got["new_net"])
                self.assertEqual(done["rents"][-1]["utilities"], last["utilities"])
                self.assertIsNone(leases.index_check(done, series, today))
        elif kind == "steps":
            k = leases.month_key(last["from"])
            steps = [{"from": mk(k + j), "net": rnd.randint(0, 300000) / 100} for j in sorted(rnd.sample(range(1, 30), rnd.randint(1, 3)))]
            cur = leases.normalized(dict(lz, adjust={"kind": "steps", "steps": steps}))
            for _ in range(5):
                if not leases.steps_check(cur, today):
                    break
                cur = leases.apply(cur, "step", today, {})
            self.assertEqual(leases.steps_check(cur, today), [])
            self.assertEqual([r["from"] for r in cur["rents"]], sorted({r["from"] for r in cur["rents"]}, key=leases.month_key))
        else:
            cur = leases.normalized(dict(lz, adjust={"kind": "percent", "percent": rnd.choice((1, 2.5, 3)), "every_months": rnd.choice((12, 24))}))
            for _ in range(10):
                if not leases.percent_check(cur, today):
                    break
                cur = leases.apply(cur, "percent", today, {})
            self.assertIsNone(leases.percent_check(cur, today))
        # anything sent as a lease: a lease or a ValueError/TypeError naming its field -- never anything else
        junk = [None, "", "x", -1, 0, 1.5, True, [], {}, [1], {"a": 1}, "2026-13", "2026-01", 1e300, float("nan")]
        # the index kept up to date by itself exactly while a lease that runs follows it -- beside other properties, leases
        # and whatever else the settings may hold, never an error
        adjusted = lz2 if kind == "index" else cur
        runs = not (adjusted["end"] and leases.month_key(adjusted["end"]) < leases.month_key(now))
        props = [{"id": "p%d" % j, "leases": rnd.sample(group, rnd.randint(0, len(group)))} for j in range(rnd.randint(0, 2))]
        props.insert(rnd.randint(0, len(props)), {"id": "q", "leases": [rnd.choice(junk), adjusted] if rnd.random() < 0.5 else [adjusted]})
        props.append({"id": "z", "leases": rnd.choice(junk)})
        props.append(rnd.choice(junk))
        self.assertEqual(leases.wants_index({"real_estate": props}, today), kind == "index" and runs)
        self.assertFalse(leases.wants_index({"real_estate": [p for p in props if not (isinstance(p, dict) and p.get("id") == "q")]}, today))
        self.assertFalse(leases.wants_index(rnd.choice(junk), today))
        self.assertFalse(leases.wants_index({"real_estate": rnd.choice(junk)}, today))
        raw = json.loads(json.dumps(group[0]))
        for _ in range(8):
            path = rnd.choice(["tenant", "start", "end", "vat", "vat_rate", "due_day", "deposit", "units", "rents", "payers", "adjust",
                               "rents.0.from", "rents.0.net", "rents.0.reason", "units.0.kind", "adjust.kind", "payers.0"])
            cur, ks = raw, path.split(".")
            try:
                for kk in ks[:-1]:
                    cur = cur[int(kk)] if kk.isdigit() else cur[kk]
                last_k = ks[-1]
                if last_k.isdigit():
                    cur[int(last_k)] = rnd.choice(junk)
                else:
                    cur[last_k] = rnd.choice(junk)
            except (KeyError, IndexError, TypeError):
                continue
            try:
                leases.normalized(raw)
            except (ValueError, TypeError):
                pass


class SavingByRecipient(Reconciles):
    """Saving that arrives as a booking on none of your accounts (a depot kept by balances): the account per recipient you
    chose, else the category's, else the only depot -- without one it never counts as a depot's gain but stands openly as
    "without target account". All IBANs, names and amounts are made up."""
    ONE = "DE02100100100006820101"          # banks' public sample IBANs: at the bank of the first depot (bank code 10010010)
    TWO = "DE02120300000000202051"          # ... and of the second (12030000)

    def setUp(self):
        self._acc = dict(ACCOUNTS)
        ACCOUNTS["depot2"] = ("Depot Zwei", "Privat", "securities", None, "portfolio")

    def tearDown(self):
        ACCOUNTS.clear(); ACCOUNTS.update(self._acc)

    def data(self, txs, cfg=None, hist=None):
        led = make_ledger(txs)
        led.accounts["depot"].bank_code, led.accounts["depot2"].bank_code = "10010010", "12030000"
        config = core.merged_config(dict({"balance": {"roles": {k: v[2] for k, v in ACCOUNTS.items()}},
                                          "cashflow": {"positions": {"Sparen": "saving"}}}, **(cfg or {})))
        b = next(x for x in core.bereiche_for(led, config) if x["name"] == "Privat")
        return b["id"], config, report.build_dataset(led, config, {"history": hist or {}}, TODAY, b, {k: v[2] for k, v in ACCOUNTS.items()})

    def txs(self):
        return [(1, "giro", date(2026, 1, 5), 9000.0, {"cat": "Gehalt"}),
                (2, "giro", date(2026, 6, 3), -1000.0, {"cat": "Sparen", "name": "Broker Zwei AG", "iban": self.TWO}),
                (3, "giro", date(2026, 6, 4), -300.0, {"cat": "Sparen / ETF", "name": "Broker Eins", "iban": self.ONE}),
                (9, "depot2", date(2026, 1, 1), 1000.0, {})]          # depot two: worth 1000 today, 0 before (history below)

    def unseen(self, txs, cfg=None, giro_bank="10010010", hist=None, banks=None):
        """As data(), the giro account at a bank of its own choice (default: the first depot's); banks: more accounts' banks."""
        led = make_ledger(txs)
        led.accounts["depot"].bank_code, led.accounts["depot2"].bank_code, led.accounts["giro"].bank_code = "10010010", "12030000", giro_bank
        for u, code in (banks or {}).items():
            led.accounts[u].bank_code = code
        config = core.merged_config(dict({"balance": {"roles": {k: v[2] for k, v in ACCOUNTS.items()}}}, **(cfg or {})))
        b = next(x for x in core.bereiche_for(led, config) if x["name"] == "Privat")
        return b["id"], report.build_dataset(led, config, {"history": hist} if hist else {}, TODAY, b, {k: v[2] for k, v in ACCOUNTS.items()})

    def test_saving_from_a_brokers_own_account_goes_into_its_depot(self):
        """Several depots, one saving category for all of them: a savings plan or a trade the bank runs from your account there
        has no counter IBAN -- the money never left that bank, so it goes into your one depot there by itself, the sale back
        the other way, and the depot's change in value is only what prices did; nothing to choose, per category or per
        security. A fixed deposit at that bank goes into its own account, where the words say so. Open as before: a counter
        IBAN (a proposal only), a bank without such an account of yours, two of them there and no word to tell them apart.
        Your choice comes first; the area's only depot takes it as before."""
        nz = lambda z: {m: v for m, v in z["amounts"].items() if v}
        G = lambda i, day, amount, **x: (i, "giro", day, amount, dict({"cat": "Sparen"}, **x))
        cfg = {"cashflow": {"positions": {"Sparen": "saving"}}}
        base = [(1, "giro", date(2026, 1, 5), 9000.0, {"cat": "Gehalt"})]
        trades = [G(2, date(2026, 2, 3), -1000.0, name="Welt-Aktien ETF", purpose="Sparplan ausgeführt"),
                  G(3, date(2026, 3, 3), -400.0, name="Muster Motoren AG", purpose="Kauforder"),
                  G(4, date(2026, 4, 10), 450.0, name="Muster Motoren AG", purpose="Verkaufsorder")]
        hist = {"depot": {"2026-01": 0.0, "2026-02": 1020.0, "2026-03": 1450.0, "2026-04": 1010.0}}
        area, ds = self.unseen(base + trades, cfg, hist=hist)
        self.assertAddsUp({"Privat": ds})
        inv = rows(ds, "investing")
        self.assertEqual((nz(inv["Sparen"]), inv["Sparen"]["account"], inv["Sparen"]["nw"], inv["Sparen"]["group"]),
                         ({"2026-02": -1000.0, "2026-03": -400.0, "2026-04": 450.0}, "depot", False, "Wertpapiere & Geldanlagen"))
        val = rows(ds, "valuation")["Depot"]["amounts"]
        self.assertEqual([val[m] for m in ("2026-02", "2026-03", "2026-04")], [20.0, 30.0, 10.0])          # prices only
        self.assertNotIn("Anlage ohne Zielkonto", rows(ds))
        self.assertEqual({a["name"]: (a["target"], a["how"], a["open"]) for a in ds["cashflow"]["saving_recipients"]},
                         {"Welt-Aktien ETF": ("depot", "bank", 0), "Muster Motoren AG": ("depot", "bank", 0)})
        # open as before: a counter IBAN (Kontor proposes the depot at its bank), the giro at a bank without a depot of yours
        _, ds = self.unseen(base + [G(2, date(2026, 2, 3), -1000.0, name="Welt-Aktien ETF", purpose="Sparplan", iban=self.ONE)], cfg)
        self.assertEqual([(a["target"], a["how"], a["proposal"]) for a in ds["cashflow"]["saving_recipients"]], [(None, "", "depot")])
        _, ds = self.unseen(base + trades, cfg, giro_bank="50010517")
        self.assertAddsUp({"Privat": ds})
        self.assertEqual(nz(rows(ds)["Anlage ohne Zielkonto"]), {"2026-02": -1000.0, "2026-03": -400.0, "2026-04": 450.0})
        self.assertEqual({(a["how"], a["open"]) for a in ds["cashflow"]["saving_recipients"]}, {("", 1), ("", 2)})
        # your choice first: the category's account, then the recipient's
        _, ds = self.unseen(base + trades, {"cashflow": {"positions": {"Sparen": "saving"}, "category_to_account": {"Sparen": "Depot Zwei"}}})
        self.assertEqual({(a["target"], a["how"]) for a in ds["cashflow"]["saving_recipients"]}, {("depot2", "category")})
        key = next(a["key"] for a in ds["cashflow"]["saving_recipients"] if a["name"] == "Welt-Aktien ETF")
        _, ds = self.unseen(base + trades, {"cashflow": {"positions": {"Sparen": "saving"}, "recipient_to_account": {area: {key: "Depot Zwei"}}}})
        self.assertAddsUp({"Privat": ds})
        inv = rows(ds, "investing")
        self.assertEqual({a["name"]: (a["target"], a["how"]) for a in ds["cashflow"]["saving_recipients"]},
                         {"Welt-Aktien ETF": ("depot2", "recipient"), "Muster Motoren AG": ("depot", "bank")})
        self.assertEqual([(n, inv[n]["account"], nz(inv[n])) for n in ("Sparen", "Sparen → Depot Zwei")],
                         [("Sparen", "depot", {"2026-03": -400.0, "2026-04": 450.0}), ("Sparen → Depot Zwei", "depot2", {"2026-02": -1000.0})])
        # a fixed-deposit account at the same bank: the words tell them apart; where they say nothing, it stays open -- and the
        # category's row, its payments gone into two accounts and none, names no one account (each counts in its own)
        ACCOUNTS["fest"] = ("Festgeld Eins", "Privat", "term_investments", None, "offline")
        more = trades + [G(5, date(2026, 5, 4), -5000.0, name="Hausbank", purpose="Anlage Festgeld 12 Monate")]
        _, ds = self.unseen(base + more, {"cashflow": {"positions": {"Sparen": "saving"}}, "balance": {"roles": {k: v[2] for k, v in ACCOUNTS.items()},
                            "history_source": {"Festgeld Eins": "balances"}}}, banks={"fest": "10010010"})
        self.assertAddsUp({"Privat": ds})
        self.assertEqual({a["name"]: (a["target"], a["how"]) for a in ds["cashflow"]["saving_recipients"]},
                         {"Welt-Aktien ETF": ("depot", "bank"), "Muster Motoren AG": (None, ""), "Hausbank": ("fest", "bank")})
        sp = rows(ds, "investing")["Sparen"]
        self.assertEqual((sp["account"], sp["nw"], sp["group"], nz(sp)), (None, False, "Sparen & Anlegen",
                         {"2026-02": -1000.0, "2026-03": -400.0, "2026-04": 450.0, "2026-05": -5000.0}))
        self.assertEqual(nz(rows(ds)["Anlage ohne Zielkonto"]), {"2026-03": -400.0, "2026-04": 450.0})
        # the area's only depot: takes it as before, wherever the giro account is
        del ACCOUNTS["depot2"], ACCOUNTS["fest"]
        led = make_ledger(base + trades)
        led.accounts["giro"].bank_code = "50010517"
        config = core.merged_config(dict({"balance": {"roles": {k: v[2] for k, v in ACCOUNTS.items()}}}, **cfg))
        b = next(x for x in core.bereiche_for(led, config) if x["name"] == "Privat")
        ds = report.build_dataset(led, config, {}, TODAY, b, {k: v[2] for k, v in ACCOUNTS.items()})
        self.assertEqual({(a["target"], a["how"]) for a in ds["cashflow"]["saving_recipients"]}, {("depot", "depot")})

    def test_random_months_saving_by_bank(self):
        """Random worlds (nightly: a job of its own -- one random test per job, test_workflows): two or three depots and perhaps a fixed-deposit account kept by
        balances, each at one of three banks, the giro account at one of them; saving under one category over random months,
        with or without a counter IBAN, saying a savings plan, a fixed deposit or nothing, bought and sold; now and then an
        account chosen for the category or for a recipient. Every payment goes where the order says -- your choice for its
        recipient, the category's, then (no counter IBAN) the one account without bookings of its kind at the giro's bank --
        else it is open and stands as "without target account", to the cent; both checks add up, and a category row names an
        account only where all its payments went there."""
        iban = {"10010010": self.ONE, "12030000": self.TWO, "50010517": "DE02500105170137075030"}
        says = {"": ("Kauforder", "Verkaufsorder"), "securities": ("Sparplan ausgeführt", "Wertpapierverkauf"),
                "term": ("Anlage Festgeld", "Festgeld Rückzahlung")}
        kind_of = {"depot": "securities", "depot2": "securities", "depot3": "securities", "fest": "term"}
        for seed in F.fuzz_seeds("Sparen je Bank"):
            with self.subTest(seed=seed), F.case(seed):
                rnd = random.Random(seed)
                for u in ("depot3", "fest", "dalt"):
                    ACCOUNTS.pop(u, None)
                rold = random.Random(seed * 7919 + 1)
                if rold.random() < 0.5:                   # an old depot kept by its bookings (they keep its balance only): its IBAN says it
                    ACCOUNTS["dalt"] = ("Depot alt", "Privat", "securities", "DE16", "offline")
                if rnd.random() < 0.4:
                    ACCOUNTS["depot3"] = ("Depot Drei", "Privat", "securities", None, "portfolio")
                if rnd.random() < 0.5:
                    ACCOUNTS["fest"] = ("Festgeld Eins", "Privat", "term_investments", None, "offline")
                held = [u for u in ("depot", "depot2", "depot3", "fest") if u in ACCOUNTS]
                bank = {u: rnd.choice(sorted(iban)) for u in held + ["giro"]}
                bank["depot"], bank["depot2"] = "10010010", "12030000"            # (as unseen() sets them)
                txs = [(1, "giro", date(2026, 1, 2), 100000.0, {"cat": "Gehalt"})]
                pays = []
                for i in range(rnd.randint(1, 9)):
                    kind, sell = rnd.choice(sorted(says)), rnd.random() < 0.3
                    x = {"cat": "Sparen", "name": "Empfänger %d" % i, "purpose": says[kind][sell]}
                    if rnd.random() < 0.3:
                        x["iban"] = iban[rnd.choice(sorted(iban))]
                    elif "dalt" in ACCOUNTS and rold.random() < 0.4:
                        x["iban"] = "DE16"
                    pays.append((10 + i, "giro", date(2026, rnd.randint(2, 6), rnd.randint(1, 28)), round((1 if sell else -1) * rnd.uniform(1, 5000), 2), x))
                if "dalt" in ACCOUNTS:                    # (amounts no payment has: never their counterpart)
                    txs += [(90 + m, "dalt", date(2026, m, 28), round(rold.choice((1, -1)) * rold.uniform(5001, 9000), 2), {"name": "Bestand"}) for m in range(1, 7)]
                old = {p[0] for p in pays if p[4].get("iban") == "DE16"}
                led = make_ledger(txs + pays)
                keys = {t.id: report.party_key(t) for t in led.txs}
                cf = {"positions": {"Sparen": "saving"}}
                r = rnd.random()
                cat_to = rnd.choice(held) if r < 0.15 else None
                rec_to = (rnd.choice(pays), rnd.choice(held)) if 0.15 <= r < 0.35 else None
                if cat_to:
                    cf["category_to_account"] = {"Sparen": ACCOUNTS[cat_to][0]}
                if rec_to:
                    cf["recipient_to_account"] = {"g-Privat": {keys[rec_to[0][0]]: ACCOUNTS[rec_to[1]][0]}}
                cfg = {"cashflow": cf, "balance": {"roles": {k: v[2] for k, v in ACCOUNTS.items()}, "history_source": {"Festgeld Eins": "balances"}}}
                _, ds = self.unseen(txs + pays, cfg, giro_bank=bank["giro"], banks={u: bank[u] for u in held if u not in ("depot", "depot2")})
                msg = "seed %d: banks %s, category %s, recipient %s" % (seed, bank, cat_to, rec_to and (rec_to[0][4]["name"], rec_to[1]))

                def auto(p):                                  # the order, written out once more: the category's account, else the bank's
                    if cat_to:
                        return cat_to
                    if p[4].get("iban"):
                        return None
                    k = next(k for k, w in says.items() if p[4]["purpose"] in w)
                    at = [u for u in held if bank[u] == bank["giro"] and (not k or kind_of[u] == k)]
                    return at[0] if len(at) == 1 else None
                chosen = lambda p: bool(rec_to) and keys[p[0]] == keys[rec_to[0][0]]
                goes = {p[0]: rec_to[1] if chosen(p) else auto(p) for p in pays}
                self.assertAddsUp({"Privat": ds})
                # the old depot's IBAN: into it, whatever the category or the recipient says -- never unclear, never in the list
                self.assertAlmostEqual(sum(sum(z["amounts"].values()) for z in rows(ds, "investing").values() if z["account"] == "dalt"),
                                       sum(p[3] for p in pays if p[0] in old), 2, msg)
                self.assertFalse([z["row"] for z in rows(ds, "unclear").values() if "Depot alt" in z["row"]], msg)
                self.assertFalse({i for a in ds["cashflow"]["saving_recipients"] for i in a["ids"]} & old, msg)
                pays = [p for p in pays if p[0] not in old]
                lost = defaultdict(float)
                for p in pays:
                    if goes[p[0]] is None:
                        lost["%04d-%02d" % (p[2].year, p[2].month)] += p[3]
                stands = {m: v for m, v in rows(ds).get("Anlage ohne Zielkonto", {"amounts": {}})["amounts"].items() if abs(v) >= 0.005}
                self.assertEqual(stands, {m: round(v, 2) for m, v in lost.items() if abs(round(v, 2)) >= 0.005}, msg)
                recs = {a["key"]: a for a in ds["cashflow"]["saving_recipients"]}
                for p in pays:
                    a = recs[keys[p[0]]]
                    if a["how"] != "mixed":
                        self.assertEqual(a["target"], goes[p[0]], "%s: %s" % (msg, p[4]))
                inv = [z for z in rows(ds, "investing").values() if z["row"] == "Sparen" or z["row"].startswith("Sparen → ")]
                self.assertAlmostEqual(sum(sum(z["amounts"].values()) for z in inv), sum(p[3] for p in pays), 2, msg)
                plain = {goes[p[0]] for p in pays if not (chosen(p) and goes[p[0]] != auto(p))}     # (the rest: rows "Sparen → …")
                if plain:
                    self.assertEqual(rows(ds, "investing")["Sparen"]["account"], plain.pop() if len(plain) == 1 else None, msg)

    def test_money_into_an_account_without_bookings_is_recognised(self):
        """The user, 2026-11-25: a securities purchase from the broker's cash account raises the depot, which has balances only
        -- a transfer without a counter-booking; "as widely recognised as possible, also where I do not categorise". Without a
        category, or with a transfer's: by what the booking says, into the depot at the booking's own bank (else the one its
        words name, else the only one); the sale back counts the other way. What a depot pays or costs stays income and
        expense; a reference that looks like an ISIN is no trade; a broker's invoice is no saving."""
        nz = lambda z: {m: v for m, v in z["amounts"].items() if v}
        G = lambda i, day, amount, **x: (i, "giro", day, amount, x)
        base = [G(1, date(2026, 1, 5), 9000.0, cat="Gehalt")]
        _, ds = self.unseen(base + [
            G(2, date(2026, 2, 3), -1000.0, name="Handelsbank", purpose="Savings plan execution IE00B4L5Y983 Welt-ETF, quantity: 9.5"),
            G(3, date(2026, 3, 3), -500.0, name="Handelsbank", purpose="Wertpapierkauf", cat="Umbuchung"),
            G(4, date(2026, 4, 10), 700.0, name="Handelsbank", purpose="Sell trade IE00B4L5Y983 Welt-ETF, quantity: 6"),
            G(5, date(2026, 4, 11), 12.0, name="Handelsbank", purpose="Dividende IE00B4L5Y983"),
            G(6, date(2026, 4, 12), -3.0, name="Handelsbank", purpose="Depotgebühr"),
            G(7, date(2026, 4, 13), -40.0, name="Versandhaus", purpose="Bestellung DE1234567890"),
            G(8, date(2026, 5, 2), -5000.0, name="Handelsbank", purpose="Rechnung 4711")])
        self.assertAddsUp({"Privat": ds})
        r, inv = rows(ds), rows(ds, "investing")
        self.assertEqual((nz(inv["Depot"]), inv["Depot"]["group"], inv["Depot"]["nw"], inv["Depot"]["account"]),
                         ({"2026-02": -1000.0, "2026-03": -500.0, "2026-04": 700.0}, "Wertpapiere & Geldanlagen", False, "depot"))
        self.assertEqual((nz(r["Kapitalerträge"]), nz(r["Beratung & Gebühren"])), ({"2026-04": 12.0}, {"2026-04": -3.0}))
        self.assertEqual(nz(r["Ohne Kategorie"]), {"2026-04": -40.0, "2026-05": -5000.0})
        self.assertFalse(rows(ds, "unclear"))
        rec = {a["name"]: a for a in ds["cashflow"]["saving_recipients"]}
        self.assertEqual((rec["Handelsbank"]["target"], rec["Handelsbank"]["how"], rec["Handelsbank"]["count"], rec["Handelsbank"]["categories"]),
                         ("depot", "estimated", 3, ["Umbuchung"]))
        # the depot at another bank and a second one beside it: the one the booking names; none named: open, counted as before
        _, ds = self.unseen(base + [G(2, date(2026, 2, 3), -1000.0, name="Broker Zwei", purpose="Wertpapierkauf"),
                                    G(3, date(2026, 3, 3), -500.0, name="Sonstwer", purpose="Wertpapierkauf", cat="Umbuchung"),
                                    G(4, date(2026, 3, 4), -60.0, name="Sonstwer", purpose="Kauf IE00B4L5Y983")], giro_bank="50010517")
        r, inv = rows(ds), rows(ds, "investing")
        self.assertEqual((nz(inv["Depot Zwei"]), "Depot" in inv), ({"2026-02": -1000.0}, False))
        self.assertEqual(nz(r["Umbuchung ohne erkannten Partner"]), {"2026-03": -500.0})
        self.assertEqual(nz(r["Ohne Kategorie"]), {"2026-03": -60.0})                              # an ISIN: only at the booking's own bank
        rec = {a["name"]: a for a in ds["cashflow"]["saving_recipients"]}
        self.assertEqual((rec["Sonstwer"]["target"], rec["Sonstwer"]["how"]), (None, ""))
        self.assertAddsUp({"Privat": ds})
        # the bank the booking names (its counter IBAN) goes before the booking's own bank
        _, ds = self.unseen(base + [G(2, date(2026, 2, 3), -500.0, name="Handelshaus", purpose="Sparplan", iban=self.TWO)])
        self.assertEqual(nz(rows(ds, "investing")["Depot Zwei"]), {"2026-02": -500.0})

    def test_your_choice_for_a_recipient_is_for_his_moves_only(self):
        """A recipient you gave an account (for saving, or for a transfer) also sends invoices, dividends and fees: without a
        category they stay what they are -- only what says it is a move goes into the account. "No account in MoneyMoney" for
        a recognised move without a category: counted as before (an expense), and shown as chosen."""
        nz = lambda z: {m: v for m, v in z["amounts"].items() if v}
        txs = [(1, "giro", date(2026, 1, 5), 9000.0, {"cat": "Gehalt"}),
               (2, "giro", date(2026, 2, 3), -300.0, {"name": "Handelsbank", "cat": "Sparen"}),
               (3, "giro", date(2026, 3, 3), -5000.0, {"name": "Handelsbank", "purpose": "Rechnung 4711"}),
               (4, "giro", date(2026, 4, 3), 12.0, {"name": "Handelsbank", "purpose": "Dividende IE00B4L5Y983"}),
               (5, "giro", date(2026, 4, 4), -3.0, {"name": "Handelsbank", "purpose": "Depotgebühr"}),
               (6, "giro", date(2026, 5, 4), -700.0, {"name": "Handelsbank", "purpose": "Wertpapierkauf"})]
        area, ds = self.unseen(txs, {"cashflow": {"positions": {"Sparen": "saving"}}})
        key = next(a["key"] for a in ds["cashflow"]["saving_recipients"] if a["name"] == "Handelsbank")
        _, ds = self.unseen(txs, {"cashflow": {"positions": {"Sparen": "saving"}, "recipient_to_account": {area: {key: "Depot Zwei"}}}})
        self.assertAddsUp({"Privat": ds})
        r, inv = rows(ds), rows(ds, "investing")
        self.assertEqual(nz(inv["Depot Zwei"]), {"2026-05": -700.0})                                  # the purchase: where you said
        self.assertEqual(nz(inv["Sparen → Depot Zwei"]), {"2026-02": -300.0})
        self.assertEqual((nz(r["Ohne Kategorie"]), nz(r["Kapitalerträge"]), nz(r["Beratung & Gebühren"])), ({"2026-03": -5000.0}, {"2026-04": 12.0}, {"2026-04": -3.0}))
        only = [(1, "giro", date(2026, 1, 5), 9000.0, {"cat": "Gehalt"}), (6, "giro", date(2026, 5, 4), -700.0, {"name": "Handelsbank", "purpose": "Wertpapierkauf"})]
        _, ds = self.unseen(only, {"cashflow": {"recipient_to_account": {area: {key: "external"}}}})
        self.assertAddsUp({"Privat": ds})
        rec = ds["cashflow"]["saving_recipients"][0]
        self.assertEqual((rec["target"], rec["how"], rec["auto_target"], rec.get("estimated")), (None, "external", "depot", 1))
        self.assertEqual((nz(rows(ds)["Ohne Kategorie"]), "Depot" in rows(ds, "investing")), ({"2026-05": -700.0}, False))

    def test_a_fixed_deposit_goes_into_its_own_account(self):
        """A fixed deposit is no securities trade: it goes into the account for fixed investments kept by its balances -- never
        into the depot (which showed a loss of that amount) -- and comes back from there, interest and all."""
        nz = lambda z: {m: v for m, v in z["amounts"].items() if v}
        ACCOUNTS["fest"] = ("Festgeld Sparbank", "Privat", "term_investments", None, "offline")
        txs = [(1, "giro", date(2025, 12, 5), 30000.0, {"cat": "Gehalt"}),
               (2, "giro", date(2026, 2, 3), -10000.0, {"name": "Sparbank", "purpose": "Anlage Festgeld 12 Monate"}),
               (3, "giro", date(2026, 5, 3), 10150.0, {"name": "Sparbank", "purpose": "Festgeld Rückzahlung inkl. Zinsen"}),
               (4, "giro", date(2026, 5, 20), 4.0, {"name": "Sparbank", "purpose": "Zinsen Festgeld"})]
        led = make_ledger(txs)
        roles = {k: v[2] for k, v in ACCOUNTS.items()}
        config = core.merged_config({"balance": {"roles": roles, "history_source": {"Festgeld Sparbank": "balances"}}})
        b = next(x for x in core.bereiche_for(led, config) if x["name"] == "Privat")
        ds = report.build_dataset(led, config, {"history": {"fest": {"2026-01": 0.0, "2026-02": 10000.0, "2026-03": 10000.0, "2026-04": 10000.0, "2026-05": 0.0}}}, TODAY, b, roles)
        self.assertAddsUp({"Privat": ds})
        inv = rows(ds, "investing")
        self.assertEqual((nz(inv["Festgeld Sparbank"]), inv["Festgeld Sparbank"]["group"], "Depot" in inv), ({"2026-02": -10000.0, "2026-05": 10150.0}, "Wertpapiere & Geldanlagen", False))
        self.assertEqual(nz(inv["Kapitalerträge"]), {"2026-05": 4.0})                         # its interest: investing (DRS 21)
        self.assertEqual(sum(sum(z["amounts"].values()) for z in rows(ds, "valuation").values()), 150.0)          # what it earned: its change in value

    def test_a_transfer_without_its_counterpart_goes_where_you_say(self):
        """Not everything is seen between two accounts (the user, 2026-11-25: a P2P account paid out, shares bought as a fixed
        investment ...): a transfer without its counterpart stands with the recipients, and what you choose there once counts
        for every such transfer to that recipient -- an account, or none in MoneyMoney."""
        nz = lambda z: {m: v for m, v in z["amounts"].items() if v}
        txs = [(1, "giro", date(2026, 1, 5), 9000.0, {"cat": "Gehalt"}),
               (2, "giro", date(2026, 2, 3), -2000.0, {"name": "Kreditplattform", "cat": "Umbuchung"}),
               (3, "giro", date(2026, 4, 3), 800.0, {"name": "Kreditplattform", "cat": "Umbuchung"}),
               (4, "giro", date(2026, 4, 5), -300.0, {"name": "Tante", "cat": "Umbuchung"})]
        area, ds = self.unseen(txs)
        self.assertAddsUp({"Privat": ds})
        self.assertEqual(nz(rows(ds)["Umbuchung ohne erkannten Partner"]), {"2026-02": -2000.0, "2026-04": 500.0})
        rec = {a["name"]: a for a in ds["cashflow"]["saving_recipients"]}
        self.assertEqual([(rec[n]["target"], rec[n]["how"], rec[n]["count"], rec[n]["sum"]) for n in ("Kreditplattform", "Tante")],
                         [(None, "", 2, -1200.0), (None, "", 1, -300.0)])
        cfg = {"cashflow": {"recipient_to_account": {area: {rec["Kreditplattform"]["key"]: "Depot Zwei", rec["Tante"]["key"]: "external"}}}}
        _, ds = self.unseen(txs, cfg)
        self.assertAddsUp({"Privat": ds})
        r = rows(ds, "investing")
        self.assertEqual((nz(r["Depot Zwei"]), r["Depot Zwei"]["nw"]), ({"2026-02": -2000.0, "2026-04": 800.0}, False))
        self.assertEqual((nz(r["Umbuchung → extern"]), r["Umbuchung → extern"]["nw"]), ({"2026-04": -300.0}, True))
        self.assertFalse(rows(ds, "unclear"))
        rec = {a["name"]: a for a in ds["cashflow"]["saving_recipients"]}
        self.assertEqual([(rec[n]["target"], rec[n]["how"]) for n in ("Kreditplattform", "Tante")], [("depot2", "recipient"), (None, "external")])

    def test_without_a_target_it_is_no_gain_and_stands_openly(self):
        _, _, ds = self.data(self.txs(), hist={"depot2": {"2026-01": 0.0}})
        self.assertAddsUp({"Privat": ds})
        r = rows(ds)
        self.assertEqual(r["Anlage ohne Zielkonto"]["amounts"]["2026-06"], -1300.0)           # out of the net worth Kontor sees ...
        self.assertTrue(r["Anlage ohne Zielkonto"]["nw"])
        self.assertEqual(r["Depot Zwei"]["amounts"]["2026-06"], 1000.0)                      # ... which the depot's rise brings back
        self.assertEqual((r["Sparen"]["account"], r["Sparen"]["nw"]), (None, False))
        an = {a["key"]: a for a in ds["cashflow"]["saving_recipients"]}
        self.assertEqual([a["key"] for a in ds["cashflow"]["saving_recipients"]], [self.TWO, self.ONE])     # largest first
        self.assertEqual((an[self.TWO]["how"], an[self.TWO]["proposal"]), ("", "depot2"))           # proposals by the bank of the IBAN
        self.assertEqual(an[self.ONE]["proposal"], "depot")
        self.assertEqual((an[self.ONE]["count"], an[self.ONE]["sum"], an[self.ONE]["categories"]), (1, -300.0, ["Sparen / ETF"]))
        # (what can be chosen: the area's assets -- since 3.18.53 those kept by their bookings too, a payment is what was paid for them)
        self.assertEqual(ds["cashflow"]["saving_targets"], ["auto", "stake", "depot", "depot2"])
        self.assertEqual([(a["open"], a["open_categories"]) for a in ds["cashflow"]["saving_recipients"]], [(1, ["Sparen"]), (1, ["Sparen / ETF"])])

    def test_the_account_you_chose_takes_it(self):
        area, _, _ = self.data(self.txs())
        cfg = {"cashflow": {"positions": {"Sparen": "saving"}, "recipient_to_account": {area: {self.TWO: "Depot Zwei", self.ONE: "external"}}}}
        _, _, ds = self.data(self.txs(), cfg, hist={"depot2": {"2026-01": 0.0}})
        self.assertAddsUp({"Privat": ds})
        r = rows(ds)
        self.assertNotIn("Anlage ohne Zielkonto", r)
        self.assertAlmostEqual(r.get("Depot Zwei", {"amounts": {}})["amounts"].get("2026-06", 0.0), 0.0)     # paid in, not a gain
        self.assertEqual((r["Sparen → Depot Zwei"]["account"], r["Sparen → Depot Zwei"]["nw"]), ("depot2", False))
        self.assertEqual((r["Sparen / ETF → extern"]["account"], r["Sparen / ETF → extern"]["nw"]), (None, True))   # none in MoneyMoney: leaves the net worth
        an = {a["key"]: a for a in ds["cashflow"]["saving_recipients"]}
        self.assertEqual((an[self.TWO]["how"], an[self.TWO]["target"], an[self.TWO]["proposal"]), ("recipient", "depot2", None))
        self.assertEqual((an[self.ONE]["how"], an[self.ONE]["auto_how"]), ("external", ""))
        # the recipient's choice comes before the category's account; an account of another area does not count here
        cfg["cashflow"]["category_to_account"] = {"Sparen": "Depot"}
        cfg["cashflow"]["recipient_to_account"] = {area: {self.TWO: "Depot Zwei"}, "anders": {self.ONE: "Depot"}}
        _, _, ds = self.data(self.txs(), cfg)
        an = {a["key"]: a for a in ds["cashflow"]["saving_recipients"]}
        self.assertEqual((an[self.TWO]["target"], an[self.TWO]["auto_target"], an[self.TWO]["auto_how"]), ("depot2", "depot", "category"))
        self.assertEqual((an[self.ONE]["target"], an[self.ONE]["how"]), ("depot", "category"))        # "Sparen / ETF" lies below "Sparen"
        cfg["cashflow"]["recipient_to_account"] = {area: {self.TWO: "Kontokorrent"}}                         # an account of the company: not here
        _, _, ds = self.data(self.txs(), cfg)
        self.assertEqual({a["key"]: a["how"] for a in ds["cashflow"]["saving_recipients"]}[self.TWO], "category")

    def test_one_recipient_over_categories_with_different_accounts(self):
        txs = self.txs() + [(4, "giro", date(2026, 5, 4), -200.0, {"cat": "Altersvorsorge", "name": "Broker Zwei AG", "iban": self.TWO})]
        _, _, ds = self.data(txs, {"cashflow": {"positions": {"Sparen": "saving", "Altersvorsorge": "saving"}, "category_to_account": {"Sparen": "Depot"}}})
        an = {a["key"]: a for a in ds["cashflow"]["saving_recipients"]}
        self.assertEqual((an[self.TWO]["how"], an[self.TWO]["auto_how"], an[self.TWO]["count"]), ("mixed", "mixed", 2))
        self.assertEqual(sorted(an[self.TWO]["categories"]), ["Altersvorsorge", "Sparen"])

    def test_one_category_into_several_accounts(self):
        """The case it is for: one category ("Sparen") to two recipients with different accounts -- each its own row, every
        month adds up."""
        area, _, _ = self.data(self.txs())
        txs = [x if x[0] != 3 else (3, "giro", date(2026, 6, 4), -300.0, {"cat": "Sparen", "name": "Broker Eins", "iban": self.ONE}) for x in self.txs()]
        for order in (txs, [txs[0], txs[2], txs[1], txs[3]]):
            cfg = {"cashflow": {"positions": {"Sparen": "saving"}, "recipient_to_account": {area: {self.TWO: "Depot Zwei", self.ONE: "external"}}}}
            _, _, ds = self.data(order, cfg, hist={"depot2": {"2026-01": 0.0}})
            self.assertAddsUp({"Privat": ds})
            r = rows(ds, "investing")
            self.assertEqual((r["Sparen → Depot Zwei"]["account"], r["Sparen → Depot Zwei"]["nw"], r["Sparen → Depot Zwei"]["amounts"]["2026-06"]), ("depot2", False, -1000.0))
            self.assertEqual((r["Sparen → extern"]["nw"], r["Sparen → extern"]["lbl"], r["Sparen → extern"]["amounts"]["2026-06"]), (True, ["cf_anlage_extern", "Sparen"], -300.0))
            self.assertNotIn("Sparen", r); self.assertNotIn("Anlage ohne Zielkonto", rows(ds))
            report.apply_plan(ds, {}, core.merged_config({}))          # planning: each row with its own account
            self.assertTrue(rows(ds, "investing")["Sparen → Depot Zwei"]["plan"])

    def test_an_account_kept_by_balances_takes_it_as_paid_in(self):
        """An asset kept by balances (no depot): the payment is paid in, not a correction of its balance. A bank account set
        for the category, or chosen for the recipient, takes nothing without its own booking: "without target account" -- and
        the check adds up (the row named the bank account, nothing arrived there, a rest stayed)."""
        area, _, _ = self.data(self.txs())
        txs = self.txs()[:1] + [(5, "giro", date(2026, 2, 3), -1000.0, {"cat": "Sparen", "name": "Goldhandel", "iban": self.TWO})]
        cfg = {"balance": {"roles": {k: v[2] for k, v in ACCOUNTS.items()}, "history_source": {"Auto": "balances"}},
               "cashflow": {"positions": {"Sparen": "saving"}, "recipient_to_account": {area: {self.TWO: "Auto"}}}}
        led = make_ledger(txs); led.accounts["auto"].balance = 1000.0                 # worth 1000 today, 0 in January
        config = core.merged_config(cfg)
        b = next(x for x in core.bereiche_for(led, config) if x["name"] == "Privat")
        ds = report.build_dataset(led, config, {"history": {"auto": {"2026-01": 0.0}}}, TODAY, b, {k: v[2] for k, v in ACCOUNTS.items()})
        self.assertAddsUp({"Privat": ds})
        r = rows(ds)
        self.assertNotIn("Auto / Korrektur Kontostand", r); self.assertEqual(r["Sparen → Auto"]["account"], "auto")
        for where in ({"category_to_account": {"Sparen": "Tagesgeld"}}, {"recipient_to_account": {area: {self.TWO: "Tagesgeld"}}}):
            _, _, ds = self.data(txs, {"cashflow": dict({"positions": {"Sparen": "saving"}}, **where)})
            self.assertAddsUp({"Privat": ds})
            self.assertEqual((rows(ds)["Sparen"]["account"], rows(ds)["Anlage ohne Zielkonto"]["amounts"]["2026-02"]), (None, -1000.0), where)

    def test_the_category_account_elsewhere_keeps_the_depot_out(self):
        """As before: a category whose account lies in another area does not go into this area's only depot by guess."""
        del ACCOUNTS["depot2"]
        data = build([(1, "giro", date(2026, 1, 5), 3000.0, {"cat": "Gehalt"}), (2, "giro", date(2026, 3, 3), -500.0, {"cat": "Sparen", "name": "Bank"})],
                     {"cashflow": {"positions": {"Sparen": "saving"}, "category_to_account": {"Sparen": "Kontokorrent"}}})
        self.assertAddsUp(data)
        self.assertEqual(rows(data["Privat"])["Anlage ohne Zielkonto"]["amounts"]["2026-03"], -500.0)
        self.assertEqual(data["Privat"]["cashflow"]["saving_recipients"][0]["how"], "")

    def test_a_participation_kept_by_its_bookings_takes_the_purchase(self):
        """The case that showed it: a company share bought, its account an offline account kept by its bookings --
        like a pension plan whose statements are booked by hand. Only accounts kept by their balances could be a target: the
        category's account chosen above left the payment open below, with "some depot" to choose from. Now any asset of the
        area takes it: the payment is an investment into the account (its group), set against its change in value -- booked
        there later (the share at its worth), only what goes beyond the price is a gain; until then the value stands short by
        the price. Every month adds up, nothing is open."""
        nz = lambda z: {m: v for m, v in z["amounts"].items() if v}
        txs = [(1, "giro", date(2026, 1, 5), 90000.0, {"cat": "Gehalt"}),
               (2, "giro", date(2026, 2, 3), -50000.0, {"cat": "Beteiligungen\\Erwerb", "name": "Verkäuferin"}),
               (3, "stake", date(2026, 4, 10), 52000.0, {"purpose": "Anteil laut Vertrag"})]
        pos = {"Beteiligungen": "saving"}
        _, _, ds = self.data(txs, {"cashflow": {"positions": pos}})                  # nothing chosen: open, never into a depot by itself
        self.assertAddsUp({"Privat": ds})
        self.assertEqual([(a["how"], a["target"], a["open"], a["open_categories"]) for a in ds["cashflow"]["saving_recipients"]],
                         [("", None, 1, ["Beteiligungen / Erwerb"])])
        self.assertEqual(nz(rows(ds)["Anlage ohne Zielkonto"]), {"2026-02": -50000.0})
        self.assertIn("stake", ds["cashflow"]["saving_targets"])                     # ... and its account is there to choose
        for where in ({"category_to_account": {"Beteiligungen": "Beteiligung an Muster GbR"}},
                      {"recipient_to_account": {"g-Privat": {"verkäuferin": "Beteiligung an Muster GbR"}}}):
            area, _, ds = self.data(txs, {"cashflow": dict({"positions": pos}, **where)})
            self.assertEqual(area, "g-Privat")
            self.assertAddsUp({"Privat": ds})
            inv = [z for z in rows(ds, "investing").values() if z["row"].startswith("Beteiligungen / Erwerb")]
            self.assertEqual([(z["account"], z["nw"], z["group"], nz(z)) for z in inv], [("stake", False, "Beteiligungen", {"2026-02": -50000.0})], where)
            val = rows(ds, "valuation")
            self.assertEqual((nz(val["Beteiligung an Muster GbR"]), val["Beteiligung an Muster GbR"]["nw"]), ({"2026-02": -50000.0, "2026-04": 52000.0}, True), where)
            self.assertNotIn("Anlage ohne Zielkonto", val); self.assertNotIn("Depot", val)
            self.assertEqual([(a["target"], a["open"], a["open_categories"]) for a in ds["cashflow"]["saving_recipients"]], [("stake", 0, [])], where)
        # a sale back: the same the other way round (money in under the category)
        txs.append((4, "giro", date(2026, 5, 5), 20000.0, {"cat": "Beteiligungen\\Erwerb", "name": "Verkäuferin"}))
        _, _, ds = self.data(txs, {"cashflow": {"positions": pos, "category_to_account": {"Beteiligungen": "Beteiligung an Muster GbR"}}})
        self.assertAddsUp({"Privat": ds})
        self.assertEqual(nz(rows(ds, "valuation")["Beteiligung an Muster GbR"]), {"2026-02": -50000.0, "2026-04": 52000.0, "2026-05": 20000.0})

    def test_a_counter_booking_found_is_a_transfer_not_paid_in_twice(self):
        """With the target set and the counter-booking in the asset's account within the days a transfer pairs: the two are a
        transfer as any other -- the account's row under investing, nothing set against its change in value a second time, no
        recipient in the list. Booked later than that, the payment is set against it (the test above)."""
        nz = lambda z: {m: v for m, v in z["amounts"].items() if v}
        txs = [(1, "giro", date(2026, 1, 5), 90000.0, {"cat": "Gehalt"}),
               (2, "giro", date(2026, 2, 3), -50000.0, {"cat": "Beteiligungen\\Erwerb", "name": "Verkäuferin"}),
               (3, "stake", date(2026, 2, 4), 50000.0, {"purpose": "Anteil laut Vertrag"})]
        for cf in ({}, {"category_to_account": {"Beteiligungen": "Beteiligung an Muster GbR"}}, {"category_to_account": {"Beteiligungen": "external"}}):
            _, _, ds = self.data(txs, {"cashflow": dict({"positions": {"Beteiligungen": "saving"}}, **cf)})
            self.assertAddsUp({"Privat": ds})
            inv = rows(ds, "investing")
            self.assertEqual([(n, z["account"], z["nw"], nz(z)) for n, z in inv.items()], [("Beteiligung an Muster GbR", "stake", False, {"2026-02": -50000.0})], cf)
            self.assertEqual({n: nz(z) for n, z in rows(ds, "valuation").items() if nz(z)}, {}, cf)
            self.assertEqual(ds["cashflow"]["saving_recipients"], [], cf)

    def test_a_transfer_without_its_counterpart_into_an_asset_kept_by_bookings(self):
        """... and the same for a transfer whose counterpart is missing: chosen for the recipient, an asset kept by its
        bookings takes it (the account's row under investing, its change in value set against it); a bank account chosen
        leaves it open -- money arrives there as a booking."""
        txs = [(1, "giro", date(2026, 1, 5), 9000.0, {"cat": "Gehalt"}),
               (2, "giro", date(2026, 2, 3), -2000.0, {"name": "Autohaus", "cat": "Umbuchung"})]
        area, ds = self.unseen(txs)
        rec = ds["cashflow"]["saving_recipients"]
        self.assertEqual([(a["how"], a["open"], a["open_categories"]) for a in rec], [("", 1, ["Umbuchung"])])
        _, ds = self.unseen(txs, {"cashflow": {"recipient_to_account": {area: {rec[0]["key"]: "Auto"}}}})
        self.assertAddsUp({"Privat": ds})
        inv, val = rows(ds, "investing"), rows(ds, "valuation")
        self.assertEqual((inv["Auto"]["account"], inv["Auto"]["nw"], inv["Auto"]["amounts"]["2026-02"]), ("auto", False, -2000.0))
        self.assertEqual((val["Auto"]["amounts"]["2026-02"], val["Auto"]["nw"]), (-2000.0, True))
        self.assertFalse(rows(ds, "unclear"))
        self.assertEqual([(a["how"], a["target"], a["open"]) for a in ds["cashflow"]["saving_recipients"]], [("recipient", "auto", 0)])
        _, ds = self.unseen(txs, {"cashflow": {"recipient_to_account": {area: {rec[0]["key"]: "Tagesgeld"}}}})
        self.assertAddsUp({"Privat": ds})
        self.assertEqual([(a["how"], a["target"], a["open"]) for a in ds["cashflow"]["saving_recipients"]], [("", None, 1)])
        self.assertTrue(rows(ds, "unclear"))

    def test_no_account_in_moneymoney_for_a_whole_category(self):
        """"Kein Konto in MoneyMoney" for a category (before only per recipient -- a pension paid to an insurer went
        into the area's only depot by itself until each recipient was set): its payments and those of the categories below
        leave the net worth Kontor sees, no depot takes them, nothing is open. A category below with an account of its own
        keeps it, and a recipient's own choice comes first."""
        del ACCOUNTS["depot2"]                                        # one depot: it takes saving by itself
        nz = lambda z: {m: v for m, v in z["amounts"].items() if v}
        txs = [(1, "giro", date(2026, 1, 5), 9000.0, {"cat": "Gehalt"}),
               (2, "giro", date(2026, 3, 3), -200.0, {"cat": "Vorsorge\\Rente", "name": "Muster Leben AG"}),
               (3, "giro", date(2026, 3, 4), -50.0, {"cat": "Vorsorge", "name": "Muster Kasse"}),
               (4, "giro", date(2026, 3, 5), -300.0, {"cat": "Vorsorge\\ETF", "name": "Broker Eins", "iban": self.ONE})]

        def data(cf):
            led = make_ledger(txs)
            config = core.merged_config({"balance": {"roles": {k: v[2] for k, v in ACCOUNTS.items()}}, "cashflow": dict({"positions": {"Vorsorge": "saving"}}, **cf)})
            b = next(x for x in core.bereiche_for(led, config) if x["name"] == "Privat")
            return report.build_dataset(led, config, {}, TODAY, b, {k: v[2] for k, v in ACCOUNTS.items()})
        ds = data({})
        self.assertEqual({a["name"]: (a["how"], a["target"]) for a in ds["cashflow"]["saving_recipients"]},
                         {n: ("depot", "depot") for n in ("Muster Leben AG", "Muster Kasse", "Broker Eins")})          # as before: the only depot
        ds = data({"category_to_account": {"Vorsorge": "external", "Vorsorge\\ETF": "Depot"}})
        self.assertAddsUp({"Privat": ds})
        r = rows(ds, "investing")
        self.assertEqual([(n, r[n]["account"], r[n]["nw"], nz(r[n])) for n in sorted(r)],
                         [("Vorsorge", None, True, {"2026-03": -50.0}), ("Vorsorge / ETF", "depot", False, {"2026-03": -300.0}),
                          ("Vorsorge / Rente", None, True, {"2026-03": -200.0})])
        # (the category's own choice: its row keeps its name -- the key of its plan rule and budget, PlanRules -- and only its
        #  label says where the money goes; " → extern" in the name is what a recipient's choice sends elsewhere)
        self.assertEqual((r["Vorsorge"]["lbl"], r["Vorsorge / Rente"]["lbl"]), (["cf_anlage_extern", "Vorsorge"], ["cf_anlage_extern", "Vorsorge / Rente"]))
        one = data({"category_to_account": {"Vorsorge\\ETF": "Depot"}, "recipient_to_account": {"g-Privat": {"muster kasse": "external"}}})
        self.assertAddsUp({"Privat": one})
        self.assertEqual(sorted(rows(one, "investing")), ["Vorsorge / ETF", "Vorsorge / Rente", "Vorsorge → extern"])   # a recipient's "no account": a row of its own
        one = data({"category_to_account": {"Vorsorge": "external"}, "recipient_to_account": {"g-Privat": {"muster kasse": "external"}}})
        self.assertEqual(sorted(rows(one, "investing")), ["Vorsorge", "Vorsorge / ETF", "Vorsorge / Rente"])            # ... the same as the category's: its row
        self.assertNotIn("Anlage ohne Zielkonto", rows(ds))
        self.assertEqual({a["name"]: (a["how"], a["target"], a["auto_how"], a["open"]) for a in ds["cashflow"]["saving_recipients"]},
                         {"Muster Leben AG": ("external", None, "external", 0), "Muster Kasse": ("external", None, "external", 0), "Broker Eins": ("category", "depot", "category", 0)})
        ds = data({"category_to_account": {"Vorsorge": "external"}, "recipient_to_account": {"g-Privat": {"muster leben ag": "Depot"}}})
        self.assertAddsUp({"Privat": ds})
        r = rows(ds, "investing")
        self.assertEqual((r["Vorsorge / Rente → Depot"]["account"], r["Vorsorge / Rente → Depot"]["nw"]), ("depot", False))
        self.assertEqual({a["name"]: a["how"] for a in ds["cashflow"]["saving_recipients"]}, {"Muster Leben AG": "recipient", "Muster Kasse": "external", "Broker Eins": "external"})
        # the setting: saved, checked without a finding, kept by a package (no account to look up) and in the diagnosis
        led = make_ledger(txs)
        cfg = core.save_positions(core.merged_config({}), {"accounts": {"Vorsorge": "external", "Vorsorge\\ETF": "Depot"}}, led)
        self.assertEqual(cfg["cashflow"]["category_to_account"], {"Vorsorge": "external", "Vorsorge / ETF": "Depot"})
        found = core.check_config(led, [], cfg)
        self.assertEqual([f["severity"] for f in found if "Vorsorge" in f["text"]], ["ok"])          # the account of the category below; "external" is no account to find
        pkg = core.export_package(cfg, ledger=led)
        self.assertEqual(pkg["config"]["cashflow"]["category_to_account"]["Vorsorge"], "external")
        merged, _, _ = core.import_package(core.merged_config({}), pkg, led)
        self.assertEqual(merged["cashflow"]["category_to_account"]["Vorsorge"], "external")
        self.assertEqual(core.save_positions(cfg, {"accounts": {"Vorsorge": ""}}, led)["cashflow"]["category_to_account"], {"Vorsorge / ETF": "Depot"})
        with self.assertRaises(KeyError):
            core.save_positions(cfg, {"accounts": {"Vorsorge": "Extern"}}, led)       # only the word itself; anything else is an account to find

    def test_open_beside_what_has_its_account_is_still_open(self):
        """One recipient under two categories, one with its account, one without: the row reads "by category" -- and still
        counts as open (before, it was listed as settled and its category not marked; only the cash flow's "without target
        account" said so). The category that lacks the account is named, the other is not."""
        txs = self.txs() + [(4, "giro", date(2026, 5, 4), -200.0, {"cat": "Altersvorsorge", "name": "Broker Zwei AG", "iban": self.TWO})]
        _, _, ds = self.data(txs, {"cashflow": {"positions": {"Sparen": "saving", "Altersvorsorge": "saving"}, "category_to_account": {"Sparen": "Depot"}}})
        self.assertAddsUp({"Privat": ds})
        an = {a["key"]: a for a in ds["cashflow"]["saving_recipients"]}
        self.assertEqual((an[self.TWO]["how"], an[self.TWO]["count"], an[self.TWO]["open"], an[self.TWO]["open_categories"]), ("mixed", 2, 1, ["Altersvorsorge"]))
        self.assertEqual((an[self.ONE]["how"], an[self.ONE]["open"], an[self.ONE]["open_categories"]), ("category", 0, []))
        self.assertEqual(rows(ds)["Anlage ohne Zielkonto"]["amounts"]["2026-05"], -200.0)

    def test_saving_settings(self):
        led = make_ledger(self.txs())
        cfg = core.save_positions(core.merged_config({}), {"recipient": {"p": {self.TWO: "Depot Zwei", self.ONE: "external"}}}, led)
        self.assertEqual(cfg["cashflow"]["recipient_to_account"], {"p": {self.TWO: "Depot Zwei", self.ONE: "external"}})
        cfg = core.save_positions(cfg, {"recipient": {"p": {self.ONE: ""}}}, led)           # "" = Kontor's choice again
        self.assertEqual(cfg["cashflow"]["recipient_to_account"], {"p": {self.TWO: "Depot Zwei"}})
        cfg2 = core.save_positions(cfg, {"recipient": {"p": {self.TWO: None}}}, led)
        self.assertEqual(cfg2["cashflow"]["recipient_to_account"], {})
        with self.assertRaises(KeyError):
            core.save_positions(cfg, {"recipient": {"p": {self.TWO: "kein Konto"}}}, led)
        for bad in ({"recipient": []}, {"recipient": {"p": "x"}}, {"recipient": {"p": {"": "depot"}}}, {"recipient": {"p": {self.TWO: 5}}}):
            with self.assertRaises(ValueError):
                core.save_positions(cfg, bad, led)
        # odd shapes by hand are dropped; a package never carries your recipients (their IBANs), nor takes them in
        shaped = core.merged_config({"cashflow": {"recipient_to_account": {"p": {self.TWO: "depot2", "x": 3}, "q": "nein"}}})
        self.assertEqual(shaped["cashflow"]["recipient_to_account"], {"p": {self.TWO: "depot2"}})
        self.assertEqual(core.merged_config({"cashflow": {"recipient_to_account": "nein"}})["cashflow"]["recipient_to_account"], {})
        pkg = core.export_package(cfg, ledger=led)
        self.assertNotIn("recipient_to_account", pkg["config"]["cashflow"])
        merged, _, _ = core.import_package(core.merged_config({}), {"kontor_package": 1, "config": {"cashflow": {"recipient_to_account": {"p": {self.TWO: "depot2"}}}}}, led)
        self.assertEqual(merged["cashflow"].get("recipient_to_account") or {}, {})
        for mode in ("replace", "merge"):                     # your own stay, also when a package replaces the cash flow settings
            merged, _, _ = core.import_package(cfg, {"kontor_package": 1, "config": {"cashflow": {"positions": {"Sparen": "saving"}}}}, led, mode)
            self.assertEqual(merged["cashflow"]["recipient_to_account"], {"p": {self.TWO: "Depot Zwei"}}, mode)
        # a gone account: a note, not an error (Kontor's choice applies again)
        found = core.check_config(led, [], dict(cfg, cashflow=dict(cfg["cashflow"], recipient_to_account={"p": {self.TWO: "weg | Altes Depot"}})))
        self.assertTrue(any(f["severity"] == "warning" and self.TWO in f["text"] for f in found))
        self.assertFalse(any(f["severity"] == "error" and self.TWO in f["text"] for f in found))
        area = next(x for x in core.bereiche_for(led, cfg) if x["name"] == "Privat")["id"]          # an account of another area: a note
        found = core.check_config(led, [], dict(cfg, cashflow=dict(cfg["cashflow"], recipient_to_account={area: {self.TWO: "Kontokorrent"}})))
        self.assertTrue(any(f["severity"] == "warning" and "Kontokorrent" in f["text"] for f in found))


class PlanInterestAsBooked(PlanAddsUp):
    """The planning's interest is what the booking rule would book (3.17.158; ROADMAP, open after the review of 3.17.0): exactly,
    then to the cent, half a cent away from zero -- on the debt of the month before, or a twelfth of the year's interest on its
    base with December taking the cent left over; never the float rounding that lost a cent now and then."""

    TXS = [(1, "darl", date(2026, 2, 2), -400000.0, {"iban": "DE11"}), (2, "giro", date(2026, 2, 2), 400000.0, {"iban": "DE13"}),
           (3, "giro", date(2026, 3, 1), -1500.0, {"iban": "DE13"}), (4, "darl", date(2026, 3, 1), 1500.0, {"iban": "DE11"}),
           (5, "darl", date(2026, 3, 31), -600.0, {"purpose": "Zinsen · #kontor-zins-2026-03"})]

    def plan(self, model, rate, payment=2500.0):
        import rules
        ds = build(self.TXS)["Privat"]
        report.apply_plan(ds, {"loans": {"Darlehen Hausbau": {"interest_percent_pa": rate, "model": model, "payment": payment}}},
                          core.merged_config({"balance": {"roles": {k: v[2] for k, v in ACCOUNTS.items()}}}))
        self.assertPlanAddsUp(ds)
        zins = rows(ds, "financing")["Darlehen Hausbau / Zinsen"]["plan"]["amounts"]
        proj = next(r for r in ds["balance"]["projection"]["rows"] if r.get("name") == "Darlehen Hausbau")["amounts"]
        return ds, zins, proj, rules

    def test_on_the_debt_of_the_month_before(self):
        rate = 4.14          # (one month of this debt at exactly half a cent -- the floats gave a cent less)
        ds, zins, proj, rules = self.plan("remaining_debt_monthly", rate)
        pm, prev, floats_differ = [ds["plan_running"]] + ds["plan_months"], ds["actual_until"], False          # (nothing of June's rate is booked yet)
        for mk in pm:
            before = -(proj.get(prev) if prev in proj else next(r for r in ds["balance"]["rows"] if r.get("name") == "Darlehen Hausbau")["amounts"][prev])
            want = rules._interest_of("remaining_debt_monthly", before, rate, int(mk[5:7]))
            self.assertEqual(zins[mk], -want, mk)
            floats_differ = floats_differ or rules._interest_floats("remaining_debt_monthly", before, rate, int(mk[5:7])) != want
            prev = mk
        self.assertTrue(floats_differ, "no month at half a cent: the case proves nothing -- choose another rate")

    def test_a_twelfth_of_the_year_and_december_the_rest(self):
        rate = 3.0
        ds, zins, proj, rules = self.plan("yearly_base", rate, payment=1000.0)
        base = -proj["2026-12"]
        months = ["2027-%02d" % m for m in range(1, 13)]
        self.assertTrue(set(months) <= set(ds["plan_months"]))
        from model import part
        yearly, per = part(base, rate, 100), part(part(base, rate, 100), 1, 12)
        self.assertEqual([zins[mk] for mk in months[:11]], [-per] * 11)
        self.assertEqual(round(-sum(zins[mk] for mk in months), 2), yearly)          # the year's interest to the cent
        self.assertEqual(zins["2027-12"], -rules._interest_of("yearly_base", base, rate, 12))


    def test_a_base_you_set_for_the_year(self):
        """A base set in the booking rule for a year (Basis je Jahr): the plan's interest rests on it, as the rule books it --
        not on the balance at the end of the year before (3.17.161)."""
        import rules
        from model import part
        cfg = {"loans": [{"name": "Hausbau", "loan_account": "Darlehen Hausbau", "source_accounts": ["Giro"],
                          "interest": {"model": "yearly_base", "rate_list": [{"from_date": "2026-01-01", "percent": 3.0}], "booking_day": "ultimo",
                                       "base_override": {"2027": 120000}}}]}
        ds = build(self.TXS, cfg)["Privat"]
        report.apply_plan(ds, {"loans": {"Darlehen Hausbau": {"payment": 1000.0}}}, core.merged_config(dict({"balance": {"roles": {k: v[2] for k, v in ACCOUNTS.items()}}}, **cfg)))
        self.assertPlanAddsUp(ds)
        zins = rows(ds, "financing")["Darlehen Hausbau / Zinsen"]["plan"]["amounts"]
        per = part(part(120000, 3.0, 100), 1, 12)
        self.assertEqual([zins["2027-%02d" % m] for m in range(1, 12)], [-per] * 11)
        self.assertEqual(zins["2027-12"], -rules._interest_of("yearly_base", 120000, 3.0, 12))
        proj = next(r for r in ds["balance"]["projection"]["rows"] if r.get("name") == "Darlehen Hausbau")["amounts"]
        self.assertEqual(zins["2028-01"], -part(part(-proj["2027-12"], 3.0, 100), 1, 12))          # the next year: the balance again


    def test_what_the_empty_fields_of_the_loan_plan_say(self):
        """plan_basis: the rate of the booking rule in the first plan month and the average payment -- what stands in grey is what
        is planned; without a rule the loan's rows go by their own rule; a payment of 0 is none (it counted as "empty"), a minus
        before a payment does not turn it round (nothing was repaid then)."""
        rates = [{"from_date": "2026-01-01", "percent": 0.6}, {"from_date": "2026-07-01", "percent": 0.9}]
        cfg = lambda r: core.merged_config(dict({"balance": {"roles": {k: v[2] for k, v in ACCOUNTS.items()}}},
                                                **({"loans": [{"name": "Hausbau", "loan_account": "Darlehen Hausbau", "source_accounts": ["Giro"],
                                                               "interest": {"model": "remaining_debt_monthly", "rate_list": rates, "booking_day": "ultimo"}}]} if r else {})))
        def run(entry, rule=True):
            c = cfg(rule); ds = build(self.TXS, {k: v for k, v in c.items() if k == "loans" and rule})["Privat"]
            report.apply_plan(ds, {"loans": {"Darlehen Hausbau": entry}} if entry else {}, c)
            self.assertPlanAddsUp(ds)
            u = next(iter(ds["plan_basis"]["loans"]))
            return ds["plan_basis"]["loans"][u], rows(ds, "financing")["Darlehen Hausbau / Tilgung"]["plan"]["amounts"], rows(ds, "financing")["Darlehen Hausbau / Zinsen"]["plan"]["amounts"], ds["plan_months"]
        b, repaid, interest, pm = run(None)
        self.assertEqual((b["from"], b["rate"]), ("rule", 0.9 if pm[0] >= "2026-07" else 0.6)); self.assertGreater(b["payment"], 0)
        self.assertEqual(round(-(repaid[pm[0]] + interest[pm[0]]), 2), b["payment"])
        self.assertEqual(run({"payment": b["payment"]})[1:3], (repaid, interest)); self.assertEqual(run({"payment": -b["payment"]})[1:3], (repaid, interest))
        none = run({"payment": 0})
        self.assertFalse(any(abs(v) > 0.005 for v in none[1].values())); self.assertEqual(none[0], b)          # (what applies when empty stays the same)
        self.assertEqual(run(None, rule=False)[0], {"from": "row", "rate": None, "payment": b["payment"], "months": b["months"]})

    def test_a_rate_changed_later_in_the_rule(self):
        """A later rate in the booking rule (the fixed rate ends): the plan's interest follows it from that month -- on the debt
        each month, on the year's base from the year it applies on 1 January; 0 % is a rate as well (3.17.162)."""
        from model import part
        rates = [{"from_date": "2026-01-01", "percent": 3.0}, {"from_date": "2027-04-01", "percent": 4.5}, {"from_date": "2028-01-01", "percent": 0.0}]
        for model in ("remaining_debt_monthly", "yearly_base"):
            cfg = {"loans": [{"name": "Hausbau", "loan_account": "Darlehen Hausbau", "source_accounts": ["Giro"],
                              "interest": {"model": model, "rate_list": rates, "booking_day": "ultimo"}}]}
            ds = build(self.TXS, cfg)["Privat"]
            report.apply_plan(ds, {"loans": {"Darlehen Hausbau": {"payment": 2500.0}}}, core.merged_config(dict({"balance": {"roles": {k: v[2] for k, v in ACCOUNTS.items()}}}, **cfg)))
            self.assertPlanAddsUp(ds)
            zins = rows(ds, "financing")["Darlehen Hausbau / Zinsen"]["plan"]["amounts"]
            proj = next(r for r in ds["balance"]["projection"]["rows"] if r.get("name") == "Darlehen Hausbau")["amounts"]
            if model == "remaining_debt_monthly":
                self.assertEqual(zins["2027-03"], -part(-proj["2027-02"], 3.0, 1200), model)
                self.assertEqual(zins["2027-04"], -part(-proj["2027-03"], 4.5, 1200), model)
            else:
                yearly = part(-proj["2026-12"], 3.0, 100)          # 2027: the rate of 1 January
                self.assertEqual(zins["2027-04"], -part(yearly, 1, 12), model)
            self.assertEqual(zins["2028-02"], 0.0, model)          # 0 %: no interest


class InterestAndDividends(Reconciles, PlanAddsUp):
    """DRS 21 (German GAAP, no choice; user 2026-11-26, for every area, private ones too): interest and dividends received are
    investing (a group of their own, Kapitalerträge), interest paid and distributions paid financing -- none of them in the
    surplus. Received ones still raise net worth and are planned like income."""

    def test_received_under_investing_paid_under_financing(self):
        nz = lambda z: {m: v for m, v in z["amounts"].items() if v}
        data = build([(1, "giro", date(2026, 2, 1), 3000.0, {"cat": "Gehalt"}),
                      (2, "tg", date(2026, 2, 28), 12.34, {"cat": "Kapitalerträge\\Zinsen"}),
                      (3, "giro", date(2026, 2, 15), 250.01, {"cat": "Kapitalerträge\\Dividenden"}),
                      (4, "giro", date(2026, 2, 3), -45.67, {"cat": "Darlehen\\Zinsen"}),
                      (5, "giro", date(2026, 2, 9), -100.0, {"cat": "Lebensmittel"}),
                      (6, "giro", date(2026, 3, 15), -0.01, {"cat": "Kapitalerträge\\Dividenden", "purpose": "Korrektur Dividende"})])
        self.assertAddsUp(data)
        p = data["Privat"]
        self.assertEqual(sorted(rows(p, "income")), ["Arbeitseinkommen"])                   # the surplus: work alone
        z = rows(p, "investing")["Kapitalerträge"]
        self.assertEqual((nz(z), z["group"], z["glbl"], z["kind"], z["nw"]), ({"2026-02": 262.35, "2026-03": -0.01}, "Kapitalerträge", ["pos_capital_income"], "capital_income", True))
        self.assertEqual({d["category"]: nz(d) for d in z["details"]}, {"Kapitalerträge / Dividenden": {"2026-02": 250.01, "2026-03": -0.01}, "Kapitalerträge / Zinsen": {"2026-02": 12.34}})
        self.assertEqual(nz(rows(p, "financing")["Zinsen"]), {"2026-02": -45.67})
        secs = {x["name"]: round(sum(z["amounts"].get("2026-02", 0.0) for z in x["rows"]), 2) for x in p["cashflow"]["sections"]}
        cash = round(sum(secs.get(k, 0.0) for k in ("income", "expenses", "investing", "financing", "unclear")), 2)
        nw = round(sum(z["amounts"].get("2026-02", 0.0) for x in p["cashflow"]["sections"] for z in x["rows"] if z["nw"]), 2)
        self.assertEqual((secs["income"] + secs["expenses"], secs["investing"], secs["financing"], cash, nw),
                         (2900.0, 262.35, -45.67, 3116.68, 3116.68))                    # to the cent: all of it changes net worth
        self.assertEqual(round(sum(z["amounts"].get("2026-02", 0.0) for x in p["cashflow"]["sections"] for z in x["rows"] if z["kind"] == "interest"), 2),
                         -45.67)                                                         # interest paid only (the interest burden)

    def test_a_company_receives_and_pays_out(self):
        nz = lambda z: {m: v for m, v in z["amounts"].items() if v}
        data = build([(1, "kk", date(2026, 4, 30), 0.83, {"purpose": "Habenzinsen"}),                         # by the words: estimated
                      (2, "kk", date(2026, 4, 10), 1500.0, {"iban": "DE77", "cat": "Beteiligungserträge\\Dividenden", "name": "Andere AG"}),
                      (3, "kk", date(2026, 4, 20), -2000.0, {"iban": "DE88", "cat": "Gewinnausschüttung", "name": "Mitgesellschafterin"}),
                      (4, "kk", date(2026, 4, 25), -310.5, {"cat": "Zinsen Verkäuferdarlehen"})])
        self.assertAddsUp(data)
        g = data["Muster GbR"]
        self.assertNotIn("Kapitalerträge", rows(g, "income"))
        self.assertEqual(nz(rows(g, "investing")["Kapitalerträge"]), {"2026-04": 1500.83})
        self.assertEqual(nz(rows(g, "financing")["Einlagen/Entnahmen Gesellschafter"]), {"2026-04": -2000.0})
        self.assertEqual(nz(rows(g, "financing")["Zinsen"]), {"2026-04": -310.5})
        self.assertEqual(round(sum(z["amounts"].get("2026-04", 0.0) for x in g["cashflow"]["sections"] if x["name"] in ("income", "expenses") for z in x["rows"]), 2), 0.0)

    def test_planned_like_income_and_your_plan_kept(self):
        txs = plan_txs()
        n = len(txs)
        for k in range(18):
            y, m = 2025 + (k // 12), 1 + k % 12
            txs.append((n + 1 + k, "giro", date(y, m, 15), 100.0, {"cat": "Kapitalerträge\\Dividenden"}))
        ds = plan_ds({"income_increase_percent_pa": 3, "expense_increase_percent_pa": 1.5}, txs=txs)
        self.assertPlanAddsUp(ds)
        z = rows(ds, "investing")["Kapitalerträge"]
        self.assertEqual((z["plan"]["rule"]["increase"], z["plan"]["rule"]["inc_from"]), (3.0, "standard"))    # income's rate
        pm = ds["plan_months"]
        self.assertTrue(all(z["plan"]["amounts"][mk] > 0 for mk in pm))                    # received: positive, as income
        self.assertEqual(z["plan"]["amounts"][pm[0]], round(100.0 * 1.03 ** (1 / 12), 2))
        f = ds["plan_figures"]
        self.assertEqual(f["income"], round(sum(ds["cashflow"]["sums"][mk]["income"] for mk in pm[:12]), 2))
        self.assertTrue(all(abs(ds["cashflow"]["sums"][mk]["investing"] - z["plan"]["amounts"][mk]) < 0.005 for mk in pm))
        # your rule for the row, where it stands (investing): a fixed amount received stays what you wrote -- money in
        own = plan_ds({"rows": {"investing/Kapitalerträge": {"method": "fix", "amount": 80, "increase_percent_pa": 0}}}, txs=txs)
        z = rows(own, "investing")["Kapitalerträge"]
        self.assertEqual((z["plan"]["rule"]["method"], z["plan"]["rule"]["from"], z["plan"]["amounts"][pm[0]]), ("fix", "position", 80.0))


class MirrorsAndCompanies(Reconciles):
    def test_a_mirror_into_a_company_counts_at_once(self):
        """A company counts as set up with an account mirror into one of its accounts: a payment to it from another company is
        a contribution there (Investitionen) -- also when only the mirror was added and nothing changed in MoneyMoney."""
        areas = [{"id": "p", "name": "Privat", "kind": "private", "main_area": True, "accounts": ["Privat"]},
                 {"id": "m", "name": "Muster GbR", "kind": "company", "accounts": ["Muster GbR"]},
                 {"id": "k", "name": "Kinder", "kind": "company", "accounts": ["Kinder"]}]
        led = make_ledger([(1, "kk", date(2026, 3, 3), -10000.0, {"iban": "DE31"}), (2, "kind", date(2026, 3, 3), 10000.0, {"iban": "DE21"})])
        before = datasets(led, {"areas": areas})
        self.assertEqual([s for s in ("investing", "financing") if rows(before["Muster GbR"], s)], ["financing"])
        after = datasets(led, {"areas": areas, "account_mirrors": [{"a": "Auto", "b": "Kinderkonto", "from_date": "all"}]})
        self.assertEqual([s for s in ("investing", "financing") if rows(after["Muster GbR"], s)], ["investing"])
        for data in (before, after):
            self.assertAddsUp(data)


class LegalForms(Reconciles):
    """An area's legal form (Bereiche -> Rechtsform; report.FORMS): only what you set counts, never the area's name. A partnership
    owes no income tax: a category for it (income tax, church tax, solidarity surcharge, tax on capital income -- not what it
    pays for its staff) paid from a partnership is its partners' withdrawal (financing), not a tax; in a corporation, a
    foundation or for a person it stays a tax, and so it does in a company whose form is not set. Your own choice for the
    category counts in every form."""

    @staticmethod
    def areas(form):
        gbr = dict({"id": "m", "name": "Muster GbR", "kind": "company", "accounts": ["Muster GbR"]}, **({"form": form} if form is not None else {}))
        return [{"id": "p", "name": "Privat", "kind": "private", "form": "private", "main_area": True, "accounts": ["Privat"]}, gbr,
                {"id": "k", "name": "Kinder", "kind": "private", "accounts": ["Kinder"]}]

    def where(self, txs, form, positions=None):
        """(the partnership's withdrawals, its expenses) over all months -- after checking that every month adds up."""
        cfg = dict({"areas": self.areas(form)}, **({"cashflow": {"positions": positions}} if positions else {}))
        data = datasets(make_ledger(txs), cfg)
        self.assertAddsUp(data)
        g = data["Muster GbR"]
        fin = rows(g, "financing").get("Einlagen/Entnahmen Gesellschafter")
        return (round(sum(fin["amounts"].values()), 2) if fin else 0.0, round(sum(sum(z["amounts"].values()) for z in rows(g, "expenses").values()), 2))

    def test_the_form_is_set_never_read_from_the_name(self):
        cfg = core.merged_config({"areas": [
            {"id": "a", "name": "Alpha GbR", "kind": "private", "form": "corporation", "accounts": ["x"]},     # the form decides the kind
            {"id": "b", "name": "Beta GmbH", "kind": "company", "form": "gbr", "accounts": ["x"]},              # none of the list: none
            {"id": "c", "name": "Gamma", "kind": "private", "accounts": ["x"]},                                 # saved before forms: private
            {"id": "d", "name": "Delta GbR", "kind": "company", "form": [5], "accounts": ["x"]},
            {"id": "e", "name": "Epsilon", "form": "private", "kind": "company", "accounts": ["x"]}]})
        a, b, c, d, e = cfg["areas"]
        self.assertEqual((a["form"], a["kind"], e["kind"]), ("corporation", "company", "private"))
        self.assertNotIn("form", b); self.assertNotIn("form", d); self.assertEqual((b["kind"], d["kind"]), ("company", "company"))
        self.assertEqual([report.area_form(x) for x in (a, b, c, d, e)], ["corporation", "", "private", "", "private"])
        got = {x["name"]: (x["kind"], x["form"]) for x in core.bereiche_for(make_ledger([]), core.merged_config({"areas": self.areas(None)}))}
        self.assertEqual(got, {"Privat": ("private", "private"), "Muster GbR": ("company", ""), "Kinder": ("private", "private")})
        # without areas of your own (each group of MoneyMoney proposed as one): no form for a company -- nothing from its name
        self.assertEqual({x["name"]: x["form"] for x in core.bereiche_for(make_ledger([]), core.merged_config({}))}.get("Muster GbR"), "")

    def test_a_partnerships_income_tax_is_its_partners_withdrawal(self):
        txs = [(1, "kk", date(2026, 3, 3), 5000.0, {"cat": "Vermietung\\Miete", "name": "Mieter"}),
               (2, "kk", date(2026, 3, 10), -1200.0, {"cat": "Steuern\\Einkommensteuer", "name": "Finanzamt"}),
               (3, "kk", date(2026, 3, 12), -300.0, {"cat": "Personal\\Lohnsteuer & Kirchensteuer", "name": "Finanzamt"}),
               (4, "kk", date(2026, 3, 15), -400.0, {"cat": "Steuern\\Gewerbesteuer", "name": "Stadtkasse"}),
               (5, "kk", date(2026, 4, 10), -55.5, {"cat": "Steuern\\Solidaritätszuschlag", "name": "Finanzamt"}),
               (6, "kk", date(2026, 4, 11), 80.0, {"cat": "Steuern\\Einkommensteuer", "name": "Finanzamt"})]          # paid back: put in
        for form in ("asset_partnership", "trading_partnership"):
            self.assertEqual(self.where(txs, form), (-1175.5, -700.0), form)
        for form in ("corporation", "nonprofit", None):
            self.assertEqual(self.where(txs, form), (0.0, -1875.5), form)
        # your own choice for the category counts in every form
        self.assertEqual(self.where(txs, "asset_partnership", {"Steuern / Einkommensteuer": "taxes"}), (-55.5, -1820.0))
        self.assertEqual(self.where(txs, "corporation", {"Steuern / Einkommensteuer": "partners"}), (-1120.0, -755.5))
        # Cashflow-Positionen proposes the same, area by area
        led = make_ledger(txs + [(7, "giro", date(2026, 3, 3), -900.0, {"cat": "Steuern\\Einkommensteuer", "name": "Finanzamt"}),
                                 (8, "giro", date(2026, 4, 3), -900.0, {"cat": "Steuern\\Einkommensteuer", "name": "Finanzamt"}),
                                 (9, "giro", date(2026, 5, 3), -900.0, {"cat": "Steuern\\Einkommensteuer", "name": "Finanzamt"})])
        for form, want in (("asset_partnership", ("taxes", ["partners"])), ("corporation", ("taxes", []))):
            cfg = core.merged_config({"areas": self.areas(form)})
            row = next(r for r in core.positions_overview(led, cfg, [], TODAY)["categories"] if r["path"] == "Steuern / Einkommensteuer")
            self.assertEqual((row["proposal"], row["proposal_also"]), want, form)

    def test_partner_taxes_by_their_words(self):
        for path, want in (("Steuern / Einkommensteuer", True), ("ESt-Vorauszahlung", True), ("Kirchensteuer", True),
                           ("Steuern / Kapitalertragsteuer", True), ("Abgeltungssteuer", True), ("Solidaritätszuschlag", True),
                           ("Personal / Lohnsteuer & Kirchensteuer", False), ("Gehalt / Kirchensteuer", False),
                           ("Steuern / Gewerbesteuer", False), ("Steuern / Körperschaftsteuer", False), ("Umsatzsteuer", False),
                           ("Grundsteuer", False), ("Einkommen", False)):
            self.assertEqual(report.partner_tax(path), want, path)
            self.assertEqual(report.recognised_position(path, False, True, "asset_partnership") == "partners", want, path)
            self.assertNotEqual(report.recognised_position(path, False, True, "corporation"), "partners" if want else "?", path)

    def test_random_forms_and_taxes(self):
        """Random months of a partnership's or company's taxes and rent, in a random legal form (or none): every month adds
        up, the partners' taxes stand under withdrawals exactly in a partnership, everything else where it stood before."""
        cats = ("Steuern\\Einkommensteuer", "Steuern\\Kirchensteuer", "ESt-Vorauszahlung", "Steuern\\Gewerbesteuer", "Personal\\Lohnsteuer",
                "Personal\\Kirchensteuer Arbeitnehmer", "Steuern\\Solidaritätszuschlag", "Vermietung\\Miete", "Nebenkosten", "Abgeltungsteuer")
        forms = report.FORMS + (None, "", "gbr")
        for seed in F.fuzz_seeds("Rechtsform"):
            rnd = random.Random(seed)
            form = forms[seed % len(forms)]
            txs, day = [], date(2025, 1, 1)
            for i in range(rnd.randrange(1, 40)):
                day += timedelta(days=rnd.randrange(0, 25))
                if day > TODAY:
                    break
                cat = rnd.choice(cats)
                amount = round(rnd.choice([1, -1]) * rnd.choice([0.01, 12.34, 500, 1999.99, 25000]) * (1 if cat.startswith("Vermietung") else -1 if rnd.random() < 0.8 else 1), 2)
                txs.append((i + 1, rnd.choice(["kk", "kk", "giro"]), day, amount, {"cat": cat, "name": rnd.choice(["Finanzamt", "Mieter", "x"])}))
            with self.subTest(seed=seed), F.case(seed):
                cfg = core.merged_config({"areas": self.areas(form)})
                partners = report.area_form(cfg["areas"][1]) in report.PARTNERSHIPS
                self.assertEqual(partners, form in report.PARTNERSHIPS)
                withdrawn, _ = self.where(txs, form)
                # per category: the sums of the partnership's bookings (positions are by the whole category, as the cash flow has them)
                gbr = [e for e in txs if e[1] == "kk"]
                per = defaultdict(float)
                for e in gbr:
                    per[e[4]["cat"].replace("\\", " / ")] += e[3]
                want = round(sum(v for c, v in per.items() if partners and report.partner_tax(c)), 2)
                self.assertAlmostEqual(withdrawn, want, 2, "seed %d (%s)" % (seed, form))


class FormPositions(Reconciles):
    """The positions an area can have follow its legal form (report.FORM_ONLY; the user, 2026-12-14): a person has no staff,
    a company no living costs; revenue and goods only a business that trades, gifts a person or a non-profit. Kontor proposes
    only what fits; your choice counts where it fits, elsewhere Kontor's proposal for that area. Building work that raises a
    property's value is an investment in it, as its price; its upkeep stays a cost."""
    SOME = ("Personal", "Personalausweis", "Wareneinkauf", "Umsatzerlöse", "Betriebskosten", "Wohnen / Betriebskosten", "Lebensmittel",
            "Gehalt", "Spenden", "Urlaub", "Arzt", "Software", "Miete", "Zinsen", "Tilgung", "Einkommensteuer", "Entnahme", "Irgendwas",
            "Vermietung / Parkweg / Modernisierung", "Vermietung / Parkweg / Reparatur", "Wohnen / Umbau", "Geschenke", "Kita", "Auto")

    def test_each_form_has_its_positions(self):
        fp = report.form_positions()
        only = lambda f: sorted(k for k in report.FORM_ONLY if k in fp[f])
        self.assertEqual(only("private"), ["gifts_in", "health", "leisure", "living", "work_income"])
        self.assertEqual(only("asset_partnership"), ["operations", "staff"])
        self.assertEqual(only("trading_partnership"), ["goods", "operations", "revenue", "staff"])
        self.assertEqual(only("corporation"), ["goods", "operations", "revenue", "staff"])
        self.assertEqual(only("nonprofit"), ["gifts_in", "goods", "operations", "revenue", "staff"])
        self.assertEqual(only("company"), ["gifts_in", "goods", "operations", "revenue", "staff"])     # a company's form not set: any company's
        everywhere = {"benefits", "rental", "refunds", "other_income", "housing", "mobility", "insurance", "education", "property_costs",
                      "administration", "taxes", "vat", "donations", "advances", "other_expenses", "saving", "capital_income", "repayment",
                      "loan_interest", "partners", "ignore"}
        self.assertEqual(everywhere | set(report.FORM_ONLY), set(report.POS))
        for f, ks in fp.items():
            self.assertEqual(ks, [k for k, _, _ in report.POSITIONS if k in ks], f)          # in the outline's order
            self.assertLessEqual(everywhere, set(ks), f)
        # without the area (a check that knows none): every position; a form not of the list counts as a company's not set
        self.assertTrue(all(report.fits(k, "") for k in report.POS))
        self.assertEqual((report.fits("staff", "private"), report.fits("staff", "", True), report.fits("living", "", True),
                          report.fits("living", "gbr", True), report.fits(None, "private"), report.fits("transfer", "corporation")),
                         (False, True, False, False, True, True))

    def test_proposals_fit_the_form(self):
        for path, inc, form, want in (
                ("Personal", False, "private", "other_expenses"), ("Personal", False, "asset_partnership", "staff"),     # a caretaker
                ("Personalausweis", False, "private", "other_expenses"),
                ("Wareneinkauf", False, "asset_partnership", "other_expenses"), ("Wareneinkauf", False, "trading_partnership", "goods"),
                ("Umsatzerlöse", True, "asset_partnership", "other_income"), ("Umsatzerlöse", True, "corporation", "revenue"),
                ("Betriebskosten", False, "private", "housing"), ("Wohnen / Betriebskosten", False, "private", "housing"),   # a home's (BetrKV)
                ("Betriebskosten", False, "corporation", "operations"), ("Vermietung / Parkweg / Betriebskosten", False, "private", "property_costs"),
                ("Lebensmittel", False, "corporation", "other_expenses"), ("Lebensmittel", False, "private", "living"),
                ("Gehalt", True, "corporation", "other_income"), ("Gehalt", False, "corporation", "staff"), ("Gehalt", True, "private", "work_income"),
                ("Spenden", True, "nonprofit", "gifts_in"), ("Spenden", True, "corporation", "other_income"), ("Spenden", False, "corporation", "donations"),
                ("Urlaub", False, "trading_partnership", "other_expenses"), ("Arzt", False, "nonprofit", "other_expenses"),
                ("Software", False, "private", "other_expenses"), ("Software", False, "asset_partnership", "operations"),
                ("Gehalt", False, "", "staff"), ("Lebensmittel", False, "", "living")):     # without the area: as before
            self.assertEqual(report.propose_position(path, inc, form not in ("", "private"), form), want, (path, inc, form))
        # every word Kontor knows, in every form and direction: a position the form can have
        words = {w for ws, *_ in report.POSITION_FIRST + report.POSITION_HINTS + report.POSITION_CONTEXT for w in ws}
        for w in sorted(words):
            for form in report.FORMS + ("",):
                for inc in (True, False):
                    for company in ((False,) if form == "private" else (True,)):
                        pos = report.propose_position(w.capitalize(), inc, company, form)
                        self.assertTrue(report.fits(pos, form, company), (w, form, inc, pos))

    def test_your_choice_counts_where_it_fits(self):
        """"Gehalt": your salary in, your company's out. Chosen as work income it is staff in the company's accounts (its
        proposal there); chosen as staff it is work income in yours; one that fits neither (living for a company) counts as
        chosen where it fits. Cashflow-Positionen offers what the forms of the areas it is booked in can have."""
        txs = [(1, "giro", date(2026, 3, 3), 3000.0, {"cat": "Gehalt", "name": "Arbeitgeber AG"}),
               (2, "kk", date(2026, 3, 10), -2500.0, {"cat": "Gehalt", "name": "Max Muster"}),
               (3, "giro", date(2026, 3, 12), -400.0, {"cat": "Personal", "name": "Putzhilfe"}),
               (4, "kk", date(2026, 3, 13), -100.0, {"cat": "Personal", "name": "Hausmeister"})]
        areas = LegalForms.areas("corporation")

        def where(positions):
            data = datasets(make_ledger(txs), {"areas": areas, "cashflow": {"positions": positions}})
            self.assertAddsUp(data)
            return {name: {z["lbl"][0]: round(sum(z["amounts"].values()), 2) for s in ("income", "expenses") for z in rows(data[name], s).values()
                           if any(z["amounts"].values())} for name in ("Privat", "Muster GbR")}
        mine = {"Privat": {"pos_work_income": 3000.0, "pos_other_expenses": -400.0}, "Muster GbR": {"pos_staff": -2600.0}}
        for chosen in ({}, {"Gehalt": "work_income"}, {"Gehalt": "staff"}, {"Gehalt": "staff", "Personal": "staff"}):
            self.assertEqual(where(chosen), mine, chosen)
        self.assertEqual(where({"Gehalt": "living", "Personal": "living"}),
                         {"Privat": {"pos_living": -400.0 + 3000.0}, "Muster GbR": {"pos_staff": -2600.0}})
        # a choice above it that does not fit counts as Kontor's proposal there as well
        self.assertEqual(where({"Personal": "operations"})["Privat"], {"pos_work_income": 3000.0, "pos_other_expenses": -400.0})
        cfg = core.merged_config({"areas": areas})
        got = {r["path"]: r["forms"] for r in core.positions_overview(make_ledger(txs), cfg, [], TODAY)["categories"]}
        self.assertEqual(got, {"Gehalt": ["corporation", "private"], "Personal": ["corporation", "private"]})
        self.assertEqual(core.positions_overview(make_ledger(txs), cfg, [], TODAY)["fits"], report.form_positions())
        # a company whose form is not set: any company's positions
        got = core.positions_overview(make_ledger(txs[1:2]), core.merged_config({"areas": LegalForms.areas(None)}), [], TODAY)["categories"]
        self.assertEqual(got[0]["forms"], ["company"])

    def test_building_work_raises_the_value(self):
        """A modernisation, an extension, a conversion of a property (or of your home) is an investment in it as its price: into
        the property's account, out of its costs, the tax overview's costs and its actual costs of the year; its upkeep (repairs,
        renovation, "Sanierung" alone) stays a cost. What its account (kept by its bookings) does not show of it stands against
        its change in value; with a counter-booking there it is a transfer as the price."""
        for path, prop, want in (
                ("Vermietung / Parkweg / Modernisierung", False, "improvement"), ("Vermietung / Parkweg / Umbau", False, "improvement"),
                ("Immobilien / Parkweg / Dachgeschossausbau", False, "improvement"), ("Haus / Anbau", False, "improvement"),
                ("Wohnen / Modernisierung", False, "improvement"), ("Modernisierung", False, "improvement"), ("Kernsanierung", False, "improvement"),
                ("Energetische Sanierung", False, "improvement"), ("Parkweg / Umbau", True, "improvement"), ("Parkweg / Umbau", False, ""),
                ("Parkweg / Kauf", True, "price"), ("Vermietung / Parkweg / Reparatur", False, ""), ("Vermietung / Parkweg / Sanierung", False, ""),
                ("Wohnen / Renovierung", False, ""), ("Vermietung / Parkweg / Instandhaltung", False, ""), ("Breitbandausbau", False, ""),
                ("Kapitalaufstockung", False, ""), ("Haushalt / Umbau", False, ""), ("Vermietung / Parkweg / Modernisierungsumlage", False, ""),
                ("Modernisierungskredit", False, ""), ("Wohnen / Modernisierung / Zinsen", False, ""), ("Energieberatung energetische Sanierung", False, ""),
                ("Vermietung / Parkweg / KfW-Zuschuss Modernisierung", False, ""), ("Gemüseanbau", False, ""),
                # everything put into it in one category with its price ("Kaufpreis & Investitionen"), or "Investitionen" alone
                ("Parkweg / Kaufpreis & Investitionen", True, "price"), ("Parkweg / Investitionen", True, "improvement"),
                ("Vermietung / Parkweg / Investitionen", False, "improvement"),
                # (a notary, the tax on the purchase, an agent: costs of the purchase wherever they stand -- part of them is for the land,
                # § 255 HGB; as "improvement" all of it was written off with the building)
                ("Parkweg / Investitionen / Notar", True, "costs"),
                ("Parkweg / Investitionen", False, ""), ("Sparen & Anlegen / Investitionen", False, ""),
                ("Parkweg / Investitionskredit", True, ""), ("Parkweg / Investitionszulage", True, ""),
                ("Parkweg / Investitionsabzugsbetrag", True, ""), ("Parkweg / Investitionen / Zinsen", True, "")):
            self.assertEqual(report.purchase_kind(path, prop), want, path)
        for path, inc, want in (("Vermietung / Parkweg / Modernisierung", False, "saving"), ("Wohnen / Modernisierung", False, "saving"),
                                ("Vermietung / Parkweg / Reparatur", False, "property_costs"), ("Wohnen / Renovierung", False, "housing"),
                                ("Vermietung / Parkweg / Modernisierungsumlage", True, "rental"),
                                ("Vermietung / Parkweg / Investitionen", False, "saving"),
                                ("Immobilien / Parkweg / Kaufpreis & Investitionen", False, "saving")):
            self.assertEqual(report.propose_position(path, inc), want, path)
        from unittest import mock
        im = {"id": "p1", "name": "Parkweg", "area": "g-Privat", "category": "Vermietung\\Parkweg", "property_account": "Haus Parkweg"}
        txs = [(1, "giro", date(2025, 1, 10), 500000.0, {"cat": "Gehalt"}),
               (2, "giro", date(2025, 2, 1), -100000.0, {"cat": "Vermietung\\Parkweg\\Kaufpreis"}), (3, "haus", date(2025, 2, 1), 100000.0, {}),
               (4, "giro", date(2025, 5, 3), -30000.0, {"cat": "Vermietung\\Parkweg\\Modernisierung"}),
               (5, "giro", date(2025, 5, 5), -2000.0, {"cat": "Vermietung\\Parkweg\\Instandhaltung"}),
               (6, "giro", date(2025, 6, 3), -8000.0, {"cat": "Vermietung\\Parkweg\\Umbau"}), (7, "haus", date(2025, 6, 3), 8000.0, {})]
        with mock.patch.dict(ACCOUNTS, {"haus": ("Haus Parkweg", "Privat", "real_estate", None, "offline")}):
            data = build(txs, {"real_estate": [im]})
            self.assertAddsUp(data)
            p, val = rows(data["Privat"], "investing"), rows(data["Privat"], "valuation")
            z = p["Vermietung / Parkweg / Modernisierung"]
            self.assertEqual((z["amounts"]["2025-05"], z["account"], z["group"], z["nw"]), (-30000.0, "haus", "Immobilien", False))
            self.assertEqual(val["Haus Parkweg"]["amounts"]["2025-05"], -30000.0)          # its account does not say it is worth more
            self.assertEqual(p["Haus Parkweg"]["amounts"]["2025-06"], -8000.0)             # booked there too: a transfer, as the price
            self.assertEqual(round(sum(rows(data["Privat"])["Parkweg · Kosten"]["amounts"].values()), 2), -2000.0)
            # the property's category without a word of a building: its category says it
            other = dict(im, category="Parkweg")
            data = build([(1, "giro", date(2025, 1, 10), 500000.0, {"cat": "Gehalt"}), (2, "giro", date(2025, 5, 3), -9000.0, {"cat": "Parkweg\\Ausbau"}),
                          (3, "giro", date(2025, 5, 4), -900.0, {"cat": "Parkweg\\Reparatur"})], {"real_estate": [other]})
            self.assertAddsUp(data)
            self.assertEqual(rows(data["Privat"], "investing")["Parkweg / Ausbau"]["account"], "haus")
            self.assertEqual(round(sum(rows(data["Privat"])["Parkweg · Kosten"]["amounts"].values()), 2), -900.0)
            # your choice keeps it a cost
            data = build(txs, {"real_estate": [im], "cashflow": {"positions": {"Vermietung / Parkweg / Modernisierung": "property_costs"}}})
            self.assertEqual(round(sum(rows(data["Privat"])["Parkweg · Kosten"]["amounts"].values()), 2), -32000.0)
        # the property's actual costs of the year and the tax overview leave it out, as the purchase
        txs = [(1, "kk", date(2026, 1, 3), -40000.0, {"cat": "Vermietung\\Parkweg\\Modernisierung"}),
               (2, "kk", date(2026, 2, 3), -800.0, {"cat": "Vermietung\\Parkweg\\Hausgeld"}), (3, "kk", date(2026, 2, 5), 1500.0, {"cat": "Vermietung\\Parkweg\\Miete"})]
        led = make_ledger(txs)
        roles = {k: v[2] for k, v in ACCOUNTS.items()}
        im = {"id": "i1", "name": "Parkweg", "area": "g-Muster GbR", "category": "Vermietung\\Parkweg",
              "calcs": [{"id": "k", "active": True, "inputs": {"name": "Parkweg", "purchase_price": 100000, "transfer_date": "2026-01-01", "rent": {"net_rent_month": 1500}}}]}
        config = core.merged_config({"balance": {"roles": roles}, "real_estate": [im], "companies": [{"area": "Muster GbR"}]})
        year = core.immo_soll_ist(led, config, im, core.immo_results(config, TODAY)["i1"], roles, TODAY)[0]
        self.assertEqual((year["rent_actual"], year["costs_actual"]), (1500.0, -800.0))
        import tax
        kinds = [dict(e["years"]["2026"]["properties_list"]["Parkweg"]["kinds"]) for e in tax.build_tax(led, config, TODAY)["entities"]
                 if "Parkweg" in e["years"].get("2026", {}).get("properties_list", {})]
        self.assertEqual(kinds, [{"Hausgeld": -800.0, "Miete": 1500.0}])

    def test_random_forms_and_choices(self):
        """Random months of bookings in areas of random legal forms with random choices of yours: every month adds up, every
        income and expense row of an area is a position its form can have (Kontor's estimates for bookings without a category
        too), and your choice counts exactly where it fits."""
        cats = ("Gehalt", "Personal", "Personal\\Hausmeister", "Lebensmittel", "Wareneinkauf", "Umsatzerlöse", "Betriebskosten", "Spenden",
                "Urlaub", "Arzt", "Software", "Vermietung\\Parkweg\\Miete", "Vermietung\\Parkweg\\Modernisierung", "Vermietung\\Parkweg\\Reparatur",
                "Wohnen\\Umbau", "Wohnen\\Renovierung", "Steuern\\Einkommensteuer", "Irgendwas", "Geschenke")
        keys = [k for k, _, _ in report.POSITIONS] + ["transfer"]
        forms = report.FORMS + (None,)
        for seed in F.fuzz_seeds("Positionen je Rechtsform"):
            rnd = random.Random(seed)
            form = forms[seed % len(forms)]
            txs, day = [], date(2025, 1, 1)
            for i in range(rnd.randrange(1, 40)):
                day += timedelta(days=rnd.randrange(0, 25))
                if day > TODAY:
                    break
                bare = rnd.random() < 0.25                   # without a category: Kontor's estimate by its words, fitting the form as well
                txs.append((i + 1, rnd.choice(["kk", "giro", "kind"]), day, round(rnd.choice([1, -1]) * rnd.choice([0.01, 12.34, 500, 1999.99, 25000]), 2),
                            {"cat": "" if bare else rnd.choice(cats), "name": rnd.choice(["Mieter", "Lieferant", "x", "Arbeitgeber AG", "REWE", "SumUp", "Finanzamt"]),
                             "purpose": rnd.choice(["", "Kartenumsatz", "Lohn 02/2026", "Miete", "LSt 03/2026", "Netflix"]) if bare else ""}))
            chosen = {c.replace("\\", " / "): rnd.choice(keys) for c in rnd.sample(cats, rnd.randrange(0, 5))}
            with self.subTest(seed=seed), F.case(seed):
                cfg = core.merged_config({"areas": LegalForms.areas(form), "cashflow": {"positions": chosen}})
                data = datasets(make_ledger(txs), cfg)
                self.assertAddsUp(data, allow=("ue_ignoriert", "ue_unterwegs"))          # (what you chose to leave out names itself)
                for b in cfg["areas"]:
                    f, company = report.area_form(b), b.get("kind") == "company"
                    for s in ("income", "expenses"):
                        for z in rows(data[b["name"]], s).values():
                            key = (z.get("lbl") or [""])[0]
                            if key.startswith("pos_") and any(z["amounts"].values()):
                                pos = key[4:].removesuffix("_g")
                                self.assertTrue(report.fits(pos, f, company), (b["name"], f, pos))
                    for c in cats:
                        path = c.replace("\\", " / ")
                        pos, yours = report.position_of(path, cfg, {}, company, f)
                        parts = path.split(" / ")
                        near = next((chosen[" / ".join(parts[:i])] for i in range(1, len(parts) + 1) if " / ".join(parts[:i]) in chosen), None)      # (a group's holds for all in it)
                        self.assertTrue(report.fits(pos, f, company), (path, f, pos))
                        if near and report.fits(near, f, company):
                            self.assertEqual((pos, yours), (near, True), (path, f))
                        else:
                            self.assertFalse(yours, (path, f, near))
                        # Kontor's reading of a category's words is kept (asked for every category of every area at each
                        # report): what is kept is what it reads anew, however it is asked
                        for income in (True, False):
                            for inp in (False, True):
                                fresh = report.recognised_position.__wrapped__(path, income, company, f or "", inp)
                                self.assertEqual(report.recognised_position(path, income, company, f or "", inp), fresh, (path, f))
                                self.assertEqual(report.recognised_position(path, income, company=company, form=f or "", in_property=inp), fresh)


class TurnOfYear(unittest.TestCase):
    """The turn of the year (§ 11 EStG, the user, 2026-12-18): a payment counts in the year it is paid (booking date) -- except a
    recurring one paid and due within 22.12.-10.01. that belongs to the other year. Kontor proposes; the year changes only by your
    choice (for one payment, or "auch künftig" for its series at that turn). Only the private area and partnerships."""
    AREAS = staticmethod(lambda form="asset_partnership": [
        {"id": "p", "name": "Privat", "kind": "private", "form": "private", "main_area": True, "accounts": ["Privat"]},
        {"id": "m", "name": "Muster GbR", "kind": "company", "form": form, "accounts": ["Muster GbR"]},
        {"id": "k", "name": "Kinder", "kind": "private", "accounts": ["Kinder"]}])
    TODAY = date(2027, 3, 20)

    @staticmethod
    def rent(first=1, early=True, iban="DE98", purpose="Miete"):
        """A tenant paying 900 € each month on the 2nd -- January's early on 30.12. (early) or on time."""
        out = [(i, "kk", date(2026, m, 2), 900.0, {"cat": "Vermietung\\Parkweg\\Miete", "name": "Mieter", "iban": iban, "purpose": purpose})
               for i, m in enumerate(range(1, 13), first)]
        out.append((first + 12, "kk", date(2026, 12, 30) if early else date(2027, 1, 2), 900.0,
                     {"cat": "Vermietung\\Parkweg\\Miete", "name": "Mieter", "iban": iban, "purpose": purpose}))
        out += [(first + 13 + i, "kk", date(2027, m, 2), 900.0, {"cat": "Vermietung\\Parkweg\\Miete", "name": "Mieter", "iban": iban, "purpose": purpose})
                for i, m in enumerate((2, 3))]
        return out

    def tax(self, txs, form="asset_partnership", st=None):
        import tax
        cfg = core.merged_config({"balance": {"roles": {k: v[2] for k, v in ACCOUNTS.items()}}, "areas": self.AREAS(form)})
        cfg["tax"].update(st or {})
        cfg = core._shape(cfg)
        return {e["name"]: e for e in tax.build_tax(make_ledger(txs), cfg, self.TODAY)["entities"]}

    def test_payments_that_count_for_the_receipts(self):
        """Per year the payments that count in the tax (tx_ids: whose receipts the tax page looks at for an invoice date) --
        privately only what belongs to a tax position (not groceries, not without a category), in a partnership every one; a
        payment moved to the next year by your choice there."""
        txs = self.rent() + [(40, "giro", date(2026, 5, 3), -80.0, {"cat": "Lebensmittel", "name": "Markt"}),
                             (41, "giro", date(2026, 6, 3), -50.0, {"cat": "Spenden", "name": "Verein"}),
                             (42, "giro", date(2026, 7, 3), -30.0, {"cat": "", "name": "Unbekannt"}),
                             (43, "giro", date(2026, 8, 3), -900.0, {"cat": "Versicherungen\\Berufsunfähigkeit", "name": "Versicherer"}),
                             (44, "kk", date(2026, 9, 3), -12.0, {"cat": "", "name": "Bank"})]
        ents = self.tax(txs, st={"year_of": {"13": 2027}})
        priv, gbr = ents["Privat"]["years"], ents["Muster GbR"]["years"]
        self.assertEqual(priv["2026"]["tx_ids"], [41, 43])
        self.assertEqual(gbr["2026"]["tx_ids"], list(range(1, 13)) + [44])           # the rent of 30.12. counts in 2027 by your choice
        self.assertEqual(gbr["2027"]["tx_ids"], [13, 14, 15])
        # a position of yours named as the page names it in German: counts nowhere, in either language
        import i18n
        for lang in ("de", "en"):
            i18n.set_lang(lang)
            try:
                ents = self.tax(txs, st={"positions": {"Spenden": "nicht abziehbar (privat)"}})
            finally:
                i18n.set_lang("de")
            self.assertEqual(ents["Privat"]["years"]["2026"]["tx_ids"], [43], lang)

    def test_january_rent_paid_in_december(self):
        txs = self.rent()
        g = self.tax(txs)["Muster GbR"]
        [r] = g["turn"]
        self.assertEqual((r["id"], r["date"], r["proposed"], r["reason"], r["year"], r["side"]), (13, "2026-12-30", True, "double", None, "dec"))
        # a proposal alone moves nothing: 13 rents in 2026, two in 2027
        self.assertEqual((g["years"]["2026"]["sum_income"], g["years"]["2027"]["sum_income"]), (11700.0, 1800.0))
        g = self.tax(txs, st={"year_of": {"13": 2027}})["Muster GbR"]
        self.assertEqual((g["years"]["2026"]["sum_income"], g["years"]["2027"]["sum_income"]), (10800.0, 2700.0))
        self.assertEqual(g["years"]["2027"]["properties_list"]["Parkweg"]["kinds"], {"Miete": 2700.0})
        self.assertEqual((g["turn"][0]["year"], g["turn"][0]["by"]), (2027, "tx"))
        # back to the year it was paid: a choice too (no longer open)
        g = self.tax(txs, st={"year_of": {"13": 2026}})["Muster GbR"]
        self.assertEqual((g["turn"][0]["year"], g["years"]["2026"]["sum_income"]), (2026, 11700.0))
        # a year that is neither the one paid in nor the one next to it at that turn: no choice (it counts where it was paid)
        for bad in (2025, 2028, True, "2027", 2027.0):
            g = self.tax(txs, st={"year_of": {"13": bad}})["Muster GbR"]
            self.assertEqual((g["turn"][0]["year"], g["years"]["2026"]["sum_income"]), (None, 11700.0), bad)

    def test_rent_paid_on_time_or_late_is_no_case(self):
        # January's on 02.01.: no case; December's paid late in January (due early December, not within the ten days): no case
        self.assertEqual(self.tax(self.rent(early=False))["Muster GbR"]["turn"], [])
        txs = [e for e in self.rent(early=False) if e[2] != date(2026, 12, 2)]
        txs.append((99, "kk", date(2027, 1, 5), 900.0, {"cat": "Vermietung\\Parkweg\\Miete", "name": "Mieter", "iban": "DE98", "purpose": "Miete Dezember"}))
        self.assertEqual(self.tax(txs)["Muster GbR"]["turn"], [])
        # December's paid late on 28.12. with January's on time: no case either
        txs = [e for e in self.rent(early=False) if e[2] != date(2026, 12, 2)]
        txs.append((99, "kk", date(2026, 12, 28), 900.0, {"cat": "Vermietung\\Parkweg\\Miete", "name": "Mieter", "iban": "DE98"}))
        self.assertEqual(self.tax(txs)["Muster GbR"]["turn"], [])
        # one payment alone (a repair on 28.12.) recurs not: no case
        self.assertEqual(self.tax([(1, "kk", date(2026, 12, 28), -500.0, {"cat": "Vermietung\\Parkweg\\Reparatur", "name": "Maler"}),
                                   (2, "kk", date(2026, 11, 27), -300.0, {"cat": "Vermietung\\Parkweg\\Reparatur", "name": "Maler"})])["Muster GbR"]["turn"], [])

    def test_mietzins_is_rent_not_interest(self):
        for word in ("Mietzins", "Mietzinseinnahmen", "Mietzinszahlungen", "Pachtzinsertrag"):
            self.assertEqual(__import__("report")._RENT_ZINS.sub(r"\1e", word.lower())[:5], word.lower()[:4] + "e" if word[0] == "M" else "pacht", word)
        [r] = self.tax(self.rent(purpose="Mietzins"))["Muster GbR"]["turn"]
        self.assertEqual((r["id"], r["proposed"], r["reason"], r["side"]), (13, True, "double", "dec"))
        self.assertEqual([__import__("vat").proposed_rate(p) for p in ("Vermietung / Parkweg / Mietzins", "Pachtzinsen", "Zinsen", "Darlehen / Mietzinsen Zinsen")][:3], ["19", "19", "none"])

    def test_a_vat_payment_with_the_extension_is_novembers(self):
        """Due by 10 January is December's return -- with the permanent extension November's, December's only in February."""
        import tax
        day, others = date(2027, 1, 8), [date(2026, m, 9) for m in range(8, 13)]
        ask = lambda month, extended: tax.turn_suggestion(day, True, others, [(2026, month)], extended)
        self.assertEqual((ask(12, False), ask(11, False)), ((2026, "text", "2026-12"), None))
        self.assertEqual((ask(12, True), ask(11, True)), (None, (2026, "text", "2026-11")))

    def test_an_afa_that_is_no_number_counts_as_none(self):
        import tax
        cfg = core._shape(core.merged_config({"balance": {"roles": {k: v[2] for k, v in ACCOUNTS.items()}}, "areas": self.AREAS()}))
        cfg["tax"]["depreciation"] = {"Parkweg": {"2026": "viel"}}
        e = next(e for e in tax.build_tax(make_ledger(self.rent()), cfg, self.TODAY)["entities"] if e["name"] == "Muster GbR")
        self.assertEqual(e["years"]["2026"]["properties_list"]["Parkweg"]["depreciation"], 0.0)

    def test_two_loans_of_one_name_each_to_its_property(self):
        """Two accounts called alike, each the loan of another property: each one's interest goes to its own, not both to the first."""
        import tax
        one, two = "11111111-0000-4000-8000-000000000001", "22222222-0000-4000-8000-000000000002"
        with mock.patch.dict(ACCOUNTS, {k: ("Darlehen", "Muster GbR", "liabilities", None, "offline") for k in (one, two)}):
            led = make_ledger([(1, one, date(2026, 3, 31), -300.0, {"purpose": "Zinsen"}), (2, two, date(2026, 3, 31), -50.0, {"purpose": "Zinsen"}),
                               (3, "kk", date(2026, 3, 2), 900.0, {"cat": "Vermietung\\Parkweg\\Miete"}), (4, "kk", date(2026, 3, 2), 800.0, {"cat": "Vermietung\\Hofgasse\\Miete"})])
            cfg = core.merged_config({"balance": {"roles": {k: v[2] for k, v in ACCOUNTS.items()}}, "areas": self.AREAS()})
        cfg["tax"]["property_loans"] = {one + " | Darlehen": "Parkweg", two + " | Darlehen": "Hofgasse"}
        e = next(e for e in tax.build_tax(led, core._shape(cfg), self.TODAY)["entities"] if e["name"] == "Muster GbR")
        self.assertEqual({k: v["loan_interest"] for k, v in e["years"]["2026"]["properties_list"].items()}, {"Parkweg": -300.0, "Hofgasse": -50.0})

    def test_interest_paid_in_january(self):
        txs = [(i, "vd", d, -300.0, {"purpose": "Zinsen"}) for i, d in enumerate((date(2026, 3, 31), date(2026, 6, 30), date(2026, 9, 30), date(2027, 1, 4)), 1)]
        txs += [(9, "kk", date(2026, 3, 2), 900.0, {"cat": "Vermietung\\Parkweg\\Miete"})]
        g = self.tax(txs)["Muster GbR"]
        [r] = g["turn"]
        self.assertEqual((r["id"], r["side"], r["proposed"], r["reason"], r["loan"], r["category"]), (4, "jan", True, "arrears", "Verkäuferdarlehen", ""))
        g = self.tax(txs, st={"year_of": {"4": 2026}})["Muster GbR"]
        self.assertEqual((g["years"]["2026"]["debt_interest"], g["years"]["2027"]["debt_interest"]), ({"Verkäuferdarlehen": -1200.0}, {}))
        self.assertEqual(g["years"]["2026"]["properties_list"]["Parkweg"]["loan_interest"], -1200.0)
        # the interest for December paid in December: no case
        txs[2] = (3, "vd", date(2026, 12, 30), -300.0, {"purpose": "Zinsen"})
        txs[3] = (4, "vd", date(2027, 3, 31), -300.0, {"purpose": "Zinsen"})
        self.assertEqual(self.tax(txs)["Muster GbR"]["turn"], [])

    def test_text_names_the_month_and_a_rule_for_the_series(self):
        txs = [(m, "giro", date(2026, m, 1), -400.0, {"cat": "Krankenversicherung", "name": "Kasse", "purpose": "Beitrag %02d/2026" % m}) for m in range(1, 13)]
        txs += [(13, "giro", date(2026, 12, 28), -400.0, {"cat": "Krankenversicherung", "name": "Kasse", "purpose": "Beitrag 01/2027"})]
        txs += [(14 + i, "giro", date(2027, m, 1), -400.0, {"cat": "Krankenversicherung", "name": "Kasse", "purpose": "Beitrag %02d/2027" % m}) for i, m in enumerate((2, 3))]
        p = self.tax(txs)["Privat"]
        [r] = p["turn"]
        self.assertEqual((r["proposed"], r["reason"], r["period"]), (True, "text", "2027-01"))
        rule = [{"series": r["series"], "side": "dec", "move": True}]
        p = self.tax(txs, st={"year_rules": rule})["Privat"]
        self.assertEqual((p["turn"][0]["year"], p["turn"][0]["by"]), (2027, "rule"))
        self.assertEqual((p["years"]["2026"]["sum_expenses"], p["years"]["2027"]["sum_expenses"]), (-4800.0, -1200.0))
        # your choice for one payment comes before the rule
        p = self.tax(txs, st={"year_rules": rule, "year_of": {"13": 2026}})["Privat"]
        self.assertEqual((p["turn"][0]["year"], p["turn"][0]["by"], p["years"]["2026"]["sum_expenses"]), (2026, "tx", -5200.0))
        # a rule to keep: listed as chosen, counts where paid
        p = self.tax(txs, st={"year_rules": [dict(rule[0], move=False)]})["Privat"]
        self.assertEqual((p["turn"][0]["year"], p["turn"][0]["by"], p["years"]["2026"]["sum_expenses"]), (2026, "rule", -5200.0))
        # the text names December: no case (paid for its own year), even as the second payment of December
        txs[12] = (13, "giro", date(2026, 12, 28), -400.0, {"cat": "Krankenversicherung", "name": "Kasse", "purpose": "Nachzahlung Dezember"})
        self.assertEqual(self.tax(txs)["Privat"]["turn"], [])
        # February named on 28.12.: paid well ahead, due in February (not within the ten days): no case
        txs[12] = (13, "giro", date(2026, 12, 28), -400.0, {"cat": "Krankenversicherung", "name": "Kasse", "purpose": "Beitrag Februar 2027"})
        self.assertEqual(self.tax(txs)["Privat"]["turn"], [])

    def test_no_case_for_wages_capital_donations_and_companies(self):
        for cat in ("Gehalt", "Dividenden", "Spenden", "Kirchensteuer", "Lebensmittel", "Irgendwas"):
            txs = [(m, "giro", date(2026, m, 28), 100.0 if cat in ("Gehalt", "Dividenden") else -100.0, {"cat": cat, "name": "A"}) for m in range(1, 13)]
            self.assertEqual(self.tax(txs)["Privat"]["turn"], [], cat)
        for cat in ("Entnahmen", "Einlage Gesellschafter", "Einkommensteuer"):
            txs = [(m, "kk", date(2026, m, 28), -100.0, {"cat": cat, "name": "A"}) for m in range(1, 13)]
            self.assertEqual(self.tax(txs)["Muster GbR"]["turn"], [], cat)
        # a corporation keeps books: no turn of the year, and a choice from before counts nothing
        for form in ("corporation", "nonprofit", None):
            g = self.tax(self.rent(), form=form, st={"year_of": {"13": 2027}})["Muster GbR"]
            self.assertNotIn("turn", g, form)
            self.assertEqual(g["years"]["2026"]["sum_income"], 11700.0, form)
        g = self.tax(self.rent(), form="trading_partnership")["Muster GbR"]
        self.assertEqual([r["id"] for r in g["turn"]], [13])

    def test_months_named_in_a_text(self):
        import tax
        d, j = date(2026, 12, 28), date(2027, 1, 4)
        for text, day, want in (("Miete Januar", d, [(2027, 1)]), ("Miete Jan. 2027", d, [(2027, 1)]), ("Beitrag 01/2027", d, [(2027, 1)]),
                                ("Beitrag 1.2027", d, [(2027, 1)]), ("Abschlag 2027-01", d, [(2027, 1)]), ("Zinsen Q4 2026", j, [(2026, 10), (2026, 11), (2026, 12)]),
                                ("Zinsen 4. Quartal", j, [(2026, 10), (2026, 11), (2026, 12)]), ("Miete Dezember", j, [(2026, 12)]),
                                ("Rechnung vom 31.12.2026", j, []), ("Kd-Nr 12345 01.2026.7", d, []), ("Rechnung 2027-01-05", j, []),
                                ("Mainz Maibaum", d, []), ("Jahresbeitrag 2027", d, []), ("Miete Januar 2015", d, []), ("", d, []),
                                ("Miete 11/2026,12/2026", d, [(2026, 11), (2026, 12)]), ("11.2026,12.2026,1.2027", d, [(2026, 11), (2026, 12), (2027, 1)]),
                                ("2026-11,2026-12", d, [(2026, 11), (2026, 12)]), ("12/2026,50", d, []), ("Rechnung vom 1.12.2026,12.12.2026", d, [])):
            self.assertEqual(tax.period_refs(text, day), want, text)
        for day, side in ((date(2026, 12, 21), ""), (date(2026, 12, 22), "dec"), (date(2026, 12, 31), "dec"), (date(2027, 1, 10), "jan"),
                          (date(2027, 1, 11), ""), (date(2026, 6, 30), "")):
            self.assertEqual(tax.turn_side(day), side, day)

    def test_kept_from_packages_and_checked(self):
        cfg = core.merged_config({"tax": {"year_of": {"13": 2027, "14": "x", "15": True, "16": 1800}, "year_rules": [
            {"series": "cat:A|B|+", "side": "dec", "move": True}, {"series": "cat:A", "side": "feb", "move": True}, {"series": 3, "side": "jan", "move": False},
            {"series": "cat:A", "side": "jan", "move": "yes"}, "junk"]}})
        st = core._shape(cfg)["tax"]
        self.assertEqual((st["year_of"], st["year_rules"]), ({"13": 2027}, [{"series": "cat:A|B|+", "side": "dec", "move": True}]))
        for junk in ("x", 3, None, ["a"]):
            st = core._shape(core.merged_config({"tax": {"year_of": junk, "year_rules": junk}}))["tax"]
            self.assertEqual((st["year_of"], st["year_rules"]), ({}, []), junk)
        pkg = core.export_package(core.merged_config({"tax": {"year_of": {"13": 2027}, "year_rules": [{"series": "cat:A|DE98|+", "side": "dec", "move": True}]}}))
        self.assertNotIn("year_of", pkg["config"]["tax"])
        self.assertNotIn("year_rules", pkg["config"]["tax"])

    def test_random_turn_of_year(self):
        """Random series of rent, Hausgeld, interest and premiums around two turns of the year, with random choices and rules:
        every payment counts in exactly one year -- the one paid in, or the one next to it at its turn, and only by your
        choice --, the years add up to all payments, and every open row carries Kontor's proposal."""
        import tax
        kinds = [("kk", "Vermietung\\Parkweg\\Miete", 900.0), ("kk", "Vermietung\\Parkweg\\Hausgeld", -250.0), ("vd", "", -310.55),
                 ("giro", "Krankenversicherung", -401.17), ("giro", "Spenden", -20.0), ("kk", "Vermietung\\Parkweg\\Grundsteuer", -77.0)]
        for seed in F.fuzz_seeds("Jahreswechsel"):
            rnd = random.Random(seed)
            txs, n = [], 0
            for acc, cat, amount in rnd.sample(kinds, rnd.randrange(1, len(kinds) + 1)):
                step = rnd.choice([1, 1, 3, 12])
                day0 = rnd.choice([1, 2, 3, 15, 25, 28, 30])
                for k in range(0, 36, step):
                    y, m = 2025 + k // 12, k % 12 + 1
                    day = date(y, m, min(day0, 28 if m == 2 else 30)) + timedelta(days=rnd.choice([0, 0, 0, -3, 2, rnd.randrange(-12, 12)]))
                    if rnd.random() < 0.1:
                        continue
                    n += 1
                    purpose = rnd.choice(["", "", "Zinsen" if acc == "vd" else "Miete", "Beitrag %02d/%d" % (m, y), MONATE_DE[m - 1], "Q%d %d" % ((m - 1) // 3 + 1, y)])
                    txs.append((n, acc, day, round(amount * rnd.choice([1, 1, 1.02]), 2), {"cat": cat, "name": rnd.choice(["A", "A", "B"]), "purpose": purpose}))
            base = self.tax(txs, form=rnd.choice(["asset_partnership", "trading_partnership", "corporation"]))
            rows = [r for e in base.values() for r in e.get("turn", [])]
            st = {"year_of": {}, "year_rules": []}
            for r in rows:
                c = rnd.random()
                if c < 0.3:
                    paid = int(r["date"][:4])
                    st["year_of"][str(r["id"])] = rnd.choice([paid, paid + (1 if r["side"] == "dec" else -1), paid + 5])
                elif c < 0.45:
                    st["year_rules"].append({"series": r["series"], "side": r["side"], "move": rnd.random() < 0.5})
            form = rnd.choice(["asset_partnership", "trading_partnership", "corporation"])
            with self.subTest(seed=seed), F.case(seed):
                for st_ in ({}, st):
                    ents = self.tax(txs, form=form, st=st_)
                    by_id = {e[0]: e for e in txs}
                    for name, e in ents.items():
                        for r in e.get("turn", []):
                            day = date.fromisoformat(r["date"])
                            self.assertEqual(tax.turn_side(day), r["side"], r)
                            other = day.year + (1 if r["side"] == "dec" else -1)
                            if r["year"] is None:
                                self.assertTrue(r["proposed"], r)
                                self.assertEqual(r["by"], "")
                            else:
                                self.assertIn(r["year"], (day.year, other), r)
                                self.assertIn(r["by"], ("tx", "rule"))
                                if r["by"] == "tx":
                                    self.assertEqual(st_["year_of"][str(r["id"])], r["year"])
                            self.assertEqual(by_id[r["id"]][3], r["amount"])
                            self.assertNotIn("Spenden", r["category"])
                        if e["kind"] not in tax.TURN_FORMS:
                            self.assertNotIn("turn", e)
                    # every payment counts once: the years together hold all payments of each area, whatever was chosen
                    for name, e in ents.items():
                        acc_keys = {k for k, v in ACCOUNTS.items() if v[1] == name}
                        cats = [x for x in txs if x[1] in acc_keys and x[4]["cat"]]
                        total = round(sum(x[3] for x in cats), 2)
                        got = round(sum(c["amount"] for y in e["years"].values() for c in y["categories"]), 2)
                        self.assertAlmostEqual(got, total, 2, name)
                        interest = round(sum(x[3] for x in txs if x[1] == "vd" and "zins" in x[4]["purpose"].lower()), 2)
                        if name == "Muster GbR":
                            self.assertAlmostEqual(round(sum(v for y in e["years"].values() for v in y["debt_interest"].values()), 2), interest, 2)
                        # a payment counts in another year than paid only by a choice listed in the turn
                        moved = {r["id"]: r["year"] for r in e.get("turn", []) if r["year"] is not None and r["year"] != int(r["date"][:4])}
                        for y, Y in e["years"].items():
                            want = round(sum(x[3] for x in cats if (moved.get(x[0]) or x[2].year) == int(y)), 2)
                            self.assertAlmostEqual(round(sum(c["amount"] for c in Y["categories"]), 2), want, 2, (name, y))
                        # the payments that count (their receipts: the tax page's list of invoices without a date), each in
                        # exactly one year -- the one it counts in
                        where = {i: int(y) for y, Y in e["years"].items() for i in Y["tx_ids"]}
                        self.assertEqual(sum(len(Y["tx_ids"]) for Y in e["years"].values()), len(where), name)
                        for x in cats:
                            self.assertEqual(where.get(x[0]), moved.get(x[0]) or x[2].year, (name, x[0]))


OLD_CHOICES = ("out:19", "out:7", "out:free", "in:19", "in:7", "none")      # (the choices before 3.18.29x: the fixed random cases)


class VatReturn(unittest.TestCase):
    """The VAT return (Umsatzsteuer-Voranmeldung, the user, 2026-12-18) of a partnership that opted for VAT: per month or quarter
    the figures by ELSTER's numbers -- sales at 19 % / 7 % net in whole euros (Kz 81/86), tax-free ones (Kz 48), the input tax by
    the invoice date (Kz 66), the payment due (Kz 83) --, the day it is due, and whether it is filed or changed since."""
    TODAY = date(2027, 3, 20)
    RENT, WATER, FLAT = "Vermietung\\Parkweg\\Miete", "Vermietung\\Parkweg\\Wasser", "Vermietung\\Wohnung\\Miete"
    REPAIR, FEE = "Vermietung\\Parkweg\\Reparatur", "Vermietung\\Parkweg\\Hausgeld"

    def cfg(self, st=None, mode="monthly", basis="soll", extension=False):
        cfg = core.merged_config({"balance": {"roles": {k: v[2] for k, v in ACCOUNTS.items()}}, "areas": TurnOfYear.AREAS()})
        cfg["tax"]["vat"] = {"m": {"mode": mode, "basis": basis, "extension": extension}}
        cfg["tax"].update(st or {})
        return core._shape(cfg)

    def rows(self, txs, cfg, currency=None):
        import tax
        led = make_ledger(txs, currency)
        area = next(b for b in core.bereiche_for(led, cfg) if b["id"] == "m")
        return tax.area_rows(led, cfg, area, report.account_roles(led, cfg))[0]

    def vat(self, txs, year=2026, st=None, invoices=None, filed=None, today=None, receipts=None, **kw):
        import vat
        cfg = self.cfg(st, **kw)
        sett = vat.settings(cfg, "m")
        rows = self.rows(txs, cfg)
        backed = None if receipts is None else vat.with_receipt([t for t, _, _ in rows], receipts)
        return vat.build_vat(rows, year, sett, cfg["tax"].get("vat_rates") or {}, invoices or {}, filed or {}, today or self.TODAY,
                             cfg["tax"].get("vat_of") or {}, backed=backed)

    @staticmethod
    def kz(**got):
        """Every number of a period: 0 where not given (a base in whole euros, the rest to the cent)."""
        import vat
        return {n: got.get("k" + n, 0 if n in vat.WHOLE else 0.0) for n in vat.KZ}

    @staticmethod
    def exact(**got):
        """The exact sums of a period: 0 where not given."""
        return {n: got.get("k" + n, 0.0) for n in ("81", "86", "48", "73", "50", "66", "37", "39")}

    def test_due_days_and_holidays(self):
        """Due on the 10th after the period (with the permanent extension a month later); a Saturday, Sunday or public holiday
        all over Germany moves it to the next working day -- Easter by the computus."""
        import vat
        for y, d in ((2024, date(2024, 3, 31)), (2025, date(2025, 4, 20)), (2026, date(2026, 4, 5)), (2027, date(2027, 3, 28)),
                     (2028, date(2028, 4, 16)), (2029, date(2029, 4, 1)), (2030, date(2030, 4, 21)), (2038, date(2038, 4, 25)), (2285, date(2285, 3, 22))):
            self.assertEqual(vat._easter(y), d, y)
        h = vat.holidays(2026)
        self.assertEqual(sorted(h), [date(2026, 1, 1), date(2026, 4, 3), date(2026, 4, 6), date(2026, 5, 1), date(2026, 5, 14), date(2026, 5, 25),
                                     date(2026, 10, 3), date(2026, 12, 25), date(2026, 12, 26)])
        for last, ext, want in ((date(2026, 1, 31), False, date(2026, 2, 10)), (date(2026, 1, 31), True, date(2026, 3, 10)),
                                (date(2026, 4, 30), False, date(2026, 5, 11)),          # 10.05.2026: a Sunday
                                (date(2026, 9, 30), False, date(2026, 10, 12)),         # a Saturday
                                (date(2026, 12, 31), False, date(2027, 1, 11)),         # a Sunday, in the next year
                                (date(2026, 11, 30), True, date(2027, 1, 11)),          # extension across the year
                                (date(2026, 12, 31), True, date(2027, 2, 10)),
                                (date(2029, 4, 30), False, date(2029, 5, 11)),          # 10.05.2029: Ascension Day
                                (date(2026, 3, 31), False, date(2026, 4, 10)), (date(2027, 3, 31), False, date(2027, 4, 12))):
            self.assertEqual(vat.due_day(last, ext), want, (last, ext))
        self.assertEqual([k for k, _, _ in vat.periods(2026, "quarterly")], ["2026-Q1", "2026-Q2", "2026-Q3", "2026-Q4"])
        self.assertEqual(vat.periods(2026, "quarterly")[3][1:], (date(2026, 10, 1), date(2026, 12, 31)))
        self.assertEqual([(k, a.day, b.day) for k, a, b in vat.periods(2028, "monthly")][1], ("2028-02", 1, 29))

    def test_figures_to_the_cent(self):
        """One month of a commercial rent at 19 %, water at 7 %, a flat let tax-free, a repair with input tax, Hausgeld and
        interest without any, one payment without a category: each in its number, net in whole euros, the tax ELSTER works out."""
        txs = [(1, "kk", date(2026, 1, 2), 1190.99, {"cat": self.RENT, "name": "Laden"}),
               (2, "kk", date(2026, 1, 2), 107.0, {"cat": self.WATER, "name": "Laden"}),
               (3, "kk", date(2026, 1, 3), 800.0, {"cat": self.FLAT, "name": "Mieter"}),
               (4, "kk", date(2026, 1, 20), -119.0, {"cat": self.REPAIR, "name": "Handwerker"}),
               (5, "kk", date(2026, 1, 21), -250.0, {"cat": self.FEE, "name": "Verwaltung"}),
               (6, "vd", date(2026, 1, 30), -310.55, {"purpose": "Zinsen"}),
               (7, "kk", date(2026, 1, 31), -12.0, {"name": "Unbekannt"}),
               (8, "giro", date(2026, 1, 5), 5000.0, {"cat": self.RENT, "name": "privat"})]        # another area: not here
        r = self.vat(txs, st={"vat_rates": {"Vermietung / Wohnung / Miete": "out:free"}}, invoices={4: ["2026-01-15"]})
        jan = r["periods"][0]
        self.assertEqual(jan["key"], "2026-01")
        self.assertEqual(jan["exact"], self.exact(k81=1000.83, k86=100.0, k48=800.0, k66=19.0))
        self.assertEqual(jan["kz"], self.kz(k81=1000, k86=100, k48=800, k66=19.0, k83=178.0))
        self.assertEqual(jan["tax"], {"81": 190.0, "86": 7.0})
        self.assertEqual((jan["no_date"], jan["uncategorized"]), (0, 1))
        self.assertEqual(sorted(x["id"] for x in jan["rows"]), [1, 2, 3, 4])
        for x in jan["rows"]:
            self.assertAlmostEqual(x["net"] + x["vat"], abs(x["amount"]), 2, x)
        self.assertEqual({x["id"]: (x["kz"], x["vat"]) for x in jan["rows"]}, {1: ("81", 190.16), 2: ("86", 7.0), 3: ("48", 0.0), 4: ("66", 19.0)})
        self.assertTrue(all(p["kz"] == self.kz() for p in r["periods"][1:]))
        # an account of the area in another currency: in no figure (named by the service: not_converted)
        import tax
        led = make_ledger(txs, {"kk": "CHF"})
        cfg = self.cfg()
        rows, fx = tax.area_rows(led, cfg, next(b for b in core.bereiche_for(led, cfg) if b["id"] == "m"), report.account_roles(led, cfg))
        self.assertEqual(([a.uuid for a in fx], [t.id for t, _, _ in rows]), (["kk"], [6]))
        # the rates: yours (the flat), Kontor's proposals (the rest; Hausgeld none, water 7 %) -- sales first
        rates = {c["path"]: (c["side"], c["rate"], c["proposed"]) for c in r["rates"]}
        self.assertEqual(rates, {"Vermietung / Parkweg / Miete": ("out", "19", True), "Vermietung / Parkweg / Wasser": ("out", "7", True),
                                 "Vermietung / Wohnung / Miete": ("out", "free", False), "Vermietung / Parkweg / Reparatur": ("in", "19", True),
                                 "Vermietung / Parkweg / Hausgeld": ("in", "none", True)})
        self.assertEqual([c["side"] for c in r["rates"]], ["out"] * 3 + ["in"] * 2)
        # a refund of rent lowers the sales; a credit note for a repair the input tax -- a month may come out a refund (Kz 83 < 0)
        r = self.vat(txs + [(9, "kk", date(2026, 2, 3), -595.0, {"cat": self.RENT}), (10, "kk", date(2026, 2, 4), -1190.0, {"cat": self.REPAIR})])
        feb = r["periods"][1]
        self.assertEqual((feb["kz"]["81"], feb["kz"]["66"], feb["kz"]["83"]), (-500, 190.0, -285.0))
        self.assertEqual(r["periods"][0]["no_date"], 1)        # the repair without an invoice date: by the day paid, counted

    def test_no_vat_in_what_an_authority_takes(self):
        """Purchase costs, "other costs" bear 19 % as proposed -- not what of them went to the tax office (land transfer tax), a court's
        cash office or the land registry; a choice of yours for the category or the payment stands. Nor any proposal for investment
        income (free, § 4 no. 8 UStG) or a property's price, bought or sold (the sale of a let one: no taxable supply, § 1 (1a) UStG)."""
        import vat
        buy, other = "Vermietung\\Parkweg\\Kauf/Verkauf\\Kaufnebenkosten", "Ausgaben\\Sonstige Ausgaben"
        paid = ((buy, "Finanzamt Musterstadt", "Grunderwerbsteuer", 0), (buy, "Max Muster", "GrESt Parkweg", 0), (buy, "Landesjustizkasse", "Grundbuch", 0),
                (buy, "Amtsgericht Musterstadt", "", 0), (buy, "Notariat Muster", "Beurkundung, Anzeige Grunderwerbsteuer", 19), (buy, "Makler Muster GmbH", "Courtage", 19),
                (other, "Bundeskasse", "Transparenzregister", 0), (other, "Muster GmbH", "Rechnung 4711", 19))
        txs = [(i, "kk", date(2026, 1, 10 + i), -119.0, {"cat": c, "name": who, "purpose": text}) for i, (c, who, text, _) in enumerate(paid, 1)]
        jan = self.vat(txs)["periods"][0]
        self.assertEqual({x["id"] for x in jan["rows"]}, {i for i, x in enumerate(paid, 1) if x[3]})
        self.assertEqual(jan["exact"], self.exact(k66=57.0))
        cfg = self.cfg()
        led = make_ledger(txs)
        for i, (c, who, text, rate) in enumerate(paid, 1):
            t = next(t for t in led.txs if t.id == i)
            self.assertEqual(vat.rate_in(cfg, "m", t, report.norm_cat(c), False), rate, (c, who, text))
        # yours for the category: every payment of it; for one payment: that one
        jan = self.vat(txs, st={"vat_rates": {report.norm_cat(other): "in:19"}, "vat_of": {"1": "in:7"}})["periods"][0]
        self.assertEqual({x["id"]: x["vat"] for x in jan["rows"]}, {1: 7.79, 5: 19.0, 6: 19.0, 7: 19.0, 8: 19.0})
        for path, brings, want in (("Einnahmen\\Kapitalerträge", True, "none"), ("Dividenden", True, "none"), ("Vermietung\\Parkweg\\Kauf/Verkauf\\Verkaufspreis", True, "none"),
                                   ("Vermietung\\Parkweg\\Verkauf", True, "none"), ("Vermietung\\Parkweg\\Kauf/Verkauf\\Verkaufskosten", False, "in:19"), ("Umsatzerlöse\\Verkauf", True, "out:19"),
                                   ("Vermietung\\Parkweg\\Nebenkostenabrechnung", False, "out:19"), ("Vermietung\\Parkweg\\Abrechnung NK u.ä.", False, "out:19")):
            self.assertEqual(vat.proposed_choice(report.norm_cat(path), brings), want, path)
        # a property's street says nothing: read are the levels below its category -- "Kauf" there is its purchase, wherever it lies
        for street in ("Kanalstraße 5", "Am Wasserturm", "Müllerstraße", "Gerichtsplatz", "Bankgasse", "Steuerberg", "Kaufpreisweg", "Verwalterhof"):
            for top in ("", "Vermietung\\", "Haus GbR\\"):
                chosen = vat.rates(dict(self.cfg(), real_estate=[{"id": "p1", "name": "Objekt", "area": "m", "category": top + street}]))
                for name, brings, want in (("Miete", True, "out:19"), ("Hausgeld", False, "in:none"), ("Reparatur", False, "in:19"), ("Wasser", False, "in:7"), ("Kauf", False, "in:none"),
                                           ("Verkauf", True, "out:none"), ("Kauf\\Notar", False, "in:19"), ("", True, "out:19")):
                    path = report.norm_cat(top + street + ("\\" + name if name else ""))
                    self.assertEqual(vat.choice_of(path, chosen, brings), (*want.split(":"), True), path)

    def test_input_tax_without_an_invoice(self):
        """§ 15 UStG: input tax with no invoice in Kontor is counted all the same and said -- an invoice without its date is one; a
        contract ("Unterlage") covers the payments of its amount to its payee from its own on, where there are several; money back,
        sales, tax-free costs and those without VAT need none."""
        more = lambda amount, day, iban="", name="Laden", cat=None: ("kk", day, amount, {"cat": cat or self.REPAIR, "iban": iban, "name": name})
        txs = [(1,) + more(-119.0, date(2026, 2, 5)), (2,) + more(-238.0, date(2026, 2, 6)), (3,) + more(-59.5, date(2026, 2, 7)),
               (4,) + more(-1190.0, date(2026, 1, 3), "DE11 22"), (5,) + more(-1190.0, date(2026, 2, 3), "DE1122"), (6,) + more(-1190.0, date(2026, 3, 3), "de1122", "Leasing"),
               (7,) + more(-1195.0, date(2026, 3, 4), "DE1122"), (8,) + more(-1190.0, date(2026, 3, 5), "DE99"), (9,) + more(119.0, date(2026, 3, 6)),
               (10,) + more(-70.0, date(2026, 3, 7), cat=self.FEE), (11,) + more(1190.0, date(2026, 3, 8), cat=self.RENT)]
        doc, inv = "document", "invoice"
        r = self.vat(txs, invoices={1: ["2026-02-01"], 3: [""]}, receipts=[(1, inv), (3, inv), (5, doc), (2, doc)])
        got = {p["key"]: (p["no_invoice"], [x["id"] for x in p["rows"] if x.get("no_invoice")]) for p in r["periods"][:3]}
        self.assertEqual(got, {"2026-01": ({"count": 1, "vat": 190.0}, [4]),                          # (before the contract)
                               "2026-02": ({"count": 1, "vat": 38.0}, [2]),                           # (a single one's document proves none)
                               "2026-03": ({"count": 2, "vat": 380.8}, [7, 8])})                      # (another amount, another payee)
        self.assertEqual(r["periods"][1]["no_date"], 3)                                               # (2, 3, 5: by the day paid)
        # the figures are the same whatever is there; not looked at: nothing said
        bare = self.vat(txs, invoices={1: ["2026-02-01"], 3: [""]})
        self.assertEqual([p["kz"] for p in bare["periods"]], [p["kz"] for p in r["periods"]])
        self.assertTrue(all(p["no_invoice"] == {"count": 0, "vat": 0} for p in bare["periods"]))
        # its own choice "no VAT": none in it, none missing
        r = self.vat(txs, st={"vat_of": {"8": "none", "7": "in:7"}}, receipts=[])
        self.assertEqual([x["id"] for x in r["periods"][2]["rows"] if x.get("no_invoice")], [6, 7])

    def test_input_tax_by_invoice_date(self):
        """The input tax counts in the month of the invoice date (several invoices: the latest), else the day paid -- then counted
        as without one; an invoice dated last year belongs to last year's return."""
        txs = [(1, "kk", date(2026, 2, 5), -119.0, {"cat": self.REPAIR}), (2, "kk", date(2026, 2, 6), -238.0, {"cat": self.REPAIR}),
               (3, "kk", date(2026, 2, 7), -59.5, {"cat": self.REPAIR}), (4, "kk", date(2026, 1, 8), -11.9, {"cat": self.REPAIR}),
               (5, "kk", date(2026, 3, 9), -23.8, {"cat": self.REPAIR})]
        inv = {1: ["2026-01-28"], 2: ["2026-01-02", "", "2026-02-01"], 3: [""], 4: ["2025-12-20"]}
        r = self.vat(txs, invoices=inv)
        by = {x["id"]: (x["day"], x["by"]) for p in r["periods"] for x in p["rows"]}
        self.assertEqual(by, {1: ("2026-01-28", "invoice"), 2: ("2026-02-01", "invoice"), 3: ("2026-02-07", "booking"), 5: ("2026-03-09", "booking")})
        self.assertEqual([(p["kz"]["66"], p["no_date"]) for p in r["periods"][:3]], [(19.0, 0), (47.5, 1), (3.8, 1)])
        last = self.vat(txs, year=2025, invoices=inv)
        self.assertEqual([(x["id"], x["vat"]) for x in last["periods"][11]["rows"]], [(4, 1.9)])
        self.assertEqual(last["periods"][11]["kz"]["83"], -1.9)

    def test_soll_and_ist(self):
        """Soll (the default): a sale counts in the month of the service its purpose names alone, one or two months before the day
        paid ("Miete Januar" paid 03.02.: January); paid in advance it counts in the month paid ("Miete Januar" paid 30.12.:
        December -- § 13 Abs. 1 Nr. 1 a S. 4 UStG). Two months named, one far off, the payer's name ("Jan Meier"): the month
        paid. Ist: always the month paid."""
        txs = [(1, "kk", date(2025, 12, 30), 1190.0, {"cat": self.RENT, "purpose": "Miete Januar"}),
               (2, "kk", date(2026, 2, 2), 1190.0, {"cat": self.RENT, "purpose": "Miete Januar Februar"}),
               (3, "kk", date(2026, 3, 2), 1190.0, {"cat": self.RENT, "purpose": "Miete Juli"}),
               (4, "kk", date(2026, 4, 1), 1190.0, {"cat": self.RENT, "purpose": "Miete 03/2026"}),
               (5, "kk", date(2026, 2, 3), 1190.0, {"cat": self.RENT, "purpose": "Miete Januar"}),
               (6, "kk", date(2026, 3, 2), 1190.0, {"cat": self.RENT, "name": "Jan Meier", "purpose": "Miete Laden"}),
               (7, "kk", date(2026, 10, 2), 1190.0, {"cat": self.RENT, "name": "August Schmidt", "purpose": "Miete"}),
               (8, "kk", date(2026, 5, 20), 1190.0, {"cat": self.RENT, "purpose": "Miete Februar"}),
               (9, "kk", date(2026, 1, 30), 1190.0, {"cat": self.RENT, "purpose": "Miete Februar"})]
        soll = {x["id"]: (x["day"], x["by"]) for p in self.vat(txs)["periods"] for x in p["rows"]}
        self.assertEqual(soll, {2: ("2026-02-02", "booking"), 3: ("2026-03-02", "booking"), 4: ("2026-03-01", "text"), 5: ("2026-01-01", "text"),
                                6: ("2026-03-02", "booking"), 7: ("2026-10-02", "booking"), 8: ("2026-05-20", "booking"), 9: ("2026-01-30", "booking")})
        ist = {x["id"]: (x["day"], x["by"]) for p in self.vat(txs, basis="ist")["periods"] for x in p["rows"]}
        self.assertEqual(ist, {i: (txs[i - 1][2].isoformat(), "booking") for i in range(2, 10)})
        for basis in ("soll", "ist"):                                   # (paid in advance: the month paid, either way)
            self.assertEqual([x["id"] for x in self.vat(txs, year=2025, basis=basis)["periods"][11]["rows"]], [1])

    def test_quarters_add_the_months(self):
        """A quarter holds its three months' payments: the exact sums add up, the whole euros are cut once."""
        txs = [(i, "kk", date(2026, m, 3), 1190.99, {"cat": self.RENT}) for i, m in enumerate(range(1, 13), 1)]
        txs += [(20 + m, "kk", date(2026, m, 15), -59.47, {"cat": self.REPAIR}) for m in range(1, 13)]
        mon, qu = self.vat(txs), self.vat(txs, mode="quarterly", extension=True)
        for q in range(4):
            months = mon["periods"][3 * q:3 * q + 3]
            for kz in ("81", "66"):
                self.assertAlmostEqual(qu["periods"][q]["exact"][kz], round(sum(p["exact"][kz] for p in months), 2), 2)
            self.assertEqual(qu["periods"][q]["kz"]["81"], 3002)            # 3 × 1000,83 = 3002,49 → 3002
            self.assertEqual(sum(p["kz"]["81"] for p in months), 3000)      # (each month cut on its own)
        self.assertEqual(qu["periods"][3]["due"], "2027-02-10")

    def test_state_and_filed(self):
        """Running until the period ends, open until it is due, then overdue; marked filed: filed while the figures stay, changed
        (with the numbers that moved) once they differ -- an invoice date entered later moves the input tax."""
        txs = [(1, "kk", date(2026, 1, 2), 1190.0, {"cat": self.RENT}), (2, "kk", date(2026, 2, 5), -119.0, {"cat": self.REPAIR})]
        st = lambda today, **kw: [p["state"] for p in self.vat(txs, today=today, **kw)["periods"][:3]]
        self.assertEqual(st(date(2026, 1, 31)), ["running", "running", "running"])
        self.assertEqual(st(date(2026, 2, 1)), ["open", "running", "running"])
        self.assertEqual(st(date(2026, 2, 10)), ["open", "running", "running"])
        self.assertEqual(st(date(2026, 2, 11)), ["overdue", "running", "running"])
        self.assertEqual(st(date(2026, 2, 11), extension=True), ["open", "running", "running"])
        jan = self.vat(txs)["periods"][0]
        filed = {"2026-01": {"at": "2026-02-09", "kz": dict(jan["kz"])}}
        now = self.vat(txs, filed=filed)["periods"][0]
        self.assertEqual((now["state"], now["filed_at"], now["changed"], now["filed"]), ("filed", "2026-02-09", [], jan["kz"]))
        moved = self.vat(txs, filed=filed, invoices={2: ["2026-01-30"]})["periods"]
        self.assertEqual((moved[0]["state"], moved[0]["changed"], moved[0]["kz"]["83"]), ("changed", ["66", "83"], 171.0))
        self.assertEqual(moved[1]["state"], "overdue")
        # before the area's first payment: nothing to file ("vor Beginn"), whatever the day; December with the extension monthly:
        # the special prepayment (Kz 39) is not deducted -- said
        self.assertEqual({p["state"] for p in self.vat(txs, year=2025)["periods"]}, {"before"})
        self.assertEqual({p["state"] for p in self.vat([], year=2026)["periods"]}, {"before"})
        self.assertEqual([p["key"] for p in self.vat(txs, extension=True)["periods"] if p["special"]], ["2026-12"])
        self.assertFalse(any(p["special"] for p in self.vat(txs)["periods"] + self.vat(txs, mode="quarterly", extension=True)["periods"]))
        # what you set as filed is kept as it was, junk in it dropped (config); a period that is not one is never read
        cfg = self.cfg({"vat_filed": {"m": {"2026-01": {"at": "2026-02-09T10:00", "kz": dict(jan["kz"], x=1)}, "2026-13": filed["2026-01"],
                                            "2026-02": {"kz": {"81": "1"}}, "2026-03": {"at": 5, "kz": dict(jan["kz"], **{"66": float("nan")})}},
                                      "n": "x", "o": {}}})
        self.assertEqual(cfg["tax"]["vat_filed"], {"m": {"2026-01": {"at": "2026-02-09", "kz": jan["kz"]}}})

    def test_purchase_with_option_13b(self):
        """A plot bought with the option (§ 9 Abs. 3, § 13b Abs. 2 Nr. 3 and Abs. 5 UStG): the buyer owes the tax -- what was paid is
        the base (Kz 73, whole euros), 19 % of it the tax owed (Kz 74) and deducted as input tax at once (Kz 67), so Kz 83 stays
        as the rest of the month makes it; in the month of the invoice date (the notarial contract), else the day paid. Chosen for
        its category or for one payment (also one without a category); a price reduction lowers it. To the cent, by hand."""
        PRICE = "Vermietung\\Parkweg\\Kaufpreis"
        txs = [(1, "kk", date(2026, 3, 15), -987654.99, {"cat": PRICE, "name": "Verkäufer"}),
               (2, "kk", date(2026, 3, 20), -48000.40, {"cat": PRICE, "name": "Verkäufer"}),
               (3, "kk", date(2026, 2, 1), 1190.0, {"cat": self.RENT}),
               (4, "kk", date(2026, 4, 2), -5000.50, {"name": "Notar Treuhand"}),
               (5, "kk", date(2026, 5, 6), 1000.0, {"cat": PRICE, "name": "Verkäufer"})]
        st = {"vat_rates": {"Vermietung / Parkweg / Kaufpreis": "in:13b"}, "vat_of": {"4": "in:13b"}}
        r = self.vat(txs, st=st, invoices={1: ["2026-02-20"]})
        feb, mar, apr, may = r["periods"][1:5]
        self.assertEqual(feb["kz"], self.kz(k81=1000, k73=987654, k74=187654.26, k67=187654.26, k83=190.0))     # 987654 × 19 %
        self.assertEqual(mar["kz"], self.kz(k73=48000, k74=9120.0, k67=9120.0))
        self.assertEqual(apr["kz"], self.kz(k73=5000, k74=950.0, k67=950.0))
        self.assertEqual((apr["uncategorized"], [x["mark"] for x in apr["rows"]]), (0, ["in:13b"]))
        self.assertEqual(may["kz"], self.kz(k73=-1000, k74=-190.0, k67=-190.0))
        one = {x["id"]: (x["day"], x["by"], x["kz"], x["net"], x["vat"]) for p in r["periods"] for x in p["rows"]}
        self.assertEqual(one[1], ("2026-02-20", "invoice", "73", 987654.99, 187654.45))
        self.assertEqual(one[2], ("2026-03-20", "booking", "73", 48000.4, 9120.08))
        self.assertEqual((feb["no_date"], mar["no_date"]), (0, 0))
        # without the choice the price bears no VAT (Kontor's proposal): in no number
        plain = self.vat(txs, invoices={1: ["2026-02-20"]})
        self.assertEqual(plain["periods"][2]["kz"], self.kz())
        self.assertEqual(plain["periods"][1]["kz"], self.kz(k81=1000, k83=190.0))

    def test_special_prepayment(self):
        """The special prepayment of the permanent extension (Kz 39): its payment -- by its category (Kontor proposes it by the
        name) or marked -- is deducted in the year's last return; one paid in December for the next year ("Sondervorauszahlung
        2027") in that one, one paid late in January for the year before in that one. The reminder in December only while none
        is marked."""
        SVZ, FA = "Steuern\\Umsatzsteuer\\Sondervorauszahlung", "Steuern\\Finanzamt"
        txs = [(1, "kk", date(2026, 2, 10), -1234.56, {"cat": SVZ, "name": "Finanzamt"}),
               (2, "kk", date(2026, 12, 28), -1500.0, {"cat": SVZ, "name": "Finanzamt", "purpose": "Sondervorauszahlung 2027"}),
               (3, "kk", date(2026, 3, 1), -100.0, {"cat": FA, "name": "Finanzamt"}),
               (4, "kk", date(2026, 1, 5), 1190.0, {"cat": self.RENT}),
               (5, "kk", date(2027, 1, 12), -700.0, {"cat": SVZ, "name": "Finanzamt", "purpose": "USt-Sondervorauszahlung 2026"})]
        r = self.vat(txs, st={"vat_of": {"3": "in:svz"}}, extension=True)
        dec = r["periods"][11]
        self.assertEqual(dec["kz"], self.kz(k39=2034.56, k83=-2034.56))
        self.assertEqual(sorted((x["id"], x["day"], x["by"], x["kz"], x["vat"]) for x in dec["rows"]),
                         [(1, "2026-12-31", "svz", "39", 1234.56), (3, "2026-12-31", "svz", "39", 100.0), (5, "2026-12-31", "svz", "39", 700.0)])
        self.assertFalse(any(p["special"] for p in r["periods"]))
        self.assertTrue(all(p["kz"]["39"] == 0 for p in r["periods"][:11]))
        nxt = self.vat(txs, year=2027, st={"vat_of": {"3": "in:svz"}}, extension=True)
        self.assertEqual(nxt["periods"][11]["kz"]["39"], 1500.0)
        self.assertEqual(self.vat(txs, year=2025, extension=True)["periods"][11]["special"], True)       # (none marked for 2025)
        self.assertEqual({c["path"]: (c["side"], c["rate"], c["proposed"]) for c in r["rates"]}["Steuern / Umsatzsteuer / Sondervorauszahlung"],
                         ("in", "svz", True))
        q4 = self.vat(txs, st={"vat_of": {"3": "in:svz"}}, mode="quarterly")["periods"][3]
        self.assertEqual(q4["kz"]["39"], 2034.56)
        # unmarked, the payment to the tax office bears no VAT
        self.assertEqual(self.vat(txs, extension=True)["periods"][11]["kz"]["39"], 1934.56)

    def test_corrections_17(self):
        """A correction under § 17 UStG (one payment marked): in the month it is paid (Abs. 1 S. 7), never in the month its purpose
        names nor that of an invoice; as uncollectible (Abs. 2 Nr. 1) also in Kz 50 (a sale) or Kz 37 (input tax) -- both already
        in the numbers above them, so Kz 83 is as without them --, only a reduction of a taxable sale or of input tax."""
        txs = [(1, "kk", date(2026, 1, 5), 1190.0, {"cat": self.RENT, "purpose": "Miete Januar"}),
               (2, "kk", date(2026, 2, 3), -119.0, {"cat": self.RENT, "purpose": "Erstattung Miete Januar"}),
               (3, "kk", date(2026, 3, 4), -1190.0, {"cat": self.RENT, "purpose": "Rücklastschrift Miete März"}),
               (4, "kk", date(2026, 1, 12), -595.0, {"cat": self.REPAIR}),
               (5, "kk", date(2026, 3, 10), 238.0, {"cat": self.REPAIR, "purpose": "Gutschrift"}),
               (6, "kk", date(2026, 3, 11), 119.0, {"cat": self.REPAIR, "purpose": "Gutschrift"})]
        inv = {4: ["2026-01-10"], 5: ["2026-01-15"], 6: ["2026-01-20"]}
        rent = {"Vermietung / Parkweg / Miete": "out:19"}
        plain = self.vat(txs, st={"vat_rates": rent}, invoices=inv)
        self.assertEqual([x["id"] for x in plain["periods"][0]["rows"]], [2, 1, 4, 5, 6])           # (unmarked: back in January)
        r = self.vat(txs, st={"vat_rates": rent, "vat_of": {"2": "17", "3": "17u", "5": "17u", "6": "17"}}, invoices=inv)
        jan, feb, mar = r["periods"][:3]
        self.assertEqual(jan["kz"], self.kz(k81=1000, k66=95.0, k83=95.0))
        self.assertEqual(feb["kz"], self.kz(k81=-100, k83=-19.0))
        self.assertEqual(mar["kz"], self.kz(k81=-1000, k50=1000, k66=-57.0, k37=38.0, k83=-133.0))
        self.assertEqual({x["id"]: (x["day"], x["by"], x.get("also")) for x in mar["rows"]},
                         {3: ("2026-03-04", "17", "50"), 5: ("2026-03-10", "17", "37"), 6: ("2026-03-11", "17", None)})
        self.assertEqual(mar["no_date"], 0)
        # a tax-free rent uncollectible: Kz 48 lowered, Kz 50 asks only for a taxable sale
        free = [(1, "kk", date(2026, 1, 5), 800.0, {"cat": self.RENT}), (2, "kk", date(2026, 2, 3), -800.0, {"cat": self.RENT, "purpose": "Rücklastschrift"})]
        f = self.vat(free, st={"vat_rates": {"Vermietung / Parkweg / Miete": "out:free"}, "vat_of": {"2": "17u"}})
        self.assertEqual(f["periods"][1]["kz"], self.kz(k48=-800))
        self.assertEqual([x.get("also") for x in f["periods"][1]["rows"]], [None])
        # paid after all (marked uncollectible, money in): Kz 81 up again, Kz 50 holds only a reduction; input tax the same
        late = [(1, "kk", date(2026, 4, 2), 1190.0, {"cat": self.RENT, "purpose": "Zahlung nach Mahnung"}),
                (2, "kk", date(2026, 4, 3), -119.0, {"cat": self.REPAIR, "purpose": "doch bezahlt"})]
        g = self.vat(late, st={"vat_rates": rent, "vat_of": {"1": "17u", "2": "17u"}})
        self.assertEqual(g["periods"][3]["kz"], self.kz(k81=1000, k66=19.0, k83=171.0))
        self.assertEqual([x.get("also") for x in g["periods"][3]["rows"]], [None, None])

    def test_marks_of_one_payment(self):
        """One payment's own VAT, in place of its category's: another rate or side, none, one without a category counted -- kept
        as Kontor reads it (junk dropped), never in a settings package, kept when one is read in."""
        txs = [(1, "kk", date(2026, 1, 5), 1070.0, {"cat": self.RENT}),
               (2, "kk", date(2026, 1, 6), -119.0, {"cat": self.REPAIR, "name": "Kleinunternehmer"}),
               (3, "kk", date(2026, 1, 7), -238.0, {"name": "ohne Kategorie"}),
               (4, "kk", date(2026, 1, 8), -50.0, {"name": "ohne Kategorie"})]
        r = self.vat(txs, st={"vat_of": {"1": "out:7", "2": "none", "3": "in:19", "4": "17"}})
        jan = r["periods"][0]
        self.assertEqual(jan["kz"], self.kz(k86=1000, k66=38.0, k83=32.0))
        self.assertEqual((jan["uncategorized"], sorted(x["id"] for x in jan["rows"])), (1, [1, 3]))
        cfg = self.cfg({"vat_of": {"1": "out:7", "2": "x", "abc": "17", "4": None, "5": "17u", "6": "in:13b", "7": "19"}})
        self.assertEqual(cfg["tax"]["vat_of"], {"1": "out:7", "5": "17u", "6": "in:13b"})
        self.assertEqual(self.cfg({"vat_of": ["1"]})["tax"]["vat_of"], {})
        mine = core.merged_config({"tax": {"vat_of": {"1": "17"}, "vat_rates": {"A": "in:13b"}}})
        pkg = core.export_package(mine)
        self.assertNotIn("vat_of", pkg["config"]["tax"])
        self.assertEqual(pkg["config"]["tax"]["vat_rates"], {"A": "in:13b"})
        other = dict(pkg, config=dict(pkg["config"], tax=dict(pkg["config"]["tax"], vat_of={"1": "none", "2": "17"})))
        for mode in ("replace", "merge"):
            self.assertEqual(core.import_package(mine, other, None, mode)[0]["tax"]["vat_of"], {"1": "17"}, mode)

    def test_a_form_read_in(self):
        """The form of a year Kontor holds none of, read from the ministry's PDF (vat_form): each number's line, whatever page it is
        on -- and refused, with the number named, where one is gone, stands twice or its row says something else; no form at all, a
        page missing, two years in one file. What was read is the year's own form; Kontor's goes before it; a later year without one
        follows it unchecked, an earlier one does not. Half a form or a wrong line is dropped from the settings."""
        import core
        import vat
        import vat_form
        from vat_sheet import ROWS, lines, sheet
        want = lambda rows=None, first=13: {k: lines(rows, first)[k] for k in vat.KZ}
        self.assertEqual(vat_form.read(sheet(2027)), {"year": 2027, "lines": {k: v[0] for k, v in vat.FORMS[2027]["lines"].items()}})
        self.assertEqual(vat_form.read(sheet(2031, first=15, per_page=16)), {"year": 2031, "lines": want(first=15)})
        at = lambda kz: next(i for i, r in enumerate(ROWS) if kz in r[1:])
        swap = lambda kz, row: [row if i == at(kz) else r for i, r in enumerate(ROWS)]
        cases = [("gone", sheet(2030, swap("50", (ROWS[at("50")][0], "", ""))), "kz", "50"), ("twice", sheet(2030, ROWS + [("Minderung der Bemessungsgrundlage", "50", "")]), "kz", "50"),
                 ("another rate", sheet(2030, swap("81", ("zum Steuersatz von 21 %", "81", ""))), "kz", "81"), ("17 is not 7", sheet(2030, swap("86", ("zum Steuersatz von 17 %", "86", ""))), "kz", "86"),
                 ("another meaning", sheet(2030, swap("37", ("Etwas ganz anderes", "", "37"))), "kz", "37"), ("no form", sheet(2030, code="%dUSt1H57%d"), "form", ""),
                 ("empty", {"pages": []}, "form", ""), ("nothing", None, "form", "")]
        less = sheet(2030); del less["pages"][2]
        cases.append(("a page missing", less, "lines", ""))
        both = sheet(2030); both["pages"] += sheet(2031)["pages"]
        cases.append(("two years", both, "form", ""))
        for name, doc, code, kz in cases:
            with self.subTest(name), self.assertRaises(vat_form.Unfit) as e:
                vat_form.read(doc)
            self.assertEqual((e.exception.code, e.exception.kz), (code, kz), name)
        y = max(vat.FORMS) + 1
        own = {str(y): want(first=16), str(y - 1): want(first=20)}
        got = vat.form(y, own)
        self.assertEqual((got["year"], got["checked"], {k: v["line"] for k, v in got["lines"].items()}), (y, True, want(first=16)))
        self.assertTrue(all(v["checked"] and v["name"] for v in got["lines"].values()))
        self.assertEqual(vat.form(y - 1, own), vat.form(y - 1))               # (Kontor's own goes before)
        after = vat.form(y + 2, own)
        self.assertEqual((after["year"], after["checked"], after["lines"]["81"]["line"]), (y, False, 16))
        self.assertEqual(vat.form(2020, own)["year"], y - 1)
        st = {"vat_forms": {**own, str(y + 1): {"81": 13}, str(y + 2): {**want(), "81": "13"}, str(y + 3): {**want(), "81": True}, "x": want()}}
        core._clean_vat(st)
        self.assertEqual(st["vat_forms"], {str(y): want(first=16)})
        for junk in (None, [], "x", {str(y): None}):
            self.assertEqual(vat.form(y, junk)["checked"], False)

    def test_random_forms_of_the_return(self):
        """The ministry's form in any shape: rows added and taken away, other pages, a little out of place -- every number on its line,
        or the file refused; never a wrong line."""
        import vat
        import vat_form
        from vat_sheet import ROWS, lines, sheet
        for seed in F.fuzz_seeds("Formular der Voranmeldung"):
            rnd = random.Random(seed)
            with self.subTest(seed=seed):
                rows = [r for r in ROWS if set(r[1:]) & set(vat.KZ) or rnd.random() < 0.85]
                for _ in range(rnd.randrange(6)):
                    rows.insert(rnd.randrange(len(rows) + 1), ("Neue Angabe nach § 27 Absatz %d UStG" % rnd.randrange(1, 60), rnd.choice(["", "12", "55", "88"]), ""))
                first, year = rnd.randrange(8, 20), rnd.randrange(2026, 2040)
                lost = rnd.choice(vat.KZ) if rnd.random() < 0.3 else ""
                if lost:
                    rows = [tuple("" if x == lost else x for x in r) for r in rows]
                n = rnd.randrange(14, 25)
                if 0 < (first - 1 + len(rows)) % n < 5:                   # (a last page of a few lines has no margin to read: refused, not guessed)
                    n = 26
                doc = sheet(year, rows, first, n, rnd.uniform(-4, 8), rnd.uniform(24, 28))
                if 0 < (first - 1 + len(rows)) % n < 5:                   # (whatever is lost besides: its lines come first)
                    with self.assertRaises(vat_form.Unfit):
                        vat_form.read(doc)
                elif lost:
                    with self.assertRaises(vat_form.Unfit) as e:
                        vat_form.read(doc)
                    self.assertEqual((e.exception.code, e.exception.kz), ("kz", lost))
                else:
                    self.assertEqual(vat_form.read(doc), {"year": year, "lines": {k: lines(rows, first)[k] for k in vat.KZ}})

    def test_filed_before_the_sign(self):
        """A return marked filed by a Kontor that showed Kz 50 and 37 with a minus is no changed one now that they are positive."""
        txs = [(1, "kk", date(2026, 3, 4), -1190.0, {"cat": self.RENT, "purpose": "Rücklastschrift"}), (2, "kk", date(2026, 3, 5), 119.0, {"cat": self.REPAIR, "purpose": "Insolvenz"})]
        st = {"vat_rates": {"Vermietung / Parkweg / Miete": "out:19", "Vermietung / Parkweg / Reparatur": "in:19"}, "vat_of": {"1": "17u", "2": "17u"}}
        now = self.vat(txs, st=st)["periods"][2]
        self.assertEqual((now["kz"]["81"], now["kz"]["50"], now["kz"]["66"], now["kz"]["37"]), (-1000, 1000, -19.0, 19.0))
        for sign in (1, -1):
            kz = {**now["kz"], "50": sign * 1000, "37": sign * 19.0}
            got = self.vat(txs, st=st, filed={"2026-03": {"at": "2026-04-08", "kz": kz}})["periods"][2]
            self.assertEqual((got["state"], got["changed"], got["filed"]["50"]), ("filed", [], 1000))

    def test_form_of_each_year(self):
        """The form of each year as data (vat.FORMS): every number Kontor fills with its line and name, checked against the official
        form; a line holds at most one number of a kind (two only for base and tax); the order is the form's from the top -- Kz 83
        below every number it is reckoned from, the lines on § 17 (contained in those above) below theirs; the lines ELSTER's
        Anleitung names as such; a line taken from another year (its Anleitung names none there) marked as such, each one, never
        a number of its own. A year without its own form: the newest, every line unchecked. The names of the year's form (2023:
        § 17 under "Sonstige Angaben"). The link goes to ELSTER only (in the browser)."""
        import vat
        from urllib.parse import urlparse
        self.assertTrue(vat.FORMS)
        newest = max(vat.FORMS)
        self.assertGreaterEqual(newest, 2026)
        for y, f in vat.FORMS.items():
            with self.subTest(year=y):
                self.assertIs(f.get("checked"), True)
                self.assertTrue(f.get("source"))
                self.assertEqual(set(f["lines"]), set(vat.KZ))
                for kz, (line, name) in f["lines"].items():
                    self.assertTrue(isinstance(line, int) and 1 <= line <= 120, (kz, line))
                    self.assertTrue(isinstance(name, str) and 3 <= len(name) <= 250 and name == name.strip(), (kz, name))
                by_line = {}
                for kz, (line, _) in f["lines"].items():
                    by_line.setdefault(line, []).append(kz)
                self.assertTrue(all(len(v) == 1 or sorted(v) == ["73", "74"] for v in by_line.values()), by_line)
                got = vat.form(y)
                self.assertEqual((got["year"], got["checked"]), (y, True))
                took = f.get("assumed") or {}
                if took:
                    self.assertIn(took["from"], vat.FORMS)
                    self.assertLess(took["from"], y)
                    self.assertTrue(set(took["kz"]) < set(vat.KZ))
                    self.assertTrue(all(f["lines"][k][0] == vat.FORMS[took["from"]]["lines"][k][0] for k in took["kz"]))       # (its line, as it was)
                self.assertEqual({k: (v["checked"], v.get("from")) for k, v in got["lines"].items()},
                                 {k: (k not in took.get("kz", ()), took["from"] if k in took.get("kz", ()) else None) for k in vat.KZ})
                at = {k: got["lines"][k]["line"] for k in got["order"]}
                self.assertLess(max(at[k] for k in ("81", "86", "73", "74", "66", "67", "39")), at["83"])
                self.assertLess(max(at["81"], at["86"], at["48"]), at["50"])
                self.assertLess(at["66"], at["37"])
                self.assertEqual(at["73"], at["74"])
                self.assertEqual([got["lines"][k]["line"] for k in got["order"]], sorted(line for line, _ in f["lines"].values()))
                self.assertEqual(sorted(got["order"]), sorted(vat.KZ))
        # the lines ELSTER's Anleitung of the year names in so many words (help_ustva_<year>): Kz 48, the input tax of Kz 66 and 67
        named = {2023: (22, 37, 40), 2024: (22, 37, 40), 2025: (23, 38, 41), 2026: (23, 38, 41), 2027: (23, 38, 41)}
        for y, lines in named.items():
            self.assertEqual(tuple(vat.FORMS[y]["lines"][k][0] for k in ("48", "66", "67")), lines, y)
        self.assertEqual({y: vat.FORMS[y]["lines"]["81"][0] for y in named}, {2023: 12, 2024: 12, 2025: 13, 2026: 13, 2027: 13})
        # 2026 and 2027 read off the ministry's form itself, every line: none is taken from another year any more
        for y in (2026, 2027):
            self.assertNotIn("assumed", vat.FORMS[y])
            self.assertIn("Vordruckmuster USt 1 A %d" % y, vat.FORMS[y]["source"])
            self.assertEqual({k: v[0] for k, v in vat.FORMS[y]["lines"].items()},
                             {"81": 13, "86": 14, "48": 23, "73": 31, "74": 31, "66": 38, "67": 41, "39": 49, "83": 50, "50": 51, "37": 52})
        self.assertEqual([vat.form(2023)["lines"][k]["name"].split(":")[0] for k in ("50", "37")], ["Sonstige Angaben"] * 2)
        self.assertEqual([vat.form(2024)["lines"][k]["name"].split(":")[0] for k in ("50", "37")], ["Ergänzende Angaben zu §\u00a017 UStG"] * 2)
        for y in (newest + 1, newest + 5, min(vat.FORMS) - 1):
            got = vat.form(y)
            self.assertEqual((got["year"], got["checked"]), (newest, False), y)
            self.assertEqual({k: (v["line"], v["name"]) for k, v in got["lines"].items()}, {k: (v["line"], v["name"]) for k, v in vat.form(newest)["lines"].items()})
            self.assertFalse(any(v["checked"] for v in got["lines"].values()), y)
        u = urlparse(vat.ELSTER_URL)
        self.assertEqual((u.scheme, u.hostname), ("https", "www.elster.de"))
        # the return names its form
        r = self.vat([(1, "kk", date(2026, 1, 5), 1190.0, {"cat": self.RENT})])
        self.assertEqual(r["form"], vat.form(2026))
        self.assertEqual(self.vat([], year=newest + 1)["form"]["checked"], False)

    def test_settings_and_proposals(self):
        """An area files a return only with a mode; Soll is the default basis; Kontor's proposal per category by its words --
        your choice wins, a choice it does not know is none."""
        import vat
        cfg = core._shape(core.merged_config({"tax": {"vat": {"a": {"mode": "monthly"}, "b": {"mode": "yearly"}, "c": "monthly",
                                                                "d": {"mode": "quarterly", "basis": "ist", "extension": "yes"}},
                                                        "vat_rates": {"X / Y": "in:7", "Z": "8", "W": None, "V": "7", "U": "in:free", "T": "none"}}}))
        self.assertEqual(cfg["tax"]["vat"], {"a": {"mode": "monthly", "basis": "soll", "extension": False},
                                             "d": {"mode": "quarterly", "basis": "ist", "extension": False}})
        self.assertEqual(cfg["tax"]["vat_rates"], {"X / Y": "in:7", "T": "none"})
        self.assertIsNone(vat.settings(cfg, "b"))
        self.assertIsNone(vat.settings({}, "a"))
        self.assertEqual(vat.settings(cfg, "d"), {"mode": "quarterly", "basis": "ist", "extension": False})
        for path, want in (("Vermietung / Parkweg / Miete", "19"), ("Zinsen", "none"), ("Steuerberatung", "19"), ("Grundsteuer", "none"),
                           ("Nebenkosten / Wasser", "7"), ("Nebenkosten / Abwasser", "none"), ("Mietkaution", "none"), ("Versicherung", "none"),
                           ("Hausgeld", "none"), ("Kontoführung", "none"), ("Reparatur", "19"), ("Entnahme Gesellschafter", "none"),
                           ("Notargebühr", "19"), ("Maklergebühr", "19"), ("Hausverwaltung", "19"), ("Kontoführungsgebühr", "none"),
                           ("Gerichtskosten", "none")):
            self.assertEqual(vat.proposed_rate(path), want, path)
        self.assertEqual(vat.choice_of("Zinsen", {"Zinsen": "in:19"}, True), ("in", "19", False))
        self.assertEqual(vat.choice_of("Zinsen", {"Zinsen": "20"}, True), ("out", "none", True))
        self.assertEqual(vat.choice_of("Laden / Miete", {}, True), ("out", "19", True))
        self.assertEqual(vat.choice_of("Laden / Strom", {}, False), ("in", "19", True))
        self.assertEqual(vat.choice_of("Laden / Strom", {"Laden / Strom": "out:7"}, False), ("out", "7", False))
        self.assertEqual(vat.proposed_choice("Laden / Wasser", False), "in:7")
        # the list under Konten & Regeln: every category of the area's payments, all years, its side by its sum
        txs = [(1, "kk", date(2025, 3, 2), 1190.0, {"cat": self.RENT}), (2, "kk", date(2026, 3, 2), -100.0, {"cat": self.RENT}),
               (3, "kk", date(2026, 3, 3), -5.0, {"cat": self.REPAIR}), (4, "kk", date(2026, 3, 4), 2.0, {"cat": self.REPAIR})]
        got = vat.category_rates(self.rows(txs, self.cfg()), {"Vermietung / Parkweg / Reparatur": "in:7"})
        self.assertEqual(got, [{"path": "Vermietung / Parkweg / Miete", "side": "out", "rate": "19", "proposed": True, "suggested": "out:19", "count": 2},
                               {"path": "Vermietung / Parkweg / Reparatur", "side": "in", "rate": "7", "proposed": False, "suggested": "in:19", "count": 2}])
        # a renamed category: your rate goes with it; your filed returns stay here (not in a settings package)
        kz = {"81": 1000, "86": 0, "48": 0, "66": 19.0, "83": 171.0}
        mine = core.merged_config({"tax": {"vat_filed": {"m": {"2026-01": {"at": "2026-02-09", "kz": kz}}}, "vat_rates": {"A": "in:7"},
                                           "year_of": {"13": 2027}}})
        pkg = core.export_package(mine)
        self.assertNotIn("vat_filed", pkg["config"]["tax"])
        self.assertEqual(pkg["config"]["tax"]["vat_rates"], {"A": "in:7"})
        # ... and a package read in -- replacing or merged, even one that carries some -- never takes away or replaces them
        other = dict(pkg, config=dict(pkg["config"], tax=dict(pkg["config"]["tax"], vat_filed={"m": {"2026-01": {"at": "2026-03-01", "kz": dict(kz, **{"81": 5})}}},
                                                               year_of={"13": 2026})))
        for p_ in (pkg, other):
            for mode in ("replace", "merge"):
                got = core.import_package(mine, p_, None, mode)[0]["tax"]
                self.assertEqual((got["vat_filed"], got["year_of"]), (mine["tax"]["vat_filed"], {"13": 2027}), mode)

    def test_random_sales_paid_around_the_turn_of_the_year(self):
        """Rent paid months late or early around two turns of the year, its text naming any month: each year's return holds
        exactly the sales whose month of service it is -- one or two months before the payment where the text names it, else
        the month paid -- also those paid in January and February of the year after, which a return must not leave out."""
        import vat
        for seed in F.fuzz_seeds("Umsatzsteuer: Einnahmen um den Jahreswechsel"):
            rnd, txs, want = random.Random("turn %s" % seed), [], {}
            for n in range(1, rnd.randrange(2, 25)):
                day = date(2025, 10, 1) + timedelta(days=rnd.randrange(0, 560))
                back = rnd.choice([-2, -1, 0, 1, 1, 2, 2, 3, 4])
                m = day.year * 12 + day.month - 1 - back
                named = rnd.random() < 0.8
                txs.append((n, "kk", day, round(rnd.uniform(1, 3000), 2), {"cat": self.RENT, "purpose": "Miete %02d/%d" % (m % 12 + 1, m // 12) if named else "Miete"}))
                of = m if named and back in (1, 2) else day.year * 12 + day.month - 1
                want.setdefault(of // 12, {}).setdefault("%04d-%02d" % (of // 12, of % 12 + 1), []).append(n)
            with self.subTest(seed=seed), F.case(seed):
                cfg = self.cfg({}, mode="monthly", basis="soll")
                rows = self.rows(txs, cfg)
                for year in range(2024, 2029):
                    got = vat.build_vat(rows, year, vat.settings(cfg, "m"), {}, {}, {}, date(2027, 6, 1))
                    self.assertEqual({p["key"]: sorted(x["id"] for x in p["rows"]) for p in got["periods"] if p["rows"]}, want.get(year, {}), year)
                    self.assertEqual(sum(c["count"] for c in got["rates"]), sum(len(v) for v in want.get(year, {}).values()), year)

    # -- electronic invoices (einvoice_read.facts: made up here; cents)
    @staticmethod
    def er(gross=119000, tax=19000, number="R1", **more):
        return dict({"seller": "Musterbau GmbH", "number": number, "date": "2026-03-10", "gross": gross, "due": gross, "prepaid": 0, "tax": tax, "credit": False, "currency": "EUR", "country": "DE",
                     "type": "380", "dated": True, "vat": [{"cat": "S", "rate": "19", "base": gross - tax, "tax": tax}]}, **more)

    def einv(self, txs, ers, invoices=None, year=2026, st=None, marks=None):
        """The rows of Kz 66 by payment, and its sum over the year -- txs: (id, day, amount) of repairs."""
        import vat
        cfg = self.cfg(dict(st or {}, **({"vat_of": marks} if marks else {})))
        rows = self.rows([(i, "kk", d, a, {"cat": self.REPAIR}) for i, d, a in [(999, date(2025, 6, 1), -90000.0)] + txs], cfg)          # (one of the year before: the category's sum stays a cost)
        inv = invoices if invoices is not None else {i: [f["date"] if f else "" for f in fs] for i, fs in ers.items()}
        r = vat.build_vat(rows, year, vat.settings(cfg, "m"), cfg["tax"].get("vat_rates") or {}, inv, {}, date(2027, 6, 1), marks, einvoices=ers, backed=set(ers))
        got = {x["id"]: x for p in r["periods"] for x in p["rows"]}
        self.assertFalse([i for i, x in got.items() if i in ers and x.get("no_invoice")])          # (it has its invoice)
        return got, round(sum(p["kz"]["66"] for p in r["periods"]), 2), r

    def test_input_tax_from_the_electronic_invoice(self):
        """Its tax to the cent -- two rates, none at all --, by its own date; a receipt that is no e-invoice beside it only where
        what is paid beyond it, at the category's rate; what you chose for the payment goes before it."""
        day = date(2026, 4, 2)
        two = self.er(140400, 20400, vat=[{"cat": "S", "rate": "19", "base": 100000, "tax": 19000}, {"cat": "S", "rate": "7", "base": 20000, "tax": 1400}])
        got, kz, r = self.einv([(1, day, -1404.00)], {1: [two]})
        self.assertEqual((got[1]["vat"], got[1]["net"], got[1]["day"], got[1]["by"], got[1]["einvoice"]), (204.0, 1200.0, "2026-03-10", "einvoice", {"numbers": ["R1"]})); self.assertEqual(kz, 204.0)
        self.assertEqual([(p["no_date"], p["unfit"], p["reverse"]) for p in r["periods"] if p["rows"]], [(0, 0, 0)])
        got, kz, _ = self.einv([(1, day, -1404.00)], {1: [dict(two, dated=False)]}, {1: ["2026-05-04"]})                      # your own date
        self.assertEqual((got[1]["day"], got[1]["by"], kz), ("2026-05-04", "invoice", 204.0))
        none = self.er(100000, 0, vat=[{"cat": "E", "rate": "0", "base": 100000, "tax": 0}])                                 # a small business: no tax, whatever the category's rate
        self.assertEqual(self.einv([(1, day, -1000.0)], {1: [none]})[1], 0.0)
        self.assertEqual(self.einv([(1, day, -1404.00)], {1: [two, None]})[1], 204.0)                                       # a copy beside it: the amount is exactly the invoice's
        got, kz, r = self.einv([(1, day, -2000.00)], {1: [two, None]})                                                     # two invoices, one unknown: its part at the category's rate (596.00)
        self.assertEqual((got[1]["einvoice"], kz, sum(p["unfit"] for p in r["periods"])), ({"numbers": ["R1"], "rest": 59600}, 299.16, 0))
        got, kz, _ = self.einv([(1, day, -1404.00)], {1: [two]}, marks={"1": "in:19"})
        self.assertNotIn("einvoice", got[1]); self.assertEqual(kz, 224.17)
        self.assertEqual(self.einv([(1, day, -1404.00)], {1: [two]}, marks={"1": "none"})[1], 0.0)
        self.assertEqual(self.einv([(1, day, -1404.00)], {1: [two]}, st={"vat_rates": {self.REPAIR.replace("\\", " / "): "none"}})[1], 0.0)      # a category without VAT stays without
        # the .xml and the PDF of one invoice: once
        self.assertEqual(self.einv([(1, day, -1404.00)], {1: [two, dict(two)]})[1], 204.0)

    def test_input_tax_in_parts(self):
        """Paid in parts, less a discount, with a credit note, a final invoice after advances: the tax's share of what is paid,
        together to the cent and never more than the invoice states."""
        d = lambda m, x=1: date(2026, m, x)
        f = self.er(10000, 1597)
        got, kz, _ = self.einv([(1, d(3), -33.33), (2, d(4), -33.33), (3, d(5), -33.34)], {i: [f] for i in (1, 2, 3)})
        self.assertEqual(([got[i]["vat"] for i in (1, 2, 3)], kz), ([5.32, 5.33, 5.32], 15.97))
        self.assertEqual({x["day"] for x in got.values()}, {"2026-03-10"})
        self.assertEqual(self.einv([(1, d(3), -1166.20)], {1: [self.er()]})[1], 186.2)                    # 2 % off
        self.assertEqual(self.einv([(1, d(3), -1190.01)], {1: [self.er()]})[1], 190.0)                    # a cent too much: its tax
        got, kz, _ = self.einv([(1, d(3), -1300.0)], {1: [self.er()]})                                     # more than the invoice: not its payment
        self.assertEqual((got[1]["einvoice"], kz), ({"why": "amount", "numbers": ["R1"]}, 190.0))                 # (never more tax than it states)
        credit = self.er(11900, 1900, "G1", credit=True)
        self.assertEqual(self.einv([(1, d(3), -1071.0)], {1: [self.er(), credit]})[1], 171.0)             # less a credit note
        got, kz, _ = self.einv([(1, d(3), 119.0)], {1: [credit]})                                          # one paid back alone: lowers
        self.assertEqual((got[1]["vat"], kz), (-19.0, -19.0))
        got, kz, _ = self.einv([(1, d(3), -119.0)], {1: [credit]})                                                 # (money going out for a credit note)
        self.assertEqual((got[1]["einvoice"], kz), ({"why": "amount", "numbers": ["G1"]}, 0.0))
        final = self.er(prepaid=59500, due=59500)                                                          # 595 of 1.190 paid before
        self.assertEqual(self.einv([(1, d(3), -595.0)], {1: [final]})[1], 95.0)
        rounded = self.er(119003, 19000, due=119005)                                                       # to pay rounded to 5 cents
        self.assertEqual(self.einv([(1, d(3), -1190.05)], {1: [rounded]})[1], 190.0)
        self.assertEqual(self.einv([(1, d(3), -1190.0), (2, d(3, 9), -1190.0), (3, d(4), 1190.0)], {i: [self.er()] for i in (1, 2, 3)})[1], 190.0)       # paid twice, one back
        # 100 collected for others in what is to pay: paid as a whole, the invoice's tax, its share after an advance; in part, nobody knows
        others = self.er(due=129000)
        self.assertEqual(self.einv([(1, d(3), -1290.0)], {1: [others]})[1], 190.0); self.assertEqual(self.einv([(1, d(3), -1190.0)], {1: [others]})[1], 190.0)
        self.assertEqual(self.einv([(1, d(3), -1000.0), (2, d(4), -290.0)], {1: [others], 2: [others]})[1], 190.0)
        self.assertEqual(self.einv([(1, d(3), -695.0)], {1: [self.er(prepaid=59500, due=69500)]})[1], 95.0)
        self.assertEqual(self.einv([(1, d(3), -1190.0), (2, d(4), -100.0)], {1: [others], 2: [others]})[1], 190.0)
        got, kz, _ = self.einv([(1, d(3), -1200.0)], {1: [others]})
        self.assertEqual((got[1]["einvoice"], kz), ({"why": "amount", "numbers": ["R1"]}, 175.63))
        # one invoice at two payments whose invoices are not the same: each counts once, what is paid beyond them bears no tax
        both = {1: [self.er()], 2: [self.er(), self.er(number="R2")]}
        got, kz, _ = self.einv([(1, d(3), -1190.0), (2, d(4), -2380.0)], both)
        self.assertEqual(([(x["vat"], x["einvoice"].get("why")) for x in got.values()], kz), ([(190.0, None), (190.0, "amount")], 380.0))
        got, kz, _ = self.einv([(1, d(3), -595.0), (2, d(4), -1785.0)], both)                               # (the half, then the rest of both)
        self.assertEqual(([(x["vat"], x["einvoice"].get("why")) for x in got.values()], kz), ([(95.0, None), (285.0, None)], 380.0))
        # an advance invoice: once it is paid (§ 15 Abs. 1 Satz 1 Nr. 1 Satz 3 UStG)
        got = self.einv([(1, d(4, 20), -1190.0)], {1: [self.er(type="386")]})[0]
        self.assertEqual((got[1]["day"], got[1]["by"], got[1]["vat"]), ("2026-04-20", "advance", 190.0))
        self.assertEqual(self.einv([(1, d(3, 2), -1190.0)], {1: [self.er(type="386")]})[0][1]["day"], "2026-03-10")          # (paid before it came: with the invoice)
        for kind, by in (("326", "advance"), ("875", "advance"), ("876", "einvoice"), ("877", "einvoice"), ("380", "einvoice")):          # (the kinds XRechnung has for it: BR-DE-17)
            self.assertEqual(self.einv([(1, d(4, 20), -1190.0)], {1: [self.er(type=kind)]})[0][1]["by"], by, kind)
        got = self.einv([(1, d(4, 20), -1195.0)], {1: [self.er(type="386")]})[0]                           # (not its amount: once paid all the same)
        self.assertEqual((got[1]["day"], got[1]["vat"], got[1]["einvoice"]["why"]), ("2026-04-20", 190.0, "amount"))

    def test_input_tax_never_more_than_stated(self):
        """Whatever is paid and whatever the category's rate: never more input tax than the invoice states (§ 15 Abs. 1 UStG) -- and a
        later payment never changes what an earlier one counted (its month may be filed)."""
        d = lambda m, x=1: date(2026, m, x)
        seven = self.er(107000, 7000, "R7", vat=[{"cat": "S", "rate": "7", "base": 100000, "tax": 7000}])
        nothing = lambda cat, gross=100000, **more: self.er(gross, 0, "R0", vat=[{"cat": cat, "rate": "0", "base": gross, "tax": 0}], **more)
        swiss = self.er(10810, 810, "CH", currency="CHF", country="CH", vat=[{"cat": "S", "rate": "8.1", "base": 10000, "tax": 810}])
        for paid, ers, want, why in (
                (92.50, [nothing("O", 10000, currency="USD", country="US")], 0, None), (115.0, [swiss], 0, None), (1005.0, [nothing("E")], 0, None), (1000.5, [nothing("AE")], 0, None), (1000.0, [nothing("S")], 0, None),
                (1048.60, [seven, None], 68.6, None), (1048.60, [seven], 68.6, None), (2140.0, [seven], 70.0, "amount"),
                (1070.0, [self.er(), dict(seven, type="384")], 70.0, None), (1000.0, [self.er(), nothing("E")], 0, None),          # (only one of the two is paid)
                (500.0, [self.er(), nothing("E")], 0, "amount"), (2146.2, [self.er(), nothing("E")], 183.01, "amount"),            # (in part: which one, nobody knows -- the least taxed first)
                (2146.2, [self.er(skonto=["2"]), nothing("E", skonto=["3", "2"])], 186.2, None), (2180.0, [self.er(skonto=["2"]), nothing("E", skonto=["1"])], 190.0, None),          # (both less 2 %; one less 1 %)
                (9800.0, [nothing("E", 1000000), self.er(59500, 9500)], 0, "amount"),
                (1070.0, [dict(seven, currency="CHF")], 70.0, "currency"), (2000.0, [dict(seven, currency="CHF")], 130.84, "currency")):
            with self.subTest(paid=paid, invoices=[f and f["number"] for f in ers]):
                got, kz, r = self.einv([(1, d(3, 20), -paid)], {1: ers})
                self.assertEqual((kz, got[1]["einvoice"].get("why"), sum(p["unfit"] for p in r["periods"])), (want, why, int(bool(why))))
        self.assertEqual(self.einv([(1, d(3), -1000.5)], {1: [nothing("AE")]})[0][1]["einvoice"], {"numbers": ["R0"], "reverse": True})          # (said whatever is paid)
        self.assertEqual(self.einv([(1, d(3), -1070.0)], {1: [self.er(), seven]})[0][1]["einvoice"], {"numbers": ["R7"]})
        got, kz, _ = self.einv([(1, d(3), -1070.0), (2, d(5), -1070.0)], {1: [seven], 2: [seven]})             # paid twice by mistake
        self.assertEqual(([got[1]["vat"], got[2]["vat"]], [got[i]["einvoice"].get("why") for i in (1, 2)], kz), ([70.0, 0.0], [None, "amount"], 70.0))
        self.assertEqual(self.einv([(1, d(3), -1070.0), (2, d(5), -1070.0), (3, d(6), 1070.0), (4, d(7), 107.0)], {i: [seven] for i in range(1, 5)})[1], 63.0)          # (that back, then a tenth of the invoice)
        self.assertEqual(self.einv([(1, d(3), 107.0)], {1: [seven]})[1], -7.0)                                  # (back on an invoice paid without a link to it)
        self.assertEqual(self.einv([(1, d(3), -1070.0), (2, d(4), 1189.0)], {1: [seven], 2: [seven]})[1], round(70 - 70 - 19.0, 2))          # (more back than was paid: what is left, at the category's rate)

    def test_a_final_invoice_leaves_only_what_is_to_pay(self):
        """What was paid before a final invoice is counted with the payments of then (by their own invoice, or this one where they are
        linked to it): paid too much or twice, it gives no more than the tax in what it leaves; one that pays back lowers it."""
        d = lambda m, x=20: date(2026, m, x)
        s19, s7 = [{"cat": "S", "rate": "19", "base": 100000, "tax": 19000}], lambda b, t: [{"cat": "S", "rate": "7", "base": b, "tax": t}]
        adv, final = self.er(59500, 9500, "A1", type="386", date="2026-01-10", vat=[dict(s19[0], base=50000, tax=9500)]), self.er(prepaid=59500, due=59500, vat=s19)
        for more in ([(2, d(3), -595.0), (3, d(4), -595.0)], [(2, d(3), -1190.0)], [(2, d(3), -700.0)]):
            got, kz, r = self.einv([(1, d(1), -595.0)] + more, {1: [adv], 2: [final], 3: [final]})
            self.assertEqual((kz, got[more[-1][0]]["einvoice"].get("why")), (190.0, "amount"), more)
        self.assertEqual(self.einv([(1, d(1), -300.0), (2, d(2), -295.0), (3, d(3), -595.0)], {i: [final] for i in (1, 2, 3)})[1], 190.0)          # (the advances linked to the final one)
        year = self.er(prepaid=109000, due=10000)
        self.assertEqual([self.einv([(1, d(3), -100.0), (2, d(4), -100.0)][:n], {1: [year], 2: [year]})[1] for n in (1, 2)], [15.97, 15.97])
        # nothing left of it, or less than paid: money back, at its rate -- the category's where it says none
        a7, f7 = self.er(107000, 7000, "A7", type="386", date="2026-01-10", vat=s7(100000, 7000)), self.er(21400, 1400, "F7", prepaid=107000, due=-85600, vat=s7(20000, 1400))
        got, kz, _ = self.einv([(1, d(1), -1070.0), (2, d(4), 856.0)], {1: [a7], 2: [f7]})
        self.assertEqual((got[2]["vat"], got[2]["einvoice"], kz), (-56.0, {"numbers": ["F7"]}, 14.0))
        zero = self.er(0, 0, "F0", prepaid=11900, due=-11900, vat=[{"cat": "S", "rate": "19", "base": 0, "tax": 0}])
        got, kz, _ = self.einv([(1, d(1), -119.0), (2, d(4), 119.0)], {1: [self.er(11900, 1900, "A0", type="386", date="2026-01-10")], 2: [zero]})
        self.assertEqual((got[2]["vat"], got[2]["einvoice"], kz), (-19.0, {"numbers": ["F0"], "rest": -11900}, 0.0))
        self.assertEqual(self.einv([(1, d(3), -1071.0)], {1: [self.er(), zero]})[1], 171.0)                          # (set off against another one)

    def test_paid_before_or_just_after_the_invoice(self):
        """What the invoice says was paid before it: by a payment older than it -- also where that is just as much as what is left --, by a
        card's booked some days later, and by any where nothing is left to pay; paid again it gives nothing."""
        d = lambda m, x=20: date(2026, m, x)
        s19 = [{"cat": "S", "rate": "19", "base": 100000, "tax": 19000}]
        half, adv = self.er(prepaid=59500, due=59500, vat=s19), self.er(59500, 9500, "A1", type="386", date="2026-02-01", vat=[dict(s19[0], base=50000, tax=9500)])
        for first in ([half], [adv, half], [half, adv], [None, half]):
            got, kz, _ = self.einv([(1, d(2, 15), -595.0), (2, d(3), -595.0)], {1: first, 2: [half]})
            self.assertEqual((kz, [x["einvoice"].get("why") for x in got.values()]), (190.0, [None, None]), first)
        year, days = self.er(prepaid=109000, due=10000, vat=s19), [d(1, k) for k in range(1, 12)]                    # (each part as much as the rest)
        got, kz, _ = self.einv([(i, x, -100.0 if i else -90.0) for i, x in enumerate(days)] + [(11, d(3), -100.0)], {i: [year] for i in range(12)})
        self.assertEqual((kz, {x["einvoice"].get("why") for x in got.values()}), (190.0, {None}))
        shop = self.er(prepaid=119000, due=0, vat=s19)
        for day in (d(3, 9), d(3, 10), d(3, 12), d(5, 2)):
            self.assertEqual(self.einv([(1, day, -1190.0)], {1: [shop]})[1], 190.0, day)
        got, kz, _ = self.einv([(1, d(3, 12), -1190.0), (2, d(3, 14), -1190.0)], {1: [shop], 2: [shop]})
        self.assertEqual((kz, got[2]["einvoice"]["why"]), (190.0, "amount"))
        some = self.er(prepaid=35700, due=83300, vat=s19)
        for day, want in ((d(3, 10), 190.0), (d(3, 14), 190.0), (d(4, 20), 133.0)):                                  # (a month later it is no card's payment of then)
            self.assertEqual(self.einv([(1, day, -357.0), (2, d(5), -833.0)], {1: [some], 2: [some]})[1], want, day)

    def test_many_invoices_in_one_payment(self):
        """One payment for many invoices less a credit note at another rate: to the cent; not just what they ask for: the credit note is
        taken off all the same; and in whatever order they are linked, the same comes out."""
        d = lambda m, x=20: date(2026, m, x)
        sevens = lambda n: [self.er(107000, 7000, "L%02d" % i, vat=[{"cat": "S", "rate": "7", "base": 100000, "tax": 7000}]) for i in range(n)]
        credit = self.er(119000, 19000, "G", credit=True)
        for n in (2, 6, 7, 13, 40):
            for cents, want, why in ((n * 1070 - 1190, 70.0 * n - 190, None), (n * 1070 - 1191, 70.0 * n - 190, "amount")):
                got, kz, _ = self.einv([(1, d(3), -float(cents))], {1: sevens(n) + [credit]})
                self.assertAlmostEqual(kz, want, delta=0.08); self.assertEqual(got[1]["einvoice"].get("why"), why, (n, cents))
        for n in (3, 13):                                                    # less the discount each of them grants, rounded one by one
            many = [dict(x, skonto=["2"], gross=x["gross"] + i, due=x["due"] + i) for i, x in enumerate(sevens(n))]
            got, kz, _ = self.einv([(1, d(3), -round(sum(x["gross"] for x in many) * 0.98) / 100)], {1: many})
            self.assertAlmostEqual(kz, 68.6 * n, delta=0.02 * n); self.assertNotIn("why", got[1]["einvoice"])
        a, b = self.er(595000, 95000, "R0"), self.er(238000, 38000, "R1")
        for order in ([a, b], [b, a]):
            self.assertEqual(self.einv([(1, d(4), -4165.0), (2, d(5), -2380.0), (3, d(6), -1785.0)], {1: order, 2: [b], 3: [a]})[1], 1330.0)

    def test_random_advances(self):
        """Random final invoices after random payments on account -- linked to an invoice of their own, to the final one, to both or to a
        paper one beside it, half and half too --: together their tax to the cent, nothing to say; paid once more: nothing more."""
        for seed in F.fuzz_seeds("Anzahlungen und Schlussrechnung"):
            rnd = random.Random(seed)
            with self.subTest(seed=seed), F.case(seed):
                txs, ers, want, again = [], {}, 0, []
                for s in range(rnd.randrange(1, 5)):
                    rate = rnd.choice([19, 7]); base = rnd.randrange(400, 500000); tax = (2 * base * rate + 100) // 200; g = base + tax
                    pre = g // 2 if rnd.random() < 0.4 else rnd.randrange(1, g)
                    vs = lambda b, t: [{"cat": "S", "rate": str(rate), "base": b, "tax": t}]
                    final = self.er(g, tax, "F%d" % s, vat=vs(base, tax), prepaid=pre, due=g - pre, date="2026-03-10")
                    cuts = sorted(rnd.sample(range(1, pre), min(pre - 1, rnd.choice([0, 0, 1, 3]))))
                    for k, (a, b) in enumerate(zip([0] + cuts, cuts + [pre])):
                        i = len(txs) + 1; txs.append((i, date(2026, 1, 1) + timedelta(days=rnd.randrange(0, 68)), -(b - a) / 100))
                        mine = round(Fraction((b - a) * rate, 100 + rate)); own = self.er(b - a, mine, "A%d-%d" % (s, k), type="386", vat=vs(b - a - mine, mine), date="2026-01-01")
                        ers[i] = rnd.choice([[final], [None, final], [own, final], [final, own]])
                        rnd.shuffle(ers[i])
                    i = len(txs) + 1; txs.append((i, date(2026, 3, rnd.randrange(25, 29)), -(g - pre) / 100)); ers[i] = [final]; want += tax
                    if rnd.random() < 0.3:
                        i += 1; txs.append((i, date(2026, 5, 2), -rnd.choice([pre, g - pre, g]) / 100)); ers[i] = [final]; again.append(i)
                got, kz, _ = self.einv(txs, ers)
                what = [(x["amount"], x["vat"], x["einvoice"]) for x in got.values()]
                self.assertLessEqual(abs(kz * 100 - want), sum(1 for v in ers.values() if len([x for x in v if x]) > 1) + 0.01, what)          # (a part's own invoice: its tax rounded for itself)
                more = {i for i in again if abs(got[i]["amount"]) > 0.011}          # (a single cent more is a rounding, not a payment too many: nothing to say of it -- seeds 880557564, 87941594)
                self.assertEqual({i for i, x in got.items() if x["einvoice"].get("why")}, more, what)
                self.assertEqual([got[i]["vat"] for i in again], [0.0] * len(again), what)

    def test_what_is_not_clear_counts_little_and_is_said(self):
        """A copy on paper beside the electronic invoice, paid twice; money for others in it, paid in parts and back; a refund of
        invoices at different rates: never more than stated, and said."""
        d = lambda m, x=20: date(2026, m, x)
        nothing = self.er(100000, 0, "R0", vat=[{"cat": "E", "rate": "0", "base": 100000, "tax": 0}])
        said = lambda got: [x["einvoice"].get("why") for x in got.values()]
        for f, cents, want in ((self.er(), 1190.0, 190.0), (nothing, 1000.0, 0.0)):
            got, kz, _ = self.einv([(1, d(3), -cents), (2, d(4), -cents)], {1: [f, None], 2: [f, None]})
            self.assertEqual((kz, said(got)), (want, [None, "amount"]))
        got, _, _ = self.einv([(1, d(3), -595.0), (2, d(4), -1190.0)], {1: [self.er(), None], 2: [self.er(), None]})          # (half, then all of it: perhaps its copy)
        self.assertEqual((said(got), got[2]["einvoice"]["rest"]), ([None, "amount"], 59500))
        others = self.er(due=129000)
        got, kz, _ = self.einv([(1, d(3), -50.0), (2, d(4), -1290.0)], {1: [others], 2: [others]})
        self.assertEqual((kz, said(got)), (190.0, ["amount", "amount"]))
        self.assertEqual(self.einv([(1, d(3), -1290.0), (2, d(4), 1290.0)], {1: [others], 2: [others]})[1], 0.0)
        got, kz, _ = self.einv([(1, d(3), -1390.0)], {1: [others, nothing]}); self.assertLess(kz, 190.01); self.assertEqual(said(got), ["amount"])
        got, kz, _ = self.einv([(1, d(3), -2190.0), (2, d(4), 500.0)], {i: [self.er(), nothing] for i in (1, 2)})
        self.assertEqual((got[1]["vat"], got[2]["vat"], said(got)), (190.0, -79.83, [None, "amount"]))
        self.assertEqual(self.einv([(1, d(3), 0.0)], {1: [self.er()]})[1], 0.0)

    def test_money_back_in_the_month_it_comes(self):
        """A refund on an electronic invoice lowers the input tax in the month it comes, not in the invoice's (§ 17 Abs. 1 S. 8 UStG),
        a credit note's too: that month may be filed. A date you entered goes before."""
        import vat
        txs, ers = [(1, date(2026, 3, 20), -1190.0), (2, date(2026, 5, 6), 119.0)], {1: [self.er()], 2: [self.er()]}
        got, kz, r = self.einv(txs, ers)
        self.assertEqual([(got[i]["day"], got[i]["by"], got[i]["vat"]) for i in (1, 2)], [("2026-03-10", "einvoice", 190.0), ("2026-05-06", "refund", -19.0)]); self.assertEqual(kz, 171.0)
        self.assertEqual({p["key"]: p["kz"]["66"] for p in r["periods"] if p["rows"]}, {"2026-03": 190.0, "2026-05": -19.0}); self.assertEqual(sum(p["no_date"] for p in r["periods"]), 0)
        cfg = self.cfg({}); rows = self.rows([(i, "kk", day, a, {"cat": self.REPAIR}) for i, day, a in [(999, date(2025, 6, 1), -90000.0)] + txs], cfg)
        filed = {"2026-03": {"at": "2026-04-09", "kz": next(p["kz"] for p in r["periods"] if p["key"] == "2026-03")}}
        again = vat.build_vat(rows, 2026, vat.settings(cfg, "m"), {}, {1: ["2026-03-10"], 2: ["2026-03-10"]}, filed, date(2027, 6, 1), einvoices=ers)
        self.assertEqual(next(p["state"] for p in again["periods"] if p["key"] == "2026-03"), "filed")
        credit = self.er(11900, 1900, "G1", credit=True, date="2026-04-30")
        got = self.einv(txs, {1: [self.er()], 2: [credit]})[0]
        self.assertEqual((got[2]["day"], got[2]["by"], got[2]["vat"]), ("2026-05-06", "refund", -19.0))
        got = self.einv(txs, {1: [self.er()], 2: [dict(self.er(), dated=False)]}, {1: ["2026-03-10"], 2: ["2026-04-01"]})[0]
        self.assertEqual((got[2]["day"], got[2]["by"]), ("2026-04-01", "invoice"))
        seven = self.er(107000, 7000, vat=[{"cat": "S", "rate": "7", "base": 100000, "tax": 7000}])          # marked as a correction (§ 17): its invoice's tax too, not the category's
        got = self.einv([(1, date(2026, 3, 20), -1070.0), (2, date(2026, 5, 6), 107.0)], {1: [seven], 2: [seven]}, marks={"2": "17u"})[0]
        self.assertEqual((got[2]["day"], got[2]["by"], got[2]["vat"], got[2]["also"], got[2]["einvoice"]), ("2026-05-06", "17", -7.0, "37", {"numbers": ["R1"]}))

    def test_money_back_counted_away_from_its_payment_is_said(self):
        """Money back belongs in the month it is paid (§ 17 Abs. 1 S. 8 UStG, BFH V R 56/06). Dated by you (an invoice on paper), or a
        sale's by the month its purpose names, it stays where you put it -- and both periods name it, until it is marked as a
        correction: then it counts when it was paid, at the same rate. In one period, a returned debit, a plain late invoice: nothing."""
        cost, late = (999, "kk", date(2025, 6, 1), -90000.0, {"cat": self.REPAIR}), lambda r: {p["key"]: [x["id"] for x in p["late"]] for p in r["periods"] if p["late"]}
        back = (1, "kk", date(2026, 3, 6), 119.0, {"cat": self.REPAIR, "name": "Dachdecker"})
        r = self.vat([cost, back], invoices={1: ["2026-01-20"]})
        self.assertEqual(late(r), {"2026-01": [1], "2026-03": [1]})
        self.assertEqual(r["periods"][0]["late"], [{"id": 1, "date": "2026-03-06", "name": "Dachdecker", "amount": 119.0, "by": "invoice", "in": "2026-01", "paid_in": "2026-03", "fix": True}])
        self.assertEqual([(p["key"], p["kz"]["66"]) for p in r["periods"] if p["rows"]], [("2026-01", -19.0)])
        r = self.vat([cost, back], invoices={1: ["2026-01-20"]}, st={"vat_of": {"1": "17"}})
        self.assertEqual((late(r), [(p["key"], p["kz"]["66"]) for p in r["periods"] if p["rows"]]), ({}, [("2026-03", -19.0)]))
        # over the turn of the year: each year names it in its own period; the year before counts it
        over = {1: ["2025-12-20"]}
        self.assertEqual((late(self.vat([cost, back], 2026, invoices=over)), late(self.vat([cost, back], 2025, invoices=over))), ({"2026-03": [1]}, {"2025-12": [1]}))
        self.assertEqual(sum(len(p["rows"]) for p in self.vat([cost, back], 2026, invoices=over)["periods"]), 0)
        # nothing to say: the same period (also a quarter), no date at all, what was paid and not given back, a debit that came back
        for what, tx, inv, kw in (("one month", back, ["2026-03-01"], {}), ("one quarter", back, ["2026-01-20"], {"mode": "quarterly"}), ("no date", back, [""], {}),
                                  ("a cost", (1, "kk", date(2026, 3, 6), -119.0, {"cat": self.REPAIR}), ["2026-01-20"], {}),
                                  ("a debit returned", (1, "kk", date(2026, 3, 6), 119.0, {"cat": self.REPAIR, "purpose": "Rücklastschrift mangels Deckung"}), ["2026-01-20"], {})):
            self.assertEqual(late(self.vat([cost, tx], invoices={1: inv}, **kw)), {}, what)
        self.assertEqual(late(self.vat([cost, back], invoices={1: ["2026-01-20"]}, mode="quarterly")), {})
        # a sale's: the month its purpose names -- only where what was agreed counts (Soll)
        rents = [(2, "kk", date(2026, 1, 3), 11900.0, {"cat": self.RENT}), (3, "kk", date(2026, 2, 20), -1190.0, {"cat": self.RENT, "purpose": "Erstattung Miete Januar 2026"})]
        self.assertEqual((late(self.vat(rents)), late(self.vat(rents, basis="ist"))), ({"2026-01": [3], "2026-02": [3]}, {}))
        r = self.vat(rents, st={"vat_of": {"3": "17"}})
        self.assertEqual((late(r), [p["kz"]["81"] for p in r["periods"][:2]]), ({}, [10000, -1000]))
        self.assertEqual(late(self.vat(rents[:1] + [(3, "kk", date(2026, 2, 20), -1190.0, {"cat": self.RENT, "purpose": "Rücklastschrift Miete Januar 2026"})])), {})
        # no VAT in it: no matter; its own rate beside the category's: said, but a correction would take the category's rate
        self.assertEqual(late(self.vat([cost, back], invoices={1: ["2026-01-20"]}, st={"vat_rates": {self.REPAIR.replace("\\", " / "): "none"}})), {})
        fix = lambda mark, cat=self.REPAIR: [x["fix"] for x in self.vat([cost, back[:4] + ({"cat": cat},)], invoices={1: ["2026-01-20"]}, st={"vat_of": {"1": mark}})["periods"][0]["late"]]
        self.assertEqual((fix("in:7"), fix("in:19"), fix("in:19", "")), ([False], [True], [False]))

    def test_input_tax_before_the_first_payment(self):
        """An invoice of January, the area's first payment in February: January has a figure, so it is a return to file."""
        import vat
        cfg = self.cfg({}); rows = self.rows([(1, "kk", date(2026, 2, 5), -1190.0, {"cat": self.REPAIR})], cfg)
        r = vat.build_vat(rows, 2026, vat.settings(cfg, "m"), {}, {1: ["2026-01-20"]}, {}, date(2026, 6, 1), einvoices={1: [self.er(date="2026-01-20")]})
        self.assertEqual([(p["kz"]["66"], p["state"]) for p in r["periods"][:2]], [(190.0, "overdue"), (0.0, "overdue")])

    def test_input_tax_not_from_every_electronic_invoice(self):
        """Reverse charge and a purchase from the EU: no input tax of this number, and said; another country's tax: none; another
        currency or a rate Germany does not have: at most what German law allows, and said."""
        day = date(2026, 3, 20)
        for cat in ("AE", "K"):
            got, kz, r = self.einv([(1, day, -1000.0)], {1: [self.er(100000, 0, vat=[{"cat": cat, "rate": "0", "base": 100000, "tax": 0}])]})
            self.assertEqual((got[1]["einvoice"], kz, [p["reverse"] for p in r["periods"] if p["rows"]]), ({"numbers": ["R1"], "reverse": True}, 0.0, [1]))
        at = self.er(120000, 20000, country="AT", vat=[{"cat": "S", "rate": "20", "base": 100000, "tax": 20000}])
        got, kz, _ = self.einv([(1, day, -1200.0)], {1: [at]})
        self.assertEqual((got[1]["einvoice"], kz), ({"numbers": ["R1"], "foreign": True}, 0.0))
        for f, why, want in ((dict(at, country=""), "rate", 190.0), (dict(at, country="DE"), "rate", 190.0), (self.er(currency="CHF"), "currency", 190.0),
                             (self.er(116000, 16000, vat=[{"cat": "S", "rate": "16", "base": 100000, "tax": 16000}]), "rate", 160.0)):          # (too little stated: no more than that)
            got, kz, r = self.einv([(1, day, -1190.0)], {1: [f]})
            self.assertEqual((got[1]["einvoice"], kz, sum(p["unfit"] for p in r["periods"])), ({"why": why, "numbers": ["R1"]}, want, 1))
        old = self.er(116000, 16000, date="2020-08-01", vat=[{"cat": "S", "rate": "16", "base": 100000, "tax": 16000}])       # (16 % in the second half of 2020)
        self.assertEqual(self.einv([(1, day, -1160.0)], {1: [old]}, {1: ["2026-03-10"]})[1], 160.0)

    def test_several_invoices_paid_as_they_ask(self):
        """Three invoices paid at once to the cent they ask for, two rounded down by 3 cents: their whole tax, not a cent less because another sum
        of what they ask for (a discount of one, another unrounded) comes to the same payment."""
        fs = [self.er(133, 21, "R1", due=130, skonto=["2"], date="2026-01-03"), self.er(254914, 39077, "R2", due=254911, skonto=["3", "2.5"], date="2026-01-04"),
              self.er(40521, 2651, "R3", prepaid=32949, due=7572, date="2026-01-07")]
        got = self.einv([(1, date(2026, 10, 12), -2626.13)], {1: fs})[0][1]
        self.assertEqual((got["vat"], got["einvoice"].get("why")), (395.93, None))          # (0.21 + 390.77 + 4.95: 26.51 × 75.72 / 405.21)

    def test_an_exchange_pays_the_difference(self):
        """What was paid in two parts for one invoice goes back, another is paid whole, just the difference is transferred: all that was
        paid is the other invoice, its whole tax counts -- a cent more or less, and it is a part of what is open: no tax of it."""
        fs = [self.er(136764, 0, "R0", date="2026-01-02", vat=[{"cat": "E", "rate": "0", "base": 136764, "tax": 0}]), self.er(34409, 5494, "R1", date="2026-01-03"),
              self.er(135193, 8844, "R2", date="2026-01-04", vat=[{"cat": "S", "rate": "7", "base": 126349, "tax": 8844}])]
        for last, want in ((425.13, 88.44), (425.12, 0.0), (425.14, 0.0)):
            got, kz, _ = self.einv([(1, date(2026, 2, 6), -724.25), (2, date(2026, 4, 2), -202.55), (3, date(2026, 6, 1), -last)], {i: fs for i in (1, 2, 3)})
            self.assertEqual((kz, got[3]["vat"]), (want, want), last)

    def test_random_einvoice_input_tax(self):
        """Random invoices with several rates, credit notes, advances paid before, money for others, other currencies, a paper invoice
        beside them, paid in random parts, less or more, twice, or paid back: what they ask for gives their tax to the cent, one paid in
        part its share (within half a cent), beyond it nothing -- or the category's rate where a paper invoice is beside it --, never
        more than they state and leave to pay, a hint where it does not fit; and no payment changes what those before it counted."""
        for seed in F.fuzz_seeds("Vorsteuer aus der E-Rechnung"):
            rnd = random.Random(seed)
            with self.subTest(seed=seed), F.case(seed):
                txs, ers, sets, n = [], {}, [], 0
                for s in range(rnd.randrange(1, 6)):
                    fs = []
                    for k in range(rnd.choice([1, 1, 1, 2, 3])):
                        vs = []
                        for rate in rnd.sample([19, 7, 0], rnd.choice([1, 1, 2])):
                            base = rnd.randrange(1, 500000)
                            vs.append({"cat": "S" if rate else rnd.choice(["E", "AE", "Z"]), "rate": str(rate), "base": base, "tax": (2 * base * rate + 100) // 200})
                        g, tax = sum(v["base"] + v["tax"] for v in vs), sum(v["tax"] for v in vs)
                        pre = rnd.choice([0, 0, 0, 0, rnd.randrange(0, g), g, int(g * 1.3)])
                        fs.append(self.er(g, tax, "R%d-%d" % (s, k), vat=vs, credit=rnd.random() < 0.15, prepaid=pre, due=g - pre + (rnd.randrange(101, 9999) if rnd.random() < 0.1 else rnd.choice([0, 0, 0, -3, 40])),
                                          skonto=rnd.choice([[], [], ["2"], ["3", "2.5"]]), type=rnd.choice(["380", "380", "386", "875", "384"]), currency=rnd.choice(["EUR"] * 15 + ["CHF"]), date="2026-01-0%d" % rnd.randrange(1, 10)))
                    sg = lambda f, v: -v if f["credit"] else v
                    left = [sg(f, f["gross"] - f["prepaid"]) for f in fs]                      # what each leaves to pay, and the tax in it
                    due, tax = sum(sg(f, f["due"]) for f in fs), sum(Fraction(x * f["tax"], f["gross"]) for x, f in zip(left, fs))
                    how = rnd.choice(["due", "due", "less", "part", "part", "over", "twice", "back", "any"])
                    less = sum(round(sg(f, f["due"]) * (1 - float(f["skonto"][0]) / 100) + 1e-9) if f["skonto"] else sg(f, f["due"]) for f in fs)
                    whole = {"due": due, "less": less, "part": int(sum(left) * rnd.uniform(0, 1)), "over": int(due * rnd.uniform(1.01, 2)) + (9 if due > 0 else -9), "twice": 2 * due, "back": due, "any": rnd.randrange(-900000, 900000)}[how]
                    parts = 1 if how in ("due", "less") else 2 if how == "twice" else rnd.choice([1, 1, 2, 3, 7])
                    cuts = [abs(due)] if how == "twice" else sorted(rnd.randrange(0, abs(whole) + 1) for _ in range(parts - 1))
                    paid = [(b - a) * (1 if whole > 0 else -1) for a, b in zip([0] + cuts, cuts + [abs(whole)])] + ([-whole] if how == "back" else [])
                    beside, ids = rnd.random() < 0.15, []
                    for c, day in zip(paid, sorted(rnd.randrange(15, 330) for _ in paid)):
                        if c:
                            n += 1; ids.append(n)
                            txs.append((n, date(2026, 1, 1) + timedelta(days=day), -c / 100)); ers[n] = fs + ([None] if beside else [])
                    sets.append((ids, fs, how, left, due, tax, whole, beside))
                got, kz, r = self.einv(txs, ers)
                for ids, fs, how, left, due, tax, whole, beside in sets:
                    mine = [got[i] for i in ids]
                    gone = tax_so_far = 0
                    for x in mine:
                        self.assertAlmostEqual(x["net"] + x["vat"], -x["amount"], 2)
                        gone, tax_so_far = gone + round(-x["amount"] * 100), tax_so_far + round(x["vat"] * 100)
                        # (an exchange: what was paid goes back, another of them is paid whole, just the difference is transferred -- the tax is then
                        # that one's, more than the difference could hold: only where all that was paid so far is one of them or some, to the cent
                        # -- whole, or less the discount it offers)
                        asks = [{left[j]} | {sg(f, round(f["due"] * (1 - float(s) / 100) + 1e-9)) for s in f["skonto"]} for j, f in enumerate(fs)]
                        if gone != -round(x["amount"] * 100) and any(sum(vs) == gone and abs(sum(Fraction(v * fs[j]["tax"], fs[j]["gross"]) for j, v in zip(js, vs)) - tax_so_far) <= Fraction(1, 2)
                                                                     for k in range(1, len(fs) + 1) for js in itertools.combinations(range(len(fs)), k) for vs in itertools.product(*(asks[j] for j in js))):
                            continue
                        if all(v * left[0] > 0 for v in left) and all(f["due"] == f["gross"] - f["prepaid"] for f in fs):          # (an invoice less a credit note at another rate: no bound)
                            self.assertLessEqual(abs(x["vat"]), abs(x["amount"]) * 19 / 119 + 0.0151 * len(fs), (how, left, x))
                    if not ids or not all(left):
                        continue
                    total, said = round(sum(x["vat"] for x in mine) * 100), [x["einvoice"].get("why") for x in mine]
                    taxed, exact = any(f["tax"] for f in fs), all(f["due"] == f["gross"] - f["prepaid"] for f in fs)
                    what = (how, left, due, float(tax), whole, [(x["amount"], x["vat"], x["einvoice"]) for x in mine])
                    if any(f["currency"] != "EUR" for f in fs):
                        self.assertEqual(set(said), {"currency"} if taxed or beside else {None}, what)
                        continue
                    one = len(fs) == 1 and exact
                    if how == "due":
                        self.assertTrue(abs(total - tax) <= 0.5000001 or said == ["amount"], what)          # (one alone asks for the same by chance: said)
                        if one:
                            self.assertEqual(said, [None], what)
                    elif one and how in ("less", "part"):
                        self.assertLessEqual(abs(total - tax * whole / left[0]), 0.5000001, what); self.assertEqual(set(said), {None}, what)
                    elif how == "back":
                        self.assertEqual(total, 0, what)
                    elif one and not beside and how in ("over", "twice") and left[0] > 0:
                        self.assertLessEqual(abs(total - tax), 0.5000001, what); self.assertEqual("amount" in said, taxed, what)
                    if whole > 0 and how != "any" and not beside:
                        self.assertLessEqual(total, sum(x * f["tax"] / f["gross"] for x, f in zip(left, fs) if x > 0) + 0.5000001, what)          # (never more than stated)
                # as it was before the last payments: the same for those there were
                self.assertAlmostEqual(kz, round(sum(x["vat"] for x in got.values()), 2), 2)
                early = sorted(txs, key=lambda x: (x[1], x[0]))[:rnd.randrange(0, len(txs) + 1)]
                self.assertEqual({i: x["vat"] for i, x in self.einv(early, ers)[0].items()}, {i: got[i]["vat"] for i, _, _ in early})

    def check_money_back(self, rows, kw, chosen, inv, today, marks, seen):
        """Money back that counts in another period than the one it was paid in (by its invoice's date, the month it names) is named in
        both, nothing else is -- and marked as a correction it counts when it was paid, at the same tax, every other payment as before."""
        import vat
        sett = {"mode": kw["mode"], "basis": kw["basis"], "extension": kw["extension"]}
        of = lambda d: d[:7] if kw["mode"] == "monthly" else "%s-Q%d" % (d[:4], (int(d[5:7]) + 2) // 3)
        by_id, want, got = {t.id: t for t, _, _ in rows}, {}, {}
        for i, x in seen.items():
            if x["by"] in ("invoice", "text") and (x["kz"] in ("66", "73")) == (by_id[i].amount > 0) and of(x["day"]) != of(x["date"]):
                want[i] = {of(x["day"]), of(x["date"])}
        for year in range(2024, 2029):
            for p in vat.build_vat(rows, year, sett, chosen, inv, {}, today, marks)["periods"]:
                for x in p["late"]:
                    self.assertEqual((x["in"], x["paid_in"], x["amount"]), (of(seen[x["id"]]["day"]), of(seen[x["id"]]["date"]), seen[x["id"]]["amount"]))
                    got.setdefault(x["id"], set()).add(p["key"])
        self.assertEqual(got, want)
        fixed = {x["id"] for year in range(2024, 2029) for p in vat.build_vat(rows, year, sett, chosen, inv, {}, today, marks)["periods"] for x in p["late"] if x["fix"]}
        if not fixed:
            return
        after = {x["id"]: x for year in range(2024, 2029) for p in vat.build_vat(rows, year, sett, chosen, inv, {}, today, {**marks, **{str(i): "17" for i in fixed}})["periods"] for x in p["rows"]}
        self.assertEqual(set(after), set(seen))
        for i, x in after.items():
            self.assertEqual((x["kz"], x["net"], x["vat"], x["day"]), (seen[i]["kz"], seen[i]["net"], seen[i]["vat"], x["date"] if i in fixed else seen[i]["day"]))

    def test_random_vat_returns(self):
        """Random payments of an area over three years -- sales and costs at random rates (yours or proposed), invoices with and
        without a date, texts naming a month --, a random mode, basis, extension, figures marked filed and a random day; payments
        with a VAT of their own (another rate, § 13b, the special prepayment, none, a correction under § 17), categories as a
        purchase under § 13b or the special prepayment: every number adds up its payments to the cent, each payment counts in
        exactly one period (the day its rule gives), the whole euros are the cents cut off, Kz 74 = Kz 67 = 19 % of Kz 73, Kz 83 is
        the tax less the input tax and the special prepayment, and the state and the day due follow the calendar. (What is new
        since 3.18.29x comes from a random generator of its own: the fixed cases before it stay as they were.)"""
        import vat
        cats = [self.RENT, self.WATER, self.FLAT, self.REPAIR, self.FEE, "Vermietung\\Parkweg\\Strom", "Vermietung\\Parkweg\\Zinsen",
                "Vermietung\\Parkweg\\Kaution", "Vermietung\\Parkweg\\Steuerberatung"]
        for seed in F.fuzz_seeds("Umsatzsteuer-Voranmeldung"):
            rnd = random.Random(seed)
            ext = random.Random("Umsatzsteuer-Voranmeldung, je Zahlung %s" % seed)
            sign = {c: rnd.choice([1, -1]) for c in cats}
            txs, inv, n, marks = [], {}, 0, {}
            for _ in range(rnd.randrange(0, 60)):
                n += 1
                c = rnd.choice(cats + [""])
                day = date(2025, 1, 1) + timedelta(days=rnd.randrange(0, 3 * 365))
                amount = round(rnd.choice([1, 1, 1, -1]) * (sign[c] if c else rnd.choice([1, -1])) * rnd.uniform(0.01, 5000), 2) or 0.01
                purpose = rnd.choice(["", "", "Miete %s" % MONATE_DE[(day.month - 1 + rnd.choice([0, 1, -1, -2, -3, 5])) % 12],
                                      "Miete %02d/%d" % (day.month, day.year), "Miete Januar Februar"])
                name = rnd.choice(["", "", "Jan Meier", "August Schmidt"])            # (a payer's name is no month)
                txs.append((n, rnd.choice(["kk", "kk", "kk", "vd", "giro"]), day, amount, {"cat": c, "purpose": purpose, "name": name}))
                if rnd.random() < 0.5:
                    inv[n] = [rnd.choice(["", (day - timedelta(days=rnd.randrange(0, 60))).isoformat()]) for _ in range(rnd.choice([1, 1, 2]))]
                if ext.random() < 0.3:                          # its own VAT (a junk one: as its category)
                    marks[str(n)] = ext.choice(vat.MARKS + ("x", "in:free"))
                if ext.random() < 0.1:                          # the year a special prepayment is for: named (or one too far)
                    txs[-1][4]["purpose"] = ext.choice(["Sondervorauszahlung %d" % (day.year + ext.choice([-1, 0, 1, 1, 2])), "USt 2025 2026"])
            chosen = {norm: rnd.choice(OLD_CHOICES + ("19", "in:free")) for norm in (c.replace("\\", " / ") for c in cats) if rnd.random() < 0.4}
            for norm in (c.replace("\\", " / ") for c in cats):
                if ext.random() < 0.08:
                    chosen[norm] = ext.choice(["in:13b", "in:svz"])
            kw = {"mode": rnd.choice(vat.MODES), "basis": rnd.choice(vat.BASES), "extension": rnd.random() < 0.3}
            today = date(2025, 1, 1) + timedelta(days=rnd.randrange(0, 4 * 365))
            with self.subTest(seed=seed), F.case(seed):
                cfg = self.cfg({"vat_rates": chosen, "vat_of": marks}, **kw)
                mine_ = cfg["tax"].get("vat_of") or {}
                self.assertEqual(mine_, {k: v for k, v in marks.items() if v in vat.MARKS})       # (junk dropped)
                rows = self.rows(txs, cfg)
                papers = [(t[0], ext.choice(["invoice", "document"])) for t in txs if ext.random() < 0.4]
                backed = vat.with_receipt([t for t, _, _ in rows], papers)
                mine = [t for t, _, _ in rows]                      # (said plainly: an invoice of its own, or one of several like the one a document is at)
                like = lambda a, b: (a.counter_iban or a.name.lower(), a.amount) == (b.counter_iban or b.name.lower(), b.amount) != ("", b.amount)
                deeds = [t for t in mine if (t.id, "document") in papers]
                since = lambda t: min((d.booking_date for d in deeds if like(d, t)), default=date.max)
                self.assertEqual(backed, {t.id for t in mine if (t.id, "invoice") in papers or
                                          t.booking_date >= since(t) and sum(like(x, t) and x.booking_date >= since(t) for x in mine) > 1})
                side = {}
                for t, what, path in rows:
                    if what == "cat":
                        side[path] = side.get(path, 0.0) + t.amount
                first_paid = min((t.booking_date for t, _, _ in rows), default=None)
                filed = {}
                seen = {}
                for year in (2024, 2025, 2026, 2027, 2028):
                    first = vat.build_vat(rows, year, vat.settings(cfg, "m"), chosen, inv, {}, today, marks)
                    for p in first["periods"]:
                        c = rnd.random()
                        if c < 0.2:
                            filed[p["key"]] = {"at": today.isoformat(), "kz": dict(p["kz"])}
                        elif c < 0.3:
                            filed[p["key"]] = {"at": today.isoformat(), "kz": dict(p["kz"], **{rnd.choice(vat.KZ_SHOWN): 1.5})}
                    r = vat.build_vat(rows, year, vat.settings(cfg, "m"), chosen, inv, filed, today, marks, backed=backed)
                    self.assertEqual([p["kz"] for p in r["periods"]], [p["kz"] for p in first["periods"]])       # (a paper missing: said, no figure moved)
                    self.assertEqual(len(r["periods"]), 12 if kw["mode"] == "monthly" else 4)
                    for p in r["periods"]:
                        first_day, last_day, due = (date.fromisoformat(p[k]) for k in ("from", "to", "due"))
                        self.assertEqual(first_day.year, year)
                        # the figures: each number its payments to the cent, whole euros cut, Kz 83 = tax - input tax
                        self.assertEqual(set(p["kz"]), set(vat.KZ))
                        for kz in ("81", "86", "48", "73", "50"):
                            exact = round(sum(x["net"] for x in p["rows"] if (x["kz"] if kz != "50" else x.get("also")) == kz), 2) * (-1 if kz == "50" else 1)
                            self.assertAlmostEqual(p["exact"][kz], exact, 2, kz)
                            self.assertEqual(p["kz"][kz], int(p["exact"][kz]))
                            self.assertLess(abs(p["exact"][kz] - p["kz"][kz]), 1)
                        for kz in ("66", "39", "37"):
                            got = round(sum(x["vat"] for x in p["rows"] if (x["kz"] if kz != "37" else x.get("also")) == kz), 2) * (-1 if kz == "37" else 1)
                            self.assertAlmostEqual(p["kz"][kz], got, 2, kz)
                        self.assertEqual(p["tax"], {"81": round(p["kz"]["81"] * 0.19, 2), "86": round(p["kz"]["86"] * 0.07, 2)})
                        self.assertEqual((p["kz"]["74"], p["kz"]["67"]), (round(p["kz"]["73"] * 0.19, 2),) * 2)
                        self.assertAlmostEqual(p["kz"]["83"], round(p["tax"]["81"] + p["tax"]["86"] + p["kz"]["74"] - p["kz"]["66"] - p["kz"]["67"]
                                                                    - p["kz"]["39"], 2), 2)
                        self.assertEqual(p["special"], kw["extension"] and kw["mode"] == "monthly" and p["key"].endswith("-12") and not p["exact"]["39"])
                        self.assertEqual(r["form"], vat.form(year))
                        self.assertEqual(p["no_date"], sum(1 for x in p["rows"] if x["kz"] == "66" and x["by"] == "booking"))
                        bare = [x for x in p["rows"] if x["kz"] == "66" and x["by"] == "booking" and x["vat"] > 0 and x["id"] not in backed]
                        self.assertEqual([x["id"] for x in p["rows"] if x.get("no_invoice")], [x["id"] for x in bare])
                        self.assertEqual(p["no_invoice"], {"count": len(bare), "vat": round(sum(x["vat"] for x in bare), 2)})
                        for x in p["rows"]:
                            self.assertNotIn(x["id"], seen, x)
                            seen[x["id"]] = x
                            self.assertTrue(first_day.isoformat() <= x["day"] <= last_day.isoformat(), (p["key"], x))
                            if x["kz"] == "73":                     # (§ 13b: what was paid is the base, the tax on it)
                                self.assertEqual((x["net"], x["vat"]), (round(-x["amount"], 2), round(round(-x["amount"], 2) * 0.19, 2)), x)
                                continue
                            if x["kz"] == "39":                     # (the special prepayment: as paid)
                                self.assertEqual((x["net"], x["vat"]), (0.0, round(-x["amount"], 2)), x)
                                continue
                            gross = -x["amount"] if x["kz"] == "66" else x["amount"]          # (costs: what was paid; a refund lowers)
                            self.assertAlmostEqual(x["net"] + x["vat"], gross, 2, x)
                            p_ = vat.PERCENT.get(x["rate"], 0)
                            self.assertLessEqual(abs(x["vat"] - gross * p_ / (100 + p_)), 0.006, x)
                        # the state: filed / changed by your figures, else by the calendar
                        mine = filed.get(p["key"])
                        if mine:
                            moved = [k for k in vat.KZ if abs(mine["kz"][k] - p["kz"][k]) > 0.004]
                            self.assertEqual((p["state"], p["changed"]), ("changed" if moved else "filed", moved))
                        else:
                            self.assertEqual(p["state"], "running" if today <= last_day else "before" if not p["rows"] and (first_paid is None or last_day < first_paid)          # (an invoice of before the first payment counts there: to be filed)
                                             else "overdue" if today > due else "open")
                        # due: a working day, the first from the 10th after the period (a month later with the extension)
                        n_ = last_day.year * 12 + last_day.month + (2 if kw["extension"] else 1)
                        tenth = date((n_ - 1) // 12, (n_ - 1) % 12 + 1, 10)
                        self.assertTrue(due >= tenth and due.weekday() < 5 and due not in vat.holidays(due.year), p)
                        self.assertTrue(all(d.weekday() >= 5 or d in vat.holidays(d.year) for d in (tenth + timedelta(days=i) for i in range((due - tenth).days))))
                self.check_money_back(rows, kw, chosen, inv, today, mine_, seen)
                # each payment of a category with VAT in exactly one period, on the day its rule gives; the rest in none
                for t, what, path in rows:
                    mark = mine_.get(str(t.id), "") if what != "interest" else ""
                    if mark in vat.CHOICES:                         # (the payment's own, else its category's)
                        sd, rate = mark.split(":") if ":" in mark else ("out" if t.amount > 0 else "in", "none")
                    else:
                        sd, rate, _ = vat.choice_of(path, chosen, side[path] > 0) if what == "cat" else ("in", "none", True)
                    out = sd == "out"                                       # (yours, else by the sign of the category's sum)
                    if what == "cat" and chosen.get(path) in vat.CHOICES and mark not in vat.CHOICES:
                        self.assertEqual((sd, rate), tuple(chosen[path].split(":")) if ":" in chosen[path] else (sd, "none"))
                    counts = (what == "cat" or (what == "none" and mark in vat.CHOICES)) and rate != "none"
                    self.assertEqual(t.id in seen, counts, (t.id, what, path, rate, mark))
                    if not counts:
                        continue
                    x = seen[t.id]
                    self.assertEqual((x["mark"], x.get("also")), (mark, ("37" if x["kz"] == "66" else "50")
                                                                  if mark == "17u" and x["kz"] in ("81", "86", "66") and (x["vat"] if x["kz"] == "66" else x["net"]) < 0 else None))
                    dates = sorted(d for d in inv.get(t.id) or [] if d)
                    if rate == "svz":                               # the special prepayment: the year's last return (the year named)
                        self.assertEqual((x["day"], x["by"], x["kz"]), ("%d-12-31" % vat._year_named(t), "svz", "39"))
                        continue
                    if mark in ("17", "17u"):                       # a correction: the month paid, nothing moves it
                        self.assertEqual((x["day"], x["by"]), (t.booking_date.isoformat(), "17"))
                    elif not out and dates:
                        self.assertEqual((x["day"], x["by"], x["kz"]), (dates[-1], "invoice", "73" if rate == "13b" else "66"))
                    elif out and kw["basis"] == "soll" and x["by"] == "text":
                        self.assertEqual(x["day"][8:], "01")      # (the service a month or two before -- paid in advance: the month paid)
                        self.assertIn(t.booking_date.year * 12 + t.booking_date.month - int(x["day"][:4]) * 12 - int(x["day"][5:7]), (1, 2))
                    else:
                        self.assertEqual((x["day"], x["by"]), (t.booking_date.isoformat(), "booking"))
                    self.assertEqual(x["kz"], "73" if rate == "13b" else "66" if not out else {"19": "81", "7": "86", "free": "48"}[rate])


def rf_costs():
    import rental_form
    return rental_form.COSTS


class RentalForm(unittest.TestCase):
    """The lines of the form for letting (rental_form.py: Anlage V, a partnership's Anlage FE-V-Objekt from 2025): each payment on
    one line -- rent split as its lease has it, costs by the register, the service charges and their words, yours first --, the sum
    of the lines the tax overview's result to the cent, what is typed in whole euros in your favour; the worked examples of
    ELSTER's guide to Anlage V 2026 to the euro."""
    TODAY = date(2027, 3, 20)
    FLAT = "Vermietung\\Wohnung"

    def cfg(self, st=None, im=None, ims=None, form="asset_partnership", areas=None):
        cfg = core.merged_config({"balance": {"roles": {k: v[2] for k, v in ACCOUNTS.items()}}, "areas": areas or TurnOfYear.AREAS(form)})
        cfg["tax"].update(st or {})
        cfg["real_estate"] = ims if ims is not None else [dict({"id": "w", "name": "Wohnung", "category": self.FLAT, "area": "p"}, **(im or {}))]
        return core._shape(cfg)

    def forms(self, txs, year=2025, area="p", **kw):
        """(the answer of the page, the tax overview of the same year) -- every object's lines add up to its result."""
        import service
        import tax
        led, cfg = make_ledger(txs), self.cfg(**kw)
        app = type("A", (), {"ledger": led, "config": cfg, "keep": lambda self, name, make, files=(): make(), "letters_issued": lambda self: []})()          # (nothing kept, no letter written)
        r = service.rental_forms(app, area, year)
        json.dumps(r)
        over = next(e for e in tax.build_tax(led, cfg, date.today(), core.bereiche_for(led, cfg))["entities"] if e["uuid"] == area)
        P = (over["years"].get(str(year)) or {}).get("properties_list") or {}
        if all("Darlehen ohne Objekt" in n for n in P):                          # (a loan alone: nothing let)
            self.assertEqual((r["objects"], r.get("surplus", 0)), ([], 0))
            P = {}
        self.assertEqual(round(sum(o["result"] for o in r["objects"]), 2), round(sum(p["result"] for p in P.values()), 2))
        for o in r["objects"]:
            self.assertEqual(o["diff"], 0.0, o)
            for x in o["rows"]:
                if x["items"]:
                    self.assertAlmostEqual(sum(i["amount"] for i in x["items"]), x["amount"], 2, x)
        return r, P

    @staticmethod
    def rows(r, name=None, typed=False):
        """{line: amount} of an object (the first; name: that one)."""
        o = next(o for o in r["objects"] if name in (None, o["name"]))
        return {x["row"]: x["typed" if typed else "amount"] for x in o["rows"]}

    @staticmethod
    def lease(**kw):
        x = {"id": "l1", "tenant": "Erika Beispiel", "units": [{"name": "1. OG", "kind": "housing", "area_sqm": 60}], "start": "2020-01",
             "rents": [{"from": "2020-01", "net": 900, "utilities": 100, "heating": 50, "other": 0}], "payers": [{"iban": "DE98"}]}
        x.update(kw)
        return x

    def monthly(self, amount, cat, first=1, year=2025, n=12, acc="giro", iban="DE98", day=1, name="Erika Beispiel", purpose="Miete"):
        return [(first + m, acc, date(year, m + 1, day), amount, {"cat": cat, "iban": iban, "name": name, "purpose": purpose}) for m in range(n)]

    def test_example_of_the_guide(self):
        """A flat at 900 € and 150 € of advances a month, 200 € back from the statement of the year before; AfA 4,000 €, costs
        passed on 1,900 €, bank fees 120 €: income 12,400 €, expenses 6,020 €, surplus 6,380 €, 3,190 € each -- on the lines 15, 20,
        21, 32, 33/35, 73/75, 76/78, 83 and 85."""
        txs = self.monthly(1050.0, self.FLAT + "\\Miete") + [
            (20, "giro", date(2025, 6, 10), -200.0, {"cat": self.FLAT + "\\Nebenkostenabrechnung", "name": "Erika Beispiel", "purpose": "Guthaben 2024"}),
            (21, "giro", date(2025, 3, 10), -1100.5, {"cat": self.FLAT + "\\Wasser"}), (22, "giro", date(2025, 4, 10), -799.5, {"cat": self.FLAT + "\\Müllabfuhr"}),
            (23, "giro", date(2025, 12, 30), -120.0, {"cat": self.FLAT + "\\Kontoführung"})]
        r, P = self.forms(txs, st={"depreciation": {"Wohnung": {"2025": 4000}}}, im={"leases": [self.lease()]})
        self.assertEqual(self.rows(r), {"rent_home": 10800.0, "advances": 1800.0, "settle": -200.0, "sum_income": 12400.0, "afa_building": 4000.0,
                                        "allocable": 1900.0, "admin": 120.0, "sum_costs": 6020.0, "surplus": 6380.0})
        self.assertEqual(self.rows(r, typed=True), {k: int(v) for k, v in self.rows(r).items()})
        f = r["form"]
        self.assertEqual((f["kind"], f["name"], f["year"], f["checked"]), ("v", "Anlage V", 2025, True))
        self.assertEqual([(f["lines"][x["row"]]["line"], f["lines"][x["row"]]["kz"]) for x in r["objects"][0]["rows"]],
                         [("15", "01"), ("20", "04"), ("21", "11"), ("32", ""), ("33/35", "30"), ("73/75", "52"), ("76/78", "48"), ("83", ""), ("85", "")])
        import partners
        self.assertEqual([x["amount"] for x in partners.shares(6380.0, [{"name": "A", "share_percent": 50}, {"name": "B", "share_percent": 50}])], [3190.0, 3190.0])
        self.assertEqual(P["Wohnung"]["result"], 6380.0)
        # without its lease the advances cannot be told apart: all of it rent, and that is said
        r, _ = self.forms(txs, st={"depreciation": {"Wohnung": {"2025": 4000}}})
        self.assertEqual((self.rows(r)["rent_home"], self.rows(r).get("advances"), r["objects"][0]["no_advances"]), (12600.0, None, True))

    def test_second_example_family(self):
        """The same flat let to relatives at 270 € and 150 €: lines 19 and 22 -- 3,240 + 1,800 = 5,040; 3,000 AfA, 1,800 passed on,
        120 bank fees: 4,920, a surplus of 120."""
        lz = self.lease(rents=[{"from": "2020-01", "net": 270, "utilities": 150}])
        txs = self.monthly(420.0, self.FLAT + "\\Miete") + [(21, "giro", date(2025, 3, 10), -1800.0, {"cat": self.FLAT + "\\Wasser"}),
                                                              (23, "giro", date(2025, 12, 30), -120.0, {"cat": self.FLAT + "\\Kontoführung"})]
        r, _ = self.forms(txs, st={"depreciation": {"Wohnung": {"2025": 3000}}, "rental_rows": {"Vermietung / Wohnung / Miete": "rent_family"}},
                          im={"leases": [lz]})
        self.assertEqual(self.rows(r), {"rent_family": 3240.0, "family_advances": 1800.0, "sum_income": 5040.0, "afa_building": 3000.0,
                                        "allocable": 1800.0, "admin": 120.0, "sum_costs": 4920.0, "surplus": 120.0})
        self.assertEqual([c["own"] for c in r["objects"][0]["categories"]], [True, False, False])

    def test_rent_split_by_its_lease(self):
        """One payment by its lease: whole, the rent alone, the advances alone, a part or more of it (in proportion, to the cent), after
        a raise, paid at the end of the month before, two leases of one payer, a parking space, a shop with VAT, months of an
        earlier year, no lease of its payer."""
        import leases
        import rental_form as rf
        from types import SimpleNamespace as T
        home = leases.normalized(self.lease(rents=[{"from": "2020-01", "net": 900, "utilities": 100, "heating": 50}, {"from": "2025-07", "net": 950, "utilities": 120, "heating": 50}]))
        park = leases.normalized(self.lease(id="l2", units=[{"name": "P1", "kind": "parking"}], rents=[{"from": "2020-01", "net": 60}]))
        shop = leases.normalized(self.lease(id="l3", units=[{"name": "Laden", "kind": "commercial"}], vat="taxable", payers=[{"name": "Laden GmbH"}],
                                            rents=[{"from": "2020-01", "net": 2000, "utilities": 300}]))
        def parts(amount, lzs, day=date(2025, 3, 2), row="rent_home", named=(), rate=None, separate=False, own=False, iban="DE98", name="Erika Beispiel"):
            got = rf.rent_parts(T(amount=amount, booking_date=day, counter_iban=iban, name=name), amount, row, lzs, list(named), rate, separate, own, 2025)
            self.assertAlmostEqual(sum(v for _, v in got), amount, 2, got)
            return got
        self.assertEqual(parts(1050.0, [home]), [("rent_home", 900.0), ("advances", 150.0)])
        self.assertEqual(parts(900.0, [home]), [("rent_home", 900.0)])
        self.assertEqual(parts(150.0, [home]), [("advances", 150.0)])
        self.assertEqual(parts(500.0, [home]), [("rent_home", 428.57), ("advances", 71.43)])
        self.assertEqual(parts(500.0, [home], separate=True), [("rent_home", 500.0)])          # (the advances have a category of their own)
        self.assertEqual(parts(1050.0, [home], separate=True), [("rent_home", 900.0), ("advances", 150.0)])
        self.assertEqual(parts(1120.0, [home], day=date(2025, 6, 28)), [("rent_home", 950.0), ("advances", 170.0)])      # (July's rent, paid in June)
        self.assertEqual(parts(1050.0, [home], day=date(2025, 7, 5), named=[(2025, 6)]), [("rent_home", 900.0), ("advances", 150.0)])
        self.assertEqual(parts(1050.0, [home], named=[(2024, 11), (2024, 12)]), [("arrears", 900.0), ("advances", 150.0)])
        self.assertEqual(parts(60.0, [home, park], row="rent_home"), [("spaces", 60.0)])
        self.assertEqual(parts(1110.0, [home, park]), [("rent_home", 900.0), ("advances", 150.0), ("spaces", 60.0)])
        self.assertEqual(parts(2737.0, [shop], name="Laden GmbH Nord", iban=""), [("rent_other", 2000.0), ("advances", 300.0), ("vat_in", 437.0)])
        self.assertEqual(parts(2737.0, [shop], name="Laden GmbH", iban="", rate=19), [("rent_other", 2000.0), ("advances", 300.0), ("vat_in", 437.0)])
        self.assertEqual(parts(2737.0, [shop], name="Laden GmbH", iban="", rate=0), [("rent_other", 2380.0), ("advances", 357.0)])     # (no VAT in it by the return)
        self.assertEqual(parts(119.0, [home], iban="DE1", name="Fremd", rate=19), [("rent_home", 100.0), ("vat_in", 19.0)])
        self.assertEqual(parts(700.0, [home], iban="DE1", name="Fremd"), [("rent_home", 700.0)])
        # paid back: off the lines it came in on -- a returned debit whole, a part of it in proportion
        self.assertEqual(parts(-1050.0, [home]), [("rent_home", -900.0), ("advances", -150.0)])
        self.assertEqual(parts(-500.0, [home]), [("rent_home", -428.57), ("advances", -71.43)])
        self.assertEqual(parts(-300.0, [home], iban="DE1", name="Fremd"), [("rent_home", -300.0)])
        # a category for the parking space holds its rent alone, whatever else the lease lets
        both = leases.normalized(self.lease(units=[{"name": "1. OG", "kind": "housing"}, {"name": "P1", "kind": "parking"}]))
        self.assertEqual(parts(50.0, [both], row="spaces"), [("spaces", 50.0)])
        self.assertEqual(parts(60.0, [both, park], row="spaces"), [("spaces", 60.0)])
        self.assertEqual(parts(119.0, [shop], row="spaces", name="Laden GmbH", iban=""), [("spaces", 100.0), ("vat_in", 19.0)])
        self.assertEqual(parts(1050.0, [home], row="rent_family", own=True), [("rent_family", 900.0), ("family_advances", 150.0)])
        ended = leases.normalized(self.lease(end="2024-12"))
        self.assertEqual(parts(1050.0, [ended]), [("rent_home", 900.0), ("advances", 150.0)])          # (paid after its end: as its last month)

    def test_lines_by_words(self):
        """Kontor's line for a category by the words below its property's: what brings money in, what costs."""
        import rental_form as rf
        for rel, brings, want in (
                ("miete", True, "rent_home"), ("mieteinnahmen gewerbe", True, "rent_other"), ("miete laden", True, "rent_other"), ("garage", True, "spaces"),
                ("miete stellplaetze", True, "spaces"), ("nebenkosten", True, "advances"), ("heizkostenvorauszahlung", True, "advances"), ("wasser", True, "advances"),
                ("nebenkostennachzahlung", True, "settle"), ("nachzahlung nebenkosten", True, "settle"), ("miete / nebenkostenabrechnung", True, "settle"),
                ("nebenkostenerstattung", False, "settle"), ("erstattung an mieter", False, "settle"), ("versicherungsleistung", True, "other_income"), ("zuschuss kfw", True, "other_income"),
                ("miete angehoerige", True, "rent_family"), ("umsatzsteuer", True, "vat_refund"), ("umsatzsteuer", False, "vat_out"), ("grundsteuer finanzamt", False, "allocable"),
                ("grundsteuer", False, "allocable"), ("gebaeudeversicherung", False, "allocable"), ("hausgeld", False, "allocable"), ("strom", False, "allocable"),
                ("nebenkosten", False, "allocable"), ("hausverwaltung", False, "admin"), ("kontofuehrung", False, "admin"), ("reparaturen", False, "upkeep"),
                ("miete und nebenkosten", True, "rent_home"), ("miete inkl. nk", True, "rent_home"), ("miete / nebenkosten", True, "advances"), ("gartenwohnung / miete", True, "rent_home"),
                ("wohnung wasserstrasse / miete", True, "rent_home"), ("gartenwohnung", True, "rent_home"), ("wasserstrasse 5", True, "rent_home"), ("garage / miete", True, "spaces"),
                ("wohnung mit stellplatz / miete", True, "rent_home"), ("wohnung 1 / stellplatz", True, "spaces"), ("mietvorauszahlung", True, "rent_home"), ("untermiete", True, "rent_home"),
                ("gartenwohnung / reparatur", False, "upkeep"), ("reparatur heizung", False, "upkeep"), ("instandhaltung / heizung", False, "upkeep"), ("wartung heizung", False, "allocable"),
                ("wartung", False, "upkeep"), ("hausgeld / verwaltung", False, "admin"), ("hausgeld verwaltung", False, "allocable"), ("nebenkosten / sonstiges", False, "allocable"),
                ("nebenkosten / erstattung", False, "settle"), ("darlehenszinsen", False, "interest"), ("erbbauzinsen", False, "interest"), ("disagio", False, "interest"), ("grundschuld notar", False, "finance"),
                ("bereitstellungszinsen", False, "finance"), ("leibrente", False, "annuity"), ("steuerberatung", False, "other_costs"), ("fahrtkosten", False, "other_costs"), ("", False, "other_costs")):
            self.assertEqual(rf.proposed(rel, brings), want, (rel, brings))
        self.assertEqual(rf.proposed("miete", True, home=False), "rent_other")
        self.assertEqual(rf.proposed("miete wohnung", True, home=False), "rent_home")
        # ... what the property's service charges say of a cost comes first
        self.assertEqual([rf.proposed("hausmeister", False, cat={"kind": k}) for k in ("14", "admin", "upkeep", "")], ["allocable", "admin", "upkeep", "other_costs"])
        self.assertEqual((rf.proposed("heizkostenabrechnung", False, cat={"kind": "4"}), rf.proposed("heizkostenabrechnung", False)), ("allocable", "settle"))
        self.assertEqual(rf.proposed("nebenkosten", True, cat={"kind": "admin"}), "advances")         # (a kind is said of costs)
        self.assertEqual(rf.proposed("miete", True, what="vat"), "vat_refund")
        self.assertEqual(rf.chosen("A / B / C", {"A": "admin", "A / B": "upkeep", "A / B / C": "unknown"}), "upkeep")
        self.assertEqual((rf.chosen("A / B", None), rf.chosen("X", {"A": "admin"})), ("", ""))

    def test_register_lines(self):
        """With a register: the building's AfA (line 33/35), a kitchen over ten years (42/45), a small asset at once under other costs, upkeep
        at once (55) and spread over five years -- its whole (57), this year's share (58/60), the shares of the years before by their
        year --, financing apart from the purchase (49/51), a loan's interest (46/48)."""
        txs = [(1, "giro", date(2024, 1, 5), -200000.0, {"cat": self.FLAT + "\\Kaufpreis"}), (2, "giro", date(2025, 2, 1), -6000.0, {"cat": self.FLAT + "\\Einbauküche"}),
               (3, "giro", date(2025, 2, 3), -300.0, {"cat": self.FLAT + "\\Möbel"}), (4, "giro", date(2025, 3, 1), -5000.0, {"cat": self.FLAT + "\\Instandhaltung"}),
               (5, "giro", date(2025, 4, 1), -250.0, {"cat": self.FLAT + "\\Instandhaltung"}), (6, "giro", date(2024, 9, 1), -1000.0, {"cat": self.FLAT + "\\Instandhaltung"}),
               (7, "giro", date(2024, 1, 9), -1800.0, {"cat": self.FLAT + "\\Kaufnebenkosten\\Notar"}), (8, "giro", date(2025, 5, 9), -90.0, {"cat": self.FLAT + "\\Bereitstellungszinsen"}),
               (9, "darl", date(2025, 6, 30), -1234.56, {"purpose": "Zinsen", "name": "Bank"}), (10, "giro", date(2025, 1, 2), 900.0, {"cat": self.FLAT + "\\Miete"})]
        dep = {"share": 75, "completed": 1990, "housing": True, "tx": {"4": {"years": 5}, "6": {"years": 2}}}
        r, P = self.forms(txs, im={"depreciation": dep, "loan_accounts": {"1": "darl"}})
        self.assertEqual(self.rows(r), {"rent_home": 900.0, "sum_income": 900.0, "afa_building": 3027.0, "afa_assets": 550.0, "interest": 1234.56, "finance": 90.0, "upkeep": 250.0,
                                        "spread_total": 5000.0, "spread_now": 1000.0, "spread_1": 500.0, "other_costs": 300.0, "sum_costs": 6951.56, "surplus": -6051.56})
        self.assertEqual(self.rows(r, typed=True)["interest"], 1235)
        self.assertEqual((self.rows(r, typed=True)["sum_costs"], self.rows(r, typed=True)["surplus"]), (6952, -6052))
        f = r["form"]["lines"]
        self.assertEqual([f[k]["line"] for k in ("afa_assets", "interest", "finance", "upkeep", "spread_total", "spread_now", "spread_1", "other_costs")],
                         ["42/45", "46/48", "49/51", "55", "57", "58/60", "70/72", "80/82"])
        self.assertEqual((f["spread_1"]["name"], f["spread_4"]["name"], f["upkeep"]["name"][:4]), ("Erhaltungsaufwendungen aus 2024", "Erhaltungsaufwendungen aus 2021", "2025"))
        r24, _ = self.forms(txs, 2024, im={"depreciation": dep, "loan_accounts": {"1": "darl"}})
        self.assertEqual((self.rows(r24)["spread_total"], self.rows(r24)["spread_now"]), (1000.0, 500.0))
        self.assertEqual(self.rows(self.forms(txs, 2026, im={"depreciation": dep})[0]).get("spread_1"), 1000.0)          # (no booking that year: its share all the same)

    def test_owners_association(self):
        """Hausgeld 300 € a month, 3,600 € in the year: by the annual statement 700 not passed on, 900 paid into the reserve, 450 spent
        from it on upkeep -- 2,000 passed on, 700 of administration, 450 of upkeep, and the tax overview's result with it; more
        reserve than was paid: never more than that. A category of its own for the reserve never counts."""
        txs = self.monthly(-300.0, self.FLAT + "\\Hausgeld", name="WEG", iban="") + [(30, "giro", date(2025, 1, 2), 9000.0, {"cat": self.FLAT + "\\Miete"})]
        plain, P0 = self.forms(txs)
        self.assertEqual((self.rows(plain)["allocable"], P0["Wohnung"]["result"], P0["Wohnung"]["hoa"]), (3600.0, 5400.0, {"admin": 0.0, "reserve": 0.0, "used": 0.0}))
        hoa = {"hoa": {"p": {"Wohnung": {"2025": {"admin": 700, "reserve": 900, "used": 450}}}}}
        r, P = self.forms(txs, st=hoa)
        self.assertEqual({k: v for k, v in self.rows(r).items() if k not in ("rent_home", "sum_income")},
                         {"upkeep": 450.0, "allocable": 2000.0, "admin": 700.0, "sum_costs": 3150.0, "surplus": 5850.0})
        self.assertEqual((P["Wohnung"]["result"], P["Wohnung"]["kinds"]["Hausgeld"], P["Wohnung"]["kinds"]["Aus der Erhaltungsrücklage bezahlt"]), (5850.0, -2700.0, -450.0))
        self.assertEqual((P["Wohnung"]["income_sum"], P["Wohnung"]["deductible_costs"]), (9000.0, -3150.0))
        r, P = self.forms(txs, st={"hoa": {"p": {"Wohnung": {"2025": {"admin": 700, "reserve": 99999}}}}})
        self.assertEqual((self.rows(r).get("allocable"), self.rows(r)["sum_costs"], P["Wohnung"]["hoa"]), (None, 0.0, {"admin": 0.0, "reserve": 3600.0, "used": 0.0}))
        self.assertEqual(self.forms(txs, 2024, st=hoa)[0]["objects"], [])                      # (another year: untouched)
        r, _ = self.forms(txs, st=dict(hoa, rental_rows={"Vermietung / Wohnung / Hausgeld": "admin"}))          # (on the line you chose: the reserve off that one)
        self.assertEqual((self.rows(r).get("allocable"), self.rows(r)["admin"], self.rows(r)["sum_costs"]), (None, 2700.0, 3150.0))
        own = txs + self.monthly(-50.0, self.FLAT + "\\Instandhaltungsrücklage", first=40, name="WEG", iban="")
        r, P = self.forms(own)
        self.assertEqual((self.rows(r)["sum_costs"], P["Wohnung"]["result"]), (3600.0, 5400.0))

    def test_owners_association_beside_the_object(self):
        """Hausgeld booked for the whole partnership beside its single property: what you enter there counts for it, the object's own
        payments first; with two properties it is of none of them. An object of that name in another area keeps its own figures."""
        rent = (30, "kk", date(2025, 1, 2), 12000.0, {"cat": self.FLAT + "\\Miete"})
        txs = self.monthly(-300.0, "Hausgeld", name="WEG", iban="", acc="kk") + [rent]
        ims = [{"id": "w", "name": "Wohnung", "category": self.FLAT, "area": "m"}]
        st = {"hoa": {"m": {"Wohnung": {"2025": {"admin": 700, "reserve": 900, "used": 50}}}}}
        r, P = self.forms(txs, area="m", ims=ims, st=st)
        self.assertEqual([o["name"] for o in r["objects"]], ["Wohnung"])
        self.assertEqual({k: v for k, v in self.rows(r).items() if k in rf_costs()}, {"allocable": 2000.0, "admin": 700.0, "upkeep": 50.0})
        self.assertEqual((P["(allgemein)"]["hoa"], P["Wohnung"]["hoa"], r["surplus"]),
                         ({"admin": 700.0, "reserve": 900.0, "used": 0.0}, {"admin": 0.0, "reserve": 0.0, "used": 50.0}, 9250))
        mixed = txs + [(31, "kk", date(2025, 2, 2), -500.0, {"cat": self.FLAT + "\\Hausgeld", "name": "WEG"})]
        r, P = self.forms(mixed, area="m", ims=ims, st=st)
        self.assertEqual([(P[n]["hoa"]["reserve"], P[n]["hoa"]["admin"]) for n in ("Wohnung", "(allgemein)")], [(500.0, 0.0), (400.0, 700.0)])
        self.assertEqual({k: v for k, v in self.rows(r).items() if k in rf_costs()}, {"allocable": 2500.0, "admin": 700.0, "upkeep": 50.0})
        two = txs + [(32, "kk", date(2025, 2, 2), 700.0, {"cat": "Vermietung\\Lindenhof\\Miete"})]
        r, P = self.forms(two, area="m", ims=ims, st=st)
        self.assertEqual((self.rows(r, "(allgemein)")["allocable"], self.rows(r, "Wohnung")["upkeep"]), (3600.0, 50.0))
        # one bill of the partnership's flat paid privately: its statement and its calculation's AfA do not count there a second time
        both = txs + [(33, "giro", date(2025, 3, 3), -50.0, {"cat": self.FLAT + "\\Grundsteuer"})]
        r, P = self.forms(both, area="p", ims=ims, st=st)
        self.assertEqual((self.rows(r)["sum_costs"], r["surplus"]), (50.0, -50))

    def test_categories_of_two_levels(self):
        """"Vermietung / Hausgeld": no object named -- the second level says what a payment was for, as the third does with one."""
        cats = [("Miete", 9000.0), ("Nebenkosten", 1500.0), ("Hausgeld", -3600.0), ("Grundsteuer", -400.0), ("Reparatur", -250.0), ("Instandhaltungsrücklage", -600.0)]
        txs = [(i, "giro", date(2025, 3, 1 + i), a, {"cat": "Vermietung\\" + c}) for i, (c, a) in enumerate(cats, 1)]
        r, P = self.forms(txs, ims=[], st={"hoa": {"p": {"(allgemein)": {"2025": {"reserve": 600}}}}})
        self.assertEqual(self.rows(r), {"rent_home": 9000.0, "advances": 1500.0, "sum_income": 10500.0, "allocable": 3400.0, "upkeep": 250.0, "sum_costs": 3650.0, "surplus": 6850.0})
        self.assertEqual((r["objects"][0]["association"], P["(allgemein)"]["result"]), (True, 6850.0))

    def test_afa_of_a_calculation(self):
        """The AfA of a property's active calculation stands on its line as on the tax overview (both read the same one) -- in the area of
        its property alone: a bill of the partnership's flat paid from your own account does not write it off a second time."""
        import service
        import tax
        calc = {"id": "k", "name": "Plan", "active": True, "inputs": {"name": "Wohnung", "purchase_price": 300000, "transfer_date": "2026-01-01", "rent": {"net_rent_month": 900}}}
        im = {"id": "w", "name": "Wohnung", "category": self.FLAT, "area": "m", "calcs": [calc]}
        txs = [(1, "kk", date(2027, 1, 5), 900.0, {"cat": self.FLAT + "\\Miete"}), (2, "giro", date(2027, 1, 6), -50.0, {"cat": self.FLAT + "\\Grundsteuer"})]
        led = make_ledger(txs)
        for area, afa in (("m", True), ("p", False)):
            for mine in ("m", ""):                                              # (without an area of its own: in each, as before)
                cfg = self.cfg(ims=[dict(im, area=mine)])
                res = core.immo_results(cfg, date.today())
                self.assertNotIn("error", res["w"])
                y = next(j["year"] for j in res["w"]["years"] if j["depreciation"] and j["year"] >= 2027)
                self.assertEqual(y, 2027)
                over = tax.build_tax(led, cfg, date.today(), core.bereiche_for(led, cfg), None, core.immo_afa_map(cfg, res))
                P = next(e for e in over["entities"] if e["uuid"] == area)["years"][str(y)]["properties_list"]["Wohnung"]
                r = service.rental_forms(type("A", (), {"ledger": led, "config": cfg, "keep": lambda self, name, make, files=(): make(), "letters_issued": lambda self: []})(), area, y)
                self.assertEqual((r["result"], P["depreciation"] > 0), (P["result"], afa or not mine), (area, mine))
                self.assertEqual(self.rows(r).get("afa_building", 0.0), P["depreciation"], (area, mine))

    def test_partnership_with_vat(self):
        """A partnership with two properties and the option to tax: from 2025 on its own form (Anlage FE-V-Objekt), one per property;
        VAT received on its line, paid to and refunded by the tax office each on its own, the input tax in the costs named; its own costs
        apart (still to be shared out), the surplus among its partners to the cent."""
        areas = TurnOfYear.AREAS()
        areas[1]["partners"] = [{"name": "Anna", "share_percent": 33.33}, {"name": "Bernd", "share_percent": 33.33}, {"name": "Clara", "share_percent": 33.34}]
        shop = self.lease(units=[{"name": "Laden", "kind": "commercial"}], vat="taxable", rents=[{"from": "2020-01", "net": 2000, "utilities": 300}])
        ims = [{"id": "a", "name": "Parkweg", "category": "Vermietung\\Parkweg", "area": "m", "leases": [shop]}, {"id": "b", "name": "Lindenhof", "category": "Vermietung\\Lindenhof", "area": "m"}]
        txs = self.monthly(2737.0, "Vermietung\\Parkweg\\Miete", acc="kk") + [
            (20, "kk", date(2025, 2, 10), -400.0, {"cat": "Umsatzsteuer", "name": "Finanzamt"}), (21, "kk", date(2025, 5, 10), 150.0, {"cat": "Umsatzsteuer", "name": "Finanzamt"}),
            (22, "kk", date(2025, 3, 3), -1190.0, {"cat": "Vermietung\\Parkweg\\Reparatur"}), (23, "kk", date(2025, 3, 4), -500.0, {"cat": "Vermietung\\Lindenhof\\Grundsteuer"}),
            (24, "kk", date(2025, 3, 5), 7000.0, {"cat": "Vermietung\\Lindenhof\\Miete"}), (25, "kk", date(2025, 7, 1), -238.0, {"cat": "Steuerberatung"})]
        st = {"vat": {"m": {"mode": "monthly"}}, "vat_rates": {"Vermietung / Lindenhof / Miete": "out:free"}}
        r, _ = self.forms(txs, area="m", st=st, ims=ims, areas=areas)
        self.assertEqual((r["form"]["name"], [o["name"] for o in r["objects"]], [o["open"] for o in r["objects"]]), ("Anlage FE-V-Objekt", ["Lindenhof", "Parkweg", "(allgemein)"], [False, False, True]))
        self.assertEqual(self.rows(r, "Parkweg"), {"rent_other": 24000.0, "advances": 3600.0, "vat_in": 5244.0, "sum_income": 32844.0, "upkeep": 1190.0, "sum_costs": 1190.0,
                                                   "input_vat": 190.0, "surplus": 31654.0})
        self.assertEqual(self.rows(r, "Lindenhof"), {"rent_home": 7000.0, "sum_income": 7000.0, "allocable": 500.0, "sum_costs": 500.0, "surplus": 6500.0})
        self.assertEqual(self.rows(r, "(allgemein)"), {"vat_refund": 150.0, "sum_income": 150.0, "vat_out": 400.0, "other_costs": 238.0, "sum_costs": 638.0, "input_vat": 38.0, "surplus": -488.0})
        self.assertEqual((r["result"], r["surplus"], sum(x["amount"] for x in r["partners"])), (37666.0, 37666, 37666.0))
        self.assertEqual([x["amount"] for x in r["partners"]], [12554.08, 12554.08, 12557.84])
        # with one property its own costs are the property's; before 2025 a partnership fills in Anlage V
        one = [t for t in txs if "Lindenhof" not in t[4]["cat"]]
        r, _ = self.forms(one, area="m", st=st, ims=ims[:1], areas=areas)
        self.assertEqual(([o["name"] for o in r["objects"]], self.rows(r)["surplus"], self.rows(r)["input_vat"]), (["Parkweg"], 31166.0, 228.0))
        self.assertEqual(self.forms(one, 2024, area="m", st=st, ims=ims[:1], areas=areas)[0]["form"]["name"], "Anlage V")
        # a business has a profit, no income from letting; an unknown area: none
        self.assertEqual(self.forms([], area="m", form="trading_partnership")[0]["form"], None)
        import service
        self.assertIsNone(service.rental_forms(type("A", (), {"ledger": make_ledger([]), "config": self.cfg()})(), "nirgends", 2025))

    def test_refunds_and_statement_by_text(self):
        """A cost's refund beyond what was paid is income of the year (line 31), of the costs passed on it stays theirs (as the guide
        has it); a statement's balance paid under the rent's category goes to its line by its text; an insurance's payment."""
        txs = [(1, "giro", date(2024, 5, 1), -300.0, {"cat": self.FLAT + "\\Hausverwaltung"}), (2, "giro", date(2025, 5, 1), 80.0, {"cat": self.FLAT + "\\Hausverwaltung"}),
               (3, "giro", date(2024, 5, 1), -900.0, {"cat": self.FLAT + "\\Grundsteuer"}), (4, "giro", date(2025, 5, 1), 60.0, {"cat": self.FLAT + "\\Grundsteuer"}),
               (5, "giro", date(2025, 6, 1), 210.0, {"cat": self.FLAT + "\\Miete", "purpose": "Nachzahlung Nebenkosten 2024"}), (6, "giro", date(2025, 6, 2), 800.0, {"cat": self.FLAT + "\\Miete"}),
               (7, "giro", date(2025, 6, 3), -90.0, {"cat": self.FLAT + "\\Miete", "purpose": "Guthaben Nebenkostenabrechnung 2024"})]
        r, _ = self.forms(txs)
        self.assertEqual(self.rows(r), {"rent_home": 800.0, "settle": 120.0, "other_income": 80.0, "sum_income": 1000.0, "allocable": -60.0, "sum_costs": -60.0, "surplus": 1060.0})

    def test_forms_of_each_year(self):
        """Each year's form: its lines once each in its order, the years between 2023 (one line fewer) and 2026; another year the nearest
        one, "ungeprüft"; a partnership's form of 2025 as printed, what the guide of 2026 does not name marked line by line."""
        import rental_form as rf
        for kind, years in rf.FORMS.items():
            for y, f in years.items():
                self.assertEqual(set(f["lines"]), set(rf.ORDER), (kind, y))
                firsts = [f["lines"][k][0][0] for k in rf.form("private" if kind == "v" else "asset_partnership", y)["order"]]
                self.assertEqual(firsts, sorted(firsts), (kind, y))
                self.assertEqual(len(set(firsts)), len(firsts), (kind, y))
                self.assertEqual([k for k in rf.form("private" if kind == "v" else "asset_partnership", y)["order"] if k != "input_vat"], [k for k in rf.ORDER if k != "input_vat"])
                self.assertTrue(f["source"])
        self.assertEqual([rf.form("private", y)["lines"]["interest"]["line"] for y in (2023, 2024, 2025, 2026)], ["45/47", "46/48", "46/48", "46/48"])
        self.assertEqual([rf.form("private", y)["lines"]["surplus"]["line"] for y in (2023, 2024)], ["84", "85"])
        for y, want in ((2022, (2023, False)), (2015, (2023, False)), (2023, (2023, True)), (2026, (2026, True)), (2027, (2026, False)), (2099, (2026, False))):
            f = rf.form("private", y)
            self.assertEqual(((f["year"], f["checked"]), any(x["checked"] for x in f["lines"].values())), (want, want[1]), y)
        fe = rf.form("asset_partnership", 2025)
        self.assertEqual((fe["kind"], fe["lines"]["rent_home"]), ("fe", {"line": "13", "kz": "110", "name": rf.NAMES["rent_home"], "checked": True}))
        self.assertTrue(all(x["checked"] for x in fe["lines"].values()))
        self.assertEqual({k: (fe["lines"][k]["line"], fe["lines"][k]["kz"]) for k in ("vat_refund", "sum_income", "upkeep", "spread_total", "spread_now", "spread_4", "spread_1", "sum_costs", "surplus", "input_vat")},
                         {"vat_refund": ("26", "121"), "sum_income": ("30", ""), "upkeep": ("53", "147"), "spread_total": ("55", "149"), "spread_now": ("56/58", "150"), "spread_4": ("59/61", ""),
                          "spread_1": ("68/70", ""), "sum_costs": ("82", ""), "surplus": ("85", "199"), "input_vat": ("86", "197")})
        self.assertEqual((fe["lines"]["spread_4"]["name"], fe["lines"]["spread_1"]["name"]), ("Erhaltungsaufwendungen aus 2021", "Erhaltungsaufwendungen aus 2024"))
        later = rf.form("asset_partnership", 2026)          # (its guide names the lines, not all of them, and no numbers)
        self.assertEqual([k for k in rf.ORDER if not later["lines"][k]["checked"]], [k for k in rf.ORDER if k in rf.FORMS["fe"][2026]["assumed"]])
        self.assertEqual({k: x["line"] for k, x in later["lines"].items()}, {k: x["line"] for k, x in fe["lines"].items()})
        self.assertEqual({x["kz"] for x in later["lines"].values()}, {""})
        self.assertFalse(any(x["checked"] for x in rf.form("asset_partnership", 2027)["lines"].values()))
        self.assertTrue(all(u.startswith("https://www.elster.de/") for u in rf.ELSTER_URL.values()))
        self.assertEqual({r for v in rf.CHOICES.values() for r in v} - set(rf.INCOME) - set(rf.COSTS), set())
        self.assertEqual(rf.typed({"rent_home": 10.99, "settle": -0.01, "admin": 10.01, "allocable": -5.5, "input_vat": 3.99}),
                         {"rent_home": 10, "settle": -1, "admin": 11, "allocable": -5, "input_vat": 3, "sum_income": 9, "sum_costs": 6, "surplus": 3})
        self.assertEqual(rf.split(100.0, [("a", 1), ("b", 1), ("c", 1)]), [("a", 33.34), ("b", 33.33), ("c", 33.33)])

    def test_settings_kept_clean(self):
        """Your lines and what the association's statement says: only what Kontor knows is kept; a renamed category takes its line
        along; your amounts are never in a package."""
        cfg = core._shape(core.merged_config({"tax": {"rental_rows": {"A\\B": "admin", "C": "unknown", "D": 3, "": "admin", "E": "afa_building"},
                                                      "hoa": {"p": {"Wohnung": {"2025": {"reserve": 12.345, "used": -1, "admin": True}, "x": {"reserve": 5}, "2024": {"used": "7"}},
                                                                    "Haus": {"2025": {"reserve": 10 ** 400, "used": float("nan"), "admin": float("inf")}}, "B": 7}, "m": 3}}}))
        self.assertEqual((cfg["tax"]["rental_rows"], cfg["tax"]["hoa"]), ({"A / B": "admin"}, {"p": {"Wohnung": {"2025": {"reserve": 12.35}}}}))
        kz = dict.fromkeys(("81", "86", "48", "66", "83"), 0)
        filed = core._shape(core.merged_config({"tax": {"vat_filed": {"m": {"2025-01": {"at": "2025-02-10", "kz": dict(kz, **{"81": 10 ** 400})}, "2025-02": {"at": "2025-03-10", "kz": kz}}}}}))
        self.assertEqual(list(filed["tax"]["vat_filed"]["m"]), ["2025-02"])
        for junk in ([], "x", 3):
            c = core._shape(core.merged_config({"tax": {"rental_rows": junk, "hoa": junk}}))
            self.assertEqual((c["tax"]["rental_rows"], c["tax"]["hoa"]), ({}, {}))
        got = core.follow_categories({"tax": {"rental_rows": {"A / B": "admin", "Z": "upkeep"}}}, [{"uuid": "1", "path": "A\\B"}, {"uuid": "2", "path": "Z"}],
                                     [{"uuid": "1", "path": "A\\Neu"}, {"uuid": "2", "path": "Z"}])
        self.assertEqual(got["tax"]["rental_rows"], {"A / Neu": "admin", "Z": "upkeep"})
        self.assertIn("hoa", core.KEPT_TAX)

    def test_a_renamed_object_keeps_its_figures(self):
        """An object renamed in MoneyMoney -- a property's branch wherever it stands, or the level below the rental category --: its AfA,
        its loans and its association's statement go with it; two names swapped each with theirs; a name another property still has
        stays with that one; a kind renamed below it, a branch only moved: nothing changes."""
        cats = lambda *paths: [{"uuid": str(i), "path": p} for i, p in enumerate(paths)]
        def go(old, new, ims=()):
            cfg = {"tax": {"depreciation": {"Wohnung": {"2025": 4000}, "Haus": 100}, "property_loans": {"darl": "Wohnung", "_note": "Wohnung"},
                           "hoa": {"p": {"Wohnung": {"2025": {"reserve": 900}}}, "m": {"Haus": {"2025": {"used": 5}}}}},
                   "real_estate": [dict(id=str(i), name="x", category=c) for i, c in enumerate(ims)]}
            got = core.follow_categories(cfg, cats(*old), cats(*new))
            return None if got is None else (got["tax"]["depreciation"], got["tax"]["property_loans"], got["tax"]["hoa"])
        flat = "Vermietung\\Wohnung"
        want = ({"Parkallee": {"2025": 4000}, "Haus": 100}, {"darl": "Parkallee", "_note": "Wohnung"}, {"p": {"Parkallee": {"2025": {"reserve": 900}}}, "m": {"Haus": {"2025": {"used": 5}}}})
        self.assertEqual(go([flat, flat + "\\Miete"], ["Vermietung\\Parkallee", "Vermietung\\Parkallee\\Miete"]), want)
        self.assertEqual(go(["Immobilien\\GbR\\Wohnung"], ["Immobilien\\GbR\\Parkallee"], ims=["Immobilien\\GbR\\Wohnung"]), want)
        got = go([flat, "Vermietung\\Haus"], ["Vermietung\\Haus", flat])
        self.assertEqual((got[0], got[2]), ({"Haus": {"2025": 4000}, "Wohnung": 100}, {"p": {"Haus": {"2025": {"reserve": 900}}}, "m": {"Wohnung": {"2025": {"used": 5}}}}))
        self.assertIsNone(go(["A\\Wohnung", "B\\Wohnung"], ["A\\Neu", "B\\Wohnung"], ims=["B\\Wohnung"]))
        same = go(["A\\Wohnung", "B\\Wohnung"], ["A\\Neu", "B\\Wohnung"], ims=["A\\Wohnung", "B\\Wohnung"])
        self.assertEqual((sorted(same[0]), same[1]["darl"], sorted(same[2]["p"])), (["Haus", "Wohnung"], "Wohnung", ["Wohnung"]))
        self.assertIsNone(go([flat, flat + "\\Miete"], [flat, flat + "\\Kaltmiete"]))
        self.assertEqual(go(["A\\Wohnung"], ["B\\Wohnung"], ims=["A\\Wohnung"])[2]["p"], {"Wohnung": {"2025": {"reserve": 900}}})

    def test_random_rental_forms(self):
        """Random objects, leases, categories, registers, statements of the association, marks: every object's lines add up to the tax
        overview's result to the cent, each payment's parts to it; nothing negative that cannot be; the typed sums are the lines'."""
        import rental_form as rf
        cats = ["Miete", "Kaltmiete", "Nebenkosten", "Garage", "Hausgeld", "Grundsteuer", "Wasser", "Hausverwaltung", "Reparatur", "Einbauküche", "Kaufpreis", "Kaufnebenkosten\\Notar",
                "Zinsen", "Umsatzsteuer", "Kaution", "Instandhaltungsrücklage", "Nebenkostenabrechnung", "Versicherung", "Sonstiges", "Bereitstellungszinsen", "Tilgung", "Verkauf"]
        incomes = {"Miete", "Kaltmiete", "Nebenkosten", "Garage", "Verkauf"}
        for seed in F.fuzz_seeds("Anlage V"):
            rnd = random.Random("Anlage V %s" % seed)
            area, acc = rnd.choice([("p", "giro"), ("m", "kk")])
            names = rnd.sample(["Wohnung", "Parkweg", "Lindenhof"], rnd.randrange(1, 4))
            lz = lambda i: self.lease(id="l%d" % i, units=rnd.choice([[], [{"name": "a", "kind": k}] , [{"name": "a", "kind": k}, {"name": "b", "kind": "parking"}]]),
                                      start="2024-0%d" % rnd.randrange(1, 9), end=rnd.choice(["", "", "2025-10"]), vat=rnd.choice(["exempt", "taxable"]) if k == "commercial" else "exempt",
                                      rents=[{"from": "2024-01", "net": rnd.randrange(1, 200000) / 100, "utilities": rnd.choice([0, rnd.randrange(0, 40000) / 100]), "heating": rnd.choice([0, 55.5])}],
                                      payers=[{"iban": "DE9%d" % rnd.randrange(0, 3)}])
            ims = []
            for i, n in enumerate(names):
                if rnd.random() < 0.15:
                    continue                                                     # (an object by its category alone)
                ls = []
                for j in range(rnd.randrange(0, 3)):
                    k = rnd.choice(["housing", "commercial", "parking", "storage"])
                    ls.append(lz(j))
                im = {"id": "w%d" % i, "name": n, "category": "Vermietung\\" + n, "area": rnd.choice([area, area, ""]), "leases": ls}
                if rnd.random() < 0.6:
                    im["depreciation"] = {"share": rnd.choice([70, 85.5]), "completed": rnd.choice([1920, 1990, 2024]), "housing": rnd.random() < 0.7, "tx": {}}
                if rnd.random() < 0.3:
                    im["charges"] = {"cats": {"Vermietung / %s / %s" % (n, c): {"kind": rnd.choice(["1", "17", "admin", "upkeep", ""]), "key": "area"} for c in ("Grundsteuer", "Hausverwaltung", "Sonstiges")}}
                ims.append(im)
            txs = []
            for n_ in range(1, rnd.randrange(2, 90)):
                obj, c = rnd.choice(names), rnd.choice(cats)
                day = date(2024, 1, 1) + timedelta(days=rnd.randrange(0, 1096))
                leaves = [x for im in ims if im["name"] == obj for x in im["leases"]]
                amount = round((1 if c in incomes else -1) * rnd.choice([1, 1, 1, 1, -1]) * rnd.uniform(0.01, 9000), 2) or 0.01
                if leaves and c == "Miete" and rnd.random() < 0.6:
                    r0 = rnd.choice(leaves)["rents"][0]
                    amount = round(rnd.choice([r0["net"], r0["net"] + r0["utilities"] + r0["heating"], (r0["net"] + r0["utilities"] + r0["heating"]) * 1.19]), 2) or 0.01
                txs.append((n_, acc, day, amount, {"cat": rnd.choice(["Vermietung\\%s\\%s" % (obj, c)] * 8 + ["Vermietung\\Gebühren", "Vermietung\\Hausgeld", "Vermietung\\Nebenkosten", "Hausgeld", "Umsatzsteuer", "Steuerberatung", ""]),
                                                     "iban": rnd.choice(["DE90", "DE91", "DE92", ""]), "name": "Zahler",
                                                     "purpose": rnd.choice(["", "", "Miete %02d/%d" % (day.month, day.year), "Miete 11/2023", "Nachzahlung Nebenkosten 2024"])}))
                im = next((x for x in ims if x["name"] == obj), None)
                if im and im.get("depreciation") and c == "Reparatur" and rnd.random() < 0.5:
                    im["depreciation"]["tx"][str(n_)] = {"years": rnd.randrange(2, 6)}
            for i in range(rnd.randrange(0, 4)):
                txs.append((200 + i, "darl" if acc == "giro" else "vd", date(2025, 1 + i, 28), -round(rnd.uniform(1, 900), 2), {"purpose": "Zinsen", "name": "Bank"}))
            st = {"rental_rows": {"Vermietung / %s / %s" % (rnd.choice(names), c): rnd.choice(rf.CHOICES["in"] + rf.CHOICES["out"] + ("junk",)) for c in cats if rnd.random() < 0.12},
                  "hoa": {area: {n: {str(y): {k: round(rnd.uniform(0, 4000), 2) for k in ("admin", "reserve", "used") if rnd.random() < 0.7} for y in (2024, 2025)}
                                 for n in names + ["(allgemein)"] if rnd.random() < 0.5}},
                  "depreciation": {n: {"2025": rnd.choice([0, 1234.56])} for n in names if rnd.random() < 0.2}}
            if area == "m" and rnd.random() < 0.6:
                st["vat"] = {"m": {"mode": "monthly"}}
                st["vat_of"] = {str(rnd.randrange(1, 90)): rnd.choice(["in:19", "out:7", "none", "in:13b", "17"]) for _ in range(5)}
            with self.subTest(seed=seed), F.case(seed):
                for year in (2024, 2025, 2026):
                    r, P = self.forms(txs, year, area=area, st=st, ims=[json.loads(json.dumps(x)) for x in ims])       # (the lines against the result: there)
                    for o in r["objects"]:
                        got, whole = self.rows(r, o["name"]), self.rows(r, o["name"], True)
                        self.assertEqual(whole["surplus"], whole["sum_income"] - whole["sum_costs"])
                        self.assertEqual(whole["sum_income"], sum(v for k, v in whole.items() if k in rf.INCOME))
                        self.assertEqual(whole["sum_costs"], sum(v for k, v in whole.items() if k in rf.COSTS))
                        self.assertTrue(all(abs(whole[k] - got[k]) < 1 for k in got if k not in rf.SUMS), (whole, got))
                        self.assertTrue(all(whole[k] <= got[k] if k in rf.INCOME else whole[k] >= got[k] for k in got if k not in rf.SUMS + rf.NOTES))
                        self.assertTrue(all(got[k] > 0 for k in ("finance", "annuity", "interest", "upkeep", "admin", "other_costs", "afa_building", "afa_assets") if k in got), got)
                        self.assertEqual([x["row"] for x in o["rows"]], [k for k in r["form"]["order"] if k in got])
                        for c in o["categories"]:
                            self.assertIn(c["row"], rf.CHOICES["in"] + rf.CHOICES["out"])
                            self.assertTrue(c["own"] or c["row"] == c["suggested"], c)
                    if r["partners"]:
                        self.assertAlmostEqual(sum(x["amount"] for x in r["partners"]), r["surplus"], 2)
                entity, y = rnd.choice(["private", "asset_partnership"]), rnd.randrange(2015, 2045)          # the form of any year: each row its own line, none "checked" but in a year Kontor knows
                f = rf.form(entity, y); ls_ = [x["line"] for x in f["lines"].values()]
                self.assertEqual((len(set(ls_)), all(re.fullmatch(r"\d+(/\d+)?", x) for x in ls_)), (len(rf.ORDER), True))
                self.assertEqual((f["kind"], any(x["checked"] for x in f["lines"].values())), ("fe" if entity != "private" and y >= 2025 else "v", y in rf.FORMS[f["kind"]]))


class MockData(Reconciles):
    def test_every_month_of_the_sample_adds_up(self):
        # the made-up sample of the end-to-end tests (loans with Kontor's bookings, participations, contributions)
        import tempfile
        import test_e2e as T
        from fixtures import new_store
        d = tempfile.mkdtemp()
        store = new_store(d)
        cfg = core.merged_config(T.config_for_test(os.path.join(d, "B")))
        store.save("config.json", cfg); store.save("state.json", dict(T.ALL_NEW))
        T.reset_mock(); T.patch_today()
        core.run_once(store, cfg, T.TODAY, dry=False, force=True, bridge_factory=T.MockBridge)
        data = {b["area"]["name"]: b for b in store.load("dataset.json")["areas"].values()}
        self.assertEqual(len(data), 3)
        self.assertAddsUp(data)
        for ds in data.values():
            self.assertFalse([z["row"] for z in rows(ds, "unclear").values()], ds["area"]["name"])


class CashflowFuzz(Reconciles, PlanAddsUp):
    """Random months of bookings across every kind of account: both checks add up -- with only the reasons that name
    themselves (money in transit over a month end, the category "Ignore").

    A quarter of the runs as before (1 Nov 2025 to 20 Jun 2026, bookings on any day); the others over ten days to four years,
    ending on any day from 2023 to 2027 (test_worlds.some_today), each in one way of life (test_worlds.PROFILES): normal,
    quiet (whole months empty), dormant (a year or more without any booking, then bookings again), constant (every month the
    same salary, rent, savings, repayments, contribution -- on one day of the month), volatile (amounts from a cent to 20
    million), a burst (one month with 150 to 400 bookings, many of one amount) or seasonal (December and summer). Savings,
    dollar and children's accounts may open in the middle of the time and be closed again (balance back to 0, nothing after)."""
    KINDS = 14

    def world(self, rnd, seed=None):
        """(bookings, the last day read, what is special) -- at random from the seed."""
        txs, n = [], [0]

        def add(key, day, amount, **extra):
            n[0] += 1
            txs.append((n[0], key, day, round(amount, 2), extra))
            return n[0]
        # as before: a quarter, and what a night found before (test_worlds.LEGACY) -- decided apart from the seed's own draws
        if seed is None or seed in W.LEGACY or random.Random("cashflow activity %d" % seed).random() < 0.25:
            start, today = date(2025, 11, 1), TODAY
            days = (today - start).days
            for _ in range(rnd.randint(30, 90)):
                d = start + timedelta(days=rnd.randrange(days))
                gap = timedelta(days=rnd.choice([0, 0, 1, 2, 3]))
                self.event(rnd, add, d, rnd.choice([12.5, 80, 250, 999.99, 1500, 4000]), gap=gap)
            return txs, today, "classic"
        today = W.some_today(rnd)
        start = today - timedelta(rnd.choice([rnd.randint(10, 60), rnd.randint(61, 365), rnd.randint(366, 1461), rnd.randint(366, 1461)]))
        span = (today - start).days
        way = rnd.choices(list(W.PROFILES), list(W.PROFILES.values()))[0]
        rest, life, notes = None, {}, ["%s..%s" % (start, today), way]
        if way == "dormant" and span >= 30:
            k = rnd.randint(365, min(span - 20, 550)) if span >= 400 else int(span * rnd.uniform(0.4, 0.7))
            g = start + timedelta(rnd.randint(1, span - k - 5))
            rest = (g, g + timedelta(k))
            notes.append("rests %s..%s" % rest)
        alive = lambda key, d: (start <= d <= today and not (rest and rest[0] <= d <= rest[1])
                                and (key not in life or (life[key][0] <= d and (life[key][1] is None or d <= life[key][1]))))
        for key in ("tg", "usd", "kind"):           # opened in the middle of the time, maybe closed again (not while all rests)
            if span >= 20 and rnd.random() < 0.35:
                for _ in range(30):
                    o = start + timedelta(rnd.randint(1, span - 2))
                    c = o + timedelta(rnd.randint(1, (today - o).days)) if rnd.random() < 0.5 else None
                    if alive("giro", o) and (c is None or alive("giro", c)):
                        life[key] = (o, c)
                        notes.append("%s %s..%s" % (key, o, c or ""))
                        break
        pool = [max(0.01, round(10 ** rnd.uniform(-2, 7.3), 2)) for _ in range(6)] if way == "volatile" else [12.5, 80, 250, 999.99, 1500, 4000]

        def happen(d, amt, kind=None):
            """An event -- only if each of its bookings may be on its day (else nothing)."""
            k = len(txs)
            self.event(rnd, add, d, amt, kind)
            if any(not alive(e[1], e[2]) for e in txs[k:]):
                del txs[k:]

        def amount(d):
            x = rnd.choice(pool)
            return round(x * rnd.choice([3, 10]), 2) if way == "seasonal" and d.month in W.SEASON else x
        months = max(1.0, (span + 1) / 30.4)
        count = {"quiet": rnd.randint(0, 5), "constant": rnd.randint(0, 4), "burst": int(months * rnd.uniform(0.3, 2))}.get(
            way, int(months * rnd.choice([rnd.uniform(0.5, 3), rnd.uniform(3, 10)])) + 1)
        for _ in range(min(count, 300)):
            for _ in range(40):
                d = start + timedelta(days=rnd.randrange(span + 1))
                if way == "seasonal" and d.month not in W.SEASON and rnd.random() < 0.85:
                    continue
                if alive("giro", d):
                    happen(d, amount(d))
                    break
        if way == "constant":                       # every month the same, each on its day (30, 31: or the month's last)
            plan = [(rnd.choice([1, 15, 28, 31]), rnd.choice(pool), rnd.choice([0, 1, 2, 3, 4, 5, 7, 10, 13])) for _ in range(rnd.randint(2, 5))]
            notes.append("monthly %s" % plan)
            for y, m in W.months_of(start, today):
                for day, amt, kind in plan:
                    d = date(y, m, min(day, W.month_end(date(y, m, 1)).day))
                    if alive("giro", d):
                        happen(d, amt, kind)
        if way == "burst":                          # a month with hundreds of bookings, many of one amount
            for _ in range(30):
                d0 = start + timedelta(days=rnd.randrange(span + 1))
                days = [d for d in (d0.replace(day=1) + timedelta(i) for i in range(W.month_end(d0).day)) if alive("giro", d)]
                if days:
                    break
            k = rnd.randint(150, 400)
            notes.append("%d in %s" % (k, d0.strftime("%Y-%m")))
            for _ in range(k if days else 0):
                happen(rnd.choice(days), rnd.choice([12.5, 80, 4.99]), rnd.choice([0, 1, 1, 1, 1, 9, 12, 13, 2, 7, 10, 5]))
        for key, (o, c) in life.items():           # closed: what is left goes back to the giro account
            bal = round(sum(e[3] for e in txs if e[1] == key and e[4].get("booked", True)), 2)
            if c and abs(bal) >= 0.005:
                back = bal if key != "usd" else round(bal / 1.1, 2)
                add(key, c, -bal, iban="DE11", cat="Umbuchung", purpose="Auflösung")
                add("giro", c, back, iban={"tg": "DE12", "usd": "DE14", "kind": "DE31"}[key], cat="Umbuchung", purpose="Auflösung")
        return txs, today, "; ".join(notes)

    def event(self, rnd, add, d, amt, kind=None, gap=None):
        gap = timedelta(days=rnd.choice([0, 0, 1, 2, 3])) if gap is None else gap
        kind = rnd.randrange(self.KINDS) if kind is None else kind
        if kind == 0:
            add("giro", d, amt * 3, cat="Gehalt")
        elif kind == 1:
            add("giro", d, -amt, cat=rnd.choice(["Lebensmittel", "Wohnen\\Miete", ""]))
        elif kind == 2:                                         # bank to bank, maybe over a month end
            add("giro", d, -amt, iban="DE12", cat=rnd.choice(["Umbuchung", ""]))
            add("tg", d + gap, amt, iban="DE11")
        elif kind == 3:                                         # repayment to the bank loan
            add("giro", d, -amt, iban="DE13", cat="Umbuchung")
            add("darl", d + gap, amt, iban="DE11")
            add("darl", d + gap, -round(amt * 0.2, 2), purpose="Zinsen")
        elif kind == 4:                                         # Kontor's repayment of an offline loan
            pid = add("kk", d, -amt, iban="DE99", cat="Umbuchung")
            add("vd", d, amt, purpose="Annuität · #kontor-tx-%d" % pid, cat="Umbuchung")
            add("vd", d, -round(amt * 0.3, 2), purpose="Zinsen · #kontor-zins-%s" % d.strftime("%Y-%m"))
        elif kind == 5:                                         # contribution to the company (and back)
            s = rnd.choice([1, -1])
            add("giro", d, -s * amt, iban="DE21", cat=rnd.choice(["Umbuchung", ""]))
            add("kk", d + gap, s * amt, iban="DE11")
        elif kind == 6:                                         # Kontor's value adjustment of the participation
            add("stake", d, rnd.choice([1, -1]) * amt, purpose="Wertanpassung · #kontor-wert-%s-1" % d.strftime("%Y%m%d"),
                cat=rnd.choice(["Umbuchung", ""]))
        elif kind == 7:                                         # by hand into an offline account, paired by amount
            add("giro", d, -amt, name="Freund")
            add(rnd.choice(["ford", "kredit", "auto"]), d + gap, amt, name="Freund")
        elif kind == 8:                                         # a transfer nobody booked on the other side
            add("giro", d, -amt, cat="Umbuchung")
        elif kind == 9:
            add("giro", d, -amt, cat="Lebensmittel", booked=False)
        elif kind == 10:                                        # to the children's area
            add("giro", d, -amt, iban="DE31", cat="Umbuchung")
            add("kind", d + gap, amt, iban="DE11", cat="Umbuchung")
        elif kind == 11:                                        # foreign currency
            add("giro", d, -amt, iban="DE14", cat="Umbuchung")
            add("usd", d + gap, amt * 1.1, iban="DE11")
        elif kind == 12:
            add("giro", d, -amt, cat="Privatentnahme")          # ignored category
        else:
            add("kk", d, amt * 2, cat="Miete")

    def test_a_booking_by_hand_that_could_be_another_payments_is_not_a_contributions(self):
        """Found by a night's random case (seed 754384078, a month with hundreds of bookings of one amount): payments to a
        friend, each booked by hand days later, are paired by amount -- and a booking by hand is left over. A payment of the
        same amount to another area on that day does not take it (it is not tied to that area, and a payment without an IBAN
        is as near): what one area pays in, the other receives. Without such a rival it is claimed as before."""
        cfg = {"companies": [{"area": "Muster GbR", "participation": "Beteiligung an Muster GbR"}]}
        friend = [(2, "kredit", date(2026, 3, 30), 80.0, {"name": "Freund"}),
                  (3, "giro", date(2026, 3, 29), -80.0, {"name": "Freund"}), (4, "ford", date(2026, 3, 31), 80.0, {"name": "Freund"})]
        child = [(7, "giro", date(2026, 3, 29), -80.0, {"iban": "DE31", "cat": "Umbuchung"}), (8, "kind", date(2026, 3, 29), 80.0, {"iban": "DE11", "cat": "Umbuchung"})]
        data = build(friend + child, cfg)
        p, k = rows(data["Privat"]), rows(data["Kinder"])
        self.assertEqual(round(sum(p["Einlage/Entnahme Kinder"]["amounts"].values()), 2), -80.0)
        self.assertEqual(round(sum(k["Einlage/Entnahme Privat"]["amounts"].values()), 2), 80.0)
        self.assertFalse([r for r in p if "Kinder" in r and r != "Einlage/Entnahme Kinder"], sorted(p))
        self.assertAddsUp(data)
        alone = [(4, "ford", date(2026, 3, 31), 80.0, {"name": "Freund"})] + child      # nothing else it could belong to: the payment went into it
        p = rows(build(alone, cfg)["Privat"])
        self.assertEqual([r for r in p if "Kinder" in r], ["Einlage/Entnahme Kinder / Darlehen an Freund"])

    def test_random_months_add_up(self):
        cfg = {"companies": [{"area": "Muster GbR", "participation": "Beteiligung an Muster GbR"}],
               "cashflow": {"positions": {"Privatentnahme": "ignore"},
                            "category_to_account": {"Anschaffungen\\Oldtimer": "Auto", "Beteiligungen\\Muster GmbH": "Beteiligung an Muster GbR"}}}
        for seed in F.fuzz_seeds("Cashflow"):
            txs, today, how = self.world(random.Random(seed), seed)
            base = txs
            # what an investment pays out, in a category below the investment's own (from the seed, not the world's chance:
            # the fixed worlds stay as they were) -- investment income, never a sale of the investment ("Beteiligung", "Depot")
            paid = [("Beteiligungen\\Muster GmbH\\Ausschüttung", "Depot\\Dividenden", "Beteiligung Muster\\Gewinnanteil",
                     "Beteiligungen\\Muster GmbH\\Sonderausschüttung")[seed % 4], round(100 + seed % 9000 + (seed % 97) / 100, 2)]
            first = min(e[2] for e in txs) if txs else today
            txs = txs + [(max([e[0] for e in txs] or [0]) + 1, "giro", first, paid[1], {"cat": paid[0], "name": "Muster GmbH"})]
            # ... and what was paid for an asset kept by its bookings (price or purchase costs, the account chosen for the branch):
            # an investment in it, out of its change in value -- the month still adds up, nothing stands "without target account"
            bought = ["Anschaffungen\\Oldtimer\\" + ("Kaufpreis", "Kaufnebenkosten")[seed % 2], -round(500 + seed % 70000 + (seed % 89) / 100, 2)]
            txs = txs + [(max(e[0] for e in txs) + 1, "giro", first, bought[1], {"cat": bought[0], "name": "Verkäufer"})]
            with self.subTest(seed=seed), F.case(seed):
                inv, dss = invest(txs, cfg, today)
                data = {ds["area"]["name"]: ds for ds in dss.values()}
                self.assertAddsUp(data, allow=("ue_unterwegs", "ue_ignoriert"))
                # every investment's account (investments.py) of the world as it is: each line the sum of its parts and years,
                # your own money the sum of the lines, the result the equity plus your own money -- and its payments are
                # the cash flow's: what went into the participation's account, what a category of its branch paid out
                for name, i in inv.items():
                    Investments.assertAccount(self, i, "seed %d (%s): %s" % (seed, how, name))
                stake = inv.get("Beteiligung an Muster GbR")
                if paid[0].startswith("Beteiligungen\\Muster GmbH"):
                    self.assertTrue(stake, "seed %d" % seed)
                    self.assertAlmostEqual(stake["lines"]["income"]["total"], paid[1], 2, "seed %d" % seed)
                if stake:
                    into = sum(sum(z["amounts"].values()) for z in rows(data["Privat"], "investing").values() if z.get("account") == "stake")
                    own = sum(x["total"] for k in ("price", "purchase_costs", "proceeds") for x in stake["lines"][k]["parts"] if not x.get("direct"))
                    self.assertAlmostEqual(own, into, 2, "seed %d (%s)" % (seed, how))
                got = rows(data["Privat"], "investing").get(bought[0].replace("\\", " / "))
                self.assertTrue(got, "seed %d: %s" % (seed, bought[0]))
                self.assertEqual((got["account"], got["nw"], round(sum(got["amounts"].values()), 2)), ("auto", False, bought[1]), "seed %d" % seed)
                if seed % 4 == 0:                    # (a second world without it: the asset's change in value is lower by exactly the payment)
                    value = lambda d: round(sum(sum(z["amounts"].values()) for z in rows(d["Privat"], "valuation").values() if z.get("account") == "auto"), 2)
                    self.assertAlmostEqual(value(data) - value(build(base, cfg, today=today)), bought[1], 2, "seed %d" % seed)
                got = rows(data["Privat"]).get("Kapitalerträge")
                self.assertTrue(got, "seed %d: %s" % (seed, paid[0]))
                self.assertAlmostEqual(round(sum(got["amounts"].values()), 2), paid[1], 2, "seed %d: %s" % (seed, paid[0]))
                # income and expenses never pair with anything: their rows are exactly their bookings
                p, k = rows(data["Privat"]), rows(data["Kinder"])
                for cat, pos in (("Gehalt", "Arbeitseinkommen"), ("Lebensmittel", "Lebenshaltung"), ("Wohnen\\Miete", "Wohnen")):
                    want = round(sum(e[3] for e in txs if (e[4] or {}).get("cat") == cat and (e[4] or {}).get("booked", True)), 2)
                    got = round(sum(p[pos]["amounts"].values()), 2) if pos in p else 0.0
                    self.assertAlmostEqual(got, want, 2, "seed %d (%s): %s" % (seed, how, cat))
                    det = {d["category"]: d for d in (p[pos].get("details") or [])} if pos in p else {}
                    self.assertAlmostEqual(round(sum(det[cat.replace("\\", " / ")]["amounts"].values()), 2) if det else 0.0, want, 2)
                # between two areas: what one pays in, the other receives
                out = round(sum(p["Einlage/Entnahme Kinder"]["amounts"].values()), 2) if "Einlage/Entnahme Kinder" in p else 0.0
                inn = round(sum(k["Einlage/Entnahme Privat"]["amounts"].values()), 2) if "Einlage/Entnahme Privat" in k else 0.0
                self.assertAlmostEqual(out, -inn, 2, "seed %d (%s)" % (seed, how))
                self.saving_goes_somewhere(txs, today, seed, how, cfg)

    # where a world's saving goes, by its number: nothing set (the area's only depot takes it), an asset kept by its bookings,
    # the participation (Kontor's value adjustments beside it), the depot, a bank account (takes nothing), no account in MoneyMoney
    TARGETS = ["", "Auto", "Beteiligung an Muster GbR", "Depot", "Tagesgeld", "external"]

    def saving_goes_somewhere(self, txs, today, seed, how, cfg):
        """The same world once more, its food counted as saving (any category can be one) and sent where its number says
        (TARGETS) -- set for the category or, every other time, for its recipient (who also sends the transfers nobody booked
        on the other side): both checks still add up; saving that has its account is never "without target account" and
        never open, saving sent to a bank account is both; no row of the list says more open than it has."""
        where, by_recipient = self.TARGETS[seed % 6], (seed // 6) % 2 == 1
        led = make_ledger(txs)
        food = [t for t in led.txs if t.category_path == "Lebensmittel" and t.booked]
        key = report.party_key(food[0]) if food else ""
        by_recipient = by_recipient and bool(where) and bool(key)
        cf = dict(cfg["cashflow"], positions=dict(cfg["cashflow"]["positions"], Lebensmittel="saving"))
        if where:
            # (beside what the world has set already: the account of its purchase)
            cf.update({"recipient_to_account": {"g-Privat": {key: where}}} if by_recipient else {"category_to_account": dict(cf.get("category_to_account") or {}, Lebensmittel=where)})
        data = build(txs, dict(cfg, cashflow=cf), today=today)
        msg = "seed %d (%s): saving to %r%s" % (seed, how, where, " by recipient" if by_recipient else "")
        self.assertAddsUp(data, allow=("ue_unterwegs", "ue_ignoriert"))
        ds = data["Privat"]
        recs = ds["cashflow"]["saving_recipients"]
        for a in recs:
            self.assertTrue(0 <= a["open"] <= a["count"] and set(a["open_categories"]) <= set(a["categories"]), "%s: %s" % (msg, a))
            if a["how"] != "mixed":                          # one answer for all of the recipient's payments: all open, or none
                self.assertEqual(a["open"], a["count"] if a["how"] == "" else 0, "%s: %s" % (msg, a))
        food_rows = [z for z in rows(ds, "investing").values() if z["row"] == "Lebensmittel" or z["row"].startswith("Lebensmittel → ")]
        lost = round(sum(v for z in food_rows if not z["account"] and not z["nw"] for v in z["amounts"].values()), 2)
        stands = round(sum(rows(ds).get("Anlage ohne Zielkonto", {"amounts": {}})["amounts"].values()), 2)
        self.assertAlmostEqual(lost, stands, 2, msg)         # what has no account stands there openly, to the cent -- nothing else does
        open_food = [a for a in recs if "Lebensmittel" in a["open_categories"]]
        with_food = [a for a in recs if "Lebensmittel" in a["categories"]]
        if where == "Tagesgeld":                             # a bank account takes nothing: open, as with none where there were two depots
            self.assertEqual(len(open_food), len(with_food), msg)
            self.assertTrue(all(not z["account"] for z in food_rows), msg)
        else:
            self.assertEqual((open_food, stands), ([], 0.0), msg)
            want = None if where == "external" else {"": "depot", "Auto": "auto", "Depot": "depot"}.get(where, "stake")
            self.assertTrue(all(z["account"] == want and z["nw"] == (where == "external") for z in food_rows), "%s: %s" % (msg, [(z["row"], z["account"], z["nw"]) for z in food_rows]))
        if by_recipient:                                     # his transfers without a counterpart follow the same choice
            mine = [a for a in recs if a["key"] == key]
            self.assertEqual([a["how"] for a in mine], [{"Tagesgeld": "", "external": "external"}.get(where, "recipient")] * len(mine), msg)
        # the report says which choice per recipient it counted (the list tells by it what was saved after the report)
        ids = {"Auto": "auto", "Beteiligung an Muster GbR": "stake", "Depot": "depot", "Tagesgeld": "tg", "external": "external"}
        self.assertEqual([a for a in recs if a["chosen"] != (ids[where] if by_recipient and a["key"] == key else "")], [], msg)
        # the category's row keeps its name wherever its money goes -- also with "no account in MoneyMoney" set for the category
        # (a recipient's own "no account" has a row of its own): its plan rule finds it, and the plan adds up
        if where == "external":
            self.assertEqual({z["row"] for z in food_rows if z["nw"]} - {"Lebensmittel → extern" if by_recipient else "Lebensmittel"}, set(), msg)
        config = core.merged_config(dict({"balance": {"roles": {k: v[2] for k, v in ACCOUNTS.items()}}}, **dict(cfg, cashflow=cf)))
        report.apply_plan(ds, {"horizon_months": 12, "inflation_percent_pa": 0, "rows": {"investing/Lebensmittel": {"method": "fix", "amount": -77, "increase_percent_pa": 0}}}, config)
        self.assertPlanAddsUp(ds)
        own = rows(ds, "investing").get("Lebensmittel")
        if own and not by_recipient:
            self.assertEqual((own["plan"]["rule"].get("method"), own["plan"]["amounts"][ds["plan_months"][0]]), ("fix", -77.0), msg)

    def test_shares_never_to_refunds(self):
        """A position's amount shared among its categories: by their last months in its direction; none in it lately -- equal
        parts of those not against it (refunds get nothing either way); never −0,00."""
        self.assertEqual(report._shares([-1200.0, 240.0], -1000.0), [1.0, 0.0])
        self.assertEqual(report._shares([0.0, 240.0], -1000.0), [1.0, 0.0])
        self.assertEqual(report._shares([0.0, 0.0, 240.0], -1000.0), [0.5, 0.5, 0.0])
        self.assertEqual(report._shares([10.0, 20.0], -1000.0), [0.5, 0.5])                 # (all against it: equal parts of all)
        self.assertEqual(report._shares([-1.0, -3.0]), [0.25, 0.75])

    def assertGrowsByItsRate(self, ds, plan):
        """Every plan month of the car and the portfolio: the month before, less what is planned out of the bank into it, then its
        yearly rate's twelfth root on that -- or a twelfth of the rate on its fixed amount --, to the cent (reckoned here apart)."""
        proj, pm = ds["balance"]["projection"], ds["plan_months"]
        paid = [z for sek in ds["cashflow"]["sections"] if sek["name"] == "investing" for z in sek["rows"] if z["kind"] in ("account", "category", "payback")]
        for id_, name in (("auto", "Auto"), ("depot", "Depot")):
            row = next((x for x in proj["rows"] if x.get("id") == id_), None)
            was = next((x for x in ds["balance"]["rows"] if x.get("id") == id_), None)
            if row is None or was is None:
                continue
            own = (plan.get("appreciation") or {}).get(name)
            pct, base = (own["percent_pa"], own["base"]) if own else (plan.get("return_percent_pa", 0) if id_ == "depot" else 0, "")
            b = was["amounts"][ds["actual_until"]] or 0.0
            run, cur = ds["plan_running"], ds["actual_until"]          # (the running month: what is still to come of it, no growth)
            for z in paid:
                if z.get("account") == id_:
                    b = round(b - (z["plan"]["amounts"][run] - z["amounts"].get(cur, 0.0)), 2)
            self.assertAlmostEqual(row["amounts"][run], b, delta=0.011, msg=(name, run))
            for m in pm:
                for z in paid:
                    if z.get("account") == id_:
                        b = round(b - z["plan"]["amounts"].get(m, 0.0), 2)
                b += base * pct / 1200.0 if base != "" else b * ((1 + pct / 100.0) ** (1 / 12.0) - 1)
                self.assertAlmostEqual(row["amounts"][m], b, delta=0.011, msg=(name, m, pct, base))
                b = row["amounts"][m]

    # ---- a property's calculation is net, the cash flow gross
    VAT_CATS = ("Umsatzsteuer", "Immobilien\\Parkweg\\Umsatzsteuer")

    def let_with_vat(self, txs, calc, plan, files=True, more=(), cats=None, beside=None):
        """(the planned area, its calculation's result, its year's comparison) of a property let by a partnership; `calc`: net rent
        and costs a month."""
        ims = [{"id": "p1", "name": "Parkweg", "area": "m", "category": "Immobilien\\Parkweg", "in_planning": True, "calcs": [{"id": "k", "name": "Basis", "active": True, "inputs": {
            "purchase_price": 300000, "transfer_date": "2025-01-01", "horizon_years": 10, "building_share_percent": 75, "depreciation_percent": 2, "loans": [],
            "rent": {"net_rent_month": calc[0], "utilities_month": 0, "vacancy_percent": 0, "index": {"kind": "none"}},
            "costs": {"non_recoverable_pa": calc[1] * 12, "reserve_pa": 0, "increase": "none"},
            "partners": [{"name": "Anna", "share_percent": 100, "tax_rate_percent": 42, "me": True}], "distribution_percent": 0, "tax_refund_in_cashflow": False}}]}]
        config = core.merged_config({"balance": {"roles": {k: v[2] for k, v in ACCOUNTS.items()}}, "areas": LegalForms.areas("asset_partnership"), "real_estate": ims + list(more),
                                     "tax": dict({"vat_rates": cats or {}}, **({"vat": {"m": {"mode": "monthly"}}} if files else {}))})
        config["tax"]["vat_beside"] = beside or {}
        led = make_ledger(txs)
        roles = {k: v[2] for k, v in ACCOUNTS.items()}
        ds = report.build_dataset(led, config, {}, TODAY, next(b for b in core.bereiche_for(led, config) if str(b["id"]) == "m"), roles)
        vat_mod.in_property_rows(config, "m", ds["cashflow"], {t.id: t for t in led.txs}.get)
        res = core.immo_results(config, TODAY)
        report.apply_plan(ds, plan, config, immo=core.immo_for_plan(config, "m", res), ledger_resolve=lambda r: led.resolve(r).uuid)
        return ds, res["p1"], core.immo_soll_ist(led, config, ims[0], res["p1"], roles, TODAY)

    @staticmethod
    def let_months(rent=1190.0, cost=-119.0, paid=-171.0, cat="Umsatzsteuer"):
        V = "Immobilien\\Parkweg\\"
        return [(n * 10 + i, "kk", date(y, m, 3 + i), a, {"cat": c, "name": who}) for n, (y, m) in enumerate([(2025, m) for m in range(1, 13)] + [(2026, m) for m in range(1, 6)], 1)
                for i, (a, c, who) in enumerate(((rent, V + "Miete", "Mieter"), (cost, V + "Reparatur", "Handwerker"), (paid, cat, "Finanzamt"))) if a]

    def test_vat_is_not_planned_away_twice(self):
        """Let with VAT: 1,190 in, 119 out, 171 to the tax office -- 900 a month are left. Planned by the calculation (net 1,000 and
        100) beside the payments to the tax office, 729 were left. The rows get the VAT back that those payments pass on."""
        flat = {"horizon_months": 12, "inflation_percent_pa": 0}
        left = lambda ds, m: round(sum(z["plan"]["amounts"][m] for z in rows(ds).values()), 2)
        for cat in self.VAT_CATS:
            ds, res, years = self.let_with_vat(self.let_months(cat=cat), (1000, 100), flat)
            g, pm = rows(ds), ds["plan_months"]
            self.assertEqual({k: g[k]["plan"]["amounts"][pm[0]] for k in g}, {"Parkweg · Miete": 1190.0, "Parkweg · Kosten": -119.0, "Umsatzsteuer": -171.0})
            self.assertEqual({left(ds, m) for m in pm}, {900.0})
            self.assertEqual(left(ds, ds["plan_running"]), 900.0)
            self.assertEqual((g["Parkweg · Miete"]["plan"]["vat"], g["Parkweg · Kosten"]["plan"]["vat"], g["Parkweg · Miete"]["plan"]["method"]), (190.0, -19.0, "property"))
            self.assertEqual(g["Parkweg · Miete"]["vat_in"], {m: 190.0 for m in ds["months"] if m < "2026-06"})
            # compared with the calculation: net as it is
            self.assertEqual([(y["year"], y["rent_actual"], y["costs_actual"], y["net"]) for y in years], [(2025, 12000.0, -1200.0, True), (2026, 5000.0, -500.0, True)])
        # 45.00 of interest and costs of a reminder paid with January's rent: money received, no VAT in it
        txs = [(i, k, d, 1235.0 if i == 10 else a, m) for i, k, d, a, m in self.let_months()]
        for beside, rent, held in (({"10": 45.0}, 12045.0, 190.0), ({}, 12037.82, 197.18)):
            ds, _, years = self.let_with_vat(txs, (1000, 100), flat, beside=beside)
            self.assertEqual((years[0]["rent_actual"], rows(ds)["Parkweg · Miete"]["vat_in"]["2025-01"]), (rent, held))
        # the payments grow with the prices: what is passed on grows with them, what is left stays the calculation's
        ds, _, _ = self.let_with_vat(self.let_months(), (1000, 100), {"horizon_months": 60, "inflation_percent_pa": 3})
        self.assertTrue(all(abs(left(ds, m) - 900.0) <= 0.02 for m in ds["plan_months"]), [left(ds, m) for m in ds["plan_months"]])
        self.assertLess(rows(ds)["Umsatzsteuer"]["plan"]["amounts"][ds["plan_months"][-1]], -190.0)
        # no payments planned, none ever made, or no return filed: the calculation as it is
        for txs, plan, files in ((self.let_months(), dict(flat, rows={"expenses/Umsatzsteuer": {"method": "none"}}), True), (self.let_months(paid=0), flat, True), (self.let_months(), flat, False)):
            ds, _, years = self.let_with_vat(txs, (1000, 100), plan, files)
            g = rows(ds)
            self.assertEqual((g["Parkweg · Miete"]["plan"]["amounts"][ds["plan_months"][0]], g["Parkweg · Miete"]["plan"].get("vat"), years[0]["net"], years[0]["rent_actual"]),
                             (1000.0, None, files, 12000.0 if files else 14280.0))
        # the running month: its plan holds the VAT, too -- the rent paid with it leaves nothing to come, half of it the other half
        V = "Immobilien\\Parkweg\\"
        for came, due in ((1190.0, 0.0), (595.0, 595.0)):
            june = [(901, "kk", date(2026, 6, 3), came, {"cat": V + "Miete", "name": "Mieter"})]
            ds, _, _ = self.let_with_vat(self.let_months() + june, (1000, 100), flat)
            g, run = rows(ds), ds["plan_running"]
            self.assertEqual((g["Parkweg · Miete"]["plan"]["running"], g["Parkweg · Miete"]["plan"]["amounts"][run]), ({"plan": 1190.0, "booked": came}, 1190.0), due)
            self.assertEqual((g["Parkweg · Kosten"]["plan"]["amounts"][run], left(ds, run)), (-119.0, 900.0))
            self.assertEqual({left(ds, m) for m in ds["plan_months"]}, {900.0})
        # payments no longer planned, one booked this month: that is no plan -- the calculation as it is
        ds, _, _ = self.let_with_vat(self.let_months() + [(902, "kk", date(2026, 6, 3), -171.0, {"cat": "Umsatzsteuer", "name": "Finanzamt"})], (1000, 100),
                                     dict(flat, rows={"expenses/Umsatzsteuer": {"method": "none"}}))
        g = rows(ds)
        self.assertEqual((g["Umsatzsteuer"]["plan"]["amounts"][ds["plan_running"]], g["Parkweg · Miete"]["plan"]["amounts"][ds["plan_running"]], g["Parkweg · Miete"]["plan"].get("vat")),
                         (-171.0, 1000.0, None))
        # a month of your own stays, the others go on
        m = ds["plan_months"][1]
        ds, _, _ = self.let_with_vat(self.let_months(), (1000, 100), dict(flat, rows={"income/Parkweg · Miete": {"amounts": {m: 500}}}))
        p = rows(ds)["Parkweg · Miete"]["plan"]
        self.assertEqual((p["amounts"][m], p["proposal"][m], p["amounts"][ds["plan_months"][2]]), (500.0, 1190.0, 1190.0))
        ds, _, _ = self.let_with_vat(self.let_months(), (1000, 100), dict(flat, rows={"income/Parkweg · Miete": {"amounts": {"2026-06": 500}}}))
        p = rows(ds)["Parkweg · Miete"]["plan"]
        self.assertEqual((p["running"]["plan"], p["proposal"][ds["plan_running"]], p["amounts"][ds["plan_months"][0]]), (500.0, 1190.0, 1190.0))

    def test_random_lettings_with_vat_planned(self):
        """Any rent and costs at 19 %, 7 % or without VAT, paid on to the tax office by the month or the quarter, with another property
        beside it: over the plan the property's rows and the payments leave what the calculation leaves net, plus only what the
        payments of the averaged months were off the VAT in them (a period paid later) -- reckoned here from the net amounts."""
        V, rates = "Immobilien\\Parkweg\\", (0, 7, 19)
        for seed in F.fuzz_seeds("Planung mit Umsatzsteuer", fixed_default=12, found=[]):
            with self.subTest(seed=seed), F.case(seed):
                rnd = random.Random("vat %d" % seed)
                net, kinds, cats = lambda a, b: round(rnd.uniform(a, b), 2), {}, {}
                for name, sign in (("Miete", 1), ("Reparatur", -1), ("Versicherung", -1), ("Wartung", -1)):
                    r = rnd.choice(rates)
                    kinds[name] = (sign, r)
                    cats[("Immobilien / Parkweg / " + name)] = "none" if not r else "%s:%d" % ("out" if sign > 0 else "in", r)
                months = [(2025, m) for m in range(rnd.choice([1, 1, 7]), 13)] + [(2026, m) for m in range(1, 6)]
                every, vat_cat, txs, n, due = rnd.choice([1, 3]), rnd.choice(self.VAT_CATS), [], 0, 0.0
                inside, paid, other = {}, {}, rnd.random() < 0.4
                if other:
                    cats["Immobilien / Lindenhof / Miete"] = "out:19"
                for y, m in months:
                    mk = "%04d-%02d" % (y, m)
                    if (m - 1) % every == 0 and round(due, 2):            # what the months before held, on the 10th
                        n += 1; txs.append((n, "kk", date(y, m, 10), round(-due, 2), {"cat": vat_cat, "name": "Finanzamt"})); paid[mk] = round(-due, 2); due = 0.0
                    for name, (sign, r) in kinds.items():
                        if name != "Miete" and rnd.random() < 0.5:
                            continue
                        gross = round(sign * net(50, 3000) * (1 + r / 100.0), 2)
                        n += 1; txs.append((n, "kk", date(y, m, 3), gross, {"cat": V + name, "name": name}))
                        v = round(gross - round(gross / (1 + r / 100.0), 2), 2)
                        inside.setdefault(sign, {}).setdefault(mk, []).append(v); due += v
                    if other:
                        n += 1; txs.append((n, "kk", date(y, m, 4), 595.0, {"cat": "Immobilien\\Lindenhof\\Miete", "name": "Zweite"})); due += 95.0
                calc, grow = (float(rnd.randint(500, 3000)), float(rnd.randint(0, 400))), rnd.choice([0, 0, 2, 5])
                ds, res, _ = self.let_with_vat(txs, calc, {"horizon_months": 24, "inflation_percent_pa": grow}, cats=cats,
                                               more=[{"id": "p2", "name": "Lindenhof", "area": "m", "category": "Immobilien\\Lindenhof"}] if other else ())
                g, pm, window = rows(ds), ds["plan_months"], ["%04d-%02d" % x for x in months][-12:]
                mean = lambda by: sum(sum(by.get(mk, [])) for mk in window) / len(window)
                vat_plan = g["Umsatzsteuer"]["plan"]["amounts"] if "Umsatzsteuer" in g else {}
                for row, sign, plain in (("Parkweg · Miete", 1, calc[0]), ("Parkweg · Kosten", -1, -calc[1])):          # the running month: nothing booked of it, the VAT without an increase
                    if row in g:
                        self.assertAlmostEqual(g[row]["plan"]["amounts"][ds["plan_running"]], plain + (mean(inside.get(sign, {})) if any(vat_plan[m] for m in pm if vat_plan) else 0.0), delta=0.011, msg=row)
                for i, mk in enumerate(pm):
                    f = (1 + grow / 100.0) ** ((i + 1) / 12.0) if any(vat_plan.values()) else 0.0
                    for row, sign, plain in (("Parkweg · Miete", 1, calc[0]), ("Parkweg · Kosten", -1, -calc[1])):
                        if row in g:
                            self.assertAlmostEqual(g[row]["plan"]["amounts"][mk], plain + mean(inside.get(sign, {})) * f, delta=0.011, msg=(row, mk))
                    if vat_plan and not other:                            # what is left: net, but for a period paid later
                        got = sum(g[k]["plan"]["amounts"][mk] for k in ("Parkweg · Miete", "Parkweg · Kosten", "Umsatzsteuer") if k in g)
                        off = (sum(paid.get(x, 0.0) for x in window) + sum(sum(sum(inside.get(s, {}).get(x, [])) for x in window) for s in (1, -1))) / len(window)
                        self.assertAlmostEqual(got, calc[0] - (calc[1] if "Parkweg · Kosten" in g else 0.0) + off * f, delta=0.04, msg=(mk, off))

    def test_random_plans_add_up(self):
        """Random rules on every level (a planning model, positions, categories), values of your own on positions and categories,
        budgets: every plan month still adds up -- positions as the sums of their categories, sections, bank balance, net worth."""
        cfg = {"companies": [{"area": "Muster GbR", "participation": "Beteiligung an Muster GbR"}],
               "cashflow": {"positions": {"Privatentnahme": "ignore"}}}
        config = core.merged_config(dict({"balance": {"roles": {k: v[2] for k, v in ACCOUNTS.items()}}}, **cfg))
        methods, worlds, self.followed = list(report.PLAN_METHODS), 0, 0
        for seed in F.fuzz_seeds("Planung"):
            with self.subTest(seed=seed), F.case(seed):
                rnd = random.Random(seed)
                txs, today, _how = self.world(rnd, seed)          # (the diverse worlds: empty years, bursts, volatile, constant ...)
                data = build(txs, cfg, today=today)
                plans = {}
                for name, ds in data.items():
                    rule = lambda: dict(({"method": rnd.choice(methods), "amount": rnd.choice([-500, -12.34, 0, 800])} if rnd.random() < 0.6 else {}),
                                        **({"increase_percent_pa": rnd.choice([0, 1.5, -3, 10])} if rnd.random() < 0.4 else {}))
                    plan = {"horizon_months": rnd.choice([1, 12, 30]), "inflation_percent_pa": rnd.choice([0, 2, 7.5]), "rows": {}}
                    if rnd.random() < 0.7:
                        plan["defaults"] = dict(report.PLAN_MODELS[rnd.choice(list(report.PLAN_MODELS))])
                    probe = copy.deepcopy(ds)
                    report.apply_plan(probe, {"horizon_months": plan["horizon_months"]}, config)
                    pm = probe["plan_months"]
                    for sek in ds["cashflow"]["sections"]:
                        for z in sek["rows"]:
                            if rnd.random() < 0.5:
                                continue
                            r = rule()
                            if rnd.random() < 0.4:
                                r["amounts"] = {m: rnd.choice([-250.0, 0.0, 99.99]) for m in rnd.sample(pm, min(len(pm), rnd.randint(1, 4)))}
                            cats = {}
                            for d in z.get("details") or []:
                                if rnd.random() < 0.5:
                                    c = rule()
                                    if rnd.random() < 0.5:
                                        c["amounts"] = {m: rnd.choice([-75.5, 0.0, 10.0]) for m in rnd.sample(pm, min(len(pm), rnd.randint(1, 4)))}
                                    cats[d["category"]] = c
                            if cats:
                                r["categories"] = cats
                            plan["rows"][sek["name"] + "/" + z["row"]] = r
                    ds["budgets"] = {c: rnd.choice([40.0, 400.0]) for c in ("Lebensmittel", "Wohnen", "Wohnen / Miete", "Gehalt") if rnd.random() < 0.5}
                    gr = random.Random("growth %d %s" % (seed, name))          # (drawn apart: the worlds and plans stay as they were)
                    if gr.random() < 0.5:
                        plan["return_percent_pa"] = gr.choice([-20, 3, 6.25, 40])
                    if gr.random() < 0.6:
                        plan["appreciation"] = {n: {"percent_pa": gr.choice([-100, -7.5, 0, 2, 6, 150]), "base": gr.choice(["", "", 5000, -1200.5])} for n in ("Auto", "Depot") if gr.random() < 0.7}
                    self.plan_the_running_month(random.Random("running %d %s" % (seed, name)), ds, plan)
                    plans[name] = copy.deepcopy(dict(plan, budgets=ds["budgets"]))
                    fresh = copy.deepcopy(ds) if seed % 2 else None
                    report.apply_plan(ds, plan, config)
                    self.assertPlanAddsUp(ds)
                    if fresh:
                        self.assertGreyIsWhatApplies(random.Random("grey %d %s" % (seed, name)), fresh, plan, config)
                    self.assertGrowsByItsRate(ds, plan)
                self.assertFollowsNames(random.Random("renamed %d" % seed), txs, today, data, plans)
                worlds += 1
        if worlds >= 40:
            self.assertGreater(self.followed, worlds, "hardly a renamed area's plan compared")          # (every other world is renamed, three areas each)

    @staticmethod
    def plan_the_running_month(rnd, ds, plan):
        """Values of your own for the running month (positions, categories) and events in it -- drawn apart, like the growth."""
        cur = ds["actual_until"]
        for sek in ds["cashflow"]["sections"]:
            for z in sek["rows"]:
                if rnd.random() < 0.15:
                    plan["rows"].setdefault(sek["name"] + "/" + z["row"], {}).setdefault("amounts", {})[cur] = rnd.choice([-1200.0, -33.33, 0.0, 700.0])
                for d in z.get("details") or []:
                    if rnd.random() < 0.15:
                        plan["rows"].setdefault(sek["name"] + "/" + z["row"], {}).setdefault("categories", {}).setdefault(d["category"], {}).setdefault("amounts", {})[cur] = rnd.choice([-640.5, 0.0, 90.0])
        if rnd.random() < 0.5:
            plan["events"] = [{"id": "e%d" % i, "text": "Ereignis %d" % i, "kind": rnd.choice(["expense", "income"]), "amount": rnd.choice([80, 1500, 25000.55]), "month": cur,
                               "recurrence": rnd.choice(["once", "monthly", "yearly"]), "active": True} for i in range(rnd.randint(1, 3))]

    def test_random_plans_follow_the_bookings(self):
        """The running month as planned follows what is booked, by itself: in a random world with a random plan, payments come in as
        they are planned -- whole, in parts, across several categories -- and only today's balance moves; the end of the month and
        every month after it stay, to the cent. One beyond its plan moves them by exactly what it is beyond."""
        config = core.merged_config({"balance": {"roles": {k: v[2] for k, v in ACCOUNTS.items()}}})
        methods, cases, followed = [m for m in report.PLAN_METHODS if m != "budget"], 0, 0
        for seed in F.fuzz_seeds("Laufender Monat"):
            with self.subTest(seed=seed), F.case(seed):
                rnd, cases = random.Random("running month %d" % seed), cases + 1
                txs, today, _how = self.world(random.Random(seed), seed)
                ds = build(txs, today=today)["Privat"]
                plan = {"horizon_months": rnd.choice([1, 12, 30]), "rows": {}, "defaults": dict(report.PLAN_MODELS[rnd.choice([m for m in report.PLAN_MODELS if m != "budget"])])}
                for sek in ds["cashflow"]["sections"]:
                    for z in sek["rows"]:
                        if sek["name"] in ("income", "expenses") and rnd.random() < 0.4:
                            plan["rows"][sek["name"] + "/" + z["row"]] = {"method": rnd.choice(methods), "amount": rnd.choice([-900, -45.67, 800])}
                self.plan_the_running_month(rnd, ds, plan)
                plan.pop("events", None)          # (what is beyond a category's plan would settle one of them)
                fresh = lambda more=(): build(txs + list(more), today=today)["Privat"]
                def planned(ds):
                    report.apply_plan(ds, copy.deepcopy(plan), config); self.assertPlanAddsUp(ds)
                    return ds, ds["balance"]["projection"]["cash"], ds["cashflow"]["sums"][ds["actual_until"]]["bank"]
                ds, cash, now = planned(ds)
                run, used = ds["plan_running"], {(e[4] or {}).get("cat", "") for e in txs if e[1] == "giro"}
                due = [(sek["name"] + "/" + z["row"], d, round(d["plan"]["amounts"][run] - d["plan"]["running"]["booked"], 2)) for sek in ds["cashflow"]["sections"] if sek["name"] in ("income", "expenses")
                       for z in sek["rows"] if not z.get("account") for d in z.get("details") or [] if d.get("plan") and d.get("category")]
                paths = {c.replace("\\", " / "): c for c in used if c}
                due = [(key, d, left) for key, d, left in due if abs(left) >= 0.02 and d["category"] in paths]
                if not due:
                    continue
                paid, n = [], 900000
                for _key, d, left in rnd.sample(due, rnd.randint(1, min(3, len(due)))):
                    part = left if rnd.random() < 0.5 else round(left * rnd.uniform(0.1, 0.9), 2)
                    n += 1; paid.append((n, "giro", today, part, {"cat": paths[d["category"]]}))
                more = fresh(paid)
                keys = lambda ds: {(sek["name"], z["row"]) for sek in ds["cashflow"]["sections"] for z in sek["rows"] if z["kind"] != "event"}
                if keys(more) != keys(ds):
                    continue          # (a payment that made a row of its own, or moved one to the other side: not the row planned)
                ds2, cash2, now2 = planned(more)
                followed += 1
                self.assertAlmostEqual(now2 - now, sum(p[3] for p in paid), 2)
                for mk in cash:
                    self.assertAlmostEqual(cash2[mk], cash[mk], 2, (mk, paid))
                # beyond its plan: the end moves by that much (all of a category's rest, and 12.34 more)
                key, d, left = rnd.choice(due)
                over = 12.34 if left > 0 else -12.34
                z, own = next(z for sek in ds["cashflow"]["sections"] for z in sek["rows"] if sek["name"] + "/" + z["row"] == key), plan["rows"].get(key) or {}
                shared = z["plan"]["rule"].get("method") in ("fix", "yearly_amount") or ds["actual_until"] in (own.get("amounts") or {})
                more = fresh([(n + 9, "giro", today, round(left + over, 2), {"cat": paths[d["category"]]})])
                if not shared and keys(more) == keys(ds):          # (planned as a whole: another category's rest takes it)
                    cash3 = planned(more)[1]
                    for mk in cash:
                        self.assertAlmostEqual(cash3[mk] - cash[mk], over, 2, (mk, d["category"], left))
        if cases >= 40:
            self.assertGreater(followed, cases // 4, "hardly a payment followed")

    def assertGreyIsWhatApplies(self, rnd, fresh, plan, config):
        """What the planning shows in grey in an empty field of the loan plan and of the change in value (plan_basis) is what is
        planned: typed in as a figure, the plan stays the same to the cent. A payment of 0 is none -- the debt stays --, one typed
        with a minus is a payment all the same."""
        names = {r["id"]: r["name"] for r in fresh["balance"]["rows"] if not r.get("group")}
        rate = {names[u]: {"interest_percent_pa": rnd.choice([0, 1.5, 4.2])} for u in names if rnd.random() < 0.8}          # (of a loan without a booking rule: its own rate, or none)
        empty = dict(plan, loans=copy.deepcopy(rate), appreciation={})
        def run(p):
            ds = copy.deepcopy(fresh); report.apply_plan(ds, copy.deepcopy(p), config); return ds
        def figures(ds):
            return (ds["balance"]["projection"], ds["cashflow"]["sums"], {z["row"]: z["plan"]["amounts"] for s in ds["cashflow"]["sections"] for z in s["rows"]})
        one = run(empty)
        basis, typed = one["plan_basis"], dict(empty, loans=copy.deepcopy(rate), appreciation={})
        for u, b in basis["loans"].items():
            self.assertEqual((b["from"], b["rate"]), ("row", None))
            if names[u] in rate:
                typed["loans"][names[u]]["payment"] = b["payment"] * rnd.choice([1, -1])
        for u in names:
            by = basis["accounts"].get(u)
            self.assertNotEqual(by, "property")
            typed["appreciation"][u] = {"percent_pa": one["plan"]["return_percent_pa"] if by == "return" else 0}
        self.assertEqual(figures(run(typed)), figures(one))
        for u in basis["loans"]:
            if names[u] in rate:
                none = run(dict(empty, loans=dict(rate, **{names[u]: dict(rate[names[u]], payment=0)}), rows={}, events=[]))
                z = next((z for s in none["cashflow"]["sections"] for z in s["rows"] if z["kind"] == "repayment" and z.get("account") == u), None)
                self.assertFalse(z and any(abs(v - (z["amounts"].get(none["actual_until"], 0.0) if m == none["plan_running"] else 0.0)) > 0.005
                                           for m, v in z["plan"]["amounts"].items()), names[u])          # (the running month: what is booked, no more)

    def assertFollowsNames(self, rnd, txs, today, planned, plans):
        """Accounts renamed in MoneyMoney (a new name, two swapped, one that several have, one with the marks rows are called by):
        the same planning gives the same plan to the cent, row by row and account by account (plan_names) -- after one renaming
        and after another, and nothing is moved twice. In every world, whatever the names: each account's rules and values stand
        under its own rows, and its growth is its own (also after two shared a name for a while)."""
        if rnd.random() < 0.5:                               # (every other world: the reports take most of the time)
            return
        def of_now():                                        # (the settings name an account by its id -- here no real one: by its path)
            return {"companies": [{"area": "Muster GbR", "participation": "Privat / " + names["stake"]}], "cashflow": {"positions": {"Privatentnahme": "ignore"}}}
        names = {k: v[0] for k, v in ACCOUNTS.items()}
        whole = lambda data: {"areas": {"g-" + n: d for n, d in data.items()}, "area_names": {"g-" + n: n for n in data}, "real_estate": []}

        def built():
            led = make_ledger(txs)
            for k, n in names.items():
                led.accounts[k].name, led.accounts[k].path = n, "%s / %s" % (ACCOUNTS[k][1], n)
            return datasets(led, of_now(), today)
        kept = {"areas": {"g-" + n: {k: copy.deepcopy(v) for k, v in p.items() if k != "budgets"} for n, p in plans.items()}}
        last = whole(built())
        marks = set()                                        # accounts that were ever called as a row of another one is
        for _ in range(rnd.choice([1, 1, 2])):
            how = rnd.choice(["new", "new", "swap", "same", "marks"])
            a, b = rnd.sample(["giro", "tg", "darl", "kredit", "ford", "auto", "stake", "usd", "depot"] if rnd.random() < 0.8 else ["kk", "vd", "kap"], 2)
            if how == "swap":
                names[a], names[b] = names[b], names[a]
            else:
                names[a] = {"new": "Konto %d" % rnd.randrange(100, 999), "same": names[b], "marks": names[b] + rnd.choice([" / Tilgung", " → Depot", " / Zinsen"])}[how]
            marks |= {k for k, n in names.items() if " / " in n or " → " in n}
            data = built()
            now = whole(copy.deepcopy(data))
            plan_names.follow(kept, last, now)
            self.assertFalse(plan_names.follow(kept, last, now) or plan_names.follow(kept, now, now), "moved twice")
            last = now
        kinds = ("account", "payback", "repayment", "interest", "drawdown", "depot", "opening", "correction")
        rows_of = lambda ds: {(s["name"], z["account"], z["kind"]) if z.get("account") and (z["kind"] in kinds or z["row"].startswith("Fremdwährung ")) else (s["name"], z["row"]):
                              {k: v for k, v in z["plan"].items() if k in ("amounts", "method")} for s in ds["cashflow"]["sections"] for z in s["rows"] if z.get("plan")}
        booked = lambda ds: Counter((s["name"], z.get("account") or "", mk, round(x, 2)) for s in ds["cashflow"]["sections"] for z in s["rows"]
                                    for mk, x in (z.get("amounts") or {}).items() if x and mk <= ds["actual_until"])
        key = lambda s, z: (s["name"], z["account"], z["kind"], z["row"].startswith("Einlage/"))          # (its own row, or that of a payment with another area)
        rule_of = lambda ds, kept_rows: {key(s, z): kept_rows[s["name"] + "/" + z["row"]] for s in ds["cashflow"]["sections"] for z in s["rows"]
                                         if z.get("account") and z["kind"] in kinds and s["name"] + "/" + z["row"] in kept_rows}
        growth_of = lambda ds, g: {r["id"]: next((g[k] for k in (r["name"], r.get("path"), r["id"]) if k in g), None) for r in ds["balance"]["rows"]
                                   if not r["group"] and not r.get("transit")}          # (money in transit: no account; a loan now called after a company of yours pairs otherwise)
        for n, ds in data.items():
            was, now = plans[n], kept["areas"]["g-" + n]
            there = {key(s, z) for s in ds["cashflow"]["sections"] for z in s["rows"] if z.get("account")}
            self.assertEqual(rule_of(ds, now.get("rows") or {}), {k: v for k, v in rule_of(planned[n], was.get("rows") or {}).items() if k in there}, names)
            self.assertEqual(growth_of(ds, now.get("appreciation") or {}), growth_of(planned[n], was.get("appreciation") or {}), names)
        shared = {n for n in names.values() if list(names.values()).count(n) > 1}
        config = core.merged_config(dict({"balance": {"roles": {k: v[2] for k, v in ACCOUNTS.items()}}}, **of_now()))
        for n, ds in data.items():
            own = [names[k] for k, v in ACCOUNTS.items() if v[1] == n]
            if shared & set(own) or any(" / " in x or " → " in x for x in own):
                continue                                     # (loans that share a name share their terms: their plan may differ; the rows: test_plan_names)
            if marks & {k for k, v in ACCOUNTS.items() if v[1] == n}:
                continue                                     # (once called as another one's row is: that name does not say which was meant)
            # a loan now called after the other area ("Beteiligung an Muster GbR"): its name ties its bookings to the payments to that
            # area (report.tied) -- the figures booked are others then, and the plan made of them. Only there, and nowhere else
            if booked(ds) != booked(planned[n]):
                self.assertTrue([k for k, v in ACCOUNTS.items() if v[1] == n and k != "stake" and any(o != n and o in names[k] for o in data)], names)
                continue
            self.followed += 1
            ds["budgets"] = plans[n]["budgets"]
            report.apply_plan(ds, kept["areas"]["g-" + n], config)
            self.assertEqual(rows_of(ds), rows_of(planned[n]), names)
            self.assertEqual({r["id"]: r["amounts"] for r in ds["balance"]["projection"]["rows"]}, {r["id"]: r["amounts"] for r in planned[n]["balance"]["projection"]["rows"]}, names)



def random_property(rnd: random.Random) -> dict:
    """A property calculation with what a contract may hold, drawn at random (invented figures): a partial first year, closing
    costs, AfA by rate or remaining life (that may end within the horizon), index or fixed rent, vacancy, cost items, up to
    three loans of every kind -- repayment-free months, special repayments with a yearly limit, a fixed rate with a follow-up
    rate and repayment, a maturity, a start before or after the transfer --, partners, a sale (in the horizon, beyond it, none)
    by value or by a factor, with a prepayment penalty, taxed privately or always."""
    y0, m0 = rnd.randrange(2020, 2031), rnd.randrange(1, 13)
    month = lambda k: "%04d-%02d" % (y0 + (m0 - 1 + k) // 12, (m0 - 1 + k) % 12 + 1)          # k months after the transfer
    horizon = rnd.choice((1, 2, 5, 10, 11, 18, 25, 40))
    price = rnd.choice((90000, 250000, 1000000, 4000000)) * rnd.uniform(0.5, 1.5)
    o = {"name": "Zufall", "purchase_price": round(price, 2), "transfer_date": month(0) + "-01", "horizon_years": horizon,
         "closing_costs": {"transfer_tax_percent": rnd.choice((0, 3.5, 5, 6.5)), "notary": rnd.choice((0, 1500, 9000)), "broker_fee": rnd.choice((0, 0, 12000)),
                           "immediately_deductible": rnd.choice((0, 0, 2500))},
         "building_share_percent": rnd.choice((0, 30, 55, 80, 100)),
         "rent": {"net_rent_month": round(price * rnd.uniform(0.0, 0.007), 2), "utilities_month": rnd.choice((0, 150, 900)), "vacancy_percent": rnd.choice((0, 0, 3, 25, 100)),
                  "index": rnd.choice(({"kind": "none"}, {"kind": "percent", "increase_percent": rnd.choice((-2, 0, 2))},
                                       {"kind": "cpi", "cpi_base": 120.0, "cpi_current": rnd.choice((119.0, 120.0, 126.0)), "cpi_increase_percent": rnd.choice((-1, 0, 2.5)),
                                        "factor": rnd.choice((0.5, 0.75, 1)), "threshold_percent": rnd.choice((0, 5, 10))}))},
         "costs": {"non_recoverable_pa": rnd.choice((0, 1200, 20000)), "reserve_pa": rnd.choice((0, 1000, 10000)), "increase": rnd.choice(("none", "cpi", "percent")),
                   "increase_percent": rnd.choice((0, 2)), "items": [{"name": "Posten %d" % i, "amount_pa": rnd.choice((0, 600, 5000))} for i in range(rnd.randrange(3))]},
         "appreciation_percent": rnd.choice((-3, 0, 1.5, 4)), "distribution_percent": rnd.choice((0, 48, 100)), "tax_refund_in_cashflow": rnd.random() < 0.5}
    if rnd.random() < 0.5:
        o["remaining_life_years"] = rnd.choice((1, 3, 18, 33, 50))
    else:
        o["depreciation_percent"] = rnd.choice((0, 2, 3, 2.5, 50))
    loans, left = [], price * rnd.uniform(0, 1.2)
    for i in range(rnd.randrange(4)):
        amount = round(left * rnd.uniform(0.1, 1), 2)
        l = {"name": "Darlehen %d" % i, "amount": amount, "interest_percent": rnd.choice((0, 1.5, 3.9, 7)), "kind": rnd.choice(("annuity", "repayment", "bullet")),
             "settlement": rnd.choice(("monthly", "yearly")), "deductible": rnd.random() < 0.8, "maturity_kind": rnd.choice(("open", "payback"))}
        if l["kind"] == "annuity" and rnd.random() < 0.5:
            l["initial_repayment_percent"] = rnd.choice((0, 1, 2, 3))
        elif l["kind"] == "annuity":
            l["annuity_month"] = round(amount * rnd.uniform(0.002, 0.02), 2) or 1.0
        elif l["kind"] == "repayment":
            l["repayment_month"] = round(amount * rnd.uniform(0.001, 0.01), 2)
        if rnd.random() < 0.4:
            l["repayment_free_until"] = month(rnd.randrange(-6, 30))
        if rnd.random() < 0.4:
            l["special_repayment_month"], l["special_repayment_from"] = round(amount * rnd.uniform(0.001, 0.01), 2), month(rnd.randrange(-3, 60))
            if int(amount * 100) % 5 == 0:
                del l["special_repayment_from"]                 # (no month given: from the first instalment on)
        if rnd.random() < 0.4:
            l["special_repayments"] = [{"date": month(rnd.randrange(0, 12 * horizon)), "amount": round(amount * rnd.uniform(0.01, 0.3), 2)} for _ in range(rnd.randrange(1, 4))]
        if rnd.random() < 0.5:
            l["special_repayment_max_pa"] = rnd.choice((0, round(amount * 0.05, 2), round(amount * 0.1, 2)))
        if rnd.random() < 0.5:
            l["fixed_rate_until"] = month(rnd.randrange(-12, 12 * horizon + 12))
            if rnd.random() < 0.7:
                l["followup_rate_percent"] = rnd.choice((0, 2.5, 6))
            if rnd.random() < 0.5:
                l["followup_repayment_percent"] = rnd.choice((0, 1, 4))
        if rnd.random() < 0.3:
            l["maturity"] = month(rnd.randrange(1, 12 * horizon + 6))
        if rnd.random() < 0.2:
            l["begin"] = month(rnd.randrange(-24, 24))
        loans.append(l)
        left -= amount
    o["loans"] = loans
    shares = [rnd.randrange(1, 100) for _ in range(rnd.randrange(1, 5))]
    total = sum(shares)
    ps = [round(x * 100 / total, 2) for x in shares]
    ps[-1] = round(100 - sum(ps[:-1]), 2)
    o["partners"] = [{"name": "G%d" % i, "share_percent": p, "tax_rate_percent": rnd.choice((0, 15.825, 30, 42, 47.475))} for i, p in enumerate(ps)]
    sale = {"costs_percent": rnd.choice((0, 2, 7)), "tax_rule": rnd.choice(("private", "always", ""))}
    if rnd.random() < 0.6:
        sale["year"] = y0 + rnd.randrange(-1, horizon + 3)
    if rnd.random() < 0.3:
        sale["price_factor"] = rnd.choice((0, 12, 25))
    if rnd.random() < 0.3:
        sale["prepayment_penalty"] = rnd.choice((0, 5000, 80000))
    o["sale"] = sale
    if rnd.random() < 0.5:                                  # one of them you (drawn last: the earlier draws as they were)
        o["partners"][rnd.randrange(len(o["partners"]))]["me"] = True
    # where the inputs come from, as written beside them (a drawing of its own: the contracts above stay the ones every seed had)
    said = random.Random(int(price) * 31 + horizon)
    if said.random() < 0.6:
        o["notes"] = {k: "Quelle %d%s" % (i, said.choice(("", " – Exposé", " =1+1", ' <b>"x"</b>'))) for i, k in enumerate(
            said.sample(("purchase_price", "transfer_date", "closing_costs.notary", "rent.net_rent_month", "rent.vacancy_percent", "rent.index.kind", "sale.year", "appreciation_percent"), said.randrange(1, 7)))}
        for x in o["costs"]["items"] + (o.get("loans") or []):
            if said.random() < 0.5:
                x["note"] = "Angebot %s" % x["name"]
    return o


def random_area_partners(rnd: random.Random) -> dict:
    """The partners a partnership's area may name (Konten & Regeln -> Bereiche): one to six, shares to 100 %, a tax rate or none,
    you or nobody -- and whether the scenario takes them (partners_from_area: unset, true, false)."""
    shares = [rnd.randrange(1, 100) for _ in range(rnd.randrange(1, 7))]
    ps = [round(x * 100 / sum(shares), 2) for x in shares]
    ps[-1] = round(100 - sum(ps[:-1]), 2)
    out = [{"name": "Z%d" % i, "share_percent": p, "tax_rate_percent": rnd.choice((None, "", 0, 25, 42, 47.475))} for i, p in enumerate(ps)]
    if rnd.random() < 0.6:
        out[rnd.randrange(len(out))]["me"] = True
    return {"area": {"partners": out}, "from_area": rnd.choice((None, True, False))}


class PropertyCalculations(unittest.TestCase):
    """A property's calculation (realestate.berechne) in random contracts: what holds in every one of them."""

    def test_random_property_calculations(self):
        """Every year's cash flow is its columns to the cent (before tax: without the distribution); the AfA never more than
        its base -- all of it when it ends, and never a month more than its rate; nothing after a sale in the horizon; each
        loan's balance its amount less every repayment, no repayment in its repayment-free months, no special repayments
        above its yearly limit (the maturity's payback aside); LTV = debt ÷ value; the IRRs a rate at which the month's money
        is worth nothing (a sign change around them); no tax on a private sale after 10 years or on a private loss; the plan's
        series and the workbook from every result -- and nothing a page cannot read (no NaN, no Infinity)."""
        import json
        import realestate
        for seed in F.fuzz_seeds("Immobilienkalkulation"):
            with self.subTest(seed=seed), F.case(seed):
                o = random_property(random.Random(seed))
                if seed % 2:          # the partners of its area (a partnership naming them): every year's tax is theirs, you the one marked
                    a = random_area_partners(random.Random(seed * 31 + 7))
                    if a["from_area"] is not None:
                        o["partners_from_area"] = a["from_area"]
                    given = copy.deepcopy(o)
                    o = realestate.mit_gesellschaftern(o, a["area"])
                    self.assertEqual(o, given if a["from_area"] is False else dict(given, partners=realestate.gesellschafter(a["area"])))
                r = realestate.berechne(o, TODAY)
                K, J, M = r["figures"], r["years"], r["months"]
                json.dumps(r, allow_nan=False)
                ges = o["partners"]
                rate = lambda g: float(g.get("tax_rate_percent") or 0) / 100.0       # (as the calculation reads it: none, 0)
                for j in J:
                    self.assertEqual([(t["name"], t["tax"], t["me"]) for t in j["tax_partners"]],
                                     [(g["name"], round(-(g["share_percent"] / 100.0) * j["result"] * rate(g), 2), g.get("me") is True) for g in ges])
                    self.assertEqual(j["tax"], round(sum(t["tax"] for t in j["tax_partners"]), 2))
                me = [g for g in ges if g.get("me")]
                self.assertEqual(K["my_share"], round(me[0]["share_percent"] / 100, 6) if me else None)
                # the rate the booked result is taxed at in the property's account (investments): all partners together
                self.assertEqual(K["tax_rate"], round(sum(g["share_percent"] / 100.0 * rate(g) for g in ges), 6))
                for j in J:
                    self.assertAlmostEqual(j["tax"], -j["result"] * K["tax_rate"], delta=0.005 * (len(ges) + 1) + abs(j["result"]) * 1e-6)
                for j in J:
                    cols = j["rent"] + j["costs"] + j["reserve"] + j["interest"] + j["repayment"] + j["special_repayment"]
                    self.assertAlmostEqual(cols + j["distribution"], j["cashflow"], delta=0.015, msg=j["year"])
                    self.assertAlmostEqual(cols, j["cashflow_pre_tax"], delta=0.015, msg=j["year"])
                    self.assertEqual(j["ltv"], round(j["remaining_debt"] / j["value"], 4) if j["value"] > 0 else None)
                    self.assertEqual(j["months"], len([m for m in M if m["month"].startswith(str(j["year"]))]))
                base, afa = K["depreciation_base"], round(sum(j["depreciation"] for j in J), 2)
                self.assertGreaterEqual(afa, -base - 0.005)
                if K.get("depreciation_end"):
                    self.assertEqual(afa, -base)
                    self.assertTrue(all(m["depreciation"] == 0 for m in M if m["month"] > K["depreciation_end"]))
                most = (K["depreciation_rate"] + 0.00005) / 100 * base / 12 + 0.006                     # (the rate is given to 0.0001 %)
                self.assertEqual([m["month"] for m in M if -m["depreciation"] > most], [])
                sale = o["sale"].get("year")
                if sale is not None and int(o["transfer_date"][:4]) <= sale <= int(o["transfer_date"][:4]) + o["horizon_years"] - 1:
                    self.assertEqual((M[-1]["month"], K["exit_year"], K["sold"]), ("%d-12" % sale, sale, True))
                else:
                    self.assertFalse(K["sold"])
                for l in o["loans"]:
                    name, paid = l["name"], 0.0
                    for m in M:
                        x = m["loans"][name]
                        paid += x["repayment"] + x["special_repayment"]
                        if l.get("repayment_free_until") and m["month"] <= l["repayment_free_until"]:
                            self.assertEqual(x["repayment"], 0.0, m["month"])
                        if (l["kind"] == "annuity" and l.get("followup_repayment_percent") == 0 and l.get("fixed_rate_until")
                                and m["month"] > l["fixed_rate_until"][:7]):          # a follow-up repayment of 0 %: the interest alone
                            self.assertEqual(x["repayment"], 0.0, (name, m["month"]))
                        self.assertLessEqual(x["balance_amount"], 0.005)
                    began = (l.get("begin") or o["transfer_date"])[:7] <= M[-1]["month"]
                    if began:
                        self.assertAlmostEqual(l["amount"] + paid, -M[-1]["loans"][name]["balance_amount"], delta=0.006 * len(M) + 0.01, msg=name)
                    if l.get("special_repayment_max_pa") not in (None, ""):
                        for y in {m["month"][:4] for m in M}:
                            if l.get("maturity_kind") == "payback" and (l.get("maturity") or "")[:4] == y:
                                continue
                            got = -sum(m["loans"][name]["special_repayment"] for m in M if m["month"].startswith(y))
                            self.assertLessEqual(got, l["special_repayment_max_pa"] + 0.006 * 12, (name, y))
                if "sale_tax" in K:
                    rule = o["sale"].get("tax_rule") or "private"
                    if not K["sale_taxable"]:
                        self.assertEqual((K["sale_tax"], rule), (0.0, "private"))
                    if rule == "private":
                        self.assertGreaterEqual(K["sale_tax"], 0.0)
                    if rule == "private" and K["sale_gain"] <= 0:
                        self.assertEqual(K["sale_tax"], 0.0)
                    self.assertEqual(K["net_sale_proceeds_after_tax"], round(K["net_sale_proceeds"] - K["sale_tax"], 2))
                    # the IRRs: a rate around which the money's worth changes sign (each rounded to 0.01 %)
                    einsatz = K["equity_incl_costs"]
                    flows = {"irr": [m["rent"] + m["costs"] + m["reserve"] + m["interest"] + m["repayment"] + m["special_repayment"] for m in M],
                             "irr_unlevered": [m["rent"] + m["costs"] + m["reserve"] for m in M]}
                    flows["irr"][0] -= einsatz
                    flows["irr"][-1] += K["net_sale_proceeds"]
                    flows["irr_unlevered"][0] -= K["total_investment"]
                    flows["irr_unlevered"][-1] += K["sale_price"] - K["sale_costs"]
                    for k, cf in flows.items():
                        if K[k] is None:
                            continue
                        worth = lambda a: sum(c / (1 + a) ** (i / 12) for i, c in enumerate(cf))
                        lo, hi = worth(max(K[k] - 0.0002, 0.5 ** 12 - 1)), worth(K[k] + 0.0002)      # (not below the lowest rate it looks for: at −100 % money is worth nothing)
                        scale = sum(abs(c) for c in cf)
                        self.assertTrue(lo * hi <= 0 or min(abs(lo), abs(hi)) < 1e-6 * scale, (k, K[k], lo, hi))
                    if K["equity_multiple"] is not None:
                        self.assertGreaterEqual(K["equity_multiple"], 0)
                if seed % 4 == 0:     # the sensitivity (some twenty calculations: every fourth contract)
                    self.check_sensitivity(realestate, o, r)
                plan = realestate.planreihen(r)
                self.assertEqual(sorted(plan["rent"]), [m["month"] for m in M])
                book = realestate.sheets(r)
                self.assertEqual([s.name for s in book], ["Eingaben", "Kennzahlen", "Jahre", "Monate"])
                # the notes beside the inputs: each in the workbook once, beside its input -- and nothing of the calculation with them
                notes = realestate.notizen(o)
                self.assertTrue(all(len(x) == 3 for x in book[0].rows), book[0].rows)
                self.assertEqual(sorted(x[2] for x in book[0].rows if x[2]), sorted(v for _, v in notes))
                if notes:
                    bare = copy.deepcopy(o)
                    bare.pop("notes", None)
                    for x in (bare["costs"].get("items") or []) + (bare.get("loans") or []):
                        x.pop("note", None)
                    self.assertEqual({k: v for k, v in realestate.berechne(bare, TODAY).items() if k != "inputs"}, {k: v for k, v in r.items() if k != "inputs"})


    def test_notes_beside_the_inputs(self):
        """A note names an input, is a short text -- anything else is refused, as any wrong input is; the workbook lists the
        inputs in words, only those of the kind of rent chosen, each with its note beside it."""
        import realestate
        o = {"name": "Parkweg", "kind": "housing", "purchase_price": 400000, "transfer_date": "2026-01", "horizon_years": 10,
             "rent": {"net_rent_month": 1500, "index": {"kind": "percent", "increase_percent": 2}},
             "costs": {"increase": "none", "items": [{"name": "Verwaltung", "amount_pa": 600, "note": "Angebot"}, {"name": "", "amount_pa": 60, "note": " "}]},
             "loans": [{"name": "Bank", "amount": 300000, "interest_percent": 3, "annuity_month": 1500, "note": "Zusage vom Mai"}],
             "notes": {"purchase_price": " Exposé ", "rent.net_rent_month": "Mietvertrag", "sale.year": ""}}
        self.assertEqual(realestate.notizen(o), [("purchase_price", "Exposé"), ("rent.net_rent_month", "Mietvertrag"), ("cost item Verwaltung", "Angebot"), ("loan Bank", "Zusage vom Mai")])
        self.assertEqual([realestate.notizen(x) for x in (None, {}, {"notes": "x", "loans": 3, "costs": None}, {"notes": {"a": 5}})], [[], [], [], []])
        rows = {x[0]: x[1:] for x in realestate.sheets(realestate.berechne(o, TODAY))[0].rows}
        self.assertEqual(rows["Kaufpreis"], [400000.0, "Exposé"])
        self.assertEqual((rows["Art"], rows["Anpassung"], rows["Mietsteigerung %"], rows["Kostensteigerung"]), (["Wohnen", ""], ["feste Steigerung % p.a.", ""], [2.0, ""], ["keine", ""]))
        self.assertNotIn("VPI-Basis", rows)
        self.assertEqual((rows["Kostenposten Verwaltung"], rows["Darlehen Bank"][1]), ([600.0, "Angebot"], "Zusage vom Mai"))
        self.assertTrue("Annuität" in rows["Darlehen Bank"][0] and "monatlich (Bank)" in rows["Darlehen Bank"][0], rows["Darlehen Bank"])
        for bad in ({"notes": "Exposé"}, {"notes": {"purchase_price": 5}}, {"notes": {"purchase_price": "x" * 301}}, {"notes": {"Kaufpreis €": "x"}}, {"notes": {"a.b.c.d": "x"}},
                    {"notes": {"k" * n: "x" for n in range(1, 40)} | {"a." + "k" * n: "x" for n in range(1, 41)} | {"b." + "k" * n: "x" for n in range(1, 4)}},
                    {"loans": [dict(o["loans"][0], note=["x"])]}, {"costs": {"items": [{"name": "V", "amount_pa": 1, "note": "x" * 301}]}}):
            with self.subTest(bad=str(bad)[:60]), self.assertRaisesRegex(ValueError, "Notiz"):
                realestate.berechne(dict(o, **bad), TODAY)

    def check_sensitivity(self, realestate, o: dict, r: dict) -> None:
        """Its rows only where the contract has the assumption, each step once and in order, the step as given exactly the
        calculation's own figures, more vacancy or a dearer follow-up never more cash, nothing a page cannot read."""
        import json
        rows = realestate.sensitivitaet(o, TODAY)
        json.dumps(rows, allow_nan=False)
        K, J = r["figures"], r["years"]
        start = int(o["transfer_date"][:4]) if o.get("transfer_date") else TODAY.year
        end = start + max(1, min(60, int(o.get("horizon_years") or 25))) - 1
        ending = [l for l in o["loans"] if (l.get("fixed_rate_until") or "")[:4] and int(l["fixed_rate_until"][:4]) <= end and float(l.get("amount") or 0) > 0]
        kind = ((o.get("rent") or {}).get("index") or {}).get("kind")
        want = (["followup"] if ending else []) + ["vacancy"] + (["rent"] if kind in ("cpi", "percent") else []) \
            + (["price_factor"] if float((o.get("sale") or {}).get("price_factor") or 0) > 0 else ["appreciation"]) \
            + (["price"] if float(o.get("purchase_price") or 0) > 0 else [])
        self.assertEqual([x["key"] for x in rows], want)
        own = {"irr": K["irr"], "irr_after_tax": K["irr_after_tax"], "equity_multiple": K["equity_multiple"],
               "cashflow_total": round(sum(j["cashflow_pre_tax"] for j in J), 2)}
        for x in rows:
            steps = [st["step"] for st in x["steps"]]
            self.assertEqual(steps, sorted(set(steps)), x["key"])
            base = [st for st in x["steps"] if st["base"]]
            self.assertEqual(len(base), 1, x["key"])
            self.assertEqual({k: base[0][k] for k in own}, own, x["key"])
            if x["key"] in ("vacancy", "followup"):
                cf = [st["cashflow_total"] for st in x["steps"]]
                for a, b in zip(cf, cf[1:]):
                    if a is not None and b is not None:
                        self.assertLessEqual(b, a + 0.02 * len(J), (x["key"], cf))

if __name__ == "__main__":
    unittest.main()
