"""Rent in arrears (arrears.py) and the letter about it (letters.reminder_letter): the day each month had to be paid by (weekend,
holidays of any state), missing only once a transfer in time would show at the bank, payments that might be this rent shown
first, the stages (reminder, Mahnung, 2. Mahnung ...) and when each waits, interest by the day at the base rate of each half-year
to the cent, costs only as the law allows, the hint at § 543 BGB for the user alone -- and the service: a preview writes nothing,
made only after the click, kept, linked, never in the demo, nothing sent, no letter once the rent is paid. All names, accounts and
amounts are made up."""
import copy
import json
import os
import random
import shutil
import sys
import tempfile
import unittest
from datetime import date, datetime, timedelta
from fractions import Fraction
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
__import__("program")  # the program's parts on the path (src/<area>/), also when run alone
import arrears as AR            # noqa: E402
import core                     # noqa: E402
import fixtures as F            # noqa: E402
import leases                   # noqa: E402
import letters as LT            # noqa: E402
from model import Ledger, accounts_from_export, cents, tx_from_export      # noqa: E402
from tax import period_refs     # noqa: E402
from test_letters import COMPANY, overlaps, pages, text                    # noqa: E402
from i18n import tr             # noqa: E402
from vat import holidays        # noqa: E402
import service as MS            # noqa: E402
import test_e2e as T            # noqa: E402
import test_worlds              # noqa: E402  (the module: its cases do not run here again)

IBAN = "DE02100100100006820101"            # the letterhead's account (a bank's public sample IBAN, like the others)
SECOND, PRIVATE = "DE02120300000000202051", "DE02500105170137075031"
PAYER, OTHER, STRANGER = "DE02300209000106531065", "DE02100500000054540402", "DE02100100100006820102"
#                account   its name, group, type, IBAN (none: kept by hand)
ACCOUNTS = {"kk": ("Musterbank Girokonto", "gbr", "Girokonto", IBAN), "tg": ("Tagesgeld", "gbr", "Tagesgeldkonto", SECOND),
            "cash": ("Kasse", "gbr", "Offline-Konto", ""), "giro": ("Giro privat", "priv", "Girokonto", PRIVATE)}
NEVER = ("kündig", "Kündig", "§ 543", "Gericht", "Anwalt", "Inkasso", "Klage", "Schufa")          # no threat in any letter


def book(txs, asked=datetime(2026, 12, 23, 8, 0), **per):
    """A ledger of the four accounts: txs (id, account, day, amount, what else: name, purpose, iban, booked); asked: when the bank
    was last asked (per account: kk=...)."""
    raw = []
    for g, name in (("gbr", "Muster GbR"), ("priv", "Privat")):
        raw.append({"uuid": "g-" + g, "name": name, "indentation": 0, "type": "Kontengruppe", "group": True, "balance": [[0, "EUR"]], "currency": "EUR"})
        for k, (n, grp, kind, iban) in ACCOUNTS.items():
            if grp == g:
                raw.append({"uuid": k, "name": n, "indentation": 1, "type": kind, "group": False, "balance": [[0.0, "EUR"]], "currency": "EUR", "iban": iban,
                            "accountNumber": iban, "bankCode": "10000000" if iban else "", "portfolio": False,
                            "refreshTimestamp": per.get(k, asked) if iban else None})
    rows = [{"id": i, "accountUuid": k, "bookingDate": datetime(d.year, d.month, d.day, 12), "amount": a, "currency": "EUR", "name": m.get("name", "x"),
             "purpose": m.get("purpose", ""), "categoryPath": "", "accountNumber": m.get("iban", ""), "booked": m.get("booked", True), "comment": ""}
            for i, k, d, a, m in txs]
    return Ledger(accounts_from_export(raw), tx_from_export(rows))


def a_lease(**more):
    base = {"id": "l1", "tenant": "Beispiel Handel GmbH", "address": "Handelsweg 5\n54321 Beispielstadt", "contract": "vom 01.03.2026", "start": "2026-09",
            "units": [{"name": "Laden EG", "kind": "commercial"}], "rents": [{"from": "2026-09", "net": 1000, "utilities": 200, "reason": "start"}],
            "vat": "taxable", "vat_rate": 19, "payers": [{"iban": PAYER}]}
    base.update(more)
    return leases.normalized(base)


def a_home(**more):
    return a_lease(**dict({"tenant": "Erika Beispiel", "units": [{"name": "Wohnung 2", "kind": "housing"}], "vat": "exempt",
                           "rents": [{"from": "2026-09", "net": 800, "utilities": 150, "heating": 50, "reason": "start"}]}, **more))


def config(ls, letterhead=None):
    return core.merged_config({"areas": [{"id": "gbr", "name": "Muster GbR", "kind": "company", "accounts": ["Muster GbR"],
                                          "letterhead": COMPANY if letterhead is None else letterhead},
                                         {"id": "priv", "name": "Privat", "kind": "private", "accounts": ["Privat"]}],
                               "real_estate": [{"id": "o1", "name": "Parkweg", "area": "gbr", "address": "Parkweg 10, 12345 Musterstadt", "leases": ls}]})


def look(ls, txs, today, issued=(), letterhead=None, asked=None, since=date(2024, 1, 2), **per):
    """Each lease's row as the report has it on that day (core.lease_rows) -- the same as with every payment looked at for every
    lease. since: the first booking known of the account the rent goes to (None: the first of txs)."""
    txs = ([(90001, "kk", since, 0.01, {"name": "Zinsen"})] if since else []) + list(txs)
    led = book(txs, asked or datetime(today.year, today.month, today.day, 7, 0), **per)
    cfg = config(ls, letterhead)
    of = lambda: core.lease_rows(led, cfg, core.bereiche_for(led, cfg), today, {}, list(issued))["o1"]
    got = of()
    with mock.patch.object(AR.Area, "near", F.all_that_came):
        assert of() == got, "a payment not found among those near"
    return got


def due_months(st):
    return [m["month"] for m in st["months"] if m["state"] == "due"]


def entry(lz, fig, made, **more):
    """A letter as the service keeps it (service.letter_reminder_make)."""
    return dict({"number": "", "kind": "rent_reminder", "id": "r%s%d" % (made, fig["level"]), "property": "o1", "lease": lz["id"], "tenant": lz["tenant"],
                 "date": made.isoformat(), "file": "", "sha": "", "level": fig["level"], "until": fig["until"], "open": fig["open"],
                 "months": [{"month": m["month"], "open": m["open"]} for m in fig["months"]]}, **more)


def pay(i, day, amount, iban=PAYER, acc="kk", **more):
    return (i, acc, day, amount, dict({"iban": iban, "name": "Zahler"}, **more))


# September to November 2026 paid on time, 1,428.00 each -- December missing
PAID = [pay(1, date(2026, 9, 2), 1428.0), pay(2, date(2026, 10, 1), 1428.0), pay(3, date(2026, 11, 3), 1428.0)]


class Days(unittest.TestCase):
    def test_the_day_to_pay_by_whatever_the_state_never_too_early(self):
        third = a_lease(start="2025-01", rents=[{"from": "2025-01", "net": 1, "reason": "start"}])
        for m, want in (("2026-11", date(2026, 11, 4)), ("2026-12", date(2026, 12, 3)), ("2027-01", date(2027, 1, 7)),      # (6 January: a holiday in some states)
                        ("2026-05", date(2026, 5, 6)), ("2026-04", date(2026, 4, 7))):                                    # (1 May; Good Friday, Easter Monday)
            self.assertEqual(AR.pay_by(third, m), want, m)
        day = lambda n: a_lease(start="2025-01", rents=[{"from": "2025-01", "net": 1, "reason": "start"}], due_day=n, due_workday=False)
        for n, m, want in ((3, "2026-01", date(2026, 1, 5)), (1, "2026-05", date(2026, 5, 4)), (3, "2026-10", date(2026, 10, 5)),      # (Saturday; 1 May, a Friday; 3 October, a Saturday)
                           (1, "2026-01", date(2026, 1, 2)), (15, "2026-12", date(2026, 12, 15)), (18, "2026-11", date(2026, 11, 19))):  # (Buß- und Bettag)
            self.assertEqual(AR.pay_by(day(n), m), want, (n, m))
        for y in range(2020, 2040):
            self.assertLessEqual(holidays(y), AR.any_holidays(y))
            self.assertTrue({date(y, 12, 24), date(y, 12, 31)} <= AR.any_holidays(y))                       # (no bank books then)
            repent = [d for d in AR.any_holidays(y) if d.month == 11 and 16 <= d.day <= 22]
            self.assertEqual([d.weekday() for d in repent], [2], y)
        for lz in (third, day(1), day(28), a_lease(start="2025-01", rents=[{"from": "2025-01", "net": 1, "reason": "start"}], in_advance=False)):
            for k in range(30):
                m = leases.add_months("2025-01", k)
                self.assertGreaterEqual(AR.pay_by(lz, m), leases.due_date(lz, m, holidays), m)
                self.assertTrue(AR.working(AR.pay_by(lz, m)))

    def test_missing_only_once_a_transfer_in_time_would_show(self):
        """Due on Thursday 3 December: a transfer ordered that day is in time and shows by Tuesday the 8th at the latest -- asked
        the bank before that, nothing is claimed."""
        for asked, want in ((datetime(2026, 12, 4, 23), "early"), (datetime(2026, 12, 7, 23), "early"), (datetime(2026, 12, 8, 6), "due"), (datetime(2026, 12, 9, 6), "due")):
            st = look([a_lease()], PAID, asked.date(), asked=asked)[0]["reminder"]
            self.assertEqual((st["state"], [m["state"] for m in st["months"]]), (want, [want]), asked)
        self.assertEqual(look([a_lease()], PAID, date(2026, 12, 7))[0]["reminder"]["months"][0]["sure"], "2026-12-08")
        self.assertIsNone(look([a_lease()], PAID, date(2026, 12, 3))[0]["reminder"])                      # its day: not late

    def test_only_from_bookings_that_are_known(self):
        day = date(2026, 12, 10)                                                                            # a Thursday
        why = lambda **kw: (lambda st: (st["state"], st["why"], st["account"]))(look([a_lease()], kw.pop("txs", PAID), kw.pop("day", day), **kw)[0]["reminder"])
        self.assertEqual(why(), ("due", "", ""))
        self.assertEqual(why(asked=datetime(2026, 12, 9, 18)), ("due", "", ""))                             # yesterday, a working day
        self.assertEqual(why(asked=datetime(2026, 12, 8, 18)), ("due", "stale", ""))                        # older: missing by then, paid since?
        self.assertEqual(why(day=date(2026, 12, 14), asked=datetime(2026, 12, 11, 18)), ("due", "", ""))    # Monday: Friday will do
        self.assertEqual(why(tg=datetime(2026, 6, 1)), ("due", "", ""))                                     # another account of the area: not the rent's
        self.assertEqual(why(txs=PAID + [pay(4, date(2026, 10, 9), 5.0, acc="tg")], tg=datetime(2026, 12, 1)), ("early", "stale", ""))   # it pays into both: the older counts
        self.assertEqual(why(txs=PAID + [pay(4, date(2026, 10, 9), 5.0, acc="cash")]), ("blocked", "offline", "Kasse"))
        self.assertEqual(why(letterhead=dict(COMPANY, iban="DE02701500000000594938")), ("blocked", "letter_account", ""))
        self.assertEqual(why(letterhead=dict(COMPANY, iban=PRIVATE)), ("blocked", "letter_account", ""))     # another area's: a payment into it never counts here
        self.assertEqual(why(letterhead=dict(COMPANY, iban=SECOND), tg=datetime(2026, 12, 1)), ("early", "stale", ""))   # the letter names it: paid there?
        # left for another account since: the old one holds nothing up -- it is named beside, asked for the last time long ago
        moved = [pay(1, date(2026, 8, 28), 1428.0, acc="tg", purpose="Miete 09/2026")] + PAID[1:]
        st = look([a_lease()], moved, day, tg=datetime(2026, 9, 9, 7))[0]["reminder"]
        self.assertEqual((st["state"], st["why"], [a["name"] for a in st["accounts"]], st["beside"]), ("due", "", ["Musterbank Girokonto"], [{"name": "Tagesgeld", "day": "2026-09-09", "what": "asked"}]))
        # another account of the area known from December on only -- the tenant may pay there since: said beside
        for head in (COMPANY, dict(COMPANY, iban=SECOND)):
            st = look([a_lease()], PAID[:2] + [(90, "tg", date(2026, 12, 1), 1.0, {"name": "Zinsen"})], day, letterhead=head)[0]["reminder"]
            self.assertEqual((st["state"], st["beside"]), ("due", [{"name": "Tagesgeld", "day": "2026-12-01", "what": "first"}]))
        st = look([a_lease(payers=[])], PAID, day)[0]["reminder"]
        self.assertEqual((st["state"], st["why"], len(st["months"])), ("blocked", "payers", 4))
        # the account known from 10 October on: September and October are not known, not missing -- November may be, from then on
        st = look([a_lease()], [pay(3, date(2026, 11, 3), 1.0, purpose="Miete 11/2026")], day, since=date(2026, 10, 10))[0]["reminder"]
        self.assertEqual({m["month"]: m["state"] for m in st["months"]}, {"2026-11": "due", "2026-12": "due"})
        self.assertEqual((st["open"], st["never_paid"]), (cents(2 * 1428 - 1), False))
        self.assertIsNone(look([a_lease()], [], day, since=None)[0]["reminder"])                            # (no booking known at all)
        # known from 28 September on, October to December paid without a month in the text: nothing of it is taken for months not known
        paid = [pay(i, d, 1428.0, purpose="Miete") for i, d in enumerate((date(2026, 10, 2), date(2026, 11, 3), date(2026, 12, 2)), 1)]
        old = a_lease(start="2026-01", rents=[{"from": "2026-01", "net": 1000, "utilities": 200, "reason": "start"}])
        self.assertIsNone(look([old], paid, day, since=date(2026, 9, 28))[0]["reminder"])
        # the rent goes to an account known from October on, the letterhead's is known for years: what the first one does not show is not missing
        self.assertIsNone(look([old], [pay(i, d, 1428.0, acc="tg") for i, d in enumerate((date(2026, 11, 3), date(2026, 12, 2)), 1)] +
                               [(9, "tg", date(2026, 10, 12), 1.0, {"name": "Zinsen"})], day)[0]["reminder"])


class Figures(unittest.TestCase):
    DAY = date(2026, 12, 23)

    def fig(self, lz, txs, ask=None, day=None, issued=()):
        day = day or self.DAY
        st = look([lz], txs, day, issued)[0]["reminder"]
        return AR.figures(lz, st, AR.told(list(issued), "o1", lz["id"]), day, dict(ask or {}))

    def test_a_part_paid_the_rest_to_the_cent(self):
        txs = PAID + [pay(4, date(2026, 12, 3), 427.99, purpose="Miete 12/2026")]
        f = self.fig(a_lease(), txs)
        self.assertEqual([(m["month"], m["due"], m["gross"], m["paid"], m["open"]) for m in f["months"]], [("2026-12", "2026-12-03", 1428.0, 427.99, 1000.01)])
        self.assertEqual((f["level"], f["open"], f["total"], f["interest"], f["costs"], f["flat"], f["until"], f["purpose"]),
                         (0, 1000.01, 1000.01, 0.0, 0.0, 0.0, "2027-01-07", "Miete 12/2026"))                # 14 days: 6 January, a holiday somewhere -- the 7th
        # the older month first where the text names none: November is the one missing then
        f = self.fig(a_lease(), PAID[:2] + [pay(4, date(2026, 12, 3), 1500.0)])
        self.assertEqual([(m["month"], m["paid"], m["open"]) for m in f["months"]], [("2026-12", 72.0, 1356.0)])

    def test_several_leases_of_one_payer(self):
        shop, park = a_lease(), a_lease(id="l2", tenant="Beispiel Handel GmbH (Stellplätze)", units=[{"name": "Stellplätze", "kind": "parking"}],
                                        rents=[{"from": "2026-09", "net": 100, "reason": "start"}])
        both = [pay(i, date(2026, m, 2), 1547.0) for i, m in enumerate((9, 10, 11), 1)]                       # 1,428 + 119
        day = self.DAY
        a, b = (r["reminder"] for r in look([shop, park], both, day))
        self.assertEqual((due_months(a), a["open"], due_months(b), b["open"]), (["2026-12"], 1428.0, ["2026-12"], 119.0))
        # December's shop paid, the parking not: only that lease's letter
        a, b = (r["reminder"] for r in look([shop, park], both + [pay(4, date(2026, 12, 2), 1428.0)], day))
        self.assertIsNone(a)
        self.assertEqual((b["open"], b["candidates"]), (119.0, []))
        with self.assertRaisesRegex(ValueError, "^reminder.none$"):
            AR.figures(shop, a, [], day, {})
        self.assertEqual([r["reminder"] for r in look([shop, park], both + [pay(4, date(2026, 12, 2), 1547.0)], day)], [None, None])

    def test_once_paid_no_letter(self):
        txs = PAID + [pay(4, date(2026, 12, 22), 1428.0)]
        self.assertIsNone(look([a_lease()], txs, self.DAY)[0]["reminder"])
        with self.assertRaisesRegex(ValueError, "^reminder.none$"):
            self.fig(a_lease(), txs)

    def test_interest_by_the_day_and_half_year(self):
        # 1,000.00 open, to be paid by 4 November: 5 November to 25 December, 51 days, 1.52 + 5 = 6.52 %
        one = [{"month": "2026-11", "due": "2026-11-04", "open": 1000.0}]
        r, = AR.interest_rows(one, date(2026, 12, 25), "5")
        self.assertEqual((r["from"], r["to"], r["days"], r["rate"], r["amount"]), ("2026-11-05", "2026-12-25", 51, 6.52, 9.11))        # 9.1101
        # over the turn of the year two rows: 57 days at 10.52 %, 12 at 11.02 % (2.02 from 1 January 2027 on)
        a, b = AR.interest_rows(one, date(2027, 1, 12), "9")
        self.assertEqual((a["days"], a["rate"], a["amount"], b["days"], b["rate"], b["amount"]), (57, 10.52, 16.43, 12, 11.02, 3.62))
        # a leap year counts 366 days: 27 days of December 2024 at 8.37 %, 10 of January 2025 at 7.27 %
        a, b = AR.interest_rows([{"month": "2024-12", "due": "2024-12-04", "open": 1000.0}], date(2025, 1, 10), "5")
        self.assertEqual((a["days"], a["amount"], b["days"], b["amount"]), (27, 6.17, 10, 1.99))
        # past the last base rate known: up to there, never guessed
        rows = AR.interest_rows(one, AR.rates_until() + timedelta(days=90), "5")
        self.assertEqual(rows[-1]["to"], AR.rates_until().isoformat())
        # the half-years follow each other without a gap
        k = [int(s[:4]) * 2 + (s[5:] == "07-01") for s, _ in AR.BASE_RATES]
        self.assertEqual(k, list(range(k[0], k[0] + len(k))))
        self.assertTrue(all(s[5:] in ("01-01", "07-01") for s, _ in AR.BASE_RATES))

    def test_base_rates_entered_by_hand_until_kontor_holds_them(self):
        one = [{"month": "2026-06", "due": "2026-06-03", "open": 1000.0}]
        with mock.patch.object(AR, "BASE_RATES", (("2025-07-01", "1.27"), ("2026-01-01", "1.27"))):
            made = date(2027, 1, 12)
            self.assertEqual(AR.missing_rates(date(2026, 6, 4), made), ["2026-07-01", "2027-01-01"])
            self.assertEqual((AR.missing_rates(date(2027, 1, 2), made), AR.missing_rates(date(2026, 5, 1), date(2026, 6, 30))), (["2027-01-01"], []))
            until = lambda own: [(r["from"], r["to"], r["rate"], r["amount"]) for r in AR.interest_rows(one, made, "5", own)]
            first = ("2026-06-04", "2026-06-30", 6.27, 4.64)                                                  # 27 days: 4.6381
            self.assertEqual(until({}), [first])
            self.assertEqual(until({"2026-07-01": "1.52"}), [first, ("2026-07-01", "2026-12-31", 6.52, 32.87)])       # 184 days: 32.8679
            self.assertEqual(until({"2026-07-01": "1.52", "2027-01-01": "2.02"})[2:], [("2027-01-01", "2027-01-12", 7.02, 2.31)])
            self.assertEqual(until({"2027-01-01": "2.02"}), [first])                                         # never over a gap
            # due only in the half-year entered: the one before is not needed
            r, = AR.interest_rows([{"month": "2027-01", "due": "2027-01-05", "open": 1000.0}], made, "5", {"2027-01-01": "2.02"})
            self.assertEqual((r["from"], r["to"], r["rate"]), ("2027-01-06", "2027-01-12", 7.02))
            # what may be entered: half-years begun that the table lacks, a rate as the Bundesbank states it
            self.assertEqual(AR.own_rates({"2026-07-01": 1.52, "2027-01-01": -0.88}, made), {"2026-07-01": "1.52", "2027-01-01": "-0.88"})
            self.assertEqual(AR.own_rates({"2026-07-01": 0, "2027-01-01": -0.0}, made), {"2026-07-01": "0.00", "2027-01-01": "0.00"})
            self.assertEqual([AR.own_rates(x, made) for x in (None, "", {}, {"2026-07-01": None, "2027-01-01": ""})], [{}] * 4)
            self.assertEqual(AR.own_rates({"2026-01-01": 9.0, "2026-07-01": 1.52}, made), {"2026-07-01": "1.52"})     # (the table goes first)
            for bad in ({"2027-07-01": 1.0}, {"2026-08-01": 1.0}, {"": 1.0}, {"2026-07-01": "1.52"}, {"2026-07-01": True}, {"2026-07-01": 1.525},
                        {"2026-07-01": 20.01}, {"2026-07-01": -5.01}, {"2026-07-01": float("nan")}, {"2026-07-01": float("inf")}, {"2026-07-01": 10 ** 400},
                        {"2026-07-01": [1]}, ["2026-07-01"], "2026-07-01:x", 5):
                with self.subTest(bad=bad), self.assertRaisesRegex(ValueError, "^reminder.rate$"):
                    AR.own_rates(bad, made)

    @unittest.skipUnless(os.environ.get("KONTOR_FUZZ_MINUTES"), "asked at night: the Bundesbank announces the next base rate a few days ahead")
    def test_base_rate_of_this_half_year_is_known_beside_random_reminders(self):
        """Red: the base rate changed -- look it up at the Bundesbank (Basiszinssatz nach § 247 BGB) and add it to arrears.BASE_RATES."""
        self.assertGreaterEqual(AR.rates_until(), date.today())

    def test_only_what_the_law_and_the_user_allow(self):
        txs = PAID[:2]                                                                                       # November and December missing
        shop, home = a_lease(), a_home(payers=[{"iban": PAYER}])
        f = self.fig(shop, txs, {"interest": "business", "flat": True, "until": "2027-01-15"})
        self.assertEqual((f["open"], f["interest"], f["flat"], f["until"]), (2856.0, cents(sum(r["amount"] for r in f["interest_rows"])), 40.0, "2027-01-15"))
        self.assertEqual(f["total"], cents(f["open"] + f["interest"] + 40))
        self.assertEqual(self.fig(shop, txs, {"costs": 1.8})["total"], 2857.8)
        self.assertEqual(self.fig(shop, txs, {"months": ["2026-12"]})["open"], 1428.0)
        self.assertEqual(self.fig(home, txs, {"interest": "consumer"})["interest_rows"][0]["rate"], 6.52)
        self.assertEqual(self.fig(shop, txs)["interest_rows"], [])                                           # (nothing unasked)
        for lz, ask, what in ((home, {"interest": "business"}, "business"), (home, {"flat": True}, "flat"), (home, {"interest": "consumer", "flat": True}, "flat"),
                              (shop, {"flat": True, "costs": 1}, "flat"), (shop, {"costs": -1}, "costs"), (shop, {"costs": 25.01}, "costs"),
                              (shop, {"costs": float("nan")}, "costs"), (shop, {"costs": "x"}, "costs"), (shop, {"costs": True}, "costs"),
                              (shop, {"interest": "12"}, "interest"), (shop, {"interest": ["business"]}, "interest"),
                              (shop, {"until": "2026-12-25"}, "until"), (shop, {"until": "2027-06-01"}, "until"), (shop, {"until": "31.12.2026"}, "until"),
                              (shop, {"months": []}, "months"), (shop, {"months": ["2026-10"]}, "months"), (shop, {"months": "2026-11"}, "months"),
                              (shop, {"months": [["2026-11"]]}, "months")):
            with self.subTest(ask=ask), self.assertRaisesRegex(ValueError, "^reminder.%s$" % what):
                self.fig(lz, txs, ask)

    def test_payments_that_might_be_the_rent_are_shown_first(self):
        day, lz = self.DAY, a_lease()
        got = lambda *more, **kw: [(c["id"], c["why"]) for c in look(kw.get("ls") or [lz], PAID + list(more), day)[0]["reminder"]["candidates"]]
        on = date(2026, 12, 4)
        self.assertEqual(got(pay(9, on, 1428.0, STRANGER, name="Unbekannt")), [(9, "amount")])
        self.assertEqual(got(pay(9, on, 300.0, STRANGER, name="Handel Beispiel Inh. Muster")), [(9, "name")])
        self.assertEqual(got(pay(9, on, 700.0, STRANGER, name="Unbekannt", purpose="Mietzahlung Dezember")), [(9, "rent")])
        self.assertEqual(got(pay(9, on, 700.0, booked=False)), [(9, "pending")])                             # the tenant's own, not booked yet
        self.assertEqual(got(pay(9, on, 700.0, acc="giro")), [(9, "elsewhere")])                             # ... into an account outside the area
        for none in (pay(9, on, 99.0, STRANGER, name="Unbekannt"), pay(9, on, -1428.0, STRANGER), pay(9, on, 1428.0, PRIVATE), pay(9, date(2026, 9, 9), 1428.0, STRANGER),
                     pay(9, on, 1428.0, STRANGER, acc="giro"), pay(9, on, 99.0, STRANGER, acc="giro", name="Beispiel")):
            self.assertEqual(got(none), [], none)
        # outside the area with the tenant's name and a fitting amount or the word rent; from the user's own account where it says so
        self.assertEqual(got(pay(9, on, 1428.0, STRANGER, acc="giro", name="Beispiel Handel")), [(9, "other")])
        self.assertEqual(got(pay(9, on, 700.0, STRANGER, acc="giro", name="Beispiel Handel", purpose="Miete Dezember")), [(9, "other")])
        self.assertEqual(got(pay(9, on, 1428.0, PRIVATE, purpose="Miete 12/2026 Laden EG")), [(9, "amount")])
        # a short name; one that is a month counts only whole
        self.assertEqual(got(pay(9, on, 900.0, STRANGER, name="J. Ott", purpose="Dez"), ls=[a_lease(tenant="Jan Ott")]), [(9, "name")])
        for name, want in (("Jan Mai", [(9, "name")]), ("Kiosk", [])):
            self.assertEqual(got(pay(9, on, 900.0, STRANGER, name=name, purpose="jan 5"), ls=[a_lease(tenant="Jan Mai")]), want)
        # the tenant's own that counted for something else: ahead, or lately as the deposit or a statement's balance
        self.assertEqual(got(pay(9, date(2026, 12, 22), 1428.0, purpose="Miete Januar")), [(9, "ahead")])
        self.assertEqual(got(pay(9, on, 1428.0, purpose="Kaution")), [(9, "deposit")])
        self.assertEqual(got(pay(9, on, 1428.0, purpose="Nachzahlung Nebenkostenabrechnung 2025")), [(9, "charges")])
        self.assertEqual(got(pay(9, date(2026, 8, 1), 1428.0, purpose="Kaution")), [])
        # ... however long ago, where it may be the rent of a month still open since then
        home = a_home(start="2026-01", rents=[{"from": "2026-01", "net": 1000, "reason": "start"}])
        all_paid = [pay(m, date(2026, m, 1), 1000.0, purpose="Kaution" if m == 5 else "Miete %02d/2026" % m) for m in range(1, 13)]
        old = look([home], all_paid, date(2026, 12, 23))[0]["reminder"]
        self.assertEqual((due_months(old), [(c["id"], c["why"]) for c in old["candidates"]]), (["2026-05"], [(5, "deposit")]))
        # someone who stood in before in months the tenant paid nothing is no stranger with a rent of their own -- one who paid beside
        # the tenant, or before the lease began, is
        old = lambda first: [a_lease(start=first, rents=[{"from": first, "net": 1000, "utilities": 200, "reason": "start"}])]
        own = [pay(100 + k, leases.first_day(leases.add_months("2025-01", k)), 1428.0) for k in range(20)]
        partner = [pay(200 + m, date(2024, m, 2), 1428.0, STRANGER, name="Unbekannt", purpose="Miete Wohnung 2") for m in (10, 11, 12)] + \
            [pay(9, on, 1428.0, STRANGER, name="Unbekannt", purpose="Miete Wohnung 2")]
        self.assertEqual(got(*own + partner, ls=old("2024-10")), [(9, "amount")])
        self.assertEqual(got(*own + partner, ls=old("2025-01")), [])
        beside = [pay(300 + m, date(2025, m, 2), 1428.0, STRANGER, name="Unbekannt", purpose="Miete Wohnung 2") for m in (3, 4)]
        self.assertEqual(got(*own + partner + beside, ls=old("2024-10")), [])
        # someone else's rent of the same amount that came every month before is no candidate; another lease's payment neither
        self.assertEqual(got(*[pay(20 + m, date(2026, m, 2), 1428.0, STRANGER, name="Unbekannt") for m in (8, 9, 10, 12)]), [])
        self.assertEqual(got(pay(9, on, 1428.0, OTHER), ls=[lz, a_lease(id="l2", tenant="Zweiter Mieter", payers=[{"iban": OTHER}])]), [])
        # no letter before each was looked at
        txs = PAID + [pay(9, on, 1428.0, STRANGER, name="Unbekannt"), pay(8, on, 50.0, STRANGER, name="Beispiel")]
        for seen in (None, [], [9], [8], "9", ["9", "8"]):
            with self.assertRaisesRegex(ValueError, "^reminder.seen$"):
                self.fig(lz, txs, {"seen": seen})
        self.assertEqual(self.fig(lz, txs, {"seen": [8, 9]})["open"], 1428.0)

    def test_the_stages_and_when_each_waits(self):
        lz, issued = a_lease(), []
        at = lambda day, txs=PAID: look([lz], txs, day, issued)[0]["reminder"]
        make = lambda day, **ask: issued.append(entry(lz, AR.figures(lz, at(day), AR.told(issued, "o1", "l1"), day, ask), day))
        self.assertIsNone(at(date(2026, 12, 9))["last"])
        make(date(2026, 12, 9))
        self.assertEqual((issued[0]["level"], issued[0]["until"]), (0, "2026-12-23"))
        # paid by the 23rd would show by the 30th (Christmas, the weekend between)
        for day in (date(2026, 12, 9), date(2026, 12, 23), date(2026, 12, 29)):
            st = at(day)
            self.assertEqual((st["state"], st["last"]["level"], st["last"]["date"]), ("waiting", 0, "2026-12-09"), day)
            with self.assertRaisesRegex(ValueError, "^reminder.none$"):
                make(day)
        st = at(date(2026, 12, 30))
        self.assertEqual((st["state"], st["level"]), ("due", 1))
        make(date(2026, 12, 30))
        self.assertEqual((issued[1]["level"], issued[1]["until"]), (1, "2027-01-11"))                        # 10 days on is a Saturday
        # January missing as well while the Mahnung for December runs: a reminder for January alone
        st = at(date(2027, 1, 12))
        self.assertEqual((st["state"], st["level"], due_months(st), [m["state"] for m in st["months"]]), ("due", 0, ["2027-01"], ["waiting", "due"]))
        # both due again: the next Mahnung names both
        make(date(2027, 1, 12))
        st = at(date(2027, 2, 1))
        self.assertEqual((st["level"], due_months(st), [x["level"] for x in issued]), (2, ["2026-12", "2027-01"], [0, 1, 0]))
        f = AR.figures(lz, st, AR.told(issued, "o1", "l1"), date(2027, 2, 1), {})
        self.assertEqual([x["level"] for x in f["earlier"]], [0, 1, 0])
        self.assertEqual(AR.figures(lz, st, AR.told(issued, "o1", "l1"), date(2027, 2, 1), {"months": ["2027-01"]})["level"], 1)
        # taken back (never sent): the stage before again; noted without a letter: counts like one
        issued[2]["void"] = "2027-01-13"
        self.assertEqual(due_months(at(date(2027, 1, 13))), ["2027-01"])
        issued[2] = dict(issued[2], void=None, by_hand=True)
        self.assertEqual(at(date(2027, 1, 13))["state"], "waiting")
        # paid: over by itself -- and what is missing later begins with a reminder again
        done = PAID + [pay(4, date(2027, 1, 14), 2856.0)]
        self.assertIsNone(at(date(2027, 1, 20), done))
        st = at(date(2027, 2, 9), done)
        self.assertEqual((due_months(st), st["level"], st["last"]), (["2027-02"], 0, None))
        # what cannot be read in the register counts for nothing
        self.assertEqual(AR.told([None, 1, {"kind": "rent_reminder"}, dict(issued[0], date="x"), dict(issued[0], months=None), dict(issued[0], level="1"),
                                  dict(issued[0], lease="l9"), dict(issued[0], kind="index_letter")], "o1", "l1"), [])
        self.assertEqual(AR.told({"a": 1}, "o1", "l1"), [])

    def test_the_hint_at_a_termination_only_past_the_laws_measure(self):
        lz = a_home()
        m = lambda month, open_, gross=1000.0: {"month": month, "open": open_, "gross": gross}
        for ms, want in (([m("2026-11", 1000)], None), ([m("2026-11", 500), m("2026-12", 500)], None),                 # one month's rent, not more
                         ([m("2026-11", 500), m("2026-12", 500.01)], "a"), ([m("2026-10", 1000), m("2026-12", 999.99)], None),     # not in a row, not two months' rent
                         ([m("2026-10", 1000), m("2026-12", 1000)], "b"), ([m("2026-09", 700), m("2026-10", 0), m("2026-11", 700), m("2026-12", 600)], "b"),
                         ([m("2026-08", 400), m("2026-10", 400), m("2026-12", 400)], None), ([], None)):
            got = AR.termination(lz, ms)
            self.assertEqual(got and got["clause"], want, ms)
        self.assertEqual(AR.termination(lz, [m("2026-11", 500), m("2026-12", 500.01)]), {"clause": "a", "months": ["2026-11", "2026-12"], "open": 1000.01, "home": True})
        # only what is missing for sure counts
        lz = a_lease()
        self.assertEqual(look([lz], PAID[:2], date(2026, 12, 7))[0]["reminder"]["termination"], None)
        self.assertEqual(look([lz], PAID[:2], date(2026, 12, 8))[0]["reminder"]["termination"]["clause"], "a")


class Letter(unittest.TestCase):
    MADE = date(2026, 12, 23)
    PROP = {"name": "Parkweg", "address": "Parkweg 10, 12345 Musterstadt"}

    def make(self, lz, txs, ask=None, issued=(), day=None, comp=None, **kw):
        day = day or self.MADE
        fig = AR.figures(lz, look([lz], txs, day, issued)[0]["reminder"], AR.told(list(issued), "o1", lz["id"]), day, ask or {})
        pdf = LT.reminder_letter(LT.company(COMPANY if comp is None else comp), lz, self.PROP, fig, day, **kw)
        self.assertEqual(overlaps(pages(pdf)), [])
        return fig, " ".join(text(pdf).split()), pdf

    def test_a_reminder_says_what_is_missing_and_nothing_more(self):
        lz = a_lease()
        _f, s, pdf = self.make(lz, PAID[:2] + [pay(4, date(2026, 12, 2), 1928.0)])
        self.assertEqual(len(pages(pdf)), 1)
        for want in ("Beispiel Handel GmbH Handelsweg 5 54321 Beispielstadt", "Musterstadt, 23. Dezember 2026", "Zahlungserinnerung Bezug: Mietvertrag vom 01.03.2026 (Beginn September 2026)",
                     "Objekt: Parkweg 10, 12345 Musterstadt", "Mieteinheiten: Laden EG", "dass wir die folgende Miete nicht vollständig erhalten haben",
                     "Zahlungseingänge bis zum 22.12.2026 sind berücksichtigt",              # (asked on the 23rd at seven: the day before is whole)
                     "Monat Fällig am Miete Gezahlt Offen", "Dezember 2026 03.12.2026 1.428,00 EUR 500,00 EUR 928,00 EUR",
                     "Offene Miete 928,00 EUR", "einschließlich der vereinbarten Betriebskostenvorauszahlungen und der Umsatzsteuer",
                     "Bitte überweisen Sie 928,00 EUR bis zum 07.01.2027 auf unser Konto DE02 1001 0010 0006 8201 01 (Musterbank) mit dem Verwendungszweck „Miete 12/2026“",
                     "keine Stundung", "Falls Sie bereits gezahlt haben, betrachten Sie dieses Schreiben bitte als gegenstandslos", "Mit freundlichen Grüßen"):
            self.assertIn(want, s)
        for never in NEVER + ("Zinsen", "Mahnung", "Verzug", "Pauschale", "Porto", LT.INDEX_PREVIEW):
            self.assertNotIn(never, s)
        self.assertIn(LT.INDEX_PREVIEW + ": Zahlungserinnerung", self.make(lz, PAID, preview=True)[1])

    def test_a_mahnung_names_the_letters_before_and_what_was_asked_for(self):
        lz, issued = a_lease(), []
        first = AR.figures(lz, look([lz], PAID[:2], date(2026, 12, 9))[0]["reminder"], [], date(2026, 12, 9), {})
        issued.append(entry(lz, first, date(2026, 12, 9)))
        day = date(2026, 12, 30)
        f, s, _ = self.make(lz, PAID[:2], {"interest": "business", "flat": True}, issued, day)
        for want in ("Mahnung Bezug:", "trotz unserer Zahlungserinnerung vom 09.12.2026 haben wir die folgenden Mieten nicht erhalten. Zahlungseingänge",
                     "Offene Miete 2.856,00 EUR", "nach § 288 Abs. 2 BGB 9 Prozentpunkte über dem Basiszinssatz", "§ 286 Abs. 2 Nr. 1 BGB",
                     "11/2026 1.428,00 EUR 05.11.2026 – 30.12.2026 56 10,52 % 23,05 EUR", "12/2026 1.428,00 EUR 04.12.2026 – 30.12.2026 27 10,52 % 11,11 EUR",
                     "Zinsen 34,16 EUR", "Pauschale nach § 288 Abs. 5 BGB 40,00 EUR", "Gesamtbetrag 2.930,16 EUR", "Bitte überweisen Sie 2.930,16 EUR bis zum 11.01.2027",
                     "„Miete 11/2026, 12/2026“"):
            self.assertIn(want, s)
        self.assertEqual((f["interest"], f["total"]), (34.16, 2930.16))
        for never in NEVER:
            self.assertNotIn(never, s)
        issued.append(entry(lz, f, day))
        _f, s, _ = self.make(lz, PAID[:2], {"costs": 5.65}, issued, date(2027, 1, 15))
        for want in ("2. Mahnung", "trotz unserer Zahlungserinnerung vom 09.12.2026 und unserer Mahnung vom 30.12.2026 haben wir die Mieten für November 2026 und Dezember 2026 nicht "
                     "erhalten. Außerdem ist die Miete für Januar 2027 nicht eingegangen.", "Auslagen für Porto und Papier 5,65 EUR"):
            self.assertIn(want, s)
        self.assertNotIn("Zinsen", s)
        # reminded by phone: no letter is claimed; a month never named and paid in part is said apart
        by_hand = [dict(issued[0], by_hand=True, months=issued[0]["months"][:1])]
        _f, s, _ = self.make(lz, PAID[:2] + [pay(4, date(2026, 12, 2), 28.0, purpose="Miete 12/2026")], {}, by_hand, day)
        self.assertIn("Mahnung Bezug:", s)
        self.assertIn("trotz unserer Erinnerung vom 09.12.2026 haben wir die Miete für November 2026 nicht erhalten. Außerdem ist die Miete für Dezember 2026 nicht "
                      "vollständig eingegangen. Zahlungseingänge bis zum 29.12.2026 sind berücksichtigt.", s)
        self.assertNotIn("Schreiben (", s)
        # a home: 5 points, no VAT named
        _f, s, _ = self.make(a_home(payers=[{"iban": PAYER}]), PAID[:2], {"interest": "consumer"})
        self.assertIn("nach § 288 Abs. 1 BGB 5 Prozentpunkte über dem Basiszinssatz", s)
        self.assertIn("Betriebskostenvorauszahlungen und Heizkostenvorauszahlungen", s)
        self.assertNotIn("Umsatzsteuer", s)

    def test_what_a_letter_needs(self):
        for lz, comp, what in ((a_lease(), dict(COMPANY, street=""), "company"), (a_lease(), dict(COMPANY, iban=""), "iban"), (a_lease(address=""), COMPANY, "recipient")):
            with self.assertRaisesRegex(ValueError, "^reminder.%s$" % what):
                self.make(lz, PAID, comp=comp)
        self.make(a_lease(), PAID, comp=dict(COMPANY, tax_number=""))                                        # (no invoice: no tax number asked)
        long = {"month": "2025-01", "due": "2025-01-07", "gross": 1428.0, "paid": 0.0, "open": 1428.0}
        self.assertEqual(AR.purpose([leases.add_months("2025-01", k) for k in range(12)])[:25], "Miete 01/2025, 02/2025, 0")
        self.assertEqual(AR.purpose([leases.add_months(long["month"], k) for k in range(13)]), "Mietrückstand 01/2025 bis 01/2026")


class Service(T._AppBase):
    """The service on 4 November 2026 (T.TODAY), the bank asked the same day: a home whose October is 400.00 of 950.00, a shop of
    the same area whose September and October are missing. The rent comes into the area's account (Stadtbank Kontokorrent)."""
    BANK = "DE02701500000000594937"
    LETTERHEAD = dict(COMPANY, iban=BANK)

    def setUp(self):
        super().setUp()
        for m in (8, 9):
            self.book(date(2026, m, 2), 950.0, PAYER, "Miete")
        self.book(date(2026, 10, 2), 400.0, PAYER, "Miete Oktober")
        self.book(date(2026, 8, 3), 2558.5, OTHER, "Miete 08/2026")
        self.login(); self.run_and_wait()
        self.area = F.uid("ga")
        cfg = json.loads(json.dumps(self.app.config))
        cfg["areas"] = [dict(b, letterhead=self.LETTERHEAD) if b.get("id") == self.area else b for b in cfg["areas"]]
        both = {"start": "2026-08"}
        cfg["real_estate"] = [{"id": "o1", "name": "Parkweg", "area": self.area, "address": "Parkweg 10, 12345 Musterstadt", "leases": [
            a_home(id="w1", rents=[{"from": "2026-08", "net": 800, "utilities": 150, "reason": "start"}], payers=[{"iban": PAYER}], **both),
            a_lease(id="g1", rents=[{"from": "2026-08", "net": 2000, "utilities": 150, "reason": "start"}], payers=[{"iban": OTHER}], **both)]}]
        home = tempfile.mkdtemp(prefix="kontor-home-"); self.addCleanup(shutil.rmtree, home, True)
        env = mock.patch.dict(os.environ, {"HOME": home}); env.start(); self.addCleanup(env.stop)
        self.folder = os.path.join(home, "Documents", "Kontor-Belege")              # (a linked file is handed out from the home folder only)
        cfg["receipts"] = dict(cfg.get("receipts") or {}, folder=self.folder)
        self.app.save_config(cfg)

    @staticmethod
    def book(day, amount, iban, purpose="", name="Zahler", acc="ga.kk"):
        T.MockBridge.state["txs"].append(F.tx(acc, day, amount, name, purpose, "", iban))

    def files(self):
        return sorted(os.path.join(d, f) for d, _, fs in os.walk(self.folder) for f in fs)

    def state(self, lid="w1"):
        code, r = self.call("/api/properties/invoices?id=o1")
        self.assertEqual(code, 200, r)
        return r["leases"][lid]["reminder"]

    def make(self, lid="w1", **more):
        return self.call("/api/properties/reminder", dict({"id": "o1", "lease_id": lid}, **more))

    def report(self, lid="w1"):
        self.wait_report()
        rep = core.build_report(self.app.store, self.app.ledger, self.app.config, {}, T.TODAY, [])
        return next(x for x in rep["leases"]["o1"] if x["id"] == lid)["reminder"]

    def test_seen_first_made_after_the_click_kept_linked_never_sent(self):
        st = self.state()
        self.assertEqual((st["state"], st["why"], st["error"], st["open"], st["level"], st["until"], st["candidates"]), ("due", "", "", 550.0, 0, "2026-11-19", []))
        self.assertEqual([a["name"] for a in st["accounts"]], ["Stadtbank Kontokorrent"])
        self.assertEqual(st["as_of"][:10], "2026-11-04")
        self.assertEqual(self.report()["open"], 550.0)                                                       # the report says the same (Offen)
        # a preview: marked, nothing written or kept
        code, data, _h = self.call("/api/properties/reminder.pdf?id=o1&lease=w1&months=2026-10&until=2026-11-20&interest=consumer&costs=1.8&flat=", raw=True)
        self.assertEqual(code, 200, data[:300])
        s = " ".join(text(data).split())
        # 550.00 from 6 October to 4 November, 30 days at 6.52 %: 2.95
        for want in (LT.INDEX_PREVIEW, "Erika Beispiel", "400,00 EUR 550,00 EUR", "Zinsen 2,95 EUR", "1,80 EUR", "Gesamtbetrag 554,75 EUR", "20.11.2026"):
            self.assertIn(want, s)
        self.assertEqual((self.app.letters_issued(), self.files()), ([], []))
        # made
        code, r = self.make(months=["2026-10"], until="2026-11-20", interest="none", costs=0, flat=False, seen=[], open=550.0)
        self.assertEqual(code, 200, r)
        e = r["letter"]
        self.assertEqual((e["kind"], e["number"], e["level"], e["until"], e["open"], e["total"], e["months"]),
                         ("rent_reminder", "", 0, "2026-11-20", 550.0, 550.0, [{"month": "2026-10", "open": 550.0}]))
        self.assertTrue(e["file"].startswith(os.path.join(self.folder, "Export", "Dokumente") + os.sep))
        self.assertTrue(os.path.basename(e["file"]).startswith("Zahlungserinnerung 2026-11-04 Erika Beispiel"))
        self.assertEqual((self.files(), oct(os.stat(e["file"]).st_mode & 0o777)), ([e["file"]], "0o600"))
        with open(e["file"], "rb") as f:
            s = " ".join(text(f.read()).split())
        self.assertNotIn(LT.INDEX_PREVIEW, s); self.assertIn("Bitte überweisen Sie 550,00 EUR bis zum 20.11.2026", s)
        doc = next(d for d in r["property"]["documents"] if d["path"] == e["file"])
        self.assertEqual(doc["title"], "Zahlungserinnerung vom 04.11.2026")
        self.assertEqual(self.call("/api/properties/file?id=o1&doc=" + doc["id"], raw=True)[0], 200)
        # the stage and its date at the lease, in the report too; no second one before its day has passed; no invoice number used
        st = r["leases"]["w1"]["reminder"]
        self.assertEqual((st["state"], st["last"]["level"], st["last"]["date"], st["last"]["until"], st["last"]["file"]), ("waiting", 0, "2026-11-04", "2026-11-20", e["file"]))
        self.assertEqual(self.report()["state"], "waiting")
        code, r = self.make(open=550.0)
        self.assertEqual((code, r["error"]), (400, tr("rr_err_none")))
        self.assertEqual(LT.next_number("MV", 2026, self.app.letter_numbers(self.folder)), "MV-2026-01")
        # not sent after all: taken back, the file stays; only the last one, only once
        self.assertEqual(self.make(undo="r0")[0], 400)
        code, r = self.make(undo=st["last"]["id"])
        self.assertEqual(code, 200, r)
        self.assertEqual((r["leases"]["w1"]["reminder"]["state"], r["leases"]["w1"]["reminder"]["last"]), ("due", None))
        self.assertEqual(self.files(), [e["file"]])
        self.assertEqual(self.make(undo=st["last"]["id"])[1]["error"], tr("rr_err_undo"))
        # reminded by phone: noted, no letter; the other lease is untouched
        code, r = self.make(by_hand=True)
        self.assertEqual(code, 200, r)
        self.assertEqual((r["letter"]["by_hand"], r["letter"]["file"], r["letter"]["level"]), (True, "", 0))
        self.assertEqual((r["leases"]["w1"]["reminder"]["state"], r["leases"]["g1"]["reminder"]["state"]), ("waiting", "due"))
        self.assertEqual(self.files(), [e["file"]])

    def test_once_paid_nothing_left_to_remind_of(self):
        shown = self.state()["open"]
        self.book(date(2026, 11, 4), 200.0, PAYER, "Rest Oktober")                                          # a part arrives while the page is open
        self.run_and_wait()
        code, r = self.make(open=shown)
        self.assertEqual((code, r["error"]), (400, tr("rr_err_changed")))                                     # another sum than the one shown: no letter
        self.assertEqual(self.state()["open"], 350.0)
        self.assertEqual(self.make(open=350.0)[0], 200)
        self.assertEqual(self.report()["state"], "waiting")
        self.book(date(2026, 11, 4), 350.0, PAYER, "Rest Oktober")
        self.run_and_wait()
        self.assertIsNone(self.state()); self.assertIsNone(self.report())                                      # over by itself
        self.assertEqual(self.make(open=350.0)[1]["error"], tr("rr_err_none"))
        self.assertEqual(self.call("/api/properties/reminder.pdf?id=o1&lease=w1", raw=True)[0], 400)
        self.assertEqual(self.make(by_hand=True)[1]["error"], tr("rr_err_none"))
        self.assertEqual((len(self.app.letters_issued()), len(self.files())), (1, 1))
        self.assertEqual(self.state("g1")["open"], 5117.0)                                                     # (the shop's own account)

    def test_a_payment_that_might_be_it_is_looked_at_first(self):
        self.book(date(2026, 10, 12), 550.0, STRANGER, "Ueberweisung", "Unbekannt")
        self.run_and_wait()
        [c] = self.state()["candidates"]
        self.assertEqual((c["amount"], c["why"], c["account"], c["date"]), (550.0, "amount", "Stadtbank Kontokorrent", "2026-10-12"))
        for seen in (None, [], [c["id"] + 1], "x", {"a": 1}):
            code, r = self.make(open=550.0, seen=seen)
            self.assertEqual((code, r["error"]), (400, tr("rr_err_seen")), seen)
        self.assertEqual((self.app.letters_issued(), self.files()), ([], []))
        self.assertEqual(self.call("/api/properties/reminder.pdf?id=o1&lease=w1", raw=True)[0], 200)          # (a look is free)
        self.assertEqual(self.make(open=550.0, seen=[c["id"]])[0], 200)

    def test_a_base_rate_kontor_does_not_hold_is_asked_for_once(self):
        """The base rate of July 2026 not in the program yet: the form asks for it, the letter reckons with what was entered, the
        next one (of another tenant) brings it along; empty: no interest for those days; held by the program meanwhile: that one."""
        self.assertNotIn("rates", self.state())                                                             # (known: nothing to enter)
        rates = lambda lid: [(x["from"], x["rate"]) for x in self.state(lid)["rates"]]
        said = lambda q: " ".join(text(self.call("/api/properties/reminder.pdf?id=o1&lease=w1&interest=consumer" + q, raw=True)[1]).split())
        with mock.patch.object(AR, "BASE_RATES", (("2025-07-01", "1.27"), ("2026-01-01", "1.27"))):
            self.assertEqual((rates("w1"), rates("g1")), ([("2026-07-01", None)], [("2026-07-01", None)]))
            self.assertNotIn("Verzugszinsen", said(""))
            self.assertIn("Verzugszinsen bis 04.11.2026 2,95 EUR", said("&rates=2026-07-01:1.52"))
            for bad in ("2026-07-01:x", "2026-07-01", "2026-07-01:30", "2027-01-01:2", "2026-07-01:nan", ":", ","):
                self.assertEqual(self.call("/api/properties/reminder.pdf?id=o1&lease=w1&interest=consumer&rates=" + bad, raw=True)[0], 400, bad)
            code, r = self.make(open=550.0, interest="consumer", rates={"2026-07-01": 99})
            self.assertEqual((code, r["error"], self.app.letters_issued()), (400, tr("rr_err_rate"), []))
            code, r = self.make(open=550.0, interest="none", rates={"2026-07-01": 1.52})                      # (no interest: nothing rests on it)
            self.assertEqual((code, "base_rates" in r["letter"]), (200, False), r)
            self.assertEqual(self.make(undo=r["letter"]["id"])[0], 200)
            code, r = self.make(open=550.0, interest="consumer", rates={"2026-07-01": 1.52})
            self.assertEqual((code, r["letter"]["interest"], r["letter"]["total"], r["letter"]["base_rates"]), (200, 2.95, 552.95, {"2026-07-01": 1.52}), r)
            self.assertEqual(rates("g1"), [("2026-07-01", 1.52)])
            # a register from elsewhere: what is no base rate is not offered
            kept = self.app.store.load("letters.json", {})
            for junk in ({"2026-07-01": "x"}, {"2026-07-01": 99}, {"x": 1}, ["2026-07-01"], None):
                self.app.store.save("letters.json", {"issued": kept["issued"] + [{"kind": "rent_reminder", "base_rates": junk}]})
                self.assertEqual(rates("g1"), [("2026-07-01", 1.52)], junk)
            self.app.store.save("letters.json", kept)
        self.assertNotIn("rates", self.state("g1"))
        code, r = self.make("g1", open=5117.0, interest="business", rates={"2026-07-01": 9.99})
        self.assertEqual((code, "base_rates" in r["letter"]), (200, False), r)
        with mock.patch.object(AR, "BASE_RATES", (("2026-07-01", "1.52"),)):
            self.assertEqual(self.app.base_rates_told(), {})

    def test_what_cannot_be_made_makes_nothing_and_says_why(self):
        for body, want, words in (({"id": "o9"}, 404, ""), ({"lease_id": "l9"}, 404, ""), ({"id": ["o1"], "lease_id": {"a": 1}}, 404, ""),
                                  ({"open": 550.0, "months": ["2026-08"]}, 400, "months"), ({"open": 550.0, "months": []}, 400, "months"),
                                  ({"open": 550.0, "until": "2026-11-05"}, 400, "until"), ({"open": 550.0, "interest": "business"}, 400, "business"),
                                  ({"open": 550.0, "flat": True}, 400, "flat"), ({"open": 550.0, "costs": 26}, 400, "costs"), ({}, 400, "changed"),
                                  ({"open": True}, 400, "changed"), ({"open": "550"}, 400, "changed"), ({"undo": "r1"}, 400, "undo"), ({"undo": ["r1"]}, 400, "undo")):
            with self.subTest(body=body):
                code, r = self.make(**body)
                self.assertEqual(code, want, r)
                if words:
                    self.assertEqual(r["error"], tr("rr_err_" + words))
        for q in ("months=2026-08", "costs=abc", "interest=9", "until=morgen", "flat=1"):
            self.assertEqual(self.call("/api/properties/reminder.pdf?id=o1&lease=w1&" + q, raw=True)[0], 400, q)
        # the letterhead lacks the account, or the lease the address: said on the card before any click
        cfg = json.loads(json.dumps(self.app.config))
        next(b for b in cfg["areas"] if b.get("id") == self.area)["letterhead"] = dict(self.LETTERHEAD, iban="", account="")
        self.app.save_config(cfg)
        self.assertEqual(self.state()["error"], tr("rr_err_iban")); self.assertEqual(self.make(open=550.0)[1]["error"], tr("rr_err_iban"))
        cfg = json.loads(json.dumps(self.app.config))
        next(b for b in cfg["areas"] if b.get("id") == self.area)["letterhead"] = self.LETTERHEAD
        cfg["real_estate"][0]["leases"][0]["address"] = ""
        self.app.save_config(cfg)
        self.assertEqual(self.state()["error"], tr("rr_err_recipient")); self.assertEqual(self.make(open=550.0)[1]["error"], tr("rr_err_recipient"))
        # the bank asked too long ago
        with mock.patch.object(T, "TODAY", date(2026, 11, 9)):
            self.assertEqual(self.state()["error"], tr("rr_err_stale")); self.assertEqual(self.make(open=550.0)[1]["error"], tr("rr_err_stale"))
        self.assertEqual((self.app.letters_issued(), self.files()), ([], []))
        # a register that cannot be read, a folder that cannot be written: no letter half made
        with mock.patch.object(self.app.store, "update", side_effect=OSError("voll")):
            self.assertGreaterEqual(self.make("g1", open=5117.0)[0], 400)
        self.assertEqual(self.files(), [])

    def test_a_backup_brings_the_stages_back(self):
        self.assertEqual(self.make(open=550.0)[0], 200)
        self.assertEqual(self.make("g1", by_hand=True)[0], 200)
        data = self.app.store.load("letters.json", {})
        # a backup made now, then all of it lost: read back, both leases wait again, the same letter shown
        was = {k: self.state(k) for k in ("w1", "g1")}
        backup = {"config": json.loads(json.dumps(self.app.config)), "letters": json.loads(json.dumps(data))}
        self.app.store.save("letters.json", {"issued": []})
        self.assertEqual([self.state(k)["state"] for k in was], ["due", "due"])
        MS.restore_backup(self.app, backup)
        self.assertEqual({k: self.state(k) for k in was}, was)
        self.assertEqual([x["state"] for x in was.values()], ["waiting", "waiting"])
        self.assertTrue(MS._letters_form(data))
        for bad in (dict(data, issued=[dict(data["issued"][0], months="x")]), dict(data, issued=[dict(data["issued"][0], level="1")])):
            self.assertFalse(MS._letters_form(bad))

    def test_the_letter_shown_is_the_one_taken_back(self):
        """Reminded of October, then of November; November paid: the card shows October's letter, and that one can be taken back."""
        self.assertEqual(self.make("g1", open=5117.0, months=["2026-09"])[1]["error"], tr("rr_err_changed"))
        self.assertEqual(self.make("g1", open=2558.5, months=["2026-09"])[0], 200)
        self.assertEqual(self.make("g1", open=2558.5, months=["2026-10"])[0], 200)
        first, second = [x["id"] for x in self.app.letters_issued()]
        self.assertEqual(self.state("g1")["last"]["id"], second)
        self.book(date(2026, 11, 4), 2558.5, OTHER, "Miete 10/2026"); self.run_and_wait()
        self.assertEqual(self.state("g1")["last"]["id"], first)
        code, r = self.make("g1", undo=first)
        self.assertEqual(code, 200, r)
        self.assertEqual((r["leases"]["g1"]["reminder"]["state"], r["leases"]["g1"]["reminder"]["last"]), ("due", None))

    def test_interest_and_costs_paid_are_no_rent(self):
        """The tenant pays exactly what the letter asked for, interest and costs in it: the month is paid, nothing of it counts for
        the next one -- in the account of the lease, its service charges and the reminder."""
        self.assertEqual(self.make(open=550.0, interest="consumer", costs=1.8)[0], 200)
        x = self.app.letters_issued()[0]
        self.assertEqual((x["open"], x["interest"], x["costs"], x["total"]), (550.0, 2.95, 1.8, 554.75))
        self.book(date(2026, 11, 4), 554.75, PAYER, "Miete 10/2026"); self.run_and_wait()
        self.assertIsNone(self.state())
        rep = core.build_report(self.app.store, self.app.ledger, self.app.config, {}, T.TODAY, [], None)
        row = next(r for r in core.lease_rows(self.app.ledger, self.app.config, core.bereiche_for(self.app.ledger, self.app.config), T.TODAY, {},
                                              self.app.letters_issued())["o1"] if r["id"] == "w1")
        self.assertEqual({m["month"]: (m["paid"], m["open"]) for m in row["months"]}["2026-10"], (950.0, 0.0))
        self.assertEqual({m["month"]: (m["paid"], m["open"]) for m in row["months"]}["2026-11"], (0.0, 950.0))
        self.assertEqual((row["credit"], row["aside"]), (0.0, [{"id": row["aside"][0]["id"], "why": "extra", "amount": 4.75}]))
        self.assertEqual(next(r for r in rep["leases"]["o1"] if r["id"] == "w1")["months"], row["months"])
        im = self.app.config["real_estate"][0]
        self.assertEqual(MS.charges_paid(self.app, im, MS.property_leases(im), "2026-08")["w1"], {"2026-08": 950.0, "2026-09": 950.0, "2026-10": 950.0, "2026-11": 0.0})

    def test_interest_and_costs_paid_hold_no_vat(self):
        """The same with VAT: 2,150.00 net a month and 408.50 on it. September asked for with interest and costs, paid in November: the
        return, the property's account, its rows for the planning, plan against actual and the form for letting hold the VAT of
        the rent alone -- by what was agreed as by what was paid; the letter taken back: all of it is a sale again."""
        area = self.app.config["real_estate"][0]["area"]
        self.assertEqual(self.make("g1", months=["2026-09"], open=2558.5, interest="business", costs=1.8)[0], 200)
        x = self.app.letters_issued()[0]
        extra = round(x["interest"] + x["costs"] + (x.get("flat") or 0), 2)
        self.assertTrue(extra > 1.8 and x["total"] == round(2558.5 + extra, 2), x)
        self.book(date(2026, 11, 4), x["total"], OTHER, "Miete 09/2026"); self.run_and_wait()
        n = next(t.id for t in self.app.ledger.txs if t.amount == x["total"])
        cat = "Vermietung\\Eckhaus\\Miete"
        for t in T.MockBridge.state["txs"]:
            if t["amount"] in (2558.5, x["total"]):
                t["categoryPath"] = cat
        sales = {}
        for basis in ("soll", "ist"):
            cfg = copy.deepcopy(self.app.config)
            cfg["real_estate"][0].update(category=cat.rsplit("\\", 1)[0], in_planning=True)
            cfg["tax"].update(vat={area: {"mode": "monthly", "basis": basis}}, vat_rates={cat.replace("\\", " / "): "out:19"})
            self.app.save_config(cfg); self.run_and_wait()
            for sale in (False, True):                                             # (last: the letter taken back)
                if sale:
                    kept = json.loads(json.dumps(self.app.store.load("letters.json", {})))
                    self.app.store.save("letters.json", {"issued": [dict(y, void="2026-11-04") for y in kept["issued"]]})
                free = 0.0 if sale else extra
                held = round(x["total"] - (round((x["total"] - free) / 1.19, 2) + free), 2)
                p = next(p for p in MS.vat_return(self.app, area, 2026)["periods"] if p["key"] == "2026-11")
                self.assertEqual([(b["id"], b["amount"]) for b in p["beside"]], [] if sale else [(n, extra)], (basis, sale))
                sales[basis, sale] = p["exact"]["81"]
                rep = core.build_report(self.app.store, self.app.ledger, self.app.config, {}, T.TODAY, [], None)
                rent = next(z for s in rep["areas"][area]["cashflow"]["sections"] for z in s["rows"] if s["name"] == "income" and z.get("property_name"))
                months = [m for m in rent["vat_in"] if m != "2026-11"]
                self.assertEqual((rent["vat_in"]["2026-11"], {rent["vat_in"][m] for m in months}), (held, {408.5} if months else set()), (basis, sale))
                acc = next(e for e in rep["real_estate"] if e["id"] == "o1")["account"]
                year = next(v for (y, kind), v in test_worlds.year_table(acc).items() if y == 2026 and kind != "plan")
                self.assertEqual(year["vat"], round(held + 408.5 * len(months), 2), (basis, sale))
                form = MS.rental_forms(self.app, area, 2026)["objects"][0]
                self.assertEqual(next(r["amount"] for r in form["rows"] if r["row"] == "vat_in"), round(held + 408.5 * len(months), 2), (basis, sale))
            self.app.store.save("letters.json", kept)
        # (by what was paid: the interest and costs are a sale once the letter is taken back -- the area's other sales are the same)
        self.assertEqual(round(sales["ist", True] - sales["ist", False], 2), round(round(x["total"] / 1.19, 2) - 2150.0, 2))

    def test_never_in_the_demo(self):
        self.assertIn("/api/properties/reminder", MS.DEMO_NEVER)
        self.assertIn("/api/properties/reminder.pdf", MS.DEMO_GET)
        self.assertFalse(MS.demo_allowed("POST", "/api/properties/reminder", {}))

    def test_from_an_added_iphone_only_confirmed_with_face_id(self):
        self.assertNotIn("/api/properties/reminder", MS.CONFIRM_FREE)

    def test_the_lines_the_page_shows_exist_in_both_languages(self):
        for k in ["rr_err_" + x for x in ("none", "payers", "area", "offline", "stale", "letter_account", "company", "iban", "recipient", "months", "seen", "until",
                                         "interest", "business", "rate", "costs", "flat", "changed", "undo")] + ["rr_err_offline_s", "rr_doc_titel_s", "rr_doc_art"] + \
                ["rr_why_" + x for x in ("pending", "elsewhere", "other", "name", "amount", "rent", "ahead", "older", "deposit", "charges", "shared", "lease")] + ["rr_daneben_asked", "rr_daneben_first"] + ["rr_zinsen_" + x for x in AR.INTEREST] + ["rr_kuendigung_a", "rr_kuendigung_b"]:
            self.assertNotEqual(tr(k), k)
        self.assertEqual(LT.stage(0), tr("rr_stage_0")); self.assertEqual(LT.stage(1), tr("rr_stage_1")); self.assertEqual(LT.stage(3), tr("rr_stage_n").replace("{0}", "3"))


class WhosePayment(unittest.TestCase):
    """A payment that stands with another lease, in another account or as something else, yet is this one's rent: counted here, or
    shown before the letter."""
    DAY = date(2026, 12, 23)

    def whys(self, ls, txs, day=None, issued=(), **kw):
        """Per lease (tenant): None, or (state, why, open, {payment: why it is shown})."""
        out = {}
        for r in look(ls, txs, day or self.DAY, issued, **kw):
            st = r["reminder"]
            out[r["tenant"]] = st and (st["state"], st["why"], st["open"], {c["id"]: c["why"] for c in st["candidates"]})
        return out

    @staticmethod
    def rents(net, frm="2026-09"):
        return [{"from": frm, "net": net, "reason": "start"}]

    def two(self, a=500, b=500, **more):
        """Two tenants whose rent the same office pays."""
        return [a_home(id="l1", tenant="Anna Muster", units=[{"name": "Wohnung 1", "kind": "housing"}], rents=self.rents(a), **more),
                a_home(id="l2", tenant="Ben Beispiel", units=[{"name": "Wohnung 2", "kind": "housing"}], rents=self.rents(b), **more)]

    def office(self, months, a=500, b=500, text="Miete %s %02d/2026"):
        return [pay(10 * m + n, date(2026, m, 1), x, name="Amt Musterstadt", purpose=text % (who, m) if "%" in text else text)
                for m in months for n, (who, x) in enumerate((("Anna Muster", a), ("Ben Beispiel", b)))]

    def test_a_payer_of_two_tenants_says_whose_rent_it_is(self):
        paid = self.office((9, 10, 11))
        for said in ("Miete Ben Beispiel 12/2026", "Ben Beispiel", "BEISPIEL BEN MIETE DEZ", "Wohnung 2 Miete 12/2026"):
            got = self.whys(self.two(), paid + [pay(900, date(2026, 12, 1), 500.0, name="Amt Musterstadt", purpose=said)])
            self.assertEqual(got, {"Anna Muster": ("due", "", 500.0, {}), "Ben Beispiel": None}, said)
        # the sender's own name in the text says nothing: Anna pays for both, Ben's rent is told by its amount
        paid = [pay(10 * m + n, date(2026, m, 1), x, name="Anna Muster", purpose="Anna Muster Miete") for m in (9, 10, 11) for n, x in enumerate((500, 300))]
        got = self.whys(self.two(b=300), paid + [pay(900, date(2026, 12, 1), 300.0, name="Anna Muster", purpose="Anna Muster Miete")])
        self.assertEqual(got, {"Anna Muster": ("due", "", 500.0, {}), "Ben Beispiel": None})

    def test_another_tenant_who_paid_this_rent_too_is_found(self):
        """Both rents in one payment, this tenant's name in another one's text; a deposit paid long before the lease began."""
        two = self.two(b=700)
        two[0]["payers"], two[1]["payers"] = [{"iban": PAYER, "name": ""}], [{"iban": OTHER, "name": ""}]
        paid = [pay(10 * m + n, date(2026, m, 1), x, iban) for m in (9, 10, 11) for n, (x, iban) in enumerate(((500.0, PAYER), (700.0, OTHER)))]
        for amount, said, why in ((1200.0, "Dezember", "lease"), (650.0, "für Anna Muster", "name"), (700.0, "Dezember", None)):
            got = self.whys(two, paid + [pay(900, date(2026, 12, 1), amount, OTHER, purpose=said)])
            self.assertEqual(got["Anna Muster"], ("due", "", 500.0, {900: why} if why else {}), said)
        lz = a_home(start="2026-12", rents=self.rents(500, "2026-12"), deposit=1500)
        got = self.whys([lz], [pay(900, date(2026, 10, 1), 1500.0, purpose="Kaution")])
        self.assertEqual(got, {"Erika Beispiel": ("due", "", 500.0, {900: "deposit"})})

    def test_what_the_payer_in_common_paid_for_the_other_is_shown_where_it_may_be_this_ones(self):
        # no text at all, one of two equal rents missing: it went to the first, shown at the second
        paid = self.office((9, 10, 11), text="Miete")
        got = self.whys(self.two(), paid + [pay(900, date(2026, 12, 1), 500.0, name="Amt Musterstadt", purpose="Miete")])
        self.assertEqual(got, {"Anna Muster": None, "Ben Beispiel": ("due", "", 500.0, {900: "shared"})})
        # a part of Ben's from the office, the rest from himself; Anna's December missing
        ls = self.two(b=600)
        ls[1]["payers"].append({"iban": OTHER, "name": ""})
        for his, want in ((1, {"Anna Muster": ("due", "", 500.0, {}), "Ben Beispiel": None}), (2, None)):
            paid = [x for m in (9, 10, 11, 12) for x in ([pay(10 * m, date(2026, m, 1), 500.0, purpose="Miete")] if m < 12 else []) +
                    [pay(10 * m + 1, date(2026, m, 1), 450.0, purpose="Miete"), pay(10 * m + 2, date(2026, m, his), 150.0, OTHER, purpose="Miete")]]
            got = self.whys(ls, paid)
            if want:                                              # (what Ben pays himself is certain: the office's 450 is the rest of his)
                self.assertEqual(got, want)
            else:                                                 # (he pays a day later: 500 of Anna's open, taken for Ben's in part -- there the office's 450 is shown)
                self.assertEqual((got["Anna Muster"][2] + got["Ben Beispiel"][2], got["Ben Beispiel"][3]), (500.0, {121: "shared"}))

    def test_whose_rent_it_is_where_only_one_of_two_tenants_is_named(self):
        """Ben's payments name him, Anna's only say "Miete": those are hers, whoever stands first and whichever comes first that
        day; what is missing is Ben's -- the one of December without a name shown, as it may be his."""
        for order in (1, -1):
            for ben_first in (0, 1):
                ls = [dict(x, id="l%d" % n) for n, x in enumerate(self.two()[::order])]
                paid = [pay(10 * m + (n ^ ben_first), date(2026, m, 1), 500.0, name="Amt Musterstadt", purpose=("Miete", "Miete Ben Beispiel")[n]) for m in (9, 10, 11, 12) for n in (0, 1)]
                rows = {r["tenant"]: [(m["paid"], m["by"]) for m in r["months"]] for r in look(ls, paid, self.DAY)}
                want = [(500.0, "2026-%02d-01" % m) for m in (9, 10, 11, 12)]
                self.assertEqual(rows, {"Anna Muster": want, "Ben Beispiel": want})
                got = self.whys(ls, [x for x in paid if x[0] != 121 - ben_first])
                self.assertEqual(got, {"Anna Muster": None, "Ben Beispiel": ("due", "", 500.0, {120 + ben_first: "shared"})}, (order, ben_first))
        # nothing named, a month of each missing: the office's payment that made up the older one is shown at the other
        one = dict(name="Amt Musterstadt", purpose="Miete")
        got = self.whys(self.two(), [pay(1, date(2026, 9, 1), 500.0, **one), pay(2, date(2026, 9, 1), 500.0, **one), pay(3, date(2026, 10, 1), 500.0, **one),
                                     pay(4, date(2026, 11, 2), 500.0, **one)], date(2026, 11, 20))
        self.assertEqual({k: (x[2], x[3]) for k, x in got.items()}, {"Anna Muster": (500.0, {4: "shared"}), "Ben Beispiel": (500.0, {3: "shared"})})

    def test_a_name_or_room_in_another_ones(self):
        """ "Wohnung 12" is not "Wohnung 1", "Muster Handel GmbH" not "Muster GmbH" -- whichever stands first."""
        flats = lambda a, b: [a_home(id="l%d" % n, tenant=x, units=[{"name": u, "kind": "housing"}], rents=self.rents(500)) for n, (x, u) in enumerate((a, b))]
        firms = lambda a, b: [a_lease(id="l%d" % n, tenant=x, units=[{"name": "Laden %d" % n, "kind": "commercial"}]) for n, x in enumerate((a, b))]
        for make, net, one, other, said in ((flats, 500.0, ("Anna Muster", "Wohnung 1"), ("Ben Beispiel", "Wohnung 12"), lambda x: x[1]), (firms, 1428.0, "Muster GmbH", "Muster Handel GmbH", lambda x: x)):
            for a, b in ((one, other), (other, one)):
                paid = [pay(10 * m + n, date(2026, m, 1), net, name="Konzern AG", purpose="Miete %s" % said(x)) for m in (9, 10, 11, 12) for n, x in enumerate((a, b))]
                self.assertEqual(set(self.whys(make(a, b), paid).values()), {None})
                for n, x in enumerate((a, b)):
                    got = self.whys(make(a, b), [p for p in paid if p[0] != 120 + n])
                    tenant = x[0] if make is flats else x
                    self.assertEqual({k: v for k, v in got.items() if v}, {tenant: ("due", "", net, {})}, (a, b, n))

    def test_a_letters_sum_paid_for_one_of_two_tenants(self):
        """Both were asked for the same sum with postage; the office pays Ben's, by name: Anna's stays open. The 40 euros of a letter
        to the shop, and a parking space of 40 of the same payer: what is said to be the space's, or could be, is its rent."""
        ls, made = self.two(), date(2026, 12, 9)
        paid = self.office((9, 10, 11))
        asked = [entry(lz, AR.figures(lz, r["reminder"], [], made, {"costs": 3.5}), made, interest=0.0, costs=3.5, flat=0.0, total=503.5) for lz, r in zip(ls, look(ls, paid, made))]
        got = self.whys(ls, paid + [pay(900, date(2026, 12, 15), 503.5, name="Amt Musterstadt", purpose="Miete Ben Beispiel 12/2026")], date(2026, 12, 30), asked)
        self.assertEqual((got["Anna Muster"][2:], got["Ben Beispiel"]), ((500.0, {}), None))
        shop, park = a_lease(), a_lease(id="l2", units=[{"name": "Stellplatz 1", "kind": "parking"}], vat="exempt", rents=self.rents(40))
        paid = PAID + [pay(20 + m, date(2026, m, 2), 40.0, purpose="Stellplatz") for m in (9, 10, 11, 12)]
        fig = AR.figures(shop, look([shop, park], paid, made)[0]["reminder"], [], made, {"flat": True})
        e = entry(shop, fig, made, **{k: fig[k] for k in ("interest", "costs", "flat", "total")})
        for said in ("Stellplatz", "Stellplatz 1", "Miete", "Miete Stellplatz 01/2027", ""):
            rows = look([shop, park], paid + [pay(41, date(2026, 12, 14), 1428.0, purpose="Miete Laden 12/2026"), pay(40, date(2027, 1, 4), 40.0, purpose=said)], date(2027, 1, 14), [e])
            self.assertEqual([r["open"] for r in rows], [1428.0, 0.0], said)

    def test_interest_and_costs_paid_apart_are_no_rent(self):
        """The rent first, then the interest and postage with the very purpose the letter gave: nothing of it counts for January. The
        whole sum counts as the answer though its text names the letter's month as well -- not where it is two months' rent."""
        made = date(2026, 12, 9)
        fig = AR.figures(a_lease(), look([a_lease()], PAID, made)[0]["reminder"], [], made, {"costs": 3.5, "interest": "consumer"})
        extra = cents(fig["total"] - fig["open"])
        e = entry(a_lease(), fig, made, **{k: fig[k] for k in ("interest", "costs", "flat", "total")})
        months = lambda txs, letter: [m["paid"] for m in look([a_lease()], txs, date(2027, 1, 14), [letter])[0]["months"]][-3:]
        self.assertGreater(extra, 3.5)
        for said in ("Miete 12/2026", "Rest Miete 12/2026", "Verzugszinsen 12/2026", "Zinsen und Porto", "Dezember", ""):
            self.assertEqual(months(PAID + [pay(4, date(2026, 12, 14), 1428.0, purpose="Miete 12/2026"), pay(5, date(2026, 12, 16), extra, purpose=said)], e), [1428.0, 1428.0, 0.0], said)
        november = dict(e, months=[{"month": "2026-11", "open": 1428.0}])
        early = PAID[:2] + [pay(6, date(2026, 12, 2), 1428.0, purpose="Miete 12/2026")]
        for said in ("Miete 11/2026 Mahnung 12/2026", "Miete November, Mahnung vom 9. Dezember", "Miete November, Mahnung vom 09.12.2026", "Miete November Ihr Schreiben Dez 2026", "Mahnung vom 9. Dezember"):
            self.assertEqual(months(early + [pay(7, date(2026, 12, 14), fig["total"], purpose=said)], november), [1428.0, 1428.0, 0.0], said)

    def test_who_paid_everything_is_not_reminded_at_the_turn_of_the_year(self):
        """A text left as it was ("Miete 12/2024" in January as well), or that names the month the lease began: with the account
        looking back to January 2025 only, nothing is missing -- and the letter of one tenant changes nothing for another."""
        lz = a_home(start="2024-10", rents=self.rents(1000, "2024-10"))
        day = lambda k: leases.first_day(leases.add_months("2024-10", k)) + timedelta(days=1)
        for later in ("Miete", "month"):
            text = lambda k: "Miete 12/2024" if k in (2, 3) else "Miete %02d/%d" % ((9 + k) % 12 + 1, 2024 + (9 + k) // 12) if later == "month" else "Miete"
            paid = [pay(k, day(k), 1000.0, purpose=text(k)) for k in range(21)]
            for today in (date(2025, 12, 30), date(2026, 1, 12), date(2026, 6, 20)):
                row = look([lz], [p for p in paid if p[2] <= today], today)[0]
                self.assertEqual((row["reminder"], row["open"]), (None, 0.0), (later, today))
        contract = [pay(k, day(k), 2000.0 if k == 5 else 1000.0, purpose="Mietvertrag 10/2024 Miete %02d/%d" % ((9 + k) % 12 + 1, 2024 + (9 + k) // 12)) for k in range(17) if k != 4]
        for today in (date(2025, 12, 30), date(2026, 2, 20)):
            self.assertIsNone(look([lz], [p for p in contract if p[2] <= today], today)[0]["reminder"], today)
        # December and January named and paid at once: December's is not January's
        both = [pay(k, day(k), 2000.0 if k == 3 else 1000.0, purpose="Miete 12/2024, 01/2025" if k == 3 else "Miete") for k in range(16) if k != 2]
        self.assertEqual([(m["paid"], m["by"][:7]) for m in look([lz], both, date(2026, 1, 20))[0]["months"]][:2], [(1000.0, "2025-01"), (1000.0, "2025-02")])
        # Anna was reminded of 11/2024; Ben, of the same area, was not: his account stays as it is
        anna = a_home(id="l1", tenant="Anna Muster", start="2024-10", rents=self.rents(1000, "2024-10"))
        ben = a_home(id="l2", tenant="Ben Beispiel", start="2024-10", rents=self.rents(700, "2024-10"), payers=[{"iban": OTHER}])
        paid = [pay(k, day(k), 1000.0, purpose="Miete %02d/%d" % ((9 + k) % 12 + 1, 2024 + (9 + k) // 12)) for k in range(17) if k != 1] + \
            [pay(100 + k, day(k), 700.0, OTHER, purpose="Miete %02d/%d" % ((9 + k) % 12 + 1, 2024 + (9 + k) // 12)) for k in range(17) if k != 2]
        e = {"kind": "rent_reminder", "property": "o1", "lease": "l1", "date": "2025-01-10", "until": "2025-01-24", "level": 0, "months": [{"month": "2024-11", "open": 1000.0}]}
        with_it, without = look([anna, ben], paid, date(2026, 2, 20), [e]), look([anna, ben], paid, date(2026, 2, 20))
        self.assertEqual((due_months(with_it[0]["reminder"]), without[0]["reminder"]), (["2024-11"], None))
        self.assertEqual(with_it[1], without[1])
        self.assertIsNone(with_it[1]["reminder"])

    def test_another_leases_payer_paid_this_rent(self):
        shop, office = a_lease(tenant="Muster Laden GmbH"), a_lease(id="l2", tenant="Holding Beispiel AG", units=[{"name": "Büro 1. OG", "kind": "commercial"}],
                                                                    rents=self.rents(2000), payers=[{"iban": OTHER}])
        own = [pay(200 + m, date(2026, m, 2), 2380.0, OTHER, name="Holding Beispiel AG", purpose="Miete Büro") for m in (9, 10, 11, 12)]
        for amount, said, want in ((1428.0, "Miete 12/2026 Muster Laden GmbH, Laden EG", {900: "name"}), (1428.0, "", {900: "lease"}), (1000.0, "Laden", {}),
                                   (1000.0, "Muster Laden", {900: "name"}), (1000.0, "Miete Dezember", {900: "lease"}), (700.0, "Miete Muster Laden GmbH", {900: "name"})):
            got = self.whys([shop, office], PAID + own + [pay(900, date(2026, 12, 3), amount, OTHER, name="Holding Beispiel AG", purpose=said)])
            self.assertEqual(got, {"Muster Laden GmbH": ("due", "", 1428.0, want), "Holding Beispiel AG": None}, (amount, said))
        # not booked yet; both rents at once; while that lease has a month open itself
        for more, his in ((pay(900, date(2026, 12, 22), 1428.0, OTHER, purpose="Miete", booked=False), own), (pay(900, date(2026, 12, 2), 3808.0, OTHER, purpose="Miete"), own[:3]),
                          (pay(900, date(2026, 12, 3), 1428.0, OTHER, purpose="Miete"), own[:1] + own[2:])):
            got = self.whys([shop, office], PAID + his + [more])
            self.assertEqual(got["Muster Laden GmbH"], ("due", "", 1428.0, {900: "lease"}), more)
        self.assertEqual(self.whys([shop, office], PAID + own + [pay(900, date(2026, 12, 22), 2380.0, OTHER, purpose="Miete", booked=False)])["Muster Laden GmbH"][3], {})
        # its own rent of January paid ahead, as much as this one's: not shown
        office = dict(office, rents=self.rents(1200))
        own = [pay(200 + m, date(2026, m, 2), 1428.0, OTHER, purpose="Miete") for m in (9, 10, 11, 12)] + [pay(300, date(2026, 12, 29), 1428.0, OTHER, purpose="Miete")]
        self.assertEqual(self.whys([shop, leases.normalized(office)], PAID + own, date(2026, 12, 30))["Muster Laden GmbH"], ("due", "", 1428.0, {}))

    def test_the_tenant_pays_once_more_from_the_account_of_the_lease_before(self):
        """The lease was made anew, the old one with the old account is over: a rent from there lies there as credit -- shown."""
        old = a_lease(id="l0", start="2025-01", end="2026-08", rents=self.rents(1000, "2025-01"), payers=[{"iban": OTHER}])
        new = a_lease()
        before = [pay(100 + k, leases.first_day(leases.add_months("2025-01", k)), 1190.0, OTHER, purpose="Miete") for k in range(20)]
        for amount, said in ((1428.0, "Miete 12/2026"), (1428.0, ""), (1190.0, "Miete")):
            got = look([old, new], before + PAID + [pay(900, date(2026, 12, 2), amount, OTHER, purpose=said)], self.DAY)
            self.assertIsNone(got[0]["reminder"])
            self.assertEqual((due_months(got[1]["reminder"]), [(c["id"], c["why"]) for c in got[1]["reminder"]["candidates"]]), (["2026-12"], [(900, "lease")]), (amount, said))
            with self.assertRaisesRegex(ValueError, r"^reminder\.seen$"):
                AR.figures(new, got[1]["reminder"], [], self.DAY, {})

    def test_the_account_the_rent_comes_into_counts_though_something_else_came_into_another(self):
        """Rent into an account last asked in October; a statement's balance into another one since: no letter until asked anew. Only
        a month's rent paid into the other one leaves the first behind."""
        lz = a_lease(start="2026-01", rents=self.rents(1000, "2026-01"))
        into = [pay(m, date(2026, m, 2), 1190.0, acc="tg", purpose="Miete") for m in range(1, 10)] + [(90002, "tg", date(2024, 1, 2), 0.01, {"name": "Zinsen"})]
        for more in ([], [pay(80, date(2026, 12, 10), 310.55, purpose="Nachzahlung Nebenkostenabrechnung 2025")], [pay(80, date(2026, 12, 10), 310.55, purpose="Rechnung 17")]):
            st = look([lz], into + more, self.DAY, tg=datetime(2026, 10, 5, 7))[0]["reminder"]
            self.assertEqual((st["why"], st["as_of"][:10]), ("stale", "2026-10-05"), more)
            with self.assertRaisesRegex(ValueError, r"^reminder\.stale$"):
                AR.figures(lz, st, [], self.DAY, {})
        moved = [pay(m, date(2026, m, 2), 1190.0, purpose="Miete") for m in (10, 11)] + [pay(12, date(2026, 12, 10), 600.0, purpose="Miete")]
        st = look([lz], into + moved, self.DAY, tg=datetime(2026, 10, 5, 7))[0]["reminder"]
        self.assertEqual((st["state"], st["why"], st["as_of"][:10], [b["name"] for b in st["beside"]]), ("due", "", "2026-12-23", ["Tagesgeld"]))

    def test_a_second_person_who_always_paid_half_is_shown(self):
        """Two share a flat, only one stands at the lease as its payer: the other's half is nobody else's rent."""
        lz = a_home(start="2023-01", rents=self.rents(1000, "2023-01"), tenant="Anna Muster")
        txs = [x for k in range(48) for d in [leases.first_day(leases.add_months("2023-01", k))] for x in
               (pay(100 + k, d, 500.0, name="Anna Muster", purpose="Miete Wohnung 2"), pay(300 + k, d, 500.0, STRANGER, name="Ben Beispiel", purpose="Miete Wohnung 2"))]
        st = look([lz], txs, self.DAY, since=date(2022, 1, 1))[0]["reminder"]
        self.assertEqual(st["state"], "due")
        self.assertIn(347, [c["id"] for c in st["candidates"]])

    def test_the_rent_equal_to_the_flat_sum_of_a_letter_is_rent(self):
        """A parking space of 40 euros, a letter with the 40 euros of § 288 (5) BGB: 40 paid for December is December's rent."""
        lz = a_lease(units=[{"name": "Stellplatz 1", "kind": "parking"}], vat="exempt", rents=self.rents(40))
        txs, made = [pay(i, date(2026, m, 2), 40.0) for i, m in ((1, 9), (2, 10), (3, 11))], date(2026, 12, 9)
        fig = AR.figures(lz, look([lz], txs, made)[0]["reminder"], [], made, {"flat": True})
        e = entry(lz, fig, made, **{k: fig[k] for k in ("interest", "costs", "flat", "total")})
        self.assertEqual((fig["open"], fig["total"]), (40.0, 80.0))
        for amount, said, open_ in ((40.0, "Miete 12/2026", 0.0), (40.0, "", 0.0), (40.0, "Mahnpauschale", 40.0), (80.0, "Miete 12/2026", 0.0), (80.0, "", 0.0),
                                    (40.0, "Mahnung vom 9.12., Miete 12/2026", 0.0)):
            row = look([lz], txs + [pay(4, date(2026, 12, 15), amount, purpose=said)], date(2026, 12, 30), [e])[0]
            self.assertEqual(row["months"][-1]["open"], open_, (amount, said))
            self.assertEqual(row["credit"], 0.0, (amount, said))
        # the interest alone, said so or not; the same sum for another month is that month's
        lz = a_lease()
        fig = AR.figures(lz, look([lz], PAID, made)[0]["reminder"], [], made, {"costs": 3.5})
        e = entry(lz, fig, made, **{k: fig[k] for k in ("interest", "costs", "flat", "total")})
        for said, open_ in (("Porto", 1428.0), ("", 1428.0), ("Miete 12/2026", 1424.5)):
            row = look([lz], PAID + [pay(4, date(2026, 12, 15), 3.5, purpose=said)], date(2026, 12, 30), [e])[0]
            self.assertEqual(row["months"][-1]["open"], open_, said)

    def test_rent_reminded_of_is_not_gone_with_the_turn_of_the_year(self):
        """The account of a lease looks back to January of last year -- further to what a letter reminded of."""
        lz = a_home(start="2025-01", rents=self.rents(1000, "2025-01"))
        paid = [pay(k, leases.first_day(leases.add_months("2025-01", k)), 1000.0, purpose="Miete %02d/%d" % (k % 12 + 1, 2025 + k // 12)) for k in range(25) if k not in (10, 11)]
        made = date(2026, 11, 30)
        at = lambda day, issued: look([lz], [p for p in paid if p[2] <= day], day, issued)[0]
        st = at(made, [])["reminder"]
        self.assertEqual(due_months(st), ["2025-11", "2025-12"])
        e = entry(lz, AR.figures(lz, st, [], made, {}), made)
        for day in (date(2026, 12, 30), date(2027, 1, 4)):
            row = at(day, [e])
            self.assertEqual((due_months(row["reminder"]), row["reminder"]["level"], row["open"]), (["2025-11", "2025-12"], 1, 2000.0), day)
        self.assertIsNone(at(date(2027, 1, 4), [])["reminder"])                 # (never reminded: Soll and Ist since January of last year)
        self.assertIsNone(at(date(2027, 1, 4), [dict(e, void="2026-12-01")])["reminder"])
        self.assertEqual(leases.reminded_since([e, dict(e, months=[{"month": "2019-01", "open": 1.0}]), dict(e, months="x"), dict(e, date="x"), None], date(2027, 1, 4)),
                         {("o1", "l1"): "2024-01"})

    def test_names_as_the_bank_writes_them(self):
        for tenant, sender in (("Ayşe Yılmaz", "AYSE YILMAZ"), ("Łukasz Żak", "LUKASZ ZAK"), ("Désirée Béné", "DESIREE BENE"), ("Jürgen Groß", "JUERGEN GROSS"),
                               ("Ju\u0308rgen Groß", "Jürgen Gross"), ("Erika Beispiel", "BEISPIEL, ERIKA")):
            paid = [x[:4] + (dict(x[4], name=sender),) for x in PAID]
            got = self.whys([a_lease(tenant=tenant)], paid + [pay(9, date(2026, 12, 2), 900.0, STRANGER, name=sender, purpose="Dezember")])
            self.assertEqual(got[tenant], ("due", "", 1428.0, {9: "name"}), tenant)
            if "," in sender:
                continue                                          # (a payer by name: as it stands at the lease)
            by_name = a_lease(tenant=tenant, payers=[{"name": tenant}])
            self.assertEqual(self.whys([by_name], [x[:4] + (dict(x[4], iban=""),) for x in paid + [pay(9, date(2026, 12, 2), 1428.0, name=sender)]])[tenant], None)

    def test_a_damaged_letter_in_the_register_stops_nothing(self):
        good = {"kind": "rent_reminder", "property": "o1", "lease": "l1", "date": "2026-12-09", "until": "2026-12-23", "level": 0, "months": [{"month": "2026-12", "open": 1428.0}],
                "total": 1431.5, "costs": 3.5}
        for bad in (dict(good, until="9999-12-31"), dict(good, until="0001-01-01"), dict(good, date="9999-12-30", until="9999-12-31"), dict(good, date="0001-01-01", until="0001-01-02"),
                    dict(good, until="2026-12-08"), dict(good, months=[{"month": "9999-13"}, {"month": None}, 7]), dict(good, months=[{"month": "0000-01", "open": -5}]), dict(good, date=None), dict(good, date=20261209), "x"):
            for day in (date(2026, 12, 30), date(2027, 1, 4)):
                for issued in ([bad], [bad, good], [good, bad]):
                    r = look([a_lease()], PAID, day, issued)[0]
                    self.assertEqual(r["reminder"]["months"][0]["month"], "2026-12", bad)
                self.assertEqual(look([a_lease()], PAID, day, [bad])[0]["reminder"]["state"], "due", bad)

    def test_an_account_the_bank_is_asked_about_without_an_iban(self):
        """A payment service's account: fetched, no IBAN -- "not fetched from the bank" would be untrue."""
        lz = a_lease()
        led = book([(90001, "kk", date(2024, 1, 2), 0.01, {"name": "Zinsen"}), (90002, "cash", date(2024, 1, 2), 0.01, {"name": "x"})] +
                   [x[:1] + ("cash",) + x[2:] for x in PAID], datetime(2026, 12, 23, 7))
        led.accounts["cash"].refresh, led.accounts["cash"].type = datetime(2026, 12, 23, 7), "PayPal"
        cfg = config([lz], dict(COMPANY, iban=""))
        with mock.patch.object(type(led), "fetch_kind", lambda self, u, c: ("bank", "")):
            st = core.lease_rows(led, cfg, core.bereiche_for(led, cfg), self.DAY, {}, [])["o1"][0]["reminder"]
        self.assertEqual((st["state"], st["why"], [a["name"] for a in st["accounts"]]), ("due", "", ["Kasse"]))


class RandomReminders(unittest.TestCase):
    def test_random_reminders(self):
        """A random property over a year and a half: leases (homes, shops, a payer of two), rent paid in time, late, in part,
        ahead, by a stranger or not at all, the bank asked now and then; at random days what is missing is reckoned a second way
        (the days by counting, the interest day by day in exact fractions) and letters are made, noted or taken back."""
        for seed in F.fuzz_seeds("Zahlungserinnerungen"):
            with self.subTest(seed=seed), F.case(seed):
                self.random_case(random.Random(seed))

    def test_random_paid_rents_never_reminded(self):
        """Reckoned from the payments, not from Kontor's own account: whoever paid every rent in full and in time is never
        reminded -- whatever the text, the day, the account, since when its bookings are known, one lease or two of a payer. And
        where one payment did not count (another account, someone else's, not booked yet, called a deposit), no letter is made
        before it was shown."""
        for seed in F.fuzz_seeds("Nie erinnert, was gezahlt ist"):
            with self.subTest(seed=seed), F.case(seed):
                self.paid(random.Random(seed))
                self.between(random.Random(repr((seed, "leases"))))
                self.mislabelled(random.Random(repr((seed, "texts"))))
                self.anyone(random.Random(repr((seed, "anyone"))))

    def anyone(self, rnd):
        """Two to five leases of an area, rent paid or not, and payments of anyone about anything: each other's rent, both rents at
        once, a name, a deposit long before, into any account. What is shown is what looking at every payment for every lease
        shows (look compares), whoever it is from."""
        today = date(2026, 1, 8) + timedelta(days=rnd.randrange(500))
        now = "%04d-%02d" % (today.year, today.month)
        who = rnd.sample(("Anna Muster", "Ben Beispiel", "Max Muster-Beispiel", "Weg 12 e.V.", "Laden am Weg 12", "Bo", "Anna"), rnd.randint(2, 5))
        ibans = [PAYER, OTHER, STRANGER, "", ""]
        ls = [a_home(id="l%d" % n, tenant=name, units=[{"name": "Wohnung %d" % n, "kind": "housing"}], start=start, deposit=1500,
                     rents=[{"from": start, "net": rnd.choice((500, 500, 700, 1200)), "reason": "start"}],
                     payers=[{"iban": ibans[n], "name": rnd.choice(("", name))} if ibans[n] else {"name": name}])
              for n, name in enumerate(who) for start in (leases.add_months(now, -rnd.randrange(14)),)]
        txs, n = [], 100
        for k, lz in enumerate(ls):
            for m in range(leases.month_key(lz["start"]), leases.month_key(now) + 1):
                n += 1
                if rnd.random() < 0.75:
                    txs.append(pay(n, leases.first_day(leases.month_of(m)) + timedelta(days=rnd.randint(-3, 4)), lz["rents"][0]["net"], ibans[k], name=lz["tenant"], purpose="Miete"))
        rent = lambda: rnd.choice(ls)["rents"][0]["net"]
        for n in range(rnd.randrange(12)):
            k = rnd.randrange(len(ls))
            txs.append(pay(n + 1, today - timedelta(days=rnd.randrange(rnd.choice((40, 200, 500)))),
                           rnd.choice((rent(), rent() + rent(), rent() + rent() + rent(), 1500, 77.7, rent() - 100, -rent())), rnd.choice((ibans[k], ibans[k], "", "DE00")),
                           rnd.choice(("kk", "kk", "kk", "tg", "cash", "giro")), name=rnd.choice(who + ["Kasse", "Kunde"]), booked=rnd.random() < 0.9,
                           purpose=rnd.choice(("", "Miete", "Kaution", "Nachzahlung", "Miete " + rnd.choice(who), "für " + rnd.choice(who).lower(), "Rechnung 4711",
                                               "Miete %s/%s" % (now[5:], now[:4])))))
        return look(ls, [t for t in txs if t[2] <= today], today)

    def mislabelled(self, rnd):
        """One lease of one to three years, every rent paid in full and in time, one text wrong: the month before named once more, the
        contract's month in every text, or two months at once named both. Never a letter without that payment shown first -- and
        with the texts right, or saying nothing, none at all, however far the account looks back."""
        today = date(2026, 1, 8) + timedelta(days=rnd.randrange(500))
        now = "%04d-%02d" % (today.year, today.month)
        first, net, day = leases.add_months(now, -rnd.randint(8, 34)), rnd.choice((500, 1000, 833.33)), rnd.randint(-6, 3)
        lz = a_home(start=first, rents=[{"from": first, "net": net, "reason": "start"}])
        ms = [leases.month_of(k) for k in range(leases.month_key(first), leases.month_key(now) + 2)]
        named, what = rnd.random() < 0.6, rnd.choice(("again", "contract", "both", "both"))
        say = lambda m: ("Mietvertrag %s/%s " % (first[5:], first[:4]) if what == "contract" and named else "") + ("Miete %s/%s" % (m[5:], m[:4]) if named else "Miete")
        k = rnd.randrange(1, len(ms))
        rows = [[100 + n, leases.first_day(m) + timedelta(days=day), net, say(m)] for n, m in enumerate(ms)]
        right = [pay(i, d, x, purpose=said) for i, d, x, said in rows if d <= today]
        at = lambda txs: look([lz], txs, today)[0]
        missing = lambda row: [m["month"] for m in row["months"] if m["open"] and leases.first_day(m["month"]) + timedelta(days=day) <= today]          # (its day has come)
        got = at(right)
        self.assertEqual((got["reminder"], missing(got)), (None, []), (what, named, day, today, first))
        if what == "again":
            rows[k][3] = "Miete %s/%s" % (ms[k - 1][5:], ms[k - 1][:4])
        elif what == "both":                                      # (two months with the second: the first one late, nothing missing after)
            rows[k][2], rows[k][3] = cents(2 * net), "Miete %s/%s, %s/%s" % (ms[k - 1][5:], ms[k - 1][:4], ms[k][5:], ms[k][:4])
            rows[k - 1][2] = 0
        else:
            return
        got = at([pay(i, d, x, purpose=said) for i, d, x, said in rows if d <= today and x])
        st = got["reminder"]
        if what == "both" and rows[k][1] <= today:
            self.assertEqual((st, missing(got)), (None, []), (named, day, today, first, ms[k]))
        elif st and st["state"] == "due" and what == "again":
            self.assertIn(rows[k][0], [c["id"] for c in st["candidates"]], (named, day, today, first, ms[k], st["months"]))

    def between(self, rnd):
        """Two leases, everything paid in full and in time but one rent of late. "office": one payer for both tenants, saying whose
        rent it is -- only the one missing is asked for -- or not: then what it paid for the other is shown. "renewed": the same tenant's
        lease before with its own account; "neighbour": another tenant, who paid that rent, too -- shown before a letter is made."""
        today = date(2026, 1, 8) + timedelta(days=rnd.randrange(500))
        now = "%04d-%02d" % (today.year, today.month)
        first, kind = leases.add_months(now, -rnd.randint(2, 14)), rnd.choice(("office", "office", "renewed", "neighbour"))
        rent, day, one = rnd.choice((500.0, 1000.0, 833.33)), rnd.randint(-6, 2), rnd.randrange(2)          # (one: which of two is ever named)
        lz = lambda n, tenant, iban, net, start, end="": a_lease(id="l%d" % n, tenant=tenant, start=start, end=end, vat="exempt", units=[{"name": "Einheit %d" % n, "kind": "housing"}],
                                                                 rents=[{"from": start, "net": net, "reason": "start"}], payers=[{"iban": iban}])
        ls = {"office": lambda: [lz(0, "Erika Beispiel", PAYER, rent, first), lz(1, "Jan Muster-Ott", PAYER, rent + rnd.choice((0, 0, 77)), first)],
              "renewed": lambda: [lz(0, "Erika Beispiel", PAYER, rent, first), lz(1, "Erika Beispiel", OTHER, rent - rnd.choice((0, 50)), leases.add_months(first, -rnd.randint(2, 9)), leases.add_months(first, -1))],
              "neighbour": lambda: [lz(0, "Erika Beispiel", PAYER, rent, first), lz(1, "Jan Muster-Ott", OTHER, rent + rnd.choice((0, 77, 900)), first)]}[kind]()
        says = rnd.choice(("tenant", "unit", "one", "")) if kind == "office" else rnd.choice(("Miete", ""))
        rows = []
        for n, x in enumerate(ls):
            k = leases.month_key(x["start"])
            while leases.month_key(x["start"]) <= k <= min(leases.month_key(now) + 1, leases.month_key(x["end"] or "9999-12")):
                m = leases.month_of(k)
                text = {"tenant": "Miete %s" % x["tenant"], "one": "Miete %s" % x["tenant"] if n == one else "Miete", "unit": "%s" % x["units"][0]["name"]}.get(says, says)
                rows.append((m, n, pay(100 + len(rows), leases.first_day(m) + timedelta(days=day), leases.rent_in(x, m)["gross"], x["payers"][0]["iban"],
                                       name="Amt Musterstadt" if kind == "office" else x["tenant"], purpose=text)))
                k += 1
        rows = [r for r in rows if r[2][2] <= today]
        at = lambda txs: [r["reminder"] for r in look(ls, txs, today)]
        self.assertEqual(at([r[2] for r in rows]), [None, None], (kind, says, day, today, first))
        gone = rnd.choice([r for r in rows if r[0] >= leases.add_months(now, -2) and (kind == "office" or r[1] == 0)])
        left = [r[2] for r in rows if r is not gone]
        if kind != "office":                                      # it came -- from the payer of the other lease
            t = gone[2]
            text = "Miete %s" % ls[0]["tenant"] if kind == "neighbour" and rnd.random() < 0.7 else rnd.choice(("Miete", "", "Miete %s/%s" % (gone[0][5:], gone[0][:4])))
            left.append((t[0], t[1], t[2], t[3], dict(t[4], iban=OTHER, name=ls[1]["tenant"], purpose=text)))
        got = at(left)
        self.assertTrue(got[1 - gone[1]] is None or kind == "office" and not says, (kind, says, day, today, first, gone, got))
        for n, st in enumerate(got):
            if st is None or st["state"] != "due":
                continue
            shown = {c["id"] for c in st["candidates"]}
            if kind == "office" and says:
                self.assertEqual((n, st["open"]), (gone[1], gone[2][3]), (says, day, today, first, gone))
                if says != "one" or n != one:                     # (what says only "Miete" may be the one's who is named otherwise: shown)
                    self.assertEqual(shown, set(), (says, day, today, first, gone))
            elif kind == "office" and n != gone[1]:
                self.assertTrue(shown & {r[2][0] for r in rows if r[1] == n and r[0] >= st["months"][0]["month"]}, (day, today, first, gone, st))
            elif kind == "renewed" or left[-1][4]["purpose"].endswith("Beispiel"):
                self.assertIn(gone[2][0], shown, (kind, day, today, first, gone, st))

    def paid(self, rnd):
        today = date(2026, 1, 8) + timedelta(days=rnd.randrange(500))
        now = "%04d-%02d" % (today.year, today.month)
        first = leases.add_months(now, -rnd.choice((rnd.randint(0, 5), rnd.randint(3, 40))))
        net = rnd.choice((500, 1000, 1428, 833.33))
        ls = [a_lease(id="l%d" % n, tenant=("Erika Beispiel", "Jan Ott")[n], start=first, vat="exempt", units=[{"name": "Einheit %d" % n, "kind": rnd.choice(("housing", "commercial"))}],
                      rents=[{"from": first, "net": net + n * rnd.choice((0, 77)), "reason": "start"}]) for n in range(rnd.choice((1, 1, 2)))]
        # paid by a standing order: the same day, account and kind of text every month -- since some month into the second account
        day, style, moved = rnd.randint(-11, 2), rnd.choice(("", "Miete", "month", "fixed", "unit")), leases.add_months(now, -rnd.randint(0, 20)) if rnd.random() < 0.3 else "9999-12"
        rows = []
        for k in range(leases.month_key(first), leases.month_key(now) + 2):
            m = leases.month_of(k)
            for n, lz in enumerate(ls):
                text = {"month": "Miete %s/%s" % (m[5:], m[:4]), "fixed": "Miete ab %s/%s" % (first[5:], first[:4]), "unit": "Einheit %d" % n}.get(style, style)
                rows.append((m, n, [100 + len(rows), "kk" if m < moved else "tg", leases.first_day(m) + timedelta(days=day), leases.rent_in(lz, m)["gross"], dict(iban=PAYER, name="Zahler", purpose=text)]))
        rows = [r for r in rows if r[2][2] <= today]
        since = {u: date(2024, 1, 2) if rnd.random() < 0.6 else today - timedelta(days=rnd.randrange(700)) for u in ("kk", "tg")}
        base = [(90000, "kk", since["kk"], 0.01, {"name": "Zinsen"}), (90002, "tg", since["tg"], 0.01, {"name": "Zinsen"})]
        seen = [r for r in rows if r[2][2] >= since[r[2][1]]]
        head = dict(COMPANY, iban=rnd.choice((IBAN, IBAN, SECOND)))
        at = lambda txs: [r["reminder"] for r in look(ls, base + txs, today, letterhead=head, since=None)]
        clean = at([tuple(r[2]) for r in seen])
        for st in clean:                      # (paid since into an account known only later: said where the letter is made)
            if st is not None:
                # (the other account -- both, once the last payment is so long ago that nothing tells which one the rent goes to)
                old = max((r[2][2] for r in seen), default=date.min) < today - timedelta(days=400)
                self.assertIn([b["what"] for b in st["beside"]], [["first"]] + [["first"] * 2] * old, (style, day, today, first, moved, since))
                self.assertTrue(moved <= now or since["kk"] > leases.first_day(first), (style, day, today, first, moved, since))
        # one of the last payments went astray
        lately = [r for r in seen if r[0] >= leases.add_months(now, -3)]
        if not lately:
            return
        m, n, t = rnd.choice(lately)
        what = rnd.choice(("elsewhere", "stranger", "named", "pending", "deposit", "own"))
        lost = {"elsewhere": [t[0], "giro"] + t[2:], "stranger": t[:4] + [dict(t[4], iban=STRANGER, name="Unbekannt")],
                "named": t[:3] + [cents(t[3] / 2), dict(t[4], iban=STRANGER, name=ls[n]["tenant"])], "pending": t[:4] + [dict(t[4], booked=False)],
                "deposit": t[:4] + [dict(t[4], purpose="Kaution")], "own": t[:4] + [dict(t[4], iban=PRIVATE, name="Übertrag", purpose="Miete")]}[what]
        for lz, st, was in zip(ls, at([tuple(lost if r[2] is t else r[2]) for r in seen]), clean):
            if st and st["state"] == "due" and was is None and (len(ls) == 1 or what not in ("named", "deposit")):
                self.assertIn(t[0], [c["id"] for c in st["candidates"]], (what, style, day, today, first, m, st["months"]))
                if not st["why"]:
                    with self.assertRaisesRegex(ValueError, r"^reminder\.seen$"):
                        AR.figures(lz, st, [], today, {})

    @staticmethod
    def after(d, n):
        """The n-th working day after d, counted here on its own (a day that is a holiday anywhere is none)."""
        while n:
            d += timedelta(days=1)
            if d.weekday() not in (5, 6) and d not in AR.any_holidays(d.year):
                n -= 1
        return d

    def random_case(self, rnd):
        ls, i, txs = [], 0, []
        ibans = [PAYER, OTHER]
        first = "2025-%02d" % rnd.randint(1, 12)
        for n in range(rnd.randint(1, 3)):
            home = rnd.random() < 0.5
            stages = sorted({leases.add_months(first, rnd.choice((0, 0, rnd.randint(1, 9))))} | {first})
            ls.append(leases.normalized({
                "id": "l%d" % n, "tenant": rnd.choice(("Erika Beispiel", "Beispiel Handel GmbH", "Muster & Söhne OHG")), "address": "Weg %d\n12345 Musterstadt" % n,
                "start": first, "end": leases.add_months(first, rnd.randint(9, 16)) if rnd.random() < 0.15 else "",
                "units": [{"name": "Einheit %d" % n, "kind": "housing" if home else rnd.choice(("commercial", "parking", "storage"))}],
                "rents": [{"from": s, "net": rnd.randint(5000, 500000) / 100, "utilities": rnd.choice((0, rnd.randint(100, 30000) / 100)), "reason": "start"} for s in stages],
                "vat": "taxable" if not home and rnd.random() < 0.6 else "exempt", "due_day": rnd.choice((3, 3, 1, 15, rnd.randint(1, 28))), "due_workday": rnd.random() < 0.6,
                "in_advance": rnd.random() < 0.9, "payers": [{"iban": rnd.choice(ibans)}]}))
        for k in range(18):                                            # rent as it comes in
            m = leases.add_months(first, k)
            for lz in ls:
                r = leases.rent_in(lz, m)
                if not r or not r["gross"] or rnd.random() < 0.25:
                    continue
                i += 1
                amount = rnd.choice((r["gross"], r["gross"], r["gross"], cents(r["gross"] * rnd.random()) or 0.01))
                day = leases.due_date(lz, m, holidays) + timedelta(days=rnd.choice((-4, -1, 0, 1, 2, 9, 30)))
                txs.append(pay(i, day, amount, lz["payers"][0]["iban"], purpose="Miete %s/%s" % (m[5:], m[:4]) if rnd.random() < 0.4 else ""))
        txs.append(pay(9000, date(2024, 10, 1), 1.0, STRANGER, name="Zinsen"))          # (the account known since then: before the bank is first asked)
        issued, today = [], leases.first_day(first) + timedelta(days=rnd.randint(0, 60))
        for step in range(rnd.randint(3, 7)):
            asked = today - timedelta(days=rnd.choice((0, 0, 0, 1, 2, 5, 12)))
            now = [t for t in txs if t[2] <= asked]
            rows = look(ls, now, today, issued, asked=datetime(asked.year, asked.month, asked.day, 20))
            for lz, row in zip(ls, rows):
                self.check(rnd, ls, lz, row, now, today, asked, issued)
            today += timedelta(days=rnd.randint(1, 60))

    def check(self, rnd, ls, lz, row, now, today, asked, issued):
        st = row["reminder"]
        late = {m["month"]: m for m in row["months"] if m["late"]}
        if not late:
            self.assertIsNone(st)
            return
        self.assertEqual([m["month"] for m in st["months"]], list(late))
        mine = [x for x in issued if x["lease"] == lz["id"] and not x.get("void")]
        for m in st["months"]:
            src = late[m["month"]]
            self.assertEqual((m["gross"], m["paid"], m["open"]), (src["gross"], src["paid"], src["open"]))
            self.assertEqual(m["open"], cents(m["gross"] - m["paid"]))
            by = date.fromisoformat(m["due"])
            self.assertTrue(by >= date.fromisoformat(src["due"]) and by.weekday() < 5 and by not in AR.any_holidays(by.year))
            about = [x for x in mine if m["month"] in [y["month"] for y in x["months"]]]
            last = date.fromisoformat(about[-1]["until"]) if about else None
            while last and (last.weekday() > 4 or last in AR.any_holidays(last.year)):
                last += timedelta(days=1)
            want = "early" if asked < self.after(by, 3) else "waiting" if last and asked < self.after(last, 3) else "due"
            self.assertEqual(m["state"], want, (m, asked, about))
        due = [m for m in st["months"] if m["state"] == "due"]
        if not due:
            self.assertNotEqual(st["state"], "due")
            with self.assertRaisesRegex(ValueError, r"^reminder\.(none|stale)$"):          # (stale: the bank asked again, it might be due)
                AR.figures(lz, st, AR.told(issued, "o1", lz["id"]), today, {})
            return
        self.assertEqual((st["state"], st["open"]), ("due", cents(sum(m["open"] for m in due))))
        # no working day (nationwide) between the day the bank was asked and today
        gap = [asked + timedelta(days=k) for k in range(1, (today - asked).days)]
        fresh = not any(d.weekday() < 5 and d not in holidays(d.year) for d in gap)
        self.assertEqual(st["why"], "" if fresh else "stale")
        home, told = leases.housing(lz), AR.told(issued, "o1", lz["id"])
        some = sorted(rnd.sample([m["month"] for m in due], rnd.randint(1, len(due))))
        ask = {"months": rnd.choice((None, some)), "interest": rnd.choice(("none", "consumer") if home else ("none", "consumer", "business")),
               "seen": [c["id"] for c in st["candidates"]]}
        if rnd.random() < 0.3 and not home:
            ask["flat"] = True
        elif rnd.random() < 0.3:
            ask["costs"] = rnd.randint(0, 2500) / 100
        if not fresh:
            with self.assertRaisesRegex(ValueError, r"^reminder\.stale$"):
                AR.figures(lz, st, told, today, ask)
            return
        chosen = [m for m in due if ask["months"] is None or m["month"] in some]
        # now and then the table ends earlier and the user entered some of the rates it lacks (dice of its own: the worlds stay the same)
        dice, table = random.Random("%s|%s|%s" % (today, lz["id"], st["open"])), AR.BASE_RATES
        if dice.random() < 0.4:
            table = table[:dice.randint(1, len(table))]
        half = lambda d: "%d-%s-01" % (d.year, "01" if d.month < 7 else "07")
        lacks = sorted({half(date(y, m, 1)) for y in range(2024, today.year + 1) for m in (1, 7) if date(y, m, 1) <= today} - {s for s, _ in table} - {"2024-01-01"})
        given = {s: dice.randint(-500, 2000) / 100 for s in lacks if dice.random() < 0.7}
        with mock.patch.object(AR, "BASE_RATES", table):
            f = AR.figures(lz, st, told, today, dict(ask, rates=given))
        known = dict({s: Fraction(r) for s, r in table}, **{s: Fraction(round(v * 100), 100) for s, v in given.items()})
        ends = min(date.fromisoformat(m["due"]) for m in chosen) + timedelta(days=1)          # the first day without a rate, or tomorrow
        while ends <= today and half(ends) in known:
            ends += timedelta(days=1)
        self.assertEqual([m["month"] for m in f["months"]], [m["month"] for m in chosen])
        # the stage: how many letters in a row led here
        level = 0
        for x in mine:
            if {y["month"] for y in x["months"]} & {m["month"] for m in chosen}:
                level = max(level, x["level"] + 1)
        self.assertEqual(f["level"], level)
        # interest day by day, in exact fractions, each half-year of each month rounded once
        used = set()
        points = {"none": None, "consumer": 5, "business": 9}[ask["interest"]]
        owed = 0
        if points is not None:
            for m in chosen:
                halves, d = {}, date.fromisoformat(m["due"]) + timedelta(days=1)
                while d < ends:
                    used.add(half(d))
                    year = (date(d.year + 1, 1, 1) - date(d.year, 1, 1)).days
                    key = (d.year, d.month > 6)
                    halves[key] = halves.get(key, 0) + Fraction(round(m["open"] * 100)) * (known[half(d)] + points) / 100 / year
                    d += timedelta(days=1)
                owed += sum(int(v + Fraction(1, 2)) for v in halves.values())
        self.assertEqual(round(f["interest"] * 100), owed)
        self.assertEqual({s: float(r) for s, r in f["base_rates"].items()}, {s: v for s, v in given.items() if s in used})
        self.assertEqual(f["interest_until"], (ends - timedelta(days=1)).isoformat() if used else "")
        self.assertEqual(round(f["total"] * 100), sum(round(m["open"] * 100) for m in chosen) + owed + round(ask.get("costs", 0) * 100) + (4000 if ask.get("flat") else 0))
        until = date.fromisoformat(f["until"])
        self.assertTrue(until - today >= timedelta(days=14 if not level else 10) and until.weekday() < 5)
        pdf = LT.reminder_letter(LT.company(COMPANY), lz, Letter.PROP, f, today)
        self.assertEqual(overlaps(pages(pdf)), [])
        s = " ".join(text(pdf).split())
        for want in [LT.stage(level), LT.euro(f["total"]), LT.euro(f["open"]), until.strftime("%d.%m.%Y"), "bis zum %s sind" % (asked - timedelta(days=1)).strftime("%d.%m.%Y")] + \
                ["%s %s %s %s %s" % (LT.month_de(m["month"]), date.fromisoformat(m["due"]).strftime("%d.%m.%Y"), LT.euro(m["gross"]), LT.euro(m["paid"]), LT.euro(m["open"]))
                 for m in chosen]:
            self.assertIn(want, s)
        for never in NEVER:
            self.assertNotIn(never, s)
        self.assertEqual("Verzugszinsen" in s, bool(used))
        if f["total"] != f["open"]:                                     # the sum and what it is made of on one page
            page = next(p for p in ([r[2] for r in p] for p in pages(pdf)) if "Gesamtbetrag" in p)
            parts = page[:page.index("Gesamtbetrag")]
            self.assertIn("Offene Miete", parts)
            self.assertEqual(sum(any(t.startswith(k) for t in parts) for k in ("Verzugszinsen bis", "Auslagen für", "Pauschale nach")),
                             sum(1 for k in ("interest", "costs", "flat") if f[k]))
        # each month said as reminded of before, or not
        before = {y["month"] for x in mine for y in x["months"]}
        self.assertEqual("Außerdem ist die" in s or "Außerdem sind die" in s, bool(level) and any(m["month"] not in before for m in chosen))
        # paid exactly as the letter asks -- the whole of it, interest and costs too --, with its text: nothing of it is left, no
        # other letter for it, and nothing beyond the rent counts as rent
        if len(chosen) <= 12:
            self.assertEqual(["%04d-%02d" % r for r in period_refs(f["purpose"], today)], [m["month"] for m in chosen if leases.month_key(m["month"]) >= today.year * 12 + today.month - 25])
            paid = now + [pay(9001, today, f["total"], lz["payers"][0]["iban"], purpose=f["purpose"].replace(", ", rnd.choice((", ", ","))))]
            after = dict(zip([x["id"] for x in ls], look(ls, paid, today, issued + [entry(lz, f, today, **{k: f[k] for k in ("interest", "costs", "flat", "total")})])))
            same = [x["id"] for x in ls if x["payers"] == lz["payers"]]
            if same == [lz["id"]]:
                left = after[lz["id"]]["reminder"]
                self.assertFalse(left and {m["month"] for m in left["months"]} & {m["month"] for m in chosen})
                self.assertEqual((cents(sum(m["paid"] for m in after[lz["id"]]["months"]) - sum(m["paid"] for m in row["months"])), after[lz["id"]]["credit"]),
                                 (f["open"], row["credit"]))
        # the same sum from someone unknown: shown first
        plant = now + [pay(9002, today, f["open"], STRANGER, name="Unbekannt")]
        st2 = look(ls, plant, today, issued)[ls.index(lz)]["reminder"]
        if sorted(m["month"] for m in chosen) == due_months(st2):
            self.assertIn(9002, [c["id"] for c in st2["candidates"]])
            with self.assertRaisesRegex(ValueError, r"^reminder\.seen$"):
                AR.figures(lz, st2, told, today, dict(ask, seen=[c["id"] for c in st2["candidates"] if c["id"] != 9002]))
        # anything sent as a wish: figures or a ValueError that names it
        junk = [None, "", "x", -1, 0, 1.5, True, [], {}, [1], "2026-13", 1e300, float("nan"), [None], [["a"]]]
        for _ in range(4):
            bad = dict(ask, **{rnd.choice(("months", "until", "interest", "costs", "flat", "seen")): rnd.choice(junk)})
            try:
                AR.figures(lz, st, told, today, bad)
            except ValueError as e:
                self.assertRegex(str(e), r"^reminder\.[a-z]+$")
        if rnd.random() < 0.7:
            issued.append(entry(lz, f, today, **rnd.choice(({}, {}, {"by_hand": True}, {"void": today.isoformat()}))))


if __name__ == "__main__":
    unittest.main()
