#!/usr/bin/env python3
"""Rules of your own (Kategorisieren -> Regeln): once you confirmed one, Kontor assigns by itself -- and only then.

* A rule comes from a proposal (categorize.rule_proposals: a counterparty you assigned several times), confirmed by your click;
  the page names only the proposal, never the rule's text. It holds what it matches ("p": the counterparty's IBAN or the start of its
  name, words of the purpose, the direction), the category with its id in MoneyMoney (followed when it is renamed or moved there) and
  the areas you had assigned that counterparty in: elsewhere it does nothing (the private phone bill's category is not the company's).
* It fills only what is empty: a booked transaction of a bank account without a category, no transfer, nothing of yours waiting, no
  conflict. Written like the assistant's card (categorize.set_waiting only_empty, "e"): MoneyMoney is read fresh right before, any
  category there stays.
* Every transaction is touched by rules at most once ("rules_seen"): taken back, withdrawn, emptied in MoneyMoney or refused there, it
  stays as you left it.
* A rule rests by itself -- it enters nothing -- while its category is no longer in MoneyMoney (gone) or a transaction it matches has
  another category (clash: you decided differently there) until you let it go on ("fine": those transactions are exceptions then).
  Two rules that disagree about a transaction: neither enters.
* Seen under Kategorisieren -> Eingetragen with the rule ("r" in the assignment and in Kontor's log), taken back there like any other.

Nothing here writes: service.App.apply_rules sets what is due waiting. Stored in categories.json: "auto" (the rules), "rules_seen"."""
from __future__ import annotations

import hashlib
import re
import secrets
from collections import defaultdict
from datetime import datetime
from typing import Any, Dict, Iterable, List, Optional, Set, Tuple

import categorize
from model import Ledger, Tx, norm_cat

RULES_MAX = 200                 # rules at once
SEEN_MAX = 20000                # transactions remembered as touched (the newest)
_ID = re.compile(r"[0-9a-f]{12}")
# payment services whose bookings carry their own name for every shop (as categorize._fold writes it; PayPal: categorize.names_paypal)
SERVICES = re.compile(r"\b(klarna|amazon payments|adyen|stripe|sumup|mollie|ratepay|riverty|afterpay|zettle|nexi|concardis|payone|worldline|unzer|telecash|computop|elavon)")


def pattern(p: Any) -> Optional[dict]:
    """What a rule matches, checked (from the file, a backup): the counterparty -- an IBAN of at least 8 signs or a name of at least 3
    letters -- and what narrows it; None: not a rule (one without a counterparty would match everything)."""
    if not isinstance(p, dict):
        return None
    out: dict = {}
    iban, name = p.get("iban"), p.get("name")
    if iban and isinstance(iban, str) and len(iban.replace(" ", "")) >= 8:
        out["iban"] = iban.replace(" ", "").upper()
    elif iban:
        return None
    if name and isinstance(name, str) and len(categorize._fold(name)) >= 3 and categorize._tokens(categorize._fold(name)):
        out["name"], out["more"] = name, bool(p.get("more"))
    elif name:
        return None
    if not out:
        return None
    words = p.get("purpose")
    if words:
        if not isinstance(words, list) or not all(isinstance(w, str) and w for w in words):
            return None
        out["purpose"] = list(words)
    if p.get("sign"):
        if p["sign"] not in (-1, 1):
            return None
        out["sign"] = p["sign"]
    return out


def fits(p: dict, t: Tx) -> bool:
    """Does a rule match a transaction -- narrower than MoneyMoney's search (categorize._matches: the words anywhere in the name):
    the name starts with them, each a whole word ("Rewe" is neither "Zum Rewe" nor "Rewerk"), and without an IBAN one that does not
    go on ("more") is the whole name."""
    if not categorize._matches(p, t):
        return False
    if not p.get("name"):
        return True
    want, name = p["_name"], categorize._tokens(categorize._txt(t)[0])
    return name == want or bool(p.get("more") or p.get("iban")) and name[:len(want)] == want


def listed(d: dict) -> List[dict]:
    """Your rules, in the order made -- one that is not whole (a file changed by hand) is left out and never runs."""
    out, ids = [], set()
    for r in d.get("auto") if isinstance(d.get("auto"), list) else []:
        if not isinstance(r, dict) or not isinstance(r.get("id"), str) or not _ID.fullmatch(r["id"]) or r["id"] in ids:
            continue
        p, k, areas = pattern(r.get("p")), r.get("k"), r.get("areas")
        if p is None or not isinstance(k, str) or not norm_cat(k) or not isinstance(areas, list):
            continue
        ids.add(r["id"])
        fine = r.get("fine") if isinstance(r.get("fine"), list) else []
        out.append({"id": r["id"], "p": p, "k": norm_cat(k), "u": r["u"] if isinstance(r.get("u"), str) else "",
                    "name": str(r.get("name") or "")[:80], "areas": [str(a) for a in areas], "made": str(r.get("made") or "")[:16],
                    "on": r.get("on") is True, "fine": [i for i in fine if isinstance(i, int)]})
    return out[:RULES_MAX]


def covered(rules: List[dict], proposal: dict, by_id: Dict[int, Tx], area_of: Dict[str, str]) -> bool:
    """Does one of your rules already say what a proposal says -- the category, for every transaction it comes from?"""
    mine = [by_id[i] for i in proposal["mine"] if i in by_id]
    return any(r["k"] == proposal["category"] and all(str(area_of.get(t.account_uuid)) in r["areas"] and fits(r["p"], t) for t in mine)
               for r in rules)


def draft(proposal: dict, ledger: Ledger, area_of: Dict[str, str], cat_id: str = "") -> Optional[dict]:
    """The rule a proposal (categorize.rule_proposals) would become -- narrower than the expression for MoneyMoney, for nobody looks
    at what it catches later: the counterparty's IBAN and the start of its name (a payment service books for many under one IBAN),
    at a payment service that names itself, not the shop (SERVICES), only with words of the purpose the others there do not have;
    only in the areas you had assigned it in. None: it cannot be told apart safely -- the expression for MoneyMoney only."""
    ids = set(proposal.get("mine") or [])
    mine = [t for t in ledger.txs if t.id in ids]
    areas = sorted({str(area_of[t.account_uuid]) for t in mine if area_of.get(t.account_uuid) is not None})
    p = dict(proposal.get("p") or {})
    phrase, more = categorize._name_phrase([t.name for t in mine])
    if not mine or not areas or len(categorize._fold(phrase)) < 3:
        return None                                      # (the same IBAN under names that share nothing: whose is it?)
    p["name"], p["more"] = phrase, more
    if not p.get("purpose") and (any(categorize.names_paypal(t) for t in mine) or SERVICES.search(categorize._fold(phrase))):
        words = _own_words(p, mine, ids, ledger)
        if not words:
            return None
        p["purpose"] = words
    whole = pattern(p)
    if whole is None or not all(fits(dict(whole), t) for t in mine):
        return None
    return {"id": "0" * 12, "p": whole, "k": norm_cat(proposal["category"]), "u": cat_id, "name": str(proposal.get("name") or "")[:80],
            "areas": areas, "made": "", "on": True, "fine": []}


def sig(rule: dict) -> str:
    """What a draft matches, its category and areas in a few signs: the page sends back what it showed, only that is confirmed --
    a proposal that grew meanwhile (another area, a shorter name) is shown again first."""
    p = pattern(rule["p"]) or {}
    return hashlib.sha1(repr((sorted(p.items(), key=lambda x: x[0]), rule["k"], rule["u"], rule["areas"])).encode()).hexdigest()[:12]


def _own_words(p: dict, mine: List[Tx], ids: Set[int], ledger: Ledger) -> List[str]:
    """Up to two words all of yours have in the purpose and (nearly) no other booking of that counterparty: told apart only where
    there are others to compare with -- else "Einkauf" says as much as the shop's name."""
    others = [categorize._txt(t)[1] for t in ledger.txs if t.id > 0 and t.id not in ids and fits(p, t)]
    if len(others) < 3:
        return []
    common = set.intersection(*(categorize._txt(t)[1] for t in mine))
    share = {w: sum(1 for o in others if w in o) / len(others) for w in common}
    return sorted((w for w in common if share[w] <= 0.1), key=lambda w: (share[w], -len(w), w))[:2]


def add(d: dict, rule: dict) -> str:
    """A draft you confirmed becomes a rule that runs. Returns its id -- the one there already for the same (its areas too, then)."""
    rules, rule = listed(d), dict(rule, p=pattern(rule["p"]))          # (checked again; without what looking at it kept there: "_name")
    there = next((r for r in rules if r["p"] == rule["p"] and r["k"] == rule["k"]), None)
    if there is not None:
        there["on"], there["areas"] = True, sorted(set(there["areas"]) | set(rule["areas"]))
        d["auto"] = rules
        return there["id"]
    if len(rules) >= RULES_MAX:
        raise ValueError("s_kr_zu_viele")
    rid = secrets.token_hex(6)
    d["auto"] = rules + [dict(rule, id=rid, made=datetime.now().strftime("%Y-%m-%d %H:%M"), on=True, fine=[])]
    return rid


def switch(d: dict, rid: str, on: bool, writing: Iterable[int] = ()) -> bool:
    """On or off. Off: what of it still waits to be written is dropped (untouched then: on again, it is looked at anew) -- not what
    is being written right now (writing). False: no such rule."""
    rules = listed(d)
    r = next((x for x in rules if x["id"] == rid), None)
    if r is None:
        return False
    r["on"] = bool(on)
    d["auto"] = rules
    if not on:
        withdraw(d, rid, writing)
    return True


def remove(d: dict, rid: str, writing: Iterable[int] = ()) -> bool:
    """The rule is gone, with what of it still waits; what it entered stays (taken back under Eingetragen). False: no such rule."""
    rules = listed(d)
    left = [x for x in rules if x["id"] != rid]
    if len(left) == len(rules):
        return False
    d["auto"] = left
    withdraw(d, rid, writing)
    return True


def withdraw(d: dict, rid: str, but: Iterable[int] = ()) -> int:
    """What a rule set waiting and is not written yet is dropped, and may be looked at again. but: being written right now."""
    keep = {str(i) for i in but}
    mine = [tid for tid, z in d["assignment"].items() if isinstance(z, dict) and z.get("r") == rid and categorize.waiting(z) and tid not in keep]
    for tid in mine:
        d["assignment"].pop(tid, None)
        (d.get("rules_seen") or {}).pop(tid, None)
    return len(mine)


def go_on(d: dict, rid: str, ids: Iterable[int]) -> bool:
    """The transactions that made a rule rest (another category there) are exceptions: it goes on. False: no such rule."""
    rules = listed(d)
    r = next((x for x in rules if x["id"] == rid), None)
    if r is None:
        return False
    r["fine"] = sorted(set(r["fine"]) | {int(i) for i in ids})[-SEEN_MAX:]
    d["auto"] = rules
    return True


def restored(here: dict, file: dict) -> Dict[str, Any]:
    """The rules of a backup as they are taken over ("auto", "rules_seen"). A backup is a file, maybe not Kontor's own: nothing of it enters
    a category by itself -- a rule that is here already, the same, stays as it is here; any other comes switched off, for you to
    switch on. What rules never touch again here stays so."""
    mine = {(r["id"], r["k"], repr(r["p"]), tuple(r["areas"])): r for r in listed(here)}
    seen_here, seen_there = here.get("rules_seen"), file.get("rules_seen")
    box = dict(seen_there if isinstance(seen_there, dict) else {})
    for k, v in (seen_here if isinstance(seen_here, dict) else {}).items():
        box.pop(k, None)
        box[k] = v
    return {"auto": [mine.get((r["id"], r["k"], repr(r["p"]), tuple(r["areas"]))) or dict(r, on=False, fine=[]) for r in listed(file)],
            "rules_seen": dict(list(box.items())[-SEEN_MAX:])}


# -- each transaction at most once -----------------------------------------------------------------------------------------

def _mark(t: Tx) -> str:
    """Which transaction stood under the number (categorize.tx_sig), in a few signs: another one there later is a new one."""
    return hashlib.sha1(repr(categorize.tx_sig(t)).encode()).hexdigest()[:8]


def seen(d: dict, t: Tx) -> bool:
    box = d.get("rules_seen")
    return isinstance(box, dict) and box.get(str(t.id)) == _mark(t)


def touch(d: dict, txs: Iterable[Tx]) -> None:
    """These are never (again) touched by a rule: a rule set them waiting, or you took an entry back."""
    box = d.get("rules_seen") if isinstance(d.get("rules_seen"), dict) else {}
    for t in txs:
        box.pop(str(t.id), None)
        box[str(t.id)] = _mark(t)
    d["rules_seen"] = dict(list(box.items())[-SEEN_MAX:])


# -- what the rules would do now -------------------------------------------------------------------------------------------

def _candidates(ledger: Ledger, banks: Optional[set], area_of: Dict[str, str]) -> List[Tuple[Tx, str]]:
    return [(t, str(area_of[t.account_uuid])) for t in ledger.txs
            if categorize.needs_category(t, banks) and area_of.get(t.account_uuid) is not None]


def look(d: dict, ledger: Ledger, banks: Optional[set], area_of: Dict[str, str], usable: Optional[Set[str]] = None,
         ids_of: Optional[Dict[str, str]] = None, drafts: Iterable[dict] = ()) -> Dict[str, dict]:
    """Each of your rules as it stands: {id: {hits, open (ids it would enter now), rest ("" / "gone" / "clash"), clash (ids with another
    category), split (ids another rule wants elsewhere)}}. drafts: rules not confirmed yet (each with an id of its own), looked at
    beside yours -- open: what each would enter on top of them. banks: the accounts a category matters for; area_of: account -> area;
    usable: the categories MoneyMoney lets a transaction have; ids_of: their ids -- a category renamed is followed before
    (categorize.follow_renamed); the path of a deleted one taken by another category is not that category."""
    tried = {r["id"]: r for r in drafts}
    rules = listed(d) + list(tried.values())
    out: Dict[str, dict] = {r["id"]: {"hits": 0, "open": [], "rest": "", "clash": [], "split": []} for r in rules}
    if not rules:
        return out
    skip = categorize.transfers(ledger, area_of)
    conflicts = d.get("conflicts") or {}
    by_iban: Dict[str, List[dict]] = defaultdict(list)
    named: List[dict] = []
    for r in rules:
        gone = (usable is not None and r["k"] not in usable) or bool(r["u"] and ids_of is not None and ids_of.get(r["k"]) and ids_of[r["k"]] != r["u"])
        if gone:
            out[r["id"]]["rest"] = "gone"
        (by_iban[r["p"]["iban"]].append(r) if r["p"].get("iban") else named.append(r))
    wanted: Dict[int, List[dict]] = {}
    for t, area in _candidates(ledger, banks, area_of):
        iban = (t.counter_iban or "").replace(" ", "").upper()
        hits = [r for r in by_iban.get(iban, []) + named if area in r["areas"] and fits(r["p"], t)]
        if not hits:
            continue
        cat = categorize.effective(d, t)[0]
        for r in hits:
            res = out[r["id"]]
            res["hits"] += 1
            if cat and cat != r["k"] and t.id not in r["fine"]:
                res["clash"].append(t.id)
                res["rest"] = res["rest"] or "clash"
        if not cat and t.id not in skip and str(t.id) not in d["assignment"] and str(t.id) not in conflicts and not seen(d, t):
            wanted[t.id] = hits
    for tid, hits in wanted.items():
        ready = [r for r in hits if r["id"] not in tried and r["on"] and out[r["id"]]["rest"] != "gone"]    # (one that rests over a clash still has its say)
        cats = {r["k"] for r in ready}
        for r in hits:
            if r["id"] in tried and not cats and not out[r["id"]]["rest"]:
                out[r["id"]]["open"].append(tid)
        for r in ready:
            if len(cats) > 1:
                out[r["id"]]["split"].append(tid)
        if len(cats) == 1:
            able = next((r for r in ready if not out[r["id"]]["rest"]), None)
            if able is not None:
                out[able["id"]]["open"].append(tid)
    return out


def due(d: dict, now: Dict[str, dict]) -> List[Tuple[dict, List[int]]]:
    """What the rules enter now: (rule, transactions), by what look() found."""
    return [(r, now[r["id"]]["open"]) for r in listed(d) if r["on"] and now.get(r["id"], {}).get("open")]
