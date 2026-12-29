"""VAT on what was agreed, from the leases (vat_rent.py): the rent of each month whenever it is paid, the payments only matched to
it -- each case of the law reckoned by hand to the cent, and random worlds in which every number is reckoned a second way.
All names and amounts are made up."""
import copy
import os
import random
import sys
import types
import unittest
from datetime import date, timedelta

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))
__import__("program")  # the program's parts on the path (src/<area>/), also when run alone

import core                                                         # noqa: E402
import report                                                       # noqa: E402
import tax                                                          # noqa: E402
import vat                                                          # noqa: E402
import vat_rent                                                     # noqa: E402
import leases                                                       # noqa: E402
import fixtures as F                                                # noqa: E402
import test_cashflow as C                                           # noqa: E402  (the module: pytest would run its cases here again)

RENT, REPAIR, OTHER = "Vermietung\\Parkweg\\Miete", "Vermietung\\Parkweg\\Reparatur", "Vermietung\\Nordhof\\Miete"
DEPOSIT = "Vermietung\\Parkweg\\Kaution"
MONTHS = C.MONATE_DE


def lease(lid="l1", tenant="Muster Handel GmbH", iban="DE77", net=800, utilities=200, start="2026-01", **more):
    """1,000.00 net (800 rent, 200 utilities) and 190.00 VAT: 1,190.00 a month, due on the 3rd."""
    out = {"id": lid, "tenant": tenant, "start": start, "units": [{"name": "Laden", "kind": "commercial", "area_sqm": 100}], "due_workday": False,
           "rents": [{"from": start, "net": net, "utilities": utilities, "reason": "start"}], "vat": "taxable",
           "payers": [{"iban": iban, "name": ""}] if iban else []}
    out.update(more)
    return out


class World:
    """An area m (Muster GbR, account kk) with its leases, payments and statements -- and its returns."""

    def __init__(self, lzs=None, **vat_settings):
        self.txs, self.n, self.statements, self.einvoices, self.letters = [], 0, [], {}, []
        self.tax = {"vat": {"m": dict({"mode": "monthly", "basis": "soll"}, **vat_settings)}}
        self.properties = [{"id": "p1", "name": "Parkweg", "area": "m", "category": "Vermietung / Parkweg", "leases": lzs if lzs is not None else [lease()]}]
        self.pay(date(2025, 12, 1), -11.9, cat=REPAIR, iban="DE99", name="Handwerk")      # (the area's first booking: before every lease)

    def pay(self, day, amount, purpose="", cat=RENT, iban="DE77", name="Muster Handel GmbH"):
        self.n += 1
        self.txs.append((self.n, "kk", day, amount, {"cat": cat, "purpose": purpose, "name": name, "iban": iban}))
        return self.n

    def statement(self, day, balance, prepaid=2856.0, period="2026-01", lid="l1"):
        self.statements.append({"number": "R-%d" % (len(self.statements) + 1), "kind": "statement", "area": "m", "property": "p1", "lease": lid, "period": period,
                                "date": day.isoformat(), "balance": balance, "prepaid": prepaid})

    def reminder(self, day, month, open_, interest, costs, lid="l1", **more):
        """A letter that asked for a month's rent with interest and costs beside it, as the register keeps it; the sum it asked for."""
        self.letters.append(dict({"number": "", "kind": "rent_reminder", "id": "r%d" % len(self.letters), "property": "p1", "lease": lid, "date": day.isoformat(),
                                  "open": open_, "months": [{"month": month, "open": open_}], "interest": interest, "costs": costs, "flat": 0,
                                  "total": round(open_ + interest + costs, 2)}, **more))
        return self.letters[-1]["total"]

    def config(self):
        cfg = core.merged_config({"balance": {"roles": {k: v[2] for k, v in C.ACCOUNTS.items()}}, "areas": C.TurnOfYear.AREAS(), "real_estate": self.properties})
        cfg["tax"].update(self.tax)
        return core._shape(cfg)

    def ledger(self):
        return C.make_ledger(self.txs)

    def rows(self, cfg):
        led = self.ledger()
        area = next(b for b in core.bereiche_for(led, cfg) if b["id"] == "m")
        return tax.area_rows(led, cfg, area, report.account_roles(led, cfg))[0]

    def returns(self, year=2026, today=date(2027, 2, 15), leases_too=True, filed=None):
        cfg = self.config()
        rows, sett = self.rows(cfg), vat.settings(cfg, "m")
        led = self.ledger()
        beside = core.beside_rent(led, cfg, core.bereiche_for(led, cfg), self.letters, today)
        self.book = vat_rent.book(rows, cfg, "m", sett, self.statements, today, beside) if leases_too else None
        return vat.build_vat(rows, year, sett, cfg["tax"].get("vat_rates") or {}, {i: [f["date"]] for i, (f,) in self.einvoices.items()}, filed or {}, today,
                             cfg["tax"].get("vat_of") or {}, self.book, self.einvoices, beside=beside)["periods"]

    def net(self, kz="81", **kw):
        """The exact base of a number, month by month."""
        return [p["exact"][kz] for p in self.returns(**kw)]


def monthly(w, months, year=2026, amount=1190.0, day=3, named=True, **kw):
    for m in months:
        w.pay(date(year, m, day), amount, purpose="Miete %02d/%d" % (m, year) if named else "Miete", **kw)


class ByHand(unittest.TestCase):
    """Each case of the law, reckoned by hand: 1,000.00 net and 190.00 VAT a month."""
    maxDiff = None

    def test_every_month_its_rent_paid_or_not(self):
        """A month's rent is taxed with the month it is for (UStAE 13.4): paid on time, late, in part or not at all."""
        w = World()
        monthly(w, [1, 2, 5, 6, 7, 8, 9, 10, 11, 12])                 # March: 595 of it; April: only in July
        w.pay(date(2026, 3, 3), 595.0, "Miete 03/2026")
        w.pay(date(2026, 7, 20), 1190.0, "Miete April")
        self.assertEqual(w.net(), [1000.0] * 12)
        p = w.returns()
        self.assertEqual((p[2]["kz"]["81"], p[2]["tax"]["81"], p[2]["kz"]["83"]), (1000, 190.0, 190.0))
        t = [x["rent"]["tenants"] for x in p]
        self.assertEqual([(x[0]["due"], x[0]["paid"], x[0]["diff"]) for x in t[:4]], [(1190.0, 1190.0, 0.0)] * 2 + [(1190.0, 595.0, 595.0), (1190.0, 1190.0, 0.0)])
        self.assertEqual((t[2][0]["tenant"], t[2][0]["object"], t[2][0]["property"], t[2][0]["lease"]), ("Muster Handel GmbH", "Parkweg", "p1", "l1"))
        # by the payments alone (no lease): March half, April in July
        self.assertEqual(w.net(leases_too=False)[2:7], [500.0, 0.0, 1000.0, 1000.0, 2000.0])

    def test_all_on_time_the_same_as_by_payment(self):
        """Every tenant pays each month's rent in that month: what was agreed is what was paid."""
        w = World([lease(), lease("l2", "Nordlicht KG", "DE88", net=333.33, utilities=0, vat_rate=7), lease("l3", "Anna Beispiel", "DE89", net=650, utilities=150,
                  vat="exempt", units=[{"name": "Wohnung", "kind": "housing"}])])
        w.tax["vat_rates"] = {"Vermietung / Parkweg / Wohnung": "out:free", "Vermietung / Parkweg / Lager": "out:7"}
        monthly(w, range(1, 13))
        monthly(w, range(1, 13), amount=356.66, iban="DE88", name="Nordlicht KG", cat="Vermietung\\Parkweg\\Lager")
        monthly(w, range(1, 13), amount=800.0, iban="DE89", name="Anna Beispiel", cat="Vermietung\\Parkweg\\Wohnung")
        a, b = w.returns(), w.returns(leases_too=False)
        self.assertEqual([p["exact"] for p in a], [p["exact"] for p in b])
        self.assertEqual([a[0]["exact"][k] for k in ("81", "86", "48")], [1000.0, 333.33, 800.0])
        self.assertEqual([p["kz"] for p in a], [p["kz"] for p in b])

    def test_paid_in_advance_in_the_month_before(self):
        """Paid before the month of the service: taxed when received (§ 13 Abs. 1 Nr. 1 a S. 4), the month itself holds the rest."""
        w = World()
        w.pay(date(2026, 1, 3), 1190.0, "Miete Januar 2026")
        w.pay(date(2026, 1, 30), 1190.0, "Miete Februar 2026")
        w.pay(date(2026, 2, 27), 595.0, "Miete März 2026")            # half of March in advance
        w.pay(date(2026, 3, 5), 595.0, "Miete März 2026")
        w.pay(date(2026, 12, 30), 1190.0, "Miete Januar 2027")        # the next year's in December
        got = w.net()
        self.assertEqual(got[:4] + got[10:], [2000.0, 500.0, 500.0, 1000.0, 1000.0, 2000.0])
        self.assertEqual(w.net(year=2027)[:2], [0.0, 1000.0])
        # without a month in the text: the rent next due
        w = World()
        for d in (date(2026, 1, 2), date(2026, 1, 30), date(2026, 2, 27)):
            w.pay(d, 1190.0, "Miete")
        self.assertEqual(w.net()[:4], [2000.0, 1000.0, 0.0, 1000.0])
        self.assertEqual([x["by"] for x in w.returns()[0]["rows"]], ["rent", "ahead"])

    def test_paid_too_much_and_paid_back(self):
        """More than owed is consideration until it is paid back (UStAE 10.1 Abs. 3): 119 too much in January -- taxed there; paid
        back in March -- less there."""
        w = World()
        w.pay(date(2026, 1, 3), 1309.0, "Miete 01/2026")
        monthly(w, [2, 3])
        w.pay(date(2026, 3, 20), -119.0, "Erstattung zuviel gezahlte Miete")
        self.assertEqual(w.net()[:4], [1100.0, 1000.0, 900.0, 1000.0])
        # a rent paid twice, the second paid back in the same month: as if it had never come
        w = World()
        monthly(w, [1])
        w.pay(date(2026, 1, 9), 1190.0, "Miete 01/2026")
        w.pay(date(2026, 1, 20), -1190.0, "Doppelzahlung zurück")
        self.assertEqual(w.net()[:2], [1000.0, 1000.0])
        self.assertEqual(w.returns()[0]["rent"]["tenants"][0]["diff"], 0.0)
        # after the lease ended, no month left: taxed when received, less when paid back
        w = World([lease(end="2026-03")])
        monthly(w, [1, 2, 3, 4])
        w.pay(date(2026, 8, 5), -1190.0, "Miete April irrtümlich")
        self.assertEqual(w.net()[:8], [1000.0] * 4 + [0.0] * 3 + [-1000.0])

    def test_a_debit_returned(self):
        """The money never came: the month is owed again, its tax stays -- with the bank's fee or without."""
        w = World()
        monthly(w, [1, 2, 3])
        w.pay(date(2026, 3, 9), -1190.0, "Rücklastschrift mangels Deckung")
        self.assertEqual(w.net()[:4], [1000.0] * 4)
        self.assertEqual(w.returns()[2]["rent"]["tenants"][0]["diff"], 1190.0)
        w.pay(date(2026, 4, 28), 1190.0, "Miete März")
        self.assertEqual((w.net()[:4], w.returns()[2]["rent"]["tenants"][0]["diff"]), ([1000.0] * 4, 0.0))
        w = World()
        monthly(w, [1])
        w.pay(date(2026, 1, 12), -1193.0, "Rückbelastung")
        self.assertEqual((w.net()[0], w.returns()[0]["rent"]["tenants"][0]["diff"]), (1000.0, 1190.0))

    def test_paid_later(self):
        """Rent of the year before paid in the next: in its own month, nothing when it comes."""
        w = World()
        monthly(w, range(1, 12))
        w.pay(date(2027, 1, 25), 1190.0, "Miete Dezember 2026")
        self.assertEqual(w.net(), [1000.0] * 12)
        self.assertEqual(w.net(year=2027)[:3], [1000.0, 1000.0, 0.0])          # (today is in February 2027)

    def test_service_charge_statement(self):
        """The balance on top in the month of the statement, whenever it is paid; a credit less when it is paid back -- or when the
        tenant keeps it from a month's rent."""
        base = lambda: World([lease(start="2025-01")])
        w = base(); w.txs.clear()
        monthly(w, range(1, 13), year=2025); monthly(w, range(1, 13))
        w.statement(date(2026, 3, 15), 238.0, period="2025-01")
        w.pay(date(2026, 4, 20), 238.0, "Nachzahlung Nebenkostenabrechnung 2025")
        got = w.net()
        self.assertEqual(got, [1000.0, 1000.0, 1200.0] + [1000.0] * 9)
        t = [p["rent"]["tenants"][0] for p in w.returns()]
        self.assertEqual((t[2]["due"], t[2]["paid"], t[3]["due"], t[3]["paid"]), (1428.0, 1428.0, 1190.0, 1190.0))
        # without a word of what it is: by its amount
        w.txs[-1][4]["purpose"] = "Überweisung"
        self.assertEqual((w.net(), w.returns()[2]["rent"]["tenants"][0]["diff"]), (got, 0.0))
        # a credit of 119, paid back in May
        w = base(); w.txs.clear()
        monthly(w, range(1, 13), year=2025); monthly(w, range(1, 13))
        w.statement(date(2026, 3, 15), -119.0, period="2025-01")
        self.assertEqual(w.net(), [1000.0] * 12)
        w.pay(date(2026, 5, 10), -119.0, "Guthaben Nebenkosten 2025")
        self.assertEqual(w.net(), [1000.0] * 4 + [900.0] + [1000.0] * 7)
        # ... or kept from April's rent
        w = base(); w.txs.clear()
        monthly(w, range(1, 13), year=2025); monthly(w, [1, 2, 3, 5, 6, 7, 8, 9, 10, 11, 12])
        w.statement(date(2026, 3, 15), -119.0, period="2025-01")
        w.pay(date(2026, 4, 3), 1071.0, "Miete 04/2026 abzüglich Guthaben")
        self.assertEqual(w.net(), [1000.0] * 3 + [900.0] + [1000.0] * 8)
        self.assertEqual(w.returns()[3]["rent"]["tenants"][0]["diff"], 0.0)

    def test_statement_with_advances_not_paid(self):
        """The statement reckons with what was paid of the advances: what was not is in its balance and owed no longer as an advance
        -- else it would be taxed twice. December's rent not paid: 238 of it the advance; costs as the advances (2,856): the
        balance is 238, and nothing more is taxed."""
        w = World([lease(start="2025-01")]); w.txs.clear()
        monthly(w, range(1, 12), year=2025); monthly(w, range(1, 13))
        w.statement(date(2026, 3, 15), 238.0, prepaid=2618.0, period="2025-01")
        self.assertEqual(w.net(), [1000.0] * 12)
        rows = [x for x in w.returns()[2]["rows"] if x["by"] != "rent"]
        self.assertEqual([(x["by"], x["net"], x["month"]) for x in rows], [("settled", -200.0, "2025-12"), ("statement", 200.0, "s2025-01")])
        dec = w.returns(year=2025)[11]
        self.assertEqual((dec["exact"]["81"], dec["rent"]["tenants"][0]["diff"]), (1000.0, 952.0))
        # costs 119 higher: only those on top
        w.statements[0]["balance"] = 357.0
        self.assertEqual(w.net()[:4], [1000.0, 1000.0, 1100.0, 1000.0])
        # made a second time with another result: that holds, from its month on
        w.statement(date(2026, 6, 2), 238.0, prepaid=2618.0, period="2025-01")
        self.assertEqual(w.net()[:7], [1000.0, 1000.0, 1100.0, 1000.0, 1000.0, 900.0, 1000.0])

    def test_statement_kontor_does_not_know(self):
        """A back payment for a statement not made in Kontor: taxed when it is paid, and no month's rent."""
        w = World()
        monthly(w, range(1, 13))
        w.pay(date(2026, 5, 20), 238.0, "Nebenkostenabrechnung 2025 Nachzahlung")
        self.assertEqual(w.net(), [1000.0] * 4 + [1200.0] + [1000.0] * 7)
        self.assertEqual({p["rent"]["tenants"][0]["diff"] for p in w.returns()}, {0.0})
        self.assertEqual(w.returns()[4]["rent"]["by_payment"], 0)

    def _diffs(self, w, **kw):
        """What the tenants still owe, over all months."""
        return round(sum(t["diff"] for p in w.returns(**kw) for t in p["rent"]["tenants"]), 2)

    def test_a_statement_paid_together_with_the_rent(self):
        """One transfer for April's rent and the balance of the statement -- with the month in its text or without, a little before the
        rent is due or after: both paid, nothing in advance, whatever comes later."""
        for text in ("Miete 04/2026 + NK-Nachzahlung 2025", "Miete und Nebenkosten-Nachzahlung", "Miete"):
            for day in (date(2026, 4, 1), date(2026, 4, 3), date(2026, 4, 20)):
                w = World([lease(start="2025-01")]); w.txs.clear()
                monthly(w, range(1, 13), year=2025); monthly(w, [1, 2, 3, 5, 6, 7, 8, 9, 10, 11, 12])
                w.statement(date(2026, 3, 15), 238.0, period="2025-01")
                w.pay(day, 1428.0, text)
                self.assertEqual((w.net(), self._diffs(w)), ([1000.0, 1000.0, 1200.0] + [1000.0] * 9, 0.0), (text, day))
        # the balance alone, its text naming the months of the statement
        w = World([lease(start="2025-01")]); w.txs.clear()
        monthly(w, range(1, 13), year=2025); monthly(w, range(1, 13))
        w.statement(date(2026, 3, 15), 238.0, period="2025-01")
        w.pay(date(2026, 4, 1), 238.0, "Nebenkosten 01/2025 bis 12/2025")
        self.assertEqual((w.net(), self._diffs(w)), ([1000.0, 1000.0, 1200.0] + [1000.0] * 9, 0.0))
        # the rent called "Abrechnung" of its month, to the cent, long before it is due: that month's, not the statement's still open
        w = World([lease(due_day=12)])
        monthly(w, [1, 2, 3, 5, 6, 7, 8, 9, 10, 11, 12])
        w.statement(date(2026, 3, 15), 238.0, period="2026-01")
        w.pay(date(2026, 3, 27), 1190.0, "Abrechnung 04/2026"); w.pay(date(2026, 3, 28), 238.0, "Nebenkosten 01/2025 bis 12/2025")
        self.assertEqual((sum(w.net()), self._diffs(w)), (12200.0, 0.0))
        self.assertEqual(w.net()[2:4], [2200.0, 0.0])          # (April's received in March)

    def test_a_back_payment_without_a_statement(self):
        """"Nachzahlung", "Abrechnung" and no statement in Kontor: it pays the rent still open -- only what is left counts by itself."""
        for text in ("Nachzahlung", "Nachforderung laut Mahnung", "Mahnung 2, Abrechnungsnr. 4711", "Monatsabrechnung 04/2026 Laden", "Abrechnung April",
                     "Nachzahlung Indexanpassung 02-04/2026", "Mieterhöhung Nachzahlung", "Rate 1 Nachzahlung"):
            w = World()
            monthly(w, [1, 2, 3] + list(range(5, 13)))
            w.pay(date(2026, 4, 3), 1190.0, text)
            self.assertEqual((w.net(), self._diffs(w)), ([1000.0] * 12, 0.0), text)
        w = World()
        monthly(w, [1, 2, 3] + list(range(5, 13)))
        w.pay(date(2026, 4, 3), 595.0, "Miete 04/2026")
        w.pay(date(2026, 4, 20), 714.0, "Nachzahlung Rest")                   # 595 for April, 119 for something Kontor does not know
        self.assertEqual((w.net(), self._diffs(w)), ([1000.0] * 3 + [1100.0] + [1000.0] * 8, 0.0))
        # the month's rent not paid yet, another amount: no part of it
        w = World()
        monthly(w, [1, 2, 3, 4] + list(range(6, 13)))
        w.pay(date(2026, 5, 4), 238.0, "Abrechnung 2025 Nachzahlung")
        w.pay(date(2026, 5, 6), 1190.0, "Miete")
        self.assertEqual((w.net(), self._diffs(w)), ([1000.0] * 4 + [1200.0] + [1000.0] * 7, 0.0))

    def test_a_text_that_never_changes(self):
        """A standing order naming the contract's date, a month before the lease, the same month every time -- or a slip in the year: the
        rent all the same. A rent of a time before the lease, paid late while nothing is due: by itself."""
        for text in ("Miete Laden, Vertrag 11/2025", "Miete 01/2026", "Miete Januar", "Miete 12/2024"):
            w = World()
            for m in range(1, 13):
                w.pay(date(2026, m, 3), 1190.0, text)
            self.assertEqual((w.net(), self._diffs(w)), ([1000.0] * 12, 0.0), text)
        w = World()                                                    # the second one two weeks after the first, for February
        for d in [date(2026, 1, 11)] + [date(2026, m, 25) for m in range(1, 12)]:
            w.pay(d, 1190.0, "Miete Laden, Vertrag 11/2025")
        self.assertEqual((w.net(), self._diffs(w)), ([2000.0] + [1000.0] * 10 + [0.0], 0.0))
        w = World()
        monthly(w, range(2, 13))
        w.pay(date(2026, 1, 3), 1190.0, "Miete 01/2025")
        self.assertEqual((w.net(), self._diffs(w)), ([1000.0] * 12, 0.0))
        w = World(); w.txs[0] = (1, "kk", date(2025, 10, 1)) + w.txs[0][3:]
        monthly(w, range(1, 13))
        w.pay(date(2026, 1, 12), 595.0, "Miete 12/2025 alter Vertrag")
        self.assertEqual((w.net(year=2025)[11], w.net(), self._diffs(w)), (500.0, [1000.0] * 12, 0.0))      # (in the month its text names)

    def test_a_second_property_with_the_same_tenant(self):
        """The tenant of one property is that of another bought later: the months before belong to its seller -- the transfer entered, or
        said by the first booking of that property alone."""
        for entered in (True, False):
            w = World([lease()])
            w.properties.append({"id": "p2", "name": "Nordhof", "area": "m", "category": "Vermietung / Nordhof", "leases": [lease("l2", start="2019-05")]})
            if entered:
                w.properties[1]["depreciation"] = {"from": "2026-07"}
            monthly(w, range(1, 13)); monthly(w, range(7, 13), cat=OTHER)
            self.assertEqual((w.net(), self._diffs(w)), ([1000.0] * 6 + [2000.0] * 6, 0.0))
            self.assertEqual([x["lease"] for x in w.returns()[0]["rent"]["cut"]], [] if entered else ["l2"])
        # in the middle of a month: that month's rent was still the seller's
        w = World([lease(start="2019-05")])
        w.properties[0]["calcs"] = [{"id": "k1", "name": "Basis", "active": True, "inputs": {"transfer_date": "2026-07-16", "purchase_price": 1}}, "x"]
        monthly(w, range(8, 13))
        self.assertEqual(w.net(), [0.0] * 7 + [1000.0] * 5)
        # sold in July, its rent not paid here: the buyer's -- said, not counted; paid here: counted
        w = World(); w.properties[0]["depreciation"] = {"sold": "2026-07"}
        monthly(w, range(1, 7))
        self.assertEqual((w.net(), w.returns()[6]["rent"]["sold"]), ([1000.0] * 6 + [0.0] * 6, [{"property": "p1", "lease": "l1", "tenant": "Muster Handel GmbH", "month": "2026-07"}]))
        monthly(w, [7])
        self.assertEqual((w.net(), w.returns()[6]["rent"]["sold"]), ([1000.0] * 7 + [0.0] * 5, []))

    def test_what_the_tenant_pays_besides(self):
        """A bill of yours the tenant pays (a category that is no letting): a sale of its own, no month's rent -- and its refund too. Where
        no payment of theirs has a category of letting, every one is taken for the rent, as ever."""
        w = World([lease(end="2026-06")])
        monthly(w, range(1, 6))
        w.tax["vat_rates"] = {"Honorar": "out:19"}
        w.pay(date(2026, 9, 7), 1190.0, "Rechnung 77 Montage", cat="Honorar")
        self.assertEqual((w.net(), self._diffs(w)), ([1000.0] * 6 + [0.0] * 2 + [1000.0] + [0.0] * 3, 1190.0))
        w.pay(date(2026, 10, 7), -119.0, "Rechnung 77 Nachlass", cat="Honorar")
        self.assertEqual((w.net()[9], self._diffs(w)), (-100.0, 1190.0))
        w = World(); w.tax["vat_rates"] = {"Erlöse": "out:19"}; w.properties[0]["category"] = ""
        monthly(w, range(1, 13), cat="Erlöse")
        self.assertEqual((w.net(), self._diffs(w)), ([1000.0] * 12, 0.0))
        # a credit note of theirs for a repair: input tax less, no rent
        w = World()
        monthly(w, range(1, 13))
        w.pay(date(2026, 2, 5), -595.0, "Rechnung 12", cat=REPAIR); w.pay(date(2026, 2, 10), 119.0, "Gutschrift zu Rechnung 12", cat=REPAIR)
        self.assertEqual((w.net(), w.net(kz="66")[1]), ([1000.0] * 12, 76.0))

    def test_a_lease_that_follows(self):
        """Extended by a new lease: rent paid ahead on the old one's last days, or twice before, is the new one's."""
        two = lambda: World([lease(end="2026-06"), lease("l2", start="2026-07")])
        w = two()
        for m in range(1, 13):
            w.pay(date(2026, m - 1, 22) if m > 1 else date(2025, 12, 22), 1190.0, "Miete")
        self.assertEqual((sum(w.net()), self._diffs(w), sum(x["exact"]["81"] for x in w.returns(year=2025))), (11000.0, 0.0, 1000.0))
        self.assertEqual(w.net(), [1000.0] * 11 + [0.0])
        w = two()
        monthly(w, [1, 2, 3, 3, 4, 5, 6, 8, 9, 10, 11, 12], named=False)       # March twice, July not
        self.assertEqual((sum(w.net()), self._diffs(w)), (12000.0, 0.0))

    def test_a_debit_returned_in_the_banks_name(self):
        """Its name is the bank's, not the tenant's: found by its amount (with the fee), by the month it names -- the month is owed again."""
        for text, amount, cat in (("Rücklastschrift Miete 03/2026", -1190.0, RENT), ("Rückbelastung", -1193.5, ""), ("Rücklastschrift Miete 03/2026", -1190.0, "Bank\\Gebühren")):
            w = World()
            monthly(w, [1, 2, 3, 4])
            w.pay(date(2026, 4, 8) if "03" in text else date(2026, 3, 9), amount, text, cat=cat, iban="", name="Sparkasse Musterstadt")
            if "03" not in text:
                w.txs = [t for t in w.txs if t[2] != date(2026, 4, 3)]
            p = w.returns(today=date(2026, 4, 20))
            self.assertEqual([x["exact"]["81"] for x in p[:4]], [1000.0] * 4, text)
            self.assertEqual([x["rent"]["tenants"][0]["diff"] for x in p[:4]], [0.0, 0.0, 1190.0, 0.0 if "03" in text else 1190.0], text)
        # two it could be, of 1,190.00 and of 1,190.61: a bank's fee is a round one -- 3.00, not 2.39
        w = World([lease(), lease("l2", "Zweite GmbH", "DE78", net=1000.51, utilities=0)])
        w.pay(date(2026, 1, 3), 1190.0, "Miete"); w.pay(date(2026, 1, 4), 1190.61, "Miete", iban="DE78", name="Zweite GmbH")
        w.pay(date(2026, 1, 6), -1193.0, "Rücklastschrift", cat="", iban="", name="Sparkasse Musterstadt")
        self.assertEqual([t["diff"] for t in w.returns(today=date(2026, 1, 20))[0]["rent"]["tenants"]], [1190.0, 0.0])
        # the month its text names counts before the sum: with the fee it is just what another tenant paid -- the return and the tab alike
        w = World([lease(), lease("l2", "Zweite GmbH", "DE78", net=1002.52, utilities=0)])          # (1,193.00)
        w.pay(date(2026, 4, 1), 1190.0, "Miete 04/2026"); w.pay(date(2026, 4, 3), 1193.0, "Miete 04/2026", iban="DE78", name="Zweite GmbH")
        w.pay(date(2026, 5, 1), 1190.0, "Miete 05/2026"); w.pay(date(2026, 5, 2), 1193.0, "Miete 05/2026", iban="DE78", name="Zweite GmbH")
        w.pay(date(2026, 5, 4), -1193.0, "Rückbelastung Miete 05/2026 Muster Handel GmbH", cat="", iban="", name="Sparkasse Musterstadt")
        self.assertEqual([[t["diff"] for t in p["rent"]["tenants"]] for p in w.returns(today=date(2026, 5, 20))[3:5]], [[0.0, 0.0], [1190.0, 0.0]])
        tx = lambda i, day, amount, text: types.SimpleNamespace(id=i, booking_date=date(2026, *day), amount=amount, purpose=text, booking_text="", name="", counter_iban="DE77")
        refs = lambda t: tax.period_refs("%s %s" % (t.purpose, t.booking_text), t.booking_date)
        txs = [tx(1, (4, 1), 1193.0, "Miete 04/2026"), tx(2, (5, 1), 1190.0, "Miete 05/2026"), tx(3, (5, 4), -1193.0, "Rückbelastung Miete 05/2026")]
        self.assertEqual([(a.id, b.id) for a, b in leases.gone_back(lambda t: [0], txs, refs)], [(2, 3)])
        txs[2].purpose = "Rückbelastung"                               # (it names none: the sum)
        self.assertEqual([(a.id, b.id) for a, b in leases.gone_back(lambda t: [0], txs, refs)], [(1, 3)])
        # nothing it could be: as its category says
        w = World()
        monthly(w, [1, 2, 3])
        w.pay(date(2026, 3, 9), -300.0, "Rücklastschrift", iban="", name="Sparkasse Musterstadt")
        self.assertEqual(w.net()[2], 747.9)

    def test_a_rent_due_long_after_its_month(self):
        """One payer of two leases, one's rent due on the 28th workday after its month: "Miete" in January pays December's, still open, never January's first --
        the month was more than a month before its day and was left out."""
        late = dict(due_day=28, due_workday=True, in_advance=False)
        w = World([lease(start="2026-10", **late), lease("l2", net=2000, utilities=0, start="2026-10")])
        monthly(w, [10, 11, 12], amount=2380.0)
        monthly(w, [10, 11])
        w.pay(date(2027, 1, 3), 1190.0, "Miete")
        w.returns(today=date(2027, 1, 18))
        self.assertEqual([(c.key, c.paid) for c in w.book.claims[0]][:4], [("2026-10", 119000), ("2026-11", 119000), ("2026-12", 119000), ("2027-01", 0)])

    def test_a_credit_kept_from_the_rent(self):
        """In one month, in parts, more than a month's rent -- and the month it lowers stays the same when more comes in."""
        def world(credit, paid):
            w = World([lease(start="2025-01")]); w.txs.clear()
            monthly(w, range(1, 13), year=2025); monthly(w, [1, 2, 3])
            w.statement(date(2026, 3, 15), -credit, period="2025-01")
            for m in range(4, 13):
                x = paid.get(m, 1190.0)
                if x:
                    w.pay(date(2026, m, 3), x, "Miete")
            return w
        for credit, paid, want in ((119.0, {4: 1071.0}, {4: 900.0}), (238.0, {4: 1071.0, 5: 1071.0}, {4: 900.0, 5: 900.0}),
                                   (1500.0, {4: 0, 5: 880.0}, {4: 0.0, 5: 739.5}), (1190.0, {6: 0}, {6: 0.0})):
            w = world(credit, paid)
            self.assertEqual(w.net(), [want.get(m, 1000.0) for m in range(1, 13)], credit)
            self.assertEqual(self._diffs(w), 0.0)
            for m in range(4, 12):                                       # each month's return as it is filed on the 10th of the next
                self.assertEqual(w.net(today=date(2026, m + 1, 10))[:m], w.net()[:m], (credit, m))

    def test_money_given_back(self):
        """A credit paid out while the months to come are paid: less in that month, for good. Less rent for a reason, just a month's: no
        debit returned."""
        w = World()
        w.pay(date(2026, 1, 3), 14280.0, "Jahresmiete 2026")
        w.pay(date(2026, 5, 20), -119.0, "Guthaben Nebenkostenabrechnung 2025")
        self.assertEqual((w.net(), self._diffs(w)), ([12000.0] + [0.0] * 3 + [-100.0] + [0.0] * 7, 0.0))
        for text in ("Erstattung Miete 03/2026 wegen Wasserschaden", "Mietminderung März", "Guthaben"):
            w = World()
            monthly(w, range(1, 13))
            w.pay(date(2026, 4, 10), -1190.0, text)
            self.assertEqual((w.net(), self._diffs(w)), ([1000.0] * 3 + [0.0] + [1000.0] * 8, 0.0), text)
        w = World()                                                      # paid twice, given back
        monthly(w, [1, 2, 3, 3] + list(range(4, 13)), named=False)
        w.pay(date(2026, 3, 20), -1190.0, "Erstattung")
        self.assertEqual((w.net(), self._diffs(w)), ([1000.0] * 12, 0.0))
        w = World()                                                      # an earlier debit returned after the next was paid: the month it names
        monthly(w, [1, 2, 3, 4])
        w.pay(date(2026, 4, 8), -1190.0, "Rücklastschrift Miete 03/2026")
        self.assertEqual([p["rent"]["tenants"][0]["diff"] for p in w.returns()[:4]], [0.0, 0.0, 1190.0, 0.0])

    def test_one_payer_two_leases_of_different_rates(self):
        """A shop at 19 %, a flat free of VAT, one payer: the flat's rent is the flat's, though the shop's is open -- by its amount or its
        category; and what is given up is the shop's."""
        for amount, text in ((500.0, "Miete Wohnung 04/2026"), (500.0, "Miete"), (250.0, "Miete 04/2026")):
            w = World([lease(), lease("l2", net=500, utilities=0, vat="exempt", units=[{"name": "Wohnung", "kind": "housing"}])])
            w.tax["vat_rates"] = {"Vermietung / Parkweg / Wohnung": "out:free"}
            for m in range(1, 4):
                w.pay(date(2026, m, 3), 1690.0, "Miete %02d/2026" % m)
            w.pay(date(2026, 3, 30), amount, text, cat="Vermietung\\Parkweg\\Wohnung")
            w.tax["vat_lost"] = {"p1|l1": {"2026-04": "2026-08"}}
            p = w.returns()
            self.assertEqual([x["exact"]["81"] for x in p[:4]], [1000.0] * 4)
            self.assertEqual([x["exact"]["48"] for x in p[:4]], [500.0, 500.0, 500.0 + amount, 500.0 - amount])
            self.assertEqual(p[7]["exact"]["50"], 1000.0)

    def test_small_cases(self):
        """The same surname with IBANs of their own; a rent paid with the deposit; tax-free rent in a category "none"; the first month
        of the data; a cent short; a stranger's rent of the same amount."""
        w = World([lease(tenant="Hans Müller", end="2026-06", payers=[{"iban": "DE77", "name": "Müller"}]),
                   lease("l2", "Petra Müller", "DE88", start="2026-07", payers=[{"iban": "DE88", "name": "Müller"}])])
        monthly(w, range(1, 6), name="Hans Müller"); monthly(w, range(7, 13), iban="DE88", name="Petra Müller", named=False)
        self.assertEqual([[(x["lease"], x["diff"]) for x in p["rent"]["tenants"]] for p in w.returns()[4:8]], [[("l1", 0.0)], [("l1", 1190.0)], [("l2", 0.0)], [("l2", 0.0)]])
        w = World()
        n = w.pay(date(2026, 1, 2), 4760.0, "Miete 01/2026 und Kaution 3 MM")
        monthly(w, range(2, 13))
        self.assertEqual((w.net(), self._diffs(w)), ([1000.0] * 12, 0.0))
        self.assertEqual([(x["id"], x["amount"]) for x in w.returns()[0]["rent"]["aside"]], [(n, 3570.0)])
        w = World([lease(vat="exempt", units=[{"name": "Wohnung", "kind": "housing"}])]); w.tax["vat_rates"] = {RENT.replace("\\", " / "): "none"}
        monthly(w, range(1, 13), amount=1000.0)
        self.assertEqual((w.net(kz="48"), self._diffs(w)), ([1000.0] * 12, 0.0))
        w = World(); w.txs[0] = (1, "kk", date(2026, 2, 10)) + w.txs[0][3:]
        for m in range(2, 13):
            w.pay(date(2026, m, 20), 1190.0, "Miete")
        self.assertEqual(w.net(), [0.0] + [1000.0] * 11)
        w = World()
        monthly(w, range(1, 13), amount=1189.99)
        self.assertEqual((w.returns()[11]["rent"]["owed"], w.net()[0]), ([], 1000.0))
        w = World()
        monthly(w, [1, 2]); w.pay(date(2026, 2, 5), 1190.0, "Miete", iban="DE55", name="Paul Probe", cat="Vermietung\\Parkweg\\Garage")
        early = w.net(today=date(2026, 3, 2))[1]
        monthly(w, [3])
        self.assertEqual((early, w.net(today=date(2026, 3, 4))[1]), (2000.0, 2000.0))
        w = World()                                                          # statements that hold no numbers: left aside
        monthly(w, [1]); w.statement(date(2026, 1, 9), float("nan")); w.statement(date(2026, 1, 9), 1e308); w.statement(date(2026, 1, 9), 5.0, prepaid=None)
        self.assertEqual(w.net()[:2], [1000.0, 1000.0])

    def test_a_rent_changed_for_months_gone_by(self):
        """Agreed in June from March on (§ 17 Abs. 1 S. 8): the months filed stay, the difference is June's -- more is owed from then on,
        less counts when it is paid back or kept. Without the month it was agreed in: each month as the lease says."""
        def world(net, agreed, paid):
            lz = lease()
            lz["rents"].append(dict({"from": "2026-03", "net": net, "utilities": 200, "reason": "agreement"}, **({"agreed": agreed} if agreed else {})))
            w = World([lz])
            for m in range(1, 13):
                w.pay(date(2026, m, 3), paid(m), "Miete")
            return w
        more = lambda m: 1190.0 if m < 6 else 1309.0
        w = world(900, "2026-06", more)
        w.pay(date(2026, 6, 15), 357.0, "Nachzahlung Mieterhöhung")
        self.assertEqual((w.net(), self._diffs(w)), ([1000.0] * 5 + [1400.0] + [1100.0] * 6, 0.0))
        self.assertEqual([(x["by"], x["month"], x["net"]) for x in w.returns()[5]["rows"]], [("agreed", "2026-03", 100.0), ("agreed", "2026-04", 100.0), ("agreed", "2026-05", 100.0), ("rent", "2026-06", 1100.0)])
        self.assertEqual(w.net(today=date(2026, 5, 31))[:5], [1000.0] * 5)                     # (filed before: the same)
        w = world(900, "", more)
        w.pay(date(2026, 6, 15), 357.0, "Nachzahlung Mieterhöhung")
        self.assertEqual(w.net(), [1000.0] * 2 + [1100.0] * 10)
        less = lambda m: 1190.0 if m < 6 else 1071.0
        w = world(700, "2026-06", less)                                  # paid back in July
        self.assertEqual((w.net(), self._diffs(w)), ([1000.0] * 5 + [900.0] * 7, 0.0))
        w.pay(date(2026, 7, 8), -357.0, "Erstattung Mietminderung 03-05/2026")
        self.assertEqual((w.net(), self._diffs(w)), ([1000.0] * 5 + [900.0, 600.0] + [900.0] * 5, 0.0))
        w = world(700, "2026-06", lambda m: 714.0 if m == 7 else less(m))                      # kept from July's rent
        self.assertEqual((w.net(), self._diffs(w)), ([1000.0] * 5 + [900.0, 600.0] + [900.0] * 5, 0.0))

    def test_what_is_kept(self):
        """What Kontor keeps of the settings: the month a basis holds from, the rent given up, the month a rent was agreed in -- a month
        each, anything else left out or refused."""
        cfg = core._shape(core.merged_config({"areas": C.TurnOfYear.AREAS(), "tax": {
            "vat": {"m": {"mode": "monthly", "basis": "soll", "since": "2026-03"}, "n": {"mode": "monthly", "basis": "ist", "since": "2026-13"}},
            "vat_lost": {"p1|l1": {"2026-04": "2026-08", "x": "2026-08", "2026-05": "bald"}, "p1|l2": {}, "p1|l3": 7}}}))
        self.assertEqual(cfg["tax"]["vat"]["m"].get("since"), "2026-03")
        self.assertNotIn("since", cfg["tax"]["vat"].get("n") or {})
        self.assertEqual((cfg["tax"]["vat_lost"].get("p1|l1") or {}).get("2026-04"), "2026-08")
        for bad in (None, 7, [], {"p1|l1": 3}, {"p1|l1": {"2026-04": None}}):          # (nothing breaks, whatever stands there)
            w = World(); monthly(w, [1]); w.tax["vat_lost"] = bad
            self.assertEqual(w.net()[:4], [1000.0] * 4)
        lz = lease(); lz["rents"].append({"from": "2026-03", "net": 1, "agreed": "2026-06"})
        self.assertEqual([r.get("agreed") for r in leases.normalized(lz)["rents"]], [None, "2026-06"])
        for bad in ("Juni", "2026-13", 7):
            lz["rents"][1]["agreed"] = bad
            self.assertRaises(ValueError, leases.normalized, lz)

    def test_change_of_tenant(self):
        """One lease ends with June, the next begins with July: each month one rent, a late payment of the old tenant pays theirs."""
        w = World([lease(end="2026-06"), lease("l2", "Nordlicht KG", "DE88", net=900, utilities=200, start="2026-07")])
        monthly(w, range(1, 6))
        monthly(w, range(7, 13), amount=1309.0, iban="DE88", name="Nordlicht KG")
        self.assertEqual(w.net(), [1000.0] * 6 + [1100.0] * 6)
        w.pay(date(2026, 9, 14), 1190.0, "Rest", iban="DE77")                 # June's, at last
        self.assertEqual(w.net(), [1000.0] * 6 + [1100.0] * 6)
        self.assertEqual([(x["lease"], x["diff"]) for x in w.returns()[5]["rent"]["tenants"]], [("l1", 0.0)])
        self.assertEqual([x["lease"] for x in w.returns()[6]["rent"]["tenants"]], ["l2"])

    def test_uncollectible_and_paid_after_all(self):
        """Given up as uncollectible (§ 17 Abs. 2 Nr. 1): what was not received is taken back in that month, also in Kz 50; money
        that comes later is taxed when it comes."""
        w = World([lease(end="2026-05")])
        monthly(w, [1, 2, 3])
        w.pay(date(2026, 4, 3), 595.0, "Miete 04/2026")                       # half of April, nothing of May
        self.assertEqual(w.net()[:8], [1000.0] * 5 + [0.0] * 3)
        w.tax["vat_lost"] = {"p1|l1": {"2026-04": "2026-08", "2026-05": "2026-08"}}
        p = w.returns()
        self.assertEqual([x["exact"]["81"] for x in p], [1000.0] * 5 + [0.0, 0.0, -1500.0] + [0.0] * 4)
        self.assertEqual((p[7]["kz"]["81"], p[7]["kz"]["50"], p[7]["tax"]["81"], p[7]["kz"]["83"]), (-1500, 1500, -285.0, -285.0))
        self.assertEqual([(x["by"], x["month"], x["net"], x["also"]) for x in p[7]["rows"]], [("lost", "2026-04", -500.0, "50"), ("lost", "2026-05", -1000.0, "50")])
        self.assertEqual([x["key"] for x in p[7]["rent"]["lost"]], ["2026-04", "2026-05"])
        w.pay(date(2026, 10, 12), 714.0, "Teilzahlung Rückstand")             # 595 for April, 119 for May
        self.assertEqual(w.net(), [1000.0] * 5 + [0.0, 0.0, -1500.0, 0.0, 600.0, 0.0, 0.0])
        self.assertEqual(w.net(kz="50"), [0.0] * 7 + [1500.0] + [0.0] * 4)
        # taken back in Kontor: as it was, the payment is April's and May's
        w.tax["vat_lost"] = {}
        self.assertEqual(w.net(), [1000.0] * 5 + [0.0] * 7)

    def test_uncollectible_in_the_month_itself_and_a_rent_that_goes_on(self):
        """Given up in the month of the rent itself: rent and correction in the same return. A tenant who pays on: their payments
        go to the rent due, not to what was given up."""
        w = World()
        monthly(w, [1])
        w.tax["vat_lost"] = {"p1|l1": {"2026-02": "2026-02"}}
        for m in range(3, 13):
            w.pay(date(2026, m, 3), 1190.0, "Miete")
        p = w.returns()
        self.assertEqual([x["exact"]["81"] for x in p], [1000.0, 0.0] + [1000.0] * 10)
        self.assertEqual((p[1]["exact"]["50"], [x["by"] for x in p[1]["rows"]]), (1000.0, ["rent", "lost"]))
        self.assertEqual([x["rent"]["tenants"][0]["diff"] for x in p], [0.0, 1190.0] + [0.0] * 10)

    def test_exempt_rent_not_paid(self):
        """A tax-free rent given up lowers Kz 48 -- never Kz 50 (nothing was owed on it)."""
        w = World([lease(vat="exempt", units=[{"name": "Wohnung", "kind": "housing"}])])
        w.tax["vat_lost"] = {"p1|l1": {"2026-01": "2026-05"}}
        self.assertEqual((w.net(kz="48")[:5], w.net(kz="81")[:5], w.net(kz="50")[4]), ([1000.0] * 4 + [0.0], [0.0] * 5, 0.0))

    def test_from_ist_to_soll(self):
        """Soll from March on, Ist before (BFH V R 58/01): February's rent, paid in April, is taxed in April; March's, paid in
        February, in February; from March on each month its rent. Nothing twice, nothing left out."""
        w = World(since="2026-03")
        w.pay(date(2026, 1, 3), 1190.0, "Miete 01/2026")
        w.pay(date(2026, 2, 26), 1190.0, "Miete 03/2026")
        w.pay(date(2026, 4, 5), 1190.0, "Miete 02/2026")
        self.assertEqual(w.net()[:7], [1000.0, 1000.0, 0.0, 2000.0, 1000.0, 1000.0, 1000.0])
        self.assertEqual([bool(p["rent"]["tenants"]) for p in w.returns()[:4]], [False, False, True, True])
        # the old months are those of Ist to the cent (nothing filed changes), whatever the category's rate
        old = World(basis="ist"); old.txs = w.txs[:3]; old.n = 3
        self.assertEqual(w.net()[:1], old.net()[:1])
        # one payment for a month of each: the parts where they belong
        w = World(since="2026-03")
        w.pay(date(2026, 3, 3), 2380.0, "Miete Februar und März")
        self.assertEqual(w.net()[:5], [0.0, 0.0, 2000.0, 1000.0, 1000.0])

    def test_from_soll_to_ist(self):
        """Ist from March on: February's rent was taxed in February -- paid in April it is not taxed again; March's when paid."""
        w = World(basis="ist", since="2026-03")
        monthly(w, [1])
        w.pay(date(2026, 4, 5), 1190.0, "Miete 02/2026")
        w.pay(date(2026, 5, 2), 1190.0, "Miete 03/2026")
        self.assertEqual(w.net()[:7], [1000.0, 1000.0, 0.0, 0.0, 1000.0, 0.0, 0.0])

    def test_ist_unchanged(self):
        """Ist without a change: the leases are not asked -- by the payments, as ever."""
        w = World(basis="ist")
        monthly(w, [1, 2, 4])
        self.assertIsNone(w.returns() and w.book)
        self.assertNotIn("rent", w.returns()[0])
        self.assertEqual(w.net()[:4], [1000.0, 1000.0, 0.0, 1000.0])

    def test_rent_without_a_lease(self):
        """A tenant without a lease in Kontor: by the payment, as before -- counted, so that the page can say so."""
        w = World()
        monthly(w, [1, 2, 3])
        w.pay(date(2026, 2, 5), 238.0, "Miete Garage", iban="DE55", name="Paul Probe", cat="Vermietung\\Parkweg\\Garage")
        w.pay(date(2026, 2, 6), 595.0, "Beratung", iban="DE56", name="Kunde AG", cat="Honorar")        # (no rent: not a word)
        self.assertEqual(w.net()[:3], [1000.0, 1700.0, 1000.0])
        self.assertEqual([p["rent"]["by_payment"] for p in w.returns()[:3]], [0, 1, 0])

    def test_never_twice(self):
        """A rent paid from an account the lease does not name (by its amount or the tenant's name): named, not counted on top --
        unless you give the payment a VAT of its own."""
        w = World()
        monthly(w, [1])
        a = w.pay(date(2026, 2, 4), 1190.0, "Miete Februar", iban="DE66", name="Eva Fremd")
        b = w.pay(date(2026, 3, 4), 300.0, "Rest", iban="DE67", name="Muster Handel")
        self.assertEqual(w.net()[:4], [1000.0] * 4)
        p = w.returns()
        self.assertEqual([[(x["id"], x["tenant"]) for x in y["rent"]["fits"]] for y in p[:4]], [[], [(a, "Muster Handel GmbH")], [(b, "Muster Handel GmbH")], []])
        self.assertEqual([y["rent"]["tenants"][0]["diff"] for y in p[:3]], [0.0, 1190.0, 1190.0])
        w.tax["vat_of"] = {str(a): "out:19"}
        self.assertEqual(w.net()[:4], [1000.0, 2000.0, 1000.0, 1000.0])
        # the payer entered: February paid
        w.tax["vat_of"] = {}
        w.properties[0]["leases"][0]["payers"].append({"iban": "DE66", "name": ""})
        self.assertEqual((w.net()[:4], w.returns()[1]["rent"]["tenants"][0]["diff"]), ([1000.0] * 4, 0.0))

    def test_what_is_no_rent(self):
        """A deposit bears no VAT; a payment you marked yourself counts as you say; a cost paid to the tenant is a cost."""
        w = World()
        w.pay(date(2026, 1, 2), 3570.0, "Kaution", cat=DEPOSIT)
        monthly(w, [1, 2])
        w.pay(date(2026, 2, 10), -238.0, "Rechnung 7 Reparatur Tor", cat=REPAIR)
        x = w.pay(date(2026, 3, 9), -595.0, "Minderung Miete 01/2026")
        w.tax["vat_of"] = {str(x): "17"}
        self.assertEqual(w.net()[:4], [1000.0, 1000.0, 500.0, 1000.0])
        self.assertEqual(w.net(kz="66")[1], 38.0)
        self.assertEqual([p["rent"]["tenants"][0]["diff"] for p in w.returns()[:3]], [0.0, 0.0, 1190.0])
        w = World()                                                          # a deposit without a category: not known, not taxed
        w.pay(date(2026, 1, 2), 3570.0, "Mietkaution Laden", cat="")
        self.assertEqual((w.net()[:3], w.returns()[0]["uncategorized"]), ([1000.0] * 3, 1))

    def test_without_a_category(self):
        """A payment without a category pays the rent it is for; in advance it counts only with the month -- and stays named."""
        w = World()
        w.pay(date(2026, 1, 3), 1190.0, "Miete 01/2026", cat="")
        w.pay(date(2026, 1, 30), 1190.0, "Miete 02/2026", cat="")
        self.assertEqual(w.net()[:3], [1000.0] * 3)
        p = w.returns()
        self.assertEqual([(x["rent"]["tenants"][0]["diff"], x["uncategorized"]) for x in p[:3]], [(0.0, 1), (0.0, 0), (1190.0, 0)])

    def test_lease_that_cannot_be_used(self):
        """No payer, a rate without a number in the return, a lease that cannot be read: by the payments -- and named."""
        w = World([lease(iban=""), lease("l2", "Nordlicht KG", "DE88", vat_rate=16), dict(lease("l3", "Ohne Miete", "DE90"), rents=[]),
                   lease("l4", "Alt GmbH", "", end="2026-02")])
        monthly(w, [1, 2], iban="DE88", name="Nordlicht KG")
        self.assertEqual(w.net()[:4], [1000.0, 1000.0, 0.0, 0.0])
        self.assertEqual([[(x["lease"], x["why"]) for x in w.returns()[i]["rent"]["unused"]] for i in (0, 5)],
                         [[("l1", "payer"), ("l2", "rate"), ("l3", "error"), ("l4", "payer")], [("l1", "payer"), ("l2", "rate"), ("l3", "error")]])

    def test_category_says_otherwise(self):
        """The lease tax-free, its payments' category at 19 %: the lease holds -- and the page says so."""
        w = World([lease(vat="exempt")])
        monthly(w, [1], amount=1000.0)
        p = w.returns()[0]
        self.assertEqual((p["exact"]["81"], p["exact"]["48"]), (0.0, 1000.0))
        self.assertEqual([(x["lease"], x["rate"], x["category"]) for x in p["rent"]["clash"]], [("l1", "free", "19")])

    def test_where_the_months_begin(self):
        """Not before the area's first booking (what was due before it: not known), nor before its property came to the area."""
        w = World([lease(start="2019-05")]); w.txs.clear()
        w.pay(date(2026, 2, 20), 1190.0, "Miete 03/2026")
        w.pay(date(2026, 4, 3), 1190.0, "Miete 04/2026")
        self.assertEqual(w.net()[:5], [0.0, 2000.0, 0.0, 1000.0, 1000.0])
        p = w.returns()
        self.assertEqual((p[0]["state"], p[1]["rent"]["tenants"][0]["unknown"], p[1]["rent"]["owed"]), ("before", 1190.0, []))
        # bought in July 2026 with the tenant in it: from the transfer on
        w = World([lease(start="2019-05")])
        w.properties[0]["calcs"] = [{"id": "k1", "name": "Basis", "active": True, "inputs": {"transfer_date": "2026-07-01", "purchase_price": 1}}]
        monthly(w, range(7, 13))
        self.assertEqual(w.net(), [0.0] * 6 + [1000.0] * 6)
        # ... the transfer not known: from its first booking on, where that lies long after the lease began
        w.properties[0].pop("calcs"); w.txs[0][4]["cat"] = "Vermietung\\Nordhof\\Reparatur"
        self.assertEqual(w.net(), [0.0] * 6 + [1000.0] * 6)
        self.assertEqual([[(x["lease"], x["from"]) for x in p["rent"]["cut"]] for p in w.returns()], [[("l1", "2026-07")]] * 6 + [[]] * 6)      # (said, not hidden)
        w.properties[0]["depreciation"] = {"from": "2025-01"}                # (the transfer entered: from there on)
        self.assertEqual((w.net(), w.returns()[0]["rent"]["cut"]), ([1000.0] * 12, []))
        # a calculation dated after the tenant already paid here: no transfer to the area
        w = World([lease(start="2019-05")])
        w.properties[0]["calcs"] = [{"id": "k1", "name": "Basis", "active": True, "inputs": {"transfer_date": "2026-07-01", "purchase_price": 1}}]
        monthly(w, [1, 2, 3])
        self.assertEqual(w.net()[:7], [1000.0] * 7)
        w = World(); w.properties[0]["depreciation"] = {"sold": "2026-04"}
        self.assertEqual(w.net()[:6], [1000.0] * 4 + [0.0] * 2)

    def test_two_leases_of_one_payer(self):
        """One transfer for two leases: each month both rents, whichever they are."""
        w = World([lease(), lease("l2", net=100, utilities=0)])
        monthly(w, [1, 2, 3], amount=1309.0)
        self.assertEqual(w.net()[:4], [1100.0] * 4)
        self.assertEqual([[x["diff"] for x in p["rent"]["tenants"]] for p in w.returns()[:4]], [[0.0, 0.0]] * 3 + [[1190.0, 119.0]])
        # one it pays to the cent, or names: that one's, as on the tab Mieter -- though the other's is older
        store = [{"name": "Lager", "kind": "storage"}]
        for amount, text, want in ((119.0, "Miete", [1190.0, 0.0]), (238.0, "", [1190.0, 0.0]), (119.0, "Miete 01/2026", [1190.0, 0.0]), (100.0, "Lager", [1190.0, 19.0]), (100.0, "", [1090.0, 119.0])):
            w = World([lease(due_day=1), lease("l2", net=100, utilities=0, due_day=9, units=store)])
            w.pay(date(2026, 1, 12), amount, text)
            self.assertEqual([x["diff"] for x in w.returns(today=date(2026, 2, 12))[0]["rent"]["tenants"]], want, (amount, text))
        w = World([lease(due_day=1), lease("l2", net=100, utilities=0, due_day=20, units=store)])          # ... also in advance: February's of the one, not January's of the other
        w.pay(date(2026, 1, 5), 119.0, "Miete Lager 01/2026"); w.pay(date(2026, 1, 6), 119.0, "Miete")
        self.assertEqual([[x["diff"] for x in p["rent"]["tenants"]] for p in w.returns(today=date(2026, 2, 12))[:2]], [[1190.0, 0.0]] * 2)

    def test_a_month_begun_before_one_to_come(self):
        """One payer, the shop paid in arrears (January due on 20 February), the storage in advance (February due on the 5th): a payment
        in part of 20 January is for January, begun and open, not for February to come -- in the return and on the tab Mieter, in
        January as in February (the tab showed it paid until the month was over, then open again)."""
        ls = [lease(due_day=20, in_advance=False), lease("l2", net=100, utilities=0, due_day=5, units=[{"name": "Lager", "kind": "storage"}])]
        for today in (date(2026, 1, 28), date(2026, 2, 10), date(2026, 3, 2)):
            w = World(copy.deepcopy(ls))
            w.pay(date(2026, 1, 6), 119.0, "Miete Lager 01/2026"); w.pay(date(2026, 1, 20), 700.0, "Miete")
            refs = lambda t: tax.period_refs("%s %s" % (t.purpose, t.booking_text), t.booking_date)
            acc = leases.account_many([leases.normalized(z) for z in ls], [t for t in w.ledger().txs if t.amount > 0], "2026-01", key(today.year * 12 + today.month - 1), today, vat.holidays, refs)
            self.assertEqual([[m["paid"] for m in a["months"]][:2] for a in acc], [[700.0, 0.0][:len(acc[0]["months"])], [119.0, 0.0][:len(acc[0]["months"])]], today)
            if today.month > 1:
                self.assertEqual([x["diff"] for x in w.returns(today=today)[0]["rent"]["tenants"]], [490.0, 0.0], today)

    def test_a_month_named_of_the_other_lease(self):
        """One tenant, two properties: "Miete Januar" of 1,190.00 at the end of January, booked to the shop whose January is paid -- its
        February in advance, not a part of the other's January still open; a sum that is no rent of the shop's: the month it names."""
        for amount, want in ((1190.0, [0.0, 119.0]), (100.0, [0.0, 19.0])):
            w = World([lease(due_day=15), lease("l2", net=100, utilities=0, due_day=9)])
            w.properties = [dict(w.properties[0], leases=[w.properties[0]["leases"][0]]), dict(w.properties[0], id="p2", name="Nordhof", category="Vermietung / Nordhof", leases=[w.properties[0]["leases"][1]])]
            w.pay(date(2026, 1, 2), -11.9, cat="Vermietung\\Nordhof\\Reparatur", iban="DE99", name="Handwerk")
            w.pay(date(2026, 1, 3), 1190.0, "Miete Januar"); w.pay(date(2026, 1, 28), amount, "Miete Januar")
            self.assertEqual([x["diff"] for x in w.returns(today=date(2026, 2, 12))[0]["rent"]["tenants"]], want, amount)

    def test_quarters_and_the_year(self):
        """A quarter is its three months, the year its periods -- with everything that may happen in it."""
        def world(**kw):
            w = World([lease(start="2025-01"), lease("l2", "Nordlicht KG", "DE88", net=333.33, utilities=11.11, start="2025-06")], **kw); w.txs.clear()
            monthly(w, [1, 2, 4, 5, 7, 8, 9, 11, 12], year=2025); monthly(w, [2, 3, 5, 6, 8, 12], amount=1200.0)
            monthly(w, range(6, 13), year=2025, amount=400.0, iban="DE88", name="Nordlicht KG", named=False)
            w.pay(date(2026, 5, 9), -77.77, "zuviel", iban="DE88", name="Nordlicht KG")
            w.statement(date(2026, 4, 2), 123.45, prepaid=2380.0, period="2025-01")
            w.tax["vat_lost"] = {"p1|l1": {"2025-03": "2026-02", "2026-01": "2026-06"}}
            return w
        for year in (2025, 2026):
            m, q = world().returns(year=year), world(mode="quarterly").returns(year=year)
            for i in range(4):
                for kz in ("81", "50"):
                    self.assertAlmostEqual(q[i]["exact"][kz], sum(p["exact"][kz] for p in m[3 * i:3 * i + 3]), 2)
                self.assertEqual(sorted(str(x) for p in m[3 * i:3 * i + 3] for x in p["rows"]), sorted(str(x) for x in q[i]["rows"]))

    def test_proposed_as_uncollectible(self):
        """What is overdue is offered to be given up, never given up by itself: proposed once it is 90 days late or the lease has
        ended; a period filed offers nothing -- and what changes a period filed is said, not done."""
        w = World([lease(end="2026-09")])
        monthly(w, [1, 2, 4, 5, 6, 7, 9])
        p = w.returns(today=date(2026, 9, 20))
        owed = [[(x["key"], x["open"], x["at"], x["proposed"]) for x in y["rent"]["owed"]] for y in p]
        self.assertEqual(owed[2], [("2026-03", 1190.0, "2026-03", False)])
        self.assertEqual(owed[4:6], [[("2026-03", 1190.0, "2026-05", False)], [("2026-03", 1190.0, "2026-06", True)]])       # (89 days late, then more)
        self.assertEqual(owed[8], [("2026-03", 1190.0, "2026-09", True), ("2026-08", 1190.0, "2026-09", False)])
        self.assertEqual((owed[1], owed[9]), ([], []))
        self.assertEqual([x["exact"]["50"] for x in p], [0.0] * 12)
        self.assertEqual([x["proposed"] for x in w.returns(today=date(2026, 11, 20))[10]["rent"]["owed"]], [True, True])      # (the lease ended)
        mar = p[2]
        filed = {"2026-03": {"at": "2026-04-09", "kz": dict(mar["kz"])}}
        got = w.returns(today=date(2026, 9, 20), filed=filed)[2]
        self.assertEqual((got["state"], got["rent"]["owed"]), ("filed", []))
        w.tax["vat_lost"] = {"p1|l1": {"2026-03": "2026-03"}}
        got = w.returns(today=date(2026, 9, 20), filed=filed)[2]
        self.assertEqual((got["state"], got["changed"], got["filed"]["81"]), ("changed", ["81", "50", "83"], 1000))

    def test_interest_and_costs_of_a_reminder_are_no_sale(self):
        """March asked for with 5.20 of interest and 3.50 of costs, paid in April to the cent: damages, no consideration (UStAE 1.3) --
        by the leases as by the payments the sales are the rent alone, and the 8.70 are named where they came in."""
        for basis, want in (("soll", [1000.0] * 5), ("ist", [1000.0, 1000.0, 0.0, 2000.0, 1000.0])):
            for how in ("one", "apart", "bare", "void", "yours"):
                w = World(basis=basis)
                monthly(w, [1, 2, 4, 5])
                total = w.reminder(date(2026, 3, 20), "2026-03", 1190.0, 5.2, 3.5, **({"void": "2026-03-21"} if how == "void" else {}))
                self.assertEqual(total, 1198.7)
                if how == "apart":
                    w.pay(date(2026, 4, 9), 1190.0, "Miete 03/2026")
                n = w.pay(date(2026, 4, 10), 8.7 if how == "apart" else total, "Verzugszinsen und Mahnkosten" if how == "apart" else "Miete 03/2026",
                          cat="" if how == "bare" else RENT)
                if how == "yours":
                    w.tax["vat_of"] = {str(n): "out:19"}
                p = w.returns(today=date(2026, 6, 20))[:5]
                named = [] if how in ("void", "yours") else [{"id": n, "date": "2026-04-10", "name": "Muster Handel GmbH", "amount": 8.7}]
                self.assertEqual([x["beside"] for x in p], [[], [], [], named, []], (basis, how))
                got = [x["exact"]["81"] for x in p]
                if how == "bare" and basis == "ist":
                    self.assertEqual((got[3], p[3]["uncategorized"]), (1000.0, 1))        # (nothing without a category is a sale by payment)
                elif how in ("void", "yours"):                                             # (all of it a sale: 8.70 more, 7.31 net)
                    self.assertAlmostEqual(sum(got) - sum(want), 7.31, places=2, msg=(basis, how))
                else:
                    self.assertEqual(got, want, (basis, how))
        # two letters that asked for the same sum: each payment answers the one whose month it names
        w = World(basis="ist")
        monthly(w, [1, 2])
        total = [w.reminder(date(2026, m, 20), "2026-0%d" % m, 1190.0, i, c) for m, i, c in ((3, 8.7, 0), (4, 5.2, 3.5))]
        w.pay(date(2026, 4, 27), 1190.0, "Miete 03/2026")
        a = w.pay(date(2026, 4, 28), 8.7, "Verzugszinsen 03/2026")
        b = w.pay(date(2026, 5, 5), total[1], "Miete 04/2026 Mahnung vom 20.04.2026")
        p = w.returns(today=date(2026, 6, 20))[:5]
        self.assertEqual(([x["exact"]["81"] for x in p], [[y["id"] for y in x["beside"]] for x in p]), ([1000.0, 1000.0, 0.0, 1000.0, 1000.0], [[], [], [], [a], [b]]))

    def test_only_up_to_today(self):
        """No rent of months to come (the return of a month not begun is empty), this month's as it will be."""
        w = World()
        monthly(w, [1, 2, 3])
        self.assertEqual(w.net(today=date(2026, 3, 5)), [1000.0] * 3 + [0.0] * 9)


def key(k):
    return "%04d-%02d" % (k // 12, k % 12 + 1)


def share(gross, percent):
    """The net amount in a gross one, in cents -- reckoned here with fractions of its own."""
    from fractions import Fraction
    n = Fraction(abs(gross) * 100, 100 + percent)
    return (int(n + Fraction(1, 2))) * (1 if gross >= 0 else -1)


class RandomWorlds(unittest.TestCase):
    """Random leases, payments, statements, corrections -- each figure reckoned a second way."""
    maxDiff = None
    PERCENT = {"81": 19, "86": 7, "48": 0}

    def _leases(self, rnd, plain=False):
        out = []
        for i in range(rnd.randrange(1, 5)):
            start = 2025 * 12 + rnd.randrange(0, 20)
            rate = rnd.choice([19, 19, 19, 7, None])
            rents = [{"from": key(start), "net": round(rnd.uniform(50, 4000), 2), "utilities": rnd.choice([0, round(rnd.uniform(5, 500), 2)]),
                      "heating": rnd.choice([0, 0, round(rnd.uniform(5, 300), 2)]), "reason": "start"}]
            if rnd.random() < 0.4:
                rents.append(dict(rents[0], **{"from": key(start + rnd.randrange(1, 14)), "net": round(rnd.uniform(50, 4000), 2), "reason": "agreement"}))
            out.append({"id": "l%d" % i, "tenant": "Mieter %s GmbH" % "ABCDE"[i], "start": key(start), "end": key(start + rnd.randrange(0, 20)) if rnd.random() < 0.3 else "",
                        "units": [{"name": "E%d" % i, "kind": "commercial", "area_sqm": 50}], "rents": rents, "vat": "taxable" if rate else "exempt",
                        "vat_rate": rate or 19, "due_day": rnd.randrange(1, 29), "due_workday": rnd.random() < 0.5,
                        "in_advance": plain or rnd.random() < 0.8, "payers": [{"iban": "DE7%d" % i, "name": ""}]})
        return out

    def _world(self, rnd, lzs, **kw):
        w = World(lzs, **kw)
        w.txs[0] = (w.txs[0][0], "kk", date(2024, 12, 1)) + w.txs[0][3:]             # (the area's first booking before every lease)
        if len(lzs) > 1 and rnd.random() < 0.4:                                       # the leases of two properties
            w.properties = [dict(w.properties[0], leases=lzs[::2]),
                            {"id": "p2", "name": "Nordhof", "area": "m", "category": "Vermietung / Nordhof", "leases": lzs[1::2]}]
        w.pay(date(2024, 12, 2), -11.9, cat="Vermietung\\Nordhof\\Reparatur", iban="DE99", name="Handwerk")      # (both in the area since then)
        w.home = {lz["id"]: im["id"] for im in w.properties for lz in im["leases"]}
        w.cat = {lz["id"]: "Vermietung\\%s\\Miete %s" % (im["name"], {19: "gewerblich", 7: "kurz"}[lz["vat_rate"]] if lz["vat"] == "taxable" else "Wohnung")
                 for im in w.properties for lz in im["leases"]}
        w.tax["vat_rates"] = {p.replace("\\", " / "): {"gewerblich": "out:19", "kurz": "out:7", "Wohnung": "out:free"}[p.split()[-1]] for p in w.cat.values()}
        return w

    @staticmethod
    def _terms(lz, k):
        """(gross, net) of month k in cents, as the lease says."""
        r = leases.rent_in(leases.normalized(lz), key(k))
        return (round(r["gross"] * 100), round(r["total_net"] * 100)) if r else None

    def _months(self, lz, now):
        a = int(lz["start"][:4]) * 12 + int(lz["start"][5:]) - 1
        b = int(lz["end"][:4]) * 12 + int(lz["end"][5:]) - 1 if lz["end"] else now + 12
        return range(a, b + 1)

    def _all(self, w, today, leases_too=True):
        """month -> {number: exact base} over all years, each year asked once (monthly), the quarters checked against it."""
        out = {}
        mode = w.tax["vat"]["m"]["mode"]
        for year in range(2024, 2029):
            w.tax["vat"]["m"]["mode"] = "monthly"
            m = w.returns(year=year, today=today, leases_too=leases_too)
            w.tax["vat"]["m"]["mode"] = "quarterly"
            q = w.returns(year=year, today=today, leases_too=leases_too)
            for i, p in enumerate(m):
                out[year * 12 + i] = p
            for i, p in enumerate(q):
                for kz in ("81", "86", "48", "50"):
                    self.assertAlmostEqual(p["exact"][kz], sum(x["exact"][kz] for x in m[3 * i:3 * i + 3]), 2, (p["key"], kz))
                self.assertEqual(len(p["rows"]), sum(len(x["rows"]) for x in m[3 * i:3 * i + 3]))
                if leases_too:
                    for name in ("due", "paid", "diff"):
                        self.assertAlmostEqual(sum(t[name] for t in p["rent"]["tenants"]), sum(t[name] for x in m[3 * i:3 * i + 3] for t in x["rent"]["tenants"]), 2)
        w.tax["vat"]["m"]["mode"] = mode
        return out

    def test_random_rents_agreed(self):
        """Every month's payments known (each names its month): early, on time, in parts, late, never, returned -- some given up as
        uncollectible, some areas changing between Ist and Soll. For each claim the tax due by the end of each month is reckoned
        here from the law's words alone; the return must hold what it grew by, to the cent. And with everyone paying in time what
        was agreed is what was paid."""
        for seed in F.fuzz_seeds("Umsatzsteuer aus den Mietverträgen"):
            rnd = random.Random(seed)
            lzs = self._leases(rnd)
            kw = {}
            if rnd.random() < 0.35:
                kw = {"basis": rnd.choice(["soll", "ist"]), "since": key(2025 * 12 + rnd.randrange(0, 26))}
            today = date(2025, 1, 1) + timedelta(days=rnd.randrange(60, 900))
            now = today.year * 12 + today.month - 1
            w = self._world(rnd, lzs, **kw)
            soll = lambda k: (kw.get("basis", "soll") == "soll") == (not kw or key(k) >= kw["since"])
            came = {}                                                    # (lease, month) -> [(month received, cents)]
            for lz in lzs:
                iban, lost, plan = lz["payers"][0]["iban"], {}, []
                for k in self._months(lz, now + 1):
                    gross, _ = self._terms(lz, k)
                    first = date(k // 12, k % 12 + 1, 1)
                    how = rnd.choice(["time", "time", "time", "early", "parts", "late", "never", "back", "part"])
                    cut = rnd.randrange(1, gross) if gross > 1 else gross
                    days = {"time": [(rnd.randrange(0, 28), gross)], "early": [(-rnd.randrange(1, 60), gross)], "late": [(rnd.randrange(31, 200), gross)],
                            "parts": sorted([(rnd.randrange(-40, 28), cut), (rnd.randrange(0, 120), gross - cut)]), "never": [], "part": [(rnd.randrange(-20, 90), cut)],
                            "back": [(rnd.randrange(-20, 28), gross)]}[how]
                    for d, x in days:
                        day = first + timedelta(days=d)
                        if x > 0 and day < today:
                            plan.append([day, x, k, how == "back"])
                    if rnd.random() < 0.2:
                        lost[key(k)] = key(min(now, k + rnd.randrange(0, 12)))
                plan.sort(key=lambda p: p[0])
                for i, (day, x, k, back) in enumerate(plan):
                    w.pay(day, x / 100, "Miete %s/%s" % (key(k)[5:], key(k)[:4]), cat=w.cat[lz["id"]], iban=iban, name=lz["tenant"])
                    came.setdefault((lz["id"], k), []).append((day.year * 12 + day.month - 1, x, w.n))
                    gone = day + timedelta(days=rnd.randrange(1, 6))
                    others = [p for j, p in enumerate(plan) if j != i and day <= p[0] <= gone]
                    if back and gone < today and not others:             # the debit returned: owed again
                        w.pay(gone, -x / 100, rnd.choice(["Rücklastschrift", "Lastschrift zurück", "Retoure mangels Deckung"]), cat=w.cat[lz["id"]], iban=iban, name=lz["tenant"])
                        came[(lz["id"], k)].append((gone.year * 12 + gone.month - 1, -x, w.n))
                lost = {m: v for m, v in lost.items() if v >= m}
                if lost:
                    w.tax.setdefault("vat_lost", {})["%s|%s" % (w.home[lz["id"]], lz["id"])] = lost
            with self.subTest(seed=seed), F.case(seed):
                got = self._all(w, today)
                want = {}
                for lz in lzs:
                    kz = {19: "81", 7: "86"}[lz["vat_rate"]] if lz["vat"] == "taxable" else "48"
                    pc = self.PERCENT[kz]
                    lost = (w.tax.get("vat_lost") or {}).get("%s|%s" % (w.home[lz["id"]], lz["id"]), {})
                    for k in self._months(lz, now + 1):
                        gross, net = self._terms(lz, k)
                        parts = came.get((lz["id"], k), [])
                        up_to = lambda t: sum(x for m, x, _ in parts if m <= t)
                        net_in = lambda x: net if x == gross else share(x, pc)
                        w_ = int(lost[key(k)][:4]) * 12 + int(lost[key(k)][5:]) - 1 if key(k) in lost else None

                        def by(t):
                            if not soll(k):
                                return sum(share(x, pc) for m, x, _ in parts if m <= t)     # (each payment by itself)
                            if k > now or t < k:
                                return net_in(up_to(t))
                            return net_in(up_to(t)) if w_ is not None and t >= w_ else net
                        for t in range(2024 * 12, now + 1):
                            d = by(t) - by(t - 1)
                            if d:
                                want[t, kz] = want.get((t, kz), 0) + d
                        if w_ is not None and w_ <= now and k <= now and soll(k) and kz != "48":
                            d = net_in(up_to(w_)) - net
                            want[w_, "50"] = want.get((w_, "50"), 0) - d
                for t, p in got.items():
                    for kz in ("81", "86", "48", "50"):
                        self.assertAlmostEqual(p["exact"][kz], want.get((t, kz), 0) / 100, 2, "%s Kz %s" % (p["key"], kz))
                        self.assertAlmostEqual(p["exact"][kz], sum(x["net"] for x in p["rows"] if (x["kz"] if kz != "50" else x.get("also")) == kz) * (-1 if kz == "50" else 1), 2)
                    for x in p["rows"]:
                        if x["kz"] != "66":
                            self.assertAlmostEqual(x["amount"], x["net"] + x["vat"], 2)
                    # a tenant's months: what was agreed, what came for them, the difference
                    for x in p["rent"]["tenants"]:
                        lz = next(z for z in lzs if z["id"] == x["lease"])
                        gross, paid = self._terms(lz, t)[0], sum(a for _, a, _ in came.get((lz["id"], t), []))
                        self.assertEqual((round(x["due"] * 100), round(x["paid"] * 100), round(x["diff"] * 100)), (gross, paid, gross - paid), (p["key"], x["tenant"]))
                    self.assertEqual({x["lease"] for x in p["rent"]["tenants"]}, {z["id"] for z in lzs if t <= now and soll(t) and self._terms(z, t)})
                    self.assertEqual((p["rent"]["fits"], p["rent"]["by_payment"], p["rent"]["unused"], p["rent"]["clash"]), ([], 0, [], []))
                # everyone pays each month's rent within it: what was agreed is what was paid
                w = self._world(random.Random(seed), lzs)
                for lz in lzs:
                    for k in self._months(lz, now):
                        day = date(k // 12, k % 12 + 1, rnd.randrange(1, 29))
                        if k <= now:
                            w.pay(day, self._terms(lz, k)[0] / 100, rnd.choice(["Miete %s/%s" % (key(k)[5:], key(k)[:4]), "Miete"]), cat=w.cat[lz["id"]],
                                  iban=lz["payers"][0]["iban"], name=lz["tenant"])
                end = date(now // 12, now % 12 + 1, 28)
                a, b = self._all(w, end), self._all(w, end, leases_too=False)
                self.assertEqual([p["exact"] for p in a.values()], [p["exact"] for p in b.values()])
                self.assertEqual({t["diff"] for p in a.values() for t in p["rent"]["tenants"]} - {0.0}, set())

    TEXTS = ["Miete {m}/{y}", "Miete", "MIETE/NK {name} {y}", "Miete + NK", "", "Pacht {name}", "Abschlag {m}-{y}", "Grundmiete und Betriebskostenvorauszahlung {name}",
             "Rechnung {y}-{m}", "Abrechnung {m}/{y}"]
    ALWAYS = TEXTS + ["Miete Januar", "Dauerauftrag Laden, Vertrag 11/2025", "Dauerauftrag seit 11/2023"]      # (a standing order's: the same each time)

    def two_leases(self, terms, pays, today):
        """Two leases of one payer, payments that name none: (the months as the tab Mieter shows them, as the VAT return reads them), in cents paid."""
        rooms = [{"name": "Lager", "kind": "storage"}]
        ls = [lease("l%d" % i, net=net, utilities=0, due_day=due, in_advance=ahead, **({"units": rooms} if i else {})) for i, (net, due, ahead) in enumerate(terms)]
        w = World(copy.deepcopy(ls))
        for d, a in pays:
            w.pay(d, a, "Miete")
        refs = lambda t: tax.period_refs("%s %s" % (t.purpose, t.booking_text), t.booking_date)
        now = today.year * 12 + today.month - 1
        acc = leases.account_many([leases.normalized(x) for x in ls], [t for t in w.ledger().txs if t.amount > 0], "2026-01", key(now), today, vat.holidays, refs)
        w.returns(today=today)
        return [{m["month"]: round(m["paid"] * 100) for m in a["months"]} for a in acc], [{c.key: c.paid for c in w.book.claims[i] if c.m <= now} for i in range(len(ls))]

    def test_two_leases_of_one_payer_are_paid_month_by_month(self):
        """Paid at the end of January for February, one of the two due only in March: February of both, not February and March of
        the other (a rest is paid before a month to come). A rest left open in February, then a full payment in March: nothing of April is
        paid while March is open."""
        for terms, pays, today, want in (
                (((500, 27, False), (500, 1, True)), [(date(2026, 1, 4), 1190.0), (date(2026, 1, 30), 1190.0)], date(2026, 3, 10), [[59500, 59500, 0], [59500, 59500, 0]]),
                (((800, 3, False), (500, 1, True)), [(date(2026, 1, 5), 952.0), (date(2026, 1, 5), 585.0), (date(2026, 1, 30), 952.0), (date(2026, 1, 30), 595.0)], date(2026, 3, 7), [[95200, 95200, 0], [59500, 58500, 0]]),          # (each month's rent of the one paid to the cent: what is short stays the other's)
                (((500, 3, True), (500, 15, True)), [(date(2026, 1, 2), 1190.0), (date(2026, 2, 8), 1161.0), (date(2026, 3, 4), 1190.0)], date(2026, 3, 20), [[59500, 59500, 59500], [59500, 59500, 56600]]),
                (((500, 3, True), (500, 15, True)), [(date(2026, 1, 2), 1190.0), (date(2026, 2, 8), 1161.0), (date(2026, 3, 4), 1190.0)], date(2026, 4, 2), [[59500, 59500, 59500, 0], [59500, 59500, 56600, 0]]),
                # what is left once a rest is paid comes by chance to the other's rent: first due, first paid all the same
                (((800, 28, False), (100, 27, True)), [(date(2026, 1, 7), 1052.0), (date(2026, 1, 30), 1021.0), (date(2026, 2, 28), 1021.0)], date(2026, 3, 2), [[95200, 95200, 83300], [11900, 11900, 11900]]),
                # just one's next rent, the other short of a little: that one's, and what is short stays where it was
                (((500, 1, True), (700, 1, True)), [(date(2026, 1, 2), 585.0), (date(2026, 1, 2), 833.0), (date(2026, 1, 28), 833.0), (date(2026, 1, 28), 595.0)], date(2026, 2, 20), [[59500, 58500], [83300, 83300]]),
                (((800, 3, True), (250, 1, True)), [(date(2026, 1, 6), 1239.5), (date(2026, 1, 30), 952.0), (date(2026, 1, 30), 297.5)], date(2026, 2, 16), [[95200, 94200], [29750, 29750]])):
            tab, ret = self.two_leases(terms, pays, today)
            self.assertEqual(([list(x.values()) for x in tab], ret), (want, tab), (terms, today))

    def test_random_two_leases_agree(self):
        """Two leases of one payer (due early, late, in advance or after the month), paid together or each by itself, at the end of the month
        before or in it, a little short or over: the tab Mieter and the VAT return read the very same months as paid."""
        for seed in F.fuzz_seeds("Zwei Mietverträge: Reiter wie Umsatzsteuer"):
            rnd = random.Random("two leases %d" % seed)
            terms = [(rnd.choice(nets), rnd.choice([1, 3, 15, 27, 28]), rnd.random() < 0.7) for nets in ([800, 500], [100, 500, 250])]
            gross = [round(n * 1.19, 2) for n, _d, _a in terms]
            pays = []
            for m in range(1, rnd.randint(3, 6)):
                d = date(2026, m, 1) + timedelta(days=-rnd.randint(1, 3) if m > 1 and rnd.random() < 0.5 else rnd.randint(0, 9))
                short = rnd.choice([0, 0, 0, 0, 10, 19, 50, -10, -19])
                pays += [(d, gross[0]), (d, round(gross[1] - max(short, 0), 2))] if rnd.random() < 0.35 else [(d, round(sum(gross) - short, 2))]
            today = date(2026, rnd.randint(2, 6), rnd.randint(1, 28))
            pays = [p for p in sorted(pays, key=lambda p: p[0]) if p[0] <= today]
            tab, ret = self.two_leases(terms, pays, today)
            self.assertEqual(ret, tab, "seed %d: %s, %s, today %s" % (seed, terms, [(str(d), v) for d, v in pays], today))

    def test_random_rents_any_text(self):
        """Tenants who in the end paid exactly what they owe -- in time, late, in advance, in parts, twice and given back, a debit returned
        and paid again, statements paid with the rent or alone, credits kept or paid out, a new lease following the old, a second
        property with the same tenant, bills of another kind -- under whatever text. Reckoned here from what happened alone, without
        asking the book: the months add up to what was agreed, nothing stays open, nothing is left over -- and the return of a month
        filed on the 10th of the next is what it stays."""
        for seed in F.fuzz_seeds("Umsatzsteuer aus den Mietverträgen, beliebige Texte"):
            rnd = random.Random("Texte %s" % seed)
            w, want, start = World([]), {}, 2026 * 12
            w.properties = [{"id": "p%d" % i, "name": n, "area": "m", "category": "Vermietung / %s" % n, "leases": []} for i, n in ((1, "Parkweg"), (2, "Nordhof"))]
            w.txs[0] = (1, "kk", date(2025, 12, 1)) + w.txs[0][3:]
            w.tax["vat_rates"] = {"Honorar": "out:19"}
            put = lambda into, k, x: into.__setitem__(k, into.get(k, 0) + x)
            steady, last = True, date(2027, 2, 27)                       # (steady: each month's return stays as filed)
            for n in range(rnd.randrange(1, 4)):
                net, util = round(rnd.uniform(300, 4000), 2), rnd.choice([0, 50.0, round(rnd.uniform(20, 400), 2)])
                iban, im = "DE7%d" % n, rnd.choice([i for i in (0, 1) if not w.properties[i].get("depreciation")])
                lz = lease("l%d" % n, "Mieter %s GmbH" % "ABC"[n], iban, net=net, utilities=util, due_day=rnd.randrange(1, 11))
                cat = "Vermietung\\%s\\Miete" % w.properties[im]["name"]
                w.properties[im]["leases"].append(lz)
                gross, base = self._terms(lz, start)
                follows = rnd.randrange(3, 10) if rnd.random() < 0.25 else 0
                if follows:                                              # the same rent, a new lease from that month on
                    lz["end"] = key(start + follows - 1)
                    w.properties[im]["leases"].append(dict(copy.deepcopy(lz), id="n%d" % n, start=key(start + follows), end="", rents=[dict(lz["rents"][0], **{"from": key(start + follows)})]))
                both = 0
                if not follows and rnd.random() < 0.25:                  # the same tenant in the other property, bought later
                    both, o = rnd.randrange(4, 10), w.properties[1 - im]
                    z = lease("z%d" % n, lz["tenant"], iban, net=round(net / 3, 2), utilities=0, start="2019-05", due_day=lz["due_day"])
                    o["leases"].append(z)
                    o.setdefault("depreciation", {"from": key(start + both)})
                    both = int(o["depreciation"]["from"][5:]) - 1
                    if any(x["start"] != "2019-05" for x in o["leases"]):
                        o["leases"].remove(z); o.pop("depreciation"); both = 0      # (its other tenants were there before)
                    else:
                        g2, b2 = self._terms(z, start + both)
                        for k in range(start + both, start + 14):
                            put(want, k, b2)
                            w.pay(date(k // 12, k % 12 + 1, rnd.randrange(1, 27)), g2 / 100, rnd.choice(["Miete %s" % o["name"], "Miete"]), cat="Vermietung\\%s\\Miete" % o["name"],
                                  iban=iban, name=lz["tenant"])
                texts, ahead = [rnd.choice(self.ALWAYS)] if rnd.random() < 0.5 else self.TEXTS, rnd.random() < 0.2
                pay = lambda day, x, text: w.pay(day, x / 100, text, cat=cat, iban=iban, name=lz["tenant"]) if x else None
                say = lambda k: rnd.choice(texts).format(m=key(k)[5:], y=key(k)[:4], name=C.MONATE_DE[k % 12])
                special = None if both else rnd.choice([None, None, "late", "parts", "twice", "back", "statement", "statement", "credit", "credit", "unknown", "bill", "less", "raised", "raised"])
                at, old, due, back = start + rnd.randrange(3, 10), base, 0, 0
                if special == "raised" and (follows or ahead):
                    special = None
                elif special == "raised":                                # another rent agreed in month "at", from up to three months before on
                    frm = at - rnd.randrange(1, min(4, at - start))
                    lz["rents"].append(dict(lz["rents"][0], **{"from": key(frm), "net": round(net * rnd.choice([1.05, 1.2, 0.9]), 2), "agreed": key(at), "reason": "agreement"}))
                    (g_new, b_new), due = self._terms(lz, at), at - frm
                for k in range(start, start + 14):
                    if special == "raised" and k == at:
                        back, gross, base = due * (g_new - gross), g_new, b_new
                    put(want, k, base)
                    d = date(k // 12, k % 12 + 1, rnd.randrange(1, 12))
                    if ahead and k > start:
                        put(want, k, -base); put(want, k - 1, base)      # (received the month before)
                        d = date((k - 1) // 12, (k - 1) % 12 + 1, rnd.randrange(25, 29))
                    named = "Miete %s/%s" % (key(k)[5:], key(k)[:4])
                    if k != at or special in (None, "bill", "unknown"):
                        pay(d, gross, say(k))
                    elif special == "raised":
                        if back > 0:                                     # more: paid with the rent, or after it
                            put(want, k, due * (base - old))
                            if rnd.random() < 0.5:
                                pay(d, gross + back, rnd.choice(["Miete und Nachzahlung", "Miete", named]))
                            else:
                                pay(d, gross, say(k)); pay(d + timedelta(days=3), back, rnd.choice(["Nachzahlung", "Nachzahlung Mieterhöhung", "Differenz"]))
                        else:                                            # less: paid back, or kept from this rent
                            put(want, k, -share(-back, 19))
                            if rnd.random() < 0.5 and gross + back > 0:
                                pay(d, gross + back, rnd.choice(["Miete", named]))
                            else:
                                pay(d, gross, say(k)); pay(d + timedelta(days=3), back, rnd.choice(["Guthaben", "Mietminderung", "Erstattung wegen Mietminderung"]))
                    elif special == "less":                              # less rent for a while, money given back
                        pay(d, gross, say(k)); pay(d + timedelta(days=5), -(gross // 3), rnd.choice(["Mietminderung", "Erstattung wegen Wasserschaden", "Kulanz"]))
                        put(want, w.txs[-1][2].year * 12 + w.txs[-1][2].month - 1, -share(gross // 3, 19))
                    elif special == "late":                              # with the next, or on its own, naming nothing or the month
                        pay(min(last, d + timedelta(days=rnd.randrange(5, 25))), gross, rnd.choice(["Nachzahlung", "Nachforderung laut Mahnung", "Miete", named]))
                        steady = steady and not ahead
                        if ahead:
                            put(want, k, base); put(want, k - 1, -base)
                            w.txs[-1] = w.txs[-1][:2] + (max(w.txs[-1][2], date(k // 12, k % 12 + 1, 1)),) + w.txs[-1][3:]
                    elif special == "parts":
                        a = rnd.randrange(1, gross)
                        pay(d, a, named); pay(d + timedelta(days=rnd.randrange(0, 3)), gross - a, rnd.choice(["Rest", "Nachzahlung Rest", named]))
                    elif special == "twice":
                        pay(d, gross, say(k)); pay(d, gross, rnd.choice(["Miete", named])); pay(d + timedelta(days=2), -gross, rnd.choice(["Erstattung", "Doppelzahlung zurück", "zuviel gezahlt", "Überweisung"]))
                    elif special == "back":
                        pay(d, gross, named)
                        w.pay(d + timedelta(days=1), -(gross + rnd.choice([0, 300])) / 100, rnd.choice(["Rücklastschrift", "Rückbelastung " + named]), cat=rnd.choice([cat, ""]),
                              **rnd.choice([dict(iban=iban, name=lz["tenant"]), dict(iban="", name="Sparkasse Musterstadt")]))
                        pay(d + timedelta(days=2), gross, rnd.choice(["Miete", named]))
                    elif special in ("statement", "credit"):
                        x = rnd.randrange(100, 2 * gross if special == "credit" else 90000)
                        if x in (gross, base):
                            x += 1
                        made = date((k - 1) // 12, (k - 1) % 12 + 1, 12)
                        mine = "p%d" % (im + 1)
                        w.statement(made, (x if special == "statement" else -x) / 100, prepaid=1e6, period="2026-01", lid="n%d" % n if follows and k - 1 - start >= follows else "l%d" % n)
                        w.statements[-1]["property"] = mine
                        if special == "statement":
                            put(want, k - 1, share(x, 19))
                            if rnd.random() < 0.5:                       # one transfer for both
                                pay(d, gross + x, rnd.choice([named + " + NK-Nachzahlung", "Miete und Nebenkosten-Nachzahlung", named, "Miete"]))
                            else:
                                pay(d, gross, say(k)); pay(d + timedelta(days=1), x, rnd.choice(["Nachzahlung Nebenkostenabrechnung", "Nebenkosten 01/2025 bis 12/2025", "NK-Abrechnung Nachzahlung"]))
                        elif rnd.random() < 0.5 or ahead or x > gross:   # paid out
                            pay(d, gross, say(k))
                            pay(d + timedelta(days=1), -x, rnd.choice(["Guthaben Nebenkostenabrechnung", "Guthaben NK", "Auszahlung Abrechnung"]))
                            put(want, (d + timedelta(days=1)).year * 12 + (d + timedelta(days=1)).month - 1, share(-x, 19))
                        else:                                            # kept from the rent
                            pay(d, gross - x, rnd.choice(["Miete", named, "Miete abzüglich Guthaben"]))
                            put(want, k, share(-x, 19))
                if special == "unknown":                                 # a statement Kontor does not know
                    x, d = rnd.randrange(100, 90000), date(at // 12, at % 12 + 1, 14)
                    pay(d, x, "Nachzahlung Nebenkostenabrechnung 2025"); put(want, at, share(x, 19))
                elif special == "bill":                                  # something else the tenant pays you for
                    w.pay(date(at // 12, at % 12 + 1, 14), gross / 100, "Rechnung 77 Montage", cat="Honorar", iban=iban, name=lz["tenant"])
                    put(want, at, share(gross, 19))
            with self.subTest(seed=seed), F.case(seed):
                view = lambda today: {p["key"]: p for y in (2025, 2026, 2027) for p in w.returns(year=y, today=today)}
                got = view(last)
                say = lambda: [(t[2].isoformat(), t[3], t[4]["purpose"], t[4]["iban"]) for t in sorted(w.txs, key=lambda t: t[2])]
                for k in range(start - 1, start + 14):
                    self.assertAlmostEqual(got[key(k)]["exact"]["81"], want.get(k, 0) / 100, 1, (key(k), want, say()))
                self.assertEqual([(t["lease"], p["key"], t["diff"]) for p in got.values() for t in p["rent"]["tenants"] if t["diff"]], [], say())
                self.assertEqual([(p["key"], x) for p in got.values() for w_ in ("owed", "fits", "unused", "clash", "aside", "sold") for x in p["rent"][w_]], [], say())
                if steady:
                    for k in rnd.sample(range(start, start + 13), 4):
                        then = view(date((k + 1) // 12, (k + 1) % 12 + 1, 12))
                        self.assertAlmostEqual(then[key(k)]["exact"]["81"], want.get(k, 0) / 100, 1, ("filed", key(k), say()))

    def test_random_rents_beside_electronic_invoices(self):
        """The rent by the leases and the input tax by the electronic invoices of the costs beside it: neither moves the other -- each
        number as if there were only the one --, and of each invoice its tax, in the month of its date (an old one too: that month
        is then to file, though nothing was paid yet)."""
        for seed in F.fuzz_seeds("Umsatzsteuer aus Mietverträgen neben E-Rechnungen"):
            rnd = random.Random("E-Rechnungen %s" % seed)
            lzs = self._leases(rnd)
            w, today, want = self._world(rnd, lzs), date(2026, 12, 20), {}
            for lz in lzs:
                for k in self._months(lz, 2026 * 12 + 10):
                    if k <= 2026 * 12 + 10 and rnd.random() < 0.8:
                        w.pay(date(k // 12, k % 12 + 1, rnd.randrange(1, 28)), self._terms(lz, k)[0] / 100, "Miete %s/%s" % (key(k)[5:], key(k)[:4]),
                              cat=w.cat[lz["id"]], iban=lz["payers"][0]["iban"], name=lz["tenant"])
            costs = {}
            for n in range(rnd.randrange(1, 9)):
                net, day = rnd.randrange(100, 900000), date(2025, 1, 5) + timedelta(days=rnd.randrange(0, 680))
                rate = rnd.choice([19, 19, 7])
                tax_ = (net * rate + 50) // 100
                made = day - timedelta(days=rnd.randrange(0, 60)) if n else date(2024, rnd.randrange(1, 12), 9)          # (the first: older than every booking)
                w.pay(day, -(net + tax_) / 100, "Rechnung %d" % n, cat=REPAIR, iban="DE9%d" % rnd.randrange(0, 9), name="Handwerk")
                costs[w.n] = [{"seller": "Musterbau GmbH", "number": "R%d" % n, "date": made.isoformat(), "gross": net + tax_, "due": net + tax_, "prepaid": 0, "tax": tax_, "credit": False,
                               "currency": "EUR", "country": "DE", "type": "380", "dated": True, "vat": [{"cat": "S", "rate": str(rate), "base": net, "tax": tax_}]}]
                want[made.isoformat()[:7]] = want.get(made.isoformat()[:7], 0) + tax_
            with self.subTest(seed=seed), F.case(seed):
                rents = self._all(w, today)
                w.einvoices = costs
                both, invoices = self._all(w, today), self._all(w, today, leases_too=False)
                own = round(11.9 * 19 / 119 * 100)                              # (the area's first bookings: two repairs without an invoice)
                want["2024-12"] = want.get("2024-12", 0) + 2 * own
                for k, p in both.items():
                    for kz in ("81", "86", "48", "50"):
                        self.assertAlmostEqual(p["exact"][kz], rents[k]["exact"][kz], 6, (key(k), kz))
                    self.assertAlmostEqual(p["exact"]["66"], invoices[k]["exact"]["66"], 6, key(k))
                    self.assertEqual(round(p["exact"]["66"] * 100), want.get(key(k), 0), key(k))
                    self.assertEqual((p["unfit"], p["reverse"]), (0, 0))
                    self.assertEqual({t["lease"]: (t["due"], t["paid"]) for t in p["rent"]["tenants"]}, {t["lease"]: (t["due"], t["paid"]) for t in rents[k]["rent"]["tenants"]})
                    if key(k) < "2024-12":
                        self.assertEqual(p["state"], "overdue" if want.get(key(k)) else "before", key(k))

    def test_random_rents_beside_reminders(self):
        """Months not paid, asked for with interest and costs, paid in one sum or apart, by one or more tenants at 19 %, 7 % or without
        VAT: by the leases every month's return holds its rent, by the payments what of the rent came in -- the interest and costs in
        neither, each named once in the month it came."""
        for seed in F.fuzz_seeds("Umsatzsteuer: Verzugszinsen und Mahnkosten"):
            rnd = random.Random("reminders %d" % seed)
            kinds = [rnd.choice(((19, "81"), (7, "86"), (0, "48"))) for _ in range(rnd.randrange(1, 4))]
            nets = [rnd.randrange(30000, 400000) / 100 for _ in kinds]
            lzs = [lease("l%d" % i, "Mieter %d" % i, "DE7%d" % i, net=nets[i], utilities=0, **({"vat": "exempt"} if not r else {"vat_rate": r})) for i, (r, _) in enumerate(kinds)]
            for basis in ("soll", "ist"):
                w = World(lzs, basis=basis)
                cats = ["Vermietung\\Parkweg\\Miete %d" % i for i in range(len(lzs))]
                w.tax["vat_rates"] = {c.replace("\\", " / "): "out:" + (str(r) if r else "free") for c, (r, _) in zip(cats, kinds)}
                want, named = {}, {}
                for i, (r, kz) in enumerate(kinds):
                    gross, who = round(nets[i] * (100 + r) / 100, 2), {"cat": cats[i], "iban": "DE7%d" % i, "name": "Mieter %d" % i}
                    draw = random.Random("%d %d" % (seed, i))                    # (the same life under both)
                    for m in range(1, 11):
                        said = "Miete %02d/2026" % m
                        day, late = date(2026, m, draw.randrange(1, 6)), draw.random() < 0.35
                        if late:
                            made = date(2026, m, draw.randrange(12, 28))
                            extra = (draw.randrange(1, 4000) / 100, draw.choice((0, 0, 1.8, 3.5)))
                            total = w.reminder(made, "2026-%02d" % m, gross, *extra, lid="l%d" % i)
                            day = made + timedelta(days=draw.randrange(1, 40))
                            apart = draw.random() < 0.3
                            n = w.pay(day, gross if apart else total, draw.choice((said, said + " Mahnung vom " + made.strftime("%d.%m.%Y"))) if not apart else said, **who)
                            if apart:
                                day2 = day + timedelta(days=draw.randrange(0, 5))
                                n = w.pay(day2, round(total - gross, 2), "Verzugszinsen %02d/2026" % m, **who)
                            named.setdefault((day2 if apart else day).month, []).append((n, round(total - gross, 2)))
                        else:
                            w.pay(day, gross, said, **who)
                        k = m if basis == "soll" else day.month
                        want[k, kz] = round(want.get((k, kz), 0.0) + nets[i], 2)
                with self.subTest(seed=seed, basis=basis), F.case(seed):
                    for k, p in enumerate(w.returns(today=date(2027, 1, 20)), 1):
                        if basis == "soll" and k > 10:                                           # (not paid any more: owed all the same)
                            continue
                        self.assertEqual({kz: p["exact"][kz] for kz in ("81", "86", "48")}, {kz: want.get((k, kz), 0.0) for kz in ("81", "86", "48")}, (basis, k))
                        self.assertEqual(sorted((x["id"], x["amount"]) for x in p["beside"]), sorted(named.get(k, [])), (basis, k))

    def test_random_rents_mixed(self):
        """Whatever comes in: payments that name nothing, too much, refunds, statements, no category, a payer of several leases, someone
        unknown -- every payment counts once, the money received is where it was matched, and all that was ever taxed is what is
        agreed to date and what was received beyond it."""
        for seed in F.fuzz_seeds("Umsatzsteuer aus den Mietverträgen, gemischt"):
            rnd = random.Random("gemischt %s" % seed)
            lzs = self._leases(rnd)
            if len(lzs) > 1 and rnd.random() < 0.3:
                lzs[1]["payers"] = lzs[0]["payers"]
            if rnd.random() < 0.2:
                lzs[-1]["payers"] = []
            if rnd.random() < 0.1:
                lzs[-1].update(vat="taxable", vat_rate=16)
            kw = {"basis": rnd.choice(["soll", "ist"]), "since": key(2025 * 12 + rnd.randrange(0, 26))} if rnd.random() < 0.25 else {}
            today = date(2025, 1, 1) + timedelta(days=rnd.randrange(60, 900))
            now = today.year * 12 + today.month - 1
            w = self._world(rnd, [dict(z, vat_rate=19) if z["vat_rate"] == 16 else z for z in lzs], **kw)
            for im in w.properties:
                im["leases"] = [next(z for z in lzs if z["id"] == x["id"]) for x in im["leases"]]
            simple = not kw and rnd.random() < 0.3                       # only money in for the rent: as the tab Mieter matches it
            for lz in lzs:
                iban = lz["payers"][0]["iban"] if lz["payers"] else "DE60"
                for k in self._months(lz, now + 1):
                    if rnd.random() < 0.15:
                        continue
                    gross = self._terms(lz, k)[0]
                    day = date(k // 12, k % 12 + 1, 1) + timedelta(days=rnd.choice([rnd.randrange(0, 20), rnd.randrange(-3 if simple else -40, 90)]))
                    x = rnd.choice([gross, gross, gross, gross, rnd.randrange(1, 2 * gross + 2)])
                    if day < today:
                        w.pay(day, x / 100, rnd.choice(["Miete %s/%s" % (key(k)[5:], key(k)[:4]), "Miete", "", MONTHS[k % 12]]),
                              cat=w.cat[lz["id"]] if simple or rnd.random() < 0.92 else "", iban=iban, name=lz["tenant"])
                    if not simple and rnd.random() < 0.08:
                        y = rnd.choice([x, rnd.randrange(1, 2 * gross + 2)])
                        day += timedelta(days=rnd.randrange(1, 70))
                        if day < today:
                            w.pay(day, -y / 100, rnd.choice(["Rücklastschrift", "Erstattung", "Guthaben Abrechnung"]), cat=w.cat[lz["id"]], iban=iban, name=lz["tenant"])
                if not simple and rnd.random() < 0.5:
                    a = int(lz["start"][:4]) * 12
                    made = date(a // 12 + 1, 1, 1) + timedelta(days=rnd.randrange(0, 365))
                    if made < today:
                        adv = sum(2 * round(leases.rent_in(leases.normalized(lz), key(k))["utilities"] * 100) for k in self._months(lz, a + 11) if k < a + 12)
                        w.statement(made, rnd.choice([1, -1]) * rnd.randrange(0, 90000) / 100, prepaid=rnd.randrange(0, adv + 1) / 100, period=key(a), lid=lz["id"])
                        w.statements[-1]["property"] = w.home[lz["id"]]
                        if rnd.random() < 0.5 and w.statements[-1]["balance"]:
                            w.pay(min(today, made + timedelta(days=rnd.randrange(1, 60))), w.statements[-1]["balance"], rnd.choice(["Nebenkostenabrechnung", ""]),
                                  cat=w.cat[lz["id"]], iban=iban, name=lz["tenant"])
                if not simple and rnd.random() < 0.3:
                    w.tax.setdefault("vat_lost", {})["%s|%s" % (w.home[lz["id"]], lz["id"])] = \
                        {key(k): key(min(now, k + rnd.randrange(0, 6))) for k in self._months(lz, now) if rnd.random() < 0.1 and k <= now}
            if not simple:
                for _ in range(rnd.randrange(0, 4)):                     # someone else: a rent by its amount, another tenant, a cost
                    lz = rnd.choice(lzs)
                    k = rnd.choice(list(self._months(lz, now)) or [now])
                    if self._terms(lz, k) is None:
                        continue
                    day = date(k // 12, k % 12 + 1, rnd.randrange(1, 29))
                    if day < today:
                        w.pay(day, rnd.choice([self._terms(lz, k)[0] / 100, 77.0]), "Miete", cat=w.cat[lz["id"]], iban="DE61", name=rnd.choice(["Eva Fremd", lz["tenant"]]))
                        w.pay(day, -59.5, "Rechnung", cat=REPAIR, iban="DE7%d" % rnd.randrange(0, 4), name="Handwerk")
            with self.subTest(seed=seed), F.case(seed):
                got = self._all(w, today)
                book = w.book
                if book is None:
                    continue
                amount = {t[0]: round(t[3] * 100) for t in w.txs}
                # each payment by itself once at most, none that the leases explain
                alone = [x["id"] for p in got.values() for x in p["rows"] if not x.get("lease")]
                self.assertEqual(len(alone), len(set(alone)))
                self.assertFalse(set(alone) & book.taken)
                with_cat = {t[0] for t in w.txs if t[4]["cat"]}
                self.assertEqual(with_cat - set(alone) - book.taken, set())
                # the money matched is the money that came: what each claim got, what was too much, what went back
                all_ = [c for i in range(len(book.items)) for c in book.claims[i] + book.extra[i]]
                parts = {}
                for c in all_:
                    self.assertTrue(0 <= c.paid <= max(g for _, g in c.stages), (c.key, c.paid, c.stages))
                    self.assertEqual(c.paid, sum(p[1] for p in c.parts))
                    self.assertGreaterEqual(c.open, 0)
                    for p in c.parts:
                        if p[2] is not None:
                            parts[p[2].id] = parts.get(p[2].id, 0) + p[1]
                for i in range(len(book.items)):
                    self.assertGreaterEqual(book.credit[i], 0)
                    self.assertEqual(book.credit[i], sum(p[1] for p in book.credit_parts[i]))
                    for p in book.credit_parts[i]:
                        parts[p[2].id] = parts.get(p[2].id, 0) + p[1]
                for _, _, x, t, by in book.refunds:
                    if t is not None:
                        parts[t.id] = parts.get(t.id, 0) + x
                named = {f["id"] for f in book.fits}
                for n in book.taken - named - book.loose:
                    if n in with_cat and amount[n] > 0:
                        self.assertEqual(parts.get(n), amount[n], n)
                    elif amount[n] < 0:
                        self.assertTrue(amount[n] <= parts.get(n, 0) <= 0, (n, amount[n], parts.get(n)))
                for n in book.taken & named:
                    self.assertNotIn(n, parts)
                # what was ever taxed: what is agreed to date (given up: what came), what was received beyond it
                for i, it in enumerate(book.items):
                    kz = vat_rent.rate_of(it["terms"])[1]
                    pc = self.PERCENT[kz]
                    want = {}
                    mine = [c for c in book.claims[i] + book.extra[i]]
                    for c in mine:
                        net_in = lambda x: c.net if x == c.gross else share(x, pc)
                        self.assertEqual(c.net if c.kind == "statement" else self._terms(next(z for z in lzs if z["id"] == it["lease"]), c.m)[1],
                                         share(c.gross, pc) if c.kind == "statement" else c.net)
                        if c.soll and c.m <= now:
                            want[c.key] = net_in(c.paid) if c.lost is not None and c.lost <= now else net_in(max(c.owed, c.paid))
                        elif c.soll:
                            want[c.key] = net_in(sum(p[1] for p in c.parts if p[4]))
                    have = {}
                    for p in got.values():
                        for x in p["rows"]:
                            if (x.get("property"), x.get("lease")) == (it["property"], it["lease"]) and x["month"]:
                                have[x["month"]] = have.get(x["month"], 0) + round(x["net"] * 100)
                    for c in mine:
                        if c.soll:
                            self.assertEqual(have.get(c.key, 0), want[c.key], (it["lease"], c.key, c.stages, c.parts, c.lost))
                self.assertEqual([p["key"] for t, p in got.items() if t > now and p["rows"]], [])
                if simple:                                               # matched as on the tab Mieter
                    group = [it["terms"] for it in book.items]
                    if group:
                        led = w.ledger()
                        refs = lambda t: tax.period_refs("%s %s" % (t.purpose, t.booking_text), t.booking_date)
                        mine = [t for t in led.txs if t.account_uuid == "kk"]
                        first = min(z["start"] for z in group)
                        # reckoned from long before the leases, as the tab does -- and from the month the first one begins (January of last
                        # year, say), where no text names an older month (what is older than its first month the tab leaves out)
                        for frm in ["2024-01"] + ([first] if not any(m < first for t in mine if t.amount > 0 for m in leases.months_named(t, refs)) else []):
                            acc = leases.account_many(group, mine, frm, key(now), today, vat.holidays, refs)
                            for i, a in enumerate(acc):
                                his = [n for n, z in enumerate(group) if z["payers"] == group[i]["payers"]]
                                if len(his) > 1 and len({group[n]["start"] for n in his}) > 1:
                                    continue                             # (one payer of two leases: here nothing paid long before the second began is its rent)
                                if any(x["terms"] and x["terms"]["payers"] == group[i]["payers"] for x in book.unused):
                                    continue                             # (... one of which the return leaves out, its rate being none: the tab knows both)
                                if len({w.cat[book.items[n]["lease"]] for n in his}) > 1:
                                    # (the category tells the return which lease a payment is for, the tab does not look at it: all of it the same)
                                    self.assertEqual(sum(round((acc[n]["paid"] + acc[n]["credit"]) * 100) for n in his),
                                                     sum(c.paid for n in his for c in book.claims[n]) + sum(book.credit[n] for n in his))
                                    continue
                                self.assertEqual([(m["month"], round(m["paid"] * 100)) for m in a["months"]], [(c.key, c.paid) for c in book.claims[i] if c.m <= now], frm)


if __name__ == "__main__":
    unittest.main()
