"""Kategorien nach MoneyMoney zurueckschreiben.

Geschrieben wird nur das Kategoriefeld einzelner Umsaetze (setTransaction, per Kategorie-UUID) -- keine Betraege,
Daten, Loeschungen, keine Kategorien oder Regeln. Vor jedem Schreiben liest Kontor den Umsatz frisch aus MoneyMoney und
schreibt nur, wenn er noch so aussieht wie in Kontor (gleiches Konto, Datum, Betrag, Name) und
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

from mm_bridge import MoneyMoneyError, MoneyMoneyLocked, MoneyMoneyNotPermitted, MoneyMoneyNotRunning, MoneyMoneyTimeout, local_date
from model import Ledger, norm_cat

log = logging.getLogger("kontor.mmcat")

LOG_KEY = "mm_category_log"
LOG_MAX = 20000
LOG_STEP = 25        # while writing many: the log is kept after every so many
TRIED_KEY = "mm_category_tried"      # state.json: what MoneyMoney did not answer in time -- entered or not, the next sync finds out
TRIED_MAX = 2000


def with_paths(categories: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """MoneyMoney liefert die Kategorien als flache Liste mit Einrueckung (ohne Pfad): Pfad 'A\\B\\C' daraus bilden."""
    stack: List[str] = []
    for c in categories or []:
        name = str(c.get("name") or "")
        if not c.get("path"):
            ind = int(c.get("indentation") or 0)
            stack = stack[:ind]
            c["path"] = "\\".join(stack + [name])
        stack = str(c["path"]).split("\\")
    return categories


def index(categories: List[Dict[str, Any]]) -> Dict[str, Dict[str, Any]]:
    """Normierter Pfad ('A / B') -> {uuid, path, group, default} der Kategorien in MoneyMoney."""
    out: Dict[str, Dict[str, Any]] = {}
    for c in categories or []:
        p = norm_cat(str(c.get("path") or c.get("name") or ""))
        if p:
            out[p] = {"uuid": str(c.get("uuid") or ""), "path": str(c.get("path") or c.get("name") or ""),
                      "group": bool(c.get("group")), "default": bool(c.get("default"))}
    return out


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
    they see the same: a category's id or its name alone go as they are (a name as the pages write it); a path only if exactly
    that path is in MoneyMoney, and then written its way ('A\\B' -- also given as 'A / B' or 'A › B'). Never a path that is not
    there because its last part happens to be a category's name."""
    name = str(name or "").strip()
    cats = [c for c in categories or [] if isinstance(c, dict)]
    if not name:
        return None
    if any(name in (str(c.get("uuid") or ""), str(c.get("name") or "")) for c in cats):
        return name
    want = norm_cat(name)
    return next((str(c["path"]) for c in cats if c.get("path") and norm_cat(str(c["path"])) == want), None)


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
          log_written=None) -> Dict[str, Any]:
    """items: [{id, new, old (what MoneyMoney showed, canonical), overwrite}].
    Returns {written: [{id, old, new, t (the transaction, categorize.tx_sig)}], waiting: [id] (the category is not in
    MoneyMoney), foreign: [{id, mm}] (another category there, not confirmed), equal: [id], error: [{id, reason}], open: [id] (they
    keep waiting: MoneyMoney stopped answering -- abort: why --, or their account could not be read on its own), tried: [{id,
    old, new, t}] (among the open ones: sent, but no answer in time, and the read right after did not show it either --
    MoneyMoney may still carry it out; the caller keeps it, note_tried, and the next sync finds out, settle_tried)}
    -- what was written before it stopped is in written. allow_default: MoneyMoney's default category
    may be set (taking back an entry where there was none before). only_own: written only where MoneyMoney shows exactly the
    category Kontor entered last (taking back) -- anything else, none included, counts as foreign. only_empty: written only where
    MoneyMoney shows no category at all (the assistant's card) -- any other, Kontor's own included, counts as foreign.
    log_written(part of written): called while writing, after every LOG_STEP and at the end -- whoever keeps the log
    (remember, forget) does it there. The service does not restart for a new version while this runs
    (App.restart_if_code_changed); if the process dies in the middle all the same (a crash, the Mac switched off), up to
    LOG_STEP - 1 categories can be in MoneyMoney without being in the log -- not to take back under Eingetragen then."""
    from categorize import tx_sig                    # imported late (categorize -> model only)
    res: Dict[str, Any] = {"written": [], "waiting": [], "foreign": [], "equal": [], "error": [], "open": [], "tried": []}
    unlogged: List[Dict[str, Any]] = []

    def logged() -> None:
        if log_written and unlogged:
            log_written(list(unlogged))
        del unlogged[:]

    def wrote(t, cur: str, neu: str) -> None:
        w = {"id": t.id, "old": cur, "new": neu, "t": tx_sig(t)}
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
                res["open"] += [it["tx"].id for _, rest in accounts[n:] for it in rest]
                break
            except MoneyMoneyError as e:                     # only this account is not exported on its own (core._read_accounts
                log.warning("Categories: account %s not read on its own (%s) -- its assignments wait", acc[:8], str(e)[:80])
                res["open"] += [it["tx"].id for it in its]   # knows such): its assignments wait, the other accounts go on
                continue
            for k, it in enumerate(its):
                t, neu = it["tx"], norm_cat(it["new"])
                r = fresh.get(t.id)
                if r is None:
                    res["error"].append({"id": t.id, "reason": "not_found"}); continue
                if not _same(r, t):
                    res["error"].append({"id": t.id, "reason": "differs"}); continue
                cur = _mm_cat(r)
                if cur == neu:
                    res["equal"].append(t.id); continue
                mine = own_category(own, t)
                if (only_own and (not mine or cur != mine)) or (only_empty and cur) or (cur and cur != mine and not (it.get("overwrite") and cur == norm_cat(it.get("old") or ""))):
                    res["foreign"].append({"id": t.id, "mm": cur}); continue
                try:
                    bridge.set_transaction(t.id, category=idx[neu]["uuid"] or idx[neu]["path"])
                except MoneyMoneyError as e:
                    # no answer in time: MoneyMoney may have carried it out all the same. Never tried again -- read once more: if it
                    # shows the category now, it is written and logged like any other (to be seen under Eingetragen, to take back)
                    rest = its[k:]
                    if isinstance(e, MoneyMoneyTimeout) and _shows(bridge, t, neu):
                        wrote(t, cur, neu)
                        rest = its[k + 1:]
                    elif isinstance(e, MoneyMoneyTimeout):       # not (yet) there, or MoneyMoney does not answer the read either
                        res["tried"].append({"id": t.id, "old": cur, "new": neu, "t": tx_sig(t)})
                    res["abort"] = str(e)
                    res["open"] += [x["tx"].id for x in rest] + [x["tx"].id for _, more in accounts[n + 1:] for x in more]
                    break
                wrote(t, cur, neu)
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
        box[str(w["id"])] = dict({"new": w["new"], "old": w["old"], "t": w.get("t")}, **({"undo": 1} if undo else {}))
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
                done.append({"id": t.id, "old": norm_cat(e.get("old") or ""), "new": new, "t": e.get("t"), "undo": bool(e.get("undo"))})
            settled.append(tid)
    return done, settled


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


def forget(state: dict, ids) -> None:
    """Taken back: these transactions leave the log (MoneyMoney shows their earlier category again)."""
    lg = state.get(LOG_KEY) or {}
    for i in ids:
        lg.pop(str(i), None)


def remember(state: dict, written: List[Dict[str, Any]]) -> None:
    """Protokoll: Umsatz -> zuletzt von Kontor geschriebene Kategorie (begrenzt auf die neuesten LOG_MAX), mit dem Umsatz, fuer den
    sie geschrieben wurde ("t", categorize.tx_sig)."""
    lg = state.setdefault(LOG_KEY, {})
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    for w in written:
        prev = lg.get(str(w["id"]))          # over Kontor's own entry: "old" stays the category from before Kontor (taking back goes there)
        old = prev.get("old") or "" if prev and prev.get("t") == w.get("t") and norm_cat(prev.get("new") or "") == norm_cat(w["old"] or "") else w["old"]
        lg[str(w["id"])] = {"new": w["new"], "old": old, "time": now, "t": w.get("t")}
    if len(lg) > LOG_MAX:
        for k, _ in sorted(lg.items(), key=lambda kv: kv[1].get("time") or "")[:len(lg) - LOG_MAX]:
            lg.pop(k, None)
