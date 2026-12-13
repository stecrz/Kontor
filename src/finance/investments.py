"""Investment accounts: for each investment -- a property, a participation -- what was paid for it, what it cost and brought,
what it is worth and owes today, and what came of it (the same account for every kind). Every payment is taken from the rows of
the area's cash flow (report.classify: the rows the statement shows, so the two agree to the cent), worth and debt from its
balance sheet. Nothing is estimated: what the bookings do not say is None ("unknown")."""
from __future__ import annotations

from datetime import date, timedelta
from typing import Callable, Dict, Iterable, List, Optional, Set, Tuple

from model import Ledger, norm_cat
from report import purchase_kind

# the payments of an investment, each a line of its account (money out below zero, as in the cash flow)
CASH = ("price", "purchase_costs", "proceeds", "income", "costs", "interest", "repayment", "drawdown")
MIN_MONTHS = 12                    # a return per year only from a full year on (a shorter time is not put on a year)


def _under(cat: str, branches: Iterable[str]) -> bool:
    c = cat.casefold()
    return any(c == b or c.startswith(b + " / ") for b in branches)


def flows(ds: dict, asset: Optional[str], loans: Set[str], branches: List[str]) -> Tuple[Dict[str, Dict[str, Dict[str, float]]], Dict[str, float]]:
    """The investment's payments from the cash flow of its area: line -> part (the cash flow row, or the category within a
    row) -> month -> amount. Its own are the rows of its account (what was paid into it or came out of it), the rows of its
    loans, and whatever a category below one of its branches says -- each amount once. With them, per month, what a loan
    kept by categories alone (no account) was taken up by and repaid."""
    out: Dict[str, Dict[str, Dict[str, float]]] = {k: {} for k in CASH}
    loose: Dict[str, float] = {}
    branches = [b.casefold() for b in branches if b]

    def put(line: str, part: str, amounts: dict) -> None:
        for mk, a in amounts.items():
            if a:
                m = out[line].setdefault(part, {})
                m[mk] = round(m.get(mk, 0.0) + a, 2)

    def bought(cat: str, part: str, amounts: dict) -> None:
        if purchase_kind(cat) == "costs":
            put("purchase_costs", part, amounts)
            return
        put("price", part, {mk: a for mk, a in amounts.items() if a < 0})
        put("proceeds", part, {mk: a for mk, a in amounts.items() if a > 0})

    for sec in (ds.get("cashflow") or {}).get("sections") or []:
        s = sec.get("name")
        if s not in ("income", "expenses", "investing", "financing"):
            continue                                    # (changes in value and what is unclear are no payments of it)
        for z in sec.get("rows") or []:
            kind, acc, det = z.get("kind"), z.get("account"), z.get("details") or []
            if s == "investing":
                cat = str(z.get("row") or "").split(" → ")[0] if kind == "category" else ""
                if asset and acc == asset:
                    bought(cat, z["row"], z["amounts"])
                elif kind == "category" and not acc and not det and _under(cat, branches):
                    bought(cat, z["row"], z["amounts"])          # (no account named for it: still what was paid for it)
                else:
                    for d in det:
                        if _under(d["category"], branches):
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
                        if _under(d["category"], branches):
                            put(kind, d["category"], d["amounts"])
                            if kind != "interest":
                                for mk, a in d["amounts"].items():
                                    loose[mk] = round(loose.get(mk, 0.0) + a, 2)
            else:
                for d in det:
                    if _under(d["category"], branches):
                        put("income" if s == "income" else "costs", d["category"], d["amounts"])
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


def account(ds: dict, roles: Dict[str, str], asset: Optional[str], loans: Iterable[str], branches: List[str],
            before: Optional[Callable[[str], Optional[float]]] = None) -> dict:
    """One investment's account from its area's dataset: the lines with their parts and years, what was paid for it without
    money of yours (a loan paid out to the seller), its worth, debt and equity now and at each year's end, and the result.
    `before`: what it was worth before a month began (None: not known)."""
    cf = ds.get("cashflow") or {}
    months: List[str] = list(ds.get("months") or [])
    loans = {u for u in loans if u}
    bal = {r["id"]: r for r in (ds.get("balance") or {}).get("rows") or [] if not r.get("group")}
    # paid by a loan directly (the bank pays the seller: no money of yours moved, the cash flow shows nothing): counted as the
    # loan paid out and the price paid with it -- both, so the payments still add up to your own money; that loan is its loan
    direct: List[tuple] = []
    for m in cf.get("noncash") or []:
        if asset and m.get("to") == asset and roles.get(m.get("from")) == "liabilities":
            direct.append((m["from"], m["month"], (("price", -m["amount"]), ("drawdown", m["amount"]))))
        elif asset and m.get("from") == asset and roles.get(m.get("to")) == "liabilities":
            direct.append((m["to"], m["month"], (("proceeds", m["amount"]), ("repayment", -m["amount"]))))
    loans |= {d[0] for d in direct}
    parts, loose = flows(ds, asset, loans, branches)
    marked: Set[tuple] = set()
    by_loan = 0.0
    for other, mk, pair in direct:
        name = str((bal.get(other) or {}).get("name") or other)
        for line, a in pair:
            month = parts[line].setdefault(name, {})
            month[mk] = round(month.get(mk, 0.0) + a, 2)
            marked.add((line, name))
        by_loan = round(by_loan + (pair[1][1] if pair[0][0] == "price" else 0.0), 2)
    lines = {}
    net: Dict[str, float] = {}
    for key in CASH:
        total: Dict[str, float] = {}
        for amounts in parts[key].values():
            for mk, a in amounts.items():
                total[mk] = round(total.get(mk, 0.0) + a, 2)
                net[mk] = round(net.get(mk, 0.0) + a, 2)
        lines[key] = {"total": round(sum(total.values()), 2), "years": _by_year(total),
                      "parts": [dict({"name": name, "total": round(sum(a.values()), 2), "years": _by_year(a)}, **({"direct": True} if (key, name) in marked else {}))
                                for name, a in sorted(parts[key].items())]}
    own = round(sum(net.values()), 2)
    paid_in = round(-sum(a for a in net.values() if a < 0), 2)
    returned = round(sum(a for a in net.values() if a > 0), 2)

    # worth and debt: the balance sheet's month ends (an account it does not hold, or a month before its first balance: unknown)

    def at(u: str, mk: str) -> Optional[float]:
        r = bal.get(u)
        if r is None or (r.get("projected_before") and mk < r["projected_before"]):
            return None
        v = (r.get("amounts") or {}).get(mk)
        return None if v is None else float(v)
    # a loan kept by categories only (no account): what was taken up less what was repaid -- known only with its drawdown booked
    by_cat = bool(parts["drawdown"] or parts["repayment"]) and any(loose.values())
    loose_known = not by_cat or any(a > 0 for a in loose.values())

    def state(mk: str) -> dict:
        value = at(asset, mk) if asset else None
        debts = [at(u, mk) for u in sorted(loans)]
        debt = None if any(d is None for d in debts) or not loose_known else round(
            -sum(debts) + sum(a for m, a in loose.items() if m <= mk), 2)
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
            if was is None or abs(was) >= 0.005 or any(abs(at(asset, mk) or 0.0) >= 0.005 for mk in earlier) \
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
    return {"lines": lines, "own": {"total": own, "years": own_years}, "results": results, "paid_in": paid_in, "returned": returned, "paid_for": paid_for, "by_loan": by_loan,
            "value": now["value"], "debt": now["debt"], "equity": now["equity"], "years": years, "first": first,
            "loans": sorted(loans), "debt_by_category": by_cat,
            "result": round(now["equity"] + own, 2) if known else None,
            "multiple": round((returned + now["equity"]) / paid_in, 2) if known and paid_in > 0 else None,
            "irr": irr(series) if known else None, "unknown": unknown}


def build(ledger: Ledger, config: dict, datasets: Dict[str, dict], bereiche: List[dict], roles: Dict[str, str]) -> List[dict]:
    """Every investment with its account: the properties (their category, the account that holds their value, their loans) and
    every account that is a participation (its branches: the categories whose target account it is). In the order of the
    areas, properties first."""
    area_of = {a.uuid: str(b["id"]) for b in bereiche for a in b["leaves"]}
    order = {a.uuid: i for i, a in enumerate(a for b in bereiche for a in b["leaves"])}

    def uid(ref) -> Optional[str]:
        try:
            return ledger.resolve(str(ref)).uuid if ref else None
        except KeyError:
            return None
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

    def before(ds: dict, u: Optional[str]) -> Callable[[str], Optional[float]]:
        """What the account held before a month began: by its own bookings where they give its balances (before its first
        one: its opening balance in MoneyMoney), else the balance sheet's month end before it (none: not known)."""
        row = next((r for r in (ds.get("balance") or {}).get("rows") or [] if r.get("id") == u and not r.get("group")), None)

        def was(mk: str) -> Optional[float]:
            y, m = int(mk[:4]), int(mk[5:7])
            if not u or row is None:
                return None
            if not row.get("depot") and row.get("history_source") == "transactions":
                return ledger.balance_at(u, date(y, m, 1) - timedelta(days=1))
            prev = "%04d-%02d" % ((y - 1, 12) if m == 1 else (y, m - 1))
            if row.get("projected_before") and prev < row["projected_before"]:
                return None
            return (row.get("amounts") or {}).get(prev)
        return was
    out: List[dict] = []
    taken: Set[str] = set()
    for im in config.get("real_estate") or []:
        if not isinstance(im, dict):
            continue
        asset = uid(im.get("property_account"))
        bid = str(im.get("area") or "") if str(im.get("area") or "") in datasets else area_of.get(asset or "")
        ds = datasets.get(bid or "")
        if not ds or "error" in ds:
            continue
        if asset and area_of.get(asset) != bid:
            asset = None                                # (an account of another area: its rows are not in this cash flow)
        if asset:
            taken.add(asset)
        own = ([norm_cat(str(im["category"]))] if im.get("category") else []) + branches.get(asset or "", [])
        loans = [uid(ref) for ref in (im.get("loan_accounts") or {}).values()]
        out.append(dict(account(ds, roles, asset, [u for u in loans if u and area_of.get(u) == bid], own, before(ds, asset)),
                        id="property:%s" % im.get("id"), kind="property", name=str(im.get("name") or ""), area=bid, account=asset,
                        property=im.get("id"), categories=own))
    for b in bereiche:
        ds = datasets.get(str(b["id"]))
        if not ds or "error" in ds:
            continue
        for a in sorted(b["leaves"], key=lambda x: order[x.uuid]):
            if roles.get(a.uuid) != "participations" or a.uuid in taken:
                continue
            own = branches.get(a.uuid, [])
            acc = account(ds, roles, a.uuid, [], own, before(ds, a.uuid))
            if not acc["value"] and not acc["first"]:
                continue                                # nothing in it and nothing ever paid: no investment (yet)
            out.append(dict(acc, id="account:%s" % a.uuid, kind="participation", name=a.name, area=str(b["id"]), account=a.uuid,
                            company=firms.get(a.uuid) or None, categories=own))
    return out
