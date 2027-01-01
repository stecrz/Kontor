"""What a company is worth, by the method you choose for its participation (config: companies[].valuation) -- the value the
booking rule "Beteiligung" (rules.plan_company) keeps the participation account at, with every step of the way to it.

    area       the state of the area: the sum of its accounts' balances (rules.ValueSeries) -- the standard; nothing else counts
    substance  net asset value: assets less debts, an asset at the market value you entered for it instead of its balance
    ebitda     multiples method: adjusted EBITDA x multiple = enterprise value; less financial debts, plus cash and what the
               business does not need = equity value (the "equity bridge")

Nothing is estimated: a month without all its bookings, a booking without a category, a multiple missing for a day -- then the
value is unknown, it says why, and nothing is booked. EBITDA comes from a source: the company's books from the first twelve
months on its files prove (accounting.Books.worth, handed in as Ledger.books), before that the area's cash flow (what was received
and paid, by position; SOURCES) -- or always the one you chose. With the books go the debts and the money only they know: what
they show at the end of their month beyond the accounts, carried on by the accounts since. What a file leaves open never counts,
and the derivation says which source it is, up to when, and what the other one says.

One calculation for all: Valued.derive(day) lists every line with its amount, and what is booked is its result.
"""
from __future__ import annotations

import json
import re
from bisect import bisect_right
from datetime import date
from typing import Any, Callable, Dict, Iterable, List, Optional, Set, Tuple

from i18n import tr, trn
from model import AMOUNT_MAX, Account, Ledger, cents, shown_eur, month_end, months_between, part
from report import ASSET_ROLES, OFF_BALANCE, ROLE_KEYS, area_form, area_names, called, classify, fold_text, foreign_currency, norm_cat, owed_as, shareholder_ids, verlauf_quelle
from rules import BOOKED_IDS, VALUE_OFF, ValueSeries, has_mark

METHODS = ("area", "substance", "ebitda")
PERIODS = ("rolling12", "year")               # the last twelve finished months | the last finished fiscal year (year_end: its last month)
PER = ("once", "month", "year")               # an adjustment: its amount over its whole period | for each month | for each year of it
FROM = ("books", "cashflow")                  # where EBITDA comes from, if you say so; else the books as soon as they have twelve months
BOOKS_AGE = 18                                # months the books' EBITDA counts on: a year's accounts and the time to draw up the next ones
OPERATING = ("real_estate", "tangibles")      # what the business works with: its worth is in EBITDA x multiple already
FACTOR_MAX = 100.0
LIST_MAX = 200                                # entries of a list (multiples, adjustments, market values)
MONTH = re.compile(r"(19|20|21)\d\d-(0[1-9]|1[0-2])")
DEPRECIATION = re.compile(r"abschreib|\bafa\b")
# Which tax it is, by its words: taxes on income stand below EBITDA; every other one (wage tax is pay, a car's, a property's) is
# an expense of the business (HGB section 275: "Steuern vom Einkommen und vom Ertrag" apart from "sonstige Steuern")
INCOME_TAX = re.compile(r"koerperschaft|\bkst\b|gewerbesteuer|\bgewst|einkommens?steuer|\best\b|ertrags?steuer|kapitalertrag|\bkap?est\b|abgeltungs?steuer|solidar|\bsoli?z?\b|kirchensteuer")
PAY_TAX = re.compile(r"lohn|\blst\b|gehalt|gehaelter|personal|mitarbeiter|arbeitnehmer|minijob")
OTHER_TAX = re.compile(r"umsatzsteuer|\bust\b|ustva|vorsteuer|mehrwertsteuer|\bmwst\b|kfz|kraftfahrzeug|fahrzeug|grundsteuer|grunderwerb|versicherungsteuer|versicherungssteuer"
                       r"|stromsteuer|energiesteuer|biersteuer|schaumweinsteuer|vergnuegungsteuer|vergnuegungssteuer|hundesteuer|\bzoll|einfuhr|saeumnis|verspaetung")
TAX_WORD = re.compile(r"steuer(?!berat)|finanzamt|solidar|\bkst\b|\bgewst")

Reason = List[Any]                            # [text key, what it names ...] -- shown in your language (text(), app.js fwText)


def text(r: Iterable[Any]) -> str:
    """A reason or label in your language: a number first counts its singular or plural."""
    key, *args = r
    return trn(key, args[0], *args[1:]) if args and isinstance(args[0], int) else tr(key, *args)


def line_name(x: dict) -> str:
    """What a line of Valued.derive is called, in your language (as app.js fwLabel)."""
    lbl = x.get("lbl")
    return text([lbl[0]] + [tr(a) if lbl[0] == "fw_x_betrieb" else a for a in lbl[1:]]) if lbl else str(x.get("name") or "")


# ---------------------------------------------------------------------------
# The settings
# ---------------------------------------------------------------------------

def clean(raw: Any) -> dict:
    """A company's valuation as the settings keep it: every value of the wrong kind dropped (what is there but wrong stays, the
    check names it), empty entries gone. {}: the standard, nothing entered."""
    if not isinstance(raw, dict):
        return {}

    def number(v: Any) -> Optional[float]:
        return v if isinstance(v, (int, float)) and not isinstance(v, bool) and v == v and abs(v) != float("inf") else None

    def txt(v: Any, n: int) -> str:
        return v.strip()[:n] if isinstance(v, str) else ""

    def rows(key: str) -> List[dict]:
        v = raw.get(key)
        return [x for x in v if isinstance(x, dict)][:LIST_MAX] if isinstance(v, list) else []
    out: Dict[str, Any] = {}
    method = txt(raw.get("method"), 20)
    if method and method != "area":
        out["method"] = method
    ms = [{"from_date": txt(m.get("from_date"), 10), "factor": number(m.get("factor"))} for m in rows("multiples")]
    ms = sorted((m for m in ms if m["factor"] is not None or m["from_date"]), key=lambda m: m["from_date"])
    if ms:
        out["multiples"] = ms
    if txt(raw.get("period"), 20) not in ("", "rolling12"):
        out["period"] = txt(raw.get("period"), 20)
    if txt(raw.get("source"), 20):
        out["source"] = txt(raw.get("source"), 20)
    ye = raw.get("year_end")
    if isinstance(ye, int) and not isinstance(ye, bool) and ye != 12:
        out["year_end"] = ye
    adj = [{"amount": number(a.get("amount")), "per": txt(a.get("per"), 10) or "once", "from": txt(a.get("from"), 10), "to": txt(a.get("to"), 10),
            "reason": txt(a.get("reason"), 200), **({"source": txt(a.get("source"), 20)} if txt(a.get("source"), 20) else {})} for a in rows("adjustments")]
    adj = [a for a in adj if a["amount"] is not None or a["reason"] or a["from"] or a["to"]]
    if adj:
        out["adjustments"] = adj
    ws = [{"account": txt(w.get("account"), 400), "amount": number(w.get("amount")), "from_date": txt(w.get("from_date"), 10),
           "reason": txt(w.get("reason"), 200)} for w in rows("worths")]
    ws = [w for w in ws if w["account"] or w["amount"] is not None]
    if ws:
        out["worths"] = ws
    ex = raw.get("extra")
    ex = [x.strip()[:400] for x in ex if isinstance(x, str) and x.strip()][:LIST_MAX] if isinstance(ex, list) else []
    if ex:
        out["extra"] = ex
    return out


def method(cfg: Optional[dict]) -> str:
    """The method chosen for a company (its entry in companies): "area" without one."""
    v = (cfg or {}).get("valuation")
    return (v.get("method") if isinstance(v, dict) else None) or "area"


def chosen(config: Optional[dict]) -> List[dict]:
    """The companies with a participation valued by another method than the state of the area."""
    return [c for c in (config or {}).get("companies") or [] if isinstance(c, dict) and c.get("participation") and method(c) != "area"]


def basis(ledger: Ledger, config: dict) -> list:
    """What the rules depend on beside their own settings and the bookings, once a method is chosen (core.run_once): the cash
    flow's positions, the properties, up to when each account was fetched, and what the companies' files say. Nothing without one."""
    cs = chosen(config)
    if not cs:
        return []
    fetched = sorted((a.uuid, a.refresh.strftime("%Y-%m")) for a in ledger.accounts.values() if a.refresh is not None) \
        if any(method(c) == "ebitda" for c in cs) else []
    ask = ledger.books
    books = [(str(c.get("area")), ask(str(c.get("area")))["mark"]) for c in cs if method(c) == "ebitda"] if ask else []
    return [config.get("cashflow"), config.get("real_estate"), fetched] + ([books] if books else [])


def _day(s: Any) -> Optional[date]:
    try:
        d = date.fromisoformat(s) if isinstance(s, str) and len(s) == 10 else None
    except ValueError:
        return None
    return d if d and 1990 <= d.year <= 2100 else None


def _idx(mk: str) -> int:
    return int(mk[:4]) * 12 + int(mk[5:7]) - 1


def _mk(i: int) -> str:
    return "%04d-%02d" % (i // 12, i % 12 + 1)


def _shown(i: int) -> str:
    return "%02d/%04d" % (i % 12 + 1, i // 12)


def _end(i: int) -> date:
    return month_end(i // 12, i % 12 + 1)


def problems(cfg: dict, name_of: Callable[[Any], str] = lambda ref: str(ref).split("|")[-1].strip()) -> List[Reason]:
    """What is wrong or missing in the valuation of a company, for the method it uses (what is entered for another one waits).
    name_of: an account's name as it is now (Ledger.name_of)."""
    v = clean(cfg.get("valuation"))
    m = v.get("method") or "area"
    out: List[Reason] = []
    if m not in METHODS:
        return [["fw_e_verfahren", str(m)]]
    if m == "ebitda":
        ms = v.get("multiples") or []
        if not ms:
            out.append(["fw_e_vielfaches_fehlt"])
        if any(x["factor"] is None or not 0 < x["factor"] <= FACTOR_MAX for x in ms):
            out.append(["fw_e_vielfaches"])
        if any(x["from_date"] and _day(x["from_date"]) is None for x in ms) or len({x["from_date"] for x in ms}) < len(ms):
            out.append(["fw_e_vielfaches_ab"])
        if v.get("period", "rolling12") not in PERIODS or not 1 <= v.get("year_end", 12) <= 12:
            out.append(["fw_e_zeitraum"])
        if v.get("source", FROM[0]) not in FROM or any(a.get("source", FROM[0]) not in FROM for a in v.get("adjustments") or []):
            out.append(["fw_e_quelle"])
        for i, a in enumerate(v.get("adjustments") or [], 1):
            name = a["reason"] or str(i)
            if a["amount"] is None or abs(a["amount"]) < 0.005 or abs(a["amount"]) > AMOUNT_MAX:
                out.append(["fw_e_ber_betrag", name])
            if a["per"] not in PER or not MONTH.fullmatch(a["from"]) or (a["to"] and (not MONTH.fullmatch(a["to"]) or a["to"] < a["from"])):
                out.append(["fw_e_ber_zeitraum", name])
            if not a["reason"]:
                out.append(["fw_e_ber_grund", name])
    if m == "substance":
        seen: Set[Tuple[str, str]] = set()
        for w in v.get("worths") or []:
            name = name_of(w["account"]) or "?"
            if not w["account"] or w["amount"] is None or not 0 <= w["amount"] <= AMOUNT_MAX or _day(w["from_date"]) is None:
                out.append(["fw_e_marktwert", name])
            k = (w["account"].split("|")[0].strip(), w["from_date"])
            if k in seen:
                out.append(["fw_e_marktwert_doppelt", name])
            seen.add(k)
    return out


# ---------------------------------------------------------------------------
# Companies that hold one another
# ---------------------------------------------------------------------------

def order(ledger: Ledger, companies: List[dict], areas: Dict[str, dict]) -> Tuple[List[int], Set[int]]:
    """The companies with a participation so that one comes before the company that holds it (its value counts there), else as
    they stand, and those that hold one another in a circle: none of them has a value that rests on anything else."""
    inside: Dict[str, Set[int]] = {}               # account -> the companies whose participation account it is
    for i, c in enumerate(companies):
        if c.get("participation"):
            try:
                inside.setdefault(ledger.resolve(c["participation"]).uuid, set()).add(i)
            except KeyError:
                pass
    held = {i: sorted({j for a in (areas.get(str(c.get("area"))) or {}).get("leaves") or [] for j in inside.get(a.uuid, ())})
            for i, c in enumerate(companies)}                 # company -> the companies it holds a participation in

    def below(i: int) -> Set[int]:
        found: Set[int] = set()
        todo = list(held[i])
        while todo:
            j = todo.pop()
            if j not in found:
                found.add(j)
                todo.extend(held[j])
        return found
    under = {i: below(i) for i in held}
    circle = {i for i in held if i in under[i]}
    # (fewest below first keeps every company behind what it holds; within a circle there is no such order: as they stand)
    return sorted(held, key=lambda i: (len(under[i]), i)), circle


# ---------------------------------------------------------------------------
# EBITDA: what the business earned, from a source
# ---------------------------------------------------------------------------

def tax_kind(words: str) -> str:
    """Which tax some words name: "income" (below EBITDA), "other" (an expense), "" when they do not say -- or name both."""
    s = fold_text(words)
    pay, other, income = PAY_TAX.search(s), OTHER_TAX.search(s), INCOME_TAX.search(s)
    if pay and not re.search(r"koerperschaft|\bkst\b|gewerbesteuer|\bgewst", s):          # (withheld from pay: income tax, church tax, solidarity surcharge as well)
        return "other"
    return "" if bool(income) == bool(other or pay) else "income" if income else "other"


def category_tax(path: str) -> str:
    """The same from a category: its own name first, then the one above it ("Steuern / Körperschaftsteuer", "Personal / Steuern")."""
    return next((k for k in map(tax_kind, reversed(re.split(r"\s*(?:\\| / )\s*", path or ""))) if k), "")


class Earnings:
    """What a company earned before interest, taxes on its income and depreciation, month by month (months as numbers: _idx).
    A source fills it: rows (label and name of each line), amounts per month and row, what is left out on purpose, the bookings
    it cannot place without a guess, and the first and last month it knows in full -- with what holds them back."""
    source = ""

    def __init__(self) -> None:
        self.rows: List[dict] = []                                        # {"lbl": [key, ...], "name"}, in the order of the cash flow
        self.months: Dict[int, Dict[int, float]] = {}                     # month -> row -> amount
        self.left: Dict[str, Dict[int, float]] = {"taxes": {}, "book": {}}  # taxes on income, changes in value booked as an expense
        # month -> bookings it cannot place: how many, sum, which -- without a category; a tax that does not say which one it is
        self.open: Dict[int, Tuple[int, float, List[int]]] = {}
        self.vague: Dict[int, Tuple[int, float, List[int]]] = {}
        self.first: Optional[int] = None                                  # the first month known in full (None: no bookings at all)
        self.last: Optional[int] = None                                   # the last one (None: up to now)
        self.first_why = ""                                               # the account whose history begins only then
        self.last_why: List[str] = []                                     # the account fetched last then, and the day


def cashflow_earnings(ledger: Ledger, area: dict, roles: Dict[str, str], config: dict, today: date) -> Earnings:
    """EBITDA from the area's cash flow, exactly the rows its page shows: income and expenses by position, the VAT received and
    paid among them (receipts and payments are gross) -- without taxes on income, interest, investment income and what partners
    pay in or take out. A booking without a category is not guessed: its month is open until it has one."""
    out = Earnings()
    out.source = "cashflow"
    leaves: List[Account] = [a for a in area["leaves"] if roles.get(a.uuid) not in OFF_BALANCE and not foreign_currency(a)]
    days = [t.booking_date for a in leaves for t in ledger.transactions(a.uuid) if t.booked]
    if not days:
        return out
    aid = str(area.get("id") or "")
    bil = config.get("balance") or {}
    kept: Dict[str, str] = {}
    for ref, v in (bil.get("history_source") or {}).items():
        try:
            kept[ledger.resolve(ref).uuid] = v
        except KeyError:
            pass
    mine = [im for im in config.get("real_estate") or [] if isinstance(im, dict) and str(im.get("area") or "") == aid]
    first = min(min(days), today)
    R, _in, _w = classify(ledger, leaves, roles, config, months_between(date(first.year, first.month, 1), today),
                          {a.uuid: verlauf_quelle(a, kept) for a in leaves}, area_names(ledger, config), area.get("kind") == "company",
                          {str(im["category"]): str(im.get("name") or "") for im in mine if im.get("category")}, None, aid,
                          tuple(sorted(str(im.get("name") or "") for im in mine)), area_form(area))
    by_id = {t.id: t for a in leaves for t in ledger.transactions(a.uuid)}
    rows: List[Tuple[float, int, dict, Dict[int, float]]] = []
    for n, ((sec, row), vals) in enumerate(R.vals.items()):
        meta, lbl = R.meta[(sec, row)], list(R.meta[(sec, row)].get("lbl") or [])
        earned = sec in ("income", "expenses")
        if not earned and meta["kind"] not in ("capital_income", "interest"):
            continue                                  # a transfer, a repayment, a contribution: neither earned nor spent
        loose = (R.det.get((sec, row)) or {}).get("")          # its bookings without a category (placed by their words: an estimate)
        blank = earned and lbl[:1] == ["cf_ohne_kategorie"]
        # its categories that name a tax -> which; in the rows of taxes and refunds also one that does not say ("Steuern")
        said = {c: category_tax(called(c, config)) for c in R.det.get((sec, row)) or {} if earned and c and (lbl[:1] == ["pos_taxes"] or TAX_WORD.search(fold_text(called(c, config))))}
        taxes = [(c, k) for c, k in said.items() if k == "income" or (not k and lbl[:1] in (["pos_taxes"], ["pos_refunds"]))]
        ids = R.ids.get((sec, row)) or {}
        per: Dict[int, float] = {}
        for mk, amount in vals.items():
            i, txs = _idx(mk), [by_id[x] for x in dict.fromkeys(ids.get(mk) or ()) if x in by_id]
            if blank or (loose and mk in loose):
                which = [t.id for t in txs if blank or not t.category_path]
                c, s, w = out.open.get(i, (0, 0.0, []))
                out.open[i] = (c + max(len(which), 1), round(s + (amount if blank else loose[mk]), 2), w + which)
            if not earned or blank:
                continue
            amount -= loose.get(mk, 0.0) if loose else 0.0          # (what has no category stands apart: open)
            # a change in value booked under an expense's category (a depreciation, in the asset's own account): no payment
            booked = {t.id for t in txs if roles.get(t.account_uuid) in ASSET_ROLES
                      or (roles.get(t.account_uuid) != "cash" and DEPRECIATION.search(fold_text(called(norm_cat(t.category_path or ""), config))))}
            book = round(sum(t.amount for t in txs if t.id in booked), 2)
            if book:
                out.left["book"][i] = round(out.left["book"].get(i, 0.0) + book, 2)
            amount = round(round(amount, 2) - book, 2)
            for c, kind in taxes:
                part_ = R.det[(sec, row)][c]
                if mk not in part_:
                    continue
                whose = [t for t in txs if norm_cat(t.category_path) == c]
                rest = round(part_[mk] - sum(t.amount for t in whose if t.id in booked), 2)
                whose = [t for t in whose if t.id not in booked]
                income, vague = (rest, []) if kind else (0.0, [])
                if not kind:                          # the category does not say which tax: what the booking itself says
                    named = [(t, tax_kind(t.name + " " + t.purpose + " " + t.booking_text)) for t in whose]
                    income = round(sum(t.amount for t, k in named if k == "income"), 2)
                    vague = [t for t, k in named if not k]
                    unsaid = round(rest - sum(t.amount for t, k in named if k), 2)
                    if vague or unsaid:
                        n_, s, w = out.vague.get(i, (0, 0.0, []))
                        out.vague[i] = (n_ + max(len(vague), 1), round(s + unsaid, 2), w + [t.id for t in vague])
                        amount = round(amount - unsaid, 2)
                if income:
                    out.left["taxes"][i] = round(out.left["taxes"].get(i, 0.0) + income, 2)
                    amount = round(amount - income, 2)
            if amount:
                per[i] = amount
        if per:
            rows.append((meta.get("ord", 500), n, {"lbl": ["fw_l_steuern"] if lbl[:1] == ["pos_taxes"] else lbl or None, "name": row}, per))
    for r, (_o, _n, meta, per) in enumerate(sorted(rows, key=lambda x: x[:2])):
        out.rows.append(meta)
        for i, a in per.items():
            out.months.setdefault(i, {})[r] = a
    # Known in full: from the first booking of an account that began at nothing -- one that began with a balance had a history
    # before (its first month may lack bookings) -- up to the month before the one an account was last fetched in
    paying = [a for a in leaves if (roles.get(a.uuid) == "cash" or "kreditkart" in (a.type or "").lower()) and ledger.transactions(a.uuid)]
    begun: List[int] = []
    for a in paying:
        txs = ledger.transactions(a.uuid)
        start = min(t.booking_date for t in txs)
        i = start.year * 12 + start.month - 1
        if abs(a.balance - sum(t.amount for t in txs)) < 0.005:
            begun.append(i)
        elif out.first is None or i + 1 > out.first:
            out.first, out.first_why = i + 1, a.name
    if out.first is None:
        out.first = min(begun) if begun else first.year * 12 + first.month - 1
    online = [a for a in paying if a.refresh is not None and a.refresh.year >= 2005 and abs(a.balance) >= 0.005
              and ledger.fetch_kind(a.uuid, config)[0] == "online"]
    if online:
        newest = max(a.refresh for a in online)
        quiet = int(bil.get("inactive_months", 12) or 12) * 30.5          # an account no longer fetched for so long is given up (as on the balance sheet)
        at = min((a for a in online if (newest - a.refresh).days <= quiet), key=lambda a: a.refresh)
        out.last = at.refresh.year * 12 + at.refresh.month - 2
        out.last_why = [at.name, at.refresh.strftime("%d.%m.%Y")]
    return out


SOURCES: Dict[str, Callable[[Ledger, dict, Dict[str, str], dict, date], Earnings]] = {"cashflow": cashflow_earnings}


def earnings(ledger: Ledger, area: dict, roles: Dict[str, str], config: dict, today: date, source: str = "cashflow") -> Earnings:
    """What a company earned, from its source -- once per state of its accounts and settings (the cash flow of a company is the
    slow part; the approval list plans several times on copies of the same ledger: Ledger.fork shares what is kept here)."""
    accs = area["leaves"]
    sig = hash((source, str(area.get("id")), today, tuple(
        (a.uuid, round(a.balance, 2), a.refresh, roles.get(a.uuid), tuple(
            (t.id, t.booking_date, t.amount, t.category_path, t.booked, "" if t.id > 0 else t.name + "\n" + t.purpose) for t in ledger.transactions(a.uuid)))
        for a in accs),
        json.dumps([config.get(k) for k in ("cashflow", "areas", "account_mirrors", "real_estate", "balance", "fetch")]
                   + [[{k: v for k, v in c.items() if k != "valuation"} for c in config.get("companies") or [] if isinstance(c, dict)]], sort_keys=True, default=str)))
    cache = ledger.__dict__.setdefault("_earnings", {})
    if sig not in cache:
        if len(cache) > 24:
            cache.clear()
        cache[sig] = SOURCES[source](ledger, area, roles, config, today)
    return cache[sig]


def adjustment(a: dict, lo: int, hi: int) -> Optional[float]:
    """What an adjustment changes in the months lo to hi: its amount for each month, for each year (a twelfth a month), or once
    over its period -- spread evenly, its parts add up to it to the cent. None: not in these months. No end: goes on (once: its
    one month)."""
    a0 = _idx(a["from"])
    a1 = _idx(a["to"]) if a["to"] else a0 if a["per"] == "once" else hi
    s, e = max(a0, lo), min(a1, hi)
    if e < s:
        return None
    if a["per"] == "once":
        n = a1 - a0 + 1
        return round(part(a["amount"], e - a0 + 1, n) - part(a["amount"], s - a0, n), 2)
    return part(a["amount"], e - s + 1, 12 if a["per"] == "year" else 1)


# ---------------------------------------------------------------------------
# The value, day by day
# ---------------------------------------------------------------------------

# the balance sheet's positions in the bridge from enterprise to equity value: financial debts and cash first (net financial
# debt), then what the business does not need for its earnings
BOOK_PARTS = {"gross": "bu_f_gross", "costs": "bu_t_costs"}          # what a part of the books' EBITDA is called where it is no item of the income statement
BY_CASH, BY_BOOKS = ", EBITDA-Multiplikator", " laut Buchhaltung"
BRIDGE = ("liabilities", "cash", "securities", "term_investments", "participations", "receivables", "other") + OPERATING


class Valued(ValueSeries):
    """The value of a company by its method, at the end of past days and now -- used by the booking rule like the state of the
    area (ValueSeries), and derive() with every line behind it."""
    by_method = True          # (always the exact value, too: no cent kept from how Kontor rounded before methods existed)

    def __init__(self, ledger: Ledger, area: dict, cfg: dict, roles: Dict[str, str], config: Optional[dict], share: float, today: date,
                 circle: bool = False, stakes: Optional[Dict[str, str]] = None) -> None:
        self.accs = [a for a in area["leaves"] if roles.get(a.uuid) not in VALUE_OFF]
        if method(cfg) == "area":                     # (its past days are the rule's own series: here only today, from the balances)
            self.factor, self.unknown, self.of, self.change_days = share, [], {}, []
            self.foreign = [a.name for a in self.accs if (a.currency or "EUR").upper() != "EUR" and (abs(a.balance) >= 0.005 or ledger.transactions(a.uuid))]
        else:
            super().__init__(ledger, self.accs, config, share)
        self.ledger, self.area, self.roles, self.today, self.circle = ledger, area, roles, today, circle
        self.config = config or {}
        self.stakes = stakes or {}                    # an account that holds a participation -> the company's area
        self.cfg = clean(cfg.get("valuation"))
        self.method = self.cfg.get("method") or "area"
        self.wrong = problems(cfg, ledger.name_of)
        self.limited = area_form(area) == "corporation"
        self.earn: Optional[Earnings] = None
        self._windows: Dict[tuple, dict] = {}
        self.files: List[dict] = []                   # what the books say: every twelve months they prove, every balance sheet
        self.sheets: List[dict] = []
        self.owners: Set[str] = set()                 # the partners' own accounts
        self.worths: Dict[str, List[Tuple[date, float, str]]] = {}
        self.missing: List[Tuple[Reason, Optional[date]]] = []          # why it is unknown, and until which day (None: every day)
        self.gone: Dict[Tuple[str, date], date] = {}  # (account, a market value's day) -> the day its balance went to 0 after it
        self.extra: Set[str] = set()
        days = set(self.change_days)
        if self.wrong or self.method not in METHODS:
            return
        if self.method == "substance":
            mine = {a.uuid for a in self.accs}
            for w in self.cfg.get("worths") or []:
                try:
                    u = ledger.resolve(w["account"]).uuid
                except KeyError:
                    u = ""
                if u not in mine:
                    self.missing.append((["fw_u_marktwert_konto", ledger.name_of(w["account"])], None))
                    continue
                at = date.fromisoformat(w["from_date"])
                self.worths.setdefault(u, []).append((at, cents(w["amount"]), w["reason"]))
                days.add(at)
                end = self._emptied(u, at)
                if end is not None:
                    self.gone[(u, at)] = end
            for im in (config or {}).get("real_estate") or []:          # a property without an account holds a worth nobody entered
                if isinstance(im, dict) and str(im.get("area") or "") == str(area.get("id")) and not im.get("in_planning"):
                    try:
                        known = ledger.resolve(str(im.get("property_account") or "")).uuid in mine
                    except KeyError:
                        known = False
                    if not known:                     # (sold: what came in for it is on an account from the end of that month on)
                        dep = im.get("depreciation") if isinstance(im.get("depreciation"), dict) else {}
                        sold = _end(_idx(str(dep["sold"]))) if MONTH.fullmatch(str(dep.get("sold") or "")) else None
                        self.missing.append((["fw_u_objekt", str(im.get("name") or "?")], sold))
                        if sold is not None:
                            days.add(sold)
        elif self.method == "ebitda":
            for ref in self.cfg.get("extra") or []:
                try:
                    self.extra.add(ledger.resolve(ref).uuid)
                except KeyError:
                    pass                              # an account gone from MoneyMoney: nothing left to count
            self.earn = earnings(ledger, area, roles, config or {}, today)
            if self.earn.first is not None:
                last = today.year * 12 + today.month - 2
                days.update(_end(i) for i in range(self.earn.first + 11, last + 1) if self._year() is None or i % 12 + 1 == self._year())
            days.update(date.fromisoformat(m["from_date"]) for m in self.cfg["multiples"] if m["from_date"])
            ask = ledger.books if self.cfg.get("source") != "cashflow" else None
            if ask:
                got = ask(str(area.get("id")))
                self.files = [dict(w, hi=_idx(w["to"])) for w in got["windows"] if self._year() in (None, int(w["to"][5:]))]
                self.sheets = [dict(b, at=_idx(b["to"])) for b in got["balances"]]
                self.owners = shareholder_ids(ledger, roles)
                days.update(_end(i) for w in self.files if not w["why"] for i in (w["hi"], w["hi"] + BOOKS_AGE + 1))
                days.update(_end(b["at"]) for b in self.sheets if not b["why"])
        begun = self.change_days[0] if self.change_days else date.min       # (never before the company's first booking: "alles" begins there)
        self.change_days = sorted(d for d in days if begun <= d <= today)

    def _year(self) -> Optional[int]:
        """The last month of the fiscal year EBITDA is taken for; None: the last twelve months."""
        return self.cfg.get("year_end", 12) if self.cfg.get("period") == "year" else None

    def _balance(self, k: int, day: Optional[date]) -> Optional[float]:
        """The balance of account k at the end of a day (None: now); None: not known, 0 before it existed."""
        a = self.accs[k]
        if day is None:
            return round(a.balance, 2)
        p = self.of.get(a.uuid)
        return None if p is None else round(self.balance_at(p, day), 2)

    def _emptied(self, u: str, since: date) -> Optional[date]:
        """The first day from `since` on an account stood at 0 after it had stood at something -- what it held is sold: a market
        value entered before does not count beside the price. None: never (also one kept at 0 all along, its worth only entered)."""
        p, had = self.of.get(u), False
        if p is None:
            return None
        dates, sums, opening = p[:3]                  # (what it held before its first booking counts here: a sale may be its only one)
        for d in [since] + [x for x in dates if x > since]:
            i = bisect_right(dates, d)
            left = abs(opening + (sums[i - 1] if i else 0.0)) >= 0.005
            if had and not left:
                return d
            had = had or left
        return None

    def _moved(self, u: str, since: date, day: date) -> float:
        """What was bought, sold or paid off on an account since a market value's day -- not a depreciation, none of Kontor's own."""
        return round(sum(t.amount for t in self.ledger.transactions(u) if since < t.booking_date <= day
                         and not DEPRECIATION.search(fold_text(called(norm_cat(t.category_path or ""), self.config))) and not has_mark(t.purpose or "")), 2)

    def behind(self, day: date) -> bool:
        """A month's end whose own month is not fetched in full yet: its EBITDA would still be the one of the months before."""
        return bool(self.method == "ebitda" and self.earn is not None and self.earn.last_why and day == month_end(day.year, day.month)
                    and not self.by_books(day) and self._earned(day.year * 12 + day.month - 1)["stale"])

    def _month(self, day: Optional[date]) -> int:
        """The last month over at the end of a day (None: now, or a month still running: the one before)."""
        d = day or self.today
        i = d.year * 12 + d.month - 1
        return i - 1 if day is None or d != _end(i) else i

    def by_books(self, day: Optional[date]) -> bool:
        """Whether EBITDA is the books' at the end of a day: as you say, else as soon as they have twelve months nothing is open in --
        from then on, never back to the cash flow because they are old."""
        source = self.cfg.get("source")
        return self.method == "ebitda" and (source == "books" or not source and self._proved(self._month(day)) is not None)

    def _proved(self, end: int) -> Optional[dict]:
        return max((w for w in self.files if w["hi"] <= end and not w["why"]), key=lambda w: w["hi"], default=None)

    def _waiting(self, end: int) -> Optional[dict]:
        """The newest twelve months of the books that do not count yet, newer than those that do."""
        now, w = self._proved(end), max((w for w in self.files if w["hi"] <= end), key=lambda w: w["hi"], default=None)
        return w if w and w["why"] and (now is None or w["hi"] > now["hi"]) else None

    def _adjust(self, out: dict, source: str) -> dict:
        """The adjustments of the window's months (without those meant for the other source: what the books have right already would
        count twice), and what is earned with them."""
        for a in self.cfg.get("adjustments") or []:
            v = adjustment(a, out["lo"], out["hi"]) if a.get("source", source) == source else None
            if v is not None:
                out["adjustments"].append({"name": a["reason"], "amount": v})
        out["adjusted"] = round(out["ebitda"] + sum(x["amount"] for x in out["adjustments"]), 2)
        out["source"] = source
        return out

    def _booked(self, end: int) -> dict:
        """The same as _earned out of the books: the newest twelve months (or fiscal year) up to `end` nothing is open in."""
        w = self._proved(end)
        key = ("books", w and w["hi"], w is None or end - w["hi"] > BOOKS_AGE)
        if key not in self._windows:
            hi = w["hi"] if w else end
            out: dict = {"lo": hi - 11, "hi": hi, "stale": False, "unknown": [], "lines": [], "adjustments": [], "left": {}, "ids": [], "open": []}
            if w is None:
                out["unknown"].append(["fw_u_keine_buchhaltung"])
            elif end - hi > BOOKS_AGE:
                out["unknown"].append(["fw_u_buchhaltung_alt", _shown(hi), str(BOOKS_AGE)])
            out["lines"] = [{"lbl": ["fw_l_ebitda_bwa" if k == "ebitda" else BOOK_PARTS.get(k) or "bu_p_" + k], "name": k, "amount": v / 100} for k, v in (w or {"parts": {}})["parts"].items() if v]
            out["ebitda"] = round((w["v"] if w else 0) / 100, 2)
            self._windows[key] = self._adjust(out, "books")
        return self._windows[key]

    def _beside(self, end: int) -> Tuple[List[dict], List[dict], List[Reason], List[Reason]]:
        """The debts and the money only the books know (lines of the bridge), what else they name (left out), why it is unknown, notes: the
        newest balance sheet up to `end` nothing is open in, less what the accounts showed the same evening -- so that the accounts of the
        day and this together are the books' net debt, carried on by every payment since."""
        b = max((b for b in self.sheets if b["at"] <= end and not b["why"]), key=lambda b: b["at"], default=None)
        if b is None:
            return [], [], [], [["fw_n_buch_ohne_bilanz"]]
        day, p = _end(b["at"]), lambda *keys: sum(b["posts"].get(k, 0) for k in keys)
        shown = day.strftime("%d.%m.%Y")
        cash = debts = loans = partners = 0.0
        blind, paper = [], False
        for k, a in enumerate(self.accs):
            role = self.roles.get(a.uuid) or "other"
            paper = paper or role in ("securities", "participations")
            if role not in ("cash", "term_investments", "liabilities") or (a.currency or "EUR").upper() != "EUR":
                continue
            v = self._balance(k, day)
            if v is None:
                if a.name in self.unknown:
                    blind.append(a.name)
                continue
            owed = owed_as(a, role, self.owners)
            if owed == "partner":
                partners += v
            elif role == "liabilities" or v < 0:          # (a credit card is owed like a supplier: not among the books' loans)
                debts += 0.0 if owed == "owed" else v
                loans += v if role == "liabilities" and owed != "owed" else 0.0
            else:
                cash += v
        # a partner's loan the books hold among the other loans, in Kontor an account of the partner's: once -- the accounts already
        # hold it, so what they show beyond the books' own line for partners stands for as much of the books' loans that no loan
        # account of another's stands for (an overdrawn bank account does not: the books have it among the bank's)
        owed_books, over = p("bonds", "loans_bank", "loans_other", "payables_group") / 100, max(0.0, -min(partners, 0.0) - p("payables_partners") / 100)
        twice = min(over, max(0.0, owed_books + loans), p("loans_other", "payables_group") / 100)          # (never of a bank's loan: that is no partner's)
        lines = [{"k": "item", "lbl": ["fw_l_buch_schulden", shown], "amount": round(-owed_books - debts + twice, 2)},
                 {"k": "item", "lbl": ["fw_l_buch_gesellschafter", shown], "amount": round(min(0.0, -p("payables_partners") / 100 - min(partners, 0.0)), 2) if self.limited else 0},
                 {"k": "item", "lbl": ["fw_l_buch_geld", shown], "amount": round(p("cash") / 100 - cash, 2)},
                 {"k": "item", "lbl": ["fw_l_buch_wertpapiere", shown], "amount": 0 if paper else round(p("securities") / 100, 2)}]
        left = [{"lbl": ["fw_x_buch_rueckstellungen", shown], "amount": round(-p("provisions") / 100, 2)},
                {"lbl": ["fw_x_buch_finanzanlagen", shown], "amount": 0 if paper else round(p("financial") / 100, 2)},
                {"lbl": ["fw_x_buch_gesellschafter", shown], "amount": 0 if self.limited or partners else round(-p("payables_partners") / 100, 2)}]
        return [x for x in lines if x["amount"]], [x for x in left if x["amount"]], [["fw_u_verlauf", ", ".join(blind[:3])]] if blind else [], []

    def _earned(self, end: int) -> dict:
        """EBITDA of the twelve months up to `end` (or the last fiscal year finished by then) out of the cash flow, adjusted, line by
        line; what is unknown in them, and why."""
        e = self.earn
        hi = end if e.last is None else min(end, e.last)
        stale = hi < end
        if self._year() is not None:
            whole = end - (end % 12 + 1 - self._year()) % 12
            hi -= (hi % 12 + 1 - self._year()) % 12
            stale = hi < whole
        if (hi, stale) in self._windows:
            return self._windows[(hi, stale)]
        lo = hi - 11
        out: dict = {"lo": lo, "hi": hi, "stale": stale, "unknown": [], "lines": [], "adjustments": [], "left": {}, "ids": []}
        if e.first is None:
            out["unknown"].append(["fw_u_keine_buchungen"])
        elif lo < e.first:
            n = max(hi - e.first + 1, 0)
            out["unknown"].append(["fw_u_monate_konto", n, _shown(e.first), e.first_why] if e.first_why else ["fw_u_monate", n, _shown(e.first)])
        out["open"] = []
        short = bool(out["unknown"])
        for months, why, lbl in ((e.open, "fw_u_ohne_kategorie", "fw_l_offen"), (e.vague, "fw_u_steuerart", "fw_l_steuerart")):
            opened = [months[i] for i in range(lo, hi + 1) if i in months]
            if opened and not short:
                n, total = sum(c for c, _, _ in opened), round(sum(s for _, s, _ in opened), 2)
                out["unknown"].append([why, n, shown_eur(total), _shown(lo), _shown(hi)])
                out["ids"] += [t for _, _, ids in opened for t in ids]
                out["open"].append({"k": "open", "lbl": [lbl, n], "amount": total})
        out["ids"] = out["ids"][-BOOKED_IDS:]          # (the page's filter goes in the address)
        for r, meta in enumerate(e.rows):
            a = round(sum(e.months.get(i, {}).get(r, 0.0) for i in range(lo, hi + 1)), 2)
            if a:
                out["lines"].append(dict(meta, amount=a))
        out["ebitda"] = round(sum(x["amount"] for x in out["lines"]), 2)
        self._adjust(out, "cashflow")
        out["left"] = {k: round(sum(per.get(i, 0.0) for i in range(lo, hi + 1)), 2) for k, per in e.left.items()}
        self._windows[(hi, stale)] = out
        return out

    def multiple(self, day: date) -> Optional[dict]:
        """The multiple valid on a day: the last one from that day or before (one without a day: from the beginning)."""
        return next((m for m in reversed(self.cfg.get("multiples") or []) if (m["from_date"] or "0") <= day.isoformat()), None)

    def at(self, day: Optional[date]) -> Tuple[float, float, List[Reason]]:
        """(share x value, value, why it is unknown) at the end of `day`; None: now."""
        d = self.derive(day)
        return (0.0, 0.0, d["unknown"]) if d["unknown"] else (d["target"], d["value"], [])

    def derive(self, day: Optional[date]) -> dict:
        """The value with every step: lines {"k": what it is, "lbl": [text key, ...] and/or "name", "amount" | "factor", "items":
        its accounts}; every amount signed, so that they add up from one sum to the next. unknown: why there is no value."""
        d = day or self.today
        out: dict = {"area": str(self.area.get("id")), "name": self.area.get("name"), "method": self.method, "share": self.factor, "day": d.isoformat(),
                     "value": None, "target": None, "unknown": [], "lines": [], "left": [], "notes": [], "ids": []}
        lines, unknown = out["lines"], out["unknown"]
        unknown.extend(self.wrong)
        if self.wrong:
            return out
        if self.circle and self.method != "area":
            unknown.append(["fw_u_kreis"])
        unknown.extend(r for r, until in self.missing if until is None or d < until)
        if self.foreign:
            unknown.append(["fw_u_waehrung", ", ".join(self.foreign[:3])])
        groups: Dict[str, List[dict]] = {}
        blind: List[str] = []
        for k, a in enumerate(self.accs):
            if (a.currency or "EUR").upper() != "EUR":
                continue
            v = self._balance(k, day)
            item: Dict[str, Any] = {"name": a.name, "uuid": a.uuid}
            worth = next((w for w in sorted(self.worths.get(a.uuid, ()), reverse=True) if w[0] <= d), None)
            sold = self.gone.get((a.uuid, worth[0])) if worth else None
            if worth and sold is not None and sold <= d:
                out["notes"].append(["fw_n_marktwert_weg", a.name, worth[0].strftime("%d.%m.%Y"), sold.strftime("%d.%m.%Y")])
                worth = None
            elif worth and day is None and self._moved(a.uuid, worth[0], d):
                out["notes"].append(["fw_n_marktwert_alt", a.name, worth[0].strftime("%d.%m.%Y"), shown_eur(self._moved(a.uuid, worth[0], d))])
            if worth:
                item.update(book=v, amount=worth[1], lbl=["fw_l_marktwert", worth[0].strftime("%d.%m.%Y")], reason=worth[2])
            elif v is None:
                if a.name in self.unknown:
                    blind.append(a.name)
                continue
            else:
                item["amount"] = v
            if a.uuid in self.stakes:
                item["company"] = self.stakes[a.uuid]
            if item["amount"] or worth:
                groups.setdefault(self.roles.get(a.uuid) or "other", []).append(item)
        if blind:
            unknown.append(["fw_u_verlauf", ", ".join(blind[:3])])

        def group(role: str, items: List[dict]) -> dict:
            return {"k": "group", "role": role, "lbl": [ROLE_KEYS[role]], "amount": round(sum(x["amount"] for x in items), 2), "items": items}
        if self.method == "ebitda":
            end, books = self._month(day), self.by_books(day)
            w = self._booked(end) if books else self._earned(end)
            unknown.extend(w["unknown"])
            out["ids"] = w["ids"]
            out["period"], out["source"] = [_mk(w["lo"]), _mk(w["hi"])], w["source"]
            if day is None:
                self._say_source(out, w, end)
            if w["stale"] and self.earn.last_why and not w["unknown"]:
                out["notes"].append(["fw_n_abruf"] + self.earn.last_why)
            m = self.multiple(d)
            if m is None:
                unknown.append(["fw_u_vielfaches", d.strftime("%d.%m.%Y")])
            if any(x[0].startswith(("fw_u_monate", "fw_u_keine")) for x in w["unknown"]):          # (no sum of months that are not there)
                return out
            lines.extend(dict(x, k="item") for x in w["lines"])
            if w["open"]:                                 # (bookings nobody placed yet: no EBITDA from a guess)
                lines.extend(w["open"])
                lines.append({"k": "sum", "lbl": ["fw_l_ebitda"], "amount": None})
                return out
            lines.append({"k": "sum", "lbl": ["fw_l_ebitda"], "amount": w["ebitda"]})
            if w["adjustments"]:
                lines.extend(dict(x, k="item", adjustment=True) for x in w["adjustments"])
                lines.append({"k": "sum", "lbl": ["fw_l_ebitda_bereinigt"], "amount": w["adjusted"]})
            out["left"] += [{"lbl": ["fw_x_" + k], "amount": a} for k, a in w["left"].items() if a]
            if w["adjusted"] <= 0:
                unknown.append(["fw_u_negativ", shown_eur(w["adjusted"])])
            if unknown:
                return out
            total = part(w["adjusted"], m["factor"])
            out["ebitda"], out["multiple"] = w["adjusted"], m["factor"]
            lines.append({"k": "factor", "lbl": ["fw_l_vielfaches_ab", _day(m["from_date"]).strftime("%d.%m.%Y")] if m["from_date"] else ["fw_l_vielfaches"], "factor": m["factor"]})
            lines.append({"k": "sum", "lbl": ["fw_l_ev"], "amount": total})
            for role in BRIDGE:
                items = groups.get(role) or []
                if role in OPERATING:                     # in the enterprise value already -- but for what you said the business does not need
                    kept = [x for x in items if x["uuid"] not in self.extra]
                    if kept:
                        out["left"].append({"lbl": ["fw_x_betrieb", ROLE_KEYS[role]], "amount": group(role, kept)["amount"], "items": kept})
                    items = [x for x in items if x["uuid"] in self.extra]
                if items:
                    lines.append(group(role, items))
                    total = round(total + lines[-1]["amount"], 2)
            if books:
                more, beside, blind_, notes = self._beside(end)
                lines.extend(more)
                total = round(total + sum(x["amount"] for x in more), 2)
                out["left"] += beside
                out["notes"] += notes
                unknown.extend(blind_)
                if unknown:
                    return out
        else:
            total = 0.0
            for role in sorted(groups, key=lambda r: (r == "liabilities", BRIDGE.index(r) if r in BRIDGE else 99)):
                lines.append(group(role, groups[role]))
                total = round(total + lines[-1]["amount"], 2)
            if unknown:
                return out
        lines.append({"k": "sum", "lbl": ["fw_l_" + {"ebitda": "ek", "substance": "substanz"}.get(self.method, "stand")], "amount": total})
        if total < 0 and self.limited and self.method != "area":          # the owners of a company with limited liability owe nothing of it
            lines.append({"k": "floor", "lbl": ["fw_l_haftung"], "amount": -total})
            total = 0.0
        out["value"], out["target"] = total, part(total, self.factor)
        lines.append({"k": "share", "lbl": ["fw_l_anteil"], "factor": self.factor})
        lines.append({"k": "result", "lbl": ["fw_l_dein_anteil"], "amount": out["target"]})
        if self.method == "substance":
            out["notes"].append(["fw_n_latente_steuer"])
        return out

    def _say_source(self, out: dict, w: dict, end: int) -> None:
        """What the source of EBITDA leaves to say today: how old the books are, what in them does not count yet, what the other one says."""
        books, waits = w["source"] == "books", self._waiting(end)
        if books and not w["unknown"] and end - w["hi"] >= 3:
            out["notes"].append(["fw_n_buch_alt", end - w["hi"], _shown(w["hi"])])
        if waits:
            out["notes"] += [["fw_n_buch_wartet", _shown(waits["hi"] - 11), _shown(waits["hi"])]] + waits["why"][:5]
        if books and not w["unknown"]:
            c = self._earned(end)
            if not c["unknown"]:
                out["notes"].append(["fw_n_vergleich", _shown(c["lo"]), _shown(c["hi"]), shown_eur(c["adjusted"])])

    def label(self, day: Optional[date] = None) -> str:
        """How the value came about, in the purpose of a booking (German, as every text written to MoneyMoney)."""
        if self.method == "substance":
            return ", Substanzwert"
        if self.method == "ebitda":
            return BY_CASH + (BY_BOOKS if self.by_books(day) else "")
        return ""

    def switched(self, day: Optional[date], before: str) -> str:
        """Why a value adjustment waits for you although others do not: its EBITDA comes from another source than that of the one before
        it (before: its purpose) -- a jump of the method, not of the business."""
        if self.method != "ebitda" or BY_CASH not in before or (BY_CASH + BY_BOOKS in before) == self.by_books(day):
            return ""
        return tr("s_wert_quelle_neu") % tr("fw_q_books" if self.by_books(day) else "fw_q_cashflow")


def overview(ledger: Ledger, config: dict, bereiche: List[dict], roles: Dict[str, str], today: date) -> Dict[str, dict]:
    """Every company with a participation: its value today with all its lines (area id -> Valued.derive) -- for the pages that
    show it. A company without a share or an account has none."""
    areas = {str(b["id"]): b for b in bereiche}
    companies = [c for c in config.get("companies") or [] if isinstance(c, dict)]
    ranks, circle = order(ledger, companies, areas)
    held = stakes_of(ledger, companies)
    out: Dict[str, dict] = {}
    for i in ranks:
        c = companies[i]
        area = areas.get(str(c.get("area")))
        if area is None or area.get("share") is None or not c.get("participation"):
            continue
        out[str(area["id"])] = dict(Valued(ledger, area, c, roles, config, float(area["share"]), today, i in circle, held).derive(None),
                                    account=str(c["participation"]).split("|")[0].strip())
    stale_stakes(out)
    return out


def stale_stakes(values: Dict[str, dict]) -> None:
    """A company that holds a participation whose value is unknown today counts it as it was booked last (the balance MoneyMoney
    shows): its derivation says so."""
    for d in values.values():
        for item in (x for line in d["lines"] for x in line.get("items") or []):
            if (values.get(item.get("company") or "") or {}).get("unknown"):
                d["notes"].append(["fw_n_anteil_alt", item["name"]])


def stakes_of(ledger: Ledger, companies: List[dict]) -> Dict[str, str]:
    """Participation account -> the area of the company whose value it holds."""
    out: Dict[str, str] = {}
    for c in companies:
        if c.get("participation"):
            try:
                out[ledger.resolve(c["participation"]).uuid] = str(c.get("area"))
            except KeyError:
                pass
    return out
