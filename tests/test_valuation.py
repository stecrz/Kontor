"""The value of a participation by the method chosen for it (valuation.py): calculated by hand, to the cent -- EBITDA from the
cash flow, adjustments, the bridge from enterprise to equity value, net asset value, several levels, circles, and what is not
known (then: no value, a reason, no booking)."""
from __future__ import annotations

import json
import random
import shutil
import tempfile
import unittest
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal
from typing import Dict, List, Optional

__import__("program")  # the program's parts on the path (src/<area>/), also when run alone
import core
import fixtures as F
import rules
import valuation
from model import Ledger, accounts_from_export, month_end, tx_from_export

TODAY = date(2026, 11, 18)
MONTHS = [(2025, 11), (2025, 12)] + [(2026, m) for m in range(1, 11)]          # the last twelve finished ones on TODAY


def world(balances: Optional[Dict[str, float]] = None, txs: Optional[List[dict]] = None, refresh: Optional[date] = None) -> Ledger:
    """A person, a holding company and the company below it. Each account's balance: what its bookings add up to plus the
    opening balance given here (none: it began at nothing)."""
    open_, txs = balances or {}, txs or []
    group = lambda key, name, depth: F.acc(key, name, depth, "Kontengruppe", True)
    raw = [group("v.p", "Privat", 0), F.acc("v.p.giro", "Privatkonto", 1, "Girokonto", bank="12030000"),
           group("v.p.bet", "Beteiligungen", 1), F.acc("v.p.h", "Anteil Nordwind Holding", 2, "Offline-Konto"),
           F.acc("v.p.b", "Anteil Seefeld Technik", 2, "Offline-Konto"),
           group("v.h", "Nordwind Holding GmbH", 0), F.acc("v.h.kk", "Holding Geschäftskonto", 1, "Girokonto", bank="12030000"),
           group("v.h.bet", "Beteiligungen", 1), F.acc("v.h.b", "Anteil Seefeld Technik GmbH", 2, "Offline-Konto"),
           group("v.b", "Seefeld Technik GmbH", 0), F.acc("v.b.kk", "Geschäftskonto", 1, "Girokonto", bank="12030000"),
           F.acc("v.b.fest", "Festgeld", 1, "Festgeldanlage"), F.acc("v.b.dar", "Investitionsdarlehen", 1, "Darlehenskonto"),
           group("v.b.sach", "Sachwerte", 1), F.acc("v.b.masch", "Maschinen", 2, "Offline-Konto"),
           group("v.b.immog", "Immobilien", 1), F.acc("v.b.halle", "Halle Hafenstraße", 2, "Offline-Konto")]
    for a in raw:
        if not a["group"]:
            a["balance"] = [[round(open_.get(next(k for k in KEYS if F.uid(k) == a["uuid"]), 0.0)
                                   + sum(t["amount"] for t in txs if t["accountUuid"] == a["uuid"]), 2), "EUR"]]
            if refresh and a["bankCode"]:
                a["refreshTimestamp"] = F._dt(refresh)
            elif a["bankCode"]:
                a["refreshTimestamp"] = F._dt(TODAY)
    led = Ledger(accounts_from_export(raw), tx_from_export(txs))
    led.since = date(2000, 1, 1)
    return led


KEYS = ("v.p.giro", "v.p.h", "v.p.b", "v.h.kk", "v.h.b", "v.b.kk", "v.b.fest", "v.b.dar", "v.b.masch", "v.b.halle")
CATEGORIES = {"positions": {"Umsatz": "revenue", "Gehälter": "staff", "Material": "goods", "Körperschaftsteuer": "taxes", "Umsatzsteuer": "vat",
                            "Darlehenszinsen": "loan_interest", "Zinserträge": "capital_income", "Miete Halle": "operations"}}


def config(valuations: Optional[Dict[str, dict]] = None, holder: str = "v.p.b", share: float = 0.25, form: str = "corporation", **over) -> dict:
    """Seefeld Technik held by `holder` (you directly, or the holding), its methods in `valuations` (area -> valuation)."""
    v = valuations or {}
    company = lambda aid, ref: dict({"area": aid, "participation": F.uid(ref) + " | x", "cycle": "daily"}, **({"valuation": v[aid]} if aid in v else {}))
    return core.merged_config(dict({
        "areas": [{"id": "p", "name": "Privat", "kind": "private", "form": "private", "main_area": True, "accounts": [F.uid("v.p") + " | Privat"]},
                  {"id": "h", "name": "Nordwind Holding GmbH", "form": "corporation", "kind": "company", "share": 0.6, "accounts": [F.uid("v.h") + " | H"]},
                  {"id": "b", "name": "Seefeld Technik GmbH", "form": form, "kind": "company", "share": share, "accounts": [F.uid("v.b") + " | B"]}],
        "companies": [company("h", "v.p.h"), company("b", holder)],
        "cashflow": CATEGORIES}, **over))


def business(revenue: float = 10000.0, staff: float = -4000.0, months=MONTHS, account: str = "v.b.kk", extra: Optional[List[dict]] = None) -> List[dict]:
    """A month's revenue and pay for each of `months` (paid on the 5th and the 28th)."""
    out = []
    for y, m in months:
        out += [F.tx(account, date(y, m, 5), revenue, "Kundin", "Rechnung", "Umsatz"), F.tx(account, date(y, m, 28), staff, "Team", "Gehalt", "Gehälter")]
    return out + (extra or [])


def adds_up(case: unittest.TestCase, d: dict) -> None:
    """Every sum of a derivation is what stands above it, to the cent -- as anyone checks it with a pencil."""
    run, factor = 0.0, None
    for x in d["lines"]:
        if x["k"] == "group":
            case.assertAlmostEqual(x["amount"], round(sum(i["amount"] for i in x["items"]), 2), 2, x)
        if x["k"] in ("item", "group", "floor", "open"):
            run = round(run + x["amount"], 2)
        elif x["k"] in ("factor", "share"):
            factor = x["factor"]
        elif x["k"] in ("sum", "result") and x["amount"] is not None:
            if factor is not None:
                run, factor = valuation.part(run, factor), None
            case.assertAlmostEqual(x["amount"], run, 2, d["lines"])
    if d["value"] is not None:
        case.assertEqual(d["target"], valuation.part(d["value"], d["share"]))
        case.assertEqual(run, d["target"])
        case.assertEqual(d["unknown"], [])
    else:
        case.assertTrue(d["unknown"])


class ValuationCase(unittest.TestCase):
    def plan(self, led: Ledger, cfg: dict, today: date = TODAY, area: str = "b"):
        res = rules.plan_all(led.fork(), cfg, today)
        pv = next(p for p in res.preview if p["kind"] == "participation" and p["area"] == area)
        d = res.values[area]
        adds_up(self, d)
        self.assertEqual(pv["soll"], d["target"])
        return res, pv, d

    def why(self, d: dict) -> List[str]:
        return [u[0] for u in d["unknown"]]


class EbitdaTests(ValuationCase):
    X6 = {"method": "ebitda", "multiples": [{"from_date": "", "factor": 6}]}

    def test_by_hand(self):
        """12 x (10,000 - 4,000) = 72,000 EBITDA; x 6 = 432,000; + bank 72,000 + 5,000 deposit - 100,000 loan = 409,000; a quarter
        of it 102,250.00. Machines and the hall are in the multiple; taxes on income, interest and the loan are no EBITDA."""
        extra = [F.tx("v.b.kk", date(2026, 3, 10), -3000.0, "Finanzamt", "KSt", "Körperschaftsteuer"),
                 F.tx("v.b.kk", date(2026, 6, 30), -1000.0, "Bank", "Zinsen", "Darlehenszinsen"),
                 F.tx("v.b.kk", date(2026, 6, 30), 200.0, "Bank", "Zinsen", "Zinserträge")]
        led = world({"v.b.kk": 0.0, "v.b.fest": 5000.0, "v.b.dar": -100000.0, "v.b.masch": 30000.0, "v.b.halle": 250000.0}, business(extra=extra))
        res, pv, d = self.plan(led, config({"b": self.X6}))
        cash = 72000.0 - 3000.0 - 1000.0 + 200.0
        self.assertEqual((d["ebitda"], d["multiple"], d["value"]), (72000.0, 6, 432000.0 + cash + 5000.0 - 100000.0))
        self.assertEqual((d["value"], d["target"], pv["soll"]), (405200.0, 101300.0, 101300.0))
        self.assertEqual((d["period"], d["source"], d["day"]), (["2025-11", "2026-10"], "cashflow", "2026-11-18"))
        self.assertEqual([(x["lbl"], x["amount"]) for x in d["left"]],
                         [(["fw_x_taxes"], -3000.0), (["fw_x_betrieb", "immobilien"], 250000.0), (["fw_x_betrieb", "sachwerte"], 30000.0)])
        p = [x for x in res.proposals if x.account_uuid == F.uid("v.p.b")]
        self.assertEqual([(x.amount, x.booking_date) for x in p], [(101300.0, TODAY)])
        self.assertIn("(Wert Seefeld Technik GmbH, EBITDA-Multiplikator)", p[0].purpose)

    def x(self, **more) -> dict:
        return dict(self.X6, **more)

    def test_adjustments(self):
        """Pay of 2,000 a month the owner does not take (since January: 10 of the 12 months), 1,000.01 of one-off costs over three
        months of which one lies in the window's first months, a yearly rent of 1,000 from July (4 twelfths): to the cent."""
        adj = [{"amount": -2000, "per": "month", "from": "2026-01", "to": "", "reason": "Übliches Geschäftsführergehalt"},
               {"amount": 1000.01, "per": "once", "from": "2025-09", "to": "2025-11", "reason": "Umzug"},
               {"amount": -1000, "per": "year", "from": "2026-07", "to": "", "reason": "Übliche Miete"},
               {"amount": 500, "per": "once", "from": "2025-10", "to": "", "reason": "Vor dem Zeitraum"}]
        _, _, d = self.plan(world(txs=business()), config({"b": self.x(adjustments=adj)}))
        # 1,000.01 / 3 months: 333.34 | 333.33 | 333.34 -- November is the third
        self.assertEqual([(x["name"], x["amount"]) for x in d["lines"] if x.get("adjustment")],
                         [("Übliches Geschäftsführergehalt", -20000.0), ("Umzug", 333.34), ("Übliche Miete", -333.33)])
        self.assertEqual(d["ebitda"], round(72000 - 20000 + 333.34 - 333.33, 2))
        self.assertEqual(d["value"], round(52000.01 * 6 + 72000.0, 2))

    def test_an_adjustment_adds_up_over_its_months(self):
        """Spread over any windows that touch one another, an amount is there once: to the cent."""
        for amount, n in ((1000.01, 3), (-0.05, 7), (99999.99, 12), (0.01, 24)):
            lo = valuation._idx("2025-04")
            a = {"amount": amount, "per": "once", "from": "2025-04", "to": valuation._mk(lo + n - 1)}
            for step in (1, 2, 5):
                got = [valuation.adjustment(a, i, i + step - 1) for i in range(lo - step, lo + n + step, step)]
                self.assertEqual(round(sum(x or 0 for x in got), 2), amount, (amount, n, step))

    def test_multiple_by_day(self):
        """6 until June, 6.5 from July 1st: the days before keep the old one, the bookings follow -- and a day before the first
        multiple has no value."""
        cfg = config({"b": self.x(multiples=[{"from_date": "2026-01-01", "factor": 6}, {"from_date": "2026-07-01", "factor": 6.5}])})
        cfg["companies"][1]["retroactive_from"] = "all"
        led = world(txs=business(months=[(2025, m) for m in range(1, 13)] + [(2026, m) for m in range(1, 11)]))
        res, _, d = self.plan(led, cfg)
        self.assertEqual((d["multiple"], d["value"]), (6.5, 72000 * 6.5 + 22 * 6000))
        booked = lambda until: round(sum(p.amount for p in res.proposals if p.account_uuid == F.uid("v.p.b") and p.booking_date <= until), 2)
        self.assertEqual(booked(date(2025, 12, 31)), 0.0)                                      # (no multiple yet)
        self.assertEqual(booked(date(2026, 6, 30)), round((72000 * 6 + 18 * 6000) / 4, 2))
        self.assertEqual(booked(date(2026, 7, 1)), round((72000 * 6.5 + 18 * 6000) / 4, 2))
        self.assertEqual(booked(TODAY), d["target"])

    def test_fiscal_year(self):
        """The last finished fiscal year, not the twelve months: to December 2025, or -- ending in June -- July 2025 to June 2026."""
        txs = business(1000.0, -400.0, [(2025, m) for m in range(1, 7)]) + business(3000.0, -1000.0, [(2025, m) for m in range(7, 13)]) \
            + business(5000.0, -2000.0, [(2026, m) for m in range(1, 11)])
        for end, want, period in ((None, 6 * 600 + 6 * 2000, ["2025-01", "2025-12"]), (6, 6 * 2000 + 6 * 3000, ["2025-07", "2026-06"]),
                                  (10, 2 * 2000 + 10 * 3000, ["2025-11", "2026-10"]), (11, None, ["2024-12", "2025-11"])):
            _, _, d = self.plan(world(txs=txs), config({"b": self.x(period="year", **({"year_end": end} if end else {}))}))
            self.assertEqual(d["period"], period)
            if want is None:
                self.assertEqual(d["unknown"], [["fw_u_monate", 11, "01/2025"]])
            else:
                self.assertEqual((d["ebitda"], d["value"]), (want, want * 6 + 6 * 600 + 6 * 2000 + 10 * 3000))

    def test_missing_months(self):
        """Eight months of history are no year: no value, no booking, what is booked stays -- and nothing is extrapolated."""
        led = world({"v.p.b": 5000.0}, business(months=MONTHS[4:]))
        res, pv, d = self.plan(led, config({"b": self.X6}))
        self.assertEqual((d["unknown"], pv["ist"], pv["soll"]), ([["fw_u_monate", 8, "03/2026"]], 5000.0, None))
        self.assertEqual([p for p in res.proposals if p.account_uuid == F.uid("v.p.b")], [])
        self.assertEqual(len([w for w in res.warnings if "Seefeld Technik GmbH" in w and "8 von 12 Monaten" in w]), 1, res.warnings)
        _, _, d = self.plan(world(), config({"b": self.X6}))
        self.assertEqual(self.why(d), ["fw_u_keine_buchungen"])

    def test_a_quiet_month_is_no_missing_one(self):
        """A month without a booking inside the history counts as what it is: nothing earned."""
        _, _, d = self.plan(world(txs=business(months=[m for m in MONTHS if m != (2026, 8)])), config({"b": self.X6}))
        self.assertEqual((d["ebitda"], d["unknown"]), (66000.0, []))

    def test_history_that_begins_with_a_balance(self):
        """The account held money before its first booking here: its first month may lack some -- it counts from the next one."""
        _, _, d = self.plan(world({"v.b.kk": 1500.0}, business()), config({"b": self.X6}))
        self.assertEqual(d["unknown"], [["fw_u_monate_konto", 11, "12/2025", "Geschäftskonto"]])
        _, _, d = self.plan(world({"v.b.kk": 1500.0}, business(months=[(2025, 10)] + MONTHS)), config({"b": self.X6}))
        self.assertEqual((d["ebitda"], d["value"]), (72000.0, 72000.0 * 6 + 1500 + 13 * 6000))

    def test_last_fetched_before_the_month_was_over(self):
        """Fetched on October 20th: October may lack bookings. The twelve months end with September, and it says so."""
        led = world(txs=business(months=[(2025, 9), (2025, 10)] + MONTHS), refresh=date(2026, 10, 20))
        _, _, d = self.plan(led, config({"b": self.X6}))
        self.assertEqual((d["period"], d["ebitda"]), (["2025-10", "2026-09"], 72000.0))
        self.assertEqual(d["notes"], [["fw_n_abruf", "Geschäftskonto", "20.10.2026"]])

    def test_without_a_category(self):
        """A booking nobody assigned may be anything: no EBITDA from a guess; the value names how many, and which."""
        loose = [F.tx("v.b.kk", date(2026, 4, 2), -1234.56, "Unbekannt AG", "Rechnung 7"), F.tx("v.b.kk", date(2026, 9, 9), 200.0, "Kunde", "Nachzahlung")]
        res, _, d = self.plan(world(txs=business(extra=loose)), config({"b": self.X6}))
        self.assertEqual(d["unknown"], [["fw_u_ohne_kategorie", 2, "−1.034,56 €", "11/2025", "10/2026"]])
        self.assertEqual(sorted(d["ids"]), sorted(t["id"] for t in loose))
        self.assertEqual([x["amount"] for x in d["lines"] if x["k"] == "sum"], [None])
        self.assertFalse([p for p in res.proposals if p.account_uuid == F.uid("v.p.b")])
        before = [F.tx("v.b.kk", date(2025, 10, 9), -50.0, "Unbekannt AG", "Rechnung 1")]             # (before the twelve months: no matter)
        _, _, d = self.plan(world(txs=business(months=[(2025, 10)] + MONTHS, extra=before)), config({"b": self.X6}))
        self.assertEqual((d["unknown"], d["ebitda"]), ([], 72000.0))

    def test_loss(self):
        """A multiple of a loss is no value: unknown with the reason, never a negative worth; nothing is booked."""
        for staff, want in ((-11000.0, -12000.0), (-10000.0, 0.0)):
            res, _, d = self.plan(world({"v.b.fest": 500000.0}, business(staff=staff)), config({"b": self.X6}))
            self.assertEqual((self.why(d), d["value"]), (["fw_u_negativ"], None))
            self.assertEqual([x["amount"] for x in d["lines"] if x["k"] == "sum"], [want])
            self.assertFalse([p for p in res.proposals if p.account_uuid == F.uid("v.p.b")])
        adj = [{"amount": 13000, "per": "once", "from": "2026-02", "to": "", "reason": "Einmalige Abfindung"}]        # (a one-off made the loss)
        _, _, d = self.plan(world({"v.b.fest": 500000.0}, business(staff=-11000.0)), config({"b": self.x(adjustments=adj)}))
        self.assertEqual((d["ebitda"], d["value"]), (1000.0, 6000.0 - 12000.0 + 500000.0))

    def test_more_debts_than_worth(self):
        """The bridge falls below zero: a company with limited liability is worth nothing to its owner, a partner in a partnership
        answers for it."""
        for form, value, floor in (("corporation", 0.0, [["fw_l_haftung"]]), ("trading_partnership", -96000.0, [])):
            _, _, d = self.plan(world({"v.b.dar": -600000.0}, business()), config({"b": self.X6}, form=form))
            self.assertEqual((d["value"], d["target"]), (value, value / 4))
            self.assertEqual([x["lbl"] for x in d["lines"] if x["k"] == "floor"], floor)

    def test_what_the_business_does_not_need(self):
        """The hall is let to others: it counts beside the multiple once you say so -- the machines stay in it."""
        led = world({"v.b.masch": 30000.0, "v.b.halle": 250000.0}, business())
        _, _, d = self.plan(led, config({"b": self.x(extra=[F.uid("v.b.halle") + " | Halle Hafenstraße"])}))
        self.assertEqual(d["value"], 432000.0 + 72000.0 + 250000.0)
        self.assertEqual([x["amount"] for x in d["left"]], [30000.0])

    def test_depreciation_and_vat(self):
        """A depreciation booked in the asset's account is no expense here (EBITDA is before it); VAT received and paid stays in,
        as the cash flow has it."""
        extra = [F.tx("v.b.masch", date(2026, 5, 31), -2500.0, "", "AfA", "Material"),
                 F.tx("v.b.kk", date(2026, 5, 10), -900.0, "Finanzamt", "USt", "Umsatzsteuer")]
        _, _, d = self.plan(world({"v.b.masch": 30000.0}, business(extra=extra)), config({"b": self.X6}))
        self.assertEqual(d["ebitda"], 72000.0 - 900.0)
        self.assertEqual([(x["lbl"][0], x["amount"]) for x in d["left"]], [("fw_x_book", -2500.0), ("fw_x_betrieb", 27500.0)])

    def test_cash_goes_the_value_goes(self):
        """Money taken out lowers the value by as much, at once -- the multiple is of what is earned, not of what lies there."""
        led = world(txs=business())
        _, _, before = self.plan(led, config({"b": self.X6}))
        led = world(txs=business(extra=[F.tx("v.b.kk", TODAY, -40000.0, "Gesellschafter", "Ausschüttung", "Umbuchung", F.uid("v.p.giro"))]))
        _, _, after = self.plan(led, config({"b": self.X6}))
        self.assertEqual((before["value"] - after["value"], before["target"] - after["target"]), (40000.0, 10000.0))

    def test_minority_to_the_cent(self):
        """A third of 33.33 % and a value with cents: rounded once, half up, on the exact product."""
        led = world({"v.b.fest": 0.37}, business(revenue=8123.45, staff=-4567.89))
        e = round(12 * (8123.45 - 4567.89), 2)
        for share, want in ((0.3333, "82229.13"), (0.4999, "123327.49"), (0.005, "1233.56")):
            _, _, d = self.plan(led, config({"b": self.x(multiples=[{"from_date": "", "factor": 4.75}])}, share=share))
            value = (Decimal(str(e)) * Decimal("4.75")).quantize(Decimal("0.01"), ROUND_HALF_UP) + Decimal(str(e)) + Decimal("0.37")
            self.assertEqual(Decimal(str(d["value"])), value)
            self.assertEqual(Decimal(str(d["target"])).quantize(Decimal("0.01")), (value * Decimal(str(share))).quantize(Decimal("0.01"), ROUND_HALF_UP))


    def test_which_tax(self):
        """Taxes on income stand below EBITDA, also when they come back; wage tax, a car's tax and a late charge are expenses.
        By hand: 12 x (10,000 - 4,000 - 1,500) - 600 - 45 = 53,355."""
        extra = [F.tx("v.b.kk", date(y, m, 10), -1500.0, "Finanzamt", "Anmeldung", "Personal\\Lohnsteuer") for y, m in MONTHS]
        extra += [F.tx("v.b.kk", date(2026, 2, 10), -600.0, "Hauptzollamt", "Bescheid", "Kfz-Steuer"),
                  F.tx("v.b.kk", date(2026, 3, 10), -45.0, "Finanzamt", "Bescheid", "Steuern\\Säumniszuschläge"),
                  F.tx("v.b.kk", date(2026, 3, 10), -7000.0, "Finanzamt", "Bescheid", "Steuern\\Gewerbesteuer"),
                  F.tx("v.b.kk", date(2026, 4, 10), 9000.0, "Finanzamt", "Erstattung Körperschaftsteuer 2024", "Steuererstattung")]
        _, _, d = self.plan(world(txs=business(extra=extra)), config({"b": self.X6}))
        self.assertEqual((d["ebitda"], [x["amount"] for x in d["left"] if x["lbl"] == ["fw_x_taxes"]]), (53355.0, [2000.0]))
        self.assertEqual(d["value"], 53355.0 * 6 + 55355.0)

    def test_a_tax_that_does_not_say_which(self):
        """"Steuern" alone: the booking's words decide -- where they are silent too, no value, and it says what to do."""
        tax = lambda words, amount=-1000.0: F.tx("v.b.kk", date(2026, 5, 10), amount, "Finanzamt", words, "Steuern")
        _, _, d = self.plan(world(txs=business(extra=[tax("KST 2025 und SOLZ"), tax("Lohnsteuer 04.26", -300.0)])), config({"b": self.X6}))
        self.assertEqual((d["ebitda"], d["unknown"]), (71700.0, []))
        loose = tax("Kassenzeichen 4711")
        _, pv, d = self.plan(world(txs=business(extra=[loose, tax("KST 2025")])), config({"b": self.X6}))
        self.assertEqual((self.why(d), d["ids"]), (["fw_u_steuerart"], [loose["id"]]))
        self.assertIn("1 Steuerzahlung (−1.000,00 €) von 11/2025 bis 10/2026 sagt nicht, welche Steuer", valuation.text(d["unknown"][0]))
        self.assertIsNone(pv["soll"])
        for words, kind in (("Steuern / Körperschaftsteuer", "income"), ("Personal / Steuern", "other"), ("Lohn- und Kirchensteuer", "other"), ("Steuern / USt", "other"),
                            ("Steuern", ""), ("KSt und Umsatzsteuer", ""), ("Solidaritätszuschlag", "income"), ("Gewerbesteuer", "income"), ("Fahrzeuge / Steuer", "other")):
            self.assertEqual(valuation.category_tax(words), kind, words)

    def test_an_account_quiet_for_years(self):
        """A deposit opened long ago that moved once lately: its history is known from its opening on -- all of it is read."""
        led = world({}, business(extra=[F.tx("v.b.fest", date(2019, 1, 2), 10000.0, "Eigene", "Anlage", "Umbuchung"), F.tx("v.b.fest", date(2026, 8, 3), -4000.0, "Eigene", "Teil", "Umbuchung")]))
        _, _, d = self.plan(led, config({"b": self.X6}, balance={"months_back": 24}))
        self.assertEqual(d["value"], 72000.0 * 6 + 72000.0 + 6000.0)


def files(windows=(), balances=()) -> dict:
    """What accounting.Books.worth says of the company: windows (end month, parts in cents, why), balances (month, posts in cents, why)."""
    n = lambda mk: "%04d-%02d" % divmod(int(mk[:4]) * 12 + int(mk[5:]) - 1 - 11, 12)
    first = lambda mk: "%s-%02d" % (n(mk)[:4], int(n(mk)[5:]) + 1)
    return {"mark": "1", "windows": [{"from": first(to), "to": to, "v": sum(p.values()), "parts": p, "names": ["susa.csv"], "why": list(why)} for to, p, why in windows],
            "balances": [{"to": to, "posts": p, "why": list(why)} for to, p, why in balances]}


class BooksTests(ValuationCase):
    """EBITDA out of the company's files, by hand."""
    X6 = EbitdaTests.X6
    YEAR = {"gross": 9000000, "personnel": -3000000}          # 60,000.00
    OPEN = [["fw_f_offen", 2, "susa.csv"]]

    def books(self, *a, **more) -> Ledger:
        led = world({"v.b.dar": -100000.0}, business(extra=more.pop("extra", None)))
        led.books = lambda area: files(*a) if area == "b" else files()
        return led

    def test_by_hand(self):
        """60,000 x 6 = 360,000. In the books on 31 Oct: loans 130,000, cash 75,000; the accounts that evening: loan 100,000, bank 72,000 --
        30,000 of debt and 3,000 of cash on no account. 360,000 + 72,000 - 100,000 - 30,000 + 3,000 = 305,000; a quarter 76,250."""
        led = self.books([("2026-10", self.YEAR, [])], [("2026-10", {"loans_bank": 10000000, "loans_other": 3000000, "cash": 7500000, "provisions": 400000}, [])])
        res, _, d = self.plan(led, config({"b": self.X6}))
        self.assertEqual((d["ebitda"], d["value"], d["target"], d["source"], d["period"]), (60000.0, 305000.0, 76250.0, "books", ["2025-11", "2026-10"]))
        self.assertEqual([(x["lbl"][0], x["amount"]) for x in d["lines"] if x.get("lbl") and x["lbl"][0].startswith("fw_l_buch")], [("fw_l_buch_schulden", -30000.0), ("fw_l_buch_geld", 3000.0)])
        self.assertIn((["fw_x_buch_rueckstellungen", "31.10.2026"], -4000.0), [(x["lbl"], x["amount"]) for x in d["left"]])
        self.assertIn(["fw_n_vergleich", "11/2025", "10/2026", "72.000,00 €"], d["notes"])          # (what the cash flow says beside it)
        self.assertIn("(Wert Seefeld Technik GmbH, EBITDA-Multiplikator laut Buchhaltung)", res.proposals[-1].purpose)

    def test_the_debts_follow_the_accounts_since(self):
        """10,000 paid off since the books' day, out of the bank: the value stays; 5,000 taken out: it is 5,000 less."""
        sheet = [("2026-10", {"loans_bank": 13000000, "cash": 7200000}, [])]
        base = self.plan(self.books([("2026-10", self.YEAR, [])], sheet), config({"b": self.X6}))[2]["value"]
        paid = [F.tx("v.b.kk", date(2026, 11, 3), -10000.0, "Bank", "Tilgung", "Umbuchung"), F.tx("v.b.dar", date(2026, 11, 3), 10000.0, "Bank", "Tilgung", "Umbuchung")]
        # (an account with a single booking begins with it: the loan gets an earlier one)
        early = [F.tx("v.b.dar", date(2025, 11, 1), -100000.0, "Bank", "Auszahlung", "Umbuchung")]
        for more, off in ((paid, 0.0), ([F.tx("v.b.kk", date(2026, 11, 3), -5000.0, "Ich", "Entnahme", "Umbuchung")], -5000.0)):
            led = world({}, business(extra=early + more))
            led.books = lambda area: files([("2026-10", self.YEAR, [])], sheet)
            self.assertEqual(self.plan(led, config({"b": self.X6}))[2]["value"], base + off)

    def test_open_files_do_not_count(self):
        """A file with lines to check: the cash flow goes on, and the page says why; a newer open one leaves the older sound one counting."""
        d = self.plan(self.books([("2026-10", self.YEAR, self.OPEN)]), config({"b": self.X6}))[2]
        self.assertEqual((d["source"], d["ebitda"]), ("cashflow", 72000.0))
        self.assertEqual(d["notes"], [["fw_n_buch_wartet", "11/2025", "10/2026"], ["fw_f_offen", 2, "susa.csv"]])
        d = self.plan(self.books([("2026-06", self.YEAR, []), ("2026-10", {"gross": 1}, self.OPEN)]), config({"b": self.X6}))[2]
        self.assertEqual((d["source"], d["ebitda"], d["period"][1]), ("books", 60000.0, "2026-06"))
        self.assertEqual([n[0] for n in d["notes"]], ["fw_n_buch_alt", "fw_n_buch_wartet", "fw_f_offen", "fw_n_vergleich", "fw_n_buch_ohne_bilanz"])
        d = self.plan(self.books([("2026-10", self.YEAR, self.OPEN)]), config({"b": dict(self.X6, source="books")}))[2]
        self.assertEqual(self.why(d), ["fw_u_keine_buchhaltung"])

    def test_old_books(self):
        """18 months old: they still count; a month more: unknown -- never quietly the cash flow again. As you choose it: the cash flow."""
        for to, why in (("2025-04", []), ("2025-03", ["fw_u_buchhaltung_alt"])):
            d = self.plan(self.books([(to, self.YEAR, [])]), config({"b": self.X6}))[2]
            self.assertEqual((d["source"], self.why(d)), ("books", why), to)
        d = self.plan(self.books([("2026-10", self.YEAR, [])]), config({"b": dict(self.X6, source="cashflow")}))[2]
        self.assertEqual((d["source"], d["ebitda"], d["notes"]), ("cashflow", 72000.0, []))

    def test_adjustments_of_one_source(self):
        adj = [{"amount": 1000, "per": "once", "from": "2026-05", "to": "", "reason": k or "beide", **({"source": k} if k else {})} for k in ("", "books", "cashflow")]
        led = self.books([("2026-10", self.YEAR, [])])
        for source, want in (("books", 62000.0), ("cashflow", 74000.0)):
            self.assertEqual(self.plan(led, config({"b": dict(self.X6, adjustments=adj, source=source)}))[2]["ebitda"], want)
        self.assertEqual(self.why(self.plan(led, config({"b": dict(self.X6, source="x")}))[2]), ["fw_e_quelle"])

    def test_partners(self):
        """What a corporation owes its partners is a debt, once; a partnership's may be capital: named beside it."""
        led = self.books([("2026-10", self.YEAR, [])], [("2026-10", {"payables_partners": 2000000, "loans_bank": 10000000, "cash": 7200000}, [])])
        a, b = (self.plan(led, config({"b": self.X6}, form=f))[2] for f in ("corporation", "trading_partnership"))
        self.assertEqual(a["value"], b["value"] - 20000.0)
        self.assertIn((["fw_x_buch_gesellschafter", "31.10.2026"], -20000.0), [(x["lbl"], x["amount"]) for x in b["left"]])

    def test_a_partners_loan_the_books_hold_among_the_others(self):
        """The 100,000 of a partner's loan stand in the books among the other loans, in Kontor on an account of the partner's: owed once.
        60,000 x 6 = 360,000 + 72,000 in the bank - 100,000 = 332,000 -- not 232,000. In the books' own line for partners: the same.
        Loans of 130,000 in the books: 30,000 more than the account shows, and those count."""
        for posts, want in (({"loans_other": 10000000, "cash": 7200000}, 332000.0), ({"payables_partners": 10000000, "cash": 7200000}, 332000.0),
                            ({"loans_other": 13000000, "cash": 7200000}, 302000.0), ({"loans_other": 4000000, "payables_partners": 6000000, "cash": 7200000}, 332000.0),
                            # (a bank's loan is never the partner's: 200,000 there and the 100,000 beside it)
                            ({"loans_bank": 20000000, "cash": 7200000}, 132000.0), ({"loans_bank": 20000000, "loans_other": 10000000, "cash": 7200000}, 132000.0)):
            led = self.books([("2026-10", self.YEAR, [])], [("2026-10", posts, [])])
            led.accounts[F.uid("v.b.dar")].name = "Gesellschafterdarlehen Muster"
            self.assertEqual(self.plan(led, config({"b": self.X6}))[2]["value"], want, posts)
        # the bank account 18,000 overdrawn that evening, the books name no bank's loan: what they say of it counts (0), the partner's loan
        # still once: 360,000 - 100,000 -- with the 18,000 among the bank's loans 18,000 less
        drawn = [F.tx("v.b.kk", date(2026, 10, 20), -90000.0, "Ich", "Entnahme", "Umbuchung")]
        for posts, want in (({"loans_other": 10000000}, 260000.0), ({"loans_other": 10000000, "loans_bank": 1800000}, 242000.0)):
            led = self.books([("2026-10", self.YEAR, [])], [("2026-10", posts, [])], extra=drawn)
            led.accounts[F.uid("v.b.dar")].name = "Gesellschafterdarlehen Muster"
            self.assertEqual(self.plan(led, config({"b": self.X6}))[2]["value"], want, posts)

    def test_another_source_waits_for_you(self):
        """Booked by the cash flow before, now by the books: the jump is never booked by itself -- once approved, what follows is."""
        cfg = config({"b": self.X6}, share=1.0)
        led = self.books()
        p = rules.plan_all(led.fork(), cfg, TODAY).proposals[-1]
        self.assertEqual(p.note, "")
        had = [F.tx("v.p.b", TODAY - timedelta(days=1), p.amount, p.payee, p.purpose.replace("20261118", "20261117"), "")]
        for purpose, noted in ((had[0]["purpose"], True), (had[0]["purpose"].replace("EBITDA-Multiplikator", "EBITDA-Multiplikator laut Buchhaltung"), False)):
            led = world({"v.b.dar": -100000.0}, business() + [dict(had[0], purpose=purpose)])
            led.books = lambda area: files([("2026-10", self.YEAR, [])])
            for auto in (False, True):
                got = [x for x in rules.plan_all(led.fork(), cfg, TODAY, auto=auto).proposals if x.account_uuid == F.uid("v.p.b")]
                self.assertEqual([bool(x.note) for x in got], [noted], purpose)

    def test_out_of_real_files(self):
        """From the files themselves to the value: a made-up firm's trial balances of two years, loaded, read, valued -- against its own entries."""
        import accounting as B
        import accounting_worlds as W
        from storage import Store
        folder = tempfile.mkdtemp(prefix="kontor-worth-")
        self.addCleanup(shutil.rmtree, folder, True)
        store = Store(folder)
        books = B.Books(store, lambda data: {})
        last = W.Company(5, 2025)
        firm = W.Company(5, 2026, before=last)
        for co, m in ((last, 10), (last, 12), (firm, 10)):
            books.add("b", "SuSa %d-%02d.csv" % (co.year, m), W.as_csv(W.trial_balance(co, m, random.Random(1), bal="signed")[0]))
        ask = B.for_values(store)
        self.assertEqual([w["to"] for w in ask("b")["windows"]], ["2025-12", "2026-10"])
        mark = ask("b")["mark"]
        self.assertIs(ask("b"), ask("b"))
        for w in ask("b")["windows"]:
            self.assertEqual(w["v"], books.figures("b", w["to"], "12")["flows"]["ebitda"]["v"])
        books.arrange("b", begins=1)
        self.assertNotEqual(ask("b")["mark"], mark)
        self.assertEqual([w["why"] for w in ask("b")["windows"]], [[], []], ask("b"))
        led = world({"v.b.dar": -100000.0}, business())
        led.books = ask
        d = self.plan(led, config({"b": self.X6}, form="trading_partnership"))[2]
        self.assertEqual((d["source"], d["period"]), ("books", ["2025-11", "2026-10"]))
        self.assertEqual(next(x["amount"] for x in d["lines"] if x.get("lbl") == ["fw_l_ebitda"]), ask("b")["windows"][-1]["v"] / 100)


class SubstanceTests(ValuationCase):
    def test_a_market_value_ends_with_the_sale(self):
        """A hall appraised at 500,000 (book 400,000) and sold for 520,000: its price counts, not its appraisal beside it. By hand:
        72,000 earned + 520,000 = 592,000; the day before the sale 500,000 + what was earned by then."""
        worth = {"account": F.uid("v.b.halle") + " | Halle", "amount": 500000, "from_date": "2025-01-01", "reason": "Gutachten"}
        cfg = config({"b": {"method": "substance", "worths": [worth]}})
        cfg["companies"][1]["retroactive_from"] = "all"
        sale = [F.tx("v.b.kk", date(2026, 5, 10), 520000.0, "Käuferin", "Kaufpreis", "Umbuchung"), F.tx("v.b.halle", date(2026, 5, 10), -400000.0, "Käuferin", "Abgang", "Umbuchung")]
        res, _, d = self.plan(world({"v.b.halle": 400000.0}, business(extra=sale)), cfg)
        self.assertEqual((d["value"], d["notes"][0]), (592000.0, ["fw_n_marktwert_weg", "Halle Hafenstraße", "01.01.2025", "10.05.2026"]))
        booked = lambda day: round(sum(p.amount for p in res.proposals if p.account_uuid == F.uid("v.p.b") and p.booking_date <= day), 2)
        self.assertEqual((booked(date(2026, 5, 9)), booked(date(2026, 5, 10))), ((500000 + 6 * 6000 + 10000) / 4, (520000 + 6 * 6000 + 10000) / 4))
        # a new appraisal of what was bought with it: counts from its day on
        again = sale + [F.tx("v.b.halle", date(2026, 8, 3), 300000.0, "Verkäufer", "Kauf", "Umbuchung"), F.tx("v.b.kk", date(2026, 8, 3), -300000.0, "Verkäufer", "Kauf", "Umbuchung")]
        self.assertEqual(self.plan(world({"v.b.halle": 400000.0}, business(extra=again)), cfg)[2]["value"], 592000.0)
        cfg["companies"][1]["valuation"]["worths"].append(dict(worth, amount=350000, from_date="2026-09-01"))
        self.assertEqual(self.plan(world({"v.b.halle": 400000.0}, business(extra=again)), cfg)[2]["value"], 642000.0)

    def test_a_market_value_after_a_part_was_sold(self):
        """A part sold since the appraisal: it counts on, with a word that it may be out of date; a depreciation raises none, nor
        does an account kept at zero whose worth is only entered."""
        w = lambda key: config({"b": {"method": "substance", "worths": [{"account": F.uid(key) + " | x", "amount": 500000, "from_date": "2026-01-01", "reason": ""}]}})
        out = lambda amount, cat: [F.tx("v.b.halle", date(2026, 5, 10), amount, "Käuferin", "Teil", cat)]
        _, _, d = self.plan(world({"v.b.halle": 400000.0}, business(extra=out(-100000.0, "Umbuchung"))), w("v.b.halle"))
        self.assertEqual((d["value"], d["notes"][0]), (572000.0, ["fw_n_marktwert_alt", "Halle Hafenstraße", "01.01.2026", "−100.000,00 €"]))
        _, _, d = self.plan(world({"v.b.halle": 400000.0}, business(extra=out(-8000.0, "Abschreibungen"))), w("v.b.halle"))
        self.assertEqual((d["value"], d["notes"]), (572000.0, [["fw_n_latente_steuer"]]))
        _, _, d = self.plan(world({}, business()), w("v.b.masch"))
        self.assertEqual((d["value"], d["notes"]), (572000.0, [["fw_n_latente_steuer"]]))

    def test_a_property_sold_without_an_account(self):
        """A property without an account of its worth: unknown while it is held -- known again from the end of the month it was sold in."""
        home = lambda **dep: [{"id": "i", "name": "Halle Nord", "area": "b", "depreciation": dep}]
        self.assertEqual(self.why(self.plan(world(txs=business()), config({"b": {"method": "substance"}}, real_estate=home()))[2]), ["fw_u_objekt"])
        self.assertEqual(self.why(self.plan(world(txs=business()), config({"b": {"method": "substance"}}, real_estate=home(sold="2026-11")))[2]), ["fw_u_objekt"])
        self.assertEqual(self.plan(world(txs=business()), config({"b": {"method": "substance"}}, real_estate=home(sold="2026-10")))[2]["value"], 72000.0)

    NAV = {"method": "substance"}

    def test_by_hand(self):
        """Bank 72,000 + deposit 5,000 + machines 30,000 + the hall at its appraisal of 400,000 (its balance: 250,000) - loan
        100,000 = 407,000; before the appraisal's day the balance counts."""
        led = world({"v.b.fest": 5000.0, "v.b.dar": -100000.0, "v.b.masch": 30000.0, "v.b.halle": 250000.0}, business())
        worth = [{"account": F.uid("v.b.halle") + " | Halle", "amount": 400000, "from_date": "2026-05-01", "reason": "Gutachten"}]
        cfg = config({"b": dict(self.NAV, worths=worth)}, share=0.5)
        cfg["companies"][1]["retroactive_from"] = "2026-04-30"
        res, _, d = self.plan(led, cfg)
        self.assertEqual((d["value"], d["target"]), (407000.0, 203500.0))
        hall = next(i for x in d["lines"] if x.get("role") == "real_estate" for i in x["items"])
        self.assertEqual((hall["book"], hall["amount"], hall["reason"], hall["lbl"]), (250000.0, 400000, "Gutachten", ["fw_l_marktwert", "01.05.2026"]))
        ps = {p.booking_date: p.amount for p in res.proposals if p.account_uuid == F.uid("v.p.b")}
        self.assertEqual(ps[date(2026, 4, 30)], round((250000 + 30000 + 5000 - 100000 + 6 * 6000) / 2, 2))
        self.assertEqual(ps[date(2026, 5, 1)], 75000.0)
        self.assertEqual(round(sum(ps.values()), 2), 203500.0)
        self.assertIn("Substanzwert)", next(p.purpose for p in res.proposals if p.account_uuid == F.uid("v.p.b")))

    def test_same_as_the_area_without_market_values(self):
        """Without an entry of yours it is the state of the area, to the cent, on every day -- only a company with limited
        liability never falls below nothing."""
        led = world({"v.b.dar": -90000.0, "v.b.halle": 50000.01}, business())
        for form in ("corporation", "asset_partnership"):
            cfg, nav = config(form=form), config({"b": self.NAV}, form=form)
            for c in (cfg, nav):
                c["companies"][1]["retroactive_from"] = "all"
            a, b = self.plan(led, cfg)[0], self.plan(led, nav)[0]
            of = lambda res: {p.booking_date: p.amount for p in res.proposals if p.account_uuid == F.uid("v.p.b")}
            run = lambda ps, low: [round(max(sum(v for k, v in ps.items() if k <= d), low), 2) for d in sorted(set(of(a)) | set(of(b)))]
            self.assertEqual(run(of(a), 0.0 if form == "corporation" else -1e9), run(of(b), -1e9))

    def test_a_property_without_its_account(self):
        """The area owns a property no account holds the worth of: its net asset value is not known. One still planned: no matter."""
        estate = [{"id": "im1", "name": "Lager Nord", "area": "b", "in_planning": False, "calcs": []}]
        _, _, d = self.plan(world(txs=business()), config({"b": self.NAV}, real_estate=estate))
        self.assertEqual(d["unknown"], [["fw_u_objekt", "Lager Nord"]])
        for over in ({"in_planning": True}, {"area": "h"}, {"property_account": F.uid("v.b.halle") + " | Halle"}):
            _, _, d = self.plan(world(txs=business()), config({"b": self.NAV}, real_estate=[dict(estate[0], **over)]))
            self.assertEqual((d["unknown"], d["value"]), ([], 72000.0), over)

    def test_a_market_value_of_an_account_elsewhere(self):
        worth = [{"account": F.uid("v.h.kk") + " | Holding Geschäftskonto", "amount": 1, "from_date": "2026-05-01", "reason": ""}]
        _, _, d = self.plan(world(txs=business()), config({"b": dict(self.NAV, worths=worth)}))
        self.assertEqual(d["unknown"], [["fw_u_marktwert_konto", "Holding Geschäftskonto"]])
        # ... named as MoneyMoney calls it now, not as it was called when the value was entered; gone there: as it was called then
        for key, was, now in (("v.h.kk", "Früher Giro", "Holding Geschäftskonto"), ("v.h.weg", "Früher Giro", "Früher Giro")):
            _, _, d = self.plan(world(txs=business()), config({"b": dict(self.NAV, worths=[dict(worth[0], account=F.uid(key) + " | " + was)])}))
            self.assertEqual(d["unknown"], [["fw_u_marktwert_konto", now]])
        wrong = config({"b": dict(self.NAV, worths=[dict(worth[0], account=F.uid("v.b.halle") + " | Alte Halle", amount=-1)])})
        self.assertEqual(valuation.problems(wrong["companies"][1], world(txs=business()).name_of), [["fw_e_marktwert", "Halle Hafenstraße"]])

    def test_foreign_currency(self):
        led = world(txs=business())
        led.accounts[F.uid("v.b.fest")].currency = "USD"
        led.accounts[F.uid("v.b.fest")].balance = 10.0
        for v in (self.NAV, EbitdaTests.X6):
            _, _, d = self.plan(led, config({"b": v}))
            self.assertEqual(d["unknown"], [["fw_u_waehrung", "Festgeld"]])


class LevelTests(ValuationCase):
    def test_a_stake_in_a_stake(self):
        """Seefeld Technik 72,000 x 6 + 72,000 = 504,000; the holding owns 25 %: 126,000 + its own bank of 10,000 = 136,000; you own
        60 %: 81,600 -- in one run, whichever company the settings name first, and nothing is left for the next one."""
        led = world({"v.h.kk": 10000.0}, business())
        for how in ({}, {"h": {"method": "substance"}}):
            for turn in (False, True):
                cfg = config(dict(how, b=EbitdaTests.X6), holder="v.h.b")
                if turn:
                    cfg["companies"].reverse()
                fork = led.fork()
                res = rules.plan_all(fork, cfg, TODAY)
                self.assertEqual({k: (v["value"], v["target"]) for k, v in res.values.items()}, {"b": (504000.0, 126000.0), "h": (136000.0, 81600.0)})
                for v in res.values.values():
                    adds_up(self, v)
                got = {p.account_uuid: p.amount for p in res.proposals}
                self.assertEqual(got, {F.uid("v.h.b"): 126000.0, F.uid("v.p.h"): 81600.0})
                stake = next(i for x in res.values["h"]["lines"] for i in x.get("items") or [] if i["uuid"] == F.uid("v.h.b"))
                self.assertEqual(stake["company"], "b")                      # (from there on to its own calculation)
                self.assertEqual([p.amount for p in rules.plan_all(fork, cfg, TODAY).proposals], [])

    def test_unknown_below_stays_unknown(self):
        """The value of the holding's stake is not known: its account keeps what was booked last, it counts with that balance --
        and the holding's calculation says so."""
        led = world({"v.h.kk": 10000.0, "v.h.b": 50000.0}, business(months=MONTHS[4:]))
        res = rules.plan_all(led.fork(), config({"b": EbitdaTests.X6}, holder="v.h.b"), TODAY)
        self.assertEqual((res.values["b"]["value"], res.values["h"]["value"]), (None, 60000.0))
        self.assertEqual(res.values["h"]["notes"], [["fw_n_anteil_alt", "Anteil Seefeld Technik GmbH"]])
        self.assertEqual({p.account_uuid: p.amount for p in res.proposals}, {F.uid("v.p.h"): 36000.0})

    def test_circle(self):
        """The holding owns part of Seefeld Technik, which owns part of the holding: neither has a value by a method -- no loop,
        no booking that grows with every run."""
        led = world({"v.h.kk": 10000.0}, business())
        for v in ({"b": {"method": "substance"}, "h": {"method": "substance"}}, {"b": EbitdaTests.X6}):
            cfg = config(v, holder="v.h.b")
            cfg["companies"][0]["participation"] = F.uid("v.b.masch") + " | x"             # the holding, held by Seefeld Technik
            res = rules.plan_all(led.fork(), cfg, TODAY)
            for aid in v:
                self.assertIn(["fw_u_kreis"], res.values[aid]["unknown"])
                self.assertIsNone(res.values[aid]["value"])
            self.assertFalse([p for p in res.proposals if p.account_uuid == F.uid("v.h.b")])


class RuleTests(ValuationCase):
    def test_without_a_choice_nothing_changes(self):
        """No method, the standard one, one with leftovers of another: the same bookings, texts and state as ever."""
        led = world({"v.b.dar": -90000.0, "v.b.halle": 250000.0}, business())
        res = [rules.plan_all(led.fork(), config(v), TODAY) for v in ({}, {"b": {"method": "area"}}, {"b": {"multiples": [{"from_date": "", "factor": 9}]}})]
        for r in res:
            self.assertEqual([vars(p) for p in r.proposals], [vars(p) for p in res[0].proposals])
            self.assertEqual((r.preview, r.warnings), (res[0].preview, res[0].warnings))
            self.assertEqual((r.values["b"]["method"], r.values["b"]["value"]), ("area", 232000.0))
            adds_up(self, r.values["b"])
        self.assertIn("25 % × 232.000,00 € (Wert Seefeld Technik GmbH) = 58.000,00 €", res[0].proposals[0].purpose)

    def test_monthly(self):
        """Once a month: the value at the last month's end, with the twelve months up to it."""
        cfg = config({"b": EbitdaTests.X6})
        cfg["companies"][1].update(cycle="monthly", retroactive_from="2026-10-01")
        res = rules.plan_all(world(txs=business(extra=[F.tx("v.b.kk", date(2026, 11, 3), -7000.0, "Team", "Prämie", "Gehälter")])), cfg, TODAY)
        self.assertEqual([(p.booking_date, p.amount) for p in res.proposals], [(date(2026, 10, 31), round((72000 * 6 + 72000) / 4, 2))])
        self.assertEqual(res.values["b"]["value"], 72000 * 6 + 65000)                 # (today: less in the bank already)

    def test_a_months_end_waits_for_its_month(self):
        """Monthly, booking fully automatically: on the 1st the bank was last fetched the day before -- October may still lack a
        booking, so its end waits (and says so) instead of being booked with the year before. Fetched later that day, or days
        later: booked by itself, as if it had been known at once; the next check books nothing more."""
        cfg = config({"b": EbitdaTests.X6})
        cfg["companies"][1].update(cycle="monthly", retroactive_from="2026-01-31")
        txs = business(months=[(2025, 10)] + MONTHS)
        first, day = world(txs=txs, refresh=date(2026, 10, 31)), date(2026, 11, 1)
        seen = rules.Seen(rules.Seen.top_id(first), date(2026, 10, 31))
        res = rules.plan_all(first.fork(), cfg, day, seen=seen, auto=True)
        self.assertEqual((res.proposals, len(res.waited)), ([], 1))
        self.assertTrue(any("Wert für 10/2026 noch unbekannt (Letzter Monat fehlt noch: Geschäftskonto" in x for x in res.info), res.info)
        for today in (day, date(2026, 11, 3)):
            seen2 = rules.Seen(rules.Seen.top_id(first), day, res.waited)
            seen2 = rules.Seen.from_state(json.loads(json.dumps(seen2.dump())), first, day)
            led = world(txs=txs, refresh=today).fork()
            got = rules.plan_all(led, cfg, today, seen=seen2, auto=True)
            self.assertEqual([(p.booking_date, p.amount, p.retro) for p in got.proposals], [(date(2026, 10, 31), (72000 * 6 + 78000) / 4, False)])
            self.assertEqual(got.waited, [])
            self.assertEqual(rules.plan_all(led, cfg, today, seen=rules.Seen(seen2.max_id, today), auto=True).proposals, [])
        # not known today at all (a booking without a category came in): it waits on, and is booked once it is
        loose = F.tx("v.b.kk", date(2026, 10, 30), -100.0, "Laden", "Einkauf")
        gone = rules.plan_all(world(txs=txs + [loose], refresh=day).fork(), cfg, day, seen=rules.Seen(seen2.max_id, day, res.waited), auto=True)
        self.assertEqual((gone.proposals, gone.waited), ([], res.waited))
        # what was old already when you chose the method stays for you to approve
        old = rules.plan_all(world(txs=txs, refresh=date(2026, 11, 5)).fork(), cfg, date(2026, 11, 5), seen=rules.Seen(seen2.max_id, date(2026, 11, 5)), auto=False)
        self.assertTrue(old.proposals and all(p.retro for p in old.proposals))

    def test_a_check_stops_what_is_wrong(self):
        """What the settings refuse, each with its reason; a method not chosen is not checked."""
        ok = {"from_date": "", "factor": 6}
        adj = lambda **k: dict({"amount": 1, "per": "once", "from": "2026-01", "to": "", "reason": "R"}, **k)
        worth = lambda **k: dict({"account": "u | K", "amount": 1, "from_date": "2026-01-01", "reason": ""}, **k)
        for v, want in (({"method": "dcf"}, ["fw_e_verfahren"]), ({"method": "ebitda"}, ["fw_e_vielfaches_fehlt"]),
                        ({"method": "ebitda", "multiples": [{"from_date": "", "factor": 0}]}, ["fw_e_vielfaches"]),
                        ({"method": "ebitda", "multiples": [{"from_date": "", "factor": 101}]}, ["fw_e_vielfaches"]),
                        ({"method": "ebitda", "multiples": [ok, ok]}, ["fw_e_vielfaches_ab"]),
                        ({"method": "ebitda", "multiples": [{"from_date": "2026-02-30", "factor": 6}]}, ["fw_e_vielfaches_ab"]),
                        ({"method": "ebitda", "multiples": [ok], "period": "quarter"}, ["fw_e_zeitraum"]),
                        ({"method": "ebitda", "multiples": [ok], "year_end": 13}, ["fw_e_zeitraum"]),
                        ({"method": "ebitda", "multiples": [ok], "adjustments": [adj(amount=None)]}, ["fw_e_ber_betrag"]),
                        ({"method": "ebitda", "multiples": [ok], "adjustments": [adj(to="2025-12")]}, ["fw_e_ber_zeitraum"]),
                        ({"method": "ebitda", "multiples": [ok], "adjustments": [adj(**{"from": ""})]}, ["fw_e_ber_zeitraum"]),
                        ({"method": "ebitda", "multiples": [ok], "adjustments": [adj(reason=" ")]}, ["fw_e_ber_grund"]),
                        ({"method": "substance", "worths": [worth(amount=-1)]}, ["fw_e_marktwert"]),
                        ({"method": "substance", "worths": [worth(from_date="")]}, ["fw_e_marktwert"]),
                        ({"method": "substance", "worths": [worth(), worth(amount=2)]}, ["fw_e_marktwert_doppelt"]),
                        ({"worths": [worth(amount=-1)], "multiples": [{"from_date": "", "factor": -3}]}, []),
                        ({"method": "ebitda", "multiples": [ok], "adjustments": [adj(per="year", to="2026-12")]}, [])):
            cfg = config({"b": v})
            self.assertEqual([r[0] for r in valuation.problems(cfg["companies"][1])], want, v)
            errors = [e for e in core.check_config(world(txs=business()), [], cfg) if e.get("severity") == "error" and "Seefeld" in str(e)] if want else []
            self.assertEqual(bool(errors), bool(want), (v, errors))
            res = rules.plan_all(world(txs=business()), cfg, TODAY)                    # (saved nevertheless, by hand: unknown, nothing booked)
            if want:
                self.assertEqual([r[0] for r in res.values["b"]["unknown"]], want)
                self.assertFalse([p for p in res.proposals if p.account_uuid == F.uid("v.p.b")])

    def test_kept_as_entered(self):
        """The settings keep a valuation in one form: values of the wrong kind dropped, the standard not written down."""
        self.assertEqual(valuation.clean({"method": "area", "period": "rolling12", "year_end": 12, "multiples": [], "extra": [""]}), {})
        for junk in (None, 5, "x", [], {"multiples": 3, "adjustments": [1, None], "worths": {"a": 1}, "extra": "u", "method": 7}):
            self.assertEqual(valuation.clean(junk), {})
        v = {"method": "ebitda", "multiples": [{"from_date": "2026-01-01", "factor": 7}, {"from_date": "", "factor": 6}],
             "adjustments": [{"amount": float("nan"), "per": "", "from": "2026-01", "to": None, "reason": "  R "}]}
        self.assertEqual(valuation.clean(v), {"method": "ebitda", "multiples": [{"from_date": "", "factor": 6}, {"from_date": "2026-01-01", "factor": 7}],
                                              "adjustments": [{"amount": None, "per": "once", "from": "2026-01", "to": "", "reason": "R"}]})
        self.assertEqual(valuation.clean(valuation.clean(v)), valuation.clean(v))
        self.assertNotIn("valuation", config({"b": {"method": "area"}})["companies"][1])

    def test_a_package_carries_no_worths(self):
        """The setup you hand on (package) holds no multiple, adjustment or market value of yours; one you load leaves yours alone."""
        cfg = config({"b": dict(EbitdaTests.X6, adjustments=[{"amount": -9, "per": "once", "from": "2026-01", "to": "", "reason": "Privates"}])})
        led = world(txs=business())
        pack = core.export_package(cfg)
        self.assertNotIn("Privates", str(pack))
        self.assertNotIn("valuation", str(pack))
        back = core.import_package(cfg, pack, led)
        self.assertEqual([c.get("valuation") for c in (back[0] if isinstance(back, tuple) else back)["companies"]], [None, cfg["companies"][1]["valuation"]])

    def test_what_is_read_for_it(self):
        """The whole history is read once a method counts: only it says when an account began."""
        plain, by = config(), config({"b": EbitdaTests.X6})
        for c in (plain, by):
            c.setdefault("balance", {})["months_back"] = 3
            c["companies"][0]["retroactive_from"] = c["companies"][1]["retroactive_from"] = "2026-11-01"
        self.assertLessEqual(core.earliest_needed(by, TODAY), date(2000, 1, 1))
        self.assertGreater(core.earliest_needed(plain, TODAY), date(2024, 1, 1))

    def test_every_reason_has_its_words(self):
        """Each reason and label in both languages, with all it names (a value nobody can explain helps nobody)."""
        for r in (["fw_u_monate", 1, "03/2026"], ["fw_u_ohne_kategorie", 1, "−5,00 €", "11/2025", "10/2026"], ["fw_u_ohne_kategorie", 3, "x", "a", "b"],
                  ["fw_l_offen", 1], ["fw_n_abruf", "Konto", "20.10.2026"], ["fw_u_steuerart", 1, "−5,00 €", "11/2025", "10/2026"], ["fw_u_steuerart", 2, "x", "a", "b"], ["fw_l_steuerart", 2],
                  ["fw_n_marktwert_weg", "Halle", "01.01.2025", "10.05.2026"], ["fw_n_marktwert_alt", "Halle", "01.01.2025", "5,00 €"], ["fw_l_steuern"], ["fw_u_negativ", "−1,00 €"]):
            got = valuation.text(r)
            self.assertFalse("%s" in got or "|" in got or got == r[0] or "{" in got, got)
        self.assertIn("1 Umsatz ohne", valuation.text(["fw_l_offen", 1]))
        self.assertIn("3 Umsätze ohne", valuation.text(["fw_l_offen", 3]))


def money(x) -> Decimal:
    return Decimal(str(x)).quantize(Decimal("0.01"), ROUND_HALF_UP)


class ValueWorlds(unittest.TestCase):
    """Random companies valued by random settings, every day of their history: Kontor's bookings against a second calculation made
    here, straight from the bookings and the settings, without any of Kontor's code (own night job)."""
    EARNED = {"Umsatz": 1, "Gehälter": -1, "Material": -1, "Miete Halle": -1, "Umsatzsteuer": -1}
    BESIDE = {"Körperschaftsteuer": -1, "Darlehenszinsen": -1, "Zinserträge": 1}
    # taxes, by their category or, where it says nothing, by the booking's words: an expense, a tax on income, or nobody can tell
    TAXES = (("Personal\\Lohnsteuer", "Anmeldung", "earned"), ("Kfz-Steuer", "Bescheid", "earned"), ("Grundsteuer", "Quartal", "earned"), ("Steuern", "Lohnsteuer Mai", "earned"),
             ("Steuern", "Körperschaftsteuer und SolZ", "beside"), ("Steuern\\Gewerbesteuer", "Vorauszahlung", "beside"), ("Steuererstattung", "KSt 2024", "beside"))

    def build(self, rnd: random.Random) -> None:
        self.today = date(rnd.choice([2025, 2026, 2027]), rnd.randint(1, 12), 1) + timedelta(days=rnd.randint(0, 30))
        n = rnd.choice([3, 11, 12, 13, 14, 18, 26, 38])
        first = self.today.year * 12 + self.today.month - 1 - n
        months = [divmod(i, 12) for i in range(first, first + n + 1)]
        self.fetched = self.today if rnd.random() < 0.75 else self.today - timedelta(days=rnd.randint(1, 75))
        self.txs: List[dict] = []
        cents_ = lambda a, b: rnd.randint(int(a * 100), int(b * 100)) / 100

        def put(key: str, d: date, amount: float, cat: str, counter: str = "", words: str = "Zahlung") -> None:
            if d <= (self.fetched if key.endswith(".kk") else self.today):
                self.txs.append(F.tx(key, d, round(amount, 2), "Partner", words, cat, counter))
        loose = rnd.choice([0.0, 0.0, 0.0, 0.02])                                    # (how often a booking lacks its category)
        good = rnd.choice([1.0, 1.0, 0.4])                                          # (a business that does not pay)
        vague = rnd.random() < 0.1                                                  # (a tax nobody can tell)
        for y, m in ((y, m + 1) for y, m in months):
            day = lambda: date(y, m, rnd.randint(1, month_end(y, m).day))
            if rnd.random() < 0.1:
                continue                                                            # (a month without a booking)
            for cat, sign in self.EARNED.items():
                for _ in range(rnd.randint(0, 2) if cat != "Umsatz" else rnd.randint(1, 3)):
                    x = cents_(4000, 9000) * good if cat == "Umsatz" else cents_(0.01, 2500)
                    put("v.b.kk", day(), sign * x if rnd.random() < 0.95 else -sign * x, "" if rnd.random() < loose else cat)
            for cat, sign in self.BESIDE.items():
                if rnd.random() < 0.15:
                    put("v.b.kk", day(), sign * cents_(1, 3000), cat)
            for cat, words, kind in self.TAXES + ((("Steuern", "Zahlung 4711", "vague"),) if vague else ()):
                if rnd.random() < 0.12:
                    n0 = len(self.txs)
                    put("v.b.kk", day(), (1 if cat == "Steuererstattung" else -1) * cents_(0.01, 900), cat, words=words)
                    for t in self.txs[n0:]:
                        t["_kind"] = kind
            if rnd.random() < 0.2:
                d, x = day(), cents_(100, 5000)
                if d <= self.fetched:
                    put("v.b.kk", d, -x, "Umbuchung"); put("v.b.fest", d, x, "Umbuchung")
            if rnd.random() < 0.2:
                put("v.h.kk", day(), cents_(-2000, 6000), "Umbuchung")
        self.open_ = {"v.b.dar": -cents_(0, 90000) if rnd.random() < 0.5 else 0.0, "v.b.masch": cents_(0, 40000), "v.b.halle": cents_(0, 300000),
                      "v.b.kk": cents_(1, 9000) if rnd.random() < 0.25 else 0.0}
        for key in ("v.b.halle", "v.b.masch"):          # sold on a day, or a part of it, or bought anew
            x, d = self.open_[key], date(*(lambda y, m: (y, m + 1))(*divmod(first + rnd.randint(0, n), 12)), rnd.randint(1, 28))
            if x and rnd.random() < 0.4:
                for amount, at in ((-x if rnd.random() < 0.7 else -round(x / 3, 2), d), (cents_(1, 90000) if rnd.random() < 0.3 else 0, d + timedelta(days=rnd.randint(1, 200)))):
                    if amount and at <= self.today:
                        put(key, at, amount, "Umbuchung")
        # the settings
        any_month = lambda: "%04d-%02d" % (lambda y, m: (y, m + 1))(*divmod(first + rnd.randint(-3, n), 12))
        any_day = lambda: date(*(lambda y, m: (y, m + 1))(*divmod(first + rnd.randint(0, n), 12)), rnd.randint(1, 28)).isoformat()
        self.v: dict = {"method": rnd.choice(["ebitda", "ebitda", "ebitda", "substance"])}
        if self.v["method"] == "ebitda":
            self.v["multiples"] = [{"from_date": d, "factor": rnd.choice([3, 4.5, 6.25, 0.5, 11.333])} for d in sorted({"" if rnd.random() < 0.85 else any_day()} | {any_day() for _ in range(rnd.randint(0, 2))})]
            if rnd.random() < 0.35:
                self.v.update(period="year", year_end=rnd.randint(1, 12))
            for i in range(rnd.randint(0, 3)):
                a = {"amount": rnd.choice([-1, 1]) * cents_(0.01, 20000), "per": rnd.choice(["once", "month", "year"]), "from": any_month(), "to": rnd.choice(["", any_month()]), "reason": "Grund %d" % i}
                if a["to"] and a["to"] < a["from"]:
                    a["from"], a["to"] = a["to"], a["from"]
                if a["per"] == "month":
                    a["amount"] = round(a["amount"] / 12 or 0.01, 2) or 0.01
                self.v.setdefault("adjustments", []).append(a)
            if rnd.random() < 0.3:
                self.v["extra"] = [F.uid(k) + " | x" for k in rnd.sample(["v.b.halle", "v.b.masch"], rnd.randint(1, 2))]
        else:
            days = {(rnd.choice(["v.b.halle", "v.b.masch"]), any_day()) for _ in range(rnd.randint(0, 4))}
            self.v["worths"] = [{"account": F.uid(k) + " | x", "amount": cents_(0, 500000), "from_date": d, "reason": "Gutachten"} for k, d in sorted(days)]
        self.form = rnd.choice(["corporation", "trading_partnership", "asset_partnership"])
        self.holder, self.share = rnd.choice(["v.p.b", "v.h.b"]), rnd.choice([1.0, 0.5, 0.3333, 0.25, 0.005, 0.749])
        self.above = rnd.choice(["area", "substance"])
        self.build_books(random.Random(repr((self.today, len(self.txs), self.v))), first, n)          # (of its own numbers: the worlds above stay as they were)

    def build_books(self, rnd: random.Random, first: int, n: int) -> None:
        """What the company's files say: every twelve months and balance sheets in some months, some of them with a line still open; which
        source is chosen, and adjustments for one of them only."""
        self.books, self.partner = None, False
        if self.v["method"] != "ebitda" or rnd.random() < 0.4:
            return
        mk = lambda i: "%04d-%02d" % (i // 12, i % 12 + 1)
        some = lambda: sorted(rnd.sample(range(first - 14, first + n + 1), min(rnd.randint(0, 6), n + 15)))
        why = lambda: [["fw_f_offen", 1, "susa.csv"]] if rnd.random() < 0.25 else []
        windows, balances = [], []
        for i in some():
            parts = {"gross": rnd.randint(1, 9000000), "personnel": -rnd.randint(0, 5000000), "other_income": rnd.randint(0, 9999)}
            windows.append({"from": mk(i - 11), "to": mk(i), "v": sum(parts.values()), "parts": parts, "names": ["susa.csv"], "why": why()})
        for i in some():
            posts = {k: rnd.randint(1, 4000000) for k in ("loans_bank", "loans_other", "bonds", "payables_group", "payables_partners", "cash", "securities", "financial", "provisions") if rnd.random() < 0.5}
            balances.append({"to": mk(i), "why": why(), "posts": posts})
        self.books = {"mark": "m", "windows": windows, "balances": balances}
        self.partner = random.Random(repr((balances, first))).random() < 0.3          # (the loan is a partner's: the books may hold it among the others)
        if rnd.random() < 0.4:
            self.v["source"] = rnd.choice(["books", "cashflow"])
        for a in self.v.get("adjustments") or []:
            if rnd.random() < 0.4:
                a["source"] = rnd.choice(["books", "cashflow"])

    def of_books(self, d: date) -> Optional[tuple]:
        """(last month of the twelve, their EBITDA or None: unknown, the net debt and securities only the books know) at the end of a day, where
        the books are the source; None: the cash flow is."""
        if not self.books and self.v.get("source") != "books" or self.v.get("source") == "cashflow":
            return None
        num = lambda mk: int(mk[:4]) * 12 + int(mk[5:]) - 1
        over = d.year * 12 + d.month - 1 - (0 if (d + timedelta(days=1)).month != d.month and d < self.today else 1)
        got = self.books or {"windows": [], "balances": []}
        fit = [w for w in got["windows"] if not w["why"] and num(w["to"]) <= over and (self.v.get("period") != "year" or num(w["to"]) % 12 + 1 == self.v["year_end"])]
        if not fit:
            return (over, None, Decimal(0)) if self.v.get("source") == "books" else None
        w = max(fit, key=lambda w: w["to"])
        more = Decimal(0)
        sheets = [b for b in got["balances"] if not b["why"] and num(b["to"]) <= over]
        if sheets:
            b = max(sheets, key=lambda b: b["to"])
            p, there = lambda *ks: Decimal(sum(b["posts"].get(k, 0) for k in ks)) / 100, month_end(int(b["to"][:4]), int(b["to"][5:]))
            owed, own = p("loans_bank", "loans_other", "bonds", "payables_group"), self.at("v.b.dar", there)
            more = p("cash", "securities") - sum(self.at(k, there) for k in ("v.b.kk", "v.b.fest"))
            if self.partner:          # what the account shows beyond the books' line for partners is among their other loans (never a bank's): owed once
                shown = max(Decimal(0), -own)
                more -= owed - min(p("loans_other", "payables_group"), max(Decimal(0), shown - p("payables_partners")))
                if self.form == "corporation":
                    more -= max(Decimal(0), p("payables_partners") - shown)
            else:
                more -= owed + own + (p("payables_partners") if self.form == "corporation" else 0)
        return num(w["to"]), Decimal(w["v"]) / 100 if over - num(w["to"]) <= 18 else None, more

    def named(self, led: Ledger) -> Ledger:
        if self.partner:
            led.accounts[F.uid("v.b.dar")].name = "Gesellschafterdarlehen Muster"
        return led

    # -- the second calculation ---------------------------------------------------------------------------------------------
    def at(self, key: str, d: date) -> Decimal:
        """An account's balance at the end of a day: nothing before its first booking, if it has any (as Kontor's balance sheet)."""
        return Decimal(0) if self.of[key] and d < min(t["_day"] for t in self.of[key]) else self.held(key, d)

    def held(self, key: str, d: date) -> Decimal:
        return money(self.open_.get(key, 0.0)) + sum((money(t["amount"]) for t in self.of[key] if t["_day"] <= d), Decimal(0))

    def window(self, d: date) -> tuple:
        """The twelve months EBITDA counts at the end of a day, as month numbers: up to the last one over by then and fetched in
        full; for a fiscal year the last whole one."""
        hi = d.year * 12 + d.month - 1 - (0 if (d + timedelta(days=1)).month != d.month and d < self.today else 1)
        hi = min(hi, self.fetched.year * 12 + self.fetched.month - 2)
        if self.v.get("period") == "year":
            while hi % 12 + 1 != self.v["year_end"]:
                hi -= 1
        return hi - 11, hi

    def value(self, d: date) -> Optional[Decimal]:
        """The company's value at the end of a day; None: unknown."""
        balance = {k: self.at(k, d) for k in ("v.b.kk", "v.b.fest", "v.b.dar", "v.b.masch", "v.b.halle")}
        if self.v["method"] == "substance":
            for w in sorted(self.v["worths"], key=lambda w: w["from_date"]):
                if w["from_date"] <= d.isoformat():
                    key = next(k for k in balance if F.uid(k) == w["account"].split(" | ")[0])
                    since = [self.held(key, date.fromisoformat(w["from_date"]) + timedelta(days=i)) for i in range((d - date.fromisoformat(w["from_date"])).days + 1)]
                    full = next((i for i, x in enumerate(since) if x), None)          # (stood at something, then at nothing: sold)
                    balance[key] = self.at(key, d) if full is not None and not all(since[full:]) else money(w["amount"])
            total = sum(balance.values())
        else:
            books, more = self.of_books(d), Decimal(0)
            factor = [m["factor"] for m in self.v["multiples"] if m["from_date"] <= d.isoformat()]
            if books:
                hi, earned, more = books
                lo = hi - 11
                if earned is None or not factor:
                    return None
            else:
                lo, hi = self.window(d)
                mine = [t for t in self.of["v.b.kk"]]
                if not mine:
                    return None
                begin = min(t["_day"] for t in mine)
                if lo < begin.year * 12 + begin.month - 1 + (1 if self.open_["v.b.kk"] else 0):
                    return None
                inside = [t for t in mine if lo <= t["_day"].year * 12 + t["_day"].month - 1 <= hi]
                if not factor or any(not t["categoryPath"] or t.get("_kind") == "vague" for t in inside):
                    return None
                earned = sum((money(t["amount"]) for t in inside if t["categoryPath"] in self.EARNED or t.get("_kind") == "earned"), Decimal(0))
            for a in self.v.get("adjustments") or []:
                if a.get("source") == ("cashflow" if books else "books"):
                    continue
                num = lambda mk: int(mk[:4]) * 12 + int(mk[5:]) - 1
                a0, a1 = num(a["from"]), num(a["to"]) if a["to"] else num(a["from"]) if a["per"] == "once" else 10 ** 6
                n = len([i for i in range(lo, hi + 1) if a0 <= i <= a1])
                if not n:
                    continue
                if a["per"] == "once":                          # what fell to its months up to the window's end, less what fell before it
                    upto = lambda i: money(Decimal(str(a["amount"])) * max(min(i, a1) - a0 + 1, 0) / (a1 - a0 + 1))
                    earned += upto(hi) - upto(lo - 1)
                else:
                    earned += money(Decimal(str(a["amount"])) * n / (12 if a["per"] == "year" else 1))
            if earned <= 0:
                return None
            extra = {x.split(" | ")[0] for x in self.v.get("extra") or []}
            total = money(earned * Decimal(str(factor[-1]))) + sum(b for k, b in balance.items() if k not in ("v.b.masch", "v.b.halle") or F.uid(k) in extra) + more
        return max(total, Decimal(0)) if self.form == "corporation" else total

    def check(self, seed: int, bare: bool = False) -> str:
        """bare: a company whose accounts hold something, but without a single booking."""
        rnd = random.Random(seed)
        self.build(rnd)
        if bare:
            self.txs = [t for t in self.txs if t["accountUuid"] == F.uid("v.h.kk")]
        self.of = {k: [] for k in KEYS}
        for t in self.txs:
            t["_day"] = core_day(t)
            self.of[next(k for k in KEYS if F.uid(k) == t["accountUuid"])].append(t)
        first = min((t["_day"] for k in ("v.b.kk", "v.b.fest", "v.b.halle", "v.b.masch") for t in self.of[k]), default=None)
        led = self.named(world(self.open_, self.txs, self.fetched))
        led.books = (lambda area: self.books if area == "b" else {"mark": "", "windows": [], "balances": []}) if self.books else None
        cfg = config(dict({"b": self.v}, **({"h": {"method": self.above}} if self.above != "area" else {})), holder=self.holder, share=self.share, form=self.form)
        for c in cfg["companies"]:
            c["retroactive_from"] = "all"
        if rnd.random() < 0.5:
            cfg["companies"].reverse()
        where = "seed %d (%s, %s, %s, %s)" % (seed, self.today, self.form, self.holder, self.v)
        fork = led.fork()
        res = rules.plan_all(fork, cfg, self.today)
        d = res.values["b"]
        adds_up(self, d)
        now = self.value(self.today)
        self.assertEqual(None if d["value"] is None else money(d["value"]), now, where + str(d))
        self.assertEqual(None if d["target"] is None else money(d["target"]), None if now is None else money(now * Decimal(str(self.share))), where)
        # every day something changes: what is booked up to it is the share of the value of that day -- unknown: what was booked
        # before; unknown today: nothing is booked at all, the past days neither
        booked = lambda key, day: sum((money(p.amount) for p in res.proposals if p.account_uuid == F.uid(key) and p.booking_date <= day), Decimal(0))
        days = {t["_day"] for t in self.txs} | {date.fromisoformat(x["from_date"]) for x in self.v.get("multiples", []) + self.v.get("worths", []) if x["from_date"]} | {self.today}
        if first is None and now is not None:          # (balances without a single booking: it begins with the first thing set or proven for it)
            told = {date.fromisoformat(x["from_date"]) for x in self.v.get("multiples", []) + self.v.get("worths", []) if x["from_date"]}
            if self.books and self.v.get("source") != "cashflow":
                told |= {month_end(int(x["to"][:4]), int(x["to"][5:])) for x in self.books["windows"] + self.books["balances"] if not x["why"]
                         and ("v" not in x or self.v.get("period") != "year" or int(x["to"][5:]) == self.v["year_end"])}
            days |= told
            first = min((x for x in told if x <= self.today), default=self.today)
        days |= {month_end(*(lambda y, m: (y, m + 1))(*divmod(i, 12))) for i in range(min(days).year * 12, self.today.year * 12 + self.today.month - 1)}
        stake = above = Decimal(0)
        begun_h = min([t["_day"] for t in self.of["v.h.kk"]] + [p.booking_date for p in res.proposals if p.account_uuid == F.uid("v.h.b")], default=None)
        for day in sorted(x for x in days if x <= self.today):
            v = self.value(day) if first and day >= first and now is not None else None
            stake = stake if v is None else money(v * Decimal(str(self.share)))
            self.assertEqual(booked(self.holder, day), stake, "%s: %s, value %s" % (where, day, v))
            if begun_h and day >= begun_h:
                h = self.at("v.h.kk", day) + (stake if self.holder == "v.h.b" else Decimal(0))
                above = money((h if self.above == "area" else max(h, Decimal(0))) * Decimal("0.6"))
                self.assertEqual(booked("v.p.h", day), above, "%s: the holding on %s" % (where, day))
        again = rules.plan_all(fork, cfg, self.today)
        self.assertEqual([(p.account_path, p.amount) for p in again.proposals], [], where + ": not settled")
        return "known" if now is not None else d["unknown"][0][0]

    def checks(self, seed: int) -> str:
        """Monthly, booked fully automatically by many checks as the months go by: the bank a few days behind, bookings without
        a category that get one later. No check books twice; what stands on the participation account in the end is the share of
        the value at the last month's end -- by the second calculation, which knows everything from the start."""
        rnd = random.Random(seed)
        self.build(rnd)
        begin = self.today - timedelta(days=rnd.randint(20, 130))
        for t in self.txs:
            t["_day"], t["_cat"] = core_day(t), t["categoryPath"]
            if not t["_cat"]:
                t["_cat"] = "Material"
                t["_told"] = t["_day"] + timedelta(days=rnd.randint(0, 60))
        cfg = config({"b": self.v}, holder=self.holder, share=self.share, form=self.form)
        for c in cfg["companies"]:
            c["retroactive_from"] = "all" if rnd.random() < 0.5 else begin.isoformat()
            c["cycle"] = "monthly"
        days = sorted({begin, self.today} | {begin + timedelta(days=rnd.randint(0, (self.today - begin).days)) for _ in range(rnd.randint(2, 14))})
        where = "seed %d (%s to %s, %s, %s, %s)" % (seed, begin, self.today, self.form, self.holder, self.v)
        there: List[dict] = []                       # what is in MoneyMoney by now, numbered as it came in
        seen, fetched, number = None, begin - timedelta(days=9), 0
        for day in days:
            fetched = self.today if day == self.today else max(fetched, day - timedelta(days=rnd.choice([0, 0, 0, 1, 3, 8])))
            for t in self.txs:
                if "_no" not in t and t["_day"] <= (fetched if t["accountUuid"] in (F.uid("v.b.kk"), F.uid("v.h.kk")) else day):
                    number += 1
                    t["_no"] = t["id"] = number
                    there.append(t)
                t["categoryPath"] = t["_cat"] if day == self.today or t.get("_told", day) <= day else ""
                t["category"] = t["categoryPath"].split("\\")[-1]
            led = self.named(world(self.open_, there, fetched))
            led.books = (lambda area: self.books) if self.books else None
            seen = rules.Seen.from_state(json.loads(json.dumps(seen.dump())) if seen else None, led, day)
            got = rules.plan_all(led.fork(), cfg, day, seen=seen, auto=True)
            for p in got.proposals:                  # (one whose EBITDA comes from another source now waits for a click: given here)
                self.assertFalse(p.retro, where)
                number += 1
                key = next(k for k in KEYS if F.uid(k) == p.account_uuid)
                there.append(dict(F.tx(key, p.booking_date, p.amount, p.payee, p.purpose, p.category), id=number, _day=p.booking_date, _no=number))
            led = self.named(world(self.open_, there, fetched))
            led.books = (lambda area: self.books) if self.books else None
            seen = rules.Seen(rules.Seen.top_id(led), day, got.waited)
            self.assertEqual([(p.booking_date, p.amount) for p in rules.plan_all(led.fork(), cfg, day, seen=seen, auto=True).proposals], [], "%s: a second run on %s" % (where, day))
        self.of = {k: [t for t in self.txs if F.uid(k) == t["accountUuid"]] for k in KEYS}
        self.fetched, last = self.today, self.today.replace(day=1) - timedelta(days=1)
        first = min((t["_day"] for k in ("v.b.kk", "v.b.fest", "v.b.halle", "v.b.masch") for t in self.of[k]), default=None)
        if last < begin or first is None or last < first or self.value(self.today) is None or self.value(last) is None:
            return "unknown"
        # an account that stood at something without a booking counts as begun with its first one: where that comes after the month's end,
        # the value booked for it changes later -- an older day, which waits for you (rules._keep_value: retro), as it should
        if any(v and self.of[k] and min(t["_day"] for t in self.of[k]) > last for k, v in self.open_.items()):
            return "begun later"
        have = sum((money(t["amount"]) for t in there if t["accountUuid"] == F.uid(self.holder)), Decimal(0))
        self.assertEqual(have, money(self.value(last) * Decimal(str(self.share))), where)
        return "known"

    def test_random_monthly_checks(self):
        got = []
        for seed in F.fuzz_seeds("Firmenwerte im Monatstakt"):
            with self.subTest(seed=seed), F.case(seed):
                got.append(self.checks(seed))
        if len(got) > 60:
            self.assertGreater(got.count("known"), len(got) // 8)

    def test_random_company_values(self):
        seen: Dict[str, int] = {}
        for seed in F.fuzz_seeds("Firmenwerte"):
            with self.subTest(seed=seed), F.case(seed):
                k = self.check(seed)
                seen[k] = seen.get(k, 0) + 1
                if seed % 8 == 0:
                    self.check(seed, bare=True)
        if sum(seen.values()) >= 40:                    # (the worlds hold what they are for)
            self.assertGreater(seen.get("known", 0), sum(seen.values()) * 0.3, seen)
            self.assertGreaterEqual(len(seen), 4, seen)


def core_day(t: dict) -> date:
    import mm_bridge
    return mm_bridge.local_date(t["bookingDate"])


if __name__ == "__main__":
    unittest.main()
