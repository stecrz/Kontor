"""What a property is worth by its rent: the net rent of the last full calendar year, as agreed in its leases, times the multiple
you set for it (real_estate[i].worth_factor) -- and what its account would have to be changed by. A proposal only: it is booked by
your click, in the form for a booking by hand, which these figures fill in. Kontor guesses no multiple: none set, nothing proposed.
Pure data in, plain results out (today is given).

The year's rent is known only when a lease ran in each of its twelve months: whether a month without one was empty or its lease is
not entered, nobody but you knows -- then "unknown", with the months. Net rent alone: no service charges, heating, other, no VAT.
The worth stands for the last day of that year, against what the property's accounts held then, so what was booked since stays on
top of it. No influence on the tax: depreciation goes by what was paid (depreciation.py).
"""
from __future__ import annotations

from datetime import date
from typing import Any, Dict, List, Optional

import leases
from model import cents, part

FACTOR_MAX = 100.0                        # a multiple above is a typing error (a yield below one percent)


def factor_of(v: Any) -> Optional[float]:
    """A multiple as it may be set: a number above 0, at most FACTOR_MAX -- None for anything else."""
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) and 0 < v <= FACTOR_MAX else None


def year_rent(im: dict, year: int) -> dict:
    """The net rent of one calendar year as agreed in the property's leases: {"rent", "leases": [{"id", "tenant", "months", "rent"}]
    (those that ran in it), "missing": the months ("2026-03") in which none ran, "unread": leases that cannot be read}."""
    months = ["%04d-%02d" % (year, m) for m in range(1, 13)]
    rows: List[dict] = []
    let = set()
    unread = 0
    for raw in im["leases"] if isinstance(im.get("leases"), list) else []:
        try:
            lz = leases.normalized(raw)
        except (ValueError, TypeError):
            unread += 1
            continue
        got = {m: r["net"] for m in months if (r := leases.rent_in(lz, m)) is not None}
        if got:
            let |= set(got)
            rows.append({"id": lz["id"], "tenant": lz["tenant"], "months": len(got), "rent": cents(sum(got.values()))})
    return {"rent": cents(sum(r["rent"] for r in rows)), "leases": rows, "missing": [m for m in months if m not in let], "unread": unread}


def _euro(v: float) -> str:
    return ("%.2f" % v if v != int(v) else "%d" % v).replace(".", ",") if abs(v) < 1000 else \
        ("{:,.2f}" if v != int(v) else "{:,.0f}").format(v).translate(str.maketrans(",.", ".,"))


def proposal(ledger: Any, config: dict, im: dict, today: date, loose: Optional[List[dict]] = None) -> Optional[dict]:
    """One property with a multiple: {"year", "day", "factor", "rent", "leases", "state", ...} -- None without one.
    "state": "offer" (its accounts held something else on that day: "worth", "held", "diff", with what the booking would say),
    "fits" (less than a euro off), "unknown" ("why": "account" none that can be read, "currency" kept in another one, "before" it
    held nothing yet on that day, "leases" none entered, "unread" one cannot be read, "months" some without a lease: "missing").
    "skipped": you leave it as it is for that year. loose: payments of rent no lease claims (leases.unclaimed) -- those of that
    year are counted in "unclaimed": the rent may be higher than the leases say."""
    factor = factor_of(im.get("worth_factor"))
    if factor is None:
        return None
    year = today.year - 1
    day = date(year, 12, 31)
    got = year_rent(im, year)
    out: Dict[str, Any] = {"year": year, "day": day.isoformat(), "factor": factor, "rent": got["rent"], "leases": got["leases"],
                           "skipped": im.get("worth_skipped") == year, "state": "unknown",
                           "unclaimed": sum(1 for r in loose or [] if r["first"] <= day.isoformat() and r["last"] >= "%04d-01-01" % year)}
    accounts: Dict[str, Any] = {}                          # (the property's own first: the one that is booked into)
    try:
        for ref in [im.get("property_account")] + [x for x in im.get("accounts") or [] if isinstance(x, str)]:
            a = ledger.resolve(str(ref or ""))
            accounts[a.uuid] = a
    except KeyError:
        return dict(out, why="account")
    if any(a.group for a in accounts.values()):
        return dict(out, why="account")
    if any((a.currency or "EUR").upper() != "EUR" for a in accounts.values()):
        return dict(out, why="currency")
    if got["unread"]:
        return dict(out, why="unread", unread=got["unread"])
    if not got["leases"] or not got["rent"]:
        return dict(out, why="leases")
    if got["missing"]:
        return dict(out, why="months", missing=got["missing"])
    first = [ledger.earliest_tx(u) for u in accounts]
    held = cents(sum(ledger.balance_at(u, day) for u, f in zip(accounts, first) if f is None or f <= day))
    if held < 0.005:
        return dict(out, why="before")
    worth = part(got["rent"], factor, 1)
    own = next(iter(accounts.values()))
    diff = cents(worth - held)
    return dict(out, state="fits" if abs(diff) < 1 else "offer", worth=worth, held=held, diff=diff, account=own.uuid, account_name=own.name,
                manual=bool(ledger.writable(own.uuid, config)),
                booking={"name": "Wertanpassung", "purpose": "Wertanpassung %d: Jahresnettomiete %s € × %s = %s €"
                         % (year, _euro(got["rent"]), ("%g" % factor).replace(".", ","), _euro(worth))})


def overview(ledger: Any, config: dict, today: date, loose: Optional[Dict[str, List[dict]]] = None, sold: Any = lambda pid: None) -> Dict[str, dict]:
    """Every property with a multiple that is not sold: id -> its proposal (see there)."""
    out: Dict[str, dict] = {}
    for im in config.get("real_estate") or [] if isinstance(config.get("real_estate"), list) else []:
        if isinstance(im, dict) and not sold(str(im.get("id"))):
            got = proposal(ledger, config, im, today, (loose or {}).get(str(im.get("id"))))
            if got is not None:
                out[str(im.get("id"))] = got
    return out
