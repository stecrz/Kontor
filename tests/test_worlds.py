"""Random worlds: one to three private areas (you, a partner, the children) and up to four companies, owned by them and by
each other in odd shares (a holding owning a company, 0.5 %, a third, 74.9 %, all of it) -- with bank and offline accounts,
and months of bookings between all of them: salaries and expenses, transfers within an area and between any two areas
(over a month end, a year end, days apart), contributions booked against a stake and a capital account, loans between the
areas and from and to a friend, interest, value changes. Amounts come from a small set on purpose (the same amount many
times, a cent, a large one) and days lean towards the edges of months and years -- the cases where bookings could be
confused with each other.

Time and activity differ from world to world (a quarter of them stay "classic": 1 Nov 2025 to 20 Jun 2026, every area
alike): the time read lasts from ten days to four years and ends on any day from 2023 to 2027 (often the 1st, a month's
last day, 31 Dec, 1 Jan, 29 Feb 2024), and each area has its own way of life --

  * normal: a few bookings a month, on any day;
  * quiet: almost nothing, whole months and years empty;
  * dormant: no booking at all for a year or more (in short worlds: most of the time), over a year end, then bookings again;
  * constant: every month the same -- salary, rent, savings, a standing order to another area, on one day of the month
    (the 31st is the month's last day);
  * volatile: amounts from a cent to 20 million, income booked back and expenses refunded;
  * a burst: one month with 150 to 400 bookings (card payments, refunds) besides everything else;
  * seasonal: December (presents, a bonus) and summer (holidays) with most of it and larger amounts.

Besides that, areas other than the first may begin in the middle of the time (a company founded later), and an area may
open a second bank account in the middle of it -- which half of the time is closed again: its balance moved back to 0,
nothing after. No booking falls into a time where its account does not exist or rests.

Some areas have an account that runs above and below zero -- a current account or the bank account itself, brought to exact points: a
large amount, zero, a cent beside it (swing) -- or a clearing account with a friend, a receivable one month and a debt the next
(clearing). One world in twenty has 8, 15 or 30 companies more, each owned by areas before it.

For every world, in every area and every month, without knowing the expected rows in advance:

  * both checks add up (net worth and cash explained to the cent; the only reason allowed: money in transit),
  * income and expenses are exactly the categorised bookings -- never more (a transfer taken for income), never less,
  * nothing is left unclear: every booking without a category has its counterpart (by IBAN, by Kontor's mark, by amount),
  * changes in value are exactly the value changes made -- an offline booking whose payment was not found would show here,
  * the net worth moves by what was booked in the area, and at the end of every month every account stands where its bookings
    left it: the net worth, the money in the bank and what is owed are the sums of them (check_balances).

A failure names its world ("seed …"); KONTOR_FUZZ_SEED=<number> builds it again. Below them: what random worlds found, built
by hand, and a fixed list of single special cases (a cent, nearly 100 million, 0.00, two alike on one day, a stake going
negative …), each on every kind of day and between every kind of two areas -- on every run. All names and amounts are made up."""
import datetime
import os
import random
import sys
import unittest
from datetime import date, timedelta

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))
__import__("program")  # the program's parts on the path (src/<area>/), also when run alone
from model import Ledger, accounts_from_export, part, tx_from_export   # noqa: E402
import core                                                         # noqa: E402
import report                                                       # noqa: E402
import categorize                                                   # noqa: E402
import investments                                                  # noqa: E402
import property_years                                               # noqa: E402
from excel import workbook                                          # noqa: E402
from i18n import tr                                                 # noqa: E402
import fixtures as F                                                # noqa: E402

TODAY = date(2026, 6, 20)
START = date(2025, 11, 1)
PRIVATE = ["Privat", "Partnerin", "Kinder"]
COMPANY = ["Alpha GmbH", "Beta GbR", "Gamma KG", "Delta GmbH"]
SHARES = [1.0, 0.5, 1 / 3, 0.749, 0.005, 0.25]
AMOUNTS = [12.5, 250.0, 250.0, 999.99, 1500.0, 0.01, 4000.0, 123456.78]
INCOME = {"Privat": "Gehalt", "Partnerin": "Gehalt", "Kinder": "Gehalt"}     # companies: "Miete"
EXPENSE = ["Lebensmittel", "Wohnen\\Miete"]
MORE_EXPENSE = ["Versicherungen", "Tankstelle", "Restaurants"]              # (not in classic worlds: they draw as before)
CLASSIC = 0.25                  # share of the random worlds built as before: START .. TODAY, every area alike
# the cases nights found before diverse worlds (FOUND up to 3.17.x, test_cashflow's two among them): they build the worlds they
# were found in -- here, in test_rule_worlds and in test_cashflow. Fixed: a case found later (FOUND) is drawn like any other
LEGACY = frozenset({377654401, 357881360, 763175317, 224088165})
PROFILES = {"normal": 4, "quiet": 2, "dormant": 2, "constant": 2, "volatile": 2, "burst": 1, "seasonal": 2}
MANY, SWINGING = 0.05, 0.4      # share of the worlds with very many areas; of the areas (in a world of six or fewer) with an account around zero
SEASON = (12, 6, 7, 8)          # December and summer
CARD = [4.99, 12.5, 2.2, 89.0, 0.01, 19.99, 250.0]                          # a burst: the same amounts many times
TOPUP = [4.99, 2.2, 89.0, 19.99]                                             # ... and top-ups to PayPal (none of AMOUNTS)


def cents(x):
    return int(round(x * 100))


def month_end(d):
    return (d.replace(day=28) + timedelta(days=4)).replace(day=1) - timedelta(days=1)


def months_of(lo, hi):
    y, m = lo.year, lo.month
    while (y, m) <= (hi.year, hi.month):
        yield y, m
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)


def edge_days(start, end):
    return [d for d in (start + timedelta(n) for n in range((end - start).days + 1))
            if d.day in (1, 28, 29, 30, 31) or (d.month, d.day) in ((12, 31), (1, 1)) or d == end]


def edge_day(rnd, start=START, end=TODAY, edges=None):
    """A day, leaning towards the edges: the last and first days of months, the year end, today. edges: edge_days(start,
    end), if known already (a long time: not built anew for every booking)."""
    if rnd.random() < 0.45:
        return rnd.choice(edge_days(start, end) if edges is None else edges)
    return start + timedelta(rnd.randrange((end - start).days + 1))


def some_today(rnd):
    """The last day read: any day from 2023 to 2027, often one at an edge -- the 1st, a month's last day, 31 Dec, 1 Jan, 29 Feb."""
    d = date(2023, 1, 1) + timedelta(rnd.randrange((date(2027, 12, 31) - date(2023, 1, 1)).days + 1))
    r = rnd.random()
    if r < 0.15:
        return d.replace(day=1)
    if r < 0.3:
        return month_end(d)
    if r < 0.36:
        return date(d.year, 12, 31)
    if r < 0.42:
        return date(d.year, 1, 1)
    if r < 0.46:
        return date(2024, 2, 29)
    return d


class World:
    """Areas, accounts and bookings -- built at random from a seed."""

    def __init__(self, seed, privates=None, companies=None, owners=None):
        """A world at random from a seed -- or (privates given) just these areas and owners, without bookings."""
        rnd = self.rnd = random.Random(seed)
        self.seed = seed
        self.accounts = {}              # key -> (name, area, role, iban, kind)
        self.uid = {}                   # key (or an area) -> its id in MoneyMoney
        self.txs = []                   # (id, key, day, amount, extra)
        self.income = {}                # area -> categorised income and expenses booked
        self.value = {}                 # area -> value changes booked
        self.n_iban = 10
        self.between = {}               # (two areas, cents) -> days of payments between them
        self.start, self.today = START, TODAY
        self.profile = {}               # area -> its way of life (none in classic worlds)
        self.since = {}                 # area -> its first day
        self.life = {}                  # account key -> (first day, last day) -- only where it differs from its area's
        self.rest = {}                  # area -> (first day, last day) without any booking
        self.pools = {}                 # area -> the amounts it pays with
        self.notes = {}                 # area -> what is special about it (for the message of a failure)
        self.taken = {cents(x) for x in AMOUNTS}        # amounts odd() does not give
        self.edges = {}
        # which worlds stay classic: decided apart from the seed's own draws, so a classic world is the one this seed built
        # before (and what a night found before, LEGACY, stays what it was)
        self.classic = bool(privates) or seed in LEGACY or random.Random("activity %d" % seed).random() < CLASSIC
        if not self.classic:
            self.today = some_today(rnd)
            n = rnd.choice([rnd.randint(10, 60), rnd.randint(61, 365), rnd.randint(366, 1461), rnd.randint(366, 1461)])
            self.start = self.today - timedelta(n)
            r = rnd.random()
            if r < 0.4:
                self.start = self.start.replace(day=1)
            elif r < 0.55 and month_end(self.start) <= self.today - timedelta(7):
                self.start = month_end(self.start)
        self.privates = privates or PRIVATE[:rnd.choice([1, 1, 2, 3])]
        self.companies = (companies or []) if privates else rnd.sample(COMPANY, rnd.choice([0, 1, 1, 2, 2, 3, 4]))
        # (what a seed has besides is drawn apart from the seed's own draws: every other world stays the one it was)
        more = None if self.classic else random.Random("more %d" % seed)
        if more and more.random() < MANY:       # very many areas: companies of companies, each owned by any before it
            self.companies = self.companies + ["Firma %02d GmbH" % (i + 1) for i in range(more.choice([8, 15, 30]))]
        self.areas = self.privates + self.companies
        for a in self.areas:
            self.account(a, "bank", "Konto " + a, "cash", bank=True)
            if a in self.privates and rnd.random() < 0.5:
                self.account(a, "tg", "Tagesgeld " + a, "cash", bank=True)
            if rnd.random() < 0.4:
                self.account(a, "paypal", "PayPal " + a, "cash")          # cash, but no IBAN: found by amount and category only
        # who owns whom: each company by one or two owners -- you, another private area, or a company named before it
        self.owners = {}
        for i, c in enumerate(self.companies):
            pool = self.privates + self.companies[:i]
            self.owners[c] = dict((owners or {}).get(c) or {o: rnd.choice(SHARES) for o in rnd.sample(pool, min(len(pool), rnd.choice([1, 1, 2])))})
            for o in self.owners[c]:
                self.account(o, "stake:" + c, "Beteiligung " + c, "participations")
                self.account(c, "kap:" + o, "Kapitalkonto " + o, "liabilities")
        # the participation Kontor keeps (Booking rules): one per company, held by its first owner -- money between the two
        # without a booking against an account counts into it, and what it is not (yet) worth more is its change in value
        self.holder = {c: sorted(self.owners[c])[0] for c in self.companies}
        self.account(self.privates[0], "kredit", "Darlehen von Freund", "liabilities")
        self.account(self.privates[0], "ford", "Darlehen an Freund", "receivables")
        self.account(self.privates[0], "immo", "Wohnung", "real_estate")
        self.since = {a: self.start for a in self.areas}
        if privates:
            return
        if self.classic:
            for a in self.areas:        # money to start with, before anything happens
                self.add(a, "bank", START, rnd.choice([5000.0, 250000.0]), cat=self.cat_in(a), counts=True)
            for _ in range(rnd.randint(15, 70)):
                self.happen()
            return
        self.ways_of_life()
        for a in self.areas:
            self.add(a, "bank", self.since[a], rnd.choice(self.pools[a][:2] if self.profile[a] == "volatile" else [5000.0, 250000.0]),
                     cat=self.cat_in(a), counts=True)
        for a in self.areas:
            if a + "|k2" in self.accounts:          # a second account, opened with a transfer from the first
                self.move(a, "bank", "k2", self.life[a + "|k2"][0], self.rnd.choice(self.pools[a]))
            if self.profile[a] == "constant":
                self.monthly(a)
            for d in self.own_days(a):
                self.happen(a, d)
            if self.profile[a] == "burst":
                self.burst(a)
        for a in self.areas:
            if a + "|k2" in self.accounts and self.life[a + "|k2"][1] < self.today:
                self.close(a, "k2")
        for a in self.areas:
            if more.random() < SWINGING / max(1.0, len(self.areas) / 6):
                self.swing(more, a)
            if more.random() < SWINGING / 2 / max(1.0, len(self.areas) / 6):
                self.clearing(more, a)

    # -- time and ways of life ---------------------------------------------------------------------------------------------
    def ways_of_life(self):
        """Each area's way of life, its first day, a time it rests, a second account; the amounts it pays with."""
        rnd = self.rnd
        for a in self.areas:
            if a != self.privates[0] and rnd.random() < 0.25 and (self.today - self.start).days >= 40:
                self.since[a] = self.start + timedelta(rnd.randint(7, (self.today - self.start).days - 7))
                self.notes[a] = ["from %s" % self.since[a]]
            else:
                self.notes[a] = []
            p = self.profile[a] = rnd.choices(list(PROFILES), list(PROFILES.values()))[0]
            lo, span = self.since[a], (self.today - self.since[a]).days
            if p == "dormant":
                if span >= 400:
                    n = rnd.randint(365, min(span - 20, 550))
                elif span >= 30:
                    n = int(span * rnd.uniform(0.4, 0.7))
                else:
                    p = self.profile[a] = "quiet"
                if p == "dormant":
                    g = lo + timedelta(rnd.randint(1, span - n - 5))
                    self.rest[a] = (g, g + timedelta(n))
                    self.notes[a].append("rests %s..%s" % self.rest[a])
            if p == "volatile":         # from a cent to 20 million
                self.pools[a] = [max(0.01, round(10 ** rnd.uniform(-2, 7.3), 2)) for _ in range(8)]
                self.taken.update(cents(x) for x in self.pools[a])
            else:
                self.pools[a] = AMOUNTS
            if span >= 20 and rnd.random() < 0.3:
                k = self.account(a, "k2", "Zweitkonto " + a, "cash", bank=True)
                for _ in range(30):
                    o = lo + timedelta(rnd.randint(1, span - 2))
                    c = o + timedelta(rnd.randint(1, (self.today - o).days)) if rnd.random() < 0.5 else self.today
                    if self.area_alive(a, o) and self.area_alive(a, c) and c > o:
                        break
                else:
                    o, c = lo, self.today
                self.life[k] = (o, c)
                self.notes[a].append("second account %s..%s" % (o, "" if c == self.today else c))
            self.notes[a].insert(0, self.profile[a])

    def area_alive(self, area, day):
        r = self.rest.get(area)
        return self.since[area] <= day <= self.today and not (r and r[0] <= day <= r[1])

    def alive(self, k, day):
        """May the account have a booking on this day: it exists, and its area does not rest."""
        area = self.accounts[k][1]
        lo, hi = self.life.get(k, (self.since[area], self.today))
        if not (lo <= day <= hi and self.area_alive(area, day)):
            return False
        return "|stake:" not in k or day >= self.since[k.split("|stake:")[1]]     # a stake: once its company is there

    def happen(self, a=None, d=None, what=None):
        """Something happens (event, or what) -- only where every booking of it may be: otherwise nothing."""
        n, income, value = len(self.txs), dict(self.income), dict(self.value)
        what() if what else self.event(a, d)
        if any(not self.alive(e[1], e[2]) for e in self.txs[n:]):
            del self.txs[n:]
            self.income, self.value = income, value

    def edge_day(self, lo=None, hi=None):
        lo, hi = lo or self.start, hi or self.today
        if (lo, hi) not in self.edges:
            self.edges[(lo, hi)] = edge_days(lo, hi)
        return edge_day(self.rnd, lo, hi, self.edges[(lo, hi)])

    def own_days(self, a):
        """The days on which something starts in the area, by its way of life."""
        rnd, p, lo = self.rnd, self.profile[a], self.since[a]
        months = max(1.0, ((self.today - lo).days + 1) / 30.4)
        rate = rnd.choice([rnd.uniform(0.3, 2), rnd.uniform(2, 8)]) / max(1.0, len(self.areas) / 2.5)    # many areas: each a little less
        n = {"quiet": rnd.randint(0, 4), "constant": rnd.randint(0, 3), "burst": int(months * rate / 2)}.get(p, int(months * rate) + 1)
        out = []
        for _ in range(min(n, 200)):
            for _ in range(40):
                d = self.edge_day(lo)
                if p == "seasonal" and d.month not in SEASON and rnd.random() < 0.85:
                    continue
                if self.area_alive(a, d):
                    out.append(d)
                    break
        return out

    def monthly(self, a):
        """Every month the same: income, an expense, savings to the area's own savings account, a standing order to another
        area -- each with its amount, on its day of the month (30 and 31: or the month's last day)."""
        rnd = self.rnd
        plan = [(rnd.choice([1, 2, 15, 28, 30, 31]), self.odd(), "in"), (rnd.choice([1, 3, 15, 31]), self.odd(), "out")]
        if a + "|tg" in self.accounts and rnd.random() < 0.7:
            plan.append((rnd.choice([1, 28, 31]), self.odd(), "save"))
        others = [o for o in self.areas if o != a]
        if others and rnd.random() < 0.5:
            plan.append((rnd.choice([1, 15, 30, 31]), self.odd(), rnd.choice(others)))
        mine = [c for c in self.companies if a in self.owners[c]]
        if mine and rnd.random() < 0.5:
            plan.append((rnd.choice([1, 10, 31]), self.odd(), "stake:" + rnd.choice(mine)))
        self.notes[a].append("monthly %s" % ", ".join("%s on %d" % (what, day) for day, _, what in plan))
        for y, m in months_of(self.since[a], self.today):
            for day, x, what in plan:
                d = date(y, m, min(day, month_end(date(y, m, 1)).day))
                if not self.area_alive(a, d):
                    continue
                if what == "in":
                    self.add(a, "bank", d, x, cat=self.cat_in(a), counts=True)
                elif what == "out":
                    self.add(a, "bank", d, -x, cat=rnd.choice(EXPENSE), counts=True)
                elif what == "save":
                    self.move(a, "bank", "tg", d, x, lag=rnd.choice([0, 0, 1]), days=10)
                elif what.startswith("stake:"):     # into the company, booked by hand on the stake and (mostly) its capital account
                    self.happen(what=lambda: self.contribute(a, what[6:], d, x, rnd.choice([0, 1, 2])))
                else:                   # a standing order: from the bank to the other area's bank, a day later there at most
                    self.happen(what=lambda: [self.add(a, "bank", d, -x, iban=self.iban(what), purpose="Dauerauftrag", to=what),
                                              self.add(what, "bank", min(d + timedelta(rnd.choice([0, 1])), self.today), x, iban=self.iban(a),
                                                       purpose="Dauerauftrag", to=a)])

    def contribute(self, o, c, d, x, lag):
        """A contribution of o into c: paid, booked on o's stake (on the day or up to two days later), arriving in the company,
        booked there on o's capital account (on the day paid or arrived; now and then not at all)."""
        rnd, later = self.rnd, min(d + timedelta(lag), self.today)
        self.add(o, "bank", d, -x, iban=self.iban(c), cat=rnd.choice(["Umbuchung", ""]), purpose="Einlage " + c)
        self.add(o, "stake:" + c, min(d + timedelta(rnd.choice([0, 0, 1, 2])), self.today), x, purpose="Einlage " + c)
        self.add(c, "bank", later, x, iban=self.iban(o), purpose="Einlage")
        if rnd.random() < 0.6:
            self.add(c, "kap:" + o, rnd.choice([d, later]), -x, purpose="Einlage")      # on the day paid (mirrored) or arrived

    def burst(self, a):
        """One month with hundreds of bookings: card payments and refunds, all with a category -- and some of everything else."""
        rnd = self.rnd
        for _ in range(30):
            d0 = self.edge_day(self.since[a])
            days = [d for d in (d0.replace(day=1) + timedelta(i) for i in range(month_end(d0).day)) if self.area_alive(a, d)]
            if days:
                break
        else:
            return
        keys = [k for k in ("bank", "paypal", "k2") if a + "|" + k in self.accounts]
        n = rnd.randint(150, 400)
        self.notes[a].append("%d bookings in %s" % (n, d0.strftime("%Y-%m")))
        for _ in range(n):
            d, k = rnd.choice(days), rnd.choice(keys)
            if not self.alive(a + "|" + k, d):
                k = "bank"
            x = rnd.choice(CARD) if rnd.random() < 0.6 else round(rnd.uniform(0.01, 600), 2)
            self.add(a, k, d, x if rnd.random() < 0.12 else -x, cat=rnd.choice(EXPENSE + MORE_EXPENSE), counts=True)
        x = rnd.choice(TOPUP)
        lo, hi = days[0] - timedelta(14), days[-1] + timedelta(14)
        if a + "|paypal" in self.accounts and rnd.random() < 0.5 and not any(
                self.accounts[e[1]][1] == a and cents(abs(e[3])) == cents(x) and lo <= e[2] <= hi for e in self.txs):
            n = rnd.randint(10, 60)     # many top-ups of one amount (nothing else of it nearby), each booked by PayPal on its day
            self.notes[a].append("%d top-ups of %.2f" % (n, x))
            for _ in range(n):
                d = rnd.choice(days)
                if self.alive(a + "|paypal", d):
                    self.add(a, "bank", d, -x, cat="Umbuchung", name="PayPal")
                    self.add(a, "paypal", d, x, cat="Umbuchung", name="PayPal")
            self.between.setdefault((a + "|paypal", cents(x)), []).extend(days)     # (no other move of the amount near them)
        for _ in range(rnd.randint(2, 12)):
            self.happen(a, rnd.choice(days))

    def move(self, a, src, dst, d, x, lag=0, days=2 * report.PAIR_DAYS_IBAN_BOTH):
        """From one bank account of the area to another (both naming each other) -- an amount no other such move between the two
        has within four weeks (else one no other booking has; a month apart, each finds its own)."""
        if not self.fits(a + "|" + src + ">" + dst, d, x, days):
            x = self.odd()
        n = len(self.txs)
        self.add(a, src, d, -x, iban=self.iban(a, dst), cat=self.rnd.choice(["Umbuchung", ""]))
        self.add(a, dst, min(d + timedelta(lag), self.today), x, iban=self.iban(a, src))
        if any(not self.alive(e[1], e[2]) for e in self.txs[n:]):
            del self.txs[n:]

    def close(self, a, key):
        """The account is closed on its last day: what is left goes back to the bank account -- 0 afterwards, nothing more."""
        k, last = a + "|" + key, self.life[a + "|" + key][1]
        bal = round(sum(e[3] for e in self.txs if e[1] == k), 2)
        if abs(bal) < 0.005:
            return
        parts = [bal]
        while not all(self.fits(a + "|" + key + ">bank", last, x, 2 * report.PAIR_DAYS_IBAN_BOTH) for x in parts):
            y = self.odd()              # the rest in two moves, each with an amount of its own
            parts = [y, round(bal - y, 2)]
        for x in parts:
            self.add(a, key, last, -x, iban=self.iban(a), cat=self.rnd.choice(["Umbuchung", ""]), purpose="Auflösung")
            self.add(a, "bank", last, x, iban=self.iban(a, key), purpose="Auflösung")

    def swing(self, rnd, a):
        """An account that runs above and below zero (an overdraft, a company's current account): its balance is brought to one
        point after the other -- above, below, to the cent zero, a cent beside it -- by income, an expense or a transfer from
        or to the area's bank account, and rests there for days or a year. On an account of its own, or on the area's own bank
        account between everything else."""
        own = rnd.random() < 0.75
        key, last = "kk" if own else "bank", self.since[a]
        if own:
            self.account(a, "kk", "Kontokorrent " + a, "cash", bank=True)
        days = sorted({self.since[a] + timedelta(rnd.randrange((self.today - self.since[a]).days + 1)) for _ in range(rnd.randint(3, 14))})
        points = []
        for d in days:
            if not self.alive(a + "|" + key, d) or (d - last).days < rnd.choice([0, 0, 20, 100]):
                continue
            x = rnd.choice([0.0, 0.0, 0.01, -0.01, 1.0, -1.0]) * rnd.choice([1, 1, 5000.0]) + rnd.choice([0, 0, 0, 1, -1]) * round(rnd.uniform(1, 90000), 2)
            bal = round(sum(e[3] for e in self.txs if e[1] == a + "|" + key and e[2] <= d), 2)
            move, last = round(x - bal, 2), d
            if cents(move) == 0:
                continue
            points.append("%s %.2f" % (d, x))
            if own and rnd.random() < 0.4 and self.fits(a + "|bank>kk", d, abs(move), 2 * report.PAIR_DAYS_IBAN_BOTH) and cents(abs(move)) not in self.taken:
                self.taken.add(cents(abs(move)))
                self.add(a, "kk", d, move, iban=self.iban(a), cat=rnd.choice(["Umbuchung", ""]))
                self.add(a, "bank", d, -move, iban=self.iban(a, "kk"))
            else:
                self.add(a, key, d, move, cat=self.cat_in(a) if move > 0 else rnd.choice(EXPENSE + MORE_EXPENSE), counts=True)
        self.notes[a].append("%s runs %s" % (key, ", ".join(points) or "nowhere"))

    def clearing(self, rnd, a):
        """A clearing account with somebody else, kept by hand: money lent and borrowed in turn -- what they owe you becomes what
        you owe them and back, now and then settled to the cent. Kept as a receivable or as a debt; the payment on the day
        or up to three days before the booking (never two of one amount near each other)."""
        self.account(a, "vk", "Verrechnungskonto Freundin", rnd.choice(["receivables", "liabilities"]))
        points = []
        for d in sorted({self.since[a] + timedelta(rnd.randrange((self.today - self.since[a]).days + 1)) for _ in range(rnd.randint(2, 9))}):
            later = min(d + timedelta(rnd.choice([0, 0, 1, 3])), self.today)
            bal = round(sum(e[3] for e in self.txs if e[1] == a + "|vk" and e[2] <= later), 2)
            x = -bal if rnd.random() < 0.3 else round((1 if bal < 0 else -1 if bal > 0 else rnd.choice([1, -1])) * (abs(bal) + rnd.uniform(1, 9000)), 2)
            if not self.alive(a + "|bank", d) or not self.alive(a + "|vk", later) or cents(x) == 0 or cents(abs(x)) in self.taken:
                continue
            self.taken.add(cents(abs(x)))
            points.append("%s %.2f" % (later, bal + x))
            self.add(a, "bank", d, -x, name="Freundin")
            self.add(a, "vk", later, x, name="Freundin")
        self.notes[a].append("vk (%s) runs %s" % (self.accounts[a + "|vk"][2], ", ".join(points) or "nowhere"))

    def fits(self, key, d, x, days):
        """No other transfer of this kind with this amount within the days -- noted, if so."""
        seen = self.between.setdefault((key, cents(x)), [])
        if any(abs((d - e).days) <= days for e in seen):
            return False
        seen.append(d)
        return True

    # -- accounts and bookings ---------------------------------------------------------------------------------------------
    def account(self, area, key, name, role, bank=False):
        k = area + "|" + key
        if k not in self.accounts:
            iban = None
            if bank:
                self.n_iban += 1
                iban = "DE%02d" % self.n_iban
            self.accounts[k] = (name, area, role, iban, "bank" if bank else "offline")
            self.uid[k] = F.uid("world/" + k)
        return k

    def iban(self, area, key="bank"):
        return self.accounts[area + "|" + key][3]

    def add(self, area, key, day, amount, counts=False, value=False, to=None, **extra):
        k = area + "|" + key
        assert k in self.accounts, k
        tid = len(self.txs) + 1
        self.txs.append((tid, k, day, round(amount, 2), extra))
        if to is not None and self.holder.get(to) == area:          # money to (from) a company whose participation is kept here
            value = True
        if counts:
            self.income[area] = round(self.income.get(area, 0.0) + round(amount, 2), 2)
        if value:
            self.value[area] = round(self.value.get(area, 0.0) + round(amount, 2), 2)
        return tid

    def cat_in(self, area, d=None):
        if d and d.month == 12 and area in self.privates and self.profile.get(area) == "seasonal":
            return "Bonus"
        return INCOME.get(area, "Miete")

    def cat_out(self, area, d):
        p = self.profile.get(area)
        if p == "seasonal" and d.month == 12:
            return "Geschenke"
        if p == "seasonal" and d.month in SEASON:
            return "Freizeit\\Urlaub"
        return self.rnd.choice(EXPENSE if self.classic else EXPENSE + MORE_EXPENSE)

    def amount(self):
        return self.rnd.choice(AMOUNTS)

    def amount_for(self, a, d):
        x = self.rnd.choice(self.pools[a])
        if self.profile.get(a) == "seasonal" and d.month in SEASON:
            x = round(x * self.rnd.choice([3, 10]), 2)
        return x

    def flip(self, a):
        """Volatile: now and then income booked back, an expense refunded."""
        return -1 if self.profile.get(a) == "volatile" and self.rnd.random() < 0.3 else 1

    def amount_between(self, a, b, d):
        """An amount for a payment between two areas that no other payment between them has within ten days: two such payments
        at the same distance from a booking by hand could each be its other side -- Kontor leaves that open on purpose."""
        pool = self.pools.get(a, AMOUNTS)
        for x in self.rnd.sample(pool, len(pool)) + [self.odd()]:
            days = self.between.setdefault((frozenset((a, b)), int(round(x * 100))), [])
            if all(abs((d - e).days) > 10 for e in days):
                days.append(d)
                return x
        return self.odd()

    def amount_alone(self, area, key, d, x):
        """The amount -- unless another transfer of this kind in the area has it within two weeks: then one no other booking has.
        Of two such transfers a few days apart, each arriving days later, the two bookings of one day pair and the other two
        stay open, on purpose (test_cashflow: a pair on one day is not split up) -- found by a night's run, seed 224088165."""
        days = self.between.setdefault((area + "|" + key, int(round(x * 100))), [])
        if any(abs((d - e).days) <= 2 * report.PAIR_DAYS_CAT for e in days):
            return self.odd()
        days.append(d)
        return x

    def odd(self):
        """An amount no other booking has: a value change must not look like the other side of a payment."""
        while True:
            x = round(self.rnd.uniform(100, 9000), 2)       # (cents at random)
            if cents(x) not in self.taken:
                self.taken.add(cents(x))
                return x

    def other(self, a, d):
        """Another area for a payment between two: one that is there on the day (a quiet one seldom)."""
        if self.classic:
            return self.rnd.choice([o for o in self.areas if o != a])
        there = [o for o in self.areas if o != a and self.area_alive(o, d) and (self.profile[o] != "quiet" or self.rnd.random() < 0.2)]
        return self.rnd.choice(there) if there else None

    def owner_of(self, a):
        """A company and one of its owners: at random (classic), or one where the area is the one or the other."""
        if self.classic:
            c = self.rnd.choice(self.companies)
            return c, self.rnd.choice(sorted(self.owners[c]))
        pairs = [(c, o) for c in self.companies for o in sorted(self.owners[c]) if a in (c, o)]
        return self.rnd.choice(pairs) if pairs else (None, None)

    # -- what happens ------------------------------------------------------------------------------------------------------
    def event(self, a=None, d=None):
        """Something happens: at random (classic) or in the area on the day, with its amounts."""
        rnd = self.rnd
        if a is None:
            d, x = self.edge_day(), self.amount()
        else:
            x = self.amount_for(a, d)
        lag = rnd.choice([0, 0, 1, 2, 3])
        later = min(d + timedelta(lag), self.today)
        if a is None:
            a = rnd.choice(self.areas)
        kind = rnd.randrange(13 if self.classic else 15)
        p = self.privates[0]
        if kind in (6, 7, 8) and not self.classic and a != p:          # the friend and the flat are yours
            return
        if kind == 0:                                               # income
            self.add(a, "bank", d, x * self.flip(a), cat=self.cat_in(a, d), counts=True)
        elif kind == 1:                                             # an expense
            self.add(a, "bank", d, -x * self.flip(a), cat=self.cat_out(a, d), counts=True)
        elif kind == 2 and a + "|tg" in self.accounts:              # to the area's own savings account (and back)
            s = rnd.choice([1, -1])
            self.add(a, "bank", d, -s * x, iban=self.iban(a, "tg"), cat=rnd.choice(["Umbuchung", ""]))
            self.add(a, "tg", later, s * x, iban=self.iban(a))
        elif kind == 3 and len(self.areas) > 1:                     # between two areas, bank to bank
            b = self.other(a, d)
            if b is None:
                return
            x = self.amount_between(a, b, d)
            self.add(a, "bank", d, -x, iban=self.iban(b), cat=rnd.choice(["Umbuchung", ""]), to=b)
            self.add(b, "bank", min(d + timedelta(rnd.choice([0, 1, 3, 5])), self.today), x, iban=self.iban(a), cat=rnd.choice(["Umbuchung", ""]), to=a)
        elif kind == 4 and self.companies:                          # a contribution into a company, booked on the stake (and the capital account)
            c, o = self.owner_of(a)
            if c is None:
                return
            self.contribute(o, c, d, self.amount_between(o, c, d), lag)
        elif kind == 5 and len(self.areas) > 1:                     # a loan between two areas, booked on both sides; part back later
            b = self.other(a, d)
            if b is None:
                return
            self.account(a, "dar:" + b, "Darlehen an " + b, "receivables")
            self.account(b, "dar:" + a, "Darlehen von " + a, "liabilities")
            back = min(d + timedelta(rnd.randint(20, 60)), self.today)
            x = self.amount_between(a, b, d)
            for day, y in ((d, x), (back, -self.amount_between(a, b, back))):
                if day > self.today or (y < 0 and rnd.random() < 0.5):
                    continue
                arrive = min(day + timedelta(rnd.choice([0, 1, 2])), self.today)
                self.add(a, "bank", day, -y, iban=self.iban(b), purpose="Darlehen")
                self.add(a, "dar:" + b, day, y, purpose="Darlehen " + b)
                self.add(b, "bank", arrive, y, iban=self.iban(a), purpose="Darlehen")
                self.add(b, "dar:" + a, rnd.choice([day, arrive]), -y, purpose="Darlehen " + a)
        elif kind == 6:                                             # a friend: lent to or borrowed from, booked by hand days later
            # (two loans of one amount days apart, each booked days later: which booking is whose is open -- seed 212434630)
            x = self.amount_alone(p, "freund", d, x)
            if rnd.random() < 0.5:
                self.add(p, "bank", d, -x, name="Freund")
                self.add(p, "ford", later, x, name="Freund")
            else:
                self.add(p, "bank", d, x, name="Freund")
                self.add(p, "kredit", later, -x, name="Freund")
        elif kind == 7:                                             # interest on the friend's loan: a cost, booked by hand
            i = round(x * 0.03, 2) or 0.01
            self.add(p, "kredit", d, -i, purpose="Zinsen")
        elif kind == 8:                                             # the flat changes in value (by hand, an amount nothing else has)
            self.add(p, "immo", d, rnd.choice([1, -1]) * self.odd(), purpose="Wertanpassung", value=True)
        elif kind == 9 and self.companies:                          # Kontor's value adjustment of a stake
            c, o = self.owner_of(a)
            if c is None or (not self.classic and o != a):
                return
            self.add(o, "stake:" + c, d, rnd.choice([1, -1]) * x, purpose="Wertanpassung · #kontor-wert-%s-%d" % (d.strftime("%Y%m%d"), len(self.txs)),
                     value=True)
        elif kind == 10:                                            # an expense in a company or a second income
            if a in self.companies:
                self.add(a, "bank", d, -x * self.flip(a), cat=self.cat_out(a, d), counts=True)
            else:
                self.add(a, "bank", d, x * self.flip(a), cat=self.cat_in(a, d), counts=True)
        elif kind == 11 and a + "|paypal" in self.accounts:         # to PayPal and back: both sides "Umbuchung", no IBAN, a week apart at most
            s = rnd.choice([1, -1])
            x = self.amount_alone(a, "paypal", d, x)
            self.add(a, "bank", d, -s * x, cat="Umbuchung", name="PayPal")
            self.add(a, "paypal", min(d + timedelta(rnd.choice([0, 1, 3, 5, 7])), self.today), s * x, cat="Umbuchung", name="PayPal")
        elif kind == 12 and len(self.areas) > 1:                    # rent paid to another area: income there, an expense here
            b = self.other(a, d)
            if b is None:
                return
            self.add(a, "bank", d, -x, iban=self.iban(b), cat="Miete", purpose="Miete", counts=True)
            self.add(b, "bank", later, x, iban=self.iban(a), cat="Miete", purpose="Miete", counts=True)
        elif kind == 13 and a + "|k2" in self.accounts:             # income or an expense on the second account
            if rnd.random() < 0.5:
                self.add(a, "k2", d, x * self.flip(a), cat=self.cat_in(a, d), counts=True)
            else:
                self.add(a, "k2", d, -x * self.flip(a), cat=self.cat_out(a, d), counts=True)
        elif kind == 14 and a + "|k2" in self.accounts:             # between the two bank accounts of the area
            self.move(a, *rnd.choice([("bank", "k2"), ("k2", "bank")]), d, x, lag=lag)

    # -- Kontor's view of it -----------------------------------------------------------------------------------------------
    def export(self):
        """Accounts and bookings as MoneyMoney exports them (for the ledger here, and for the simulated MoneyMoney of the click
        paths, test_clickpaths)."""
        raw = []
        for area in self.areas:
            self.uid[area] = F.uid("world-area/" + area)
            raw.append({"uuid": self.uid[area], "name": area, "indentation": 0, "type": "Kontengruppe", "group": True, "balance": [[0, "EUR"]], "currency": "EUR"})
            for k, (name, a, role, iban, kind) in self.accounts.items():
                if a != area:
                    continue
                bal = round(sum(e[3] for e in self.txs if e[1] == k), 2)
                raw.append({"uuid": self.uid[k], "name": name, "indentation": 1, "type": "Offline-Konto" if kind == "offline" else "Girokonto", "group": False,
                            "balance": [[bal, "EUR"]], "currency": "EUR", "iban": iban, "accountNumber": iban or "",
                            "bankCode": "" if kind == "offline" else "10000000", "portfolio": False,
                            "refreshTimestamp": None if kind == "offline" else datetime.datetime(2026, 6, 1)})
        rows = []
        for i, k, day, amount, extra in self.txs:
            extra = dict(extra)
            rows.append({"id": i, "accountUuid": self.uid[k], "bookingDate": datetime.datetime(day.year, day.month, day.day, 12), "amount": amount,
                         "currency": "EUR", "name": extra.pop("name", "x"), "purpose": extra.pop("purpose", ""), "categoryPath": extra.pop("cat", ""),
                         "accountNumber": extra.pop("iban", ""), "booked": True, "comment": ""})
        return raw, rows

    def ledger(self):
        raw, rows = self.export()
        return Ledger(accounts_from_export(raw), tx_from_export(rows))

    def settings(self):
        """The settings of this world as Kontor keeps them (areas, companies, the accounts' positions) -- after export()."""
        roles = {self.uid[k]: v[2] for k, v in self.accounts.items()}
        areas = [{"id": self.uid[a], "name": a, "kind": "private" if a in self.privates else "company", "main_area": a == self.privates[0],
                  "accounts": [self.uid[a]], **({} if a in self.privates else {"share": round(sum(self.owners[a].values()) / len(self.owners[a]), 4)})}
                 for a in self.areas]
        companies = [{"area": self.uid[c], "participation": self.uid[self.holder[c] + "|stake:" + c]} for c in self.companies]
        # accounts shown as one (Konten & Regeln -> Konten): drawn apart (the world stays the one it was), of one area and
        # position each -- the click paths open and close them
        pick, by = random.Random("merged %r" % (self.seed,)), {}
        for k, v in sorted(self.accounts.items()):
            by.setdefault((v[1], v[2]), []).append(k)
        two = [ks for ks in by.values() if len(ks) > 1]
        merged = [{"id": "w%d" % i, "name": pick.choice(["", "Zusammen"]), "accounts": [self.uid[k] for k in pick.sample(ks, min(len(ks), pick.choice([2, 3])))]}
                  for i, ks in enumerate(pick.sample(two, min(len(two), pick.choice([0, 1, 2]))))]
        return {"balance": {"roles": roles, "merged": merged}, "areas": areas, "companies": companies}

    def config(self):
        s = self.settings()
        return core.merged_config(s), dict(s["balance"]["roles"])

    def datasets(self, with_investments=False):
        """The datasets by area name -- with_investments: and every investment's account taken from them (investments.py)."""
        led = self.ledger()
        config, roles = self.config()
        areas = core.bereiche_for(led, config)
        data = {b["name"]: report.build_dataset(led, config, {}, self.today, b, dict(roles)) for b in areas}
        report.equity_ratio(led, config, dict(roles), areas, {str(b["id"]): data[b["name"]] for b in areas})
        if with_investments:
            return data, investments.build(led, config, {str(b["id"]): data[b["name"]] for b in areas}, areas, dict(roles))
        return data

    def describe(self):
        areas = ", ".join("%s (%s)" % (a, ", ".join(self.notes[a])) if self.notes.get(a) else a for a in self.areas)
        return "%s..%s, %d bookings; %s; owners %s" % (self.start, self.today, len(self.txs), areas,
                                                      {c: {o: round(s, 4) for o, s in v.items()} for c, v in self.owners.items()})


def year_table(acc, plan=False):
    """A property's account by year (property_years.account) as its columns: (year, kind) -> row -> amount (0.0 where nothing, None
    unknown) -- with the plan of the years that have bookings under (year, "plan")."""
    cols = [(c["year"], c["kind"]) for c in acc["columns"]]
    cols += [(y, "plan") for y in acc["both_years"]] if plan else []

    def cell(r, y, kind):
        return r.get("t", 0.0) if kind == "total" else r["p" if kind == "plan" else "a"].get(str(y), 0.0)
    return {(y, kind): {r["key"]: cell(r, y, kind) for r in acc["rows"]} for y, kind in cols}


def check_years(case, acc, inv, obj, calc, msg="", rate=None):
    """What holds for every property's account by year (property_years.py), to the cent: its booked result is the tax overview's (obj:
    year -> the property's line there), its cash, worth and debt are its account's (inv: investments.py), its plan is the
    calculation's (calc: core.immo_results, None: none); every column adds up in itself, sub-rows to theirs; the differences are
    booked less planned; the years follow each other, each once (the running one also with the rest of its plan)."""
    T = year_table(acc, plan=True)
    cols = [(c["year"], c["kind"]) for c in acc["columns"]]
    case.assertEqual([y for y, _ in cols], sorted(y for y, _ in cols), msg)
    case.assertEqual(len(set(cols)), len(cols), msg)
    booked = [y for y, k in cols if k in ("actual", "todate")]
    case.assertEqual(booked, list(range(booked[0], booked[-1] + 1)) if booked else [], msg)
    for y, k in cols:
        case.assertTrue(k in ("actual", "plan") or cols.count((y, "todate")) == 1, "%s %s" % (msg, cols))
    subs, head = {}, None
    for r in acc["rows"]:
        head = head if r.get("sub") else r["key"]
        if r.get("sub"):
            subs.setdefault(head, []).append(r["key"])
    for (y, kind), c in T.items():
        at = "%s %s %s" % (msg, y, kind)

        def adds(total, *parts, sign=1):
            vs = [c.get(k, 0.0) for k in parts]
            if c.get(total, 0.0) is None or any(v is None for v in vs):
                case.assertTrue(c.get(total, 0.0) is None or total in ("interest",), "%s: %s known of unknown parts" % (at, total))
                return
            case.assertAlmostEqual(c.get(total, 0.0), sum(vs), 2, "%s: %s" % (at, total))
        adds("result", "rent", "costs", "vat", "interest", "depreciation")
        adds("result_after_tax", "result", "tax")
        adds("cash_before", "paid", "reserve", "cash_interest", "repayment")
        adds("cashflow", "cash_before", "distribution")
        adds("own", "cash_before", "purchase", "sale", "drawdown", "payoff")
        adds("equity", "value", "debt")
        if c["cashflow"] is not None:
            case.assertAlmostEqual(c["wealth_build"], c["cashflow"] - c["repayment"], 2, at)
        for total in ("interest", "tax"):
            if subs.get(total):
                adds(total, *subs[total])
        if kind in ("actual", "todate"):
            o, ys = obj.get(str(y)) or {}, str(y)
            if c["result"] is not None:
                case.assertAlmostEqual(c["result"], o.get("result") or 0.0, 2, "%s: not the tax overview's result" % at)
                case.assertAlmostEqual(c["depreciation"], -(o.get("depreciation") or 0.0), 2, at)
                # (net or as paid: the VAT taken out of rent and costs stands in its own row)
                case.assertAlmostEqual(c["rent"] + c["costs"] + c.get("vat", 0.0) + c["interest"],
                                       sum((o.get("kinds") or {}).values()) + (o.get("loan_interest") or 0.0), 2, at)
                among = o.get("among") or []                   # (other partners, shares or rates than today's: each one's part at their own)
                case.assertTrue(not among or abs(sum(x["amount"] for x in among) - o["result"]) < 0.005, at)
                if rate is not None:
                    case.assertAlmostEqual(c["tax"], sum(part(-x["amount"], 42 if x["rate"] is None else x["rate"], 100) for x in among) if among
                                           else round(-c["result"] * rate, 2), 2, at)
                    paid = (inv.get("tax") or {}).get("years") or {}       # (its account: from the year of its first payment on)
                    case.assertAlmostEqual(paid.get(ys, c["tax"]), c["tax"], 2, "%s: not its account's tax" % at)
            L = {k: v["years"].get(ys, 0.0) for k, v in inv["lines"].items()}
            for row, keys in ((("paid", "reserve"), ("income", "costs", "vat")), (("cash_interest",), ("interest",)), (("repayment", "payoff"), ("repayment",)),
                              (("purchase",), ("price", "purchase_costs")), (("sale",), ("proceeds", "sale_costs")), (("drawdown",), ("drawdown",))):
                case.assertAlmostEqual(sum(c.get(k, 0.0) for k in row), sum(L[k] for k in keys), 2, "%s: %s not its account's" % (at, row))
            case.assertAlmostEqual(c["own"], inv["own"]["years"].get(ys, 0.0), 2, "%s: own money" % at)
            state = inv["years"].get(ys) or {"value": None, "debt": None}
            for k, v in (("value", state["value"]), ("debt", None if state["debt"] is None else -state["debt"])):
                case.assertEqual(c[k] is None, v is None, "%s: %s" % (at, k))
                if v is not None:
                    case.assertAlmostEqual(c[k], v, 2, "%s: %s" % (at, k))
    for y in inv["own"]["years"]:                          # no year with money of it is left out
        case.assertTrue(int(y) in booked or not inv["own"]["years"][y], "%s: %s is missing" % (msg, y))
    planned = {j["year"]: j for j in (calc or {}).get("years") or []}
    case.assertEqual(acc["both_years"], [y for y in booked if y in planned], msg)
    for (y, kind), c in T.items():
        if kind == "plan":
            j = planned[y]
            for row, want in (("rent", j["rent"] + j["recoverable_costs"]), ("result", j["result"]), ("tax", j["tax"]), ("result_after_tax", j["result_after_tax"]),
                              ("cash_before", j["cashflow_pre_tax"]), ("cashflow", j["cashflow"]), ("wealth_build", j["wealth_build"]), ("depreciation", j["depreciation"])):
                case.assertAlmostEqual(c.get(row, 0.0), want, 2, "%s %s: %s not the calculation's" % (msg, y, row))
    for r in acc["rows"]:
        for y in acc["both_years"]:
            have = (y, "total") if (y, "total") in T else (y, "todate") if (y, "todate") in T else (y, "actual")
            a, p = T[have][r["key"]], T[(y, "plan")][r["key"]]
            if r["key"] != "roe":
                d = r["d"].get(str(y), 0.0)
                case.assertEqual(d is None, a is None or p is None, "%s %s %s" % (msg, y, r["key"]))
                if d is not None:
                    case.assertAlmostEqual(d, a - p, 2, "%s %s %s" % (msg, y, r["key"]))
    total = next(((y, k) for y, k in cols if k == "total"), None)
    if total:                                              # the running year: as booked, with exactly the plan of the months left
        y, now = total[0], acc["today"][:7]
        ms = [m for m in calc["series_data"]["rent"] if m[:4] == str(y) and m > now]
        case.assertTrue(ms, msg)
        for row, name in (("rent", "rent"), ("reserve", "reserve"), ("distribution", "distribution")):
            if T[(y, "todate")].get(row, 0.0) is None:
                continue
            case.assertAlmostEqual(T[total].get(row, 0.0) - T[(y, "todate")].get(row, 0.0), sum(calc["series_data"][name][m] for m in ms), 1, "%s: %s of the rest" % (msg, row))
        want = sum(d["repayment"][m] for d in calc["series_data"]["loans"].values() for m in ms)
        case.assertAlmostEqual(T[total]["repayment"] - T[(y, "todate")]["repayment"], want, 1, msg)


def check_years_excel(case, acc, msg=""):
    """The workbook of a property's account by year holds its table: every column with its year, every figure to the cent, what is
    unknown as a word -- and the comparison: planned, booked, the difference of each year."""
    if not acc["columns"]:
        return                                                    # (nothing to save: the page offers no Excel)
    T, every = year_table(acc, plan=True), property_years.sheets(acc)
    case.assertEqual(len(every), 2 if acc["both_years"] else 1, msg)
    case.assertTrue(workbook(every).startswith(b"PK"), msg)
    want = [[T[(c["year"], c["kind"])] for c in acc["columns"]]]
    cols = {(c["year"], c["kind"]) for c in acc["columns"]}
    have = lambda y: T[next((y, k) for k in ("total", "todate", "actual") if (y, k) in cols)]
    want.append([v for y in acc["both_years"] for v in (T[(y, "plan")], have(y), {r["key"]: r["d"].get(str(y), 0.0) for r in acc["rows"]})])
    for sheet, columns in zip(every, want):
        case.assertEqual(len(sheet.header), 1 + len(columns), msg)
        rows = [r for r in sheet.rows if len(r) > 1]              # (a block's heading stands alone)
        keys = [r["key"] for r in acc["rows"]]
        case.assertEqual(len(sheet.rows) - len(rows), len({r["block"] for r in acc["rows"]}), msg)
        at = 0
        for row in rows:                                         # each row in the table's order; what is left out holds nothing
            while [c.get(keys[at], 0.0) if c.get(keys[at], 0.0) is not None else tr("unbekannt") for c in columns] != [0.0 if x == "" else x for x in row[1:]]:
                case.assertTrue(all(c.get(keys[at], 0.0) == 0.0 for c in columns), "%s: %s of %s is not in the workbook" % (msg, keys[at], sheet.name))
                at += 1
            at += 1
        case.assertTrue(all(c.get(k, 0.0) == 0.0 for k in keys[at:] for c in columns), msg)


def check_account(case, inv, msg=""):
    """What holds for every investment's account (investments.py): each line is the sum of its parts and of its years, your own
    money the sum of the lines, what went in and came back its two halves, the result the equity plus your own money -- and
    the years' results add up to it. What is unknown has no result; a result needs the purchase in the data."""
    for key in investments.CASH:
        line = inv["lines"][key]
        case.assertAlmostEqual(sum(p["total"] for p in line["parts"]), line["total"], 2, "%s %s" % (msg, key))
        case.assertAlmostEqual(sum(line["years"].values()), line["total"], 2, "%s %s" % (msg, key))
        for p in line["parts"]:
            case.assertAlmostEqual(sum(p["years"].values()), p["total"], 2, "%s %s %s" % (msg, key, p["name"]))
    case.assertAlmostEqual(sum(inv["lines"][k]["total"] for k in investments.CASH), inv["own"]["total"], 2, msg)
    case.assertAlmostEqual(sum(inv["own"]["years"].values()), inv["own"]["total"], 2, msg)
    case.assertAlmostEqual(inv["returned"] - inv["paid_in"], inv["own"]["total"], 2, msg)
    if "tax" in inv:                                    # after tax: the tax line its years, the result and each year's result with it
        case.assertAlmostEqual(sum(inv["tax"]["years"].values()), inv["tax"]["total"], 2, msg)
        first = (inv.get("first") or "")[:4]
        case.assertFalse([y for y in inv["tax"]["years"] if y not in inv["years"] or (first and y < first)], "%s: tax outside its years" % msg)
        case.assertEqual(sorted(inv["results_after_tax"]), sorted(inv["results"]), msg)
        for y, r in inv["results"].items():
            want = None if r is None else round(r + inv["tax"]["years"].get(y, 0.0), 2)
            case.assertEqual(inv["results_after_tax"][y] is None, want is None, msg)
            if want is not None:
                case.assertAlmostEqual(inv["results_after_tax"][y], want, 2, msg)
        if inv["result"] is None:
            case.assertEqual((inv["result_after_tax"], inv["irr_after_tax"]), (None, None), msg)
        else:
            case.assertAlmostEqual(inv["result_after_tax"], inv["result"] + inv["tax"]["total"], 2, msg)
            if not inv["tax"]["years"]:
                case.assertEqual(inv["irr_after_tax"], inv["irr"], msg)
    else:
        case.assertFalse([k for k in ("results_after_tax", "result_after_tax", "irr_after_tax") if k in inv], msg)
    if inv["unknown"]:
        case.assertEqual((inv["result"], inv["multiple"], inv["irr"]), (None, None, None), msg)
        return
    case.assertAlmostEqual(inv["equity"], inv["value"] - inv["debt"], 2, msg)
    case.assertAlmostEqual(inv["result"], inv["equity"] + inv["own"]["total"], 2, msg)
    # a result only where the purchase is in the data: something was paid for it, and no year before that shows a worth
    paid = sorted(y for p in inv["lines"]["price"]["parts"] for y, a in p["years"].items() if a)
    case.assertTrue(paid, msg)
    for y, at in inv["years"].items():
        if y < paid[0]:
            case.assertFalse(at["value"], "%s: worth in %s, before the first payment for it" % (msg, y))
    if all(v is not None for v in inv["results"].values()):
        case.assertAlmostEqual(sum(inv["results"].values()), inv["result"], 2, msg)


def check_your_investments(case, w, data, alone, label):
    """Your own investments on this world (config "investments", investments.py), drawn at random: the accounts of an area
    that hold a worth (no cash, no loans) put together in twos and threes, one named again in a later one, one of another area,
    participations hidden. Each account counts once -- in the first that names it, the later one names it as taken, one of
    another area as such; what is put together is to the cent what its accounts give each by itself (every line, every
    year, the worth); a participation in none and not hidden is listed by itself as it is without yours (alone: the
    investments then), a hidden one not."""
    rnd = random.Random("yours %r" % (w.seed,))
    led = w.ledger()
    config, roles = w.config()
    areas = core.bereiche_for(led, config)
    dss = {str(b["id"]): data[b["name"]] for b in areas}
    ref = lambda k: w.uid[k] + " | " + w.accounts[k][0]
    by_area = {}
    for k, v in sorted(w.accounts.items()):
        if v[2] not in ("cash", "liabilities"):
            by_area.setdefault(v[1], []).append(k)
    ivs, mine, n = [], {}, 0
    for area, ks in sorted(by_area.items()):
        rnd.shuffle(ks)
        while ks and rnd.random() < 0.7:
            m = rnd.choice([1, 2, 3])
            take, ks = ks[:m], ks[m:]
            n += 1
            iv = {"id": "r%d" % n, "name": "Zusammen %d" % n, "kind": rnd.choice(investments.KINDS + ("unbekannt",)),
                  "area": w.uid[area] if rnd.random() < 0.5 else "", "accounts": [ref(k) for k in take]}
            mine[iv["id"]] = take
            ivs.append(iv)
    extra = {}
    other = [(iv, k) for iv in ivs if iv.get("area") for k, v in sorted(w.accounts.items())
             if v[2] not in ("cash", "liabilities") and w.uid[v[1]] != iv["area"]]
    if other and rnd.random() < 0.6:                      # an account of another area: not counted, named
        iv, k = rnd.choice(other)
        iv["accounts"].append(ref(k))
        extra[iv["id"]] = ("area", k, None)
    again = [(iv, k) for iv in ivs for k in mine[iv["id"]]]
    if again and rnd.random() < 0.6:                      # an account named again: counted where it was named first
        first, k = rnd.choice(again)
        ivs.append({"id": "r-again", "name": "Noch einmal", "area": w.uid[w.accounts[k][1]], "accounts": [ref(k)]})
        extra["r-again"] = ("taken", k, first["name"])
    taken = {k for ks in mine.values() for k in ks}
    stakes = [k for k, v in sorted(w.accounts.items()) if v[2] == "participations" and k not in taken]
    hidden = rnd.sample(stakes, min(len(stakes), rnd.choice([0, 1, 2])))
    cfg = core.merged_config(dict(w.settings(), investments=ivs, investments_hidden=[ref(k) for k in hidden]))
    got = {i["id"]: i for i in investments.build(led, cfg, dss, areas, dict(roles))}
    singles = core.merged_config(dict(w.settings(), investments=[{"id": "s:" + k, "name": k, "accounts": [ref(k)]} for k in sorted(taken)],
                                      investments_hidden=[ref(k) for k in hidden]))
    one = {i["id"]: i for i in investments.build(led, singles, dss, areas, dict(roles))}
    at = "%s: yours %s, hidden %s" % (label, {iv["id"]: iv["accounts"] for iv in ivs}, hidden)
    counted = []
    for iv in ivs:
        i = got["investment:" + iv["id"]]
        msg = "%s, %s" % (at, iv["id"])
        if any(i["lines"][k]["parts"] for k in investments.CASH) or i["value"] or i["unknown"]:
            check_account(case, i, msg)
        else:                                               # nothing booked, nothing worth: nothing gained, nothing lost
            case.assertEqual((i["own"]["total"], i["paid_in"], i["returned"], i["value"], i["result"], i["multiple"]), (0.0, 0.0, 0.0, 0.0, 0.0, None), msg)
        case.assertEqual(i["kind"], iv["kind"] if iv.get("kind") in investments.KINDS else "other", msg)
        if iv["id"] == "r-again":
            why, k, by = extra["r-again"]
            case.assertEqual((i["accounts"], i["skipped"]), ([], [{"name": w.accounts[k][0], "why": "taken", "by": by}]), msg)
            continue
        ks = mine[iv["id"]]
        case.assertEqual(i["accounts"], [w.uid[k] for k in ks], msg)
        case.assertEqual(i["area"], w.uid[w.accounts[ks[0]][1]], msg)
        if iv["id"] in extra:
            why, k, _ = extra[iv["id"]]
            case.assertEqual(i["skipped"], [{"name": w.accounts[k][0], "why": "area"}], msg)
        else:
            case.assertEqual(i["skipped"], [], msg)
        counted += i["accounts"]
        parts = [one["investment:s:" + k] for k in ks]
        for key in investments.CASH:
            case.assertAlmostEqual(i["lines"][key]["total"], sum(x["lines"][key]["total"] for x in parts), 2, "%s %s" % (msg, key))
            for y, a in i["lines"][key]["years"].items():
                case.assertAlmostEqual(a, sum(x["lines"][key]["years"].get(y, 0.0) for x in parts), 2, "%s %s %s" % (msg, key, y))
        case.assertAlmostEqual(i["own"]["total"], sum(x["own"]["total"] for x in parts), 2, msg)
        if all(x["value"] is not None for x in parts):
            case.assertAlmostEqual(i["value"], sum(x["value"] for x in parts), 2, msg)
        else:
            case.assertIsNone(i["value"], msg)
    case.assertEqual(len(counted), len(set(counted)), at)          # each account in one only
    auto = {i["id"] for i in got.values() if i.get("auto")}
    want = {"account:" + w.uid[k] for k, v in w.accounts.items() if v[2] == "participations" and k not in taken and k not in hidden} & {i["id"] for i in alone}
    case.assertEqual(auto, want, at)


def check_categories_once(case, w, data, label):
    """Investments of categories alone (config "investments"), drawn from the world's categories at random -- one named twice,
    one above another's: each payment counts in one only, in the one that names its category most closely, the one named
    again is said as taken -- and none is lost: together, line by line to the cent, what one investment naming them all counts."""
    rnd = random.Random("categories %r" % (w.seed,))
    led = w.ledger()
    config, roles = w.config()
    areas = core.bereiche_for(led, config)
    dss = {str(b["id"]): data[b["name"]] for b in areas}
    seen = {}
    for _, k, _, _, x in w.txs:
        parts = [p for p in str((x or {}).get("cat") or "").split("\\") if p]
        for d in range(1, len(parts) + 1):
            seen.setdefault(w.accounts[k][1], set()).add("\\".join(parts[:d]))
    ivs = []
    for area, cats in sorted(seen.items()):
        cats = sorted(cats)
        for n in range(rnd.choice([1, 2, 3])):
            pick = rnd.sample(cats, min(len(cats), rnd.choice([1, 2])))
            ivs.append({"id": "c-%s-%d" % (area, n), "name": "Kategorien %s %d" % (area, n), "area": w.uid[area], "categories": pick})
    by_area = {}
    for iv in ivs:
        by_area.setdefault(iv["area"], []).append(iv)
    cover = []                                          # per area one naming them all: each chosen one not below another chosen
    for bid, group in by_area.items():
        chosen = sorted({c for iv in group for c in iv["categories"]})
        top = [c for c in chosen if not any(c.startswith(o + "\\") for o in chosen if o != c)]
        cover.append({"id": "all-" + bid, "name": "Alle " + bid, "area": bid, "categories": top})
    got = {i["id"]: i for i in investments.build(led, core.merged_config(dict(w.settings(), investments=ivs)), dss, areas, dict(roles))}
    whole = {i["id"]: i for i in investments.build(led, core.merged_config(dict(w.settings(), investments=cover)), dss, areas, dict(roles))}
    at = "%s: categories %s" % (label, {iv["id"]: iv["categories"] for iv in ivs})
    for bid, group in by_area.items():
        mine = [got["investment:" + iv["id"]] for iv in group]
        for i in mine:
            check_account(case, i, "%s, %s" % (at, i["name"]))
        named = []
        for iv, i in zip(group, mine):                  # a category named before (by another): said as taken, not counted
            want = [c for c in dict.fromkeys(core.norm_cat(c) for c in iv["categories"]) if c.casefold() in named]
            case.assertEqual([x["name"] for x in i["skipped"] if x["why"] == "taken"], want, "%s, %s" % (at, i["name"]))
            named += [c.casefold() for c in i["categories"]]
        for key in investments.CASH:
            names = [p["name"] for i in mine for p in i["lines"][key]["parts"]]
            case.assertEqual(len(names), len(set(names)), "%s: %s counted twice in %s" % (at, key, names))
            case.assertAlmostEqual(sum(i["lines"][key]["total"] for i in mine), whole["investment:all-" + bid]["lines"][key]["total"], 2, "%s %s" % (at, key))


def check_linked_category(case, w, label):
    """A category linked to an investment of one account (config "investments"), drawn from the world at random and counted as
    saving: its payments go into that account by themselves -- the area's every row, recipient and month to the cent as if the
    account had been chosen for the category; linked to an investment of two accounts, as if it were not linked."""
    rnd = random.Random("linked %r" % (w.seed,))
    led = w.ledger()
    settings = w.settings()
    areas = core.bereiche_for(led, core.merged_config(dict(settings)))
    pick = []                                           # (area, category, its assets)
    for a in w.areas:
        cats = sorted({str((x or {}).get("cat") or "") for _, k, _, _, x in w.txs if w.accounts[k][1] == a and w.accounts[k][2] == "cash"} - {""})
        assets = [k for k, v in sorted(w.accounts.items()) if v[1] == a and v[2] in report.ASSET_LIKE]
        if cats and len(assets) > 1:
            pick.append((a, rnd.choice(cats), rnd.sample(assets, 2)))
    if not pick:
        return
    area, cat, (one, two) = rnd.choice(pick)
    b = next(x for x in areas if x["name"] == area)
    ref = lambda k: w.uid[k] + " | " + w.accounts[k][0]

    def flow(accounts=None, chosen=None):
        cfg = core.merged_config(dict(settings, cashflow={"positions": {core.norm_cat(cat): "saving"}, "category_to_account": {cat: chosen} if chosen else {}},
                                      investments=[{"id": "l1", "name": "Verknüpft", "area": w.uid[area], "accounts": accounts, "categories": [cat]}] if accounts else []))
        ds = report.build_dataset(led, cfg, {}, w.today, b, dict(settings["balance"]["roles"]))
        return ds["cashflow"]["sections"], ds["cashflow"]["saving_recipients"], ds["cashflow"].get("checks")
    at = "%s: %s in %s, linked to %s" % (label, cat, area, one)
    case.assertEqual(flow([ref(one)]), flow(chosen=ref(one)), at)
    case.assertEqual(flow([ref(one), ref(two)]), flow(), at)


def section_total(ds, *names):
    return round(sum(v for s in ds["cashflow"]["sections"] if s["name"] in names for z in s["rows"] for v in z["amounts"].values()), 2)


PAYPAL_IBAN = "LU00751"                       # PayPal's own account (made up, short as the IBANs here): what your bank names for money to or from PayPal


def check_paypal_hints(case, w, label):
    """Kategorisieren on this world, the bank's side of money to and from PayPal without its category and naming PayPal's IBAN
    (as banks do -- your PayPal account has none), half of PayPal's side without one too: the bank's side is suggested your
    transfer category as a counter-booking exactly where your PayPal account has the opposite amount within COUNTER_DAYS
    (without a category or as a transfer); on PayPal's side a counter-booking only where an opposite amount is that near, and
    always where the bank's booking naming PayPal is the only one of its amount near it and it the only one on PayPal."""
    led = w.ledger()
    pp = {w.uid[k] for k in w.accounts if k.endswith("|paypal")}
    if not pp:
        return
    banks = {w.uid[k] for k in w.accounts if k.endswith("|bank")}
    rnd = random.Random("paypal %r" % (w.seed,))
    for t in led.txs:
        if t.account_uuid in banks and t.name == "PayPal":
            t.counter_iban, t.category_path, t.category = PAYPAL_IBAN, "", ""
        elif t.account_uuid in pp and rnd.random() < 0.5:
            t.category_path, t.category = "", ""
    h = categorize.Hints(categorize.empty(), led, None, None, None, "Umbuchung", lambda p: p == "Umbuchung")
    near = lambda a, b: abs((a.booking_date - b.booking_date).days) <= categorize.COUNTER_DAYS
    opposite = lambda a, b: a.account_uuid != b.account_uuid and cents(a.amount) == -cents(b.amount) and cents(a.amount) != 0 and near(a, b)
    to_pp = [t for t in led.txs if t.account_uuid in banks and t.counter_iban == PAYPAL_IBAN]
    bank_ids = {t.id for t in to_pp}
    for t in led.txs:
        if t.category_path or not (t.id in bank_ids or t.account_uuid in pp):
            continue
        got = [x for x in h.hints(t) if x[0] == "counter"]
        case.assertTrue(all(x[1] == "Umbuchung" for x in got), label)
        at = "%s: booking %d (%s, %s)" % (label, t.id, t.booking_date, t.amount)
        if t.id in bank_ids:
            want = any(opposite(o, t) and o.account_uuid in pp and o.category_path in ("", "Umbuchung") for o in led.txs)
            case.assertEqual(bool(got), want, at + ": the other side on PayPal")
            continue
        others = [o for o in led.txs if opposite(o, t)]
        if got:
            case.assertTrue(others, at + ": a counter-booking without one")
        mates = [o for o in to_pp if opposite(o, t)]
        if len(mates) == 1 and not [r for r in led.txs if r.account_uuid in pp and r.id != t.id and cents(r.amount) == cents(t.amount)
                                    and near(r, mates[0]) and r.category_path in ("", "Umbuchung")]:
            case.assertTrue(got, at + ": the bank's booking naming PayPal")


class RandomWorlds(unittest.TestCase):
    def check(self, w, data, label):
        self.assertEqual(sorted(data), sorted(w.areas), label)
        for area, ds in data.items():
            at = "%s · %s" % (label, area)
            for m, u in ds["cashflow"]["reconciliation"].items():
                for check, why in (("unexplained", "reasons"), ("diff_cash", "reasons_cash")):
                    reasons = {g[0] for g in u[why]}
                    self.assertTrue(abs(u[check]) < 0.005 or (reasons and reasons <= {"ue_unterwegs"}), "%s %s: %s=%s %s" % (at, m, check, u[check], u[why]))
            self.assertAlmostEqual(section_total(ds, "income", "expenses"), w.income.get(area, 0.0), 2, at + ": income and expenses")
            # every figure of investing and financing has the bookings behind it -- a click shows them (also a repayment row that
            # only stands against interest charged to the loan, no money moved)
            ids = ds["cashflow"].get("cf_ids") or {}
            bare = [(s["name"], z["row"], m) for s in ds["cashflow"]["sections"] if s["name"] in ("investing", "financing") for z in s["rows"]
                    for m, v in z["amounts"].items() if abs(v) >= 0.005 and not ((ids.get(s["name"] + "\u001f" + z["row"]) or {}).get(m) and (z.get("n") or {}).get(m))]
            self.assertEqual(bare, [], at + ": a figure without its bookings")
            unclear = {z["row"]: {m: v for m, v in z["amounts"].items() if v} for s in ds["cashflow"]["sections"] if s["name"] == "unclear"
                       for z in s["rows"] if any(z["amounts"].values())}
            self.assertEqual(unclear, {}, at + ": unclear")
            vals = {z["row"]: sum(z["amounts"].values()) for s in ds["cashflow"]["sections"] if s["name"] == "valuation" for z in s["rows"]
                    if abs(sum(z["amounts"].values())) >= 0.005}
            self.assertAlmostEqual(round(sum(vals.values()), 2), w.value.get(area, 0.0), 2, "%s: changes in value %s" % (at, vals))
            self.check_balances(w, area, ds, at)
            nw = ds["balance"]["net_worth"]
            booked = round(sum(e[3] for e in w.txs if w.accounts[e[1]][1] == area), 2)
            self.assertAlmostEqual(nw[max(nw)], booked, 2, at + ": net worth")

    def check_balances(self, w, area, ds, at):
        """Every account's balance at the end of every month is what was booked by then -- above zero, below it, on it --, the
        net worth their sum and the money in transit (out by then and not in yet, or in and not out yet), the money in the bank
        that of the cash accounts, and what is owed the sum of those below zero (the partners' capital accounts and
        participations are no debts)."""
        booked, months = {}, ds["months"]
        for _, k, d, x, _ in w.txs:
            if w.accounts[k][1] == area:
                booked.setdefault(k, []).append((d.strftime("%Y-%m"), cents(x)))
        rows = {r["id"]: r["amounts"] for r in ds["balance"]["rows"] if not r.get("group")}
        ratio = ds["balance"]["equity_ratio"]["months"]
        row = next((r for r in ds["balance"]["rows"] if r.get("transit")), {})
        transit, transfers = row.get("amounts") or {}, row.get("transfers") or []
        money = next(r["amounts"] for r in ds["balance"]["rows"] if r["id"] == "pos:cash")
        for m in months:
            now = {k: sum(x for mk, x in booked.get(k, []) if mk <= m) for k, v in w.accounts.items() if v[1] == area}
            for k, x in now.items():
                self.assertEqual(cents((rows.get(w.uid[k]) or {}).get(m) or 0.0), x, "%s: %s at the end of %s" % (at, w.accounts[k][0], m))
            under_way = sum(cents(t["amount"]) * ((t["out_date"][:7] <= m) - (t["in_date"][:7] <= m)) for t in transfers)
            self.assertEqual(cents(transit.get(m) or 0.0), under_way, "%s: in transit at the end of %s: %s" % (at, m, transfers))
            self.assertEqual(cents(ds["balance"]["net_worth"][m]), sum(now.values()) + under_way, "%s: net worth at the end of %s" % (at, m))
            cash = sum(x for k, x in now.items() if w.accounts[k][2] == "cash") + under_way
            self.assertEqual(cents(money[m]), cash, "%s: money in the bank at the end of %s" % (at, m))
            owed = sum(-x for k, x in now.items() if x < 0 and "|stake:" not in k and "|kap:" not in k)
            self.assertEqual(cents(ratio[m]["own"]), owed, "%s: owed at the end of %s: %s" % (at, m, ratio[m]["accounts"]))

    def test_found_worlds(self):
        """What random worlds found (3.16.58), each built by hand: bookings that two payments could claim, or that a payment of
        the same amount nearby took first."""
        d = date(2026, 3, 28)
        # two transfers of 1500 from the partner on one day, one of them a loan booked on both sides (seed 144)
        w = World(0, ["Privat", "Partnerin"])
        for key, purpose in (("bank", ""), ("bank", "Darlehen")):
            w.add("Partnerin", key, d, -1500.0, iban=w.iban("Privat"), purpose=purpose)
            w.add("Privat", key, d + timedelta(2), 1500.0, iban=w.iban("Partnerin"), purpose=purpose)
        w.account("Partnerin", "dar:Privat", "Darlehen an Privat", "receivables"); w.account("Privat", "dar:Partnerin", "Darlehen von Partnerin", "liabilities")
        w.add("Partnerin", "dar:Privat", d, 1500.0, purpose="Darlehen Privat"); w.add("Privat", "dar:Partnerin", d + timedelta(2), -1500.0, purpose="Darlehen Partnerin")
        self.check(w, w.datasets(), "two transfers, one a loan")
        # into a company on one day: 250 as a contribution (capital account) and 250 as a loan (seed 375)
        w = World(0, ["Privat"], ["Beta GbR"], {"Beta GbR": {"Privat": 0.5}})
        w.account("Beta GbR", "dar:Privat", "Darlehen von Privat", "liabilities"); w.account("Privat", "dar:Beta GbR", "Darlehen an Beta GbR", "receivables")
        for other, purpose in (("kap:Privat", "Einlage"), ("dar:Privat", "Darlehen")):
            w.add("Privat", "bank", d, -250.0, iban=w.iban("Beta GbR"), purpose=purpose)
            w.add("Privat", "stake:Beta GbR" if other.startswith("kap") else "dar:Beta GbR", d, 250.0, purpose=purpose + " Beta GbR")
            w.add("Beta GbR", "bank", d, 250.0, iban=w.iban("Privat"), purpose=purpose)
            w.add("Beta GbR", other, d, -250.0, purpose=purpose)
        self.check(w, w.datasets(), "contribution and loan alike")
        # two repayments of 125 on one day, each booked on the loan on both sides (seed 396)
        w = World(0, ["Privat"], ["Gamma KG"], {"Gamma KG": {"Privat": 0.749}})
        w.account("Privat", "dar:Gamma KG", "Darlehen von Gamma KG", "liabilities"); w.account("Gamma KG", "dar:Privat", "Darlehen an Privat", "receivables")
        for _ in range(2):
            w.add("Privat", "bank", TODAY, -125.0, iban=w.iban("Gamma KG"), purpose="Darlehen"); w.add("Privat", "dar:Gamma KG", TODAY, 125.0, purpose="Darlehen Gamma KG")
            w.add("Gamma KG", "bank", TODAY, 125.0, iban=w.iban("Privat"), purpose="Darlehen"); w.add("Gamma KG", "dar:Privat", TODAY, -125.0, purpose="Darlehen Privat")
        self.check(w, w.datasets(), "two repayments alike")
        # borrowed 250 from a friend (booked three days later) next to a loan of 250 from the partner, booked on "Darlehen von
        # Partnerin" the same day: the friend's payment must not take the partner's loan booking (seed 1006)
        w = World(0, ["Privat", "Partnerin"])
        w.account("Privat", "dar:Partnerin", "Darlehen von Partnerin", "liabilities"); w.account("Partnerin", "dar:Privat", "Darlehen an Privat", "receivables")
        w.add("Privat", "bank", date(2026, 3, 30), 250.0, name="Freund"); w.add("Privat", "kredit", date(2026, 4, 2), -250.0, name="Freund")
        w.add("Privat", "bank", date(2026, 3, 31), 250.0, iban=w.iban("Partnerin"), purpose="Darlehen")
        w.add("Privat", "dar:Partnerin", date(2026, 3, 31), -250.0, purpose="Darlehen Partnerin")
        w.add("Partnerin", "bank", date(2026, 3, 31), -250.0, iban=w.iban("Privat"), purpose="Darlehen")
        w.add("Partnerin", "dar:Privat", date(2026, 3, 31), 250.0, purpose="Darlehen Privat")
        data = w.datasets()
        self.check(w, data, "friend and partner")
        rows = {z["row"]: round(sum(z["amounts"].values()), 2) for s in data["Privat"]["cashflow"]["sections"] for z in s["rows"] if any(z["amounts"].values())}
        self.assertEqual(rows, {"Darlehen von Freund / Aufnahme": 250.0, "Einlage/Entnahme Partnerin / Darlehen von Partnerin / Aufnahme": 250.0})

    def test_booking_kept_for_a_payment_to_another_area(self):
        """A booking by hand in an account of another area waits for the payment to that area -- but only where that payment is
        as close as any other of the amount, the area's name stands as a word, and the payment pays for nothing (3.16.58)."""
        d = date(2026, 3, 10)
        rows = lambda data, area: {z["row"]: round(sum(z["amounts"].values()), 2) for s in data[area]["cashflow"]["sections"]
                                   for z in s["rows"] if any(z["amounts"].values())}
        # the friend's payment and the partner's loan booking both with the category "Umbuchung": the same as without
        w = World(0, ["Privat", "Partnerin"])
        w.account("Privat", "dar:Partnerin", "Darlehen von Partnerin", "liabilities")
        w.add("Privat", "bank", date(2026, 3, 30), 250.0, name="Freund", cat="Umbuchung"); w.add("Privat", "kredit", date(2026, 4, 2), -250.0, name="Freund")
        w.add("Privat", "bank", date(2026, 3, 31), 250.0, iban=w.iban("Partnerin"), purpose="Darlehen")
        w.add("Privat", "dar:Partnerin", date(2026, 3, 31), -250.0, purpose="Darlehen Partnerin", cat="Umbuchung")
        w.add("Partnerin", "bank", date(2026, 3, 31), -250.0, iban=w.iban("Privat"), purpose="Darlehen")
        self.assertEqual(rows(w.datasets(), "Privat"), {"Darlehen von Freund / Aufnahme": 250.0, "Einlage/Entnahme Partnerin / Darlehen von Partnerin / Aufnahme": 250.0})
        # "Privat" in "Privatdarlehen Meier" is no name of the area: Meier's loan stays Meier's, the contribution a contribution
        w = World(0, ["Privat"], ["Beta GbR"], {"Beta GbR": {"Privat": 0.5}})
        w.account("Beta GbR", "pd", "Privatdarlehen Meier", "liabilities")
        w.add("Beta GbR", "bank", d, 5000.0, iban="DE99", name="Meier"); w.add("Beta GbR", "pd", d, -5000.0, purpose="Darlehen Meier")
        w.add("Privat", "bank", d + timedelta(2), -5000.0, iban=w.iban("Beta GbR"), purpose="Einlage", to="Beta GbR")
        w.add("Beta GbR", "bank", d + timedelta(2), 5000.0, iban=w.iban("Privat"), purpose="Einlage")
        self.assertEqual(rows(w.datasets(), "Beta GbR"), {"Privatdarlehen Meier / Aufnahme": 5000.0, "Einlagen/Entnahmen Gesellschafter": 5000.0})
        # lent to the partner by PayPal on the day, booked on "Darlehen an Partnerin"; household money to her two days later:
        # the nearer payment keeps the booking
        w = World(0, ["Privat", "Partnerin"])
        w.account("Privat", "dar:Partnerin", "Darlehen an Partnerin", "receivables")
        w.add("Privat", "bank", d, 3000.0, cat="Gehalt", counts=True)
        w.add("Privat", "bank", d, -500.0, iban="DE98", name="PayPal"); w.add("Privat", "dar:Partnerin", d, 500.0, purpose="Darlehen")
        w.add("Privat", "bank", d + timedelta(2), -500.0, iban=w.iban("Partnerin"), purpose="Haushalt")
        w.add("Partnerin", "bank", d + timedelta(2), 500.0, iban=w.iban("Privat"), purpose="Haushalt")
        data = w.datasets(); self.check(w, data, "PayPal and household money")
        self.assertEqual(rows(data, "Privat")["Darlehen an Partnerin / Rückzahlung"], -500.0)
        # borrowed from the partner by PayPal, booked on "Darlehen von Partnerin"; her rent share two days later (category Miete)
        # pays for something: it claims no booking, the loan stays the loan
        w = World(0, ["Privat", "Partnerin"])
        w.account("Privat", "dar:Partnerin", "Darlehen von Partnerin", "liabilities")
        w.add("Privat", "bank", d, 800.0, iban="DE98", name="PayPal"); w.add("Privat", "dar:Partnerin", d, -800.0, purpose="Darlehen")
        w.add("Privat", "bank", d + timedelta(2), 800.0, iban=w.iban("Partnerin"), cat="Miete", purpose="Miete")
        w.add("Partnerin", "bank", d + timedelta(2), -800.0, iban=w.iban("Privat"), cat="Miete", purpose="Miete")
        self.assertEqual(rows(w.datasets(), "Privat"), {"Vermietung": 800.0, "Darlehen von Partnerin / Aufnahme": 800.0})
        # a loan from the partner booked on the day she paid (it came two days later) next to a top-up from PayPal on that day:
        # the top-up pairs with PayPal's own "transfer" (three days later), not with the loan booking (seed 2831)
        w = World(0, ["Privat", "Partnerin"])
        w.account("Privat", "paypal", "PayPal Privat", "cash"); w.account("Privat", "dar:Partnerin", "Darlehen von Partnerin", "liabilities")
        w.add("Privat", "dar:Partnerin", d, -250.0, purpose="Darlehen Partnerin")
        w.add("Privat", "bank", d, 250.0, cat="Umbuchung", name="PayPal"); w.add("Privat", "paypal", d + timedelta(3), -250.0, cat="Umbuchung", name="PayPal")
        w.add("Privat", "bank", d + timedelta(2), 250.0, iban=w.iban("Partnerin"), purpose="Darlehen")
        w.add("Partnerin", "bank", d, -250.0, iban=w.iban("Privat"), purpose="Darlehen")
        data = w.datasets(); self.check(w, data, "PayPal and a loan from the partner")
        self.assertEqual(rows(data, "Privat"), {"Einlage/Entnahme Partnerin / Darlehen von Partnerin / Aufnahme": 250.0})
        # borrowed from the partner, booked on "Darlehen von Partnerin" two days before her payment came; a friend's loan of the
        # same amount the day before, booked on "Darlehen von Freund" the next day: the friend's payment, nearer, is no rival --
        # its own booking names him (up to 3.17.77 it took the partner's booking, the friend's stayed a change in value)
        w = World(0, ["Privat", "Partnerin"])
        w.account("Privat", "dar:Partnerin", "Darlehen von Partnerin", "liabilities"); w.account("Partnerin", "dar:Privat", "Darlehen an Privat", "receivables")
        w.add("Privat", "dar:Partnerin", d, -999.99, purpose="Darlehen Partnerin")
        w.add("Privat", "bank", d + timedelta(2), 999.99, iban=w.iban("Partnerin"), purpose="Darlehen")
        w.add("Partnerin", "bank", d, -999.99, iban=w.iban("Privat"), purpose="Darlehen"); w.add("Partnerin", "dar:Privat", d, 999.99, purpose="Darlehen Privat")
        w.add("Privat", "bank", d - timedelta(1), 999.99, name="Freund"); w.add("Privat", "kredit", d, -999.99, name="Freund")
        self.check(w, w.datasets(), "a loan from the partner beside a friend's of one amount")
        # a contribution to the company, booked on the participation the next day, beside a top-up to PayPal on the day (PayPal
        # books it a week later) and an insurance of the same amount: the insurance pays for something and pairs with nothing --
        # it must not let the top-up take the participation's booking (up to 3.17.24 it did: the top-up "without partner")
        w = World(0, ["Privat"], ["Gamma KG", "Alpha GmbH"], {"Gamma KG": {"Privat": 0.3333}, "Alpha GmbH": {"Gamma KG": 0.749}})
        w.account("Gamma KG", "paypal", "PayPal Gamma KG", "cash")
        w.add("Gamma KG", "bank", d, -1500.0, iban=w.iban("Alpha GmbH"), purpose="Einlage Alpha GmbH")
        w.add("Gamma KG", "stake:Alpha GmbH", d + timedelta(1), 1500.0, purpose="Einlage Alpha GmbH")
        w.add("Alpha GmbH", "kap:Gamma KG", d, -1500.0, purpose="Einlage"); w.add("Alpha GmbH", "bank", d + timedelta(2), 1500.0, iban=w.iban("Gamma KG"), purpose="Einlage")
        w.add("Gamma KG", "bank", d, -1500.0, cat="Umbuchung", name="PayPal"); w.add("Gamma KG", "paypal", d + timedelta(7), 1500.0, cat="Umbuchung", name="PayPal")
        w.add("Gamma KG", "bank", d + timedelta(1), -1500.0, cat="Versicherungen", counts=True)
        data = w.datasets(); self.check(w, data, "a contribution, a top-up and an insurance of one amount")
        self.assertEqual(rows(data, "Gamma KG"), {"Versicherungen": -1500.0, "Einlage/Entnahme Alpha GmbH / Beteiligung Alpha GmbH": -1500.0})
        # of two payments into the company a few days apart, the nearer one takes the booking on the capital account -- day by
        # day, not in steps of three (seed 70)
        w = World(0, ["Privat"], ["Delta GmbH"], {"Delta GmbH": {"Privat": 1.0}})
        w.account("Delta GmbH", "dar:Privat", "Darlehen von Privat", "liabilities")
        w.add("Delta GmbH", "bank", d, 12.5, iban=w.iban("Privat"), purpose="Einlage")
        w.add("Delta GmbH", "dar:Privat", d + timedelta(3), -12.5, purpose="Darlehen Privat")
        w.add("Delta GmbH", "bank", d + timedelta(4), 12.5, iban=w.iban("Privat"), purpose="Darlehen")
        data = w.datasets(); self.check(w, data, "the nearer payment")
        self.assertEqual(rows(data, "Delta GmbH"), {"Einlagen/Entnahmen Gesellschafter": 12.5, "Einlage/Entnahme Privat / Darlehen von Privat": 12.5})
        # borrowed 12.50 from a friend (booked three days later) between two top-ups from PayPal of 12.50 on New Year's Day that
        # PayPal books five and seven days later: three pairs, nothing left over (of two choices worth the same, more pairs)
        w = World(0, ["Privat"]); w.account("Privat", "paypal", "PayPal Privat", "cash")
        w.add("Privat", "bank", date(2025, 12, 29), 12.5, name="Freund"); w.add("Privat", "kredit", date(2026, 1, 1), -12.5, name="Freund")
        for later in (7, 5):
            w.add("Privat", "bank", date(2026, 1, 1), 12.5, cat="Umbuchung", name="PayPal")
            w.add("Privat", "paypal", date(2026, 1, 1) + timedelta(later), -12.5, cat="Umbuchung", name="PayPal")
        self.check(w, w.datasets(), "friend between two top-ups")
        self.assertEqual(rows(data, "Delta GmbH"), {"Einlagen/Entnahmen Gesellschafter": 12.5, "Einlage/Entnahme Privat / Darlehen von Privat": 12.5})
        # 250 from the partner by transfer and 250 in cash on one day, both booked by hand on "Darlehen von Partnerin": one booking
        # is kept for her transfer, the other pairs with the cash by amount -- two loans taken up (3.16.58 to 3.16.99 kept both:
        # the cash became income "without category", the second booking a change in value)
        for cat in ("", "Umbuchung"):
            w = World(0, ["Privat", "Partnerin"])
            w.account("Privat", "dar:Partnerin", "Darlehen von Partnerin", "liabilities")
            w.add("Privat", "bank", d, 250.0, iban=w.iban("Partnerin"), purpose="Darlehen", cat=cat)
            w.add("Partnerin", "bank", d, -250.0, iban=w.iban("Privat"), purpose="Darlehen")
            w.add("Privat", "bank", d, 250.0, name="Bareinzahlung", cat=cat)
            w.add("Privat", "dar:Partnerin", d, -250.0, purpose="Darlehen Partnerin"); w.add("Privat", "dar:Partnerin", d, -250.0, purpose="Darlehen Partnerin bar")
            data = w.datasets(); self.check(w, data, "transfer and cash on one day (%s)" % (cat or "no category"))
            self.assertEqual(rows(data, "Privat"), {"Darlehen von Partnerin / Aufnahme": 250.0, "Einlage/Entnahme Partnerin / Darlehen von Partnerin / Aufnahme": 250.0}, cat)
        # ... and only one payment, from her, beside two bookings on one day: one of them is hers, the other stays what it is
        # (a change in value of that account -- nothing to pair it with)
        w = World(0, ["Privat", "Partnerin"])
        w.account("Privat", "dar:Partnerin", "Darlehen von Partnerin", "liabilities")
        w.add("Privat", "bank", d, 250.0, iban=w.iban("Partnerin"), purpose="Darlehen"); w.add("Partnerin", "bank", d, -250.0, iban=w.iban("Privat"), purpose="Darlehen")
        w.add("Privat", "dar:Partnerin", d, -250.0, purpose="Darlehen Partnerin"); w.add("Privat", "dar:Partnerin", d, -250.0, purpose="Darlehen Partnerin")
        self.assertEqual(rows(w.datasets(), "Privat"), {"Einlage/Entnahme Partnerin / Darlehen von Partnerin / Aufnahme": 250.0, "Darlehen von Partnerin": -250.0})
        # a contribution to the GbR two days before a friend's loan of the same amount; the participation booked on the friend's
        # day, the loan to the friend three days later: the participation's booking is the contribution's, the friend's the
        # loan's -- not the nearer payment's alone (up to 3.17.78 the friend's payment took the participation's booking, the loan
        # to the friend became a change in value; a night's random case)
        for cat in ("", "Umbuchung"):
            w = World(0, ["Privat"], ["Beta GbR"], {"Beta GbR": {"Privat": 0.5}})
            w.add("Privat", "bank", d, -4000.0, iban=w.iban("Beta GbR"), purpose="Einlage Beta GbR", cat=cat)
            w.add("Privat", "stake:Beta GbR", d + timedelta(2), 4000.0, purpose="Einlage Beta GbR")
            w.add("Beta GbR", "bank", d, 4000.0, iban=w.iban("Privat"), purpose="Einlage")
            w.add("Privat", "bank", d + timedelta(2), -4000.0, name="Freund"); w.add("Privat", "ford", d + timedelta(5), 4000.0, name="Freund")
            data = w.datasets(); self.check(w, data, "a contribution and a friend's loan of one amount (%s)" % (cat or "no category"))
            self.assertEqual(rows(data, "Privat"), {"Einlage/Entnahme Beta GbR / Beteiligung Beta GbR": -4000.0, "Darlehen an Freund / Rückzahlung": -4000.0}, cat)
        # ... without the loan booked to the friend, the friend's payment is nearer: it keeps the participation's booking, the
        # contribution stays a plain contribution (as before)
        w = World(0, ["Privat"], ["Beta GbR"], {"Beta GbR": {"Privat": 0.5}})
        w.add("Privat", "bank", d, -4000.0, iban=w.iban("Beta GbR"), purpose="Einlage Beta GbR", to="Beta GbR")
        w.add("Privat", "stake:Beta GbR", d + timedelta(2), 4000.0, purpose="Einlage Beta GbR")
        w.add("Beta GbR", "bank", d, 4000.0, iban=w.iban("Privat"), purpose="Einlage")
        w.add("Privat", "bank", d + timedelta(2), -4000.0, name="Freund")
        self.assertEqual(rows(w.datasets(), "Privat")["Beteiligung Beta GbR"], -4000.0)
        # a booking a payment claims is never paired otherwise -- also not as booked back on its own account: a contribution and
        # a withdrawal of one amount a month apart, both booked on the participation under "Umbuchung" (3.17.80)
        for cat in ("", "Umbuchung"):
            w = World(0, ["Privat"], ["Beta GbR"], {"Beta GbR": {"Privat": 0.5}})
            e = date(2026, 2, 27)
            w.add("Privat", "bank", e, -4000.0, iban=w.iban("Beta GbR"), purpose="Einlage Beta GbR")
            w.add("Privat", "stake:Beta GbR", e + timedelta(3), 4000.0, purpose="Einlage Beta GbR", cat=cat)
            w.add("Beta GbR", "bank", e, 4000.0, iban=w.iban("Privat"), purpose="Einlage")
            w.add("Privat", "bank", e + timedelta(29), 4000.0, iban=w.iban("Beta GbR"), purpose="Entnahme Beta GbR")
            w.add("Privat", "stake:Beta GbR", e + timedelta(29), -4000.0, purpose="Entnahme Beta GbR", cat=cat)
            w.add("Beta GbR", "bank", e + timedelta(29), -4000.0, iban=w.iban("Privat"), purpose="Entnahme")
            data = w.datasets(); self.check(w, data, "a contribution and a withdrawal a month apart (%s)" % (cat or "no category"))
            months = {z["row"]: {m: v for m, v in z["amounts"].items() if v} for s in data["Privat"]["cashflow"]["sections"] for z in s["rows"] if any(z["amounts"].values())}
            self.assertEqual(months, {"Einlage/Entnahme Beta GbR / Beteiligung Beta GbR": {"2026-02": -4000.0, "2026-03": 4000.0}}, cat)
        # a payment without an IBAN under "Umbuchung" a day before the partner's, her loan booked under "Umbuchung" on her day:
        # the booking is hers -- the nearer payment takes it, whatever both bookings say (3.17.80)
        for friend in (date(2026, 3, 30), date(2026, 3, 29)):
            w = World(0, ["Privat", "Partnerin"])
            w.account("Privat", "dar:Partnerin", "Darlehen von Partnerin", "liabilities")
            w.add("Privat", "bank", friend, 250.0, name="Freund", cat="Umbuchung")
            w.add("Privat", "bank", date(2026, 3, 31), 250.0, iban=w.iban("Partnerin"), purpose="Darlehen")
            w.add("Privat", "dar:Partnerin", date(2026, 3, 31), -250.0, purpose="Darlehen Partnerin", cat="Umbuchung")
            w.add("Partnerin", "bank", date(2026, 3, 31), -250.0, iban=w.iban("Privat"), purpose="Darlehen")
            self.assertEqual(rows(w.datasets(), "Privat"), {"Einlage/Entnahme Partnerin / Darlehen von Partnerin / Aufnahme": 250.0,
                                                           "Umbuchung ohne erkannten Partner": 250.0}, friend)

    def test_accounts_around_zero_and_very_many_areas(self):
        """On every run: a current account and a bank account that run above and below zero and rest there to the cent, a clearing
        account that is a receivable one month and a debt the next (kept as either), 32 areas."""
        def runs(w, start):
            return any(x.startswith(start + " runs 2") and x.count(",") > 3 and " -" in x for l in w.notes.values() for x in l)
        for seed, what in ((1, "kk"), (21, "bank"), (6, "vk (receivables)"), (51, "vk (liabilities)"), (75, "areas")):
            with self.subTest(seed=seed):
                w = World(seed)
                self.assertTrue(len(w.areas) > 30 if what == "areas" else runs(w, what), "seed %d no longer has it: another seed, or a world built by hand" % seed)
                self.check(w, w.datasets(), "seed %d" % seed)

    def test_random_worlds(self):
        for seed in F.fuzz_seeds("Welten"):
            with self.subTest(seed=seed), F.case(seed):
                w = World(seed)
                bank_loan(w, seed)
                data, inv = w.datasets(True)
                self.check(w, data, "seed %d (%s)" % (seed, w.describe()))
                check_paypal_hints(self, w, "seed %d" % seed)
                # every participation of the world has its account, and each holds: its payments are the rows of its
                # account in its area's cash flow, its worth what its account says (investments.py)
                for i in inv:
                    at = "seed %d (%s): %s" % (seed, w.describe(), i["name"])
                    check_account(self, i, at)
                    ds = next(d for d in data.values() if str(d["area"]["id"]) == i["area"])
                    into = sum(sum(z["amounts"].values()) for sec in ds["cashflow"]["sections"] if sec["name"] == "investing" for z in sec["rows"]
                               if z.get("account") == i["account"])
                    own = sum(x["total"] for k in ("price", "purchase_costs", "proceeds") for x in i["lines"][k]["parts"] if not x.get("direct"))
                    self.assertAlmostEqual(own, into, 2, at)
                    worth = next(r["amounts"][max(r["amounts"])] for r in ds["balance"]["rows"] if r["id"] == i["account"])
                    self.assertAlmostEqual(i["value"], worth, 2, at)
                check_your_investments(self, w, data, inv, "seed %d (%s)" % (seed, w.describe()))
                check_categories_once(self, w, data, "seed %d (%s)" % (seed, w.describe()))
                check_linked_category(self, w, "seed %d (%s)" % (seed, w.describe()))


# ---------------------------------------------------------------------------------------------------------------------------
# Single special cases, each in every situation: on every kind of day (the middle of a month, over a month end, over the year
# end, the first day read, today, the end of February) and between every kind of two areas (two private ones, you and the
# company whose participation Kontor keeps, you and a company you hold a stake in, a company and the company it owns) -- on
# every run, not left to chance. Each adds its bookings to a world and what they must show (as the random worlds).
# ---------------------------------------------------------------------------------------------------------------------------
DAYS = {"Monatsmitte": (date(2026, 3, 11), 0), "Monatsende": (date(2026, 3, 31), 2), "Jahresende": (date(2025, 12, 31), 2),
        "erster Tag": (START, 1), "heute": (TODAY, 0), "Ende Februar": (date(2026, 2, 28), 2)}
PAIRS = {"privat-privat": ("Privat", "Partnerin"), "an die Firma (Beteiligung geführt)": ("Partnerin", "Alpha GmbH"),
         "an die Firma (Anteil)": ("Privat", "Alpha GmbH"), "Firma an Tochter": ("Alpha GmbH", "Beta GbR")}


def edge_world():
    return World(0, ["Privat", "Partnerin"], ["Alpha GmbH", "Beta GbR"],
                 {"Alpha GmbH": {"Privat": 0.005, "Partnerin": 0.995}, "Beta GbR": {"Alpha GmbH": 1.0}})


def transfer(w, a, b, d, lag, x, **extra):
    w.add(a, "bank", d, -x, iban=w.iban(b), to=b, **extra)
    w.add(b, "bank", min(d + timedelta(lag), TODAY), x, iban=w.iban(a), to=a, **extra)


def bank_loan(w, seed):
    """A bank loan whose rate the bank credits to it and charges its interest on at a month's end, the account debited days later
    (over the month end: money in transit) -- from the seed, not the world's chance (the worlds found stay as they were). In
    its first month the interest stands against a repayment row with no money moved: that figure too has its booking behind
    it (check). Only rates already debited: one credited and not yet debited would be a change in value of the loan."""
    p = w.privates[0]
    w.account(p, "bankdarl", "Baudarlehen", "liabilities", bank=True)
    rate = round(400 + seed % 2600 + (seed % 97) / 100, 2)
    y, m = START.year, START.month + seed % 7
    for n in range(1 + seed % 4):
        y2, m2 = y + (m + n - 1) // 12, (m + n - 1) % 12 + 1
        end = date(y2 + m2 // 12, m2 % 12 + 1, 1) - timedelta(1)
        debit = end + timedelta(1 + seed % 3)
        if debit > w.today:
            break
        w.add(p, "bankdarl", end, rate, iban=w.iban(p), purpose="Darlehen Tilgung")
        w.add(p, "bankdarl", end, -round(rate * (0.2 + (seed % 50) / 100) - n * 2.5, 2), purpose="Sollzinsen")
        w.add(p, "bank", debit, -rate, iban=w.iban(p, "bankdarl"), purpose="Darlehen Tilgung")


def loan(w, a, b, d, lag, x):
    w.account(a, "dar:" + b, "Darlehen an " + b, "receivables"); w.account(b, "dar:" + a, "Darlehen von " + a, "liabilities")
    later = min(d + timedelta(lag), TODAY)
    w.add(a, "bank", d, -x, iban=w.iban(b), purpose="Darlehen"); w.add(a, "dar:" + b, d, x, purpose="Darlehen " + b)
    w.add(b, "bank", later, x, iban=w.iban(a), purpose="Darlehen"); w.add(b, "dar:" + a, later, -x, purpose="Darlehen " + a)


def loan_and_cash(w, a, b, d, lag, x):
    """Lent by transfer and the same amount again in cash on the day it arrived -- both booked by hand on the loan: two loans
    taken up, not income "without category" and a change in value (3.16.58 kept both bookings for the one transfer)."""
    loan(w, a, b, d, lag, x)
    later = min(d + timedelta(lag), TODAY)
    w.add(b, "bank", later, x, name="Bareinzahlung"); w.add(b, "dar:" + a, later, -x, purpose="Darlehen " + a + " bar")


EDGES = {
    "ein Cent": lambda w, a, b, d, lag: transfer(w, a, b, d, lag, 0.01),
    "fast 100 Mio.": lambda w, a, b, d, lag: transfer(w, a, b, d, lag, 99999999.99, cat="Umbuchung"),
    "fünf Tage unterwegs": lambda w, a, b, d, lag: transfer(w, a, b, d, 5, 250.0),
    "zweimal gleich am selben Tag": lambda w, a, b, d, lag: [transfer(w, a, b, d, lag, 1500.0) for _ in range(2)],
    "hin und zurück am selben Tag": lambda w, a, b, d, lag: [transfer(w, a, b, d, 0, 400.0), transfer(w, b, a, d, 0, 400.0)],
    "Darlehen, am selben Tag zurück": lambda w, a, b, d, lag: [loan(w, a, b, d, lag, 3000.0), loan(w, b, a, d, lag, 3000.0)],
    "Darlehen über einen Cent": lambda w, a, b, d, lag: loan(w, a, b, d, lag, 0.01),
    "Darlehen überwiesen und bar am selben Tag": lambda w, a, b, d, lag: loan_and_cash(w, a, b, d, lag, 250.0),
    "Darlehen überwiesen und bar, beides Umbuchung": lambda w, a, b, d, lag: [
        loan(w, a, b, d, 0, 250.0), w.add(b, "bank", d, 250.0, name="Bareinzahlung", cat="Umbuchung"), w.add(b, "dar:" + a, d, -250.0, purpose="Darlehen " + a + " bar")],
}


def contribution(w, a, b, d, lag, x):
    """Into a company, booked on your stake and its capital account (only where a owns b)."""
    later = min(d + timedelta(lag), TODAY)
    w.add(a, "bank", d, -x, iban=w.iban(b), purpose="Einlage " + b); w.add(a, "stake:" + b, d, x, purpose="Einlage " + b)
    w.add(b, "bank", later, x, iban=w.iban(a), purpose="Einlage"); w.add(b, "kap:" + a, later, -x, purpose="Einlage")


OWN_EDGES = {          # within one area (the first of the pair)
    "Einnahme ein Cent": lambda w, a, d: w.add(a, "bank", d, 0.01, cat=w.cat_in(a), counts=True),
    "Ausgabe fast 100 Mio.": lambda w, a, d: w.add(a, "bank", d, -99999999.99, cat="Lebensmittel", counts=True),
    "Buchung über 0,00": lambda w, a, d: w.add(a, "bank", d, 0.0, cat=w.cat_in(a)),
    "Freund, drei Tage später gebucht": lambda w, a, d: [w.add("Privat", "bank", d, -250.0, name="Freund"),
                                                          w.add("Privat", "ford", min(d + timedelta(3), TODAY), 250.0, name="Freund")],
    "Zinsen ein Cent": lambda w, a, d: w.add("Privat", "kredit", d, -0.01, purpose="Zinsen"),
    "Beteiligung wird negativ": lambda w, a, d: w.add("Partnerin", "stake:Alpha GmbH", d, -5000.0,
                                                      purpose="Wertanpassung · #kontor-wert-%s-1" % d.strftime("%Y%m%d"), value=True),
}

class EdgeCases(unittest.TestCase):
    """Each special case of the list above in each situation (about 260 small worlds, a second): checked as the random worlds."""
    check, check_balances = RandomWorlds.check, RandomWorlds.check_balances

    def test_each_special_case_everywhere(self):
        for dname, (d, lag) in DAYS.items():
            for pname, (a, b) in PAIRS.items():
                cases = dict(EDGES, **({"Einlage auf Beteiligung und Kapitalkonto": lambda w, a, b, d, lag: contribution(w, a, b, d, lag, 777.77)}
                                       if b in COMPANY and a in edge_world().owners[b] else {}))
                for ename, fn in cases.items():
                    with self.subTest(case=ename, day=dname, between=pname):
                        w = edge_world(); fn(w, a, b, d, lag)
                        self.check(w, w.datasets(), "%s · %s · %s" % (ename, dname, pname))
            for ename, fn in OWN_EDGES.items():
                for area in ("Privat", "Alpha GmbH"):
                    with self.subTest(case=ename, day=dname, area=area):
                        w = edge_world(); fn(w, area, d)
                        self.check(w, w.datasets(), "%s · %s · %s" % (ename, dname, area))


if __name__ == "__main__":
    unittest.main()
