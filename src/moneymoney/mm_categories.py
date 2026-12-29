"""Kategorien nach MoneyMoney zurueckschreiben.

Geschrieben wird nur das Kategoriefeld einzelner Umsaetze (setTransaction, per Kategorie-UUID) -- keine Betraege,
Daten, Loeschungen, keine Kategorien oder Regeln. Vor jedem Schreiben liest Kontor den Umsatz frisch aus MoneyMoney und
schreibt nur, wenn er noch so aussieht wie in Kontor (gleiches Konto, Datum, Betrag, Name) und
  - (eine Zuordnung, die in Kontor wartete: "expect") noch genau die Kategorie zeigt, die er bei deiner Zuordnung zeigte (bzw.
    die Kontor fuer deine vorige Entscheidung seitdem eingetragen hat) -- alles andere ist inzwischen in MoneyMoney geaendert:
    nie ueberschrieben, oder
  - noch keine Kategorie hat, oder
  - die Kategorie traegt, die Kontor selbst zuletzt geschrieben hat -- fuer genau diesen Umsatz (das Protokoll merkt sich Konto,
    Datum, Betrag und Name: unter derselben Nummer kann spaeter ein anderer stehen), oder
  - die Ueberschreibung einer fremden Kategorie ausdruecklich bestaetigt wurde und MoneyMoney noch genau die Kategorie
    zeigt, die bei der Bestaetigung zu sehen war.
Jede geschriebene Aenderung landet im Protokoll (state.json, mm_category_log: Umsatz -> zuletzt geschriebene Kategorie).
"""
from __future__ import annotations

import copy
import logging
from collections import defaultdict
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Tuple

from mm_bridge import MoneyMoneyError, MoneyMoneyLocked, MoneyMoneyNotPermitted, MoneyMoneyNotRunning, MoneyMoneyTimeout, as_read, local_date
from model import Ledger, norm_cat

log = logging.getLogger("kontor.mmcat")

LOG_KEY = "mm_category_log"
LOG_MAX = 20000
LOG_STEP = 25        # while writing many: the log is kept after every so many
TRIED_KEY = "mm_category_tried"      # state.json: what MoneyMoney did not answer in time -- entered or not, the next sync finds out
TRIED_MAX = 2000


def with_paths(categories: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """MoneyMoney liefert die Kategorien als flache Liste mit Einrueckung (ohne Pfad): Pfad 'A\\B\\C' daraus bilden -- und
    daneben MoneyMoneys eigenen ("mm_path", wo ein Name anders geschrieben ist als Kontor ihn liest: mm_bridge.read_names)."""
    stack: List[str] = []
    mm: List[str] = []
    for c in categories or []:
        name = str(c.get("name") or "")
        if not c.get("path"):
            ind = int(c.get("indentation") or 0)
            stack, mm = stack[:ind], mm[:ind]
            c["path"] = "\\".join(stack + [name])
            own = "\\".join(mm + [str(c.get("mm_name") or name)])
            if own != c["path"]:
                c["mm_path"] = own
        stack = str(c["path"]).split("\\")
        mm = str(c.get("mm_path") or c["path"]).split("\\")
    return categories


def mm_text(c: Dict[str, Any], key: str) -> str:
    """A category's name or path as MoneyMoney writes it (what Kontor sends there; held beside the one Kontor reads)."""
    return str(c.get("mm_" + key) or c.get(key) or "")


def index(categories: List[Dict[str, Any]]) -> Dict[str, Dict[str, Any]]:
    """Normierter Pfad ('A / B') -> {uuid, path, mm_path, group, default} der Kategorien in MoneyMoney (mm_path: wie MoneyMoney
    ihn schreibt -- das geht dorthin)."""
    out: Dict[str, Dict[str, Any]] = {}
    for c in categories or []:
        p = norm_cat(str(c.get("path") or c.get("name") or ""))
        if p:
            out[p] = {"uuid": str(c.get("uuid") or ""), "path": str(c.get("path") or c.get("name") or ""),
                      "mm_path": mm_text(c, "path") or mm_text(c, "name"), "group": bool(c.get("group")), "default": bool(c.get("default"))}
    return out


def _levels(path: str) -> str:
    """A path with every look-alike of mm_bridge.as_read read as the separator it stands for: how a path in MoneyMoney's own
    writing compares (a name with " / " is several levels here)."""
    return norm_cat(str(path).replace("\u2215", "/").replace("\u02c3", "\u203a"))


def resolve(idx: Dict[str, Dict[str, Any]], path: str) -> str:
    """A category you typed (or the assistant wrote) as Kontor holds it: as it is when Kontor holds one so (its own writing comes
    first, as the pages show it); else read as MoneyMoney writes it ('A\\B'); else the one category whose path, written MoneyMoney's
    way, is this ("Ausgaben \u203a Steuern / Abgaben \u203a Grundsteuer" for the name "Steuern / Abgaben") -- never one of two that
    would both fit so; else as it is (refused as lacking where it is checked)."""
    if not path or norm_cat(path) in idx:
        return path
    read = norm_cat(as_read(path))                       # MoneyMoney's 'A\\B' (the levels by backslash, the names as there)
    if read in idx:
        return read
    want = _levels(path)
    hits = [p for p in idx if _levels(p) == want]
    return hits[0] if len(hits) == 1 else path


def assignable(idx: Dict[str, Dict[str, Any]], path: str) -> Optional[str]:
    """Grund, warum `path` in MoneyMoney nicht gesetzt werden kann (None = geht): fehlt, Ordner, Standardkategorie."""
    c = idx.get(norm_cat(path))
    if c is None:
        return "lacking"
    if c["group"]:
        return "folder"
    if c["default"]:
        return "default"
    return None


def _meant(categories: Optional[List[Dict[str, Any]]], setting: Any, uid: Any = "") -> Tuple[Optional[Dict[str, Any]], int, str]:
    """meant, and how the setting names it: "id", "path" or "name" ("" for none)."""
    text, uid = str(setting or "").strip(), str(uid or "").strip()
    leaves = [c for c in categories or [] if isinstance(c, dict) and not c.get("group")]
    read = as_read(text)                 # (" / " within a name as its look-alike: mm_bridge.as_read)
    levels = lambda p: "\\".join(x.strip() for x in str(p or "").split("\\") if x.strip())
    held = lambda c: levels(c.get("path") or c.get("name"))
    path = lambda c: norm_cat(str(c.get("path") or c.get("name") or ""))
    whole = ("path", lambda c: "\\" in text and held(c) in (levels(text), levels(read)) and held(c) != "")
    steps: Tuple[Tuple[str, Any], ...] = (
        ("id", lambda c: text == str(c.get("uuid") or "")), whole,
        # (also against a list read before Kontor read names so: stored by an older version)
        ("name", lambda c: read in (str(c.get("name") or ""), as_read(mm_text(c, "name")))),
        ("path", lambda c: path(c) in (norm_cat(text), norm_cat(read)) and path(c) != ""),
        ("path", lambda c: _levels(path(c)) == _levels(text) != ""))
    if uid and text:                     # (nothing set is no category, whatever stands beside it)
        mine = [c for c in leaves if str(c.get("uuid") or "") == uid]
        if mine:
            return (mine[0] if len(mine) == 1 else None), len(mine), "id" if text == uid else "path"
        steps = (whole,)                 # its category is gone: only one at that very place again -- never another of its name
    for how, step in steps if text else ():
        hits = [c for c in leaves if step(c)]
        if hits:
            return (hits[0] if len(hits) == 1 else None), len(hits), how
    return None, 0, ""


def meant(categories: Optional[List[Dict[str, Any]]], setting: Any, uid: Any = "") -> Tuple[Optional[Dict[str, Any]], int]:
    """The one category of MoneyMoney a booking rule's setting means, and how many it could be (0: none such; more than one: not
    said which -- then never one of them). Everything that reads such a setting asks here -- the check of the settings, the
    booking, following a rename, and the page (catFind in web/app.js, the same steps) --, so all of them read it alike.
    With the id the rule keeps beside it (uid: follow_rules), that category is it, whatever it is named and wherever it lies
    now; gone from MoneyMoney, only a category at the very place the text names takes over (made again there), never another
    one of its name. From the text alone, in this order, the first that finds any decides:
    1. a category's id;
    2. its whole path as the settings hold it ('A\\B'; at the top of the tree '\\A': rule_text);
    3. a name alone, as rules held it before they held paths: the category named so, wherever it lies (" / " within its name too);
    4. its whole path as Kontor writes it ('A / B', 'A \u203a B') or in MoneyMoney's own writing.
    A folder takes no booking and is never meant. Two with one path, or several of one name, are not told apart."""
    return _meant(categories, setting, uid)[:2]


def rule_texts(categories: Optional[List[Dict[str, Any]]]) -> List[str]:
    """What a rule holds as text for each category of the list: its whole path, at the top of the tree with the sign before it
    ('\\Zinsen': a name alone means every category of that name) -- always a path, never an id (what reads the text as a path
    still can: the planned ledger, interest you booked yourself). Two categories at one very place are told apart by the id
    the rule keeps beside the text (keep), which every booking carries along. "" for a folder: it takes no booking."""
    cats = [c if isinstance(c, dict) else {"group": True} for c in categories or []]
    path = lambda c: "\\".join(x.strip() for x in str(c.get("path") or c.get("name") or "").split("\\") if x.strip())
    return ["" if c.get("group") or not path(c) else path(c) if "\\" in path(c) else "\\" + path(c) for c in cats]


def rule_text(c: Dict[str, Any], categories: Optional[List[Dict[str, Any]]]) -> str:
    """rule_texts for one category of the list."""
    return next((t for x, t in zip(categories or [], rule_texts(categories)) if x is c), "")


def own_ids(categories: Optional[List[Dict[str, Any]]]) -> List[str]:
    """Per row of the list the id a rule can keep it by: its id, if no other row has it -- else "" (a list read long ago has
    none; MoneyMoney gives each its own)."""
    ids = [str(c.get("uuid") or "") if isinstance(c, dict) else "" for c in categories or []]
    n = defaultdict(int)
    for u in ids:
        n[u] += 1
    return [u if u and n[u] == 1 else "" for u in ids]


def own_id(c: Optional[Dict[str, Any]], categories: Optional[List[Dict[str, Any]]]) -> str:
    """own_ids for one category of the list."""
    return next((u for x, u in zip(categories or [], own_ids(categories)) if x is c), "")


def _sent(c: Dict[str, Any], cats: List[Dict[str, Any]], how: str) -> Optional[str]:
    """One category as it goes to MoneyMoney -- in the form the setting names it (how: its id, its path there, its name there),
    but only while MoneyMoney can read no other one from that text, however it reads (capitals and blanks at the ends not
    counted): a name only while nothing else there (a folder too) has it; a path ('A\\B') only while no other's path is this or
    ends on it; else its id. None: it has no id of its own either -- then nothing says which one."""
    name, path, uid = mm_text(c, "name"), mm_text(c, "path") or mm_text(c, "name"), str(c.get("uuid") or "")
    same = lambda s: "\\".join(x.strip() for x in str(s or "").casefold().split("\\"))
    others = [o for o in cats if o is not c]
    names = lambda o: {same(mm_text(o, "name")), same(o.get("name"))}
    paths = lambda o: {same(mm_text(o, "path") or mm_text(o, "name")), same(o.get("path") or o.get("name"))}
    uid = uid if uid and not any(str(o.get("uuid") or "") == uid for o in others) else ""
    alone = bool(name.strip()) and "\\" not in name and not any(names(o) & names(c) for o in others)
    whole = "\\" in path and not any(p == q or p.endswith("\\" + q) for o in others for p in paths(o) | names(o) for q in paths(c))
    if how == "id" and uid:
        return uid
    if alone and (how == "name" or "\\" not in path):
        return name
    return path if whole else uid or None


def booking_category(categories: Optional[List[Dict[str, Any]]], name: str, uid: Any = "") -> Optional[str]:
    """The category of a booking Kontor makes (a rule's setting, with the id the rule keeps beside it: kept), as it goes to
    MoneyMoney -- None: MoneyMoney has none such, or several it could be; the booking goes without one (its category tree is
    never touched). The check of the settings and the writing both ask here, so they see the same. Which category the setting
    means: meant -- never a path that is not there because its last part happens to be a category's name, never one of several
    that have the name ("Zinsen" under every property), never a folder, never another one in place of one deleted. How it is
    written for MoneyMoney: _sent -- its name as there, its path as there ('A\\B'), or its id."""
    cats = [c for c in categories or [] if isinstance(c, dict)]
    c, _n, how = _meant(cats, name, uid)
    return _sent(c, cats, how) if c is not None else None


def known(categories: Optional[List[Dict[str, Any]]], text: str) -> bool:
    """Whether MoneyMoney has a category or a folder of this name or path at all (what a property names as its own: a folder,
    mostly -- no booking goes there, so it is not asked which one)."""
    text = str(text or "").strip()
    cats = [c for c in categories or [] if isinstance(c, dict)]
    read = as_read(text)
    if not text or any(read in (str(c.get("name") or ""), as_read(mm_text(c, "name"))) or text == str(c.get("uuid") or "") for c in cats):
        return bool(text)
    idx = index(cats)
    return norm_cat(resolve(idx, text)) in idx


def rule_setting(categories: Optional[List[Dict[str, Any]]], text: Any) -> Tuple[str, str, int]:
    """What a booking rule holds for a category given as text (by the assistant; a page sends its choice as it is): rule_text of
    the one it means, what stands beside it (keep: its id), and how many it could be -- "" with 0: none such, with more: several
    (or two not told apart)."""
    c, n = meant(categories, text)
    if c is not None and "\\" not in str(text) and str(text).strip() != str(c.get("uuid") or ""):          # (typed: "Haus / Zinsen" is a name, and the path of "Zinsen" in the folder "Haus" -- asked which)
        alike = [x for x in categories or [] if isinstance(x, dict) and not x.get("group") and x is not c and norm_cat(str(x.get("path") or "")) == norm_cat(str(text))]
        if alike:
            return "", "", 1 + len(alike)
    held, own = (rule_text(c, categories), own_id(c, categories)) if c is not None else ("", "")
    return (held, keep(own, held), 1) if c is not None and meant(categories, held, own)[0] is c else ("", "", max(n, 2) if c is not None else n)


LOAN_CATEGORIES = {"category_repayment": "Umbuchung", "category_interest": "Zinsen"}     # (what a loan books into while nothing is set: rules.plan_loan)


def keep(uid: str, text: str) -> str:
    """What a rule holds beside its category's text (under <key>_id): the category's id, and the text it was set for."""
    return "%s|%s" % (uid, text) if uid and text else ""


def kept(text: Any, held: Any) -> str:
    """The id a rule keeps for its category -- only while its text is the one the id was set for (keep). Whatever changes the
    text alone (a page loaded before an update, settings from elsewhere, an edit by hand) is read by its text again: never
    the category the rule held before under the text it holds now."""
    uid, _, was = (held if isinstance(held, str) else "").partition("|")
    return uid if uid and isinstance(text, str) and text and was == text else ""


def rule_categories(config: dict) -> List[Tuple[dict, str, str, str]]:
    """Where your booking rules hold a category a booking goes into: [(the settings it stands in, its key, what holds there, the
    category's id kept beside it under <key>_id -- kept: only while it was set for that text)] -- loans (also the names that hold while nothing is set), value rules, account
    mirrors, counter bookings."""
    dicts = lambda v: [x for x in v if isinstance(x, dict)] if isinstance(v, list) else []
    out: List[Tuple[dict, str, Any, Any]] = []
    for x in dicts(config.get("loans")):
        bk = x.get("booking") if isinstance(x.get("booking"), dict) else {}
        out += [(x, "booking." + k, bk.get(k, d), bk.get(k + "_id")) for k, d in LOAN_CATEGORIES.items()]
    out += [(x, "category", x.get("category"), x.get("category_id")) for part in ("companies", "account_mirrors", "counter_bookings") for x in dicts(config.get(part))]
    return [(d, k, v, kept(v, u)) for d, k, v, u in out if isinstance(v, str) and v.strip()]


def without_ids(config: dict) -> dict:
    """Settings that go to another MoneyMoney (a package): each rule's category by its text alone -- the id kept beside it is
    this MoneyMoney's and says nothing there (in place; the Kontor that reads the package keeps its own from the text)."""
    dicts = lambda v: [x for x in v if isinstance(x, dict)] if isinstance(v, list) else []
    for x in dicts(config.get("loans")):
        if isinstance(x.get("booking"), dict):
            for k in LOAN_CATEGORIES:
                x["booking"].pop(k + "_id", None)
    for part in ("companies", "account_mirrors", "counter_bookings"):
        for x in dicts(config.get(part)):
            x.pop("category_id", None)
    return config


def follow_rules(config: dict, categories: Optional[List[Dict[str, Any]]]) -> Optional[dict]:
    """The categories your booking rules book into, against MoneyMoney's tree as just read -- before anything is planned or
    booked from it, and as often as wanted (the same again changes nothing; no tree from before is needed). Each rule keeps the
    id of the one category it means beside its text: a setting that says one (meant) gets it; from then on that category is it,
    renamed, moved, or with others of its name beside it -- and its text is that category's whole path as it lies now
    (rule_text: never a name alone, never an id). Every booking of the rule carries both (Proposal.category_id), so a category
    deleted never turns into another one of its name. What means none or several stays as it is, never one of them. Returns
    the changed settings, or None."""
    cats = [c for c in categories or [] if isinstance(c, dict)]
    todo = []
    for i, (_d, key, was, uid) in enumerate(rule_categories(config) if cats else []):
        c, _n = meant(cats, was, uid)
        now = own_id(c, cats)
        if not now:
            continue                     # (none or several; or it has no id of its own: nothing to keep it by)
        text = rule_text(c, cats)
        if text and (text, now) != (was, uid):
            todo.append((i, text, now))
    if not todo:
        return None
    cfg = copy.deepcopy(config)
    held = rule_categories(cfg)
    for i, text, now in todo:
        d, key = held[i][0], held[i][1]
        if key.startswith("booking."):
            d["booking"] = dict(d["booking"] if isinstance(d.get("booking"), dict) else {}, **{key[8:]: text, key[8:] + "_id": keep(now, text)})
        else:
            d[key], d[key + "_id"] = text, keep(now, text)
    return cfg


def _mm_cat(raw: Dict[str, Any]) -> str:
    """The category in MoneyMoney's fresh export; its default category ("Unkategorisiert") counts as none."""
    from categorize import STANDARD              # imported late (categorize -> model only)
    p = norm_cat(str(raw.get("categoryPath") or raw.get("category") or ""))
    return "" if p in STANDARD else p


def _fresh(bridge, account: str, txs) -> Dict[int, Dict[str, Any]]:
    """Fresh from MoneyMoney: only this account, only the days of these transactions (booking and value date)."""
    days = [d for t in txs for d in (t.booking_date, t.value_date) if d]
    return {int(r.get("id") or 0): r for r in bridge.export_transactions(min(days) - timedelta(days=7), max(days) + timedelta(days=7), account=account)}


def write(bridge, ledger: Ledger, items: List[Dict[str, Any]], idx: Dict[str, Dict[str, Any]],
          own: Dict[str, Dict[str, Any]], allow_default: bool = False, only_own: bool = False, only_empty: bool = False,
          log_written=None, stands=None) -> Dict[str, Any]:
    """items: [{id, new, old (what MoneyMoney showed, canonical), overwrite, expect, r (the rule of yours it comes from: kept in
    what was written)}] -- expect (an assignment that waited in
    Kontor): written only where MoneyMoney shows exactly this category (canonical, '' none) -- anything else is foreign
    (changed in MoneyMoney since you assigned; Kontor's own entry from before your decision too).
    Returns {written: [{id, old, new, t (the transaction, categorize.tx_sig)}], waiting: [id] (the category is not in
    MoneyMoney), foreign: [{id, mm}] (another category there, not confirmed), equal: [id], error: [{id, reason}], open: [id] (they
    keep waiting: MoneyMoney stopped answering -- abort: why, waits_for "start" where it is closed or locked --, or their account
    could not be read on its own), dropped: [id] (withdrawn while this writes: stands, asked right before each one), tried: [{id,
    old, new, t}] (among the open ones: sent, but no answer in time, and the read right after did not show it either --
    MoneyMoney may still carry it out; the caller keeps it, note_tried, and the next sync finds out, settle_tried)}
    -- what was written before it stopped is in written. allow_default: MoneyMoney's default category
    may be set (taking back an entry where there was none before). only_own: written only where MoneyMoney shows exactly the
    category Kontor entered last (taking back) -- anything else, none included, counts as foreign. only_empty: written only where
    MoneyMoney shows no category at all (the assistant's card) -- any other, Kontor's own included, counts as foreign.
    log_written(part of written): called while writing, after every LOG_STEP and at the end -- whoever keeps the log
    (remember, forget) does it there. The service does not restart for a new version while this runs
    (App.restart_if_code_changed); if the process dies in the middle all the same (a crash, the Mac switched off), up to
    LOG_STEP - 1 categories can be in MoneyMoney without being in the log -- not to take back under Eingetragen then. Those of a rule
    of yours are kept beforehand (App._flush_pending: tried), so they are found in MoneyMoney and logged at the next start."""
    from categorize import tx_sig                    # imported late (categorize -> model only)
    res: Dict[str, Any] = {"written": [], "waiting": [], "foreign": [], "equal": [], "error": [], "open": [], "tried": [], "dropped": []}
    unlogged: List[Dict[str, Any]] = []

    def logged() -> None:
        if log_written and unlogged:
            log_written(list(unlogged))
        del unlogged[:]

    def wrote(t, cur: str, neu: str, rule: dict) -> None:
        w = dict({"id": t.id, "old": cur, "new": neu, "t": tx_sig(t)}, **rule)
        res["written"].append(w)
        unlogged.append(w)
        if len(unlogged) >= LOG_STEP:
            logged()
    by_id = {t.id: t for t in ledger.txs if t.id > 0}
    todo: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for it in items:
        t = by_id.get(int(it["id"]))
        if t is None:
            res["error"].append({"id": it["id"], "reason": "unknown"})
            continue
        why = assignable(idx, it["new"])
        if why == "default" and allow_default:
            why = None
        if why == "lacking":
            res["waiting"].append(t.id)
            continue
        if why:
            res["error"].append({"id": t.id, "reason": why})
            continue
        todo[t.account_uuid].append(dict(it, tx=t))
    accounts = list(todo.items())
    try:
        for n, (acc, its) in enumerate(accounts):
            try:
                fresh = _fresh(bridge, acc, [it["tx"] for it in its])
            except (MoneyMoneyNotRunning, MoneyMoneyLocked, MoneyMoneyNotPermitted, MoneyMoneyTimeout) as e:
                res["abort"] = str(e)                        # MoneyMoney itself cannot be asked now: everything else waits
                if isinstance(e, (MoneyMoneyNotRunning, MoneyMoneyLocked)):
                    res["waits_for"] = "start"               # (closed or locked: tried again as soon as it runs unlocked)
                res["open"] += [it["tx"].id for _, rest in accounts[n:] for it in rest]
                break
            except MoneyMoneyError as e:                     # only this account is not exported on its own (core._read_accounts
                log.warning("Categories: account %s not read on its own (%s) -- its assignments wait", acc[:8], str(e)[:80])
                res["open"] += [it["tx"].id for it in its]   # knows such): its assignments wait, the other accounts go on
                continue
            for k, it in enumerate(its):
                t, neu, rule = it["tx"], norm_cat(it["new"]), {"r": it["r"]} if it.get("r") else {}
                if stands is not None and not stands(t.id):
                    res["dropped"].append(t.id); continue
                r = fresh.get(t.id)
                if r is None:
                    res["error"].append({"id": t.id, "reason": "not_found"}); continue
                if not _same(r, t):
                    res["error"].append({"id": t.id, "reason": "differs"}); continue
                cur = _mm_cat(r)
                if cur == neu:
                    res["equal"].append(t.id); continue
                mine = own_category(own, t)
                if it.get("expect") is not None:
                    other = cur != norm_cat(it["expect"])
                else:
                    other = bool(cur and cur != mine and not (it.get("overwrite") and cur == norm_cat(it.get("old") or "")))
                if (only_own and (not mine or cur != mine)) or (only_empty and cur) or other:
                    res["foreign"].append({"id": t.id, "mm": cur}); continue
                try:
                    bridge.set_transaction(t.id, category=idx[neu]["uuid"] or idx[neu]["mm_path"])
                except MoneyMoneyError as e:
                    # no answer in time: MoneyMoney may have carried it out all the same. Never tried again -- read once more: if it
                    # shows the category now, it is written and logged like any other (to be seen under Eingetragen, to take back)
                    rest = its[k:]
                    if isinstance(e, MoneyMoneyTimeout) and _shows(bridge, t, neu):
                        wrote(t, cur, neu, rule)
                        rest = its[k + 1:]
                    elif isinstance(e, MoneyMoneyTimeout):       # not (yet) there, or MoneyMoney does not answer the read either
                        res["tried"].append(dict({"id": t.id, "old": cur, "new": neu, "t": tx_sig(t)}, **rule))
                    res["abort"] = str(e)
                    if isinstance(e, (MoneyMoneyNotRunning, MoneyMoneyLocked)):
                        res["waits_for"] = "start"
                    res["open"] += [x["tx"].id for x in rest] + [x["tx"].id for _, more in accounts[n + 1:] for x in more]
                    break
                wrote(t, cur, neu, rule)
            if res.get("abort"):
                break
    finally:
        logged()
    if res["written"]:
        log.info("Category set in MoneyMoney for %d transaction(s)", len(res["written"]))
    if res["error"]:
        log.warning("Category not set in MoneyMoney for %d transaction(s): %s", len(res["error"]),
                    ", ".join(sorted({f["reason"] for f in res["error"]})))
    return res


def _same(r: Dict[str, Any], t) -> bool:
    """Is MoneyMoney's row the transaction Kontor holds -- the same account, day, amount, name?"""
    return (str(r.get("accountUuid") or "") == t.account_uuid and local_date(r.get("bookingDate")) == t.booking_date
            and abs(float(r.get("amount") or 0) - t.amount) <= 0.005 and str(r.get("name") or "") == t.name)


def _as_shown(path: str) -> str:
    """A category as _mm_cat reads it back: MoneyMoney's default category ("Unkategorisiert") is none."""
    from categorize import STANDARD              # imported late (categorize -> model only)
    p = norm_cat(path or "")
    return "" if p in STANDARD else p


def _shows(bridge, t, neu: str) -> bool:
    """Does MoneyMoney, read once more, show this category for the transaction? (False also when it cannot be read.) Taking
    back to none sets MoneyMoney's default category, which reads back as none."""
    try:
        r = _fresh(bridge, t.account_uuid, [t]).get(t.id)
    except MoneyMoneyError:
        return False
    return r is not None and _mm_cat(r) == _as_shown(neu)


def note_tried(state: dict, tried: List[Dict[str, Any]], undo: bool = False) -> None:
    """Kept in state.json: categories sent to MoneyMoney without an answer in time (write: tried) -- with the category from
    before and the transaction they were sent for. undo: it was a taking back. The newest TRIED_MAX."""
    box = state.setdefault(TRIED_KEY, {})
    for w in tried:
        box.pop(str(w["id"]), None)
        box[str(w["id"])] = dict({"new": w["new"], "old": w["old"], "t": w.get("t")}, **({"undo": 1} if undo else {}), **({"r": w["r"]} if w.get("r") else {}))
    for k in list(box)[:-TRIED_MAX]:
        box.pop(k, None)


def settle_tried(bridge, ledger: Ledger, tried: Dict[str, Dict[str, Any]]) -> Tuple[List[Dict[str, Any]], List[str]]:
    """What became of the categories MoneyMoney did not answer in time: each transaction read fresh, nothing written. Returns
    (carried out, settled). carried out: [{id, old, new, t, undo}] -- MoneyMoney shows exactly the category Kontor sent, for the
    very transaction it was sent for (account, day, amount, name): the caller logs it like any other entry (a taking back: takes
    it out of the log), so it is under Eingetragen and can be taken back, instead of being dropped unseen. settled: the numbers
    of all that are decided either way -- carried out; another category or none there; another transaction under the number by
    now, or none. What cannot be read now is in neither: it stays for the next sync."""
    from categorize import tx_sig                    # imported late (categorize -> model only)
    by_id = {t.id: t for t in ledger.txs if t.id > 0}
    done: List[Dict[str, Any]] = []
    settled: List[str] = []
    todo: Dict[str, List[Any]] = defaultdict(list)
    for tid, e in tried.items():
        t = by_id.get(int(tid)) if str(tid).isdigit() else None
        if t is None or not isinstance(e, dict) or e.get("t") != tx_sig(t):
            settled.append(tid)
            continue
        todo[t.account_uuid].append((tid, e, t))
    for acc, its in todo.items():
        try:
            fresh = _fresh(bridge, acc, [t for _, _, t in its])
        except MoneyMoneyError:
            continue
        for tid, e, t in its:
            r = fresh.get(t.id)
            new = norm_cat(e.get("new") or "")
            if r is not None and _same(r, t) and new and _mm_cat(r) == _as_shown(new):
                done.append(dict({"id": t.id, "old": norm_cat(e.get("old") or ""), "new": new, "t": e.get("t"), "undo": bool(e.get("undo"))},
                                 **({"r": e["r"]} if e.get("r") else {})))
            settled.append(tid)
    return done, settled


def answered(state: dict, ids) -> None:
    """These are settled: no longer among those MoneyMoney did not answer in time (or that were kept before they were sent)."""
    box = state.get(TRIED_KEY) or {}
    for i in ids:
        box.pop(str(i), None)
    if not box:
        state.pop(TRIED_KEY, None)


def own_category(own: Dict[str, Dict[str, Any]], t) -> str:
    """The category Kontor entered last for this transaction (its log) -- '' when it entered none, or entered it for another
    transaction that had this number then (MoneyMoney's database restored or changed since): never Kontor's own to overwrite."""
    from categorize import tx_sig                    # imported late (categorize -> model only)
    e = own.get(str(t.id)) or {}
    return norm_cat(e.get("new") or "") if e.get("t") == tx_sig(t) else ""


def apply_to_ledger(ledger: Ledger, idx: Dict[str, Dict[str, Any]], written: List[Dict[str, Any]]) -> None:
    """Geschriebene Kategorien in den Stand im Speicher uebernehmen (so wie MoneyMoney sie jetzt liefert), damit auch das
    schnelle Lesen (aeltere Umsaetze aus dem Stand) sie kennt. The state counts the change (_cat_rev): what was worked out from
    its categories before -- the category each transaction counts with, the report's figures -- is worked out anew
    (core.prepare_categories), also where nothing else changed (a category taken back)."""
    by_id = {t.id: t for t in ledger.txs if t.id > 0}
    for w in written:
        t = by_id.get(w["id"])
        if t is None:
            continue
        raw = idx[w["new"]]["path"]
        if t.mm_category_path is not None:
            t.mm_category_path = raw
        else:
            t.category_path = raw
            t.category = raw.split("\\")[-1]
        ledger._cat_rev = getattr(ledger, "_cat_rev", 0) + 1


def follow_log(state: dict, moves: Dict[str, str]) -> bool:
    """A category renamed or moved in MoneyMoney (moves: old canonical path -> new, by its id, core.category_moves): what Kontor
    entered there, and what it sent without an answer, names it as it is called now -- still Kontor's own to take back or
    overwrite (the same category), not a foreign one. True when something changed."""
    changed = False
    for key in (LOG_KEY, TRIED_KEY):
        entries = state.get(key) if isinstance(state, dict) else None
        for e in entries.values() if isinstance(entries, dict) else ():
            for f in ("new", "old"):
                p = norm_cat(str(e.get(f) or "")) if isinstance(e, dict) else ""
                if p in moves:
                    e[f], changed = moves[p], True
    return changed


def forget(state: dict, ids) -> None:
    """Taken back: these transactions leave the log (MoneyMoney shows their earlier category again)."""
    lg = state.get(LOG_KEY) or {}
    for i in ids:
        lg.pop(str(i), None)


def remember(state: dict, written: List[Dict[str, Any]]) -> None:
    """Protokoll: Umsatz -> zuletzt von Kontor geschriebene Kategorie (begrenzt auf die neuesten LOG_MAX), mit dem Umsatz, fuer den
    sie geschrieben wurde ("t", categorize.tx_sig) -- "r": von dieser bestaetigten Regel (category_rules)."""
    lg = state.setdefault(LOG_KEY, {})
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    for w in written:
        prev = lg.get(str(w["id"]))          # over Kontor's own entry: "old" stays the category from before Kontor (taking back goes there)
        old = prev.get("old") or "" if prev and prev.get("t") == w.get("t") and norm_cat(prev.get("new") or "") == norm_cat(w["old"] or "") else w["old"]
        lg[str(w["id"])] = dict({"new": w["new"], "old": old, "time": now, "t": w.get("t")}, **({"r": w["r"]} if w.get("r") else {}))
    if len(lg) > LOG_MAX:
        for k, _ in sorted(lg.items(), key=lambda kv: kv[1].get("time") or "")[:len(lg) - LOG_MAX]:
            lg.pop(k, None)
