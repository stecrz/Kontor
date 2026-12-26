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


def booking_category(categories: Optional[List[Dict[str, Any]]], name: str) -> Optional[str]:
    """The category of a booking Kontor makes (a rule's setting), as it goes to MoneyMoney -- None: MoneyMoney has none such, the
    booking goes without one (its category tree is never touched). The check of the settings and the writing both ask here, so
    they see the same: a category's id goes as it is; a name alone or a path only if exactly that one is in MoneyMoney (also
    given as 'A / B' or 'A \u203a B', or in MoneyMoney's own writing: resolve), and then always written MoneyMoney's way ('A\\B',
    a name as there: mm_text). Never a path that is not there because its last part happens to be a category's name."""
    name = str(name or "").strip()
    cats = [c for c in categories or [] if isinstance(c, dict)]
    if not name:
        return None
    if any(name == str(c.get("uuid") or "") for c in cats):
        return name
    read = as_read(name)                 # set before Kontor read " / " within a name as its look-alike (mm_bridge.as_read): still that one
    # (also against a list read before Kontor read names so: stored by an older version)
    hit = next((c for c in cats if read in (str(c.get("name") or ""), as_read(mm_text(c, "name")))), None)
    if hit is not None:
        return mm_text(hit, "name")
    idx = index(cats)
    c = idx.get(norm_cat(resolve(idx, name)))
    return c["mm_path"] if c is not None else None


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
