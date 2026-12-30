"""Random worlds for the booking rules: one or two private areas and one to three companies, each held by one of them in an
odd share (0.5 %, a third, 74.9 %, all of it); per company either Kontor's participation rule (daily or at month end, from a
day, from the start or only from now on) or an account mirror between your stake and your capital account in the company;
loans with a seller -- interest on the balance at the start of the year or on the remaining debt each month, one rate or a
change during the year, booked at month end or with the payment -- all against a simulated MoneyMoney. Between the steps, with
a mirror: contributions and withdrawals paid by bank between your Giro and the company's account, the credit up to five days
after the debit (over a month end now and then), there at once, later or never, booked by hand against your stake, the capital
account or both (the company's side also before the money came) -- the mirrored booking on the day the money came in, nothing
mirrored while it waits, both ends a pair.

A share of the worlds as before (1 Nov 2025 to 4 Nov 2026, CLASSIC); the others run on any day from 2023 to 2027 (often the
1st, a month's last day, 31 Dec, 1 Jan) over six weeks to four years. Their loans open in the first weeks or anywhere in the
first half, are booked from that day or later, and are paid regularly, every month alike, with a pause of four to fourteen
months, almost never, or with several extra payments in one month (never paid off); up to three rate changes -- on 1 January,
1 July, any 1st, any day, right after a pause, 0 % now and then. Before the rules, a company has nothing, a rent every month,
almost nothing, a month with many payments, or amounts from a cent to a million. "Buchen ab" any 1st of a month in the world.
No interest is expected where there is nothing to compute it from (the year a loan began on a yearly base, the month it began
on the remaining debt, 0 %).

Two kinds of run:

  * clean: payments come in, Kontor checks, you approve parts or all, and in the end everything (turning down and proposing
    again is in the other run: interest Kontor booked meanwhile stays as it was -- it never adjusts booked interest). Then it must all be exact: nothing left to book; every participation at share x value of its company
    (now, or at the end of last month); every mirrored booking has its counterpart; every loan payment its repayment of the
    same amount, and every month its interest -- to the cent, computed here a second time without Kontor's code (as its rule
    says: on a yearly base the rate of 1 January for the whole year); no interest or repayment more than that.
  * with your changes in MoneyMoney between the checks (as tests/test_fuzz.py, on these worlds): you delete, change, move and
    unmark Kontor's bookings, change and delete your own, enter some again. After every step: no mark twice in an account,
    Kontor only adds, only into the accounts of its rules, nothing of yours changes, what is booked on approval is what was
    shown; in the end nothing is left to book and the participations are right.

A failure names its world ("seed …"); KONTOR_FUZZ_SEED=<number> builds it again. All names, numbers and amounts are made up."""
import copy
import os
import random
import sys
import unittest
from collections import Counter
from datetime import date, timedelta
from itertools import product
from unittest import mock
from decimal import ROUND_HALF_UP, Decimal

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))
__import__("program")  # the program's parts on the path (src/<area>/), also when run alone

import fixtures as F  # noqa: E402
import mm_bridge  # noqa: E402
import core  # noqa: E402
import rules  # noqa: E402
import mirror_worlds  # noqa: E402
from model import TAG_RE, fmt_eur, marks_in  # noqa: E402
from test_e2e import TODAY, MockBridge, config_for_test, patch_today, reset_mock  # noqa: E402
import test_fuzz  # noqa: E402  (the module, not its class: pytest would run test_fuzz's own cases here again)
import test_worlds as W  # noqa: E402  (the module, as test_fuzz)
ALL_WORLDS = mirror_worlds.WORLDS              # (as set: the cautious tests patch it lower)

START = date(2025, 11, 1)
CLASSIC = 0.3                           # share of the worlds built as before
SHARES = [1.0, 0.5, 0.3333, 0.749, 0.005, 0.4]
COMPANIES = ["Alpha GbR", "Beta GmbH", "Gamma KG"]


def exact(amount, factor, per=1):
    """amount x factor / per as a contract means it: multiplied out exactly -- the amount in cents, rate or share as written
    -- and only then rounded to the cent, half a cent up (as in commerce). Computed here without Kontor's code."""
    x = Decimal("%.2f" % amount) * Decimal(str(factor)) / Decimal(str(per))
    return float(x.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def months(a, b):
    y, m = a.year, a.month
    while (y, m) <= (b.year, b.month):
        yield y, m
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)


def month_end(y, m):
    return (date(y, m, 28) + timedelta(days=4)).replace(day=1) - timedelta(days=1)


# The amounts of the payments between you and a company with a mirror (RuleWorlds.payment): no other step books them (1500.0
# was one: a loan's annuity of 1500 to the lender, an account of another area -- a transfer of the same amount between the same
# areas, which Kontor rightly may take for the payment's leg; night of 3.18.97; a volatile company's stranger crediting 0.07
# without IBAN two days before the payment out: its leg as well, night of 3.18.278)
PAID = (1515.15, 2750.25, 10000.0, 99.0, 4321.0, 0.07)


class World:
    """Areas, accounts, rules and the bookings already there -- at random from a seed."""

    def __init__(self, rnd, n, classic=True):
        self.rnd, self.n, self.classic = rnd, n, classic
        self.k = lambda key: "rw%d.%s" % (n, key)           # account keys of this world (F.uid needs them unique)
        self.today, self.start, self.notes = TODAY, START, []
        if not classic:                                     # the day Kontor runs on and the first day of the world
            self.today = W.some_today(rnd)
            self.start = self.today - timedelta(rnd.choice([rnd.randint(45, 180), rnd.randint(181, 700), rnd.randint(701, 1461)]))
            if rnd.random() < 0.5:
                self.start = self.start.replace(day=1)
            self.notes.append("%s..%s" % (self.start, self.today))
        today, start = self.today, self.start
        # MoneyMoney's flat list: an account belongs to the group above it with less indentation -- the stakes go under their
        # private area, the company's accounts under the company
        self.raw, priv, comp = [F.acc(self.k("root"), "Alle Konten", 0, "Kontengruppe", True)], [], []
        self.txs, self.n_iban = [], 0
        self.privates = ["Privat"] + (["Partnerin"] if rnd.random() < 0.4 else [])
        self.companies = rnd.sample(COMPANIES, rnd.randint(1, 3))
        for i, p in enumerate(self.privates):
            priv.append([F.acc(self.k("p%d" % i), p, 1, "Kontengruppe", True),
                         F.acc(self.k("p%d.giro" % i), "Giro " + p, 2, "Girokonto", balance=0.0, iban=self.iban(), bank="10000000")])
        self.co = {}
        for j, c in enumerate(self.companies):
            holder = rnd.choice(range(len(self.privates)))
            kind = rnd.choice(["rule", "rule", "mirror"])
            cs = dict(name=c, j=j, holder=holder, kind=kind, share=rnd.choice(SHARES), group=self.k("c%d" % j), kk=self.k("c%d.kk" % j),
                      immo=self.k("c%d.immo" % j), kap=self.k("c%d.kap" % j), stake=self.k("p%d.bet%d" % (holder, j)), lender=None, vd=None)
            here = [F.acc(cs["group"], c, 1, "Kontengruppe", True),
                    F.acc(cs["kk"], "Konto " + c, 2, "Girokonto", balance=0.0, iban=self.iban(), bank="10000000"),
                    F.acc(cs["immo"], "Objekt " + c, 2, "Festgeldanlage", balance=0.0),
                    F.acc(cs["kap"], "Kapitalkonto " + self.privates[holder], 2, "Darlehenskonto", balance=0.0)]
            comp.append(here)
            priv[holder].append(F.acc(cs["stake"], "Beteiligung an " + c, 2, "Offline-Konto", balance=0.0))
            self.add(cs["kk"], start, rnd.choice([20000.0, 150000.0]), "Einlage", "Startkapital")
            self.add(cs["immo"], start, rnd.choice([400000.0, 1250000.0, 99999.99]), "Kauf", "Objekt")
            if rnd.random() < 0.7:                          # a loan from the seller of the property
                cs["vd"], cs["lender"] = self.k("c%d.vd" % j), self.iban()
                here.append(F.acc(cs["vd"], "Verkäuferdarlehen " + c, 2, "Darlehenskonto", balance=0.0))
                if classic:
                    self.classic_loan(cs)
                else:
                    self.loan(cs)
            if kind == "mirror":                            # there before the mirror is set up
                days = (date(2026, 2, 3), date(2026, 6, 9)) if classic else sorted(start + timedelta(rnd.randint(0, (today - start).days)) for _ in range(2))
                for d, amt in zip(days, (-700.0, 250.0)):
                    self.add(cs["kap"], d, amt, "Ich", "früher")
            if not classic:
                self.company_life(cs)
            self.co[c] = cs
        self.raw += [a for group in priv + comp for a in group]
        self.accounts = {a["uuid"]: a for a in self.raw}
        for a in self.raw:
            if a["refreshTimestamp"] and today > date(2026, 11, 4):          # (fetched on the world's day: months after the last fetch count nowhere -- late ones: test_valuation, test_random_monthly_checks)
                a["refreshTimestamp"] = F._dt(today)
            if not a["group"]:
                a["balance"] = [[round(sum(t["amount"] for t in self.txs if t["accountUuid"] == a["uuid"]), 2), "EUR"]]

    def classic_loan(self, cs):
        """As before: opened in the first weeks of November 2025, booked from 2026, one rate or a change in 2026."""
        rnd = self.rnd
        cs["opened"] = START + timedelta(days=rnd.randint(0, 20))
        self.add(cs["vd"], cs["opened"], -rnd.choice([300000.0, 1000000.0, 75000.0]), "Verkäufer", "Kaufpreisstundung")
        cs["rate"] = [rnd.choice([0.5, 2.75, 3.0, 6.125])]
        cs["rate_change"] = rnd.choice([None, date(2026, 7, 1), date(2026, 1, 1)])
        if cs["rate_change"]:
            cs["rate"].append(rnd.choice([1.0, 4.5]))
        cs["rates"] = [(date(2025, 11, 1), cs["rate"][0])] + ([(cs["rate_change"], cs["rate"][1])] if cs["rate_change"] else [])
        cs["model"] = rnd.choice(["yearly_base", "remaining_debt_monthly"])
        cs["booking_day"] = rnd.choice(["ultimo", "with_payment"])
        cs["from"] = rnd.choice([date(2026, 1, 1), date(2026, 3, 15), date(2026, 8, 1)])
        cs["annuity"] = rnd.choice([1500.0, 6000.0, 333.33])
        for y, m in months(cs["from"], TODAY):              # paid on the first or a few days later; now and then a month left out
            d = date(y, m, 1) + timedelta(days=rnd.choice([0, 0, 2, 5]))
            if d <= TODAY and rnd.random() < 0.9:
                self.add(cs["kk"], d, -cs["annuity"], "Verkäufer", "Annuität", "Umbuchung", cs["lender"])

    def loan(self, cs):
        """Opened in the first weeks (or anywhere in the first half), booked from the opening or a later day; payments in one of
        the ways (test_worlds.PROFILES: regular, every month alike, a pause of months, almost none, extra payments in one month);
        up to three changes of the rate -- on 1 January, 1 July, any 1st, any day, or right after a pause; 0 % now and then."""
        rnd, today, start = self.rnd, self.today, self.start
        span = (today - start).days
        cs["opened"] = start + timedelta(days=rnd.randint(0, 20) if rnd.random() < 0.7 else rnd.randint(0, span // 2))
        lo, hi = cs["opened"], max(cs["opened"], today - timedelta(days=10))
        f = lo + timedelta(days=rnd.randint(0, (hi - lo).days))
        r = rnd.random()
        f = (f.replace(day=1) + timedelta(days=32)).replace(day=1) if r < 0.5 else f.replace(day=15) if r < 0.65 else cs["opened"] if r < 0.75 else f
        cs["from"] = f = min(max(f, start), today)
        pays = list(months(f, today))
        way = cs["pay"] = rnd.choice(["regular", "regular", "constant", "pause", "quiet", "burst"])
        principal = rnd.choice([300000.0, 1000000.0, 75000.0])
        fit = [a for a in (1500.0, 6000.0, 333.33) if a * (len(pays) + 8) <= 0.7 * principal] or [333.33]
        cs["annuity"] = rnd.choice(fit)
        if cs["annuity"] * (len(pays) + 8) > 0.7 * principal:
            principal = 1000000.0                           # never paid off: the debt stays a debt
        self.add(cs["vd"], cs["opened"], -principal, "Verkäufer", "Kaufpreisstundung")
        pause = None
        if way == "pause" and len(pays) >= 3:
            i = rnd.randint(0, len(pays) - 2)
            pause = (pays[i], pays[min(len(pays) - 1, i + rnd.randint(4, 14))])
        day = rnd.choice([1, 31])
        quiet = set(rnd.sample(range(len(pays)), min(len(pays), rnd.randint(0, 3)))) if way == "quiet" else None
        for i, (y, m) in enumerate(pays):
            if way == "constant":                           # every month on the 1st or the last day
                d = date(y, m, min(day, month_end(y, m).day))
            else:
                d = date(y, m, 1) + timedelta(days=rnd.choice([0, 0, 2, 5]))
            if (way == "quiet" and i not in quiet) or (pause and pause[0] <= (y, m) <= pause[1]) or (way in ("regular", "pause", "burst") and rnd.random() < 0.1):
                continue
            if f <= d <= today:
                self.add(cs["kk"], d, -cs["annuity"], "Verkäufer", "Annuität", "Umbuchung", cs["lender"])
        if way == "burst" and pays:                         # extra payments, several in one month
            y, m = rnd.choice(pays)
            for _ in range(rnd.randint(3, 8)):
                d = date(y, m, rnd.randint(1, month_end(y, m).day))
                if f <= d <= today:
                    self.add(cs["kk"], d, -rnd.choice([500.0, 2500.0, 0.01]), "Verkäufer", "Sondertilgung", "Umbuchung", cs["lender"])
        rates = [(start, rnd.choice([0.5, 2.75, 3.0, 6.125]))]
        days = []
        for _ in range(rnd.choice([0, 0, 1, 1, 2, 3])):
            d = start + timedelta(days=rnd.randint(1, span + 60))
            days.append(rnd.choice([date(d.year, 1, 1), date(d.year, 7, 1), d.replace(day=1), d]))
        if pause and rnd.random() < 0.7:                    # a new rate right after a pause (or as it began)
            y, m = pause[1] if rnd.random() < 0.7 else pause[0]
            days.append(date(y, m, 1) + timedelta(days=32 if rnd.random() < 0.7 else 0))
        for d in sorted(set(d for d in days if d > start)):
            rates.append((d, rnd.choice([0.0, 1.0, 4.5, 2.75, 6.125])))
        cs["rates"] = rates
        cs["model"] = rnd.choice(["yearly_base", "remaining_debt_monthly"])
        cs["booking_day"] = rnd.choice(["ultimo", "with_payment"])
        self.notes.append("%s loan opened %s, from %s, %s%s, rates %s" % (cs["name"], cs["opened"], f, way, " %s..%s" % pause if pause else "",
                                                                           ", ".join("%s %s" % (d, r) for d, r in rates)))

    def company_life(self, cs):
        """What happens in the company before the rules (test_worlds.PROFILES): nothing, a rent each month, almost nothing, a month
        with many payments, or amounts from a cent to a million, in and out."""
        rnd, today, start = self.rnd, self.today, self.start
        way = rnd.choice(["none", "none", "constant", "quiet", "burst", "volatile"])
        span = (today - start).days
        if way == "constant":
            day, x = rnd.choice([1, 15, 31]), rnd.choice([2500.0, 777.77])
            for y, m in months(start, today):
                d = date(y, m, min(day, month_end(y, m).day))
                if start <= d <= today:
                    self.add(cs["kk"], d, x, "Mieter", "Miete", "Miete")
        elif way == "quiet":
            for _ in range(rnd.randint(0, 2)):
                self.add(cs["kk"], start + timedelta(days=rnd.randint(0, span)), rnd.choice([-1234.5, 800.0]), "Zahlung", "")
        elif way == "burst":
            d0 = start + timedelta(days=rnd.randint(0, span))
            for _ in range(rnd.randint(20, 80)):
                d = min(today, max(start, d0.replace(day=rnd.randint(1, month_end(d0.year, d0.month).day))))
                self.add(cs["kk"], d, rnd.choice([-12.5, -89.0, 250.0, -0.01, 1500.0]), "Zahlung", "")
        elif way == "volatile":
            for _ in range(rnd.randint(5, 20)):
                d, sign, x = start + timedelta(days=rnd.randint(0, span)), rnd.choice([1, -1]), max(0.01, round(10 ** rnd.uniform(-2, 6), 2))
                while x in PAID:                    # (a payment's amount: see PAID)
                    x = max(0.01, round(10 ** rnd.uniform(-2, 6), 2))
                self.add(cs["kk"], d, sign * x, "Zahlung", "")
        if way != "none":
            self.notes.append("%s: %s" % (cs["name"], way))

    def iban(self):
        self.n_iban += 1
        return "DE%02d%04d" % (90 + self.n, self.n_iban)          # made up, not of the form of a real IBAN

    def add(self, key, d, amount, name, purpose, cat="", counter=""):
        t = F.tx(key, d, round(amount, 2), name, purpose, cat, counter)
        self.txs.append(t)
        return t

    def config(self, directory):
        cfg = core.merged_config(config_for_test(os.path.join(directory, "Belege")))
        cfg["balance"] = {"months_back": 24}
        cfg["cashflow"] = {}
        cfg["tax"] = {}
        cfg["areas"] = [{"id": F.uid(self.k("p%d" % i)), "name": p, "kind": "private", "main_area": i == 0,
                         "accounts": [F.uid(self.k("p%d" % i)) + " | " + p]} for i, p in enumerate(self.privates)]
        cfg["areas"] += [{"id": F.uid(cs["group"]), "name": c, "kind": "company", "share": cs["share"], "accounts": [F.uid(cs["group"]) + " | " + c]}
                         for c, cs in self.co.items()]
        cfg["companies"], cfg["account_mirrors"], cfg["loans"] = [], [], []
        for c, cs in self.co.items():
            if cs["kind"] == "rule":
                cs["cycle"] = self.rnd.choice(["daily", "monthly"])
                retro = "2026-06-01" if self.classic else (self.today - timedelta(days=self.rnd.randint(0, (self.today - self.start).days))).replace(day=1).isoformat()
                cs["retro"] = self.rnd.choice(["", retro, "all"])
                cfg["companies"].append(dict(area=F.uid(cs["group"]), participation=F.uid(cs["stake"]) + " | B",
                                             retroactive_from=cs["retro"], cycle=cs["cycle"]))
            else:
                cs["mirror_from"] = self.rnd.choice(["", "all"])
                cfg["companies"].append(dict(area=F.uid(cs["group"])))
                cfg["account_mirrors"].append({"a": F.uid(cs["stake"]) + " | M", "b": F.uid(cs["kap"]) + " | T", "from_date": cs["mirror_from"]})
            if cs["vd"]:
                rates = [{"from_date": d.isoformat(), "percent": r} for d, r in cs["rates"]]
                cfg["loans"].append({"name": "Darlehen " + c, "loan_account": F.uid(cs["vd"]) + " | Verkäuferdarlehen",
                                     "source_accounts": [F.uid(cs["kk"]) + " | Konto"], "detection": {"counter_iban": cs["lender"]},
                                     "from_date": cs["from"].isoformat(),
                                     "interest": {"model": cs["model"], "rate_list": rates, "booking_day": cs["booking_day"]},
                                     "booking": {"counterparty": "Verkäufer", "category_repayment": "Umbuchung", "category_interest": "Zinsen"}})
        return cfg

    def rate_at(self, cs, d):
        """The rate on a day, as the list says: the last change on or before it (0: none yet)."""
        return ([0.0] + [r for day, r in cs["rates"] if day <= d])[-1]

    def describe(self):
        return "; ".join(["%s %s %s%s" % (c, cs["kind"], round(cs["share"], 4), (" loan %s %s %s %s" % (cs["model"], cs["rate"] if self.classic else "", cs["booking_day"], cs["from"])) if cs["vd"] else "")
                          for c, cs in self.co.items()] + self.notes)


class _Day(date):
    """date.today() in core: the day of the world (test_e2e.patch_today fixes its own)."""
    now = TODAY

    @classmethod
    def today(cls):
        return cls.now


class RuleWorlds(test_fuzz.FuzzTests):
    test_random_runs = None             # (test_fuzz's own run is not repeated here)

    def tearDown(self):
        patch_today()                   # date.today() as for the other tests again
        super().tearDown()

    # -- what must always hold (as in test_fuzz, with the accounts of this world's rules) ----------------------------------
    def check(self, where):
        targets = {F.uid(cs[k]) for cs in self.w.co.values() for k in ("stake", "kap", "vd") if cs[k]}
        seen = {}
        for t in self.txs():
            for m in marks_in(t.get("purpose")):
                key = (t["accountUuid"], m)
                self.assertNotIn(key, seen, "%s: a mark twice in an account (%s)" % (where, m))
                seen[key] = True
        for t in self.kontor_txs():
            self.assertIn(t["accountUuid"], targets, "%s: booked into an account outside the rules" % where)
        for b in MockBridge.instances:
            self.assertFalse([x for x in b.written if x[0] == "set"], "%s: an existing booking was changed" % where)
        now = {t["id"]: t for t in self.txs()}
        for i, t in self.frozen.items():
            self.assertEqual(now.get(i), t, "%s: a booking of yours changed" % where)

    def setup_world(self, seed):
        rnd = random.Random(seed)
        # a share of the worlds as before (one time, 1 Nov 2025 to 4 Nov 2026) -- decided apart from the seed's own draws, so they
        # are the worlds these seeds built before (and what a night found before, test_worlds.LEGACY, stays what it was)
        classic = seed in W.LEGACY or random.Random("rule activity %d" % seed).random() < CLASSIC
        self.w = w = World(rnd, seed % 1000, classic)
        self.today = _Day.now = w.today
        core.date = _Day
        MockBridge.state = {"accounts": copy.deepcopy(w.raw), "txs": [copy.deepcopy(t) for t in w.txs]}
        MockBridge.instances = []
        self.cfg = w.config(self.dir)
        self.valued(seed)
        self.store.save("config.json", self.cfg)
        self.store.save("state.json", {})
        self.frozen = {t["id"]: copy.deepcopy(t) for t in self.txs()}
        self.payments, self.later = [], []
        return rnd

    def valued(self, seed):
        """Some companies valued by a method of their own (valuation.py): net asset value with market values for the property from
        some day on, with or without limited liability; or EBITDA x multiple -- known where rent came in for twelve months and no
        payment in them lacks a category. Drawn apart: a seed keeps its world -- and those a night found before stay as they were."""
        vr = random.Random("valuation %d" % seed)
        for n, cs in enumerate(self.w.co.values()):
            cs["value"], cs["worths"], cs["limited"] = "area", [], False
            if cs["kind"] != "rule" or seed in F.FOUND or seed in W.LEGACY or vr.random() > 0.35:
                continue
            cs["value"], cs["limited"] = vr.choice(["substance", "substance", "ebitda"]), vr.random() < 0.5
            v = {"method": cs["value"]}
            if cs["value"] == "substance":
                span = (self.w.today - self.w.start).days
                cs["worths"] = sorted({self.w.start + timedelta(days=vr.randint(0, span)): vr.choice([0.0, 99999.99, 750000.0, 1400000.5]) for _ in range(vr.randint(0, 3))}.items())
                v["worths"] = [{"account": F.uid(cs["immo"]) + " | Objekt", "amount": x, "from_date": d.isoformat(), "reason": "Gutachten"} for d, x in cs["worths"]]
            else:
                cs["factor"] = vr.choice([4, 6.5])
                v["multiples"] = [{"from_date": "", "factor": cs["factor"]}]
            next(c for c in self.cfg["companies"] if c["area"] == F.uid(cs["group"]))["valuation"] = v
            if cs["limited"]:
                next(a for a in self.cfg["areas"] if a["id"] == F.uid(cs["group"]))["form"] = "corporation"
            self.w.notes.append("%s by %s%s %s" % (cs["name"], cs["value"], " limited" if cs["limited"] else "", cs["worths"]))
        self.cfg = core.merged_config(self.cfg)

    @staticmethod
    def worth(led, cs, day=None):
        """What a company is worth at the end of a day (None: now): its accounts' balances, the property at its market value
        from that value's day on -- or twelve finished months' rent x multiple with its accounts (None: unknown -- fewer months, a
        payment without a category, no earnings); with limited liability never below nothing. Computed here without Kontor's code."""
        total = 0.0
        if cs["value"] == "ebitda":
            at, own = day or core.date.today(), led.transactions(F.uid(cs["kk"]))
            to = at if at.month != (at + timedelta(days=1)).month and day is not None else date(at.year, at.month, 1) - timedelta(days=1)
            since = date(to.year, 1, 1) if to.month == 12 else date(to.year - 1, to.month + 1, 1)
            within = [t for t in own if since <= t.booking_date <= to]
            rent = round(sum(t.amount for t in within if t.category_path == "Miete"), 2)
            if not own or min(t.booking_date for t in own) >= date(since.year + since.month // 12, since.month % 12 + 1, 1) \
                    or [t for t in within if not t.category_path] or rent <= 0:
                return None
            total = exact(rent, cs["factor"])
        for a in led.descendants(F.uid(cs["group"])):
            if cs["value"] == "ebitda" and a.uuid == F.uid(cs["immo"]):          # (what the business earns its rent with: in the multiple)
                continue
            x = led.accounts[a.uuid].balance if day is None else led.balance_at(a.uuid, day)
            entered = [v for d, v in cs["worths"] if day is None or d <= day] if a.uuid == F.uid(cs["immo"]) else []
            total += entered[-1] if entered else x
        return max(round(total, 2), 0.0) if cs["limited"] and cs["value"] != "area" else round(total, 2)

    # -- payments between you and a company with a mirror (drawn apart from the world's steps: a seed keeps its steps) -------
    PAID = PAID

    def bank(self, key, day, amount, counter, text):
        """A booking of a bank account whose counter IBAN is that of another account of the world."""
        t = self.add(key, day, amount, text)
        t["accountNumber"] = self.w.accounts[F.uid(counter)]["iban"]
        self.frozen[t["id"]] = copy.deepcopy(t)
        return t

    def payment(self, pr):
        """A contribution (or withdrawal) between your Giro and a company with a mirror: out on one day, in up to five days
        later; booked by hand against the stake or the capital account on the day its bank account moved -- the side the money
        left ("now", "later": the credit comes in a later step, "never"), the side it came into ("credit"), or both. What Kontor
        must mirror, on which day, is noted for payments_right."""
        ms = [cs for cs in self.w.co.values() if cs["kind"] == "mirror"]
        if not ms:
            return
        if self.later and pr.random() < 0.5:
            self.later.pop(pr.randrange(len(self.later)))()
            return
        pool = [x for x in self.PAID if x not in {p["amount"] for p in self.payments}]
        if not pool:
            return
        cs, x, inward, gap = pr.choice(ms), pr.choice(pool), pr.random() < 0.6, pr.choice([0, 1, 1, 2, 3, 5])
        d = self.ago(pr.randint(gap, 25))
        then = min(d + timedelta(days=gap), self.today)
        giro = self.w.k("p%d.giro" % cs["holder"])
        src, dst = (giro, cs["kk"]) if inward else (cs["kk"], giro)
        left, came = (cs["stake"], cs["kap"]) if inward else (cs["kap"], cs["stake"])      # the side the money left, came into
        own = {cs["stake"]: x if inward else -x, cs["kap"]: -x if inward else x}            # your claim grows, the debt to you
        how = pr.choice(["now", "now", "later", "never", "credit", "both", "both later"])
        recent = (self.today - d).days <= rules.MIRROR_WAIT_DAYS
        if how == "never" and recent:
            how = "later"                                   # it still waits: it comes after all
        if how == "both later" and not recent:
            how = "both"                                    # (both booked, nothing there after the waiting: two to check)
        self.bank(src, d, -x, dst, "Einlage" if inward else "Entnahme")
        credit = lambda: self.bank(dst, then, x, src, "Einlage" if inward else "Entnahme")
        p = dict(amount=x, cs=cs, how=how, out=d, came=then, expect=[], none=[])
        if how in ("now", "credit", "both"):
            credit()
        if how in ("later", "both later"):
            def comes():
                credit(); p["arrived"] = True
            self.later.append(comes)
        if how in ("now", "later", "never", "both", "both later"):
            t = self.add(left, d, own[left], "von Hand")
            waits = how == "later" and (self.today - d).days <= rules.MIRROR_WAIT_DAYS
            days = {then} if how == "now" or waits else {d} if how == "never" else {d, then}
            p["waits"] = t["id"] if waits else None
            (p["none"] if how.startswith("both") else p["expect"]).append((t["id"], F.uid(came), days))
        if how in ("credit", "both", "both later"):             # both later: the company's side booked before the money came
            t = self.add(came, then, own[came], "von Hand")
            (p["none"] if how.startswith("both") else p["expect"]).append((t["id"], F.uid(left), {d}))
            if how == "both later":
                p["held"] = t["id"]
        self.payments.append(p)

    def waiting_right(self, where):
        """While its credit is not there (and five days have not passed): nothing mirrored."""
        marks = {m for t in self.txs() for m in marks_in(t.get("purpose"))}
        for p in self.payments:
            for oid in (p.get("waits"), p.get("held")):
                if oid and not p.get("arrived"):
                    self.assertNotIn(rules.MIRROR_TAG + str(oid), marks, "%s: %s mirrored before its credit came in" % (where, p["amount"]))

    def arrive_all(self):
        while self.later:
            self.later.pop()()

    def payments_right(self, where):
        """Every payment mirrored on the day its money came into the other side's account (on the original's day where it
        never came; either, where it came only after the five days), both ends booked by hand a pair -- nothing mirrored."""
        marks = {m: t for t in self.txs() for m in marks_in(t.get("purpose"))}
        for p in self.payments:
            if p["cs"]["mirror_from"] != "all":
                continue
            at = "%s: payment %s (%s, out %s, in %s)" % (where, p["amount"], p["how"], p["out"], p["came"])
            for oid, acct, days in p["expect"]:
                t = marks.get(rules.MIRROR_TAG + str(oid))
                self.assertIsNotNone(t, at + " not mirrored")
                self.assertEqual(t["accountUuid"], acct, at)
                self.assertIn(mm_bridge.local_date(t["bookingDate"]), days, at)
            for oid, _, _ in p["none"]:
                self.assertNotIn(rules.MIRROR_TAG + str(oid), marks, at + " mirrored, though booked on both sides")

    def settle(self, rnd, where):
        self.cfg["dry_run"] = True
        self.cfg["not_book"] = []
        for _ in range(10):
            if not self.run_once(self.cfg, True)["proposals"]:
                break
            self.approve(self.cfg, rnd, part=False)
            self.check(where + " settling")
        end = self.end = self.run_once(self.cfg, True)
        self.assertEqual(end["proposals"], [], "%s: something is still to book" % where)
        return core.fetch(MockBridge(True), self.cfg, self.today)

    def participations_right(self, led, where):
        for c, cs in self.w.co.items():
            if cs["kind"] != "rule":
                continue
            today = rules.plan_all(led.fork(), core.merged_config(self.cfg), self.today).values[F.uid(cs["group"])]
            self.assertEqual((today["value"], bool(today["unknown"])), (self.worth(led, cs), self.worth(led, cs) is None), "%s: %s %s" % (where, c, today))
            # the value to the cent, then share x value -- exactly, half a cent up
            if cs["cycle"] == "daily":
                value = self.worth(led, cs)
                if value is None:                           # unknown today: what was booked last stays, nothing is proposed (checked by settle)
                    continue
                self.assertAlmostEqual(led.accounts[F.uid(cs["stake"])].balance, exact(value, cs["share"]), 2, "%s: %s participation" % (where, c))
            else:
                end_of = date(self.today.year, self.today.month, 1) - timedelta(days=1)
                then = self.worth(led, cs, end_of)
                if then is None:
                    continue
                if cs["retro"] not in ("", "all") and date.fromisoformat(cs["retro"]) > end_of:
                    then = 0.0                              # booked from this month on: nothing due before its end
                self.assertAlmostEqual(led.balance_at(F.uid(cs["stake"]), end_of), exact(then, cs["share"]), 2,
                                       "%s: %s participation at the end of last month" % (where, c))

    def booked_right(self, led, where):
        """Behind each count on the rules page (a click lists them): what the rule counts as booked, newest first, nothing
        planned (everything is booked) -- every value adjustment of a participation once, every booking of a loan Kontor made
        (its repayments and interest), a mirror's count its mirrored."""
        res = rules.plan_all(led, core.merged_config(self.cfg), self.today)
        for pv in res.preview:
            items, at = pv["booked_items"], "%s: %s %s booked" % (where, pv["kind"], pv.get("i", pv.get("area")))
            self.assertEqual(len(items), min(pv["booked"], 300), at)
            self.assertEqual([x["date"] for x in items], sorted((x["date"] for x in items), reverse=True), at)
            self.assertFalse([x for x in items if x["planned"]], at)
            # ... by number for "Umsätze & Belege": each once, in MoneyMoney (none planned), newest first, among those listed
            by_id = {t.id: t for t in led.txs}
            got = [by_id.get(x) for x in pv["booked_ids"]]
            self.assertEqual((None in got, len(set(pv["booked_ids"])), [t for t in got if t and getattr(t, "planned", False)]), (False, len(got), []), at)
            self.assertLessEqual(len(got), pv["booked"], at)
            self.assertEqual([t.booking_date for t in got], sorted((t.booking_date for t in got), reverse=True), at)
            if pv["booked"] <= 300:
                self.assertFalse(Counter(round(t.amount, 2) for t in got) - Counter(round(x["amount"], 2) for x in items), at)
            kontor = Counter(round(x["amount"], 2) for x in items if not x["hand"])
            if pv["kind"] == "participation":
                self.assertEqual(kontor, Counter(round(t.amount, 2) for t in led.transactions(pv["target"])
                                                 if any(rules.is_value_tag(m) for m in marks_in(t.purpose))), at)
                self.assertEqual(sum(kontor.values()), pv["booked"], at)
            elif pv["kind"] == "loans":
                acc = led.resolve(self.cfg["loans"][pv["i"]]["loan_account"])
                self.assertEqual(kontor, Counter(round(t.amount, 2) for t in led.transactions(acc.uuid)
                                                 if any(m.startswith(("#kontor-tx-", "#kontor-zins-")) for m in marks_in(t.purpose))), at)
            elif pv["kind"] == "mirror":
                self.assertEqual(pv["booked"], pv["mirrored"], at)

    def mirrors_complete(self, where, touched):
        for c, cs in self.w.co.items():
            if cs["kind"] != "mirror" or cs["mirror_from"] != "all" or c in touched:
                continue
            mine = sorted(round(t["amount"], 2) for t in self.txs() if t["accountUuid"] == F.uid(cs["stake"]))
            theirs = sorted(round(-t["amount"], 2) for t in self.txs() if t["accountUuid"] == F.uid(cs["kap"]))
            self.assertEqual(mine, theirs, "%s: %s mirror incomplete" % (where, c))

    def loans_exact(self, led, where):
        """Every payment its repayment, every month its interest -- computed here as the contract says. No interest where there
        is nothing to compute it from: on a yearly base, the year the loan began (no balance at the start of the year); on the
        remaining debt, the month it began (no debt at the end of the month before); and nothing at 0 %."""
        for c, cs in self.w.co.items():
            if not cs["vd"]:
                continue
            vd, at = F.uid(cs["vd"]), "%s: %s loan" % (where, c)
            booked = {m: t for t in self.txs() if t["accountUuid"] == vd for m in marks_in(t.get("purpose"))}
            pays = sorted((t for t in self.txs() if t["accountUuid"] == F.uid(cs["kk"]) and t.get("accountNumber") == cs["lender"]
                           and mm_bridge.local_date(t["bookingDate"]) >= cs["from"]), key=lambda t: (t["bookingDate"], t["id"]))
            for p in pays:
                r = booked.get("#kontor-tx-%d" % p["id"])
                self.assertIsNotNone(r, "%s: payment of %s without repayment" % (at, mm_bridge.local_date(p["bookingDate"])))
                self.assertAlmostEqual(r["amount"], -p["amount"], 2, at)
            paid_ids = {"#kontor-tx-%d" % p["id"] for p in pays}
            self.assertFalse([m for m in booked if m.startswith("#kontor-tx-") and m not in paid_ids], "%s: a repayment without its payment" % at)
            due = set()                                     # the months whose interest is due by now
            rate_at = lambda d: self.w.rate_at(cs, d)
            for y, m in months(cs["from"], self.today):
                paid = sorted(mm_bridge.local_date(p["bookingDate"]) for p in pays if (mm_bridge.local_date(p["bookingDate"]).year, mm_bridge.local_date(p["bookingDate"]).month) == (y, m))
                days = paid if cs["booking_day"] == "with_payment" and paid else [month_end(y, m)]
                # with the payment: on the day of the month's first payment Kontor knew of (one entered later, earlier in the
                # month, does not move it -- nothing is changed afterwards)
                if min(days) > self.today or max(days) < cs["from"]:
                    continue
                z = booked.get("#kontor-zins-%04d-%02d" % (y, m))
                if cs["model"] == "yearly_base" and cs["opened"] > date(y - 1, 12, 31):
                    want = 0.0                              # no balance at the start of the year
                elif cs["model"] == "yearly_base":
                    base = abs(led.balance_at(vd, date(y - 1, 12, 31)))
                    yearly = exact(base, rate_at(date(y, 1, 1)), 100)
                    per = exact(yearly, 1, 12)
                    want = round(yearly - 11 * per, 2) if m == 12 else per
                else:
                    want = exact(abs(led.balance_at(vd, date(y, m, 1) - timedelta(days=1))), rate_at(date(y, m, 1)), 1200)
                if want < 0.005:
                    self.assertIsNone(z, "%s: interest for %02d/%d, from nothing" % (at, m, y))
                    continue
                due.add("#kontor-zins-%04d-%02d" % (y, m))
                self.assertIsNotNone(z, "%s: no interest for %02d/%d" % (at, m, y))
                self.assertIn(mm_bridge.local_date(z["bookingDate"]), days, "%s: interest %02d/%d on its day" % (at, m, y))
                self.assertAlmostEqual(z["amount"], -want, 2, "%s: interest %02d/%d" % (at, m, y))
            self.assertFalse([m for m in booked if m.startswith("#kontor-zins-") and m not in due], "%s: interest for a month not due" % at)

    # -- the runs -----------------------------------------------------------------------------------------------------------
    def ago(self, days, this_month=False):
        """A day some days before the world's day -- not before its first (this_month: nor before the 1st of this month: a loan
        payment entered later, dated before interest Kontor booked already, would not change that interest -- by design)."""
        return max(self.w.start, self.today.replace(day=1) if this_month else self.w.start, self.today - timedelta(days=days))

    def not_before_interest(self, cs, day):
        """Nor before this month's interest Kontor booked already on the loan: on the last day of a month without a payment it
        books at the month's end -- a payment entered after that, dated earlier, leaves it there (the same design as ago)."""
        tag = "#kontor-zins-%04d-%02d" % (self.today.year, self.today.month)
        return max([day] + [mm_bridge.local_date(t["bookingDate"]) for t in self.txs()
                            if t["accountUuid"] == F.uid(cs["vd"]) and tag in marks_in(t.get("purpose"))])

    def book_today(self, td, where, cs=None):
        """"Heute buchen" beside a company booked monthly: the Soll its card shows (the rules' preview, as the page asks for
        it), then core.plan_today and the run App.book_today starts with it -- only the value adjustments of its own rule, the
        participation then at share x today's value to the cent, exactly what was planned; once a day (again: already booked).
        What else waits in the company's accounts (and a company's it holds): refused with its number -- approved as under
        Auto-Buchungen, then pressed again. A company booked daily: refused."""
        cos = [c for c in self.w.co.values() if c["kind"] == "rule"]
        if not cos:
            return
        again, cs = cs is None, cs or td.choice(cos)
        area, at = F.uid(cs["group"]), "%s: book today (%s%s)" % (where, cs["cycle"], "" if again else ", after approving")
        stake = F.uid(cs["stake"])
        led = core.fetch(MockBridge(True), self.cfg, self.today)
        st = self.store.load("state.json") or {}
        lg = led.fork()
        plain = rules.plan_all(lg, core.merged_config(self.cfg), self.today, seen=rules.Seen.from_state(st.get("seen"), lg, self.today))
        pv = next(p for p in plain.preview if p["kind"] == "participation" and p["area"] == area)
        code, res = core.plan_today(led, self.cfg, st, area, self.today, pv["soll"] if pv.get("soll") is not None else 0.0)
        if cs["cycle"] == "daily":
            self.assertEqual((code, res.get("error")), (409, core.tr("s_heute_nur_monatlich")), at)
            return
        if pv.get("soll") is None:
            self.assertEqual((code, res.get("error")), (409, core.tr("s_heute_siehe_hinweise")), at)
            return
        if pv["booked_today"]:
            self.assertEqual((code, res.get("error")), (409, core.tr("s_heute_schon_gebucht")), at)
            return
        inside, grew = {stake} | {a.uuid for a in led.descendants(area)}, True
        while grew:                                         # (and the companies whose participation lies inside)
            more = {a.uuid for c2 in self.w.co.values() if c2["kind"] == "rule" and F.uid(c2["stake"]) in inside
                    for a in led.descendants(F.uid(c2["group"]))} - inside
            inside, grew = inside | more, bool(more)
        others = [p for p in plain.proposals if p.account_uuid in inside and not (p.account_uuid == stake and p.kind == "value")]
        if others:                                          # waiting there: approved where it is shown first
            self.assertEqual((code, res.get("error")), (409, core.trn("s_heute_erst_freigeben", len(others))), at)
            if again:
                self.approve(self.cfg, td, part=False)
                self.check(at + " approved")
                self.book_today(td, where, cs)
            return
        self.assertEqual(code, 200, "%s: %s" % (at, res))
        self.assertNotIn(rules.TODAY_KEY, self.cfg, at)
        if "approve" not in res:                            # nothing to book: the balance is the value already
            self.assertAlmostEqual(led.accounts[stake].balance, pv["soll"], 2, at)
            return
        self.assertFalse([k for k in res["approve"] if not k.startswith(stake + "|")], at + ": more than its own value adjustments")
        before = {t["id"] for t in self.txs()}
        r = self.run_once(res["config"], False, res["approve"])
        self.assertNotIn(core.tr("s_betraege_geaendert"), r["warnings"], at)
        new = [t for t in self.txs() if t["id"] not in before]
        self.assertEqual((len(new), r["booked_count"]), (len(res["approve"]), len(res["approve"])), at)
        self.assertFalse([t for t in new if t["accountUuid"] != stake], at + ": booked beside the participation")
        made = {t["accountUuid"] + "|" + m: t["amount"] for t in new for m in marks_in(t.get("purpose"))}
        for k, v in res["approve"].items():
            self.assertAlmostEqual(made.get(k), v["shown"], 2, at)
        tag = rules.value_tag_of(self.today)                # (today's own only where the month ends left a difference)
        dated = [t for t in new if t["accountUuid"] == F.uid(cs["stake"]) and any(m.startswith(tag) for m in marks_in(t.get("purpose")))]
        led = core.fetch(MockBridge(True), self.cfg, self.today)
        value = self.worth(led, cs)
        self.assertAlmostEqual(led.accounts[F.uid(cs["stake"])].balance, exact(value, cs["share"]), 2, at + ": not share x today's value")
        self.assertAlmostEqual(led.accounts[F.uid(cs["stake"])].balance, pv["soll"], 2, at + ": not the Soll shown")
        st = self.store.load("state.json") or {}
        second = core.plan_today(led, self.cfg, st, area, self.today, pv["soll"])
        self.assertEqual(second, (409, {"error": core.tr("s_heute_schon_gebucht")}) if dated else (200, {"text": core.tr("s_heute_nichts")}), at)
        # the approval list after it: as a sync plans it with the settings as saved (the other companies' still wait) -- nothing
        # waiting: what was just booked (as after any approval)
        waits = sorted(p["key"] for p in self.run_once(self.cfg, True)["proposals"])
        self.assertEqual(sorted(p["key"] for p in r["proposals"]), waits or sorted(res["approve"]), at)

    def clean(self, seed):
        rnd = self.setup_world(seed)
        pr = random.Random("payments %d" % seed)
        td = random.Random("book today %d" % seed)          # (drawn apart: the world's own draws stay as they were)
        w, where = self.w, "seed %d clean (%s)" % (seed, self.w.describe())
        for i in range(rnd.randint(3, 10)):
            act = rnd.choice(["sync", "auto", "approve", "approve", "pay", "mirror", "loanpay"])
            at = "%s step %d (%s)" % (where, i, act)
            if act == "sync":
                self.run_once(self.cfg, True)
            elif act == "auto":                             # booking fully automatically: what is new since the last check
                self.cfg["dry_run"] = False
                self.run_once(self.cfg, False)
                self.cfg["dry_run"] = True
            elif act == "approve":
                self.approve(self.cfg, rnd)
            elif act == "pay":                              # a company's value moves
                cs = rnd.choice(list(w.co.values()))
                self.add(cs["kk"], self.ago(rnd.randint(0, 40)), rnd.choice([-1234.5, 800.0, 0.01, 96.25]), "Zahlung")
            elif act == "mirror":
                ms = [cs for cs in w.co.values() if cs["kind"] == "mirror"]
                if ms:
                    cs = rnd.choice(ms)
                    self.add(rnd.choice([cs["stake"], cs["kap"]]), self.ago(rnd.randint(0, 20)), rnd.choice([-300.0, 120.0, 55.55]), "Einlage/Entnahme")
            elif act == "loanpay":                          # an extra payment to the seller
                ls = [cs for cs in w.co.values() if cs["vd"]]
                if ls:
                    cs = rnd.choice(ls)
                    t = self.add(cs["kk"], self.not_before_interest(cs, self.ago(rnd.randint(0, 3), this_month=True)), -rnd.choice([500.0, 2500.0]), "Sondertilgung")
                    t["accountNumber"], t["name"] = cs["lender"], "Verkäufer"
                    self.frozen[t["id"]] = copy.deepcopy(t)
            self.check(at)
            self.waiting_right(at)
            if pr.random() < 0.4:
                self.payment(pr)
                self.check(at + " payment"); self.waiting_right(at + " payment")
            if td.random() < 0.3:
                self.book_today(td, at)
                self.check(at + " book today"); self.waiting_right(at + " book today")
        self.arrive_all()
        led = self.settle(rnd, where)
        self.participations_right(led, where)
        self.booked_right(led, where)
        self.mirrors_complete(where, ())
        self.payments_right(where)
        self.assertFalse([x for x in self.end["warnings"] if "Spiegelbuchung" in x or "gespiegelte" in x], where)
        self.assertFalse(self.end["waits"], where)          # nothing waits any more (what waits is kept apart: no dot)
        self.loans_exact(led, where)
        self.assertFalse([w for w in self.end["warnings"] if "passen nicht mehr" in w], where)      # no interest on a changed debt

    def changed(self, seed):
        rnd = self.setup_world(seed)
        pr = random.Random("payments changed %d" % seed)
        w, where = self.w, "seed %d changed (%s)" % (seed, self.w.describe())
        touched = set()
        for i in range(rnd.randint(8, 18)):
            auto = rnd.random() < 0.35
            self.cfg["dry_run"] = not auto
            act = rnd.choice(["sync", "approve", "reject", "delete", "change", "pay", "mirror", "again", "unmark", "redate", "original", "renumber"])
            at = "%s step %d (%s%s)" % (where, i, act, "/auto" if auto else "")
            if act == "sync":
                self.run_once(self.cfg, not auto)
            elif act == "approve":
                self.approve(self.cfg, rnd)
            elif act == "reject":
                rows = self.run_once(self.cfg, True)["proposals"]
                if rows:
                    p = rnd.choice(rows)
                    self.cfg["not_book"] = [x for x in self.cfg.get("not_book") or [] if x["key"] != p["key"]] + [core.not_booked_entry(p, p["key"])]
                xr = random.Random("reject new %d %d" % (seed, i))     # (drawn apart: the world's own draws stay as they were)
                if rows and xr.random() < 0.5:
                    self.reject_new(rows, xr, at)
            elif act == "again" and self.cfg.get("not_book"):
                self.cfg["not_book"].remove(rnd.choice(self.cfg["not_book"]))
            elif act == "delete" and self.kontor_txs():
                self.remove(rnd.choice(self.kontor_txs()))
            elif act == "change":
                vals = [t for t in self.kontor_txs() if any(rules.is_value_tag(m) for m in marks_in(t["purpose"]))]
                if vals:
                    t = rnd.choice(vals); d = rnd.choice([-40.0, 15.5])
                    t["amount"] = round(t["amount"] + d, 2); b = self.balance(t["accountUuid"]); b[0] = round(b[0] + d, 2)
            elif act == "pay":
                cs = rnd.choice(list(w.co.values()))
                self.add(cs["kk"], self.ago(rnd.randint(0, 50)), rnd.choice([-1234.5, 800.0, 96.25]), "Zahlung")
            elif act == "mirror":
                ms = [cs for cs in w.co.values() if cs["kind"] == "mirror"]
                if ms:
                    cs = rnd.choice(ms)
                    self.add(rnd.choice([cs["stake"], cs["kap"]]), self.ago(rnd.randint(0, 20)), rnd.choice([-300.0, 120.0]), "Einlage/Entnahme")
            elif act == "unmark" and self.kontor_txs():
                t = rnd.choice(self.kontor_txs())
                t["purpose"] = TAG_RE.sub("", t["purpose"]).strip(" ·")
                touched.update(c for c, cs in w.co.items() if t["accountUuid"] in (F.uid(cs["stake"]), F.uid(cs["kap"])))
            elif act == "redate" and self.kontor_txs():
                t = rnd.choice(self.kontor_txs())
                t["bookingDate"] = t["valueDate"] = t["bookingDate"] + timedelta(days=rnd.choice([-3, -1, 2]))
            elif act in ("original", "renumber"):
                ms = [cs for cs in w.co.values() if cs["kind"] == "mirror"]
                mine = [t for t in self.txs() if not marks_in(t.get("purpose")) and any(t["accountUuid"] in (F.uid(cs["stake"]), F.uid(cs["kap"])) for cs in ms)]
                if mine:
                    t = rnd.choice(mine)
                    touched.update(c for c, cs in w.co.items() if t["accountUuid"] in (F.uid(cs["stake"]), F.uid(cs["kap"])))
                    if act == "original" and rnd.random() < 0.5:
                        self.remove(t)
                    elif act == "original":
                        d = rnd.choice([-10.0, 33.3]); t["amount"] = round(t["amount"] + d, 2); b = self.balance(t["accountUuid"]); b[0] = round(b[0] + d, 2)
                        self.frozen[t["id"]] = copy.deepcopy(t)
                    else:                                    # deleted and entered again in MoneyMoney: a new number
                        self.remove(t)
                        again = self.add(next(k for k, u in F.U.items() if u == t["accountUuid"]), date(2026, 1, 1), t["amount"], t["purpose"])
                        again.update({k: t[k] for k in ("bookingDate", "valueDate", "name", "accountNumber", "category", "categoryPath")})
                        self.frozen[again["id"]] = copy.deepcopy(again)
            self.check(at)
            if pr.random() < 0.3:
                self.payment(pr)
                self.check(at + " payment")
        self.arrive_all()
        led = self.settle(rnd, where)
        self.participations_right(led, where)
        self.mirrors_complete(where, touched)

    def reject_new(self, rows, xr, where):
        """✕ on a row the approval list showed only after bookings left out ("new": the last check's list does not hold it):
        under "Not booked" as it was shown -- day, account, kind, amount --, not by its key alone (an empty row there before);
        the values right in the end all the same (settle: the participations to the cent)."""
        import service
        st = self.store.load("state.json") or {}
        led = core.fetch(MockBridge(True), self.cfg, self.today)
        base = {p["key"] for p in (st.get("last_run") or {}).get("proposals") or []}
        hold = sorted(p["key"] for p in rows if xr.random() < 0.5)
        new = [x for x in core.plan_pending(led, self.cfg, st, self.today, set(hold)) if x["key"] not in base]
        if not new:
            return
        p = xr.choice(new)
        app = mock.Mock(store=self.store, config=copy.deepcopy(self.cfg), ledger=led)
        app.save_config = lambda c: app.config.update(c)
        with mock.patch.object(service, "date", _Day):
            service.hold_back_bookings(app, [p["key"]], hold)
        self.cfg["not_book"] = app.config["not_book"]
        e = next(x for x in self.cfg["not_book"] if x["key"] == p["key"])
        self.assertEqual((e.get("date"), e.get("amount"), e.get("kind"), e.get("account")),
                         (p["date"], round(p["amount"], 2), p["kind"], (p["account_name"] or p["account"])[:120]), "%s: new row %s" % (where, p["key"]))
        if os.environ.get("KONTOR_REJECT_NEW_LOG"):
            print("reject new", where, p["kind"], p["key"][-24:])

    def test_random_rule_worlds(self):
        for seed in F.fuzz_seeds("Regel-Welten"):
            with self.subTest(seed=seed), F.case(seed):
                reset_mock(); patch_today()
                self.clean(seed)
                reset_mock()
                self.changed(seed)


class TransferCredits(unittest.TestCase):
    """Payments of one amount between your accounts and a company's, their credits there naming the payer or not, strangers'
    credits of that amount in between, now and then a credit from another of your accounts: which credit is which payment's
    (the day each stake is mirrored on). Checked without Kontor's choice: no booking twice; never a credit naming another of
    your accounts that has a booking of the amount within the days (without one: a sub-account's, the bank named the main
    account); of all choices the best -- most pairs, then most credits naming their payment's account, then most bookings
    naming an account of the other area (a payment without IBAN is not taken before one naming the credit's account), then the
    older payments' money arrived, then the days closest (their squares; a credit before its payment twice) -- found by trying
    every one; the same whatever order the bookings come in."""
    GIRO, BROKER, KK = "DE02120300000000202051", "DE02100500000054540402", "DE02701500000000594938"

    def world(self, rnd):
        import test_rules as TR
        mine = {"priv.giro": self.GIRO, "priv.tr": self.BROKER, "gb.kk": self.KK}
        inward, base, txs = rnd.random() < 0.7, date(2026, 9, 22), []
        x = rnd.choice([4000.0, 1500.0, 250.0])
        for i in range(rnd.randint(1, 4)):
            mine_ = rnd.choice(["priv.giro", "priv.tr"])
            src, dst = (mine_, "gb.kk") if inward else ("gb.kk", mine_)
            d0 = base + timedelta(days=rnd.randint(0, 12))
            txs.append(F.tx(src, d0, -x, "Beta GbR", "Einlage" if inward else "Entnahme", "", mine[dst] if rnd.random() < 0.9 else ""))
            stake = ("priv.bet.gb", x if inward else -x)
            txs.append(F.tx(stake[0], d0, stake[1], "Beta GbR", "%s %d" % ("Einlage" if inward else "Entnahme", i)))
            if rnd.random() < 0.85:
                said = rnd.random()
                txs.append(F.tx(dst, d0 + timedelta(days=rnd.choice([0, 1, 1, 2, 3, 4, 5, -1])), x, "Ich", "Einlage" if inward else "Entnahme", "",
                                mine[src] if said < 0.65 else "" if said < 0.9 else mine["priv.tr" if src == "priv.giro" else "priv.giro"] if inward else F.SELLER_IBAN))
        for _ in range(rnd.randint(0, 3)):              # strangers' credits (no IBAN, or a bank of theirs), now and then one of yours
            to = "gb.kk" if inward else rnd.choice(["priv.giro", "priv.tr"])
            txs.append(F.tx(to, base + timedelta(days=rnd.randint(-2, 16)), x, "Fremde GmbH", "Rechnung", "",
                            rnd.choice(["", "", F.SELLER_IBAN, self.GIRO if to == "gb.kk" else self.KK])))
        cfg = TR.company_cfg(companies=[{"area": "b", "retroactive_from": "all"}], account_mirrors=[
            {"a": F.uid("priv.bet.gb") + " | Beteiligung an Beta GbR", "b": F.uid("gb.kap.a") + " | Konto", "from_date": "all"}])
        return txs, cfg, {F.uid(k): v for k, v in mine.items()}

    def best(self, group, named, rank, ends):
        """Every choice of pairs in one group tried: the best's measure (fewer is better)."""
        outs = sorted({s.id: s for s, _ in group}.values(), key=lambda t: (t.booking_date, t.id))
        of = {}
        for s, u in group:
            of.setdefault(s.id, []).append(u)
        top = [None]

        def walk(i, taken, key):
            if i == len(outs):
                top[0] = key if top[0] is None or key < top[0] else top[0]
                return
            walk(i + 1, taken, key)
            for u in of.get(outs[i].id, []):
                if u.id not in taken:
                    walk(i + 1, taken | {u.id}, self.measure([(outs[i], u)], named, rank, ends, key))
        walk(0, frozenset(), (0, 0, 0, 0, 0))
        return top[0]

    @staticmethod
    def measure(pairs, named, rank, ends, key=(0, 0, 0, 0, 0)):
        p, n, e, r, q = key
        for s, u in pairs:
            d = (u.booking_date - s.booking_date).days
            p, n, e, r, q = p - 1, n - ((s.id, u.id) in named), e - ends(s) - ends(u), r + rank[s.id], q + d * d * (1 if d >= 0 else 2)
        return (p, n, e, r, q)

    def test_random_transfer_credits(self):
        for seed in F.fuzz_seeds("Gutschriften"):
            with self.subTest(seed=seed), F.case(seed):
                rnd = random.Random(seed)
                txs, cfg, ibans = self.world(rnd)
                seen, orig = [], rules._transfer_pairs

                def spy(cand, named_, *more):
                    out = orig(cand, named_, *more)
                    seen.append((cand, out))
                    return out
                rules._transfer_pairs = spy
                try:
                    import test_rules as TR
                    res = rules.plan_all(TR.make_ledger({}, txs), cfg, date(2026, 11, 4))
                    again = rules.plan_all(TR.make_ledger({}, rnd.sample(txs, len(txs))), cfg, date(2026, 11, 4))
                finally:
                    rules._transfer_pairs = orig
                mirrored = lambda r: sorted((p.booking_date, p.amount, p.purpose) for p in r.proposals if p.kind == "mirror")
                self.assertEqual(mirrored(res), mirrored(again), "another order of the bookings, another choice")
                cand, out = seen[0]
                iban = lambda t: (t.counter_iban or "").replace(" ", "").upper()
                ids = [t.id for z in out for t in z]
                self.assertEqual(len(ids), len(set(ids)), "a booking twice")
                by_iban = {v: k for k, v in ibans.items()}
                cents = lambda t: round(t.amount * 100)
                rival = lambda a, b: iban(a) in by_iban and iban(a) != ibans[b.account_uuid] and any(
                    z["accountUuid"] == by_iban[iban(a)] and round(z["amount"] * 100) == cents(b) and z["id"] != b.id
                    and abs(((z["bookingDate"] + timedelta(hours=1)).date() - a.booking_date).days) <= rules.MIRROR_WAIT_DAYS for z in txs)
                for s, u in out:
                    for a, b in ((s, u), (u, s)):
                        self.assertFalse(rival(a, b), "a credit naming another of your accounts, which has a booking of that amount then")
                named = {(s.id, u.id) for c in cand for s, u in [(c[3], c[4]) if c[3].amount < 0 else (c[4], c[3])] if iban(u) == ibans.get(s.account_uuid)}
                company = {F.uid("gb.kk")}             # (the other area's account: of yours the company's, of the company's yours)
                ends = lambda t: int(iban(t) in by_iban and (by_iban[iban(t)] in company) != (t.account_uuid in company))
                pairs = [((c[3], c[4]) if c[3].amount < 0 else (c[4], c[3])) for c in cand]
                up = {}
                find = lambda n: n if up.setdefault(n, n) == n else find(up[n])
                for s, u in pairs:
                    up[find(s.id)] = find(u.id)
                for g in {find(s.id) for s, _ in pairs}:
                    group = [(s, u) for s, u in pairs if find(s.id) == g]
                    rank = {t.id: i for i, t in enumerate(sorted({s.id: s for s, _ in group}.values(), key=lambda t: (t.booking_date, t.id)))}
                    got = self.measure([(s, u) for s, u in out if find(s.id) == g], named, rank, ends)
                    self.assertEqual(got, self.best(group, named, rank, ends), "not the best choice")



def _matchings(edges):
    """Every matching of a list of edges (u, v) -- for the brute force below."""
    out = []

    def walk(i, used, cur):
        if i == len(edges):
            out.append(list(cur))
            return
        walk(i + 1, used, cur)
        u, v = edges[i][:2]
        if u not in used and v not in used:
            cur.append(edges[i])
            walk(i + 1, used | {u, v}, cur)
            cur.pop()
    walk(0, frozenset(), [])
    return out


class MirrorWorlds(unittest.TestCase):
    """mirror_worlds against the brute force: small random instances, every world tried by hand -- every matching of
    originals and legs (one group), every choice of transfers and of originals (a whole mirror) -- and compared with what the
    module derives from matching theory (matchings of least cost: reduced costs, strongly connected components, potentials of
    month vectors) and its search: the days each mirrored booking may have, whether Kontor asks or waits for a credit still on
    its way, the world it books by (a world at all, keeping the best transfers where one does, the cheapest), a choice of yours
    that cannot be. Each case names its seed."""
    month = staticmethod(lambda d: (d.year, d.month))
    LATER = mirror_worlds.LATER
    SOMEDAY = mirror_worlds.SOMEDAY             # (its money counted as arrived: an original on it, its own day)

    @staticmethod
    def gap(day, span):
        """The square of the days from an original's day to its transfer's (0 within)."""
        lo, hi = span
        return 0 if lo <= day <= hi else min(abs((day - lo).days), abs((day - hi).days)) ** 2

    def brute_group(self, g):
        on = lambda o, r: g.own[o] if g.far[r] == self.SOMEDAY else g.far[r]
        ok = lambda o, d: o not in g.allowed or d in g.allowed[o]
        # an original on a leg paired by amount alone: its other leg's day -- or its own (either may be)
        alt = lambda o, r: [d for d in dict.fromkeys([on(o, r)] + ([g.own[o]] if r in g.weak else [])) if ok(o, d)]
        good = [dict(m) for m in _matchings([(o, r) for o in g.left for r in g.adj.get(o, ())])
                if all(alt(o, dict(m)[o]) if o in dict(m) else ok(o, g.own[o]) for o in g.left)]
        if not good:
            return None
        worth = lambda ml: (-len(ml), sum(self.gap(g.own[o], g.span[r]) for o, r in ml.items()), sum(r in g.weak for r in ml.values()))
        top = min(worth(ml) for ml in good)
        best = [ml for ml in good if worth(ml) == top]
        days, sums = {o: set() for o in g.left}, set()
        for ml in best:
            for o in g.left:
                days[o].update(alt(o, ml[o]) if o in ml else [g.own[o]])
            for pick in product(*[alt(o, r) for o, r in ml.items()]):
                sums.add(tuple(sorted((Counter(self.month(g.own[o]) for o in g.left if o not in ml)
                                       + Counter(self.month(d) for d in pick)).items())))
        return days, len(sums) == 1, best, top, good

    def group(self, rnd):
        base = date(2026, 9, 26)
        left = ["o%d" % i for i in range(rnd.randint(1, 5))]
        right = ["r%d" % i for i in range(rnd.randint(0, 5))]
        adj = {o: [r for r in right if rnd.random() < 0.5] for o in left}
        own = {o: base + timedelta(days=rnd.randint(0, 8)) for o in left}
        far, span = {}, {}
        for r in right:
            d = base + timedelta(days=rnd.randint(0, 8))
            far[r] = rnd.choice([self.LATER, self.SOMEDAY]) if rnd.random() < 0.2 else base + timedelta(days=rnd.randint(0, 8))
            span[r] = (d, d + timedelta(days=5)) if far[r] in (self.LATER, self.SOMEDAY) else (min(d, far[r]), max(d, far[r]))
        allowed = {}
        for o in left:
            if rnd.random() < 0.3:
                opts = [own[o]] + [own[o] if far[r] == self.SOMEDAY else far[r] for r in adj[o]]
                allowed[o] = ({rnd.choice(opts)} if rnd.random() < 0.85 else {base}) if rnd.random() < 0.8 else set(rnd.sample(opts, min(2, len(opts))))
        weak = {r for r in right if far[r] not in (self.LATER, self.SOMEDAY) and rnd.random() < 0.2}     # (paired by amount alone)
        return mirror_worlds.Group(left, right, adj, own, far, allowed, span, weak)

    def check_group(self, g):
        want, got = self.brute_group(g), mirror_worlds.analyse(g)
        self.assertEqual(want is None, got is None, "a world that keeps what is held, or none")
        if want is None:
            return
        self.assertEqual(got[0], want[0], "days")
        self.assertEqual(got[1], want[1], "the same month sums in every world")
        self.assertIn(got[3], want[2], "its matching a world")
        self.assertEqual(got[4], want[3], "its worth: originals on a leg, squares of the days")
        cost = lambda o, r: abs((g.span[r][0] - g.own[o]).days) + 3 * (r > o) + 1
        ml = mirror_worlds.cheapest(g, cost)
        self.assertIn(ml, want[4], "the cheapest keeps what is held")
        key = lambda m: (-len(m), sum(cost(o, r) for o, r in m.items()))
        self.assertEqual(key(ml), min(map(key, want[4])), "the cheapest: most on legs, then least cost")

    def mirror(self, rnd):
        """Payments on side A, credits on side B, the possible transfers (some naming the payer, some by amount alone), some
        legs whose other end may still be on its way, originals on both sides linked to some legs, some held to a day (mirrored
        already), some chosen; the best transfers (one of the best choices) as rules._transfer_pairs would give them."""
        base = date(2026, 9, 25)
        legs, pairs = {}, []
        nd, nc = rnd.randint(0, 4), rnd.randint(0, 4)
        for i in range(nd):
            legs["d%d" % i] = (("A", 1), base + timedelta(days=rnd.randint(0, 9)), (i,))
        for i in range(nc):
            legs["c%d" % i] = (("B", -1), base + timedelta(days=rnd.randint(0, 9)), (100 + i,))
        for i in range(nd):
            for j in range(nc):
                if rnd.random() < 0.55:
                    claims = rnd.choice([0, 1, 1, 2])
                    pairs.append(("d%d" % i, "c%d" % j, claims + (4 if claims and rnd.random() < 0.5 else 0)))
        for x in list(legs):
            if rnd.random() < 0.2:                  # its other end may still be on its way -- an original there may stand on it
                v = "v" + x                         # (a payment's, its time over: counted as arrived)
                there = (("B", -1) if x[0] == "d" else ("A", 1)) if rnd.random() < 0.5 else None
                legs[v] = (there, self.SOMEDAY if x[0] == "d" and rnd.random() < 0.4 else self.LATER, (300 + legs[x][2][0],))
                kind = rnd.choice([0, 1, 1, 1] + ([5] if x[0] == "c" else []))   # (a credit naming its payment's account)
                pairs.append((x, v, kind) if x[0] == "d" else (v, x, kind))
        originals, links, held, chosen = {}, {}, {}, {}
        for i in range(rnd.randint(0, 4)):
            k = "o%d" % i
            originals[k] = (("A", 1) if rnd.random() < 0.5 else ("B", -1), base + timedelta(days=rnd.randint(0, 9)), (200 + i,))
            links[k] = [x for x in legs if legs[x][0] == originals[k][0] and rnd.random() < 0.6]
        for o in originals:
            if rnd.random() < 0.25:
                held[o] = {base + timedelta(days=rnd.randint(0, 9))}
            elif rnd.random() < 0.3:
                chosen[o] = base + timedelta(days=rnd.randint(0, 9))
        ms = _matchings(pairs)
        key = lambda m: (sum(p[2] >= 4 for p in m), sum(p[2] % 4 for p in m))
        top = max(map(key, ms))
        best = [m for m in ms if key(m) == top]
        prefer = {p[:2] for p in rnd.choice(best) if p[0][0] != "v" and p[1][0] != "v"} if rnd.random() < 0.8 else set()
        return legs, pairs, originals, links, held, chosen, prefer

    def worlds(self, legs, originals, links, held, os_, ps):
        """Every best world of one part: (its transfers but those on their way, originals' legs but on those, days, month
        sums per group) -- the transfers with most named, then most bookings naming the other area's account paired (each
        end counts; one on its way pairs with it), counted as arrived only where no choice pairs all that one pairs with fewer
        counted so (a credit in its stead -- one more than 2 days before its payment counted alike); then the originals: most on a leg, least squares
        of the days -- in each choice also fewest on a leg paired by amount alone (one on such a leg: that one's day or its
        own, either may be)."""
        ms = _matchings(ps)
        gone_ = (self.LATER, self.SOMEDAY)
        early = lambda p: legs[p[0]][1] not in gone_ and legs[p[1]][1] not in gone_ and (legs[p[0]][1] - legs[p[1]][1]).days > 2
        someday = lambda m: sum(self.SOMEDAY in (legs[p[0]][1], legs[p[1]][1]) or early(p) for p in m)   # (a credit long before: alike)
        real_ = lambda m: {x for p in m for x in p[:2] if legs[x][1] not in (self.LATER, self.SOMEDAY)}
        key = lambda m: (sum(p[2] >= 4 for p in m), sum(p[2] % 4 for p in m))
        most = max(map(key, ms))
        top_ = [m for m in ms if key(m) == most]
        payers = {d for d, _, _ in ps}
        out = []
        for m in top_:
            # arrived only where no credit can be its: no other choice pairs all this one pairs with fewer counted as arrived
            # (or paired with a credit more than 2 days before its payment: only possibly its)
            if any(someday(m2) < someday(m) and real_(m2) >= real_(m) for m2 in top_):
                continue
            part = {x: y for d, c, _ in m for x, y in ((d, c), (c, d))}
            weak = {x for d, c, k in m if not k for x in (d, c)}                # (paired by amount alone: either may be)

            gone = {self.LATER, self.SOMEDAY}

            def span(x):
                d, f = legs[x][1], legs[part[x]][1]
                if gone & {d, f}:
                    real, y = (f, part[x]) if d in gone else (d, x)
                    return (real, real + timedelta(days=5)) if y in payers else (real - timedelta(days=5), real)
                return min(d, f), max(d, f)
            ahead = lambda x: legs[x][1] == self.SOMEDAY            # (its own leg never came: the other end's day)
            day = lambda o, x: (self.LATER if legs[x][1] == self.LATER else legs[part[x]][1] if ahead(x)
                                else originals[o][1] if legs[part[x]][1] == self.SOMEDAY else legs[part[x]][1])
            per, whole = [], [0, 0]
            for gk in sorted({originals[o][0] for o in os_}, key=str):
                gl = [o for o in os_ if originals[o][0] == gk]
                ok = []
                for f in _matchings([(o, x) for o in gl for x in links[o] if x in part]):
                    fl = dict(f)
                    cost = sum(self.gap(originals[o][1], span(x)) for o, x in fl.items())
                    for pick in product(*[dict.fromkeys([day(o, fl[o])] + ([originals[o][1]] if fl[o] in weak else []))
                                          if o in fl else [originals[o][1]] for o in gl]):
                        dates = dict(zip(gl, pick))
                        if all(o not in held or dates[o] in held[o] for o in gl):
                            ok.append((fl, dates, (gk, tuple(sorted(Counter(self.month(d) for d in dates.values()).items()))),
                                       (-len(fl), cost, sum(x in weak for x in fl.values()))))
                if not ok:
                    break
                best = min(f[3] for f in ok)
                per.append([f for f in ok if f[3] == best])
                whole = [a + b for a, b in zip(whole, best[:2])]       # (between choices: by amount alone or named, alike)
            else:
                real = sorted(p[:2] for p in m if not gone & {legs[p[0]][1], legs[p[1]][1]})
                for pick in product(*per):
                    fl = {k: v for f in pick for k, v in f[0].items()}
                    out.append((real, {k: v for k, v in fl.items() if not gone & {legs[v][1], legs[part[v]][1]}     # (on one by amount
                                    and not (k in held and v in weak and legs[part[v]][1] not in held[k])},  # alone, held to its own day: none)
                                {k: v for f in pick for k, v in f[1].items()}, tuple(f[2] for f in pick), tuple(whole),
                                {k: v for k, v in fl.items() if legs[v][1] not in gone and legs[part[v]][1] == self.SOMEDAY},
                                {k: part[v] for k, v in fl.items() if ahead(v)},
                                frozenset(x for p in m if self.LATER in (legs[p[0]][1], legs[p[1]][1])      # (the bookings of
                                          for x in p[:2] if legs[x][1] != self.LATER)))                  # those still to come)
        top = min((w[4] for w in out), default=None)
        return [w for w in out if w[4] == top]

    def check_mirror(self, legs, pairs, originals, links, held, chosen, prefer):
        """The nearest worlds by hand -- and where a mirrored booking's own day is also that of a named transfer it may stand on, beside one by
        amount alone, those in which it stands there, by hand too: Kontor's days are both together, asked where they differ in the month."""
        near = self.check_worlds(legs, pairs, originals, links, held, chosen, prefer)
        got = mirror_worlds.solve(legs, pairs, originals, links, held, chosen, prefer)
        ends = lambda x: [(c if x == d else d, kind) for d, c, kind in pairs if x in (d, c)]
        there = {}
        for o, ds in held.items():
            on = [x for x in links[o] if any(kind and legs[p][1] in ds for p, kind in ends(x))]
            if on and originals[o][1] in ds and any(not kind for x in links[o] for _, kind in ends(x)):
                there[o] = on
        if not there:
            self.assertEqual(got, near, "no day with two reasons: the nearest worlds alone")
            return
        also = self.check_worlds(legs, pairs, originals, {**links, **there}, held, chosen, prefer)
        hit = lambda r: sum(chosen[o] in r.days[o] for o in chosen)
        if hit(also) > hit(near):
            near, also = also, near
        for f in ("leg", "pairs", "clash", "own", "ahead"):
            self.assertEqual(getattr(got, f), getattr(near, f), "the world booked by: %s" % f)
        for o in originals:
            new = set() if o in held or o in chosen else also.days[o] - near.days[o]
            self.assertEqual(got.days[o], near.days[o] | new, "days of %s, two reasons" % o)
            wait = near.wait.get(o, also.wait.get(o) if new else None)
            self.assertEqual(got.wait.get(o), wait, "waiting, two reasons")
            ds = got.days[o] - {self.LATER, self.SOMEDAY}
            if new and wait is None and len(set(map(self.month, ds))) > 1:
                self.assertEqual(got.ask.get(o), sorted(ds), "asked, two reasons")
            else:
                self.assertEqual(got.ask.get(o), near.ask.get(o), "asked as before")

    def check_worlds(self, legs, pairs, originals, links, held, chosen, prefer):
        res = mirror_worlds._solve(legs, pairs, originals, links, held, chosen, prefer)
        paired = {x for p in pairs for x in p[:2]}
        lk = {o: [x for x in links[o] if x in paired] for o in originals}
        up = {}

        def top(x):
            while up.setdefault(x, x) != x:
                x = up[x]
            return x
        for d, c, _ in pairs:
            up[top(d)] = top(c)
        for o in originals:
            for x in lk[o]:
                up[top(o)] = top(x)
        for o in originals:
            if not lk[o]:
                self.assertEqual(res.days[o], {originals[o][1]}, "no leg: its own day")
        for root in {top(o) for o in originals if lk[o]}:
            os_ = [o for o in originals if lk[o] and top(o) == root]
            ps = [p for p in pairs if top(p[0]) == root]
            self.assertFalse(res.cautious & set(os_), "judged cautiously")
            partners = {}
            for d, c, _ in ps:
                partners.setdefault(d, []).append(c)
                partners.setdefault(c, []).append(d)
            maybe = {o: {originals[o][1]} | {originals[o][1] if legs[p][1] == self.SOMEDAY else self.LATER if legs[x][1] == self.LATER else legs[p][1]
                                             for x in lk[o] for p in partners.get(x, ())} for o in os_}
            live = [o for o in os_ if not (o in held and not held[o] & maybe[o])]
            for o in os_:
                if o not in live:
                    self.assertEqual(res.days[o], held[o], "held to a day no world gives")
            h = {o: held[o] for o in live if o in held}
            ws = self.worlds(legs, originals, lk, h, live, ps)
            if not ws:                                              # what is mirrored cannot all be: as if nothing were
                h = {}
                ws = self.worlds(legs, originals, lk, h, live, ps)
            days = {o: {w[2][o] for w in ws} for o in live}
            same = len({w[3] for w in ws}) == 1
            for o in live:
                self.assertEqual(res.days.get(o), days[o], "days of %s" % o)
            # asked, or waiting for what may be on its way near it: a leg it may stand on, or that one's other end, of a
            # transfer still to come in a world (what comes may decide) -- for the latest of them
            come = set().union(*(w[7] for w in ws))
            wait, ask = {}, {}
            for o in live:
                if o in held:
                    continue
                ds = days[o] - {self.LATER}
                near_ = (set(lk[o]) | {y for x in lk[o] for y in partners.get(x, ())}) & come
                if near_ and (self.LATER in days[o] or len(days[o]) > 1) and not (o in chosen and chosen[o] in ds):
                    wait[o] = max(near_, key=lambda x: legs[x][2])
                elif not same and len(ds) > 1:
                    ask[o] = sorted(ds)
                self.assertTrue(self.LATER not in days[o] or o in wait or (o in chosen and chosen[o] in ds), "its own leg may come yet")
            self.assertEqual({o: v for o, v in res.ask.items() if o in live}, ask, "asked")
            self.assertEqual({o: v for o, v in res.wait.items() if o in live}, wait, "waiting")
            mine = {o: {chosen[o]} for o in live if o in chosen and o not in held and chosen[o] in days[o] - {self.LATER}}
            fit = self.worlds(legs, originals, lk, {**h, **mine}, live, ps) if mine else ws
            self.assertEqual(res.clash & set(mine), set(mine) if mine and not fit else set(), "your choices cannot all be")
            target = fit or ws
            real = {q[:2] for q in ps}
            got = (sorted(p for p in res.pairs if p in real), {o: res.leg[o] for o in live if o in res.leg},
                   {o: res.own[o] for o in live if o in res.own}, {o: res.ahead[o] for o in live if o in res.ahead})
            self.assertIn(got, [(w[0], w[1], w[5], w[6]) for w in target], "the world booked by is a world")
            best = sorted(p for p in prefer if p in real)
            if best and any(w[0] == best for w in target):
                self.assertEqual(got[0], best, "the best transfers kept")
        return res

    def test_random_mirror_worlds(self):
        for seed in F.fuzz_seeds("Spiegelwelten"):
            with self.subTest(seed=seed), F.case(seed):
                rnd = random.Random(seed)
                for _ in range(25):
                    self.check_group(self.group(rnd))
                for _ in range(10):
                    self.check_mirror(*self.mirror(rnd))


class TransferTruth(unittest.TestCase):
    """Contributions and withdrawals paid by bank between your accounts and a company's, with the truth known: which credit
    is whose, which payment's money never came, on which day each stake was booked (the payment's, the credit's or one
    between). Bewusst schwer in four of five worlds: credits without IBAN or naming a stranger's bank, strangers' credits of
    the same amount, money that never came, a credit before its payment, month ends. Checked: each stake proposed once;
    where Kontor asks, the true day among the days and a note; no question where every credit names its payer; you choose
    the true days -- booked on them, no note; written into MoneyMoney -- nothing proposed again, no warning; the month sums
    of the mirrored bookings those of the truth (Kontor without a question is never in the wrong month); the same whatever
    order the bookings come in; and day by day as the bank data come in -- what may still be on its way waits, never a
    question without the true day, never booked on its own in the wrong month. Cautiously (too many explanations to look at
    each, here forced): the same, but a question also where it need not be."""
    GIRO, BROKER, KK = "DE02120300000000202051", "DE02100500000054540402", "DE02701500000000594938"
    today = date(2026, 12, 20)
    wide = False                                    # (WideTransferTruth: the payment's IBAN apart from the credit's --
    pay_bare = 0.2                                  # a payment without one in hard worlds this often)

    def world(self, rnd, hard):
        """A world as the model assumes it (the first of up to 50 drawn): a payment whose money never came has no credit of
        the amount there in its days (else that one counts as its money -- lost money would come back as a return), nor on the
        payee's other account (the bank may have named the main one: Kontor counts that credit as its money too); a credit
        naming its payer's account booked before its payment overtakes no payment of the amount from there already in its
        days (payments from one account come in their order); a credit naming another of your accounts than its payer's
        (wide: the bank named the main account) names none that paid the amount in its days (else it is that one's: rival)."""
        for _ in range(50):
            txs, truth, cfg, gone, sent = self.draw(rnd, hard)
            day = lambda t: (t["bookingDate"] + timedelta(hours=1)).date()
            x = abs(truth[next(iter(truth))][1])
            near = lambda a, g: any(t["accountUuid"] == F.uid(a) and t["amount"] > 0 and abs(t["amount"]) == x
                                    and -rules.EARLY_DAYS <= (day(t) - g).days <= rules.MIRROR_WAIT_DAYS for t in txs)
            sib = {"priv.giro": "priv.tr", "priv.tr": "priv.giro"}
            lost = any(near(a, g) or (a in sib and near(sib[a], g)) for a, g in gone)
            passed = any(named and dc is not None and dc < d0 and any(
                         i != j and src2 == src and d2 < d0 and abs((d2 - dc).days) <= rules.MIRROR_WAIT_DAYS
                         for j, (src2, d2, *_) in enumerate(sent)) for i, (src, d0, dc, named, *_) in enumerate(sent))
            claimed = any(said not in (None, src) and dc is not None and any(
                          src2 == said and abs((d2 - dc).days) <= rules.MIRROR_WAIT_DAYS for src2, d2, *_ in sent)
                          for src, d0, dc, named, said in sent)
            if not lost and not passed and not claimed:
                break
        return txs, truth, cfg

    def draw(self, rnd, hard):
        import test_rules as TR
        mine = {"priv.giro": self.GIRO, "priv.tr": self.BROKER, "gb.kk": self.KK}
        txs, truth = [], {}
        x = rnd.choice([4000.0, 1500.0])
        base = date(2026, 9, 18)
        dense = rnd.random() < 0.6
        gone = []                                   # (account, day) of a payment to it whose money never came
        sent = []                                   # (from, its day, its credit's day or None, the credit names it, the
                                                    # account of yours the credit names or None)
        for i in range(rnd.randint(1, 6 if hard else 4)):
            inward = rnd.random() < 0.65
            acct = rnd.choice(["priv.giro", "priv.tr"])
            src, dst = (acct, "gb.kk") if inward else ("gb.kk", acct)
            d0 = base + timedelta(days=rnd.randint(9, 16) if dense else rnd.randint(0, 40))
            dc = d0 + timedelta(days=rnd.choice([0, 1, 1, 2, 3, 4, 5, -1, -2]))
            arrives = not hard or rnd.random() < 0.85
            bare = hard and rnd.random() < 0.05
            # wide: the payment's IBAN apart from the credit's -- a payment without one, its credit naming the payer, none, a
            # stranger's bank or another account of the payer's area (the bank named the main account)
            pay_bare = bare or bool(self.wide and hard and rnd.random() < self.pay_bare)
            word = "Einlage" if inward else "Entnahme"
            key = "%s %d" % (word, i)
            txs.append(F.tx(src, d0, -x, "Beta GbR", word, "", "" if pay_bare else mine[dst]))
            if arrives:
                said = rnd.random()
                sib = {"priv.giro": "priv.tr", "priv.tr": "priv.giro"}.get(src)
                iban = ("" if bare else mine[src] if not hard or said < 0.6 else "" if said < 0.9 else F.SELLER_IBAN) if not self.wide \
                    else mine[src] if not hard or said < 0.4 else "" if said < 0.65 else F.SELLER_IBAN if said < 0.85 or not sib else mine[sib]
                txs.append(F.tx(dst, dc, x, "Ich", word, "", iban))
                sent.append((src, d0, dc, iban == mine[src], {v: k for k, v in mine.items()}.get(iban)))
                lo, hi = sorted((d0, dc))
                day = rnd.choice([d0, dc, lo + timedelta(days=rnd.randint(0, (hi - lo).days))])
            else:
                day = d0
                sent.append((src, d0, None, False, None))
                gone.append((dst, d0))
            txs.append(F.tx("priv.bet.gb", day, x if inward else -x, "Beta GbR", key))
            truth[key] = ((dc if inward else d0) if arrives else day, -x if inward else x)
        # strangers' credits of the amount -- not within the days of a payment naming that account whose money never came: it
        # would count as arrived (the model: lost money comes back as a return -- then it is no stranger's)
        for _ in range(rnd.randint(0, 3) if hard else 0):
            to = "gb.kk" if rnd.random() < 0.6 else rnd.choice(["priv.giro", "priv.tr"])
            for _ in range(20):
                d = base + timedelta(days=rnd.randint(-3, 44))
                if not any(a == to and abs((d - g).days) <= rules.MIRROR_WAIT_DAYS for a, g in gone):
                    txs.append(F.tx(to, d, x, "Fremde GmbH", "Rechnung", "", rnd.choice(["", "", F.SELLER_IBAN])))
                    break
        cfg = TR.company_cfg(companies=[{"area": "b", "retroactive_from": "all"}], account_mirrors=[
            {"a": F.uid("priv.bet.gb") + " | Beteiligung an Beta GbR", "b": F.uid("gb.kap.a") + " | Konto", "from_date": "all"}])
        return txs, truth, cfg, gone, sent

    def check(self, seed, cautious=False):
        import re
        import test_rules as TR
        from i18n import tr
        name = lambda p: re.search(r"(Einlage|Entnahme) \d+", p.purpose).group(0)
        month = lambda d: (d.year, d.month)
        rnd = random.Random(seed)
        hard = rnd.random() < 0.8
        txs, truth, cfg = self.world(rnd, hard)
        res = rules.plan_all(TR.make_ledger({}, txs), cfg, self.today)
        mir = [p for p in res.proposals if p.kind == "mirror"]
        self.assertEqual(sorted(name(p) for p in mir), sorted(truth), "each stake once")
        asked = [p for p in mir if p.days]
        for p in asked:
            self.assertIn(truth[name(p)][0].isoformat(), p.days, "the true day among the days")
            self.assertIn(p.booking_date.isoformat(), p.days)
            self.assertIn(tr("s_spiegel_tag_offen").split("%s")[0], p.note)
        if not hard and not cautious:
            self.assertEqual(asked, [], "a question where every credit names its payer")
        # Kontor books what has no note on its own -- before you answer (what it booked holds the rest to it); then you choose
        # the true day of each question and approve; in the end nothing is left, no warning, every month as in the truth
        said = [tr("s_spiegel_tag_nicht_mehr").split("%s")[0].strip(), tr("s_spiegel_tage_widerspruch")]
        write = lambda ps: [dict(F.tx("gb.kap.a", p.booking_date, p.amount, p.payee, p.purpose), accountUuid=p.account_uuid) for p in ps]
        booked, now = [], mir
        for _ in range(len(truth) + 1):
            auto = [p for p in now if not p.note]
            if not auto:
                break
            booked += write(auto)
            now = [p for p in rules.plan_all(TR.make_ledger({}, txs + booked), cfg, self.today).proposals if p.kind == "mirror"]
        for p in now:
            self.assertTrue(p.days, "a note without a question: " + p.note)
            self.assertIn(truth[name(p)][0].isoformat(), p.days, "the true day among the days, after Kontor booked the rest")
        edits = {p.key: {"date": truth[name(p)][0].isoformat()} for p in now}
        last = [p for p in rules.plan_all(TR.make_ledger({}, txs + booked), cfg, self.today, edits=edits).proposals if p.kind == "mirror"]
        for p in last:
            self.assertEqual(p.booking_date.isoformat(), edits[p.key]["date"], "your day kept")
            self.assertFalse([z for z in said if z in p.note], "a note after the true choice")
        booked += write(last)
        again = rules.plan_all(TR.make_ledger({}, txs + booked), cfg, self.today)
        self.assertEqual([name(p) for p in again.proposals if p.kind == "mirror"], [], "proposed again")
        moved = tr("s_s_spiegel_geaendert").split("%s")[1].strip()[:25]
        self.assertFalse([w for w in again.warnings if moved in w or "doppelt" in w or "zu viel" in w], "warnings")
        day = lambda t: (t["bookingDate"] + timedelta(hours=1)).date()              # (fixtures: local midnight, as MoneyMoney's UTC)
        self.assertEqual(Counter((round(t["amount"], 2), month(day(t))) for t in booked), Counter((a, month(d)) for d, a in truth.values()),
                         "the month sums of the truth")
        other = rules.plan_all(TR.make_ledger({}, rnd.sample(txs, len(txs))), cfg, self.today)
        sig = lambda ps: (sorted((name(p), tuple(p.days)) for p in ps if p.kind == "mirror" and p.days),
                          sorted(Counter((p.amount, p.booking_date) for p in ps if p.kind == "mirror" and not p.days).items()))
        self.assertEqual(sig(res.proposals), sig(other.proposals), "another order of the bookings, another result")
        # day by day, each booking there from its day on (a credit still on its way is not there yet): what has no note
        # Kontor books the day it is proposed; a question you answer that day with the true day -- never a question without
        # the true day, in the end the month sums of the truth, nothing left, no warning
        first, last = min(map(day, txs)), max(map(day, txs)) + timedelta(days=rules.MIRROR_WAIT_DAYS + 2)
        flow, d, came, left, through = [], first, {}, dict(truth), set()
        while d <= last:
            seen = [t for t in txs if day(t) <= d]
            now = [p for p in rules.plan_all(TR.make_ledger({}, seen + flow), cfg, d).proposals if p.kind == "mirror"]
            for p in now:                             # (as below, before the questions are looked at: booked without one on the other's true day, that one is asked about this one's -- the same money: 399165220)
                if not p.days and name(p) not in through and p.booking_date != left[name(p)][0]:
                    other = next((k for k, v in left.items() if k not in through and k != name(p) and v == (p.booking_date, truth[name(p)][1])
                                  and any(name(q) == k and q.days and left[name(p)][0].isoformat() in q.days for q in now)), None)
                    if other:
                        left[name(p)], left[other] = left[other], left[name(p)]
            for p in now:
                came.setdefault(name(p), d)
                if p.days:
                    self.assertIn(left[name(p)][0].isoformat(), p.days, "day by day (%s): the true day among the days" % d)
                else:
                    self.assertFalse(p.note, "day by day (%s): a note without a question" % d)
            edits = {p.key: {"date": left[name(p)][0].isoformat()} for p in now if p.days}
            if edits:
                now = [p for p in rules.plan_all(TR.make_ledger({}, seen + flow), cfg, d, edits=edits).proposals if p.kind == "mirror"]
                for p in now:
                    if p.key in edits:
                        self.assertEqual(p.booking_date.isoformat(), edits[p.key]["date"], "day by day: your day kept")
            for p in now:                             # (stakes of one amount are the same money: booked on another's true day, that one has this one's)
                if not p.days and p.booking_date != left[name(p)][0]:
                    other = next((k for k, v in left.items() if k not in through and v == (p.booking_date, truth[name(p)][1])), None)
                    if other:
                        left[name(p)], left[other] = left[other], left[name(p)]
                through.add(name(p))
            flow += write(now)
            d += timedelta(days=1)
        again = rules.plan_all(TR.make_ledger({}, txs + flow), cfg, last)
        self.assertEqual([name(p) for p in again.proposals if p.kind == "mirror"], [], "day by day: proposed again")
        self.assertFalse([w for w in again.warnings if moved in w or "doppelt" in w or "zu viel" in w], "day by day: warnings")
        self.assertEqual(Counter((round(t["amount"], 2), month(day(t))) for t in flow), Counter((a, month(d_)) for d_, a in truth.values()),
                         "day by day: the month sums of the truth")
        # waiting has an end: a stake waits at most MIRROR_WAIT_DAYS after the latest booking of a transfer it may stand for
        # (a leg within LEG_DAYS, its other end within MIRROR_WAIT_DAYS of that) -- never as long as a series goes on
        own = {t["purpose"]: day(t) for t in txs if t["accountUuid"] == F.uid("priv.bet.gb")}
        bound = rules.LEG_DAYS + 2 * rules.MIRROR_WAIT_DAYS + 1
        self.assertFalse({k: (d_ - own[k]).days for k, d_ in came.items() if (d_ - own[k]).days > bound}, "day by day: waited too long")
        # ... and so booking fully automatically, Kontor checking each day as it keeps its mark (Seen; numbers as MoneyMoney
        # gives them, in the order the bookings come in): what has no note it books on its own -- also what waited, once its
        # waiting is over (never left to you as "older": nothing here is backdated); a question you answer that day with the
        # true day: in the end nothing left, the month sums of the truth
        rank = {id(t): i for i, t in enumerate(sorted(txs, key=day))}
        rn = [dict(t, id=10 ** 6 + rank[id(t)]) for t in txs]
        flow, d, top, waited, true, through = [], first, 0, [], dict(truth), set()
        while d <= max(map(day, txs)) + timedelta(days=bound + 1):
            seen = [t for t in rn if day(t) <= d]
            mark = rules.Seen(top, d - timedelta(days=1), waited)
            run = rules.plan_all(TR.booked_ledger(seen + flow), cfg, d, seen=mark, auto=True)
            # the two balances add up to nothing every day: what is still to mirror counts (planned, waiting, left to you)
            self.assertEqual([v.get("gap") for v in run.preview if v["kind"] == "mirror"], [0.0], "each day, fully automatically: balances apart")
            for p in (p for p in run.proposals if p.kind == "mirror" and not p.note):          # (the same money, as above: your answer is for what is left)
                if p.booking_date != true[name(p)][0]:
                    other = next((k for k, v in true.items() if k not in through and v == (p.booking_date, truth[name(p)][1])), None)
                    if other:
                        true[name(p)], true[other] = true[other], true[name(p)]
                through.add(name(p))
            flow += write([p for p in run.proposals if p.kind == "mirror" and not p.note])
            waited = run.waited                                              # (kept with the mark, as core.run_once does)
            left = [p for p in rules.plan_all(TR.make_ledger({}, seen + flow), cfg, d, seen=mark).proposals if p.kind == "mirror"]
            self.assertEqual([(name(p), d) for p in left if p.retro], [], "each day, fully automatically: left to you as older")
            self.assertEqual([p.note for p in left if not p.days], [], "each day, fully automatically: not booked on its own")
            edits = {p.key: {"date": true[name(p)][0].isoformat()} for p in left}
            through |= {name(p) for p in left}
            if edits:
                flow += write([p for p in rules.plan_all(TR.make_ledger({}, seen + flow), cfg, d, seen=mark, edits=edits).proposals
                               if p.kind == "mirror"])
            top = max([top] + [t["id"] for t in seen])
            d += timedelta(days=1)
        again = rules.plan_all(TR.make_ledger({}, rn + flow), cfg, d)
        self.assertEqual([name(p) for p in again.proposals if p.kind == "mirror"], [], "each day, fully automatically: proposed again")
        self.assertEqual(Counter((round(t["amount"], 2), month(day(t))) for t in flow), Counter((a, month(d_)) for d_, a in truth.values()),
                         "each day, fully automatically: the month sums of the truth")
        # everything mirrored: the balances add up to nothing, no word -- a start balance on one side only is said, to the cent
        apart = tr("s_spiegel_saldo").split("%s")[0]
        led = TR.booked_ledger(rn + flow)
        fin = rules.plan_all(led, cfg, d)
        self.assertEqual(([v.get("gap") for v in fin.preview if v["kind"] == "mirror"], [w for w in fin.warnings if w.startswith(apart)]), ([0.0], []),
                         "everything mirrored: balances apart")
        extra = random.Random(seed + 7).choice([0.01, 250.0, -1234.56])
        led = TR.booked_ledger(rn + flow)
        led.accounts[F.uid("gb.kap.a")].balance = round(led.accounts[F.uid("gb.kap.a")].balance + extra, 2)
        fin = rules.plan_all(led, cfg, d)
        self.assertEqual([v.get("gap") for v in fin.preview if v["kind"] == "mirror"], [extra], "a start balance on one side")
        self.assertEqual([w for w in fin.warnings if w.startswith(apart)], [tr("s_spiegel_saldo") % ("Beteiligung an Beta GbR", "Kapitalkonto A", fmt_eur(abs(extra)))])
        # too many explanations to look at each (cautious): answers that cannot all be (each one of the days offered, drawn at
        # random) -- what looking at every one calls impossible is said here too: never booked without a word (said to clash,
        # or that it could not be checked)
        if cautious:
            asked = [p for p in rules.plan_all(TR.make_ledger({}, txs), cfg, self.today).proposals if p.kind == "mirror" and p.days]
            pick = random.Random(seed + 99)
            edits = {p.key: {"date": pick.choice(p.days)} for p in asked}
            clash, unsure = tr("s_spiegel_tage_widerspruch"), tr("s_spiegel_tage_ungeprueft")
            if len(edits) >= 2:
                got = [p for p in rules.plan_all(TR.make_ledger({}, txs), cfg, self.today, edits=edits).proposals if p.key in edits]
                with mock.patch.object(mirror_worlds, "WORLDS", ALL_WORLDS):
                    full = rules.plan_all(TR.make_ledger({}, txs), cfg, self.today, edits=edits).proposals
                if any(clash in p.note for p in full if p.key in edits):
                    self.assertTrue([p for p in got if clash in p.note or unsure in p.note], "cautiously: impossible days booked silently")

    def test_random_transfer_truth(self):
        for seed in F.fuzz_seeds("Gutschriften mit Wahrheit"):
            with self.subTest(seed=seed), F.case(seed):
                self.check(seed)

    def test_random_cautious_transfer_truth(self):
        with mock.patch.object(mirror_worlds, "WORLDS", 1):
            for seed in F.fuzz_seeds("Gutschriften mit Wahrheit, vorsichtig"):
                with self.subTest(seed=seed), F.case(seed):
                    self.check(seed, cautious=True)


class WideTransferTruth(TransferTruth):
    """As TransferTruth, with the payment's IBAN drawn apart from its credit's: a payment without IBAN (one in five, in hard
    worlds) whose credit names the payer, none, a stranger's bank or another account of the payer's area -- Kontor may pair
    it with any of them (never with a credit naming an account that paid the amount in its days). Also cautiously."""
    wide = True

    def test_random_wide_transfer_truth(self):
        for seed in F.fuzz_seeds("Gutschriften mit Wahrheit, Zahlung ohne IBAN"):
            with self.subTest(seed=seed), F.case(seed):
                self.check(seed)

    def test_random_wide_cautious_transfer_truth(self):
        with mock.patch.object(mirror_worlds, "WORLDS", 1):
            for seed in F.fuzz_seeds("Gutschriften mit Wahrheit, Zahlung ohne IBAN, vorsichtig"):
                with self.subTest(seed=seed), F.case(seed):
                    self.check(seed, cautious=True)

    test_random_transfer_truth = test_random_cautious_transfer_truth = None


class CounterWorlds(unittest.TestCase):
    """Counter bookings with the truth known: transfers between your Giro and Beta's Kontokorrent (both ends, a counter rule on
    each and an account mirror between the two targets), your partner's contributions and withdrawals (two IBANs, a rule of
    their own), strangers' payments in between; round by round some of what is proposed approved in any order, sometimes
    booking fully automatically. Checked: a booking fully automatic never a counter booking; what is approved is booked as
    proposed; at the end nothing proposed, no note, every transfer once in each capital account and every partner payment
    once in theirs (the opposite amount), the mirror's balances add up to nothing."""
    GIRO, KK = "DE02120300000000202051", "DE02701500000000594938"
    PARTNER = ["DE02100100100006820101", "DE02100100100006820102"]
    today = date(2026, 12, 20)

    def world(self, rnd):
        base = date(2026, 9, 1)
        txs, mine, theirs = [], [], []
        amounts = rnd.sample(range(10000, 900000), 12)              # cents, each its own: which booking is whose stays clear
        for i in range(rnd.randint(1, 5)):
            x = amounts.pop() / 100.0
            inward = rnd.random() < 0.6
            src, dst = ("priv.giro", "gb.kk") if inward else ("gb.kk", "priv.giro")
            d0 = base + timedelta(days=rnd.randint(0, 60))
            dc = d0 + timedelta(days=rnd.choice([0, 1, 1, 2, 3]))
            txs.append(F.tx(src, d0, -x, "Beta GbR" if inward else "Ich", "Einlage %d" % i if inward else "Entnahme %d" % i, "", self.KK if inward else self.GIRO))
            txs.append(F.tx(dst, dc, x, "Ich" if inward else "Beta GbR", "Einlage %d" % i if inward else "Entnahme %d" % i, "", self.GIRO if inward else self.KK))
            mine.append(x if inward else -x)                         # into your stake (+: you put money in)
        for i in range(rnd.randint(0, 4)):
            x = amounts.pop() / 100.0 * (1 if rnd.random() < 0.6 else -1)
            txs.append(F.tx("gb.kk", base + timedelta(days=rnd.randint(0, 60)), x, "Hanna Beispiel", "Partner %d" % i, "", rnd.choice(self.PARTNER)))
            theirs.append(x)
        for i in range(rnd.randint(0, 3)):
            txs.append(F.tx("gb.kk", base + timedelta(days=rnd.randint(0, 60)), amounts.pop() / 100.0, "Fremde GmbH", "Rechnung", "", F.SELLER_IBAN))
        ref = lambda k, n: F.uid(k) + " | " + n
        start = rnd.choice(["all", "2026-01-01"])
        counters = [{"account": ref("priv.giro", "Hausbank Giro"), "ibans": [self.KK], "target": ref("priv.bet.gb", "Beteiligung an Beta GbR"), "from_date": start},
                    {"account": ref("gb.kk", "Stadtbank Kontokorrent"), "ibans": [self.GIRO], "target": ref("gb.kap.a", "Kapitalkonto A"), "from_date": start},
                    {"account": ref("gb.kk", "Stadtbank Kontokorrent"), "ibans": [p.lower() for p in self.PARTNER], "target": ref("gb.kap.b", "Kapitalkonto B"),
                     "from_date": start}]
        rnd.shuffle(counters)
        import test_rules as TR
        cfg = TR.company_cfg(companies=[], counter_bookings=counters, account_mirrors=[
            {"a": ref("priv.bet.gb", "Beteiligung an Beta GbR"), "b": ref("gb.kap.a", "Kapitalkonto A"), "from_date": start}])
        return txs, mine, theirs, cfg

    def check(self, seed):
        import test_rules as TR
        rnd = random.Random(seed)
        txs, mine, theirs, cfg = self.world(rnd)
        # a name of your own for some (drawn apart from the world: a seed keeps its world) -- of the wrong kind or blank: none
        nr = random.Random("counter names %d" % seed)
        for c in cfg["counter_bookings"]:
            c["name"] = nr.choice([None, "", "  ", "Einlagen", " Partner B ", 5, ["x"], "Gegenbuchung „Hanna“"])
        want = [c["name"].strip() if isinstance(c["name"], str) and c["name"].strip() else None for c in cfg["counter_bookings"]]
        # the partner's rule on two accounts of Beta (in either order, one of them sometimes twice; "account" left beside it or
        # not): his payments on either -- drawn apart too
        mr = random.Random("counter accounts %d" % seed)
        two = mr.random() < 0.5
        if two:
            d1 = F.uid("gb.d1") + " | Darlehen Beta fest"
            for c in cfg["counter_bookings"]:
                if c["target"].startswith(F.uid("gb.kap.b")):
                    c["accounts"] = mr.sample([c["account"], d1], 2) + ([mr.choice([c["account"], d1])] if mr.random() < 0.3 else [])
                    if mr.random() < 0.5:
                        del c["account"]
            for t in txs:
                if t["name"] == "Hanna Beispiel" and mr.random() < 0.5:
                    t["accountUuid"] = F.uid("gb.d1")
        cfg = core.merged_config(cfg)
        self.assertEqual([c.get("name") for c in cfg["counter_bookings"]], want)
        self.assertEqual([len(c["accounts"]) for c in cfg["counter_bookings"]],          # as saved: each account once
                         [2 if two and c["target"].startswith(F.uid("gb.kap.b")) else 1 for c in cfg["counter_bookings"]], seed)
        named = {c["target"].split(" | ")[0]: (rules.tr("s_regel_gegenbuchung_name") % n if n else rules.tr("s_regel_gegenbuchung") % ", ".join(a.split(" | ")[1] for a in c["accounts"]))
                 for c, n in zip(cfg["counter_bookings"], want)}          # (each rule its own target: its proposals' rule; unnamed: its accounts')
        where = "seed %d" % seed

        def read_back(props):
            for p in props:
                d = F.tx("priv.giro", p.booking_date, p.amount, p.payee, p.purpose, p.category)
                d["accountUuid"] = p.account_uuid
                txs.append(d)
        for _ in range(30):
            top = max(t["id"] for t in txs)
            res = rules.plan_all(TR.booked_ledger(txs), cfg, self.today)
            self.assertEqual([p.note for p in res.proposals if p.note], [], where)
            self.assertEqual([p.rule for p in res.proposals if p.kind == "counter"], [named[p.account_uuid] for p in res.proposals if p.kind == "counter"], where)
            if not res.proposals:
                break
            if rnd.random() < 0.3:                   # booking fully automatically: only what is new -- never a counter booking
                seen = rules.Seen(rnd.randint(min(t["id"] for t in txs) - 1, top), self.today)
                auto = rules.plan_all(TR.booked_ledger(txs), cfg, self.today, seen=seen, auto=True).proposals
                self.assertEqual([p.kind for p in auto if p.kind == "counter"], [], where)
                read_back([p for p in auto if not p.retro and not p.note])
                continue
            pick = [p for p in res.proposals if rnd.random() < 0.5] or [rnd.choice(res.proposals)]
            keys = {p.key for p in pick}
            hold = {p.key for p in res.proposals} - keys
            for _ in range(8):                       # as run_once: what is not approved is held, until nothing more follows (a
                held = rules.plan_all(TR.booked_ledger(txs), cfg, self.today, hold=hold)       # counter booking a held mirror
                more = {p.key for p in held.proposals} - keys - hold                           # booking covered comes back)
                if not more:
                    break
                hold |= more
            got = {p.key: p for p in held.proposals}
            self.assertEqual(sorted(keys), sorted(got), where)                     # approved: as proposed
            for p in pick:
                self.assertEqual((got[p.key].amount, got[p.key].booking_date), (p.amount, p.booking_date), where)
            read_back([got[k] for k in sorted(keys)])
        else:
            self.fail("%s: still proposing after 30 rounds" % where)
        end = rules.plan_all(TR.booked_ledger(txs), cfg, self.today)
        self.assertEqual((end.proposals, end.warnings), ([], []), where)
        self.assertEqual([p["gap"] for p in end.preview if p["kind"] == "mirror"], [0.0], where)
        led = TR.booked_ledger(txs)
        booked = lambda key: Counter(round(t.amount, 2) for t in led.transactions(F.uid(key)))
        stake, cap_a, cap_b = booked("priv.bet.gb"), booked("gb.kap.a"), booked("gb.kap.b")
        self.assertEqual(stake, Counter(round(x, 2) for x in mine), where)                 # each transfer once on each side
        self.assertEqual(cap_a, Counter(round(-x, 2) for x in mine), where)
        self.assertEqual(cap_b, Counter(round(-x, 2) for x in theirs), where)              # each partner payment once
        # behind each count on the page (a click lists them): every booking of its target, each once -- every transfer mirrored once
        for pv in end.preview:
            items = Counter(x["amount"] for x in pv["booked_items"])
            self.assertEqual(pv["booked"], sum(items.values()), where)
            # ... each by its number in MoneyMoney (all read back by now): for "Umsätze & Belege", each once, newest first
            by_id = {t.id: t for t in led.txs}
            got = [by_id.get(x) for x in pv["booked_ids"]]
            self.assertEqual((len(got), len(set(pv["booked_ids"])), None in got), (pv["booked"], pv["booked"], False), where)
            self.assertEqual([t.booking_date for t in got], sorted((t.booking_date for t in got), reverse=True), where)
            self.assertEqual(Counter(round(t.amount, 2) for t in got), items, where)
            self.assertEqual([x["planned"] for x in pv["booked_items"]], [False] * pv["booked"], where)
            if pv["kind"] == "counter":
                self.assertEqual((pv["booked"], items), (pv["done"], booked({F.uid(k): k for k in ("priv.bet.gb", "gb.kap.a", "gb.kap.b")}[pv["target"]])), where)
            else:
                self.assertEqual((pv["booked"], pv["mirrored"]), (len(mine), len(mine)), where)

    def test_random_counter_worlds(self):
        for seed in F.fuzz_seeds("Gegenbuchungen"):
            with self.subTest(seed=seed), F.case(seed):
                self.check(seed)

    def partner_world(self, rnd):
        """Your partner's payments only, with what makes it hard: the same amounts again (at least 12 days apart -- closer, which
        booking is whose could not be told), some booked by hand in his capital account (on the day or up to 2 days later),
        "Buchen ab" amid them; his payments as truth, each with its fate: counted or older, by hand, turned down (by you, when
        proposed), replaced by MoneyMoney (a new number, up to 3 days away) or deleted once its counter booking is there."""
        base = date(2026, 9, 1)
        pool = {c: rnd.choice((1, -1)) for c in rnd.sample(range(10000, 900000), rnd.randint(1, 3))}
        pays = []
        for _ in range(rnd.randint(2, 9)):
            c = rnd.choice(list(pool))
            for _ in range(20):
                d = base + timedelta(days=rnd.randint(0, 90))
                if all(abs((d - q["day"]).days) >= 12 for q in pays if q["cents"] == c):
                    pays.append({"cents": c, "x": pool[c] * c / 100.0, "day": d})
                    break
        start = rnd.choice(["all", None]) or (base + timedelta(days=rnd.randint(0, 90))).isoformat()
        txs = []
        for q in pays:
            q["counts"] = start == "all" or q["day"].isoformat() >= start
            q["hand"] = rnd.random() < 0.3
            q["down"] = q["counts"] and not q["hand"] and rnd.random() < 0.2
            q["gone"] = False
            t = F.tx("gb.kk", q["day"], q["x"], "Hanna Beispiel", "Partner", "", rnd.choice(self.PARTNER)); txs.append(t); q["id"] = t["id"]
            if q["hand"]:
                txs.append(F.tx("gb.kap.b", q["day"] + timedelta(days=rnd.choice([0, 0, 1, 2])), -q["x"], "Hanna Beispiel", "von Hand"))
        import test_rules as TR
        ref = lambda k, n: F.uid(k) + " | " + n
        cfg = TR.company_cfg(companies=[], counter_bookings=[{"account": ref("gb.kk", "Stadtbank Kontokorrent"), "ibans": [p.lower() for p in self.PARTNER],
                                                              "target": ref("gb.kap.b", "Kapitalkonto B"), "from_date": start}])
        return txs, pays, cfg

    def check_partner(self, seed):
        import test_rules as TR
        rnd = random.Random(seed)
        txs, pays, cfg = self.partner_world(rnd)
        cfg = core.merged_config(cfg); cfg["not_book"] = []
        where = "seed %d" % seed
        kb = F.uid("gb.kap.b")
        marked = lambda q: any(t["accountUuid"] == kb and rules.COUNTER_TAG + str(q["id"]) in (t.get("purpose") or "") for t in txs)
        for _ in range(30):
            # MoneyMoney: a payment with its counter booking entered anew (a new number) or deleted
            for q in pays:
                if not q["gone"] and marked(q) and rnd.random() < 0.15:
                    t = next(t for t in txs if t["id"] == q["id"]); txs.remove(t)
                    if rnd.random() < 0.7:
                        q["day"] += timedelta(days=rnd.choice([0, 0, 1, 3]))
                        n = F.tx("gb.kk", q["day"], q["x"], "Hanna Beispiel", "Partner", "", t["accountNumber"])
                        txs.append(n); q["id"] = n["id"]
                    else:
                        q["gone"] = True
            res = rules.plan_all(TR.booked_ledger(txs), cfg, self.today)
            self.assertEqual([p.note for p in res.proposals if p.note], [], where)
            self.assertEqual([p.kind for p in rules.plan_all(TR.booked_ledger(txs), cfg, self.today, seen=rules.Seen(0, self.today), auto=True).proposals
                              if p.kind == "counter"], [], where)                 # booking fully automatically: never
            by_tag = {p.tag: p for p in res.proposals}
            down = [by_tag.pop(rules.COUNTER_TAG + str(q["id"])) for q in pays if q["down"] and rules.COUNTER_TAG + str(q["id"]) in by_tag]
            cfg["not_book"] += [{"key": p.key} for p in down]                     # "Don't book": the ones you never want
            if not by_tag:
                if not down:
                    break
                continue
            pick = [p for p in by_tag.values() if rnd.random() < 0.5] or [rnd.choice(list(by_tag.values()))]
            keys = {p.key for p in pick}
            held = rules.plan_all(TR.booked_ledger(txs), cfg, self.today, hold={p.key for p in by_tag.values()} - keys)
            got = {p.key: p for p in held.proposals}
            self.assertEqual(sorted(keys), sorted(got), where)
            for p in sorted(pick, key=lambda p: p.key):
                self.assertEqual((got[p.key].amount, got[p.key].booking_date), (p.amount, p.booking_date), where)
                d = F.tx("priv.giro", p.booking_date, p.amount, p.payee, p.purpose, p.category); d["accountUuid"] = p.account_uuid; txs.append(d)
        else:
            self.fail("%s: still proposing after 30 rounds" % where)
        end = rules.plan_all(TR.booked_ledger(txs), cfg, self.today)
        self.assertEqual(end.proposals, [], where)
        self.assertEqual(len(end.warnings), sum(q["gone"] for q in pays), (where, end.warnings))           # a deleted payment: said
        want = Counter(round(-q["x"], 2) for q in pays if q["hand"] or (q["counts"] and not q["down"]))
        self.assertEqual(Counter(round(t.amount, 2) for t in TR.booked_ledger(txs).transactions(kb)), want, where)   # each once

    def test_random_partner_worlds(self):
        for seed in F.fuzz_seeds("Gegenbuchungen des Partners"):
            with self.subTest(seed=seed), F.case(seed):
                self.check_partner(seed)


if __name__ == "__main__":
    unittest.main(verbosity=1)
