"""A company's balance sheet and income statement out of its trial balance: every account under the item it belongs to (HGB §§ 266,
275), by its chart of accounts (skr) or as the user says, and what the two prove about each other.

Pure arithmetic on what accounting_files read: whole cents, nothing guessed -- an account nobody can place, and every line still to
be looked at, stands apart with its amount, and a deviation is named to the cent. No connection, no file."""
from __future__ import annotations

from typing import Any, Dict, Iterable, List, Optional, Tuple

import skr

SIDES = {"a": 1, "e": -1, "l": -1, "p": -1}              # an item's sign: assets positive in debit, all others in credit

# How the two are laid out: (the group, its items) in the order of the law. A group of one item is that item.
ASSETS = (("fixed", ("intangible", "tangible", "financial")), ("current", ("stock", "receivables", "receivables_group", "receivables_other", "securities", "cash")),
          ("prepaid", ("prepaid",)), ("tax_asset", ("tax_asset",)))
CLAIMS = (("equity", ("capital", "reserves", "retained", "partners", "result")), ("special", ("special",)), ("provisions", ("provisions",)),
          ("debts", ("bonds", "loans_bank", "advances", "payables", "payables_group", "payables_partners", "loans_other", "payables_other")),
          ("deferred", ("deferred",)), ("tax_liability", ("tax_liability",)))
# The income statement: the items, and after them what stands there so far.
INCOME = (("gross", ("revenue", "stock_change", "own_work", "material")),
          ("operating", ("other_income", "personnel", "depreciation", "write_current", "other_expense")),
          ("after_tax", ("invest_income", "interest_income", "write_financial", "interest_expense", "transfer", "income_tax")),
          ("result", ("other_tax",)))


# The balance sheet beside the company's accounts in MoneyMoney: (the row, its items, the positions of the accounts that hold the same).
# What has no such account -- stock, claims, provisions, what is owed to suppliers -- only the books know.
BESIDE = (("fixed", ("intangible", "tangible"), ("real_estate", "tangibles")), ("financial", ("financial", "securities"), ("participations", "securities")),
          ("stock", ("stock",), ()), ("receivables", ("receivables", "receivables_group", "receivables_other"), ("receivables",)),
          ("cash", ("cash",), ("cash", "term_investments")), ("prepaid", ("prepaid", "tax_asset"), ()), ("provisions", ("provisions",), ()),
          ("payables", ("advances", "payables", "payables_other"), ()), ("loans", ("bonds", "loans_bank", "loans_other", "payables_group"), ("liabilities",)),
          ("partners", ("payables_partners",), ()), ("rest", ("special", "deferred", "tax_liability"), ()))


def build(r: dict, chart: str, digits: int, own: Optional[Dict[str, str]] = None) -> dict:
    """The statement of one trial balance (accounting_files.read, "susa"), in cents:
    {"posts": {item: amount, in its own direction (a cost or a loss negative)}, "accounts": [{no, name, b, post, own}], "result", "assets",
     "equity" (with the result), "liabilities", "diff": assets - equity - liabilities, "off": what the difference consists of, "loose":
     [accounts without an item], "people": what customers and suppliers say (see _people), "open": lines still to be looked at}.
    own: {account without the noughts before it: item} the user set. chart "": only those."""
    own = own or {}
    people = r.get("personal") or []
    accounts = []
    for e in r["lines"]:                                 # (0027 stands as 27 in an Excel file: the same account)
        no = str(e["no"]).zfill(digits)
        mine = own.get(no.lstrip("0"))
        accounts.append({"no": no, "name": e["name"], "b": e["b"], "at": mine or skr.post_of(chart, skr.four(no, digits)), "own": mine is not None})
    general = sum(a["b"] for a in accounts)
    # Customers and suppliers: their accounts are the detail of the collective accounts -- or stand in their place, when the list only
    # balances with them. Never both.
    instead = bool(people) and general != 0 and general + sum(e["b"] for e in people) == 0
    if instead:                                          # (a customer paid too much is owed it, a supplier paid too much owes it)
        accounts += [{"no": str(e["no"]), "name": e["name"], "b": e["b"], "at": _person(str(e["no"]), e["b"]), "own": False, "person": True} for e in people]
    # Accounts that stand where their balance says: each bank by itself (a credit on one is no debit on another), clearing accounts
    # and the taxes on turnover each together.
    together: Dict[str, int] = {}
    for a in accounts:
        if a["at"] in ("clearing", "vat"):
            together[a["at"]] = together.get(a["at"], 0) + a["b"]
    posts: Dict[str, int] = {}
    loose: List[dict] = []
    carried: List[dict] = []                             # class 9: carried forward and statistics, together nought
    for a in accounts:
        at = a.pop("at")
        if at in skr.SIDED:
            a["by_side"] = at
            at = skr.SIDED[at][0 if (together[at] if at in together else a["b"]) >= 0 else 1]
        a["post"] = at if at in skr.POSTS else ""
        if a["post"]:
            posts[at] = posts.get(at, 0) + SIDES[skr.POSTS[at]] * a["b"]
        elif chart and skr.four(a["no"], digits)[:1] == "9":
            carried.append(a)
        else:
            loose.append(a)
    side = lambda s: sum(v for k, v in posts.items() if skr.POSTS[k] == s)
    result = side("p")
    assets, equity, debts = side("a"), side("e") + result, side("l")
    # assets - (equity + debts) = everything in the list - what has no item: each part named, so that the difference is explained to the cent
    return {"posts": posts, "accounts": accounts, "result": result, "assets": assets, "equity": equity, "liabilities": debts, "diff": assets - equity - debts,
            "off": {"debit_credit": sum(a["b"] for a in accounts), "loose": -sum(a["b"] for a in loose), "carried": -sum(a["b"] for a in carried)},
            "loose": loose, "people": _people(chart, digits, accounts, people, instead), "open": len(open_lines(r)) + r.get("more_unsure", 0)}


def _person(no: str, b: int) -> str:
    """Where a customer's or supplier's own account stands (DATEV: 1-6 at the front customers, 7-9 suppliers)."""
    return ("receivables" if b >= 0 else "payables_other") if no[0] in "123456" else ("payables" if b <= 0 else "receivables_other")


COLLECTIVE = {"SKR03": ("1400", "1600"), "SKR04": ("1200", "3300")}          # the accounts DATEV keeps out of the customers' and suppliers' own


def collective(chart: str, digits: int, accounts: List[dict], i: int) -> List[int]:
    """The balances of the collective account of the customers (i: 0) or the suppliers (1), debit positive; none: the list has no such account."""
    of = COLLECTIVE.get(chart)
    return [a["b"] for a in accounts if of and skr.four(a["no"], digits) == of[i] and a["no"].lstrip("0").rstrip("0") == of[i].rstrip("0")]


def _people(chart: str, digits: int, accounts: List[dict], people: List[dict], instead: bool) -> dict:
    """{"use": "" none | "detail" of the collective accounts | "instead" of them, "n", "off": {"receivables" | "payables": the collective
    account - its customers or suppliers, where they do not agree}}."""
    out: Dict[str, Any] = {"use": "instead" if instead else "detail" if people else "", "n": len(people), "off": {}}
    if instead or not people or chart not in COLLECTIVE:
        return out
    for i, key in enumerate(("receivables", "payables")):
        mine = [e["b"] for e in people if (str(e["no"])[0] in "123456") == (i == 0)]
        there = collective(chart, digits, accounts, i)
        if mine and there and sum(mine) != sum(there):
            out["off"][key] = sum(there) - sum(mine)
    return out


def beside(st: dict, accounts: Optional[Iterable[Tuple[str, Optional[int]]]]) -> dict:
    """The balance sheet against the company's own accounts on the same day, so that nothing counts twice: per row what the books say, what of it
    stands on accounts, and the rest -- what no account shows ("apart"). In cents, debts negative.
    accounts: (position, balance -- None: not known on that day), or None: nobody knows which there are; as position also "partner": what a partner is
    owed, "owed": a debt that is no loan (a credit card, a deposit received; report.owed_as), "transit": money on its way.
    An account overdrawn is a debt, as the books have it. The rows add up: books = equity, accounts = the net worth of the accounts, apart the
    difference. {"rows": [{"key", "books", "accounts" (None: unknown), "n": how many, "apart"}], "books", "accounts", "apart"}"""
    row_of = {role: key for key, _, roles in BESIDE for role in roles}
    on: Dict[str, List[Optional[int]]] = {}
    for role, v in accounts or ():
        low = (v or 0) < 0
        key = {"partner": "partners", "owed": "payables", "transit": "cash"}.get(role) or ( "loans" if row_of.get(role) == "cash" and low else row_of.get(role) or ("payables" if low else "receivables"))
        on.setdefault(key, []).append(v)
    rows = []
    for key, items, _ in BESIDE:
        books, have = sum((1 if skr.POSTS[k] == "a" else -1) * st["posts"].get(k, 0) for k in items), on.get(key, [])
        there = None if None in have or accounts is None else sum(have)
        if books or have:
            rows.append({"key": key, "books": books, "accounts": there, "n": len(have), "apart": None if there is None else books - there})
    if st["diff"]:                                       # (accounts without an item, or debit and credit apart: named, or the rows would not add up)
        rows.append({"key": "loose", "books": -st["diff"], "accounts": 0, "n": 0, "apart": -st["diff"]})
    known = all(r["accounts"] is not None for r in rows)
    there = sum(r["accounts"] for r in rows) if known else None
    return {"rows": rows, "books": st["equity"], "accounts": there, "apart": None if there is None else st["equity"] - there}


def open_lines(r: dict) -> List[dict]:
    return [u for u in r.get("unsure") or [] if not u.get("fixed")]


def subtotals(st: dict) -> Dict[str, int]:
    """What stands after each part of the income statement, in cents: {"gross", "operating", "after_tax", "result"}."""
    out, now = {}, 0
    for key, items in INCOME:
        now += sum(st["posts"].get(k, 0) for k in items)
        out[key] = now
    return out


def against(proof: dict, to: str, st: dict) -> Optional[List[dict]]:
    """A statement of values against the trial balance of the same month: the accounts whose figures differ, by how much. Without their
    sides (a statement of values prints income and debts as positive, costs often too). None: it has no column of that month."""
    col = next((i for i, c in enumerate(proof.get("cols") or []) if c.get("to") == to), None)
    if col is None:
        return None
    have = {a["no"].lstrip("0"): a for a in st["accounts"]}
    out = []
    for x in proof["lines"]:
        v, a = x["v"][col] if col < len(x["v"]) else None, have.get(str(x["no"]).lstrip("0"))
        if v is not None and abs(v) != abs(a["b"] if a else 0):
            out.append({"no": str(x["no"]), "name": x["name"], "proof": abs(v), "susa": abs(a["b"]) if a else None, "by": abs(v) - abs(a["b"] if a else 0)})
    return out
