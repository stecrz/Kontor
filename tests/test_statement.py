"""Balance sheet and income statement out of a trial balance (statement.py, skr.post_of): every account under the item it belongs to in its
chart of accounts, both sides equal to the cent, and every deviation explained to the cent -- against the made-up company's own entries
(accounting_worlds.py) and against tables worked out by hand."""
import json
import os
import random
import shutil
import sys
import tempfile
import unittest
from datetime import date

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
__import__("program")  # the program's parts on the path (src/<area>/), also when run alone
import accounting as B          # noqa: E402
import accounting_files as A    # noqa: E402
import accounting_worlds as W   # noqa: E402
import fixtures as F            # noqa: E402
import core                     # noqa: E402
import report                   # noqa: E402
import skr                      # noqa: E402
import statement as S           # noqa: E402
import table_text as X          # noqa: E402

FOUND = F.FOUND_ACCOUNTING
# the made-up ledger's words for an item, where they are not the program's own
ITEM = {"bank_debt": "loans_bank", "carried": "retained", "staff": "personnel", "other_costs": "other_expense", "operating_taxes": "other_tax", "interest_paid": "interest_expense",
        "interest_earned": "interest_income", "other_operating": "other_income", "other_debt": "payables_other", "other_assets": "receivables_other"}


def a_list(*lines, unsure=(), personal=(), chart="SKR03") -> dict:
    """A trial balance as it was read: (account, name, balance in euros, debit positive)."""
    row = lambda e: {"no": e[0], "name": e[1], "b": round(e[2] * 100)}
    return {"kind": "susa", "lines": [row(e) for e in lines], "personal": [row(e) for e in personal], "unsure": [{"src": "1:%d" % i, "no": n, "why": "figure"} for i, n in enumerate(unsure)], "chart": chart, "digits": 4}


def posts(st: dict) -> dict:
    return {k: v / 100 for k, v in st["posts"].items() if v}


def books_say(co: "W.Company", month: int) -> dict:
    """What each item is by the company's entries, in cents, in its own direction."""
    bal, want = co.balances(month), {}
    vat = bal.get("vat", 0) + bal.get("input_tax", 0)
    for k, v in bal.items():
        p = ITEM.get(W.BY[k][5], W.BY[k][5])
        if p == "vat":
            p = "receivables_other" if vat >= 0 else "payables_other"
        if p == "cash" and k.startswith("bank") and v < 0:
            p = "loans_bank"
        want[p] = want.get(p, 0) + v * S.SIDES[skr.POSTS[p]]
    return {k: v for k, v in want.items() if v}


class Charts(unittest.TestCase):
    KNOWN = {"SKR03": {"0027": "intangible", "0210": "tangible", "0320": "tangible", "0520": "financial", "0630": "loans_bank", "0800": "capital", "0860": "retained", "0868": "retained",
                       "0820": "capital", "0830": "receivables_other", "0839": "receivables_other", "0840": "reserves", "0963": "provisions", "0968": "tax_liability", "0969": "provisions", "1520": "receivables_other", "1660": "payables",
                       "1665": "payables_partners", "1670": "payables_partners", "1675": "payables_partners", "1695": "payables_other", "1722": "advances", "1728": "payables_other", "2430": "write_current", "2440": "write_current", "2441": "write_current", "2450": "other_expense",
                       "0970": "provisions", "0980": "prepaid", "0990": "deferred", "1000": "cash", "1200": "bank", "1360": "cash", "1400": "receivables", "1406": "receivables", "1518": "stock",
                       "1525": "receivables_other", "1571": "vat", "1576": "vat", "1590": "clearing", "1600": "payables", "1718": "advances", "1740": "payables_other", "1776": "vat", "1780": "vat",
                       "1800": "partners", "2100": "interest_expense", "2200": "income_tax", "2310": "other_expense", "2650": "interest_income", "2742": "other_income", "2860": "retained", "3400": "material", "3736": "material", "3960": "material",
                       "3980": "stock", "4100": "personnel", "4120": "personnel", "4138": "personnel", "4210": "other_expense", "4320": "income_tax", "4360": "other_expense", "4510": "other_tax", "4530": "other_expense",
                       "4822": "depreciation", "4830": "depreciation", "4855": "depreciation", "4950": "other_expense", "7140": "stock", "8100": "revenue", "8400": "revenue", "8736": "revenue",
                       "8960": "stock_change", "8990": "own_work", "9000": "", "9008": "", "5900": ""},
             "SKR04": {"1298": "receivables_other", "1370": "clearing", "1377": "vat", "1378": "receivables_other", "1390": "receivables_other", "1396": "vat", "3060": "provisions", "3065": "tax_liability", "3510": "payables_partners",
                       "6260": "depreciation", "6270": "write_current", "6280": "write_current", "6290": "write_current", "6291": "write_current", "6300": "other_expense",
                       "0135": "intangible", "0215": "tangible", "0520": "tangible", "0820": "financial", "1140": "stock", "1200": "receivables", "1350": "receivables_other", "1406": "vat", "1460": "cash", "1600": "cash",
                       "1800": "bank", "1900": "prepaid", "2100": "partners", "2900": "capital", "2920": "reserves", "2970": "retained", "3020": "provisions", "3150": "loans_bank", "3272": "advances", "3300": "payables",
                       "3720": "payables_other", "3806": "vat", "3820": "vat", "3900": "deferred", "4400": "revenue", "4736": "revenue", "4800": "stock_change", "4820": "own_work", "4830": "other_income", "4947": "other_income", "5400": "material",
                       "5880": "material", "6020": "personnel", "6110": "personnel", "6220": "depreciation", "6310": "other_expense", "6400": "other_expense", "6825": "other_expense", "7010": "invest_income", "7100": "interest_income",
                       "7310": "interest_expense", "7600": "income_tax", "7610": "income_tax", "7685": "other_tax", "9000": "", "8000": ""}}

    def test_well_known_accounts(self):
        for chart, known in self.KNOWN.items():
            self.assertEqual({no: skr.post_of(chart, no) for no in known}, known, chart)
        for chart, four in (("", "1200"), ("SKR49", "1200"), ("SKR03", ""), ("SKR03", "12a0")):
            self.assertEqual(skr.post_of(chart, four), "", (chart, four))

    def test_every_account_has_one_place(self):
        """The stretches rise, name only items there are, and cover every number; the made-up companies' accounts lie where the entries say."""
        for chart, (starts, items) in skr._ITEMS.items():
            self.assertEqual(starts, sorted(set(starts)), chart)
            self.assertLessEqual({i for i in items if i}, set(skr.POSTS) | set(skr.SIDED), chart)
            for n in range(10000):
                self.assertIn(skr.post_of(chart, "%04d" % n), set(skr.POSTS) | set(skr.SIDED) | {""})
        laid = [i for g in (S.ASSETS, S.CLAIMS, S.INCOME) for _, items in g for i in items]
        self.assertEqual(sorted(laid), sorted(list(skr.POSTS) + ["result"]))                   # each item stands on the page exactly once
        for groups, side in ((S.ASSETS, "a"), (S.CLAIMS, "el"), (S.INCOME, "p")):
            self.assertTrue(all(i == "result" or skr.POSTS[i] in side for _, items in groups for i in items), side)


class ByHand(unittest.TestCase):
    LINES = [("0320", "Pkw", 30000.0), ("0800", "Gezeichnetes Kapital", -25000.0), ("0860", "Gewinnvortrag", -8000.0), ("0970", "Sonstige Rückstellungen", -4000.0), ("1200", "Bank", 21000.5),
             ("1210", "Bank 2", -6000.5), ("1400", "Forderungen", 11900.0), ("1576", "Vorsteuer", 1900.0), ("1600", "Verbindlichkeiten", -9520.0), ("1776", "Umsatzsteuer", -5700.0), ("3980", "Bestand Waren", 7000.0),
             ("3400", "Wareneingang", 10000.0), ("4120", "Gehälter", 9000.0), ("4210", "Miete", 3000.0), ("4510", "Kfz-Steuer", 120.0), ("4830", "Abschreibungen", 1500.0), ("2110", "Zinsen", 300.0),
             ("2200", "Körperschaftsteuer", 1000.0), ("8400", "Erlöse", -38000.0), ("2650", "Zinserträge", -500.0)]

    def test_worked_out_by_hand(self):
        st = S.build(a_list(*self.LINES), "SKR03", 4)
        self.assertEqual(posts(st), {"tangible": 30000, "capital": 25000, "retained": 8000, "provisions": 4000, "cash": 21000.5, "loans_bank": 6000.5, "receivables": 11900, "payables": 9520,
                                     "payables_other": 3800, "stock": 7000, "material": -10000, "personnel": -9000, "other_expense": -3000, "other_tax": -120, "depreciation": -1500,
                                     "interest_expense": -300, "income_tax": -1000, "revenue": 38000, "interest_income": 500})
        self.assertEqual((st["result"], st["assets"], st["equity"], st["liabilities"], st["diff"]), (1358000, 6990050, 4658000, 2332050, 0))
        self.assertEqual(S.subtotals(st), {"gross": 2800000, "operating": 1450000, "after_tax": 1370000, "result": 1358000})
        self.assertEqual((st["off"], st["loose"], st["open"]), ({"debit_credit": 0, "loose": 0, "carried": 0}, [], 0))

    def test_each_deviation_has_its_reason(self):
        """An account the chart leaves free, one of class 9 that does not cancel out, a list that does not balance: together the difference."""
        st = S.build(a_list(*self.LINES, ("5900", "Projekt", 70.0), ("9000", "Vortrag", -40.0), ("9008", "Vortrag Debitoren", 15.0), unsure=["1000"]), "SKR03", 4)
        self.assertEqual((st["diff"], st["off"]), (0, {"debit_credit": 4500, "loose": -7000, "carried": 2500}))
        self.assertEqual(([a["no"] for a in st["loose"]], st["open"]), (["5900"], 1))
        st = S.build(a_list(*self.LINES[1:]), "SKR03", 4)
        self.assertEqual((st["diff"], sum(st["off"].values())), (-3000000, -3000000))

    def test_the_side_a_balance_says(self):
        """Taxes on turnover and clearing accounts each together, a bank account by itself."""
        st = S.build(a_list(("1576", "Vorsteuer", 900.0), ("1776", "Umsatzsteuer", -400.0), ("1780", "Vorauszahlungen", 100.0), ("1590", "Durchlaufend", -50.0), ("1792", "Verrechnung", 30.0),
                            ("1200", "Bank", 10.0), ("1210", "Bank 2", -10.0), ("1220", "Bank 3", 0.0)), "SKR03", 4)
        self.assertEqual(posts(st), {"receivables_other": 600, "payables_other": 20, "cash": 10, "loans_bank": 10})

    def test_beside_the_accounts(self):
        """Each row less what stands on accounts: the banks agree and add nothing, a loan the books do not have shows, a partner's account is equity
        in the books. The rows add up to equity, net worth and what is between them."""
        st = S.build(a_list(*self.LINES), "SKR03", 4)
        got = S.beside(st, [("cash", 2000050), ("cash", -600050), ("transit", 100000), ("liabilities", -1000000), ("partner", -500000)])
        self.assertEqual({r["key"]: (r["books"], r["accounts"], r["n"], r["apart"]) for r in got["rows"]},
                         {"fixed": (3000000, 0, 0, 3000000), "stock": (700000, 0, 0, 700000), "receivables": (1190000, 0, 0, 1190000), "cash": (2100050, 2100050, 2, 0), "provisions": (-400000, 0, 0, -400000),
                          "payables": (-1332000, 0, 0, -1332000), "loans": (-600050, -1600050, 2, 1000000), "partners": (0, -500000, 1, 500000)})
        self.assertEqual((got["books"], got["accounts"], got["apart"]), (st["equity"], 0, st["equity"]))
        unknown = S.beside(st, [("cash", None), ("cash", 5), ("securities", 100)])
        self.assertEqual([(r["key"], r["accounts"], r["apart"]) for r in unknown["rows"] if r["key"] in ("cash", "financial", "stock")], [("financial", 100, -100), ("stock", 0, 700000), ("cash", None, None)])
        self.assertEqual((unknown["books"], unknown["accounts"], unknown["apart"]), (st["equity"], None, None))
        nobody = S.beside(st, None)          # (nobody knows which accounts there are: not the same as none)
        self.assertEqual(({(r["accounts"], r["n"], r["apart"]) for r in nobody["rows"]}, nobody["accounts"], nobody["apart"], nobody["books"]), ({(None, 0, None)}, None, None, st["equity"]))
        less = S.beside(S.build(a_list(*self.LINES[1:]), "SKR03", 4), [])          # (a line missing: the rows still add up to what is said)
        self.assertEqual((less["rows"][-1]["key"], sum(r["books"] for r in less["rows"])), ("loose", less["books"]))

    def test_where_an_account_belongs(self):
        """What the books have as other debts -- a credit card, a deposit received -- stands against them, no loan; a partner's account only while the
        company owes it: a company's own claim (its capital account in another company) is a participation. So nothing of it is "without an account"."""
        account = lambda name, balance, kind="", uuid="u": core.Account(uuid=uuid, name=name, type=kind, balance=balance, group=False, indentation=0, currency="EUR")
        partners = {"cap"}
        want = {("Firmenkarte", "Kreditkarte", "cash"): "owed", ("Credit Card", "Girokonto", "cash"): "owed", ("Girokonto", "Girokonto", "cash"): "", ("Kautionen Mieter", "Darlehenskonto", "liabilities"): "owed",
                ("Kautionen Mieter", "", "receivables"): "", ("Bankdarlehen", "Darlehenskonto", "liabilities"): "", ("Verbindlichkeit Finanzamt", "", "liabilities"): "owed", ("Kautionen Sparkasse", "", "liabilities"): "owed",
                **{(name, "", "liabilities"): "" for name in ("Verbindlichkeiten Sparkasse", "Bankverbindlichkeiten", "Verbindlichkeiten gegenüber Kreditinstituten", "Darlehensverbindlichkeit Mustermann", "Schuldschein", "Kautionsdarlehen", "Darlehen Kautionsversicherung")}}
        self.assertEqual({k: report.owed_as(account(k[0], -5.0, k[1]), k[2], partners) for k in want}, want)
        self.assertEqual([report.owed_as(account("Kapitalkonto Tochter", v, uuid="cap"), role, partners) for v, role in ((-9.0, "liabilities"), (9.0, "participations"))], ["partner", ""])
        self.assertEqual(report.owed_as(account("Kreditkarte", -5.0, "Kreditkarte"), "cash", None), "")          # (at home nothing is held against books)
        st = S.build(a_list(("1200", "Bank", 5000.0), ("1730", "Kreditkartenabrechnung", -2000.0), ("1732", "Erhaltene Kautionen", -900.0), ("0630", "Bankdarlehen", -700.0), ("0510", "Beteiligungen", 1000.0),
                            ("0800", "Gezeichnetes Kapital", -2400.0)), "SKR03", 4)
        got = S.beside(st, [("cash", 500000), ("owed", -200000), ("owed", -90000), ("liabilities", -70000), ("participations", 100000)])
        self.assertEqual({r["key"]: (r["accounts"], r["apart"]) for r in got["rows"]}, {"financial": (100000, 0), "cash": (500000, 0), "payables": (-290000, 0), "loans": (-70000, 0)})

    def test_a_depot_nobody_knows_a_balance_of(self):
        """Known in March and today: September shows March's balance in Kontor's course of balances, named as such -- beside the books of September it is
        unknown."""
        depot = core.Account(uuid="d", name="Depot", type="Depot", balance=90000.0, portfolio=True, group=False, indentation=0, currency="EUR")
        def course(balance, seen, start=None, mm=None):
            kept = {}
            acc = core.Account(**dict(vars(depot), balance=balance))
            hist, _, _, before = report.balance_history(None, [acc], [(2026, m) for m in range(2, 13)], {k: {"d": v} for k, v in seen.items()}, {}, {"d": "balances"}, date(2026, 12, 5),
                                                        historie_mm={"d": mm or {}}, historie_mm_anfang={} if start is None else {"d": start}, kept=kept)
            return hist["d"]["2026-09"], before, [int(m[5:]) for m in kept.get("d", [])]
        self.assertEqual(course(90000.0, {"2026-03": 50000.0, "2026-07": 60000.0}), (60000.0, {"d": "2026-03"}, [2, 4, 5, 6, 8, 9, 10, 11]))
        # sold since, nothing in it today: September is no more known for that; without any balance before today neither
        self.assertEqual(course(0.0, {"2026-10": 500.0}), (500.0, {"d": "2026-10"}, [2, 3, 4, 5, 6, 7, 8, 9, 11]))
        self.assertEqual(course(0.0, {}), (0.0, {}, list(range(2, 12))))
        # MoneyMoney's own first record says what stood there before it
        self.assertEqual(course(90000.0, {}, 0.0, {"2026-08": 10.0, "2026-09": 20.0, "2026-10": 30.0, "2026-11": 40.0}), (20.0, {}, []))

    def test_the_figures_carry_it(self):
        """What the figures of a company say of its accounts for this: cards, deposits and partners by their rows, a depot's months without a balance of its
        own; nothing of it at home."""
        accounts = [F.acc("grp", "Gamma GbR", 0, "Kontengruppe", True), F.acc("giro", "Hausbank", 1, balance=1000.0), F.acc("card", "Firmenkarte", 1, "Kreditkarte", balance=-200.0),
                    F.acc("dep", "Kautionen Mieter", 1, "Darlehenskonto", balance=-90.0), F.acc("loan", "Verbindlichkeiten Sparkasse", 1, "Darlehenskonto", balance=-700.0),
                    F.acc("cap", "Kapitalkonto A", 1, "Darlehenskonto", balance=-50.0), F.acc("sub", "Kapitalkonto Tochter", 1, "Darlehenskonto", balance=80.0), F.acc("wp", "Depot", 1, "Depot", balance=300.0, portfolio=True)]
        led = core.Ledger(core.accounts_from_export(accounts), core.tx_from_export([F.tx("giro", date(2026, 1, 7), 1000.0, "Kunde", "Rechnung 1")]))
        for kind, owed, kept in (("company", {"card": "owed", "dep": "owed", "cap": "partner"}, True), ("private", {}, True)):
            area = {"id": "g", "name": "Gamma GbR", "kind": kind, "form": "asset_partnership" if kind == "company" else "private", "accounts": [F.uid("grp")]}
            config = core.merged_config({"areas": [area]})
            state = {"snapshots": {"2026-03": {F.uid("wp"): 250.0}}}
            b = core.bereiche_for(led, config)[0]
            rows = {r["id"]: r for r in report.build_dataset(led, config, state, date(2026, 6, 5), b, report.account_roles(led, config))["balance"]["rows"]}
            self.assertEqual({k: rows[F.uid(k)]["owed_as"] for k in ("giro", "card", "dep", "loan", "cap", "sub", "wp") if "owed_as" in rows[F.uid(k)]}, owed, kind)
            self.assertEqual([m for m in rows[F.uid("wp")].get("kept_months") or [] if m >= "2026-01"], ["2026-01", "2026-02", "2026-04", "2026-05"], kind)
            self.assertFalse(any("kept_months" in r for k, r in rows.items() if k != F.uid("wp")))

    def test_as_the_user_says(self):
        """An account the user placed stands there in every list of the company; "" (no chart known): only those."""
        own = {"5900": "stock", "1576": "receivables_other", "1210": "cash"}
        st = S.build(a_list(*self.LINES, ("5900", "Projekt", 70.0), ("0801", "Kapital", -70.0)), "SKR03", 4, own)
        self.assertEqual((posts(st)["stock"], posts(st)["receivables_other"], posts(st)["payables_other"], posts(st)["cash"], st["diff"]), (7070, 1900, 5700, 15000, 0))
        self.assertEqual({a["no"] for a in st["accounts"] if a["own"]}, set(own))
        st = S.build(a_list(*self.LINES, chart=""), "", 4, {"1200": "bank"})
        self.assertEqual((posts(st), len(st["loose"])), ({"cash": 21000.5}, len(self.LINES) - 1))
        self.assertEqual((st["diff"], sum(st["off"].values())), (2100050, 2100050))

    def test_customers_and_suppliers(self):
        """Their accounts are the detail of the collective ones -- never counted besides --, or stand in their place."""
        people = [("10000", "Kunde A", 12000.0), ("10010", "Kunde B", -100.0), ("70000", "Lieferant A", -9520.0)]
        st = S.build(a_list(*self.LINES, personal=people), "SKR03", 4)
        self.assertEqual((posts(st)["receivables"], posts(st)["payables"], st["people"], st["diff"]), (11900, 9520, {"use": "detail", "n": 3, "off": {}}, 0))
        st = S.build(a_list(*self.LINES, personal=people[:1] + people[2:]), "SKR03", 4)
        self.assertEqual((st["people"]["off"], st["diff"]), ({"receivables": -10000}, 0))
        without = [e for e in self.LINES if e[0] not in ("1400", "1600")]
        st = S.build(a_list(*without, personal=people), "SKR03", 4)
        self.assertEqual((posts(st)["receivables"], posts(st)["payables"], posts(st)["payables_other"], st["people"]["use"], st["diff"]), (12000, 9520, 3900, "instead", 0))

    def test_against_the_statement_of_values(self):
        proof = {"cols": [{"to": "2026-10"}, {"to": "2025-12"}], "lines": [{"no": "1200", "name": "Bank", "v": [2100050, 5]}, {"no": "1400", "name": "Forderungen", "v": [1190100, None]},
                                                                           {"no": "1600", "name": "Verbindlichkeiten", "v": [952000, None]}, {"no": "4711", "name": "Neu", "v": [500, None]}, {"no": "0320", "name": "Pkw", "v": [None, 7]}]}
        st = S.build(a_list(*self.LINES), "SKR03", 4)
        self.assertEqual(S.against(proof, "2026-10", st), [{"no": "1400", "name": "Forderungen", "proof": 1190100, "susa": 1190000, "by": 100}, {"no": "4711", "name": "Neu", "proof": 500, "susa": None, "by": 500}])
        self.assertIsNone(S.against(proof, "2026-09", st))


class Company(unittest.TestCase):
    """What the user says about a company's accounts, kept with its files (accounting.Books)."""

    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="kontor-statement-")
        self.addCleanup(shutil.rmtree, self.dir, ignore_errors=True)
        self.books = self.fresh("a")

    def fresh(self, name):
        os.makedirs(os.path.join(self.dir, name))
        return B.Books(F.new_store(os.path.join(self.dir, name)), None)

    def load(self, area="firma", month=10, seed=7, **how):
        rows, _ = W.trial_balance(W.Company(seed), month, random.Random(seed), **{"bal": "marked", "opening": "marked", **how})
        return self.books.of(self.books.add(area, "SuSa %d.csv" % month, W.as_csv(rows))["id"])

    def test_chart_and_items_kept(self):
        e = self.load()
        st = self.books.statement(e)
        self.assertEqual((st["chart"], st["chart_by"], st["diff"], posts(st)), ("SKR03", "names", 0, {k: v / 100 for k, v in books_say(W.Company(7), 10).items()}))
        self.books.arrange("firma", own={"4210": "personnel"})
        self.books.arrange("firma", own={"4240": "personnel", "1200": "bank"})
        self.assertEqual(self.books.areas(), {"firma": {"chart": "", "own": {"4210": "personnel", "4240": "personnel", "1200": "bank"}}})
        self.assertEqual(self.books.statement(e)["result"], st["result"])
        self.books.arrange("firma", own={"4240": None, "1200": None, "9999": None}, chart="SKR04")
        got = self.books.statement(e)
        self.assertEqual((got["chart"], got["chart_by"], self.books.areas()["firma"]["own"]), ("SKR04", "you", {"4210": "personnel"}))
        self.assertEqual(got["diff"], sum(got["off"].values()))
        self.books.arrange("firma", chart="", own={"4210": None})
        self.assertEqual((self.books.areas(), self.books.statement(e)), ({}, st))              # as it was
        for bad in ({"chart": "SKR99"}, {"own": {"4210": "gibt es nicht"}}, {"own": {"x": "stock"}}, {"own": {"1234567890": "stock"}}, {"own": {"0": "stock"}}, {"own": {"1200": 7}}, {"own": {"1200": "result"}}):
            self.assertRaises(B.Refused, self.books.arrange, "firma", **bad)
        self.assertEqual(self.books.areas(), {})

    def test_the_noughts_an_excel_file_loses(self):
        """27 in an Excel file is 0027 in a CSV: one account, assigned once."""
        rows, _ = W.trial_balance(W.Company(7), 9, random.Random(7), bal="marked", opening="marked")
        csv, excel = self.load(), self.books.of(self.books.add("firma", "SuSa 9.xlsx", W.as_excel(rows))["id"])
        no = next(e["no"] for e in self.books.read(csv["id"])["lines"] if str(e["no"]).startswith("00"))
        self.books.arrange("firma", own={no: "tangible"})
        self.assertEqual(self.books.areas()["firma"]["own"], {no.lstrip("0"): "tangible"})
        for e in (csv, excel):
            a = next(a for a in self.books.statement(e)["accounts"] if a["no"] == no)
            self.assertEqual((a["post"], a["own"]), ("tangible", True))
        self.books.arrange("firma", own={no.lstrip("0"): None})
        self.assertEqual(self.books.areas(), {})

    def test_which_file_counts(self):
        """The last loaded of a month, the newest month first; of the other company nothing."""
        first, sep, other = self.load(), self.load(month=9), self.load("andere", month=11)
        again = self.load(month=10, seed=8)
        self.assertEqual([x["id"] for x in self.books.counting("firma")], [again["id"], sep["id"]])
        self.assertEqual([x["id"] for x in self.books.counting("andere")], [other["id"]])
        self.books.remove(again["id"])
        self.assertEqual([x["id"] for x in self.books.counting("firma")], [first["id"], sep["id"]])

    def test_a_file_with_an_open_question_hides_none(self):
        """Nothing of a file counts while a question about the whole list is open: the one loaded before stays -- alone, it is what is shown, and why."""
        two = "Summen- und Saldenliste Januar - Oktober 2026\nKonto;Bezeichnung;Saldo A;Saldo B\n1200;Bank;5,00;7,00\n1400;Forderungen;4,00;3,00\n8400;Erlöse;-9,00;-10,00\n"
        first = self.books.add("firma", "a.csv", two.replace(";Saldo A;Saldo B", ";Plan;Saldo").encode())
        asks = self.books.add("firma", "b.csv", two.encode())
        self.assertEqual([x["id"] for x in self.books.counting("firma")], [first["id"]])
        proof = "Wertenachweis zur Bilanz zum 31.10.2026\nKonto;Bezeichnung;31.10.2026\n%d;Bank;7,00\n1400;Forderungen;3,00\n1600;Verbindlichkeiten;1,00\n"
        some = [self.books.add("firma", "w%d.csv" % i, (proof % i).encode())["id"] for i in (1200, 1210)]
        self.assertEqual({x["id"] for x in self.books.counting("firma", "proof")}, set(some))
        self.books.remove(first["id"])
        e = self.books.counting("firma")[0]
        self.assertEqual((e["id"], B.statement_view(e, self.books.statement(e))["nothing"]), (asks["id"], True))

    def damage(self, fid, *parts):
        for x in parts:
            with open(os.path.join(self.books.store.data_dir, "accounting", "%s.%s.enc" % (fid, x)), "r+b") as f:
                f.seek(40); f.write(b"\0" * 20)
        self.books.store._cache.clear()

    def test_the_one_that_is_shown(self):
        """Without a month asked for: the newest that says something -- a list of customers alone, or one with a question open, hides none --;
        one whose table is damaged counts no more, says so in the list, and the others stand as before."""
        shown = lambda to="": (lambda got: ([x["id"] for x in got[0]], got[1] and got[1]["id"]))(self.books.shown("firma", to))
        self.assertEqual(shown(), ([], None))
        aug, sep = self.load(month=8)["id"], self.load(month=9)["id"]
        people = self.books.add("firma", "Kunden.csv", "Summen- und Saldenliste Oktober 2026\nKonto;Bezeichnung;Saldo\n10001;Kunde A;5,00\n10002;Kunde B;7,00\n70001;Lieferant C;-3,00\n".encode())["id"]
        self.assertTrue(self.books.of(people)["sum"]["people"])
        self.assertEqual((shown(), shown("2026-10")[1], shown("2026-08")[1], shown("2026-07")[1]), (([people, sep, aug], sep), people, aug, sep))
        self.damage(sep, "read.json")                    # (only what it said: read anew)
        self.assertEqual(shown(), ([people, sep, aug], sep))
        self.damage(sep, "read.json", "json")
        self.assertEqual((shown("2026-09"), self.books.of(sep)["sum"].get("broken")), (([people, aug], aug), True))
        self.assertEqual((shown(), self.books.statement(self.books.of(sep))["accounts"], self.books.read(sep)), (([people, aug], aug), [], {}))
        for fid in (aug, people):
            self.damage(fid, "read.json", "json")
        self.assertEqual((shown(), shown()), (([], None),) * 2)

    def test_when_the_business_year_begins(self):
        """Said once for the company: every file of it is read anew, whatever each names itself stays; a period the user set for one file goes first."""
        text = "Summen- und Saldenliste %s\nKonto;Bezeichnung;Saldo\n1200;Bank;10,00\n0800;Gezeichnetes Kapital;-4,00\n8400;Umsatzerlöse;-6,00\n"
        a, b, c = (self.books.add(area, "a%d.csv" % i, (text % title).encode())["id"] for i, (area, title) in enumerate((("firma", "Oktober 2026"), ("firma", "01.09.2026 - 30.09.2026"), ("andere", "Oktober 2026"))))
        when = lambda: {e["id"]: (e["sum"]["from"], e["sum"]["to"], e["sum"]["assumed"]) for area in ("firma", "andere") for e in self.books.counting(area)}
        self.assertEqual(when(), {a: ("2026-01", "2026-10", True), b: ("2026-01", "2026-09", True), c: ("2026-01", "2026-10", True)})
        self.books.arrange("firma", begins=7)
        self.assertEqual(when(), {a: ("2026-07", "2026-10", False), b: ("2026-07", "2026-09", False), c: ("2026-01", "2026-10", True)})
        self.books.change(b, lo="2026-09", hi="2026-09")
        self.books.change(a, hi="2026-05")
        self.assertEqual(when(), {a: ("2025-07", "2026-05", False), b: ("2026-09", "2026-09", False), c: ("2026-01", "2026-10", True)})
        self.books.arrange("firma", chart="SKR03")
        self.assertEqual(self.books.areas()["firma"], {"chart": "SKR03", "own": {}, "begins": 7})
        for wrong in (13, -1, True, "7"):
            with self.assertRaises(B.Refused):
                self.books.arrange("firma", begins=wrong)
        self.books.arrange("firma", chart="", begins=0)
        self.assertEqual((self.books.areas(), when()[a]), ({}, ("2026-01", "2026-05", True)))

    def test_in_the_backup(self):
        self.load()
        self.books.arrange("firma", chart="SKR04", own={"4210": "personnel"})
        self.books.arrange("ohne datei", chart="SKR03")
        saved = json.loads(json.dumps(self.books.export()))
        self.assertTrue(B.backup_form(saved))
        other, put = self.fresh("b"), lambda name, save: save()
        other.arrange("ohne datei", chart="SKR04")
        self.assertEqual(other.take(saved, put), 1)
        self.assertEqual(other.areas(), {"firma": {"chart": "SKR04", "own": {"4210": "personnel"}}, "ohne datei": {"chart": "SKR04", "own": {}}})          # what is set here stays
        self.books.arrange("firma", begins=7)            # the same file is here already, its business year only in the backup: read anew with it
        here, text = self.fresh("c"), "Summen- und Saldenliste Oktober 2026\nKonto;Bezeichnung;Saldo\n1200;Bank;10,00\n0800;Gezeichnetes Kapital;-4,00\n8400;Umsatzerlöse;-6,00\n".encode()
        self.books.remove(self.books.entries()[0]["id"])
        fid = [b.add("firma", "a.csv", text)["id"] for b in (self.books, here)][1]
        self.assertEqual(here.of(fid)["sum"]["from"], "2026-01")
        self.assertEqual(here.take(json.loads(json.dumps(self.books.export())), put), 0)
        self.assertEqual((here.areas()["firma"]["begins"], here.counting("firma")[0]["sum"]["from"]), (7, "2026-07"))
        for bad in ({"firma": {"chart": "x"}}, {"firma": {"own": {"4210": "x"}}}, {"firma": {"own": [], "chart": ""}}, {"firma": {"own": {"0027": "stock"}}}, {"": {"chart": "SKR03"}}, {"firma": {"chart": "SKR03", "more": 1}}, [], {"firma": 7}):
            self.assertFalse(B.backup_form({**saved, "areas": bad}), bad)
        self.assertTrue(B.backup_form({"files": saved["files"]}))                             # one from before there was this

    def test_what_the_page_gets(self):
        e = self.load(personal=True)
        v = B.statement_view(e, self.books.statement(e))
        json.dumps(v, allow_nan=False)
        self.assertEqual((round(v["assets"] - v["claims"], 2), v["diff"], v["nothing"], v["people"]["use"]), (0, 0, False, "detail"))
        for k, rows in v["accounts"].items():
            self.assertEqual(round(sum(a["v"] for a in rows), 2), v["posts"][k], k)
        self.assertEqual(round(sum(v["sums"][g] for g, _ in S.ASSETS), 2), v["assets"])
        self.assertEqual(round(sum(v["sums"][g] for g, _ in S.CLAIMS), 2), v["claims"])
        self.assertEqual((v["steps"]["result"], v["posts"]["result"]), (v["result"], v["result"]))
        asked = self.books.of(self.books.add("firma", "SuSa Dezember 2026.csv", "Summen- und Saldenliste\nKonto;Bezeichnung;Saldo A;Saldo B\n1200;Bank;1,00;2,00\n1400;Forderungen;3,00;4,00\n8400;Erlöse;-4,00;-6,00\n".encode())["id"])
        self.assertTrue(B.statement_view(asked, self.books.statement(asked))["nothing"])


class Random(unittest.TestCase):
    def lost_noughts(self, rnd, say):
        """Class 0 without its nought beside accounts that begin the same way, some of just its amount: every account of a list that comes
        to nought is one, none a sum of others (311730129)."""
        front = sorted({rnd.randint(100, 989) for _ in range(rnd.randint(2, 6))})
        rows = [(str(n), rnd.choice((-1, 1)) * rnd.randint(1, 9 * 10 ** 6)) for n in front]
        rows += [("%s%d" % (n, rnd.randint(0, 9)), v if i == 0 or rnd.random() < 0.3 else rnd.randint(1, 9 * 10 ** 6)) for i, (n, v) in enumerate(rows) if i == 0 or rnd.random() < 0.6]
        rows = [("%s" % n, v) for n, v in rows if n not in ("1800", "4400", "6020", "2900")]
        rows += [("1800", abs(sum(v for _, v in rows)) + 10 ** 7), ("6020", 4 * 10 ** 6), ("4400", -9 * 10 ** 6)]
        rows += [("2900", -sum(v for _, v in rows))]
        text = "Muster GmbH\nSummen- und Saldenliste Oktober 2026\nKonto;Bezeichnung;Saldo\n" + "".join("%s;%s;%s%d,%02d\n" % (n, {"1800": "Bank", "6020": "Gehälter", "4400": "Erlöse 19 % USt", "2900": "Gezeichnetes Kapital"}.get(n, "Posten %d" % i), "-" if v < 0 else "", abs(v) // 100, abs(v) % 100) for i, (n, v) in enumerate(rows))
        r = A.read(X.read_csv(text.encode()))
        self.assertEqual(({e["no"]: e["b"] for e in r["lines"]}, r["unsure"]), (dict(rows), []), say)

    def test_random_statements_of_companies(self):
        """Any company, month, chart, length of numbers: every item is what its entries say, both sides equal. Then lines missing, accounts
        moved, the wrong chart: the two sides differ by exactly what is named."""
        for seed in F.fuzz_seeds("Bilanz und GuV", found=FOUND):
            rnd, say = random.Random(seed), "seed %d" % seed
            co, month, chart, digits = W.Company(rnd.randrange(10 ** 6), scale=rnd.choice([1, 1, 100])), rnd.randint(1, 12), rnd.choice(["SKR03", "SKR04"]), rnd.choice([4, 4, 5, 6, 8])
            rows, truth = W.trial_balance(co, month, rnd, chart=chart, digits=digits, personal=rnd.random() < 0.4, bal=rnd.choice(["marked", "signed", "pair"]), opening=rnd.choice(["marked", "pair"]))
            r = A.read(X.read_csv(W.as_csv(rows)) if rnd.random() < 0.6 else X.read_xlsx(W.as_excel(rows)))
            self.assertEqual((r["chart"], r["unsure"]), (chart, []), say)
            self.lost_noughts(random.Random("noughts %d" % seed), say)
            st = S.build(r, chart, r["digits"])
            self.assertEqual({k: v for k, v in st["posts"].items() if v}, books_say(co, month), say)
            self.assertEqual((st["diff"], st["loose"], st["people"]["off"]), (0, [], {}), say)
            self.assertEqual(st["result"], S.subtotals(st)["result"], say)
            self.assertEqual(st["result"], -sum(v for k, v in co.balances(month).items() if k in W.RESULT), say)
            # beside accounts that hold the company's money and its loan to the cent: apart is what no account shows, nothing twice
            b = co.balances(month)
            mine = [("cash", b.get(k, 0)) for k in ("bank", "bank2")] + [("transit", b.get("transit", 0) + b.get("cash", 0)), ("liabilities", b.get("loan", 0))]          # (a till is never a debt)
            got = S.beside(st, mine)
            self.assertEqual({r["key"]: r["apart"] for r in got["rows"] if r["key"] in ("cash", "loans") and r["apart"]}, {}, say)
            self.assertEqual(got["apart"], st["equity"] - sum(v for _, v in mine), say)
            # lines that do not count, accounts moved, the other chart: still explained to the cent
            left = [e for e in r["lines"] if rnd.random() < 0.8]
            gone = sum(e["b"] for e in r["lines"]) - sum(e["b"] for e in left)
            own = {str(e["no"]).lstrip("0"): rnd.choice(B.ITEMS) for e in rnd.sample(left, min(len(left), rnd.randint(0, 6)))}
            less = S.build(dict(r, lines=left, personal=[]), rnd.choice([chart, chart, "SKR03", "SKR04", ""]), r["digits"], own)
            self.assertEqual((less["diff"], less["off"]["debit_credit"]), (sum(less["off"].values()), -gone), say)
            self.assertEqual({a["no"].lstrip("0") for a in less["accounts"] if a["own"]}, set(own), say)
            odd = [(rnd.choice(["cash", "transit", "partner", "owed", "liabilities", "receivables", "securities", "term_investments", "real_estate", "tangibles", "participations", "other", "x"]),
                    None if rnd.random() < 0.05 else rnd.randint(-10 ** 9, 10 ** 9)) for _ in range(rnd.randint(0, 9))]
            got, all_known = S.beside(less, odd), None not in [v for _, v in odd]
            self.assertEqual((sum(r["books"] for r in got["rows"]), sum(r["n"] for r in got["rows"]), got["accounts"]), (less["equity"], len(odd), sum(v for _, v in odd) if all_known else None), say)
            self.assertEqual(sum(r["apart"] for r in got["rows"]) if all_known else None, got["apart"], say)
            for no, post in own.items():
                a = next(a for a in less["accounts"] if a["no"].lstrip("0") == no)
                self.assertIn(a["post"], skr.SIDED.get(post, (post,)), say)
            view = B.statement_view({"id": "0" * 16, "area": "a", "name": "x.csv", "at": "2026-11-05T10:00:00", "sum": {"from": "2026-01", "to": "2026-%02d" % month}}, dict(less, chart=chart, chart_by="you"))
            self.assertEqual(round(view["assets"] - view["claims"], 2), view["diff"], say)
            self.assertEqual({k: round(sum(a["v"] for a in v), 2) for k, v in view["accounts"].items()}, {k: view["posts"][k] for k in view["accounts"]}, say)


if __name__ == "__main__":
    unittest.main()
