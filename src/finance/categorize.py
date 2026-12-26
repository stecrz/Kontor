"""Categories: MoneyMoney is the only truth -- Kontor helps fill in what is still without one there.

* A transaction's category is the one in MoneyMoney. Kontor has no categories of its own and never overrides MoneyMoney.
* What has no category in MoneyMoney you assign in Kontor (Zuordnen); Kontor writes it into MoneyMoney right away (only the
  category field, see mm_categories) -- at the Mac directly, from elsewhere at the next sync at the Mac. Until it is written
  the assignment waits in Kontor (assignment: {"k": path, "p": 1, "t": the transaction as you saw it}) and counts already.
* Kontor never assigns by itself: patterns learned from your categories are only suggestions -- only a rule you confirmed
  with a click runs by itself (category_rules).
* Fixed rules belong in MoneyMoney (settings of a category); Kontor proposes them in MoneyMoney's search syntax.
* MoneyMoney's default category ("Unkategorisiert") counts as none.

Everything is stored encrypted in categories.json. Paths are canonical 'A / B / C' (model.norm_cat)."""
from __future__ import annotations

import hashlib
import json
import logging
import math
import operator
import re
import sys
import threading
import time
import unicodedata
from collections import Counter, defaultdict
from datetime import date, datetime
from functools import lru_cache
from typing import Any, Callable, Dict, Iterable, List, Optional, Sequence, Tuple

from model import Ledger, Tx, norm_cat, own_booking

FILE = "categories.json"
log = logging.getLogger("kontor.categorize")


def empty() -> dict:
    return {"version": 3, "assignment": {}, "rules": [], "conflicts": {}, "learned_at": None}


def load(store) -> dict:
    """The stored state (empty when there is none or it has an unknown shape)."""
    d = store.load(FILE, None) or {}
    if d.get("version") != 3:
        return empty()
    d = {k: v for k, v in d.items() if v is not None}                    # (null, from a backup changed by hand: as if it were missing)
    d.setdefault("assignment", {}); d.setdefault("rules", []); d.setdefault("conflicts", {})
    return d


STANDARD: set = set()          # MoneyMoney's default category ("Unkategorisiert"): counts as none


def set_standard(categories: Optional[List[dict]]) -> None:
    """Remember MoneyMoney's default category from its category list (export_categories)."""
    global STANDARD
    if categories:
        STANDARD = {norm_cat(str(c.get("path") or c.get("name") or "")) for c in categories if c.get("default")}


LOCK = threading.RLock()        # writing the file; the report checks and writes under it (see core._prepare_categories)


def save(store, d: dict) -> None:
    with LOCK:
        store.save(FILE, {k: v for k, v in d.items() if not k.startswith("_")})      # "_..." = cache, not stored


def digest(d: dict) -> Dict[str, str]:
    """A fingerprint per part (assignments, rules ...): which parts changed since it was read."""
    return {k: hashlib.sha1(json.dumps(v, sort_keys=True, default=str).encode()).hexdigest() for k, v in d.items() if not k.startswith("_")}


# ---------------------------------------------------------------------------
# A transaction's category
# ---------------------------------------------------------------------------

def mm_of(t: Tx) -> str:
    """The transaction's category in MoneyMoney (canonical; MoneyMoney's default category counts as none)."""
    p = norm_cat(t.mm_category_path if t.mm_category_path is not None else t.category_path)
    return "" if p in STANDARD else p


def waiting(z: Optional[dict]) -> bool:
    """An assignment you made in Kontor that waits to be written into MoneyMoney (in the background as soon as MoneyMoney can be
    asked, else at the next sync)."""
    return bool(z and z.get("k") and z.get("p"))


def expected(z: Optional[dict]) -> str:
    """What MoneyMoney showed when you assigned (canonical; '' none -- also for one kept by an older version: those were only
    for transactions without a category). Yours is written only while MoneyMoney still shows it (entered by Kontor for a
    decision of yours before this one, it is that: App._flush_pending), anything else is a conflict for you to solve, never
    overwritten."""
    return norm_cat(str((z or {}).get("o") or ""))


def target(z: Optional[dict]) -> str:
    """Where an assignment that waits goes (canonical) -- '' where it takes Kontor's entry back to none (MoneyMoney's default
    category)."""
    k = norm_cat(str((z or {}).get("k") or ""))
    return "" if k in STANDARD else k


def pending(z: Optional[dict], t: Optional[Tx]) -> bool:
    """An assignment of yours that waits and counts: MoneyMoney (as Kontor read it) still shows what it showed when you
    assigned, and not yet yours. Shows it another one by now -- set by hand there --, MoneyMoney's counts and the next write
    makes it a conflict."""
    return t is not None and waiting(z) and mm_of(t) == expected(z) and mm_of(t) != target(z)


def effective(d: dict, t: Tx) -> Tuple[str, str]:
    """(path, source): an assignment of yours that waits to be written and counts (pending) -- "waiting" (taking Kontor's entry
    back to none: ''); else MoneyMoney's category ("moneymoney"); otherwise ''."""
    z = d["assignment"].get(str(t.id))
    if pending(z, t):
        return (z["k"], "waiting") if target(z) else ("", "")
    mm = mm_of(t)
    if mm:
        return mm, "moneymoney"
    return "", ""


def apply_to_ledger(d: dict, ledger: Ledger) -> Dict[str, int]:
    """Put the categories on the transactions in memory (MoneyMoney's, else a waiting assignment). Counts per source."""
    counts: Counter = Counter()
    for t in ledger.txs:
        if t.mm_category_path is None:
            t.mm_category_path = t.category_path
        path, q = effective(d, t)
        if q and q != "moneymoney":
            t.category_path = path.replace(" / ", "\\")
            t.category = path.split(" / ")[-1]
        elif q:
            t.category_path = t.mm_category_path
            t.category = norm_cat(t.mm_category_path).split(" / ")[-1] if t.mm_category_path else ""
        else:
            t.category_path, t.category = "", ""
        counts[q or "without"] += 1
    return dict(counts)


CONFLICTS_MAX = 2000


def note_conflict(d: dict, tid: int, mine: str, mm: str, t: Optional[Tx] = None, cat_id: str = "") -> None:
    """Your assignment waited (MoneyMoney not reachable) and MoneyMoney has another category now -- set by hand
    there meanwhile: neither wins by itself; Kategorisieren -> Konflikte shows both until you choose (the newest CONFLICTS_MAX).
    t: the transaction it is about -- kept as you assigned it ("t", tx_sig): the conflict is one only while that transaction
    stands under the number (without it: never, open_conflicts). cat_id ("u"): your category's id in MoneyMoney, so the conflict
    follows it when it is renamed there (follow_renamed)."""
    c = d.setdefault("conflicts", {})
    c[str(tid)] = dict({"k": norm_cat(mine), "mm": norm_cat(mm), "time": datetime.now().strftime("%Y-%m-%d %H:%M")},
                       **({"t": tx_sig(t)} if t is not None else {}), **({"u": cat_id} if cat_id else {}))
    if len(c) > CONFLICTS_MAX:
        for k, _ in sorted(c.items(), key=lambda kv: kv[1].get("time") or "")[:len(c) - CONFLICTS_MAX]:
            c.pop(k, None)


def open_conflicts(d: dict, ledger) -> Dict[str, dict]:
    """The conflicts that still are: the transaction still read and still the one you assigned (account, day, amount, name --
    another one under its number by now is no conflict of yours: your category must never go there), MoneyMoney not showing
    your category by now."""
    by_id = {t.id: t for t in ledger.txs if t.id > 0} if ledger is not None else {}
    out = {}
    for tid, c in (d.get("conflicts") or {}).items():
        t = by_id.get(int(tid)) if str(tid).lstrip("-").isdigit() else None
        if t is not None and c.get("k") and c.get("t") == tx_sig(t) and mm_of(t) != norm_cat(c["k"]):
            out[tid] = c
    return out


def follow_renamed(d: dict, now_at: Dict[str, str]) -> bool:
    """A category renamed or moved in MoneyMoney while an assignment of yours waits or a conflict is open: both hold its id
    ("u") and follow it -- to where that very category is now (now_at: id -> canonical path), also when another one took its
    old name meanwhile; so does the category MoneyMoney showed when you assigned ("ou" for "o"). Without the id, or with the
    category gone: the path stays as it is. True when something changed."""
    changed = False
    auto = d.get("auto") if isinstance(d.get("auto"), list) else []          # (your rules' categories, too: category_rules)
    for z in list((d.get("assignment") or {}).values()) + list((d.get("conflicts") or {}).values()) + auto:
        if not isinstance(z, dict):
            continue
        for key, idk in (("k", "u"), ("o", "ou")):
            now = now_at.get(z[idk]) if isinstance(z.get(idk), str) else None
            if now and z.get(key) and norm_cat(z[key]) != now:
                z[key] = now
                changed = True
    return changed


def tx_sig(t: Tx) -> list:
    """A transaction as you saw it when you gave it a category: account, booking day, amount in cents, name. MoneyMoney's
    number alone is not the transaction -- another one can stand under it later (its database restored, or another one opened):
    what waits or was entered for a transaction counts only while it still is this one."""
    return [t.account_uuid, t.booking_date.isoformat(), int(round(t.amount * 100)), t.name]


def set_waiting(d: dict, tx_ids: Iterable[int], path: str, only_empty: bool = False, by_id: Optional[Dict[int, Tx]] = None,
                cat_id: str = "", expect: Optional[Dict[int, str]] = None, expect_ids: Optional[Dict[str, str]] = None,
                undo: bool = False, rule: str = "") -> int:
    """Your assignment, to be written into MoneyMoney ('' takes back what still waits) -- the newest decision for a transaction
    replaces one that still waits. only_empty ("e"): from the assistant's card -- written, also later, only where MoneyMoney
    shows no category at all. by_id (the transactions Kontor holds, by their number): only these are set waiting, each with what
    it looks like ("t", tx_sig) -- it is entered later only while it still is that transaction. cat_id ("u"): the category's id
    in MoneyMoney, so the assignment follows a category renamed or moved there meanwhile. expect ("o"): transaction -> what
    MoneyMoney showed when you assigned (none: not kept) -- written only while it still shows that (expected); expect_ids
    ("ou"): that category's id by its path, to follow it as well. undo: it takes Kontor's entry back. rule ("r"): the rule of yours it
    comes from (category_rules). "time": when you assigned.
    Returns how many were set (or taken back)."""
    path = norm_cat(path)
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    n = 0
    for tid in tx_ids:
        if path and by_id is not None and tid not in by_id:         # no transaction Kontor holds: nothing to wait for
            continue
        if not only_empty:                                          # a new decision of yours ends a conflict about it (not the card's)
            d.setdefault("conflicts", {}).pop(str(tid), None)
        if path:
            z: Dict[str, Any] = {"k": path, "p": 1, "time": now}
            if only_empty:
                z["e"] = 1
            if undo:
                z["undo"] = 1
            if rule:
                z["r"] = rule
            if by_id is not None:
                z["t"] = tx_sig(by_id[tid])
            if cat_id:
                z["u"] = cat_id
            o = norm_cat((expect or {}).get(tid) or "")
            if o:
                z["o"] = o
                if (expect_ids or {}).get(o):
                    z["ou"] = expect_ids[o]
            d["assignment"][str(tid)] = z
        else:
            d["assignment"].pop(str(tid), None)
        n += 1
    return n


# ---------------------------------------------------------------------------
# Suggestions: learned from your categories (never applied by themselves)
# ---------------------------------------------------------------------------

_WS = re.compile(r"\s+")
_NUM = re.compile(r"\d[\d.,/-]*")


@lru_cache(maxsize=8192)
def norm_name(s: str) -> str:
    s = (s or "").lower()
    s = _NUM.sub(" ", s)
    s = re.sub(r"[^\wäöüß]+", " ", s)
    return _WS.sub(" ", s).strip()[:60]


def paypal_account(a: Any) -> bool:
    """An account of yours at PayPal: its name, type or bank code says so (it has no IBAN -- your bank names PayPal's own)."""
    if a.group or a.portfolio:
        return False
    code = (a.bank_code or "").replace(" ", "").upper()
    return code.startswith(PAYPAL_BIC) or "paypal" in norm_name(" ".join((a.name or "", a.type or "", code))).split()


def names_paypal(t: Tx) -> bool:
    """A booking whose other side is PayPal: PayPal's bank code or IBAN, or the word PayPal in its name."""
    iban = (t.counter_iban or "").replace(" ", "").upper()
    return ((t.counter_bic or "").replace(" ", "").upper().startswith(PAYPAL_BIC) or bool(_PAYPAL_IBAN.match(iban))
            or "paypal" in norm_name(t.name).split())


def purpose_key(s: str, words: int = 3) -> str:
    return " ".join(norm_name(s).split()[:words])


def party_key(t: Tx) -> str:
    """The other side of a booking: its IBAN, else its name, else the start of its purpose (e.g. a savings plan the bank debits
    itself)."""
    return (t.counter_iban or "").replace(" ", "").upper() or norm_name(t.name) or ("purpose:" + purpose_key(t.purpose, 4))


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower().replace("ä", "ae").replace("ö", "oe").replace("ü", "ue").replace("ß", "ss")).strip("-")[:80] or "k"


def rule_matches(r: dict, t: Tx) -> bool:
    if r.get("iban") and r["iban"] != (t.counter_iban or "").replace(" ", "").upper():
        return False
    if r.get("name_is") and r["name_is"] != norm_name(t.name):
        return False
    if r.get("purpose_contains") and r["purpose_contains"] not in norm_name(t.purpose + " " + t.booking_text):
        return False
    return bool(r.get("iban") or r.get("name_is"))


def _specificity(r: dict) -> int:
    return (3 if r.get("iban") else 0) + (2 if r.get("purpose_contains") else 0) + (2 if r.get("name_is") else 0)


def _rule_index(d: dict) -> dict:
    """Learned patterns by IBAN and by name (kept in memory with the rules they were made of)."""
    idx = d.get("_idx")
    if idx is None or idx[0] is not d["rules"]:
        by_iban: Dict[str, List[dict]] = defaultdict(list)
        by_name: Dict[str, List[dict]] = defaultdict(list)
        for r in d["rules"]:
            if r.get("iban"):
                by_iban[r["iban"]].append(r)
            elif r.get("name_is"):
                by_name[r["name_is"]].append(r)
        idx = d["_idx"] = (d["rules"], by_iban, by_name)
    return idx


def suggest(d: dict, t: Tx) -> Optional[dict]:
    """The best matching learned pattern for a transaction."""
    _, by_iban, by_name = _rule_index(d)
    best = None
    for r in by_iban.get((t.counter_iban or "").replace(" ", "").upper(), []) + by_name.get(norm_name(t.name), []):
        if rule_matches(r, t) and (best is None or _specificity(r) > _specificity(best)):
            best = r
    return best


def learn(d: dict, ledger: Ledger, min_count: int = 2, min_share: float = 0.9, progress=None) -> Dict[str, int]:
    """Patterns from your categories (MoneyMoney and what waits to be written): counterparty IBAN, name with the start of the
    purpose, name -- where at least 90 % of its transactions have the same category."""
    samples: List[Tuple[Tx, str]] = []
    n_all = len(ledger.txs) or 1
    for i, t in enumerate(ledger.txs):
        if progress and i % 20000 == 0:
            progress(0.5 * i / n_all)
        path, q = effective(d, t)
        if path and not own_booking(t):
            samples.append((t, path))
    groups: Dict[Tuple[str, str], Counter] = defaultdict(Counter)
    for i, (t, path) in enumerate(samples):
        if progress and i % 20000 == 0:
            progress(0.5 + 0.3 * i / (len(samples) or 1))
        iban = (t.counter_iban or "").replace(" ", "").upper()
        nm = norm_name(t.name)
        if iban and len(iban) >= 8:
            groups[("iban", iban)][path] += 1
        if nm:
            groups[("name", nm)][path] += 1
            pk = purpose_key(t.purpose)
            if pk:
                groups[("name+zweck", nm + "|" + pk)][path] += 1
    if progress:
        progress(0.8)
    learned: List[dict] = []
    seen_names: set = set()
    stats = Counter()
    for (kind, key), cnt in groups.items():           # a name alone is enough where it is unambiguous
        total = sum(cnt.values())
        path, n = cnt.most_common(1)[0]
        if kind == "name" and total >= min_count and n / total >= min_share:
            seen_names.add(key)
    for (kind, key), cnt in sorted(groups.items(), key=lambda kv: -sum(kv[1].values())):
        total = sum(cnt.values())
        path, n = cnt.most_common(1)[0]
        if total < min_count or n / total < min_share:
            continue
        rid = "g-" + _slug(kind + "-" + key)[:70]
        if kind == "iban":
            r = {"id": rid, "category": path, "iban": key, "source": "learned", "hits": total, "active": True}
        elif kind == "name":
            r = {"id": rid, "category": path, "name_is": key, "source": "learned", "hits": total, "active": True}
        else:
            nm, pk = key.split("|", 1)
            if nm in seen_names:
                continue
            r = {"id": rid, "category": path, "name_is": nm, "purpose_contains": pk, "source": "learned", "hits": total, "active": True}
        learned.append(r)
        stats[kind] += 1
    d["rules"] = learned
    d["learned_at"] = time.strftime("%Y-%m-%d %H:%M")
    return {"rules": len(learned), "pattern": len(samples), **{k: v for k, v in stats.items()}}


# ---------------------------------------------------------------------------
# Suggestions with a level: for every open transaction Kontor's best guess, how likely it is right, and why
# ---------------------------------------------------------------------------
#
# Each kind of hint says how likely its category is right as the share of earlier cases -- Laplace's rule of succession
# (k + 1) / (n + 2) for k of n earlier cases with this category (1 of 1: 67 %, 3 of 3: 80 %, 9 of 10: 83 %). The counterparty's
# own past counts fully; what other counterparties show (the words they share, alike by meaning) a little less, as it is about
# others. The category with the best hint wins; a second kind of hint for it adds to it (half of what is left), a hint of
# another kind for another category takes from it. Never applied by itself: you click.
#
# The words of others (Hints._words_best) are all the transaction's words together, as a naive Bayes classifier over
# counterparties: a word speaks for a category by how many of its counterparties have it against the usual mix -- shrunk to
# that mix the more of them still have no category (semi-supervised: what you have not assigned is not known), weighed by how
# rarely the word occurs outside the category among all counterparties (an inverse document frequency: the town you live in
# and the bank's words are in nearly every text, so in every category -- they tell nothing, never a reason). One word alone
# is never sure: at most "unsicher". Before anything is assigned, what a word is known to stand for (KNOWN) finds your
# category by its name -- a guess.

HIGH, MEDIUM = 0.8, 0.6          # likely right from 80 %: "sicher"; from 60 %: "wahrscheinlich"; below: "unsicher"
LEVELS = ("high", "medium", "low")
REVERSE = 0.85                   # the counterparty's past only in the other direction (a refund of a purchase): a little weaker
WORDS = 0.9                      # a word other counterparties had: their past, not this one's
MEANING = 0.8                    # alike by meaning (the embeddings the assistant made): weaker still
MEANING_MIN = 0.5                # likeness (cosine) from which another counterparty counts as alike (as memory.SEM_MIN)
MEANING_DIMS = 128               # numbers of an embedding compared: its first ones carry most (Matryoshka) -- a quarter of the work
MEANING_K = 5                    # the most alike counterparties vote
MEANING_MAX = 120                # transactions compared by meaning per call beyond those compared before (the rest: the next call)
MEANING_PARTY = 20               # texts of a counterparty per category its embedding is made of (the latest)
COUNTER_DAYS = 5                 # a counter-booking at most this many days apart
PAYPAL_BIC = "PPLX"              # PayPal (Europe)'s bank codes (PPLXLULL, PPLXLUL2)
_PAYPAL_IBAN = re.compile(r"LU\d\d751")      # ... and its accounts in Luxembourg (bank 751)
STUMP_TEXTS = 2000               # transactions of a counterparty whose amounts are split (the latest)
STUMP_APART = 1.5                # ... only where the sides lie clearly apart: the smallest above at least this times the largest
                                 # below (rent and service charges; amounts of all sizes at one shop part anywhere by chance)
WORDS_TEXTS = 50                 # texts of a counterparty per category whose words count (the latest)
WORDS_SLIP = 0.5                 # ... a category with fewer than this share of its texts with a word, against its main one with
                                 # that word, gets no vote of it from that counterparty (a restaurant's one visit booked as groceries)
GUESS = 0.5                      # the most common category, where nothing else is known: at most this (a guess, whatever its share)
CATNAME = 0.45                   # a word of the name of one of your categories (nothing better known): a guess
KNOWN_GUESS = 0.5                # a word known to stand for what the name of one of your categories says (KNOWN): a guess
WORDS_PRIOR = 1.0                # words of others: the usual mix counts as this many counterparties of each word (and one more for
                                 # each without a category that had it) -- the first one of a category says less than ten
WORDS_UNKNOWN = 0.5              # ... each counterparty without a category that had the word: as this many of the usual mix
WORDS_T = 1.0                    # ... what they say together, tempered (the words of one text are not independent)
WORDS_STRONG = math.log(2)       # a word whose counterparties are mostly (WORDS_MOST) of one category, at least twice the usual
WORDS_MOST = 0.5                 # share of it, is a reason of its own ...
WORDS_COMMON, WORDS_NEARLY = 0.12, 0.8     # ... one in many counterparties of all (a town most shops of one kind name): nearly all
WORDS_MANY = 10                  # ... many: at least this many counterparties (with fewer, nearly all of them is out of reach)
WORDS_ONE = 0.55                 # ... with fewer than two of them, the words of others are at most unsure
WORDS_WEAK = 0.4                 # ... with none, less (a word that tells at least WORDS_TELLS and speaks for it is the reason)
WORDS_TELLS = 0.6
WORDS_RARE = 50                  # a word of at most one in this many counterparties tells fully (telling) ...
WORDS_NONE = 0.05                # ... one that tells less than this: nothing
_LETTERS = re.compile(r"(?<![a-z])[a-z]{3,30}(?![a-z])")
_sumprod = getattr(math, "sumprod", None) or (lambda a, b: sum(map(operator.mul, a, b)))


def chance(k: int, n: int) -> float:
    """How likely the next case is like k of n earlier ones (Laplace's rule of succession)."""
    return (k + 1) / (n + 2)


def level_of(p: float) -> str:
    return "high" if p >= HIGH - 1e-9 else "medium" if p >= MEDIUM - 1e-9 else "low"


@lru_cache(maxsize=65536)
def text_words(s: str) -> frozenset:
    """The words of a text as the suggestions compare them: folded like MoneyMoney (ä as ae ...), letters only, 3 to 30."""
    return frozenset(sys.intern(w) for w in _LETTERS.findall(_fold(s))) if s else frozenset()


# the towns: Germany's cities (100,000 people and more) as banks write them (umlauts as ae or without the dots) -- the place of a
# card payment, in its text whatever was bought (a town that only one kind of shop of yours names tells the kind by chance);
# not those that are words as well (Essen, Halle, Siegen, Hagen, Worms)
PLACES = frozenset("""berlin hamburg muenchen munchen koeln koln frankfurt main stuttgart duesseldorf dusseldorf leipzig dortmund bremen
    dresden hannover nuernberg nurnberg duisburg bochum wuppertal bielefeld bonn muenster munster mannheim karlsruhe augsburg wiesbaden
    moenchengladbach monchengladbach gelsenkirchen aachen braunschweig kiel chemnitz magdeburg freiburg krefeld mainz luebeck lubeck
    erfurt oberhausen rostock kassel potsdam saarbruecken saarbrucken ludwigshafen oldenburg muelheim mulheim osnabrueck osnabruck
    leverkusen darmstadt heidelberg solingen herne neuss regensburg paderborn ingolstadt offenbach fuerth furth wuerzburg wurzburg ulm
    heilbronn pforzheim wolfsburg goettingen gottingen bottrop reutlingen erlangen bremerhaven koblenz remscheid trier recklinghausen
    jena moers salzgitter guetersloh gutersloh hildesheim hanau kaiserslautern cottbus schwerin esslingen ludwigsburg gera iserlohn
    dueren duren tuebingen tubingen flensburg zwickau giessen ratingen""".split())

# the bank's words: the parts of SEPA's references and what a bank writes about how it was paid -- in many texts of every
# category, never a reason for one (the words of a category's name are looked for apart: Bargeld is one)
STOP = frozenset("eref mref cred svwz abwa abwe kref iban bic sepa lastschrift basislastschrift sammellastschrift kartenzahlung "
                 "girocard debitk debit visa mastercard maestro kartennr folgenr verfalld terminal datum uhr ueberweisung "
                 "dauerauftrag gutschrift einzug notprovided mandat mandatsreferenz glaeubiger glaeubigerid referenz "
                 "kundennr kundennummer zahlung umsatz buchung end ref kauf einkauf vielen dank fuer ihren "
                 # (and the months: "Miete Mai", "Lohn Mai", "Beitrag Mai" -- in texts of every category alike)
                 "januar februar maerz marz april mai juni juli august september oktober november dezember "
                 "jan feb mrz apr jun jul aug sep sept okt nov dez".split()) | PLACES


# a transaction's words, kept from one state read to the next while its texts stay the same (a state read makes every
# transaction anew; the suggestions are made anew after each assignment): id -> (name, purpose, booking text, words)
_TX_WORDS: Dict[int, tuple] = {}


def _all_words(t: Tx) -> frozenset:
    v = _TX_WORDS.get(t.id)
    if v is not None and v[1] == t.purpose and v[0] == t.name and v[2] == t.booking_text:
        return v[3]
    ws = (text_words(t.name) | text_words(t.purpose) | text_words(t.booking_text)) - STOP
    if t.id > 0:
        _TX_WORDS[t.id] = (t.name, t.purpose, t.booking_text, ws)
    return ws


def _keep_only(cache: Dict[int, tuple], ledger: Ledger) -> None:
    """A cache by transaction id: the transactions no longer there let go (it grows no larger than the transactions read)."""
    if len(cache) <= len(ledger.txs) + 1000:
        return
    ids = {t.id for t in ledger.txs}
    for i in [i for i in list(cache) if i not in ids]:
        cache.pop(i, None)


# What a word of a transaction is known to stand for -- shops, brands and words as banks write them (folded) -- and the words of a
# category's name that fit it: before you have assigned anything, REWE suggests your category "Lebensmittel" (or "Supermarkt"),
# Aral "Tanken". Only your categories, found by their names; a guess (KNOWN_GUESS), weaker than anything you assigned. A word of five
# letters or more also within a longer one (Stadtapotheke, Stromabschlag); "in": only for money coming in.
KNOWN = {
    "groceries": ("rewe edeka aldi lidl penny kaufland norma tegut alnatura biomarkt bioladen hofladen globus marktkauf nahkauf famila "
                  "baeckerei backstube backhaus metzgerei fleischerei feinkost getraenkemarkt supermarkt flink knuspr",
                  "lebensmittel supermarkt groceries nahrungsmittel"),
    "drugstore": ("drogerie rossmann budni douglas", "drogerie koerperpflege hygiene kosmetik"),
    "restaurant": ("restaurant ristorante trattoria pizzeria gasthaus gasthof wirtshaus brauhaus biergarten bistro imbiss kebap kebab "
                   "doener sushi cafe mcdonalds burger vapiano osteria starbucks subway lieferando wolt kantine mensa",
                   "restaurant gastronomie ausgehen gaststaette imbiss cafe lieferdienst auswaerts"),
    "fuel": ("aral shell esso totalenergies agip avia tankstelle", "tanken benzin kraftstoff sprit tankstelle diesel treibstoff fuel"),
    "transit": ("bahn rheinbahn flixbus flixtrain mvg mvv bvg hvv kvb vgn rmv vvs vrr uestra fahrkarte deutschlandticket nahverkehr "
                "verkehrsbetriebe", "oepnv bahn nahverkehr verkehrsmittel fahrkarte zug transit oeffentliche"),
    "insurance": ("versicherung allianz huk ergo axa devk barmenia debeka generali signal iduna provinzial gothaer zurich hannoversche "
                  "haftpflicht hausrat", "versicherung insurance"),
    "telecom": ("telekom vodafone telefonica congstar mobilcom drillisch freenet klarmobil mobilfunk festnetz simyo fonic",
                "telefon internet mobilfunk kommunikation handy telekommunikation"),
    "streaming": ("netflix spotify disney dazn audible youtube deezer joyn paramount crunchyroll storytel",
                  "abo abonnement streaming unterhaltung medien subscription"),
    "health": ("apotheke docmorris zahnarzt zahnarztpraxis arztpraxis praxis physiotherapie physio krankengymnastik optik optiker "
               "fielmann klinik klinikum krankenhaus heilpraktiker orthopaedie hoergeraete", "gesundheit arzt apotheke medizin health medikamente"),
    "clothes": ("zalando zara uniqlo primark breuninger deichmann snipes schuhhaus modehaus boutique esprit vinted",
                "kleidung bekleidung mode schuhe clothing textilien"),
    "home": ("ikea bauhaus obi hornbach toom hagebau baumarkt jysk poco xxxlutz segmueller moebel eisenwaren gaertnerei "
             "raumausstatter dehner", "haushalt einrichtung moebel baumarkt garten heimwerken"),
    "sport": ("mcfit fitness kieser decathlon sportverein alpenverein kletterhalle boulderhalle tennisclub sportscheck sportclub "
              "turnverein schwimmbad", "sport fitness"),
    "salary": ("gehalt lohn bezuege besoldung gehaltszahlung", "gehalt lohn salary verdienst einkommen"),
    "rent": ("miete mietzahlung kaltmiete warmmiete mietzins", "miete rent kaltmiete"),
    "energy": ("strom gas stadtwerke vattenfall enbw polarstern naturstrom lichtblick rheinenergie erdgas fernwaerme",
               "strom gas energie nebenkosten heizung"),
    "cash": ("bargeld bargeldauszahlung geldautomat barauszahlung barabhebung", "bargeld barabhebung cash"),
    "donation": ("spende unicef greenpeace caritas diakonie misereor wwf kinderdorf", "spende charity gemeinnuetzig"),
    "refund": ("krankenkasse kostenerstattung", "erstattung krankenkasse rueckerstattung"),
    "taxes": ("finanzamt finanzkasse steuer", "steuer finanzamt tax"),
    "books": ("thalia hugendubel buchhandlung weltbild", "buecher buch literatur"),
    "electronics": ("mediamarkt saturn cyberport notebooksbilliger alternate conrad", "elektronik technik computer hardware electronics"),
    "travel": ("hotel booking airbnb lufthansa ryanair eurowings easyjet condor expedia hostel", "reisen reise urlaub travel ferien"),
    "parking": ("parkhaus parkgebuehr easypark parkster parkplatz", "parken parkgebuehren parking"),
    "car": ("werkstatt autowerkstatt tuev dekra adac autohaus reifen", "auto kfz fahrzeug pkw werkstatt"),
}
KNOWN_IN = {"salary", "refund"}         # only for money coming in
_KNOWN_WORD = {w: c for c, (ws, _) in KNOWN.items() for w in ws.split()}
_KNOWN_LONG = sorted((w for w in _KNOWN_WORD if len(w) >= 5), key=lambda w: (-len(w), w))


@lru_cache(maxsize=65536)
def known_as(w: str) -> Tuple[str, str]:
    """(what the word is known to stand for, the known word in it) -- ("", "") where nothing is known."""
    c = _KNOWN_WORD.get(w)
    if c:
        return c, w
    for k in _KNOWN_LONG:
        if len(w) >= len(k) + 3 and (w.startswith(k) or w.endswith(k)):
            return _KNOWN_WORD[k], k
    return "", ""


def _fits_name(cw: str, kw: str) -> bool:
    """A word of a category's name fits a word KNOWN gives for it: the same, or with an ending (Versicherungen, Restaurants)."""
    return cw == kw or (cw.startswith(kw) and (len(kw) >= 5 or len(cw) - len(kw) <= 2))


def _shown(t: Tx, w: str) -> str:
    """A word as the transaction writes it (the folded form only where it is not found)."""
    for x in re.split(r"[^\wäöüÄÖÜß]+", (t.name or "") + " " + (t.purpose or "") + " " + (t.booking_text or "")):
        if x and _fold(x) == w:
            return x
    return w


def _top(cats: Iterable[str]) -> Tuple[str, int, int]:
    """(the most common category, how often, of how many) -- among equals the first by name."""
    if isinstance(cats, list) and len(cats) == 1:
        return cats[0], 1, 1
    c = Counter(cats)
    n = sum(c.values())
    cat, k = min(c.items(), key=lambda kv: (-kv[1], kv[0]))
    return cat, k, n


def _cents(x: float) -> int:
    return int(round(x * 100))


class Meaning:
    """For suggestions by meaning: the embeddings of transactions' texts the assistant already made (never new ones) -- sig
    names their state (model, how many), vectors(txs) gives {id: numbers} for those that have one; cache: the counterparties'
    embeddings made before (kept by the caller across states of your assignments -- only what changed is made anew)."""

    def __init__(self, sig: Any, vectors: Callable[[List[Tx]], Dict[int, Sequence[float]]], cache: Optional[dict] = None):
        self.sig, self.vectors = sig, vectors
        self.cache = cache if cache is not None else {}


class Hints:
    """What the suggestions are made of -- your categories (MoneyMoney's and what waits to be written): by counterparty, the
    words other counterparties had, the most common one per area and direction, the words of the categories' names, and the
    bookings a counter-booking can be. Made once for a state of the transactions and your assignments (service keeps it).
    area_of: account -> area; counter_accounts: the accounts a counter-booking can be on (None: all); assignable: the
    categories that exist in MoneyMoney (None: not known -- all); transfer: your category for transfers, is_transfer: whether
    a category is one; everyday: whether a category is income or spending (the most common one is guessed only among those --
    never saving, a repayment or a transfer; None: all but transfers)."""

    def __init__(self, d: dict, ledger: Ledger, area_of: Optional[Dict[str, str]] = None, counter_accounts: Optional[set] = None,
                 assignable: Optional[set] = None, transfer: Optional[str] = None, is_transfer: Optional[Callable[[str], bool]] = None,
                 everyday: Optional[Callable[[str], bool]] = None):
        self.area_of = area_of or {}
        self.accounts = ledger.accounts
        self.is_transfer = is_transfer or (lambda p: False)
        self.transfer = transfer if transfer and (assignable is None or transfer in assignable) else None
        self.by_iban: Dict[str, list] = defaultdict(list)       # counterparty IBAN -> [(area, sign, cents, category, tx, currency)]
        self.by_name: Dict[str, list] = defaultdict(list)       # its name (normalised) -> the same
        self.rows: Dict[int, tuple] = {}                        # transaction -> its row there
        self.words: Dict[tuple, Dict[str, set]] = {}            # (area or "*", sign, word) -> category -> counterparties that had it
        self.common: Dict[tuple, Counter] = defaultdict(Counter)    # (area or "*", sign) -> categories
        self.direction: Dict[str, List[int]] = defaultdict(lambda: [0, 0])     # category -> [out, in]
        self.texts: Dict[tuple, list] = defaultdict(list)       # (area, sign, counterparty, category) -> its transactions (meaning)
        self.names: Dict[str, str] = {}                         # counterparty -> its name as shown
        self.cents: Dict[int, list] = defaultdict(list)         # amount in cents -> [(tx, category)] a counter-booking can be
        self.own = ledger.own_ibans()
        self.paypal = frozenset(u for u, a in ledger.accounts.items() if paypal_account(a))     # your accounts at PayPal
        self.paired = paired(ledger)                            # the cash flow paired them already
        self._party: dict = {}
        self._mean: Optional[tuple] = None
        self._meant: Dict[int, Any] = {}
        self._meaning_rest = 0                                  # (_by_meaning: left for the next call)
        every: Dict[str, set] = defaultdict(set)                # counterparty -> the words of all its texts (with a category or not)
        still: Dict[tuple, set] = defaultdict(set)              # (area, sign, counterparty) -> the words of its texts without a category
        for t in ledger.txs:
            if not t.booked or t.id <= 0 or own_booking(t):
                continue
            path = effective(d, t)[0]
            cents = _cents(t.amount)
            if counter_accounts is None or t.account_uuid in counter_accounts:
                self.cents[cents].append((t, path))
            area, sign = str(self.area_of.get(t.account_uuid, "")), (-1 if t.amount < 0 else 1)
            ws = _all_words(t)
            party = None
            if ws:
                party = _party(t) or "purpose:" + purpose_key(t.purpose, 4)
                every[party] |= ws
                if not path:
                    still[(area, sign, party)] |= ws
            if not path or (assignable is not None and path not in assignable):
                continue
            s = self.rows[t.id] = (area, sign, abs(cents), path, t, self.currency(t))
            iban = (t.counter_iban or "").replace(" ", "").upper()
            if len(iban) >= 8:
                self.by_iban[iban].append(s)
            nm = norm_name(t.name)
            if nm:
                self.by_name[nm].append(s)
            if party is None:
                party = _party(t) or "purpose:" + purpose_key(t.purpose, 4)
            self.names[party] = (t.name or t.purpose or "")[:60]
            if not self.is_transfer(path) and (everyday is None or everyday(path)):      # (the most common: of income or spending only)
                self.common[(area, sign)][path] += 1
                self.common[("*", sign)][path] += 1
            self.direction[path][0 if sign < 0 else 1] += 1
            self.texts[(area, sign, party, path)].append(t)
        # the words each counterparty had per category (its latest texts), in its area and in all (one area: in all only) --
        # a word for each of its categories with at least WORDS_SLIP as many of its texts with it as its main one has: a slip
        # (four visits of a restaurant as dining, one as groceries) gives no vote to the other (night of 3.18.261)
        several = len({str(v) for v in self.area_of.values()}) > 1
        per: Dict[tuple, Dict[str, Counter]] = defaultdict(lambda: defaultdict(Counter))      # (area, sign, party) -> word -> its texts per category
        for (area, sign, party, path), txs in self.texts.items():
            if len(txs) > WORDS_TEXTS:
                txs = sorted(txs, key=lambda t: (t.booking_date, t.id))[-WORDS_TEXTS:]
            got = per[(area, sign, party)]
            for t in txs:
                for w in _all_words(t):
                    got[w][path] += 1
        for (area, sign, party), got in per.items():
            for w, paths in got.items():
                top = max(paths.values())
                for path, k in paths.items():
                    if k < WORDS_SLIP * top:
                        continue
                    for key in (((area, sign, w), ("*", sign, w)) if several else (("*", sign, w),)):
                        m = self.words.get(key)
                        if m is None:
                            m = self.words[key] = {}
                        ps = m.get(path)
                        if ps is None:
                            ps = m[path] = set()
                        ps.add(party)
        for key, m in self.words.items():                   # per word: [(counterparties, category, them)] most first, and how many had it
            rows = sorted(((len(ps), cat, ps) for cat, ps in m.items()), key=lambda x: (-x[0], x[1])) if len(m) > 1 else [(len(ps), cat, ps) for cat, ps in m.items()]
            had = set().union(*m.values()) if len(m) > 1 else rows[0][2]
            self.words[key] = (rows, had)
        # how common a word is: the counterparties that had it among all of them, with a category or without, in either
        # direction and any area -- a town or the bank's words: nearly all; the kind of a shop (Bäckerei, Apotheke): a few
        self.df: Counter = Counter()
        for ws in every.values():
            self.df.update(ws)
        self.nparties = len(every)
        # per word, the counterparties that had it only in texts still without a category (in its area and in all): how they
        # are categorised is not known -- each counts as one more of the usual mix (unknown: their number, those with one left out)
        unknown: Dict[tuple, set] = defaultdict(set)
        for (area, sign, party), ws in still.items():
            for w in ws:
                for key in (((area, sign, w), ("*", sign, w)) if several else (("*", sign, w),)):
                    unknown[key].add(party)
        self.unknown: Dict[tuple, frozenset] = {}
        for key, ps in unknown.items():
            e = self.words.get(key)
            self.unknown[key] = frozenset(ps - e[1] if e else ps)
        # the usual mix: counterparties per category (a counterparty with two categories counts for both), in its area and in all
        self.base: Dict[tuple, Counter] = defaultdict(Counter)
        for (area, sign, party, path) in self.texts:
            for key in (((area, sign), ("*", sign)) if several else (("*", sign),)):
                self.base[key][path] += 1
        self._words_seen: Dict[tuple, Optional[tuple]] = {}
        self._pis: Dict[tuple, tuple] = {}
        self._tells: Dict[int, float] = {}
        self.catword: Dict[str, set] = defaultdict(set)         # word of a category's name -> categories
        self.catstem: Dict[str, set] = defaultdict(set)         # ... without an ending of up to two letters (Versicherungen: versicherung)
        self.known: Dict[str, list] = defaultdict(list)          # what a word is known to stand for (KNOWN) -> [(how well, category)]
        for path in sorted(assignable if assignable is not None else self.direction):
            if self.is_transfer(path):
                continue                                         # a transfer: by the counter-booking, never by a word
            for w in text_words(path.replace(" / ", " ")):
                if len(w) >= 4:
                    self.catword[w].add(path)
                if len(w) >= 6:
                    self.catstem[w[:max(6, len(w) - 2)]].add(path)
            parts = path.split(" / ")
            for c, (_, names) in KNOWN.items():          # what is known: your categories whose name fits (its last part: more)
                fit = max((2 if i == len(parts) - 1 else 1 for i, part in enumerate(parts) for cw in text_words(part)
                           if any(_fits_name(cw, kw) for kw in names.split())), default=0)
                if fit:
                    self.known[c].append((fit, path))
        _keep_only(_TX_WORDS, ledger)

    def currency(self, t: Tx) -> str:
        a = self.accounts.get(t.account_uuid)
        return ((a.currency if a else "") or "EUR").upper()

    # -- the counterparty's own past ---------------------------------------------------------------------------------------
    def _lot(self, kind: str, key: str, area: Optional[str], sign: int) -> Optional["_Lot"]:
        """The counterparty's transactions with a category in an area (None: in all) and direction, counted once (kept) --
        None: none. Made whole before it is kept (requests run side by side)."""
        ck = (kind, key, area)
        got = self._party.get(ck)
        if got is None:
            hist = (self.by_iban if kind == "iban" else self.by_name).get(key) or []
            here = hist if area is None else [s for s in hist if s[0] == area]
            got = {x: _Lot(rows) for x in (-1, 1) for rows in ([s for s in here if s[1] == x],) if rows}
            self._party[ck] = got
        return got.get(sign)

    def _past(self, kind: str, key: str, area: str, sign: int, cur: str, less: Optional[tuple] = None) -> Optional[dict]:
        """What the counterparty's past says: in this area where it has any there, else in all; amounts compared only in the
        transaction's currency. Categories counted (Counter): all of it (prior), per amount, per word of the purpose, per
        side of the split by amount. less: as if this transaction of it (its row; in this area and direction) had no category
        (Kategorisieren → Auffällig) -- taken off what was counted once: the whole past read anew for each of its
        bookings is every one of them against every other."""
        for scope in (area, None):
            same, other = self._lot(kind, key, scope, sign), self._lot(kind, key, scope, -sign)
            if same is not None and (less is None or len(same.rows) > 1):
                return same.past(cur, less)
            if other is not None:
                return {"reverse": _top(other.prior.elements()), "reverse_prior": other.prior}
        return None

    @staticmethod
    def _like(sub: Counter, p: dict) -> Tuple[str, int, int, float]:
        """Of the counterparty's transactions like this one (sub: their categories counted) -- with its whole past as the
        prior, worth one transaction: (category, k, n, how likely)."""
        n_all, n = sum(p["prior"].values()), sum(sub.values())
        cat = max(sub, key=lambda x: (sub[x] + p["prior"][x] / n_all, x))
        return cat, sub[cat], n, (sub[cat] + p["prior"][cat] / n_all) / (n + 1)

    def _keys(self, t: Tx) -> List[Tuple[str, str]]:
        iban = (t.counter_iban or "").replace(" ", "").upper()
        return ([("iban", iban)] if len(iban) >= 8 else []) + ([("name", norm_name(t.name))] if norm_name(t.name) else [])

    def _subsets(self, t: Tx, p: dict) -> List[Tuple[int, str, Counter, list]]:
        """The counterparty's transactions like this one, where its categories differ: (how telling, kind, their categories,
        what the reason names) -- exactly this amount, a word of this purpose, the same side of the split by amount."""
        c = abs(_cents(t.amount))
        out = []
        eq = p["amounts"].get(c)
        if eq and sum(eq.values()) < p["n"]:
            out.append((3, "party_amount", eq, [c / 100]))
        for w in sorted(text_words(t.purpose) | text_words(t.booking_text)):
            had = p["words"].get(w)
            if had and self.telling(w) >= WORDS_TELLS:           # (never a word most counterparties have: a town)
                out.append((2, "party_word", had, [_shown(t, w)]))
        if p["stump"]:
            mid, below, above, low_max, high_min = p["stump"]
            if c <= low_max or c >= high_min:                    # (between the two sides: neither)
                out.append((1, "party_below" if c < mid else "party_above", below if c < mid else above, [mid / 100]))
        return out

    def _pasts(self, t: Tx, area: str, sign: int, without: bool = False) -> List[Optional[dict]]:
        """The counterparty's past by its IBAN and by its name -- without: as if this transaction had no category."""
        cur, less = self.currency(t), self.rows.get(t.id) if without else None
        return [self._past(kind, key, area, sign, cur, less) for kind, key in self._keys(t)]

    def _party_hint(self, t: Tx, area: str, sign: int, pasts: Optional[List[Optional[dict]]] = None) -> List[tuple]:
        """The counterparty's past: where all of it has one category, its share; where its categories differ, those of its
        transactions that are like this one (_subsets; its whole past as the prior: one of them does not outweigh twenty
        others) -- the likeliest of these; one of them for another category (from 50 %) comes as a hint of its own (it takes
        from the first). Only where none is like this one, all of it. pasts: _pasts, where the caller has them."""
        best: Optional[List[tuple]] = None
        for p in self._pasts(t, area, sign) if pasts is None else pasts:
            if p is None:
                continue
            if "reverse" in p:
                cat, k, n = p["reverse"]
                found = [(REVERSE * chance(k, n), 0, cat, {"k": "party_reverse", "a": [k, n]})]
            elif not p["mixed"]:
                cat, k = next(iter(p["prior"].items()))
                found = [(chance(k, k), 0, cat, {"k": "party", "a": [k, k]})]
            else:
                cands = []                                       # (how likely, among equals the more telling, category, why)
                for rank, kk, sub, extra in self._subsets(t, p):
                    cat, k, n, pr = self._like(sub, p)
                    cands.append((pr, rank, cat, {"k": kk, "a": [k, n] + extra}))
                if not cands:
                    cat, k, n = _top(p["prior"].elements())
                    cands.append((chance(k, n), 0, cat, {"k": "party", "a": [k, n]}))
                cands.sort(key=lambda x: (-x[0], -x[1], x[2]))
                found = [cands[0]]
                rival = next((x for x in cands if x[2] != cands[0][2]), None)
                if rival and rival[0] >= 0.5:
                    found.append(rival)
            if best is None or found[0][0] > best[0][0]:
                best = found
        if not best:
            return []
        return [("party", best[0][2], best[0][0], best[0][3])] + [("party_other", x[2], x[0], x[3]) for x in best[1:]]

    # -- what others show ---------------------------------------------------------------------------------------------------
    def telling(self, w: str, k: int = 0) -> float:
        """How much a word can tell for a category, 0 to 1, by how few of all counterparties had it outside it (with another
        category or none -- k: its counterparties in it; the transaction's own one left out): at most one in WORDS_RARE
        fully, all of them nothing -- a town is in most texts and so in every category, never a reason; a word nearly only
        of your insurances tells, however many of them you have."""
        out = max(0, self.df.get(w, 0) - 1 - k)
        got = self._tells.get(out)
        if got is None:
            share = (out + 1) / (self.nparties + WORDS_RARE)      # (few counterparties: as if among WORDS_RARE more)
            got = self._tells[out] = max(0.0, min(1.0, math.log(1 / share) / math.log(WORDS_RARE)))
        return got

    def _prior(self, scope: tuple) -> Tuple[Dict[str, float], float]:
        """The usual mix in a scope (area or all, direction): the share of counterparties with a category, smoothed --
        ({category: share}, the share of one it has none of) -- kept."""
        got = self._pis.get(scope)
        if got is None:
            base = self.base.get(scope) or Counter()
            div = sum(base.values()) + len(base) + 1.0
            got = self._pis[scope] = ({c: (k + 1.0) / div for c, k in base.items()}, 1.0 / div)
        return got

    def _words_best(self, t: Tx, area: str, sign: int, own: frozenset) -> Optional[tuple]:
        """The words of the transaction that other counterparties had (counted by counterparty: the same shop a hundred times
        is one) -- all of them together, each by how its counterparties are categorised against the usual mix (naive Bayes):
        a word speaks for a category by k of its counterparties there against what the usual mix would give WORDS_PRIOR of
        them plus one for each counterparty without a category that had it too (a word you assigned three times among
        seventy without a category says little), weighed by how much it can tell (telling: a town, the bank's words nothing).
        Words that point to the same counterparties are one reason. In this area where two or more had a word there, else
        in all. ("word", category, how likely, why, the word that tells most (folded), its key, its words, the categories'
        chances) -- kept; one word alone (or words of the same counterparties) is at most WORDS_ONE."""
        ws = _all_words(t)
        ck = (area, sign, ws, own)
        if ck in self._words_seen:
            return self._words_seen[ck]
        feats: Dict[tuple, tuple] = {}
        for w in sorted(ws):
            got = None
            for a in (area, "*"):
                key = (a, sign, w)
                e = self.words.get(key)
                if not e:
                    continue
                rows, had = e
                n = len(had) - sum(1 for o in own if o in had)
                if n >= 2 or (a == "*" and n >= 1):
                    got = (key, rows, n)
                    break
            if got is None:
                continue
            key, rows, n = got
            if self.telling(w, rows[0][0]) < WORDS_NONE:
                continue                                     # (in nearly all texts: nothing to say for any of its categories)
            ks = tuple((cat, k) for cat, k in ((cat, len(ps) - sum(1 for o in own if o in ps)) for _, cat, ps in rows) if k > 0)
            unk = self.unknown.get(key, frozenset())
            u = len(unk) - sum(1 for o in own if o in unk)
            sig = (key[0], ks, u)
            old = feats.get(sig)
            if old is None:
                feats[sig] = ([w], w, key, ks, n, u)
            else:
                old[0].append(w)
                if (self.df.get(w, 0), -len(w), w) < (self.df.get(old[1], 0), -len(old[1]), old[1]):      # (stands for them: the rarest)
                    feats[sig] = (old[0], w) + old[2:]
        if not feats:
            self._words_seen[ck] = None
            return None
        scope = (area, sign) if (area, sign) in self.base else ("*", sign)
        pis, pi0 = self._prior(scope)
        ev: Dict[str, float] = defaultdict(float)          # category -> what the words say for it (log of the odds they add)
        by: Dict[str, list] = defaultdict(list)            # category -> [(what one word adds, the word, k, n)]
        for alike, w, key, ks, n, u in feats.values():
            pws, pw0 = self._prior((key[0], sign))
            mass = WORDS_PRIOR + WORDS_UNKNOWN * u
            for cat, k in ks:
                tell = self.telling(w, k)
                if tell < WORDS_NONE:
                    continue
                pc = pws.get(cat, pw0)
                ev[cat] += tell * math.log1p(k / (mass * pc))         # (against none of them: what all words share cancels)
                share = (k + mass * pc) / (n + mass)               # how many of its counterparties have it (those without one: the usual mix)
                odds = share / max(1e-9, 1 - share) / (pc / (1 - pc))      # ... against the usual mix
                by[cat].append((tell * math.log(odds), w, k, n, share, tell, alike))
        if not ev:
            self._words_seen[ck] = None
            return None
        rest = 1.0 - sum(pis.get(c, pi0) for c in ev)
        odds = {c: pis.get(c, pi0) * math.exp(x / WORDS_T) for c, x in ev.items()}
        z = sum(odds.values()) + max(rest, 0.0)
        chances = {c: o / z for c, o in odds.items()}
        cat = min(chances, key=lambda c: (-chances[c], c))
        p = chances[cat]
        ranked = sorted(by[cat], key=lambda x: (-x[0], x[1]))
        # (many: of the counterparties there are -- not as if among WORDS_RARE more, which let the town of a small world, in 12 of
        # 52, count as rare: night of 3.18.97 --, and at least WORDS_MANY: a word of a few shops of one kind still tells)
        most = lambda x: x[4] >= (WORDS_MOST if self.df.get(x[1], 0) < max(WORDS_MANY, WORDS_COMMON * self.nparties) else WORDS_NEARLY)
        strong = [x for x in ranked if x[0] >= WORDS_STRONG and most(x) and x[5] >= WORDS_TELLS and x[2] >= 2]
        some = strong or sorted((x for x in ranked if x[0] > 0 and most(x) and x[5] >= WORDS_TELLS and x[2] >= 2),
                                key=lambda x: (-x[4], -x[0], x[1]))[:1]
        if not some:                                     # only words that tell nothing (a town, the bank's words) or mostly land
            self._words_seen[ck] = None                  # elsewhere: no reason
            return None
        words = [(v, x[2], x[3]) for x in some for v in sorted(x[6], key=lambda v: (self.df.get(v, 0), -len(v), v))]
        if len(strong) < 2 and len(words) < 2:          # one word alone (also: several, but only ever together -- they count)
            p = min(p, WORDS_ONE if strong else WORDS_WEAK)
        elif not strong:
            p = min(p, WORDS_WEAK)
        top = some[0]
        named = words[:3]
        best = ("word", cat, WORDS * p, {"k": "word", "a": [top[2], top[3], top[1]]}, top[1],
                next(f[2] for f in feats.values() if f[1] == top[1]), named, chances)
        self._words_seen[ck] = best
        return best

    def _words_hint(self, t: Tx, area: str, sign: int, own: frozenset) -> Optional[tuple]:
        best = self._words_best(t, area, sign, own)
        if not best:
            return None
        return best[:3] + ([{"k": "word", "a": [k, n, _shown(t, w)]} for w, k, n in best[6]], frozenset(w for w, _, _ in best[6]))

    def _catname_hint(self, t: Tx, sign: int) -> Optional[tuple]:
        """A word of the transaction in the name of one of your categories (Versicherungsbeitrag -- Versicherungen): a guess --
        not where a category was only ever used in the other direction."""
        hits: Dict[str, set] = defaultdict(set)
        for w in _all_words(t):
            for cat in self._named(w):
                o, i_ = self.direction.get(cat, (0, 0))
                if (o if sign < 0 else i_) or not (i_ if sign < 0 else o):
                    hits[cat].add(w)
        if not hits:
            return None
        ranked = sorted(hits.items(), key=lambda kv: (-len(kv[1]), -sum(self.direction.get(kv[0], (0, 0))), kv[0]))
        cat, ws = ranked[0]
        sure = len(ranked) == 1 or len(ranked[1][1]) < len(ws)
        return ("catname", cat, CATNAME if sure else CATNAME - 0.05, {"k": "catname", "a": [_shown(t, sorted(ws)[0])]}, frozenset(ws))

    def _named(self, w: str) -> set:
        """The categories with the word in their name."""
        found = set(self.catword.get(w, ()))
        for i in range(5, len(w)):                               # the word goes on after a word of the name (Stromabschlag: Strom)
            found |= self.catword.get(w[:i], set())
        for i in range(6, len(w) + 1):                           # ... or after its stem (Versicherungsbeitrag, Versicherung: Versicherungen)
            found |= self.catstem.get(w[:i], set())
        return found

    def _known_hint(self, t: Tx, sign: int) -> Optional[tuple]:
        """A word of the transaction known to stand for something (KNOWN: REWE -- groceries) and your category whose name fits
        it, its last part before the others: a guess (KNOWN_GUESS; several that fit as well, or only by a first part: less) -- not
        where a category was only ever used in the other direction."""
        best: Optional[tuple] = None
        for w in sorted(_all_words(t)):
            c, kw = known_as(w)
            if not c or (c in KNOWN_IN and sign < 0):
                continue
            fits = []
            named = self._named(w)
            for fit, cat in self.known.get(c, ()):
                if cat in named:
                    continue                                     # the word is in its name: that is one reason (catname), not two
                o, i_ = self.direction.get(cat, (0, 0))
                if (o if sign < 0 else i_) or not (i_ if sign < 0 else o):
                    fits.append((fit, sum(self.direction.get(cat, (0, 0))), cat))
            if not fits:
                continue
            fits.sort(key=lambda x: (-x[0], -x[1], x[2]))
            sure = fits[0][0] == 2 and (len(fits) == 1 or fits[1][0] < 2)
            cand = (KNOWN_GUESS if sure else KNOWN_GUESS - 0.1, fits[0][0], fits[0][2], c, w)
            if best is None or cand[:2] > best[:2]:
                best = cand
        if not best:
            return None
        return ("known", best[2], best[0], {"k": "known", "a": [_shown(t, best[4]), best[3]]}, frozenset((best[4],)))

    def _common_hint(self, area: str, sign: int) -> Optional[tuple]:
        """Nothing else known: the most common category of payments in this direction in this area (else in all) -- its share
        is how likely it is right."""
        c = self.common.get((area, sign)) or self.common.get(("*", sign))
        if not c:
            return None
        cat, k = min(c.items(), key=lambda kv: (-kv[1], kv[0]))
        n = sum(c.values())
        return ("common", cat, chance(k, n), {"k": "common_out" if sign < 0 else "common_in", "a": [k, n]})

    # -- counter-booking ----------------------------------------------------------------------------------------------------
    def _counter_hint(self, t: Tx, area: str) -> Optional[tuple]:
        """Your transfer category where the money went to (came from) an account of yours: its IBAN is the other side, or the
        opposite amount is booked on another of your accounts within COUNTER_DAYS (without a category, or with a transfer one).
        Money to or from PayPal: your PayPal account has no IBAN, your bank names PayPal's own (or its bank code, or its name) --
        the other side is then looked for on your PayPal account, under whatever name it is booked there (the bank, a card)."""
        if not self.transfer or not _cents(t.amount):
            return None
        acc = self.own.get(t.counter_iban) if t.counter_iban else None
        on_paypal = t.account_uuid in self.paypal
        via = self.paypal if self.paypal and not on_paypal and not acc and names_paypal(t) else frozenset()
        if t.counter_iban and not acc and not via:
            return None                                          # it went to (came from) someone else's account
        cur, nm = self.currency(t), norm_name(t.name)
        cands = []
        for o, path in self.cents.get(-_cents(t.amount), ()):
            days = abs((o.booking_date - t.booking_date).days)
            if o.account_uuid == t.account_uuid or days > COUNTER_DAYS or (path and not self.is_transfer(path)) or o.id in self.paired:
                continue
            if self.currency(o) != cur:
                continue                                         # another currency
            shared = False
            if o.account_uuid in via:                            # to (from) PayPal, and there on your PayPal account
                if o.counter_iban and not self.own.get(o.counter_iban):
                    continue                                     # there from someone else
            elif on_paypal and o.account_uuid not in self.paypal and not self.own.get(o.counter_iban or "") and names_paypal(o):
                shared = self._paypal_rival(t, o, days)          # on your PayPal account, the other side names PayPal
                if shared is None:
                    continue
            else:
                if (t.counter_iban and not acc) or (o.counter_iban and not self.own.get(o.counter_iban)):
                    continue                                     # from someone else (PayPal's IBAN: only your PayPal account)
                if nm and norm_name(o.name) and norm_name(o.name) != nm:
                    continue                                     # both name a counterparty, and not the same: two payments
            cands.append((days, o.id, o, path, shared))
        if not cands:
            if acc and acc != t.account_uuid and acc in self.accounts:
                return ("counter", self.transfer, 0.6, {"k": "own_account", "a": [self.accounts[acc].name]})
            return None
        days, _, o, path, shared = min(cands, key=lambda x: (x[0], x[1]))
        p = 0.85 if path else 0.7 if len(cands) == 1 and days <= 2 and not shared else 0.6
        name = self.accounts[o.account_uuid].name if o.account_uuid in self.accounts else ""
        return ("counter", self.transfer, p, {"k": "counter_cat" if path else "counter", "a": [name, o.booking_date.isoformat()]})

    def _paypal_rival(self, t: Tx, o: Tx, days: int) -> Optional[bool]:
        """t on your PayPal account, o the bank's booking that names PayPal: is another booking on your PayPal account o's other
        side rather than t (a purchase there of the same amount next to the withdrawal)? None: one is closer to o, or as close
        and already a transfer -- then not t; True: one is as close (both possible); False: none."""
        tie = False
        for r, rp in self.cents.get(_cents(t.amount), ()):
            if (r.id == t.id or r.account_uuid not in self.paypal or r.id in self.paired or (rp and not self.is_transfer(rp))
                    or (r.counter_iban and not self.own.get(r.counter_iban)) or self.currency(r) != self.currency(t)):
                continue
            gap = abs((r.booking_date - o.booking_date).days)
            if gap < days or (gap == days and rp):
                return None
            tie = tie or gap == days
        return tie

    # -- by meaning ---------------------------------------------------------------------------------------------------------
    def _means(self, meaning: Meaning) -> Dict[tuple, list]:
        """(area, sign) and ("*", sign) -> [(counterparty, category, its embedding: the mean of its latest texts, unit length)]
        -- one made before for the same texts comes from meaning.cache (only complete ones are kept there)."""
        got = self._mean
        if got is not None and got[0] == meaning.sig:
            return got[1]
        keep = {k: sorted(v, key=lambda t: (t.booking_date, t.id))[-MEANING_PARTY:] for k, v in self.texts.items()}
        model = meaning.sig[0] if isinstance(meaning.sig, tuple) else meaning.sig
        keys = {k: (model, k, tuple(t.id for t in txs)) for k, txs in keep.items()}
        new = [t for k, txs in keep.items() if keys[k] not in meaning.cache for t in txs]
        vecs = meaning.vectors(new) if new else {}
        out: Dict[tuple, list] = defaultdict(list)
        cache: dict = {}
        for k, txs in keep.items():
            (area, sign, party, cat), ck = k, keys[k]
            if ck in meaning.cache:
                e = meaning.cache[ck]
            else:
                rows = [vecs[t.id] for t in txs if t.id in vecs]
                e = None
                if rows:
                    m = [sum(x) for x in zip(*(r[:MEANING_DIMS] for r in rows))]
                    norm = math.sqrt(_sumprod(m, m))
                    e = (party, cat, [x / norm for x in m]) if norm > 0 else None
                if len(rows) < len(txs):                         # (not all made yet: made anew next time)
                    e = e and e + (False,)
            if e is not None:
                if len(e) == 3:
                    cache[ck] = e
                out[(area, sign)].append(e[:3])
                out[("*", sign)].append(e[:3])
        meaning.cache.clear()
        meaning.cache.update(cache)
        self._meant = {}
        self._mean = (meaning.sig, out)
        return out

    def _meaning_hint(self, t: Tx, vec: Sequence[float], area: str, sign: int, own: set, means: dict) -> Optional[tuple]:
        q = list(vec[:MEANING_DIMS])
        norm = math.sqrt(_sumprod(q, q))
        if not norm:
            return None
        pool = means.get((area, sign)) or []
        if len({e[0] for e in pool} - own) < MEANING_K:
            pool = means.get(("*", sign)) or []
        best: Dict[str, tuple] = {}
        for party, cat, v in pool:
            if party in own:
                continue
            s = _sumprod(q, v) / norm
            if s >= MEANING_MIN and (party not in best or s > best[party][0]):
                best[party] = (s, cat, party)
        near = sorted(best.values(), key=lambda x: (-x[0], x[2]))[:MEANING_K]
        if not near:
            return None
        cat, k, n = _top(x[1] for x in near)
        like = next(x for x in near if x[1] == cat)
        return ("meaning", cat, MEANING * chance(k, n), {"k": "meaning", "a": [k, n, self.names.get(like[2], "")]})

    # -- all together -------------------------------------------------------------------------------------------------------
    def hints(self, t: Tx, pasts: Optional[List[Optional[dict]]] = None) -> List[tuple]:
        """(kind, category, how likely right, why) of each kind of hint that has one -- without meaning (see suggest); pasts:
        its counterparty's past, where the caller has it (_pasts: as if this transaction had no category)."""
        area, sign = str(self.area_of.get(t.account_uuid, "")), (-1 if t.amount < 0 else 1)
        own = _own(t)
        out = self._party_hint(t, area, sign, pasts)
        out += [h for h in (self._counter_hint(t, area), self._words_hint(t, area, sign, own), self._catname_hint(t, sign),
                            self._known_hint(t, sign), self._common_hint(area, sign)) if h]
        return out


def _own(t: Tx) -> frozenset:
    """The keys this transaction's counterparty can have among the others (its IBAN, its name, the start of its purpose)."""
    iban = (t.counter_iban or "").replace(" ", "").upper()
    nm = norm_name(t.name)
    return frozenset(k for k in ((iban if len(iban) >= 8 else ""), nm, ("" if nm else "purpose:" + purpose_key(t.purpose, 4))) if k)


def _mains(rows: Iterable[tuple]) -> List[Tuple[str, int]]:
    """After each row (as in Hints.by_iban): the most common category up to it (among equals the first by name), how often --
    one more of a category only ever makes that one more common."""
    seen: Dict[str, int] = {}
    top, most, out = "", 0, []
    for s in rows:
        cat = s[3]
        k = seen[cat] = seen.get(cat, 0) + 1
        if k > most or (k == most and cat < top):
            top, most = cat, k
        out.append((top, most))
    return out


def _stump(xs: list) -> Optional[tuple]:
    """Where the counterparty's categories part by the size of the amount (service charges below, rent above): the split
    between two amounts that leaves the most on the side of their side's category -- (split, the categories below counted,
    those above, the largest amount below, the smallest above); None where no split leaves at least two on each side with
    different categories, or where that split's sides do not lie clearly apart (STUMP_APART: Amazon's purchases of every size,
    three of six above 88 € by chance in one category, were taken as sure; night of 3.18.163). xs: its latest STUMP_TEXTS
    transactions, by amount."""
    n, best = len(xs), None
    below, above = _mains(xs), _mains(reversed(xs))
    for i in range(2, n - 1):
        if xs[i - 1][2] == xs[i][2]:
            continue
        (cl, kl), (cr, kr) = below[i - 1], above[n - i - 1]
        if cl != cr and (best is None or kl + kr > best[0]):
            best = (kl + kr, i)
    if not best:
        return None
    i = best[1]
    if xs[i][2] < STUMP_APART * xs[i - 1][2]:
        return None
    return ((xs[i - 1][2] + xs[i][2]) / 2, Counter(s[3] for s in xs[:i]), Counter(s[3] for s in xs[i:]), xs[i - 1][2], xs[i][2])


class _Counts:
    """Categories counted by something (an amount, a word) -- read one at a time (get), less one transaction of it (its keys
    and category) and only those with at least `least` and fewer than `under` of them; never copied: a past has thousands."""

    def __init__(self, counts: Dict[Any, Counter], keys: Iterable = (), cat: str = "", least: int = 1, under: Optional[int] = None):
        self.counts, self.keys, self.cat, self.least, self.under = counts, frozenset(keys), cat, least, under

    def get(self, key: Any) -> Optional[Counter]:
        c = self.counts.get(key)
        if c is None:
            return None
        if key in self.keys:
            c = _less(c, self.cat)
        n = sum(c.values())
        return c if n >= self.least and (self.under is None or n < self.under) else None


def _less(c: Counter, cat: str) -> Counter:
    """Counted categories less one of cat (none left: without it)."""
    c = Counter(c)
    c[cat] -= 1
    if not c[cat]:
        del c[cat]
    return c


class _Lot:
    """A counterparty's transactions (rows as in Hints.by_iban) in one area or all and one direction, counted once: what they
    say (past), also as if one of them had no category -- taken off the counts, never counted anew."""

    def __init__(self, rows: list):
        self.rows = rows
        self.prior = Counter(s[3] for s in rows)
        self._words: Optional[Dict[str, Counter]] = None        # word of the purpose -> the categories of the transactions with it
        self._by_cur: Dict[str, tuple] = {}                     # currency -> (amount -> categories, its latest by amount, the oldest of them, their split)
        self._plain: Dict[str, dict] = {}                       # currency -> what all of it says

    @staticmethod
    def _of(s: tuple) -> frozenset:
        return (text_words(s[4].purpose) | text_words(s[4].booking_text)) - STOP

    def words(self) -> Dict[str, Counter]:
        if self._words is None:
            words: Dict[str, Counter] = defaultdict(Counter)
            for s in self.rows:
                for w in self._of(s):
                    words[w][s[3]] += 1
            self._words = dict(words)
        return self._words

    def _cur(self, cur: str) -> tuple:
        got = self._by_cur.get(cur)
        if got is None:
            mine = [s for s in self.rows if s[5] == cur]
            amounts: Dict[int, Counter] = defaultdict(Counter)
            for s in mine:
                amounts[s[2]][s[3]] += 1
            late = sorted(mine, key=lambda s: (s[4].booking_date, s[4].id))[-STUMP_TEXTS - 1:]
            spare = late[0] if len(late) > STUMP_TEXTS else None     # (the one that comes in for one taken off)
            late.sort(key=lambda s: s[2])
            got = self._by_cur[cur] = (dict(amounts), late, spare, _stump([s for s in late if s is not spare]))
        return got

    def past(self, cur: str, less: Optional[tuple] = None) -> dict:
        """What it says (Hints._past) -- less: as if this row had no category."""
        if less is None:
            got = self._plain.get(cur)
            if got is None:
                got = self._plain[cur] = self._said(cur, len(self.rows), self.prior, None)
            return got
        return self._said(cur, len(self.rows) - 1, _less(self.prior, less[3]), less)

    def _said(self, cur: str, n: int, prior: Counter, less: Optional[tuple]) -> dict:
        out: Dict[str, Any] = {"n": n, "prior": prior, "mixed": len(prior) > 1, "amounts": _Counts({}), "words": _Counts({}), "stump": None}
        if not out["mixed"]:
            return out
        amounts, late, spare, out["stump"] = self._cur(cur)
        if less is None:
            out.update(amounts=_Counts(amounts), words=_Counts(self.words(), least=2, under=n))
            return out
        out["words"] = _Counts(self.words(), self._of(less), less[3], 2, n)
        out["amounts"] = _Counts(amounts, (less[2],) if less[5] == cur else (), less[3])
        rest = [s for s in late if s is not less]
        if less is not spare and len(rest) < len(late):          # (an older one than the latest: the split stays)
            out["stump"] = _stump(rest)
        return out


def combine(hs: List[tuple]) -> Optional[dict]:
    """The suggestion from the hints: the category whose best hint is likeliest; a second kind of hint for it adds half of
    what is left times its own; the best hint of another kind for another category (from 50 %) takes half of what it has above
    40 %. The most common category counts only where nothing else is known -- a guess (at most GUESS), no evidence about this
    transaction. Hints that rest on words (their fifth part: the words) and all on one word: at most WORDS_ONE. {category,
    chance, level, why}."""
    if not hs:
        return None
    if any(h[0] != "common" for h in hs):                # the most common category only where nothing else is known: a guess, never evidence
        hs = [h for h in hs if h[0] != "common"]
    else:
        hs = [h[:2] + (min(h[2], GUESS),) + h[3:] for h in hs]
    by: Dict[str, List[tuple]] = defaultdict(list)
    for h in hs:
        by[h[1]].append(h)

    def score(lst: List[tuple]) -> float:
        ps = sorted((h[2] for h in lst), reverse=True)
        return ps[0] + (0.5 * (1 - ps[0]) * ps[1] if len(ps) > 1 else 0.0)
    ranked = sorted(((score(lst), cat) for cat, lst in by.items()), key=lambda x: (-x[0], x[1]))
    p, cat = ranked[0]
    basis = by[cat]
    if all(len(h) > 4 for h in basis) and len(frozenset().union(*(h[4] for h in basis))) < 2:
        p = min(p, WORDS_ONE)                            # words only, and only one: the word of others, a category's name or what
                                                         # it is known for -- one reason however many kinds name it: never sure
    why = [w for h in sorted(by[cat], key=lambda h: -h[2]) for w in (h[3] if isinstance(h[3], list) else [h[3]])]     # (the words: a line each)
    kinds = {h[0] for h in by[cat]}
    rival = max(((h[2], h[1]) for h in hs if h[1] != cat and h[0] not in kinds), default=None, key=lambda x: x[0])
    if rival and rival[0] >= 0.5:
        p -= 0.5 * (rival[0] - 0.4)
        why.append({"k": "also", "a": [rival[1]]})
    p = round(max(0.0, min(1.0, p)), 3)                  # (the level that of the chance shown: 0.5996 is shown 0.6, "wahrscheinlich")
    return {"category": cat, "chance": p, "level": level_of(p), "why": why[:4]}


# ---------------------------------------------------------------------------
# What is still without a category
# ---------------------------------------------------------------------------

def needs_category(t: Tx, banks: Optional[set]) -> bool:
    """A transaction a category matters for: booked, of a bank account (loans, assets and the like count by their account,
    not their category), not one of Kontor's own bookings (mirror, interest, value)."""
    return t.booked and t.id > 0 and (banks is None or t.account_uuid in banks) and not own_booking(t)


def paired(ledger: Ledger) -> frozenset:
    """The bookings the cash flow paired as the two sides of a transfer (report.build_dataset, per area) -- changed with a report
    built meanwhile: what rests on them is kept only for these (service.category_hints, open_category_items)."""
    return frozenset().union(*tuple((getattr(ledger, "_paired", None) or {}).values()))


def transfers(ledger: Ledger, area_of: Optional[Dict[str, str]] = None) -> set:
    """Bank bookings that are a transfer whatever their category, so none is needed: the other side is another account of the
    same area (counter IBAN), or the cash flow found the counter-booking (e.g. entered by hand in a manual account; set when
    the report is built, report.build_dataset). A payment between two of your areas is not among them: a category says
    whether it is a salary or rent, or a contribution or withdrawal. area_of: account -> area (None: areas unknown, then only
    what the cash flow paired)."""
    ids: set = set()
    if area_of:
        own = ledger.own_ibans()
        for t in ledger.txs:
            p = own.get(t.counter_iban) if t.counter_iban else None
            if p is not None and p != t.account_uuid and area_of.get(p) is not None and area_of.get(p) == area_of.get(t.account_uuid):
                ids.add(t.id)
    return ids | paired(ledger)


def transfers_sig(ids: set) -> str:
    """Which bookings are transfers (transfers), in a few letters: the report and the list under Kategorisieren name it -- the
    page working through the list asks for it anew only when the report changed it (a payment you gave a category no longer the
    other side of one: that one counts again)."""
    return hashlib.sha1(",".join(str(i) for i in sorted(ids)).encode()).hexdigest()[:12]


AMOUNT_BOUND = 1e12     # a limit of the amount filter beyond any amount: held to this (the same bookings; in cents still a number)


def amount_bound(v: Any) -> Optional[float]:
    """A limit of the amount filter as a page sends it, with its sign (expenses below 0); None -- empty or not a number (no limit).
    Beyond ±AMOUNT_BOUND: that (-1e308 in cents would be no number)."""
    try:
        x = float(str(v).replace(",", ".")) + 0.0          # (-0 is 0)
    except (TypeError, ValueError):
        return None
    return max(-AMOUNT_BOUND, min(AMOUNT_BOUND, x)) if math.isfinite(x) and str(v).strip() else None


def amount_fits(amount: float, low: Optional[float] = None, high: Optional[float] = None, direction: str = "") -> bool:
    """The amount filter (Kategorisieren, Umsätze & Belege): low, high -- the amount with its sign from .. to, both included, to the
    cent (None: no limit; the wrong way round: swapped) -- expenses: up to 0, income: from 0; direction (the assistant, the
    overview) out -- expenses (below 0), in -- income (0 and above)."""
    if (direction == "out" and amount >= 0) or (direction == "in" and amount < 0):
        return False
    if low is not None and high is not None and low > high:
        low, high = high, low
    c = int(round(amount * 100))
    return (low is None or c >= int(round(low * 100))) and (high is None or c <= int(round(high * 100)))


def in_period(day: date, period: Optional[Tuple[Optional[date], Optional[date]]]) -> bool:
    """A booking day in your period under Kategorisieren (from, to; both included, None: open)."""
    start, end = period or (None, None)
    return (start is None or day >= start) and (end is None or day <= end)


def open_items(d: dict, ledger: Ledger, bereich_of: Dict[str, str], jahr: Optional[int] = None, bereich: Optional[str] = None,
               min_betrag: Optional[float] = None, limit: int = 400, banks: Optional[set] = None, hidden: Optional[set] = None,
               period: Optional[Tuple[Optional[date], Optional[date]]] = None, hints: Optional[Hints] = None,
               meaning: Optional[Meaning] = None, level: Optional[str] = None, max_betrag: Optional[float] = None,
               direction: str = "") -> Dict[str, Any]:
    """Transactions without a category (in MoneyMoney, nothing waiting), grouped by counterparty, each with Kontor's suggestion
    and how sure it is (Hints; with meaning: also by the embeddings the assistant made). banks: the accounts a category matters
    for (bank accounts); None: all. Transfers between your accounts are left out, and so are the areas you do not categorise
    (hidden: their ids) and what was booked outside the period you chose (period: from, to) -- the cash flow estimates their
    positions. assigned / assigned_sum / open_sum: the progress under the same filters -- how many have a category (MoneyMoney's
    or waiting) and the absolute sums in euros of those with and without one. levels: groups per level of their suggestion (all
    of them); level: only the groups of that level are listed (up to limit). min_betrag, max_betrag, direction: the amount
    filter (amount_fits)."""
    groups: Dict[str, dict] = {}
    total = 0
    # the progress: of the transactions these filters show, how many have a category (MoneyMoney's or waiting -- the cash flow
    # counts them where it says) and how many the cash flow estimates; amounts in cents, accounts in euros only (never converted)
    done, done_c, open_c = 0, 0, 0
    skip = transfers(ledger, bereich_of)
    own = ledger.own_ibans()
    if hints is None:
        hints = Hints(d, ledger, bereich_of)
    for t in ledger.txs:
        if not needs_category(t, banks) or t.id in skip:
            continue
        if jahr and t.booking_date.year != jahr:
            continue
        if not in_period(t.booking_date, period):
            continue
        if bereich and bereich_of.get(t.account_uuid) != bereich:
            continue
        if hidden and str(bereich_of.get(t.account_uuid)) in hidden:
            continue
        if (min_betrag is not None or max_betrag is not None or direction) and not amount_fits(t.amount, min_betrag, max_betrag, direction):
            continue
        cur = ((ledger.accounts[t.account_uuid].currency if t.account_uuid in ledger.accounts else "") or "EUR").upper()
        cents = int(round(abs(t.amount) * 100)) if cur == "EUR" else 0
        path, q = effective(d, t)
        if path:
            done += 1
            done_c += cents
            continue
        total += 1
        open_c += cents
        key = party_key(t) + ("" if cur == "EUR" else " " + cur)       # another currency: a group of its own (its sum in it, never mixed)
        g = groups.get(key)
        if g is None:
            g = groups[key] = {"key": key, "name": t.name[:80] or t.purpose[:80], "iban": (t.counter_iban or "")[:34], "count": 0, "sum": 0.0, "ids": [],
                               "transactions": [], "proposals": {}, "accounts": [], "date_from": t.booking_date.isoformat(), "date_to": t.booking_date.isoformat(),
                               "own_account": bool(t.counter_iban and own.get(t.counter_iban)), "_txs": [], "_sug": {}}      # own_account: the other side is an account of yours (another area)
            if cur != "EUR":
                g["currency"] = cur
        g["_sug"][t.id] = combine(hints.hints(t))
        acc = ledger.accounts[t.account_uuid].name if t.account_uuid in ledger.accounts else ""
        g["count"] += 1
        g["sum"] = round(g["sum"] + t.amount, 2)
        g["_abs"] = g.get("_abs", 0) + cents
        g["ids"].append(t.id)
        g["_txs"].append(t)
        if acc not in g["accounts"]:
            g["accounts"].append(acc)
        g["date_from"] = min(g["date_from"], t.booking_date.isoformat()); g["date_to"] = max(g["date_to"], t.booking_date.isoformat())
    out = sorted(groups.values(), key=lambda g: (-abs(g["sum"]), -g["count"]))
    if meaning is not None:
        _by_meaning(hints, meaning, out)
    levels: Counter = Counter()
    for g in out:
        sug = g.pop("_sug")
        g["abs"] = g.pop("_abs", 0) / 100                # (its share of open_sum: the amounts without their signs, in euros only)
        txs = sorted(g.pop("_txs"), key=lambda u: (u.booking_date, u.id), reverse=True)
        for t in txs[:300]:                              # the transactions of the group: choose some of them (e.g. a shop that sells many things)
            s = sug.get(t.id) or {}
            g["transactions"].append({"id": t.id, "date": t.booking_date.isoformat(), "amount": t.amount, "name": t.name[:80], "purpose": t.purpose[:400],
                                      "kind": t.booking_text[:60], "account": ledger.accounts[t.account_uuid].name if t.account_uuid in ledger.accounts else "",
                                      "proposal": s.get("category"), "level": s.get("level"), "chance": s.get("chance"), "why": s.get("why") or []})
        made = [s for s in sug.values() if s]
        kinds = {s["category"] for s in made}
        weakest = min(made, key=lambda s: (s["chance"], s["category"])) if made else None
        # the group's suggestion only where every transaction has the same one (e.g. rent and service charges differ); its level
        # and reasons those of its least sure transaction
        g["proposal"] = next(iter(kinds)) if len(kinds) == 1 and len(made) == g["count"] else None
        g["level"] = weakest["level"] if weakest and len(made) == g["count"] else "low"
        g["chance"] = weakest["chance"] if weakest else 0.0
        g["why"] = weakest["why"] if weakest and g["proposal"] else []
        g["proposals"] = {str(i): s["category"] for i, s in sug.items() if s}
        g["levels"] = {str(i): s["level"] for i, s in sug.items() if s}
        levels[g["level"]] += 1
    out.sort(key=lambda g: (-abs(g["sum"]), -g["count"]))
    shown = [g for g in out if g["level"] == level] if level in LEVELS else out
    return {"open": total, "groups": shown[:limit], "groups_shown": len(shown), "groups_total": len(out), "levels": {lv: levels.get(lv, 0) for lv in LEVELS},
            "assigned": done, "assigned_sum": done_c / 100, "open_sum": open_c / 100}


def _by_meaning(hints: Hints, meaning: Meaning, groups: List[dict]) -> None:
    """Where nothing is sure yet: the suggestion also by meaning -- the most alike other counterparties by the embeddings of
    their texts (the assistant's; none are made here). In the order shown, MEANING_MAX new transactions per call; what was
    compared stays with the hints (a state of the embeddings: meaning.sig); how many are left for the next call: _meaning_rest."""
    hints._meaning_rest = 1                              # (how many are left for the next call -- not known yet: not done)
    try:
        means = hints._means(meaning)
    except Exception as e:                               # (locked, a file not readable: the other hints stay)
        log.warning("Categories: no suggestions by meaning (%s)", type(e).__name__)
        return
    if not means:
        hints._meaning_rest = 0
        return
    rest = [t for g in groups for t in g["_txs"] if t.id not in hints._meant and (g["_sug"].get(t.id) or {}).get("level") != "high"]
    todo = rest[:MEANING_MAX]
    if todo:
        try:
            vecs = meaning.vectors(todo) or {}
        except Exception as e:
            log.warning("Categories: no suggestions by meaning (%s)", type(e).__name__)
            return
        for t in todo:
            v = vecs.get(t.id)
            area, sign = str(hints.area_of.get(t.account_uuid, "")), (-1 if t.amount < 0 else 1)
            hints._meant[t.id] = hints._meaning_hint(t, v, area, sign, _own(t), means) if v is not None else None
    hints._meaning_rest = len(rest) - len(todo)
    for g in groups:
        for t in g["_txs"]:
            m = hints._meant.get(t.id)
            if m and (g["_sug"].get(t.id) or {}).get("level") != "high":
                g["_sug"][t.id] = combine(hints.hints(t) + [m])


# ---------------------------------------------------------------------------
# Doubts: categories that make no sense to Kontor -- coarse outliers for you to look at (nothing is changed by itself)
# ---------------------------------------------------------------------------
#
# Leaving the transaction itself out, Kontor looks at what is comparable -- the counterparty's past (all of it, exactly this
# amount, a word of this purpose, the same side of the split by amount) and a word other counterparties had -- and asks how
# likely the category it has is there: (k + 0.5) / (n + 1) for k of n with it. The base is all of the counterparty's past
# (without any: the word of others); a smaller set counts only where it has the category (one other payment of the same amount
# says nothing against it). Doubted only where the best of these gives it less than DOUBT_LOW (under 10 %: none of 5 or more,
# one of 15, two of 25) and Kontor would suggest another one at least DOUBT_TOP likely -- where only a word of others is the base
# (a counterparty without a past), at least HIGH. A category Kontor gives some chance (30 % for B while it suggests A at 60 %) is never doubted, and neither is
# one the category's name or a counter-booking speaks for.

DOUBT_TOP = 0.6                  # Kontor's own suggestion, without this transaction, at least this likely ...
DOUBT_OK_MAX = 5000              # categories you said are fine ("Passt so"): the latest kept
DOUBT_LOW = 0.1                  # ... and the category it has less than this by everything comparable


def _support(k: int, n: int) -> float:
    """How likely a category is that k of n comparable transactions had (half a case for it: none of 1 is not nothing)."""
    return (k + 0.5) / (n + 1)


def doubt_of(h: Hints, t: Tx, cat: str) -> Optional[dict]:
    """Why t's category cat makes no sense to Kontor: {category: what Kontor would suggest for t without its category (as under
    Offen, without meaning), chance, level, why, support: how likely cat is by the best comparable cases} -- None where it makes
    sense or too little is known to say. Looked at closely only where the counterparty's past has cat rarely or hardly any past
    (everything else is never doubted: all of its past is the base)."""
    area, sign = str(h.area_of.get(t.account_uuid, "")), (-1 if t.amount < 0 else 1)
    rare = not h._keys(t)
    for p in h._pasts(t, area, sign):
        if p is None or "reverse" in p or p["n"] <= 1 or (p["prior"][cat] - 0.5) / p["n"] < DOUBT_LOW:
            rare = True
    if not rare:
        return None
    pasts = h._pasts(t, area, sign, without=True)
    hs = h.hints(t, pasts)
    s = combine(hs)
    if not s or s["category"] == cat or s["chance"] < DOUBT_TOP:
        return None
    if any(x[1] == cat and x[0] in ("catname", "known", "counter") for x in hs):
        return None                                      # the category's name (or what a word is known for), a counter-booking: it makes sense
    support, base = _doubt_support(h, t, cat, area, sign, pasts)
    if support >= DOUBT_LOW or (not base and s["chance"] < HIGH):
        return None                                      # (only a word others had: doubted only where Kontor is sure)
    return dict(s, support=round(support, 3))


def _doubt_support(h: Hints, t: Tx, cat: str, area: str, sign: int, pasts: List[Optional[dict]]) -> Tuple[float, bool]:
    """How likely cat is for t by what is comparable without t (pasts: its counterparty's without it): the base is all of the counterparty's past (only in the other
    direction: that) -- a smaller set of it (exactly this amount, a word of this purpose, a side of the split) counts only where
    it has cat; without a past of its own, the word other counterparties had that Kontor's suggestion rests on, and any other
    word others had where it has cat. (support, whether the counterparty's own past is the base)."""
    support, base = 0.0, False
    for p in pasts:
        if p is None:
            continue
        base = True
        if "reverse" in p:
            rp = p["reverse_prior"]
            support = max(support, _support(rp[cat], sum(rp.values())))
            continue
        support = max(support, _support(p["prior"][cat], p["n"]))
        if p["mixed"]:
            for _, _, sub, _ in h._subsets(t, p):
                if sub[cat]:
                    support = max(support, _support(sub[cat], sum(sub.values())))
    if base:
        return support, True                             # (its own past outweighs words others had: they do not speak for it)
    own = _own(t)
    best = h._words_best(t, area, sign, own)
    for w in _all_words(t):
        for a in (area, "*"):
            e = h.words.get((a, sign, w))
            if not e:
                continue
            rows, had = e
            n = len(had) - sum(1 for o in own if o in had)
            k = sum(len(ps) - sum(1 for o in own if o in ps) for _, c_, ps in rows if c_ == cat)
            if n >= 1 and (k or (best is not None and best[5] == (a, sign, w))):
                support = max(support, _support(k, n))
            break
    return support, False


def doubt_group(t: Tx) -> str:
    """Who a transaction under Auffällig is grouped by: its IBAN and its name together (else the start of its purpose) -- never
    the IBAN alone: a payment service books for many (a cinema and a restaurant through the same card terminal), and their
    names tell them apart."""
    iban = (t.counter_iban or "").replace(" ", "").upper()
    nm = norm_name(t.name)
    return iban + "|" + (nm or "purpose:" + purpose_key(t.purpose, 4))


def doubts(d: dict, ledger: Ledger, bereich_of: Dict[str, str], hints: Optional[Hints] = None, jahr: Optional[int] = None,
           bereich: Optional[str] = None, banks: Optional[set] = None, hidden: Optional[set] = None,
           period: Optional[Tuple[Optional[date], Optional[date]]] = None, limit: int = 300) -> Dict[str, Any]:
    """Transactions whose category makes no sense to Kontor (doubt_of), grouped only where all is alike (doubt_group): the
    same IBAN and name, category and Kontor's suggestion -- the surest doubts first -- under the same filters as what is open (bank accounts, areas you categorise, the period, year). One you
    said is fine (d["doubt_ok"]: id -> its category then) stays out while it keeps that category. Changes nothing."""
    if hints is None:
        hints = Hints(d, ledger, bereich_of)
    ok = d.get("doubt_ok") or {}
    skip = transfers(ledger, bereich_of)
    groups: Dict[Tuple[str, str], dict] = {}
    for t in ledger.txs:
        if not needs_category(t, banks):
            continue
        if (jahr and t.booking_date.year != jahr) or not in_period(t.booking_date, period):
            continue
        if (bereich and bereich_of.get(t.account_uuid) != bereich) or (hidden and str(bereich_of.get(t.account_uuid)) in hidden):
            continue
        cat, q = effective(d, t)
        if not cat or ok.get(str(t.id)) == cat or (t.id in skip and hints.is_transfer(cat)):
            continue                                     # (a transfer the cash flow paired: its category is right)
        why = doubt_of(hints, t, cat)
        if why is None:
            continue
        cur = hints.currency(t)
        key = (doubt_group(t) + ("" if cur == "EUR" else " " + cur), cat, why["category"])    # one suggestion per group: changed alike
        g = groups.get(key)
        if g is None:
            g = groups[key] = {"key": "|".join(key), "name": t.name[:80] or t.purpose[:80], "iban": (t.counter_iban or "")[:34], "category": cat,
                               "count": 0, "sum": 0.0, "ids": [], "transactions": [], "accounts": [], "_best": None}
            if cur != "EUR":
                g["currency"] = cur
        acc = ledger.accounts[t.account_uuid].name if t.account_uuid in ledger.accounts else ""
        g["count"] += 1
        g["sum"] = round(g["sum"] + t.amount, 2)
        g["ids"].append(t.id)
        if acc not in g["accounts"]:
            g["accounts"].append(acc)
        if len(g["transactions"]) < 300:
            g["transactions"].append({"id": t.id, "date": t.booking_date.isoformat(), "amount": t.amount, "name": t.name[:80], "purpose": t.purpose[:400],
                                      "kind": t.booking_text[:60], "account": acc, "source": q, "proposal": why["category"], "level": why["level"],
                                      "chance": why["chance"], "why": why["why"], "support": why["support"]})
        if g["_best"] is None or (why["chance"], -why["support"]) > (g["_best"]["chance"], -g["_best"]["support"]):
            g["_best"] = why
    out = []
    for g in groups.values():
        b = g.pop("_best")
        g.update(proposal=b["category"], level=b["level"], chance=b["chance"], why=b["why"], support=b["support"])
        g["transactions"].sort(key=lambda u: (u["date"], u["id"]), reverse=True)
        out.append(g)
    out.sort(key=lambda g: (-g["chance"], g["support"], -abs(g["sum"]), g["key"]))
    return {"groups": out[:limit], "groups_total": len(out), "count": sum(g["count"] for g in out)}


def stats(d: dict, ledger: Ledger, banks: Optional[set] = None, area_of: Optional[Dict[str, str]] = None,
          hidden: Optional[set] = None, period: Optional[Tuple[Optional[date], Optional[date]]] = None) -> Dict[str, Any]:
    """How many transactions have which kind of category (MoneyMoney, waiting, none) -- the areas you do not categorise
    (hidden) and what was booked outside the period you chose (period: from, to) left out."""
    c: Counter = Counter()
    years: Dict[int, Counter] = defaultdict(Counter)
    skip = transfers(ledger, area_of)
    for t in ledger.txs:
        if not needs_category(t, banks):
            continue
        if hidden and area_of is not None and str(area_of.get(t.account_uuid)) in hidden:
            continue
        if not in_period(t.booking_date, period):
            continue
        path, q = effective(d, t)
        if not path and t.id in skip:                  # a transfer between your accounts: no category needed
            continue
        k = q or "without"
        c[k] += 1
        years[t.booking_date.year][k] += 1
    return {"total": dict(c), "years": {str(y): dict(v) for y, v in sorted(years.items())}, "learned_at": d.get("learned_at")}


# ---------------------------------------------------------------------------
# Rules for MoneyMoney: proposed in its search syntax (Kontor cannot create rules there)
# ---------------------------------------------------------------------------

def _fold(s: str) -> str:
    """Text as MoneyMoney compares it: lower case, umlauts as ae/oe/ue, ß as ss, accents dropped, spaces collapsed."""
    s = (s or "").lower().replace("ä", "ae").replace("ö", "oe").replace("ü", "ue").replace("ß", "ss")
    if not s.isascii():                              # (most bank texts are: nothing to take apart)
        s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()
    return _WS.sub(" ", s).strip()


def _words(s: str) -> set:
    return {w for w in re.split(r"[^a-z0-9]+", _fold(s)) if len(w) >= 3 and not w.isdigit()}


def _name_phrase(names: List[str]) -> Tuple[str, bool]:
    """The words all names start with (without parts with digits); True if some name goes on after them."""
    toks = [[w for w in re.split(r"\s+", (n or "").replace('"', "").strip()) if w] for n in names]
    if not toks or not all(toks):
        return "", False
    common: List[str] = []
    for i, w in enumerate(toks[0]):
        if any(i >= len(t) or _fold(t[i]) != _fold(w) for t in toks) or any(ch.isdigit() for ch in w):
            break
        common.append(w)
    return " ".join(common), any(len(t) > len(common) for t in toks)


_TXT: Dict[int, tuple] = {}


def _txt(t: Tx) -> Tuple[str, set]:
    """(name, words of the purpose) of a transaction as MoneyMoney compares them (kept from one proposal to the next while its
    name and purpose stay the same: id -> (name, purpose, folded name, words))."""
    v = _TXT.get(t.id)
    if v is None or v[1] != t.purpose or v[0] != t.name:
        v = _TXT[t.id] = (t.name, t.purpose, _fold(t.name), {sys.intern(w) for w in _words(t.purpose)})     # purpose: only the purpose, as MoneyMoney's purpose:
    return v[2], v[3]


def _tokens(s: str) -> List[str]:
    return [w for w in re.split(r"[^a-z0-9]+", s) if w]


def _phrase_in(phrase: List[str], words: List[str], prefix: bool) -> bool:
    """MoneyMoney's phrase search: the words in this order as whole words; with * the last one may go on."""
    n = len(phrase)
    for i in range(len(words) - n + 1):
        if words[i:i + n - 1] == phrase[:-1] and (words[i + n - 1].startswith(phrase[-1]) if prefix else words[i + n - 1] == phrase[-1]):
            return True
    return False


def _matches(p: dict, t: Tx) -> bool:
    if p.get("iban") and (t.counter_iban or "").replace(" ", "").upper() != p["iban"]:
        return False
    name, words = _txt(t)
    if p.get("name"):
        if "_name" not in p:
            p["_name"] = _tokens(_fold(p["name"]))   # folded once per rule
        if not p["_name"] or not _phrase_in(p["_name"], _tokens(name), bool(p.get("more"))):
            return False
    if p.get("purpose") and not set(p["purpose"]) <= words:
        return False
    if p.get("sign") and (t.amount < 0) != (p["sign"] < 0):
        return False
    return True


def expression(p: dict) -> str:
    """The rule in MoneyMoney's syntax (Kategorie -> Einstellungen -> Regeln)."""
    parts = []
    if p.get("iban"):
        parts.append('remote_account:"%s"' % p["iban"])
    if p.get("name"):
        parts.append('name:"%s%s"' % (p["name"], "*" if p.get("more") else ""))
    for w in p.get("purpose") or []:
        parts.append('purpose:"%s"' % w)
    if p.get("sign"):
        parts.append("amount<0" if p["sign"] < 0 else "amount>0")
    return " AND ".join(parts)


def rule_proposals(d: dict, ledger: Ledger, written: Dict[str, Any], assignable: Optional[set] = None, limit: int = 60, least: int = 2) -> List[dict]:
    """Rules worth adding in MoneyMoney: for counterparties whose transactions you categorized in Kontor at least twice
    (written into MoneyMoney by Kontor, or still waiting) -- MoneyMoney's rules evidently did not catch them. The rule is the
    counterparty (IBAN, else the start of the name); where the same counterparty also has other categories, words of the
    purpose (or the direction of the payment) that only this category has. Proposed only if it catches nothing of another
    category. assignable: categories that exist in MoneyMoney (others are left out). p, mine: what it matches and your transactions,
    for a rule Kontor runs itself (category_rules.draft). least: how many of yours it takes (1: you said it yourself, App.rule_for)."""
    by_id = {t.id: t for t in ledger.txs if t.id > 0 and t.booked and not own_booking(t)}
    cats = {i: effective(d, t)[0] for i, t in by_id.items()}
    cat_of = lambda t: cats.get(t.id, "")
    done = set(d.get("rule_done") or [])
    chosen: Dict[Tuple[str, str], List[Tx]] = defaultdict(list)            # (counterparty, category) -> your transactions
    for tid, w in (written or {}).items():
        t = by_id.get(int(tid)) if str(tid).lstrip("-").isdigit() else None
        if w.get("r"):
            continue                                # a rule of yours entered it (category_rules): no assignment of yours
        if t is not None and mm_of(t) and mm_of(t) == norm_cat(w.get("new") or "") and not pending(d["assignment"].get(tid), t):
            chosen[(_party(t), mm_of(t))].append(t)
    for tid, z in d["assignment"].items():
        t = by_id.get(int(tid)) if str(tid).lstrip("-").isdigit() else None
        if t is not None and pending(z, t) and not z.get("undo") and not z.get("r") and target(z):        # (taking back is no choice of a category)
            chosen[(_party(t), z["k"])].append(t)
    by_party: Dict[str, List[Tx]] = defaultdict(list)
    by_iban: Dict[str, List[Tx]] = defaultdict(list)
    by_word: Dict[str, List[Tx]] = defaultdict(list)            # word of the name -> transactions (to find what a rule hits)
    for t in by_id.values():
        by_party[_party(t)].append(t)
        iban = (t.counter_iban or "").replace(" ", "").upper()
        if iban:
            by_iban[iban].append(t)
        for w in set(re.split(r"[^a-z0-9]+", _txt(t)[0])) - {""}:
            by_word[w].append(t)

    def pool(p: dict) -> List[Tx]:
        """The transactions a rule can hit at all (same IBAN, or the rarest whole word of its name; a last word with * as
        the start of a word)."""
        if p.get("iban"):
            return by_iban.get(p["iban"], [])
        words = _tokens(_fold(p.get("name") or ""))
        if not words:
            return list(by_id.values())
        whole = words[:-1] if p.get("more") else words
        if whole:
            return min((by_word.get(w, []) for w in whole), key=len)
        return list({t.id: t for w, ts in by_word.items() if w.startswith(words[-1]) for t in ts}.values())
    out: List[dict] = []
    for (party, cat), mine in chosen.items():
        if not party or len(mine) < least or (assignable is not None and cat not in assignable):
            continue
        p = _base_rule(mine)
        if p is None:
            continue
        others = [t for t in by_party.get(party, ()) if _matches(p, t) and cat_of(t) and cat_of(t) != cat]
        if others:                                  # the same counterparty has other categories: tell them apart
            common = set.intersection(*(_txt(t)[1] for t in mine))
            words = sorted((w for w in common if not any(w in _txt(o)[1] for o in others)), key=lambda w: (-len(w), w))[:2]
            if words:
                p["purpose"] = words
            elif all(t.amount < 0 for t in mine) and all(o.amount > 0 for o in others):
                p["sign"] = -1
            elif all(t.amount > 0 for t in mine) and all(o.amount < 0 for o in others):
                p["sign"] = 1
            else:
                continue                            # cannot be told apart safely
        hits, clash = [], False
        for t in pool(p):
            if _matches(p, t):
                if cat_of(t) and cat_of(t) != cat:
                    clash = True                    # would hit another category: no proposal
                    break
                hits.append(t)
        if clash or not hits:
            continue
        ausdruck = expression(p)
        key = cat + "|" + ausdruck
        latest = max(hits, key=lambda t: (t.booking_date, t.id))
        if key in done or any(o["key"] == key for o in out) or (mm_of(latest) == cat and str(latest.id) not in (written or {})):
            continue                                # dismissed, twice, or the newest one MoneyMoney categorized itself: rule exists
        out.append({"key": key, "category": cat, "phrase": ausdruck, "name": mine[0].name[:80],
                    "p": {k: v for k, v in p.items() if not k.startswith("_")}, "mine": sorted(t.id for t in mine),
                    "yours": len(mine), "hits": len(hits), "open": sum(1 for t in hits if not cat_of(t))})
    out.sort(key=lambda x: (-x["open"], -x["yours"], x["category"]))
    _keep_only(_TXT, ledger)
    return out[:limit]


def _party(t: Tx) -> str:
    iban = (t.counter_iban or "").replace(" ", "").upper()
    return iban if len(iban) >= 8 else norm_name(t.name)


def _base_rule(txs: List[Tx]) -> Optional[dict]:
    ibans = {(t.counter_iban or "").replace(" ", "").upper() for t in txs}
    if len(ibans) == 1 and len(next(iter(ibans))) >= 8:
        return {"iban": next(iter(ibans))}
    phrase, more = _name_phrase([t.name for t in txs])
    if len(_fold(phrase)) < 3:
        return None
    return {"name": phrase, "more": more}
