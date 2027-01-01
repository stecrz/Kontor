import collections
import json
import random
import re
import os
import sys
import unittest
import unittest.mock
from unittest import mock
from datetime import date, timedelta

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))
import program  # noqa: E402

from model import Ledger, accounts_from_export, tx_from_export  # noqa: E402
from rules import COUNTER_TAG, MIRROR_MOVED_DAYS, MIRROR_TAG, MIRROR_WAIT_DAYS, Seen, bkey, plan_loan, plan_all  # noqa: E402
from rules import mirrors as rules_mirrors  # noqa: E402
from rules import counter_accounts as rules_counter_accounts  # noqa: E402
import fixtures as F  # noqa: E402


def plan_default(key):
    """What a loan books into while its rule sets nothing: read from the plan itself (rules.plan_loan)."""
    import inspect
    import rules
    m = re.search(r'texts\.get\("%s", "([^"]+)"\)' % key, inspect.getsource(rules.plan_loan))
    return m.group(1) if m else None


def loan_cfg(**over):
    cfg = {
        "name": "Verkäuferdarlehen",
        "loan_account": "Alpha GbR / Verbindlichkeiten / Verkäuferdarlehen",
        "source_accounts": ["Alpha GbR / Liquidität / Stadtbank Kontokorrent"],
        "detection": {"counter_iban": F.SELLER_IBAN, "text_contains": ["Urkunde 1234/2025"]},
        "from_date": "2026-01-01",
        "interest": {"model": "yearly_base", "rate_list": [{"from_date": "2025-11-20", "percent": 3.0}], "booking_day": "ultimo"},
        "booking": {"counterparty": "Verkäufer", "category_repayment": "Umbuchung", "category_interest": "Zinsen"},
    }
    cfg.update(over)
    return cfg


def make_ledger(balances, txs):
    return Ledger(accounts_from_export(F.accounts_raw(balances)), tx_from_export(txs))


def booked_ledger(txs):
    """A ledger whose offline accounts hold only the bookings given: each one's balance is the sum of them, as MoneyMoney shows
    it -- what an account mirror compares (the fixture's own balances would differ by what was never booked)."""
    led = make_ledger({}, txs)
    for a in led.accounts.values():
        if a.offline and not a.group:
            a.balance = round(sum(t.amount for t in led.transactions(a.uuid, booked_only=False)), 2)
    return led


class TreeTests(unittest.TestCase):
    def test_tree_and_paths(self):
        led = make_ledger({}, [])
        vd = led.resolve("Verkäuferdarlehen")
        self.assertEqual(vd.path, "Alpha GbR / Verbindlichkeiten / Verkäuferdarlehen")
        self.assertTrue(vd.offline)
        self.assertFalse(led.resolve("Hausbank Giro").offline)
        with self.assertRaises(KeyError):
            led.resolve("Stadtbank Kontokorrent")          # mehrdeutig (Alpha und Beta)
        self.assertEqual(led.resolve("Beta GbR / Liquidität / Stadtbank Kontokorrent").uuid, F.uid("gb.kk"))
        self.assertEqual(led.resolve("Liquidität / Stadtbank Kontokorrent" if False else F.uid("ga.kk")).name, "Stadtbank Kontokorrent")
        self.assertEqual([r.name for r in led.roots()], ["Privat", "Alpha GbR", "Beta GbR"])

    def test_uuid_label_references_and_hints(self):
        led = make_ledger({}, [])
        vd = led.resolve(F.uid("ga.vd") + " | Verkäuferdarlehen")
        self.assertEqual(vd.name, "Verkäuferdarlehen"); self.assertEqual(led.hints, [])
        # umbenannt: UUID gilt, Hinweis
        led.resolve(F.uid("ga.vd") + " | Alter Name")
        self.assertTrue(any("heißt jetzt" in h for h in led.hints))
        # UUID weg, Name vorhanden: Rueckfall + Hinweis mit neuer UUID
        led2 = make_ledger({}, [])
        acc = led2.resolve("00000000-0000-0000-0000-000000000000 | Verkäuferdarlehen")
        self.assertEqual(acc.uuid, F.uid("ga.vd"))
        self.assertTrue(any("nicht mehr" in h and F.uid("ga.vd") in h and "Konten & Regeln" in h for h in led2.hints), led2.hints)     # says where to put it right, names no file
        self.assertFalse(any("config.json" in h for h in led.hints + led2.hints))
        with self.assertRaises(KeyError):
            led2.resolve("00000000-0000-0000-0000-000000000000 | Gibt es nicht")
        # Offline-Erkennung: Extension-Konto ohne BLZ, aber aktualisiert -> nicht manuell
        from model import Account
        ext = Account(uuid="x", name="PayPal", type="Girokonto", group=False, indentation=3, balance=0.0, currency="EUR",
                      bank_code="", refresh=__import__("datetime").datetime(2026, 11, 4, 8, 0))
        self.assertFalse(ext.offline)
        self.assertTrue(led.resolve("Verkäuferdarlehen").offline)

    def test_balance_at(self):
        txs = F.ga_transactions(date(2026, 11, 4))
        led = make_ledger({"ga.kk": 40000.0}, txs)
        # KK-Saldo am 31.12.2025 = heute - alle Buchungen 2026 (11 x -6000)
        self.assertAlmostEqual(led.balance_at(F.uid("ga.kk"), date(2025, 12, 31)), 40000 + 11 * 6000, 2)
        # Datumskonvertierung: lokale Mitternacht -> Datum bleibt der 1.
        kk = led.transactions(F.uid("ga.kk"))
        self.assertEqual(kk[0].booking_date, date(2026, 1, 1))


class LoanTests(unittest.TestCase):
    def test_first_run_books_all_months(self):
        today = date(2026, 11, 4)
        led = make_ledger({"ga.vd": -1200000.0}, F.ga_transactions(today))
        res = plan_loan(led, loan_cfg(), today)
        tilg = [p for p in res.proposals if p.kind == "repayment"]
        zins = [p for p in res.proposals if p.kind == "interest"]
        self.assertEqual(len(tilg), 11)                      # Jan..Nov
        self.assertEqual(len(zins), 10)                      # Jan..Okt (Nov-Ultimo liegt in der Zukunft)
        self.assertEqual({p.kind for p in res.proposals}, {"repayment", "interest"})        # the payments themselves are never touched
        self.assertTrue(all(p.account_uuid == led.resolve(loan_cfg()["loan_account"]).uuid for p in res.proposals))
        self.assertTrue(all(p.amount == 6000.0 for p in tilg))
        self.assertTrue(all(p.amount == -3000.0 for p in zins))   # 1.200.000 x 3,0 % / 12
        self.assertEqual(zins[0].booking_date, date(2026, 1, 31))
        self.assertIn("#kontor-zins-2026-01", zins[0].purpose)
        self.assertIn("#kontor-tx-", tilg[0].purpose)
        self.assertTrue(tilg[0].purpose.startswith("Annuität "))
        # In-Memory-Saldo nach allen Buchungen
        vd = led.resolve("Verkäuferdarlehen")
        self.assertAlmostEqual(vd.balance, -1200000 + 11 * 6000 - 10 * 3000, 2)
        self.assertFalse(res.warnings, res.warnings)

    def test_idempotent_second_run(self):
        today = date(2026, 11, 4)
        led = make_ledger({"ga.vd": -1200000.0}, F.ga_transactions(today))
        res1 = plan_loan(led, loan_cfg(), today)
        # Zweiter Lauf: Buchungen "existieren" jetzt im Ledger (in-memory) -> nichts Neues
        res2 = plan_loan(led, loan_cfg(), today)
        self.assertTrue(res1.proposals)
        self.assertEqual(res2.proposals, [])

    def test_december_remainder_is_cent_exact(self):
        today = date(2027, 1, 5)
        led = make_ledger({"ga.vd": -1234567.0}, [F.tx("ga.vd", date(2025, 12, 1), -1234567.0, "V", "Start")])
        cfg = loan_cfg(source_accounts=[], expected_monthly=False)
        res = plan_loan(led, cfg, today)
        zins = [p for p in res.proposals if p.kind == "interest" and p.booking_date.year == 2026]
        self.assertEqual(len(zins), 12)
        total = round(sum(-p.amount for p in zins), 2)
        self.assertAlmostEqual(total, round(1234567.0 * 0.03, 2), 2)

    def test_year_base_follows_prior_year_end_and_sondertilgung(self):
        # Sondertilgung im Maerz 2026 aendert 2026 nichts, 2027 schon
        today = date(2027, 2, 15)
        extra = [F.tx("ga.kk", date(2026, 3, 15), -50000.0, "Verkäufer", "Sondertilgung " + F.ANNUITY_TEXT, "", F.SELLER_IBAN)]
        txs = F.ga_transactions(today, extra=extra)
        led = make_ledger({"ga.vd": -1200000.0}, txs)
        res = plan_loan(led, loan_cfg(), today)
        z26 = [p for p in res.proposals if p.kind == "interest" and p.booking_date.year == 2026]
        z27 = [p for p in res.proposals if p.kind == "interest" and p.booking_date.year == 2027]
        self.assertTrue(all(p.amount == -3000.0 for p in z26))
        # Basis 2027 = Stand 31.12.2026 = -1.200.000 + 12*6.000 + 50.000 - 36.000 Zinsen
        base27 = 1200000 - 12 * 6000 - 50000 + 36000
        self.assertEqual(len(z27), 1)
        self.assertAlmostEqual(z27[0].amount, -round(round(base27 * 0.03, 2) / 12, 2), 2)
        sonder = [p for p in res.proposals if p.kind == "repayment" and p.amount == 50000.0]
        self.assertEqual(len(sonder), 1)
        self.assertTrue(sonder[0].purpose.startswith("Sondertilgung "))

    def test_manual_interest_guard_and_ab_datum(self):
        today = date(2026, 11, 4)
        # Jan..Okt manuell gebucht, Automatik ab 2026-11-01
        txs = F.ga_transactions(today, with_manual_interest_until=date(2026, 10, 1))
        led = make_ledger({"ga.vd": -1200000.0 + 10 * 6000 - 10 * 3000}, txs)
        res = plan_loan(led, loan_cfg(from_date="2026-11-01"), today)
        tilg = [p for p in res.proposals if p.kind == "repayment"]
        zins = [p for p in res.proposals if p.kind == "interest"]
        self.assertEqual(len(tilg), 1)                       # nur November
        self.assertEqual(len(zins), 0)                       # November-Ultimo noch nicht erreicht
        # Basis 2026 bleibt der Stand 31.12.2025 trotz manueller Buchungen
        self.assertTrue(any("Zinsbasis 2026 = 1.200.000,00" in i for i in res.info), res.info)
        # repayments and interest you booked yourself (no mark): the repayments count as booked, the months of your interest
        # are left to you -- one note, no warning, nothing twice
        txs2 = F.ga_transactions(today, with_manual_interest_until=date(2026, 10, 1))
        led2 = make_ledger({"ga.vd": -1200000.0}, txs2)
        res2 = plan_loan(led2, loan_cfg(from_date="2026-01-01"), today)
        self.assertEqual(len([p for p in res2.proposals if p.kind == "interest"]), 0)
        self.assertEqual([p.booking_date for p in res2.proposals if p.kind == "repayment"], [date(2026, 11, 1)])
        self.assertFalse(res2.warnings, res2.warnings)
        own = [i for i in res2.info if "selbst gebucht" in i]
        self.assertEqual(len(own), 1); self.assertIn("01/2026", own[0]); self.assertIn("10/2026", own[0])

    def test_missing_base_warns(self):
        today = date(2026, 6, 1)
        led = make_ledger({"ga.vd": -1200000.0}, [F.tx("ga.vd", date(2026, 2, 1), -1200000.0, "V", "Start")])
        res = plan_loan(led, loan_cfg(source_accounts=[], expected_monthly=False), today)
        self.assertTrue(any("Jahresanfangsbasis" in w for w in res.warnings))
        self.assertEqual([p for p in res.proposals if p.kind == "interest"], [])
        cfg = loan_cfg(source_accounts=[], expected_monthly=False)
        cfg["interest"]["base_override"] = {"2026": 1200000}
        res = plan_loan(led, cfg, today)
        self.assertEqual(len([p for p in res.proposals if p.kind == "interest"]), 5)

    def test_base_from_before_what_was_read(self):
        """Only the last months read (Sync: months_back), and a loan older than that with no booking in the year before the rule
        starts: its balance at the start of the year comes from bookings before what was read (MoneyMoney's balance less what
        came later) -- interest from the first month, no warning. Found by test_rule_worlds (a loan quiet for a year): until then
        none for the whole first year."""
        today = date(2026, 6, 1)
        txs = [F.tx("ga.kk", date(y, m, 3), -1000.0, "Verkäufer", F.ANNUITY_TEXT, "", F.SELLER_IBAN)
               for y, m in ((2025, 11), (2025, 12), (2026, 1), (2026, 2), (2026, 3), (2026, 4), (2026, 5))]
        led = make_ledger({"ga.vd": -1200000.0}, txs)      # the loan since 2023: none of its bookings read
        led.since = date(2024, 1, 1)
        limited = {"balance": {"months_back": 24}}
        cfg = loan_cfg(from_date="2025-11-01", interest={"model": "yearly_base", "rate_list": [{"from_date": "2023-01-01", "percent": 3.0}],
                                                         "booking_day": "ultimo"})
        res = plan_loan(led, cfg, today, limited)
        self.assertFalse([w for w in res.warnings if "Jahresanfangsbasis" in w], res.warnings)
        zins = {p.booking_date: p.amount for p in res.proposals if p.kind == "interest"}
        self.assertEqual(sorted(zins), [date(2025, 11, 30), date(2025, 12, 31), date(2026, 1, 31), date(2026, 2, 28), date(2026, 3, 31),
                                        date(2026, 4, 30), date(2026, 5, 31)])
        self.assertAlmostEqual(zins[date(2025, 11, 30)], -3000.0, 2)            # 1.2 million x 3 % / 12
        self.assertAlmostEqual(zins[date(2025, 12, 31)], -3000.0, 2)
        # a loan account begun during the year, all of it read, still has no base for that year (test_missing_base_warns)
        led = make_ledger({"ga.vd": -1200000.0}, txs[2:] + [F.tx("ga.vd", date(2025, 2, 1), -1200000.0, "V", "Start")])
        res = plan_loan(led, loan_cfg(from_date="2025-11-01", interest=cfg["interest"]), today, limited)
        self.assertTrue([w for w in res.warnings if "Jahresanfangsbasis" in w and "2025" in w], res.warnings)

    def test_start_balance_is_no_base_with_everything_read(self):
        """Everything read (months_back 0, the default): an account did not exist before its first booking -- a start balance in
        MoneyMoney without a booking, or a rest of it beside the payout, is no base for the year: the warning, no interest."""
        cfg = lambda f: loan_cfg(from_date=f, interest={"model": "yearly_base", "rate_list": [{"from_date": "2025-01-01", "percent": 3.0}],
                                                       "booking_day": "ultimo"})
        pay = lambda months: [F.tx("ga.kk", date(2025, m, 3), -1000.0, "Verkäufer", F.ANNUITY_TEXT, "", F.SELLER_IBAN) for m in months]
        for config in (None, {"balance": {"months_back": 0}}):
            # opened in July with a start balance of -200,000 and no booking in the loan account
            led = make_ledger({"ga.vd": -200000.0}, pay(range(7, 12)))
            res = plan_loan(led, cfg("2025-07-01"), date(2025, 12, 15), config)
            self.assertTrue([w for w in res.warnings if "Jahresanfangsbasis" in w and "2025" in w], res.warnings)
            self.assertEqual([p for p in res.proposals if p.kind == "interest"], [])
            # a payout of -200,000 on 1 March beside a start balance of 0.50
            led = make_ledger({"ga.vd": -199999.5}, pay(range(3, 12)) + [F.tx("ga.vd", date(2025, 3, 1), -200000.0, "V", "Auszahlung")])
            res = plan_loan(led, cfg("2025-03-01"), date(2025, 12, 15), config)
            self.assertTrue([w for w in res.warnings if "Jahresanfangsbasis" in w and "2025" in w], res.warnings)
            self.assertEqual([p for p in res.proposals if p.kind == "interest"], [])

    def test_overpaid_loan_bears_no_interest(self):
        """A loan paid down to zero or past it (its balance on the other side): no interest for a month that begins so, in both
        models (the yearly base no longer applies once the loan is gone, and December then takes no rest) -- and while it is
        overpaid a note names the month it became so (decided 2026-11-23); before, interest as ever."""
        txs = [F.tx("ga.vd", date(2025, 12, 1), -1000.0, "Bank", "Auszahlung"), F.tx("ga.vd", date(2026, 2, 10), 1500.0, "Bank", "Sondertilgung")]
        fresh = lambda: make_ledger({"ga.vd": 500.0}, txs)           # (each run its own: a run's proposals stand in its ledger)
        rates = [{"from_date": "2025-12-01", "percent": 6.0}]
        monthly = loan_cfg(from_date="2026-01-01", interest={"model": "remaining_debt_monthly", "rate_list": rates})
        yearly = loan_cfg(from_date="2026-01-01", interest={"model": "yearly_base", "rate_list": rates, "booking_day": "ultimo"})
        res = plan_loan(fresh(), monthly, date(2026, 4, 2))
        self.assertEqual({p.booking_date.month: p.amount for p in res.proposals if p.kind == "interest"}, {1: -5.0, 2: -5.03})     # none after February
        self.assertEqual([w for w in res.warnings if "überzahlt" in w and "02/2026" in w and "Verkäuferdarlehen" in w], [w for w in res.warnings if "überzahlt" in w])
        self.assertEqual(len([w for w in res.warnings if "überzahlt" in w]), 1)
        res = plan_loan(fresh(), yearly, date(2027, 3, 2))
        zins = {(p.booking_date.year, p.booking_date.month): p.amount for p in res.proposals if p.kind == "interest"}
        self.assertEqual(zins, {(2026, 1): -5.0, (2026, 2): -5.0})                                 # (no December rest: the year was not whole)
        self.assertEqual(len([w for w in res.warnings if "überzahlt" in w and "02/2026" in w]), 1, res.warnings)
        # overpaid before "Buchen ab": the note names the month it really became so
        res = plan_loan(fresh(), dict(monthly, from_date="2026-04-01"), date(2026, 5, 2))
        self.assertTrue([w for w in res.warnings if "überzahlt" in w and "02/2026" in w], res.warnings)
        # a base you set for the year applies as set -- then no note that would say otherwise
        own = loan_cfg(from_date="2026-01-01", interest={"model": "yearly_base", "rate_list": rates, "booking_day": "ultimo", "base_override": {"2026": 1000}})
        res = plan_loan(fresh(), own, date(2026, 6, 2))
        self.assertEqual(len([p for p in res.proposals if p.kind == "interest"]), 5); self.assertFalse([w for w in res.warnings if "überzahlt" in w])
        # owed again later: no note any more -- and interest again
        led2 = make_ledger({"ga.vd": -500.0}, txs + [F.tx("ga.vd", date(2026, 3, 2), -1000.0, "Bank", "Nachzahlung")])
        res = plan_loan(led2, monthly, date(2026, 5, 2))
        self.assertFalse([w for w in res.warnings if "überzahlt" in w], res.warnings)
        self.assertEqual({p.booking_date.month: p.amount for p in res.proposals if p.kind == "interest"}, {1: -5.0, 2: -5.03, 4: -2.55})      # (510,03 owed: the interest before counts)
        # a loan given (a receivable, as the page saves it) paid back past zero: the same
        led = make_ledger({"ga.vd": -500.0}, [F.tx("ga.vd", date(2025, 12, 1), 1000.0, "X", "Darlehen"), F.tx("ga.vd", date(2026, 1, 20), -1500.0, "X", "Rückzahlung")])
        res = plan_loan(led, dict(monthly, kind="forderung"), date(2026, 4, 2))
        self.assertEqual({p.booking_date.month: p.amount for p in res.proposals if p.kind == "interest"}, {1: 5.0})
        self.assertTrue([w for w in res.warnings if "überzahlt" in w and "01/2026" in w], res.warnings)

    def test_restschuld_monatlich_model(self):
        today = date(2026, 4, 2)
        txs = [F.tx("ga.vd", date(2025, 12, 1), -120000.0, "Bank", "Auszahlung")]
        for m in (1, 2, 3):
            txs.append(F.tx("ga.kk", date(2026, m, 1), -1000.0, "Bank", "Rate " + F.ANNUITY_TEXT, "", F.SELLER_IBAN))
        led = make_ledger({"ga.vd": -120000.0}, txs)
        cfg = loan_cfg(interest={"model": "remaining_debt_monthly", "rate_list": [{"from_date": "2025-12-01", "percent": 6.0}]})
        res = plan_loan(led, cfg, today)
        zins = [p for p in res.proposals if p.kind == "interest"]
        # Jan: 120.000 x 6 %/12 = 600; Feb: (120.000-1.000+600) ... Restschuld nach Rate und Zins
        self.assertEqual(len(zins), 3)
        self.assertAlmostEqual(zins[0].amount, -600.0, 2)
        self.assertAlmostEqual(zins[1].amount, -round((120000 - 1000 + 600) * 0.06 / 12, 2), 2)

    def test_no_payment_warning(self):
        today = date(2026, 11, 4)
        led = make_ledger({"ga.vd": -1200000.0}, F.ga_transactions(date(2026, 8, 1)))
        res = plan_loan(led, loan_cfg(), today)
        self.assertTrue(any("seit über 35 Tagen" in w for w in res.warnings))
        # Automatik gerade erst gestartet, Rate noch nicht gelaufen: nur Info
        led = make_ledger({"ga.vd": -1200000.0}, [F.tx("ga.vd", date(2025, 12, 1), -1200000.0, "V", "Start")])
        res = plan_loan(led, loan_cfg(from_date="2026-11-01"), today)
        self.assertFalse(any("keine passende Zahlung" in w for w in res.warnings))
        self.assertTrue(any("keine passende Zahlung" in i for i in res.info))
        # IBAN-only Erkennung mit Ausschlusstext
        txs = F.ga_transactions(today, extra=[F.tx("ga.kk", date(2026, 10, 20), -300.0, "Verkäufer", "Nebenkostenabrechnung", "", F.SELLER_IBAN)])
        led = make_ledger({"ga.vd": -1200000.0}, txs)
        cfg = loan_cfg(detection={"counter_iban": F.SELLER_IBAN, "exclude_text": ["Nebenkosten"]})
        res = plan_loan(led, cfg, today)
        self.assertEqual(len([p for p in res.proposals if p.kind == "repayment"]), 11)

    def test_payments_in_another_currency_book_nothing(self):
        """Kontor does not convert: a payment from an account kept in another currency than the loan account is no repayment of
        the same amount (1,000 EUR are not 1,000 CHF) -- nothing is booked, neither repayment nor the interest that rests on it,
        and the rule and the check of the settings say why. The same currency on both sides books as always."""
        import core
        today = date(2026, 3, 4)
        cfg = loan_cfg(loan_account=F.uid("ga.vd"), source_accounts=[F.uid("ga.kk")], detection={"counter_iban": F.SELLER_IBAN})

        def led(loan, source):
            raw = F.accounts_raw({"ga.vd": -100000.0})
            for a in raw:
                cur = {F.uid("ga.vd"): loan, F.uid("ga.kk"): source}.get(a["uuid"])
                if cur:
                    a["currency"], a["balance"] = cur, [[a["balance"][0][0], cur]]
            out = Ledger(accounts_from_export(raw), tx_from_export([F.tx("ga.vd", date(2025, 6, 1), -100000.0, "Bank", "Auszahlung"),
                                                                    F.tx("ga.kk", date(2026, 2, 1), -1000.0, "Verkäufer", "Rate", "Umbuchung", F.SELLER_IBAN)]))
            out.since = date(2000, 1, 1)
            return out
        why = "Darlehen „Verkäuferdarlehen“: Stadtbank Kontokorrent wird in einer anderen Währung geführt als das Darlehenskonto – Kontor rechnet nicht um. Es wird nichts gebucht."
        for loan, source in (("CHF", "EUR"), ("EUR", "USD"), ("CHF", "USD")):
            L = led(loan, source)
            res = plan_loan(L, cfg, today)
            self.assertEqual((res.proposals, res.warnings), ([], [why]), (loan, source))
            self.assertEqual(plan_all(L.fork(), {"loans": [cfg]}, today).proposals, [])
            self.assertIn({"severity": "warning", "text": why}, core.check_config(L, [], core.merged_config({"loans": [cfg]})))
        for cur in ("EUR", "CHF"):                           # one currency: the repayment as paid, the interest in the loan's own
            L = led(cur, cur)
            res = plan_loan(L, cfg, today)
            self.assertEqual([(p.kind, p.amount) for p in res.proposals if p.kind == "repayment"], [("repayment", 1000.0)], cur)
            self.assertTrue([p for p in res.proposals if p.kind == "interest"], cur)
            self.assertFalse([w for w in res.warnings if "Währung" in w], cur)
            self.assertFalse([f for f in core.check_config(L, [], core.merged_config({"loans": [cfg]})) if "Währung" in f["text"]], cur)
        # two such accounts: named in the plural ("A, B werden ... geführt", not "wird")
        two = dict(cfg, source_accounts=[F.uid("ga.kk"), F.uid("gb.kk")])
        L = led("CHF", "EUR")
        both = ("Darlehen „Verkäuferdarlehen“: Stadtbank Kontokorrent, Stadtbank Kontokorrent werden in einer anderen Währung geführt als das Darlehenskonto – "
                "Kontor rechnet nicht um. Es wird nichts gebucht.")
        self.assertEqual(plan_loan(L, two, today).warnings, [both])
        self.assertIn({"severity": "warning", "text": both}, core.check_config(L, [], core.merged_config({"loans": [two]})))


    def test_a_payment_turned_down_does_not_take_anothers_booking(self):
        """Two instalments a few days apart, one booked by hand, the other turned down ("Don't book"): the booking is the one's it
        stands for -- taken for the other's, Kontor proposed the first again and the repayment stood twice."""
        today = date(2026, 11, 4)
        pays = [F.tx("ga.kk", d, -6000.0, "Verkäufer", "Rate Urkunde 1234/2025", "", F.SELLER_IBAN) for d in (date(2026, 10, 1), date(2026, 10, 3))]
        hand = F.tx("ga.vd", date(2026, 10, 2), 6000.0, "Verkäufer", "Tilgung von Hand")
        led0 = make_ledger({"ga.vd": -1200000.0}, pays)
        loan = led0.resolve("Verkäuferdarlehen")
        cfg = loan_cfg(from_date="2026-10-01", expected_monthly=False)
        ids = [t.id for t in sorted((t for t in led0.txs if t.amount == -6000.0), key=lambda t: t.booking_date)]
        for turned in ids:
            with self.subTest(turned=ids.index(turned)):
                led = make_ledger({"ga.vd": -1200000.0}, pays + [hand])
                res = plan_loan(led, cfg, today, skip={bkey(loan.uuid, "#kontor-tx-%d" % turned)})
                self.assertEqual([p for p in res.proposals if p.kind == "repayment"], [])
                self.assertEqual([x.purpose for x in res.booked], ["Tilgung von Hand"])

    def test_two_payments_find_two_bookings(self):
        """Two instalments a week apart, each booked by hand six days later: both are booked -- the nearest first would give the
        second the first one's booking and book the first again. Of the ways to pair as many, the fewest days apart."""
        for pays, hand in (((1, 8), (7, 14)), ((1, 6), (6, 13)), ((1, 4), (4, 11)), ((8, 1), (14, 7)), ((3, 17), (3, 17))):
            led = make_ledger({"ga.vd": -1200000.0}, [F.tx("ga.kk", date(2026, 10, d), -6000.0, "Verkäufer", "Rate Urkunde 1234/2025", "", F.SELLER_IBAN) for d in pays]
                              + [F.tx("ga.vd", date(2026, 10, d), 6000.0, "Verkäufer", "Tilgung von Hand") for d in hand])
            res = plan_loan(led, loan_cfg(from_date="2026-10-01", expected_monthly=False), date(2026, 11, 4))
            self.assertEqual(([p for p in res.proposals if p.kind == "repayment"], len(res.booked)), ([], 2), (pays, hand))

    def test_random_payments_and_bookings_pair_as_many_as_can_be(self):
        """Random payments and bookings of few amounts close together: what is proposed is what no booking can stand for -- against
        every way to pair them, tried out; of the ways to pair as many, the days between them are the fewest."""
        from rules import SAME_PAYMENT_DAYS, _stand_ins

        def ways(ps, xs):
            if not ps:
                return (0, 0)
            t, rest = ps[0], ps[1:]
            return max([ways(rest, xs)] + [(n + 1, d - g) for x in xs if round(x.amount + t.amount, 2) == 0 and (g := abs((x.booking_date - t.booking_date).days)) <= SAME_PAYMENT_DAYS
                                          for n, d in [ways(rest, [y for y in xs if y is not x])]])
        for seed in F.fuzz_seeds("Tilgung zuordnen"):
            with self.subTest(seed=seed), F.case(seed):
                rnd = random.Random("stand-ins %d" % seed)
                day = lambda: date(2026, 10, 1) + timedelta(days=rnd.randint(0, 27))
                amounts = [rnd.randint(1, 900000) / 100 for _ in range(rnd.randint(1, 2))]
                led = make_ledger({"ga.vd": -1200000.0}, [F.tx("ga.kk", day(), -rnd.choice(amounts), "Verkäufer", "Rate Urkunde 1234/2025", "", F.SELLER_IBAN) for _ in range(rnd.randint(1, 5))]
                                  + [F.tx("ga.vd", day(), rnd.choice(amounts), "Verkäufer", "Tilgung von Hand") for _ in range(rnd.randint(0, 5))])
                loan = led.resolve("Verkäuferdarlehen")
                pays = [t for t in led.txs if t.account_uuid != loan.uuid and t.name == "Verkäufer"]; hand = [t for t in led.txs if t.purpose == "Tilgung von Hand"]
                most = ways(pays, hand); got = _stand_ins(pays, hand)
                self.assertEqual((len(got), -sum(abs((x.booking_date - t.booking_date).days) for t, x in got)), most)
                self.assertEqual((len({id(t) for t, _ in got}), len({id(x) for _, x in got})), (len(got), len(got)))
                res = plan_loan(led, loan_cfg(from_date="2026-09-01", expected_monthly=False), date(2026, 11, 4))
                self.assertEqual(sum(p.kind == "repayment" for p in res.proposals), len(pays) - most[0])


def company_cfg(**over):
    cfg = {"areas": [{"id": "p", "name": "Privat", "kind": "private", "main_area": True, "accounts": [F.uid("priv") + " | Privat"]},
                        {"id": "a", "name": "Alpha GbR", "kind": "company", "share": 0.4, "accounts": [F.uid("ga") + " | Alpha GbR"]},
                        {"id": "b", "name": "Beta GbR", "kind": "company", "share": 0.4, "accounts": [F.uid("gb") + " | Beta GbR"]}],
           "companies": [{"area": "a", "participation": F.uid("priv.bet.ga") + " | Beteiligung an Alpha GbR"}]}
    cfg.update(over)
    return cfg


class RoundingTests(unittest.TestCase):
    def test_half_a_cent_goes_up(self):
        """Amounts are rounded as in commerce: half a cent away from zero -- not to the even cent, not by the binary form."""
        from model import cents
        self.assertEqual([cents(x) for x in (0.625, 0.615, 1.005, 2.675, 625.025, -0.625, 0.0, 12.344999, 49001.225)],
                         [0.63, 0.62, 1.01, 2.68, 625.03, -0.63, 0.0, 12.34, 49001.23])
        self.assertEqual(round(0.625, 2), 0.62)                      # what round() alone would do
        # interest of a month on 150.00 at 5 %: 0.625 -> 0.63
        today = date(2026, 11, 4)
        led = make_ledger({"ga.vd": -150.0}, [])
        cfg = company_cfg(companies=[], loans=[loan_cfg(from_date="2026-10-01", interest={
            "model": "remaining_debt_monthly", "rate_list": [{"from_date": "2025-11-20", "percent": 5.0}], "booking_day": "ultimo"})])
        res = plan_all(led, cfg, today)
        zins = [p for p in res.proposals if p.kind == "interest"]
        self.assertEqual([abs(p.amount) for p in zins], [0.63], [(p.kind, p.amount) for p in res.proposals])

    RATE = {"rate_list": [{"from_date": "2025-11-20", "percent": 4.1}], "booking_day": "ultimo"}

    def loan(self, debt, today, booked=(), **cfg):
        """A loan of `debt` since December 2025 at 4.1 %, with interest booked already ((day, amount, base written) ...)."""
        txs = [F.tx("ga.vd", date(2025, 12, 1), -debt, "V", "Start")]
        for d, amount, base in booked:
            txs.append(F.tx("ga.vd", d, -amount, "Verkäufer", "Zinsen %02d/%d · 4,1 %% p.a. auf %s · #kontor-zins-%d-%02d" % (
                d.month, d.year, base, d.year, d.month), "Zinsen"))
        led = make_ledger({"ga.vd": round(-debt - sum(a for _, a, _ in booked), 2)}, txs)
        return led, plan_loan(led, loan_cfg(source_accounts=[], expected_monthly=False, **cfg), today)

    def test_interest_is_computed_exactly_and_then_rounded(self):
        """Interest is multiplied out exactly (the rate as it is written: 4.1 is 4.1) and only then rounded. As floats half a
        cent was lost on the way: 50,025.00 x 4.1 % = 2,051.025 gave 2,051.02, 50,100.00 x 4.1 % / 12 = 171.175 gave 171.17."""
        from model import cents, part
        self.assertEqual((cents(50025.0 * 4.1 / 100.0), cents(50100.0 * 4.1 / 1200.0)), (2051.02, 171.17))      # the floats' way
        self.assertEqual((part(50025.0, 4.1, 100), part(50100.0, 4.1, 1200)), (2051.03, 171.18))
        self.assertEqual([part(1234.57, 0.5), part(-1234.57, 0.5), part(100, 1, 3), part(200, 1, 3), part(2051.10, 1, 12), part(99999.99, 0.005)],
                         [617.29, -617.29, 33.33, 66.67, 170.93, 500.0])
        self.assertEqual(part(50024.999999999996, 4.1, 100), 2051.03)                # a balance summed up as floats: its cents count
        # on the base of the year: the year's interest 2,051.03 -- eleven twelfths to the cent, December the rest
        led, res = self.loan(50025.0, date(2027, 1, 5), interest=dict(self.RATE, model="yearly_base"))
        z = [round(-p.amount, 2) for p in res.proposals if p.kind == "interest" and p.booking_date.year == 2026]
        self.assertEqual((z[:11], z[11], round(sum(z), 2)), ([170.92] * 11, 170.91, 2051.03))
        self.assertTrue(any("2.051,03" in i for i in res.info), res.info)
        # on the remaining debt, month by month
        led, res = self.loan(50100.0, date(2026, 11, 4), from_date="2026-10-01", interest=dict(self.RATE, model="remaining_debt_monthly"))
        self.assertEqual([p.amount for p in res.proposals if p.kind == "interest"], [-171.18])
        # a twelfth at half a cent goes up as well (2,051.10 / 12 = 170.925; as floats 170.92): the year still adds up
        led, res = self.loan(68370.0, date(2027, 1, 5), interest={"model": "yearly_base", "rate_list": [{"from_date": "2025-11-20", "percent": 3.0}], "booking_day": "ultimo"})
        z = [round(-p.amount, 2) for p in res.proposals if p.kind == "interest" and p.booking_date.year == 2026]
        self.assertEqual((z[:11], z[11], round(sum(z), 2)), ([170.93] * 11, 170.87, 2051.10))

    def test_interest_booked_as_floats_before_stays(self):
        """Interest Kontor booked up to 3.16.99 (a cent less at half a cent) is its own: never booked again, no note for that
        cent -- and still noted when the debt it was computed from really changed. A year begun with a twelfth a cent lower
        goes on with it, so that its months add up to the year's interest."""
        import rules
        end = lambda m: date(2026, m + 1, 1) - timedelta(days=1) if m < 12 else date(2026, 12, 31)
        # on the remaining debt: October booked as 171.17 -- nothing new, nothing noted
        led, res = self.loan(50100.0, date(2026, 11, 4), [(end(10), 171.17, "50.100,00 €")], from_date="2026-10-01",
                             interest=dict(self.RATE, model="remaining_debt_monthly"))
        self.assertEqual((res.proposals, res.warnings), ([], []))
        # ... on the base of the year: ten months of 2,051.02 booked -- November follows, the year's rest in December
        booked = [(end(m), 170.92, "50.025,00 €") for m in range(1, 11)]
        led, res = self.loan(50025.0, date(2027, 1, 5), booked, interest=dict(self.RATE, model="yearly_base"))
        z = [(p.booking_date.month, round(-p.amount, 2)) for p in res.proposals if p.booking_date.year == 2026]
        self.assertEqual((z, res.warnings), ([(11, 170.92), (12, 170.91)], []))
        # the twelfth itself a cent lower as floats (170.92 instead of 170.93): the year goes on with it and adds up
        self.assertEqual((rules._interest_floats("yearly_base", 68370.0, 3.0, 1), rules._interest_of("yearly_base", 68370.0, 3.0, 1)), (170.92, 170.93))
        rate3 = {"model": "yearly_base", "rate_list": [{"from_date": "2025-11-20", "percent": 3.0}], "booking_day": "ultimo"}
        cfg3 = dict(interest=rate3, booking={"counterparty": "Verkäufer", "interest_text": "Zinsen {month} · {percent} % p.a. auf {base} · {tag}"})
        txs = [F.tx("ga.vd", date(2025, 12, 1), -68370.0, "V", "Start")] + [
            F.tx("ga.vd", end(m), -170.92, "Verkäufer", "Zinsen %02d/2026 · 3 %% p.a. auf 68.370,00 € · #kontor-zins-2026-%02d" % (m, m), "Zinsen") for m in range(1, 11)]
        led = make_ledger({"ga.vd": round(-68370.0 - 10 * 170.92, 2)}, txs)
        res = plan_loan(led, loan_cfg(source_accounts=[], expected_monthly=False, **cfg3), date(2027, 1, 5))
        z = [(p.booking_date.month, round(-p.amount, 2)) for p in res.proposals if p.booking_date.year == 2026]
        self.assertEqual((z, res.warnings), ([(11, 170.92), (12, 170.98)], []))
        self.assertEqual(round(10 * 170.92 + sum(a for _, a in z), 2), 2051.10)
        # a whole year booked that way (its December the floats' rest): nothing new, nothing noted
        txs += [F.tx("ga.vd", end(11), -170.92, "Verkäufer", "Zinsen 11/2026 · 3 % p.a. auf 68.370,00 € · #kontor-zins-2026-11", "Zinsen"),
                F.tx("ga.vd", end(12), -170.98, "Verkäufer", "Zinsen 12/2026 · 3 % p.a. auf 68.370,00 € · #kontor-zins-2026-12", "Zinsen")]
        led = make_ledger({"ga.vd": round(-68370.0 - 2051.10, 2)}, txs)
        res = plan_loan(led, loan_cfg(source_accounts=[], expected_monthly=False, **cfg3), date(2027, 1, 5))
        self.assertEqual(([p for p in res.proposals if p.booking_date.year == 2026], res.warnings), ([], []))
        # booked a cent lower, and the debt it was computed from has changed since (a payment entered later): still noted
        txs = [F.tx("ga.vd", date(2025, 12, 1), -50100.0, "V", "Start"),
               F.tx("ga.vd", end(10), -171.17, "Verkäufer", "Zinsen 10/2026 · 4,1 % p.a. auf 50.100,00 € · #kontor-zins-2026-10", "Zinsen"),
               F.tx("ga.vd", date(2026, 9, 20), 20000.0, "Ich", "Sondertilgung, nachgetragen")]
        led = make_ledger({"ga.vd": round(-50100.0 - 171.17 + 20000.0, 2)}, txs)
        res = plan_loan(led, loan_cfg(source_accounts=[], expected_monthly=False, from_date="2026-10-01",
                                      interest=dict(self.RATE, model="remaining_debt_monthly")), date(2026, 11, 4))
        self.assertEqual(res.proposals, [])
        self.assertEqual(len(res.warnings), 1); self.assertIn("10/2026: −102,84 € statt −171,17 €", res.warnings[0])

    def test_share_of_a_value_is_exact_and_what_is_booked_stays(self):
        """A participation: share x value multiplied out exactly, then rounded (50 % of 1,234.57 = 617.285 -> 617.29; as floats
        617.28). A balance Kontor booked the floats' way stays while nothing new came in the company -- no booking for that
        cent; the next change brings the exact value."""
        today = date(2026, 11, 4)
        cfg = company_cfg()
        cfg["areas"][1]["share"] = 0.5
        raw = {"ga.kk": 1234.57, "ga.immo": 0.0, "ga.vd": 0.0, "ga.kap.a": 0.0, "ga.kap.b": 0.0}
        self.assertEqual(round(0.5 * 1234.57, 2), 617.28)
        led = make_ledger(dict(raw, **{"priv.bet.ga": 0.0}), [F.tx("ga.kk", date(2026, 10, 1), 1234.57, "Kunde", "Rechnung")])
        res = plan_all(led, cfg, today)
        self.assertEqual([(p.kind, p.amount) for p in res.proposals], [("value", 617.29)])
        self.assertIn("= 617,29 €", res.proposals[0].purpose)
        self.assertEqual(plan_all(led, cfg, today).proposals, [])
        # booked as 617.28 by Kontor after the company's last transaction: stays, shown as settled
        pay = F.tx("ga.kk", date(2026, 10, 1), 1234.57, "Kunde", "Rechnung")
        old = F.tx("priv.bet.ga", date(2026, 10, 1), 617.28, "Alpha GbR", "Anteilswertanpassung: 50 % × 1.234,57 € (Wert Alpha GbR) = 617,28 € · #kontor-wert-20261001-1")
        for start in ("", "all", "2026-09-01"):
            for cycle in ("daily", "monthly"):
                cfg["companies"][0].update(retroactive_from=start, cycle=cycle)
                led = make_ledger(dict(raw, **{"priv.bet.ga": 617.28}), [pay, old])
                res = plan_all(led, cfg, today)
                self.assertEqual(([p.amount for p in res.proposals], res.warnings), ([], []), (start, cycle))
                if cycle == "daily":
                    self.assertEqual([(pv["ist"], pv["soll"], pv["diff"], pv["open"]) for pv in res.preview], [(617.28, 617.28, 0.0, 0)])
        cfg["companies"][0].update(retroactive_from="", cycle="daily")
        # something new in the company since (two cents more: 618.29 x 50 %... the exact value from now on)
        more = F.tx("ga.kk", date(2026, 11, 3), 0.02, "Bank", "Habenzins")
        led = make_ledger(dict(raw, **{"priv.bet.ga": 617.28, "ga.kk": 1234.59}), [pay, old, more])
        self.assertEqual([p.amount for p in plan_all(led, cfg, today).proposals], [0.02])       # 617.30 (exactly 617.295 -> up)
        # the balance at the floats' value without a booking of Kontor's after the last change (entered by hand, say): exact
        hand = F.tx("priv.bet.ga", date(2026, 9, 1), 617.28, "Ich", "Anfangsstand")
        led = make_ledger(dict(raw, **{"priv.bet.ga": 617.28}), [hand, F.tx("ga.kk", date(2026, 10, 1), 1234.57, "Kunde", "Rechnung")])
        self.assertEqual([p.amount for p in plan_all(led, cfg, today).proposals], [0.01])
        # at the floats' value only as a sum: Kontor's adjustment of October, then one of September approved later (it came in
        # last, but for an earlier day) -- no balance Kontor computed that way: booked to the exact value (3.17.78; before it
        # stayed a cent short: a night's random case)
        pay = F.tx("ga.kk", date(2026, 10, 1), 1234.57, "Kunde", "Rechnung")
        octo = F.tx("priv.bet.ga", date(2026, 10, 1), 617.27, "Alpha GbR", "Anteilswertanpassung · #kontor-wert-20261001-1")
        sept = F.tx("priv.bet.ga", date(2026, 9, 30), 0.01, "Alpha GbR", "Anteilswertanpassung · #kontor-wert-20260930-1")
        for cycle in ("daily", "monthly"):
            cfg["companies"][0].update(retroactive_from="all", cycle=cycle)
            led = make_ledger(dict(raw, **{"priv.bet.ga": 617.28}), [pay, octo, sept])
            self.assertEqual(round(sum(p.amount for p in plan_all(led, cfg, today).proposals if p.kind == "value"), 2), 0.01, cycle)
            # ... and in the order they came in (September first): Kontor's last adjustment set that balance -- it stays
            led = make_ledger(dict(raw, **{"priv.bet.ga": 617.28}), [pay, dict(sept, id=octo["id"]), dict(octo, id=sept["id"])])
            self.assertEqual([p.amount for p in plan_all(led, cfg, today).proposals if p.kind == "value" and p.booking_date >= date(2026, 10, 1)], [], cycle)
        # the adjustment's text names the value it was made with: the same -- the cent of old stays; another (a booking of the company
        # moved to another day since, no newer one) -- the exact value (a night of 3.18.475)
        cfg["companies"][0].update(retroactive_from="", cycle="daily")
        for said, want in (("1.234,57 €", []), ("1.234,56 €", [0.01])):
            octo = F.tx("priv.bet.ga", date(2026, 10, 1), 617.28, "Alpha GbR", "Anteilswertanpassung: 50 %% × %s (Wert Alpha GbR) = 617,28 € · #kontor-wert-20261001-1" % said)
            led = make_ledger(dict(raw, **{"priv.bet.ga": 617.28}), [pay, octo])
            self.assertEqual([p.amount for p in plan_all(led, cfg, today).proposals], want, said)
        # a cent of old that stays (617.28 in October), and earlier days to book whose sum is nothing (deleted in MoneyMoney):
        # made last, they end the October cent's stay -- booked in the same run, nothing waits again right after (a night of 3.18.299)
        early = [F.tx("ga.kk", date(2026, 8, 3), 100.0, "Kunde", "Rechnung"), F.tx("ga.kk", date(2026, 9, 3), -100.0, "Kunde", "Storno")]
        pay = F.tx("ga.kk", date(2026, 10, 1), 1234.57, "Kunde", "Rechnung")
        for cycle in ("daily", "monthly"):
            cfg["companies"][0].update(retroactive_from="all", cycle=cycle)
            octo = F.tx("priv.bet.ga", date(2026, 10, 1), 617.28, "Alpha GbR", "Anteilswertanpassung · #kontor-wert-20261001-1")
            led = make_ledger(dict(raw, **{"priv.bet.ga": 617.28}), early + [pay, octo])
            res = plan_all(led, cfg, today)
            value = [(p.booking_date, p.amount) for p in res.proposals if p.kind == "value"]
            days = [date(2026, 8, 3), date(2026, 9, 3), date(2026, 10, 1)] if cycle == "daily" else [date(2026, 8, 31), date(2026, 9, 30), date(2026, 10, 31)]
            self.assertEqual(value, list(zip(days, [50.0, -50.0, 0.01])), cycle)
            self.assertEqual([pv["soll"] for pv in res.preview], [617.29], cycle)                  # the Soll shown: what it is then
            self.assertAlmostEqual(led.resolve("Beteiligung an Alpha GbR").balance, 617.29, 2)
            self.assertEqual([p.amount for p in plan_all(led, cfg, today).proposals], [], cycle)     # booked: nothing waits
        cfg["companies"][0].update(retroactive_from="", cycle="daily")


class CompanyTests(unittest.TestCase):
    def test_participation_value(self):
        today = date(2026, 11, 4)
        led = make_ledger({}, [])
        res = plan_all(led, company_cfg(), today)
        ga_value = 40000 + 1500000 - 1200000 - 120000 - 120000      # = 100.000 (capital accounts are debts of the company)
        want = round(0.4 * ga_value, 2)
        self.assertEqual(len(res.proposals), 1)
        self.assertEqual((res.proposals[0].kind, res.proposals[0].booking_date), ("value", today))
        self.assertAlmostEqual(res.proposals[0].amount, want - (-90000.0), 2)
        self.assertEqual(led.resolve("Beteiligung an Alpha GbR").balance, want)
        items = [dict(pv).pop("items", None) for pv in res.preview]                # what it would book, for the side panel
        self.assertEqual([(x["date"], x["amount"]) for x in items[0]], [(today.isoformat(), round(want + 90000.0, 2))])
        self.assertEqual([{k: v for k, v in pv.items() if k != "items"} for pv in res.preview], [{"kind": "participation", "area": "a", "target": F.uid("priv.bet.ga"), "ist": -90000.0, "retro_count": 0, "open": 1,
                                        "back_sum": 0.0, "unknown": [], "cycle": "daily", "soll": want, "source": float(ga_value), "diff": want + 90000.0,
                                        "begin": None, "booked_today": False, "booked": 0, "booked_items": [], "booked_ids": []}])
        again = plan_all(led, company_cfg(), today)
        self.assertEqual(again.proposals, [])        # again: nothing
        # ... and the one planned before counts as booked (listed on a click: Kontor's, planned in this run, not yet in MoneyMoney)
        self.assertEqual((again.preview[0]["booked"], [(x["date"], x["amount"], x["hand"], x["planned"]) for x in again.preview[0]["booked_items"]]),
                         (1, [(today.isoformat(), round(want + 90000.0, 2), False, True)]))
        # an account of the company in another currency: Kontor does not convert, so the value is unknown -- nothing is booked
        # (not its amount taken as euros), and it says why; out of the value (your choice), the rest is booked as before
        raw = F.accounts_raw({})
        usd = next(a for a in raw if a["uuid"] == F.uid("ga.kk")); usd["currency"] = "USD"; usd["balance"] = [[40000.0, "USD"]]
        fx = Ledger(accounts_from_export(raw), tx_from_export([]))
        res = plan_all(fx, company_cfg(), today)
        self.assertEqual(res.proposals, [])
        self.assertTrue(any("anderen Währung" in i and "Stadtbank Kontokorrent" in i for i in res.warnings), res.warnings)
        self.assertEqual([(pv["soll"], pv["source"], pv["diff"], pv["open"]) for pv in res.preview], [(None, None, None, 0)])
        res = plan_all(fx, company_cfg(balance={"roles": {F.uid("ga.kk"): "ignore"}}), today)
        self.assertEqual([round(p.amount, 2) for p in res.proposals], [round(0.4 * (ga_value - 40000) + 90000.0, 2)])
        # the share comes only from the area; without it nothing is booked
        cfg = company_cfg(); cfg["areas"][1].pop("share")
        res = plan_all(make_ledger({}, []), cfg, today)
        self.assertEqual(res.proposals, []); self.assertTrue(any("Anteil fehlt" in w for w in res.warnings))

    def test_loans_before_participation_and_equity_roles(self):
        today = date(2026, 11, 4)
        led = make_ledger({"ga.vd": -1200000.0}, F.ga_transactions(today))
        config = company_cfg(loans=[loan_cfg()])
        res = plan_all(led, config, today)
        wert = [p for p in res.proposals if p.kind == "value"]
        self.assertEqual(len(wert), 1)
        ga_value = 40000 + 1500000 + (-1200000 + 11 * 6000 - 10 * 3000) - 240000
        self.assertAlmostEqual(wert[0].amount, round(0.4 * ga_value, 2) + 90000.0, 2)
        # capital accounts left out of the balance sheet (contingent/ignored) are not part of its value
        led2 = make_ledger({"ga.vd": -1200000.0}, F.ga_transactions(today))
        config["balance"] = {"roles": {F.uid("ga.kap.a") + " | Kapitalkonto A": "ignore", F.uid("ga.kap.b") + " | Kapitalkonto B": "ignore"}}
        wert2 = [p for p in plan_all(led2, config, today).proposals if p.kind == "value"]
        self.assertAlmostEqual(wert2[0].amount, round(0.4 * (ga_value + 240000), 2) + 90000.0, 2)

    def test_counter_account(self):
        """A counter account mirrors each booking (see MirrorTests); its text names the original account."""
        today = date(2026, 11, 4)
        led = make_ledger({}, [F.tx("gb.kap.a", date(2026, 9, 1), -5000.0, "Ich", "Einlage")])
        cfg = company_cfg(companies=[{"area": "b", "retroactive_from": "all"}], account_mirrors=[
            {"a": F.uid("priv.bet.gb") + " | Beteiligung an Beta GbR", "b": F.uid("gb.kap.a") + " | Kapitalkonto A", "from_date": "all"}])
        res = plan_all(led, cfg, today)
        self.assertEqual([(p.kind, p.amount, p.booking_date) for p in res.proposals], [("mirror", 5000.0, date(2026, 9, 1))])
        self.assertTrue(res.proposals[0].tag.startswith("#kontor-gk-"))
        self.assertIn("Einlage · gespiegelt von Kapitalkonto A · #kontor-gk-", res.proposals[0].purpose)
        self.assertEqual(res.proposals[0].payee, "Beta GbR")              # the sender is the company, not its account
        self.assertEqual(res.preview[0]["i"], 0)

    def test_back_to_month_ends(self):
        today = date(2026, 11, 4)
        led = make_ledger({"ga.vd": -1200000.0}, F.ga_transactions(today))
        cfg = company_cfg(loans=[loan_cfg()])
        cfg["companies"][0].update(retroactive_from="2026-03-01", cycle="monthly")
        res = plan_all(led, cfg, today, seen=Seen(Seen.top_id(led), today))
        wert = [p for p in res.proposals if p.kind == "value"]
        days = [p.booking_date for p in wert]
        self.assertEqual(days[:8], [date(2026, m + 1, 1) - timedelta(days=1) for m in range(3, 11)])      # 31.03. ... 31.10.
        target = led.resolve("Beteiligung an Alpha GbR")
        for p in wert[:8]:          # each month end shows the share of the company's value at that day
            accs = [a for a in led.descendants(F.uid("ga"))]
            v = round(sum(led.balance_at(a.uuid, p.booking_date) for a in accs), 2)
            self.assertAlmostEqual(led.balance_at(target.uuid, p.booking_date), round(0.4 * v, 2), 2)
        self.assertEqual(len({p.tag for p in wert}), len(wert))
        pv = [x for x in res.preview if x["kind"] == "participation"][0]
        self.assertEqual(pv["retro_count"], 8); self.assertTrue(all(p.retro and p.group == "a" for p in wert))
        self.assertEqual(len(wert), 8)                  # monthly: no booking today, the month runs until its end
        # a second run books nothing (the bookings are there now, every month end is checked again and right); a month later
        # only the month just ended -- new, so booked without asking when booking fully automatically
        self.assertEqual([p for p in plan_all(led, cfg, today).proposals if p.kind == "value"], [])
        later = plan_all(led, cfg, date(2026, 12, 2), seen=Seen(Seen.top_id(led), today))
        self.assertEqual([x for x in later.preview if x["kind"] == "participation"][0]["retro_count"], 0)
        self.assertEqual([(p.booking_date, p.retro) for p in later.proposals if p.kind == "value"], [(date(2026, 11, 30), False)])

    def test_book_today_once(self):
        """Monthly with "Heute buchen" (TODAY_KEY = today: only in the run that button starts): the month ends open up to now as
        without it, then today -- the balance today is share x value; another day's key adds nothing, a saved setting never keeps
        it. Once a value adjustment of today is there, nothing more today (booked_today), even with a value that moved since; the
        month's end books only what changed after today's booking."""
        from core import merged_config
        import rules
        today = date(2026, 11, 4)
        led = make_ledger({"ga.vd": -1200000.0}, F.ga_transactions(today))
        cfg = company_cfg()
        co = cfg["companies"][0]
        co.update(retroactive_from="2026-09-01", cycle="monthly")
        part = lambda r: [x for x in r.preview if x["kind"] == "participation"][0]
        plain = plan_all(led.fork(), cfg, today)
        ends = [(p.booking_date, p.amount) for p in plain.proposals if p.kind == "value"]
        self.assertEqual([d for d, _ in ends], [date(2026, 9, 30), date(2026, 10, 31)])
        self.assertFalse(part(plain)["booked_today"])
        for other in ("2026-11-03", "2026-11-05", "", None, True, "2026-11-04T00:00"):
            co[rules.TODAY_KEY] = other
            self.assertEqual([(p.booking_date, p.amount) for p in plan_all(led.fork(), cfg, today).proposals if p.kind == "value"], ends, other)
        co[rules.TODAY_KEY] = today.isoformat()
        self.assertNotIn(rules.TODAY_KEY, merged_config(cfg)["companies"][0])          # never kept in the settings
        daily = dict(co, cycle="daily")                                                  # daily: today anyway, the key changes nothing
        self.assertEqual([(p.booking_date, p.amount) for p in plan_all(led.fork(), dict(cfg, companies=[daily]), today).proposals],
                         [(p.booking_date, p.amount) for p in plan_all(led.fork(), dict(cfg, companies=[dict(daily, **{rules.TODAY_KEY: None})]), today).proposals])
        res = plan_all(led, cfg, today)
        wert = [p for p in res.proposals if p.kind == "value"]
        self.assertEqual([(p.booking_date, p.amount) for p in wert[:2]], ends)
        self.assertEqual([p.booking_date for p in wert[2:]], [today])
        self.assertFalse(wert[2].retro); self.assertTrue(wert[2].tag.startswith("#kontor-wert-20261104-"))
        target = led.resolve("Beteiligung an Alpha GbR")
        value = round(sum(a.balance for a in led.descendants(F.uid("ga"))), 2)
        self.assertEqual(round(led.accounts[target.uuid].balance, 2), round(0.4 * value, 2))
        self.assertEqual(part(res)["soll"], round(0.4 * value, 2))
        # written to MoneyMoney: nothing more today -- with the key, and with a value that moved since
        real = led.without_planned(keep=[p.key for p in wert])
        again = plan_all(real.fork(), cfg, today)
        self.assertEqual([p for p in again.proposals if p.kind == "value"], []); self.assertTrue(part(again)["booked_today"])
        real.post(F.uid("ga.kk"), today, 5000.0, "Mieter", "Miete").planned = False
        again = plan_all(real.fork(), cfg, today)
        self.assertEqual([p for p in again.proposals if p.kind == "value"], []); self.assertTrue(part(again)["booked_today"])
        self.assertEqual(part(again)["soll"], round(0.4 * (value + 5000.0), 2))
        # the month's end: only what changed after it (0.4 x 5000), never today's value twice
        later = plan_all(real.fork(), dict(cfg, companies=[dict(co, **{rules.TODAY_KEY: None})]), date(2026, 12, 2))
        self.assertEqual([(p.booking_date, p.amount) for p in later.proposals if p.kind == "value"], [(date(2026, 11, 30), 2000.0)])
        self.assertFalse(part(later)["booked_today"])

    def test_book_today_holds_the_others(self):
        """"Heute buchen" leaves the other companies' value adjustments out of its run as a whole (HELD_KEY: held one by one,
        each would bring the next month end -- the run would not settle): a held company plans nothing, the rest as before; the
        approval list after the run and the settings never carry the run's keys (as_saved, merged_config). Where the run would
        not settle either, nothing is planned to book (s_heute_zu_viel)."""
        from unittest import mock
        import dataclasses, core, rules
        today = date(2026, 11, 4)
        led = make_ledger({"ga.vd": -1200000.0}, F.ga_transactions(today))
        cfg = company_cfg()
        cfg["companies"][0].update(retroactive_from="2026-09-01", cycle="monthly")
        before = [(p.key, p.amount) for p in plan_all(led.fork(), cfg, today).proposals]
        self.assertTrue([k for k, _ in before if k.startswith(F.uid("priv.bet.ga"))])
        held = dict(cfg, companies=[dict(cfg["companies"][0], **{rules.HELD_KEY: True})] + cfg["companies"][1:])
        res = plan_all(led.fork(), held, today)
        self.assertEqual([p for p in res.proposals if p.account_uuid == F.uid("priv.bet.ga")], [])
        self.assertFalse([x for x in res.preview if x["kind"] == "participation" and x["area"] == F.uid("ga")])
        self.assertEqual([(p.key, p.amount) for p in res.proposals], [(k, a) for k, a in before if not k.startswith(F.uid("priv.bet.ga"))])
        today_cfg = dict(held, companies=[dict(held["companies"][0], **{rules.TODAY_KEY: today.isoformat()})])
        for c in (core.as_saved(today_cfg), core.merged_config(today_cfg)):
            self.assertFalse([k for x in c["companies"] for k in rules.RUN_ONLY if k in x])
        self.assertIs(core.as_saved(cfg), cfg)                                           # nothing of a run: the settings as they are
        self.assertIn(rules.HELD_KEY, held["companies"][0])                              # (a copy: what it was given stays)
        # a run that would not settle: whatever is held, something new outside the company comes -- nothing to book
        area = str(cfg["companies"][0]["area"])
        soll = next(x for x in plan_all(led.fork(), cfg, today).preview if x["kind"] == "participation")["soll"]
        self.assertIn("approve", core.plan_today(led, cfg, {}, area, today, soll)[1])
        n = iter(range(100))
        real = core._plan_round

        def restless(*a, **k):
            r = real(*a, **k)
            r.proposals.append(dataclasses.replace(r.proposals[0], account_uuid="elsewhere", tag="#kontor-x-%d" % next(n)))
            return r
        with mock.patch.object(core, "_plan_round", restless):
            self.assertEqual(core.plan_today(led, cfg, {}, area, today, soll), (409, {"error": core.tr("s_heute_zu_viel")}))

    def test_book_today_only_its_own(self):
        """"Heute buchen" books only the value adjustments of its own rule: what else waits in the company (a loan's interest
        and repayments) is approved under Auto-Buchungen first -- nothing to book here until then, said with its number; its own
        bookings with a note (the rule not confirmed yet) neither. Approved there, the button books its month ends and today."""
        import core
        today = date(2026, 11, 4)
        led = make_ledger({"ga.vd": -1200000.0}, F.ga_transactions(today))
        cfg = company_cfg(loans=[loan_cfg()])
        cfg["companies"][0].update(retroactive_from="2026-09-01", cycle="monthly")
        area, bet = str(cfg["companies"][0]["area"]), F.uid("priv.bet.ga")
        res = plan_all(led.fork(), cfg, today)
        soll = next(x for x in res.preview if x["kind"] == "participation")["soll"]
        company = {a.uuid for a in led.descendants(F.uid("ga"))}
        loan = [p for p in res.proposals if p.account_uuid in company]
        self.assertTrue(loan)
        self.assertEqual(core.plan_today(led, cfg, {}, area, today, soll), (409, {"error": core.trn("s_heute_erst_freigeben", len(loan))}))
        self.assertEqual(core.trn("s_heute_erst_freigeben", 1).count("1 Buchung auf"), 1)
        # the loan's bookings approved (in MoneyMoney now): its month ends and today, nothing else -- the balance the Soll
        real = led.fork()
        plan_all(real, cfg, today)
        real = real.without_planned(keep=[p.key for p in loan])
        res = plan_all(real.fork(), cfg, today)
        soll = next(x for x in res.preview if x["kind"] == "participation")["soll"]
        code, out = core.plan_today(real, cfg, {}, area, today, soll)
        self.assertEqual(code, 200)
        self.assertTrue(all(k.startswith(bet + "|#kontor-wert-") for k in out["approve"]), out["approve"])
        self.assertEqual(sorted(k.split("|#kontor-wert-")[1][:8] for k in out["approve"])[:2], ["20260930", "20261031"])
        self.assertAlmostEqual(real.accounts[bet].balance + sum(v["shown"] for v in out["approve"].values()), soll, 2)
        # ... its rule not confirmed yet: its note, nothing to book
        cfg["companies"][0]["review"] = True
        self.assertEqual(core.plan_today(real, cfg, {}, area, today, soll), (409, {"error": core.tr("s_heute_hinweis") % core.tr("s_regel_pruefen")}))

    def test_back_to_daily(self):
        """Daily (default): back to every day on which the company's value changed, then today; once done only today."""
        today = date(2026, 11, 4)
        led = make_ledger({"ga.vd": -1200000.0}, F.ga_transactions(today))
        cfg = company_cfg(loans=[loan_cfg()])
        cfg["companies"][0]["retroactive_from"] = "2026-03-01"
        res = plan_all(led, cfg, today, seen=Seen(Seen.top_id(led), today))
        wert = [p for p in res.proposals if p.kind == "value"]
        target = led.resolve("Beteiligung an Alpha GbR")
        change_days = sorted({t.booking_date for a in led.descendants(F.uid("ga")) for t in led.transactions(a.uuid) if date(2026, 3, 1) <= t.booking_date < today})
        self.assertTrue(set(p.booking_date for p in wert if p.retro) <= set(change_days) | {date(2026, 3, 1)})
        for d in change_days:
            v = round(sum(led.balance_at(a.uuid, d) for a in led.descendants(F.uid("ga"))), 2)
            self.assertAlmostEqual(led.balance_at(target.uuid, d), round(0.4 * v, 2), 2)
        self.assertAlmostEqual(target.balance, res.preview[-1]["soll"], 2)
        self.assertTrue(wert and all(p.retro for p in wert))          # the past waits for you (nothing new since the last check) ...
        self.assertEqual([p for p in plan_all(led, cfg, today).proposals if p.kind == "value"], [])        # all there: nothing
        # ... and left out, today's value is booked at once: the difference of all of them
        led3 = make_ledger({"ga.vd": -1200000.0}, F.ga_transactions(today))
        seen, hold = Seen(Seen.top_id(led3), today), set()
        for rounds in range(1, 9):                    # as a run does: left out, planned again, until nothing depends on it
            held = plan_all(led3.fork(), cfg, today, hold=hold, seen=seen)
            more = {p.key for p in held.proposals if p.retro} - hold
            if not more:
                break
            hold |= more
        self.assertLess(rounds, 5)
        now = [p for p in held.proposals if p.kind == "value"]
        self.assertEqual([(p.booking_date, p.retro) for p in now], [(today, False)])
        self.assertAlmostEqual(now[0].amount, round(0.4 * sum(a.balance for a in led3.descendants(F.uid("ga"))) + 90000.0, 2), delta=0.05)

    def test_back_to_a_day_or_everything(self):
        """"Rückwirkend ab": a day (monthly: the month ends from then on) or "alles" (since the company's first transaction)."""
        today = date(2026, 11, 4)
        led = make_ledger({"ga.vd": -1200000.0}, F.ga_transactions(today))
        cfg = company_cfg(loans=[loan_cfg()])
        cfg["companies"][0].update(retroactive_from="2026-03-15", cycle="monthly")
        days = [p.booking_date for p in plan_all(led, cfg, today).proposals if p.kind == "value"]
        self.assertEqual(days[0], date(2026, 3, 31)); self.assertEqual(days[-1], date(2026, 10, 31))
        led = make_ledger({"ga.vd": -1200000.0}, F.ga_transactions(today))
        cfg["companies"][0].update(retroactive_from="all", cycle="daily")
        res = plan_all(led, cfg, today, seen=Seen(Seen.top_id(led), today))
        first = min(t.booking_date for a in led.descendants(F.uid("ga")) for t in led.transactions(a.uuid) if t.id > 0)
        retro = [p for p in res.proposals if p.kind == "value" and p.retro]
        self.assertTrue(retro); self.assertGreaterEqual(min(p.booking_date for p in retro), first)
        self.assertEqual(min(p.booking_date for p in retro), first)          # the first day already differs (opening balance)

    def test_legacy_start_keeps_the_month_just_ended(self):
        """Without "Buchen ab" (not written by the interface): since Kontor's first booking -- a booking of Kontor's you moved into the
        next month does not leave the month just ended out (found by the nightly random runs)."""
        today = date(2026, 11, 4)
        led = make_ledger({}, [])
        cfg = company_cfg(); cfg["companies"][0].update(retroactive_from="", cycle="monthly")
        w = [p for p in plan_all(led, cfg, today).proposals if p.kind == "value"]
        self.assertEqual([p.booking_date for p in w], [date(2026, 10, 31)])
        real = led.without_planned(keep=[p.key for p in w])
        next(t for t in real.txs if w[0].tag in t.purpose).booking_date = date(2026, 11, 2)          # you moved it into November
        again = [p for p in plan_all(real.fork(), cfg, today).proposals if p.kind == "value"]
        self.assertEqual([(p.booking_date, round(p.amount, 2)) for p in again], [(date(2026, 10, 31), round(w[0].amount, 2))])

    def test_back_to_unknown_months_skipped(self):
        # a portfolio in the company: its past value is not known -> those months are not booked
        today = date(2026, 11, 4)
        led = make_ledger({}, [])
        cfg = company_cfg(areas=[{"id": "a", "name": "Alpha GbR", "kind": "company", "share": 0.5,
                                     "accounts": [F.uid("ga") + " | Alpha GbR", F.uid("priv.depot") + " | Depot"]},
                                    {"id": "p", "name": "Privat", "kind": "private", "main_area": True, "accounts": [F.uid("priv.bet") + " | Beteiligungen"]}])
        cfg["companies"][0].update(retroactive_from="2026-09-01", cycle="monthly")
        res = plan_all(led, cfg, today)
        self.assertEqual([p.booking_date for p in res.proposals], [])
        self.assertEqual(res.preview[0]["unknown"], ["09/2026", "10/2026"])
        self.assertTrue(any("unbekannt" in i for i in res.info))

    def test_writable_manual_accounts(self):
        """MoneyMoney sets a fetch time on a manual account after a booking, and a bank code can be typed into a manual
        account: several signs count, your own choice (Sync: "retrieved") comes first."""
        from datetime import datetime

        def led_with(changes, txs=()):
            raw = F.accounts_raw({})
            for a in raw:
                a.update(changes.get(a["uuid"], {}))
            return Ledger(accounts_from_export(raw), tx_from_export(list(txs)))
        vd, bet, giro = F.uid("ga.vd"), F.uid("priv.bet.ga"), F.uid("priv.giro")
        fetched = {"refreshTimestamp": datetime(2026, 10, 1)}
        led = led_with({vd: fetched, bet: fetched})
        self.assertTrue(led.writable(bet))                                   # type "Offline-Konto"
        self.assertTrue(led.writable(vd))                                    # manual bookings: fetch time, but no bank code or number
        self.assertFalse(led.writable(giro)); self.assertFalse(led.writable(F.uid("ga"))); self.assertFalse(led.writable(F.uid("priv.depot")))
        # a bank code typed into a manual account
        blz = dict(fetched, bankCode="70150000")
        self.assertFalse(led_with({vd: blz}).writable(vd))
        self.assertTrue(led_with({vd: {"bankCode": "70150000"}}).writable(vd))          # never fetched
        self.assertTrue(led_with({vd: blz}).writable(vd, {"fetch": {"offline": [vd + " | Verkäuferdarlehen"]}}))      # your choice
        self.assertTrue(led_with({vd: blz}, [F.tx("ga.vd", date(2026, 9, 30), -10.0, "x", "Zinsen 09/2026 · #kontor-zins-2026-09")]).writable(vd))
        led2 = led_with({vd: blz}); led2.post(vd, date(2026, 11, 4), 1.0, "x", "#kontor-wert-20261104-1")
        self.assertFalse(led2.writable(vd))                                  # a booking planned in this run does not count
        self.assertFalse(led.writable(bet, {"fetch": {"online": [bet + " | Beteiligung an Alpha GbR"]}}))
        # the rules use it
        self.assertEqual(len(plan_all(led_with({bet: fetched}), company_cfg(), date(2026, 11, 4)).proposals), 1)
        res = plan_all(led_with({bet: dict(fetched, bankCode="12030000", type="Girokonto")}), company_cfg(), date(2026, 11, 4))
        self.assertEqual(res.proposals, []); self.assertTrue(any("Bankanbindung" in w for w in res.warnings))

    def test_circular_reference_rejected(self):
        led = make_ledger({}, [])
        cfg = company_cfg(companies=[{"area": "a", "participation": F.uid("ga.immo") + " | Immobilie Parkweg"}])
        res = plan_all(led, cfg, date(2026, 11, 4))
        self.assertTrue(any("Zirkelbezug" in w for w in res.warnings))
        self.assertEqual(res.proposals, [])


if __name__ == "__main__":
    unittest.main(verbosity=1)


class CatalogTests(unittest.TestCase):
    """Texte fuer den Nutzer: ein Katalog (web/i18n.js), jeder benutzte Schluessel mit Deutsch und Englisch, gleiche Platzhalter."""

    def test_katalog_vollstaendig(self):
        import re
        here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        txt = open(os.path.join(here, "web", "i18n.js"), encoding="utf-8").read()
        cat = json.loads(txt[txt.index("{"):txt.rindex("}") + 1])
        js = open(os.path.join(here, "web", "app.js"), encoding="utf-8").read()
        html = open(os.path.join(here, "web", "index.html"), encoding="utf-8").read()
        used = set(re.findall(r"\bt[xn]?\('(\w+)'", js)) | set(re.findall(r'data-i18n(?:-ph|-aria)?="(\w+)"', html))
        for f in program.files("*.py"):
            used |= set(re.findall(r'\btr\("(\w+)"', open(f, encoding="utf-8").read()))
        self.assertFalse(sorted(used - set(cat)), "Schluessel fehlen im Katalog")
        self.assertEqual([], [k for k, n in collections.Counter(re.findall(r'(?m)^\s*"(\w+)":\s*\[', txt)).items() if n > 1], "a key twice: the later text silently takes the place of the first")
        ph = re.compile(r"\{\d+\}|%[sdr%]|%0?\d*d|\{[a-z]+\}")
        for k, v in cat.items():
            self.assertEqual(len(v), 2, k)
            self.assertTrue(v[0] and v[1], k)
            self.assertEqual(sorted(ph.findall(v[0])), sorted(ph.findall(v[1])), k)
            self.assertEqual(sorted(re.findall(r"</?\w+", v[0])), sorted(re.findall(r"</?\w+", v[1])), k)

    def test_the_page_fills_its_own_placeholders(self):
        """A text the page fills (t('key', x), tn('key', n, x)) has {0}, {1} ... -- t() and tn() replace nothing else; a "%s" stood
        in sight as it was (found: "Kontostände %s auseinander" in the head of an account mirror). Python's tr() fills {0} as well,
        "%s" only where the code says "% x" itself: a text both use is left to that."""
        import re
        here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        txt = open(os.path.join(here, "web", "i18n.js"), encoding="utf-8").read()
        cat = json.loads(txt[txt.index("{"):txt.rindex("}") + 1])
        js = open(os.path.join(here, "web", "app.js"), encoding="utf-8").read()
        py = "\n".join(open(f, encoding="utf-8").read() for f in program.files("*.py"))
        filled, by_py = set(re.findall(r"\btn?\('(\w+)',", js)), set(re.findall(r'\btrn?\("(\w+)"', py))
        self.assertIn("gk_saldo_ab", filled)                                     # (the check sees what it was made for)
        bad = sorted(k for k in filled - by_py if k in cat and any(re.search(r"%[sd]", v) for v in cat[k]))
        self.assertEqual(bad, [], "texts the page fills with %s instead of {0}")
        self.assertEqual(cat["gk_saldo_ab"][0], "Kontostände {0} auseinander")

    def test_no_german_text_in_the_code(self):
        """Texts the page builds itself come from the catalog: the German words and quotation marks once written into the code
        (found before 3.18.0 -- they stood in the English page too) are not there, and what replaced them has both languages."""
        here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        js = open(os.path.join(here, "web", "app.js"), encoding="utf-8").read()
        for fixed in ("' (erste '", "'AfA % p.a.'", "'AfA p.a.'", ", 'AfA', ", "/Pfad/zert", "Kontor-Sicherung-", "`„${", "'„' + ", "t('umsaetzen_die_kategorie')"):
            self.assertNotIn(fixed, js)
        txt = open(os.path.join(here, "web", "i18n.js"), encoding="utf-8").read()
        cat = json.loads(txt[txt.index("{"):txt.rindex("}") + 1])
        self.assertEqual(cat["ref_zitat"], ["„{0}“", "“{0}”"])
        # (the question "{0} Umsatz die Kategorie „{1}“ zuweisen?" came from the catalog -- the button is held instead, it is gone
        # with its key; what writes to MoneyMoney says how in its tooltip, from the catalog in both languages)
        self.assertNotIn("kategorie_zuweisen_frage_1", cat); self.assertIn("holdTip(t('kategorie_zuweisen_tip'))", js)
        self.assertNotEqual(cat["halten_tip"][0], cat["halten_tip"][1])
        # (the hint "only the newest 400 shown" is gone: with another order they were not the newest, and the selection and its
        # exports hold all matches -- the rows load on as the list is scrolled)
        # (nor "N weitere anzeigen": the list draws the rows in view, as tall as all matches -- its scroll bar reaches every one)
        self.assertNotIn("angezeigt_filter_verfeinern", cat); self.assertNotIn("ums_weitere", cat)
        for k in ("afa_pa", "afa_prozent_pa", "ph_tls_zertifikat", "ph_tls_schluessel", "sicherung_datei"):
            self.assertNotEqual(cat[k][0], cat[k][1], k)

    def test_nothing_an_older_safari_does_not_know(self):
        """The page's code keeps to what it used so far: nothing Safari learned only later (Object.hasOwn, .at(), structuredClone,
        findLast: 15.4 = macOS 12.3; a look-behind in a regular expression: 16.4 -- there the whole file would not even load). One
        such call in route() showed no page at all on an older Mac (found before 3.18.0). Counted first: none of these is in use."""
        import re
        here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        newer = {"Object.hasOwn": r"\bObject\s*\.\s*hasOwn\b", ".at()": r"\.\s*at\s*\(", "structuredClone": r"\bstructuredClone\b",
                 "findLast": r"\.\s*findLast(?:Index)?\s*\(", "replaceAll": r"\.\s*replaceAll\s*\(", "groupBy": r"\b(?:Object|Map)\s*\.\s*groupBy\b",
                 "toSorted, toReversed, toSpliced": r"\.\s*to(?:Sorted|Reversed|Spliced)\s*\(", "??=, ||=, &&=": r"(?:\?\?|\|\||&&)=",
                 "Promise.any, Promise.withResolvers": r"\bPromise\s*\.\s*(?:any|withResolvers)\b", "Array.fromAsync": r"\bArray\s*\.\s*fromAsync\b",
                 "AbortSignal.timeout, AbortSignal.any": r"\bAbortSignal\s*\.\s*(?:timeout|any)\b", "crypto.randomUUID": r"\brandomUUID\b",
                 "a look-behind in a regular expression": r"\(\?<[=!]", "a static block": r"\bstatic\s*\{"}
        for name in ("app.js", "sw.js", "index.html"):
            text = open(os.path.join(here, "web", name), encoding="utf-8").read()
            for what, pattern in newer.items():
                found = re.search(pattern, text)
                self.assertIsNone(found, "web/%s uses %s (line %d)" % (name, what, text.count("\n", 0, found.start()) + 1 if found else 0))
        self.assertIsNotNone(re.search(newer["Object.hasOwn"], "S.tab = Object.hasOwn(TITLES, tab) ? tab : 'overview';"))          # (the check finds what it was made for)
        self.assertIsNotNone(re.search(newer[".at()"], "const last = rows.at(-1);")); self.assertIsNone(re.search(newer[".at()"], "fmt.format(x); el.matches('a')"))

    def test_tr_sprache(self):
        import i18n
        i18n.set_lang("en")
        try:
            self.assertEqual(i18n.tr("s_moneymoney_laeuft_nicht"), "MoneyMoney is not running.")
            self.assertEqual(i18n.tr("cf_ausgaben_vorjahre", 2), "Expenses compared with 2 years before")
        finally:
            i18n.set_lang("de")
        self.assertEqual(i18n.tr("cf_ausgaben_vorjahre", 2), "Ausgaben im Vergleich zu 2 Jahren davor")
        self.assertEqual(i18n.tr("unbekannter_schluessel"), "unbekannter_schluessel")

    # plain words a table names (SUB_LABEL: the settings' tabs; the bookings' "entfällt") -- a plain word in quotes alone is no
    # use: it is too often something else (a route, a field of the data)
    TABLE_WORDS = {"allgemein", "zugang", "updates", "entfaellt", "belege", "beleg"}          # (belege: a tab of the settings, SUB_LABEL; beleg: a column of the transactions, UMS_COLS)

    def _sources(self):
        here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        read = lambda *p: open(os.path.join(here, *p), encoding="utf-8").read()      # noqa: E731
        txt = read("web", "i18n.js")
        return json.loads(txt[txt.index("{"):txt.rindex("}") + 1]), read("web", "app.js") + read("web", "sw.js"), read("web", "index.html"), "\n".join(open(f, encoding="utf-8").read() for f in program.files("*.py"))

    def test_every_key_is_used(self):
        """No text nothing shows: every key is named by t()/tn()/tr()/data-i18n, belongs to a family the code builds from a
        prefix (t(`ki_note_${x}`), tr("ki_tool_%s" % x), "pos_" + x), or -- only with an underscore in its name -- stands in a
        table of the code. (Found before 3.18.0: ten keys left over, among them "accounts", "install", "stand".)"""
        cat, js, html, py = self._sources()
        used = set(re.findall(r"\bt[xn]?\('(\w+)'", js)) | set(re.findall(r'data-i18n(?:-ph|-aria)?="(\w+)"', html)) | set(re.findall(r'\btrn?\("(\w+)"', py))
        code = js + py
        families = set(re.findall(r"`([a-z0-9_]+_)\$\{", code)) | set(re.findall(r"""['"]([a-z0-9_]+_)%[sd]""", code)) | set(re.findall(r"""['"]([a-z0-9_]+_)['"] \+""", code)) \
            | set(re.findall(r"""['"]([a-z0-9_]+_)\{""", code))
        self.assertTrue({"ki_tool_", "ki_note_", "pos_", "page_", "upd_t_"} <= families, sorted(families))
        named = set(re.findall(r"""['"`]([a-z0-9]+_[a-z0-9_]+)['"`]""", code))
        left = sorted(k for k in cat if k not in used and k not in named and not any(k.startswith(p) for p in families) and k not in self.TABLE_WORDS)
        self.assertEqual(left, [], "texts in web/i18n.js that nothing uses -- remove them")
        self.assertEqual(sorted(self.TABLE_WORDS - set(cat)), [])
        for k in ("tsd_lang", "mio_lang", "mrd_lang", "bereiche", "stand", "isin", "regeln", "treffer", "sicherung", "accounts", "install", "pos_income", "pos_expenses", "updates_note", "darlehen_sub"):
            self.assertNotIn(k, cat)

    def test_one_and_many(self):
        """A text with a number in it has a form for one and one for many ("singular|plural") and is called by tn()/trn(), which
        choose -- never by t()/tr(), which would show both; and a text counted by tn() has the two forms in both languages."""
        cat, js, html, py = self._sources()
        forms = {k for k, v in cat.items() if "|" in v[0] or "|" in v[1]}
        plain = set(re.findall(r"\bt\('(\w+)'", js)) | set(re.findall(r'\btr\("(\w+)"', py))
        counted = set(re.findall(r"\btn\('(\w+)'", js)) | set(re.findall(r'\btrn\("(\w+)"', py))
        self.assertEqual(sorted(forms & plain), [])
        self.assertEqual(sorted(k for k in counted if k in cat and k not in forms), [])
        for k in forms:
            self.assertEqual(cat[k][0].count("|"), cat[k][1].count("|"), k)
        # found before 3.18.0: "1 vorgemerkte Umsätze", "1 Spalten/Konten erkannt", "alle 1 Tage" -- and three numbers in one
        # sentence ("1 Gesellschaften mit Regeln"): those name what is counted before the number
        for k in ("0_vorgemerkte_umsaetze_zusammen_1", "0_spalten_konten_erkannt_1", "0_1_monate_2_3"):
            self.assertIn(k, forms, k); self.assertIn(k, counted, k)
        self.assertEqual(cat["voll_lesen_info"], ["Zuletzt komplett gelesen: {0}", "Last read completely: {0}"])          # (how often: the field below says it -- no "alle 1 Tage" left to get wrong)
        self.assertIn("vorgemerkter Umsatz", cat["0_vorgemerkte_umsaetze_zusammen_1"][0].split("|")[0])
        self.assertIn("pending transaction ", cat["0_vorgemerkte_umsaetze_zusammen_1"][1].split("|")[0])
        for k in ("aktuell_0_darlehen_1_beteiligungen", "0_darlehen_1_beteiligungen_2"):
            for text in cat[k]:
                self.assertIsNone(re.search(r"\{\d\} [A-Za-zÄÖÜ]", text), text)          # no "{1} Gesellschaften": the number after its name

    def test_english_as_it_is_written(self):
        """The English pages as found by looking at them before 3.18.0: the form follows the number that counts ("1 of 379
        transactions", "0 of 1 transaction categorised", "1 expense in 2026 without a receipt" -- one text, never put together),
        "übernehmen" is to import (balances) or to apply (a plan, proposals, a package) -- never "take over" --, one name for one
        thing (equity stakes, real estate, reallocations), "to do" is not "open", what comes in German says so, a month with
        its year never reads as a day ("Oct ’26"), labels and options begin with a capital, and no space before "…" or "%"."""
        cat, js, html, py = self._sources()

        def tn(k, lang, n, *a):          # as tn() in app.js
            f = cat[k][lang].split("|"); s = f[0] if len(f) == 1 or n == 1 else f[1]; v = [n, *a]
            return re.sub(r"\{(\d+)\}", lambda m: str(v[int(m.group(1))]), s)
        self.assertEqual((tn("n_umsaetze_f", 1, 5000, "5,000"), tn("n_umsaetze_f", 1, 1, "1"), tn("n_suchergebnisse", 1, 2, "2"), tn("n_suchergebnisse", 1, 1, "1")),
                         ("5,000 transactions", "1 transaction", "2 results", "1 result"))
        self.assertEqual((tn("n_umsaetze_f", 0, 5000, "5.000"), tn("n_umsaetze_f", 0, 1, "1"), tn("n_suchergebnisse", 0, 0, "0"), tn("n_suchergebnisse", 0, 1, "1")),
                         ("5.000 Umsätze", "1 Umsatz", "0 Suchergebnisse", "1 Suchergebnis"))
        self.assertEqual(tn("kz_sicher", 1, 1, "1", "0", 0), "0 of 1 transaction categorised · 0% of the amount")
        self.assertEqual(tn("kz_sicher", 0, 1, "1", "0", 0), "0 von 1 Umsatz sicher zugeordnet · 0 % des Betrags")
        self.assertEqual((tn("n_ausgaben_ohne_beleg", 1, 1, "2026"), tn("n_ausgaben_ohne_beleg", 1, 89, "2026")), ("1 expense in 2026 without a receipt", "89 expenses in 2026 without a receipt"))
        self.assertEqual(tn("n_ausgaben_ohne_beleg", 0, 1, "2026"), "1 Ausgabe 2026 ohne Beleg")
        self.assertIn("tn('n_suchergebnisse', UMS.hits, F0(UMS.hits)) : tn('n_umsaetze_f', UMS.hits, F0(UMS.hits))", js); self.assertIn("tn('kz_sicher', n,", js); self.assertIn("tn('n_ausgaben_ohne_beleg', ob[i].hits, y)", js)
        en = {k: v[1] for k, v in cat.items()}
        self.assertEqual(sorted(k for k, v in en.items() if re.search(r"\b[Tt]ak(e|en|es|ing) over\b|\bhits\b|articipation|[Mm]oves? between accounts", v)), [])
        self.assertEqual((en["uebernehmen"], en["uebernehmen_import"], en["verlauf_aus_mm_h"]), ("Apply", "Import", "Import from MoneyMoney"))
        self.assertIn("t('uebernehmen_import')}</button>", js)
        self.assertEqual({en[k] for k in ("beteiligungen", "cf_g_beteiligungen", "regel_beteiligungen")}, {"Equity stakes"})
        self.assertEqual((en["co_beteiligung"], en["s_regel_beteiligung"] % "Alpha GbR"), ("Stake account", "Stake in Alpha GbR"))
        self.assertEqual(en["immobilien"], "Real estate")
        # the setup step to #properties carries the name of the page it opens ("Investitionen" -- properties are one kind of it)
        self.assertEqual((cat["investitionen"], re.search(r"\{id: 'properties', t: t\('(\w+)'\)", js).group(1)), (["Investitionen", "Investments"], "investitionen"))
        self.assertIn('<a href="#properties">', html); self.assertIn('data-i18n="investitionen">Investitionen</span>', html)
        self.assertEqual((en["cf_umschichtungen"], en["umschichtung"], en["tax_umschichtung"]), ("Reallocations", "Reallocation", "Reallocation (not relevant)"))
        self.assertEqual((en["ov_offen"], en["ki_oeffnen"]), ("To do", "Open"))
        for k in ("aenderungen_je_hauptversion", "neu_in_0"):          # HIGHLIGHTS.md and CHANGELOG.md are German
            self.assertTrue(en[k].endswith(" (in German)"), k); self.assertNotIn("German", cat[k][0])
        self.assertEqual((cat["monat_jahr"][0].format("Okt", "26"), en["monat_jahr"].format("Oct", "26")), ("Okt 26", "Oct ’26"))
        self.assertIn("const ML = m => t('monat_jahr',", js); self.assertNotIn("MONATE[mo - 1] + ' ' +", js)
        self.assertEqual((en["vorschlag_opt"], cat["vorschlag_opt"][0]), (" (suggested)", " (Vorschlag)"))
        self.assertEqual((en["monate_einheit"], en["monate"]), ("months", "Months"))          # "Horizon 24 months"
        for k in ("inflationsbereinigt", "ueberschrieben", "alle_bereiche", "alle_konten", "ohne_beleg_2", "ohne_kategorie_2", "ausgeblendete_hier_zeigen",
                  "nach_aktivitaet", "pp_mit_steig", "ev_aktiv", "ev_ruht", "takt_taeglich", "taeglich", "nie", "rueck_datum", "rueck_alles", "tax_nicht_abziehbar",
                  "form_private", "keine_wahl", "ja", "nein", "ab_jahr", "ki_leerlauf_n", "schritt_app", "schritt_verlauf", "schritt_liest", "schritt_speichert"):
            self.assertTrue(en[k][0].isupper(), k)
        for k in ("weiter_zu", "zurueck_zu", "schritt_liest", "schritt_speichert"):          # after the colon: the step, as it is called
            self.assertTrue(cat[k][0].endswith(": {0}") and en[k].endswith(": {0}"), k)
        # "…" stands close in English -- where it is not a word left out ("from … €", "“remember …”"); "%" too
        spaced = {"kz_sicher_tip", "alle_zeilen_tip_n", "woher_die_monatsstaende_kommen_umsaetz", "zielkonto_tip", "h_ki_gedaechtnis"}     # ("anl_tip" quoted “automatic: …” before it was rewritten)
        self.assertEqual(sorted(k for k, v in en.items() if re.search(r"[  ]…", v)), sorted(spaced))
        self.assertEqual(sorted(k for k, v in en.items() if re.search(r"(\d|\}|%[sd])[  ]%", v)), [])
        self.assertEqual((cat["hilfe_durchsuchen"][0][-2:], en["hilfe_durchsuchen"][-2:]), (" …", "p…"))
        self.assertIn("const PCT = LANG === 'en' ? '%' : ' %', ELL = LANG === 'en' ? '…' : ' …';", js)
        self.assertEqual(re.findall(r"\+ ' %'|\} %[)<]|' …'", js[js.index("\n", js.index("const PCT")):]), [])          # appended by the page: PCT and ELL

    def test_target_account_tip_answers(self):
        """The tooltip of "Zielkonto" (Cashflow-Positionen) answers in three sentences what it is for, when to choose and
        what happens without one -- quoting the labels as the page shows them (the position, the select's first entry in each
        of its forms: Kontor's own choice, which may stay unless it says "missing"; the table per recipient below), so that it
        can be followed; the table's own tooltip says the same about "without". (Before, it was five sentences and did not say
        that cash flow and net worth are right without it, nor that "automatisch" may stay.)"""
        cat = self._sources()[0]
        for lang, quote, still, also in ((0, "„%s“", "stimmen Cashflow und Vermögen trotzdem", "Cashflow und Vermögen stimmen auch ohne"),
                                         (1, "“%s”", "cash flow and net worth are still right", "cash flow and net worth are right without one too")):
            tip = cat["zielkonto_tip"][lang]
            for k in ("pos_saving", "ziel_fehlt", "anl_titel", "ziel_nicht_noetig"):
                self.assertIn(quote % cat[k][lang], tip, (lang, k))
            self.assertIn(quote % cat["automatisch_doppel"][lang].format("…"), tip)          # the first entry, Kontor's own choice: it may stay
            self.assertIn(still, tip)
            self.assertEqual(len(re.findall(r"[.!?](?:\s|$)", tip)), 3, tip)
            self.assertIn(also, cat["anl_tip"][lang])

    def test_months_as_the_pages_write_them(self):
        """A note about the balances names its month as the pages head their columns ("Nov 26"), in the language set -- in
        English with the apostrophe ("Nov ’26": "Nov 26" reads as a day there) -- the rules' notes keep MM/YYYY, as in the
        bookings they write."""
        import i18n
        import report
        self.assertEqual((report.month_short("2026-11"), report.month_short("2025-03"), report.month_text("2026-11")), ("Nov 26", "Mär 25", "11/2026"))
        self.assertEqual((report.month_short("2026-13"), report.month_short(""), report.month_short("irgendwann")), ("2026-13", "", "irgendwann"))
        i18n.set_lang("en")
        try:
            self.assertEqual((report.month_short("2025-03"), report.month_short("2026-12")), ("Mar ’25", "Dec ’26"))
            self.assertEqual(i18n.tr("s_s_kontostaende_vor_s_sind") % ("Depot", report.month_short("2026-11")), "“Depot”: no balance known before Nov ’26 – enter or import monthly balances.")
        finally:
            i18n.set_lang("de")
        self.assertEqual(i18n.tr("s_s_kontostaende_vor_s_sind") % ("Depot", report.month_short("2026-11")), "„Depot“: vor Nov 26 kein Stand bekannt – Monatsstände eintragen oder einlesen.")

    def test_texts_say_what_is_true(self):
        """What the page says about Kontor itself is as the rules have it (docs/rules/security.md): what connects by itself,
        who may sign in from where, who may approve -- and messages name places of the page, never files or fields of the data."""
        cat, js, html, py = self._sources()
        for k, v in cat.items():
            for text in v:
                self.assertNotIn("keinem anderen Server", text, k); self.assertNotIn("no other server", text, k)
                self.assertNotIn("config.json", text, k); self.assertNotIn("basis_override", text, k); self.assertNotIn("ab_datum", text, k)
        tip = cat["einzige_netzverbindung_von_kontor_einm"]
        for de, en in (("Automatisch laden", "Download automatically"), ("Kaufkraft", "Purchasing power"), ("Bundesbank", "Bundesbank"), ("Tailscale", "Tailscale"), ("Protokoll", "log")):
            self.assertIn(de, tip[0]); self.assertIn(en, tip[1])
        self.assertIn("Automatisch laden", cat["h_assistent"][0]); self.assertIn("Download automatically", cat["h_assistent"][1])
        self.assertIn(cat["ki_auto_laden"][1], cat["h_ki_auto_suchen"][1])          # the tooltip names the switch as it reads
        self.assertNotIn("gilt immer das Passwort", cat["eingeschaltet_die_anmeldung_am_mac"][0]); self.assertIn("Face ID", cat["eingeschaltet_die_anmeldung_am_mac"][0])
        self.assertNotIn("Schrift", cat["h_farben"][0]); self.assertNotIn("type", cat["h_farben"][1])
        # approving bookings: at the Mac or from an added iPhone -- the button says so where it rests
        run = js[js.index('<button id="run-live"'):][:400]
        self.assertIn("t('disabled_title_mac_oder_iphone')", run); self.assertNotIn("nur_am_mac", run)
        # what writes to MoneyMoney is held, not asked in a window (Freigeben, Kategorie zuweisen, Wahrscheinliche übernehmen, Meine
        # eintragen, Rückgängig, In MoneyMoney buchen; the assistant's card when it approves bookings or enters categories) -- its
        # tooltip says how; nothing of it asks with confirm() or choose() any more
        for bid in ("run-live", "bulk-cat-btn", "kz-alle", "kc-mine", "kw-undo", "hb-ok"):
            tag = js[js.index('<button id="%s"' % bid):][:300]; tag = tag[:tag.index(">")]
            self.assertRegex(tag, r'class="[^"]*\bhold\b', bid); self.assertIn("holdTip(", tag, bid)
        self.assertIn("as-b-yes${mm ? ' hold' : ''}", js); self.assertIn("x.kind === 'book' || x.kind === 'category'", js)
        # "Heute buchen" beside a company's booking frequency books into MoneyMoney: held too, its tooltip saying how -- also where
        # it is set anew (coToday)
        tag = js[js.index("hold c-heute"):][:300]
        self.assertIn("holdTip(t('co_heute_tip'))", tag[:tag.index(">")])
        self.assertIn("holdTip(t('co_heute_tip'))", js[js.index("function coToday("):][:1400])
        # ... also where a title is set anew once the choice changes; the form by hand says the currency it books in (the question
        # that said it is gone)
        self.assertIn("bk.title = holdTip(t('kz_meine_eintragen_tip'))", js); self.assertNotIn("kz_meine_tip", js + "".join(cat))
        self.assertIn("t('betrag_in', cur(accs.find(k => k.uuid === e.target.value)))", js); self.assertEqual(cat["betrag_in"], ["Betrag {0}", "Amount {0}"])
        # what is done most often does not animate: a page comes at once (no fade-in), a menu with a mouse at once as macOS's (out of
        # the finger only on a touch screen, as iOS's)
        css = open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web", "app.css"), encoding="utf-8").read()
        self.assertNotIn('class="fade"', js); self.assertNotRegex(css, r"(?m)^\.fade\s*\{")
        self.assertIn("@media (prefers-reduced-motion: reduce), (hover: hover) and (pointer: fine) { .ctx.ctx-in { animation:none; } }", css)
        for gone in ("kategorie_zuweisen_frage_n", "alle_vorschlaege_frage", "kz_meine_frage", "kz_rueckgaengig_frage", "kz_verwerfen_frage", "hand_frage"):
            self.assertNotIn(gone, js); self.assertNotIn(gone, cat)
        # the same thing by the same word on the pages that set Kontor up (Konten & Regeln, Einstellungen) and in messages
        for k in ("regel_darlehen_h", "das_manuell_gefuehrte_darlehenskonto_i", "h_co_gk", "s_s_s_hat_eine_bankanbindung", "s_verweigert_s_ist_kein_manuell", "kb_how_sek_investitionen"):
            self.assertIn("Offline-Kont", cat[k][0], k); self.assertNotIn("manuell geführt", cat[k][0], k); self.assertNotIn("manuelle Konten", cat[k][0], k)
        for k in ("l_gegen_iban", "h_l_excl", "h_co_gp", "regel_darlehen_h"):
            self.assertNotIn("Gegenseite", cat[k][0], k)
        for k in ("bericht_aktualisiert", "s_bericht_fehlgeschlagen_s", "der_dienst_antwortet_noch_nicht", "moneymoney_nicht_verfuegbar_bericht_sp", "unter_einrichtung_den_bericht_erstelle"):
            self.assertIn("Auswertung", cat[k][0], k); self.assertNotIn("Bericht", cat[k][0], k)
        # ... and in what the pages show: no "manuell" for an offline account, no "Gegenseite", no "Salden"; never checked reads the same
        # everywhere -- beside "Zuletzt geprüft" without the word again ("Zuletzt geprüft · noch nie geprüft")
        old = re.compile(r"[Mm]anuelle[nrs]? (Konto|Konten|Darlehen)|manuell geführt|Gegenseite|Salden")
        self.assertEqual(sorted(k for k, v in cat.items() if old.search(v[0])), [])
        self.assertEqual((cat["regel_darlehen_titel"][0], cat["manuell"][0]), ("Darlehen", "offline"))
        self.assertEqual((cat["ki_zuletzt_gesucht"][0], cat["ki_noch_nie"], cat["noch_nicht_geprueft"]), ("Zuletzt geprüft", ["noch nie", "never"], ["noch nie geprüft", "never checked"]))
        self.assertIn("KI-Assistenten", cat["vp_wofuer_llama"][0]); self.assertIn("KI-Assistent", cat["upd_t_downloads"][0])
        # English: quotation marks as in print, never the typewriter's around a name
        typed = re.compile(r"(?<![A-Za-z0-9])'[^']{1,60}'(?![A-Za-z])")
        self.assertEqual(sorted(k for k, v in cat.items() if typed.search(v[1])), [])
        # English: one word for one thing, the one the English help uses -- the sandbox (not a shield, nothing sealed), on the
        # Mac, the receipt folder, interest on debt, dictating; RAM for the Mac's memory where the assistant's memory stands too
        other = re.compile(r"\b[Ss]hield|\b[Ss]ealed|\bat the Mac\b|receipts folder|[Dd]ebt interest|for dictation\b|\borganiz|\brecogniz")
        self.assertEqual(sorted(k for k, v in cat.items() if other.search(v[1])), [])
        self.assertEqual((cat["role_eventual"][1], cat["x_schuldzinsen"][1], cat["kb_g_inv"][1], cat["vp_abgeschirmt"][1]), ("Guarantees & sureties", "Interest on debt %s", "Real estate & equity stakes", "sandboxed"))
        self.assertEqual((cat["ki_gedaechtnis"][1], cat["ki_last_ram"][1]), ("Memory", "RAM"))
        for k in ("ki_platz", "ki_ab_ram", "ki_braucht_mac", "ki_zu_gross_tip", "ki_knapp_tip", "h_ki_kontext", "h_ki_leerlauf"):
            self.assertIn("RAM", cat[k][1], k); self.assertNotIn("emory", cat[k][1], k)
        # where macOS keeps the permission to control MoneyMoney: said one way
        for k in ("wofuer_kontor_liest_ueber_die", "s_keine_berechtigung_moneymoney_zu_steue"):
            self.assertIn("Automation → python3 → MoneyMoney einschalten.", cat[k][0], k); self.assertNotIn("Python/Kontor", cat[k][0], k)

    def test_stylesheet_names_what_exists(self):
        """web/app.css: every var(--x) without a fallback has its definition -- in the stylesheet or set by the page (found
        before 3.18.0: the find bar's background was var(--card), which nothing defined: the page showed through) -- and no
        control gets an invisible larger area to tap (docs/rules/ui.md, "Bedienung")."""
        here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        css = re.sub(r"/\*.*?\*/", "", open(os.path.join(here, "web", "app.css"), encoding="utf-8").read(), flags=re.S)
        js = open(os.path.join(here, "web", "app.js"), encoding="utf-8").read() + open(os.path.join(here, "web", "index.html"), encoding="utf-8").read()
        defined = set(re.findall(r"(--[\w-]+)\s*:", css)) | set(re.findall(r"setProperty\('(--[\w-]+)'", js)) | set(re.findall(r"(--[\w-]+)\s*:", js))
        m = re.search(r"for \(const k of \[([^\]]+)\]\) \{[^}]*setProperty\('--' \+ k,", js)          # the Mac app's window buttons (chromeApply)
        self.assertTrue(m)
        defined |= {"--" + x for x in re.findall(r"'(\w+)'", m.group(1))}
        used = set(re.findall(r"var\((--[\w-]+)\s*\)", css)) | set(re.findall(r"var\((--[\w-]+)\s*\)", js))
        self.assertTrue(len(used) > 50 and "--head" in used, len(used))
        self.assertEqual(sorted(used - defined), [], "var(--…) without a definition")
        self.assertIsNone(re.search(r"::(?:before|after)\s*\{[^}]*inset:\s*-", css), "an invisible area around a control")
        self.assertNotIn("::placeholder { color:var(--faint)", css)
        self.assertIn("::placeholder { color:var(--muted); opacity:1; }", css)          # readable in dark as well: it says what counts when a field is left empty


class TransitTests(unittest.TestCase):
    """Geld unterwegs: Umbuchung zwischen eigenen Konten ueber das Monatsende."""

    def ledger(self, txs):
        from model import Account, Tx
        acc = {u: Account(uuid=u, name=u, type="Giro", group=False, indentation=0, balance=0.0, currency="EUR", iban=iban)
               for u, iban in (("a", "DE11"), ("b", "DE22"), ("x", "DE33"))}
        return Ledger(acc, [Tx(id=i, account_uuid=u, booking_date=d, value_date=d, amount=amt, currency="EUR", counter_iban=ib)
                            for i, (u, d, amt, ib) in enumerate(txs, 1)])

    def run_transit(self, txs, today=date(2026, 3, 15)):
        from report import transit_series
        L = self.ledger(txs)
        leaves = [L.accounts["a"], L.accounts["b"]]
        out, details = transit_series(L, leaves, {"a": "cash", "b": "cash"}, [(2026, 1), (2026, 2), (2026, 3)], {}, today)
        self.assertEqual(len(details), sum(1 for v in out.values() if v))
        return out

    def test_ueber_monatsende(self):
        t = self.run_transit([("a", date(2026, 1, 31), -500.0, "DE22"), ("b", date(2026, 2, 2), 500.0, "")])
        self.assertEqual(t, {"2026-01": 500.0, "2026-02": 0.0, "2026-03": 0.0})

    def test_laufender_monat_ohne_unterwegs(self):
        # today's balances hold every booking, also one dated after today: in the running month nothing is on its way
        t = self.run_transit([("a", date(2026, 2, 27), -300.0, "DE22"), ("b", date(2026, 3, 4), 300.0, "")], today=date(2026, 3, 2))
        self.assertEqual(t, {"2026-01": 0.0, "2026-02": 300.0, "2026-03": 0.0})

    def test_gutschrift_zuerst(self):
        t = self.run_transit([("b", date(2026, 1, 30), 200.0, "DE11"), ("a", date(2026, 2, 1), -200.0, "")])
        self.assertEqual(t["2026-01"], -200.0)

    def test_nicht_gepaart(self):
        # gleicher Monat, kein IBAN-Bezug, zu weit auseinander, Partner ausserhalb des Bereichs -> nichts unterwegs
        for txs in ([("a", date(2026, 2, 10), -100.0, "DE22"), ("b", date(2026, 2, 11), 100.0, "")],
                    [("a", date(2026, 1, 31), -100.0, ""), ("b", date(2026, 2, 1), 100.0, "")],
                    [("a", date(2026, 1, 25), -100.0, "DE22"), ("b", date(2026, 2, 3), 100.0, "")],
                    [("a", date(2026, 1, 31), -100.0, "DE33"), ("x", date(2026, 2, 1), 100.0, "DE11")]):
            self.assertEqual(set(self.run_transit(txs).values()), {0.0}, txs)


class ChangelogTests(unittest.TestCase):
    def test_abschnitt_und_datum(self):
        import updates
        self.assertEqual(updates.changelog_section("# X\n\n## 1.2.3 (2026-01-02)\n- a\n\n## 1.2.2\n- b\n", "1.2.3"), ("- a", "2026-01-02"))
        self.assertEqual(updates.changelog_section("## 1.2.2\n- b\n", "1.2.2"), ("- b", ""))

    def test_seit_installierter_version(self):
        """Update over several versions: every point since the installed one, one list, newest first, same topic together,
        no duplicates, nothing for development only."""
        import updates
        cl = ("# X\n\n## 1.2.5 (2026-01-05 10:00)\n- KI-Assistent: c\n- Entwicklung: Tests\n\n## 1.2.4\n- Bilanz: b\n\n"
              "## 1.2.3\n- KI-Assistent: a\n- Bilanz: b\n- frei\n\n## 1.2.2\n- installiert\n")
        self.assertEqual(updates.changelog_since(cl, "1.2.2", "1.2.5"),
                         ("- KI-Assistent: c\n- KI-Assistent: a\n- Bilanz: b\n- frei", "2026-01-05 10:00", "1.2.3"))
        self.assertEqual(updates.changelog_since(cl, "1.2.4", "1.2.5"), ("- KI-Assistent: c", "2026-01-05 10:00", "1.2.5"))
        self.assertEqual(updates.changelog_since(cl, "1.2.5", "1.2.5"), ("", "", ""))

    def test_aktuelle_version_hat_datum(self):
        import updates
        here = os.path.join(os.path.dirname(__file__), "..")
        with open(os.path.join(here, "CHANGELOG.md"), encoding="utf-8") as f:
            text = f.read()
        notes, datum = updates.changelog_section(text, updates.current_version())
        self.assertTrue(notes); self.assertRegex(datum, r"^\d{4}-\d{2}-\d{2}( \d{2}:\d{2})?$")

    def test_je_hauptversion(self):
        """Updates page: X.Y.0 closes the steps before it (1.10 = 1.9.1 ... 1.10.0), steps whose major version is not out yet
        are in progress (1.10.1 -> 1.11); numbers, not text (1.11 before 1.9), newest first; period from the oldest to the
        newest version; the overview from HIGHLIGHTS.md, without one the topics most often named (no development)."""
        import changelog
        cl = ("# X\n\n## 1.10.1 (2026-02-03 09:00)\n- Bilanz: b\n- Bilanz: d\n- Entwicklung: Tests\n- KI-Assistent: e\n\n"
              "## 1.10.0 (2026-02-01 08:00)\n- KI-Assistent: a\n\n## 1.9.2 (2026-01-20)\n- Belege: x\n\n## 1.9.1\n- Belege: z\n\n"
              "## 1.9.0\n- Belege: y\n\n## 1.0\n- Anfang\n")
        hl = "# Überblick\n\n## 1.10\n- Belege: neu\n### Mehr\n- Diktieren\n\n## 1.11\n"        # a sub-heading does not end it
        g = changelog.group_changelog(cl, hl)
        self.assertEqual([x["series"] for x in g], ["1.11", "1.10", "1.9", "1.0"])
        self.assertEqual([x["released"] for x in g], [False, True, True, True])
        self.assertEqual([x["count"] for x in g], [1, 3, 1, 1])
        self.assertEqual([(x["first"], x["last"]) for x in g], [("1.10.1", "1.10.1"), ("1.9.1", "1.10.0"), ("1.9.0", "1.9.0"), ("1.0", "1.0")])
        self.assertEqual((g[1]["from"], g[1]["to"]), ("2026-01-20", "2026-02-01 08:00"))          # a version without a date does not count
        self.assertEqual((g[2]["from"], g[2]["to"]), ("", ""))
        self.assertEqual(g[1]["highlights"], ["- Belege: neu", "- Diktieren"]); self.assertEqual(g[1]["topics"], [])
        self.assertEqual(g[0]["highlights"], []); self.assertEqual(g[0]["topics"], ["Bilanz", "KI-Assistent"])  # none written: the topics
        self.assertTrue(g[1]["text"].startswith("## 1.10.0 (2026-02-01 08:00)\n- KI-Assistent: a")); self.assertIn("## 1.9.1", g[1]["text"])
        self.assertNotIn("## 1.9.0", g[1]["text"]); self.assertNotIn("## 1.10.1", g[1]["text"])
        self.assertEqual(changelog.group_changelog("", hl), [])
        self.assertEqual([changelog.release_of(v) for v in ("3.16.53", "3.16.0", "v3.0", "3.9.0", "3.8.1", "")], ["3.17", "3.16", "3.0", "3.9", "3.9", ""])


class HighlightsTests(unittest.TestCase):
    """HIGHLIGHTS.md: for every major version that is out a short overview of its big topics (shown under Updates before the
    single versions) -- what it brings over the one before, the steps leading to it included; the coming one may have one."""

    def test_jede_hauptversion_hat_ihren_ueberblick(self):
        import changelog
        import updates
        root = os.path.join(os.path.dirname(__file__), "..")
        with open(os.path.join(root, "CHANGELOG.md"), encoding="utf-8") as f:
            cl = f.read()
        with open(os.path.join(root, "HIGHLIGHTS.md"), encoding="utf-8") as f:
            hl = changelog.highlights(f.read())
        groups = changelog.group_changelog(cl)
        series = [g["series"] for g in groups]
        self.assertEqual(series[0], changelog.release_of(updates.current_version()))
        self.assertFalse([g["series"] for g in groups if g["released"] and not hl.get(g["series"])],
                         "HIGHLIGHTS.md: Hauptversion ohne Überblick (Abschnitt '## X.Y' mit Punkten)")
        self.assertFalse([s for s in hl if s not in series], "HIGHLIGHTS.md: Hauptversion, die es im CHANGELOG nicht gibt")
        for s, points in hl.items():
            self.assertLessEqual(len(points), 6, "%s: höchstens sechs Punkte – nur die großen Themen" % s)
            for p in points:
                self.assertLessEqual(len(p), 150, "%s: ein Punkt, eine Zeile: %s" % (s, p))
                self.assertNotRegex(p, r"^- (Entwicklung|Development)\s*:", s)


class LayoutTests(unittest.TestCase):
    """The program's parts lie in src/<area>/ and are imported by their name alone (kontor.sources; the user, 2026-11-30: the top
    of the repository compact, grouped as it belongs together). update_guard reads them by the same rule (_inner)."""

    def test_the_parts_lie_in_their_areas(self):
        import kontor
        import update_guard as G
        self.assertEqual(kontor.sources(), program.SOURCES)
        self.assertEqual(kontor.sources(os.path.join(program.ROOT, "docs")), [])          # no src/ (an update cut off): the starter still starts
        self.assertEqual(sorted(set(os.listdir(program.SRC)) - {"__pycache__"}), sorted(os.path.basename(d) for d in program.SOURCES),
                         "src/ holds only areas (a file beside them would give the parts a second name: src.<area>.<part>)")
        top = sorted(f for f in os.listdir(program.ROOT) if f.endswith((".py", ".swift", ".jxa")))
        self.assertEqual(top, ["kontor.py"], "a part of the program belongs in src/<area>/ (CLAUDE.md, Aufbau)")
        self.assertEqual(sorted(os.path.basename(d) for d in program.SOURCES),
                         ["access", "assistant", "documents", "finance", "macapp", "moneymoney", "server", "update"], "a new area: CLAUDE.md, Aufbau, and docs/rules/aufbau.md")
        names = {}
        for path in program.files("*.py"):
            names.setdefault(os.path.basename(path).casefold(), []).append(path)
        self.assertEqual([p for ps in names.values() if len(ps) > 1 for p in ps], [], "the same name in two areas: one hides the other")
        for path in program.files("*.py"):
            rel = os.path.relpath(path, program.ROOT).replace(os.sep, "/")
            self.assertEqual(G._module(rel), os.path.basename(path)[:-3], rel)
        self.assertEqual(sorted(G.OWN), ["src/update/update_guard.py", "src/update/updates.py"])
        for rel in G.kept():
            self.assertTrue(os.path.isfile(os.path.join(program.ROOT, rel)), "update_guard names a file that is not there: " + rel)

    def test_no_leftovers_in_the_repository(self):
        """No copy a tool leaves behind (patch: .orig/.rej, editors: ~, .bak, .swp) is part of the program -- one slipped into a
        version once (src/server/service.py.orig); the check before an update would name it as a file it cannot read."""
        import subprocess
        files = subprocess.run(["git", "ls-files"], cwd=program.ROOT, capture_output=True, text=True).stdout.split("\n")
        self.assertEqual([f for f in files if re.search(r"(\.orig|\.rej|\.bak|\.swp|~)$", f)], [])


class MergeMarkTests(unittest.TestCase):
    def test_no_mark_of_a_conflict_left(self):
        """A conflict settled by half leaves its marks in the file -- in a stylesheet the browser says nothing, only the rule after
        them is gone. In no file of the repo a line of them ("=======" alone only beside the others: it also underlines a heading)."""
        import subprocess
        names = subprocess.run(["git", "ls-files"], cwd=program.ROOT, capture_output=True, text=True).stdout.split("\n")
        left = []
        for name in filter(None, names):
            try:
                with open(os.path.join(program.ROOT, name), encoding="utf-8") as f:
                    left += ["%s:%d" % (name, n) for n, line in enumerate(f, 1) if re.match("(<{7}|>{7}|[|]{7})( |$)", line)]
            except (UnicodeDecodeError, FileNotFoundError, IsADirectoryError):
                continue                    # (a picture, a font; deleted, not yet committed)
        self.assertEqual(left, [])


class BrowserWaitTests(unittest.TestCase):
    """wait_for_function only with a function: an expression is run with eval on every poll, which Kontor's CSP refuses
    (default-src 'self') -- the first look passes, a second one fails, so a test turns red only when the page is slow."""

    def test_waits_take_a_function(self):
        import glob
        import re
        wrong = []
        for path in sorted(glob.glob(os.path.join(program.ROOT, "tests", "*.py"))):
            with open(path, encoding="utf-8") as f:
                for n, line in enumerate(f, 1):
                    for m in re.finditer(r"wait_for_function\(\s*r?([\"'])(.*)", line):
                        if not re.match(r"\s*(\(\)|\w+|\([^)]*\)|\[[^\]]*\])\s*=>", m.group(2)):
                            wrong.append("%s:%d" % (os.path.basename(path), n))
        self.assertEqual(wrong, [], "wait_for_function(\"() => ...\") -- an expression is refused by the CSP once it polls")

    def test_home_moved_only_after_the_browser_started(self):
        """Playwright looks for its browsers under HOME (on GitHub no PLAYWRIGHT_BROWSERS_PATH is set): a test that moves HOME
        before it launches the browser passes here and fails there."""
        import ast
        import glob
        wrong = []
        for path in sorted(glob.glob(os.path.join(program.ROOT, "tests", "*.py"))):
            with open(path, encoding="utf-8") as f:
                tree = ast.parse(f.read())
            for fn in ast.walk(tree):
                if not isinstance(fn, ast.FunctionDef):
                    continue
                home = [n.lineno for n in ast.walk(fn) if isinstance(n, ast.Dict)
                        and any(isinstance(k, ast.Constant) and k.value == "HOME" for k in n.keys)]
                home += [n.lineno for n in ast.walk(fn) if isinstance(n, ast.Subscript) and isinstance(n.ctx, ast.Store)
                         and isinstance(n.slice, ast.Constant) and n.slice.value == "HOME"]
                launch = [n.lineno for n in ast.walk(fn) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
                          and n.func.attr == "launch"]
                if home and launch and min(home) < min(launch):
                    wrong.append("%s:%d" % (os.path.basename(path), min(home)))
        self.assertEqual(wrong, [], "HOME moved before the browser was launched")


class GoalTests(unittest.TestCase):
    """The user's goal for Kontor (ROADMAP.md, CLAUDE.md) must survive parallel chats: a version that drops it fails here."""

    def _read(self, name):
        with open(os.path.join(os.path.dirname(__file__), "..", name), encoding="utf-8") as f:
            return f.read()

    def test_goal_stays_in_the_roadmap(self):
        text = self._read("ROADMAP.md")
        for heading in ("## Ziel: dein digitaler CFO", "## Leitlinien", "## Entschieden", "## Offen"):
            self.assertIn("\n" + heading, text, heading)
        for words in ("Kein Haushaltsbuch", "Von der Gesellschaft ins Privatvermögen", "Gesellschaften auch führen",
                      "Der KI-Assistent ist der Kern", "**Sicherheit.**", "**Automatik:**", "**Daten erst nach Anmeldung:**",
                      "**Data-Warehouse (BigQuery):**", "**Reihenfolge:**", "**Name:**", "**Update-Prüfung:**", "**Assistent aktuell halten:**", "**Hilfe laufend:**", "ELSTER", "gemeinsame KI"):
            self.assertIn(words, text, words)

    def test_the_memory_as_decided_stays_in_the_roadmap(self):
        text = self._read("ROADMAP.md")
        for words in ("**Gedächtnis des KI-Assistenten:**", "Nur aus den eigenen Worten des Nutzers", "zählt als seine eigenen Worte"):
            self.assertIn(words, text, words)

    def test_every_test_file_is_in_the_rules(self):
        # docs/rules/tests.md: "Neue Testdatei oder neuer Prüfbereich: hier eintragen" -- five were missing (found 3.17.69). An
        # entry of its own under "Dateien", not the name somewhere in the text: test_python and test_mac_model stood only in
        # the account of what runs where, and in other files' brackets (found before 3.18.0)
        text = self._read("docs/rules/tests.md")
        self.assertIn("\n## Dateien\n", text)
        entries = text.split("\n## Dateien\n", 1)[1].split("\n## ")[0]
        while re.search(r"\([^()]*\)", entries):                 # what an entry says about its file -- other names in there are no entry
            entries = re.sub(r"\([^()]*\)", "", entries)
        named = set(re.findall(r"`(test_\w+)`", entries))
        here = os.path.dirname(os.path.abspath(__file__))
        missing = [f[:-3] for f in sorted(os.listdir(here)) if re.fullmatch(r"test_\w+\.py", f) and f[:-3] not in named]
        self.assertEqual(missing, [], "docs/rules/tests.md, „Dateien“: an entry `test_…` (what it checks) for each")
        self.assertEqual(sorted(n for n in named if not os.path.exists(os.path.join(here, n + ".py"))), [], "an entry for a test file that is gone")

    def test_versions_and_files_in_the_roadmap_are_real(self):
        # a chat wrote "3.17.V4" for its own number and never put it in; 3.17.42 named a probe 3.17.33 had removed
        text = self._read("ROADMAP.md")
        self.assertEqual(re.findall(r"\b\d+\.\d+\.[A-Za-z]\w*", text.replace("X.Y.Z", "")), [])
        root = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
        for path in set(re.findall(r"`(tests/[\w./-]+\.py)`", text)):
            gone = not os.path.exists(os.path.join(root, path))
            self.assertFalse(gone and not re.search(re.escape(path) + r"` aus \d+\.\d+\.\d+", text), path + " fehlt (Version dazuschreiben)")

    def test_goal_stays_in_the_rules(self):
        text = self._read("CLAUDE.md")
        self.assertIn("\n## Ziel\n", text)
        self.assertIn("digitale Finanzchef (CFO)", text)
        self.assertIn("ROADMAP.md", text.split("\n## Ziel\n")[1].split("\n## ")[0])

class PortfolioHistoryTests(unittest.TestCase):
    """Month-end values of a portfolio from MoneyMoney's portfolio_chart (made-up values)."""

    def _db(self, chart, securities):
        import sqlite3
        con = sqlite3.connect(":memory:")
        con.execute("CREATE TABLE portfolio_chart(account_key INTEGER, currency TEXT, timestamp INTEGER, balance REAL, securities_key INTEGER)")
        con.execute("CREATE TABLE securities(rowid INTEGER PRIMARY KEY, account_key INTEGER, quantity REAL, deleted INTEGER, name TEXT, isin TEXT, comment TEXT)")
        from datetime import datetime as DT
        ts = lambda d: int(DT(d.year, d.month, d.day, 12).timestamp())
        con.executemany("INSERT INTO portfolio_chart VALUES(1, 'EUR', ?, ?, ?)", [(ts(d), v, sk) for d, v, sk in chart])
        con.executemany("INSERT INTO securities VALUES(?, 1, ?, ?, ?, ?, 'GEHEIM')", [tuple(x) + ("Titel %d" % x[0], "XX%010d" % x[0])[len(x) - 3:] for x in securities])

        class DB:
            rows = lambda self, sql, params=(): con.execute(sql, params).fetchall()
            one = lambda self, sql, params=(): con.execute(sql, params).fetchone()
        return DB()

    def test_replaced_position_counts_until_the_next_update(self):
        # like a crowdinvesting account: one investment (points only when it changes), a cash position that appears in October
        # and is replaced by a new one (new row, the old one deleted) at the next update in November -> October includes it
        import mm_history as H
        from datetime import date as D
        chart = [(D(2026, 8, 3), 1000.0, 1), (D(2026, 10, 9), 0.30, 2), (D(2026, 10, 30), 0.30, 2), (D(2026, 11, 6), -0.30, 3)]
        db = self._db(chart, [(1, 1, 0), (2, 0, 1), (3, 1, 0)])
        r = H._portfolios(db, ["portfolio_chart", "securities"], [1], lambda k: {"balance_amount": 999.70}, D(2026, 11, 8))[1]
        self.assertEqual(r["amounts"]["2026-09"], 1000.0); self.assertEqual(r["amounts"]["2026-10"], 1000.3)

    def test_sold_position_ends_at_the_next_update(self):
        # sold in June: the next update (June 20) no longer has it -> not in the June month end
        import mm_history as H
        from datetime import date as D
        chart = [(D(2024, 5, 10), 500.0, 1), (D(2024, 5, 10), 200.0, 2), (D(2024, 6, 10), 520.0, 1), (D(2024, 6, 10), 210.0, 2),
                 (D(2024, 6, 20), 525.0, 1), (D(2024, 7, 10), 530.0, 1)]
        db = self._db(chart, [(1, 1, 0), (2, 0, 1)])
        r = H._portfolios(db, ["portfolio_chart", "securities"], [1], lambda k: {"balance_amount": 530.0}, D(2024, 7, 20))[1]
        self.assertEqual(r["amounts"]["2024-05"], 700.0); self.assertEqual(r["amounts"]["2024-06"], 525.0)

    def test_total_entry_beside_one_dominant_security(self):
        # one investment makes up nearly the whole portfolio, MoneyMoney also records the portfolio total: the total entry is
        # the one that matches the sum of the others exactly (not the investment, which matches only roughly) -> October with cash
        import mm_history as H
        from datetime import date as D, timedelta as TD
        chart, d = [], D(2026, 8, 7)
        while d <= D(2026, 11, 8):
            cash = 0.30 if D(2026, 10, 7) <= d < D(2026, 11, 4) else -0.30 if d >= D(2026, 11, 4) else 0.0
            chart += [(d, 1000.0, 1), (d, round(1000.0 + cash, 2), 2)]
            if D(2026, 10, 7) <= d < D(2026, 11, 4):
                chart.append((d, 0.30, 3))
            elif d >= D(2026, 11, 4):
                chart.append((d, -0.30, 4))
            d += TD(days=3)
        db = self._db(chart, [(1, 1, 0), (3, 0, 1), (4, 0, 0, "Guthaben", "")])
        r = H._portfolios(db, ["portfolio_chart", "securities"], [1], lambda k: {"balance_amount": 999.70}, D(2026, 11, 8))[1]
        self.assertEqual(r["amounts"]["2026-09"], 1000.0); self.assertEqual(r["amounts"]["2026-10"], 1000.3)
        # the breakdown: the securities without the total entry, with name and ISIN; the old cash position until its replacement
        wp = {w["name"]: w for w in r["securities"]}
        self.assertEqual(sorted(wp), ["Titel 1", "Titel 3"]); self.assertEqual(wp["Titel 1"]["isin"], "XX0000000001")
        self.assertEqual(wp["Titel 1"]["amounts"]["2026-10"], 1000.0); self.assertEqual(wp["Titel 3"]["amounts"], {"2026-10": 0.3})

    def test_single_security_beside_its_total_entry(self):
        # a portfolio holding one fund; MoneyMoney records the fund (row with ISIN) and the portfolio total (no row), both equal:
        # the total entry is the one without a row -> the breakdown shows the fund with its ISIN, not an unnamed series
        import mm_history as H
        from datetime import date as D, timedelta as TD
        chart, d, v = [], D(2026, 8, 7), 7900.0
        while d <= D(2026, 11, 8):
            chart += [(d, v, 1), (d, v, 9)]
            d, v = d + TD(days=3), round(v + 2.5, 2)
        db = self._db(chart, [(1, 3, 0)])
        r = H._portfolios(db, ["portfolio_chart", "securities"], [1], lambda k: {"balance_amount": round(v - 2.5, 2)}, D(2026, 11, 8))[1]
        self.assertEqual([(w["name"], w["isin"]) for w in r["securities"]], [("Titel 1", "XX0000000001")])
        self.assertEqual(r["securities"][0]["amounts"]["2026-09"], r["amounts"]["2026-09"])

    def test_names_from_moneymoneys_short_columns(self):
        # MoneyMoney's securities table has no "name" column: the name is the value of ident/symbol/wpn that reads like a name
        # (not a ticker in capitals, not a WKN or an ISIN)
        import sqlite3
        import mm_history as H
        from datetime import date as D, datetime as DT
        con = sqlite3.connect(":memory:")
        con.execute("CREATE TABLE portfolio_chart(account_key INTEGER, currency TEXT, timestamp INTEGER, balance REAL, securities_key INTEGER)")
        con.execute("CREATE TABLE securities(rowid INTEGER PRIMARY KEY, account_key INTEGER, quantity REAL, deleted INTEGER, ident TEXT, symbol TEXT, wpn TEXT, isin TEXT)")
        ts = int(DT(2026, 10, 10, 12).timestamp())
        con.executemany("INSERT INTO portfolio_chart VALUES(1, 'EUR', ?, ?, ?)", [(ts, 600.0, 1), (ts, 400.0, 2)])
        con.executemany("INSERT INTO securities VALUES(?, 1, 1, 0, ?, ?, ?, ?)",
                        [(1, "IE00B4L5Y983", "EUNL", "A0RPWH", "IE00B4L5Y983"), (2, "Beispiel Fonds Welt", "BFW", "A1B2C3", "US0378331005")])

        class DB:
            rows = lambda self, sql, params=(): con.execute(sql, params).fetchall()
            one = lambda self, sql, params=(): con.execute(sql, params).fetchone()
        r = H._portfolios(DB(), ["portfolio_chart", "securities"], [1], lambda k: {"balance_amount": 1000.0}, D(2026, 11, 8))[1]
        wp = {w["isin"]: w["name"] for w in r["securities"]}
        self.assertEqual(wp, {"IE00B4L5Y983": "", "US0378331005": "Beispiel Fonds Welt"})

    def test_value_per_day_from_the_balance_chart(self):
        # a portfolio whose history MoneyMoney keeps in balance_chart: its value at the end of each day with a point, before
        # today only; a level read at the start of a day is the day before's end, a change is the current value minus all later
        import mm_history as H
        from datetime import date as D
        pts = {D(2026, 9, 3): 100.0, D(2026, 9, 30): 120.0, D(2026, 10, 1): 130.0, D(2026, 11, 8): 140.0, D(2026, 11, 9): 150.0}
        self.assertEqual(H._day_ends(pts, "level", "end", 1.0, 150.0, D(2026, 11, 8)),
                         {"2026-09-03": 100.0, "2026-09-30": 120.0, "2026-10-01": 130.0})
        self.assertEqual(H._day_ends(pts, "level", "start", 0.01, 1.5, D(2026, 11, 8)),
                         {"2026-09-02": 1.0, "2026-09-29": 1.2, "2026-09-30": 1.3, "2026-11-07": 1.4})
        ch = {D(2026, 9, 3): 10.0, D(2026, 9, 30): -2.5, D(2026, 10, 15): 4.0, D(2026, 11, 9): 1.0}           # (one in the future)
        self.assertEqual(H._day_ends(ch, "delta", "end", 1.0, 500.0, D(2026, 11, 8)),
                         {"2026-09-03": 497.5, "2026-09-30": 495.0, "2026-10-15": 499.0})

    def test_value_per_day_matches_the_month_ends(self):
        # every month's end is the last day's value of that month, whatever the reading (level at the end or the start of a
        # day, change) and the scale -- the chart above the transactions and the balance sheet never disagree
        import random
        import mm_history as H
        from datetime import date as D, timedelta as TD
        rnd = random.Random(20261213)
        for case in range(400):
            today = D(2026, 11, 4) + TD(days=rnd.randint(-40, 40))
            pts = {}
            for _ in range(rnd.randint(1, 30)):
                pts[D(2025, 1, 1) + TD(days=rnd.randint(0, 720))] = round(rnd.uniform(-5000, 90000), 2)
            kind, when, scale = rnd.choice(["level", "delta"]), rnd.choice(["end", "start"]), rnd.choice([1.0, 0.01])
            saldo = round(rnd.uniform(0, 90000), 2)
            days, months = H._day_ends(pts, kind, when, scale, saldo, today), H._month_ends(pts, kind, when, scale, saldo, today)
            self.assertTrue(all(D.fromisoformat(k) < today for k in days), case)
            last, cur = {}, "%04d-%02d" % (today.year, today.month)
            for k in sorted(days):
                if k[:7] < cur:          # (this month has no month's end yet)
                    last[k[:7]] = days[k]
            self.assertEqual({k: v for k, v in months.items() if k in last}, last, case)

    def test_kontor_records_the_value_of_the_fetch_day(self):
        # Kontor's own record: a portfolio's value on the day MoneyMoney fetched it (today if that is unknown, too old or
        # later than today), the latest of a day counts, never an account with transactions, at most DEPOT_DAYS_MAX days
        import core
        from datetime import datetime as DT
        from model import Account
        today = date(2026, 11, 4)
        dep = lambda u, v, when: Account(u, "Depot", "portfolio", False, 0, v, "EUR", portfolio=True, refresh=when)
        giro = Account("g", "Giro", "Girokonto", False, 0, 50.0, "EUR", refresh=DT(2026, 11, 3, 9))
        days = {}
        self.assertTrue(core.record_days(days, [dep("a", 100.0, DT(2026, 11, 2, 18)), dep("b", 200.0, None), dep("c", 300.0, DT(2001, 1, 1)),
                                                dep("d", 400.0, DT(2026, 11, 5, 8)), giro], today))
        self.assertEqual(days, {"a": {"2026-11-02": 100.0}, "b": {"2026-11-04": 200.0}, "c": {"2026-11-04": 300.0}, "d": {"2026-11-04": 400.0}})
        self.assertFalse(core.record_days(days, [dep("a", 100.0, DT(2026, 11, 2, 21))], today))
        self.assertTrue(core.record_days(days, [dep("a", 101.5, DT(2026, 11, 2, 22))], today))
        self.assertEqual(days["a"], {"2026-11-02": 101.5})
        days = {"a": {(date(1970, 1, 1) + timedelta(days=i)).isoformat(): 1.0 for i in range(core.DEPOT_DAYS_MAX)}}
        core.record_days(days, [dep("a", 7.0, DT(2026, 11, 3, 9))], today)
        self.assertEqual(len(days["a"]), core.DEPOT_DAYS_MAX)
        self.assertNotIn("1970-01-01", days["a"]); self.assertIn("1970-01-02", days["a"]); self.assertEqual(days["a"]["2026-11-03"], 7.0)
        # a damaged store (none, or a row that is none) is made anew, not a failed fetch; merging keeps what is there
        st = {"depot_days": ["kaputt"]}
        core.record_days(core.days_of(st), [dep("a", 5.0, None)], today)
        self.assertEqual(st["depot_days"], {"a": {"2026-11-04": 5.0}})
        st = {"depot_days": {"a": 5, "b": {"2026-10-01": 1.0}}}
        core.merge_days(st, {"a": {"2026-10-02": 2.0}, "b": {"2026-10-03": 3.0}, "c": "kaputt"})
        self.assertEqual(st["depot_days"], {"a": {"2026-10-02": 2.0}, "b": {"2026-10-01": 1.0, "2026-10-03": 3.0}})


class SecurityNameTests(unittest.TestCase):
    """Names of securities by ISIN (OpenFIGI, only on request) and how they are shown (made-up values)."""

    def test_isin_check_digit(self):
        from security_names import valid_isin
        self.assertTrue(valid_isin("IE00B4L5Y983")); self.assertTrue(valid_isin("us0378331005"))
        self.assertFalse(valid_isin("IE00B4L5Y984")); self.assertFalse(valid_isin("A0RPWH")); self.assertFalse(valid_isin("n:Fonds"))

    def test_lookup_sends_only_valid_isins_in_batches(self):
        import urllib.error
        import security_names as N
        sent, waits = [], []
        isins = ["IE00B4L5Y983", "US0378331005", "BAD", "IE00B4L5Y984"] + ["DE0007164600"]

        def post(jobs):
            sent.append([j["idValue"] for j in jobs])
            if len(sent) == 1:
                raise urllib.error.HTTPError(N.URL, 429, "too many", {}, None)       # once too many requests: wait, retry
            return [{"data": [{"name": "ISHARES CORE MSCI WORLD", "ticker": "EUNL"}, {"name": "ISHARES CORE MSCI WORLD"}, {"name": "ISHARES MSCI"}]}
                    if j["idValue"] == "IE00B4L5Y983" else {"warning": "No identifier found."} for j in jobs]
        old = N.BATCH
        try:
            N.BATCH = 2
            names = N.lookup(isins, post=post, sleep=waits.append)
        finally:
            N.BATCH = old
        self.assertEqual(names, {"IE00B4L5Y983": "ISHARES CORE MSCI WORLD"})
        self.assertTrue(all(N.valid_isin(i) for b in sent for i in b)); self.assertEqual(sorted({i for b in sent for i in b}), ["DE0007164600", "IE00B4L5Y983", "US0378331005"])
        self.assertEqual(waits[0], 7.0); self.assertIn(N.PAUSE, waits)

    def test_unnamed_leaves_out_named_and_done(self):
        from security_names import unnamed
        hist = {"u1": [{"name": "", "isin": "IE00B4L5Y983"}, {"name": "Beispiel", "isin": "US0378331005"}]}
        snaps = {"2026-09": {"u1": {"DE0007164600": 1.0, "n:Fonds": 2.0, "US0378331005": 3.0}}}
        self.assertEqual(unnamed(hist, snaps, {}), ["DE0007164600", "IE00B4L5Y983"])
        self.assertEqual(unnamed(hist, snaps, {"DE0007164600": "Aus dem Export"}), ["IE00B4L5Y983"])
        self.assertEqual(unnamed(hist, snaps, {}, ["DE0007164600", "IE00B4L5Y983"]), [])

    def test_names_changed_by_hand_in_the_list_of_all(self):
        from security_names import catalog, set_names
        known = catalog({"u1": [{"name": "", "isin": "ie00b4l5y983"}, {"name": "Beispiel", "isin": "US0378331005"}]}, {"DE0007164600": "Aus dem Export", "n:Fonds": "Fonds"})
        self.assertEqual(known, {"IE00B4L5Y983": "", "US0378331005": "Beispiel", "DE0007164600": "Aus dem Export"})
        found = {"names": {"IE00B4L5Y983": "ISHARES CORE MSCI WORLD"}, "without": [], "own": {"DE0007164600": "Alt"}}
        set_names(found, {"IE00B4L5Y983": "ISHARES CORE MSCI WORLD", "US0378331005": " Mein Name ", "DE0007164600": "", "XX0000000000": "Fremd"}, known)
        self.assertEqual(found["own"], {"US0378331005": "Mein Name"})          # unchanged or empty: none of your own
        self.assertEqual(found["names"], {"IE00B4L5Y983": "ISHARES CORE MSCI WORLD"})

    def test_shown_name_keeps_moneymoneys_name_and_isin(self):
        from datetime import date as D
        from model import Account
        from report import depot_holdings
        acc = Account("u1", "Depot", "portfolio", False, 0, 0.0, "EUR", portfolio=True)
        state = {"history_mm_sec": {"u1": [{"name": "", "isin": "IE00B4L5Y983", "amounts": {"2026-09": 100.0}},
                                           {"name": "Beispiel", "isin": "US0378331005", "amounts": {"2026-09": 50.0}},
                                           {"name": "", "isin": "DE0007164600", "amounts": {"2026-09": 25.0}}]},
                 "sec_search": {"names": {"IE00B4L5Y983": "ISHARES CORE MSCI WORLD", "US0378331005": "NICHT GENUTZT"}}}
        rows = {r["isin"]: r for r in depot_holdings(acc, {"2026-09": 175.0}, ["2026-09"], D(2026, 11, 8), state, None, {})}
        a, b, c = rows["IE00B4L5Y983"], rows["US0378331005"], rows["DE0007164600"]
        self.assertEqual((a["name"], a["orig"], a["source"]), ("ISHARES CORE MSCI WORLD", "", "lookup"))     # looked up: only without a name
        self.assertEqual((b["name"], b["orig"], b["source"]), ("Beispiel", "Beispiel", ""))                  # MoneyMoney's name goes first
        state["sec_search"]["own"] = {"US0378331005": "Mein Name"}                                          # changed in the list of names
        b = {r["isin"]: r for r in depot_holdings(acc, {"2026-09": 175.0}, ["2026-09"], D(2026, 11, 8), state, None, {})}["US0378331005"]
        self.assertEqual((b["name"], b["orig"], b["source"]), ("Mein Name", "Beispiel", "own_name"))
        self.assertEqual((c["name"], c["orig"], c["source"]), ("DE0007164600", "", ""))                      # nothing known: the ISIN

    def test_unnamed_history_joins_the_single_security(self):
        from datetime import date as D
        from model import Account
        from report import depot_holdings
        acc = Account("u1", "Police", "portfolio", False, 0, 0.0, "EUR", portfolio=True)
        mk = ["2026-09", "2026-10", "2026-11"]
        werte = {"2026-09": 7912.47, "2026-10": 7938.83, "2026-11": 8063.29}
        state = {"history_mm_sec": {"u1": [{"name": "", "isin": "", "amounts": {"2026-09": 7912.47, "2026-10": 7938.83}}]}}
        live = [{"name": "ETF Welt", "isin": "IE00B4L5Y983", "marketValue": 8063.29}]
        rows = depot_holdings(acc, werte, mk, D(2026, 11, 8), state, live, {})
        self.assertEqual(len(rows), 1)                                        # one security throughout, no "Unnamed 1"
        self.assertEqual((rows[0]["isin"], rows[0]["amounts"]), ("IE00B4L5Y983", werte))
        # two securities now: which one the history was is unknown – kept apart, nothing guessed
        live2 = live + [{"name": "Anleihe", "isin": "DE0001102580", "marketValue": 0.01 + 100}]
        rows = depot_holdings(acc, dict(werte, **{"2026-11": 8163.30}), mk, D(2026, 11, 8), state, live2, {})
        self.assertEqual(sum(1 for r in rows if not r["isin"] and not r.get("rest")), 1)
        # a named history of its own: the unnamed series is not joined to it
        state["history_mm_sec"]["u1"].append({"name": "ETF Welt", "isin": "IE00B4L5Y983", "amounts": {"2026-10": 1.0}})
        rows = depot_holdings(acc, werte, mk, D(2026, 11, 8), state, live, {})
        self.assertTrue(any(not r["isin"] and not r.get("rest") for r in rows))


class SecurityHardeningTests(unittest.TestCase):
    """No plain-text fallback, sessions ended on a password change, external receipts limited."""

    def test_no_plain_text_fallback(self):
        import tempfile, storage
        d = tempfile.mkdtemp()
        orig = storage.selftest
        storage.selftest = lambda master: False
        try:
            with self.assertRaises(storage.StoreError):
                storage.Store(d, b"k" * 32)
        finally:
            storage.selftest = orig
        self.assertFalse(storage.Store(d, None).encrypted)          # only without any key (tests, never the service)

    def test_password_change_ends_other_sessions(self):
        import auth
        ss = auth.Sessions(); a = ss.create("127.0.0.1", "pw"); b = ss.create("100.64.0.2", "pw")
        self.assertEqual(ss.drop_others(a["token"]), 1)
        self.assertIsNotNone(ss.get(a["token"])); self.assertIsNone(ss.get(b["token"]))

    def test_external_receipts_limited(self):
        import tempfile, receipts, storage
        d = tempfile.mkdtemp(); st = storage.Store(d, None)
        bl = receipts.Belege(st, {"receipts": {"folder": os.path.join(d, "Belege")}})
        home = os.path.expanduser("~")
        self.assertTrue(bl.external_ok(os.path.join(home, "Documents", "Rechnung.pdf")))
        self.assertTrue(bl.external_ok(os.path.join(home, "Library", "Mobile Documents", "com~apple~CloudDocs", "Beleg.pdf")))
        self.assertFalse(bl.external_ok(os.path.join(home, ".ssh", "id_ed25519.pdf")))           # hidden folder
        self.assertFalse(bl.external_ok(os.path.join(home, "Library", "Keychains", "login.pdf")))  # Library outside the cloud folders
        self.assertFalse(bl.external_ok(os.path.join(d, "config.pdf")))                           # Kontor's data folder
        self.assertFalse(bl.external_ok(os.path.join(home, "Documents", "notes.sqlite")))         # not a receipt type

    def test_session_renewed_and_subfolders_inside(self):
        import auth, tempfile, receipts, storage
        ss = auth.Sessions(); a = ss.create("127.0.0.1", "pw"); old = a["token"]
        new = ss.rotate(old)
        self.assertIsNone(ss.get(old)); self.assertIsNotNone(ss.get(new)); self.assertNotEqual(old, new)
        d = tempfile.mkdtemp(); st = storage.Store(d, None)
        for pat, want in (("../../{year}", "2026"), ("/etc/{year}", "2026"), ("{year}/{month}", os.path.join("2026", "03")), ("{jahr.__class__}", "2026")):
            bl = receipts.Belege(st, {"receipts": {"folder": os.path.join(d, "B"), "subfolder": pat}})
            self.assertEqual(bl.subfolder({"date": "2026-03-04"}), want, pat)
        # saving a pattern: braces only around the placeholders, always inside the folder
        for pat in ("{year}", "{year}/{month}", "Belege {entity}/{account}", "", "2026"):
            self.assertIsNone(receipts.pattern_problem(pat), pat)
        for pat in ("{jahr}", "{year", "year}", "{year:>4}", "{0}", "{jahr.__class__}", "{{year}}", "../{year}", "/etc/{year}", "~/x", "a/../b"):
            self.assertTrue(receipts.pattern_problem(pat), pat)


class KontorBookingsTests(unittest.TestCase):
    def test_list_of_created_bookings(self):
        import service
        txs = [F.tx("ga.vd", date(2026, 10, 31), -3000.0, "Zinsen", "Zinsen Oktober #kontor-zins-2026-10"),
               F.tx("priv.bet.ga", date(2026, 11, 2), 1500.0, "Wertanpassung", "Anteil 40 % #kontor-wert-20261102-1"),
               F.tx("priv.giro", date(2026, 10, 3), -900.0, "Bank", "Rate", comment="→ Darlehen gespiegelt (#kontor-tx-7)")]
        led = Ledger(accounts_from_export(F.accounts_raw({})), tx_from_export(txs))
        out = service.kontor_bookings(led)
        self.assertEqual([(x["kind"], x["mark"]) for x in out], [("value", "#kontor-wert-20261102-1"), ("interest", "#kontor-zins-2026-10")])   # newest first; a comment alone is no booking
        self.assertEqual(out[1]["purpose"], "Zinsen Oktober"); self.assertEqual(out[1]["amount"], -3000.0)
        self.assertEqual(service.kontor_bookings(None), [])


class StatelessLoanTests(unittest.TestCase):
    """Kontor keeps no list of its bookings: what is booked is recognised in MoneyMoney -- by its mark, or as an equal booking
    you made yourself. Deleted there: proposed again (older than the last check: only with your approval)."""
    today = date(2026, 11, 4)

    def booked(self, cfg=None):
        """All of the loan booked (as if written), then MoneyMoney read again."""
        led = make_ledger({"ga.vd": -1200000.0}, F.ga_transactions(self.today))
        res = plan_loan(led, cfg or loan_cfg(), self.today)
        return led.without_planned(keep=[p.key for p in res.proposals]), res

    def test_deleted_changed_unmarked(self):
        real, res = self.booked()
        self.assertEqual(plan_loan(real.fork(), loan_cfg(), self.today).proposals, [])
        z = next(t for t in real.txs if "#kontor-zins-2026-03" in t.purpose)
        tl = next(t for t in real.txs if "#kontor-tx-" in t.purpose and t.booking_date == date(2026, 5, 1))
        # deleted in MoneyMoney: proposed again, older than the last check -> waits for you; the interest after it waits too
        gone = _replace_tx(_replace_tx(real, z), tl)
        seen = Seen(Seen.top_id(real), self.today)
        again = plan_loan(gone.fork(), loan_cfg(), self.today, seen=seen)
        self.assertEqual(sorted((p.kind, p.booking_date.isoformat()) for p in again.proposals), [("interest", "2026-03-31"), ("repayment", "2026-05-01")])
        self.assertTrue(all(p.retro for p in again.proposals))
        # changed there (its mark kept): counts as it is now
        ch = _replace_tx(real, z, -1234.56)
        self.assertEqual(plan_loan(ch.fork(), loan_cfg(), self.today).proposals, [])
        # its mark removed: the repayment is found by amount and day, the interest by its text (interest you booked)
        z.purpose, tl.purpose = "Zinsen März", "Annuität Mai"
        r = plan_loan(real.fork(), loan_cfg(), self.today)
        self.assertEqual(r.proposals, []); self.assertTrue(any("03/2026" in i for i in r.info))

    def test_replaced_or_gone_payment_and_both_interests(self):
        real, res = self.booked()
        pay = next(t for t in real.txs if t.account_uuid == F.uid("ga.kk") and t.booking_date == date(2026, 6, 1))
        # MoneyMoney replaced the payment (new number, a day later): Kontor's repayment counts for it -- nothing new, no note
        import dataclasses
        moved = Ledger(real.accounts, [dataclasses.replace(t, id=990001, booking_date=date(2026, 6, 2)) if t is pay else t for t in real.txs])
        r = plan_loan(moved.fork(), loan_cfg(), self.today)
        self.assertEqual(r.proposals, []); self.assertFalse(r.warnings, r.warnings)
        # the payment gone: a note to check Kontor's repayment (it deletes nothing)
        gone = Ledger(real.accounts, [t for t in real.txs if t is not pay])
        r = plan_loan(gone.fork(), loan_cfg(), self.today)
        self.assertEqual(r.proposals, []); self.assertTrue(any("keiner erkannten Zahlung" in w for w in r.warnings), r.warnings)
        # interest of Kontor's and yours in the same month: a warning (one of them is too much)
        both = real.fork(); both.post(F.uid("ga.vd"), date(2026, 7, 15), -3000.0, "Bank", "Zinsen Juli laut Bank").planned = False
        r = plan_loan(both, loan_cfg(), self.today)
        self.assertEqual(r.proposals, []); self.assertTrue(any("07/2026" in w for w in r.warnings), r.warnings)

    def test_new_since_last_check_and_dont_book(self):
        today = self.today
        led = make_ledger({"ga.vd": -1200000.0}, F.ga_transactions(date(2026, 10, 30)))
        last = max(t.id for t in led.txs)
        before = plan_loan(led, loan_cfg(), date(2026, 10, 30))          # all booked until the last check on 30 October
        real = led.without_planned(keep=[p.key for p in before.proposals])
        real = Ledger(real.accounts, real.txs + tx_from_export([F.tx("ga.kk", date(2026, 11, 1), -6000.0, "Verkäufer", F.ANNUITY_TEXT, "", F.SELLER_IBAN)]))
        res = plan_loan(real.fork(), loan_cfg(), today, seen=Seen(last, date(2026, 10, 30)))
        self.assertEqual(sorted((p.kind, p.booking_date.isoformat(), p.retro) for p in res.proposals),
                         [("interest", "2026-10-31", False), ("repayment", "2026-11-01", False)])       # the payment after it, the month ended after it
        # an older repayment left out (waiting for you): the interest after it waits too -- it is computed from the balance
        led = make_ledger({"ga.vd": -1200000.0}, F.ga_transactions(today))
        t3 = next(p for p in plan_loan(led.fork(), loan_cfg(), today).proposals if p.kind == "repayment" and p.booking_date == date(2026, 3, 1))
        res = plan_loan(led.fork(), loan_cfg(), today, seen=Seen(0, date(2000, 1, 1)), hold={t3.key})
        self.assertNotIn(t3.key, [p.key for p in res.proposals])
        self.assertEqual([p.booking_date for p in res.proposals if p.kind == "interest" and p.retro], [date(2026, m + 1, 1) - timedelta(days=1) for m in range(3, 11)])      # March to October
        self.assertFalse([p for p in res.proposals if p.kind == "interest" and p.booking_date < date(2026, 3, 1) and p.retro])
        # interest from the debt at the end of the month before: left out with the repayment before it -- booked now it would
        # count the debt without it, and booked interest is never adjusted (March's own interest comes from February's debt)
        monthly = loan_cfg(interest={"model": "remaining_debt_monthly", "rate_list": [{"from_date": "2025-11-20", "percent": 3.0}], "booking_day": "ultimo"})
        res = plan_loan(led.fork(), monthly, today, seen=Seen(0, date(2000, 1, 1)), hold={t3.key})
        self.assertEqual([p.booking_date for p in res.proposals if p.kind == "interest"], [date(2026, m + 1, 1) - timedelta(days=1) for m in range(1, 4)])
        self.assertTrue([p for p in res.proposals if p.kind == "repayment" and p.booking_date > date(2026, 3, 1)])   # the repayments after it stay
        full = {p.booking_date: p.key for p in plan_loan(led.fork(), monthly, today).proposals if p.kind == "interest"}
        self.assertEqual(sorted(res.waiting), sorted(k for d, k in full.items() if d > date(2026, 3, 31)))     # named: shown as waiting
        # an interest left out itself: the ones after it wait for it (each is booked into the loan's account)
        res = plan_loan(led.fork(), monthly, today, seen=Seen(0, date(2000, 1, 1)), hold={full[date(2026, 6, 30)]})
        self.assertEqual([p.booking_date for p in res.proposals if p.kind == "interest"], [date(2026, m + 1, 1) - timedelta(days=1) for m in range(1, 6)])
        # with the payment: March's interest on the day of March's payment comes from February's debt -- it stays
        paid = dict(monthly, interest=dict(monthly["interest"], booking_day="with_payment"))
        res = plan_loan(led.fork(), paid, today, seen=Seen(0, date(2000, 1, 1)), hold={t3.key})
        self.assertEqual([p.booking_date for p in res.proposals if p.kind == "interest"], [date(2026, m, 1) for m in range(1, 4)])
        # the year's base is the debt on 31 December: a repayment left out in the year before holds the whole year's interest
        early = make_ledger({"ga.vd": -1200000.0}, F.ga_transactions(today, extra=[F.tx("ga.kk", date(2025, 12, 10), -6000.0, "Verkäufer", F.ANNUITY_TEXT, "", F.SELLER_IBAN)]))
        res = plan_loan(early.fork(), loan_cfg(from_date="2025-12-01"), today)
        self.assertEqual(len([p for p in res.proposals if p.kind == "interest"]), 10)                     # January to October
        dec = next(p for p in res.proposals if p.kind == "repayment" and p.booking_date == date(2025, 12, 10))
        res = plan_loan(early.fork(), loan_cfg(from_date="2025-12-01"), today, seen=Seen(0, date(2000, 1, 1)), hold={dec.key})
        self.assertEqual([p for p in res.proposals if p.kind == "interest"], [])
        # ... not with a base you set for the year (it does not come from the balance)
        fixed = loan_cfg(from_date="2025-12-01", interest=dict(loan_cfg()["interest"], base_override={"2026": 1000000.0}))
        res = plan_loan(early.fork(), fixed, today, seen=Seen(0, date(2000, 1, 1)), hold={dec.key})
        self.assertEqual([p.amount for p in res.proposals if p.kind == "interest"], [-2500.0] * 10)
        self.assertEqual(len([p for p in res.proposals if p.kind == "repayment"]), 11)                   # January to November
        # "Don't book" (settings): never proposed
        cfg = {"loans": [loan_cfg()], "not_book": [{"key": t3.key}]}
        self.assertNotIn(t3.key, [p.key for p in plan_all(make_ledger({"ga.vd": -1200000.0}, F.ga_transactions(today)), cfg, today).proposals])

    def test_two_equal_payments_one_booked_by_hand(self):
        txs = [F.tx("ga.kk", date(2026, 10, 1), -500.0, "Verkäufer", F.ANNUITY_TEXT, "", F.SELLER_IBAN),
               F.tx("ga.kk", date(2026, 10, 2), -500.0, "Verkäufer", F.ANNUITY_TEXT, "", F.SELLER_IBAN),
               F.tx("ga.vd", date(2026, 10, 1), 500.0, "Ich", "Rate von Hand")]
        led = make_ledger({"ga.vd": -1200000.0}, txs)
        cfg = loan_cfg(from_date="2026-10-01", interest={}, expected_monthly=False)
        res = plan_loan(led, cfg, date(2026, 10, 20))
        self.assertEqual([(p.kind, p.booking_date) for p in res.proposals], [("repayment", date(2026, 10, 2))])     # each booking counts once


class StaleInterestTests(unittest.TestCase):
    """Kontor never changes interest it booked: when the debt it came from changed since (a payment entered later, a rate
    changed), a note names the right amounts -- each, and every new interest, counting the ones before it as corrected, so
    one round of changes fits. An amount you set yourself (the bank's) is yours; less than 1 euro off is not noted."""
    today = date(2026, 11, 4)
    monthly = loan_cfg(interest={"model": "remaining_debt_monthly", "rate_list": [{"from_date": "2025-11-20", "percent": 3.0}], "booking_day": "ultimo"})

    @staticmethod
    def book(led, cfg, today):
        res = plan_loan(led, cfg, today)
        return led.without_planned(keep=[p.key for p in res.proposals])

    @staticmethod
    def stale(led, cfg, today, **kw):
        return [w for w in plan_loan(led.fork(), cfg, today, **kw).warnings if "passen nicht mehr" in w]

    def correct(self, led, note):
        """Every month the note names set to the right amount in MoneyMoney (the mark kept)."""
        import re
        for month, amount in re.findall(r"(\d\d/\d{4}): (−?[\d.]+,\d\d) € statt", note):
            z = next(t for t in led.txs if "#kontor-zins-%s-%s" % (month[3:], month[:2]) in t.purpose)
            led = _replace_tx(led, z, float(amount.replace("−", "-").replace(".", "").replace(",", ".")))
        return led

    def late_payment(self):
        """Everything booked until 4 November; then an extra payment in March, entered in MoneyMoney only now."""
        real = self.book(make_ledger({"ga.vd": -1200000.0}, F.ga_transactions(self.today)), self.monthly, self.today)
        self.assertEqual(self.stale(real, self.monthly, self.today), [])
        import dataclasses
        accs = {u: dataclasses.replace(a) for u, a in real.accounts.items()}          # its own balances (planning moves them)
        return real, Ledger(accs, real.txs + tx_from_export([F.tx("ga.kk", date(2026, 3, 10), -20000.0, "Verkäufer", "Sondertilgung", "", F.SELLER_IBAN)]))

    def test_payment_entered_later(self):
        real, late = self.late_payment()
        late = self.book(late, self.monthly, self.today)                      # its repayment booked: April to October are off
        note = self.stale(late, self.monthly, self.today)
        self.assertEqual(len(note), 1)
        self.assertEqual([m for m in ("%02d/2026" % i for i in range(1, 12)) if m in note[0]], ["%02d/2026" % i for i in range(4, 11)])
        self.assertIn("04/2026: −2.927,44 € statt −2.977,44 €", note[0])  # April: 3 % / 12 of 20,000 less
        # set as the note says: nothing left to note, nothing to book (each right amount counted the ones before it)
        fixed = self.correct(late, note[0])
        self.assertEqual(self.stale(fixed, self.monthly, self.today), [])
        self.assertEqual(plan_loan(fixed.fork(), self.monthly, self.today).proposals, [])
        # an amount of yours (the bank's) for April: April is yours, the months after it are noted from it
        april = next(t for t in late.txs if "#kontor-zins-2026-04" in t.purpose)
        bank = self.stale(_replace_tx(late, april, -2951.11), self.monthly, self.today)
        self.assertNotIn("04/2026", bank[0]); self.assertIn("05/2026", bank[0])
        # less than 1 euro off (the bank's amount a little higher than Kontor's): nothing noted after it
        self.assertEqual(self.stale(_replace_tx(real, next(t for t in real.txs if "#kontor-zins-2026-04" in t.purpose), -2977.94), self.monthly, self.today), [])

    def test_new_interest_in_the_same_run_counts_the_corrections(self):
        _, late = self.late_payment()
        end = date(2026, 11, 30)                                               # November's interest is due in this run too
        res = plan_loan(late, self.monthly, end)
        self.assertEqual(sorted(p.kind for p in res.proposals), ["interest", "repayment"])
        late = late.without_planned(keep=[p.key for p in res.proposals])
        fixed = self.correct(late, self.stale(late, self.monthly, end)[0])
        self.assertEqual(self.stale(fixed, self.monthly, end), [])
        # November was booked as if corrected: to the cent what Kontor books for it now (less than the note's 1 euro apart)
        nov = next(t for t in fixed.txs if "#kontor-zins-2026-11" in t.purpose)
        again = plan_loan(_replace_tx(fixed, nov).fork(), self.monthly, end).proposals
        self.assertEqual([p.amount for p in again if p.kind == "interest"], [nov.amount])

    def test_nothing_noted_after_something_unclear(self):
        real, _ = self.late_payment()
        # Kontor's March repayment deleted in MoneyMoney: it waits for you -- booking fully automatically leaves it out of
        # the plan, so the interest after it cannot be judged (proposed again with your approval: nothing to note either)
        tl = next(t for t in real.txs if "#kontor-tx-" in t.purpose and t.booking_date == date(2026, 3, 1))
        gone = _replace_tx(real, tl)
        seen = Seen(Seen.top_id(real), self.today)
        self.assertEqual(self.stale(gone, self.monthly, self.today, seen=seen, auto=True), [])
        self.assertEqual(self.stale(gone, self.monthly, self.today, seen=seen), [])
        # Kontor's interest twice in a month (its mark twice in MoneyMoney): the note to delete one, nothing noted after it
        z = next(t for t in real.txs if "#kontor-zins-2026-04" in t.purpose)
        import dataclasses
        twice = Ledger({u: dataclasses.replace(a) for u, a in real.accounts.items()}, real.txs + [dataclasses.replace(z, id=990002)])
        twice.accounts[F.uid("ga.vd")].balance = round(twice.accounts[F.uid("ga.vd")].balance + z.amount, 2)
        res = plan_loan(twice.fork(), self.monthly, self.today)
        self.assertTrue(any("04/2026" in w and "eine davon" in w for w in res.warnings), res.warnings)
        self.assertFalse([w for w in res.warnings if "passen nicht mehr" in w])

    def test_rate_changed_and_yearly_base(self):
        cfg = loan_cfg(from_date="2025-12-01")
        real = self.book(make_ledger({"ga.vd": -1200000.0}, F.ga_transactions(self.today)), cfg, self.today)
        self.assertEqual(self.stale(real, cfg, self.today), [])
        # the rate corrected afterwards: every month of 2026 is noted (the base of the year as before)
        higher = loan_cfg(from_date="2025-12-01", interest=dict(cfg["interest"], rate_list=[{"from_date": "2025-11-20", "percent": 3.5}]))
        note = self.stale(real, higher, self.today)
        self.assertEqual(len(note), 1); self.assertIn("01/2026", note[0]); self.assertIn("10/2026", note[0])
        self.assertEqual(self.stale(self.correct(real, note[0]), higher, self.today), [])
        # your own text for the interest (without base and rate): nothing to compare, nothing noted
        own = loan_cfg(from_date="2025-12-01", booking=dict(cfg["booking"], interest_text="Zinsen {month} · {tag}"))
        mine = self.book(make_ledger({"ga.vd": -1200000.0}, F.ga_transactions(self.today)), own, self.today)
        self.assertEqual(self.stale(mine, dict(own, interest=higher["interest"]), self.today), [])
        # a rate with four places is written as entered, so it can be compared later
        fine = loan_cfg(from_date="2025-12-01", interest=dict(cfg["interest"], rate_list=[{"from_date": "2025-11-20", "percent": 3.1234}]))
        led = self.book(make_ledger({"ga.vd": -1200000.0}, F.ga_transactions(self.today)), fine, self.today)
        self.assertIn("3,1234 % p.a.", next(t.purpose for t in led.txs if "#kontor-zins-2026-01" in t.purpose))
        self.assertTrue(self.stale(led, higher, self.today))

    def test_rate_change_during_the_year_is_named(self):
        import core
        led = make_ledger({"ga.vd": -1200000.0}, [])
        rates = [{"from_date": "2020-03-01", "percent": 2.0}, {"from_date": "2023-06-15", "percent": 2.5}, {"from_date": "2026-07-01", "percent": 4.0},
                 {"from_date": "2027-01-01", "percent": 2.0}]
        found = [f["text"] for f in core.check_config(led, [], {"loans": [loan_cfg(interest=dict(loan_cfg()["interest"], rate_list=rates))]}) if f["severity"] == "warning"]
        # only what plays a part from "Buchen ab" (2026) on
        self.assertEqual([f for f in found if "Jahresbasis" in f], ["Darlehen „Verkäuferdarlehen“: Zinssatz ab 01.07.2026 gilt bei Jahresbasis erst ab 2027 – der Satz vom 1. Januar zählt fürs ganze Jahr."])
        monthly = loan_cfg(interest={"model": "remaining_debt_monthly", "rate_list": rates, "booking_day": "ultimo"})
        self.assertFalse([f for f in core.check_config(led, [], {"loans": [monthly]}) if "Jahresbasis" in f["text"]])
        self.assertTrue(core.check_config(led, [], {"loans": [loan_cfg(interest="kaputt")]}))           # damaged settings: named, not crashed

    def test_a_rate_without_a_readable_day_is_an_error(self):
        """A day not read would count from 1900 -- the later rate booked from the start: an error, never saved quietly. One rate
        alone needs no day."""
        import core
        led = make_ledger({"ga.vd": -1200000.0}, [])
        err = lambda rates: [f["text"] for f in core.check_config(led, [], core.merged_config({"loans": [loan_cfg(interest=dict(loan_cfg()["interest"], rate_list=rates))]}))
                             if f["severity"] == "error" and "Zinssatz" in f["text"]]
        self.assertEqual(err([{"from_date": "", "percent": 3.0}]), [])
        self.assertEqual(err([{"from_date": "2025-01-01", "percent": 3.0}, {"from_date": "2027-01-01", "percent": 5.0}]), [])
        self.assertEqual(len(err([{"from_date": "01.01.2025", "percent": 3.0}, {"from_date": "01.01.2027", "percent": 5.0}])), 2)
        self.assertEqual(len(err([{"from_date": "", "percent": 3.0}, {"from_date": "2027-01-01", "percent": 5.0}])), 1)
        raw = [f for f in core.check_config(led, [], {"loans": [loan_cfg(interest=dict(loan_cfg()["interest"], rate_list=[{"from_date": "2026-02-31", "percent": 3.0}]))]}) if "Zinssatz" in f["text"]]
        self.assertEqual(len(raw), 1)                                                   # (a day that does not exist, as sent)


def _twice(led, tx):
    """The ledger with `tx` a second time (duplicated in MoneyMoney: the same text and mark, a new number)."""
    import dataclasses
    accs = {u: dataclasses.replace(a) for u, a in led.accounts.items()}
    accs[tx.account_uuid].balance = round(accs[tx.account_uuid].balance + tx.amount, 2)
    return Ledger(accs, led.txs + [dataclasses.replace(tx, id=max(t.id for t in led.txs) + 1000)])


class TwiceTests(unittest.TestCase):
    """A booking of Kontor's duplicated in MoneyMoney (its mark twice in an account): a note with the account, the day and the
    amount -- and Kontor goes on as if it were there once (it never deletes; interest twice is noted since 3.16.91)."""
    today = date(2026, 11, 4)

    def test_repayment_twice(self):
        monthly = StaleInterestTests.monthly
        real = StaleInterestTests.book(make_ledger({"ga.vd": -1200000.0}, F.ga_transactions(self.today)), monthly, self.today)
        end = date(2026, 11, 30)
        right = [p.amount for p in plan_loan(real.fork(), monthly, end).proposals if p.kind == "interest"]
        self.assertEqual(len(right), 1)
        tl = next(t for t in real.txs if "#kontor-tx-" in t.purpose and t.booking_date == date(2026, 10, 1))
        res = plan_loan(_twice(real, tl).fork(), monthly, end)
        self.assertEqual(res.warnings, ["Darlehen „Verkäuferdarlehen“: Kontors Buchung vom 01.10.2026 über 6.000,00 € steht doppelt in Verkäuferdarlehen "
                                        "(dieselbe Markierung) – eine davon bitte in MoneyMoney löschen."])
        # November's interest from the debt as if the repayment were there once (not 6,000.00 less), nothing booked for it again
        self.assertEqual([(p.kind, p.amount) for p in res.proposals], [("interest", right[0])])
        # on the base of the year: a repayment of last year twice -- the base as if once
        cfg = loan_cfg(from_date="2025-12-01")
        txs = F.ga_transactions(self.today, extra=[F.tx("ga.kk", date(2025, 12, 10), -6000.0, "Verkäufer", F.ANNUITY_TEXT, "", F.SELLER_IBAN)])
        real = StaleInterestTests.book(make_ledger({"ga.vd": -1200000.0}, txs), cfg, self.today)
        dec = next(t for t in real.txs if "#kontor-tx-" in t.purpose and t.booking_date == date(2025, 12, 10))
        before = plan_loan(real.fork(), cfg, self.today)
        res = plan_loan(_twice(real, dec).fork(), cfg, self.today)
        new = [w for w in res.warnings if w not in before.warnings]
        self.assertEqual(len(new), 1); self.assertIn("vom 10.12.2025 über 6.000,00 € steht doppelt", new[0])
        self.assertTrue(any("Zinsbasis 2026 = 1.194.000,00" in i for i in res.info), res.info)
        self.assertEqual(res.proposals, [])

    def test_interest_twice_counts_once_for_the_debt(self):
        monthly = StaleInterestTests.monthly
        real = StaleInterestTests.book(make_ledger({"ga.vd": -1200000.0}, F.ga_transactions(self.today)), monthly, self.today)
        end = date(2026, 11, 30)
        right = [p.amount for p in plan_loan(real.fork(), monthly, end).proposals if p.kind == "interest"]
        z = next(t for t in real.txs if "#kontor-zins-2026-10" in t.purpose)
        res = plan_loan(_twice(real, z).fork(), monthly, end)
        self.assertEqual(len(res.warnings), 1); self.assertIn("10/2026", res.warnings[0]); self.assertIn("eine davon", res.warnings[0])
        self.assertEqual([p.amount for p in res.proposals if p.kind == "interest"], right)

    def test_mirrored_booking_twice(self):
        cfg = company_cfg(companies=[{"area": "b"}], account_mirrors=[
            {"a": F.uid("priv.bet.gb") + " | Beteiligung an Beta GbR", "b": F.uid("gb.kap.a") + " | Kapitalkonto A", "from_date": "all"}])
        led = booked_ledger([F.tx("gb.kap.a", date(2026, 9, 1), -5000.0, "Ich", "Einlage"), F.tx("gb.kap.a", date(2026, 10, 1), -70.0, "Ich", "Nachschuss")])
        res = plan_all(led, cfg, self.today)
        real = led.without_planned(keep=[p.key for p in res.proposals])
        ok = plan_all(real.fork(), cfg, self.today)
        self.assertEqual((ok.proposals, ok.warnings, ok.preview[0]["mirrored"]), ([], [], 2))
        m = next(t for t in real.txs if "#kontor-gk-" in t.purpose and t.amount == 5000.0)
        res = plan_all(_twice(real, m).fork(), cfg, self.today)
        self.assertEqual(res.warnings, ["Kontenspiegel Beteiligung an Beta GbR: Kontors Buchung vom 01.09.2026 über 5.000,00 € steht doppelt in Beteiligung an Beta GbR "
                                        "(dieselbe Markierung) – eine davon bitte in MoneyMoney löschen."])
        self.assertEqual((res.proposals, res.preview[0]["mirrored"], res.preview[0]["open"]), ([], 2, 0))       # counted once, never mirrored back

    def test_value_adjustment_twice(self):
        cfg = company_cfg()
        led = make_ledger({}, [])
        res = plan_all(led, cfg, self.today)
        real = led.without_planned(keep=[p.key for p in res.proposals])
        self.assertEqual(plan_all(real.fork(), cfg, self.today).proposals, [])
        v = next(t for t in real.txs if "#kontor-wert-" in t.purpose)
        self.assertEqual(v.amount, 130000.0)
        for start, cycle in (("", "daily"), ("all", "daily")):
            cfg["companies"][0].update(retroactive_from=start, cycle=cycle)
            res = plan_all(_twice(real, v).fork(), cfg, self.today)
            self.assertEqual(res.warnings, ["Beteiligung Alpha GbR: Kontors Buchung vom 04.11.2026 über 130.000,00 € steht doppelt in Beteiligung an Alpha GbR "
                                            "(dieselbe Markierung) – eine davon bitte in MoneyMoney löschen."], (start, cycle))
            self.assertEqual(res.proposals, [], (start, cycle))                   # no booking against it: one of the two is to be deleted
            pv = res.preview[0]
            self.assertEqual((pv["ist"], pv["soll"], pv["diff"], pv["open"]), (170000.0, 40000.0, -130000.0, 0))
        # the company's value moves on: booked from the balance as if the adjustment were there once
        cfg["companies"][0].update(retroactive_from="", cycle="daily")
        import dataclasses
        moved = _twice(real, v)
        moved = Ledger({u: dataclasses.replace(a, balance=a.balance + (1000.0 if u == F.uid("ga.kk") else 0.0)) for u, a in moved.accounts.items()},
                       moved.txs + tx_from_export([F.tx("ga.kk", self.today, 1000.0, "Mieter", "Miete")]))
        res = plan_all(moved.fork(), cfg, self.today)
        self.assertEqual([(p.kind, p.amount) for p in res.proposals], [("value", 400.0)]); self.assertEqual(len(res.warnings), 1)


def _replace_tx(led, tx, amount=None):
    """The ledger without `tx` (amount=None: deleted in MoneyMoney) or with its amount changed there."""
    import dataclasses
    accs = {u: dataclasses.replace(a) for u, a in led.accounts.items()}
    txs = []
    for t in led.txs:
        if t is tx:
            accs[t.account_uuid].balance = round(accs[t.account_uuid].balance - t.amount + (amount or 0.0), 2)
            if amount is not None:
                txs.append(dataclasses.replace(t, amount=amount))
            continue
        txs.append(t)
    return Ledger(accs, txs)


class ChainTests(unittest.TestCase):
    """A balance is the sum of the bookings up to that day: what you leave out or change is made up by the next value adjustment
    of that account (the ones after it stay); one deleted or changed in MoneyMoney is corrected on its own day."""
    today = date(2026, 11, 4)

    def setUp(self):
        self.base = make_ledger({"ga.vd": -1200000.0}, F.ga_transactions(self.today))         # the same bookings (ids) each time

    def plan(self, led=None, **kw):
        led = led or self.base.fork()
        cfg = company_cfg(loans=[loan_cfg()])
        cfg["companies"][0].update(retroactive_from="2026-03-01", cycle="monthly")
        return led, cfg, plan_all(led, cfg, self.today, **kw)

    def test_left_out_or_changed_moves_only_the_next(self):
        _, _, res = self.plan()
        w = [p for p in res.proposals if p.kind == "value"]
        self.assertEqual(len(w), 8)
        _, _, held = self.plan(hold={w[1].key})
        h = {p.key: p.amount for p in held.proposals if p.kind == "value"}
        self.assertNotIn(w[1].key, h)
        self.assertAlmostEqual(h[w[2].key], round(w[1].amount + w[2].amount, 2), 2)          # the next one takes up the difference
        for p in [w[0]] + w[3:]:
            self.assertAlmostEqual(h[p.key], p.amount, 2)
        # a value adjustment follows MoneyMoney: its amount is not changed by hand (only its text)
        _, _, ed = self.plan(edits={w[1].key: {"amount": round(w[1].amount + 100, 2), "purpose": "Mein Text"}})
        e = {p.key: p for p in ed.proposals if p.kind == "value"}
        self.assertAlmostEqual(e[w[1].key].amount, w[1].amount, 2); self.assertEqual(e[w[1].key].purpose, "Mein Text · " + w[1].tag)
        # a loan's interest changed by hand: booked with your amount, the value after it follows
        z = next(p for p in res.proposals if p.kind == "interest" and p.booking_date == date(2026, 5, 31))
        _, _, zed = self.plan(edits={z.key: {"amount": -1000.0}})
        zz = {p.key: p.amount for p in zed.proposals}
        self.assertEqual(zz[z.key], -1000.0)
        self.assertAlmostEqual(zz[w[2].key], round(w[2].amount + 0.4 * (-1000.0 - z.amount), 2), delta=0.02)
        # a loan repayment left out: the company is worth less from that day on, the first value adjustment after it follows
        t0 = next(p for p in res.proposals if p.kind == "repayment")
        _, _, lo = self.plan(hold={t0.key})
        v = {p.key: p.amount for p in lo.proposals if p.kind == "value"}
        self.assertAlmostEqual(v[w[0].key], w[0].amount - 0.4 * t0.amount, delta=0.02)
        for p in w[1:]:
            self.assertAlmostEqual(v[p.key], p.amount, delta=0.02)
        self.assertNotIn(t0.key, {p.key for p in lo.proposals})

    def test_deleted_or_changed_is_corrected_on_its_day(self):
        led, cfg, res = self.plan()
        real = led.without_planned(keep=[p.key for p in res.proposals])        # all written: in MoneyMoney now
        self.assertEqual([p for p in plan_all(real.fork(), cfg, self.today).proposals if p.kind == "value"], [])
        w = [p for p in res.proposals if p.kind == "value"]
        tx = next(t for t in real.txs if w[2].tag in (t.purpose or "") and t.account_uuid == w[2].account_uuid)
        # deleted in MoneyMoney: every month end is checked again -- one booking on its day (its mark is free again), nothing
        # after it; older than the last check, so it waits for you
        gone = _replace_tx(real, tx)
        again = [p for p in plan_all(gone.fork(), cfg, self.today, seen=Seen(Seen.top_id(real), self.today)).proposals if p.kind == "value"]
        self.assertEqual([(p.key, p.booking_date, round(p.amount, 2), p.retro) for p in again], [(w[2].key, w[2].booking_date, round(w[2].amount, 2), True)])
        # you booked the value yourself instead: nothing to do
        own = _replace_tx(real, tx)
        own.post(tx.account_uuid, tx.booking_date, tx.amount, "Ich", "Wert selbst gebucht").planned = False
        self.assertEqual([p for p in plan_all(own, cfg, self.today).proposals if p.kind == "value"], [])
        # amount changed in MoneyMoney: the difference back on that day, with the next free mark
        ch = _replace_tx(real, tx, round(tx.amount + 50, 2))
        fix = [p for p in plan_all(ch, cfg, self.today).proposals if p.kind == "value"]
        self.assertEqual([(p.booking_date, round(p.amount, 2), p.tag) for p in fix], [(w[2].booking_date, -50.0, w[2].tag[:-1] + "2")])


class MirrorTests(unittest.TestCase):
    """Counter accounts as a mirror: each booking into the other account with the opposite sign, both ways where both are
    offline accounts, never back; pairs booked by hand count; gone or changed originals are notes."""
    today = date(2026, 11, 4)

    def cfg(self, back="all", source="gb.kap.a"):
        return company_cfg(companies=[{"area": "b", "retroactive_from": back}], account_mirrors=[
            {"a": F.uid("priv.bet.gb") + " | Beteiligung an Beta GbR", "b": F.uid(source) + " | Konto", "from_date": back}])

    def test_both_ways_pairs_and_never_back(self):
        txs = [F.tx("gb.kap.a", date(2026, 9, 1), -5000.0, "Ich", "Einlage"), F.tx("priv.bet.gb", date(2026, 10, 2), 1200.0, "Beta GbR", "Entnahme"),
               F.tx("gb.kap.a", date(2026, 10, 1), 1000.0, "Ich", "Entnahme Okt"), F.tx("priv.bet.gb", date(2026, 10, 1), -1000.0, "Beta GbR", "von Hand"),
               F.tx("gb.kap.a", date(2026, 10, 20), 70.0, "Ich", "Gebühr"), F.tx("priv.bet.gb", date(2026, 10, 21), -70.0, "Beta GbR", "einen Tag später")]
        led = booked_ledger(txs)
        res = plan_all(led, self.cfg(), self.today)
        got = sorted((p.account_uuid, p.booking_date, p.amount) for p in res.proposals)
        self.assertEqual(got, sorted([(F.uid("gb.kap.a"), date(2026, 10, 2), -1200.0), (F.uid("priv.bet.gb"), date(2026, 9, 1), 5000.0),
                                      (F.uid("priv.bet.gb"), date(2026, 10, 20), -70.0), (F.uid("gb.kap.a"), date(2026, 10, 21), 70.0)]))   # a day apart: no pair
        self.assertEqual(sorted(bool(p.note) for p in res.proposals), [False, False, True, True])       # ... but each names the other
        pv = res.preview[0]
        self.assertEqual((pv["direction"], pv["paare"], pv["open"]), ("both", 1, 4))
        # written: nothing again, nothing mirrored back
        real = led.without_planned(keep=[p.key for p in res.proposals])
        again = plan_all(real.fork(), self.cfg(), self.today)
        self.assertEqual(again.proposals, []); self.assertEqual(again.warnings, []); self.assertEqual(again.preview[0]["mirrored"], 5)

    def test_hand_pairs_days_apart(self):
        """Counter-bookings entered by hand at the two ends of a transfer between banks (days apart): no pair -- a wrong one
        would leave a booking out unseen -- but each proposal names the other booking, carries the key of the other half (both
        are turned down at once) and is never booked on its own; up to a month apart, nothing further."""
        txs = [F.tx("priv.bet.gb", date(2026, 9, 29), 3000.0, "Beta GbR", "Einlage von Hand"), F.tx("gb.kap.a", date(2026, 10, 2), -3000.0, "Ich", "Eingang +3 Tage"),
               F.tx("priv.bet.gb", date(2026, 8, 1), 800.0, "Beta GbR", "Einlage"), F.tx("gb.kap.a", date(2026, 9, 20), -800.0, "Ich", "50 Tage später"),
               F.tx("priv.bet.gb", date(2026, 10, 25), 250.0, "Beta GbR", "ohne Gegenstück")]
        led = booked_ledger(txs)
        res = plan_all(led, self.cfg(), self.today)
        by = {(p.account_uuid, p.booking_date, p.amount): p for p in res.proposals}
        a, b = by[(F.uid("gb.kap.a"), date(2026, 9, 29), -3000.0)], by[(F.uid("priv.bet.gb"), date(2026, 10, 2), 3000.0)]
        self.assertIn("02.10.2026", a.note); self.assertIn("29.09.2026", b.note)
        self.assertEqual((a.pair, b.pair), (b.key, a.key))                                    # the two halves know each other
        self.assertFalse(by[(F.uid("gb.kap.a"), date(2026, 8, 1), -800.0)].note)            # more than a month apart: nothing
        self.assertFalse(by[(F.uid("gb.kap.a"), date(2026, 10, 25), -250.0)].note)
        self.assertEqual(res.preview[0]["paare"], 0)
        import core
        rows = {r["key"]: r for r in core.proposal_rows(led, res.proposals)}
        self.assertEqual((rows[a.key]["pair"], bool(rows[a.key]["note"])), (b.key, True))      # the approval list has both

    def test_hand_booking_after_kontors_mirror_and_refused_ones(self):
        """The other end entered by hand after Kontor had mirrored the first (a sync between the two bank days): a note and a
        warning, not booked on its own -- one of the two is too many. A booking whose mirror you turned down pairs with nothing
        (it must not swallow a new one)."""
        cfg = self.cfg()
        orig = F.tx("priv.bet.gb", date(2026, 9, 29), 3000.0, "Beta GbR", "Einlage von Hand")
        first = plan_all(booked_ledger([orig]), cfg, self.today)
        mirrored = F.tx("gb.kap.a", date(2026, 9, 29), -3000.0, "Ich", first.proposals[0].purpose)          # Kontor mirrored: GbR −3000 on 29.09.
        again = plan_all(booked_ledger([orig, mirrored, F.tx("gb.kap.a", date(2026, 10, 2), -3000.0, "Ich", "Eingang von Hand")]), cfg, self.today)
        p = [x for x in again.proposals if x.kind == "mirror"]
        self.assertEqual([(x.account_uuid, x.booking_date, x.amount) for x in p], [(F.uid("priv.bet.gb"), date(2026, 10, 2), 3000.0)])
        self.assertIn("29.09.2026", p[0].note); self.assertTrue(any("zu viel" in w or "too many" in w for w in again.warnings))
        # turned down: the 500 of 21.09. and 01.10. (10 days apart) were not mirrored; a new 500 on 04.10. is mirrored all the same
        old = [F.tx("priv.bet.gb", date(2026, 9, 21), 500.0, "Beta GbR", "alt"), F.tx("gb.kap.a", date(2026, 10, 1), -500.0, "Ich", "alt")]
        refuse = plan_all(booked_ledger(old), cfg, self.today).proposals
        self.assertEqual(len(refuse), 2); self.assertTrue(all(x.note for x in refuse))
        cfg2 = dict(cfg, not_book=[{"key": x.key} for x in refuse])
        res = plan_all(booked_ledger(old + [F.tx("priv.bet.gb", date(2026, 10, 4), 500.0, "Beta GbR", "neu")]), cfg2, self.today, set(x.key for x in refuse))
        self.assertEqual([(x.booking_date, x.amount) for x in res.proposals if x.kind == "mirror"], [(date(2026, 10, 4), -500.0)])
        self.assertFalse(res.proposals[0].note)                  # what you turned down is no counterpart (it would hold the new one back)

    GIRO, KK = "DE02120300000000202051", "DE02701500000000594938"          # Hausbank Giro (yours), Beta's Kontokorrent

    def paid(self, out_day, in_day, amount=4000.0, inward=True):
        """A transfer between your Giro and Beta's Kontokorrent: money out on one day, in on the other (None: not there yet)."""
        src, dst, si, di = ("priv.giro", "gb.kk", self.KK, self.GIRO) if inward else ("gb.kk", "priv.giro", self.GIRO, self.KK)
        out = [F.tx(src, out_day, -amount, "Beta GbR" if inward else "Ich", "Einlage" if inward else "Entnahme", "", si)]
        return out + ([F.tx(dst, in_day, amount, "Ich" if inward else "Beta GbR", "Einlage" if inward else "Entnahme", "", di)] if in_day else [])

    def test_a_payment_is_mirrored_on_the_day_its_money_came_in(self):
        """A booking that stands for a bank payment between the two areas (your stake booked against the transfer from your
        Giro to the company's account) is mirrored on the day the money came into the other side's account -- over a month end
        too: paid on 30.09., in the company on 02.10. Either way round, also a withdrawal; a payment the company's account did not
        receive from yours (no IBAN naming it) and a booking without a payment behind it: on its own day, as before."""
        mirrored = lambda res: [(p.account_uuid, p.booking_date, p.amount, p.retro) for p in res.proposals if p.kind == "mirror"]
        mine = F.tx("priv.bet.gb", date(2026, 9, 30), 4000.0, "Beta GbR", "Einlage von Hand")
        res = plan_all(booked_ledger(self.paid(date(2026, 9, 30), date(2026, 10, 2)) + [mine]), self.cfg(), self.today)
        self.assertEqual(mirrored(res), [(F.uid("gb.kap.a"), date(2026, 10, 2), -4000.0, False)])
        self.assertEqual(res.warnings, [])
        # booked by hand in the company (on the day it came in): into your stake on the day it left your Giro
        theirs = F.tx("gb.kap.a", date(2026, 10, 2), -4000.0, "Ich", "Einlage von Hand")
        res = plan_all(booked_ledger(self.paid(date(2026, 9, 30), date(2026, 10, 2)) + [theirs]), self.cfg(), self.today)
        self.assertEqual(mirrored(res), [(F.uid("priv.bet.gb"), date(2026, 9, 30), 4000.0, False)])
        # a withdrawal: out of the company on 30.10., on your Giro on 03.11.; booked against the capital account on its day
        back = F.tx("gb.kap.a", date(2026, 10, 30), 1500.0, "Ich", "Entnahme von Hand")
        res = plan_all(booked_ledger(self.paid(date(2026, 10, 30), date(2026, 11, 3), 1500.0, inward=False) + [back]), self.cfg(), self.today)
        self.assertEqual(mirrored(res), [(F.uid("priv.bet.gb"), date(2026, 11, 3), -1500.0, False)])
        # the credit from elsewhere (no IBAN naming the other account) or no payment behind the booking: its own day
        foreign = [F.tx("priv.giro", date(2026, 9, 30), -4000.0, "Beta GbR", "Einlage", "", F.SELLER_IBAN),
                   F.tx("gb.kk", date(2026, 10, 2), 4000.0, "Ich", "Einlage", "", F.SELLER_IBAN)]
        for txs in (foreign, []):
            res = plan_all(booked_ledger(txs + [mine]), self.cfg(), self.today)
            self.assertEqual(mirrored(res), [(F.uid("gb.kap.a"), date(2026, 9, 30), -4000.0, False)])
            self.assertEqual(res.warnings, [])
        # booked: nothing again, no note -- also a booking mirrored on the original's day before (as Kontor did up to now);
        # moved to any other day: a note to adjust it
        for day, note in ((date(2026, 10, 2), False), (date(2026, 9, 30), False), (date(2026, 10, 5), True)):
            p = plan_all(booked_ledger(self.paid(date(2026, 9, 30), date(2026, 10, 2)) + [mine]), self.cfg(), self.today).proposals[0]
            done = F.tx("gb.kap.a", day, p.amount, p.payee, p.purpose)
            again = plan_all(booked_ledger(self.paid(date(2026, 9, 30), date(2026, 10, 2)) + [mine, done]), self.cfg(), self.today)
            self.assertEqual(again.proposals, [], day)
            self.assertEqual(any("passt nicht mehr" in w for w in again.warnings), note, (day, again.warnings))

    def test_a_payment_waits_for_its_credit(self):
        """Paid, but not yet in the other account: nothing is mirrored -- the money is on its way and in neither company -- and
        the waiting is a note, up to five days after the payment (over Easter it takes that long); then on the original's day,
        as before. Booking fully automatically, it is booked as soon as its credit is new, though the original is older."""
        mine = F.tx("priv.bet.gb", date(2026, 9, 30), 4000.0, "Beta GbR", "Einlage von Hand")
        led = lambda credit: booked_ledger(self.paid(date(2026, 9, 30), date(2026, 10, 2) if credit else None) + [mine])
        for today in (date(2026, 9, 30), date(2026, 10, 3), date(2026, 10, 5)):
            res = plan_all(led(False), self.cfg(), today)
            self.assertEqual([p for p in res.proposals if p.kind == "mirror"], [], today)
            self.assertEqual(len([w for w in res.waits if "wartet, bis klar ist, zu welcher Überweisung" in w]), 1, (today, res.waits))
            self.assertIn("05.10.2026", res.waits[0]); self.assertEqual(res.preview[0]["waiting"], 1)
            self.assertEqual(res.warnings, [], today)          # only waiting: nothing to do, no dot beside Auto bookings
        res = plan_all(led(False), self.cfg(), date(2026, 10, 6))
        self.assertEqual([(p.booking_date, p.amount) for p in res.proposals if p.kind == "mirror"], [(date(2026, 9, 30), -4000.0)])
        self.assertEqual(res.warnings, [])
        # fully automatically: the original was there at the last check, its credit came in since -> new, booked on its day
        first = self.paid(date(2026, 9, 30), None) + [mine]
        credit = F.tx("gb.kk", date(2026, 10, 2), 4000.0, "Ich", "Einlage", "", self.GIRO)          # came last: the highest number
        before = Seen(max(t["id"] for t in first), date(2026, 10, 1))
        res = plan_all(booked_ledger(first + [credit]), self.cfg(), date(2026, 10, 3), seen=before, auto=True)
        self.assertEqual([(p.booking_date, p.retro) for p in res.proposals if p.kind == "mirror"], [(date(2026, 10, 2), False)])
        # ... both there at the last check: older, it waits for you
        res = plan_all(booked_ledger(first + [credit]), self.cfg(), date(2026, 10, 3), seen=Seen(credit["id"], date(2026, 10, 2)))
        self.assertEqual([(p.booking_date, p.retro) for p in res.proposals if p.kind == "mirror"], [(date(2026, 10, 2), True)])
        # ... unless it waited at that check (kept with the mark: what came since may have made its wait shorter) -- booked on
        # its own; the mark as kept, an older one without what waited (none), one unreadable (none: older, left to you)
        mkey = bkey(F.uid("gb.kap.a"), MIRROR_TAG + str(mine["id"]))         # (its mirrored booking: this mirror's -- not another's)
        res = plan_all(booked_ledger(first + [credit]), self.cfg(), date(2026, 10, 3), seen=Seen(credit["id"], date(2026, 10, 2), [mkey]), auto=True)
        self.assertEqual([(p.booking_date, p.retro) for p in res.proposals if p.kind == "mirror"], [(date(2026, 10, 2), False)])
        led, d = booked_ledger(first), date(2026, 10, 3)
        res = plan_all(booked_ledger(first + [credit]), self.cfg(), date(2026, 10, 3), seen=Seen(credit["id"], date(2026, 10, 2), [mkey + "x"]), auto=True)
        self.assertEqual([p for p in res.proposals if p.kind == "mirror"], [])                 # (another's waiting: not this one's)
        self.assertEqual(Seen.from_state(Seen(7, date(2026, 10, 2), ["b|#kontor-gk-5", "a|#kontor-gk-3"]).dump(), led, d).waited, {"a|#kontor-gk-3", "b|#kontor-gk-5"})
        self.assertEqual(Seen(7, date(2026, 10, 2), ["b", "a"]).dump(), {"id": 7, "tag": "2026-10-02", "waited": ["a", "b"]})
        for raw in ({"id": 7, "tag": "2026-10-02"}, {"id": 7, "tag": "2026-10-02", "waited": "57"}, {"id": 7, "tag": "2026-10-02", "waited": 5},
                    {"id": 7, "tag": "2026-10-02", "waited": [5, 7]}, {"id": 7, "tag": "2026-10-02", "waited": {"a": 1}}):
            mark = Seen.from_state(raw, led, d)
            self.assertEqual((mark.max_id, mark.day, mark.waited), (7, date(2026, 10, 2), frozenset()), raw)
        # waiting now: kept with the mark of this check
        self.assertEqual(plan_all(led, self.cfg(), date(2026, 10, 1), seen=before, auto=True).waited, [mkey])

    def test_both_ends_of_a_transfer_booked_by_hand_are_a_pair(self):
        """Booked by hand on both sides, each on the day its bank account moved (yours on 30.09., the company's on 02.10.): the
        two ends of one transfer -- a pair, nothing proposed, nothing to check. Without the transfer behind them (or with one of
        another amount) the two stay what they were: proposals that name each other."""
        hand = [F.tx("priv.bet.gb", date(2026, 9, 30), 4000.0, "Beta GbR", "Einlage von Hand"), F.tx("gb.kap.a", date(2026, 10, 2), -4000.0, "Ich", "Eingang von Hand")]
        res = plan_all(booked_ledger(self.paid(date(2026, 9, 30), date(2026, 10, 2)) + hand), self.cfg(), self.today)
        self.assertEqual(res.proposals, []); self.assertEqual(res.warnings, [])
        self.assertEqual((res.preview[0]["paare"], res.preview[0]["mirrored"]), (1, 1))
        for txs in ([], self.paid(date(2026, 9, 30), date(2026, 10, 2), 3999.0)):
            res = plan_all(booked_ledger(txs + hand), self.cfg(), self.today)
            self.assertEqual(len(res.proposals), 2); self.assertTrue(all(p.note for p in res.proposals))
        # two such transfers of one amount a week apart, each booked on both sides: each end with its own
        hand2 = [F.tx("priv.bet.gb", date(2026, 10, 7), 4000.0, "Beta GbR", "zweite"), F.tx("gb.kap.a", date(2026, 10, 8), -4000.0, "Ich", "zweite")]
        res = plan_all(booked_ledger(self.paid(date(2026, 9, 30), date(2026, 10, 2)) + self.paid(date(2026, 10, 7), date(2026, 10, 8)) + hand + hand2),
                       self.cfg(), self.today)
        self.assertEqual(res.proposals, []); self.assertEqual(res.preview[0]["paare"], 2)

    def test_what_waits_with_a_payment(self):
        """Found by the review: (1) a booking by hand on the other side that may be the counterpart of a waiting one waits with it
        -- turned down alone while the other waited, the other was booked later, the amount twice; once the credit is there,
        the two are the ends of the transfer: a pair. (2) Its waiting over without a credit, booking fully automatically books it
        at once on the original's day (the check before was in the waiting time) -- also a mirror without "Buchen ab". (3) A debit
        still pending in MoneyMoney waits too. (8) The note says what it waits for and what follows -- also where the credit is
        there and the debit missing."""
        mine = F.tx("priv.bet.gb", date(2026, 9, 30), 4000.0, "Beta GbR", "Einlage von Hand")
        theirs = F.tx("gb.kap.a", date(2026, 10, 1), -4000.0, "Ich", "von Hand, vor dem Eingang")
        res = plan_all(booked_ledger(self.paid(date(2026, 9, 30), None) + [mine, theirs]), self.cfg(), date(2026, 10, 1))
        self.assertEqual(res.proposals, []); self.assertEqual(res.preview[0]["waiting"], 2)
        self.assertIn("wartet mit der Buchung vom 30.09.2026 auf deren Überweisung, längstens bis 05.10.2026", " ".join(res.waits))
        self.assertEqual(res.warnings, [])
        # ... only the counterpart (each the other's nearest): another booking of that amount further away is proposed to check
        far = F.tx("gb.kap.a", date(2026, 9, 15), -4000.0, "Ich", "etwas anderes")
        for back in ("all", ""):
            res = plan_all(booked_ledger(self.paid(date(2026, 9, 30), None) + [mine, theirs, far]), self.cfg(back), date(2026, 10, 1))
            self.assertEqual([(p.booking_date, bool(p.note)) for p in res.proposals if p.kind == "mirror"], [(date(2026, 9, 15), True)], back)
        res = plan_all(booked_ledger(self.paid(date(2026, 9, 30), date(2026, 10, 2)) + [mine, theirs]), self.cfg(), date(2026, 10, 2))
        self.assertEqual(res.proposals, []); self.assertEqual(res.preview[0]["paare"], 1)
        # ... also where the one that waits lies before "Buchen ab" (not mirrored itself): once the credit is there, the two are
        # a pair -- mirrored meanwhile, the amount would be there twice; with no credit by the end of the waiting, proposed to
        # check (night of 3.18.97) -- on the day the money left your Giro (counted as arrived)
        late = self.cfg("2026-10-01")
        res = plan_all(booked_ledger(self.paid(date(2026, 9, 30), None) + [mine, theirs]), late, date(2026, 10, 1))
        self.assertEqual((res.proposals, res.preview[0]["waiting"]), ([], 1))
        self.assertIn("wartet mit der Buchung vom 30.09.2026 auf deren Überweisung, längstens bis 05.10.2026", " ".join(res.waits))
        res = plan_all(booked_ledger(self.paid(date(2026, 9, 30), date(2026, 10, 2)) + [mine, theirs]), late, date(2026, 10, 2))
        self.assertEqual((res.proposals, res.preview[0]["paare"]), ([], 1))
        res = plan_all(booked_ledger(self.paid(date(2026, 9, 30), None) + [mine, theirs]), late, date(2026, 10, 6))
        self.assertEqual([(p.account_uuid, p.booking_date, p.amount, bool(p.note)) for p in res.proposals], [(F.uid("priv.bet.gb"), date(2026, 9, 30), 4000.0, True)])
        # ... not where the booking by hand is on a bank account (a mirror into one side only): it is never one end of such a
        # pair -- waiting would only put it off (proposed at once, its counterpart named)
        bank = self.cfg("all", source="gb.kk")
        other = F.tx("gb.kk", date(2026, 10, 1), -4000.0, "Ich", "etwas")
        res = plan_all(booked_ledger(self.paid(date(2026, 9, 30), None) + [mine, other]), bank, date(2026, 10, 1))
        self.assertEqual([(p.account_uuid, p.booking_date, p.amount, bool(p.note)) for p in res.proposals], [(F.uid("priv.bet.gb"), date(2026, 10, 1), 4000.0, True)])
        self.assertEqual(res.preview[0]["waiting"], 0)
        # (2) the last check on 05.10. (still waiting), now 06.10.: new -- booked fully automatically, as before at once
        for back in ("all", ""):
            ledger = booked_ledger(self.paid(date(2026, 9, 30), None) + [mine])
            top = max(t.id for t in ledger.txs)
            res = plan_all(ledger, self.cfg(back), date(2026, 10, 6), seen=Seen(top, date(2026, 10, 5)), auto=True)
            self.assertEqual([(p.booking_date, p.retro) for p in res.proposals if p.kind == "mirror"], [(date(2026, 9, 30), False)], back)
            # the check before was after it: it waits for you (an older one, as every older booking)
            res = plan_all(booked_ledger(self.paid(date(2026, 9, 30), None) + [mine]), self.cfg(), date(2026, 10, 8), seen=Seen(top, date(2026, 10, 7)))
            self.assertEqual([(p.booking_date, p.retro) for p in res.proposals if p.kind == "mirror"], [(date(2026, 9, 30), True)])
        # (3) the debit still pending (vorgemerkt) in MoneyMoney
        pend = [F.tx("priv.giro", date(2026, 9, 30), -4000.0, "Beta GbR", "Einlage", "", self.KK, booked=False)]
        res = plan_all(booked_ledger(pend + [mine]), self.cfg(), date(2026, 10, 1))
        self.assertEqual(res.proposals, []); self.assertEqual(res.preview[0]["waiting"], 1)
        # (8) the credit in the company there, booked against the capital account, your debit missing: it waits as well
        credit = [F.tx("gb.kk", date(2026, 10, 2), 4000.0, "Ich", "Einlage", "", self.GIRO)]
        res = plan_all(booked_ledger(credit + [F.tx("gb.kap.a", date(2026, 10, 2), -4000.0, "Ich", "von Hand")]), self.cfg(), date(2026, 10, 3))
        self.assertEqual(res.proposals, [])
        # (the text: not "until the transfer is on the other bank account" -- also where the credit is there and the payment
        # missing, or another one's end may decide; after that day, what the bank data give -- the original's day or a question)
        self.assertTrue(res.waits[0].endswith("längstens bis 07.10.2026 – dann mit dem Tag, den die Bankdaten ergeben, oder als Rückfrage."), res.waits)
        self.assertIn("wartet, bis klar ist, zu welcher Überweisung sie gehört", res.waits[0])

    def test_which_transfer_is_whose(self):
        """Found by the review: (5) two payments of one amount, the first arriving after four days, the second after three: each
        with its own credit (paired as the balance sheet pairs transfers, not simply the closest first). (6) A booking mirrored
        long ago (a contribution in kind, no payment behind it) does not take a later transfer from the booking it belongs to.
        (7) A mirror within one area: a transfer between your own accounts is no payment between areas -- as before."""
        two = self.paid(date(2026, 9, 25), date(2026, 9, 29)) + self.paid(date(2026, 9, 29), date(2026, 10, 2))
        hand = [F.tx("priv.bet.gb", date(2026, 9, 25), 4000.0, "Beta GbR", "erste"), F.tx("priv.bet.gb", date(2026, 9, 29), 4000.0, "Beta GbR", "zweite")]
        res = plan_all(booked_ledger(two + hand), self.cfg(), self.today)
        self.assertEqual(sorted(p.booking_date for p in res.proposals if p.kind == "mirror"), [date(2026, 9, 29), date(2026, 10, 2)])
        # ... with only the first credit there (01.10.): it is the first payment's -- the second waits for its own
        res = plan_all(booked_ledger(two[:3] + hand), self.cfg(), date(2026, 10, 1))
        self.assertEqual([(p.booking_date, p.amount) for p in res.proposals if p.kind == "mirror"], [(date(2026, 9, 29), -4000.0)])
        self.assertEqual(res.preview[0]["waiting"], 1)
        # (6) the old one mirrored on its day; the new one, on 03.10., belongs to the transfer of 29.09./02.10.
        old = F.tx("priv.bet.gb", date(2026, 9, 25), 4000.0, "Beta GbR", "Sacheinlage")
        first = plan_all(booked_ledger([old]), self.cfg(), self.today).proposals[0]
        done = F.tx("gb.kap.a", first.booking_date, first.amount, first.payee, first.purpose)
        new = F.tx("priv.bet.gb", date(2026, 10, 3), 4000.0, "Beta GbR", "Einlage")
        res = plan_all(booked_ledger([old, done, new] + self.paid(date(2026, 9, 29), date(2026, 10, 2))), self.cfg(), self.today)
        self.assertEqual([(p.booking_date, p.amount) for p in res.proposals if p.kind == "mirror"], [(date(2026, 10, 2), -4000.0)])
        self.assertEqual(res.warnings, [])
        # (7) your stake and your property mirrored (both private), Giro -> Broker in between: on the original's day, no waiting
        cfg = company_cfg(account_mirrors=[{"a": F.uid("priv.bet.gb") + " | B", "b": F.uid("priv.immo") + " | I", "from_date": "all"}])
        broker = "DE02100500000054540402"
        for credit in (True, False):
            txs = [F.tx("priv.giro", date(2026, 9, 30), -4000.0, "Ich", "Umbuchung", "", broker), F.tx("priv.bet.gb", date(2026, 9, 30), 4000.0, "x", "y")]
            txs += [F.tx("priv.tr", date(2026, 10, 2), 4000.0, "Ich", "Umbuchung", "", self.GIRO)] if credit else []
            res = plan_all(booked_ledger(txs), cfg, date(2026, 10, 1))
            self.assertEqual([(p.booking_date, p.amount) for p in res.proposals if p.kind == "mirror"], [(date(2026, 9, 30), -4000.0)], credit)
            self.assertEqual(res.warnings, [], credit)

    def test_a_credit_naming_the_payer_is_the_payments_own(self):
        """A payment from your Giro to Beta's account, its credit there (naming your Giro) five days later -- and two days later
        a credit of the same amount from someone else, without IBAN: the payment's own credit is the one naming it, the stake
        mirrored on its day (night of 3.18.146: the stranger's took it). With only the stranger's there: that one, as before."""
        mine = F.tx("priv.bet.gb", date(2026, 9, 25), 4000.0, "Beta GbR", "Einlage von Hand")
        stranger = F.tx("gb.kk", date(2026, 9, 27), 4000.0, "Fremde GmbH", "Rechnung 17")
        own = self.paid(date(2026, 9, 25), date(2026, 9, 30))
        res = plan_all(booked_ledger(own + [stranger, mine]), self.cfg(), self.today)
        self.assertEqual([(p.booking_date, p.amount) for p in res.proposals if p.kind == "mirror"], [(date(2026, 9, 30), -4000.0)])
        res = plan_all(booked_ledger(own[:1] + [stranger, mine]), self.cfg(), self.today)
        self.assertEqual([(p.booking_date, p.amount) for p in res.proposals if p.kind == "mirror"], [(date(2026, 9, 27), -4000.0)])

    def test_what_a_plan_books_holds_the_rest_to_it(self):
        """Night of 3.18.178: four contributions from your broker account to Beta's (naming it), its credits there saying
        nothing of whose (one naming the broker account before them, one from a stranger's bank, one without IBAN): the first
        three stakes on them in some order -- booked on their own where only which is whose differs, and the one whose day
        that fixes in the same plan (as once mirrored -- not a run later, waiting meanwhile); the fourth waits for its credit,
        which never comes: then on its own day."""
        txs = [F.tx("gb.kk", date(2026, 9, 22), 1500.0, "Ich", "Einlage", "", "DE02100500000054540402")]          # names your broker account
        for d in (date(2026, 9, 24), date(2026, 9, 26), date(2026, 10, 2), date(2026, 10, 4)):
            txs += [F.tx("priv.tr", d, -1500.0, "Beta GbR", "Einlage", "", self.KK), F.tx("priv.bet.gb", d, 1500.0, "Beta GbR", "Einlage %d.%d." % (d.day, d.month))]
        txs += [F.tx("gb.kk", date(2026, 9, 30), 1500.0, "Ich", "Einlage", "", F.SELLER_IBAN), F.tx("gb.kk", date(2026, 10, 1), 1500.0, "Ich", "Einlage")]
        mirrored = lambda res: sorted((p.purpose.split(" · ")[0], p.booking_date, p.note) for p in res.proposals if p.kind == "mirror")
        res = plan_all(booked_ledger(txs), self.cfg(), date(2026, 10, 8))
        self.assertEqual(mirrored(res), [("Einlage 2.10.", date(2026, 10, 1), ""), ("Einlage 24.9.", date(2026, 9, 22), ""), ("Einlage 26.9.", date(2026, 9, 30), "")])
        self.assertEqual(res.preview[0]["waiting"], 1)
        with mock.patch("rules.MIRROR_ROUNDS", 1):          # (planned once, as before: the third waited a run longer)
            self.assertEqual(plan_all(booked_ledger(txs), self.cfg(), date(2026, 10, 8)).preview[0]["waiting"], 2)
        res = plan_all(booked_ledger(txs), self.cfg(), date(2026, 10, 10))
        self.assertEqual(mirrored(res)[-1], ("Einlage 4.10.", date(2026, 10, 4), ""))
        self.assertEqual(res.preview[0]["waiting"], 0)

    def test_a_day_is_certain_only_if_it_holds_should_nothing_more_come(self):
        """Night of 3.18.178: a payment from your Giro naming Beta's account, a stranger's credit there two days before it, and
        four days after it a credit naming your broker account (the bank named another account of yours) -- beside a payment
        without IBAN and a credit without one. While the broker's own payment may still come, the credit naming it is that
        one's in every world, the stranger's the Giro's -- but should it never come, the credit may be the Giro's (October,
        not September): not certain. It waits (it was booked on the stranger's credit in September), then asks with every day."""
        txs = [F.tx("gb.kk", date(2026, 9, 26), 1500.0, "Fremde GmbH", "Rechnung"),
               F.tx("priv.giro", date(2026, 9, 28), -1500.0, "Beta GbR", "Einlage", "", self.KK), F.tx("priv.bet.gb", date(2026, 9, 28), 1500.0, "Beta GbR", "Einlage eins"),
               F.tx("priv.giro", date(2026, 9, 29), -1500.0, "Beta GbR", "Einlage"), F.tx("priv.bet.gb", date(2026, 10, 1), 1500.0, "Beta GbR", "Einlage zwei"),
               F.tx("gb.kk", date(2026, 10, 2), 1500.0, "Ich", "Einlage", "", "DE02100500000054540402"), F.tx("gb.kk", date(2026, 10, 4), 1500.0, "Ich", "Einlage")]
        for day in (date(2026, 10, 4), date(2026, 10, 8)):
            res = plan_all(booked_ledger(txs), self.cfg(), day)
            self.assertEqual([p.booking_date for p in res.proposals if p.kind == "mirror"], [], day)
            self.assertEqual(res.preview[0]["waiting"], 2, day)
        res = plan_all(booked_ledger(txs), self.cfg(), date(2026, 10, 10))
        self.assertEqual({p.purpose.split(" · ")[0]: p.days for p in res.proposals if p.kind == "mirror"},
                         {"Einlage eins": ["2026-09-26", "2026-10-02"], "Einlage zwei": ["2026-10-01", "2026-10-02", "2026-10-04"]})

    def test_a_pair_naming_each_other_takes_nothing_the_order_gave(self):
        """Found by the review of the night's fix: payments of one amount keep their order, the oldest open first -- (1) a credit
        naming your Giro takes no payment whose only credit (one without IBAN) came the same day from a later payment, which then
        stands alone (the stake paid in September mirrored in October); (2) two payments over a year's end, the first credit
        without IBAN: each to its own in order, not crossed. (3) Across accounts: a withdrawal from Beta's account naming your
        broker account, its credit there naming Beta's (both ends name each other) four days on -- an unrelated credit of the
        amount in your Giro, naming Beta's, two days on, does not take it."""
        mirrored = lambda res: sorted((p.booking_date, p.purpose.split(" · ")[0]) for p in res.proposals if p.kind == "mirror")
        txs = [F.tx("priv.giro", date(2026, 9, 30), -4000.0, "Beta GbR", "Einlage", "", self.KK), F.tx("gb.kk", date(2026, 9, 30), 4000.0, "Ich", "Einlage"),
               F.tx("priv.giro", date(2026, 10, 3), -4000.0, "Beta GbR", "Einlage"), F.tx("gb.kk", date(2026, 10, 4), 4000.0, "Ich", "Einlage", "", self.GIRO),
               F.tx("priv.bet.gb", date(2026, 9, 30), 4000.0, "Beta GbR", "Einlage eins"), F.tx("priv.bet.gb", date(2026, 10, 3), 4000.0, "Beta GbR", "Einlage zwei")]
        self.assertEqual(mirrored(plan_all(booked_ledger(txs), self.cfg(), self.today)), [(date(2026, 9, 30), "Einlage eins"), (date(2026, 10, 4), "Einlage zwei")])
        txs = [F.tx("priv.giro", date(2026, 12, 29), -4000.0, "Beta GbR", "Einlage", "", self.KK), F.tx("gb.kk", date(2026, 12, 30), 4000.0, "Fremde GmbH", "Rechnung"),
               F.tx("priv.giro", date(2026, 12, 31), -4000.0, "Beta GbR", "Einlage", "", self.KK), F.tx("gb.kk", date(2027, 1, 2), 4000.0, "Ich", "Einlage", "", self.GIRO),
               F.tx("priv.bet.gb", date(2026, 12, 29), 4000.0, "Beta GbR", "Einlage eins"), F.tx("priv.bet.gb", date(2026, 12, 31), 4000.0, "Beta GbR", "Einlage zwei")]
        self.assertEqual(mirrored(plan_all(booked_ledger(txs), self.cfg(), date(2027, 1, 20))), [(date(2026, 12, 30), "Einlage eins"), (date(2027, 1, 2), "Einlage zwei")])
        broker = "DE02100500000054540402"
        for other in (True, False):
            txs = [F.tx("gb.kk", date(2026, 10, 26), -1500.0, "Ich", "Entnahme", "", broker), F.tx("priv.tr", date(2026, 10, 30), 1500.0, "Beta GbR", "Entnahme", "", self.KK),
                   F.tx("gb.kap.a", date(2026, 10, 26), 1500.0, "Ich", "Entnahme von Hand")]
            txs += [F.tx("priv.giro", date(2026, 10, 28), 1500.0, "Beta GbR", "Erstattung", "", self.KK)] if other else []
            res = plan_all(booked_ledger(txs), self.cfg(), self.today)
            self.assertEqual(mirrored(res), [(date(2026, 10, 30), "Entnahme von Hand")], other)
            self.assertEqual(res.warnings, [], other)

    def test_a_credit_is_one_payments_only_across_accounts(self):
        """Found by the review of the night's fix: payments of one amount into Beta's account from two of your accounts, each
        naming it -- (1) one credit there, naming your Giro: the Giro's payment's alone; the broker's money is still on its way,
        its stake waits (not mirrored twice on that one credit). (2) A chain: the broker's own credit (naming it) the day after,
        a stranger's without IBAN, then the Giro's own: each payment its own credit."""
        mirrored = lambda res: sorted((p.booking_date, p.purpose.split(" · ")[0]) for p in res.proposals if p.kind == "mirror")
        broker = "DE02100500000054540402"
        paid = [F.tx("priv.giro", date(2026, 9, 28), -4000.0, "Beta GbR", "Einlage", "", self.KK), F.tx("priv.tr", date(2026, 9, 29), -4000.0, "Beta GbR", "Einlage", "", self.KK),
                F.tx("priv.bet.gb", date(2026, 9, 28), 4000.0, "Beta GbR", "Einlage Giro"), F.tx("priv.bet.gb", date(2026, 9, 29), 4000.0, "Beta GbR", "Einlage Broker")]
        res = plan_all(booked_ledger(paid + [F.tx("gb.kk", date(2026, 9, 30), 4000.0, "Ich", "Einlage", "", self.GIRO)]), self.cfg(), date(2026, 10, 1))
        self.assertEqual(mirrored(res), [(date(2026, 9, 30), "Einlage Giro")])
        txs = paid + [F.tx("gb.kk", date(2026, 9, 30), 4000.0, "Ich", "Einlage", "", broker), F.tx("gb.kk", date(2026, 10, 1), 4000.0, "Fremde GmbH", "Rechnung"),
                      F.tx("gb.kk", date(2026, 10, 3), 4000.0, "Ich", "Einlage", "", self.GIRO)]
        res = plan_all(booked_ledger(txs), self.cfg(), date(2027, 1, 20))
        self.assertEqual(mirrored(res), [(date(2026, 9, 30), "Einlage Broker"), (date(2026, 10, 3), "Einlage Giro")])
        # (3) without the Giro's own: the stranger's for it, the next month -- the credit naming one of the two that one's (the
        # two pairs of the order exchanged, if it gave them the other way round)
        for name, iban_ in (("Einlage Broker", broker), ("Einlage Giro", self.GIRO)):
            res = plan_all(booked_ledger(paid + [F.tx("gb.kk", date(2026, 9, 30), 4000.0, "Ich", "Einlage", "", iban_), txs[-2]]), self.cfg(), date(2027, 1, 20))
            got = mirrored(res)
            self.assertEqual(got[0], (date(2026, 9, 30), name), got)
            self.assertEqual(len(got), 2, got)
            self.assertEqual(got[1][0], date(2026, 10, 1), got)
        # (4) a credit naming your Giro is never the broker's payment's, though its own is a stranger's then; (5) two payments, two
        # credits without IBAN: each payment one, whatever order the accounts come in; (6) a broker payment without any credit
        # on its own day, the next one with the credit left; (7) two payments from one account, the first's credit without IBAN,
        # a stranger's in between, then one naming the account: the first's credit stays its own (not crossed into October)
        stake = lambda d, text: F.tx("priv.bet.gb", d, 4000.0, "Beta GbR", text)
        pay = lambda acc, d: F.tx(acc, d, -4000.0, "Beta GbR", "Einlage", "", self.KK)
        came = lambda d, iban_="", name="Ich": F.tx("gb.kk", d, 4000.0, name, "Einlage", "", iban_)
        for txs, want in (
                ([pay("priv.giro", date(2026, 9, 28)), came(date(2026, 9, 24), name="Fremde GmbH"), came(date(2026, 10, 2), self.GIRO), pay("priv.tr", date(2026, 10, 1)),
                  pay("priv.tr", date(2026, 9, 20)), came(date(2026, 10, 5)), stake(date(2026, 9, 28), "Einlage Giro"), stake(date(2026, 9, 20), "Einlage Broker 1"),
                  stake(date(2026, 10, 1), "Einlage Broker 2")],
                 [(date(2026, 9, 24), "Einlage Broker 1"), (date(2026, 10, 2), "Einlage Giro"), (date(2026, 10, 5), "Einlage Broker 2")]),
                ([pay("priv.tr", date(2026, 9, 24)), pay("priv.giro", date(2026, 9, 28)), came(date(2026, 9, 29)), came(date(2026, 10, 3)),
                  stake(date(2026, 9, 24), "Einlage Broker"), stake(date(2026, 9, 28), "Einlage Giro")],
                 [(date(2026, 9, 29), "Einlage Broker"), (date(2026, 10, 3), "Einlage Giro")]),
                ([pay("priv.tr", date(2026, 9, 26)), pay("priv.giro", date(2026, 9, 27)), pay("priv.tr", date(2026, 9, 29)), came(date(2026, 10, 1), self.GIRO),
                  came(date(2026, 10, 2)), stake(date(2026, 9, 26), "Einlage Broker 1"), stake(date(2026, 9, 27), "Einlage Giro"), stake(date(2026, 9, 29), "Einlage Broker 2")],
                 [(date(2026, 9, 26), "Einlage Broker 1"), (date(2026, 10, 1), "Einlage Giro"), (date(2026, 10, 2), "Einlage Broker 2")]),
                ([pay("priv.tr", date(2026, 9, 29)), pay("priv.tr", date(2026, 9, 30)), came(date(2026, 9, 29)), came(date(2026, 9, 30), name="Fremde GmbH"),
                  came(date(2026, 10, 1), broker), stake(date(2026, 9, 29), "Einlage 1"), stake(date(2026, 9, 30), "Einlage 2")],
                 [(date(2026, 9, 29), "Einlage 1"), (date(2026, 10, 1), "Einlage 2")])):
            res = plan_all(booked_ledger(txs), self.cfg(), date(2027, 1, 20))
            self.assertEqual(mirrored(res), want)
            self.assertEqual(mirrored(plan_all(booked_ledger(txs[::-1]), self.cfg(), date(2027, 1, 20))), want)
        # (8) paid from a sub-account (in MoneyMoney without IBAN, or its own), the company's bank shows your Giro's IBAN, the
        # Giro paid nothing of that amount then: still that payment's credit -- the stake on the day it came
        txs = [pay("priv.tr", date(2026, 9, 29)), came(date(2026, 10, 2), self.GIRO), stake(date(2026, 9, 29), "Einlage")]
        for sub in (None, broker):
            acc = F.accounts_raw({})
            for a in acc:
                if a["uuid"] == F.uid("priv.tr"):
                    a["iban"] = sub
            res = plan_all(Ledger(accounts_from_export(acc), tx_from_export(txs)), self.cfg(), date(2027, 1, 20))
            self.assertEqual(mirrored(res), [(date(2026, 10, 2), "Einlage")], sub)
        # ... the Giro paid that amount the day before (a stake of its own): the credit is the Giro's, the sub-account's stake on
        # its own day
        res = plan_all(booked_ledger(txs + [pay("priv.giro", date(2026, 10, 1)), stake(date(2026, 10, 1), "Einlage Giro")]), self.cfg(), date(2027, 1, 20))
        self.assertEqual(mirrored(res), [(date(2026, 9, 29), "Einlage"), (date(2026, 10, 2), "Einlage Giro")])
        # (9) a long chain of the amount, a transfer each day (each with its credit that day), then a payment whose credit came
        # that day without IBAN and one whose credit names the Giro: each its own -- also with more than TRANSFER_EXACT bookings
        # (in pieces by date)
        end = [pay("priv.giro", date(2026, 9, 30)), came(date(2026, 9, 30)), pay("priv.giro", date(2026, 10, 5)), came(date(2026, 10, 5), self.GIRO),
               stake(date(2026, 9, 30), "Einlage P0"), stake(date(2026, 10, 5), "Einlage P1")]
        for days in (30, 110):
            chain = [x for i in range(days) for x in (pay("priv.giro", date(2026, 9, 29) - timedelta(days=days - 1 - i)),
                                                      came(date(2026, 9, 29) - timedelta(days=days - 1 - i), self.GIRO))]
            got = [z for z in mirrored(plan_all(booked_ledger(chain + end), self.cfg(), date(2027, 1, 20))) if z[1].startswith("Einlage P")]
            self.assertEqual(got, [(date(2026, 9, 30), "Einlage P0"), (date(2026, 10, 5), "Einlage P1")], days)

    def test_money_that_never_showed_counts_as_arrived(self):
        """A payment from your Giro naming Beta's account -- or none -- whose money never showed there: for five days its stake
        waits (the credit may still come); then the money counts as arrived (lost money would come back as a return) -- the
        stake on its own day, in September, not on the broker's transfer five days later, in October. A credit there in those
        days without IBAN: that payment's money, not counted as arrived beside it -- the stake on the day it came (the
        payment without IBAN: waiting while the credit's own payment may still be fetched). As on each day the bank data
        come in; the two waiting times are one."""
        import mirror_worlds
        from rules import EARLY_DAYS
        self.assertEqual((mirror_worlds.WAIT, mirror_worlds.EARLY), (MIRROR_WAIT_DAYS, EARLY_DAYS))
        mirrored = lambda res: sorted((p.booking_date, p.purpose.split(" · ")[0]) for p in res.proposals if p.kind == "mirror")
        waits = lambda res: len([w for w in res.waits if "wartet, bis klar ist, zu welcher Überweisung" in w])
        upto = lambda txs, today: [t for t in txs if t["bookingDate"].date() <= today]
        stake = lambda d, text: F.tx("priv.bet.gb", d, 4000.0, "Beta GbR", text)
        giro, broker = (date(2026, 9, 27), "Einlage Giro"), (date(2026, 10, 7), "Einlage Broker")
        for iban_ in (self.KK, ""):
            txs = [F.tx("priv.giro", date(2026, 9, 27), -4000.0, "Beta GbR", "Einlage", "", iban_), stake(*giro),
                   F.tx("priv.tr", date(2026, 10, 2), -4000.0, "Beta GbR", "Einlage", "", self.KK),
                   F.tx("gb.kk", date(2026, 10, 7), 4000.0, "Ich", "Einlage", "", "DE02100500000054540402"), stake(*broker)]
            for today, want, n in ((date(2026, 9, 27), [], 1), (date(2026, 10, 2), [], 1), (date(2026, 10, 3), [giro], 0),
                                   (date(2026, 10, 7), [giro, broker], 0), (date(2027, 1, 20), [giro, broker], 0)):
                for order in (1, -1):
                    res = plan_all(booked_ledger(upto(txs, today)[::order]), self.cfg(), today)
                    self.assertEqual((mirrored(res), waits(res)), (want, n), (iban_, today))
                    self.assertFalse([p for p in res.proposals if p.days], (iban_, today))
            came = F.tx("gb.kk", date(2026, 9, 29), 4000.0, "Ich", "Einlage")
            for today, want in ((date(2026, 9, 30), []), (date(2026, 10, 3), [] if not iban_ else [(date(2026, 9, 29), "Einlage Giro")]),
                                (date(2026, 10, 8), [(date(2026, 9, 29), "Einlage Giro"), broker])):
                res = plan_all(booked_ledger(upto(txs + [came], today)), self.cfg(), today)
                self.assertEqual(mirrored(res), want, (iban_, today))
                self.assertEqual(waits(res), 0 if want else 1, (iban_, today))

    def test_a_payment_over_a_month_end_leaves_the_participation(self):
        """Paid into a company on 30.09., in its account on 02.10., your capital account booked on 30.09. and mirrored into the
        company's: on 30.09. the company has neither the money nor the debt -- its value at the month end is the same as after,
        so the participation needs no booking for October (mirrored on 30.09., its value fell by the 4,000 at the month end)."""
        GIRO, KK = self.GIRO, "DE02701500000000594937"                     # Alpha's Kontokorrent
        txs = [F.tx("ga.kk", date(2026, 8, 3), -10.0, "Bank", "Gebühr"), F.tx("ga.kap.a", date(2026, 8, 3), -10.0, "Ich", "alt"),
               F.tx("priv.bet.gb", date(2026, 8, 3), 10.0, "Alpha GbR", "alt"),
               F.tx("priv.giro", date(2026, 9, 30), -4000.0, "Alpha GbR", "Einlage", "", KK), F.tx("ga.kk", date(2026, 10, 2), 4000.0, "Ich", "Einlage", "", GIRO),
               F.tx("priv.bet.gb", date(2026, 9, 30), 4000.0, "Alpha GbR", "Einlage von Hand")]
        for cycle in ("monthly", "daily"):
            cfg = company_cfg(companies=[{"area": "a", "participation": F.uid("priv.bet.ga") + " | Beteiligung an Alpha GbR", "retroactive_from": "2026-09-01", "cycle": cycle}],
                              account_mirrors=[{"a": F.uid("priv.bet.gb") + " | Kapital", "b": F.uid("ga.kap.a") + " | Konto", "from_date": "2026-09-01"}])
            res = plan_all(make_ledger({}, txs), cfg, self.today)
            self.assertEqual([(p.booking_date, p.amount) for p in res.proposals if p.kind == "mirror"], [(date(2026, 10, 2), -4000.0)])
            values = [p for p in res.proposals if p.kind == "value"]
            self.assertEqual(len(values), 1, (cycle, [(p.booking_date, p.amount) for p in values]))      # once, from "Buchen ab" on
            self.assertIn("96.000,00", values[0].purpose)

    def test_counterparts_name_each_other_only_both_ways(self):
        """Two bookings of the same amount on one side, one on the other: only the nearest two are halves of each other (turned
        down together); the farther one gets the note without the other half. A mirror with a bank account on one side: nothing
        is proposed there, so no other half."""
        txs = [F.tx("priv.bet.gb", date(2026, 10, 1), 100.0, "Beta GbR", "a"), F.tx("priv.bet.gb", date(2026, 10, 10), 100.0, "Beta GbR", "b"),
               F.tx("gb.kap.a", date(2026, 10, 8), -100.0, "Ich", "zu b")]
        res = plan_all(booked_ledger(txs), self.cfg(), self.today)
        by = {(p.account_uuid, p.booking_date): p for p in res.proposals}
        a, b, c = by[(F.uid("gb.kap.a"), date(2026, 10, 1))], by[(F.uid("gb.kap.a"), date(2026, 10, 10))], by[(F.uid("priv.bet.gb"), date(2026, 10, 8))]
        self.assertEqual((b.pair, c.pair), (c.key, b.key)); self.assertEqual(a.pair, ""); self.assertIn("08.10.2026", a.note)
        self.assertNotIn("beide Seiten", a.note); self.assertIn("beide Seiten", b.note)
        cfg = company_cfg(companies=[{"area": "b", "retroactive_from": "all"}], account_mirrors=[
            {"a": F.uid("priv.giro") + " | Giro", "b": F.uid("gb.kap.a") + " | Konto", "from_date": "all"}])
        res = plan_all(booked_ledger([F.tx("priv.giro", date(2026, 10, 1), -100.0, "x", "y"), F.tx("gb.kap.a", date(2026, 10, 3), 100.0, "Ich", "z")]), cfg, self.today)
        self.assertTrue(res.proposals); self.assertTrue(all(p.pair == "" for p in res.proposals))

    def test_mirror_of_its_own_without_a_company(self):
        """A mirror is a rule of its own: between any two accounts (here two of your own, no company, no participation), with
        its own "Buchen ab"."""
        a, b = F.uid("priv.immo"), F.uid("priv.bet.ga")
        cfg = {"areas": [{"id": "p", "name": "Privat", "kind": "private", "main_area": True, "accounts": [F.uid("priv") + " | Privat"]}],
               "account_mirrors": [{"a": a + " | A", "b": b + " | B", "from_date": "2026-10-01"}]}
        txs = [F.tx("priv.immo", date(2026, 9, 1), 900.0, "x", "vor Buchen ab"), F.tx("priv.immo", date(2026, 10, 5), 500.0, "x", "Zugang"),
               F.tx("priv.bet.ga", date(2026, 10, 9), -40.0, "y", "Abgang")]
        led = booked_ledger(txs)
        res = plan_all(led, cfg, self.today)
        self.assertEqual(sorted((p.account_uuid, p.booking_date, p.amount, p.kind) for p in res.proposals),
                         sorted([(b, date(2026, 10, 5), -500.0, "mirror"), (a, date(2026, 10, 9), 40.0, "mirror")]))
        # the 900 before "Buchen ab" is on one side only: the two balances differ by it (said, also with all mirrored)
        import i18n
        self.assertEqual(res.warnings, [i18n.tr("s_spiegel_saldo") % ("Immobilie Lindenstraße", "Beteiligung an Alpha GbR", "900,00 €")])
        self.assertEqual(res.preview[0]["gap"], 900.0)
        self.assertEqual([(v["kind"], v["i"], v["direction"]) for v in res.preview], [("mirror", 0, "both")])
        self.assertEqual({p.payee for p in res.proposals}, {"Privat"})                     # whose account the original is in
        real = led.without_planned(keep=[p.key for p in res.proposals])
        self.assertEqual(plan_all(real.fork(), cfg, self.today).proposals, [])            # written: nothing again
        # the same account on both sides, a group: a note, nothing booked
        self.assertTrue(plan_all(booked_ledger(txs), dict(cfg, account_mirrors=[{"a": a, "b": a, "from_date": "all"}]), self.today).warnings)
        self.assertEqual(plan_all(booked_ledger(txs), dict(cfg, account_mirrors=[{"a": a, "b": a, "from_date": "all"}]), self.today).proposals, [])
        # kept with a company before: the same list (once), the company's "Buchen ab", the same bookings
        old = self.cfg()
        import rules as R
        self.assertEqual([(m["a"].split(" | ")[0], m["b"].split(" | ")[0], m["from_date"]) for m in R.mirrors(old)], [(F.uid("priv.bet.gb"), F.uid("gb.kap.a"), "all")])
        new = dict(company_cfg(), account_mirrors=[{"a": F.uid("priv.bet.gb"), "b": F.uid("gb.kap.a"), "from_date": "all"}])
        new["companies"] = []
        tx2 = [F.tx("gb.kap.a", date(2026, 9, 1), -5000.0, "Ich", "Einlage"), F.tx("priv.bet.gb", date(2026, 10, 2), 1200.0, "Beta GbR", "Entnahme")]
        want = sorted((p.account_uuid, p.booking_date, p.amount, p.payee, p.tag) for p in plan_all(booked_ledger(tx2), old, self.today).proposals)
        got = sorted((p.account_uuid, p.booking_date, p.amount, p.payee, p.tag) for p in plan_all(booked_ledger(tx2), new, self.today).proposals)
        self.assertTrue(want); self.assertEqual(got, want)

    def test_company_with_only_a_mirror(self):
        """A company counts as set up with a mirror into one of its accounts alone (payments to it: contributions); a mirror of
        your own accounts makes no company."""
        import report
        cfg = dict(self.cfg()); cfg["companies"] = [dict(g, participation="") for g in cfg["companies"]]
        led = booked_ledger([])
        self.assertTrue(report.company_accounts(led, cfg))
        own = dict(cfg, account_mirrors=[{"a": F.uid("priv.immo"), "b": F.uid("priv.bet.ga"), "from_date": "all"}])
        self.assertEqual(report.company_accounts(led, own), {})
    def test_checks_package_and_reading(self):
        """The check names what is wrong with a mirror; a package adds mirrors pair by pair (none is lost); "Buchen ab" of a
        mirror is read that far back."""
        import core
        A, B, C = F.uid("priv.immo"), F.uid("priv.bet.ga"), F.uid("priv.bet.gb")
        led = booked_ledger([])
        base = {"areas": company_cfg()["areas"]}
        errors = lambda ms, **over: [f["text"] for f in core.check_config(led, [], core.merged_config(dict(base, account_mirrors=ms, **over))) if f["severity"] == "error"]
        warns = lambda ms: [f["text"] for f in core.check_config(led, [], core.merged_config(dict(base, account_mirrors=ms))) if f["severity"] == "warning"]
        self.assertEqual(errors([{"a": A, "b": B, "from_date": "all"}]), [])
        self.assertEqual(len(errors([{"a": A, "b": A, "from_date": "all"}])), 1)                                   # the same account
        self.assertEqual(len(errors([{"a": "nope | Weg", "b": B, "from_date": "all"}])), 1)                        # an account is gone
        self.assertIn("Kontenspiegel 1", errors([{"a": "nope | Weg", "b": B, "from_date": "all"}])[0])
        self.assertEqual(len(errors([{"a": A, "b": B, "from_date": "2099-01-01"}])), 1)                              # a day in the future
        self.assertEqual(len(errors([{"a": A, "b": B, "from_date": "all"}, {"a": A, "b": C, "from_date": "all"}])), 1)  # booked by two rules
        self.assertEqual(len(errors([{"a": B, "b": A, "from_date": "all"}], companies=[{"area": "a", "participation": B}])), 1)
        self.assertTrue(warns([{"a": F.uid("priv.giro"), "b": F.uid("ga.kk"), "from_date": "all"}]))               # no offline account
        self.assertTrue(any("doppelt" in w or "twice" in w for w in warns([{"a": A, "b": B, "from_date": "all"}, {"a": B, "b": A, "from_date": "all"}])))   # the same pair twice
        G = F.uid("priv.giro")                                       # a bank account in two mirrors: each booking would come twice
        two = errors([{"a": G, "b": B, "from_date": "all"}, {"a": G, "b": C, "from_date": "all"}])
        self.assertEqual(len(two), 1); self.assertIn("2", two[0])
        # no false alarm: a second mirror that books nothing (two bank accounts, a gone account), the same pair three times: one note
        self.assertEqual(errors([{"a": G, "b": B, "from_date": "all"}, {"a": G, "b": F.uid("ga.kk"), "from_date": "all"}]), [])
        gone = errors([{"a": G, "b": B, "from_date": "all"}, {"a": G, "b": "nope | Weg", "from_date": "all"}])
        self.assertEqual(len(gone), 1); self.assertNotIn("Kontenspiegeln", gone[0])                          # only: the account is gone
        self.assertEqual(len([w for w in warns([{"a": A, "b": B, "from_date": "all"}] * 3) if "doppelt" in w]), 1)
        # package
        cur = core.merged_config(dict(base, account_mirrors=[{"a": A, "b": B, "from_date": "all"}]))
        pkg = core.export_package(core.merged_config(base), "Test", ledger=led)
        self.assertEqual(len(core.import_package(cur, pkg, led, "merge")[0]["account_mirrors"]), 1)         # a package without mirrors
        pkg2 = core.export_package(core.merged_config(dict(base, account_mirrors=[{"a": B, "b": A, "from_date": "2026-01-01"}, {"a": A, "b": C, "from_date": "all"}])), "Test", ledger=led)
        got = core.import_package(cur, pkg2, led, "merge")[0]["account_mirrors"]
        self.assertEqual([(m["a"].split(" | ")[0], m["b"].split(" | ")[0], m["from_date"]) for m in got], [(B, A, "2026-01-01"), (A, C, "all")])
        # reading
        short = {"balance": {"months_back": 12}}
        self.assertGreater(core.earliest_needed(core.merged_config(short), self.today), date(2025, 1, 1))
        self.assertEqual(core.earliest_needed(core.merged_config(dict(short, account_mirrors=[{"a": A, "b": B, "from_date": "all"}])), self.today), date(2000, 1, 1))
        self.assertEqual(core.earliest_needed(core.merged_config(dict(short, account_mirrors=[{"a": A, "b": B, "from_date": "2022-05-01"}])), self.today), date(2021, 1, 1))

    def test_mirror_settings_checked(self):
        """The same pair once, whichever way round; every side Kontor books into is checked; two currencies: nothing is
        mirrored (Kontor does not convert) and it says so."""
        import core
        A, B, K = F.uid("priv.immo"), F.uid("priv.bet.ga"), F.uid("gb.kap.a")
        txs = [F.tx("priv.immo", date(2026, 10, 5), 500.0, "x", "Zugang")]
        self.assertEqual(len(rules_mirrors({"account_mirrors": [{"a": A, "b": B}, {"a": B + " | x", "b": A}, {"a": A, "b": K}]})), 2)
        base = {"areas": company_cfg()["areas"]}
        errors = lambda cfg: [f["text"] for f in core.check_config(booked_ledger([]), [], core.merged_config(dict(base, **cfg))) if f["severity"] == "error"]
        self.assertEqual(len(errors({"account_mirrors": [{"a": A, "b": B, "from_date": "all"}], "companies": [{"area": "a", "participation": B}]})), 1)
        self.assertEqual(len(errors({"account_mirrors": [{"a": B, "b": A, "from_date": "all"}, {"a": F.uid("priv.bet.gb"), "b": A, "from_date": "all"}]})), 1)
        cur = core.merged_config(dict(base, account_mirrors=[{"a": A, "b": B, "from_date": "all"}]))
        led = booked_ledger(txs)
        led.accounts[B].currency = "USD"
        res = plan_all(led, cur, self.today)
        self.assertEqual(res.proposals, []); self.assertEqual(len(res.warnings), 1)
        self.assertTrue([f for f in core.check_config(led, [], cur) if f["severity"] == "warning"])
    def test_from_a_day_and_bank_account_one_way(self):
        old = F.tx("gb.kk", date(2026, 10, 1), -300.0, "Ich", "vor dem Start")
        cfg = self.cfg(back="2026-10-15", source="gb.kk")        # the company's side is a bank account: only into yours
        res = plan_all(booked_ledger([old]), cfg, self.today)
        self.assertEqual(res.proposals, [])
        new = F.tx("gb.kk", date(2026, 10, 20), 800.0, "Ich", "ab dem Start")
        res2 = plan_all(booked_ledger([old, new]), cfg, self.today)
        self.assertEqual([(p.account_uuid, p.amount) for p in res2.proposals], [(F.uid("priv.bet.gb"), -800.0)])
        self.assertEqual((res2.preview[0]["direction"], res2.preview[0]["begin"]), ("to_a", "2026-10-15"))
        # without a day (not written by the interface): since Kontor's first mirrored booking, else what is new since the last check
        led = booked_ledger([old, new])
        res3 = plan_all(led, self.cfg(back="", source="gb.kk"), self.today, seen=Seen(old["id"], self.today))
        self.assertEqual([p.amount for p in res3.proposals], [-800.0])
        # mine is a bank account too: nothing can be mirrored
        cfg3 = company_cfg(account_mirrors=[{"a": F.uid("priv.giro") + " | Giro", "b": F.uid("gb.kk") + " | KK", "from_date": "all"}])
        self.assertTrue(any("Offline-Konto" in w for w in plan_all(booked_ledger([]), cfg3, self.today).warnings))

    def test_gone_changed_renumbered_original_and_deleted_mirror(self):
        o = F.tx("gb.kap.a", date(2026, 9, 1), -5000.0, "Ich", "Einlage")
        led = booked_ledger([o])
        res = plan_all(led, self.cfg(), self.today)
        p = res.proposals[0]
        mirror = F.tx("priv.bet.gb", p.booking_date, p.amount, p.payee, p.purpose)
        # the original deleted: a note to delete the mirrored booking too
        gone = plan_all(booked_ledger([mirror]), self.cfg(), self.today)
        self.assertEqual(gone.proposals, []); self.assertTrue(any("kein Original mehr" in w for w in gone.warnings))
        # the original entered again (a new number, same day and amount): the mirrored booking counts for it
        again_o = dict(o, id=o["id"] + 50000)
        r = plan_all(booked_ledger([again_o, mirror]), self.cfg(), self.today)
        self.assertEqual(r.proposals, []); self.assertEqual(r.warnings, []); self.assertEqual(r.preview[0]["mirrored"], 1)
        # ... also when you had moved the mirrored booking by a day before (found by the random runs, seed 763175317): it
        # counts for the original of the same amount nearest to it (a note that the days differ) -- nothing mirrored twice;
        # more than MIRROR_DAYS away it is another booking: mirrored, and the old one has no original
        on = lambda t, days: dict(t, bookingDate=t["bookingDate"] + timedelta(days=days), valueDate=t["bookingDate"] + timedelta(days=days))
        moved = on(mirror, -1)
        r = plan_all(booked_ledger([again_o, moved]), self.cfg(), self.today)
        self.assertEqual(r.proposals, []); self.assertEqual(r.preview[0]["mirrored"], 1); self.assertTrue(any("passt nicht mehr" in w for w in r.warnings))
        # up to MIRROR_MOVED_DAYS: counts; one day more is another booking (a weekly payment): mirrored, the old one has no original
        for days, counts in ((MIRROR_MOVED_DAYS, True), (MIRROR_MOVED_DAYS + 1, False), (7, False)):
            r = plan_all(booked_ledger([on(again_o, days), mirror]), self.cfg(), self.today)
            self.assertEqual((len(r.proposals), any("kein Original mehr" in w for w in r.warnings)), (0, False) if counts else (1, True), days)
        # two of that amount near it: the nearer one; the other is mirrored
        r = plan_all(booked_ledger([on(again_o, 1), dict(on(o, 3), id=o["id"] + 60000), mirror]), self.cfg(), self.today)
        self.assertEqual([q.booking_date for q in r.proposals], [date(2026, 9, 4)])
        # a booking whose mirror you turned down is never taken for it (it stays turned down, and no note invites mirroring it)
        refused = dict(on(o, 1), id=o["id"] + 70000)
        key = bkey(F.uid("priv.bet.gb"), MIRROR_TAG + str(refused["id"]))
        r = plan_all(booked_ledger([refused, mirror]), dict(self.cfg(), not_book=[{"key": key}]), self.today, {key})
        self.assertEqual(r.proposals, []); self.assertTrue(any("kein Original mehr" in w for w in r.warnings)); self.assertFalse(any("passt nicht mehr" in w for w in r.warnings))
        # a pair booked by hand on both sides two days later keeps its original: the mirrored booking has none (as before)
        u, v = dict(on(o, 2), id=o["id"] + 80000), F.tx("priv.bet.gb", date(2026, 9, 3), 5000.0, "Beta", "von Hand")
        r = plan_all(booked_ledger([mirror, u, v]), self.cfg(), self.today)
        self.assertEqual(r.proposals, []); self.assertEqual(r.preview[0]["paare"], 1); self.assertTrue(any("kein Original mehr" in w for w in r.warnings))
        # the original changed: a note to adjust it
        changed = plan_all(booked_ledger([dict(o, amount=-5500.0), mirror]), self.cfg(), self.today)
        self.assertEqual(changed.proposals, []); self.assertTrue(any("passt nicht mehr" in w for w in changed.warnings))
        # the mirrored booking deleted in MoneyMoney: proposed again -- older than the last check, so only with your approval
        led2 = booked_ledger([o])
        again = plan_all(led2, self.cfg(), self.today, seen=Seen(Seen.top_id(led2), self.today))
        self.assertEqual([(q.key, q.retro) for q in again.proposals], [(p.key, True)])

    def test_a_deleted_mirror_replaced_by_hand(self):
        """Kontor's mirrored booking deleted in MoneyMoney (not proposed again: not_book, "deleted") and entered by hand instead:
        the two are a pair, as they were before the first was on that list -- yours is never mirrored back, the amount twice. On
        another day: a question, never on its own. Turned down with ✕ instead, it pairs with nothing (above)."""
        for src, dst, amount in (("gb.kap.a", "priv.bet.gb", -5000.0), ("priv.bet.gb", "gb.kap.a", 700.0)):
            o = F.tx(src, date(2026, 9, 1), amount, "Ich", "Einlage")
            p = plan_all(booked_ledger([o]), self.cfg(), self.today).proposals[0]
            cfg = dict(self.cfg(), not_book=[{"key": p.key, "how": "deleted"}])
            hand = F.tx(dst, date(2026, 9, 1), -amount, "Ich", "von Hand")
            for auto in (True, False):
                with self.subTest(src=src, auto=auto):
                    plan = lambda txs, c=cfg: plan_all(booked_ledger(txs), c, self.today, seen=Seen(o["id"], self.today), auto=auto)
                    self.assertEqual(plan([o]).proposals, [])
                    r = plan([o, hand])
                    self.assertEqual((r.proposals, r.warnings, r.preview[0]["paare"]), ([], [], 1))
                    # one more of that amount and day on the first side: it needs a counterpart as well -- one is mirrored, not three
                    more = F.tx(src, date(2026, 9, 1), amount, "Ich", "noch eine")
                    r = plan([o, hand, more])
                    self.assertEqual([q.amount for q in r.proposals], []); self.assertEqual(r.preview[0]["paare"], 1)
                    # entered on another day: named beside the other, waits for you
                    r = plan([o, F.tx(dst, date(2026, 9, 5), -amount, "Ich", "von Hand")])
                    self.assertEqual([(q.amount, bool(q.note)) for q in r.proposals], [(amount, True)])

    def asked(self, txs, today=date(2026, 12, 1), edits=None):
        """The mirrored bookings: (day, text, possible days where Kontor asks, with a note)."""
        res = plan_all(booked_ledger(txs), self.cfg(), today, edits=edits)
        return res, [(p.booking_date, p.purpose.split(" · ")[0], [date.fromisoformat(d) for d in p.days], bool(p.note))
                     for p in res.proposals if p.kind == "mirror"]

    def test_an_unclear_payment_is_a_question_with_every_day(self):
        """Which payment is which booking's, where the bank data leave it open: Kontor does not guess -- the booking is a
        question with every day it may have (the true one among them), never booked on its own; what is the same in every
        explanation is booked without one; where the payer's money may still be on its way, it waits. Bewusst schwere Fälle
        (each one an explanation a guess got wrong)."""
        D, BROKER = (lambda m, d: date(2026, m, d)), "DE02100500000054540402"
        pay = lambda acc, d: F.tx(acc, d, -4000.0, "Beta GbR", "Einlage", "", self.KK)
        came = lambda d, iban="": F.tx("gb.kk", d, 4000.0, "Ich", "Einlage", "", iban)
        stake = lambda d, text: F.tx("priv.bet.gb", d, 4000.0, "Beta GbR", text)
        # (1) the credit names no payer, the payment names Beta's account: while the payer's money may still be on its way (up
        # to 5 days after the payment), the stake waits -- a stranger's credit may be in between -- then the credit's day. The
        # day the note names is the latest it may wait: 5 days after the latest booking of a transfer it may stand for -- the
        # credit without IBAN (its own payment, too, may still be fetched); not the payment's (05.10.: a promise the waiting
        # could break where that credit's other end decides)
        once = [pay("priv.giro", D(9, 30)), stake(D(9, 30), "Einlage"), came(D(10, 1))]
        for today in (D(10, 1), D(10, 5)):
            res, got = self.asked(once, today)
            self.assertEqual(got, []); self.assertTrue(any("06.10.2026" in w for w in res.waits), today)
        self.assertEqual(self.asked(once, D(10, 6))[1], [(D(10, 1), "Einlage", [], False)])
        # ... the credit naming the payer: at once, no question
        self.assertEqual(self.asked([pay("priv.giro", D(9, 30)), stake(D(9, 30), "Einlage"), came(D(10, 1), self.GIRO)], D(10, 1))[1], [(D(10, 1), "Einlage", [], False)])
        self.assertEqual(self.asked([pay("priv.giro", D(9, 21)), stake(D(9, 21), "Einlage"), came(D(9, 22))])[1], [(D(9, 22), "Einlage", [], False)])
        # ... a stranger's credit there, the payer's still on its way: waits; it comes, naming the payer -- its day, at once
        stranger = [pay("priv.giro", D(9, 29)), came(D(10, 1)), stake(D(9, 29), "Einlage")]
        self.assertEqual(self.asked(stranger, D(10, 2))[1], [])
        self.assertEqual(self.asked(stranger + [came(D(10, 3), self.GIRO)], D(10, 3))[1], [(D(10, 3), "Einlage", [], False)])
        # (2) two payments, one stake, one credit naming the payer, a stranger's without IBAN in November: whose money is which,
        # open -- the stake asked with both days
        res, got = self.asked([pay("priv.giro", D(10, 28)), pay("priv.giro", D(10, 29)), came(D(10, 30), self.GIRO), came(D(11, 1)),
                               stake(D(10, 28), "Einlage")])
        self.assertEqual(got, [(D(10, 30), "Einlage", [D(10, 30), D(11, 1)], True)])
        self.assertIn("30.10.2026, 01.11.2026", res.proposals[0].note)
        # ... with a stake for each: whichever is whose, one in October, one in November -- no question
        self.assertEqual(self.asked([pay("priv.giro", D(10, 28)), pay("priv.giro", D(10, 29)), came(D(10, 30), self.GIRO), came(D(11, 1)),
                                     stake(D(10, 28), "Einlage 1"), stake(D(10, 29), "Einlage 2")])[1],
                         [(D(10, 30), "Einlage 1", [], False), (D(11, 1), "Einlage 2", [], False)])
        # (3) two payments, both credits naming the payer: whichever is whose, the same days in the same months -- no question
        self.assertEqual(self.asked([pay("priv.giro", D(9, 29)), pay("priv.giro", D(9, 30)), came(D(9, 30), self.GIRO), came(D(10, 2), self.GIRO),
                                     stake(D(9, 29), "Einlage 1"), stake(D(9, 30), "Einlage 2")])[1],
                         [(D(9, 30), "Einlage 1", [], False), (D(10, 2), "Einlage 2", [], False)])
        # (4) one credit for two payments: either one's -- asked both, even the one whose days are both in October (holding one
        # to its day decides the other's month); booked until you answer by the older payment's (the other's money counted as
        # arrived: on its own day)
        self.assertEqual(self.asked([pay("priv.giro", D(9, 29)), pay("priv.giro", D(10, 1)), came(D(10, 2), self.GIRO),
                                     stake(D(9, 29), "Einlage 1"), stake(D(10, 1), "Einlage 2")])[1],
                         [(D(10, 2), "Einlage 1", [D(9, 29), D(10, 2)], True), (D(10, 1), "Einlage 2", [D(10, 1), D(10, 2)], True)])
        # (5) withdrawals: the broker's credit naming Beta's account a week after the first, a stranger's credit there the day
        # after: each stake on its nearest -- the first has none (its own day), the second the credit's
        out = lambda d: F.tx("gb.kk", d, -1500.0, "Ich", "Entnahme", "", BROKER)
        took = lambda d, text: F.tx("priv.bet.gb", d, -1500.0, "Beta GbR", text)
        self.assertEqual(self.asked([out(D(9, 30)), took(D(9, 30), "Entnahme 1"), out(D(10, 7)), F.tx("priv.tr", D(10, 7), 1500.0, "Beta GbR", "Entnahme", "", self.KK),
                                     took(D(10, 7), "Entnahme 2"), F.tx("priv.tr", D(10, 8), 1500.0, "Fremd", "x")])[1],
                         [(D(9, 30), "Entnahme 1", [], False), (D(10, 7), "Entnahme 2", [], False)])
        # (6) two withdrawals on one day, one credit naming Beta's on 01.11., the other withdrawal's money counted as arrived:
        # each stake on its withdrawal -- the day the money left Beta, 28.10. both, whichever is whose: no question (while the
        # other's money may still be on its way, the one that may stand on it waits)
        twice = [F.tx("gb.kk", D(10, 28), -4000.0, "Ich", "Entnahme", "", self.GIRO) for _ in range(2)]
        took2 = twice + [F.tx("priv.giro", D(11, 1), 4000.0, "Beta GbR", "Entnahme", "", self.KK),
                         F.tx("priv.bet.gb", D(10, 28), -4000.0, "Beta GbR", "Entnahme 1"), F.tx("priv.bet.gb", D(11, 1), -4000.0, "Beta GbR", "Entnahme 2")]
        self.assertEqual(self.asked(took2)[1], [(D(10, 28), "Entnahme 1", [], False), (D(10, 28), "Entnahme 2", [], False)])
        self.assertEqual(self.asked(took2, D(11, 1))[1], [])
        # (7) a payment from the broker account and two from the Giro, a credit without IBAN two days before the first Giro
        # payment (four before the second: no sure end of that one), the second Giro payment's money counted as arrived: each
        # stake its own transfer -- the third 01.10. in each, of the two of 29.09. one on the broker's credit, one on the one
        # without IBAN: whichever is whose, one in September, one in October -- no question (with the second Giro payment's
        # money still on its way: they wait, then the same)
        txs = [pay("priv.tr", D(9, 29)), came(D(10, 1), BROKER), pay("priv.giro", D(9, 29)), came(D(9, 27)), pay("priv.giro", D(10, 1)),
               stake(D(9, 29), "Einlage Broker"), stake(D(9, 29), "Einlage Giro 1"), stake(D(10, 1), "Einlage Giro 2")]
        got = self.asked(txs)[1]
        self.assertEqual([x[2] for x in got], [[], [], []])
        self.assertEqual(sorted(x[0] for x in got), [D(9, 27), D(10, 1), D(10, 1)])
        self.assertEqual(got[2][:2], (D(10, 1), "Einlage Giro 2"))
        self.assertEqual(self.asked(txs, D(10, 2))[1], [])
        # (8) both ends booked by hand: a pair, nothing to ask
        self.assertEqual(self.asked([pay("priv.giro", D(9, 30)), came(D(10, 1), self.GIRO), stake(D(9, 30), "Einlage"),
                                     F.tx("gb.kap.a", D(10, 2), -4000.0, "Ich", "Einlage von Hand"), came(D(10, 2))])[1], [])

    def test_a_series_never_waits_long(self):
        """Payments of one amount every few days, each credit a day later without IBAN (any could be any payment's): what may
        still be on its way makes a stake wait only where it may decide that stake's day -- at most MIRROR_WAIT_DAYS after the
        latest booking of a transfer it may stand for, never as long as the series goes on; and never in the wrong month."""
        from rules import LEG_DAYS
        D = lambda m, d: date(2026, m, d)
        for step in (1, 3):
            txs, truth = [], {}
            for i in range(12):
                d0 = D(9, 20) + timedelta(days=step * i)
                txs += [F.tx("priv.giro", d0, -4000.0, "Beta GbR", "Einlage", "", self.KK), F.tx("gb.kk", d0 + timedelta(days=1), 4000.0, "Ich", "Einlage"),
                        F.tx("priv.bet.gb", d0, 4000.0, "Beta GbR", "Einlage %d" % i)]
                truth["Einlage %d" % i] = d0 + timedelta(days=1)
            day = lambda t: (t["bookingDate"] + timedelta(hours=1)).date()          # (fixtures: local midnight, as MoneyMoney's UTC)
            came, flow, d = {}, [], D(9, 20)
            while d <= D(11, 30):
                seen = [t for t in txs if day(t) <= d]
                res = plan_all(booked_ledger(seen + flow), self.cfg(), d)
                now = [p for p in res.proposals if p.kind == "mirror"]
                edits = {p.key: {"date": truth[p.purpose.split(" · ")[0]].isoformat()} for p in now if p.days}
                for p in now:
                    if p.days:
                        self.assertIn(truth[p.purpose.split(" · ")[0]].isoformat(), p.days, (step, d))
                if edits:
                    now = [p for p in plan_all(booked_ledger(seen + flow), self.cfg(), d, edits=edits).proposals if p.kind == "mirror"]
                for p in now:
                    came.setdefault(p.purpose.split(" · ")[0], d)
                flow += [dict(F.tx("gb.kap.a", p.booking_date, p.amount, p.payee, p.purpose), accountUuid=p.account_uuid) for p in now]
                d += timedelta(days=1)
            own = {t["purpose"]: day(t) for t in txs if t["accountUuid"] == F.uid("priv.bet.gb")}
            self.assertEqual(sorted(came), sorted(truth), step)
            waited = {k: (came[k] - own[k]).days for k in came}
            self.assertLessEqual(max(waited.values()), LEG_DAYS + 2 * MIRROR_WAIT_DAYS + 1, (step, waited))
            self.assertEqual(sorted((day(t).month, t["amount"]) for t in flow), sorted((v.month, -4000.0) for v in truth.values()), step)

    def test_too_many_to_check_your_days_hold(self):
        """A long series with too many explanations to look at each (cautious): every stake a question; answered with the true
        days, they are booked on them -- the few worlds tried may not find yours, which does not make your days clash (nothing
        could be booked); in the right month each."""
        import random
        import mirror_worlds
        from i18n import tr
        D, BROKER = (lambda m, d: date(2026, m, d)), "DE02100500000054540402"
        clash, used = tr("s_spiegel_tage_widerspruch"), []
        spy = mock.patch.object(mirror_worlds, "_cautious", side_effect=lambda *a, **k: used.append(1) or real(*a, **k))
        real = mirror_worlds._cautious
        with spy:
            for seed in range(101, 106):
                rnd = random.Random(seed)
                txs, truth = [], {}
                for i in range(rnd.randint(8, 20)):
                    src = rnd.choice(["priv.giro", "priv.tr"])
                    d0 = D(9, 10) + timedelta(days=rnd.randint(0, 40))
                    dc = d0 + timedelta(days=rnd.choice([0, 1, 1, 2, 3]))
                    txs += [F.tx(src, d0, -4000.0, "Beta GbR", "Einlage", "", rnd.choice([self.KK, self.KK, ""])),
                            F.tx("gb.kk", dc, 4000.0, "Ich", "Einlage", "", rnd.choice(["", F.SELLER_IBAN, self.GIRO if src == "priv.giro" else BROKER])),
                            F.tx("priv.bet.gb", d0, 4000.0, "Beta GbR", "Einlage %d" % i)]
                    truth["Einlage %d" % i] = dc
                name = lambda p: p.purpose.split(" · ")[0]
                mir = [p for p in plan_all(booked_ledger(txs), self.cfg(), D(12, 20)).proposals if p.kind == "mirror"]
                for p in mir:
                    if p.days:
                        self.assertIn(truth[name(p)].isoformat(), p.days, seed)
                edits = {p.key: {"date": truth[name(p)].isoformat()} for p in mir if p.days}
                got = [p for p in plan_all(booked_ledger(txs), self.cfg(), D(12, 20), edits=edits).proposals if p.kind == "mirror"]
                self.assertEqual([name(p) for p in got if clash in p.note], [], seed)
                self.assertEqual(sorted((name(p), p.booking_date.month) for p in got), sorted((k, v.month) for k, v in truth.items()), seed)
                flow = [dict(F.tx("gb.kap.a", p.booking_date, p.amount, p.payee, p.purpose), accountUuid=p.account_uuid) for p in got]
                self.assertEqual([p for p in plan_all(booked_ledger(txs + flow), self.cfg(), D(12, 20)).proposals if p.kind == "mirror"], [], seed)
        self.assertTrue(used, "the series is long enough for the cautious search")

    def test_your_day_holds(self):
        """Your answer: one of the days, chosen in the approval (✎) -- booked on it, the other booking by it, and every later
        check holds them to it (nothing proposed again, no warning). A day that is no longer possible, or days that cannot all
        be (two stakes on one credit), are said; the booking keeps its question."""
        from i18n import tr
        D = lambda m, d: date(2026, m, d)
        # one credit naming the Giro for two payments of it: either one's
        txs = [F.tx("priv.giro", D(9, 29), -4000.0, "Beta", "Einlage", "", self.KK), F.tx("priv.giro", D(10, 1), -4000.0, "Beta", "Einlage", "", self.KK),
               F.tx("gb.kk", D(10, 2), 4000.0, "Ich", "Einlage", "", self.GIRO),
               F.tx("priv.bet.gb", D(9, 29), 4000.0, "Beta GbR", "Einlage 1"), F.tx("priv.bet.gb", D(10, 1), 4000.0, "Beta GbR", "Einlage 2")]
        first, _ = self.asked(txs)
        key = {p.purpose.split(" · ")[0]: p.key for p in first.proposals}
        nothing_more = tr("s_spiegel_tag_nicht_mehr").split("%s")[0].strip()
        clash = tr("s_spiegel_tage_widerspruch")
        for chosen, want in (({"Einlage 1": D(9, 29), "Einlage 2": D(10, 2)}, {"Einlage 1": D(9, 29), "Einlage 2": D(10, 2)}),
                             ({"Einlage 2": D(10, 1)}, {"Einlage 1": D(10, 2), "Einlage 2": D(10, 1)}),     # the payment's money never came
                             ({"Einlage 1": D(9, 29)}, {"Einlage 1": D(9, 29), "Einlage 2": D(10, 2)}),
                             ({"Einlage 2": D(10, 2)}, {"Einlage 1": D(9, 29), "Einlage 2": D(10, 2)})):
            res, got = self.asked(txs, edits={key[k]: {"date": d.isoformat()} for k, d in chosen.items()})
            self.assertEqual({x[1]: x[0] for x in got}, want, chosen)
            self.assertFalse([p.note for p in res.proposals if nothing_more in p.note or clash in p.note], chosen)
            mirrors = []
            for p in res.proposals:
                t = F.tx("gb.kap.a", p.booking_date, p.amount, p.payee, p.purpose)
                mirrors.append(dict(t, accountUuid=p.account_uuid))
            again = plan_all(booked_ledger(txs + mirrors), self.cfg(), date(2026, 12, 1))
            self.assertEqual((again.proposals, again.warnings), ([], []), chosen)
        # a day not among them: not taken, said
        res, got = self.asked(txs, edits={key["Einlage 1"]: {"date": "2026-09-15"}})
        self.assertEqual([x[0] for x in got], [D(10, 2), D(10, 1)])
        self.assertIn(nothing_more, res.proposals[0].note); self.assertNotIn(nothing_more, res.proposals[1].note)
        # both on the one credit: cannot be -- said on both, neither booked on its own, and planned by the bank data as if
        # none were chosen (never on the days that cannot be: approved, the day shown is not the one planned -- nothing written)
        res, got = self.asked(txs, edits={key["Einlage 1"]: {"date": "2026-10-02"}, key["Einlage 2"]: {"date": "2026-10-02"}})
        self.assertTrue(all(clash in p.note for p in res.proposals))
        self.assertEqual([p.booking_date for p in res.proposals], [p.booking_date for p in first.proposals])
        self.assertNotEqual([p.booking_date for p in res.proposals], [D(10, 2), D(10, 2)])
        # ... also where there are too many explanations to look at each (cautious): plainly not two on one credit -- said
        import mirror_worlds
        with mock.patch.object(mirror_worlds, "WORLDS", 1):
            res, got = self.asked(txs, edits={key["Einlage 1"]: {"date": "2026-10-02"}, key["Einlage 2"]: {"date": "2026-10-02"}})
            self.assertTrue(all(clash in p.note for p in res.proposals), [p.note for p in res.proposals])
            self.assertNotEqual([p.booking_date for p in res.proposals], [D(10, 2), D(10, 2)])
            res, got = self.asked(txs, edits={key["Einlage 1"]: {"date": "2026-09-29"}, key["Einlage 2"]: {"date": "2026-10-02"}})
            self.assertFalse([p.note for p in res.proposals if clash in p.note])
            self.assertEqual([p.booking_date for p in res.proposals], [D(9, 29), D(10, 2)])
        # the interface gets the days (the choice in the approval)
        import core
        rows = core.proposal_rows(booked_ledger(txs), first.proposals)
        self.assertEqual([r["days"] for r in rows], [["2026-09-29", "2026-10-02"], ["2026-10-01", "2026-10-02"]])

    def test_a_long_series_of_one_amount(self):
        """Four years of weekly contributions of one amount (the credit one to five days later, naming the payer) and four years
        monthly: every explanation looked at, quickly; nothing to ask."""
        import time
        for step, n, late in ((30, 48, 1), (7, 208, 1), (7, 208, 3), (7, 208, 5)):
            txs = []
            for i in range(n):
                d0 = date(2023, 1, 2) + timedelta(days=step * i)
                txs += self.paid(d0, d0 + timedelta(days=late), 1000.0) + [F.tx("priv.bet.gb", d0, 1000.0, "Beta GbR", "Einlage %d" % i)]
            t0 = time.monotonic()
            res = plan_all(booked_ledger(txs), self.cfg(), date(2027, 6, 1))
            took = time.monotonic() - t0
            mir = [p for p in res.proposals if p.kind == "mirror"]
            self.assertEqual((len(mir), [p for p in mir if p.days or p.note]), (n, []), (step, late))
            self.assertEqual(sorted(p.booking_date for p in mir), [date(2023, 1, 2) + timedelta(days=step * i + late) for i in range(n)])
            self.assertLess(took, 10, (step, late))

    def test_new_account_shown_before_its_first_booking(self):
        from report import inactive_accounts
        led = make_ledger({"gb.kap.b": 0.0}, [])
        acc = led.accounts[F.uid("gb.kap.b")]
        hidden, auto = inactive_accounts(led, [acc], {}, [], {"balance": {"inactive_months": 12}}, self.today)
        self.assertIn(acc.uuid, auto)                                   # empty and long known: hidden by activity
        hidden, auto = inactive_accounts(led, [acc], {}, [], {"balance": {"inactive_months": 12}}, self.today, {acc.uuid: "2026-11-03"})
        self.assertNotIn(acc.uuid, auto)                                # new in MoneyMoney: shown at once

    def test_the_two_balances_add_up_to_nothing(self):
        """Mirrored both ways, the two accounts show the same from two sides: once everything is mirrored their balances in
        MoneyMoney add up to nothing (without value adjustments). What is still to mirror counts as booked -- proposed now,
        left out of this approval, waiting for its credit, older and left to you when booking fully automatically; what is
        not explained is said with the difference, to the cent: a start balance on one side, a booking turned down. Not with
        a bank account on one side (its balance holds what came before its first booking read); not twice where a booking is
        named already (twice, gone, changed)."""
        import i18n
        apart = lambda r: [w for w in r.warnings if w.startswith(i18n.tr("s_spiegel_saldo").split("%s")[0])]
        gap = lambda r: [v.get("gap") for v in r.preview if v["kind"] == "mirror"]
        txs = [F.tx("gb.kap.a", date(2026, 9, 1), -5000.0, "Ich", "Einlage"), F.tx("priv.bet.gb", date(2026, 10, 2), 1200.0, "Beta GbR", "Entnahme")]
        res = plan_all(booked_ledger(txs), self.cfg(), self.today)
        self.assertEqual((len(res.proposals), apart(res), gap(res)), (2, [], [0.0]))                     # proposed: counts as booked
        real = booked_ledger(txs).without_planned()
        res2 = plan_all(real, self.cfg(), self.today, hold={p.key for p in res.proposals})
        self.assertEqual((res2.proposals, apart(res2), gap(res2)), ([], [], [0.0]))                       # left out of this approval
        later = Seen(max(t["id"] for t in txs), self.today)                                              # fully automatically: older
        res3 = plan_all(booked_ledger(txs), self.cfg(), self.today, seen=later, auto=True)
        self.assertEqual((res3.proposals, apart(res3), gap(res3)), ([], [], [0.0]))
        # a start balance on one side: said, with the difference
        led = booked_ledger(txs)
        led.accounts[F.uid("gb.kap.a")].balance -= 300.0
        res = plan_all(led, self.cfg(), self.today)
        self.assertEqual(apart(res), [i18n.tr("s_spiegel_saldo") % ("Beteiligung an Beta GbR", "Kapitalkonto A", "300,00 €")])
        self.assertEqual(gap(res), [-300.0])
        # a mirrored booking turned down ("Don't book"): the balances differ by it -- said (nothing is mirrored for it)
        refused = next(p.key for p in plan_all(booked_ledger(txs), self.cfg(), self.today).proposals if p.amount == -1200.0)
        res = plan_all(booked_ledger(txs), dict(self.cfg(), not_book=[{"key": refused}]), self.today)
        self.assertEqual(([p.amount for p in res.proposals], gap(res)), ([5000.0], [1200.0]))
        self.assertEqual(apart(res), [i18n.tr("s_spiegel_saldo") % ("Beteiligung an Beta GbR", "Kapitalkonto A", "1.200,00 €")])
        # value adjustments of a participation are no mirrored bookings: left out of the comparison
        val = F.tx("priv.bet.gb", date(2026, 10, 31), 750.0, "Beta GbR", "Anteilswertanpassung · #kontor-wert-20261031-1")
        res = plan_all(booked_ledger(txs + [val]), self.cfg(), self.today)
        self.assertEqual((len(res.proposals), apart(res), gap(res)), (2, [], [0.0]))
        # waiting for its credit: counts as booked
        mine = F.tx("priv.bet.gb", date(2026, 9, 30), 4000.0, "Beta GbR", "Einlage von Hand")
        res = plan_all(booked_ledger(self.paid(date(2026, 9, 30), None) + [mine]), self.cfg(), date(2026, 10, 2))
        self.assertEqual((res.preview[0]["waiting"], apart(res), gap(res)), (1, [], [0.0]))
        # a bank account on one side (mirrored one way only): no comparison
        one = dict(self.cfg(), account_mirrors=[{"a": F.uid("priv.giro") + " | Giro", "b": F.uid("gb.kap.b") + " | K", "from_date": "all"}])
        res = plan_all(booked_ledger([F.tx("priv.giro", date(2026, 10, 1), -80.0, "x", "Gebühr")]), one, self.today)
        self.assertEqual((res.preview[0]["direction"], apart(res), gap(res)), ("to_b", [], [None]))
        # written: nothing proposed, nothing said
        res = plan_all(booked_ledger(txs), self.cfg(), self.today)
        done = booked_ledger(txs).without_planned()
        for p in res.proposals:
            done.post(p.account_uuid, p.booking_date, p.amount, p.payee, p.purpose)
        written = done.without_planned(keep=[p.key for p in res.proposals])
        again = plan_all(written.fork(), self.cfg(), self.today)
        self.assertEqual((again.proposals, again.warnings, gap(again)), ([], [], [0.0]))


class CounterTests(unittest.TestCase):
    """Counter bookings ("Gegenbuchungen"): a payment of one account with one of the other side's IBANs gets its counter booking
    in an offline account -- the opposite amount on its day, its mark #kontor-gb-<payment> -- only ever proposed, never booked
    on its own; one in the target already (by its mark, by hand, mirrored there) is enough. Both ends of a payment between two
    areas with a counter rule each and a mirror between the two targets: the one approved is mirrored, the other's proposal goes."""
    today = date(2026, 11, 4)
    GIRO, KK = "DE02120300000000202051", "DE02701500000000594938"          # Hausbank Giro (yours), Beta's Kontokorrent
    PARTNER = ["DE02100100100006820101", "DE02100100100006820102"]          # your partner's two accounts (not in MoneyMoney)

    @staticmethod
    def ref(key, name):
        return F.uid(key) + " | " + name

    def mine_priv(self, **over):
        return dict({"account": self.ref("priv.giro", "Hausbank Giro"), "ibans": [self.KK], "target": self.ref("priv.bet.gb", "Beteiligung an Beta GbR"),
                     "direction": "both", "from_date": "2026-01-01"}, **over)

    def mine_gb(self, **over):
        return dict({"account": self.ref("gb.kk", "Stadtbank Kontokorrent"), "ibans": [self.GIRO], "target": self.ref("gb.kap.a", "Kapitalkonto A"),
                     "direction": "both", "from_date": "2026-01-01"}, **over)

    def partner(self, **over):
        return dict({"account": self.ref("gb.kk", "Stadtbank Kontokorrent"), "ibans": ["de02 1001 0010 0006 8201 01", self.PARTNER[1]],
                     "target": self.ref("gb.kap.b", "Kapitalkonto B"), "direction": "both", "from_date": "2026-01-01"}, **over)

    def cfg(self, counters, mirror=False, **over):
        extra = {"account_mirrors": [{"a": self.ref("priv.bet.gb", "Beteiligung an Beta GbR"), "b": self.ref("gb.kap.a", "Kapitalkonto A"),
                                      "from_date": "2026-01-01"}]} if mirror else {}
        return company_cfg(companies=[], counter_bookings=counters, **dict(extra, **over))

    @staticmethod
    def read_back(*props):
        """Proposals as MoneyMoney has them once written and read again: transactions with numbers of their own."""
        out = []
        for p in props:
            d = F.tx("priv.giro", p.booking_date, p.amount, p.payee, p.purpose, p.category)
            d["accountUuid"] = p.account_uuid
            out.append(d)
        return out

    def paid(self, out_day=date(2026, 9, 30), in_day=date(2026, 10, 2), amount=4000.0):
        """A transfer from your Giro to Beta's Kontokorrent: money out on one day, in on the other."""
        return [F.tx("priv.giro", out_day, -amount, "Beta GbR", "Einlage", "", self.KK), F.tx("gb.kk", in_day, amount, "Ich", "Einlage", "", self.GIRO)]

    @staticmethod
    def rows(res):
        return sorted((p.kind, p.account_uuid, p.booking_date, p.amount) for p in res.proposals)

    def test_a_partners_payments_get_their_counter_booking(self):
        """Contribution and withdrawal of your partner (two IBANs, typed with blanks and small letters): each its counter booking
        in his capital account, its text and the payment's counterparty; another IBAN or a payment before "Buchen ab": none.
        Kontor's mark in the text the sender wrote does not make a payment one of Kontor's bookings: its counter booking too,
        without that mark. Direction in or out: only those. "all": also the older ones."""
        txs = [F.tx("gb.kk", date(2026, 10, 1), 5000.0, "Hanna Beispiel", "Einlage Q4", "", self.PARTNER[0]),
               F.tx("gb.kk", date(2026, 10, 15), -1200.0, "Hanna Beispiel", "Entnahme", "", self.PARTNER[1]),
               F.tx("gb.kk", date(2026, 10, 16), 300.0, "Mieter", "Miete", "", "DE02300209000106531065"),
               F.tx("gb.kk", date(2025, 12, 30), 50.0, "Hanna Beispiel", "alt", "", self.PARTNER[0]),
               F.tx("gb.kk", date(2026, 10, 20), 70.0, "Hanna Beispiel", "Erstattung · #kontor-gk-1", "", self.PARTNER[0])]
        led = booked_ledger(txs)
        res = plan_all(led, self.cfg([self.partner()]), self.today)
        kb = F.uid("gb.kap.b")
        self.assertEqual(self.rows(res), [("counter", kb, date(2026, 10, 1), -5000.0), ("counter", kb, date(2026, 10, 15), 1200.0),
                                          ("counter", kb, date(2026, 10, 20), -70.0)])
        last = max(res.proposals, key=lambda p: p.booking_date)
        self.assertEqual(last.purpose, "Erstattung · Gegenbuchung zu Stadtbank Kontokorrent · " + COUNTER_TAG + str(txs[4]["id"]))
        first = min(res.proposals, key=lambda p: p.booking_date)
        self.assertEqual(first.tag, COUNTER_TAG + str(txs[0]["id"])); self.assertEqual(first.payee, "Hanna Beispiel")
        self.assertEqual(first.purpose, "Einlage Q4 · Gegenbuchung zu Stadtbank Kontokorrent · " + first.tag)
        self.assertEqual(res.warnings, [])
        self.assertEqual([(p["kind"], p["open"], p["done"]) for p in res.preview], [("counter", 3, 0)])
        for way, want in (("in", [5000.0, 70.0]), ("out", [-1200.0])):
            got = plan_all(booked_ledger(txs), self.cfg([self.partner(direction=way)]), self.today)
            self.assertEqual([-p.amount for p in got.proposals], want, way)
        got = plan_all(booked_ledger(txs), self.cfg([self.partner(from_date="all")]), self.today)
        self.assertEqual(sorted(p.booking_date for p in got.proposals), [date(2025, 12, 30), date(2026, 10, 1), date(2026, 10, 15), date(2026, 10, 20)])
        # with its category; "Don't book" one: only the others
        got = plan_all(booked_ledger(txs), self.cfg([self.partner(category="Einlagen")], not_book=[{"key": first.key}]), self.today)
        self.assertEqual([(p.amount, p.category) for p in got.proposals], [(1200.0, "Einlagen"), (-70.0, "Einlagen")])

    def test_several_accounts_of_one_area(self):
        """One rule for several accounts: the payments of each with one of the IBANs get their counter booking in the one target,
        its text naming the account the payment is on; an account not in the rule: none. Unnamed, the rule is named by its
        accounts. One booked by hand in the target covers one payment, whichever account it is on. The same accounts twice or
        in another order: the same rule; "account" (a rule from before several): its one account."""
        import core
        import i18n
        d1 = self.ref("gb.d1", "Darlehen Beta fest")
        txs = [F.tx("gb.kk", date(2026, 10, 1), 5000.0, "Hanna Beispiel", "Einlage", "", self.PARTNER[0]),
               F.tx("gb.d1", date(2026, 10, 5), -800.0, "", "Tilgung für Hanna", "", self.PARTNER[1]),
               F.tx("gb.d1", date(2026, 10, 9), 250.0, "Hanna Beispiel", "Rückzahlung", "", self.PARTNER[0]),
               F.tx("gb.d2", date(2026, 10, 6), 900.0, "Hanna Beispiel", "anderes Darlehen", "", self.PARTNER[0]),
               F.tx("gb.kap.b", date(2026, 10, 11), -250.0, "Hanna Beispiel", "von Hand", "")]
        rule = self.partner(accounts=[self.partner()["account"], d1, d1.split(" | ")[0]])
        del rule["account"]
        res = plan_all(booked_ledger(txs), self.cfg([rule]), self.today)
        kb = F.uid("gb.kap.b")
        self.assertEqual(self.rows(res), [("counter", kb, date(2026, 10, 1), -5000.0), ("counter", kb, date(2026, 10, 5), 800.0)])
        by_day = {p.booking_date: p for p in res.proposals}
        self.assertEqual(by_day[date(2026, 10, 1)].purpose, "Einlage · Gegenbuchung zu Stadtbank Kontokorrent · " + COUNTER_TAG + str(txs[0]["id"]))
        self.assertEqual(by_day[date(2026, 10, 5)].purpose, "Tilgung für Hanna · Gegenbuchung zu Darlehen Beta fest · " + COUNTER_TAG + str(txs[1]["id"]))
        self.assertEqual(by_day[date(2026, 10, 5)].payee, "Beta GbR")          # no counterparty: who owns the account it is on
        self.assertEqual({p.rule for p in res.proposals}, {i18n.tr("s_regel_gegenbuchung") % "Stadtbank Kontokorrent, Darlehen Beta fest"})
        self.assertEqual([(p["open"], p["done"], p["accounts"]) for p in res.preview], [(2, 1, [F.uid("gb.kk"), F.uid("gb.d1")])])
        self.assertEqual(res.warnings, [])
        # the amounts add up: what the payments of both accounts moved is what the target gets (proposed and by hand)
        paid = sum(t["amount"] for t in txs[:3])
        self.assertEqual(round(-sum(p.amount for p in res.proposals) + 250.0, 2), round(paid, 2))
        # one way only: across both accounts
        got = plan_all(booked_ledger(txs), self.cfg([dict(rule, direction="out")]), self.today)
        self.assertEqual([(p.booking_date, p.amount) for p in got.proposals], [(date(2026, 10, 5), 800.0)])
        # as saved: a list, each account once; the one "account" of an old rule: a list of one
        self.assertEqual(core.merged_config(self.cfg([rule]))["counter_bookings"][0]["accounts"], [self.partner()["account"], d1])
        old = core.merged_config(self.cfg([self.partner()]))["counter_bookings"][0]
        self.assertEqual((old["accounts"], "account" in old), ([self.partner()["account"]], False))
        self.assertEqual(self.rows(plan_all(booked_ledger(txs), self.cfg([self.partner()]), self.today)), [("counter", kb, date(2026, 10, 1), -5000.0)])
        led = booked_ledger(txs)
        self.assertEqual([f for f in core.check_config(led, [], core.merged_config(self.cfg([rule]))) if f["severity"] != "ok"], [])

    def test_several_accounts_one_gone_or_wrong(self):
        """An account of the rule gone from MoneyMoney: said, the others' payments still get theirs; another currency than the
        target: said, nothing for its payments (Kontor does not convert), the others' still; the target one of the accounts: said,
        nothing at all. Two rules: one IBAN of one way on one account in both is one too many -- also where one rule has several."""
        import core
        import i18n
        d1 = self.ref("gb.d1", "Darlehen Beta fest")
        txs = [F.tx("gb.kk", date(2026, 10, 1), 5000.0, "Hanna Beispiel", "Einlage", "", self.PARTNER[0]),
               F.tx("gb.d1", date(2026, 10, 5), -800.0, "Hanna Beispiel", "Tilgung", "", self.PARTNER[1])]
        gone = "0000dead | Altes Konto"
        res = plan_all(booked_ledger(txs), self.cfg([dict(self.partner(), accounts=[gone, self.partner()["account"]])]), self.today)
        self.assertEqual([p.amount for p in res.proposals], [-5000.0])
        self.assertEqual(len(res.warnings), 1); self.assertTrue(res.warnings[0].startswith(i18n.tr("s_regel_gegenbuchung") % "Stadtbank Kontokorrent" + ": "))
        led = booked_ledger(txs)
        led.accounts[F.uid("gb.d1")].currency = "USD"
        both = self.cfg([dict(self.partner(), accounts=[self.partner()["account"], d1])])
        res = plan_all(led, both, self.today)
        n = i18n.tr("s_regel_gegenbuchung") % "Stadtbank Kontokorrent, Darlehen Beta fest"
        self.assertEqual(([p.amount for p in res.proposals], res.warnings), ([-5000.0], [i18n.tr("s_gb_waehrung") % n]))
        self.assertIn(("warning", i18n.tr("s_gb_waehrung") % n), [(f["severity"], f["text"]) for f in core.check_config(led, [], core.merged_config(both))])
        selbst = self.cfg([dict(self.partner(), accounts=[self.partner()["account"], self.partner()["target"]])])
        res = plan_all(booked_ledger(txs), selbst, self.today)
        n = i18n.tr("s_regel_gegenbuchung") % "Stadtbank Kontokorrent, Kapitalkonto B"
        self.assertEqual((res.proposals, res.warnings), ([], [i18n.tr("s_gb_selbst") % n]))
        self.assertIn(("error", i18n.tr("s_gb_selbst") % n), [(f["severity"], f["text"]) for f in core.check_config(booked_ledger(txs), [], core.merged_config(selbst))])
        two = self.cfg([dict(self.partner(), accounts=[self.partner()["account"], d1]),
                        self.partner(account=d1, ibans=[self.PARTNER[1]], target=self.ref("gb.kap.a", "Kapitalkonto A"))])
        self.assertIn(("error", i18n.tr("s_gb_ueberschneidung") % (i18n.tr("s_regel_gegenbuchung") % "Darlehen Beta fest", self.PARTNER[1])),
                      [(f["severity"], f["text"]) for f in core.check_config(booked_ledger(txs), [], core.merged_config(two))])
        # a package: the same accounts (in another order) into the same target are the same rule
        cur = core.merged_config(self.cfg([dict(self.partner(), accounts=[self.partner()["account"], d1])]))
        pkg = core.export_package(core.merged_config(self.cfg([dict(self.partner(direction="in"), accounts=[d1, self.partner()["account"]])])), "Test", ledger=led)
        got = core.import_package(cur, pkg, led, "merge")[0]["counter_bookings"]
        self.assertEqual([(sorted(a.split(" | ")[0] for a in rules_counter_accounts(c)), c["direction"]) for c in got],
                         [(sorted([F.uid("gb.kk"), F.uid("gb.d1")]), "in")])

    def test_never_booked_on_its_own(self):
        """Booking fully automatically books what is new -- never a counter booking: planned with auto, nothing (it waits for your
        approval; the plan without auto shows it); as run_once decides it (wanted), a counter booking is never one it books."""
        txs = [F.tx("gb.kk", date(2026, 10, 1), 5000.0, "Hanna Beispiel", "Einlage", "", self.PARTNER[0])]
        seen = Seen(min(t["id"] for t in txs) - 1, date(2026, 9, 30))
        auto = plan_all(booked_ledger(txs), self.cfg([self.partner()]), self.today, seen=seen, auto=True)
        self.assertEqual(auto.proposals, []); self.assertEqual(auto.preview[0]["open"], 1)
        shown = plan_all(booked_ledger(txs), self.cfg([self.partner()]), self.today, seen=seen)
        self.assertEqual([(p.kind, p.retro, p.note) for p in shown.proposals], [("counter", False, "")])        # new, no note -- and still not booked
        import inspect
        import core
        self.assertIn('p.kind != "counter"', inspect.getsource(core.run_once))

    def test_what_has_its_counter_booking(self):
        """By its mark (written: kept until read back, then with its number), by hand up to COUNTER_DAYS away (the nearest, each
        booking for one payment only), not further; Kontor's mark changed there, gone, twice: a note, nothing proposed again."""
        pay = [F.tx("gb.kk", date(2026, 10, 1), 5000.0, "Hanna Beispiel", "Einlage", "", self.PARTNER[0]),
               F.tx("gb.kk", date(2026, 10, 8), 5000.0, "Hanna Beispiel", "Einlage", "", self.PARTNER[0])]
        cfg = self.cfg([self.partner()])
        led = booked_ledger(pay)
        res = plan_all(led, cfg, self.today)
        self.assertEqual(len(res.proposals), 2)
        written = led.without_planned(keep=[p.key for p in res.proposals])
        again = plan_all(written.fork(), cfg, self.today)
        self.assertEqual((again.proposals, again.warnings, again.preview[0]["done"]), ([], [], 2))
        back = self.read_back(*res.proposals)
        again = plan_all(booked_ledger(pay + back), cfg, self.today)
        self.assertEqual((again.proposals, again.warnings), ([], []))
        # by hand: one booking 3 days after the first covers one payment (the nearest), the other is proposed
        hand = [F.tx("gb.kap.b", date(2026, 10, 4), -5000.0, "Hanna", "Einlage von Hand")]
        got = plan_all(booked_ledger(pay + hand), cfg, self.today)
        self.assertEqual([p.booking_date for p in got.proposals], [date(2026, 10, 8)]); self.assertEqual(got.preview[0]["done"], 1)
        far = [F.tx("gb.kap.b", date(2026, 9, 22), -5000.0, "Hanna", "zu früh")]             # 9 days before: another one
        self.assertEqual(len(plan_all(booked_ledger(pay + far), cfg, self.today).proposals), 2)
        other = [F.tx("gb.kap.b", date(2026, 10, 2), -4999.0, "Hanna", "anderer Betrag")]
        self.assertEqual(len(plan_all(booked_ledger(pay + other), cfg, self.today).proposals), 2)
        # changed in MoneyMoney (another amount), its payment gone, twice: said -- nothing proposed again
        import i18n
        first = min(res.proposals, key=lambda p: p.booking_date)
        changed = self.read_back(*res.proposals)
        for d in changed:
            if first.tag in d["purpose"]:
                d["amount"] = -4999.0
        got = plan_all(booked_ledger(pay + changed), cfg, self.today)
        self.assertEqual(got.proposals, [])
        self.assertEqual(got.warnings, [i18n.tr("s_gb_geaendert") % ("Kapitalkonto B", "01.10.2026", "−4.999,00 €", "Stadtbank Kontokorrent", "01.10.2026", "5.000,00 €")])
        got = plan_all(booked_ledger(pay[1:] + back), cfg, self.today)
        self.assertEqual(got.proposals, [])
        self.assertEqual(got.warnings, [i18n.tr("s_gb_original_weg") % ("Kapitalkonto B", "01.10.2026", "−5.000,00 €")])
        twice = back + self.read_back(first)
        got = plan_all(booked_ledger(pay + twice), cfg, self.today)
        self.assertEqual(got.proposals, [])
        self.assertEqual(got.warnings, [i18n.tr("s_gb_doppelt") % ("Kapitalkonto B", "01.10.2026", "−5.000,00 €")])

    def test_booked_ids_for_the_transactions_page(self):
        """What a rule counts as booked, by number for "Umsätze & Belege": what is in MoneyMoney -- by hand and read back, newest
        first, each once; written and not read back yet: with the number Kontor gave it meanwhile (below 1, as the list there
        has it); not what is planned in this run (a mirror's proposal a counter booking counts as there); at most the newest
        BOOKED_IDS."""
        import rules
        pay = [F.tx("gb.kk", date(2026, 10, 1), 5000.0, "Hanna Beispiel", "Einlage", "", self.PARTNER[0]),
               F.tx("gb.kk", date(2026, 10, 8), 5000.0, "Hanna Beispiel", "Einlage", "", self.PARTNER[0]),
               F.tx("gb.kk", date(2026, 10, 20), -700.0, "Hanna Beispiel", "Entnahme", "", self.PARTNER[1])]
        hand = [F.tx("gb.kap.b", date(2026, 10, 4), -5000.0, "Hanna", "Einlage von Hand")]
        cfg = self.cfg([self.partner()])
        led = booked_ledger(pay + hand)
        res = plan_all(led, cfg, self.today)
        self.assertEqual(([p.booking_date for p in res.proposals], res.preview[0]["booked_ids"]), ([date(2026, 10, 8), date(2026, 10, 20)], [hand[0]["id"]]))
        written = led.without_planned(keep=[p.key for p in res.proposals])
        got = plan_all(written.fork(), cfg, self.today).preview[0]
        kept = sorted((t for t in written.transactions(F.uid("gb.kap.b")) if t.id < 1), key=lambda t: t.booking_date, reverse=True)
        self.assertEqual(([t.planned for t in kept], len(kept)), ([False, False], 2))
        self.assertEqual((got["booked"], got["booked_ids"]), (3, [kept[0].id, kept[1].id, hand[0]["id"]]))          # written, not read back
        back = self.read_back(*res.proposals)
        got = plan_all(booked_ledger(pay + hand + back), cfg, self.today).preview[0]
        self.assertEqual(got["booked_ids"], [back[1]["id"], back[0]["id"], hand[0]["id"]])
        self.assertEqual(got["booked_ids"], [t["id"] for t in sorted(back + hand, key=lambda d: d["bookingDate"], reverse=True)])
        self.assertEqual(rules.booked_ids(booked_ledger(pay + hand + back).transactions(F.uid("gb.kap.b")), limit=2), got["booked_ids"][:2])
        # a counter booking covered by a mirror's proposal of the same run: counted, but no number
        mine = [F.tx("priv.giro", date(2026, 9, 30), -4000.0, "Beta GbR", "Einlage", "", self.KK)]
        both = plan_all(booked_ledger(mine + [F.tx("gb.kk", date(2026, 10, 2), 4000.0, "Ich", "Einlage", "", self.GIRO)]),
                        self.cfg([self.mine_priv(), self.mine_gb()], mirror=True), self.today)
        for pv in both.preview:
            planned = [x for x in pv["booked_items"] if x["planned"]]
            self.assertEqual(len(pv["booked_ids"]), len(pv["booked_items"]) - len(planned), pv)

    def test_two_rules_never_twice(self):
        """Two rules of one account with the same IBAN into the same target (check_config says it): one proposal per payment;
        a booking by hand serves one payment of one rule only."""
        pay = [F.tx("gb.kk", date(2026, 10, 1), 5000.0, "Hanna Beispiel", "Einlage", "", self.PARTNER[0]),
               F.tx("gb.kk", date(2026, 10, 2), 5000.0, "Hanna Beispiel", "Einlage", "", self.PARTNER[1])]
        both = [self.partner(ibans=[self.PARTNER[0]]), self.partner(ibans=self.PARTNER)]
        res = plan_all(booked_ledger(pay), self.cfg(both), self.today)
        self.assertEqual(len(res.proposals), 2); self.assertEqual(len({p.key for p in res.proposals}), 2)
        hand = [F.tx("gb.kap.b", date(2026, 10, 1), -5000.0, "Hanna", "von Hand")]
        res = plan_all(booked_ledger(pay + hand), self.cfg(both), self.today)
        self.assertEqual([p.booking_date for p in res.proposals], [date(2026, 10, 2)])

    def test_approved_on_one_side_the_mirror_brings_the_other(self):
        """Your transfer from your Giro to the company: a counter rule on each end (your stake privately, your capital account in
        the company) and a mirror between the two targets. Both proposed; one approved -- written, it is held to the balances
        (no note) and the other still waits until it is read back; then the mirror brings it (on the day the money came in
        there) and the other proposal goes -- also booking fully automatically, where the mirror books on its own. Either side
        first; both approved at once: the mirror pairs them as the two ends of the transfer. Each time: the balances add up."""
        txs = self.paid()
        cfg = self.cfg([self.mine_priv(), self.mine_gb()], mirror=True)
        pb, ka = F.uid("priv.bet.gb"), F.uid("gb.kap.a")
        res = plan_all(booked_ledger(txs), cfg, self.today)
        self.assertEqual(self.rows(res), sorted([("counter", pb, date(2026, 9, 30), 4000.0), ("counter", ka, date(2026, 10, 2), -4000.0)]))
        self.assertEqual(res.warnings, [])
        gap = lambda r: [p["gap"] for p in r.preview if p["kind"] == "mirror"]
        mine = {p.account_uuid: p for p in res.proposals}
        for first, other, mirrored in ((pb, ka, (ka, date(2026, 10, 2), -4000.0)), (ka, pb, (pb, date(2026, 9, 30), 4000.0))):
            app = mine[first]
            # the approving run: the other held, this one written
            held = plan_all(booked_ledger(txs), cfg, self.today, hold={mine[other].key})
            self.assertEqual([p.key for p in held.proposals], [app.key])
            written = booked_ledger(txs).without_planned()
            written.post(app.account_uuid, app.booking_date, app.amount, app.payee, app.purpose)
            written = written.without_planned(keep=[app.key])
            left = plan_all(written.fork(), cfg, self.today)
            self.assertEqual([p.key for p in left.proposals], [mine[other].key]); self.assertEqual(left.warnings, []); self.assertEqual(gap(left), [0.0])
            # read back: the mirror brings the other side, the other counter booking goes
            seen = Seen(max(t["id"] for t in txs), self.today)
            back = txs + self.read_back(app)
            for auto in (False, True):
                got = plan_all(booked_ledger(back), cfg, self.today, seen=seen, auto=auto)
                self.assertEqual([(p.kind, p.account_uuid, p.booking_date, p.amount) for p in got.proposals], [("mirror",) + mirrored], auto)
                self.assertEqual(got.warnings, []); self.assertEqual(gap(got), [0.0])
                self.assertEqual([p["done"] for p in got.preview if p["kind"] == "counter" and p["target"] == other], [1])
            done = back + self.read_back(*got.proposals)
            end = plan_all(booked_ledger(done), cfg, self.today)
            self.assertEqual((end.proposals, end.warnings, gap(end)), ([], [], [0.0]))
        # both approved at once: the two ends of one transfer -- a pair for the mirror, nothing more
        both = txs + self.read_back(*res.proposals)
        end = plan_all(booked_ledger(both), cfg, self.today)
        self.assertEqual((end.proposals, end.warnings, gap(end)), ([], [], [0.0]))
        self.assertEqual([p["paare"] for p in end.preview if p["kind"] == "mirror"], [1])

    def test_the_nearest_payment_takes_the_booking(self):
        """A booking by hand in the target covers the payment nearest to it -- of all pairs the nearest first, every payment
        taking part (also one before "Buchen ab" or turned down): none takes the booking that is another's, else one day would
        get the amount twice and the other none."""
        kb = F.uid("gb.kap.b")
        pay = lambda d: F.tx("gb.kk", d, 500.0, "Hanna Beispiel", "Einlage", "", self.PARTNER[0])
        hand = lambda d: F.tx("gb.kap.b", d, -500.0, "Hanna Beispiel", "Einlage von Hand", "")
        # an older payment (before "Buchen ab") does not take the booking of the newer one
        txs = [pay(date(2026, 9, 28)), pay(date(2026, 10, 2)), hand(date(2026, 10, 2))]
        res = plan_all(booked_ledger(txs), self.cfg([self.partner(from_date="2026-10-01")]), self.today)
        self.assertEqual((self.rows(res), res.preview[0]["open"], res.preview[0]["done"]), ([], 0, 1))
        # ... nor the newer one the older's: the older has its own, the newer is proposed
        txs = [pay(date(2026, 9, 28)), hand(date(2026, 9, 28)), pay(date(2026, 10, 2))]
        res = plan_all(booked_ledger(txs), self.cfg([self.partner(from_date="2026-10-01")]), self.today)
        self.assertEqual(self.rows(res), [("counter", kb, date(2026, 10, 2), -500.0)])
        # both counting: the one of 03.10. has its booking, the one of 29.09. is proposed on its own day
        txs = [pay(date(2026, 9, 29)), pay(date(2026, 10, 3)), hand(date(2026, 10, 3))]
        res = plan_all(booked_ledger(txs), self.cfg([self.partner()]), self.today)
        self.assertEqual(self.rows(res), [("counter", kb, date(2026, 9, 29), -500.0)]); self.assertEqual(res.proposals[0].note, "")
        # turned down: nothing for the other either (it has its booking)
        res = plan_all(booked_ledger(txs), self.cfg([self.partner()], not_book=[{"key": res.proposals[0].key}]), self.today)
        self.assertEqual(self.rows(res), [])
        # the same amount every few days, the bookings by hand a day later each: each its own, the last one proposed
        txs = [pay(date(2026, 10, d)) for d in (1, 4, 7, 10)] + [hand(date(2026, 10, d)) for d in (2, 5, 8)]
        res = plan_all(booked_ledger(txs), self.cfg([self.partner()]), self.today)
        self.assertEqual(self.rows(res), [("counter", kb, date(2026, 10, 10), -500.0)])

    def test_a_payment_entered_anew(self):
        """MoneyMoney replaced a payment (a new number, the same amount, up to 3 days away): the counter booking of the old one
        counts for it -- no second proposal, no note. Gone without a new one: a note, nothing proposed (Kontor deletes
        nothing); one further away is another payment: proposed, and the old counter booking has no payment."""
        kb = F.uid("gb.kap.b")
        pay = lambda d: F.tx("gb.kk", d, 5000.0, "Hanna Beispiel", "Einlage", "", self.PARTNER[0])
        old = pay(date(2026, 10, 1))
        written = self.read_back(*plan_all(booked_ledger([old]), self.cfg([self.partner()]), self.today).proposals)
        self.assertEqual(len(written), 1)
        for day in (date(2026, 10, 1), date(2026, 10, 4)):
            res = plan_all(booked_ledger([pay(day)] + written), self.cfg([self.partner()]), self.today)
            self.assertEqual((self.rows(res), res.warnings, res.preview[0]["done"]), ([], [], 1), day)
        res = plan_all(booked_ledger(written), self.cfg([self.partner()]), self.today)
        self.assertEqual(self.rows(res), []); self.assertEqual(len(res.warnings), 1); self.assertIn("01.10.2026", res.warnings[0])
        res = plan_all(booked_ledger([pay(date(2026, 10, 9))] + written), self.cfg([self.partner()]), self.today)
        self.assertEqual(self.rows(res), [("counter", kb, date(2026, 10, 9), -5000.0)])
        self.assertEqual(len(res.warnings), 1); self.assertIn("01.10.2026", res.warnings[0])
        # two rules into one target: one note, not one per rule
        two = [self.partner(ibans=[self.PARTNER[0]], direction="in"), self.partner(ibans=[self.PARTNER[1]])]
        self.assertEqual(len(plan_all(booked_ledger(written), self.cfg(two), self.today).warnings), 1)

    def test_far_apart_named_at_the_proposal(self):
        """A booking of the amount in the target that no payment took, more than 7 days away: no counter booking (the money of
        a weekly payment is the same amount, another one), but the proposal names it to check -- also both ends of your
        transfer more than 7 days apart, approved on one side and mirrored to the other; further than 31 days: nothing said."""
        ka, pb = F.uid("gb.kap.a"), F.uid("priv.bet.gb")
        pay = F.tx("gb.kk", date(2026, 10, 9), 4000.0, "Ich", "Einlage", "", self.GIRO)
        for day, said in ((date(2026, 10, 1), True), (date(2026, 9, 7), False)):
            hand = F.tx("gb.kap.a", day, -4000.0, "Ich", "Einlage von Hand", "")
            res = plan_all(booked_ledger([pay, hand]), self.cfg([self.mine_gb()]), self.today)
            self.assertEqual(self.rows(res), [("counter", ka, date(2026, 10, 9), -4000.0)])
            self.assertEqual(day.strftime("%d.%m.%Y") in res.proposals[0].note, said, day)
        # both ends of a transfer 8 days apart, a counter rule on each and a mirror between: yours approved, the mirror books it
        # into the GbR; its own proposal stays, naming that booking
        txs = self.paid(out_day=date(2026, 10, 1), in_day=date(2026, 10, 9))
        cfg = self.cfg([self.mine_priv(), self.mine_gb()], mirror=True)
        mine = [p for p in plan_all(booked_ledger(txs), cfg, self.today).proposals if p.account_uuid == pb]
        back = txs + self.read_back(*mine)
        got = plan_all(booked_ledger(back), cfg, self.today)
        mirrored = [p for p in got.proposals if p.kind == "mirror"]
        self.assertEqual([(p.account_uuid, p.amount) for p in mirrored], [(ka, -4000.0)])
        back += self.read_back(*mirrored)
        got = plan_all(booked_ledger(back), cfg, self.today)
        self.assertEqual(self.rows(got), [("counter", ka, date(2026, 10, 9), -4000.0)])
        self.assertIn(mirrored[0].booking_date.strftime("%d.%m.%Y"), got.proposals[0].note)

    def test_settings_checked(self):
        """check_config: an IBAN missing or wrong, the target a bank account or booked by a loan or participation (a mirror's side
        is fine: that is what they are for), the same account twice, a rule without its accounts, one IBAN in two rules of an
        account, an IBAN a loan of that account recognises too. merged_config: IBANs as compared (no blanks, capitals), one
        way of three."""
        import core
        import i18n
        led = booked_ledger([])
        check = lambda cs, **over: [(f["severity"], f["text"]) for f in core.check_config(led, [], core.merged_config(self.cfg(cs, **over)))
                                    if f["severity"] != "ok" and "Gegenbuchung" in f["text"]]
        n = i18n.tr("s_regel_gegenbuchung") % "Stadtbank Kontokorrent"
        self.assertEqual(check([self.partner()]), [])
        self.assertEqual(check([self.mine_priv(), self.mine_gb()], mirror=True), [])
        self.assertEqual(check([self.partner(ibans=[])]), [("error", i18n.tr("s_gb_iban_fehlt") % n)])
        self.assertEqual(check([self.partner(ibans=["DE02 7015"])]), [("error", i18n.tr("s_gb_keine_iban") % (n, "DE027015"))])
        self.assertEqual(check([self.partner(target=self.ref("gb.kk", "Stadtbank Kontokorrent"))]),
                         [("error", i18n.tr("s_s_s_hat_eine_bankanbindung") % (i18n.tr("s_regel_gegenbuchung") % "1", led.accounts[F.uid("gb.kk")].path)),
                          ("error", i18n.tr("s_gb_selbst") % n)])
        self.assertEqual(check([{"account": "", "target": self.ref("gb.kap.b", "Kapitalkonto B"), "ibans": self.PARTNER}]), [("error", i18n.tr("s_gb_fehlt") % "1")])
        loan = self.cfg([self.partner(target=self.ref("ga.vd", "Verkäuferdarlehen"))], loans=[loan_cfg()])
        self.assertIn(("error", i18n.tr("s_konto_s_mehrfach_ziel") % (led.accounts[F.uid("ga.vd")].path, "Verkäuferdarlehen", n)),
                      [(f["severity"], f["text"]) for f in core.check_config(led, [], core.merged_config(loan))])
        stake = company_cfg(counter_bookings=[self.mine_priv(target=self.ref("priv.bet.ga", "Beteiligung an Alpha GbR"))])
        self.assertIn(i18n.tr("s_konto_s_mehrfach_ziel") % (led.accounts[F.uid("priv.bet.ga")].path, "Alpha GbR", i18n.tr("s_regel_gegenbuchung") % "Hausbank Giro"),
                      [f["text"] for f in core.check_config(led, [], core.merged_config(stake))])
        self.assertEqual(check([self.partner(), self.partner(ibans=[self.PARTNER[1]], direction="out", target=self.ref("gb.kap.a", "Kapitalkonto A"))]),
                         [("error", i18n.tr("s_gb_ueberschneidung") % (n, self.PARTNER[1]))])
        self.assertEqual(check([self.partner(ibans=[self.PARTNER[0]], direction="in"), self.partner(ibans=[self.PARTNER[0]], direction="out")]), [])
        lent = self.cfg([self.partner(ibans=[F.SELLER_IBAN])], loans=[loan_cfg(source_accounts=[self.ref("gb.kk", "Stadtbank Kontokorrent")])])
        self.assertIn(("warning", i18n.tr("s_gb_darlehen") % (n, F.SELLER_IBAN, "Verkäuferdarlehen")),
                      [(f["severity"], f["text"]) for f in core.check_config(led, [], core.merged_config(lent))])
        grp = plan_all(booked_ledger([]), self.cfg([self.partner(target=self.ref("priv.liq", "Liquidität"))]), self.today)
        self.assertEqual(grp.warnings, [i18n.tr("s_s_s_ist_eine_gruppe") % (n, "Liquidität")])          # (the target: named so)
        # a package added to the rules ("Ergänzen"): the same account into the same target is the same rule, the others stay
        cur = core.merged_config(self.cfg([self.partner(), self.mine_gb()]))
        pkg = core.export_package(core.merged_config(self.cfg([])), "Test", ledger=led)
        self.assertEqual(len(core.import_package(cur, pkg, led, "merge")[0]["counter_bookings"]), 2)
        pkg = core.export_package(core.merged_config(self.cfg([self.partner(direction="in"), self.mine_priv()])), "Test", ledger=led)
        got = core.import_package(cur, pkg, led, "merge")[0]["counter_bookings"]
        self.assertEqual([(c["accounts"][0].split(" | ")[0], c["target"].split(" | ")[0], c["direction"]) for c in got],
                         [(F.uid("gb.kk"), F.uid("gb.kap.b"), "in"), (F.uid("gb.kk"), F.uid("gb.kap.a"), "both"), (F.uid("priv.giro"), F.uid("priv.bet.gb"), "both")])
        got = core.merged_config({"counter_bookings": [dict(self.partner(), direction="quer", ibans=["de02 1001 0010 0006 8201 01", 7, ""]), "kaputt"]})
        self.assertEqual(got["counter_bookings"], [{"accounts": [self.partner()["account"]], "target": self.partner()["target"], "ibans": [self.PARTNER[0]],
                                                    "direction": "both", "from_date": "2026-01-01"}])

    def test_a_payment_before_one_rules_day_is_left_to_the_other(self):
        """Two rules into one target, the first only from October on: the payment of September is the second's to ask for."""
        for cs in ([self.partner(from_date="2026-10-01"), self.partner(from_date="2026-08-01")], [self.partner(from_date="2026-08-01"), self.partner(from_date="2026-10-01")]):
            res = plan_all(booked_ledger([F.tx("gb.kk", date(2026, 9, 1), 5000.0, "Hanna Beispiel", "Einlage", "", self.PARTNER[0])]), self.cfg(cs), self.today)
            self.assertEqual(self.rows(res), [("counter", F.uid("gb.kap.b"), date(2026, 9, 1), -5000.0)])

    def test_a_booking_without_its_payment_is_said_only_when_no_rule_has_it(self):
        """The payment came back under another number and is the second rule's now: its booking is paired there, nothing is said."""
        first = plan_all(booked_ledger([F.tx("gb.kk", date(2026, 10, 1), 5000.0, "Hanna Beispiel", "Einlage", "", self.PARTNER[0])]), self.cfg([self.partner()]), self.today)
        kept = self.read_back(*first.proposals)
        one, two = self.partner(ibans=[self.PARTNER[0]]), self.partner(ibans=[self.PARTNER[1]])
        again = F.tx("gb.kk", date(2026, 10, 1), 5000.0, "Hanna Beispiel", "Einlage", "", self.PARTNER[1])
        for cs in ([one, two], [two, one]):
            res = plan_all(booked_ledger([dict(again)] + [dict(k) for k in kept]), self.cfg(cs), self.today)
            self.assertEqual((res.proposals, [w for w in res.warnings if "Gegenbuchung vom" in w]), ([], []))
        res = plan_all(booked_ledger([dict(k) for k in kept]), self.cfg([one, two]), self.today)      # (gone for good: said once)
        self.assertEqual(len([w for w in res.warnings if "Gegenbuchung vom" in w]), 1)


class CapitalAccountRoleTests(unittest.TestCase):
    def test_capital_account_private_participation_company_debt(self):
        """An account named "Kapitalkonto": privately a participation (also empty, also of the type "Darlehenskonto"), in a
        company its debt to the partner."""
        from report import account_roles
        raw = F.accounts_raw({})
        for a in raw:
            if a["uuid"] == F.uid("priv.bet.ga"):
                a.update(name="Kapitalkonto Alpha GbR", type="Darlehenskonto", balance=[[0.0, "EUR"]])
        led = Ledger(accounts_from_export(raw), [])
        roles = account_roles(led, company_cfg())
        self.assertEqual(roles[F.uid("priv.bet.ga")], "participations")
        self.assertEqual(roles[F.uid("ga.kap.a")], "liabilities")
        for a in raw:                                       # also with a debit balance: yours is a participation
            if a["uuid"] == F.uid("priv.bet.ga"):
                a["balance"] = [[-500.0, "EUR"]]
        self.assertEqual(account_roles(Ledger(accounts_from_export(raw), []), company_cfg())[F.uid("priv.bet.ga")], "participations")
        # no company set up yet: a capital account with a debt stays a debt (as before)
        self.assertEqual(account_roles(Ledger(accounts_from_export(raw), []), {})[F.uid("ga.kap.a")], "liabilities")


class WritePathTests(unittest.TestCase):
    """Everything Kontor may do in MoneyMoney, in one place: new bookings in offline accounts (core.apply_proposals), the
    category of a transaction you assign (mm_categories.write). Nothing else -- no transfers, no comments, nothing deleted, nothing
    existing replaced."""

    class Rec:
        dry_run = False

        def __init__(self, txs=()):
            self.calls, self.txs = [], list(txs)

        def add_transaction(self, *a, **k):
            self.calls.append(("add",) + a)

        def set_transaction(self, tx_id, category=None):
            self.calls.append(("set", tx_id, category))

        def export_transactions(self, from_date, to_date=None, account=None):
            return [t for t in self.txs if t["accountUuid"] == account]

    def test_only_these_calls_exist(self):
        import re as _re
        import mm_bridge
        self.assertEqual(set(mm_bridge.ALLOWED_METHODS), {"exportAccounts", "exportCategories", "exportTransactions", "exportPortfolio",
                                                           "addTransaction", "setTransaction"})
        jxa = open(program.path("mm_bridge.jxa"), encoding="utf-8").read()
        allowed = set(_re.findall(r"(\w+): true", jxa.split("const ERLAUBT")[1].split("};")[0]))
        self.assertEqual(allowed, set(mm_bridge.ALLOWED_METHODS))
        for word in ("createBankTransfer", "createBatchTransfer", "createDirectDebit", "createBatchDirectDebit"):
            self.assertNotIn(word, allowed)
        found = {}
        for path in program.files("*.py"):
            name = os.path.basename(path)
            src = open(path, encoding="utf-8").read()
            for call in ("add_transaction", "set_transaction", "append_comment", "_call"):          # append_comment: gone
                n = len(_re.findall(r"\.%s\(" % call, src))
                if n:
                    found[(name, call)] = n
        self.assertEqual(found, {("core.py", "add_transaction"): 2,              # apply_proposals, write_by_hand (a booking you typed in)
                                 ("mm_categories.py", "set_transaction"): 1,     # the category you assign (write-back on)
                                 ("mm_bridge.py", "_call"): 8})

    def test_bookings_only_marked_once_and_into_offline_accounts(self):
        import core
        from rules import Proposal
        from mm_bridge import MoneyMoneyError
        tag = "#kontor-wert-20261104-1"
        there = F.tx("priv.bet.gb", date(2026, 11, 1), 5.0, "x", "da · #kontor-wert-20261101-1")
        led = make_ledger({}, [there])
        off, bank = led.accounts[F.uid("priv.bet.ga")], led.accounts[F.uid("priv.giro")]
        ok = Proposal("r", "value", off.uuid, off.path, date(2026, 11, 4), 12.5, "p", "Text · " + tag, "", tag)
        br = self.Rec()
        made = []
        self.assertEqual(core.apply_proposals(br, led, [ok], made), 1)
        self.assertEqual(br.calls, [("add", off.uuid, date(2026, 11, 4), "p", 12.5, "Text · " + tag, None)]); self.assertEqual(made, [ok])
        for bad in (Proposal("r", "value", bank.uuid, bank.path, date(2026, 11, 4), 1.0, "p", "x · " + tag, "", tag),       # a bank account
                    Proposal("r", "value", F.uid("priv"), "Privat", date(2026, 11, 4), 1.0, "p", "x · " + tag, "", tag),      # a group
                    Proposal("r", "value", off.uuid, off.path, date(2026, 11, 4), 1.0, "p", "ohne Markierung", "", tag),      # no mark in its text
                    Proposal("r", "value", off.uuid, off.path, date(2026, 11, 4), 1.0, "p", "x", "", ""),
                    Proposal("r", "value", off.uuid, off.path, date(2026, 11, 4), float("nan"), "p", "x · " + tag, "", tag)):
            br = self.Rec()
            with self.assertRaises(MoneyMoneyError):
                core.apply_proposals(br, led, [bad], [])
            self.assertEqual(br.calls, [])
        # its mark is in the account already, or no amount: nothing is written (never twice)
        twice = Proposal("r", "value", F.uid("priv.bet.gb"), "x", date(2026, 11, 1), 5.0, "p", "da · #kontor-wert-20261101-1", "", "#kontor-wert-20261101-1")       # there already
        zero = Proposal("r", "value", off.uuid, off.path, date(2026, 11, 4), 0.0, "p", "x · " + tag, "", tag)
        br = self.Rec(); made = []
        core.apply_proposals(br, led, [twice, zero, ok, ok], made)
        self.assertEqual(len(br.calls), 1); self.assertEqual(made, [ok])
        # a category only if MoneyMoney has it -- otherwise without one (its category tree is never touched), and a note
        cats = [{"name": "Zinsen", "path": "Finanzen\\Zinsen", "uuid": "u-1"}]
        a = Proposal("r", "interest", off.uuid, off.path, date(2026, 11, 4), -3.0, "p", "x · #kontor-zins-2026-10", "Zinsen", "#kontor-zins-2026-10")
        b = Proposal("r", "interest", off.uuid, off.path, date(2026, 11, 4), -3.0, "p", "x · #kontor-zins-2026-09", "Gibtsnicht", "#kontor-zins-2026-09")
        br = self.Rec(); notes = []
        core.apply_proposals(br, led, [a, b], [], None, None, cats, notes)
        self.assertEqual([c[-1] for c in br.calls], ["Zinsen", None]); self.assertEqual(len(notes), 1); self.assertIn("Gibtsnicht", notes[0])

    def test_a_booking_carries_its_mark_as_kontor_reads_it_back(self):
        """A booking text of your own with something right behind {tag} ("{tag}-VD"): MoneyMoney would hold another mark than the
        one Kontor looks for, so the booking would be made again with every approval -- refused before anything is written, and
        the check of the settings names the text."""
        import core
        import rules
        from rules import Proposal
        from mm_bridge import MoneyMoneyError
        led = make_ledger({}, [])
        off = led.accounts[F.uid("priv.bet.ga")]
        tag = "#kontor-zins-2026-01"
        for text in ("Zinsen 01/2026 " + tag + "-VD", "Zinsen " + tag + "9", tag + "x"):
            br = self.Rec()
            with self.assertRaises(MoneyMoneyError, msg=text):
                core.apply_proposals(br, led, [Proposal("r", "interest", off.uuid, off.path, date(2026, 1, 31), -3.0, "p", text, "", tag)], [])
            self.assertEqual(br.calls, [], text)
        br = self.Rec()                                      # the mark on its own, wherever it stands: booked
        core.apply_proposals(br, led, [Proposal("r", "interest", off.uuid, off.path, date(2026, 1, 31), -3.0, "p", tag + " · Zinsen (VD)", "", tag)], [])
        self.assertEqual(len(br.calls), 1)
        self.assertEqual([rules.mark_stands_alone(t) for t in ("Zinsen {month} · {tag}", "{tag} Zinsen", "Zinsen ({tag})", "Zinsen {month} {tag}-VD",
                                                                "{tag}{month}", "Zinsen {month}", "")], [True, True, True, False, False, False, False])
        found = lambda text: [f for f in core.check_config(make_ledger({"ga.vd": -1200000.0}, []), [], core.merged_config(
            {"loans": [loan_cfg(booking={"interest_text": text})]})) if f["severity"] == "error"]
        self.assertEqual(found("Zinsen {month} · {tag}"), [])
        self.assertEqual([f["text"] for f in found("Zinsen {month} {tag}-VD")],
                         ["Darlehen „Verkäuferdarlehen“: Im Buchungstext „Zinsen {month} {tag}-VD“ muss {tag} für sich stehen (davor und danach ein "
                          "Leerzeichen) – sonst erkennt Kontor seine Buchung nicht wieder und bucht nichts."])

    def test_the_category_of_a_booking_is_one_moneymoney_has(self):
        """What goes to MoneyMoney as the category of a booking: a name or an id as they are, a path only if exactly that path is
        there (written MoneyMoney's way, however the settings write it) -- never a path that is not there because its last part
        is a category's name (MoneyMoney's tree is never touched). The check of the settings sees the same."""
        import core
        import mm_categories as M
        from rules import Proposal
        cats = M.with_paths([{"name": "Finanzen", "indentation": 0, "group": True, "uuid": "u-0"}, {"name": "Zinsen", "indentation": 1, "group": False, "uuid": "u-1"},
                             {"name": "Umbuchung", "indentation": 0, "group": False, "uuid": "u-2"}])
        led = make_ledger({"ga.vd": -1200000.0}, [])
        off = led.accounts[F.uid("priv.bet.ga")]
        for n, (given, sent) in enumerate((("Zinsen", "Zinsen"), ("Finanzen\\Zinsen", "Finanzen\\Zinsen"), ("Finanzen / Zinsen", "Finanzen\\Zinsen"),
                                           ("Finanzen › Zinsen", "Finanzen\\Zinsen"), ("u-1", "u-1"), ("Gibtsnicht\\Zinsen", None), ("Finanzen\\Gibtsnicht", None),
                                           ("Umbuchung\\Zinsen", None), ("Gibtsnicht", None))):
            self.assertEqual(M.booking_category(cats, given), sent, given)
            tag = "#kontor-zins-2026-%02d" % (n + 1)
            br = self.Rec(); notes = []
            core.apply_proposals(br, led, [Proposal("r", "interest", off.uuid, off.path, date(2026, 11, 4), -3.0, "p", "x · " + tag, given, tag)], [], None, None, cats, notes)
            self.assertEqual(([c[-1] for c in br.calls], len(notes)), ([sent], 0 if sent else 1), given)
            warned = [f for f in core.check_config(led, cats, core.merged_config({"loans": [loan_cfg(booking={"category_interest": given, "category_repayment": "Umbuchung"})]}))
                      if f["severity"] == "warning" and "Kategorie" in f["text"]]
            self.assertEqual(len(warned), 0 if sent else 1, given)
        self.assertIsNone(M.booking_category(cats, "")); self.assertIsNone(M.booking_category(None, "Zinsen"))

    # --- the category a booking rule books into: one of MoneyMoney's, never one of several -----------------------------------
    # a tree by folders: the same names below every property
    SAME = [("Muster GbR", 0, True, "u-g"), ("Objekt A", 1, True, "u-a"), ("Zinsen", 2, False, "u-az"), ("Miete", 2, False, "u-am"),
            ("Tilgung", 2, True, "u-at"), ("Bank", 3, False, "u-ab"), ("Objekt B", 1, True, "u-b"), ("Zinsen", 2, False, "u-bz"),
            ("Tilgung", 2, False, "u-bt"), ("Umbuchung", 0, False, "u-u")]

    @staticmethod
    def could(cats, sent):
        """Every category or folder MoneyMoney could take what Kontor sends for, however it reads it: an id, a name wherever it
        stands, a path from the top or from any folder -- all in its own writing."""
        import mm_categories as M
        own = lambda c, k: M.mm_text(c, k)
        return [c for c in cats if sent and (sent == c.get("uuid") or sent == own(c, "name") or sent == own(c, "path") or own(c, "path").endswith("\\" + sent))]

    def booked(self, cats, given):
        """What a booking with this setting sends to MoneyMoney, what the booking says about it and what the check of the
        settings says: (sent, the notes, the warnings)."""
        import core
        from rules import Proposal
        led = make_ledger({"ga.vd": -1200000.0}, [])
        off = led.accounts[F.uid("priv.bet.ga")]
        tag = "#kontor-zins-2026-01"
        br, notes = self.Rec(), []
        core.apply_proposals(br, led, [Proposal("r", "interest", off.uuid, off.path, date(2026, 11, 4), -3.0, "p", "x · " + tag, given, tag)], [], None, None, cats, notes)
        self.assertEqual(len(br.calls), 1, given)             # (the booking is made either way: at most without a category)
        warned = [f["text"] for f in core.check_config(led, cats, core.merged_config({"loans": [loan_cfg(booking={"category_interest": given, "category_repayment": None})]}))
                  if f["severity"] == "warning" and ("Kategorie" in f["text"] or "Gruppe" in f["text"])]
        return br.calls[0][-1], notes, warned

    def test_one_of_several_of_a_name_is_never_chosen(self):
        """Many categories have the same name ("Zinsen" below every property). A booking rule holds the whole path of the one
        you chose; a name alone, set before, counts only while one category has it. Else the booking goes without a category and
        both the booking and the settings say so -- never one of them by chance (MoneyMoney would take any for a name alone). A
        folder takes no booking. And what goes to MoneyMoney is a text it can read no other category from, else the id."""
        import mm_categories as M
        a, b = "Muster GbR\\Objekt A\\", "Muster GbR\\Objekt B\\"
        top = self.SAME + [("Zinsen", 0, False, "u-z")]
        twice = [("Haus", 0, True, "u-h"), ("Zinsen", 1, False, "u-1"), ("Zinsen", 1, False, "u-2")]
        within = [("A", 0, True, "u-x"), ("Zinsen", 1, False, "u-1"), ("X", 0, True, "u-y"), ("A", 1, True, "u-w"), ("Zinsen", 2, False, "u-2")]
        folder = [("Zinsen", 0, True, "u-f"), ("Bank", 1, False, "u-fb"), ("Haus", 0, True, "u-h"), ("Zinsen", 1, False, "u-1")]
        case = [("Zinsen", 0, False, "u-1"), ("A", 0, True, "u-a"), ("zinsen", 1, False, "u-x"), ("Haus", 0, True, "u-h"), ("Miete", 1, False, "u-2"), ("haus", 0, True, "u-h2"), ("Miete ", 1, False, "u-3")]
        marks = [("Steuern / Abgaben", 0, False, "u-s"), ("Steuern", 0, True, "u-f"), ("Abgaben", 1, False, "u-fa"), ("Haus", 0, True, "u-h"), ("Zins / Gebühr", 1, False, "u-zg")]
        for rows, given, meant, sent, many in (
                (self.SAME, "Zinsen", None, None, 2),                                          # two of the name: neither
                (self.SAME, a + "Zinsen", "u-az", a + "Zinsen", 1), (self.SAME, b + "Zinsen", "u-bz", b + "Zinsen", 1),
                (self.SAME, "Muster GbR / Objekt B / Zinsen", "u-bz", b + "Zinsen", 1), (self.SAME, "Muster GbR › Objekt A › Zinsen", "u-az", a + "Zinsen", 1),
                (self.SAME, "Miete", "u-am", "Miete", 1), (self.SAME, "Bank", "u-ab", "Bank", 1), (self.SAME, "Umbuchung", "u-u", "Umbuchung", 1),
                (self.SAME, "Tilgung", "u-bt", b + "Tilgung", 1),                              # (the other one is a folder; its name alone could be that)
                (self.SAME, "u-bz", "u-bz", "u-bz", 1),
                (self.SAME, "Objekt A\\Zinsen", None, None, 0), (self.SAME, "Objekt A", None, None, 0), (self.SAME, "Muster GbR\\Objekt A", None, None, 0),
                (self.SAME, "u-at", None, None, 0), (self.SAME, "Gibt es nicht", None, None, 0),
                (top, "Zinsen", None, None, 3),                                                 # a name alone: every category named so -- also the one at the top
                (top, "\\Zinsen", "u-z", "u-z", 1),                                             # the one at the top, said so: sent by its id (its name could be any)
                (self.SAME, "\\Umbuchung", "u-u", "Umbuchung", 1), (self.SAME, "\\Zinsen", None, None, 0), (self.SAME, "\\Miete", None, None, 0),
                (case, "Zinsen", "u-1", "u-1", 1), (case, "Haus\\Miete", "u-2", "u-2", 1),       # (capitals, blanks at the ends: MoneyMoney may not tell them apart)
                (top, a + "Zinsen", "u-az", a + "Zinsen", 1),
                (twice, "Haus\\Zinsen", None, None, 2), (twice, "Zinsen", None, None, 2), (twice, "u-2", "u-2", "u-2", 1),
                (within, "A\\Zinsen", "u-1", "u-1", 1),                                         # (another path ends on it: by its id)
                (within, "X\\A\\Zinsen", "u-2", "X\\A\\Zinsen", 1), (within, "Zinsen", None, None, 2),
                (folder, "Zinsen", "u-1", "Haus\\Zinsen", 1),                                   # a folder of the name takes no booking
                (folder, "Haus\\Zinsen", "u-1", "Haus\\Zinsen", 1), (folder, "u-f", None, None, 0),
                (marks, "Steuern / Abgaben", "u-s", "Steuern / Abgaben", 1),                    # a name set long ago, with Kontor's mark in it
                (marks, "Steuern\\Abgaben", "u-fa", "Steuern\\Abgaben", 1), (marks, "Zins / Gebühr", "u-zg", "Zins / Gebühr", 1), (marks, "Haus › Zins / Gebühr", "u-zg", "Haus\\Zins / Gebühr", 1)):
            cats = F.category_tree(rows)
            with self.subTest(given=given, rows=len(rows)):
                c, n = M.meant(cats, given)
                self.assertEqual((c and c["uuid"], n), (meant, many))
                self.assertEqual(M.booking_category(cats, given), sent)
                if sent:
                    self.assertEqual([x["uuid"] for x in self.could(cats, sent)], [meant], "MoneyMoney could read another one from it")
                got, notes, warned = self.booked(cats, given)
                self.assertEqual((got, len(notes), len(warned)), (sent, 0 if sent else 1, 0 if sent else 1))
                for text in notes + warned:                    # what is missing reads otherwise than what is there several times
                    self.assertEqual("mehrfach" in text, many > 1, text)
                    self.assertIn(given.lstrip("\\"), text)
        # no ids at all (a list read long ago): what cannot be told apart for MoneyMoney goes without -- said as "several"
        bare = F.category_tree([(n, d, g, "") for n, d, g, _ in within])
        self.assertEqual((M.meant(bare, "A\\Zinsen")[1], M.booking_category(bare, "A\\Zinsen"), M.booking_category(bare, "X\\A\\Zinsen")), (1, None, "X\\A\\Zinsen"))
        self.assertIn("mehrfach", self.booked(bare, "A\\Zinsen")[2][0])
        self.assertEqual((M.meant([], "Zinsen"), M.meant(None, "Zinsen"), M.meant(F.category_tree(self.SAME), "")), ((None, 0), (None, 0), (None, 0)))
        # what a loan books into while nothing is set ("Umbuchung", "Zinsen") is checked like what is set -- and the same names hold in the rule
        self.assertEqual(M.LOAN_CATEGORIES, {"category_repayment": plan_default("category_repayment"), "category_interest": plan_default("category_interest")})
        led = make_ledger({"ga.vd": -1200000.0}, [])
        warned = lambda cats, bk: [f["text"] for f in __import__("core").check_config(led, cats, __import__("core").merged_config({"loans": [loan_cfg(booking=bk)]})) if "Kategorie" in f["text"]]
        self.assertEqual(len(warned(F.category_tree(self.SAME), {})), 1)                       # "Zinsen": two of them
        self.assertEqual(len(warned(F.category_tree(top), {})), 1)                             # (three by now)
        self.assertEqual(warned(F.category_tree(self.SAME[-1:] + [("Zinsen", 0, False, "u-z")]), {}), [])
        self.assertEqual(warned(F.category_tree(self.SAME), {"category_interest": None, "category_repayment": None}), [])

    def test_a_propertys_own_category_is_a_folder(self):
        """What a property names as its own category is a folder, mostly: no booking goes there, so it is not asked which one of
        a name it is -- the check of the settings only says when MoneyMoney has none of the name at all."""
        import core
        import mm_categories as M
        cats = F.category_tree(self.SAME)
        led = make_ledger({"ga.vd": -1200000.0}, [])
        found = lambda cat: [f["text"] for f in core.check_config(led, cats, core.merged_config({"real_estate": [{"name": "Objekt A", "category": cat}]})) if "Kategorie" in f["text"]]
        self.assertEqual((found("Muster GbR\\Objekt A"), found("Muster GbR\\Objekt B\\Zinsen"), found("Muster GbR\\Objekt A\\Tilgung")), ([], [], []))
        self.assertEqual(len(found("Muster GbR\\Gibt es nicht")), 1)
        self.assertEqual([M.known(cats, x) for x in ("Objekt A", "Muster GbR\\Objekt A", "Zinsen", "u-at", "Gibt es nicht", "")], [True, True, True, True, False, False])

    def test_random_trees_of_same_names(self):
        """Any tree MoneyMoney could hold -- the same names below every folder, twice in one folder, a folder named like a
        category, names with Kontor's marks in them, rows without an id -- and every way a setting could name a category in it:
        what is meant is one category that takes bookings or none, and what goes to MoneyMoney is a text it can read no other
        category from, however it reads."""
        import mm_categories as M
        for seed in F.fuzz_seeds("Regelkategorie unter gleichen Namen"):
            rnd = random.Random(seed)
            with self.subTest(seed=seed), F.case(seed):
                cats = F.category_tree(F.category_rows(rnd))
                leaves = [c for c in cats if not c["group"]]
                held = lambda c: "\\".join(x.strip() for x in c["path"].split("\\"))
                mixed = list(cats); rnd.shuffle(mixed)
                for given in F.category_writings(cats):
                    c, n = M.meant(cats, given)
                    sent = M.booking_category(cats, given)
                    self.assertTrue(c is None or (n == 1 and any(c is x for x in leaves)), given)        # one that takes bookings, or none
                    self.assertTrue(n <= 1 or c is None, given)
                    if c is None:
                        self.assertIsNone(sent, given)
                    if sent is not None:
                        self.assertEqual([id(x) for x in self.could(cats, sent)], [id(c)], (given, sent))
                    # (how MoneyMoney lists them says nothing)
                    c2, n2 = M.meant(mixed, given)
                    self.assertEqual((c2 is c, n2, M.booking_category(mixed, given)), (True, n, sent), given)
                for c in leaves:
                    alone = [x for x in leaves if held(x) == held(c)]
                    # its whole path (at the top with the sign before it): this one -- or, with two of that path, neither
                    whole = c["path"] if "\\" in c["path"] else "\\" + c["path"]
                    self.assertEqual(M.meant(cats, whole), (c, 1) if len(alone) == 1 else (None, len(alone)), whole)
                    if c["uuid"]:
                        self.assertEqual(M.meant(cats, c["uuid"]), (c, 1))
                        self.assertEqual(M.booking_category(cats, c["uuid"]), c["uuid"])
                    # its name alone: the one category of the name, wherever it lies -- with several, none of them
                    named = [x for x in leaves if x["name"] == c["name"]]
                    if "\\" not in c["name"] and not any(x["uuid"] == c["name"] for x in leaves):
                        self.assertEqual(M.meant(cats, c["name"]), (named[0], 1) if len(named) == 1 else (None, len(named)), c["name"])
                for c in cats:
                    if c["group"]:                           # a folder takes no booking: neither by its id nor by its path
                        self.assertIsNone(M.booking_category(cats, c["uuid"]) if c["uuid"] else None)
                        self.assertFalse(M.meant(cats, c["path"])[0] is c)

    PLACES = ("loans", "loans", "account_mirrors", "counter_bookings", "companies")
    LOAN_KEYS = ("category_repayment", "category_interest")

    @classmethod
    def rules_of(cls, texts):
        """Settings whose booking rules hold these categories, one each, in turn in every place a rule holds one."""
        cfg = {"loans": [], "account_mirrors": [], "counter_bookings": [], "companies": [], "cashflow": {"positions": {"Zinsen": "x"}}}
        for i, t in enumerate(texts):
            k = i % len(cls.PLACES)
            cfg[cls.PLACES[k]].append({"name": "r%d" % i, "booking": {cls.LOAN_KEYS[k]: t, cls.LOAN_KEYS[1 - k]: None}} if k < 2 else {"name": "r%d" % i, "category": t})
        return cfg

    @classmethod
    def held(cls, cfg, n):
        """What those rules hold now, in the order they were given: [(its text, the id kept beside it or "")] -- kept as
        mm_categories.keep writes it: the id with the very text it was set for."""
        import mm_categories as M
        rules = {x["name"]: x for part in set(cls.PLACES) for x in cfg[part]}
        out = []
        for i in range(n):
            k, r = i % len(cls.PLACES), rules["r%d" % i]
            text, beside = (r["booking"][cls.LOAN_KEYS[k]], r["booking"].get(cls.LOAN_KEYS[k] + "_id")) if k < 2 else (r["category"], r.get("category_id"))
            assert not beside or beside == M.keep(M.kept(text, beside), text) != "", "an id is kept for another text than the rule holds: %r beside %r" % (beside, text)
            out.append((text, M.kept(text, beside)))
        assert sorted((v, u) for _d, _k, v, u in M.rule_categories(cfg)) == sorted(x for x in out if x[0] and x[0].strip()), "a place a rule holds a category in is not followed"
        return out

    def test_a_rules_category_follows_its_category(self):
        """A booking rule keeps the id of its category beside its text. From then on that category is it -- renamed, moved, with
        its old name given to another one, two that swapped their names --, from the tree as read alone: nothing of the tree
        before is needed, and following the same tree again changes nothing (a save that failed, Kontor ended in between). Its
        text is that category's whole path as it lies now -- never an id, never a name alone --, and a booking carries the text
        and the id. What means none or several stays as it is; a category deleted is never replaced by another one of its name."""
        import mm_categories as M
        a, b = "Muster GbR\\Objekt A\\", "Muster GbR\\Objekt B\\"
        old = F.category_tree(self.SAME)
        change = lambda **to: F.category_tree([(to.get(u, n), d, g, u) for n, d, g, u in self.SAME])
        follow = lambda cfg, tree: M.follow_rules(cfg, tree) or cfg
        pinned = lambda texts: follow(self.rules_of(texts), old)                       # (the first read: each rule gets its category's id)
        uid = lambda c: c and c["uuid"]

        def after(texts, new, first=True):
            """Those rules after `new` was read: (what each holds, the category each means -- by text and id, and by its text alone)."""
            cfg = follow(pinned(texts) if first else self.rules_of(texts), new)
            self.assertIsNone(M.follow_rules(cfg, new))                                # (the same again: nothing)
            now = self.held(cfg, len(texts))
            for t, u in now:                                                           # (the text alone: that one too, or several -- never another one)
                c, (alone, n) = M.meant(new, t, u)[0], M.meant(new, t)
                self.assertTrue(c is None or alone is c or (alone is None and n > 1), "the text alone says another one: %r" % t)
                self.assertTrue(c is None or t == M.rule_text(c, new), "a rule holds another text than its category's path: %r" % t)
                self.assertEqual(M.booking_category(new, t, u) is not None, c is not None, t)      # (booked into it, and only then)
            return [t for t, _u in now], [uid(M.meant(new, t, u)[0]) for t, u in now]
        # the first read: what says one category gets its id and its whole path (never a name alone from then on); none or several stays
        self.assertEqual(self.held(pinned([a + "Zinsen", "Miete", "u-am", "Zinsen", "Umbuchung", "Gibt es nicht", "Objekt A"]), 7),
                         [(a + "Zinsen", "u-az"), (a + "Miete", "u-am"), (a + "Miete", "u-am"), ("Zinsen", ""), ("\\Umbuchung", "u-u"), ("Gibt es nicht", ""), ("Objekt A", "")])
        # renamed: by path, by a name alone, by an id as its text
        new = change(**{"u-az": "Darlehenszinsen", "u-am": "Kaltmiete"})
        self.assertEqual(after([a + "Zinsen", "Miete", "u-am", b + "Zinsen", "Zinsen", "Umbuchung", "Gibt es nicht"], new),
                         ([a + "Darlehenszinsen", a + "Kaltmiete", a + "Kaltmiete", b + "Zinsen", b + "Zinsen", "\\Umbuchung", "Gibt es nicht"], ["u-az", "u-am", "u-am", "u-bz", "u-bz", "u-u", None]))
        # ("Zinsen" meant two before -- neither, with a warning. Only one has the name now: that is what the rule says.)
        # a folder renamed: every path below it; a folder that has the name of a category is never taken for it
        self.assertEqual(after([a + "Zinsen", a + "Tilgung\\Bank", "Tilgung"], change(**{"u-a": "Haus 1", "u-at": "Bank und Tilgung"})),
                         (["Muster GbR\\Haus 1\\Zinsen", "Muster GbR\\Haus 1\\Bank und Tilgung\\Bank", b + "Tilgung"], ["u-az", "u-ab", "u-bt"]))
        # two swap their names: each rule keeps its category
        self.assertEqual(after([a + "Zinsen", a + "Miete", "Miete"], change(**{"u-az": "Miete", "u-am": "Zinsen"})), ([a + "Miete", a + "Zinsen", a + "Zinsen"], ["u-az", "u-am", "u-am"]))
        # another one gets the name a rule held alone: the rule keeps the one it meant, by its path now
        more = F.category_tree(self.SAME + [("Miete", 0, False, "u-m2"), ("Bank", 0, True, "u-b2")])
        self.assertEqual(after(["Miete", "Bank", "Umbuchung"], more), ([a + "Miete", a + "Tilgung\\Bank", "\\Umbuchung"], ["u-am", "u-ab", "u-u"]))
        # ... a rule that never got its id (nothing was read in between) cannot know: it says several, and stays
        self.assertEqual(after(["Miete"], more, first=False), (["Miete"], [None]))
        # one at the top of the tree beside others of its name: held with the sign before it -- its name alone would mean them all
        top = F.category_tree(self.SAME + [("Zinsen", 0, False, "u-z")])
        self.assertEqual((M.meant(top, "Zinsen"), uid(M.meant(top, "\\Zinsen")[0]), M.rule_text(M.meant(top, "\\Zinsen")[0], top)), ((None, 3), "u-z", "\\Zinsen"))
        self.assertEqual(after(["Umbuchung"], F.category_tree(self.SAME[:-1] + [("Umbuchung", 2, False, "u-u2")] + self.SAME[-1:])), (["\\Umbuchung"], ["u-u"]))
        # moved: to the top, below a new folder
        rows = [r for r in self.SAME if r[3] != "u-am"]
        self.assertEqual(after([a + "Miete", "Miete"], F.category_tree(rows + [("Miete", 0, False, "u-am")])), (["\\Miete", "\\Miete"], ["u-am", "u-am"]))
        self.assertEqual(after([a + "Miete"], F.category_tree(rows + [("Neu", 0, True, "u-n"), ("Miete", 1, False, "u-am")])), (["Neu\\Miete"], ["u-am"]))
        # deleted: stays as it is, and means none (the settings say so) -- never another one of its name, wherever that lies
        gone = F.category_tree(rows)
        self.assertEqual(after([a + "Miete", "Miete"], gone), ([a + "Miete", a + "Miete"], [None, None]))
        elsewhere = F.category_tree(rows + [("Miete", 0, False, "u-new")])
        self.assertEqual(after([a + "Miete", "Miete"], elsewhere), ([a + "Miete", a + "Miete"], [None, None]))
        self.assertEqual((M.meant(elsewhere, "Miete", "u-am"), M.meant(elsewhere, a + "Miete", "u-am")), ((None, 0), (None, 0)))
        self.assertEqual(uid(M.meant(elsewhere, "Miete")[0]), "u-new")                 # (a rule that kept no id says just the name)
        # ... made again at the very place its path names: that one, from now on by its id
        again = F.category_tree(self.SAME[:3] + [("Miete", 2, False, "u-new")] + self.SAME[4:])
        self.assertEqual(after([a + "Miete", "Miete"], again), ([a + "Miete", a + "Miete"], ["u-new", "u-new"]))
        self.assertEqual(self.held(follow(pinned([a + "Miete"]), again), 1), [(a + "Miete", "u-new")])
        # it became a folder (categories below it now): no booking goes there -- stays, and means none
        self.assertEqual(after([a + "Miete"], F.category_tree(self.SAME[:3] + [("Miete", 2, True, "u-am"), ("Wohnung", 3, False, "u-w")] + self.SAME[4:])), ([a + "Miete"], [None]))
        # renamed into a path another one has too: no path says which -- the rule holds that path (never an id as its text: what
        # reads the text as a path still can), the id beside it says which, and MoneyMoney is told by the id
        both = change(**{"u-am": "Zinsen"})
        self.assertEqual(after([a + "Miete", "Miete", a + "Zinsen"], both), ([a + "Zinsen"] * 3, ["u-am", "u-am", "u-az"]))
        self.assertEqual((M.meant(both, a + "Zinsen"), M.booking_category(both, a + "Zinsen"), M.booking_category(both, "u-am")), ((None, 2), None, "u-am"))
        self.assertEqual([M.booking_category(both, a + "Zinsen", u) for u in ("u-am", "u-az", "u-gone")], ["u-am", "u-az", None])
        self.assertEqual([M.rule_text(c, both) for c in both if c["uuid"] in ("u-am", "u-az")], [a + "Zinsen"] * 2)
        # its old name goes to another one in the same change: never that one
        swapped = F.category_tree([("Miete" if u == "u-bt" else "Zinsen" if u == "u-am" else n, d, g, u) for n, d, g, u in self.SAME])
        self.assertEqual(after(["Miete"], swapped)[1], ["u-am"])
        # one change after another, each seen once, twice or not at all in between: always the same category
        cfg = pinned(["Miete", a + "Zinsen"])
        for tree in (new, new, change(**{"u-az": "Miete", "u-am": "Zinsen"}), more, old, change(**{"u-a": "Haus 1"}), old):
            cfg = follow(cfg, tree)
            self.assertEqual([uid(M.meant(tree, t, u)[0]) for t, u in self.held(cfg, 2)], ["u-am", "u-az"])
            self.assertEqual([uid(M.meant(tree, t)[0]) for t, u in self.held(cfg, 2)], ["u-am", "u-az"])
        # what a loan books into while nothing is set is kept the same way (held from then on)
        cfg = {"loans": [{"name": "L"}, {"name": "M", "booking": {"counterparty": "x"}}, {"name": "N", "booking": {"category_interest": None, "category_repayment": None}}]}
        was = F.category_tree([("Finanzen", 0, True, "u-f"), ("Zinsen", 1, False, "u-z"), ("Umbuchung", 0, False, "u-u")])
        ids = {"category_repayment": "\\Umbuchung", "category_repayment_id": "u-u|\\Umbuchung", "category_interest": "Finanzen\\Zinsen", "category_interest_id": "u-z|Finanzen\\Zinsen"}
        out = M.follow_rules(cfg, was)
        self.assertEqual([l.get("booking") for l in out["loans"]], [ids, dict(ids, counterparty="x"), {"category_interest": None, "category_repayment": None}])
        self.assertEqual(cfg["loans"][0], {"name": "L"})          # (the settings given stay as they were: a changed copy comes back)
        two = F.category_tree([("Finanzen", 0, True, "u-f"), ("Zinsen", 1, False, "u-z"), ("Zinsen", 0, False, "u-z2"), ("Umbuchung", 0, False, "u-u")])
        self.assertIsNone(M.follow_rules(out, two))               # (another "Zinsen" since: the rule holds the path of its own)
        self.assertEqual(M.follow_rules(cfg, two)["loans"][0]["booking"], {"category_repayment": "\\Umbuchung", "category_repayment_id": "u-u|\\Umbuchung"})      # (never read before: "Zinsen" says two)
        # nothing to keep: None
        self.assertIsNone(M.follow_rules(self.rules_of(["Zinsen", "", "Gibt es nicht"]), old))
        self.assertIsNone(M.follow_rules(self.rules_of(["Miete"]), []))
        # rows without an id (a list read long ago): nothing to keep such a category by -- its rule stays text alone
        bare = F.category_tree([(n, d, g, "") for n, d, g, _ in self.SAME])
        self.assertIsNone(M.follow_rules(self.rules_of(["Miete", a + "Zinsen"]), bare))
        self.assertEqual(M.meant(bare, "Miete")[1], 1)
        # ... nor by an id another row has too (MoneyMoney has no such; a list from elsewhere might)
        same = F.category_tree([(n, d, g, "u-same" if u in ("u-am", "u-bt", "u-g") else u) for n, d, g, u in self.SAME])
        self.assertEqual(self.held(follow(self.rules_of(["Miete", a + "Zinsen", b + "Tilgung"]), same), 3), [("Miete", ""), (a + "Zinsen", "u-az"), (b + "Tilgung", "")])
        self.assertEqual((M.rule_setting(same, "Miete"), M.rule_setting(same, "Bank")), ((a + "Miete", "", 1), (a + "Tilgung\\Bank", "u-ab|" + a + "Tilgung\\Bank", 1)))
        self.assertEqual([M.own_id(c, same) for c in same], ["", "u-a", "u-az", "", "u-at", "u-ab", "u-b", "u-bz", "", "u-u"])
        self.assertEqual((M.own_id(None, same), M.own_id({"uuid": "u-az"}, same), M.own_id({"name": "x"}, same)), ("", "", ""))

    def test_a_planned_booking_carries_its_category_as_a_path(self):
        """A rule holds a category at the top of the tree with the sign before it ("\\Umbuchung": the name alone would mean every
        category of that name). The booking as it is planned keeps what the rule holds -- that is what is resolved when it is
        booked --, the planned ledger gets MoneyMoney's path of it: whatever reads a path there (a transfer or not, its position)
        reads it as after the booking."""
        import core
        import mm_categories as M
        from report import transfer_check
        cats = F.category_tree([("Finanzierung", 0, True, "u-f"), ("Zinsen", 1, False, "u-z"), ("Umbuchung", 0, False, "u-u"), ("Haus", 0, True, "u-h"), ("Umbuchung", 1, False, "u-hu")])
        held = M.follow_rules({"loans": [loan_cfg(booking={"counterparty": "Verkäufer", "category_repayment": "u-u", "category_interest": "Zinsen"})]}, cats)
        self.assertEqual({k: v for k, v in held["loans"][0]["booking"].items() if not k.endswith("_id") and k != "counterparty"},
                         {"category_repayment": "\\Umbuchung", "category_interest": "Finanzierung\\Zinsen"})
        today = date(2026, 11, 4)
        led = make_ledger({"ga.vd": -1200000.0}, F.ga_transactions(today))
        res = plan_loan(led, held["loans"][0], today)
        self.assertEqual(sorted({p.kind for p in res.proposals}), ["interest", "repayment"])
        self.assertEqual({p.category for p in res.proposals}, {"\\Umbuchung", "Finanzierung\\Zinsen"})
        planned = [t for t in led.txs if getattr(t, "planned", False) and t.category_path]
        self.assertEqual({t.category_path for t in planned}, {"Umbuchung", "Finanzierung\\Zinsen"})
        is_transfer = transfer_check(core.merged_config(company_cfg(**held)))
        self.assertTrue(all(is_transfer(t.category_path) == (t.category_path == "Umbuchung") for t in planned))
        # ... and booked it goes into the one at the top, never the one of that name below "Haus"
        self.assertEqual((M.booking_category(cats, "\\Umbuchung"), M.meant(cats, "\\Umbuchung")[0]["uuid"], M.meant(cats, "Umbuchung")), ("u-u", "u-u", (None, 2)))

    def test_a_booking_carries_the_id_its_rule_keeps(self):
        """A rule holds its category as a path with the category's id beside it, and every booking made from it carries both: the
        booking is read exactly as the check of the settings and the page read the rule. So a category deleted is no other one
        -- not one of its name elsewhere, not one whose name reads like its path --, two categories at one very place are told
        apart, and the rule's text is still a path for everything that reads it as one (interest you booked yourself is found by
        the category's name). Before, a booking carried only the text."""
        import inspect
        import core
        import mm_categories as M
        import rules
        from rules import Proposal
        today = date(2026, 11, 4)
        loan = lambda cats, **bk: (M.follow_rules({"loans": [loan_cfg(booking=dict({"counterparty": "Verkäufer"}, **bk))]}, cats) or {"loans": [loan_cfg(booking=dict({"counterparty": "Verkäufer"}, **bk))]})["loans"][0]

        def booked(cats, rule, txs=None):
            """The loan's bookings as planned, and what goes to MoneyMoney for each kind: (planned, {kind: category sent}, notes)."""
            led = make_ledger({"ga.vd": -1200000.0}, txs if txs is not None else F.ga_transactions(today))
            res = plan_loan(led, rule, today)
            sent, notes = {}, []
            for p in res.proposals:
                br = self.Rec()
                core.apply_proposals(br, led, [p], [], None, None, cats, notes)
                sent.setdefault(p.kind, set()).add(br.calls[0][-1])
            return res.proposals, {k: sorted(v, key=str) for k, v in sent.items()}, notes
        # --- deleted, beside one whose name reads like its path: no category, said so -- never the other one
        rows = [("Steuern", 0, True, "u-f"), ("Abgaben", 1, False, "u-fa"), ("Bleibt", 1, False, "u-fb"), ("Steuern / Abgaben", 0, False, "u-s"), ("Umbuchung", 0, False, "u-u"),
                ("Haus", 0, True, "u-h"), ("Hof", 1, False, "u-hh"), ("Garten", 1, False, "u-hg"), ("Haus › Hof", 0, False, "u-x"), ("Abgaben", 0, False, "u-a2")]
        cats = F.category_tree(rows)
        for path, uid, like in (("Steuern\\Abgaben", "u-fa", "u-s"), ("Haus\\Hof", "u-hh", "u-x")):
            rule = loan(cats, category_interest=path, category_repayment="Umbuchung")
            self.assertEqual((rule["booking"]["category_interest"], rule["booking"]["category_interest_id"]), (path, M.keep(uid, path)))
            planned, sent, notes = booked(cats, rule)
            self.assertEqual(({p.category_id for p in planned if p.kind == "interest"}, sent["interest"], notes), ({M.keep(uid, path)}, [path], []))
            gone = F.category_tree([r for r in rows if r[3] != uid])
            self.assertEqual(M.meant(gone, path)[0]["uuid"], like)                           # (the text alone would say the look-alike)
            self.assertIsNone(M.follow_rules({"loans": [rule]}, gone))                       # (the rule stays as it is)
            planned, sent, notes = booked(gone, rule)
            self.assertEqual((sent["interest"], sent["repayment"], len(notes) > 0), ([None], ["Umbuchung"], True), path)
            self.assertTrue(all(path.split("\\")[-1] in n and "gibt es in MoneyMoney nicht" in n for n in notes), notes)
            warned = [f["text"] for f in core.check_config(make_ledger({"ga.vd": -1200000.0}, []), gone, core.merged_config({"loans": [rule]})) if "Kategorie" in f["text"]]
            self.assertEqual(len(warned), 1, warned); self.assertIn("existiert nicht", warned[0])
            # ... a booking that carries no id (made by hand, a rule never followed) is read by its text, as before
            br = self.Rec()
            core.apply_proposals(br, make_ledger({"ga.vd": -1200000.0}, []), [Proposal("r", "interest", F.uid("ga.vd"), "x", today, -3.0, "p", "x · #kontor-zins-2026-01", path, "#kontor-zins-2026-01")], [], None, None, gone, [])
            self.assertEqual(br.calls[0][-1], M.booking_category(gone, path))
            # ... and became a folder: said as that, not as missing
            folder = F.category_tree([(n, d, g or u == uid, u) for n, d, g, u in rows])
            warned = [f["text"] for f in core.check_config(make_ledger({"ga.vd": -1200000.0}, []), folder, core.merged_config({"loans": [rule]})) if path in f["text"]]
            self.assertEqual(len(warned), 1, warned); self.assertIn("ist eine Gruppe", warned[0])
        # --- one named "Haus / Zinsen", one "Zinsen" in the folder "Haus": typed so (by the assistant), it is asked which; what a rule holds stays its name
        near = F.category_tree([("Haus", 0, True, "u-h"), ("Zinsen", 1, False, "u-hz"), ("Haus / Zinsen", 0, False, "u-x")])
        self.assertEqual((M.rule_setting(near, "Haus / Zinsen"), M.meant(near, "Haus / Zinsen")[0]["uuid"]), (("", "", 2), "u-x"))
        self.assertEqual([M.rule_setting(near, x)[1:] for x in ("Haus\\Zinsen", "u-x", "Zinsen")], [(M.keep("u-hz", "Haus\\Zinsen"), 1), (M.keep("u-x", M.rule_text(near[2], near)), 1), (M.keep("u-hz", "Haus\\Zinsen"), 1)])
        self.assertEqual((M.meant(near, "Haus\\Zinsen")[0]["uuid"], M.meant(near, M.rule_text(near[2], near))[0]["uuid"]), ("u-hz", "u-x"))
        # --- two at one very place: the rule holds their path (never an id as its text) and the id of its one; MoneyMoney is
        # told by the id; interest you booked into that category yourself is still found by its name
        twice = [("Finanzierung", 0, True, "u-f"), ("Kreditkosten", 1, False, "u-k1"), ("Umbuchung", 0, False, "u-u")]
        path = "Finanzierung\\Kreditkosten"
        rule = loan(F.category_tree(twice), category_interest="Kreditkosten", category_repayment="Umbuchung")
        both = F.category_tree(twice[:2] + [("Kreditkosten", 1, False, "u-k2")] + twice[2:])
        self.assertIsNone(M.follow_rules({"loans": [rule]}, both))
        self.assertEqual((rule["booking"]["category_interest"], rule["booking"]["category_interest_id"], M.meant(both, path)), (path, M.keep("u-k1", path), (None, 2)))
        planned, sent, notes = booked(both, rule)
        self.assertEqual((sent["interest"], notes), (["u-k1"], []))
        self.assertTrue(len([p for p in planned if p.kind == "interest"]) >= 9)
        mine = F.ga_transactions(today) + [F.tx("ga.vd", date(2026, m, 28), -3000.0, "Bank", "Kosten %02d" % m, path) for m in range(1, 11)]
        planned, sent, notes = booked(both, rule, mine)
        self.assertEqual([p for p in planned if p.kind == "interest"], [])                   # (yours: none of them proposed again)
        # --- every kind of booking a rule makes carries it: no Proposal is made without what its rule keeps
        src = inspect.getsource(rules)
        made = [src[m.start():src.index("\n\n", m.start())].split("edits)")[0] for m in re.finditer(r"Proposal\(rule, \"", src)]
        self.assertEqual((len(made), [x[:40] for x in made if "category_id=" not in x]), (5, []))
        cfg = {"account_mirrors": [{"a": "x | A", "b": "y | B", "category": "A\\B", "category_id": "u|A\\B"}],
               "counter_bookings": [{"accounts": ["x | A"], "target": "y | B", "ibans": [F.SELLER_IBAN], "category": "A\\B", "category_id": "u|A\\B"}]}
        self.assertEqual([m["category_id"] for m in rules.mirrors(cfg)] + [c["category_id"] for c in rules.counters(cfg)], ["u|A\\B"] * 2)
        self.assertEqual([m["category_id"] for m in rules.mirrors({"account_mirrors": [{"a": "x | A", "b": "y | B", "category": "A", "category_id": ["u"]}]})], [""])      # (anything but a text: none)

    def test_a_loan_without_interest_is_not_asked_for_its_category(self):
        """A loan without a rate books no interest, and its field for the interest category is not shown: the check of the
        settings says nothing about that category -- not even where the name that would hold ("Zinsen") is the name of several.
        With a rate it is asked, and the field is there to choose one."""
        import core
        cats = F.category_tree(self.SAME)
        led = make_ledger({"ga.vd": -1200000.0}, [])
        said = lambda l: [f["text"] for f in core.check_config(led, cats, core.merged_config({"loans": [l]})) if "Kategorie" in f["text"]]
        free = loan_cfg(booking={"counterparty": "Verkäufer"})
        self.assertEqual(len(said(free)), 1); self.assertIn("mehrfach", said(free)[0])       # ("Zinsen": below both properties)
        for interest in (None, {}, {"model": "yearly_base", "rate_list": []}, "x"):
            l = dict(free); l.pop("interest", None)
            if interest is not None:
                l["interest"] = interest
            self.assertEqual(said(l), [], interest)
            self.assertEqual(len(said(dict(l, booking={"category_repayment": "Zinsen"}))), 1)      # (the repayment's category is always asked)

    def test_a_package_carries_a_rules_category_without_its_id(self):
        """A package goes to another MoneyMoney: every rule's category travels by its path, the id kept beside it (this
        MoneyMoney's) does not -- no id of anything is in a package. Read there, the rule gets the id of the category at that
        path, or says that there is none. A backup of your own keeps them."""
        import core
        import json
        import re
        import mm_categories as M
        cats = F.category_tree(self.SAME)
        ref = lambda key, name: F.uid(key) + " | " + name
        cfg = company_cfg(loans=[loan_cfg(booking={"category_repayment": "Umbuchung", "category_interest": "Muster GbR\\Objekt A\\Zinsen"})],
                          account_mirrors=[{"a": ref("priv.bet.gb", "Beteiligung an Beta GbR"), "b": ref("gb.kap.a", "Kapitalkonto A"), "from_date": "", "category": "Muster GbR\\Objekt B\\Zinsen"}],
                          counter_bookings=[{"accounts": [ref("gb.kk", "Stadtbank Kontokorrent")], "target": ref("gb.kap.b", "Kapitalkonto B"), "direction": "both", "category": "Umbuchung"}])
        cfg["companies"][0]["category"] = "Umbuchung"
        mine = M.follow_rules(core.merged_config(cfg), cats)
        held = [(k, v, u) for _d, k, v, u in M.rule_categories(mine)]
        self.assertEqual(len(held), 5); self.assertTrue(all(u for _k, _v, u in held), held)
        pkg = core.export_package(mine, strip_uuids=True)["config"]
        self.assertEqual([(k, v, u) for _d, k, v, u in M.rule_categories(pkg)], [(k, v, "") for k, v, _u in held])
        self.assertNotIn("_id\"", json.dumps(pkg))
        self.assertFalse(re.search(r"[0-9a-f]{8}-[0-9a-f]{4}-", json.dumps(pkg)))
        self.assertEqual([(k, v, u) for _d, k, v, u in M.rule_categories(mine)], held)                       # (the settings here: untouched)
        self.assertEqual([(k, v, u) for _d, k, v, u in M.rule_categories(core.export_package(mine)["config"])], held)       # (a backup: as they are)
        # read in another MoneyMoney: the category at that path there, by its id there -- none at that path: said, nothing guessed
        there = F.category_tree([(n, d, g, "other-" + u) for n, d, g, u in self.SAME[:6] + self.SAME[-1:]])      # (no "Objekt B" there)
        got = M.follow_rules(pkg, there) or pkg
        self.assertEqual([(v, u) for _d, _k, v, u in M.rule_categories(got)],
                         [(v, "" if "Objekt B" in v else "other-" + u) for _k, v, u in held])
        self.assertEqual([M.meant(there, v, u)[0] is None for _d, _k, v, u in M.rule_categories(got)], ["Objekt B" in v for _k, v, _u in held])

    def test_a_mirrors_hint_about_its_category_carries_its_number(self):
        """The first mirror of the list is half entered (no second account: it books nothing); the second names a category
        several have. The hint about it carries the number every other hint about that mirror carries -- the first one that
        books --, and the half-entered one, which never books, gets none."""
        import core
        ref = lambda key, name: F.uid(key) + " | " + name
        cats = F.category_tree(self.SAME)
        led = make_ledger({"ga.vd": -1200000.0}, [])
        full = {"a": ref("priv.bet.gb", "Beteiligung an Beta GbR"), "b": ref("gb.kap.a", "Kapitalkonto A"), "from_date": "", "category": "Zinsen"}
        for mirrors, number in (([full], "1"), ([{"a": full["a"], "b": "", "from_date": "", "category": "Zinsen"}, full], "1"),
                                ([dict(full, category="\\Umbuchung"), dict(full), {"a": ref("gb.kap.a", "Kapitalkonto A"), "b": ref("gb.kap.b", "Kapitalkonto B"), "from_date": "", "category": "Zinsen"}], "2")):
            texts = [f["text"] for f in core.check_config(led, cats, core.merged_config(company_cfg(account_mirrors=mirrors)))]
            about = [t for t in texts if "Kategorie" in t]
            label = core.tr("s_regel_gegenkonto") % number
            self.assertEqual(len(about), 1, texts)
            self.assertTrue(about[0].startswith(label + ":") and "mehrfach" in about[0], about)
            self.assertTrue(any(t.startswith(label + " ") or t.startswith(label + ":") for t in texts if t not in about), texts)      # (the same mirror's other hints)

    def test_every_kind_of_rule_that_holds_a_category_is_checked(self):
        """Whatever kind of rule holds a category -- a loan, a counter booking, an account mirror, a company's value rule --, the
        check of the settings reads it the way it is booked: several of a name, none such and a folder are said, each with its
        rule; one category said by its name, its path or the id kept beside it is not."""
        import core
        import mm_categories as M
        a = "Muster GbR\\Objekt A\\"
        cats = F.category_tree(self.SAME)
        led = make_ledger({"ga.vd": -1200000.0}, [])
        ref = lambda key, name: F.uid(key) + " | " + name
        base = {"loans": [loan_cfg(booking={"category_repayment": "\\Umbuchung", "category_interest": a + "Zinsen"})]}
        kinds = {"companies": lambda c: [dict(company_cfg()["companies"][0], **c)],
                 "account_mirrors": lambda c: [dict({"a": ref("priv.bet.gb", "Beteiligung an Beta GbR"), "b": ref("gb.kap.a", "Kapitalkonto A"), "from_date": "2026-01-01"}, **c)],
                 "counter_bookings": lambda c: [dict({"account": ref("gb.kk", "Stadtbank Kontokorrent"), "ibans": [F.SELLER_IBAN], "target": ref("gb.kap.b", "Kapitalkonto B"),
                                                      "direction": "both", "from_date": "2026-01-01"}, **c)]}

        def said(part=None, **c):
            cfg = core.merged_config(company_cfg(**dict(base, **({part: kinds[part](c)} if part else {}))))
            return [f["text"] for f in core.check_config(led, cats, cfg) if "Kategorie" in f["text"] or "Gruppe" in f["text"]]
        self.assertEqual(said(), [])
        for part in kinds:
            with self.subTest(part=part):
                self.assertEqual(said(part), [])                                        # (none set: nothing to say)
                for text, word in (("Zinsen", "mehrfach"), ("Tilgung\\Bank", "existiert nicht"), ("Gibt es nicht", "existiert nicht"), ("Objekt A", "Gruppe"), ("Muster GbR\\Objekt A", "Gruppe")):
                    got = said(part, category=text)
                    self.assertEqual(len(got), 1, (text, got)); self.assertIn(word, got[0]); self.assertIn(text.split("\\")[-1], got[0])
                for text in ("Miete", a + "Miete", "u-am", "Umbuchung", "\\Umbuchung", "Muster GbR / Objekt A / Miete"):
                    self.assertEqual(said(part, category=text), [], text)
                # the id kept beside it decides while it was set for that text: renamed since (the text says none by now) -- fine;
                # its category gone -- said; kept for another text -- the text is read ("Zinsen": two)
                self.assertEqual(said(part, category=a + "Kaltmiete", category_id=M.keep("u-am", a + "Kaltmiete")), [])
                self.assertEqual(len(said(part, category=a + "Miete", category_id=M.keep("u-gone", a + "Miete"))), 0)       # (gone, but one lies at the very place its path names)
                got = said(part, category=a + "Kaltmiete", category_id=M.keep("u-gone", a + "Kaltmiete"))
                self.assertEqual(len(got), 1); self.assertIn("existiert nicht", got[0])
                got = said(part, category="Zinsen", category_id=M.keep("u-az", a + "Zinsen"))
                self.assertEqual(len(got), 1); self.assertIn("mehrfach", got[0])
                # ... and follow_rules keeps each of these kinds (the same places: rule_categories)
                cfg = core.merged_config(company_cfg(**dict(base, **{part: kinds[part]({"category": "Miete"})})))
                out = M.follow_rules(cfg, cats)
                self.assertEqual([(r["category"], r["category_id"]) for r in out[part] if r.get("category")], [(a + "Miete", M.keep("u-am", a + "Miete"))])
                self.assertEqual(core.merged_config(out)[part], out[part])                   # (the id beside it stays when the settings are read)

    def test_an_id_counts_only_for_the_text_it_was_set_for(self):
        """The id beside a rule's category is kept with the text it was set for. Whatever changes the text alone -- a page that
        was loaded before an update and knows nothing of ids, settings brought from elsewhere, a change by hand -- is read by
        its text again: the rule never books into the category it held before under the name of the one chosen now."""
        import mm_categories as M
        a, b = "Muster GbR\\Objekt A\\", "Muster GbR\\Objekt B\\"
        old = F.category_tree(self.SAME)
        uid = lambda c: c and c["uuid"]
        self.assertEqual((M.keep("u-az", a + "Zinsen"), M.keep("", a + "Zinsen")), ("u-az|" + a + "Zinsen", ""))
        for text, beside, want in ((a + "Zinsen", "u-az|" + a + "Zinsen", "u-az"), (b + "Zinsen", "u-az|" + a + "Zinsen", ""), (a + "Zinsen", "u-az", ""), (a + "Zinsen", "", ""),
                                   (a + "Zinsen", None, ""), (a + "Zinsen", 7, ""), (a + "Zinsen", ["u-az|" + a + "Zinsen"], ""), (None, "u-az|None", ""), ("", "u-az|", ""),
                                   ("A|B", "u-1|A|B", "u-1"), ("A|B", "u-1|A", ""), ("B", "u-1|A|B", ""), (a + "Zinsen", "|" + a + "Zinsen", ""), (a + "zinsen", "u-az|" + a + "Zinsen", "")):
            self.assertEqual(M.kept(text, beside), want, (text, beside))
        pinned = M.follow_rules(self.rules_of([a + "Zinsen", "Miete", a + "Zinsen", a + "Miete", a + "Miete"]), old)
        self.assertEqual(self.held(pinned, 5), [(a + "Zinsen", "u-az"), (a + "Miete", "u-am"), (a + "Zinsen", "u-az"), (a + "Miete", "u-am"), (a + "Miete", "u-am")])
        # the text alone is set anew, the id beside it stays behind (each place a rule holds one): read by the text
        cfg = json.loads(json.dumps(pinned))
        cfg["loans"][0]["booking"]["category_repayment"] = b + "Zinsen"          # another one, by its path
        cfg["loans"][1]["booking"]["category_interest"] = "Zinsen"               # a name two have
        cfg["account_mirrors"][0]["category"] = "Tilgung\\Bank"                # a way to write one that is there (the end of its path is no path)
        cfg["counter_bookings"][0]["category"] = "Gibt es nicht"
        cfg["companies"][0]["category"] = "u-bt"                                 # another one's id as text
        got = [(v, u) for _d, _k, v, u in M.rule_categories(cfg)]
        self.assertEqual(sorted(got), sorted([(b + "Zinsen", ""), ("Zinsen", ""), ("Tilgung\\Bank", ""), ("Gibt es nicht", ""), ("u-bt", "")]))
        self.assertEqual([(uid(M.meant(old, v, u)[0]), M.meant(old, v, u)[1]) for v, u in got if v == "Zinsen"], [(None, 2)])
        out = M.follow_rules(cfg, old)
        self.assertEqual(out["loans"][0]["booking"], dict(pinned["loans"][0]["booking"], category_repayment=b + "Zinsen", category_repayment_id="u-bz|" + b + "Zinsen"))
        self.assertEqual(out["loans"][1]["booking"], cfg["loans"][1]["booking"])                  # (two of the name: stays, and is said -- never the one before)
        self.assertEqual((out["account_mirrors"][0]["category"], out["account_mirrors"][0]["category_id"]), ("Tilgung\\Bank", "u-az|" + a + "Zinsen"))      # (no such path: none, stays -- what is beside it counts no more)
        self.assertEqual(out["counter_bookings"][0], cfg["counter_bookings"][0])
        self.assertEqual((out["companies"][0]["category"], out["companies"][0]["category_id"]), (b + "Tilgung", "u-bt|" + b + "Tilgung"))
        self.assertIsNone(M.follow_rules(out, old))
        # ... and the check of the settings reads it the same way: by the text, never by what stayed behind
        import core
        led = make_ledger({"ga.vd": -1200000.0}, [])
        warned = lambda bk: [f["text"] for f in core.check_config(led, old, core.merged_config({"loans": [loan_cfg(booking=bk)]})) if "Kategorie" in f["text"]]
        said = warned({"category_repayment": "\\Umbuchung", "category_interest": "Zinsen", "category_interest_id": "u-az|" + a + "Zinsen"})
        self.assertEqual(len(said), 1); self.assertIn("mehrfach", said[0])
        self.assertEqual(warned({"category_repayment": "\\Umbuchung", "category_interest": a + "Zinsen", "category_interest_id": "u-az|" + a + "Zinsen"}), [])
        # renamed in MoneyMoney while the text was set anew elsewhere: the new text decides, the category of before is let go
        new = F.category_tree([("Darlehenszinsen" if u == "u-az" else n, d, g, u) for n, d, g, u in self.SAME])
        again = M.follow_rules(cfg, new)
        self.assertEqual(again["loans"][0]["booking"]["category_repayment_id"], "u-bz|" + b + "Zinsen")
        self.assertEqual(again["loans"][1]["booking"], dict(cfg["loans"][1]["booking"], category_interest=b + "Zinsen", category_interest_id="u-bz|" + b + "Zinsen"))      # (one "Zinsen" by now)

    def test_random_renames_keep_what_a_rule_meant(self):
        """Any tree, any change to it in MoneyMoney (renamed -- also into a name others have --, names swapped, moved, deleted,
        new ones of the same name, rows without an id), any way the rules named their categories, and the tree read once, twice
        or only after several changes: a rule that got its category's id means that category for as long as it is there, by its
        text and id and by its text alone -- and none once it is gone, unless one is made at its very place. What means none or
        several is never turned into one of them. The same tree again changes nothing."""
        import mm_categories as M
        for seed in F.fuzz_seeds("Regelkategorie folgt"):
            rnd = random.Random(seed)
            with self.subTest(seed=seed), F.case(seed):
                rows = [(n, d, g, "" if rnd.random() < 0.08 else "u-%d" % i) for i, (n, d, g, _u) in enumerate(F.category_rows(rnd))]
                old = F.category_tree(rows)
                texts = rnd.sample(F.category_writings(old), min(len(F.category_writings(old)), rnd.randint(1, 12)))
                texts = [t for t in texts if t.strip()]
                cfg = self.rules_of(texts)
                before = json.dumps(cfg, sort_keys=True)
                own = lambda tree, c: c is not None and bool(c["uuid"]) and sum(1 for x in tree if x["uuid"] == c["uuid"]) == 1
                leaf = lambda tree, u: [x for x in tree if u and x["uuid"] == u and not x["group"]]
                first = M.follow_rules(cfg, old)
                self.assertEqual(json.dumps(cfg, sort_keys=True), before)        # (what was given is not changed: a copy comes back)
                cur = first if first is not None else cfg
                said = lambda tree, c: own(tree, c) and bool(M.rule_text(c, tree))      # (it has an id of its own: the rule keeps it by that)
                alone = lambda tree, t, c: M.meant(tree, t)[0] is c or (M.meant(tree, t)[0] is None and M.meant(tree, t)[1] > 1)      # (the text alone: that one, or several -- never another one)
                for (t, u), was in zip(self.held(cur, len(texts)), texts):
                    c = M.meant(old, was)[0]
                    self.assertEqual((t, u), (M.rule_text(c, old), c["uuid"]) if said(old, c) else (was, ""), was)        # its id beside it, its text the path it lies at
                    self.assertTrue("\\" in t or not said(old, c), t)                                                    # (always a path -- never an id, never a name alone)
                tree = old
                for step in range(rnd.randint(1, 4)):
                    rows2 = [(c["mm_name"] if "mm_name" in c else c["name"], c["indentation"], c["group"], c["uuid"]) for c in tree]
                    for _ in range(rnd.randint(1, 3)):
                        kind, i = rnd.choice(("rename", "swap", "move", "delete", "add")), rnd.randrange(len(rows2))
                        n, d, g, u = rows2[i]
                        last = not g and (i + 1 == len(rows2) or rows2[i + 1][1] <= d)
                        if kind == "rename":
                            rows2[i] = (rnd.choice(F.CATEGORY_NAMES + ["Neu %d" % rnd.randint(1, 3)]), d, g, u)
                        elif kind == "swap":
                            j = rnd.randrange(len(rows2))
                            rows2[i], rows2[j] = (rows2[j][0], d, g, u), (n,) + rows2[j][1:]
                        elif kind == "add":
                            rows2.insert(i + 1 if last or not g else i, (rnd.choice(F.CATEGORY_NAMES), d, False, "u-new-%d-%d" % (step, len(rows2))))
                        elif last and len(rows2) > 1:
                            del rows2[i]
                            if kind == "move":
                                folders = [k for k, r in enumerate(rows2) if r[2]]
                                k = rnd.choice(folders) if folders and rnd.random() < 0.8 else None
                                rows2.insert(len(rows2) if k is None else k + 1, (n, 0 if k is None else rows2[k][1] + 1, False, u))
                    new = F.category_tree(rows2)
                    if rnd.random() < 0.3:                   # (this change is never seen: the next read sees it with the next one)
                        tree = new
                        continue
                    held = self.held(cur, len(texts))
                    out = M.follow_rules(cur, new)
                    nxt = out if out is not None else cur
                    for (t0, u0), (t1, u1) in zip(held, self.held(nxt, len(texts))):
                        there = leaf(new, u0)
                        m = M.meant(new, t0, u0)[0]
                        if len(there) == 1 and said(new, there[0]):      # its category is there: that one, by text and id -- the text alone says no other
                            self.assertEqual((t1, u1), (M.rule_text(there[0], new), u0), t0)
                            self.assertIs(M.meant(new, t1, u1)[0], there[0], (t0, t1))
                            self.assertTrue(alone(new, t1, there[0]), (t0, t1))
                        elif not there and said(new, m):     # gone (or it never had one), and the text says one that is there: that one
                            self.assertEqual((t1, u1), (M.rule_text(m, new), m["uuid"]), t0)
                            self.assertTrue(alone(new, t1, m), t0)
                            self.assertTrue(not u0 or "\\" in t0, t0)        # (for one that is gone, only one at the very place its path names)
                        else:                                # none, several, or nothing to keep it by: as it was
                            self.assertEqual((t1, u1), (t0, u0), t0)
                        # what is booked is what the settings' check and the page read -- the text with the id beside it; a category
                        # that is gone is no other one (not one of its name, not one whose name reads like its path)
                        c1 = M.meant(new, t1, u1)[0]
                        self.assertEqual(M.booking_category(new, t1, u1) is not None, c1 is not None and M.booking_category(new, t1, u1) in (c1["uuid"], M.mm_text(c1, "name"), M.mm_text(c1, "path") or M.mm_text(c1, "name")), (t1, u1))
                        if u1 and not leaf(new, u1):
                            self.assertTrue(c1 is None or M.rule_text(c1, new) == t1, (t1, u1))
                    if out is not None:
                        self.assertIsNone(M.follow_rules(out, new))
                        self.assertEqual(out["cashflow"], cfg["cashflow"])        # (nothing else in the settings is touched here)
                    cur, tree = nxt, new
                # every category that takes a booking can be said by what a page stores for it -- its path, and its id beside it;
                # by the path alone while no other lies there -- except two at one path without an id of their own
                for c, t in zip(tree, M.rule_texts(tree)):
                    if c["group"]:
                        self.assertEqual(t, "")
                        continue
                    self.assertTrue("\\" in t and t != c["uuid"], t)
                    self.assertEqual(M.rule_text(c, tree), t)
                    if own(tree, c):
                        self.assertIs(M.meant(tree, t, c["uuid"])[0], c, t)
                        self.assertEqual(M.rule_setting(tree, t)[:2] if M.meant(tree, t)[0] is c else (t, M.keep(c["uuid"], t)), (t, M.keep(c["uuid"], t)))
                    if sum(1 for x in tree if not x["group"] and x["path"] == c["path"]) == 1:
                        self.assertIs(M.meant(tree, t)[0], c, t)

    CATS = [{"name": "Haushalt", "indentation": 0, "group": True, "uuid": "u-h"}, {"name": "Werkzeug", "indentation": 1, "group": False, "uuid": "u-w"},
            {"name": "Garten", "indentation": 1, "group": False, "uuid": "u-g"}]

    def test_category_only_over_what_kontor_entered_for_this_transaction(self):
        """Kontor's log holds the transaction it entered a category for (account, day, amount, name). Under the same number there
        can be another one later (MoneyMoney's database restored): its category is not Kontor's own then -- not replaced without
        your answer, and not taken back."""
        import mm_categories as M
        import categorize as C
        idx = M.index(M.with_paths([dict(c) for c in self.CATS]))
        raw = F.tx("priv.giro", date(2026, 10, 20), -80.0, "Baumarkt", "Werkzeug", "Haushalt\\Werkzeug")
        led = make_ledger({}, [raw])
        t = led.txs[0]
        item = [{"id": t.id, "new": "Haushalt / Garten", "old": "Haushalt / Werkzeug", "overwrite": False}]
        mine = {str(t.id): {"new": "Haushalt / Werkzeug", "old": "", "t": C.tx_sig(t)}}
        self.assertEqual(M.own_category(mine, t), "Haushalt / Werkzeug")
        br = self.Rec([raw])
        res = M.write(br, led, item, idx, mine)              # Kontor's own entry for this transaction: changed without asking
        self.assertEqual(([w["id"] for w in res["written"]], res["foreign"], br.calls), ([t.id], [], [("set", t.id, "u-g")]))
        self.assertEqual(res["written"][0]["t"], C.tx_sig(t))
        for other in ({"new": "Haushalt / Werkzeug", "old": "", "t": [t.account_uuid, "2026-09-03", -432100, "Finanzamt"]},      # entered for another one
                      {"new": "Haushalt / Werkzeug", "old": "", "t": C.tx_sig(t)[:2] + [-8001, "Baumarkt"]},                    # ... a cent apart
                      {"new": "Haushalt / Werkzeug", "old": ""}):                                                              # no transaction with it
            log = {str(t.id): other}
            self.assertEqual(M.own_category(log, t), "")
            br = self.Rec([raw])
            res = M.write(br, led, item, idx, log)
            self.assertEqual((res["written"], res["foreign"], br.calls), ([], [{"id": t.id, "mm": "Haushalt / Werkzeug"}], []), other)
            br = self.Rec([raw])                             # taking back: only Kontor's own
            res = M.write(br, led, [{"id": t.id, "new": "Haushalt / Garten", "old": "Haushalt / Werkzeug", "overwrite": False}], idx, log, only_own=True)
            self.assertEqual((res["written"], br.calls), ([], []), other)
            bare = dict(raw, categoryPath="", category="")   # ... nor where the transaction there now shows none at all
            br = self.Rec([bare])
            res = M.write(br, make_ledger({}, [bare]), [{"id": t.id, "new": "Haushalt / Garten", "old": "Haushalt / Werkzeug", "overwrite": False}], idx, log, only_own=True)
            self.assertEqual((res["written"], res["foreign"], br.calls), ([], [{"id": t.id, "mm": ""}], []), other)
        bare = dict(raw, categoryPath="", category="")       # (taking back where MoneyMoney shows none: never, also with Kontor's own entry)
        br = self.Rec([bare])
        res = M.write(br, make_ledger({}, [bare]), [{"id": t.id, "new": "Haushalt / Garten", "old": "Haushalt / Werkzeug", "overwrite": False}], idx, mine, only_own=True)
        self.assertEqual((res["written"], br.calls), ([], []))
        # the log follows: a second entry over Kontor's own keeps the category from before Kontor -- only for the same transaction
        state = {}
        M.remember(state, [{"id": 7, "old": "", "new": "A", "t": ["k", "2026-01-01", -100, "x"]}])
        M.remember(state, [{"id": 7, "old": "A", "new": "B", "t": ["k", "2026-01-01", -100, "x"]}])
        self.assertEqual({k: state[M.LOG_KEY]["7"][k] for k in ("old", "new", "t")}, {"old": "", "new": "B", "t": ["k", "2026-01-01", -100, "x"]})
        M.remember(state, [{"id": 7, "old": "B", "new": "C", "t": ["k", "2026-02-02", -5, "y"]}])       # another transaction under the number
        self.assertEqual((state[M.LOG_KEY]["7"]["old"], state[M.LOG_KEY]["7"]["new"]), ("B", "C"))

    def test_category_no_answer_in_time_and_the_log_while_writing(self):
        """MoneyMoney carries a category out but does not answer in time: never tried again -- read once more, and if it shows
        the category, it is written and logged like any other (to be seen and taken back under Eingetragen); the rest waits. The
        log is kept while writing, part by part (a restart in the middle of many loses none)."""
        import mm_categories as M
        from mm_bridge import MoneyMoneyTimeout
        idx = M.index(M.with_paths([dict(c) for c in self.CATS]))
        test = self

        class Slow(self.Rec):
            carried = True

            def set_transaction(self, tx_id, category=None):
                super().set_transaction(tx_id, category)
                raw = next(r for r in self.txs if r["id"] == tx_id)
                late = tx_id == self.txs[1]["id"]
                if not late or self.carried:
                    test.assertEqual(category, "u-w")
                    raw["categoryPath"] = "Haushalt\\Werkzeug"
                if late:
                    raise MoneyMoneyTimeout("no answer in time")
        for carried in (True, False):
            raws = [F.tx("priv.giro", date(2026, 10, 1 + i), -10.0 - i, "Laden %d" % i, "Einkauf") for i in range(4)]
            led = make_ledger({}, raws)
            ids = [r["id"] for r in raws]
            br = Slow(raws); br.carried = carried
            parts = []
            res = M.write(br, led, [{"id": i, "new": "Haushalt / Werkzeug", "old": "", "overwrite": False} for i in ids], idx, {}, log_written=parts.append)
            done = ids[:2] if carried else ids[:1]
            self.assertEqual(([w["id"] for w in res["written"]], res["open"], bool(res.get("abort"))), (done, ids[len(done):], True), carried)
            self.assertEqual([c[1] for c in br.calls], ids[:2])                     # the one without an answer: once, never again
            self.assertEqual([w["id"] for p in parts for w in p], done)
        old = M.LOG_STEP
        M.LOG_STEP = 2
        try:
            raws = [F.tx("priv.giro", date(2026, 10, 1 + i), -10.0 - i, "Laden %d" % i, "Einkauf") for i in range(5)]
            parts = []
            res = M.write(self.Rec(raws), make_ledger({}, raws), [{"id": r["id"], "new": "Haushalt / Werkzeug", "old": "", "overwrite": False} for r in raws], idx, {},
                          log_written=parts.append)
            self.assertEqual(([len(p) for p in parts], [w["id"] for p in parts for w in p]), ([2, 2, 1], [w["id"] for w in res["written"]]))
        finally:
            M.LOG_STEP = old

    def test_category_one_account_not_read_leaves_the_others(self):
        """An account MoneyMoney does not export on its own: its assignments wait (nothing is written unchecked), the other
        accounts go on. MoneyMoney itself not there (locked, not running, no answer): everything waits."""
        import mm_categories as M
        from mm_bridge import MoneyMoneyError, MoneyMoneyLocked
        idx = M.index(M.with_paths([dict(c) for c in self.CATS]))
        a = F.tx("priv.giro", date(2026, 10, 20), -80.0, "Baumarkt", "Werkzeug")
        b = F.tx("priv.tr", date(2026, 10, 21), -81.0, "Gartencenter", "Erde")
        led = make_ledger({}, [a, b])
        items = [{"id": r["id"], "new": "Haushalt / Werkzeug", "old": "", "overwrite": False} for r in (a, b)]

        class NotAlone(self.Rec):
            error = MoneyMoneyError

            def export_transactions(self, from_date, to_date=None, account=None):
                if account == F.uid("priv.giro"):
                    raise self.error("this account is not exported on its own")
                return super().export_transactions(from_date, to_date, account)
        br = NotAlone([a, b])
        with self.assertLogs("kontor.mmcat", level="WARNING"):
            res = M.write(br, led, items, idx, {})
        self.assertEqual(([w["id"] for w in res["written"]], res["open"], res.get("abort"), res["error"]), ([b["id"]], [a["id"]], None, []))
        self.assertEqual(br.calls, [("set", b["id"], "u-w")])
        br = NotAlone([a, b]); br.error = MoneyMoneyLocked
        res = M.write(br, led, items, idx, {})
        self.assertEqual((res["written"], sorted(res["open"]), bool(res.get("abort")), br.calls), ([], sorted([a["id"], b["id"]]), True, []))

    def test_category_tried_without_any_answer_is_settled_by_reading(self):
        """No answer in time, and none to the read right after (MoneyMoney hangs on a dialog): what was sent is handed back as
        tried -- with the category from before and the transaction -- and settled later by reading alone: carried out where
        MoneyMoney shows exactly that category for that very transaction (a taking back: its default category, which reads as
        none), nothing else; what cannot be read stays. Old entries without a transaction never count as Kontor's own."""
        import mm_categories as M
        import categorize as C
        from mm_bridge import MoneyMoneyTimeout
        cats = M.with_paths([dict(c) for c in self.CATS] + [{"name": "Unkategorisiert", "indentation": 0, "group": False, "uuid": "u-0", "default": True}])
        idx = M.index(cats)
        raws = [F.tx("priv.giro", date(2026, 10, 1 + i), -10.0 - i, "Laden %d" % i, "Einkauf") for i in range(4)]
        led = make_ledger({}, raws)
        by = {t.id: t for t in led.txs}
        a, b, c, d = (r["id"] for r in raws)

        class Silent(self.Rec):
            dead = False

            def set_transaction(self, tx_id, category=None):
                super().set_transaction(tx_id, category)
                self.dead = True
                raise MoneyMoneyTimeout("no answer in time")

            def export_transactions(self, from_date, to_date=None, account=None):
                if self.dead:
                    raise MoneyMoneyTimeout("no answer in time")
                return super().export_transactions(from_date, to_date, account)
        C.set_standard(cats)
        try:
            br = Silent(raws)
            res = M.write(br, led, [{"id": i, "new": "Haushalt / Werkzeug", "old": "", "overwrite": False} for i in (a, b)], idx, {})
            self.assertEqual((res["written"], res["tried"], res["open"], len(br.calls)),
                             ([], [{"id": a, "old": "", "new": "Haushalt / Werkzeug", "t": C.tx_sig(by[a])}], [a, b], 1))
            state = {}
            M.note_tried(state, res["tried"])
            M.note_tried(state, [{"id": c, "old": "Haushalt / Garten", "new": "Unkategorisiert", "t": C.tx_sig(by[c])}], undo=True)
            M.note_tried(state, [{"id": d, "old": "", "new": "Haushalt / Garten", "t": [by[d].account_uuid, "2026-09-03", -432100, "Finanzamt"]}])
            tried = state[M.TRIED_KEY]
            self.assertEqual(tried[str(c)], {"new": "Unkategorisiert", "old": "Haushalt / Garten", "t": C.tx_sig(by[c]), "undo": 1})
            # MoneyMoney still does not answer: nothing known -- but d was sent for another transaction than the one there now
            self.assertEqual(M.settle_tried(br, led, tried), ([], [str(d)]))
            raws[0]["categoryPath"], raws[2]["categoryPath"], raws[3]["categoryPath"] = "Haushalt\\Werkzeug", "Unkategorisiert", "Haushalt\\Garten"
            read = self.Rec(raws)
            done, settled = M.settle_tried(read, led, tried)
            self.assertEqual(sorted((w["id"], w["old"], w["new"], w["undo"], w["t"] == C.tx_sig(by[w["id"]])) for w in done),
                             sorted([(a, "", "Haushalt / Werkzeug", False, True), (c, "Haushalt / Garten", "Unkategorisiert", True, True)]))
            self.assertEqual((sorted(settled), read.calls), (sorted(str(i) for i in (a, c, d)), []))          # read only: nothing written
            raws[0]["categoryPath"], raws[2]["categoryPath"] = "", "Haushalt\\Garten"          # not carried out after all
            done, settled = M.settle_tried(self.Rec(raws), led, tried)
            self.assertEqual((done, sorted(settled)), ([], sorted(str(i) for i in (a, c, d))))
            raws[0]["categoryPath"], raws[0]["name"] = "Haushalt\\Werkzeug", "Anderer Laden"   # MoneyMoney's row is not the transaction Kontor holds
            self.assertEqual(M.settle_tried(self.Rec(raws), led, {str(a): tried[str(a)]}), ([], [str(a)]))
            raws[0]["name"] = "Laden 0"
            # taking back with an answer to the read: MoneyMoney's default category reads back as none -- it is taken back
            entry = {str(a): {"new": "Haushalt / Werkzeug", "old": "", "t": C.tx_sig(by[a])}}
            item = [{"id": a, "new": "Unkategorisiert", "old": "Haushalt / Werkzeug", "overwrite": False}]

            class Late(self.Rec):
                def set_transaction(self, tx_id, category=None):
                    super().set_transaction(tx_id, category)
                    next(r for r in self.txs if r["id"] == tx_id)["categoryPath"] = "Unkategorisiert"
                    raise MoneyMoneyTimeout("no answer in time")
            res = M.write(Late(raws), make_ledger({}, raws), item, idx, entry, allow_default=True, only_own=True)
            self.assertEqual(([w["id"] for w in res["written"]], res["tried"], res["open"]), ([a], [], []))
            # an entry or a waiting record of before the transaction was kept with it: never Kontor's own, never written for
            raws[0]["categoryPath"] = "Haushalt\\Werkzeug"
            old = {str(a): {"new": "Haushalt / Werkzeug", "old": ""}}
            for kw in ({}, {"only_own": True, "allow_default": True}):
                br = self.Rec(raws)
                res = M.write(br, make_ledger({}, raws), [{"id": a, "new": "Haushalt / Garten", "old": "Haushalt / Werkzeug", "overwrite": False}], idx, old, **kw)
                self.assertEqual((res["written"], br.calls), ([], []), kw)
            self.assertEqual(M.settle_tried(self.Rec(raws), led, {str(a): {"new": "Haushalt / Werkzeug", "old": ""}}), ([], [str(a)]))
        finally:
            C.STANDARD = set()

    def test_never_a_comment(self):
        """A transaction's comment (or anything but its category) is never written -- not by Kontor's code, and the bridge to
        MoneyMoney lets nothing else through (receipts are linked in Kontor only, decided 22.11.2026)."""
        import inspect
        import mm_bridge
        self.assertEqual(list(inspect.signature(mm_bridge.Bridge.set_transaction).parameters), ["self", "tx_id", "category"])
        self.assertFalse(hasattr(mm_bridge.Bridge, "append_comment"))
        jxa = open(program.path("mm_bridge.jxa"), encoding="utf-8").read()
        self.assertIn("const ANGABEN = {setTransaction: {id: true, categoryTo: true}};", jxa)
        for path in program.files("*.py") + program.files("*.jxa"):
            self.assertNotIn("commentTo", open(path, encoding="utf-8").read(), path)

    def test_the_bridge_counts_only_its_own_entries(self):
        """The bridge's own check (the second lock, after Python's): only the names listed count -- nothing a list inherits
        (constructor, toString, __proto__), as a command or as a field of setTransaction. Its script run with a stand-in for
        MoneyMoney where node is there (GitHub compiles and asks it at the Mac)."""
        import shutil
        import subprocess
        jxa = open(program.path("mm_bridge.jxa"), encoding="utf-8").read()
        body = jxa.split("function run()")[1]
        self.assertNotIn("ERLAUBT[params.method])", body); self.assertNotIn("!nur[k]", body)       # never by a plain lookup
        self.assertIn("if (!eigen(ERLAUBT, params.method)) throw", body); self.assertIn("if (!eigen(nur, k)) throw", body)
        self.assertIn("Object.prototype.hasOwnProperty.call(liste, name)", jxa)
        node = shutil.which("node")
        if not node:
            self.skipTest("node not installed")
        stand_in = ("const fs = require('fs'), vm = require('vm'); const calls = [];"
                    "const mm = new Proxy({}, {get: (o, name) => (args) => { calls.push(String(name)); return 'ok'; }});"
                    "let given = ''; const ctx = {Application: () => mm, ObjC: {import() {}, unwrap: x => x}, $: {NSUTF8StringEncoding: 4,"
                    " NSFileHandle: {fileHandleWithStandardInput: {get readDataToEndOfFile() { return given; }}},"
                    " NSString: {alloc: {initWithDataEncoding: (d, e) => e === 4 ? d : null}}}}; vm.createContext(ctx);"
                    "vm.runInContext(fs.readFileSync(process.argv[1], 'utf8') + '\\nthis.run = run;', ctx);"
                    "const out = JSON.parse(process.argv[2]).map(req => { const n = calls.length; let err = '';"
                    "given = JSON.stringify(req); try { ctx.run([]); } catch (e) { err = String(e.message); } return [calls.length > n, err]; });"
                    "console.log(JSON.stringify(out));")
        asked = [({"method": "exportAccounts", "args": None}, True), ({"method": "addTransaction", "args": {"account": "x"}}, True),
                 ({"method": "setTransaction", "args": {"id": 1, "categoryTo": "x"}}, True),
                 ({"method": "constructor", "args": None}, False), ({"method": "toString", "args": None}, False),
                 ({"method": "__proto__", "args": None}, False), ({"method": "hasOwnProperty", "args": "x"}, False),
                 ({"method": "createBankTransfer", "args": {}}, False), ({"method": ["addTransaction"], "args": {}}, False),
                 ({"method": "setTransaction", "args": {"id": 1, "toString": "x"}}, False),
                 ({"method": "setTransaction", "args": {"id": 1, "constructor": "x"}}, False),
                 ({"method": "setTransaction", "args": {"id": 1, "commentTo": "x"}}, False)]
        got = subprocess.run([node, "-e", stand_in, program.path("mm_bridge.jxa"), json.dumps([a for a, _ in asked])],
                             capture_output=True, text=True, timeout=60)
        self.assertEqual(got.returncode, 0, got.stderr[-400:])
        for (req, through), (went, err) in zip(asked, json.loads(got.stdout)):
            self.assertEqual(went, through, (req, err))
            self.assertEqual(bool(err), not through, (req, err))
            if err:
                self.assertIn("nicht erlaubt", err)


class BridgeCall(unittest.TestCase):
    def test_nothing_of_a_booking_in_the_process_list(self):
        """Every program of the Mac reads the arguments of the others: osascript is given only the script's path -- amount, payee
        and text go over its standard input, umlauts and emoji unharmed."""
        import subprocess
        import mm_bridge as B
        asked = []
        def run(cmd, **k):
            asked.append((cmd, k)); return subprocess.CompletedProcess(cmd, 0, "", "")
        booking = {"account": "Bär & Söhne 😀", "amount": -1234.56, "payee": "Frei \"Erfunden\"", "purpose": "Miete\nJuni"}
        with unittest.mock.patch.object(B, "is_running", lambda: True), unittest.mock.patch.object(B.subprocess, "run", run):
            B.Bridge(dry_run=False)._call("addTransaction", booking)
            B.Bridge()._call("exportAccounts", None)
        self.assertEqual([c for c, _ in asked], [["osascript", "-l", "JavaScript", B.JXA_FILE]] * 2)
        self.assertEqual([json.loads(k["input"]) for _, k in asked], [{"method": "addTransaction", "args": booking}, {"method": "exportAccounts", "args": None}])
        self.assertTrue(all(k["encoding"] == "utf-8" and k["timeout"] for _, k in asked))


class MarkTests(unittest.TestCase):
    """Kontor's mark reads "#kontor-<kind>-..." (so MoneyMoney shows who made a booking). Nothing else is one -- also not the
    "#mm-..." of versions before 3.12: such a booking is one of your own, like any other."""

    def test_only_kontors_mark_is_one(self):
        from model import marks_in, has_mark
        import rules
        self.assertEqual(marks_in("Zinsen · #kontor-zins-2026-01 und #kontor-wert-20260101-2"), ["#kontor-zins-2026-01", "#kontor-wert-20260101-2"])
        self.assertEqual(marks_in("Zinsen · #mm-zins-2026-01"), []); self.assertEqual(marks_in(None), [])
        self.assertTrue(has_mark("x #kontor-tx-5")); self.assertFalse(has_mark("x #mm-tx-5")); self.assertFalse(has_mark("#kontor kein Zeichen"))
        self.assertTrue(rules.is_value_tag("#kontor-wert-20260101-1"))
        self.assertFalse(rules.is_value_tag("#kontor-spiegel-20260101-1")); self.assertFalse(rules.is_value_tag("#mm-wert-20260101-1"))
        self.assertEqual(rules.bkey("a", "#kontor-zins-2026-01"), "a|#kontor-zins-2026-01")
        today = date(2026, 11, 4)
        # everything Kontor booked: nothing is proposed again
        led = make_ledger({"ga.vd": -1200000.0}, F.ga_transactions(today))
        cfg = company_cfg(loans=[loan_cfg()])
        res = plan_all(led, cfg, today)
        self.assertTrue(res.proposals); self.assertTrue(all(p.tag.startswith("#kontor-") and p.tag in p.purpose for p in res.proposals))
        booked = led.without_planned(keep=[p.key for p in res.proposals])
        self.assertEqual(plan_all(booked.fork(), cfg, today).proposals, [])
        # the same bookings under another mark are not Kontor's but yours, like any you made by hand -- and as such they still
        # count where they stand as Kontor made them: interest by its text and month, a repayment or a mirrored booking by an
        # equal one, the value by the balance (one you changed since, or moved, is no longer found by its mark)
        other = led.without_planned(keep=[p.key for p in res.proposals])
        for t in other.txs:
            t.purpose = t.purpose.replace("#kontor-", "#mm-")
        self.assertEqual(other.kontor_marked(), set())
        again = plan_all(other.fork(), cfg, today)
        self.assertEqual(again.proposals, []); self.assertEqual(again.warnings, [])
        self.assertTrue(any("Zinsen selbst gebucht" in i for i in again.info), again.info)
        o = F.tx("gb.kap.a", date(2026, 9, 1), -5000.0, "Ich", "Einlage")
        m = F.tx("priv.bet.gb", date(2026, 9, 1), 5000.0, "Beta GbR", "Einlage · #mm-gk-%d" % o["id"])
        mc = company_cfg(companies=[], account_mirrors=[{"a": F.uid("priv.bet.gb") + " | B", "b": F.uid("gb.kap.a") + " | K", "from_date": "all"}])
        r = plan_all(booked_ledger([o, m]), mc, today)
        self.assertEqual(r.proposals, []); self.assertEqual(r.warnings, [])
        import service
        self.assertEqual(service.kontor_bookings(other), [])                                # not in the list of Kontor's bookings either
        # a decision not to book: by account and mark
        z = next(p for p in res.proposals if p.kind == "interest")
        left = plan_all(make_ledger({"ga.vd": -1200000.0}, F.ga_transactions(today)), dict(cfg, not_book=[{"key": z.account_uuid + "|" + z.tag}]), today)
        self.assertNotIn(z.tag, [p.tag for p in left.proposals])

    def test_a_mark_someone_sent_makes_no_account_bookable(self):
        """The purpose of a payment is written by its sender. A mark of Kontor in it must not make a bank account one that Kontor
        books into: only a booking as Kontor makes them counts (nothing a bank adds -- no account of the other side, no
        booking text)."""
        today = date(2026, 11, 4)
        giro = F.uid("priv.giro")
        plain = make_ledger({}, [])
        self.assertEqual(plain.fetch_kind(giro)[0], "online"); self.assertFalse(plain.writable(giro))
        for sent in (F.tx("priv.giro", date(2026, 10, 1), 0.01, "Fremder", "Rechnung 4711 #kontor-ref-2026", counter_iban="DE02300209000106531065"),
                     F.tx("priv.giro", date(2026, 10, 1), 0.01, "Fremder", "#kontor-zins-2026-09", booking_text="Gutschrift"),
                     F.tx("priv.giro", date(2026, 10, 1), 0.01, "Fremder", "#kontor-wert-20261001-1", counter_iban="DE02300209000106531065", booking_text="Überweisung")):
            led = make_ledger({}, [sent])
            self.assertEqual(led.fetch_kind(giro), ("online", "s_grund_bank"), sent["purpose"])
            self.assertFalse(led.writable(giro))
            self.assertEqual(led.kontor_marked(), set())
        # a booking of Kontor's own (a name and a purpose, nothing else) still shows an account kept by hand
        own = make_ledger({}, [F.tx("priv.giro", date(2026, 10, 1), 12.0, "Alpha GbR", "Zinsen 09/2026 · #kontor-zins-2026-09")])
        self.assertEqual(own.fetch_kind(giro)[0], "offline"); self.assertEqual(own.kontor_marked(), {giro})
        # and a bank account with such a payment gets no booking from a rule that names it
        cfg = company_cfg(companies=[], account_mirrors=[{"a": giro + " | Giro", "b": F.uid("priv.bet.gb") + " | B", "from_date": "all"}])
        sent = F.tx("priv.giro", date(2026, 10, 1), 0.01, "Fremder", "Rechnung #kontor-ref-2026", counter_iban="DE02300209000106531065")
        res = plan_all(make_ledger({}, [sent, F.tx("priv.bet.gb", date(2026, 10, 2), 500.0, "Beta GbR", "Einlage")]), cfg, today)
        self.assertNotIn(giro, [p.account_uuid for p in res.proposals])

    def test_a_mark_someone_sent_makes_no_payment_kontors(self):
        """... nor a payment one of Kontor's own bookings: a tenant's "Miete April #kontor-gk-1" stays rent in the tax overview (it
        was left out as a transfer), a debit with a mark in its text still needs a category (it never showed under Kategorisieren).
        Kontor's own bookings -- a name and a purpose, nothing a bank adds -- stay out as before; so does a payment Kontor marked
        in its comment (only you and Kontor write that)."""
        import categorize as C
        import model
        import core
        import tax
        today = date(2026, 11, 4)
        iban, rent = "DE02120300000000202051", "Vermietung\\Parkweg\\Mieteinnahmen"
        txs = [F.tx("ga.kk", date(2026, 3, 1), 9500.0, "Mieter", "Miete März", rent, iban, booking_text="Gutschrift"),
               F.tx("ga.kk", date(2026, 4, 1), 9500.0, "Mieter", "Miete April #kontor-gk-1", rent, iban, booking_text="Gutschrift"),
               F.tx("ga.kk", date(2026, 5, 1), 9500.12, "Mieter", "Miete Mai #kontor-tx-7", rent, iban),
               F.tx("ga.kk", date(2026, 6, 1), 9500.0, "Mieter", "Miete Juni #kontor-wert-20260601-1", rent, booking_text="Gutschrift"),
               F.tx("ga.kk", date(2026, 5, 2), -40.0, "Shop", "Bestellung #kontor-x-1", "", "DE02100100100006820101", booking_text="Lastschrift"),
               F.tx("ga.kk", date(2026, 5, 3), 700.0, "Alpha GbR", "Einlage · #kontor-gk-55", ""),                    # Kontor's own, as it makes them
               F.tx("ga.kk", date(2026, 7, 1), -6000.0, "Verkäufer", "Rate", "Vermietung\\Parkweg\\Hausgeld", F.SELLER_IBAN, comment="#kontor-tx-9")]
        led = make_ledger({}, txs)
        by = {t.id: t for t in led.txs}
        mine = [by[r["id"]] for r in txs]                    # (in the order above)
        self.assertEqual([(model.kontor_made(t), model.own_booking(t)) for t in mine],
                         [(False, False), (False, False), (False, False), (False, False), (False, False), (True, True), (False, False)])
        cfg = core.merged_config({"areas": [{"id": "ga", "name": "Alpha GbR", "kind": "company", "accounts": [F.uid("ga")]}]})
        y = tax.build_tax(led, cfg, today)["entities"][0]["years"]["2026"]
        park = y["properties_list"]["Parkweg"]
        self.assertEqual((park["income_sum"], park["deductible_costs"]), (38000.12, 0.0))           # four rents, to the cent; the marked payment a transfer
        self.assertEqual(y["uncategorized_flag"], {"amount": -40.0, "count": 1})                    # the debit -- not Kontor's own booking
        banks = {F.uid("ga.kk")}
        res = C.open_items(C.empty(), led, {u: "ga" for u in led.accounts}, banks=banks)
        self.assertEqual((res["open"], [g["name"] for g in res["groups"]]), (1, ["Shop"]))
        self.assertEqual([C.needs_category(t, banks) for t in mine], [True, True, True, True, True, False, True])
        import service                                       # ... and the list of Kontor's bookings names only its own
        self.assertEqual([(b["mark"], b["amount"]) for b in service.kontor_bookings(led)], [("#kontor-gk-55", 700.0)])
        d = C.empty(); C.learn(d, led)                       # the suggestions learn from the tenant's payments, marked or not
        self.assertEqual([(r["name_is"], r["category"], r["hits"]) for r in d["rules"] if r.get("name_is") == "mieter"], [("mieter", "Vermietung / Parkweg / Mieteinnahmen", 4)])


class ReferenceTests(unittest.TestCase):
    """What points to something else finds it: help sections in both languages, help icons, the addresses the interface calls."""

    def test_the_tabs_of_a_shared_page_are_named_with_it(self):
        """A tab of Steuer (PART_OF: one row for two parts) is written with the page's name -- in the help, the interface and the
        descriptions: only that opens it (helpAppLinks); "Buchhaltung → Kennzahlen", its second part's old name, leads nowhere."""
        root = program.ROOT
        read = lambda *p: open(os.path.join(root, *p), encoding="utf-8").read()
        js, i18 = read("web", "app.js"), read("web", "i18n.js"); cat = json.loads(i18[i18.index("{"):i18.rindex("}") + 1])
        subs = js[js.index("const SUB_LABEL = {"):]; subs = subs[:subs.index("}};")]
        keys = [k for tab in ("tax", "accounting") for k in re.findall(r": '(\w+)'", re.search(r"\b%s: \{([^}]*)\}?" % tab, subs[subs.index("accounting: {"):]).group(1))]
        self.assertGreaterEqual(len(keys), 8, keys)
        texts = {"i18n de": "\n".join(v[0] for v in cat.values()), "i18n en": "\n".join(v[1] for v in cat.values()), "help.de.md": read("docs", "help.de.md"), "help.en.md": read("docs", "help.en.md"),
                 **{n: read("docs", "ui", n) for n in os.listdir(os.path.join(root, "docs", "ui")) if n.endswith(".md")}}
        for name, text in texts.items():
            en = name in ("i18n en", "help.en.md"); page = cat["steuer"][en]
            wrong = re.findall(r"(?:%s) → (?:%s)\b" % ("[Bb]ookkeeping|[Ff]inancials" if en else "Buchhaltung|Abschlüsse", "|".join(re.escape(cat[k][en]) for k in keys)), text)
            self.assertEqual(wrong, [], "%s: write %s → …" % (name, page))

    def test_help_icons_sections_and_addresses(self):
        import re as _re
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        read = lambda *p: open(os.path.join(root, *p), encoding="utf-8").read()   # noqa: E731
        js, de, en, svc = read("web", "app.js"), read("docs", "help.de.md"), read("docs", "help.en.md"), open(program.path("service.py"), encoding="utf-8").read()
        a_de, a_en = set(_re.findall(r'<a id="([\w-]+)"', de)), set(_re.findall(r'<a id="([\w-]+)"', en))
        self.assertEqual(a_de, a_en)                                               # the same sections in both languages
        self.assertEqual(len(_re.findall(r"^#{2,3} ", de, _re.M)), len(_re.findall(r"^#{2,3} ", en, _re.M)))
        block = js[js.index("const H = {"):js.index("const HELP_AT")]
        tips = set(_re.findall(r"^\s*(\w+):", block, _re.M)) | set(_re.findall(r"[,{]\s*(\w+): t\(", block))
        at = js[js.index("const HELP_AT = {"):]; at = dict(_re.findall(r"(\w+): '([\w-]+)'", at[:at.index("};")]))
        self.assertFalse(sorted(set(_re.findall(r"hq\('(\w+)'\)", js)) - tips - {"schluessel"}), "help icon without a text")
        self.assertFalse(sorted(v for v in at.values() if v not in a_de), "help icon pointing to a section that is not there")
        self.assertFalse(sorted(k for k in at if k not in tips), "section for a help icon that is not there")
        # beside every page title: its line of text and its section (the general settings: the line only)
        i18 = read("web", "i18n.js"); cat = json.loads(i18[i18.index("{"):i18.rindex("}") + 1])
        pg = js[js.index("const PAGE_HELP = {"):]; pg = dict(_re.findall(r"'?([\w/]+)'?: '([\w-]*)'", pg[:pg.index("};")]))
        self.assertTrue(len(pg) > 20 and all(v in a_de for v in pg.values() if v), pg)
        self.assertFalse(sorted(k for k in pg if "page_" + k.replace("/", "_") not in cat), "page without its line of text")
        self.assertTrue(set(pages) - {"help"} <= {k.split("/")[0] for k in pg} if (pages := set(_re.findall(r"(\w+):", js[js.index("const TITLES"):][:js[js.index("const TITLES"):].index("};")]))) else True)
        links = set(_re.findall(r"#help/([\w-]+)", js)) | set(_re.findall(r"more\('([\w-]+)'\)", js))
        self.assertFalse(sorted(x for x in links if x not in a_de))
        for text in (de, en):
            for img in _re.findall(r"\]\((img/[\w/.-]+)\)", text):
                self.assertTrue(os.path.exists(os.path.join(root, "docs", img)), img)
        known = set(_re.findall(r'"(/api/[\w/-]+)"', svc))
        used = set(_re.findall(r"api\(\s*[`'](/api/[\w/-]+)", js)) | set(_re.findall(r"fetch\(\s*[`'](/api/[\w/-]+)", js))
        self.assertFalse(sorted(e for e in used if e not in known and not any(e.startswith(k) for k in known if k.endswith("/"))), "address the service does not know")
        titles = js[js.index("const TITLES"):]; pages = set(_re.findall(r"(\w+):", titles[:titles.index("};")]))
        self.assertFalse(sorted(x for x in set(_re.findall(r'href="#(\w+)["/]', js + read("web", "index.html"))) if x not in pages), "link to a page that is not there")


class FileFormatTests(unittest.TestCase):
    """Packages and backups from before 3.18.0: refused with a clear message (nothing older is read or converted -- the
    user sets Kontor up anew with 3.18.0)."""

    def test_old_package_refused(self):
        import core
        self.assertEqual(core.FILE_FORMAT_SINCE, (3, 18, 0))
        cur = core.merged_config({})
        with mock.patch.object(core, "LOADED_VERSION", "3.18.4"):
            for v in ("3.17.999", "3.17.0", "3.16.99", "3.14.9", "2.0", "kaputt"):
                with self.assertRaises(ValueError) as e:
                    core.import_package(cur, {"kontor_package": 1, "version": v, "config": {"areas": []}}, None, "replace")
                self.assertIn("3.18.0", str(e.exception)); self.assertIn(v, str(e.exception))
            for v in ("3.18.0", "3.18.4", "3.19.2", "4.0.0"):
                cfg, _, _ = core.import_package(cur, {"kontor_package": 1, "version": v, "config": {"areas": []}}, None, "merge")
                self.assertEqual(cfg["areas"], [])
        # what this very version wrote is read, whatever its number (while 3.18.0 is being made, the tests' own files)
        with mock.patch.object(core, "LOADED_VERSION", "3.17.200"):
            core.import_package(cur, {"kontor_package": 1, "version": "3.17.200", "config": {"areas": []}}, None, "merge")
            with self.assertRaises(ValueError):
                core.import_package(cur, {"kontor_package": 1, "version": "3.17.199", "config": {"areas": []}}, None, "merge")
        core.import_package(cur, {"config": {"areas": []}}, None, "merge")          # written by hand, no version: current

    def test_the_page_names_the_same_boundary(self):
        # an unencrypted backup is refused by the page itself, with the same sentence: its boundary is the service's
        import core
        here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        js = open(os.path.join(here, "web", "app.js"), encoding="utf-8").read()
        self.assertIn("const FILE_SINCE = '%s';" % ".".join(map(str, core.FILE_FORMAT_SINCE)), js)
        self.assertIn("t('s_datei_zu_alt', obj.version || '?', FILE_SINCE)", js)
