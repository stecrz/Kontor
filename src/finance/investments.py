"""Investment accounts: for each investment -- a property, a participation -- what was paid for it, what it cost and brought,
what it is worth and owes today, and what came of it (the same account for every kind). Every payment is taken from the rows of
the area's cash flow (report.classify: the rows the statement shows, so the two agree to the cent), worth and debt from its
balance sheet. Nothing is estimated: what the bookings do not say is None ("unknown")."""
from __future__ import annotations

import re
from datetime import date, timedelta
from typing import Callable, Dict, Iterable, List, Optional, Set, Tuple, Union

import partners
from model import Ledger, Tx, norm_cat, part
from report import ASSET_LIKE, asset_payments, below, marks_fit, property_marks, purchase_kind, reader, shareholder_ids, value_change
from tax import object_name

# the payments of an investment, each a line of its account (money out below zero, as in the cash flow) -- as a depot's: what
# was paid for it and what buying it cost, what it was sold for and what selling it cost, what it brought and cost meanwhile,
# the VAT on that (a pass-through: paid on, or back from the tax office), and its loan
CASH = ("price", "purchase_costs", "proceeds", "sale_costs", "income", "costs", "vat", "interest", "repayment", "drawdown")
MIN_MONTHS = 12                    # a return per year only from a full year on (a shorter time is not put on a year)
# the kinds of investment you can set up yourself (config "investments"; a property is set up under real_estate, with its
# calculation): only what it is called and how it is sorted -- every kind has the same account
KINDS = ("participation", "re_company", "mezzanine", "loan", "fund", "securities", "deposit", "tangible", "crypto", "energy",
         "land", "insurance", "other")


def _under(cat: str, branches: Iterable[str]) -> bool:
    c = cat.casefold()
    return any(c == b or c.startswith(b + " / ") for b in branches)


def names_it(cat: str, branches: Iterable[str], others: Iterable[str]) -> bool:
    """Whether a category lies below one of an investment's branches, and no other investment's branch names it more closely."""
    c = cat.casefold()
    longest = lambda bs: max((len(b) for b in bs if b and (c == b.casefold() or c.startswith(b.casefold() + " / "))), default=-1)
    return longest(branches) >= 0 and longest(branches) >= longest(others)


def flows(ds: dict, assets: Set[str], loans: Set[str], branches: List[str], others: Iterable[str] = (),
          elsewhere: Iterable[str] = ()) -> Tuple[Dict[str, Dict[str, Dict[str, float]]], Dict[str, float]]:
    """The investment's payments from the cash flow of its area: line -> part (the cash flow row, or the category within a
    row) -> month -> amount. Its own are the rows of its accounts (what was paid into them or came out of them), the rows of its
    loans, and whatever a category below one of its branches says -- each amount once; a category below a branch of another
    investment (`others`) that names it more closely is that one's, and so is what went into an account of another (`elsewhere`);
    what was transferred into an account that is no investment's (its row in the cash flow is the account's) is its own where the
    category beside the transfer lies below one of its branches (cashflow.paid_with);
    an account that is no investment's yet takes nothing away from the category (you have not chosen it for the property). With them, per month, what a loan kept by categories alone
    (no account) was taken up by and repaid."""
    out: Dict[str, Dict[str, Dict[str, float]]] = {k: {} for k in CASH}
    loose: Dict[str, float] = {}
    said = (ds.get("cashflow") or {}).get("said") or {}            # (the categories read by what you chose they are for: report.reader)
    with_, seen = (ds.get("cashflow") or {}).get("paid_with") or {}, set()
    branches = [b.casefold() for b in branches if b]
    others = [b.casefold() for b in others if b]

    ours = lambda cat: names_it(cat, branches, others)

    def put(line: str, part: str, amounts: dict) -> None:
        for mk, a in amounts.items():
            if a:
                m = out[line].setdefault(part, {})
                m[mk] = round(m.get(mk, 0.0) + a, 2)

    def bought(cat: str, part: str, amounts: dict) -> None:
        """Money for it as an investment: by the category's kind (report.purchase_kind, read below its branch), else by its
        sign -- paid in as its price, back as its proceeds."""
        b, name = branch_of(cat), said.get(cat, cat)      # (one of several side by side names what it is for by itself: read whole)
        kind = purchase_kind(name, True if not b or (cat in said and (name == cat or below(name, b) is None)) else b)
        if kind in ("costs", "sale_costs"):
            put("purchase_costs" if kind == "costs" else "sale_costs", part, amounts)
            return
        put("sale_costs" if kind == "sale" else "price", part, {mk: a for mk, a in amounts.items() if a < 0})
        put("proceeds", part, {mk: a for mk, a in amounts.items() if a > 0})

    def branch_of(cat: str) -> str:
        """Its branch the category lies in, in the case it is written ("" for none)."""
        c = cat.casefold()
        return max((cat[:len(b)] for b in branches if c == b or c.startswith(b + " / ")), key=len, default="")

    for sec in (ds.get("cashflow") or {}).get("sections") or []:
        s = sec.get("name")
        if s not in ("income", "expenses", "investing", "financing"):
            continue                                    # (changes in value and what is unclear are no payments of it)
        for z in sec.get("rows") or []:
            kind, acc, det = z.get("kind"), z.get("account"), z.get("details") or []
            if s == "investing":
                cat = str(z.get("row") or "").split(" → ")[0] if kind == "category" else ""
                if acc and acc in assets:
                    bought(cat, z["row"], z["amounts"])
                elif kind == "category" and acc not in elsewhere and not det and ours(cat):
                    bought(cat, z["row"], z["amounts"])          # (no account chosen for it: still what was paid for it)
                elif kind == "account" and acc and acc not in elsewhere and acc not in seen:
                    seen.add(acc)                                # (transferred into an account nobody chose: by the category beside it)
                    for c, amounts in sorted((with_.get(acc) or {}).items()):
                        if ours(c):
                            bought(c, c, amounts)
                else:
                    for d in det:
                        if ours(d["category"]):
                            if kind == "capital_income":
                                put("income", d["category"], d["amounts"])
                            else:
                                bought(d["category"], d["category"], d["amounts"])
            elif s == "financing":
                if kind not in ("drawdown", "repayment", "interest"):
                    continue
                if acc and acc in loans:
                    put(kind, z["row"], z["amounts"])
                elif not acc:
                    for d in det:
                        if ours(d["category"]):
                            put(kind, d["category"], d["amounts"])
                            if kind != "interest":
                                for mk, a in d["amounts"].items():
                                    loose[mk] = round(loose.get(mk, 0.0) + a, 2)
            else:
                vat = (z.get("lbl") or [""])[0] == "pos_vat"
                for d in det:
                    if ours(d["category"]):
                        put("vat" if vat else "income" if s == "income" else "costs", d["category"], d["amounts"])
    return out, loose


def irr(series: List[float]) -> Optional[float]:
    """The money-weighted return per year, in percent: the rate at which the monthly payments (the last one with the worth at
    the end) come to nothing. None under a full year, without money both out and back, or where no rate does it."""
    while series and not series[0]:
        series = series[1:]
    if len(series) <= MIN_MONTHS or not any(f < 0 for f in series) or not any(f > 0 for f in series):
        return None

    def npv(r: float) -> float:
        return sum(f / (1 + r) ** i for i, f in enumerate(series))
    lo, hi = -0.5, 0.5                                   # per month
    a, b = npv(lo), npv(hi)
    if a == 0 or b == 0 or (a > 0) == (b > 0):
        return None
    for _ in range(200):
        mid = (lo + hi) / 2
        v = npv(mid)
        if (v > 0) == (a > 0):
            lo = mid
        else:
            hi = mid
    return round(((1 + (lo + hi) / 2) ** 12 - 1) * 100, 2)


def _by_year(months: Dict[str, float]) -> Dict[str, float]:
    out: Dict[str, float] = {}
    for mk, a in months.items():
        out[mk[:4]] = round(out.get(mk[:4], 0.0) + a, 2)
    return out


def held_at(bal: Dict[str, dict], u: str, mk: str) -> Optional[float]:
    """What an account held at a month's end (bal: the balance sheet's rows by id) -- None: it does not hold it, or the month
    lies before its first balance."""
    r = bal.get(u)
    if r is None or (r.get("projected_before") and mk < r["projected_before"]):
        return None
    v = (r.get("amounts") or {}).get(mk)
    return None if v is None else float(v)


def by_category(parts: Dict[str, Dict[str, Dict[str, float]]], loose: Dict[str, float]) -> bool:
    """Is a loan of it kept by categories only (no account)?"""
    return bool(parts["drawdown"] or parts["repayment"]) and any(loose.values())


def debt_at(bal: Dict[str, dict], loans: Iterable[str], loose: Dict[str, float], by_cat: bool, mk: str) -> Optional[float]:
    """What it owes at a month's end: its loan accounts, and with a loan kept by categories only what was taken up less what was
    repaid -- known only with its drawdown booked. None: unknown."""
    debts = [held_at(bal, u, mk) for u in sorted(loans)]
    if any(d is None for d in debts) or (by_cat and not any(a > 0 for a in loose.values())):
        return None
    return round(-sum(debts) + sum(a for m, a in loose.items() if m <= mk), 2)


def at_month(ds: dict, inv: dict, invs: Iterable[dict], months: Iterable[str]) -> dict:
    """One investment (an entry of build, among all of them: invs) over some months, by the same reckoning as its account:
    {"interest": what its loans cost in interest in these months (below zero: paid), "income": what it brought in, "debt": what
    it owes at the end of the last of them (None: unknown), "loans": does it have any?, "by_category": one without an account?}."""
    months = list(months)
    own = [c for c in inv.get("categories") or []]
    others = [c for x in invs if x is not inv and str(x.get("area")) == str(inv.get("area")) for c in x.get("categories") or []
              if _under(c, [o.casefold() for o in own])]
    loans = set(inv.get("loans") or [])
    elsewhere = {u for x in invs if x is not inv for u in x.get("accounts") or []}
    parts, loose = flows(ds, set(inv.get("accounts") or []), loans, own, others, elsewhere)
    bal = {r["id"]: r for r in (ds.get("balance") or {}).get("rows") or [] if not r.get("group")}
    by_cat = by_category(parts, loose)
    over = lambda line: round(sum(a.get(mk, 0.0) for a in parts[line].values() for mk in months), 2)
    return {"interest": over("interest"), "income": over("income"),
            "debt": debt_at(bal, loans, loose, by_cat, months[-1]) if months else None, "loans": bool(loans or by_cat), "by_category": by_cat}


def account(ds: dict, roles: Dict[str, str], asset: Union[None, str, Iterable[str]], loans: Iterable[str], branches: List[str],
            before: Optional[Callable[[str], Optional[float]]] = None, others: Iterable[str] = (),
            taxes: Optional[Dict[str, float]] = None, sold: Optional[str] = None, elsewhere: Iterable[str] = (), capital: Iterable[str] = ()) -> dict:
    """One investment's account from its area's dataset: the lines with their parts and years, what was paid for it without
    money of yours (a loan paid out to the seller), its worth, debt and equity now and at each year's end, and the result.
    `asset`: the account that holds its worth, or several (a share in a partnership and its capital account: worth together,
    whatever went into either is paid in); none: its worth is not known. `before`: what it was worth before a month began
    (None: not known). `others`, `elsewhere`: the branches and the accounts of the other investments (flows). `taxes`: year -> what its taxable
    result changed the tax by (a loss saves tax: above zero), worked out with the rate of its calculation (tax_effects) --
    none: no account after tax. `capital`: the partners' accounts of its area -- what a partner brought in or was paid out there
    straight is no loan of it (unless you named the account as one). `sold`: the month it was sold in -- what is repaid from then on pays its loans off ("payoff",
    by year; in the line of the repayments with the rest)."""
    assets = [asset] if isinstance(asset, str) else [u for u in asset or [] if u]
    assets = list(dict.fromkeys(u for u in assets if u))
    held = set(assets)
    cf = ds.get("cashflow") or {}
    months: List[str] = list(ds.get("months") or [])
    loans = {u for u in loans if u}
    bal = {r["id"]: r for r in (ds.get("balance") or {}).get("rows") or [] if not r.get("group")}
    # paid by a loan directly (the bank pays the seller: no money of yours moved, the cash flow shows nothing): counted as the
    # loan paid out and the price paid with it -- both, so the payments still add up to your own money; that loan is its loan
    direct: List[tuple] = []
    # (into an account nobody chose for it: its own where the category beside it lies below one of its branches, as in flows)
    its = lambda u, m: u in held or bool(m.get("category")) and roles.get(u) in ASSET_LIKE and u not in elsewhere and names_it(m["category"], branches, others)
    equity = set(capital) - loans
    for m in cf.get("noncash") or []:
        if its(m.get("to"), m) and roles.get(m.get("from")) == "liabilities":
            direct.append((m["from"], m["month"], (("purchase_costs" if m.get("costs") else "price", -m["amount"]), ("drawdown", m["amount"]))[:1 if m["from"] in equity else 2]))
        elif its(m.get("from"), m) and roles.get(m.get("to")) == "liabilities":
            direct.append((m["to"], m["month"], (("proceeds", m["amount"]), ("repayment", -m["amount"]))[:1 if m["to"] in equity else 2]))
    loans |= {d[0] for d in direct} - equity
    loans -= held                                       # (an account is either what it is worth or what it owes)
    parts, loose = flows(ds, held, loans, branches, others, elsewhere)
    said = cf.get("said") or {}
    marked: Set[tuple] = set()
    by_loan = 0.0
    for other, mk, pair in direct:
        name = str((bal.get(other) or {}).get("name") or other)
        for line, a in pair:
            month = parts[line].setdefault(name, {})
            month[mk] = round(month.get(mk, 0.0) + a, 2)
            marked.add((line, name))
        by_loan = round(by_loan + sum(a for line, a in pair if line == "drawdown"), 2)
    lines = {}
    net: Dict[str, float] = {}
    for key in CASH:
        total: Dict[str, float] = {}
        for amounts in parts[key].values():
            for mk, a in amounts.items():
                total[mk] = round(total.get(mk, 0.0) + a, 2)
                net[mk] = round(net.get(mk, 0.0) + a, 2)
        lines[key] = {"total": round(sum(total.values()), 2), "years": _by_year(total),
                      "parts": [dict({"name": name, "total": round(sum(a.values()), 2), "years": _by_year(a)}, **({"direct": True} if (key, name) in marked else {}),
                                 **({"said": said[name]} if name in said else {}))
                                for name, a in sorted(parts[key].items())]}
    late: Dict[str, float] = {}
    for amounts in parts["repayment"].values() if sold else ():
        for mk, a in amounts.items():
            if mk >= sold:
                late[mk] = round(late.get(mk, 0.0) + a, 2)
    payoff = _by_year(late)
    own = round(sum(net.values()), 2)
    paid_in = round(-sum(a for a in net.values() if a < 0), 2)
    returned = round(sum(a for a in net.values() if a > 0), 2)

    # worth and debt: the balance sheet's month ends (an account it does not hold, or a month before its first balance: unknown)

    at = lambda u, mk: held_at(bal, u, mk)
    by_cat = by_category(parts, loose)

    def worth(mk: str) -> Optional[float]:
        """What its accounts held at a month's end together -- unknown if one of them is."""
        vs = [at(u, mk) for u in assets]
        return None if not vs or any(v is None for v in vs) else round(sum(vs), 2)

    def state(mk: str) -> dict:
        value = worth(mk)
        debt = debt_at(bal, loans, loose, by_cat, mk)
        return {"value": value, "debt": debt, "equity": None if value is None or debt is None else round(value - debt, 2)}
    now = state(months[-1]) if months else {"value": None, "debt": None, "equity": None}
    ends = {}
    for mk in months:
        ends[mk[:4]] = mk                                # (the year's last month in the data)
    years = {y: state(mk) for y, mk in ends.items()}
    paid_for = round(-lines["price"]["total"], 2)
    unknown = [k for k in ("value", "debt") if now[k] is None]
    first = next((mk for mk in months if net.get(mk) or any(d[1] == mk for d in direct)), None)
    # Is the purchase in the data? Only where something was paid for it (by you, or by a loan to the seller) and it began with
    # that: no worth in its account and no money back from it before the month of the first such payment. Worth before that
    # -- held before the data begin, or put into its account without a payment -- was paid for with money the data do not
    # show: no result is drawn from the rest alone (it would count that worth as a gain).
    if "value" not in unknown:
        bought = sorted({mk for amounts in parts["price"].values() for mk, a in amounts.items() if a and mk in months})
        if not bought:
            if (now["value"] or 0) or first:
                unknown.append("purchase")
        else:
            was = before(bought[0]) if before else None
            earlier = [mk for mk in months if mk < bought[0]]
            if was is None or abs(was) >= 0.005 or any(abs(at(u, mk) or 0.0) >= 0.005 for u in assets for mk in earlier) \
                    or any(a for key in ("proceeds", "income") for amounts in parts[key].values() for mk, a in amounts.items() if mk < bought[0]):
                unknown.append("purchase")
    known = not unknown
    series = [net.get(mk, 0.0) for mk in months]
    if known and series:
        series[-1] = round(series[-1] + now["equity"], 2)
    # the result year by year: what the equity grew by and what came back, less what went in (they add up to the result)
    own_years = _by_year(net)
    results: Dict[str, Optional[float]] = {}
    before: Optional[float] = 0.0
    for y in sorted(years):
        eq = years[y]["equity"] if known else None
        results[y] = None if eq is None or before is None else round(eq - before + own_years.get(y, 0.0), 2)
        before = eq
    after = after_tax(taxes, months, ends, series if known and series else None, first, results,
                      round(now["equity"] + own, 2) if known else None)
    return dict(after, **{"lines": lines, "own": {"total": own, "years": own_years}, "results": results, "paid_in": paid_in, "returned": returned, "paid_for": paid_for, "by_loan": by_loan,
            "value": now["value"], "debt": now["debt"], "equity": now["equity"], "years": years, "first": first,
            "loans": sorted(loans), "debt_by_category": by_cat, "payoff": payoff,
            "result": round(now["equity"] + own, 2) if known else None,
            "multiple": round((returned + now["equity"]) / paid_in, 2) if known and paid_in > 0 else None,
            "irr": irr(series) if known else None, "unknown": unknown})


def after_tax(taxes: Optional[Dict[str, float]], months: List[str], ends: Dict[str, str], series: Optional[List[float]],
              first: Optional[str], results: Dict[str, Optional[float]], result: Optional[float]) -> dict:
    """The account after tax: the tax line by year (from the year of its first payment on, only years of the data), the result
    after it -- in all and by year -- and the return after tax, each year's tax at the year's last month (as the calculation
    reckons it: in its year). Nothing without taxes; the result and return after tax unknown where they are before it."""
    if taxes is None:
        return {}
    since = first[:4] if first else None
    tax = {y: round(float(v), 2) for y, v in taxes.items() if y in ends and (since is None or y >= since) and abs(float(v)) >= 0.005}
    total = round(sum(tax.values()), 2)
    out: Dict[str, object] = {"tax": {"total": total, "years": dict(sorted(tax.items()))},
                              "results_after_tax": {y: None if r is None else round(r + tax.get(y, 0.0), 2) for y, r in results.items()}}
    if series is None or result is None:
        out.update(result_after_tax=None, irr_after_tax=None)
        return out
    at = {mk: i for i, mk in enumerate(months)}
    s2 = list(series)
    for y, v in tax.items():
        s2[at[ends[y]]] = round(s2[at[ends[y]]] + v, 2)
    out.update(result_after_tax=round(result + total, 2), irr_after_tax=irr(s2))
    return out


def _texts(v) -> List[str]:
    return [x.strip() for x in v if isinstance(x, str) and x.strip()] if isinstance(v, list) else []


def tax_on(result: float, rate: float) -> float:
    """What a taxable result changes the tax by, at a rate (all its partners: share x tax rate): a loss saves tax (above zero)."""
    return round(-float(result) * float(rate), 2) + 0.0          # (+ 0.0: no "-0.0")


def tax_among(o: dict) -> List[float]:
    """The same for each partner a year's result fell to, where they, their shares or rates were not today's ("among":
    partners.others) -- each part at that partner's rate (none given: partners.RATE)."""
    return [part(-x["amount"], partners.RATE if x["rate"] is None else x["rate"], 100) + 0.0 for x in o.get("among") or []]


def tax_effects(tax: Optional[dict], area: str, obj: str, rate: Optional[float], own: bool = False) -> Optional[Dict[str, float]]:
    """What a property's taxable result (the tax overview: its rent, costs, debt interest and AfA, of its area, by year) changed
    the tax by, at the rate of its calculation (all its partners: share x tax rate), in a year with other partners or shares
    than today at theirs (tax_among; own: not so, its calculation names partners of its own): a loss saves tax (above zero). None
    without a rate (no calculation) or where the overview knows no such property. obj: the name the overview
    gives it (tax.object_name)."""
    if not tax or rate is None or not obj:
        return None
    ent = next((e for e in tax.get("entities") or [] if str(e.get("uuid")) == str(area)), None)
    if ent is None:
        return None
    out: Dict[str, float] = {}
    for y, d in (ent.get("years") or {}).items():
        o = ((d or {}).get("properties_list") or {}).get(obj)
        if o and o.get("result") is not None:
            out[str(y)] = round(sum(tax_among(o)), 2) + 0.0 if o.get("among") and not own else tax_on(o["result"], rate)
    return out


def sold_in(tax: Optional[dict], pid: object, today: Optional[date] = None) -> Optional[str]:
    """The month (YYYY-MM) a property was sold in, as its register has it (entered or from its sale's payment) -- None: not
    sold, or only to be sold later than this month."""
    at = ((((tax or {}).get("registers") or {}).get(str(pid)) or {}).get("settings") or {}).get("sold")
    return at if at and at <= (today or date.today()).strftime("%Y-%m") else None


def build(ledger: Ledger, config: dict, datasets: Dict[str, dict], bereiche: List[dict], roles: Dict[str, str],
          tax: Optional[dict] = None, rates: Optional[Dict[str, float]] = None, today: Optional[date] = None,
          own_lists: Iterable[str] = ()) -> List[dict]:
    """Every investment with its account: the properties (their category, the account that holds their value, their loans, and
    whatever more you named for them), the investments you set up yourself (config "investments": the accounts that hold
    their worth -- together --, their loans, their categories), and every account that is a participation and in none of them
    nor left out (investments_hidden; its branches: the categories whose target account it is). An account and a category
    count in one investment only, the first that names it (a category below another's: where it is named most closely); what
    is named but not counted is said (`skipped`: gone from MoneyMoney, of another area, already counted). In the order of the
    areas, within one: properties, yours, the participations alone. tax: the tax overview (tax.build_tax), rates: property id ->
    the tax rate of its active calculation -- a property with both has its account after tax too (tax_effects); own_lists: the
    properties whose calculation names partners of its own, not its area's."""
    area_of = {a.uuid: str(b["id"]) for b in bereiche for a in b["leaves"]}
    order = {a.uuid: i for i, a in enumerate(a for b in bereiche for a in b["leaves"])}
    rank = {str(b["id"]): i for i, b in enumerate(bereiche)}

    def uid(ref) -> Optional[str]:
        try:
            a = ledger.resolve(str(ref)) if ref else None
        except KeyError:
            return None
        return a.uuid if a is not None and not a.group else None

    def label(u: Optional[str], ref) -> str:
        if u and u in ledger.accounts:
            return ledger.accounts[u].name
        return str(ref).split("|", 1)[-1].strip() or str(ref)
    branches: Dict[str, List[str]] = {}                 # account -> the categories whose target account it is
    for cat, ref in ((config.get("cashflow") or {}).get("category_to_account") or {}).items():
        u = uid(ref)
        if u:
            branches.setdefault(u, []).append(norm_cat(str(cat)))
    firms = {}                                          # participation account -> the area of the company it is a share in
    for c in config.get("companies") or []:
        if isinstance(c, dict) and c.get("participation"):
            u = uid(c["participation"])
            if u:
                firms[u] = str(c.get("area") or "")
    hidden = {uid(ref) for ref in _texts(config.get("investments_hidden"))} - {None}

    def before(ds: dict, us: List[str]) -> Callable[[str], Optional[float]]:
        """What its accounts held together before a month began: each by its own bookings where they give its balances (before
        its first one: its opening balance in MoneyMoney), else the balance sheet's month end before it (none: not known)."""
        rows = {r.get("id"): r for r in (ds.get("balance") or {}).get("rows") or [] if not r.get("group")}

        def one(u: str, mk: str) -> Optional[float]:
            y, m = int(mk[:4]), int(mk[5:7])
            row = rows.get(u)
            if row is None:
                return None
            if not row.get("depot") and row.get("history_source") == "transactions":
                return ledger.balance_at(u, date(y, m, 1) - timedelta(days=1))
            prev = "%04d-%02d" % ((y - 1, 12) if m == 1 else (y, m - 1))
            if row.get("projected_before") and prev < row["projected_before"]:
                return None
            return (row.get("amounts") or {}).get(prev)

        def was(mk: str) -> Optional[float]:
            vs = [one(u, mk) for u in us]
            return None if not vs or any(v is None for v in vs) else round(sum(vs), 2)
        return was
    taken: Dict[str, Tuple[object, str]] = {}          # account -> the investment it counts in (its key, its name)
    found: List[tuple] = []                             # (area's rank, its place, investment)

    def compose(key: object, name: str, bid: str, worth: List[object], owes: List[object]) -> Tuple[List[str], List[str], List[dict]]:
        """The accounts an investment counts (what it is worth, what it owes) and what it names but cannot count."""
        skipped: List[dict] = []
        got: Tuple[List[str], List[str]] = ([], [])
        for refs, into in ((worth, got[0]), (owes, got[1])):
            for ref in refs:
                u = uid(ref)
                if u is not None and (u in got[0] or u in into):
                    continue                            # (named twice: counted once, as what it is worth)
                why = "missing" if u is None else "area" if area_of.get(u) != bid else "taken" if u in taken and taken[u][0] != key else ""
                if why:
                    skipped.append(dict({"name": label(u, ref), "why": why}, **({"by": taken[u][1]} if why == "taken" else {})))
                else:
                    into.append(u)
        for u in got[0] + got[1]:
            taken[u] = (key, name)
        return got[0], got[1], skipped

    claims: Dict[str, List[Tuple[str, object, str]]] = {}     # area -> its categories counted: (category, investment, its name)

    def own_cats(key: object, name: str, bid: str, cats: List[str], assets: List[str], skipped: List[dict]) -> List[str]:
        """Its categories -- yours and those whose target account is one of its accounts: each in one investment of an area,
        one named before by another is not counted (said); below another's, a payment counts where it is named most closely."""
        out: List[str] = []
        for c in dict.fromkeys([norm_cat(c) for c in cats] + [c for u in assets for c in branches.get(u, [])]):
            if not c:
                continue
            by = next((n for b, k, n in claims.get(bid, []) if k != key and b.casefold() == c.casefold()), None)
            if by is not None:
                skipped.append({"name": c, "why": "taken", "by": by})
                continue
            claims.setdefault(bid, []).append((c, key, name))
            out.append(c)
        return out
    capital = shareholder_ids(ledger, roles)
    plans: List[tuple] = []                             # (area, order, key, assets, loans, categories, what else it shows)
    taxed: Dict[object, Optional[Dict[str, float]]] = {}      # a property's key -> its tax effect by year
    sold: Dict[object, Optional[str]] = {}                    # ... -> the month it was sold in (its register: sold_in)
    for n, im in enumerate(config.get("real_estate") or []):
        if not isinstance(im, dict):
            continue
        first = uid(im.get("property_account"))
        bid = str(im.get("area") or "") if str(im.get("area") or "") in datasets else area_of.get(first or "") or str(im.get("area") or "")
        name = str(im.get("name") or "")
        worth = ([im["property_account"]] if im.get("property_account") else []) + _texts(im.get("accounts"))
        owes = [ref for ref in (im.get("loan_accounts") or {}).values() if isinstance(ref, str) and ref] + _texts(im.get("loans"))
        key = ("property", n)                           # (by its place: two of one id never count one account twice)
        assets, loans, skipped = compose(key, name, bid, worth, owes)
        own = own_cats(key, name, bid, ([str(im["category"])] if im.get("category") else []) + _texts(im.get("categories")), assets, skipped)
        taxed[key] = tax_effects(tax, bid, object_name(im), (rates or {}).get(str(im.get("id"))), str(im.get("id")) in own_lists)
        sold[key] = sold_in(tax, im.get("id"), today)
        plans.append((bid, (0, n), key, assets, loans, own, dict(id="property:%s" % im.get("id"), kind="property", name=name, area=bid,
                      account=assets[0] if assets else None, accounts=assets, property=im.get("id"), categories=own, skipped=skipped,
                      company=next((firms[u] for u in assets if u in firms), None))))
    for n, iv in enumerate(config.get("investments") or []):
        if not isinstance(iv, dict) or not iv.get("id"):
            continue
        name = str(iv.get("name") or "")
        refs = _texts(iv.get("accounts"))
        bid = str(iv.get("area") or "")
        if bid not in datasets:
            bid = next((area_of[u] for u in map(uid, refs) if u in area_of), bid)
        key = ("investment", n)
        assets, loans, skipped = compose(key, name, bid, refs, _texts(iv.get("loans")))
        own = own_cats(key, name, bid, _texts(iv.get("categories")), assets, skipped)
        plans.append((bid, (1, n), key, assets, loans, own, dict(id="investment:%s" % iv["id"], kind=iv["kind"] if iv.get("kind") in KINDS else "other",
                      name=name, area=bid, account=assets[0] if assets else None, accounts=assets, investment=str(iv["id"]), categories=own,
                      skipped=skipped, company=next((firms[u] for u in assets if u in firms), None))))
    for b in bereiche:
        bid = str(b["id"])
        if not datasets.get(bid) or "error" in datasets[bid]:
            continue
        for a in sorted(b["leaves"], key=lambda x: order[x.uuid]):
            if roles.get(a.uuid) != "participations" or a.uuid in taken or a.uuid in hidden:
                continue
            key, skipped = ("account", a.uuid), []
            taken[a.uuid] = (key, a.name)
            own = own_cats(key, a.name, bid, [], [a.uuid], skipped)
            plans.append((bid, (2, order[a.uuid]), key, [a.uuid], [], own, dict(id="account:%s" % a.uuid, kind="participation", name=a.name,
                          area=bid, account=a.uuid, accounts=[a.uuid], company=firms.get(a.uuid) or None, categories=own, skipped=skipped, auto=True)))
    for bid, at, key, assets, loans, own, shown in plans:
        ds = datasets.get(bid) or {}
        if "error" in ds:
            ds = {}                                     # (its area could not be read: listed all the same, nothing known)
        others = [c for c, k, _ in claims.get(bid, []) if k != key and _under(c, [o.casefold() for o in own])]
        acc = account(ds, roles, assets, loans, own, before(ds, assets), others, taxed.get(key), sold.get(key), {u for u, (k, _) in taken.items() if k != key}, capital)
        if shown.get("auto") and not acc["value"] and not acc["first"]:
            continue                                    # nothing in it and nothing ever paid: no investment (yet)
        found.append((rank.get(bid, len(rank)), at, dict(acc, **shown)))
    # VAT the area paid on or got back that no investment's categories hold (one return for the whole company, not per
    # property): an investment that brings in money of that area is then counted with its VAT received, not with what was paid
    # on -- said on its page with the amount (never shared out: which property it was for, the bookings do not tell; you
    # take the category to it, or split the payment in MoneyMoney)
    for inv in (x[2] for x in found):
        loose = _vat_open(datasets.get(inv["area"]) or {}, [c.casefold() for c, _, _ in claims.get(inv["area"], [])])
        if loose and (inv["lines"]["income"]["total"] or inv["lines"]["vat"]["total"]):
            inv["vat_open"] = loose
    said = reader(config)
    for b in bereiche:
        homes = [x[2] for x in found if x[2]["kind"] == "property" and x[2]["area"] == str(b["id"]) and x[2]["accounts"]]
        paid = asset_payments(ledger, config, b, roles) if homes else {}
        for inv in homes:
            gap = _not_counted(inv, ledger, b, roles, paid, said)
            if gap:
                inv["not_counted"] = gap
    return [x[2] for x in sorted(found, key=lambda x: (x[0], x[1]))]


MOVED_DAYS = 5                                       # both bookings of one move between two accounts: at most so far apart


def _not_counted(inv: dict, ledger: Ledger, area: dict, roles: Dict[str, str], paid: Dict[str, list], said: Callable[[str], str]) -> Optional[dict]:
    """What came into the accounts of a property from another account beside the bank (or left them for one) and counts nowhere as paid
    (or got): the category of its purchase or sale stands on a booking that is no payment -- one of an account for down payments, or
    the one in its own account while the money went straight to a partner. {"in" and/or "out": amount, "name": that account's (of
    several: the one with the most)}: its result is wrong by that. paid: report.asset_payments, the payments the cash flow counts.
    What was paid into that account (or came out of it) under the property's own category counts already. No value moved, no estimate:
    the very same amount in both accounts, a few days apart, each booking once."""
    own = set(inv["accounts"])
    named = lambda t: bool(t and t.category_path) and names_it(norm_cat(t.category_path), [c.casefold() for c in inv["categories"]], ())
    # (moved from one thing you own to another, both said to be a transfer: no payment in the cash flow either)
    between = lambda t, o: o is not None and roles.get(t.account_uuid) in ASSET_LIKE and roles.get(o.account_uuid) in ASSET_LIKE
    counted = {i for lst in paid.values() for t, o, _ in lst if not between(t, o) for i in (t.id, o.id if o is not None else t.id)}
    moves = lambda t: t.booked and abs(t.amount) >= 0.005 and t.id not in counted and not (t.category_path and value_change(said(norm_cat(t.category_path))))
    there: Dict[float, List[Tx]] = {}
    mine = sorted((t for u in own if u in ledger.accounts for t in ledger.transactions(u) if moves(t)), key=lambda t: (t.booking_date, t.id))
    wanted = {round(-t.amount, 2) for t in mine}
    for a in area["leaves"] if mine else []:
        if a.uuid not in own and roles.get(a.uuid) not in ("cash", "ignore", "contingent"):
            for t in ledger.transactions(a.uuid):
                if round(t.amount, 2) in wanted and moves(t):
                    there.setdefault(round(t.amount, 2), []).append(t)
    sums: Dict[Tuple[str, str], float] = {}
    for t in mine:
        near = [x for x in there.get(round(-t.amount, 2), []) if abs((x.booking_date - t.booking_date).days) <= MOVED_DAYS]
        if near:
            x = min(near, key=lambda x: (abs((x.booking_date - t.booking_date).days), x.id))
            there[round(-t.amount, 2)].remove(x)
            k = ("in" if t.amount > 0 else "out", x.account_uuid)
            sums[k] = sums.get(k, 0.0) + abs(t.amount)
    out: dict = {}
    for (way, u), v in sorted(sums.items(), key=lambda x: x[1]):
        known = sum(abs(t.amount) for t, o, _ in paid.get(u, []) if (t.amount < 0) == (way == "in") and (named(t) or named(o)))
        if v - known >= 1:
            out[way] = round(out.get(way, 0.0) + v - known, 2)
            out["name"] = ledger.accounts[u].name
    return out or None


def _vat_open(ds: dict, claimed: List[str]) -> float:
    """What the area's cash flow counts as VAT in categories no investment holds (0.0 if none)."""
    total = 0.0
    for sec in (ds.get("cashflow") or {}).get("sections") or []:
        for z in sec.get("rows") or []:
            if (z.get("lbl") or [""])[0] != "pos_vat":
                continue
            details = z.get("details") or []
            if not details:
                total += sum(z.get("amounts", {}).values())
            for d in details:
                if not _under(str(d.get("category") or ""), claimed):
                    total += sum(d["amounts"].values())
    return round(total, 2)


# a loan by its type in MoneyMoney or its name -- not a partner's capital account (in a company a debt to the partner), not a
# deposit held for a tenant, not a current account or card run into the red
_LOAN_TYPE = re.compile(r"darlehen|loan|kredit(?!karte)|hypothek|baufinanz", re.I)
_LOAN_NAME = re.compile(r"darlehen|kredit(?!karte)|hypothek|finanzierung|\bbaufi", re.I)
_NO_LOAN = re.compile(r"eigenkapital|kapitalkont|gesellschafterkont|gesellschafterdarlehen|kaution|kontokorrent|dispo", re.I)
_CASH_TYPE = re.compile(r"giro|kreditkarte|credit ?card|tagesgeld|spar|bargeld|cash", re.I)


def _a_loan(name: str, kind: str) -> bool:
    """A loan by its name (as the balance sheet reads it, before the type), else by a type that is no current account's."""
    if _NO_LOAN.search(name or ""):
        return False
    return bool(_LOAN_NAME.search(name or "") or (_LOAN_TYPE.search(kind or "") and not _CASH_TYPE.search(kind or "")))


def loose(ledger: Ledger, config: dict, bereiche: List[dict], roles: Dict[str, str]) -> List[dict]:
    """The accounts no investment names but one should: what holds a property's worth (position real estate, in any area) and
    each loan (position liabilities, a loan by its type or name) of an area with a property or an investment of yours (a
    participation alone does not make one) -- MoneyMoney's new ones as much as the old. Each with the investment of its area it fits, if one does ("to", "how"): the one whose branches the
    categories of its bookings (or those whose target account it is) lie below -- "category"; else the one its name names (a
    word of the investment's name or of its branch's last level) -- "name"; else the area's only one -- "only": for what holds
    a property's worth only while that one has no such account yet (else it is another property), for a loan only in a
    company's area (a private area's loan may be the car's). Hidden ones (investments_hidden) are left out. A proposal only:
    nothing counts before you take it over; not fitting, an account of worth may become a property of its own (you choose).
    Each: {"account": ref, "name", "area", "kind": "value"|"loan", "to": "property:<id>"|"investment:<id>"|"", "to_name", "how"}."""
    def uid(ref) -> Optional[str]:
        try:
            a = ledger.resolve(str(ref)) if ref else None
        except KeyError:
            return None
        return a.uuid if a is not None and not a.group else None
    area_of = {a.uuid: str(b["id"]) for b in bereiche for a in b["leaves"]}
    taken: Set[str] = set()
    invs: Dict[str, List[dict]] = {}                    # area -> its investments: key, name, branches (casefolded), name marks, has worth
    for n, im in enumerate(config.get("real_estate") or []):
        if not isinstance(im, dict):
            continue
        worth = ([im["property_account"]] if im.get("property_account") else []) + _texts(im.get("accounts"))
        owes = [r for r in (im.get("loan_accounts") or {}).values() if isinstance(r, str) and r] + _texts(im.get("loans"))
        us = [u for u in map(uid, worth + owes) if u]
        taken.update(us)
        bid = str(im.get("area") or "")
        if bid not in {str(b["id"]) for b in bereiche}:
            bid = next((area_of[u] for u in us if u in area_of), bid)
        cats = ([str(im["category"])] if im.get("category") else []) + _texts(im.get("categories"))
        invs.setdefault(bid, []).append({"key": "property:%s" % im.get("id"), "name": str(im.get("name") or ""), "cats": cats,
                                         "worth": any(uid(r) for r in worth)})
    for iv in config.get("investments") or []:
        if not isinstance(iv, dict) or not iv.get("id"):
            continue
        us = [u for u in map(uid, _texts(iv.get("accounts")) + _texts(iv.get("loans"))) if u]
        taken.update(us)
        bid = str(iv.get("area") or "")
        if bid not in {str(b["id"]) for b in bereiche}:
            bid = next((area_of[u] for u in us if u in area_of), bid)
        invs.setdefault(bid, []).append({"key": "investment:%s" % iv["id"], "name": str(iv.get("name") or ""), "cats": _texts(iv.get("categories")),
                                         "worth": any(uid(r) for r in _texts(iv.get("accounts")))})
    for v in (x for xs in invs.values() for x in xs):
        v["cats"] = [norm_cat(c).casefold() for c in v["cats"] if norm_cat(c)]
        v["marks"] = [property_marks(v["name"])] + [property_marks(c.split(" / ")[-1]) for c in v["cats"]]
    hidden = {uid(r) for r in _texts(config.get("investments_hidden"))} - {None}
    target: Dict[str, Set[str]] = {}                    # account -> the categories whose target account it is
    for cat, ref in ((config.get("cashflow") or {}).get("category_to_account") or {}).items():
        u = uid(ref)
        if u:
            target.setdefault(u, set()).add(norm_cat(str(cat)).casefold())
    out: List[dict] = []
    seen: Set[str] = set()
    for b in bereiche:
        bid, company = str(b["id"]), b.get("kind") == "company"
        mine = invs.get(bid, [])
        for a in b["leaves"]:
            if a.group or a.uuid in taken or a.uuid in hidden or a.uuid in seen or area_of.get(a.uuid) != bid:
                continue
            role = roles.get(a.uuid)
            kind = "value" if role == "real_estate" else "loan" if role == "liabilities" and _a_loan(a.name, a.type) else ""
            if not kind or (kind == "loan" and not mine):
                continue
            seen.add(a.uuid)
            cats = {norm_cat(t.category_path).casefold() for t in ledger.transactions(a.uuid) if t.category_path} | target.get(a.uuid, set())
            by_cat = [v for v in mine if any(_under(c, v["cats"]) for c in cats)]
            marks = property_marks(a.name)
            by_name = [v for v in (by_cat or mine) if any(marks_fit(m, marks) for m in v["marks"])]
            fit, how = (by_cat[0], "category") if len(by_cat) == 1 else (by_name[0], "name") if len(by_name) == 1 else (None, "")
            if fit is None and not by_cat and len(mine) == 1 and (company if kind == "loan" else not mine[0]["worth"]):
                fit, how = mine[0], "only"
            out.append({"account": "%s | %s" % (a.uuid, a.name), "name": a.name, "area": bid, "kind": kind,
                        "to": fit["key"] if fit else "", "to_name": fit["name"] if fit else "", "how": how})
    return out


def _known(cat: str, known: Set[str]) -> bool:
    """A category in MoneyMoney's tree: its whole path, or the end of one (a name typed without its parents)."""
    n = norm_cat(cat).casefold()
    return n in known or any(k.endswith(" / " + n) for k in known)


def setup(invs: List[dict], config: dict, loose_accounts: List[dict], categories: Optional[List[dict]] = None) -> None:
    """Each investment's setup, as its page lists it ("setup"): what it needs, what it has, what Kontor proposes -- and what it
    names that MoneyMoney no longer has. Steps ("step", "state": "done" | "missing" | "optional" | "gone"):
    worth -- the account(s) that hold its worth (missing: its worth is not known); branch -- a property's category (missing:
    none of its payments counts as its own; "proposal": Kontor's, by its name); loans -- what finances it (optional);
    company -- a participation's company, whose area gives its worth (optional: the rule under Beteiligungen); payments -- the
    categories of what went in and came back (optional); calc -- a property's calculation (optional: its account after tax,
    plan vs. actual); gone -- accounts and categories it names that MoneyMoney no longer has ("names"). "proposals": the
    accounts of its area that belong to no investment and fit this one (loose). "open": the steps missing or gone."""
    props = {str(im.get("id")): im for im in config.get("real_estate") or [] if isinstance(im, dict)}
    mine = {str(iv.get("id")): iv for iv in config.get("investments") or [] if isinstance(iv, dict)}
    known = {norm_cat(str(c.get("path") or c.get("name") or "")).casefold() for c in categories or []} - {""}
    for inv in invs:
        im = props.get(str(inv.get("property"))) if inv.get("kind") == "property" else None
        iv = mine.get(str(inv.get("investment"))) if inv.get("investment") is not None else None
        offers = [x for x in loose_accounts if x.get("to") == inv["id"]]
        worth = [x["account"] for x in offers if x["kind"] == "value"]
        owes = [x["account"] for x in offers if x["kind"] == "loan"]
        steps: List[dict] = []
        steps.append(dict({"step": "worth", "state": "done" if inv.get("accounts") else "missing"}, **({"proposals": worth} if worth else {})))
        named = ([str(im["category"])] if im and im.get("category") else []) + _texts((im or iv or {}).get("categories"))
        if im is not None:
            steps.append(dict({"step": "branch", "state": "done" if named else "missing"},
                              **({"proposal": im["category_suggested"]} if not named and im.get("category_suggested") else {})))
        steps.append(dict({"step": "loans", "state": "done" if inv.get("loans") else "optional"}, **({"proposals": owes} if owes else {})))
        if inv.get("kind") == "participation":
            steps.append({"step": "company", "state": "done" if inv.get("company") else "optional"})
        if im is None:
            steps.append({"step": "payments", "state": "done" if inv.get("categories") else "optional"})
        else:
            steps.append({"step": "calc", "state": "done" if any(isinstance(k, dict) and k.get("active") for k in im.get("calcs") or []) else "optional"})
        gone = [x["name"] for x in inv.get("skipped") or [] if x.get("why") == "missing"]
        if known:
            gone += [norm_cat(c) for c in named if not _known(c, known)]
        if gone:
            steps.append({"step": "gone", "state": "gone", "names": gone})
        inv["setup"] = steps
        inv["open"] = sum(1 for s in steps if s["state"] in ("missing", "gone"))
