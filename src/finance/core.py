"""Kernablaeufe, gemeinsam fuer Kommandozeile und Dienst: Daten holen, Konfiguration
pruefen, Lauf (Regeln anwenden, Buchungen schreiben, Berichte je Bereich bauen),
Einstellungspakete, Diagnoseprotokoll."""
from __future__ import annotations

import copy
import hashlib
import json
import math
import time
import logging
import os
import platform
import re
import resource
import threading
import traceback
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta
from typing import Any, Callable, Dict, List, Optional, Set, Tuple

from mm_bridge import Bridge, MoneyMoneyEmpty, MoneyMoneyError, MoneyMoneyLocked, MoneyMoneyNotPermitted, MoneyMoneyNotRunning
from model import MARK, UUID_RE, Account, Ledger, Tx, accounts_from_export, add_months, shown_eur, marks_in, month_key, own_booking, tx_from_export, norm_cat
import mm_categories
import partners
import plan_names
import investments
import arrears
import deadlines
import kept
import depreciation
import leases
import letters
import made as made_file
import price_index
import property_worth
import property_years
import realestate
import service_charges
import accounting
import valuation
import categorize
from report import _main_branches, ASSET_ROLES, COST_WORDS, FORMS, INCOME_NAMES, PARTNERSHIPS, POS, PROPERTY_CONTEXT, PURPOSES, ROLES, account_roles, area_form, build_dataset, equity_ratio, holding_key, mixed_categories, my_choices, my_positions, property_branch, property_part, purchase_kind, reader, ruling, shareholder_ids, transfer_check
import rules
from rules import Proposal, parse_start, plan_all
from storage import Store, plain_copy
from tax import REGISTERS, build_tax
import i18n
import vat
from i18n import tr, trn

log = logging.getLogger("kontor.core")
RUN_LOCK = threading.Lock()
REPORT_LOCK = threading.Lock()          # building the report (dataset.json): one at a time, beside a run
ENTRY_LOCK = threading.RLock()          # balances and planning values: read, changed and saved in one go (the pages, the assistant's entries;
                                        # a new report takes it within REPORT_LOCK: whoever holds it never waits for a report)
HERE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))      # the program folder (this file: src/<area>/)

DEFAULT_CONFIG: Dict[str, Any] = {
    "dry_run": True,
    "schedule": {"interval_minutes": 30, "automatic": True, "full_read_days": 30},
    "loans": [], "companies": [], "account_mirrors": [], "counter_bookings": [],
    "assign_without": None,        # areas whose transactions you do not categorise (their ids): left out under Kategorisieren;
                                   # None: not chosen yet -- all but the private areas (assign_skipped)
    "assign_from": None,           # Kategorisieren lists and counts transactions booked from this day (ISO); "": no start;
                                   # None: not chosen yet -- the running year, to as well (assign_period)
    "assign_to": "",               # ... up to this day (ISO); "": no end
    "areas": [],
    "real_estate": [],
    "investments": [],             # your investments other than properties (investments.py): {"id", "name", "kind", "area",
                                   # "accounts": [ref] (what it is worth, together), "loans": [ref], "categories": [path], "notes"}
    "investments_hidden": [],      # participations not listed as an investment of their own (refs)
    "balance": {"months_back": 0, "roles": {}, "history_source": {},
               "inactive_months": 12, "hidden_accounts": [], "always_show": [], "view": "positions",
               "merged": []},        # accounts shown as one in the balance sheet: {"id", "name" (yours, else ""), "accounts": [ref]}
    "cashflow": {"positions": {}, "category_to_account": {},
                     "recipient_to_account": {},      # per area: recipient (IBAN, else name) -> the account saving goes into | "external"
                     "transfer_categories": ["Umbuchung"], "transfer_pairing": True, "pairing_manual_accounts": True},
    "tax": {"rental_category": "Vermietung", "property_loans": {}, "depreciation": {}, "positions": {}, "entities": []},
    "receipts": {"folder": "~/Documents/Kontor-Belege", "subfolder": "{year}", "folder_confirmed": False},
    "fetch": {"online": [], "offline": []},      # eigene Festlegung: Konto wird von MoneyMoney abgerufen / nicht (sonst erkannt)
    "not_book": [],      # bookings of the rules you chose not to book: {"key": account|mark, "date", "amount", "account", "kind", "text", "rule", "since"}
    "updates": {"repo": "stecrz/Kontor", "check_mode": "daily"},   # check_mode: daily | weekly | off
    "reminders": {"vat": True, "fixed_rate": True, "cash": True, "payments": True, "rent_invoice": True, "safety": True},   # what Kontor points out by itself under "Offen" (reminders.py)
    "deadlines": {"own": [], "done": {}},     # Fristen & Termine (deadlines.py): your own dates; the ticks (key -> its day); the calendar file's mark. Changed only there
    "assistant": {},     # the assistant (assistant.py: its switch, model, rights): changed only under Einstellungen -> Assistent, at the Mac
    "ui": {"lock_minutes": 15, "touchid": True, "port": 8765, "bind": "127.0.0.1", "tls_cert": "", "tls_key": "", "webapp": False},
}

# Felder mit Kontoreferenzen in Listen (fuer Pakete und Pruefung)
REF_FIELDS = [
    ("loans", "loan_account"), ("loans", "source_accounts"), ("companies", "participation"),
    ("counter_bookings", "accounts"), ("counter_bookings", "account"), ("counter_bookings", "target"),          # ("account": a rule from before several)
    ("investments", "accounts"), ("investments", "loans"), ("real_estate", "accounts"), ("real_estate", "loans"),
]


MERGED_ID = re.compile(r"[A-Za-z0-9_-]{1,40}")    # a combination of accounts (balance.merged): its id
MONTHS_MAX = 1200                               # months a setting may name (balance.months_back, inactive_months)


def valid_share(v: Any) -> Optional[float]:
    """Your part of an area as a fraction: above nothing, at most all of it -- else none (check_config names a wrong one, nothing
    is counted or booked with it)."""
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) and 0 < v <= 1 else None


def _same_kind(v: Any, default: Any) -> bool:
    """Is v of the kind of a setting's default: a table, a list, yes/no, a finite number, a text (None: anything)?"""
    if default is None:
        return True
    if isinstance(default, bool):
        return isinstance(v, bool)
    if isinstance(default, (int, float)):
        return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)
    return isinstance(v, type(default))


def shape(cfg: dict) -> dict:
    """Settings as a page sent them, every value of the wrong kind dropped (its default applies) -- what Kontor would read
    from them anyway, so that nothing after it has to expect anything else."""
    out = _shape(copy.deepcopy(cfg)) if isinstance(cfg, dict) else {}
    for im in out.get("real_estate") or []:             # a calculation that is no table: none (an imported package names each it leaves out)
        if isinstance(im.get("calcs"), list):
            im["calcs"] = [c for c in im["calcs"] if isinstance(c, dict)]
    return out


def _shape(cfg: dict) -> dict:
    """A configuration edited by hand or imported may hold the wrong kind of value somewhere (a text where a list belongs, a
    number where an account reference belongs). Such parts are dropped here, once, so nothing after it has to expect them --
    a rule that is incomplete after that is named by check_config and simply does not book."""
    def text(v) -> str:
        return v if isinstance(v, str) else ""

    def texts(v) -> List[str]:
        return [x for x in v if isinstance(x, str)] if isinstance(v, list) else ([v] if isinstance(v, str) and v else [])

    def number(v, default=None):
        return v if isinstance(v, (int, float)) and not isinstance(v, bool) and v == v else default

    def day(v) -> str:
        try:
            return date.fromisoformat(v).isoformat() if isinstance(v, str) else ""
        except ValueError:
            return ""

    def dicts(v) -> List[dict]:
        return [x for x in v if isinstance(x, dict)] if isinstance(v, list) else []
    for k, v in DEFAULT_CONFIG.items():
        if k in cfg and isinstance(v, dict) and not isinstance(cfg[k], dict):
            cfg.pop(k)
        elif k in cfg and isinstance(v, list) and k not in ("assign_without", "investments_hidden"):       # lists of entries (assign_without: of area ids, below)
            cfg[k] = dicts(cfg[k])
        elif k in cfg and isinstance(v, bool) and not isinstance(cfg[k], bool):
            cfg.pop(k)
    for k, v in DEFAULT_CONFIG.items():                 # each setting of a section of the kind its default is -- else the default applies
        part = cfg.get(k)
        if isinstance(v, dict) and isinstance(part, dict):
            for f, dv in v.items():
                if f in part and part[f] is not None and not _same_kind(part[f], dv):
                    part.pop(f)
    kf = cfg.get("cashflow")
    if isinstance(kf, dict):
        for f in ("category_to_account", "positions", "names"):     # a category's account / position / former name: a text each
            if isinstance(kf.get(f), dict):
                kf[f] = {str(c): x for c, x in kf[f].items() if isinstance(x, str)}
    for im in cfg.get("real_estate") or []:
        for f, kind in (("calcs", list), ("documents", list), ("loan_accounts", dict)):
            if f in im and not isinstance(im[f], kind):
                im.pop(f)
        for f in ("property_account", "area", "category", "name", "notes", "address"):     # an account, an area, a name: a text
            if f in im and not isinstance(im[f], str):
                im.pop(f)
        if isinstance(im.get("address"), str):            # (the property's address on an invoice: as long as its field holds)
            im["address"] = im["address"][:300]
        if isinstance(im.get("loan_accounts"), dict):
            im["loan_accounts"] = {str(k): v for k, v in im["loan_accounts"].items() if isinstance(v, str)}
        for f in ("accounts", "loans", "categories"):   # more of what belongs to it: texts each
            if f in im:
                im[f] = [x for x in texts(im[f]) if x.strip()]
        if "worth_factor" in im and property_worth.factor_of(im["worth_factor"]) is None:      # (its worth by its rent: a multiple, the year left as it is)
            im.pop("worth_factor")
        if "worth_skipped" in im and (not isinstance(im["worth_skipped"], int) or isinstance(im["worth_skipped"], bool)):
            im.pop("worth_skipped")
    ids = set()
    for iv in cfg.get("investments") or []:            # an investment of yours: its texts, its lists of texts, its documents
        for f in ("id", "name", "kind", "area", "notes"):
            if f in iv and not isinstance(iv[f], str):
                iv.pop(f)
        if "documents" in iv and not isinstance(iv["documents"], list):
            iv.pop("documents")
        for f in ("accounts", "loans", "categories"):
            if f in iv:
                iv[f] = [x for x in texts(iv[f]) if x.strip()]
        if not iv.get("id") or iv["id"] in ids:         # none or one twice (by hand, a package): one of its own -- else it could not be changed
            iv["id"] = "iv%d" % (max([int(m.group(1)) for m in (re.fullmatch(r"iv(\d+)", str(x.get("id") or "")) for x in cfg["investments"]) if m] + [0]) + 1)
        ids.add(iv["id"])
    if "investments_hidden" in cfg:
        cfg["investments_hidden"] = [x for x in texts(cfg["investments_hidden"]) if x.strip()]
    ui = cfg.get("ui")
    if isinstance(ui, dict):                    # a number that is none (or out of range): the default applies -- the service must start
        for f, lo, hi in (("lock_minutes", 1, 100000), ("port", 1024, 65535)):
            v = ui.get(f)
            if f in ui and not (isinstance(v, int) and not isinstance(v, bool) and lo <= v <= hi):
                ui.pop(f)
    sch = cfg.get("schedule")
    if isinstance(sch, dict):                   # the same for the sync: a text here would stop the timer for good and reach the pages as it is
        for f, lo, hi in (("interval_minutes", 1, 100000), ("full_read_days", 1, 3650)):
            v = sch.get(f)
            if f in sch and not (isinstance(v, int) and not isinstance(v, bool) and lo <= v <= hi):
                sch.pop(f)
        if "automatic" in sch and not isinstance(sch["automatic"], bool):
            sch.pop("automatic")
    for sec, fields in (("ui", ("bind", "tls_cert", "tls_key")), ("receipts", ("folder", "subfolder")), ("updates", ("repo", "check_mode"))):
        part = cfg.get(sec)                     # an address, a path or a name that is no text: the default applies
        if isinstance(part, dict):
            for f in fields:
                if f in part and not isinstance(part[f], str):
                    part.pop(f)
    kf = cfg.get("cashflow")
    if isinstance(kf, dict) and "positions_confirmed" in kf and not isinstance(kf["positions_confirmed"], bool):
        kf.pop("positions_confirmed")           # (the setup's step "Cashflow-Positionen": open again, never an error)
    if isinstance(kf, dict) and "recipient_to_account" in kf:
        e = kf["recipient_to_account"]
        kf["recipient_to_account"] = {str(a): {str(k): v for k, v in m.items() if isinstance(v, str) and v}
                                     for a, m in (e.items() if isinstance(e, dict) else []) if isinstance(m, dict)}
    if isinstance(kf, dict) and "transfer_categories" in kf:     # names of categories: a text each (a table there stopped Kategorisieren)
        kf["transfer_categories"] = texts(kf["transfer_categories"])
    for b in cfg.get("areas") or []:
        for f in ("id", "name", "kind"):
            if f in b and not isinstance(b[f], str):
                b[f] = str(b[f]) if isinstance(b[f], (int, float)) and not isinstance(b[f], bool) else ""
            if f in b and not b[f] and f != "kind":
                b.pop(f)
        b["accounts"] = texts(b.get("accounts"))
        if "share" in b:
            b["share"] = number(b["share"])
        # its legal form as you set it (Bereiche -> Rechtsform) decides private or company -- never its name
        if "form" in b and b["form"] not in FORMS:
            b.pop("form")
        if b.get("form"):
            b["kind"] = "private" if b["form"] == "private" else "company"
        if "letterhead" in b:                   # its details for the letters Kontor writes for it (letters.py): lines of text
            b["letterhead"] = letters.company(b["letterhead"])
        people = lambda lst: [dict({"name": text(g.get("name"))[:200], "share_percent": number(g.get("share_percent")),
                                    "tax_rate_percent": number(g.get("tax_rate_percent"))}, **({"me": True} if g.get("me") is True else {}))
                              for g in dicts(lst)][:100]
        if "partners_before" in b:              # ... and those before a change, each list with the last day it held (partners.py)
            b["partners_before"] = sorted(({"until": x["until"] if partners.day(x.get("until")) else "", "partners": people(x.get("partners"))}
                                           for x in dicts(b["partners_before"])), key=lambda x: x["until"], reverse=True)[:partners.BEFORE_MAX]
        if "partners" in b:                     # a partnership's partners (the property calculations take them from here)
            b["partners"] = people(b["partners"])
            me = [g for g in b["partners"] if g.get("me")]
            if len(me) == 1 and b.get("form") in PARTNERSHIPS and me[0]["share_percent"] is not None:
                b["share"] = round(me[0]["share_percent"] / 100.0, 6)        # your share: the row that is you, kept in one place
    for d in cfg.get("loans") or []:
        d["loan_account"] = text(d.get("loan_account"))
        d["source_accounts"] = texts(d.get("source_accounts"))
        e = d["detection"] = d["detection"] if isinstance(d.get("detection"), dict) else {}
        for f in ("counter_iban", "text_contains", "exclude_text"):
            if f in e and not isinstance(e[f], str):
                e[f] = texts(e[f])
        d["from_date"] = day(d.get("from_date"))
        if not d["from_date"] or not d["loan_account"]:
            d["active"] = False                      # cannot run: shown as switched off until it is complete
        if "name" in d and not isinstance(d["name"], str):
            d.pop("name")
        if "booking" in d and not isinstance(d["booking"], dict):
            d.pop("booking")
        for f in [f for f, v in (d.get("booking") or {}).items() if v is not None and not isinstance(v, str)]:
            d["booking"].pop(f)
        if "kind" in d and not isinstance(d["kind"], str):
            d.pop("kind")
        z = d.get("interest")
        if z is not None and not isinstance(z, dict):
            d.pop("interest")
        elif z:
            z["rate_list"] = [{"from_date": day(r.get("from_date")), "percent": number(r.get("percent"))} for r in dicts(z.get("rate_list")) if number(r.get("percent")) is not None]
            z["base_override"] = {str(k): number(v) for k, v in z["base_override"].items() if number(v) is not None} if isinstance(z.get("base_override"), dict) else {}
            for f in ("model", "booking_day"):
                if f in z and not isinstance(z[f], str):
                    z.pop(f)
    for g in cfg.get("companies") or []:
        g["area"] = str(g["area"]) if isinstance(g.get("area"), (str, int)) and not isinstance(g.get("area"), bool) else ""
        for k in rules.RUN_ONLY:                     # ("Heute buchen": only in the run that button starts, never kept)
            g.pop(k, None)
        for f in ("participation", "retroactive_from", "cycle", "counterparty", "category", "category_id"):
            if f in g:
                g[f] = text(g[f])
        if "threshold" in g:
            g["threshold"] = number(g["threshold"], 0.01)
        if "valuation" in g:                         # how the company is valued (the standard, nothing entered: no entry)
            g["valuation"] = valuation.clean(g["valuation"])
            if not g["valuation"]:
                g.pop("valuation")
    if "assign_from" in cfg:
        cfg["assign_from"] = day(cfg["assign_from"]) if isinstance(cfg["assign_from"], str) else None
    if "assign_to" in cfg:
        cfg["assign_to"] = day(cfg["assign_to"])
    if cfg.get("assign_without") is not None:
        cfg["assign_without"] = [str(x) for x in cfg["assign_without"] if isinstance(x, (str, int)) and not isinstance(x, bool)] if isinstance(cfg["assign_without"], list) else []
    if "account_mirrors" in cfg:
        cfg["account_mirrors"] = [dict({"a": text(m.get("a")), "b": text(m.get("b")), "from_date": text(m.get("from_date"))},
                                     **{f: text(m[f]) for f in ("category", "category_id") if text(m.get(f))}, **({"review": True} if m.get("review") is True else {}))
                                  for m in dicts(cfg["account_mirrors"])]
    if "counter_bookings" in cfg:                       # IBANs as Kontor compares them (no spaces, capitals); one way of the three;
        cfg["counter_bookings"] = [dict({"accounts": rules.counter_accounts(c), "target": text(c.get("target")),          # its accounts a list (one "account": before several)
                                         "ibans": [rules.norm_iban(x) for x in texts(c.get("ibans")) if rules.norm_iban(x)],
                                         "direction": c["direction"] if c.get("direction") in rules.COUNTER_DIRECTIONS else "both",
                                         "from_date": text(c.get("from_date"))},
                                        **({"name": text(c["name"]).strip()} if text(c.get("name")).strip() else {}),
                                        **{f: text(c[f]) for f in ("category", "category_id") if text(c.get(f))}, **({"review": True} if c.get("review") is True else {}))
                                   for c in dicts(cfg["counter_bookings"])]
    for sec in ("loans", "companies"):                  # a rule from the assistant not confirmed yet (rules._review): only ever True
        for r in cfg.get(sec) or []:
            if r.get("review") is not True:
                r.pop("review", None)
    bil = cfg.get("balance")
    if isinstance(bil, dict):
        for f in ("roles", "history_source", "accounts_mapping"):
            if f in bil:
                bil[f] = {k: v for k, v in bil[f].items() if isinstance(k, str) and isinstance(v, dict if f == "accounts_mapping" else str)} if isinstance(bil[f], dict) else {}
        if "roles" in bil:                      # only positions there are ("_...": a note of yours, read nowhere): any other text would reach the page
            bil["roles"] = {k: v for k, v in bil["roles"].items() if v in ROLES or k.startswith("_")}
        for f in ("hidden_accounts", "always_show"):
            if f in bil:
                bil[f] = texts(bil[f])
        if "merged" in bil:             # an id of letters, digits, - and _; an account in one combination only (the first)
            groups, ids, taken = [], set(), set()
            for g in dicts(bil["merged"]):
                gid, accs, heads = text(g.get("id")).strip(), [], set()
                if not MERGED_ID.fullmatch(gid) or gid in ids:      # (a line left out takes no account)
                    continue
                for r in texts(g.get("accounts")):
                    head = r.split("|")[0].strip()
                    if head and head not in taken and head not in heads:
                        heads.add(head)
                        accs.append(r)
                if accs:
                    taken |= heads
                    ids.add(gid)
                    groups.append({"id": gid, "name": " ".join(text(g.get("name")).split())[:80], "accounts": accs})
            bil["merged"] = groups
        for f in ("months_back", "inactive_months"):         # months: none, or up to a hundred years (more would only make Kontor count)
            if f in bil and not (number(bil[f]) is not None and 0 <= bil[f] <= MONTHS_MAX):
                bil.pop(f)
    # what is kept per category, account or property (name -> text): a text or a list in its place, or an entry that is no text,
    # is dropped -- reading a package went on through them and failed ("'str' object has no attribute 'items'")
    for sec, fields in (("cashflow", ("positions", "category_to_account", "names")), ("tax", ("property_loans", "positions"))):
        part = cfg.get(sec)
        for f in fields if isinstance(part, dict) else ():
            if f in part:
                part[f] = {str(k): v for k, v in part[f].items() if isinstance(v, str)} if isinstance(part[f], dict) else {}
    st = cfg.get("tax")
    if isinstance(st, dict):
        if "depreciation" in st and not isinstance(st["depreciation"], dict):
            st.pop("depreciation")
        # the turn of the year: your year for one payment (its id -> a year), your rules for a series of payments
        if "year_of" in st:
            st["year_of"] = {str(k)[:40]: v for k, v in st["year_of"].items() if isinstance(v, int) and not isinstance(v, bool)
                             and 1900 <= v <= 2200} if isinstance(st["year_of"], dict) else {}
        if "year_rules" in st:
            st["year_rules"] = [{"series": r["series"][:600], "side": r["side"], "move": r["move"]} for r in st["year_rules"]
                                if isinstance(r, dict) and isinstance(r.get("series"), str) and r.get("side") in ("dec", "jan")
                                and isinstance(r.get("move"), bool)] if isinstance(st["year_rules"], list) else []
        # an early repayment charge: whether the property stays let (interest) or was sold (tax.PENALTY_CHOICES)
        if "penalty_of" in st:
            st["penalty_of"] = {str(k)[:40]: v for k, v in st["penalty_of"].items() if v in ("let", "sold")} if isinstance(st["penalty_of"], dict) else {}
        if "entities" in st:
            st["entities"] = [e for e in st["entities"] if isinstance(e, (str, dict))] if isinstance(st["entities"], list) else []
        _clean_vat(st)
        _clean_rental(st)
        if "returns" in st:
            st["returns"] = deadlines.clean_returns(st["returns"])
        _clean_distribution(st)
    if "deadlines" in cfg:
        cfg["deadlines"] = deadlines.clean(cfg["deadlines"])
    for im in cfg.get("real_estate") or []:
        if "loan_accounts" in im:
            im["loan_accounts"] = {str(k): v for k, v in im["loan_accounts"].items() if isinstance(v, str)} if isinstance(im["loan_accounts"], dict) else {}
    ab = cfg.get("fetch")
    if isinstance(ab, dict):
        for f in ("online", "offline"):
            if f in ab:
                ab[f] = texts(ab[f])
    if "not_book" in cfg:
        keep, have = [], set()
        for x in cfg["not_book"]:
            acc, _, tag = text(x.get("key")).partition("|")
            if acc and rules.TAG_RE.fullmatch(tag) and x["key"] not in have:
                have.add(x["key"])
                keep.append({k: v for k, v in x.items() if isinstance(v, (int, float) if k == "amount" else str) and not isinstance(v, bool)})
        # (the newest of each -- never what you turned down pushed out by what you deleted in MoneyMoney, which may be many at once)
        mine = [x for x in keep if x.get("how") != made_file.HOW]
        there = [x for x in keep if x.get("how") == made_file.HOW]
        drop = {x["key"] for x in mine[:-1000] + there[:-5000]}
        cfg["not_book"] = [x for x in keep if x["key"] not in drop]
    return cfg


def merged_config(cfg: Optional[dict]) -> dict:
    out: Dict[str, Any] = {}
    cfg = _shape(copy.deepcopy(cfg)) if isinstance(cfg, dict) else {}
    for k, v in DEFAULT_CONFIG.items():
        if isinstance(v, dict):
            out[k] = copy.deepcopy(v)
            out[k].update(cfg.get(k) or {})
        else:
            out[k] = cfg.get(k, v)
    for k, v in cfg.items():
        if k not in out:
            out[k] = v
    out["ui"].pop("lock_awake", None)                    # (gone: no idle lock held off while the assistant works -- it goes on locked)
    for i, b in enumerate(out["areas"]):
        b.setdefault("id", "b%d" % (i + 1))
        b.setdefault("name", "Bereich %d" % (i + 1))
        b.setdefault("accounts", [])
        b.setdefault("kind", "")
        b.setdefault("active", True)
    if out["areas"] and not any(b.get("main_area") for b in out["areas"]):
        out["areas"][0]["main_area"] = True
    for im in out.get("real_estate") or []:
        im.setdefault("calcs", [])
        im.setdefault("documents", [])
        im.setdefault("loan_accounts", {})
    return out


def assign_skipped(config: dict, bereiche: List[dict]) -> Set[str]:
    """The areas left out under Kategorisieren: your choice; before you chose, all but the private ones (the main area if none
    is private) -- a company with countless bookings stays out until you tick it."""
    v = config.get("assign_without")
    if isinstance(v, list):
        return {str(x) for x in v}
    keep = {str(b["id"]) for b in bereiche if b.get("kind") == "private"} or {str(b["id"]) for b in bereiche if b.get("main_area")}
    return {str(b["id"]) for b in bereiche if str(b["id"]) not in keep}


def assign_period(config: dict, today: Optional[date] = None) -> Tuple[Optional[date], Optional[date]]:
    """Your period under Kategorisieren (from, to; both days included, None: open): only transactions booked in it are listed
    and counted there (the list, its count in the sidebar, the overview) -- the cash flow estimates the others as before.
    Not chosen yet: the running year, 1 January to 31 December (moves on with the year). A value that is no day: open."""
    def day(v) -> Optional[date]:
        try:
            return date.fromisoformat(v) if isinstance(v, str) and v else None
        except ValueError:
            return None
    if config.get("assign_from") is None:
        y = (today or date.today()).year
        return date(y, 1, 1), date(y, 12, 31)
    return day(config.get("assign_from")), day(config.get("assign_to"))


def version_on_disk() -> str:
    """Version laut Datei VERSION im Programmordner (aendert sich bei git pull / Update)."""
    try:
        with open(os.path.join(HERE, "VERSION"), encoding="utf-8") as f:
            return f.read().strip()
    except OSError:
        return "0"


LOADED_VERSION = version_on_disk()      # Version des Codes, der in diesem Prozess tatsaechlich laeuft


def version() -> str:
    """Version des laufenden Codes (nicht der Datei -- die kann nach einem Update schon neuer sein)."""
    return LOADED_VERSION


# ---------------------------------------------------------------------------
# Daten holen
# ---------------------------------------------------------------------------

def earliest_needed(config: dict, today: date) -> date:
    back = int((config.get("balance", {}) or {}).get("months_back", 0) or 0)
    if back <= 0:
        return date(2000, 1, 1)
    y, m = add_months(today, -(back + 1))
    start = date(y, m, 1)
    for l in config.get("loans", []) or []:
        try:
            ab = date.fromisoformat(l["from_date"])
            start = min(start, date(ab.year - 1, 1, 1))
        except Exception:
            pass
    for ab in [(g or {}).get("retroactive_from") for g in config.get("companies", []) or []] + [m["from_date"] for m in rules.mirrors(config)] \
            + [c["from_date"] for c in rules.counters(config)]:
        rs = parse_start(ab)
        if rs == "all":
            start = min(start, date(2000, 1, 1))
        elif rs:
            start = min(start, date(rs.year - 1, 1, 1))
    if valuation.chosen(config):          # when an account began says whether its twelve months are complete, and what a market value replaced: only the whole history does
        start = min(start, date(2000, 1, 1))
    return start


INCREMENT_DAYS = 30          # quick read: only the last 30 days of transactions, older ones come from the last full read
RECHECK_HOURS = 12           # a balance the quick read cannot explain triggers a full read at most this often


def recategorized(base: Ledger, fresh: List[Tx]) -> int:
    """Transactions of the quick read that changed from one category to another in MoneyMoney (not: got their first one). You
    are rearranging categories there -- older transactions may have moved as well, so everything is read."""
    def cat(path: Optional[str]) -> str:
        p = norm_cat(path or "")
        return "" if p in categorize.STANDARD else p            # MoneyMoney's default category counts as none
    old = {t.id: cat(t.mm_category_path if t.mm_category_path is not None else t.category_path) for t in base.txs if t.id > 0}
    n = 0
    for t in fresh:
        was = old.get(t.id)
        if was and was != cat(t.category_path):
            n += 1
    return n


def category_tree(categories: Optional[List[dict]]) -> set:
    """MoneyMoney's categories as a set of (id, path): differs when one was added, deleted, renamed or moved."""
    return {(str(c.get("uuid") or ""), norm_cat(str(c.get("path") or c.get("name") or ""))) for c in categories or []}


def category_moves(old: Optional[List[dict]], new: Optional[List[dict]]) -> Dict[str, str]:
    """Categories renamed or moved in MoneyMoney, by their id: old canonical path -> where it is now (nothing without ids)."""
    was = {str(c.get("uuid")): norm_cat(str(c.get("path") or c.get("name") or "")) for c in old or [] if c.get("uuid")}
    now = {str(c.get("uuid")): norm_cat(str(c.get("path") or c.get("name") or "")) for c in new or [] if c.get("uuid")}
    twice = {p for p, n in Counter(was.values()).items() if n > 1}   # two had one path (read before Kontor kept " / " in a name
    return {p: now[u] for u, p in was.items() if u in now and now[u] != p and p and p not in twice}      # one): neither is guessed


def _category_ids(categories: Optional[List[dict]]) -> Dict[str, str]:
    """MoneyMoney's categories by their id: where each is (canonical path)."""
    return {str(c["uuid"]): norm_cat(str(c.get("path") or c.get("name") or "")) for c in categories or [] if c.get("uuid")}


def categories_new(categories: Optional[List[dict]], seen: Any) -> List[dict]:
    """MoneyMoney's categories you have not looked at under Cashflow-Positionen yet, in its order: [{id, path}]. seen: the ids of
    those there when you last took the positions over (state.json: categories_seen; None: never kept -- nothing is called new).
    By id alone: one renamed or moved is the one you know. A folder takes no transactions (none of its own to place: what is new
    in it is named), nor does MoneyMoney's default category."""
    if not isinstance(seen, list):
        return []
    known = {str(x) for x in seen}
    out = [{"id": str(c["uuid"]), "path": norm_cat(str(c.get("path") or c.get("name") or ""))} for c in categories or []
           if c.get("uuid") and str(c["uuid"]) not in known and not c.get("group") and not c.get("default")]
    return [c for c in out if c["path"] and c["path"] not in categorize.STANDARD]


def categories_seen(seen: Any, old: Optional[List[dict]], new: Optional[List[dict]]) -> List[str]:
    """The ids that count as looked at once MoneyMoney's categories (old) are others (new): those before -- where they were never
    kept (positions taken over before Kontor kept them), all that were there --, and one made again at the very place of one you
    knew that is gone (deleted and made anew, another database: what you set there holds for it, follow_categories)."""
    was, now = _category_ids(old), _category_ids(new)
    known = [str(x) for x in seen] if isinstance(seen, list) else sorted(was or now)
    gone = {was[u] for u in known if u in was and u not in now}
    return known + sorted(u for u in set(now) - set(was) - set(known) if now[u] in gone)


def follow_plan(plan: dict, moves: Dict[str, str]) -> bool:
    """Your planning per category (a position's categories, plan.json) follows a category renamed or moved in MoneyMoney (moves:
    core.category_moves), as the cash flow's positions do (_follow_keys) -- and so do the rows called after one (saving: its path,
    "<path> → <where it goes>"). True when something changed. (Accounts, areas, properties: plan_names.)"""
    changed = False

    def row_moves(rows: dict) -> Dict[str, str]:
        out = {}
        for key in rows:
            section, _, name = str(key).partition("/")
            cat, arrow, rest = name.partition(" → ")
            if section == "investing" and cat in moves:
                out[key] = "%s/%s%s%s" % (section, moves[cat], arrow, rest)
        return out
    areas = plan.get("areas") if isinstance(plan, dict) else None
    for area in areas.values() if isinstance(areas, dict) else ():
        rows = area.get("rows") if isinstance(area, dict) else None
        if isinstance(rows, dict):
            at = row_moves(rows)
            if at:
                there = {at[k]: v for k, v in rows.items() if k in at}
                now = {at.get(k, k): there.get(at.get(k, k), v) for k, v in rows.items()}
                rows.clear()
                rows.update(now)
                changed = True
        for row in rows.values() if isinstance(rows, dict) else ():
            cats = row.get("categories") if isinstance(row, dict) else None
            if isinstance(cats, dict):
                now = _follow_keys(cats, moves)
                if now is not None:
                    cats.clear()
                    cats.update(now)
                    changed = True
    return changed


KEPT_TAX = ("year_of", "year_rules", "penalty_of", "vat_filed", "vat_of", "vat_lost", "vat_forms", "hoa")      # tax settings of your own payments: never in a package, kept on import
KEPT_TAX += ("partner_of", "distribution", "profit", "trade")      # ... and yours of what an area can pay out (distributions.py)
_LOST_MONTH = "(?:19|20|21)[0-9]{2}-(?:0[1-9]|1[0-2])"
_VAT_PERIOD = re.compile(r"[0-9]{4}-(?:0[1-9]|1[0-2]|Q[1-4])")


def _clean_rental(st: dict) -> None:
    """The settings of the form for letting (rental_form.py) as Kontor reads them: per category the line you chose; per area, object
    and year what the owners' association's annual statement says (tax.hoa_of) -- anything else is dropped."""
    from rental_form import CHOICES
    from tax import HOA_FIELDS
    if "rental_rows" in st:
        ok = set(CHOICES["in"]) | set(CHOICES["out"])
        st["rental_rows"] = {norm_cat(str(k))[:600]: v for k, v in st["rental_rows"].items() if isinstance(v, str) and v in ok and norm_cat(str(k))} \
            if isinstance(st["rental_rows"], dict) else {}
    if "hoa" in st:
        num = lambda x: isinstance(x, (int, float)) and not isinstance(x, bool) and 0 < x <= 1e9     # (NaN: neither)
        out: Dict[str, dict] = {}
        for area, objects in (st["hoa"].items() if isinstance(st["hoa"], dict) else ()):
            for name, per in objects.items() if isinstance(objects, dict) else ():
                got = {}
                for y, v in per.items() if isinstance(per, dict) else ():
                    mine = {k: round(float(v[k]), 2) for k in HOA_FIELDS if num(v.get(k))} if isinstance(v, dict) else {}
                    if mine and re.fullmatch(r"(19|20|21)[0-9]{2}", str(y)):
                        got[str(y)] = mine
                if got:
                    out.setdefault(str(area)[:80], {})[str(name)[:200]] = got
        st["hoa"] = out


def _clean_distribution(st: dict) -> None:
    """The settings of the proposed distributions (distributions.py): per area the months and the reserve kept back,
    a corporation's profit and a business's profit and trade tax per year, per payment the partner you chose -- anything else is dropped."""
    import distributions
    if "distribution" in st:
        st["distribution"] = distributions.clean(st["distribution"])
    if "profit" in st:
        st["profit"] = distributions.clean_profit(st["profit"])
    if "trade" in st:
        st["trade"] = distributions.clean_trade(st["trade"])
    if "partner_of" in st:
        st["partner_of"] = {str(k): v[:200] for k, v in st["partner_of"].items() if re.fullmatch(r"[0-9]{1,20}", str(k)) and isinstance(v, str) and v.strip()} \
            if isinstance(st["partner_of"], dict) else {}


def _clean_vat(st: dict) -> None:
    """The VAT return's settings (vat.py) as Kontor reads them: per area its mode, basis (from a month on: since) and extension; per
    category its side and rate; per payment its own (vat_of); per lease the claims you gave up as uncollectible (vat_lost: the
    property's and the lease's id -> the month of the rent, or "s" and the first month of a statement's period -> the month it was
    given up in); per area and period the figures you marked filed (the numbers always shown needed, the others where given); per year
    the lines of a form you read in yourself (vat_forms) --
    anything else is dropped."""
    from vat import CHOICES, KZ, KZ_SHOWN, MARKS, own_forms, settings as vat_settings
    if "vat_forms" in st:
        st["vat_forms"] = {str(y): lines for y, lines in own_forms(st["vat_forms"]).items()}
    if "vat" in st:
        read = {str(k)[:80]: vat_settings({"tax": {"vat": {str(k): v}}}, str(k)) for k, v in st["vat"].items()} if isinstance(st["vat"], dict) else {}
        st["vat"] = {k: v for k, v in read.items() if v is not None}
    if "vat_lost" in st:
        lost = {}
        for lease, per in (st["vat_lost"].items() if isinstance(st["vat_lost"], dict) else ()):
            got = {str(k): v for k, v in per.items() if re.fullmatch("s?" + _LOST_MONTH, str(k)) and re.fullmatch(_LOST_MONTH, str(v))} \
                if isinstance(per, dict) else {}
            if got:
                lost[str(lease)[:120]] = got
        st["vat_lost"] = lost
    if "vat_rates" in st:
        st["vat_rates"] = {str(k)[:600]: v for k, v in st["vat_rates"].items() if v in CHOICES} if isinstance(st["vat_rates"], dict) else {}
    if "vat_of" in st:
        st["vat_of"] = {str(k): v for k, v in st["vat_of"].items() if re.fullmatch(r"[0-9]{1,20}", str(k)) and v in MARKS} \
            if isinstance(st["vat_of"], dict) else {}
    if "vat_filed" in st:
        def figures(f):
            kz = f.get("kz") if isinstance(f, dict) else None
            num = lambda n: isinstance(kz.get(n), (int, float)) and not isinstance(kz.get(n), bool) and abs(kz[n]) < 1e12
            ok = isinstance(kz, dict) and all(num(n) for n in KZ_SHOWN)
            at = str(f.get("at") or "")[:10] if ok else ""
            return {"at": at if re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", at) else "", "kz": {n: kz[n] for n in KZ if num(n)}} if ok else None
        out = {}
        for area, per in (st["vat_filed"].items() if isinstance(st["vat_filed"], dict) else ()):
            got = {str(k): figures(f) for k, f in per.items() if _VAT_PERIOD.fullmatch(str(k)) and figures(f)} if isinstance(per, dict) else {}
            if got:
                out[str(area)[:80]] = got
        st["vat_filed"] = out


def _follow_keys(d: dict, moves: Dict[str, str]) -> Optional[dict]:
    """A dict keyed by category paths with the moved ones under their new path (moves: old canonical path -> new), each at its
    place -- as the cash flow's positions: what moved there wins over what stood under that path before (two names swapped:
    each goes with its category). None: none moved. Keys starting with "_" are notes, never paths."""
    key = lambda k: "" if str(k).startswith("_") else norm_cat(str(k))
    follow = {moves[key(k)]: v for k, v in d.items() if key(k) in moves}
    if not follow:
        return None
    out = {}
    for k, v in d.items():
        if key(k) in moves:
            out[moves[key(k)]] = follow[moves[key(k)]]
        elif key(k) not in follow:
            out[k] = v
    return out


def _objects_renamed(cfg: dict, moved: Dict[str, str]) -> Dict[str, str]:
    """The objects of the tax whose name changed with a category (moved: old canonical path -> new): a property's branch by its last
    level, else the level below the rental category -- old name -> new. A name another property still has stays with that one."""
    top = str((cfg.get("tax") or {}).get("rental_category") or "Vermietung").lower()
    branches = [norm_cat(str(im["category"])) for im in cfg.get("real_estate") or [] if isinstance(im, dict) and im.get("category")]
    out: Dict[str, str] = {}
    for p, q in moved.items():
        a, b = p.split(" / "), q.split(" / ")
        if (p in branches or (len(a) == len(b) == 2 and a[0].lower() == b[0].lower() == top)) and a[-1] != b[-1]:
            out[a[-1]] = b[-1]
    keep = {b.split(" / ")[-1] for b in branches if b not in moved}
    return {a: b for a, b in out.items() if a not in keep}


def booked_sides(ledger: Optional[Ledger], config: dict) -> Dict[str, Tuple[bool, bool, str]]:
    """Each category's side where it is booked most: (its money mostly comes in, in a company's area, the area's legal form) -- what
    the reading of its name depends on beside the name (follow_categories)."""
    if ledger is None:
        return {}
    from report import category_totals
    roles, best = account_roles(ledger, config), {}
    for b in bereiche_for(ledger, config):
        accs = {a.uuid for a in b["leaves"]}
        n = Counter(norm_cat(t.category_path) for t in ledger.txs if t.booked and t.category_path and t.account_uuid in accs)
        sums = category_totals(ledger, accs, roles)
        for p, k in n.items():
            if k > best.get(p, (0,))[0]:
                best[p] = (k, sums.get(p, 0.0) > 0, b.get("kind") == "company", area_form(b))
    return {p: x[1:] for p, x in best.items()}


def _keep_reading(was: dict, cfg: dict, moved: Dict[str, str], sides: Dict[str, Tuple[bool, bool, str]]) -> bool:
    """A name only proposes what a category is for: one with bookings (sides: booked_sides) that was renamed or moved in MoneyMoney
    stays what it was, everywhere (the settings before: was; after them: cfg) -- but for one moved into a group you chose a position
    for: that one holds for every category in it (report.ruling; what it was is kept for when the group's is taken back). It is read on by its former name (cashflow.names:
    report.called), what you chose for a folder it lay in is chosen for it itself, and one moved out of its property's or
    investment's branch stays that one's, named beside it. True when something was set."""
    from report import below, further_categories, names_kept, position_of, property_branch, read_for
    from tax import tax_position
    changed = False
    linked = [(x, y) for key in ("real_estate", "investments") for x, y in zip(was.get(key) or [], cfg.get(key) or []) if isinstance(x, dict) and isinstance(y, dict)]
    names = lambda x: [norm_cat(str(c)) for c in [x.get("category")] + list(x.get("categories") or []) if c]
    within = lambda p, cats: any(below(p, c) is not None for c in cats)
    for p, q in sorted(moved.items()):
        x = next((y for x, y in linked if within(p, names(x))), None)
        if x is not None and not any(within(q, names(y)) for _, y in linked):
            x["categories"] = list(x.get("categories") or []) + [q.replace(" / ", "\\")]
            changed = True
    kf = cfg.setdefault("cashflow", {})
    kept, kept_was = dict(names_kept(cfg)), names_kept(was)
    main, main_was = _main_branches(cfg), _main_branches(was)
    for p, q in moved.items():
        if p not in sides:
            continue
        b, now = property_branch(p, main_was), property_branch(q, main)
        name = kept_was.get(p) or (below(p, b) if b else p) or ""
        if name and name != ((below(q, now) if now else q) or ""):
            kept[q] = name
        else:
            kept.pop(q, None)
    if kept != names_kept(cfg):
        kf["names"], changed = kept, True

    def counts(key: str, of: dict, path: str, side: Tuple[bool, bool, str]) -> Any:
        """What counts for a category of your choices: its position as report.ruling has it (a folder's that is only its default, where
        the category names its loan, its purchase itself: none); its account, or that of the nearest folder."""
        if key == "positions":
            rules, sums = ruling(of), {path: 1.0 if side[0] else -1.0}
            if rules.default(path) and not position_of(path, of, sums, side[1], side[2], property_branch(path, _main_branches(of)) or bool(property_branch(path, further_categories(of))))[1]:
                return None
            return my_choices(of).get(rules(path))
        t = {norm_cat(str(k)): v for k, v in ((of.get("cashflow") or {}).get(key) or {}).items()}
        while path and path not in t:
            path = path.rpartition(" / ")[0]
        return t.get(path) if path else None
    tax, tax_was = cfg.setdefault("tax", {}), was.get("tax") or {}
    for p, q in sorted(moved.items(), key=lambda m: m[1].count(" / ")):       # (a folder before what is in it)
        if p not in sides:
            continue
        for key in ("positions", "category_to_account"):
            mine, his = kf.setdefault(key, {}), counts(key, was, p, sides[p])
            if his != counts(key, cfg, q, sides[p]):
                his = his or (read_for(p, was, *sides[p]) if key == "positions" else None)
                if his:
                    mine[q], changed = his, True
        his = tax_position(p, tax_was.get("positions") or {}, was)
        if his and not sides[p][1] and his != tax_position(q, tax.get("positions") or {}, cfg):
            tax.setdefault("positions", {})[q], changed = his, True
    return changed


def follow_categories(config: dict, old: Optional[List[dict]], new: Optional[List[dict]],
                      sides: Optional[Dict[str, Tuple[bool, bool, str]]] = None) -> Optional[dict]:
    """A category renamed, moved or deleted in MoneyMoney: what you set for it in Kontor follows (cash flow position, target
    account, a property's category) or goes with it -- and with `sides` (booked_sides) it stays what its old name said (_keep_reading).
    Returns the changed settings, or None when nothing changed. Only with both lists known and ids in them (never guesses by name)."""
    was = {str(c.get("uuid")): norm_cat(str(c.get("path") or c.get("name") or "")) for c in old or [] if c.get("uuid")}
    now = {str(c.get("uuid")): norm_cat(str(c.get("path") or c.get("name") or "")) for c in new or [] if c.get("uuid")}
    if not was or not now:
        return None
    moved = category_moves(old, new)
    vanished = {p for u, p in was.items() if u not in now and p}
    # deleted: its entry goes -- unless a new category has its name (deleted and made again); one renamed into the name wins.
    # Most of them gone at once (another database, or a big tidy-up): nothing is dropped -- renamed ones still follow (by id).
    gone = {p for p in vanished if p not in set(now.values()) or p in set(moved.values())}
    if len(vanished) > max(3, len(was) // 2):
        gone = gone & set(moved.values())
    if not moved and not gone:
        return None
    cfg = copy.deepcopy(config)
    kf = cfg.setdefault("cashflow", {})
    changed = False
    for key in ("positions", "category_to_account", "names"):
        if key == "names" and not kf.get(key):
            continue
        out, follow = {}, {}
        for k, v in (kf.get(key) or {}).items():
            p = norm_cat(str(k))
            if p in moved:
                changed = True
                follow[moved[p]] = v
            elif p in gone:
                changed = True
            else:
                out[k] = v
        out.update(follow)
        kf[key] = out
    renamed = _objects_renamed(cfg, moved)               # (read while the properties still name their old categories)
    for im in cfg.get("real_estate") or []:
        p = norm_cat(str(im.get("category") or "")) if isinstance(im, dict) else ""
        if p and p in moved:
            im["category"] = moved[p].replace(" / ", "\\")
            changed = True
    for x in list(cfg.get("real_estate") or []) + list(cfg.get("investments") or []):      # (a property's further ones, an investment's)
        cats = x.get("categories") if isinstance(x, dict) else None
        if isinstance(cats, list) and any(isinstance(c, str) and norm_cat(c) in moved for c in cats):
            x["categories"] = [moved[norm_cat(c)].replace(" / ", "\\") if isinstance(c, str) and norm_cat(c) in moved else c for c in cats]
            changed = True
        passed = (x.get("charges") or {}).get("cats") if isinstance(x, dict) and isinstance(x.get("charges"), dict) else None      # (its service charges)
        now = _follow_keys(passed, moved) if isinstance(passed, dict) else None
        if now is not None:
            x["charges"]["cats"], changed = now, True
    tax = cfg.get("tax")
    if renamed and isinstance(tax, dict):                # what you set for an object by its name: AfA, its loans, the association's statement
        now = _follow_keys(tax["depreciation"], renamed) if isinstance(tax.get("depreciation"), dict) else None
        if now is not None:
            tax["depreciation"], changed = now, True
        for area, per in tax["hoa"].items() if isinstance(tax.get("hoa"), dict) else ():
            now = _follow_keys(per, renamed) if isinstance(per, dict) else None
            if now is not None:
                tax["hoa"][area], changed = now, True
        for ref, obj in tax["property_loans"].items() if isinstance(tax.get("property_loans"), dict) else ():
            if not str(ref).startswith("_") and norm_cat(str(obj)) in renamed:
                tax["property_loans"][ref], changed = renamed[norm_cat(str(obj))], True
    now = _follow_keys(tax["positions"], moved) if isinstance(tax, dict) and isinstance(tax.get("positions"), dict) else None
    if now is not None:                                  # your tax positions (a category or a whole folder)
        tax["positions"], changed = now, True
    now = _follow_keys(tax["vat_rates"], moved) if isinstance(tax, dict) and isinstance(tax.get("vat_rates"), dict) else None
    if now is not None:                                  # ... and your VAT rates (a category each)
        tax["vat_rates"], changed = now, True
    now = _follow_keys(tax["rental_rows"], moved) if isinstance(tax, dict) and isinstance(tax.get("rental_rows"), dict) else None
    if now is not None:                                  # ... and your lines of the form for letting
        tax["rental_rows"], changed = now, True
    top = moved.get(norm_cat(str(tax.get("rental_category") or ""))) if isinstance(tax, dict) else None
    if top and " / " not in top:
        tax["rental_category"], changed = top, True
    if moved and sides is not None and _keep_reading(config, cfg, moved, sides):
        changed = True
    return cfg if changed else None


def unexplained_balances(base: Ledger, accounts: Dict[str, Account], fresh: List[Tx], cut: date) -> List[str]:
    """Accounts whose balance changed by more than the transactions since `cut` explain: something older than `cut` changed
    in MoneyMoney (a late booking with an old date, an edited or deleted transaction). Portfolios are skipped (their value
    moves without transactions); pending transactions may or may not be part of a bank's balance, so either way counts."""
    def sums(txs):
        booked: Dict[str, float] = {}
        total: Dict[str, float] = {}
        for t in txs:
            if t.booking_date < cut:
                continue
            total[t.account_uuid] = total.get(t.account_uuid, 0.0) + t.amount
            if t.booked:
                booked[t.account_uuid] = booked.get(t.account_uuid, 0.0) + t.amount
        return booked, total
    # base holds no planned bookings (Ledger.without_planned), only Kontor's written ones (id <= 0) until the next full read:
    # they are in MoneyMoney's balance as well, so they count like any other transaction
    ob, oa = sums(base.txs)
    nb, na = sums(fresh)
    out = []
    for uuid, acc in accounts.items():
        old = base.accounts.get(uuid)
        if acc.group or acc.portfolio or old is None or old.portfolio or old.currency != acc.currency:
            continue
        d = acc.balance - old.balance
        if abs(d - (nb.get(uuid, 0.0) - ob.get(uuid, 0.0))) < 0.005 or abs(d - (na.get(uuid, 0.0) - oa.get(uuid, 0.0))) < 0.005:
            continue
        out.append(uuid)
    return out


def _base_txs(base: Ledger, accounts: Dict[str, Account], fresh_ids: set, cut: date, fresh_txs: List[Tx] = ()) -> List[Tx]:
    """Aeltere Umsaetze aus dem letzten Stand (nur echte aus MoneyMoney, Kategorie im Original). Was an oder nach `cut`
    gebucht oder wertgestellt ist, kommt nur aus dem frischen Lesen -- so verschwinden dort geloeschte Umsaetze
    (z. B. vorgemerkte, die MoneyMoney durch die gebuchten ersetzt)."""
    out = []
    fresh_marks = None
    for t in base.txs:
        if t.id in fresh_ids or t.account_uuid not in accounts:
            continue
        if t.id <= 0:                 # written by Kontor, real one not read yet: keep it unless the quick read brought it
            if fresh_marks is None:
                fresh_marks = {(x.account_uuid, m) for x in fresh_txs for m in marks_in(x.purpose)}
            ms = marks_in(t.purpose)
            if not ms or any((t.account_uuid, m) in fresh_marks for m in ms) or t.booking_date >= cut:
                continue
            out.append(t)
            continue
        if t.booking_date >= cut or (t.value_date is not None and t.value_date >= cut):
            continue
        c = Tx.__new__(Tx)                       # flache Kopie (schneller als dataclasses.replace bei ~200.000 Umsaetzen)
        c.__dict__.update(t.__dict__)
        if t.mm_category_path is not None:       # Kontor-Kategorie lag darueber -> Original aus MoneyMoney
            path = t.mm_category_path
            c.category_path, c.category, c.mm_category_path = path, (path.replace("\\", " / ").split(" / ")[-1] if path else ""), None
        out.append(c)
    return out


SETTLE_TRIES = 3          # reads of MoneyMoney in a row that may find it changed meanwhile (fetch, refresh_accounts) -- then MoneyMoneyBusy


class MoneyMoneyBusy(MoneyMoneyError):
    """MoneyMoney changed each time while Kontor read (a fetch running there): nothing read is used."""


def fetch(bridge: Bridge, config: dict, today: date, with_portfolio: bool = False, progress: Optional[Callable[[str], None]] = None,
          base: Optional[Ledger] = None, full: bool = True) -> Ledger:
    """Konten, Umsaetze und ggf. Depotbestaende aus MoneyMoney lesen. progress(schritt) meldet den laufenden Schritt.
    full=False und ein vollstaendiger letzter Stand (base, gleicher Zeitraum): nur die letzten INCREMENT_DAYS Tage lesen und
    mit den aelteren Umsaetzen aus base zusammenfuehren. Aenderungen an aelteren Umsaetzen in MoneyMoney kommen mit dem
    naechsten vollstaendigen Lesen (siehe App.full_read_due).
    Used only when MoneyMoney did not change meanwhile: its list of accounts (balances, fetch times) after the read is the one
    before it -- else a fetch running there may have left the balance of before and the transactions of after (or the other way
    round). Then read again, SETTLE_TRIES times in all; changed every time: MoneyMoneyBusy, nothing read is used."""
    for n in range(SETTLE_TRIES):
        ledger = _fetch_once(bridge, config, today, with_portfolio, progress, base, full)
        if account_sig(accounts_from_export(bridge.export_accounts())) == ledger.acc_sig:
            return ledger
        log.info("MoneyMoney changed while Kontor read it (%d of %d) -- %s", n + 1, SETTLE_TRIES,
                 "reading again" if n + 1 < SETTLE_TRIES else "nothing taken")
    raise MoneyMoneyBusy(tr("s_moneymoney_ruft_gerade_ab"))


def _fetch_once(bridge: Bridge, config: dict, today: date, with_portfolio: bool, progress: Optional[Callable[[str], None]],
                base: Optional[Ledger], full: bool) -> Ledger:
    step = progress or (lambda _s: None)
    step("accounts")
    accounts = accounts_from_export(bridge.export_accounts())
    since = earliest_needed(config, today)
    inc, known = None, {}
    if not full and base is not None and getattr(base, "since", None) == since and getattr(base, "full_at", None):
        inc = max(since, today - timedelta(days=INCREMENT_DAYS))
        # (a quick read takes a transaction MoneyMoney gives as before from the reads before it; a full one works out each anew)
        known = getattr(base, "known", None) or known
    step("transactions")
    raw = read_transactions(bridge, inc or since, today, known=known)
    step("parse")
    txs = tx_from_export(raw, known)
    del raw
    n_read = len(txs)
    if inc:
        bad = unexplained_balances(base, accounts, txs, inc)
        if bad and datetime.now() - base.full_at >= timedelta(hours=RECHECK_HOURS):
            log.info("Quick read does not explain the balance of %d account(s) -- reading all transactions", len(bad))
            step("transactions")
            known = {}
            raw = read_transactions(bridge, since, today, known=known)
            step("parse")
            txs = tx_from_export(raw, known)
            del raw
            n_read, inc = len(txs), None
        elif bad:
            log.info("Quick read does not explain the balance of %d account(s); last full read %s, next one later",
                     len(bad), base.full_at.strftime("%Y-%m-%d %H:%M"))
    if inc:
        moved = recategorized(base, txs)
        if moved:
            log.info("%d transaction(s) moved to another category in MoneyMoney -- reading all transactions", moved)
            step("transactions")
            known = {}
            raw = read_transactions(bridge, since, today, known=known)
            step("parse")
            txs = tx_from_export(raw, known)
            del raw
            n_read, inc = len(txs), None
    if inc:
        txs = _base_txs(base, accounts, {t.id for t in txs}, inc, txs) + txs
        # the accounts the booking rules read or book are always read in full: the rules never plan on an older state of them
        # (a booking with an old date added, changed or deleted there since the last full read) -- they are few and small
        try:
            uu = rule_accounts(Ledger(accounts, []), config)
        except Exception:  # pragma: no cover - a broken reference: the checks name it, the quick read stands
            uu = set()
        if uu:
            step("transactions")
            fresh, got = _read_accounts(bridge, since, uu, today, known)
            txs = [t for t in txs if t.account_uuid not in got] + fresh
            n_read += len(fresh)
        txs.sort(key=lambda t: (t.booking_date, t.id))
    ledger = Ledger(accounts, txs)
    ledger.since = since
    ledger.full_at = base.full_at if inc else datetime.now()
    ledger.incremental = bool(inc)
    ledger.known = known
    ledger.portfolios = {}
    if with_portfolio:
        step("portfolios")
        for a in accounts.values():
            if a.portfolio and not a.group:
                try:
                    ledger.portfolios[a.uuid] = bridge.export_portfolio(a.uuid)
                except MoneyMoneyError as e:
                    log.info("Portfolio %s: no holdings data (%s)", a.uuid[:8], str(e)[:80])
    log.info("MoneyMoney: %d accounts, %d transactions since %s%s, %d portfolios", len(accounts), len(txs), since,
             (" (read from %s: %d, older from last full read %s)" % (inc, n_read, base.full_at.strftime("%Y-%m-%d %H:%M"))) if inc
             else " (full read)", len(ledger.portfolios))
    ledger.fp = fingerprint(ledger)          # Fingerabdruck des frischen Stands (vor Probelauf-Buchungen, die Salden veraendern)
    ledger.acc_sig = account_sig(accounts)   # Kontenstand dieses Lesens (Vergleich fuer den Schnellabgleich)
    return ledger


def rule_accounts(ledger: Ledger, config: dict) -> set:
    """The accounts the booking rules read or book -- all the approval list depends on: loan accounts and the accounts their
    payments come from, participation and counter accounts with their sources, the accounts of each company (its value)."""
    out: set = set()

    def add(ref) -> None:
        try:
            a = ledger.resolve(str(ref or ""))
        except KeyError:
            return
        out.update(x.uuid for x in (ledger.descendants(a.uuid) if a.group else [a]))
    for d in config.get("loans") or []:
        if isinstance(d, dict) and d.get("active", True):
            add(d.get("loan_account"))
            for src in d.get("source_accounts") or []:
                add(src)
    for m in rules.mirrors(config):
        add(m["a"]); add(m["b"])
    companies = [g for g in config.get("companies") or [] if isinstance(g, dict) and g.get("participation")]
    if companies:
        areas = {str(b["id"]): b for b in bereiche_for(ledger, config)}
        for g in companies:
            add(g.get("participation"))
            area = areas.get(str(g.get("area")))
            if area:
                out.update(a.uuid for a in area["leaves"] if not a.group)
    return out


SPLIT_DAYS = 31           # MoneyMoney answering nothing for a period: read in halves -- a piece this short is not split again
_SPAN: Dict[Optional[str], int] = {}       # after a split: the longest piece that worked (by account; None: all) -- where the next read starts


def read_transactions(bridge: Bridge, since: date, today: date, account: Optional[str] = None,
                      known: Optional[Dict[bytes, tuple]] = None) -> List[Dict[str, Any]]:
    """All transactions since `since` (of one account) as MoneyMoney exports them: in one go -- where it answers nothing
    (MoneyMoneyEmpty: too much at once), the period in halves, as often as needed, down to SPLIT_DAYS; still nothing then: an
    error naming the period (nothing read is used). Each piece starts on the last day of the one before, so whether MoneyMoney's
    end date counts its day or not, none is missed; a row read twice counts once (one without an id: as often as the piece that
    has it most often). After a split the next read starts in pieces of the longest one that worked. known (Ledger.known): a
    transaction in it comes as what it holds (tx_from_export)."""
    pieces: List[List[Dict[str, Any]]] = []

    def part(lo: date, hi: Optional[date]) -> None:
        try:
            got = (bridge.export_transactions(lo, hi, account=account, known=known) if known is not None and getattr(bridge, "by_text", False)
                   else bridge.export_transactions(lo, hi, account=account))
        except MoneyMoneyEmpty:
            end = hi or max(today, lo)
            if (end - lo).days <= SPLIT_DAYS:
                raise MoneyMoneyEmpty(tr("s_moneymoney_liefert_zeitraum_nicht") % (lo.strftime("%d.%m.%Y"), end.strftime("%d.%m.%Y")))
            mid = lo + timedelta(days=(end - lo).days // 2)
            if not split[0]:
                log.info("MoneyMoney answered nothing for %d days at once -- reading in pieces", (end - lo).days)
                split[0] = True
            part(lo, mid)
            part(mid, hi)
            return
        if split[0] or span is not None:
            worked[0] = max(worked[0], ((hi or today) - lo).days)
        pieces.append(got)
    split, worked = [False], [0]
    span = _SPAN.get(account)
    lo = since
    while span is not None and (today - lo).days > span:
        part(lo, lo + timedelta(days=span))
        lo += timedelta(days=span)
    part(lo, None)
    if split[0] and worked[0] > 0:
        _SPAN[account] = worked[0]
    if len(pieces) == 1:
        return pieces[0]
    seen: Dict[tuple, int] = {}
    out: List[Dict[str, Any]] = []
    for got in pieces:
        here: Dict[tuple, int] = {}
        for r in got:
            rid = r[0] if type(r) is tuple else r.get("id")
            key = ("id", rid) if rid else ("row", repr(r if type(r) is tuple else sorted(r.items(), key=lambda kv: kv[0])))
            here[key] = here.get(key, 0) + 1
            if here[key] > seen.get(key, 0):
                seen[key] = here[key]
                out.append(r)
    return out


def _read_accounts(bridge: Bridge, since: date, uuids: set, today: date, known: Optional[Dict[bytes, tuple]] = None) -> Tuple[List[Tx], set]:
    """All transactions of some accounts since `since`, one account at a time (only what belongs to it): (transactions, the
    accounts read). An account MoneyMoney does not export on its own keeps what was read before (the rest is still read);
    MoneyMoney locked or gone stops everything as usual."""
    out: List[Tx] = []
    read: set = set()
    for u in sorted(uuids):
        try:
            rows = read_transactions(bridge, since, today, account=u, known=known)
        except (MoneyMoneyNotRunning, MoneyMoneyLocked, MoneyMoneyNotPermitted):
            raise
        except MoneyMoneyError as e:
            log.warning("Account %s not read on its own (%s) -- kept as read before", u[:8], str(e)[:80])
            continue
        out += [t for t in tx_from_export(rows, known) if t.account_uuid == u]
        read.add(u)
    return out, read


def refresh_accounts(bridge: Bridge, base: Ledger, config: dict, today: date, uuids: set) -> Ledger:
    """The last state with only some accounts read again (balance, transactions since the start of the period); the others
    stay as read last. Kontor's own bookings kept until the next full read are replaced by what is in MoneyMoney now."""
    since = getattr(base, "since", None) or earliest_needed(config, today)
    for n in range(SETTLE_TRIES):                 # as fetch: only a read MoneyMoney did not change meanwhile
        now = accounts_from_export(bridge.export_accounts())
        fresh, got = _read_accounts(bridge, since, uuids, today, getattr(base, "known", None))
        if account_sig(accounts_from_export(bridge.export_accounts())) == account_sig(now):
            break
        log.info("MoneyMoney changed while Kontor read it (%d of %d)", n + 1, SETTLE_TRIES)
    else:
        raise MoneyMoneyBusy(tr("s_moneymoney_ruft_gerade_ab"))
    accs = dict(base.accounts)
    for u in got:
        if u in now:
            accs[u] = now[u]
    txs = [t for t in base.txs if t.account_uuid not in got] + fresh
    txs.sort(key=lambda t: (t.booking_date, t.id))
    led = Ledger({k: copy.copy(a) for k, a in accs.items()}, txs)
    for k, v in base.__dict__.items():          # read times, period, portfolios ... (no caches: "_...")
        if k not in ("accounts", "txs") and not k.startswith("_"):
            setattr(led, k, v)
    led.hints = []
    led.fp = fingerprint(led)
    log.info("MoneyMoney: %d account(s) read again, %d transactions", len(got), len(fresh))
    return led


def account_sig(accounts: Dict[str, Account]) -> tuple:
    """Salden und Abrufzeiten aller Konten -- aendert sich, sobald MoneyMoney neue Daten hat."""
    return tuple(sorted((a.uuid, a.balance, a.refresh.isoformat() if a.refresh else "") for a in accounts.values() if not a.group))


def fetched_at(accounts: Dict[str, Account]) -> Dict[str, datetime]:
    """When MoneyMoney last fetched each account (no groups; an account without a fetch time is left out)."""
    return {a.uuid: a.refresh for a in accounts.values() if not a.group and a.refresh is not None}


def all_fetched(now: Dict[str, datetime], online: set, prev: Dict[str, datetime], window_seconds: int = 600,
                stale_days: int = 7) -> bool:
    """Has MoneyMoney fetched every account it fetches in the fetch running now -- is it through? now: when each account was
    fetched last (fetched_at); online: the accounts MoneyMoney fetches (Ledger.fetch_kind); prev: when each account had been
    fetched before its latest fetch, as far as known. Through when each of them was fetched at most window_seconds before the
    latest one -- one fetch of all accounts, on MoneyMoney's own clock (whoever read it first, a look or a sync). Not waited
    for: an account fetched more than stale_days before the latest one of the fetch before (a dead connection, a closed
    account) -- however long ago that fetch was. Nothing to go by: no."""
    known = {u: t for u, t in now.items() if u in online}
    if not known:
        return False
    start = max(known.values()) - timedelta(seconds=window_seconds)
    earlier = [t if t < start else prev.get(u) for u, t in known.items()]        # the fetch before this one
    earlier = [t for t in earlier if t is not None and t < start]
    dead = max(earlier) - timedelta(days=stale_days) if earlier else None
    return all(t >= start or (dead is not None and t < dead) for t in known.values())


def ledger_fp(ledger: Ledger) -> str:
    return getattr(ledger, "fp", None) or fingerprint(ledger)


def fingerprint(ledger: Ledger) -> str:
    """Inhalt des MoneyMoney-Stands: Konten (Name, Pfad, Typ, Saldo), Umsaetze (Betrag, Datum, Texte, Kategorie aus
    MoneyMoney, vorgemerkt) und Depotpositionen. Kontor-eigene Ueberlagerungen (Kategorien, Probelauf-Buchungen mit
    negativer Nummer) zaehlen nicht -- gleicher Fingerabdruck = gleiche Daten in MoneyMoney. Die Abrufzeit zaehlt nicht:
    ein Bankabruf ohne neue Daten braucht keine Neuberechnung (App.set_ledger uebernimmt nur die Zeiten)."""
    h = hashlib.sha256()
    for a in sorted(ledger.accounts.values(), key=lambda x: x.uuid):
        h.update(("%s|%s|%s|%s|%.2f\n" % (a.uuid, a.path or a.name, a.type, a.portfolio, a.balance)).encode())
    rows = []
    for t in ledger.txs:
        if t.id < 0:
            continue
        mm = t.mm_category_path if t.mm_category_path is not None else t.category_path
        rows.append("%d|%s|%s|%s|%.2f|%s|%s|%s|%s|%s|%d|%s|%s" % (t.id, t.account_uuid, t.booking_date, t.value_date, t.amount, mm, t.name, t.purpose,
                                                                 t.booking_text, t.counter_iban, t.booked, t.comment, t.e2e))
    h.update("\n".join(rows).encode())
    h.update(json.dumps(getattr(ledger, "portfolios", None) or {}, sort_keys=True, default=str).encode())
    return h.hexdigest()


def unavailable_text(e: Exception) -> Optional[str]:
    if isinstance(e, MoneyMoneyNotRunning):
        return tr("s_moneymoney_laeuft_nicht")
    if isinstance(e, MoneyMoneyLocked):
        return tr("s_moneymoney_ist_gesperrt_bitte_in")
    if isinstance(e, MoneyMoneyNotPermitted):
        return (tr("s_keine_berechtigung_moneymoney_zu_steue"))
    if isinstance(e, MoneyMoneyBusy):
        return tr("s_moneymoney_ruft_gerade_ab")
    return None


# private or company by its name: only a proposal before you save your areas (as guessArt on the page) -- never their legal form
_FIRMA_RE = re.compile(r"\b(gmbh|ug|ag|se|kg|ohg|gbr|egbr|e\.?\s?k\.?|e\.?\s?v\.?|eg|ltd|inc|llc|holding|verwaltung|beteiligung|"
                       r"immobilien|stiftung|verein|genossenschaft|partner|&\s?co)\b|gmbh|gbr|holding|gesellschaft", re.I)


def _bereich_art(name: str) -> str:
    return "company" if _FIRMA_RE.search(name or "") else "private"


def bereiche_for(ledger: Ledger, config: dict) -> List[dict]:
    """Bereiche mit aufgeloesten Konten: konfiguriert, sonst alle Kontengruppen der obersten Ebene.
    Jeder Bereich: {"id", "name", "kind", "share", "main_area", "accounts" (Referenzen), "leaves" (Account), "groups"}."""
    out: List[dict] = []
    cfg = [b for b in (config.get("areas") or []) if isinstance(b, dict) and b.get("active", True)]
    if cfg:
        for b in cfg:
            leaves: List[Account] = []
            gruppen: List[Account] = []
            seen = set()
            for ref in b.get("accounts") or []:
                try:
                    a = ledger.resolve(ref)
                except KeyError:
                    continue
                members = ledger.descendants(a.uuid) if a.group else [a]
                if a.group:
                    gruppen.append(a)
                for x in members:
                    if x.uuid not in seen:
                        seen.add(x.uuid)
                        leaves.append(x)
            if not leaves and not b.get("accounts"):
                continue
            first_group = gruppen[0] if gruppen else None
            out.append({"id": str(b.get("id")), "name": b.get("name") or (first_group.name if first_group else "Bereich"),
                        "kind": b.get("kind") or _bereich_art(b.get("name") or (first_group.name if first_group else "")),
                        "form": area_form(b), "share": valid_share(b.get("share")), "main_area": bool(b.get("main_area")),
                        "accounts": list(b.get("accounts") or []), "leaves": leaves, "groups": gruppen})
    if not out:
        for g in ledger.roots():
            out.append({"id": g.uuid, "name": g.name, "kind": _bereich_art(g.name), "form": "", "share": None, "main_area": False,
                        "accounts": ["%s | %s" % (g.uuid, g.name)], "leaves": ledger.descendants(g.uuid), "groups": [g]})
        if out and not any(b["main_area"] for b in out):
            (next((b for b in out if b["kind"] == "private"), None) or out[0])["main_area"] = True
        # Vorschlag: Hauptbereich zuerst, dann weitere private Bereiche, dann Gesellschaften
        out.sort(key=lambda b: (not b["main_area"], b["kind"] != "private"))
    if out and not any(b["main_area"] for b in out):
        out[0]["main_area"] = True
    # Explizite Kontenzuordnung (Einrichtung → Konten): Konto in genau diesem Bereich, unabhaengig von der Gruppe
    by_id = {b["id"]: b for b in out}
    for ref, z in ((config.get("balance") or {}).get("accounts_mapping") or {}).items():
        if not isinstance(z, dict) or not z.get("area") or z["area"] not in by_id:
            continue
        try:
            a = ledger.resolve(ref)
        except KeyError:
            continue
        if a.group:
            continue
        for b in out:
            b["leaves"] = [x for x in b["leaves"] if x.uuid != a.uuid]
        by_id[z["area"]]["leaves"].append(a)
    return out


def abruf_arten(ledger: Ledger, config: dict) -> Dict[str, Dict[str, str]]:
    """uuid -> {"kind": "online"|"offline", "reason": Text} fuer alle Konten (keine Gruppen). Online = MoneyMoney ruft bei
    Bank oder Dienst ab; offline = von Hand gefuehrt, kein Abruf (zaehlt nicht fuer den Datenstand). MoneyMoney setzt den
    Abrufzeitpunkt auch bei Offline-Konten (z. B. nach einer Buchung), deshalb mehrere Merkmale; eigene Festlegung geht vor."""
    out: Dict[str, Dict[str, str]] = {}
    for a in ledger.accounts.values():
        if not a.group:
            art, grund = ledger.fetch_kind(a.uuid, config)
            out[a.uuid] = {"kind": art, "reason": tr(grund)}
    return out


def freeze_assignments(ledger: Ledger, config: dict) -> Optional[dict]:
    """Bestaetigte Konten ohne feste Position/Verlaufsquelle (aus einem Paket oder von Hand geschrieben -- die Seite Konten
    speichert beide immer mit) auf den heute erkannten Wert
    festlegen, damit spaetere Aenderungen an Name, Typ oder Gruppe in MoneyMoney die Zuordnung nicht verschieben.
    Liefert die geaenderte Konfiguration oder None, wenn nichts zu tun ist. Unbestaetigte (neue) Konten bleiben Vorschlag."""
    bil = config.get("balance") or {}
    zu = bil.get("accounts_mapping") or {}
    if not zu:
        return None
    roles = account_roles(ledger, config)
    ver_cfg = {}
    for ref in (bil.get("history_source") or {}):
        try:
            ver_cfg[ledger.resolve(ref).uuid] = ref
        except KeyError:
            pass
    new = copy.deepcopy(config)
    nb = new.setdefault("balance", {})
    nzu, nver = nb.setdefault("accounts_mapping", {}), nb.setdefault("history_source", {})
    changed = 0
    for ref, z in zu.items():
        if not isinstance(z, dict) or not z.get("confirmed", True):
            continue
        try:
            a = ledger.resolve(ref)
        except KeyError:
            continue
        if a.group:
            continue
        if z.get("position") not in ROLES and roles.get(a.uuid) in ROLES:
            nzu[ref] = dict(z, position=roles[a.uuid])
            changed += 1
        if a.uuid not in ver_cfg:
            nver[ref] = "balances" if a.portfolio else "transactions"
            changed += 1
    return new if changed else None


def konten_neu(ledger: Ledger, config: dict, bereiche: List[dict], roles: Dict[str, str]) -> List[dict]:
    """Konten ohne bestaetigte Zuordnung (neu in MoneyMoney oder noch nie bestaetigt) mit Vorschlag."""
    zu = (config.get("balance") or {}).get("accounts_mapping") or {}
    confirmed = set()
    for ref in zu:
        try:
            confirmed.add(ledger.resolve(ref).uuid)
        except KeyError:
            pass
    bereich_of = {a.uuid: b for b in bereiche for a in b["leaves"]}
    out = []
    for a in ledger.accounts.values():           # Reihenfolge wie in MoneyMoney
        if a.group or a.uuid in confirmed or not a.path:
            continue
        b = bereich_of.get(a.uuid)
        out.append({"uuid": a.uuid, "name": a.name, "path": a.path, "type_name": a.type, "balance_amount": a.balance,
                    "area": b["id"] if b else None, "area_name": b["name"] if b else None, "position": roles.get(a.uuid, "other")})
    return out


def main_bereich(bereiche: List[dict]) -> Optional[dict]:
    return next((b for b in bereiche if b.get("main_area")), bereiche[0] if bereiche else None)


# ---------------------------------------------------------------------------
# Konfiguration pruefen
# ---------------------------------------------------------------------------

def _acct_name(ledger, ref: str) -> str:
    """An account's name for a message (the reference itself if it is gone)."""
    try:
        return ledger.resolve(ref).name
    except KeyError:
        return str(ref).split("|")[-1].strip()


def check_config(ledger: Ledger, categories: List[dict], config: dict, steps: Optional[Dict[str, List[dict]]] = None) -> List[Dict[str, str]]:
    """What does not fit between the settings and MoneyMoney (accounts and categories gone, values out of range). steps: filled
    with the same findings by the setup's step whose page settles them (App.setup_steps)."""
    out: List[Dict[str, str]] = []
    step = "rules"

    def add(level, text):
        out.append({"severity": level, "text": text})
        if steps is not None:
            steps.setdefault(step, []).append(out[-1])

    def ref(label, r, want_offline=False, group_ok=True, want_group=False):
        try:
            a = ledger.resolve(r)
        except KeyError as e:
            add("error", "%s: %s" % (label, e.args[0] if e.args else e)); return None          # (its text -- a KeyError as text puts it in quotes)
        if want_offline and not ledger.writable(a.uuid, config):
            add("error", tr("s_s_s_hat_eine_bankanbindung") % (label, a.path))
        elif not group_ok and a.group:
            add("error", tr("s_s_s_ist_eine_gruppe") % (label, a.path))
        elif want_group and not a.group:
            add("error", tr("s_s_s_ist_keine_gruppe") % (label, a.path))
        else:
            add("ok", "%s → %s" % (label, a.path))
        return a

    def setting(label, r, **kw):
        """A setting kept per account (position, history, shown/hidden): an account deleted in MoneyMoney is no finding --
        the entry is ignored and goes with the next save (prune_account_settings)."""
        if account_deleted(ledger, r):
            return None
        return ref(label, r, **kw)

    def cat(label, name, uid=""):
        # the same look as when it is booked (apply_proposals: the text, and the id the rule keeps beside it): the one category
        # the setting means -- none, several it could be, or a folder (takes no booking)
        if not (name and categories and isinstance(name, str)):
            return
        c, n = mm_categories.meant(categories, name, uid)
        if c is None or mm_categories.booking_category(categories, name, uid) is None:
            shown = name.strip().lstrip("\\")
            add("warning", tr("s_s_kategorie_s_mehrfach" if n or c is not None else "s_s_s_ist_eine_gruppe" if (any(uid == str(x.get("uuid") or "") for x in categories if isinstance(x, dict))
                                                                                                                              if uid else mm_categories.known(categories, name))
                              else "s_s_kategorie_s_existiert_nicht") % (label, shown))

    for l in config.get("loans", []) or []:
        n = l.get("name", "?") + ("" if l.get("active", True) else tr("s_regel_inaktiv"))
        la = ref(tr("s_darlehen_s_konto") % n, l.get("loan_account", ""), want_offline=True, group_ok=False)
        srcs = [ref(tr("s_darlehen_s_quelle") % n, s_, group_ok=False) for s_ in l.get("source_accounts", []) or []]
        other = [x.name for x in srcs if x is not None and la is not None and not x.group
                 and (x.currency or "EUR").upper() != (la.currency or "EUR").upper()]
        if other:                                               # as the rule says it (rules.plan_loan): nothing is booked
            add("warning", trn("s_s_darlehen_waehrung", len(other)) % (tr("s_regel_darlehen") % n, ", ".join(other)))
        b = l.get("booking", {}) or {}
        for k, d in mm_categories.LOAN_CATEGORIES.items():      # (also the name that holds while nothing is set: it is booked with)
            if k == "category_interest" and not ((l.get("interest") or {}) if isinstance(l.get("interest"), dict) else {}).get("rate_list"):
                continue                                        # (a loan without a rate books no interest -- rules.plan_loan --, and its field is not shown)
            cat(tr("s_regel_darlehen") % n, b.get(k, d), mm_categories.kept(b.get(k, d), b.get(k + "_id")))
        for f in ("repayment_text", "interest_text"):          # a text of your own: Kontor must find its mark in it again
            if isinstance(b.get(f), str) and not rules.mark_stands_alone(b[f]):
                add("error", tr("s_darlehen_s_text_markierung") % (n, b[f]))
        erk = l.get("detection") or {}
        ibans = erk.get("counter_iban") or []                   # one, or several (as rules._matches reads them)
        ibans = [str(x).replace(" ", "") for x in ([ibans] if isinstance(ibans, str) else ibans) if x]
        if not ibans and not erk.get("text_contains"):
            add("error", tr("s_darlehen_s_erkennung_braucht_gegen") % n)
        for iban in ibans:
            if not re.match(r"^[A-Z]{2}\d{2}[A-Z0-9]{10,30}$", iban):
                add("error", tr("s_darlehen_s_s_ist_keine") % (n, iban))
        try:
            date.fromisoformat(l.get("from_date", ""))
        except ValueError:
            add("error", tr("s_darlehen_s_ab_datum_fehlt") % n)
        z = l.get("interest") if isinstance(l.get("interest"), dict) else {}
        rates = [r for r in z.get("rate_list") or [] if isinstance(r, dict)]
        for r in rates:                                         # a day not read would count from 1900: another rate booked from the start
            d = str(r.get("from_date") or "")
            try:
                ok = (date.fromisoformat(d) and True) if d else len(rates) == 1
            except ValueError:
                ok = False
            if not ok:
                add("error", tr("s_darlehen_zinssatz_datum") % (n, ("%s: %s" % (d, r.get("percent"))).strip(": ")))
        if z.get("model", "yearly_base") == "yearly_base":     # one rate for the year: the one on 1 January
            days = sorted(str(r.get("from_date") or "") for r in z.get("rate_list") or [] if isinstance(r, dict))
            first = str(l.get("from_date") or "")[:4]
            for d in days[1:]:                                  # a change before the year Kontor books from plays no part
                if re.fullmatch(r"\d{4}-\d{2}-\d{2}", d) and not d.endswith("-01-01") and (not first.isdigit() or int(d[:4]) >= int(first)):
                    add("warning", tr("s_zinswechsel_jahresbasis") % (n, "%s.%s.%s" % (d[8:], d[5:7], d[:4]), int(d[:4]) + 1))
    step = "areas"
    bil = config.get("balance", {}) or {}
    for b in config.get("areas") or []:
        if not isinstance(b, dict):
            continue
        if not b.get("accounts"):
            add("error", tr("s_bereich_s_hat_keine_konten") % b.get("name"))
        sh = b.get("share")                    # your part of it: more than nothing, at most all of it
        if sh is not None and valid_share(sh) is None:
            add("error", tr("s_bereich_s_anteil") % b.get("name"))
        before = [x for x in b.get("partners_before") or [] if isinstance(x, dict)] if b.get("form") in PARTNERSHIPS else []
        days = [x.get("until") for x in before]
        if before and not b.get("partners"):
            add("error", tr("s_bereich_ges_heute") % b.get("name"))
        for i, d in enumerate(days):
            if partners.day(d) is None:
                add("error", tr("s_bereich_ges_datum") % b.get("name"))
            elif partners.day(d) >= date.today():
                add("error", tr("s_bereich_ges_zukunft") % (b.get("name"), "%s.%s.%s" % (d[8:], d[5:7], d[:4])))
            elif d in days[:i]:
                add("error", tr("s_bereich_ges_doppelt") % (b.get("name"), "%s.%s.%s" % (d[8:], d[5:7], d[:4])))
        for ges in ([b.get("partners") or []] if b.get("form") in PARTNERSHIPS else []) + [x.get("partners") or [] for x in before]:
            for g in ges:
                if not g.get("name"):
                    add("error", tr("s_bereich_ges_name") % b.get("name"))
                if g.get("share_percent") is None or not 0 < g["share_percent"] <= 100:
                    add("error", tr("s_bereich_ges_anteil") % (b.get("name"), g.get("name") or "?"))
                if g.get("tax_rate_percent") is not None and not 0 <= g["tax_rate_percent"] <= 100:
                    add("error", tr("s_bereich_ges_steuer") % (b.get("name"), g.get("name") or "?"))
            total = sum(g.get("share_percent") or 0 for g in ges)
            if ges and abs(total - 100.0) > partners.TOLERANCE + 1e-9:
                add("error", tr("s_bereich_ges_summe") % (b.get("name"), total))
            if sum(1 for g in ges if g.get("me")) > 1:
                add("error", tr("s_bereich_ges_ich") % b.get("name"))
            twice = [g["name"] for i, g in enumerate(ges) if g.get("name") and g["name"].strip().casefold() in [str(x.get("name") or "").strip().casefold() for x in ges[:i]]]
            if twice:                                # (whose a withdrawal is, is told by the name)
                add("error", tr("s_bereich_ges_name_doppelt") % (b.get("name"), twice[0]))
        if any(not x.get("partners") for x in before):
            add("error", tr("s_bereich_ges_leer") % b.get("name"))
        for r in b.get("accounts") or []:
            ref(tr("s_chk_bereich") % b.get("name"), r)
    bereiche = bereiche_for(ledger, config)
    seen_leaf: Dict[str, str] = {}
    roles = account_roles(ledger, config)
    for b in bereiche:
        if not b["leaves"]:                    # chosen, but none of it is an account (deleted in MoneyMoney, only MoneyMoney's root)
            add("warning", tr("s_bereich_s_hat_keine_konten") % b["name"])
        for a in b["leaves"]:
            if a.uuid in seen_leaf and seen_leaf[a.uuid] != b["name"]:
                add("warning", tr("s_konto_s_liegt_in_mehreren") % (a.path, seen_leaf[a.uuid], b["name"]))
            seen_leaf[a.uuid] = b["name"]
        missing = [a.path for a in b["leaves"] if roles.get(a.uuid) == "other"]
        if missing:
            step = "accounts"
            add("warning", tr("s_s_konten_ohne_position_umsaetze")
                % (b["name"], "; ".join(missing[:8]) + (" …" if len(missing) > 8 else "")))
            step = "areas"
    step = "rules"
    by_id = {b["id"]: b for b in bereiche}
    given = {str(b.get("id")) for b in config.get("areas") or [] if isinstance(b, dict) and b.get("share") not in (None, "")}
    used: Dict[str, str] = {}
    for g in config.get("companies") or []:
        if not isinstance(g, dict) or not g.get("participation"):
            continue
        b = by_id.get(str(g.get("area")))
        if b is None:              # area removed or changed: the rules wait (no error, so the areas can still be saved)
            add("warning", tr("s_gesellschaft_s_bereich_fehlt") % g.get("area"))
            continue
        n, inside = b["name"], {a.uuid for a in b["leaves"]}
        if g.get("cycle") not in (None, "", "daily", "monthly"):
            add("error", tr("s_s_takt_unbekannt") % (n, g.get("cycle")))
        rs = parse_start(g.get("retroactive_from")) if g.get("retroactive_from") else ""
        if rs is None or (rs not in ("", "all") and rs > date.today()):
            add("error", tr("s_s_rueckwirkend_ungueltig") % (n, g["retroactive_from"]))
        for e in valuation.problems(g):              # its method: what it lacks to value the company
            add("error", tr("s_wert_verfahren_pruefen") % (tr("s_regel_beteiligung") % n, valuation.text(e)))
        targets = []
        if g.get("participation"):
            if b.get("share") is None and b["id"] not in given:           # (one given but wrong: named above, with the area)
                add("error", tr("s_s_anteil_fehlt") % (tr("s_regel_beteiligung") % n))
            a = ref(tr("s_regel_beteiligung") % n, g["participation"], want_offline=True, group_ok=False)
            cat(tr("s_regel_beteiligung") % n, g.get("category"), mm_categories.kept(g.get("category"), g.get("category_id")))
            if a is not None:
                targets.append(a)
                if roles.get(a.uuid) != "participations":
                    add("warning", tr("s_s_keine_position_beteiligungen") % (tr("s_regel_beteiligung") % n, a.name))
        for a in targets:
            if a.uuid in inside:
                add("error", tr("s_s_zielkonto_liegt_innerhalb_der") % ("%s: %s" % (n, a.name)))
            if a.uuid in used:
                add("error", tr("s_konto_s_mehrfach_ziel") % (a.path, used[a.uuid], n))
            used.setdefault(a.uuid, n)
    # account mirrors (a list of their own; any two accounts, at least one of them an offline account)
    with_stake = {a.uuid: b["name"] for g in config.get("companies") or [] if isinstance(g, dict) and g.get("participation")
                  for b in [by_id.get(str(g.get("area")))] if b for a in b["leaves"]}
    # the same pair twice counts once (said so); an account Kontor cannot book into in two mirrors: each of its bookings would
    # arrive twice, once in each mirror (one booked into is caught below: booked by two rules)
    pairs_seen, twice, in_mirrors = set(), set(), {}
    for m in [m for m in config.get("account_mirrors") or [] if isinstance(m, dict) and m.get("a") and m.get("b")]:
        ends = frozenset(str(m.get(f) or "").split("|")[0].strip() for f in ("a", "b"))
        if ends in pairs_seen and len(ends) == 2 and ends not in twice:          # said once per pair
            twice.add(ends)
            add("warning", tr("s_spiegel_doppelt") % (tr("s_regel_gegenkonto") % _acct_name(ledger, m["a"])))
        pairs_seen.add(ends)
    for i, m in enumerate(rules.mirrors(config)):          # only mirrors that book: the other side an offline account, no group, one currency
        try:
            a, q = ledger.resolve(m["a"]), ledger.resolve(m["b"])
        except KeyError:
            continue
        if a.uuid == q.uuid or a.group or q.group or (a.currency or "EUR").upper() != (q.currency or "EUR").upper():
            continue
        for x, y in ((a, q), (q, a)):
            if not ledger.writable(x.uuid, config) and ledger.writable(y.uuid, config):
                in_mirrors.setdefault(x.uuid, (x, set()))[1].add(i)
    for x, ix in in_mirrors.values():
        if len(ix) > 1:
            add("error", tr("s_spiegel_mehrfach") % (x.name, len(ix)))
    pre_mirror = set(used)
    for i, m in enumerate(rules.mirrors(config)):
        label = tr("s_regel_gegenkonto") % str(i + 1)
        cat(label, m.get("category"), mm_categories.kept(m.get("category"), m.get("category_id")))
        a = ref(label, m["a"], group_ok=False)
        q = ref(label, m["b"], group_ok=False)
        n = tr("s_regel_gegenkonto") % (a.name if a is not None else str(i + 1))
        rs = parse_start(m.get("from_date")) if m.get("from_date") else ""
        if rs is None or (rs not in ("", "all") and rs > date.today()):
            add("error", tr("s_s_rueckwirkend_ungueltig") % (n, m["from_date"]))
        if a is None or q is None:
            continue
        if a.uuid == q.uuid:
            add("error", tr("s_s_spiegel_selbst") % n)
            continue
        if (a.currency or "EUR").upper() != (q.currency or "EUR").upper():
            add("warning", tr("s_s_spiegel_waehrung") % n)
        if not (ledger.writable(a.uuid, config) or ledger.writable(q.uuid, config)):
            add("warning", tr("s_s_spiegel_kein_offline") % (n, a.name, q.name))
        # also booked by another rule (a participation, another mirror): every side Kontor books into
        for x in (x for x in (a, q) if ledger.writable(x.uuid, config)):
            if x.uuid in used:
                add("error", tr("s_konto_s_mehrfach_ziel") % (x.path, used[x.uuid], n))
            used.setdefault(x.uuid, n)
        for x in (a, q):
            if x.uuid in with_stake and roles.get(x.uuid) in rules.VALUE_OFF:
                add("warning", tr("s_s_doppelt_gezaehlt") % (with_stake[x.uuid], x.name))
    # counter bookings: into an offline account no loan or participation books (a mirror's side may be one: that is what they
    # are for), with the other side's IBANs -- each in one rule of an account only (else a payment gets two counter bookings),
    # none a loan of that account recognises too (booked twice)
    mirror_sides = set(used) - pre_mirror
    loan_ibans, loan_accs = [], {}
    for l in config.get("loans") or []:
        if not isinstance(l, dict) or l.get("active") is False:
            continue
        try:
            loan_accs.setdefault(ledger.resolve(str(l.get("loan_account") or "")).uuid, l.get("name") or "?")
        except KeyError:
            pass
        ib = (l.get("detection") or {}).get("counter_iban") or []
        for r in l.get("source_accounts") or []:
            try:
                su = ledger.resolve(r).uuid
            except KeyError:
                continue
            loan_ibans += [(su, rules.norm_iban(x), l.get("name") or "?") for x in ([ib] if isinstance(ib, str) else ib) if x]
    first_rule: Dict[tuple, int] = {}
    said: set = set()
    for i, c in enumerate(config.get("counter_bookings") or []):
        if not isinstance(c, dict):
            continue
        accs = rules.counter_accounts(c)
        if not accs or not c.get("target"):
            add("error", tr("s_gb_fehlt") % str(i + 1))
            continue
        named = str(c.get("name") or "").strip()
        label = tr("s_regel_gegenbuchung_name") % named if named else tr("s_regel_gegenbuchung") % str(i + 1)
        srcs = [x for x in (ref(label, a, group_ok=False) for a in accs) if x is not None]
        tgt = ref(label, c["target"], want_offline=True, group_ok=False)
        n = label if named else tr("s_regel_gegenbuchung") % (", ".join(x.name for x in srcs) if srcs else str(i + 1))
        rs = parse_start(c.get("from_date")) if c.get("from_date") else ""
        if rs is None or (rs not in ("", "all") and rs > date.today()):
            add("error", tr("s_s_rueckwirkend_ungueltig") % (n, c["from_date"]))
        cat(n, c.get("category"), mm_categories.kept(c.get("category"), c.get("category_id")))
        ib = c.get("ibans")
        ibans = [rules.norm_iban(x) for x in ([ib] if isinstance(ib, str) else ib if isinstance(ib, list) else []) if rules.norm_iban(x)]
        if not ibans:
            add("error", tr("s_gb_iban_fehlt") % n)
        for x in ibans:
            if not re.match(r"^[A-Z]{2}\d{2}[A-Z0-9]{10,30}$", x):
                add("error", tr("s_gb_keine_iban") % (n, x))
        if not srcs or tgt is None:
            continue
        if any(x.uuid == tgt.uuid for x in srcs):
            add("error", tr("s_gb_selbst") % n)
            continue
        if any((x.currency or "EUR").upper() != (tgt.currency or "EUR").upper() for x in srcs):
            add("warning", tr("s_gb_waehrung") % n)
        if tgt.uuid in used and tgt.uuid not in mirror_sides:
            add("error", tr("s_konto_s_mehrfach_ziel") % (tgt.path, used[tgt.uuid], n))
        elif tgt.uuid in loan_accs:
            add("error", tr("s_konto_s_mehrfach_ziel") % (tgt.path, loan_accs[tgt.uuid], n))
        ways = {"in": ("in",), "out": ("out",)}.get(c.get("direction"), ("in", "out"))
        for x in ibans:                                 # (each of its accounts: one IBAN of one way in two rules of an account is one too many)
            for src in srcs:
                for w in ways:
                    j = first_rule.setdefault((src.uuid, x, w), i)
                    if j != i and (i, x) not in said:
                        said.add((i, x))
                        add("error", tr("s_gb_ueberschneidung") % (n, x))
            for su, li, ln in loan_ibans:
                if any(su == src.uuid for src in srcs) and li == x and (i, x, ln) not in said:
                    said.add((i, x, ln))
                    add("warning", tr("s_gb_darlehen") % (n, x, ln))
    step = "accounts"
    for k, v in (bil.get("roles") or {}).items():
        if not k.startswith("_"):
            setting(tr("s_position_fuer"), k)
            if v not in ROLES:
                add("error", tr("s_unbekannte_position_s_fuer_s") % (v, k))
    for k, v in (bil.get("history_source") or {}).items():
        setting(tr("s_verlauf_fuer"), k, group_ok=False)
        if v not in ("transactions", "balances"):
            add("error", tr("s_unbekannte_verlaufsquelle_s_fuer_s") % (v, k))
    for k in (bil.get("hidden_accounts") or []) + (bil.get("always_show") or []):
        setting(tr("s_chk_bilanz_anzeige"), k)
    area_of = {a.uuid: b["id"] for b in bereiche for a in b["leaves"]}
    for g in bil.get("merged") or []:
        if not isinstance(g, dict):
            continue
        what = tr("s_chk_zusammengefasst") % g["name"] if g.get("name") else tr("s_chk_zusammengefasst_0")
        found = [a for a in (setting(what, r, group_ok=False) for r in g.get("accounts") or []) if a is not None and not a.group]
        # shown as one only within one area and one position: accounts of several stand apart (each part on its own)
        if len({(area_of.get(a.uuid), roles.get(a.uuid)) for a in found}) > 1:
            add("warning", tr("s_zusammengefasst_getrennt") % ", ".join(a.name for a in found))
    step = "properties"
    for im in config.get("real_estate") or []:
        n = im.get("name") or "?"
        if im.get("property_account"):
            ref(tr("s_chk_immobilie_objektkonto") % n, im["property_account"], group_ok=False)
        for ln, r in (im.get("loan_accounts") or {}).items():
            if r:
                ref(tr("s_chk_immobilie_darlehen") % (n, ln), r, group_ok=False)
        if im.get("area") and not any(b["id"] == im["area"] for b in bereiche):
            add("warning", tr("s_immobilie_s_bereich_s_existiert") % (n, im["area"]))
        if im.get("category") and categories and not mm_categories.known(categories, str(im["category"]).split("\\")[-1]):
            add("warning", tr("s_s_kategorie_s_existiert_nicht") % (tr("s_chk_immobilie") % n, str(im["category"]).split("\\")[-1]))      # (its own: a folder, mostly)
        for r in (im.get("accounts") or []) + (im.get("loans") or []):     # (deleted in MoneyMoney: its page says so, no finding)
            setting(tr("s_chk_investition_konto") % n, r, group_ok=False)
    for iv in config.get("investments") or []:
        n = iv.get("name") or "?"
        for r in (iv.get("accounts") or []) + (iv.get("loans") or []):
            setting(tr("s_chk_investition_konto") % n, r, group_ok=False)
        if iv.get("area") and not any(b["id"] == iv["area"] for b in bereiche):
            add("warning", tr("s_investition_bereich_fehlt") % (n, iv["area"]))
    step = "categories"
    kfc = config.get("cashflow", {}) or {}
    for k, v in (kfc.get("positions") or {}).items():      # a category gone in MoneyMoney: its entry is ignored (no finding)
        if v not in POS and v not in PURPOSES and v != "transfer":
            add("error", tr("s_kapitalfluss_zuordnung_s_s_unbekannt") % (k, v))
    for k, v in (kfc.get("category_to_account") or {}).items():
        if not k.startswith("_") and v != "external":        # "external": no account in MoneyMoney, for the whole category
            ref(tr("s_kapitalfluss_depot_fuer_s") % k, v, group_ok=False)
    # the account per recipient: gone, or no longer in that area -- Kontor's choice applies again (a note only)
    area_accs = {str(b["id"]): {a.uuid for a in b["leaves"]} for b in bereiche_for(ledger, config)} if ledger is not None else {}
    for area, m in (kfc.get("recipient_to_account") or {}).items():
        for k, v in (m or {}).items():
            if v == "external" or ledger is None:
                continue
            try:
                a = ledger.resolve(v)
            except KeyError as e:
                add("warning", "%s: %s" % (tr("s_kapitalfluss_ziel_fuer_s") % k, e.args[0] if e.args else e)); continue
            if area not in area_accs or a.uuid not in area_accs[area]:
                add("warning", tr("s_kapitalfluss_ziel_bereich") % (tr("s_kapitalfluss_ziel_fuer_s") % k, a.name))
    step = "tax"
    st = config.get("tax", {}) or {}
    for k, v in (st.get("property_loans") or {}).items():
        ref(tr("s_steuer_darlehen_fuer_objekt_s") % v, k)
    step = "receipts"
    bel = config.get("receipts", {}) or {}
    folder = os.path.expanduser(bel.get("folder") or DEFAULT_CONFIG["receipts"]["folder"])
    if os.path.isdir(folder) and not os.access(folder, os.W_OK):
        add("error", tr("s_belegordner_nicht_beschreibbar_s") % folder)
    step = "connect"
    for h in ledger.hints:
        add("hint", h)
    return out


# ---------------------------------------------------------------------------
# Lauf
# ---------------------------------------------------------------------------

def not_booked_entry(row: dict, key: str) -> dict:
    """An entry of "Don't book" (config not_book): the booking as it was shown, so the list can name it."""
    def num(v):
        try:
            return round(float(v), 2)
        except (TypeError, ValueError):
            return None
    out = {"key": key, "date": str(row.get("date") or "")[:10], "amount": num(row.get("amount")),
           "account": str(row.get("account_name") or row.get("account") or "")[:120], "kind": str(row.get("kind") or "")[:20],
           "text": rules.TAG_RE.sub("", str(row.get("text") or row.get("purpose") or "")).strip(" ·")[:200],
           "rule": str(row.get("rule") or "")[:120], "since": datetime.now().strftime("%Y-%m-%d %H:%M")}
    return {k: v for k, v in out.items() if v is not None}


def not_booked_known(key: str, ledger: Optional[Ledger]) -> dict:
    """What the key of a booking not to book says by itself: its account (by name, from the ledger), its kind and -- a value
    adjustment's, whose mark holds it -- its day. For an entry that holds nothing more (one turned down from a row the list
    showed only after your selection, "new", before such rows were kept as shown) and where no recalculation names it."""
    acc, _, tag = str(key or "").partition("|")
    m = re.fullmatch(r"#kontor-([a-z]+)-([A-Za-z0-9-]+)", tag)
    out: Dict[str, str] = {}
    if ledger is not None and acc in ledger.accounts:
        out["account"] = str(ledger.accounts[acc].name or "")[:120]
    if m and m.group(1) in made_file.KINDS:
        out["kind"] = made_file.KINDS[m.group(1)]
    d = re.match(r"(\d{4})(\d{2})(\d{2})-", m.group(2)) if m and m.group(1) == "wert" else None
    if d:
        try:
            out["date"] = date(int(d.group(1)), int(d.group(2)), int(d.group(3))).isoformat()
        except ValueError:
            pass
    return {k: v for k, v in out.items() if v}


def _plan_round(ledger: Ledger, config: dict, today: date, seen: "rules.Seen", hold: Optional[set] = None,
                edits: Optional[Dict[str, dict]] = None, auto: bool = False) -> "rules.RuleResult":
    """The rules once: hold = left out of this run (planned as not booked: what follows makes up for it, a loan's interest
    after it waits too), edits = your changes from the approval (planned as changed), auto = only what booking fully
    automatically books (what is new since the last check)."""
    return plan_all(ledger, config, today, set(hold or ()), edits, seen, auto)


def proposal_rows(ledger: Ledger, proposals: List[Proposal]) -> List[dict]:
    """Bookings waiting for approval, as the interface shows them."""
    return [{"kind": x.kind, "account": x.account_path, "account_name": ledger.accounts[x.account_uuid].name if x.account_uuid in ledger.accounts else "",
             "account_id": x.account_uuid, "key": x.key, "date": x.booking_date.isoformat(), "amount": x.amount, "text": x.purpose,
             "category": x.category, "category_id": x.category_id, "tag": x.tag, "rule": x.rule, "retroactive": x.retro, "counterparty": x.payee, "note": x.note, "pair": x.pair, "days": x.days}
            for x in proposals]


def plan_pending(ledger: Ledger, config: dict, state: dict, today: date, hold: Optional[set] = None,
                 edits: Optional[Dict[str, dict]] = None, waiting: Optional[List[str]] = None) -> List[dict]:
    """The approval list with your selection: what you leave out or change, and everything planned after it, recalculated
    (nothing is written). waiting receives the keys left out with what you left out (a loan's interest after it)."""
    lg = ledger.fork()
    seen = rules.Seen.from_state(state.get("seen"), lg, today)
    res = _plan_round(lg, config, today, seen, hold, edits)
    if waiting is not None:
        waiting.extend(res.waiting)
    return proposal_rows(lg, res.proposals)


def as_saved(config: dict) -> dict:
    """The settings without what only one run carries (rules.RUN_ONLY: "Heute buchen")."""
    if not any(isinstance(c, dict) and any(k in c for k in rules.RUN_ONLY) for c in config.get("companies") or []):
        return config
    return dict(config, companies=[{k: v for k, v in c.items() if k not in rules.RUN_ONLY} if isinstance(c, dict) else c
                                   for c in config["companies"]])


def plan_today(ledger: Ledger, config: dict, state: dict, area: str, today: date, soll: float) -> Tuple[int, dict]:
    """"Heute buchen" beside a company's booking frequency (monthly): what a run books for its participation at today's value
    (soll: the "Soll" the page showed -- only while it is still that): the value adjustments of this one rule, its month ends
    up to now and today, nothing else. What else waits in the company's accounts (a loan's interest, a mirrored booking, a
    company's it holds a participation in) is approved under Auto-Buchungen first, where it is shown -- until then nothing is
    booked here; so too where its own bookings carry a note (its rule not confirmed yet, something to check). Everything else
    is left out, as a run leaves out what is not approved -- the other companies' value adjustments as a whole
    (rules.HELD_KEY). Only if Kontor has not booked a value adjustment of today for it yet. Both in a copy of the settings
    (rules.RUN_ONLY: never saved; the approval list after the run is planned without them, as_saved).
    Returns (status, answer): 200 with "approve" (key -> the amount shown, for run_once) and "config" (the copy to run with),
    or "text" when there is nothing to book; otherwise the status and "error"."""
    cfg = copy.deepcopy(config)
    companies = [c for c in cfg.get("companies") or [] if isinstance(c, dict) and c.get("participation")]
    co = next((c for c in companies if str(c.get("area")) == area), None)
    if co is None:
        return 404, {"error": tr("s_heute_keine_beteiligung")}
    if co.get("cycle") != "monthly":                 # (daily books today anyway)
        return 409, {"error": tr("s_heute_nur_monatlich")}
    co[rules.TODAY_KEY] = today.isoformat()
    try:                                             # one of today you deleted in MoneyMoney or turned down: this click is newer
        mine = rules.bkey(ledger.resolve(co["participation"]).uuid, rules.value_tag_of(today))
        cfg["not_book"] = [x for x in cfg.get("not_book") or [] if not str(x.get("key")).startswith(mine)]
    except KeyError:
        pass
    try:
        # the accounts whose bookings move the company's value: its own, its participation account, and those of every
        # company whose participation account lies among them
        areas = {str(b["id"]): b for b in bereiche_for(ledger, cfg)}
        inside, todo, done = set(), [area], set()
        while todo:
            a = todo.pop()
            done.add(a)
            inside |= {x.uuid for x in (areas.get(a) or {}).get("leaves") or []}
            for c in companies:
                try:
                    held_in = ledger.resolve(c["participation"]).uuid
                except KeyError:
                    continue
                if str(c.get("area")) == area:
                    inside.add(held_in)
                if held_in in inside and str(c.get("area")) not in done:
                    todo.append(str(c.get("area")))
        for c in companies:
            if str(c.get("area")) not in done:
                c[rules.HELD_KEY] = True
        hold: set = set()
        for _ in range(8):                           # as a run leaves out what is not approved: until nothing depends on it
            led = ledger.fork()
            res = _plan_round(led, cfg, today, rules.Seen.from_state(state.get("seen"), led, today), hold)
            extra = {p.key for p in res.proposals if p.account_uuid not in inside} - hold
            if not extra:
                break
            hold |= extra
        else:                                        # (the run would not settle either: nothing written there)
            return 409, {"error": tr("s_heute_zu_viel")}
    except Exception as e:          # something unexpected in MoneyMoney or the rules: named, nothing booked
        log.warning("Booking today not planned (%s)", type(e).__name__)
        return 409, {"error": tr("s_regeln_fehler") % type(e).__name__}
    pv = next((p for p in res.preview if p.get("kind") == "participation" and str(p.get("area")) == area), None)
    if pv is None or pv.get("soll") is None:          # (the rules' notes on the page say why: no share, no offline account, another currency)
        return 409, {"error": tr("s_heute_siehe_hinweise")}
    if pv.get("booked_today"):
        return 409, {"error": tr("s_heute_schon_gebucht")}
    if abs(pv["soll"] - soll) >= 0.005:
        return 409, {"error": tr("s_heute_wert_anders") % shown_eur(pv["soll"]), "soll": pv["soll"]}
    mine = [p for p in res.proposals if p.account_uuid in inside]
    own = [p for p in mine if p.account_uuid == pv.get("target") and p.kind == "value" and rules.is_value_tag(p.tag)]
    if len(own) < len(mine):                         # what else waits there: approved where it is shown, not with this button
        return 409, {"error": trn("s_heute_erst_freigeben", len(mine) - len(own))}
    noted = next((p.note for p in own if p.note), "")
    if noted:
        return 409, {"error": tr("s_heute_hinweis") % noted}
    if not own:
        return 200, {"text": tr("s_heute_nichts")}
    return 200, {"approve": {p.key: {"shown": round(p.amount, 2)} for p in own}, "config": cfg}


def not_as_shown(p: Optional[Proposal], shown: dict) -> str:
    """Why a booking is not booked from the assistant's card ("": it waits exactly as the card showed it): Kontor wants it
    checked first (its note -- a rule of the assistant's you have not confirmed, a possible counterpart), or it no longer waits
    as shown -- gone, or another amount, day, counterparty, text or category (the account is part of its key)."""
    if p is None:
        return tr("s_ki_buchung_anders")
    if p.note:
        return p.note
    same = (abs(p.amount - float(shown.get("amount") or 0)) < 0.005 and p.booking_date.isoformat() == str(shown.get("date") or "")
            and p.payee == str(shown.get("counterparty") or "") and p.purpose == str(shown.get("text") or "")
            and (p.category or "") == str(shown.get("category") or ""))
    return "" if same else tr("s_ki_buchung_anders")


def apply_proposals(bridge: Bridge, ledger: Ledger, proposals: List[Proposal], made: Optional[List[Proposal]] = None,
                    config: Optional[dict] = None, progress: Optional[Callable[[str, int, int], None]] = None,
                    categories: Optional[List[dict]] = None, notes: Optional[List[str]] = None, tried: Optional[List[Proposal]] = None) -> int:
    """Writes the proposals: only new bookings (nothing existing is ever changed or deleted), only into offline accounts
    (Ledger.writable, checked again here for each one), each with Kontor's mark in its purpose and never one whose mark is
    in that account already. A category is passed only if MoneyMoney has it (categories: its list) -- otherwise the booking
    goes without one, so MoneyMoney's category tree is never touched. The bookings written go into made; one MoneyMoney refused
    or did not answer in time into tried -- it may have booked it all the same (its mark says so at the next read).
    progress("buchen", n, of) before each one."""
    done = 0
    present = rules.present_marks(ledger)                 # in MoneyMoney already (the last read)
    unknown: set = set()
    several: set = set()
    for pr in proposals:
        if progress:
            progress("buchen", done, len(proposals))
        acc = ledger.accounts.get(pr.account_uuid)
        if acc is None or acc.group or not ledger.writable(pr.account_uuid, config):
            raise MoneyMoneyError(tr("s_verweigert_s_ist_kein_manuell") % (acc.path if acc is not None else pr.account_path))
        amount = round(float(pr.amount), 2)
        # its mark as Kontor reads it back (a text of your own with something right behind {tag} makes another mark of it)
        if not pr.tag or pr.tag not in marks_in(pr.purpose or "") or not rules.TAG_RE.fullmatch(pr.tag):
            raise MoneyMoneyError(tr("s_verweigert_ohne_markierung") % acc.name)       # without its mark it could be made twice
        if amount != amount or abs(amount) > 1e10:
            raise MoneyMoneyError(tr("s_verweigert_betrag") % acc.name)
        if abs(amount) < 0.005 or (acc.uuid, pr.tag) in present:      # nothing to book, or there already (never twice)
            log.warning("Booking skipped: %s (%s)", "no amount" if abs(amount) < 0.005 else "its mark is in the account already", pr.kind)
            continue
        uid = mm_categories.kept(pr.category, pr.category_id)        # (which one its rule means: read as the check and the page read it)
        cat = mm_categories.booking_category(categories, pr.category, uid) if pr.category else None
        if pr.category and cat is None:                  # none such, or several it could be: without one, and said so -- never one of them
            (several if mm_categories.meant(categories, pr.category, uid)[1] else unknown).add(pr.category.lstrip("\\"))
        try:
            bridge.add_transaction(acc.uuid, pr.booking_date, pr.payee, amount, pr.purpose, cat)
        except MoneyMoneyError:
            pr.made = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            if tried is not None and not bridge.dry_run:
                tried.append(pr)
            raise
        pr.made = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        present.add((acc.uuid, pr.tag))
        if made is not None and not bridge.dry_run:
            made.append(pr)
        done += 1
        log.info("%s: %s booking", "BOOKED" if not bridge.dry_run else "DRY RUN", pr.kind)      # no amounts, payees or purposes in the log
    if unknown and notes is not None:
        notes.append(tr("s_kategorie_fehlt_ohne_gebucht") % ", ".join(sorted(unknown)))
    if several and notes is not None:
        notes.append(tr("s_kategorie_mehrfach_ohne_gebucht") % ", ".join(sorted(several)))
    return done


def by_hand_booking(ledger: Ledger, entry: dict, categories: Optional[List[dict]] = None, config: Optional[dict] = None) -> tuple:
    """A booking you typed in (Umsätze & Belege: "Buchung von Hand") as it goes to MoneyMoney -- (account, day, name, amount,
    purpose, category) -- or MoneyMoneyError when it is refused (nothing sent): only into an offline account (Ledger.writable on
    the state read right before), an amount, no Kontor mark in its texts (it would make it one of Kontor's: a booking by hand
    counts as one typed in MoneyMoney -- yours, categorized like any other), a category only one MoneyMoney has and takes, by
    its path (its tree is never touched)."""
    acc = ledger.accounts.get(str(entry.get("account") or ""))
    if acc is None:
        raise MoneyMoneyError(tr("s_hand_konto_fehlt"))
    if acc.group or not ledger.writable(acc.uuid, config):
        raise MoneyMoneyError(tr("s_verweigert_s_ist_kein_manuell") % acc.path)
    amount = round(float(entry["amount"]), 2)
    if amount != amount or abs(amount) < 0.005 or abs(amount) > 1e10:
        raise MoneyMoneyError(tr("s_verweigert_betrag") % acc.name)
    name, purpose = str(entry.get("name") or ""), str(entry.get("purpose") or "")
    if MARK in name.lower() or MARK in purpose.lower():
        raise MoneyMoneyError(tr("s_hand_markierung"))
    cat = None
    if entry.get("category"):                          # one of MoneyMoney's own (not a folder, not its "no category")
        idx = mm_categories.index(categories or [])
        if mm_categories.assignable(idx, mm_categories.resolve(idx, str(entry["category"]))) is not None:
            raise MoneyMoneyError(tr("s_hand_kategorie_fehlt") % entry["category"])
        cat = idx[norm_cat(mm_categories.resolve(idx, str(entry["category"])))]["mm_path"]       # as MoneyMoney writes it
    return acc.uuid, entry["date"], name, amount, purpose, cat


def write_by_hand(bridge: Bridge, ledger: Ledger, entry: dict, categories: Optional[List[dict]] = None,
                  config: Optional[dict] = None) -> None:
    """The booking by hand into MoneyMoney, after your click: checked here once more (by_hand_booking), only a new one, one
    attempt (mm_bridge: never again in another form). Nothing existing is changed or deleted."""
    bridge.add_transaction(*by_hand_booking(ledger, entry, categories, config))
    log.info("%s: 1 booking by hand", "BOOKED" if not bridge.dry_run else "DRY RUN")      # no amount, payee or purpose in the log


def budgets_from_categories(categories: List[dict]) -> Dict[str, float]:
    """Kategorie-Budgets aus MoneyMoney als Monatsbetrag je Pfad ('A / B')."""
    out: Dict[str, float] = {}
    for c in categories or []:
        b = c.get("budget")
        if not isinstance(b, dict) or not b.get("amount"):
            continue
        try:
            amt = float(b.get("amount") or 0.0)
        except (TypeError, ValueError):
            continue
        period = str(b.get("period") or "monthly").lower()
        monthly = amt / 12 if period.startswith("year") else amt / 3 if period.startswith("quart") else amt
        path = norm_cat(str(c.get("path") or c.get("name") or ""))
        if path and monthly:
            out[path] = round(monthly, 2)
    return out


def day_order(x: dict) -> tuple:
    """The list's order of transactions (reversed: newest first): by day; within a day a pending one after the booked ones (it is
    booked later -- MoneyMoney gives no time of day), then by MoneyMoney's id (the order it read them in)."""
    return (x["date"], x.get("booked_count") is False, x["id"])


def compact_transactions(ledger: Ledger, bereiche: List[dict], store: Optional[Store] = None, banks: Optional[set] = None) -> List[dict]:
    """Umsatzliste fuer Belege und Suche (ohne Gegen-IBAN). banks: Konten, bei denen eine Kategorie zaehlt ("braucht")."""
    ent_of: Dict[str, str] = {}
    for b in bereiche:
        for a in b["leaves"]:
            ent_of.setdefault(a.uuid, b["id"])
    out = []
    kat = categorize.load(store) if store is not None else categorize.empty()
    skip = categorize.transfers(ledger, ent_of)
    own = ledger.own_ibans()
    for t in ledger.txs:
        if t.account_uuid not in ent_of:
            continue
        path, q = categorize.effective(kat, t)
        row = {"id": t.id, "account": t.account_uuid, "account_name": ledger.accounts[t.account_uuid].name, "entity": ent_of[t.account_uuid],
               "date": t.booking_date.isoformat(), "amount": t.amount, "name": t.name[:80], "purpose": t.purpose[:140],
               "category": path, "source": q, "booked_count": t.booked, "checkmark": t.checkmark,
               "needs": categorize.needs_category(t, banks)}
        cur = (ledger.accounts[t.account_uuid].currency or "EUR").upper()
        if cur != "EUR":
            row["currency"] = cur                     # an account in another currency: its amounts are in it (never converted)
        if t.id > 0 and own_booking(t) and ledger.writable(t.account_uuid):
            row["kontor"] = True                      # a booking of Kontor's rules: its mark, in an account Kontor books into (never a bank's payment)
        if t.id in skip:
            row["transfer"] = True                    # between your accounts: counts as a transfer, no category needed
        else:
            p = own.get(t.counter_iban) if t.counter_iban else None
            if p is not None and ent_of.get(p) is not None and ent_of.get(p) != ent_of[t.account_uuid]:
                row["other_area"] = True           # to or from another of your areas (without a category: a contribution or withdrawal)
        out.append(row)
    out.sort(key=day_order, reverse=True)
    return out


def record_holdings(state: dict, portfolios: Dict[str, list], today: date) -> None:
    """Month-end values of the securities of each portfolio as Kontor sees them (overwritten during the month, like the
    portfolio values), for the breakdown of a portfolio in months the MoneyMoney history does not cover."""
    if not portfolios:
        return
    mk = month_key(today)
    snaps, names = state.setdefault("snapshots_sec", {}), state.setdefault("sec_names", {})
    for uuid, rows in portfolios.items():
        vals: Dict[str, float] = {}
        for p in rows or []:
            try:
                key = holding_key(str(p.get("name") or ""), str(p.get("isin") or ""))
                vals[key] = round(vals.get(key, 0.0) + float(p.get("marketValue") or p.get("amount") or 0), 2)
                names[key] = str(p.get("name") or "") or names.get(key, "")
            except (TypeError, ValueError, AttributeError):
                continue
        if vals:
            snaps.setdefault(mk, {})[uuid] = vals


def portfolio_summary(ledger: Ledger, bereiche: List[dict]) -> List[dict]:
    out = []
    ent_of = {a.uuid: b["name"] for b in bereiche for a in b["leaves"]}
    for uuid, rows in (getattr(ledger, "portfolios", {}) or {}).items():
        acc = ledger.accounts.get(uuid)
        if acc is None:
            continue
        pos = []
        for p in rows:
            try:
                pos.append({"name": str(p.get("name") or ""), "isin": str(p.get("isin") or ""), "quantity": float(p.get("quantity") or 0),
                            "price": float(p.get("marketPrice") or p.get("price") or 0), "value": float(p.get("marketValue") or p.get("amount") or 0),
                            "cost_basis": float(p.get("purchaseValue") or 0), "currency": str(p.get("currency") or acc.currency),
                            "asset_class": str(p.get("assetClass") or "")})
            except (TypeError, ValueError, AttributeError):
                continue
        pos.sort(key=lambda x: -x["value"])
        out.append({"account": uuid, "name": acc.name, "entity": ent_of.get(uuid, ""), "sum": round(sum(p["value"] for p in pos), 2),
                    "cost_basis": round(sum(p["cost_basis"] for p in pos), 2), "positions": pos, "currency": (acc.currency or "EUR").upper()})
    return out


# ---------------------------------------------------------------------------
# Immobilien
# ---------------------------------------------------------------------------

def immo_active(im: dict) -> Optional[dict]:
    kalks = im.get("calcs")
    kalks = [k for k in kalks if isinstance(k, dict)] if isinstance(kalks, list) else []
    if not kalks:
        return None
    return next((k for k in kalks if k.get("active")), kalks[0])


def own_partners(im: dict) -> bool:
    """Does its active calculation name partners of its own, not its area's (partners_from_area: false)?"""
    inputs = (immo_active(im) or {}).get("inputs")
    return isinstance(inputs, dict) and inputs.get("partners_from_area") is False


def property_inputs(config: dict, im: Optional[dict], inputs: Any) -> Any:
    """A calculation's inputs with the partners of its property's area, when that area is a partnership naming them (Konten &
    Regeln -> Bereiche) -- the list kept there only, every scenario of the property using it (realestate.mit_gesellschaftern)."""
    aid = str((im or {}).get("area") or "")
    area = next((b for b in config.get("areas") or [] if isinstance(b, dict) and aid and str(b.get("id")) == aid), None)
    return realestate.mit_gesellschaftern(inputs, area if area and area.get("form") in PARTNERSHIPS else None)


_calculations = kept.Results(200)


def calculated(inputs: Any, today: date) -> dict:
    """What a property's calculation gives (realestate.berechne) as the report and the planning read it -- worked out once for the
    same inputs, day and language: every report, every planning, every form for letting asks for all properties again."""
    def make() -> dict:
        res = realestate.berechne(inputs, today)
        got = {k: res[k] for k in ("figures", "years", "hints", "loan_names", "start")}
        got["series_data"] = realestate.planreihen(res)
        o = res["inputs"]                            # ... and what a property's account by year needs of it (property_years.py)
        got["partners"] = realestate.taxed_partners(o)
        got["utilities_month"] = realestate._f(o["rent"].get("utilities_month"))
        got["deductible_loans"] = [str(x.get("name")) for x in o["loans"] if x.get("deductible", True)]
        got["input_notes"] = dict(realestate.notizen(res["inputs"]))          # (where its inputs come from, as written beside them)
        return got
    return _calculations.get([inputs, today.isoformat(), i18n.lang()], make)


def calculated_loans(inputs: Any, today: date) -> dict:
    """The loans of the same calculation over time, as the hints and the deadlines read them (each asks for all properties again):
    {"figures", "years": [{"year", "loans"}], "months": [{"month", "loans"}]} -- worked out once, as calculated."""
    def make() -> dict:
        res = realestate.berechne(inputs, today)
        return {"figures": res["figures"], "years": [{"year": y["year"], "loans": y["loans"]} for y in res["years"]],
                "months": [{"month": m["month"], "loans": m["loans"]} for m in res["months"]]}
    return _calculations.get(["loans", inputs, today.isoformat(), i18n.lang()], make)


def forget_calculations() -> None:
    """The program is reset: nothing of its data stays in memory."""
    _calculations.clear()
    REGISTERS.clear()


def immo_results(config: dict, today: date) -> Dict[str, dict]:
    """id -> Ergebnis der aktiven Kalkulation je Immobilie (fuer Datensatz und Planung)."""
    out: Dict[str, dict] = {}
    for im in config.get("real_estate") or []:
        k = immo_active(im)
        if not k:
            continue
        try:
            res = calculated(property_inputs(config, im, k.get("inputs") or {}), today)
        except Exception as e:  # pragma: no cover - fehlerhafte Eingaben duerfen den Bericht nicht stoppen
            log.warning("Property %s: calculation failed (%s)", im.get("id"), type(e).__name__)
            out[str(im.get("id"))] = {"error": str(e)}
            continue
        out[str(im.get("id"))] = {"calc": k.get("id"), "name": k.get("name"), **res}
    return out


def immo_afa_map(config: dict, results: Dict[str, dict]) -> Dict[str, Dict[str, float]]:
    """Objektname (letzter Teil der Vermietungskategorie bzw. Name) -> {Jahr: AfA} aus den aktiven Kalkulationen."""
    out: Dict[str, Dict[str, float]] = {}
    for im in config.get("real_estate") or []:
        r = results.get(str(im.get("id")))
        if not r or "error" in r:
            continue
        obj = (norm_cat(im.get("category") or "").split(" / ")[-1] if im.get("category") else "") or str(im.get("name") or "")
        out[obj] = {str(j["year"]): j["depreciation"] for j in r["years"]}
    return out


def tax_with_parts(ledger: Ledger, config: dict, today: date, bereiche: List[dict], roles: Dict[str, str],
                   results: Dict[str, dict]) -> List[dict]:
    """The tax overview, and with it what each property's result is made of (property_years.from_tax) -- as a list: kept and copied
    as plain values (_cached, storage.plain_copy)."""
    forms: dict = {}
    out = build_tax(ledger, config, today, bereiche, roles, immo_afa_map(config, results), forms=forms)
    chosen = vat.rates(config)
    return [out, property_years.from_tax(forms, out, config, lambda *a: vat.rate_in(config, *a, chosen),
                                         lambda im: service_charges.settings(im.get("charges"))["cats"], lambda t: vat.beside_in(config, t))]


def property_accounts(ledger: Ledger, config: dict, datasets: Dict[str, dict], bereiche: List[dict], steuer: dict, objekte: Dict[str, dict],
                      results: Dict[str, dict], anlagen: List[dict], immobilien: List[dict], today: date) -> None:
    """Each property's account by year (property_years.account) into its entry of the dataset -- from the tax overview, its account
    and its calculation, as the report just built them. One that fails has none (its page says so), the report stands."""
    areas = {str(b["id"]): b for b in bereiche}
    as_set = {str(a.get("id")): a for a in config.get("areas") or [] if isinstance(a, dict)}
    tx_of: Dict[int, Tx] = {}
    money: Dict[str, dict] = {}
    from report import foreign_currency          # (as immo_soll_ist)
    fx = {u: a.name for u, a in ledger.accounts.items() if foreign_currency(a)}
    fx_paths = {(t.account_uuid, norm_cat(t.category_path)) for t in ledger.txs if t.account_uuid in fx and t.booked and t.category_path}

    def account_of(ref: Any) -> Optional[Account]:
        try:
            return ledger.resolve(str(ref)) if ref else None
        except KeyError:
            return None

    def foreign(im: dict) -> dict:
        """What of a property is kept in another currency: its loans, the accounts of its worth, accounts with bookings below it."""
        def of(*refs: Any) -> List[str]:
            return sorted({a.name for a in map(account_of, refs) if a is not None and a.uuid in fx})
        loans = of(*(im.get("loan_accounts") or {}).values(), *(im.get("loans") or []))
        worth = of(im.get("property_account"), *(im.get("accounts") or []))
        own = [norm_cat(str(c)) for c in [im.get("category")] + list(im.get("categories") or []) if c]
        return {"names": sorted({*loans, *worth, *(fx[u] for u, path in fx_paths if property_branch(path, own))}), "loans": loans,
                "unknown": ["debt"] * bool(loans) + ["value"] * bool(worth)}
    for im, entry in zip(config.get("real_estate") or [], immobilien):
        pid = str(im.get("id"))
        try:
            r = results.get(pid)
            res = r if r and "error" not in r else None
            inv = next((x for x in anlagen if x["kind"] == "property" and str(x.get("property")) == pid), None)
            aid = str((inv or {}).get("area") or im.get("area") or "")
            b, form = areas.get(aid), (as_set.get(aid) or {}).get("form")
            if b is not None and aid not in money:           # (the area's money to and from its partners, once for its properties)
                tx_of = tx_of or {t.id: t for t in ledger.txs}
                cf = (datasets.get(aid) or {}).get("cashflow") or {}
                money[aid] = property_years.partner_money(cf, cf.get("cf_ids") or {}, tx_of.get, [a.uuid for a in b["leaves"]])
            partners = res["partners"] if res else realestate.taxed_partners({"partners": realestate.gesellschafter(as_set.get(aid))}) if form in PARTNERSHIPS else None
            entry["account"] = property_years.account(
                im, inv, objekte.get(pid), res, today.isoformat(), partners or None, own_list=res is not None and own_partners(im),
                rate=res["figures"].get("tax_rate") if res else sum(p["share"] * p["rate"] for p in partners) if partners else None,
                vat=None if b is None else vat.settings(config, aid) is not None, money=money.get(aid),
                whole=sum(1 for x in anlagen if x.get("area") == aid) == 1 if form in PARTNERSHIPS else None,
                loan_accounts={n: getattr(account_of(ref), "name", None) for n, ref in (im.get("loan_accounts") or {}).items()},
                sold=investments.sold_in(steuer, pid, today), general=objekte[""]["general"].get(aid, 0.0), foreign=foreign(im) if fx else None,
                since=((datasets.get(aid) or {}).get("months") or [""])[0])
        except Exception:
            log.exception("Property %s: its account by year failed", pid)


def immo_for_plan(config: dict, bereich_id: str, results: Dict[str, dict]) -> List[dict]:
    """Kalkulationen eines Bereichs, die in die Planung uebernommen werden sollen."""
    out = []
    for im in config.get("real_estate") or []:
        if str(im.get("area") or "") != str(bereich_id) or not im.get("in_planning"):
            continue
        r = results.get(str(im.get("id")))
        if not r or "error" in r:
            continue
        out.append({"name": im.get("name"), "category": im.get("category") or "", "property_account": im.get("property_account"),
                    "loan_accounts": im.get("loan_accounts") or {}, "series_data": r["series_data"]})
    return out


def bookings_by_category(ledger: Ledger) -> Tuple[Dict[str, List[Tuple[int, Tx]]], Set[int]]:
    """({category, small letters: its booked transactions with their place in the ledger}, the years with a transaction) -- read
    once for all properties (immo_soll_ist), never the whole ledger for each year of each of them."""
    out: Dict[str, List[Tuple[int, Tx]]] = {}
    years: Set[int] = set()
    for i, t in enumerate(ledger.txs):
        years.add(t.booking_date.year)
        if t.booked:
            out.setdefault(norm_cat(t.category_path).lower(), []).append((i, t))
    return out, years


def beside_the_banks(ledger: Ledger, config: dict, roles: Dict[str, str]) -> Tuple[Dict[int, str], Set[int]]:
    """report.beside_the_bank of every area at once."""
    from report import beside_the_bank
    aside: Dict[int, str] = {}
    settled: Set[int] = set()
    for b in bereiche_for(ledger, config):
        a, s = beside_the_bank(ledger, config, b, roles)
        aside.update(a)
        settled |= s
    return aside, settled


def immo_soll_ist(ledger: Ledger, config: dict, im: dict, res: dict, roles: Dict[str, str], today: date,
                  read: Optional[Tuple[Dict[str, List[Tuple[int, Tx]]], Set[int]]] = None,
                  beside: Optional[Tuple[Dict[int, str], Set[int]]] = None) -> List[dict]:
    """Jahresvergleich Kalkulation (Soll) gegen MoneyMoney (Ist): Miete, Kosten, Zinsen, Restschuld. An account kept in another
    currency is in none of them (Kontor does not convert): its bookings are left out, a linked loan account of that kind leaves
    the remaining debt unknown (None) -- "foreign" names these accounts per year. Rent and costs without the VAT in them where the
    area files a return ("net"), as the calculation reckons them. read, beside: bookings_by_category and beside_the_banks, for several properties made once."""
    from report import foreign_currency          # imported here (as positions_overview does)
    fx = {u for u, a in ledger.accounts.items() if foreign_currency(a)}
    cat = norm_cat(im.get("category") or "").lower()
    loans: Dict[str, str] = {}
    for ln, ref in (im.get("loan_accounts") or {}).items():
        try:
            loans[ln] = ledger.resolve(ref).uuid
        except KeyError:
            pass
    by_cat, booked_years = read or bookings_by_category(ledger)
    years = sorted({j["year"] for j in res.get("years", [])} & booked_years)
    out = []
    cost_words = [w.lower() for w in COST_WORDS]
    mine: Dict[int, List[Tx]] = {}                       # year -> its bookings below the property's category, in the ledger's order
    said = reader(config)
    own = [c for c in [cat] + [norm_cat(c).lower() for c in im.get("categories") or [] if isinstance(c, str)] if c]      # (its category, its further ones)
    if own:
        for _, t in sorted((x for c, xs in by_cat.items() if any(c == o or c.startswith(o + " / ") for o in own) for x in xs), key=lambda x: x[0]):
            mine.setdefault(t.booking_date.year, []).append(t)
    on_loan: Set[int] = set()                            # the bookings in them
    charged: Dict[str, Dict[int, List[float]]] = {}      # loan account -> year -> its interest and fees
    ends: Dict[str, Dict[str, float]] = {}               # loan account -> its balance at the end of each year
    for u in {u for u in loans.values() if u not in fx}:
        got = charged[u] = {}
        for t in ledger.transactions(u):
            if any(w in t.text.lower() for w in cost_words):
                got.setdefault(t.booking_date.year, []).append(t.amount)
                on_loan.add(t.id)
        ends[u] = ledger.month_end_balances(u, [(y, 12) for y in years if y < today.year])
    area = str(im.get("area") or "")
    net = bool(area) and vat.settings(config, area) is not None
    is_transfer = transfer_check(config)                 # a transfer below the property's category ("Umbuchung (Objekt)"): no rent, no cost
    partners = shareholder_ids(ledger, roles)
    chosen = vat.rates(config) if net else None
    aside, settled = beside or beside_the_banks(ledger, config, roles)      # (what a partner paid for it, and what only gave him his money back)
    for y in years:
        soll = next(j for j in res["years"] if j["year"] == y)
        miete = kosten = zins_cat = 0.0
        left: Set[str] = set()                          # accounts in another currency left out of this year
        for t in mine.get(y, ()):
            if roles.get(t.account_uuid) in ASSET_ROLES and not (t.account_uuid in partners and t.id in aside):
                continue                                 # (its value written up or down, or the other side of a payment: no rent, no cost)
            if t.id in settled or (roles.get(t.account_uuid) in ("liabilities", "receivables") and t.id not in aside):
                continue
            if t.id in on_loan:                          # (interest booked on the loan's account with a category, too: once, below)
                continue
            # (read below the property's category, as the cash flow: its purchase and sale -- an investment --, a deposit
            # owed back, its loan's repayment, its VAT and its partners' money are no rent and no costs; interest booked
            # by category is its interest)
            full = norm_cat(t.category_path)
            low = full.lower()
            part = property_part(said(full), full[:len(cat)] if cat and (low == cat or low.startswith(cat + " / ")) else True, t.amount > 0)
            if part == "interest" and t.account_uuid not in fx:
                zins_cat += t.amount
                continue
            if part:
                continue
            if is_transfer(t.category_path):
                continue                                 # a transfer below the property's category ("Umbuchung (Objekt)"): no rent, no costs either
            if t.account_uuid in fx:
                left.add(ledger.accounts[t.account_uuid].name)
                continue
            amount = vat.net_in(config, area, t, full, t.amount > 0, chosen) if net else t.amount
            if t.amount > 0:
                miete += amount
            else:
                kosten += amount
        zins = zins_cat
        rest = 0.0
        for ln, u in loans.items():
            if u in fx:
                left.add(ledger.accounts[u].name)
                continue
            for amount in charged[u].get(y, ()):
                zins += amount
            # (a group without an account in it: nothing owed)
            rest += ends[u].get("%04d-12" % y, 0.0) if y < today.year else ledger.accounts[u].balance
        out.append({"year": y, "rent_target": soll["rent"], "rent_actual": round(miete, 2), "costs_target": soll["costs"] + soll["reserve"],
                    "costs_actual": round(kosten, 2), "interest_target": soll["interest"], "interest_actual": round(zins, 2),
                    # the debt as the calculation counts it: what is owed, above zero (the loan accounts stand below zero)
                    "remaining_debt_target": soll["remaining_debt"],
                    "remaining_debt_actual": round(-rest, 2) if loans and not any(u in fx for u in loans.values()) else None,
                    "foreign": sorted(left), "net": net})
    return out




def _kat_sig(store: Store, ledger: Ledger, categories: Optional[List[dict]]) -> tuple:
    # (_cat_rev: a category Kontor entered or took back in MoneyMoney since, put on this state -- mm_categories.apply_to_ledger)
    return (store.stamp(categorize.FILE), len(categories or []), getattr(ledger, "_cat_rev", 0))


def prepare_categories(store: Store, ledger: Ledger, config: dict, categories: Optional[List[dict]],
                       progress: Optional[Callable[[float, str], None]] = None) -> dict:
    """The categories on the ledger: MoneyMoney's, on top only your assignments that wait to be written there; the patterns
    for the suggestions learned (_prepare_categories). Nothing changed since the last time (the same state from MoneyMoney, the
    same categories file)? Then nothing is done."""
    cached = getattr(ledger, "_kat_cache", None)
    if cached and cached[0] == _kat_sig(store, ledger, categories):
        return cached[1]
    kat = _prepare_categories(store, ledger, config, categories, progress or (lambda f, t: None))
    ledger._kat_cache = (_kat_sig(store, ledger, categories), kat)
    return kat


def account_deleted(ledger: Ledger, r) -> bool:
    """A reference "id | name" whose account is gone in MoneyMoney (the id unknown, the name not found either). A name alone
    that is unknown or ambiguous is not that: it stays a finding."""
    head = str(r or "").split("|", 1)[0].strip()
    if not UUID_RE.match(head) or head.lower() in {u.lower() for u in ledger.accounts}:
        return False
    try:
        ledger.resolve(str(r))
        return False
    except KeyError:
        return True


def prune_account_settings(config: dict, ledger: Optional[Ledger]) -> dict:
    """Settings kept per account (position, history, shown/hidden) of accounts that no longer exist in MoneyMoney
    are dropped -- nothing you could correct, and they must not stand in the way of saving something else."""
    if ledger is None or not ledger.accounts:
        return config
    cfg = copy.deepcopy(config)
    bil = cfg.get("balance")
    if not isinstance(bil, dict):
        return cfg

    def known(r) -> bool:
        return not account_deleted(ledger, r)
    merged = [g for g in bil.get("merged") or [] if isinstance(g, dict) and isinstance(g.get("accounts"), list)]
    refs = [k for key in ("roles", "history_source") if isinstance(bil.get(key), dict) for k in bil[key] if not str(k).startswith("_")] \
        + [r for key in ("hidden_accounts", "always_show") if isinstance(bil.get(key), list) for r in bil[key]] \
        + [r for g in merged for r in g["accounts"]]
    lost = len({str(r).split("|")[0].strip() for r in refs if not known(r)})
    if lost > max(3, len({str(r).split("|")[0].strip() for r in refs}) // 2):     # other accounts altogether (another database open): nothing is dropped
        return config
    for key in ("roles", "history_source"):
        if isinstance(bil.get(key), dict):
            bil[key] = {k: v for k, v in bil[key].items() if str(k).startswith("_") or known(k)}
    for key in ("hidden_accounts", "always_show"):
        if isinstance(bil.get(key), list):
            bil[key] = [r for r in bil[key] if known(r)]
    if "merged" in bil:                 # a combination keeps the accounts still there (none left: it goes)
        bil["merged"] = [g for g in (dict(g, accounts=[r for r in g["accounts"] if known(r)]) for g in merged) if g["accounts"]]
    return cfg


def merged_groups(config: dict, ledger: Optional[Ledger]) -> List[dict]:
    """The combinations of accounts (Konten & Regeln -> Konten: balance.merged) with their accounts' ids, as the report shows
    them (report.merged_accounts): [{"id", "name", "members": [uuid, ...]}]. An account not found (deleted in MoneyMoney) or
    a group of accounts is left out; without MoneyMoney read, the id of each reference counts."""
    out: List[dict] = []
    for g in (config.get("balance") or {}).get("merged") or []:
        if not isinstance(g, dict):
            continue
        members: List[str] = []
        for r in g.get("accounts") or []:
            if not isinstance(r, str):
                continue
            if ledger is None:
                u = r.split("|")[0].strip()
            else:
                try:
                    a = ledger.resolve(r)
                except KeyError:
                    continue
                u = "" if a.group else a.uuid
            if u and u not in members:
                members.append(u)
        if members:
            out.append({"id": str(g.get("id") or ""), "name": str(g.get("name") or ""), "members": members})
    return out


# a category (or one above it) with one of these names is income while it has no bookings (positions_overview: its proposal)


# What a category of an investment (a property, an equity stake) can be for -- one table for the menu under Cashflow-Positionen and
# for the recommended categories there, so that the two never differ (tests: CoarseIsEnough, Positions). The three of INVESTMENT_BASE
# are the folders a tree needs below an investment -- what it brings, what it costs, its purchase and sale -- and enough for every
# figure, whatever MoneyMoney's categories are called, however fine or coarse they are: (the key of its texts kb_<key>, what it
# counts as for a property, for any other investment). The finer ones say more only where a form or a statement has a line of its
# own (the form for letting, the service charges, what is written off) -- never needed: without one Kontor reads it from the
# category's name, else it stands in the general line there. Interest is one of its costs (in the cash flow under financing, the
# sum the same); INVESTMENT_LOAN only for a loan without an account: its repayment is no cost, so that one needs a category of its own.
INVESTMENT_BASE = (("inv_income", "rental", "capital_income"), ("inv_costs", "property_costs", "other_expenses"), ("inv_price", "invested", "invested"))
INVESTMENT_FINER = (("inv_income", ("rent", "advances_in", "settle")), ("inv_costs", ("hoa", "upkeep", "reserve", "inventory", "running")),
                    ("inv_price", ("purchase_price", "purchase_costs", "improvement", "sale", "sale_costs")))
INVESTMENT_LOAN = ("loan_interest", "repayment")
INVESTMENT_OTHER = ("vat", "deposit", "partners", "value", "saving", "transfer", "ignore")


def investment_menu(is_property: bool) -> dict:
    """The choices for a category of a property (or of another investment): {"base": [[key, value]], "finer": [[key, [values]]],
    "loan": [values], "other": [values]} -- an equity stake has no finer income or costs (those are a property's), and every general
    position besides."""
    return {"base": [[k, a if is_property else b] for k, a, b in INVESTMENT_BASE],
            "finer": [[k, list(vs)] for k, vs in INVESTMENT_FINER if is_property or k == "inv_price"], "loan": list(INVESTMENT_LOAN),
            "other": list(INVESTMENT_OTHER) if is_property else ["value", "transfer", "ignore"]}


def shown_reading(reads: Optional[str], rel: str, is_property: bool) -> Optional[str]:
    """What Kontor reads from the name of an investment's category, as its menu names it: rent only where the name says rent -- any
    other income is the property's income (the cash flow counts both in its row; the form for letting reads the name), its costs
    its costs. Another investment's: None where the name says nothing (its position as for any category)."""
    if reads not in ("rent", "running"):
        return reads
    if not is_property:
        return None
    from rental_form import RENTED
    from report import fold_text
    return "property_costs" if reads == "running" else "rent" if RENTED.search(fold_text(rel)) else "rental"


def positions_overview(ledger: Ledger, config: dict, categories: List[dict], today: date) -> dict:
    """Kategorien -> Cashflow-Positionen: each of MoneyMoney's categories (in its order), also those without bookings yet -- a
    position can be chosen before the first one; those with bookings in your areas only that MoneyMoney no longer lists after
    them: bookings, sum of the last 12 months (also apart: what came in, what went out -- each booking by its sign), Kontor's
    proposal, what you chose, the property it belongs to, the account saving goes into, transfer category."""
    from report import called, categories_beside, category_totals, foreign_currency, form_positions, further_categories, investment_branches, investment_position, POSITIONS, propose_position, read_for, read_in, value_change
    from report import STRUCTURAL, below, fold_text, levels_below, names_kept, says_itself
    config = with_property_categories(config, ledger)
    bereiche = bereiche_for(ledger, config)
    keep = {a.uuid for b in bereiche for a in b["leaves"]}
    firm = {a.uuid for b in bereiche if b.get("kind") == "company" for a in b["leaves"]}
    since = (today.replace(day=28) if today.month == 2 and today.day == 29 else today).replace(year=today.year - 1) + timedelta(days=1)
    count: Counter = Counter()
    in_firm: Counter = Counter()                          # bookings in a company's accounts (its names for the positions)
    year_in: Counter = Counter()                          # the last 12 months in cents: what came in, what went out (each booking by its sign)
    year_out: Counter = Counter()
    on_banks: Set[str] = set()                            # the categories with a booking elsewhere than in an asset's account
    roles_all = account_roles(ledger, config)
    for t in ledger.txs:
        p = norm_cat(t.category_path)
        if t.booked and p and p not in categorize.STANDARD and t.account_uuid in keep:
            count[p] += 1
            if roles_all.get(t.account_uuid) not in ASSET_ROLES:
                on_banks.add(p)
            if t.account_uuid in firm:
                in_firm[p] += 1
            if since <= t.booking_date <= today and not foreign_currency(ledger.accounts[t.account_uuid]):
                c = int(round(t.amount * 100))            # (in euros: an account in another currency is not converted)
                (year_in if c > 0 else year_out)[p] += c
    # all its bookings: which side a category below an investment is on
    ever: Dict[str, float] = defaultdict(float, {p: v for p, v in category_totals(ledger, keep, roles_all).items() if p in count})
    used = set()
    for p in count:
        parts = p.split(" / ")
        used.update(" / ".join(parts[:i]) for i in range(1, len(parts) + 1))
    mm = [c for c in categories or [] if not c.get("default")]
    order = [p for p in (norm_cat(str(c.get("path") or c.get("name") or "")) for c in mm) if p and p not in categorize.STANDARD]
    folder = {norm_cat(str(c.get("path") or c.get("name") or "")) for c in mm if c.get("group")}
    ids: Dict[str, List[str]] = defaultdict(list)        # (two of one name in one folder: one row, both looked at with it)
    for u, p in _category_ids(mm).items():
        ids[p].append(u)
    paths = list(dict.fromkeys(order)) + sorted(used - set(order))
    above = {" / ".join(q.split(" / ")[:i]) for q in paths for i in range(1, q.count(" / ") + 1)}     # those with categories below
    only_firms = bool(bereiche) and all(b.get("kind") == "company" for b in bereiche)

    def lean(p: str) -> Tuple[bool, bool]:
        """A category without bookings: in or out, and mostly a company's -- as the nearest category above it with bookings;
        without one, in when it or a category above it is named for income ("Einnahmen"), else out."""
        parts = p.split(" / ")
        for i in range(len(parts) - 1, 0, -1):
            up = " / ".join(parts[:i])
            sub = [q for q in count if q == up or q.startswith(up + " / ")]
            if sub:
                return sum(ever[q] for q in sub) > 0, 2 * sum(in_firm[q] for q in sub) > sum(count[q] for q in sub)
        return any(fold_text(x).strip() in INCOME_NAMES for x in parts), only_firms
    # the direction of a category counts within each area, as in the cash flow ("Gehalt": income for you, an expense of your
    # company): the proposal of the area with the most bookings first, those of the others after it
    per_area = []
    for b in bereiche:
        accs = {a.uuid for a in b["leaves"]}
        n = Counter(norm_cat(t.category_path) for t in ledger.txs if t.booked and t.category_path and t.account_uuid in accs)
        per_area.append((category_totals(ledger, accs, roles_all), n, b.get("kind") == "company", area_form(b), investment_branches(config, str(b.get("id") or ""))))

    objekte = {norm_cat(str(im.get("category"))): str(im.get("name") or "") for im in config.get("real_estate") or []
               if isinstance(im, dict) and im.get("category")}
    further, beside = further_categories(config), categories_beside(config)
    said = reader(config)
    in_prop = lambda p: property_branch(p, objekte)          # (its branch: only the levels below it are read)
    as_prop = lambda p: in_prop(p) or bool(property_branch(p, further))      # (... or one of its further ones, read whole)
    only_worth = lambda p: p in count and p not in on_banks and value_change(said(p))      # ("Wertanpassung" in its account: a change in value, wherever the category lies)

    def proposals(p: str) -> List[str]:
        if by_name(p):
            return ["transfer"]
        if only_worth(p):
            return ["saving"]
        c: Counter = Counter()
        for tot, n, firm_area, form, inv_area in per_area:
            if n.get(p):
                income = tot.get(p, 0.0) > 0
                b = in_prop(p) or property_branch(p, inv_area)
                got = investment_position(called(p, config, b), b, income, firm_area, form) if not in_prop(p) else None      # (as the cash flow: classify.place)
                c[got or propose_position(called(p, config, b), income, firm_area, form, as_prop(p))] += n[p]
        return [k for k, _ in c.most_common()]

    def forms_of(sub: List[str]) -> List[str]:
        """The legal forms of the areas a category (or one below it) has bookings in ("company": a company's not set) -- the
        positions offered for it are what they can have."""
        return sorted({form or ("company" if firm_area else "private") for _, n, firm_area, form, _ in per_area if any(n.get(q) for q in sub)})
    kf = config.get("cashflow") or {}
    names_only = dict(config, cashflow=dict(kf, positions={}))
    by_name = transfer_check(names_only)                 # a transfer category by its name (Kontor's "proposal")
    konto = {norm_cat(k): v for k, v in (kf.get("category_to_account") or {}).items()}
    # the branches of your investments, named as investments.build counts them (the first that names one): a property's category
    # and its further ones, then the categories of an investment you set up, then a category whose target account is an equity stake
    anlagen: Dict[str, str] = {}
    for c, ref in konto.items():
        try:
            a = ledger.resolve(str(ref)) if ref and ref != "external" else None
        except KeyError:
            a = None
        if a is not None and roles_all.get(a.uuid) == "participations":
            anlagen[c] = a.name
    named = [(im, [im.get("category")] + list(im.get("categories") or [])) for im in config.get("real_estate") or [] if isinstance(im, dict)] \
        + [(iv, list(iv.get("categories") or [])) for iv in config.get("investments") or [] if isinstance(iv, dict)]
    for x, cats in reversed(named):                      # (backwards: the first that names one keeps it)
        for c in cats:
            if isinstance(c, str) and norm_cat(c):
                anlagen[norm_cat(c)] = str(x.get("name") or "")
    mine, rules, main = my_choices(config), ruling(config), _main_branches(config)
    area_of = {a.uuid: str(b["id"]) for b in bereiche for a in b["leaves"]}
    mixed = {m["path"]: m for m in mixed_categories(ledger, config, bereiche, bank_accounts(account_roles(ledger, config)),
                                                    categorize.transfers(ledger, area_of), assign_skipped(config, bereiche), assign_period(config))}
    out = []
    for p in paths:
        sub = [q for q in count if q == p or q.startswith(p + " / ")]
        branch = in_prop(p)
        obj = objekte[branch] if branch else beside.get(property_branch(p, beside))
        buy = purchase_kind(said(p), branch or read_in(p, config, *(area[4] for area in per_area)) or bool(property_branch(p, further)))
        inv = [c for c in anlagen if p == c or p.startswith(c + " / ")]
        by, top = rules(p), property_branch(p, main)
        side_by = "" if top else property_branch(p, further)          # (a property's category beside its own: itself a folder of it, no branch)
        # (only its default: income or a cost chosen for an investment's whole branch, or for a folder in it above a level that
        # names its loan, its purchase, its VAT -- these say themselves; report.ruling)
        default = by != p and bool(top or side_by) and rules.default(p)
        also: List[str] = []
        company = 2 * sum(in_firm[q] for q in sub) > sum(count[q] for q in sub)
        if count.get(p):
            prop, also = (proposals(p) + [""])[0], proposals(p)[1:]
        elif sub or p in above:     # only a folder for others: what they get, if it is the same for all ("" = differs, or none yet)
            props = {(proposals(q) + [""])[0] for q in sub if count.get(q)}
            prop = props.pop() if len(props) == 1 else ""
        else:                       # no bookings yet: by its name, in or out as the category above it (lean)
            income, company = lean(p)
            prop = "transfer" if by_name(p) else propose_position(called(p, config), income, company, "", as_prop(p))     # (no area: no legal form)
        out.append({"path": p, "ids": ids.get(p, []), "name": p.split(" / ")[-1], "depth": p.count(" / "), "count": count.get(p, 0),
                    "count_all": sum(count[q] for q in sub), "sum_12m": sum(year_in[q] + year_out[q] for q in sub) / 100,
                    "in_12m": sum(year_in[q] for q in sub) / 100, "out_12m": sum(year_out[q] for q in sub) / 100,
                    "proposal": prop, "proposal_also": also, "purchase": bool(buy), "forms": forms_of(sub),
                    "buy": buy, "investment": anlagen[max(inv, key=len)] if inv else None, "investment_root": p in anlagen,
                    "side": "in" if sum(ever.get(q, 0.0) for q in (sub if not count.get(p) else [p])) > 0 else "out",
                    # own: chosen for it (kept, without effect while a group above it has one: "by"); counts: the choice that counts for
                    # it; branch_levels: how many levels the branch of its investment has (0: in none) -- what the page needs to say so itself
                    "own": mine.get(p), "by": "" if by == p or default else by, "counts": None if default and branch else mine.get(by),
                    "branch_levels": len(top.split(" / ")) if top else side_by.count(" / ") if side_by else 0, "account": konto.get(p) or "", "property_name": obj, "branch": branch or "",
                    "reads": None,
                    "company": company, "group": p in folder})
        if not sub and p not in above:  # no bookings yet: its side as its proposal's (lean)
            out[-1]["side"] = "in" if income else "out"
        if (branch or inv) and p != branch and p not in above and not only_worth(p):      # what Kontor reads from an investment's category by its name (its proposal there)
            b = branch or side_by or max(inv, key=len, default="")
            out[-1]["reads"] = shown_reading(read_for(p, names_only, out[-1]["side"] == "in", company), (below(said(p), b) if b else None) or said(p), bool(obj))
            # a position chosen for a folder is the default in it: a level there that names its loan, its purchase, its VAT counts as
            # that (report.position_of) -- per folder above it (by its number of levels) what the levels below that one say, if so
            parts, gets_in = p.split(" / "), out[-1]["side"] == "in"
            for i in range(len(b.split(" / ")) + 1 if branch else 1, len(parts)):      # (a property's branch and above: its levels say it anyway)
                folder, inner = " / ".join(parts[:i]), i > len(b.split(" / ")) - bool(side_by)
                read = b + " / " + levels_below(p, folder, b, names_kept(config))
                pos = propose_position(read, gets_in, company, "", b) if branch or side_by else investment_position(read, b, gets_in, company, "")
                # (in the branch: the levels report.ruling leaves to themselves -- the page must not lock them; an equity stake's that
                # names nothing Kontor counts apart keeps the folder's: "")
                if says_itself(p, folder, b, names_kept(config)) if inner else pos in STRUCTURAL:
                    out[-1].setdefault("deep", {})[str(i)] = (shown_reading(read_for(read, names_only, gets_in, company), below(read, b) or read, bool(obj)) or pos or "") if branch or pos in STRUCTURAL else ""
            if default and (out[-1].get("deep") or {}).get(str(by.count(" / ") + 1)):      # (the default it does not take: it says itself)
                out[-1]["counts"] = None
        if p in mixed:                  # payments that stand out from the rest (a purchase beside the rent?): a hint
            out[-1]["mixed"] = {"ids": mixed[p]["ids"], "sum": mixed[p]["sum"]}
    return {"categories": out, "positions": [[k, sec] for k, sec, _ in POSITIONS], "purposes": {k: pos for k, (pos, _) in PURPOSES.items()}, "fits": form_positions(),
            "investment_menu": {"property": investment_menu(True), "other": investment_menu(False)},
            "since": since.isoformat(), "today": today.isoformat(),          # the last 12 months (a click lists the same days)
            "transfer": list(kf.get("transfer_categories") or ["Umbuchung"]),
            "kinds": sorted({b.get("kind") or "private" for b in bereiche})}


def save_positions(config: dict, body: dict, ledger: Optional[Ledger]) -> dict:
    """The settings with your positions (Kategorien -> Cashflow-Positionen): {path: position | "transfer" | "" (Kontor's
    proposal)}, the account saving of a category goes into {path: account | "external" (none in MoneyMoney)}. Only the
    categories sent change. "confirmed": true
    marks the positions as taken over as they stand -- Kontor's proposals included (the setup's step is done then)."""
    cfg = copy.deepcopy(config)
    kf = cfg.setdefault("cashflow", {})
    pos = {norm_cat(k): v for k, v in (kf.get("positions") or {}).items()}
    acc = {norm_cat(k): v for k, v in (kf.get("category_to_account") or {}).items()}
    for f in ("positions", "accounts"):                 # each a table category -> a text (or nothing: Kontor's)
        got = body.get(f)
        if got is not None and (not isinstance(got, dict) or not all(isinstance(v, (str, type(None))) for v in got.values())):
            raise ValueError(f)
    for k, v in (body.get("positions") or {}).items():
        p = norm_cat(str(k))
        if not p:
            continue
        if v not in POS and v not in PURPOSES and v not in ("", None, "transfer"):
            raise ValueError(tr("s_kapitalfluss_zuordnung_s_s_unbekannt") % (p, v))
        pos.pop(p, None)
        if v:
            pos[p] = v
    for k, v in (body.get("accounts") or {}).items():
        p = norm_cat(str(k))
        if not p:
            continue
        acc.pop(p, None)
        if v:
            if v != "external" and ledger is not None:
                ledger.resolve(str(v))          # KeyError: unknown account
            acc[p] = str(v)
    kf["positions"], kf["category_to_account"] = pos, acc
    # payments you confirmed as belonging to their category (no more "mixed?" for them); the newest 5000 kept
    ok_new = body.get("mixed_ok")
    if ok_new is not None:
        if not isinstance(ok_new, list) or not all(isinstance(i, int) and not isinstance(i, bool) for i in ok_new):
            raise ValueError("mixed_ok")
        have = [int(i) for i in (kf.get("mixed_ok") or []) if isinstance(i, int)]
        kf["mixed_ok"] = (have + [i for i in ok_new if i not in set(have)])[-5000:]
    # the account saving goes into, per area and recipient: {area: {recipient: account | "external" | "" (Kontor's)}}
    emp = {a: dict(m) for a, m in (kf.get("recipient_to_account") or {}).items() if isinstance(m, dict)}
    sent = body.get("recipient", {})
    if not isinstance(sent, dict):
        raise ValueError("recipient")
    for area, m in sent.items():
        if not isinstance(m, dict):
            raise ValueError("recipient")
        mine = emp.setdefault(str(area), {})
        for k, v in m.items():
            if not isinstance(k, str) or not k or len(k) > 120 or not isinstance(v, (str, type(None))):
                raise ValueError("recipient")
            mine.pop(k, None)
            if v:
                if v != "external" and ledger is not None:
                    ledger.resolve(v)           # KeyError: unknown account
                mine[k] = v
    kf["recipient_to_account"] = {a: m for a, m in emp.items() if m}
    if body.get("confirmed") is True:
        kf["positions_confirmed"] = True
    return cfg


def bank_accounts(roles: Dict[str, str]) -> set:
    """The accounts a category matters for (cash flow, tax): those with the position "liquidity"."""
    return {u for u, r in roles.items() if r == "cash"}


def _prepare_categories(store: Store, ledger: Ledger, config: dict, categories: Optional[List[dict]],
                        step: Callable[[float, str], None]) -> dict:
    """Categories are MoneyMoney's; on top only what you assigned and what waits to be written there. The patterns for the
    suggestions are learned at the full read (daily)."""
    categorize.set_standard(categories)
    kat = categorize.load(store)
    base = categorize.digest(kat)
    changed = False
    if not getattr(ledger, "incremental", False) or not kat.get("learned_at"):
        categorize.learn(kat, ledger, progress=lambda f: step(0.8 * f, tr("s_kategorien_regeln_lernen")))
        changed = True
    step(0.9, tr("s_kategorien_uebernehmen"))
    if changed:
        with categorize.LOCK:
            now = categorize.load(store)
            dnow = categorize.digest(now)
            if dnow != base:
                # changed meanwhile (e.g. a category you assigned while the report was being built): that stays; what was
                # worked out here goes only where nothing changed
                for k, v in kat.items():
                    if not k.startswith("_") and (k not in dnow or dnow[k] == base.get(k)):
                        now[k] = v
                kat = now
            categorize.save(store, kat)
    categorize.apply_to_ledger(kat, ledger)
    return kat


MM_HISTORY_FILE = "mm-history.json"
MM_HISTORY_PARTS = ("accounts", "opening", "securities", "days")       # per account (uuid) in MM_HISTORY_FILE


def merge_mm_history(prev: Any, found: dict, as_of: str, alive: Optional[Set[str]] = None) -> Tuple[dict, List[str]]:
    """What a new read of MoneyMoney's database leaves in MM_HISTORY_FILE: each account it recognised with all that it read now
    (months, opening, securities, days -- never mixed with an earlier read), each account it did not recognise this time with
    what the earlier read had of it. A read that misses an account (its points did not fit the balance of the day, another
    account of the same number or name) never takes that account's history away. alive: the accounts MoneyMoney has now --
    one no longer there is not kept (None: all are). Returns (the file, the accounts kept from before, in the earlier file's
    order)."""
    prev = prev if isinstance(prev, dict) else {}
    out: Dict[str, Any] = {"as_of": as_of}
    for k in MM_HISTORY_PARTS:
        out[k] = dict(found.get(k) or {}) if isinstance(found.get(k), dict) else {}
    kept: List[str] = []
    old = prev.get("accounts") if isinstance(prev.get("accounts"), dict) else {}
    for u, months in old.items():
        if u in out["accounts"] or not isinstance(months, dict) or not months or (alive is not None and u not in alive):
            continue
        kept.append(u)
        out["accounts"][u] = months
        for k in MM_HISTORY_PARTS[1:]:
            part = prev.get(k) if isinstance(prev.get(k), dict) else {}
            if u in part:
                out[k][u] = part[u]
    return out, kept


def record_snapshot(snaps: dict, accounts, today: date) -> bool:
    """Staende fuers Monatsende merken. Depots unter dem Monat ihres letzten Abrufs in MoneyMoney (nicht dem Monat, in dem
    Kontor liest: ein Abruf am 31. landet im richtigen Monat, auch wenn Kontor erst am 2. liest), uebrige Konten unter dem
    laufenden Monat. Liefert True, wenn sich etwas geaendert hat."""
    changed = False
    cur = month_key(today)
    for a in accounts:
        if a.group:
            continue
        mk = cur
        if a.portfolio and a.refresh is not None and a.refresh.year >= 2005 and a.refresh.date() <= today:
            mk = month_key(a.refresh.date())
        row = snaps.setdefault(mk, {})
        if row.get(a.uuid) != a.balance:
            row[a.uuid] = a.balance
            changed = True
    if len(snaps) > 600:
        for k in sorted(snaps)[:-600]:
            snaps.pop(k, None)
    return changed


DEPOT_DAYS_MAX = 20000          # days kept per portfolio (more than 50 years of daily fetches)


def record_days(days: dict, accounts, today: date) -> bool:
    """A portfolio's value on the day MoneyMoney last fetched it (that day, as record_snapshot takes its month; the latest
    fetch of a day counts), for the chart of daily balances -- MoneyMoney's interface gives only the current value, a
    portfolio has no transactions to work it out from. days: uuid -> {YYYY-MM-DD: value}. Returns True if something changed."""
    changed = False
    for a in accounts:
        if a.group or not a.portfolio:
            continue
        d = a.refresh.date() if a.refresh is not None and a.refresh.year >= 2005 and a.refresh.date() <= today else today
        row = days.get(a.uuid)
        if not isinstance(row, dict):
            row = days[a.uuid] = {}
        if row.get(d.isoformat()) != a.balance:
            row[d.isoformat()] = a.balance
            changed = True
        if len(row) > DEPOT_DAYS_MAX:
            for k in sorted(row)[:-DEPOT_DAYS_MAX]:
                row.pop(k, None)
    return changed


def days_of(state: dict) -> dict:
    """state["depot_days"], a dict (as record_days takes it) -- made anew if what is there is none."""
    if not isinstance(state.get("depot_days"), dict):
        state["depot_days"] = {}
    return state["depot_days"]


def merge_days(state: dict, days: dict) -> None:
    cur = days_of(state)
    for u, row in (days if isinstance(days, dict) else {}).items():
        if isinstance(row, dict):
            if not isinstance(cur.get(u), dict):
                cur[u] = {}
            cur[u].update(row)


def merge_snapshots(state: dict, snaps: dict) -> None:
    cur = state.setdefault("snapshots", {})
    for mk, row in (snaps or {}).items():
        cur.setdefault(mk, {}).update(row)


def merge_holdings(state: dict, built: dict) -> None:
    """Kontor's monthly record of the securities (and the names seen in MoneyMoney's export) from a run or a rebuild."""
    cur = state.setdefault("snapshots_sec", {})
    for mk, row in (built.get("snapshots_sec") or {}).items():
        cur.setdefault(mk, {}).update(row)
    if built.get("sec_names"):
        state.setdefault("sec_names", {}).update(built["sec_names"])


# a proposal for a property without a category of yours: the one MoneyMoney category under a rental context (Vermietung,
# Immobilien, Objekt, Miete) that a word of its name names ("Vermietung \\ Parkweg" for "Parkweg 12"; a house number, where both
# have one, must agree). Only a proposal: a name says too little (not everything called "Immobilie" is one of your investments)
# -- it counts once you take it over on the property's page or under Investitionen
def auto_property_categories(config: dict, ledger: Optional[Ledger]) -> Dict[str, str]:
    """property id -> the category Kontor proposes for it (only properties without one of yours; a category that would fit
    several properties is proposed for none)."""
    from report import fold_text, property_marks, marks_fit
    if ledger is None:
        return {}
    paths: Set[str] = set()
    for c in {t.category_path for t in ledger.txs if t.category_path}:
        p = norm_cat(c)
        if p and p not in categorize.STANDARD:
            parts = p.split(" / ")
            paths.update(" / ".join(parts[:i]) for i in range(1, len(parts) + 1))
    props = [im for im in config.get("real_estate") or [] if isinstance(im, dict)]
    taken = [norm_cat(str(im.get("category"))) for im in props if im.get("category")]
    free = sorted(p for p in paths if not any(p == c or p.startswith(c + " / ") or c.startswith(p + " / ") for c in taken))
    claims: Dict[str, List[str]] = defaultdict(list)
    for im in props:
        if im.get("category"):
            continue
        mine = property_marks(str(im.get("name") or ""))
        if not mine[0]:
            continue
        hits = [p for p in free if marks_fit(mine, property_marks(p.split(" / ")[-1]))
                and any(w in fold_text(p) for w in PROPERTY_CONTEXT)]
        hits = [p for p in hits if not any(p.startswith(q + " / ") for q in hits)]            # the topmost
        if len(hits) == 1:
            claims[hits[0]].append(str(im.get("id")))
    return {ids[0]: p for p, ids in claims.items() if len(ids) == 1}


def with_property_categories(config: dict, ledger: Optional[Ledger]) -> dict:
    """The settings as the figures use them, with each property without a category of yours carrying Kontor's proposal for
    one ("category_suggested") -- shown to take over, never counted: only the category you chose links a property."""
    auto = auto_property_categories(config, ledger)
    if not auto:
        return config
    cfg = dict(config)
    cfg["real_estate"] = [dict(im, category_suggested=auto[str(im.get("id"))].replace(" / ", "\\"))
                          if isinstance(im, dict) and str(im.get("id")) in auto else im for im in config.get("real_estate") or []]
    return cfg


def beside_rent(ledger: Optional[Ledger], config: dict, bereiche: List[dict], issued: Any, today: date) -> Dict[str, float]:
    """The interest and costs of a reminder in what the tenants paid (leases.beside), by the payment's id as text."""
    from tax import period_refs
    from vat import holidays
    return {str(k): v for k, v in leases.beside(ledger, config, bereiche, issued, today, holidays,
                                                lambda t: period_refs("%s %s" % (t.purpose, t.booking_text), t.booking_date)).items()}


def with_beside(config: dict, ledger: Optional[Ledger], bereiche: List[dict], issued: Any, today: date) -> dict:
    """The settings as the figures use them, with the interest and costs in the tenants' payments ("vat_beside" of the tax): no VAT
    is in them (vat.beside_in). Never saved."""
    got = beside_rent(ledger, config, bereiche, issued, today)
    return dict(config, tax=dict(config.get("tax") or {}, vat_beside=got)) if got else config


def lease_status(ledger: Ledger, config: dict, bereiche: List[dict], today: date, series: Dict[str, float], issued: Any, since: str = "") -> Dict[str, List[dict]]:
    """Each property's leases as they stand today (leases.status), with the holidays and what a payment's text names; issued:
    the letters made (what a tenant was told, reminded of and asked for beside the rent); since: the first month reckoned (none: January of last year)."""
    from tax import period_refs
    from vat import holidays
    return leases.status(ledger, config, bereiche, today, series, holidays,
                         lambda t: period_refs("%s %s" % (t.purpose, t.booking_text), t.booking_date), leases.told_of(issued), since,
                         leases.extras_of(issued), leases.reminded_since(issued, today))


def lease_rows(ledger: Ledger, config: dict, bereiche: List[dict], today: date, prices: Any, issued: Any) -> Dict[str, List[dict]]:
    """Every lease as it stands today (lease_status), with what there is to remind its tenant of (arrears.states: "reminder") --
    for the report and, right before a letter is made, for the service. prices: the price index as kept; issued: the letters made.
    Kept on the ledger by all it reads (LEASES_READ of the settings): a category entered or a setting of something else changed works
    none of it out anew. When the bank was asked last counts: a read that found nothing new leaves the ledger and only moves that
    (App.set_ledger) -- and from then on a rent not there is one not paid."""
    # no price index and no letter yet are the same however they are said (None, empty): the report and the pages would otherwise
    # each work them out anew and put the other's out
    prices, issued = prices or {}, issued or []
    key = (len(ledger.txs), tuple((a.uuid, a.iban, a.refresh) for a in ledger.accounts.values()), today.isoformat(), _bereiche_sig(bereiche),
           json.dumps([[config.get(k) for k in LEASES_READ], prices, issued], sort_keys=True, default=str))
    return _cached(ledger, "leases", key, lambda: _lease_rows(ledger, config, bereiche, today, prices, issued))


LEASES_READ = ("real_estate", "areas", "fetch")           # the settings the leases' accounts and reminders read (test_kept: no other)


def _lease_rows(ledger: Ledger, config: dict, bereiche: List[dict], today: date, prices: Any, issued: Any) -> Dict[str, List[dict]]:
    rows = lease_status(ledger, config, bereiche, today, price_index.known(prices), issued)
    try:
        arrears.states(ledger, config, bereiche, today, rows, issued, letters.ibans(config, ledger))
    except Exception:  # pragma: no cover
        log.exception("Arrears failed")
    return rows


def build_report(store: Store, ledger: Ledger, config: dict, state: dict, today: date, warnings: List[str],
                 categories: Optional[List[dict]] = None, progress: Optional[Callable[[float, str], None]] = None) -> dict:
    # Fortschritt grob nach Laufzeit eines Laufs ohne Zwischenergebnisse gewichtet: Kategorien 5-25 %, Bereiche 25-75 % (nach
    # Umsatzzahl), Steuer bis 85 %, Kategorienstatistik und Umsatzliste bis 95 %, Speichern
    step = progress or (lambda f, t: None)
    t0 = time.time()                                 # where the time goes, in the log (no names, no amounts): what makes a report slow
    config = with_property_categories(config, ledger)
    ledger.books = ledger.books or accounting.for_values(store)
    step(0.05, tr("s_schritt_kategorien"))
    kat = prepare_categories(store, ledger, config, categories, lambda f, t: step(0.05 + 0.2 * f, t))
    t_cat = time.time()
    if kat.get("_sig_of") is not kat.get("rules"):          # the learned patterns (cash flow estimates; "_..." is not stored)
        kat["_sig"], kat["_sig_of"] = categorize.digest({"rules": kat.get("rules") or []})["rules"], kat.get("rules")
    record_snapshot(state.setdefault("snapshots", {}), ledger.accounts.values(), today)
    record_days(days_of(state), ledger.accounts.values(), today)
    record_holdings(state, getattr(ledger, "portfolios", None) or {}, today)
    # aus MoneyMoney uebernommene Kontostand-Verlaeufe (verschluesselt abgelegt, nur im Speicher in den Zustand gelegt)
    mmh = store.load_shared(MM_HISTORY_FILE, {}) or {}
    state["history_mm"], state["history_mm_start"] = mmh.get("accounts") or {}, mmh.get("opening") or {}
    state["history_mm_sec"] = mmh.get("securities") or {}
    bereiche = bereiche_for(ledger, config)
    try:                                                          # (a declaration of a rent set by the index made: told)
        reg = store.load("letters.json", {}) or {}
    except Exception:                                             # (a register that cannot be read: nothing told -- the leases stand)
        log.warning("Letters register unreadable: leases reckoned as if nothing were told")
        reg = {}
    issued = reg.get("issued") if isinstance(reg, dict) else None
    try:
        config = with_beside(config, ledger, bereiche, issued, today)
    except Exception:  # pragma: no cover
        log.exception("Interest and costs in the rent paid failed")
    haupt = main_bereich(bereiche)
    roles = account_roles(ledger, config)
    budgets = budgets_from_categories(categories or [])
    immo_res = immo_results(config, today)
    log.debug("Report: %d areas, %d accounts with position, %d property calculations, %d budgets",       # no names in the log
              len(bereiche), len(roles), len(immo_res), len(budgets))
    ledger._kat_sig = repr(getattr(ledger, "_kat_cache", (None,))[0])      # fuer Zwischenergebnisse in build_dataset
    datasets: Dict[str, dict] = {}
    weights = [1 + sum(len(ledger.transactions(a.uuid)) for a in b["leaves"]) for b in bereiche]
    total_w, done_w = float(sum(weights) or 1), 0.0
    took: Dict[str, float] = {}
    for i, b in enumerate(bereiche):
        t_area = time.time()
        lo, hi = 0.25 + 0.5 * done_w / total_w, 0.25 + 0.5 * (done_w + weights[i]) / total_w
        done_w += weights[i]
        step(lo, tr("s_bereich_n") % b["name"])
        sub = (lambda f, t, lo=lo, hi=hi, name=b["name"]: step(lo + (hi - lo) * f, "%s: %s" % (tr("s_bereich_n") % name, t)))
        try:
            ds = build_dataset(ledger, config, state, today, b, roles, warnings if (haupt and b["id"] == haupt["id"]) else [], sub, kat)
            ds["budgets"] = budgets
            datasets[b["id"]] = ds
        except Exception as e:
            log.exception("Area %s: report failed", str(b["id"])[:8])
            datasets[b["id"]] = {"error": str(e), "root_name": b["name"]}
        took[b["id"]] = time.time() - t_area
    t_areas = time.time()
    try:
        equity_ratio(ledger, config, roles, bereiche, datasets)
    except Exception:  # pragma: no cover
        log.exception("Equity ratio failed")
    neu = konten_neu(ledger, config, bereiche, roles)
    if neu:
        warnings.append(tr("s_s_ohne_bestaetigte_zuordnung_einrichtu")
                        % (tr("s_ein_konto") if len(neu) == 1 else tr("s_d_konten") % len(neu), ", ".join(k["name"] for k in neu[:5]) + (" …" if len(neu) > 5 else "")))
    immobilien = []
    read = bookings_by_category(ledger) if any(r and "error" not in r for r in immo_res.values()) else None
    beside: Optional[Tuple[Dict[int, str], Set[int]]] = None
    for im in config.get("real_estate") or []:
        r = immo_res.get(str(im.get("id")))
        entry = {"id": im.get("id"), "name": im.get("name"), "area": im.get("area"), "in_planning": bool(im.get("in_planning")),
                 "category": im.get("category"), "category_suggested": im.get("category_suggested") or "", "property_account": im.get("property_account"), "loan_accounts": im.get("loan_accounts") or {},
                 "calcs": [{"id": k.get("id"), "name": k.get("name"), "active": bool(k.get("active")), "created": k.get("created")} for k in im.get("calcs") or []],
                 "documents": im.get("documents") or [], "notes": im.get("notes") or ""}
        if r and "error" not in r:
            entry.update({"figures": r["figures"], "years": r["years"], "hints": r["hints"], "loan_names": r["loan_names"], "start": r["start"]})
            if r["input_notes"]:          # (where its inputs come from, as written beside them: the assistant's)
                entry["input_notes"] = r["input_notes"]
            try:
                beside = beside or beside_the_banks(ledger, config, roles)          # (once for all of them)
                entry["target_actual"] = immo_soll_ist(ledger, config, im, r, roles, today, read, beside)
            except Exception as e:  # pragma: no cover
                entry["target_actual"] = []
                log.warning("Plan vs. actual %s: %s", im.get("id"), type(e).__name__)
        elif r:
            entry["error"] = r["error"]
        immobilien.append(entry)
    step(0.76, "Steuer")
    steuer, objekte = _cached(ledger, "tax", (ledger._kat_sig, today.isoformat(), _bereiche_sig(bereiche),
                                                     json.dumps([config.get(k) for k in ("tax", "cashflow", "companies", "areas", "real_estate",
                                                                                         "investments", "account_mirrors")]      # (report.asset_payments)
                                                                + [(config.get("balance") or {}).get(k) for k in ("roles", "accounts_mapping", "history_source")], sort_keys=True, default=str)),
                              lambda: tax_with_parts(ledger, config, today, bereiche, roles, immo_res))
    for entry in immobilien:                         # each property's register (depreciation.py): its hints, AfA per year
        reg = (steuer.get("registers") or {}).get(str(entry.get("id")))
        if reg:
            entry["register"] = reg
    # the tax rate of each property's active calculation (all its partners): its account after tax, from the overview's result
    rates = {pid: r["figures"].get("tax_rate") for pid, r in immo_res.items() if r and "error" not in r and r["figures"].get("tax_rate") is not None}
    try:                                             # every investment's account, from the cash flows just built
        anlagen = investments.build(ledger, config, datasets, bereiche, roles, steuer, rates, today,
                                    own_lists={str(im.get("id")) for im in config.get("real_estate") or [] if own_partners(im)})
    except Exception:  # pragma: no cover
        log.exception("Investments failed")
        anlagen = []
    try:                                             # what each company is worth by its method, step by step
        werte = valuation.overview(ledger, config, bereiche, roles, today)
    except Exception:  # pragma: no cover
        log.exception("Company values failed")
        werte = {}
    property_accounts(ledger, config, datasets, bereiche, steuer, objekte, immo_res, anlagen, immobilien, today)
    try:                                             # the VAT in the rows of a property: the planning, whose calculation is net
        tx_of = {t.id: t for t in ledger.txs}
        for bid, b in datasets.items():
            vat.in_property_rows(config, str(bid), b.get("cashflow") or {}, tx_of.get)
    except Exception:  # pragma: no cover
        log.exception("VAT in the properties' rows failed")
    try:                                             # what MoneyMoney has that no investment names yet, and each one's setup
        lose = investments.loose(ledger, config, bereiche, roles)
        investments.setup(anlagen, config, lose, categories)
    except Exception:  # pragma: no cover
        log.exception("Investment setup failed")
        lose = []
    try:                                             # each property's leases: the rent due and paid, what is late, what may change now
        pacht = lease_rows(ledger, config, bereiche, today, (state or {}).get(price_index.STATE), issued)
        fremd = leases.unclaimed(ledger, config, bereiche, today)
    except Exception:  # pragma: no cover
        log.exception("Leases failed")
        pacht, fremd = {}, {}
    try:                                             # what a property is worth by its rent, where you set a multiple: a proposal
        wert = property_worth.overview(ledger, config, today, fremd, lambda pid: investments.sold_in(steuer, pid, today))
    except Exception:  # pragma: no cover
        log.exception("Property worth failed")
        wert = {}
    for bid, ds in datasets.items():
        if "error" not in ds:
            log.debug("Area %s: %d months (%s to %s), %d accounts, %d inactive, %d warning(s), %d bookings, %.1f s", str(bid)[:8],
                      len(ds["months"]), ds["months"][0] if ds["months"] else "-", ds["months"][-1] if ds["months"] else "-",
                      sum(1 for r in ds["balance"]["rows"] if not r["group"]), len(ds.get("accounts_inactive") or []), len(ds.get("warnings") or []),
                      weights[next(i for i, b in enumerate(bereiche) if b["id"] == bid)] - 1, took.get(bid, 0.0))
    # bank bookings that are transfers (no category needed): within an area, or paired by the cash flow just built
    area_of = {a.uuid: str(b["id"]) for b in bereiche for a in b["leaves"]}
    if isinstance(getattr(ledger, "_paired", None), dict):
        ledger._paired = {k: v for k, v in ledger._paired.items() if k in {str(b["id"]) for b in bereiche}}     # areas that still exist
    tset = categorize.transfers(ledger, area_of)
    transfer_sig = hash(frozenset(tset))
    # categories that mix payments of another kind with their usual ones (a property's purchase beside its rent): a hint
    mixed_sig = (ledger._kat_sig, tuple(sorted(bank_accounts(roles))), transfer_sig, tuple(sorted(assign_skipped(config, bereiche))), assign_period(config),
                 _bereiche_sig(bereiche), json.dumps([config.get("cashflow"), [im.get("category") for im in config.get("real_estate") or [] if isinstance(im, dict)]],
                                                     sort_keys=True, default=str))
    try:
        mixed = _cached(ledger, "mixed", mixed_sig, lambda: mixed_categories(ledger, config, bereiche, bank_accounts(roles),
                                                                                     categorize.transfers(ledger, area_of), assign_skipped(config, bereiche),
                                                                                     assign_period(config)))
    except Exception:  # pragma: no cover
        log.exception("Mixed categories failed")
        mixed = []
    dataset = {
        "created": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "today": today.isoformat(),
        "main_area": haupt["id"] if haupt else None,
        "areas": datasets,
        "area_names": {b["id"]: b["name"] for b in bereiche},
        "area_info": {b["id"]: {"name": b["name"], "kind": b["kind"], "form": b.get("form") or "", "share": b["share"], "main_area": b["main_area"], "accounts": b["accounts"],
                                   "groups": [g.name for g in b["groups"]], "account_count": len(b["leaves"])} for b in bereiche},
        "accounts": account_tree(ledger, config, roles, datasets),
        "tax": steuer,
        "depots": portfolio_summary(ledger, bereiche),
        "real_estate": immobilien,
        "investments": anlagen,
        "investments_loose": lose,
        "valuations": werte,
        "leases": pacht,
        "rent_unclaimed": fremd,
        "property_worth": wert,
        "budgets": budgets,
        "warnings": warnings,
        "categories": dict((step(0.86, "Kategorienstatistik"), _cached(ledger, "categories", (ledger._kat_sig, tuple(sorted(bank_accounts(roles))), transfer_sig, tuple(sorted(assign_skipped(config, bereiche))), assign_period(config)),
                                                                                  lambda: categorize.stats(kat, ledger, bank_accounts(roles), area_of, assign_skipped(config, bereiche), assign_period(config))))[1],
                           positions=len(my_positions(config)), mixed=mixed, transfers=categorize.transfers_sig(tset)),
        "accounts_new": neu,
    }
    step(0.88, "Speichern")
    t_rest = time.time()
    # the bookings behind each cash flow row: in a file of their own (large; fetched on a click, not sent with every page)
    ids = {bid: (b.get("cashflow") or {}).pop("cf_ids", {}) for bid, b in (dataset.get("areas") or {}).items() if isinstance(b, dict)}
    store.save("cf-ids.json", ids)
    with ENTRY_LOCK:                                 # your planning follows what is called differently now -- with the report that says so
        try:
            plan = store.load("plan.json", None)
            if plan is not None and plan_names.follow(plan, store.load_shared("dataset.json", None), dataset):
                store.save("plan.json", plan)
                log.info("Planning: written in the names of the new report")
        except Exception:                            # (the report stands; the names plan.json keeps let the next one follow)
            log.exception("Planning did not follow the names")
        store.save("dataset.json", dataset)
    t_saved = time.time()
    sig = (ledger._kat_sig, _bereiche_sig(bereiche), tuple(sorted(bank_accounts(roles))), transfer_sig)
    cached = getattr(ledger, "_ums_cache", None)
    if cached and cached[0] == sig and store.exists("transactions.json"):
        ums = cached[1]                # Umsatzliste unveraendert (z. B. nur Verlauf geaendert) -> nicht neu schreiben
    else:
        step(0.93, "Umsatzliste")
        ums = compact_transactions(ledger, bereiche, store, bank_accounts(roles))
        store.save("transactions.json", ums)
        ledger._ums_cache = (sig, ums)
    dataset["_transactions"] = ums        # fuer den Dienst: Liste im Speicher behalten (teilt die Strings mit dem Ledger), nicht Teil der Datei
    now = time.time()
    log.debug("Report times: categories %.1f s, areas %.1f s, the rest %.1f s, saved %.1f s, list of transactions %.1f s (%d bookings); "
              "the service's memory at most %d MB so far", t_cat - t0, t_areas - t_cat, t_rest - t_areas, t_saved - t_rest, now - t_saved,
              len(ledger.txs), peak_memory_mb())
    return dataset


def peak_memory_mb() -> int:
    """The most memory Kontor's service has held since its start (MB; 0: not known) -- in the log beside the report's times."""
    try:
        m = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        return int(m / (1 << 20) if platform.system() == "Darwin" else m / 1024)        # (bytes at the Mac, kilobytes elsewhere)
    except Exception:  # pragma: no cover - no such figure here
        return 0


def _bereiche_sig(bereiche: List[dict]) -> tuple:
    return tuple((b["id"], tuple(a.uuid for a in b["leaves"])) for b in bereiche)


def _cached(ledger: Ledger, name: str, key, fn):
    """Ergebnis am Ledger zwischenspeichern (gleicher MoneyMoney-Stand + gleiche Eingaben -> gleiches Ergebnis)."""
    results = ledger.__dict__.setdefault("_results", {})
    key = (i18n.lang(), key)                            # (its texts are in the language chosen)
    hit = results.get(name)
    if hit and hit[0] == key:
        return plain_copy(hit[1])
    val = fn()
    results[name] = (key, plain_copy(val))
    return val


def account_tree(ledger: Ledger, config: dict, roles: Optional[Dict[str, str]] = None, datasets: Optional[Dict[str, dict]] = None) -> List[dict]:
    roles = roles if roles is not None else account_roles(ledger, config)
    inactive: set = set()
    inactive_auto: set = set()
    limits: Dict[str, int] = {}
    verlauf: Dict[str, str] = {}
    bereich_of: Dict[str, str] = {}
    bereich_id: Dict[str, str] = {}
    for bid, ds in (datasets or {}).items():
        inactive.update(ds.get("accounts_inactive") or [])
        inactive_auto.update(ds.get("accounts_inactive_auto") or [])
        limits.update(ds.get("accounts_activity") or {})
        bname = (ds.get("area") or {}).get("name") or ""
        for r in ((ds.get("balance") or {}).get("rows") or []) + ((ds.get("balance") or {}).get("outside") or []):
            if not r.get("group") and r.get("history_source"):
                verlauf[r["id"]] = r["history_source"]
            if not r.get("group") and bname:
                bereich_of[r["id"]] = (bereich_of[r["id"]] + ", " + bname) if r["id"] in bereich_of else bname
                bereich_id.setdefault(r["id"], bid)
    if datasets:                                 # accounts not on the balance sheet ("nicht bilanzieren"): in their area all the same
        for b in bereiche_for(ledger, config):
            if b["id"] in datasets:
                for a in b["leaves"]:
                    if a.uuid not in bereich_id:
                        bereich_of[a.uuid] = (bereich_of[a.uuid] + ", " + b["name"]) if a.uuid in bereich_of else b["name"]
                        bereich_id[a.uuid] = b["id"]
    zu = (config.get("balance") or {}).get("accounts_mapping") or {}
    confirmed = set()
    for ref in zu:
        try:
            confirmed.add(ledger.resolve(ref).uuid)
        except KeyError:
            pass
    n_inakt = int((config.get("balance") or {}).get("inactive_months", 12) or 12)
    y, m = add_months(date.today(), -n_inakt)
    cutoff = date(y, m, 1)
    last_tx: Dict[str, date] = {}
    for t in ledger.txs:
        if t.booked and (t.account_uuid not in last_tx or t.booking_date > last_tx[t.account_uuid]):
            last_tx[t.account_uuid] = t.booking_date
    out = []
    kinds = abruf_arten(ledger, config)
    plain = copy.deepcopy(config)                # Vorschlag ohne eigene Zuordnungen (was Kontor heute erkennen wuerde)
    plain.setdefault("balance", {})["roles"] = {}
    plain["balance"]["accounts_mapping"] = {r: dict(z, position="") for r, z in (plain["balance"].get("accounts_mapping") or {}).items() if isinstance(z, dict)}
    suggested = account_roles(ledger, plain)
    for a in ledger.accounts.values():           # Reihenfolge wie in MoneyMoney
        if not a.path:
            continue
        out.append({"uuid": a.uuid, "name": a.name, "path": a.path, "depth": a.path.count(" / "), "group": a.group,
                    "depot": a.portfolio, "manual": ledger.writable(a.uuid, config), "role": roles.get(a.uuid, "") if not a.group else "",
                    "balance_amount": None if a.group else a.balance, "currency": a.currency, "iban": (rules.norm_iban(a.iban) or None) if not a.group else None,
                    "bic": (a.bank_code or "").strip().upper() if not a.group and re.fullmatch(r"[A-Za-z]{6}[A-Za-z0-9]{2}(?:[A-Za-z0-9]{3})?", (a.bank_code or "").strip()) else None, "type_name": a.type, "inactive": a.uuid in inactive, "inactive_auto": a.uuid in inactive_auto, "active_limit": limits.get(a.uuid, 0),
                    "role_proposal": suggested.get(a.uuid, "") if not a.group else "", "fetch": kinds.get(a.uuid, {}).get("kind") if not a.group else None,
                    "history_source": verlauf.get(a.uuid) or ("balances" if a.portfolio else "transactions"), "area": bereich_of.get(a.uuid, ""),
                    "area_id": bereich_id.get(a.uuid, ""), "confirmed": a.uuid in confirmed,
                    "updated": a.refresh.strftime("%Y-%m-%d %H:%M") if a.refresh else None,
                    "last_booking": last_tx[a.uuid].isoformat() if a.uuid in last_tx else None,
                    # Saldo, aber weder Buchung noch Aktualisierung seit N Monaten: Stand vermutlich veraltet (Konto aufgeloest?)
                    "stale": (not a.group and (a.portfolio or not a.offline) and abs(a.balance) > 0.005 and (a.uuid not in last_tx or last_tx[a.uuid] < cutoff)
                                 and (a.refresh is None or a.refresh.date() < cutoff))})
    return out


def run_once(store: Store, config: dict, today: date, dry: bool, force: bool,
             bridge_factory: Callable[[bool], Bridge] = Bridge, with_report: bool = True,
             categories: Optional[List[dict]] = None, base: Optional[Ledger] = None, full: bool = True,
             approve: Optional[Dict[str, dict]] = None, report: bool = True, ledger: Optional[Ledger] = None,
             progress: Optional[Callable[[str, int, int], None]] = None,
             deleted: Optional[Callable[[Ledger, dict], Tuple[dict, int]]] = None) -> dict:
    """approve (a live run from "Approve" under Auto bookings): account|mark -> changes (amount, date, purpose) of the
    bookings you approved; only these are written, the others keep waiting. None: booking fully automatically, what is new
    since the last check (see wanted). What you chose not to book (settings: not_book) is never proposed.
    "shown" in an approval: the amount the page showed, "shown_day" a mirrored booking's day (another one now: nothing is
    written) -- or, from the assistant's card,
    the whole booking as shown (amount, date, counterparty, text, category): each is booked only if it waits exactly so and
    carries no note (not_as_shown); the others are left out like bookings not approved, with the reason in _refused.
    report=False: no report here (the service builds it in the background, so the page is up to date at once).
    ledger: a state read already (e.g. only the accounts of the rules, refresh_accounts): not read again, and the mark of the
    last full check stays (the next sync still sees what changed in MoneyMoney).
    progress(step, n, of): "lesen", "regeln", "buchen" (n of the bookings) -- shown while the run is going.
    deleted(ledger, config): the settings for this run once you may have deleted bookings of Kontor's in MoneyMoney (they are
    not proposed again: App.notice_deleted), and how many there are new -- told in blue under Auto bookings."""
    step = progress or (lambda *_a: None)
    if not RUN_LOCK.acquire(blocking=False):
        return {"status": "already_running", "text": tr("s_ein_abgleich_laeuft_bereits")}
    try:
        state = store.load("state.json", {}) or {}
        bridge = bridge_factory(dry)
        t_start = time.time()
        prefetched = ledger is not None
        try:
            if categories is None and prefetched:
                categories = state.get("categories_raw") or []
            elif categories is None:
                try:
                    categories = mm_categories.with_paths(bridge.export_categories())
                except MoneyMoneyError:
                    categories = state.get("categories_raw") or []
            if not prefetched:
                step("read", 0, 0)
                # a category added, deleted, renamed or moved in MoneyMoney: older transactions may carry another one now
                if not full and state.get("categories_raw") and category_tree(categories) != category_tree(mm_categories.with_paths(state["categories_raw"])):
                    log.info("Categories changed in MoneyMoney -- reading all transactions")
                    full = True
                ledger = fetch(bridge, config, today, with_portfolio=with_report, base=base, full=full)
            # this run plans with rules that follow the tree just read (a category renamed or moved; the service saves the same
            # afterwards -- App.take_categories): each by the id it keeps, so the same again changes nothing
            # (one without an id yet: first by the tree its text was written for)
            config = mm_categories.follow_rules(config, mm_categories.with_paths(state.get("categories_raw") or [])) or config
            config = mm_categories.follow_rules(config, categories) or config
        except MoneyMoneyError as e:
            txt = unavailable_text(e)
            if txt:
                log.info("MoneyMoney not available: %s", txt)
                return {"status": "unavailable", "text": txt}
            log.error("MoneyMoney error: %s", e)
            return {"status": "error", "text": tr("s_moneymoney_fehler_s") % e}
        ledger.books = accounting.for_values(store)          # (what the companies' files say: read when a value rests on them)
        config, gone = deleted(ledger, config) if deleted is not None else (config, 0)
        # a new version builds the report again (new figures, e.g. after an update); the rules run again when their basis
        # changed: their settings (your "Don't book" among them) and the day (interest at month end, values)
        basis = json.dumps([[config.get(k) for k in ("loans", "companies", "account_mirrors", "counter_bookings", "areas", "fetch", "dry_run", "balance",
                                                     "not_book")],
                            today.isoformat()] + valuation.basis(ledger, config), sort_keys=True, default=str)
        fp = "%s@%s#%s" % (ledger_fp(ledger), version(), hashlib.sha256(basis.encode()).hexdigest()[:16])
        if fp == state.get("fingerprint") and not force:
            log.info("No change in MoneyMoney since the last run.")
            return {"status": "unchanged", "text": tr("s_keine_aenderung_in_moneymoney_seit"), "_ledger": ledger,
                    "_categories": categories}

        # when Kontor first saw each account: one new in MoneyMoney shows at once (before its first transaction); the first
        # time all known accounts count as long known
        seen_before = state.get("accounts_since")
        known = dict(seen_before) if isinstance(seen_before, dict) else {}
        for u, a in ledger.accounts.items():
            if not a.group and u not in known:
                known[u] = today.isoformat() if isinstance(seen_before, dict) else "old"      # "alt": known before
        known_new = {u: v for u, v in known.items() if u not in (seen_before or {})}
        state["accounts_since"] = known                # for the report of this run
        step("rules", 0, 0)
        # up to where Kontor had looked when it last booked on its own: what arose after that is new (Seen)
        # -- and while it asked first, it did not book on its own: once you switch to fully automatic, "new" starts then. What
        # waited (among it what you deleted in MoneyMoney) keeps waiting for you
        asks = bool(config.get("dry_run", True))
        mark = None if state.get("asked_first") and not asks else state.get("seen")
        seen = rules.Seen.from_state(mark, ledger, today)
        new_seen = None if isinstance(mark, dict) and mark.get("tag") else seen.dump()
        top = rules.Seen.top_id(ledger)
        t_read = time.time()
        approving = not dry and approve is not None
        automatic = not dry and approve is None
        edits = {k: v for k, v in approve.items() if isinstance(v, dict)} if approving else None
        hold: set = set()
        exact = {k: v["shown"] for k, v in approve.items() if isinstance(v, dict) and isinstance(v.get("shown"), dict)} if approving else {}
        refused: Dict[str, str] = {}                    # from the assistant's card: not (or no longer) as shown -> why

        def wanted(p: Proposal) -> bool:
            """Booked in this run: what you approved; booking fully automatically what is new since the last check -- what is
            backdated or missing again (deleted in MoneyMoney) waits for you, and a loan's interest after it too; a counter
            booking always waits for you (rules.plan_counter)."""
            return (p.key in approve and p.key not in refused) if approving else not p.retro and not p.note and p.kind != "counter"

        def check_shown() -> None:
            now = {p.key: p for p in result.proposals}
            for k, sh in exact.items():
                if k not in refused:
                    why = not_as_shown(now.get(k), sh)
                    if why:
                        refused[k] = why
        failed = False
        moved: List[str] = []
        try:
            result = _plan_round(ledger, config, today, seen, hold, edits, automatic)
            if not dry:
                # what is left out is not booked, and what comes after it is planned without it (the next value adjustment of
                # that account takes up the difference) -- again until nothing depends on it (booking fully automatically the
                # rules plan only what is new in the first place)
                for _ in range(8):
                    check_shown()                       # (planned again without one: what follows may no longer be as shown either)
                    extra = {p.key for p in result.proposals if not wanted(p)} - hold
                    if not extra:
                        break
                    hold |= extra
                    ledger = ledger.without_planned()
                    result = _plan_round(ledger, config, today, seen, hold, edits, automatic)
                # planned and booked must be the same: what does not settle is not written this time
                moved = [p.key for p in result.proposals if not wanted(p)]
            # booked is exactly what you saw: if an amount is different now (MoneyMoney changed meanwhile), nothing is written
            crossed = False
            if approving:
                now = {p.key: p for p in result.proposals}
                for k, ch in approve.items():
                    shown = ch.get("shown") if isinstance(ch, dict) else None
                    if isinstance(shown, dict):          # the assistant's card: settled above -- still not as shown: nothing
                        if k not in refused and not_as_shown(now.get(k), shown):
                            moved.append(k)
                    elif shown is not None and (k not in now or abs(now[k].amount - float(shown)) >= 0.005
                                                or (ch.get("shown_day") and now[k].booking_date.isoformat() != str(ch["shown_day"]))):
                        moved.append(k)
                # (days you chose for mirrored bookings that cannot all be: planned as if none were chosen -- said as that)
                crossed = any(k in now and tr("s_spiegel_tage_widerspruch") in (now[k].note or "") for k in moved)
            if moved:
                log.info("%d planned booking(s) not settled or changed since shown, nothing written", len(moved))
                ledger = ledger.without_planned()
                result = _plan_round(ledger, as_saved(config), today, seen)
                result.warnings.insert(0, tr("s_spiegel_tage_nichts") if crossed else tr("s_betraege_geaendert"))
        except Exception as e:      # the rules met something unexpected: nothing is booked, everything else goes on
            where = traceback.extract_tb(e.__traceback__)[-1]
            log.error("Booking rules failed (%s at %s:%d) -- nothing booked", type(e).__name__, os.path.basename(where.filename), where.lineno)
            failed, hold, moved = True, set(), []
            ledger = ledger.without_planned()
            result = rules.RuleResult()
            result.warnings.append(tr("s_regeln_fehler") % type(e).__name__)
        t_rules = time.time()
        result.info.extend(ledger.hints)            # an account renamed in MoneyMoney: found by its number, nothing to do
        # the log (plain text) holds no amounts, payees, purposes or account names: the details are in the encrypted state and
        # shown in the interface; here only how many
        kinds = Counter(p.kind for p in result.proposals)
        log.info("Rules: %d note(s), %d warning(s), %d proposal(s)%s", len(result.info), len(result.warnings), len(result.proposals),
                 " (%s)" % ", ".join("%s %d" % kv for kv in sorted(kinds.items())) if kinds else "")
        bookings = list(result.proposals)

        written, err = 0, None
        made: List[Proposal] = []
        tried: List[Proposal] = []
        chosen = [] if dry or moved or failed else [p for p in result.proposals if wanted(p)]
        expect = {u: ledger.accounts[u].balance for u in {x.account_uuid for x in bookings}}      # balances after writing
        if chosen:
            try:
                written = apply_proposals(bridge, ledger, chosen, made, config, progress, categories, result.warnings, tried)
            except MoneyMoneyError as e:
                err = e
                log.error("Writing aborted after %d booking(s): %s", written, e)
            try:
                after = accounts_from_export(bridge.export_accounts())
                for u in {x.account_uuid for x in chosen}:
                    if u in after and abs(after[u].balance - expect[u]) > 0.01:
                        msg = tr("s_saldo_s_nach_buchung_s") % (ledger.accounts[u].name, shown_eur(after[u].balance), shown_eur(expect[u]))
                        log.warning("Balance check after booking failed for account %s", u[:8]); result.warnings.append(msg)
            except MoneyMoneyError as e:
                log.warning("Verification after writing not possible: %s", e)
            # Bookings written now may be dated far back (e.g. interest since January): the quick read does not see them, so
            # the ledger keeps them (Ledger.without_planned(keep)) until the next full read -- no full read needed for them
        made_keys = {p.key for p in made}
        # waiting for approval after this run: everything of a dry run; after booking a part, the rules again on the state after
        # writing (what was left out comes back with the amount it needs now); what could not be written
        if dry or moved:
            left = bookings
        elif err is not None:
            left = [x for x in bookings if x.key not in made_keys]
        elif not failed:                    # what is left out (booking fully automatically: what is older) still waits
            left = list(_plan_round(ledger.fork(), as_saved(config), today, seen).proposals)
        else:
            left = []
        waiting = left if dry or moved or err is None else []
        if not dry and not approving and err is None and not failed and not moved and not prefetched:
            new_seen = rules.Seen(top, today, result.waited).dump()   # booked on its own what was new: from here on the next is
                                                                        # new (and what waits now, once its waiting is over)

        warnings = list(result.warnings)
        if dry and bookings:
            warnings.insert(0, trn("s_n_buchungen_warten_freigabe", len(bookings)))
        ums = None
        t_write = time.time()
        if with_report and report:
            with REPORT_LOCK:
                ums = build_report(store, ledger, config, state, today, warnings, categories).pop("_transactions", None)
        if with_report:
            state["categories_raw"] = categories or []
        log.info("Run times: read %.1f s (%s), rules %.1f s, write %.1f s, report %.1f s", t_read - t_start,
                 "quick" if getattr(ledger, "incremental", False) else "full", t_rules - t_read, t_write - t_rules, time.time() - t_write)

        # shown: what waits for approval, otherwise what was just booked
        summary = {"status": "error" if err else "ok", "time": datetime.now().strftime("%Y-%m-%d %H:%M"), "dry_run": dry or bool(waiting) or bool(moved),
                   "proposals": proposal_rows(ledger, waiting or bookings),
                   "written": written, "booked_count": len(made), "warnings": result.warnings,
                   "waits": ([trn("s_n_geloescht_nicht_wieder", gone)] if gone else []) + result.waits, "hints": result.info,
                   "error": str(err) if err else None}

        def _merge(cur: dict) -> None:
            if known_new:
                cur["accounts_since"] = dict(known_new, **(cur.get("accounts_since") or {}))
            if new_seen:
                cur["seen"] = new_seen
            if asks:
                cur["asked_first"] = True
            else:
                cur.pop("asked_first", None)           # (the mark above starts at the switch)
            if not prefetched:
                cur["fingerprint"] = fp if err is None and not failed else None        # after an error: again at the next sync
            cur["last_run"] = summary
            if not prefetched:                  # "Refresh" (only the accounts of the rules) is no check of its own
                cur.setdefault("history_source", []).append({"time": summary["time"], "dry_run": dry, "written": written,
                                                      "proposals": len(bookings), "error": summary["error"]})
            cur["history_source"] = [{k: v for k, v in x.items() if k != "bookings"} for x in (cur.get("history_source") or [])[-100:]]     # at most 100
            if state.get("snapshots"):
                merge_snapshots(cur, state["snapshots"])     # Schnellabgleich waehrend des Laufs bleibt erhalten
            if state.get("depot_days"):
                merge_days(cur, state["depot_days"])
            merge_holdings(cur, state)
            if state.get("categories_raw"):
                cur["categories_raw"] = state["categories_raw"]
        store.update("state.json", _merge, {})      # Verlauf-Eingaben waehrend des Laufs bleiben erhalten

        return dict(summary, _ledger=ledger, _categories=categories, _transactions=ums, _booked=[p.key for p in made],
                    _made=tuple([dict(r, time=p.made) for r, p in zip(proposal_rows(ledger, ps), ps)] for ps in (made, tried)) + (approve is None,),          # (for the journal: which, when, and whether by themselves)
                    **({"_refused": refused} if refused else {}))
    finally:
        RUN_LOCK.release()


# ---------------------------------------------------------------------------
# Einstellungspakete
# ---------------------------------------------------------------------------

def _walk_refs(cfg: dict, fn: Callable[[str, str], str]) -> None:
    """Alle Kontoreferenzen der Konfiguration durch fn(feld, ref) ersetzen (in place)."""
    for section, field in REF_FIELDS:
        for item in cfg.get(section, []) or []:
            v = item.get(field)
            if isinstance(v, list):
                item[field] = [fn(section + "." + field, x) for x in v]
            elif isinstance(v, str) and v:
                item[field] = fn(section + "." + field, v)
    for b in cfg.get("areas") or []:
        if isinstance(b, dict):
            b["accounts"] = [fn("areas.accounts", x) for x in (b.get("accounts") or [])]
            lh = b.get("letterhead")
            if isinstance(lh, dict) and isinstance(lh.get("account"), str) and lh["account"]:
                lh["account"] = fn("areas.letterhead", lh["account"])     # (the account its bank comes from)
    bil = cfg.setdefault("balance", {})
    for key in ("hidden_accounts", "always_show"):
        if bil.get(key):
            bil[key] = [fn("balance." + key, x) for x in bil[key]]
    for key in ("roles", "history_source", "accounts_mapping"):
        if bil.get(key):
            bil[key] = {(fn("balance." + key, k) if not k.startswith("_") else k): v for k, v in bil[key].items()}
    for g in bil.get("merged") or []:
        if isinstance(g, dict) and isinstance(g.get("accounts"), list):
            g["accounts"] = [fn("balance.merged", x) for x in g["accounts"]]
    for im in cfg.get("real_estate") or []:
        if im.get("property_account"):
            im["property_account"] = fn("real_estate.property_account", im["property_account"])
        if im.get("loan_accounts"):
            im["loan_accounts"] = {k: (fn("real_estate.loan_accounts", v) if v else v) for k, v in im["loan_accounts"].items()}
    if cfg.get("investments_hidden"):
        cfg["investments_hidden"] = [fn("investments_hidden", x) for x in cfg["investments_hidden"]]
    for m in cfg.get("account_mirrors") or []:
        for f in ("a", "b"):
            if isinstance(m, dict) and m.get(f):
                m[f] = fn("account_mirrors." + f, m[f])
    for g in cfg.get("companies") or []:                  # the accounts a company's valuation names
        v = g.get("valuation") if isinstance(g, dict) else None
        if isinstance(v, dict):
            for w in v.get("worths") or []:
                if isinstance(w, dict) and w.get("account"):
                    w["account"] = fn("companies.valuation", w["account"])
            if v.get("extra"):
                v["extra"] = [fn("companies.valuation", x) for x in v["extra"]]
    kf = cfg.setdefault("cashflow", {})
    if kf.get("category_to_account"):
        kf["category_to_account"] = {k: (fn("cashflow.category_to_account", v) if not k.startswith("_") and v != "external" else v)
                                    for k, v in kf["category_to_account"].items()}
    st = cfg.setdefault("tax", {})
    if st.get("property_loans"):
        st["property_loans"] = {(fn("tax.property_loans", k) if not k.startswith("_") else k): v for k, v in st["property_loans"].items()}
    ents = []
    for e in st.get("entities") or []:
        if isinstance(e, dict):
            e = dict(e); e["group"] = fn("tax.entities", e.get("group", "")); ents.append(e)
        else:
            ents.append(fn("tax.entities", e))
    st["entities"] = ents


def export_package(config: dict, name: str = "Kontor-Einstellungen", strip_uuids: bool = False,
                   ledger: Optional[Ledger] = None) -> dict:
    """Einstellungen als weitergebbares Paket. strip_uuids: Kontoreferenzen als Pfad (wenn ein Ledger
    vorliegt) bzw. Name statt UUID -- fuer eine andere MoneyMoney-Installation. The planning is never in it (it holds your
    own figures; a backup carries it)."""
    cfg = copy.deepcopy(merged_config(config))
    cfg.pop("ui", None)
    cfg.pop("updates", None)
    cfg.pop("not_book", None)                 # decisions about bookings in your MoneyMoney: they stay here
    cfg.pop("deadlines", None)                # your own dates and ticks, too
    for k in KEPT_TAX:                        # ... and so do your years at the turn of the year (payments, IBANs of who paid) and
        (cfg.get("tax") or {}).pop(k, None)   # the VAT returns you filed (your figures)
    cfg.pop("assistant", None)                # so do the assistant's rights
    cfg.pop("dry_run", None)                  # and what Kontor may write into your MoneyMoney without asking: set here, by you
    (cfg.get("receipts") or {}).pop("folder_confirmed", None)
    (cfg.get("cashflow") or {}).pop("recipient_to_account", None)       # so do your recipients (their IBANs)
    (cfg.get("receipts") or {}).pop("folder", None)
    for im in (cfg.get("real_estate") or []) + (cfg.get("investments") or []):   # ... and the files you linked to an investment: paths on this Mac
        if isinstance(im, dict):
            im.pop("documents", None)
    for b in cfg.get("areas") or []:              # ... and an area's logo (a path on this Mac, too)
        if isinstance(b, dict) and isinstance(b.get("letterhead"), dict):
            b["letterhead"].pop("logo", None)
    for g in cfg.get("companies") or []:          # ... nor how you value a company: multiples, adjustments, market values are your figures
        if isinstance(g, dict):
            g.pop("valuation", None)
    ids = {str(b.get("id")) for b in cfg.get("areas") or [] if isinstance(b, dict)}
    if ids:                                   # rules of companies whose area no longer exists do not travel along
        cfg["companies"] = [g for g in cfg.get("companies") or [] if isinstance(g, dict) and str(g.get("area")) in ids]
    if strip_uuids:
        def strip(field: str, r: str) -> str:
            if "|" not in r:
                return r
            uuid, label = (x.strip() for x in r.split("|", 1))
            if ledger is not None and uuid in ledger.accounts:
                return ledger.accounts[uuid].path
            return label
        _walk_refs(cfg, strip)
        mm_categories.without_ids(cfg)            # (nor the ids of this MoneyMoney's categories beside the rules: their paths say them)
    return {"kontor_package": 1, "name": name, "version": version(), "created": datetime.now().strftime("%Y-%m-%d"), "config": cfg}


FILE_FORMAT_SINCE = (3, 18, 0)        # packages and backups: only from this version on (nothing older is read or converted)


def check_file_version(d: dict) -> None:
    """A package or backup written by a Kontor before FILE_FORMAT_SINCE: refused with a clear message, nothing is read from
    it. A file without a version (a configuration written by hand) counts as current -- and so does one this very version
    wrote (it is in the form this code reads, whatever its number)."""
    v = d.get("version") if isinstance(d, dict) else None
    if not v or str(v) == version():
        return
    try:
        old = tuple(int(x) for x in str(v).split(".")[:3]) < FILE_FORMAT_SINCE
    except ValueError:
        old = True
    if old:
        raise ValueError(tr("s_datei_zu_alt", str(v), ".".join(map(str, FILE_FORMAT_SINCE))))


def keep_documents(cfg: dict, stored: dict) -> dict:
    """Settings as sent or read from a file, with each investment's links to files on this Mac ("documents": a property's,
    another investment's) and each area's logo (letterhead.logo) as they are stored -- whatever was sent for them (one not there
    yet gets none): they are set only by "doc_add" (/api/properties, /api/investments: at the Mac by a path, from an added iPhone
    a file it has, the same one found on the Mac) and the logo by settings saved at the Mac, never by a package and never by
    settings sent from another device."""
    for key in ("real_estate", "investments"):
        if not isinstance(cfg.get(key), list):
            continue
        was = {str(x.get("id")): x for x in stored.get(key) or [] if isinstance(x, dict)}
        out = []
        for im in cfg[key]:
            if isinstance(im, dict):
                im, old = dict(im), was.get(str(im.get("id")))
                if old is not None and "documents" in old:
                    im["documents"] = copy.deepcopy(old["documents"])
                else:
                    im.pop("documents", None)
            out.append(im)
        cfg = dict(cfg, **{key: out})
    return keep_logos(cfg, stored)


def keep_logos(cfg: dict, stored: dict) -> dict:
    """Settings with each area's logo (letterhead.logo: a picture on this Mac, chosen only at the Mac) as stored -- whatever
    was sent or read for it (an area without one stored gets none): neither another device, a package nor a backup points
    Kontor at a file of this Mac."""
    if isinstance(cfg.get("areas"), list):
        was = {str(b.get("id")): b for b in stored.get("areas") or [] if isinstance(b, dict)}
        out = []
        for b in cfg["areas"]:
            if isinstance(b, dict) and isinstance(b.get("letterhead"), dict):
                old_lh = (was.get(str(b.get("id"))) or {}).get("letterhead")
                old = old_lh.get("logo") if isinstance(old_lh, dict) else None
                lh = dict(b["letterhead"])
                if isinstance(old, str) and old:
                    lh["logo"] = old
                else:
                    lh.pop("logo", None)
                b = dict(b, letterhead=lh)
            out.append(b)
        cfg = dict(cfg, areas=out)
    return cfg


def _checked_properties(items, report: List[str]) -> List[dict]:
    """The properties of a package: the inputs of each calculation through the same check as when you save one on the page
    (realestate.pruefe) -- a text where a number or a day belongs would reach the pages and the figures as it is. A calculation
    that does not pass is left out and named; the property itself stays."""
    out = []
    for im in items if isinstance(items, list) else []:
        if not isinstance(im, dict):
            continue
        calcs = []
        for k in im["calcs"] if isinstance(im.get("calcs"), list) else []:
            try:
                realestate.pruefe(realestate.normalize(k["inputs"]))
            except Exception as e:                           # no entry, no inputs, or of another shape altogether
                why = str(e) if isinstance(e, ValueError) else type(e).__name__
                report.append(tr("s_paket_kalkulation_ausgelassen") % (im.get("name") or im.get("id") or "?", why))
                continue
            calcs.append(k)
        im = dict(im, calcs=calcs)
        if not isinstance(im.get("loan_accounts", {}), dict):
            im.pop("loan_accounts")
        if "depreciation" in im:                         # its register: only what it holds rightly (depreciation.settings)
            im["depreciation"] = depreciation.settings(im["depreciation"])
        out.append(im)
    return out


def import_package(current: dict, pkg: dict, ledger: Optional[Ledger], mode: str = "merge",
                   mapping: Optional[Dict[str, str]] = None) -> Tuple[dict, List[dict], List[str]]:
    """Paket in die Konfiguration uebernehmen. Liefert (config, unaufgeloeste Referenzen, Bericht)."""
    if not isinstance(pkg, dict) or not isinstance(pkg.get("config"), dict):
        raise ValueError(tr("s_keine_einstellungsdatei"))
    check_file_version(pkg)
    inc = _shape(copy.deepcopy(pkg["config"]))      # of the wrong kind: dropped before it could replace a setting of yours
    for k in ("ui", "updates", "not_book", "deadlines", "assistant", "dry_run"):
        inc.pop(k, None)
    if isinstance(inc.get("receipts"), dict):      # where your receipts lie: yours
        for k in ("folder", "folder_confirmed"):
            inc["receipts"].pop(k, None)
    if isinstance(inc.get("cashflow"), dict):
        inc["cashflow"].pop("recipient_to_account", None)
    if isinstance(inc.get("tax"), dict):           # your years at the turn of the year and the VAT returns you filed: yours (no
        for k in KEPT_TAX:                         # export carries them; one that does never replaces them)
            inc["tax"].pop(k, None)
        if isinstance(inc["tax"].get("returns"), dict):      # who files the tax returns: chosen here, today (what was due before is
            mine = (current.get("tax") or {}).get("returns") or {}          # not told as missed) -- the same choice as yours: since when you made it
            for k, c in inc["tax"]["returns"].items():
                c["since"] = mine[k]["since"] if (mine.get(k) or {}).get("by") == c["by"] else date.today().isoformat()
    mapping = mapping or {}
    unresolved: List[dict] = []
    report: List[str] = []
    if "real_estate" in inc:
        inc["real_estate"] = _checked_properties(inc["real_estate"], report)

    def resolve(field: str, ref: str) -> str:
        if not ref:
            return ref
        if ref in mapping and mapping[ref]:
            return mapping[ref]
        if ledger is None:
            return ref
        try:
            a = ledger.resolve(ref)
            return "%s | %s" % (a.uuid, a.name)
        except KeyError:
            label = ref.split("|", 1)[1].strip() if "|" in ref else ref
            if not any(u["ref"] == ref for u in unresolved):
                unresolved.append({"ref": ref, "label": label, "field": field})
            return ref

    _walk_refs(inc, resolve)
    base = copy.deepcopy(merged_config(current))
    if mode == "replace":
        keep = copy.deepcopy((base.get("cashflow") or {}).get("recipient_to_account") or {})
        mine = {k: copy.deepcopy(v) for k, v in (base.get("receipts") or {}).items() if k in ("folder", "folder_confirmed")}
        taxed = {k: copy.deepcopy(v) for k, v in (base.get("tax") or {}).items() if k in KEPT_TAX}
        for k, v in inc.items():
            base[k] = v
            report.append(tr("s_paket_ersetzt") % k)
        if isinstance(base.get("receipts"), dict):               # nor where your receipts lie, nor whether Kontor writes into
            base["receipts"].update(mine)                        # MoneyMoney's comments: these stay as you set them
        if keep and isinstance(base.get("cashflow"), dict):      # a package never carries your recipients: they stay
            base["cashflow"]["recipient_to_account"] = keep
        if taxed and isinstance(base.get("tax"), dict):          # ... nor your years at the turn of the year, nor your filed
            base["tax"].update(taxed)                            # VAT returns
    else:
        for k, v in inc.items():
            if k == "account_mirrors":                   # pair by pair, whichever way round
                pair = lambda m: frozenset(str(m.get(f) or "").split("|")[0].strip() for f in ("a", "b"))
                base.setdefault(k, [])
                have = {pair(x): i for i, x in enumerate(base[k]) if isinstance(x, dict)}
                for item in v or []:
                    if not isinstance(item, dict) or not item.get("a") or not item.get("b"):
                        continue
                    if pair(item) in have:
                        base[k][have[pair(item)]] = item
                        report.append(tr("s_s_s_aktualisiert") % (k, ""))
                    else:
                        have[pair(item)] = len(base[k])
                        base[k].append(item)
                        report.append(tr("s_s_s_hinzugefuegt") % (k, ""))
                continue
            if k == "counter_bookings":                  # rule by rule: the same accounts into the same target are the same rule
                ends = lambda c: (tuple(sorted(a.split("|")[0].strip() for a in rules.counter_accounts(c))), str(c.get("target") or "").split("|")[0].strip())
                base[k] = [x for x in base.get(k) or [] if isinstance(x, dict)]
                have = {ends(x): i for i, x in enumerate(base[k])}
                for item in v or []:
                    if not isinstance(item, dict) or not rules.counter_accounts(item) or not item.get("target"):
                        continue
                    if ends(item) in have:
                        base[k][have[ends(item)]] = item
                        report.append(tr("s_s_s_aktualisiert") % (k, ""))
                    else:
                        have[ends(item)] = len(base[k])
                        base[k].append(item)
                        report.append(tr("s_s_s_hinzugefuegt") % (k, ""))
                continue
            if k == "investments_hidden":                # each once, yours and the package's
                base[k] = list(dict.fromkeys((base.get(k) if isinstance(base.get(k), list) else []) + list(v or [])))
                report.append(tr("s_s_ergaenzt") % k)
                continue
            if k in ("loans", "companies", "areas", "real_estate", "investments"):
                key = {"areas": "id", "real_estate": "id", "investments": "id", "companies": "area"}.get(k, "name")
                existing = {x.get(key): i for i, x in enumerate(base.get(k) or []) if isinstance(x, dict)}
                base.setdefault(k, [])
                for item in v or []:
                    if not isinstance(item, dict):
                        continue
                    if k == "areas" and item.get("main_area"):
                        for x in base[k]:
                            if isinstance(x, dict):
                                x["main_area"] = False
                    if item.get(key) in existing:
                        base[k][existing[item[key]]] = item
                        report.append(tr("s_s_s_aktualisiert") % (k, item.get("name") or item.get(key)))
                    else:
                        base[k].append(item)
                        report.append(tr("s_s_s_hinzugefuegt") % (k, item.get("name") or item.get(key)))
            elif isinstance(v, dict):
                base.setdefault(k, {})
                for kk, vv in v.items():
                    if isinstance(vv, dict) and isinstance(base[k].get(kk), dict):
                        base[k][kk].update(vv)
                    elif isinstance(vv, list) and kk in ("areas", "transfer_categories", "entities"):
                        both = {}                        # each once, a table among them too (tax.entities)
                        for x in (base[k].get(kk) if isinstance(base[k].get(kk), list) else []) + vv:
                            both.setdefault(json.dumps(x, sort_keys=True, default=str), x)
                        base[k][kk] = list(both.values())
                    else:
                        base[k][kk] = vv
                report.append(tr("s_s_ergaenzt") % k)
            else:
                base[k] = v
                report.append(tr("s_paket_gesetzt") % k)
    # how you value a company: a package brings none (your figures), a company that was here keeps its own
    mine_v = {str(g.get("area")): g["valuation"] for g in merged_config(current).get("companies") or [] if isinstance(g, dict) and g.get("valuation")}
    for g in base.get("companies") or []:
        if isinstance(g, dict):
            g.pop("valuation", None)
            if str(g.get("area")) in mine_v:
                g["valuation"] = copy.deepcopy(mine_v[str(g["area"])])
    # links to files on this Mac: a package brings none (paths on another Mac), a property that was here keeps its own
    return merged_config(keep_documents(base, current)), unresolved, report


# ---------------------------------------------------------------------------
# Diagnose
# ---------------------------------------------------------------------------

_IBAN = re.compile(r"\b[A-Z]{2}\d{2}[A-Z0-9 ]{10,32}\b")
_DIGITS = re.compile(r"\d{7,}")


def mask_text(text: str, names: Optional[Dict[str, str]] = None) -> str:
    text = _IBAN.sub(lambda m: m.group(0)[:4] + "…", text)
    text = _DIGITS.sub("#######", text)
    if names:
        for n in sorted(names, key=len, reverse=True):
            if len(n) >= 3:
                text = text.replace(n, names[n])
    return text


# What the diagnostics file without names says of your settings: only what is listed here in clear -- everything else (tenants, partners,
# addresses, rents, amounts, notes, category names) as its kind: "…" a text, "#" a number. A new setting is covered by itself.
_DIAG_FIGURES = ("schedule", "updates", "reminders", "dry_run", "assign_from", "assign_to", "balance", "not_book", "deadlines")          # sections whose numbers are no amounts
_DIAG_TEXTS = {"kind", "form", "mode", "basis", "settlement", "model", "check_mode", "repo", "effective", "view", "maturity_kind", "direction", "method"}
_DIAG_BY_NAME = {"positions", "names", "category_to_account", "recipient_to_account", "property_loans", "loan_accounts", "roles", "history_source", "done", "depreciation",
                 "vat_rates", "vat_of", "year_of", "penalties", "tx"}          # tables whose keys are names, ids or categories of yours
_DIAG_KEY = re.compile(r"[a-z][a-z0-9_]{0,39}")
_DIAG_RUN_TEXT = re.compile(r"[a-z_]{0,20}|\d{4}-\d{2}-\d{2}(?:[ T]\d{2}:\d{2}(?::\d{2})?)?")          # ok, error, a time
_DIAG_PLAIN = re.compile(r"(?:[0-9A-Fa-f]{8} \| )?(?:Konto|Bereich|Gruppe)\d+|\d{4}-\d{2}(?:-\d{2})?|")


def _diag(v: Any, key: str = "", figures: bool = False) -> Any:
    """A setting for the diagnostics file without names: its form, and in clear what the lists above allow."""
    if isinstance(v, dict):
        named = key in _DIAG_BY_NAME or not all(isinstance(k, str) and _DIAG_KEY.fullmatch(k) for k in v)
        return {("%d" % i if named else k): _diag(x, key if named else k, figures) for i, (k, x) in enumerate(v.items())}
    if isinstance(v, (list, tuple)):
        return [_diag(x, key, figures) for x in v]
    if v is None or isinstance(v, bool):
        return v
    if isinstance(v, (int, float)):
        return v if figures else "#"
    s = str(v)
    return s if _DIAG_PLAIN.fullmatch(s) or key in _DIAG_TEXTS and re.fullmatch(r"[A-Za-z0-9_/-]{1,40}", s) else "…"


def _diag_run(v: Any) -> Any:
    """A run's result for the diagnostics file without names: how many of each, of its texts only when and how it ended (its notes
    and errors name accounts, groups, loans, partners and amounts)."""
    if isinstance(v, str):
        return v if _DIAG_RUN_TEXT.fullmatch(v) else "…"
    if not isinstance(v, dict):
        return len(v) if isinstance(v, (list, tuple)) else v
    return {k: len(x) if isinstance(x, (list, dict)) else _diag_run(x) for k, x in v.items()}


def diagnose(store: Store, data_dir: str, config: dict, status: dict, mask_names: bool = True, lines: int = 400) -> str:
    cfg = copy.deepcopy(config)
    cfg.pop("ui", None)
    cfg["not_book"] = len(cfg.get("not_book") or [])        # only how many (amounts and texts stay out)
    cfg["deadlines"] = {k: len(v) for k, v in deadlines.clean(cfg.get("deadlines")).items() if k != "calendar"}
    kfd = cfg.get("cashflow") if isinstance(cfg.get("cashflow"), dict) else {}
    if kfd.get("recipient_to_account"):                                # recipients (names, IBANs): only how many per area
        kfd["recipient_to_account"] = {"Bereich%d" % i: len(m or {}) for i, m in enumerate(kfd["recipient_to_account"].values())}
    names: Dict[str, str] = {}
    if mask_names:
        ds = store.load("dataset.json", {}) or {}
        for i, k in enumerate(ds.get("accounts") or []):
            names[k["name"]] = "Konto%02d" % i
        for seg in dict.fromkeys(s for k in ds.get("accounts") or [] for s in str(k.get("path") or "").split(" / ")):          # (the groups above them)
            if seg and seg not in names:
                names[seg] = "Gruppe%02d" % len(names)
        for i, k in enumerate((ds.get("area_names") or {}).values()):
            names[k] = "Bereich%d" % i
        for l in cfg.get("loans") or []:
            if (l.get("detection") or {}).get("counter_iban"):
                l["detection"]["counter_iban"] = tr("s_iban")
        for c in cfg.get("counter_bookings") or []:
            if isinstance(c, dict) and c.get("ibans"):
                c["ibans"] = [tr("s_iban")] * len(c["ibans"]) if isinstance(c["ibans"], list) else tr("s_iban")
    _walk_refs(cfg, lambda f, r: ((r.split("|", 1)[0].strip()[:8] + " | " + mask_text(r.split("|", 1)[1].strip(), names))
                                  if "|" in r else mask_text(r, names)))
    if mask_names:
        cfg = {k: _diag(v, k, k in _DIAG_FIGURES) for k, v in cfg.items()}
    state = store.load("state.json", {}) or {}
    st = copy.deepcopy(status)
    for k in ("last_result", "last_run"):
        if isinstance(st.get(k), dict):
            st[k] = {kk: vv for kk, vv in st[k].items() if kk != "proposals"}
            if mask_names:
                st[k] = _diag_run(st[k])
    if mask_names and isinstance(st.get("receipts"), dict):
        st["receipts"] = {"folder": "…"}
    if mask_names and isinstance((st.get("moneymoney") or {}).get("problem_text"), (str, dict)):          # (the last sync's trouble in words)
        st["moneymoney"]["problem_text"] = _diag_run(st["moneymoney"]["problem_text"])
    last_run = _diag_run(state.get("last_run")) if mask_names else state.get("last_run")
    history = (state.get("history_source") or [])[-10:]
    if mask_names:
        history = [_diag_run(x) for x in history]
    home = os.path.expanduser("~")

    def m(text: str) -> str:
        text = mask_text(text, names)
        return text.replace(home, "~") if home and home != "/" else text

    out = ["Kontor-Diagnose %s" % datetime.now().strftime("%Y-%m-%d %H:%M"),
           "Version %s, Python %s, %s %s" % (version(), platform.python_version(), platform.system(), platform.release()),
           "Status: " + m(json.dumps(st, ensure_ascii=False, default=str)),
           "Konfiguration (Namen %s): %s" % ("maskiert" if mask_names else tr("s_im_klartext"), m(json.dumps(cfg, ensure_ascii=False, indent=1))),
           tr("s_letzter_lauf") + m(json.dumps(last_run, ensure_ascii=False, default=str)),
           "Verlauf: " + m(json.dumps(history, ensure_ascii=False, default=str)),
           "--- Protokoll (letzte %d Zeilen) ---" % lines]
    try:
        with open(os.path.join(data_dir, "kontor.log"), encoding="utf-8", errors="replace") as f:
            out += [m(l.rstrip("\n")) for l in f.readlines()[-lines:]]
    except FileNotFoundError:
        out.append(tr("s_kein_protokoll"))
    return "\n".join(out)
