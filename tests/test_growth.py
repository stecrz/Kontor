"""How the work grows with the data: twice as many bookings may take a good twice as many steps, never four times as many (ROADMAP,
"4. Gesellschaften": fast with hundreds of thousands of bookings). Steps are counted, not timed -- the same number on any
machine and under any load: Python's own (each function begun, each turn of a loop, each call; sys.monitoring) and, for what
C does in one call (sorted, sum, set, dict …), as many as the call was given. What is measured in seconds, on a world of
100,000 bookings and with the pages: .claude/tools/tempo.py.

Three worlds each time, every one with twice the bookings of the one before (tests/large_world.py, small): as many days, or as
many bookings a day. What the second doubling adds is held against what the first one added -- the fixed part of the work (the
accounts, the properties, the page) cannot hide what grows too fast."""
import copy
import itertools
import os
import random
import re
import sys
import threading
import time
import unittest
from collections import Counter
from datetime import date, datetime, timedelta
from unittest import mock
from xml.sax.saxutils import escape

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
__import__("program")  # the program's parts on the path (src/<area>/), also when run alone
import arrears  # noqa: E402
import categorize  # noqa: E402
import core  # noqa: E402
import data_worlds as D  # noqa: E402
import excel  # noqa: E402
import fixtures as F  # noqa: E402
import leases  # noqa: E402
import mm_plist  # noqa: E402
import report  # noqa: E402
import service  # noqa: E402
import storage  # noqa: E402
import tax  # noqa: E402
import test_data_worlds as T  # noqa: E402
import vat  # noqa: E402
from large_world import LargeWorld, requests  # noqa: E402
from model import Account, Ledger, Tx, norm_cat  # noqa: E402
from test_kept import compare, kept_requests  # noqa: E402

TOOL = 4                                                            # (sys.monitoring's numbers 0 to 2 and 5 have names: debuggers, coverage)
WHOLE = {sorted, sum, min, max, any, all, list, tuple, set, frozenset, dict, Counter}      # C reads all of what these are given
MOST = 2.6                                                          # the second doubling adds at most this many times the steps of the
                                                                    # first (as the data: 2; sorted: a little more; every pair: 4)
FREE = 100_000                                                      # fewer steps than this for all of it: nobody waits for them
WATCHES = ("kontor-demo", "kontor-mm-watch", "kontor-ai-idle", "kontor-ai-out")      # these only wait for something, as long as their Kontor (another test's) is there: a few steps now and then


def steps(fn):
    """(what fn returns, the steps it took -- in every thread)"""
    m, ev, n = sys.monitoring, sys.monitoring.events, itertools.count()
    big = [0]

    def one(*_):
        next(n)

    def call(code, offset, what, arg0):
        next(n)
        try:
            if what in WHOLE and hasattr(arg0, "__len__"):
                big[0] += len(arg0)
        except TypeError:                                           # (not hashable)
            pass
    def settled():
        """Until what was begun in the background is through (the cache on the disk ...): counted all of it or nothing, never as much
        as the machine happened to get done meanwhile."""
        for t in threading.enumerate():
            if t.name.startswith("kontor-") and t.name not in WATCHES and t is not threading.current_thread():
                t.join(300)
                if t.is_alive():                                    # (said at once -- waited for before every count, it held a whole run up)
                    raise AssertionError("%s does not end: something to wait for, or one more of WATCHES?" % t.name)
    settled()
    m.use_tool_id(TOOL, "steps")
    try:
        for e, f in ((ev.PY_START, one), (ev.PY_RESUME, one), (ev.JUMP, one), (ev.CALL, call)):
            m.register_callback(TOOL, e, f)
        m.set_events(TOOL, ev.PY_START | ev.PY_RESUME | ev.JUMP | ev.CALL)
        try:
            out = fn()
            settled()
        finally:
            m.set_events(TOOL, 0)
    finally:
        m.free_tool_id(TOOL)
    return out, next(n) + big[0]


def named_in(out, path):
    """A request's name among those counted: its path and what it is asked with, not the values (each world has its own)."""
    name = path.split("?")[0] + "".join(" " + x.split("=")[0] for x in path.partition("?")[2].split("&") if x)
    while name in out:
        name += " (another)"
    return name


class Grown:
    """Kontor on one size of the world: a sync done, the report built, signed in -- then each stage counted from the state a
    change leaves behind (one more booking read, one assigned: what was kept from before is out of date)."""

    def __init__(self, bookings, months, seed=1, homes=0):
        self.w = LargeWorld(bookings, months, seed=seed, small=True, homes=homes)
        self.r = T.Running(self.w)
        self.app = self.r.app
        self.app.price_refresh_soon = lambda: None                  # (nothing goes out)
        self.quiet()
        ds = self.app.dataset()
        self.info = {"today": self.w.today.isoformat(), "areas": list(ds["areas"]), "account": D.uid("h0.kk0"),
                     "accounts": [a["uuid"] for a in self.w.accounts if not a["group"]], "properties": [p["id"] for p in self.app.config["real_estate"]]}

    def quiet(self):
        a = self.app
        with a.rebuild_cv:
            a.rebuild_cv.wait_for(lambda: not a.rebuild_running and not a.rebuild_pending, timeout=600)
        while a._warm_on or a._warm_due:
            time.sleep(0.002)

    def held(self, on):
        """The background waits (on) while a stage is counted: what follows it is a stage of its own."""
        for k in ("request_rebuild", "warm_categories"):
            if on:
                setattr(self.app, k, lambda *a, **k: None)
            else:
                self.app.__dict__.pop(k, None)

    def stages(self):
        """{stage: steps}"""
        a, out = self.app, {}

        def count(name, fn):
            got, out[name] = steps(fn)
            return got
        self.held(True)
        try:
            a.do_run(False, False)                                  # (what the first sync booked by rule: read back)
            a._rebuild_now()
            count("sync, nothing new", lambda: a.do_run(False, False, full=False))
            count("sync, everything read again", lambda: a.do_run(False, False, full=True))
            count("report, nothing new", a._rebuild_now)
            self.w.add("h0.kk0", self.w.today, -100.5, "Neuer Händler", "Rechnung")
            count("sync, one new", lambda: a.do_run(False, False, full=False))
            count("report, one new", a._rebuild_now)
            count("categorise: open and suggestions", lambda: service.open_category_items(a, None, None, None, 300, None, None, ""))
            count("categorise: rules proposed", lambda: a.rule_proposals(categorize.load(a.store)))
            count("categorise: doubts", lambda: service.category_doubts(a))
            # (one of another category, replaced: "auto" only asked back -- or wrote, where the last one had this very category by chance)
            t = next(t for t in reversed(a.ledger.txs) if norm_cat(t.category_path).startswith("Betrieb") and norm_cat(t.category_path) != "Betrieb / Energie")
            got = count("one assigned", lambda: service.assign_categories(a, [t.id], "Betrieb / Energie", "overwrite"))
            assert got["mm"]["written"] == 1, got["mm"]
            count("report, one assigned", a._rebuild_now)
            for path in requests(self.info):
                name = named_in(out, path)
                code, _ = count(name, lambda: self.r.call(path, raw=True))
                assert code == 200, (path, code)
        finally:
            self.held(False)
        return out

    def asked(self):
        """{request: steps}, each from the state a sync leaves behind: nothing kept from the one before -- nor what it reads of the
        report's (the leases, kept on the ledger): whether the report or a page had worked them out last was chance."""
        out = {}
        self.held(True)
        try:
            for path in requests(self.info):
                self.app.kept.clear()
                self.app.ledger.__dict__.get("_results", {}).pop("leases", None)
                (code, _), out[named_in(out, path)] = steps(lambda: self.r.call(path, raw=True))
                assert code == 200, (path, code)
        finally:
            self.held(False)
        return out

    def close(self):
        self.r.close()


def as_many(bookings, months, homes, seed):
    """How many bookings the worlds of by_homes hold, all three of them: at least those the most properties have by themselves -- with
    fewer, the largest world held more than the others, linear in its bookings and taken for too fast in its properties (seed 546430601)."""
    return max(bookings, len(LargeWorld(bookings, months, seed=seed, small=True, homes=homes * 4).txs))


def by_homes(bookings, months, homes, seed=1):
    """The requests that grow faster than the number of properties (their leases, loans, statements), the bookings as many."""
    bookings, got = as_many(bookings, months, homes, seed), []
    for k in (1, 2, 4):
        g = Grown(bookings, months, seed, homes * k)
        try:
            got.append(g.asked())
        finally:
            g.close()
    return too_fast(*got)


def counted(bookings, months, seed=1):
    # (a counterparty's amounts are split by its latest 2,000 bookings: as many steps for each of its bookings until it has
    # that many -- here reached at the smallest size already)
    with mock.patch.object(categorize, "STUMP_TEXTS", 60):
        g = Grown(bookings, months, seed)
        try:
            return g.stages()
        finally:
            g.close()


def too_fast(a, b, c):
    """The stages whose steps grow faster than the data -- a, b, c: counted, each with twice the data of the one before."""
    # (a first doubling that adds next to nothing says nothing: taken as an eighth of all of it at least -- so what adds less than a third
    # with twice the data is never too fast)
    return {k: (a[k], b[k], c[k]) for k in a if c[k] > FREE and c[k] - b[k] > MOST * max(b[k] - a[k], b[k] / 8)}


def grows_too_fast(sizes, seed=1):
    """The stages too fast over three sizes -- [(bookings, months), ...], each twice the one before -- and over the next one too:
    what makes the first step up small by chance (which counterparties are large enough by now) does not go on, what pairs
    every booking with every other does."""
    got = [counted(n, m, seed) for n, m in sizes[:3]]
    bad = too_fast(*got)
    if bad:
        got.append(counted(*sizes[3], seed))
        again = too_fast(*got[1:])
        bad = {k: v + (got[3][k],) for k, v in bad.items() if k in again}
    return bad


# -- the plain way: asked anew for each booking, as slow as it is clear -- what the quick ways must say too -------------------
def plain_branch(cat, branches):
    return max((c for c in branches if c and (cat == c or cat.startswith(c + " / "))), key=len, default="")


def plain_pays(lease, t):
    def fold(x):
        return (x or "").lower().replace("ä", "ae").replace("ö", "oe").replace("ü", "ue").replace("ß", "ss")
    iban = "".join((t.counter_iban or "").split()).upper()
    return t.amount > 0 and any((p.get("iban") and iban and p["iban"] == iban) or (len(fold(p.get("name"))) >= 3 and fold(p["name"]) in fold(t.name))
                                for p in lease["payers"])


def plain_years(ledger, config, im, res, today):
    """A property's rent, costs, interest and debt per year (core.immo_soll_ist), each year reading every booking. Interest booked on
    a linked loan's account counts there -- once, also where it has a category of the property's, too."""
    cat = norm_cat(im["category"]).lower()
    fx = {u for u, a in ledger.accounts.items() if a.currency != "EUR"}
    loans = [ledger.resolve(ref).uuid for ref in im["loan_accounts"].values()]
    transfer, out = report.transfer_check(config), []
    on_loan = lambda t: t.account_uuid in loans and any(w.lower() in t.text.lower() for w in report.COST_WORDS)
    for y in sorted({y["year"] for y in res["years"]} & {t.booking_date.year for t in ledger.txs}):
        rent = costs = interest = debt = 0.0
        for t in ledger.txs:
            full = norm_cat(t.category_path)
            if not t.booked or t.booking_date.year != y or not (full.lower() == cat or full.lower().startswith(cat + " / ")) or t.account_uuid in fx or on_loan(t):
                continue
            part = report.property_part(full, full[:len(cat)], t.amount > 0)
            if part == "interest":
                interest += t.amount
            elif not part and not transfer(t.category_path):
                rent, costs = (rent + t.amount, costs) if t.amount > 0 else (rent, costs + t.amount)
        for u in loans:
            if u not in fx:
                interest += sum(t.amount for t in ledger.transactions(u) if t.booking_date.year == y and any(w.lower() in t.text.lower() for w in report.COST_WORDS))
                debt += ledger.balance_at(u, date(y, 12, 31)) if y < today.year else ledger.accounts[u].balance
        out.append((y, round(rent, 2), round(costs, 2), round(interest, 2), None if not loans or fx & set(loans) else round(-debt, 2)))
    return out


def check_quick(test, seed):
    """One random case: what is worked out once for many bookings says what asking anew for each of them says."""
    rnd = random.Random(seed)
    # a category's property: names of one another's beginning, below one another, with slashes of their own
    word = lambda: rnd.choice(("Haus", "Haus A", "Haus / A", "Objekte", "A", "A / ", " / A", "/", "Miete", "Zinsen", "Tilgung", "Kaufpreis", "Hausgeld", "Kaution", "Umbuchung"))
    path = lambda n: " / ".join(word() for _ in range(rnd.randrange(1, n)))
    branches = {path(4): i for i in range(rnd.randrange(0, 9))}
    for _ in range(40):
        cat = rnd.choice(list(branches) or [""]) + rnd.choice(("", " / ", " ", " / " + path(4))) if rnd.random() < 0.7 else path(6)
        test.assertEqual(report.property_branch(cat, branches), plain_branch(cat, branches), (cat, sorted(branches)))
    # whose rent a payment is
    names, ibans = ("Özgür Groß", "OEZGUER GROSS", "Gro", "Al", "Alma", "", "Alma und Ben"), ("DE1", "de 1", "DE2", "")
    leases_ = [{"payers": [{"name": rnd.choice(names), "iban": rnd.choice(("DE1", "DE2", ""))} for _ in range(rnd.randrange(3))]} for _ in range(4)]
    of = leases.payers_of(leases_)
    # a property's years: bookings of its categories, its loan accounts (one may be in another currency)
    im = {"id": "p", "category": rnd.choice(("Objekte\\Haus A", "Haus A")), "loan_accounts": {"L%d" % i: "loan%d" % i for i in range(rnd.randrange(3))}}
    if rnd.random() < 0.2:                                                     # (a loan's account gone, its name a group's without an account)
        im["loan_accounts"]["L9"] = "none"
    acc = {u: Account(uuid=u, name=u, type="Giro", group=False, indentation=0, balance=rnd.randrange(-10 ** 7, 10 ** 6) / 100, iban="",
                      currency="USD" if rnd.random() < 0.2 else "EUR") for u in ("giro", "loan0", "loan1")}
    acc["none"] = Account(uuid="none", name="none", type="", group=True, indentation=0, balance=0.0, currency="EUR", iban="")
    cats = [im["category"] + "\\" + c for c in ("Miete", "Hausgeld", "Zinsen", "Tilgung", "Kaufpreis", "Kaution", "Umbuchung", "Miete\\Garage")] + \
           [im["category"], im["category"].upper(), im["category"] + " 2\\Miete", "Wohnen", ""]
    today = date(2026, rnd.randrange(1, 13), 15)
    txs = [Tx(id=i + 1, account_uuid=rnd.choice([u for u in acc if u != "none"]), booking_date=date(2021, 1, 1) + timedelta(rnd.randrange(365 * 6)), value_date=None,
              amount=rnd.choice((-1, 1)) * rnd.randrange(1, 10 ** 6) / 100, currency="EUR", name=rnd.choice(names), counter_iban=rnd.choice(ibans),
              purpose=rnd.choice(("Darlehenszinsen", "Entgelt", "Rate 7", "")), category_path=rnd.choice(cats), booked=rnd.random() < 0.95) for i in range(150)]
    ledger = Ledger(acc, sorted(txs, key=lambda t: (t.booking_date, t.id)))
    for t in ledger.txs:
        test.assertEqual(of(t), [i for i, lz in enumerate(leases_) if plain_pays(lz, t)], (t, leases_))
        test.assertEqual([leases.pays(lz, t) for lz in leases_], [plain_pays(lz, t) for lz in leases_])
    res = {"years": [{"year": y, "rent": 0, "costs": 0, "reserve": 0, "interest": 0, "remaining_debt": 0} for y in range(rnd.randrange(2019, 2024), 2030)]}
    got = core.immo_soll_ist(ledger, {}, im, res, {}, today, rnd.choice((None, core.bookings_by_category(ledger))))
    test.assertEqual([(y["year"], y["rent_actual"], y["costs_actual"], y["interest_actual"], y["remaining_debt_actual"]) for y in got],
                     plain_years(ledger, {}, im, res, today))
    # a payment at the turn of the year in its series: what is around it says what all of the series says
    first = date(2018, 1, 1)
    days = sorted(first + timedelta(rnd.choice((rnd.randrange(3000), 30 * rnd.randrange(100), 365 * rnd.randrange(8) + rnd.randrange(-12, 14)))) for _ in range(rnd.randrange(1, 40)))
    for day in rnd.sample(days, min(len(days), 8)) + [d for d in days if tax.turn_side(d)][:12]:
        others = list(days)
        others.remove(day)
        few, refs = tax.around(days, day), rnd.choice(([], [(day.year, 1)], [(day.year - 1, 12)], [(day.year + 1, 1)]))
        test.assertEqual(tax.recurring(day, few, len(days) - 1), tax.recurring(day, others), (day, days))
        for arrears_ in (True, False):
            test.assertEqual(tax.turn_suggestion(day, arrears_, few, refs), tax.turn_suggestion(day, arrears_, others, refs), (day, days, refs))
    check_sheet(test, rnd)
    # copies: equal, and nothing in common that could change with the other
    leaf = lambda: rnd.choice((1, 2.5, "a", None, True, date(2026, 1, 1), (1, [2])))
    tree = lambda d: leaf() if d == 0 or rnd.random() < 0.2 else [tree(d - 1) for _ in range(3)] if rnd.random() < 0.5 else {k: tree(d - 1) for k in ("a", 7, "c")}
    x = {"x": tree(5), "l": [[1], {"y": [2]}]}
    y = storage.plain_copy(x)
    test.assertEqual((repr(y), repr(x)), (repr(copy.deepcopy(x)),) * 2)
    y["l"][0].append(9)
    y["l"][1]["y"].append(9)
    test.assertEqual(x["l"], [[1], {"y": [2]}])
    rows = report.Rows()
    for i in range(40):
        rows.cur = rnd.choice((None, i))
        rows.add(rnd.choice(("income", "expenses")), "g", rnd.choice(("a", "b", "c")), rnd.choice(("2026-01", "2026-02")), rnd.randrange(-999, 999) / 100,
                 lbl=rnd.choice((None, ("k", "v"))), detail=rnd.choice((None, "Miete", "Kosten")), ord=rnd.choice((None, 1.5)))
    rows.pairs, rows.reasons = [(1, "a")], {"ignored": {"2026-01": 1.0}}
    was, twin = repr(copy.deepcopy(rows).__dict__), rows.copy()
    test.assertEqual(plain_rows(twin), plain_rows(rows))
    twin.add("income", "g", "a", "2026-01", 5.0, detail="Miete", tx=999)
    twin.add("valuation", "g", "z", "2026-03", 5.0, lbl=("x",))
    twin.meta[("valuation", "z")]["lbl"].append("y")
    twin.pairs.append(1)
    twin.reasons["ignored"]["2026-01"] = 0
    test.assertEqual(re.sub(r"0x[0-9a-f]+", "", repr(rows.__dict__)), re.sub(r"0x[0-9a-f]+", "", was))


def plain_cells(idx, values, bold, formats, styles):
    """An Excel row's cells, written out: each asks for its place, its format and its style by itself."""
    cells = []
    for j, v in enumerate(values):
        n, col = j + 1, ""
        while n:
            n, k = divmod(n - 1, 26)
            col = chr(65 + k) + col
        fmt = v.fmt if isinstance(v, excel.Fmt) else formats[j] if j < len(formats) else None
        if fmt == excel.DATE and isinstance(v, str) and re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", v):
            try:
                v = (date.fromisoformat(v) - date(1899, 12, 30)).days
            except ValueError:
                pass
        if v is None or v == "" or isinstance(v, float) and (v != v or abs(v) == float("inf")):
            continue
        if isinstance(v, bool):
            v = "ja" if v else "nein"
        if isinstance(v, (int, float)):
            if fmt == excel.INT:
                v, fmt = (int(v), fmt) if float(v).is_integer() else (v, None)
            cells.append('<c r="%s%d" s="%d"><v>%s</v></c>' % (col, idx, styles.of(fmt, True, bold), repr(float(v)) if isinstance(v, float) else v))
        else:
            text = "".join(c for c in str(v) if c in "\t\n\r" or ord(c) >= 32)
            cells.append('<c r="%s%d" s="%d" t="inlineStr"><is><t xml:space="preserve">%s</t></is></c>' % (col, idx, 2 if bold else 0, escape(text)))
    return "".join(cells)


def check_sheet(test, rnd):
    """Any values in any columns' formats: the cells as written out one by one."""
    eur, usd = excel.money("EUR"), excel.money("USD")
    value = lambda: rnd.choice((None, "", "Müller & Söhne <GmbH>", "a\x00b\x1fc\n", "2026-02-28", "2026-02-30", "12.03.2026", "7", True, False, 0, -0.0, 3, 1e22, 2.0, 2.5, -1234.56,
                                float("nan"), float("inf"), excel.Fmt(rnd.randrange(-10 ** 7, 10 ** 7) / 100, rnd.choice((eur, usd, None, excel.INT))), rnd.randrange(10 ** 6), date(2026, 1, 1)))
    formats = [rnd.choice((None, excel.DATE, excel.INT, eur, usd)) for _ in range(rnd.randrange(0, 31))]
    rows = [[value() for _ in range(rnd.randrange(0, 31))] for _ in range(12)]
    fat = set(rnd.sample(range(12), 3))
    mine, plain = excel._Styles(), excel._Styles()
    xml = excel.Sheet("x", ["A", "&"], rows, bold_rows=fat, formats=formats).xml(mine)
    test.assertEqual(re.findall(r"<row [^>]*>(.*?)</row>", xml, re.S), [plain_cells(1, ["A", "&"], True, [], plain)] + [
        plain_cells(i + 2, r, i in fat, formats, plain) for i, r in enumerate(rows)], (formats, rows))
    test.assertEqual(mine.xml(), plain.xml())


def plain_rows(r):
    return {k: {a: {b: dict(c) if isinstance(c, dict) else c for b, c in v.items()} if isinstance(v, dict) else v for a, v in x.items()}
            if isinstance(x, dict) else x for k, x in r.__dict__.items()}


class Growth(unittest.TestCase):
    def test_counting(self):
        """What counts as a step, and that a pair loop is found -- beside a fixed part ten times its size."""
        rows = {n: list(range(n)) for n in (100, 200, 400)}
        once = {n: steps(lambda: [x + 1 for x in rows[n]])[1] for n in rows}
        self.assertTrue(100 <= once[100] <= 130 and 400 <= once[400] <= 430, once)
        self.assertTrue(400 <= steps(lambda: sorted(rows[400]))[1] <= 430)                  # (in one call of C: as many as it was given)
        self.assertEqual(steps(lambda: sorted(rows[400]))[0], rows[400])
        gone = threading.Event(); self.addCleanup(gone.set)                                 # a demo another test left behind: not waited for
        threading.Thread(target=gone.wait, name="kontor-demo", daemon=True).start()
        since = time.monotonic(); steps(lambda: None)
        self.assertLess(time.monotonic() - since, 60)

        def pairs(n):
            for _ in range(2_000_000 // 10):
                pass
            return sum(1 for x in rows[n] for y in rows[n] if x == y)
        got = [{"pairs": steps(lambda: pairs(n))[1], "once": steps(lambda: [x for x in rows[n] for _ in range(300)])[1]} for n in rows]
        self.assertEqual(list(too_fast(*got)), ["pairs"])

    def test_one_booking_of_a_large_counterparty(self):
        """Auffällig: whether one booking's category makes sense takes as many steps however many bookings its counterparty has
        (a payment service, a wholesaler: thousands) -- its past is counted once, not anew for each booking without it."""
        def asked(n):
            d0 = date(2026, 1, 1)
            acc = {"giro": Account(uuid="giro", name="Giro", type="Giro", group=False, indentation=0, balance=0.0, currency="EUR", iban="DE00")}
            cats = ["Werbung"] * 19 + ["Reisekosten"]
            L = Ledger(acc, [Tx(id=i + 1, account_uuid="giro", booking_date=d0 + timedelta(i % 300), value_date=None, amount=-10.0 - i % 97, currency="EUR",
                                name="Zahlungsdienst Mittelland", purpose="Sammelbuchung", category_path=cats[i % 20], counter_iban="DE02120300000000202051")
                             for i in range(n)])
            h = categorize.Hints(categorize.empty(), L, {"giro": "1"})
            odd = [t for t in L.txs if t.category_path == "Reisekosten"]
            self.assertEqual(categorize.doubt_of(h, odd[0], "Reisekosten")["category"], "Werbung")
            return steps(lambda: [categorize.doubt_of(h, t, "Reisekosten") for t in odd[-10:]])[1]
        with mock.patch.object(categorize, "STUMP_TEXTS", 60):
            few, many = asked(500), asked(8000)
        self.assertLess(many, 1.5 * few)

    def test_quick_ways_say_what_plain_ones_say(self):
        for cat, branches, want in (("A / / B", {"A": 1}, "A"), ("A / B / C", {"A": 1, "A / B": 2, "B": 3}, "A / B"), ("A / Bx", {"A / B": 1}, ""),
                                    ("A", {"A": 1}, "A"), ("", {"": 1}, ""), (" / A", {"": 1, "A": 2}, "")):
            self.assertEqual((report.property_branch(cat, branches), plain_branch(cat, branches)), (want, want))
        for seed in range(30):
            with self.subTest(seed=seed):
                check_quick(self, seed)

    def test_twice_the_bookings_a_day(self):
        self.assertEqual(grows_too_fast([(2000 * 2 ** i, 24) for i in range(4)]), {})

    def test_twice_the_time(self):
        self.assertEqual(grows_too_fast([(3000 * 2 ** i, 24 * 2 ** i) for i in range(4)]), {})

    def test_twice_the_properties(self):
        """What all properties share is worked out once for all of them, not anew for each -- counted on worlds with as many bookings."""
        for n, m, homes, seed in ((3000, 24, 3, 1), (3183, 38, 5, 546430601), (3000, 39, 5, 2)):
            all_ = as_many(n, m, homes, seed)
            self.assertEqual([len(LargeWorld(all_, m, seed=seed, small=True, homes=homes * k).txs) for k in (1, 2, 4)], [all_] * 3)
        self.assertEqual(by_homes(3000, 24, 3), {})

    def made_in_a_report(self, n, m, homes, seed=1):
        """How often one report works out what was paid beside the bank for all areas, and how the categories' VAT is read."""
        g = Grown(n, m, seed, homes)
        try:
            g.held(True)
            g.w.add("h0.kk0", g.w.today, -100.5, "Neuer Händler", "Rechnung"); g.app.do_run(False, False, full=False)
            with mock.patch.object(core, "beside_the_banks", wraps=core.beside_the_banks) as beside, mock.patch.object(vat, "Rates", wraps=vat.Rates) as read:
                g.app._rebuild_now()
            years = sum(len(im.get("target_actual") or []) for im in g.app.dataset()["real_estate"])
            return beside.call_count, read.call_count, years
        finally:
            g.held(False); g.close()

    def test_worked_out_once_a_report(self):
        """What a partner paid beside the bank, and how the categories' VAT is read: once a report (the latter once a property), never once
        a payment -- however many properties and payments there are."""
        few, many, longer = (self.made_in_a_report(*x) for x in ((3000, 24, 3), (3000, 24, 6), (6000, 24, 3)))
        self.assertTrue(few[2] and many[2] > few[2], (few, many))          # (there is something to compare for each property)
        self.assertEqual([x[0] for x in (few, many, longer)], [1, 1, 1])
        self.assertEqual(few[1], longer[1], "read anew for each payment")
        self.assertLessEqual(many[1] - few[1], 2 * 3 * 2, "read anew for each payment of a property")

    def test_random_growth(self):
        """At night: other worlds, larger ones, over other times."""
        for seed in F.fuzz_seeds("Große Datenmengen · Wachstum", "KONTOR_GROWTH_SEEDS", 0, []):
            with self.subTest(seed=seed), F.case(seed):
                for i in range(200):
                    check_quick(self, "%d-%d" % (seed, i))
                rnd = random.Random(seed)
                n, m, longer = rnd.choice((3000, 5000, 9000, 15000)), rnd.randrange(12, 30), rnd.random() < 0.5
                got = grows_too_fast([(n * k, m * k if longer else m) for k in (1, 2, 4, 8)], seed)
                self.assertEqual(got, {}, "seed %d: %d bookings over %d months, then twice and four times as many%s"
                                 % (seed, n, m, ", over as many times the months" if longer else ""))
                homes, n, m = rnd.randrange(2, 6), rnd.randrange(3000, 9000), rnd.randrange(14, 40)
                self.assertEqual(by_homes(n, m, homes, seed), {}, "seed %d: %d bookings over %d months, %d properties, then twice and four times as many" % (seed, n, m, homes))


DRAWN = r"""(() => { const rows = document.querySelectorAll('#ums-rows tr[data-id], #ums-table tbody tr[data-id]').length;
  return {rows, hits: UMS.hits, nodes: document.querySelectorAll('*').length, ids: [...document.querySelectorAll('#ums-table tr[data-id]')].map(r => +r.dataset.id)}; })()"""


class Large(unittest.TestCase):
    """The large world as one would use it: 4,000 bookings on every push, 100,000 at night."""

    def test_a_small_one(self):
        self.used(LargeWorld(4000, 36, small=True))

    def test_random_large_world(self):
        """At night (by hand: KONTOR_GROWTH_SEEDS=1): 100,000 bookings over ten years, every case another world."""
        for seed in F.fuzz_seeds("Große Welt", "KONTOR_GROWTH_SEEDS", 0, []):
            with self.subTest(seed=seed), F.case(seed):
                self.used(LargeWorld(100_000, 120, seed=seed))

    def used(self, w):
        """What Kontor shows of it is what MoneyMoney holds; nothing kept is out of date after a booking, a category, a setting;
        an answer holds what a page shows, not all there is; every page is drawn, the list to its last booking."""
        run = T.Running(w)
        app, rnd = run.app, random.Random("used %d %d" % (len(w.txs), w.seed))
        app.price_refresh_soon = lambda: None

        def call(path, body=None):
            code, r = run.call(path, body)
            self.assertIn(code, (200, 404), (path, r))
            return code, r

        def settled():
            app.writing_done(300)
            run.wait_report()
        try:
            app.do_run(False, False)                                # (what the first sync booked by rule: read back)
            settled()
            # -- the figures: each account's balance, its bookings and those of each area, summed up here from MoneyMoney's rows
            cents = lambda rows: sum(round(x["amount"] * 100) for x in rows)
            ds, held = app.dataset(), w.bridge().export_accounts()
            self.assertEqual([k for k, a in ds["areas"].items() if "error" in a], [])
            mine = {a["uuid"]: round(a["balance_amount"] * 100) for a in ds["accounts"] if not a["group"] and not a["depot"]}
            self.assertEqual(mine, {a["uuid"]: round(a["balance"][0][0] * 100) for a in held if a["uuid"] in mine})
            of: dict = {}
            for x in w.txs:
                of.setdefault(x["accountUuid"], []).append(x)
            ums = app.umsatzliste()
            self.assertEqual(sorted(x["id"] for x in ums if x["id"] > 0), sorted(x["id"] for x in w.txs))
            for u in rnd.sample(sorted(of), min(len(of), 12)):
                code, r = call("/api/transactions?limit=50&account=" + u)
                self.assertEqual((r["hits"], cents(x for x in ums if x["account"] == u and x["id"] > 0)), (len(of[u]), cents(of[u])), u)
            for a in ds["areas"].values():
                rec = (a.get("cashflow") or {}).get("reconciliation", {})
                self.assertEqual([m for m, x in rec.items() if abs(x["unexplained"]) >= 0.005 and not x.get("reasons")], [])
            T.check_filters_together(self, run, rnd)
            # -- every request of the pages: an answer, and none that grows with the bookings but the exports
            info = {"today": w.today.isoformat(), "areas": list(ds["areas"]), "account": D.uid("h0.kk0"),
                    "accounts": [a["uuid"] for a in w.accounts if not a["group"]], "properties": [p["id"] for p in app.config["real_estate"]]}
            for path in requests(info):
                code, raw = run.call(path, raw=True)
                self.assertEqual(code, 200, path)
                if "/export/" not in path:
                    self.assertLess(len(raw), 12_000_000 if path == "/api/dataset" else 1_500_000, path)
            app.kept.clear()                                        # (the leases: reckoned once, not anew for each property)
            with mock.patch.object(service, "lease_rows", side_effect=service.lease_rows) as reckoned:
                call("/api/deadlines"), call("/api/properties/invoices?id=" + info["properties"][-1])
                self.assertEqual(reckoned.call_count, 1)
            asked = lambda: {p: app.reminders_now(p) for p in info["properties"]}          # (whose rent a payment may be: as if each was looked at for each lease)
            found = asked()
            self.assertTrue(any(x and x["candidates"] for r in found.values() for x in r.values()) or len(w.txs) < 50_000)
            app.kept.clear()
            with mock.patch.object(arrears.Area, "near", F.all_that_came):
                self.assertEqual(asked(), found)
            # -- nothing kept is out of date
            paths = kept_requests(app, w.today)
            paths = paths[:4] + rnd.sample(paths[4:], 6)
            for p in paths:
                call(p)
            w.add("h0.kk0", w.today, -1234.56, "Neuer Händler", "Rechnung")
            app.do_run(False, False, full=False)
            settled()
            whole = core.fetch(w.bridge(True), app.config, w.today)          # (the quick read: the same as all read anew)
            self.assertTrue(app.ledger.incremental)
            with mock.patch.object(mm_plist, "_row", side_effect=mm_plist._row) as row:
                taken_apart = lambda: [c.args[0] for c in row.call_args_list if "<key>id</key>" in c.args[0]]          # (an answer without transactions is none)
                app.do_run(False, False, full=False)
                self.assertLess(len(taken_apart()), 5)          # (what the sync before booked by rule)
                row.reset_mock(); app.do_run(False, False, full=False)
                self.assertEqual(taken_apart(), [])             # nothing new: no transaction's text is taken apart again
            settled()
            self.assertEqual([(t.id, t.amount, t.name, t.category_path) for t in app.ledger.txs if t.id > 0], [(t.id, t.amount, t.name, t.category_path) for t in whole.txs])
            self.assertEqual(call("/api/transactions?q=1234,56%20H%C3%A4ndler&limit=5")[1]["hits"], 1)
            compare(self, call, app, paths, "a booking arrives")
            t = next(t for t in reversed(app.ledger.txs) if t.category_path.startswith("Betrieb"))
            code, r = call("/api/categories/assign", {"ids": [t.id], "category": "Betrieb / Energie", "mode": "overwrite", "wait": True})
            self.assertEqual((code, r["count"]), (200, 1), r)
            settled()
            compare(self, call, app, paths, "a category assigned")
            cfg = copy.deepcopy(app.config)
            cfg["tax"].setdefault("vat", {})[str(cfg["areas"][1]["id"])] = {"mode": "monthly", "basis": "soll", "extension": True}
            self.assertEqual(call("/api/config", {"config": cfg, "anyway": True})[0], 200)
            settled()
            compare(self, call, app, paths, "a setting")
            self.pages(run)
        finally:
            run.close()

    def pages(self, run):
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            self.skipTest("playwright fehlt")
        from test_tour import settle
        with sync_playwright() as p:
            b = p.chromium.launch()
            ctx = b.new_context(viewport={"width": 1440, "height": 900}, locale="de-DE")
            ctx.clock.set_system_time(datetime(run.w.today.year, run.w.today.month, run.w.today.day, 11, 0))
            pg, errors = ctx.new_page(), []
            pg.on("pageerror", lambda e: errors.append(str(e)))
            pg.goto(run.base + "/")
            pg.fill("#login-pw", T.PASSWORD)
            pg.click("#login-btn")
            pg.wait_for_selector("#shell:not(.hidden)", timeout=60000)
            text = lambda: pg.evaluate("document.querySelector('#main').textContent.trim()")

            def until(said, true):                                                  # (a page drawn once its data are there)
                end = time.time() + 60
                while not true():
                    self.assertLess(time.time(), end, said)
                    pg.wait_for_timeout(50)
                settle(pg, timeout=60)
            settle(pg, timeout=60)
            for h in ("#balance", "#cashflow", "#planning", "#properties", "#tax", "#categories", "#accounts", "#overview", "#transactions"):
                was = text()
                pg.evaluate("h => { location.hash = h; }", h)
                until("never drawn: " + h, lambda: len(text()) > 50 and text() != was)
            until("no booking drawn", lambda: pg.evaluate(DRAWN)["rows"])
            first = pg.evaluate(DRAWN)
            self.assertGreater(first["hits"], len(run.w.txs) - 1)
            self.assertTrue(0 < first["rows"] < 400, first["rows"])                 # (the part in view, not the whole list)
            for part in (0.5, 1):
                self.assertGreater(pg.evaluate("""part => { let el = document.querySelector('#ums-table');
                    while (el && !(el.scrollHeight > el.clientHeight + 50 && /auto|scroll/.test(getComputedStyle(el).overflowY))) el = el.parentElement;
                    el.scrollTop = el.scrollHeight * part; return el.scrollTop; }""", part), 1000, "the list does not scroll")
                settle(pg, timeout=60)
            last = run.app.umsatzliste()[-1]
            until("the last booking of the list is never drawn", lambda: last["id"] in pg.evaluate(DRAWN)["ids"])
            self.assertLess(pg.evaluate(DRAWN)["rows"], 400)
            self.assertEqual(errors, [])
            b.close()


if __name__ == "__main__":
    unittest.main()
