"""Balance sheet, cash flow and planning per area from MoneyMoney's data.

An area is a set of accounts (mostly a top-level group of accounts, but it can be put together freely). The balance sheet
does not depend on the grouping in MoneyMoney: every account has a position (role) -- cash, securities, term investments,
real estate, participations, tangibles, receivables, other, liabilities -- from the settings, the names of its groups or
its kind of account.

Balance history per account (history_source):
  transactions  from today's balance backwards over the bookings (opening balances play no part)
  balances      month-end balances: recorded by Kontor (from its first run on), entered by hand or taken from
                MoneyMoney's database (mm_history) -- for depots and everything without a history of bookings
Before the first known balance the first known value is carried back (with a note).

Cash flow:
  income / expenses   fixed positions, one outline for all areas (POSITIONS); MoneyMoney's categories count in them and
                      stand inside them as details
  investing           transfers into securities, deposits, real estate and tangibles, contributions to participations,
                      loans granted and paid back, interest and dividends received
  financing           per loan: taken up, repayment (= payment - interest) and interest; partners' contributions
  valuation           no payment: changes in value, corrections of balances, bookings by hand
  unclear             transfers without a recognisable other side, accounts without a position
A row carries nw=True when it changes the net worth.

Planning (apply_plan): plan values per row by rules on three levels, events (once or recurring), the loan plan, property
calculations (series per month), every account and position carried forward, key figures.
"""
from __future__ import annotations

import copy
import hashlib
import json
import re
from bisect import bisect_left, bisect_right, insort
from collections import Counter, defaultdict
from dataclasses import replace
from datetime import date, timedelta
from functools import lru_cache
from itertools import combinations
from typing import Any, Callable, Dict, Iterable, List, Optional, Set, Tuple, Union

import categorize
from categorize import party_key, suggest as suggest_category
from model import Account, Ledger, Tx, add_months, month_end, month_key, months_between, norm_cat, legacy_cat
from model import MARK, kontor_made, marks_in, own_booking, own_marks
from model import cents as to_cent, part as exact_part      # (named apart: apply_plan has a loop variable `part`)
from i18n import lang, tr, trn
from mm_bridge import as_read

ROLES = ["cash", "securities", "term_investments", "real_estate", "participations", "tangibles", "receivables", "other", "liabilities",
         "contingent", "ignore"]
ROLE_KEYS = {"cash": "pos_bankguthaben", "securities": "pos_wertpapiere", "term_investments": "pos_gebundene_anlagen", "real_estate": "immobilien",
             "participations": "beteiligungen", "tangibles": "sachwerte", "receivables": "pos_forderungen", "other": "sonstiges",
             "liabilities": "pos_verbindlichkeiten", "contingent": "role_eventual",
             "ignore": "nicht_bilanzieren"}       # Schluessel in web/i18n.js


MONTH_KEY = re.compile(r"(?:19|20|21)[0-9][0-9]-(?:0[1-9]|1[0-2])")      # a month as it is kept: YYYY-MM, 01 to 12 (never a month 13 or 00)


def month_text(key: str) -> str:
    """A month key YYYY-MM as the user reads it in a note: MM/YYYY (as the other notes write months)."""
    return "%s/%s" % (key[5:7], key[:4]) if re.fullmatch(r"\d{4}-\d{2}", key or "") else str(key)


def month_short(key: str) -> str:
    """A month key YYYY-MM as the pages head their columns: "Nov 26", "Nov ’26" (names and form from the catalogue, in the language set)."""
    if not MONTH_KEY.fullmatch(key or ""):
        return str(key)
    names = tr("monate_kurz").split()
    return tr("monat_jahr", names[int(key[5:7]) - 1], key[2:4]) if len(names) == 12 else month_text(key)


def role_label(role: str) -> str:
    """Name einer Bilanzposition in der eingestellten Sprache."""
    return tr(ROLE_KEYS[role]) if role in ROLE_KEYS else role


OFF_BALANCE = {"contingent", "ignore"}      # nicht im Nettovermoegen
ASSET_ROLES = {"securities", "term_investments", "real_estate", "participations", "tangibles"}
ILLIQUID_DEFAULT = ["term_investments", "participations", "real_estate", "tangibles", "receivables", "other"]
# Hinweise aus Konto- und Gruppennamen (Reihenfolge = Vorrang; Wortgrenzen, damit z. B. "Haushalt" nicht als Haus gilt).
# "+/-": Darlehen, Kredite, Kautionen -> Guthaben = Forderung, negativer Saldo = Verbindlichkeit
# "kapital": Kapital-/Gesellschafterkonten und Gesellschafterdarlehen -> Guthaben = Beteiligung (Risikokapital: traegt Verluste mit,
# fliesst erst beim Ausscheiden zurueck), negativer Saldo = Verbindlichkeit (in der Gesellschaft: Schuld an den Gesellschafter)
NAME_HINTS = [
    (r"off.?balance|nicht bilanz", "ignore"),
    (r"aval|b(ü|ue)rgschaft|garantie", "contingent"),
    # Kapital-/Gesellschafterkonten wie Gesellschafterdarlehen: in der Gesellschaft Schuld an den Gesellschafter, privat Forderung;
    # das Nettovermoegen der Gesellschaft ist dann der Rest, der nach Anteil verteilt wird (stimmt auch bei ungleichen Einlagen)
    (r"eigenkapital|kapitalkont|gesellschafterkont|gesellschafterdarlehen", "capital_amount"),
    (r"kaution", "+/-"),
    (r"\bp2p|peer.to.peer", "term_investments"),      # P2P loans are an investment, not a loan to manage (before "kredit")
    (r"darlehen|kredit(?!karte)|hypothek|finanzierung|\bschulden", "+/-"),
    (r"bauspar|lebensversicherung|rentenversicherung|\bversicherung|riester|r(ü|ue)rup|fondspolice", "term_investments"),
    (r"immobil|wohnung|\bhaus\b|eigenheim|grundst(ü|ue)ck|\bobjekt", "real_estate"),
    (r"beteilig|\bgesellschafteranteil|\banteil an\b", "participations"),
    (r"forderung|verliehen", "receivables"),
    (r"verbindlich", "liabilities"),
    (r"fahrzeug|\bauto\b|\bpkw\b|\bmotorrad|\buhren?\b|sachwert|schmuck|\bkunst|\bgold\b", "tangibles"),
    (r"depot|wertpapier|\betf|aktien|\bfonds|krypto|bitcoin", "securities"),
    (r"festgeld|sparbrief|\banlage", "term_investments"),
    (r"liquid|\bcash|\bgiro|tagesgeld|\bkasse\b|bargeld", "cash"),
]
_NAME_HINTS_RE = [(re.compile(rx, re.I), role) for rx, role in NAME_HINTS]
STRONG_TYPES = {"portfolio": "securities", "depot": "securities", "girokonto": "cash", "kreditkarte": "cash", "bargeld": "cash", "cash": "cash",
                "darlehenskonto": "+/-", "loan": "+/-", "bauspar": "term_investments"}
WEAK_TYPES = {"tagesgeld": "cash", "sparkonto": "cash", "festgeld": "term_investments"}
NO_NEGATIVE_TYPES = ("sparkonto", "tagesgeld", "festgeld", "bauspar")
TX_MARK = MARK + "tx-"              # a loan repayment mirrored from a payment: the mark names the payment
# (a loan's early repayment charge is interest for the time it no longer runs -- in its account it is no repayment and no change
# in value; the tax overview leaves it out of the interest: TAX_NOT_INTEREST)
COST_WORDS = ["zins", "interest", "gebühr", "gebuehr", "entgelt", "provision", "bereitstellung", "vorfälligkeit", "vorfaelligkeit", "#kontor-zins"]
SECTIONS = ["income", "expenses", "investing", "financing", "valuation", "unclear"]
CASH_SECTIONS = ["income", "expenses", "investing", "financing", "unclear"]


# ---------------------------------------------------------------------------
# Positionen (Rollen)
# ---------------------------------------------------------------------------

def _hint_role(name: str) -> Optional[str]:
    for rx, role in _NAME_HINTS_RE:
        if rx.search(name or ""):
            return role
    return None


def _signed(role: Optional[str], acc: Account, in_company: Optional[bool] = False) -> Optional[str]:
    """"+/-": Guthaben -> Forderung, Schuld -> Verbindlichkeit; "kapital" (a capital account): in a company its debt to the
    partner (only a credit balance there is a participation); outside the companies it is your participation -- whatever its
    balance or its type in MoneyMoney (often "Darlehenskonto"), also before its first booking. in_company None: no company
    set up yet, so nobody knows -- then a debt is a debt."""
    if role == "capital_amount":
        if in_company or (in_company is None and acc.balance < -0.005):
            return "participations" if acc.balance > 0.005 else "liabilities"
        return "participations"
    if role != "+/-":
        return role
    return "receivables" if acc.balance > 0.005 else "liabilities"


def owed_as(acc: Account, role: str, partners: Optional[Set[str]]) -> str:
    """How a company's books have an account that shows a debt of it, where its position alone does not say: "partner" (an account of a partner it owes
    -- one with a claim is a participation or a receivable, like any other), "owed" (a credit card, a deposit received, "Verbindlichkeit ..." where
    the name says nothing of a bank or a loan), "" (a loan, or no debt). partners: the accounts of partners (shareholder_ids); None: no company."""
    if partners is None or role not in ("cash", "liabilities"):
        return ""
    if role == "cash":
        return "owed" if "kreditkarte" in (acc.type or "").lower() or re.search(r"kreditkarte|credit ?card", acc.name or "", re.I) else ""
    if acc.uuid in partners:
        return "partner"
    loan = re.search(r"darlehen|kredit|(bank|sparkasse|hypothek|finanzier|anleihe)", acc.name or "", re.I)
    return "owed" if re.search(r"kaution", acc.name or "", re.I) and not (loan and not loan.group(1)) or re.search(r"verbindlich", acc.name or "", re.I) and not loan else ""


def account_roles(ledger: Ledger, config: dict) -> Dict[str, str]:
    """uuid -> Position fuer ALLE Konten. Vorrang: eigene Zuordnung > Depot > Kontoname > eindeutiger Kontotyp
    (Giro, Kreditkarte, Darlehen) > Name der naechsten Gruppe > allgemeiner Kontotyp (Spar-, Tagesgeld, Festgeld) > Sonstiges."""
    cfg_roles: Dict[str, str] = {}
    for ref, role in (config.get("balance", {}).get("roles") or {}).items():
        if ref.startswith("_"):
            continue
        try:
            cfg_roles[ledger.resolve(ref).uuid] = role
        except KeyError:
            pass
    for ref, z in (config.get("balance", {}).get("accounts_mapping") or {}).items():
        if isinstance(z, dict) and z.get("position") in ROLES:
            try:
                cfg_roles[ledger.resolve(ref).uuid] = z["position"]
            except KeyError:
                pass
    roles: Dict[str, str] = {}
    company: set = set()                # accounts in areas of the kind "Gesellschaft"
    for b in config.get("areas") or []:
        if isinstance(b, dict) and b.get("kind") == "company":
            for ref in b.get("accounts") or []:
                try:
                    a = ledger.resolve(ref)
                except KeyError:
                    continue
                company.update(x.uuid for x in (ledger.descendants(a.uuid) if a.group else [a]))

    def walk(acc: Account, group_hint: Optional[str]):
        if acc.group:
            here = cfg_roles.get(acc.uuid) or _hint_role(acc.name) or group_hint
        else:
            t = (acc.type or "").lower()
            role = cfg_roles.get(acc.uuid)
            if not role and acc.portfolio:
                role = "securities"
            inside = (acc.uuid in company) if company else None
            if not role:
                role = _signed(_hint_role(acc.name), acc, inside)
            if not role:
                role = _signed(next((r for k, r in STRONG_TYPES.items() if k in t), None), acc, inside)
            if not role and group_hint:
                role = _signed(group_hint, acc, inside)
            if not role:
                role = next((r for k, r in WEAK_TYPES.items() if k in t), None)
            roles[acc.uuid] = role or "other"
            here = group_hint
        for c in acc.children:
            walk(ledger.accounts[c], here)

    for root in ledger.roots():
        walk(root, None)
    return roles


# ---------------------------------------------------------------------------
# Saldoverlauf
# ---------------------------------------------------------------------------

def verlauf_quelle(acc: Account, verlauf_cfg: Dict[str, str]) -> str:
    v = verlauf_cfg.get(acc.uuid)
    if v in ("transactions", "balances"):
        return v
    return "balances" if acc.portfolio else "transactions"


def _valuation_account(acc: Account, src: str) -> bool:
    """Depot mit Verlauf aus Kontostaenden: Wertaenderung ist Bewertung, keine Zahlungsfluesse."""
    return src == "balances" and acc.portfolio


def holding_key(name: str, isin: str) -> str:
    """Identity of a security across MoneyMoney's export and its database: the ISIN, otherwise the name."""
    return (isin or "").strip().upper() or "n:" + " ".join((name or "").lower().split())


def depot_holdings(acc: Account, werte: Dict[str, Optional[float]], mkeys: List[str], today: date, state: dict,
                   live: Optional[list], config: Optional[dict] = None) -> List[dict]:
    """The securities of a portfolio, month by month: past months from MoneyMoney's history (or Kontor's own monthly record),
    the current month from MoneyMoney's export. A remainder row takes what the securities do not explain (e.g. cash that
    MoneyMoney does not list as a position), so that the rows always add up to the portfolio value. No estimates: a month
    without any known security stays empty."""
    cur = month_key(today)
    rows: Dict[str, dict] = {}

    def row(name: str, isin: str, fallback: str = "") -> dict:
        key = holding_key(name, isin) if (name or isin) else fallback or holding_key(name, isin)    # unnamed: kept apart
        r = rows.setdefault(key, {"id": acc.uuid + "|" + key, "name": name, "isin": isin, "amounts": {}})
        if name and not r["name"]:
            r["name"] = name
        return r
    for n, w in enumerate((state.get("history_mm_sec") or {}).get(acc.uuid) or []):
        r = row(str(w.get("name") or ""), str(w.get("isin") or ""), "mm:%d" % n)
        for mk, v in (w.get("amounts") or {}).items():
            if mk < cur and v is not None:
                r["amounts"][mk] = round(r["amounts"].get(mk, 0.0) + float(v), 2)
    names = state.get("sec_names") or {}
    covered = {mk for r in rows.values() for mk in r["amounts"]}
    for mk, per in (state.get("snapshots_sec") or {}).items():
        if mk >= cur or mk in covered or acc.uuid not in per:
            continue
        for key, v in per[acc.uuid].items():
            r = rows.setdefault(key, {"id": acc.uuid + "|" + key, "name": names.get(key, ""), "isin": key if not key.startswith("n:") else "", "amounts": {}})
            r["amounts"][mk] = float(v)
    for p in live or []:
        try:
            r = row(str(p.get("name") or ""), str(p.get("isin") or ""))
            r["amounts"][cur] = round(r["amounts"].get(cur, 0.0) + float(p.get("marketValue") or p.get("amount") or 0), 2)
        except (TypeError, ValueError, AttributeError):
            continue
    # a series in MoneyMoney's history without name and ISIN cannot be matched to the export by itself; when the portfolio holds
    # a single security in the history and a single one now (with no history of its own), they are the same – one row
    if len(rows) == 2:
        (k1, r1), (k2, r2) = rows.items()
        old, new = ((k1, r1), (k2, r2)) if k1.startswith("mm:") else ((k2, r2), (k1, r1))
        if old[0].startswith("mm:") and not new[0].startswith("mm:") and set(new[1]["amounts"]) <= {cur}:
            new[1]["amounts"].update(old[1]["amounts"])         # history only before the current month: nothing overlaps
            del rows[old[0]]
    found, own = (state.get("sec_search") or {}).get("names") or {}, (state.get("sec_search") or {}).get("own") or {}
    for key, r in rows.items():
        # MoneyMoney's own name (history or export) stays as "orig" and is always shown on hover, together with the ISIN; the name
        # shown: one changed in the setup (list of names), else MoneyMoney's, else the one looked up by the ISIN, else the ISIN
        isin = (r.get("isin") or "").upper()
        r["orig"] = r["name"] or names.get(key, "")
        look = str(found.get(isin) or "") if not r["orig"] else ""
        mine = str(own.get(isin) or "") if isin else ""
        r["name"], r["source"] = mine or r["orig"] or look, "own_name" if mine else "lookup" if look else ""
    out = [r for r in rows.values() if any(abs(v) >= 0.005 for v in r["amounts"].values())]
    if not out:
        return []
    for i, r in enumerate(out, 1):
        r["name"] = r["name"] or r.get("isin") or tr("s_wertpapier_n") % i       # without a name: the ISIN
        r["amounts"] = {mk: r["amounts"].get(mk) for mk in mkeys}
    rest = {}
    for mk in mkeys:
        known = [r["amounts"][mk] for r in out if r["amounts"][mk] is not None]
        rest[mk] = round((werte.get(mk) or 0.0) - sum(known), 2) if known and werte.get(mk) is not None else None
    if any(v is not None and abs(v) >= 0.5 for v in rest.values()):
        out.append({"id": acc.uuid + "|rest", "name": tr("s_wp_rest"), "isin": "", "rest": True, "amounts": rest})
    out.sort(key=lambda r: (bool(r.get("rest")), -abs(next((r["amounts"][mk] for mk in reversed(mkeys) if r["amounts"].get(mk) is not None), 0.0))))
    return out


def depot_before(first_known: str, mm_raw: Optional[Dict[str, Any]], mm_start: Optional[float]) -> Optional[float]:
    """A depot's value before its first known balance (month key first_known): the one before MoneyMoney's first record (from its
    database, mostly 0), if the known balances start with that record -- else None: unknown, never estimated."""
    mm_keys = [k for k, v in (mm_raw or {}).items() if v is not None]
    return mm_start if mm_start is not None and mm_keys and first_known >= min(mm_keys) else None


def account_balance_series(ledger: Ledger, acc: Account, months: List[Tuple[int, int]], src: str, snapshots: Dict[str, Dict[str, float]],
                           manual_raw: Dict[str, Any], today: date, config: Optional[dict] = None, mm_raw: Optional[Dict[str, Any]] = None,
                           mm_start: Optional[float] = None):
    """Monatsend-Salden eines Kontos. Liefert (werte, hinweis, anker).

    umsaetze: heutiger Saldo minus alle spaeteren Buchungen (eigene Monatswerte zaehlen nicht).
    stand:    bekannte Kontostaende (eigene/importierte Werte, aus MoneyMoney uebernommene, bei Depots auch die von Kontor
              aufgezeichneten, dazu der heutige Saldo) sind massgeblich. Konten mit Buchungen: von jedem bekannten Stand aus
              rueckwaerts mit den Buchungen weitergerechnet. Depots: letzter bekannter Stand; vor dem ersten bekannten Stand der
              Stand vor MoneyMoneys erster Aufzeichnung (mm_start, meist 0), sonst (gekennzeichnet) der erste bekannte Wert --
              keine Schaetzung."""
    cur_key = month_key(today)
    mkeys = ["%04d-%02d" % ym for ym in months]
    past = [(y, m) for (y, m) in months if "%04d-%02d" % (y, m) < cur_key]
    h: Dict[str, Optional[float]] = {}
    hinweis = None
    # (a balance kept under a key that is no month -- "2019-13" -- is no balance of any month: left out, never calculated with)
    manual = {k: float(v) for k, v in (manual_raw or {}).items() if v is not None and isinstance(k, str) and MONTH_KEY.fullmatch(k)}
    # Aus MoneyMoney uebernommene Monatsstaende: zaehlen wie eigene Werte, eigene Eintraege gehen aber vor
    for k, v in (mm_raw or {}).items():
        if v is not None and k < month_key(today) and k not in manual:
            manual[k] = float(v)
    if src != "balances":
        ends = ledger.month_end_balances(acc.uuid, past)
        # Alle Umsaetze bekannt (kein Zeitfenster): vor dem ersten Umsatz gab es das Konto nicht -- kein Stand (wie in MoneyMoney),
        # statt den Startsaldo endlos zurueckzuschreiben
        full = int(((config or {}).get("balance") or {}).get("months_back", 0) or 0) <= 0
        first = min((t.booking_date for t in ledger.transactions(acc.uuid)), default=None) if full else None
        opened = month_key(first) if first else None
        # Opened before its first booking with nothing on it: from MoneyMoney's first balance (or one of yours) on it stands at 0
        # -- only if the account started at 0 and every known balance before the first booking says 0 (no estimate; an opening
        # balance of its own keeps its row "Anfangssaldo" in the month of the first booking)
        if opened:
            before = {k: v for k, v in manual.items() if k < opened}
            if before and abs(round(acc.balance - sum(t.amount for t in ledger.transactions(acc.uuid)), 2)) < 0.005 \
                    and all(abs(v) < 0.005 for v in before.values()):
                opened = min(before)
        for k in mkeys:
            h[k] = acc.balance if k >= cur_key else (None if opened and k < opened else ends.get(k))      # (a group without accounts: unknown)
        t = (acc.type or "").lower()
        if any(x in t for x in NO_NEGATIVE_TYPES):
            neg = [k for k in mkeys if (h[k] or 0) < -1.0]
            if neg:
                hinweis = (tr("s_s_die_rueckrechnung_aus_den")
                           % (acc.name, month_text(neg[0]), month_text(neg[-1])))
        return h, hinweis, [cur_key]
    if not acc.portfolio:
        # Anker: eigene Werte + heutiger Saldo; dazwischen mit den Buchungen gerechnet (Saldo = Anker - Buchungen danach)
        anchors = {k: v for k, v in manual.items() if k < cur_key}
        anchors[cur_key] = acc.balance
        ends = ledger.month_end_balances(acc.uuid, sorted(set(past) | {(int(k[:4]), int(k[5:7])) for k in anchors if k < cur_key}))
        ends[cur_key] = acc.balance
        akeys = sorted(anchors)
        for k in mkeys:
            if k >= cur_key:
                h[k] = acc.balance
                continue
            a = next(x for x in akeys if x >= k)          # fruehester bekannter Stand ab diesem Monat
            h[k] = round(ends[k] + (anchors[a] - ends[a]), 2)
        return h, None, akeys
    known = dict(manual)
    for k, v in snapshots.items():
        if acc.uuid in v and k not in known:
            known[k] = v[acc.uuid]
    known[cur_key] = acc.balance
    first_known = min(known)
    before = depot_before(first_known, mm_raw, mm_start)          # Stand vor der Aufzeichnung
    # Keine Schaetzung: vor dem ersten bekannten Stand steht (gekennzeichnet) dieser erste Wert
    for k in mkeys:
        if k == cur_key:
            h[k] = acc.balance
        elif k in known:
            h[k] = known[k]
        elif k < first_known:
            h[k] = known[first_known] if before is None else before
        else:
            prev = max((kk for kk in known if kk < k), default=first_known)
            h[k] = known[prev]
    if before is None and mkeys and mkeys[0] < first_known and abs(known[first_known]) > 0.005:
        hinweis = (tr("s_s_kontostaende_vor_s_sind") % (acc.name, month_short(first_known)))
    return h, hinweis, sorted(known)


def balance_history(ledger: Ledger, leaves: List[Account], months: List[Tuple[int, int]], snapshots: Dict[str, Dict[str, float]],
                    historie: Dict[str, Dict[str, float]], verlauf_cfg: Dict[str, str], today: date, config: Optional[dict] = None,
                    historie_mm: Optional[Dict[str, Dict[str, float]]] = None, historie_mm_anfang: Optional[Dict[str, float]] = None,
                    kept: Optional[Dict[str, List[str]]] = None):
    """uuid -> {JJJJ-MM: Saldo am Monatsende}. Liefert zusaetzlich Hinweise, die Quelle je Konto und je Depot den Monat,
    vor dem kein Stand bekannt ist (dort steht -- gekennzeichnet -- der erste bekannte Wert).
    kept: filled with the months no balance of a depot is known for (another month's stands there), whatever it holds today."""
    warnings: List[str] = []
    hist: Dict[str, Dict[str, Optional[float]]] = {}
    quelle: Dict[str, str] = {}
    fortgeschrieben: Dict[str, str] = {}
    first_mk = "%04d-%02d" % months[0] if months else None
    for acc in leaves:
        src = verlauf_quelle(acc, verlauf_cfg)
        quelle[acc.uuid] = src
        h, hinweis, anker = account_balance_series(ledger, acc, months, src, snapshots, historie.get(acc.uuid) or {}, today, config,
                                                       (historie_mm or {}).get(acc.uuid), (historie_mm_anfang or {}).get(acc.uuid))
        hist[acc.uuid] = h
        if hinweis:
            warnings.append(hinweis)
        if src == "balances" and acc.portfolio and anker and first_mk and first_mk < anker[0] and (abs(acc.balance) > 0.005 or abs(h.get(first_mk) or 0) > 0.005) \
                and (historie_mm_anfang or {}).get(acc.uuid) is None:
            fortgeschrieben[acc.uuid] = anker[0]       # vor diesem Monat kein Stand bekannt: erster Wert rueckwaerts uebernommen
        if kept is not None and src == "balances" and acc.portfolio and anker:
            opened = depot_before(anker[0], (historie_mm or {}).get(acc.uuid), (historie_mm_anfang or {}).get(acc.uuid)) is not None          # (what stood there before MoneyMoney's first record is known)
            unknown = [mk for mk in h if mk < anker[-1] and mk not in anker and (mk > anker[0] or not opened)]
            if unknown:
                kept[acc.uuid] = unknown
    return hist, warnings, quelle, fortgeschrieben


def merged_accounts(area: dict, groups: List[dict]) -> List[dict]:
    """Accounts you combined (Konten & Regeln -> Konten: balance.merged; groups as core.merged_groups gives them) as one row of
    the balance sheet -- for the display only: every figure stays reckoned per account, nothing is left out or counted twice.
    Of each combination the accounts of this area that stand in one position (in two positions: each part its own row; an
    account alone: none), in the order of the balance sheet (the parts of one in two positions too). Per month the sum of what is known (unknown where none of them is
    known); "plan": the same of the projection (apply_plan has run). The id: "m:<id>", with ":<position>" where it is split."""
    bal = area.get("balance") or {}
    rows = [r for r in bal.get("rows") or [] if not r.get("group") and not r.get("transit")]
    at = {r["id"]: i for i, r in enumerate(rows)}
    proj = {r["id"]: r.get("amounts") or {} for r in ((bal.get("projection") or {}).get("rows") or []) if not r.get("group")}

    def total(series: List[Dict[str, Any]]) -> Dict[str, Optional[float]]:
        out: Dict[str, Optional[float]] = {}
        for mk in sorted({k for s in series for k in s}):
            known = [s[mk] for s in series if s.get(mk) is not None]
            out[mk] = round(sum(known), 2) if known else None
        return out
    out, taken = [], set()
    for g in groups:
        by_role: Dict[str, List[str]] = {}
        for u in g.get("members") or []:
            if u in at and u not in taken:
                by_role.setdefault(rows[at[u]]["role"], []).append(u)
        for role, us in sorted(by_role.items(), key=lambda x: min(at[u] for u in x[1])):
            if len(us) < 2:
                continue
            us.sort(key=lambda u: at[u])
            taken.update(us)
            out.append({"id": "m:" + str(g.get("id")) + (":" + role if len(by_role) > 1 else ""), "name": str(g.get("name") or ""), "role": role,
                        "members": us, "amounts": total([rows[at[u]].get("amounts") or {} for u in us]),
                        "plan": total([proj[u] for u in us if u in proj])})
    return out


# the cash flow's rows that are an account's own (cashflow: named after it -- paid in, repaid, interest, taken up, its change in
# value, opening balance, correction): their kind and the text key of their label. Accounts of one combination have them alike,
# their names aside.
MERGE_KINDS = {"account": (None,), "depot": (None, "cf_wert_unbekannt"), "payback": ("cf_name",), "interest": ("cf_name",),
               "drawdown": ("cf_name",), "repayment": ("cf_name",), "opening": ("cf_anfangssaldo",), "correction": ("cf_korrektur",)}


def merged_cashflow(area: dict) -> List[dict]:
    """Accounts you combined (balance.merged, merged_accounts: of one area and one position) in the cash flow and planning as one
    -- for the display only, like the balance sheet: every row keeps its figures, plan, rules and bookings (inside the one).
    Of one combination the rows that are an account's own (MERGE_KINDS) of one kind and label: in investing and financing one
    row in their group, in the changes in value (a group per account) one group of the combination ("group": None). A row of
    one account alone: one member (named as the combination). In the order of the rows:
    [{"id": "<combination>|<kind>|<label key>[|<group>]", "combo", "section", "group", "kind", "lbl", "members": [row]}]"""
    combos = {u: m["id"] for m in (area.get("balance") or {}).get("merged") or [] for u in m.get("members") or []}
    out: List[dict] = []
    if not combos:
        return out
    at: Dict[tuple, dict] = {}
    for sek in (area.get("cashflow") or {}).get("sections") or []:
        val = sek.get("name") == "valuation"
        for z in sek.get("rows") or []:
            c, lk = combos.get(z.get("account") or ""), (z.get("lbl") or [None])[0]
            if c is None or lk not in MERGE_KINDS.get(z.get("kind"), ()):
                continue
            grp = None if val else z.get("group")
            key = (sek["name"], c, z["kind"], lk, grp)
            if key not in at:
                at[key] = {"id": "|".join([c, z["kind"], lk or ""] + ([] if val else [str(grp)])), "combo": c, "section": sek["name"],
                           "group": grp, "kind": z["kind"], "lbl": lk, "members": []}
                out.append(at[key])
            at[key]["members"].append(z["row"])
    return out


def account_months(ledger: Ledger, acc: Account, today: date, extra_keys=()) -> List[Tuple[int, int]]:
    """The months of an account's history view: from its first booking or the first known value on, at least 12. A key that
    is no month (YYYY-MM, 01 to 12) never counts: from a month 13 the count went on without end."""
    first = min((t.booking_date for t in ledger.transactions(acc.uuid)), default=today)
    fk = min((k for k in extra_keys if isinstance(k, str) and MONTH_KEY.fullmatch(k)), default=None)
    start = date(first.year, first.month, 1)
    if fk and fk < month_key(start):
        start = date(int(fk[:4]), int(fk[5:7]), 1)
    return months_between(min(start, date(*add_months(today, -11), 1)), today)


def _seen_month(seen: Optional[Dict[str, str]], uuid: str) -> Optional[int]:
    """The month Kontor first saw an account (year * 12 + month), None: unknown or long known."""
    v = (seen or {}).get(uuid) or ""
    try:
        return int(v[:4]) * 12 + int(v[5:7])
    except ValueError:
        return None


def inactive_accounts(ledger: Ledger, leaves: List[Account], hist: Dict[str, Dict[str, Optional[float]]], mkeys: List[str],
                      config: dict, today: date, seen: Optional[Dict[str, str]] = None) -> Tuple[Set[str], Set[str]]:
    """(ausgeblendet, inaktiv nach Aktivitaet). Inaktiv = ohne Bestand und ohne Umsatz in den letzten N Monaten (Altdaten).
    Ausgeblendet = je Konto "ausblenden", oder "nach Aktivitaet" und inaktiv; "immer anzeigen" nie. Ausgeblendete Konten
    bleiben in allen Summen enthalten. seen: uuid -> day Kontor first saw the account -- one new in MoneyMoney is shown at once,
    before its first transaction."""
    bcfg = config.get("balance", {}) or {}
    n = int(bcfg.get("inactive_months", 12) or 0)
    force_hide: Set[str] = set()
    force_show: Set[str] = set()
    for ref in bcfg.get("hidden_accounts") or []:
        try:
            force_hide.add(ledger.resolve(ref).uuid)
        except KeyError:
            pass
    for ref in bcfg.get("always_show") or []:
        try:
            force_show.add(ledger.resolve(ref).uuid)
        except KeyError:
            pass
    y, m = add_months(today, -n)
    cutoff = date(y, m, 1)
    recent = mkeys[-n:] if n else []
    auto: Set[str] = set()
    if n:
        for acc in leaves:
            h = hist.get(acc.uuid, {})
            first = _seen_month(seen, acc.uuid)
            if all(abs(h.get(k) or 0.0) < 0.005 for k in recent) and abs(acc.balance) < 0.005 \
                    and not any(t.booking_date >= cutoff for t in ledger.transactions(acc.uuid)) \
                    and not (first is not None and first >= cutoff.year * 12 + cutoff.month):
                auto.add(acc.uuid)
    hidden = {u for u in auto if u not in force_show} | {a.uuid for a in leaves if a.uuid in force_hide}
    return hidden, auto


def activity_limits(ledger: Ledger, leaves: List[Account], hist: Dict[str, Dict[str, Optional[float]]], mkeys: List[str],
                    today: date, seen: Optional[Dict[str, str]] = None) -> Dict[str, int]:
    """uuid -> groesstes N, bei dem das Konto unter "nach Aktivitaet" noch ausgeblendet waere (wie inactive_accounts):
    ausgeblendet genau dann, wenn 0 < N <= Grenze. 0 = nie (Saldo), 9999 = immer (nie Bestand oder Umsatz)."""
    now = today.year * 12 + today.month
    out: Dict[str, int] = {}
    for acc in leaves:
        if abs(acc.balance) >= 0.005:
            out[acc.uuid] = 0
            continue
        h = hist.get(acc.uuid, {})
        last_h = next((k for k in reversed(mkeys) if abs(h.get(k) or 0.0) >= 0.005), None)
        since_h = now - (int(last_h[:4]) * 12 + int(last_h[5:7])) if last_h else 9999
        last_t = max((t.booking_date for t in ledger.transactions(acc.uuid)), default=None)
        since_t = now - (last_t.year * 12 + last_t.month) if last_t else 10000
        first = _seen_month(seen, acc.uuid)
        since_seen = now - first if first is not None else 10000
        out[acc.uuid] = max(0, min(since_h, since_t - 1, since_seen - 1, 9999))
    return out


# ---------------------------------------------------------------------------
# Kapitalfluss
# ---------------------------------------------------------------------------

def _cents(x: float) -> int:
    """An amount in whole cents (amounts are compared and looked up by them)."""
    return int(round(x * 100))


_LENDER = re.compile(r"(?<!pacht)(?<!miet)(?<!erbbau)zins(?!frei)|interest|bereitstell|vorfaellig|darlehen|kredit(?!karte|or)|finanzier|kontof|kontoauszug|kontogeb"
                     r"|sparkasse(?!n)|(?<![a-z])aval|(?<!park)(?<!sitz)(?<!daten)(?<!power)(?<!eck)(?<!garten)bank(?![a-z])")


def _lender_takes(t: Tx) -> bool:
    """A booking on a loan that charges something (_is_cost): interest or a fee of the loan itself -- not a fee the lender paid
    for you ("Müllgebühren", "Maklerprovision"), which only its category tells."""
    return bool(_LENDER.search(fold_text(t.text + " " + t.category_path)))


def _is_cost(t: Tx, cost_words: List[str]) -> bool:
    low = t.text.lower()
    return any(w in low for w in cost_words)


def row_names(leaves: List[Account]) -> Dict[str, str]:
    """The name an account's rows carry in the cash flow (and with it the key of your planning): its own name. Where several
    accounts of the area share a name, each has its path instead (its groups in MoneyMoney before the name); where the path
    is the same too, the path with the start of its id. What tells an account apart is its own alone and never depends on
    the others: not a running number (another account of that name coming in renumbered them, and rules and values of your
    planning went to the wrong account), not the end of its number where no other ends so (a third one ending alike changed
    the name of the first, and its rules and values were no account's any more). One account, one name: under a shared
    name the rows of two loans ran into one, the first account stood for both, and the plan repaid only that one."""
    by_name: Dict[str, List[Account]] = defaultdict(list)
    for a in leaves:
        by_name[a.name].append(a)
    out: Dict[str, str] = {}
    for name, accs in by_name.items():
        if len(accs) == 1:
            out[accs[0].uuid] = name
            continue
        by_path: Dict[str, List[Account]] = defaultdict(list)
        for a in accs:
            by_path[a.path or name].append(a)
        for path, same in by_path.items():
            if len(same) == 1:
                out[same[0].uuid] = path
                continue
            for a in same:
                out[a.uuid] = "%s (%s)" % (path, a.uuid[:8])
    own = {a.uuid: a.name for a in leaves}
    taken = defaultdict(list)                            # (a name made up above that another account has too: with its whole id)
    for u, n in out.items():
        taken[n].append(u)
    for n, us in taken.items():
        for u in us if len(us) > 1 else ():
            if own[u] != n:
                out[u] = "%s [%s]" % (n, u)
    return out


class Rows:
    """Sammelt Zeilen: (Sektion, Zeile) -> Monatswerte + Metadaten."""

    def __init__(self):
        self.vals: Dict[Tuple[str, str], Dict[str, float]] = defaultdict(lambda: defaultdict(float))
        self.meta: Dict[Tuple[str, str], Dict[str, Any]] = {}
        self.det: Dict[Tuple[str, str], Dict[str, Dict[str, float]]] = defaultdict(lambda: defaultdict(lambda: defaultdict(float)))
        self.ids: Dict[Tuple[str, str], Dict[str, List[int]]] = defaultdict(lambda: defaultdict(list))   # each row: its bookings
        self.cur: Optional[int] = None                     # the booking being placed (rows added meanwhile hold it)
        self.aside: Dict[int, str] = {}                    # bookings beside the bank that count by their category: "cat", or a loan's "interest"
        self.settled: Set[int] = set()                     # paying back what somebody paid for you: a transfer, whatever its category (paid_back)

    def copy(self) -> "Rows":
        """Its own rows (what follows classify adds to them) -- of plain values, so without copy.deepcopy's bookkeeping."""
        out = Rows()
        # (what classify noted beside the rows)
        out.__dict__.update({k: copy.deepcopy(v) for k, v in self.__dict__.items() if k not in ("vals", "meta", "det", "ids", "cur")})
        for key, m in self.vals.items():
            out.vals[key].update(m)
        out.meta = {key: {k: list(v) if type(v) is list else v for k, v in m.items()} for key, m in self.meta.items()}
        for key, d in self.det.items():
            to = out.det[key]
            for name, m in d.items():
                to[name].update(m)
        for key, m in self.ids.items():
            to_ids = out.ids[key]
            for mk, lst in m.items():
                to_ids[mk] = list(lst)
        out.cur = self.cur
        return out

    def add(self, section: str, group: Optional[str] = None, row: str = "", mk: str = "", amount: float = 0.0, *,
            account: Optional[str] = None, kind: str = "category", nw: bool = True, lbl: Optional[tuple] = None,
            glbl: Optional[tuple] = None, ord: Optional[float] = None, property_name: Optional[str] = None, detail: Optional[str] = None,
            tx: Optional[int] = None):
        """row/group are the keys of your planning (names of categories, accounts and fixed rows); lbl/glbl: (text key, value)
        shown in your language; ord: place in the fixed outline (positions); property_name: the property the row belongs to;
        detail: the category inside the row."""
        key = (section, row)
        self.vals[key][mk] += amount
        tid = tx if tx is not None else self.cur
        if tid is not None and tid > 0 and tid not in self.ids[key][mk][-3:]:      # which bookings a row holds (to look at them; kept on the Mac)
            self.ids[key][mk].append(tid)
        if detail is not None:
            self.det[key][detail][mk] += amount
        if key not in self.meta:
            self.meta[key] = {"group": group, "account": account, "kind": kind, "nw": nw}
            for k, v in (("lbl", lbl), ("glbl", glbl)):
                if v:
                    self.meta[key][k] = list(v)
            if ord is not None:
                self.meta[key]["ord"] = ord
            if property_name:
                self.meta[key]["property_name"] = property_name


def transit_series(ledger: Ledger, leaves: List[Account], roles: Dict[str, str], months: List[Tuple[int, int]], quelle: Dict[str, str],
                   today: date, known: Optional[List[Tuple[date, date, float, str, str]]] = None) -> Tuple[Dict[str, float], List[dict]]:
    """Geld unterwegs am Monatsende: Umbuchung zwischen zwei Konten des Bereichs, deren Buchungen in verschiedene Monate fallen
    (am 31. abgebucht, am 1. gutgeschrieben). Abgebucht, aber noch nicht gutgeschrieben -> +Betrag; umgekehrt -> -Betrag.
    Nur eindeutige Paare: Gegen-IBAN zeigt auf das andere Konto, gleicher Betrag mit umgekehrtem Vorzeichen, hoechstens 5 Tage Abstand.
    known: die Paare der Kapitalfluss-Zuordnung (pair_transfers) -- dann dieselben, damit Bilanz und Kapitalfluss zusammenpassen.
    Liefert (Betrag je Monatsende, erkannte Umbuchungen ueber ein Monatsende)."""
    mkeys = ["%04d-%02d" % ym for ym in months]
    out = {mk: 0.0 for mk in mkeys}
    if not months:
        return out, []
    if known is not None:
        return _transit_from(ledger, months, mkeys, list(known), today)
    area = {a.uuid for a in leaves if roles.get(a.uuid) not in OFF_BALANCE and not _valuation_account(a, quelle.get(a.uuid, ""))}
    own = ledger.own_ibans()
    first = date(months[0][0], months[0][1], 1) - timedelta(days=6)
    last = month_end(months[-1][0], months[-1][1])
    by_amt: Dict[int, List[Tx]] = defaultdict(list)
    for t in ledger.txs:
        if t.booked and t.account_uuid in area and first <= t.booking_date <= last:
            by_amt[_cents(t.amount)].append(t)
    used: Set[int] = set()
    pairs: List[Tuple[date, date, float, str, str]] = []
    for c, outs in by_amt.items():
        if c >= 0 or -c not in by_amt:
            continue
        for t in sorted(outs, key=lambda x: (x.booking_date, x.id)):
            best = None
            for o in by_amt[-c]:
                if o.id in used or o.account_uuid == t.account_uuid:
                    continue
                if own.get(t.counter_iban) != o.account_uuid and own.get(o.counter_iban) != t.account_uuid:
                    continue
                gap = abs((o.booking_date - t.booking_date).days)
                if gap <= 5 and (best is None or gap < best[0]):
                    best = (gap, o)
            if best is None:
                continue
            o = best[1]
            used.update({t.id, o.id})
            if month_key(t.booking_date) != month_key(o.booking_date):
                pairs.append((t.booking_date, o.booking_date, -t.amount, t.account_uuid, o.account_uuid))
    return _transit_from(ledger, months, mkeys, pairs, today)


def _transit_from(ledger: Ledger, months: List[Tuple[int, int]], mkeys: List[str], pairs: List[Tuple[date, date, float, str, str]],
                  today: date) -> Tuple[Dict[str, float], List[dict]]:
    out = {mk: 0.0 for mk in mkeys}
    for (y, m), mk in zip(months, mkeys):
        if mk >= month_key(today):
            continue                                     # the running month stands at today's balances, which hold every booking: nothing on its way
        cut = month_end(y, m)
        val = sum(p[2] for p in pairs if p[0] <= cut < p[1]) - sum(p[2] for p in pairs if p[1] <= cut < p[0])
        out[mk] = round(val, 2)
    name = lambda u: ledger.accounts[u].name if u in ledger.accounts else u
    details = [{"out_date": p[0].isoformat(), "in_date": p[1].isoformat(), "amount": round(p[2], 2), "from_account": name(p[3]), "to_account": name(p[4])}
               for p in sorted(pairs, key=lambda p: min(p[0], p[1]))]
    return out, details


def company_areas(ledger: Ledger, config: dict) -> List[Tuple[dict, dict]]:
    """The companies set up under Booking rules -- with a participation, or with an account mirror into an account of the
    company. (Their entry in companies, their area) -- the area as everywhere else (bereiche_for: with the accounts you moved
    under Setup)."""
    from core import bereiche_for                  # imported late (core imports report)
    import rules
    areas = bereiche_for(ledger, config)
    by_id = {str(b["id"]): b for b in areas}
    free: Set[str] = set()
    for m in rules.mirrors(config):
        for f in ("a", "b"):
            try:
                free.add(ledger.resolve(m[f]).uuid)
            except KeyError:
                pass
    entries = [g for g in config.get("companies") or [] if isinstance(g, dict)]
    out = []
    done: Set[str] = set()
    for g in entries:
        b = by_id.get(str(g.get("area")))
        if b is None:                              # named by its group or an account in it
            try:
                a = ledger.resolve(str(g.get("area")))
            except KeyError:
                continue
            members = {x.uuid for x in (ledger.descendants(a.uuid) if a.group else [a])}
            b = next((x for x in areas if members & {y.uuid for y in x["leaves"]}), None)
        if b is not None and (g.get("participation") or free & {a.uuid for a in b["leaves"]}):
            out.append((g, b))
            done.add(str(b["id"]))
    for b in areas:                                # a mirror into a company that has no entry of its own
        if b.get("kind") == "company" and str(b["id"]) not in done and free & {a.uuid for a in b["leaves"]}:
            out.append(({"area": b["id"]}, b))
    return out


def company_accounts(ledger: Ledger, config: dict) -> Dict[str, str]:
    """Accounts of the companies set up under Booking rules (with a participation or an account mirror) -> company name."""
    return {a.uuid: b["name"] for g, b in company_areas(ledger, config) for a in b["leaves"]}


VALUE_MARKS = (MARK + "wert-",)     # value adjustments of Kontor (participation): never a transfer
ASSET_LIKE = ASSET_ROLES | {"other"}               # positions that change only by bookings, valuations and transfers
# Investing and financing by kind, as in a cash flow statement (group, its text key, place): the accounts and loans are the
# rows within. The row names (keys of your planning) stay as they were.
INVEST_GROUPS = {"real_estate": ("Immobilien", "cf_g_immobilien", 610), "tangibles": ("Sachwerte", "cf_g_sachwerte", 620),
                 "securities": ("Wertpapiere & Geldanlagen", "cf_g_anlagen", 630), "term_investments": ("Wertpapiere & Geldanlagen", "cf_g_anlagen", 630),
                 "other": ("Sonstige Anlagen", "cf_g_sonstige", 635), "participations": ("Beteiligungen", "cf_g_beteiligungen", 640),
                 "areas": ("Andere Bereiche", "cf_g_bereiche", 645), "receivables": ("Gewährte Darlehen", "cf_g_forderungen", 650),
                 "foreign": ("Fremdwährung", "cf_fremdwaehrung_g", 660), "saving_group": ("Sparen & Anlegen", "pos_saving", 628),
                 "capital_income": ("Kapitalerträge", "pos_capital_income", 670)}       # interest and dividends received (DRS 21)
FIN_GROUPS = {"drawdown": ("Darlehensaufnahme", "cf_g_aufnahme", 710), "repayment": ("Tilgung", "cf_g_tilgung", 720),
              "interest": ("Zinsen", "cf_g_zinsen", 730), "partners": ("Einlagen/Entnahmen Gesellschafter", "cf_einlagen_gesellschafter", 740)}


def _saving_grp(kind: str, company: bool) -> dict:
    """The group of saving by a category: by the kind of its target account, else "Sparen & Anlegen" (a company's name for it:
    fixed assets and investments)."""
    g = _grp(INVEST_GROUPS, kind if kind in INVEST_GROUPS else "saving_group")
    if company and g["glbl"] == ("pos_saving",):
        g["glbl"] = ("pos_saving_g",)
    return g


def _grp(table: Dict[str, tuple], kind: str) -> dict:
    """The keyword arguments of Rows.add for a row in the group of its kind (investing or financing)."""
    g, key, o = table[kind]
    return {"glbl": (key,), "ord": o, "group": g}
PAIR_DAYS_IBAN = 5                                      # counter IBAN known: counterpart at most this many days apart
PAIR_DAYS_IBAN_BOTH = 14                                # ... and both bookings name each other's account
PAIR_DAYS = 3                                           # by amount only (transfer category, offline account)
PAIR_DAYS_CAT = 7                                       # ... both bookings with a transfer category (PayPal books on the day, the bank days later)
COUNTER_DAYS = 7                                        # a contribution and its counter-booking in a capital account (a mirrored booking
                                                        # keeps the sender's day; the money arrives a business day later -- over Easter: 5-6 days)


def _value_adjustment(t: Tx) -> bool:
    return any(m.startswith(VALUE_MARKS) for m in own_marks(t))        # (Kontor's mark counts in its own bookings only: model.kontor_made)


def foreign_currency(acc: Account) -> bool:
    """An account kept in another currency than the euro (Kontor does not convert)."""
    return (acc.currency or "EUR").upper() != "EUR"


def area_names(ledger: Ledger, config: dict) -> Dict[str, str]:
    """Account -> name of its area (all areas, also accounts outside the net worth)."""
    from core import bereiche_for                  # imported late (core imports report)
    return {a.uuid: b["name"] for b in bereiche_for(ledger, config) for a in b["leaves"]}


def company_stakes(ledger: Ledger, config: dict) -> Dict[str, str]:
    """Company name -> its participation account (Booking rules), named as in company_accounts."""
    out: Dict[str, str] = {}
    for g, b in company_areas(ledger, config):
        if g.get("participation"):
            try:
                out[b["name"]] = ledger.resolve(g["participation"]).uuid
            except KeyError:
                pass
    return out


PAIR_EXACT = 60                                         # bookings in one group of possible pairs up to which the best choice is searched
PAIR_WORTH = PAIR_DAYS_CAT + 1                          # what a pair is worth, in days: two pairs only beat one if they lie this much
                                                        # closer together in all
PAIR_BOTH = 2                                           # ... days more when both bookings say "transfer" (on two accounts)


def best_pairs(cands: list) -> List[Tuple[Tx, Tx]]:
    """Which of the possible pairs (gap in days, smaller id, larger id, booking, booking[, both with a transfer category]) to
    take: each pair is worth PAIR_WORTH days less its gap (PAIR_BOTH days more when both bookings on two accounts say
    "transfer": two such are more likely each other's other side than one of them and a booking by hand), and the choice worth
    most in all wins (of two worth the same, the one with more pairs) --
    not simply the closest first: two payments of one amount a few days apart and two bookings against them each find their
    own, rather than the second payment taking the first one's only counterpart and leaving two alone; but a pair on one day is
    not split up for two pairs days apart (that would invent money in transit for what went elsewhere). Per group of bookings
    that could pair with each other; a pair always joins money out and money in. A group larger than PAIR_EXACT, or one with a
    booking of 0.00, the closest first, as before."""
    edge: Dict[Tuple[int, int], tuple] = {}
    for c in cands:
        if (c[1], c[2]) not in edge or c[0] < edge[(c[1], c[2])][0]:
            edge[(c[1], c[2])] = c
    tx: Dict[int, Tx] = {}
    up: Dict[int, int] = {}                      # groups: each booking to the first of its group (union-find)

    def top(n: int) -> int:
        while up[n] != n:
            up[n] = up[up[n]]
            n = up[n]
        return n
    for (a, b), c in edge.items():
        tx[a], tx[b] = (c[3], c[4]) if c[3].id == a else (c[4], c[3])
        up.setdefault(a, a); up.setdefault(b, b)
        ra, rb = top(a), top(b)
        if ra != rb:
            up[max(ra, rb)] = min(ra, rb)
    groups: Dict[int, List[tuple]] = defaultdict(list)
    for k, c in edge.items():
        groups[top(k[0])].append(c)
    out: List[Tuple[Tx, Tx]] = []
    for g in sorted(groups):
        es = sorted(groups[g], key=lambda c: c[:3])
        members = {i for c in es for i in (c[1], c[2])}
        if len(members) > PAIR_EXACT or any(_cents(tx[n].amount) == 0 for n in members):
            taken: Set[int] = set()
            for c in es:
                if c[1] not in taken and c[2] not in taken:
                    taken.update((c[1], c[2])); out.append((c[3], c[4]))
            continue
        out.extend(_best_worth(es, tx))
    return out


def _best_worth(es: list, tx: Dict[int, Tx], price: Optional[Callable[[tuple], int]] = None) -> List[Tuple[Tx, Tx]]:
    """The pairs worth most in all (each joins a booking of money out and one of money in): one pair more at a time along the
    path that adds the most worth -- from an unpaired "out" to an unpaired "in", possibly moving pairs already made to another
    partner on the way -- as long as it adds any (successive shortest paths on cost = gap - worth; ties by the bookings' ids,
    so always the same). price: another cost of a pair (below 0: worth taking)."""
    cost: Dict[Tuple[int, int], int] = {}
    for c in es:
        g, r = (c[1], c[2]) if tx[c[1]].amount < 0 else (c[2], c[1])
        # in half days, each pair half a day more: of two choices worth the same, the one with more pairs (fewer left unclear)
        cost[(g, r)] = price(c) if price else 2 * (c[0] - PAIR_WORTH - (PAIR_BOTH if len(c) > 5 and c[5] and tx[g].account_uuid != tx[r].account_uuid else 0)) - 1
    give = sorted({g for g, _ in cost})
    ins = sorted({r for _, r in cost})
    take: Dict[int, List[Tuple[int, int]]] = {g: sorted((d, r) for (gg, r), d in cost.items() if gg == g) for g in give}
    with_: Dict[int, int] = {}                   # money in -> the money out it is paired with
    done: Set[int] = set()                       # money out that is paired
    far = 1 << 62                                # (above any path: a price may weigh much -- rules._transfer_pairs)
    while True:
        dist: Dict[Tuple[str, int], int] = {("g", g): 0 for g in give if g not in done}
        prev: Dict[Tuple[str, int], Optional[Tuple[str, int]]] = {k: None for k in dist}
        for _ in range(len(give) + len(ins) + 1):
            changed = False
            for g in give:                       # a new pair: + its cost
                kg = ("g", g)
                if kg in dist:
                    for d, r in take[g]:
                        if with_.get(r) != g and dist[kg] + d < dist.get(("r", r), far):
                            dist[("r", r)], prev[("r", r)], changed = dist[kg] + d, kg, True
            for r, g in sorted(with_.items()):   # an old pair undone: - its cost
                kr = ("r", r)
                if kr in dist and dist[kr] - cost[(g, r)] < dist.get(("g", g), far):
                    dist[("g", g)], prev[("g", g)], changed = dist[kr] - cost[(g, r)], kr, True
            if not changed:
                break
        ends = sorted((dist[("r", r)], r) for r in ins if r not in with_ and ("r", r) in dist)
        if not ends or ends[0][0] >= 0:          # nothing left that adds worth
            return [(tx[g], tx[r]) for r, g in sorted(with_.items())]
        k: Optional[Tuple[str, int]] = ("r", ends[0][1])
        while k is not None:                     # along the path: each "in" now with the "out" before it
            p = prev[k]
            if p is None:
                break
            with_[k[1]] = p[1]
            done.add(p[1])
            k = prev[p]


def pair_transfers(ledger: Ledger, txs: List[Tx], root: Set[str], roles: Dict[str, str], is_transfer: Callable[[str], bool],
                   cost_words: List[str], kf: dict, pairable: Callable[[Tx], bool] = lambda t: True, keep: Set[int] = frozenset(),
                   sides: Iterable[Tuple[Tx, Tx]] = (), apart: Callable[[Tx, Tx], bool] = lambda t, o: False):
    """Transfers within an area, booking by booking: the counterpart of a transfer is the booking on the other side.
    Found by Kontor's mark (#kontor-tx-<payment>: the repayment of a loan names the payment), by the counter IBAN (a booking of
    that account with the same amount, opposite sign, at most 5 days apart) or -- for a transfer category or an offline account
    -- by amount alone (at most 3 days; a week when both have a transfer category). Two transfers on one account that undo each
    other within a month are each other's counterpart (together nothing). Returns (mate: booking -> counterpart in the area, partner: booking -> account on the
    other side, also outside the area or without a counterpart, category: booking -> marked as transfer by its category).
    keep: bookings of offline accounts left for a payment into another area (not paired by amount here). sides: pairs known before (paid_back).
    apart: two bookings known to be no pair, however alike their amounts."""
    own_ibans = ledger.own_ibans()
    same_iban: Dict[str, List[str]] = defaultdict(list)          # an IBAN on several of your accounts (a card moved to a new bank)
    for a in ledger.accounts.values():
        if a.iban:
            same_iban[a.iban.replace(" ", "").upper()].append(a.uuid)
    idx = ledger.__dict__.get("_tx_index")
    if idx is None or idx[0] != len(ledger.txs):
        tags: Dict[str, List[Tx]] = defaultdict(list)
        for o in ledger.txs:
            if o.booked and "-tx-" in o.purpose:
                for tag in own_marks(o):
                    if tag.startswith(TX_MARK):
                        tags[tag].append(o)
        idx = ledger._tx_index = (len(ledger.txs), {t.id: t for t in ledger.txs if t.booked}, tags)
    by_id, by_tag = idx[1], idx[2]
    mate: Dict[int, Tx] = {}
    partner: Dict[int, str] = {}
    by_cat: Dict[int, bool] = {}

    def join(a: Tx, b: Tx) -> None:
        mate[a.id], mate[b.id] = b, a
        partner[a.id], partner[b.id] = b.account_uuid, a.account_uuid

    # 0. paying somebody back what he paid for you: both sides known (paid_back)
    for a, b in sides:
        if a.id not in mate and b.id not in mate:
            join(a, b)
        else:                                            # (one sum against several: each of them with it)
            for x, y in ((a, b), (b, a)):
                if x.id not in mate:
                    mate[x.id], partner[x.id] = y, y.account_uuid

    # 1. Kontor's mark: the booking names its payment -- in the purpose of a booking Kontor made, or in a comment (yours and
    # Kontor's alone). Never in the purpose of a payment: its sender wrote that ("Miete #kontor-tx-2" made rent a transfer
    # to the account of booking 2 -- a loan taken up, with the same amount there)
    for t in txs:
        by_cat[t.id] = bool(t.category_path) and is_transfer(t.category_path)
        if "-tx-" not in t.purpose and "-tx-" not in t.comment:
            continue
        for tag in marks_in((t.purpose if kontor_made(t) else "") + " " + t.comment):
            if not tag.startswith(TX_MARK):
                continue
            num = tag[len(TX_MARK):]
            src = by_id.get(int(num)) if num.isdigit() else None
            cands = [src] if src is not None else [o for o in by_tag.get(tag, ()) if o.id != t.id]
            for o in cands:
                if o is None or o.account_uuid == t.account_uuid:
                    continue
                # (only with the payment's own amount: a mirrored booking whose amount was changed in MoneyMoney is no longer
                # its other side -- it stands in a row of its own, the payment counts by itself; paired, the payment counted
                # whole as repayment and the difference stayed a rest in the check)
                if o.account_uuid in root and t.id not in mate and o.id not in mate and _cents(o.amount) == -_cents(t.amount):
                    join(t, o)
                elif t.id not in partner:
                    partner[t.id] = o.account_uuid
                break
    # 2. counter IBAN: the other account's booking with the same amount
    near: Dict[str, Dict[int, List[Tx]]] = {}

    def bookings_of(u: str) -> Dict[int, List[Tx]]:
        if u not in near:
            m: Dict[int, List[Tx]] = defaultdict(list)
            for o in ledger.transactions(u):
                m[_cents(o.amount)].append(o)
            near[u] = m
        return near[u]
    # first close by, then -- for bookings that name each other -- up to two weeks apart (a missing booking does not shift the
    # pairs of a recurring transfer)
    for wide in (False, True):
        for t in sorted(txs, key=lambda x: (x.booking_date, x.id)):
            if t.id in mate or (wide and t.id not in partner):
                continue
            p = own_ibans.get(t.counter_iban) if t.counter_iban else None
            if p is None or p == t.account_uuid:
                continue
            # the same IBAN on several accounts (a card moved to a new bank): the counterpart is looked for in those of this area too
            accs = ([p] if p in root else []) + [u for u in same_iban.get(t.counter_iban, ()) if u not in (p, t.account_uuid) and u in root]
            if not accs:
                partner.setdefault(t.id, p)
                continue
            best = None
            for o in (x for u in accs for x in bookings_of(u).get(-_cents(t.amount), ())):
                if o.id in mate:
                    continue
                gap = abs((o.booking_date - t.booking_date).days)
                back = own_ibans.get(o.counter_iban) == t.account_uuid
                if gap > (PAIR_DAYS_IBAN_BOTH if wide and back else PAIR_DAYS_IBAN):
                    continue
                rank = (not back, gap, o.id)
                if best is None or rank < best[0]:
                    best = (rank, o)
            if best is not None:
                join(t, best[1])
            elif p not in root:
                partner.setdefault(t.id, p)              # as before: an account of another area
            else:
                partner[t.id] = p                       # the other account, but its booking is missing
    # a transfer by its category whose IBAN names an account without the counterpart: it may still pair by amount below (the
    # IBAN can be outdated -- a card moved to another bank collects from the old account's IBAN); if not, it stays as it was
    held = {t.id: partner.pop(t.id) for t in txs if by_cat[t.id] and t.id not in mate and t.id in partner and partner[t.id] in root}
    # 3. by amount: transfer category or a booking of an offline account (no counterpart known yet)
    if kf.get("transfer_pairing", True):
        manual_ok = kf.get("pairing_manual_accounts", True)
        loose = lambda t: t.id not in mate and t.id not in partner          # the other side is not known yet
        open_tx = [t for t in txs if by_cat[t.id] and loose(t) and t.id not in keep]
        offline = [t for t in txs if manual_ok and loose(t) and t.id not in keep and roles.get(t.account_uuid) != "cash"
                   and (roles.get(t.account_uuid) in ("liabilities", "receivables") or roles.get(t.account_uuid) in ASSET_LIKE)
                   and ledger.accounts[t.account_uuid].offline and not _is_cost(t, cost_words) and not _value_adjustment(t)]
        liquid = [t for t in txs if roles.get(t.account_uuid) == "cash" and loose(t) and (by_cat[t.id] or pairable(t))]
        pools: Dict[str, Dict[int, List[Tx]]] = {"open": defaultdict(list), "offline": defaultdict(list), "liquid": defaultdict(list)}
        for name, lst in (("open", open_tx), ("offline", offline), ("liquid", liquid)):
            for o in lst:
                pools[name][_cents(o.amount)].append(o)
        kinds: Dict[int, Set[str]] = defaultdict(set)
        for name, lst in (("open", open_tx), ("offline", offline), ("liquid", liquid)):
            for o in lst:
                kinds[o.id].add(name)
        # every possible pair (best_pairs chooses among them): by amount on two accounts -- within a week when both carry a
        # transfer category (PayPal books on the day, the bank days later), else 3 days -- and two transfers on one account that
        # undo each other within the month (a top-up booked back: together nothing)
        cands = []
        for t in {o.id: o for o in open_tx + offline + liquid}.values():
            k = kinds[t.id]
            search = (["open"] if "open" in k else []) + (["liquid"] if "offline" in k else []) + (["offline"] if "liquid" in k else [])
            for name in search:
                for o in pools[name].get(-_cents(t.amount), ()):
                    if o.id == t.id:
                        continue
                    gap = abs((o.booking_date - t.booking_date).days)
                    both = name == "open" and "open" in k
                    if t.id in held or o.id in held:             # its IBAN named another account: only another transfer on another account
                        ok = both and o.account_uuid != t.account_uuid and gap <= PAIR_DAYS_CAT
                    elif o.account_uuid == t.account_uuid:
                        ok = (both and month_key(o.booking_date) == month_key(t.booking_date)
                              and not (t.counter_iban and o.counter_iban and t.counter_iban != o.counter_iban))      # booked back: the same counterparty
                    else:
                        ok = gap <= (PAIR_DAYS_CAT if both else PAIR_DAYS)
                    if ok and not apart(t, o):
                        cands.append((gap, min(t.id, o.id), max(t.id, o.id), t, o, both))
        for t, o in best_pairs(cands):
            if t.id in mate or o.id in mate:
                continue
            if o.account_uuid == t.account_uuid:
                mate[t.id], mate[o.id] = o, t                    # no partner account: nothing moved anywhere
            else:
                join(t, o)
        # booked back on one account days later (a top-up undone within the month): only among what is left, the closest first
        # -- never instead of a pair between two accounts
        for c in sorted((c for c in cands if c[3].account_uuid == c[4].account_uuid), key=lambda c: c[:3]):
            t, o = c[3], c[4]
            if t.id not in mate and o.id not in mate:
                mate[t.id], mate[o.id] = o, t
    for i, p in held.items():
        if i not in mate:
            partner[i] = p
    return mate, partner, by_cat


def asset_loans(ledger: Ledger, config: dict) -> Dict[str, Set[str]]:
    """The loans you named for what they pay: the account that holds a property's or an investment's worth -> its loans."""
    out: Dict[str, Set[str]] = defaultdict(set)
    for x in list(config.get("real_estate") or []) + list(config.get("investments") or []):
        if not isinstance(x, dict):
            continue
        found: List[Set[str]] = []
        named = x.get("loan_accounts")
        for refs in ([x.get("property_account")] + list(x.get("accounts") or []), (list(named.values()) if isinstance(named, dict) else []) + list(x.get("loans") or [])):
            ids = set()
            for ref in refs:
                try:
                    ids.add(ledger.resolve(str(ref)).uuid if ref else "")
                except KeyError:
                    pass
            found.append(ids - {""})
        for u in found[0]:
            out[u] |= found[1]
    return dict(out)


SETTLED = "Umbuchung (Erstattung)"                      # a payment back of what somebody paid for you: read as a transfer (paid_back)


LATE_DAYS = 31                                          # what he paid, booked after he got it back: at most so much later
RECENT_DAYS = 62                # ... what somebody paid for you is mostly paid back within two months
OWED_DAYS = 400                                         # paid back to another area of yours, without a booking on his account: at most so long after


def _runs(lst: List, value: Callable[[Any], int], want: int, fits: Callable[[List], bool] = lambda run: True) -> List:
    """Entries one after the other that come to an amount (all of one sign) and fit; [] where none do."""
    i = n = 0
    for j, x in enumerate(lst):
        n += abs(value(x))
        while n > abs(want):
            n -= abs(value(lst[i]))
            i += 1
        if n == abs(want):
            if fits(lst[i:j + 1]):
                return lst[i:j + 1]
            n -= abs(value(lst[i]))
            i += 1
    return []


class _Open:
    """What was paid for you on one account and is not paid back yet: [category, cents still open, the booking], by day. One side
    each: money out (a cost he paid) and money in (what he collected)."""

    def __init__(self) -> None:
        self.all: Dict[bool, List[List]] = {True: [], False: []}
        self.of: Dict[Tuple[str, bool], List[List]] = defaultdict(list)
        self.exact: Dict[Tuple[str, int], List[List]] = defaultdict(list)       # (category or "": any, amount), by day
        self.total: Dict[Tuple[str, bool], int] = defaultdict(int)

    def add(self, cat: str, cents: int, o: Tx) -> List:
        x = [cat, cents, o]
        self.all[cents < 0].append(x)
        self.of[(cat, cents < 0)].append(x)
        self._size(x)
        for c in (cat, ""):
            self.total[(c, cents < 0)] += abs(cents)
        return x

    def _size(self, x: List) -> None:
        for c in (x[0], ""):
            insort(self.exact[(c, x[1])], x, key=lambda x: (x[2].booking_date, x[2].id))

    def close(self, x: List, cents: int) -> int:
        """Takes what was paid back off an open amount; what is left of the payment."""
        n = min(abs(x[1]), abs(cents)) * (1 if cents > 0 else -1)
        for c in (x[0], ""):
            self.total[(c, x[1] < 0)] -= abs(n)
        x[1] += n
        if x[1]:
            self._size(x)
        return cents - n

    def open_again(self, x: List, took: int) -> None:
        """What a payment back had taken off it is open again."""
        out = took > 0
        for c in (x[0], ""):
            self.total[(c, out)] += abs(took)
        if not x[1]:                                     # (it may have been taken out of the lists)
            at = (x[2].booking_date, x[2].id)
            for lst in (self.all[out], self.of[(x[0], out)]):
                i = bisect_left(lst, at, key=lambda x: (x[2].booking_date, x[2].id))
                if i == len(lst) or lst[i] is not x:
                    lst.insert(i, x)
        x[1] -= took
        self._size(x)

    def last(self, out: bool, start: date, until: date) -> List[List]:
        """The last hundred still open, booked between two days."""
        lst = self.all[out]
        if len(lst) > 64 and sum(1 for x in lst[:64] if not x[1]) > 32:      # (paid back: not looked at again)
            lst[:] = [x for x in lst if x[1]]
        got: List[List] = []
        for i in range(bisect_right(lst, until, key=lambda x: x[2].booking_date) - 1, -1, -1):
            x = lst[i]
            if x[2].booking_date < start or len(got) == 100:
                break
            if x[1]:
                got.append(x)
        return got[::-1]

    def covering(self, cat: str, cents: int, until: date, exact: bool = False) -> List[List]:
        """What a payment of this amount pays back: the open amount of just that size, those one after the other that come to it (one
        of them of this category), or what is open of the category, the oldest first ("": of any category). [] where nothing does."""
        same = self.exact.get((cat, -cents)) or []
        gone, hit = 0, None
        for x in same:
            if x[2].booking_date > until:
                break
            if x[1] == -cents:
                hit = x
                break
            gone += 1
        if gone > 8:                                     # (paid back: not looked at again)
            same[:] = [x for x in same if x[1] == -cents]
        if hit is not None:
            return [hit]
        out = cents > 0
        if self.total[("", out)] >= abs(cents):
            lst = self.last(out, date.min, until)
            run = _runs(lst, lambda x: x[1], cents, lambda run: not cat or any(x[0] == cat for x in run))
            if run:
                return run
        if exact or self.total[(cat, out)] < abs(cents):
            return []
        key, got, n = (cat, out), [], 0
        if cat:
            self.of[key] = [x for x in self.of[key] if x[1]]
        for x in self.of[key] if cat else self.all[out]:
            if x[1] and x[2].booking_date <= until:
                got.append(x)
                n += abs(x[1])
                if n >= abs(cents):
                    return got
        return []


def paid_back(txs: List[Tx], roles: Dict[str, str], capital: Set[str], real: Callable[[str], bool], outlay: Callable[[str], bool], other: Callable[[Tx], bool],
              charged: Callable[[Tx], bool] = lambda t: False, usual: Callable[[str, int], bool] = lambda cat, cents: True,
              moves: Callable[[str], bool] = lambda cat: False, by_hand: Callable[[Tx], bool] = lambda t: True, goes_to: Callable[[Tx], str] = lambda t: "") -> Tuple[Set[int], Set[int], List[Tuple[Tx, Tx]], Set[int]]:
    """Somebody paid (or collected) for you: a partner for the company, a friend at home -- booked under what it was for on the
    account of what you owe him alone. That is the payment, on that day; giving him his money back is none, whatever category
    either side of it carries: the same cost would count twice. -> (the bookings that stand for a payment, the ones of paying it
    back, both sides of each of those (paid, booked): the other side is known, not to be found by amount alone; the bookings that
    only repeat a payment of the bank).

    First each booking there and the bank's opposite one, of the same amount (within PAIR_DAYS, the one that says the same first;
    within PAIR_DAYS_CAT where it is the only one; one sum against several of a day on the other side). Where one of the two says
    what it was for, it is paid back if that much of it is open there (_Open.covering), or is booked there within LATE_DAYS after.
    If not, and both say the same, the bank paid itself and his account repeats it (Kontor's own mirror; else the same few days,
    nothing of it open, in the direction such a payment goes) -- anything else counts on both sides, and so undoes itself: what
    is not understood is never counted twice. Pairs that say nothing are transfers either way: they come last, and close only what
    no named one did. Without a booking there: paid to another area of yours (other), one open amount exactly, within OWED_DAYS.
    capital: the accounts of a company's partners, whichever way they stand (one that owes the company money is no debt of it).
    real: a category that says what a payment was for; outlay: one for what is paid for others and comes back; charged: the
    interest or fee a lender booked on his loan -- nobody paid it for you, whatever its category; usual: whether money of a category
    goes this way; moves: a transfer's category; by_hand: an account kept by hand, not the bank's own (a card's statement repeats no
    payment of the bank); goes_to: the account of yours a payment's counter IBAN names."""
    owed: Dict[str, List[Tx]] = defaultdict(list)
    for t in txs:
        if roles.get(t.account_uuid) in ("liabilities", "receivables") or t.account_uuid in capital:
            owed[t.account_uuid].append(t)
    stands: Set[int] = set()
    back: Set[int] = set()
    echoes: Set[int] = set()
    sides: List[Tuple[Tx, Tx]] = []
    says = lambda t: norm_cat(t.category_path)
    if not any(real(says(t)) for lst in owed.values() for t in lst):
        return stands, back, sides, echoes
    named = {o.id: says(o) for lst in owed.values() for o in lst if real(says(o)) and not charged(o)}
    paid: Dict[Tuple[int, date], List[Tx]] = defaultdict(list)       # (looked up by amount and day: an account may have thousands)
    for t in txs:
        if roles.get(t.account_uuid) == "cash":
            paid[(_cents(t.amount), t.booking_date)].append(t)

    held = {t.account_uuid for lst in paid.values() for t in lst}

    def elsewhere(p: Tx) -> bool:
        """A transfer that has its other side on another account of the bank."""
        return any(q.account_uuid != p.account_uuid and (not q.category_path or moves(q.category_path)) and moves(p.category_path or "")
                   for n in range(-PAIR_DAYS, PAIR_DAYS + 1) for q in paid.get((-_cents(p.amount), p.booking_date + timedelta(days=n)), ()))

    # 1. which booking of the bank belongs to which there
    def what_for(o: Tx, p: Tx) -> Optional[str]:
        """What a pair was for; "": one of the two says it was paid for others; None: they do not fit; "-": neither says."""
        a, b = named.get(o.id, ""), says(p) if real(says(p)) else ""
        to = goes_to(p)
        if to and to != o.account_uuid and (to in held or to in owed) or (a and not b and elsewhere(p)):
            return None                                  # (moved to another account of yours: savings, somebody else's)
        lent = outlay(says(o)) or outlay(says(p))
        a, b = "" if outlay(a) else a, "" if outlay(b) else b
        return None if a and b and a != b else a or b or ("" if lent else "-")

    mate: Dict[int, Tx] = {}                             # booking there -> the bank's
    taken: Set[int] = set()                              # (the bank's that have their other side)
    sums: Dict[str, List[Tuple[List[Tx], List[Tx]]]] = defaultdict(list)      # one sum against several of a day, by account
    summed: Set[int] = set()
    names = lambda o: o.id in named and not outlay(named[o.id])
    there: Dict[Tuple[str, bool, date], List[Tx]] = defaultdict(list)          # those there that say what they were for
    for u in sorted(owed):
        for o in sorted(owed[u], key=lambda o: o.id):
            if o.amount and names(o):
                there[(u, o.amount > 0, o.booking_date)].append(o)
    bank: Dict[Tuple[bool, date], List[Tx]] = defaultdict(list)                # ... and the bank's
    for (cents, day), lst in paid.items():
        if cents:
            bank[(cents < 0, day)] += [p for p in lst if real(says(p))]
    for lst in bank.values():
        lst.sort(key=lambda p: p.id)
    alone = lambda cents, day, n=1: sum(p.id not in taken for p in paid.get((-cents, day), ())) < n      # (none of just its amount that day, or not n)

    paid_there: Dict[Tuple[str, str, int], List[date]] = defaultdict(list)       # (account, category, amount) -> days
    for u in owed:
        for o in owed[u]:
            if named.get(o.id):
                paid_there[(u, named[o.id], _cents(o.amount))].append(o.booking_date)
    for days_ in paid_there.values():
        days_.sort()

    owing: Dict[Tuple[str, int], List[str]] = defaultdict(list)
    for u, *what_ in paid_there:
        owing[tuple(what_)].append(u)

    def lately(u: str, p: Tx) -> bool:
        """Whether just what this payment names was paid on this account in the weeks before (or is booked there soon after)."""
        lst = paid_there.get((u, says(p), _cents(p.amount))) or []
        i = bisect_left(lst, p.booking_date - timedelta(days=RECENT_DAYS))
        return i < len(lst) and (lst[i] - p.booking_date).days <= LATE_DAYS

    def astray(u: str, p: Tx, around: Iterable[Tuple[int, Tx]]) -> bool:
        """It names what was not paid on this account lately -- but on another one, or another payment close by names what was."""
        return real(says(p)) and not lately(u, p) and (any(lately(v, p) for v in owing.get((says(p), _cents(p.amount)), ()) if v != u)
                                                       or any(q is not p and gap <= PAIR_DAYS and lately(u, q) for gap, q in around))

    def sum_up(days: Iterable[int], strict: bool) -> None:
        """One sum of the bank, on his account each cost by itself -- or the other way round. strict: only where they could not be
        pairs of one and one that day."""
        around = lambda day: ((n, day + timedelta(days=n)) for n in days)
        for (u, in_, day), all_ in there.items():
            while True:
                lst = [o for o in all_ if o.id not in mate and o.id not in summed]
                if not 1 < len(lst) <= 40:
                    break
                his = [o for o in lst if (u, named[o.id], -_cents(o.amount)) in paid_there]       # (what was paid there, whatever stands between)
                found = next(((run, p) for lst in ((his, lst) if 1 < len(his) < len(lst) else (lst,)) for i in range(len(lst)) for j in range(min(len(lst), i + 12), i + 1, -1) for run in [lst[i:j]] for want in [-sum(_cents(o.amount) for o in run)]
                              for _, d in around(day) for p in paid.get((want, d), ()) if p.id not in taken and (not strict or any(alone(_cents(o.amount), day, sum(q.amount == o.amount for q in run)) for o in run))), None)
                if found is None:
                    break
                taken.add(found[1].id)
                summed.update(o.id for o in found[0])
                sums[u].append((found[0], [found[1]]))
        for u in sorted(owed):
            for o in owed[u]:
                if not o.amount or o.id in mate or o.id in summed or names(o) or (strict and not alone(_cents(o.amount), o.booking_date)):
                    continue
                for _, d in around(o.booking_date):
                    lst = [q for q in bank.get((o.amount > 0, d), ()) if q.id not in taken][-40:]
                    his = [q for q in lst if (u, says(q), _cents(q.amount)) in paid_there]
                    run = next(filter(None, (_runs(some, lambda q: _cents(q.amount), _cents(o.amount)) for some in (his, lst) if len(some) > 1)), [])
                    if run:
                        taken.update(q.id for q in run)
                        summed.add(o.id)
                        sums[u].append(([o], run))
                        break
    sum_up((0,), True)
    near: List[Tuple] = []                               # (Kontor's mark?, how alike, days, ...)
    far: List[Tuple[Tx, Tx]] = []
    for u in sorted(owed):
        for o in owed[u]:
            cents = _cents(o.amount)
            around = [(abs(n), p) for n in range(-PAIR_DAYS_CAT, PAIR_DAYS_CAT + 1) for p in paid.get((-cents, o.booking_date + timedelta(days=n)), ()) if p.id not in taken] \
                if cents and o.id not in summed else ()
            if not around:
                continue
            mark = next((m[len(MARK) + 3:] for m in own_marks(o) if m.startswith(MARK + "gk-")), "")
            for gap, p in around:
                if gap <= PAIR_DAYS and what_for(o, p) is not None:
                    # (its own words first, and a card's statement: a transfer on both sides; one that says nothing goes with the nearest day,
                    # what was paid on this very account before what was not)
                    own_words = bool(o.category_path) and not moves(o.category_path)
                    alike = 0 if own_words and says(o) == says(p) else 1 if bool(named.get(o.id)) == real(says(p)) else 2
                    near.append((str(p.id) != mark, *((alike, gap) if own_words or not by_hand(o) else (1, gap * 3 + alike + 9 * astray(u, p, around) + 9 * (elsewhere(p) or (alike == 1 and (other(p) or bool(p.category_path and not moves(p.category_path) and not real(says(p)))))))), o.booking_date, o.id, p.id, o, p))
            if len(around) == 1 and around[0][0] > PAIR_DAYS and what_for(o, around[0][1]) is not None:
                far.append((o, around[0][1]))
    fits: Dict[int, List[Tx]] = defaultdict(list)        # booking there -> the bank's it could belong to
    with_: Dict[int, Tx] = {}                            # the bank's -> the one there
    for x in sorted(near, key=lambda x: x[:6]):
        o, p = x[-2:]
        fits[o.id].append(p)
        if o.id not in mate and p.id not in taken:
            mate[o.id], with_[p.id] = p, o
            taken.add(p.id)
    for o in [o for u in sorted(owed) for o in owed[u] if o.id in fits and o.id not in mate]:      # (one left on either side: both fit, the other way round)
        swap = next(((p, with_[p.id], q) for p in fits[o.id][:20] if p.id in with_ for q in fits[with_[p.id].id][:20] if q.id not in taken), None)
        if swap is not None:
            p, o_, q = swap
            mate[o.id], mate[o_.id], with_[p.id], with_[q.id] = p, q, o, o_
            taken.add(q.id)
    apart_ = lambda a, b: abs((a.booking_date - b.booking_date).days)
    for o in [o for u in sorted(owed) for o in owed[u] if o.id in fits and o.id in mate]:      # (two accounts of the same amount: what was paid on the other one is his)
        p = mate[o.id]
        if astray(o.account_uuid, p, ()):
            swap = next(((q, with_[q.id]) for q in fits[o.id][:20] if q.id in with_ and lately(with_[q.id].account_uuid, p)
                         and any(x is p for x in fits[with_[q.id].id])), None)
            if swap is not None:
                q, o_ = swap
                mate[o.id], mate[o_.id], with_[q.id], with_[p.id] = q, p, o, o_
        elif real(says(p)) and moves(o.category_path or ""):
            # (a transfer with a payment that says what it was for, while one without a word has the bank's transfer: the other way
            # round all four fit -- where what is named was paid on that account)
            swap = next(((q, with_[q.id]) for q in fits[o.id][:20] if q.id in with_ and moves(q.category_path or "") and not with_[q.id].category_path
                         and lately(with_[q.id].account_uuid, p) and any(x is p for x in fits[with_[q.id].id])
                         and apart_(o, q) + apart_(with_[q.id], p) <= apart_(o, p) + apart_(with_[q.id], q)), None)          # (never away from its own day)
            if swap is not None:
                q, o_ = swap
                mate[o.id], mate[o_.id], with_[q.id], with_[p.id] = q, p, o, o_
    # What the bank and he booked on one day in the same words, neither with a category, is one transfer: not one with a payment of the
    # same amount that says what it was for, in other words ("Erstattung" on both sides, beside a repair he paid that day)
    words = lambda t: fold_text(" ".join((t.purpose or "").split()))
    for u in sorted(owed):
        for o in owed[u]:
            p = mate.get(o.id)
            if p is None or not names(o) or p.category_path or not words(p) or words(o) == words(p):
                continue
            o_ = next((x for x in owed[u] if x.booking_date == p.booking_date and not x.category_path and words(x) == words(p) and any(y is p for y in fits.get(x.id, ()))), None)
            q = mate.get(o_.id) if o_ is not None else None
            if o_ is None or q is not None and (not real(says(q)) or words(q) == words(o_)):
                continue
            del mate[o.id]
            if q is not None:
                with_.pop(q.id, None); taken.discard(q.id)
            mate[o_.id], with_[p.id] = p, o_
    for o, p in sorted(far, key=lambda x: (x[0].booking_date, x[0].id)):
        if o.id not in mate and p.id not in taken:
            mate[o.id] = p
            taken.add(p.id)
    sum_up(sorted(range(-PAIR_DAYS, PAIR_DAYS + 1), key=abs), False)

    repeated: List[Tuple[Tx, Tx, Callable[[Tx], None]]] = []         # the bank's own payment, written there as well
    left: Dict[Tuple[str, int], List[Tx]] = defaultdict(list)        # what was paid for you, still open, of every account
    for u in sorted(owed):
        steps: List[Tuple[date, bool, int, List[Tx], List[Tx]]] = [(os[0].booking_date, True, os[0].id, os, ps) for os, ps in sums[u]]       # (day, a payment back?, id, bookings there, the bank's)
        rest: List[Tuple[Tx, Optional[Tx]]] = []         # those that say nothing
        for o in owed[u]:
            p = mate.get(o.id)
            if o.id in summed:
                continue
            if p is not None and what_for(o, p) != "-":
                steps.append((o.booking_date, True, o.id, [o], [p]))
            elif p is None and names(o):
                steps.append((o.booking_date, False, o.id, [o], []))
            else:
                rest.append((o, p))

        # 2. what each pays back, day by day
        opened = _Open()

        def parts(os: List[Tx], ps: List[Tx]) -> List[Tuple[str, int]]:
            if len(os) > 1:
                return [(named[o.id], _cents(o.amount)) for o in os]
            return [(says(p), -_cents(p.amount)) for p in ps] if len(ps) > 1 else [(what_for(os[0], ps[0]) or "", _cents(os[0].amount))]

        def both(os: List[Tx], ps: List[Tx]) -> None:
            if not other(ps[0]):                         # (to another area of yours: as any payment between the two)
                sides.extend((p, o) for p in ps for o in os)

        def settle(os: List[Tx], ps: List[Tx], until: date, exact: bool, whatever: bool = False) -> bool:
            """Closes what these pay back (whatever: of any category); False (and nothing closed) where not all of it is open."""
            done: List[Tuple[List, int]] = []
            for cat, cents in parts(os, ps):
                cat = "" if whatever else cat
                lst = opened.covering(cat, cents, until, exact)
                if not lst:
                    for x, took in reversed(done):        # (as before)
                        opened.open_again(x, took)
                    return False
                took, cents = take(lst, cents)
                done += took
            if whatever and len(os) + len(ps) == 2:
                loose.append((None, os[0], done))
            back.update(t.id for t in os + ps)
            both(os, ps)
            return True

        def take(lst: List[List], cents: int) -> Tuple[List[Tuple[List, int]], int]:
            """Closes these: what was taken off each, what is left of the payment."""
            took = []
            for x in lst:
                rest_ = opened.close(x, cents)
                took.append((x, cents - rest_))
                cents = rest_
            return took, cents

        waiting: List[Tuple[List[Tx], List[Tx]]] = []    # those that found nothing open
        its: Dict[int, List] = {}                        # booking there -> its open amount

        def undo(o: Tx, its: Dict[int, List] = its, opened: _Open = opened) -> None:
            """It stood for a payment until now."""
            stands.discard(o.id)
            x = its.get(o.id)
            if x is not None and x[1]:
                opened.close(x, -x[1])

        def pay(pairs: List[Tuple[List[Tx], List[Tx]]], xs: List[List]) -> None:
            for os, ps in pairs:
                rest_ = _cents(os[0].amount)
                for x in xs:
                    rest_ = opened.close(x, rest_) if rest_ and x[1] else rest_
                undo(os[0])
                back.update((os[0].id, ps[0].id))
                if not other(ps[0]):
                    sides.append((ps[0], os[0]))

        def was_paid(x: List) -> None:
            """What he paid is booked only now: the payment back that came before it -- of just that amount, of what it comes to with
            those booked before it, or several of them together."""
            day = x[2].booking_date
            before = [w for w in waiting[-60:] if len(w[0]) + len(w[1]) == 2 and w[0][0].id not in back and (w[0][0].amount > 0) == (x[1] < 0)
                      and timedelta(0) < day - w[0][0].booking_date <= timedelta(days=LATE_DAYS)]
            if not before:
                return
            wants = {id(w): what_for(w[0][0], w[1][0]) for w in before}
            n, xs = 0, []
            for y in reversed(opened.last(x[1] < 0, min(w[0][0].booking_date for w in before) + timedelta(days=1), day)):
                xs.append(y)
                n += abs(y[1])
                for w in before:
                    if abs(_cents(w[0][0].amount)) == n and y[2].booking_date > w[0][0].booking_date and (not wants[id(w)] or any(z[0] == wants[id(w)] for z in xs)):
                        return pay([w], xs[::-1])
            pay(_runs([w for w in before if wants[id(w)] in ("", x[0])], lambda w: _cents(w[0][0].amount), x[1]), [x])

        # what says nothing closes an open amount of its very size, or what comes to it (which one else, nobody says) -- until
        # something that says what it was for needs it: then it was a withdrawal. So does a word like "Auslagen" -- needed for
        # something else, it paid back what else is open. (the bank's or None: a word; the booking there; what it took off which)
        loose: List[Tuple[Optional[Tx], Tx, List[Tuple[List, int]]]] = []

        def quiet(o: Tx, p: Optional[Tx]) -> None:
            cents = _cents(o.amount)
            if not cents or any(c and not moves(c) and not outlay(norm_cat(c)) for c in (o.category_path, p.category_path if p is not None else "")):
                return                                   # (a withdrawal says what it is)
            lst = opened.covering("", cents, o.booking_date, exact=True)
            if lst:
                loose.append((p or o, o, take(lst, cents)[0]))

        def instead(o: Tx, day: date) -> None:
            """What a word like "Auslagen" paid back, of what else is open."""
            cents = _cents(o.amount)
            loose.append((None, o, take(opened.covering("", cents, max(day, o.booking_date)), cents)[0]))

        def needed(os: List[Tx], ps: List[Tx], day: date, exact: bool = False, whatever: bool = False) -> bool:
            """Whether it pays back what one of those that say nothing had closed."""
            cats = {"" if whatever else c for c, _ in parts(os, ps)}
            out, cents = os[0].amount > 0, abs(sum(_cents(o.amount) for o in os))
            for i in range(len(loose) - 1, max(-1, len(loose) - 30), -1):
                bank_, o, lst = loose[i]
                if (o.amount > 0) != out or opened.total[("", out)] + sum(abs(took) for _, took in lst) < cents + (abs(_cents(o.amount)) if bank_ is None else 0) \
                        or not all(opened.total[(c, out)] or any(x[0] == c for x, _ in lst) for c in cats):
                    continue                             # (not enough of it even then)
                for x, took in lst:
                    opened.open_again(x, took)
                if settle(os, ps, day, exact or not any(x[0] in cats for x, _ in lst), whatever):
                    del loose[i]
                    if bank_ is None:
                        instead(o, day)
                    return True
                for x, took in lst:
                    opened.close(x, took)
            some = [y for y in loose[-30:] if y[0] is None and (y[1].amount > 0) == out and any(x[0] in cats for x, _ in y[2])]      # (several words together)
            if len(some) < 2 or opened.total[("", out)] < cents or any(opened.total[(c, out)] + sum(abs(took) for y in some for x, took in y[2] if x[0] == c) < abs(n) for c, n in parts(os, ps)):
                return False
            for x, took in (z for y in some for z in y[2]):
                opened.open_again(x, took)
            if settle(os, ps, day, False):
                loose[:] = [y for y in loose if not any(y is z for z in some)]
                for y in some:
                    instead(y[1], day)
                return True
            for x, took in (z for y in some for z in y[2]):
                opened.close(x, took)
            return False

        rest_of: Dict[int, Optional[Tx]] = {o.id: p for o, p in rest}
        coming: Dict[Tuple[str, int], List[date]] = defaultdict(list)
        for day, paying, _, os, _ in steps:
            if not paying:
                coming[(named[os[0].id], _cents(os[0].amount))].append(day)
        for days in coming.values():
            days.sort()
        here = {cat for cat, _ in coming}

        def soon(os: List[Tx], ps: List[Tx], day: date) -> bool:
            """Whether he paid just that, booked only in the days after (was_paid)."""
            for cat, cents in parts(os, ps) if len(os) + len(ps) == 2 else ():
                days = coming.get((cat, -cents)) or []
                i = bisect_right(days, day)
                if i < len(days) and (days[i] - day).days <= LATE_DAYS:
                    return True
            return False

        steps += [(o.booking_date, True, o.id, [o], []) for o, _ in rest]
        lent = []                                        # paid back as "Auslagen": of what, neither side says -- after those that do
        for day, paying, _, os, ps in sorted(steps, key=lambda s: (s[0], s[1], s[3][0].id in rest_of, s[2])):
            if os[0].id in rest_of:
                quiet(os[0], rest_of[os[0].id])
                continue
            if paying and len(os) + len(ps) == 2 and what_for(os[0], ps[0]) == "":
                if not settle(os, ps, day, False, True) and not needed(os, ps, day, True):
                    lent.append((day, os, ps))
                continue
            if paying:
                copied = len(os) == 1 and mirrored(os[0]) and os[0].id in named
                if settle(os, ps, day, True) or (not copied and not soon(os, ps, day) and (settle(os, ps, day, False) or needed(os, ps, day, True))):
                    continue
                # (a word nothing was ever paid under there -- "Rückzahlung", "Kreditkarte" -- or more than is open of it: which of them
                # it was, it does not say. Both sides alike: the bank's own payment, repeated -- if not of the very amount)
                same = len(os) + len(ps) == 2 and says(ps[0]) == named.get(os[0].id)
                if not copied and not soon(os, ps, day) and (not same or parts(os, ps)[0][0] not in here) \
                        and (settle(os, ps, day, same, True) or needed(os, ps, day, True, True)):
                    continue
                if copied and says(ps[0]) == named[os[0].id]:
                    echoes.add(os[0].id)
                    continue
                if len(os) + len(ps) == 2 and not names(os[0]):      # (nothing of it open: another payment of that amount beside it?)
                    o = os[0]
                    others = [p for n in sorted(range(-PAIR_DAYS, PAIR_DAYS + 1), key=abs) for p in paid.get((-_cents(o.amount), day + timedelta(days=n)), ()) if p.id not in taken and real(says(p))]
                    p = next((p for p in others if settle([o], [p], day, False)), None)
                    if p is not None:
                        taken.discard(ps[0].id)
                        taken.add(p.id)
                        continue
                waiting.append((os, ps))
            for o in os:
                if o.id in named and not outlay(named[o.id]):
                    stands.add(o.id)
                    if o.amount:
                        its[o.id] = opened.add(named[o.id], _cents(o.amount), o)
                        was_paid(its[o.id])
        for day, os, ps in lent:
            settle(os, ps, day, False) or settle(os, ps, day + timedelta(days=LATE_DAYS), True)

        # 3. named, but nothing of it is open
        again = []
        waiting = [(os, ps) for os, ps in waiting if os[0].id not in back]
        for os, ps in waiting:                           # as much is open, of whatever: a card's statement, a sum of some of it
            day = os[0].booking_date
            if needed(os, ps, day):
                for o in os:
                    undo(o)
                continue
            cents = sum(_cents(o.amount) for o in os)
            owes = 0
            for x in opened.all[cents > 0] if opened.total[("", cents > 0)] >= abs(cents) else ():
                if x[2].booking_date > day or owes >= abs(cents):
                    break
                owes += abs(x[1])
            if owes < abs(cents):
                again.append((os, ps))
                continue
            for x in opened.covering("", cents, day):
                cents = opened.close(x, cents)
            for o in os:
                undo(o)
            back.update(t.id for t in os + ps)
            both(os, ps)
        sides += [(p, o) for p, o, lst in loose if len(lst) == 1 and p is not None and p is not o and not p.counter_iban]
        waiting = again
        for key in opened.of if waiting else ():
            opened.of[key] = [x for x in opened.of[key] if x[1]]
        for os, ps in waiting:                           # the bank's own payment, written on his account as well
            o, p = os[0], ps[0]
            if o.id in back or not by_hand(o) or len(os) + len(ps) != 2 or says(p) != named.get(o.id) or abs((o.booking_date - p.booking_date).days) > PAIR_DAYS or not usual(says(p), _cents(p.amount)):
                continue
            first = next((x for x in opened.all[o.amount > 0] if x[1]), None)
            if first is None or first[2].booking_date > o.booking_date + timedelta(days=LATE_DAYS):
                repeated.append((o, p, undo))

        for x in (x for lst in opened.all.values() for x in lst):
            if x[1] and x[1] == _cents(x[2].amount):
                left[(x[0], x[1])].append(x[2])
    for o, p, undo_ in repeated:
        his = left.get((named[o.id], -_cents(o.amount))) or []       # (paid back on somebody else's account by mistake)
        x = next((x for x in his if x.booking_date <= o.booking_date + timedelta(days=LATE_DAYS)), None)
        undo_(o)
        if x is None:
            echoes.add(o.id)
        else:
            his.remove(x)
            back.update((o.id, p.id))
    for t in sorted(txs, key=lambda t: (t.booking_date, t.id)) if left else ():
        if t.id in back or roles.get(t.account_uuid) != "cash" or not t.category_path or not other(t):
            continue
        his = left.get((norm_cat(t.category_path), _cents(t.amount))) or []
        o = next((o for o in his if 0 <= (t.booking_date - o.booking_date).days <= OWED_DAYS), None)
        if o is not None:
            his.remove(o)
            back.add(t.id)
    return stands, back, sides, echoes


def mirrored(t: Tx) -> bool:
    """A booking Kontor copied from another account (an account mirror, a counter-booking): what it was for only you can say -- the
    category you gave it counts as on one of your own; its interest, repayments and values say it themselves."""
    marks = own_marks(t)
    return bool(marks) and all(m.startswith((MARK + "gk-", MARK + "gb-")) for m in marks)


def paid_by_loan(txs: List[Tx], roles: Dict[str, str], mate: Dict[int, Tx], partner: Dict[int, str], keep: Set[int], by_cat: Dict[int, bool],
                 cost_words: List[str], buy_kind: Callable[[str], str], capital: Set[str], own: Dict[str, Set[str]], said: Callable[[str], str]) -> Set[int]:
    """What a loan paid for directly -- the bank pays the seller, or the seller waits for the rest --, booked on the loan (it owes
    more) and in the asset's account (it is worth as much more), no money of yours in between: each the other's counterpart, by
    amount and day, whatever their categories say but a purpose of its own (`mate` gets the pairs; both as "Umbuchung" are
    found before, as any transfer) -- their ids. The cash flow shows each account's change in value, together nothing; the price
    stood without the part the loan paid. The other way round (the buyer pays the loan off) only where the asset's booking says it was sold: a write-down as high as a rate is none.
    A booking that names a change in value ("Wertanpassung") only with a loan you named for that asset (own: account -> its
    loans): beside any other loan of that amount it is what it says. Never a partner's capital account (`capital`) or a deposit owed back."""
    def open_(t: Tx) -> bool:
        if t.id in mate or t.id in partner or t.id in keep or _value_adjustment(t) or not _cents(t.amount):
            return False
        cat = norm_cat(t.category_path)
        buy = buy_kind(cat) if cat else ""
        if (own_booking(t) and not (buy and mirrored(t))) or (_is_cost(t, cost_words) and not buy):
            return False
        return not cat or by_cat.get(t.id, False) or value_change(said(cat)) or buy in ("price", "costs", "improvement", "sale")
    owes = [t for t in txs if roles.get(t.account_uuid) == "liabilities" and t.account_uuid not in capital and open_(t)]
    direct: Set[int] = set()
    if not owes:
        return direct
    worth: Dict[int, List[Tx]] = defaultdict(list)
    for t in txs:
        if roles.get(t.account_uuid) in ASSET_LIKE and open_(t):
            worth[_cents(t.amount)].append(t)
    cands = []
    for t in owes:
        for o in worth.get(-_cents(t.amount), ()):
            gap = abs((o.booking_date - t.booking_date).days)
            if gap <= PAIR_DAYS and (t.amount < 0 or buy_kind(norm_cat(o.category_path)) in ("sale", "price")) \
                    and (t.account_uuid in own.get(o.account_uuid, ()) or not value_change(said(norm_cat(o.category_path)))):
                cands.append((gap, min(t.id, o.id), max(t.id, o.id), t, o, False))
    for t, o in best_pairs(cands):
        if t.id not in mate and o.id not in mate:
            mate[t.id], mate[o.id] = o, t
            partner[t.id], partner[o.id] = o.account_uuid, t.account_uuid
            direct.update((t.id, o.id))
    return direct


def lent_in_whole(txs: List[Tx], roles: Dict[str, str], mate: Dict[int, Tx], partner: Dict[int, str], keep: Set[int], cost_words: List[str],
                  buys: Callable[[Tx], bool], capital: Set[str], stands: Set[int] = frozenset()) -> List[Tuple[Tx, Tx]]:
    """The whole price in the asset's account as one booking, paid by a loan (or up to three) and by you: its amount is what the
    loans owe more and what you paid for it (buys: up to three payments -- or a partner for you: stands), to the cent, within PAIR_DAYS -- [(a loan's booking,
    the asset's)], one for each loan. Only where it can be read in one way."""
    free = lambda t: t.id not in mate and t.id not in partner and t.id not in keep and not _value_adjustment(t) and (not own_booking(t) or t.id in stands)
    owes = [t for t in txs if t.amount < 0 and roles.get(t.account_uuid) == "liabilities" and t.account_uuid not in capital and free(t) and not _is_cost(t, cost_words)]
    out: List[Tuple[Tx, Tx]] = []
    if not owes:
        return out
    paid = [t for t in txs if t.amount < 0 and (roles.get(t.account_uuid) == "cash" or (t.id in stands and t.account_uuid in capital)) and free(t) and buys(t)]
    used: Set[int] = set()
    by_day: Tuple[Dict[date, List[Tx]], Dict[date, List[Tx]]] = (defaultdict(list), defaultdict(list))      # (looked up by the day: a loan may have a booking a day)
    for lst, days in ((paid, by_day[0]), (owes, by_day[1])):
        for t in lst:
            days[t.booking_date].append(t)
    around = [timedelta(days=n) for n in range(-PAIR_DAYS, PAIR_DAYS + 1)]
    for o in txs:
        if o.amount <= 0 or roles.get(o.account_uuid) not in ASSET_LIKE or not free(o):
            continue
        mine, lent = ([t for n in around for t in days.get(o.booking_date + n, ()) if t.id not in used and -t.amount < o.amount][:8] for days in by_day)
        if not mine or not lent:
            continue
        sums: Dict[int, List[Tuple[Tx, ...]]] = defaultdict(list)
        for n in (1, 2, 3):
            for c in combinations(mine, n):
                sums[-sum(_cents(x.amount) for x in c)].append(c)
        ways = [(ts, c) for n in (1, 2, 3) for ts in combinations(lent, n) for c in sums.get(_cents(o.amount) + sum(_cents(t.amount) for t in ts), ())]
        if len(ways) == 1:
            out.extend((t, o) for t in ways[0][0])
            used.update(x.id for part in ways[0] for x in part)
    return out


# ---------------------------------------------------------------------------
# Cash flow positions: a fixed outline for income and expenses; MoneyMoney's categories are assigned to them once
# (Kategorien -> Cashflow-Positionen; Kontor proposes by name). Planning works on the positions.
# ---------------------------------------------------------------------------
POSITIONS = [  # (key, section, row -- German, the key of your planning; shown in your language via pos_<key>); one outline for
    # every area (a row shows only where there is money in it)
    ("work_income", "income", "Arbeitseinkommen"), ("revenue", "income", "Umsatzerlöse"), ("benefits", "income", "Rente & Sozialleistungen"),
    ("rental", "income", "Vermietung"), ("gifts_in", "income", "Unterhalt & Geschenke"),
    ("refunds", "income", "Erstattungen"), ("other_income", "income", "Sonstige Einnahmen"),
    ("goods", "expenses", "Wareneinkauf"), ("staff", "expenses", "Personal"), ("operations", "expenses", "Betriebskosten"),
    ("housing", "expenses", "Wohnen"), ("living", "expenses", "Lebenshaltung"), ("mobility", "expenses", "Mobilität"),
    ("insurance", "expenses", "Versicherungen"), ("health", "expenses", "Gesundheit"), ("education", "expenses", "Bildung & Betreuung"),
    ("leisure", "expenses", "Freizeit & Reisen"),
    ("property_costs", "expenses", "Objektkosten"), ("administration", "expenses", "Beratung & Gebühren"), ("taxes", "expenses", "Steuern"),
    ("vat", "expenses", "Umsatzsteuer"),
    ("donations", "expenses", "Unterhalt, Geschenke & Spenden"), ("advances", "expenses", "Auslagen"),
    ("other_expenses", "expenses", "Sonstige Ausgaben"),
    # interest and dividends received are investing, interest paid financing -- DRS 21 (German GAAP: no choice), the same for
    # every area, private ones too (user, 2026-11-26; from 3.17.90 they counted as income)
    ("saving", "investing", "Sparen & Anlegen"), ("capital_income", "investing", "Kapitalerträge"),
    ("repayment", "financing", "Tilgung"), ("loan_interest", "financing", "Zinsen"),
    ("partners", "financing", "Einlagen & Entnahmen"),
    ("ignore", "", ""),
]
POS = {k: (sec, row, i) for i, (k, sec, row) in enumerate(POSITIONS)}
# the same position, named as a company would (text pos_<key>_g)
COMPANY_ROWS = {"housing": "Raumkosten", "benefits": "Zuschüsse & Förderungen", "education": "Fortbildung"}
# An area's legal form (Bereiche -> Rechtsform), grouped by what changes the accounts: who pays the income tax, how owners take
# money out, the equity. Only what you set counts -- never read from the area's name (Kontor proposes one from the name only
# before you save it). Cash flow positions are the same in every form (DRS 21 knows no difference by legal form).
FORMS = ("private", "asset_partnership", "trading_partnership", "corporation", "nonprofit")
PARTNERSHIPS = ("asset_partnership", "trading_partnership")      # taxed at their partners, none of the taxes on income their own
# a partnership owes no income tax: what it pays for it (its partners' income tax, church tax, solidarity surcharge, tax withheld
# on its interest) is money its partners take out -- not what it pays for its staff ("Lohnsteuer / Kirchensteuer")
PARTNER_TAXES = ("einkommensteuer", "einkommenssteuer", "kirchensteuer", "solidaritaetszuschlag", "kapitalertragsteuer",
                 "kapitalertragssteuer", "abgeltungsteuer", "abgeltungssteuer", "est-vorauszahlung", "estvorauszahlung")
PARTNER_TAXES_NOT = ("lohn", "gehalt", "personal", "mitarbeiter", "arbeitnehmer")
# the positions only a person has (a salary, living, health, leisure) and only a business (revenue, goods, staff, running
# costs) -- per form: a partnership that only holds and lets property has staff (a caretaker) and running costs, but no revenue
# or goods (else it trades); a non-profit gets donations and membership fees as a person gets gifts. Every other position fits
# every form. Your choice of a position that does not fit an area counts there as Kontor's proposal; Kontor proposes none.
FORM_ONLY = {"work_income": ("private",), "living": ("private",), "health": ("private",), "leisure": ("private",),
             "gifts_in": ("private", "nonprofit"),
             "revenue": ("trading_partnership", "corporation", "nonprofit"), "goods": ("trading_partnership", "corporation", "nonprofit"),
             "staff": FORMS[1:], "operations": FORMS[1:]}


def area_form(area: dict) -> str:
    """An area's legal form as you set it ("" when you have not: a company whose form is unknown); "private" for an area you
    set as private before forms came in."""
    f = area.get("form")
    if f in FORMS:
        return f
    return "private" if area.get("kind") == "private" else ""


def fits(pos: Optional[str], form: str, company: bool = False) -> bool:
    """A position an area of this legal form can have (FORM_ONLY). form "": not set -- a company's: what any company can have;
    without the area (company False): every position."""
    only = FORM_ONLY.get(pos or "")
    if only is None:
        return True
    if form in FORMS:
        return form in only
    return not company or any(f != "private" for f in only)


def form_positions() -> Dict[str, List[str]]:
    """Per legal form ("company": a company whose form is not set) the positions it can have, in their order."""
    return {f: [k for k, _, _ in POSITIONS if fits(k, "" if f == "company" else f, True)] for f in FORMS + ("company",)}


def partner_tax(path: str) -> bool:
    """A category for taxes on income that only a partner owes (income tax and what comes with it) -- by its words."""
    low = fold_text(path)
    return any(w in low for w in PARTNER_TAXES) and not any(w in low for w in PARTNER_TAXES_NOT)


def position_row(pos: str, company: bool) -> Tuple[str, str]:
    """(row -- German, the key of your planning; text key) of a position in an area."""
    if company and pos in COMPANY_ROWS:
        return COMPANY_ROWS[pos], "pos_%s_g" % pos
    return POS[pos][1], "pos_" + pos


def earned(pos: Optional[str]) -> bool:
    """Income, an expense or investment income (interest and dividends received -- under investing, as DRS 21 has them): money
    that changes net worth by its category; not saving, a repayment, a contribution or what is left out."""
    return pos in POS and (POS[pos][0] in ("income", "expenses") or pos == "capital_income")


def plan_sec(section: str, z: dict) -> str:
    """The side a row is planned on: investment income like income (its growth, its sign), wherever it stands."""
    return "income" if z.get("kind") == "capital_income" else section
# words in a category's name -> (position when the money comes in, when it goes out); the first hit wins: saving, financing and
# interest first (name, then whole path), then the context (a category under "Vermietung" is about a property), then the rest
# (name, then path). Folded (ae, oe, ue, ss); German names are compounds, so parts of words count -- words of up to three
# letters only at the start of a word.
_RENT_ZINS = re.compile(r"(miet|pacht)zins(?:en|es|e)?(?=$|[^a-z]|einnahm|zahlung|ertra|forderung)")
POSITION_FIRST = [  # (words, in, out, only at the start of a word); not for costs of these (fees, card) -- see FIRST_NOT
    (("zins", "finanzierungskost", "vorfaelligkeit"), "capital_income", "loan_interest", False),
    (("tilgung", "kredit", "darlehen", "finanzierung", "annuit", "hypothek"), "repayment", "repayment", False),
    (("einlage", "entnahme", "privateinlage", "privatentnahme", "kapitaleinlage", "gewinnverwendung"), "partners", "partners", True),
    # a distribution received (from a GmbH) is investment income, as "Ausschüttung" and the estimate by the booking's words;
    # paid out, it is equity (money from a GbR to its partners is a withdrawal: "Entnahme", above)
    (("gewinnausschuett",), "capital_income", "partners", True),
    (("sparen", "sparplan", "bauspar", "invest", "wertpapier", "depot", "etf", "aktie", "fonds", "geldanlage", "ruecklage", "krypto",
      "altersvorsorge", "beteiligung", "immobilienkauf", "kapitalanlage", "rentenversicherung", "riester", "ruerup", "basisrente",
      "pensionskasse", "direktversicherung", "kapitallebensversicherung", "fondspolice", "tagesgeld", "festgeld", "edelmetall",
      "vermoegensaufbau"), "saving", "saving", True),
]
FIRST_NOT = ("gebuehr", "kosten", "entgelt", "provision", "kreditkarte", "steuerberat", "buchhalt", "buchfuehr", "jahresabschluss", "kontofuehr")
# the costs of buying an investment (notary, land transfer tax, agent) belong to the purchase: saving, as the purchase itself
# ("Sparen & Anlegen", samt Nebenkosten) -- also where FIRST_NOT ("kosten") would keep them from it (3.17.85: "Sparen &
# Anlegen / Kaufnebenkosten" was proposed as Wohnen)
PURCHASE_COSTS = ("kaufnebenkost", "erwerbsnebenkost", "anschaffungsnebenkost", "grunderwerbsteuer")
# ... and so is the price: buying a property (or any investment) is no cost of it -- also in a category below the property's
# own ("Vermietung / Parkweg / Kaufpreis" counted as the property's costs, its counter-booking in the property's account as a
# change in value: 3.17.87). "Kauf" as a category's whole name says the same below a property or a participation ("Immobilie /
# Kauf") -- not anywhere ("Wertpapiere / Kauf" goes into the depot, "Waren / Ankauf" is goods). Never what pays for it: the
# loan for the price ("Kaufpreisdarlehen / Tilgung") is financing.
PURCHASE_PRICE = ("kaufpreis", "hauskauf", "wohnungskauf", "immobilienkauf", "grundstueckskauf", "objektkauf", "immobilienerwerb",
                  "objekterwerb", "grundstueckserwerb", "anteilskauf", "anteilserwerb", "firmenkauf", "firmenerwerb", "unternehmenskauf",
                  "unternehmenserwerb", "beteiligungskauf", "beteiligungserwerb")
PURCHASE_NAMES = ("kauf", "ankauf", "erwerb", "anschaffung", "anschaffungskosten", "anschaffungspreis", "erwerbskosten",
                  "erwerbspreis", "kaufsumme")
# (not "Anschaffungen": the washing machine, the furniture -- nor any of these names with a thing for it or a repair beside it:
# "Kauf (Küche)", "Anschaffung & Reparatur", "Anschaffung / Möbel")
THINGS = ("kueche", "inventar", "moebel", "mobiliar", "ausstattung", "einrichtung", "geraet", "maschine", "werkzeug", "technik")
MENDED = ("instandhalt", "instandsetz", "reparatur", "renovier", "erhaltung", "schoenheitsrep")
# ... as a whole level, also with what is no other purpose after it: a year, a note in brackets, what was bought, a second purpose
# ("Kauf 2023", "Kauf (Notar)", "Kauf der Wohnung", "Kauf & Ausbau" -- "Kauf Küche" is no purchase of the property)
_NAME_MORE = r"( \d{2,4}| \([^()]*\)| (&|und|\+|/) .*| (der |des |von )?(wohnung|haus|hauses|immobilie|objekt|objekts|grundstueck|grundstuecks|anteile?|firma|beteiligung))?"
PURCHASE_OF = ("immobil", "vermiet", "objekt", "grundstueck", "eigentumswohnung", "beteiligung", "firmenanteil", "geschaeftsanteil")
# Never what pays for it or what the state takes of it: the loan for the price ("Kaufpreisdarlehen / Tilgung") is financing, an
# early repayment charge interest, the VAT on it VAT (a refund from the tax office, a pass-through)
PURCHASE_NOT = ("zins", "tilgung", "darlehen", "kredit", "finanzierung", "annuit", "hypothek", "vorfaelligkeit", "umsatzsteuer", "vorsteuer")
# ... and selling it again: an investment's sale is the purchase the other way round -- as a depot's (user, 2026-12-18: "wie ein
# Depot"), never rent or a cost of it. "Verkauf" (and the like) as a whole level below a property or a participation: what came in
# there is the price it was sold for, what went out (the agent, the notary of the sale) what selling it cost -- not anywhere
# ("Einnahmen / Verkauf / eBay" stays other income, "Umsatzerlöse / Verkaufserlöse" a company's revenue). What selling it cost,
# named so: never a running cost ("Verkaufskosten" only below a property or a participation -- a trader's are its operations).
SALE_NAMES = ("verkauf", "verkaeufe", "verkaufspreis", "verkaufserloes", "verkaufserloese", "veraeusserung", "veraeusserungserloes", "anteilsverkauf")
SALE_OF = ("hausverkauf", "wohnungsverkauf", "immobilienverkauf", "grundstuecksverkauf", "objektverkauf", "immobilienveraeusserung")   # (anywhere)
SALE_COSTS = ("verkaufsnebenkost", "veraeusserungskost", "veraeusserungsnebenkost")
SALE_COSTS_OF = ("verkaufskost", "verkaufsprovision")
# Below a purchase ("… / Kauf / Notar") a level that names a cost of it is what buying it cost, the rest its price: what a level
# means follows from the level above it, never from a guess -- "Makler" alone below a property is letting it (a running cost),
# below "Kauf" buying it, below "Verkauf" selling it. Charges for developing the land ("Erschließung") are part of its price.
COST_PARTS = ("notar", "makler", "grunderwerb", "grundbuch", "nebenkost", "gebuehr", "provision", "gutachten", "courtage", "vermessung",
              "anwalt", "kanzlei", "beratung", "due diligence")
_NAMED = {names: re.compile("(%s)%s" % ("|".join(names), _NAME_MORE)) for names in (PURCHASE_NAMES, SALE_NAMES)}


# one level for both, most often a folder ("Kauf/Verkauf", "An- und Verkauf"): a purchase by its name -- what came in is the sale --, and
# what lies below it says the rest ("Kauf/Verkauf / Verkaufskosten"; "Notar" alone there: of the purchase)
_BUYS, _SELLS, _BOTH = r"(?:(?:an)?kauf|kaeufe|erwerb|anschaffung)", r"(?:verkauf|verkaeufe|veraeusserung)", r"(?: ?[/&+,] ?| und | u\. ?)"
_BUY_SELL = re.compile(r"(?:(?:%s|an-)%s%s|%s%s%s)( \d{2,4}| \([^()]*\))?" % (_BUYS, _BOTH, _SELLS, _SELLS, _BOTH, _BUYS))


def _one_purchase(low: str) -> str:
    """A folded path, a level that names buying and selling both read as "kauf"."""
    if "kauf" not in low and "verae" not in low:
        return low
    return " / ".join("kauf" + (m.group(1) or "") if m else p for p in low.split(" / ") for m in (_BUY_SELL.fullmatch(p),))


def _named(part: str, names: Tuple[str, ...]) -> bool:
    """A level that is one of these names, whole or with a note on it (_NAME_MORE) -- not one that names a thing or a repair."""
    return _NAMED[names].fullmatch(part) is not None and not any(w in part for w in THINGS + MENDED)


PURCHASE_COSTS_ANY = ("erschliessung",)
# building work that raises a property's value -- an extension, a conversion, a modernisation (more than its upkeep: BGB
# § 555b against § 555a), a gutting renovation -- is investing as its purchase (subsequent production costs, HGB § 255 (2)),
# into the property's account: what it adds to the value is in the property's value, not in its costs. Repairs and upkeep
# ("Instandhaltung", "Reparatur", "Renovierung", "Sanierung" alone) stay costs. "Anbau", "Ausbau", "Umbau", "Neubau",
# "Aufstockung", "Investition" only where the path names a building or the category lies in a property's ("Breitbandausbau",
# "Kapitalaufstockung" and "Sparen & Anlegen / Investitionen" are none); never what a tenant pays for it, a grant, a tax
# deduction ("Investitionsabzugsbetrag"), advice or its loan.
IMPROVEMENT = ("modernisier", "kernsanier", "komplettsanier", "generalsanier", "vollsanier", "herstellungsaufwand", "nachtraegliche herstellung")
IMPROVEMENT_BUILDING = ("anbau", "ausbau", "umbau", "neubau", "aufstockung", "erweiterungsbau", "wintergarten", "investition")
# what names both, or only that money was put into it -- the price as well as building work: what each payment was for is in its text
# (depreciation.said; purchase_mixed)
INVESTED = "investition"
IMPROVEMENT_NOT = ("umlage", "zuschlag", "mieterhoeh", "zuschuss", "zulage", "abzug", "foerder", "berat", "versicher", "kaution", "rueckbau", "gebuehr")
_NAME_NOTES = re.compile(r" \(([^()]*)\)$")
_BUILDING = re.compile(r"immobil|vermiet|objekt|grundstueck|eigentumswohnung|eigenheim|gebaeude|wohnung|wohnen|(?<![a-z])haus(?!halt|rat)")
# what an investment pays out, named by the category itself below the investment's own ("Beteiligungen / Muster GmbH /
# Ausschüttung", "Depot / Dividenden"): investment income -- the path's "Beteiligung" or "Depot" names the purchase (saving), and
# proposed that for the distribution too. Only as the end of a word ("Sonderausschüttung", "Dividenden 2026" -- "Dividendenaktien"
# is a purchase, "Ausschüttungsgebühr" a fee) and where the name itself says nothing else first
PAID_OUT = re.compile(r"(ausschuettung(en)?|dividenden?|gewinnanteile?|gewinnauszahlung(en)?)(?![a-z])")


INCOME_NAMES = {"einnahmen", "einkuenfte", "einkommen", "ertraege", "erloese", "income", "revenue", "revenues", "earnings"}
SIDE_NAMES = INCOME_NAMES | {"ausgaben", "kosten", "aufwendungen", "aufwand", "expenses", "costs"}


def said_level(path: str, area: str) -> str:
    """The first level of a category that says what a payment was for -- not whose it is (a tree of its own per area: "Muster GmbH /
    Ausgaben / Buchhaltung") nor which way the money went: "Buchhaltung"."""
    parts = path.split(" / ")
    words = lambda s: set(re.findall("[a-z0-9]+", fold_text(s))) - {"gbr", "gmbh", "ug", "kg", "ohg", "ag", "co", "mbh", "ev", "eg", "se"}
    whose = words(area)
    for i, p in enumerate(parts[:-1]):
        if not (fold_text(p).strip() in SIDE_NAMES or (i == 0 and whose and words(p) == whose)):
            return p
    return parts[-1]


def deposit_category(path: str) -> bool:
    """A category for a rent deposit ("Kaution") -- held for the tenant, or paid to a landlord: money owed back, neither rent
    nor a cost. Not its insurance or its interest."""
    low = fold_text(path)
    return "kaution" in low and not any(w in low for w in ("versicher", "zins", "buergschaft"))


def below(path: str, branch: str) -> Optional[str]:
    """The levels of a category below an investment's branch: "" for the branch itself, None where it does not lie in it."""
    if not branch:
        return None
    return "" if path == branch else path[len(branch) + 3:] if path.startswith(branch + " / ") else None


def purchase_kind(path: str, in_property: Union[bool, str] = False) -> str:
    """"price" (the purchase of an investment -- and, by its sign, its sale in the same category), "costs" (what buying it
    cost: notary, land transfer tax), "sale" (its sale: SALE_NAMES -- what came in is its price, what went out what selling it
    cost), "sale_costs" (what selling it cost: agent, notary of the sale), "improvement" (building work that raises its value:
    IMPROVEMENT) or "" -- by the category's words. Every kind but "" is an investment, whichever way its money went.
    in_property: the category lies in a property's category (it names the building) -- given as that category (the branch),
    only the levels below it are read: what the levels above say (a group "Immobilien & Beteiligungen", the name of a GbR, of
    the street) says nothing about what a payment was for."""
    if isinstance(in_property, str) and in_property:
        rel = below(path, in_property)
        if rel is not None:
            return _purchase_kind(rel, True) if rel else ""
    return _purchase_kind(path, bool(in_property))


@lru_cache(maxsize=8192)            # (asked for every booking of a report, of a few hundred categories)
def _purchase_kind(path: str, in_property: bool) -> str:
    low = _one_purchase(fold_text(path))
    if any(w in low for w in PURCHASE_NOT):
        return ""
    if any(w in low for w in PURCHASE_COSTS + PURCHASE_COSTS_ANY):
        return "costs"
    parts = low.split(" / ")
    of = lambda i: in_property or any(w in " / ".join(parts[:i]) for w in PURCHASE_OF)   # (the levels above the i-th name what was bought)
    # (a level below the i-th names a cost, or a note on its own name: "Kauf (Notar)" -- not the notary's account the price goes to)
    costly = lambda i: any(w in p for p in parts[i + 1:] + _NAME_NOTES.findall(parts[i]) for w in COST_PARTS if "anderkonto" not in p)
    works = lambda p: not any(w in p for w in IMPROVEMENT_NOT) and any(w in p for w in IMPROVEMENT + IMPROVEMENT_BUILDING)
    if any(w in low for w in SALE_COSTS) or (of(len(parts)) and any(w in low for w in SALE_COSTS_OF)):
        return "sale_costs"
    sold = next((i for i, p in enumerate(parts) if any(w in p for w in SALE_OF) or (_named(p, SALE_NAMES) and (i or in_property) and of(i))), None)
    if sold is not None:
        return "sale_costs" if costly(sold) else "sale"
    bought = next((i for i, p in enumerate(parts) if any(w in p for w in PURCHASE_PRICE) or (_named(p, PURCHASE_NAMES) and (i or in_property) and of(i)
                    and not (p.startswith("anschaffung") and any(w in q for q in parts[i + 1:] for w in THINGS + MENDED)))), None)
    if bought is not None:                         # (below it building work of its own: "Kaufpreis & Investitionen / Modernisierung")
        return "costs" if costly(bought) else "improvement" if any(works(p) for p in parts[bought + 1:]) else "price"
    if not any(w in low for w in IMPROVEMENT_NOT) and (
            any(w in low for w in IMPROVEMENT) or ("energetisch" in low and "sanier" in low)
            or ((in_property or _BUILDING.search(low)) and any(w in low for w in IMPROVEMENT_BUILDING))):
        put = next((i for i, p in enumerate(parts) if INVESTED in p), None)
        return "costs" if put is not None and costly(put) and not any(works(p) for p in parts[put + 1:]) else "improvement"
    return ""


@lru_cache(maxsize=8192, typed=True)
def purchase_mixed(path: str, branch: Union[bool, str]) -> bool:
    """A category for all that is put into a property -- its price as well as building work ("Kaufpreis & Investitionen", "Kauf &
    Ausbau", "Investitionen" alone): what a payment there was for, the category does not say. branch: as purchase_kind."""
    if purchase_kind(path, branch) not in ("price", "improvement"):
        return False
    rel = below(path, branch) if isinstance(branch, str) and branch else path
    parts = [p for p in _one_purchase(fold_text(rel or "")).split(" / ") if re.search("[a-z]", p)]       # (a year alone below it says nothing more)
    last = parts[-1] if parts else ""
    buys = any(w in last for w in PURCHASE_PRICE) or _named(last, PURCHASE_NAMES)
    works = any(w in last for w in IMPROVEMENT + IMPROVEMENT_BUILDING + ("sanier", "renovier"))
    return buys and works or (INVESTED in last and not any(w in last for w in IMPROVEMENT))


# A change in value by its name: in an account that is no bank account such a category says that nothing was paid -- the account is
# only worth more or less ("Wertanpassung", "Neubewertung", "Abschreibung"). It counted as income or an expense there, below a
# property as its rent. Not what an appraisal costs.
VALUE_CHANGE = re.compile(
    r"wert(anpass|aender|veraender|entwick|steiger|zuwachs|zuwaechs|minder|verlust|verfall|gewinn|berichtig|korrektur|fortschreib|aufhol|zuschreib|erhoeh|schwank)"
    r"|(neu|um|auf|ab|be)wert(ung|en)|zuschreib|abschreib|(markt|verkehrs|zeit|buch|immobilien|objekt|haus|wohnungs|grundstuecks|firmen|unternehmens"
    r"|beteiligungs|anteils|depot|kurs)wert|kurs(gewinn|verlust|aender|entwickl|schwank)|buch(gewinn|verlust)|unrealisiert|nicht realisiert"
    r"|stille reserve|(?<![a-z])(afa|werte?)(?![a-z])")
VALUE_CHANGE_NOT = ("gutachten", "kosten", "gebuehr", "berat", "honorar", "erstattung")


@lru_cache(maxsize=8192)
def value_change(path: str) -> bool:
    """A category that names a change in value (VALUE_CHANGE)."""
    low = fold_text(path)
    return VALUE_CHANGE.search(low) is not None and not any(w in low for w in VALUE_CHANGE_NOT)


POSITION_CONTEXT = [(("vermiet", "immobil", "objekt", "mieterloes", "pachterloes"), "rental", "property_costs")]
# what a home of your own costs, booked below "Wohnen": housing -- "Hausgeld" and "Grundsteuer" alone name a rented property's costs
HOME_COSTS = ("hausgeld", "instandhalt", "reparatur", "hausverwalt", "grundsteuer")
# a position may be (a company's, a person's): "Verkauf" is revenue in a company, privately selling used things (other income)
POSITION_HINTS = [
    # paid for others and paid back (e.g. fuel for your company) -- both in one category: it cancels out; before "erstattung"
    (("auslage", "verauslag", "durchlaufend"), "advances", "advances"),
    (("steuerberat", "beratung", "notar", "anwalt", "kontofuehr", "gebuehr", "bankgeb", "buchhalt", "buchfuehr", "geldverkehr"), "other_income", "administration"),
    # furnishings and household appliances are no housing costs (rent, utilities) but household goods -- a company's: an
    # investment (as the recommended categories say); after the fees above ("Einrichtungsgebühr"), before "wohnung" and "miete"
    (("einricht", "ausstatt", "moebel", "mobiliar", "haushaltsger", "haushaltsgeraet"), "refunds", ("saving", "living")),
    # a company's: fixed assets are an investment; travel, entertaining, office supplies, postage and advertising run the business
    # (before "material" below: "Büromaterial" is no purchase of goods)
    (("anlagevermoeg", "sachanlage"), "refunds", ("saving", "other_expenses")),
    (("reisekost", "bewirtung"), "refunds", ("operations", "leisure")),
    (("buerobedarf", "bueromaterial", "porto", "werbekost", "werbemittel", "werbematerial", "geringwertig"), "refunds", ("operations", "other_expenses")),
    (("wareneinkauf", "waren", "lieferant", "material", "fremdleist", "subunternehm"), "refunds", "goods"),
    (("personal", "loehne", "sozialversicher", "sozialabgab", "lohnneben"), "refunds", "staff"),
    (("umsatzerl", "kasseneinnahm"), "revenue", "other_expenses"),
    (("erloes", "verkauf", "verkaeuf", "kleinanzeig", "ebay", "vinted", "flohmarkt"), ("revenue", "other_income"), "other_expenses"),
    # "Betriebskosten" of a home (heating, water, refuse -- BetrKV) are housing; a business's run it
    (("betriebskost",), "refunds", ("operations", "housing")),
    (("betriebsbedarf", "marketing", "werbung", "software", "it-kost"), "refunds", "operations"),
    (("ladenmiete", "raumkost", "geschaeftsmiete", "gewerbemiete"), "rental", "housing"),
    (("hausgeld", "instandhalt", "reparatur", "hausverwalt", "grundsteuer"), "refunds", "property_costs"),
    (("umsatzsteuer", "vorsteuer", "ust"), "vat", "vat"),
    (("finanzamt", "steuer", "solidarit"), "refunds", "taxes"),
    (("mieteink", "pachteink"), "rental", "property_costs"),
    (("kapitaleink",), "capital_income", "other_expenses"),
    # pensions and public benefits (a company: grants and subsidies) -- before work income: "Ruhegehalt", "Arbeitslosengeld"
    (("rente", "pension", "ruhegehalt", "versorgungsbez", "kindergeld", "elterngeld", "arbeitslosengeld", "buergergeld", "krankengeld",
      "pflegegeld", "mutterschaftsgeld", "bafoeg", "sozialleistung", "sozialhilfe", "grundsicherung", "kurzarbeit", "zuschuss", "zuschuesse",
      "foerdermittel", "foerderung", "subvention"), "benefits", "other_expenses"),
    (("gehalt", "gehaelt", "lohn", "loehn", "tantieme", "bonus", "gratifikation", "verguetung", "honorar", "arbeit", "minijob", "nebenjob",
      "aushilfe", "werkstudent", "nebeneink", "nebenverdienst", "nebentaetig"), "work_income", "staff"),
    (("dividend", "kapitalertr", "ausschuett", "gewinnanteil", "gewinnauszahl"), "capital_income", "partners"),
    (("mieteinnahm", "pacht"), "rental", "property_costs"),
    (("erstattung", "rueckzahlung", "gutschrift", "cashback"), "refunds", "other_expenses"),
    (("geldautomat", "bargeld", "barabhebung", "abhebung"), "other_income", "other_expenses"),
    (("versicherung", "berufsunfaehig", "haftpflicht", "rechtsschutz"), "refunds", "insurance"),
    (("miete",), "rental", "housing"),
    # telephone and internet: at home part of housing, in a company of running it (as the estimate for a booking says)
    (("internet", "telefon", "mobilfunk", "handy", "kommunikation"), "refunds", ("operations", "housing")),
    (("nebenkost", "strom", "energie", "wasser", "heiz", "rundfunk", "wohnen", "wohnung", "handwerker", "renovier"),
     "refunds", "housing"),
    # eating and drinking -- at home or out -- is living, so "Lebensmittel & Restaurant" has one place; a pet's vet too (before "arzt")
    (("lebensmittel", "supermarkt", "einkauf", "drogerie", "kleidung", "haushalt", "lebenshalt", "restaurant", "gastro", "kantine",
      "lieferdienst", "getraenk", "friseur", "kosmetik", "koerperpflege", "haustier", "tierbedarf", "tierarzt", "elektronik"), "refunds", "living"),
    (("auto", "kfz", "tank", "benzin", "mobilit", "bahn", "oepnv", "taxi", "parken", "fahrrad", "verkehr", "maut", "transport", "fahrzeugkost"),
     "refunds", "mobility"),
    (("gesundheit", "arzt", "apotheke", "medizin", "zahn", "kranken", "therapie", "brille", "optiker", "physio", "pflegeheim", "pflegedienst"),
     "refunds", "health"),
    (("freizeit", "urlaub", "ferien", "reise", "kultur", "sport", "hobby", "abo", "streaming", "kino", "konzert", "hotel", "flug", "sauna",
      "wellness", "fitness", "therme", "schwimmbad", "vereinsbeitr", "event", "veranstaltung", "unterhaltung", "buecher", "zeitung", "zeitschrift",
      "musik"), "refunds", "leisure"),
    (("bildung", "schule", "schulung", "studium", "studienge", "kita", "kindergarten", "kinderbetreuung", "tagesmutter", "nachhilfe", "seminar"),
     "refunds", "education"),
    # support (maintenance, pocket money), gifts, inheritances, donations -- the taxes on them are taxes (above)
    (("spende", "geschenk", "taschengeld", "schenkung", "erbschaft", "unterhaltszahl", "unterhaltsvorschuss", "kindesunterhalt",
      "ehegattenunterhalt", "trennungsunterhalt"), "gifts_in", "donations"),
]
_word_rx = {}


def _has(words, text: str, start: bool = False) -> bool:
    for w in words:
        if start or len(w) <= 3:
            rx = _word_rx.get(w) or _word_rx.setdefault(w, re.compile(r"(?<![a-z])" + re.escape(w)))
            if rx.search(text):
                return True
        elif w in text:
            return True
    return False


# a booking without a category: (field "name" or "text" = name, purpose and booking text, words) -> (position when money comes
# in, goes out) for a person and for a company. None: no estimate from this entry (the next one may have one); "": no estimate
# at all (e.g. a loan rate mixes repayment and interest). Learned patterns of your categories come first (see classify).
TX_HINTS = [
    ("text", r"tilgung|annuitaet|darlehensrate|kreditrate|\brate\b", ("", ""), ("", "")),
    ("text", r"ausschuettung|dividend|ertragsgutschrift|gewinnanteil|gewinnauszahlung", ("capital_income", ""), ("capital_income", "")),
    ("text", r"\bzins|sollzins|habenzins|zinsabschluss|kupon", ("capital_income", "loan_interest"), ("capital_income", "loan_interest")),
    ("name", r"deutsche rentenversicherung", ("benefits", "insurance"), ("", "staff")),       # money from it: a pension
    ("name", r"familienkasse|elterngeldstelle|jobcenter|bundesagentur fuer arbeit|bafoeg", ("benefits", None), ("benefits", None)),
    ("name", r"\baok\b|techniker krankenkasse|barmer|\bdak\b|\bikk\b|\bbkk\b|knappschaft|minijob|berufsgenossenschaft|krankenkasse|rentenversicherung",
     ("refunds", "insurance"), ("refunds", "staff")),
    ("text", r"\blohn\b|\bgehalt|lohn/gehalt|\bloehne\b|entgeltabrechnung|bezuege|\bverguetung", ("work_income", None), (None, "staff")),
    ("text", r"bareinzahlung|kartenumsa|kartenzahlung|nexi\b|concardis|adyen|sumup|payone|worldline|elavon|ec-cash|girocard|kassenabrechnung", (None, None), ("revenue", None)),
    ("name", r"steuerberat|rechtsanwalt|notar|kanzlei|wirtschaftspruef|datev|amtsgericht|handelsregister|bundesanzeiger|\bihk\b", (None, "administration"), (None, "administration")),
    ("text", r"hausgeld|wohngeld|instandhaltungsruecklage|hausverwaltung", ("refunds", "housing"), ("refunds", "property_costs")),
    ("text", r"\bmiete\b|mietzahlung|kaltmiete|warmmiete|\bpacht\b|nebenkosten", ("rental", "housing"), ("rental", "housing")),
    ("name", r"stadtwerke|vattenfall|e\.on|\beon\b|\benbw\b|naturstrom|lichtblick|polarstern|\bstrom|fernwaerme", ("refunds", "housing"), ("refunds", "housing")),
    ("name", r"telekom|vodafone|telefonica|\bo2\b|1&1|congstar|m-net|rundfunk|beitragsservice", ("refunds", "housing"), ("refunds", "operations")),
    ("text", r"kontofuehrung|kontoentgelt|gebuehr|kartenpreis|kontopreis|kontomodell", (None, "administration"), (None, "administration")),
    ("name", r"versicherung|allianz|\bhuk\b|\bergo\b|\baxa\b|generali|signal iduna|debeka|\bhdi\b|\bwwk\b|\blvm\b|\bdevk\b|gothaer|provinzial",
     ("refunds", "insurance"), ("refunds", "insurance")),
    ("text", r"spende|unicef|aerzte ohne grenzen|\bwwf\b|greenpeace|albert schweitzer", (None, "donations"), (None, "donations")),
    ("name", r"\brewe\b|\bedeka\b|\baldi\b|\blidl\b|\bpenny\b|kaufland|denns|alnatura|\bdm\b|dm-drogerie|rossmann|amazon|zalando|\bikea\b|restaurant|lieferando|\bwolt\b",
     ("refunds", "living"), (None, None)),
    ("name", r"deutsche bahn|\bdb vertrieb|\bmvg\b|\bmvv\b|\baral\b|\bshell\b|\besso\b|totalenergies|tankstelle|\bsixt\b|share now|\buber\b|flixbus|lufthansa|parkhaus|\bapcoa\b|\badac\b",
     ("refunds", "mobility"), (None, "operations")),
    ("name", r"apotheke|zahnarzt|\barzt|arztpraxis|klinik|krankenhaus|physiotherap|fielmann", ("refunds", "health"), (None, None)),
    ("name", r"netflix|spotify|disney|apple\.com|itunes|google play|eventim|airbnb|booking\.com|\bhotel|\bkino",
     ("refunds", "leisure"), (None, None)),
]
_TX_HINTS = [(f, re.compile(rx), pp, pc) for f, rx, pp, pc in TX_HINTS]
# the tax office: wage tax is part of staff costs (a company), VAT a position of its own, the rest taxes (or a refund)
_TAX_OFFICE = re.compile(r"finanzamt|steuerkasse|bundeskasse|stadtkasse|gemeindekasse")
_WAGE_TAX = re.compile(r"lohnsteuer|\blst\b|lohnst")
_VAT = re.compile(r"umsatzsteuer|\bums\.? ?st\b|\bumsatzst\b|\bust\b|ustva|ust-va|ust-vz|ust-voranmeldung|vorsteuer")


def pays_vat(category: str, name: str, text: str) -> bool:
    """Whether a payment is one of VAT to the tax office: its category says so, or it goes there and its text does -- not every bill
    "incl. VAT"."""
    return bool(_VAT.search(fold_text(category)) or (_TAX_OFFICE.search(fold_text(name)) and _VAT.search(fold_text(text))))


_ANY_TAX = re.compile(r"steuer(?!berat)|\bfa\b")


def may_pay_tax(category: str, name: str) -> bool:
    """Whether a payment as high as a tax can be it although its text does not say so: it has no category yet, or its category
    or payee names a tax or the tax office -- not a bill or a loan's rate that happens to be as high."""
    cat, who = fold_text(category), fold_text(name)
    return not cat.strip() or any(rx.search(x) for rx in (_ANY_TAX, _TAX_OFFICE) for x in (cat, who))


# A booking that moves money into or out of an account with balances only (a depot, a fixed deposit, a P2P account), by what
# it says -- folded text of name, purpose and booking text (checked against real-looking texts: tests, MovesAreRecognised).
# Kinds, each with the accounts it may mean:
#   securities  a trade said outright (Wertpapierkauf, WP-Kauf, buy trade, Sparplan, Fondskauf, Depotübertrag) -- or an ISIN
#               or WKN beside a word of buying or selling: that only at the booking's own bank (_TRADE_WEAK; a reference
#               number looks like an ISIN, and "Kauf 2 Stück" is bread as well)
#   term        a fixed deposit (Festgeld, Termingeld, Sparbrief)
# _TRADE_NEVER: what such an account pays or costs, or what is no trade at all -- income, an expense, a loan, a contract of
# its own; it wins over every word. _TRADE_PAYS: income words that only count where no trade is said outright ("Sparplan ...
# High Dividend ...", "Wertpapierkauf inkl. Stückzinsen" are trades).
_TRADE_SURE = re.compile(r"wertpapier(?:kauf|verkauf|abrechnung|sparplan)|wertp\.? ?abrechn|\bwp[- ]?(?:kauf|verkauf|abrechnung)|\b(?:buy|sell) trade\b|savings ?plan"
                         r"|\bsparplan|fonds(?:kauf|verkauf|sparplan)|effekten(?:kauf|verkauf)|depotuebertrag|\buebertrag\b.*\bdepot"
                         r"|\b(?:kauf|verkauf)\b.*\b(?:aktien?|etfs?|fondsanteile?)\b|\b(?:aktien?|etfs?|fondsanteile?)\b.*\b(?:kauf|verkauf)\b")
_TRADE_TERM = re.compile(r"festgeld|termingeld|festanlage|sparbrief")
_TRADE_ISIN = re.compile(r"\b(?:de|us|ie|lu|fr|nl|gb|ch|at|ca|jp|se|dk|fi|es|it|be|au|ky|bm|je|gg|li|xs)[a-z0-9]{9}[0-9]\b|\bisin\b|\bwkn\b")
_TRADE_WEAK = re.compile(r"\b(?:kauf|verkauf|buy|sell|trade|zeichnung|stk|stueck|quantity)\b")
_TRADE_NEVER = re.compile(r"storno|entgelt|gebuehr|depotfuehrung|depotpreis|\brechnung\b|vorabpauschale|ertragsgutschrift|\bertr\.|ertraegnis|wertpapierertrag|fondsertrag"
                          r"|dividendengutschrift|coupon|kupon|thesaur|kredit|lombard|bauspar|riester|\bvl\b|vermoegenswirksam|tagesgeld|gehalt|\blohn\b|erstattung")
_TRADE_PAYS = re.compile(r"\bdividenden?\b|\bzinsen?\b|zinsgutschrift|habenzins|ausschuettung|\bsteuer")
_TERM_MOVE = re.compile(r"anlage|einzahlung|auszahlung|rueckzahlung|faellig|prolong")


def said_move(text: str) -> Tuple[str, bool]:
    """(kind, weak) of the move a booking's folded text says: "securities", "term" or "" (none); weak: only for an account
    at the booking's own bank."""
    if _TRADE_NEVER.search(text):
        return "", False
    if _TRADE_SURE.search(text):
        return "securities", False
    if _TRADE_TERM.search(text) and (_TERM_MOVE.search(text) or not _TRADE_PAYS.search(text)):
        return "term", False
    if not _TRADE_PAYS.search(text) and _TRADE_WEAK.search(text) and _TRADE_ISIN.search(text):
        return "securities", True
    return "", False


_NAME_GENERIC = {"bank", "gmbh", "depot", "konto", "sparkasse", "volksbank", "capital", "invest", "verrechnungskonto", "wertpapiere"}


_LOAN_GENERIC = {"darlehen", "darlehenskonto", "kredit", "kreditkonto", "ratenkredit", "hypothek", "finanzierung", "baufinanzierung", "immobiliendarlehen", "annuitätendarlehen", "loan", "mortgage"}
_RATE_SAID = re.compile(r"darlehen|annuit|tilgung|kreditrate|kreditvertrag|hypothek|baufinanz|\bloan\b|\bmortgage")   # a payment that says it is a loan's rate


def name_words(text: str) -> Set[str]:
    """The words of a name that tell it apart (four letters or more, no "Bank", "Depot" ...)."""
    return {w for w in re.sub(r"[^\wäöüß]+", " ", (text or "").lower()).split() if len(w) >= 4 and w not in _NAME_GENERIC}


def fold_text(s: str) -> str:
    low = (s or "").lower()
    return low if low.isascii() else low.replace("ä", "ae").replace("ö", "oe").replace("ü", "ue").replace("ß", "ss")


# words that name a property (its street, its place) -- not the common words every rental category or booking has
PROPERTY_STOP = {"wohnung", "wohnungen", "haus", "immobilie", "immobilien", "objekt", "objekte", "vermietung", "miete", "mieten", "kosten",
                 "gbr", "egbr", "gmbh", "strasse", "einnahmen", "ausgaben", "privat", "eigentum", "eigentumswohnung", "grundstueck",
                 "garage", "stellplatz", "ferienwohnung", "buero", "laden", "gewerbe", "halle", "lager", "zimmer", "januar", "februar",
                 "maerz", "april", "juni", "juli", "august", "september", "oktober", "november", "dezember", "nebenkosten", "kaltmiete",
                 "warmmiete", "mieter", "mieterin", "dauerauftrag", "ueberweisung", "gutschrift", "lastschrift", "sepa", "vorauszahlung"}
PROPERTY_CONTEXT = ("vermiet", "immobil", "objekt", "miete")


def property_marks(text: str) -> Tuple[Set[str], Set[str]]:
    """(words of at least four letters, numbers) that may name a property."""
    toks = re.findall(r"[a-z0-9]+", fold_text(text))
    return ({w for w in toks if len(w) >= 4 and not w.isdigit() and w not in PROPERTY_STOP}, {w for w in toks if w.isdigit() and len(w) <= 3})


def marks_fit(prop: Tuple[Set[str], Set[str]], other: Tuple[Set[str], Set[str]]) -> bool:
    """A word of the property's name is in the other text -- and where both carry numbers (house numbers), one agrees."""
    return bool(prop[0] & other[0]) and (not prop[1] or not other[1] or bool(prop[1] & other[1]))


def guess_position(t: Tx, company: bool, by_name: bool = True) -> Optional[str]:
    """Kontor's estimate for a booking without a category, by the words in its name, purpose and booking text (or None).
    by_name=False: the name says nothing (the other side is one of your own areas) -- purpose and booking text only."""
    name = fold_text(t.name) if by_name else ""
    text = name + " " + fold_text(t.purpose + " " + t.booking_text)
    if _TAX_OFFICE.search(name):
        if _WAGE_TAX.search(text):
            return "staff" if company and t.amount < 0 else ("refunds" if t.amount > 0 else "taxes")
        if _VAT.search(text):
            return "vat"
        return "refunds" if t.amount > 0 else "taxes"
    for field, rx, pp, pc in _TX_HINTS:
        if rx.search(name if field == "name" else text):
            pos = (pc if company else pp)[0 if t.amount > 0 else 1]
            if pos is not None:
                return pos or None
    return None


def propose_position(path: str, income: bool, company: bool = False, form: str = "", in_property: Union[bool, str] = False) -> str:
    """Kontor's proposal for a category (by its words); income: its money mostly comes in; company: in a company's area;
    form: the area's legal form as you set it; in_property: the category lies in a property's (given as that category: only
    the levels below it are read, see _words_position; True: one of its categories side by side, read whole -- what its words do not
    say is its rent or its costs all the same)."""
    return recognised_position(path, income, company, form, in_property) or \
        (("rental" if income else "property_costs") if in_property else "other_income" if income else "other_expenses")


@lru_cache(maxsize=8192)                     # by its words alone: asked for every category of every area at each report
def recognised_position(path: str, income: bool, company: bool = False, form: str = "", in_property: Union[bool, str] = False) -> Optional[str]:
    """The position a category's words name -- None when none of them is known (then it is "other" income or expenses).
    company: in a company's area (a hint may name one position for a company, another for a person); form: its legal form as
    you set it (a partnership's income tax is its partners' -- money they take out); a position the form cannot have
    (FORM_ONLY: "Personal" of a person) is "other" income or expenses there. in_property: the category lies in a property's."""
    pos = _words_position(path, income, company, form, in_property)
    if pos and not fits(pos, form, company):
        return "other_income" if income else "other_expenses"
    return pos


def _words_position(path: str, income: bool, company: bool, form: str, in_property: Union[bool, str]) -> Optional[str]:
    # Below a property's category (its branch, linked on its page) only the levels below it say what a payment was for -- the
    # levels above are only where you keep it ("Immobilien & Beteiligungen", the GbR's name: "Beteiligungen" made its rent
    # saving, "Vermietung" its VAT rent; user, 2026-12-18: "konzeptionell passendes Gerüst"). The branch itself, and a level
    # below it that names nothing known, is its rent or its costs (by the booking, see classify.property_row).
    if isinstance(in_property, str) and in_property:
        rel = below(path, in_property)
        if rel is not None:
            pos = _words_position(rel, income, company, form, True) if rel else None
            return pos or ("rental" if income else "property_costs")
    if form in PARTNERSHIPS and partner_tax(path):
        return "partners"
    low = _RENT_ZINS.sub(r"\1e", fold_text(path))      # ("Mietzins", "Pachtzins": the rent -- no interest)
    name = low.split(" / ")[-1]
    low_l = _RENT_ZINS.sub(r"\1e", fold_text(legacy_cat(path)))                # read as before 3.13.19 (every slash a level) first: the same proposals
    name_l = low_l.split(" / ")[-1]
    texts = list(dict.fromkeys((name_l, low_l, name, low)))
    # buying or selling an investment is saving whichever way its money went (a property sold for more than it cost: its
    # category's sum is above zero, and it counted -- purchase and sale -- as the property's rent; user, 2026-12-18); building work
    # whose money mostly came in is none
    buy = purchase_kind(path, in_property)
    if buy and (not income or buy != "improvement"):
        return "saving"
    if deposit_category(path):
        # received for a property you let: a debt (taken up, paid back) -- best kept in an account of its own; paid as a
        # tenant: money you get back (saving). Never rent, never housing costs (user, 2026-11-25).
        return "repayment" if income or in_property or any(_has(words, low) for words, _, _ in POSITION_CONTEXT) else "saving"
    if participation_income(low):
        return "capital_income" if income else "partners"
    def first(text: str) -> Optional[str]:
        for words, pin, pout, start in POSITION_FIRST:
            if pin != "capital_income" and any(w in text for w in FIRST_NOT):
                continue
            if _has(words, text, start):
                return pin if income else pout
        return None
    own = list(dict.fromkeys((name_l, name)))
    if not any(first(n) for n in own) and any(PAID_OUT.search(n) for n in own):
        return "capital_income" if income else "partners"
    for text in texts:
        pos = first(text)
        if pos:
            return pos
    for text in dict.fromkeys((low_l, low)):
        for words, pin, pout in POSITION_CONTEXT:
            if _has(words, text):
                return pin if income else pout
    if not company and not income and "wohnen" in low and _has(HOME_COSTS, low):
        return "housing"
    for text in texts:
        for words, pin, pout in POSITION_HINTS:
            if _has(words, text):
                pos = pin if income else pout
                return (pos[0] if company else pos[1]) if isinstance(pos, tuple) else pos
    # "Einkommen" names work income only as the category's own name (its subcategories -- child benefit, pension -- are no
    # salary) and as a word of its own ("Hereinkommende Zahlungen" is none)
    if income and any(_has(("einkommen",), n, True) for n in dict.fromkeys((name_l, name))):
        return "work_income"
    # "Unterhalt" as a word of its own in the category's name is support paid or received ("Unterhaltung" is leisure, above)
    if any(_UNTERHALT.search(n) for n in dict.fromkeys((name_l, name))):
        return "gifts_in" if income else "donations"
    return None


_UNTERHALT = re.compile(r"(?<![a-z])unterhalts?(?![a-z])")


def participation_income(low: str) -> bool:
    """Income from participations as a company's accounts name it -- "Erträge aus Beteiligungen" (HGB § 275 (2) no. 9, DATEV),
    "Beteiligungserträge", "Erträge / Beteiligungen": investment income, not saving's "Beteiligung" (a share bought or sold).
    "Ertrag" only at the start of a word ("Beteiligungsvertrag" is none). low: the folded path."""
    return "beteiligungsertr" in low or ("beteiligung" in low and _has(("ertrag", "ertraeg"), low, True))


def category_totals(ledger: Ledger, accounts: Optional[Set[str]] = None, roles: Optional[Dict[str, str]] = None) -> Dict[str, float]:
    """Sum per category over all booked transactions (whether its money mostly comes in or goes out). accounts: only those of
    an area -- "Gehalt" is income for you and an expense for your company. roles: given, the bookings in an asset's account count
    only where the category has no others -- the other side of a distribution, written there with its category, made nothing of
    what came in, and it was read as money going out. Nor, on an account of what you owe, what goes the other way than the first
    booking of the category there: a cost a partner paid, given back to him under its own category, is a cost all the same --
    also on a partner's account that shows a claim, before any asset's."""
    out: Dict[str, float] = defaultdict(float)
    held: Dict[str, float] = defaultdict(float)
    partners = shareholder_ids(ledger, roles) if roles else set()
    claims: Dict[str, float] = defaultdict(float)
    owed: Dict[Tuple[str, str], List[Tuple[date, int, float]]] = defaultdict(list)
    for t in ledger.txs:
        if t.booked and t.category_path and (accounts is None or t.account_uuid in accounts):
            role, cat = roles.get(t.account_uuid) if roles else None, norm_cat(t.category_path)
            if role in ("liabilities", "receivables") or (role in ASSET_LIKE and t.account_uuid in partners):
                owed[(t.account_uuid, cat)].append((t.booking_date, t.id, t.amount))
            else:
                (held if role in ASSET_LIKE else out)[cat] += t.amount
    for (u, cat), lst in owed.items():
        first = min(lst)[2]
        (claims if roles.get(u) in ASSET_LIKE else out)[cat] += sum(a for _, _, a in lst if a * first > 0)
    return {**held, **claims, **out}


def position_of(path: str, config: dict, totals: Dict[str, float], company: bool = False, form: str = "",
                in_property: Union[bool, str] = False, stakes: Optional[Iterable[str]] = None) -> Tuple[str, bool]:
    """(position, yours) of a category: what you chose for it or for a group it lies in (Kategorien ->
    Cashflow-Positionen; whose choice counts: ruling), otherwise Kontor's proposal (company: for a company's area; form: its legal form; in_property: the
    category lies in a property's -- given as that category, its branch). Your choice counts where the area's form can have it
    (FORM_ONLY) -- elsewhere the proposal: "Gehalt" chosen as work income is staff in your company's accounts. Below a
    property's branch a choice of income or expenses made for the branch or above it is the default for its levels, not for the
    ones whose names say more (STRUCTURAL: its purchase and sale, its loan, its VAT, money of its partners) -- "Vermietung" chosen
    as rent never makes its purchase price rent. The same one level down: income or expenses chosen for a folder in the branch
    (a position, no finer purpose) hold for all in it but the levels that name such a thing (says_itself) -- "Ausgaben" chosen as
    its costs never makes the repayment of its loan a cost; those keep what they say, or what is chosen for them. The very same below
    an investment you set up (a stake, a fund), wherever it is asked: the cash flow, the tax, a payment between two areas -- and for an
    area that only paid something for another one's: apart from the choice then stands what is proposed there without one. stakes: the
    branches of the investments of the area it is asked for (None: of all) -- below them its levels say what is proposed, as below a property's."""
    mine = my_positions(config)
    income, name = totals.get(path, 0.0) > 0, called(path, config, in_property)
    rules = ruling(config)
    p = rules(path)
    if p and fits(mine[p], form, company):
        if isinstance(in_property, str) and below(path, in_property) and p != path:
            if len(p) <= len(in_property) and plain_choice(mine[p]):
                pos = propose_position(name, income, company, form, in_property)
                if pos in STRUCTURAL:
                    return pos, False
            elif len(p) > len(in_property) and rules.default(path):
                # (a folder below the branch: the levels in it, without its own name)
                return propose_position(in_property + " / " + levels_below(path, p, in_property, names_kept(config)), income, company, form, in_property), False
        elif in_property and p != path and rules.default(path):          # (below a property's category beside its own: a folder of it)
            beside = property_branch(path, further_categories(config))
            if len(p) >= len(beside):
                return propose_position(levels_below(path, p, beside, names_kept(config)), income, company, form, True), False
            pos = propose_position(name, income, company, form, True)
            if pos in STRUCTURAL:
                return pos, False
        elif not in_property and p != path and rules.default(path):      # (below an investment you set up, or a property of another area)
            b = property_branch(path, _main_branches(config)) or property_branch(path, further_categories(config))
            read = b + " / " + levels_below(path, default_from_above(path, config), b, names_kept(config))
            if path not in totals:
                income = mine[p] == "capital_income" or POS[mine[p]][0] == "income"
            stake = b in investment_branches(config) if stakes is None else b in set(stakes)
            pos = (investment_position(read, b, income, company, form) if stake else None) or propose_position(read, income, company, form)
            if pos in STRUCTURAL:
                return pos, False
        return mine[p], True
    stake = property_branch(path, stakes) if stakes and not in_property else ""
    named = investment_position(called(path, config, stake), stake, income, company, form) if stake else None
    return named or propose_position(name, income, company, form, in_property), False


# what a level below a property's branch can name besides its rent and costs: it counts apart from them (classify.place), and a
# choice of rent or costs for a level above it does not take it (position_of)
STRUCTURAL = ("saving", "repayment", "loan_interest", "vat", "partners")


def default_from_above(path: str, config: dict) -> str:
    """The folder above a category whose choice of income or expenses -- a position, no finer purpose -- is only its default
    ("": none, or the folder rules it -- ruling): the category names what it is for itself."""
    rules = ruling(config)
    p = rules(path)
    return p if p and p != path and rules.default(path) and coarse_choice(my_choices(config)[p]) else ""


def coarse_choice(choice: str) -> bool:
    """Income or a running cost chosen as a position, no finer purpose: for a folder in an investment's branch it leaves the levels
    that say what they are for to themselves (says_itself)."""
    return choice in POS and plain_choice(choice)


def says_itself(path: str, folder: str, branch: str, names: Dict[str, str]) -> bool:
    """Does a category in a folder of an investment's branch name what it is for apart from rent and costs -- its purchase or
    sale, its loan, its VAT, a deposit, money of its partners -- by the levels below the folder? Income or a running cost chosen for
    the folder is then not chosen for it."""
    under = branch + " / " + levels_below(path, folder, branch, names)
    return any(property_part(under, branch, i) for i in (True, False))


def levels_below(cat: str, folder: str, branch: str, names: Dict[str, str]) -> str:
    """The levels of a category below a folder above it (branch: the investment's both lie in, "" for none), by the names Kontor
    first read (names_kept): the folder's own name is no word of the levels in it -- "Tilgung" chosen as costs keeps what is in it."""
    first = lambda c: names[c] if c in names else (below(c, branch) if branch else c) or ""
    its, top = first(cat), first(folder)
    if branch and len(folder) <= len(branch):
        return its
    return its[len(top) + 3:] if top and its.startswith(top + " / ") else its if cat in names else cat[len(folder) + 3:]


def property_branch(cat: str, branches: Iterable[str]) -> str:
    """The most specific property's category (its branch) a category lies in -- one property's may lie below another's; ""
    for none. Read from the category upwards, level by level: as many steps as it has levels, not as there are properties."""
    end = len(cat)
    while end > 0:
        if cat[:end] in branches:
            return cat[:end]
        end = cat.rfind(" / ", 0, end + 2)                   # (+2: "A / / B" has a level break at each of its slashes)
    return ""


@lru_cache(maxsize=8192, typed=True)            # (as _purchase_kind: by the category alone, no setting changes it)
def property_part(path: str, branch: Union[bool, str], income: bool) -> str:
    """What a category in a property's branch is for, by the levels below it -- the one answer the cash flow, the actual
    figures of its calculation and the tax overview read: "buy" (its purchase or sale, building work that raises its value: an
    investment), "deposit" (owed back), "repayment", "interest", "vat" (a pass-through), "partners" (money of its partners) or
    "" (its rent and its costs). branch: the property's category (True: the path names the building, read whole)."""
    if purchase_kind(path, branch):
        return "buy"
    rel = below(path, branch) if isinstance(branch, str) and branch else path
    rel = path if rel is None else rel
    if rel and deposit_category(rel):
        return "deposit"
    pos = recognised_position(path, income, False, "", branch) if rel else None
    return {"repayment": "repayment", "loan_interest": "interest", "vat": "vat", "partners": "partners"}.get(pos or "", "")


def apart_from_property(pos: str, yours: bool, buy: str) -> bool:
    """A category below a property's branch that counts apart from its rent and costs (in its own position, still the
    property's on its page): its loan (interest, repayment), its VAT (a pass-through, paid with the area's return), money of
    its partners, its purchase and sale (buy: purchase_kind) -- and what you chose to count as saving or to leave out."""
    return pos in ("repayment", "loan_interest", "vat", "partners") or (yours and pos in ("saving", "ignore")) or (pos == "saving" and bool(buy))


def my_positions(config: dict) -> Dict[str, str]:
    """The positions you chose: category path -> position (or "umbuchung": a transfer between your own accounts) -- of a
    purpose (PURPOSES) the position it counts in."""
    return {k: PURPOSES[v][0] if v in PURPOSES else v for k, v in my_choices(config).items()}


def my_choices(config: dict) -> Dict[str, str]:
    """What you chose for a category (cashflow.positions): a position, a purpose of an investment's payment (PURPOSES) or "transfer"."""
    return {norm_cat(k): v for k, v in ((config.get("cashflow") or {}).get("positions") or {}).items()
            if (v in POS or v in PURPOSES or v == "transfer") and norm_cat(k)}


def plain_choice(choice: str) -> bool:
    """A choice of income or a running cost (a position or a purpose): for an investment's whole branch only the default of its levels.
    Not its VAT: a pass-through, counted apart (STRUCTURAL) -- chosen for a group it is chosen for all in it."""
    pos = PURPOSES[choice][0] if choice in PURPOSES else choice
    return pos not in STRUCTURAL and (pos == "capital_income" or (POS.get(pos) or ("",))[0] in ("income", "expenses"))          # (what a stake pays out: its income)


@lru_cache(maxsize=32)
def _ruling(chosen: tuple, branches: tuple, before: tuple = (), named: tuple = ()) -> Callable[[str], str]:
    mine, main, names, further = dict(chosen), set(branches), dict(before), set(named)

    @lru_cache(maxsize=None)
    def both(path: str) -> Tuple[str, bool]:
        parts = path.split(" / ")
        ups = [q for q in (" / ".join(parts[:i]) for i in range(1, len(parts) + 1)) if q in mine]
        branch = property_branch(path, main) if ups else ""
        beside = property_branch(path, further) if ups and not branch else ""          # (a property's category beside its own: a folder of it, itself no branch)

        def loose(q: str) -> bool:                       # (only the default for this category)
            if q == path or not (branch or beside):
                return False
            if beside:
                return plain_choice(mine[q]) if len(q) < len(beside) else coarse_choice(mine[q]) and says_itself(path, q, beside, names)
            return plain_choice(mine[q]) if len(q) <= len(branch) else coarse_choice(mine[q]) and says_itself(path, q, branch, names)
        q = next((q for q in ups if not loose(q)), None)
        return (q, False) if q else (ups[-1], True) if ups else ("", False)

    def of(path: str) -> str:
        return both(path)[0]
    of.default = lambda path: both(path)[1]              # type: ignore[attr-defined]
    return of


def _no_ruling(path: str) -> str:
    return ""


_no_ruling.default = lambda path: False                  # type: ignore[attr-defined]


def ruling(config: dict) -> Callable[[str], str]:
    """Whose choice counts for a category -- its own, or a group's it lies in ("": nothing chosen). A group in MoneyMoney has no
    transactions of its own: chosen for it is chosen for every category in it, over what these say themselves (kept, and theirs
    again once the group is back to each on its own) -- so the topmost one chosen. Only income or a running cost chosen for an
    investment's branch, or above it, does not rule its levels: they say what they are for (its purchase is no rent), and where they
    say nothing it is their default. One level down likewise: income or a running cost chosen for a folder in the branch -- a
    position, no finer purpose -- rules all in it but the levels that name its loan, its purchase or sale, its VAT, a deposit,
    money of its partners (says_itself; a repayment is no cost): for those it is the default their name overrides, and their own
    choice counts. .default(path): is what is named only the category's default?"""
    chosen = my_choices(config)
    return _ruling(tuple(sorted(chosen.items())), tuple(sorted(_main_branches(config))), tuple(sorted(names_kept(config).items())), tuple(sorted(further_categories(config)))) if chosen else _no_ruling


# What a payment for an investment can be for, finer than the positions it counts in (key: (position, the name it is read by)). A
# category's name only proposes one; chosen (Konten & Regeln -> Cashflow-Positionen) it holds everywhere -- cash flow, the
# investment's account, its register, the tax --, whatever the category is called and wherever it lies: every place reads the name
# through reader(), which puts the purpose's own name in place of the category's.
PURPOSES = {"rent": ("rental", "Miete"), "advances_in": ("rental", "Nebenkostenvorauszahlung"), "settle": ("rental", "Nebenkostenabrechnung"),
            "running": ("property_costs", "Laufende Kosten"), "hoa": ("property_costs", "Hausgeld"), "upkeep": ("property_costs", "Instandhaltung"), "reserve": ("property_costs", "Erhaltungsrücklage"),
            "inventory": ("property_costs", "Einbauküche"),
            "purchase_price": ("saving", "Kaufpreis"), "purchase_costs": ("saving", "Kaufnebenkosten"), "improvement": ("saving", "Modernisierung"),
            "invested": ("saving", "Kaufpreis & Investitionen"), "sale": ("saving", "Immobilienverkauf"), "sale_costs": ("saving", "Verkaufskosten Immobilie"),
            "deposit": ("repayment", "Mietkaution"), "value": ("saving", "Wertanpassung")}
# a position chosen for a category whose name says something else: the name it is read by
_READ_AS = {"vat": "Umsatzsteuer", "partners": "Gesellschafter / Einlagen", "repayment": "Tilgung", "loan_interest": "Zinsen",
            "capital_income": "Ausschüttung", "saving": "Rücklage"}      # (put aside: no purchase of its own accord)


def names_kept(config: dict) -> Dict[str, str]:
    """The categories renamed or moved in MoneyMoney (cashflow.names: core.follow_categories): category -> the name it had when Kontor
    first read it, by which it is read on (below its property's or investment's branch: its levels there)."""
    got = (config.get("cashflow") or {}).get("names")
    return got if isinstance(got, dict) else {}


def called(path: str, config: dict, branch: Union[bool, str, None] = None) -> str:
    """A category by the name it is read by where you chose nothing for it: its own, or the one it had before it was renamed or
    moved. branch: the property's or investment's it lies in, where known."""
    name = names_kept(config).get(path)
    if not name:
        return path
    if not isinstance(branch, str):
        branch = property_branch(path, _main_branches(config))
    return branch + " / " + name if branch else name


def read_in(cat: str, config: dict, *branches: Iterable[str]) -> Union[bool, str]:
    """Below which branch a category's name (reader()) is to be read: the first of `branches` it lies in -- True (its whole name) for an
    investment's category that is a branch by itself, one of several side by side, and was given a purpose or a name before."""
    b = next((x for x in (property_branch(cat, bs) for bs in branches) if x), "")
    return True if b and b == cat and b not in _property_branches(config) and (cat in names_kept(config) or cat in my_choices(config)) else b


def _property_branches(config: dict) -> Set[str]:
    return {norm_cat(str(im["category"])) for im in config.get("real_estate") or [] if isinstance(im, dict) and im.get("category")}


def _main_branches(config: dict) -> Set[str]:
    return _property_branches(config) | investment_branches(config)


@lru_cache(maxsize=32)
def _reader(chosen: tuple, props: tuple, branches: tuple, named: tuple, before: tuple) -> Callable[[str], str]:
    mine, objects, main, further, names = dict(chosen), set(props), set(branches), set(named), dict(before)
    rules = _ruling(chosen, branches, before, named)

    @lru_cache(maxsize=None)
    def said(cat: str) -> str:
        return _said(cat, property_branch(cat, main))

    def _said(cat: str, branch: str) -> str:
        # (one of an investment's categories side by side, a branch by itself: its name alone, never what it is called now)
        alone = bool(branch) and branch == cat and branch not in objects
        at = branch + " / " if branch and not alone else ""
        path = at + names[cat] if cat in names else cat
        p = rules(cat)
        v = mine.get(p) if p else None
        if v == "transfer":
            return "Umbuchung"
        if v in (None, "ignore"):
            return path
        pos = PURPOSES[v][0] if v in PURPOSES else v
        spent = (POS.get(pos) or ("",))[0] in ("income", "expenses")
        if branch and plain_choice(v) and len(p) <= len(branch) and not ((v in PURPOSES or alone) and cat == branch):
            return path                                  # (the default of the whole branch: the levels below it say what they are for)
        inside: Union[bool, str] = alone or branch or bool(property_branch(cat, further))
        branch = "" if alone else branch
        if v in PURPOSES:
            name = PURPOSES[v][1]
        elif spent and pos != "vat":
            rel = (below(path, branch) if branch else path) or ""
            low = fold_text(rel)                         # ("Rücklage", "Hausgeld" chosen as administration: neither of the two)
            costly = ("ruecklage" in low and "zins" not in low) or any(w in low for w in ("hausgeld", "wohngeld"))
            other = pos not in ("property_costs", "rental", "housing") and costly
            if inside and p != cat:                      # (a folder's choice is the default in it: a level below it that names its purchase, its loan, its VAT, a deposit is read so -- as position_of)
                under = at + levels_below(cat, p, branch, names)
                if any(property_part(under, inside, i) for i in (True, False)):
                    return under
            if inside and (POS.get(pos) or ("",))[0] == "income" and not costly:      # (chosen as what it brings, called like a cost -- "Einbauküche", "Reparatur": what it brings)
                from depreciation import default_kind
                costly = default_kind(low, "", "")[0] in ("repair", "inventory")
                other = other or costly
            if not (other or (costly and pos == "rental") or value_change(rel) or any(property_part(path, inside or True, i) for i in (True, False))):
                return path                              # (rent or a cost by its name as well: the name may say more -- "Hausgeld", "Grundsteuer")
            name = "Miete" if (POS.get(pos) or ("",))[0] == "income" else "Laufende Kosten"
        else:
            if not inside or purchase_kind(path, inside) or value_change((below(path, branch) if branch else path) or "") if pos == "saving" else any(recognised_position(path, i, False, "", inside) == pos for i in (True, False)):
                return path
            name = _READ_AS[pos]
        return at + name

    return said


def reader(config: dict) -> Callable[[str], str]:
    """How a category is read: its own path, or -- where you chose what it is for -- one whose name says that, below the same
    branch. Only ever to be read by the functions that go by names (purchase_kind, property_part, ...); shown is the category
    itself. A group's choice holds for all in it (ruling); one of rent or costs for an investment's whole branch (or above it) is only
    the default there (as position_of). A position whose words the name fits is read by the name: it may say more."""
    chosen, names = my_choices(config), names_kept(config)
    if not chosen and not names:
        return _as_named
    return _reader(tuple(sorted(chosen.items())), tuple(sorted(_property_branches(config))), tuple(sorted(_main_branches(config))), tuple(sorted(further_categories(config))), tuple(sorted(names.items())))


def read_for(path: str, config: dict, income: Optional[bool], company: bool = False, form: str = "", chosen: bool = True) -> Optional[str]:
    """What a category counts as, as you would choose it (a position, a purpose, "transfer"): your choice for it or its group (ruling), else what
    Kontor reads from its name (nothing named: rent or a running cost of its investment, other income or expenses). income: its money
    mostly comes in (None: no bookings yet -- None then where its name alone does not say)."""
    mine = my_choices(config)
    main = {norm_cat(str(im["category"])) for im in config.get("real_estate") or [] if isinstance(im, dict) and im.get("category")}
    branch = property_branch(path, main | investment_branches(config))
    rules = ruling(config)
    p = rules(path)
    beside = "" if branch else property_branch(path, further_categories(config))
    inner = bool(p and path != p and (len(p) > len(branch) if branch else beside and len(p) >= len(beside)) and rules.default(path))     # (only the default of a folder in the branch: ruling)
    if p and not (branch and path != p and (len(p) <= len(branch) or inner)) and not (beside and path != p and rules.default(path)):
        return mine[p]
    if transfer_check(config)(path):
        return "transfer"
    inside: Union[bool, str] = branch or bool(beside)
    path = (branch + " / " if branch else "") + levels_below(path, p, branch or beside, names_kept(config)) if inner else called(path, config, branch)      # (without the folder's own name)
    rel = (below(path, branch) if branch else path) or ""
    buy, low = purchase_kind(path, inside), fold_text(rel)
    if inside and "ruecklage" in low and "zins" not in low:      # (paid into the association's reserve, whatever else it says: tax.reserve_category)
        return "reserve"
    if buy:
        return "invested" if purchase_mixed(path, inside) else {"price": "purchase_price", "costs": "purchase_costs"}.get(buy, buy)
    if value_change(rel):
        return "value"
    if inside:
        part = property_part(path, inside, bool(income))
        if part:
            return {"interest": "loan_interest"}.get(part, part)
        if any(w in low for w in ("hausgeld", "wohngeld")):
            return "hoa"
        from depreciation import default_kind
        kind = default_kind(low, "", "")[0]
        if kind in ("repair", "inventory"):
            return {"repair": "upkeep"}.get(kind, kind)
        from rental_form import ADVANCE, SETTLE
        if SETTLE.search(low):
            return "settle"
        if ADVANCE.search(low) and income:
            return "advances_in"
    if income is None:
        return None
    pos = investment_position(path, branch, income, company, form) if branch and branch not in main else None
    pos = pos or recognised_position(rel if branch else path, income, company, form, bool(inside))
    if inside and (branch in main or not branch):        # (what is a property's is its rent or its cost, whatever else its name says: apart_from_property)
        return pos if pos in ("repayment", "loan_interest", "vat", "partners") else "rent" if income else "running"
    if inside:
        return {"rental": "rent", "property_costs": "running", None: "rent" if income else "running"}.get(pos, pos)
    return pos or ("other_income" if income else "other_expenses")


def further_categories(config: dict) -> Set[str]:
    """The categories you named for your properties beside each one's own ("Weitere Kategorien"; all of them, where they lie side by side)."""
    return {norm_cat(c) for im in config.get("real_estate") or [] if isinstance(im, dict) for c in im.get("categories") or [] if isinstance(c, str) and norm_cat(c)}


def categories_beside(config: dict, area_id: Optional[str] = None) -> Dict[str, str]:
    """... each with its property's name (area_id: of that area's): its rent and costs stand in that one's rows, as below its branch."""
    out: Dict[str, str] = {}
    for im in config.get("real_estate") or []:
        if isinstance(im, dict) and im.get("name") and (area_id is None or str(im.get("area") or "") == area_id):
            for c in im.get("categories") or []:
                if isinstance(c, str) and norm_cat(c):
                    out.setdefault(norm_cat(c), str(im["name"]))
    return out


def _as_named(path: str) -> str:
    return path


# the usual names of a transfer category -- the category's own name only (not one above it: "Übertrag / Familie" may be anything)
TRANSFER_NAMES = {"umbuchung", "umbuchungen", "uebertrag", "uebertraege", "kontouebertrag", "eigene konten", "eigenes konto"}
# ... also with a note in brackets after it, which transfer it is: "Umbuchung (zwischen eigenen Konten)", "Umbuchung (Objekt)" (3.17.90:
# such a name was no transfer -- one without its counterpart counted as other expenses, below a property as its costs)
_NAME_NOTE = re.compile(r"\s*\([^()]*\)$")


def transfer_check(config: dict) -> Callable[[str], bool]:
    """Is a category a transfer between your own accounts? Your choice for it or its group decides (ruling);
    without one: a transfer category (settings: cashflow.transfer_categories) -- by its path, one above it or its name."""
    mine, kept, rules = my_positions(config), names_kept(config), ruling(config)
    names = {fold_text(f(c)) for c in ((config.get("cashflow") or {}).get("transfer_categories") or ["Umbuchung"]) if c
             for f in (norm_cat, legacy_cat, lambda x: norm_cat(as_read(x)))}   # "Finanzen/Intern" written by hand: also as two levels;
    # a name with " / " as MoneyMoney writes it ("Konten / Intern"): also as the one name Kontor reads (mm_bridge.as_read)
    memo: Dict[str, bool] = {}

    def check(path: str) -> bool:
        p = norm_cat(path)
        r = memo.get(p)
        if r is None:
            parts, by = p.split(" / ") if p else [], rules(p)
            r = mine[by] == "transfer" if by else None
            if r is None:                              # by its name -- also read as before 3.13.19 ('Eigene Konten/Umbuchung')
                r = False
                if p in kept:                          # (renamed since: as it was called)
                    p = kept[p]
                    parts = p.split(" / ")
                for ps in (parts, legacy_cat(p).split(" / ") if p else []):
                    low = [fold_text(x) for x in ps]
                    own = {low[-1], _NAME_NOTE.sub("", low[-1])} if ps else set()
                    if ps and (own & names or own & TRANSFER_NAMES or any(" / ".join(low[:i]) in names for i in range(1, len(low) + 1))):
                        r = True
                        break
            memo[norm_cat(path)] = r
        return r
    return check


# A category that mixes payments of another kind with its usual ones: a property's category with its purchase price and the
# loan's payout beside the rent, say. In the cash flow everything in a category counts in its one position, so the purchase
# would count as a cost of the property and the payout as rent. A payment stands out when it is at least MIXED_MIN euros and
# MIXED_RATIO times the median of the rest of its category -- a hint, never a figure: Kontor changes nothing by it.
MIXED_MIN = 5000.0
MIXED_RATIO = 10.0


def standing_out(amounts: Dict[int, float]) -> List[int]:
    """The payments (id -> amount in euros) that stand out from the rest: the largest, as long as it is at least MIXED_MIN and
    MIXED_RATIO times the median of those left, and at least two are left to compare with. Largest first."""
    rest = sorted(amounts.items(), key=lambda x: (abs(x[1]), x[0]))
    out: List[int] = []
    while len(rest) >= 3:
        i, a = rest[-1]
        left = [abs(v) for _, v in rest[:-1]]
        n = len(left)
        med = left[n // 2] if n % 2 else (left[n // 2 - 1] + left[n // 2]) / 2
        if abs(a) < MIXED_MIN or abs(a) < MIXED_RATIO * med:
            break
        out.append(i)
        rest.pop()
    return out


def mixed_categories(ledger: Ledger, config: dict, bereiche: List[dict], banks: Optional[Set[str]] = None,
                     skip: Optional[Set[int]] = None, hidden: Optional[Set[str]] = None,
                     period: Optional[Tuple[Optional[date], Optional[date]]] = None) -> List[dict]:
    """The categories with payments that stand out (standing_out) among those that count as income or an expense -- or in a
    property's rows -- in the areas you categorise; in the others (hidden: their ids; a company with countless bookings, say)
    only a property's categories, where the cash flow goes most wrong. On your bank accounts (banks; None: all),
    booked in the period you chose under Kategorisieren (period: from, to). Left out: transfers between your accounts (skip: their ids), transfer
    categories, a purchase's category (price or costs: an investment by its name), categories you count elsewhere (saving,
    financing, left out), accounts in another currency, and the payments you confirmed as belonging there
    (cashflow.mixed_ok). [{path, ids (largest first), sum (of those, signed, euros), count (bookings of the category)}],
    the largest sums first; a category of several areas once."""
    kf = config.get("cashflow") or {}
    ok = {int(i) for i in (kf.get("mixed_ok") or []) if str(i).lstrip("-").isdigit()}
    is_transfer = transfer_check(config)
    objekte = [norm_cat(str(im.get("category"))) for im in config.get("real_estate") or [] if isinstance(im, dict) and im.get("category")]
    skip = skip or set()
    said, beside = reader(config), further_categories(config)
    found: Dict[str, dict] = {}
    for b in bereiche:
        only_props = bool(hidden and str(b.get("id")) in hidden)
        accs = {a.uuid for a in b.get("leaves") or [] if (banks is None or a.uuid in banks) and not foreign_currency(a)}
        if not accs:
            continue
        company, form = b.get("kind") == "company", area_form(b)
        invs = investment_branches(config, str(b.get("id") or ""))
        per: Dict[str, Dict[int, float]] = defaultdict(dict)
        for t in ledger.txs:
            if t.account_uuid not in accs or not t.booked or not t.category_path or t.id in skip or not categorize.in_period(t.booking_date, period):
                continue
            if MARK in t.purpose and own_booking(t):       # Kontor's own bookings
                continue
            c = norm_cat(t.category_path)
            if c and c not in categorize.STANDARD:     # MoneyMoney's default ("Unkategorisiert") is none
                per[c][t.id] = t.amount
        totals = category_totals(ledger, accs)
        for path, amounts in per.items():
            prop: Union[bool, str] = property_branch(path, objekte) or bool(property_branch(path, beside))
            if len(amounts) < 3 or is_transfer(path) or purchase_kind(said(path), prop or property_branch(path, invs)):
                continue
            pos, yours = position_of(path, config, totals, company, form, prop)
            if only_props and not prop:
                continue
            counts = (prop and not apart_from_property(pos, yours, "")) or earned(pos)
            if not counts:
                continue
            ids = [i for i in standing_out(amounts) if i not in ok]
            if not ids:
                continue
            f = found.setdefault(path, {"path": path, "ids": [], "sum": 0.0, "count": 0, "_amt": {}})
            f["ids"] += ids
            f["_amt"].update((i, amounts[i]) for i in ids)
            f["sum"] = round(f["sum"] + sum(amounts[i] for i in ids), 2)
            f["count"] += len(amounts)
    for f in found.values():
        amt = f.pop("_amt")
        f["ids"].sort(key=lambda i: (-abs(amt[i]), i))
    return sorted(found.values(), key=lambda f: (-abs(f["sum"]), f["path"]))


def investment_branches(config: dict, area_id: Optional[str] = None) -> Set[str]:
    """The categories you named for the investments you set up (a participation, a fund ...; area_id: of one area): below them
    the levels say what a payment was for, as below a property's -- "Firmen / Alpha / Verkaufskosten" is what selling it cost."""
    return {norm_cat(c) for iv in config.get("investments") or [] if isinstance(iv, dict)
            and (area_id is None or str(iv.get("area") or area_id) == str(area_id)) for c in iv.get("categories") or [] if isinstance(c, str) and norm_cat(c)}


def beside_the_bank(ledger: Ledger, config: dict, area: dict, roles: Dict[str, str]) -> Tuple[Dict[int, str], Set[int]]:
    """The bookings of an area in accounts that are no bank account whose category the cash flow counts (Rows.aside: a cost a partner
    paid for the company, what a landlord kept of a deposit), and the payments that only give somebody his money back (Rows.settled) --
    for the tax and the VAT return, which read the ledger alone: the very same decision (classify)."""
    transfer, said = transfer_check(config), reader(config)
    # (most areas have none: nothing to work out)
    if not any(t.booked and t.category_path and roles.get(a.uuid) not in ("cash", "ignore") and not transfer(t.category_path)
               and not value_change(said(norm_cat(t.category_path))) for a in area["leaves"] for t in ledger.transactions(a.uuid)):
        return {}, set()
    got = _as_cash_flow(ledger, config, area, roles)
    return (got.aside, got.settled) if got is not None else ({}, set())


def _as_cash_flow(ledger: Ledger, config: dict, area: dict, roles: Dict[str, str]) -> Optional["Rows"]:
    """The rows of an area's cash flow over all its bookings (classify), for what reads the ledger alone: kept on it per area and
    settings. None: no booking."""
    leaves = [a for a in area["leaves"] if roles.get(a.uuid) not in OFF_BALANCE and not foreign_currency(a)]
    booked = [t.booking_date for a in leaves for t in ledger.transactions(a.uuid) if t.booked]
    if not booked:
        return None
    bid = str(area.get("id") or "")
    objekte = {str(im.get("category")): str(im.get("name") or "") for im in config.get("real_estate") or []
               if isinstance(im, dict) and im.get("category") and str(im.get("area") or "") == bid}
    key = json.dumps([getattr(ledger, "_kat_sig", None), len(ledger.txs), bid, [a.uuid for a in leaves], sorted(roles.items()), config.get("cashflow"),
                      config.get("companies"), config.get("account_mirrors"), area.get("kind"), area_form(area), sorted(objekte.items()),
                      (config.get("balance") or {}).get("history_source"),
                      [[im.get("property_account"), im.get("area"), im.get("categories"), im.get("loan_accounts"), im.get("name")] for im in config.get("real_estate") or [] if isinstance(im, dict)],
                      [[iv.get("categories"), iv.get("accounts"), iv.get("area"), iv.get("loans")] for iv in config.get("investments") or [] if isinstance(iv, dict)]],
                     sort_keys=True, default=str)
    kept = ledger.__dict__.setdefault("_cash_flows", {})
    if key in kept:
        return kept[key]
    source = {a.uuid: "balances" for a in leaves if a.portfolio}
    for ref, v in ((config.get("balance") or {}).get("history_source") or {}).items():
        try:
            source[ledger.resolve(ref).uuid] = v
        except KeyError:
            pass
    R, _, _ = classify(ledger, leaves, roles, config, months_between(min(booked), max(booked)), source, area_names(ledger, config),
                       area.get("kind") == "company", objekte, None, bid, (), area_form(area))
    if len(kept) > 24:
        kept.clear()
    kept[key] = R
    return R


def asset_payments(ledger: Ledger, config: dict, area: dict, roles: Dict[str, str]) -> Dict[str, List[Tuple[Tx, Optional[Tx], bool]]]:
    """What was paid for (or came back from) each asset of an area, by the account that holds its worth, as the cash flow reads it
    (classify: the very same pairs) -- account -> [(payment, its booking in the account or None, first)]: a payment of yours, or
    -- paid by a loan directly -- the asset's own booking with its sign turned (money out below zero, as if you had paid it).
    first: it began the account (nothing in it before, within a week of its first booking) -- what an asset begins with is its
    price; not after a booking that nothing paid for (a balance to begin with). For the register of a property (tax.py), which reads the ledger alone: kept on it per area and settings."""
    leaves = [a for a in area["leaves"] if roles.get(a.uuid) not in OFF_BALANCE and not foreign_currency(a)]
    R = _as_cash_flow(ledger, config, area, roles) if any(roles.get(a.uuid) in ASSET_LIKE for a in leaves) else None
    if R is None:
        return {}
    by_id = {t.id: t for a in leaves for t in ledger.transactions(a.uuid)}
    begun: Dict[str, Optional[date]] = {}                # account -> its first booking's day (None: it held something before)
    head: Dict[str, List[Tx]] = {}                       # ... and its bookings of that week
    both = {x for _, i, other in R.into for x in (i, other)}       # (a payment, or its other side)
    out: Dict[str, List[Tuple[Tx, Optional[Tx], bool]]] = defaultdict(list)
    for u, i, other in R.into:
        t, o = by_id.get(i), by_id.get(other)
        if t is None:
            continue
        if u not in begun:
            own = [x for x in ledger.transactions(u) if x.booked]
            opening = ledger.accounts[u].balance - sum(x.amount for x in own)
            begun[u] = min(x.booking_date for x in own) if own and abs(opening) < 0.005 else None
            head[u] = [x for x in own if begun[u] is not None and (x.booking_date - begun[u]).days <= 7]
        here = t if t.account_uuid == u else o           # (its booking in the asset's account)
        first = here is not None and here.amount > 0 and begun[u] is not None and (here.booking_date - begun[u]).days <= 7 \
            and not any(x.amount > 0 and x.id not in both and x.booking_date <= here.booking_date for x in head[u])
        out[u].append((replace(t, amount=-t.amount) if t.account_uuid == u else t, o, first))
    return dict(out)


def investment_position(path: str, branch: str, income: bool, company: bool, form: str) -> Optional[str]:
    """The position of a category below an investment you set up (branch: its category), by the levels below it alone: its
    purchase and sale are saving, "Erträge" and the like what it paid out, a name Kontor knows its own ("Kosten / Beratung") -- the
    levels above say only where you keep it ("Investitionen", "Firmen"). What it brings under a name that says nothing more
    ("Einnahmen", any name of yours) is what it paid out as well: it is the investment's, as rent is a property's -- it counted as
    other income, apart from the same money in a category called "Erträge". None: a cost nothing names -- as the whole path says."""
    rel = below(path, branch) if branch else None
    if not rel:
        return None
    if purchase_kind(path, branch):
        return "saving"
    low = fold_text(rel)
    if income and (_has(("ertrag", "ertraeg", "gewinn", "rendite"), low, True) or any(PAID_OUT.search(p) for p in low.split(" / "))):
        return "capital_income"
    pos = recognised_position(rel, income, company, form)
    return pos or ("capital_income" if income else "other_expenses" if _has(("kosten", "ausgaben", "gebuehren"), low, True) else None)


def classify(ledger: Ledger, leaves: List[Account], roles: Dict[str, str], config: dict, months: List[Tuple[int, int]],
             verlauf: Dict[str, str], areas: Optional[Dict[str, str]] = None, company: bool = False,
             objekte: Optional[Dict[str, str]] = None, learned: Optional[dict] = None, area_id: str = "", props: Tuple[str, ...] = (),
             form: str = ""):
    """Cash flow rows of an area. Every booking of its accounts counts once: a transfer within the area (both bookings found)
    as one row that leaves the net worth unchanged, everything else with its amount. areas: account -> name of its area (all
    areas; transfers between areas are contributions/withdrawals); company: this area is a company; objekte: category ->
    property (its own rows); props: the names of the area's properties (its only one takes estimated rent and costs); learned: the patterns learned from your categories (categorize) -- a booking without a category
    counts in the position they suggest, else in Kontor's estimate by its words (marked as estimated). Returns (rows, inbound
    per account and month, warnings); rows.pairs: transfers within the area (for money in transit at month end), rows.reasons:
    amounts left out on purpose (category "Ignore"), rows.saving_recipients: saving without a booking on the other side, by recipient
    (where it went: your choice per recipient, else the category's account, else the only depot), rows.mapped_in: what that
    put into accounts kept by balances that are no depot. area_id: this area (your choices per recipient are per area); form: its
    legal form as you set it."""
    kf = config.get("cashflow", {}) or {}
    root_leaves = {a.uuid for a in leaves}
    row_name = row_names(leaves)
    nm = lambda a: row_name.get(a.uuid, a.name)       # an account in the names of its rows: its own name, unless shared (row_names)
    areas = areas or {}
    is_transfer = transfer_check(config)
    cost_words = [w.lower() for w in (kf.get("costs_texts") or COST_WORDS)]
    kat_zu_konto: Dict[str, str] = {}                 # investment category -> the account it goes into ("external": none in MoneyMoney)
    for cat_name, ref in (kf.get("category_to_account") or {}).items():
        if ref == "external":
            kat_zu_konto[norm_cat(cat_name)] = ref
            continue
        try:
            kat_zu_konto[norm_cat(cat_name)] = ledger.resolve(ref).uuid
        except KeyError:
            pass
    obj_konto: Dict[str, str] = {}                    # a property's category -> the account that holds its value (this area's)
    for im in config.get("real_estate") or []:
        if isinstance(im, dict) and im.get("category") and im.get("property_account") and str(im.get("area") or "") == str(area_id):
            try:
                u = ledger.resolve(im["property_account"]).uuid
            except KeyError:
                continue
            if u in root_leaves:
                obj_konto[norm_cat(str(im["category"]))] = u
    # the branch of an investment you set up (a participation, a fund ...) -> its account, where one of this area is what it is
    # worth: all saving below it goes there (several: which one, its categories do not say)
    inv_konto: Dict[str, str] = {}
    inv_branches = investment_branches(config, area_id)
    for iv in config.get("investments") or []:
        if not isinstance(iv, dict) or str(iv.get("area") or area_id) != str(area_id):
            continue
        us = set()
        for ref in [x for x in iv.get("accounts") or [] if isinstance(x, str) and x]:
            try:
                us.add(ledger.resolve(ref).uuid)
            except KeyError:
                pass
        us = {u for u in us if u in root_leaves and roles.get(u) in ASSET_LIKE}
        if len(us) == 1:
            for c in iv.get("categories") or []:
                if isinstance(c, str) and norm_cat(c):
                    inv_konto.setdefault(norm_cat(c), next(iter(us)))
    emp_zu_konto: Dict[str, str] = {}                 # recipient -> the account saving goes into ("extern": none in MoneyMoney)
    unsure: Dict[str, float] = {}                     # category -> amount between your areas counted as contribution/withdrawal
    for key, ref in ((kf.get("recipient_to_account") or {}).get(str(area_id)) or {}).items():
        if ref == "external":
            emp_zu_konto[key] = ref
            continue
        try:
            emp_zu_konto[key] = ledger.resolve(ref).uuid
        except KeyError:
            pass
    totals = category_totals(ledger, {a.uuid for a in leaves}, roles)      # the direction of a category within this area
    objekte = {norm_cat(k): v for k, v in (objekte or {}).items() if k}
    beteiligungs_gruppen = company_accounts(ledger, config)       # payments to and from them: contributions/withdrawals
    stakes = {g: u for g, u in company_stakes(ledger, config).items() if u in root_leaves}     # held by this area
    self_name = next((areas[u] for u in root_leaves if u in areas), None)
    first = date(months[0][0], months[0][1], 1)
    last = month_end(months[-1][0], months[-1][1])

    # Depots mit Verlauf aus Kontostaenden liefern keine Zahlungsfluesse: ihre Wertaenderung ist Bewertung.
    # Andere Konten mit Kontostaenden behalten ihre Buchungen; Abweichungen zu den Kontostaenden werden als Korrektur ausgewiesen.
    flows = {u for u in root_leaves if u in ledger.accounts and not _valuation_account(ledger.accounts[u], verlauf.get(u, ""))}
    depots = [u for u in root_leaves if u in ledger.accounts and u not in flows]
    in_root = [t for t in ledger.txs if t.account_uuid in flows and t.booked and first <= t.booking_date <= last]

    def takes(u: Optional[str]) -> bool:
        """An account a payment can belong to without a booking of its own there: an asset -- a depot, one whose balances you
        enter, or one kept by its bookings (a property, a participation: the payment is what you paid for it, its bookings
        say what it is worth; the difference is its change in value, paid_into). A bank account or a loan changes by its
        bookings only: saving sent there would be a transfer that arrives nowhere -- "without target account" instead."""
        if u not in ledger.accounts:                # an account that is gone from MoneyMoney takes nothing
            return False
        return u in depots or (u in root_leaves and roles.get(u) in ASSET_LIKE)

    def paid_into(target: str, mk: str, t: Tx) -> None:
        """A payment counted as an investment in the asset `target` that has no booking of its own there: out of the asset's
        change in value -- a depot's or a balance-kept asset's as their balances are read (inbound, mapped_in), an asset kept
        by its bookings here: its bookings say its worth, less what was paid for it (a purchase cost never raised it)."""
        into.append((target, t, None))
        if target in depots:
            inbound[target][mk] += -t.amount
        elif verlauf.get(target) == "balances":
            mapped_in[target][mk] += -t.amount          # an asset kept by balances: paid in, not a correction of its balance
        else:
            name = nm(ledger.accounts[target])
            R.add("valuation", name, name, mk, t.amount, account=target, kind="account", nw=True)

    R = Rows()
    warnings: List[str] = []
    unclear = 0
    inbound: Dict[str, Dict[str, float]] = defaultdict(lambda: defaultdict(float))
    stake_in: Dict[str, Dict[str, float]] = defaultdict(lambda: defaultdict(float))
    no_target: Dict[str, float] = defaultdict(float)
    row_to: Dict[str, Set[Optional[str]]] = defaultdict(set)     # a saving category's row -> the accounts its payments went into
    by_bank: Set[str] = set()                                     # ... the rows Kontor found an account for by the paying bank (at_own_bank)
    mapped_in: Dict[str, Dict[str, float]] = defaultdict(lambda: defaultdict(float))
    savings: Dict[str, dict] = {}
    ignored: Dict[str, float] = defaultdict(float)
    ignored_ids: Dict[str, List[int]] = defaultdict(list)      # the bookings behind it (a click on the check row)

    side_by_side = further_categories(config)         # (a property's categories beside its own: each names what it is for by itself)
    beside = categories_beside(config, area_id)       # (... of this area's: in the property's rows)
    said = reader(config)                             # (a category as it is to be read: what you chose it is for, else its name)
    pos_memo: Dict[str, Tuple[str, Optional[str]]] = {}
    buy_memo: Dict[str, str] = {}

    def buy_kind(cat: str) -> str:
        """purchase_kind of a category -- in a property's category only the levels below it (they name what it was for)."""
        r = buy_memo.get(cat)
        if r is None:
            r = buy_memo[cat] = purchase_kind(said(cat), read_in(cat, config, objekte, inv_branches) or bool(property_branch(cat, side_by_side)))
        return r

    def place(cat: str) -> Tuple[str, Optional[str]]:
        """(position, property) of a category: a property's category (and those below it) has its own rows -- unless it is
        interest, a repayment or the property's purchase, or you chose saving or leaving it out."""
        r = pos_memo.get(cat)
        if r is None:
            # the most specific property's category (one property's may lie below another's)
            branch = property_branch(cat, objekte)
            obj = objekte[branch] if branch else beside.get(property_branch(cat, beside))
            pos, yours = position_of(cat, config, totals, company, form, branch or bool(property_branch(cat, side_by_side)), inv_branches)
            # (nor its purchase and sale: price, purchase costs, building work that raises its value, what it was sold for and
            # what selling it cost are an investment, also in a category below the property's own)
            if obj and apart_from_property(pos, yours, buy_kind(cat)):
                obj = None
            r = pos_memo[cat] = (pos, obj)
        return r

    def pairable(t: Tx) -> bool:
        """A bank booking that may be the other side of a booking in an offline account: no category, or one for saving or a
        repayment -- never income or an expense, nor what selling an investment cost (its agent, its notary: spent, never paid
        into its account -- a value adjustment there of the same amount took it for the sale's price; night of 3.18.298)."""
        if not t.category_path:
            return True
        cat = norm_cat(t.category_path)
        buy = buy_kind(cat)
        return not (buy == "sale_costs" or (buy == "sale" and t.amount < 0)) and place(cat)[0] in ("saving", "repayment")
    between_memo: Dict[str, Tuple[Optional[str], bool]] = {}      # per category: it is asked for every payment between areas

    def between_position(t: Tx) -> Tuple[str, Optional[str], bool]:
        """A payment between two of your areas: (its category, the position it counts in, chosen by you)."""
        c0 = norm_cat(t.category_path)
        if not c0:
            return c0, guess_position(t, company, by_name=False), False
        r = between_memo.get(c0)
        if r is None:
            inp = property_branch(c0, objekte)
            inp = inp or bool(property_branch(c0, side_by_side))
            g0, yours = position_of(c0, config, totals, company, form, inp, inv_branches)
            r = between_memo[c0] = ((g0 if yours else recognised_position(called(c0, config, inp), totals.get(c0, 0.0) > 0, company, form, inp)), yours)
        return c0, r[0], r[1]

    def paid_for(g0: Optional[str]) -> bool:
        return earned(g0) or g0 == "loan_interest"      # interest paid is a cost as well

    def paid_for_something(t: Tx) -> bool:
        """A payment to another area that pays for something (a salary, rent): no contribution, it claims no booking."""
        return not (t.category_path and is_transfer(t.category_path)) and paid_for(between_position(t)[1])

    real_memo: Dict[str, bool] = {}

    def real(cat: str) -> bool:
        """A category that says what a payment was for: income, a cost, a purchase or sale -- no transfer, value, loan or partner's."""
        r = real_memo.get(cat)
        if r is None:
            pos, obj = place(cat) if cat and not is_transfer(cat) else (None, None)
            b = property_branch(cat, objekte)
            r = real_memo[cat] = bool(pos and (obj or earned(pos) or pos == "capital_income" or (pos == "saving" and buy_kind(cat)))
                                      and not value_change((below(said(cat), b) if b else said(cat)) or ""))
        return r

    goes_memo: Dict[Tuple[str, bool], bool] = {}

    def goes(cat: str, cents: int) -> bool:
        """Whether money of a category goes this way: as most of it does, and as its name says -- in for income, out for a cost (one
        repeated on another account comes to nothing: "Miete" is both, office supplies never bring anything in)."""
        r = goes_memo.get((cat, cents > 0))
        if r is None:
            most = totals.get(cat, 0.0)
            branch = property_branch(cat, objekte)
            read = lambda way: position_of(cat, config, {cat: way}, company, form, branch or bool(property_branch(cat, side_by_side)))[0]
            pos, turned = (read(1.0), read(-1.0))[::1 if cents > 0 else -1]
            nothing = ("refunds", "other_income", "other_expenses")       # (what Kontor takes where the name says nothing of this way)
            r = goes_memo[(cat, cents > 0)] = (abs(most) < 0.005 or (most > 0) == (cents > 0)) and (POS.get(pos) or ("",))[0] != ("expenses" if cents > 0 else "income") \
                and (pos not in nothing or turned in nothing)
        return r

    # what somebody else paid for you, on the account of what you owe him, and paying it back: a transfer, whatever its category
    ibans = ledger.own_ibans()
    elsewhere = lambda t: bool(t.counter_iban) and ibans.get(t.counter_iban) is not None and ibans[t.counter_iban] not in root_leaves
    partners_ = shareholder_ids(ledger, roles)
    stands, settled, sides, repeated = paid_back([t for t in in_root if not own_booking(t) or mirrored(t)], roles,
                                       shareholder_ids(ledger, roles) & root_leaves if company else set(), real,
                                lambda cat: bool(cat) and not is_transfer(cat) and place(cat)[0] == "advances", elsewhere,
                                lambda t: t.account_uuid not in partners_ and _is_cost(t, cost_words) and _lender_takes(t), goes, is_transfer,
                                lambda t: ledger.accounts[t.account_uuid].offline, lambda t: ibans.get(t.counter_iban) or "" if t.counter_iban else "")
    in_root = [replace(t, category_path=SETTLED) if t.id in settled else t for t in in_root] if settled else in_root
    R.settled = settled

    mirror_areas: Dict[str, Set[str]] = defaultdict(set)
    for m in config.get("account_mirrors") or []:
        try:
            ma, mb = ledger.resolve(str(m.get("a") or "")).uuid, ledger.resolve(str(m.get("b") or "")).uuid
        except (KeyError, AttributeError):
            continue
        if mb in areas:
            mirror_areas[ma].add(areas[mb])
        if ma in areas:
            mirror_areas[mb].add(areas[ma])
    stake_company = {u: g for g, u in stakes.items()}

    def tied(o: Tx, name: str, whole: bool = False) -> bool:
        """A booking in an account tied to another area: a mirror into it, its participation, or its name in the account or the
        booking -- whole: only as a whole word ("Privat", not "Privatdarlehen Meier")."""
        oa, n = ledger.accounts[o.account_uuid], name.casefold()
        said = re.compile(r"(?<!\w)" + re.escape(n) + r"(?!\w)").search if whole else (lambda x: n in x)
        return name in mirror_areas.get(oa.uuid, ()) or stake_company.get(oa.uuid) == name \
            or any(said((x or "").casefold()) for x in (oa.name, o.name, o.purpose))

    def claimable(o: Tx) -> bool:
        """A booking by you in a manual account (capital account, stake, loan) that a payment into another area may claim below."""
        oa = ledger.accounts[o.account_uuid]
        return roles.get(oa.uuid, "other") in ("participations", "receivables", "liabilities") and oa.offline and oa.uuid not in depots \
            and not _value_adjustment(o) and not foreign_currency(oa) and not _is_cost(o, cost_words)
    # kept for that: a booking in an account tied to another area (its name as a word, a mirror into it, its participation) with
    # a payment to (from) that area of the opposite amount close by, at least as close as any payment it could pair with by
    # amount alone -- not taken for that other payment first (a loan to your partner booked on "Darlehen an Partnerin" next to
    # a friend's repayment of the same amount). Not for a payment that pays for something (it claims no booking below)
    own_ibans_ = ledger.own_ibans()
    to_area: Dict[int, List[Tuple[Tx, str]]] = defaultdict(list)      # amount in cents -> payments to another area and its name
    by_amount: Dict[int, List[Tx]] = defaultdict(list)                # amount in cents -> payments it could pair with by amount
    for t in in_root:
        if roles.get(t.account_uuid) != "cash":
            continue
        p_t = own_ibans_.get(t.counter_iban) if t.counter_iban else None
        name = (beteiligungs_gruppen.get(p_t) or areas.get(p_t)) if p_t else None
        if name and name != self_name and not foreign_currency(ledger.accounts[p_t]) and not paid_for_something(t):
            to_area[int(round(t.amount * 100))].append((t, name))
        elif p_t is None:
            by_amount[int(round(t.amount * 100))].append(t)
    # (not a rival that says "transfer" and has another such booking of the opposite amount close by -- other than the booking
    # in question: that is its other side)
    says = lambda t: bool(t.category_path) and is_transfer(t.category_path)
    marked_tr: Dict[int, List[Tx]] = defaultdict(list)
    for t in in_root:
        if says(t):
            marked_tr[int(round(t.amount * 100))].append(t)
    # (nor a rival that names its counterparty, which this booking does not, while another booking close by does -- a friend's
    # payment beside "Einlage Gamma KG", "Darlehen an Freund" three days later: that one is its other side)
    def names(o: Tx, who: List[str]) -> bool:
        text = " ".join(fold_text(x or "") for x in (ledger.accounts[o.account_uuid].name, o.name, o.purpose))
        return any(re.search(r"(?<!\w)" + re.escape(w) + r"(?!\w)", text) for w in who)
    by_cents: Dict[int, List[Tx]] = defaultdict(list)
    for o in in_root:
        if claimable(o):
            by_cents[int(round(o.amount * 100))].append(o)

    def own_other(t: Tx, o: Tx) -> bool:
        who = [w for w in re.split(r"[\s,./-]+", fold_text(t.name)) if len(w) >= 3]
        return bool(who) and not names(o, who) and any(u.id != o.id and abs((u.booking_date - t.booking_date).days) <= PAIR_DAYS
                                                       and names(u, who) for u in by_cents.get(-int(round(t.amount * 100)), ()))
    kept: Set[int] = set()
    wants: List[Tuple[int, int, int]] = []               # (days apart, payment, booking): the booking may be kept for that payment
    for o in in_root:
        k = -int(round(o.amount * 100))
        if not claimable(o) or k not in to_area:
            continue
        gap = lambda t: abs((t.booking_date - o.booking_date).days)
        rival = lambda t: not (says(t) and any(u.id != o.id and u.account_uuid != t.account_uuid and abs((u.booking_date - t.booking_date).days) <= PAIR_DAYS_CAT
                                               for u in marked_tr.get(-k, ())))
        # (only a payment that may pair with it by amount at all -- a transfer or pairable, never one paid for something: an
        # insurance of that amount on the day must not let a top-up take the contribution's counter-booking)
        near = min((gap(t) for t in by_amount.get(k, ()) if (says(t) or pairable(t)) and rival(t) and not own_other(t, o)), default=COUNTER_DAYS)
        wants.extend((gap(t), t.id, o.id) for t, name in to_area[k] if gap(t) <= min(near, COUNTER_DAYS) and tied(o, name, whole=True))
    # one booking per payment to the area, the closest first: of two bookings by hand beside one such payment (lent by transfer
    # and the same amount in cash on that day) only one is kept -- the other still pairs by amount with the payment without
    # an IBAN (kept as well, it stayed a change in value, and the cash "without category")
    paid: Set[int] = set()
    for _gap, t_id, o_id in sorted(wants):
        if t_id not in paid and o_id not in kept:
            paid.add(t_id); kept.add(o_id)
    # an account you chose for a property or another investment -> the categories you chose for it; every one so chosen
    home_of: Dict[str, Set[str]] = defaultdict(set)
    for branch, u in obj_konto.items():
        home_of[u].add(branch)
    for x, held in [(x, [x.get("property_account")]) for x in config.get("real_estate") or [] if isinstance(x, dict)] \
            + [(x, list(x.get("accounts") or [])) for x in config.get("investments") or [] if isinstance(x, dict)]:
        if str(x.get("area") or area_id) != str(area_id):
            continue
        named = {norm_cat(c) for c in [x.get("category"), *(x.get("categories") or [])] if isinstance(c, str) and norm_cat(c)}
        for ref in held:
            try:
                u = ledger.resolve(ref).uuid if isinstance(ref, str) and ref else ""
            except KeyError:
                continue
            if u in root_leaves:
                home_of[u] |= named
    chosen_for = set(objekte) | {c for homes in home_of.values() for c in homes} | inv_branches | set(side_by_side)

    def apart(t: Tx, o: Tx) -> bool:
        """A payment whose category names one property or investment and a booking in the account of another: never each other's
        other side -- the price of one home and the worth of the next, as high and entered in the same days (night of 3.18.465);
        the notary's bill of one and the costs added to the other's worth (13364268: it counted as what both had cost)."""
        for pay, there in ((t, o), (o, t)):
            homes = home_of.get(there.account_uuid)
            of = property_branch(norm_cat(pay.category_path), chosen_for) if homes and pay.category_path else ""
            if of and not any(of == h or of.startswith(h + " / ") or h.startswith(of + " / ") for h in homes):
                return True
        return False
    mate, partner, by_cat = pair_transfers(ledger, in_root, flows, roles, is_transfer, cost_words, kf, pairable, keep=kept | (stands - set(repeated)), sides=sides, apart=apart)          # (what somebody paid or took for you is the payment itself, no side of a transfer of that amount)
    lent_direct = paid_by_loan(in_root, roles, mate, partner, kept, by_cat, cost_words, buy_kind, shareholder_ids(ledger, roles), asset_loans(ledger, config), said)
    # An account that starts within these months with a balance of its own (its opening balance in MoneyMoney: before its first
    # booking the balance sheet has none): a transfer where a bank account of the area shows the opposite amount that month
    # and nothing else explains that booking (a balance moved over from an old card, say), else a row of its own among the
    # changes in value -- never "balance unknown".
    openings: List[Tuple[str, str, float]] = []
    n_virtual = 0
    if int(((config.get("balance") or {}).get("months_back", 0) or 0)) <= 0 and months:
        first_mk = "%04d-%02d" % months[0]
        for u in sorted(flows, key=lambda x: ledger.accounts[x].name):
            own_txs = ledger.transactions(u)
            if not own_txs or verlauf.get(u) == "balances":
                continue
            fm = month_key(min(x.booking_date for x in own_txs))
            op = round(ledger.accounts[u].balance - sum(x.amount for x in own_txs), 2)
            if abs(op) < 0.005 or fm <= first_mk or fm > month_key(last):
                continue
            # only a booking nothing else explains: no category of income or expenses, no other account on its other side
            cands = [x for x in in_root if x.account_uuid != u and roles.get(x.account_uuid) == "cash" and x.id not in mate
                     and (by_cat[x.id] or pairable(x)) and partner.get(x.id) in (None, u)
                     and month_key(x.booking_date) == fm and _cents(x.amount) == -_cents(op)]
            if len(cands) == 1:
                o = cands[0]
                n_virtual += 1
                v = Tx(id=-(2 * 10**9) - n_virtual, account_uuid=u, booking_date=o.booking_date, value_date=None, amount=op,
                       currency=ledger.accounts[u].currency or "EUR")
                mate[o.id], partner[o.id] = v, u
                continue
            openings.append((u, fm, op))
    pairs: List[Tuple[date, date, float, str, str]] = []
    into: List[Tuple[str, Tx, Optional[Tx]]] = []         # what was paid into (or came out of) an asset's account: account, payment, its booking there
    # ... and, where that was a transfer (its row is the account's, no category's): account -> the category either side names -> month
    # -> amount. An investment that has no account of its own yet knows its payments only by their categories (investments.flows)
    paid_with: Dict[str, Dict[str, Dict[str, float]]] = defaultdict(lambda: defaultdict(lambda: defaultdict(float)))
    noncash: List[dict] = []                              # moved between two accounts that are no bank accounts: no payment, no row
    seen_pair: Set[int] = set()
    paired: Set[int] = set()
    # A contribution or withdrawal between two of your areas that you also booked against a manual account of this area (your
    # capital account at home -- a participation or receivable --, the partner's capital account in the company -- a liability):
    # opposite amount, at most COUNTER_DAYS apart (over a month end: money in transit) -- the money went into (came out of) that account, the net worth
    # stays; not a change in value. Only offline accounts, never a car or a depot; one payment to one booking only: first where
    # the account is tied to the other area (an account mirror into it, its participation, its name in the account or booking),
    # then the rest -- a booking that two payments could claim stays as it was.
    pool: Dict[int, List[Tx]] = defaultdict(list)
    for o in in_root:
        if claimable(o) and mate.get(o.id) is None:
            pool[_cents(o.amount)].append(o)
    claims_by: List[Tuple[Tx, List[Tx], List[Tx]]] = []
    rivals: Dict[int, List[Tx]] = defaultdict(list)      # amount in cents -> payments that pair by amount alone (no IBAN of yours)
    for amount_, lst in by_amount.items():
        for r in lst:
            m_ = mate.get(r.id)
            if (by_cat[r.id] or pairable(r)) and (m_ is None or (m_.account_uuid != r.account_uuid and roles.get(m_.account_uuid) != "cash"
                                                                  and m_.account_uuid in ledger.accounts and ledger.accounts[m_.account_uuid].offline)):
                rivals[amount_].append(r)
    for t in in_root:
        p_t = partner.get(t.id)
        if roles.get(t.account_uuid) != "cash" or mate.get(t.id) is not None or p_t is None:
            continue
        name = beteiligungs_gruppen.get(p_t) or areas.get(p_t)
        if not name or name == self_name or (p_t in ledger.accounts and foreign_currency(ledger.accounts[p_t])) \
                or paid_for_something(t):
            continue                                     # paid for something, or into another currency: no contribution
        c = [o for o in pool.get(-_cents(t.amount), []) if abs((o.booking_date - t.booking_date).days) <= COUNTER_DAYS]
        lk = [o for o in c if tied(o, name)]
        # a booking not tied to that area which a payment without an IBAN could just as well belong to (the opposite amount, as
        # near or nearer, within PAIR_DAYS -- unpaired, or paired by amount alone with another booking by hand: among many of
        # one amount the pairs may have shifted by one) is not this payment's: it stays as it was, the payment a plain
        # contribution -- on both sides (found by a night's random case: 3.17.16)
        # ... nor one that names the very counterparty such a payment names and this payment does not (a friend's loan booked
        # a day after his payment, a transfer to the children's area on the day itself: the name says whose it is, not the
        # day -- the night's cash flow cases, 3.17.89)
        named = lambda r, o: bool((o.name or "").strip()) and (r.name or "").strip().casefold() == o.name.strip().casefold() \
            and (t.name or "").strip().casefold() != o.name.strip().casefold()
        c = [o for o in c if o in lk or not any(
            abs((r.booking_date - o.booking_date).days) <= (PAIR_DAYS if named(r, o) else min(PAIR_DAYS, abs((o.booking_date - t.booking_date).days)))
            for r in rivals.get(_cents(t.amount), ()))]
        if c:
            claims_by.append((t, lk, c))
    # in steps by distance (the same day, up to PAIR_DAYS, up to COUNTER_DAYS), each with the tied accounts first, and within a
    # step day by day: what is clear in an earlier step is out of the later ones -- of two payments the nearer one takes the
    # booking, but a tied account a day further beats one that is not (a contribution every week stays linked; a mirrored
    # booking that came days later is found all the same)
    reserved: Dict[int, Tx] = {}
    tied_ids = {o.id for _, lk, _ in claims_by for o in lk}
    windows = ((0,), range(1, PAIR_DAYS + 1), range(PAIR_DAYS + 1, COUNTER_DAYS + 1))
    for phase, limit in ((p_, l_) for w_ in windows for p_ in (1, 2) for l_ in w_):
        used = {o.id for o in reserved.values()}
        lists = [(t, [o for o in (lk if phase == 1 else [x for x in c if x.id not in tied_ids])
                      if o.id not in used and abs((o.booking_date - t.booking_date).days) <= limit])
                 for t, lk, c in claims_by if t.id not in reserved]
        n_claims = Counter(o.id for _, c in lists for o in c)
        for t, c in lists:
            if len(c) == 1 and n_claims[c[0].id] == 1:
                reserved[t.id] = c[0]
        # several payments claim the same bookings and nobody else does: if the payments are alike (same account, amount,
        # day and other side -- two transfers of one amount on one day) and at least as many as the bookings, or the bookings
        # are alike (same account, amount and day) and at least as many as the payments, which went into which makes no
        # difference -- each takes one, in order
        alike: Dict[frozenset, List[Tuple[Tx, List[Tx]]]] = defaultdict(list)
        for t, c in lists:
            if c and t.id not in reserved:
                alike[frozenset(o.id for o in c)].append((t, c))
        for ids, members in alike.items():
            if len(members) + len(ids) < 3 or any(n_claims[i] != len(members) for i in ids):
                continue
            same_t = len({(t.account_uuid, _cents(t.amount), t.booking_date, partner.get(t.id)) for t, _ in members}) == 1
            same_o = len({(o.account_uuid, _cents(o.amount), o.booking_date) for o in members[0][1]}) == 1
            if not ((same_t and len(ids) <= len(members)) or (same_o and len(members) <= len(ids))):
                continue
            books = sorted({o.id: o for o in members[0][1]}.values(), key=lambda o: (o.booking_date, o.id))
            for (t, _), o in zip(sorted(members, key=lambda m: m[0].id), books):
                reserved[t.id] = o

    def counter_booking(t: Tx, mk: str) -> Optional[Tx]:
        o = reserved.get(t.id)
        if o is None:
            return None
        # its change in value (in the month of the counter-booking): what it moved by beyond this money
        stake_in[o.account_uuid][month_key(o.booking_date)] += -t.amount
        if month_key(o.booking_date) != mk:              # over a month end (paid on the 30th, booked or arrived on the 1st): in transit
            out_, in_ = (t, o) if t.amount < 0 else (o, t)
            pairs.append((out_.booking_date, in_.booking_date, -out_.amount, out_.account_uuid, in_.account_uuid, out_.id, in_.id))
        return o

    def counter_row(t: Tx, mk: str, other: str, cb: Tx) -> None:
        """A payment between two of your areas that went into (came out of) an account of this one, by that account's kind: a
        participation or a loan granted under investing, a liability under financing (a company: from its partners, yours: a
        loan taken up or repaid). Named \"<other area>: <account>\"; its counter-booking is behind the figure too."""
        ca = ledger.accounts[cb.account_uuid]
        r_c = roles.get(ca.uuid, "other")
        row, kind = "Einlage/Entnahme %s / %s" % (other, nm(ca)), "external"
        if r_c in ("participations", "receivables"):
            sec, grp = "investing", _grp(INVEST_GROUPS, r_c)
        elif company:
            sec, grp = "financing", _grp(FIN_GROUPS, "partners")
        else:                                            # a loan of yours: taken up and repaid apart (never a negative loan taken up)
            sec, grp = "financing", _grp(FIN_GROUPS, "drawdown" if t.amount > 0 else "repayment")
            row, kind = row + (" / Aufnahme" if t.amount > 0 else " / Tilgung"), ("drawdown" if t.amount > 0 else "repayment")
        R.add(sec, row=row, mk=mk, amount=t.amount, account=ca.uuid, kind=kind, nw=False, lbl=("cf_einlage_auf", other, nm(ca)), **grp)
        R.ids[(sec, row)][mk].append(cb.id)

    def property_row(t: Tx, cat: str, obj: str, mk: str, det: str) -> None:
        """Rent or costs of a property: by the category's sum (a subcategory such as "Hausgeld"); on the property's own category
        by the booking."""
        inc = (t.amount > 0) if (cat in objekte or not cat) else totals.get(cat, 0.0) > 0
        sec = "income" if inc else "expenses"
        row = "%s · %s" % (obj, "Miete" if inc else "Kosten")
        R.add(sec, row, row, mk, t.amount, ord=POS["rental" if inc else "property_costs"][2] + 0.5, property_name=obj, detail=det,
              lbl=("cf_objekt_miete" if inc else "cf_objekt_kosten", obj))

    counter_ids = {o.id for o in reserved.values()}      # counter-bookings of payments between your areas (counter_row)
    # the other side of a payment, written in the asset's account with the payment's own category ("Ausschüttung" on the bank and,
    # as its value falls by it, on the participation): the payment counts, once -- there it is a change in value. Taken for income
    # of its own, the two undid each other: nothing was earned
    echoes: Set[int] = set(repeated)                     # (and on the account of a debt or a partner: paid_back)
    said_by: Dict[Tuple[str, int], List[Tx]] = defaultdict(list)
    for x in in_root:
        if x.category_path and (roles.get(x.account_uuid) == "cash" or x.id in stands):
            said_by[(norm_cat(x.category_path), _cents(x.amount))].append(x)
    for o in sorted((o for o in in_root if o.category_path and roles.get(o.account_uuid) in ASSET_LIKE and o.id not in stands), key=lambda o: (o.booking_date, o.id)):
        near_ = [x for x in said_by.get((norm_cat(o.category_path), -_cents(o.amount)), ()) if abs((x.booking_date - o.booking_date).days) <= PAIR_DAYS]
        if near_:
            x = min(near_, key=lambda x: (abs((x.booking_date - o.booking_date).days), x.id))
            said_by[(norm_cat(x.category_path), _cents(x.amount))].remove(x)
            echoes.add(o.id)
    mine_pos, rules = my_choices(config), ruling(config)

    @lru_cache(maxsize=None)                             # (asked for every such booking, of a few categories)
    def says_value(cat: str, role: str) -> bool:
        """A category that says no more there than that the account changed in value: by its name (value_change) -- in an asset's
        account also one whose words name nothing Kontor knows ("Immobilie", "Korrektur"), or a property's own category: nothing
        is earned or paid in such an account by itself. Not one you gave a position, itself or by its group."""
        by = rules(cat)                                  # (its own choice or its group's: chosen for a group is chosen for each category in it)
        if by and not rules.default(cat):
            return mine_pos[by] == "value"
        branch = property_branch(cat, objekte)
        rel = below(said(cat), branch) if branch else said(cat)
        if value_change(rel or ""):
            return True
        if role not in ASSET_ROLES or position_of(cat, config, totals, company, form, branch)[1]:      # (a cash box kept by hand: "Diverses" is spent)
            return False
        return not rel or not (recognised_position(rel, False, company, form, bool(branch)) or recognised_position(rel, True, company, form, bool(branch)))

    def own_category(t: Tx) -> Tuple[Optional[str], Optional[str]]:
        """(position, property) of the category of a booking in an account that is no bank account: a category counts in every
        account (only without one does Kontor work it out) -- not a transfer's, nor on Kontor's own bookings or on the
        counter-booking of a payment (the payment counts)."""
        cat = norm_cat(t.category_path)
        if not cat or is_transfer(cat) or (own_booking(t) and not mirrored(t)) or t.id in counter_ids or t.id in echoes \
                or (t.id not in stands and says_value(cat, roles.get(t.account_uuid, "other"))):
            return None, None
        return place(cat)

    def category_row(t: Tx, pos: Optional[str], obj: Optional[str], mk: str) -> bool:
        """Income or an expense by the category, as a bank booking would count (a property's in its rows) -- e.g. what a landlord
        kept of a deposit for damage, booked out of the receivable. Saving, a repayment, a contribution or "leave out" need a
        payment: not here."""
        if obj:
            property_row(t, norm_cat(t.category_path), obj, mk, norm_cat(t.category_path))
        elif pos == "capital_income":
            capital_row(t, mk, norm_cat(t.category_path))
        elif earned(pos):
            row, key = position_row(pos, company)
            R.add(POS[pos][0], row, row, mk, t.amount, ord=POS[pos][2], lbl=(key,), detail=norm_cat(t.category_path))
        else:
            return False
        return True

    def capital_row(t: Tx, mk: str, det: str) -> None:
        """Interest and dividends received: investing, a group of their own (DRS 21) -- they raise net worth as income does."""
        R.add("investing", row=POS["capital_income"][1], mk=mk, amount=t.amount, kind="capital_income", nw=True,
              lbl=("pos_capital_income",), detail=det, **_grp(INVEST_GROUPS, "capital_income"))

    charged: Dict[str, Dict[str, List[Tx]]] = defaultdict(lambda: defaultdict(list))      # loan -> month -> its interest bookings

    def own_row(t: Tx, acc: Account, role: str, mk: str) -> None:
        """A booking of an account that is no bank account (loan, receivable, asset): interest, income or an expense by its
        category, or a change of its value. Interest and the category come with the account's other side -- the debt repaid,
        the receivable paid back, the asset sold -- which holds the booking too: a click on it shows what it stands against (interest
        the bank added to the loan, no money moved: the repayment row's counter-figure)."""
        nonlocal unclear
        loan = role in ("liabilities", "receivables")
        name = nm(acc)
        if not loan and role not in ASSET_LIKE:
            R.add("unclear", "Konto ohne Position", name + " (Position unbekannt)", mk, t.amount, kind="unclear", tx=t.id,
                  lbl=("cf_position_unbekannt", name), glbl=("cf_konto_ohne_position",)); unclear += 1
            return
        pos, obj = own_category(t)
        named = pos is not None and t.id in stands       # (its category says what it was for: before any word of its text)
        interest = loan and ((_is_cost(t, cost_words) and not named) or (not obj and (pos == "loan_interest" or (role == "receivables" and pos == "capital_income"))))
        if interest and role == "liabilities":
            R.add("financing", row=name + " / Zinsen", mk=mk, amount=t.amount, account=acc.uuid, kind="interest", nw=True, lbl=("cf_name", name), **_grp(FIN_GROUPS, "interest"))
            charged[acc.uuid][mk].append(t)
        elif interest:
            # interest on a loan you granted is investment income like any interest received (user, 2026-11-25) -- under
            # investing with it (DRS 21, user 2026-11-26); interest you pay stays with financing
            capital_row(t, mk, norm_cat(t.category_path))
        elif named and not obj and pos == "saving":      # a purchase somebody else paid for you: as if the bank had
            saving_row(t, norm_cat(t.category_path), mk)
        elif not category_row(t, pos, obj, mk):
            R.add("valuation", name, name, mk, t.amount, account=acc.uuid, kind="account", nw=True)
            return
        if pos is not None:
            R.aside[t.id] = "interest" if interest else "cat"
        if role == "liabilities" and not interest and t.amount < 0:      # a bill booked as owed: a debt taken up (never a negative repayment)
            R.add("financing", row=name + " / Aufnahme", mk=mk, amount=-t.amount, account=acc.uuid, kind="drawdown", nw=False, lbl=("cf_name", name), tx=t.id, **_grp(FIN_GROUPS, "drawdown"))
        elif role == "liabilities":
            R.add("financing", row=name + " / Tilgung", mk=mk, amount=-t.amount, account=acc.uuid, kind="repayment", nw=False, lbl=("cf_name", name), tx=t.id, **_grp(FIN_GROUPS, "repayment"))
        elif role == "receivables":
            R.add("investing", row=name + " / Rückzahlung", mk=mk, amount=-t.amount, account=acc.uuid, kind="payback", nw=False, lbl=("cf_name", name), tx=t.id, **_grp(INVEST_GROUPS, "receivables"))
        else:
            R.add("investing", row=name, mk=mk, amount=-t.amount, account=acc.uuid, kind="account", nw=False, tx=t.id, **_grp(INVEST_GROUPS, role))

    def saving_row(t: Tx, cat: str, mk: str) -> None:
        """Money put aside, or into (out of) an investment, by its category."""
        # where it went: your choice for the recipient, else the category's account (or "no account in MoneyMoney" set
        # for the category), else -- where nothing is set for the category -- the area's only depot (an account of another
        # area does not count here). "extern": an account not in MoneyMoney -- the money leaves the net worth. Without a
        # known account the money goes out of the cash flow and stands as "without target account" among the changes in
        # value, where it takes out what a depot rose by it.
        key = party_key(t)
        parts = cat.split(" / ")
        c_to = next((kat_zu_konto[" / ".join(parts[:i])] for i in range(len(parts), 0, -1) if " / ".join(parts[:i]) in kat_zu_konto), None)
        buy = buy_kind(cat)
        for i in range(len(parts), 0, -1) if not c_to else ():         # below an investment's branch (the nearest): its account, by itself
            up = " / ".join(parts[:i])
            if up in objekte:          # a property's: its purchase and building work only
                c_to = obj_konto.get(up) if buy else None
                break
            if up in inv_konto:
                c_to = inv_konto[up]
                break
        e_to = emp_zu_konto.get(key)
        # the costs of a purchase (notary, land transfer tax) go into no depot: without your choice they leave the net worth
        # Kontor sees, as "no account in MoneyMoney" (3.17.85; before, the area's only depot took them as paid in)
        # The price of a property or a company share goes into no depot either (3.17.87): with a counter-booking in the
        # asset's account it is found as any transfer, without one it stands as "without target account" until you name it.
        # What selling it cost: as what buying it cost. Its sale and building work: as the price -- into (out of) the property's
        # account, never a depot
        costs = buy in ("costs", "sale_costs")
        auto = (c_to, "category") if takes(c_to) else (None, "external") if c_to == "external" or (costs and not c_to) \
            else (None, "") if buy and not c_to \
            else (depots[0], "depot") if len(depots) == 1 and not c_to else (None, "")
        if auto == (None, "") and not c_to and not buy:          # else: the one account without bookings at the paying bank
            bank = at_own_bank(t)
            auto = (bank, "bank") if bank else auto
        # (an account you chose that takes nothing: no target -- not Kontor's own choice in its place)
        target, how = (None, "external") if e_to == "external" else (e_to, "recipient") if takes(e_to) else (None, "") if e_to in root_leaves else auto
        kind = roles.get(target, "saving_group") if target else "saving_group"          # the kind of the account it goes into, else "saving"
        # one row per category -- what your choice per recipient sends elsewhere has a row of its own (its account, its
        # effect on the net worth); the category's row keeps its name (the key of your planning and of its budget) --
        # also where "no account in MoneyMoney" is your choice for the category itself: only its label says so then
        zeile, lbl = cat, None
        if how == "external":
            zeile, lbl = (cat if c_to == "external" else cat + " → extern"), ("cf_anlage_extern", cat)
        elif how == "recipient" and target != auto[0]:
            zeile = "%s → %s" % (cat, nm(ledger.accounts[target]))      # (by its path where another account of the area has its name)
        R.add("investing", row=zeile, mk=mk, amount=t.amount, account=target, kind="category", nw=how == "external",
              **({"lbl": lbl} if lbl else {}), **_saving_grp(kind, company))
        row_to[zeile].add(target)
        if auto[1] == "bank":                 # (also where your choice for the recipient is the same account: its row is this one)
            by_bank.add(zeile)
        if target:
            paid_into(target, mk, t)
        elif how != "external":
            no_target[mk] += t.amount
        note_recipient(t, key, cat, target, how, auto)

    # Money moved into (or out of) an account that has balances only -- a depot, a fixed deposit, a P2P account: its other
    # side is no booking, so nothing pairs. A booking without a category of its own (none, or a transfer's without a counterpart)
    # is recognised (user, 2026-11-25: "as widely as possible, also where I do not categorise"): by your choice for the
    # recipient, or by what it says (a securities trade, a savings plan, an ISIN beside a word of buying, a fixed deposit ...)
    # -- into the one such account at the booking's own bank, else the one its words name, else the area's only one. An
    # estimate: listed with the recipients (Cashflow-Positionen), where you change it. Not by how you categorised the
    # recipient before: a broker's invoice is no saving (test_an_estimate_is_never_saving_or_repayment).
    held = [u for u in sorted(root_leaves) if u in ledger.accounts and verlauf.get(u) == "balances" and roles.get(u) in ASSET_LIKE]
    bank_of = lambda u: re.sub(r"\D", "", ledger.accounts[u].bank_code or "")

    def held_account(t: Tx, kind: str, weak: bool = False) -> Optional[str]:
        """The account without bookings a move of this kind goes into: of its kind (a trade: securities; a fixed deposit:
        fixed investments) the one at the bank the booking names (its counter IBAN, without one the booking's own bank), else
        the one whose name the booking says, else -- said outright -- the only one of its kind."""
        of_kind = [u for u in held if roles.get(u) == ("term_investments" if kind == "term" else "securities")]
        iban = (t.counter_iban or "").replace(" ", "").upper()
        own = bank_of(t.account_uuid)
        at = [u for u in of_kind if len(bank_of(u)) >= 4 and (iban[4:4 + len(bank_of(u))] == bank_of(u) if iban else bank_of(u) == own)]
        if len(at) == 1:
            return at[0]
        if weak:
            return None
        said = name_words((t.name or "") + " " + (t.purpose or ""))
        named = [u for u in (at or of_kind) if said & name_words(ledger.accounts[u].name)]
        return named[0] if len(named) == 1 else of_kind[0] if len(of_kind) == 1 and not at else None

    def at_own_bank(t: Tx) -> Optional[str]:
        """Saving under a category, paid without a counter IBAN -- a savings plan or a trade the bank runs itself from your
        account there (a broker's cash account): the money never left that bank, so it went into your one account without
        bookings there (of the kind its words say, where they say one). For where the area's only depot does not settle it:
        several depots, one saving category for all of them, each bought from its own bank's account. With a counter IBAN it
        stays a proposal (_savings_list): money sent to another bank may go into more than the depot there."""
        own = bank_of(t.account_uuid)
        if (t.counter_iban or "").strip() or len(own) < 4:
            return None
        kind = said_move(fold_text(" ".join((t.name or "", t.purpose or "", t.booking_text or ""))))[0]
        at = [u for u in held if bank_of(u) == own and takes(u)
              and (not kind or roles.get(u) == ("term_investments" if kind == "term" else "securities"))]
        return at[0] if len(at) == 1 else None

    def note_recipient(t: Tx, key: str, cat: str, target: Optional[str], how: str, auto: Tuple[Optional[str], str]) -> None:
        """A booking whose money goes where no booking shows it, kept by its recipient (for the list under Cashflow-Positionen)."""
        sv = savings.get(key)
        if sv is None:
            sv = savings[key] = {"key": key, "name": (t.name or t.purpose or t.booking_text)[:80], "iban": (t.counter_iban or "").replace(" ", "").upper()[:34],
                                 "count": 0, "sum": 0.0, "date_from": t.booking_date.isoformat(), "date_to": t.booking_date.isoformat(),
                                 "categories": [], "target": target, "how": how, "auto_target": auto[0], "auto_how": auto[1], "ids": [],
                                 "open": 0, "open_categories": [],
                                 # your choice for him as this report counted it ("": none, or an account that is gone) -- the
                                 # list tells by it that a choice just saved is not in the report yet
                                 "chosen": emp_zu_konto.get(key, "")}
        sv["count"] += 1
        if not target and how == "":               # where it went is not known: open (also beside bookings that have a target)
            sv["open"] += 1
            if cat and cat not in sv["open_categories"]:
                sv["open_categories"].append(cat)
        if len(sv["ids"]) < 500:                   # the bookings behind it (a click shows them)
            sv["ids"].append(t.id)
        sv["sum"] = round(sv["sum"] + t.amount, 2)
        sv["date_from"], sv["date_to"] = min(sv["date_from"], t.booking_date.isoformat()), max(sv["date_to"], t.booking_date.isoformat())
        if cat and cat not in sv["categories"]:
            sv["categories"].append(cat)
        if not cat:
            sv["estimated"] = sv.get("estimated", 0) + 1          # of them: without a category (Kontor's estimate)
        # by category: the recipient's bookings may go to different accounts (the same account found another way is no mix)
        if sv["target"] != target or (not target and sv["how"] != how):
            sv["how"], sv["target"] = "mixed", None
        if (sv["auto_target"], sv["auto_how"]) != auto:
            sv["auto_how"], sv["auto_target"] = "mixed", None

    def unseen(t: Tx, transfer: bool) -> Optional[Tuple[Optional[str], str, Optional[str]]]:
        """(account or None, how, Kontor's own estimate) for a booking whose other side is an account without bookings -- None:
        not such a booking. how: "recipient" / "external" (your choice), "estimated", "" (a move, but into which account?).
        transfer: it has a transfer's category (and no counterpart). Your choice for the recipient counts for his transfers
        and for what says it is a move -- never for the rest he sends without a category (an invoice, a dividend, a fee)."""
        kind, weak = said_move(fold_text(" ".join((t.name or "", t.purpose or "", t.booking_text or ""))))
        est = held_account(t, kind, weak) if kind else None
        if not transfer and (not kind or (weak and est is None)):
            return None
        e_to = emp_zu_konto.get(party_key(t))
        if e_to == "external":
            return None, "external", est
        if takes(e_to):
            return e_to, "recipient", est
        if e_to in root_leaves:                          # an account you chose that takes nothing: open, not Kontor's estimate in its place
            return None, "", est
        if est:
            return est, "estimated", est
        return (None, "", None) if transfer or held else None

    # money back under a category that undoes a payment of the same amount within ten days (a returned debit): no loan taken up
    neg_by: Dict[Tuple[str, int], List[Tx]] = defaultdict(list)
    for o in in_root:
        if o.amount < 0 and o.category_path:
            neg_by[(norm_cat(o.category_path), int(round(-o.amount * 100)))].append(o)
    undone: Set[int] = set()
    for o in sorted((o for o in in_root if o.amount > 0 and o.category_path), key=lambda o: o.booking_date):
        cands = neg_by.get((norm_cat(o.category_path), int(round(o.amount * 100)))) or []
        n = next((n for n in cands if abs((o.booking_date - n.booking_date).days) <= 10), None)
        if n is not None:
            undone.add(o.id)
            cands.remove(n)
    loan_no_account: Dict[str, float] = defaultdict(float)     # taken up and repaid by category: the debt is in no account
    prop_marks = [(n, property_marks(n)) for n in props]
    generic: List[bool] = []

    def generic_rent() -> bool:
        """You book rent or a property's costs under a category of their own that belongs to no property: estimates stay beside
        it (the property's calculation would plan them a second time)."""
        if not generic:
            generic.append(any(c and place(c)[0] in ("rental", "property_costs") and not place(c)[1] for c in totals))
        return generic[0]

    def estimated_property(t: Tx) -> Optional[str]:
        """The property a booking without a category belongs to: the one its name or purpose names, else the area's only one."""
        text = property_marks(" ".join((t.name or "", t.purpose or "", t.booking_text or "")))
        named = [n for n, m in prop_marks if m[0] and marks_fit(m, text)]
        return named[0] if len(named) == 1 else props[0] if len(props) == 1 and not named else None

    # A lender's account that credits only the repayment part of a rate (the interest it keeps is no booking there; the user
    # knows accounts that credit the whole rate and book the interest apart -- those pair as transfers -- and asked for the
    # others to work as well, 2026-11-25). The rate left the bank without a counterpart and says which loan it is for: its
    # IBAN (or a mark); else, only without a category of its own (none, a transfer's, a repayment's): the loan's number in
    # its text, or a word for a loan there (_RATE_SAID) and a word of the loan's name no other loan has, or such a word and
    # the area has one loan only. The loan has one credit that can be its part: within PAIR_DAYS_IBAN days, less than the rate (not below
    # a twentieth), without a counterpart or a category of its own, not booked by Kontor, not taken back, not the amount
    # of another payment that could be its counterpart -- and the loan books no interest or fee near it, and no credits
    # that are the whole rate, in one or in parts. Of several credits the one that names the account the rate left; as many
    # rates as credits go in the order of their days; else nothing is split. Where two payments want the same credit, the
    # one that names the loan best has it; equal ones leave it. The credit is the repayment, the rest of the rate the
    # interest. Never a capital account or a deposit owed back.
    part_of: Dict[int, Tx] = {}                          # the rate -> the loan's credit
    part_done: Set[int] = set()
    # The whole rate credited on the loan in parts (repayment and interest as credits of their own, the interest charged apart):
    # one transfer -- the credits near the rate that add up to it, two to four, none of them the whole rate and none another
    # rate's (it stood under "unclear", the credits as a change in value)
    in_parts: Dict[int, List[Tx]] = {}                   # the rate -> the loan's credits that make it up
    parts_done: Set[int] = set()
    claimed = {r_.id for r_ in reserved.values()}       # bookings by hand a payment to another area took
    lone = lambda x: mate.get(x.id) is None and x.id not in reserved and x.id not in claimed
    capital = shareholder_ids(ledger, roles)
    by_loan: Dict[str, List[Tx]] = {u: [] for u in sorted(root_leaves) if roles.get(u) == "liabilities" and u in ledger.accounts
                                    and u not in capital and "kaution" not in fold_text(ledger.accounts[u].name)}
    paid: Dict[int, List[Tx]] = defaultdict(list)       # cents -> payments from the bank without a counterpart
    own_cat = lambda x: bool(x.category_path) and not is_transfer(x.category_path) and place(norm_cat(x.category_path))[0] != "repayment"
    for x in in_root:
        if x.account_uuid in by_loan:
            by_loan[x.account_uuid].append(x)
        elif roles.get(x.account_uuid) == "cash" and x.amount < 0 and lone(x) and not own_cat(x):
            paid[int(round(-x.amount * 100))].append(x)       # (one with a category of its own is no counterpart of a credit)
    close = lambda a, b: abs((a.booking_date - b.booking_date).days) <= PAIR_DAYS_IBAN
    loan_no = {u: re.sub(r"\D", "", ledger.accounts[u].account_number or "") for u in by_loan}
    loan_words = {u: name_words(ledger.accounts[u].name) - _LOAN_GENERIC for u in by_loan}
    for u in by_loan:                                    # a word two loans share names neither
        loan_words[u] = {w for w in loan_words[u] if not any(w in name_words(ledger.accounts[v].name) for v in by_loan if v != u)}

    def rate_for(t: Tx) -> Tuple[Optional[str], int]:
        """(the loan account a payment says it is a rate of, how surely) -- (None, 0): none, or not one alone."""
        p_t = partner.get(t.id)
        if p_t is not None:
            return (p_t, 4) if p_t in by_loan else (None, 0)
        text = " ".join((t.name or "", t.purpose or ""))
        low = fold_text(text)
        if (t.counter_iban and own_ibans_.get(t.counter_iban)) or own_cat(t):
            return None, 0                               # it names another account of yours, or you gave it a category
        digits = re.sub(r"[^0-9a-z]", "", low)
        said = [u for u in by_loan if len(loan_no[u]) >= 6 and loan_no[u] in digits]
        if len(said) == 1:
            return said[0], 3
        if not _RATE_SAID.search(low):
            return None, 0                               # it says nothing of a loan
        said = [u for u in by_loan if loan_words[u] & name_words(text)] if not said else []
        if len(said) == 1:
            return said[0], 2
        return (next(iter(by_loan)), 1) if not said and len(by_loan) == 1 else (None, 0)

    could: Dict[int, List[Tx]] = {}                      # the rate -> the credits that can be its part
    rates: Dict[int, Tuple[Tx, str, int]] = {}          # the rate, its loan, how surely
    for t in in_root:
        if t.amount >= 0 or roles.get(t.account_uuid) != "cash" or not by_loan or not lone(t):
            continue
        p_t, sure = rate_for(t)
        if p_t is None:
            continue
        cents = int(round(-t.amount * 100))
        near = [x for x in by_loan[p_t] if close(x, t)]
        got = [x for x in near if x.amount > 0.005 and lone(x)]
        whole = any(int(round(x.amount * 100)) == cents for x in got)
        if not whole and 1 < len(got) <= 4 and int(round(sum(x.amount for x in got) * 100)) == cents \
                and not any(x.id in parts_done for x in got) and not any(own_booking(x) for x in got):
            in_parts[t.id] = got
            parts_done.update(x.id for x in got)
            continue
        if any(x.amount < 0 and _is_cost(x, cost_words) for x in near):
            continue                                     # the loan books its interest itself: nothing to split
        if whole or (len(got) > 1 and int(round(sum(x.amount for x in got) * 100)) == cents):
            continue                                     # the whole rate was credited (in one, or in parts)
        c = [x for x in got if -t.amount * 0.05 <= x.amount < -t.amount - 0.005 and (not x.category_path or is_transfer(x.category_path))
             and not own_booking(x) and not _is_cost(x, cost_words)
             and not any(y.id != t.id and close(y, x) for y in paid.get(int(round(x.amount * 100)), ()))
             and not any(y.amount == -x.amount and close(y, x) for y in by_loan[p_t])]
        named = [x for x in c if x.counter_iban and own_ibans_.get(x.counter_iban) == t.account_uuid]
        if c:
            could[t.id], rates[t.id] = (named if len(named) == 1 else c), (t, p_t, sure)
    by_day = lambda x: (x.booking_date, x.id)
    for i in sorted(could):                              # as many rates as credits (a rate made up for): in the order of their days
        ids = {x.id for x in could[i]}
        same = sorted((rates[k][0] for k in could if rates[k][1:] == rates[i][1:] and {x.id for x in could[k]} == ids), key=by_day)
        if len(ids) > 1 and len(same) == len(ids):
            for t, x in zip(same, sorted(could[i], key=by_day)):
                could[t.id] = [x]
    wants: Dict[int, List[Tuple[int, Tx]]] = defaultdict(list)      # the credit -> (how surely, the payment) that want it
    credit: Dict[int, Tx] = {}
    for i, c in could.items():
        if len(c) == 1:
            wants[c[0].id].append((rates[i][2], rates[i][0]))
            credit[c[0].id] = c[0]
    for i, ws in wants.items():
        top = max(sure for sure, _ in ws)
        best = [t for sure, t in ws if sure == top]
        if len(best) == 1:
            part_of[best[0].id] = credit[i]
            part_done.add(i)

    def named_by(*sides: Tx) -> str:
        """The category that says what was moved between two accounts: the first that names a purchase or a sale, else the first there
        is -- "Umbuchung" says nothing."""
        said = [norm_cat(x.category_path) for x in sides if x.category_path and not by_cat.get(x.id)]
        return next((c for c in said if buy_kind(c)), said[0] if said else "")

    def direct(*sides: Tx) -> dict:
        cat = named_by(*sides)
        return dict({"category": cat} if cat else {}, **({"costs": True} if cat and buy_kind(cat) == "costs" else {}))

    # (part of a price booked in the asset's account as one: no pair, so each account shows its change in value -- the investment
    # and the register know what the loan paid of it)
    lent_part: Set[int] = set()
    for t, o in lent_in_whole(in_root, roles, mate, partner, kept, cost_words,
                              lambda x: bool(x.category_path) and buy_kind(norm_cat(x.category_path)) in ("price", "costs", "improvement"), shareholder_ids(ledger, roles), stands):
        noncash.append({"month": month_key(t.booking_date), "from": t.account_uuid, "to": o.account_uuid, "amount": -t.amount, **direct(t, o)})
        into.append((o.account_uuid, t, o))
        lent_part.add(t.id)

    for t in in_root:
        R.cur = t.id                                     # every row added for it holds it (a click shows the bookings behind a figure)
        acc = ledger.accounts[t.account_uuid]
        role = roles.get(acc.uuid, "other")
        mk = month_key(t.booking_date)
        o = mate.get(t.id)
        if o is not None and role not in ("cash", "ignore") and t.amount > 0 and roles.get(o.account_uuid) not in ("cash", "ignore"):
            # e.g. a loan the bank paid to the seller, booked on the loan and on the property: no money of yours moved, so the cash
            # flow shows nothing -- kept for the investment's account (investments.py: paid by the loan), in the month it was lent
            noncash.append({"month": month_key(o.booking_date), "from": o.account_uuid, "to": t.account_uuid, "amount": t.amount, **direct(o, t)})
            asset, loan = (t, o) if role in ASSET_LIKE else (o, t)
            if roles.get(asset.account_uuid) in ASSET_LIKE:
                into.append((asset.account_uuid, asset, loan))
        if t.id in lent_direct or t.id in lent_part:     # (each account changed its value, together nothing: no payment of yours)
            name = row_name.get(acc.uuid, acc.name)
            R.add("valuation", name, name, mk, t.amount, account=acc.uuid, kind="account", nw=True)
            continue
        if o is not None and month_key(o.booking_date) != mk and "cash" not in (role, roles.get(o.account_uuid)):
            o = None                                     # e.g. loan and asset a month apart: no money in transit
        if o is not None and role == "cash":
            paired.add(t.id)                             # one side of a transfer: needs no category
        if o is not None and o.id not in seen_pair:
            seen_pair.update({t.id, o.id})
            if month_key(o.booking_date) != mk:                   # over a month end: money in transit
                out_, in_ = (t, o) if t.amount < 0 else (o, t)
                pairs.append((out_.booking_date, in_.booking_date, -out_.amount, out_.account_uuid, in_.account_uuid, out_.id, in_.id))
        p = partner.get(t.id)
        if role == "ignore":
            continue
        if role != "cash":
            if o is not None or t.id in part_done or t.id in parts_done:
                continue                                 # the other side (or the bank account) shows the transfer
            own_row(t, acc, role, mk)
            continue
        if t.id in part_of:                              # a rate of which the loan credits only the repayment (see above)
            x = part_of[t.id]
            name = nm(ledger.accounts[x.account_uuid])
            paired.add(t.id)
            R.add("financing", row=name + " / Tilgung", mk=mk, amount=-x.amount, account=x.account_uuid, kind="repayment", nw=False, lbl=("cf_name", name),
                  **_grp(FIN_GROUPS, "repayment"))
            R.add("financing", row=name + " / Zinsen", mk=mk, amount=round(t.amount + x.amount, 2), account=x.account_uuid, kind="interest", nw=True,
                  lbl=("cf_name", name), **_grp(FIN_GROUPS, "interest"))
            if month_key(x.booking_date) != mk:          # credited in another month: that part is in transit over the month end
                pairs.append((t.booking_date, x.booking_date, x.amount, t.account_uuid, x.account_uuid, t.id, x.id))
            continue
        if t.id in in_parts:                             # the whole rate credited in parts: repaid; interest charged apart counts as such
            xs = in_parts[t.id]
            name = nm(ledger.accounts[xs[0].account_uuid])
            paired.add(t.id)
            R.add("financing", row=name + " / Tilgung", mk=mk, amount=t.amount, account=xs[0].account_uuid, kind="repayment", nw=False, lbl=("cf_name", name),
                  **_grp(FIN_GROUPS, "repayment"))
            for x in xs:
                if month_key(x.booking_date) != mk:      # credited in another month: in transit over the month end
                    pairs.append((t.booking_date, x.booking_date, x.amount, t.account_uuid, x.account_uuid, t.id, x.id))
            continue
        if o is not None:                                # transfer within the area
            o_role = roles.get(o.account_uuid, "other")
            pacc = ledger.accounts[o.account_uuid]
            if o_role == "cash":
                continue
            pname = nm(pacc)
            if o_role in ASSET_LIKE:
                cat = named_by(t, o)
                cost = bool(cat) and buy_kind(cat) == "costs"      # (what buying it cost stays apart from its price)
                R.add("investing", row=cat if cost else pname, mk=mk, amount=t.amount, account=pacc.uuid, kind="category" if cost else "account", nw=False,
                      **_grp(INVEST_GROUPS, o_role))
                if cat and not cost:
                    paid_with[pacc.uuid][cat][mk] += t.amount
                inbound[pacc.uuid][mk] += -t.amount
                into.append((pacc.uuid, t, o))
            elif o_role == "receivables":
                R.add("investing", row=pname + " / Rückzahlung", mk=mk, amount=t.amount, account=pacc.uuid, kind="payback", nw=False,
                      lbl=("cf_name", pname), **_grp(INVEST_GROUPS, "receivables"))
            elif o_role == "liabilities" and t.amount > 0:      # paid out by the lender: a loan taken up (never "negative repayment")
                R.add("financing", row=pname + " / Aufnahme", mk=mk, amount=t.amount, account=pacc.uuid, kind="drawdown", nw=False,
                      lbl=("cf_name", pname), **_grp(FIN_GROUPS, "drawdown"))
            elif o_role == "liabilities":
                R.add("financing", row=pname + " / Tilgung", mk=mk, amount=t.amount, account=pacc.uuid, kind="repayment", nw=False,
                      lbl=("cf_name", pname), **_grp(FIN_GROUPS, "repayment"))
            else:
                R.add("unclear", "Umbuchung", "Umbuchung nach " + pname, mk, t.amount, kind="unclear", tx=t.id,
                      lbl=("cf_umbuchung_mit", pname), glbl=("cf_umbuchung",)); unclear += 1
            continue
        if p is not None and p in depots:               # into a depot valued by its balances: its valuation takes the rest
            pacc = ledger.accounts[p]
            R.add("investing", row=nm(pacc), mk=mk, amount=t.amount, account=p, kind="account", nw=False, **_grp(INVEST_GROUPS, "securities"))
            inbound[p][mk] += -t.amount
            into.append((p, t, None))
            if named_by(t):
                paid_with[p][named_by(t)][mk] += t.amount
            continue
        if p is not None and p in root_leaves and takes(p) and t.category_path and not by_cat[t.id] \
                and place(norm_cat(t.category_path))[0] == "saving":
            # saving its IBAN says went into an asset of the area kept by its bookings (an old depot whose bookings only keep
            # its balance, a property): paid into it, as into a category's account -- its bookings say its worth, the rest is its
            # change in value. Before the category's account and your choice for the recipient: the IBAN says where it went
            pacc = ledger.accounts[p]
            kind = roles.get(p) if roles.get(p) in INVEST_GROUPS else "other"
            cat = named_by(t)
            cost = buy_kind(cat) == "costs"               # (as with its booking there: what buying it cost stays apart from its price)
            R.add("investing", row=cat if cost else nm(pacc), mk=mk, amount=t.amount, account=p, kind="category" if cost else "account", nw=False, **_grp(INVEST_GROUPS, kind))
            paid_into(p, mk, t)
            if not cost:
                paid_with[p][cat][mk] += t.amount
            continue
        if p is not None and p in root_leaves:          # an account of the area, but its booking is missing
            R.add("unclear", "Umbuchung", "Umbuchung nach %s ohne Gegenbuchung" % nm(ledger.accounts[p]), mk, t.amount, kind="unclear", tx=t.id,
                  lbl=("cf_ohne_gegenbuchung", nm(ledger.accounts[p])), glbl=("cf_umbuchung",)); unclear += 1
            continue
        if p is not None and p in ledger.accounts and foreign_currency(ledger.accounts[p]):    # into another currency
            name = ledger.accounts[p].name
            R.add("investing", row="Fremdwährung " + name, mk=mk, amount=t.amount, account=p, kind="external", nw=True,
                  lbl=("cf_name", name), **_grp(INVEST_GROUPS, "foreign"))
            continue
        pa = areas.get(p) if p is not None else None
        same = pa is not None and pa == self_name
        guess = None
        if p is not None and not same and (pa is not None or p in beteiligungs_gruppen) and not by_cat[t.id]:
            # between two of your areas, but paid for something (a salary, rent): it counts in the position you chose for its
            # category or its name clearly says (not "other") -- without a category by the words of its purpose (estimated).
            # Everything else between areas is a contribution or withdrawal. A profit distribution is investment income, from
            # your own company as from any other (user, 2026-11-24): its value falls by it at the same time -- booked against
            # your participation by the rule for it, a change in value -- as a share's price falls by its dividend.
            c0, g0, yours = between_position(t)
            if paid_for(g0):
                p, guess = None, (None if c0 else g0)
            elif c0 and g0 is None and not yours:
                # a category Kontor does not know and you did not place: shown under "other" on the positions page, but between
                # your areas it counts as a contribution or withdrawal -- named there, so that the difference is no surprise
                unsure[c0] = unsure.get(c0, 0.0) + abs(t.amount)
        if p is not None and not same and p in beteiligungs_gruppen:   # a company: its participation (if held here) takes it
            g = beteiligungs_gruppen[p]
            st = stakes.get(g)
            cb = counter_booking(t, mk)                # booked against an account by you: that, else the participation
            if cb:
                counter_row(t, mk, g, cb)
            elif st:
                stake_in[st][mk] += -t.amount
                R.add("investing", row="Einlage/Entnahme " + g, mk=mk, amount=t.amount, account=st, kind="external", nw=False,
                      lbl=("cf_name", g), **_grp(INVEST_GROUPS, "participations"))
            else:
                R.add("investing", row="Einlage/Entnahme " + g, mk=mk, amount=t.amount, kind="external", nw=True,
                      lbl=("cf_name", g), **_grp(INVEST_GROUPS, "participations"))
            continue
        if p is not None and not same and pa is not None:             # another area of yours
            cb = counter_booking(t, mk)
            if cb:
                counter_row(t, mk, pa, cb)
            elif company:
                R.add("financing", row="Einlagen/Entnahmen Gesellschafter", mk=mk, amount=t.amount, kind="external", nw=True,
                      lbl=("cf_einlagen_gesellschafter",), **_grp(FIN_GROUPS, "partners"))
            else:
                R.add("investing", row="Einlage/Entnahme " + pa, mk=mk, amount=t.amount, kind="external", nw=True,
                      lbl=("cf_name", pa), **_grp(INVEST_GROUPS, "areas"))
            continue
        if p is not None:
            R.add("unclear", "Umbuchung", "Umbuchung nach " + ledger.accounts[p].path, mk, t.amount, kind="unclear", tx=t.id,
                  lbl=("cf_umbuchung_mit", ledger.accounts[p].path), glbl=("cf_umbuchung",)); unclear += 1
            continue
        hit = unseen(t, bool(by_cat[t.id])) if (by_cat[t.id] or not t.category_path) and guess is None else None
        if hit is not None:
            target, how, est = hit
            cat0 = norm_cat(t.category_path)
            note_recipient(t, party_key(t), cat0, target, how, (est, "depot" if est else ""))
            if target:
                kind = roles.get(target) if roles.get(target) in INVEST_GROUPS else "other"
                R.add("investing", row=nm(ledger.accounts[target]), mk=mk, amount=t.amount, account=target, kind="account", nw=False, **_grp(INVEST_GROUPS, kind))
                paid_into(target, mk, t)
                continue
            if how == "external" and cat0:               # a transfer to no account in MoneyMoney: the money leaves the net worth
                R.add("investing", row=cat0 + " → extern", mk=mk, amount=t.amount, kind="category", nw=True, lbl=("cf_anlage_extern", cat0),
                      **_saving_grp("saving_group", company))
                continue
            # (open -- a move, but into which account -- or "no account" for a booking without a category: counted as before,
            # as a transfer without its counterpart or as income or an expense)
        if by_cat[t.id]:
            R.add("unclear", "Umbuchung", "Umbuchung ohne erkannten Partner", mk, t.amount, kind="unclear", tx=t.id,
                  lbl=("cf_ohne_partner",), glbl=("cf_umbuchung",)); unclear += 1
            continue
        # income and expenses: by position (MoneyMoney's category assigned to it), a property's in its own rows
        # without a category: the one your categories suggest (learned), else Kontor's estimate by the words -- shown as estimated
        sec = "income" if t.amount > 0 else "expenses"
        cat = norm_cat(t.category_path)
        mine = bool(cat)
        if not cat and learned and guess is None:
            hit = suggest_category(learned, t)
            cat = norm_cat(hit["category"]) if hit else ""
            if cat and is_transfer(cat):                 # learned from transfers: no estimate (a counterpart was not found)
                R.add(sec, "Ohne Kategorie", "Ohne Kategorie", mk, t.amount, ord=900, lbl=("cf_ohne_kategorie",))
                continue
        if cat:
            pos, obj = place(cat)
        else:
            pos, obj = guess or guess_position(t, company), None
            if pos and not fits(pos, form, company):     # one the area's legal form cannot have (revenue of a GbR that only lets): other
                pos = "other_income" if t.amount > 0 else "other_expenses"
            if props and ((pos == "rental" and t.amount > 0) or (pos == "property_costs" and t.amount < 0)) and not generic_rent():
                obj = estimated_property(t)          # rent and costs of a property, estimated like the rest
            if pos == "housing" and company and objekte and t.amount < 0:    # a landlord: costs of the building
                pos = "property_costs"
        # an estimate only ever counts as income or expense (or interest) -- never as saving, repayment, transfer or left out
        if pos is None or pos not in POS or (not mine and pos in ("saving", "repayment", "ignore", "partners")):
            R.add(sec, "Ohne Kategorie", "Ohne Kategorie", mk, t.amount, ord=900, lbl=("cf_ohne_kategorie",))
            continue
        det = cat if mine else ""                        # "" = without a category in MoneyMoney (estimated)
        if obj:
            property_row(t, cat, obj, mk, det)
            continue
        psec, prow, pord = POS[pos]
        if pos == "ignore":
            ignored[mk] += t.amount
            ignored_ids[mk].append(t.id)
        elif pos == "saving":
            saving_row(t, cat, mk)
        elif pos == "repayment" and t.amount > 0 and t.id not in undone:
            # money in under a repayment category: a loan paid out -- taken up, never a negative repayment
            R.add("financing", row="Darlehensaufnahme", mk=mk, amount=t.amount, kind="drawdown", nw=False, lbl=("cf_g_aufnahme",), detail=det,
                  **_grp(FIN_GROUPS, "drawdown"))
            loan_no_account[mk] += t.amount
        elif pos in ("repayment", "loan_interest"):
            if pos == "repayment":
                loan_no_account[mk] += t.amount
            R.add("financing", row=prow, mk=mk, amount=t.amount, kind="interest" if pos == "loan_interest" else "repayment", nw=pos == "loan_interest",
                  lbl=("pos_" + pos,), detail=det, **_grp(FIN_GROUPS, "interest" if pos == "loan_interest" else "repayment"))
        elif pos == "partners":
            # payments to and from partners outside your areas: a company's equity (financing); yours: money put into or taken
            # out of a company Kontor does not keep (investing) -- neither income nor expense
            if company:
                R.add("financing", row="Einlagen/Entnahmen Gesellschafter", mk=mk, amount=t.amount, kind="external", nw=True,
                      lbl=("cf_einlagen_gesellschafter",), detail=det, **_grp(FIN_GROUPS, "partners"))
            else:
                R.add("investing", row="Einlagen & Entnahmen", mk=mk, amount=t.amount, kind="external", nw=True, lbl=("pos_partners",),
                      detail=det, **_grp(INVEST_GROUPS, "participations"))
        elif pos == "capital_income":
            capital_row(t, mk, det)
        else:
            row, key = position_row(pos, company)
            R.add(psec, row, row, mk, t.amount, ord=pord, lbl=(key,), detail=det)

    R.cur = None
    # Interest charged to a loan in a month in which less than that was credited to it (nothing: due at its end, deferred; or a
    # rate below its interest) raises the debt: what is left of it above the credits is taken up -- never a "repayment above
    # zero", as with a loan paid out. By the loan account's own bookings, not by the month's net: a rate that left the bank
    # in one month and its interest in the next is still a rate (the independent check of 3.17.87). The repayment row keeps
    # what it was for the plan (plan_hist): the usual payment, and a debt that keeps growing by its interest.
    R.plan_hist = {}
    for u, per in charged.items():
        key = ("financing", nm(ledger.accounts[u]) + " / Tilgung")
        if key not in R.vals or roles.get(u) != "liabilities":
            continue
        credits: Dict[str, float] = defaultdict(float)
        for x in ledger.transactions(u):
            if x.booked and x.amount > 0:
                credits[month_key(x.booking_date)] += x.amount
        before = dict(R.vals[key])
        for mk, ts in per.items():
            more = round(min(max(R.vals[key].get(mk, 0.0), 0.0), max(-sum(x.amount for x in ts) - credits.get(mk, 0.0), 0.0)), 2)
            if more >= 0.005:
                R.vals[key][mk] -= more
                name = nm(ledger.accounts[u])
                for i, x in enumerate(ts):
                    R.add("financing", row=name + " / Aufnahme", mk=mk, amount=more if i == 0 else 0.0, account=u, kind="drawdown", nw=False, lbl=("cf_name", name),
                          tx=x.id, **_grp(FIN_GROUPS, "drawdown"))
                R.plan_hist[key] = before
    for u, fm, op in openings:
        name = nm(ledger.accounts[u])
        R.add("valuation", name, name + " / Anfangssaldo", fm, op, account=u, kind="opening", nw=True, lbl=("cf_anfangssaldo", name))
    # a participation took a contribution: what it is worth more (or less) than the money paid in is its valuation
    for st, per in stake_in.items():
        name = nm(ledger.accounts[st])
        for mk, v in per.items():
            R.add("valuation", name, name, mk, -v, account=st, kind="account", nw=True)
    # saving whose account is unknown: out of the net worth Kontor sees, until you name the account (Cashflow-Positionen) --
    # where it did go into a depot, that depot's change in value holds it, and this row takes it out again
    # a loan taken up or repaid by category: its debt is in none of your accounts, so the net worth Kontor sees moves by it
    # (a loan kept by its balances shows the same amount the other way as its change in value)
    for mk, v in loan_no_account.items():
        if abs(v) >= 0.005:
            R.add("valuation", "Darlehen ohne Konto", "Darlehen ohne Konto", mk, round(v, 2), kind="no_account", nw=True,
                  lbl=("cf_darlehen_ohne_konto",), glbl=("cf_darlehen_ohne_konto",))
    # a category whose payments went into accounts of different banks by themselves (or beside open ones): its row stays one
    # (the key of your plan and budget) and names no one account -- as before, when all of them were open; each payment still
    # counts in its own account (paid_into)
    for zeile in by_bank:
        m = R.meta.get(("investing", zeile))
        if m and len(row_to[zeile]) > 1:
            g = _saving_grp("saving_group", company)
            m.update(account=None, group=g["group"], glbl=list(g["glbl"]), ord=g["ord"])
    for mk, v in no_target.items():
        if abs(v) >= 0.005:
            R.add("valuation", "Anlage ohne Zielkonto", "Anlage ohne Zielkonto", mk, round(v, 2), kind="no_target", nw=True,
                  lbl=("cf_anlage_ohne_ziel",), glbl=("cf_anlage_ohne_ziel",))

    if unclear:
        warnings.append(trn("s_n_umbuchungen_unklar", unclear))
    R.pairs = pairs
    R.noncash = noncash
    R.said = {c: said(c) for c in totals if said(c) != c or (property_branch(c, side_by_side) and not property_branch(c, objekte))
              or read_in(c, config, objekte, inv_branches) is True}
    R.into = [(u, t.id, o.id if o is not None else None) for u, t, o in into]
    R.paid_with = {u: {c: {mk: round(a, 2) for mk, a in m.items() if abs(a) >= 0.005} for c, m in cs.items()} for u, cs in paid_with.items()}
    R.paired = paired
    R.reasons = {"ignored": dict(ignored), "ignored_ids": dict(ignored_ids)}
    R.mapped_in = {u: dict(v) for u, v in mapped_in.items()}
    R.saving_recipients = _savings_list(ledger, savings, depots)
    R.uncertain = {c: round(v, 2) for c, v in unsure.items() if abs(v) >= 0.005}
    return R, inbound, warnings


def _savings_list(ledger: Ledger, savings: Dict[str, dict], depots: List[str]) -> List[dict]:
    """The recipients of saving without a counter-booking, largest first, each with Kontor's proposal for its account where it
    is clear (not where you chose one): the one depot of the area at the bank of the recipient's IBAN, else the one whose name
    shares a word with the recipient's. Only a proposal -- it counts once you choose it."""
    words = name_words
    code = {u: re.sub(r"\D", "", ledger.accounts[u].bank_code or "") for u in depots}
    out = []
    for sv in sorted(savings.values(), key=lambda x: (-abs(x["sum"]), x["name"])):
        prop = None
        if sv["how"] not in ("recipient", "external") and len(depots) > 1:      # not where you chose
            at_bank = [u for u in depots if len(code[u]) >= 4 and sv["iban"][4:4 + len(code[u])] == code[u]]
            named = [u for u in depots if words(sv["name"]) & words(ledger.accounts[u].name)]
            prop = at_bank[0] if len(at_bank) == 1 else (named[0] if len(named) == 1 else None)
        out.append(dict(sv, proposal=prop if prop != sv["target"] else None))
    return out


# ---------------------------------------------------------------------------
# Bilanz je Bereich
# ---------------------------------------------------------------------------

def reconcile(sektionen: List[dict], nw: Dict[str, float], liq: Dict[str, Optional[float]], mkeys: List[str], leaves: List[Account],
              roles: Dict[str, str], hist: Dict[str, Dict[str, Optional[float]]], R: "Rows", ledger: Ledger, months: List[Tuple[int, int]],
              today: date, ids_out: Optional[Dict[str, Dict[str, List[int]]]] = None) -> Dict[str, dict]:
    """Check of the cash flow against the balance sheet, month by month: the rows that change the net worth add up to its change,
    the cash rows to the change of the liquid accounts (with money in transit). A difference is split into its reasons
    ([text key, amount, detail]); what no reason explains is shown as such -- never left out. ids_out (when given) gets the
    bookings behind the reasons, per check and month (left out; a transfer in transit: its side in the month)."""
    reasons = getattr(R, "reasons", None) or {}
    ignored = reasons.get("ignored") or {}
    ignored_ids = reasons.get("ignored_ids") or {}
    liquid = {a.uuid for a in leaves if roles.get(a.uuid) == "cash"}
    # transfers over a month end with a side that is no bank account: the bank side counts in its month, the money in transit
    # counts as liquid in the balance sheet until it arrives
    mixed = [p for p in (getattr(R, "pairs", None) or []) if not (p[3] in liquid and p[4] in liquid)]
    transit_mixed, _ = _transit_from(ledger, months, mkeys, mixed, today) if mixed else ({mk: 0.0 for mk in mkeys}, [])
    names = {a.uuid: a.name for a in leaves}
    out: Dict[str, dict] = {}
    for i, mk in enumerate(mkeys):
        if i == 0:
            continue
        prev = mkeys[i - 1]
        rows = [z for sek in sektionen for z in sek["rows"]]
        explained = round(sum(z["amounts"].get(mk, 0.0) for z in rows if z["nw"]), 2)
        cash = round(sum(z["amounts"].get(mk, 0.0) for sek in sektionen if sek["name"] in CASH_SECTIONS for z in sek["rows"]), 2)
        delta = round(nw[mk] - nw[prev], 2)
        dliq = round((liq.get(mk) or 0.0) - (liq.get(prev) or 0.0), 2)
        unknown = sorted(names[u] for u in names
                         if (hist.get(u, {}).get(mk) is None) != (hist.get(u, {}).get(prev) is None))
        g_nw: List[list] = []
        g_liq: List[list] = []
        if abs(ignored.get(mk, 0.0)) >= 0.005:
            g_nw.append(["ue_ignoriert", round(ignored[mk], 2), ""])
            g_liq.append(["ue_ignoriert", round(ignored[mk], 2), ""])
        tm = round(transit_mixed.get(mk, 0.0) - transit_mixed.get(prev, 0.0), 2)
        if abs(tm) >= 0.005:
            g_liq.append(["ue_unterwegs", tm, ""])
        for z in rows:
            if z["account"] in liquid and z["kind"] in ("correction", "depot", "opening") and abs(z["amounts"].get(mk, 0.0)) >= 0.005:
                g_liq.append([{"correction": "ue_korrektur", "opening": "ue_anfangssaldo"}.get(z["kind"], "ue_wert"), round(z["amounts"][mk], 2), names.get(z["account"], "")])

        def rest(gaps: List[list], total: float) -> None:
            left = round(total - sum(g[1] for g in gaps), 2)
            if abs(left) >= 0.01:
                gaps.append(["ue_unbekannt", left, ", ".join(unknown)] if unknown else ["ue_rest", left, ""])
        un = round(delta - explained, 2)
        ab = round(dliq - cash, 2)
        rest(g_nw, un)
        rest(g_liq, ab)
        ids_nw = list(ignored_ids.get(mk) or []) if abs(un) >= 0.01 and abs(ignored.get(mk, 0.0)) >= 0.005 else []
        ids_liq = list(ignored_ids.get(mk) or []) if abs(ab) >= 0.01 and abs(ignored.get(mk, 0.0)) >= 0.005 else []
        if abs(ab) >= 0.01 and abs(tm) >= 0.005:          # a transfer over a month end: the side booked in this month
            ids_liq += [i for p in mixed if len(p) > 6 for d, i in ((p[0], p[5]), (p[1], p[6])) if month_key(d) == mk and month_key(p[0]) != month_key(p[1])]
        if ids_out is not None:
            for k, v in (("check_cash", ids_liq), ("check_nw", ids_nw)):
                if v:
                    ids_out.setdefault("\u001f" + k, {})[mk] = v
        out[mk] = {"delta_nw": delta, "explained": explained, "unexplained": un, "reasons": g_nw if abs(un) >= 0.01 else [],
                   "delta_cash": dliq, "cash_flow_sum": cash, "diff_cash": ab, "reasons_cash": g_liq if abs(ab) >= 0.01 else [],
                   "n_liq": len(ids_liq), "n_nw": len(ids_nw)}
    return out


def build_dataset(ledger: Ledger, config: dict, state: dict, today: date, bereich: dict, roles: Dict[str, str],
                  rule_warnings: Optional[List[str]] = None, progress: Optional[Callable[[float, str], None]] = None,
                  learned: Optional[dict] = None) -> dict:
    """bereich: {"id", "name", "kind", "share", "leaves": [Account]}; learned: patterns from your categories (categorize)"""
    step = progress or (lambda f, t: None)
    order = ledger.order()                      # Konten in der Reihenfolge von MoneyMoney
    bcfg = config.get("balance", {}) or {}
    leaves: List[Account] = [a for a in bereich["leaves"] if roles.get(a.uuid) not in OFF_BALANCE]
    # accounts in another currency: not converted (no exchange rates, no estimate) -- shown apart, in their currency
    foreign = [a for a in leaves if foreign_currency(a)]
    leaves = [a for a in leaves if not foreign_currency(a)]
    ausserhalb_accs = [a for a in bereich["leaves"] if roles.get(a.uuid) == "contingent"] + foreign
    leaf_ids = {a.uuid for a in leaves}
    back = int(bcfg.get("months_back", 0) or 0)
    if back <= 0:
        # from the first booking on -- never from after today: an area whose only booking is still pending or dated ahead (a
        # standing order next month) has the running month, not none (it stopped with "list index out of range")
        first_tx = min(min((t.booking_date for t in ledger.txs if t.account_uuid in leaf_ids and t.booked), default=today), today)
        hist_cfg = state.get("history") or {}
        mm_cfg = state.get("history_mm") or {}
        first_hist = min((k for u in leaf_ids for k in list(hist_cfg.get(u) or {}) + list(mm_cfg.get(u) or {})
                          if isinstance(k, str) and MONTH_KEY.fullmatch(k)), default=None)          # (a key that is no month: never a first month)
        if first_hist and first_hist < month_key(first_tx):
            first_tx = date(int(first_hist[:4]), int(first_hist[5:]), 1)
        y0, m0 = first_tx.year, first_tx.month
    else:
        y0, m0 = add_months(today, -back)
    months = months_between(date(y0, m0, 1), today)
    mkeys = ["%04d-%02d" % ym for ym in months]
    snapshots = state.get("snapshots", {}) or {}
    historie = state.get("history", {}) or {}
    verlauf_cfg: Dict[str, str] = {}
    for ref, v in (bcfg.get("history_source") or {}).items():
        try:
            verlauf_cfg[ledger.resolve(ref).uuid] = v
        except KeyError:
            pass

    step(0.05, tr("s_monatsstaende"))
    historie_mm = state.get("history_mm") or {}
    kept: Dict[str, List[str]] = {}
    hist, warn_h, quelle, fortgeschrieben = balance_history(ledger, leaves, months, snapshots, historie, verlauf_cfg, today, config, historie_mm,
                                                            state.get("history_mm_start") or {}, kept)
    step(0.3, tr("s_zahlungsstroeme"))
    areas = area_names(ledger, config)
    company = bereich.get("kind") == "company"
    learned_sig = None
    if learned:
        learned_sig = learned.get("_sig") or hashlib.sha1(json.dumps(learned.get("rules") or [], sort_keys=True, default=str).encode()).hexdigest()
    objekte = {str(im.get("category")): str(im.get("name") or "") for im in config.get("real_estate") or []
               if isinstance(im, dict) and im.get("category") and str(im.get("area") or "") == str(bereich.get("id"))}
    props = tuple(sorted(str(im.get("name") or "") for im in config.get("real_estate") or []
                         if isinstance(im, dict) and str(im.get("area") or "") == str(bereich.get("id"))))
    ckey = (lang(), getattr(ledger, "_kat_sig", None), str(bereich.get("id") or ""), back <= 0, tuple(a.uuid for a in leaves), json.dumps(roles, sort_keys=True),
            json.dumps(config.get("cashflow") or {}, sort_keys=True, default=str), tuple(months[0]) if months else None,
            tuple(months[-1]) if months else None, len(months), tuple(sorted(quelle.items())), company, area_form(bereich), learned_sig, tuple(sorted(objekte.items())), props,
            json.dumps([sorted(areas.items()), config.get("companies"), config.get("account_mirrors"),
                        # (a property's account takes its purchase, an investment's what goes under its branch: classify, obj_konto, inv_konto)
                        [[im.get("category"), im.get("property_account"), im.get("area"), im.get("categories"), im.get("loan_accounts")] for im in config.get("real_estate") or [] if isinstance(im, dict)],
                        [[iv.get("categories"), iv.get("accounts"), iv.get("area"), iv.get("loans")] for iv in config.get("investments") or [] if isinstance(iv, dict)]],
                       sort_keys=True, default=str))
    cache = ledger.__dict__.setdefault("_classify_cache", {})
    if ckey in cache:
        R, inbound, warn_c = cache[ckey][0].copy(), copy.deepcopy(cache[ckey][1]), copy.deepcopy(cache[ckey][2])        # Bereich unveraendert (z. B. Verlauf eines anderen Bereichs geaendert)
    else:
        R, inbound, warn_c = classify(ledger, leaves, roles, config, months, quelle, areas, company, objekte, learned, str(bereich.get("id") or ""), props,
                                       area_form(bereich))
        if len(cache) > 24:
            cache.clear()
        cache[ckey] = (R.copy(), copy.deepcopy(inbound), copy.deepcopy(warn_c))
    # bank bookings that are one side of a transfer in this area (Kategorien -> Zuordnen leaves them out)
    ledger.__dict__.setdefault("_paired", {})[str(bereich.get("id"))] = set(getattr(R, "paired", ()) or ())
    step(0.85, tr("x_bilanz"))
    inactive, inactive_auto = inactive_accounts(ledger, leaves, hist, mkeys, config, today, state.get("accounts_since"))
    limits = activity_limits(ledger, leaves, hist, mkeys, today, state.get("accounts_since"))

    # Konten mit Kontostaende-Verlauf: Depots -> Bewertung = Wertaenderung - Zufluesse;
    # andere Konten -> Korrektur = Saldoaenderung - eigene Buchungen (nur dort, wo ein eingetragener Stand abweicht)
    row_name = row_names(leaves)                 # an account in the names of its rows (its own name, unless shared), as in classify
    for acc in leaves:
        if quelle.get(acc.uuid) == "balances":
            h = hist[acc.uuid]
            name = row_name[acc.uuid]
            own: Dict[str, float] = defaultdict(float)
            if not acc.portfolio:
                for t in ledger.transactions(acc.uuid):
                    own[month_key(t.booking_date)] += t.amount
            for i, mk in enumerate(mkeys):
                if i == 0:
                    continue
                delta = (h[mk] or 0.0) - (h[mkeys[i - 1]] or 0.0)
                if acc.portfolio:
                    val = round(delta - inbound[acc.uuid].get(mk, 0.0), 2)
                    first = fortgeschrieben.get(acc.uuid)
                    if abs(val) >= 0.005 and first and mk <= first:      # no balance known before: the first one carried back -- its own row
                        R.add("valuation", name, name + " / unbekannt", mk, val, account=acc.uuid, kind="depot", nw=True,
                              lbl=("cf_wert_unbekannt", name, month_short(first)))      # "vor Nov 26", as the note on it says
                    elif abs(val) >= 0.005:
                        R.add("valuation", name, name, mk, val, account=acc.uuid, kind="depot", nw=True)
                else:                                   # saving you sent there without a booking counts as paid in
                    val = round(delta - own.get(mk, 0.0) - ((getattr(R, "mapped_in", None) or {}).get(acc.uuid) or {}).get(mk, 0.0), 2)
                    if abs(val) >= 0.005:
                        R.add("valuation", name, name + " / Korrektur Kontostand", mk, val, account=acc.uuid, kind="correction", nw=True,
                              lbl=("cf_korrektur", name))

    # Bilanzzeilen nach Positionen ("illiquid": fixed by position, ILLIQUID_DEFAULT -- cash and securities count as available)
    bilanz_rows: List[dict] = []
    pos_sums: Dict[str, Dict[str, float]] = {}
    partners = shareholder_ids(ledger, roles) if bereich.get("kind") != "private" else None
    for role in ROLES:
        if role in OFF_BALANCE:
            continue
        accs = [a for a in leaves if roles.get(a.uuid) == role]
        if not accs:
            continue
        werte = {mk: round(sum((hist[a.uuid][mk] or 0.0) for a in accs), 2) for mk in mkeys}
        pos_sums[role] = werte
        bilanz_rows.append({"id": "pos:" + role, "name": role_label(role), "path": role_label(role), "depth": 0, "group": True,
                            "role": role, "illiquid": role in ILLIQUID_DEFAULT, "depot": False, "offline": False, "inactive": False,
                            "liabilities_side": role == "liabilities", "amounts": werte, "count": len(accs),
                            "inactive_list": sum(1 for a in accs if a.uuid in inactive)})
        for a in sorted(accs, key=lambda x: order.get(x.uuid, 10**9)):
            row = {"id": a.uuid, "name": a.name, "path": a.path, "depth": 1, "group": False, "role": role,
                   "illiquid": role in ILLIQUID_DEFAULT, "depot": a.portfolio, "offline": a.offline, "inactive": a.uuid in inactive,
                   "liabilities_side": role == "liabilities", "history_source": quelle.get(a.uuid, "transactions"), "projected_before": fortgeschrieben.get(a.uuid),
                   "amounts": {mk: hist[a.uuid][mk] for mk in mkeys}}
            if owed_as(a, role, partners):
                row["owed_as"] = owed_as(a, role, partners)
            if a.uuid in kept:                           # a depot's months without a balance of their own: the last one known before stands there
                row["kept_months"] = kept[a.uuid]
            if row_name[a.uuid] != a.name:               # its name in the cash flow's rows, where another account has its name (row_names)
                row["row_name"] = row_name[a.uuid]
            if a.portfolio:
                wp = depot_holdings(a, row["amounts"], mkeys, today, state, (getattr(ledger, "portfolios", None) or {}).get(a.uuid), config)
                if wp:
                    row["securities"] = wp
            bilanz_rows.append(row)
    # Geld unterwegs (Umbuchung ueber das Monatsende) zaehlt zur Liquiditaet; sonst knickt das Nettovermoegen am Monatsende ein
    transit, transit_details = transit_series(ledger, leaves, roles, months, quelle, today, getattr(R, "pairs", None))
    if any(abs(v) >= 0.005 for v in transit.values()):
        grp = next((r for r in bilanz_rows if r["id"] == "pos:cash"), None)
        if grp is None:
            grp = {"id": "pos:cash", "name": role_label("cash"), "path": role_label("cash"), "depth": 0, "group": True,
                   "role": "cash", "illiquid": False, "depot": False, "offline": False, "inactive": False, "liabilities_side": False,
                   "amounts": {mk: 0.0 for mk in mkeys}, "count": 0, "inactive_list": 0}
            bilanz_rows.insert(0, grp)
            pos_sums = {"cash": grp["amounts"], **pos_sums}
        idx = max(i for i, r in enumerate(bilanz_rows) if r["role"] == "cash") + 1
        bilanz_rows.insert(idx, {"id": "transit", "name": tr("s_geld_unterwegs"), "path": tr("s_geld_unterwegs"), "depth": 1, "group": False,
                                 "role": "cash", "transit": True, "illiquid": False, "depot": False, "offline": False, "inactive": False,
                                 "liabilities_side": False, "amounts": dict(transit), "transfers": transit_details})
        for mk in mkeys:
            grp["amounts"][mk] = round((grp["amounts"][mk] or 0.0) + transit[mk], 2)
    nw = {mk: round(sum(pos_sums[r][mk] for r in pos_sums), 2) for mk in mkeys}
    aktiva = {mk: round(sum(pos_sums[r][mk] for r in pos_sums if r != "liabilities"), 2) for mk in mkeys}
    passiva = {mk: round(pos_sums.get("liabilities", {}).get(mk, 0.0), 2) for mk in mkeys}
    liquid_nw = {mk: round(nw[mk] - sum((r["amounts"][mk] or 0.0) for r in bilanz_rows if not r["group"] and r["illiquid"]), 2) for mk in mkeys}
    # Ausserhalb des Nettovermoegens: Kapitalkonten (Eigenkapital) und Avale/Buergschaften -- nur zur Information
    ausserhalb = []
    out_role = lambda a: "foreign_currency" if foreign_currency(a) else roles.get(a.uuid)
    for a in sorted(ausserhalb_accs, key=lambda x: (out_role(x) or "", order.get(x.uuid, 10**9))):
        wh, _, _ = account_balance_series(ledger, a, months, verlauf_quelle(a, verlauf_cfg), snapshots, historie.get(a.uuid) or {}, today, config,
                                             historie_mm.get(a.uuid), (state.get("history_mm_start") or {}).get(a.uuid))
        ausserhalb.append({"id": a.uuid, "name": a.name, "path": a.path, "role": out_role(a), "currency": a.currency or "EUR",
                           "amounts": {mk: wh[mk] for mk in mkeys}})

    # Kapitalfluss-Sektionen
    sektionen = []
    cf_ids: Dict[str, Dict[str, List[int]]] = {}         # "section\x1frow" -> month -> bookings (saved apart from the dataset)
    for sec in SECTIONS:
        zeilen = []
        for (s, row), vals in R.vals.items():
            if s != sec:
                continue
            m = R.meta[(s, row)]
            if s == "valuation" and m["kind"] == "account" and all(abs(vals.get(mk, 0.0)) < 0.005 for mk in mkeys):
                continue                                 # an account whose bookings all went with a payment (a contribution booked against it)
            z = {"row": row, "group": m["group"], "account": m["account"], "kind": m["kind"], "nw": m["nw"],
                 "amounts": {mk: round(vals.get(mk, 0.0), 2) for mk in mkeys}}
            for k in ("lbl", "glbl", "ord", "property_name"):
                if m.get(k) is not None:
                    z[k] = m[k]
            if (s, row) in getattr(R, "plan_hist", {}):  # what the plan goes on from, where interest not paid was moved out (classify)
                z["plan_hist"] = {mk: round(R.plan_hist[(s, row)].get(mk, 0.0), 2) for mk in mkeys}
            ids = R.ids.get((s, row))
            if ids:                                      # how many bookings per month (the ids themselves: kept apart, fetched on a click)
                z["n"] = {mk: len(v) for mk, v in ids.items() if v}
                cf_ids[s + "\u001f" + row] = {mk: list(v) for mk, v in ids.items() if v}
            det = R.det.get((s, row))
            if det:                                      # the categories inside a position (largest first)
                z["details"] = sorted(({"category": c, "amounts": {mk: round(v.get(mk, 0.0), 2) for mk in mkeys}} for c, v in det.items()),
                                      key=lambda d: -abs(sum(d["amounts"].values())))
            zeilen.append(z)
        gsum = defaultdict(float)
        gcount = defaultdict(int)
        for z in zeilen:
            gsum[z["group"]] += abs(sum(z["amounts"].values()))
            gcount[z["group"]] += 1
        for z in zeilen:                                 # e.g. "Tilgung" by category beside the loans of the group "Tilgung"
            if sec in ("investing", "financing") and gcount[z["group"]] > 1 and z["row"] == z["group"] and not z.get("account") \
                    and z["kind"] in ("repayment", "interest", "category", "drawdown"):
                z["lbl"] = ["cf_per_kategorie"]
        # the fixed outline first (positions in their order), then the rest by size
        zeilen.sort(key=lambda z: (z.get("ord", 500), -gsum[z["group"]], z["group"], z["row"]))
        sektionen.append({"name": sec, "rows": zeilen})

    ueberleitung = reconcile(sektionen, nw, pos_sums.get("cash") or {}, mkeys, leaves, roles, hist, R, ledger, months, today, cf_ids)

    loans_cfg = {}
    for l in config.get("loans", []) or []:
        try:
            a = ledger.resolve(l["loan_account"])
            z = l.get("interest") or {}
            loans_cfg[a.uuid] = {"name": a.name, "model": z.get("model", "yearly_base"), "rate_list": z.get("rate_list") or [], "kind": l.get("kind", "liability"),
                                 "base_override": dict(z.get("base_override") or {})}          # a base you set for a year: the plan takes it as the rule does
        except KeyError:
            pass

    # accounts saving can go into without a booking there (Cashflow-Positionen: the account per recipient): the area's assets --
    # kept by balances, or by their bookings (a property, a participation: what was paid for it; classify, takes)
    anlage_ziele = [a.uuid for a in sorted(leaves, key=lambda x: order.get(x.uuid, 10**9))
                    if roles.get(a.uuid) in ASSET_LIKE and (quelle.get(a.uuid) == "balances" or not a.portfolio)]
    # ... and any depot valued by its balances, whatever its position: it takes saving by itself (takes). A category's
    # account is chosen from the same list; MoneyMoney's order stays
    anlage_ziele = [a.uuid for a in sorted(leaves, key=lambda x: order.get(x.uuid, 10**9))
                    if a.uuid in anlage_ziele or (a.portfolio and quelle.get(a.uuid) == "balances")]
    warnings = list(rule_warnings or []) + warn_h + warn_c
    if foreign:
        warnings.append(tr("s_fremdwaehrung", ", ".join("%s (%s)" % (a.name, a.currency) for a in foreign)))
    return {
        "created": today.isoformat(),
        "today": today.isoformat(),
        "months": mkeys,
        "actual_until": month_key(today),
        "area": {"id": bereich["id"], "name": bereich["name"], "kind": bereich.get("kind"), "share": bereich.get("share")},
        "balance": {"rows": bilanz_rows, "net_worth": nw, "assets": aktiva, "liabilities_side": passiva,
                   "liquid_net_worth": liquid_nw, "positions": {r: role_label(r) for r in pos_sums}, "outside": ausserhalb},
        "cashflow": {"sections": sektionen, "reconciliation": ueberleitung, "saving_recipients": list(getattr(R, "saving_recipients", None) or []),
                         "uncertain": dict(getattr(R, "uncertain", None) or {}),
                         "saving_targets": anlage_ziele, "noncash": list(getattr(R, "noncash", None) or []), "cf_ids": cf_ids,
                         # (the categories not read by their own name below a branch: as you chose, or one of a property's side by side: whole)
                         **({"said": dict(R.said)} if getattr(R, "said", None) else {}),
                         # (a transfer into an asset's account: what the category beside it says it was for -- investments.flows)
                         **({"paid_with": dict(R.paid_with)} if getattr(R, "paid_with", None) else {})},
        "loan_config": loans_cfg,
        "accounts_inactive": sorted(inactive),
        "accounts_inactive_auto": sorted(inactive_auto),
        "accounts_activity": limits,
        "warnings": warnings,
    }


# ---------------------------------------------------------------------------
# Planung
# ---------------------------------------------------------------------------

_NO_PARTNERS = ("cash", "securities", "term_investments", "real_estate", "tangibles")


def shareholder_ids(ledger: Ledger, roles: Optional[Dict[str, str]] = None) -> Set[str]:
    """Capital and shareholder accounts (by their own name, otherwise their group's): the partners' equity in a company. roles: what the
    accounts are -- one you count as money or as a thing you own (_NO_PARTNERS) is no partner's, whatever it is called."""
    out: Set[str] = set()

    def walk(acc: Account, inherited: bool):
        own = _hint_role(acc.name)
        here = own == "capital_amount" or (own is None and inherited)
        if not acc.group and here and (roles or {}).get(acc.uuid) not in _NO_PARTNERS:
            out.add(acc.uuid)
        for c in acc.children:
            walk(ledger.accounts[c], here)

    for root in ledger.roots():
        walk(root, False)
    return out


def equity_ratio(ledger: Ledger, config: dict, roles: Dict[str, str], bereiche: List[dict], datasets: Dict[str, dict]) -> None:
    """Equity ratio looking through the companies (alpha): equity / (equity + debts) per month, written to
    ds["balance"]["equity_ratio"] with every part, so the calculation can be followed in the interface.

    - Debts: accounts with a negative balance -- not participations (their debts come in through the look-through) and not
      capital or shareholder accounts (equity of the partners, also as loans) -- plus, for each company linked by a
      participation (Booking rules: company area, participation account, share of the area), the share of that company's
      debts, counted the same way (also through its own participations).
    - Equity: net worth; in a company area also the capital and shareholder accounts owed to the partners.
    - The way capital accounts are booked (receivables or participations, one account or two) does not matter: net worth
      stays the same and they are never debts. A company whose accounts are in no area: unknown (nothing is estimated).
    """
    vals: Dict[str, Dict[str, Optional[float]]] = {}
    for ds in datasets.values():
        for r in (ds.get("balance") or {}).get("rows") or []:
            if not r.get("group") and r.get("id") and isinstance(r.get("amounts"), dict):
                vals.setdefault(r["id"], r["amounts"])
    sh = shareholder_ids(ledger, roles)
    links: List[dict] = []
    by_id = {b["id"]: b for b in bereiche}
    for e in config.get("companies") or []:
        b = by_id.get(str((e or {}).get("area")))
        if not b or not e.get("participation") or b.get("share") is None:
            continue
        try:
            tgt = ledger.resolve(e["participation"])
        except (KeyError, TypeError, AttributeError):
            continue
        if tgt.group:
            continue
        accs = [a for a in b["leaves"] if roles.get(a.uuid) not in OFF_BALANCE]
        links.append({"n": len(links), "target": tgt.uuid, "name": b["name"], "share": float(b["share"]), "accounts": accs})
    targets = {lk["target"] for lk in links}

    def look(accs: List[Account], mk: str, seen: frozenset) -> dict:
        ids = {a.uuid for a in accs}
        own, konten, unknown = 0.0, [], []
        for a in accs:
            if a.uuid in sh or a.uuid in targets or roles.get(a.uuid) == "participations":
                continue
            w = vals.get(a.uuid)
            if w is None:
                unknown.append(a.name)
                continue
            v = w.get(mk) or 0.0
            if v < -0.005:
                own += -v
                konten.append([a.name, round(-v, 2)])
        firmen = []
        for lk in links:
            if lk["target"] not in ids or lk["n"] in seen:
                continue
            sub = look(lk["accounts"], mk, seen | {lk["n"]})
            unknown += sub["unknown"]
            firmen.append({"name": lk["name"], "share": lk["share"], "debts": sub["sum"], "pro_rata": exact_part(sub["sum"], lk["share"]),
                           "accounts": sub["accounts"] + [[t["name"], t["pro_rata"]] for t in sub["businesses"]]})
        return {"own": round(own, 2), "accounts": sorted(konten, key=lambda x: -x[1]), "businesses": firmen, "unknown": unknown,
                "sum": round(own + sum(f["pro_rata"] for f in firmen), 2)}

    for b in bereiche:
        ds = datasets.get(b["id"]) or {}
        if "balance" not in ds:
            continue
        accs = [a for a in b["leaves"] if roles.get(a.uuid) not in OFF_BALANCE]
        nw = ds["balance"].get("net_worth") or {}
        ohne = sorted({a.name for a in accs if roles.get(a.uuid) == "participations" and a.uuid not in targets and a.uuid not in sh})
        monate = {}
        for mk in ds.get("months") or []:
            r = look(accs, mk, frozenset())
            kap = 0.0 if b.get("main_area") else sum(max(0.0, -((vals.get(a.uuid) or {}).get(mk) or 0.0)) for a in accs if a.uuid in sh)
            ek = round((nw.get(mk) or 0.0) + kap, 2)
            den = ek + r["sum"]
            monate[mk] = {"quote": round(ek / den, 4) if den > 0.005 and not r["unknown"] else None, "equity_value": ek, "nw": nw.get(mk),
                          "capital_amount": round(kap, 2), "debts": r["sum"], "own": r["own"], "accounts": r["accounts"], "businesses": r["businesses"],
                          "unknown": sorted(set(r["unknown"]))}
        ds["balance"]["equity_ratio"] = {"months": monate, "without_lookthrough": ohne}


def _rate_at(rates: List[dict], day: date) -> Optional[float]:
    best = None
    for r in sorted(rates, key=lambda x: x.get("from_date", "0000-00-00")):
        ab = date.fromisoformat(r["from_date"]) if r.get("from_date") else date(1900, 1, 1)
        if ab <= day:
            best = float(r["percent"])
    return best


# Planning rules on three levels -- the area's default, a position (a row of the cash flow), a category inside it: the deepest
# level that sets a field counts, each field on its own (the method with its amount; the increase). An increase of 0: none.
PLAN_METHODS = ("rolling12", "rolling6", "prev_year", "fix", "yearly_amount", "budget", "none")
PLAN_AREA_METHODS = ("rolling12", "rolling6", "prev_year", "budget", "none")     # the area's default: methods without an amount
# Planning models: the area's default with one click -- for income, and for expenses (with the other rows a method plans:
# investing, financing). Without an increase: the area's rates (Steigerung Einnahmen; Ausgaben, else the inflation).
PLAN_MODELS = {
    "even": {"income": {"method": "rolling12"}, "expenses": {"method": "rolling12"}},
    "careful": {"income": {"method": "prev_year", "increase_percent_pa": 0.0}, "expenses": {"method": "rolling12"}},
    "prev_year": {"income": {"method": "prev_year", "increase_percent_pa": 0.0}, "expenses": {"method": "prev_year", "increase_percent_pa": 0.0}},
    "budget": {"income": {"method": "rolling12"}, "expenses": {"method": "budget"}},
}
PLAN_SIDES = {"income": ("income",), "expenses": ("expenses", "investing", "financing")}     # the sections each side's default plans


def plan_side(section: str) -> str:
    return "income" if section == "income" else "expenses"


def plan_one_off(section: str, z: dict) -> bool:
    """Rows not planned unless you give them a rule (the area's default does not reach them): contributions and withdrawals,
    loans taken up, transfers into or out of accounts, changes in value, what is unclear."""
    return section in ("valuation", "unclear") or z.get("kind") in ("external", "drawdown") or (section == "investing" and z.get("kind") in ("external", "account"))


def _plan_num(v: Any) -> Optional[float]:
    if v is None or isinstance(v, bool) or (isinstance(v, str) and not v.strip()):
        return None
    try:
        f = float(v.replace(",", ".")) if isinstance(v, str) else float(v)
    except (TypeError, ValueError):
        return None
    return f if f == f and abs(f) != float("inf") else None


# % a year a rate of the planning may be (an increase, the inflation, a return, a loan's interest): below -100 % nothing is
# left to shrink (and a month's part of it would be no real number), above the upper end the figures run out of every range.
# The service refuses anything else (service.plan_percent); what a file holds all the same is taken as the nearest end.
PLAN_RATE_MIN, PLAN_RATE_MAX = -100.0, 1000.0


def plan_rate(v: Any, default: float = 0.0) -> float:
    """A rate in % a year as the plan takes it: within PLAN_RATE_MIN ... PLAN_RATE_MAX; no number: the default."""
    f = _plan_num(v)
    return default if f is None else max(PLAN_RATE_MIN, min(PLAN_RATE_MAX, f))


def plan_rule(cfg: Any, area: bool = False) -> dict:
    """The own rule of a position, a category or a side of the area's default -- only what it sets: the method (fixed amount and
    annual amount with their amount) and the increase in % p.a. (0: none)."""
    out: Dict[str, Any] = {}
    if not isinstance(cfg, dict):
        return out
    m = cfg.get("method")
    if m in (PLAN_AREA_METHODS if area else PLAN_METHODS):
        out["method"] = m
        if m in ("fix", "yearly_amount"):
            out["amount"] = _plan_num(cfg.get("amount")) or 0.0
    g = _plan_num(cfg.get("increase_percent_pa"))
    if g is not None:
        out["increase_percent_pa"] = plan_rate(g)
    return out


def plan_defaults(plan: dict) -> Dict[str, dict]:
    """The area's default rule for each side (income; expenses with investing and financing): its method (none set: the
    average of 12 months) and, where set, its increase."""
    d = plan.get("defaults") if isinstance(plan.get("defaults"), dict) else {}
    out = {}
    for side in ("income", "expenses"):
        r = plan_rule(d.get(side), area=True)
        r.setdefault("method", "rolling12")
        out[side] = r
    return out


def plan_model(plan: dict) -> Optional[str]:
    """The planning model the area's default is (None: an own choice)."""
    d = plan_defaults(plan)
    for k, m in PLAN_MODELS.items():
        if all(d[s]["method"] == m[s]["method"] and d[s].get("increase_percent_pa") == m[s].get("increase_percent_pa") for s in ("income", "expenses")):
            return k
    return None


# The running month as it is planned: its key with this mark ("2026-12." beside "2026-12", which stays what is booked so far; in
# the order of months it stands between that and the next). Its amounts are what the month is expected to come to: the plan --
# or what is booked, once that is more (_due). So it follows every read from MoneyMoney by itself, and nothing counts twice:
# the plan goes on from the balance of today, only what is still to come of the month is added to it. Beside each amount stands
# what it is made of: z["plan"]["running"] = {"plan", "booked"}.
RUN = "."


def _due(planned: float, booked: float) -> float:
    """What is still to come of a month's planned amount: the plan less what is booked -- nothing once as much or more is booked;
    never against the plan's direction (nothing planned: nothing to come)."""
    left = round(planned - booked, 2)
    return max(left, 0.0) if planned > 0 else min(left, 0.0) if planned < 0 else 0.0


def _due_parts(planned: List[float], booked: List[float]) -> List[float]:
    """The same for an amount planned for several categories together (a value of your own for the position, a fixed amount or a
    budget they share): what is still to come of the whole, each its part by what it lacks itself. One booked beyond its part
    leaves less for the others -- the whole was planned, not the parts."""
    rest = _due(round(sum(planned), 2), round(sum(booked), 2))
    if not rest:
        return [0.0] * len(planned)
    each = [_due(p, b) for p, b in zip(planned, booked)]
    return _round_group([rest * x + 0.0 for x in _shares(each if any(e * rest > 0 for e in each) else planned, rest)])


def _set_running(p: dict, mk: str, planned: float, booked: float, rest: float) -> None:
    """The running month in a row's plan (p; mk: its key): expected = booked + what is still to come."""
    p["amounts"][mk] = round(booked + rest, 2) + 0.0
    p["running"] = {"plan": round(planned, 2) + 0.0, "booked": round(booked, 2) + 0.0}


def _year_before(mk: str) -> str:
    return "%04d-%s" % (int(mk[:4]) - 1, mk[5:7])


def _year_ago(actual: Dict[str, float], closed: Set[str], planned: Dict[str, float], mk: str) -> Tuple[Optional[float], Optional[str], int]:
    """What "the month a year before" is for the plan month mk: (its amount, the month, years back). The closed month a year
    before, else that month's plan. Never the running month -- it is not complete (on its second day nothing of it is booked
    yet, and the plan a year on was 0): the closed month a year further back instead, with the increase of two years. Neither
    known (before the first month of the data): (None, None, 0) -- planned as the average of the last 12 closed months."""
    ly = _year_before(mk)
    if ly in closed:
        return actual.get(ly, 0.0), ly, 1
    if ly in planned:
        return planned[ly], ly, 1
    ly2 = _year_before(ly)
    if ly2 in closed:
        return actual.get(ly2, 0.0), ly2, 2
    return None, None, 0


def _prev_year_plan(p: dict, actual: Dict[str, float], closed: Set[str], mk: str, average: float, growth: float, i: int) -> float:
    """The plan month mk (the i-th) by the month a year before (_year_ago) and its increase. Where that is not the plain month
    a year before, p["prev"][mk] says what it rests on, for the explanation: {"month", "value", "years": 2} -- the running
    month's place taken by the year before it --, the same with "years": 1 -- your own value for the running month --, or
    {"average": True} -- no such month known: as the average of 12 months plans it (p["base"])."""
    run = p.get("running")
    if run and _year_before(mk) + RUN in p["amounts"] and abs(run["plan"] - p["proposal"][_year_before(mk) + RUN]) >= 0.005:
        p.setdefault("prev", {})[mk] = {"month": _year_before(mk), "value": run["plan"], "years": 1}          # (a value of your own for the running month)
        return run["plan"] * _plan_factor("prev_year", growth, i)
    v, month, years = _year_ago(actual, closed, p["amounts"], mk)
    if v is None:
        p.setdefault("prev", {})[mk] = {"average": True}
        return average * _plan_factor("", growth, i)
    if years != 1:
        p.setdefault("prev", {})[mk] = {"month": month, "value": round(v, 2), "years": years}
    return v * _plan_factor("prev_year", growth, i) ** years


def _round_group(raws: List[float]) -> List[float]:
    """Each value to cents so that they add up to their rounded sum exactly (the cents left over go where rounding cut most)."""
    r = [round(x, 2) for x in raws]
    k = int(round((round(sum(raws), 2) - sum(r)) * 100))
    if k:
        up = k > 0
        for i in sorted(range(len(raws)), key=lambda j: (raws[j] - r[j]) * (1 if up else -1), reverse=True)[:abs(k)]:
            r[i] = round(r[i] + (0.01 if up else -0.01), 2)
    return r


def _shares(weights: List[float], direction: float = 0.0) -> List[float]:
    """Parts of one by the weights. With a direction (the sign of what is shared): only weights in that direction count -- a
    category against it (refunds in an expense position) gets no part; none in it: equal parts. Without one: by their size."""
    ws = [max(w * (1 if direction > 0 else -1), 0.0) for w in weights] if direction else [abs(w) for w in weights]
    tw = sum(ws)
    if tw > 1e-9:
        return [w / tw for w in ws]
    side = [w * direction >= 0 for w in weights] if direction else [True] * len(weights)      # nothing in its direction lately:
    n = sum(side) or len(weights)                                                             # equal parts -- of those not against it
    return [(1.0 / n if (ok or not any(side)) else 0.0) for ok in side] if weights else []


def _plan_basis(method: str, hist: List[float], months: List[str], amount: Optional[float], budget: Optional[float]) -> Tuple[float, dict]:
    """The monthly base of a plan before its increase (every method but prev_year) and what it rests on, for the explanation:
    the months averaged, the budget, the amount. A budget method without a budget in MoneyMoney: the average of 12 months."""
    if method == "none":
        return 0.0, {}
    if method == "fix":
        a = round(float(amount or 0.0), 2)
        return a, {"amount": a, "value": a}
    if method == "yearly_amount":
        a = round(float(amount or 0.0), 2)
        return round(a / 12.0, 2), {"amount": a, "value": round(a / 12.0, 2)}
    info: Dict[str, Any] = {}
    if method == "budget":
        if budget is not None:
            return round(budget, 2), {"budget": round(budget, 2), "value": round(budget, 2)}
        info["fallback"] = True
    n = 6 if method == "rolling6" else 12
    vals = hist[-n:]                    # fewer closed months known (a new area): their average, not a twelfth of their sum
    if not vals:
        return 0.0, dict(info, n=0, value=0.0)
    v = round(sum(vals) / len(vals), 2)
    return v, dict(info, n=len(vals), months=[months[-len(vals)], months[-1]], value=v)


def _plan_factor(method: str, growth: float, i: int) -> float:
    """The increase of the i-th plan month (0: the first; -1: the running month, none yet): month by month; prev_year: one year on the month a year before.
    (Never below -100 % a year: a month's part of less would be no real number.)"""
    base = 1 + max(growth, PLAN_RATE_MIN) / 100.0
    return base if method == "prev_year" else base ** ((i + 1) / 12.0)


def _overrides(cfg: dict, future: List[str]) -> Dict[str, float]:
    """Your own values of a row or category for plan months (what is no number does not count; the running month's is kept
    under its month, as when it was still ahead)."""
    own = cfg.get("amounts") if isinstance(cfg.get("amounts"), dict) else {}
    return {mk: _plan_num(own[mk[:7]]) for mk in future if mk[:7] in own and _plan_num(own[mk[:7]]) is not None}


def plan_position(z: dict, sec: str, cfg: dict, rule: dict, future: List[str], full_months: List[str],
                  budgets: Dict[str, float], row_of_cat: Dict[str, str]) -> None:
    """The plan of one position (z["plan"]) and, where it has categories, of each of them (their "plan"): the position is the
    sum of its categories -- each planned by its own rule, else the position's. rule: the position's own rule resolved
    (method, from, amount, increase, inc_from). A fixed amount, an annual amount or a budget of the position goes to its
    categories that follow it by their share of the last 12 closed months; a budget in MoneyMoney counts for the categories
    beneath it (a budget above several categories when all of them are in this row and planned by budget); a category without
    a budget: the average of 12 months. A value of your own for the position goes to its categories without a value of their
    own by their suggestion.
    future may begin with the running month (RUN): planned without an increase, as the first plan month's month before; its
    amounts are the plan or what is booked, whichever is more -- of what was planned together, together (_due_parts)."""
    key = sec + "/" + z["row"]
    sign = (lambda v: v) if plan_sec(sec, z) == "income" else (lambda v: -abs(v))
    # a fixed or annual amount of an expense is money out, however you write it -- as a budget is (1000 planned +1000, and
    # the month's expenses rose by it); investing and financing go both ways: there the sign you give counts
    outflow = (lambda v: v if v is None else -abs(v) + 0.0) if sec == "expenses" else (lambda v: v)
    closed = set(full_months)
    first = -1 if future and future[0].endswith(RUN) else 0          # (the running month before the first plan month)
    ov = _overrides(cfg, future)
    method, amount, g = rule["method"], outflow(rule.get("amount")), rule["increase"]
    head = {"method": method, "from": rule["from"], "increase": g, "inc_from": rule["inc_from"]}
    if method in ("fix", "yearly_amount"):
        head["amount"] = amount
    dets = [d for d in z.get("details") or [] if isinstance(d, dict)]
    if not dets:                                         # a row of its own (no categories): planned as a whole
        bud = budgets.get(z["row"])
        bud = round(sign(bud), 2) if bud is not None else None
        was = z.get("plan_hist") or z["amounts"]
        basis, info = _plan_basis(method, [was.get(mk, 0.0) for mk in full_months], full_months, amount, bud)
        p = z["plan"] = {"method": method, "amount": amount, "increase_percent_pa": g, "budget": bud,
                         "amounts": {}, "proposal": {}, "overwritten": sorted(ov), "rule": head, "base": info}
        for i, mk in enumerate(future, first):
            if method == "prev_year":
                v = _prev_year_plan(p, z["amounts"], closed, mk, basis, g, i)
            else:
                v = basis * _plan_factor(method, g, i)
            p["proposal"][mk] = round(v, 2) + 0.0            # (+ 0.0: never −0,00 -- an expense that an increase of −100 % takes to nothing)
            p["amounts"][mk] = ov.get(mk, p["proposal"][mk])
            if i < 0:
                b = z["amounts"].get(mk[:7], 0.0)
                _set_running(p, mk, p["amounts"][mk], b, _due(p["amounts"][mk], b))
        return
    ccfg = cfg.get("categories") if isinstance(cfg.get("categories"), dict) else {}
    cats = []
    for d in dets:
        c = d.get("category") or ""
        own_cfg = ccfg.get(c) if isinstance(ccfg.get(c), dict) else {}
        own = plan_rule(own_cfg)
        r = {"method": own["method"], "from": "category", "amount": outflow(own.get("amount"))} if "method" in own else {"method": method, "from": rule["from"], "amount": amount}
        r["increase"], r["inc_from"] = (own["increase_percent_pa"], "category") if "increase_percent_pa" in own else (g, rule["inc_from"])
        hist = [d["amounts"].get(mk, 0.0) for mk in full_months]
        cats.append({"d": d, "cat": c, "r": r, "own": own, "ov": _overrides(own_cfg, future), "hist": hist, "w": sum(hist[-12:]),
                     "base": 0.0, "info": {}, "group": None})
    # a fixed or annual amount of the position: shared by the categories following it
    follow = [c for c in cats if c["r"]["from"] != "category" and c["r"]["method"] in ("fix", "yearly_amount")]
    if follow:
        p0 = _plan_basis(method, [], [], amount, None)[0]
        for c, s in zip(follow, _shares([c["w"] for c in follow], p0)):
            c.update(base=p0 * s + 0.0, group="amount", info={"share": round(s, 4), "of": p0, "of_kind": method, "value": round(p0 * s, 2) + 0.0})      # (+ 0.0: never −0,00)
    # budgets: those of MoneyMoney above or at the categories planned by budget, each shared by the categories beneath it
    users = [c for c in cats if c["r"]["method"] == "budget"]
    row_names = {c["cat"] for c in cats if c["cat"]}
    under = lambda n, b: n == b or n.startswith(b + " / ")

    def own_budgets(names: Set[str]) -> Dict[str, float]:
        """The budgets for these categories of the row: at or above them, all of their categories in this row and among them."""
        o = {b: v for b, v in budgets.items() if any(under(n, b) for n in names)
             and all(r == key for n, r in row_of_cat.items() if under(n, b)) and all(n in names for n in row_names if under(n, b))}
        return {b: v for b, v in o.items() if not any(a != b and under(b, a) for a in o)}
    own_b = own_budgets({c["cat"] for c in users if c["cat"]})
    all_b = own_budgets(row_names)
    pos_budget = round(sum(sign(v) for v in all_b.values()), 2) if all_b else None       # the position's budget (shown beside its method)
    for b, v in own_b.items():
        mine = [c for c in users if c["cat"] and under(c["cat"], b)]
        for c, s in zip(mine, _shares([c["w"] for c in mine], sign(v))):
            c.update(base=sign(v) * s + 0.0, group="budget:" + b, info={"budget": round(sign(v), 2), "share": round(s, 4), "budget_of": b, "value": round(sign(v) * s, 2) + 0.0})
    for c in cats:                                       # the rest: by its own history (a budget method without a budget: Ø 12)
        if c["group"] is None:
            c["base"], c["info"] = _plan_basis(c["r"]["method"], c["hist"], full_months, c["r"]["amount"], None)
    groups: Dict[str, List[dict]] = defaultdict(list)
    for c in cats:
        if c["group"]:
            groups[c["group"]].append(c)
        c["d"]["plan"] = {"method": c["r"]["method"], "amount": c["r"]["amount"], "increase_percent_pa": c["r"]["increase"],
                          "amounts": {}, "proposal": {}, "overwritten": sorted(c["ov"]), "from_position": [],
                          "rule": dict({k: c["r"][k] for k in ("method", "from", "increase", "inc_from")},
                                       **({"amount": c["r"]["amount"]} if c["r"]["method"] in ("fix", "yearly_amount") else {})),
                          "base": c["info"]}
    p = z["plan"] = {"method": method, "amount": amount, "increase_percent_pa": g, "budget": pos_budget, "amounts": {}, "proposal": {},
                     "overwritten": sorted(ov), "rule": head, "cats": len(cats), "own_cats": sum(1 for c in cats if c["own"]), "ignored": []}
    for i, mk in enumerate(future, first):
        raw: Dict[int, float] = {}
        for k, c in enumerate(cats):
            m, gr = c["r"]["method"], c["r"]["increase"]
            if c["group"]:
                raw[k] = c["base"] * _plan_factor("", gr, i)
            elif m == "prev_year":
                raw[k] = _prev_year_plan(c["d"]["plan"], c["d"]["amounts"], closed, mk, c["base"], gr, i)
            else:
                raw[k] = c["base"] * _plan_factor(m, gr, i)
        prop = {k: round(v, 2) + 0.0 for k, v in raw.items()}
        for members in groups.values():                   # a shared amount: its parts add up to it to the cent
            ks = [cats.index(c) for c in members]
            for k, v in zip(ks, _round_group([raw[k] for k in ks])):
                prop[k] = v
        val = {k: cats[k]["ov"].get(mk, prop[k]) for k in prop}
        together = [[cats.index(c) for c in members] for members in groups.values()]          # (planned as one amount: running month)
        if mk in ov:                                     # your value of the position: shared by the categories without a value of their own
            free = [k for k in prop if mk not in cats[k]["ov"]]
            if free:
                rest = ov[mk] - sum(val[k] for k in prop if k not in free)
                ws = [prop[k] for k in free]                 # by their suggestion in the direction of the rest, else their last 12 months
                if not any(w * rest > 0 for w in ws):
                    ws = [cats[k]["w"] for k in free]
                for k, v in zip(free, _round_group([rest * s + 0.0 for s in _shares(ws, rest)])):
                    val[k] = v
                    cats[k]["d"]["plan"]["from_position"].append(mk)
                together = [free]
            else:
                p["ignored"].append(mk)                  # every category has a value of its own: theirs count
        for k, c in enumerate(cats):
            c["d"]["plan"]["proposal"][mk] = prop[k]
            c["d"]["plan"]["amounts"][mk] = val[k]
        p["proposal"][mk] = round(sum(prop.values()), 2)
        p["amounts"][mk] = round(sum(val.values()), 2)
        if i < 0:
            booked = [c["d"]["amounts"].get(mk[:7], 0.0) for c in cats]
            left = {}
            for ks in together:
                ks = [k for k in ks if mk not in cats[k]["ov"]]          # (a value of your own stands for itself)
                left.update(zip(ks, _due_parts([val[k] for k in ks], [booked[k] for k in ks])))
            for k, c in enumerate(cats):
                _set_running(c["d"]["plan"], mk, val[k], booked[k], left.setdefault(k, _due(val[k], booked[k])))
            _set_running(p, mk, p["amounts"][mk], z["amounts"].get(mk[:7], 0.0), sum(left.values()))


PLAN_NEAR = 1.0        # euro: an account this near its calculation follows it to the cent (rounding, a booking's day)


def _from_actual_debt(series: dict, owed: float, last: str, future: List[str], actual: Optional[Dict[str, Optional[float]]] = None) -> dict:
    """A property calculation's loan (interest, repayment and balance per month, as in the cash flow: paid = negative, owed =
    negative) carried on from what the loan account owes at the end of the last actual month: each month the calculation's
    payment (interest + repayment, with its extra repayments), the interest at the calculation's rate on what is really owed
    (its interest by the ratio of the two debts), the rest repays -- no more than is owed; paid off, nothing is paid any
    more. A loan settled once a year (series["yearly"]: interest on the balance of 1 January) keeps the ratio of the two
    debts at the last year end for the whole year -- an extra repayment during the year lowers the interest from the next
    (actual: the account's balances per month, for the year end before the plan). After the calculation's last month
    nothing is planned from it (what is still owed then stays). Unchanged where the calculation does not know that month's
    debt, the account owes nothing (or is no debt), or both agree within PLAN_NEAR."""
    bal = series.get("balance_amount") or {}
    calc = bal.get(last)
    if calc is None or calc > -0.005 or owed > -0.005 or abs(owed - calc) < PLAN_NEAR:
        return series
    out = {k: dict(series.get(k) or {}) for k in ("interest", "repayment", "balance_amount")}
    yearly, year_end = bool(series.get("yearly")), {}        # year_end: December -> what was owed then (planned)
    b, before = owed, calc
    for mk in future:
        if mk not in out["balance_amount"]:
            break
        ci, cr = float(out["interest"].get(mk, 0.0)), float(out["repayment"].get(mk, 0.0))
        part = b / before if before < -0.005 and b < -0.005 else 0.0
        if yearly and b < -0.005:
            dec = "%d-12" % (int(mk[:4]) - 1)
            was, was_calc = year_end.get(dec, (actual or {}).get(dec) if dec <= last else None), bal.get(dec)
            if was is not None and was_calc is not None and was < -0.005 and was_calc < -0.005:
                part = was / was_calc
        interest = round(ci * part, 2)
        repay = min(0.0, max(round(ci + cr - interest, 2), round(b, 2))) if b < -0.005 else 0.0
        before = float(out["balance_amount"][mk])
        b = round(b - repay, 2)
        out["interest"][mk], out["repayment"][mk], out["balance_amount"][mk] = interest, repay, b
        if mk.endswith("-12"):
            year_end[mk] = b
    return dict(series, **out)


def _from_actual_value(series: Dict[str, float], value: float, last: str, future: List[str]) -> Dict[str, float]:
    """A property calculation's value per month carried on from what the property's account shows at the end of the last
    actual month: it grows as the calculation's value does from there. Unchanged where the calculation has no value for
    that month (not bought yet), the account shows none, or both agree within PLAN_NEAR."""
    calc = series.get(last)
    if calc is None or calc < 0.005 or value < 0.005 or abs(value - calc) < PLAN_NEAR:
        return series
    return dict(series, **{mk: round(value * float(series[mk]) / calc, 2) for mk in future if mk in series})


def _event_months(ev: dict, future: List[str]) -> List[str]:
    """The plan months an event falls into. A month that is none (the service takes YYYY-MM only): never; an end that is
    none: as without one."""
    start = str(ev.get("month") or "")[:7]
    if not MONTH_KEY.fullmatch(start):
        return []
    rep = ev.get("recurrence") or "once"
    bis = str(ev.get("date_to") or "")[:7]
    bis = bis if MONTH_KEY.fullmatch(bis) else future[-1]
    out = []
    for mk in future:
        if mk < start or mk > bis:
            continue
        if rep == "once" and mk != start:
            continue
        if rep == "yearly" and mk[5:] != start[5:]:
            continue
        if rep == "quarterly" and (int(mk[5:]) - int(start[5:])) % 3 != 0:
            continue
        out.append(mk)
    return out


PAID_ELSEWHERE = 0.8        # the share of a calculation's figure that must show where it is booked for the rate to be held there
FIT_STEPS = 30000           # ways _fit tries at most (very many loans whose rates the same rows could hold): beyond, nothing is matched -- and it is said


def _paid_a_month(rows_: List[dict], months_: List[str]) -> float:
    """What these cash flow rows paid a month in these months, from their first payment there on (nothing: 0.0)."""
    paid = [-sum(z["amounts"].get(mk) or 0.0 for z in rows_) for mk in months_]
    first = next((i for i, v in enumerate(paid) if abs(v) >= 0.005), len(paid))
    return max(0.0, sum(paid[first:]) / len(paid[first:])) if paid[first:] else 0.0


def _ways(need: Dict[str, float], paid: Dict[str, float], usable: Set[str]) -> List[Tuple[frozenset, Dict[str, float]]]:
    """The ways rows that are not a loan's own can hold the kinds it has no row for (need: kind -> the calculation's regular
    figure a month; paid: kind -> what the rows of that kind pay a month; usable: the kinds whose rows may hold any of it):
    (the kinds held, what that takes of each kind's rows) -- each kind in its own rows, both, and with both lacking the whole
    rate in the rows of one kind -- only where those pay the kind's own figure and PAID_ELSEWHERE of the other's beside it
    (more interest than the calculation's alone is no repayment). Holding most first: a close way is found early."""
    ks = sorted(need)
    out = [(frozenset(ks), dict(need))] if len(ks) == 2 and set(ks) <= usable else []
    if len(ks) == 2:
        for k, o in ((ks[0], ks[1]), (ks[1], ks[0])):
            if k in usable and paid.get(k, 0.0) >= need[k] + PAID_ELSEWHERE * need[o] - 0.005:
                out.append((frozenset(ks), {k: need[k] + need[o]}))
    return out + [(frozenset([k]), {k: need[k]}) for k in ks if k in usable] + [(frozenset(), {})]


def _fit(needs: List[Tuple[str, Dict[str, float], Set[str]]], paid: Dict[str, float]) -> Tuple[float, Dict[str, frozenset], bool]:
    """Which of these loans' kinds (needs: (account, kind -> the calculation's regular figure a month, the kinds whose rows may
    hold it)) rows booked by kind hold, paid: kind -> what those rows pay a month that may be such a rate. Of all ways -- each
    loan one of _ways, so each rate at most once -- the one that leaves the least unexplained, |paid - the figures held| summed
    over the kinds; the figures held of a kind must show to PAID_ELSEWHERE at least (no more than paid / PAID_ELSEWHERE). Asked
    of the loans together, so their order does not count; ways that cannot come closer are not followed. Answers (what is
    left unexplained, account -> the kinds held, certain): not certain where another way holding other kinds is as close, or
    not every way could be tried -- then nothing is held."""
    cap = {k: max(0.0, v) / PAID_ELSEWHERE + 0.005 for k, v in paid.items()}
    ways = [(u, _ways(need, paid, usable)) for u, need, usable in needs]
    more = [{k: 0.0 for k in paid} for _ in range(len(ways) + 1)]          # the most the loans from i on can still take of a kind
    most = [0.0] * (len(ways) + 1)                                          # ... and of all kinds together
    for i in range(len(ways) - 1, -1, -1):
        more[i] = {k: more[i + 1][k] + max(w.get(k, 0.0) for _, w in ways[i][1]) for k in paid}
        most[i] = most[i + 1] + max(sum(w.values()) for _, w in ways[i][1])
    st: Dict[str, Any] = {"best": None, "tied": False, "steps": 0}

    def least(i: int, use: Dict[str, float]) -> float:
        """The least the loans from i on can leave unexplained, given what those before them took (use)."""
        each = sum(max(0.0, use.get(k, 0.0) - v) + max(0.0, v - use.get(k, 0.0) - more[i][k]) for k, v in paid.items())
        taken, owed = sum(use.values()), sum(paid.values())
        return max(each, taken - owed, owed - taken - most[i])

    def walk(i: int, held: Dict[str, frozenset], use: Dict[str, float]) -> None:
        st["steps"] += 1
        best = st["best"]
        if st["steps"] > FIT_STEPS or (best is not None and least(i, use) > best[0] + 0.005):
            return
        if i == len(ways):
            left = sum(abs(v - use.get(k, 0.0)) for k, v in paid.items())
            if best is None or left < best[0] - 0.005:
                st["best"], st["tied"] = (left, dict(held)), False
            elif left < best[0] + 0.005 and held != best[1]:
                st["tied"] = True
            return
        u, opts = ways[i]
        for kinds_, takes in opts:
            nu = dict(use)
            for k, v in takes.items():
                nu[k] = nu.get(k, 0.0) + v
            if all(v <= cap.get(k, 0.005) for k, v in nu.items()):
                walk(i + 1, dict(held, **{u: kinds_}), nu)

    walk(0, {}, {})
    left, held = st["best"]
    certain = not st["tied"] and st["steps"] <= FIT_STEPS
    return round(left, 2), (held if certain else {}), certain


def _calc_loan_rows(fin_rows: List[dict], loans: Dict[str, dict], balances: Dict[str, dict], ist: List[str], full_months: List[str],
                    future: List[str]) -> Tuple[Dict[str, List[str]], List[dict], List[Tuple[str, List[str], Optional[bool]]]]:
    """The loans of property calculations (loans: account -> the calculation's series, balances: account -> its balance per
    month) and the rows of the cash flow that hold a loan's rate without being its own -- interest and repayment booked by a
    category, and a rate booked against a loan from another area of yours. Three answers:

    1. The kinds (repayment, interest) a loan gets a row from the calculation for: those it has no row of its own for and that
       are not held elsewhere. The calculation's figure: its regular one (the median of its first 12 months: an extra
       repayment is no rate). Held elsewhere, each since the loan owes (before, no rate is its own):
       - by what is booked against the loan from another area (those rows name it), as _fit finds it;
       - by the rows by category, which name no loan -- only where it is clear whose rate they hold, never guessed. A kind the
         calculation shows as not due in any closed month since (a grace period) is held by none. Without the calculation's
         closed months, rows of a kind that began to pay more than a month after the loan owed are not clearly its. The loans
         whose kinds such rows could hold (they pay PAID_ELSEWHERE of the figure) are taken together where they share rows.
         _fit finds the way, for what those rows pay a month once the rates of all of them run (each from the month after its
         payout, or the calculation's first closed month with one due) beyond what they paid before the first payout -- unless the rates explain them closer with that ended then
         (commitment interest, a loan this one paid off). Two ways or both readings as close: not clear. Where the
         other reading holds other kinds and comes within a fifth of the figures they differ in, the closer counts, said.
       What is not clear is planned from the calculation -- perhaps beside the same rate in a row by category: said, never
       silently. (Matched one after the other and across months, the rate of a loan paid out later was taken for an earlier
       one's, a rate stood twice or not at all in about half the cases with several loans -- fifth review of 3.18.0.)
    2. The rows by category that are planned no further, because their rate moved into a loan's own rows: paid every month
       (their last three), then no more -- and in every closed month since (one at least) the loan's own row of that kind
       was booked in its place, not beside it before, at about its size (not below PAID_ELSEWHERE of that row, not above
       the loan's rows together by more than that). The rate stood twice from the month of the change on -- in the loan's
       rows by the calculation, and in the category's average for a year more. A row paid every quarter, one that goes on
       beside the loan's rows (another loan's rate) and one of another size are planned as ever. Such a row holds no other
       loan's rate (it is planned no more). While the first month of the loan's own row still runs, whether the row by
       category pays once more is not known: both are planned, and said (None below) -- until that month is closed.
    3. What the planning says: (account, kinds, planned from the calculation -- None: planned in both) -- one line a loan."""
    counter = lambda z: (z.get("lbl") or [""])[0] == "cf_einlage_auf"
    kinds = ("repayment", "interest")
    booked = lambda rows_, mk: any(abs(z["amounts"].get(mk) or 0.0) >= 0.005 for z in rows_)
    moved: List[dict] = []
    moving: Dict[str, Set[str]] = defaultdict(set)               # account -> kinds whose rate may be moving in the running month
    running = ist[-1] if ist and ist[-1] not in full_months else None
    for kind in kinds:
        for z in [z for z in fin_rows if z["kind"] == kind and not z.get("account")]:
            paid = [mk for mk in ist if booked([z], mk)]
            if not paid:
                continue
            last = [mk for mk in full_months if paid[0] <= mk <= paid[-1]][-3:]          # its last months, closed ones
            since = [mk for mk in full_months if mk > paid[-1]]                           # ... and the closed months without it
            if running and paid[-1] != running and not since:
                since = [running]
            if not since or not last or not all(booked([z], mk) for mk in last):
                continue
            for u in loans:
                own = [x for x in fin_rows if x.get("account") == u and not counter(x) and x["kind"] in kinds]
                same = [x for x in own if x["kind"] == kind]
                if any(booked(same, mk) for mk in last) or not all(booked(same, mk) for mk in since):
                    continue                             # (beside it all along, or not in its place month by month: not moved)
                if PAID_ELSEWHERE * _paid_a_month(same, since) <= _paid_a_month([z], last) <= _paid_a_month(own, since) / PAID_ELSEWHERE:
                    if since == [running]:
                        moving[u].add(kind)              # (its first month in the loan's rows is not over: said, planned in both)
                        continue
                    moved.append(z)
                    break
    by_cat = {kind: [z for z in fin_rows if z["kind"] == kind and not z.get("account") and not any(z is x for x in moved)] for kind in kinds}
    owes_since = {u: next((mk for mk in ist if (balances[u].get(mk) or 0.0) < -0.005), None) for u in loans}
    lacking: Dict[str, List[str]] = {}
    said: List[Tuple[str, List[str], Optional[bool]]] = []
    cand: Dict[str, Tuple[Dict[str, float], Set[str], Set[str], str]] = {}   # account -> (its kinds rows by category may hold, the kinds of rows
    #                                                                            that may, what they could, from which month its rates run)
    unclear: Dict[str, Set[str]] = defaultdict(set)              # account -> kinds rows by category might hold, whose cannot be told
    for u in sorted(loans):
        have = {z["kind"] for z in fin_rows if z.get("account") == u and not counter(z)}
        need: Dict[str, float] = {}
        for kind in kinds:
            due = [abs(float((loans[u].get(kind) or {}).get(mk, 0.0))) for mk in future]
            first = next((i for i, v in enumerate(due) if v >= 0.005), len(due))
            regular = sorted(due[first:first + 12])
            rate = (regular[(len(regular) - 1) // 2] + regular[len(regular) // 2]) / 2 if regular else 0.0
            if kind not in have and rate >= 0.005:
                need[kind] = rate
        if not need:
            continue
        lacking[u] = [kind for kind in kinds if kind in need]
        if owes_since[u] is None:                        # (before it owes anything, no rate is its own)
            continue
        after = [mk for mk in full_months if mk >= owes_since[u]]
        # its rates run from the month after the payout (the first may come in it, or a month later: not averaged with a month
        # without it), or from the first closed month the calculation has one due
        due_from = next((mk for mk in after if any(abs(float((loans[u].get(k) or {}).get(mk, 0.0))) >= 0.005 for k in kinds)), None)
        runs = max(after[min(1, len(after) - 1)], due_from or "") if after else ""
        win = [mk for mk in after if mk >= runs]
        mine = {kind: _paid_a_month([z for z in fin_rows if z.get("account") == u and counter(z) and z["kind"] == kind], win) for kind in kinds}
        held = _fit([(u, need, set(kinds))], mine)[1].get(u, frozenset())
        need = {k: v for k, v in need.items() if k not in held}
        for k in [k for k in need if [mk for mk in after if mk in (loans[u].get(k) or {})]]:
            if not any(abs(float(loans[u][k][mk])) >= 0.005 for mk in after if mk in loans[u][k]):
                del need[k]                              # not due in a closed month yet: no rate by category is it
        usable = set()
        for k in need:
            start = next((mk for mk in after if booked(by_cat[k], mk)), None)
            if start is None or _paid_a_month(by_cat[k], win) < PAID_ELSEWHERE * need[k] - 0.005:
                continue                                 # (they cannot hold it)
            if any(mk in (loans[u].get(k) or {}) for mk in after) or start <= after[min(1, len(after) - 1)]:
                usable.add(k)
            else:
                unclear[u].add(k)                        # they began to pay months after it owed: whose rate, the calculation does not say
        if need and usable:
            cand[u] = (need, usable, set().union(*[h for h, _ in _ways(need, {k: _paid_a_month(by_cat[k], win) for k in kinds}, usable)]), runs)
        lacking[u] = [kind for kind in kinds if kind in lacking[u] and kind not in held]
    # loans whose kinds the same rows could hold, taken together
    group = {u: {u} for u in cand}
    for k in kinds:
        share = [u for u in cand if k in cand[u][1]]
        for u in share[1:]:
            joined = group[share[0]] | group[u]
            for x in joined:
                group[x] = joined
    for g in {frozenset(s) for s in group.values()}:
        members = sorted(g)
        # owing since different months: told apart in the months in which the rates of all of them run, against what the rows
        # paid before the first of them owed
        since, runs = min(owes_since[u] for u in members), max(cand[u][3] for u in members)
        after, before = [mk for mk in full_months if mk >= runs], [mk for mk in full_months if mk < since]
        paid = {k: _paid_a_month(by_cat[k], after) for k in kinds}
        was = {k: max(_paid_a_month(by_cat[k], before[-12:]), _paid_a_month(by_cat[k], before[-3:])) for k in kinds}
        readings = ({k: paid[k] - was[k] for k in kinds}, paid)     # what they paid before goes on / ended then
        fits = [_fit([(u, cand[u][0], cand[u][1]) for u in members], r) for r in readings]
        pick = 1 if fits[1][0] < fits[0][0] - 0.005 else 0
        left, held, certain = fits[pick]
        other = fits[1 - pick]
        differ = [(u, k) for u in members for k in cand[u][0] if (k in held.get(u, ())) != (k in other[1].get(u, ()))]
        if not certain or (other[0] - left < 0.005 and (differ or not other[2])):
            for u in members:                            # two ways as close, or not every way tried: not clear
                unclear[u] |= cand[u][2]
            continue
        if other[2] and differ and other[0] - left < (1 - PAID_ELSEWHERE) * sum(cand[u][0][k] for u, k in differ):
            for u in members:
                for where in (True, False):
                    ks = [k for k in kinds if (u, k) in differ and (k not in held.get(u, ())) == where]
                    if ks:
                        said.append((u, ks, where))
        for u in members:
            lacking[u] = [k for k in lacking[u] if k not in held.get(u, ())]
    for u in sorted(unclear):                            # planned from the calculation: one line a loan
        ks = [k for k in kinds if (k in unclear[u] or any(x[0] == u and x[2] and k in x[1] for x in said)) and k in lacking.get(u, ())]
        if ks:
            said = [x for x in said if x[0] != u or not x[2]] + [(u, ks, True)]
    said += [(u, [k for k in kinds if k in ks], None) for u, ks in moving.items()]
    return {u: lacking[u] for u in loans if lacking.get(u)}, moved, sorted(said, key=lambda x: (x[0], x[2] is None, not x[2]))


def _with_vat(sections: List[dict], rows: Set[Tuple[str, str]], future: List[str], full_months: List[str]) -> None:
    """A property's rent and costs planned by its calculation are net; the payments of VAT to the tax office are planned on from
    what was paid. Both together took the VAT off twice: 1,190 in, 171 to the tax office, planned as 1,000 less 171. Where those
    payments are planned, the rows get the VAT they held on average (vat.in_property_rows, the months the payments are averaged
    over), growing as the payments do -- what comes in with the rent goes out to the tax office. Also after the calculation's
    sale or last month, as long as the payments are planned: nothing is left of either. A month of your own stays."""
    paid = [z for s in sections for z in s["rows"] if (z.get("lbl") or [""])[0] == "pos_vat" and any((z.get("plan") or {}).get("amounts", {}).values())]
    paid = [z for z in paid if any(v for mk, v in z["plan"]["amounts"].items() if not mk.endswith(RUN))]          # (what is booked this month is no plan)
    if not paid or not full_months:
        return
    p = max(paid, key=lambda z: abs(sum(z["plan"]["amounts"].values())))["plan"]
    window = full_months[-6 if p["method"] == "rolling6" else -12:]
    for s in sections:
        for z in s["rows"]:
            if (s["name"], z["row"]) not in rows or not z.get("vat_in"):
                continue
            each = sum(z["vat_in"].get(mk, 0.0) for mk in window) / len(window)
            if abs(each) < 0.005:
                continue
            own = set(z["plan"]["overwritten"])
            for i, mk in enumerate(future):
                v = round(z["plan"]["proposal"][mk] + each * _plan_factor("", p.get("increase_percent_pa") or 0.0, i), 2)
                z["plan"]["proposal"][mk] = v
                if mk not in own:
                    z["plan"]["amounts"][mk] = v
            for mk in [m for m in z["plan"]["proposal"] if m.endswith(RUN)]:          # the running month: planned with that VAT, too (what is booked holds it), no increase
                v, b = round(z["plan"]["proposal"][mk] + each, 2), z["amounts"].get(mk[:7], 0.0)
                z["plan"]["proposal"][mk] = v
                if mk not in own:
                    _set_running(z["plan"], mk, v, b, _due(v, b))
            z["plan"]["vat"] = round(each, 2)


def apply_plan(dataset: dict, plan: dict, config: dict, fremd_nw: Optional[Dict[str, Dict[str, float]]] = None,
               immo: Optional[List[dict]] = None, ledger_resolve=None) -> dict:
    """Planung auf einen Bereichs-Datensatz anwenden (in place).
    fremd_nw: Nettovermoegensplan anderer Bereiche (id -> {mk: nw}) fuer Beteiligungskonten.
    immo: Immobilienkalkulationen dieses Bereichs mit Planreihen (siehe realestate.planreihen) und Zuordnungen."""
    # what plan.json holds is read so that nothing in it stops the plan: a figure that is no number counts as not set, a rate
    # outside PLAN_RATE_MIN ... PLAN_RATE_MAX as its nearest end (the service refuses both when you enter them)
    months_ahead = _plan_num(plan.get("horizon_months"))
    horizon = max(1, min(240, int(months_ahead if months_ahead is not None else 24)))
    defaults = plan_defaults(plan)
    inflation = plan_rate(plan.get("inflation_percent_pa"), 2.0)
    growth_default = {"expenses": plan_rate(plan.get("expense_increase_percent_pa"), inflation), "income": plan_rate(plan.get("income_increase_percent_pa"))}
    rendite = plan_rate(plan.get("return_percent_pa"))
    budgets: Dict[str, float] = dataset.get("budgets") or {}
    rows_cfg: Dict[str, dict] = {k: v for k, v in (plan.get("rows") or {}).items() if isinstance(v, dict)} if isinstance(plan.get("rows"), dict) else {}
    row_of_cat: Dict[str, str] = {}               # category -> the row it counts in (budgets of a category above several rows)
    for sek in dataset.get("cashflow", {}).get("sections", []):
        for z in sek["rows"]:
            for d in z.get("details") or []:
                if d["category"]:
                    row_of_cat[d["category"]] = sek["name"] + "/" + z["row"]
    per_name = lambda v: {k: x for k, x in v.items() if isinstance(x, dict)} if isinstance(v, dict) else {}
    loans_plan: Dict[str, dict] = per_name(plan.get("loans"))
    wert_cfg: Dict[str, dict] = per_name(plan.get("appreciation"))
    events: List[dict] = [e for e in (plan.get("events") if isinstance(plan.get("events"), list) else []) if isinstance(e, dict) and e.get("active", True)]
    ist = dataset["months"]
    cur = dataset["actual_until"]
    full_months = [mk for mk in ist if mk < cur]
    y, m = int(cur[:4]), int(cur[5:])
    future = []
    for _ in range(horizon):
        y, m = add_months(date(y, m, 1), 1)
        future.append("%04d-%02d" % (y, m))
    while m != 12:                                       # letztes Planjahr immer vollstaendig
        y, m = add_months(date(y, m, 1), 1)
        future.append("%04d-%02d" % (y, m))
    dataset["plan_months"] = future
    # the running month as planned (RUN): before the first plan month, on what is booked so far
    run = cur + RUN
    span = [run] + future
    dataset["plan_running"] = run
    sektionen = dataset["cashflow"]["sections"]
    rows_b = dataset["balance"]["rows"]
    leaf_rows = [r for r in rows_b if not r["group"]]
    by_uuid = {r["id"]: r for r in leaf_rows}
    by_name = {r["name"]: r for r in leaf_rows}
    loans_cfg = dataset.get("loan_config", {})
    sec_by_name = {s["name"]: s for s in sektionen}

    def resolve_ref(ref: Optional[str]) -> Optional[str]:
        if not ref or not isinstance(ref, str):
            return None
        u = ref.split("|", 1)[0].strip()
        if u in by_uuid:
            return u
        label = ref.split("|", 1)[1].strip() if "|" in ref else ref
        if label in by_name:
            return by_name[label]["id"]
        if ledger_resolve:
            try:
                return ledger_resolve(ref).uuid
            except KeyError:
                return None
        return None

    # 0. Immobilienkalkulationen: Zuordnung Zeilen -> Reihen
    immo_rows: Dict[Tuple[str, str], Dict[str, float]] = {}      # (Sektion, Zeile) -> {mk: wert}
    immo_loans: Dict[str, dict] = {}                              # konto uuid -> {"zins": {mk}, "tilgung": {mk}, "saldo": {mk}}
    immo_wert: Dict[str, Dict[str, float]] = {}                   # objekt konto -> {mk: wert}
    immo_extra: List[dict] = []                                   # zusaetzliche Zeilen (Kalkulation ohne Ist-Zeile)
    payout: Dict[str, float] = {}                                 # geplante Ausschuettungen aller Objekte je Monat
    for im in immo or []:
        reihen = im.get("series_data") or {}
        name = str(im.get("name") or "Immobilie")           # (in the rows' names, the keys of your planning; shown: lbl)
        shown = str(im.get("name") or tr("immobilie"))
        rent = reihen.get("rent", {})
        costs = {mk: reihen.get("costs", {}).get(mk, 0.0) + reihen.get("reserve", {}).get(mk, 0.0) for mk in [cur] + future}
        # the property's own rows (its categories, classify: objekt) take the calculation; without actual figures new rows
        for sec_name, row, series, key in (("income", "%s · Miete" % name, rent, "cf_objekt_miete"), ("expenses", "%s · Kosten" % name, costs, "cf_objekt_kosten")):
            has_rows = any(z.get("property_name") == name for z in sec_by_name[sec_name]["rows"])
            if not im.get("category") and not has_rows:          # no category: only its own rows (estimated rent) take it
                continue
            if has_rows:
                for z in sec_by_name[sec_name]["rows"]:
                    if z.get("property_name") == name:
                        immo_rows[(sec_name, z["row"])] = series
            else:
                immo_extra.append({"section": sec_name, "group": row, "row": row, "kind": "property", "nw": True, "amounts": series,
                                   "property_name": name, "lbl": [key, shown]})
        for lname, ref in (im.get("loan_accounts") or {}).items():
            u = resolve_ref(ref)
            if u and lname in (reihen.get("loans") or {}):
                immo_loans[u] = reihen["loans"][lname]
        ou = resolve_ref(im.get("property_account"))
        if ou and reihen.get("value"):
            immo_wert[ou] = reihen["value"]
        if reihen.get("distribution") and any(abs(v) > 0.005 for v in reihen["distribution"].values()):
            for mk, v in reihen["distribution"].items():     # money to the partners: the row of their contributions/withdrawals
                payout[mk] = payout.get(mk, 0.0) + v
    if payout:
        own = "Einlagen/Entnahmen Gesellschafter"
        if any(z["row"] == own for z in sec_by_name["financing"]["rows"]):
            immo_rows[("financing", own)] = payout
        else:
            immo_extra.append({"section": "financing", "group": own, "row": own, "kind": "external", "nw": True,
                               "amounts": payout, "lbl": ["cf_einlagen_gesellschafter"], "glbl": ["cf_einlagen_gesellschafter"], "ord": FIN_GROUPS["partners"][2]})
    for ex in immo_extra:
        sek = sec_by_name[ex["section"]]
        sek["rows"].append(dict({"row": ex["row"], "group": ex["group"], "account": None, "kind": ex["kind"], "nw": ex["nw"],
                                   "amounts": {mk: 0.0 for mk in ist}, "synthetic": True},
                                  **{k: ex[k] for k in ("property_name", "lbl", "glbl", "ord") if ex.get(k)}))
        immo_rows[(ex["section"], ex["row"])] = ex["amounts"]
    fixed_rows: Dict[Tuple[str, str], Tuple[Dict[str, float], str]] = {k: (v, "property") for k, v in immo_rows.items()}
    # A calculation knows its own course only: where the account stands elsewhere today -- an extra repayment it does not hold,
    # a value you set yourself -- the plan goes on from what the account shows, with the calculation's terms (3.17.87; before, the
    # planned debt and value jumped to the calculation's in the first plan month, a change of net worth nobody had).
    now = {u: by_uuid[u]["amounts"].get(ist[-1]) for u in set(immo_loans) | set(immo_wert) if u in by_uuid}
    calc_loans = dict(immo_loans)                         # as calculated: carried on again once the running month's rate is known (2.)
    for u in list(immo_loans):
        if now.get(u) is not None:
            immo_loans[u] = _from_actual_debt(immo_loans[u], now[u], ist[-1], future, by_uuid[u]["amounts"])
    for u in list(immo_wert):
        if now.get(u) is not None:
            immo_wert[u] = _from_actual_value(immo_wert[u], now[u], ist[-1], future)
    # A loan the account shows paid off (it owed, and owes nothing at the end of the last actual month): no rates from its
    # calculation any more -- they stood beside the repayment that ended it, month by month (fifth review of 3.18.0).
    for u in [u for u in immo_loans if u in by_uuid and (now.get(u) or 0.0) > -0.005 and any((v or 0.0) < -0.005 for v in by_uuid[u]["amounts"].values())]:
        immo_loans[u] = dict(immo_loans[u], interest={mk: 0.0 for mk in future}, repayment={mk: 0.0 for mk in future},
                             balance_amount={mk: round(now.get(u) or 0.0, 2) for mk in future})
    # A calculation's loan the cash flow has no rows for yet (paid out, no rate booked so far): its interest and repayment get
    # rows of their own, as the calculation's rent and costs do -- named as the first booked rate will name them. (The planned
    # debt followed the calculation all the same: the rates were missing in the bank balance, and the net worth rose by
    # them as a change in value.) So does the part of the rate the loan's own rows do not show (only its repayment is booked
    # in the loan account, say): those rows are planned by the calculation, each with its part.
    # Not beside a rate that is booked without the loan's own rows -- by a category (interest, or the whole rate: such a row
    # names no loan) or against the loan from another area of yours: those rows are planned by their own method, as ever, and
    # hold the rate already; a row from the calculation beside them planned it twice. Which rows hold whose rate:
    # _calc_loan_rows -- only where that is clear; what is not, is planned from the calculation and named (plan_notes).
    fin_rows = sec_by_name["financing"]["rows"]
    lacking, moved, unsure = _calc_loan_rows(fin_rows, {u: s for u, s in immo_loans.items() if u in by_uuid},
                                             {u: by_uuid[u]["amounts"] for u in immo_loans if u in by_uuid}, ist, full_months, future)
    plan_notes = [tr("plan_rate_wechsel" if from_calc is None else "plan_rate_unsicher_kalk" if from_calc else "plan_rate_unsicher_kat", by_uuid[u].get("row_name") or by_uuid[u]["name"],
                     " / ".join(tr(key) for kind, key in (("interest", "cf_g_zinsen"), ("repayment", "cf_g_tilgung")) if kind in ks)) for u, ks, from_calc in unsure]
    for u, kinds in lacking.items():
        label = by_uuid[u].get("row_name") or by_uuid[u]["name"]
        for kind in kinds:
            g = _grp(FIN_GROUPS, kind)
            fin_rows.append({"row": label + (" / Tilgung" if kind == "repayment" else " / Zinsen"), "group": g["group"], "account": u, "kind": kind,
                             "nw": kind == "interest", "lbl": ["cf_name", label], "glbl": list(g["glbl"]), "ord": g["ord"],
                             "amounts": {mk: 0.0 for mk in ist}, "synthetic": True})

    # 0b. Ereignisse: Zeilen anlegen
    event_moves: Dict[str, List[Tuple[Optional[str], Optional[str], float]]] = defaultdict(list)   # mk -> [(von, nach, betrag)]
    run_moves: List[Tuple[Tuple[str, str], Optional[str], Optional[str], float]] = []              # the running month's: with their row
    event_accounts: Dict[Tuple[str, str], Set[str]] = defaultdict(set)                             # an event's row -> the accounts it moves money to or from
    liquid_ids = {r["id"] for r in leaf_rows if r["role"] == "cash"}
    event_rows: Dict[Tuple[str, str], Dict[str, float]] = {}
    event_lbl: Dict[str, list] = {}                # the row of an event (the key of your planning) -> how it is shown in your language
    counted: List[dict] = []                       # the events that count, each with its plan months (marked in the page's outlook)
    for ev in events:
        betrag = _plan_num(ev.get("amount")) or 0.0
        months_ = _event_months(ev, [cur] + future)
        if not betrag or not months_:
            continue
        art = ev.get("kind") or "reallocation"
        text = str(ev.get("text") or "").strip()
        counted.append({"id": str(ev.get("id") or ""), "text": text, "kind": art, "amount": round(betrag, 2), "recurrence": ev.get("recurrence") or "once", "months": [run if mk == cur else mk for mk in months_]})
        zeile = ("Ereignis: " + text) if text else "Ereignis"
        event_lbl[zeile] = ["cf_ereignis", text] if text else ["cf_ereignis_ohne"]
        von = resolve_ref(ev.get("date_from"))
        nach = resolve_ref(ev.get("after"))
        if art in ("income", "expense"):
            sec = "income" if art == "income" else "expenses"
            key = (sec, zeile)
            event_rows.setdefault(key, {})
            for mk in months_:
                event_rows[key][mk] = event_rows[key].get(mk, 0.0) + (betrag if art == "income" else -betrag)
            continue
        von_liq = von is None or von in liquid_ids
        nach_liq = nach is None or nach in liquid_ids
        for mk in months_:
            if mk == cur:
                continue
            if not von_liq and von in by_uuid:
                event_moves[mk].append((von, None, betrag))
            if not nach_liq and nach in by_uuid:
                event_moves[mk].append((None, nach, betrag))
        if von_liq != nach_liq:
            other = nach if von_liq else von
            orow = by_uuid.get(other, {})
            sec = "financing" if orow.get("role") == "liabilities" else "investing"
            key = (sec, zeile)
            event_rows.setdefault(key, {})
            event_accounts[key].add(other)
            for mk in months_:
                event_rows[key][mk] = event_rows[key].get(mk, 0.0) + (-betrag if von_liq else betrag)
            if cur in months_:
                run_moves.append((key, None if von_liq else von, None if nach_liq else nach, betrag))
    for (sec, zeile), vals in event_rows.items():
        sek = sec_by_name[sec]
        sek["rows"].append({"row": zeile, "group": "Geplante Ereignisse", "account": None, "kind": "event", "lbl": event_lbl[zeile],
                              "glbl": ["cf_g_ereignisse"], "nw": sec in ("income", "expenses"), "amounts": {mk: 0.0 for mk in ist}, "synthetic": True})
        fixed_rows[(sec, zeile)] = (vals, "event")

    def in_running(z: dict, planned: float) -> float:
        """The running month of a row planned as a whole; what is still to come of it."""
        b = z["amounts"].get(cur, 0.0)
        _set_running(z["plan"], run, planned, b, _due(planned, b))
        return still_due(z)

    def still_due(z: dict) -> float:
        return round(z["plan"]["amounts"][run] - z["amounts"].get(cur, 0.0), 2)

    def rate_running(zins: Optional[dict], tilg: Optional[dict], interest: float, principal: float, owes: float) -> float:
        """The running month of a loan's two rows (interest and repayment as planned, signed as in the cash flow; owes: the
        account's balance today); what is still to come of the repayment. Its rate is one payment: paid on the 1st, with the
        interest charged to the loan on the 31st only, all of it stands as repaid until then -- still to come are the interest
        and as much less repayment, nothing more leaves the bank. Never more repaid than is owed."""
        left = in_running(zins, interest) if zins else 0.0
        if not tilg:
            return 0.0
        rest = in_running(tilg, principal)
        if zins:
            paid = zins["amounts"].get(cur, 0.0) + tilg["amounts"].get(cur, 0.0)
            rest = round(_due(round(interest + principal, 2), round(paid, 2)) - left, 2)
        if owes * (owes - rest) < 0:
            rest = round(owes, 2)
        tilg["plan"]["amounts"][run] = round(tilg["amounts"].get(cur, 0.0) + rest, 2) + 0.0
        return rest

    # 1. Planwerte je Zeile: the deepest rule counts, field by field -- the category's, the position's, the area's default
    for sek in sektionen:
        for z in sek["rows"]:
            ps = plan_sec(sek["name"], z)
            side = plan_side(ps)
            key = sek["name"] + "/" + z["row"]
            cfg = rows_cfg.get(key, {})
            own = plan_rule(cfg)
            fx = fixed_rows.get((sek["name"], z["row"]))
            if fx:                                       # the loan schedule, an event, a property calculation: theirs
                ov = _overrides(cfg, span)
                z["plan"] = {"method": fx[1], "amount": None, "increase_percent_pa": 0.0, "budget": None, "amounts": {}, "proposal": {},
                             "overwritten": sorted(ov), "rule": {"method": fx[1], "from": "fixed"}}
                for mk in span:
                    v = round(float(fx[0].get(mk[:7], 0.0)), 2)
                    z["plan"]["proposal"][mk] = v
                    z["plan"]["amounts"][mk] = ov.get(mk, v)
                in_running(z, z["plan"]["amounts"][run])
                continue
            if "method" in own:
                rule = {"method": own["method"], "from": "position", "amount": own.get("amount")}
            elif any(z is x for x in moved):             # a rate by category that runs in the loan's own rows now: planned there
                rule = {"method": "none", "from": "loan"}
            elif plan_one_off(sek["name"], z):           # contributions/withdrawals, loans taken up: one-offs
                rule = {"method": "none", "from": "kind"}
            else:
                rule = {"method": defaults[side]["method"], "from": "area"}
            if "increase_percent_pa" in own:
                rule["increase"], rule["inc_from"] = own["increase_percent_pa"], "position"
            elif ps in ("income", "expenses") and "increase_percent_pa" in defaults[side]:
                rule["increase"], rule["inc_from"] = defaults[side]["increase_percent_pa"], "area"
            else:
                rule["increase"], rule["inc_from"] = growth_default.get(ps, 0.0), "standard"
            plan_position(z, sek["name"], cfg, rule, span, full_months, budgets, row_of_cat)
    _with_vat(sektionen, set(immo_rows), future, full_months)

    # 2. Darlehensplan
    fin = sec_by_name["financing"]
    loan_groups: Dict[str, Dict[str, dict]] = defaultdict(dict)
    for z in fin["rows"]:
        if z.get("account") and (z.get("lbl") or [""])[0] != "cf_einlage_auf":    # a loan paid between your areas: planned with its account below
            loan_groups[z["account"]][z["kind"]] = z
    loan_state: Dict[str, dict] = {}
    run_debt: Dict[str, float] = {}                      # a property calculation's loan -> what it owes at the end of the running month
    # what applies where the loan plan's or an account's field is empty (the planning shows it in grey): a loan's rate of its
    # booking rule in the first plan month (None: none) and its average payment, or its property's calculation; an account's change
    # in value: the area's return, or its property's calculation (not named: none)
    basis: Dict[str, dict] = {"loans": {}, "accounts": {}}
    for uuid, parts in loan_groups.items():
        acc = by_uuid.get(uuid)
        if acc is None:
            continue
        name = acc["name"]
        if uuid in immo_loans:
            basis["loans"][uuid] = {"from": "property"}
            # the running month: the calculation's rate on what was owed before it; the months after it from what is owed once the
            # rest of that rate is paid
            tilg, owes = parts.get("repayment"), now.get(uuid)
            before = round((owes or 0.0) + (tilg["amounts"].get(cur, 0.0) if tilg else 0.0), 2)
            due_now = (owes or 0.0) < -0.005                 # (nothing owed, or paid off by now: no rate)
            first = _from_actual_debt(calc_loans[uuid], before, ist[-2], [cur], acc["amounts"]) if due_now and len(ist) > 1 else calc_loans[uuid]
            v = {}
            for part in ("interest", "repayment"):
                z = parts.get(part)
                v[part] = round(float((first.get(part) or {}).get(cur, 0.0)), 2) if due_now else 0.0
                if z:
                    z["plan"]["proposal"][run] = v[part]
                    v[part] = _overrides(rows_cfg.get("financing/" + z["row"], {}), [run]).get(run, v[part])
            left = rate_running(parts.get("interest"), tilg, v["interest"], v["repayment"], owes or 0.0)
            if left and due_now:
                run_debt[uuid] = round(owes - left, 2)
                immo_loans[uuid] = _from_actual_debt(calc_loans[uuid], run_debt[uuid], cur, future, dict(acc["amounts"], **{cur: run_debt[uuid]}))
            series = immo_loans[uuid]
            for part, key in (("interest", "interest"), ("repayment", "repayment")):
                z = parts.get(part)
                if z:
                    yours = _overrides(rows_cfg.get("financing/" + z["row"], {}), future)
                    for mk in future:
                        v = round(float(series.get(key, {}).get(mk, 0.0)), 2)
                        z["plan"]["proposal"][mk] = v
                        if mk not in yours:
                            z["plan"]["amounts"][mk] = v
                    z["plan"]["method"] = "property"
                    z["plan"]["rule"] = {"method": "property", "from": "fixed"}
            continue
        lp = dict(loans_cfg.get(uuid, {}))
        std = _rate_at(lp["rate_list"], date(int(future[0][:4]), int(future[0][5:]), 1)) if lp.get("rate_list") else None
        tilg, zins = parts.get("repayment"), parts.get("interest")
        pay_hist = [((tilg.get("plan_hist") or tilg["amounts"])[mk] if tilg else 0.0) + (zins["amounts"][mk] if zins else 0.0) for mk in full_months[-12:]]
        average = max(0.0, round(-sum(pay_hist) / len(pay_hist), 2)) if pay_hist else 0.0
        basis["loans"][uuid] = {"from": "rule" if std is not None else "row", "rate": std, "payment": average, "months": len(pay_hist)}
        lp.update(loans_plan.get(acc.get("row_name") or name) or loans_plan.get(name) or {})          # (the name of its rows: two loans of one name have terms each)
        rate, rates = None, []
        if _plan_num(lp.get("interest_percent_pa")) is not None:
            rate = plan_rate(lp["interest_percent_pa"])
        elif lp.get("rate_list"):
            rates = lp["rate_list"]          # the booking rule's rates: a change entered for a later date counts from then, as booked
            rate = std
        if rate is None:
            continue
        own = _plan_num(lp.get("payment"))
        payment = average if own is None else abs(own)          # (0: no payment; a payment typed with a minus is one all the same)
        kind = lp.get("kind") or ("liability" if acc.get("role") == "liabilities" else "forderung" if acc.get("role") == "receivables" else None)
        loan_state[uuid] = {"rate": rate, "rates": rates, "payment": payment, "model": lp.get("model", "remaining_debt_monthly"), "kind": kind,
                            "base_set": {str(k): abs(_plan_num(v)) for k, v in (lp.get("base_override") or {}).items() if _plan_num(v) is not None},
                            "repay": tilg, "interest": zins, "name": name,
                            "ov_t": _overrides(rows_cfg.get("financing/" + tilg["row"], {}), span) if tilg else {},
                            "ov_z": _overrides(rows_cfg.get("financing/" + zins["row"], {}), span) if zins else {}}

    # 3. Fortschreibung je Konto
    liq_total = {mk: round(sum((r["amounts"][mk] or 0.0) for r in leaf_rows if r["role"] == "cash"), 2) for mk in ist}
    bal: Dict[str, float] = {r["id"]: (r["amounts"][ist[-1]] or 0.0) for r in leaf_rows}
    year_base: Dict[str, Dict[int, float]] = defaultdict(dict)
    off_in: Dict[str, set] = defaultdict(set)          # loan -> years in which a month up to November owed nothing (December then no remainder)
    for r in leaf_rows:
        if r["role"] == "cash":
            continue
        for mk in ist:
            if mk.endswith("-12"):
                year_base[r["id"]][int(mk[:4]) + 1] = r["amounts"][mk] or 0.0
    counter_rows = [z for sek in sektionen for z in sek["rows"] if (z.get("lbl") or [""])[0] == "cf_einlage_auf"]
    inv_rows = [z for sek in sektionen if sek["name"] == "investing" for z in sek["rows"] if z not in counter_rows]
    growth_of: Dict[str, Tuple[float, Optional[float]]] = {}
    fremd_link: Dict[str, Tuple[str, float]] = {}
    for r in leaf_rows:
        w = wert_cfg.get(r["name"]) or wert_cfg.get(r["path"]) or wert_cfg.get(r["id"])
        if w and w.get("area"):
            share = _plan_num(w.get("share"))
            fremd_link[r["id"]] = (str(w["area"]), 1.0 if share is None else share)
        elif w and (w.get("percent_pa") not in (None, "") or w.get("base") not in (None, "")):
            growth_of[r["id"]] = (plan_rate(w.get("percent_pa")), _plan_num(w.get("base")))
        elif rendite and (r["depot"] or r["role"] in ("securities", "term_investments")):
            growth_of[r["id"]] = (rendite, None)
        if r["id"] in immo_wert:
            basis["accounts"][r["id"]] = "property"
        elif r["depot"] or r["role"] in ("securities", "term_investments"):
            basis["accounts"][r["id"]] = "return"
    dataset["plan_basis"] = basis

    plan_rows: Dict[str, Dict[str, float]] = defaultdict(dict)
    einlagen_plan: Dict[str, float] = {}

    def loan_month(uuid: str, st: dict, b: float, yr: int, mo: int) -> Tuple[float, float, float, float]:
        """A loan's month by its interest model on the balance b before it: which way it is owed (-1: a debt), how much, the
        interest and the repayment planned (both without a sign)."""
        # which way it is owed: by the booking rule's kind (liability, else a receivable), else the account's role, else the
        # balance; past zero (overpaid) no interest and no repayment (decided 2026-11-23)
        sign = -1.0 if st.get("kind") == "liability" else 1.0 if st.get("kind") else -1.0 if b < 0 else 1.0
        owed = max(0.0, b * sign)
        set_base = st["model"] == "yearly_base" and str(yr) in st["base_set"]          # the base of the booking rule for this year
        # the rate of this month (on the year's base: of its 1 January), as the rule books it -- the plan's own rate, else the rule's
        rate = _rate_at(st["rates"], date(yr, 1 if st["model"] == "yearly_base" else mo, 1)) if st["rates"] else None
        rate = st["rate"] if rate is None else rate          # (0 % is a rate too)
        if st["model"] == "yearly_base":
            if yr not in year_base[uuid]:
                year_base[uuid][yr] = b
            base = st["base_set"][str(yr)] if set_base else max(0.0, year_base[uuid][yr] * sign)
        else:
            base = owed
        # as Kontor books it (rules._interest_of): exactly, then to the cent; on the year's base a twelfth, December the cent
        # left over (not in a year the debt was paid off for a month) -- the preview and the booking agree to the cent
        if owed <= 0.005 and not set_base:          # (a base you set applies as set, paid off or not -- as the rule books it)
            interest = 0.0
            if mo < 12:
                off_in[uuid].add(yr)
        elif st["model"] == "yearly_base":
            yearly = exact_part(base, rate, 100)
            per = exact_part(yearly, 1, 12)
            interest = to_cent(yearly - 11 * per) if mo == 12 and yr not in off_in[uuid] else per
        else:
            interest = exact_part(base, rate, 1200)
        principal = min(max(st["payment"] - interest, 0.0), owed)
        return sign, owed, interest, principal

    # The running month: the balances stand where they stand today, so only what is still to come of it moves them. An event of
    # this month is booked under a category (or against the account it moves money to), never under its own name: what one of
    # them holds beyond its own plan counts as the event, as far as it goes -- each amount once, the largest event first.
    for uuid, parts in loan_groups.items():
        z = parts.get("drawdown")
        if z and uuid in bal and uuid not in immo_loans:
            bal[uuid] = round(bal[uuid] - still_due(z), 2)
    for uuid, st in loan_state.items():
        tilg, zins = st["repay"], st["interest"]
        paid = tilg["amounts"].get(cur, 0.0) if tilg else 0.0
        sign, owed, interest, principal = loan_month(uuid, st, round(bal[uuid] + paid, 2), int(cur[:4]), int(cur[5:]))
        for z, v in ((zins, interest), (tilg, principal)):
            if z:
                z["plan"]["proposal"][run] = round(sign * v, 2) + 0.0
        interest = abs(st["ov_z"][run]) if run in st["ov_z"] else interest
        principal = min(abs(st["ov_t"][run]), owed) if run in st["ov_t"] else principal
        bal[uuid] = round(bal[uuid] - rate_running(zins, tilg, round(sign * interest, 2), round(sign * principal, 2), bal[uuid]), 2)
    bal.update((u, v) for u, v in run_debt.items() if u in bal)
    for uuid, parts in loan_groups.items():
        if uuid not in loan_state and uuid not in immo_loans and uuid in bal and parts.get("repayment"):
            planned = [parts[k]["plan"]["running"]["plan"] if parts.get(k) else 0.0 for k in ("interest", "repayment")]
            bal[uuid] = round(bal[uuid] - rate_running(parts.get("interest"), parts["repayment"], *planned, bal[uuid]), 2)
    beyond = _beyond_plan(sektionen, run, cur)
    shares: Dict[Tuple[str, str], float] = {}            # an event's row -> the part of it still to come
    for (sec, zeile), vals in sorted(event_rows.items(), key=lambda e: (-abs(e[1].get(cur, 0.0)), e[0])):
        z = next(x for x in sec_by_name[sec]["rows"] if x["row"] == zeile and x["kind"] == "event")
        planned = z["plan"]["amounts"][run]
        if not planned:
            continue
        found = [x for x in beyond if x["section"] == sec and x["left"] * planned > 0 and abs(x["left"]) >= EVENT_PART * abs(planned) and (not event_accounts[(sec, zeile)] or x["account"] in event_accounts[(sec, zeile)])]
        hit = max(found, key=lambda x: abs(x["left"]), default=None)
        part = 0.0
        if hit:
            part = hit["left"] if abs(hit["left"]) < abs(planned) else planned
            hit["left"] = round(hit["left"] - part, 2)
            z["plan"]["running"]["as"] = hit["name"]
        z["plan"]["running"]["booked"] = round(part, 2) + 0.0
        z["plan"]["amounts"][run] = round(planned - part, 2) + 0.0
        shares[(sec, zeile)] = (planned - part) / planned
    for key, von, nach, betrag in run_moves:
        left = round(betrag * shares.get(key, 0.0), 2)
        if von in bal:
            bal[von] = round(bal[von] - left, 2)
        if nach in bal:
            b = bal[nach]
            bal[nach] = 0.0 if b < 0 < b + left else round(b + left, 2)
    for z in inv_rows + counter_rows:
        left = still_due(z)
        if z.get("account") in bal and (z["kind"] in ("account", "category", "payback") or z in counter_rows):
            bal[z["account"]] = round(bal[z["account"]] - left, 2)
        elif z["kind"] == "external" and not z["nw"]:
            einlagen_plan[run] = einlagen_plan.get(run, 0.0) - left
    for uuid, (bid, anteil) in fremd_link.items():
        src = (fremd_nw or {}).get(bid) or {}
        if uuid in bal and run in src:
            bal[uuid] = exact_part(float(src[run]), anteil)
    for uuid in bal:
        if by_uuid[uuid]["role"] != "cash":
            plan_rows[uuid][run] = bal[uuid]
        if cur.endswith("-12"):
            year_base[uuid][int(cur[:4]) + 1] = bal[uuid]
    for mk in future:
        yr, mo = int(mk[:4]), int(mk[5:])
        # Ereignisse: Umschichtungen zwischen Konten (vor den Zinsen des Monats)
        for von, nach, betrag in event_moves.get(mk, []):
            if von in bal:
                bal[von] = round(bal[von] - betrag, 2)
            if nach in bal:
                b = bal[nach]
                nb = b + betrag
                if b < 0 < nb:      # Verbindlichkeit nicht ueber null hinaus tilgen
                    nb = 0.0
                bal[nach] = round(nb, 2)
        # Darlehen aufgenommen (geplant): die Schuld steigt, vor den Zinsen des Monats
        for uuid, parts in loan_groups.items():
            z = parts.get("drawdown")
            if z and uuid in bal and uuid not in immo_loans:
                bal[uuid] = round(bal[uuid] - z["plan"]["amounts"].get(mk, 0.0), 2)
        # Darlehen mit Zinsmodell
        for uuid, st in loan_state.items():
            b = bal[uuid]
            sign, owed, interest, principal = loan_month(uuid, st, b, yr, mo)
            if st["interest"]:
                st["interest"]["plan"]["proposal"][mk] = round(sign * interest, 2)
                if mk in st["ov_z"]:
                    interest = abs(float(st["ov_z"][mk]))
                st["interest"]["plan"]["amounts"][mk] = round(sign * interest, 2)
                st["interest"]["plan"]["method"] = "loans"
                st["interest"]["plan"]["rule"] = {"method": "loans", "from": "fixed"}
            if st["repay"]:
                st["repay"]["plan"]["proposal"][mk] = round(sign * principal, 2)
                if mk in st["ov_t"]:
                    principal = min(abs(float(st["ov_t"][mk])), owed)
                st["repay"]["plan"]["amounts"][mk] = round(sign * principal, 2)
                st["repay"]["plan"]["method"] = "loans"
                st["repay"]["plan"]["rule"] = {"method": "loans", "from": "fixed"}
            bal[uuid] = round(b - sign * principal, 2)
            if mo == 12:
                year_base[uuid][yr + 1] = bal[uuid]
        # Darlehen aus Immobilienkalkulation: Saldo direkt aus der Kalkulation
        for uuid, series in immo_loans.items():
            if uuid in bal and mk in (series.get("balance_amount") or {}):
                bal[uuid] = round(float(series["balance_amount"][mk]), 2)
        # Darlehen ohne bekannten Zinssatz: Saldo folgt der geplanten Tilgungszeile
        for uuid, parts in loan_groups.items():
            if uuid in loan_state or uuid in immo_loans or uuid not in bal or not parts.get("repayment"):
                continue
            tilg = parts["repayment"]
            v = tilg["plan"]["amounts"].get(mk, 0.0)
            b = bal[uuid]
            nb = b - v
            if (b < 0 < nb) or (b > 0 > nb):
                nb = 0.0
                tilg["plan"]["amounts"][mk] = round(b, 2)
            bal[uuid] = round(nb, 2)
        # Investitionen in Konten (a contribution booked against your capital account: that account)
        for z in inv_rows + counter_rows:
            v = z["plan"]["amounts"].get(mk, 0.0)
            if z.get("account") in bal and (z["kind"] in ("account", "category", "payback") or z in counter_rows):
                bal[z["account"]] = round(bal[z["account"]] - v, 2)
            elif z["kind"] == "external" and not z["nw"]:
                # into a participation held here: it stays in the net worth (carried on as "contributions"). A payment that
                # leaves it -- to another area of yours, to a company not kept here (nw) -- is planned as it counts in the
                # actual months: the net worth falls by it (it stood among the participations, with a change in value to match)
                einlagen_plan[mk] = einlagen_plan.get(mk, 0.0) - v
        # Wertentwicklung / Kalkulation / Beteiligung an anderem Bereich
        for uuid, (pct, basis) in growth_of.items():
            if uuid in bal and pct and uuid not in immo_wert:
                # on the balance the rate compounds to exactly itself in a year, as every increase here (a twelfth each month made
                # 6.17 % of 6 %); on a fixed amount the same sum every month -- twelve of them are the rate of it
                bal[uuid] = round(bal[uuid] + (exact_part(basis, pct, 1200) if basis is not None else exact_part(bal[uuid], _plan_factor("rolling12", pct, 0) - 1)), 2)
        for uuid, series in immo_wert.items():
            if uuid in bal and mk in series:
                bal[uuid] = round(float(series[mk]), 2)
        for uuid, (bid, anteil) in fremd_link.items():
            src = (fremd_nw or {}).get(bid) or {}
            if uuid in bal and mk in src:
                bal[uuid] = exact_part(float(src[mk]), anteil)          # a share as the participation rule books it (model.part)
        for uuid in bal:
            if by_uuid[uuid]["role"] != "cash":
                plan_rows[uuid][mk] = bal[uuid]

    # Summen je Monat (Ist + Plan)
    all_months = ist + span
    sums: Dict[str, Dict[str, float]] = {}

    def val_of(z, mk):
        return z["amounts"].get(mk, 0.0) if mk in z["amounts"] else z.get("plan", {}).get("amounts", {}).get(mk, 0.0)
    for mk in all_months:
        s = {}
        for sek in sektionen:
            s[sek["name"]] = round(sum(val_of(z, mk) for z in sek["rows"]), 2)
        s["Zinsen"] = round(sum(val_of(z, mk) for sek in sektionen for z in sek["rows"] if z["kind"] == "interest"), 2)
        s["operating"] = round(s["income"] + s["expenses"], 2)
        # what is left after interest and repayments (a new loan is no income: only payments count)
        fin = [z for sek in sektionen if sek["name"] == "financing" for z in sek["rows"]]
        s["Nach_Kapitaldienst"] = round(s["operating"] + sum(val_of(z, mk) for z in fin if z["kind"] == "interest")
                                        + sum(min(val_of(z, mk), 0.0) for z in fin if z["kind"] == "repayment"), 2)
        trade = [z for sek in sektionen for z in sek["rows"] if (z.get("lbl") or [""])[0] in ("pos_revenue", "pos_goods")]
        if any((z.get("lbl") or [""])[0] == "pos_revenue" for z in trade):          # a trading business: revenue minus goods
            s["Rohertrag"] = round(sum(val_of(z, mk) for z in trade), 2)
        s["cash_change"] = round(sum(s[k] for k in CASH_SECTIONS), 2)
        s["net_worth_delta"] = round(sum(val_of(z, mk) for sek in sektionen for z in sek["rows"] if z["nw"]), 2)
        sums[mk] = s
    dataset["cashflow"]["sums"] = sums

    # Liquiditaet und Nettovermoegen fortschreiben; Rest als Bewertung ausweisen
    liq_prev = liq_total[ist[-1]]
    liq_plan: Dict[str, float] = {}
    nw_plan: Dict[str, float] = {}
    nw_prev = dataset["balance"]["net_worth"][ist[-1]]
    einl_cum = 0.0
    for mk in ist:                                  # bank balance at the end of the month, as in the balance sheet (money in transit too)
        sums[mk]["bank"] = liq_total[mk]
    # the running month: today's bank balance and net worth, and what is still to come
    rest = {k: round(sums[run][k] - sums[cur][k], 2) for k in ("cash_change", "net_worth_delta")}
    liq_prev = liq_plan[run] = sums[run]["bank"] = round(liq_prev + rest["cash_change"], 2)
    einl_cum += einlagen_plan.get(run, 0.0)
    nw_plan[run] = round(liq_prev + sum(plan_rows[u][run] for u in plan_rows) + einl_cum, 2)
    bew = round(nw_plan[run] - nw_prev - rest["net_worth_delta"], 2)
    if abs(bew) >= 0.005:
        sums[run]["valuation"] = round(sums[run]["valuation"] + bew, 2)
        sums[run]["net_worth_delta"] = round(sums[run]["net_worth_delta"] + bew, 2)
    nw_prev = nw_plan[run]
    for mk in future:
        liq_prev = round(liq_prev + sums[mk]["cash_change"], 2)
        liq_plan[mk] = liq_prev
        sums[mk]["bank"] = liq_prev
        einl_cum += einlagen_plan.get(mk, 0.0)
        total = liq_prev + sum(plan_rows[u][mk] for u in plan_rows) + einl_cum
        nw_plan[mk] = round(total, 2)
        prev_nw = nw_plan.get(prev_mk_of(future, mk), nw_prev)
        bew = round(nw_plan[mk] - prev_nw - sums[mk]["net_worth_delta"], 2)
        if abs(bew) >= 0.005:
            sums[mk]["valuation"] = round(sums[mk]["valuation"] + bew, 2)
            sums[mk]["net_worth_delta"] = round(sums[mk]["net_worth_delta"] + bew, 2)

    # Projektion nach Positionen
    proj_rows: List[dict] = []
    for r in rows_b:
        if r["group"]:
            role = r["role"]
            members = [x for x in leaf_rows if x["role"] == role]
            werte = {}
            for mk in span:
                if role == "cash":
                    werte[mk] = liq_plan[mk]
                else:
                    werte[mk] = round(sum(plan_rows.get(x["id"], {}).get(mk, 0.0) for x in members), 2)
            proj_rows.append({"id": r["id"], "name": r["name"], "depth": 0, "group": True, "role": role, "amounts": werte})
        elif r["role"] != "cash" and not r.get("inactive"):
            proj_rows.append({"id": r["id"], "name": r["name"], "depth": 1, "group": False, "role": r["role"],
                              "amounts": {mk: plan_rows[r["id"]][mk] for mk in span}})
    if any(einlagen_plan.values()):
        proj_rows.append({"id": "contributions", "name": "Einlagen/Entnahmen Beteiligungen (kumuliert, Plan)", "depth": 1, "group": False, "role": "participations",
                          "amounts": {mk: round(einl_cum_at(einlagen_plan, future, mk), 2) for mk in span}})

    # A planned figure that is no number any more (an amount beyond every range, grown month by month past what a number
    # holds): no plan at all -- the caller plans the area without these settings and says so. Every row's plan adds into its
    # section's sum, every account's projected balance into the net worth: checking those checks them all.
    if not all(_finite(v) for mk in span for v in list(sums[mk].values()) + [nw_plan[mk], liq_plan[mk]]):
        raise ValueError(tr("s_plan_zahlen"))
    dataset["balance"]["projection"] = {"rows": proj_rows, "cash": liq_plan, "net_worth": nw_plan}
    dataset["figures"] = kennzahlen(dataset, plan, liq_total, full_months)
    dataset["plan_figures"] = plan_figures(dataset, future, liq_total[cur], cur)
    dataset["plan"] = plan_settings(plan)
    dataset["plan_notes"] = plan_notes
    dataset["plan_events"] = counted
    return dataset


# what a category holds beyond its plan counts as (a part of) a planned event's payment from this part of its amount on: less is
# an ordinary month that came out a little dearer, not the first instalment
EVENT_PART = 0.1


def _beyond_plan(sections: List[dict], run: str, cur: str) -> List[dict]:
    """What the running month's categories (a row without: the row) hold beyond their plan: section, name, the account it is
    booked against, the amount ("left", with its sign) -- for the events planned for this month (apply_plan)."""
    out = []
    for sek in sections:
        for z in sek["rows"]:
            if z["kind"] == "event":
                continue
            dets = [d for d in z.get("details") or [] if (d.get("plan") or {}).get("running")]
            if abs(sum(d["plan"]["running"]["plan"] for d in dets) - z["plan"]["running"]["plan"]) >= 0.005:          # (planned as a whole: a loan's rate, a calculation)
                dets = []
            for x, name in [(d, d.get("category") or "") for d in dets] or [(z, "")]:
                r = x["plan"]["running"]
                over = round(r["booked"] - (r["plan"] if r["plan"] * r["booked"] > 0 else 0.0), 2)
                if over * r["booked"] > 0:
                    out.append({"section": sek["name"], "name": name or z["row"], "account": z.get("account"), "left": over})
    return out


def _finite(v: Any) -> bool:
    return not isinstance(v, float) or (v == v and abs(v) != float("inf"))


def no_nan(o: Any) -> Any:
    """A copy of o with None wherever a figure is no number (NaN, Infinity): unknown -- never handed to a page as a number."""
    if isinstance(o, float):
        return o if _finite(o) else None
    if isinstance(o, dict):
        return {k: no_nan(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [no_nan(v) for v in o]
    return o


def plan_settings(plan: dict) -> dict:
    """The planning settings of an area as the pages show and change them (dataset["plan"]): horizon and rates as the plan
    takes them, the area's default per side with its model, your rules and values per row, loans, changes in value, events.
    Read as apply_plan reads them and without any figure of the area -- so they can be shown where the plan itself could not
    be calculated with them (the service then plans by Kontor's standard, and what is wrong can still be put right)."""
    plan = plan if isinstance(plan, dict) else {}
    months_ahead = _plan_num(plan.get("horizon_months"))
    inflation = plan_rate(plan.get("inflation_percent_pa"), 2.0)
    per_name = lambda v: {k: x for k, x in v.items() if isinstance(x, dict)} if isinstance(v, dict) else {}
    return {"horizon_months": max(1, min(240, int(months_ahead if months_ahead is not None else 24))), "inflation_percent_pa": inflation,
            "income_increase_percent_pa": plan_rate(plan.get("income_increase_percent_pa")),
            "expense_increase_percent_pa": plan_rate(plan.get("expense_increase_percent_pa"), inflation),
            "expense_rate_own": plan.get("expense_increase_percent_pa") is not None,
            "set": [k for k in ("horizon_months", "inflation_percent_pa", "income_increase_percent_pa", "expense_increase_percent_pa", "return_percent_pa")
                    if plan.get(k) is not None],          # (entered by the user; the others hold what applies when left empty)
            "return_percent_pa": plan_rate(plan.get("return_percent_pa")), "fi_real_return_percent": plan_rate(plan.get("fi_real_return_percent")) or 3.0,
            "defaults": plan_defaults(plan), "model": plan_model(plan), "models": PLAN_MODELS,
            "rows": no_nan(per_name(plan.get("rows"))), "loans": no_nan(per_name(plan.get("loans"))), "appreciation": no_nan(per_name(plan.get("appreciation"))),
            "events": no_nan([e for e in plan.get("events") or [] if isinstance(e, dict)]) if isinstance(plan.get("events"), list) else []}


def plan_figures(dataset: dict, future: List[str], cash: float, cash_month: str) -> dict:
    """The plan's key figures over its next 12 months: savings rate = surplus ÷ income; interest burden = interest paid on loans
    (financing) ÷ income; runway = the bank balance expected at the end of the running month ÷ the planned average fall of the
    bank balance per month (None: it does not fall); below_zero = the first of these months, the running one before them, whose
    planned bank balance is below zero, with it (None: none, or it is so already: cash, today's); lowest_cash = the lowest
    planned bank balance of the whole plan, the end of the running month with it."""
    sums = dataset["cashflow"]["sums"]
    nxt = future[:12]
    fin = [z for sek in dataset["cashflow"]["sections"] if sek["name"] == "financing" for z in sek["rows"] if z["kind"] == "interest"]
    inc = round(sum(sums[mk]["income"] for mk in nxt), 2)
    surplus = round(sum(sums[mk]["operating"] for mk in nxt), 2)
    interest = round(-sum((z.get("plan") or {}).get("amounts", {}).get(mk, 0.0) for z in fin for mk in nxt), 2)
    change = round(sum(sums[mk]["cash_change"] for mk in nxt) / len(nxt), 2) if nxt else 0.0
    run = cash_month + RUN
    planned = dict(dataset["balance"]["projection"]["cash"])
    planned[cash_month] = planned.pop(run)                          # (named by its month)
    ends = planned[cash_month]
    runway = None if change > -0.005 else 0.0 if ends <= 0 else round(ends / -change, 1)
    below = next((mk for mk in [cash_month] + nxt if planned[mk] < -0.005), None) if cash > 0.005 else None      # (below zero already: nothing new to say)
    return {"months": [nxt[0], nxt[-1]] if nxt else [], "n": len(nxt), "income": inc, "surplus": surplus,
            "saving_rate": round(surplus / inc, 4) if inc > 0.005 else None, "interest": interest,
            "interest_rate": round(interest / inc, 4) if inc > 0.005 else None,
            "cash": round(ends, 2), "cash_month": cash_month, "cash_change_month": change, "runway_months": runway,
            "below_zero": {"month": below, "amount": round(planned[below], 2)} if below else None,
            "lowest_cash": plan_lowest(planned, [cash_month] + future)}


def plan_lowest(planned: Dict[str, float], future: List[str]) -> Optional[dict]:
    """The lowest planned bank balance of the whole plan, at the end of which month (the first of several alike)."""
    low = min(future, key=lambda mk: (planned[mk], mk), default=None)
    return {"month": low, "amount": round(planned[low], 2)} if low else None


def prev_mk_of(future: List[str], mk: str) -> str:
    i = future.index(mk)
    return future[i - 1] if i > 0 else ""


def einl_cum_at(einlagen_plan: Dict[str, float], future: List[str], mk: str) -> float:
    return sum(v for k, v in einlagen_plan.items() if k <= mk)


def kennzahlen(dataset: dict, plan: dict, liq_total: Dict[str, float], full_months: List[str]) -> dict:
    sums = dataset["cashflow"]["sums"]
    last12 = full_months[-12:]
    n = max(1, len(last12))
    ausgaben = -sum(sums[mk]["expenses"] for mk in last12) / n
    zinsen = -sum(sums[mk]["Zinsen"] for mk in last12) / n
    operativ = sum(sums[mk]["operating"] for mk in last12)
    cur = dataset["actual_until"]
    liq = liq_total.get(cur, 0.0)
    real = plan_rate(plan.get("fi_real_return_percent")) or 3.0
    monatlich = ausgaben + zinsen
    benoetigt = round(monatlich * 12 / (real / 100.0), 2) if real > 0 and monatlich > 0 else None
    lnw = dataset["balance"]["liquid_net_worth"][cur]
    nw = dataset["balance"]["net_worth"][cur]
    ein = sum(sums[mk]["income"] for mk in last12)
    return {
        "expenses_month": round(ausgaben, 2), "interest_month": round(zinsen, 2), "operating_12m": round(operativ, 2),
        "cash": liq, "runway_months": round(liq / monatlich, 1) if monatlich > 0 else None,
        "fi_real_return_percent": real, "fi_needed": benoetigt,
        "fi_cover_liquid": round(lnw / benoetigt, 3) if benoetigt else None,
        "fi_cover_total": round(nw / benoetigt, 3) if benoetigt else None,
        "saving_rate": round(operativ / ein, 3) if ein > 0 else None,
    }
