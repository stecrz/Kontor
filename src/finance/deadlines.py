"""The deadlines and dates of the next twelve months in one list -- each reckoned by the part it belongs to (vat, leases,
service_charges, realestate, report, reminders), here only gathered, named and put in order. Nothing is estimated: what is not
known is not in the list, and where a source could not be read the list says so.

What each source gives: a function per source, an item each --

    {"key", "kind", "date", "month_only", "title", "short" (for a narrow place), "detail", "where", "area", "property", "investment", "amount", "per_month",
     "overdue", "now", "tick", "done", "href"}

* key         stable from day to day (ids and the period, a loan by its name; never an amount): what you ticked off stays ticked
* date        the last day (a deadline) or the day itself; month_only: only its month is known, date is then its last day
* amount      money from your side: what goes out and debts negative, what comes in positive; None: not known
* overdue     a deadline that passed, or something to enter that began already; what only happens is over then and drops out
* now         also named under "Offen" already -- by its own part or by reminders.py -- so nothing is told twice
* tick        it can be ticked off (its kind in TICKS; config "deadlines"."done")

The statutory days for tax returns (§ 149 Abs. 2 and 3 AO, § 108 Abs. 3 AO) hold from the tax year 2025 on; for the years
before, transitional ones applied (Art. 97 § 36 EGAO) -- they are not reckoned here.
"""
from __future__ import annotations

import calendar
import re
from datetime import date, timedelta
from typing import Any, Callable, Dict, Iterable, List, Optional, Tuple

import leases
import reminders
import vat as vat_mod
from i18n import tr, trn
from report import month_short

KINDS = ("vat", "svz", "returns", "rate", "loan_end", "extra", "limit", "index", "rent", "lease_end", "invoice", "charges", "event", "cash", "own")
TICKS = ("svz", "returns", "rate", "loan_end", "extra", "limit", "lease_end", "own")          # what Kontor cannot see by itself that it is done
AHEAD_MONTHS = 12
BY = ("self", "advisor", "none")              # who files an area's yearly tax returns (tax.returns[area].by); not chosen: not told
RETURNS_FROM = 2025                           # the first tax year the regular days hold for again
RETURNS = {"private": "dl_st_private", "asset_partnership": "dl_st_asset", "trading_partnership": "dl_st_trading",
           "corporation": "dl_st_corporation", "nonprofit": "dl_st_nonprofit"}          # which returns a legal form files
MOST_OWN, MOST_TEXT = 500, 200
KEEP_TICKS = 2000                             # days a tick is kept (longer than any source goes back: nothing done is asked for anew)
_DAY = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
_OWNER = re.compile(r"(?:area|property|investment):.{1,80}")


# -- days --------------------------------------------------------------------------------------------------------------------
def day_of(v: Any) -> Optional[date]:
    """A day as it is kept (ISO) -- None: none."""
    try:
        return date.fromisoformat(v) if isinstance(v, str) and _DAY.fullmatch(v) else None
    except ValueError:
        return None


def month_end(m: str) -> date:
    y, n = int(m[:4]), int(m[5:7])
    return date(y, n, calendar.monthrange(y, n)[1])


def until(today: date) -> date:
    """The list's last day: the end of the month twelve months ahead."""
    return month_end(leases.add_months("%04d-%02d" % (today.year, today.month), AHEAD_MONTHS))


def month_long(m: str) -> str:
    """A month as the list names it: "November 2026"."""
    return "%s %s" % (tr("monate_voll").split()[int(m[5:7]) - 1], m[:4])


def period_name(key: str, month: Callable[[str], str] = month_long) -> str:
    """A VAT period as the tax page names it: "November 2026", "4. Quartal 2026"."""
    return tr("ust_quartal", key[-1], key[:4]) if "Q" in key else month(key)


def return_day(year: int, by: str) -> date:
    """The day the tax returns of a year are due: the end of the seventh month after it (§ 149 Abs. 2 AO), prepared by an adviser
    the last day of February of the second year after it (Abs. 3) -- on a weekend or holiday the next working day."""
    return vat_mod.working_day(date(year + 1, 7, 31) if by != "advisor" else month_end("%04d-02" % (year + 2)))


def yearly(first: date, year: int) -> date:
    """The day of a yearly date in a year (29 February: the 28th in a year without one)."""
    try:
        return first.replace(year=year)
    except ValueError:
        return date(year, 2, 28)


# -- one item ----------------------------------------------------------------------------------------------------------------
def item(kind: str, key: str, day: date, title: str, detail: str = "", amount: Optional[float] = None, **more: Any) -> dict:
    out = {"key": "%s:%s" % (kind, key), "kind": kind, "date": day.isoformat(), "month_only": False, "title": title, "short": title, "detail": detail,
           "where": "", "area": "", "property": "", "investment": "", "amount": None if amount is None else round(amount, 2) + 0.0,
           "per_month": False, "overdue": False, "now": False, "tick": kind in TICKS, "done": False, "href": ""}
    out.update(more)
    return out


# -- tax ---------------------------------------------------------------------------------------------------------------------
def _enc(s: str) -> str:
    from urllib.parse import quote
    return quote(str(s), safe="")


def vat(area: dict, years: Dict[int, dict], filed: Any, today: date, named: bool) -> List[dict]:
    """The VAT returns of an area: those to file now (reminders.vat_due -- with what is to be paid) and those of the running and
    the coming periods (their day; what will be paid is not known). years: vat.build_vat per year; named: the hint "vat" is on."""
    out, base = [], {"where": area["name"], "area": area["id"]}
    periods = [p for y in sorted(years) for p in years[y]["periods"]]
    due = reminders.vat_due(periods, filed)
    state = {x["key"]: k for k in ("overdue", "open") for x in due[k]}
    last = until(today)
    for p in periods:
        now = state.get(p["key"])
        day = date.fromisoformat(p["due"])
        if day > last or not (now or p["state"] == "running"):
            continue
        pay = p["kz"]["83"] if now else None
        out.append(item("vat", "%s:%s" % (area["id"], p["key"]), day, tr("dl_vat", period_name(p["key"])),
                        "" if pay is None else tr("dl_vat_erstattung") if pay < 0 else tr("dl_vat_zahlen"),
                        None if pay is None else -pay, overdue=now == "overdue", now=bool(now) and named, short=tr("dl_vat_kurz", period_name(p["key"], month_short)),
                        href="#tax/vat?area=%s&period=%s" % (_enc(area["id"]), p["key"]), **base))
    return out


def special_prepayment(area: dict, years: Dict[int, dict], filed: Any, today: date) -> List[dict]:
    """With the permanent extension, monthly returns ask for the special prepayment each year (§§ 46-48 UStDV): registered and paid
    by the day the year's first return would be due without the extension -- one eleventh of the year before's prepayments, the
    one credited then not taken off. Done once its payment stands in the year's last return (Kz 39)."""
    out, last = [], until(today)
    for y in (today.year, today.year + 1):
        got, before = years.get(y), years.get(y - 1)
        sett = (got or {}).get("settings") or {}
        if not sett.get("extension") or sett.get("mode") != "monthly" or not got["periods"]:
            continue
        day = vat_mod.due_day(date(y, 1, 31), False)
        if day > last or got["periods"][-1]["exact"].get("39"):
            continue
        late = day < today
        if late and not (isinstance(filed, dict) and any(str(k) < str(y) for k in filed)):          # (missed is said only to who marked a return
            continue                                                                                # of a year before: marking later, or a business begun since, missed nothing)
        amount = None
        ps = (before or {}).get("periods") or []
        if ps and all(p["state"] not in ("running", "before") for p in ps):          # (a full year: § 47 Abs. 2 UStDV scales any other)
            paid = sum((p["filed"] or p["kz"]).get("83", 0) + (p["filed"] or p["kz"]).get("39", 0) for p in ps)
            amount = -max(0.0, round(paid / 11, 2))
        out.append(item("svz", "%s:%d" % (area["id"], y), day, tr("dl_svz", y), tr("dl_svz_text", y - 1) if amount is not None else "", amount,
                        where=area["name"], area=area["id"], overdue=late, href="#tax/vat?area=%s" % _enc(area["id"])))
    return out


def tax_returns(area: dict, chosen: Any, files_vat: bool, today: date) -> List[dict]:
    """The yearly tax returns of an area, once you said who files them (tax.returns[area]): one item per tax year -- its day by
    the law; which returns that is by the area's legal form. Overdue only from the day you chose on: what lay before Kontor
    was told is not claimed to be missing. (Also for a year before the area began: Kontor does not know when it did -- its first
    booking in MoneyMoney says nothing about that --, and a date too many is ticked off, a missing one costs money.)"""
    c = chosen if isinstance(chosen, dict) else {}
    if c.get("by") not in ("self", "advisor"):
        return []
    since, out = day_of(c.get("since")) or today, []
    names = [tr(RETURNS[area["form"]])] if area.get("form") in RETURNS else []
    if files_vat:
        names.append(tr("dl_st_vat"))
    for y in range(max(RETURNS_FROM, today.year - 3), today.year + 1):
        day = return_day(y, c["by"])
        if day > until(today) or (day < today and day < since):
            continue
        out.append(item("returns", "%s:%d" % (area["id"], y), day, tr("dl_returns", y),
                        " · ".join(x for x in (", ".join(names), tr("dl_st_advisor") if c["by"] == "advisor" else "") if x),
                        where=area["name"], area=area["id"], overdue=day < today, href="#tax?area=%s" % _enc(area["id"])))
    return out


# -- property ----------------------------------------------------------------------------------------------------------------
def fixed_rates(ending: List[dict], owner: Dict[str, str], named: bool) -> List[dict]:
    """The fixed rates that end (reminders.fixed_rates: which ones count) with the debt left then."""
    return [item("rate", "%s:%s:%s" % (x["property"], x["loan"], x["until"]), month_end(x["until"]), tr("dl_rate"),
                 " · ".join(p for p in (x["loan"], tr("dl_restschuld") if x.get("debt") is not None else "") if p),
                 -x["debt"] if x.get("debt") is not None else None, month_only=True, now=named, where=x["name"],
                 property=x["property"], area=owner.get(x["property"], ""), href="#properties/%s?tab=calc" % _enc(x["property"])) for x in ending]


def _month_in(v: Any) -> str:
    m = str(v or "")[:7]
    return m if reminders._months(m) and "Q" not in m else ""


def loans(im: dict, inputs: dict, res: dict, today: date, ending: Iterable[dict] = ()) -> List[dict]:
    """A property's loans by its active calculation (res: realestate.berechne): the month a loan falls due, the special repayments
    entered one by one, and -- where the contract's yearly limit is given -- what of this year's is not planned, open until
    31 December. Each with the amount the calculation makes of it; a loan paid off or a property sold by then: nothing.
    ending: the fixed rates named already (reminders.fixed_rates) -- falling due in the same month, a loan stands there."""
    pid, name, out, last = str(im.get("id") or ""), str(im.get("name") or ""), [], until(today)
    base = {"where": name, "property": pid, "area": str(im.get("area") or ""), "href": "#properties/%s?tab=calc" % _enc(pid)}
    months = {m["month"]: m["loans"] for m in res.get("months") or []}
    now = "%04d-%02d" % (today.year, today.month)
    named = {(x["loan"], x["until"]) for x in ending if x["property"] == pid}
    for l in inputs.get("loans") if isinstance(inputs.get("loans"), list) else []:
        if not isinstance(l, dict):
            continue
        ln = str(l.get("name") or "")
        at = lambda m: (months.get(m) or {}).get(ln)
        due = _month_in(l.get("maturity"))
        if due and now <= due and month_end(due) <= last and (ln, due) not in named and at(due):
            owed = at(due)["special_repayment" if l.get("maturity_kind") == "payback" else "balance_amount"]          # (paid back that month, or left open)
            if owed <= -0.5:
                out.append(item("loan_end", "%s:%s:%s" % (pid, ln, due), month_end(due), tr("dl_loan_end"),
                                " · ".join(x for x in (ln, tr("dl_restschuld")) if x), owed, month_only=True, **base))
        planned: Dict[str, float] = {}
        for s in l.get("special_repayments") if isinstance(l.get("special_repayments"), list) else []:
            m = _month_in((s or {}).get("date")) if isinstance(s, dict) else ""
            amt = s.get("amount") if m else None
            if m and isinstance(amt, (int, float)) and not isinstance(amt, bool) and amt > 0:
                planned[m] = planned.get(m, 0.0) + float(amt)
        for m in sorted(planned):
            if not (now <= m and month_end(m) <= last) or not at(m):
                continue
            made = min(planned[m], -at(m)["special_repayment"])
            if made >= 0.5:
                out.append(item("extra", "%s:%s:%s" % (pid, ln, m), month_end(m), tr("dl_extra"), ln, -made, month_only=True, **base))
        most, end = l.get("special_repayment_max_pa"), at("%04d-12" % today.year)
        if isinstance(most, (int, float)) and not isinstance(most, bool) and most > 0 and end and at(now):
            due_now = due[:4] == "%04d" % today.year and l.get("maturity_kind") == "payback"          # (the payback itself is no special repayment)
            made = -sum((x.get(ln) or {}).get("special_repayment", 0.0) for m, x in months.items() if m[:4] == "%04d" % today.year)
            room = min(float(most) - made, -end["balance_amount"])
            if room >= 1 and not due_now:
                out.append(item("limit", "%s:%s:%d" % (pid, ln, today.year), date(today.year, 12, 31), tr("dl_limit", today.year),
                                " · ".join(x for x in (ln, tr("dl_limit_text")) if x), room, short=tr("dl_limit_kurz", today.year), **base))
    return out


def tenancies(im: dict, series: Dict[str, float], told: dict, letters_due: Dict[str, Optional[str]], today: date,
              named: bool = False) -> Tuple[List[dict], int]:
    """The dates of a property's leases (leases.py): what the index lets the rent rise by and until when the tenant must have the
    letter; a rent set by the index still to be told; the steps and yearly raises to come and the rents already entered; the
    end; the invoice to be replaced (letters_due: lease -> the month a new one is due from; named: the hint
    "rent_invoice" is on). (items, leases that cannot be read)"""
    pid, out, bad = str(im.get("id") or ""), [], 0
    last, now = until(today), "%04d-%02d" % (today.year, today.month)
    ahead = (last - today).days
    for raw in im.get("leases") if isinstance(im.get("leases"), list) else []:
        try:
            lz = leases.normalized(raw)
        except (ValueError, TypeError):
            bad += 1
            continue
        if lz["end"] and lz["end"] < now:
            continue
        lid, who = lz["id"], lz["tenant"] or ", ".join(u["name"] for u in lz["units"] if u["name"])
        base = {"where": str(im.get("name") or ""), "property": pid, "area": str(im.get("area") or ""), "href": "#properties/%s?tab=leases" % _enc(pid)}
        say = lambda *parts: " · ".join(x for x in (who,) + parts if x)
        key = lambda m: "%s:%s:%s" % (pid, lid, m)
        over = lambda m: bool(lz["end"]) and m > lz["end"]          # (a change after the lease's end: none)
        ix = leases.index_check(lz, series, today)
        if ix and ix["reached"] and abs(ix["raise_net"]) >= 0.005 and not over(ix["earliest"]):
            by = leases.told_by(lz, ix["earliest"])
            day = by or leases.first_day(ix["earliest"])
            if day <= last:
                up = ix["raise_net"] > 0
                out.append(item("index", key(ix["earliest"]), day, tr("dl_index_rauf") if up else tr("dl_index_runter"),
                                say(tr("dl_index_bis" if by else "dl_index_ab", month_long(ix["earliest"]))), ix["raise_net"], per_month=True, overdue=day < today, now=True, **base))          # (by itself, already in force: to be entered)
        nt = leases.notice(lz, today, told.get((pid, lid)) or ())
        if nt:
            day = day_of(nt["by"]) or leases.first_day(nt["month"])
            out.append(item("index", key(nt["month"]) + ":tell", day, tr("dl_mitteilen"),
                            say(tr("dl_mitteilen_spaet", month_long(nt["earliest"])) if nt["late"] else tr("dl_index_bis" if nt["by"] else "dl_index_ab", month_long(nt["month"]))),
                            nt["net"] - nt["before"], per_month=True, overdue=nt["late"] or day < today, now=True, **base))
        rent = {r["from"]: r["net"] for r in lz["rents"]}
        since = leases.net_since(lz)
        steps = [(s["from"], s["net"], s["begun"]) for s in leases.steps_check(lz, today, ahead) if s["from"] > since or not s["begun"]]
        steps += [(s["from"], s["net"], s["begun"]) for s in leases.percent_steps(lz, today, ahead)]
        for m, r in sorted(rent.items()):
            if m > now and leases.first_day(m) <= last and not over(m):
                was = rent[max(x for x in rent if x < m)] if any(x < m for x in rent) else r
                if abs(r - was) >= 0.005:
                    out.append(item("rent", key(m), leases.first_day(m), tr("dl_miete_rauf") if r > was else tr("dl_miete_runter"), say(), r - was, per_month=True, **base))
        rows = lz["rents"]
        nets = {r["from"]: r["net"] for i, r in enumerate(rows) if not i or r["net"] != rows[i - 1]["net"]}          # (an advance alone changes no net rent)
        for m, net, begun in steps:
            prev = nets[max((x for x in nets if x < m), default=rows[0]["from"])]
            if not over(m):
                soon = leases.first_day(m) <= today + timedelta(days=62)          # (as the lease's own tab: asked for from then on)
                out.append(item("rent", key(m), leases.first_day(m), tr("dl_miete_eintragen") if soon else tr("dl_miete_rauf") if net >= prev else tr("dl_miete_runter"),
                                say(tr("dl_staffel")), net - prev, per_month=True, overdue=begun, now=soon, **base))
            nets[m] = net
        if lz["end"] and month_end(lz["end"]) <= last:
            out.append(item("lease_end", key(lz["end"]), month_end(lz["end"]), tr("dl_mietende"), say(), **base))
        m = letters_due.get(lid)
        if m and leases.first_day(m) <= last and not over(m):
            # (replaced from a month that began already: late; a first one, from this month on: this month)
            day = leases.first_day(m) if m > now else month_end(now) if m == now else leases.first_day(m)
            out.append(item("invoice", key(m), day, tr("dl_rechnung"), say(tr("dl_rechnung_ab", month_long(m))), month_only=m == now, overdue=m < now, now=named, **base))
    return out, bad


def charges(im: dict, due: List[dict]) -> List[dict]:
    """The service charge statements of a property due now (service_charges.due_list), one item per period: until when they must
    have reached the tenants."""
    pid = str(im.get("id") or "")
    by: Dict[str, List[dict]] = {}
    for x in due:
        by.setdefault(x["period"], []).append(x)
    out = []
    for period in sorted(by):
        rows = by[period]
        name = period[:4] if period[5:] == "01" else "%s – %s" % (month_long(period), month_long(rows[0]["to"]))
        out.append(item("charges", "%s:%s" % (pid, period), date.fromisoformat(rows[0]["deadline"]), tr("dl_nk", name), trn("dl_nk_mieter", len(rows)),
                        where=str(im.get("name") or ""), property=pid, area=str(im.get("area") or ""), overdue=any(x["overdue"] for x in rows), now=True,
                        href="#properties/%s?tab=charges" % _enc(pid)))
    return out


# -- planning ----------------------------------------------------------------------------------------------------------------
def events(area: dict, planned: Any, today: date, months_of: Callable[[dict, List[str]], List[str]]) -> List[dict]:
    """The planned events of an area (months_of: report._event_months), from this month on. One that comes every month or quarter
    stands once, at its next month."""
    out, now = [], "%04d-%02d" % (today.year, today.month)
    months = [leases.add_months(now, i) for i in range(AHEAD_MONTHS + 1)]
    for ev in planned if isinstance(planned, list) else []:
        if not isinstance(ev, dict) or ev.get("active") is False:
            continue
        at = months_of(ev, months)
        rep = ev.get("recurrence")
        if rep in ("monthly", "quarterly"):
            at = at[:1]
        amt = ev.get("amount")
        amt = float(amt) if isinstance(amt, (int, float)) and not isinstance(amt, bool) else None
        if amt is not None:
            amt = -abs(amt) if ev.get("kind") == "expense" else abs(amt) if ev.get("kind") == "income" else amt
        moved = ev.get("kind") not in ("income", "expense")          # (between two accounts: neither paid nor received)
        for m in at:
            out.append(item("event", "%s:%s:%s" % (area["id"], ev.get("id") or "", m), month_end(m), str(ev.get("text") or "").strip() or tr("dl_event"),
                            (tr("umschichtung") + " " if moved else "") + tr("dl_event_geplant") + {"monthly": tr("dl_monatlich"), "quarterly": tr("dl_quartal")}.get(rep, ""), amt,
                            month_only=True, moved=moved, yearly=rep == "yearly",
                            where=area["name"], area=area["id"], href="#planning?area=%s" % _enc(area["id"])))
    return out


def cash(area: dict, low: Any, today: date, named: bool) -> List[dict]:
    """The month the area's plan first shows its bank balance below zero (report.plan_figures "below_zero")."""
    m = _month_in((low or {}).get("month")) if isinstance(low, dict) else ""
    if not m or not today <= month_end(m) <= until(today):
        return []
    return [item("cash", "%s:%s" % (area["id"], m), month_end(m), tr("dl_cash"), tr("dl_event_geplant"), low["amount"], month_only=True, now=named, where=area["name"],
                 area=area["id"], href="#planning?area=%s" % _enc(area["id"]))]


# -- your own ----------------------------------------------------------------------------------------------------------------
def own(entries: Any, names: Dict[str, str], today: date, areas: Optional[Dict[str, str]] = None) -> List[dict]:
    """Your own dates. A yearly one: each time within the list, and the last time before it -- from the day you entered it on
    (what lay before was never asked of you). One whose area or investment is gone stands without it. areas: whose area a
    property or investment belongs to."""
    out, last = [], until(today)
    for e in entries if isinstance(entries, list) else []:
        first, added = day_of(e.get("date")), day_of(e.get("added")) or today
        if first is None:
            continue
        days = [first]
        if e.get("yearly"):
            days = [d for d in (yearly(first, y) for y in range(today.year - 1, last.year + 1)) if d >= first]
            past = [d for d in days if d < today]
            days = [d for d in past[-1:] if d >= added] + [d for d in days if d >= today]
        what, _, oid = str(e.get("owner") or "").partition(":")
        known = e.get("owner") in names
        for d in days:
            if d <= last:
                out.append(item("own", "%s:%s" % (e["id"], d.isoformat()), d, e["text"], tr("dl_jaehrlich") if e.get("yearly") else "", overdue=d < today,
                                where=names.get(e.get("owner") or "", ""), own=e["id"], yearly=bool(e.get("yearly")), first=d == first, **dict({"area": (areas or {}).get(e.get("owner") or "", "")}, **({what: oid} if known else {}))))
    return out


# -- the list ----------------------------------------------------------------------------------------------------------------
def gather(items: Iterable[dict], done: Any, today: date) -> List[dict]:
    """The list as the page shows it: ticks applied, what is over dropped (a ticked one stays for a year from the day it was ticked, to be taken back), by date --
    within a day as KINDS names them. The same key twice: one."""
    ticks, seen, out = done if isinstance(done, dict) else {}, set(), []
    for x in items:
        d = date.fromisoformat(x["date"])
        x = dict(x, done=x["tick"] and x["key"] in ticks)
        old = x["done"] and d < today and (today - (day_of(ticks[x["key"]]) or d)).days > 366
        if x["key"] in seen or old or (d < today and not x["done"] and not x["overdue"]):
            continue
        seen.add(x["key"])
        if x["done"]:
            x.update(overdue=False, now=False)
        out.append(x)
    return sorted(out, key=lambda x: (x["date"], x["month_only"], KINDS.index(x["kind"]), x["where"].lower(), x["title"].lower(), x["key"]))


# -- settings (config "deadlines", tax.returns) --------------------------------------------------------------------------------
def clean(v: Any) -> dict:
    """Your own dates and ticks as Kontor reads them -- anything else is dropped (as they are kept: {"own": [{"id", "text", "date",
    "yearly", "owner", "added"}], "done": {key: the day it was ticked off}, "calendar": the mark in the calendar file's events,
    made with the first file (calendar_file.uid)})."""
    v = v if isinstance(v, dict) else {}
    mine, have = [], set()
    for e in v.get("own") if isinstance(v.get("own"), list) else []:
        got = entry(e) if isinstance(e, dict) else None
        if got and got["id"] and got["id"] not in have:
            have.add(got["id"])
            mine.append(got)
    done = {k: d for k, d in v["done"].items() if day_of(d) and len(k) <= 400 and k.partition(":")[0] in TICKS} if isinstance(v.get("done"), dict) else {}
    mark = v.get("calendar") if isinstance(v.get("calendar"), str) and re.fullmatch(r"[0-9a-f]{32}", v["calendar"]) else ""
    return {"own": mine[:MOST_OWN], "done": done, **({"calendar": mark} if mark else {})}


def entry(e: dict) -> Optional[dict]:
    """One date of your own, checked: a text and a day are needed -- None without."""
    text = " ".join(str(e.get("text") or "").split())[:MOST_TEXT]
    day = day_of(e.get("date"))
    if not text or day is None or not 1900 <= day.year <= 2200:
        return None
    owner = str(e.get("owner") or "")
    added = day_of(e.get("added"))
    return {"id": re.sub(r"[^A-Za-z0-9_-]", "", str(e.get("id") or ""))[:40], "text": text, "date": day.isoformat(), "yearly": e.get("yearly") is True,
            "owner": owner if _OWNER.fullmatch(owner) else "", "added": added.isoformat() if added else ""}


def clean_returns(v: Any) -> dict:
    """tax.returns as Kontor reads it: area -> {"by": self | advisor | none, "since": the day you chose it}."""
    out = {}
    for k, c in v.items() if isinstance(v, dict) else ():
        if isinstance(c, dict) and c.get("by") in BY:
            since = day_of(c.get("since"))
            out[str(k)[:80]] = {"by": c["by"], "since": since.isoformat() if since else ""}
    return out


def pruned(done: Dict[str, str], mine: List[dict], today: date) -> Dict[str, str]:
    """The ticks without the old ones no source asks for any more -- one of a date of your own that is still kept stays (else it
    would be overdue again)."""
    kept = {"own:%s:%s" % (e["id"], e["date"]) for e in mine}
    return {k: d for k, d in done.items() if k in kept or (today - (day_of(d) or today)).days <= KEEP_TICKS}
