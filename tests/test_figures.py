"""A company's key figures (figures.py, accounting.Books.figures): every stretch of months the files together prove is to the cent what the
made-up company's own entries give (accounting_worlds.py) -- and what no chain of files reaches is unknown, never made up."""
import json
import os
import random
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
__import__("program")  # the program's parts on the path (src/<area>/), also when run alone
import accounting as B          # noqa: E402
import accounting_worlds as W   # noqa: E402
import figures as K             # noqa: E402
import fixtures as F            # noqa: E402

NO = K.month_no
YM = lambda n: "%d-%02d" % (n // 12, n % 12 + 1)


def by_entries(years: dict, lo: str, hi: str) -> dict:
    """What was earned from one month to another by the companies' entries, in cents."""
    got = {}
    for y, co in years.items():
        a, b = max(NO(lo), y * 12), min(NO(hi), y * 12 + 11)
        if a <= b:
            for k, v in co.bwa(a % 12 + 1, b % 12 + 1).items():
                got[k] = got.get(k, 0) + v
    return {"revenue": got["revenue"], "gross": got["gross"], "ebitda": got["operating"] + got["depreciation"], "result": got["result"]}


def on_the_day(co: "W.Company", month: int) -> dict:
    """What there is at a month's end by the entries, in cents."""
    b = co.balances(month)
    v = lambda *keys: sum(b.get(k, 0) for k in keys)
    banks = [b.get(k, 0) for k in ("bank", "bank2")]
    cash = v("cash", "transit") + sum(x for x in banks if x > 0)
    over = sum(x for x in banks if x < 0)
    return {"liquidity": cash + over, "working_capital": v("stock", "receivables", "payables"), "net_debt": -v("loan") - over - cash, "equity": -v("capital", "carried", *W.RESULT)}


class Files(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="kontor-figures-")
        self.addCleanup(shutil.rmtree, self.dir, ignore_errors=True)
        self.books = self.fresh("a")

    def fresh(self, name):
        os.makedirs(os.path.join(self.dir, name))
        return B.Books(F.new_store(os.path.join(self.dir, name)), None)


class ByHand(Files):
    SUSA = "Summen- und Saldenliste Januar - %s\nKonto;Bezeichnung;Saldo\n%s"

    def susa(self, until, *lines, area="firma"):
        return self.books.add(area, "SuSa %s.csv" % until, (self.SUSA % (until, "".join("%s;%s;%s\n" % x for x in lines))).encode())["id"]

    def test_worked_out_by_hand(self):
        """Every kind of account once: what is in the EBITDA, what is not; an overdrawn bank is no liquidity; partners' money stands beside the debt."""
        self.susa("Oktober 2026", ("0420", "Büroeinrichtung", "1000,00"), ("0650", "Verbindlichkeiten gegenüber Kreditinstituten", "-500,00"), ("0730", "Verbindlichkeiten gegenüber Gesellschaftern", "-70,00"),
                  ("0800", "Gezeichnetes Kapital", "-250,00"), ("0860", "Gewinnvortrag", "-100,00"), ("0970", "Sonstige Rückstellungen", "-30,00"), ("1000", "Kasse", "40,00"), ("1200", "Bank", "300,00"),
                  ("1210", "Bank 2", "-120,00"), ("1400", "Forderungen aus Lieferungen und Leistungen", "210,00"), ("1600", "Verbindlichkeiten aus Lieferungen und Leistungen", "-90,00"), ("1710", "Erhaltene Anzahlungen", "-20,00"),
                  ("1776", "Umsatzsteuer", "-10,00"), ("2110", "Zinsaufwendungen", "15,00"), ("2200", "Körperschaftsteuer", "25,00"), ("2650", "Zinserträge", "-5,00"), ("2700", "Sonstige Erträge", "-35,00"), ("3400", "Wareneingang", "400,00"),
                  ("3980", "Bestand Waren", "130,00"), ("4120", "Gehälter", "200,00"), ("4210", "Miete", "60,00"), ("4510", "Kfz-Steuer", "8,00"), ("4830", "Abschreibungen auf Sachanlagen", "50,00"), ("4880", "Abschreibungen auf Umlaufvermögen", "12,00"),
                  ("8400", "Umsatzerlöse", "-1.220,00"))
        f = self.books.figures("firma")
        got = {k: (x["v"] / 100, {p: v / 100 for p, v in x["parts"].items()}) for k, x in {**f["flows"], **f["stocks"]}.items()}
        self.assertEqual(got, {
            "revenue": (1220, {"revenue": 1220}), "gross": (820, {"revenue": 1220, "material": -400}),
            "ebitda": (575, {"gross": 820, "other_income": 35, "personnel": -200, "write_current": -12, "other_expense": -60, "other_tax": -8}),
            "result": (490, {"ebitda": 575, "depreciation": -50, "finance": -10, "income_tax": -25}),
            "liquidity": (220, {"cash": 340, "overdraft": -120}), "working_capital": (230, {"stock": 130, "receivables": 210, "advances": -20, "payables": -90}),
            "net_debt": (280, {"loans_bank": 620, "cash": -340}), "equity": (840, {"equity": 840}), "total": (1680, {"total": 1680})})
        self.assertEqual((f["beside"], f["last"], f["flows"]["ebitda"]["prev"], f["year"]), ({"payables_partners": 7000}, "", None, None))
        v = B.figures_view(f)
        self.assertEqual((v["shares"], v["times"], v["flows"]["ebitda"]["v"]), ({"gross_margin": [67.2, None], "ebitda_margin": [47.1, None], "equity_ratio": [50.0, None]}, None, 575.0))

    def test_what_a_statement_does_not_print(self):
        """A BWA without its depreciation says no EBITDA; one whose sums do not follow says only what it prints."""
        col = lambda ok, wrong=(): {"from": "2026-01", "to": "2026-10", "ok": ok, "wrong": list(wrong)}
        r = lambda ok, **v: {"cols": [col(ok)], "rows": [{"key": k, "label": k, "v": [x]} for k, x in v.items()] + [{"key": "", "label": "Lizenzen", "v": [5]}]}
        full = dict(revenue=1000, output=1000, material=400, gross=600, other_operating=50, operating_gross=650, depreciation=30, costs=250, operating=400, income_tax=40, result=350)
        self.assertEqual({k: (sum(x.values()), x) for k, x in K.of_income(r(True, **full), 0).items()}, {
            "revenue": (1000, {"revenue": 1000}), "gross": (600, {"revenue": 1000, "material": -400}), "ebitda": (430, {"gross": 600, "other_income": 50, "costs": -220}),
            "result": (350, {"ebitda": 430, "depreciation": -30, "income_tax": -40, "neutral": -10})})
        less = {k: v for k, v in full.items() if k != "depreciation"}
        self.assertEqual({k: sum(x.values()) for k, x in K.of_income(r(False, **less), 0).items()}, {"revenue": 1000, "gross": 600, "result": 350})
        self.assertEqual({k: sum(x.values()) for k, x in K.of_income(r(True, **less), 0).items()}, {"revenue": 1000, "gross": 600, "ebitda": 400, "result": 350})          # (its sums add up: there is none)
        self.assertEqual(K.of_income(r(False, gross=600), 0), {"gross": {"gross": 600}})
        self.assertEqual(K.of_income({"cols": [col(False)], "rows": []}, 0), {})

    def test_the_shortest_chain(self):
        """October alone is October's list less September's; twelve months: this year so far + last year - last year so far. Trial balances go first."""
        m = K.Months()
        flow = lambda v: {"ebitda": {"gross": v + 10, "costs": -10}}
        m.add("2026-01", "2026-10", "susa", "okt", flow(100)); m.add("2026-01", "2026-09", "susa", "sep", flow(80)); m.add("2026-10", "2026-10", "bwa", "bwa", flow(21))
        got = m.between("2026-10", "2026-10", "ebitda")
        self.assertEqual((got["v"], got["parts"], sorted(got["of"]), got["mixed"], got["kind"]), (20, {"gross": 20, "costs": 0}, [("okt", 1), ("sep", -1)], False, "susa"))
        self.assertEqual((m.between("2025-11", "2026-10", "ebitda"), m.between("2026-10", "2026-10", "revenue")), (None, None))
        m.add("2025-01", "2025-12", "susa", "jahr", flow(120)); m.add("2025-01", "2025-10", "bwa", "bwa25", flow(90))
        self.assertIsNone(m.between("2025-11", "2026-10", "ebitda"))          # (a trial balance less an income statement: what is neutral of ten months would stand in the other two)
        m.add("2025-01", "2025-10", "susa", "okt25", flow(95))
        self.assertEqual((m.between("2025-11", "2026-10", "ebitda")["v"], m.between("2025-11", "2026-10", "ebitda")["mixed"]), (125, False))

    def test_trial_balances_and_statements_together(self):
        """Neutral income (a machine sold) is in the EBITDA of a trial balance and not in that of an income statement: one after the other, each for
        whole stretches -- never the one less the other; revenue and result, the same in both, may be."""
        m = K.Months()
        flow = lambda op, neutral=0: {"revenue": {"revenue": op}, "ebitda": {"ebitda": op + neutral}, "result": {"ebitda": op + neutral, "neutral": 500 - neutral}}
        m.add("2026-01", "2026-09", "bwa", "sep", flow(90)); m.add("2026-01", "2026-10", "susa", "okt", flow(100, 500))
        self.assertIsNone(m.between("2026-10", "2026-10", "ebitda"))
        got = {k: m.between("2026-10", "2026-10", k) for k in ("revenue", "result")}
        self.assertEqual({k: (x["v"], x["parts"], x["mixed"]) for k, x in got.items()}, {"revenue": (10, {"revenue": 10}, True), "result": (10, {"result": 10}, True)})
        m.add("2025-01", "2025-12", "bwa", "jahr", flow(120)); m.add("2025-01", "2025-10", "bwa", "okt25", flow(95))
        got = m.between("2025-11", "2026-10", "ebitda")
        self.assertEqual((got["v"], got["of"], got["mixed"]), (25 + 600, [("okt", 1), ("jahr", 1), ("okt25", -1)], True))

    def test_a_statement_alone_and_a_year_from_july(self):
        """No trial balance: the business year so far begins where the longest stretch of the income statement does, or as the user said."""
        bwa = "Betriebswirtschaftliche Auswertung Oktober 2026\nWirtschaftsjahr 01.07.2026 - 30.06.2027\nBezeichnung;%s;%s\nUmsatzerlöse;%s;%s\nRohertrag;%s;%s\nGesamtkosten;0,00;0,00\nBetriebsergebnis;%s;%s\n"
        add = lambda title, name, a, b, one="Oktober 2026", far="Juli 2026 - Oktober 2026": self.books.add("firma", name, (bwa % ((one, far) + (a, b) * 3)).replace("Wirtschaftsjahr 01.07.2026 - 30.06.2027\n", title).encode())["id"]
        add("Wirtschaftsjahr 01.07.2026 - 30.06.2027\n", "a.csv", "1,00", "4,00")
        f = self.books.figures("firma")
        self.assertEqual((f["from"], f["to"], f["flows"]["revenue"]["v"], self.books.figures("firma", span="month")["flows"]["revenue"]["v"]), ("2026-07", "2026-10", 400, 100))
        self.books.arrange("firma", begins=8)
        self.assertEqual((self.books.figures("firma")["from"], self.books.figures("firma")["flows"]["revenue"]), ("2026-08", None))          # (as the user said; what no file says is unknown)
        self.books.arrange("firma", begins=0)
        # the next year's, with this year beside it and cells nobody can read: hides none of what the one of this year says -- where the two agree on
        # the rest; else nobody knows (never the revenue of one beside the gross profit of the other)
        for revenue, want in (("4,00", (400, 400, 400)), ("5,00", (500, None, None))):
            later = self.books.add("firma", "b%s.csv" % revenue, (bwa % ("Juli 2027 - Oktober 2027", "Juli 2026 - Oktober 2026", "9,00", revenue, "9,00", "xx", "9,00", "xx")).replace("30.06.2027", "30.06.2028").replace("01.07.2026", "01.07.2027")
                                   .replace("Auswertung Oktober 2026", "Auswertung Oktober 2027").encode())["id"]
            f = self.books.figures("firma", "2026-10")
            self.assertEqual(tuple(f["flows"][k] and f["flows"][k]["v"] for k in ("revenue", "gross", "ebitda")), want)
            self.assertEqual(f["flows"]["revenue"]["of"], [(later, 1)])
            self.assertEqual(B.figures_view(f)["shares"]["gross_margin"][0], 100.0 if want[1] else None)

    def test_where_the_year_begins_without_a_trial_balance(self):
        """A month only an income statement says: the year of the trial balance before it where that is the same year still, not a quarter's or any
        twelve months', not a short year's that is over -- and named as assumed wherever nobody says it."""
        def begin(columns=(), lists=(), to="2026-10"):
            m = K.Months()
            for lo in columns:
                m.add(lo, to, "bwa", "a", {})
            return self.books._year_so_far("firma", to, m, {hi: ({"sum": {"from": lo, "to": hi}}, {}) for lo, hi in lists})
        for want, *given in (
                (("2026-01", True),), (("2026-01", True), ["2026-10"]), (("2025-11", True), ["2025-11"]), (("2026-04", True), ["2026-10", "2025-11", "2026-08", "2026-04", "2024-01"]),
                # the trial balance before it: the same year still
                (("2026-01", False), ["2026-08"], [("2026-01", "2026-09")]), (("2026-07", False), [], [("2026-07", "2026-09")]), (("2026-07", False), ["2026-01"], [("2026-07", "2026-09")]),
                (("2025-07", False), ["2025-07", "2026-01"], [("2025-07", "2025-12")], "2026-03"), (("2025-07", True), [], [("2025-07", "2025-11")], "2026-01"),
                # ... or a whole one before: the next begins with the same month
                (("2026-01", False), [], [("2025-01", "2025-12")]), (("2026-07", False), [], [("2025-07", "2026-06"), ("2025-07", "2026-03")]),
                # a short year that is over (founded in October), one not at its end long ago
                (("2026-01", True), ["2026-01"], [("2025-10", "2025-12")], "2026-03"), (("2026-01", True), ["2026-01"], [("2025-11", "2025-12")], "2026-03"), (("2026-01", True), [], [("2025-07", "2026-03")][:0]),
                (("2026-01", True), [], [("2025-04", "2025-09")]),
                # December: the quarter and the half-year beside the whole year; a year from July at its end
                (("2025-01", True), ["2025-12", "2025-10", "2025-01"], [], "2025-12"), (("2025-01", True), ["2025-07", "2025-01"], [], "2025-12"), (("2025-07", True), ["2026-04", "2025-07"], [], "2026-06")):
            self.assertEqual(begin(*given), want, given)
        self.books.arrange("firma", begins=9)
        self.assertEqual(begin([], [("2026-07", "2026-09")]), ("2026-09", False))

    def test_the_year_after_a_short_one(self):
        """Founded in October, a short year; then only a statement up to March: the year so far is January to March, not the short year with it."""
        self.books.add("firma", "a.csv", "Summen- und Saldenliste Rumpfgeschäftsjahr 01.10.2025 - 31.12.2025\nKonto;Bezeichnung;Saldo\n0800;Gezeichnetes Kapital;-100,00\n1200;Bank;400,00\n8400;Umsatzerlöse;-300,00\n".encode())
        self.books.add("firma", "b.csv", "Betriebswirtschaftliche Auswertung März 2026\nBezeichnung;März 2026;Januar 2026 - März 2026\nUmsatzerlöse;10,00;30,00\nRohertrag;10,00;30,00\nGesamtkosten;0,00;0,00\nBetriebsergebnis;10,00;30,00\n".encode())
        f = B.figures_view(self.books.figures("firma"))
        self.assertEqual((f["from"], f["to"], f["assumed"], f["flows"]["revenue"]["v"]), ("2026-01", "2026-03", True, 30.0))
        self.assertEqual(self.books.figures("firma", "2025-12")["flows"]["revenue"]["v"], 30000)

    def test_a_damaged_file(self):
        """The newest file is damaged on the disk: its month is unknown, everything the others say stands."""
        sep = self.susa("September 2026", ("0800", "Gezeichnetes Kapital", "-100,00"), ("1200", "Bank", "150,00"), ("8400", "Umsatzerlöse", "-50,00"))
        okt = self.susa("Oktober 2026", ("0800", "Gezeichnetes Kapital", "-100,00"), ("1200", "Bank", "160,00"), ("8400", "Umsatzerlöse", "-60,00"))
        bwa = self.books.add("firma", "b.csv", "Betriebswirtschaftliche Auswertung November 2026\nBezeichnung;November 2026\nUmsatzerlöse;7,00\nRohertrag;7,00\nGesamtkosten;0,00\nBetriebsergebnis;7,00\n".encode())["id"]
        self.assertEqual(self.books.figures("firma")["months"], ["2026-11", "2026-10", "2026-09"])
        for left, gone in ((["2026-10", "2026-09"], bwa), (["2026-09"], okt), (None, sep)):
            for x in ("json", "read.json"):
                with open(os.path.join(self.books.store.data_dir, "accounting", "%s.%s.enc" % (gone, x)), "r+b") as f:
                    f.seek(40); f.write(b"\0" * 20)
            self.books.store._cache.clear()
            f = self.books.figures("firma")
            self.assertEqual((f and f["months"], f and f["flows"]["revenue"]["v"], self.books.ebitda("firma")), (left, left and {2: 6000, 1: 5000}[len(left)], None))

    def test_a_year_that_was_moved(self):
        """A short business year before the one that begins in July: twelve months are twelve months, whatever the user says of now."""
        self.books.arrange("firma", begins=7, chart="SKR03")
        rows = lambda n: [("1200", "Bank", "%d,00" % (100 * n + 100)), ("0800", "Gezeichnetes Kapital", "-100,00"), ("8400", "Umsatzerlöse", "-%d,00" % (100 * n))]
        for title, n in (("Wirtschaftsjahr 01.01.2026 - 30.06.2026", 6), ("01.07.2026 - 31.12.2026", 6)):
            self.books.add("firma", "SuSa.csv", ("Summen- und Saldenliste %s\nKonto;Bezeichnung;Saldo\n%s" % (title, "".join("%s;%s;%s\n" % x for x in rows(n)))).encode())
        got = self.books.ebitda("firma")
        self.assertEqual((got["v"], got["from"], got["to"], got["ready"]), (120000, "2026-01", "2026-12", True))

    def test_when_the_ebitda_is_ready(self):
        """As a source for the company's value: not while the start of the year is only assumed, nor where a part of it is out of a statement that leaves
        out what is neutral -- the amount stands there all the same, with the reason."""
        lines = lambda n: (("0800", "Gezeichnetes Kapital", "-100,00"), ("1200", "Bank", "%d,00" % (100 + n)), ("8400", "Umsatzerlöse", "-%d,00" % n))
        ready = lambda: (lambda x: (x["v"], x["ready"], x["mixed"], x["assumed"]))(self.books.ebitda("firma"))
        a = self.susa("Dezember 2025", *lines(120))
        self.assertEqual(ready(), (12000, True, False, False))
        self.books.remove(a)
        a = self.books.add("firma", "a.csv", ("Summen- und Saldenliste Dezember 2025\nKonto;Bezeichnung;Saldo\n" + "".join("%s;%s;%s\n" % x for x in lines(120))).encode())["id"]
        self.assertEqual(ready(), (12000, False, False, True))
        self.books.arrange("firma", begins=1)
        self.assertEqual(ready(), (12000, True, False, False))
        self.books.remove(a)
        self.susa("September 2025", *lines(90))
        self.books.add("firma", "b.csv", "Betriebswirtschaftliche Auswertung Dezember 2025\nBezeichnung;Oktober 2025 - Dezember 2025\nUmsatzerlöse;30,00\nRohertrag;30,00\nGesamtkosten;0,00\nBetriebsergebnis;30,00\n".encode())
        self.assertEqual(ready(), (12000, False, True, False))

    def test_shares_and_multiples(self):
        self.assertEqual([K.margin(*x) for x in ((1, 3), (-1, 4), (0, 5), (1, 0), (1, -5), (None, 5), (5, None))], [33.3, -25.0, 0.0, None, None, None, None])
        self.assertEqual([K.times(*x) for x in ((350, 100), (-1, 100), (0, 100), (100, 0), (100, -5), (None, 1), (1, None))], [3.5, None, None, None, None, None, None])

    def test_what_is_open(self):
        """An account without an item, a line still to be looked at, a list that does not balance: said beside the figure that rests on it. No figure
        out of a list whose chart of accounts nobody knows."""
        a = self.susa("Oktober 2026", ("1200", "Bank", "100,00"), ("5900", "Umlage Sonderprojekt", "7,00"), ("4120", "Gehälter", "50,00"), ("4210", "Miete", "xx"), ("4240", "Gas, Strom, Wasser", "1,00"), ("8400", "Umsatzerlöse", "-150,00"))
        f = self.books.figures("firma")
        self.assertEqual({k: f["files"][a][k] for k in ("open", "loose", "off", "assumed", "kind")}, {"open": 1, "loose": 1, "off": 800, "assumed": False, "kind": "susa"})
        self.susa("Oktober 2026", ("1", "Eins", "5,00"), ("2", "Zwei", "-5,00"), area="andere")
        self.assertEqual(B.figures_view(f)["files"][a]["off"], 8.0)          # (the page and the assistant: euros)
        self.assertIsNone(self.books.figures("andere"))
        self.assertIsNone(self.books.figures("keine"))


def stretches(joined, a, b):
    """Whether whole stretches of the one kind and of the other lead from a to b, one after the other (by the ends each joins)."""
    there = {a}
    for x in sorted(set().union(*({a, b, *of} for of in joined))):
        if x in there and x < b:
            there |= {y for join in joined for y in join if x < y <= b and x in join and join[x] == join[y]}
    return b in there


class Random(Files):
    def test_random_neutral(self):
        """Any statements of three years, what is neutral of each month a digit of its own: an EBITDA of a stretch holds each of its months once, what
        is neutral of a month wholly or not at all, of no other month -- and is there exactly where whole stretches lead."""
        for seed in F.fuzz_seeds("Kennzahlen gemischt", found=F.FOUND_ACCOUNTING):
            rnd, m, join = random.Random(seed), K.Months(), {"susa": {}, "bwa": {}}
            first, n = NO("2024-01"), 36
            work = [rnd.randint(-500, 500) << n for _ in range(n)]
            for _ in range(rnd.randint(1, 14)):
                kind, a = rnd.choice(("susa", "bwa")), rnd.randrange(n)
                b = min(n, a - a % 12 + rnd.randint(1, 12)) if rnd.random() < 0.7 else rnd.randint(a + 1, n)
                a = a - a % 12 if rnd.random() < 0.7 else a
                if a >= b:
                    continue
                own = sum(work[a:b])
                m.add(YM(first + a), YM(first + b - 1), kind, "%d-%d" % (a, b), {"ebitda": {"ebitda": own + (sum(1 << i for i in range(a, b)) if kind == "susa" else 0)}})
                of = join[kind]
                old, new = of.setdefault(first + a, first + a), of.setdefault(first + b, first + b)
                join[kind] = {k: new if v == old else v for k, v in of.items()}
            for _ in range(12):
                a = rnd.randrange(n); b = rnd.randint(a + 1, n)
                got, say = m.between(YM(first + a), YM(first + b - 1), "ebitda"), "seed %d, %d to %d" % (seed, a, b)
                self.assertEqual(got is not None, stretches(list(join.values()), first + a, first + b), say)
                if got:
                    extra = got["v"] - sum(work[a:b])
                    inside = sum(1 << i for i in range(a, b))
                    self.assertEqual((extra & ~inside, extra >= 0), (0, True), say)
                    if not got["mixed"]:
                        self.assertEqual(extra, inside if got["kind"] == "susa" else 0, say)

    def test_random_figures(self):
        """Any files of two or three years -- trial balances and statements, some missing --: every stretch, every figure and its parts to the cent;
        unknown exactly where the months are not joined by any files."""
        for seed in F.fuzz_seeds("Kennzahlen", found=F.FOUND_ACCOUNTING):
            rnd = random.Random(seed)
            books, years, before = self.fresh("r%d" % seed), {}, None
            for y in range(2027 - rnd.randint(1, 3), 2027):
                years[y] = before = W.Company(rnd.randint(0, 9999), y, before=before)
            joined = {k: {} for k in ("susa", "any", "bwa")}          # which months' ends the files join (union-find, by itself)

            def root(of, n):
                while of.setdefault(n, n) != n:
                    n = of[n]
                return n
            chart, lists = rnd.choice(["SKR03", "SKR04"]), {}
            books.arrange("firma", chart=chart)
            for y, co in years.items():
                for m in sorted(rnd.sample(range(1, 13), rnd.randint(0, 5))):
                    rows, _ = W.trial_balance(co, m, rnd, chart=chart, bal="signed", opening="signed")
                    books.add("firma", "SuSa %d-%02d.csv" % (y, m), W.as_csv(rows))
                    lists[YM(y * 12 + m - 1)] = co
                    for of in (joined["susa"], joined["any"]):
                        of[root(of, y * 12)] = root(of, y * 12 + m)
                for m in sorted(rnd.sample(range(1, 13), rnd.randint(0, 2))):
                    rows, truth = W.income_statement(co, m, years.get(y - 1), percent=rnd.random() < 0.5, own=rnd.random() < 0.5)
                    books.add("firma", "BWA %d-%02d.csv" % (y, m), W.as_csv(rows))
                    for a, b in truth:
                        for of in (joined["bwa"], joined["any"]):
                            of[root(of, NO(a))] = root(of, NO(b) + 1)
            f = books.figures("firma")
            if f is None:
                self.assertEqual(joined["any"], {}, "seed %d" % seed)
                continue
            for to in rnd.sample(f["months"], min(3, len(f["months"]))):
                for span in ("year", "month", "12"):
                    f, say = books.figures("firma", to, span), "seed %d, %s %s" % (seed, to, span)
                    self.assertEqual(f["from"], {"year": to[:5] + "01", "month": to, "12": YM(NO(to) - 11)}[span], say)
                    for k in K.FLOWS:
                        now = f["flows"][k]
                        for got, lo, hi in [(now, f["from"], to)] + ([(now["prev"], YM(NO(f["from"]) - 12), YM(NO(to) - 12))] if now else []) + ([(f["year"], YM(NO(to) - 11), to)] if k == "ebitda" else []):
                            there = [root(of, NO(lo)) == root(of, NO(hi) + 1) if NO(lo) in of and NO(hi) + 1 in of else False for of in joined.values()]
                            if got is None:
                                whole = [{n: root(of, n) for n in list(of)} for of in (joined["susa"], joined["bwa"])]
                                self.assertFalse(there[1] and (k != "ebitda" or stretches(whole, NO(lo), NO(hi) + 1)), (say, k, lo, hi))
                                continue
                            self.assertTrue(there[1], (say, k, lo, hi))
                            self.assertEqual((got["v"], sum(got["parts"].values())), (by_entries(years, lo, hi)[k],) * 2, (say, k, lo, hi))
                            self.assertEqual(got["kind"] == "susa" and not got["mixed"], there[0], (say, k, lo, hi))
                            self.assertEqual({x for x, _ in got["of"]} - set(f["files"]), set(), say)
                    self.assertEqual({k: x["v"] for k, x in f["stocks"].items() if k != "total"}, on_the_day(lists[to], int(to[5:])) if to in lists else {}, say)
                    last = next((m for m in (YM(NO(to) - 12), "%d-12" % (int(to[:4]) - 1)) if m in lists), "")
                    if to in lists:
                        self.assertEqual((f["last"], {k: x["prev"] for k, x in f["stocks"].items() if k != "total"}), (last, on_the_day(lists[last], int(last[5:])) if last else dict.fromkeys(K.STOCKS)), say)
                    json.dumps(B.figures_view(f), allow_nan=False)


if __name__ == "__main__":
    unittest.main()
