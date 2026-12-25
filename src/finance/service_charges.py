"""Service charge statements (Betriebskostenabrechnung, Nebenkostenabrechnung) of a property: for a period of twelve months,
the costs that may be passed on to its tenants -- from its categories, each marked with its kind (§ 2 BetrKV), and entered by
hand (the statement of the owners' association, the meter reading service) --, each split among the leases by its key (area,
units, persons, consumption, direct amounts), the share of empty space the owner's (BGH VIII ZR 159/05); per lease its costs
(without VAT plus VAT where the landlord opted for it, else with the VAT paid), the advances due and paid, what is owed or
refunded, a new advance as a proposal (§ 560 Abs. 4 BGB) and by when the statement must reach the tenant (§ 556 Abs. 3 BGB:
twelve months after the period; for a home, later claims are lost). What a statement must hold (BGH): the total costs, the key
and its totals, the tenant's share, the advances deducted. Pure data in, plain results out: no file, no network, no clock.

Config (real_estate[i].charges):
{"start": 1,                     -- the month the period begins (1: the calendar year)
 "area": null, "units": null,    -- the building's whole area (m²) and units, empty ones included (null: as the leases name them)
 "cats": {"<category path>": {"kind": "2", "key": "area", "fixed": null, "unit": "", "s35a": "", "labour": null}},   -- kind "": not passed on
 "periods": {"2026-01": {"items": [{"id": "h1", "name": "…", "kind": "2", "amount": 312.4, "rate": 7, "key": "area", …}],
                         "persons": {"<lease>": 2}, "persons_total": null, "values": {"<item>": {"<lease>": 12.5, "total": 40}},
                         "prepaid": {"<lease>": 1200}, "skip": [<booking id>], "done": {"<lease>": "2027-02-01"}}}}
An item of a category is "c:<its path>", one entered by hand its id. Amounts in euros; costs are positive.
"""
from __future__ import annotations

import calendar
import math
import re
from datetime import date
from fractions import Fraction
from typing import Any, Dict, Iterable, List, Optional, Tuple

import leases

KINDS = tuple(str(n) for n in range(1, 18)) + ("admin", "upkeep")
COMMERCIAL_ONLY = ("admin", "upkeep")            # passed on to business tenants only (a lease that does not agree to it: key "direct") -- never for a home
HEATING = ("4", "5", "6")
KEYS = ("area", "units", "persons", "consumption", "direct")
TIMED = ("area", "units", "persons")             # by the days each lease ran in the period
MEASURED = ("housing", "commercial", "other")    # units with area that count (a parking space or a cellar has no living area)
S35A = ("", "service", "craft")                  # § 35a Abs. 2 EStG (household services) / Abs. 3 (tradesmen's work)
NAMES = {"1": "Grundsteuer", "2": "Wasserversorgung", "3": "Entwässerung", "4": "Heizung", "5": "Warmwasser",
         "6": "Heizung und Warmwasser", "7": "Aufzug", "8": "Straßenreinigung und Müllbeseitigung",
         "9": "Gebäudereinigung und Ungezieferbekämpfung", "10": "Gartenpflege", "11": "Beleuchtung", "12": "Schornsteinreinigung",
         "13": "Sach- und Haftpflichtversicherung", "14": "Hauswart", "15": "Antenne und Verteilanlage", "16": "Wäschepflege",
         "17": "Sonstige Betriebskosten", "admin": "Verwaltungskosten", "upkeep": "Instandhaltung"}
KEY_NAMES = {"area": "Fläche", "units": "Einheiten", "persons": "Personen", "consumption": "Verbrauch", "direct": "direkt"}
MAX_ITEMS = 100
DEADLINE_MONTHS = 12                             # § 556 Abs. 3 S. 2 BGB
HEATING_FIXED = (30, 50)                         # § 7 Abs. 1 HeizkostenV: 50 to 70 % by consumption, the rest by area
MONTH = re.compile(r"(19|20|21)\d{2}-(0[1-9]|1[0-2])")

# what a category's name says it is (its levels below the property, folded) -- a proposal only, until you confirm it
GUESS = ((r"heizung und warmwasser|heizung/warmwasser|waerme und warmwasser", "6"), (r"warmwasser", "5"),
         (r"abwasser|entwaesser|kanal|niederschlag|schmutzwasser|regenwasser", "3"), (r"wasser", "2"),
         (r"heiz|fernwaerme|waerme|brennstoff|pellet|erdgas|\bgas\b", "4"), (r"grundsteuer|grundbesitzabgabe", "1"),
         (r"aufzug|fahrstuhl|\blift", "7"), (r"muell|abfall|strassenreinig|entsorgung", "8"),
         (r"treppenhaus|gebaeudereinig|hausreinig|reinigung|ungeziefer|schaedling", "9"), (r"garten|gruenanlage|gruenpflege", "10"),
         (r"allgemeinstrom|hausstrom|beleuchtung|\bstrom", "11"), (r"schornstein|kaminkehr|kaminfeger", "12"),
         (r"versicherung", "13"), (r"hausmeister|hauswart", "14"), (r"antenne|kabel|breitband", "15"),
         (r"waesche|waschkueche|waschmaschin", "16"))


def fold(s: str) -> str:
    return (s or "").lower().replace("ä", "ae").replace("ö", "oe").replace("ü", "ue").replace("ß", "ss")


def guess(rel: str) -> str:
    """The kind a category's name suggests ("" where none: not passed on)."""
    f = fold(rel)
    return next((k for pat, k in GUESS if re.search(pat, f)), "")


def default_key(kind: str) -> str:
    """Heating and hot water by the amounts of the meter reading service (§ 7 HeizkostenV); the rest by area (§ 556a BGB)."""
    return "direct" if kind in HEATING else "area"


# -- reading what is kept ----------------------------------------------------------------------------------------------------
def _num(v: Any, lo: float, hi: float, whole: bool = False) -> Optional[float]:
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return None
    try:
        if not math.isfinite(v) or not lo <= v <= hi:
            return None
    except OverflowError:
        return None
    if whole and v != int(v):
        return None
    return int(v) if whole else float(v)


def _bad(strict: bool, key: str) -> None:
    if strict:
        raise ValueError(key)


def _text(v: Any, n: int) -> str:
    return " ".join(str(v).split())[:n] if isinstance(v, str) else ""


def cat_setting(raw: Any, strict: bool = False) -> Optional[dict]:
    """How a category is passed on: kind ("" not at all), key, fixed share by area (%, consumption), unit of its consumption,
    § 35a and the share of labour in it (%). None where it cannot be read (strict: ValueError)."""
    if not isinstance(raw, dict):
        _bad(strict, "sc_err_setting")
        return None
    kind = raw.get("kind") if raw.get("kind") in KINDS + ("",) else None
    if kind is None:
        _bad(strict, "sc_err_kind")
        return None
    key = raw.get("key") if raw.get("key") in KEYS else default_key(kind)
    if strict and raw.get("key") not in (None, "") + KEYS:
        raise ValueError("sc_err_key")
    out = {"kind": kind, "key": key, "fixed": None, "unit": _text(raw.get("unit"), 12), "s35a": "", "labour": None}
    if raw.get("fixed") not in (None, ""):
        out["fixed"] = _num(raw.get("fixed"), 0, 100)
        if out["fixed"] is None:
            _bad(strict, "sc_err_fixed")
    if raw.get("s35a") in S35A:
        out["s35a"] = raw["s35a"]
    elif raw.get("s35a") not in (None,):
        _bad(strict, "sc_err_s35a")
    if raw.get("labour") not in (None, ""):
        out["labour"] = _num(raw.get("labour"), 0, 100)
        if out["labour"] is None:
            _bad(strict, "sc_err_labour")
    return out


def hand_item(raw: Any, strict: bool = False) -> Optional[dict]:
    """A cost entered by hand for a period: its name, kind (never ""), amount (with the VAT in it) and VAT rate, and how it is
    passed on (cat_setting)."""
    s = cat_setting(raw, strict)
    if s is None or not s["kind"]:
        _bad(strict, "sc_err_kind")
        return None
    name = _text(raw.get("name"), 120)
    amount = _num(raw.get("amount"), -1e9, 1e9)
    rate = raw.get("rate") if raw.get("rate") in (0, 7, 19) and raw.get("rate") is not False else None          # (false counts as 0 in Python)
    if amount is None:
        _bad(strict, "sc_err_amount")
        return None
    if rate is None:
        if strict and raw.get("rate") not in (None, ""):
            raise ValueError("sc_err_rate")
        rate = 0
    return dict(s, id=_text(raw.get("id"), 12), name=name, amount=round(amount, 2), rate=rate)


def _values(raw: Any) -> Dict[str, float]:
    out: Dict[str, float] = {}
    for k, v in (raw.items() if isinstance(raw, dict) else ()):
        x = _num(v, 0, 1e9)
        if isinstance(k, str) and len(k) <= 40 and x is not None:
            out[k] = x
    return out


def period_settings(raw: Any) -> dict:
    """What is kept for one period: the costs entered by hand, persons per lease (and in the whole building), the values of
    consumption and direct amounts per item and lease, advances paid entered by hand, bookings left out, statements done
    elsewhere -- what cannot be read is dropped."""
    raw = raw if isinstance(raw, dict) else {}
    items = [x for x in (hand_item(r) for r in raw.get("items") or [] if isinstance(r, dict)) if x and x["id"]][:MAX_ITEMS]
    values = {k: _values(v) for k, v in (raw.get("values") or {}).items() if isinstance(k, str) and len(k) <= 600} if isinstance(raw.get("values"), dict) else {}
    done = {k: v for k, v in (raw.get("done") or {}).items() if isinstance(k, str) and isinstance(v, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", v)} \
        if isinstance(raw.get("done"), dict) else {}
    return {"items": items, "persons": _values(raw.get("persons")), "persons_total": _num(raw.get("persons_total"), 0.01, 1e6),
            "values": values, "prepaid": _values(raw.get("prepaid")),
            "skip": sorted({int(x) for x in raw.get("skip") or [] if isinstance(x, int) and not isinstance(x, bool)}), "done": done}


def settings(raw: Any) -> dict:
    """A property's settings of its statements (real_estate[i].charges), with only what it holds rightly."""
    raw = raw if isinstance(raw, dict) else {}
    start = _num(raw.get("start"), 1, 12, whole=True) or 1
    cats = {}
    for k, v in (raw.get("cats") or {}).items() if isinstance(raw.get("cats"), dict) else ():
        s = cat_setting(v)
        if isinstance(k, str) and 0 < len(k) <= 600 and s is not None:
            cats[k] = s
    per = {}
    for k, v in (raw.get("periods") or {}).items() if isinstance(raw.get("periods"), dict) else ():
        if isinstance(k, str) and MONTH.fullmatch(k):
            per[k] = period_settings(v)
    return {"start": int(start), "area": _num(raw.get("area"), 0.01, 1e7), "units": _num(raw.get("units"), 1, 1e5, whole=True),
            "cats": cats, "periods": per}


# -- periods -----------------------------------------------------------------------------------------------------------------
def period_of(start: int, year: int) -> Tuple[int, int]:
    """The months (as leases.month_key counts them) of the period beginning in the given year."""
    a = year * 12 + start - 1
    return a, a + 11


def key_of(a: int) -> str:
    return leases.month_of(a)


def period_containing(start: int, m: int) -> Tuple[int, int]:
    a = m - ((m - (start - 1)) % 12)
    return a, a + 11


def month_days(k: int) -> int:
    return calendar.monthrange(k // 12, k % 12 + 1)[1]


def last_day(k: int) -> date:
    return date(k // 12, k % 12 + 1, month_days(k))


def deadline(end: int) -> date:
    """§ 556 Abs. 3 S. 2 BGB: the end of the twelfth month after the period."""
    return last_day(end + DEADLINE_MONTHS)


def lease_months(lz: dict, a: int, b: int) -> List[int]:
    s = leases.month_key(lz["start"])
    e = leases.month_key(lz["end"]) if lz.get("end") else b
    return list(range(max(a, s), min(b, e) + 1))


def housing(lz: dict) -> bool:
    """A lease of a home (any unit a home): the rules for homes hold for all of it."""
    return any(u["kind"] == "housing" for u in lz.get("units") or [])


def lease_area(lz: dict) -> Fraction:
    return sum((Fraction(repr(float(u["area_sqm"] or 0))) for u in lz.get("units") or [] if u["kind"] in MEASURED), Fraction(0))


def area_unknown(lz: dict) -> bool:
    """A unit that counts by area (a home, a shop, other space) without its m² on the lease: its share by area is not known."""
    return any(u["kind"] in MEASURED and not u["area_sqm"] for u in lz.get("units") or [])


def apportion(exact_shares: Dict[str, Fraction]) -> Dict[str, Fraction]:
    """Shares to the cent that add up to their exact sum rounded to the cent (largest remainder -- rounding each alone could
    bill the tenants together a cent more than the cost); each at most a cent from its exact value."""
    if not exact_shares:
        return {}
    neg = sum(exact_shares.values(), Fraction(0)) < 0
    sh = {k: (-v if neg else v) for k, v in exact_shares.items()}
    target = cents(sum(sh.values(), Fraction(0))) * 100
    base = {k: Fraction(math.floor(v * 100)) for k, v in sh.items()}
    left = int(target - sum(base.values(), Fraction(0)))
    order = sorted(sh, key=lambda k: (-(sh[k] * 100 - base[k]), k))
    for k in order[:max(left, 0)]:
        base[k] += 1
    return {k: (-v if neg else v) / 100 for k, v in base.items()}


def lease_units(lz: dict) -> int:
    return sum(1 for u in lz.get("units") or [] if u["kind"] in MEASURED)


def advance_parts(lz: dict, k: int) -> Tuple[Fraction, Fraction]:
    """(utilities, heating) advance of month k (without VAT) -- 0 outside the lease."""
    r = leases.rent_in(lz, key_of(k))
    if r is None:
        return Fraction(0), Fraction(0)
    return money(r["utilities"]), money(r["heating"])


def has_advances(lz: dict, a: int, b: int) -> bool:
    return any(sum(advance_parts(lz, k)) > 0 for k in lease_months(lz, a, b))


def periods(cfg: dict, lzs: List[dict], today: date) -> List[str]:
    """The periods a statement can be made for: from the one the first lease began in to the one running today (newest first)."""
    now = today.year * 12 + today.month - 1
    if not lzs:
        return [key_of(period_containing(cfg["start"], now)[0])]
    first = min(leases.month_key(lz["start"]) for lz in lzs)
    a = period_containing(cfg["start"], first)[0]
    cur = period_containing(cfg["start"], now)[0]
    out = []
    while cur >= a and len(out) < 60:                # (the newest 60)
        out.append(key_of(cur))
        cur -= 12
    return out


# -- exact money -------------------------------------------------------------------------------------------------------------
def money(x: Any) -> Fraction:
    return Fraction(int(round(float(x) * 100)), 100)


def cents(q: Fraction) -> Fraction:
    s = -1 if q < 0 else 1
    return s * Fraction(math.floor(abs(q) * 100 + Fraction(1, 2)), 100)


def eur(q: Optional[Fraction]) -> Optional[float]:
    return None if q is None else float(cents(q))


def exact(x: Any) -> Fraction:
    return Fraction(repr(float(x)))


def net_of(gross: Fraction, rate: int) -> Fraction:
    return cents(gross * 100 / (100 + rate)) if rate else gross


# -- the statement -----------------------------------------------------------------------------------------------------------
def _items(cfg: dict, per: dict, rows: List[dict], a: int, b: int) -> Tuple[List[dict], List[dict]]:
    """The costs of the period: each category of the property with a cost in it (its bookings by the day paid -- BGH VIII ZR
    49/07 allows it), then the costs entered by hand. (items, the bookings of categories passed on)."""
    lo, hi = date(a // 12, a % 12 + 1, 1), last_day(b)
    skip = set(per["skip"])
    by_path: Dict[str, dict] = {}
    books = []
    for r in sorted(rows, key=lambda r: (r["date"], r["id"])):
        try:
            d = date.fromisoformat(r["date"])
        except (TypeError, ValueError):
            continue
        if not lo <= d <= hi:
            continue
        p = by_path.setdefault(r["path"], {"path": r["path"], "rel": r.get("rel") or r["path"], "gross": Fraction(0), "net": Fraction(0),
                                           "count": 0, "cost": False, "rows": []})
        p["rows"].append(r)
        if r["amount"] < 0:
            p["cost"] = True
        if r["id"] in skip:
            continue
        g = -money(r["amount"])
        p["gross"] += g
        p["net"] += net_of(g, r.get("rate") or 0)
        p["count"] += 1
    out = []
    for path in sorted(by_path, key=lambda s: s.lower()):
        p = by_path[path]
        if not p["cost"] and path not in cfg["cats"]:
            continue                                 # (money in alone: its rent)
        own = cfg["cats"].get(path)
        kind = own["kind"] if own else guess(p["rel"])
        s = own or {"kind": kind, "key": default_key(kind), "fixed": None, "unit": "", "s35a": "", "labour": None}
        out.append(dict(s, id="c:" + path, source="cat", name=path.split(" / ")[-1], path=path, proposed=own is None,
                        gross=p["gross"], net=p["net"], count=p["count"]))
        if s["kind"]:
            for r in p["rows"]:
                books.append({"id": r["id"], "date": r["date"], "amount": r["amount"], "text": r.get("text_shown") or "", "path": path,
                              "skipped": r["id"] in skip})
    for h in per["items"]:
        g = money(h["amount"])
        out.append(dict(h, id=h["id"], source="hand", path="", proposed=False, gross=g, net=net_of(g, h["rate"]), count=0))
    return out, books


def _parts(it: dict) -> List[Tuple[str, Fraction, str]]:
    """(key, share of the item, part) -- a consumption key with a fixed share: that share by area, the rest by consumption."""
    if it["key"] == "consumption" and it.get("fixed"):
        f = exact(it["fixed"]) / 100
        return [("area", f, "fixed"), ("consumption", 1 - f, "used")]
    return [(it["key"], Fraction(1), "")]


def statement(cfg: dict, start_key: str, lzs: List[dict], rows: List[dict], paid: Dict[str, Optional[Dict[str, float]]],
              made: Dict[str, List[dict]], today: date, vat_on: bool = True) -> dict:
    """The statement of the period beginning start_key ("YYYY-MM") for every lease that ran in it (lzs: leases.normalized):
    its costs (rows: the property's bookings outside its purchase -- {id, date, amount, path, rel, rate, text_shown}; costs are
    negative), each lease's share line by line, its VAT, the advances due and paid (paid: lease -> month -> amount paid of its
    rent, as leases.account_many counts it; None: not known), the balance, a new advance, the deadline and what needs a look.
    made: lease -> the statements of this period made so far."""
    a = leases.month_key(start_key)
    b = a + 11
    pdays = sum(month_days(k) for k in range(a, b + 1))
    per = cfg["periods"].get(start_key) or period_settings({})
    items, books = _items(cfg, per, rows, a, b)
    now = today.year * 12 + today.month - 1
    ended = now > b
    running = [lz for lz in lzs if lease_months(lz, a, b)]
    hints: List[dict] = []
    # each lease: its days in the period and what it holds by each key
    info = {}
    for lz in running:
        ms = lease_months(lz, a, b)
        info[lz["id"]] = {"months": ms, "days": sum(month_days(k) for k in ms), "area": lease_area(lz), "units": Fraction(lease_units(lz)),
                          "persons": exact(per["persons"][lz["id"]]) if lz["id"] in per["persons"] else None,
                          "housing": housing(lz), "taxable": lz["vat"] == "taxable",
                          "rate": exact(lz["vat_rate"]) if lz["vat"] == "taxable" else Fraction(0), "area_unknown": area_unknown(lz)}
    # the building's totals: as you entered them, else as the leases name their units (each unit once, by its name)
    def from_leases(what: str) -> Fraction:
        seen: Dict[str, Fraction] = {}
        for lz in running:
            for j, u in enumerate(lz.get("units") or []):
                if u["kind"] not in MEASURED:
                    continue
                nm = fold(u["name"]).strip() or "%s#%d" % (lz["id"], j)
                v = exact(u["area_sqm"] or 0) if what == "area" else Fraction(1)
                seen[nm] = max(seen.get(nm, Fraction(0)), v)
        return sum(seen.values(), Fraction(0))
    totals = {}
    for what in ("area", "units"):
        got = cfg[what]
        totals[what] = {"value": exact(got) if got is not None else from_leases(what), "set": got is not None}
    pt = per["persons_total"]
    person_days = sum((info[i]["persons"] or 0) * info[i]["days"] for i in info)
    totals["persons"] = {"value": exact(pt) if pt is not None else (Fraction(person_days, pdays) if pdays else Fraction(0)), "set": pt is not None}
    used_keys = set()
    over: set = set()
    lines: Dict[str, List[dict]] = {i: [] for i in info}
    missing: Dict[str, List[dict]] = {i: [] for i in info}
    out_items = []
    for it in items:
        row = {k: it.get(k) for k in ("id", "source", "name", "path", "kind", "key", "fixed", "unit", "s35a", "labour", "proposed", "count",
                                      "amount", "rate")}
        row.update(gross=eur(it["gross"]), net=eur(it["net"]), owner=None, tenants={})
        out_items.append(row)
        if not it["kind"]:
            continue
        vals = per["values"].get(it["id"]) or {}
        owner = it["gross"]
        for key, share, part in _parts(it):
            used_keys.add(key)
            g_p, n_p = it["gross"] * share, it["net"] * share
            w: Dict[str, Optional[Fraction]] = {}
            if key in TIMED:
                for i, x in info.items():
                    m = None if key == "area" and x["area_unknown"] else x[key]
                    w[i] = None if m is None else m * x["days"]
                W = totals[key]["value"] * pdays if key != "persons" or pt is not None else Fraction(person_days)
                base_total = totals[key]["value"]
            elif key == "consumption":
                for i in info:
                    w[i] = exact(vals[i]) if i in vals else None
                W = exact(vals["total"]) if "total" in vals else sum((v for v in w.values() if v is not None), Fraction(0))
                base_total = W
            else:
                W, base_total = None, None
            if W is not None and W <= 0 and g_p:
                hints.append({"kind": "zero_total", "level": "warn", "item": it["name"], "key": key})
            # what the tenants hold together beyond the total: they would bear more than the cost (no statement until put right)
            held = sum((money(vals[i]) for i in info if i in vals), Fraction(0)) if key == "direct" else \
                sum((v for v in w.values() if v), Fraction(0))
            if info and ((key == "direct" and held > abs(it["gross"])) or (key != "direct" and g_p and W and held > W)):
                over.add(it["id"])
                hints.append({"kind": "over", "level": "warn", "item": it["name"], "key": key})
            # a key whose total is the tenants' own sum (area from the leases, persons without the building's, consumption without
            # a total): a value missing for one leaves the others bearing its share -- missing for all of them
            shared = (key == "area" and not totals["area"]["set"]) or (key == "persons" and pt is None) or \
                (key == "consumption" and "total" not in vals)
            gone = [i for i in info if (vals.get(i) is None if key == "direct" else w[i] is None)]
            for i in info:
                if i in gone:
                    missing[i].append({"item": it["name"], "key": key})
                elif shared and gone:
                    missing[i].append({"item": it["name"], "key": key, "others": True})
            if key == "direct":                  # (typed as amounts; a refund's back to the tenant: with the cost's sign)
                sign = -1 if it["gross"] < 0 else 1
                g_ex = {i: sign * money(vals[i]) * share if i in vals else Fraction(0) for i in info}
                n_ex = {i: g_ex[i] * it["net"] / it["gross"] if it["gross"] else g_ex[i] for i in info}
            else:
                fr = {i: (w[i] or 0) / W if W else Fraction(0) for i in info}
                g_ex = {i: g_p * fr[i] for i in info}
                n_ex = {i: n_p * fr[i] for i in info}
            g_all, n_all = apportion(g_ex), apportion(n_ex)
            for i, x in info.items():
                gi, ni = g_all[i], n_all[i]
                billed = not (it["kind"] in COMMERCIAL_ONLY and x["housing"])
                if billed:
                    owner -= gi
                amount = (ni if x["taxable"] else gi) if billed else Fraction(0)
                row["tenants"].setdefault(i, Fraction(0))
                row["tenants"][i] += amount
                if not billed:
                    continue
                lines[i].append({"item": it["id"], "name": it["name"], "kind": it["kind"], "key": key, "part": part,
                                 "percent": eur(share * 100) if part else None, "unit": it.get("unit") or "",
                                 "total": eur(n_p if x["taxable"] else g_p),
                                 "base_total": None if base_total is None else float(base_total),
                                 "measure": _measure(key, x, w.get(i)),
                                 "timed": key in TIMED and x["days"] < pdays, "amount": eur(amount), "gross": eur(gi), "s35a": it.get("s35a") or "",
                                 "labour": it.get("labour")})
        row["owner"] = eur(owner)
        row["tenants"] = {i: eur(v) for i, v in row["tenants"].items()}
        if it["kind"] in HEATING:
            if it["key"] in TIMED:
                hints.append({"kind": "heating_area", "level": "warn", "item": it["name"]})
            elif it["key"] == "consumption" and not (HEATING_FIXED[0] <= (it.get("fixed") or 0) <= HEATING_FIXED[1]):
                hints.append({"kind": "heating_fixed", "level": "warn", "item": it["name"]})
    # each lease: costs, VAT, advances, balance, § 35a, a new advance
    out_leases = []
    for lz in running:
        i, x = lz["id"], info[lz["id"]]
        costs = sum((money(ln["amount"]) for ln in lines[i]), Fraction(0))
        vat = cents(costs * x["rate"] / 100) if x["taxable"] else Fraction(0)
        total = costs + vat
        due = Fraction(0)
        got = got_vat = Fraction(0)
        known = paid.get(i) is not None
        part_vat = lambda g: cents(g * x["rate"] / (100 + x["rate"])) if x["taxable"] else Fraction(0)
        for k in x["months"]:
            u, h = advance_parts(lz, k)
            adv = u + h
            adv_vat = cents(adv * x["rate"] / 100) if x["taxable"] else Fraction(0)
            adv_g = adv + adv_vat
            due += adv_g
            if known:
                pay = min(money((paid[i] or {}).get(key_of(k), 0.0)), adv_g)      # (a part payment pays the advance first, § 366 Abs. 2 BGB)
                got += pay
                got_vat += adv_vat if pay == adv_g else part_vat(pay)           # (the VAT of the standing invoice, as it named it)
        typed = per["prepaid"].get(i)
        prepaid = money(typed) if typed is not None else (got if known else None)
        prepaid_vat = None if prepaid is None else part_vat(prepaid) if typed is not None else got_vat
        balance = None if prepaid is None else total - prepaid
        s35 = {"service": Fraction(0), "craft": Fraction(0)}
        if x["housing"]:
            for ln in lines[i]:
                if ln["s35a"] in s35:
                    s35[ln["s35a"]] += cents(money(ln["amount"]) * exact(ln["labour"] if ln["labour"] is not None else 100) / 100)
        prop = _proposal(lz, lines[i], x, b, now)
        mine = made.get(i) or []
        advances = has_advances(lz, a, b)
        status = ("made" if mine else "done" if i in per["done"] else "running" if not ended else
                  "none" if not advances else "overdue" if today > deadline(b) else "due")
        out_leases.append({"id": i, "tenant": lz["tenant"], "housing": x["housing"], "taxable": x["taxable"], "rate": float(x["rate"]),
                           "from": key_of(x["months"][0]), "to": key_of(x["months"][-1]), "days": x["days"], "period_days": pdays,
                           "area": float(x["area"]), "units": int(x["units"]), "persons": None if x["persons"] is None else float(x["persons"]),
                           "lines": lines[i], "costs": eur(costs), "vat": eur(vat), "total": eur(total), "advances_due": eur(due),
                           "advances_paid": eur(got) if known else None, "prepaid": eur(prepaid), "prepaid_typed": typed is not None,
                           "prepaid_vat": eur(prepaid_vat), "balance": eur(balance),
                           "balance_vat": None if prepaid_vat is None else eur(vat - prepaid_vat), "s35a": {k: eur(v) for k, v in s35.items() if v}, "proposal": prop,
                           "missing": missing[i], "made": mine, "done": per["done"].get(i) or "", "status": status, "advances": advances})
        if known and typed is None and got < due:
            hints.append({"kind": "prepaid_short", "level": "info", "lease": lz["tenant"], "due": eur(due), "paid": eur(got)})
        if missing[i]:
            hints.append({"kind": "missing", "level": "warn", "lease": lz["tenant"], "count": len(missing[i])})
        if x["area_unknown"] and "area" in used_keys:
            hints.append({"kind": "no_area", "level": "warn", "lease": lz["tenant"]})
        if prepaid is None:
            hints.append({"kind": "prepaid_unknown", "level": "warn", "lease": lz["tenant"]})
        if x["taxable"] and not vat_on:
            hints.append({"kind": "vat_without_return", "level": "warn", "lease": lz["tenant"]})
    proposed = [it for it in items if it["proposed"] and (it["gross"] or it["count"])]
    if proposed:
        hints.insert(0, {"kind": "proposed", "level": "warn", "count": len(proposed)})
    for what in ("area", "units"):
        if what in used_keys and not totals[what]["set"]:
            hints.append({"kind": what + "_from_leases", "level": "warn", "value": float(totals[what]["value"])})
    if "persons" in used_keys and pt is None:
        hints.append({"kind": "persons_from_leases", "level": "info"})
    if any(it["kind"] in COMMERCIAL_ONLY for it in items) and any(x["housing"] for x in info.values()):
        hints.append({"kind": "commercial_only", "level": "info"})
    if not ended:
        hints.append({"kind": "running", "level": "info", "to": key_of(b)})
    if not running:
        hints.append({"kind": "no_leases", "level": "info"})
    due_now = [x for x in out_leases if x["status"] in ("due", "overdue")]
    if due_now:
        hints.append({"kind": "overdue" if any(x["status"] == "overdue" for x in due_now) else "due", "level": "warn", "count": len(due_now),
                      "deadline": deadline(b).isoformat(), "housing": any(x["housing"] for x in due_now)})
    seen, uniq = set(), []
    for h in hints:
        k = tuple(sorted((k, str(v)) for k, v in h.items()))
        if k not in seen:
            seen.add(k); uniq.append(h)
    tot_gross = sum((it["gross"] for it in items if it["kind"]), Fraction(0))
    return {"period": start_key, "from": key_of(a), "to": key_of(b), "days": pdays, "ended": ended, "deadline": deadline(b).isoformat(),
            "start": cfg["start"], "totals": {k: {"value": float(v["value"]), "set": v["set"]} for k, v in totals.items()},
            "area_set": cfg["area"], "units_set": cfg["units"], "persons_total": pt,
            "items": out_items, "bookings": books, "leases": out_leases, "costs": eur(tot_gross),
            "owner": eur(sum((money(r["owner"]) for r in out_items if r["owner"] is not None), Fraction(0))),
            "blocked": bool(proposed), "over": sorted(over), "hints": uniq, "open": sum(1 for h in uniq if h["level"] == "warn"),
            "settings": {"persons": dict(per["persons"]), "values": {k: dict(v) for k, v in per["values"].items()},
                         "prepaid": dict(per["prepaid"]), "items": per["items"]}}


def _measure(key: str, x: dict, w: Optional[Fraction]) -> Optional[float]:
    """What the lease holds by the key (its area, units, persons; its consumption) -- None: direct, or not entered."""
    v = x[key] if key in TIMED else w if key == "consumption" else None
    return None if v is None else float(v)


def _proposal(lz: dict, lines: List[dict], x: dict, b: int, now: int) -> Optional[dict]:
    """A new monthly advance from the costs of the period (what the lease bore a month, up to the whole euro -- § 560 Abs. 4 BGB:
    a fitting amount, no extra margin; BGH VIII ZR 294/10), heating apart where the lease has an advance of its own for it; from
    the month after this one. None where the lease does not run on."""
    if lz.get("end") and leases.month_key(lz["end"]) <= max(b, now):
        return None
    n = len(x["months"])
    if not n:
        return None
    start = max(now + 1, b + 1)
    cur = leases.rent_in(lz, key_of(start)) or leases.rent_in(lz, key_of(now)) or {}
    heat = sum((money(ln["amount"]) for ln in lines if ln["kind"] in HEATING), Fraction(0))
    rest = sum((money(ln["amount"]) for ln in lines if ln["kind"] not in HEATING), Fraction(0))
    if not money(cur.get("heating") or 0):
        rest, heat = rest + heat, Fraction(0)
    up = lambda q: math.ceil(q / n) if q > 0 else 0
    util, hot = up(rest), up(heat)
    now_u, now_h = float(cur.get("utilities") or 0), float(cur.get("heating") or 0)
    return {"from": key_of(start), "utilities": float(util), "heating": float(hot), "now_utilities": now_u, "now_heating": now_h,
            "changes": abs(util - now_u) >= 0.005 or abs(hot - now_h) >= 0.005}


def apply_advance(lz_raw: dict, month: str, utilities: float, heating: float) -> dict:
    """The lease with the new advance entered as a rent stage from month (reason "utilities"), its other parts as they are
    then -- leases.normalized (ValueError: rents.from where a stage already begins that month or later)."""
    lz = leases.normalized(lz_raw)
    k = leases.month_key(month)
    cur = leases.rent_in(lz, month)
    if cur is None or any(leases.month_key(r["from"]) >= k for r in lz["rents"]):
        raise ValueError("rents.from")
    row = {"from": month, "net": cur["net"], "utilities": round(float(utilities), 2), "heating": round(float(heating), 2),
           "other": cur["other"], "reason": "utilities"}
    out = dict(lz_raw)
    out["rents"] = list(lz_raw.get("rents") or []) + [row]
    return leases.normalized(out)


def due_list(im: dict, made: Iterable[dict], today: date) -> List[dict]:
    """The statements of a property due now: each lease with advances in a period that ended within the last two years, without
    one made in Kontor or marked as done -- with its deadline (past it: overdue; for a home, a claim is then lost)."""
    cfg = settings(im.get("charges"))
    lzs = []
    for raw in im.get("leases") or [] if isinstance(im.get("leases"), list) else []:
        try:
            lzs.append(leases.normalized(raw))
        except (ValueError, TypeError):
            continue
    have = {(str(x.get("lease")), str(x.get("period"))) for x in made}
    now = today.year * 12 + today.month - 1
    out = []
    a, _ = period_containing(cfg["start"], now)
    for back in (1, 2):
        pa = a - 12 * back
        pb = pa + 11
        key = key_of(pa)
        per = cfg["periods"].get(key) or period_settings({})
        for lz in lzs:
            if not lease_months(lz, pa, pb) or not has_advances(lz, pa, pb) or (lz["id"], key) in have or lz["id"] in per["done"]:
                continue
            out.append({"lease": lz["id"], "tenant": lz["tenant"], "period": key, "to": key_of(pb), "deadline": deadline(pb).isoformat(),
                        "overdue": today > deadline(pb), "housing": housing(lz)})
    return out
