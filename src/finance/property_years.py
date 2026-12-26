"""A property's account by year (its tab "Rechnung"): what was booked, what the active calculation plans, one table, and the two beside
each other. It reckons nothing anew: its result is the tax overview's of that property (tax.build_tax: rent, costs, debt interest,
AfA), its cash, worth and debt are its account's (investments.account, the rows of the cash flow and the balance sheet), its plan is
realestate.berechne's -- each part adds up to its source to the cent. What the bookings do not say is None ("unknown"); a row
without an entry for a year has nothing there."""
from __future__ import annotations

from typing import Any, Callable, Dict, Iterable, List, Optional, Tuple

from excel import Fmt, Sheet
from i18n import tr
from investments import tax_among, tax_on
from model import norm_cat
from rental_form import GENERAL
from report import below, fold_text, property_branch
from tax import HOA_WORDS, reserve_category

# the rows in their order: (key, block, whether it is always shown). Sub-rows (one loan, one partner, "of which") follow theirs.
# Money out is below zero, debt too.
ROWS = (("rent", "result", True), ("costs", "result", True), ("vat", "result", False), ("interest", "result", True), ("depreciation", "result", True),
        ("result", "result", True), ("tax", "result", True), ("result_after_tax", "result", True),
        ("paid", "cash", True), ("reserve", "cash", False), ("cash_interest", "cash", True), ("repayment", "cash", True), ("cash_before", "cash", True),
        ("distribution", "cash", False), ("cashflow", "cash", True),
        ("purchase", "money", False), ("sale", "money", False), ("drawdown", "money", False), ("payoff", "money", False), ("own", "money", True),
        ("contributions", "money", False),
        ("value", "wealth", True), ("debt", "wealth", True), ("equity", "wealth", True), ("wealth_build", "wealth", True), ("roe", "wealth", True))
MAY = {key for key, _, always in ROWS if not always}
SUBS = {"costs": ("recoverable", "now", "spread")}
SUMS = ("result", "result_after_tax", "cash_before", "cashflow", "own", "equity")


def r2(x: float) -> float:
    return round(x, 2) + 0.0                             # (+ 0.0: no "-0.0")


def add(*xs: Optional[float]) -> Optional[float]:
    """Their sum to the cent -- unknown if one of them is."""
    return None if any(x is None for x in xs) else r2(sum(xs))


def to_sum(each: List[float], total: float) -> List[float]:
    """Parts rounded each alone made to add up to their total: the cent rounding leaves goes to the largest."""
    out = [r2(x) for x in each]
    if out:
        top = max(range(len(out)), key=lambda i: abs(out[i]))
        out[top] = r2(out[top] + total - sum(out))
    return out


def object_name(im: dict) -> str:
    """What the tax overview calls a property: the last level of its linked category, else its own name (tax.build_tax)."""
    return (norm_cat(str(im["category"])).split(" / ")[-1] if im.get("category") else "") or str(im.get("name") or "")


# -- what was booked ----------------------------------------------------------------------------------------------------------
def booked(o: dict, shown: dict, cats: Dict[str, dict], rate_of: Callable, beside: Callable = lambda t: 0.0) -> dict:
    """What a property's taxable result of one year is made of: o: its parts (tax.build_tax, forms), shown: its line of the tax
    overview (AfA, result), cats: how its categories are passed on to the tenants (service_charges.settings), rate_of: (tx, path,
    whether the category brings money in) -> the VAT rate in it as the VAT return reads it, beside: what of a payment holds none
    (vat.beside_in). Rent and costs as paid, with the VAT in
    each apart ("in_rent", "in_costs"); "recoverable": what is passed on, None where a category is not decided yet ("open": which)."""
    hoa = o.get("hoa") or {}
    out = {"rent": 0.0, "costs": 0.0, "now": 0.0, "vat": 0.0, "asset_vat": 0.0, "by_category": 0.0, "in_rent": 0.0, "in_costs": 0.0}
    passed, open_ = 0.0, set()
    first = min((t.booking_date.isoformat() for t, *_ in o["parts"]), default="")
    for t, path, rel, what, amount, brings in o["parts"]:
        if what in ("vat", "asset_vat"):
            out[what] += amount
            continue
        if what == "interest":
            out["by_category"] += amount
            continue
        # (on the property's own category, which says nothing of what for: by the payment's own sign, as in the cash flow)
        rent = amount > 0 if not rel else brings
        rate = rate_of(t, path, rent) or 0
        free = beside(t) if rent else 0.0
        net = r2((amount - free) / (1 + rate / 100.0)) + free
        out["rent" if rent else "costs"] += amount
        out["in_rent" if rent else "in_costs"] += r2(amount - net)
        if what == "now":
            out["now"] += amount
        if rent or what == "now":
            continue
        if hoa and any(w in rel for w in HOA_WORDS):
            passed += amount                             # (its statement says what of it is not: below)
        elif path not in cats:
            open_.add(path)
        elif cats[path]["kind"]:
            passed += amount
    spread = -sum(x["amount"] for x in o.get("spread") or [])
    out["costs"] += spread + hoa.get("reserve", 0.0) - hoa.get("used", 0.0)
    passed += hoa.get("reserve", 0.0) + hoa.get("admin", 0.0)
    out = {k: r2(v) for k, v in out.items()}
    return dict(out, spread=r2(spread), reserve=r2(hoa.get("reserve", 0.0)), recoverable=None if open_ else r2(passed), open=sorted(open_), first=first,
                interest={k: r2(v) for k, v in (o.get("interest") or {}).items()}, depreciation=r2(-float(shown.get("depreciation") or 0.0)),
                result=r2(float(shown.get("result") or 0.0)), among=[dict(x, tax=v) for x, v in zip(shown.get("among") or [], tax_among(shown))])


def from_tax(forms: dict, tax: dict, config: dict, rate_of: Callable, charges: Callable[[dict], Dict[str, dict]],
             beside: Callable = lambda t: 0.0) -> Dict[str, dict]:
    """Of the tax overview, per property id: its parts by area and year (booked) -- plain numbers, kept with the overview. An
    object two properties of one area share (the last level of both their categories) is named, not shared out ("shared"). With
    the key "": what each area has of its own beside its properties ("general": rental_form.GENERAL)."""
    props = [im for im in config.get("real_estate") or [] if isinstance(im, dict)]
    lines = {(str(e["uuid"]), int(y), n): o for e in tax.get("entities") or [] for y, d in (e.get("years") or {}).items()
             for n, o in (d.get("properties_list") or {}).items()}
    out: Dict[str, dict] = {}
    for im in props:
        name, cats = object_name(im), charges(im)
        twin = [x for x in props if x is not im and object_name(x) == name and str(x.get("area") or "") == str(im.get("area") or "")]
        got: Dict[str, Dict[str, dict]] = {}
        for (aid, y), objs in forms.items():
            o = objs.get(name) if name not in ("", GENERAL) else None
            if o is not None:
                got.setdefault(str(aid), {})[str(y)] = booked(o, lines.get((str(aid), int(y), name)) or {}, cats,
                                                              lambda t, path, brings, a=str(aid): rate_of(a, t, path, brings), beside)
        out[str(im.get("id"))] = {"areas": got, "shared": bool(twin)}
    out[""] = {"general": {a: r2(sum(o.get("result") or 0.0 for (aid, _, n), o in lines.items() if aid == a and n == GENERAL))
                           for a in {k[0] for k in lines}}}
    return out


def partner_money(cf: dict, ids: Dict[str, Dict[str, List[int]]], tx_of: Callable[[int], Any], mine: Iterable[str]) -> Dict[str, List[Tuple[str, float]]]:
    """An area's money to and from its partners, booking by booking: year -> [(category, amount)] -- of the rows of its cash flow
    that show it (financing, money of the partners) and the bookings behind them (`mine`: the area's accounts; a counter-booking
    in another area is behind its row too, not counted twice)."""
    mine, out = set(mine), {}
    for sec in cf.get("sections") or []:
        if sec.get("name") != "financing":
            continue
        for z in sec.get("rows") or []:
            if z.get("kind") != "external":
                continue
            for mk, lst in (ids.get("financing\u001f" + str(z.get("row"))) or {}).items():
                for i in dict.fromkeys(lst):
                    t = tx_of(i)
                    if t is not None and t.account_uuid in mine:
                        out.setdefault(mk[:4], []).append((norm_cat(t.category_path), t.amount))
    return out


# -- what is planned ----------------------------------------------------------------------------------------------------------
def planned(res: dict) -> Dict[int, Dict[str, Optional[float]]]:
    """The active calculation by year in the rows of the account (res: core.immo_results): its own figures, only named as the
    bookings are -- the service charges the tenants pay are rent and what they are paid for is a cost (as booked), what is
    deductible at once of buying it is a cost of its first year."""
    K, out = res["figures"], {}
    start = int(res["start"][:4])
    for j in res["years"]:
        y = j["year"]
        c: Dict[str, Optional[float]] = {
            "rent": add(j["rent"], j["recoverable_costs"]), "costs": add(j["costs"], -j["recoverable_costs"], j["immediately_deductible"]),
            "recoverable": r2(-res["utilities_month"] * j["months"]), "now": j["immediately_deductible"],
            "interest": j["interest_deductible"], "depreciation": j["depreciation"], "result": j["result"], "tax": j["tax"], "result_after_tax": j["result_after_tax"],
            "paid": add(j["rent"], j["costs"]), "reserve": j["reserve"], "cash_interest": j["interest"], "repayment": add(j["repayment"], j["special_repayment"]),
            "cash_before": j["cashflow_pre_tax"], "distribution": j["distribution"], "cashflow": j["cashflow"],
            "value": j["value"], "debt": r2(-j["remaining_debt"]), "equity": j["equity_property"], "wealth_build": j["wealth_build"]}
        if j["return_on_equity"] is not None:
            c["roe"] = j["return_on_equity"]
        each = [j["loans"][name]["interest"] if name in res["deductible_loans"] else 0.0 for name in res["loan_names"]]
        c.update({"loan:%d" % n: v for n, v in enumerate(to_sum(each, j["interest_deductible"]))})
        for n, g in enumerate(j["tax_partners"]):
            c["partner:%d" % n] = g["tax"]
        if y == start:
            c["purchase"], c["drawdown"] = r2(-K["total_investment"]), K["loans"]
        if K.get("sold") and y == K["exit_year"]:
            c["sale"], c["payoff"] = r2(K["sale_price"] - K["sale_costs"] - K["prepayment_penalty"]), r2(-j["remaining_debt"])
            c["value"] = c["debt"] = c["equity"] = 0.0       # (sold at the end of that year, its loans paid off)
        c["own"] = add(c["cash_before"], *(c.get(k) or 0.0 for k in ("purchase", "sale", "drawdown", "payoff")))
        out[y] = c
    return out


def rest_of_year(res: dict, year: int, after: str) -> Optional[Dict[str, Any]]:
    """What the active calculation plans for the months of the year after `after` (YYYY-MM) -- None: none left."""
    D = res["series_data"]
    ms = [mk for mk in D["rent"] if mk[:4] == str(year) and mk > after]
    if not ms:
        return None
    j, K = next(x for x in res["years"] if x["year"] == year), res["figures"]

    def of(d: Dict[str, float]) -> float:
        return r2(sum(d.get(mk) or 0.0 for mk in ms))
    out: Dict[str, Any] = {k: of(D[k]) for k in ("rent", "costs", "reserve", "distribution")}
    out.update(recoverable=r2(-res["utilities_month"] * len(ms)), afa=j["depreciation"], months=len(ms), first=min(ms),
               loans=[(name in res["deductible_loans"], of(D["loans"][name]["interest"]), of(D["loans"][name]["repayment"])) for name in res["loan_names"]])
    if res["start"] > after:                                     # (still to be bought this year)
        out.update(purchase=r2(-K["total_investment"]), drawdown=K["loans"], now=j["immediately_deductible"], value=j["value"])
    if K.get("sold") and K["exit_year"] == year:
        out["sale"] = r2(K["sale_price"] - K["sale_costs"] - K["prepayment_penalty"])
    return out


# -- the account --------------------------------------------------------------------------------------------------------------
def taxes(cell: dict, rate: Optional[float], partners: Optional[List[dict]], among: Optional[Dict[int, float]] = None, of: float = 0.0) -> None:
    """The tax on a year's result: in all (as the property's account has it) and each partner's part (share x result x rate, to
    the cent). None: no rate is known. A year that fell to other partners, or to other shares or rates than today's: each one's tax
    on it as booked (among: partner's row -> tax, of the result `of`), the rest of the result at today's."""
    if rate is None or cell["result"] is None:
        cell["tax"], cell["result_after_tax"] = None, None
        return
    here = r2(cell["result"] - of) if among else cell["result"]
    total = tax_on(here, rate)
    each = dict(enumerate(to_sum([-here * p["share"] * p["rate"] for p in partners], total))) if partners else {}
    if among:
        total, each = r2(total + sum(among.values())), {n: r2(each.get(n, 0.0) + among.get(n, 0.0)) for n in {*each, *among}}
    cell["tax"], cell["result_after_tax"] = total, add(cell["result"], total)
    cell.update({"partner:%d" % n: v for n, v in each.items()})


def account(im: dict, inv: Optional[dict], got: Optional[dict], res: Optional[dict], today: str, partners: Optional[List[dict]] = None,
            rate: Optional[float] = None, vat: Optional[bool] = None, money: Optional[Dict[str, List[Tuple[str, float]]]] = None,
            whole: Optional[bool] = None, loan_accounts: Optional[Dict[str, Optional[str]]] = None, sold: Optional[str] = None,
            general: float = 0.0, foreign: Optional[Dict[str, List[str]]] = None, since: str = "", own_list: bool = False) -> dict:
    """One property's account by year. im: its settings; inv: its account (investments.build); got: its parts of the tax overview
    (from_tax); res: its active calculation (core.immo_results), None without one; today: YYYY-MM-DD; partners: who is taxed on it
    ([{name, share, rate, me}], shares and rates as fractions), rate: all of them together (None: not known); vat: does its area
    file a VAT return (None: no area); money: the area's money to and from its partners (partner_money), `whole`: all of it is this
    property's (the partnership has no other investment), False: only what is booked below its category, the rest is named, None:
    the same, no partnership; loan_accounts: a calculated
    loan's name -> the name of its account (None: none linked); sold: the month it was sold in; general: the area's own costs of
    letting, of no property; foreign: what of it is kept in another currency, which Kontor does not convert: {"names": the
    accounts, "loans": those of its loans, "unknown": what is not known because of it (value, debt)}; since: the
    first month of the cash flow (what was paid before it counts in the result only: said); own_list: its calculation names partners
    of its own, who are taxed on every year of it -- else a year with other partners than today goes to those (partners.others).
    {"today": as given, "columns": [{"year", "kind"}] (actual: booked; todate: the running year as booked; total: with the plan of
    the months after this one; plan), "both_years": the years with both (named as years: the filter of the internet search takes
    them for years, not amounts), "rows": [{"key", "block", "sub", "name", "me", "a", "p", "d": {year: amount}, "t": the running
    year's total}] (a: booked, p: planned, d: booked less planned), "hints": [{"kind", ...}], "net": rent and
    costs without VAT}."""
    this, now = int(today[:4]), today[:7]
    hints: List[dict] = []
    own_cat = norm_cat(str(im.get("category") or ""))
    branches = [c for c in dict.fromkeys([own_cat] + [norm_cat(str(c)) for c in (inv or {}).get("categories") or []]) if c]
    area = str((inv or {}).get("area") or im.get("area") or "")
    by_year = {} if got is None or got["shared"] else got["areas"].get(area) or {}
    if got and got["shared"] and got["areas"].get(area):
        hints.append({"kind": "shared", "name": object_name(im)})
    others = {} if got is None or got["shared"] else {a: r2(sum(b["result"] for b in ys.values())) for a, ys in got["areas"].items() if a != area}
    others = {a: v for a, v in others.items() if v}
    if others:
        hints.append({"kind": "other_area", "areas": sorted(others), "amount": r2(sum(others.values()))})
    lines = (inv or {}).get("lines") or {}
    if not own_cat and not (inv or {}).get("categories"):
        hints.append({"kind": "no_category"})

    # rent and costs without the VAT in them, as the calculation reckons, where the area files a VAT return: what was in them
    # stands in the row of the VAT, with what was paid on to the tax office where that is booked to the property -- the result
    # stays as it is. Booked for the whole area (one return for several properties): that row holds what came in, said
    has_vat = any(b["vat"] for b in by_year.values())
    contained = r2(sum(b["in_rent"] + b["in_costs"] for b in by_year.values()))
    net = bool(vat) and (has_vat or any(b["in_rent"] or b["in_costs"] for b in by_year.values()))
    if net and not has_vat and any(b["in_rent"] for b in by_year.values()):
        hints.append({"kind": "vat_general", "amount": contained})
    elif vat is False and by_year and (has_vat or any(isinstance(x, dict) and x.get("vat") == "taxable" for x in im.get("leases") or [])):
        hints.append({"kind": "vat_unset"})

    # -- its loans: the calculation's by their names (with the account linked to each), then accounts it does not know of
    names: List[dict] = [{"key": "loan:%d" % n, "name": x, "account": (loan_accounts or {}).get(x)} for n, x in enumerate((res or {}).get("loan_names") or [])]
    known = {x["account"] for x in names if x["account"]}
    for b in by_year.values():
        for acc in b["interest"]:
            if acc not in known:
                known.add(acc)
                names.append({"key": "loan:%d" % len(names), "name": acc, "account": acc})
    if any(b["by_category"] for b in by_year.values()):
        names.append({"key": "loan:cat", "name": None, "account": None, "cat": True})
    open_loans = [x["name"] for x in names if x["account"] is None and not x.get("cat")]
    if any(b["by_category"] for b in by_year.values()):
        open_loans = []                                          # (its interest is booked by category)

    # -- the years with bookings
    active = {int(y) for y, b in by_year.items() if b["rent"] or b["costs"] or b["vat"] or b["asset_vat"] or b["by_category"] or b["interest"]}
    active |= {int(y) for k in lines for y, v in lines[k]["years"].items() if v}
    active |= {int(y) for y, b in by_year.items() if b["depreciation"]} if not active else set()
    active |= {int(y) for y, lst in (money or {}).items() if any(whole or property_branch(cat, branches) for cat, _ in lst)} if active else set()
    active = {y for y in active if y <= this}
    last = max(max(active), int(sold[:4])) if sold and active else this
    actual = list(range(min(active), min(last, this) + 1)) if active else []
    dark = {x["key"] for x in names if x["name"] in open_loans and x["account"] is None or x["account"] in ((foreign or {}).get("loans") or [])}
    if foreign and foreign["names"]:
        hints.append({"kind": "foreign", "names": foreign["names"], "unknown": foreign["unknown"]})
    if open_loans and actual:
        hints.append({"kind": "loans", "names": open_loans})

    # -- whom it is taxed at: today's partners, then who was one in a year and is none today
    people = [{"name": p["name"], "me": bool(p["me"])} for p in partners or []]
    among: Dict[int, Dict[int, float]] = {}
    fold = lambda x: str(x["name"] or "").strip().casefold()
    for y in sorted((int(x) for x in by_year), reverse=True):
        here = [dict(x, name=str(x["name"] or "").strip() or "Gesellschafter") for x in ([] if own_list else by_year[str(y)].get("among") or [])]
        for x in sorted(here, key=lambda x: not x["me"]):        # (you first; two of one name: each a row of its own)
            free = [i for i in range(len(people)) if i not in among.get(y, {})]
            n = next((i for i in free if x["me"] and people[i]["me"]), None)
            for mine in (False, True):
                n = next((i for i in free if people[i]["me"] is mine and fold(people[i]) == fold(x)), None) if n is None else n
            if n is None:
                n = len(people)
                people.append({"name": x["name"], "me": bool(x["me"])})
            among.setdefault(y, {})[n] = x["tax"]

    A: Dict[int, Dict[str, Optional[float]]] = {}
    cost_before = cash_so_far = 0.0
    prev_debt: Optional[float] = 0.0
    unknown = list((inv or {}).get("unknown") or [])
    elsewhere = 0.0
    open_cats: set = set()

    def reserve_part(p: dict) -> bool:
        b = property_branch(p["name"], branches)
        rel = (below(p["name"], b) or "") if b and b == own_cat else p["name"]
        return reserve_category(fold_text(rel))

    def finish(c: dict, base: Optional[float]) -> None:
        """The sums of a year's cash and what follows from them; base: the money of one's own in it (its return's)."""
        c["cash_before"] = add(c["paid"], c["reserve"], c["cash_interest"], c["repayment"])
        c["cashflow"] = add(c["cash_before"], c["distribution"])
        c["own"] = add(c["cash_before"], c["purchase"], c["sale"], c["drawdown"], c["payoff"])
        c["wealth_build"] = add(c["cashflow"], -c["repayment"])
        c["equity"] = add(c["value"], c["debt"])
        if base is None or c["wealth_build"] is None:
            c["roe"] = None
        elif base > 0:
            c["roe"] = round(c["wealth_build"] / base, 4)

    for y in actual:
        ys, b = str(y), by_year.get(str(y))
        c: Dict[str, Optional[float]] = {k: 0.0 for k, _, _ in ROWS if k != "roe"}
        A[y] = c
        if b:
            c["rent"], c["costs"] = (r2(b["rent"] - b["in_rent"]), r2(b["costs"] - b["in_costs"])) if net else (b["rent"], b["costs"])
            c["vat"] = r2(b["vat"] + b["asset_vat"] + (b["in_rent"] + b["in_costs"] if net else 0.0))
            c["recoverable"], c["now"], c["spread"] = b["recoverable"], b["now"], b["spread"]
            open_cats |= set(b["open"])
            for x in names:
                c[x["key"]] = b["by_category"] if x.get("cat") else None if x["key"] in dark else b["interest"].get(x["account"], 0.0)
            c["interest"] = r2(b["by_category"] + sum(b["interest"].values()))
            c["depreciation"], c["result"] = b["depreciation"], b["result"]
        elif got and got["shared"]:
            c.update({k: None for k, block, _ in ROWS if block == "result"}, recoverable=None)
        taxes(c, rate, partners, among.get(y), c["result"])

        # the cash: its account's lines, what went into a reserve apart
        def line(*keys: str) -> float:
            return r2(sum(lines[k]["years"].get(ys, 0.0) for k in keys)) if lines else 0.0
        kept = r2(sum(p["years"].get(ys, 0.0) for k in ("income", "costs") for p in lines[k]["parts"] if reserve_part(p)) if lines else 0.0)
        c["reserve"] = r2(kept - (b["reserve"] if b else 0.0))
        c["paid"] = r2(line("income", "costs", "vat") - c["reserve"])
        c["payoff"] = r2(((inv or {}).get("payoff") or {}).get(ys, 0.0))
        c["cash_interest"], c["repayment"] = line("interest"), r2(line("repayment") - c["payoff"])
        c["purchase"], c["sale"], c["drawdown"] = line("price", "purchase_costs"), line("proceeds", "sale_costs"), line("drawdown")
        for cat, amount in (money or {}).get(ys, []):
            if whole or property_branch(cat, branches):
                c["distribution" if amount < 0 else "contributions"] += amount
            elif amount < 0 and whole is False:
                elsewhere += amount
        c["distribution"], c["contributions"] = r2(c["distribution"]), r2(c["contributions"])
        state = ((inv or {}).get("years") or {}).get(ys) or {"value": None, "debt": None}
        c["value"], c["debt"] = state["value"], None if state["debt"] is None else r2(-state["debt"])
        # the money of one's own in it: what it cost before this year less the debt then, with the cash kept in it since -- and what
        # this year's purchase takes beyond its loans (as the calculation has it: equity with closing costs + wealth built up)
        base = None if "purchase" in unknown or not inv or prev_debt is None else r2(
            cost_before + prev_debt + cash_so_far + max(-c["purchase"] - c["drawdown"], 0.0))
        c["_base"] = 0.0 if sold and y > int(sold[:4]) else base
        finish(c, c["_base"])
        cost_before, cash_so_far, prev_debt = r2(cost_before - c["purchase"]), r2(cash_so_far + c["cashflow"]), c["debt"]

    # -- the plan, and the running year with the rest of it
    P = planned(res) if res else {}
    T: Optional[Dict[str, Optional[float]]] = None
    rest = rest_of_year(res, this, now) if res and this in A and not sold else None
    if rest:
        a = A[this]
        T = {k: a.get(k, 0.0) for k in a if not k.startswith(("partner:", "_")) and k != "roe"}
        T["rent"], T["costs"] = add(a["rent"], rest["rent"]), add(a["costs"], rest["costs"], rest.get("now", 0.0))
        T["recoverable"], T["now"] = add(a.get("recoverable", 0.0), rest["recoverable"]), add(a.get("now", 0.0), rest.get("now", 0.0))
        deductible = 0.0
        for n, (counts, interest, repaid) in enumerate(rest["loans"]):
            deductible += interest if counts else 0.0
            T["loan:%d" % n] = add(a.get("loan:%d" % n, None if "loan:%d" % n in dark else 0.0), interest if counts else 0.0)
            T["cash_interest"], T["repayment"] = add(T["cash_interest"], interest), add(T["repayment"], repaid)
            T["debt"] = add(T["debt"], -repaid)
        T["interest"] = add(a["interest"], deductible)
        if str(this) not in by_year and a["depreciation"] is not None:
            T["depreciation"] = rest["afa"]                      # (nothing of it in the tax yet this year: the calculation's)
        T["result"] = add(*(T[k] for k in ("rent", "costs", "vat", "interest", "depreciation")))
        taxes(T, rate, partners, among.get(this), a["result"])
        T["paid"], T["reserve"] = add(a["paid"], rest["rent"], rest["costs"]), add(a["reserve"], rest["reserve"])
        T["distribution"] = add(a["distribution"], rest["distribution"])
        for k in ("purchase", "drawdown", "sale"):
            T[k] = add(a[k], rest.get(k, 0.0))
        if "purchase" in rest:
            T["value"], T["debt"] = add(T["value"], rest["value"]), add(T["debt"], -rest["drawdown"])
        if T["debt"] is not None:
            T["debt"] = min(T["debt"], 0.0)                      # (repaid before the plan had it so: nothing is owed)
        if "sale" in rest:
            T["payoff"], T["value"], T["debt"] = add(T["payoff"], T["debt"]), 0.0, 0.0
        finish(T, None if a["_base"] is None else r2(a["_base"] + max(-rest.get("purchase", 0.0) - rest.get("drawdown", 0.0), 0.0)))

    # -- what is missing, said
    if not res:
        hints.append({"kind": "no_calc"})
    if actual and rate is None:
        hints.append({"kind": "no_rate"})
    if open_cats:
        hints.append({"kind": "charges", "names": sorted(open_cats)})
    if r2(elsewhere):
        hints.append({"kind": "partners", "amount": r2(elsewhere)})
    if general and actual:
        hints.append({"kind": "general", "amount": general})
    if any(b["first"] and b["first"][:7] < since for b in by_year.values()):
        hints.append({"kind": "since", "month": since})
    if sold:
        hints.append({"kind": "sold", "month": sold})

    # -- the columns and the rows
    columns = []
    for y in sorted(set(actual) | {y for y in P if not sold or y not in A and y < min(actual or [this])}):
        if y in A:
            columns.append({"year": y, "kind": "todate" if y == this else "actual"})
            if y == this and T is not None:
                columns.append({"year": y, "kind": "total"})
        else:
            columns.append({"year": y, "kind": "plan"})
    compare = [y for y in actual if y in P]
    subs = {"costs": [{"key": k} for k in SUBS["costs"]],
            "interest": [{"key": x["key"], "name": x["name"]} for x in names] if len(names) > 1 else [],
            "tax": [{"key": "partner:%d" % n, "name": p["name"], "me": p["me"]} for n, p in enumerate(people)] if len(people) > 1 else []}
    rows = []
    for key, block, always in ROWS:
        for sub in [None] + subs.get(key, []):
            k = sub["key"] if sub else key
            row: Dict[str, Any] = dict({"key": k, "block": block}, **({"sub": True, **{x: v for x, v in sub.items() if x != "key" and v}} if sub else {}))
            given = lambda c, kk=k: kk in c and (c[kk] is None or abs(c[kk]) >= (0.00005 if kk == "roe" else 0.005))
            row["a"] = {str(y): A[y][k] for y in actual if given(A[y])}
            row["p"] = {str(y): P[y][k] for y in P if given(P[y])}
            if T is not None and given(T):
                row["t"] = T[k]
            if not (row["a"] or row["p"] or "t" in row) and (sub or not always):
                continue
            row["d"] = {}
            for y in compare:
                is_ = T if y == this and T is not None else A[y]
                if k == "roe" and (k not in is_ or k not in P[y]):
                    continue
                a, p = is_.get(k, 0.0), P[y].get(k, 0.0)
                v = None if a is None or p is None else round(a - p, 4) if k == "roe" else r2(a - p)
                if v is None or v:
                    row["d"][str(y)] = v
            rows.append(row)
    return {"today": today, "columns": columns, "both_years": compare, "rows": rows, "hints": hints, "net": net, "unknown": [k for k in unknown if actual]}


# -- as a workbook --------------------------------------------------------------------------------------------------------------
def sheets(acc: dict) -> List[Sheet]:
    """The table as on its page, to the cent: every column; then each year with both beside each other (planned, booked, Δ)."""
    this = int(acc["today"][:4])
    total = any(c["kind"] == "total" for c in acc["columns"])

    def label(r: dict) -> str:
        if r["key"].startswith("partner:"):
            name = "%s (%s)" % (r["name"], tr("re_ich")) if r.get("me") else str(r["name"] or "")
        else:
            name = tr("iy_loan_cat") if r["key"] == "loan:cat" else str(r["name"] or "") if r["key"].startswith("loan:") else tr("iy_%s" % r["key"])
        return "   " + name if r.get("sub") else name

    def cell(r: dict, of: dict, y: Any) -> Any:
        v = of.get(y, None if r["key"] == "roe" else 0.0)
        if v is None:
            return tr("unbekannt") if y in of else ""
        return Fmt(v, "0.0%") if r["key"] == "roe" else v

    def table(cols: List[Tuple[str, str, str]]) -> Tuple[List[str], List[list], List[int]]:
        rows, bold, block = [], [], ""
        for r in acc["rows"]:
            if (r.get("sub") or r["key"] in MAY) and not any(r.get("t", 0.0) != 0.0 if part == "t" else r[part].get(y, 0.0) != 0.0 for _, part, y in cols):
                continue                                 # (nothing of it in these columns)
            if r["block"] != block:
                block = r["block"]
                bold.append(len(rows))
                rows.append([tr("iy_b_%s" % block)])
            if r["key"] in SUMS:
                bold.append(len(rows))
            rows.append([label(r)] + [cell(r, {"t": r["t"]} if part == "t" and "t" in r else r[part] if part != "t" else {}, y) for _, part, y in cols])
        return [""] + [c[0] for c in cols], rows, bold

    def head(y: int, kind: str) -> str:
        return "%d %s" % (y, tr("iy_%s" % kind))
    every = [(head(c["year"], c["kind"]), "t", "t") if c["kind"] == "total" else (head(c["year"], c["kind"]), "p" if c["kind"] == "plan" else "a", str(c["year"]))
             for c in acc["columns"]]
    both: List[Tuple[str, str, str]] = []
    for y in acc["both_years"]:
        have = (head(y, "total"), "t", "t") if y == this and total else (head(y, "todate" if y == this else "actual"), "a", str(y))
        both += [(head(y, "soll"), "p", str(y)), have, ("%d \u0394" % y, "d", str(y))]
    out = []
    for name, cols in ((tr("iy_tab"), every), (tr("soll_ist"), both)):
        if cols or not out:
            header, rows, bold = table(cols)
            out.append(Sheet(name, header, rows, widths=[38] + [15] * len(cols), bold_rows=bold))
    return out
